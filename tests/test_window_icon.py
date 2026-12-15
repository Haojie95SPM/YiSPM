# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the program's logo on its main window only (user's wish): the dialogs (the program's and Qt's own) without
a system menu — no icon in their title bar on Windows —, their close, minimize and maximize buttons kept."""

from __future__ import annotations

import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui import window_icon  # noqa: E402

W = QtCore.Qt.WindowType


def has(widget, flag) -> bool:
    return bool(widget.windowFlags() & flag)


class FlagTests(unittest.TestCase):
    def test_logo_and_blank_icon(self):
        self.assertFalse(window_icon.program_logo().isNull())
        self.assertGreaterEqual(len(window_icon.program_logo().availableSizes()), 8)    # (sharp at every size)
        blank = window_icon.blank_icon().pixmap(16, 16).toImage()
        self.assertEqual(blank.pixelColor(8, 8).alpha(), 0)

    def test_flags_without_system_menu(self):
        flags = window_icon.without_system_menu(W.Dialog | W.WindowTitleHint | W.WindowSystemMenuHint
                                                | W.WindowCloseButtonHint | W.WindowMinMaxButtonsHint)
        self.assertFalse(flags & W.WindowSystemMenuHint)
        for kept in (W.Dialog, W.WindowTitleHint, W.WindowCloseButtonHint, W.WindowMinMaxButtonsHint,
                     W.CustomizeWindowHint):
            self.assertTrue(flags & kept)

    def test_only_on_windows(self):
        self.assertIsNone(window_icon.install(APP, platform="linux"))


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.filter = window_icon.DialogsWithoutIcon(APP)
        APP.installEventFilter(self.filter)
        self.addCleanup(APP.removeEventFilter, self.filter)
        self.addCleanup(self.filter.deleteLater)

    def dialogs(self):
        class WithButtons(QtWidgets.QDialog):  # (as the fit and analysis windows: minimize / maximize added after)
            def __init__(self):
                super().__init__(None)
                self.setWindowFlags(self.windowFlags() | W.WindowMinMaxButtonsHint)

        parent = QtWidgets.QWidget()
        self.addCleanup(parent.deleteLater)
        return {"dialog": QtWidgets.QDialog(), "with parent": QtWidgets.QDialog(parent), "with buttons": WithButtons(),
                "message": QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Warning, "Title", "Text"),
                "colour": QtWidgets.QColorDialog(), "progress": QtWidgets.QProgressDialog()}

    def test_every_dialog_without_system_menu(self):
        for name, dialog in self.dialogs().items():
            with self.subTest(dialog=name):
                self.addCleanup(dialog.deleteLater)
                self.assertEqual(dialog.windowType(), W.Dialog)
                self.assertFalse(has(dialog, W.WindowSystemMenuHint))                       # (no icon)
                self.assertTrue(has(dialog, W.WindowCloseButtonHint))                       # its close button kept
                self.assertTrue(has(dialog, W.WindowTitleHint))
        buttons = self.dialogs()["with buttons"]
        self.addCleanup(buttons.deleteLater)
        self.assertTrue(has(buttons, W.WindowMaximizeButtonHint) and has(buttons, W.WindowMinimizeButtonHint))

    def test_no_icon_taken_from_the_main_window(self):
        main = QtWidgets.QMainWindow()
        self.addCleanup(main.deleteLater)
        main.setWindowIcon(window_icon.program_logo())
        dialog = QtWidgets.QDialog(main)
        self.addCleanup(dialog.deleteLater)
        self.assertTrue(dialog.windowIcon().isNull())                                       # (not the logo)
        self.assertFalse(main.windowIcon().isNull())
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Information, "Title", "Text", parent=main)
        self.addCleanup(box.deleteLater)
        self.assertTrue(box.windowIcon().isNull())
        inner = QtWidgets.QDialog(dialog)                                                   # a dialog of a dialog
        self.addCleanup(inner.deleteLater)
        self.assertTrue(inner.windowIcon().isNull())

    def test_flags_set_again_before_shown(self):
        dialog = QtWidgets.QDialog()
        self.addCleanup(dialog.deleteLater)
        dialog.setWindowFlags(W.Dialog)                                                     # (Qt adds a system menu)
        self.assertFalse(has(dialog, W.WindowSystemMenuHint))
        dialog.show()
        APP.processEvents()
        self.assertFalse(has(dialog, W.WindowSystemMenuHint))
        dialog.close()

    def test_windows_unchanged(self):
        window = QtWidgets.QWidget(None, W.Window)                                          # (e.g. the user manual)
        self.addCleanup(window.deleteLater)
        self.assertTrue(has(window, W.WindowSystemMenuHint))
        self.assertFalse(window_icon.to_change(window))
        child = QtWidgets.QLabel("x", window)
        self.assertEqual(child.windowType(), W.Widget)
        self.assertFalse(window_icon.to_change(child))


class MainWindowTests(unittest.TestCase):
    def test_logo_on_the_main_window_only(self):
        main = main_module.MainWindow()
        try:
            self.assertFalse(main.windowIcon().isNull())                                     # the logo
            self.assertTrue(QtWidgets.QApplication.windowIcon().isNull())                   # (not the application's)
            dialog = QtWidgets.QDialog(main)
            self.addCleanup(dialog.deleteLater)
            if os.name == "nt":                                                             # (installed on Windows)
                self.assertTrue(dialog.windowIcon().isNull())                               # a dialog: none
                self.assertFalse(has(dialog, W.WindowSystemMenuHint))
            for sub in main.mdi.subWindowList():                                            # the workspace: a blank one
                self.assertFalse(sub.windowIcon().isNull())
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()


if __name__ == "__main__":
    unittest.main()
