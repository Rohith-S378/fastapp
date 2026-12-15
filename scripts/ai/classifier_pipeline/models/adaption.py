"""Adapter for the configured Adaption hosted inference endpoint."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable, Sequence

from scripts.ai.classifier_pipeline.data import DatasetRecord
from scripts.ai.classifier_pipeline.models.interface import (
    validate_predictions,
    validate_texts,
)


class AdaptionHostedClassifier:
    """Use the existing hosted endpoint through ``triage_secondary``.

    This adapter evaluates the model configured by ADAPTION_TRIAGE_ENDPOINT and
    ADAPTION_TRIAGE_MODEL. It does not claim that the endpoint serves a local
    checkpoint downloaded by the Adaption training command.
    """

    backend_name = "adaption_hosted"

    def __init__(self, predict_one: Callable[[str], str] | None = None) -> None:
        if predict_one is None:
            from scripts.ai.triage_secondary import predict_label

            predict_one = predict_label
        self._predict_one = predict_one

    def predict(self, texts: Sequence[str]) -> list[str]:
        values = validate_texts(texts)
        predictions = [self._predict_one(text) for text in values]
        return validate_predictions(predictions, len(values))


def export_adaption_training_csv(
    records: Sequence[DatasetRecord], output_path: Path
) -> int:
    """Export only train-split OCR text and labels to Adaption's CSV format."""
    if not records:
        raise ValueError("Training records cannot be empty")
    if any(record.split != "train" for record in records):
        raise ValueError("Adaption training export accepts train records only")

    from scripts.ai.triage_secondary import instruction

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(("text", "instruction", "response"))
        for record in records:
            writer.writerow((record.ocr_text, instruction(record.ocr_text), record.label))
    return len(records)
