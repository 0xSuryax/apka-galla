"""Turn OCR text of a supplier invoice into draft_purchase arguments.

OCR text is untrusted DATA. This parser only extracts table cells; nothing in the text
can trigger a tool other than draft_purchase, and the result still needs confirmation.
"""
from __future__ import annotations

import re

from . import matching

_HDR = {
    "name": ["item", "product", "description", "particulars", "name", "medicine"],
    "batch": ["batch", "b.no", "bno", "lot"],
    "expiry": ["exp", "expiry"],
    "qty": ["qty", "quantity", "units", "nos"],
    "mrp": ["mrp"],
    "rate": ["rate", "price", "ptr", "cost"],
    "gst": ["gst", "tax", "igst"],
    "amount": ["amount", "total", "value", "amt"],
}


def _num(s: str) -> float | None:
    s = s.replace(",", "").replace("₹", "").replace("Rs", "").replace("%", "").strip()
    m = re.search(r"-?\d+(\.\d+)?", s)
    return float(m.group()) if m else None


def _expiry(s: str) -> str | None:
    s = s.strip()
    m = re.search(r"(\d{1,2})[/\-.](\d{2,4})$", s)
    if m:
        mm, yy = int(m.group(1)), m.group(2)
        yy = int(yy) + (2000 if len(yy) == 2 else 0)
        if 1 <= mm <= 12:
            return f"{yy:04d}-{mm:02d}"
    m = re.search(r"(\d{4})-(\d{2})", s)
    return f"{m.group(1)}-{m.group(2)}" if m else None


def _html_tables_to_pipes(text: str) -> str:
    """Sarvam Vision emits tables as HTML inside markdown; flatten to pipe rows."""
    import html
    t = re.sub(r"(?is)<tr[^>]*>", "\n|", text)
    t = re.sub(r"(?is)</t[dh]>\s*<t[dh][^>]*>", "|", t)
    t = re.sub(r"(?is)<[^>]+>", "", t)
    return html.unescape(t)


def _rows(text: str) -> list[list[str]]:
    text = _html_tables_to_pipes(text)
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line or re.fullmatch(r"[|\-:\s]+", line):
            continue
        if "|" in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
        elif "\t" in line:
            cells = [c.strip() for c in line.split("\t")]
        else:
            cells = [c.strip() for c in re.split(r"\s{2,}", line)]
        rows.append(cells)
    return rows


def parse_invoice(text: str) -> dict:
    """-> {supplier?: str, items: [{name, qty, rate?, gst_rate?, batch_no?, expiry?}], raw_rows}"""
    rows = _rows(text)
    supplier = None
    for r in rows[:8]:
        cand = " ".join(r)
        res = matching.search("party", cand, party_kind="supplier")
        if res["status"] == "found" and res["matches"][0]["score"] >= 85:
            supplier = res["matches"][0]["name"]
            break
    cols, items = None, []
    for r in rows:
        low = [c.lower() for c in r]
        if cols is None and sum(any(h in c for h in hs) for c in low for hs in [_HDR["name"], _HDR["qty"], _HDR["rate"]]) >= 2:
            cols = {}
            for i, c in enumerate(low):
                for key, hs in _HDR.items():
                    if key not in cols and any(h in c for h in hs):
                        cols[key] = i
                        break
            continue
        if cols is None or "name" not in cols or "qty" not in cols:
            continue
        get = lambda k: r[cols[k]] if k in cols and cols[k] < len(r) else ""  # noqa: E731
        name = get("name").strip()
        qty = _num(get("qty"))
        if not name or not qty or qty <= 0 or re.search(r"\b(total|grand|sub ?total|cgst|sgst)\b", name, re.I):
            continue
        item = {"name": name[:80], "qty": qty}
        rate = _num(get("rate"))
        if rate is not None:
            item["rate"] = rate
        mrp = _num(get("mrp"))
        if mrp:
            item["mrp"] = mrp
        gst = _num(get("gst"))
        if gst is not None and gst in (0, 3, 5, 12, 18, 28, 40):
            item["gst_rate"] = gst
        b = re.sub(r"[^A-Za-z0-9\-/]", "", get("batch"))[:30]
        if b:
            item["batch_no"] = b
        e = _expiry(get("expiry"))
        if e:
            item["expiry"] = e
        items.append(item)
    out = {"items": items}
    if supplier:
        out["supplier"] = supplier
    return out
