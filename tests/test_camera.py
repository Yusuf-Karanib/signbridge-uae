import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path

import cv2
import numpy as np

from signbridge.camera import (
    CameraWorker,
    camera_resolution_warning,
    configure_camera,
    is_corrupted_camera_frame,
    prepare_preview_frame,
    resize_for_tracking,
    smooth_hand_tracks,
)
from signbridge.config import CAPTURE_SECONDS, COUNTDOWN_SECONDS
from signbridge.landmarks import FEATURE_DIM


class CameraWorkerTests(unittest.TestCase):
    def test_stalled_tracker_releases_capture_and_reports_failure_once(self) -> None:
        worker = CameraWorker()
        failures = []
        worker.capture_failed.connect(lambda context, message: failures.append((context, message)))
        with patch("signbridge.camera.time.monotonic", return_value=10.0):
            self.assertTrue(worker.request_capture({"purpose": "evaluate"}))
        with patch(
            "signbridge.camera.time.monotonic",
            return_value=10.0 + COUNTDOWN_SECONDS + CAPTURE_SECONDS + 4.0,
        ):
            worker._update_capture_clock()
            worker._update_capture_clock()
        self.assertFalse(worker._capture_is_pending())
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0][0]["purpose"], "evaluate")

    def test_empty_capture_reports_failure_instead_of_leaving_controls_locked(self) -> None:
        worker = CameraWorker()
        failures = []
        worker.capture_failed.connect(lambda context, message: failures.append(context))
        with patch("signbridge.camera.time.monotonic", return_value=10.0):
            worker.request_capture({"purpose": "assist"})
        worker._advance_capture(np.zeros(FEATURE_DIM), False, 20.0)
        self.assertEqual(failures, [{"purpose": "assist"}])
        self.assertFalse(worker._capture_is_pending())

    def test_recording_requires_distinct_frames_spread_across_the_sign(self) -> None:
        for times, success in (
            ([0.1], False),
            ([0.1] * 6, False),
            ([0.01 * i for i in range(6)], False),
            ([-0.2, 0.2, 0.4, 0.6, 0.8, 1.5], False),
            ([0.0, 0.2, 0.4, 0.6, 0.8, 1.5], True),
        ):
            with self.subTest(times=times):
                worker = CameraWorker()
                outputs, failures = [], []
                worker.sequence_ready.connect(lambda s, _, q: outputs.append((s, q)))
                worker.capture_failed.connect(lambda _, msg: failures.append(msg))
                with patch("signbridge.camera.time.monotonic", return_value=10.0):
                    self.assertTrue(worker.request_capture({"purpose": "assist"}))
                start = 10.0 + COUNTDOWN_SECONDS
                for i, offset in enumerate(times):
                    worker._advance_capture(np.full(FEATURE_DIM, i), True, start + offset)
                worker._advance_capture(np.zeros(FEATURE_DIM), False, start + CAPTURE_SECONDS)
                self.assertEqual((len(outputs), len(failures)), (1, 0) if success else (0, 1))
                if success:
                    sequence, quality = outputs[0]
                    self.assertEqual(quality["processed_frames"], 6)
                    self.assertAlmostEqual(quality["tracked_seconds"], 1.5)
                    self.assertGreater(sequence[-1, 0], sequence[0, 0])

    def test_recognition_window_drops_previous_session_and_stalled_frames(self) -> None:
        worker = CameraWorker()
        feature = np.zeros(FEATURE_DIM)
        with patch("signbridge.camera.time.monotonic", return_value=10.0):
            self.assertTrue(worker.start_recognition())
        for i in range(11):
            worker._advance_capture(feature, True, 10.0 + i * 0.1)
        with patch("signbridge.camera.time.monotonic", return_value=11.0):
            self.assertIsNotNone(worker.recognition_window())
        with patch("signbridge.camera.time.monotonic", return_value=12.0):
            self.assertIsNone(worker.recognition_window())
        worker.stop_recognition()
        with patch("signbridge.camera.time.monotonic", return_value=15.0):
            self.assertTrue(worker.start_recognition())
            for i in range(11):
                worker._advance_capture(feature, True, 14.0 + i * 0.09)
            self.assertIsNone(worker.recognition_window())
        for i in range(11):
            worker._advance_capture(feature, True, 15.0 + i * 0.1)
        with patch("signbridge.camera.time.monotonic", return_value=16.0):
            self.assertIsNotNone(worker.recognition_window())

    def test_worker_restores_ready_once_after_transient_loss(self) -> None:
        worker = CameraWorker()
        frame = np.full((80, 80, 3), 90, dtype=np.uint8)
        statuses = []
        worker.camera_status.connect(lambda _, ready: statuses.append(ready))
        camera = MagicMock()
        def last_read():
            worker._stop_event.set()
            return True, frame
        reads = iter([(True, frame), (False, None), (True, frame)])
        def read():
            try:
                return next(reads)
            except StopIteration:
                return last_read()
        camera.read.side_effect = read
        with (
            patch("signbridge.camera.HOLISTIC_MODEL_PATH", Path(__file__)),
            patch("signbridge.camera.GESTURE_MODEL_PATH", Path(__file__)),
            patch.object(worker, "_open_camera", return_value=(camera, "test")),
            patch("signbridge.camera.vision.GestureRecognizer.create_from_options"),
            patch("signbridge.camera.vision.HolisticLandmarker.create_from_options"),
        ):
            worker.run()
        self.assertEqual(statuses, [True, False, True])
        camera.release.assert_called_once()

    def test_camera_defaults_do_not_force_an_unsupported_video_format(self) -> None:
        class FakeCamera:
            def __init__(self) -> None:
                self.properties: list[tuple[int, float]] = []

            def set(self, property_id: int, value: float) -> bool:
                self.properties.append((property_id, value))
                return True

        camera = FakeCamera()

        configure_camera(camera)

        property_ids = {property_id for property_id, _value in camera.properties}
        self.assertNotIn(cv2.CAP_PROP_FOURCC, property_ids)
        self.assertNotIn(cv2.CAP_PROP_BUFFERSIZE, property_ids)

    def test_rainbow_noise_is_rejected_without_rejecting_a_normal_frame(self) -> None:
        noise = np.random.default_rng(7).integers(
            0, 256, size=(120, 160, 3), dtype=np.uint8
        )
        gradient = np.tile(
            np.linspace(20, 220, 160, dtype=np.uint8), (120, 1)
        )
        normal = np.repeat(gradient[:, :, None], 3, axis=2)

        self.assertTrue(is_corrupted_camera_frame(noise))
        self.assertFalse(is_corrupted_camera_frame(normal))

    def test_preview_can_stay_large_while_tracking_copy_is_small(self) -> None:
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        resized = resize_for_tracking(frame)

        self.assertEqual(resized.shape, (360, 640, 3))
        self.assertEqual(frame.shape, (720, 1280, 3))

    def test_low_resolution_preview_is_upscaled_before_overlay(self) -> None:
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        hand = np.full((21, 3), 0.5, dtype=np.float32)

        preview = prepare_preview_frame(frame, (hand,))

        self.assertEqual(preview.shape, (480, 640, 3))
        self.assertGreater(int(preview.sum()), 0)

    def test_low_camera_resolution_has_an_honest_warning(self) -> None:
        self.assertIn("160×120", camera_resolution_warning(160, 120) or "")
        self.assertIsNone(camera_resolution_warning(1280, 720))

    def test_small_hand_jitter_is_smoothed_more_than_large_motion(self) -> None:
        previous = np.full((21, 3), 0.5, dtype=np.float32)
        small_change = previous.copy()
        small_change[:, 0] += 0.01
        large_change = previous.copy()
        large_change[:, 0] += 0.10

        small_result = smooth_hand_tracks((small_change,), (previous,))[0]
        large_result = smooth_hand_tracks((large_change,), (previous,))[0]

        self.assertLess(float(small_result[0, 0]), 0.505)
        self.assertGreater(float(large_result[0, 0]), 0.56)

    def test_start_camera_resets_a_stopped_worker_and_changes_index(self) -> None:
        worker = CameraWorker(camera_index=0)
        worker._stop_event.set()

        with (
            patch.object(worker, "isRunning", return_value=False),
            patch.object(worker, "start") as start,
        ):
            started = worker.start_camera(2)

        self.assertTrue(started)
        self.assertEqual(worker.camera_index, 2)
        self.assertFalse(worker._stop_event.is_set())
        start.assert_called_once_with()

    def test_start_camera_does_not_start_twice(self) -> None:
        worker = CameraWorker(camera_index=0)

        with (
            patch.object(worker, "isRunning", return_value=True),
            patch.object(worker, "start") as start,
        ):
            started = worker.start_camera(1)

        self.assertFalse(started)
        self.assertEqual(worker.camera_index, 0)
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
