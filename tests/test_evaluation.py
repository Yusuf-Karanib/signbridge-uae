from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from signbridge.config import UNKNOWN_LABEL
from signbridge.evaluation import EvaluationStore


class EvaluationTests(unittest.TestCase):
    def test_legacy_failed_capture_is_retained_but_has_no_prediction_or_timing(self) -> None:
        with TemporaryDirectory() as temp:
            store = EvaluationStore(Path(temp))
            common = dict(language="asl", person_id="tester", expected_label=UNKNOWN_LABEL,
                          predicted_label="hello", accepted=False, confidence=0.4, margin=0.1,
                          condition="Dim", model_created_at="model-a", processing_ms=10.0)
            store.save_attempt(**common)
            path = store.save_attempt(**common)
            legacy = json.loads(path.read_text(encoding="utf-8"))
            legacy.update(version=2, capture_failed=True, processing_ms=300.0, hand_presence_ratio=0.0)
            path.write_text(json.dumps(legacy), encoding="utf-8")
            report = store.summary("asl", ("hello",), "model-a")
            self.assertEqual(report["attempts"], 2)
            self.assertEqual(report["unknown_rejection"], 0.5)
            self.assertEqual(report["average_processing_ms"], 10.0)
            self.assertEqual(report["by_condition"]["Dim"]["accuracy"], 0.5)
            self.assertEqual(report["by_condition"]["Dim"]["unknown_rejection"], 0.5)
            self.assertEqual(report["low_visibility_attempts"], 0)

    def test_final_test_summary_is_separate_by_model(self) -> None:
        with TemporaryDirectory() as temp:
            store = EvaluationStore(Path(temp))
            common = {
                "language": "asl",
                "person_id": "tester 01",
                "confidence": 0.91,
                "margin": 0.30,
                "condition": "Normal indoor",
                "processing_ms": 14.0,
            }
            store.save_attempt(
                **common,
                expected_label="hello",
                predicted_label="hello",
                accepted=True,
                model_created_at="model-a",
            )
            store.save_attempt(
                **common,
                expected_label="help",
                predicted_label="hello",
                accepted=True,
                model_created_at="model-a",
            )
            store.save_attempt(
                **common,
                expected_label=UNKNOWN_LABEL,
                predicted_label="hello",
                accepted=False,
                model_created_at="model-a",
            )
            store.save_attempt(
                **common,
                expected_label="hello",
                predicted_label="help",
                accepted=True,
                model_created_at="older-model",
            )

            summary = store.summary("asl", ("hello", "help"), "model-a")

            self.assertEqual(summary["attempts"], 3)
            self.assertEqual(summary["people"], 1)
            self.assertEqual(summary["balanced_accuracy"], 0.5)
            self.assertEqual(summary["accepted_precision"], 0.5)
            self.assertEqual(summary["unknown_rejection"], 1.0)
            self.assertEqual(summary["by_condition"]["Normal indoor"]["attempts"], 3)
            self.assertAlmostEqual(
                summary["by_condition"]["Normal indoor"]["accuracy"], 2 / 3
            )
            self.assertEqual(summary["average_processing_ms"], 14.0)
            self.assertEqual(store.people("asl"), {"tester-01"})
            report_path = store.write_report(
                "asl", ("hello", "help"), "model-a"
            )
            self.assertTrue(report_path.exists())
            self.assertEqual(store.delete_person("tester 01"), 4)
            self.assertEqual(store.people("asl"), set())
            self.assertFalse(report_path.exists())
            corrupt = Path(temp) / "asl" / "corrupt.json"
            corrupt.write_text("not-json", encoding="utf-8")
            self.assertEqual(store.delete_person("tester 01"), 0)
            self.assertEqual(store.last_delete_skipped, 1)
            self.assertTrue(corrupt.exists())


if __name__ == "__main__":
    unittest.main()
