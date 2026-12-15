import json
import sqlite3
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from PIL import Image
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from scripts.ai.triage_secondary import AdaptionTriage, triage_backend, triage_secondary

from ..db.base import claim_upload, get_upload_status, save_upload_with_capabilities
from ..extraction.cropper import MAX_IMAGE_BYTES, crop_base64, jpeg_bytes, load_image, review_preview_base64
from ..extraction.gemini_client import ExtractionFailed, ExtractionUnavailable, extract_prescription
from ..safety_gate.approval import ADVISORY
from ..safety_gate.validator import secondary_triage, validate_medicine
from ..schemas.prescription import (
    PharmacistClaimRequest,
    PharmacistClaimResponse,
    PrescriptionStatusResponse,
    UploadResponse,
    UploadStatus,
)
from .auth import reviewer


router = APIRouter()
MAX_REQUEST_BYTES = MAX_IMAGE_BYTES + 64 * 1024


class UploadTooLarge(MultiPartException):
    pass


class InMemoryMultipartParser(MultiPartParser):
    spool_max_size = MAX_REQUEST_BYTES
    # Starlette 0.46 used this attribute name for the same spool threshold.
    max_file_size = MAX_REQUEST_BYTES


async def bounded_body(request: Request):
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > MAX_REQUEST_BYTES:
            raise UploadTooLarge("Prescription image is too large")
        yield chunk


async def read_upload(request: Request) -> bytes:
    media_type, _ = parse_options_header(request.headers.get("content-type"))
    if media_type != b"multipart/form-data":
        raise HTTPException(415, "Expected multipart/form-data")
    parser = InMemoryMultipartParser(request.headers, bounded_body(request), max_files=1, max_fields=2)
    try:
        form = await parser.parse()
    except UploadTooLarge as error:
        raise HTTPException(413, "Prescription image is too large") from error
    except (MultiPartException, MultipartParseError) as error:
        raise HTTPException(400, "Invalid multipart upload") from error

    try:
        if form.getlist("consent") != ["true"]:
            raise HTTPException(400, "Explicit consent=true is required")
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "Prescription image is required in the file field")
        data = await file.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(413, "Prescription image is too large")
        return data
    finally:
        await form.close()


def assess_upload(data: bytes) -> UploadResponse:
    try:
        image = load_image(data)
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise HTTPException(422, "Upload a valid JPEG, PNG or WebP prescription image") from error
    review_flags = []
    extraction = None
    try:
        extraction = extract_prescription(jpeg_bytes(image))
    except ExtractionUnavailable as error:
        raise HTTPException(503, str(error)) from error
    except ExtractionFailed:
        review_flags.append("EXTRACTION_FAILED")
    if extraction and not extraction.is_prescription:
        review_flags.append("PRESCRIPTION_NOT_RECOGNIZED")
    elif extraction and not extraction.medicines:
        review_flags.append("NO_MEDICINE_ROWS")

    rows = []
    warnings = review_flags.copy()
    handwritten = extraction.is_handwritten if extraction else True
    backend = triage_backend()
    for row in extraction.medicines if extraction and not review_flags else ():
        catalog_id, flags = validate_medicine(row)
        triage = AdaptionTriage(status="not_configured", label=None, reason=None)
        if backend == "adaption":
            triage = secondary_triage(row)
            flags.extend(triage.flags)
        elif backend != "off":
            classifier_text = " ".join(value for value in (
                row.form, row.name, row.brand, row.strength, row.raw_pattern, row.raw_frequency,
                row.raw_instructions, row.food_rule, f"for {row.duration_days} days" if row.duration_days else None,
            ) if value)
            flags.extend(triage_secondary(classifier_text))

        crop = None
        if len(row.bounding_boxes) == 1:
            try:
                crop = crop_base64(image, row.bounding_boxes[0])
            except ValueError:
                pass
        if crop is None:
            flags.append("MISSING_MEDICINE_CROP")
        rows.append({
            **row.model_dump(),
            "catalog_id": catalog_id,
            "crop_base64": crop,
            "triage_flags": list(dict.fromkeys(flags)),
            "adaption_triage": triage.model_dump(),
            "requires_blind_entry": handwritten or bool(flags),
        })
        warnings.extend(flags)

    blockers = set(warnings) - ADVISORY
    status: UploadStatus
    if review_flags:
        status = "needs_manual_review"
    elif blockers & {"CONFLICT_DETECTED", "SECONDARY_CONFLICT_DETECTED"}:
        status = "flagged_conflict"
    elif blockers:
        status = "flagged_out_of_scope"
    else:
        status = "success"

    review = {"is_handwritten": handwritten, "medicines": rows, "upload_status": status, "review_flags": review_flags}
    if review_flags or "MISSING_MEDICINE_CROP" in blockers:
        review["review_image_base64"] = review_preview_base64(image)
    try:
        rx_id, token, patient_token = save_upload_with_capabilities("pending_review", review)
    except (sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Prescription review storage is unavailable") from error
    return UploadResponse(
        rx_id=rx_id,
        upload_id=rx_id,
        claim_token=token,
        patient_token=patient_token,
        status=status,
        safety_warnings=list(dict.fromkeys(warnings)),
    )


@router.post(
    "/api/rx/upload",
    response_model=UploadResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file", "consent"],
                        "properties": {
                            "file": {"type": "string", "format": "binary"},
                            "consent": {"type": "boolean"},
                        },
                    },
                },
            },
        },
    },
)
async def upload(request: Request, response: Response) -> UploadResponse:
    data = await read_upload(request)
    result = await run_in_threadpool(assess_upload, data)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get(
    "/api/rx/{rx_id}/status",
    response_model=PrescriptionStatusResponse,
)
def prescription_status(
    rx_id: UUID,
    patient_token: str,
    response: Response,
) -> PrescriptionStatusResponse:
    response.headers["Cache-Control"] = "no-store"

    try:
        result = get_upload_status(str(rx_id), patient_token, require_patient_token=True)
    except PermissionError as error:
        raise HTTPException(404, "Prescription not found") from error
    except (sqlite3.Error, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(503, "Prescription status storage is unavailable") from error

    if result is None:
        raise HTTPException(404, "Prescription not found")

    stored_status, review_data = result
    if stored_status in {"pending_review", "pharmacist_claimed", "in_review", "flagged_conflict",
                         "approved", "needs_clarification", "rejected"}:
        patient_status = "rejected" if stored_status == "rejected" else "pending_review"
        return PrescriptionStatusResponse(
            rx_id=str(rx_id),
            status=patient_status,
            signed_plan=None,
        )

    if stored_status == "signed":
        signed_plan = review_data.get("signed_plan")
        if not isinstance(signed_plan, dict):
            raise HTTPException(503, "Signed prescription plan is unavailable")
        return PrescriptionStatusResponse(
            rx_id=str(rx_id),
            status="signed",
            signed_plan=signed_plan,
        )

    raise HTTPException(503, "Prescription has an unsupported workflow status")


@router.post(
    "/api/pharmacist/claim",
    response_model=PharmacistClaimResponse,
)
def claim_prescription(
    request: PharmacistClaimRequest,
    response: Response,
    reviewer_id: str = Depends(reviewer),
) -> PharmacistClaimResponse:
    response.headers["Cache-Control"] = "no-store"

    try:
        result = claim_upload(str(request.rx_id), request.claim_token, reviewer_id)
    except PermissionError as error:
        raise HTTPException(403, "This prescription cannot be claimed with these credentials") from error
    except (sqlite3.Error, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(503, "Prescription claim storage is unavailable") from error

    if result is None:
        raise HTTPException(404, "Prescription not found")

    stored_status, review_data = result
    if stored_status != "pharmacist_claimed":
        raise HTTPException(409, "Prescription is not available for pharmacist review")

    try:
        medicines = []
        for number, source in enumerate(review_data["medicines"], start=1):
            flags = list(dict.fromkeys(source.get("triage_flags", [])))
            blind = bool(review_data["is_handwritten"] or source.get("requires_blind_entry") or flags)
            triage = source.get("adaption_triage") or AdaptionTriage(status="not_recorded", label=None, reason=None)
            row = {field: source.get(field) for field in ("name", "brand", "catalog_id", "crop_base64")}
            row.update(row_number=number, requires_blind_entry=blind, triage_flags=flags, adaption_triage=triage)
            if not blind:
                row.update({field: source.get(field) for field in ("raw_pattern", "raw_frequency", "food_rule", "duration_days")})
            medicines.append(row)
        return PharmacistClaimResponse(
            rx_id=str(request.rx_id),
            status="claimed",
            upload_status=review_data["upload_status"],
            is_handwritten=review_data["is_handwritten"],
            medicines=medicines,
            review_flags=review_data.get("review_flags", []),
            review_image_base64=review_data.get("review_image_base64"),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(503, "Stored prescription review data is incomplete") from error
