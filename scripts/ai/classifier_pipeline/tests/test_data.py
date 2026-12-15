import json
import tempfile
import unittest
from pathlib import Path

from scripts.ai.classifier_pipeline.data import (
    DatasetValidationError,
    audit_dataset,
    load_jsonl,
    load_splits,
)


def row(example_id="example-1", family="family-1", split="train", text="1-0-0 OD", label="VALID_IN_SCOPE"):
    return {
        "example_id": example_id,
        "template_family_id": family,
        "split": split,
        "label": label,
        "ocr_text": text,
        "issue_tags": [],
        "source_type": "synthetic",
        "noise_types": [],
    }


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(item) + "\n" for item in rows),
        encoding="utf-8",
    )


class DatasetLoaderTests(unittest.TestCase):
    def test_loads_valid_record_and_preserves_ocr_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "train.jsonl"
            text = " Tab X 1-O-1 B.D. / 0.5 "
            write_jsonl(path, [row(text=text)])

            records = load_jsonl(path, expected_split="train")

            self.assertEqual(records[0].ocr_text, text)

    def test_rejects_empty_ocr_text_and_invalid_label(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.jsonl"
            write_jsonl(path, [row(text=" "), row(example_id="example-2", label="UNKNOWN")])

            with self.assertRaises(DatasetValidationError) as context:
                load_jsonl(path)

            self.assertIn("ocr_text", str(context.exception))
            self.assertIn("unsupported label", str(context.exception))

    def test_rejects_malformed_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.jsonl"
            path.write_text("{not-json}\n", encoding="utf-8")

            with self.assertRaises(DatasetValidationError) as context:
                load_jsonl(path)

            self.assertIn("malformed JSON", str(context.exception))

    def test_split_loader_rejects_family_leakage(self):
        with tempfile.TemporaryDirectory() as directory:
            train_path = Path(directory) / "train.jsonl"
            eval_path = Path(directory) / "eval.jsonl"
            write_jsonl(train_path, [row()])
            write_jsonl(eval_path, [row(example_id="example-2", split="eval")])

            with self.assertRaises(DatasetValidationError) as context:
                load_splits(train_path, eval_path)

            self.assertIn("template_family_id overlap", str(context.exception))

    def test_audit_reports_duplicate_text_without_dropping_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "train.jsonl"
            write_jsonl(path, [row(), row(example_id="example-2")])
            records = load_jsonl(path)

            audit = audit_dataset(records)

            self.assertEqual(audit["rows"], 2)
            self.assertEqual(audit["duplicate_ocr_text_values"], 1)
            self.assertEqual(audit["duplicate_ocr_extra_rows"], 1)


if __name__ == "__main__":
    unittest.main()
