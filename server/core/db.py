"""SQLite storage for Kithwell (stdlib only, WAL mode)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS medications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    dose TEXT NOT NULL DEFAULT '',
    schedule TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    supply_days INTEGER NOT NULL DEFAULT 30,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS doses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medication_id INTEGER NOT NULL REFERENCES medications(id),
    status TEXT NOT NULL,
    taken_at TEXT NOT NULL DEFAULT (datetime('now')),
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS handoffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    illness TEXT NOT NULL DEFAULT '',
    patient TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL DEFAULT '',
    situation TEXT NOT NULL DEFAULT '',
    synthesis TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS fsa_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL DEFAULT '',
    amount_cents INTEGER NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT 'dependent-care',
    entry_date TEXT NOT NULL DEFAULT (date('now')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def get_db(path: Path | str) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def init_db(path: Path | str) -> sqlite3.Connection:
    return get_db(path)


def row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row) if row is not None else {}


def list_medications(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM medications ORDER BY id").fetchall()
    return [row_to_dict(r) for r in rows]


def add_medication(conn: sqlite3.Connection, name: str, dose: str = "", schedule: str = "", notes: str = "", supply_days: int = 30) -> dict:
    cur = conn.execute(
        "INSERT INTO medications (name, dose, schedule, notes, supply_days) VALUES (?, ?, ?, ?, ?)",
        (name, dose, schedule, notes, int(supply_days)),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM medications WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_dict(row)


def log_dose(conn: sqlite3.Connection, medication_id: int, status: str, note: str = "") -> dict:
    cur = conn.execute(
        "INSERT INTO doses (medication_id, status, note) VALUES (?, ?, ?)",
        (int(medication_id), status, note),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM doses WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_dict(row)


def list_doses(conn: sqlite3.Connection, medication_id: int | None = None) -> list[dict]:
    if medication_id is None:
        rows = conn.execute("SELECT * FROM doses ORDER BY id DESC LIMIT 200").fetchall()
    else:
        rows = conn.execute("SELECT * FROM doses WHERE medication_id = ? ORDER BY id DESC LIMIT 200", (int(medication_id),)).fetchall()
    return [row_to_dict(r) for r in rows]
