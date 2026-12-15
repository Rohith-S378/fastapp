import hashlib
import json
import logging
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from ..db.base import (
    get_db_path,
    get_prescription,
    claim_prescription,
    approve_prescription,
    reject_prescription,
    needs_clarification_prescription,
)
from backend.crypto.signer import sign_raw_payload

IDENTITIES = [
    "blue_circle",
    "orange_triangle",
    "green_square",
    "purple_diamond",
    "red_star",
]

router = APIRouter()


def load_identity_map() -> dict:
    path = Path(__file__).resolve().parents[3] / "shared/catalog/identity_and_pictograms.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {item["identity_id"]: item for item in data["identities"]}


def load_audio_manifest() -> dict:
    path = Path(__file__).resolve().parents[3] / "shared/catalog/audio_manifest.json"
    return json.loads(path.read_text(encoding="utf-8"))


def build_audio_clip_ids(
    identity_id: str,
    form: str,
    time_slot: str,
    quantity: int,
    food_rule: str,
) -> list[str]:
    manifest = load_audio_manifest()
    clips = {c["clip_id"]: c for c in manifest["clips"]}

    result = [f"slot_{time_slot}", f"id_{identity_id}"]

    if form == "tablet":
        result.append("qty_1_tablet" if quantity == 1 else "qty_2_tablets")
    elif form == "capsule":
        result.append("qty_1_capsule" if quantity == 1 else "qty_2_capsules")

    if food_rule == "before_food":
        result.append("food_before")
    elif food_rule == "after_food":
        result.append("food_after")
    else:
        result.append("food_anytime")

    return [c for c in result if c in clips]


def determine_food_rule(raw_food: str | None) -> str:
    normalized = (raw_food or "").lower().strip()
    if normalized in ("ac", "before food", "before_food"):
        return "before_food"
    if normalized in ("pc", "after food", "after_food"):
        return "after_food"
    return "anytime"


class ClaimRequest(BaseModel):
    rx_id: str
    claim_token: str


class ClaimResponse(BaseModel):
    rx_id: str
    medicines: list[dict]


class ApprovalRow(BaseModel):
    row_number: int = Field(ge=1)
    catalog_id: str = Field(min_length=1)
    frequency: str = Field(min_length=1)
    food_rule: Literal["before_food", "after_food", "anytime"]
    duration_days: int = Field(ge=1)
    dispensed_quantity: int = Field(ge=0)
    confirmed: Literal[True]
    high_risk: bool
    slot_anchors: dict


class ApproveRequest(BaseModel):
    rx_id: str
    claim_token: str
    medicine_count: int = Field(ge=1)
    medicines: list[ApprovalRow]
    action: Literal["approved", "rejected", "needs_clarification"] = "approved"
    pharmacist_id: str = "pharmacist"


class ApproveResponse(BaseModel):
    status: Literal["approved", "rejected", "needs_clarification"]
    plan_id: str | None = None
    raw_payload: str | None = None
    signature: str | None = None
    surplus_notes: list[str] = Field(default_factory=list)


def compute_plan_hash(plan: dict) -> str:
    canonical = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def frequency_to_slots(frequency: str) -> list[tuple[str, int]]:
    freq_map = {
        "OD": [("morning", 1)],
        "BD": [("morning", 1), ("night", 1)],
        "TDS": [("morning", 1), ("afternoon", 1), ("night", 1)],
        "HS": [("bedtime", 1)],
        "QID": [("morning", 1), ("afternoon", 1), ("night", 1), ("bedtime", 1)],
    }
    return freq_map.get(frequency.upper(), [("morning", 1)])


@router.post("/api/pharmacist/claim", response_model=ClaimResponse)
async def claim(request: ClaimRequest) -> ClaimResponse:
    success, reason = claim_prescription(request.rx_id, request.claim_token)
    if not success:
        if reason == "not_found":
            raise HTTPException(404, "Prescription not found or invalid claim token")
        raise HTTPException(409, f"Prescription cannot be claimed: {reason}")

    prescription = get_prescription(request.rx_id)
    if not prescription:
        raise HTTPException(404, "Prescription not found")

    review = prescription["review_json"]
    medicines = review.get("medicines", [])
    response_medicines = []
    for idx, med in enumerate(medicines, 1):
        requires_blind = med.get("requires_blind_entry", False)
        response_medicines.append({
            "row_number": idx,
            "crop_base64": med.get("crop_base64"),
            "triage_flags": med.get("triage_flags", []),
            "requires_blind_entry": requires_blind,
            "raw_pattern": None if requires_blind else med.get("raw_pattern"),
            "raw_frequency": None if requires_blind else med.get("raw_frequency"),
            "food_rule": None if requires_blind else med.get("food_rule"),
            "duration_days": None if requires_blind else med.get("duration_days"),
        })
    return ClaimResponse(rx_id=request.rx_id, medicines=response_medicines)


@router.post("/api/pharmacist/approve", response_model=ApproveResponse)
async def approve(request: ApproveRequest) -> ApproveResponse:
    prescription = get_prescription(request.rx_id)
    if not prescription:
        raise HTTPException(404, "Prescription not found")

    if request.medicine_count != len(request.medicines):
        raise HTTPException(400, "medicine_count does not match number of medicine rows submitted")

    claim_token_hash = hashlib.sha256(request.claim_token.encode("ascii")).hexdigest()
    if prescription["claim_token_hash"] != claim_token_hash:
        raise HTTPException(403, "Invalid claim token")

    if prescription["status"] != "in_review":
        raise HTTPException(409, f"Prescription is not in review status: {prescription['status']}")

    original_extraction = prescription["review_json"]

    if request.action == "rejected":
        ok = reject_prescription(
            request.rx_id,
            request.claim_token,
            request.pharmacist_id,
            {"reason": "pharmacist_rejected"},
            original_extraction,
        )
        if not ok:
            raise HTTPException(409, "Failed to reject prescription")
        return ApproveResponse(status="rejected")

    if request.action == "needs_clarification":
        ok = needs_clarification_prescription(
            request.rx_id,
            request.claim_token,
            request.pharmacist_id,
            {"reason": "needs_clarification"},
            original_extraction,
        )
        if not ok:
            raise HTTPException(409, "Failed to mark prescription as needs clarification")
        return ApproveResponse(status="needs_clarification")

    review_changes = {
        "pharmacist_id": request.pharmacist_id,
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "medicines": [m.model_dump() for m in request.medicines],
    }

    identity_map = load_identity_map()

    original_medicines = original_extraction.get("medicines", [])
    approved_medicines = []

    for idx, med_row in enumerate(request.medicines):
        original_row = original_medicines[idx] if idx < len(original_medicines) else {}
        requires_blind = original_row.get("requires_blind_entry", False)

        if requires_blind:
            raw_freq = original_row.get("raw_frequency", "").upper().strip()
            raw_food = original_row.get("food_rule", "")
            raw_duration = original_row.get("duration_days")

            submitted_freq = med_row.frequency.upper().strip()
            submitted_food = med_row.food_rule
            submitted_duration = med_row.duration_days

            if submitted_freq != raw_freq:
                raise HTTPException(400, f"Row {med_row.row_number}: blind entry frequency mismatch")
            if determine_food_rule(raw_food) != submitted_food:
                raise HTTPException(400, f"Row {med_row.row_number}: blind entry food rule mismatch")
            if raw_duration is not None and submitted_duration != raw_duration:
                raise HTTPException(400, f"Row {med_row.row_number}: blind entry duration mismatch")

        catalog_id = med_row.catalog_id
        drug = None
        catalog_path = Path(__file__).resolve().parents[3] / "shared/catalog/indian_drugs_catalog.json"
        for d in json.loads(catalog_path.read_text(encoding="utf-8")):
            if d["id"] == catalog_id:
                drug = d
                break

        if not drug:
            raise HTTPException(400, f"Row {med_row.row_number}: catalog_id not found")
        if drug["form"] == "syrup" or not drug["in_scope_v1"]:
            raise HTTPException(400, f"Row {med_row.row_number}: out-of-scope formulation cannot be approved")

        freq_slots = frequency_to_slots(med_row.frequency)
        if not freq_slots:
            raise HTTPException(400, f"Row {med_row.row_number}: unsupported frequency")

        daily_dose = sum(qty for _, qty in freq_slots)
        required_total = daily_dose * med_row.duration_days
        if med_row.dispensed_quantity < required_total:
            raise HTTPException(400, f"Row {med_row.row_number}: dispensed quantity shortage (need {required_total}, got {med_row.dispensed_quantity})")

        surplus_notes = []
        if med_row.dispensed_quantity > required_total:
            surplus_notes.append(f"Row {med_row.row_number}: surplus dispensed ({med_row.dispensed_quantity} vs required {required_total})")

        identity_id = IDENTITIES[idx % len(IDENTITIES)]
        identity_info = identity_map[identity_id]

        slots = []
        for slot_name, qty in freq_slots:
            anchor = med_row.slot_anchors.get(slot_name)
            if not anchor:
                raise HTTPException(400, f"Row {med_row.row_number}: missing slot anchor for {slot_name}")
            scheduled_time = anchor["scheduled_time"]
            grace_minutes = anchor["grace_minutes"]
            food_rule = determine_food_rule(med_row.food_rule)
            audio_ids = build_audio_clip_ids(identity_id, drug["form"], slot_name, qty, food_rule)
            slots.append({
                "time_slot": slot_name,
                "scheduled_time": scheduled_time,
                "grace_minutes": grace_minutes,
                "quantity": qty,
                "food_rule": food_rule,
                "audio_clip_ids": audio_ids,
            })

        approved_medicines.append({
            "med_id": f"med_{idx+1:02d}",
            "identity_id": identity_id,
            "form": drug["form"],
            "slots": slots,
            "duration_days": med_row.duration_days,
            "dispensed_quantity": med_row.dispensed_quantity,
            "high_risk": med_row.high_risk or drug.get("default_high_risk", False),
        })

    plan_id = f"plan_{request.rx_id[:8]}"
    issued_at = datetime.now(timezone.utc).isoformat()
    plan = {
        "plan_id": plan_id,
        "patient_id": f"patient_{request.rx_id[:8]}",
        "issued_at": issued_at,
        "medicines": approved_medicines,
    }

    plan_hash = compute_plan_hash(plan)
    raw_payload = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    signature = sign_raw_payload(raw_payload.encode("utf-8"))

    ok = approve_prescription(
        request.rx_id,
        request.claim_token,
        request.pharmacist_id,
        plan,
        raw_payload,
        signature,
        original_extraction,
        review_changes,
        plan_hash,
    )
    if not ok:
        raise HTTPException(409, "Failed to approve prescription")

    return ApproveResponse(
        status="approved",
        plan_id=plan_id,
        raw_payload=raw_payload,
        signature=signature,
        surplus_notes=surplus_notes,
    )