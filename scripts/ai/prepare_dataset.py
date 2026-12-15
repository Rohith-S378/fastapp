"""Generate and stratify synthetic Adaption classifier examples.

The source CSV is a medicine catalog, not a prescription dataset. This script
uses catalog names only and creates synthetic OCR-like text from fixed examples
and rules. The generated rows are not real prescriptions or clinical advice.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "assets" / "medicine_dataset.csv"
DEFAULT_OUTPUT = ROOT / "assets" / "adaption_dataset"

TARGETS = {
    "VALID_IN_SCOPE": {"train": 480, "eval": 120},
    "CONFLICT_DETECTED": {"train": 360, "eval": 90},
    "OUT_OF_SCOPE_ESCALATE": {"train": 360, "eval": 90},
}

VALID_CASES = [
    ("1-0-1", "BD", "after food"),
    ("1-1-1", "TDS", "after food"),
    ("1-0-0", "OD", "before food"),
    ("0-0-1", "HS", "anytime"),
]

CONFLICT_CASES = [
    ("1-0-0 BD", "dose 1-0-0; frequency BD", "DOSE_FREQUENCY_CONFLICT"),
    ("1-0-1 OD", "pattern 1-0-1; once daily", "DOSE_FREQUENCY_CONFLICT"),
    ("1-1-1 HS", "1-1-1 at bedtime", "DOSE_FREQUENCY_CONFLICT"),
    ("AC after meals", "before food and after meals", "FOOD_RULE_CONFLICT"),
    ("?-0-1 OD", "dose unreadable (?)-0-1; OD", "MISSING_OR_GARBLED_DOSE"),
    (
        "1-0-1 BD; duration 5 days; quantity 5",
        "1-0-1 twice daily for 5 days; supplied quantity 5",
        "QUANTITY_SHORTFALL",
    ),
    ("1-0-0 OD BD", "once daily; also written BD", "DUPLICATE_FREQUENCY"),
]

OUT_OF_SCOPE_CASES = [
    ("5 ml TDS", "dose 5 ml three times daily", "LIQUID_FORM"),
    ("1 tsp TDS", "one teaspoon, TDS", "LIQUID_FORM"),
    ("1-0-0 SOS", "OD when needed (SOS)", "SOS_PRN"),
    ("1/2 tab OD", "half tablet once a day", "HALF_TABLET"),
    ("0.5-0-0.5", "half unit morning and night", "HALF_TABLET"),
    ("1-0-0-1 QID", "four doses per day (QID)", "FOUR_SLOT_OR_QID"),
    ("40 mg x 3d then 20 mg x 3d", "40 mg for 3 days, then reduce to 20 mg", "TAPERING"),
    ("1-0-0 alternate days", "take every other day", "ALTERNATE_DAY"),
    ("2 drops each eye BD", "instill 2 drops into each eye twice daily", "EYE_EAR_DROPS"),
    ("1 drop in ear TDS", "otic drops, one drop three times a day", "EYE_EAR_DROPS"),
    ("1 ml injection OD", "inject 1 ml once daily", "INJECTION"),
]

OCR_VARIANTS = [
    ("clean", ""),
    ("punctuation", "punctuation"),
    ("ocr_zero_o", "zero_o"),
    ("spacing", "spacing"),
]


def read_medicine_catalog(source: Path) -> tuple[list[str], list[str]]:
    """Return distinct oral solid and unsupported-form medicine names."""
    oral_solid: set[str] = set()
    liquids: set[str] = set()

    with source.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if not reader.fieldnames or "name" not in reader.fieldnames:
            raise ValueError("Source CSV must contain a 'name' column")

        for row in reader:
            name = (row.get("name") or "").strip()
            pack = (row.get("pack_size_label") or "").casefold()
            if not name:
                continue

            combined = f"{name} {pack}".casefold()
            if re.search(r"\b(tablet|capsule|caplet)\b", combined):
                oral_solid.add(name)
            elif re.search(r"\b(syrup|suspension|susp|gel)\b", combined):
                liquids.add(name)

    return sorted(oral_solid), sorted(liquids)


def family_counts(total: int) -> list[int]:
    """Group examples in families of four, with a smaller final family as needed."""
    groups = []
    while total:
        group_size = min(4, total)
        groups.append(group_size)
        total -= group_size
    return groups


def apply_noise(text: str, variant: int) -> tuple[str, list[str]]:
    _, noise_type = OCR_VARIANTS[variant % len(OCR_VARIANTS)]
    if noise_type == "punctuation":
        text = text.replace(" BD ", " B.D. ").replace(" OD ", " O.D. ")
        text = text.replace(" after food", " aft food").replace(" before food", " b4 food")
        return text, ["PUNCTUATION_VARIATION", "ABBREVIATION_VARIATION"]
    if noise_type == "zero_o":
        text = text.replace("1-0-1", "1-O-1").replace("Dolo 650", "Dolo 65O")
        text = text.replace(" BD", " B.D.")
        return text, ["OCR_CHARACTER_SUBSTITUTION"]
    if noise_type == "spacing":
        text = re.sub(r"\s+", "  ", text)
        return text, ["SPACING_VARIATION"]
    return text, []


def render_example(
    label: str,
    split: str,
    medicine: str,
    case_index: int,
    variant: int,
) -> tuple[str, list[str], list[str]]:
    if label == "VALID_IN_SCOPE":
        pattern, frequency, food = VALID_CASES[case_index % len(VALID_CASES)]
        if split == "train":
            text = f"Tab {medicine} {pattern} {frequency} {food} x 5d"
        else:
            text = f"Medicine {medicine}; dose {pattern}; frequency {frequency}; food {food}; duration 5 days"
        if variant == 1:
            text = text.replace(" x 5d", " for 5 days")
        elif variant == 2:
            text = text.replace("1-0-1", "1-O-1")
        elif variant == 3:
            text = text.replace("after food", "aft food")
        text, noise_types = apply_noise(text, variant)
        return text, ["SUPPORTED_FIXED_SCHEDULE"], noise_types

    if label == "CONFLICT_DETECTED":
        train_text, eval_text, issue_tag = CONFLICT_CASES[case_index % len(CONFLICT_CASES)]
        conflict = train_text if split == "train" else eval_text
        text = f"Tab {medicine} {conflict}" if split == "train" else f"Medicine {medicine}: {conflict}"
        text, noise_types = apply_noise(text, variant)
        return text, [issue_tag], noise_types

    train_text, eval_text, issue_tag = OUT_OF_SCOPE_CASES[case_index % len(OUT_OF_SCOPE_CASES)]
    instruction = train_text if split == "train" else eval_text
    text = f"{medicine} {instruction}"
    text, noise_types = apply_noise(text, variant)
    return text, [issue_tag], noise_types


def build_dataset(
    oral_solid: list[str], liquids: list[str], seed: int
) -> list[dict[str, Any]]:
    if not oral_solid:
        raise ValueError("No tablet or capsule products found in the source catalog")
    if not liquids:
        raise ValueError("No syrup, suspension, or gel products found in the source catalog")

    rng = random.Random(seed)
    rng.shuffle(oral_solid)
    rng.shuffle(liquids)
    oral_cursor = 0
    liquid_cursor = 0
    result: list[dict[str, Any]] = []

    for label, splits in TARGETS.items():
        for split, target in splits.items():
            groups = family_counts(target)
            for group_index, group_size in enumerate(groups):
                family_id = f"{label.lower()}_{split}_{group_index + 1:03d}"
                case_index = group_index
                if label == "OUT_OF_SCOPE_ESCALATE" and OUT_OF_SCOPE_CASES[case_index % len(OUT_OF_SCOPE_CASES)][2] == "LIQUID_FORM":
                    if liquid_cursor >= len(liquids):
                        raise ValueError("Not enough distinct syrup/suspension/gel products")
                    medicine = liquids[liquid_cursor]
                    liquid_cursor += 1
                else:
                    if oral_cursor >= len(oral_solid):
                        raise ValueError("Not enough distinct tablet/capsule catalog products")
                    medicine = oral_solid[oral_cursor]
                    oral_cursor += 1

                for variant in range(group_size):
                    ocr_text, issue_tags, noise_types = render_example(
                        label,
                        split,
                        medicine,
                        case_index,
                        variant,
                    )
                    result.append(
                        {
                            "example_id": f"maat_{label.lower()}_{split}_{len(result) + 1:04d}",
                            "template_family_id": family_id,
                            "split": split,
                            "label": label,
                            "ocr_text": ocr_text,
                            "issue_tags": issue_tags,
                            "source_type": "synthetic_from_medicine_catalog",
                            "noise_types": noise_types,
                        }
                    )

    rng.shuffle(result)
    return result


def validate_dataset(rows: list[dict[str, Any]]) -> None:
    if len(rows) != 1500:
        raise ValueError(f"Expected exactly 1500 rows; generated {len(rows)}")

    counts = Counter((row["label"], row["split"]) for row in rows)
    for label, split_targets in TARGETS.items():
        for split, target in split_targets.items():
            if counts[(label, split)] != target:
                raise ValueError(
                    f"Expected {target} {label} rows in {split}; "
                    f"found {counts[(label, split)]}"
                )

    families_by_split: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        families_by_split[row["split"]].add(row["template_family_id"])
    overlap = families_by_split["train"] & families_by_split["eval"]
    if overlap:
        raise ValueError(f"Template family leakage detected: {sorted(overlap)[:3]}")

    if len({row["example_id"] for row in rows}) != len(rows):
        raise ValueError("Generated duplicate example_id values")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=20261215)
    args = parser.parse_args()

    oral_solid, liquids = read_medicine_catalog(args.source)
    rows = build_dataset(oral_solid, liquids, args.seed)
    validate_dataset(rows)

    train_rows = [row for row in rows if row["split"] == "train"]
    eval_rows = [row for row in rows if row["split"] == "eval"]
    write_jsonl(args.output_dir / "train.jsonl", train_rows)
    write_jsonl(args.output_dir / "eval.jsonl", eval_rows)
    write_jsonl(args.output_dir / "all.jsonl", rows)

    print(f"Source catalog oral solid products: {len(oral_solid)}")
    print(f"Source catalog syrup/suspension/gel products: {len(liquids)}")
    print(f"Wrote {len(train_rows)} train and {len(eval_rows)} eval examples to {args.output_dir}")
    for label in TARGETS:
        print(
            f"{label}: train={sum(r['label'] == label for r in train_rows)}, "
            f"eval={sum(r['label'] == label for r in eval_rows)}"
        )


if __name__ == "__main__":
    main()
