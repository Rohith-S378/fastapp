import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from .db_utils import get_db_path


def init_audit_table() -> None:
    path = get_db_path()
    if str(path) == ":memory:":
        return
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


def append_audit_log(
    rx_id: str,
    action: str,
    reviewer_id: str,
    original_extraction: dict,
    review_changes: dict,
    plan_hash: str,
) -> str:
    path = get_db_path()
    if str(path) == ":memory:":
        return "memory_hash"
    with closing(sqlite3.connect(path)) as db, db:
        prev_hash = "GENESIS"
        cursor = db.execute(
            "SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1"
        )
        row = cursor.fetchone()
        if row:
            prev_hash = row[0]

        entry_data = {
            "rx_id": rx_id,
            "action": action,
            "reviewer_id": reviewer_id,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "original_extraction_json": json.dumps(original_extraction, ensure_ascii=False, sort_keys=True),
            "review_changes_json": json.dumps(review_changes, ensure_ascii=False, sort_keys=True),
            "plan_hash": plan_hash,
            "prev_hash": prev_hash,
        }
        entry_hash = hashlib.sha256(
            json.dumps(entry_data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()

        db.execute(
            """INSERT INTO audit_logs (
                rx_id, action, reviewer_id, timestamp_utc,
                original_extraction_json, review_changes_json,
                plan_hash, prev_hash, entry_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                rx_id,
                action,
                reviewer_id,
                entry_data["timestamp_utc"],
                entry_data["original_extraction_json"],
                entry_data["review_changes_json"],
                plan_hash,
                prev_hash,
                entry_hash,
            ),
        )
    return entry_hash


def verify_audit_chain() -> bool:
    path = get_db_path()
    if str(path) == ":memory:":
        return True
    with closing(sqlite3.connect(path)) as db:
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
    if str(path) == ":memory:":
        return []
    with closing(sqlite3.connect(path)) as db:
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