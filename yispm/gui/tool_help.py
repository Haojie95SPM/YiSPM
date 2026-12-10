# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Help button of a tool's window: a short guide — what the tool does, how to use it, what it is good for — in
a small window beside the tool (Terraces & Step Height, Grain Analysis, Mask Editor, Remove Scars)."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

HELP_TIP = "What this window does, how to use it and what it is good for"
HELP_NAME = "tool_help"  # (the object name of the help window: one per tool window)


def show_tool_help(parent: QtWidgets.QWidget, title: str, text: str) -> QtWidgets.QDialog:
    """``text`` (rich text) in a window "``title`` — Help" over ``parent``.  It does not block the tool (the settings
    can be tried while reading it); Help again brings the same window to the front."""
    window = parent.findChild(QtWidgets.QDialog, HELP_NAME, QtCore.Qt.FindChildOption.FindDirectChildrenOnly)
    if window is None:
        window = QtWidgets.QDialog(parent)
        window.setObjectName(HELP_NAME)
        window.setWindowTitle(f"{title} — Help")
        browser = QtWidgets.QTextBrowser()
        browser.setOpenLinks(False)
        browser.setHtml(text)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(window.close)
        layout = QtWidgets.QVBoxLayout(window)
        layout.addWidget(browser)
        layout.addWidget(buttons)
        window.resize(560, 600)
    window.show()
    window.raise_()
    window.activateWindow()
    return window
