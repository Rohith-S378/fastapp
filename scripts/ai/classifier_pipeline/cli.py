"""Command-line tools for local and hosted Adaption classifier workflows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from scripts.ai.classifier_pipeline.data import load_splits
from scripts.ai.classifier_pipeline.evaluation.reporting import evaluate_classifier
from scripts.ai.classifier_pipeline.inference.predictor import load_local_model
from scripts.ai.classifier_pipeline.models.adaption import AdaptionHostedClassifier
from scripts.ai.classifier_pipeline.models.adaption import export_adaption_training_csv
from scripts.ai.classifier_pipeline.training.train_local import (
    DEFAULT_ARTIFACT_DIR,
    DEFAULT_DATA_DIR,
    train_local,
)


ROOT = Path(__file__).resolve().parents[3]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    training = commands.add_parser("train-local", help="Select, train, and evaluate LinearSVC")
    training.add_argument("--train", type=Path, default=DEFAULT_DATA_DIR / "train.jsonl")
    training.add_argument("--eval", type=Path, default=DEFAULT_DATA_DIR / "eval.jsonl")
    training.add_argument("--output-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)

    adaption_training = commands.add_parser(
        "train-adaption", help="Export train.jsonl and launch existing Adaption training"
    )
    adaption_training.add_argument("--train", type=Path, default=DEFAULT_DATA_DIR / "train.jsonl")
    adaption_training.add_argument("--eval", type=Path, default=DEFAULT_DATA_DIR / "eval.jsonl")
    adaption_training.add_argument(
        "--training-csv",
        type=Path,
        default=ROOT / "artifacts" / "adaption" / "training.csv",
    )
    adaption_training.add_argument(
        "--checkpoint",
        type=Path,
        default=ROOT / "artifacts" / "adaption" / "checkpoint.bin",
    )

    evaluation = commands.add_parser("evaluate", help="Evaluate a configured backend")
    evaluation.add_argument("--backend", choices=("local", "adaption"), required=True)
    evaluation.add_argument("--train", type=Path, default=DEFAULT_DATA_DIR / "train.jsonl")
    evaluation.add_argument("--eval", type=Path, default=DEFAULT_DATA_DIR / "eval.jsonl")
    evaluation.add_argument("--model", type=Path)
    evaluation.add_argument("--output-dir", type=Path)

    predict = commands.add_parser("predict-local", help="Predict labels for OCR text")
    predict.add_argument("texts", nargs="+", help="One or more raw OCR strings")
    predict.add_argument("--model", type=Path)
    predict.add_argument("--scores", action="store_true", help="Include raw decision scores")

    args = parser.parse_args()
    load_dotenv(ROOT / ".env")

    if args.command == "train-local":
        result = train_local(args.train, args.eval, args.output_dir)
        print(json.dumps(result, indent=2))
        return

    if args.command == "train-adaption":
        train_records = load_splits(
            args.train,
            args.eval,
        ).train
        row_count = export_adaption_training_csv(train_records, args.training_csv)
        from scripts.ai.maatra_triage import train as train_adaption

        train_adaption(args.training_csv, args.checkpoint)
        print(
            json.dumps(
                {
                    "training_rows_exported": row_count,
                    "training_csv": str(args.training_csv.resolve()),
                    "checkpoint": str(args.checkpoint.resolve()),
                    "inference_note": (
                        "Evaluation uses the configured hosted endpoint; ensure it serves "
                        "this trained checkpoint before comparing models."
                    ),
                },
                indent=2,
            )
        )
        return

    if args.command == "predict-local":
        classifier = load_local_model(args.model) if args.model else load_local_model()
        response = {"predictions": classifier.predict(args.texts)}
        if args.scores:
            response["decision_scores"] = classifier.decision_scores(args.texts)
            response["decision_score_note"] = "Uncalibrated LinearSVC scores; not probabilities."
        print(json.dumps(response, indent=2))
        return

    splits = load_splits(args.train, args.eval)
    if args.backend == "local":
        classifier = load_local_model(args.model) if args.model else load_local_model()
        output_dir = args.output_dir or DEFAULT_ARTIFACT_DIR / "local-evaluation"
    else:
        classifier = AdaptionHostedClassifier()
        output_dir = args.output_dir or ROOT / "artifacts" / "adaption-hosted-evaluation"
    result = evaluate_classifier(classifier, splits.eval, output_dir)
    print(json.dumps(result["metrics"], indent=2))


if __name__ == "__main__":
    main()
