"""Adapter for the configured Adaption hosted inference endpoint."""

from __future__ import annotations

from typing import Callable, Sequence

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
