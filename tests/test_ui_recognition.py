import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication

from signbridge.agent import ReceptionAgent
from signbridge.classifier import Prediction
from signbridge.dataset import DatasetStore
from signbridge.evaluation import EvaluationStore
from signbridge.integrations import AgentSettingsStore
from signbridge.landmarks import FEATURE_DIM
from signbridge.tasks import TaskStore
from signbridge.ui import MainWindow


class RecognitionUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        with patch("signbridge.ui.load_model", return_value={"recognition_enabled": True}):
            self.window = MainWindow(
                auto_start_camera=False,
                reception_agent=ReceptionAgent(TaskStore.in_memory()),
                settings_store=AgentSettingsStore.in_memory(),
                dataset_store=DatasetStore(folder / "samples", folder / "trash"),
                evaluation_store=EvaluationStore(folder / "evaluations"),
            )
        self.addCleanup(self.window.close)
        self.clock = 100.0
        timer = patch("signbridge.camera.time.monotonic", side_effect=lambda: self.clock)
        timer.start()
        self.addCleanup(timer.stop)
        self.window.tabs.setCurrentIndex(self.window.recognize_tab_index)
        self.window.camera_worker.camera_status.emit("Test camera ready", True)

    @staticmethod
    def _prediction(label: str = "help", accepted: bool = True) -> Prediction:
        score = 0.93 if accepted else 0.60
        return Prediction(label, score, 0.40, accepted, ((label, score), ("water", 0.20)))

    def _frames(self, count: int, *, hands: bool = True) -> None:
        for _ in range(count):
            self.clock += 0.1
            feature = np.full(FEATURE_DIM, self.clock - 100.0, dtype=np.float32)
            self.window.camera_worker._advance_capture(feature, hands, self.clock)

    def _check_window(self) -> None:
        self.window.recognition_timer.timeout.emit()

    def test_sign_started_immediately_is_checked_and_saved_once(self) -> None:
        window = self.window
        window.capture_use_button.click()
        self.assertEqual(window.capture_use_button.text(), "Stop recognition")
        self.assertEqual(window.capture_state_label.text(), "Watching for one sign")
        with (
            patch("signbridge.ui.predict_sequence", return_value=self._prediction()) as predict,
            patch.object(window.speech, "speak") as speak,
        ):
            self._frames(11)
            self._check_window()
            self._check_window()
            predict.assert_called_once()
            self.assertEqual(window.history_entries, [])
            self._frames(3)
            self._check_window()
            self.assertEqual(window.result_label.text(), "Help")
            self.assertLess(self.clock, 102.0)
            self.assertFalse(window.recognition_timer.isActive())
            self.assertFalse(window.camera_worker._capture_is_pending())
            self._frames(4)
            self._check_window()
            self.assertEqual(predict.call_count, 2)
            self.assertEqual(len(window.history_entries), 1)
            speak.assert_not_called()
        self.assertEqual(window.reception_agent.task_store.list_tasks(), [])

    def test_delayed_sign_can_follow_rejected_or_disagreeing_matches(self) -> None:
        window = self.window
        window.capture_use_button.click()
        decisions = [
            self._prediction(accepted=False), self._prediction("hello"),
            self._prediction(), self._prediction(),
        ]
        with patch("signbridge.ui.predict_sequence", side_effect=decisions) as predict:
            self.clock += 8.0
            window.camera_worker._update_capture_clock()
            self._frames(20, hands=False)
            self._check_window()
            predict.assert_not_called()
            self.assertTrue(window.recognition_timer.isActive())
            self._frames(12)
            self._check_window()
            for _ in range(2):
                self._frames(3)
                self._check_window()
                self.assertEqual(window.history_entries, [])
                self.assertTrue(window.recognition_timer.isActive())
            self._frames(3)
            self._check_window()
            self.assertEqual([entry["label"] for entry in window.history_entries], ["help"])
        self.assertFalse(window.recognition_timer.isActive())

    def test_stop_offers_correction_without_adding_or_speaking_a_guess(self) -> None:
        window = self.window
        window.capture_use_button.click()
        with (
            patch("signbridge.ui.predict_sequence", return_value=self._prediction(accepted=False)),
            patch.object(window.speech, "speak") as speak,
        ):
            self._frames(11)
            self._check_window()
            window.capture_use_button.click()
            self.assertEqual(window.capture_use_button.text(), "Start recognition")
            self.assertFalse(window.candidate_buttons[0].isHidden())
            self.assertEqual(window.history_entries, [])
            speak.assert_not_called()
            window.candidate_buttons[0].click()
            speak.assert_called_once_with("Help", "en-US")
            self.assertEqual(len(window.history_entries), 1)

    def test_leaving_tab_releases_camera_for_timed_capture(self) -> None:
        window = self.window
        window.capture_use_button.click()
        self.assertFalse(window.camera_worker.request_capture({"purpose": "train"}))
        window.tabs.setCurrentIndex(window.training_tab_index)
        self.assertFalse(window.recognition_timer.isActive())
        self.assertEqual(window.capture_use_button.text(), "Start recognition")
        self.assertTrue(window.camera_worker.request_capture({"purpose": "train"}))
        self.assertEqual(window.history_entries, [])

    def test_connection_drop_resets_confirmation_and_camera_exit_stops_watching(self) -> None:
        window = self.window
        window.capture_use_button.click()
        with patch("signbridge.ui.predict_sequence", return_value=self._prediction()) as predict:
            self._frames(11)
            self._check_window()
            window.camera_worker.camera_status.emit("Camera interrupted", False)
            self._frames(3)
            self._check_window()
            predict.assert_called_once()
            self.assertTrue(window.capture_use_button.isEnabled())
            window.camera_worker.camera_status.emit("Camera recovered", True)
            self._check_window()
            self.assertEqual(window.history_entries, [])
            self.assertTrue(window.recognition_timer.isActive())
            window.camera_worker.finished.emit()
            self._check_window()
            self.assertEqual(predict.call_count, 2)
        self.assertFalse(window.recognition_timer.isActive())
        self.assertFalse(window.camera_worker._capture_is_pending())
        self.assertFalse(window.capture_use_button.isEnabled())
        self.assertIn("Press Restart", window.confidence_label.text())
