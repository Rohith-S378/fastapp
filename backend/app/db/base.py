import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import DeclarativeBase

from ..safety_gate.approval import json_text, prepare_approval
from ..schemas.prescription import PharmacistApprovalRequest


DEFAULT_DB = Path(__file__).resolve().parents[3] / "maatra.db"


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""


class ReviewClosed(ValueError):
    pass


def _database_path() -> str:
    database_url = os.getenv("DATABASE_URL") or f"sqlite:///{DEFAULT_DB}"
    path = database_url.removeprefix("sqlite:///")
    if path == database_url or not path or path == ":memory:":
        raise ValueError("DATABASE_URL must specify a SQLite file")
    return path


def save_upload(status: str, review_data: dict) -> tuple[str, str]:
    rx_id = str(uuid4())
    claim_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()

    with closing(sqlite3.connect(_database_path())) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS prescriptions (
                rx_id TEXT PRIMARY KEY,
                claim_token_hash TEXT NOT NULL,
                status TEXT NOT NULL,
                review_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        db.execute(
            "INSERT INTO prescriptions (rx_id, claim_token_hash, status, review_json) "
            "VALUES (?, ?, ?, ?)",
            (rx_id, token_hash, status, json.dumps(review_data, ensure_ascii=False)),
        )

    return rx_id, claim_token


def get_upload_status(rx_id: str) -> tuple[str, dict] | None:
    with closing(sqlite3.connect(_database_path())) as db:
        row = db.execute(
            "SELECT status, review_json FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        ).fetchone()

    if row is None:
        return None

    status, review_json = row
    review_data = json.loads(review_json)
    if not isinstance(review_data, dict):
        raise ValueError("Stored prescription review data is invalid")
    return status, review_data


def claim_upload(rx_id: str, claim_token: str, reviewer_id: str) -> tuple[str, dict] | None:
    token_hash = hashlib.sha256(claim_token.encode("utf-8")).hexdigest()

    with closing(sqlite3.connect(_database_path())) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT claim_token_hash, status, review_json FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        ).fetchone()
        if row is None:
            return None

        stored_hash, status, review_json = row
        if not hmac.compare_digest(stored_hash, token_hash):
            raise PermissionError("Invalid claim token")

        review_data = json.loads(review_json)
        if not isinstance(review_data, dict):
            raise ValueError("Stored prescription review data is invalid")
        owner = review_data.get("reviewer_id")
        if owner and owner != reviewer_id:
            raise PermissionError("This claim belongs to another reviewer")
        if status in {"pending_review", "pharmacist_claimed"} and not owner:
            review_data["reviewer_id"] = reviewer_id
            db.execute(
                "UPDATE prescriptions SET status = ?, review_json = ? WHERE rx_id = ?",
                ("pharmacist_claimed", json_text(review_data), rx_id),
            )
            status = "pharmacist_claimed"

    return status, review_data


def approve_upload(request: PharmacistApprovalRequest, reviewer_id: str) -> dict | None:
    rx_id = str(request.rx_id)
    claim_hash = hashlib.sha256(request.claim_token.encode("utf-8")).hexdigest()
    submission = request.model_dump(mode="json", exclude={"claim_token"})
    submission["medicines"].sort(key=lambda row: row["row_number"])
    submission_hash = hashlib.sha256(json_text(submission).encode("utf-8")).hexdigest()

    with closing(sqlite3.connect(_database_path())) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT claim_token_hash, status, review_json FROM prescriptions WHERE rx_id = ?", (rx_id,)).fetchone()
        if row is None:
            return None
        stored_hash, status, review_json = row
        review = json.loads(review_json)
        if not isinstance(review, dict):
            raise ValueError("Stored prescription review data is invalid")
        if not hmac.compare_digest(stored_hash, claim_hash) or review.get("reviewer_id") != reviewer_id:
            raise PermissionError("This prescription is not claimed by the current reviewer")
        if status == "signed" and review.get("approval_request_hash") == submission_hash:
            return {**review["signed_plan"], "surplus": review["approval_surplus"]}
        if status != "pharmacist_claimed":
            raise ReviewClosed("This prescription is no longer open for approval")

        envelope, diff = prepare_approval(request, review)
        _append_approval_audit(db, rx_id, reviewer_id, {**diff, "signature": envelope["signature"]})
        review.update(signed_plan=envelope, approval_request_hash=submission_hash, approval_surplus=diff["surplus"])
        db.execute("UPDATE prescriptions SET status = 'signed', review_json = ? WHERE rx_id = ?", (json_text(review), rx_id))
    return {**envelope, "surplus": diff["surplus"]}


def _append_approval_audit(db: sqlite3.Connection, rx_id: str, reviewer_id: str, diff: dict):
    db.execute("""CREATE TABLE IF NOT EXISTS audit_logs (
        sequence INTEGER PRIMARY KEY, rx_id TEXT NOT NULL, reviewer_id TEXT NOT NULL,
        created_at TEXT NOT NULL, diff_json TEXT NOT NULL, prev_hash TEXT NOT NULL,
        entry_hash TEXT NOT NULL UNIQUE
    )""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_logs
        BEGIN SELECT RAISE(ABORT, 'Approval audit is append-only'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_logs
        BEGIN SELECT RAISE(ABORT, 'Approval audit is append-only'); END""")
    previous = db.execute("SELECT entry_hash FROM audit_logs ORDER BY sequence DESC LIMIT 1").fetchone()
    prev_hash = previous[0] if previous else "0" * 64
    at = datetime.now(timezone.utc).isoformat()
    diff_json = json_text(diff)
    entry_hash = hashlib.sha256(json_text([rx_id, reviewer_id, at, diff_json, prev_hash]).encode("utf-8")).hexdigest()
    db.execute("""INSERT INTO audit_logs(rx_id, reviewer_id, created_at, diff_json, prev_hash, entry_hash)
        VALUES (?, ?, ?, ?, ?, ?)""", (rx_id, reviewer_id, at, diff_json, prev_hash, entry_hash))
