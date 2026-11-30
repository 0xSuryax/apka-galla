"""Deterministic ledger engine.

Every number the user sees is computed here, in integer paise. The language model
never calculates. Ledger entries and stock moves are append-only; undo posts a
reversing transaction.

Accounts (double entry, each txn balances):
  cash, receivable(party), payable(party), sales, gst_output, purchases, gst_input,
  opening_equity
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from . import db


class LedgerError(Exception):
    pass


def rupees(paise: int) -> str:
    """Indian grouping: 127400 -> '1,274'; 7450 -> '74.50'."""
    neg = paise < 0
    paise = abs(int(paise))
    r, p = divmod(paise, 100)
    s = str(r)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    out = s if p == 0 else f"{s}.{p:02d}"
    return ("-" if neg else "") + out


CLOCK: str | None = None  # seed/backfill override, 'YYYY-MM-DD HH:MM:SS'


def now() -> str:
    return CLOCK or datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _txn_id() -> str:
    return "T" + uuid.uuid4().hex[:12]


def _today() -> str:
    return date.today().isoformat()


# ---------------------------------------------------------------- balances

def party_balance(party_id: int) -> int:
    """Positive = party owes us (receivable). Negative = we owe party (payable)."""
    row = db.q1(
        """SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS b FROM ledger_entries
           WHERE party_id = ? AND account IN ('receivable', 'payable')""",
        party_id,
    )
    return int(row["b"])


def total_receivable() -> int:
    row = db.q1(
        """SELECT COALESCE(SUM(b), 0) AS t FROM (
             SELECT SUM(debit_paise - credit_paise) AS b FROM ledger_entries
             WHERE account = 'receivable' GROUP BY party_id HAVING b > 0)"""
    )
    return int(row["t"])


def stock_on_hand(item_id: int) -> float:
    row = db.q1("SELECT COALESCE(SUM(qty), 0) AS s FROM stock_moves WHERE item_id = ?", item_id)
    return float(row["s"])


def batch_stock(item_id: int) -> list[dict]:
    rows = db.q(
        """SELECT b.id, b.batch_no, b.expiry, COALESCE(SUM(m.qty), 0) AS qty
           FROM batches b LEFT JOIN stock_moves m ON m.batch_id = b.id
           WHERE b.item_id = ? GROUP BY b.id
           ORDER BY (b.expiry IS NULL), b.expiry, b.id""",
        item_id,
    )
    return [dict(r) for r in rows]


def trial_balance() -> dict:
    row = db.q1("SELECT COALESCE(SUM(debit_paise),0) d, COALESCE(SUM(credit_paise),0) c FROM ledger_entries")
    return {"debit": int(row["d"]), "credit": int(row["c"])}


# ---------------------------------------------------------------- posting primitives

@dataclass
class Entry:
    account: str
    debit: int = 0
    credit: int = 0
    party_id: int | None = None


def _post(c, txn_id: str, entries: list[Entry], ref_type: str, ref_id: int | None,
          narration: str, reverses: str | None = None) -> None:
    dr = sum(e.debit for e in entries)
    cr = sum(e.credit for e in entries)
    if dr != cr:
        raise LedgerError(f"unbalanced txn {txn_id}: dr={dr} cr={cr}")
    for e in entries:
        if e.debit == 0 and e.credit == 0:
            continue
        c.execute(
            """INSERT INTO ledger_entries (txn_id, account, party_id, debit_paise, credit_paise,
               ref_type, ref_id, reverses_txn, narration, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (txn_id, e.account, e.party_id, e.debit, e.credit, ref_type, ref_id, reverses, narration, now()),
        )


def _settle_account(payment_mode: str, party_kind: str) -> str:
    if payment_mode == "udhaar":
        return "receivable" if party_kind == "customer" else "payable"
    return "cash"  # cash and upi both land in the money account for this prototype


# ---------------------------------------------------------------- sale

def compute_sale(party_id: int | None, lines: list[dict], payment_mode: str) -> dict:
    """lines: [{item_id, qty}] -> fully priced payload with FEFO batches and GST split."""
    if payment_mode not in ("cash", "udhaar", "upi"):
        raise LedgerError("bad payment_mode")
    if payment_mode == "udhaar" and party_id is None:
        raise LedgerError("udhaar needs a party")
    out_lines, warnings = [], []
    for ln in lines:
        item = db.q1("SELECT * FROM items WHERE id = ?", ln["item_id"])
        if item is None:
            raise LedgerError(f"unknown item {ln['item_id']}")
        qty = float(ln["qty"])
        if qty <= 0:
            raise LedgerError("qty must be positive")
        amount = round(qty * item["mrp_paise"])
        taxable = round(amount * 100 / (100 + item["gst_rate"]))
        gst = amount - taxable
        # FEFO batch allocation
        alloc, need = [], qty
        for b in batch_stock(item["id"]):
            if need <= 0:
                break
            if b["qty"] <= 0:
                continue
            take = min(need, b["qty"])
            alloc.append({"batch_id": b["id"], "batch_no": b["batch_no"], "expiry": b["expiry"], "qty": take})
            need -= take
        if need > 0:
            # stock kept without batch numbers (kirana items, opening stock, adjustments)
            loose = db.q1("SELECT COALESCE(SUM(qty), 0) q FROM stock_moves WHERE item_id = ? AND batch_id IS NULL",
                          item["id"])["q"]
            take = min(need, max(0.0, float(loose)))
            if take > 0:
                alloc.append({"batch_id": None, "batch_no": None, "expiry": None, "qty": take})
                need -= take
        if need > 0:
            warnings.append({"code": "low_stock", "item": item["name"], "short_by": need})
            alloc.append({"batch_id": None, "batch_no": None, "expiry": None, "qty": need})
        out_lines.append({
            "item_id": item["id"], "name": item["name"], "unit": item["unit"], "qty": qty,
            "rate_paise": item["mrp_paise"], "gst_rate": item["gst_rate"],
            "taxable_paise": taxable, "gst_paise": gst, "amount_paise": amount, "batches": alloc,
        })
    total = sum(l["amount_paise"] for l in out_lines)
    payload = {
        "party_id": party_id, "payment_mode": payment_mode, "lines": out_lines,
        "taxable_paise": sum(l["taxable_paise"] for l in out_lines),
        "gst_paise": sum(l["gst_paise"] for l in out_lines),
        "total_paise": total, "warnings": warnings,
    }
    if party_id is not None:
        party = db.q1("SELECT name FROM parties WHERE id = ?", party_id)
        before = party_balance(party_id)
        payload["party_name"] = party["name"]
        payload["khata_before_paise"] = before
        payload["khata_after_paise"] = before + (total if payment_mode == "udhaar" else 0)
    return payload


def _next_number(c, kind: str) -> str:
    prefix = "S" if kind == "sale" else "P"
    n = c.execute("SELECT COUNT(*) FROM invoices WHERE kind = ?", (kind,)).fetchone()[0] + 1
    return f"{prefix}-{n:05d}"


def post_sale(payload: dict, draft_id: str | None = None) -> dict:
    # Re-price from the database: the stored payload is display, the ledger is truth.
    fresh = compute_sale(payload["party_id"], [{"item_id": l["item_id"], "qty": l["qty"]} for l in payload["lines"]],
                         payload["payment_mode"])
    if fresh["total_paise"] != payload["total_paise"]:
        raise LedgerError("prices changed since the draft; please redraft")
    txn = _txn_id()
    with db.tx() as c:
        cur = c.execute(
            """INSERT INTO invoices (kind, party_id, number, payment_mode, taxable_paise, gst_paise, total_paise, draft_id, created_at)
               VALUES ('sale',?,?,?,?,?,?,?,?)""",
            (fresh["party_id"], _next_number(c, "sale"), fresh["payment_mode"], fresh["taxable_paise"],
             fresh["gst_paise"], fresh["total_paise"], draft_id, now()),
        )
        inv_id = cur.lastrowid
        for l in fresh["lines"]:
            first_batch = next((b["batch_id"] for b in l["batches"] if b["batch_id"]), None)
            c.execute(
                """INSERT INTO invoice_lines (invoice_id, item_id, batch_id, qty, rate_paise, gst_rate,
                   taxable_paise, gst_paise, amount_paise) VALUES (?,?,?,?,?,?,?,?,?)""",
                (inv_id, l["item_id"], first_batch, l["qty"], l["rate_paise"], l["gst_rate"],
                 l["taxable_paise"], l["gst_paise"], l["amount_paise"]),
            )
            for b in l["batches"]:
                c.execute("INSERT INTO stock_moves (txn_id, item_id, batch_id, qty, reason, ref_id, created_at) VALUES (?,?,?,?, 'sale', ?, ?)",
                      (txn, l["item_id"], b["batch_id"], -b["qty"], inv_id, now()))
        acct = _settle_account(fresh["payment_mode"], "customer")
        _post(c, txn, [
            Entry(acct, debit=fresh["total_paise"], party_id=fresh["party_id"] if acct == "receivable" else None),
            Entry("sales", credit=fresh["taxable_paise"]),
            Entry("gst_output", credit=fresh["gst_paise"]),
        ], "invoice", inv_id, f"Sale {inv_id}")
    return {"txn_id": txn, "invoice_id": inv_id, "total_paise": fresh["total_paise"]}


# ---------------------------------------------------------------- purchase

def compute_purchase(supplier_id: int | None, lines: list[dict], payment_mode: str) -> dict:
    """lines: [{item_id, qty, rate_paise (excl. GST), gst_rate, batch_no?, expiry?}]
    A line may instead carry new_item={name, mrp_paise|None, gst_rate, unit} (item not yet in the
    catalogue, e.g. from an invoice photo); it is created when the purchase is committed."""
    out = []
    for ln in lines:
        new = ln.get("new_item") if not ln.get("item_id") else None
        if new:
            item = {"id": None, "name": new["name"], "cost_paise": 0, "gst_rate": new.get("gst_rate", 5)}
        else:
            item = db.q1("SELECT * FROM items WHERE id = ?", ln["item_id"])
            if item is None:
                raise LedgerError(f"unknown item {ln['item_id']}")
        qty = float(ln["qty"])
        if qty <= 0:
            raise LedgerError("qty must be positive")
        rate = int(ln.get("rate_paise") or item["cost_paise"])
        if new and rate <= 0:
            raise LedgerError(f"no purchase rate for new item {new['name']}")
        gst_rate = float(ln.get("gst_rate", item["gst_rate"]))
        taxable = round(qty * rate)
        gst = round(taxable * gst_rate / 100)
        row = {
            "item_id": item["id"], "name": item["name"], "qty": qty, "rate_paise": rate, "gst_rate": gst_rate,
            "taxable_paise": taxable, "gst_paise": gst, "amount_paise": taxable + gst,
            "batch_no": ln.get("batch_no"), "expiry": ln.get("expiry"),
            "stock_before": stock_on_hand(item["id"]) if item["id"] else 0.0,
        }
        if new:
            # selling price: the invoice's MRP if printed, otherwise cost incl. GST (flagged on the card)
            mrp = new.get("mrp_paise") or round(rate * (100 + gst_rate) / 100)
            row["new_item"] = {**new, "mrp_paise": mrp, "gst_rate": gst_rate,
                               "price_from_invoice": bool(new.get("mrp_paise"))}
        out.append(row)
    for l in out:
        l["stock_after"] = l["stock_before"] + l["qty"]
    payload = {
        "party_id": supplier_id, "payment_mode": payment_mode, "lines": out,
        "taxable_paise": sum(l["taxable_paise"] for l in out),
        "gst_paise": sum(l["gst_paise"] for l in out),
        "total_paise": sum(l["amount_paise"] for l in out),
    }
    if supplier_id:
        payload["party_name"] = db.q1("SELECT name FROM parties WHERE id = ?", supplier_id)["name"]
    return payload


def post_purchase(payload: dict, draft_id: str | None = None) -> dict:
    fresh = compute_purchase(payload["party_id"], payload["lines"], payload["payment_mode"])
    txn = _txn_id()
    with db.tx() as c:
        cur = c.execute(
            """INSERT INTO invoices (kind, party_id, number, payment_mode, taxable_paise, gst_paise, total_paise, draft_id, created_at)
               VALUES ('purchase',?,?,?,?,?,?,?,?)""",
            (fresh["party_id"], _next_number(c, "purchase"), fresh["payment_mode"], fresh["taxable_paise"],
             fresh["gst_paise"], fresh["total_paise"], draft_id, now()),
        )
        inv_id = cur.lastrowid
        created = []
        for l in fresh["lines"]:
            if not l["item_id"] and l.get("new_item"):
                n = l["new_item"]
                l["item_id"] = c.execute(
                    """INSERT INTO items (name, aliases, unit, mrp_paise, cost_paise, gst_rate, reorder_level)
                       VALUES (?, '[]', ?, ?, ?, ?, 5)""",
                    (n["name"], n.get("unit") or "pc", n["mrp_paise"], l["rate_paise"], n["gst_rate"])).lastrowid
                created.append(n["name"])
            bid = None
            if l.get("batch_no"):
                bid = c.execute("INSERT INTO batches (item_id, batch_no, expiry) VALUES (?,?,?)",
                                (l["item_id"], l["batch_no"], l.get("expiry"))).lastrowid
            c.execute(
                """INSERT INTO invoice_lines (invoice_id, item_id, batch_id, qty, rate_paise, gst_rate,
                   taxable_paise, gst_paise, amount_paise) VALUES (?,?,?,?,?,?,?,?,?)""",
                (inv_id, l["item_id"], bid, l["qty"], l["rate_paise"], l["gst_rate"],
                 l["taxable_paise"], l["gst_paise"], l["amount_paise"]),
            )
            c.execute("INSERT INTO stock_moves (txn_id, item_id, batch_id, qty, reason, ref_id, created_at) VALUES (?,?,?,?, 'purchase', ?, ?)",
                      (txn, l["item_id"], bid, l["qty"], inv_id, now()))
        acct = "payable" if fresh["payment_mode"] == "udhaar" and fresh["party_id"] else "cash"
        _post(c, txn, [
            Entry("purchases", debit=fresh["taxable_paise"]),
            Entry("gst_input", debit=fresh["gst_paise"]),
            Entry(acct, credit=fresh["total_paise"], party_id=fresh["party_id"] if acct == "payable" else None),
        ], "invoice", inv_id, f"Purchase {inv_id}")
    if created:
        from . import matching
        matching.invalidate()
    return {"txn_id": txn, "invoice_id": inv_id, "total_paise": fresh["total_paise"], "items_created": created}


# ---------------------------------------------------------------- payment

def compute_payment(party_id: int, amount_paise: int, mode: str) -> dict:
    if amount_paise <= 0:
        raise LedgerError("amount must be positive")
    party = db.q1("SELECT * FROM parties WHERE id = ?", party_id)
    if party is None:
        raise LedgerError("unknown party")
    before = party_balance(party_id)
    # customer paying us reduces receivable; us paying supplier reduces payable (balance moves up)
    after = before - amount_paise if party["kind"] == "customer" else before + amount_paise
    return {"party_id": party_id, "party_name": party["name"], "party_kind": party["kind"], "mode": mode,
            "amount_paise": amount_paise, "khata_before_paise": before, "khata_after_paise": after}


def post_payment(payload: dict, draft_id: str | None = None) -> dict:
    p = compute_payment(payload["party_id"], payload["amount_paise"], payload["mode"])
    txn = _txn_id()
    with db.tx() as c:
        if p["party_kind"] == "customer":
            entries = [Entry("cash", debit=p["amount_paise"]),
                       Entry("receivable", credit=p["amount_paise"], party_id=p["party_id"])]
        else:
            entries = [Entry("payable", debit=p["amount_paise"], party_id=p["party_id"]),
                       Entry("cash", credit=p["amount_paise"])]
        _post(c, txn, entries, "payment", None, f"Payment {p['party_name']}")
    return {"txn_id": txn, "amount_paise": p["amount_paise"]}


# ---------------------------------------------------------------- new catalogue item

def compute_new_item(name: str, mrp_paise: int, gst_rate: float = 5, unit: str = "pc", qty: float = 0) -> dict:
    name = " ".join(name.split()).strip()
    if not name:
        raise LedgerError("item name required")
    if mrp_paise <= 0:
        raise LedgerError("price must be positive")
    if qty < 0:
        raise LedgerError("qty cannot be negative")
    taxable = round(mrp_paise * 100 / (100 + gst_rate))
    return {"name": name, "mrp_paise": int(mrp_paise), "gst_rate": float(gst_rate), "unit": unit or "pc",
            "qty": float(qty), "taxable_paise": taxable, "gst_paise": int(mrp_paise) - taxable}


def post_new_item(payload: dict) -> dict:
    p = compute_new_item(payload["name"], payload["mrp_paise"], payload["gst_rate"], payload["unit"], payload["qty"])
    with db.tx() as c:
        iid = c.execute(
            """INSERT INTO items (name, aliases, unit, mrp_paise, cost_paise, gst_rate, reorder_level)
               VALUES (?, ?, ?, ?, ?, ?, 5)""",
            (p["name"], json.dumps(payload.get("aliases", []), ensure_ascii=False), p["unit"], p["mrp_paise"],
             round(p["taxable_paise"] * 0.72), p["gst_rate"])).lastrowid
        if p["qty"]:
            c.execute("INSERT INTO stock_moves (txn_id, item_id, batch_id, qty, reason, created_at) VALUES (?,?,NULL,?, 'opening', ?)",
                      (_txn_id(), iid, p["qty"], now()))
    from . import matching
    matching.invalidate()
    return {"item_id": iid, "name": p["name"]}


# ---------------------------------------------------------------- udhaar waiver (write-off)

def compute_waiver(party_ids: list[int] | None) -> dict:
    """party_ids=None -> every customer with udhaar outstanding."""
    rows = db.q(
        """SELECT p.id, p.name, SUM(e.debit_paise - e.credit_paise) bal FROM parties p
           JOIN ledger_entries e ON e.party_id = p.id AND e.account = 'receivable'
           WHERE p.kind = 'customer' GROUP BY p.id HAVING bal > 0 ORDER BY bal DESC""")
    parties = [{"party_id": r["id"], "name": r["name"], "balance_paise": int(r["bal"])} for r in rows
               if party_ids is None or r["id"] in party_ids]
    return {"parties": parties, "total_paise": sum(p["balance_paise"] for p in parties), "all": party_ids is None}


def post_waiver(payload: dict) -> dict:
    fresh = compute_waiver(None if payload.get("all") else [p["party_id"] for p in payload["parties"]])
    if not fresh["parties"]:
        raise LedgerError("nothing to waive")
    txn = _txn_id()
    with db.tx() as c:
        ents = [Entry("receivable", credit=p["balance_paise"], party_id=p["party_id"]) for p in fresh["parties"]]
        ents.append(Entry("udhaar_waived", debit=fresh["total_paise"]))   # expense: bad debts written off
        _post(c, txn, ents, "waiver", None, f"Udhaar waived for {len(fresh['parties'])} customer(s)")
    return {"txn_id": txn, "total_paise": fresh["total_paise"], "count": len(fresh["parties"])}


# ---------------------------------------------------------------- opening balances (import / seed)

def post_opening_party(party_id: int, balance_paise: int) -> None:
    if balance_paise == 0:
        return
    with db.tx() as c:
        if balance_paise > 0:
            ents = [Entry("receivable", debit=balance_paise, party_id=party_id),
                    Entry("opening_equity", credit=balance_paise)]
        else:
            ents = [Entry("opening_equity", debit=-balance_paise),
                    Entry("payable", credit=-balance_paise, party_id=party_id)]
        _post(c, _txn_id(), ents, "opening", party_id, "Opening balance")


def post_opening_stock(item_id: int, qty: float, batch_no: str | None, expiry: str | None) -> None:
    with db.tx() as c:
        bid = None
        if batch_no:
            bid = c.execute("INSERT INTO batches (item_id, batch_no, expiry) VALUES (?,?,?)",
                            (item_id, batch_no, expiry)).lastrowid
        c.execute("INSERT INTO stock_moves (txn_id, item_id, batch_id, qty, reason, created_at) VALUES (?,?,?,?, 'opening', ?)",
                      (_txn_id(), item_id, bid, qty, now()))


# ---------------------------------------------------------------- undo

def last_reversible_txn() -> dict | None:
    """Most recent un-reversed write: a ledger transaction or a composed plan (which may have
    touched only the catalogue)."""
    led = _last_ledger_txn()
    plan = db.q1("SELECT * FROM plan_txns WHERE reversed_by IS NULL ORDER BY created_at DESC, rowid DESC LIMIT 1")
    if plan and (led is None or plan["created_at"] >= led["created_at"]):
        amt = db.q1("SELECT COALESCE(SUM(debit_paise),0) s FROM ledger_entries WHERE txn_id = ?", plan["txn_id"])["s"]
        return {"txn_id": plan["txn_id"], "ref_type": "plan", "ref_id": None, "kind": "plan", "number": None,
                "party_name": plan["summary"], "amount_paise": int(amt), "created_at": plan["created_at"]}
    return led


def _last_ledger_txn() -> dict | None:
    row = db.q1(
        """SELECT e.txn_id, e.ref_type, e.ref_id, e.narration, e.created_at FROM ledger_entries e
           WHERE e.ref_type IN ('invoice', 'payment', 'waiver') AND e.reverses_txn IS NULL
             AND NOT EXISTS (SELECT 1 FROM ledger_entries r WHERE r.reverses_txn = e.txn_id)
           ORDER BY e.id DESC LIMIT 1"""
    )
    if row is None:
        return None
    d = dict(row)
    amt = db.q1("SELECT SUM(debit_paise) s FROM ledger_entries WHERE txn_id = ?", d["txn_id"])["s"]
    d["amount_paise"] = int(amt)
    if d["ref_type"] == "invoice":
        inv = db.q1("""SELECT i.*, p.name AS party_name FROM invoices i LEFT JOIN parties p ON p.id = i.party_id
                       WHERE i.id = ?""", d["ref_id"])
        d.update({"kind": inv["kind"], "number": inv["number"], "party_name": inv["party_name"]})
    elif d["ref_type"] == "waiver":
        n = db.q1("SELECT COUNT(*) n FROM ledger_entries WHERE txn_id = ? AND party_id IS NOT NULL", d["txn_id"])["n"]
        d.update({"kind": "waiver", "number": None, "party_name": f"{n} customer(s)"})
    else:
        pe = db.q1("""SELECT p.name FROM ledger_entries e JOIN parties p ON p.id = e.party_id
                      WHERE e.txn_id = ? AND e.party_id IS NOT NULL""", d["txn_id"])
        d.update({"kind": "payment", "number": None, "party_name": pe["name"] if pe else None})
    return d


def reverse_txn(txn_id: str) -> dict:
    rows = db.q("SELECT * FROM ledger_entries WHERE txn_id = ?", txn_id)
    plan = db.q1("SELECT * FROM plan_txns WHERE txn_id = ?", txn_id)
    if not rows and not plan:
        raise LedgerError("nothing to undo")
    if db.q1("SELECT 1 FROM ledger_entries WHERE reverses_txn = ?", txn_id) or (plan and plan["reversed_by"]):
        raise LedgerError("already undone")
    new = _txn_id()
    with db.tx() as c:
        if rows:
            _post(c, new, [Entry(r["account"], debit=r["credit_paise"], credit=r["debit_paise"], party_id=r["party_id"])
                           for r in rows], "reversal", rows[0]["ref_id"], f"Reversal of {txn_id}", reverses=txn_id)
        if plan:
            from . import plans
            plans.reverse(c, txn_id, new)
        for m in c.execute("SELECT * FROM stock_moves WHERE txn_id = ?", (txn_id,)).fetchall():
            c.execute("INSERT INTO stock_moves (txn_id, item_id, batch_id, qty, reason, ref_id, created_at) VALUES (?,?,?,?, 'reversal', ?, ?)",
                      (new, m["item_id"], m["batch_id"], -m["qty"], m["ref_id"], now()))
        if rows and rows[0]["ref_type"] == "invoice":
            c.execute("UPDATE invoices SET status = 'reversed' WHERE id = ?", (rows[0]["ref_id"],))
    return {"txn_id": new, "reversed": txn_id}


# ---------------------------------------------------------------- reports

def day_summary(day: str | None = None) -> dict:
    day = day or _today()
    inv = db.q1(
        """SELECT COUNT(*) n, COALESCE(SUM(total_paise),0) total, COALESCE(SUM(gst_paise),0) gst,
                  COALESCE(SUM(CASE WHEN payment_mode='udhaar' THEN total_paise END),0) udhaar,
                  COALESCE(SUM(CASE WHEN payment_mode!='udhaar' THEN total_paise END),0) cash_sales
           FROM invoices WHERE kind='sale' AND status='posted' AND date(created_at) = ?""", day)
    pay_in = db.q1(
        """SELECT COALESCE(SUM(credit_paise - debit_paise),0) s FROM ledger_entries
           WHERE account='receivable' AND ref_type='payment' AND date(created_at) = ?""", day)["s"]
    cash = db.q1("SELECT COALESCE(SUM(debit_paise - credit_paise),0) s FROM ledger_entries WHERE account='cash' AND date(created_at) = ?", day)["s"]
    purchases = db.q1("""SELECT COALESCE(SUM(total_paise),0) s FROM invoices WHERE kind='purchase' AND status='posted'
                         AND date(created_at) = ?""", day)["s"]
    return {"date": day, "bills": inv["n"], "sales_paise": int(inv["total"]), "gst_paise": int(inv["gst"]),
            "udhaar_given_paise": int(inv["udhaar"]), "cash_sales_paise": int(inv["cash_sales"]),
            "payments_received_paise": int(pay_in), "cash_net_paise": int(cash), "purchases_paise": int(purchases),
            "receivable_paise": total_receivable()}


def sales_insights(days: int = 7, limit: int = 5) -> dict:
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    rows = db.q(
        """SELECT it.name, SUM(l.qty) qty, SUM(l.amount_paise) amount FROM invoice_lines l
           JOIN invoices i ON i.id = l.invoice_id JOIN items it ON it.id = l.item_id
           WHERE i.kind='sale' AND i.status='posted' AND date(i.created_at) >= ?
           GROUP BY l.item_id ORDER BY qty DESC, amount DESC LIMIT ?""", since, limit)
    return {"days": days, "top": [{"name": r["name"], "qty": r["qty"], "amount_paise": int(r["amount"])} for r in rows]}


def low_stock(limit: int = 10) -> list[dict]:
    rows = db.q(
        """SELECT it.id, it.name, it.unit, it.reorder_level, COALESCE(SUM(m.qty),0) qty FROM items it
           LEFT JOIN stock_moves m ON m.item_id = it.id WHERE it.active = 1
           GROUP BY it.id HAVING qty <= it.reorder_level ORDER BY qty * 1.0 / MAX(it.reorder_level, 1), it.name LIMIT ?""",
        limit)
    return [dict(r) for r in rows]


def near_expiry(days: int = 60, limit: int = 10) -> list[dict]:
    until = (date.today() + timedelta(days=days)).isoformat()
    rows = db.q(
        """SELECT it.name, b.batch_no, b.expiry, SUM(m.qty) qty FROM batches b
           JOIN items it ON it.id = b.item_id JOIN stock_moves m ON m.batch_id = b.id
           WHERE b.expiry IS NOT NULL AND b.expiry <= ? GROUP BY b.id HAVING qty > 0
           ORDER BY b.expiry LIMIT ?""", until, limit)
    return [dict(r) for r in rows]


def overdue_udhaar(limit: int = 5) -> list[dict]:
    """Customers with a positive balance and no payment within their credit days."""
    rows = db.q(
        """SELECT p.id, p.name, p.credit_days,
                  SUM(e.debit_paise - e.credit_paise) bal,
                  MAX(CASE WHEN e.ref_type='payment' THEN e.created_at END) last_pay,
                  MIN(e.created_at) first_entry
           FROM parties p JOIN ledger_entries e ON e.party_id = p.id AND e.account='receivable'
           WHERE p.kind='customer' GROUP BY p.id HAVING bal > 0 ORDER BY bal DESC""")
    out = []
    now = datetime.now()
    for r in rows:
        ref = r["last_pay"] or r["first_entry"]
        age = (now - datetime.fromisoformat(ref)).days
        if age >= r["credit_days"]:
            out.append({"party_id": r["id"], "name": r["name"], "balance_paise": int(r["bal"]), "days": age})
    return out[:limit]


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False, default=str)
