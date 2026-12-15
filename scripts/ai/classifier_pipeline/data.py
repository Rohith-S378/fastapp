"""Shared JSONL loading, validation, and split auditing.

Both the local model and Adaption adapter should consume these records. Only
``ocr_text`` is model input; annotations and metadata remain audit information.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


LABELS = frozenset(
    {"VALID_IN_SCOPE", "CONFLICT_DETECTED", "OUT_OF_SCOPE_ESCALATE"}
)
REQUIRED_FIELDS = frozenset(
    {
        "example_id",
        "template_family_id",
        "split",
        "label",
        "ocr_text",
        "issue_tags",
        "source_type",
        "noise_types",
    }
)


class DatasetValidationError(ValueError):
    """Raised when one or more JSONL records violate the dataset contract."""

    def __init__(self, issues: list[str]) -> None:
        self.issues = issues
        message = "Dataset validation failed:\n- " + "\n- ".join(issues)
        super().__init__(message)


@dataclass(frozen=True)
class DatasetRecord:
    example_id: str
    template_family_id: str
    split: str
    label: str
    ocr_text: str
    issue_tags: tuple[str, ...]
    source_type: str
    noise_types: tuple[str, ...]

    @classmethod
    def from_mapping(cls, raw: dict[str, Any], location: str) -> "DatasetRecord":
        missing = REQUIRED_FIELDS - raw.keys()
        if missing:
            raise ValueError(f"{location}: missing fields {sorted(missing)}")

        for field in (
            "example_id",
            "template_family_id",
            "split",
            "label",
            "ocr_text",
            "source_type",
        ):
            if not isinstance(raw[field], str):
                raise ValueError(f"{location}: '{field}' must be a string")
            if not raw[field].strip():
                raise ValueError(f"{location}: '{field}' must not be empty")

        if raw["label"] not in LABELS:
            raise ValueError(f"{location}: unsupported label {raw['label']!r}")
        if raw["split"] not in {"train", "eval"}:
            raise ValueError(f"{location}: split must be 'train' or 'eval'")
        if not isinstance(raw["issue_tags"], list) or not all(
            isinstance(tag, str) for tag in raw["issue_tags"]
        ):
            raise ValueError(f"{location}: 'issue_tags' must be a list of strings")
        if not isinstance(raw["noise_types"], list) or not all(
            isinstance(tag, str) for tag in raw["noise_types"]
        ):
            raise ValueError(f"{location}: 'noise_types' must be a list of strings")

        return cls(
            example_id=raw["example_id"],
            template_family_id=raw["template_family_id"],
            split=raw["split"],
            label=raw["label"],
            ocr_text=raw["ocr_text"],
            issue_tags=tuple(raw["issue_tags"]),
            source_type=raw["source_type"],
            noise_types=tuple(raw["noise_types"]),
        )


@dataclass(frozen=True)
class DatasetSplits:
    train: tuple[DatasetRecord, ...]
    eval: tuple[DatasetRecord, ...]


def load_jsonl(path: Path, expected_split: str | None = None) -> tuple[DatasetRecord, ...]:
    """Load and validate JSONL records without changing OCR text."""
    records: list[DatasetRecord] = []
    issues: list[str] = []
    seen_ids: set[str] = set()

    with path.open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                issues.append(f"{path}:{line_number}: blank JSONL line")
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as error:
                issues.append(f"{path}:{line_number}: malformed JSON ({error.msg})")
                continue
            if not isinstance(raw, dict):
                issues.append(f"{path}:{line_number}: record must be a JSON object")
                continue

            try:
                record = DatasetRecord.from_mapping(raw, f"{path}:{line_number}")
            except ValueError as error:
                issues.append(str(error))
                continue

            if expected_split and record.split != expected_split:
                issues.append(
                    f"{path}:{line_number}: expected split {expected_split!r}, "
                    f"found {record.split!r}"
                )
            if record.example_id in seen_ids:
                issues.append(f"{path}:{line_number}: duplicate example_id {record.example_id!r}")
            seen_ids.add(record.example_id)
            records.append(record)

    if issues:
        raise DatasetValidationError(issues)
    return tuple(records)


def load_splits(train_path: Path, eval_path: Path) -> DatasetSplits:
    """Load the designated training and evaluation files independently."""
    train = load_jsonl(train_path, expected_split="train")
    evaluation = load_jsonl(eval_path, expected_split="eval")
    issues: list[str] = []

    train_ids = {record.example_id for record in train}
    eval_ids = {record.example_id for record in evaluation}
    id_overlap = train_ids & eval_ids
    if id_overlap:
        issues.append(f"train/eval example_id overlap: {len(id_overlap)}")

    train_families = {record.template_family_id for record in train}
    eval_families = {record.template_family_id for record in evaluation}
    family_overlap = train_families & eval_families
    if family_overlap:
        issues.append(f"train/eval template_family_id overlap: {len(family_overlap)}")

    text_overlap = {record.ocr_text for record in train} & {
        record.ocr_text for record in evaluation
    }
    if text_overlap:
        issues.append(f"train/eval exact OCR text overlap: {len(text_overlap)}")

    if issues:
        raise DatasetValidationError(issues)
    return DatasetSplits(train=train, eval=evaluation)


def audit_dataset(records: tuple[DatasetRecord, ...]) -> dict[str, Any]:
    """Return distributions and duplicate statistics without dropping rows."""
    text_counts = Counter(record.ocr_text for record in records)
    family_counts = Counter(record.template_family_id for record in records)
    labels_by_split: dict[str, Counter[str]] = {"train": Counter(), "eval": Counter()}
    for record in records:
        labels_by_split[record.split][record.label] += 1

    return {
        "rows": len(records),
        "labels": dict(Counter(record.label for record in records)),
        "splits": {
            split: dict(counter) for split, counter in labels_by_split.items()
        },
        "duplicate_example_ids": len(records)
        - len({record.example_id for record in records}),
        "duplicate_ocr_text_values": sum(count > 1 for count in text_counts.values()),
        "duplicate_ocr_extra_rows": sum(count - 1 for count in text_counts.values() if count > 1),
        "template_family_count": len(family_counts),
        "template_family_size_distribution": dict(Counter(family_counts.values())),
        "issue_tags": dict(Counter(tag for record in records for tag in record.issue_tags)),
        "noise_types": dict(Counter(tag for record in records for tag in record.noise_types)),
    }


def record_to_dict(record: DatasetRecord) -> dict[str, Any]:
    """Serialize a record for adapters while preserving its metadata."""
    payload = asdict(record)
    payload["issue_tags"] = list(record.issue_tags)
    payload["noise_types"] = list(record.noise_types)
    return payload
