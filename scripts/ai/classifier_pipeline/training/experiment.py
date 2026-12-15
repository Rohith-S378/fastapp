"""Grouped, training-only model selection for local TF-IDF classifiers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from scripts.ai.classifier_pipeline.data import DatasetRecord
from scripts.ai.classifier_pipeline.models.local_svc import (
    LinearSVCConfig,
    build_pipeline,
)


@dataclass
class SearchOutcome:
    representation: str
    best_score: float
    best_params: dict[str, Any]
    best_estimator: Any
    cv_results: list[dict[str, Any]]


def leakage_safe_groups(records: Sequence[DatasetRecord]) -> list[str]:
    """Group connected records sharing either a family or exact OCR text.

    Template families are the intended CV groups. Exact duplicate OCR texts
    from separate families are joined as well to prevent identical strings
    crossing CV folds.
    """
    parent = list(range(len(records)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    first_by_family: dict[str, int] = {}
    first_by_text: dict[str, int] = {}
    for index, record in enumerate(records):
        previous_family = first_by_family.setdefault(record.template_family_id, index)
        previous_text = first_by_text.setdefault(record.ocr_text, index)
        union(index, previous_family)
        union(index, previous_text)

    return [f"group_{find(index)}" for index in range(len(records))]


def _parameter_grid(representation: str) -> dict[str, list[Any]]:
    common: dict[str, list[Any]] = {
        "classifier__C": [0.1, 1.0, 10.0],
        "classifier__class_weight": [None, "balanced"],
    }
    if representation == "combined":
        for vectorizer in ("word", "char"):
            common[f"features__{vectorizer}__min_df"] = [1, 2]
            common[f"features__{vectorizer}__max_features"] = [10000, 50000]
    else:
        common["features__min_df"] = [1, 2]
        common["features__max_features"] = [10000, 50000]
    return common


def run_local_search(
    train_records: Sequence[DatasetRecord],
    *,
    n_splits: int = 5,
    n_jobs: int = 1,
    random_state: int = 42,
) -> list[SearchOutcome]:
    """Compare word, character, and combined models using training data only."""
    if not train_records:
        raise ValueError("Training records cannot be empty")
    if any(record.split != "train" for record in train_records):
        raise ValueError("Model selection accepts train records only")

    try:
        from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
    except ImportError as error:
        raise RuntimeError(
            "Install scripts/ai/requirements-local-ml.txt to run model selection."
        ) from error

    texts = [record.ocr_text for record in train_records]
    labels = [record.label for record in train_records]
    groups = leakage_safe_groups(train_records)
    splitter = StratifiedGroupKFold(
        n_splits=n_splits,
        shuffle=True,
        random_state=random_state,
    )

    outcomes: list[SearchOutcome] = []
    for representation in ("word", "char", "combined"):
        pipeline = build_pipeline(LinearSVCConfig(representation=representation))
        search = GridSearchCV(
            estimator=pipeline,
            param_grid=_parameter_grid(representation),
            scoring="f1_macro",
            cv=splitter,
            n_jobs=n_jobs,
            refit=True,
            return_train_score=False,
            error_score="raise",
        )
        search.fit(texts, labels, groups=groups)
        results = [
            {
                "params": params,
                "mean_test_macro_f1": float(mean_score),
                "std_test_macro_f1": float(std_score),
            }
            for params, mean_score, std_score in zip(
                search.cv_results_["params"],
                search.cv_results_["mean_test_score"],
                search.cv_results_["std_test_score"],
            )
        ]
        outcomes.append(
            SearchOutcome(
                representation=representation,
                best_score=float(search.best_score_),
                best_params=dict(search.best_params_),
                best_estimator=search.best_estimator_,
                cv_results=results,
            )
        )

    return outcomes
