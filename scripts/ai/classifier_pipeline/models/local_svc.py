"""Local sparse TF-IDF and LinearSVC model factory and adapter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from scripts.ai.classifier_pipeline.models.interface import (
    validate_predictions,
    validate_texts,
)


@dataclass(frozen=True)
class LinearSVCConfig:
    representation: str = "combined"
    c: float = 1.0
    class_weight: str | None = None
    min_df: int = 1
    max_features: int | None = 50000
    random_state: int = 42
    max_iter: int = 10000


def build_pipeline(config: LinearSVCConfig = LinearSVCConfig()) -> Any:
    """Build a sparse word, character, or combined TF-IDF LinearSVC pipeline."""
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.pipeline import FeatureUnion, Pipeline
        from sklearn.svm import LinearSVC
    except ImportError as error:
        raise RuntimeError(
            "Local classifier dependencies are missing. Install "
            "scripts/ai/requirements-local-ml.txt."
        ) from error

    word = TfidfVectorizer(
        analyzer="word",
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=config.min_df,
        max_features=config.max_features,
        lowercase=False,
        token_pattern=r"(?u)\b\w+\b",
    )
    char = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(2, 5),
        sublinear_tf=True,
        min_df=config.min_df,
        max_features=config.max_features,
        lowercase=False,
    )

    if config.representation == "word":
        features = word
    elif config.representation == "char":
        features = char
    elif config.representation == "combined":
        features = FeatureUnion([("word", word), ("char", char)])
    else:
        raise ValueError("representation must be 'word', 'char', or 'combined'")

    return Pipeline(
        [
            ("features", features),
            (
                "classifier",
                LinearSVC(
                    C=config.c,
                    class_weight=config.class_weight,
                    random_state=config.random_state,
                    max_iter=config.max_iter,
                ),
            ),
        ]
    )


class LocalLinearSVC:
    backend_name = "local_linear_svc"

    def __init__(self, pipeline: Any) -> None:
        self.pipeline = pipeline

    def predict(self, texts: Sequence[str]) -> list[str]:
        values = validate_texts(texts)
        return validate_predictions(self.pipeline.predict(values), len(values))

    def decision_scores(self, texts: Sequence[str]) -> list[dict[str, float]]:
        """Return raw LinearSVC decision scores; these are not probabilities."""
        values = validate_texts(texts)
        raw_scores = self.pipeline.decision_function(values)
        classes = list(self.pipeline.classes_)
        if len(classes) == 2 and getattr(raw_scores, "ndim", 1) == 1:
            raw_scores = [[-score, score] for score in raw_scores]
        return [
            {label: float(score) for label, score in zip(classes, row)}
            for row in raw_scores
        ]
