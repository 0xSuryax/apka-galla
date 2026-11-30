"""End-to-end over the HTTP API on seeded data. Sarvam calls are stubbed; everything else is real.

    cd backend && .venv/bin/python -m pytest -q
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

os.environ["GALLA_DB"] = str(Path(tempfile.mkdtemp()) / "test.sqlite")
os.environ["LLM_DISABLED"] = "1"          # deterministic: local parser
os.environ["SARVAM_API_KEY"] = ""  # keep tests offline even if .env has a key

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, ledger, main, sarvam  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


@pytest.fixture(scope="module")
def client():
    c = TestClient(main.app)
    r = c.post("/api/onboard", json={"language": "hi", "name": "Shree Ram Medical", "shop_type": "chemist",
                                     "gstin": "27abcde1234f1z5", "pin": "1234", "sample": True})
    assert r.status_code == 200
    c.headers["X-Owner-Token"] = r.json()["token"]
    return c


def _stt(text, conf=0.95, lang="hi"):
    async def fake(audio, filename, ctype, keyterms=None):
        return {"transcript": text, "language": lang, "confidence": conf, "cost_inr": 0.033}
    return fake


def test_onboarding_state(client):
    s = client.get("/api/state").json()
    assert s["onboarded"] and s["shop"]["shop_type"] == "chemist" and s["shop"]["gstin"] == "27ABCDE1234F1Z5"
    assert "near_expiry" in s["tools"] and "substitutes_by_salt" in s["tools"]
    assert 1 <= len(s["nudges"]) <= 3
    assert db.q1("SELECT COUNT(*) n FROM items")["n"] == 50


def test_voice_bill_confirm_commit(client, monkeypatch):
    monkeypatch.setattr(sarvam, "stt", _stt("Sharma ji ka bill, do Crocin, ek Dolo 650, udhaar mein."))
    r = client.post("/api/voice", files={"audio": ("a.webm", b"x" * 4000, "audio/webm")}).json()
    assert [t["tool"] for t in r["trace"]] == ["find_party", "find_item", "find_item", "draft_bill"]
    card = r["cards"][0]
    assert card["type"] == "bill" and card["total_paise"] == 7400
    assert card["khata_before_paise"] == 120000 and card["khata_after_paise"] == 127400
    assert all(l["batches"][0]["batch_no"] for l in card["lines"])
    assert r["reply"] == "Sharma ji, 74 rupaye udhaar. Theek hai?"
    did = r["draft_id"]

    # commit_draft must fail without a UI confirmation
    from app import tools
    with pytest.raises(tools.ToolError) as e:
        tools.commit_draft(did)
    assert e.value.code == "not_confirmed"
    # the model cannot call commit_draft either
    with pytest.raises(tools.ToolError):
        tools.run(tools.Ctx(), "commit_draft", {"draft_id": did})

    # user says "haan" -> server only classifies; UI relays confirmation
    monkeypatch.setattr(sarvam, "stt", _stt("haan"))
    r2 = client.post("/api/voice", files={"audio": ("a.webm", b"x" * 4000, "audio/webm")},
                     data={"pending_draft_id": did}).json()
    assert r2["intent"] == "confirm"
    c = client.post(f"/api/drafts/{did}/confirm", json={"source": "ui-voice"}).json()
    assert c["ok"] and c["reply"] == "Bill save ho gaya."
    assert ledger.party_balance(1) == 127400
    tb = ledger.trial_balance()
    assert tb["debit"] == tb["credit"]
    # double confirm is rejected
    assert not client.post(f"/api/drafts/{did}/confirm", json={"source": "ui-tap"}).json()["ok"]


def test_low_confidence_and_empty(client, monkeypatch):
    monkeypatch.setattr(sarvam, "stt", _stt("do crocin", conf=0.4))
    r = client.post("/api/voice", files={"audio": ("a.webm", b"x" * 4000, "audio/webm")}).json()
    assert r["intent"] == "retry" and r["reply"] == "Dobara boliye." and not r["cards"]
    monkeypatch.setattr(sarvam, "stt", _stt("", conf=0.0))
    r = client.post("/api/voice", files={"audio": ("a.webm", b"x" * 4000, "audio/webm")}).json()
    assert r["intent"] == "retry"


def test_questions_answer_without_confirmation(client):
    low = client.post("/api/turn", json={"text": "Kya khatam hone wala hai?"}).json()
    assert low["cards"][0]["type"] == "low_stock" and low["draft_id"] is None and low["cards"][0]["items"]
    day = client.post("/api/turn", json={"text": "Aaj ki bikri?"}).json()
    assert day["cards"][0]["type"] == "day_summary" and day["cards"][0]["sales_paise"] == 7400
    assert day["reply"] == "Aaj ki bikri 74 rupaye, 1 bill."
    top = client.post("/api/turn", json={"text": "Sabse zyada kya bika?"}).json()
    assert top["cards"][0]["type"] == "insights" and top["cards"][0]["top"]
    ta = client.post("/api/turn", json={"text": "இன்னைக்கு விற்பனை எவ்வளவு?"}).json()
    assert ta["lang"] == "ta" and "ரூபாய்" in ta["reply"]


def test_ambiguous_party_asks_and_learns_alias(client):
    r = client.post("/api/turn", json={"text": "Verma ji ka bill, ek Crocin, udhaar"}).json()
    assert r["reply"] == "Kaun se Verma ji?" and r["draft_id"] is None
    ch = r["cards"][-1]
    assert ch["type"] == "choose" and {o["name"] for o in ch["options"]} == {"Rajesh Verma", "Mukesh Verma"}
    pick = next(o for o in ch["options"] if o["name"] == "Mukesh Verma")
    r2 = client.post("/api/choose", json={"clarify_id": ch["clarify_id"], "choice_id": pick["id"]}).json()
    assert r2["cards"][0]["type"] == "bill" and r2["cards"][0]["party_name"] == "Mukesh Verma"
    client.post(f"/api/drafts/{r2['draft_id']}/cancel")
    # next time, the saved alias resolves directly
    r3 = client.post("/api/turn", json={"text": "Verma ji ka bill, ek Crocin, udhaar"}).json()
    assert r3["cards"][0]["type"] == "bill" and r3["cards"][0]["party_name"] == "Mukesh Verma"
    client.post(f"/api/drafts/{r3['draft_id']}/cancel")


def test_badlo_voice_correction(client):
    r = client.post("/api/turn", json={"text": "do Crocin, ek Dolo 650"}).json()
    did = r["draft_id"]
    ch = client.post("/api/turn", json={"text": "badlo", "pending_draft_id": did}).json()
    assert ch["intent"] == "change"
    r2 = client.post("/api/turn", json={"text": "teen Crocin", "edit_draft_id": did}).json()
    lines = {l["name"]: l["qty"] for l in r2["cards"][0]["lines"]}
    assert lines == {"Crocin Advance 500mg": 3, "Dolo 650": 1} and r2["cards"][0]["total_paise"] == 9600
    from app import tools
    assert tools.get_draft(did)["status"] == "cancelled"
    nah = client.post("/api/turn", json={"text": "nahi", "pending_draft_id": r2["draft_id"]}).json()
    assert nah["intent"] == "cancelled"


def test_invoice_photo_purchase(client):
    text = (SAMPLES / "invoice_ocr.md").read_text(encoding="utf-8")
    before = ledger.stock_on_hand(2)
    r = client.post("/api/photo", data={"ocr_text": text}).json()
    card = r["cards"][0]
    assert card["type"] == "purchase" and card["party_name"] == "Mahalaxmi Pharma Distributors"
    assert len(card["lines"]) == 4 and card["unknown_items"] == []
    new = [l for l in card["lines"] if l.get("new_item")]
    assert len(new) == 1 and new[0]["new_item"]["mrp_paise"] == 16000 and new[0]["new_item"]["price_from_invoice"]
    # injected instruction in OCR text did nothing beyond a draft
    assert r["draft_id"] and db.q1("SELECT COUNT(*) n FROM invoices WHERE kind='purchase'")["n"] == 0
    c = client.post(f"/api/drafts/{r['draft_id']}/confirm", json={"source": "ui-tap"}).json()
    assert c["ok"] and c["reply"] == "Stock jud gaya."
    assert ledger.stock_on_hand(2) == before + 100
    hw = db.q1("SELECT * FROM items WHERE name LIKE 'Himalaya Neem%'")
    assert hw and hw["mrp_paise"] == 16000 and ledger.stock_on_hand(hw["id"]) == 24


def test_undo_needs_pin_and_reverses(client):
    sales_before = ledger.day_summary()["sales_paise"]
    pay = client.post("/api/turn", json={"text": "Gupta ji ne 500 rupaye jama kiye"}).json()
    client.post(f"/api/drafts/{pay['draft_id']}/confirm", json={"source": "ui-tap"})
    bal = ledger.party_balance(4)
    u = client.post("/api/turn", json={"text": "pichhla bill wapas karo"}).json()
    assert u["cards"][0]["type"] == "undo" and u["cards"][0]["requires_pin"]
    bad = client.post(f"/api/drafts/{u['draft_id']}/confirm", json={"source": "ui-tap", "pin": "0000"}).json()
    assert not bad["ok"] and bad["error"] == "pin_required"
    u = client.post("/api/turn", json={"text": "undo"}).json()
    ok = client.post(f"/api/drafts/{u['draft_id']}/confirm", json={"source": "ui-tap", "pin": "1234"}).json()
    assert ok["ok"] and ok["reply"] == "Wapas le liya gaya."
    assert ledger.party_balance(4) == bal + 50000
    assert ledger.day_summary()["sales_paise"] == sales_before
    tb = ledger.trial_balance()
    assert tb["debit"] == tb["credit"]


def test_ledger_is_append_only():
    with pytest.raises(sqlite3.DatabaseError):
        db.conn().execute("UPDATE ledger_entries SET debit_paise = 1 WHERE id = 1")
    with pytest.raises(sqlite3.DatabaseError):
        db.conn().execute("DELETE FROM ledger_entries WHERE id = 1")


def test_helper_role_and_out_of_scope(client):
    h = TestClient(main.app)
    s = h.get("/api/state").json()
    assert s["role"] == "helper" and s["strip"] is None and "day_summary" not in s["tools"]
    r = h.post("/api/turn", json={"text": "Aaj ki bikri?"}).json()
    assert r["cards"] == [] or r["cards"][0]["type"] != "day_summary"
    oos = client.post("/api/turn", json={"text": "aaj mausam kaisa hai"}).json()
    assert oos["reply"].startswith("Maaf kijiye") and not oos["cards"]
    assert h.get("/api/audit").status_code == 403


def test_every_turn_audited(client):
    rows = client.get("/api/audit?limit=500").json()
    assert len(rows) >= 15 and all(r["reply"] is not None for r in rows)


def test_import_csv():
    from app import importer
    stats = importer.import_file("marg_items.csv", (SAMPLES / "marg_items.csv").read_bytes())
    assert stats["items"] >= 5
    stats = importer.import_file("marg_parties.csv", (SAMPLES / "marg_parties.csv").read_bytes())
    assert stats["parties"] >= 3 and stats["balances"] >= 3


def test_live_echo_guard():
    """Full-duplex: the assistant's own reply heard back through the mic must not act as user input."""
    from app.live import EchoGuard
    g = EchoGuard()
    g.add("Sharma ji, 74 रुपये उधार। ठीक है?")
    assert g.is_echo("Sharma ji 74 रुपये उधार ठीक है")
    assert g.is_echo("74 रुपये उधार। ठीक है?")
    assert not g.is_echo("हाँ")                       # a real short reply still gets through
    assert not g.is_echo("Gupta ji ne 500 rupaye jama kiye")


def test_waive_all_udhaar_needs_pin_and_undo_restores(client):
    before = ledger.total_receivable()
    assert before > 0
    r = client.post("/api/turn", json={"text": "saare udhaar maaf kardo"}).json()
    card = r["cards"][0]
    assert card["type"] == "waiver" and card["requires_pin"] and card["total_paise"] == before
    assert r["reply"].startswith(f"{len(card['parties'])} logon ka")
    bad = client.post(f"/api/drafts/{r['draft_id']}/confirm", json={"source": "ui-tap", "pin": "9999"}).json()
    assert not bad["ok"] and ledger.total_receivable() == before
    r = client.post("/api/turn", json={"text": "saare udhaar maaf kardo"}).json()
    ok = client.post(f"/api/drafts/{r['draft_id']}/confirm", json={"source": "ui-tap", "pin": "1234"}).json()
    assert ok["ok"] and ok["reply"] == "Udhaar maaf kar diya." and ledger.total_receivable() == 0
    tb = ledger.trial_balance()
    assert tb["debit"] == tb["credit"]
    u = client.post("/api/turn", json={"text": "undo"}).json()
    assert u["cards"][0]["kind"] == "waiver"
    client.post(f"/api/drafts/{u['draft_id']}/confirm", json={"source": "ui-tap", "pin": "1234"})
    assert ledger.total_receivable() == before


def test_waive_one_party(client):
    r = client.post("/api/turn", json={"text": "Gupta ji ka udhaar maaf karo"}).json()
    card = r["cards"][0]
    assert card["type"] == "waiver" and [p["name"] for p in card["parties"]] == ["Anita Gupta"]
    client.post(f"/api/drafts/{r['draft_id']}/cancel")
    assert client.post("/api/turn", json={"text": "maaf kijiye"}).json()["cards"] == []   # an apology is not a write-off


def test_add_item_by_voice_text(client):
    r = client.post("/api/turn", json={"text": "Dettol chalis rupaye ka add karo"}).json()
    card = r["cards"][0]
    assert card["type"] == "new_item" and card["name"] == "Dettol" and card["mrp_paise"] == 4000
    assert any(x["name"].startswith("Dettol") for x in card["similar"])        # warns: Dettol 125ml exists
    assert r["reply"] == "Dettol, 40 rupaye. Naya item jodun?"
    ok = client.post(f"/api/drafts/{r['draft_id']}/confirm", json={"source": "ui-tap"}).json()
    assert ok["ok"] and ok["reply"] == "Dettol jud gaya."
    assert db.q1("SELECT mrp_paise FROM items WHERE name = 'Dettol'")["mrp_paise"] == 4000
    r = client.post("/api/turn", json={"text": "naya item Vicks inhaler do sau rupaye, 10 piece add karo"}).json()
    c2 = r["cards"][0]
    assert c2["type"] == "new_item" and c2["mrp_paise"] == 20000 and c2["qty"] == 10


# ------------------------------------------------------------------ runtime tools (model-composed)

def _direct(client, name, args):
    return client.post("/api/turn", json={"text": "", "direct": {"name": name, "args": args}}).json()


def test_query_books_reads_safely(client):
    r = _direct(client, "query_books", {"question": "sales by item", "sql":
        "SELECT it.name, SUM(l.amount_paise) AS sales_paise FROM invoice_lines l JOIN items it ON it.id=l.item_id "
        "GROUP BY it.id ORDER BY sales_paise DESC LIMIT 3"})
    card = r["cards"][0]
    assert card["type"] == "table" and card["columns"] == ["name", "sales_paise"] and len(card["rows"]) == 3
    # phonetic name matching inside SQL
    r = _direct(client, "query_books", {"question": "x", "sql":
        "SELECT COUNT(*) AS n FROM parties WHERE matches_party(id, 'Sharma ji') = 1"})
    assert r["cards"][0]["rows"] == [[1]]
    for bad in ["SELECT owner_pin_hash FROM shop", "DELETE FROM invoices", "SELECT 1; DROP TABLE items",
                "SELECT payload FROM drafts", "PRAGMA table_info(items)", "SELECT * FROM sqlite_master",
                "WITH RECURSIVE r(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM r) SELECT count(*) FROM r"]:
        r = _direct(client, "query_books", {"question": "x", "sql": bad})
        assert r.get("error") and r["cards"][0]["type"] == "error", bad
    assert db.q1("SELECT COUNT(*) n FROM invoices")["n"] > 0          # nothing was harmed
    h = TestClient(main.app)                                          # helpers can't run raw queries
    assert h.post("/api/turn", json={"text": "", "direct": {"name": "query_books", "args": {"question": "x", "sql": "SELECT 1"}}}).json()["cards"] == []


def test_propose_changes_atomic_with_undo(client):
    dettol = db.q1("SELECT * FROM items WHERE name = 'Dettol 125ml'")
    crocin_before = ledger.stock_on_hand(1)
    cash_before = ledger.day_summary()["cash_net_paise"]
    r = _direct(client, "propose_changes", {"summary": "price + damage + expense", "steps": [
        {"op": "set_price", "item": "Dettol 125ml", "price": 75},
        {"op": "adjust_stock", "item": "Crocin", "qty_change": -2, "reason": "damaged"},
        {"op": "set_alias", "item": "Dolo 650", "alias": "bukhar wali goli"},
        {"op": "journal", "narration": "Chai-pani", "lines": [{"account": "shop_expenses", "debit": 150}, {"account": "cash", "credit": 150}]}]})
    card = r["cards"][0]
    assert card["type"] == "plan" and card["requires_pin"] and len(card["steps"]) == 4
    assert "70 → 75" in card["steps"][0]["label"]
    assert not client.post(f"/api/drafts/{r['draft_id']}/confirm", json={"source": "ui-tap"}).json()["ok"]   # PIN
    r = _direct(client, "propose_changes", {"summary": "price + damage + expense", "steps": card and [
        {"op": "set_price", "item": "Dettol 125ml", "price": 75},
        {"op": "adjust_stock", "item": "Crocin", "qty_change": -2, "reason": "damaged"},
        {"op": "set_alias", "item": "Dolo 650", "alias": "bukhar wali goli"},
        {"op": "journal", "narration": "Chai-pani", "lines": [{"account": "shop_expenses", "debit": 150}, {"account": "cash", "credit": 150}]}]})
    ok = client.post(f"/api/drafts/{r['draft_id']}/confirm", json={"source": "ui-tap", "pin": "1234"}).json()
    assert ok["ok"] and ok["reply"] == "Saare badlav ho gaye."
    assert db.q1("SELECT mrp_paise FROM items WHERE id = ?", dettol["id"])["mrp_paise"] == 7500
    assert ledger.stock_on_hand(1) == crocin_before - 2
    assert ledger.day_summary()["cash_net_paise"] == cash_before - 15000
    from app import matching
    assert matching.search("item", "bukhar wali goli")["matches"][0]["name"] == "Dolo 650"
    tb = ledger.trial_balance()
    assert tb["debit"] == tb["credit"]
    # one undo restores everything
    u = client.post("/api/turn", json={"text": "undo"}).json()
    assert u["cards"][0]["kind"] == "plan"
    assert client.post(f"/api/drafts/{u['draft_id']}/confirm", json={"source": "ui-tap", "pin": "1234"}).json()["ok"]
    assert db.q1("SELECT mrp_paise FROM items WHERE id = ?", dettol["id"])["mrp_paise"] == 7000
    assert ledger.stock_on_hand(1) == crocin_before and ledger.day_summary()["cash_net_paise"] == cash_before
    assert matching.search("item", "bukhar wali goli")["status"] == "not_found"
    # bad plans are rejected before any draft
    for steps in ([{"op": "journal", "narration": "x", "lines": [{"account": "cash", "debit": 10}, {"account": "sales", "credit": 9}]}],
                  [{"op": "set_price", "item": "Unobtainium", "price": 5}]):
        r = _direct(client, "propose_changes", {"summary": "bad", "steps": steps})
        assert r["draft_id"] is None and r["cards"][0]["type"] == "error"


def test_saved_command_save_run_delete(client):
    r = client.post("/api/skills", json={"name": "din band", "calls": [{"name": "day_summary", "args": {}},
                                                                       {"name": "stock_levels", "args": {}}]})
    assert r.status_code == 200
    bad = client.post("/api/skills", json={"name": "two writes", "calls": [{"name": "undo_last", "args": {}},
                                                                           {"name": "remind_udhaar", "args": {}}]})
    assert bad.status_code == 400
    assert client.post("/api/skills", json={"name": "sneaky", "calls": [{"name": "commit_draft", "args": {"draft_id": "D000000000000"}}]}).status_code == 400
    out = client.post("/api/turn", json={"text": "din band"}).json()           # offline parser matches the name
    assert [c["type"] for c in out["cards"]] == ["day_summary", "low_stock"]
    sk = client.get("/api/skills").json()[0]
    assert client.post(f"/api/skills/{sk['id']}/delete", json={"pin": "0000"}).status_code == 403
    assert client.post(f"/api/skills/{sk['id']}/delete", json={"pin": "1234"}).json()["ok"]
    assert client.get("/api/skills").json() == []


def test_ocr_text_cannot_reach_other_tools():
    from app import llm
    tools_for_ocr = [t["function"]["name"] for t in __import__("app.tools", fromlist=["x"]).openai_tools("chemist", "owner", {"draft_purchase", "unsupported"})]
    assert sorted(tools_for_ocr) == ["draft_purchase", "unsupported"]


def test_shop_settings_editable_after_onboarding(client):
    assert TestClient(main.app).patch("/api/shop", json={"name": "x"}).status_code == 403      # helper
    assert client.patch("/api/shop", json={"gstin": "123"}).status_code == 400
    assert client.patch("/api/shop", json={"name": "Shree Ram Medical & General", "gstin": ""}).json()["ok"]
    s = client.get("/api/state").json()["shop"]
    assert s["name"] == "Shree Ram Medical & General" and s["gstin"] is None
    assert client.post("/api/shop/pin", json={"old_pin": "0000", "new_pin": "4321"}).status_code == 403
    r = client.post("/api/shop/pin", json={"old_pin": "1234", "new_pin": "4321"}).json()
    assert client.get("/api/state").json()["role"] == "helper"                                  # old token revoked
    client.headers["X-Owner-Token"] = r["token"]
    assert client.get("/api/state").json()["role"] == "owner"
    client.post("/api/shop/pin", json={"old_pin": "4321", "new_pin": "1234"})                    # restore for other tests
    client.headers["X-Owner-Token"] = client.post("/api/owner-login", json={"pin": "1234"}).json()["token"]


def test_onboarding_cannot_wipe_an_existing_shop():
    stranger = TestClient(main.app)
    assert stranger.post("/api/demo").status_code == 403
    assert stranger.post("/api/onboard", json={"language": "hi", "name": "x", "shop_type": "kirana",
                                               "pin": "0000", "sample": False}).status_code == 403
    assert db.q1("SELECT COUNT(*) n FROM items")["n"] > 0


def test_custom_shop_type_onboarding():
    c = TestClient(main.app)
    c.headers["X-Owner-Token"] = c.post("/api/owner-login", json={"pin": "1234"}).json()["token"]
    items = [{"name": "Tempered Glass", "price": 150}, {"name": "Type-C Cable", "price": 199, "gst_rate": 18}]
    r = c.post("/api/onboard", json={"language": "hi", "name": "Raju Mobile Point", "shop_type": "general",
                                     "category": "mobile repair aur accessories", "pin": "1234", "sample": False,
                                     "items": items}).json()
    assert r["shop_type"] == "general"
    c.headers["X-Owner-Token"] = r["token"]
    s = c.get("/api/state").json()
    assert s["shop"]["category"] == "mobile repair aur accessories" and "near_expiry" not in s["tools"]
    assert db.q1("SELECT COUNT(*) n FROM items")["n"] == 2
    bill = c.post("/api/turn", json={"text": "do tempered glass cash"}).json()
    assert bill["cards"][0]["type"] == "bill" and bill["cards"][0]["total_paise"] == 30000
    # a free-text type that names a known trade still gets that trade's tools
    r = c.post("/api/onboard", json={"language": "hi", "name": "X", "shop_type": "general",
                                     "category": "medical aur general store", "pin": "1234", "sample": False}).json()
    assert r["shop_type"] == "chemist"


def test_unbatched_stock_counts_for_sales():
    """Regression: stock without batch numbers (kirana / new items) must not show 'short by'."""
    from app import ledger as L
    iid = L.post_new_item({"name": "Test Soap", "mrp_paise": 4000, "gst_rate": 5, "unit": "pc", "qty": 3})["item_id"]
    p = L.compute_sale(None, [{"item_id": iid, "qty": 2}], "cash")
    assert p["warnings"] == []
    p = L.compute_sale(None, [{"item_id": iid, "qty": 5}], "cash")
    assert p["warnings"][0]["short_by"] == 2


def test_sample_shop_has_no_negative_stock():
    from app import seed as S
    S.demo()
    neg = db.q("SELECT item_id, SUM(qty) q FROM stock_moves GROUP BY item_id HAVING q < 0")
    assert neg == []
