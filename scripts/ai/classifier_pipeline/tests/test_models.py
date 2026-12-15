import unittest
import tempfile
import csv
from pathlib import Path

import joblib

from scripts.ai.classifier_pipeline.models.adaption import (
    AdaptionHostedClassifier,
    export_adaption_training_csv,
)
from scripts.ai.classifier_pipeline.models.interface import validate_texts
from scripts.ai.classifier_pipeline.models.local_svc import LocalLinearSVC
from scripts.ai.classifier_pipeline.models.local_svc import LinearSVCConfig, build_pipeline
from scripts.ai.classifier_pipeline.inference.predictor import load_local_model
from scripts.ai.classifier_pipeline.data import DatasetRecord
from scripts.ai.classifier_pipeline.training.experiment import leakage_safe_groups


class FakeLocalPipeline:
    classes_ = ["CONFLICT_DETECTED", "VALID_IN_SCOPE"]

    def predict(self, texts):
        return ["VALID_IN_SCOPE"] * len(texts)

    def decision_function(self, texts):
        return [2.5] * len(texts)


class ModelAdapterTests(unittest.TestCase):
    def test_hosted_adaption_adapter_uses_shared_prediction_contract(self):
        classifier = AdaptionHostedClassifier(lambda _text: "CONFLICT_DETECTED")

        predictions = classifier.predict(["line one", "line two"])

        self.assertEqual(predictions, ["CONFLICT_DETECTED", "CONFLICT_DETECTED"])
        self.assertEqual(classifier.backend_name, "adaption_hosted")

    def test_hosted_adapter_rejects_unsupported_label(self):
        classifier = AdaptionHostedClassifier(lambda _text: "APPROVED")

        with self.assertRaises(ValueError):
            classifier.predict(["synthetic OCR line"])

    def test_local_adapter_returns_labels_and_raw_decision_scores(self):
        classifier = LocalLinearSVC(FakeLocalPipeline())

        self.assertEqual(classifier.predict(["synthetic OCR line"]), ["VALID_IN_SCOPE"])
        self.assertEqual(
            classifier.decision_scores(["synthetic OCR line"]),
            [{"CONFLICT_DETECTED": -2.5, "VALID_IN_SCOPE": 2.5}],
        )

    def test_rejects_empty_or_non_string_inputs(self):
        for value in ([], [" "], [None]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_texts(value)

    def test_combined_sparse_pipeline_fits_and_predicts_supported_labels(self):
        texts = [
            "Tab Example Tablet 1-0-1 BD after food",
            "Tab Sample Tablet 1-1-1 TDS after food",
            "Tab Other Capsule 1-0-0 OD before food",
            "Tab Conflict Tablet 1-0-0 BD",
            "Tab Conflict Capsule 1-0-1 OD",
            "Tab Conflict Other 1-1-1 HS",
            "Syrup Example 5 ml TDS",
            "Medicine 1/2 tablet OD",
            "Injection 1 ml OD",
        ]
        labels = [
            "VALID_IN_SCOPE",
            "VALID_IN_SCOPE",
            "VALID_IN_SCOPE",
            "CONFLICT_DETECTED",
            "CONFLICT_DETECTED",
            "CONFLICT_DETECTED",
            "OUT_OF_SCOPE_ESCALATE",
            "OUT_OF_SCOPE_ESCALATE",
            "OUT_OF_SCOPE_ESCALATE",
        ]
        pipeline = build_pipeline(LinearSVCConfig(max_features=2000))
        pipeline.fit(texts, labels)

        features = pipeline.named_steps["features"].transform(texts)
        self.assertTrue(hasattr(features, "tocsr"))
        predictions = LocalLinearSVC(pipeline).predict(texts)
        self.assertEqual(len(predictions), len(texts))
        self.assertTrue(all(type(label) is str for label in predictions))
        self.assertTrue(set(predictions) <= {
            "VALID_IN_SCOPE", "CONFLICT_DETECTED", "OUT_OF_SCOPE_ESCALATE"
        })

    def test_cv_groups_join_template_families_and_duplicate_texts(self):
        records = [
            DatasetRecord("1", "family-a", "train", "VALID_IN_SCOPE", "same text", (), "synthetic", ()),
            DatasetRecord("2", "family-a", "train", "VALID_IN_SCOPE", "other text", (), "synthetic", ()),
            DatasetRecord("3", "family-b", "train", "VALID_IN_SCOPE", "same text", (), "synthetic", ()),
            DatasetRecord("4", "family-c", "train", "VALID_IN_SCOPE", "separate", (), "synthetic", ()),
        ]

        groups = leakage_safe_groups(records)

        self.assertEqual(groups[0], groups[1])
        self.assertEqual(groups[0], groups[2])
        self.assertNotEqual(groups[0], groups[3])

    def test_adaption_export_uses_training_text_and_rejects_eval_rows(self):
        training_record = DatasetRecord(
            "train-1", "family-1", "train", "VALID_IN_SCOPE", "raw 1-O-1 text",
            ("SUPPORTED_FIXED_SCHEDULE",), "synthetic", (),
        )
        eval_record = DatasetRecord(
            "eval-1", "family-2", "eval", "VALID_IN_SCOPE", "eval text",
            (), "synthetic", (),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "train.csv"
            self.assertEqual(export_adaption_training_csv([training_record], path), 1)
            with path.open(encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))
            self.assertEqual(rows[0]["text"], "raw 1-O-1 text")
            self.assertEqual(rows[0]["response"], "VALID_IN_SCOPE")
            self.assertNotIn("SUPPORTED_FIXED_SCHEDULE", rows[0]["instruction"])
            with self.assertRaises(ValueError):
                export_adaption_training_csv([eval_record], path)

    def test_joblib_serialization_and_single_string_inference(self):
        texts = [
            "tablet 1-0-1 BD",
            "tablet 1-0-0 BD",
            "syrup 5 ml TDS",
        ]
        labels = ["VALID_IN_SCOPE", "CONFLICT_DETECTED", "OUT_OF_SCOPE_ESCALATE"]
        pipeline = build_pipeline(LinearSVCConfig(representation="word", max_features=1000))
        pipeline.fit(texts, labels)

        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / "model.joblib"
            joblib.dump(pipeline, model_path)
            loaded = load_local_model(model_path)

            self.assertEqual(len(loaded.predict(["tablet 1-0-1 BD"])), 1)


if __name__ == "__main__":
    unittest.main()
