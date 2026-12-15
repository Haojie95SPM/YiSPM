# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of what keeps the program working alike on Windows, Linux and macOS: the patterns of the file dialogs (Linux:
the case of the letters counts), the OpenGL format of the 3D view (macOS) and the Qt version asked for."""

from __future__ import annotations

import fnmatch
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import gl_surface  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.routine_editor import ParamsPanel  # noqa: E402
from yispm.gui.routine_engine import Node  # noqa: E402
from yispm.io import dialog_patterns, file_patterns, registry  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# Names as older acquisition programs write them (capital extensions), and one in small letters
CAPITAL_NAMES = ("SIPI06.STM", "SI1CIT01.CIT", "AU111200.IZ0", "LYSO02.MOT", "SIPO03.IV", "50_DL02.FZ0", "scan.sxm")


def shown(name: str, patterns) -> bool:
    """Whether a file dialog that matches the case of the letters (Linux) lists ``name``."""
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


class DialogPatternTests(unittest.TestCase):
    def test_capitals_added_where_the_dialogs_match_the_case(self):
        patterns = ["*.stm", "*.ch?", "*.[0-9][0-9][0-9]", "*_matrix.dat"]
        self.assertEqual(dialog_patterns(patterns, platform="linux"),
                         ["*.stm", "*.STM", "*.ch?", "*.CH?", "*.[0-9][0-9][0-9]", "*_matrix.dat", "*_MATRIX.DAT"])
        for platform in ("win32", "darwin"):  # (their dialogs ignore the case: the patterns as they are)
            with self.subTest(platform=platform):
                self.assertEqual(dialog_patterns(patterns, platform=platform), patterns)

    def test_capital_names_listed_on_linux(self):
        self.assertFalse(shown("SIPI06.STM", file_patterns()))  # (the readers' patterns alone: small letters)
        patterns = dialog_patterns(file_patterns(), platform="linux")
        for name in CAPITAL_NAMES:
            with self.subTest(name=name):
                self.assertTrue(shown(name, patterns))


class OpenDialogTests(unittest.TestCase):
    """The file dialogs that list data files get the patterns of :func:`dialog_patterns`."""

    def filters(self, opening) -> str:
        """The filters given to the file dialog when ``opening()`` asks for files (none chosen)."""
        with mock.patch.object(QtWidgets.QFileDialog, "getOpenFileNames", return_value=([], "")) as dialog:
            opening()
        self.assertEqual(dialog.call_count, 1)
        return dialog.call_args.args[3]

    def check(self, opening) -> None:
        with mock.patch.object(registry, "CASE_BLIND_DIALOGS", ()):  # (as on Linux)
            first = self.filters(opening).split(";;")[0]
        for name in CAPITAL_NAMES:
            with self.subTest(name=name):
                self.assertTrue(shown(name, re.findall(r"\S+", first[first.index("(") + 1:first.rindex(")")])))
        here = self.filters(opening)  # (on this computer)
        self.assertEqual("*.STM" in here, sys.platform not in registry.CASE_BLIND_DIALOGS)

    def test_open_dialog(self):
        main = main_module.MainWindow()
        try:
            self.check(main.open_dialog)
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()

    def test_routine_files(self):
        panel = ParamsPanel()
        self.addCleanup(panel.deleteLater)
        panel.show_node(Node(1, "files", {"source": "list", "files": []}))
        add = next(b for b in panel.findChildren(QtWidgets.QPushButton) if b.text() == "Add files...")
        self.check(add.click)


class OpenGLFormatTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(QtGui.QSurfaceFormat.setDefaultFormat, QtGui.QSurfaceFormat.defaultFormat())

    def test_core_profile_by_default_on_macos_only(self):
        before = QtGui.QSurfaceFormat.defaultFormat()
        for platform in ("win32", "linux"):  # (Windows: a core-profile canvas would show nothing)
            with self.subTest(platform=platform):
                self.assertFalse(gl_surface.use_core_profile_by_default(platform))
                self.assertEqual(QtGui.QSurfaceFormat.defaultFormat(), before)
        self.assertTrue(gl_surface.use_core_profile_by_default("darwin"))  # (else macOS gives OpenGL 2.1)
        form = QtGui.QSurfaceFormat.defaultFormat()
        self.assertEqual(form.version(), (3, 3))
        self.assertEqual(form.profile(), QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)


class RequirementTests(unittest.TestCase):
    def test_qt_version_asked_for(self):
        """Qt 6.8 at least: the colour schemes set by the program (View ▸ Theme), the desktop's standard icons (6.7),
        the MP4 encoder fed frame by frame (Export Video)."""
        text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        found = re.search(r"^PySide6\s*>=\s*(\d+)\.(\d+)", text, re.MULTILINE)
        self.assertIsNotNone(found, text)
        self.assertGreaterEqual((int(found[1]), int(found[2])), (6, 8))


if __name__ == "__main__":
    unittest.main()
