from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from signbridge.config import EVALUATIONS_DIR, UNKNOWN_LABEL, MIN_HAND_PRESENCE_RATIO
from signbridge.dataset import DatasetStore


@dataclass(frozen=True)
class EvaluationAttempt:
    language: str
    expected_label: str
    person_id: str
    predicted_label: str | None
    accepted: bool
    confidence: float | None
    margin: float | None
    model_created_at: str
    condition: str
    processing_ms: float | None
    captured_at: str
    capture_source: str = "live_camera"
    video_sha256: str = ""
    hand_presence_ratio: float | None = None
    capture_failed: bool = False

    @property
    def correct(self) -> bool:
        if self.capture_failed:
            return False
        if self.expected_label == UNKNOWN_LABEL:
            return not self.accepted
        return self.accepted and self.predicted_label == self.expected_label


class EvaluationStore:
    """Stores final-test results separately from all training samples."""

    def __init__(self, directory: Path = EVALUATIONS_DIR):
        self.directory = Path(directory)
        self.last_delete_skipped = 0
        self.directory.mkdir(parents=True, exist_ok=True)

    def save_attempt(
        self,
        *,
        language: str,
        expected_label: str,
        person_id: str,
        predicted_label: str | None,
        accepted: bool,
        confidence: float | None,
        margin: float | None,
        model_created_at: str,
        condition: str,
        processing_ms: float | None,
        capture_source: str = "live_camera",
        video_sha256: str = "",
        hand_presence_ratio: float | None = None,
        capture_failed: bool = False,
    ) -> Path:
        language = DatasetStore.safe_component(language)
        expected_label = DatasetStore.safe_component(expected_label)
        person_id = DatasetStore.safe_component(person_id)
        captured_at = datetime.now(timezone.utc)
        if not capture_failed and (
            predicted_label is None or confidence is None or margin is None or processing_ms is None
        ):
            raise ValueError("A completed test must include the model result and processing time.")
        payload = {
            "version": 3,
            "language": language,
            "expected_label": expected_label,
            "person_id": person_id,
            "predicted_label": None if capture_failed else predicted_label,
            "accepted": bool(accepted) and not capture_failed,
            "confidence": None if capture_failed else confidence,
            "margin": None if capture_failed else margin,
            "model_created_at": str(model_created_at),
            "condition": str(condition).strip() or "Normal indoor",
            "processing_ms": None if capture_failed else processing_ms,
            "captured_at": captured_at.isoformat(),
            "capture_source": str(capture_source),
            "video_sha256": str(video_sha256),
            "hand_presence_ratio": None if capture_failed else hand_presence_ratio,
            "capture_failed": bool(capture_failed),
        }
        destination = self.directory / language
        destination.mkdir(parents=True, exist_ok=True)
        filename = (
            f"{captured_at.strftime('%Y%m%dT%H%M%S%fZ')}_"
            f"{uuid.uuid4().hex[:8]}.json"
        )
        path = destination / filename
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(path)
        return path

    def load_attempts(
        self, language: str, model_created_at: str | None = None
    ) -> list[EvaluationAttempt]:
        root = self.directory / language
        if not root.exists():
            return []
        attempts: list[EvaluationAttempt] = []
        for path in sorted(root.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(payload, dict):
                    continue
                if model_created_at and payload.get("model_created_at") != model_created_at:
                    continue
                # Older versions ran the classifier on invented zero frames after capture failed.
                capture_failed = bool(payload.get("capture_failed", False))
                processing_ms = payload.get("processing_ms")
                attempts.append(
                    EvaluationAttempt(
                        language=str(payload["language"]),
                        expected_label=str(payload["expected_label"]),
                        person_id=str(payload["person_id"]),
                        predicted_label=None if capture_failed else str(payload["predicted_label"]),
                        accepted=bool(payload["accepted"]) and not capture_failed,
                        confidence=None if capture_failed else float(payload["confidence"]),
                        margin=None if capture_failed else float(payload["margin"]),
                        model_created_at=str(payload["model_created_at"]),
                        condition=str(payload.get("condition", "Normal indoor")),
                        processing_ms=(
                            None if capture_failed or processing_ms is None else float(processing_ms)
                        ),
                        captured_at=str(payload["captured_at"]),
                        capture_source=str(payload.get("capture_source", "live_camera")),
                        video_sha256=str(payload.get("video_sha256", "")),
                        hand_presence_ratio=None if capture_failed else payload.get("hand_presence_ratio"),
                        capture_failed=capture_failed,
                    )
                )
            except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
        return attempts

    def people(self, language: str) -> set[str]:
        return {attempt.person_id for attempt in self.load_attempts(language)}

    def video_hashes(self, language: str, model_created_at: str | None = None) -> set[str]:
        return {
            attempt.video_sha256 for attempt in self.load_attempts(language, model_created_at)
            if attempt.video_sha256
        }

    def delete_person(self, person_id: str, language: str | None = None) -> int:
        """Permanently delete one person's final-test attempts."""
        self.last_delete_skipped = 0
        safe_person = DatasetStore.safe_component(person_id).casefold()
        safe_language = DatasetStore.safe_component(language) if language else None
        roots = [self.directory / safe_language] if safe_language else [
            path for path in self.directory.iterdir() if path.is_dir()
        ]
        removed = 0
        affected_languages: set[str] = set()
        for root in roots:
            if not root.exists():
                continue
            for path in list(root.glob("*.json")):
                try:
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    if str(payload.get("person_id", "")).casefold() != safe_person:
                        continue
                    affected_languages.add(root.name)
                    path.unlink()
                    removed += 1
                except (OSError, ValueError, json.JSONDecodeError):
                    self.last_delete_skipped += 1
                    continue
        for affected_language in affected_languages:
            report = self.directory / f"report_{affected_language}.json"
            if report.exists():
                report.unlink()
        return removed

    def summary(
        self, language: str, labels: tuple[str, ...], model_created_at: str
    ) -> dict:
        attempts = self.load_attempts(language, model_created_at)
        supported = [attempt for attempt in attempts if attempt.expected_label != UNKNOWN_LABEL]
        unknown = [attempt for attempt in attempts if attempt.expected_label == UNKNOWN_LABEL]
        accepted = [attempt for attempt in attempts if attempt.accepted]

        label_attempts: dict[str, int] = {}
        per_sign_recall: dict[str, float | None] = {}
        for label in labels:
            matching = [attempt for attempt in supported if attempt.expected_label == label]
            label_attempts[label] = len(matching)
            if matching:
                correct = sum(attempt.correct for attempt in matching)
                per_sign_recall[label] = correct / len(matching)
            else:
                per_sign_recall[label] = None

        measured_recalls = [
            score for score in per_sign_recall.values() if score is not None
        ]
        balanced_accuracy = (
            float(np.mean(measured_recalls))
            if len(measured_recalls) == len(labels) and measured_recalls
            else None
        )
        accepted_correct = sum(attempt.correct for attempt in accepted)
        overall_correct = sum(attempt.correct for attempt in attempts)
        timings = [attempt.processing_ms for attempt in attempts if attempt.processing_ms is not None]
        by_condition = {}
        for condition in sorted({attempt.condition for attempt in attempts}):
            matching = [
                attempt for attempt in attempts if attempt.condition == condition
            ]
            supported_matching = [
                attempt
                for attempt in matching
                if attempt.expected_label != UNKNOWN_LABEL
            ]
            unknown_matching = [
                attempt
                for attempt in matching
                if attempt.expected_label == UNKNOWN_LABEL
            ]
            correct = sum(attempt.correct for attempt in matching)
            supported_correct = sum(attempt.correct for attempt in supported_matching)
            by_condition[condition] = {
                "attempts": len(matching),
                "capture_failures": sum(attempt.capture_failed for attempt in matching),
                "accuracy": correct / len(matching),
                "supported_accuracy": (
                    supported_correct / len(supported_matching)
                    if supported_matching
                    else None
                ),
                "unknown_rejection": (
                    sum(attempt.correct for attempt in unknown_matching)
                    / len(unknown_matching)
                    if unknown_matching
                    else None
                ),
            }
        return {
            "model_created_at": model_created_at,
            "attempts": len(attempts),
            "live_attempts": sum(attempt.capture_source == "live_camera" for attempt in attempts),
            "video_attempts": sum(attempt.capture_source == "imported_video" for attempt in attempts),
            "low_visibility_attempts": sum(
                attempt.hand_presence_ratio is not None
                and attempt.hand_presence_ratio < MIN_HAND_PRESENCE_RATIO
                for attempt in attempts
            ),
            "capture_failures": sum(attempt.capture_failed for attempt in attempts),
            "people": len({attempt.person_id for attempt in attempts}),
            "correct_attempts": overall_correct,
            "balanced_accuracy": balanced_accuracy,
            "per_sign_recall": per_sign_recall,
            "label_attempts": label_attempts,
            "accepted_precision": (
                accepted_correct / len(accepted) if accepted else None
            ),
            "supported_sign_coverage": (
                sum(attempt.accepted for attempt in supported) / len(supported)
                if supported
                else None
            ),
            "unknown_attempts": len(unknown),
            "unknown_rejection": (
                sum(attempt.correct for attempt in unknown) / len(unknown)
                if unknown
                else None
            ),
            "average_processing_ms": float(np.mean(timings)) if timings else None,
            "by_condition": by_condition,
        }

    def write_report(
        self, language: str, labels: tuple[str, ...], model_created_at: str
    ) -> Path:
        report = self.summary(language, labels, model_created_at)
        path = self.directory / f"report_{DatasetStore.safe_component(language)}.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary.replace(path)
        return path
