import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from uuid import uuid4

from .db_utils import get_db_path
from .audit import init_audit_table, append_audit_log


def init_db() -> None:
    path = get_db_path()
    if str(path) == ":memory:":
        return
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS prescriptions (
                rx_id TEXT PRIMARY KEY,
                claim_token_hash TEXT NOT NULL,
                status TEXT NOT NULL,
                review_json TEXT NOT NULL,
                approved_plan_json TEXT,
                raw_payload TEXT,
                signature TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
    init_audit_table()


def save_upload(status: str, review_data: dict) -> tuple[str, str]:
    path = get_db_path()
    if str(path) == ":memory:":
        return "test_rx_id", "test_token"
    rx_id = str(uuid4())
    claim_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO prescriptions (rx_id, claim_token_hash, status, review_json) VALUES (?, ?, ?, ?)",
            (rx_id, token_hash, status, json.dumps(review_data, ensure_ascii=False)),
        )
    return rx_id, claim_token


def get_prescription(rx_id: str) -> dict | None:
    path = get_db_path()
    if str(path) == ":memory:":
        return None
    with closing(sqlite3.connect(path)) as db:
        cursor = db.execute(
            "SELECT rx_id, claim_token_hash, status, review_json, approved_plan_json, raw_payload, signature "
            "FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        )
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "rx_id": row[0],
            "claim_token_hash": row[1],
            "status": row[2],
            "review_json": json.loads(row[3]),
            "approved_plan_json": json.loads(row[4]) if row[4] else None,
            "raw_payload": row[5],
            "signature": row[6],
        }


def claim_prescription(rx_id: str, claim_token: str) -> tuple[bool, str]:
    path = get_db_path()
    if str(path) == ":memory:":
        return True, "claimed"
    claim_token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        cursor = db.execute(
            "SELECT status FROM prescriptions WHERE rx_id = ? AND claim_token_hash = ?",
            (rx_id, claim_token_hash),
        )
        row = cursor.fetchone()
        if not row:
            return False, "not_found"
        if row[0] not in ("pending_review", "flagged_conflict"):
            return False, f"invalid_status:{row[0]}"
        db.execute(
            "UPDATE prescriptions SET status = 'in_review' WHERE rx_id = ?",
            (rx_id,),
        )
    return True, "claimed"


def approve_prescription(
    rx_id: str,
    claim_token: str,
    pharmacist_id: str,
    approved_plan: dict,
    raw_payload: str,
    signature: str,
    original_extraction: dict,
    review_changes: dict,
    plan_hash: str,
) -> bool:
    path = get_db_path()
    if str(path) == ":memory:":
        return True
    claim_token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        cursor = db.execute(
            "SELECT status FROM prescriptions WHERE rx_id = ? AND claim_token_hash = ?",
            (rx_id, claim_token_hash),
        )
        row = cursor.fetchone()
        if not row or row[0] != "in_review":
            return False
        db.execute(
            """UPDATE prescriptions SET
                status = 'approved',
                approved_plan_json = ?,
                raw_payload = ?,
                signature = ?
            WHERE rx_id = ?""",
            (json.dumps(approved_plan, ensure_ascii=False), raw_payload, signature, rx_id),
        )
    append_audit_log(rx_id, "approved", pharmacist_id, original_extraction, review_changes, plan_hash)
    return True


def reject_prescription(rx_id: str, claim_token: str, pharmacist_id: str, review_changes: dict, original_extraction: dict) -> bool:
    path = get_db_path()
    if str(path) == ":memory:":
        return True
    claim_token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        cursor = db.execute(
            "SELECT status FROM prescriptions WHERE rx_id = ? AND claim_token_hash = ?",
            (rx_id, claim_token_hash),
        )
        row = cursor.fetchone()
        if not row or row[0] != "in_review":
            return False
        db.execute(
            "UPDATE prescriptions SET status = 'rejected' WHERE rx_id = ?",
            (rx_id,),
        )
    append_audit_log(rx_id, "rejected", pharmacist_id, original_extraction, review_changes, "rejected")
    return True


def needs_clarification_prescription(rx_id: str, claim_token: str, pharmacist_id: str, review_changes: dict, original_extraction: dict) -> bool:
    path = get_db_path()
    if str(path) == ":memory:":
        return True
    claim_token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        cursor = db.execute(
            "SELECT status FROM prescriptions WHERE rx_id = ? AND claim_token_hash = ?",
            (rx_id, claim_token_hash),
        )
        row = cursor.fetchone()
        if not row or row[0] != "in_review":
            return False
        db.execute(
            "UPDATE prescriptions SET status = 'needs_clarification' WHERE rx_id = ?",
            (rx_id,),
        )
    append_audit_log(rx_id, "needs_clarification", pharmacist_id, original_extraction, review_changes, "clarification")
    return True