import os
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[3] / "maatra.db"


def get_db_path() -> Path:
    database_url = os.getenv("DATABASE_URL") or f"sqlite:///{DEFAULT_DB}"
    path = database_url.removeprefix("sqlite:///")
    if path == database_url or not path:
        raise ValueError("DATABASE_URL must specify a SQLite file")
    return Path(path) if path != ":memory:" else Path(":memory:")