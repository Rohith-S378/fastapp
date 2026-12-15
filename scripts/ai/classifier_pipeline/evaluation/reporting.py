"""Model-agnostic metrics and artifact generation."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from scripts.ai.classifier_pipeline.data import DatasetRecord, LABELS
from scripts.ai.classifier_pipeline.models.interface import TextClassifier


CLASS_ORDER = ["VALID_IN_SCOPE", "CONFLICT_DETECTED", "OUT_OF_SCOPE_ESCALATE"]


def evaluate_classifier(
    classifier: TextClassifier,
    records: Sequence[DatasetRecord],
    output_dir: Path,
    *,
    cv_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate a classifier and write consistent reports and diagnostics."""
    if not records:
        raise ValueError("Evaluation records cannot be empty")
    if any(record.split != "eval" for record in records):
        raise ValueError("Final evaluation accepts eval records only")

    try:
        from sklearn.metrics import (
            accuracy_score,
            classification_report,
            confusion_matrix,
            f1_score,
            precision_score,
            recall_score,
        )
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError as error:
        raise RuntimeError(
            "Install scripts/ai/requirements-local-ml.txt to generate evaluation reports."
        ) from error

    texts = [record.ocr_text for record in records]
    y_true = [record.label for record in records]
    y_pred = classifier.predict(texts)
    if any(label not in LABELS for label in y_pred):
        raise ValueError("Classifier returned a label outside the supported label set")

    output_dir.mkdir(parents=True, exist_ok=True)
    report = classification_report(
        y_true,
        y_pred,
        labels=CLASS_ORDER,
        output_dict=True,
        zero_division=0,
    )
    matrix = confusion_matrix(y_true, y_pred, labels=CLASS_ORDER)
    metrics = {
        "backend": classifier.backend_name,
        "evaluation_rows": len(records),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_precision": float(precision_score(y_true, y_pred, labels=CLASS_ORDER, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(y_true, y_pred, labels=CLASS_ORDER, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(y_true, y_pred, labels=CLASS_ORDER, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, labels=CLASS_ORDER, average="weighted", zero_division=0)),
        "class_labels": CLASS_ORDER,
        "evaluation_timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }

    (output_dir / "metrics.json").write_text(
        json.dumps({**metrics, "cross_validation": cv_results}, indent=2),
        encoding="utf-8",
    )
    (output_dir / "classification_report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    figure, axis = plt.subplots(figsize=(7, 6))
    image = axis.imshow(matrix, interpolation="nearest", cmap="Blues")
    axis.figure.colorbar(image, ax=axis)
    axis.set(
        xticks=np.arange(len(CLASS_ORDER)),
        yticks=np.arange(len(CLASS_ORDER)),
        xticklabels=CLASS_ORDER,
        yticklabels=CLASS_ORDER,
        xlabel="Predicted label",
        ylabel="Actual label",
        title="Confusion Matrix",
    )
    plt.setp(axis.get_xticklabels(), rotation=25, ha="right", rotation_mode="anchor")
    threshold = matrix.max() / 2 if matrix.size else 0
    for row_index in range(matrix.shape[0]):
        for column_index in range(matrix.shape[1]):
            axis.text(
                column_index,
                row_index,
                format(matrix[row_index, column_index], "d"),
                ha="center",
                va="center",
                color="white" if matrix[row_index, column_index] > threshold else "black",
            )
    figure.tight_layout()
    figure.savefig(output_dir / "confusion_matrix.png", dpi=160)
    plt.close(figure)

    with (output_dir / "misclassified_examples.csv").open(
        "w", encoding="utf-8", newline=""
    ) as output:
        writer = csv.DictWriter(
            output,
            fieldnames=["example_id", "template_family_id", "actual", "predicted", "issue_tags", "ocr_text"],
        )
        writer.writeheader()
        for record, predicted in zip(records, y_pred):
            if record.label != predicted:
                writer.writerow(
                    {
                        "example_id": record.example_id,
                        "template_family_id": record.template_family_id,
                        "actual": record.label,
                        "predicted": predicted,
                        "issue_tags": ";".join(record.issue_tags),
                        "ocr_text": record.ocr_text,
                    }
                )

    return {"metrics": metrics, "classification_report": report, "confusion_matrix": matrix.tolist()}
