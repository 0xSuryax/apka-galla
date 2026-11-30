"""Single local SQLite file. No shop data leaves the machine."""
from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.environ.get("GALLA_DB", Path(__file__).resolve().parent.parent / "data" / "galla.sqlite"))

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS shop (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL,
    shop_type TEXT NOT NULL,           -- tool pack: kirana | chemist | wholesale | restaurant | general
    category TEXT,                     -- the owner's own words, e.g. "mobile repair aur accessories"
    language TEXT NOT NULL,            -- hi | ta | te | bn | mr | gu | kn
    gstin TEXT,
    owner_pin_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',     -- JSON list, grows with corrections
    salt TEXT,                               -- chemist: composition, e.g. "paracetamol 650mg"
    unit TEXT NOT NULL DEFAULT 'pc',
    mrp_paise INTEGER NOT NULL,              -- selling price per unit, GST inclusive
    cost_paise INTEGER NOT NULL DEFAULT 0,   -- purchase price per unit, GST exclusive
    gst_rate REAL NOT NULL DEFAULT 0,        -- percent
    hsn TEXT,
    reorder_level REAL NOT NULL DEFAULT 5,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id),
    batch_no TEXT NOT NULL,
    expiry TEXT,                             -- YYYY-MM-DD
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS parties (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    kind TEXT NOT NULL DEFAULT 'customer',   -- customer | supplier
    phone TEXT,
    credit_days INTEGER NOT NULL DEFAULT 30
);

CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,                      -- sale | purchase
    party_id INTEGER REFERENCES parties(id),
    number TEXT NOT NULL,
    payment_mode TEXT NOT NULL,              -- cash | udhaar | upi
    taxable_paise INTEGER NOT NULL,
    gst_paise INTEGER NOT NULL,
    total_paise INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'posted',   -- posted | reversed
    draft_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS invoice_lines (
    id INTEGER PRIMARY KEY,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id),
    item_id INTEGER NOT NULL REFERENCES items(id),
    batch_id INTEGER REFERENCES batches(id),
    qty REAL NOT NULL,
    rate_paise INTEGER NOT NULL,
    gst_rate REAL NOT NULL,
    taxable_paise INTEGER NOT NULL,
    gst_paise INTEGER NOT NULL,
    amount_paise INTEGER NOT NULL
);

-- Append-only double entry. Each txn_id balances: sum(debit) == sum(credit).
CREATE TABLE IF NOT EXISTS ledger_entries (
    id INTEGER PRIMARY KEY,
    txn_id TEXT NOT NULL,
    account TEXT NOT NULL,                   -- cash | sales | gst_output | gst_input | purchases | receivable | payable | opening_equity
    party_id INTEGER REFERENCES parties(id),
    debit_paise INTEGER NOT NULL DEFAULT 0,
    credit_paise INTEGER NOT NULL DEFAULT 0,
    ref_type TEXT,                           -- invoice | payment | opening | reversal
    ref_id INTEGER,
    reverses_txn TEXT,
    narration TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS stock_moves (
    id INTEGER PRIMARY KEY,
    txn_id TEXT NOT NULL,
    item_id INTEGER NOT NULL REFERENCES items(id),
    batch_id INTEGER REFERENCES batches(id),
    qty REAL NOT NULL,                       -- + in, - out
    reason TEXT NOT NULL,                    -- opening | sale | purchase | reversal
    ref_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,                      -- sale | purchase | payment | reversal
    payload TEXT NOT NULL,                   -- JSON, fully computed by the ledger engine
    status TEXT NOT NULL DEFAULT 'pending',  -- pending | confirmed | committed | cancelled
    requires_pin INTEGER NOT NULL DEFAULT 0,
    confirmed_at TEXT,
    confirmed_by TEXT,                       -- 'ui-tap' | 'ui-voice'
    committed_txn TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    role TEXT,
    channel TEXT,                            -- voice | text | photo | ui | system
    language TEXT,
    input TEXT,
    tool_calls TEXT,                         -- JSON
    result TEXT,                             -- JSON (trimmed)
    reply TEXT,
    model TEXT,
    latency_ms INTEGER,
    cost_inr REAL
);

-- Composed plans (propose_changes): one row per committed plan, so undo can find it even
-- when it touched only the catalogue (no ledger rows).
CREATE TABLE IF NOT EXISTS plan_txns (
    txn_id TEXT PRIMARY KEY,
    summary TEXT NOT NULL,
    draft_id TEXT,
    reversed_by TEXT,
    created_at TEXT NOT NULL
);

-- Field-level history of catalogue edits (price, alias, reorder level, active), for undo + audit.
CREATE TABLE IF NOT EXISTS item_changes (
    id INTEGER PRIMARY KEY,
    txn_id TEXT NOT NULL,
    item_id INTEGER NOT NULL REFERENCES items(id),
    field TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    reverses_txn TEXT,
    created_at TEXT NOT NULL
);

-- Saved voice commands ("skills"): a named, validated sequence of tool calls.
CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    calls TEXT NOT NULL,          -- JSON [{name, args}], each allow-listed + schema-validated
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE INDEX IF NOT EXISTS ix_ledger_party ON ledger_entries(party_id, account);
CREATE INDEX IF NOT EXISTS ix_moves_item ON stock_moves(item_id);
CREATE INDEX IF NOT EXISTS ix_inv_created ON invoices(created_at);

-- Enforce append-only at the database level.
CREATE TRIGGER IF NOT EXISTS ledger_no_update BEFORE UPDATE ON ledger_entries
BEGIN SELECT RAISE(ABORT, 'ledger_entries is append-only'); END;
CREATE TRIGGER IF NOT EXISTS ledger_no_delete BEFORE DELETE ON ledger_entries
BEGIN SELECT RAISE(ABORT, 'ledger_entries is append-only'); END;
CREATE TRIGGER IF NOT EXISTS moves_no_update BEFORE UPDATE ON stock_moves
BEGIN SELECT RAISE(ABORT, 'stock_moves is append-only'); END;
CREATE TRIGGER IF NOT EXISTS moves_no_delete BEFORE DELETE ON stock_moves
BEGIN SELECT RAISE(ABORT, 'stock_moves is append-only'); END;
CREATE TRIGGER IF NOT EXISTS changes_no_update BEFORE UPDATE ON item_changes
BEGIN SELECT RAISE(ABORT, 'item_changes is append-only'); END;
CREATE TRIGGER IF NOT EXISTS changes_no_delete BEFORE DELETE ON item_changes
BEGIN SELECT RAISE(ABORT, 'item_changes is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    global _conn, DB_PATH
    with _lock:
        if path is not None:
            DB_PATH = Path(path)
            if _conn is not None:
                _conn.close()
                _conn = None
        if _conn is None:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.executescript(SCHEMA)
            # migrations for databases created by earlier versions
            cols = {r[1] for r in _conn.execute("PRAGMA table_info(shop)")}
            if "category" not in cols:
                _conn.execute("ALTER TABLE shop ADD COLUMN category TEXT")
        return _conn


def conn() -> sqlite3.Connection:
    return connect()


@contextmanager
def tx():
    """Serialised write transaction."""
    c = conn()
    with _lock:
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise


def q(sql: str, *args) -> list[sqlite3.Row]:
    with _lock:
        return conn().execute(sql, args).fetchall()


def q1(sql: str, *args) -> sqlite3.Row | None:
    with _lock:
        return conn().execute(sql, args).fetchone()


def reset(path: Path | str | None = None) -> None:
    """Delete the database file (used by onboarding 'start fresh' and tests)."""
    global _conn
    p = Path(path) if path else DB_PATH
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None
        for suffix in ("", "-wal", "-shm"):
            f = Path(str(p) + suffix)
            if f.exists():
                f.unlink()
    connect(p)
