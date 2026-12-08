from __future__ import annotations

from collections import Counter, deque
from functools import partial
import math
from pathlib import Path
import time
from typing import Any

import cv2
from PySide6.QtCore import QThread, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCloseEvent, QFont, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from signbridge.agent import AgentActionResult, AgentActionStatus, ReceptionAgent
from signbridge.assistance import (
    COMPETITION_ACTION_IDS,
    AssistanceSession,
    AssistanceStage,
)
from signbridge.camera import CameraWorker
from signbridge.classifier import (
    Prediction,
    delete_language_model,
    load_model,
    predict_sequence,
    train_language_model,
)
from signbridge.computer_control import ComputerController
from signbridge.config import (
    ACTIVE_LANGUAGE_IDS,
    CAPTURE_SECONDS,
    MIN_HAND_PRESENCE_RATIO,
    MIN_SAMPLES_PER_CLASS,
    PERSONAL_DEMO_SAMPLES_PER_CLASS,
    PROJECT_ROOT,
    RECOMMENDED_SAMPLES_PER_CLASS,
    UNKNOWN_LABEL,
)
from signbridge.dataset import DatasetStore
from signbridge.evaluation import EvaluationStore
from signbridge.integrations import (
    AgentSettingsStore,
    DeliveryResult,
    StaffWebhookConnector,
)
from signbridge.popsign_import import (
    POPSIGN_CAPTURE_SOURCE,
    POPSIGN_DATASET_NAME,
    POPSIGN_LICENSE,
    PopSignClip,
    discover_popsign_training_clips,
)
from signbridge.speech import SpeechService
from signbridge.tasks import (
    DeliveryStatus,
    ReceptionTask,
    TaskOutcome,
    TaskStatus,
    VisitorOutcome,
)
from signbridge.validation import ValidationStore
from signbridge.video_import import extract_training_video
from signbridge.vocabulary import LanguagePack, Vocabulary


APP_STYLE = """
QMainWindow, QWidget {
    background: #07111f;
    color: #e8eef7;
    font-family: "Segoe UI";
    font-size: 14px;
}
QFrame#card {
    background: #0d1b2b;
    border: 1px solid #1d3146;
    border-radius: 16px;
}
QFrame#resultCard {
    background: #10283a;
    border: 1px solid #2b5268;
    border-radius: 14px;
}
QLabel#title {
    color: #ffffff;
    font-size: 28px;
    font-weight: 700;
}
QLabel#subtitle, QLabel#muted {
    color: #9fb1c5;
}
QLabel#cameraPerformance {
    color: #9fb1c5;
    padding: 7px 9px;
    border-radius: 8px;
}
QLabel#cameraPerformance[warning="true"] {
    background: #2a2210;
    color: #f5d98d;
    border: 1px solid #584719;
}
QLabel#cameraState {
    color: #dbe8f6;
    background: #0b1725;
    border: 1px solid #23384c;
    border-radius: 10px;
    padding: 8px 12px;
}
QLabel#result {
    color: #ffffff;
    font-size: 36px;
    font-weight: 750;
}
QLabel#warning {
    background: #2a2210;
    color: #f5d98d;
    border: 1px solid #584719;
    border-radius: 10px;
    padding: 9px 12px;
}
QLabel#success {
    background: #0f2d29;
    color: #94e2ce;
    border: 1px solid #276157;
    border-radius: 10px;
    padding: 8px 12px;
}
QPushButton {
    background: #18314a;
    border: 1px solid #2a4d6d;
    border-radius: 10px;
    color: #eff6ff;
    padding: 10px 14px;
    font-weight: 600;
}
QPushButton:hover { background: #21415f; }
QPushButton:pressed { background: #10283b; }
QPushButton:disabled { color: #60758a; background: #101d2a; border-color: #1c2b39; }
QPushButton#primary {
    background: #12a594;
    border-color: #2cc6b4;
    color: #041713;
    font-size: 16px;
    padding: 13px 18px;
}
QPushButton#primary:hover { background: #28b8a7; }
QPushButton#danger { background: #43212a; border-color: #743948; }
QComboBox, QLineEdit {
    background: #0a1724;
    border: 1px solid #2b4156;
    border-radius: 9px;
    color: #edf5ff;
    padding: 9px 11px;
    min-height: 20px;
}
QComboBox QAbstractItemView {
    background: #122438;
    color: #edf5ff;
    selection-background-color: #1b887d;
}
QTabWidget::pane { border: none; }
QTabBar::tab {
    background: #0a1724;
    border: 1px solid #1e3347;
    color: #90a4b9;
    padding: 10px 8px;
    margin-right: 4px;
    border-radius: 8px;
}
QTabBar::tab:selected { color: #ffffff; background: #17334b; }
QListWidget, QTableWidget {
    background: #091522;
    border: 1px solid #203448;
    border-radius: 10px;
    color: #dce8f5;
    alternate-background-color: #0e1e2d;
    gridline-color: #203448;
}
QHeaderView::section {
    background: #13283a;
    color: #b9c9d9;
    border: none;
    padding: 8px;
}
QProgressBar {
    border: 1px solid #274158;
    border-radius: 7px;
    background: #091522;
    color: #e9f3fb;
    text-align: center;
    min-height: 18px;
}
QProgressBar::chunk { background: #19a999; border-radius: 6px; }
QFrame#sectionCard {
    background: #0a1724;
    border: 1px solid #1c3348;
    border-radius: 13px;
}
QLabel#sectionTitle {
    color: #f5f8fc;
    font-size: 16px;
    font-weight: 700;
}
QLabel#sectionHint {
    color: #8298ae;
    font-size: 13px;
}
QLabel#signBadge {
    color: #dce9f5;
    background: #102338;
    border: 1px solid #244159;
    border-radius: 9px;
    padding: 9px 11px;
}
QLabel#modelStatus {
    color: #f1d88f;
    background: #2a2210;
    border: 1px solid #5a481a;
    border-radius: 9px;
    padding: 8px 10px;
}
QLabel#modelStatus[ready="true"] {
    color: #a9eadc;
    background: #0c2828;
    border-color: #225753;
}
QPushButton#primary:disabled {
    color: #65798c;
    background: #122231;
    border-color: #233749;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical {
    background: #08131f;
    width: 10px;
    margin: 2px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #2b4c65;
    min-height: 36px;
    border-radius: 5px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QSplitter::handle { background: transparent; width: 12px; }
"""


class TrainingWorker(QThread):
    complete = Signal(object)
    failed = Signal(str)

    def __init__(self, language: str, pack: LanguagePack, store: DatasetStore):
        super().__init__()
        self.language = language
        self.pack = pack
        self.store = store

    def run(self) -> None:
        try:
            bundle = train_language_model(self.language, self.pack, self.store)
            self.complete.emit(bundle)
        except Exception as exc:
            self.failed.emit(str(exc))


class WebhookWorker(QThread):
    complete = Signal(str, object)

    def __init__(
        self,
        connector: StaffWebhookConnector,
        url: str,
        task: ReceptionTask | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.connector = connector
        self.url = url
        self.task = task

    def run(self) -> None:
        key = self.task.id if self.task is not None else "__test__"
        try:
            result = (
                self.connector.send_task(self.task, self.url)
                if self.task is not None
                else self.connector.send_test(self.url)
            )
        except Exception as exc:
            result = DeliveryResult(False, None, f"Notification failed: {exc}")
        self.complete.emit(key, result)


class VideoImportWorker(QThread):
    complete = Signal(object, object)
    failed = Signal(str)

    def __init__(self, path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.path = Path(path)

    def run(self) -> None:
        try:
            imported = extract_training_video(
                self.path, should_stop=self.isInterruptionRequested
            )
            self.complete.emit(imported.sequence, imported.quality)
        except InterruptedError:
            return
        except Exception as exc:
            self.failed.emit(str(exc))


class PopSignImportWorker(QThread):
    progress_changed = Signal(int, int, str)
    complete = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        clips: tuple[PopSignClip, ...],
        store: DatasetStore,
        parent: QWidget | None = None,
        reserved_video_hashes: set[str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.clips = clips
        self.store = store
        self.reserved_video_hashes = set(reserved_video_hashes or ())

    def run(self) -> None:
        saved = 0
        skipped = 0
        errors: list[str] = []
        total = len(self.clips)
        known_hashes = self.store.video_hashes("asl") | self.reserved_video_hashes
        try:
            for index, clip in enumerate(self.clips, start=1):
                if self.isInterruptionRequested():
                    return
                self.progress_changed.emit(index, total, clip.label)
                try:
                    imported = extract_training_video(
                        clip.path, should_stop=self.isInterruptionRequested
                    )
                    video_hash = str(imported.quality.get("video_sha256", ""))
                    if video_hash and video_hash in known_hashes:
                        skipped += 1
                        errors.append(f"{clip.path.name}: duplicate or reserved final-test clip")
                        continue
                    ratio = float(imported.quality.get("hand_presence_ratio", 0.0))
                    if ratio < MIN_HAND_PRESENCE_RATIO:
                        skipped += 1
                        errors.append(f"{clip.path.name}: hands were not clear")
                        continue
                    quality = dict(imported.quality)
                    quality.update(
                        {
                            "source": "popsign_v2_1",
                            "dataset": POPSIGN_DATASET_NAME,
                            "dataset_split": "train",
                            "dataset_clip_id": clip.clip_id,
                            "license": POPSIGN_LICENSE,
                            "consent_basis": "PopSign public dataset consent",
                            "raw_video_stored": False,
                        }
                    )
                    self.store.save_sample(
                        language="asl",
                        label=clip.label,
                        person_id=clip.person_id,
                        sequence=imported.sequence,
                        quality=quality,
                        consent_confirmed=True,
                        capture_source=POPSIGN_CAPTURE_SOURCE,
                    )
                    saved += 1
                    if video_hash:
                        known_hashes.add(video_hash)
                except InterruptedError:
                    return
                except Exception as exc:
                    skipped += 1
                    errors.append(f"{clip.path.name}: {exc}")
        except Exception as exc:
            self.failed.emit(str(exc))
            return

        if saved == 0:
            detail = errors[0] if errors else "No clip produced clear hand landmarks."
            self.failed.emit(f"No samples were imported. {detail}")
            return
        self.complete.emit(
            {
                "saved": saved,
                "skipped": skipped,
                "errors": errors,
                "total": total,
            }
        )


class MainWindow(QMainWindow):
    def __init__(
        self,
        reception_agent: ReceptionAgent | None = None,
        settings_store: AgentSettingsStore | None = None,
        webhook_connector: StaffWebhookConnector | None = None,
        auto_start_camera: bool = True,
        dataset_store: DatasetStore | None = None,
        evaluation_store: EvaluationStore | None = None,
    ) -> None:
        super().__init__()
        self.vocabulary = Vocabulary.load()
        self.dataset = dataset_store or DatasetStore()
        self.evaluation = evaluation_store or EvaluationStore()
        self.validation = ValidationStore()
        self.speech = SpeechService(self)
        self.model_cache: dict[str, dict | None] = {}
        self.model_load_errors: dict[str, str] = {}
        for language in self.vocabulary.packs:
            try:
                self.model_cache[language] = load_model(
                    language,
                    expected_labels=list(self.vocabulary.pack(language).sign_ids)
                    + [UNKNOWN_LABEL],
                )
            except Exception as exc:
                self.model_cache[language] = None
                self.model_load_errors[language] = str(exc)
        self.history_entries: list[dict[str, str]] = []
        self.last_spoken: tuple[str, str] | None = None
        self.reception_agent = reception_agent or ReceptionAgent()
        self.agent_settings_store = settings_store or AgentSettingsStore()
        self.webhook_connector = webhook_connector or StaffWebhookConnector()
        self.webhook_workers: list[WebhookWorker] = []
        self.assistance_session = AssistanceSession()
        self.assistance_action_results: list[AgentActionResult] = []
        self.review_next_guest_check = False
        self.assistance_feedback = "Ready for a new request"
        self.assistance_result_text = "—"
        self.assistance_result_confidence: float | None = None
        self.assistance_input_method = "unknown"
        self.assistance_correction_used = False
        self.assistance_journey_id: str | None = None
        self._closing = False
        self.demo_mode_enabled = False
        self.training_worker: TrainingWorker | None = None
        self.video_import_worker: VideoImportWorker | None = None
        self.video_import_context: dict | None = None
        self.popsign_import_worker: PopSignImportWorker | None = None
        self.camera_worker = CameraWorker(parent=self)
        self.camera_ok = False
        self.capture_controls_enabled = True
        self.recognition_timer = QTimer(self)
        self.recognition_timer.setInterval(250)
        self.last_recognition_check: tuple[float, Prediction] | None = None
        self.computer_controller = ComputerController()
        self.control_enabled = False
        self.control_armed = False
        self.control_palm_started: float | None = None
        self.control_armed_until = 0.0
        self.control_votes: deque[str | None] = deque(maxlen=7)
        self.control_cursor_position: tuple[float, float] | None = None
        self.control_hand_anchor: tuple[float, float] | None = None
        self.control_pinching = False
        self.control_last_click = 0.0
        self.control_last_actions: dict[str, float] = {}
        self.control_previous_gesture: str | None = None

        self.setWindowTitle("SignBridge UAE")
        self.resize(1540, 900)
        self.setMinimumSize(960, 640)
        self.setStyleSheet(APP_STYLE)
        self._build_ui()
        self._connect_events()
        self._refresh_all()
        QTimer.singleShot(0, self._apply_initial_splitter_sizes)
        if auto_start_camera:
            QTimer.singleShot(200, self._start_selected_camera)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(26, 22, 26, 24)
        root.setSpacing(18)

        header = QHBoxLayout()
        title_group = QVBoxLayout()
        title = QLabel("SignBridge UAE")
        title.setObjectName("title")
        self.subtitle_label = QLabel(
            "ASL-first hotel access pilot  •  confirm intent  →  complete a safe service workflow"
        )
        self.subtitle_label.setObjectName("subtitle")
        title_group.addWidget(title)
        title_group.addWidget(self.subtitle_label)
        header.addLayout(title_group)
        header.addStretch()
        self.system_status = QLabel("Starting camera…")
        self.system_status.setObjectName("cameraState")
        header.addWidget(self.system_status)
        self.demo_mode_button = QPushButton("Competition demo")
        self.demo_mode_button.setToolTip(
            "Show only the visitor agent and Staff desk"
        )
        header.addWidget(self.demo_mode_button)
        self.fullscreen_button = QPushButton("Full screen")
        self.fullscreen_button.setToolTip("Full screen (F11)")
        header.addWidget(self.fullscreen_button)
        self.reset_layout_button = QPushButton("Reset layout")
        self.reset_layout_button.setToolTip("Restore the recommended window and panel sizes")
        header.addWidget(self.reset_layout_button)
        root.addLayout(header)

        self.scope_label = QLabel(
            "Current phase: ASL signs → English text and speech. Emirati signs are saved for a later phase after ASL feedback. This is not full sign-language translation."
        )
        self.scope_label.setWordWrap(True)
        self.scope_label.setObjectName("warning")
        root.addWidget(self.scope_label)

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setToolTip("Drag this divider to resize the camera and controls")
        root.addWidget(self.main_splitter, 1)

        camera_card = QFrame()
        camera_card.setObjectName("card")
        camera_layout = QVBoxLayout(camera_card)
        camera_layout.setContentsMargins(18, 18, 18, 18)
        camera_layout.setSpacing(12)
        camera_header = QHBoxLayout()
        camera_header.setSpacing(8)
        camera_heading = QLabel("Live camera")
        camera_heading.setObjectName("sectionTitle")
        camera_header.addWidget(camera_heading)
        camera_header.addStretch()
        camera_number_label = QLabel("Camera")
        camera_number_label.setObjectName("muted")
        camera_header.addWidget(camera_number_label)
        self.camera_selector = QComboBox()
        self.camera_selector.setToolTip(
            "These numbers select different camera devices; they are not quality levels"
        )
        self.camera_selector.addItem("0 — default camera", 0)
        self.camera_selector.addItem("1 — second camera", 1)
        self.camera_selector.addItem("2 — third camera", 2)
        self.camera_selector.setMinimumWidth(155)
        self.camera_selector.setMaximumWidth(190)
        camera_header.addWidget(self.camera_selector)
        self.restart_camera_button = QPushButton("Restart")
        self.restart_camera_button.setToolTip(
            "Apply the selected camera number and restart the camera connection"
        )
        self.restart_camera_button.setMaximumWidth(100)
        camera_header.addWidget(self.restart_camera_button)
        camera_layout.addLayout(camera_header)
        camera_hint = QLabel(
            "Use camera 0 unless it shows the wrong device. Keep your head, shoulders and both hands inside the frame."
        )
        camera_hint.setObjectName("sectionHint")
        camera_hint.setWordWrap(True)
        camera_layout.addWidget(camera_hint)
        self.camera_preview = QLabel("Camera preview will appear here")
        self.camera_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.camera_preview.setMinimumSize(420, 260)
        self.camera_preview.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.camera_preview.setStyleSheet(
            "background:#030912; border:1px solid #1f3345; border-radius:12px; color:#63778a;"
        )
        camera_layout.addWidget(self.camera_preview, 1)
        self.camera_performance_label = QLabel("Starting camera…")
        self.camera_performance_label.setObjectName("cameraPerformance")
        self.camera_performance_label.setProperty("warning", False)
        self.camera_performance_label.setWordWrap(True)
        camera_layout.addWidget(self.camera_performance_label)
        camera_bottom = QHBoxLayout()
        self.capture_state_label = QLabel("Waiting for camera")
        self.capture_state_label.setObjectName("muted")
        self.capture_progress = QProgressBar()
        self.capture_progress.setRange(0, 100)
        self.capture_progress.setValue(0)
        self.capture_progress.setMaximumWidth(260)
        camera_bottom.addWidget(self.capture_state_label)
        camera_bottom.addStretch()
        camera_bottom.addWidget(self.capture_progress)
        camera_layout.addLayout(camera_bottom)
        self.main_splitter.addWidget(camera_card)

        side_card = QFrame()
        side_card.setObjectName("card")
        side_card.setMinimumWidth(450)
        side_layout = QVBoxLayout(side_card)
        side_layout.setContentsMargins(14, 14, 14, 14)
        self.tabs = QTabWidget()
        self.tabs.tabBar().setExpanding(True)
        self.tabs.setDocumentMode(True)
        self.assistance_tab_index = self.tabs.addTab(
            self._build_assistance_tab(), "SignBridge agent"
        )
        self.recognize_tab_index = self.tabs.addTab(self._build_use_tab(), "Recognize")
        self.training_tab_index = self.tabs.addTab(
            self._build_training_tab(), "Train model"
        )
        self.evaluation_tab_index = self.tabs.addTab(
            self._build_evaluation_tab(), "Final test"
        )
        self.staff_tab_index = self.tabs.addTab(
            self._build_staff_tab(), "Staff desk"
        )
        self.control_tab_index = self.tabs.addTab(
            self._build_control_tab(), "Computer control"
        )
        side_layout.addWidget(self.tabs)
        self.main_splitter.addWidget(side_card)
        self.main_splitter.setStretchFactor(0, 6)
        self.main_splitter.setStretchFactor(1, 5)
        self.main_splitter.setSizes((850, 650))
        self.main_splitter.splitterMoved.connect(self._update_responsive_labels)

    @staticmethod
    def _scroll_page() -> tuple[QScrollArea, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 14, 12, 18)
        layout.setSpacing(14)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(page)
        return scroll, layout

    @staticmethod
    def _section_card(
        title: str, hint: str = ""
    ) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("sectionCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("sectionTitle")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        if hint:
            description = QLabel(hint)
            description.setWordWrap(True)
            description.setObjectName("sectionHint")
            layout.addWidget(description)
        return card, layout

    def _language_combo(self) -> QComboBox:
        combo = QComboBox()
        for language_id in ACTIVE_LANGUAGE_IDS:
            pack = self.vocabulary.pack(language_id)
            combo.addItem(pack.name, language_id)
        combo.setEnabled(combo.count() > 1)
        combo.setToolTip(
            "The current phase uses ASL input with English text and speech."
        )
        return combo

    def _build_use_tab(self) -> QWidget:
        tab, layout = self._scroll_page()

        language_card, language_layout = self._section_card(
            "Recognize one sign",
            "Press Start recognition and sign whenever you are ready.",
        )
        language_label = QLabel("Sign language")
        language_label.setObjectName("muted")
        language_layout.addWidget(language_label)
        self.use_language = self._language_combo()
        language_layout.addWidget(self.use_language)
        self.use_model_status = QLabel()
        self.use_model_status.setWordWrap(True)
        self.use_model_status.setObjectName("modelStatus")
        language_layout.addWidget(self.use_model_status)
        layout.addWidget(language_card)

        vocabulary_card, vocabulary_layout = self._section_card(
            "Supported vocabulary",
            "The selected model can return only these four signs.",
        )
        vocabulary_grid = QGridLayout()
        vocabulary_grid.setHorizontalSpacing(10)
        vocabulary_grid.setVerticalSpacing(8)
        self.supported_sign_labels: list[QLabel] = []
        sign_count = max(len(pack.signs) for pack in self.vocabulary.packs.values())
        for index in range(sign_count):
            badge = QLabel("—")
            badge.setObjectName("signBadge")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setMinimumHeight(38)
            self.supported_sign_labels.append(badge)
            vocabulary_grid.addWidget(badge, index // 2, index % 2)
        vocabulary_layout.addLayout(vocabulary_grid)

        result_card = QFrame()
        result_card.setObjectName("resultCard")
        result_layout = QVBoxLayout(result_card)
        result_layout.setContentsMargins(18, 16, 18, 18)
        result_layout.setSpacing(8)
        result_title = QLabel("Latest result")
        result_title.setObjectName("muted")
        self.result_label = QLabel("—")
        self.result_label.setObjectName("result")
        self.result_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_label.setWordWrap(True)
        self.result_label.setMinimumHeight(50)
        self.confidence_label = QLabel("No prediction yet")
        self.confidence_label.setObjectName("muted")
        self.confidence_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.confidence_bar = QProgressBar()
        self.confidence_bar.setRange(0, 100)
        self.confidence_bar.setValue(0)
        result_layout.addWidget(result_title)
        result_layout.addWidget(self.result_label)
        result_layout.addWidget(self.confidence_label)
        result_layout.addWidget(self.confidence_bar)

        self.candidate_prompt = QLabel("Choose the intended sign:")
        self.candidate_prompt.setObjectName("muted")
        self.candidate_prompt.hide()
        result_layout.addWidget(self.candidate_prompt)
        candidate_row = QHBoxLayout()
        candidate_row.setSpacing(10)
        self.candidate_buttons = [QPushButton(), QPushButton()]
        for button in self.candidate_buttons:
            button.clicked.connect(self._commit_candidate)
            button.hide()
            candidate_row.addWidget(button)
        result_layout.addLayout(candidate_row)
        layout.addWidget(result_card)

        self.capture_use_button = QPushButton("Start recognition")
        self.capture_use_button.setObjectName("primary")
        self.capture_use_button.setMinimumHeight(54)
        result_layout.addWidget(self.capture_use_button)

        self.auto_speak_checkbox = QCheckBox(
            "Speak automatically after a confident result"
        )
        self.auto_speak_checkbox.setChecked(False)
        self.auto_speak_checkbox.setToolTip(
            "Leave this off during testing. Press Speak result after checking the text."
        )
        layout.addWidget(self.auto_speak_checkbox)
        layout.addWidget(vocabulary_card)

        history_card, history_layout = self._section_card(
            "Session history",
            "This is a temporary list of isolated results, not a translated sentence.",
        )
        self.history_list = QListWidget()
        self.history_list.setMinimumHeight(105)
        self.history_list.setMaximumHeight(150)
        history_layout.addWidget(self.history_list)
        history_buttons = QHBoxLayout()
        history_buttons.setSpacing(8)
        self.undo_button = QPushButton("Undo")
        self.clear_button = QPushButton("Clear")
        self.replay_button = QPushButton("Speak result")
        history_buttons.addWidget(self.replay_button, 2)
        history_buttons.addWidget(self.undo_button, 1)
        history_buttons.addWidget(self.clear_button, 1)
        history_layout.addLayout(history_buttons)
        self.voice_status = QLabel("Voice ready")
        self.voice_status.setObjectName("muted")
        history_layout.addWidget(self.voice_status)
        layout.addWidget(history_card)
        layout.addStretch()
        return tab

    def _build_assistance_tab(self) -> QWidget:
        tab, layout = self._scroll_page()

        notice = QLabel(
            "This is a controlled hotel-service pilot. It understands only supported, confirmed requests. Local tasks work now and staff notification is optional; reservation, room-key and interpreter services are not connected."
        )
        notice.setWordWrap(True)
        notice.setObjectName("warning")
        layout.addWidget(notice)

        language_card, language_layout = self._section_card(
            "1. Recognize the request",
            "Choose the sign language. The camera suggests a sign, but nothing is spoken until you confirm it.",
        )
        self.assist_language = self._language_combo()
        language_layout.addWidget(self.assist_language)
        self.assist_model_status = QLabel()
        self.assist_model_status.setWordWrap(True)
        self.assist_model_status.setObjectName("modelStatus")
        language_layout.addWidget(self.assist_model_status)
        layout.addWidget(language_card)

        result_card = QFrame()
        result_card.setObjectName("resultCard")
        result_layout = QVBoxLayout(result_card)
        result_layout.setContentsMargins(18, 16, 18, 18)
        result_layout.setSpacing(9)
        self.assist_step_label = QLabel("Step 1 of 5 — record one supported sign")
        self.assist_step_label.setObjectName("sectionTitle")
        result_layout.addWidget(self.assist_step_label)
        self.assist_feedback_label = QLabel("Ready for a new request")
        self.assist_feedback_label.setWordWrap(True)
        self.assist_feedback_label.setObjectName("muted")
        result_layout.addWidget(self.assist_feedback_label)
        self.assist_result_label = QLabel("—")
        self.assist_result_label.setObjectName("result")
        self.assist_result_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.assist_result_label.setWordWrap(True)
        self.assist_result_label.setMinimumHeight(50)
        result_layout.addWidget(self.assist_result_label)
        self.assist_confidence_label = QLabel("No prediction yet")
        self.assist_confidence_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.assist_confidence_label.setObjectName("muted")
        result_layout.addWidget(self.assist_confidence_label)
        self.assist_confidence_bar = QProgressBar()
        self.assist_confidence_bar.setRange(0, 100)
        self.assist_confidence_bar.setValue(0)
        result_layout.addWidget(self.assist_confidence_bar)
        self.assist_capture_button = QPushButton("Record a request sign")
        self.assist_capture_button.setObjectName("primary")
        self.assist_capture_button.setMinimumHeight(52)
        result_layout.addWidget(self.assist_capture_button)
        confirmation_row = QHBoxLayout()
        confirmation_row.setSpacing(8)
        self.assist_confirm_sign_button = QPushButton("Yes, this sign is correct")
        self.assist_confirm_sign_button.setObjectName("primary")
        self.assist_retry_button = QPushButton("No, try again")
        confirmation_row.addWidget(self.assist_confirm_sign_button, 2)
        confirmation_row.addWidget(self.assist_retry_button, 1)
        result_layout.addLayout(confirmation_row)
        layout.addWidget(result_card)

        correction_card, correction_layout = self._section_card(
            "Correction fallback",
            "If the camera is unsure or wrong, choose the intended supported sign. You must still confirm it.",
        )
        correction_row = QHBoxLayout()
        correction_row.setSpacing(8)
        self.assist_manual_sign = QComboBox()
        correction_row.addWidget(self.assist_manual_sign, 2)
        self.assist_use_manual_button = QPushButton("Use selected sign")
        correction_row.addWidget(self.assist_use_manual_button, 1)
        correction_layout.addLayout(correction_row)
        layout.addWidget(correction_card)

        self.assist_followup_card, followup_layout = self._section_card(
            "2. What hotel help does the guest need?",
            "Choose one supported goal. These are accessible confirmation buttons, not signs guessed by the camera.",
        )
        self.assist_followup_buttons = [QPushButton() for _ in range(4)]
        followup_grid = QGridLayout()
        followup_grid.setHorizontalSpacing(8)
        followup_grid.setVerticalSpacing(8)
        for index, button in enumerate(self.assist_followup_buttons):
            button.setMinimumHeight(44)
            button.clicked.connect(self._choose_assistance_request)
            followup_grid.addWidget(button, index // 2, index % 2)
        followup_layout.addLayout(followup_grid)
        layout.addWidget(self.assist_followup_card)

        self.assist_request_card, request_layout = self._section_card(
            "3. Confirm the complete request",
            "Read this sentence before SignBridge shows and speaks it to staff.",
        )
        self.assist_request_preview = QLabel("—")
        self.assist_request_preview.setObjectName("result")
        self.assist_request_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.assist_request_preview.setWordWrap(True)
        self.assist_request_preview.setMinimumHeight(64)
        request_layout.addWidget(self.assist_request_preview)
        request_buttons = QHBoxLayout()
        request_buttons.setSpacing(8)
        self.assist_send_button = QPushButton("Confirm and show to staff")
        self.assist_send_button.setObjectName("primary")
        self.assist_change_button = QPushButton("Change choice")
        request_buttons.addWidget(self.assist_send_button, 2)
        request_buttons.addWidget(self.assist_change_button, 1)
        request_layout.addLayout(request_buttons)
        layout.addWidget(self.assist_request_card)

        self.assist_action_card, action_layout = self._section_card(
            "4. Agent progress",
            "The agent follows a visible, limited plan. It never changes a reservation, verifies identity or issues a room key.",
        )
        self.assist_action_status = QLabel("No action yet")
        self.assist_action_status.setObjectName("success")
        self.assist_action_status.setWordWrap(True)
        action_layout.addWidget(self.assist_action_status)
        self.assist_action_title = QLabel("—")
        self.assist_action_title.setObjectName("sectionTitle")
        self.assist_action_title.setWordWrap(True)
        action_layout.addWidget(self.assist_action_title)
        self.assist_action_message = QLabel("—")
        self.assist_action_message.setWordWrap(True)
        action_layout.addWidget(self.assist_action_message)
        self.assist_agent_progress = QLabel("No plan running")
        self.assist_agent_progress.setWordWrap(True)
        self.assist_agent_progress.setObjectName("modelStatus")
        action_layout.addWidget(self.assist_agent_progress)
        self.assist_visitor_prompt = QLabel("Waiting for hotel staff")
        self.assist_visitor_prompt.setWordWrap(True)
        self.assist_visitor_prompt.setObjectName("sectionTitle")
        action_layout.addWidget(self.assist_visitor_prompt)
        visitor_buttons = QHBoxLayout()
        visitor_buttons.setSpacing(8)
        self.assist_resolved_button = QPushButton("Yes, my request is resolved")
        self.assist_resolved_button.setObjectName("primary")
        self.assist_needs_help_button = QPushButton("No, I still need help")
        visitor_buttons.addWidget(self.assist_resolved_button, 1)
        visitor_buttons.addWidget(self.assist_needs_help_button, 1)
        action_layout.addLayout(visitor_buttons)
        self.assist_next_check_button = QPushButton("Review next delivered request")
        action_layout.addWidget(self.assist_next_check_button)
        self.assist_action_safety = QLabel(
            "Tasks are saved locally. If the Staff desk webhook is enabled, a new confirmed task also sends one staff notification. Success is counted only after the guest confirms the outcome."
        )
        self.assist_action_safety.setObjectName("warning")
        self.assist_action_safety.setWordWrap(True)
        action_layout.addWidget(self.assist_action_safety)
        layout.addWidget(self.assist_action_card)

        self.assist_conversation_card, conversation_layout = self._section_card(
            "5. Continue the conversation",
            "Staff can type a short reply. The agent keeps this session in memory so the person can sign again or ask to see the reply again.",
        )
        self.assist_conversation_list = QListWidget()
        self.assist_conversation_list.setMinimumHeight(110)
        self.assist_conversation_list.setMaximumHeight(180)
        conversation_layout.addWidget(self.assist_conversation_list)
        reply_row = QHBoxLayout()
        reply_row.setSpacing(8)
        self.assist_staff_reply = QLineEdit()
        self.assist_staff_reply.setPlaceholderText("Staff types a short reply here")
        self.assist_staff_reply.setClearButtonEnabled(True)
        self.assist_staff_reply.setMaxLength(240)
        reply_row.addWidget(self.assist_staff_reply, 2)
        self.assist_add_reply_button = QPushButton("Show reply")
        reply_row.addWidget(self.assist_add_reply_button, 1)
        conversation_layout.addLayout(reply_row)
        session_buttons = QHBoxLayout()
        session_buttons.setSpacing(8)
        self.assist_speak_again_button = QPushButton("Speak request again")
        self.assist_continue_button = QPushButton("Continue with another sign")
        self.assist_continue_button.setObjectName("primary")
        session_buttons.addWidget(self.assist_speak_again_button, 1)
        session_buttons.addWidget(self.assist_continue_button, 1)
        conversation_layout.addLayout(session_buttons)
        self.assist_complete_button = QPushButton("End and clear signer session")
        self.assist_complete_button.setObjectName("danger")
        conversation_layout.addWidget(self.assist_complete_button)
        self.assist_voice_status = QLabel("Voice ready")
        self.assist_voice_status.setObjectName("muted")
        conversation_layout.addWidget(self.assist_voice_status)
        layout.addWidget(self.assist_conversation_card)

        layout.addStretch()
        return tab

    def _build_evaluation_tab(self) -> QWidget:
        tab, layout = self._scroll_page()

        notice = QLabel(
            "Use only people who were never recorded for training. Final-test results never become training data."
        )
        notice.setWordWrap(True)
        notice.setObjectName("warning")
        layout.addWidget(notice)

        setup_card, setup_layout = self._section_card(
            "1. Prepare one test attempt",
            "Tell the app what the untouched tester is expected to perform.",
        )
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("Language"), 0, 0)
        self.eval_language = self._language_combo()
        grid.addWidget(self.eval_language, 0, 1)
        grid.addWidget(QLabel("Tester ID"), 1, 0)
        self.eval_person_id = QLineEdit()
        self.eval_person_id.setPlaceholderText("Example: final-01")
        grid.addWidget(self.eval_person_id, 1, 1)
        grid.addWidget(QLabel("Expected sign"), 2, 0)
        self.eval_expected_sign = QComboBox()
        grid.addWidget(self.eval_expected_sign, 2, 1)
        grid.addWidget(QLabel("Test condition"), 3, 0)
        self.eval_condition = QComboBox()
        self.eval_condition.addItems(
            (
                "Normal indoor",
                "Dim lighting",
                "Bright background",
                "Cluttered background",
                "Different distance",
            )
        )
        grid.addWidget(self.eval_condition, 3, 1)
        grid.setColumnStretch(1, 1)
        setup_layout.addLayout(grid)
        self.evaluation_consent_checkbox = QCheckBox(
            "Permission confirmed for this person or clip"
        )
        setup_layout.addWidget(self.evaluation_consent_checkbox)
        layout.addWidget(setup_card)

        self.record_evaluation_button = QPushButton("Record attempt")
        self.record_evaluation_button.setToolTip("Record one live final-test attempt")
        self.record_evaluation_button.setObjectName("primary")
        self.record_evaluation_button.setMinimumHeight(52)
        self.import_evaluation_video_button = QPushButton("Import test video")
        self.import_evaluation_video_button.setToolTip("Test one untouched sign clip without adding it to training")
        self.import_evaluation_video_button.setMinimumHeight(52)
        test_actions = QHBoxLayout()
        test_actions.addWidget(self.record_evaluation_button, 1)
        test_actions.addWidget(self.import_evaluation_video_button, 1)
        layout.addLayout(test_actions)
        video_help = QLabel(
            "Choose one short clip of the expected sign, from someone never used for training. "
            "Only the test result is saved; the clip is not copied or added to training. "
            "Use the same Tester ID for the same person every time."
        )
        video_help.setWordWrap(True)
        video_help.setObjectName("muted")
        layout.addWidget(video_help)

        result_card, result_layout = self._section_card("Latest attempt")
        self.evaluation_result = QLabel("No final-test attempt yet")
        self.evaluation_result.setWordWrap(True)
        self.evaluation_result.setObjectName("muted")
        self.evaluation_result.setMinimumHeight(38)
        result_layout.addWidget(self.evaluation_result)
        layout.addWidget(result_card)

        score_card, score_layout = self._section_card(
            "2. Current-model results",
            "A score appears only from attempts made with this exact trained model.",
        )
        self.evaluation_table = QTableWidget(0, 3)
        self.evaluation_table.setHorizontalHeaderLabels(("Expected", "Attempts", "Correct"))
        self.evaluation_table.verticalHeader().setVisible(False)
        self.evaluation_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.evaluation_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.evaluation_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.evaluation_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.evaluation_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.evaluation_table.setMinimumHeight(220)
        self.evaluation_table.setMaximumHeight(260)
        score_layout.addWidget(self.evaluation_table)

        self.evaluation_summary = QLabel()
        self.evaluation_summary.setWordWrap(True)
        self.evaluation_summary.setObjectName("muted")
        score_layout.addWidget(self.evaluation_summary)
        layout.addWidget(score_card)
        layout.addStretch()
        return tab

    def _build_training_tab(self) -> QWidget:
        tab, layout = self._scroll_page()

        notice = QLabel(
            "ASL first: validate each exact sign with a fluent ASL signer before collecting many examples. The app stores landmarks, not camera video."
        )
        notice.setWordWrap(True)
        notice.setObjectName("warning")
        layout.addWidget(notice)

        setup_card, setup_layout = self._section_card(
            "1. Choose the training example",
            "Keep one consistent Person ID for the same person across every sign.",
        )
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("Language"), 0, 0)
        self.train_language = self._language_combo()
        grid.addWidget(self.train_language, 0, 1)
        grid.addWidget(QLabel("Person ID"), 1, 0)
        self.person_id = QLineEdit()
        self.person_id.setPlaceholderText("Example: yusuf or tester-02")
        grid.addWidget(self.person_id, 1, 1)
        grid.addWidget(QLabel("Sign to record"), 2, 0)
        self.train_sign = QComboBox()
        grid.addWidget(self.train_sign, 2, 1)
        grid.setColumnStretch(1, 1)
        setup_layout.addLayout(grid)
        self.training_consent_checkbox = QCheckBox(
            "I confirm this person agreed to local landmark training data being saved."
        )
        self.training_consent_checkbox.setChecked(False)
        setup_layout.addWidget(self.training_consent_checkbox)
        self.reference_link = QLabel()
        self.reference_link.setOpenExternalLinks(True)
        self.reference_link.setWordWrap(True)
        self.reference_link.setObjectName("muted")
        setup_layout.addWidget(self.reference_link)
        layout.addWidget(setup_card)

        review_card, review_layout = self._section_card(
            "2. Confirm the sign form",
            "Record who checked the exact movement before marking it reviewed.",
        )
        self.validator_name = QLineEdit()
        self.validator_name.setPlaceholderText("Fluent signer / interpreter name")
        review_layout.addWidget(self.validator_name)
        self.mark_reviewed_button = QPushButton("Mark selected sign reviewed")
        review_layout.addWidget(self.mark_reviewed_button)
        layout.addWidget(review_card)

        button_row = QHBoxLayout()
        button_row.setSpacing(10)
        self.record_training_button = QPushButton("Record training sample")
        self.record_training_button.setObjectName("primary")
        self.record_training_button.setMinimumHeight(52)
        self.import_training_video_button = QPushButton("Import short video")
        self.import_training_video_button.setToolTip(
            "Import one 2–5 second clip containing only the selected sign"
        )
        self.delete_last_button = QPushButton("Remove last sample")
        self.delete_last_button.setObjectName("danger")
        button_row.addWidget(self.record_training_button, 2)
        button_row.addWidget(self.import_training_video_button, 1)
        button_row.addWidget(self.delete_last_button, 1)
        layout.addLayout(button_row)

        dataset_card, dataset_layout = self._section_card(
            "Optional: licensed ASL dataset",
            "Import up to 30 original PopSign TRAIN clips for one sign folder. This supports Hello, Help and Water only; it does not supply Again or OTHER / NO SIGN.",
        )
        self.import_popsign_button = QPushButton(
            "Import a PopSign training folder"
        )
        self.import_popsign_button.setToolTip(
            "Use an extracted original PopSign v2.1 train/hello, train/help or train/water folder"
        )
        dataset_layout.addWidget(self.import_popsign_button)
        dataset_note = QLabel(
            'Source: <a href="https://signdata.cc.gatech.edu/view/datasets/popsign_v2_1/index.html">Georgia Tech PopSign ASL v2.1</a> • CC BY 4.0 • raw videos are not copied'
        )
        dataset_note.setObjectName("muted")
        dataset_note.setWordWrap(True)
        dataset_note.setOpenExternalLinks(True)
        dataset_layout.addWidget(dataset_note)
        layout.addWidget(dataset_card)

        progress_card, progress_layout = self._section_card(
            "3. Collection progress",
            f"Personalized demo: {PERSONAL_DEMO_SAMPLES_PER_CLASS}–30 per class. "
            f"Stronger multi-person target: {RECOMMENDED_SAMPLES_PER_CLASS} total per class.",
        )
        self.training_table = QTableWidget(0, 3)
        self.training_table.setHorizontalHeaderLabels(("Sign", "Samples", "Form review"))
        self.training_table.verticalHeader().setVisible(False)
        self.training_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.training_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.training_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.training_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.training_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.training_table.setMinimumHeight(270)
        self.training_table.setMaximumHeight(320)
        progress_layout.addWidget(self.training_table)
        self.training_status = QLabel()
        self.training_status.setWordWrap(True)
        self.training_status.setObjectName("muted")
        progress_layout.addWidget(self.training_status)
        layout.addWidget(progress_card)

        model_card, model_layout = self._section_card(
            "4. Build the recognition model",
            "Retrain after adding or removing examples.",
        )
        self.train_model_button = QPushButton("Train or update this language model")
        self.train_model_button.setMinimumHeight(46)
        model_layout.addWidget(self.train_model_button)
        layout.addWidget(model_card)

        privacy_card, privacy_layout = self._section_card(
            "Privacy: delete a participant",
            "Permanently removes this Person ID from training and final-test records. Any trained language model containing that person's examples is also removed and must be retrained.",
        )
        self.privacy_person_id = QLineEdit()
        self.privacy_person_id.setPlaceholderText("Person ID to permanently delete")
        self.privacy_delete_person_button = QPushButton(
            "Delete this participant's local data"
        )
        self.privacy_delete_person_button.setObjectName("danger")
        privacy_layout.addWidget(self.privacy_person_id)
        privacy_layout.addWidget(self.privacy_delete_person_button)
        layout.addWidget(privacy_card)
        layout.addStretch()
        return tab

    def _build_staff_tab(self) -> QWidget:
        tab, layout = self._scroll_page()

        notice = QLabel(
            "Staff desk stores request type, status and reply locally. It does not store sign video. Webhook delivery is off until you configure and enable it."
        )
        notice.setWordWrap(True)
        notice.setObjectName("warning")
        layout.addWidget(notice)

        queue_card, queue_layout = self._section_card(
            "Reception task queue",
            "Select a task, accept it, reply to the person and mark it complete.",
        )
        self.staff_summary = QLabel("No tasks yet")
        self.staff_summary.setWordWrap(True)
        self.staff_summary.setObjectName("modelStatus")
        queue_layout.addWidget(self.staff_summary)
        self.staff_task_table = QTableWidget(0, 4)
        self.staff_task_table.setHorizontalHeaderLabels(
            ("Task", "Request", "Status", "Delivery")
        )
        self.staff_task_table.verticalHeader().setVisible(False)
        self.staff_task_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.staff_task_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.staff_task_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.staff_task_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.staff_task_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.staff_task_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        self.staff_task_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.staff_task_table.setMinimumHeight(230)
        self.staff_task_table.setMaximumHeight(320)
        queue_layout.addWidget(self.staff_task_table)
        queue_filter_row = QHBoxLayout()
        queue_filter_row.setSpacing(8)
        self.staff_show_completed = QCheckBox("Show completed")
        self.staff_refresh_button = QPushButton("Refresh")
        self.staff_accept_button = QPushButton("Accept selected")
        self.staff_complete_button = QPushButton("Mark service delivered")
        self.staff_wrong_action_button = QPushButton("Mark wrong action")
        self.staff_wrong_action_button.setObjectName("danger")
        self.staff_cancel_button = QPushButton("Cancel selected")
        queue_filter_row.addWidget(self.staff_show_completed)
        queue_filter_row.addStretch()
        queue_filter_row.addWidget(self.staff_refresh_button)
        queue_layout.addLayout(queue_filter_row)
        queue_action_row = QHBoxLayout()
        queue_action_row.setSpacing(8)
        queue_action_row.addWidget(self.staff_accept_button, 1)
        queue_action_row.addWidget(self.staff_complete_button, 1)
        queue_layout.addLayout(queue_action_row)
        queue_outcome_row = QHBoxLayout()
        queue_outcome_row.setSpacing(8)
        queue_outcome_row.addWidget(self.staff_wrong_action_button, 1)
        queue_outcome_row.addWidget(self.staff_cancel_button, 1)
        queue_layout.addLayout(queue_outcome_row)
        layout.addWidget(queue_card)

        evidence_card, evidence_layout = self._section_card(
            "Competition evidence",
            "Outcome labels are entered by staff. The report contains aggregate numbers only—no replies, video or participant IDs.",
        )
        self.staff_evidence_summary = QLabel("No reviewed tasks yet")
        self.staff_evidence_summary.setWordWrap(True)
        self.staff_evidence_summary.setObjectName("modelStatus")
        evidence_layout.addWidget(self.staff_evidence_summary)
        self.staff_export_evidence_button = QPushButton(
            "Export privacy-safe evidence report"
        )
        evidence_layout.addWidget(self.staff_export_evidence_button)
        layout.addWidget(evidence_card)

        reply_card, reply_layout = self._section_card(
            "Reply to the selected task",
            "If this task belongs to the open signer session, the reply also appears there immediately.",
        )
        self.staff_quick_reply = QComboBox()
        self.staff_quick_reply.addItem("Choose an optional quick reply", None)
        self.staff_quick_reply.addItem(
            "I will help you now",
            {"asl": "I will help you now.", "emirati": "سأساعدك الآن."},
        )
        self.staff_quick_reply.addItem(
            "Please wait here",
            {"asl": "Please wait here.", "emirati": "من فضلك انتظر هنا."},
        )
        self.staff_quick_reply.addItem(
            "Please follow me",
            {"asl": "Please follow me.", "emirati": "من فضلك اتبعني."},
        )
        reply_layout.addWidget(self.staff_quick_reply)
        reply_row = QHBoxLayout()
        reply_row.setSpacing(8)
        self.staff_reply_text = QLineEdit()
        self.staff_reply_text.setPlaceholderText("Type a short reply for the signer")
        self.staff_reply_text.setMaxLength(500)
        self.staff_reply_button = QPushButton("Save and show reply")
        self.staff_reply_button.setObjectName("primary")
        reply_row.addWidget(self.staff_reply_text, 2)
        reply_row.addWidget(self.staff_reply_button, 1)
        reply_layout.addLayout(reply_row)
        self.staff_action_status = QLabel("Select a task first")
        self.staff_action_status.setWordWrap(True)
        self.staff_action_status.setObjectName("muted")
        reply_layout.addWidget(self.staff_action_status)
        layout.addWidget(reply_card)

        connection_card, connection_layout = self._section_card(
            "Optional real staff notification",
            "Paste an HTTPS Slack, Teams workflow or compatible webhook URL. Confirmed local tasks will then be sent to that service.",
        )
        self.staff_webhook_enabled = QCheckBox("Send new confirmed tasks to this webhook")
        self.staff_webhook_enabled.setChecked(
            self.agent_settings_store.settings.enabled
        )
        connection_layout.addWidget(self.staff_webhook_enabled)
        self.staff_webhook_url = QLineEdit()
        self.staff_webhook_url.setPlaceholderText("https://…")
        self.staff_webhook_url.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.staff_webhook_url.setText(self.agent_settings_store.settings.url)
        connection_layout.addWidget(self.staff_webhook_url)
        connection_buttons = QHBoxLayout()
        connection_buttons.setSpacing(8)
        self.staff_save_webhook_button = QPushButton("Save connection")
        self.staff_test_webhook_button = QPushButton("Send safe test")
        connection_buttons.addWidget(self.staff_save_webhook_button)
        connection_buttons.addWidget(self.staff_test_webhook_button)
        connection_layout.addLayout(connection_buttons)
        self.staff_forget_webhook_button = QPushButton("Forget saved webhook URL")
        self.staff_forget_webhook_button.setObjectName("danger")
        connection_layout.addWidget(self.staff_forget_webhook_button)
        self.staff_webhook_status = QLabel(
            "Connection disabled" if not self.agent_settings_store.settings.enabled else "Connection enabled"
        )
        self.staff_webhook_status.setWordWrap(True)
        self.staff_webhook_status.setObjectName("muted")
        connection_layout.addWidget(self.staff_webhook_status)
        layout.addWidget(connection_card)

        history_card, history_layout = self._section_card(
            "Privacy: clear service history",
            "Permanently deletes every local task, status and staff reply. It does not delete training samples.",
        )
        self.staff_clear_history_button = QPushButton(
            "Delete all local task history"
        )
        self.staff_clear_history_button.setObjectName("danger")
        history_layout.addWidget(self.staff_clear_history_button)
        layout.addWidget(history_card)

        layout.addStretch()
        return tab

    def _build_control_tab(self) -> QWidget:
        tab, layout = self._scroll_page()

        notice = QLabel(
            "Computer control uses generic hand gestures. They are shortcuts, not ASL or Emirati signs."
        )
        notice.setWordWrap(True)
        notice.setObjectName("warning")
        layout.addWidget(notice)

        safety_card, safety_layout = self._section_card(
            "1. Turn control on safely",
            "Control starts OFF. Turn it on, then hold an open palm for 1.5 seconds. Leaving this tab stops it.",
        )
        self.control_enable_button = QPushButton("Turn computer control on")
        self.control_enable_button.setObjectName("primary")
        self.control_enable_button.setMinimumHeight(52)
        self.control_enable_button.setEnabled(self.computer_controller.is_supported)
        safety_layout.addWidget(self.control_enable_button)
        self.control_arm_status = QLabel(
            "OFF — gestures can be seen, but they cannot control the computer."
        )
        self.control_arm_status.setWordWrap(True)
        self.control_arm_status.setObjectName("modelStatus")
        safety_layout.addWidget(self.control_arm_status)
        layout.addWidget(safety_card)

        mode_card, mode_layout = self._section_card(
            "2. Choose what the hand controls"
        )
        self.control_mode = QComboBox()
        self.control_mode.addItem("Volume and slides", "media")
        self.control_mode.addItem("Mouse pointer and click", "mouse")
        mode_layout.addWidget(self.control_mode)
        self.control_mode_help = QLabel()
        self.control_mode_help.setWordWrap(True)
        self.control_mode_help.setObjectName("sectionHint")
        mode_layout.addWidget(self.control_mode_help)
        layout.addWidget(mode_card)

        tracking_card, tracking_layout = self._section_card(
            "3. Live gesture tracking",
            "The result is steadied across seven camera frames to reduce accidental actions.",
        )
        self.control_detected = QLabel("No hand gesture yet")
        self.control_detected.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.control_detected.setObjectName("sectionTitle")
        tracking_layout.addWidget(self.control_detected)
        self.control_confidence = QProgressBar()
        self.control_confidence.setRange(0, 100)
        self.control_confidence.setValue(0)
        tracking_layout.addWidget(self.control_confidence)
        layout.addWidget(tracking_card)

        history_card, history_layout = self._section_card(
            "Recent control actions",
            "Only actions actually sent to Windows appear here.",
        )
        self.control_history = QListWidget()
        self.control_history.setMinimumHeight(105)
        self.control_history.setMaximumHeight(150)
        history_layout.addWidget(self.control_history)
        layout.addWidget(history_card)
        layout.addStretch()
        self._refresh_control_mode_help()
        return tab

    def _connect_events(self) -> None:
        self.camera_worker.frame_ready.connect(self._on_frame)
        self.camera_worker.camera_status.connect(self._on_camera_status)
        self.camera_worker.performance_status.connect(self._on_camera_performance)
        self.camera_worker.gesture_ready.connect(self._on_control_gesture)
        self.camera_worker.capture_state.connect(self._on_capture_state)
        self.camera_worker.sequence_ready.connect(self._on_sequence_ready)
        self.camera_worker.capture_failed.connect(self._on_capture_failed)
        self.camera_worker.finished.connect(self._on_camera_finished)
        self.recognition_timer.timeout.connect(self._check_use_recognition)
        self.speech.status_changed.connect(self.voice_status.setText)
        self.speech.status_changed.connect(self.assist_voice_status.setText)

        self.use_language.currentIndexChanged.connect(self._refresh_use_tab)
        self.assist_language.currentIndexChanged.connect(
            self._on_assistance_language_changed
        )
        self.train_language.currentIndexChanged.connect(self._refresh_training_tab)
        self.eval_language.currentIndexChanged.connect(self._refresh_evaluation_tab)
        self.train_sign.currentIndexChanged.connect(self._refresh_training_status)
        self.person_id.textChanged.connect(
            lambda _text: self.training_consent_checkbox.setChecked(False)
        )
        self.eval_person_id.textChanged.connect(
            lambda _text: self.evaluation_consent_checkbox.setChecked(False)
        )
        self.capture_use_button.clicked.connect(self._capture_for_use)
        self.assist_capture_button.clicked.connect(self._capture_for_assistance)
        self.assist_confirm_sign_button.clicked.connect(self._confirm_assistance_sign)
        self.assist_retry_button.clicked.connect(self._reject_assistance_sign)
        self.assist_use_manual_button.clicked.connect(self._use_manual_assistance_sign)
        self.assist_send_button.clicked.connect(self._send_assistance_request)
        self.assist_change_button.clicked.connect(self._change_assistance_request)
        self.assist_add_reply_button.clicked.connect(self._add_assistance_reply)
        self.assist_speak_again_button.clicked.connect(
            self._speak_assistance_request_again
        )
        self.assist_continue_button.clicked.connect(
            self._continue_assistance_session
        )
        self.assist_complete_button.clicked.connect(self._complete_assistance_session)
        self.assist_resolved_button.clicked.connect(self._visitor_request_resolved)
        self.assist_next_check_button.clicked.connect(self._review_next_guest_request)
        self.assist_needs_help_button.clicked.connect(
            self._visitor_still_needs_help
        )
        self.assist_staff_reply.returnPressed.connect(self._add_assistance_reply)
        self.staff_task_table.itemSelectionChanged.connect(
            self._refresh_staff_selection
        )
        self.staff_show_completed.stateChanged.connect(self._refresh_staff_tab)
        self.staff_refresh_button.clicked.connect(self._refresh_staff_tab)
        self.staff_accept_button.clicked.connect(self._accept_staff_task)
        self.staff_complete_button.clicked.connect(self._complete_staff_task)
        self.staff_wrong_action_button.clicked.connect(
            self._mark_staff_task_wrong
        )
        self.staff_cancel_button.clicked.connect(self._cancel_staff_task)
        self.staff_export_evidence_button.clicked.connect(
            self._export_staff_evidence
        )
        self.staff_quick_reply.currentIndexChanged.connect(
            self._apply_staff_quick_reply
        )
        self.staff_reply_button.clicked.connect(self._reply_to_staff_task)
        self.staff_reply_text.returnPressed.connect(self._reply_to_staff_task)
        self.staff_save_webhook_button.clicked.connect(
            self._save_webhook_settings
        )
        self.staff_test_webhook_button.clicked.connect(self._test_webhook)
        self.staff_forget_webhook_button.clicked.connect(
            self._forget_webhook
        )
        self.staff_clear_history_button.clicked.connect(
            self._clear_staff_history
        )
        self.record_training_button.clicked.connect(self._capture_training_sample)
        self.import_training_video_button.clicked.connect(
            self._import_training_video
        )
        self.import_popsign_button.clicked.connect(self._import_popsign_folder)
        self.record_evaluation_button.clicked.connect(self._capture_evaluation_sample)
        self.import_evaluation_video_button.clicked.connect(self._import_evaluation_video)
        self.delete_last_button.clicked.connect(self._remove_last_sample)
        self.train_model_button.clicked.connect(self._train_model)
        self.mark_reviewed_button.clicked.connect(self._mark_sign_reviewed)
        self.privacy_delete_person_button.clicked.connect(
            self._delete_participant_data
        )
        self.undo_button.clicked.connect(self._undo_history)
        self.clear_button.clicked.connect(self._clear_history)
        self.replay_button.clicked.connect(self._speak_current_result)
        self.fullscreen_button.clicked.connect(self._toggle_full_screen)
        self.demo_mode_button.clicked.connect(self._toggle_demo_mode)
        self.reset_layout_button.clicked.connect(self._reset_layout)
        self.restart_camera_button.clicked.connect(self._restart_camera)
        self.control_enable_button.clicked.connect(self._toggle_computer_control)
        self.control_mode.currentIndexChanged.connect(self._on_control_mode_changed)
        self.tabs.currentChanged.connect(self._on_tab_changed)

    def _toggle_full_screen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        self._update_responsive_labels()

    def _toggle_demo_mode(self) -> None:
        self.demo_mode_enabled = not self.demo_mode_enabled
        if self.control_enabled:
            self._disable_computer_control("Competition demo mode stopped it.")
        self.tabs.setCurrentIndex(self.assistance_tab_index)
        setup_indexes = (
            self.recognize_tab_index,
            self.training_tab_index,
            self.evaluation_tab_index,
            self.control_tab_index,
        )
        for index in setup_indexes:
            self.tabs.setTabVisible(index, not self.demo_mode_enabled)
        self.tabs.setTabVisible(self.assistance_tab_index, True)
        self.tabs.setTabVisible(self.staff_tab_index, True)
        if self.demo_mode_enabled:
            asl_index = self.assist_language.findData("asl")
            if asl_index >= 0:
                self.assist_language.setCurrentIndex(asl_index)
        language = self._combo_language(self.assist_language)
        self._clear_assistance_actions()
        self.assistance_session.reset(language)
        self._reset_assistance_evidence()
        self.assistance_result_text = "—"
        self.assistance_result_confidence = None
        self._populate_assistance_signs()
        if self.demo_mode_enabled:
            self.assistance_feedback = (
                "ASL hotel demo ready. Sign Help or choose it manually, then select a request."
            )
            self.scope_label.setText(
                "ASL-first hotel pilot: Help can create only a check-in-assistance, hotel-service or interpreter task after confirmation. This is not full sign-language translation."
            )
            self.demo_mode_button.setObjectName("primary")
        else:
            self.assistance_feedback = "Setup tools restored. Ready for a new request."
            self.scope_label.setText(
                "Current phase: ASL signs → English text and speech. Emirati signs are saved for later after ASL feedback. The agent runs limited hotel-service actions — not full sign-language translation."
            )
            self.demo_mode_button.setObjectName("")
        self.demo_mode_button.style().unpolish(self.demo_mode_button)
        self.demo_mode_button.style().polish(self.demo_mode_button)
        self._update_responsive_labels()
        self._refresh_assistance_tab()

    def _reset_layout(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        screen = self.screen().availableGeometry()
        width = min(1540, max(960, screen.width() - 80))
        height = min(900, max(640, screen.height() - 80))
        self.resize(width, height)
        self.move(
            screen.x() + (screen.width() - width) // 2,
            screen.y() + (screen.height() - height) // 2,
        )
        self.main_splitter.setSizes((int(width * 0.57), int(width * 0.43)))
        self._update_responsive_labels()

    def _apply_initial_splitter_sizes(self) -> None:
        total = max(1, self.main_splitter.width())
        self.main_splitter.setSizes((int(total * 0.55), int(total * 0.45)))
        self._update_responsive_labels()

    def _update_responsive_labels(self) -> None:
        tabs_width = self.tabs.width()
        compact = self.width() < 1180 or (tabs_width > 0 and tabs_width < 760)
        tab_names = (
            ("Agent", "Use", "Train", "Test", "Desk", "PC")
            if compact
            else (
                "SignBridge agent",
                "Recognize",
                "Train model",
                "Final test",
                "Staff desk",
                "Computer control",
            )
        )
        for index, name in enumerate(tab_names):
            self.tabs.setTabText(index, name)
        self.subtitle_label.setVisible(not compact)
        if self.demo_mode_enabled:
            self.demo_mode_button.setText(
                "Setup" if compact else "Show setup tools"
            )
        else:
            self.demo_mode_button.setText(
                "Demo" if compact else "Competition demo"
            )
        self.reset_layout_button.setText("Reset" if compact else "Reset layout")
        if self.isFullScreen():
            self.fullscreen_button.setText("Exit full")
        else:
            self.fullscreen_button.setText("Full" if compact else "Full screen")
        self.system_status.setMaximumWidth(165 if compact else 240)
        self.demo_mode_button.setMaximumWidth(105 if compact else 155)
        self.fullscreen_button.setMaximumWidth(105 if compact else 140)
        self.reset_layout_button.setMaximumWidth(105 if compact else 140)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if hasattr(self, "tabs"):
            self._update_responsive_labels()

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_F11:
            self._toggle_full_screen()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self._toggle_full_screen()
            event.accept()
            return
        super().keyPressEvent(event)

    @staticmethod
    def _combo_language(combo: QComboBox) -> str:
        return str(combo.currentData())

    def _pack_for_combo(self, combo: QComboBox) -> LanguagePack:
        return self.vocabulary.pack(self._combo_language(combo))

    def _refresh_all(self) -> None:
        self._refresh_use_tab()
        self._refresh_assistance_tab()
        self._refresh_training_tab()
        self._refresh_evaluation_tab()
        self._refresh_staff_tab()
        self._refresh_control_ui()
        self._render_history()
        self._set_capture_buttons(self.capture_controls_enabled)

    def _refresh_use_tab(self) -> None:
        self._stop_use_recognition()
        language = self._combo_language(self.use_language)
        pack = self.vocabulary.pack(language)
        direction = (
            Qt.LayoutDirection.RightToLeft
            if pack.direction == "rtl"
            else Qt.LayoutDirection.LeftToRight
        )
        for badge, sign in zip(self.supported_sign_labels, pack.signs):
            badge.setText(f"{sign.output}  ·  {sign.gloss}")
            badge.setLayoutDirection(direction)
        bundle = self.model_cache.get(language)
        reviewed = self.validation.reviewed_count(language, pack.sign_ids)
        if bundle is None:
            model_text = (
                "Saved model could not be loaded. Retrain this language."
                if language in self.model_load_errors
                else "Not trained yet. Open Train model to record examples."
            )
        else:
            metrics = bundle.get("metrics", {})
            if metrics.get("development_evaluated"):
                score = metrics.get("balanced_accuracy", 0.0) * 100
                model_text = f"Training check: {score:.1f}% • independent Final test still needed"
            else:
                model_text = "Model trained • unseen-person testing is still required."
            if not bundle.get("recognition_enabled", True):
                model_text = "Camera acceptance paused: training checks failed. Add varied samples and retrain."
        self.use_model_status.setProperty("ready", bundle is not None)
        self.use_model_status.style().unpolish(self.use_model_status)
        self.use_model_status.style().polish(self.use_model_status)
        self.use_model_status.setText(
            f"{model_text} • sign forms reviewed: {reviewed}/{len(pack.sign_ids)}"
        )
        self._hide_candidates()

    def _on_assistance_language_changed(self) -> None:
        language = self._combo_language(self.assist_language)
        self._clear_assistance_actions()
        self.assistance_session.reset(language)
        self._reset_assistance_evidence()
        self.assistance_feedback = "Language changed. Ready for a new request."
        self.assistance_result_text = "—"
        self.assistance_result_confidence = None
        self.assist_staff_reply.clear()
        self._populate_assistance_signs()
        self._refresh_assistance_tab()

    def _reset_assistance_evidence(self) -> None:
        if self.assistance_journey_id is not None:
            try:
                self.reception_agent.task_store.end_journey(self.assistance_journey_id)
            except (OSError, RuntimeError, ValueError) as exc:
                self.assistance_feedback = f"Service evidence could not be saved: {exc}"
            self.assistance_journey_id = None
        self.assistance_input_method = "unknown"
        self.assistance_correction_used = False

    def _ensure_assistance_journey(self) -> str:
        if self.assistance_journey_id is None:
            self.assistance_journey_id = self.reception_agent.task_store.start_journey(
                self.assistance_session.language
            )
        return self.assistance_journey_id

    def _record_assistance_event(self, event: str) -> bool:
        try:
            self.reception_agent.task_store.record_journey_event(
                self._ensure_assistance_journey(), event
            )
        except (OSError, RuntimeError, ValueError) as exc:
            self.assistance_feedback = f"Service evidence could not be saved: {exc}"
            self._render_assistance()
            return False
        return True

    def _populate_assistance_signs(self) -> None:
        language = self._combo_language(self.assist_language)
        pack = self.vocabulary.pack(language)
        current_label = self.assist_manual_sign.currentData()
        self.assist_manual_sign.blockSignals(True)
        self.assist_manual_sign.clear()
        signs = (
            tuple(sign for sign in pack.signs if sign.id == "help")
            if self.demo_mode_enabled
            else pack.signs
        )
        for sign in signs:
            self.assist_manual_sign.addItem(f"{sign.output} ({sign.gloss})", sign.id)
        if current_label:
            index = self.assist_manual_sign.findData(current_label)
            if index >= 0:
                self.assist_manual_sign.setCurrentIndex(index)
        self.assist_manual_sign.blockSignals(False)

    def _refresh_assistance_tab(self) -> None:
        language = self._combo_language(self.assist_language)
        pack = self.vocabulary.pack(language)
        expected_sign_count = 1 if self.demo_mode_enabled else len(pack.signs)
        if self.assist_manual_sign.count() != expected_sign_count:
            self._populate_assistance_signs()
        bundle = self.model_cache.get(language)
        if bundle is None:
            model_text = (
                "Saved camera model could not be loaded. Retrain it; the manual fallback still works."
                if language in self.model_load_errors
                else "Camera recognition is not trained yet. The manual correction fallback still works."
            )
        else:
            metrics = bundle.get("metrics", {})
            model_text = (
                f"Training check: {metrics.get('balanced_accuracy', 0.0) * 100:.1f}% • Final test still needed"
                if metrics.get("development_evaluated")
                else "Camera model ready • unseen-person testing is still required."
            )
            if not bundle.get("recognition_enabled", True):
                model_text = "Camera acceptance paused: training checks failed. Add varied samples and retrain."
        self.assist_model_status.setProperty("ready", bundle is not None)
        self.assist_model_status.style().unpolish(self.assist_model_status)
        self.assist_model_status.style().polish(self.assist_model_status)
        self.assist_model_status.setText(model_text)
        self._render_assistance()

    def _render_assistance(self) -> None:
        session = self.assistance_session
        stage = session.stage
        pack = self.vocabulary.pack(self._combo_language(self.assist_language))
        direction = (
            Qt.LayoutDirection.RightToLeft
            if pack.direction == "rtl"
            else Qt.LayoutDirection.LeftToRight
        )

        self.assist_feedback_label.setText(self.assistance_feedback)
        self.assist_result_label.setText(self.assistance_result_text)
        self.assist_result_label.setLayoutDirection(direction)
        if self.assistance_result_confidence is None:
            confidence_text = (
                "Selected manually — confirmation is still required"
                if stage == AssistanceStage.CONFIRM_SIGN
                else "No prediction yet"
            )
            confidence_value = 0
        else:
            confidence_text = f"Camera confidence: {self.assistance_result_confidence * 100:.0f}%"
            confidence_value = int(self.assistance_result_confidence * 100)
        self.assist_confidence_label.setText(confidence_text)
        self.assist_confidence_bar.setValue(confidence_value)

        model_ready = self.model_cache.get(pack.id) is not None
        self.assist_capture_button.setEnabled(
            self.capture_controls_enabled
            and self.camera_ok
            and model_ready
            and stage == AssistanceStage.READY
        )
        self.assist_confirm_sign_button.setVisible(
            stage == AssistanceStage.CONFIRM_SIGN
        )
        self.assist_retry_button.setVisible(stage == AssistanceStage.CONFIRM_SIGN)
        manual_allowed = self.capture_controls_enabled and stage in (
            AssistanceStage.READY,
            AssistanceStage.CONFIRM_SIGN,
        )
        self.assist_manual_sign.setEnabled(manual_allowed)
        self.assist_use_manual_button.setEnabled(manual_allowed)

        self.assist_followup_card.setVisible(stage == AssistanceStage.CHOOSE_REQUEST)
        allowed_ids = COMPETITION_ACTION_IDS if self.demo_mode_enabled else None
        options = (
            session.available_options(allowed_ids)
            if stage == AssistanceStage.CHOOSE_REQUEST
            else ()
        )
        for button, option in zip(self.assist_followup_buttons, options):
            button.setText(option.button_text)
            button.setProperty("assistance_option_id", option.id)
            button.setLayoutDirection(direction)
            button.show()
        for button in self.assist_followup_buttons[len(options):]:
            button.hide()

        show_request = stage == AssistanceStage.CONFIRM_REQUEST
        self.assist_request_card.setVisible(show_request)
        if show_request and session.selected_option is not None:
            self.assist_request_preview.setText(session.selected_option.request_text)
            self.assist_request_preview.setLayoutDirection(direction)

        latest_action = (
            self.assistance_action_results[-1]
            if self.assistance_action_results
            else None
        )
        latest_task = self._task_for_action(latest_action)
        self.assist_action_card.setVisible(latest_action is not None)
        if latest_action is not None:
            if latest_task is not None:
                if latest_task.outcome == TaskOutcome.WRONG_ACTION:
                    status_text = "Hotel task was marked as the wrong action"
                elif latest_task.outcome == TaskOutcome.CANCELLED:
                    status_text = "Hotel task was cancelled"
                elif latest_task.visitor_outcome == VisitorOutcome.RESOLVED:
                    status_text = "Guest confirmed the request is resolved"
                elif latest_task.status == TaskStatus.COMPLETED:
                    status_text = "Hotel staff marked service delivered"
                elif latest_task.visitor_outcome == VisitorOutcome.NEEDS_HELP:
                    status_text = "Guest requested more help"
                elif latest_task.status == TaskStatus.ACCEPTED:
                    status_text = "Hotel staff accepted the request"
                else:
                    status_text = f"Hotel task {latest_task.id} is waiting for staff"
            else:
                status_text = {
                    AgentActionStatus.COMPLETED: "Completed inside SignBridge",
                    AgentActionStatus.WAITING_FOR_STAFF: "Waiting for staff",
                    AgentActionStatus.LOCAL_TASK: "Local task created",
                }[latest_action.status]
            self.assist_action_status.setText(status_text)
            self.assist_action_title.setText(latest_action.title)
            self.assist_action_title.setLayoutDirection(direction)
            self.assist_action_message.setText(latest_action.message)
            self.assist_action_message.setLayoutDirection(direction)
            self.assist_agent_progress.setText(
                self._agent_progress_text(latest_action, latest_task)
            )

        pending_check = self._next_guest_check()
        self.assist_visitor_prompt.setVisible(pending_check is not None)
        self.assist_resolved_button.setVisible(pending_check is not None)
        self.assist_needs_help_button.setVisible(pending_check is not None)
        self.assist_resolved_button.setEnabled(not self.review_next_guest_check)
        self.assist_needs_help_button.setEnabled(not self.review_next_guest_check)
        self.assist_next_check_button.setVisible(pending_check is not None and self.review_next_guest_check)
        self.assist_visitor_prompt.setText(
            f"{pending_check.id} - {pending_check.title}\nStaff marked this service delivered. "
            "Did this solve your request?" if pending_check else ""
        )

        show_conversation = bool(session.turns)
        self.assist_conversation_card.setVisible(show_conversation)
        self.assist_conversation_list.clear()
        for turn in session.turns:
            prefix = {
                "Signer": "Signer",
                "Agent": "Agent",
                "Staff": "Staff",
            }.get(turn.speaker, turn.speaker)
            if turn.task_id:
                prefix = f"{prefix} ({turn.task_id})"
            item = QListWidgetItem(f"{prefix}: {turn.text}")
            if turn.locale.startswith("ar"):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight)
            self.assist_conversation_list.addItem(item)
        self.assist_conversation_list.scrollToBottom()
        waiting_for_reply = stage == AssistanceStage.WAITING_REPLY
        self.assist_staff_reply.setEnabled(waiting_for_reply)
        self.assist_add_reply_button.setEnabled(waiting_for_reply)
        self.assist_continue_button.setEnabled(waiting_for_reply)
        self.assist_complete_button.setEnabled(
            bool(session.turns)
            and stage in (AssistanceStage.READY, AssistanceStage.WAITING_REPLY)
        )
        self.assist_speak_again_button.setEnabled(
            any(turn.speaker == "Signer" for turn in session.turns)
        )

        if stage == AssistanceStage.READY:
            if session.turns:
                self.assist_step_label.setText(
                    "Next turn — record another supported sign"
                )
            else:
                self.assist_step_label.setText(
                    "Step 1 of 5 — record one supported sign"
                )
        elif stage == AssistanceStage.CONFIRM_SIGN:
            self.assist_step_label.setText("Confirm the detected sign")
        elif stage == AssistanceStage.CHOOSE_REQUEST:
            self.assist_step_label.setText("Step 2 of 5 — choose the request")
        elif stage == AssistanceStage.CONFIRM_REQUEST:
            self.assist_step_label.setText("Step 3 of 5 — confirm the full request")
        else:
            self.assist_step_label.setText(
                "Step 5 of 5 — staff can reply or the person can continue"
            )

    def _task_for_action(
        self, action: AgentActionResult | None
    ) -> ReceptionTask | None:
        if action is None or action.task_id is None:
            return None
        return self.reception_agent.task_store.get(action.task_id)

    def _next_guest_check(self) -> ReceptionTask | None:
        # Ask about one delivered ticket at a time, even if the last action
        # just repeated a reply. Previous guests' tickets must stay private.
        for action in self.assistance_action_results:
            task = self._task_for_action(action)
            if (
                task is not None and task.status == TaskStatus.COMPLETED
                and task.outcome == TaskOutcome.UNREVIEWED
            ):
                return task
        return None

    @staticmethod
    def _agent_progress_text(
        action: AgentActionResult, task: ReceptionTask | None
    ) -> str:
        if task is None:
            return (
                "1. Confirm the guest's goal — done\n"
                "2. Choose the allowed action — done\n"
                "3. Run the action — done\n"
                "4. Report the result — done"
            )
        delivery = {
            DeliveryStatus.NOT_CONFIGURED: "local staff desk used",
            DeliveryStatus.SENDING: "notification sending",
            DeliveryStatus.SENT: "staff notification sent",
            DeliveryStatus.FAILED: "notification failed; local desk kept as fallback",
        }[task.delivery_status]
        staff = {
            TaskStatus.PENDING: "waiting for staff",
            TaskStatus.ACCEPTED: "accepted by staff",
            TaskStatus.COMPLETED: "staff marked service delivered",
        }[task.status]
        visitor = {
            VisitorOutcome.NOT_RECORDED: "waiting for guest confirmation",
            VisitorOutcome.RESOLVED: "guest confirmed resolved",
            VisitorOutcome.NEEDS_HELP: "guest requested more help",
        }[task.visitor_outcome]
        if task.outcome == TaskOutcome.WRONG_ACTION:
            staff = "stopped; staff marked the task as wrong"
            visitor = "stopped; staff marked the action as wrong"
        elif task.outcome == TaskOutcome.CANCELLED:
            staff = "stopped; task cancelled"
            visitor = "stopped; task cancelled"
        if task.outcome in (TaskOutcome.WRONG_ACTION, TaskOutcome.CANCELLED):
            stop = "stopped without recording success"
        elif task.visitor_outcome == VisitorOutcome.RESOLVED:
            stop = "ready to clear the signer session"
        else:
            stop = "waiting for the guest"
        return (
            "1. Confirm the guest's goal — done\n"
            f"2. Create approved hotel task {task.id} — done\n"
            f"3. Notify hotel staff — {delivery}\n"
            f"4. Wait for service — {staff}\n"
            f"5. Verify the outcome — {visitor}\n"
            f"6. Stop and clear the signer session — {stop}"
        )

    def _refresh_staff_tab(self, *_args: Any) -> None:
        selected = self._selected_staff_task()
        selected_id = selected.id if selected is not None else None
        include_completed = self.staff_show_completed.isChecked()
        tasks = self.reception_agent.task_store.list_tasks(include_completed)
        self.staff_task_table.blockSignals(True)
        self.staff_task_table.setRowCount(len(tasks))
        selected_row = -1
        status_names = {
            TaskStatus.PENDING: "Pending",
            TaskStatus.ACCEPTED: "Accepted",
            TaskStatus.COMPLETED: "Completed",
        }
        outcome_names = {
            TaskOutcome.UNREVIEWED: None,
            TaskOutcome.SUCCESS: "Successful",
            TaskOutcome.WRONG_ACTION: "Wrong action",
            TaskOutcome.CANCELLED: "Cancelled",
        }
        delivery_names = {
            DeliveryStatus.NOT_CONFIGURED: "Local only",
            DeliveryStatus.SENDING: "Sending",
            DeliveryStatus.SENT: "Sent",
            DeliveryStatus.FAILED: "Failed",
        }
        for row, task in enumerate(tasks):
            task_item = QTableWidgetItem(task.id)
            task_item.setData(Qt.ItemDataRole.UserRole, task.id)
            self.staff_task_table.setItem(row, 0, task_item)
            self.staff_task_table.setItem(row, 1, QTableWidgetItem(task.title))
            if (
                task.status == TaskStatus.COMPLETED
                and task.outcome == TaskOutcome.UNREVIEWED
            ):
                status_text = "Awaiting guest check"
            elif task.visitor_outcome == VisitorOutcome.NEEDS_HELP:
                status_text = "Guest needs more help"
            else:
                status_text = outcome_names[task.outcome] or status_names[task.status]
            self.staff_task_table.setItem(row, 2, QTableWidgetItem(status_text))
            self.staff_task_table.setItem(
                row, 3, QTableWidgetItem(delivery_names[task.delivery_status])
            )
            if task.id == selected_id:
                selected_row = row
        self.staff_task_table.blockSignals(False)
        if selected_row >= 0:
            self.staff_task_table.selectRow(selected_row)

        summary = self.reception_agent.task_store.summary()
        average = summary["average_completion_seconds"]
        average_text = (
            f" • average completion {float(average):.0f}s"
            if average is not None
            else ""
        )
        self.staff_summary.setText(
            f"Pending {summary['pending']} • accepted {summary['accepted']} • "
            f"completed {summary['completed']} • delivered {summary['sent']}"
            f" • delivery failed {summary['failed_delivery']}"
            f"{average_text}"
        )
        def percent(value: Any) -> str:
            return "pending" if value is None else f"{float(value) * 100:.1f}%"

        self.staff_evidence_summary.setText(
            f"Reviewed {summary['reviewed']}/{summary['total']} • "
            f"successful {summary['successful']} • wrong actions {summary['wrong_action']} • "
            f"guest confirmed {summary['visitor_confirmed']} • "
            f"task completion {percent(summary['task_completion_rate'])} • "
            f"false-action rate {percent(summary['false_action_rate'])} • "
            f"correction rate {percent(summary['correction_rate'])}"
        )
        journeys = self.reception_agent.task_store.journey_summary()
        resolution_time = journeys["median_first_attempt_to_resolution_seconds"]
        resolution_text = "pending" if resolution_time is None else f"{resolution_time:.0f}s"
        self.staff_evidence_summary.setText(
            self.staff_evidence_summary.text()
            + f"\nService journeys {journeys['journeys_started']} • "
            f"camera rejected {journeys['camera_rejected']}/{journeys['camera_attempts']} • "
            f"manual selections {journeys['manual_selections']} • "
            f"ended without a task {journeys['ended_without_task']}"
            + f"\nCompletion from first attempt: {percent(journeys['task_completion_from_first_attempt'])} • "
            f"median first attempt to guest resolution: {resolution_text}"
        )
        load_error = self.reception_agent.task_store.load_error
        if load_error:
            self.staff_action_status.setText(load_error)
        self._refresh_staff_selection()
        if hasattr(self, "assist_action_status"):
            self._render_assistance()

    def _selected_staff_task(self) -> ReceptionTask | None:
        if not hasattr(self, "staff_task_table"):
            return None
        row = self.staff_task_table.currentRow()
        item = self.staff_task_table.item(row, 0) if row >= 0 else None
        if item is None:
            return None
        task_id = item.data(Qt.ItemDataRole.UserRole)
        return self.reception_agent.task_store.get(str(task_id))

    def _refresh_staff_selection(self) -> None:
        task = self._selected_staff_task()
        pending = task is not None and task.status == TaskStatus.PENDING
        open_task = task is not None and task.status != TaskStatus.COMPLETED
        self.staff_accept_button.setEnabled(pending)
        self.staff_complete_button.setEnabled(open_task)
        self.staff_wrong_action_button.setEnabled(open_task)
        self.staff_cancel_button.setEnabled(open_task)
        self.staff_reply_text.setEnabled(open_task)
        self.staff_reply_button.setEnabled(open_task)
        self.staff_quick_reply.setEnabled(open_task)
        if task is None:
            self.staff_reply_text.clear()
            self.staff_action_status.setText("Select a task first")
            return
        self.staff_reply_text.setText(task.staff_reply)
        detail = task.delivery_message or task.message
        self.staff_action_status.setText(f"{task.id}: {detail}")

    def _accept_staff_task(self) -> None:
        task = self._selected_staff_task()
        if task is None:
            return
        try:
            self.reception_agent.task_store.update_status(
                task.id, TaskStatus.ACCEPTED
            )
            self.staff_action_status.setText(f"{task.id} accepted")
        except (RuntimeError, ValueError) as exc:
            self.staff_action_status.setText(str(exc))
        self._refresh_staff_tab()

    def _complete_staff_task(self) -> None:
        task = self._selected_staff_task()
        if task is None:
            return
        try:
            self.reception_agent.task_store.update_status(
                task.id, TaskStatus.COMPLETED
            )
            self.staff_action_status.setText(
                f"{task.id} marked delivered; waiting for guest confirmation"
            )
        except (RuntimeError, ValueError) as exc:
            self.staff_action_status.setText(str(exc))
        self._refresh_staff_tab()

    def _mark_staff_task_wrong(self) -> None:
        task = self._selected_staff_task()
        if task is None:
            return
        answer = QMessageBox.question(
            self,
            "Mark wrong action",
            "Confirm that SignBridge created the wrong task. This will count as a false action in the evidence report.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.reception_agent.task_store.mark_outcome(
                task.id, TaskOutcome.WRONG_ACTION
            )
        except (RuntimeError, ValueError) as exc:
            self.staff_action_status.setText(str(exc))
        self._refresh_staff_tab()

    def _cancel_staff_task(self) -> None:
        task = self._selected_staff_task()
        if task is None:
            return
        try:
            self.reception_agent.task_store.mark_outcome(
                task.id, TaskOutcome.CANCELLED
            )
        except (RuntimeError, ValueError) as exc:
            self.staff_action_status.setText(str(exc))
        self._refresh_staff_tab()

    def _export_staff_evidence(self) -> None:
        default_path = PROJECT_ROOT / "outputs" / "signbridge-evidence-report.json"
        filename, _filter = QFileDialog.getSaveFileName(
            self,
            "Export competition evidence",
            str(default_path),
            "JSON report (*.json)",
        )
        if not filename:
            return
        try:
            path = self.reception_agent.task_store.write_evidence_report(
                Path(filename)
            )
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        QMessageBox.information(
            self,
            "Evidence exported",
            f"Privacy-safe aggregate report saved to:\n{path}",
        )

    def _apply_staff_quick_reply(self, *_args: Any) -> None:
        task = self._selected_staff_task()
        choices = self.staff_quick_reply.currentData()
        if task is None or not isinstance(choices, dict):
            return
        reply = choices.get(task.language)
        if reply:
            self.staff_reply_text.setText(str(reply))

    def _reply_to_staff_task(self) -> None:
        task = self._selected_staff_task()
        if task is None:
            return
        reply = self.staff_reply_text.text().strip()
        try:
            updated = self.reception_agent.task_store.add_reply(task.id, reply)
            if updated.status == TaskStatus.PENDING:
                updated = self.reception_agent.task_store.update_status(
                    task.id, TaskStatus.ACCEPTED
                )
        except (RuntimeError, ValueError) as exc:
            self.staff_action_status.setText(str(exc))
            return

        current_task_ids = {
            result.task_id
            for result in self.assistance_action_results
            if result.task_id is not None
        }
        if task.id in current_task_ids:
            pack = self.vocabulary.pack(self.assistance_session.language)
            self.assistance_session.add_staff_reply(reply, pack.locale, task_id=task.id)
            self.assistance_feedback = "Staff replied from the Staff desk."
            self._render_assistance()
        self.staff_action_status.setText(f"Reply saved for {task.id}")
        self.staff_reply_text.clear()
        self.staff_quick_reply.setCurrentIndex(0)
        self._refresh_staff_tab()

    def _save_webhook_settings(self) -> None:
        try:
            settings = self.agent_settings_store.save_webhook(
                enabled=self.staff_webhook_enabled.isChecked(),
                url=self.staff_webhook_url.text(),
            )
        except (RuntimeError, ValueError) as exc:
            self.staff_webhook_status.setText(str(exc))
            return
        self.staff_webhook_status.setText(
            "Connection enabled" if settings.enabled else "Connection disabled"
        )

    def _test_webhook(self) -> None:
        url = self.staff_webhook_url.text().strip()
        try:
            self.agent_settings_store.save_webhook(
                enabled=self.staff_webhook_enabled.isChecked(),
                url=url,
            )
        except (RuntimeError, ValueError) as exc:
            self.staff_webhook_status.setText(str(exc))
            return
        self.staff_webhook_status.setText("Sending safe connection test…")
        self._start_webhook_worker(url=url, task=None)

    def _forget_webhook(self) -> None:
        try:
            self.agent_settings_store.clear_webhook()
        except (RuntimeError, ValueError) as exc:
            self.staff_webhook_status.setText(str(exc))
            return
        self.staff_webhook_enabled.setChecked(False)
        self.staff_webhook_url.clear()
        self.staff_webhook_status.setText("Saved webhook URL removed")

    def _clear_staff_history(self) -> None:
        answer = QMessageBox.question(
            self,
            "Delete all task history",
            "This permanently deletes every local task, service-attempt record, status and staff reply and clears the current signer session. Continue?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            removed = self.reception_agent.task_store.clear_all()
        except (OSError, RuntimeError) as exc:
            self.staff_action_status.setText(str(exc))
            return
        language = self._combo_language(self.assist_language)
        self.assistance_session.reset(language)
        self.assistance_action_results.clear()
        self.assist_staff_reply.clear()
        self.review_next_guest_check = False
        self.assistance_journey_id = None
        self._reset_assistance_evidence()
        self.assistance_feedback = "Session and local task history cleared."
        self.assistance_result_text = "—"
        self.assistance_result_confidence = None
        self._render_assistance()
        self._refresh_staff_tab()
        self.staff_action_status.setText(f"Deleted {removed} local tasks")

    def _notify_staff_task(self, task_id: str) -> None:
        settings = self.agent_settings_store.settings
        if not settings.enabled:
            return
        task = self.reception_agent.task_store.get(task_id)
        if task is None:
            return
        try:
            task = self.reception_agent.task_store.mark_delivery(
                task.id, DeliveryStatus.SENDING, "Sending notification"
            )
        except (RuntimeError, ValueError) as exc:
            self.staff_webhook_status.setText(str(exc))
            return
        self._refresh_staff_tab()
        self._start_webhook_worker(url=settings.url, task=task)

    def _start_webhook_worker(
        self, *, url: str, task: ReceptionTask | None
    ) -> None:
        worker = WebhookWorker(
            self.webhook_connector, url, task=task, parent=self
        )
        worker.complete.connect(self._on_webhook_complete)
        worker.finished.connect(partial(self._webhook_worker_finished, worker))
        self.webhook_workers.append(worker)
        worker.start()

    def _on_webhook_complete(self, key: str, result: DeliveryResult) -> None:
        if key == "__test__":
            self.staff_webhook_status.setText(result.message)
            return
        status = DeliveryStatus.SENT if result.success else DeliveryStatus.FAILED
        try:
            self.reception_agent.task_store.mark_delivery(
                key, status, result.message
            )
        except (RuntimeError, ValueError) as exc:
            self.staff_webhook_status.setText(str(exc))
            return
        self.staff_webhook_status.setText(f"{key}: {result.message}")
        self._refresh_staff_tab()

    def _webhook_worker_finished(self, worker: WebhookWorker) -> None:
        if worker in self.webhook_workers:
            self.webhook_workers.remove(worker)
        worker.deleteLater()

    def _refresh_training_tab(self) -> None:
        language = self._combo_language(self.train_language)
        pack = self.vocabulary.pack(language)
        current_label = self.train_sign.currentData()
        self.train_sign.blockSignals(True)
        self.train_sign.clear()
        for sign in pack.signs:
            self.train_sign.addItem(f"{sign.output} ({sign.gloss})", sign.id)
        self.train_sign.addItem("OTHER / NO SIGN", UNKNOWN_LABEL)
        if current_label:
            index = self.train_sign.findData(current_label)
            if index >= 0:
                self.train_sign.setCurrentIndex(index)
        self.train_sign.blockSignals(False)
        self._refresh_training_status()

    def _refresh_training_status(self) -> None:
        language = self._combo_language(self.train_language)
        pack = self.vocabulary.pack(language)
        counts = self.dataset.counts(language)
        labels = list(pack.sign_ids) + [UNKNOWN_LABEL]
        self.training_table.setRowCount(len(labels))
        for row, label in enumerate(labels):
            if label == UNKNOWN_LABEL:
                display = "OTHER / NO SIGN"
                review = "Not applicable"
            else:
                sign = pack.sign_for_id(label)
                display = f"{sign.output} · {sign.gloss}"
                review = "Reviewed" if self.validation.is_reviewed(language, label) else "Needed"
            count = counts.get(label, 0)
            count_item = QTableWidgetItem(str(count))
            count_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            review_item = QTableWidgetItem(review)
            review_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if review == "Reviewed":
                review_item.setForeground(QColor("#7bd9c3"))
            elif review == "Needed":
                review_item.setForeground(QColor("#efc866"))
            self.training_table.setItem(row, 0, QTableWidgetItem(display))
            self.training_table.setItem(row, 1, count_item)
            self.training_table.setItem(row, 2, review_item)

        minimum_ready = all(counts.get(label, 0) >= MIN_SAMPLES_PER_CLASS for label in labels)
        people = len(self.dataset.people(language))
        reviewed = self.validation.reviewed_count(language, pack.sign_ids)
        bundle = self.model_cache.get(language)
        selected_label = str(self.train_sign.currentData())
        if selected_label == UNKNOWN_LABEL:
            reference_text = "Language reference"
            reference_url = pack.reference_url
        else:
            selected_sign = pack.sign_for_id(selected_label)
            reference_text = f"Exact source for {selected_sign.output}"
            reference_url = selected_sign.reference_url or pack.reference_url
        self.reference_link.setText(
            f'Reference: <a style="color:#66d7c7" href="{reference_url}">{reference_text}</a>'
        )
        parts = [
            f"People recorded: {people}",
            f"forms reviewed: {reviewed}/{len(pack.sign_ids)}",
            "minimum samples reached" if minimum_ready else "more samples needed",
        ]
        if people == 1:
            parts.append("personalized data only")
        if bundle:
            metrics = bundle.get("metrics", {})
            if metrics.get("development_evaluated"):
                parts.append(
                    f"training check {metrics.get('balanced_accuracy', 0.0) * 100:.1f}% (not Final test)"
                )
            else:
                parts.append("unseen-person test pending")
            if not bundle.get("recognition_enabled", True):
                parts.append("no safe confidence threshold found; camera acceptance paused")
        self.training_status.setText(" • ".join(parts))

    def _refresh_evaluation_tab(self) -> None:
        language = self._combo_language(self.eval_language)
        pack = self.vocabulary.pack(language)
        current_label = self.eval_expected_sign.currentData()
        self.eval_expected_sign.blockSignals(True)
        self.eval_expected_sign.clear()
        for sign in pack.signs:
            self.eval_expected_sign.addItem(f"{sign.output} ({sign.gloss})", sign.id)
        self.eval_expected_sign.addItem("OTHER / NO SIGN", UNKNOWN_LABEL)
        if current_label:
            index = self.eval_expected_sign.findData(current_label)
            if index >= 0:
                self.eval_expected_sign.setCurrentIndex(index)
        self.eval_expected_sign.blockSignals(False)

        labels = list(pack.sign_ids) + [UNKNOWN_LABEL]
        self.evaluation_table.setRowCount(len(labels))
        bundle = self.model_cache.get(language)
        if bundle is None:
            self.record_evaluation_button.setEnabled(False)
            self.import_evaluation_video_button.setEnabled(False)
            self.evaluation_summary.setText(
                "Train this language first. Final testing will then start with an empty report."
            )
            for row, label in enumerate(labels):
                display = (
                    "OTHER / NO SIGN"
                    if label == UNKNOWN_LABEL
                    else pack.sign_for_id(label).output
                )
                self.evaluation_table.setItem(row, 0, QTableWidgetItem(display))
                self.evaluation_table.setItem(row, 1, QTableWidgetItem("0"))
                self.evaluation_table.setItem(row, 2, QTableWidgetItem("—"))
            return

        model_created_at = str(bundle.get("created_at", "unknown-model"))
        summary = self.evaluation.summary(language, pack.sign_ids, model_created_at)
        for row, label in enumerate(labels):
            if label == UNKNOWN_LABEL:
                display = "OTHER / NO SIGN"
                attempts = int(summary["unknown_attempts"])
                score = summary["unknown_rejection"]
            else:
                display = pack.sign_for_id(label).output
                attempts = int(summary["label_attempts"].get(label, 0))
                score = summary["per_sign_recall"].get(label)
            score_text = "—" if score is None else f"{float(score) * 100:.0f}%"
            attempts_item = QTableWidgetItem(str(attempts))
            attempts_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            score_item = QTableWidgetItem(score_text)
            score_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.evaluation_table.setItem(row, 0, QTableWidgetItem(display))
            self.evaluation_table.setItem(row, 1, attempts_item)
            self.evaluation_table.setItem(row, 2, score_item)

        def percent(value: Any) -> str:
            return "pending" if value is None else f"{float(value) * 100:.1f}%"

        average_ms = summary["average_processing_ms"]
        latency_text = (
            "pending" if average_ms is None else f"{float(average_ms):.0f} ms"
        )

        self.evaluation_summary.setText(
            " • ".join(
                (
                    f"Current-model attempts: {summary['attempts']}",
                    f"live: {summary['live_attempts']}; video: {summary['video_attempts']}",
                    f"capture failures: {summary['capture_failures']}",
                    f"untouched people: {summary['people']}",
                    f"balanced accuracy: {percent(summary['balanced_accuracy'])}",
                    f"accepted precision: {percent(summary['accepted_precision'])}",
                    f"unknown rejection: {percent(summary['unknown_rejection'])}",
                    f"average model processing: {latency_text}",
                )
            )
        )
        self._set_capture_buttons(self.capture_controls_enabled)

    @staticmethod
    def _gesture_name_for_people(name: str | None) -> str:
        return {
            "Open_Palm": "Open palm",
            "Closed_Fist": "Closed fist",
            "Pointing_Up": "Pointing up",
            "Thumb_Up": "Thumb up",
            "Thumb_Down": "Thumb down",
            "Victory": "Victory",
            "ILoveYou": "I love you gesture",
        }.get(name or "", "No clear gesture")

    def _refresh_control_mode_help(self) -> None:
        if str(self.control_mode.currentData()) == "mouse":
            text = (
                "Move: hold one index finger pointing up, then move slowly. "
                "Lower the finger to pause and reposition your hand. "
                "Click: while pointing, touch thumb and index fingertip together."
            )
        else:
            text = (
                "Thumb up/down: volume. Victory: next slide. "
                "Pointing up: previous slide. Release the gesture fully before the next command."
            )
        self.control_mode_help.setText(text)

    def _refresh_control_ui(self) -> None:
        available = self.computer_controller.is_supported and self.camera_ok
        self.control_enable_button.setEnabled(available)
        if self.control_enabled:
            self.control_enable_button.setText("Stop computer control")
            self.control_enable_button.setObjectName("danger")
        else:
            self.control_enable_button.setText("Turn computer control on")
            self.control_enable_button.setObjectName("primary")
        self.control_enable_button.style().unpolish(self.control_enable_button)
        self.control_enable_button.style().polish(self.control_enable_button)

        if not self.computer_controller.is_supported:
            status = "Unavailable — this control version currently supports Windows only."
        elif not self.camera_ok:
            status = "OFF — start the camera before enabling computer control."
        elif not self.control_enabled:
            status = "OFF — gestures can be seen, but they cannot control the computer."
        elif self.control_armed:
            status = "ARMED — move carefully. Leave this tab or press Stop to disable it."
        else:
            status = "ON but locked — hold an open palm for 1.5 seconds to arm it."
        self.control_arm_status.setText(status)
        self.control_arm_status.setProperty("ready", self.control_armed)
        self.control_arm_status.style().unpolish(self.control_arm_status)
        self.control_arm_status.style().polish(self.control_arm_status)

    def _toggle_computer_control(self) -> None:
        if self.control_enabled:
            self._disable_computer_control("Stopped by you.")
            return
        if not self.camera_ok or not self.computer_controller.is_supported:
            return
        self.control_enabled = True
        self.control_armed = False
        self.control_palm_started = None
        self.control_votes.clear()
        self.control_previous_gesture = None
        self.control_cursor_position = None
        self.control_hand_anchor = None
        self.control_pinching = False
        self._refresh_control_ui()

    def _disable_computer_control(self, reason: str) -> None:
        was_enabled = self.control_enabled
        self.control_enabled = False
        self.control_armed = False
        self.control_palm_started = None
        self.control_armed_until = 0.0
        self.control_votes.clear()
        self.control_previous_gesture = None
        self.control_cursor_position = None
        self.control_hand_anchor = None
        self.control_pinching = False
        self._refresh_control_ui()
        if was_enabled and reason:
            self.control_arm_status.setText(f"OFF — {reason}")

    def _on_tab_changed(self, index: int) -> None:
        if index != self.recognize_tab_index:
            self._stop_use_recognition()
        if index != self.control_tab_index and self.control_enabled:
            self._disable_computer_control("Leaving the Computer control tab stopped it.")
        if index == self.staff_tab_index:
            self._refresh_staff_tab()

    def _on_control_mode_changed(self) -> None:
        self._refresh_control_mode_help()
        self.control_votes.clear()
        self.control_cursor_position = None
        self.control_hand_anchor = None
        self.control_pinching = False
        if self.control_enabled:
            self.control_armed = False
            self.control_palm_started = None
            self._refresh_control_ui()

    def _stable_control_gesture(self, name: str, score: float) -> str | None:
        vote = name if score >= 0.65 and name != "None" else None
        self.control_votes.append(vote)
        if len(self.control_votes) < 5:
            return None
        gesture, count = Counter(self.control_votes).most_common(1)[0]
        return gesture if gesture is not None and count >= 5 else None

    def _on_control_gesture(self, payload: dict[str, Any]) -> None:
        now = float(payload.get("timestamp", time.monotonic()))
        name = str(payload.get("name", "None"))
        score = float(payload.get("score", 0.0))
        hands = tuple(payload.get("hands") or ())
        stable = self._stable_control_gesture(name, score)

        readable = self._gesture_name_for_people(name if score >= 0.35 else None)
        steady = " • steady" if stable == name else ""
        self.control_detected.setText(f"{readable}{steady}")
        self.control_confidence.setValue(int(max(0.0, min(1.0, score)) * 100))

        if not self.control_enabled:
            return
        if self.control_armed and now > self.control_armed_until:
            self.control_armed = False
            self.control_palm_started = None
            self.control_previous_gesture = None
            self.control_hand_anchor = None
            self.control_cursor_position = None
            self.control_pinching = False
            self._refresh_control_ui()

        if not self.control_armed:
            if stable == "Open_Palm":
                if self.control_palm_started is None:
                    self.control_palm_started = now
                held_for = now - self.control_palm_started
                if held_for >= 1.5:
                    self.control_armed = True
                    self.control_armed_until = now + 10.0
                    self.control_palm_started = None
                    self.control_votes.clear()
                    self.control_previous_gesture = None
                    self.control_hand_anchor = None
                    self.control_cursor_position = None
                    self.control_pinching = False
                    self._record_control_action("Control armed")
                    self._refresh_control_ui()
                else:
                    remaining = max(0.1, 1.5 - held_for)
                    self.control_arm_status.setText(
                        f"Keep holding the open palm — {remaining:.1f} seconds"
                    )
            else:
                self.control_palm_started = None
                self.control_arm_status.setText(
                    "ON but locked — hold an open palm for 1.5 seconds to arm it."
                )
            return

        if hands:
            self.control_armed_until = now + 10.0
        mode = str(self.control_mode.currentData())
        if mode == "mouse":
            self._run_mouse_control(payload, now)
        else:
            self._run_media_control(stable, now)

    def _run_media_control(self, gesture: str | None, now: float) -> None:
        if gesture is None or gesture == "Open_Palm":
            self.control_previous_gesture = gesture
            return
        actions = {
            "Thumb_Up": ("Volume up", self.computer_controller.volume_up, 0.45),
            "Thumb_Down": (
                "Volume down",
                self.computer_controller.volume_down,
                0.45,
            ),
            "Victory": ("Next slide", self.computer_controller.next_slide, 1.0),
            "Pointing_Up": (
                "Previous slide",
                self.computer_controller.previous_slide,
                1.0,
            ),
        }
        action = actions.get(gesture)
        if action is None:
            self.control_previous_gesture = gesture
            return
        label, callback, cooldown = action
        if self.control_previous_gesture == gesture:
            return
        if now - self.control_last_actions.get(gesture, 0.0) < cooldown:
            return
        self.control_previous_gesture = gesture
        if callback():
            self.control_last_actions[gesture] = now
            self._record_control_action(label)

    @staticmethod
    def _distance(point_a: Any, point_b: Any) -> float:
        return math.hypot(
            float(point_a[0]) - float(point_b[0]),
            float(point_a[1]) - float(point_b[1]),
        )

    def _run_mouse_control(self, payload: dict[str, Any], now: float) -> None:
        hands = tuple(payload.get("hands") or ())
        if not hands:
            self.control_hand_anchor = None
            self.control_cursor_position = None
            self.control_pinching = False
            return
        hand_index = min(max(0, int(payload.get("hand_index", 0))), len(hands) - 1)
        points = hands[hand_index]
        if len(points) < 21:
            return

        raw_x = 1.0 - float(points[8][0])
        raw_y = float(points[8][1])
        palm_size = self._distance(points[0], points[9])
        pinch_size = self._distance(points[4], points[8])
        pinching = palm_size > 0.01 and pinch_size / palm_size < 0.28
        name = str(payload.get("name", "None"))
        score = float(payload.get("score", 0.0))
        pointing = name == "Pointing_Up" and score >= 0.55
        was_engaged = self.control_hand_anchor is not None
        if not pointing and not (pinching and was_engaged):
            self.control_hand_anchor = None
            self.control_cursor_position = None
            self.control_pinching = False
            return

        if self.control_hand_anchor is None:
            self.control_hand_anchor = (raw_x, raw_y)
            self.control_cursor_position = (
                self.computer_controller.pointer_position() or (0.5, 0.5)
            )
            self.control_pinching = pinching
            return

        anchor_x, anchor_y = self.control_hand_anchor
        self.control_hand_anchor = (raw_x, raw_y)
        if not pinching and self.control_cursor_position is not None:
            delta_x = raw_x - anchor_x
            delta_y = raw_y - anchor_y
            # Ignore roughly one source-camera pixel of wobble, then remove
            # that dead-zone amount from real movement so the pointer starts
            # gently instead of jumping.
            dead_zone = 0.006
            delta_x = math.copysign(
                max(0.0, abs(delta_x) - dead_zone), delta_x
            )
            delta_y = math.copysign(
                max(0.0, abs(delta_y) - dead_zone), delta_y
            )
            maximum_step = 0.020
            delta_x = max(-maximum_step, min(maximum_step, delta_x * 1.10))
            delta_y = max(-maximum_step, min(maximum_step, delta_y * 1.10))
            previous_x, previous_y = self.control_cursor_position
            pointer_x = max(0.0, min(1.0, previous_x + delta_x))
            pointer_y = max(0.0, min(1.0, previous_y + delta_y))
            self.control_cursor_position = (pointer_x, pointer_y)
            if delta_x or delta_y:
                self.computer_controller.move_pointer(pointer_x, pointer_y)

        if pinching and not self.control_pinching and now - self.control_last_click >= 0.6:
            if self.computer_controller.click():
                self.control_last_click = now
                self._record_control_action("Mouse click")
        self.control_pinching = pinching

    def _record_control_action(self, label: str) -> None:
        self.control_history.insertItem(0, label)
        while self.control_history.count() > 6:
            self.control_history.takeItem(self.control_history.count() - 1)

    def _on_frame(self, frame: Any) -> None:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width, channels = rgb.shape
        image = QImage(rgb.data, width, height, channels * width, QImage.Format.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(image).scaled(
            self.camera_preview.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.camera_preview.setPixmap(pixmap)

    def _start_selected_camera(self) -> None:
        camera_index = int(self.camera_selector.currentData())
        if self.control_enabled:
            self._disable_computer_control("Restarting the camera stopped it.")
        self.camera_ok = False
        self.system_status.setText(f"Starting camera {camera_index}…")
        self.system_status.setToolTip("")
        self.camera_performance_label.setText(
            f"Connecting to camera {camera_index}. The first picture may take a moment."
        )
        self.camera_preview.clear()
        self.camera_preview.setText("Starting camera…")
        self.restart_camera_button.setEnabled(False)
        self._set_capture_buttons(False)
        if not self.camera_worker.start_camera(camera_index):
            self.restart_camera_button.setEnabled(True)
            self.system_status.setText("Camera is still stopping")
            self.camera_performance_label.setText(
                "Wait a moment, then press Restart again."
            )

    def _restart_camera(self) -> None:
        self._stop_use_recognition()
        if self.control_enabled:
            self._disable_computer_control("Restarting the camera stopped it.")
        self.camera_ok = False
        self.restart_camera_button.setEnabled(False)
        self.system_status.setText("Restarting camera…")
        self.camera_performance_label.setText("Closing the old camera connection…")
        self._set_capture_buttons(False)
        if self.camera_worker.isRunning() and not self.camera_worker.stop():
            self.restart_camera_button.setEnabled(True)
            self.system_status.setText("Camera did not stop")
            self.camera_performance_label.setText(
                "Close other camera apps, wait a moment and press Restart again."
            )
            return
        self._start_selected_camera()

    def _on_camera_performance(self, message: str) -> None:
        warning = "LOW CAMERA QUALITY" in message
        self.camera_performance_label.setProperty("warning", warning)
        self.camera_performance_label.style().unpolish(self.camera_performance_label)
        self.camera_performance_label.style().polish(self.camera_performance_label)
        self.camera_performance_label.setText(message)
        self.system_status.setToolTip(message)
        parts = [part.strip() for part in message.split("•")]
        if warning:
            self.system_status.setText(f"{parts[0]} • LOW QUALITY")
        else:
            self.system_status.setText(" • ".join(parts[:2]))

    def _on_camera_status(self, message: str, ok: bool) -> None:
        self.camera_ok = ok
        self.camera_performance_label.setProperty("warning", False)
        self.camera_performance_label.style().unpolish(self.camera_performance_label)
        self.camera_performance_label.style().polish(self.camera_performance_label)
        summary = message.split("•", 1)[0].split(".", 1)[0].strip()
        if not ok and ":" in summary:
            summary = summary.split(":", 1)[0]
        self.system_status.setText(summary)
        self.system_status.setToolTip(message)
        self.camera_performance_label.setText(message)
        if self.recognition_timer.isActive():
            self.last_recognition_check = None
            self.capture_state_label.setText("Watching for one sign" if ok else "Waiting for the camera")
            self.result_label.setText("Watching…" if ok else "Waiting for the camera…")
            self.confidence_label.setText("Sign when you are ready." if ok else message)
            self.confidence_bar.setValue(0)
        else:
            self.capture_state_label.setText("Ready to record" if ok else "Camera unavailable")
        self.restart_camera_button.setEnabled(True)
        if not ok:
            self.camera_preview.clear()
            self.camera_preview.setText(message)
        self._set_capture_buttons(True)
        if not ok and self.control_enabled:
            self._disable_computer_control("The camera stopped.")
        else:
            self._refresh_control_ui()

    def _on_capture_state(self, message: str, progress: int) -> None:
        if self.recognition_timer.isActive():
            return
        self.capture_state_label.setText(message)
        self.capture_progress.setValue(progress)

    def _on_camera_finished(self) -> None:
        if self.recognition_timer.isActive() and not self.camera_worker.isRunning():
            self.camera_ok = False
            self._stop_use_recognition()
            self.confidence_label.setText("The camera stopped. Press Restart to reconnect.")

    def _on_capture_failed(self, context: dict, message: str) -> None:
        if self._closing:
            return
        self._set_capture_buttons(True)
        self.capture_state_label.setText(message)
        self.capture_progress.setValue(0)
        if context.get("purpose") == "assist":
            self._record_assistance_event("camera_rejected")
            self.assistance_correction_used = True
            self.assistance_result_text = "Recording failed"
            self.assistance_feedback = message + " Try again or use the manual fallback."
            self._render_assistance()
        elif context.get("purpose") == "evaluate":
            self._record_evaluation_result(None, context, None, capture_failure=message)

    def _set_capture_buttons(self, enabled: bool) -> None:
        imports_idle = not any(
            worker is not None and worker.isRunning()
            for worker in (self.video_import_worker, self.popsign_import_worker, self.training_worker)
        )
        enabled = enabled and imports_idle and not self._closing and not self.camera_worker._capture_is_pending()
        self.capture_controls_enabled = enabled
        use_model = self.model_cache.get(self._combo_language(self.use_language))
        use_ready = use_model is not None and use_model.get("recognition_enabled", True)
        assistance_has_model = (
            self.model_cache.get(self._combo_language(self.assist_language)) is not None
        )
        evaluation_has_model = (
            self.model_cache.get(self._combo_language(self.eval_language)) is not None
        )
        self.capture_use_button.setEnabled(
            not self._closing and (
                self.recognition_timer.isActive() or (enabled and self.camera_ok and use_ready)
            )
        )
        self.assist_capture_button.setEnabled(
            enabled
            and self.camera_ok
            and assistance_has_model
            and self.assistance_session.stage == AssistanceStage.READY
        )
        self.record_training_button.setEnabled(enabled and self.camera_ok)
        video_idle = not (
            self.video_import_worker and self.video_import_worker.isRunning()
        )
        popsign_idle = not (
            self.popsign_import_worker
            and self.popsign_import_worker.isRunning()
        )
        imports_idle = video_idle and popsign_idle
        self.import_training_video_button.setEnabled(enabled and imports_idle)
        self.import_popsign_button.setEnabled(enabled and imports_idle)
        self.record_evaluation_button.setEnabled(
            enabled and self.camera_ok and evaluation_has_model
        )
        self.import_evaluation_video_button.setEnabled(
            enabled and imports_idle and evaluation_has_model
        )
        self.train_model_button.setEnabled(enabled)
        self.delete_last_button.setEnabled(enabled)
        self.privacy_delete_person_button.setEnabled(enabled)
        self._render_assistance()

    def _capture_for_use(self) -> None:
        if self.recognition_timer.isActive():
            self._stop_use_recognition(offer_correction=True)
            return
        if not self.camera_ok or not self.capture_controls_enabled:
            return
        language = self._combo_language(self.use_language)
        bundle = self.model_cache.get(language)
        if bundle is None or not bundle.get("recognition_enabled", True):
            return
        if not self.camera_worker.start_recognition():
            return
        self.last_recognition_check = None
        self.last_spoken = None
        self._render_history()
        self._hide_candidates()
        self.result_label.setText("Watching…")
        self.confidence_label.setText("Sign when you are ready.")
        self.confidence_bar.setValue(0)
        self.capture_state_label.setText("Watching for one sign")
        self.capture_progress.hide()
        self.capture_use_button.setText("Stop recognition")
        self.recognition_timer.start()
        self._set_capture_buttons(False)

    def _stop_use_recognition(self, *, offer_correction: bool = False) -> None:
        if not self.recognition_timer.isActive():
            return
        last_check = self.last_recognition_check
        self.recognition_timer.stop()
        self.camera_worker.stop_recognition()
        self.last_recognition_check = None
        self.capture_use_button.setText("Start recognition")
        self.capture_state_label.setText("Ready to record" if self.camera_ok else "Camera unavailable")
        self.capture_progress.setValue(0)
        self.capture_progress.show()
        self.result_label.setText("—")
        self.confidence_label.setText("No sign recognized")
        self.confidence_bar.setValue(0)
        if (
            offer_correction and self.camera_ok and last_check is not None
            and time.monotonic() - last_check[0] <= CAPTURE_SECONDS / 2
        ):
            self._show_correction_choices(self._combo_language(self.use_language), last_check[1])
        self._set_capture_buttons(True)

    def _check_use_recognition(self) -> None:
        if not self.recognition_timer.isActive() or not self.camera_ok:
            return
        language = self._combo_language(self.use_language)
        bundle = self.model_cache.get(language)
        if bundle is None or not bundle.get("recognition_enabled", True):
            self._stop_use_recognition()
            return
        try:
            window = self.camera_worker.recognition_window()
            if window is None:
                self.last_recognition_check = None
                self.result_label.setText("Watching…")
                self.confidence_label.setText("Keep your hands in view and sign when you are ready.")
                self.confidence_bar.setValue(0)
                return
            captured_at, sequence, hand_ratio = window
            previous = self.last_recognition_check
            if previous is not None and captured_at - previous[0] < 0.15:
                return
            prediction = predict_sequence(bundle, sequence, hand_presence_ratio=hand_ratio)
        except (ValueError, RuntimeError):
            self._stop_use_recognition()
            self.confidence_label.setText("Could not read these frames. Start recognition again.")
            return
        # Require a matching confident result with fresh input before committing.
        if (
            prediction.accepted and previous is not None and previous[1].accepted
            and previous[1].label == prediction.label
            and captured_at - previous[0] <= CAPTURE_SECONDS / 2
        ):
            self._stop_use_recognition()
            self._commit_sign(language, prediction.label, prediction.confidence, confirmed=False)
            self.capture_state_label.setText("Sign recognized")
            return
        self.last_recognition_check = captured_at, prediction
        self.result_label.setText("Checking sign…" if prediction.accepted else "Still watching…")
        self.confidence_label.setText(f"Best match {prediction.confidence * 100:.0f}%")
        self.confidence_bar.setValue(int(prediction.confidence * 100))

    def _capture_for_assistance(self) -> None:
        language = self._combo_language(self.assist_language)
        if self.model_cache.get(language) is None:
            QMessageBox.information(
                self,
                "Training needed",
                "This language has no trained camera model yet. Train it first or use the manual correction fallback.",
            )
            return
        if self.assistance_session.stage != AssistanceStage.READY:
            return
        try:
            self._ensure_assistance_journey()
        except (OSError, RuntimeError, ValueError) as exc:
            self.assistance_feedback = f"The local service record could not be opened: {exc}"
            self._render_assistance()
            return
        if self.camera_worker.request_capture(
            {"purpose": "assist", "language": language}
        ):
            self._set_capture_buttons(False)
            self.assistance_feedback = "Get ready and perform one supported sign."
            self.assistance_result_text = "Get ready"
            self.assistance_result_confidence = None
            self._render_assistance()

    def _capture_training_sample(self) -> None:
        context = self._training_context()
        if context is None:
            return
        context["capture_source"] = "live_camera"
        if self.camera_worker.request_capture(context):
            self._set_capture_buttons(False)

    def _training_context(self) -> dict | None:
        person = self.person_id.text().strip()
        if not person:
            QMessageBox.warning(self, "Person ID needed", "Enter a short ID for this person.")
            self.person_id.setFocus()
            return None
        language = self._combo_language(self.train_language)
        try:
            normalized_person = DatasetStore.safe_component(person)
        except ValueError as exc:
            QMessageBox.warning(self, "Person ID needed", str(exc))
            return None
        final_test_people = {
            item.casefold() for item in self.evaluation.people(language)
        }
        if normalized_person.casefold() in final_test_people:
            QMessageBox.warning(
                self,
                "Keep final testing separate",
                "This person has already been used for final testing and cannot be added to training.",
            )
            return None
        if not self.training_consent_checkbox.isChecked():
            QMessageBox.warning(
                self,
                "Consent confirmation needed",
                "Confirm that this person agreed before saving training landmarks.",
            )
            self.training_consent_checkbox.setFocus()
            return None
        return {
            "purpose": "train",
            "language": language,
            "label": str(self.train_sign.currentData()),
            "person_id": normalized_person,
            "consent_confirmed": True,
        }

    def _import_training_video(self) -> None:
        if (
            self.video_import_worker
            and self.video_import_worker.isRunning()
        ) or (
            self.popsign_import_worker
            and self.popsign_import_worker.isRunning()
        ):
            return
        context = self._training_context()
        if context is None:
            return
        context["capture_source"] = "imported_video"
        answer = QMessageBox.question(
            self,
            "Confirm this training clip",
            "Import only a short clip containing exactly the selected sign. Confirm that the person agreed to its use. SignBridge extracts landmarks and does not copy the raw video. Continue?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        filename, _filter = QFileDialog.getOpenFileName(
            self,
            "Choose one short sign video",
            "",
            "Video files (*.mp4 *.mov *.avi *.mkv *.m4v *.webm)",
        )
        if not filename:
            return
        self.video_import_context = context
        self.video_import_worker = VideoImportWorker(Path(filename), self)
        self.video_import_worker.complete.connect(self._video_import_complete)
        self.video_import_worker.failed.connect(self._video_import_failed)
        self.video_import_worker.finished.connect(self._video_import_finished)
        self._set_capture_buttons(False)
        self.training_status.setText("Reading the video and extracting landmarks…")
        self.video_import_worker.start()

    def _video_import_complete(self, sequence: object, quality: dict) -> None:
        if self._closing:
            return
        context = self.video_import_context
        if context is None:
            self._video_import_failed("The selected clip details were lost.")
            return
        video_hash = str(quality.get("video_sha256", ""))
        language = str(context["language"])
        if context["purpose"] == "evaluate":
            bundle = self.model_cache.get(language) or {}
            training_hashes = self.dataset.video_hashes(language) | set(
                bundle.get("training_video_hashes", ())
            )
            if video_hash and video_hash in training_hashes:
                self._video_import_failed("This clip was used for training. Choose an untouched test video.")
                return
            if video_hash and video_hash in self.evaluation.video_hashes(
                language, str(bundle.get("created_at", "unknown-model"))
            ):
                self._video_import_failed("This clip was already tested with this model. It cannot count twice.")
                return
        elif video_hash and (
            video_hash in self.evaluation.video_hashes(language)
            or video_hash in self.dataset.video_hashes(language)
        ):
            self._video_import_failed(
                "This clip is already in training or final testing. Use a new recording."
            )
            return
        self._on_sequence_ready(sequence, context, quality)
        if context["purpose"] == "train" and (
            float(quality.get("hand_presence_ratio", 0.0)) >= MIN_HAND_PRESENCE_RATIO
            or context["label"] == UNKNOWN_LABEL
        ):
            QMessageBox.information(
                self,
                "Video sample imported",
                "One landmark sample was saved. The original video was not copied into SignBridge.",
            )

    def _video_import_failed(self, message: str) -> None:
        self._set_capture_buttons(True)
        if (self.video_import_context or {}).get("purpose") == "evaluate":
            self.evaluation_result.setText("Video was not tested: " + message)
        else:
            self.training_status.setText("Video was not imported")
        QMessageBox.warning(self, "Video import failed", message)

    def _video_import_finished(self) -> None:
        worker = self.video_import_worker
        self.video_import_worker = None
        self.video_import_context = None
        if worker is not None:
            worker.deleteLater()
        self._set_capture_buttons(True)

    def _import_popsign_folder(self) -> None:
        if (
            self.video_import_worker
            and self.video_import_worker.isRunning()
        ) or (
            self.popsign_import_worker
            and self.popsign_import_worker.isRunning()
        ):
            return

        folder = QFileDialog.getExistingDirectory(
            self,
            "Choose one extracted PopSign TRAIN sign folder",
            "",
        )
        if not folder:
            return

        existing_clip_ids: set[str] = set()
        for record in self.dataset.load_records("asl"):
            quality = record.metadata.get("quality", {})
            if not isinstance(quality, dict):
                continue
            clip_id = quality.get("dataset_clip_id")
            if clip_id:
                existing_clip_ids.add(str(clip_id))

        try:
            clips = discover_popsign_training_clips(
                Path(folder),
                excluded_clip_ids=existing_clip_ids,
                excluded_people=self.evaluation.people("asl"),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "PopSign folder not accepted", str(exc))
            return

        label = clips[0].label.title()
        people = len({clip.person_id for clip in clips})
        answer = QMessageBox.question(
            self,
            "Import licensed ASL training clips?",
            f"Found {len(clips)} new {label} clips from {people} anonymous PopSign participants. "
            "Only landmark sequences will be saved; the raw videos will not be copied. "
            "These clips are from the official TRAIN split under CC BY 4.0. "
            "Again and OTHER / NO SIGN still need separate examples. Continue?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self.popsign_import_worker = PopSignImportWorker(
            clips, self.dataset, self,
            reserved_video_hashes=self.evaluation.video_hashes("asl"),
        )
        self.popsign_import_worker.progress_changed.connect(
            self._popsign_import_progress
        )
        self.popsign_import_worker.complete.connect(
            self._popsign_import_complete
        )
        self.popsign_import_worker.failed.connect(self._popsign_import_failed)
        self.popsign_import_worker.finished.connect(
            self._popsign_import_finished
        )
        self._set_capture_buttons(False)
        self.training_status.setText(
            f"Preparing to import {len(clips)} licensed {label} clips…"
        )
        self.popsign_import_worker.start()

    def _popsign_import_progress(
        self, current: int, total: int, label: str
    ) -> None:
        self.training_status.setText(
            f"Importing licensed {label.title()} clip {current} of {total}…"
        )

    def _popsign_import_complete(self, result: dict) -> None:
        if self._closing:
            return
        saved = int(result.get("saved", 0))
        skipped = int(result.get("skipped", 0))
        self._refresh_training_status()
        message = (
            f"Saved {saved} new ASL landmark samples from {POPSIGN_DATASET_NAME}. "
            "The original videos were not copied."
        )
        if skipped:
            message += f" Skipped {skipped} clips that could not be processed safely."
        QMessageBox.information(self, "PopSign import complete", message)

    def _popsign_import_failed(self, message: str) -> None:
        self.training_status.setText("PopSign clips were not imported")
        QMessageBox.warning(self, "PopSign import failed", message)

    def _popsign_import_finished(self) -> None:
        worker = self.popsign_import_worker
        self.popsign_import_worker = None
        if worker is not None:
            worker.deleteLater()
        self._set_capture_buttons(True)

    def _evaluation_context(self) -> dict | None:
        language = self._combo_language(self.eval_language)
        if self.model_cache.get(language) is None:
            QMessageBox.information(
                self,
                "Training needed",
                "Train this language before starting the final test.",
            )
            return None
        person = self.eval_person_id.text().strip()
        if not person:
            QMessageBox.warning(
                self, "Tester ID needed", "Enter a short ID for this final-test person."
            )
            self.eval_person_id.setFocus()
            return None
        try:
            normalized_person = DatasetStore.safe_component(person)
        except ValueError as exc:
            QMessageBox.warning(self, "Tester ID needed", str(exc))
            return None
        training_people = {
            item.casefold() for item in self.dataset.people(language)
        }
        training_people.update(
            str(item).casefold()
            for item in self.model_cache[language].get("people", ())
        )
        if normalized_person.casefold() in training_people:
            QMessageBox.warning(
                self,
                "This is not an untouched tester",
                "This person already has training data. Use somebody who was never recorded for training.",
            )
            return None
        if not self.evaluation_consent_checkbox.isChecked():
            QMessageBox.warning(
                self, "Testing permission needed",
                "Confirm that the person agreed to testing and that you may use their recording.",
            )
            return None
        return {
            "purpose": "evaluate",
            "language": language,
            "label": str(self.eval_expected_sign.currentData()),
            "person_id": normalized_person,
            "condition": self.eval_condition.currentText(),
            "model_created_at": str(self.model_cache[language].get("created_at", "unknown-model")),
            "capture_source": "live_camera",
        }

    def _capture_evaluation_sample(self) -> None:
        context = self._evaluation_context()
        if context is None:
            return
        if self.camera_worker.request_capture(context):
            self._set_capture_buttons(False)
            self.evaluation_result.setText("Get ready and perform the expected sign once")

    def _import_evaluation_video(self) -> None:
        if not self.capture_controls_enabled:
            return
        context = self._evaluation_context()
        if context is None:
            return
        filename, _filter = QFileDialog.getOpenFileName(
            self, "Choose one untouched final-test video", "",
            "Video files (*.mp4 *.mov *.avi *.mkv *.m4v *.webm)",
        )
        if not filename:
            return
        context["capture_source"] = "imported_video"
        self.video_import_context = context
        self.video_import_worker = VideoImportWorker(Path(filename), self)
        self.video_import_worker.complete.connect(self._video_import_complete)
        self.video_import_worker.failed.connect(self._video_import_failed)
        self.video_import_worker.finished.connect(self._video_import_finished)
        self._set_capture_buttons(False)
        self.evaluation_result.setText("Reading the video and testing it with the current model…")
        self.video_import_worker.start()

    def _on_sequence_ready(self, sequence: Any, context: dict, quality: dict) -> None:
        if self._closing:
            return
        self._set_capture_buttons(True)
        ratio = float(quality.get("hand_presence_ratio", 0.0))
        purpose = context.get("purpose")

        # Final testing must include every attempt. Discarding a difficult capture
        # would make the reported accuracy look better than the real system.
        if purpose == "evaluate":
            self._record_evaluation_result(sequence, context, ratio, quality)
            self.capture_progress.setValue(0)
            return

        allow_unknown_training = (
            purpose == "train" and context.get("label") == UNKNOWN_LABEL
        )
        if ratio < MIN_HAND_PRESENCE_RATIO and not allow_unknown_training:
            QMessageBox.warning(
                self,
                "Hands were not clear",
                "The camera could not see a hand for enough of the recording. Keep your hands inside the frame and try again.",
            )
            self.capture_state_label.setText("Try again with hands visible")
            self.capture_progress.setValue(0)
            if purpose == "assist":
                self._record_assistance_event("camera_rejected")
                self.assistance_correction_used = True
                self.assistance_feedback = (
                    "No request was accepted. Keep both hands inside the frame and try again."
                )
                self.assistance_result_text = "Hands not clear"
                self.assistance_result_confidence = None
                self._render_assistance()
            return

        if purpose == "train":
            self.dataset.save_sample(
                language=context["language"],
                label=context["label"],
                person_id=context["person_id"],
                sequence=sequence,
                quality=quality,
                consent_confirmed=bool(context.get("consent_confirmed", False)),
                capture_source=str(context.get("capture_source", "unknown")),
            )
            self.capture_state_label.setText("Training sample saved")
            self.capture_progress.setValue(0)
            self._refresh_training_status()
            return

        if purpose != "assist":
            return
        language = context["language"]
        bundle = self.model_cache.get(language)
        if bundle is None:
            return
        prediction = predict_sequence(bundle, sequence, hand_presence_ratio=ratio)
        self._show_assistance_prediction(language, prediction)
        self.capture_progress.setValue(0)

    def _record_evaluation_result(
        self, sequence: Any, context: dict, hand_presence_ratio: float | None,
        quality: dict | None = None, *, capture_failure: str | None = None,
    ) -> None:
        language = str(context["language"])
        bundle = self.model_cache.get(language)
        if bundle is None:
            self.evaluation_result.setText("The model is unavailable. This attempt was not saved.")
            return

        model_created_at = str(bundle.get("created_at", "unknown-model"))
        if context.get("model_created_at", model_created_at) != model_created_at:
            self.evaluation_result.setText("The model changed during this test. Start a new attempt.")
            return
        training_people = {str(person).casefold() for person in bundle.get("people", ())}
        training_people.update(person.casefold() for person in self.dataset.people(language))
        if str(context["person_id"]).casefold() in training_people:
            self.evaluation_result.setText("This person was used for training. This test was not saved.")
            return
        expected = str(context["label"])
        prediction = None
        processing_ms = None
        if capture_failure is None:
            started = time.perf_counter()
            prediction = predict_sequence(bundle, sequence, hand_presence_ratio=hand_presence_ratio)
            processing_ms = (time.perf_counter() - started) * 1000
        self.evaluation.save_attempt(
            language=language,
            expected_label=expected,
            person_id=str(context["person_id"]),
            predicted_label=prediction.label if prediction else None,
            accepted=bool(prediction and prediction.accepted),
            confidence=prediction.confidence if prediction else None,
            margin=prediction.margin if prediction else None,
            model_created_at=model_created_at,
            condition=str(context.get("condition", "Normal indoor")),
            processing_ms=processing_ms,
            capture_source=str(context.get("capture_source", "live_camera")),
            video_sha256=str((quality or {}).get("video_sha256", "")),
            hand_presence_ratio=hand_presence_ratio,
            capture_failed=capture_failure is not None,
        )
        pack = self.vocabulary.pack(language)
        self.evaluation.write_report(language, pack.sign_ids, model_created_at)
        self._refresh_evaluation_tab()
        if prediction is None:
            self.evaluation_result.setText(
                f"Unsuccessful capture. {capture_failure} This attempt counts. Try recording again."
            )
            return
        expected_text = (
            "OTHER / NO SIGN"
            if expected == UNKNOWN_LABEL
            else pack.sign_for_id(expected).output
        )
        if prediction.accepted:
            predicted_text = pack.sign_for_id(prediction.label).output
            model_result = (
                f"model accepted {predicted_text} ({prediction.confidence * 100:.0f}%)"
            )
        else:
            model_result = f"model rejected it ({prediction.confidence * 100:.0f}% best match)"
        correct = (
            expected == UNKNOWN_LABEL
            and not prediction.accepted
        ) or (
            expected != UNKNOWN_LABEL
            and prediction.accepted
            and prediction.label == expected
        )
        visibility_note = (
            " Hands were not visible for most of the attempt; it still counts."
            if hand_presence_ratio is not None and hand_presence_ratio < MIN_HAND_PRESENCE_RATIO
            else ""
        )
        outcome = "Correct" if correct else "Incorrect"
        self.evaluation_result.setText(
            f"{outcome} — expected {expected_text}; {model_result}.{visibility_note}"
        )

    def _show_assistance_prediction(self, language: str, prediction: Any) -> None:
        pack = self.vocabulary.pack(language)
        self.assistance_result_confidence = float(prediction.confidence)
        self.assistance_input_method = "camera"
        competition_sign_allowed = (
            not self.demo_mode_enabled or prediction.label == "help"
        )
        if not self._record_assistance_event(
            "camera_accepted" if prediction.accepted and competition_sign_allowed else "camera_rejected"
        ):
            return
        if prediction.accepted and competition_sign_allowed:
            sign = pack.sign_for_id(prediction.label)
            self.assistance_session.propose_sign(
                language=language,
                label=prediction.label,
                text=sign.output,
                confidence=float(prediction.confidence),
            )
            self.assistance_result_text = sign.output
            self.assistance_feedback = (
                "The camera made a suggestion. Confirm it before SignBridge continues."
            )
        else:
            self.assistance_correction_used = True
            self.assistance_result_text = "Not sure"
            self.assistance_feedback = (
                "Competition demo accepts only the Help sign. Nothing was acted on."
                if prediction.accepted and not competition_sign_allowed
                else "Nothing was added, spoken or acted on. Conversation memory was kept. Record again or use the correction fallback."
            )
            alternatives = [
                label
                for label, _score in prediction.alternatives
                if label != UNKNOWN_LABEL
            ]
            if alternatives:
                index = self.assist_manual_sign.findData(alternatives[0])
                if index >= 0:
                    self.assist_manual_sign.setCurrentIndex(index)
        self._render_assistance()

    def _use_manual_assistance_sign(self) -> None:
        if not self._record_assistance_event("manual_selections"):
            return
        language = self._combo_language(self.assist_language)
        label = str(self.assist_manual_sign.currentData())
        pack = self.vocabulary.pack(language)
        sign = pack.sign_for_id(label)
        self.assistance_input_method = "manual"
        self.assistance_correction_used = True
        self.assistance_session.propose_sign(
            language=language,
            label=label,
            text=sign.output,
            confidence=None,
        )
        self.assistance_result_text = sign.output
        self.assistance_result_confidence = None
        self.assistance_feedback = (
            "This sign was selected manually. Confirm it before SignBridge continues."
        )
        self._render_assistance()

    def _confirm_assistance_sign(self) -> None:
        try:
            self.assistance_session.confirm_sign()
        except ValueError as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self.assistance_feedback = "Sign confirmed. Choose the exact request."
        self._render_assistance()

    def _reject_assistance_sign(self) -> None:
        try:
            self.assistance_session.reject_sign()
        except ValueError:
            return
        self.assistance_correction_used = True
        self.assistance_feedback = "The suggestion was rejected. Record again or choose a sign manually."
        self._record_assistance_event("user_rejections")
        self.assistance_result_text = "—"
        self.assistance_result_confidence = None
        self._render_assistance()

    def _choose_assistance_request(self) -> None:
        button = self.sender()
        if not isinstance(button, QPushButton):
            return
        option_id = button.property("assistance_option_id")
        if not option_id:
            return
        try:
            allowed_ids = (
                COMPETITION_ACTION_IDS if self.demo_mode_enabled else None
            )
            self.assistance_session.choose_request(
                str(option_id), allowed_ids=allowed_ids
            )
        except ValueError as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self.assistance_feedback = (
            "Read the complete sentence. It still has not been spoken or sent."
        )
        self._render_assistance()

    def _change_assistance_request(self) -> None:
        try:
            self.assistance_session.change_request()
        except ValueError:
            return
        self.assistance_feedback = "Choose a different request."
        self._render_assistance()

    def _send_assistance_request(self) -> None:
        pack = self.vocabulary.pack(self.assistance_session.language)
        selected_option = self.assistance_session.selected_option
        try:
            if selected_option is None or self.assistance_session.stage != AssistanceStage.CONFIRM_REQUEST:
                raise ValueError("Choose and confirm a request before running the agent")
            journey_id = self._ensure_assistance_journey()
            action_result = self.reception_agent.execute(
                selected_option,
                language=self.assistance_session.language,
                conversation=self.assistance_session.turns,
                input_method=self.assistance_input_method,
                correction_used=self.assistance_correction_used,
                confidence=self.assistance_result_confidence,
                journey_id=journey_id,
            )
            if action_result.task_id is None:
                self.reception_agent.task_store.end_journey(journey_id)
            # Move to 'sent' only after the local action was saved successfully.
            turn = self.assistance_session.send_request(pack.locale)
            self.assistance_session.add_agent_message(
                action_result.message, pack.locale
            )
        except (OSError, RuntimeError, ValueError) as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self.assistance_journey_id = None
        self.assistance_action_results.append(action_result)
        if action_result.task_id is not None:
            self._notify_staff_task(action_result.task_id)
            self._refresh_staff_tab()
        if action_result.status == AgentActionStatus.LOCAL_TASK:
            self.assistance_feedback = (
                "Request confirmed. The agent created a local task for staff."
            )
        elif action_result.used_conversation_memory:
            self.assistance_feedback = (
                "Request confirmed. The agent found the earlier staff reply in this session."
            )
        else:
            self.assistance_feedback = (
                "Request confirmed. The agent ran the matching safe action."
            )
        self.speech.speak(turn.text, turn.locale)
        self._render_assistance()

    def _add_assistance_reply(self) -> None:
        pack = self.vocabulary.pack(self.assistance_session.language)
        try:
            self.assistance_session.add_staff_reply(
                self.assist_staff_reply.text(), pack.locale
            )
        except ValueError as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self.assist_staff_reply.clear()
        self.assistance_feedback = "Staff reply added for the signer to read."
        self._render_assistance()

    def _speak_assistance_request_again(self) -> None:
        request = next(
            (
                turn
                for turn in reversed(self.assistance_session.turns)
                if turn.speaker == "Signer"
            ),
            None,
        )
        if request is not None:
            self.speech.speak(request.text, request.locale)

    def _continue_assistance_session(self) -> None:
        try:
            self.assistance_session.continue_conversation()
        except ValueError as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self.assist_staff_reply.clear()
        self.assistance_result_text = "—"
        self.assistance_result_confidence = None
        self._reset_assistance_evidence()
        self.assistance_feedback = (
            "Conversation memory kept. Record the next supported sign."
        )
        self._render_assistance()

    def _review_next_guest_request(self) -> None:
        self.review_next_guest_check = False
        self._render_assistance()

    def _visitor_request_resolved(self) -> None:
        if self.review_next_guest_check:
            return
        task = self._next_guest_check()
        if task is None:
            self.assistance_feedback = (
                "Only a delivered hotel service can be confirmed as resolved."
            )
            self._render_assistance()
            return
        try:
            self.reception_agent.task_store.mark_visitor_outcome(
                task.id, VisitorOutcome.RESOLVED
            )
        except (RuntimeError, ValueError) as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self.review_next_guest_check = True
        self.assistance_feedback = f"You marked {task.id} resolved."
        self._refresh_staff_tab()

    def _visitor_still_needs_help(self) -> None:
        if self.review_next_guest_check:
            return
        task = self._next_guest_check()
        if task is None:
            self.assistance_feedback = (
                "Only a delivered hotel service can be reopened for more help."
            )
            self._render_assistance()
            return
        try:
            self.reception_agent.task_store.mark_visitor_outcome(
                task.id, VisitorOutcome.NEEDS_HELP
            )
        except (RuntimeError, ValueError) as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self.review_next_guest_check = True
        self.assistance_feedback = f"{task.id} was reopened for staff."
        self._refresh_staff_tab()

    def _clear_assistance_actions(self, *, complete_tasks: bool = False) -> None:
        if complete_tasks:
            task_ids = (
                result.task_id
                for result in self.assistance_action_results
                if result.task_id is not None
            )
            self.reception_agent.complete_tasks(task_ids)
        self.assistance_action_results.clear()
        self.assist_staff_reply.clear()
        self.review_next_guest_check = False
        if hasattr(self, "staff_task_table"):
            self._refresh_staff_tab()

    def _complete_assistance_session(self) -> None:
        try:
            self.assistance_session.complete()
        except ValueError as exc:
            self.assistance_feedback = str(exc)
            self._render_assistance()
            return
        self._clear_assistance_actions()
        self.assist_staff_reply.clear()
        self.assistance_result_text = "—"
        self.assistance_result_confidence = None
        self._reset_assistance_evidence()
        self.assistance_feedback = (
            "Signer session cleared. Staff tasks remain in the Staff desk until staff records an outcome."
        )
        self._render_assistance()

    def _show_correction_choices(self, language: str, prediction: Prediction) -> None:
        pack = self.vocabulary.pack(language)
        self.confidence_bar.setValue(int(prediction.confidence * 100))
        self.result_label.setText("Not sure")
        self.last_spoken = None
        self.confidence_label.setText(
            f"Best match: {prediction.confidence * 100:.0f}% • nothing was added or spoken"
        )
        self._render_history()
        real_options = [item for item in prediction.alternatives if item[0] != UNKNOWN_LABEL][:2]
        self.candidate_prompt.show()
        for button, option in zip(self.candidate_buttons, real_options):
            label, score = option
            sign = pack.sign_for_id(label)
            button.setText(f"{sign.output}  ({score * 100:.0f}%)")
            button.setProperty("candidate_language", language)
            button.setProperty("candidate_label", label)
            button.setProperty("candidate_confidence", score)
            button.show()
        for button in self.candidate_buttons[len(real_options):]:
            button.hide()

    def _hide_candidates(self) -> None:
        self.candidate_prompt.hide()
        for button in self.candidate_buttons:
            button.hide()

    def _commit_candidate(self) -> None:
        button = self.sender()
        if not isinstance(button, QPushButton):
            return
        language = button.property("candidate_language")
        label = button.property("candidate_label")
        confidence = button.property("candidate_confidence")
        if language and label and confidence is not None:
            self._commit_sign(
                str(language), str(label), float(confidence), confirmed=True
            )

    def _commit_sign(
        self, language: str, label: str, confidence: float, *, confirmed: bool
    ) -> None:
        pack = self.vocabulary.pack(language)
        sign = pack.sign_for_id(label)
        self.result_label.setText(sign.output)
        self.result_label.setLayoutDirection(
            Qt.LayoutDirection.RightToLeft
            if pack.direction == "rtl"
            else Qt.LayoutDirection.LeftToRight
        )
        self.confidence_label.setText(f"Confidence: {confidence * 100:.0f}%")
        self.confidence_bar.setValue(int(confidence * 100))
        self.history_entries.append(
            {"language": language, "label": label, "text": sign.output, "locale": pack.locale}
        )
        self.last_spoken = (sign.output, pack.locale)
        self._render_history()
        if confirmed or self.auto_speak_checkbox.isChecked():
            self.speech.speak(sign.output, pack.locale)
        else:
            self.voice_status.setText("Text ready — press Speak result after checking it")
        self._hide_candidates()

    def _speak_current_result(self) -> None:
        if self.last_spoken is not None:
            self.speech.speak(*self.last_spoken)

    def _render_history(self) -> None:
        self.history_list.clear()
        for entry in self.history_entries:
            pack = self.vocabulary.pack(entry["language"])
            item = QListWidgetItem(f"{pack.short_name}: {entry['text']}")
            if pack.direction == "rtl":
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight)
            self.history_list.addItem(item)
        self.history_list.scrollToBottom()
        has_history = bool(self.history_entries)
        self.undo_button.setEnabled(has_history)
        self.clear_button.setEnabled(has_history)
        self.replay_button.setEnabled(self.last_spoken is not None)

    def _undo_history(self) -> None:
        if self.history_entries:
            self.history_entries.pop()
        if self.history_entries:
            last = self.history_entries[-1]
            self.last_spoken = (last["text"], last["locale"])
        else:
            self.last_spoken = None
        self._render_history()

    def _clear_history(self) -> None:
        self.history_entries.clear()
        self.last_spoken = None
        self.result_label.setText("—")
        self.confidence_label.setText("No prediction yet")
        self.confidence_bar.setValue(0)
        self._hide_candidates()
        self._render_history()

    def _remove_last_sample(self) -> None:
        language = self._combo_language(self.train_language)
        label = str(self.train_sign.currentData())
        answer = QMessageBox.question(
            self,
            "Remove last sample?",
            "The latest sample for this sign will be moved to the recoverable trash folder.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        destination = self.dataset.move_last_to_trash(language, label)
        if destination is None:
            QMessageBox.information(self, "Nothing to remove", "No sample exists for this sign.")
        self._refresh_training_status()

    def _delete_participant_data(self) -> None:
        raw_person = self.privacy_person_id.text().strip()
        try:
            person_id = DatasetStore.safe_component(raw_person)
        except ValueError as exc:
            QMessageBox.warning(self, "Person ID needed", str(exc))
            return
        answer = QMessageBox.question(
            self,
            "Permanently delete participant data",
            f"Delete readable training and final-test records for Person ID '{person_id}'? To ensure derived data is removed, every trained language model will also be deleted and must be retrained. This cannot be undone.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        sample_count = self.dataset.delete_person(person_id)
        evaluation_count = self.evaluation.delete_person(person_id)
        model_files = 0
        for language in self.vocabulary.packs:
            model_files += delete_language_model(language)
            self.model_cache[language] = None
            self.model_load_errors.pop(language, None)
        skipped = (
            self.dataset.last_delete_skipped
            + self.evaluation.last_delete_skipped
        )
        self.privacy_person_id.clear()
        self._refresh_all()
        message = (
            f"Deleted {sample_count} landmark samples and {evaluation_count} final-test records. "
            f"Removed {model_files} trained-model files."
        )
        if skipped:
            QMessageBox.warning(
                self,
                "Deletion needs manual review",
                message
                + f" {skipped} unreadable files could not be checked; inspect or remove them manually.",
            )
        else:
            QMessageBox.information(
                self,
                "Participant data deleted",
                message,
            )

    def _mark_sign_reviewed(self) -> None:
        language = self._combo_language(self.train_language)
        label = str(self.train_sign.currentData())
        if label == UNKNOWN_LABEL:
            QMessageBox.information(self, "No review needed", "OTHER / NO SIGN is not a language sign.")
            return
        validator = self.validator_name.text().strip()
        if not validator:
            QMessageBox.warning(
                self,
                "Validator name needed",
                "Enter the fluent signer or qualified interpreter who checked this exact sign form.",
            )
            return
        answer = QMessageBox.question(
            self,
            "Confirm language review",
            "Only confirm if a fluent signer or qualified interpreter checked the exact movement you will record. Continue?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.validation.mark_reviewed(language, label, validator)
        self._refresh_all()

    def _train_model(self) -> None:
        if self.training_worker and self.training_worker.isRunning():
            return
        language = self._combo_language(self.train_language)
        pack = self.vocabulary.pack(language)
        counts = self.dataset.counts(language)
        labels = list(pack.sign_ids) + [UNKNOWN_LABEL]
        missing = [label for label in labels if counts.get(label, 0) < MIN_SAMPLES_PER_CLASS]
        if missing:
            QMessageBox.warning(
                self,
                "More examples needed",
                f"Record at least {MIN_SAMPLES_PER_CLASS} examples for every sign and for OTHER / NO SIGN.",
            )
            return
        people = len(self.dataset.people(language))
        reviewed = self.validation.reviewed_count(language, pack.sign_ids)
        early_reasons = []
        if any(
            counts.get(label, 0) < PERSONAL_DEMO_SAMPLES_PER_CLASS
            for label in labels
        ):
            early_reasons.append(
                f"fewer than {PERSONAL_DEMO_SAMPLES_PER_CLASS} examples for some classes"
            )
        if people < 5:
            early_reasons.append(
                "only one training person" if people == 1 else "fewer than 5 training people"
            )
        if reviewed < len(pack.sign_ids):
            early_reasons.append("some sign forms are not reviewed by a fluent signer")
        if early_reasons:
            answer = QMessageBox.question(
                self,
                "Train an early model?",
                "This can still be a personalized demonstration, but it is not validated "
                "for new people because it has "
                + ", ".join(early_reasons)
                + ". Train it anyway?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.train_model_button.setEnabled(False)
        self.training_status.setText("Training model…")
        self.training_worker = TrainingWorker(language, pack, self.dataset)
        self.training_worker.complete.connect(partial(self._training_complete, language))
        self.training_worker.failed.connect(self._training_failed)
        self.training_worker.finished.connect(self._training_finished)
        self.training_worker.start()
        self._set_capture_buttons(False)

    def _training_finished(self) -> None:
        worker = self.training_worker
        self.training_worker = None
        if worker is not None:
            worker.deleteLater()
        self._set_capture_buttons(True)

    def _training_complete(self, language: str, bundle: dict) -> None:
        self.model_cache[language] = bundle
        self.model_load_errors.pop(language, None)
        if self._closing:
            return
        self.train_model_button.setEnabled(True)
        self._refresh_all()
        metrics = bundle.get("metrics", {})
        if not bundle.get("recognition_enabled", True):
            message = (
                "Model saved, but its training checks found no safe confidence threshold. "
                "Camera suggestions will be rejected. Add varied, correctly labelled examples and retrain. "
                "Manual assistance is still available."
            )
        elif metrics.get("development_evaluated"):
            score = metrics.get("balanced_accuracy", 0.0) * 100
            message = f"Model trained. Training check: {score:.1f}%. Use Final test with new people before making an accuracy claim."
        else:
            message = "Model trained, but it is not validated on unseen people yet."
        QMessageBox.information(self, "Training complete", message)

    def _training_failed(self, message: str) -> None:
        if self._closing:
            return
        self.train_model_button.setEnabled(True)
        self.training_status.setText("Training failed")
        QMessageBox.critical(self, "Training failed", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        self._stop_use_recognition()
        self._reset_assistance_evidence()
        self._disable_computer_control("")
        self.speech.stop()
        camera_stopped = self.camera_worker.stop()
        if self.video_import_worker and self.video_import_worker.isRunning():
            self.video_import_worker.requestInterruption()
        if self.popsign_import_worker and self.popsign_import_worker.isRunning():
            self.popsign_import_worker.requestInterruption()
        workers = [self.training_worker, self.video_import_worker, self.popsign_import_worker, *self.webhook_workers]
        if not camera_stopped or any(worker is not None and worker.isRunning() for worker in workers):
            # Never destroy a QThread that is still training, saving or notifying.
            self.system_status.setText("Finishing current work before closing…")
            self._set_capture_buttons(False)
            event.ignore()
            QTimer.singleShot(200, self.close)
            return
        event.accept()
