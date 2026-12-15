import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from ..safety_gate.approval import json_text
from .db_utils import get_db_path


def init_audit_table() -> None:
    path = get_db_path()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rx_id TEXT NOT NULL,
                action TEXT NOT NULL,
                reviewer_id TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                original_extraction_json TEXT NOT NULL,
                review_changes_json TEXT NOT NULL,
                plan_hash TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            )"""
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_audit_rx_id ON audit_logs(rx_id)")


def _columns(db: sqlite3.Connection) -> set[str]:
    return {row[1] for row in db.execute("PRAGMA table_info(audit_logs)")}


def _append_legacy_log(db, rx_id, action, reviewer_id, changes, plan_hash, at) -> None:
    previous = db.execute("SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone()
    entry = {
        "rx_id": rx_id, "action": action, "reviewer_id": reviewer_id, "timestamp_utc": at,
        "original_extraction_json": "{}", "review_changes_json": json_text(changes),
        "plan_hash": plan_hash, "prev_hash": previous[0] if previous else "GENESIS",
    }
    entry_hash = hashlib.sha256(json.dumps(entry, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    db.execute("""INSERT INTO audit_logs (
        rx_id, action, reviewer_id, timestamp_utc, original_extraction_json, review_changes_json, plan_hash, prev_hash, entry_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", (*entry.values(), entry_hash))


def append_audit_log(db: sqlite3.Connection, rx_id: str, action: str, reviewer_id: str, changes: dict,
                     plan_hash: str = "", original_extraction: dict | None = None) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS audit_logs (
        sequence INTEGER PRIMARY KEY, rx_id TEXT NOT NULL, action TEXT NOT NULL, reviewer_id TEXT NOT NULL,
        created_at TEXT NOT NULL, original_extraction_json TEXT NOT NULL, diff_json TEXT NOT NULL,
        plan_hash TEXT NOT NULL, prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL UNIQUE
    )""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_logs
        BEGIN SELECT RAISE(ABORT, 'Approval audit is append-only'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_logs
        BEGIN SELECT RAISE(ABORT, 'Approval audit is append-only'); END""")
    at = datetime.now(timezone.utc).isoformat()
    if "sequence" not in _columns(db):
        # Continue an existing chain using the format that produced its historical hashes.
        _append_legacy_log(db, rx_id, action, reviewer_id, changes, plan_hash, at)
        return
    # Forward-compatible migration for databases created by the first audit
    # schema. Empty values make the historical limitation explicit while all
    # newly appended events are fully bound by the chain.
    columns = _columns(db)
    for column in ("action", "original_extraction_json", "plan_hash"):
        if column not in columns:
            db.execute(f"ALTER TABLE audit_logs ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    previous = db.execute("SELECT entry_hash FROM audit_logs ORDER BY sequence DESC LIMIT 1").fetchone()
    entry = (rx_id, action, reviewer_id, at, json_text(original_extraction or {}), json_text(changes),
             plan_hash, previous[0] if previous else "0" * 64)
    entry_hash = hashlib.sha256(json_text(entry).encode("utf-8")).hexdigest()
    db.execute("""INSERT INTO audit_logs (rx_id, action, reviewer_id, created_at, original_extraction_json,
        diff_json, plan_hash, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", (*entry, entry_hash))


def verify_audit_chain() -> bool:
    path = get_db_path()
    with closing(sqlite3.connect(path)) as db:
        columns = _columns(db)
        if not columns:
            return True
        if "sequence" in columns:
            expected_prev = "0" * 64
            rows = db.execute("""SELECT rx_id, action, reviewer_id, created_at, original_extraction_json,
                diff_json, plan_hash, prev_hash, entry_hash FROM audit_logs ORDER BY sequence""")
            for row in rows:
                if row[7] != expected_prev or row[8] != hashlib.sha256(json_text(row[:8]).encode("utf-8")).hexdigest():
                    return False
                expected_prev = row[8]
            return True
        cursor = db.execute(
            "SELECT id, rx_id, action, reviewer_id, timestamp_utc, "
            "original_extraction_json, review_changes_json, plan_hash, prev_hash, entry_hash "
            "FROM audit_logs ORDER BY id ASC"
        )
        expected_prev = "GENESIS"
        for row in cursor.fetchall():
            entry_data = {
                "rx_id": row[1],
                "action": row[2],
                "reviewer_id": row[3],
                "timestamp_utc": row[4],
                "original_extraction_json": row[5],
                "review_changes_json": row[6],
                "plan_hash": row[7],
                "prev_hash": row[8],
            }
            computed_hash = hashlib.sha256(
                json.dumps(entry_data, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest()
            if row[8] != expected_prev or row[9] != computed_hash:
                return False
            expected_prev = row[9]
    return True


def get_audit_logs_for_rx(rx_id: str) -> list[dict]:
    path = get_db_path()
    with closing(sqlite3.connect(path)) as db:
        columns = _columns(db)
        if not columns:
            return []
        if "sequence" in columns:
            rows = db.execute("""SELECT sequence, action, reviewer_id, created_at, original_extraction_json,
                diff_json, plan_hash, prev_hash, entry_hash
                FROM audit_logs WHERE rx_id = ? ORDER BY sequence""", (rx_id,))
            return [
                {"id": row[0], "rx_id": rx_id, "action": row[1], "reviewer_id": row[2], "timestamp_utc": row[3],
                 "original_extraction": json.loads(row[4]), "review_changes": json.loads(row[5]),
                 "plan_hash": row[6], "prev_hash": row[7], "entry_hash": row[8]}
                for row in rows
            ]
        cursor = db.execute(
            "SELECT id, rx_id, action, reviewer_id, timestamp_utc, "
            "original_extraction_json, review_changes_json, plan_hash, prev_hash, entry_hash "
            "FROM audit_logs WHERE rx_id = ? ORDER BY id ASC",
            (rx_id,),
        )
        return [
            {
                "id": row[0],
                "rx_id": row[1],
                "action": row[2],
                "reviewer_id": row[3],
                "timestamp_utc": row[4],
                "original_extraction": json.loads(row[5]),
                "review_changes": json.loads(row[6]),
                "plan_hash": row[7],
                "prev_hash": row[8],
                "entry_hash": row[9],
            }
            for row in cursor.fetchall()
        ]
