"""Tool registry: JSON schemas, shop-type tool packs, role allow-list, implementations.

Tools return a structured result. Every number in a result comes from ledger.py.
Writes only ever create drafts; commit_draft is the only path into the ledger and it
refuses any draft the UI has not confirmed.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field

import jsonschema

from . import db, ledger, matching
from .ledger import rupees

# ---------------------------------------------------------------- schemas

_ITEM_LINE = {
    "type": "object",
    "properties": {"name": {"type": "string", "minLength": 1, "maxLength": 80},
                   "qty": {"type": "number", "exclusiveMinimum": 0, "maximum": 10000}},
    "required": ["name", "qty"], "additionalProperties": False,
}
_PURCHASE_LINE = {
    "type": "object",
    "properties": {"name": {"type": "string", "minLength": 1, "maxLength": 80},
                   "qty": {"type": "number", "exclusiveMinimum": 0, "maximum": 100000},
                   "rate": {"type": "number", "minimum": 0, "description": "purchase rate per unit in rupees, excl. GST"},
                   "mrp": {"type": "number", "minimum": 0, "description": "printed MRP per unit in rupees, if on the invoice"},
                   "gst_rate": {"type": "number", "enum": [0, 3, 5, 12, 18, 28, 40]},
                   "batch_no": {"type": "string", "maxLength": 30},
                   "expiry": {"type": "string", "pattern": r"^\d{4}-\d{2}(-\d{2})?$"}},
    "required": ["name", "qty"], "additionalProperties": False,
}

SCHEMAS: dict[str, dict] = {
    "find_item": {
        "description": "Look up an item in the shop catalogue by spoken name or brand.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 80}},
                       "required": ["query"], "additionalProperties": False}},
    "find_party": {
        "description": "ONLY for questions about a person's khata/udhaar balance (\"Gupta ji ka khata kitna hai?\"). Never use it for a bill or a payment.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 80}},
                       "required": ["query"], "additionalProperties": False}},
    "draft_bill": {
        "description": "Prepare a sales bill for confirmation. Put the customer's name (as spoken) in party whenever one is said. Item names exactly as spoken; quantities as numbers.",
        "parameters": {"type": "object", "properties": {
            "party": {"type": "string", "maxLength": 80, "description": "customer name if spoken"},
            "items": {"type": "array", "items": _ITEM_LINE, "minItems": 1, "maxItems": 30},
            "payment_mode": {"type": "string", "enum": ["cash", "udhaar", "upi"]}},
            "required": ["items", "payment_mode"], "additionalProperties": False,
            "if": {"properties": {"payment_mode": {"const": "udhaar"}}},
            "then": {"required": ["party"], "description": "an udhaar bill must name the customer"}}},
    "commit_draft": {
        "description": "Post a confirmed draft to the books.",
        "parameters": {"type": "object", "properties": {"draft_id": {"type": "string", "pattern": "^D[0-9a-f]{12}$"}},
                       "required": ["draft_id"], "additionalProperties": False}},
    "record_payment": {
        "description": "Money received from a customer (jama, diye, mile, paid, kodutha, dilen...) or paid to a supplier. Party name as spoken, amount in rupees.",
        "parameters": {"type": "object", "properties": {
            "party": {"type": "string", "minLength": 1, "maxLength": 80},
            "amount": {"type": "number", "exclusiveMinimum": 0, "maximum": 10000000, "description": "rupees"},
            "mode": {"type": "string", "enum": ["cash", "upi"]}},
            "required": ["party", "amount"], "additionalProperties": False}},
    "stock_levels": {
        "description": "Stock of one item, or the list of items running low if no item is given.",
        "parameters": {"type": "object", "properties": {"item": {"type": "string", "maxLength": 80}},
                       "additionalProperties": False}},
    "day_summary": {
        "description": "Today's (or a date's) sales, cash, udhaar and bill count.",
        "parameters": {"type": "object", "properties": {"date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}},
                       "additionalProperties": False}},
    "sales_insights": {
        "description": "Best-selling items over the last N days.",
        "parameters": {"type": "object", "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 90}},
                       "additionalProperties": False}},
    "draft_purchase": {
        "description": "Prepare a purchase (stock-in) from a supplier invoice for confirmation.",
        "parameters": {"type": "object", "properties": {
            "supplier": {"type": "string", "maxLength": 80},
            "items": {"type": "array", "items": _PURCHASE_LINE, "minItems": 1, "maxItems": 60},
            "payment_mode": {"type": "string", "enum": ["cash", "udhaar", "upi"]}},
            "required": ["items"], "additionalProperties": False}},
    "undo_last": {
        "description": "Reverse the last bill, purchase or payment (needs owner PIN).",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}},
    "waive_udhaar": {
        "description": "Waive / write off (maaf) udhaar: one customer's whole balance, or all customers' if all=true. Needs owner PIN.",
        "parameters": {"type": "object", "properties": {
            "party": {"type": "string", "minLength": 1, "maxLength": 80},
            "all": {"type": "boolean", "description": "true only when the user says all/saare/sab"}},
            "additionalProperties": False,
            "anyOf": [{"required": ["party"]}, {"required": ["all"], "properties": {"all": {"const": True}}}]}},
    "add_item": {
        "description": "Add a NEW item to the shop catalogue (naya item jodo / add karo) with its selling price in rupees.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "minLength": 1, "maxLength": 80},
            "price": {"type": "number", "exclusiveMinimum": 0, "maximum": 1000000, "description": "selling price (MRP) per unit, rupees"},
            "qty": {"type": "number", "minimum": 0, "maximum": 100000, "description": "opening stock, if said"},
            "unit": {"type": "string", "maxLength": 12},
            "gst_rate": {"type": "number", "enum": [0, 3, 5, 12, 18, 28, 40]}},
            "required": ["name", "price"], "additionalProperties": False}},
    "add_party": {
        "description": "Open a NEW khata (account) for a customer or supplier: 'Rakesh Varma ka naya khata kholo'.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "minLength": 2, "maxLength": 80},
            "phone": {"type": "string", "pattern": "^[6-9]\\d{9}$"},
            "kind": {"type": "string", "enum": ["customer", "supplier"]}},
            "required": ["name"], "additionalProperties": False}},
    "query_books": {
        "description": "Answer ANY question about the shop's books that no other tool covers (sales of an item in a "
                       "period, a customer's purchases, GST totals, items not sold, margins...). Write ONE read-only "
                       "SQLite SELECT using the schema in the system prompt; the database computes the numbers.",
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string", "minLength": 1, "maxLength": 200, "description": "the question, in English"},
            "sql": {"type": "string", "minLength": 6, "maxLength": 2000}},
            "required": ["question", "sql"], "additionalProperties": False}},
    "propose_changes": {
        "description": "Make any change to the books that no other tool covers, composed from safe steps: set_price, "
                       "set_alias, set_reorder_level, adjust_stock (damaged/expired/count correction), add_item, "
                       "record_payment, waive_udhaar, journal (e.g. shop expense paid in cash: Dr shop_expenses, Cr cash). "
                       "Use several steps for several changes. Nothing happens until the owner confirms.",
        "parameters": {"type": "object", "properties": {
            "summary": {"type": "string", "minLength": 1, "maxLength": 160, "description": "one line, English"},
            "steps": {"type": "array", "minItems": 1, "maxItems": 10, "items": None}},
            "required": ["summary", "steps"], "additionalProperties": False}},
    "run_skill": {
        "description": "Run a command the owner saved earlier, by its name.",
        "parameters": {"type": "object", "properties": {"name": {"type": "string", "minLength": 1, "maxLength": 60}},
                       "required": ["name"], "additionalProperties": False}},
    "save_skill": {
        "description": "Save what was just done (the previous request) as a named voice command, e.g. "
                       "'isko din band naam se save karo' -> name='din band'.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "minLength": 2, "maxLength": 60},
            "calls": {"type": "array", "minItems": 1, "maxItems": 5, "description": "optional: build the command from these tool calls",
                      "items": {"type": "object", "properties": {"name": {"type": "string", "maxLength": 40},
                                                                 "args": {"type": "object"}},
                                "required": ["name"], "additionalProperties": False}}},
            "required": ["name"], "additionalProperties": False}},
    "remind_udhaar": {
        "description": "Prepare WhatsApp reminders to all customers with overdue udhaar (bulk message, needs owner PIN).",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}},
    "near_expiry": {
        "description": "Medicine batches expiring within N days.",
        "parameters": {"type": "object", "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 365}},
                       "additionalProperties": False}},
    "substitutes_by_salt": {
        "description": "Other medicines in stock with the same salt/composition.",
        "parameters": {"type": "object", "properties": {"item": {"type": "string", "minLength": 1, "maxLength": 80}},
                       "required": ["item"], "additionalProperties": False}},
    "unsupported": {
        "description": "Use when the request is outside what these tools can do.",
        "parameters": {"type": "object", "properties": {"reason": {"type": "string", "maxLength": 200}},
                       "additionalProperties": False}},
}

CORE = ["find_item", "find_party", "draft_bill", "commit_draft", "record_payment", "stock_levels", "day_summary",
        "waive_udhaar", "add_item", "add_party", "query_books", "propose_changes", "run_skill", "save_skill",
        "sales_insights", "draft_purchase", "undo_last", "remind_udhaar", "unsupported"]
PACKS = {"chemist": ["near_expiry", "substitutes_by_salt"], "kirana": [], "wholesale": [], "restaurant": [], "general": []}
OWNER_ONLY = {"day_summary", "sales_insights", "query_books", "save_skill"}
# Tools the model may call. commit_draft is executed only by the server after a UI confirmation.
MODEL_HIDDEN = {"commit_draft", "find_item"}  # draft_bill/stock_levels resolve item names themselves


def allowed_tools(shop_type: str, role: str) -> list[str]:
    names = CORE + PACKS.get(shop_type, [])
    if role != "owner":
        names = [n for n in names if n not in OWNER_ONLY]
    return names


def openai_tools(shop_type: str, role: str, only: set[str] | None = None) -> list[dict]:
    from . import skills
    out = []
    for n in allowed_tools(shop_type, role):
        if n in MODEL_HIDDEN or (only and n not in only):
            continue
        desc = SCHEMAS[n]["description"]
        if n == "run_skill":
            names = [s["name"] for s in skills.all_skills()]
            if not names:
                continue
            desc += " Saved commands: " + "; ".join(names[:40])
        out.append({"type": "function", "function": {"name": n, "description": desc,
                                                  "parameters": _model_schema(SCHEMAS[n]["parameters"])}})
    return out


def _model_schema(sch):
    """Copy of a schema for the model API: drops conditional keywords some providers reject
    (allOf/anyOf/if/then). The server still validates every call against the FULL schema."""
    if isinstance(sch, dict):
        return {k: _model_schema(v) for k, v in sch.items() if k not in ("allOf", "anyOf", "oneOf", "if", "then", "else")}
    if isinstance(sch, list):
        return [_model_schema(x) for x in sch]
    return sch


class ToolError(Exception):
    def __init__(self, code: str, msg: str = ""):
        super().__init__(msg or code)
        self.code = code


def validate(name: str, args: dict, shop_type: str, role: str) -> None:
    """Allow-list + JSON-schema validation. Raises ToolError."""
    if name not in SCHEMAS:
        raise ToolError("unknown_tool", f"unknown tool {name}")
    if name not in allowed_tools(shop_type, role):
        raise ToolError("not_allowed", f"tool {name} not allowed for {role}/{shop_type}")
    try:
        jsonschema.validate(args, SCHEMAS[name]["parameters"])
    except jsonschema.ValidationError as e:
        raise ToolError("schema", f"{name}: {e.message}") from None


# ---------------------------------------------------------------- execution context / results

@dataclass
class Ctx:
    role: str = "owner"
    lang: str = "hi-Latn"
    shop_type: str = "chemist"
    resolutions: dict = field(default_factory=dict)   # {"party|<query>": id, "item|<query>": id}
    trace: list = field(default_factory=list)         # [{tool, args, status}]
    replace_draft: str | None = None


@dataclass
class Result:
    reply: tuple[str, dict]                # (template key, kwargs)
    card: dict | None = None
    draft_id: str | None = None
    clarify: dict | None = None            # choose-one card payload
    text: str | None = None                # pre-rendered reply (run_skill joins several)
    extra_cards: list = field(default_factory=list)


def party_display(row) -> str:
    if row["kind"] == "supplier":
        return row["name"]
    aliases = json.loads(row["aliases"] or "[]")
    latin = [a for a in aliases if a.isascii()]
    return latin[0] if latin else row["name"]


def _qty(q: float) -> str:
    return str(int(q)) if float(q).is_integer() else f"{q:g}"


# ---------------------------------------------------------------- resolution helpers

def _resolve(ctx: Ctx, kind: str, query: str, tool_name: str, args: dict, party_kind: str | None = None):
    """-> (id, None) or (None, Result) when ambiguous / not found."""
    key = f"{kind}|{matching.norm(query)}"
    if key in ctx.resolutions:
        return ctx.resolutions[key], None
    res = matching.search(kind, query, party_kind=party_kind)
    ctx.trace.append({"tool": f"find_{kind}", "args": {"query": query}, "status": res["status"],
                      "matches": [m["name"] for m in res["matches"]]})
    if res["status"] == "found":
        return res["matches"][0]["id"], None
    if res["status"] == "ambiguous":
        opts = [{"id": m["id"], "name": m["name"]} for m in res["matches"]]
        if kind == "item":
            for o in opts:
                r = db.q1("SELECT mrp_paise, unit FROM items WHERE id = ?", o["id"])
                o["detail"] = f"Rs {rupees(r['mrp_paise'])} / {r['unit']} · stock {_qty(ledger.stock_on_hand(o['id']))}"
        if kind == "party":
            for o in opts:
                r = db.q1("SELECT * FROM parties WHERE id = ?", o["id"])
                o["detail"] = f"Rs {rupees(ledger.party_balance(o['id']))}" + (f" · {r['phone'][-4:]}" if r["phone"] else "")
        return None, Result(reply=("which", {"q": query}),
                            clarify={"kind": kind, "query": query, "options": opts,
                                     "pending": {"tool": tool_name, "args": args}})
    return None, Result(reply=("not_found", {"q": query}), card={"type": "error", "text": query, "code": "not_found"})


# ---------------------------------------------------------------- drafts

def _save_draft(kind: str, payload: dict, requires_pin: bool, replace: str | None) -> str:
    did = "D" + uuid.uuid4().hex[:12]
    with db.tx() as c:
        if replace:
            c.execute("UPDATE drafts SET status='cancelled' WHERE id = ? AND status IN ('pending','confirmed')", (replace,))
        c.execute("INSERT INTO drafts (id, kind, payload, requires_pin) VALUES (?,?,?,?)",
                  (did, kind, ledger.dumps(payload), 1 if requires_pin else 0))
    return did


def get_draft(draft_id: str) -> dict | None:
    r = db.q1("SELECT * FROM drafts WHERE id = ?", draft_id)
    if r is None:
        return None
    d = dict(r)
    d["payload"] = json.loads(d["payload"])
    return d


def confirm_draft(draft_id: str, source: str, pin_ok: bool) -> dict:
    """Called only by the UI endpoint (tap or spoken 'haan' relayed by the UI)."""
    d = get_draft(draft_id)
    if d is None:
        raise ToolError("no_draft")
    if d["status"] != "pending":
        raise ToolError("bad_state", f"draft is {d['status']}")
    if d["requires_pin"] and not pin_ok:
        raise ToolError("pin_required")
    with db.tx() as c:
        c.execute("UPDATE drafts SET status='confirmed', confirmed_at=datetime('now','localtime'), confirmed_by=? "
                  "WHERE id = ? AND status='pending'", (source, draft_id))
    return d


def cancel_draft(draft_id: str) -> None:
    with db.tx() as c:
        c.execute("UPDATE drafts SET status='cancelled' WHERE id = ? AND status IN ('pending','confirmed')", (draft_id,))


# ---------------------------------------------------------------- tool implementations

def t_find_item(ctx: Ctx, query: str) -> Result:
    res = matching.search("item", query)
    ctx.trace.append({"tool": "find_item", "args": {"query": query}, "status": res["status"]})
    if res["status"] == "not_found":
        return Result(reply=("not_found", {"q": query}))
    if res["status"] == "ambiguous":
        return Result(reply=("which", {"q": query}),
                      clarify={"kind": "item", "query": query, "options": [{"id": m["id"], "name": m["name"]} for m in res["matches"]],
                               "pending": {"tool": "stock_levels", "args": {"item": query}}})
    return _stock_of(res["matches"][0]["id"])


def t_find_party(ctx: Ctx, query: str) -> Result:
    pid, stop = _resolve(ctx, "party", query, "find_party", {"query": query})
    if stop:
        return stop
    p = db.q1("SELECT * FROM parties WHERE id = ?", pid)
    bal = ledger.party_balance(pid)
    recent = db.q("""SELECT number, total_paise, payment_mode, created_at FROM invoices WHERE party_id = ?
                     AND status='posted' ORDER BY id DESC LIMIT 3""", pid)
    return Result(reply=("khata", {"party": party_display(p), "amount": rupees(abs(bal))}),
                  card={"type": "party", "name": p["name"], "kind": p["kind"], "phone": p["phone"],
                        "balance_paise": bal, "recent": [dict(r) for r in recent]})


def t_draft_bill(ctx: Ctx, items: list[dict], payment_mode: str, party: str | None = None) -> Result:
    args = {"items": items, "payment_mode": payment_mode, **({"party": party} if party else {})}
    pid = None
    if party:
        pid, stop = _resolve(ctx, "party", party, "draft_bill", args, party_kind="customer")
        if stop:
            return stop
    if payment_mode == "udhaar" and pid is None:
        return Result(reply=("which", {"q": "party"}), card={"type": "error", "code": "udhaar_needs_party", "text": ""})
    lines = []
    for it in items:
        iid, stop = _resolve(ctx, "item", it["name"], "draft_bill", args)
        if stop:
            return stop
        existing = next((l for l in lines if l["item_id"] == iid), None)
        if existing:
            existing["qty"] += it["qty"]
        else:
            lines.append({"item_id": iid, "qty": it["qty"], "spoken": it["name"]})
    payload = ledger.compute_sale(pid, lines, payment_mode)
    payload["spoken"] = args
    did = _save_draft("sale", payload, False, ctx.replace_draft)
    ctx.trace.append({"tool": "draft_bill", "args": args, "status": "drafted", "draft_id": did})
    amount = rupees(payload["total_paise"])
    if pid:
        p = db.q1("SELECT * FROM parties WHERE id = ?", pid)
        key = "bill_udhaar" if payment_mode == "udhaar" else "bill_party"
        reply = (key, {"party": party_display(p), "amount": amount})
    else:
        reply = ("bill", {"amount": amount})
    return Result(reply=reply, card={"type": "bill", "draft_id": did, **payload}, draft_id=did)


def t_record_payment(ctx: Ctx, party: str, amount: float, mode: str = "cash") -> Result:
    args = {"party": party, "amount": amount, "mode": mode}
    pid, stop = _resolve(ctx, "party", party, "record_payment", args)
    if stop:
        return stop
    payload = ledger.compute_payment(pid, round(amount * 100), mode)
    did = _save_draft("payment", payload, False, ctx.replace_draft)
    ctx.trace.append({"tool": "record_payment", "args": args, "status": "drafted", "draft_id": did})
    p = db.q1("SELECT * FROM parties WHERE id = ?", pid)
    key = "payment" if p["kind"] == "customer" else "payment_out"
    return Result(reply=(key, {"party": party_display(p), "amount": rupees(payload["amount_paise"])}),
                  card={"type": "payment", "draft_id": did, **payload}, draft_id=did)


def _stock_of(item_id: int) -> Result:
    it = db.q1("SELECT * FROM items WHERE id = ?", item_id)
    qty = ledger.stock_on_hand(item_id)
    return Result(reply=("stock_of", {"name": it["name"], "qty": f"{_qty(qty)} {it['unit']}"}),
                  card={"type": "stock", "items": [{"name": it["name"], "qty": qty, "unit": it["unit"],
                                                    "reorder_level": it["reorder_level"], "mrp_paise": it["mrp_paise"],
                                                    "batches": [b for b in ledger.batch_stock(item_id) if b["qty"] > 0]}]})


def t_stock_levels(ctx: Ctx, item: str | None = None) -> Result:
    if item:
        iid, stop = _resolve(ctx, "item", item, "stock_levels", {"item": item})
        if stop:
            return stop
        return _stock_of(iid)
    low = ledger.low_stock()
    if not low:
        return Result(reply=("stock_ok", {}), card={"type": "low_stock", "items": []})
    return Result(reply=("low", {"n": len(low)}), card={"type": "low_stock", "items": low})


def t_day_summary(ctx: Ctx, date: str | None = None) -> Result:
    s = ledger.day_summary(date)
    return Result(reply=("day", {"amount": rupees(s["sales_paise"]), "n": s["bills"]}), card={"type": "day_summary", **s})


def t_sales_insights(ctx: Ctx, days: int = 7) -> Result:
    s = ledger.sales_insights(days)
    if not s["top"]:
        return Result(reply=("top_none", {}), card={"type": "insights", **s})
    t = s["top"][0]
    unit = db.q1("SELECT unit FROM items WHERE name = ?", t["name"])["unit"]
    return Result(reply=("top", {"name": t["name"], "qty": f"{_qty(t['qty'])} {unit}"}), card={"type": "insights", **s})


def t_draft_purchase(ctx: Ctx, items: list[dict], supplier: str | None = None, payment_mode: str = "udhaar") -> Result:
    args = {"items": items, "payment_mode": payment_mode, **({"supplier": supplier} if supplier else {})}
    sid = None
    if supplier:
        sid, stop = _resolve(ctx, "party", supplier, "draft_purchase", args, party_kind="supplier")
        if stop:
            return stop
    if sid is None:
        payment_mode = "cash"
    lines, unknown = [], []
    for it in items:
        res = matching.search("item", it["name"])
        key = f"item|{matching.norm(it['name'])}"
        if key in ctx.resolutions:
            iid = ctx.resolutions[key]
        elif res["status"] == "found":
            iid = res["matches"][0]["id"]
        elif res["status"] == "ambiguous":
            _, stop = _resolve(ctx, "item", it["name"], "draft_purchase", args)
            return stop
        else:
            if it.get("rate") is None:            # can't stock an item we can't price
                unknown.append(it["name"])
                continue
            line = {"item_id": None, "qty": it["qty"], "rate_paise": round(it["rate"] * 100),
                    "new_item": {"name": it["name"].title() if it["name"].isupper() else it["name"],
                                 "mrp_paise": round(it["mrp"] * 100) if it.get("mrp") else None,
                                 "gst_rate": it.get("gst_rate", 5), "unit": "pc"}}
            for k in ("gst_rate", "batch_no", "expiry"):
                if it.get(k) is not None:
                    line[k] = it[k]
            if line.get("expiry") and len(line["expiry"]) == 7:
                line["expiry"] += "-28"
            lines.append(line)
            continue
        line = {"item_id": iid, "qty": it["qty"]}
        if it.get("rate") is not None:
            line["rate_paise"] = round(it["rate"] * 100)
        for k in ("gst_rate", "batch_no", "expiry"):
            if it.get(k) is not None:
                line[k] = it[k]
        if line.get("expiry") and len(line["expiry"]) == 7:
            line["expiry"] += "-28"
        lines.append(line)
    if not lines:
        return Result(reply=("not_found", {"q": ", ".join(unknown)}), card={"type": "error", "code": "not_found", "text": ", ".join(unknown)})
    payload = ledger.compute_purchase(sid, lines, payment_mode)
    payload["unknown_items"] = unknown
    did = _save_draft("purchase", payload, False, ctx.replace_draft)
    ctx.trace.append({"tool": "draft_purchase", "args": args, "status": "drafted", "draft_id": did})
    party = payload.get("party_name") or "—"
    if sid:
        party = party_display(db.q1("SELECT * FROM parties WHERE id = ?", sid))
    return Result(reply=("purchase", {"party": party, "amount": rupees(payload["total_paise"])}),
                  card={"type": "purchase", "draft_id": did, **payload}, draft_id=did)


def t_undo_last(ctx: Ctx) -> Result:
    last = ledger.last_reversible_txn()
    if last is None:
        return Result(reply=("nothing_undo", {}))
    did = _save_draft("reversal", last, True, ctx.replace_draft)
    ctx.trace.append({"tool": "undo_last", "args": {}, "status": "drafted", "draft_id": did})
    if last.get("kind") == "plan":
        return Result(reply=("undo_plan", {"summary": last["party_name"]}),
                      card={"type": "undo", "draft_id": did, "requires_pin": True, **last}, draft_id=did)
    return Result(reply=("undo", {"amount": rupees(last["amount_paise"])}),
                  card={"type": "undo", "draft_id": did, "requires_pin": True, **last}, draft_id=did)


def t_waive_udhaar(ctx: Ctx, party: str | None = None, all: bool = False) -> Result:
    args = {**({"party": party} if party else {}), **({"all": True} if all else {})}
    ids = None
    if party and not all:
        pid, stop = _resolve(ctx, "party", party, "waive_udhaar", args, party_kind="customer")
        if stop:
            return stop
        ids = [pid]
    payload = ledger.compute_waiver(ids)
    if not payload["parties"]:
        return Result(reply=("nothing_waive", {}))
    did = _save_draft("waiver", payload, True, ctx.replace_draft)       # write-off: owner PIN
    ctx.trace.append({"tool": "waive_udhaar", "args": args, "status": "drafted", "draft_id": did})
    if len(payload["parties"]) == 1:
        p = db.q1("SELECT * FROM parties WHERE id = ?", payload["parties"][0]["party_id"])
        reply = ("waive_one", {"party": party_display(p), "amount": rupees(payload["total_paise"])})
    else:
        reply = ("waive", {"n": len(payload["parties"]), "amount": rupees(payload["total_paise"])})
    return Result(reply=reply, card={"type": "waiver", "draft_id": did, "requires_pin": True, **payload}, draft_id=did)


def t_add_item(ctx: Ctx, name: str, price: float, qty: float = 0, unit: str = "pc", gst_rate: float | None = None) -> Result:
    args = {"name": name, "price": price, **({"qty": qty} if qty else {})}
    similar = matching.search("item", name)
    near = [{"id": m["id"], "name": m["name"]} for m in similar["matches"]]
    if gst_rate is None:   # sensible defaults by shop type; shown on the card, editable by voice
        gst_rate = 5
    payload = ledger.compute_new_item(name, round(price * 100), gst_rate, unit, qty)
    payload["aliases"] = [name]
    payload["similar"] = [{**n, "mrp_paise": db.q1("SELECT mrp_paise FROM items WHERE id = ?", n["id"])["mrp_paise"]} for n in near]
    did = _save_draft("new_item", payload, False, ctx.replace_draft)
    ctx.trace.append({"tool": "add_item", "args": args, "status": "drafted", "draft_id": did})
    return Result(reply=("add_item", {"name": payload["name"], "amount": rupees(payload["mrp_paise"])}),
                  card={"type": "new_item", "draft_id": did, **payload}, draft_id=did)


_ACRONYMS = {"gst", "mrp", "upi", "hsn", "sku", "qty"}


def _label(col: str) -> str:
    words = col.removesuffix("_paise").replace("_", " ").split()
    out = " ".join(w.upper() if w.lower() in _ACRONYMS else w for w in words).strip()
    return (out[:1].upper() + out[1:]) if out else "Value"


def _fmt(col: str, v) -> str:
    if v is None:
        return "—"
    if col.endswith("_paise") and isinstance(v, (int, float)):
        return "₹" + rupees(int(v))
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".")
    return str(v)


def t_query_books(ctx: Ctx, question: str, sql: str) -> Result:
    from . import books
    try:
        res = books.run(sql)
    except books.QueryError as e:
        raise ToolError("sql", str(e)) from None
    ctx.trace.append({"tool": "query_books", "args": {"question": question, "sql": sql}, "status": "ok",
                      "rows": len(res["rows"])})
    card = {"type": "table", "question": question, "sql": sql, **res}
    one = books.single_value(res)
    if one:
        col, v = one
        return Result(reply=("query_one", {"label": _label(col), "value": _fmt(col, v)}), card=card)
    if not res["rows"]:
        return Result(reply=("query_none", {}), card=card)
    return Result(reply=("query_many", {"n": len(res["rows"])}), card=card)


def t_propose_changes(ctx: Ctx, summary: str, steps: list[dict]) -> Result:
    from . import plans
    try:
        payload = plans.compute(steps)
    except (plans.PlanError, ledger.LedgerError) as e:
        ctx.trace.append({"tool": "propose_changes", "args": {"summary": summary}, "status": "rejected", "error": str(e)})
        return Result(reply=("plan_error", {"msg": str(e)}), card={"type": "error", "code": "plan", "text": str(e)})
    payload["summary"] = summary
    did = _save_draft("plan", payload, payload["requires_pin"], ctx.replace_draft)
    ctx.trace.append({"tool": "propose_changes", "args": {"summary": summary, "steps": steps}, "status": "drafted", "draft_id": did})
    key = "plan_pin" if payload["requires_pin"] else "plan"
    return Result(reply=(key, {"n": len(payload["steps"])}), card={"type": "plan", "draft_id": did, **payload}, draft_id=did)


def t_run_skill(ctx: Ctx, name: str) -> Result:
    from . import i18n, skills
    sk = next((s for s in skills.all_skills() if matching.norm(s["name"]) == matching.norm(name)), None) or skills.match(name, 80)
    if sk is None:
        return Result(reply=("skill_unknown", {"q": name}))
    ctx.trace.append({"tool": "run_skill", "args": {"name": sk["name"]}, "status": "ok"})
    texts, cards, draft = [], [], None
    for call in skills.validate_calls(sk["calls"], ctx.shop_type):   # re-validated on every run
        r = run(ctx, call["name"], call["args"])
        key, kw = r.reply
        texts.append(r.text or i18n.say(ctx.lang, key, **kw))
        cards += ([r.card] if r.card else []) + r.extra_cards
        draft = r.draft_id or draft
        if r.clarify:                                   # a name became ambiguous since saving: ask
            return Result(reply=r.reply, card=r.card, clarify=r.clarify, extra_cards=cards[:-1] if r.card else cards)
    first, rest = (cards[0], cards[1:]) if cards else (None, [])
    return Result(reply=("skill_ran", {"name": sk["name"]}), text=" ".join(texts), card=first, extra_cards=rest, draft_id=draft)


def t_save_skill(ctx: Ctx, name: str, calls: list[dict] | None = None) -> Result:
    from . import skills
    calls = [{"name": c["name"], "args": c.get("args") or {}} for c in calls] if calls else skills.last_saveable_calls()
    if not calls:
        return Result(reply=("skill_nothing", {}))
    try:
        sk = skills.save(name, calls, ctx.shop_type)
    except skills.SkillError as e:
        return Result(reply=("plan_error", {"msg": str(e)}))
    ctx.trace.append({"tool": "save_skill", "args": {"name": sk["name"]}, "status": "saved", "calls": sk["calls"]})
    return Result(reply=("skill_saved", {"name": sk["name"]}),
                  card={"type": "skill", "name": sk["name"], "calls": sk["calls"]})


def t_add_party(ctx: Ctx, name: str, phone: str | None = None, kind: str = "customer") -> Result:
    name = " ".join(name.split()).strip(" .,।")
    exact = [p for p in db.q("SELECT id, name, aliases FROM parties")
             if matching.norm(p["name"]) == matching.norm(name)
             or any(matching.norm(a) == matching.norm(name) for a in json.loads(p["aliases"] or "[]"))]
    if exact:
        p = db.q1("SELECT * FROM parties WHERE id = ?", exact[0]["id"])
        return Result(reply=("party_exists", {"name": p["name"]}),
                      card={"type": "party", "name": p["name"], "kind": p["kind"], "phone": p["phone"],
                            "balance_paise": ledger.party_balance(p["id"]), "recent": []})
    similar = [{"id": m["id"], "name": m["name"]} for m in matching.search("party", name)["matches"]]
    payload = {"name": name, "phone": phone, "kind": kind, "similar": similar}
    did = _save_draft("new_party", payload, False, ctx.replace_draft)
    ctx.trace.append({"tool": "add_party", "args": {"name": name}, "status": "drafted", "draft_id": did})
    return Result(reply=("party_new", {"name": name}), card={"type": "new_party", "draft_id": did, **payload}, draft_id=did)


def t_remind_udhaar(ctx: Ctx) -> Result:
    rows = ledger.overdue_udhaar(limit=50)
    if not rows:
        return Result(reply=("stock_ok", {}))
    payload = {"parties": rows}
    did = _save_draft("reminders", payload, True, ctx.replace_draft)
    ctx.trace.append({"tool": "remind_udhaar", "args": {}, "status": "drafted", "draft_id": did})
    return Result(reply=("reminders", {"n": len(rows)}),
                  card={"type": "reminders", "draft_id": did, "requires_pin": True, **payload}, draft_id=did)


def t_near_expiry(ctx: Ctx, days: int = 60) -> Result:
    rows = ledger.near_expiry(days)
    if not rows:
        return Result(reply=("near_expiry_none", {}), card={"type": "near_expiry", "items": [], "days": days})
    return Result(reply=("near_expiry", {"n": len(rows)}), card={"type": "near_expiry", "items": rows, "days": days})


def t_substitutes_by_salt(ctx: Ctx, item: str) -> Result:
    iid, stop = _resolve(ctx, "item", item, "substitutes_by_salt", {"item": item})
    if stop:
        return stop
    it = db.q1("SELECT * FROM items WHERE id = ?", iid)
    if not it["salt"]:
        return Result(reply=("subs", {"name": it["name"], "n": 0}), card={"type": "substitutes", "item": it["name"], "salt": None, "items": []})
    rows = db.q("SELECT id, name, mrp_paise, unit FROM items WHERE salt = ? AND id != ? AND active = 1", it["salt"], iid)
    subs = [{**dict(r), "qty": ledger.stock_on_hand(r["id"])} for r in rows]
    subs = [s for s in subs if s["qty"] > 0]
    return Result(reply=("subs", {"name": it["name"], "n": len(subs)}),
                  card={"type": "substitutes", "item": it["name"], "salt": it["salt"], "items": subs})


def t_unsupported(ctx: Ctx, reason: str = "") -> Result:
    return Result(reply=("oos", {}))


IMPL = {
    "find_item": t_find_item, "find_party": t_find_party, "draft_bill": t_draft_bill,
    "record_payment": t_record_payment, "stock_levels": t_stock_levels, "day_summary": t_day_summary,
    "sales_insights": t_sales_insights, "draft_purchase": t_draft_purchase, "undo_last": t_undo_last,
    "remind_udhaar": t_remind_udhaar, "waive_udhaar": t_waive_udhaar, "add_item": t_add_item,
    "add_party": t_add_party, "query_books": t_query_books, "propose_changes": t_propose_changes, "run_skill": t_run_skill,
    "save_skill": t_save_skill, "near_expiry": t_near_expiry, "substitutes_by_salt": t_substitutes_by_salt,
    "unsupported": t_unsupported,
}


def run(ctx: Ctx, name: str, args: dict) -> Result:
    validate(name, args, ctx.shop_type, ctx.role)
    if name == "commit_draft":
        raise ToolError("not_allowed", "commit_draft runs only after UI confirmation")
    return IMPL[name](ctx, **args)


# ---------------------------------------------------------------- commit (server-side only)

def commit_draft(draft_id: str) -> dict:
    """Posts a draft. Fails unless the UI recorded a confirmation for this draft id."""
    validate("commit_draft", {"draft_id": draft_id}, "chemist", "owner")
    d = get_draft(draft_id)
    if d is None:
        raise ToolError("no_draft")
    if d["status"] != "confirmed" or not d["confirmed_by"]:
        raise ToolError("not_confirmed", "draft has no UI confirmation")
    p = d["payload"]
    if d["kind"] == "sale":
        out, key = ledger.post_sale(p, draft_id), "saved"
    elif d["kind"] == "purchase":
        out, key = ledger.post_purchase(p, draft_id), "purchase_saved"
    elif d["kind"] == "payment":
        out, key = ledger.post_payment(p, draft_id), "payment_saved"
    elif d["kind"] == "reversal":
        out, key = ledger.reverse_txn(p["txn_id"]), "undone"
    elif d["kind"] == "waiver":
        out, key = ledger.post_waiver(p), "waived"
    elif d["kind"] == "plan":
        from . import plans
        out, key = plans.commit(p, p.get("summary", "plan"), draft_id), "plan_done"
    elif d["kind"] == "new_item":
        out, key = ledger.post_new_item(p), "item_added"
    elif d["kind"] == "new_party":
        with db.tx() as c:
            pid = c.execute("INSERT INTO parties (name, aliases, kind, phone) VALUES (?, '[]', ?, ?)",
                            (p["name"], p.get("kind", "customer"), p.get("phone"))).lastrowid
        matching.invalidate()
        out, key = {"party_id": pid, "name": p["name"]}, "party_added"
    elif d["kind"] == "reminders":
        out = {"links": [{"name": r["name"], "url": _wa_link(r)} for r in p["parties"]]}
        key = "reminders_ready"
    else:
        raise ToolError("bad_kind")
    with db.tx() as c:
        c.execute("UPDATE drafts SET status='committed', committed_txn=? WHERE id = ? AND status='confirmed'",
                  (out.get("txn_id"), draft_id))
    reply_args = {"name": out["name"]} if d["kind"] in ("new_item", "new_party") else {}
    return {"kind": d["kind"], "reply_key": key, "reply_args": reply_args, **out}


def _wa_link(r: dict) -> str:
    from urllib.parse import quote
    phone = (db.q1("SELECT phone FROM parties WHERE id = ?", r["party_id"]) or {"phone": ""})["phone"] or ""
    shop = db.q1("SELECT name FROM shop WHERE id = 1")
    msg = f"Namaste {r['name']} ji, {shop['name'] if shop else ''} mein aapka Rs {rupees(r['balance_paise'])} baaki hai. Kripya jama karein."
    return f"https://wa.me/91{phone}?text={quote(msg)}"


# the step schema lives with the plan engine
def _wire_plan_schema():
    from .plans import STEP_SCHEMA
    SCHEMAS["propose_changes"]["parameters"]["properties"]["steps"]["items"] = STEP_SCHEMA


_wire_plan_schema()
