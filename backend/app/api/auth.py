import hmac
import json
import os

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


bearer = HTTPBearer(auto_error=False)


def reviewer(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    try:
        keys = json.loads(os.getenv("MAATRA_PHARMACIST_KEYS", "{}"))
    except ValueError as error:
        raise HTTPException(503, "Pharmacist access is unavailable") from error
    if not isinstance(keys, dict) or not keys or any(
        not name.strip() or not isinstance(key, str) or len(key) < 32 for name, key in keys.items()
    ) or len(set(keys.values())) != len(keys):
        raise HTTPException(503, "Pharmacist access is unavailable")
    if credentials:
        match = next((name for name, key in keys.items() if hmac.compare_digest(
            key.encode("utf-8"), credentials.credentials.encode("utf-8"),
        )), None)
        if match:
            return match
    raise HTTPException(401, "A valid pharmacist access key is required", headers={"WWW-Authenticate": "Bearer"})
