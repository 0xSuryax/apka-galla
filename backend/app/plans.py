"""propose_changes: the model composes a write as a plan of safe primitives.

Instead of one hardcoded tool per kind of change, Gemma assembles up to MAX_STEPS steps from:
  set_price, set_alias, set_reorder_level, adjust_stock, add_item, record_payment, waive_udhaar, journal
This module resolves names, computes a before → after preview for every step (that preview IS
the draft card), and on confirmation executes all steps in ONE database transaction under one
txn_id. Undo restores ledger rows, stock moves and catalogue fields together.
"""
from __future__ import annotations

import json

from . import db, ledger, matching
from .ledger import Entry, LedgerError, rupees

MAX_STEPS = 10
PIN_FREE_OPS = {"add_item", "set_alias", "record_payment"}       # everything else needs the owner PIN
JOURNAL_ACCOUNTS = {"cash", "shop_expenses", "owner_drawings", "owner_capital", "discount_allowed", "udhaar_waived",
                    "sales", "purchases", "receivable", "payable"}
ITEM_FIELDS = {"mrp_paise", "aliases", "reorder_level", "active"}   # the only columns a plan may change

STEP_SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["set_price", "set_alias", "set_reorder_level", "adjust_stock", "add_item",
                                           "record_payment", "waive_udhaar", "journal"]},
        "item": {"type": "string", "maxLength": 80, "description": "existing item name as spoken"},
        "name": {"type": "string", "maxLength": 80, "description": "add_item: new item name"},
        "party": {"type": "string", "maxLength": 80},
        "all": {"type": "boolean"},
        "price": {"type": "number", "exclusiveMinimum": 0, "maximum": 1000000, "description": "rupees"},
        "alias": {"type": "string", "maxLength": 60},
        "level": {"type": "number", "minimum": 0, "maximum": 100000},
        "qty": {"type": "number", "minimum": 0, "maximum": 100000},
        "qty_change": {"type": "number", "minimum": -100000, "maximum": 100000, "description": "+ in, - out"},
        "reason": {"type": "string", "enum": ["damaged", "expired", "count_correction", "returned_to_supplier",
                                              "free_sample", "other"]},
        "amount": {"type": "number", "exclusiveMinimum": 0, "maximum": 10000000, "description": "rupees"},
        "mode": {"type": "string", "enum": ["cash", "upi"]},
        "unit": {"type": "string", "maxLength": 12},
        "gst_rate": {"type": "number", "enum": [0, 3, 5, 12, 18, 28, 40]},
        "narration": {"type": "string", "maxLength": 120},
        "lines": {"type": "array", "maxItems": 6, "items": {
            "type": "object",
            "properties": {"account": {"type": "string", "enum": sorted(JOURNAL_ACCOUNTS)},
                           "party": {"type": "string", "maxLength": 80},
                           "debit": {"type": "number", "minimum": 0}, "credit": {"type": "number", "minimum": 0}},
            "required": ["account"], "additionalProperties": False}},
    },
    "required": ["op"],
    "additionalProperties": False,
    "allOf": [
        {"if": {"properties": {"op": {"const": "set_price"}}}, "then": {"required": ["item", "price"]}},
        {"if": {"properties": {"op": {"const": "set_alias"}}}, "then": {"required": ["item", "alias"]}},
        {"if": {"properties": {"op": {"const": "set_reorder_level"}}}, "then": {"required": ["item", "level"]}},
        {"if": {"properties": {"op": {"const": "adjust_stock"}}}, "then": {"required": ["item", "qty_change", "reason"]}},
        {"if": {"properties": {"op": {"const": "add_item"}}}, "then": {"required": ["name", "price"]}},
        {"if": {"properties": {"op": {"const": "record_payment"}}}, "then": {"required": ["party", "amount"]}},
        {"if": {"properties": {"op": {"const": "journal"}}}, "then": {"required": ["narration", "lines"]}},
    ],
}


class PlanError(Exception):
    pass


def _item(name: str) -> dict:
    r = matching.search("item", name)
    if r["status"] == "found":
        return dict(db.q1("SELECT * FROM items WHERE id = ?", r["matches"][0]["id"]))
    if r["status"] == "ambiguous":
        raise PlanError(f"“{name}”: which one? " + " / ".join(m["name"] for m in r["matches"]))
    raise PlanError(f"“{name}” is not in the catalogue")


def _party(name: str, kind: str | None = None) -> dict:
    r = matching.search("party", name, party_kind=kind)
    if r["status"] == "found":
        return dict(db.q1("SELECT * FROM parties WHERE id = ?", r["matches"][0]["id"]))
    if r["status"] == "ambiguous":
        raise PlanError(f"“{name}”: which one? " + " / ".join(m["name"] for m in r["matches"]))
    raise PlanError(f"“{name}” is not a known customer or supplier")


def _paise(x: float) -> int:
    return round(float(x) * 100)


def compute(steps: list[dict]) -> dict:
    """Resolve + preview every step. Raises PlanError with a user-readable message."""
    if not steps:
        raise PlanError("empty plan")
    if len(steps) > MAX_STEPS:
        raise PlanError(f"at most {MAX_STEPS} steps")
    out = []
    for i, st in enumerate(steps, 1):
        op = st["op"]
        p: dict = {"op": op}
        if op == "set_price":
            it = _item(st["item"])
            p.update(item_id=it["id"], target=it["name"], before=it["mrp_paise"], after=_paise(st["price"]),
                     label=f"Price of {it['name']}: {rupees(it['mrp_paise'])} → {rupees(_paise(st['price']))}")
        elif op == "set_alias":
            it = _item(st["item"])
            p.update(item_id=it["id"], target=it["name"], alias=st["alias"].strip(),
                     label=f"“{st['alias'].strip()}” will also mean {it['name']}")
        elif op == "set_reorder_level":
            it = _item(st["item"])
            p.update(item_id=it["id"], target=it["name"], before=it["reorder_level"], after=float(st["level"]),
                     label=f"Reorder level of {it['name']}: {it['reorder_level']:g} → {float(st['level']):g}")
        elif op == "adjust_stock":
            it = _item(st["item"])
            chg = float(st["qty_change"])
            if chg == 0:
                raise PlanError(f"step {i}: stock change is zero")
            now_qty = ledger.stock_on_hand(it["id"])
            p.update(item_id=it["id"], target=it["name"], qty_change=chg, reason=st["reason"],
                     before=now_qty, after=now_qty + chg,
                     label=f"Stock of {it['name']}: {now_qty:g} → {now_qty + chg:g} ({st['reason'].replace('_', ' ')})")
        elif op == "add_item":
            ni = ledger.compute_new_item(st["name"], _paise(st["price"]), st.get("gst_rate", 5), st.get("unit", "pc"),
                                         st.get("qty", 0))
            near = matching.search("item", st["name"])
            p.update(new_item=ni, label=f"New item {ni['name']} at {rupees(ni['mrp_paise'])}"
                     + (f", opening stock {ni['qty']:g}" if ni["qty"] else "")
                     + (f" (similar: {near['matches'][0]['name']})" if near["matches"] else ""))
        elif op == "record_payment":
            pa = _party(st["party"])
            pay = ledger.compute_payment(pa["id"], _paise(st["amount"]), st.get("mode", "cash"))
            p.update(payment=pay, target=pa["name"],
                     label=f"{'Received from' if pa['kind'] == 'customer' else 'Paid to'} {pa['name']}: {rupees(pay['amount_paise'])} "
                           f"(khata {rupees(pay['khata_before_paise'])} → {rupees(pay['khata_after_paise'])})")
        elif op == "waive_udhaar":
            ids = None
            if st.get("party") and not st.get("all"):
                ids = [_party(st["party"], "customer")["id"]]
            elif not st.get("all"):
                raise PlanError(f"step {i}: say whose udhaar, or all")
            w = ledger.compute_waiver(ids)
            if not w["parties"]:
                raise PlanError("no udhaar to waive")
            p.update(waiver=w, label=f"Write off udhaar of {len(w['parties'])} customer(s): {rupees(w['total_paise'])}")
        elif op == "journal":
            lines, dr, cr = [], 0, 0
            for ln in st["lines"]:
                acct = ln["account"]
                pid = None
                if acct in ("receivable", "payable"):
                    if not ln.get("party"):
                        raise PlanError(f"step {i}: {acct} needs a party")
                    pid = _party(ln["party"])["id"]
                d, c = _paise(ln.get("debit", 0)), _paise(ln.get("credit", 0))
                if (d > 0) == (c > 0):
                    raise PlanError(f"step {i}: each line needs either a debit or a credit")
                dr, cr = dr + d, cr + c
                lines.append({"account": acct, "party_id": pid, "debit_paise": d, "credit_paise": c})
            if dr != cr:
                raise PlanError(f"step {i}: debits {rupees(dr)} ≠ credits {rupees(cr)}")
            p.update(lines=lines, narration=st["narration"], amount_paise=dr,
                     label=f"{st['narration']}: {rupees(dr)} ("
                           + ", ".join(f"{'Dr' if l['debit_paise'] else 'Cr'} {l['account']}" for l in lines) + ")")
        p["n"] = i
        out.append(p)
    return {"steps": out, "requires_pin": any(s["op"] not in PIN_FREE_OPS for s in out)}


def _change(c, txn: str, item_id: int, field: str, old, new) -> None:
    if field not in ITEM_FIELDS:
        raise LedgerError(f"field {field} is not editable")
    c.execute(f"UPDATE items SET {field} = ? WHERE id = ?", (new, item_id))
    c.execute("""INSERT INTO item_changes (txn_id, item_id, field, old_value, new_value, created_at)
                 VALUES (?,?,?,?,?,?)""", (txn, item_id, field, json.dumps(old), json.dumps(new), ledger.now()))


def commit(payload: dict, summary: str, draft_id: str | None) -> dict:
    """Execute every step atomically under one txn_id. Re-validates against current data."""
    txn = ledger._txn_id()
    with db.tx() as c:
        for st in payload["steps"]:
            op = st["op"]
            if op == "set_price":
                old = c.execute("SELECT mrp_paise FROM items WHERE id = ?", (st["item_id"],)).fetchone()[0]
                _change(c, txn, st["item_id"], "mrp_paise", old, st["after"])
            elif op == "set_reorder_level":
                old = c.execute("SELECT reorder_level FROM items WHERE id = ?", (st["item_id"],)).fetchone()[0]
                _change(c, txn, st["item_id"], "reorder_level", old, st["after"])
            elif op == "set_alias":
                old = c.execute("SELECT aliases FROM items WHERE id = ?", (st["item_id"],)).fetchone()[0]
                al = json.loads(old or "[]")
                if st["alias"] not in al:
                    _change(c, txn, st["item_id"], "aliases", old, json.dumps(al + [st["alias"]], ensure_ascii=False))
            elif op == "adjust_stock":
                c.execute("""INSERT INTO stock_moves (txn_id, item_id, batch_id, qty, reason, created_at)
                             VALUES (?,?,NULL,?, 'adjust', ?)""", (txn, st["item_id"], st["qty_change"], ledger.now()))
            elif op == "add_item":
                n = st["new_item"]
                iid = c.execute("""INSERT INTO items (name, aliases, unit, mrp_paise, cost_paise, gst_rate, reorder_level)
                                   VALUES (?, '[]', ?, ?, ?, ?, 5)""",
                                (n["name"], n["unit"], n["mrp_paise"], round(n["taxable_paise"] * 0.72), n["gst_rate"])).lastrowid
                c.execute("""INSERT INTO item_changes (txn_id, item_id, field, old_value, new_value, created_at)
                             VALUES (?,?, 'active', 'null', '1', ?)""", (txn, iid, ledger.now()))
                if n["qty"]:
                    c.execute("""INSERT INTO stock_moves (txn_id, item_id, batch_id, qty, reason, created_at)
                                 VALUES (?,?,NULL,?, 'opening', ?)""", (txn, iid, n["qty"], ledger.now()))
            elif op == "record_payment":
                pay = ledger.compute_payment(st["payment"]["party_id"], st["payment"]["amount_paise"], st["payment"]["mode"])
                if pay["party_kind"] == "customer":
                    ents = [Entry("cash", debit=pay["amount_paise"]),
                            Entry("receivable", credit=pay["amount_paise"], party_id=pay["party_id"])]
                else:
                    ents = [Entry("payable", debit=pay["amount_paise"], party_id=pay["party_id"]),
                            Entry("cash", credit=pay["amount_paise"])]
                ledger._post(c, txn, ents, "plan", None, f"Payment {pay['party_name']}")
            elif op == "waiver" or op == "waive_udhaar":
                w = st["waiver"]
                fresh = ledger.compute_waiver(None if w.get("all") else [p["party_id"] for p in w["parties"]])
                if not fresh["parties"]:
                    raise LedgerError("nothing to waive")
                ents = [Entry("receivable", credit=p["balance_paise"], party_id=p["party_id"]) for p in fresh["parties"]]
                ents.append(Entry("udhaar_waived", debit=fresh["total_paise"]))
                ledger._post(c, txn, ents, "plan", None, "Udhaar waived")
            elif op == "journal":
                ledger._post(c, txn, [Entry(l["account"], debit=l["debit_paise"], credit=l["credit_paise"], party_id=l["party_id"])
                                      for l in st["lines"]], "plan", None, st["narration"][:120])
        c.execute("INSERT INTO plan_txns (txn_id, summary, draft_id, created_at) VALUES (?,?,?,?)",
                  (txn, summary[:200], draft_id, ledger.now()))
    matching.invalidate()
    return {"txn_id": txn, "steps": len(payload["steps"])}


def reverse(c, plan_txn: str, new_txn: str) -> None:
    """Called inside ledger.reverse_txn's transaction: restore catalogue fields."""
    rows = c.execute("""SELECT * FROM item_changes WHERE txn_id = ? AND reverses_txn IS NULL ORDER BY id DESC""",
                     (plan_txn,)).fetchall()
    for r in rows:
        old = json.loads(r["old_value"])
        if r["field"] == "active" and old is None:
            old = 0                                    # undoing add_item deactivates the item
        if r["field"] not in ITEM_FIELDS:
            continue
        c.execute(f"UPDATE items SET {r['field']} = ? WHERE id = ?", (old, r["item_id"]))
        c.execute("""INSERT INTO item_changes (txn_id, item_id, field, old_value, new_value, reverses_txn, created_at)
                     VALUES (?,?,?,?,?,?,?)""", (new_txn, r["item_id"], r["field"], r["new_value"], json.dumps(old),
                                                 plan_txn, ledger.now()))
    c.execute("UPDATE plan_txns SET reversed_by = ? WHERE txn_id = ?", (new_txn, plan_txn))
    matching.invalidate()
