import json
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from .app.api.rx import router as rx_router
from .app.api.pharmacist import router as pharmacist_router
from .app.db.base import init_db, get_prescription
from .print.routes import ApprovedPrintData, print_router

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(title="MAATRA")

origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
origins.extend(origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip())
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

app.include_router(rx_router)
app.include_router(pharmacist_router)


def load_authorized_approval(rx_id: str, authorization: str = Header(default="")) -> ApprovedPrintData:
    if not authorization:
        raise HTTPException(403, "Authorization header required")
    prescription = get_prescription(rx_id)
    if not prescription:
        raise HTTPException(404, "Prescription not found")
    if prescription["status"] != "approved":
        raise HTTPException(409, "Prescription not approved")
    if not prescription.get("approved_plan_json"):
        raise HTTPException(404, "Approved plan not available")

    plan = prescription["approved_plan_json"]
    labels = {}
    for med in plan.get("medicines", []):
        med_id = med.get("med_id")
        if med_id:
            catalog_id = None
            for m in prescription.get("review_json", {}).get("medicines", []):
                if m.get("catalog_id"):
                    catalog_id = m["catalog_id"]
                    break
            if catalog_id:
                catalog_path = Path(__file__).resolve().parents[1] / "shared/catalog/indian_drugs_catalog.json"
                catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
                for drug in catalog:
                    if drug["id"] == catalog_id:
                        labels[med_id] = (drug["brand_name"], drug["strength"])
                        break

    return ApprovedPrintData(plan=plan, labels=labels)


app.include_router(print_router(load_authorized_approval))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.on_event("startup")
def startup():
    init_db()