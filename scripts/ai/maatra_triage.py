import argparse
import csv
import json
import os
import random
import time
from itertools import product
from pathlib import Path

from dotenv import load_dotenv

from .triage_secondary import CONFLICT, ESCALATE, LABELS, VALID, instruction, predict_label


ROOT = Path(__file__).resolve().parents[2]
CASES = {
    VALID: ("1-0-0 OD", "1-0-1 BD", "1-1-1 TDS", "0-0-1 HS", "0-0-1 OD"),
    CONFLICT: ("1-0-0 BD", "1-0-1 OD", "1-1-1 BD", "1-0-0 HS", "1-0-1 TDS", "1-0-1 AC PC"),
    ESCALATE: ("1-0-1 on alternate days", "half tablet HS", "1-0-0-1", "1 tablet SOS", "1-0-1 then taper", "[illegible frequency]"),
}
HELD_OUT_CASES = {
    VALID: ("0-1-0 OD", "1-1-0 BD", "0-1-1 BD", "2-0-0 OD"),
    CONFLICT: ("0-1-0 TDS", "1-1-0 OD", "0-1-1 TDS", "2-0-0 BD", "0-0-1 PC AC"),
    ESCALATE: ("1/2 tablet at night", "one every other day", "1 tab PRN", "[unreadable dose]"),
}


def generate(directory: Path):
    catalogue = json.loads((ROOT / "shared/catalog/indian_drugs_catalog.json").read_text(encoding="utf-8"))
    solid_names = [drug["brand_name"] for drug in catalogue if drug["in_scope_v1"]]
    liquid_names = [drug["brand_name"] for drug in catalogue if drug["form"] == "syrup"]
    rng = random.Random(184)
    rng.shuffle(solid_names)
    directory.mkdir(parents=True, exist_ok=True)

    for filename, names, liquids, cases, per_label in (
        ("train.csv", solid_names[:-6], liquid_names[:-1], CASES, 400),
        ("held-out.csv", solid_names[-6:], liquid_names[-1:], HELD_OUT_CASES, 100),
    ):
        examples = []
        for label in LABELS:
            candidates = [
                template.format(name=name, directions=directions, days=days)
                for name, directions, days, template in product(
                    names, cases[label], range(2, 10),
                    ("{name}  {directions}  /  {days} days", "{name}\n{directions}   x{days}d",
                     "{name} | {directions} | {days} d"),
                )
            ]
            if label == ESCALATE:
                liquids_rows = [f"{name}  {quantity} mL  {freq}  {days} days"
                                for name, quantity, freq, days in product(liquids, (2, 5, 10), ("OD", "BD"), range(2, 10))]
                liquid_count = per_label // 5
                examples.extend((text, label) for text in rng.sample(liquids_rows, liquid_count))
            else:
                liquid_count = 0
            examples.extend((text, label) for text in rng.sample(candidates, per_label - liquid_count))
        rng.shuffle(examples)
        with (directory / filename).open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(("text", "instruction", "response"))
            writer.writerows((text, instruction(text), label) for text, label in examples)
        print(f"Generated {len(examples)} synthetic rows in {directory / filename}")


def train(training_path: Path, checkpoint: Path):
    if not os.getenv("ADAPTION_API_KEY"):
        raise SystemExit("Set ADAPTION_API_KEY to submit the training run")
    if checkpoint.exists():
        raise SystemExit("Choose a new checkpoint path")
    with training_path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != 1200 or any(row.get("response") not in LABELS for row in rows):
        raise ValueError("Expected the 1200 labelled training rows")
    from adaption import Adaption

    with Adaption() as client:
        uploaded = client.datasets.upload_file(
            training_path, processing_mode="raw",
            column_mapping={"prompt": "instruction", "completion": "response"},
        )
        print(f"Training dataset: {uploaded.dataset_id}", flush=True)
        for _ in range(60):
            status = client.datasets.get_status(uploaded.dataset_id)
            if status.row_count:
                if status.row_count != 1200:
                    raise RuntimeError(f"Expected 1200 training rows, ingested {status.row_count}")
                break
            time.sleep(5)
        else:
            raise RuntimeError("Training dataset ingestion did not report a row count")

        run_id = client.autoscientist.create(dataset_id=uploaded.dataset_id, max_iterations=1).id
        print(f"AutoScientist run: {run_id}", flush=True)
        run = client.autoscientist.wait_for_completion(run_id)
        if run.status != "succeeded" or not run.download_available:
            raise RuntimeError(f"Checkpoint unavailable for run {run_id} with status {run.status}")
        with client.autoscientist.with_streaming_response.download(run_id) as response:
            response.stream_to_file(checkpoint)


def evaluate(held_out: Path) -> dict:
    with held_out.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != 300 or any(row["response"] not in LABELS for row in rows):
        raise ValueError("Expected the 300 labelled held-out rows")
    actual_conflicts = sum(row["response"] == CONFLICT for row in rows)
    if not actual_conflicts:
        raise ValueError("Held-out rows must include conflicts")
    correct = missed = unavailable = 0
    for row in rows:
        try:
            label = predict_label(row["text"])
        except (ValueError, KeyError, IndexError, TypeError):
            unavailable += 1
            label = None
        correct += label == row["response"]
        missed += row["response"] == CONFLICT and label != CONFLICT
    return {
        "held_out_rows": len(rows), "correct": correct, "unusable_predictions": unavailable,
        "actual_conflicts": actual_conflicts, "missed_conflicts": missed,
        "rule_of_three_upper_bound": 3 / actual_conflicts if missed == 0 else None,
    }


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Generate, train, or evaluate the MAATRA synthetic triage data")
    commands = parser.add_subparsers(dest="command", required=True)
    generate_command = commands.add_parser("generate")
    generate_command.add_argument("directory", type=Path)
    train_command = commands.add_parser("train")
    train_command.add_argument("training_csv", type=Path)
    train_command.add_argument("checkpoint", type=Path)
    eval_command = commands.add_parser("evaluate")
    eval_command.add_argument("held_out_csv", type=Path)
    args = parser.parse_args()
    if args.command == "generate":
        generate(args.directory)
    elif args.command == "train":
        train(args.training_csv, args.checkpoint)
    else:
        print(json.dumps(evaluate(args.held_out_csv), indent=2))


if __name__ == "__main__":
    main()
