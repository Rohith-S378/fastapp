import unittest

from scripts.ai.classifier_pipeline.models.adaption import AdaptionHostedClassifier
from scripts.ai.classifier_pipeline.models.interface import validate_texts
from scripts.ai.classifier_pipeline.models.local_svc import LocalLinearSVC
from scripts.ai.classifier_pipeline.models.local_svc import LinearSVCConfig, build_pipeline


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
        self.assertTrue(set(predictions) <= {
            "VALID_IN_SCOPE", "CONFLICT_DETECTED", "OUT_OF_SCOPE_ESCALATE"
        })


if __name__ == "__main__":
    unittest.main()
