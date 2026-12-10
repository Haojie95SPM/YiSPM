# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The program's logo on its main window only (user's wish): the dialogs and the other windows show no icon in their
title bar.

* :func:`program_logo`: the logo (``resources/YiSPM-Logo.svg``) drawn sharp at every usual size — set on the main window
  alone (no longer on the whole application: every window would show it).
* :func:`blank_icon`: an empty icon (the windows of the workspace: Qt would draw a default one there).
* :class:`DialogsWithoutIcon`: on Windows a window without an icon of its own still gets one in its title bar (a blank
  window), but a dialog without a "system menu" gets none — its close button (and minimize, maximize, if it has them)
  kept.  Every dialog is made so just after it is constructed, before Windows creates its window: the program's dialogs
  and Qt's own (messages, colours, texts asked...).  It is also given an empty icon of its own: a dialog of the main
  window would take the logo from it (Qt gives a window without an icon the icon of the window it belongs to).  The
  user manual keeps its own icon (a window, not a dialog).
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtSvg

LOGO_FILE = Path(__file__).resolve().parent / "resources" / "YiSPM-Logo.svg"
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)  # pixels: title bar, task bar, About box
_W = QtCore.Qt.WindowType


def program_logo() -> QtGui.QIcon:
    """The program's logo, drawn sharp at every usual icon size; an empty icon if the file is missing."""
    renderer = QtSvg.QSvgRenderer(str(LOGO_FILE))
    icon = QtGui.QIcon()
    if not renderer.isValid():
        return icon
    for size in ICON_SIZES:
        pixmap = QtGui.QPixmap(size, size)
        pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        renderer.render(painter, QtCore.QRectF(0, 0, size, size))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def blank_icon() -> QtGui.QIcon:
    """An empty (transparent) icon: for the windows of the workspace, whose title bars Qt draws itself."""
    blank = QtGui.QPixmap(16, 16)
    blank.fill(QtCore.Qt.GlobalColor.transparent)
    return QtGui.QIcon(blank)


def without_system_menu(flags: QtCore.Qt.WindowType) -> QtCore.Qt.WindowType:
    """A dialog's window flags without the system menu (no icon on Windows), its title and close button kept (and its
    minimize / maximize buttons, if it has them)."""
    return (flags & ~_W.WindowSystemMenuHint) | _W.CustomizeWindowHint | _W.WindowTitleHint | _W.WindowCloseButtonHint


def to_change(widget) -> bool:
    """A dialog with a system menu, its window not created yet (the window class, with or without an icon, is chosen
    when the window is created)."""
    return (widget.isWidgetType() and widget.windowType() == _W.Dialog
            and bool(widget.windowFlags() & _W.WindowSystemMenuHint)
            and not widget.testAttribute(QtCore.Qt.WidgetAttribute.WA_WState_Created))


class DialogsWithoutIcon(QtCore.QObject):
    """Every dialog without a system menu and with an empty icon of its own (no icon in its title bar, on Windows):
    when it is constructed (its Create event, sent before its window is made), and again if its window flags are set
    anew before it is shown."""

    EVENTS = (QtCore.QEvent.Type.Create, QtCore.QEvent.Type.ParentChange)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        if event.type() in self.EVENTS and to_change(watched):
            watched.overrideWindowFlags(without_system_menu(watched.windowFlags()))  # (its window not made yet)
            if not watched.windowIcon().isNull() and watched.parentWidget() is not None:
                watched.setWindowIcon(QtGui.QIcon())  # (else the main window's logo, taken from its parent)
        return False


_filter: DialogsWithoutIcon | None = None


def install(app=None, platform: str = sys.platform) -> DialogsWithoutIcon | None:
    """The dialogs without an icon, once for the application — on Windows (elsewhere a window without an icon of its
    own shows none, or the system chooses)."""
    global _filter
    if platform != "win32":
        return None
    if _filter is None:
        app = app or QtCore.QCoreApplication.instance()
        _filter = DialogsWithoutIcon(app)
        app.installEventFilter(_filter)
    return _filter
