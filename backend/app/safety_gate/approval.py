import json
import re
from datetime import datetime, timezone
from functools import lru_cache

from ...crypto.signer import sign_raw_payload
from ..schemas.prescription import ApprovalRow, MedicineExtraction, PharmacistApprovalRequest
from .validator import CATALOG_PATH, FOOD_RULES, FREQUENCY_COUNTS, catalog, normalize, validate_medicine


TIME_SLOTS = ("morning", "afternoon", "night", "bedtime")
FOOD_CLIPS = {"before_food": "food_before", "after_food": "food_after", "anytime": "food_anytime"}
ADVISORY = {"SECONDARY_TRIAGE_UNAVAILABLE"}


class ApprovalError(ValueError):
    pass


def json_text(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@lru_cache(maxsize=1)
def identities():
    data = json.loads(CATALOG_PATH.with_name("identity_and_pictograms.json").read_text(encoding="utf-8"))
    return data["identities"]


def pattern(value: str | None):
    clean = re.sub(r"\s+", "", (value or "").translate(str.maketrans("–—−", "---")))
    if re.fullmatch(r"[012]-[012]-[012]", clean) and clean != "0-0-0":
        return dict((slot, int(quantity)) for slot, quantity in zip(TIME_SLOTS, clean.split("-")) if quantity != "0")
    return None


def approved_slots(row: ApprovalRow, source: MedicineExtraction, identity: dict, form: str) -> list[dict]:
    written_pattern = pattern(source.raw_pattern)
    entered_pattern = pattern(row.frequency)
    written_frequency = (source.raw_frequency or "").strip().upper()
    entered_frequency = row.frequency.strip().upper()
    anchors = row.slot_anchors
    if written_pattern is not None:
        if written_frequency == "HS":
            if entered_frequency != "HS" or written_pattern.keys() != {"night"}:
                raise ApprovalError("Enter HS and confirm the bedtime dose on the prescription")
            counts = {"bedtime": written_pattern["night"]}
        elif entered_pattern == written_pattern:
            counts = written_pattern
        else:
            raise ApprovalError("The entered frequency does not match the prescription pattern")
    elif written_frequency in FREQUENCY_COUNTS:
        expected_count = FREQUENCY_COUNTS[written_frequency]
        if entered_frequency == written_frequency:
            counts = {slot: anchor.quantity for slot, anchor in anchors.items()}
        elif entered_pattern is not None and len(entered_pattern) == expected_count:
            counts = entered_pattern
        else:
            raise ApprovalError("The entered frequency does not match the prescription")
        if len(counts) != expected_count or any(value is None for value in counts.values()):
            raise ApprovalError("Confirm the pill quantity and schedule for each written dose")
        if written_frequency == "HS" and counts.keys() != {"bedtime"}:
            raise ApprovalError("HS requires a bedtime anchor")
    else:
        raise ApprovalError("A verified prescription frequency is required")
    if counts.keys() != anchors.keys():
        raise ApprovalError("Schedule anchors must match the verified dose slots")
    slots = []
    for slot in TIME_SLOTS:
        if slot not in counts:
            continue
        anchor = anchors[slot]
        quantity = counts[slot]
        if anchor.quantity is not None and anchor.quantity != quantity:
            raise ApprovalError("The entered pill quantity does not match the dose pattern")
        if slots and anchor.scheduled_time <= slots[-1]["scheduled_time"]:
            raise ApprovalError("Schedule anchors must be in time order")
        slots.append({
            "time_slot": slot, "scheduled_time": anchor.scheduled_time, "grace_minutes": anchor.grace_minutes,
            "quantity": quantity, "food_rule": row.food_rule, "audio_clip_ids": [
                f"slot_{slot}", identity["audio_clip_id"], f"qty_{quantity}_{form}{'s' if quantity == 2 else ''}",
                FOOD_CLIPS[row.food_rule],
            ],
        })
    return slots


def prepare_approval(request: PharmacistApprovalRequest, review: dict) -> tuple[dict, dict]:
    if set(review.get("review_flags", ())) - ADVISORY:
        raise ApprovalError("This prescription requires manual review before it can be signed")
    source_rows = review.get("medicines", [])
    if not source_rows or request.medicine_count != len(source_rows) or len(request.medicines) != len(source_rows):
        raise ApprovalError("The medicine count must match the prescription")
    if len(source_rows) > len(identities()):
        raise ApprovalError("The prescription has more medicines than available identities")
    rows = sorted(request.medicines, key=lambda item: item.row_number)
    if [row.row_number for row in rows] != list(range(1, len(source_rows) + 1)) or not all(row.confirmed for row in rows):
        raise ApprovalError("Confirm every original medicine row once")
    if len({row.catalog_id for row in rows}) != len(rows):
        raise ApprovalError("A catalogue medicine appears more than once")

    by_id = {drug["id"]: drug for drug in catalog()}
    medicines, changes, surplus = [], [], []
    for row, stored, identity in zip(rows, source_rows, identities()):
        source = MedicineExtraction.model_validate(stored)
        drug_id, flags = validate_medicine(source)
        if set(flags) or set(stored.get("triage_flags", ())) - ADVISORY or not stored.get("crop_base64"):
            raise ApprovalError(f"Row {row.row_number} has an unresolved safety flag or missing crop")
        if drug_id != row.catalog_id:
            raise ApprovalError(f"Row {row.row_number} does not match the verified catalogue medicine")
        if row.duration_days != source.duration_days:
            raise ApprovalError(f"Row {row.row_number} duration does not match the prescription")
        food = FOOD_RULES.get(normalize(source.food_rule or ""))
        if food and row.food_rule != food:
            raise ApprovalError(f"Row {row.row_number} food rule does not match the prescription")
        drug = by_id[row.catalog_id]
        try:
            slots = approved_slots(row, source, identity, drug["form"])
        except ApprovalError as error:
            raise ApprovalError(f"Row {row.row_number}: {error}") from error
        required = sum(slot["quantity"] for slot in slots) * row.duration_days
        if row.dispensed_quantity < required:
            raise ApprovalError(f"Row {row.row_number} has fewer pills than required ({required})")
        if row.dispensed_quantity > required:
            surplus.append({"row_number": row.row_number, "required": required, "dispensed": row.dispensed_quantity})
        medicines.append({
            "med_id": str(row.row_number), "catalog_id": row.catalog_id, "identity_id": identity["identity_id"], "form": drug["form"],
            "slots": slots, "duration_days": row.duration_days, "dispensed_quantity": row.dispensed_quantity,
            "high_risk": row.high_risk or drug["default_high_risk"],
        })
        changes.append({"source_row": row.row_number, "blind_entry": stored.get("requires_blind_entry", False),
                        "written_frequency": source.raw_pattern or source.raw_frequency,
                        "verified": row.model_dump(mode="json")})

    raw = json_text({
        "plan_id": str(request.rx_id), "patient_id": str(request.rx_id),
        "issued_at": datetime.now(timezone.utc).isoformat(), "time_zone": "Asia/Kolkata", "medicines": medicines,
    })
    return {"raw_payload": raw, "signature": sign_raw_payload(raw.encode("utf-8"))}, {"rows": changes, "surplus": surplus}
