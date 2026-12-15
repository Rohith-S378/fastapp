import hashlib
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
