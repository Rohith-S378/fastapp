"""Train, select, persist, and evaluate the local LinearSVC baseline."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.ai.classifier_pipeline.data import load_splits
from scripts.ai.classifier_pipeline.evaluation.reporting import evaluate_classifier
from scripts.ai.classifier_pipeline.models.local_svc import LocalLinearSVC
from scripts.ai.classifier_pipeline.training.experiment import run_local_search


ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DATA_DIR = ROOT / "assets" / "adaption_dataset"
DEFAULT_ARTIFACT_DIR = ROOT / "artifacts" / "baseline"


def _portable_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def train_local(
    train_path: Path = DEFAULT_DATA_DIR / "train.jsonl",
    eval_path: Path = DEFAULT_DATA_DIR / "eval.jsonl",
    artifact_dir: Path = DEFAULT_ARTIFACT_DIR,
) -> dict[str, Any]:
    """Select using train-only grouped CV, then evaluate on eval exactly once."""
    try:
        import joblib
        import sklearn
    except ImportError as error:
        raise RuntimeError(
            "Install scripts/ai/requirements-local-ml.txt before local training."
        ) from error

    splits = load_splits(train_path, eval_path)
    if len(splits.train) != 1200 or len(splits.eval) != 300:
        raise ValueError("Expected 1200 training records and 300 held-out evaluation records")

    outcomes = run_local_search(splits.train)
    # On an exact macro-F1 tie, prefer the combined representation for OCR robustness.
    selected = max(
        outcomes,
        key=lambda outcome: (
            outcome.best_score,
            outcome.representation == "combined",
        ),
    )
    classifier = LocalLinearSVC(selected.best_estimator)

    artifact_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifact_dir / "linear_svc_pipeline.joblib"
    joblib.dump(selected.best_estimator, model_path)

    cv_summary = {
        "selection_metric": "macro_f1",
        "folds": 5,
        "grouping": "connected components of template_family_id and exact ocr_text",
        "results": [
            {
                "representation": outcome.representation,
                "best_macro_f1": outcome.best_score,
                "best_params": outcome.best_params,
                "configurations_tested": len(outcome.cv_results),
            }
            for outcome in outcomes
        ],
        "selected_representation": selected.representation,
        "selected_params": selected.best_params,
    }
    evaluation = evaluate_classifier(
        classifier,
        splits.eval,
        artifact_dir,
        cv_results=cv_summary,
    )

    metadata = {
        "model_architecture": "TF-IDF word/character features + LinearSVC",
        "backend": classifier.backend_name,
        "class_labels": ["VALID_IN_SCOPE", "CONFLICT_DETECTED", "OUT_OF_SCOPE_ESCALATE"],
        "training_dataset": _portable_path(train_path),
        "evaluation_dataset": _portable_path(eval_path),
        "training_record_count": len(splits.train),
        "training_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "cross_validation": cv_summary,
        "final_evaluation": evaluation["metrics"],
        "scikit_learn_version": sklearn.__version__,
        "joblib_artifact": _portable_path(model_path),
        "decision_scores_are_probabilities": False,
    }
    (artifact_dir / "model_metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )
    return metadata
