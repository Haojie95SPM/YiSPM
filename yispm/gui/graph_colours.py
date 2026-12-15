# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The colours of the graphs and maps (View ▸ Theme ▸ Graph Colours, user's wish): the program's colours of their
background, axis lines and ticks, numbers, titles and grid lines — one set for the light theme (white, black: as
always) and one for the dark theme (dark grey, light grey), each set as wished, and whether the graphs turn dark with
the dark theme (on at first) and whether their copies and saved pictures keep the light colours (on at first: figures
for papers and slides).

What follows them is what the program colours itself — its *Auto* colours: the parts of a graph or map that nobody
gave a colour.  A colour chosen in Curve drawn settings or Image drawn settings stays as chosen (on a map, the lines,
numbers and titles left on Auto then contrast with the background chosen).

How it works, without a change where each graph is made:

* :class:`Watcher` — every pyqtgraph view (graphs, maps, colour bars, previews of the tool windows) is taken in as it
  is shown the first time (polished) and given the colours in use (:func:`apply`); all of them again when the theme
  or the colours change (:func:`refresh`, called by :class:`.theme.ThemeAdapter` at every change of the scheme).
* :func:`apply` — a view that dresses itself (a map: :meth:`.ImagePlot.apply_graph_colours`; a graph with Curve drawn
  settings: :func:`.curve_style.refresh_colours`, through :func:`set_curve_styler`) does it with the colours given;
  another view gets them where it has the program's colours (:func:`_plain`: its background, the lines, ticks, numbers
  and titles of its axes, its titles, the names of its legend — a colour that is one of the program's colours, of
  either set, is the program's: others were given on purpose and stay).  The program's own black marks on graphs
  (the mean curve, the lines of Measure two points…) are marked with :func:`ink` and take the colour of the lines.
* :func:`copy_colours` — while a view is copied or saved (:func:`.clipboard.export_look`), the colours of the copies.
* :func:`of` — the colours a view shows (those in use for a view not dressed yet): what the dressing code resolves
  *Auto* with.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import traceback
import weakref

import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

SETTINGS_KEY = "view/graph_colours"
ROLES = ("background", "lines", "numbers", "titles", "grid")
ROLE_TEXT = {"background": "Background", "lines": "Axis lines and ticks", "numbers": "Numbers",
             "titles": "Titles", "grid": "Grid lines"}

Colour = tuple[int, int, int]


@dataclasses.dataclass(frozen=True)
class GraphColours:
    """One set of the program's colours of graphs and maps (r, g, b)."""

    background: Colour = (255, 255, 255)
    lines: Colour = (0, 0, 0)     # the axis lines and ticks — and the program's own black marks (:func:`ink`)
    numbers: Colour = (0, 0, 0)   # the numbers of the axes (and the colour bar's)
    titles: Colour = (0, 0, 0)    # the titles of the axes, of the graphs, the names of the legends
    grid: Colour = (0, 0, 0)      # the grid lines (drawn faint: their opacity) and the ticks of Curve drawn settings

    def to_dict(self) -> dict:
        return {role: list(getattr(self, role)) for role in ROLES}

    @classmethod
    def from_dict(cls, values, default: "GraphColours") -> "GraphColours":
        values = values if isinstance(values, dict) else {}
        colours = {}
        for role in ROLES:
            try:
                colours[role] = tuple(min(255, max(0, int(v))) for v in values[role])[:3]
                if len(colours[role]) != 3:
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                colours[role] = getattr(default, role)
        return cls(**colours)

    def is_dark(self) -> bool:
        return luminance(self.background) < 128


LIGHT = GraphColours()  # the program's colours as they always were (and of the copies)
DARK = GraphColours(background=(32, 33, 36), lines=(205, 205, 205), numbers=(220, 220, 220), titles=(232, 232, 232),
                    grid=(205, 205, 205))


def luminance(colour) -> float:
    """The luminance of ``colour`` (r, g, b) as the eye weighs red, green and blue: 0 … 255."""
    r, g, b = colour[:3]
    return 0.299 * r + 0.587 * g + 0.114 * b


@dataclasses.dataclass
class Settings:
    """View ▸ Theme ▸ Graph Colours: the two sets and the two choices (kept with QSettings)."""

    light: GraphColours = LIGHT
    dark: GraphColours = DARK
    follow_theme: bool = True   # the graphs and maps dark with the dark theme
    light_copies: bool = True   # their copies and saved pictures in the light colours, whatever the theme

    def to_dict(self) -> dict:
        return {"light": self.light.to_dict(), "dark": self.dark.to_dict(), "follow_theme": self.follow_theme,
                "light_copies": self.light_copies}

    @classmethod
    def from_dict(cls, values) -> "Settings":
        values = values if isinstance(values, dict) else {}
        return cls(light=GraphColours.from_dict(values.get("light"), LIGHT),
                   dark=GraphColours.from_dict(values.get("dark"), DARK),
                   follow_theme=bool(values.get("follow_theme", True)),
                   light_copies=bool(values.get("light_copies", True)))


def load(store: QtCore.QSettings) -> Settings:
    try:
        return Settings.from_dict(json.loads(str(store.value(SETTINGS_KEY, "") or "{}")))
    except (ValueError, TypeError):
        return Settings()


def save(store: QtCore.QSettings, settings: Settings) -> None:
    store.setValue(SETTINGS_KEY, json.dumps(settings.to_dict()))


# ----------------------------------------------------------------------------------------------------- the state
_state = {"settings": Settings(), "dark_theme": False}
_views: "weakref.WeakSet" = weakref.WeakSet()  # the views taken in (shown at least once)
_curve_stylers: list = []  # functions(view) -> bool: a graph that dresses itself (Curve drawn settings)


class _Notifier(QtCore.QObject):
    changed = QtCore.Signal()  # the colours in use changed (the theme, or View ▸ Theme ▸ Graph Colours)


_notifier: _Notifier | None = None


def notifier() -> _Notifier:
    global _notifier
    if _notifier is None:
        _notifier = _Notifier()
    return _notifier


def settings() -> Settings:
    return _state["settings"]


def current() -> GraphColours:
    """The colours of graphs and maps in use: the dark set with the dark theme (unless graphs keep the light one),
    else the light set."""
    chosen = _state["settings"]
    return chosen.dark if chosen.follow_theme and _state["dark_theme"] else chosen.light


def for_copies() -> GraphColours:
    """The colours of copies and saved pictures: the light set (unless copies are as shown)."""
    chosen = _state["settings"]
    return chosen.light if chosen.light_copies else current()


def of(view) -> GraphColours:
    """The colours ``view`` shows (given by :func:`apply`), else those in use: what its own dressing resolves Auto
    with."""
    given = getattr(view, "_graph_colours", None) if view is not None else None
    return given if isinstance(given, GraphColours) else current()


def known(role: str) -> list[QtGui.QColor]:
    """The program's colours of ``role`` in either set (the light and the dark ones, as set and at first)."""
    chosen = _state["settings"]
    colours = {getattr(palette, role) for palette in (LIGHT, DARK, chosen.light, chosen.dark)}
    if role in ("lines", "numbers", "titles"):  # (pyqtgraph's foreground: one colour for the three)
        colours |= {getattr(palette, other) for palette in (LIGHT, DARK, chosen.light, chosen.dark)
                    for other in ("lines", "numbers", "titles")}
    return [QtGui.QColor(*colour) for colour in colours]


def _is_known(colour: QtGui.QColor | None, role: str) -> bool:
    if colour is None:
        return True
    rgb = colour.getRgb()[:3]
    return any(c.getRgb()[:3] == rgb for c in known(role))


def set_curve_styler(styler) -> None:
    """``styler(view) -> bool``: dresses a graph with Curve drawn settings in the colours it shows (:func:`of`),
    True if it did (:mod:`.curve_style`, which this module cannot import)."""
    if styler not in _curve_stylers:
        _curve_stylers.append(styler)


# --------------------------------------------------------------------------------------------------- applying
def usable(view) -> bool:
    """``view`` can still be dressed: not deleted, and — a graph — not closed by pyqtgraph (its ``close`` takes its
    plot away but leaves the widget)."""
    try:
        if isinstance(view, pg.PlotWidget) and view.plotItem is None:
            return False
        return view.scene() is not None
    except RuntimeError:  # (deleted)
        return False


def apply(view, colours: GraphColours | None = None) -> None:
    """``view`` in ``colours`` (default: those in use): its own dressing, or the program's colours of its parts."""
    colours = colours or current()
    if not usable(view):
        _views.discard(view)
        return
    try:
        view._graph_colours = colours
        own = getattr(view, "apply_graph_colours", None)
        if own is not None:
            own(colours)
        else:
            _plain(view, colours)
            for styler in _curve_stylers:
                styler(view)
        _ink_items(view, colours)
        view.viewport().update()
    except RuntimeError:  # (a view being deleted)
        _views.discard(view)


def _plain(view, colours: GraphColours) -> None:
    """The program's colours of a view nobody dresses: its background, and the lines, ticks, numbers and titles of
    its axes, its titles, the names of its legends — where they are the program's colours (of either set)."""
    if _is_known(view.backgroundBrush().color(), "background"):
        view.setBackground(QtGui.QColor(*colours.background))
    scene = view.scene()
    if scene is None:
        return
    lines, numbers, titles = (QtGui.QColor(*getattr(colours, role)) for role in ("lines", "numbers", "titles"))
    for item in scene.items():
        if isinstance(item, pg.AxisItem):
            _plain_axis(item, lines, numbers, titles)
        elif isinstance(item, pg.LabelItem):
            colour = item.opts.get("color")
            if colour is None or _is_known(pg.mkColor(colour), "titles"):
                item.opts["color"] = titles.name()
                item.setText(item.text)
        elif isinstance(item, pg.LegendItem):
            colour = item.opts.get("labelTextColor")
            if colour is None or _is_known(pg.mkColor(colour), "titles"):
                item.setLabelTextColor(titles)


def _plain_axis(axis: pg.AxisItem, lines: QtGui.QColor, numbers: QtGui.QColor, titles: QtGui.QColor) -> None:
    """An axis on the program's colours: its line and ticks, numbers and title (made explicit: pyqtgraph's own
    default follows one colour for the whole program, a view copied in other colours must not)."""
    label = axis.labelStyle.get("color")
    if axis._pen is None or _is_known(axis._pen.color(), "lines"):
        pen = QtGui.QPen(axis._pen) if axis._pen is not None else pg.mkPen(lines)
        pen.setColor(lines)
        axis._pen = pen
    if axis._tickPen is not None and _is_known(axis._tickPen.color(), "lines"):
        pen = QtGui.QPen(axis._tickPen)
        pen.setColor(lines)
        axis._tickPen = pen
    if axis._textPen is None or _is_known(axis._textPen.color(), "numbers"):
        pen = QtGui.QPen(axis._textPen) if axis._textPen is not None else pg.mkPen(numbers)
        pen.setColor(numbers)
        axis._textPen = pen
    if label is None or _is_known(pg.mkColor(label), "titles"):
        axis.labelStyle["color"] = titles.name()
    axis._updateLabel()
    axis.picture = None
    axis.update()


def ink(item, view=None):
    """``item`` (a curve, a line) drawn in the program's black — the mean curve, the lines of Measure two points… —
    marked to take the colour of the axis lines (:attr:`GraphColours.lines`): now (of ``view``, default the view
    showing it) and whenever its view's colours change.  Returns ``item``."""
    item._graph_ink = True
    if view is None:
        scene = item.scene()
        views = scene.views() if scene is not None else []
        view = views[0] if views else None
    _recolour(item, QtGui.QColor(*of(view).lines))
    return item


def _ink_items(view, colours: GraphColours) -> None:
    scene = view.scene()
    if scene is None:
        return
    colour = QtGui.QColor(*colours.lines)
    for item in scene.items():
        if getattr(item, "_graph_ink", False):
            _recolour(item, colour)


def _recolour(item, colour: QtGui.QColor) -> None:
    """The pen of ``item`` (a curve or a line) in ``colour``, its width and style kept."""
    if isinstance(item, pg.InfiniteLine):
        pen = QtGui.QPen(item.pen)
        pen.setColor(colour)
        item.setPen(pen)
        return
    opts = getattr(item, "opts", None)
    if not isinstance(opts, dict) or opts.get("pen") is None:
        return
    pen = QtGui.QPen(pg.mkPen(opts["pen"]))
    if pen.style() == QtCore.Qt.PenStyle.NoPen:
        return
    pen.setColor(colour)
    item.setPen(pen)
    if hasattr(item, "_window_pen"):  # (Curve drawn settings: the window's own look of the curve)
        item._window_pen = QtGui.QPen(pen)


# ---------------------------------------------------------------------------------------------- following them
def refresh(dark: bool | None = None) -> None:
    """The colours in use again — the theme now ``dark`` (or as it was) — on every view taken in (not those being
    copied), and as pyqtgraph's defaults (the axes, labels and legends made from now on)."""
    if dark is not None:
        _state["dark_theme"] = bool(dark)
    _watch()
    colours = current()
    pg.setConfigOptions(background=colours.background, foreground=colours.lines)
    for view in list(_views):
        if getattr(view, "_copy_depth", 0):
            continue
        _apply_safely(view, colours)
    notifier().changed.emit()


def _apply_safely(view, colours: GraphColours) -> None:
    """:func:`apply`, a view that fails left out (said on the console): the theme and the other views go on."""
    try:
        apply(view, colours)
    except Exception:  # noqa: BLE001 (a view half taken apart must not stop a change of theme)
        _views.discard(view)
        traceback.print_exc()


def set_settings(chosen: Settings, store: QtCore.QSettings | None = None) -> None:
    """View ▸ Theme ▸ Graph Colours: the sets and choices (kept in ``store``), in use at once."""
    _state["settings"] = chosen
    if store is not None:
        save(store, chosen)
    refresh()


def take_in(view) -> None:
    """``view`` follows the colours (given them now)."""
    if view not in _views and usable(view):
        _views.add(view)
        _apply_safely(view, current())


class Watcher(QtCore.QObject):
    """Takes in every pyqtgraph view as it is shown the first time (polished)."""

    def eventFilter(self, watched, event):  # noqa: N802 (Qt name)
        if event.type() == QtCore.QEvent.Type.Polish and isinstance(watched, pg.GraphicsView):
            take_in(watched)
        return False


_watcher: Watcher | None = None


def _watch() -> None:
    """The views taken in as they are shown (once for the application)."""
    global _watcher
    app = QtWidgets.QApplication.instance()
    if _watcher is None and app is not None:
        _watcher = Watcher(app)
        app.installEventFilter(_watcher)


def install(store: QtCore.QSettings | None = None, dark: bool | None = None) -> None:
    """The graphs and maps follow the colours: the settings kept in ``store``, the theme ``dark`` or not."""
    if store is not None:
        _state["settings"] = load(store)
    refresh(dark)


# ------------------------------------------------------------------------------------------------------ copies
@contextlib.contextmanager
def copy_colours(view):
    """Meanwhile ``view`` (copied or saved: :func:`.clipboard.export_look`) shows the colours of the copies
    (:func:`for_copies`) — back to its own after (nested calls: the outer one only)."""
    depth = getattr(view, "_copy_depth", 0)
    shown = getattr(view, "_graph_colours", None)
    wanted = for_copies()
    swap = depth == 0 and of(view) != wanted
    view._copy_depth = depth + 1
    try:
        if swap:
            apply(view, wanted)
        yield
    finally:
        view._copy_depth = depth
        if swap:
            apply(view, shown if isinstance(shown, GraphColours) else current())
            if not isinstance(shown, GraphColours):
                view._graph_colours = None


# ------------------------------------------------------------------------------------------------------ the window
class _ColourButton(QtWidgets.QPushButton):
    """A colour swatch: click it to choose another colour."""

    changed = QtCore.Signal()

    def __init__(self, title: str, colour: Colour):
        super().__init__()
        self.setObjectName("graphColourSwatch")
        self.setFixedSize(46, 20)
        self.title = title
        self.colour = tuple(colour)
        self.clicked.connect(self._choose)
        self.set_colour(colour)

    def set_colour(self, colour: Colour) -> None:
        self.colour = tuple(int(v) for v in colour)[:3]
        # (scoped to the button: the colour window opened from it keeps its own look)
        self.setStyleSheet(f"QPushButton#graphColourSwatch {{ background-color: rgb{self.colour}; "
                           "border: 1px solid #8a8a8a; border-radius: 3px; }")

    def _choose(self) -> None:
        from .representation import colour_dialog

        dialog = colour_dialog(QtGui.QColor(*self.colour), self.window(), self.title)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            chosen = dialog.selectedColor()
            self.set_colour((chosen.red(), chosen.green(), chosen.blue()))
            self.changed.emit()
        dialog.deleteLater()


class GraphColoursDialog(QtWidgets.QDialog):
    """View ▸ Theme ▸ Graph Colours: the program's colours of graphs and maps — background, axis lines and ticks,
    numbers, titles, grid lines — for the light theme and for the dark one; *Dark graphs and maps with the dark theme*
    (else the light colours with every theme); *Copies and saved pictures in the light colours* (else as shown);
    *Default colours*.  Each change is announced (:attr:`changed`: the graphs follow it at once)."""

    changed = QtCore.Signal(object)  # the Settings as chosen now

    def __init__(self, chosen: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Graph colours")
        intro = QtWidgets.QLabel("The colours of graphs and maps that have none of their own")
        intro.setWordWrap(True)
        intro.setToolTip("The parts of a graph or map left on Auto in Curve drawn settings and Image drawn settings; "
                         "the colours chosen there stay as chosen")
        self.check_follow = QtWidgets.QCheckBox("Dark graphs and maps with the dark theme")
        self.check_follow.setToolTip("On: with the dark theme (also Auto with a dark system, the schedule's dark "
                                     "hours, a dark custom design) the graphs and maps take the dark colours below; "
                                     "off: the light ones with every theme")
        self.check_copies = QtWidgets.QCheckBox("Copies and saved pictures in the light colours")
        self.check_copies.setToolTip("On: Edit ▸ Copy, Save As and Batch export give the graphs and maps in the "
                                     "light colours whatever the theme (figures for papers); off: as they are shown")
        grid = QtWidgets.QGridLayout()
        for column, text in ((1, "Light theme"), (2, "Dark theme")):
            header = QtWidgets.QLabel(text)
            header.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(header, 0, column)
        self.buttons_of: dict[str, dict[str, _ColourButton]] = {"light": {}, "dark": {}}
        for row, role in enumerate(ROLES, start=1):
            grid.addWidget(QtWidgets.QLabel(ROLE_TEXT[role]), row, 0)
            for column, which in ((1, "light"), (2, "dark")):
                button = _ColourButton(f"{ROLE_TEXT[role]} ({which} theme)", getattr(getattr(chosen, which), role))
                button.changed.connect(self._changed)
                self.buttons_of[which][role] = button
                grid.addWidget(button, row, column, alignment=QtCore.Qt.AlignmentFlag.AlignCenter)
        self.btn_default = QtWidgets.QPushButton("Default colours")
        self.btn_default.setToolTip("The program's colours at first: white and black with the light theme, dark and "
                                    "light grey with the dark one")
        self.btn_default.clicked.connect(self.set_default)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.check_follow)
        layout.addWidget(self.check_copies)
        layout.addLayout(grid)
        default_row = QtWidgets.QHBoxLayout()
        default_row.addWidget(self.btn_default)
        default_row.addStretch(1)
        layout.addLayout(default_row)
        layout.addWidget(self.buttons)
        self.check_follow.setChecked(chosen.follow_theme)
        self.check_copies.setChecked(chosen.light_copies)
        self.check_follow.toggled.connect(self._changed)
        self.check_copies.toggled.connect(self._changed)

    def chosen(self) -> Settings:
        """The settings as chosen in the window."""
        sets = {which: GraphColours(**{role: button.colour for role, button in buttons.items()})
                for which, buttons in self.buttons_of.items()}
        return Settings(light=sets["light"], dark=sets["dark"], follow_theme=self.check_follow.isChecked(),
                        light_copies=self.check_copies.isChecked())

    def set_default(self) -> None:
        """Default colours: the program's two sets at first (the two choices kept)."""
        for which, palette in (("light", LIGHT), ("dark", DARK)):
            for role, button in self.buttons_of[which].items():
                button.set_colour(getattr(palette, role))
        self._changed()

    def _changed(self, *_args) -> None:
        self.changed.emit(self.chosen())
