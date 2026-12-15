"""Provider-neutral inference interface and output validation."""

from __future__ import annotations

from typing import Protocol, Sequence

from scripts.ai.classifier_pipeline.data import LABELS


class TextClassifier(Protocol):
    """Minimal prediction interface shared by local and hosted models."""

    backend_name: str

    def predict(self, texts: Sequence[str]) -> list[str]:
        """Return one supported class label for each OCR string."""


def validate_texts(texts: Sequence[str]) -> list[str]:
    if isinstance(texts, (str, bytes)) or not texts:
        raise ValueError("texts must be a non-empty sequence of OCR strings")
    values = list(texts)
    if any(not isinstance(text, str) or not text.strip() for text in values):
        raise ValueError("each OCR text must be a non-empty string")
    return values


def validate_predictions(predictions: Sequence[str], expected_count: int) -> list[str]:
    values = [str(label) for label in predictions]
    if len(values) != expected_count:
        raise ValueError(
            f"backend returned {len(values)} predictions for {expected_count} inputs"
        )
    invalid = [label for label in values if label not in LABELS]
    if invalid:
        raise ValueError(f"backend returned unsupported labels: {invalid}")
    return values
