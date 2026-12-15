import json
import sqlite3
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from PIL import Image
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from scripts.ai.triage_secondary import triage_secondary

from ..approval import ApprovalValidationError, build_signed_approval
from ..db.base import (
    claim_upload,
    get_upload_for_approval,
    get_upload_status,
    save_signed_approval,
    save_upload,
)
from ..extraction.cropper import MAX_IMAGE_BYTES, crop_base64, jpeg_bytes, load_image
from ..extraction.gemini_client import ExtractionFailed, ExtractionUnavailable, extract_prescription
from ..safety_gate.validator import validate_medicine
from ..schemas.prescription import (
    PharmacistClaimRequest,
    PharmacistClaimResponse,
    PharmacistApprovalRequest,
    PharmacistApprovalResponse,
    PrescriptionStatusResponse,
    UploadResponse,
)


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
    try:
        extraction = extract_prescription(jpeg_bytes(image))
    except ExtractionUnavailable as error:
        raise HTTPException(503, str(error)) from error
    except ExtractionFailed as error:
        raise HTTPException(502, str(error)) from error

    if not extraction.is_prescription or not extraction.medicines:
        raise HTTPException(422, "No prescription medicine rows were found")

    rows = []
    warnings = []
    deterministic_warnings = []
    for row in extraction.medicines:
        catalog_id, flags = validate_medicine(row)
        deterministic_flags = list(flags)
        warnings.extend(deterministic_flags)

        classifier_text = " ".join(
            str(value).strip()
            for value in (
                "Tab" if row.form == "tablet" else "Cap" if row.form == "capsule" else None,
                row.name,
                row.brand,
                row.strength,
                row.form if row.form != "unknown" else None,
                row.raw_pattern,
                row.raw_frequency,
                row.raw_instructions,
                row.food_rule,
                f"for {row.duration_days} days" if row.duration_days is not None else None,
            )
            if value and str(value).strip()
        )
        secondary_flags = triage_secondary(classifier_text)
        flags = list(dict.fromkeys([*deterministic_flags, *secondary_flags]))

        crop = None
        if len(row.bounding_boxes) == 1:
            try:
                crop = crop_base64(image, row.bounding_boxes[0])
            except ValueError:
                pass
        if crop is None:
            flags.append("MISSING_MEDICINE_CROP")
            warnings.append("MISSING_MEDICINE_CROP")
            deterministic_warnings.append("MISSING_MEDICINE_CROP")
        rows.append({
            **row.model_dump(),
            "catalog_id": catalog_id,
            "crop_base64": crop,
            "triage_flags": flags,
            "requires_blind_entry": extraction.is_handwritten or bool(flags),
        })
        warnings.extend(secondary_flags)
        deterministic_warnings.extend(deterministic_flags)

    if "CONFLICT_DETECTED" in deterministic_warnings:
        status = "flagged_conflict"
    elif deterministic_warnings:
        status = "rejected_out_of_scope"
    else:
        status = "success"

    review = {"is_handwritten": extraction.is_handwritten, "medicines": rows, "upload_status": status}
    lifecycle = "rejected" if status == "rejected_out_of_scope" else "pending_review"
    try:
        rx_id, token = save_upload(lifecycle, review)
    except (sqlite3.Error, ValueError) as error:
        raise HTTPException(503, "Prescription review storage is unavailable") from error
    return UploadResponse(
        rx_id=rx_id,
        upload_id=rx_id,
        claim_token=token,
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
    response: Response,
) -> PrescriptionStatusResponse:
    response.headers["Cache-Control"] = "no-store"

    try:
        result = get_upload_status(str(rx_id))
    except (sqlite3.Error, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(503, "Prescription status storage is unavailable") from error

    if result is None:
        raise HTTPException(404, "Prescription not found")

    stored_status, review_data = result
    if stored_status in {"pending_review", "pharmacist_claimed", "rejected"}:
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
    response_model_exclude_unset=True,
)
def claim_prescription(
    request: PharmacistClaimRequest,
    response: Response,
) -> PharmacistClaimResponse:
    response.headers["Cache-Control"] = "no-store"

    try:
        result = claim_upload(str(request.rx_id), request.claim_token)
    except PermissionError as error:
        raise HTTPException(403, "Invalid claim token") from error
    except (sqlite3.Error, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(503, "Prescription claim storage is unavailable") from error

    if result is None:
        raise HTTPException(404, "Prescription not found")

    stored_status, review_data = result
    if stored_status != "pharmacist_claimed":
        raise HTTPException(409, "Prescription is not available for pharmacist review")

    try:
        response_medicines = []
        for row_number, medicine in enumerate(review_data["medicines"], start=1):
            if not isinstance(medicine, dict):
                raise TypeError("Stored medicine row is invalid")
            row_data = dict(medicine)
            if row_data.get("requires_blind_entry"):
                for field in (
                    "raw_pattern",
                    "raw_frequency",
                    "raw_instructions",
                    "food_rule",
                    "duration_days",
                ):
                    row_data.pop(field, None)
            row_data["row_number"] = row_number
            response_medicines.append(row_data)

        return PharmacistClaimResponse(
            rx_id=str(request.rx_id),
            status="claimed",
            upload_status=review_data["upload_status"],
            is_handwritten=review_data["is_handwritten"],
            medicines=response_medicines,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise HTTPException(503, "Stored prescription review data is incomplete") from error


@router.post(
    "/api/pharmacist/approve",
    response_model=PharmacistApprovalResponse,
)
def approve_prescription(
    request: PharmacistApprovalRequest,
    response: Response,
) -> PharmacistApprovalResponse:
    response.headers["Cache-Control"] = "no-store"
    rx_id = str(request.rx_id)

    try:
        result = get_upload_for_approval(rx_id, request.claim_token)
    except PermissionError as error:
        raise HTTPException(403, "Invalid claim token") from error
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    except (sqlite3.Error, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(503, "Prescription approval storage is unavailable") from error

    if result is None:
        raise HTTPException(404, "Prescription not found")
    stored_status, review_data = result

    # A retry after a successful commit returns the original signed response.
    if stored_status == "signed":
        prior_result = review_data.get("approval_result")
        if not isinstance(prior_result, dict):
            raise HTTPException(503, "Signed approval response is unavailable")
        try:
            return PharmacistApprovalResponse.model_validate(prior_result)
        except ValueError as error:
            raise HTTPException(503, "Stored signed approval response is invalid") from error

    try:
        signed_plan, quantity_notes = build_signed_approval(rx_id, review_data, request)
    except ApprovalValidationError as error:
        raise HTTPException(422, str(error)) from error
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(503, "Prescription signing is unavailable") from error

    approved_response = PharmacistApprovalResponse(
        rx_id=rx_id,
        status="signed",
        signed_plan=signed_plan,
        quantity_notes=quantity_notes,
    )
    review_data["signed_plan"] = signed_plan.model_dump()
    review_data["approval_result"] = approved_response.model_dump()

    try:
        save_signed_approval(rx_id, request.claim_token, review_data)
    except PermissionError as error:
        raise HTTPException(403, "Invalid claim token") from error
    except LookupError as error:
        raise HTTPException(404, "Prescription not found") from error
    except RuntimeError as error:
        # If another identical request won the race, return its committed result.
        try:
            latest = get_upload_for_approval(rx_id, request.claim_token)
        except (PermissionError, RuntimeError) as state_error:
            raise HTTPException(409, str(state_error)) from error
        if latest is not None and latest[0] == "signed":
            prior_result = latest[1].get("approval_result")
            if isinstance(prior_result, dict):
                return PharmacistApprovalResponse.model_validate(prior_result)
        raise HTTPException(409, str(error)) from error
    except (sqlite3.Error, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(503, "Prescription approval storage is unavailable") from error

    return approved_response
