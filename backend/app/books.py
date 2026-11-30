"""query_books: the model writes its own read-only query for any question about the books.

The model composes ONE SQLite SELECT; the database does all arithmetic. Safety layers:
  1. a separate connection opened read-only (file:...?mode=ro)
  2. sqlite3 authorizer: only SELECT/READ on whitelisted tables and a whitelist of functions;
     everything else (PRAGMA, ATTACH, writes, the shop/drafts/audit tables) is denied
  3. single statement only, must start with SELECT/WITH
  4. a progress handler aborts long-running queries; at most MAX_ROWS rows are returned
"""
from __future__ import annotations

import re
import sqlite3
import time

from . import db

MAX_ROWS = 50
MAX_STEPS = 2_000_000          # VM steps before abort (~well under a second on a laptop)

ALLOWED_TABLES = {"items", "batches", "parties", "invoices", "invoice_lines", "stock_moves", "ledger_entries"}
BLOCKED_TABLES = {"shop", "drafts", "audit_log", "skills", "plan_txns"}   # PIN hash, raw turns, internals
_REAL: set[str] = set()


def _real_tables() -> set[str]:
    if not _REAL:
        _REAL.update(r["name"] for r in db.q("SELECT name FROM sqlite_master WHERE type IN ('table','view')"))
    return _REAL


ALLOWED_FUNCS = {
    "sum", "count", "avg", "min", "max", "total", "round", "abs", "coalesce", "ifnull", "nullif", "date", "datetime",
    "strftime", "julianday", "lower", "upper", "length", "substr", "trim", "instr", "replace", "cast", "group_concat",
    "printf", "json_extract", "json_each", "iif", "like", "matches_party", "matches_item",
}

SCHEMA_DOC = """SQLite tables you may SELECT from (money is INTEGER paise: divide by 100 for rupees; keep the
suffix _paise in column aliases so the app formats it, e.g. SUM(total_paise) AS sales_paise):
- items(id, name, aliases JSON, salt, unit, mrp_paise [selling price incl. GST], cost_paise, gst_rate, reorder_level, active)
- batches(id, item_id, batch_no, expiry 'YYYY-MM-DD')
- parties(id, name, aliases, kind 'customer'|'supplier', phone, credit_days)
- invoices(id, kind 'sale'|'purchase', party_id, number, payment_mode 'cash'|'udhaar'|'upi', taxable_paise, gst_paise,
  total_paise, status 'posted'|'reversed', created_at 'YYYY-MM-DD HH:MM:SS' local time)
- invoice_lines(id, invoice_id, item_id, batch_id, qty, rate_paise, gst_rate, taxable_paise, gst_paise, amount_paise)
- stock_moves(id, item_id, batch_id, qty [+in/-out], reason 'opening'|'sale'|'purchase'|'reversal'|'adjust', created_at)
  -> current stock of an item = SUM(qty) over its stock_moves
- ledger_entries(id, txn_id, account, party_id, debit_paise, credit_paise, ref_type, created_at)
  -> a customer's udhaar balance = SUM(debit_paise - credit_paise) WHERE account='receivable' AND party_id=?
Find people/items by the SPOKEN name with matches_party(parties.id, 'Sharma ji') = 1 and
matches_item(items.id, 'Dolo') = 1 (phonetic + alias matching), never with LIKE on names.
Rules: one SELECT (WITH allowed), only these tables, only posted invoices count (status='posted'),
dates with date('now','localtime'), LIMIT 50."""


class QueryError(Exception):
    pass


def _authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        # arg1 = table name. Real tables must be whitelisted; secrets/internals are always denied.
        # Names that aren't real tables (CTE aliases, subquery names) are allowed.
        if arg1 in BLOCKED_TABLES or (arg1 or "").startswith("sqlite_"):
            return sqlite3.SQLITE_DENY
        if arg1 in ALLOWED_TABLES or arg1 not in _real_tables():
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK if (arg2 or "").lower() in ALLOWED_FUNCS else sqlite3.SQLITE_DENY
    if action == getattr(sqlite3, "SQLITE_RECURSIVE", 33):     # WITH RECURSIVE
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _resolver(kind: str):
    """SQL function backed by the app's phonetic/alias matcher: matches_party(id, 'Sharma ji')."""
    from . import matching
    cache: dict[str, set[int]] = {}

    def f(entity_id, spoken):
        if entity_id is None or not spoken:
            return 0
        if spoken not in cache:
            r = matching.search(kind, str(spoken), limit=10)
            cache[spoken] = {m["id"] for m in r["matches"]}
        return 1 if entity_id in cache[spoken] else 0
    return f


def _connect_ro() -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{db.DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.create_function("matches_party", 2, _resolver("party"), deterministic=True)
    c.create_function("matches_item", 2, _resolver("item"), deterministic=True)
    c.set_authorizer(_authorizer)
    return c


def run(sql: str) -> dict:
    sql = (sql or "").strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", sql):
        raise QueryError("only a single SELECT (or WITH … SELECT) is allowed")
    if ";" in sql:
        raise QueryError("only one statement is allowed")
    c = _connect_ro()
    steps = {"n": 0}

    def guard():
        steps["n"] += 1
        return 1 if steps["n"] > MAX_STEPS // 1000 else 0   # handler runs every 1000 VM steps

    c.set_progress_handler(guard, 1000)
    t0 = time.perf_counter()
    try:
        cur = c.execute(sql)
        rows = cur.fetchmany(MAX_ROWS + 1)
        cols = [d[0] for d in cur.description or []]
    except sqlite3.DatabaseError as e:
        msg = str(e)
        if "interrupted" in msg:
            msg = "query too slow; add filters or a LIMIT"
        elif "not authorized" in msg or "prohibited" in msg:
            msg = "only SELECT on the allowed tables is permitted"
        raise QueryError(msg) from None
    finally:
        c.close()
    truncated = len(rows) > MAX_ROWS
    rows = [list(r) for r in rows[:MAX_ROWS]]
    return {"columns": cols, "rows": rows, "truncated": truncated, "ms": int((time.perf_counter() - t0) * 1000)}


def single_value(res: dict) -> tuple[str, object] | None:
    if len(res["rows"]) == 1 and len(res["columns"]) == 1:
        return res["columns"][0], res["rows"][0][0]
    return None
