"""Deterministic validation and signed-plan construction for pharmacist approvals."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from backend.app.safety_gate.validator import catalog, validate_medicine
from backend.app.schemas.prescription import (
    MedicineExtraction,
    PharmacistApprovalRequest,
    PharmacistApprovalRow,
    SignedPlanEnvelope,
)
from backend.crypto.signer import sign_raw_payload


FREQUENCY_COUNTS = {"OD": 1, "BD": 2, "TDS": 3, "HS": 1}
SLOT_ORDER = ("morning", "afternoon", "night", "bedtime")
PATTERN = re.compile(r"^\s*(\d+)\s*-\s*(\d+)\s*-\s*(\d+)\s*$")
FREQUENCY_TOKEN = re.compile(r"\b(?:OD|BD|TDS|HS)\b", re.IGNORECASE)


class ApprovalValidationError(ValueError):
    """An approval request fails a deterministic business or safety check."""


def _food_directives(original: dict) -> set[str]:
    values = " ".join(
        str(original.get(key) or "")
        for key in ("food_rule", "raw_instructions", "raw_frequency")
    ).casefold()
    directives = set()
    if re.search(r"\bac\b|\bbefore[_ ]+food\b|\bbefore\s+meals?\b", values):
        directives.add("before_food")
    if re.search(r"\bpc\b|\bafter[_ ]+food\b|\bafter\s+meals?\b", values):
        directives.add("after_food")
    if re.search(r"\banytime\b|\bwith\s+or\s+without\s+food\b", values):
        directives.add("anytime")
    return directives


def _original_pattern(original: dict) -> tuple[int, int, int] | None:
    value = str(original.get("raw_pattern") or "").strip()
    normalized = value.translate(str.maketrans("–—−", "---"))
    match = PATTERN.fullmatch(normalized)
    if not match:
        return None
    return tuple(int(item) for item in match.groups())


def _check_blind_entry(original: dict, approved: PharmacistApprovalRow) -> None:
    directions = " ".join(
        str(original.get(key) or "")
        for key in ("raw_frequency", "raw_instructions")
    )
    raw_frequencies = {value.upper() for value in FREQUENCY_TOKEN.findall(directions)}
    if raw_frequencies and raw_frequencies != {approved.frequency}:
        raise ApprovalValidationError(
            f"Row {approved.row_number} frequency does not match the prescription"
        )

    pattern = _original_pattern(original)
    if pattern is not None:
        original_quantities = {
            slot: quantity
            for slot, quantity in zip(SLOT_ORDER[:3], pattern)
            if quantity > 0
        }
        if approved.frequency == "HS" and pattern == (0, 0, 1):
            original_quantities = {"bedtime": 1}
        approved_quantities = {
            slot: anchor.quantity
            for slot, anchor in approved.slot_anchors.items()
        }
        if original_quantities != approved_quantities:
            raise ApprovalValidationError(
                f"Row {approved.row_number} schedule does not match the prescription"
            )

    original_duration = original.get("duration_days")
    if original_duration is not None and original_duration != approved.duration_days:
        raise ApprovalValidationError(
            f"Row {approved.row_number} duration does not match the prescription"
        )

    food_directives = _food_directives(original)
    if len(food_directives) > 1 or (
        food_directives and food_directives != {approved.food_rule}
    ):
        raise ApprovalValidationError(
            f"Row {approved.row_number} food instruction does not match the prescription"
        )


def build_signed_approval(
    rx_id: str,
    review_data: dict,
    request: PharmacistApprovalRequest,
) -> tuple[SignedPlanEnvelope, list[dict[str, int | str]]]:
    """Validate pharmacist edits, assemble the zero-PHI plan, and sign its exact JSON."""
    originals = review_data.get("medicines")
    if review_data.get("upload_status") != "success":
        raise ApprovalValidationError(
            "Conflicting or out-of-scope prescriptions cannot be approved"
        )
    if not isinstance(originals, list) or not originals:
        raise ApprovalValidationError("The stored prescription has no medicine rows")
    if request.medicine_count != len(originals) or request.medicine_count != len(request.medicines):
        raise ApprovalValidationError(
            "Medicine count does not match the claimed prescription"
        )
    if request.medicine_count > 5:
        raise ApprovalValidationError(
            "The routine supports at most five uniquely identified medicines"
        )

    by_row = {index + 1: row for index, row in enumerate(originals)}
    submitted_rows = {row.row_number for row in request.medicines}
    if len(submitted_rows) != len(request.medicines) or submitted_rows != set(by_row):
        raise ApprovalValidationError(
            "Approval rows must match every source row exactly once"
        )

    catalog_by_id = {drug["id"]: drug for drug in catalog()}
    catalog_root = Path(__file__).resolve().parents[2] / "shared" / "catalog"
    identities_data = json.loads(
        (catalog_root / "identity_and_pictograms.json").read_text(encoding="utf-8")
    )
    identities = identities_data.get("identities")
    if not isinstance(identities, list) or request.medicine_count > len(identities):
        raise ApprovalValidationError(
            "There are not enough distinct medicine identities for this routine"
        )

    identities_by_row = {
        row_number: identities[index]
        for index, row_number in enumerate(sorted(submitted_rows))
    }
    medicines = []
    quantity_notes: list[dict[str, int | str]] = []
    used_catalog_ids: set[str] = set()
    food_audio = {
        "before_food": "food_before",
        "after_food": "food_after",
        "anytime": "food_anytime",
    }

    for approved in request.medicines:
        original = by_row[approved.row_number]
        flags = set(original.get("triage_flags") or [])
        if flags.intersection({"CONFLICT_DETECTED", "MISSING_MEDICINE_CROP"}) or any(
            flag.startswith("OUT_OF_SCOPE_") for flag in flags
        ):
            raise ApprovalValidationError(
                f"Row {approved.row_number} has a blocking safety flag"
            )
        if original.get("crop_base64") is None:
            raise ApprovalValidationError(
                f"Row {approved.row_number} has no prescription crop"
            )

        drug = catalog_by_id.get(approved.catalog_id)
        if (
            drug is None
            or not drug.get("in_scope_v1")
            or drug.get("form") not in {"tablet", "capsule"}
        ):
            raise ApprovalValidationError(
                f"Row {approved.row_number} must use a supported catalogue medicine"
            )
        stored_catalog_id = original.get("catalog_id")
        if stored_catalog_id and stored_catalog_id != approved.catalog_id:
            raise ApprovalValidationError(
                f"Row {approved.row_number} catalogue medicine does not match the claim"
            )
        if approved.catalog_id in used_catalog_ids:
            raise ApprovalValidationError(
                "A catalogue medicine cannot be approved on multiple rows"
            )
        used_catalog_ids.add(approved.catalog_id)

        anchor_names = set(approved.slot_anchors)
        if len(anchor_names) != FREQUENCY_COUNTS[approved.frequency]:
            raise ApprovalValidationError(
                f"Row {approved.row_number} frequency and schedule anchors do not match"
            )
        if (approved.frequency == "HS" and anchor_names != {"bedtime"}) or (
            approved.frequency != "HS" and "bedtime" in anchor_names
        ):
            raise ApprovalValidationError(
                f"Row {approved.row_number} has an invalid bedtime schedule"
            )

        _check_blind_entry(original, approved)
        if drug.get("default_high_risk") and not approved.high_risk:
            raise ApprovalValidationError(
                f"Row {approved.row_number} cannot clear the catalogue high-risk setting"
            )

        checked_catalog_id, flags = validate_medicine(
            MedicineExtraction(
                name=drug["brand_name"],
                brand=drug["brand_name"],
                strength=drug["strength"],
                form=drug["form"],
                raw_frequency=approved.frequency,
                food_rule=approved.food_rule,
                duration_days=approved.duration_days,
            )
        )
        if checked_catalog_id != drug["id"] or flags:
            raise ApprovalValidationError(
                f"Row {approved.row_number} failed deterministic validation"
            )

        daily_quantity = sum(anchor.quantity for anchor in approved.slot_anchors.values())
        expected_quantity = daily_quantity * approved.duration_days
        if approved.dispensed_quantity < expected_quantity:
            raise ApprovalValidationError(
                f"Row {approved.row_number} dispensed quantity is below the planned amount"
            )
        surplus = approved.dispensed_quantity - expected_quantity
        if surplus:
            quantity_notes.append(
                {
                    "row_number": approved.row_number,
                    "expected_quantity": expected_quantity,
                    "dispensed_quantity": approved.dispensed_quantity,
                    "surplus_quantity": surplus,
                    "note": "Dispensed quantity exceeds the planned amount.",
                }
            )

        identity = identities_by_row[approved.row_number]
        slots = []
        for slot_name in SLOT_ORDER:
            anchor = approved.slot_anchors.get(slot_name)
            if anchor is None:
                continue
            form_suffix = (
                "tablet" if drug["form"] == "tablet" else "capsule"
            )
            quantity_suffix = form_suffix if anchor.quantity == 1 else f"{form_suffix}s"
            quantity_audio = f"qty_{anchor.quantity}_{quantity_suffix}"
            slots.append(
                {
                    "time_slot": slot_name,
                    "scheduled_time": anchor.scheduled_time,
                    "grace_minutes": anchor.grace_minutes,
                    "quantity": anchor.quantity,
                    "food_rule": approved.food_rule,
                    "audio_clip_ids": [
                        f"slot_{slot_name}",
                        identity["audio_clip_id"],
                        quantity_audio,
                        food_audio[approved.food_rule],
                    ],
                }
            )
        medicines.append(
            {
                "med_id": f"med_{approved.row_number:02d}",
                "identity_id": identity["identity_id"],
                "form": drug["form"],
                "slots": slots,
                "duration_days": approved.duration_days,
                "dispensed_quantity": approved.dispensed_quantity,
                "high_risk": approved.high_risk or bool(drug.get("default_high_risk")),
            }
        )

    plan = {
        "plan_id": str(uuid4()),
        # Upload currently has no patient ID; use the opaque prescription UUID.
        "patient_id": rx_id,
        "issued_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "medicines": medicines,
    }
    raw_payload = json.dumps(plan, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    signature = sign_raw_payload(raw_payload.encode("utf-8"))
    return SignedPlanEnvelope(raw_payload=raw_payload, signature=signature), quantity_notes
