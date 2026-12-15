# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The colour theme of the program (View ▸ Theme; user's wish): **Auto** (light or dark as the system is set, and
following it when it changes), **Light**, **Dark**, **Light / Dark Schedule** (light and dark by a schedule: the time
each one starts, :class:`ScheduleDialog`, followed while the program runs; called "Custom" before) or **Custom design**
(the colour of every part chosen, and the workspace's background — a colour or a picture: :mod:`.custom_design`).

The theme is the colour scheme of Qt's own style (:meth:`QStyleHints.setColorScheme`): windows, menus, tool bars,
dialogs and their controls change together.  The graphs and maps follow it with the program's colours of their own —
dark with the dark theme, their copies light (:mod:`.graph_colours`, View ▸ Theme ▸ Graph Colours; user's wish):
:class:`ThemeAdapter` gives them the colours of the scheme at every change.  Texts given a colour of their own for a light background — the grey hints, dark red warnings, brown
and dark blue notes — are lightened while the scheme is dark (:class:`ThemeAdapter`: every widget, also those made
later), back to their colour in a light scheme; a text on a background of its own (a yellow note…) keeps its colours.

Linux: some desktops do not let a program choose its scheme (Qt's request goes unheard, the windows stay as the
system's).  Light and Dark then give the windows the colours of the Light or Dark custom design's preset
(:func:`_stand_in`: colours only, Qt's own style kept); Windows and macOS follow the request.
"""

from __future__ import annotations

import re

from PySide6 import QtCore, QtGui, QtWidgets

from . import custom_design, portable

SETTINGS_KEY = "view/theme"
THEMES = {"auto": ("Auto", "As the system is set (light or dark), following it when it changes"),
          "light": ("Light", "Light windows, menus and dialogs"),
          "dark": ("Dark", "Dark windows, menus and dialogs (the graphs and maps keep their colours)"),
          "scheduled": ("Light / Dark Schedule...", "Light and dark by a schedule: the time the light theme starts "
                                                    "and the time the dark one starts"),
          "design": ("Custom design...", "The colour of every part of the program chosen (windows, fields, buttons, "
                                         "selection, menu bar, menus, tool bars, status bar, tooltips, tabs, scroll "
                                         "bars...) and the workspace's background: a colour or a picture of your own")}
DEFAULT_THEME = "light"  # the first start on a computer (user's wish; then as chosen, kept: MainWindow)
LEGACY_THEMES = {"custom": "scheduled"}  # (the schedule was called "Custom" before: kept when read again)
# The schedule of the Light / Dark Schedule theme (user's wish): the times the light and the dark themes start
LIGHT_FROM_KEY = "view/theme_light_from"
DARK_FROM_KEY = "view/theme_dark_from"
DEFAULT_LIGHT_FROM, DEFAULT_DARK_FROM = "07:00", "19:00"
TIME_FORMAT = "HH:mm"
ORIGINAL = "yispm_light_style_sheet"  # (the property keeping a widget's style sheet as written)

# Colours written for a light background -> their counterpart on a dark one (lowercase, without spaces)
_DARK = {
    # grey texts (hints, notes)
    "#555": "#b4b4b4", "#555555": "#b4b4b4", "#444": "#c0c0c0", "#404040": "#c0c0c0", "#666": "#ababab",
    "#777": "#a6a6a6", "#888": "#a0a0a0", "#222222": "#e0e0e0", "#3c4650": "#c4ccd6", "#5c6670": "#b0b8c2",
    "#6b7480": "#a8b0ba", "#2a2f36": "#d8dde4", "#1e1e1e": "#e8e8e8",
    # dark reds (warnings, errors)
    "#b00000": "#ff7070", "#b00020": "#ff6f86", "#b40000": "#ff7070", "#a00000": "#ff7070", "#c0392b": "#ff8a7a",
    # browns and oranges
    "#a05a00": "#f0b060", "#a05000": "#f0aa55", "#b35900": "#f5b066", "#805000": "#e0b060", "#7a5200": "#e0b870",
    "#503000": "#e0c080", "#6a2c00": "#f0a070",
    # dark blues
    "#17375e": "#8fb8f0", "#305080": "#90b4e8", "#1030c0": "#8aa8ff", "#1a5fb4": "#86b4f4",
}
_COLOUR = re.compile(r"(?<![-\w])color\s*:\s*(#[0-9a-fA-F]{3,6})\b")
_BACKGROUND = re.compile(r"background(-color)?\s*:", re.IGNORECASE)


def saved_theme(settings: QtCore.QSettings) -> str:
    """The theme kept in ``settings`` (:data:`THEMES`; the older names read as their new ones)."""
    name = str(settings.value(SETTINGS_KEY, DEFAULT_THEME) or DEFAULT_THEME)
    name = LEGACY_THEMES.get(name, name)
    return name if name in THEMES else DEFAULT_THEME


def scheme(name: str) -> QtCore.Qt.ColorScheme:
    return {"light": QtCore.Qt.ColorScheme.Light, "dark": QtCore.Qt.ColorScheme.Dark}.get(
        name, QtCore.Qt.ColorScheme.Unknown)


# The scheme whose colours stand in for the system's ("light", "dark"; None: the system's own) — :func:`_stand_in`
_stand: dict[str, str | None] = {"scheme": None}


def is_dark() -> bool:
    """Whether the scheme in use is dark (the theme chosen, or the system's with Auto)."""
    if _stand["scheme"] is not None:
        return _stand["scheme"] == "dark"
    hints = QtGui.QGuiApplication.styleHints()
    if hints.colorScheme() == QtCore.Qt.ColorScheme.Dark:
        return True
    window = QtGui.QGuiApplication.palette().color(QtGui.QPalette.ColorRole.Window)
    return window.lightnessF() < 0.4


def dark_style_sheet(sheet: str) -> str:
    """``sheet`` with the text colours written for a light background lightened (unchanged when it gives a background
    of its own: its texts are written for it)."""
    if not sheet or _BACKGROUND.search(sheet):
        return sheet
    return _COLOUR.sub(lambda m: f"color:{_DARK.get(m.group(1).lower(), m.group(1))}", sheet)


class ThemeAdapter(QtCore.QObject):
    """The style sheets of the widgets adapted to the scheme in use: watched as each widget is polished (shown the
    first time) and when its style sheet changes, all of them again when the scheme changes."""

    def __init__(self, app: QtWidgets.QApplication):
        super().__init__(app)
        self._busy = False
        self.dark = is_dark()
        app.installEventFilter(self)
        QtGui.QGuiApplication.styleHints().colorSchemeChanged.connect(self.refresh)

    def eventFilter(self, watched, event):  # noqa: N802 (Qt name)
        if event.type() in (QtCore.QEvent.Type.Polish, QtCore.QEvent.Type.StyleChange) and not self._busy \
                and isinstance(watched, QtWidgets.QWidget):
            if event.type() == QtCore.QEvent.Type.Polish and custom_design.in_use():
                self._busy = True
                try:
                    custom_design.dress(watched)  # (a menu, bar, header or tooltip made since: the design's colours)
                finally:
                    self._busy = False
            self.adapt(watched)
        return False

    def adapt(self, widget: QtWidgets.QWidget) -> None:
        """``widget``'s style sheet as written (light scheme) or lightened (dark)."""
        try:
            sheet = widget.styleSheet()
        except RuntimeError:  # (a widget being deleted)
            return
        original = widget.property(ORIGINAL)
        if original is not None and sheet not in (original, dark_style_sheet(original)):
            original = None  # (the widget was given another style sheet since)
        if original is None:
            if not sheet or "color" not in sheet:
                return
            original = sheet
            widget.setProperty(ORIGINAL, original)
        wanted = dark_style_sheet(original) if self.dark else original
        if wanted != sheet:
            self._busy = True
            try:
                widget.setStyleSheet(wanted)
            finally:
                self._busy = False

    def refresh(self, *_args) -> None:
        """The scheme changed: every widget's style sheet again (those taking the palette's colours, "palette(base)",
        set again so that they take the new ones), the graphs' and maps' colours (:func:`.graph_colours.refresh`)."""
        from . import graph_colours

        self.dark = is_dark()
        graph_colours.refresh(self.dark)
        for widget in QtWidgets.QApplication.allWidgets():
            self.adapt(widget)
            try:
                sheet = widget.styleSheet()
            except RuntimeError:
                continue
            if "palette(" in sheet:
                self._busy = True
                try:
                    widget.setStyleSheet("")
                    widget.setStyleSheet(sheet)
                finally:
                    self._busy = False


_adapter: ThemeAdapter | None = None


def install(app: QtWidgets.QApplication | None = None) -> ThemeAdapter:
    """The adapter of the style sheets (once for the application)."""
    global _adapter
    if _adapter is None:
        _adapter = ThemeAdapter(app or QtWidgets.QApplication.instance())
    return _adapter


def apply_theme(name: str, design: custom_design.Design | None = None) -> bool:
    """The theme ``name`` (:data:`THEMES`; "light" or "dark" for the schedule) for the whole program — "design": the
    custom ``design`` (the one kept in the settings when None); True if the scheme in use is now dark."""
    adapter = install()
    _stand_in(None)
    if name == "design":
        custom_design.apply_design(design if design is not None else custom_design.load(QtCore.QSettings()))
        QtWidgets.QApplication.processEvents()
        adapter.refresh()
        return adapter.dark
    custom_design.clear_design()
    hints = QtGui.QGuiApplication.styleHints()
    if name in ("light", "dark"):
        hints.setColorScheme(scheme(name))
    else:
        hints.unsetColorScheme()  # (Auto: the system's, and its changes)
    QtWidgets.QApplication.processEvents()
    if name in ("light", "dark") and portable.LINUX and not _windows_are(name):
        _stand_in(name)  # (the desktop did not let the program choose: the program's own colours)
    adapter.refresh()
    return adapter.dark


def _windows_are(name: str) -> bool:
    """Whether the windows' colours are of the scheme ``name`` ("light" or "dark")."""
    window = QtGui.QGuiApplication.palette().color(QtGui.QPalette.ColorRole.Window)
    return (window.lightnessF() < 0.4) == (name == "dark")


def _stand_in(name: str | None) -> None:
    """The colours of the custom design's preset "Light" or "Dark" (``name``) for every window, in place of the
    system's that did not follow the scheme chosen (Linux); None: the system's colours again (if they were replaced)."""
    app = QtWidgets.QApplication.instance()
    if name is None:
        if _stand["scheme"] is not None and app is not None:
            _stand["scheme"] = None
            app.setPalette(QtGui.QPalette())
        return
    preset = "Dark" if name == "dark" else "Light"
    app.setPalette(custom_design.palette(custom_design.Design(colours=dict(custom_design.PRESETS[preset]),
                                                              preset=preset)))
    _stand["scheme"] = name


def _time(text, default: str) -> QtCore.QTime:
    time = QtCore.QTime.fromString(str(text or ""), TIME_FORMAT)
    return time if time.isValid() else QtCore.QTime.fromString(default, TIME_FORMAT)


def schedule(settings: QtCore.QSettings) -> tuple[QtCore.QTime, QtCore.QTime]:
    """The schedule of the Light / Dark Schedule theme: the times the light and the dark themes start."""
    return (_time(settings.value(LIGHT_FROM_KEY, DEFAULT_LIGHT_FROM), DEFAULT_LIGHT_FROM),
            _time(settings.value(DARK_FROM_KEY, DEFAULT_DARK_FROM), DEFAULT_DARK_FROM))


def save_schedule(settings: QtCore.QSettings, light_from: QtCore.QTime, dark_from: QtCore.QTime) -> None:
    settings.setValue(LIGHT_FROM_KEY, light_from.toString(TIME_FORMAT))
    settings.setValue(DARK_FROM_KEY, dark_from.toString(TIME_FORMAT))


def scheduled(light_from: QtCore.QTime, dark_from: QtCore.QTime, now: QtCore.QTime | None = None) -> str:
    """The theme ("light" or "dark") the schedule gives at ``now`` (the clock's time when None): light from
    ``light_from`` until ``dark_from``, dark from then until ``light_from`` — over midnight either way."""
    now = QtCore.QTime.currentTime() if now is None else now
    minutes = [t.hour() * 60 + t.minute() for t in (light_from, dark_from, now)]
    light, dark, at = minutes
    if light == dark:
        return "light"  # (no time for the dark theme)
    if light < dark:
        return "light" if light <= at < dark else "dark"
    return "dark" if dark <= at < light else "light"


class ScheduleDialog(QtWidgets.QDialog):
    """View ▸ Theme ▸ Light / Dark Schedule: the time the light theme starts and the time the dark one starts (user's
    wish)."""

    def __init__(self, light_from: QtCore.QTime, dark_from: QtCore.QTime, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Light / dark schedule")
        self.setMinimumWidth(380)
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel("The light theme from one time of the day, the dark one from another — each until "
                                 "the other starts (over midnight too).  Followed while the program runs.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QtWidgets.QFormLayout()
        self.edit_light = QtWidgets.QTimeEdit(light_from)
        self.edit_dark = QtWidgets.QTimeEdit(dark_from)
        for edit, tip in ((self.edit_light, "The time the light theme starts (hours:minutes, 24 h)"),
                          (self.edit_dark, "The time the dark theme starts (hours:minutes, 24 h)")):
            edit.setDisplayFormat(TIME_FORMAT)
            edit.setToolTip(tip)
            edit.timeChanged.connect(self._update)
        form.addRow("Light theme from:", self.edit_light)
        form.addRow("Dark theme from:", self.edit_dark)
        layout.addLayout(form)
        self.label_now = QtWidgets.QLabel()
        self.label_now.setWordWrap(True)
        layout.addWidget(self.label_now)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self._update()

    def times(self) -> tuple[QtCore.QTime, QtCore.QTime]:
        """The times the light and the dark themes start."""
        return self.edit_light.time(), self.edit_dark.time()

    def _update(self, *_args) -> None:
        light_from, dark_from = self.times()
        same = (light_from.hour(), light_from.minute()) == (dark_from.hour(), dark_from.minute())
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(not same)
        if same:
            self.label_now.setStyleSheet("color:#b00000;")
            self.label_now.setText("The two times must differ.")
            return
        self.label_now.setStyleSheet("color:#555;")
        now = QtCore.QTime.currentTime()
        self.label_now.setText(f"Now ({now.toString(TIME_FORMAT)}): the {scheduled(light_from, dark_from, now)} "
                               "theme.")


def light_palette() -> QtGui.QPalette:
    """A light palette whatever the theme (for documents: the user manual's pages are written for a light page)."""
    palette = QtGui.QPalette()
    roles = QtGui.QPalette.ColorRole
    for role, colour in ((roles.Window, "#f3f3f3"), (roles.WindowText, "#000000"), (roles.Base, "#ffffff"),
                         (roles.AlternateBase, "#f5f5f5"), (roles.Text, "#000000"), (roles.Button, "#f0f0f0"),
                         (roles.ButtonText, "#000000"), (roles.Highlight, "#0067c0"),
                         (roles.HighlightedText, "#ffffff"), (roles.Link, "#0067c0"),
                         (roles.LinkVisited, "#68217a"), (roles.ToolTipBase, "#ffffdc"),
                         (roles.ToolTipText, "#000000"), (roles.PlaceholderText, "#707070")):
        palette.setColor(role, QtGui.QColor(colour))
    return palette
