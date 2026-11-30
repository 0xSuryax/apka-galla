"""Import items, parties and balances from CSV / Excel exports (MARG ERP, Tally, Busy, Vyapar or hand-made)."""
from __future__ import annotations

import csv
import io
import json
import re

from . import db, ledger, matching

ITEM_COLS = {
    "name": ["item name", "item", "product", "product name", "medicine", "description", "name"],
    "mrp": ["mrp", "sale rate", "selling price", "price", "s.rate", "srate"],
    "cost": ["purchase rate", "p.rate", "prate", "cost", "ptr", "rate"],
    "stock": ["stock", "closing stock", "qty", "quantity", "cl. stock", "balance qty"],
    "gst": ["gst", "gst%", "gst %", "tax", "tax%", "igst"],
    "unit": ["unit", "pack", "uom"],
    "salt": ["salt", "composition", "generic", "molecule"],
    "batch": ["batch", "batch no", "batch no."],
    "expiry": ["expiry", "exp", "exp.", "expiry date"],
    "hsn": ["hsn", "hsn code"],
}
PARTY_COLS = {
    "name": ["party name", "ledger name", "account name", "party", "customer", "supplier", "name", "ledger"],
    "balance": ["closing balance", "balance", "outstanding", "closing", "amount", "due"],
    "drcr": ["dr/cr", "drcr", "type"],
    "phone": ["phone", "mobile", "mobile no", "contact"],
    "kind": ["group", "category", "under", "party type"],
}


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", str(h or "").strip().lower())


def _map(headers: list[str], spec: dict) -> dict:
    hs = [_norm(h) for h in headers]
    out = {}
    for key, names in spec.items():
        for n in names:
            if n in hs and hs.index(n) not in out.values():
                out[key] = hs.index(n)
                break
    return out


def _num(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d.\-]", "", str(v))
    try:
        return float(s) if s not in ("", "-", ".") else 0.0
    except ValueError:
        return 0.0


def _sheets(filename: str, data: bytes) -> list[list[list]]:
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        return [[list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets]
    text = data.decode("utf-8-sig", errors="replace")
    delim = max(",;\t|", key=text[:5000].count)
    return [[r for r in csv.reader(io.StringIO(text), delimiter=delim)]]


def _header_row(rows: list[list]) -> int:
    """MARG exports often have a few title lines before the header."""
    for i, r in enumerate(rows[:15]):
        cells = [_norm(c) for c in r if c is not None]
        if any(c in sum(ITEM_COLS.values(), []) + sum(PARTY_COLS.values(), []) for c in cells) and len(cells) >= 2:
            return i
    return 0


def import_file(filename: str, data: bytes) -> dict:
    stats = {"items": 0, "parties": 0, "balances": 0, "skipped": 0}
    for rows in _sheets(filename, data):
        rows = [r for r in rows if r and any(c not in (None, "") for c in r)]
        if not rows:
            continue
        h = _header_row(rows)
        headers, body = [str(c or "") for c in rows[h]], rows[h + 1:]
        im, pm = _map(headers, ITEM_COLS), _map(headers, PARTY_COLS)
        is_items = "name" in im and ("mrp" in im or "stock" in im or "cost" in im)
        is_parties = not is_items and "name" in pm and "balance" in pm
        for r in body:
            get = lambda m, k: r[m[k]] if k in m and m[k] < len(r) else None  # noqa: E731
            if is_items:
                name = str(get(im, "name") or "").strip()
                if not name:
                    stats["skipped"] += 1
                    continue
                mrp = _num(get(im, "mrp")) or _num(get(im, "cost")) * 1.25
                gst = _num(get(im, "gst"))
                gst = gst if gst in (0, 3, 5, 12, 18, 28, 40) else 5
                cost = _num(get(im, "cost")) or mrp * 0.72 * 100 / (100 + gst)
                with db.tx() as c:
                    iid = c.execute(
                        """INSERT INTO items (name, aliases, salt, unit, mrp_paise, cost_paise, gst_rate, hsn, reorder_level)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (name, json.dumps([]), (str(get(im, "salt") or "").strip() or None),
                         str(get(im, "unit") or "pc")[:12], round(mrp * 100), round(cost * 100), gst,
                         str(get(im, "hsn") or "") or None, 5)).lastrowid
                stock = _num(get(im, "stock"))
                if stock:
                    exp = get(im, "expiry")
                    exp = exp.date().isoformat() if hasattr(exp, "date") else (str(exp) if exp else None)
                    ledger.post_opening_stock(iid, stock, str(get(im, "batch") or "") or None, exp)
                stats["items"] += 1
            elif is_parties:
                name = str(get(pm, "name") or "").strip()
                if not name:
                    stats["skipped"] += 1
                    continue
                bal = _num(get(pm, "balance"))
                drcr = str(get(pm, "drcr") or "").strip().lower()
                if drcr.startswith("cr"):
                    bal = -abs(bal)
                group = str(get(pm, "kind") or "").lower()
                kind = "supplier" if ("creditor" in group or "supplier" in group or bal < 0) else "customer"
                with db.tx() as c:
                    pid = c.execute("INSERT INTO parties (name, aliases, kind, phone) VALUES (?,?,?,?)",
                                    (name, json.dumps([]), kind, str(get(pm, "phone") or "") or None)).lastrowid
                stats["parties"] += 1
                if bal:
                    ledger.post_opening_party(pid, round(bal * 100))
                    stats["balances"] += 1
    matching.invalidate()
    return stats
