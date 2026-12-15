import hmac
import json
import sqlite3
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response

from ...crypto.signer import sign_raw_payload
from ...print.routes import ApprovedPrintData, print_router
from ..db.base import ReviewClosed, approve_upload, get_upload_status
from ..safety_gate.approval import ApprovalError
from ..safety_gate.validator import catalog
from ..schemas.prescription import (
    PharmacistApprovalRequest,
    PharmacistApprovalResponse,
    PharmacistDecisionResponse,
    PharmacistReviewDecision,
)
from .auth import reviewer


router = APIRouter()


@router.post("/api/pharmacist/approve", response_model=PharmacistApprovalResponse | PharmacistDecisionResponse)
def approve(request: PharmacistApprovalRequest | PharmacistReviewDecision, response: Response,
            reviewer_id: str = Depends(reviewer)):
    response.headers["Cache-Control"] = "no-store"
    try:
        result = approve_upload(request, reviewer_id)
    except ApprovalError as error:
        raise HTTPException(400, str(error)) from error
    except PermissionError as error:
        raise HTTPException(403, "This prescription is not claimed by the current reviewer") from error
    except ReviewClosed as error:
        raise HTTPException(409, "This prescription is no longer open for approval") from error
    except (sqlite3.Error, KeyError, TypeError, ValueError) as error:
        raise HTTPException(503, "Prescription signing or storage is unavailable") from error
    if result is None:
        raise HTTPException(404, "Prescription not found")
    return result


def approved_print_data(rx_id: UUID, reviewer_id: str = Depends(reviewer)) -> ApprovedPrintData:
    try:
        stored = get_upload_status(str(rx_id))
        if not stored or stored[0] != "signed" or stored[1].get("reviewer_id") != reviewer_id:
            raise HTTPException(404, "Approved prescription not found")
        envelope = stored[1]["signed_plan"]
        raw = envelope["raw_payload"]
        if not hmac.compare_digest(sign_raw_payload(raw.encode("utf-8")), envelope["signature"]):
            raise HTTPException(409, "Approved prescription signature could not be verified")
        plan = json.loads(raw)
        drugs = {drug["id"]: drug for drug in catalog()}
        labels = {med["med_id"]: (drugs[med["catalog_id"]]["brand_name"], drugs[med["catalog_id"]]["strength"])
                  for med in plan["medicines"]}
        return ApprovedPrintData(plan, labels)
    except (sqlite3.Error, KeyError, TypeError, ValueError) as error:
        raise HTTPException(503, "Approved prescription exports are unavailable") from error


router.include_router(print_router(approved_print_data))
