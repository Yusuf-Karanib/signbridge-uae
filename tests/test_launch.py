import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QWidget

import app


class LaunchTests(unittest.TestCase):
    def test_only_one_window_can_open_the_same_data_folder(self) -> None:
        qt = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as temp:
            root = Path(temp)
            lock_path = root / "signbridge.lock"
            with (
                patch("signbridge.config.DATA_DIR", root),
                patch("signbridge.config.ensure_project_directories"),
                patch("app._report_uncaught_error") as report_error,
                patch("signbridge.ui.MainWindow", side_effect=QWidget) as window,
                patch("PySide6.QtCore.QTimer.singleShot"),
                patch("PySide6.QtWidgets.QMessageBox.information") as notice,
            ):
                def check_during_event_loop():
                    # The second real process must be unable to acquire the same lock.
                    probe = subprocess.run(
                        [sys.executable, "-B", "-c",
                         "from PySide6.QtCore import QLockFile; import sys; "
                         "lock=QLockFile(sys.argv[1]); sys.exit(1 if lock.tryLock(0) else 0)",
                         str(lock_path)], check=False, timeout=10,
                    )
                    self.assertEqual(probe.returncode, 0)
                    self.assertEqual(app.main(), 0)
                    notice.assert_called_once()
                    window.assert_called_once()
                    return 0

                with patch.object(qt, "exec", side_effect=check_during_event_loop):
                    self.assertEqual(app.main(), 0)
                report_error.assert_not_called()
                reopened = QLockFile(str(lock_path))
                self.assertTrue(reopened.tryLock(0))
                reopened.unlock()
