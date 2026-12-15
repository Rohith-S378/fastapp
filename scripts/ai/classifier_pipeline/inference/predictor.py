"""Load and run the persisted local classifier."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from scripts.ai.classifier_pipeline.models.local_svc import LocalLinearSVC


DEFAULT_MODEL = (
    Path(__file__).resolve().parents[4]
    / "artifacts"
    / "baseline"
    / "linear_svc_pipeline.joblib"
)


def load_local_model(model_path: Path = DEFAULT_MODEL) -> LocalLinearSVC:
    try:
        import joblib
    except ImportError as error:
        raise RuntimeError(
            "Install scripts/ai/requirements-local-ml.txt to load the local model."
        ) from error
    if not model_path.is_file():
        raise FileNotFoundError(f"Model artifact does not exist: {model_path}")
    return LocalLinearSVC(joblib.load(model_path))


def predict(texts: Sequence[str], model_path: Path = DEFAULT_MODEL) -> list[str]:
    """Return labels for one or more raw OCR strings."""
    return load_local_model(model_path).predict(texts)


def decision_scores(
    texts: Sequence[str], model_path: Path = DEFAULT_MODEL
) -> list[dict[str, float]]:
    """Return uncalibrated decision scores, never probability estimates."""
    return load_local_model(model_path).decision_scores(texts)
