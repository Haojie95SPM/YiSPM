# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""What differs between Windows, macOS and Linux (user's wish: the program runs on the three), asked here by the rest
of the program.  On Windows every function here gives back what the program did before (the same fonts, keys, texts).

* **Text sizes of figures** (:func:`figure_pt`): the program and its users give them in points (journal style: numbers
  9 pt), and figures are copied and saved at 96 pixels per inch (:data:`FIGURE_DPI`): a point is 4/3 of a pixel.  Qt
  turns points into pixels with the screen's logical resolution (:func:`font_dpi`): 96 dots per inch on Windows and
  Linux, but 72 on macOS — there the texts of the figures came out a quarter smaller than asked.
* **Keys**: the key marked "delete" on a Mac keyboard is Qt's Backspace (:func:`delete_keys`); Qt's "Ctrl" is the
  Command key ⌘ there and "Alt" the Option key ⌥, so the texts that name them say so (:func:`key_names`).
* **Texts of menus**: Copy Enhanced Metafile copies vector graphics as PDF on macOS (:mod:`.macos`) and as SVG on Linux
  (:func:`platform_label`).
* **Mouse wheel** (:class:`WheelSteps`): a notch of a wheel is one step; the many small turns of a touchpad add up to
  one (a single swipe on a trackpad went through dozens of steps).
* **Fonts** (:func:`named_font`, :func:`font_note`): Arial and Times New Roman are not on every Linux computer.
* **macOS**: :class:`MacAdapter` (tooltips and status tips naming ⌘ and ⌥; the menu items kept in their menus) and
  :class:`MacStatusBar`; what Qt does not offer there (the program's name in the menu bar, PDF on the clipboard):
  :mod:`.macos`.
"""

from __future__ import annotations

import re
import sys

from PySide6 import QtCore, QtGui, QtWidgets

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
LINUX = not (WINDOWS or MAC)  # (and the other Unix systems)
# Texts shown otherwise than the program writes them (menu names, key names): the language module then translates the
# texts of the windows also in English (:func:`.language.needs_translator`)
ADAPTED_TEXTS = not WINDOWS
FIGURE_DPI = 96.0  # pixels per inch of the figures as copied and saved (Qt's device-independent pixels)


def system() -> str:
    """This system as ``sys.platform`` names it ("win32", "darwin"; "linux" for the others) — from :data:`WINDOWS` and
    :data:`MAC`, which every function here goes by."""
    return "win32" if WINDOWS else "darwin" if MAC else "linux"


# ============================================================================================== text sizes
def font_dpi() -> float:
    """The dots per inch Qt turns a font's points into pixels with: the screen's logical resolution (96 on Windows and
    Linux, 72 on macOS); 96 without a screen."""
    app = QtGui.QGuiApplication.instance()
    screen = app.primaryScreen() if app is not None else None
    dpi = screen.logicalDotsPerInchY() if screen is not None else FIGURE_DPI
    return dpi if dpi > 0 else FIGURE_DPI


def figure_pt(size):
    """A text size of a figure, ``size`` points as the program and its users write them, for Qt (``QFont``'s points,
    "pt" of a style): ``size`` itself where the screen has 96 dots per inch (Windows, Linux), larger on macOS (72), so
    that a point is 4/3 of a pixel everywhere — as figures are copied and saved (:data:`FIGURE_DPI`)."""
    dpi = font_dpi()
    if abs(dpi - FIGURE_DPI) < 1e-6:
        return size
    return size * FIGURE_DPI / dpi


# ============================================================================================== keys
def delete_keys(platform: str | None = None) -> list[QtGui.QKeySequence]:
    """The keys that remove what is chosen (a text, a profile, a mark): Delete — on macOS first the key marked "delete"
    (⌫, Qt's Backspace; Delete is fn + delete there), the one shown in the menus."""
    keys = [QtGui.QKeySequence(QtCore.Qt.Key.Key_Delete)]
    if (platform or system()) == "darwin":
        keys.insert(0, QtGui.QKeySequence(QtCore.Qt.Key.Key_Backspace))
    return keys


_KEY_NAMES = ((re.compile(r"\bCtrl\b"), "⌘"), (re.compile(r"\bAlt\b"), "⌥"))


def key_names(text: str, platform: str | None = None) -> str:
    """``text`` naming the keys as the keyboard shows them: on macOS "Ctrl" (Qt's name of the Command key) is ⌘ and
    "Alt" is ⌥ (Option); elsewhere ``text`` itself."""
    if not text or (platform or system()) != "darwin":
        return text
    for pattern, name in _KEY_NAMES:
        text = pattern.sub(name, text)
    return text


# ============================================================================================== texts of menus
# English texts of the program -> as shown outside Windows (the program's English kept: the manual, the tool bars and the
# menu search find the items by it; :mod:`.language` shows and translates these)
NON_WINDOWS_LABELS = {"Copy Enhanced &Metafile": "Copy &Vector Graphics",
                      "Copy Enhanced Metafile &With Scale": "Copy Vector Graphics &With Scale"}
# The same names without accelerators, as menu paths and pages of the manual write them (longest first)
NON_WINDOWS_NAMES = (("Copy Enhanced Metafile With Scale", "Copy Vector Graphics With Scale"),
                     ("Copy Enhanced Metafile", "Copy Vector Graphics"))


def platform_label(text: str, platform: str | None = None) -> str:
    """The English ``text`` of a menu item or a button as this system shows it (outside Windows, Copy Enhanced Metafile
    is Copy Vector Graphics: SVG there)."""
    if (platform or system()) == "win32":
        return text
    return NON_WINDOWS_LABELS.get(text, text)


def shown_text(text: str, platform: str | None = None) -> str:
    """``text`` as this system shows it: :func:`platform_label`, then :func:`key_names`."""
    return key_names(platform_label(text, platform), platform)


# ============================================================================================== mouse wheel
class WheelSteps:
    """Whole steps of the mouse wheel (the next image of a stack...): a notch of a wheel (120 eighths of a degree) is
    one step; the small turns of a touchpad or of a smooth wheel add up to one — a swipe on a Mac's trackpad sends
    dozens of small turns, each one a step before."""

    NOTCH = 120

    def __init__(self):
        self.rest = 0

    def steps(self, delta: int) -> int:
        """The whole steps (signed) of a turn of ``delta`` eighths of a degree (``event.angleDelta().y()``)."""
        if delta == 0:
            return 0
        if self.rest and (self.rest > 0) != (delta > 0):  # (turned back: the rest of the other way forgotten)
            self.rest = 0
        self.rest += delta
        count = int(self.rest / self.NOTCH)  # (towards zero)
        self.rest -= count * self.NOTCH
        return count


def wheel_factor(delta: int, per_notch: float) -> float:
    """The zoom factor of a turn of the wheel of ``delta`` eighths of a degree: ``per_notch`` per notch, in proportion
    in between (a touchpad's small turns)."""
    return per_notch ** (delta / WheelSteps.NOTCH)


# ============================================================================================== fonts
_HINTS = {"arial": QtGui.QFont.StyleHint.SansSerif, "helvetica": QtGui.QFont.StyleHint.SansSerif,
          "segoe ui": QtGui.QFont.StyleHint.SansSerif, "times new roman": QtGui.QFont.StyleHint.Serif,
          "times": QtGui.QFont.StyleHint.Serif, "cambria": QtGui.QFont.StyleHint.Serif,
          "consolas": QtGui.QFont.StyleHint.Monospace, "courier new": QtGui.QFont.StyleHint.Monospace}
_installed: dict[str, bool] = {}


def installed(family: str) -> bool:
    """Whether the font ``family`` is on this computer (by its own name, not a substitute); True when Qt knows no
    font at all (the off-screen platform of the tests: nothing to tell)."""
    if not family:
        return True
    key = family.casefold()
    if key not in _installed:
        _installed[key] = QtGui.QFontDatabase.hasFamily(family) or not QtGui.QFontDatabase.families()
    return _installed[key]


def named_font(family: str) -> QtGui.QFont:
    """``QFont(family)``; when that font is not on this computer (Arial, Times New Roman on Linux), told its kind
    (sans serif, serif, fixed width), so that the font put in its place is of the same kind (Windows: as Qt chooses,
    as before)."""
    font = QtGui.QFont(family) if family else QtGui.QFont()
    if family and not WINDOWS and not installed(family):
        font.setStyleHint(_HINTS.get(family.casefold(), QtGui.QFont.StyleHint.SansSerif))
    return font


def substitute(family: str) -> str:
    """The font drawn in place of ``family`` ("" when it is on this computer)."""
    if installed(family):
        return ""
    return QtGui.QFontInfo(named_font(family)).family() or QtGui.QGuiApplication.font().family() or "?"


FONT_NOTE = "not installed on this computer, drawn with"  # (translated: :func:`font_note`)


def font_note(family: str) -> str:
    """'Arial: not installed on this computer, drawn with Liberation Sans' for a font of the figures that is not here
    (e.g. the journal style's Arial on Linux); "" when it is."""
    drawn = substitute(family)
    if not drawn:
        return ""
    from . import language

    return f"{family}: {language.tr(FONT_NOTE)} {drawn}"


# ============================================================================================== sizes of widgets
class _ListWidth(QtCore.QObject):
    """Keeps a list ``width`` pixels wide, wider when its names need it (:func:`list_width`)."""

    def __init__(self, widget: QtWidgets.QListWidget, width: int):
        super().__init__(widget)
        self.width = width

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        if event.type() in (QtCore.QEvent.Type.Show, QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange):
            watched.setFixedWidth(max(self.width, needed_list_width(watched)))
        return False


def needed_list_width(widget: QtWidgets.QListWidget) -> int:
    """The width ``widget`` needs to show its longest name whole (its frame, and its scroll bar when it has one)."""
    if widget.count() == 0:
        return 0
    width = widget.sizeHintForColumn(0) + 2 * widget.frameWidth() + 4
    rows = sum(widget.sizeHintForRow(row) for row in range(widget.count()))
    if (widget.verticalScrollBarPolicy() != QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            and rows + 2 * widget.frameWidth() > widget.height()):
        width += widget.verticalScrollBar().sizeHint().width()
    return width


def list_width(widget: QtWidgets.QListWidget, width: int) -> None:
    """``widget`` (a list of pages, of axes...) ``width`` pixels wide as the program lays it out — wider when shown if
    a name would be cut off (the larger fonts of macOS and Linux; on Windows the names fit)."""
    widget.setFixedWidth(width)
    keeper = widget.findChild(_ListWidth, options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly)
    if keeper is None:  # (given again, e.g. by a dialog made from another: one keeper, the last width)
        widget.installEventFilter(_ListWidth(widget, width))
    else:
        keeper.width = width


# ============================================================================================== macOS
class MacAdapter(QtCore.QObject):
    """macOS (installed on the application by :func:`install`):

    * the tooltips and status tips name the keys as a Mac keyboard shows them (⌘, ⌥: :func:`key_names`), and so do the
      texts written as rich text (the translator, :mod:`.language`, takes care of the others);
    * every menu item stays in its menu: Qt would move an item whose text starts with "Settings", "Options", "About",
      "Quit"... to the application's menu (from any menu: a recent file named so too), and the manual says where each
      one is."""

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        kind = event.type()
        if kind == QtCore.QEvent.Type.ToolTip and isinstance(watched, QtWidgets.QWidget):
            tip = watched.toolTip()
            shown = key_names(tip, "darwin")
            if shown != tip:
                QtWidgets.QToolTip.showText(event.globalPos(), shown, watched)
                return True
        elif kind == QtCore.QEvent.Type.StatusTip:
            tip = event.tip()
            shown = key_names(tip, "darwin")
            if shown != tip:
                QtCore.QCoreApplication.sendEvent(watched, QtGui.QStatusTipEvent(shown))
                return True
        elif kind == QtCore.QEvent.Type.ActionAdded and isinstance(watched, QtWidgets.QMenu):
            action = event.action()
            if action is not None and action.menuRole() == QtGui.QAction.MenuRole.TextHeuristicRole:
                action.setMenuRole(QtGui.QAction.MenuRole.NoRole)
        elif kind in (QtCore.QEvent.Type.Polish, QtCore.QEvent.Type.Show) and isinstance(watched, QtWidgets.QLabel):
            text = watched.text()
            if "<" in text and (watched.textFormat() == QtCore.Qt.TextFormat.RichText or ">" in text):
                shown = key_names(text, "darwin")
                if shown != text:
                    watched.setText(shown)
        return False


class MacStatusBar(QtWidgets.QStatusBar):
    """The main window's status bar on macOS: the messages the program writes name the keys as a Mac keyboard does."""

    def showMessage(self, text: str, timeout: int = 0) -> None:  # noqa: N802 (Qt name)
        super().showMessage(key_names(text, "darwin"), timeout)


_adapter: MacAdapter | None = None


def install(app: QtWidgets.QApplication | None = None, platform: str | None = None) -> MacAdapter | None:
    """What this system needs on the application, once (macOS: :class:`MacAdapter`; elsewhere nothing)."""
    global _adapter
    if (platform or system()) != "darwin":
        return None
    if _adapter is None:
        app = app or QtWidgets.QApplication.instance()
        _adapter = MacAdapter(app)
        app.installEventFilter(_adapter)
    return _adapter
