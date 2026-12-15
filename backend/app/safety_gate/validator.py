import json
import logging
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from ..schemas.prescription import MedicineExtraction

CATALOG_PATH = Path(__file__).resolve().parents[3] / "shared/catalog/indian_drugs_catalog.json"
FREQUENCY_COUNTS = {"OD": 1, "BD": 2, "TDS": 3, "HS": 1}
FOOD_RULES = {
    "ac": "before_food",
    "before food": "before_food",
    "pc": "after_food",
    "after food": "after_food",
    "anytime": "anytime",
    "with or without food": "anytime",
}
PATTERN = re.compile(r"(?<![\w./-])\d+(?:\s*-\s*\d+)+(?![\w./-])")
FREQUENCY = re.compile(r"\b(?:OD|BD|TDS|HS)\b", re.IGNORECASE)
UNSUPPORTED = re.compile(
    r"\b(?:sos|prn|as needed|if needed|taper\w*|alternate[ -]days?|"
    r"every other day|every \d+ (?:days?|hours?)|half|halves|weekly|"
    r"increase|decrease|reduce|then)\b|[½¼¾⅓⅔]|\b\d+\s*/\s*\d+\b|\b\d+\.\d+\b",
    re.IGNORECASE,
)
LIQUID = re.compile(r"\b(?:syrup|syp|liquid|suspension|drops|solution)\b|\d\s*ml\b", re.IGNORECASE)


def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


@lru_cache(maxsize=1)
def catalog():
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def catalog_match(row: MedicineExtraction):
    written_names = {normalize(value) for value in (row.name, row.brand) if value and value.strip()}
    strength = normalize(row.strength or "").replace(" ", "")
    matches = []
    for drug in catalog():
        named = {normalize(value) for value in [drug["brand_name"], *drug["aliases"]]}
        named.add(normalize(drug["generic_name"]))
        if written_names & named and (not strength or strength == normalize(drug["strength"]).replace(" ", "")):
            matches.append(drug)
    return matches[0] if len(matches) == 1 else None


def notation_flags(row: MedicineExtraction) -> list[str]:
    pattern_text = (row.raw_pattern or "").strip()
    frequency_text = (row.raw_frequency or "").strip().upper()
    directions = " ".join((pattern_text, frequency_text, row.raw_instructions or ""))
    directions = directions.translate(str.maketrans("–—−", "---"))
    doses = {
        tuple(int(slot.strip()) for slot in match.split("-"))
        for match in PATTERN.findall(directions)
    }
    frequencies = {value.upper() for value in FREQUENCY.findall(directions)}

    flags = []
    if UNSUPPORTED.search(directions) or any(
        len(slots) != 3 or not 0 < sum(slots) or any(value > 2 for value in slots)
        for slots in doses
    ):
        flags.append("OUT_OF_SCOPE_SCHEDULE")
    if (
        len(doses) > 1
        or len(frequencies) > 1
        or any(sum(value > 0 for value in slots) != FREQUENCY_COUNTS[freq] for slots in doses for freq in frequencies)
        or ("HS" in frequencies and any(len(slots) == 3 and slots[:2] != (0, 0) for slots in doses))
    ):
        flags.append("CONFLICT_DETECTED")
    if (
        (pattern_text and not PATTERN.fullmatch(pattern_text.translate(str.maketrans("–—−", "---"))))
        or (frequency_text and frequency_text not in FREQUENCY_COUNTS)
        or not (doses or frequencies)
    ):
        flags.append("UNVERIFIED_SCHEDULE")

    food_rule = normalize(row.food_rule or "")
    if food_rule and food_rule not in FOOD_RULES:
        flags.append("UNVERIFIED_FOOD_RULE")
    food_tokens = set(re.findall(r"\b(?:ac|pc)\b", (directions + " " + food_rule).lower()))
    if {"ac", "pc"} <= food_tokens:
        flags.append("CONFLICT_DETECTED")
    if row.duration_days is None:
        flags.append("UNVERIFIED_DURATION")
    return flags


def apply_secondary_triage(row: MedicineExtraction, flags: list[str]) -> list[str]:
    written = " ".join(value for value in (row.name, row.brand, row.strength, row.raw_instructions) if value)
    if not written.strip():
        return flags

    try:
        from scripts.ai.triage_secondary import triage_secondary
        secondary_flags = triage_secondary(written)
        if secondary_flags:
            has_conflict = "CONFLICT_DETECTED" in flags
            has_oes = "OUT_OF_SCOPE_ESCALATE" in flags
            new_flags = list(flags)
            for sf in secondary_flags:
                if sf == "SECONDARY_CONFLICT_DETECTED" and not has_conflict:
                    new_flags.append("SECONDARY_TRIAGE_ESCALATION")
                    new_flags.append("CONFLICT_DETECTED")
                elif sf == "SECONDARY_OUT_OF_SCOPE_ESCALATE" and not has_oes:
                    new_flags.append("SECONDARY_TRIAGE_ESCALATION")
                    new_flags.append("OUT_OF_SCOPE_ESCALATE")
                elif sf == "SECONDARY_TRIAGE_UNAVAILABLE":
                    new_flags.append("SECONDARY_TRIAGE_UNAVAILABLE")
            return list(dict.fromkeys(new_flags))
    except (ImportError, RuntimeError, ValueError, OSError) as e:
        logging.warning(f"Secondary triage unavailable: {e}")
        flags.append("SECONDARY_TRIAGE_UNAVAILABLE")
    return flags


def validate_medicine(row: MedicineExtraction) -> tuple[str | None, list[str]]:
    drug = catalog_match(row)
    flags = notation_flags(row)
    written = " ".join(value for value in (row.name, row.brand, row.strength, row.raw_instructions) if value)
    if row.form == "syrup" or LIQUID.search(written) or (drug and drug["form"] == "syrup"):
        flags.append("OUT_OF_SCOPE_SYRUP")
    elif row.form == "other" or (drug and not drug["in_scope_v1"]):
        flags.append("OUT_OF_SCOPE_FORM")
    if drug is None:
        flags.append("UNVERIFIED_CATALOG_ENTRY")
    elif row.form not in {"unknown", drug["form"]}:
        flags.append("CONFLICT_DETECTED")

    flags = apply_secondary_triage(row, flags)
    return drug["id"] if drug else None, list(dict.fromkeys(flags))