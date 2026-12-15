import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import DeclarativeBase


DEFAULT_DB = Path(__file__).resolve().parents[3] / "maatra.db"


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""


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


def claim_upload(rx_id: str, claim_token: str) -> tuple[str, dict] | None:
    token_hash = hashlib.sha256(claim_token.encode("utf-8")).hexdigest()

    with closing(sqlite3.connect(_database_path())) as db, db:
        row = db.execute(
            "SELECT claim_token_hash, status, review_json FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        ).fetchone()
        if row is None:
            return None

        stored_hash, status, review_json = row
        if not hmac.compare_digest(stored_hash, token_hash):
            raise PermissionError("Invalid claim token")

        if status == "pending_review":
            db.execute(
                "UPDATE prescriptions SET status = ? WHERE rx_id = ? AND status = ?",
                ("pharmacist_claimed", rx_id, "pending_review"),
            )
            status = "pharmacist_claimed"

        review_data = json.loads(review_json)
        if not isinstance(review_data, dict):
            raise ValueError("Stored prescription review data is invalid")

    return status, review_data


def get_upload_for_approval(rx_id: str, claim_token: str) -> tuple[str, dict] | None:
    """Read a claimed upload after validating its bearer token."""
    token_hash = hashlib.sha256(claim_token.encode("utf-8")).hexdigest()
    with closing(sqlite3.connect(_database_path())) as db:
        row = db.execute(
            "SELECT claim_token_hash, status, review_json FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        ).fetchone()

    if row is None:
        return None
    stored_hash, status, review_json = row
    if not hmac.compare_digest(stored_hash, token_hash):
        raise PermissionError("Invalid claim token")
    if status not in {"pharmacist_claimed", "signed"}:
        raise RuntimeError("Prescription is not available for approval")
    review_data = json.loads(review_json)
    if not isinstance(review_data, dict):
        raise ValueError("Stored prescription review data is invalid")
    return status, review_data


def save_signed_approval(
    rx_id: str,
    claim_token: str,
    review_data: dict,
) -> None:
    """Atomically save the signed plan and transition a claimed upload to signed."""
    token_hash = hashlib.sha256(claim_token.encode("utf-8")).hexdigest()
    with closing(sqlite3.connect(_database_path(), timeout=10)) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT claim_token_hash, status FROM prescriptions WHERE rx_id = ?",
            (rx_id,),
        ).fetchone()
        if row is None:
            db.rollback()
            raise LookupError("Prescription not found")
        stored_hash, status = row
        if not hmac.compare_digest(stored_hash, token_hash):
            db.rollback()
            raise PermissionError("Invalid claim token")
        if status != "pharmacist_claimed":
            db.rollback()
            raise RuntimeError("Prescription is not available for approval")

        updated = db.execute(
            "UPDATE prescriptions SET status = ?, review_json = ? "
            "WHERE rx_id = ? AND status = ?",
            ("signed", json.dumps(review_data, ensure_ascii=False), rx_id, "pharmacist_claimed"),
        )
        if updated.rowcount != 1:
            db.rollback()
            raise RuntimeError("Prescription state changed during approval")
        db.commit()
