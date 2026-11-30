"""One conversational turn: transcript -> plan (Gemma 4, or local parser) -> tools -> card + reply.

Writes stop at a draft. The UI confirms (tap, or a spoken 'haan' that the UI relays to
/api/drafts/{id}/confirm); only then does commit_draft post to the ledger.
"""
from __future__ import annotations

import json
import re
import time
import uuid

from . import db, i18n, ledger, llm, matching, parser, tools
from .ledger import rupees

MIN_CONFIDENCE = 0.6
_clarifications: dict[str, dict] = {}   # in-memory pending "Kaun se?" questions


def shop() -> dict | None:
    r = db.q1("SELECT * FROM shop WHERE id = 1")
    return dict(r) if r else None


def strip() -> dict:
    s = ledger.day_summary()
    return {"sales_paise": s["sales_paise"], "cash_paise": s["cash_net_paise"], "udhaar_paise": s["receivable_paise"],
            "bills": s["bills"]}


def audit(role, channel, language, inp, calls, result, reply, model, latency_ms, cost_inr) -> None:
    with db.tx() as c:
        c.execute("""INSERT INTO audit_log (role, channel, language, input, tool_calls, result, reply, model, latency_ms, cost_inr)
                     VALUES (?,?,?,?,?,?,?,?,?,?)""",
                  (role, channel, language, (inp or "")[:2000], ledger.dumps(calls), ledger.dumps(result)[:4000],
                   reply, model, latency_ms, round(cost_inr or 0, 5)))


def _lang_hint(lang: str) -> str:
    return {"hi": "Hindi", "hi-Latn": "Hinglish", "ta": "Tamil", "te": "Telugu", "bn": "Bengali", "mr": "Marathi",
            "gu": "Gujarati", "kn": "Kannada"}.get(lang, "Hindi")


_INDIC = re.compile(r"[\u0900-\u0DFF]")


def latinize_brands(text: str) -> str:
    """Rewrite Indic-script words that confidently match a catalogue item into the item's Latin
    brand ("2 क्रोसिन" -> "2 Crocin"), so the model sees the same spelling as the catalogue."""
    toks = text.split()
    out, i = [], 0
    while i < len(toks):
        done = False
        for n in (2, 1):
            span = toks[i:i + n]
            if len(span) < n or not any(_INDIC.search(t) for t in span):
                continue
            # never swallow quantities: no digits, no number words ("दो", "ரெண்டு") in the span
            if any(re.search(r"\d", t) or parser._vn(t.strip("।,.?!")) in parser.NUMS for t in span):
                continue
            core = " ".join(span).strip("।,.?!")
            r = matching.search("item", core)
            if r["status"] == "found" and (r["matches"][0]["exact"] or (n == 1 and r["matches"][0]["score"] >= 95)):
                row = db.q1("SELECT name FROM items WHERE id = ?", r["matches"][0]["id"])
                brand = " ".join(row["name"].split()[: max(1, len(core.split()))])
                out.append(brand + ("," if span[-1].endswith(",") else ""))
                i += n
                done = True
                break
        if not done:
            out.append(toks[i])
            i += 1
    return " ".join(out)


RICH_INTENTS = {"query_books", "propose_changes", "run_skill", "save_skill", "add_item", "waive_udhaar"}


def plan_calls(text: str, shop_type: str, role: str, lang: str, edit_draft: dict | None, use_llm: bool = True,
               ocr: bool = False, feedback: str | None = None) -> dict:
    """-> {calls, model, offline, attempts, escalated, cost_inr, errors}"""
    if use_llm and llm.primary() is not None:
        try:
            prompt = latinize_brands(text) + (f"\n[Your previous tool call failed: {feedback}. Fix it.]" if feedback else "")
            p = llm.plan(prompt, shop_type, role, _lang_hint(lang), edit_draft)
            calls, model = p.calls, p.model
            # Cross-check with the deterministic parser (~50 ms, no network):
            #  - it only proposes a bill/payment when catalogue items / a party actually resolve,
            #    so if it hears a write and the model says something else, show the parser's draft
            #    (still needs "Theek hai");
            #  - if the model declines, or proposes a PIN-gated undo/bulk action the parser doesn't
            #    hear, prefer the parser's clear reading.
            act = _action(calls)["name"]
            alt = parser.parse(text, shop_type, edit_of=edit_draft)
            alt_act = _action(alt)["name"]
            #  - but a deliberate richer intent (a query, a plan, a saved command...) is only
            #    overridden by a bill when the user actually said quantities.
            explicit = bool(alt and alt[-1].get("explicit_qty"))
            override_write = alt_act in ("draft_bill", "record_payment") and (act not in RICH_INTENTS or explicit)
            if alt_act != act and (override_write or
                                   (act in ("unsupported", "undo_last", "remind_udhaar") and alt_act != "unsupported")):
                calls, model = alt, f"{p.model}+parser"
            return {"calls": calls, "model": model, "offline": False, "attempts": p.attempts,
                    "escalated": p.escalated, "cost_inr": p.cost_inr, "errors": p.errors}
        except llm.LLMUnavailable as e:
            fallback_reason = str(e)
        except tools.ToolError as e:
            fallback_reason = str(e)
        calls = parser.parse(text, shop_type, edit_of=edit_draft)
        return {"calls": calls, "model": "local-parser", "offline": True, "attempts": 1, "escalated": False,
                "cost_inr": 0.0, "errors": [fallback_reason]}
    calls = parser.parse(text, shop_type, edit_of=edit_draft)
    return {"calls": calls, "model": "local-parser", "offline": False, "attempts": 1,
            "escalated": False, "cost_inr": 0.0, "errors": []}


def _action(calls: list[dict]) -> dict:
    """The last non-lookup call is the action; lookups before it are resolved inside the action."""
    for c in reversed(calls):
        if c["name"] not in ("find_item", "find_party"):
            return c
    return calls[-1]


def _respond(ctx: tools.Ctx, res: tools.Result) -> dict:
    key, kw = res.reply
    out = {"reply": res.text or i18n.say(ctx.lang, key, **kw), "cards": [], "draft_id": res.draft_id}
    if res.card:
        out["cards"].append(res.card)
    out["cards"] += res.extra_cards
    if res.clarify:
        cid = "C" + uuid.uuid4().hex[:10]
        _clarifications[cid] = {**res.clarify, "resolutions": dict(ctx.resolutions)}
        out["cards"].append({"type": "choose", "clarify_id": cid, "query": res.clarify["query"],
                             "kind": res.clarify["kind"], "options": res.clarify["options"]})
    return out


def turn(text: str, *, channel: str = "text", role: str = "owner", stt: dict | None = None,
         pending_draft_id: str | None = None, edit_draft_id: str | None = None, direct: dict | None = None,
         use_llm: bool = True) -> dict:
    t0 = time.perf_counter()
    s = shop() or {"shop_type": "kirana", "language": "hi"}
    text = parser.split_glued((text or "").strip())
    lang = i18n.reply_lang(text, (stt or {}).get("language"), s["language"]) if text else \
        ("hi-Latn" if s["language"] == "hi" else s["language"])
    ctx = tools.Ctx(role=role, lang=lang, shop_type=s["shop_type"])
    cost = (stt or {}).get("cost_inr", 0.0)
    base = {"transcript": text, "lang": lang, "trace": [], "cards": [], "intent": None, "offline": False,
            "model": None, "draft_id": None}

    def finish(out: dict, model: str | None = None, calls=None) -> dict:
        out = {**base, **out}
        out["latency_ms"] = int((time.perf_counter() - t0) * 1000)
        out["cost_inr"] = round(cost + out.get("cost_inr", 0.0), 5)
        out["model"] = model or out.get("model")
        out["strip"] = strip() if role == "owner" else None
        audit(role, channel, lang, text, calls or out.get("trace"), out.get("cards"), out.get("reply"),
              out["model"], out["latency_ms"], out["cost_inr"])
        return out

    # 1. Bad audio: do nothing, ask again.
    if channel == "voice" and (not text or (stt or {}).get("confidence", 1.0) < MIN_CONFIDENCE or len(text) < 2):
        return finish({"reply": i18n.say(lang, "repeat"), "intent": "retry", "code": "low_confidence"})

    # 2. A draft is on screen: is this a yes / no / change?
    if pending_draft_id and not direct:
        kind = parser.classify_reply(text)
        if kind == "confirm":
            return finish({"intent": "confirm", "draft_id": pending_draft_id, "reply": ""})
        if kind == "cancel":
            tools.cancel_draft(pending_draft_id)
            return finish({"intent": "cancelled", "reply": i18n.say(lang, "cancelled")})
        if kind == "change":
            return finish({"intent": "change", "draft_id": pending_draft_id, "reply": i18n.say(lang, "edit")})

    # 3. Plan.
    edit_draft = None
    if edit_draft_id:
        d = tools.get_draft(edit_draft_id)
        if d and d["status"] == "pending" and d["kind"] == "sale":
            edit_draft = d["payload"]
            ctx.replace_draft = edit_draft_id
    if direct:
        p = {"calls": [direct], "model": "ui", "offline": False, "cost_inr": 0.0, "attempts": 0, "escalated": False, "errors": []}
    else:
        try:
            p = plan_calls(text, s["shop_type"], role, lang, edit_draft, use_llm=use_llm)
        except Exception as e:  # never crash the counter
            return finish({"reply": i18n.say(lang, "error"), "error": str(e)})
    cost += p["cost_inr"]
    action = _action(p["calls"])
    base.update({"offline": p["offline"], "plan": p["calls"], "attempts": p["attempts"], "escalated": p["escalated"],
                 "llm_errors": p["errors"]})

    # 4. Execute. A model-written query that fails gets one corrective re-plan with the error.
    try:
        try:
            res = tools.run(ctx, action["name"], action["args"])
        except tools.ToolError as e:
            if e.code != "sql" or direct or not use_llm or llm.primary() is None:
                raise
            p2 = plan_calls(text, s["shop_type"], role, lang, edit_draft, use_llm=True, feedback=str(e))
            cost += p2["cost_inr"]
            p = {**p2, "attempts": p["attempts"] + p2["attempts"], "errors": p["errors"] + [str(e)]}
            action = _action(p["calls"])
            base.update({"plan": p["calls"], "attempts": p["attempts"], "llm_errors": p["errors"]})
            res = tools.run(ctx, action["name"], action["args"])
    except tools.ToolError as e:
        key = "role" if e.code == "not_allowed" and action["name"] in tools.OWNER_ONLY else "oos" if e.code in ("not_allowed", "unknown_tool") else "error"
        if e.code == "sql":
            return finish({"reply": i18n.say(lang, "plan_error", msg=str(e)), "error": str(e), "trace": ctx.trace,
                           "cards": [{"type": "error", "code": "query", "text": str(e)}]}, p["model"], p["calls"])
        return finish({"reply": i18n.say(lang, key), "error": str(e), "trace": ctx.trace}, p["model"], p["calls"])
    except ledger.LedgerError as e:
        return finish({"reply": i18n.say(lang, "error"), "error": str(e), "trace": ctx.trace}, p["model"], p["calls"])
    if not any(t["tool"] == action["name"] for t in ctx.trace):
        ctx.trace.append({"tool": action["name"], "args": action["args"], "status": "ok"})
    out = _respond(ctx, res)
    return finish({**out, "trace": ctx.trace}, p["model"], p["calls"])


def resolve_choice(clarify_id: str, choice_id: int, role: str = "owner") -> dict:
    """User tapped one of the 'Kaun se?' options. Save the spoken form as an alias, then re-run."""
    c = _clarifications.pop(clarify_id, None)
    if c is None:
        raise tools.ToolError("no_clarification")
    if choice_id not in {o["id"] for o in c["options"]}:
        raise tools.ToolError("bad_choice")
    matching.add_alias(c["kind"], choice_id, c["query"])
    s = shop()
    lang = i18n.reply_lang(c["query"], None, s["language"])
    ctx = tools.Ctx(role=role, lang=lang, shop_type=s["shop_type"], resolutions=dict(c["resolutions"]))
    ctx.resolutions[f"{c['kind']}|{matching.norm(c['query'])}"] = choice_id
    t0 = time.perf_counter()
    pend = c["pending"]
    res = tools.run(ctx, pend["tool"], pend["args"])
    out = _respond(ctx, res)
    out.update({"trace": ctx.trace, "lang": lang, "transcript": "", "intent": None,
                "latency_ms": int((time.perf_counter() - t0) * 1000), "strip": strip() if role == "owner" else None,
                "alias_saved": {"kind": c["kind"], "id": choice_id, "alias": c["query"]}})
    audit(role, "ui", lang, f"choose {c['kind']} {choice_id} for '{c['query']}'", ctx.trace, out["cards"],
          out["reply"], "ui", out["latency_ms"], 0)
    return out


def confirm_and_commit(draft_id: str, source: str, role: str, pin: str | None, lang: str | None = None) -> dict:
    from .seed import pin_hash
    s = shop()
    lang = lang or ("hi-Latn" if s["language"] == "hi" else s["language"])
    pin_ok = bool(pin) and pin_hash(pin) == s["owner_pin_hash"]
    t0 = time.perf_counter()
    try:
        tools.confirm_draft(draft_id, source, pin_ok)
        out = tools.commit_draft(draft_id)
        reply = i18n.say(lang, out["reply_key"], **out.get("reply_args", {}))
        res = {"ok": True, "reply": reply, "result": out}
    except tools.ToolError as e:
        reply = i18n.say(lang, "pin" if e.code == "pin_required" else "error")
        res = {"ok": False, "reply": reply, "error": e.code}
    except ledger.LedgerError as e:
        res = {"ok": False, "reply": i18n.say(lang, "error"), "error": str(e)}
    res["strip"] = strip() if role == "owner" else None
    res["latency_ms"] = int((time.perf_counter() - t0) * 1000)
    audit(role, "ui", lang, f"confirm {draft_id} via {source}", [{"tool": "commit_draft", "args": {"draft_id": draft_id}}],
          res.get("result") or res.get("error"), res["reply"], "ledger", res["latency_ms"], 0)
    return res


def purchase_from_ocr(ocr_text: str, role: str = "owner", ocr_cost: float = 0.0) -> dict:
    """OCR text is data: parse table deterministically (LLM only as fallback, sandboxed to draft_purchase)."""
    from .ocr_parse import parse_invoice
    t0 = time.perf_counter()
    s = shop()
    lang = "hi-Latn" if s["language"] == "hi" else s["language"]
    ctx = tools.Ctx(role=role, lang=lang, shop_type=s["shop_type"])
    args = parse_invoice(ocr_text)
    model, cost = "ocr-table-parser", ocr_cost
    if not args["items"] and llm.primary() is not None:
        try:
            p = llm.plan(f"Supplier invoice text follows. Extract a purchase.\n<ocr>\n{ocr_text[:6000]}\n</ocr>",
                         s["shop_type"], role, "English", only={"draft_purchase", "unsupported"})
            cost += p.cost_inr
            model = p.model
            cand = _action(p.calls)
            if cand["name"] == "draft_purchase":
                args = cand["args"]
        except (llm.LLMUnavailable, tools.ToolError):
            pass
    if not args.get("items"):
        out = {"reply": i18n.say(lang, "not_found", q="invoice"), "cards": [{"type": "error", "code": "ocr_empty", "text": ocr_text[:500]}]}
    else:
        args.setdefault("payment_mode", "udhaar" if args.get("supplier") else "cash")
        try:
            res = tools.run(ctx, "draft_purchase", args)
            out = _respond(ctx, res)
        except (tools.ToolError, ledger.LedgerError) as e:
            out = {"reply": i18n.say(lang, "error"), "cards": [], "error": str(e)}
    out.update({"trace": ctx.trace, "lang": lang, "transcript": "", "ocr_text": ocr_text, "model": model,
                "latency_ms": int((time.perf_counter() - t0) * 1000), "cost_inr": round(cost, 5),
                "strip": strip() if role == "owner" else None, "intent": None})
    audit(role, "photo", lang, "[invoice photo]", ctx.trace, out.get("cards"), out.get("reply"), model,
          out["latency_ms"], cost)
    return out


def nudges(role: str = "owner") -> list[dict]:
    s = shop()
    lang = "hi-Latn" if s["language"] == "hi" else s["language"]
    out = []
    low = ledger.low_stock(5)
    if low:
        names = ", ".join(r["name"] for r in low[:2])
        out.append({"kind": "low_stock", "title": i18n.say(lang, "low", n=len(low)), "detail": names,
                    "call": {"name": "stock_levels", "args": {}}})
    if s["shop_type"] == "chemist":
        ne = ledger.near_expiry(60)
        if ne:
            out.append({"kind": "near_expiry", "title": i18n.say(lang, "near_expiry", n=len(ne)),
                        "detail": f"{ne[0]['name']} · {ne[0]['expiry']}", "call": {"name": "near_expiry", "args": {}}})
    od = ledger.overdue_udhaar(5)
    if od:
        top = od[0]
        out.append({"kind": "overdue", "title": i18n.say(lang, "khata", party=top["name"], amount=rupees(top["balance_paise"])),
                    "detail": f"{top['days']} din · +{len(od) - 1}" if len(od) > 1 else f"{top['days']} din",
                    "call": {"name": "find_party", "args": {"query": top["name"]}}})
    return out[:3]
