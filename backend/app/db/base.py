import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4


DEFAULT_DB = Path(__file__).resolve().parents[3] / "maatra.db"


def save_upload(status: str, review_data: dict) -> tuple[str, str]:
    database_url = os.getenv("DATABASE_URL") or f"sqlite:///{DEFAULT_DB}"
    path = database_url.removeprefix("sqlite:///")
    if path == database_url or not path or path == ":memory:":
        raise ValueError("DATABASE_URL must specify a SQLite file")

    rx_id = str(uuid4())
    claim_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(claim_token.encode("ascii")).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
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
            "INSERT INTO prescriptions (rx_id, claim_token_hash, status, review_json) VALUES (?, ?, ?, ?)",
            (rx_id, token_hash, status, json.dumps(review_data, ensure_ascii=False)),
        )
    return rx_id, claim_token
