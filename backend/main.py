import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .app.api.rx import router
from .app.api.approval import router as approval_router


load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(title="MAATRA")
origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
origins.extend(origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip())
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])
app.include_router(router)
app.include_router(approval_router)


@app.middleware("http")
async def prevent_status_caching(request, call_next):
    response = await call_next(request)
    if (
        request.url.path.startswith("/api/rx/") and request.url.path.endswith("/status")
    ) or request.url.path.startswith("/api/pharmacist/") or "/pdf/" in request.url.path:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
