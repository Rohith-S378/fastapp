import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.orm import DeclarativeBase

from ..safety_gate.approval import json_text, prepare_approval
from ..schemas.prescription import PharmacistApprovalRequest, PharmacistReviewDecision
from .audit import append_audit_log
from .db_utils import get_db_path


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""


class ReviewClosed(ValueError):
    pass


def _create_prescriptions(db: sqlite3.Connection) -> None:
    db.execute(
        """CREATE TABLE IF NOT EXISTS prescriptions (
            rx_id TEXT PRIMARY KEY,
            claim_token_hash TEXT NOT NULL,
            patient_token_hash TEXT NOT NULL,
            claim_expires_at TEXT NOT NULL,
            status TEXT NOT NULL,
            review_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )


def init_db() -> None:
    with closing(sqlite3.connect(get_db_path())) as db, db:
        _create_prescriptions(db)
        columns = {row[1] for row in db.execute("PRAGMA table_info(prescriptions)")}
        # Existing demo databases must be explicitly migrated instead of silently
        # retaining unauthenticated patient-plan access.
        if "patient_token_hash" not in columns:
            db.execute("ALTER TABLE prescriptions ADD COLUMN patient_token_hash TEXT NOT NULL DEFAULT ''")
        if "claim_expires_at" not in columns:
            db.execute("ALTER TABLE prescriptions ADD COLUMN claim_expires_at TEXT NOT NULL DEFAULT ''")


def save_upload_with_capabilities(status: str, review_data: dict) -> tuple[str, str, str]:
    rx_id = str(uuid4())
    claim_token = secrets.token_urlsafe(32)
    patient_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()
    patient_token_hash = hashlib.sha256(patient_token.encode("ascii")).hexdigest()
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()

    with closing(sqlite3.connect(get_db_path())) as db, db:
        _create_prescriptions(db)
        db.execute(
            "INSERT INTO prescriptions (rx_id, claim_token_hash, patient_token_hash, claim_expires_at, status, review_json) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (rx_id, token_hash, patient_token_hash, expires_at, status, json.dumps(review_data, ensure_ascii=False)),
        )

    return rx_id, claim_token, patient_token


def save_upload(status: str, review_data: dict) -> tuple[str, str]:
    """Compatibility helper for internal callers that do not need patient polling."""
    rx_id, claim_token, _patient_token = save_upload_with_capabilities(status, review_data)
    return rx_id, claim_token


def get_upload_status(rx_id: str, patient_token: str | None = None, *, require_patient_token: bool = False) -> tuple[str, dict] | None:
    with closing(sqlite3.connect(get_db_path())) as db:
        row = db.execute(
            "SELECT status, review_json, patient_token_hash FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        ).fetchone()

    if row is None:
        return None

    status, review_json, patient_hash = row
    if require_patient_token and (
        not patient_token or not patient_hash or not hmac.compare_digest(
            patient_hash, hashlib.sha256(patient_token.encode("utf-8")).hexdigest()
        )
    ):
        raise PermissionError("Invalid patient status capability")
    review_data = json.loads(review_json)
    if not isinstance(review_data, dict):
        raise ValueError("Stored prescription review data is invalid")
    return status, review_data


def claim_upload(rx_id: str, claim_token: str, reviewer_id: str) -> tuple[str, dict] | None:
    token_hash = hashlib.sha256(claim_token.encode("utf-8")).hexdigest()

    with closing(sqlite3.connect(get_db_path())) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT claim_token_hash, claim_expires_at, status, review_json FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        ).fetchone()
        if row is None:
            return None

        stored_hash, expires_at, status, review_json = row
        if not expires_at or datetime.fromisoformat(expires_at) <= datetime.now(timezone.utc):
            raise PermissionError("Claim capability has expired")
        if not hmac.compare_digest(stored_hash, token_hash):
            raise PermissionError("Invalid claim token")

        review_data = json.loads(review_json)
        if not isinstance(review_data, dict):
            raise ValueError("Stored prescription review data is invalid")
        owner = review_data.get("reviewer_id")
        if owner and owner != reviewer_id:
            raise PermissionError("This claim belongs to another reviewer")
        # Records created by the alternate router lacked authenticated review ownership.
        if status in {"pending_review", "pharmacist_claimed", "in_review", "flagged_conflict", "approved"} and not owner:
            review_data["reviewer_id"] = reviewer_id
            db.execute(
                "UPDATE prescriptions SET status = ?, review_json = ? WHERE rx_id = ?",
                ("pharmacist_claimed", json_text(review_data), rx_id),
            )
            status = "pharmacist_claimed"

    return status, review_data


def approve_upload(request: PharmacistApprovalRequest | PharmacistReviewDecision, reviewer_id: str) -> dict | None:
    rx_id = str(request.rx_id)
    claim_hash = hashlib.sha256(request.claim_token.encode("utf-8")).hexdigest()
    submission_hash = None
    if isinstance(request, PharmacistApprovalRequest):
        submission = request.model_dump(mode="json", exclude={"claim_token", "action", "pharmacist_id"})
        submission["medicines"].sort(key=lambda row: row["row_number"])
        submission_hash = hashlib.sha256(json_text(submission).encode("utf-8")).hexdigest()

    with closing(sqlite3.connect(get_db_path())) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT claim_token_hash, claim_expires_at, status, review_json FROM prescriptions WHERE rx_id = ?", (rx_id,)).fetchone()
        if row is None:
            return None
        stored_hash, expires_at, status, review_json = row
        review = json.loads(review_json)
        if not isinstance(review, dict):
            raise ValueError("Stored prescription review data is invalid")
        # A completed, identical approval is safe to replay to its owner even
        # after the one-time claim capability has been erased.
        if status == "signed" and request.action == "approved" and review.get("reviewer_id") == reviewer_id and review.get("approval_request_hash") == submission_hash:
            return {"status": "approved", **review["signed_plan"], "surplus": review["approval_surplus"]}
        if (not expires_at or datetime.fromisoformat(expires_at) <= datetime.now(timezone.utc)
                or not hmac.compare_digest(stored_hash, claim_hash) or review.get("reviewer_id") != reviewer_id):
            raise PermissionError("This prescription is not claimed by the current reviewer")
        if status != "pharmacist_claimed":
            raise ReviewClosed("This prescription is no longer open for approval")

        if request.action != "approved":
            append_audit_log(db, rx_id, request.action, reviewer_id, {"action": request.action},
                             original_extraction=review)
            db.execute("UPDATE prescriptions SET status = ?, claim_token_hash = ? WHERE rx_id = ?",
                       (request.action, "" if request.action == "rejected" else stored_hash, rx_id))
            return {"status": request.action}

        envelope, diff = prepare_approval(request, review)
        append_audit_log(db, rx_id, "approved", reviewer_id, {**diff, "signature": envelope["signature"]},
                         hashlib.sha256(envelope["raw_payload"].encode("utf-8")).hexdigest(), review)
        review.update(signed_plan=envelope, approval_request_hash=submission_hash, approval_surplus=diff["surplus"])
        db.execute("UPDATE prescriptions SET status = 'signed', claim_token_hash = '', review_json = ? WHERE rx_id = ?",
                   (json_text(review), rx_id))
    return {"status": "approved", **envelope, "surplus": diff["surplus"]}
