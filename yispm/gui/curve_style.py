# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Curve drawn settings: the look of a graph of curves (with what journal figures need).

:class:`CurveStyle` holds the settings of one graph:

* colours (background, frame, axis titles, grid and ticks, numbers; each on *Auto* at first — None: the program's,
  View ▸ Theme ▸ Graph Colours, light or dark with the theme, :func:`shown_colour`), lines / symbols / lines and
  symbols / bars (their width), the waterfall (each curve moved from the one before);
* each curve (:class:`LineStyle`): shown, colour, line style, width and opacity, straight / spline / steps, symbol
  (shape, size, hollow, on every n-th point), error bars (± a value, a percentage or another curve), the area under
  it filled, its X and Y offsets, the left or a second (right) Y axis, its name in the legend, its own plot type
  (:data:`CURVE_MODES`: as the graph, line, symbols, bars, horizontal bars, a rug of ticks — a data book's
  histograms) and its values written at its points;
* texts and arrows anywhere on the graph (:class:`Annotation`; their colour on Auto: the titles'; dragged with the mouse, a click chooses one — a dashed
  frame, left out of copies — and Delete removes it, double-click: edit, right click: remove);
* each axis (:class:`AxisStyle`): shown parts, title (HTML: ``<i>``, ``<sub>``…), line and tick widths, tick
  length, ticks in, out or both, minor ticks, number notation, precision, text orientation; each direction
  (:class:`ScaleStyle`): range, tick spacing, log scale, reversed;
* the grid lines (:class:`GridStyle`), the legend (:class:`LegendStyle`), a panel label such as "(a)"
  (:class:`PanelLabel`), the font and text sizes, the size of the graph in cm (as copied and saved).

The legend of a graph can also be removed from it for a while: a click chooses it and Delete hides it, its graph's
*Show legend* button brings it back (:func:`remove_legend`, :func:`restore_legend`).

:func:`apply_style` gives them to a pyqtgraph graph and :func:`restyle_curves` re-applies the curve part after the
window has drawn its curves again.  :class:`CurveDrawSettingsDialog` is the window.  A graph without settings keeps
the program's look (nothing is changed until the user applies settings), unless a default look was saved
(:func:`saved_default`, *Set as default for new graphs*).  The colours follow the program's (:mod:`.graph_colours`)
where they are on Auto: :func:`refresh_colours` dresses a graph again when they change (the theme, a copy in the light
colours).  Settings can be saved to and loaded from a file
(``*.yistyle``) and the *Journal style* sets the usual look of published figures.
"""

from __future__ import annotations

import dataclasses
import html
import json
import math
import re
import weakref
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import format_quantity, parse_quantity, parse_unit, written_unit
from . import colormaps, graph_colours, portable
from .clipboard import HIDDEN_IN_COPIES
from .colour_bar import end_label_room, prefixed_units, round_range, set_axis_label, title_text
from .icons import axis_side_icon
from .image_style import CHOSEN_COLOUR
from .math_text import math_html
from .representation import colour_dialog
from .text_format import letter_buttons, text_tag

SIDES = ("bottom", "left", "top", "right")
DIRECTION = {"bottom": "x", "top": "x", "left": "y", "right": "y"}
LINE_STYLES = {"solid": QtCore.Qt.PenStyle.SolidLine, "dash": QtCore.Qt.PenStyle.DashLine,
               "dot": QtCore.Qt.PenStyle.DotLine, "dash-dot": QtCore.Qt.PenStyle.DashDotLine,
               "dash-dot-dot": QtCore.Qt.PenStyle.DashDotDotLine}
MODES = {"lines": "Show lines", "circles": "Show circles", "lines_circles": "Show lines and circles",
         "bars": "Show bars"}
# A curve's own plot type (LineStyle.mode; "": the graph's, MODES) — what the plots of a data book's histograms use
CURVE_MODES = {"": "As the graph", "lines": "Line", "circles": "Symbols", "lines_circles": "Line + symbols",
               "bars": "Bars", "hbars": "Horizontal bars", "rug": "Rug (a tick at each X)"}
BAR_MODES = ("bars", "hbars")
BAR_WIDTH = 0.8        # bars: their width, this much of the spacing of the points (CurveStyle.bar_width)
RUG_SIZE = 10          # pixels: the ticks of a rug (its symbol size)
MAX_LABELS = 400       # values written on a curve (LineStyle.labels): not on a curve of more points
SYMBOLS = {"o": "Circle", "s": "Square", "t1": "Triangle up", "t": "Triangle down", "d": "Diamond", "p": "Pentagon",
           "h": "Hexagon", "star": "Star", "+": "Plus", "x": "Cross"}  # (pyqtgraph's names)
CONNECTIONS = {"straight": "Straight", "spline": "Spline (smooth)", "steps": "Steps"}
ERRORS = {"": "None", "constant": "± a value", "percent": "± a percentage of the value", "curve": "± another curve",
          "data": "± its own errors"}  # (data: the errors that come with the curve — a data book's Y error column)
SPLINE_POINTS = 8      # points drawn per interval of a spline (at most MAX_SPLINE_POINTS in all)
MAX_SPLINE_POINTS = 40000
SCALE_MODES = {"maxmin": "Max-Min", "auto": "Auto", "user": "User"}
TICK_MODES = {"auto": "Automatic", "start": "First tick + step", "list": "Custom positions"}
NOTATIONS = {"scientific": "Scientific (1.5e3)", "decimal": "Decimal (1500)", "auto": "Automatic"}
ANGLES = (0, 90, 180, 270)
POSITIONS = ("top right", "top left", "bottom right", "bottom left")
LABEL_POSITIONS = ("top left", "top right", "bottom left", "bottom right", "outside top left")
TICK_LENGTH = 5
BLACK, WHITE = (0, 0, 0), (255, 255, 255)
SYMBOL_SIZE = 5
SCREEN_DPI = 96.0  # pixels per inch of the graphs as copied and saved (Qt's device-independent pixels)
LIVE_DELAY_MS = 200  # Curve drawn settings: the graph shows the settings this long after the last change
# Size of the graph: of what — (name, description)
SIZE_PARTS = {"graph": ("Whole graph", "The whole graph as copied and saved: the plot box with its axes, numbers, "
                                       "titles and margin"),
              "box": ("Plot box only", "The box inside the axes, where the curves are drawn: the axes, numbers and "
                                       "titles are added around it, and the window follows them")}
REMOVE_KEYS = (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace)  # a text or an arrow chosen on the graph goes
STYLE_FILTER = "Curve drawn settings (*.yistyle)"
DEFAULT_KEY = "curves/default_style"  # QSettings: the look of new graphs (Set as default for new graphs)


@dataclasses.dataclass
class AxisStyle:
    show_axis: bool = True
    show_values: bool = True
    show_ticks: bool = True
    ticks_in: bool = False
    notation: str = "auto"
    precision: int | None = None  # None: automatic
    angle: int = 0
    title: str = ""           # "": the window's (the name of the data), HTML allowed
    line_width: float = 1.0
    tick_width: float = 1.0
    tick_length: int = TICK_LENGTH
    ticks_both: bool = False  # across the axis line, in and out
    minor_ticks: int = 0      # between two numbered ticks
    unit: str = ""            # the numbers in this prefixed form of the axis's unit (e.g. "nS"); "": the prefix the
    #                           graph chose as it opened (kept when the range is set by hand: colour_bar.CurveAxis)
    # An axis whose unit is not SI (e.g. a.u.) or that has none: the unit written after its title instead of the
    # window's ("": none); None: the window's.  The values are not changed.
    unit_text: str | None = None
    unsigned: bool = False    # the numbers without their sign (e.g. the counts on both sides of a population pyramid)


@dataclasses.dataclass
class ScaleStyle:
    """Scale of one direction (x: bottom and top axes, y: left and right axes)."""

    mode: str = "auto"  # "maxmin": exactly the data, "auto": round values around them, "user": minimum/maximum below
    minimum: float | None = None
    maximum: float | None = None
    increment: float | None = None  # spacing of the numbered ticks ("user")
    # Where the numbered ticks are (TICK_MODES): "auto" as the scale says (round values; "user": every increment, the
    # ends numbered too); "start": at tick_start, then every tick_step; "list": at tick_values only — data units (SI)
    ticks: str = "auto"
    tick_start: float | None = None
    tick_step: float | None = None
    tick_values: list[float] = dataclasses.field(default_factory=list)
    log: bool = False
    log_step: float = 1.0  # decades between numbered ticks (log scale, "user")
    reverse: bool = False  # the axis from high to low values


@dataclasses.dataclass
class LineStyle:
    colour: tuple[int, int, int] | None = None  # None: the window's colour
    style: str = "solid"
    width: float | None = None                 # None: the window's width
    show: bool = True
    opacity: float = 1.0
    symbol: str | None = None       # None: as the plot type (circles: "o"); "": none; else a shape of SYMBOLS
    symbol_size: float | None = None  # None: SYMBOL_SIZE
    hollow: bool = False            # symbols without filling
    fill: bool = False              # the area between the curve and 0 filled
    fill_opacity: float = 0.25
    x_offset: float = 0.0           # in the units of the data (SI)
    y_offset: float = 0.0
    name: str = ""                  # in the legend ("": the window's)
    connect: str = "straight"       # "straight", "spline" (smooth line through the points), "steps"
    symbol_every: int = 1           # symbols (and error bars) on every n-th point only
    axis: str = "left"              # "left" or "right": the second Y axis, with its own scale
    errors: str = ""                # error bars: "" (none), "constant", "percent", "curve", "data" (its own)
    error_value: float = 0.0        # ± this (data units), or this percentage of the value
    error_curve: int = -1           # the curve (index) giving the errors ("curve")
    error_cap: float = 0.5          # width of the caps, a fraction of the spacing of the points
    mode: str = ""                  # its own plot type (CURVE_MODES): "" as the graph's (CurveStyle.mode)
    labels: bool = False            # its values written at its points (above them; beside horizontal bars)


@dataclasses.dataclass
class Annotation:
    """A text or an arrow on the graph, in the units of the axes (X, left Y)."""

    kind: str = "text"               # "text" or "arrow"
    text: str = ""                   # HTML allowed
    x: float = 0.0                   # a text: its top left corner; an arrow: its tail
    y: float = 0.0
    x2: float = 0.0                  # an arrow: its head
    y2: float = 0.0
    colour: tuple[int, int, int] | None = None  # None: Auto — the colour of the graph's titles
    size: float = 10.0               # a text: points; an arrow: the width of its line (pixels)
    head: float = 10.0               # an arrow: the length of its head (pixels)
    bold: bool = False


@dataclasses.dataclass
class GridStyle:
    x: bool = False      # vertical lines at the numbered ticks of the X axis
    y: bool = False      # horizontal lines
    minor: bool = False  # also at the minor ticks (fainter)
    style: str = "solid"
    width: float = 1.0
    opacity: float = 0.2


@dataclasses.dataclass
class LegendStyle:
    show: bool | None = None  # None: as the window (shown if it has one)
    position: str = "top right"
    size: int | None = None   # points (None: the numbers' size)
    frame: bool = False
    background: bool = False
    columns: int = 1
    # the curves (their numbers in drawing order, Line 0, 1…) from the legend's top: its own order, the drawing one
    # unchanged; None: as drawn (those not listed: after, as drawn)
    order: list[int] | None = None


@dataclasses.dataclass
class PanelLabel:
    text: str = ""  # e.g. "(a)" ("": none), HTML allowed
    position: str = "top left"
    size: int = 12
    bold: bool = True


def _default_axes() -> dict[str, AxisStyle]:
    return {side: AxisStyle(show_axis=side in ("bottom", "left")) for side in SIDES}


def _known(cls, values: dict) -> dict:
    """The entries of ``values`` that are fields of the dataclass ``cls`` (settings saved by another version)."""
    names = {field.name for field in dataclasses.fields(cls)}
    return {key: value for key, value in (values or {}).items() if key in names}


# The colours of a graph (CurveStyle): their part of the program's colours on Auto (:mod:`.graph_colours`), and the
# program's colours before Auto (black on white: settings saved then with these are read as Auto)
COLOUR_NAMES = ("background", "frame", "titles", "grid", "scales")
COLOUR_ROLES = {"background": "background", "frame": "lines", "titles": "titles", "grid": "grid", "scales": "numbers"}
LEGACY_COLOURS = {"background": WHITE, "frame": BLACK, "titles": BLACK, "grid": BLACK, "scales": BLACK}


def _annotation_colour_of(values: dict, legacy: bool) -> tuple[int, int, int] | None:
    """The colour of a saved text or arrow: its own, or None (Auto) — also the black of settings saved before Auto."""
    colour = values.get("colour", None if not legacy else BLACK)
    if colour is None:
        return None
    colour = tuple(int(v) for v in colour)[:3]
    return None if legacy and colour == BLACK else colour


def shown_colour(plot, style, name: str) -> tuple[int, int, int]:
    """The colour ``name`` (:data:`COLOUR_NAMES`) of the graph ``plot`` as drawn: its own in ``style`` (Curve drawn
    settings), else (Auto) the program's in the colours the graph shows (:func:`.graph_colours.of`)."""
    own = getattr(style, name, None) if style is not None else None
    return tuple(own) if own is not None else getattr(graph_colours.of(plot), COLOUR_ROLES[name])


def annotation_colour(plot, spec) -> tuple[int, int, int]:
    """The colour a text or an arrow is drawn in: its own, else (Auto) the graph's titles'."""
    if spec.colour is not None:
        return tuple(spec.colour)
    return shown_colour(plot, getattr(plot, "curve_style", None), "titles")


@dataclasses.dataclass
class CurveStyle:
    # (None: Auto — the program's colour, light or dark with the theme: :func:`shown_colour`)
    background: tuple[int, int, int] | None = None
    frame: tuple[int, int, int] | None = None
    titles: tuple[int, int, int] | None = None
    grid: tuple[int, int, int] | None = None   # the grid lines and the ticks
    scales: tuple[int, int, int] | None = None
    lines: dict[int, LineStyle] = dataclasses.field(default_factory=dict)  # curve index -> its line
    mode: str = "lines"
    axes: dict[str, AxisStyle] = dataclasses.field(default_factory=_default_axes)
    # x, y (the left axis) and y2: the second Y axis (right), for the curves drawn against it
    scale: dict[str, ScaleStyle] = dataclasses.field(
        default_factory=lambda: {"x": ScaleStyle(), "y": ScaleStyle(), "y2": ScaleStyle()})
    # dashed line at 0 of each direction: "x" = vertical line at x = 0 (on by default), "y" = horizontal at y = 0
    zero_markers: dict[str, bool] = dataclasses.field(default_factory=lambda: {"x": True, "y": False})
    margin: int = 1     # pixels between the graph and the window border
    text_size: int = 9  # points: the numbers
    title_size: int | None = None  # points: the axis titles (None: one more than the numbers)
    bold_titles: bool = False
    font: str = ""      # family of every text ("": the program's)
    grid_lines: GridStyle = dataclasses.field(default_factory=GridStyle)
    legend: LegendStyle = dataclasses.field(default_factory=LegendStyle)
    label: PanelLabel = dataclasses.field(default_factory=PanelLabel)
    stack_x: float = 0.0  # waterfall: each curve shown moved by this much from the one before (data units)
    stack_y: float = 0.0
    bar_width: float = BAR_WIDTH  # bars: their width, a fraction of the spacing of the points (1: touching)
    size_cm: tuple[float, float] | None = None  # the graph's width and height as copied and saved (None: as it is)
    size_part: str = "graph"  # what size_cm is the size of (SIZE_PARTS): the whole graph, or its plot box only
    annotations: list[Annotation] = dataclasses.field(default_factory=list)
    # The curves coloured by a palette of the palette folder (user's wish): "" no, "curve" one colour per curve (from
    # the palette's low end to its high end, in drawing order), "value" each point by its value (Y)
    colour_by: str = ""
    colour_map: str = ""          # the palette ("": the default one)
    colour_reverse: bool = False  # from its high end to its low end
    colour_range: str = "all"     # "value": the range of all the curves together, or "each" curve its own
    # The part of the palette used (user's wish): from colour_low to colour_high % of it as its list shows it (20 … 80:
    # a fifth cut off at each end), then reversed if chosen
    colour_low: float = 0.0
    colour_high: float = 100.0

    def second_axis(self) -> bool:
        """Some curves are drawn against the second Y axis (right)."""
        return any(line.axis == "right" and line.show and self.mode_of(line) not in BAR_MODES + ("rug",)
                   for line in self.lines.values())

    def mode_of(self, line: "LineStyle") -> str:
        """The plot type a curve is drawn with: its own (:attr:`LineStyle.mode`), else the graph's."""
        return line.mode if line.mode in CURVE_MODES and line.mode else self.mode

    # -- (de)serialisation (window settings: copy / paste, sessions, files) ------
    def to_dict(self) -> dict:
        data = dataclasses.asdict(self)
        data["lines"] = {str(k): v for k, v in data["lines"].items()}
        data["auto_colours"] = True  # (None: Auto; saved before Auto, the colours were the program's light ones)
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "CurveStyle":
        style = cls()
        for name in COLOUR_NAMES:
            if data.get(name) is not None:
                setattr(style, name, tuple(int(v) for v in data[name]))
        # Saved before Auto: the program's colours then (black on white) are Auto now — they follow the theme
        legacy = not data.get("auto_colours") and all(getattr(style, name) in (None, LEGACY_COLOURS[name])
                                                      for name in COLOUR_NAMES)
        if legacy:
            for name in COLOUR_NAMES:
                setattr(style, name, None)
        for name in ("mode", "margin", "text_size", "bold_titles", "font", "stack_x", "stack_y", "colour_by",
                     "colour_map", "colour_reverse", "colour_range", "colour_low", "colour_high", "bar_width"):
            if name in data:
                setattr(style, name, type(getattr(style, name))(data[name]))
        style.bar_width = min(max(style.bar_width, 0.05), 1.0) if math.isfinite(style.bar_width) else BAR_WIDTH
        if style.colour_by not in COLOUR_BY:
            style.colour_by = ""
        if style.colour_range not in COLOUR_RANGES:
            style.colour_range = "all"
        style.colour_low, style.colour_high = palette_part(style.colour_low, style.colour_high)
        if data.get("title_size") is not None:
            style.title_size = int(data["title_size"])
        if data.get("size_cm"):
            style.size_cm = tuple(float(v) for v in data["size_cm"])
        if data.get("size_part") in SIZE_PARTS:
            style.size_part = data["size_part"]
        if "zero_markers" in data:
            style.zero_markers = {d: bool(data["zero_markers"].get(d, style.zero_markers[d])) for d in ("x", "y")}
        elif "zero_marker" in data:  # saved by an earlier version: one setting for both lines
            style.zero_markers = {"x": bool(data["zero_marker"]), "y": bool(data["zero_marker"])}
        style.lines = {int(k): LineStyle(**{**_known(LineStyle, v), "colour": tuple(v["colour"]) if v.get("colour")
                                            else None}) for k, v in data.get("lines", {}).items()}
        for side, values in data.get("axes", {}).items():
            if side in style.axes:
                style.axes[side] = AxisStyle(**_known(AxisStyle, values))
        for direction, values in data.get("scale", {}).items():
            if direction in style.scale:
                style.scale[direction] = ScaleStyle(**_known(ScaleStyle, values))
        for name, kind in (("grid_lines", GridStyle), ("legend", LegendStyle), ("label", PanelLabel)):
            if isinstance(data.get(name), dict):
                setattr(style, name, kind(**_known(kind, data[name])))
        style.annotations = [Annotation(**{**_known(Annotation, values),
                                           "colour": _annotation_colour_of(values, legacy)})
                             for values in data.get("annotations", []) if isinstance(values, dict)]
        return style

    def copy(self) -> "CurveStyle":
        return CurveStyle.from_dict(self.to_dict())

    def print_colours(self) -> None:
        """Colours for printing: black on white."""
        self.background, self.frame, self.titles, self.grid, self.scales = WHITE, BLACK, BLACK, BLACK, BLACK

    def default_colours(self) -> None:
        """The program's colours (Auto: light or dark with the theme), the curves' own colours again."""
        self.background = self.frame = self.titles = self.grid = self.scales = None
        self.lines = {}

    def journal(self) -> None:
        """The usual look of published figures: black on white, Arial, a frame of four axes with the ticks inside (the
        numbers on the bottom and left ones), a minor tick between numbered ones, no grid, no zero markers, a
        legend without frame."""
        self.print_colours()
        self.font, self.text_size, self.title_size, self.bold_titles = "Arial", 9, 10, False
        for side in SIDES:
            self.axes[side] = dataclasses.replace(
                self.axes[side], show_axis=True, show_values=side in ("bottom", "left"), show_ticks=True,
                ticks_in=True, ticks_both=False, tick_length=TICK_LENGTH, minor_ticks=1, line_width=1.0,
                tick_width=1.0)
        self.grid_lines = dataclasses.replace(self.grid_lines, x=False, y=False)
        self.legend = dataclasses.replace(self.legend, frame=False, background=False)
        self.zero_markers = {"x": False, "y": False}
        self.margin = 6


def saved_default() -> CurveStyle | None:
    """The look saved for new graphs (*Set as default for new graphs*), None if none."""
    text = QtCore.QSettings().value(DEFAULT_KEY, "")
    try:
        return CurveStyle.from_dict(json.loads(text)) if text else None
    except (ValueError, TypeError):
        return None


def save_default(style: CurveStyle | None) -> None:
    """Keep ``style`` as the look of new graphs (None: the program's look again)."""
    settings = QtCore.QSettings()
    if style is None:
        settings.remove(DEFAULT_KEY)
    else:
        settings.setValue(DEFAULT_KEY, json.dumps(style.to_dict()))


def write_style(path: str | Path, style: CurveStyle) -> Path:
    """Save the settings in a file (JSON) to load them on other graphs (*Save…*)."""
    path = Path(path)
    path.write_text(json.dumps({"curve drawn settings": style.to_dict()}, indent=1), encoding="utf-8")
    return path


def read_style(path: str | Path) -> CurveStyle:
    """The settings saved in a file (:func:`write_style`).  Raises ValueError."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return CurveStyle.from_dict(data["curve drawn settings"])
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Not a file of curve drawn settings: {exc}") from exc


# ------------------------------------------------------------------- applying
def _hex(colour) -> str:
    return QtGui.QColor(*colour).name()


def _font(style: CurveStyle, size: int) -> QtGui.QFont:
    font = portable.named_font(style.font) if style.font else QtGui.QFont()
    size = portable.figure_pt(size)  # (as large on macOS as elsewhere: .portable)
    if isinstance(size, int):
        font.setPointSize(size)
    else:
        font.setPointSizeF(size)
    return font


def number_strings(values, scale: float, spacing: float, notation: str, precision: int | None) -> list[str]:
    """Tick numbers in ``notation`` ("scientific", "decimal", "auto") with ``precision`` digits."""
    step = abs(spacing * scale)
    auto_places = max(0, math.ceil(-math.log10(step) - 1e-6)) if step > 0 else 0
    strings = []
    for value in values:
        v = value * scale
        if notation == "decimal":
            text = f"{v:.{auto_places if precision is None else precision}f}"
        elif notation == "scientific":
            if v == 0:
                text = "0"
            else:
                mantissa, exponent = f"{v:.{2 if precision is None else precision}e}".split("e")
                if precision is None:
                    mantissa = mantissa.rstrip("0").rstrip(".")
                text = f"{mantissa}e{int(exponent)}"
        else:  # automatic, with a chosen number of significant digits
            text = f"{v:.{precision}g}" if precision is not None else f"{v:.{max(auto_places, 1) + 3}g}"
        strings.append(text)
    return strings


def _set_tick_strings(axis: pg.AxisItem, style: AxisStyle) -> None:
    axis.__dict__.pop("tickStrings", None)  # the axis's own numbers
    if style.notation != "auto" or style.precision is not None or style.unsigned:
        def tick_strings(values, scale, spacing, axis=axis, style=style):
            if axis.logMode:
                strings = pg.AxisItem.logTickStrings(axis, values, scale, spacing)
            elif style.notation == "auto" and style.precision is None:
                strings = type(axis).tickStrings(axis, values, scale, spacing)
            else:
                strings = number_strings(values, scale, spacing, style.notation, style.precision)
            return [s.lstrip("-\u2212") for s in strings] if style.unsigned and not axis.logMode else strings
        axis.tickStrings = tick_strings
    axis.picture = None


def set_text_angle(axis: pg.AxisItem, angle: int) -> None:
    """Numbers turned by ``angle`` degrees (0, 90, 180, 270) — also the axes of maps (Image drawn settings)."""
    axis.__dict__.pop("drawPicture", None)
    horizontal = axis.orientation in ("bottom", "top")
    if horizontal:
        axis.setHeight(None)
    if angle == 0:
        axis.picture = None
        axis.update()
        return

    def draw_picture(p, axis_spec, tick_specs, text_specs, axis=axis, angle=angle):
        pg.AxisItem.drawPicture(axis, p, axis_spec, tick_specs, [])  # axis line and ticks
        font = axis.style["tickFont"] or p.font()
        p.setFont(font)
        p.setPen(axis.textPen())
        metrics = QtGui.QFontMetricsF(font)
        widest = 0.0
        for rect, _flags, text in text_specs:
            width, height = metrics.horizontalAdvance(text), metrics.height()
            widest = max(widest, width)
            upright = angle in (90, 270)
            on_screen_w, on_screen_h = (height, width) if upright else (width, height)
            centre = rect.center()
            if axis.orientation == "bottom":
                centre.setY(rect.top() + on_screen_h / 2)
            elif axis.orientation == "top":
                centre.setY(rect.bottom() - on_screen_h / 2)
            elif axis.orientation == "left":
                centre.setX(rect.right() - on_screen_w / 2)
            else:
                centre.setX(rect.left() + on_screen_w / 2)
            p.save()
            p.translate(centre)
            p.rotate(-angle)
            p.drawText(QtCore.QRectF(-width / 2, -height / 2, width, height),
                       int(QtCore.Qt.AlignmentFlag.AlignCenter), text)
            p.restore()
        if horizontal and angle in (90, 270):  # room for the turned numbers (grows only: no layout loop)
            # (pyqtgraph adds the room of the axis title itself)
            needed = math.ceil(widest + max(axis.style["tickLength"], 0) + axis.style["tickTextOffset"][1] + 4)
            if needed > axis.height() + 1:
                QtCore.QTimer.singleShot(0, lambda: axis.setHeight(needed))

    axis.drawPicture = draw_picture
    axis.picture = None
    axis.update()


def _apply_axis(plot: pg.PlotWidget, side: str, style: AxisStyle, curve: CurveStyle) -> None:
    item = plot.getPlotItem()
    axis = item.getAxis(side)
    item.showAxis(side, style.show_axis)
    axis.setPen(pg.mkPen(shown_colour(plot, curve, "frame"), width=style.line_width))
    axis.setTickPen(pg.mkPen(shown_colour(plot, curve, "grid"), width=style.tick_width))  # ticks and grid lines
    axis.setTextPen(pg.mkPen(shown_colour(plot, curve, "scales")))
    length = (style.tick_length if style.show_ticks else 0) * (-1 if style.ticks_in and not style.ticks_both else 1)
    axis.ticks_both = style.ticks_both and style.show_ticks
    axis.minor_ticks = max(0, int(style.minor_ticks)) if style.show_ticks else 0
    axis.setStyle(showValues=style.show_values, tickLength=length, tickFont=_font(curve, curve.text_size))
    title_size = curve.title_size if curve.title_size is not None else curve.text_size + 1
    title_pt = portable.figure_pt(title_size)  # (as large on macOS as elsewhere: .portable)
    label_style = {**axis.labelStyle, "color": _hex(shown_colour(plot, curve, "titles")), "font-size": f"{title_pt}pt",
                   "font-weight": "bold" if curve.bold_titles else "normal"}
    if curve.font:
        label_style["font-family"] = curve.font
    else:
        label_style.pop("font-family", None)
    axis.labelStyle = label_style
    axis._updateLabel()
    axis.fixed_unit = style.unit  # (the numbers in it, e.g. nS; the values stay in SI)
    axis.updateAutoSIPrefix()
    if side in ("top", "right"):  # grid lines from the bottom and left axes only (shown twice otherwise)
        axis.setGrid = lambda _grid, axis=axis: pg.AxisItem.setGrid(axis, False)
        axis.setGrid(False)
    _set_tick_strings(axis, style)
    set_text_angle(axis, style.angle)


def _title_unit(axis: pg.AxisItem) -> str | None:
    """The unit the window wrote in its own title of ``axis`` when it is not SI (e.g. "a.u."; "": the axis has no
    unit); None for an SI unit (written apart, with its prefix)."""
    if axis.labelUnits:
        return None
    parts = getattr(axis, "title_parts", None)
    return parts[1] if parts and parts[1] and axis._window_title == title_text(*parts) else ""


def _apply_titles(plot: pg.PlotWidget, style: CurveStyle) -> None:
    """The axis titles chosen (the window's own when none is): kept when the window writes its own again.  A title
    chosen keeps the unit of the axis, also one that is not SI (e.g. "dI/dV (a.u.)"); such a unit (or none) can be
    replaced by another written (Unit: e.g. "arb. units", or none)."""
    item = plot.getPlotItem()
    for side in SIDES:
        axis = item.getAxis(side)
        if axis.labelText != getattr(axis, "_style_title", None) or not hasattr(axis, "_window_title"):
            axis._window_title = axis.labelText  # (the window wrote its title: the one for "automatic")
        look = style.axes[side]
        title = look.title or axis._window_title
        own = _title_unit(axis)
        if own is not None and (look.title or look.unit_text is not None):  # (the unit written in the title)
            name = look.title or (axis.title_parts[0] if own else axis._window_title)
            unit = own if look.unit_text is None else look.unit_text.strip()
            if unit and look.unit_text is None and name.rstrip().endswith((f"({unit})", f"({written_unit(unit)})")):
                unit = ""  # (typed with the title)
            title = f"{name} ({written_unit(unit)})" if unit else name
        if title != axis.labelText:
            axis.setLabel(title, units=axis.labelUnits)
            axis.showLabel(bool(title or axis.labelUnits))
        axis._style_title = title


def curves_extent(item: pg.PlotItem, index: int) -> tuple[float, float] | None:
    """The lowest and highest X (``index`` 0) or Y (1) of the curves shown, where they are drawn (their offsets
    included; a curve drawn as bars: its bars whole, from 0) — pyqtgraph's bounds also have room for the width of the
    lines; None without curves."""
    lows, highs = [], []
    for data_item in item.listDataItems():
        if not data_item.isVisible():
            continue
        bars = getattr(data_item, "_bar_rect", None)
        (x0, x1), (y0, y1) = data_item.dataBounds(0), data_item.dataBounds(1)
        if bars is not None:
            drawn = bars
        elif not all(v is not None and math.isfinite(v) for v in (x0, x1, y0, y1)):
            continue
        else:
            drawn = data_item.mapRectToParent(QtCore.QRectF(x0, y0, x1 - x0, y1 - y0))  # (offsets, second axis)
        low, high = (drawn.left(), drawn.right()) if index == 0 else (drawn.top(), drawn.bottom())
        lows.append(min(low, high))
        highs.append(max(low, high))
    if not lows or max(highs) <= min(lows):
        return None
    return min(lows), max(highs)


def _apply_scales(plot: pg.PlotWidget, style: CurveStyle, full: bool) -> None:
    """Ranges and tick spacing; ``full``: also "auto" (after the dialog, not after every redraw,
    so that a zoom chosen with the mouse stays)."""
    item = plot.getPlotItem()
    second = getattr(plot, "_y2", None) is not None
    for direction, index in (("x", 0), ("y", 1)):
        scale = style.scale[direction]
        for side in ("bottom", "top") if direction == "x" else ("left", "right"):
            axis = item.getAxis(side)
            own = style.scale["y2"] if side == "right" and second else scale  # (the second axis: its own ticks)
            if own.mode == "user" and own.log and own.log_step > 0:
                axis.setTickSpacing(levels=[(own.log_step, 0)])
            elif own.mode == "user" and not own.log and own.increment and own.increment > 0:
                axis.setTickSpacing(levels=[(own.increment, 0)])
            else:
                axis.setTickSpacing()
            # Ticks: First tick + step, or Custom positions (a linear scale; else as the scale says)
            values = [v for v in own.tick_values if math.isfinite(v)]
            axis.tick_values = tuple(sorted(values)) if own.ticks == "list" and values and not own.log else None
            start, step = own.tick_start, own.tick_step
            axis.tick_origin = ((start, step) if own.ticks == "start" and not own.log and start is not None
                                and step is not None and math.isfinite(start) and math.isfinite(step) and step > 0
                                else None)
            axis.picture = None
        (item.invertX if direction == "x" else item.invertY)(scale.reverse)
        set_range = item.setXRange if direction == "x" else item.setYRange
        if scale.mode == "auto":
            if full:
                item.enableAutoRange(axis=direction, enable=True)
                item.getViewBox().updateAutoRange()  # (now: the curves may have moved, e.g. offsets)
        elif scale.mode == "maxmin":
            bounds = curves_extent(item, index)
            if bounds is not None and bounds[1] > bounds[0]:
                set_range(*bounds, padding=0)
        elif scale.minimum is not None and scale.maximum is not None and scale.maximum > scale.minimum:
            low, high = scale.minimum, scale.maximum
            if scale.log:
                if low <= 0 or high <= 0:
                    continue
                low, high = math.log10(low), math.log10(high)
            set_range(low, high, padding=0)


def _zero_markers(plot: pg.PlotWidget, style: CurveStyle) -> None:
    item = plot.getPlotItem()
    markers = getattr(plot, "_zero_markers", None)
    if markers is None:
        markers = plot._zero_markers = [pg.InfiniteLine(pos=0, angle=90), pg.InfiniteLine(pos=0, angle=0)]
    pen = pg.mkPen(shown_colour(plot, style, "frame"), width=1, style=QtCore.Qt.PenStyle.DashLine)
    for direction, marker in zip(("x", "y"), markers):
        shown = style.zero_markers[direction] and not style.scale[direction].log
        if shown and marker.scene() is None:
            item.addItem(marker, ignoreBounds=True)
        marker.setPen(pen)
        marker.setVisible(shown)


def _apply_grid(plot: pg.PlotWidget, style: CurveStyle) -> None:
    """The grid lines: shown or not, their colour, line style, width and opacity, also at the minor ticks."""
    grid = style.grid_lines
    look = {"colour": shown_colour(plot, style, "grid"), "width": grid.width, "opacity": grid.opacity, "minor": grid.minor,
            "style": LINE_STYLES.get(grid.style, QtCore.Qt.PenStyle.SolidLine)}
    for side in SIDES:
        axis = plot.getPlotItem().getAxis(side)
        axis.grid_look = look
        axis.picture = None
    plot.showGrid(x=grid.x, y=grid.y, alpha=grid.opacity)


def _legend_anchor(position: str) -> tuple[tuple[float, float], tuple[float, float]]:
    vertical, horizontal = position.split()
    corner = (1.0 if horizontal == "right" else 0.0, 1.0 if vertical == "bottom" else 0.0)
    offset = (-10.0 if horizontal == "right" else 10.0, -10.0 if vertical == "bottom" else 10.0)
    return corner, offset


def _order_legend(legend: pg.LegendItem, data_items: list, order: list[int] | None) -> None:
    """The legend's entries in ``order`` (the curves' numbers in drawing order, from the top; the others after, as
    drawn; None: as drawn) — the curves themselves drawn as before."""
    order = [k for k in (order or []) if isinstance(k, int) and 0 <= k < len(data_items)]
    rank = {}
    for position, k in enumerate(order):
        rank.setdefault(id(data_items[k]), position)
    for k, data_item in enumerate(data_items):  # (not listed: after those listed, as drawn)
        rank.setdefault(id(data_item), len(order) + k)
    entries = [(sample.item, label.text) for sample, label in legend.items]
    wanted = sorted(range(len(entries)), key=lambda j: (rank.get(id(entries[j][0]), len(rank) + j), j))
    if wanted == list(range(len(entries))):
        return
    legend.clear()
    for j in wanted:
        legend.addItem(*entries[j])


def _apply_legend(plot: pg.PlotWidget, style: CurveStyle) -> None:
    """The legend: shown or not (created if wanted), its place, text size and font, frame, background, columns,
    and each curve's name in it."""
    item = plot.getPlotItem()
    spec = style.legend
    legend = item.legend
    if legend is None and spec.show:
        legend = item.addLegend()
        for k, data_item in enumerate(item.listDataItems()):
            legend.addItem(data_item, data_item.name() or f"curve {k}")
    if legend is None:
        return
    if spec.show is not None:  # (else as the window shows it; removed from the graph with Delete: still hidden)
        set_legend_shown(legend, spec.show)
    _keep_drags(legend)
    legend.setPen(pg.mkPen(shown_colour(plot, style, "frame")) if spec.frame else None)
    legend.setBrush(pg.mkBrush(*shown_colour(plot, style, "background"), 220) if spec.background else None)
    if spec.columns != getattr(legend, "columnCount", 1):
        legend.setColumnCount(max(1, spec.columns))
    size = spec.size if spec.size is not None else style.text_size
    _order_legend(legend, item.listDataItems(), spec.order)
    legend.setLabelTextSize(f"{portable.figure_pt(size)}pt")
    legend.setLabelTextColor(QtGui.QColor(*shown_colour(plot, style, "scales")))
    names = {id(data_item): (style.lines.get(k, LineStyle()).name or getattr(data_item, "_window_name", None)
                             or data_item.name()) for k, data_item in enumerate(item.listDataItems())}
    for sample, label in legend.items:
        name = names.get(id(sample.item))
        # written again every time: pyqtgraph keeps a new text size or colour (setLabelTextSize / Color) for the
        # next name it is given, so a size changed alone was not seen until a curve was renamed
        label.setText(name if name is not None else label.text)
        label.item.setFont(_font(style, size))
    _fit_legend(legend)
    place = spec.position if spec.position in POSITIONS else "top right"
    # (a legend never given drawn settings is at the windows' place: top right — moved by hand, it stays where it was
    # put unless another Place is chosen)
    if getattr(legend, "_dragged", False) and (getattr(legend, "_place", None) or LegendStyle.position) == place:
        update = getattr(legend, "_GraphicsWidgetAnchor__geometryChanged", None)  # (where it was put: its new size)
        if update is not None:
            update()
    else:  # (another place chosen: a legend dragged before goes there)
        legend._dragged, legend._place = False, place
        corner, offset = _legend_anchor(place)
        legend.anchor(itemPos=corner, parentPos=corner, offset=offset)


def _fit_legend(legend: pg.LegendItem) -> None:
    """The legend just as large as its names now: pyqtgraph keeps the room of the longest names it had, so renamed
    shorter (or in a smaller font) the names were on the left of a box much wider than them — in a graph made smaller,
    out of it, past its left axis."""
    for _sample, label in legend.items:
        label.updateMin()  # (its size from its text now, font included)
        label.resize(label.minimumSize())
    legend.layout.invalidate()
    legend.updateSize()


def _keep_drags(legend: pg.LegendItem) -> None:
    """A legend dragged with the mouse stays where it was put when the graph is drawn again (each change of Curve
    drawn settings, a new size...), until another Place is chosen for it."""
    if getattr(legend, "_drags_kept", False):
        return
    legend._drags_kept = True
    dragged = legend.mouseDragEvent

    def drag(event) -> None:
        dragged(event)
        if event.isFinish():
            legend._dragged = True

    legend.mouseDragEvent = drag


#: The arrow keys moving the legend chosen: (dx, dy) in pixels of the screen, dy = 1 downwards (Shift: LEGEND_BIG_STEP)
LEGEND_ARROWS = {QtCore.Qt.Key.Key_Left: (-1, 0), QtCore.Qt.Key.Key_Right: (1, 0),
                 QtCore.Qt.Key.Key_Up: (0, -1), QtCore.Qt.Key.Key_Down: (0, 1)}
LEGEND_BIG_STEP = 10


def move_legend(legend: pg.LegendItem, dx: float, dy: float) -> None:
    """``legend`` moved by (``dx``, ``dy``) pixels (the arrow keys on the legend chosen), kept inside the curves' area
    (where it fits), then kept there as a legend dragged with the mouse."""
    parent = legend.parentItem()
    if parent is None:
        return
    area = parent.boundingRect()
    box = legend.mapRectToParent(legend.boundingRect()).translated(dx, dy)
    if box.width() <= area.width():
        dx -= max(0.0, box.right() - area.right()) - max(0.0, area.left() - box.left())
    if box.height() <= area.height():
        dy -= max(0.0, box.bottom() - area.bottom()) - max(0.0, area.top() - box.top())
    _keep_drags(legend)
    legend.autoAnchor(legend.pos() + QtCore.QPointF(dx, dy))  # (as a drag: anchored to the nearest corner, relatively)
    legend._dragged = True


def _pair(values) -> list[float]:
    return [float(values[0]), float(values[1])]


def legend_place(plot) -> dict | None:
    """Where the legend of ``plot`` was moved by hand (dragged, or with the arrow keys) — its anchor in the curves'
    area, and the Place of the drawn settings it was moved from —, for sessions and copies of the window; None: a
    graph without legend, or a legend at its own place."""
    legend = getattr(plot.getPlotItem(), "legend", None) if isinstance(plot, pg.PlotWidget) else None
    if legend is None or not getattr(legend, "_dragged", False):
        return None
    anchors = [getattr(legend, f"_GraphicsWidgetAnchor__{name}", None) for name in ("itemAnchor", "parentAnchor",
                                                                                    "offset")]
    if any(anchor is None for anchor in anchors):
        return None
    item_anchor, parent_anchor, offset = (_pair(anchor) for anchor in anchors)
    return {"item": item_anchor, "parent": parent_anchor, "offset": offset, "place": getattr(legend, "_place", None)}


def set_legend_place(plot, place: dict) -> bool:
    """The legend of ``plot`` where :func:`legend_place` found it (a session opened, a window pasted): kept there as a
    legend dragged — when the graph is drawn again — until another Place is chosen.  A graph whose legend is made later
    (e.g. Multiple line cuts): when it is made.  False for a place not understood."""
    try:
        item_anchor, parent_anchor, offset = (_pair(place[name]) for name in ("item", "parent", "offset"))
    except (KeyError, IndexError, TypeError, ValueError):
        return False
    if not all(math.isfinite(v) for v in (*item_anchor, *parent_anchor, *offset)):
        return False
    legend = getattr(plot.getPlotItem(), "legend", None)
    if legend is None or legend.parentItem() is None:
        plot.pending_legend_place = place  # (:func:`removable_legend`: when it is made)
        return True
    plot.pending_legend_place = None
    _keep_drags(legend)
    legend.anchor(itemPos=item_anchor, parentPos=parent_anchor, offset=offset)
    legend._dragged = True
    legend._place = place.get("place") if place.get("place") in POSITIONS else None
    return True


def legend_entry_at(plot, scene_pos: QtCore.QPointF) -> int | None:
    """The curve (its number in drawing order) whose entry of the legend of ``plot`` is at ``scene_pos``; -1: on the
    legend but on none of its entries; None: not on the legend."""
    item = plot.getPlotItem() if isinstance(plot, pg.PlotWidget) else None
    legend = getattr(item, "legend", None)
    if legend is None or not legend.isVisible() or not legend.sceneBoundingRect().contains(scene_pos):
        return None
    data_items = item.listDataItems()
    for sample, label in legend.items:
        if sample.sceneBoundingRect().united(label.sceneBoundingRect()).contains(scene_pos):
            return next((k for k, data_item in enumerate(data_items) if data_item is sample.item), -1)
    return -1


CURVE_PICK_PIXELS = 6  # a double click this near a curve (its line or its symbols, in pixels) is on it


def _in_scene(graphics_item, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Points of ``graphics_item`` (its own coordinates) in the scene's — the pixels of the graph."""
    m = graphics_item.sceneTransform()
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    return m.m11() * x + m.m21() * y + m.dx(), m.m12() * x + m.m22() * y + m.dy()


def _distance_to_curve(data_item, px: float, py: float) -> float:
    """How far (pixels) the point (``px``, ``py``) of the scene is from what ``data_item`` draws: its line, its
    symbols (inf: from neither)."""
    best = math.inf
    curve, scatter = getattr(data_item, "curve", None), getattr(data_item, "scatter", None)
    if curve is not None and curve.isVisible() and data_item.opts.get("pen") is not None:
        x, y = curve.getData()
        if x is not None and len(x) >= 1:
            sx, sy = _in_scene(curve, x, y)
            if len(sx) == 1:
                distances = np.hypot(sx - px, sy - py)
            else:
                ax, ay, dx, dy = sx[:-1], sy[:-1], np.diff(sx), np.diff(sy)
                length = dx * dx + dy * dy
                with np.errstate(invalid="ignore", divide="ignore"):
                    along = np.clip(((px - ax) * dx + (py - ay) * dy) / np.where(length > 0, length, 1.0), 0.0, 1.0)
                    distances = np.hypot(ax + along * dx - px, ay + along * dy - py)
            distances = distances[np.isfinite(distances)]  # (a gap: no line across it)
            if distances.size:
                best = min(best, float(distances.min()))
    if scatter is not None and scatter.isVisible() and data_item.opts.get("symbol") is not None:
        x, y = scatter.getData()
        if x is not None and len(x):
            sx, sy = _in_scene(scatter, x, y)
            distances = np.hypot(sx - px, sy - py)
            distances = distances[np.isfinite(distances)]
            if distances.size:
                size = float(data_item.opts.get("symbolSize") or 0) / 2
                best = min(best, max(0.0, float(distances.min()) - size))
    return best


def curve_at(plot, scene_pos: QtCore.QPointF) -> int | None:
    """The curve of ``plot`` (its number in drawing order) drawn at ``scene_pos`` — on its line or its symbols, within
    :data:`CURVE_PICK_PIXELS` —, the nearest (the one drawn on top when as near); None: none there, or not in the plot
    area."""
    item = plot.getPlotItem() if isinstance(plot, pg.PlotWidget) else None
    if item is None or not item.vb.sceneBoundingRect().contains(scene_pos):
        return None
    found, nearest = None, CURVE_PICK_PIXELS
    data_items = item.listDataItems()
    for k in reversed(range(len(data_items))):  # (the curve drawn last is on top)
        data_item = data_items[k]
        if not data_item.isVisible():
            continue
        distance = _distance_to_curve(data_item, scene_pos.x(), scene_pos.y())
        if distance < nearest or (found is None and distance <= nearest):
            found, nearest = k, distance
    return found


def undo_sample_click(plot, scene_pos: QtCore.QPointF) -> None:
    """A double click on the line of an entry of the legend: what its first click did undone — a click there hides
    (or shows) the curve; the double click opens the legend's settings instead."""
    legend = getattr(plot.getPlotItem(), "legend", None) if isinstance(plot, pg.PlotWidget) else None
    for sample, _label in getattr(legend, "items", []):
        if sample.sceneBoundingRect().contains(scene_pos):
            sample.item.setVisible(not sample.item.isVisible())  # (its symbols, error bars... follow)
            sample.update()


# -- the legend removed from the graph (Delete) and brought back --------------------------------------------------------
# On a graph with a *Show legend* button (data_windows.add_legend_button: every graph with the grid lines button), a
# click on the legend chooses it — a dashed frame, left out of copies, as around a text chosen — and Delete or
# Backspace removes it from the graph.  Removed is only hidden: its entries still follow the curves drawn, and the
# button brings it back as it is then.  (Not kept with the window's settings: a window opened again shows its legend.)

def set_legend_shown(legend: pg.LegendItem, shown: bool) -> None:
    """The legend shown or hidden as its window or its Curve drawn settings want it.  While it is removed from the graph
    (:func:`remove_legend`) that is only remembered: brought back (:func:`restore_legend`), it shows as they want it
    then."""
    legend.wanted_shown = bool(shown)
    legend.setVisible(legend.wanted_shown and not getattr(legend, "removed", False))


def _removable(legend) -> bool:
    return legend is not None and getattr(legend, "_choice", None) is not None


def legend_removed(plot) -> bool:
    """The legend of ``plot`` is removed from the graph (Delete); False for a graph without legend."""
    legend = getattr(plot.getPlotItem(), "legend", None)
    return bool(getattr(legend, "removed", False))


def legend_restorable(plot) -> bool:
    """The legend of ``plot`` is removed and, brought back, would show something: its window shows a legend now (e.g.
    not for more curves than it lists) and it names curves."""
    legend = getattr(plot.getPlotItem(), "legend", None)
    return legend_removed(plot) and getattr(legend, "wanted_shown", True) and bool(legend.items)


def remove_legend(plot) -> bool:
    """The legend of ``plot`` off the graph (Delete on the legend chosen): hidden — its entries still follow the curves
    drawn — until its *Show legend* button brings it back.  False for a legend not shown, or on a graph without that
    button (:func:`removable_legend`)."""
    item = plot.getPlotItem()
    legend = item.legend
    if not _removable(legend) or not legend.isVisible():
        return False
    legend.removed = True
    legend.setVisible(False)  # (it loses the focus: no longer chosen)
    item.updateButtons()  # (its button, beside the grid lines button)
    return True


def restore_legend(plot) -> bool:
    """The legend removed from ``plot`` back on the graph (its *Show legend* button), as it is now: the curves drawn
    meanwhile, shown as the window and the Curve drawn settings want it.  False if it was not removed."""
    item = plot.getPlotItem()
    legend = item.legend
    if not legend_removed(plot):
        return False
    legend.removed = False
    legend.setVisible(getattr(legend, "wanted_shown", True))
    if legend.isVisible():
        _fit_legend(legend)  # (its size from its names now)
    item.updateButtons()
    return True


def chosen_legend(plot) -> bool:
    """The legend of ``plot`` is chosen (clicked: its dashed frame shown)."""
    legend = getattr(plot.getPlotItem(), "legend", None) if isinstance(plot, pg.PlotWidget) else None
    return _removable(legend) and legend.scene() is not None and legend.scene().focusItem() is legend


def remove_chosen_legend(plot) -> bool:
    """The Delete key of the main window: the legend chosen on ``plot`` leaves the graph; False if it is not chosen."""
    return chosen_legend(plot) and remove_legend(plot)


class _LegendChoice(QtWidgets.QGraphicsRectItem):
    """The dashed frame around the legend chosen (it has the focus: a click on it), left out of copies; it also watches
    the legend's events (a scene event filter): Delete or Backspace removes the legend chosen, the arrow keys move it
    by a pixel (with Shift: by :data:`LEGEND_BIG_STEP`)."""

    def __init__(self, plot: pg.PlotWidget, legend: pg.LegendItem):
        super().__init__(legend)
        self._plot = weakref.ref(plot)
        pen = QtGui.QPen(CHOSEN_COLOUR, 1, QtCore.Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setData(HIDDEN_IN_COPIES, True)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
        self.hide()
        legend.geometryChanged.connect(self._place)  # (other names: another size)
        legend.installSceneEventFilter(self)

    def _place(self) -> None:
        self.setRect(self.parentItem().boundingRect().adjusted(-2, -2, 2, 2))

    def sceneEventFilter(self, watched, event):  # noqa: N802 (Qt name)
        kind = event.type()
        if kind == QtCore.QEvent.Type.FocusIn:
            self._place()
            self.show()
        elif kind == QtCore.QEvent.Type.FocusOut:
            self.hide()
        elif kind in (QtCore.QEvent.Type.ShortcutOverride, QtCore.QEvent.Type.KeyPress) and event.key() in REMOVE_KEYS:
            # (Delete is also the main window's key — profiles, Localize acquisition: the legend chosen keeps it)
            event.accept()
            plot = self._plot()
            if kind == QtCore.QEvent.Type.KeyPress and plot is not None:
                remove_legend(plot)
            return True
        elif kind in (QtCore.QEvent.Type.ShortcutOverride, QtCore.QEvent.Type.KeyPress) and event.key() in LEGEND_ARROWS:
            # (the arrow keys are also a line window's, moving its cursors: the legend chosen keeps them)
            event.accept()
            if kind == QtCore.QEvent.Type.KeyPress:
                dx, dy = LEGEND_ARROWS[event.key()]
                step = LEGEND_BIG_STEP if event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier else 1
                move_legend(self.parentItem(), dx * step, dy * step)
            return True
        return False


def removable_legend(plot: pg.PlotWidget, legend: pg.LegendItem | None) -> None:
    """``legend`` (of ``plot``) chosen by a click and removed from the graph with Delete (:func:`remove_legend`) — for
    graphs with a *Show legend* button to bring it back; nothing for a legend that already is (or not in a scene yet)."""
    if legend is None or _removable(legend) or legend.scene() is None:
        return
    legend.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)  # (a click gives it the focus: chosen)
    legend._choice = _LegendChoice(plot, legend)
    _keep_drags(legend)  # (dragged before any drawn settings: kept too)
    pending = getattr(plot, "pending_legend_place", None)
    if pending:  # (a session's legend made after its window's settings were restored)
        set_legend_place(plot, pending)


class _PanelLabelItem(QtWidgets.QGraphicsTextItem):
    """A panel label ("(a)") at a corner of the graph, inside the curves' area or outside its top left corner; it
    stays there whatever the zoom."""

    MARGIN = 4

    def __init__(self, plot: pg.PlotWidget, parent):
        super().__init__(parent)
        self.plot = plot
        self.position = "top left"
        self.setZValue(1000)
        item = plot.getPlotItem()
        item.getViewBox().sigResized.connect(self.place)
        item.geometryChanged.connect(self.place)

    def place(self, *_args) -> None:
        try:
            parent = self.parentItem()
            if parent is None:
                return
            area, size = parent.boundingRect(), self.boundingRect()
        except RuntimeError:  # (the graph was closed)
            return
        right = "right" in self.position
        bottom = self.position.startswith("bottom")
        self.setPos(area.right() - size.width() - self.MARGIN if right else area.left() + self.MARGIN,
                    area.bottom() - size.height() - self.MARGIN if bottom else area.top() + self.MARGIN
                    if not self.position.startswith("outside") else area.top())


def _apply_label(plot: pg.PlotWidget, style: CurveStyle) -> None:
    spec = style.label
    item = plot.getPlotItem()
    label: _PanelLabelItem | None = getattr(plot, "_panel_label", None)
    position = spec.position if spec.position in LABEL_POSITIONS else "top left"
    parent = item if position.startswith("outside") else item.getViewBox()
    if label is not None and (not spec.text or label.parentItem() is not parent):
        if label.scene() is not None:
            label.scene().removeItem(label)
        plot._panel_label = label = None
    if not spec.text:
        return
    if label is None:
        label = plot._panel_label = _PanelLabelItem(plot, parent)
    font = _font(style, spec.size)
    font.setBold(spec.bold)
    label.setFont(font)
    label.setDefaultTextColor(QtGui.QColor(*shown_colour(plot, style, "titles")))
    label.setHtml(math_html(spec.text))
    label.position = position
    label.place()


# ----------------------------------------------------------- lines, error bars, second axis
def smooth_line(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """A smooth line through the points (cubic splines through each run of finite points, :data:`SPLINE_POINTS`
    per interval; along the points' order when X goes back and forth, e.g. forward and backward sweeps)."""
    from scipy.interpolate import CubicSpline

    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], ok.astype(int), [0]])))
    per = max(2, min(SPLINE_POINTS, MAX_SPLINE_POINTS // max(int(ok.sum()), 1)))
    xs, ys = [], []
    for start, stop in zip(edges[::2], edges[1::2]):
        px, py = x[start:stop], y[start:stop]
        if len(px) >= 3:
            steps = np.diff(px)
            if np.all(steps > 0) or np.all(steps < 0):  # y as a function of x
                order = np.argsort(px)
                sx = np.linspace(px.min(), px.max(), (len(px) - 1) * per + 1)
                px, py = sx, CubicSpline(px[order], py[order], bc_type="natural")(sx)
            else:  # both along the distance between the points (on the graph's scales)
                span = [max(np.ptp(v), 1e-300) for v in (px, py)]
                t = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(px) / span[0], np.diff(py) / span[1]))])
                keep = np.concatenate([[True], np.diff(t) > 0])
                t, px, py = t[keep], px[keep], py[keep]
                if len(t) >= 3:
                    st = np.linspace(0.0, t[-1], (len(t) - 1) * per + 1)
                    px, py = (CubicSpline(t, v, bc_type="natural")(st) for v in (px, py))
        xs += [px, [np.nan]]
        ys += [py, [np.nan]]
    if not xs:
        return x, y
    return np.concatenate(xs[:-1]), np.concatenate(ys[:-1])


def step_edges(x: np.ndarray) -> np.ndarray:
    """The edges of steps centred on the points (half way between them; the ends half a step out)."""
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return np.array([x[0] - 0.5, x[0] + 0.5]) if len(x) else np.array([0.0])
    middles = (x[1:] + x[:-1]) / 2
    return np.concatenate([[x[0] - (middles[0] - x[0])], middles, [x[-1] + (x[-1] - middles[-1])]])


def error_values(line: LineStyle, x: np.ndarray, y: np.ndarray, items: list,
                 own: np.ndarray | None = None) -> np.ndarray | None:
    """The ± errors of each point of a curve (:attr:`LineStyle.errors`); None for no error bars.  ``own``: the errors
    that come with the curve ("data": its window gives them while it shows the curve as they were measured, else
    None)."""
    if line.errors == "data":
        return np.abs(np.asarray(own, dtype=float)) if own is not None and len(own) == len(y) else None
    if line.errors == "constant" and line.error_value > 0:
        return np.full(len(y), float(line.error_value))
    if line.errors == "percent" and line.error_value > 0:
        return np.abs(y) * line.error_value / 100
    if line.errors == "curve" and 0 <= line.error_curve < len(items):
        ex, ey = items[line.error_curve].getData()
        if ex is None or not len(ex):
            return None
        if len(ey) == len(y) and np.allclose(ex, x, equal_nan=True):
            return np.abs(np.asarray(ey, dtype=float))
        ok = np.isfinite(ex) & np.isfinite(ey)
        if ok.sum() < 2:
            return None
        order = np.argsort(ex[ok])
        return np.abs(np.interp(x, ex[ok][order], ey[ok][order], left=np.nan, right=np.nan))
    return None


def _side_extent(items_lines: list, shifts: list) -> tuple[float, float] | None:
    """The lowest and highest Y of curves (with their Y offsets), in their own units (bars: from 0)."""
    lows, highs = [], []
    for (data_item, line), (_dx, dy) in zip(items_lines, shifts):
        low, high = data_item.dataBounds(1)
        if low is not None and high is not None and math.isfinite(low) and math.isfinite(high):
            if line.mode == "bars":
                low, high = min(low, 0.0), max(high, 0.0)
            lows.append(low + dy)
            highs.append(high + dy)
    return (min(lows), max(highs)) if lows and max(highs) > min(lows) else None


def _scale_range(scale: ScaleStyle, extent: tuple[float, float], axis: pg.AxisItem, size: float):
    """The range of a Y scale for curves spanning ``extent``: as the user wants it, the data exactly, or rounded."""
    if scale.mode == "user" and scale.minimum is not None and scale.maximum is not None \
            and scale.maximum > scale.minimum:
        return scale.minimum, scale.maximum
    if scale.mode == "maxmin":
        return extent
    return round_range(axis, extent[0], extent[1], size)


def _second_axis(plot: pg.PlotWidget, style: CurveStyle, drawn: list) -> dict[int, QtGui.QTransform]:
    """The curves against the second Y axis (right): drawn on the left axis's scale (their range mapped onto the
    left one's), the right axis numbering their own values (following the zoom).  ``drawn``: (data item, line
    settings, (dx, dy) offsets) of every curve; returns the transform of each curve that is moved (by index)."""
    item = plot.getPlotItem()
    right_axis, left_axis, view = item.getAxis("right"), item.getAxis("left"), item.getViewBox()
    on_right = [k for k, (data_item, line, _shift) in enumerate(drawn) if line.axis == "right" and line.show]
    active = bool(on_right) and not style.scale["y"].log
    if not active:
        if getattr(plot, "_y2", None) is not None:  # back to one axis
            plot._y2 = None
            right_axis.linkToView(view)
            right_axis.setStyle(showValues=style.axes["right"].show_values)
            for axis in (left_axis, right_axis):
                saved = getattr(axis, "_before_y2", None)
                if saved is not None:
                    axis.enableAutoSIPrefix(saved[2])
                    axis.setLabel(saved[0], units=saved[1])
                    axis.showLabel(bool(saved[0] or saved[1]))
                    axis._before_y2 = None
        return {}
    left = [k for k, (_data_item, line, _shift) in enumerate(drawn) if k not in on_right and line.show]
    right_extent = _side_extent([drawn[k][:2] for k in on_right], [drawn[k][2] for k in on_right])
    if right_extent is None:
        return {}
    size = max(view.height(), 1.0)
    left_extent = _side_extent([drawn[k][:2] for k in left], [drawn[k][2] for k in left]) or right_extent
    low, high = _scale_range(style.scale["y"], left_extent, left_axis, size)
    r_low, r_high = _scale_range(style.scale["y2"], right_extent, right_axis, size)
    factor = (high - low) / (r_high - r_low)
    plot._y2 = (factor, low, r_low)
    if getattr(right_axis, "_before_y2", None) is None:
        for axis in (left_axis, right_axis):  # (given back when the second axis goes)
            axis._before_y2 = (axis.labelText, axis.labelUnits, axis.autoSIPrefix)
    right_axis.unlinkFromView()
    if not getattr(plot, "_y2_follows", False):
        view.sigYRangeChanged.connect(lambda *_args, plot=plot: _follow_second_axis(plot))
        plot._y2_follows = True
    _follow_second_axis(plot)
    item.showAxis("right")
    right_axis.setStyle(showValues=True)  # (its own numbers: e.g. the journal style numbers the left one only)
    for axis, ks in ((right_axis, on_right), (left_axis, left)):  # their titles: the curves' quantity
        signals = {getattr(drawn[k][0], "signal", None) for k in ks}
        if len(signals) == 1 and None not in signals:
            set_axis_label(axis, *signals.pop())
        elif axis is right_axis:  # (curves of one unit: numbered in it, e.g. nS — not in raw numbers)
            names = {drawn[k][0].name() for k in ks}
            units = {signal[1] for signal in signals if signal is not None}
            set_axis_label(axis, names.pop() if len(names) == 1 else "Second axis",
                           units.pop() if len(units) == 1 and None not in signals else "")
    return {k: QtGui.QTransform(1.0, 0.0, 0.0, factor, drawn[k][2][0], low + (drawn[k][2][1] - r_low) * factor)
            for k in on_right}


def _follow_second_axis(plot: pg.PlotWidget) -> None:
    """The right axis's numbers for the left axis's range (zoom, automatic range)."""
    mapping = getattr(plot, "_y2", None)
    if mapping is None:
        return
    factor, low, r_low = mapping
    try:
        y0, y1 = plot.getPlotItem().getViewBox().viewRange()[1]
        plot.getPlotItem().getAxis("right").setRange(r_low + (y0 - low) / factor, r_low + (y1 - low) / factor)
    except RuntimeError:  # (the graph was closed)
        pass


# ----------------------------------------------------------------- annotations
def _annotation_menu(plot: pg.PlotWidget, index: int, position: QtCore.QPoint, text: bool) -> None:
    """Right click on an annotation: edit (a text) or remove it."""
    menu = QtWidgets.QMenu()
    if text:
        menu.addAction("Edit text…", lambda: _edit_annotation(plot, index))
    menu.addAction("Remove\tDel", lambda: _remove_annotation(plot, index))
    menu.exec(position)


def _edit_annotation(plot: pg.PlotWidget, index: int) -> None:
    spec = plot.curve_style.annotations[index]
    text, ok = QtWidgets.QInputDialog.getText(plot, "Text on the graph", "Text", text=spec.text)
    if ok:
        spec.text = text
        _apply_annotations(plot, plot.curve_style)


def _remove_annotation(plot: pg.PlotWidget, index: int) -> None:
    del plot.curve_style.annotations[index]
    _apply_annotations(plot, plot.curve_style)


def remove_annotation(plot: pg.PlotWidget, spec: Annotation) -> bool:
    """The text or arrow ``spec`` off the graph and out of its settings; False if it is no longer there."""
    style = getattr(plot, "curve_style", None)
    index = next((k for k, other in enumerate(style.annotations) if other is spec), None) if style else None
    if index is None:
        return False
    _remove_annotation(plot, index)
    return True


def chosen_annotation(plot) -> Annotation | None:
    """The text or arrow chosen on ``plot`` (clicked: its dashed frame shown), or None."""
    return next((item.spec for item in getattr(plot, "_annotations", []) if item.is_chosen()), None)


def remove_chosen_annotation(plot) -> bool:
    """The Delete key of the main window: the text or arrow chosen on ``plot`` goes; False if none is chosen."""
    spec = chosen_annotation(plot)
    return spec is not None and remove_annotation(plot, spec)


class _Choosable:
    """What the texts and the arrows on a graph share: a click (or a drag) chooses one — a dashed frame around it, as
    around a text chosen on a map, left out of copies — and Delete or Backspace removes it; a click beside it on the
    graph lets it go.  (Before the pyqtgraph item in the bases; the item has ``plot`` and ``spec``.)"""

    plot: pg.PlotWidget
    spec: Annotation

    def _make_choosable(self) -> None:
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, True)
        self.setCursor(QtCore.Qt.CursorShape.SizeAllCursor)
        self._frame = QtWidgets.QGraphicsRectItem(self)
        pen = QtGui.QPen(CHOSEN_COLOUR, 1, QtCore.Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self._frame.setPen(pen)
        self._frame.setData(HIDDEN_IN_COPIES, True)
        self._frame.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
        self._frame.hide()

    def _place_frame(self) -> None:
        """The dashed frame around the text or the arrow as drawn now."""

    def choose(self) -> None:
        self.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)

    def is_chosen(self) -> bool:
        return self.scene() is not None and self.scene().focusItem() is self

    def focusInEvent(self, event):  # noqa: N802 (Qt name)
        super().focusInEvent(event)
        self._place_frame()
        self._frame.show()

    def focusOutEvent(self, event):  # noqa: N802 (Qt name)
        super().focusOutEvent(event)
        self._frame.hide()

    def sceneEvent(self, event):  # noqa: N802 (Qt name)
        # Delete is also the main window's key (profiles, Localize acquisition): the text or arrow chosen keeps it
        if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in REMOVE_KEYS:
            event.accept()
            return True
        return super().sceneEvent(event)

    def keyPressEvent(self, event):  # noqa: N802 (Qt name)
        if event.key() not in REMOVE_KEYS:
            super().keyPressEvent(event)
            return
        event.accept()
        plot, spec = self.plot, self.spec  # (removed once out of this item's own key event: it is made again)
        QtCore.QTimer.singleShot(0, plot, lambda: remove_annotation(plot, spec))


class _TextAnnotation(_Choosable, pg.TextItem):
    """A text on the graph: drag it with the mouse, a click chooses it (Delete: remove), double-click it to edit it,
    right click: edit or remove."""

    def __init__(self, plot: pg.PlotWidget, index: int, spec: Annotation, style: CurveStyle):
        super().__init__(anchor=(0, 0), color=QtGui.QColor(*annotation_colour(plot, spec)))
        self.plot, self.index, self.spec = plot, index, spec
        font = _font(style, max(1, round(spec.size)))
        font.setBold(spec.bold)
        self.setFont(font)
        self.setHtml(math_html(spec.text))
        self.setPos(spec.x, spec.y)
        self.setZValue(900)
        self._drag = None
        self._make_choosable()

    def _place_frame(self) -> None:
        self._frame.setRect(self.textItem.mapRectToParent(self.textItem.boundingRect()))  # (in pixels)

    def mouseDragEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        if ev.button() != QtCore.Qt.MouseButton.LeftButton:
            ev.ignore()
            return
        ev.accept()
        view = self.getViewBox()
        if ev.isStart():
            self._drag = (view.mapSceneToView(ev.buttonDownScenePos()), QtCore.QPointF(self.pos()))
            self.choose()
        if self._drag is None:
            return
        start, origin = self._drag
        moved = origin + (view.mapSceneToView(ev.scenePos()) - start)
        self.setPos(moved)
        spec = self.plot.curve_style.annotations[self.index]
        spec.x, spec.y = moved.x(), moved.y()

    def mouseClickEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        if ev.button() == QtCore.Qt.MouseButton.RightButton:
            ev.accept()
            self.choose()  # (what the menu acts on)
            _annotation_menu(self.plot, self.index, ev.screenPos().toPoint(), text=True)
        elif ev.button() == QtCore.Qt.MouseButton.LeftButton:
            ev.accept()
            self.choose()
            if ev.double():
                _edit_annotation(self.plot, self.index)
        else:
            ev.ignore()


class _ArrowAnnotation(_Choosable, pg.GraphicsObject):
    """An arrow on the graph, from its tail to its head (axis units; the head and the line's width in pixels): drag
    its head or its tail to move that end, its line to move it whole; a click chooses it (Delete: remove); right
    click: remove it.  Only the mouse near its line (:attr:`REACH`) is the arrow's (:meth:`shape`)."""

    REACH = 7  # pixels

    def __init__(self, plot: pg.PlotWidget, index: int, spec: Annotation):
        super().__init__()
        self.plot, self.index, self.spec = plot, index, spec
        self.setZValue(900)
        self._drag = None
        self._make_choosable()

    def _ends(self) -> tuple[QtCore.QPointF, QtCore.QPointF]:
        return QtCore.QPointF(self.spec.x, self.spec.y), QtCore.QPointF(self.spec.x2, self.spec.y2)

    def _head(self) -> QtGui.QPolygonF | None:
        tail, head = self._ends()
        along, across = self.pixelVectors(pg.Point(head - tail))
        if along is None or (head - tail).manhattanLength() == 0:
            return None
        base = head - along * self.spec.head
        side = across * self.spec.head * 0.35
        return QtGui.QPolygonF([head, base + side, base - side])

    def boundingRect(self):  # noqa: N802 (Qt name)
        tail, head = self._ends()
        rect = QtCore.QRectF(tail, head).normalized()
        px, py = self.pixelVectors()
        if px is None:
            return rect
        pad = self.spec.head + self.spec.size + self.REACH
        return rect.adjusted(-abs(px.x()) * pad, -abs(py.y()) * pad, abs(px.x()) * pad, abs(py.y()) * pad)

    def shape(self):  # noqa: N802 (Qt name)
        """Within :attr:`REACH` pixels of its line or its ends: a click or a drag beside it is the graph's (its
        bounding box, along a slanted arrow, covers much of the graph)."""
        tail, head = (self.mapToDevice(p) for p in self._ends())
        if tail is None or head is None:
            return super().shape()
        line = QtGui.QPainterPath(tail)
        line.lineTo(head)
        stroker = QtGui.QPainterPathStroker()
        stroker.setWidth(2 * self.REACH)
        stroker.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        near = QtGui.QPainterPath()
        near.setFillRule(QtCore.Qt.FillRule.WindingFill)
        near.addPath(stroker.createStroke(line))
        for point in (tail, head):  # (also an arrow without length)
            near.addEllipse(point, self.REACH, self.REACH)
        mapped = self.mapFromDevice(near)
        return mapped if mapped is not None else super().shape()

    def contains(self, point) -> bool:  # Qt name
        # (Qt tests an item inside the graph's clipping by its box, not its shape: which item takes the click's focus)
        return self.shape().contains(point) and super().contains(point)

    def _place_frame(self) -> None:
        tail, head = self._ends()
        rect = QtCore.QRectF(tail, head).normalized()
        px, py = self.pixelVectors()
        if px is not None:
            pad = max(self.spec.head * 0.35, self.spec.size / 2) + 4  # pixels: around its head and its line
            rect = rect.adjusted(-abs(px.x()) * pad, -abs(py.y()) * pad, abs(px.x()) * pad, abs(py.y()) * pad)
        self._frame.setRect(rect)

    def viewTransformChanged(self):  # noqa: N802 (pyqtgraph name: the zoom changed the pixels' size)
        self.prepareGeometryChange()
        self._place_frame()

    def paint(self, painter, *_args):
        colour = QtGui.QColor(*annotation_colour(self.plot, self.spec))
        tail, head = self._ends()
        polygon = self._head()
        pen = QtGui.QPen(colour, self.spec.size)
        pen.setCosmetic(True)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(pen)
        end = (polygon[1] + polygon[2]) / 2 if polygon is not None else head  # (the line stops at the head)
        painter.drawLine(tail, end)
        if polygon is not None:
            outline = QtGui.QPen(colour, 1.0)
            outline.setCosmetic(True)
            painter.setPen(outline)
            painter.setBrush(QtGui.QBrush(colour))
            painter.drawPolygon(polygon)

    def _part(self, position: QtCore.QPointF) -> str | None:
        """What is under ``position`` (local units): "head", "tail", "line" or nothing."""
        tail, head = (self.mapToDevice(p) for p in self._ends())
        at = self.mapToDevice(position)
        if None in (tail, head, at):
            return None
        for name, point in (("head", head), ("tail", tail)):
            if math.hypot(point.x() - at.x(), point.y() - at.y()) <= self.REACH:
                return name
        dx, dy = head.x() - tail.x(), head.y() - tail.y()
        length2 = dx * dx + dy * dy
        t = 0.0 if length2 == 0 else min(max(((at.x() - tail.x()) * dx + (at.y() - tail.y()) * dy) / length2, 0), 1)
        close = math.hypot(tail.x() + t * dx - at.x(), tail.y() + t * dy - at.y()) <= self.REACH
        return "line" if close else None

    def mouseDragEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        if ev.button() != QtCore.Qt.MouseButton.LeftButton:
            ev.ignore()
            return
        if ev.isStart():
            part = self._part(ev.buttonDownPos())
            if part is None:
                ev.ignore()
                return
            self._drag = (part, ev.buttonDownPos(), dataclasses.replace(self.spec))
            self.choose()
        if self._drag is None:
            ev.ignore()
            return
        ev.accept()
        part, start, before = self._drag
        delta = ev.pos() - start
        spec = self.spec
        if part in ("tail", "line"):
            spec.x, spec.y = before.x + delta.x(), before.y + delta.y()
        if part in ("head", "line"):
            spec.x2, spec.y2 = before.x2 + delta.x(), before.y2 + delta.y()
        self.prepareGeometryChange()
        self._place_frame()
        self.update()
        if ev.isFinish():
            self._drag = None

    def mouseClickEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        button = ev.button()
        if button not in (QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.RightButton) \
                or self._part(ev.pos()) is None:
            ev.ignore()
            return
        ev.accept()
        self.choose()
        if button == QtCore.Qt.MouseButton.RightButton:
            _annotation_menu(self.plot, self.index, ev.screenPos().toPoint(), text=False)


def _apply_annotations(plot: pg.PlotWidget, style: CurveStyle) -> None:
    """The texts and arrows of the settings on the graph (made again: also after the window cleared its graph; the
    one chosen stays chosen)."""
    item = plot.getPlotItem()
    view = item.getViewBox()
    chosen = chosen_annotation(plot)
    for old in getattr(plot, "_annotations", []):
        if old.scene() is not None:
            view.removeItem(old)
    plot._annotations = []
    for index, spec in enumerate(style.annotations):
        if spec.kind == "arrow":
            annotation = _ArrowAnnotation(plot, index, spec)
        else:
            annotation = _TextAnnotation(plot, index, spec, style)
        view.addItem(annotation, ignoreBounds=True)
        plot._annotations.append(annotation)
        if spec is chosen:
            annotation.choose()


def _box_pixels(plot: pg.PlotWidget) -> QtCore.QSize:
    """The plot box of ``plot`` (inside its axes: where the curves are drawn), in pixels, as it will be drawn: the
    axes take the room of their numbers only as they are drawn (pyqtgraph), so the graph is drawn first (off
    screen) and its layout made to follow."""
    plot.grab()
    item = plot.getPlotItem()
    item.layout.activate()
    rect = item.vb.sceneBoundingRect()
    return QtCore.QSize(round(rect.width()), round(rect.height()))


def set_graph_size(plot: pg.PlotWidget, width_cm: float, height_cm: float, part: str = "graph") -> None:
    """The window resized so that the graph is ``width_cm`` × ``height_cm`` as copied and saved (96 pixels per inch on
    screen: File ▸ Save As keeps that size in cm), its fonts in points as they are.  ``part`` "box": the plot box
    inside the axes has that size, the axes, numbers and titles around it (the room they take may change with the
    size, e.g. other numbers: measured again until the box has its size)."""
    target = QtCore.QSize(round(width_cm / 2.54 * SCREEN_DPI), round(height_cm / 2.54 * SCREEN_DPI))
    window = plot.parentWidget()
    while window is not None and not isinstance(window, QtWidgets.QMdiSubWindow) and window.parentWidget() is not None:
        window = window.parentWidget()
    if window is None:
        return

    def step(rounds: int) -> None:
        try:
            change = target - (_box_pixels(plot) if part == "box" else plot.size())
        except RuntimeError:  # (closed meanwhile)
            return
        if change.isNull() or rounds <= 0:
            return
        window.resize(window.size() + change)
        QtCore.QTimer.singleShot(0, lambda: step(rounds - 1))  # (once the layouts have followed)

    step(6 if part == "box" else 3)


def graph_size_cm(plot: pg.PlotWidget) -> tuple[float, float]:
    """The graph's width and height as copied and saved (cm)."""
    return plot.width() / SCREEN_DPI * 2.54, plot.height() / SCREEN_DPI * 2.54


def box_size_cm(plot: pg.PlotWidget) -> tuple[float, float]:
    """The width and height of the plot box of ``plot`` (inside its axes) as copied and saved (cm)."""
    rect = plot.getPlotItem().vb.sceneBoundingRect()
    return rect.width() / SCREEN_DPI * 2.54, rect.height() / SCREEN_DPI * 2.54


def default_style(plot: pg.PlotWidget) -> CurveStyle:
    """The settings of a graph nobody has set: the program's look, with the zero marker of the
    x axis unless the window turned it off for this graph (``plot.zero_marker_x = False``)."""
    style = CurveStyle()
    style.zero_markers["x"] = getattr(plot, "zero_marker_x", True)
    return style


def _keep_drawn_apart(data_item: pg.PlotDataItem) -> None:
    """The line and the symbols of ``data_item`` that others draw instead (:attr:`_drawn_apart`) hidden, also after
    pyqtgraph shows them again (it does as the data or the look change)."""
    if "updateItems" not in data_item.__dict__:
        def updated(*args, ref=weakref.ref(data_item), **kwargs):  # (a weak reference: no cycle keeps it)
            item = ref()
            if item is not None:
                type(item).updateItems(item, *args, **kwargs)
                _hide_drawn_apart(item)

        data_item.updateItems = updated
        data_item.visibleChanged.connect(lambda ref=weakref.ref(data_item): _extras_visible(ref()))
    _hide_drawn_apart(data_item)


def _hide_drawn_apart(data_item: pg.PlotDataItem) -> None:
    line, symbols = getattr(data_item, "_drawn_apart", (False, False))
    if line:
        data_item.curve.hide()
    if symbols:
        data_item.scatter.hide()


def _extras_visible(data_item: pg.PlotDataItem | None) -> None:
    """What is drawn with a curve (spline, symbols, error bars) shown or hidden with it, e.g. by a click on the
    legend."""
    if data_item is None:
        return
    for extra in getattr(data_item, "_style_extras", []):
        try:
            extra.setVisible(data_item.isVisible())
        except RuntimeError:  # (removed meanwhile)
            pass


def restyle_curves(plot: pg.PlotWidget, full: bool = False) -> None:
    """Give the curves of ``plot`` their drawn settings (call it after drawing them again).

    Curves are numbered in drawing order (Line 0, Line 1, ...); a curve without its
    own line settings keeps the window's pen.  A graph without settings keeps the
    window's look and only gets the default zero marker (dashed line at x = 0).
    Then the callbacks of ``plot.after_restyle`` (what shows the curves' colours, e.g. a window's list of channels).
    """
    _restyle_curves(plot, full)
    for callback in getattr(plot, "after_restyle", ()):
        callback()


COLOUR_BY = {"": "Off: each curve its own colour", "curve": "One colour per curve, from the palette",
             "value": "Each point coloured by its value (Y)"}
COLOUR_RANGES = {"all": "The range of all the curves together", "each": "Each curve its own range"}
VALUE_LEVELS = 64  # colours of the curves coloured by their values (the segments of a colour drawn together)


PALETTE_PART_MIN = 1.0  # % of the palette at least between the two ends of the part used


def palette_part(low, high) -> tuple[float, float]:
    """The part of a palette used, in % (0 … 100, the low end first, at least :data:`PALETTE_PART_MIN` wide)."""
    try:
        low, high = sorted((min(max(float(low), 0.0), 100.0), min(max(float(high), 0.0), 100.0)))
    except (TypeError, ValueError):
        return 0.0, 100.0
    if high - low < PALETTE_PART_MIN:
        return 0.0, 100.0
    return low, high


def palette_cut(table: np.ndarray, low: float = 0.0, high: float = 100.0, reverse: bool = False) -> np.ndarray:
    """``table`` (n × RGB, its low end first) from ``low`` to ``high`` % of it, spread again over n colours (20 … 80:
    a fifth cut off at each end), then reversed if asked."""
    low, high = palette_part(low, high)
    table = np.asarray(table)
    if (low, high) != (0.0, 100.0):
        n = len(table)
        where = np.linspace(low, high, n) / 100.0 * (n - 1)
        index = np.arange(n)
        table = np.stack([np.interp(where, index, table[:, c].astype(float)) for c in range(table.shape[1])], axis=1)
        table = np.clip(np.round(table), 0, 255).astype(np.uint8)
    return np.ascontiguousarray(table[::-1] if reverse else table)


def palette_table(style: CurveStyle) -> np.ndarray | None:
    """The colours (256 × RGB) of the palette colouring the curves — the part of it chosen, reversed if chosen —;
    None when they keep their own colours."""
    if not style.colour_by:
        return None
    table = colormaps.lookup_table(style.colour_map or colormaps.DEFAULT_COLORMAP, 256)
    return palette_cut(table, style.colour_low, style.colour_high, style.colour_reverse)


def palette_colours(style: CurveStyle, shown: list[bool]) -> dict[int, QtGui.QColor]:
    """The colours the palette colouring the curves gives them — {curve number (drawing order): colour} for each shown
    curve: from the palette's low end to its high end in their order ("curve"), its middle ("value": a curve's colour
    in its legend, its list…); {} when the curves keep their own colours.  The same for the curves drawn, their
    legend, the window's list of channels and the Curve drawn settings (user's wish)."""
    table = palette_table(style)
    if table is None:
        return {}
    numbers = [k for k, show in enumerate(shown) if show]
    colours = {}
    for rank, k in enumerate(numbers):
        index = int(round(rank / max(len(numbers) - 1, 1) * 255)) if style.colour_by == "curve" else 128
        colours[k] = QtGui.QColor(*(int(c) for c in table[index]))
    return colours


def value_segments(x: np.ndarray, y: np.ndarray, table: np.ndarray, low: float, high: float,
                   pen: QtGui.QPen) -> list[pg.PlotCurveItem]:
    """A curve drawn in the colours of its values: each segment in the colour of its middle's value between ``low``
    and ``high`` (:data:`VALUE_LEVELS` colours of ``table``), those of a colour as one item."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    pairs = ok[:-1] & ok[1:]
    if not pairs.any():
        return []
    middle = 0.5 * (y[:-1] + y[1:])
    fraction = np.clip((middle - low) / (high - low), 0.0, 1.0) if high > low else np.full(middle.shape, 0.5)
    level = np.minimum((fraction * VALUE_LEVELS).astype(int), VALUE_LEVELS - 1)
    items = []
    for value in np.unique(level[pairs]):
        index = np.nonzero(pairs & (level == value))[0]
        xs, ys = np.empty(2 * len(index)), np.empty(2 * len(index))
        xs[0::2], xs[1::2] = x[index], x[index + 1]
        ys[0::2], ys[1::2] = y[index], y[index + 1]
        coloured = QtGui.QPen(pen)
        coloured.setColor(QtGui.QColor(*(int(c) for c in table[int((value + 0.5) / VALUE_LEVELS * 255)])))
        items.append(pg.PlotCurveItem(xs, ys, pen=coloured, connect="pairs"))
    return items


def _rug_symbol() -> QtGui.QPainterPath:
    """A rug's tick: a line up from the point, one symbol size long."""
    path = QtGui.QPainterPath()
    path.moveTo(0.0, 0.0)
    path.lineTo(0.0, -1.0)  # (a symbol's Y goes down the screen)
    return path


RUG_SYMBOL = _rug_symbol()


def _bar_item(x: np.ndarray, y: np.ndarray, dx: float, dy: float, horizontal: bool, fraction: float,
              colour: QtGui.QColor) -> pg.BarGraphItem:
    """Bars from 0 to each value — up from Y = 0 at each X, or (``horizontal``) along X from X = 0 at each Y —,
    ``fraction`` of the spacing of the points wide; touching bars (a histogram) have a darker edge."""
    along = y if horizontal else x
    steps = np.abs(np.diff(np.sort(along)))
    width = fraction * float(np.median(steps[steps > 0])) if np.any(steps > 0) else fraction
    edge = pg.mkPen(QtGui.QColor(colour).darker(160), width=1) if fraction >= 0.95 else None
    if horizontal:
        return pg.BarGraphItem(x0=np.minimum(x, 0.0) + dx, width=np.abs(x), y=y + dy, height=width, brush=colour,
                               pen=edge)
    return pg.BarGraphItem(x=x + dx, y0=dy, height=y, width=width, brush=colour, pen=edge)


def _write_values(plot: pg.PlotWidget, x: np.ndarray, y: np.ndarray, where: str, style: CurveStyle,
                  data_item: pg.PlotDataItem) -> None:
    """The values of a curve written at its points (:attr:`LineStyle.labels`): its Y above each point, or (``where``
    "beside": horizontal bars) its X beside the bar's end — in the colour of the axis titles, the numbers' size; not for
    more than :data:`MAX_LABELS` points."""
    if not len(x) or len(x) > MAX_LABELS:
        return
    view = plot.getPlotItem().getViewBox()
    colour = QtGui.QColor(*shown_colour(plot, style, "titles"))
    font = QtGui.QFont(style.font) if style.font else QtGui.QFont()
    font.setPointSizeF(style.text_size)
    for px, py in zip(x, y):
        value = abs(px) if where == "beside" else py
        anchor = ((0.0, 0.5) if px >= 0 else (1.0, 0.5)) if where == "beside" else (0.5, 1.0)
        text = pg.TextItem(f"{value:.4g}", color=colour, anchor=anchor)
        text.setFont(font)
        text.setPos(float(px), float(py))
        text.setVisible(data_item.isVisible())
        view.addItem(text, ignoreBounds=True)
        plot._style_extras.append(text)
        data_item._style_extras.append(text)


def _restyle_curves(plot: pg.PlotWidget, full: bool) -> None:
    style: CurveStyle | None = getattr(plot, "curve_style", None)
    if style is None:
        _zero_markers(plot, default_style(plot))
        return
    item = plot.getPlotItem()
    view = item.getViewBox()
    for bars in getattr(plot, "_style_bars", []):
        if bars.scene() is not None:
            view.removeItem(bars)
    plot._style_bars = []
    for extra in getattr(plot, "_style_extras", []):  # splines, steps, symbols of every n-th point, error bars
        if extra.scene() is not None:
            view.removeItem(extra)
    plot._style_extras = []
    data_items = item.listDataItems()
    drawn = []  # (data item, its settings, its offsets)
    shown = 0  # curves shown before (waterfall)
    for k, data_item in enumerate(data_items):
        if not hasattr(data_item, "_window_pen"):  # the window's own look, kept for "default"
            data_item._window_pen = pg.mkPen(data_item.opts["pen"])
            data_item._window_symbol = data_item.opts["symbol"]
            data_item._window_symbol_size = data_item.opts["symbolSize"]
            data_item._window_name = data_item.name()
        line = style.lines.get(k, LineStyle())
        drawn.append((data_item, line, (line.x_offset + shown * style.stack_x, line.y_offset + shown * style.stack_y)))
        if line.show:
            shown += 1
    # (each curve's own plot type; bars and rugs stay on the left axis — the second one is for lines and symbols)
    typed = [(data_item, dataclasses.replace(line, mode=style.mode_of(line),
                                             axis="left" if style.mode_of(line) in BAR_MODES + ("rug",) else line.axis),
              shift) for data_item, line, shift in drawn]
    transforms = _second_axis(plot, style, typed)
    table = palette_table(style)
    shown_items = [k for k, (_item, line, _shift) in enumerate(drawn) if line.show]
    given = palette_colours(style, [line.show for _item, line, _shift in drawn])
    value_ranges: dict[int, tuple[float, float]] = {}
    if table is not None:
        if style.colour_by == "value":
            ranges = {}
            for k in shown_items:
                _x, y = drawn[k][0].getData()
                finite = np.asarray(y, dtype=float)[np.isfinite(np.asarray(y, dtype=float))] if y is not None else []
                if len(finite):
                    ranges[k] = (float(np.min(finite)), float(np.max(finite)))
            if ranges:
                together = (min(r[0] for r in ranges.values()), max(r[1] for r in ranges.values()))
                value_ranges = ranges if style.colour_range == "each" else {k: together for k in ranges}

    def add(extra, data_item) -> None:  # drawn with its curve: where it is, shown with it (not a curve itself)
        extra.setTransform(data_item.transform())
        extra.setPos(data_item.pos())
        extra.setVisible(data_item.isVisible())
        extra.setZValue(data_item.zValue())
        view.addItem(extra, ignoreBounds=True)
        plot._style_extras.append(extra)
        data_item._style_extras.append(extra)

    for k, (data_item, line, (dx, dy)) in enumerate(drawn):
        data_item._style_extras = []
        data_item._drawn_apart = (False, False)
        _keep_drawn_apart(data_item)
        pen = QtGui.QPen(data_item._window_pen)
        if line.colour is not None:
            pen.setColor(QtGui.QColor(*line.colour))
        if k in given:  # (the palette's colour: one per curve, or its middle for a curve of values)
            pen.setColor(given[k])
        if line.width is not None:
            pen.setWidthF(line.width)
        pen.setStyle(LINE_STYLES.get(line.style, QtCore.Qt.PenStyle.SolidLine))
        colour = QtGui.QColor(pen.color())
        colour.setAlphaF(max(0.0, min(1.0, line.opacity)))
        pen.setColor(colour)
        data_item.setVisible(line.show)
        transform = transforms.get(k, QtGui.QTransform())
        position = (0.0, 0.0) if k in transforms else (dx, dy)
        if data_item.transform() != transform or (data_item.pos().x(), data_item.pos().y()) != position:
            data_item.setTransform(transform)
            data_item.setPos(*position)
            data_item.informViewBoundsChanged()  # (the automatic range includes the curve where it is now)
        mode = style.mode_of(line)
        data_item._bar_rect = None  # (where its bars are: the automatic range, curves_extent)
        if mode in BAR_MODES:  # bars from 0 to each value (horizontal ones: from X = 0)
            data_item.setPen(None)
            data_item.setFillLevel(None)
            # (its legend's sample: a square of the bars' colour — the curve's own symbols hidden)
            data_item.setSymbol("s")
            data_item.setSymbolSize(10)
            data_item.setSymbolPen(pg.mkPen(QtGui.QColor(colour).darker(160)))
            data_item.setSymbolBrush(pg.mkBrush(colour))
            data_item._drawn_apart = (True, True)
            _keep_drawn_apart(data_item)
            x, y = data_item.getData()
            if x is not None and len(x):
                ok = np.isfinite(x) & np.isfinite(y)
                bars = _bar_item(x[ok], y[ok], dx, dy, mode == "hbars", style.bar_width, colour)
                rect = bars.boundingRect()
                data_item._bar_rect = rect if rect.isValid() and ok.any() else None
                bars.setVisible(data_item.isVisible())  # (with its curve: a click on its legend hides both)
                bars.setZValue(data_item.zValue() - 1)  # (under the curves drawn with them: a normal curve, a rug)
                view.addItem(bars)  # (in the view, not the graph's curves: its list of curves stays theirs)
                plot._style_bars.append(bars)
                data_item._style_extras.append(bars)
                if line.labels:
                    _write_values(plot, x[ok] + dx, y[ok] + dy, "beside" if mode == "hbars" else "above", style,
                                  data_item)
            continue
        x, y = data_item.getData()
        has_data = x is not None and len(x) > 1
        if mode == "rug":  # a tick up from each point (its Y: the bottom of the ticks)
            data_item.setPen(None)
            data_item.setFillLevel(None)
            data_item.setSymbol(RUG_SYMBOL)
            data_item.setSymbolSize(line.symbol_size or RUG_SIZE)
            data_item.setSymbolPen(pg.mkPen(colour, width=max(1.0, pen.widthF() * 0.8)))
            data_item.setSymbolBrush(None)
            continue
        circles = mode in ("circles", "lines_circles")
        symbol = line.symbol if line.symbol is not None else ("o" if circles else data_item._window_symbol)
        size = line.symbol_size or (SYMBOL_SIZE if circles or line.symbol else data_item._window_symbol_size)
        every = max(1, int(line.symbol_every))
        fill = QtGui.QColor(colour)
        fill.setAlphaF(max(0.0, min(1.0, line.fill_opacity)))
        lines_drawn = mode in ("lines", "lines_circles")
        # The curve keeps its look (its legend shows it) but its own line or symbols are hidden when others are
        # drawn instead: a spline or steps, symbols on every n-th point.
        data_item._drawn_apart = (lines_drawn and line.connect in ("spline", "steps") and has_data,
                                  bool(symbol) and every > 1 and has_data)
        _keep_drawn_apart(data_item)
        if data_item._drawn_apart[0]:
            if line.connect == "spline":
                extra = pg.PlotCurveItem(*smooth_line(x, y), pen=pen, connect="finite")
            else:
                extra = pg.PlotCurveItem(step_edges(x), y, pen=pen, stepMode="center")
            if line.fill:
                extra.setFillLevel(0.0)
                extra.setBrush(pg.mkBrush(fill))
            add(extra, data_item)
        if k in value_ranges and lines_drawn and has_data and data_item.isVisible():
            for segments in value_segments(x, y, table, *value_ranges[k], pen):  # (over its own line)
                add(segments, data_item)
        data_item.setPen(pen if lines_drawn else None)
        data_item.setFillLevel(0.0 if line.fill else None)
        data_item.setFillBrush(pg.mkBrush(fill) if line.fill else None)
        symbol_pen, symbol_brush = pg.mkPen(colour), (None if line.hollow else pg.mkBrush(colour))
        data_item.setSymbol(symbol or None)
        if symbol:
            data_item.setSymbolSize(size)
            data_item.setSymbolPen(symbol_pen)
            data_item.setSymbolBrush(symbol_brush)
        if data_item._drawn_apart[1]:
            add(pg.ScatterPlotItem(x[::every], y[::every], symbol=symbol, size=size, pen=symbol_pen,
                                   brush=symbol_brush), data_item)
        errors = error_values(line, x, y, data_items, getattr(data_item, "data_errors", None)) \
            if has_data and not style.scale["y"].log else None
        if errors is not None:
            xe, ye, ee = x[::every], y[::every], errors[::every]
            ok = np.isfinite(xe) & np.isfinite(ye) & np.isfinite(ee)
            steps = np.abs(np.diff(np.sort(x[np.isfinite(x)])))
            cap = line.error_cap * float(np.median(steps[steps > 0])) * every if np.any(steps > 0) else 0.0
            if ok.any():
                add(pg.ErrorBarItem(x=xe[ok], y=ye[ok], top=ee[ok], bottom=ee[ok], beam=cap,
                                    pen=pg.mkPen(colour, width=max(1.0, pen.widthF() * 0.8))), data_item)
        if line.labels and has_data and data_item.isVisible() and k not in transforms:
            ok = np.isfinite(x) & np.isfinite(y)
            _write_values(plot, x[ok] + dx, y[ok] + dy, "above", style, data_item)
    _zero_markers(plot, style)
    _apply_titles(plot, style)
    _apply_legend(plot, style)
    _apply_annotations(plot, style)
    _apply_scales(plot, style, full)


def apply_style(plot: pg.PlotWidget, style: CurveStyle, resize: bool = True) -> None:
    """Give ``plot`` the drawn settings ``style`` (colours, axes, scales, curves, grid, legend, label); ``resize``:
    the window to the graph size of the settings, if they have one."""
    plot.curve_style = style.copy()
    style = plot.curve_style
    item = plot.getPlotItem()
    plot.setBackground(QtGui.QColor(*shown_colour(plot, style, "background")))
    item.setLogMode(x=style.scale["x"].log, y=style.scale["y"].log)
    for side in SIDES:
        _apply_axis(plot, side, style.axes[side], style)
    _apply_grid(plot, style)
    _apply_label(plot, style)
    left, top, right, bottom = end_label_room(item)  # (after the fonts: the half numbers at the ends of the axes)
    label = getattr(plot, "_panel_label", None)
    if label is not None and label.position.startswith("outside"):
        top = max(top, math.ceil(label.boundingRect().height()))  # (room above the graph for the label)
    item.layout.setContentsMargins(*(style.margin + extra for extra in (left, top, right, bottom)))
    restyle_curves(plot, full=True)
    if resize and style.size_cm:
        set_graph_size(plot, *style.size_cm, part=style.size_part)


def refresh_colours(plot) -> bool:
    """The colours of the graph ``plot`` again, in those it shows now (:func:`.graph_colours.of`: the theme changed,
    or it is being copied in the light colours) — its own where set, the program's on Auto: background, axes,
    titles, numbers, grid, zero markers, legend, panel label, texts and arrows.  A graph without settings: its zero
    markers (the rest, the program's, :func:`.graph_colours.apply` does).  True for a graph with settings."""
    if not isinstance(plot, pg.PlotWidget) or plot.getPlotItem() is None:  # (closed by pyqtgraph: no plot)
        return False
    style: CurveStyle | None = getattr(plot, "curve_style", None)
    if style is None:
        if getattr(plot, "_zero_markers", None) is not None:
            _zero_markers(plot, default_style(plot))
        return False
    plot.setBackground(QtGui.QColor(*shown_colour(plot, style, "background")))
    for side in SIDES:
        _apply_axis(plot, side, style.axes[side], style)
    _apply_grid(plot, style)
    _apply_label(plot, style)
    _zero_markers(plot, style)
    _apply_legend(plot, style)
    _apply_annotations(plot, style)
    return True


graph_colours.set_curve_styler(refresh_colours)


def line_style_from_pen(pen: QtGui.QPen) -> LineStyle:
    """The line settings that draw a curve like ``pen`` (colour, width, solid / dashed ...)."""
    colour = pen.color()
    style = next((name for name, qt_style in LINE_STYLES.items() if qt_style == pen.style()), "solid")
    return LineStyle(colour=(colour.red(), colour.green(), colour.blue()), style=style, width=pen.widthF())


def curve_names(plot: pg.PlotWidget) -> list[tuple[str, QtGui.QColor, float]]:
    """(name, the window's colour, width) of each curve of ``plot``, in drawing order."""
    result = []
    for k, data_item in enumerate(plot.getPlotItem().listDataItems()):
        pen = getattr(data_item, "_window_pen", None) or pg.mkPen(data_item.opts["pen"])
        name = getattr(data_item, "_window_name", None) or data_item.name()
        result.append((name or f"curve {k}", pen.color(), pen.widthF()))
    return result


def curve_colours(plot: pg.PlotWidget) -> list[QtGui.QColor]:
    """The colour each curve of ``plot`` is drawn in, in drawing order: its own in the Curve drawn settings, else the
    window's."""
    style = getattr(plot, "curve_style", None)
    names = curve_names(plot)
    given = palette_colours(style, [style.lines.get(k, LineStyle()).show for k in range(len(names))]) \
        if style is not None else {}
    colours = []
    for k, (_name, colour, _width) in enumerate(names):
        line = style.lines.get(k) if style is not None else None
        if k in given:  # (curves coloured by a palette)
            colours.append(QtGui.QColor(given[k]))
        else:
            colours.append(QtGui.QColor(*line.colour) if line is not None and line.colour is not None
                           else QtGui.QColor(colour))
    return colours


def axis_units(plot: pg.PlotWidget) -> dict[str, str]:
    """The units of the X and Y axes of ``plot`` (for the offsets of the curves), and y2: the second Y axis's."""
    item = plot.getPlotItem()
    return {"x": item.getAxis("bottom").labelUnits or "", "y": item.getAxis("left").labelUnits or "",
            "y2": (item.getAxis("right").labelUnits or "") if getattr(plot, "_y2", None) is not None else ""}


def axis_shown_units(plot: pg.PlotWidget) -> dict[str, str]:
    """The units the numbers of the X and Y axes of ``plot`` are written in now — their SI unit with the prefix
    shown, e.g. "mV", "nS" (a unit chosen in the settings, or the automatic prefix); another unit as it is (e.g.
    "S/V") —, and y2: the second Y axis's.  Curve drawn settings take the values typed in them."""
    item = plot.getPlotItem()

    def shown(axis) -> str:
        if axis.labelUnits:
            return ((axis.labelUnitPrefix or "") if axis.autoSIPrefix else "") + axis.labelUnits
        parts = getattr(axis, "title_parts", None)  # (a unit that is not SI: written in the title)
        return parts[1] if parts else ""

    return {"x": shown(item.getAxis("bottom")), "y": shown(item.getAxis("left")),
            "y2": shown(item.getAxis("right")) if getattr(plot, "_y2", None) is not None else ""}


def curve_units(plot: pg.PlotWidget) -> list[str | None]:
    """The unit of the values of each curve of ``plot`` (None where the window did not say)."""
    return [getattr(data_item, "signal", (None, None))[1] for data_item in plot.getPlotItem().listDataItems()]


def axis_titles(plot: pg.PlotWidget) -> dict[str, str]:
    """The window's own title of each axis (the name of the data), not the one of the settings."""
    item = plot.getPlotItem()
    return {side: getattr(item.getAxis(side), "_window_title", item.getAxis(side).labelText) or "" for side in SIDES}


def view_ranges(plot: pg.PlotWidget) -> dict[str, tuple[float, float]]:
    """The ranges shown: x, y (the left axis) and y2 (the second Y axis, if the graph has one)."""
    item = plot.getPlotItem()
    (x0, x1), (y0, y1) = item.vb.viewRange()
    log_x, log_y = item.ctrl.logXCheck.isChecked(), item.ctrl.logYCheck.isChecked()
    ranges = {"x": (10 ** x0, 10 ** x1) if log_x else (x0, x1), "y": (10 ** y0, 10 ** y1) if log_y else (y0, y1)}
    if getattr(plot, "_y2", None) is not None:
        ranges["y2"] = tuple(item.getAxis("right").range)
    return ranges


def grid_state(plot: pg.PlotWidget) -> tuple[bool, bool]:
    """Whether the vertical and the horizontal grid lines are shown (also by the grid button of the graph)."""
    ctrl = plot.getPlotItem().ctrl
    return ctrl.xGridCheck.isChecked(), ctrl.yGridCheck.isChecked()


def axis_base_units(plot: pg.PlotWidget) -> dict[str, str]:
    """The unit of the values along X, Y (the left axis) and y2 (the second Y axis; "" without one) of ``plot``,
    whatever prefix its numbers have — also a unit that is not SI, written in the title (e.g. "a.u.")."""
    item = plot.getPlotItem()

    def unit(axis) -> str:
        if axis.labelUnits:
            return axis.labelUnits
        parts = getattr(axis, "title_parts", None)
        return parts[1] if parts else ""

    return {"x": unit(item.getAxis("bottom")), "y": unit(item.getAxis("left")),
            "y2": unit(item.getAxis("right")) if getattr(plot, "_y2", None) is not None else ""}


@dataclasses.dataclass
class CopiedLook:
    """Copy Drawn Settings: the settings of a graph (as its dialog shows them), the units of its axes
    (:func:`axis_base_units`) and the part of the graph it showed (view coordinates: (x0, x1), (y0, y1))."""

    style: CurveStyle
    units: dict[str, str]
    view: tuple[tuple[float, float], tuple[float, float]]


def copied_look(plot: pg.PlotWidget) -> CopiedLook:
    """Copy Drawn Settings of ``plot``: its whole look, its grid lines also turned on / off by its grid button."""
    style = (getattr(plot, "curve_style", None) or default_style(plot)).copy()
    style.grid_lines.x, style.grid_lines.y = grid_state(plot)
    (x0, x1), (y0, y1) = plot.getPlotItem().vb.viewRange()
    return CopiedLook(style, axis_base_units(plot), ((x0, x1), (y0, y1)))


def _moved(value: float, source: tuple[float, float], target: tuple[float, float]) -> float:
    """``value`` at the same fraction of the ``target`` range as it is of the ``source`` range."""
    (a, b), (c, d) = source, target
    return value if b == a else c + (value - a) / (b - a) * (d - c)


def pasted_style(look: CopiedLook, plot: pg.PlotWidget) -> CurveStyle:
    """The settings Paste Drawn Settings gives ``plot``: the look copied — colours, curves, fonts, axis titles,
    legend, panel label, grid lines, texts and arrows, graph size — but what is written in the unit of an axis (its
    range and tick increment, the unit of its numbers, the offsets of the curves and the waterfall step along it,
    constant error bars) only where the axis of ``plot`` has the same unit; elsewhere its own: dI/dV in siemens pasted
    on normalised curves (a.u.) would show them in the copied 0 … 6 nS.  Along such an axis the texts and arrows keep
    their place in the graph (e.g. 10 % from its top)."""
    style = look.style.copy()
    own = (getattr(plot, "curve_style", None) or default_style(plot)).copy()
    units = axis_base_units(plot)
    same = {direction: look.units.get(direction, "") == units[direction] for direction in ("x", "y", "y2")}
    for direction in ("x", "y", "y2"):
        if not same[direction]:
            style.scale[direction] = own.scale[direction]
    right = "y2" if style.second_axis() else "y"
    for side in SIDES:
        if not same["x" if side in ("bottom", "top") else "y" if side == "left" else right]:
            style.axes[side].unit, style.axes[side].unit_text = own.axes[side].unit, own.axes[side].unit_text
    if not same["x"]:
        style.stack_x = own.stack_x
    if not same["y"]:
        style.stack_y = own.stack_y
    for index, line in style.lines.items():
        mine = own.lines.get(index, LineStyle())
        if not same["x"]:
            line.x_offset = mine.x_offset
        if not same["y2" if line.axis == "right" else "y"]:
            line.y_offset = mine.y_offset
            if line.errors == "constant":  # (± a value in the unit of the curve)
                line.errors, line.error_value = mine.errors, mine.error_value
    (x_from, y_from), (x_to, y_to) = look.view, plot.getPlotItem().vb.viewRange()
    for spec in style.annotations:
        if not same["x"]:
            spec.x, spec.x2 = _moved(spec.x, x_from, x_to), _moved(spec.x2, x_from, x_to)
        if not same["y"]:
            spec.y, spec.y2 = _moved(spec.y, y_from, y_to), _moved(spec.y2, y_from, y_to)
    return style


# --------------------------------------------------------------------- dialog
class _Swatch(QtWidgets.QPushButton):
    """A colour button (click it to choose another colour).  With ``auto`` (the colour drawn while on Auto) its colour
    can be None — Auto, the program's —, and its :attr:`auto_button` (*Auto*) puts it back there."""

    changed = QtCore.Signal()

    def __init__(self, title: str, auto=None):
        super().__init__()
        self.setObjectName("swatch")
        self.setFixedSize(46, 20)
        self.title = title
        self.auto_colour = tuple(auto) if auto is not None else None
        self.auto_button: QtWidgets.QToolButton | None = None
        if self.auto_colour is not None:
            self.auto_button = QtWidgets.QToolButton()
            self.auto_button.setText("Auto")
            self.auto_button.setToolTip("The program's colour (light or dark with the theme: View ▸ Theme ▸ Graph "
                                        "Colours)")
            self.auto_button.clicked.connect(self._auto_clicked)
        self.colour = None if self.auto_colour is not None else BLACK
        self.clicked.connect(self._choose)
        self.set_colour(self.colour)

    def shown(self) -> tuple[int, int, int]:
        """The colour drawn: its own, else the program's (Auto)."""
        return self.colour if self.colour is not None else (self.auto_colour or BLACK)

    def set_colour(self, colour) -> None:
        self.colour = tuple(int(v) for v in colour)[:3] if colour is not None else None
        if self.colour is None and self.auto_colour is None:
            self.colour = BLACK
        self.setStyleSheet(f"QPushButton#swatch {{ background-color: rgb{self.shown()}; "
                           "border: 1px solid #8a8a8a; border-radius: 3px; }")
        if self.auto_button is not None:
            self.auto_button.setEnabled(self.colour is not None)

    def _auto_clicked(self) -> None:
        self.set_colour(None)
        self.changed.emit()

    def _choose(self) -> None:
        dialog = colour_dialog(QtGui.QColor(*self.shown()), self.window(), self.title)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            chosen = dialog.selectedColor()
            self.set_colour((chosen.red(), chosen.green(), chosen.blue()))
            self.changed.emit()
        dialog.deleteLater()


def _radios(box: QtWidgets.QGroupBox, choices: dict, columns: int = 1) -> dict:
    grid = QtWidgets.QGridLayout(box)
    group = QtWidgets.QButtonGroup(box)
    buttons = {}
    for k, (key, text) in enumerate(choices.items()):
        button = QtWidgets.QRadioButton(text)
        group.addButton(button)
        grid.addWidget(button, k // columns, k % columns)
        buttons[key] = button
    return buttons


def _checked(buttons: dict, default):
    return next((key for key, button in buttons.items() if button.isChecked()), default)


def _spin(low: float, high: float, step: float, decimals: int = 1, suffix: str = "") -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setSingleStep(step)
    spin.setDecimals(decimals)
    spin.setSuffix(suffix)
    return spin


def _int_spin(low: int, high: int, suffix: str = "") -> QtWidgets.QSpinBox:
    spin = QtWidgets.QSpinBox()
    spin.setRange(low, high)
    spin.setSuffix(suffix)
    return spin


class _LegendNameEditor(QtWidgets.QStyledItemDelegate):
    """The names of the legend's list (Grid, legend & label ▸ Legend), edited in place on a double click: the name as
    written (HTML: <i>, <sub>…; the window's own when the curve has none) beside the B, I, U, X₂, X² and Ω buttons.
    The graph follows what is typed; Enter or a click elsewhere keeps the name, Esc puts the one before back."""

    def __init__(self, dialog: "CurveDrawSettingsDialog", listing: QtWidgets.QListWidget):
        super().__init__(listing)
        self.dialog = dialog
        self.editor: QtWidgets.QWidget | None = None  # the one open, and its text field
        self.edit: QtWidgets.QLineEdit | None = None
        self.buttons: dict[str, QtWidgets.QToolButton] = {}
        self._curve = -1
        self._before = ""   # the curve's own name when the editing started (Esc)
        self._filled: QtWidgets.QWidget | None = None

    def createEditor(self, parent, _option, index):  # noqa: N802 (Qt)
        editor = QtWidgets.QWidget(parent)
        editor.setAutoFillBackground(True)
        row = QtWidgets.QHBoxLayout(editor)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        edit = QtWidgets.QLineEdit(editor)
        edit.setPlaceholderText("the window's")
        edit.setToolTip("The name of this curve in the legend: Enter keeps it, Esc puts it back")
        letters, self.buttons = self.dialog._letter_buttons(edit, hint=False, parent=editor)
        row.addWidget(edit, 1)
        row.addWidget(letters)
        editor.setFocusProxy(edit)
        edit.installEventFilter(self)
        edit.textChanged.connect(self._typed)
        self.editor, self.edit, self._curve = editor, edit, index.data(QtCore.Qt.ItemDataRole.UserRole)
        return editor

    def setEditorData(self, editor, index):  # noqa: N802 (Qt)
        if editor is not self.editor or self._filled is editor:  # (once: not again as the list's text changes)
            return
        self._filled = editor
        k = index.data(QtCore.Qt.ItemDataRole.UserRole)
        self._before = self.dialog.style_.lines.get(k, LineStyle()).name
        self.edit.blockSignals(True)
        self.edit.setText(self.dialog.curve_name(k))
        self.edit.blockSignals(False)
        self.edit.selectAll()

    def setModelData(self, _editor, model, index):  # noqa: N802 (Qt)
        k = index.data(QtCore.Qt.ItemDataRole.UserRole)
        model.setData(index, self.dialog.legend_entry_text(k), QtCore.Qt.ItemDataRole.DisplayRole)

    def updateEditorGeometry(self, editor, option, _index):  # noqa: N802 (Qt)
        rect = option.rect  # (as tall as its buttons need, over the row below if the rows are lower)
        # Within the list's visible width (user's wish): a long name makes its row wider than the list, and the
        # buttons at the editor's right end — X², Ω (Greek letters and symbols) — went out of sight
        left = max(0, rect.x())
        room = editor.parentWidget().width() - left if editor.parentWidget() is not None else rect.width()
        width = max(min(rect.width(), room), editor.minimumSizeHint().width())
        editor.setGeometry(left, rect.y(), width, max(rect.height(), editor.sizeHint().height()))

    def destroyEditor(self, editor, index):  # noqa: N802 (Qt)
        if editor is self.editor:
            self.editor, self.edit, self.buttons, self._filled = None, None, {}, None
        super().destroyEditor(editor, index)

    def _typed(self, text: str) -> None:
        self.dialog.set_curve_name(self._curve, text)

    def finish(self, keep: bool = True) -> None:
        """The name kept (or the one before put back) and the editor closed."""
        editor = self.editor
        if editor is None:
            return
        if not keep:
            self.dialog.set_curve_name(self._curve, self._before)
        self.commitData.emit(editor)
        self.closeEditor.emit(editor, QtWidgets.QAbstractItemDelegate.EndEditHint.NoHint)

    def _focus_left(self) -> None:
        focus = QtWidgets.QApplication.focusWidget()
        while focus is not None:
            if focus is self.editor:
                return
            focus = focus.parentWidget()
        self.finish()

    def eventFilter(self, watched, event):  # noqa: N802 (Qt)
        if self.edit is not None and watched is self.edit:
            if event.type() == QtCore.QEvent.Type.KeyPress:
                if event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
                    self.finish(keep=True)  # (not the window's OK)
                    return True
                if event.key() == QtCore.Qt.Key.Key_Escape:
                    self.finish(keep=False)  # (not the window's Cancel)
                    return True
            elif (event.type() == QtCore.QEvent.Type.FocusOut
                  and event.reason() != QtCore.Qt.FocusReason.PopupFocusReason):  # (Ω's table: still editing)
                QtCore.QTimer.singleShot(0, self, self._focus_left)
            return False
        return super().eventFilter(watched, event)


def _colour_square(colour: QtGui.QColor) -> QtGui.QIcon:
    """A square of ``colour`` (a curve's, in the legend's list)."""
    pixmap = QtGui.QPixmap(14, 14)
    pixmap.fill(colour)
    return QtGui.QIcon(pixmap)


def _palette_strip(table: np.ndarray, width: int = 64, height: int = 12) -> QtGui.QPixmap:
    """A strip of the colours ``table`` (n × RGB), ``width`` × ``height`` pixels."""
    index = np.linspace(0, len(table) - 1, width).round().astype(int)
    strip = np.ascontiguousarray(np.repeat(np.asarray(table, dtype=np.uint8)[index][np.newaxis, :, :], height, axis=0))
    image = QtGui.QImage(strip.data, width, height, width * 3, QtGui.QImage.Format.Format_RGB888).copy()
    return QtGui.QPixmap.fromImage(image)


def _palette_icon(name: str) -> QtGui.QIcon:
    """A strip of the palette ``name`` (its list in Curves coloured by a palette)."""
    return QtGui.QIcon(_palette_strip(colormaps.lookup_table(name, 64)))


class CurveDrawSettingsDialog(QtWidgets.QDialog):
    """Curve drawn settings for a graph of curves: two tabs ("Colour & general settings", "Scale & axis
    settings") and the curves, the grid / legend / panel label, the texts and arrows, and the fonts / size / saved
    settings.  The graph shows every change at once (``apply``); OK keeps the settings, Cancel puts the look before
    back, "OK to all" gives them to every graph of curves, "Default" shows the program's default look (the texts and
    arrows, the graph's own, stay)."""

    def __init__(self, style: CurveStyle, curves: list[tuple[str, QtGui.QColor, float]],
                 view_range: dict[str, tuple[float, float]] | None = None,
                 apply: Callable[[CurveStyle], None] | None = None, parent=None,
                 default: CurveStyle | None = None, units: dict[str, str] | None = None,
                 graph_size: tuple[float, float] | None = None, titles: dict[str, str] | None = None,
                 curve_units: list[str | None] | None = None, shown_units: dict[str, str] | None = None,
                 box_size: tuple[float, float] | None = None, palette: graph_colours.GraphColours | None = None):
        """``units``: the SI unit of each direction's values ("x", "y", "y2"); ``shown_units``: the unit the graph writes
        them in now (:func:`axis_shown_units`, e.g. "nS") — the scale, the offsets and the error values are written and
        typed in it (a number alone: in it; else with its own unit, e.g. "500 pS").  ``graph_size``, ``box_size``: the
        size of the whole graph and of its plot box now (cm); ``palette``: the program's colours the graph shows (what
        the colours on Auto are drawn in; default: those in use)."""
        super().__init__(parent)
        self.setWindowTitle("Curve drawn settings")
        self.style_ = style.copy()
        self.palette = palette or graph_colours.current()
        self.default = (default or CurveStyle()).copy()  # what "Default" shows
        self.curves = curves
        self.view_range = view_range or {"x": (0.0, 1.0), "y": (0.0, 1.0)}
        self.units = units or {"x": "", "y": ""}
        self.shown_units = dict(shown_units or {})
        self._unit_as_shown: dict[str, str] = {}  # (an axis without a unit chosen: the one its box showed at first)
        self._scale_factor = 1.0  # (the scale's numbers as typed × this: values in SI)
        self.graph_size = graph_size  # the graph's size now (cm)
        self.box_size = box_size      # its plot box's (cm)
        self.titles = titles or {}    # the window's own axis titles (Restore original)
        self.curve_units = curve_units or []  # the unit of each curve's values (None: not known)
        self._apply = apply
        self.to_all = False
        self._side = "bottom"
        self._side_direction = "x"  # the scale the axis tab shows (x, y, y2)
        self._unit_written = False  # its unit is not SI (or none): the Unit box gives the unit written (typed)
        self._line = 0
        self._annotation = -1
        self._loading = False
        self._tabs = tabs = QtWidgets.QTabWidget()
        tabs.addTab(self._colour_tab(), "Colour && general settings")
        self._curves_page = self._curves_tab()
        tabs.addTab(self._curves_page, "Curves")
        self._axis_page = self._axis_tab()
        tabs.addTab(self._axis_page, "Scale && axis settings")
        self._grid_page = self._grid_tab()
        tabs.addTab(self._grid_page, "Grid, legend && label")
        tabs.addTab(self._annotations_tab(), "Texts && arrows")
        tabs.addTab(self._text_tab(), "Fonts, size && saved settings")
        tabs.setUsesScrollButtons(False)  # (every tab in sight: the window is as wide as they need)
        tabs.currentChanged.connect(self._tab_changed)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_cancel = QtWidgets.QPushButton("Cancel")
        self.btn_all = QtWidgets.QPushButton("OK to all")
        self.btn_default = QtWidgets.QPushButton("Default")
        self.btn_ok.setDefault(True)
        self.btn_ok.setToolTip("Keep the settings (the graph shows each change at once)")
        self.btn_cancel.setToolTip("The graph as it was before this window opened")
        self.btn_all.setToolTip("Give these settings to every graph of curves in the workspace")
        self.btn_default.setToolTip("The program's default look (Cancel: the look before)")
        for button in (self.btn_ok, self.btn_cancel, self.btn_all, self.btn_default):
            buttons.addWidget(button)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_all.clicked.connect(self._ok_to_all)
        self.btn_default.clicked.connect(lambda: self._set_look(self.default))
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addLayout(buttons)
        self.set_style(self.style_)
        # Every change shown on the graph at once — a moment after the last one (typing, a spin box held down)
        self._apply_timer = QtCore.QTimer(self, singleShot=True, interval=LIVE_DELAY_MS)
        self._apply_timer.timeout.connect(self.apply_now)
        self._follow_changes()

    # -- tab: colours and general --------------------------------------------
    def _colour_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        colours = QtWidgets.QGroupBox("Colour settings")
        grid = QtWidgets.QGridLayout(colours)
        self.swatches = {}
        for row, (key, text) in enumerate((("background", "Background:"), ("frame", "Frame:"),
                                           ("titles", "Axis titles:"), ("grid", "Grid && ticks:"),
                                           ("scales", "Scales:"))):
            grid.addWidget(QtWidgets.QLabel(text.replace("&&", "&")), row, 0)
            self.swatches[key] = _Swatch(f"{text.rstrip(':').replace('&&', '&')} colour",
                                         auto=getattr(self.palette, COLOUR_ROLES[key]))
            grid.addWidget(self.swatches[key], row, 1)
            grid.addWidget(self.swatches[key].auto_button, row, 2)
        print_button = QtWidgets.QPushButton("Print colours")
        print_button.setToolTip("Black on white, for printing")
        default_button = QtWidgets.QPushButton("Default colours")
        default_button.setToolTip("The program's colours — every colour on Auto, light or dark with the theme (also the "
                                  "curves' own colours)")
        print_button.clicked.connect(lambda: self._colour_preset("print"))
        default_button.clicked.connect(lambda: self._colour_preset("default"))
        grid.addWidget(print_button, 0, 3)
        grid.addWidget(default_button, 1, 3)
        grid.setColumnStretch(4, 1)
        layout.addWidget(colours)
        general = QtWidgets.QGroupBox("General settings")
        self.radio_mode = _radios(general, MODES)
        self.spin_bar_width = _int_spin(5, 100, " %")
        self.spin_bar_width.setToolTip("The width of the bars, in % of the spacing of the points (100 %: touching, as in "
                                       "a histogram)")
        bar_width = QtWidgets.QHBoxLayout()
        bar_width.addWidget(QtWidgets.QLabel("Bar width:"))
        bar_width.addWidget(self.spin_bar_width)
        bar_width.addStretch(1)
        general.layout().addLayout(bar_width, len(MODES), 0)
        layout.addWidget(general)
        stack = QtWidgets.QGroupBox("Waterfall: each curve moved from the one before")
        stack.setToolTip("Stacked curves (e.g. spectra along a line): curve n is moved by n times these values "
                         "(the units of the axes, e.g. 0.5 nA)")
        stack_layout = QtWidgets.QFormLayout(stack)
        self.edit_stack_x, self.edit_stack_y = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        for edit in (self.edit_stack_x, self.edit_stack_y):
            edit.setPlaceholderText("0")
        stack_layout.addRow("Along X:", self.edit_stack_x)
        stack_layout.addRow("Along Y:", self.edit_stack_y)
        layout.addWidget(stack)
        # The curves coloured by a palette of the palette folder (user's wish)
        coloured = QtWidgets.QGroupBox("Curves coloured by a palette")
        coloured.setToolTip("One colour per curve from a palette (e.g. spectra along a line, from blue to red), or "
                            "each point in the colour of its value — the palettes of the palette folder")
        coloured_form = QtWidgets.QFormLayout(coloured)
        self.combo_colour_by = QtWidgets.QComboBox()
        for key, text in COLOUR_BY.items():
            self.combo_colour_by.addItem(text, key)
        self.combo_curve_palette = QtWidgets.QComboBox()
        for name in colormaps.colormap_names():
            self.combo_curve_palette.addItem(_palette_icon(name), name, name)
        self.combo_curve_palette.setIconSize(QtCore.QSize(64, 12))
        self.combo_curve_palette.setToolTip("The palette (the palette folder's, as in Palette setting)")
        self.chk_palette_reverse = QtWidgets.QCheckBox("Reversed (from its high end to its low end)")
        # The part of the palette used (user's wish): e.g. 20 … 80 % — a fifth of its colours cut off at each end
        part = QtWidgets.QWidget()
        part_row = QtWidgets.QHBoxLayout(part)
        part_row.setContentsMargins(0, 0, 0, 0)
        self.spin_palette_low, self.spin_palette_high = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for spin, value, tip in ((self.spin_palette_low, 0.0, "Where the colours used start, in % of the palette as "
                                                              "its list shows it (0 %: its left end)"),
                                 (self.spin_palette_high, 100.0, "Where the colours used end, in % of the palette "
                                                                 "(100 %: its right end)")):
            spin.setRange(0.0, 100.0)
            spin.setDecimals(1)
            spin.setSingleStep(5.0)
            spin.setSuffix(" %")
            spin.setValue(value)
            spin.setToolTip(tip)
            spin.valueChanged.connect(self._palette_part_changed)
        self.label_palette_used = QtWidgets.QLabel()
        self.label_palette_used.setToolTip("The colours the curves take: the part of the palette chosen (reversed if "
                                           "chosen)")
        part_row.addWidget(QtWidgets.QLabel("from"))
        part_row.addWidget(self.spin_palette_low)
        part_row.addWidget(QtWidgets.QLabel("to"))
        part_row.addWidget(self.spin_palette_high)
        part_row.addWidget(self.label_palette_used)
        part_row.addStretch(1)
        self.combo_colour_range = QtWidgets.QComboBox()
        for key, text in COLOUR_RANGES.items():
            self.combo_colour_range.addItem(text, key)
        self.combo_colour_range.setToolTip("The values the palette spans: the lowest to the highest of all the curves, "
                                           "or of each curve")
        coloured_form.addRow("Colours:", self.combo_colour_by)
        coloured_form.addRow("Palette:", self.combo_curve_palette)
        coloured_form.addRow("", self.chk_palette_reverse)
        coloured_form.addRow("Colours used:", part)
        coloured_form.addRow("Values:", self.combo_colour_range)
        self.combo_colour_by.currentIndexChanged.connect(self._colour_by_changed)
        self.combo_curve_palette.currentIndexChanged.connect(self._palette_part_changed)
        self.chk_palette_reverse.toggled.connect(self._palette_part_changed)
        layout.addWidget(coloured)
        layout.addStretch(1)
        return page

    def palette_part(self) -> tuple[float, float]:
        """The part of the palette used, as shown (%: its low end first)."""
        return palette_part(self.spin_palette_low.value(), self.spin_palette_high.value())

    def _palette_part_changed(self, *_args) -> None:
        """The strip of the colours used, and the curves in them."""
        name = self.combo_curve_palette.currentData() or colormaps.DEFAULT_COLORMAP
        low, high = self.palette_part()
        table = palette_cut(colormaps.lookup_table(name, 256), low, high, self.chk_palette_reverse.isChecked())
        self.label_palette_used.setPixmap(_palette_strip(table, 96, 12))
        self._show_legend_colours()

    def _colour_by_changed(self, *_args) -> None:
        mode = self.combo_colour_by.currentData()
        for widget in (self.combo_curve_palette, self.chk_palette_reverse, self.spin_palette_low,
                       self.spin_palette_high, self.label_palette_used):
            widget.setEnabled(bool(mode))
        self.combo_colour_range.setEnabled(mode == "value")
        if hasattr(self, "swatch_line"):  # (the Curves tab: the palette gives the colours)
            self.swatch_line.setEnabled(not mode)
            self.swatch_line.setToolTip("The colours are given by the palette (Colour & general settings ▸ Curves "
                                        "coloured by a palette)" if mode else "")
        self._show_legend_colours()

    # -- tab: the curves ------------------------------------------------------
    def _curves_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        top = QtWidgets.QHBoxLayout()
        self.combo_line = QtWidgets.QComboBox()
        for k, (name, _colour, _width) in enumerate(self.curves):
            self.combo_line.addItem(f"Line {k}: {name}")
        self.combo_line.setToolTip("The curve whose look is set (Line 0 is drawn first)")
        self.combo_line.setMinimumWidth(220)
        self.chk_all_lines = QtWidgets.QCheckBox("Same for all curves")
        self.chk_all_lines.setToolTip("The settings below (but the colour and the legend name) given to every curve")
        top.addWidget(self.combo_line, 1)
        top.addWidget(self.chk_all_lines)
        layout.addLayout(top)

        line = QtWidgets.QGroupBox("Line")
        line_grid = QtWidgets.QGridLayout(line)
        self.chk_show_line = QtWidgets.QCheckBox("Show")
        self.swatch_line = _Swatch("Line colour")
        self.combo_style = QtWidgets.QComboBox()
        for key in LINE_STYLES:
            self.combo_style.addItem(key.replace("-", " ").capitalize(), key)
        self.spin_width = _spin(0.1, 20.0, 0.5)
        self.spin_opacity = _int_spin(5, 100, " %")
        self.combo_connect = QtWidgets.QComboBox()
        for key, text in CONNECTIONS.items():
            self.combo_connect.addItem(text, key)
        self.combo_connect.setToolTip("Straight lines between the points, a smooth line through them (cubic spline), "
                                      "or steps centred on them")
        self.combo_axis = QtWidgets.QComboBox()
        self.combo_axis.addItem("Left", "left")
        self.combo_axis.addItem("Right (second Y axis)", "right")
        self.combo_axis.setToolTip("Right: drawn against a second Y axis on the right with its own scale (e.g. dI/dV "
                                   "next to the current); its range: Scale & axis settings ▸ Right")
        for column, (text, widget) in enumerate((("", self.chk_show_line), ("Colour:", self.swatch_line),
                                                 ("Style:", self.combo_style), ("Width:", self.spin_width),
                                                 ("Opacity:", self.spin_opacity))):
            line_grid.addWidget(QtWidgets.QLabel(text), 0, column)
            line_grid.addWidget(widget, 1, column)
        line_grid.addWidget(QtWidgets.QLabel("Line:"), 2, 0)
        line_grid.addWidget(self.combo_connect, 2, 1, 1, 2)
        line_grid.addWidget(QtWidgets.QLabel("Y axis:"), 2, 3)
        line_grid.addWidget(self.combo_axis, 2, 4)
        self.combo_curve_mode = QtWidgets.QComboBox()
        for key, text in CURVE_MODES.items():
            self.combo_curve_mode.addItem(text, key)
        self.combo_curve_mode.setToolTip("This curve's own plot type — As the graph: General settings (Show lines, "
                                         "circles…); bars, horizontal bars (from X = 0 at each Y), or a rug: a tick up "
                                         "from each point (e.g. the values under a histogram)")
        self.chk_labels = QtWidgets.QCheckBox("Write its values")
        self.chk_labels.setToolTip("Its values written above its points or bars (beside horizontal bars)")
        line_grid.addWidget(QtWidgets.QLabel("Drawn as:"), 3, 0)
        line_grid.addWidget(self.combo_curve_mode, 3, 1, 1, 2)
        line_grid.addWidget(self.chk_labels, 3, 3, 1, 2)
        layout.addWidget(line)

        symbol = QtWidgets.QGroupBox("Symbols")
        symbol_grid = QtWidgets.QGridLayout(symbol)
        self.combo_symbol = QtWidgets.QComboBox()
        self.combo_symbol.addItem("As the plot type", None)
        self.combo_symbol.addItem("None", "")
        for key, text in SYMBOLS.items():
            self.combo_symbol.addItem(text, key)
        self.combo_symbol.setToolTip("As the plot type: circles with Show circles / lines and circles, else none")
        self.spin_symbol_size = _spin(1.0, 40.0, 1.0)
        self.chk_hollow = QtWidgets.QCheckBox("Hollow")
        self.spin_every = _int_spin(1, 1000)
        self.spin_every.setPrefix("every ")
        self.spin_every.setSuffix(" point(s)")
        self.spin_every.setToolTip("Symbols (and error bars) on every n-th point only: dense curves stay readable")
        for column, (text, widget) in enumerate((("Shape:", self.combo_symbol), ("Size:", self.spin_symbol_size),
                                                 ("On:", self.spin_every), ("", self.chk_hollow))):
            symbol_grid.addWidget(QtWidgets.QLabel(text), 0, column)
            symbol_grid.addWidget(widget, 1, column)
        layout.addWidget(symbol)

        errors = QtWidgets.QGroupBox("Error bars")
        error_grid = QtWidgets.QGridLayout(errors)
        self.combo_errors = QtWidgets.QComboBox()
        for key, text in ERRORS.items():
            self.combo_errors.addItem(text, key)
        self.edit_error_value = QtWidgets.QLineEdit()
        self.edit_error_value.setPlaceholderText("0")
        self.edit_error_value.setToolTip("± a value: in the unit of the Y axis (e.g. 2 pA); ± a percentage: in %")
        self.combo_error_curve = QtWidgets.QComboBox()
        for k, (name, _colour, _width) in enumerate(self.curves):
            self.combo_error_curve.addItem(f"Line {k}: {name}", k)
        self.combo_error_curve.setToolTip("± another curve: its values are the errors (e.g. a standard deviation "
                                          "measured with the data), point by point")
        self.spin_error_cap = _int_spin(0, 100, " %")
        self.spin_error_cap.setToolTip("The width of the caps, in % of the spacing of the points")
        for column, (text, widget) in enumerate((("Errors:", self.combo_errors), ("Value:", self.edit_error_value),
                                                 ("Curve:", self.combo_error_curve), ("Caps:", self.spin_error_cap))):
            error_grid.addWidget(QtWidgets.QLabel(text), 0, column)
            error_grid.addWidget(widget, 1, column)
        self.combo_errors.currentIndexChanged.connect(self._update_error_enabled)
        layout.addWidget(errors)

        fill = QtWidgets.QGroupBox("Fill and offset")
        fill_grid = QtWidgets.QGridLayout(fill)
        self.chk_fill = QtWidgets.QCheckBox("Fill the area down to 0")
        self.spin_fill_opacity = _int_spin(5, 100, " %")
        self.edit_x_offset, self.edit_y_offset = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        for edit, direction in ((self.edit_x_offset, "x"), (self.edit_y_offset, "y")):
            edit.setPlaceholderText("0")
            shown = self._shown_unit(direction) or self.units.get(direction, "")
            edit.setToolTip(f"Added to the {direction.upper()} of this curve, in the unit of its axis as the graph shows "
                            "it" + (f" ({shown}: a number alone is in {shown}; another unit can be typed, e.g. "
                                    f"0.5 {shown})" if shown else ""))
        fill_grid.addWidget(self.chk_fill, 0, 0)
        fill_grid.addWidget(QtWidgets.QLabel("Opacity:"), 0, 1)
        fill_grid.addWidget(self.spin_fill_opacity, 0, 2)
        fill_grid.addWidget(QtWidgets.QLabel("X offset:"), 1, 0)
        fill_grid.addWidget(self.edit_x_offset, 1, 1, 1, 2)
        fill_grid.addWidget(QtWidgets.QLabel("Y offset:"), 2, 0)
        fill_grid.addWidget(self.edit_y_offset, 2, 1, 1, 2)
        layout.addWidget(fill)
        names = QtWidgets.QLabel("The names in the legend: Grid, legend & label ▸ Legend (double-click a name)")
        names.setStyleSheet("color:#666;")
        layout.addWidget(names)
        layout.addStretch(1)
        self.line_widgets = (self.combo_line, self.chk_all_lines, self.swatch_line, self.combo_style, self.spin_width,
                             self.chk_show_line, self.spin_opacity, self.combo_connect, self.combo_axis,
                             self.combo_curve_mode, self.chk_labels, self.combo_symbol, self.spin_symbol_size, self.spin_every, self.chk_hollow,
                             self.combo_errors, self.edit_error_value, self.combo_error_curve, self.spin_error_cap,
                             self.chk_fill, self.spin_fill_opacity, self.edit_x_offset, self.edit_y_offset)
        for widget in self.line_widgets:
            widget.setEnabled(bool(self.curves))
        self.combo_line.currentIndexChanged.connect(self._line_changed)
        self.swatch_line.changed.connect(self._store_line)
        for widget in (self.combo_style, self.combo_symbol, self.combo_connect, self.combo_axis, self.combo_errors,
                       self.combo_error_curve, self.combo_curve_mode):
            widget.currentIndexChanged.connect(self._store_line)
        for widget in (self.spin_width, self.spin_opacity, self.spin_symbol_size, self.spin_fill_opacity,
                       self.spin_every, self.spin_error_cap):
            widget.valueChanged.connect(self._store_line)
        for widget in (self.chk_show_line, self.chk_hollow, self.chk_fill, self.chk_labels):
            widget.toggled.connect(self._store_line)
        for widget in (self.edit_x_offset, self.edit_y_offset, self.edit_error_value):
            widget.editingFinished.connect(self._store_line)
        return page

    def _update_error_enabled(self, *_args) -> None:
        kind = self.combo_errors.currentData()
        self.edit_error_value.setEnabled(bool(self.curves) and kind in ("constant", "percent"))
        self.combo_error_curve.setEnabled(bool(self.curves) and kind == "curve")
        self.spin_error_cap.setEnabled(bool(self.curves) and bool(kind))

    # -- tab: scales and axes -------------------------------------------------
    def _axis_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(page)
        self.list_sides = QtWidgets.QListWidget()
        self.list_sides.setIconSize(QtCore.QSize(40, 28))
        for side in SIDES:
            item = QtWidgets.QListWidgetItem(axis_side_icon(side), side.capitalize())
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            self.list_sides.addItem(item)
        portable.list_width(self.list_sides, 118)  # (wider if a name would be cut off: .portable)
        self.list_sides.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_sides.setFixedHeight(  # (the four axes in sight: Right was under a scroll bar)
            self.list_sides.sizeHintForRow(0) * len(SIDES) + 2 * self.list_sides.frameWidth() + 6)
        self.list_sides.currentRowChanged.connect(self._side_changed)
        grid.addWidget(self.list_sides, 0, 0, QtCore.Qt.AlignmentFlag.AlignTop)

        shown = QtWidgets.QVBoxLayout()
        self.chk_axis = QtWidgets.QCheckBox("Show axis")
        self.chk_values = QtWidgets.QCheckBox("Show values")
        self.chk_ticks = QtWidgets.QCheckBox("Show ticks")
        for box in (self.chk_axis, self.chk_values, self.chk_ticks):
            shown.addWidget(box)
        self.chk_zero = QtWidgets.QCheckBox("Show zero marker")
        self.chk_zero.setToolTip("Dashed line at 0 of this axis: Bottom / Top: vertical line at x = 0 "
                                 "(shown by default); Left / Right: horizontal line at y = 0")
        shown.addWidget(self.chk_zero)
        grid.addLayout(shown, 0, 1)

        title = QtWidgets.QGroupBox("Title and line")
        title_grid = QtWidgets.QGridLayout(title)
        self.edit_title = QtWidgets.QLineEdit()
        self.edit_title.setPlaceholderText("no title")
        self.edit_title.setToolTip("Rename the axis: its title (its unit is added); HTML allowed, e.g. "
                                   "<i>dI</i>/<i>dV</i>, V<sub>bias</sub>, 10<sup>3</sup>")
        self.btn_restore_title = QtWidgets.QPushButton("Restore original")
        self.btn_restore_title.setToolTip("The title the window gives this axis (the name of the data)")
        self.btn_restore_title.clicked.connect(lambda: self.edit_title.setText(self.titles.get(self._side, "")))
        self.spin_line_width = _spin(0.25, 10.0, 0.25, 2, " px")
        self.spin_tick_width = _spin(0.25, 10.0, 0.25, 2, " px")
        self.spin_tick_length = _int_spin(1, 30, " px")
        self.spin_minor = _int_spin(0, 9)
        self.spin_minor.setToolTip("Unnumbered ticks between two numbered ones")
        self.combo_axis_unit = QtWidgets.QComboBox()
        self.combo_axis_unit.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
        self.combo_axis_unit.setToolTip(
            "The unit the numbers are written in (e.g. nS: 0.34 nS rather than 340 pS): at first the one the axis "
            "shows now, kept whatever range is chosen (0.8 mV stays 0.8 mV, not 800 µV).  A unit that is not SI (e.g. "
            "a.u.), or none: the unit written after the title — Automatic (the window's), No unit, or type another "
            "(e.g. arb. units).  The values themselves are not changed (the scale below: in this unit)")
        self.combo_axis_unit.currentIndexChanged.connect(self._axis_unit_changed)
        self.combo_axis_unit.editTextChanged.connect(self._axis_unit_changed)
        title_grid.addWidget(QtWidgets.QLabel("Title:"), 0, 0)
        title_grid.addWidget(self.edit_title, 0, 1, 1, 2)
        title_grid.addWidget(self.btn_restore_title, 0, 3)
        # Bold, italic, underline, subscript, superscript: for the letters chosen in the title (or the whole of it,
        # chosen whole); Greek letters and symbols
        letters, self.btn_title_tag = self._letter_buttons(self.edit_title)
        title_grid.addWidget(letters, 1, 1, 1, 3)
        title_grid.addWidget(QtWidgets.QLabel("Unit:"), 4, 0)
        title_grid.addWidget(self.combo_axis_unit, 4, 1, 1, 2)  # (room for "Automatic (a. u.)", typed units)
        for row, ((text_a, widget_a), (text_b, widget_b)) in enumerate(
                (((("Axis line:"), self.spin_line_width), ("Ticks:", self.spin_tick_width)),
                 (("Tick length:", self.spin_tick_length), ("Minor ticks:", self.spin_minor))), start=2):
            title_grid.addWidget(QtWidgets.QLabel(text_a), row, 0)
            title_grid.addWidget(widget_a, row, 1)
            title_grid.addWidget(QtWidgets.QLabel(text_b), row, 2)
            title_grid.addWidget(widget_b, row, 3)
        grid.addWidget(title, 0, 2)

        scale = QtWidgets.QGroupBox("Scale")
        scale_grid = QtWidgets.QGridLayout(scale)
        self.radio_scale = {}
        group = QtWidgets.QButtonGroup(scale)
        for row, (key, text) in enumerate(SCALE_MODES.items()):
            self.radio_scale[key] = QtWidgets.QRadioButton(text)
            group.addButton(self.radio_scale[key])
            scale_grid.addWidget(self.radio_scale[key], row, 0, 1, 2)
        self.radio_scale["maxmin"].setToolTip("From the lowest to the highest value of the curves")
        self.radio_scale["auto"].setToolTip("The program's default: X from the first to the last point, Y from the "
                                            "round value below the curves to the one above (the axes end on ticks)")
        self.radio_scale["user"].setToolTip("The range and the tick spacing below")
        self.edit_min, self.edit_max, self.edit_increment, self.edit_log_step = (QtWidgets.QLineEdit()
                                                                                 for _ in range(4))
        validator = QtGui.QDoubleValidator()
        validator.setNotation(QtGui.QDoubleValidator.Notation.ScientificNotation)
        self.label_min, self.label_max = QtWidgets.QLabel("Left"), QtWidgets.QLabel("Right")
        self.label_increment = QtWidgets.QLabel("Increment")
        for row, (label, edit) in enumerate(((self.label_min, self.edit_min), (self.label_max, self.edit_max),
                                             (self.label_increment, self.edit_increment),
                                             (QtWidgets.QLabel("Log step"), self.edit_log_step)), start=3):
            edit.setValidator(validator)
            scale_grid.addWidget(label, row, 0)
            scale_grid.addWidget(edit, row, 1)
        self.edit_increment.setToolTip("Spacing of the numbered ticks (empty: automatic)")
        self.edit_log_step.setToolTip("Decades between numbered ticks (log scale)")
        # Where the numbered ticks are, whatever the range: automatic, from a first tick every step, or at positions
        self.combo_ticks = QtWidgets.QComboBox()
        for key, text in TICK_MODES.items():
            self.combo_ticks.addItem(text, key)
        self.combo_ticks.setToolTip("The numbered ticks — Automatic: round values (User: every Increment, the ends "
                                    "numbered too); First tick + step: at the first tick, then every step; Custom "
                                    "positions: at the values listed only.  Whatever the range (Max-Min, Auto, User); "
                                    "a linear scale")
        self.edit_tick_start, self.edit_tick_step, self.edit_tick_values = (QtWidgets.QLineEdit() for _ in range(3))
        for edit in (self.edit_tick_start, self.edit_tick_step):
            edit.setValidator(validator)
        self.edit_tick_start.setToolTip("The first numbered tick (none before it); the next ones every Step")
        self.edit_tick_step.setToolTip("The spacing of the numbered ticks from the first one")
        self.edit_tick_values.setToolTip("The values of the numbered ticks, e.g. -300, -150, 0, 150, 300 (with decimal "
                                         "commas: separated by ;)")
        self.edit_tick_values.setPlaceholderText("e.g. -300, -150, 0, 150, 300")
        self.label_tick_start, self.label_tick_step = QtWidgets.QLabel("First tick"), QtWidgets.QLabel("Step")
        self.label_tick_values = QtWidgets.QLabel("Positions")
        # (two columns: the range on the left, the ticks and the direction on the right)
        separator = QtWidgets.QFrame()
        separator.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        separator.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        scale_grid.addWidget(separator, 0, 2, 7, 1)
        scale_grid.addWidget(QtWidgets.QLabel("Ticks"), 0, 3)
        scale_grid.addWidget(self.combo_ticks, 0, 4)
        for row, (label, edit) in enumerate(((self.label_tick_start, self.edit_tick_start),
                                             (self.label_tick_step, self.edit_tick_step),
                                             (self.label_tick_values, self.edit_tick_values)), start=1):
            scale_grid.addWidget(label, row, 3)
            scale_grid.addWidget(edit, row, 4)
        self.combo_ticks.currentIndexChanged.connect(self._update_scale_enabled)
        self.chk_reverse = QtWidgets.QCheckBox("Reverse (high to low)")
        scale_grid.addWidget(self.chk_reverse, 4, 3, 1, 2)
        scale_grid.setColumnStretch(1, 1)
        scale_grid.setColumnStretch(4, 1)
        scale_grid.setColumnMinimumWidth(2, 12)
        scale_grid.setRowStretch(7, 1)
        for button in self.radio_scale.values():
            button.toggled.connect(self._update_scale_enabled)
        grid.addWidget(scale, 1, 0, 1, 2)  # (under the list of the axes: room for its two columns)

        right = QtWidgets.QGridLayout()
        ticks = QtWidgets.QGroupBox("Ticks placement")
        self.radio_ticks = _radios(ticks, {"in": "In", "out": "Out", "both": "In && out"})
        right.addWidget(ticks, 0, 0)
        notation = QtWidgets.QGroupBox("Notation")
        self.radio_notation = _radios(notation, NOTATIONS)
        self.chk_unsigned = QtWidgets.QCheckBox("Without their sign")
        self.chk_unsigned.setToolTip("The numbers of this axis without their minus sign (e.g. the counts to the left of a "
                                     "population pyramid); the values are not changed")
        notation.layout().addWidget(self.chk_unsigned, len(NOTATIONS), 0)
        right.addWidget(notation, 1, 0)
        right.setRowStretch(2, 1)
        grid.addLayout(right, 1, 2)

        bottom = QtWidgets.QHBoxLayout()
        scale_type = QtWidgets.QGroupBox("Scale type")
        self.radio_type = _radios(scale_type, {"linear": "Linear", "log": "Log10"})
        self.radio_type["log"].setToolTip("Logarithmic scale (values ≤ 0 are not drawn)")
        self.radio_type["log"].toggled.connect(self._update_scale_enabled)
        precision = QtWidgets.QGroupBox("Precision (1 - 5)")
        precision_grid = QtWidgets.QGridLayout(precision)
        self.radio_precision_auto = QtWidgets.QRadioButton("Auto")
        self.radio_precision_user = QtWidgets.QRadioButton("User")
        self.spin_precision = QtWidgets.QSpinBox()
        self.spin_precision.setRange(1, 5)
        precision.setToolTip("Decimals of the numbers (Automatic notation: significant digits)")
        precision_grid.addWidget(self.radio_precision_auto, 0, 0)
        precision_grid.addWidget(self.radio_precision_user, 1, 0)
        precision_grid.addWidget(self.spin_precision, 1, 1)
        self.radio_precision_user.toggled.connect(self.spin_precision.setEnabled)
        orientation = QtWidgets.QGroupBox("Text orientation")
        self.radio_angle = _radios(orientation, {angle: f"{angle}°" for angle in ANGLES}, columns=2)
        for box in (scale_type, precision, orientation):
            bottom.addWidget(box)
        grid.addLayout(bottom, 2, 0, 1, 3)
        return page

    # -- tab: grid, legend, label ---------------------------------------------
    def _grid_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        grid = QtWidgets.QGroupBox("Grid lines (their colour: Grid && ticks)")
        grid_layout = QtWidgets.QGridLayout(grid)
        self.chk_grid_x = QtWidgets.QCheckBox("Vertical (X)")
        self.chk_grid_y = QtWidgets.QCheckBox("Horizontal (Y)")
        self.chk_grid_minor = QtWidgets.QCheckBox("Also at the minor ticks")
        self.combo_grid_style = QtWidgets.QComboBox()
        for key in LINE_STYLES:
            self.combo_grid_style.addItem(key.replace("-", " ").capitalize(), key)
        self.spin_grid_width = _spin(0.25, 10.0, 0.25, 2, " px")
        self.spin_grid_opacity = _int_spin(5, 100, " %")
        grid_layout.addWidget(self.chk_grid_x, 0, 0)
        grid_layout.addWidget(self.chk_grid_y, 0, 1)
        grid_layout.addWidget(self.chk_grid_minor, 0, 2, 1, 2)
        for column, (text, widget) in enumerate((("Style:", self.combo_grid_style), ("Width:", self.spin_grid_width),
                                                 ("Opacity:", self.spin_grid_opacity))):
            grid_layout.addWidget(QtWidgets.QLabel(text), 1, 2 * column)
            grid_layout.addWidget(widget, 1, 2 * column + 1)
        layout.addWidget(grid)

        legend = QtWidgets.QGroupBox("Legend")
        legend_layout = QtWidgets.QGridLayout(legend)
        self.combo_legend = QtWidgets.QComboBox()
        for text, value in (("As the window", None), ("Shown", True), ("Hidden", False)):
            self.combo_legend.addItem(text, value)
        self.combo_legend_position = QtWidgets.QComboBox()
        for position in POSITIONS:
            self.combo_legend_position.addItem(position.capitalize(), position)
        self.spin_legend_size = _int_spin(0, 40, " pt")
        self.spin_legend_size.setSpecialValueText("as the numbers")
        self.spin_legend_columns = _int_spin(1, 6)
        self.chk_legend_frame = QtWidgets.QCheckBox("Frame")
        self.chk_legend_background = QtWidgets.QCheckBox("Background")
        for k, (text, widget) in enumerate((("Show:", self.combo_legend), ("Place:", self.combo_legend_position),
                                            ("Text size:", self.spin_legend_size),
                                            ("Columns:", self.spin_legend_columns))):
            legend_layout.addWidget(QtWidgets.QLabel(text), k // 2, 2 * (k % 2))
            legend_layout.addWidget(widget, k // 2, 2 * (k % 2) + 1)
        legend_layout.addWidget(self.chk_legend_frame, 2, 1)
        legend_layout.addWidget(self.chk_legend_background, 2, 3)
        # The names of the curves in the legend (double-click: edited in place) and their order (from its top; drag
        # one, or the buttons), the order they are drawn in unchanged
        self.list_legend_order = QtWidgets.QListWidget()
        self.list_legend_order.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.list_legend_order.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked
                                               | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed)
        self.list_legend_order.setToolTip("The curves in the legend, from its top.  Double-click a name (or F2) to "
                                          "edit it — B, I, U, X₂, X² and Ω beside it —; drag a curve to its place, or "
                                          "use the buttons (the order the curves are drawn in stays)")
        self.list_legend_order.setMaximumHeight(130)
        self.legend_names = _LegendNameEditor(self, self.list_legend_order)
        self.list_legend_order.setItemDelegate(self.legend_names)
        order_buttons = QtWidgets.QGridLayout()
        order_buttons.setSpacing(3)
        self.btn_legend_order: dict[str, QtWidgets.QPushButton] = {}
        for k, (key, text, tip) in enumerate((
                ("up", "Up", "The curve chosen one place up in the legend"),
                ("down", "Down", "The curve chosen one place down in the legend"),
                ("reverse", "Reverse", "The legend from its bottom to its top"),
                ("sort", "Sort A→Z", "The legend in the alphabetical order of the names"),
                ("drawn", "As drawn", "The legend in the order the curves are drawn in (the window's)"))):
            button = QtWidgets.QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(lambda _checked=False, key=key: self.order_legend(key))
            order_buttons.addWidget(button, k // 2, k % 2)
            self.btn_legend_order[key] = button
        legend_layout.addWidget(QtWidgets.QLabel("Names and order:"), 3, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        legend_layout.addWidget(self.list_legend_order, 3, 1, 1, 2)
        legend_layout.addLayout(order_buttons, 3, 3, QtCore.Qt.AlignmentFlag.AlignTop)
        hint = QtWidgets.QLabel("Double-click a name to edit it; drag a curve to change the order")
        hint.setStyleSheet("color:#666;")
        legend_layout.addWidget(hint, 4, 1, 1, 3)
        self.list_legend_order.setEnabled(bool(self.curves))
        for widget in self.btn_legend_order.values():
            widget.setEnabled(len(self.curves) > 1)
        layout.addWidget(legend)

        label = QtWidgets.QGroupBox("Panel label")
        label_layout = QtWidgets.QGridLayout(label)
        self.edit_label = QtWidgets.QLineEdit()
        self.edit_label.setPlaceholderText("e.g. (a)")
        self.edit_label.setToolTip("A label in a corner of the graph, as the panels of a figure (HTML allowed)")
        self.combo_label_position = QtWidgets.QComboBox()
        for position in LABEL_POSITIONS:
            self.combo_label_position.addItem(position.capitalize(), position)
        self.spin_label_size = _int_spin(5, 60, " pt")
        self.chk_label_bold = QtWidgets.QCheckBox("Bold")
        label_layout.addWidget(QtWidgets.QLabel("Text:"), 0, 0)
        label_layout.addWidget(self.edit_label, 0, 1)
        label_layout.addWidget(QtWidgets.QLabel("Place:"), 0, 2)
        label_layout.addWidget(self.combo_label_position, 0, 3)
        label_layout.addWidget(QtWidgets.QLabel("Size:"), 1, 0)
        label_layout.addWidget(self.spin_label_size, 1, 1)
        label_layout.addWidget(self.chk_label_bold, 1, 3)
        layout.addWidget(label)
        layout.addStretch(1)
        return page

    # -- tab: texts and arrows -------------------------------------------------
    def _annotations_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(page)
        left = QtWidgets.QVBoxLayout()
        self.list_annotations = QtWidgets.QListWidget()
        self.list_annotations.setToolTip("On the graph: drag a text or an arrow (its head, its tail or its line) with "
                                         "the mouse; click one and press Delete to remove it; double-click a text to "
                                         "edit it; right click: remove")
        self.btn_add_text = QtWidgets.QPushButton("Add text")
        self.btn_add_arrow = QtWidgets.QPushButton("Add arrow")
        self.btn_remove_annotation = QtWidgets.QPushButton("Remove")
        left.addWidget(self.list_annotations, 1)
        for button in (self.btn_add_text, self.btn_add_arrow, self.btn_remove_annotation):
            left.addWidget(button)
        layout.addLayout(left, 1)
        box = QtWidgets.QGroupBox("The text or arrow chosen")
        form = QtWidgets.QGridLayout(box)
        self.edit_annotation_text = QtWidgets.QLineEdit()
        self.edit_annotation_text.setToolTip("The buttons below: the letters chosen bold, italic, underlined, lowered "
                                             "or raised, Greek letters and symbols")
        self.annotation_letters, self.btn_annotation_tag = self._letter_buttons(self.edit_annotation_text)
        self.edit_ann_x, self.edit_ann_y, self.edit_ann_x2, self.edit_ann_y2 = (QtWidgets.QLineEdit() for _ in range(4))
        for edit, direction in ((self.edit_ann_x, "x"), (self.edit_ann_y, "y"), (self.edit_ann_x2, "x"),
                                (self.edit_ann_y2, "y")):
            edit.setPlaceholderText("0")
            edit.setToolTip(f"In the unit of the {direction.upper()} axis" +
                            (f" ({self.units[direction]})" if self.units[direction] else ""))
        self.swatch_annotation = _Swatch("Colour of the text or arrow", auto=self.palette.titles)
        self.spin_annotation_size = _spin(1.0, 72.0, 1.0, 1)
        self.spin_annotation_size.setToolTip("A text: its size in points; an arrow: the width of its line in pixels")
        self.spin_annotation_head = _spin(0.0, 60.0, 1.0, 1, " px")
        self.chk_annotation_bold = QtWidgets.QCheckBox("Bold")
        colour_box = QtWidgets.QWidget()  # (the swatch and its Auto: the graph titles' colour)
        colour_row = QtWidgets.QHBoxLayout(colour_box)
        colour_row.setContentsMargins(0, 0, 0, 0)
        colour_row.addWidget(self.swatch_annotation)
        colour_row.addWidget(self.swatch_annotation.auto_button)
        colour_row.addStretch(1)
        rows = (("Text:", self.edit_annotation_text), ("", self.annotation_letters),
                ("X (text: its left; arrow: its tail):", self.edit_ann_x),
                ("Y (text: its top):", self.edit_ann_y), ("Arrow head X:", self.edit_ann_x2),
                ("Arrow head Y:", self.edit_ann_y2), ("Colour:", colour_box),
                ("Size / line width:", self.spin_annotation_size), ("Head length:", self.spin_annotation_head),
                ("", self.chk_annotation_bold))
        for row, (text, widget) in enumerate(rows):
            form.addWidget(QtWidgets.QLabel(text), row, 0)
            form.addWidget(widget, row, 1)
        form.setRowStretch(len(rows), 1)
        layout.addWidget(box, 2)
        self.annotation_widgets = tuple(widget for _text, widget in rows)
        self.list_annotations.currentRowChanged.connect(self._annotation_changed)
        self.btn_add_text.clicked.connect(lambda: self._add_annotation("text"))
        self.btn_add_arrow.clicked.connect(lambda: self._add_annotation("arrow"))
        self.btn_remove_annotation.clicked.connect(self._remove_annotation)
        for edit in (self.edit_annotation_text, self.edit_ann_x, self.edit_ann_y, self.edit_ann_x2, self.edit_ann_y2):
            edit.editingFinished.connect(self._store_annotation)
        self.swatch_annotation.changed.connect(self._store_annotation)
        for spin in (self.spin_annotation_size, self.spin_annotation_head):
            spin.valueChanged.connect(self._store_annotation)
        self.chk_annotation_bold.toggled.connect(self._store_annotation)
        return page

    @staticmethod
    def _annotation_name(spec: Annotation) -> str:
        if spec.kind == "arrow":
            return "Arrow"
        plain = QtGui.QTextDocumentFragment.fromHtml(spec.text).toPlainText() if spec.text else ""
        return f"Text: {plain[:30] or '(empty)'}"

    def _refresh_annotations(self, row: int) -> None:
        self._loading = True
        self.list_annotations.clear()
        for spec in self.style_.annotations:
            self.list_annotations.addItem(self._annotation_name(spec))
        self._loading = False
        self._annotation = -1
        self.list_annotations.setCurrentRow(min(row, len(self.style_.annotations) - 1))
        if self.list_annotations.currentRow() < 0:
            self._load_annotation()

    def _add_annotation(self, kind: str) -> None:
        self._store_annotation()
        (x0, x1), (y0, y1) = self.view_range["x"], self.view_range["y"]
        if kind == "arrow":
            spec = Annotation("arrow", x=x0 + 0.35 * (x1 - x0), y=y0 + 0.35 * (y1 - y0), x2=x0 + 0.6 * (x1 - x0),
                              y2=y0 + 0.6 * (y1 - y0), size=1.5, head=10.0)
        else:
            spec = Annotation("text", text="Text", x=x0 + 0.4 * (x1 - x0), y=y0 + 0.6 * (y1 - y0),
                              size=self.spin_text.value() + 1)
        spec.colour = self.swatches["titles"].colour
        self.style_.annotations.append(spec)
        self._refresh_annotations(len(self.style_.annotations) - 1)

    def _remove_annotation(self) -> None:
        row = self.list_annotations.currentRow()
        if 0 <= row < len(self.style_.annotations):
            del self.style_.annotations[row]
            self._annotation = -1
            self._refresh_annotations(row)

    def _annotation_changed(self, row: int) -> None:
        if self._loading:
            return
        self._store_annotation()
        self._annotation = row
        self._load_annotation()

    def _load_annotation(self) -> None:
        row = self._annotation
        spec = self.style_.annotations[row] if 0 <= row < len(self.style_.annotations) else None
        self._loading = True
        for widget in self.annotation_widgets:
            widget.setEnabled(spec is not None)
        self.btn_remove_annotation.setEnabled(spec is not None)
        spec = spec or Annotation()
        self.edit_annotation_text.setText(spec.text)
        self.edit_ann_x.setText(self._quantity_text(spec.x, "x"))
        self.edit_ann_y.setText(self._quantity_text(spec.y, "y"))
        self.edit_ann_x2.setText(self._quantity_text(spec.x2, "x"))
        self.edit_ann_y2.setText(self._quantity_text(spec.y2, "y"))
        self.swatch_annotation.set_colour(spec.colour)
        self.spin_annotation_size.setValue(spec.size)
        self.spin_annotation_head.setValue(spec.head)
        self.chk_annotation_bold.setChecked(spec.bold)
        arrow = spec.kind == "arrow" and 0 <= row < len(self.style_.annotations)
        for widget in (self.edit_ann_x2, self.edit_ann_y2, self.spin_annotation_head):
            widget.setEnabled(arrow)
        for widget in (self.edit_annotation_text, self.annotation_letters, self.chk_annotation_bold):
            widget.setEnabled(not arrow and 0 <= row < len(self.style_.annotations))
        self._loading = False

    def _store_annotation(self, *_args) -> None:
        row = self._annotation
        if self._loading or not 0 <= row < len(self.style_.annotations):
            return
        spec = self.style_.annotations[row]
        spec.text = self.edit_annotation_text.text()
        spec.x, spec.y = self._quantity(self.edit_ann_x, "x"), self._quantity(self.edit_ann_y, "y")
        spec.x2, spec.y2 = self._quantity(self.edit_ann_x2, "x"), self._quantity(self.edit_ann_y2, "y")
        spec.colour = self.swatch_annotation.colour
        spec.size, spec.head = self.spin_annotation_size.value(), self.spin_annotation_head.value()
        spec.bold = self.chk_annotation_bold.isChecked()
        item = self.list_annotations.item(row)
        if item is not None:
            item.setText(self._annotation_name(spec))

    # -- tab: text, size, saved settings --------------------------------------
    def _text_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        text = QtWidgets.QGroupBox("Text")
        text_layout = QtWidgets.QGridLayout(text)
        self.chk_font = QtWidgets.QCheckBox("Font:")
        self.chk_font.setToolTip("The font of every text of the graph (unticked: the program's)")
        self.combo_font = QtWidgets.QFontComboBox()
        self.chk_font.toggled.connect(self.combo_font.setEnabled)
        self.spin_text = _int_spin(5, 40, " pt")
        self.spin_title_size = _int_spin(5, 48, " pt")
        self.chk_bold_titles = QtWidgets.QCheckBox("Bold axis titles")
        self.spin_margin = _int_spin(0, 200, " px")
        text_layout.addWidget(self.chk_font, 0, 0)
        text_layout.addWidget(self.combo_font, 0, 1, 1, 3)
        text_layout.addWidget(QtWidgets.QLabel("Numbers:"), 1, 0)
        text_layout.addWidget(self.spin_text, 1, 1)
        text_layout.addWidget(QtWidgets.QLabel("Axis titles:"), 1, 2)
        text_layout.addWidget(self.spin_title_size, 1, 3)
        text_layout.addWidget(self.chk_bold_titles, 2, 3)
        text_layout.addWidget(QtWidgets.QLabel("Margin size:"), 3, 0)
        text_layout.addWidget(self.spin_margin, 3, 1)
        # A font not on this computer (a look made elsewhere; the journal style's Arial on Linux): what is drawn
        self.label_font_note = QtWidgets.QLabel()
        self.label_font_note.setWordWrap(True)
        self.label_font_note.setStyleSheet("color:#a05a00;")
        self.label_font_note.hide()
        text_layout.addWidget(self.label_font_note, 4, 0, 1, 4)
        self.combo_font.currentFontChanged.connect(lambda _font: self._show_font_note(""))  # (one of this computer)
        layout.addWidget(text)

        size = QtWidgets.QGroupBox("Size of the graph (as copied and saved)")
        size_layout = QtWidgets.QGridLayout(size)
        self.chk_size = QtWidgets.QCheckBox("Set to:")
        self.chk_size.setToolTip("The window is resized so that the graph (or its plot box) has this size; Edit ▸ "
                                 "Copy and File ▸ Save As keep it (e.g. 8.5 cm: one column of most journals)")
        self.spin_width_cm = _spin(1.0, 60.0, 0.5, 2, " cm")
        self.spin_height_cm = _spin(1.0, 60.0, 0.5, 2, " cm")
        for spin in (self.spin_width_cm, self.spin_height_cm):
            self.chk_size.toggled.connect(spin.setEnabled)
        self.label_size_now = QtWidgets.QLabel()
        size_layout.addWidget(self.chk_size, 0, 0)
        size_layout.addWidget(self.spin_width_cm, 0, 1)
        size_layout.addWidget(QtWidgets.QLabel("×"), 0, 2)
        size_layout.addWidget(self.spin_height_cm, 0, 3)
        size_layout.addWidget(self.label_size_now, 0, 4)
        size_layout.setColumnStretch(5, 1)
        # of what: the whole graph (with its axes, numbers and titles) or the plot box inside the axes
        parts = QtWidgets.QHBoxLayout()
        self.size_part_group = QtWidgets.QButtonGroup(size)
        self.radio_size_part: dict[str, QtWidgets.QRadioButton] = {}
        for part, (text, tip) in SIZE_PARTS.items():
            radio = QtWidgets.QRadioButton(text)
            radio.setToolTip(tip)
            self.size_part_group.addButton(radio)
            parts.addWidget(radio)
            self.radio_size_part[part] = radio
        parts.addStretch(1)
        self.radio_size_part["graph"].setChecked(True)
        self.radio_size_part["box"].toggled.connect(self._size_part_changed)
        size_layout.addWidget(QtWidgets.QLabel("Size of:"), 1, 0)
        size_layout.addLayout(parts, 1, 1, 1, 5)
        layout.addWidget(size)
        self._size_part_changed()

        saved = QtWidgets.QGroupBox("Saved settings")
        saved_layout = QtWidgets.QGridLayout(saved)
        self.btn_journal = QtWidgets.QPushButton("Journal style")
        self.btn_journal.setToolTip("The usual look of published figures: black on white, Arial 9 pt, a frame of four "
                                    "axes with the ticks inside, a minor tick between numbered ones, no grid")
        self.btn_save_style = QtWidgets.QPushButton("Save…")
        self.btn_save_style.setToolTip("Save these settings in a file, to give them to other graphs (Load…)")
        self.btn_load_style = QtWidgets.QPushButton("Load…")
        self.btn_set_default = QtWidgets.QPushButton("Set as default for new graphs")
        self.btn_set_default.setToolTip("New windows of curves get these settings (without the graph size)")
        self.btn_clear_default = QtWidgets.QPushButton("Program's look for new graphs")
        self.btn_clear_default.setEnabled(saved_default() is not None)
        for k, button in enumerate((self.btn_journal, self.btn_save_style, self.btn_load_style,
                                    self.btn_set_default, self.btn_clear_default)):
            saved_layout.addWidget(button, k // 3, k % 3)
        self.btn_journal.clicked.connect(self._journal)
        self.btn_save_style.clicked.connect(self._save_style)
        self.btn_load_style.clicked.connect(self._load_style)
        self.btn_set_default.clicked.connect(self._set_default)
        self.btn_clear_default.clicked.connect(self._clear_default)
        layout.addWidget(saved)
        layout.addStretch(1)
        return page

    def _size_part(self) -> str:
        """What the size is of: "graph" (the whole graph) or "box" (its plot box)."""
        return "box" if self.radio_size_part["box"].isChecked() else "graph"

    def _size_part_changed(self, *_args) -> None:
        """The size now of the part chosen beside the size; not set: the size boxes show it."""
        now = self.box_size if self._size_part() == "box" else self.graph_size
        self.label_size_now.setText(f"now {now[0]:.1f} × {now[1]:.1f} cm" if now else "")
        if now and not self.chk_size.isChecked():
            self.spin_width_cm.setValue(now[0])
            self.spin_height_cm.setValue(now[1])

    # -- helpers ---------------------------------------------------------------
    @staticmethod
    def _letter_buttons(edit: QtWidgets.QLineEdit, hint: bool = True,
                        parent: QtWidgets.QWidget | None = None) -> tuple[QtWidgets.QWidget,
                                                                          dict[str, QtWidgets.QToolButton]]:
        """The row under a text field (a title, a text) or beside it (a legend name edited in place): B, I, U, X₂, X²
        and Ω (:func:`.text_format.letter_buttons`)."""
        return letter_buttons(edit, hint, parent)

    def title_tag(self, tag: str) -> None:
        """B / I / U / X₂ / X² under the axis's title (:func:`.text_format.text_tag`)."""
        text_tag(self.edit_title, tag)

    def _shown_unit(self, direction: str, unit: str | None = None) -> str | None:
        """The unit the graph writes the numbers of ``direction`` ("x", "y", "y2") in now (e.g. "nS") when it is a form
        of ``unit`` (default: the axis's); None when not known."""
        unit = self.units.get(direction, "") if unit is None else unit
        shown = self.shown_units.get(direction)
        if not shown:
            return None
        return shown if not unit or shown == unit or parse_unit(shown)[1] == unit else None

    def _quantity_text(self, value: float, direction: str, unit: str | None = None) -> str:
        """A value (SI) as the graph writes it: in its axis's unit shown, e.g. "0.5 nS"."""
        if value == 0:
            return ""
        shown = self._shown_unit(direction, unit)
        if shown is None:  # (the graph's unit not known: a prefix that suits the value)
            return format_quantity(value, self.units.get(direction, "") if unit is None else unit, 6)
        return f"{value / parse_unit(shown)[0]:.6g} {shown}".strip()

    def _quantity(self, edit: QtWidgets.QLineEdit, direction: str, unit: str | None = None) -> float:
        """A value typed (SI): a number alone in the axis's unit shown on the graph (e.g. 2 → 2 nS), else in its own
        ("500 pS")."""
        text = edit.text().strip().replace(",", ".")
        if not text:
            return 0.0
        default = self._shown_unit(direction, unit) or (self.units.get(direction, "") if unit is None else unit)
        value, _unit = parse_quantity(text, default)
        return float(value) if math.isfinite(value) else 0.0

    def _unit_hint(self, edit: QtWidgets.QLineEdit, direction: str) -> None:
        """An empty field shows the unit its numbers are in: "0 nS"."""
        shown = self._shown_unit(direction)
        edit.setPlaceholderText(f"0 {shown}" if shown else "0")

    def _colour_preset(self, which: str) -> None:
        self._read_widgets()
        if which == "print":
            self.style_.print_colours()
        else:
            self.style_.default_colours()
        self.set_style(self.style_)

    def _show_font_note(self, family: str) -> None:
        """The font ``family`` is not on this computer: which one is drawn in its place (:func:`.portable.font_note`);
        "" or a font of this computer: no note."""
        note = portable.font_note(family or "")
        self.label_font_note.setText(note)
        self.label_font_note.setVisible(bool(note))

    def _journal(self) -> None:
        self._read_widgets()
        self.style_.journal()
        self.set_style(self.style_)

    def _set_look(self, style: CurveStyle) -> None:
        """Show the look ``style`` (the texts and arrows of this graph kept)."""
        self._store_annotation()
        self.set_style(dataclasses.replace(style.copy(), annotations=self.style_.annotations))

    def _save_style(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save curve drawn settings", "", STYLE_FILTER)
        if path:
            path = path if path.lower().endswith(".yistyle") else path + ".yistyle"
            write_style(path, dataclasses.replace(self.settings(), annotations=[]))  # (the look, for any graph)

    def _load_style(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Load curve drawn settings", "", STYLE_FILTER)
        if not path:
            return
        try:
            loaded = read_style(path)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, "Load curve drawn settings", str(exc))
            return
        self._set_look(loaded)

    def _set_default(self) -> None:
        style = self.settings()
        style.size_cm = None
        style.annotations = []  # (texts and arrows: this graph's)
        style.legend = dataclasses.replace(style.legend, order=None)  # (the order of this graph's curves)
        for side, axis in style.axes.items():  # (the prefix of the numbers: each new graph its own, as it opens)
            style.axes[side] = dataclasses.replace(axis, unit="")
        save_default(style)
        self.btn_clear_default.setEnabled(True)

    def _clear_default(self) -> None:
        save_default(None)
        self.btn_clear_default.setEnabled(False)

    def _line_changed(self, index: int) -> None:
        if self._loading or index < 0:
            return
        self._line = index
        self._load_line()

    def _load_line(self) -> None:
        if not self.curves:
            return
        _name, colour, width = self.curves[self._line]
        line = self.style_.lines.get(self._line, LineStyle())
        self._loading = True
        self.swatch_line.set_colour(line.colour or (colour.red(), colour.green(), colour.blue()))
        self.combo_style.setCurrentIndex(max(self.combo_style.findData(line.style), 0))
        self.spin_width.setValue(line.width if line.width is not None else max(width, 0.5))
        self.chk_show_line.setChecked(line.show)
        self.spin_opacity.setValue(round(line.opacity * 100))
        self.combo_symbol.setCurrentIndex(max(self.combo_symbol.findData(line.symbol), 0))
        self.spin_symbol_size.setValue(line.symbol_size or SYMBOL_SIZE)
        self.chk_hollow.setChecked(line.hollow)
        self.chk_fill.setChecked(line.fill)
        self.spin_fill_opacity.setValue(round(line.fill_opacity * 100))
        y_direction = "y2" if line.axis == "right" and self.shown_units.get("y2") else "y"  # (the curve's Y axis)
        self.edit_x_offset.setText(self._quantity_text(line.x_offset, "x"))
        self.edit_y_offset.setText(self._quantity_text(line.y_offset, y_direction))
        self._unit_hint(self.edit_x_offset, "x")
        self._unit_hint(self.edit_y_offset, y_direction)
        self.combo_connect.setCurrentIndex(max(self.combo_connect.findData(line.connect), 0))
        self.combo_axis.setCurrentIndex(max(self.combo_axis.findData(line.axis), 0))
        self.combo_curve_mode.setCurrentIndex(max(self.combo_curve_mode.findData(line.mode), 0))
        self.chk_labels.setChecked(line.labels)
        self.spin_every.setValue(max(1, line.symbol_every))
        self.combo_errors.setCurrentIndex(max(self.combo_errors.findData(line.errors), 0))
        self.edit_error_value.setText(self._error_text(line.error_value, line.errors, line.axis))
        self.combo_error_curve.setCurrentIndex(max(self.combo_error_curve.findData(line.error_curve), 0))
        self.spin_error_cap.setValue(round(line.error_cap * 100))
        self._loading = False
        self._update_error_enabled()

    def _y_unit(self, axis: str) -> str:
        """The unit of the values of the curve shown (that of its Y axis if the window did not say)."""
        own = self.curve_units[self._line] if self._line < len(self.curve_units) else None
        if own is not None:
            return own
        return self.units.get("y2", "") if axis == "right" else self.units["y"]

    def _error_text(self, value: float, kind: str, axis: str) -> str:
        if value == 0 or kind not in ("constant", "percent"):
            return ""
        if kind == "percent":
            return f"{value:.6g} %"
        return self._quantity_text(value, "y2" if axis == "right" else "y", self._y_unit(axis))

    def _error_value(self, kind: str, axis: str) -> float:
        """The ± value typed (data units, or a percentage)."""
        text = self.edit_error_value.text().strip().replace(",", ".")
        if not text or kind not in ("constant", "percent"):
            return 0.0
        if kind == "percent":
            text = text.rstrip("%").strip()
            try:
                value = float(text)
            except ValueError:
                value = math.nan
        else:
            unit = self._y_unit(axis)
            value, _unit = parse_quantity(text, self._shown_unit("y2" if axis == "right" else "y", unit) or unit)
        return abs(float(value)) if math.isfinite(value) else 0.0

    def _line_from_widgets(self, index: int) -> LineStyle:
        _name, colour, width = self.curves[index]
        window_colour = (colour.red(), colour.green(), colour.blue())
        symbol_size = self.spin_symbol_size.value()
        errors, axis = self.combo_errors.currentData(), self.combo_axis.currentData()
        return LineStyle(
            colour=self.swatch_line.colour if self.swatch_line.colour != window_colour else None,
            style=self.combo_style.currentData(),
            width=self.spin_width.value() if abs(self.spin_width.value() - max(width, 0.5)) > 1e-9 else None,
            show=self.chk_show_line.isChecked(), opacity=self.spin_opacity.value() / 100,
            symbol=self.combo_symbol.currentData(),
            symbol_size=symbol_size if abs(symbol_size - SYMBOL_SIZE) > 1e-9 else None,
            hollow=self.chk_hollow.isChecked(), fill=self.chk_fill.isChecked(),
            fill_opacity=self.spin_fill_opacity.value() / 100,
            x_offset=self._quantity(self.edit_x_offset, "x"),
            y_offset=self._quantity(self.edit_y_offset, "y2" if axis == "right" and self.shown_units.get("y2") else "y"),
            name=self.style_.lines.get(index, LineStyle()).name,  # (the legend's names: Grid, legend & label)
            connect=self.combo_connect.currentData(), axis=axis,
            symbol_every=self.spin_every.value(), errors=errors, error_value=self._error_value(errors, axis),
            error_curve=self.combo_error_curve.currentData() if errors == "curve" else -1,
            error_cap=self.spin_error_cap.value() / 100, mode=self.combo_curve_mode.currentData() or "",
            labels=self.chk_labels.isChecked())

    def _store_line(self, *_args) -> None:
        if self._loading or not self.curves:
            return
        line = self._line_from_widgets(self._line)
        targets = range(len(self.curves)) if self.chk_all_lines.isChecked() else [self._line]
        for k in targets:
            own = self.style_.lines.get(k, LineStyle())
            stored = line if k == self._line else dataclasses.replace(line, colour=own.colour, name=own.name)
            if stored == LineStyle():
                self.style_.lines.pop(k, None)  # as the window draws it
            else:
                self.style_.lines[k] = stored

    def _tab_changed(self, _index: int) -> None:
        if self._tabs.currentWidget() is self._axis_page:  # (curves may have moved to the second axis meanwhile)
            self._store_side()
            self._load_side()
        elif self._tabs.currentWidget() is self._grid_page:  # (the legend's names may have changed meanwhile)
            self._store_line()
            self._show_legend_order(self.legend_order())

    # -- the legend's names and order ----------------------------------------------
    def curve_name(self, k: int) -> str:
        """The name of curve ``k`` in the legend as written (HTML): its own, else the window's."""
        return self.style_.lines.get(k, LineStyle()).name or self.curves[k][0]

    def _legend_name(self, k: int) -> str:
        """The name of curve ``k`` in the legend (as plain text): its own, else the window's."""
        name = self.curve_name(k) or f"curve {k}"
        return html.unescape(re.sub(r"<[^>]+>", "", name))

    def legend_entry_text(self, k: int) -> str:
        """Curve ``k`` in the legend's list: its name (plain text) and its line."""
        return f"{self._legend_name(k)}  (Line {k})"

    def set_curve_name(self, k: int, name: str) -> None:
        """The name of curve ``k`` in the legend (HTML allowed; "" or the window's own: the window's)."""
        if not 0 <= k < len(self.curves):
            return
        name = name.strip()
        if name == self.curves[k][0]:
            name = ""
        line = dataclasses.replace(self.style_.lines.get(k, LineStyle()), name=name)
        if line == LineStyle():
            self.style_.lines.pop(k, None)
        else:
            self.style_.lines[k] = line
        self._changed()

    def show_curve(self, curve: int) -> None:
        """The Curves tab at ``curve`` (its number in drawing order: Line <curve>), e.g. for a double click on that
        curve of the graph."""
        self._tabs.setCurrentWidget(self._curves_page)
        if 0 <= curve < self.combo_line.count():
            self.combo_line.setCurrentIndex(curve)
        self.combo_line.setFocus()

    def show_legend(self, curve: int = -1) -> None:
        """The Grid, legend & label tab at the legend (a double click on the legend of the graph); ``curve`` (≥ 0):
        its name chosen and edited in place."""
        self._tabs.setCurrentWidget(self._grid_page)
        self.list_legend_order.setFocus()
        if curve >= 0:
            QtCore.QTimer.singleShot(0, self, lambda: self.edit_curve_name(curve))

    def edit_curve_name(self, curve: int) -> bool:
        """The name of ``curve`` chosen in the legend's list and edited in place (False: not in the list)."""
        listing = self.list_legend_order
        for row in range(listing.count()):
            item = listing.item(row)
            if item.data(QtCore.Qt.ItemDataRole.UserRole) == curve:
                listing.setCurrentItem(item)
                listing.scrollToItem(item)
                listing.editItem(item)
                return True
        return False

    def _show_legend_order(self, order: list[int] | None) -> None:
        """The curves in the legend's ``order`` (None: as drawn; those not listed: after, as drawn), each with its
        colour."""
        n = len(self.curves)
        listed = list(dict.fromkeys(k for k in (order or []) if isinstance(k, int) and 0 <= k < n))
        listed += [k for k in range(n) if k not in listed]
        self.list_legend_order.clear()
        colours = self._drawn_colours()
        for k in listed:
            item = QtWidgets.QListWidgetItem(_colour_square(colours[k]), self.legend_entry_text(k))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, k)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsEditable)
            self.list_legend_order.addItem(item)

    def _drawn_colours(self) -> list[QtGui.QColor]:
        """The colour each curve is drawn in with the settings shown: the palette's (Curves coloured by a palette),
        else its own (Curves tab), else the window's."""
        style = self.style_
        if hasattr(self, "combo_colour_by"):  # (the palette as chosen now, before it is read)
            low, high = self.palette_part()
            style = dataclasses.replace(style, colour_by=self.combo_colour_by.currentData() or "",
                                        colour_map=self.combo_curve_palette.currentData() or "",
                                        colour_reverse=self.chk_palette_reverse.isChecked(), colour_low=low,
                                        colour_high=high)
        given = palette_colours(style, [style.lines.get(k, LineStyle()).show for k in range(len(self.curves))])
        colours = []
        for k, (_name, colour, _width) in enumerate(self.curves):
            own = style.lines.get(k, LineStyle()).colour
            colours.append(given.get(k) or (QtGui.QColor(*own) if own is not None else QtGui.QColor(colour)))
        return colours

    def _show_legend_colours(self, *_args) -> None:
        """The squares of the legend's list in the colours the curves are drawn in (after a change of palette…)."""
        if not hasattr(self, "list_legend_order"):
            return
        colours = self._drawn_colours()
        for row in range(self.list_legend_order.count()):
            item = self.list_legend_order.item(row)
            k = item.data(QtCore.Qt.ItemDataRole.UserRole)
            if isinstance(k, int) and 0 <= k < len(colours):
                item.setIcon(_colour_square(colours[k]))

    def legend_order(self) -> list[int] | None:
        """The curves' numbers (drawing order) in the legend's order from its top; None: as drawn."""
        order = [self.list_legend_order.item(row).data(QtCore.Qt.ItemDataRole.UserRole)
                 for row in range(self.list_legend_order.count())]
        return None if order == list(range(len(self.curves))) else order

    def order_legend(self, key: str) -> None:
        """Up / Down: the curve chosen one place up or down in the legend; Reverse: the legend upside down; Sort A→Z:
        alphabetical; As drawn: the order the curves are drawn in."""
        listing = self.list_legend_order
        order = self.legend_order() or list(range(len(self.curves)))
        if key in ("up", "down"):
            row = listing.currentRow()
            target = row - 1 if key == "up" else row + 1
            if row < 0 or not 0 <= target < listing.count():
                return
            listing.insertItem(target, listing.takeItem(row))
            listing.setCurrentRow(target)
            return
        if key == "reverse":
            order = order[::-1]
        elif key == "sort":
            order = sorted(order, key=lambda k: self._legend_name(k).lower())
        else:
            order = list(range(len(self.curves)))
        self._show_legend_order(order)

    def _side_changed(self, row: int) -> None:
        if self._loading or row < 0:
            return
        self._store_side()
        self._side = SIDES[row]
        self._load_side()

    def _direction(self, side: str) -> str:
        """The scale an axis shows: x, y, or y2 (the right axis, when curves are drawn against it)."""
        if side == "right" and self.style_.second_axis() and not self.style_.scale["y"].log:
            return "y2"
        return DIRECTION[side]

    def _load_side(self) -> None:
        self._loading = True
        axis = self.style_.axes[self._side]
        self._side_direction = direction = self._direction(self._side)
        scale = self.style_.scale[direction]
        self.chk_axis.setChecked(axis.show_axis)
        self.chk_values.setChecked(axis.show_values)
        self.chk_ticks.setChecked(axis.show_ticks)
        self.chk_zero.setChecked(self.style_.zero_markers[DIRECTION[self._side]])
        self.radio_ticks["both" if axis.ticks_both else "in" if axis.ticks_in else "out"].setChecked(True)
        self.radio_notation[axis.notation].setChecked(True)
        self.chk_unsigned.setChecked(axis.unsigned)
        (self.radio_precision_user if axis.precision is not None else self.radio_precision_auto).setChecked(True)
        self.spin_precision.setValue(axis.precision or 3)
        self.spin_precision.setEnabled(axis.precision is not None)
        self.radio_angle[axis.angle if axis.angle in ANGLES else 0].setChecked(True)
        original = self.titles.get(self._side, "")
        self.edit_title.setText(axis.title or original)
        self.edit_title.setPlaceholderText(original or "no title")
        self.btn_restore_title.setEnabled(bool(original))
        self.spin_line_width.setValue(axis.line_width)
        self.spin_tick_width.setValue(axis.tick_width)
        self.spin_tick_length.setValue(axis.tick_length)
        self.spin_minor.setValue(axis.minor_ticks)
        self.combo_axis_unit.clear()
        choices = prefixed_units(self.units.get(direction, ""))
        self._unit_written = not choices
        self.combo_axis_unit.setEditable(self._unit_written)
        if choices:  # a prefixed form of the axis's unit (an SI one): the one chosen, else the one shown now (user's
            # wish: no automatic prefix here — a range chosen below never turns mV into µV)
            for choice in choices:
                self.combo_axis_unit.addItem(choice, choice)
            self.combo_axis_unit.setCurrentIndex(self._unit_index(axis.unit or self._shown_unit(direction) or "",
                                                                  choices))
            if not axis.unit:
                self._unit_as_shown.setdefault(self._side, self.combo_axis_unit.currentData())
        else:  # a unit that is not SI (a.u.) or none: the window's, none, or another typed
            own = self.shown_units.get(direction) or ""
            self.combo_axis_unit.addItem(f"Automatic ({written_unit(own)})" if own else "Automatic (no unit)", None)
            if own:
                self.combo_axis_unit.addItem("No unit", "")
            if axis.unit_text is None or axis.unit_text == own:
                self.combo_axis_unit.setCurrentIndex(0)
            elif not axis.unit_text:
                self.combo_axis_unit.setCurrentIndex(self.combo_axis_unit.count() - 1)
            else:
                self.combo_axis_unit.setEditText(axis.unit_text)
            self.combo_axis_unit.lineEdit().setCursorPosition(0)  # (its start in sight, not its end)
        self.combo_axis_unit.setEnabled(True)
        self.radio_scale[scale.mode].setChecked(True)
        self.radio_type["log" if scale.log else "linear"].setChecked(True)
        self.chk_reverse.setChecked(scale.reverse)
        for widget in (self.chk_reverse, self.radio_type["log"]):  # (the second axis follows the left one)
            widget.setEnabled(direction != "y2")
        low, high = self.view_range.get(direction, self.view_range["y"])
        self._show_scale_numbers(scale.minimum if scale.minimum is not None else low,
                                 scale.maximum if scale.maximum is not None else high, scale.increment)
        self.edit_log_step.setText(f"{scale.log_step:.6g}")
        self.combo_ticks.setCurrentIndex(max(self.combo_ticks.findData(scale.ticks), 0))
        self._show_tick_numbers(scale.tick_start, scale.tick_step, scale.tick_values)
        self._loading = False
        self._update_scale_enabled()

    def _show_tick_numbers(self, start: float | None, step: float | None, values: list[float]) -> None:
        """Ticks: the first tick, the step and the positions (SI) in the unit of the axis's numbers (as the range:
        :meth:`_show_scale_numbers` first)."""
        unit = self._scale_unit()[1]
        suffix = f" ({written_unit(unit)})" if unit else ""
        self.label_tick_start.setText("First tick" + suffix)
        self.label_tick_step.setText("Step" + suffix)
        self.label_tick_values.setText("Positions" + suffix)
        shown = lambda value: "" if value is None else f"{value / self._scale_factor:.6g}"  # noqa: E731
        self.edit_tick_start.setText(shown(start))
        self.edit_tick_step.setText(shown(step))
        self.edit_tick_values.setText(", ".join(shown(value) for value in values))

    def _tick_numbers(self) -> tuple[float | None, float | None, list[float]]:
        """Ticks: the first tick, the step and the positions typed, in SI (positions: the numbers among them)."""
        text = self.edit_tick_values.text()
        parts = text.split(";") if ";" in text else re.split(r"[,\s]+", text)  # (decimal commas: separated by ;)
        values = [value for value in (self._si(part) for part in parts) if value is not None]
        return self._si(self.edit_tick_start.text()), self._si(self.edit_tick_step.text()), values

    def _si(self, text: str) -> float | None:
        """A number typed in the unit of the axis's numbers, in SI (None: not a number)."""
        inverse = 1.0 / self._scale_factor  # (÷ 1e9 rather than × 1e-9: 6 nS is 6e-9, not 6.000000000000001e-09)
        exact = inverse > 1 and abs(inverse - round(inverse)) < 1e-6 * inverse
        try:
            value = float(text.strip().replace(",", "."))
        except ValueError:
            return None
        if not math.isfinite(value):
            return None
        return value / round(inverse) if exact else value * self._scale_factor

    def _scale_unit(self) -> tuple[float, str]:
        """(factor, unit) of the scale's numbers as typed: in the unit chosen for the axis's numbers (Unit), else in
        the one the graph writes them in now (e.g. nS); (1, "") when not known: SI values.  A unit that is not SI:
        the one written (the numbers as they are)."""
        if self._unit_written:
            written = self._written_unit()
            return 1.0, (self.shown_units.get(self._side_direction) or "") if written is None else written
        chosen = self.combo_axis_unit.currentData() or ""
        if chosen:
            return parse_unit(chosen)[0], chosen
        shown = self._shown_unit(self._side_direction)
        return (parse_unit(shown)[0], shown) if shown else (1.0, "")

    def _show_scale_numbers(self, low: float, high: float, increment: float | None) -> None:
        """The scale's ends and tick spacing (SI) in the unit of its numbers, the unit beside their names."""
        self._scale_factor, unit = self._scale_unit()
        vertical = DIRECTION[self._side] == "y"
        suffix = f" ({written_unit(unit)})" if unit else ""
        self.label_min.setText(("Bottom" if vertical else "Left") + suffix)
        self.label_max.setText(("Top" if vertical else "Right") + suffix)
        self.label_increment.setText("Increment" + suffix)
        self.edit_min.setText(f"{low / self._scale_factor:.6g}")
        self.edit_max.setText(f"{high / self._scale_factor:.6g}")
        self.edit_increment.setText("" if increment is None else f"{increment / self._scale_factor:.6g}")

    def _scale_numbers(self) -> tuple[float | None, float | None, float | None]:
        """The scale's ends and tick spacing typed, in SI (None: not a number)."""
        return self._si(self.edit_min.text()), self._si(self.edit_max.text()), self._si(self.edit_increment.text())

    def _written_unit(self) -> str | None:
        """The Unit box of an axis whose unit is not SI (or none): None (Automatic: the window's), "" (No unit) or the
        unit typed."""
        text = self.combo_axis_unit.currentText().strip()
        for index in range(self.combo_axis_unit.count()):
            if text == self.combo_axis_unit.itemText(index):
                return self.combo_axis_unit.itemData(index)
        return None if text == (self.shown_units.get(self._side_direction) or "") else text

    def _unit_index(self, unit: str, choices: list[str]) -> int:
        """The entry of ``choices`` (prefixed forms of one unit) that is ``unit`` (µ or u, the same factor); the unit
        without a prefix when none is."""
        if unit in choices:
            return choices.index(unit)
        factor = parse_unit(unit)[0] if unit else 1.0
        for index, choice in enumerate(choices):
            if math.isclose(parse_unit(choice)[0], factor, rel_tol=1e-9):
                return index
        return next((k for k, choice in enumerate(choices) if parse_unit(choice)[0] == 1.0), 0)

    def _axis_unit_changed(self, *_args) -> None:
        """Another unit for the axis's numbers: the scale's numbers written in it (the same values)."""
        if self._loading:
            return
        low, high, increment = self._scale_numbers()
        ticks = self._tick_numbers()  # (read in the unit before)
        self._loading = True
        self._show_scale_numbers(low if low is not None else math.nan, high if high is not None else math.nan,
                                 increment)
        self._show_tick_numbers(*ticks)
        for edit, value in ((self.edit_min, low), (self.edit_max, high)):
            if value is None:
                edit.clear()
        self._loading = False

    def _store_side(self) -> None:
        def number(edit: QtWidgets.QLineEdit) -> float | None:
            try:
                return float(edit.text().replace(",", "."))
            except ValueError:
                return None

        title = self.edit_title.text().strip()
        if title == self.titles.get(self._side, ""):
            title = ""  # (the window's own: follows the data shown)
        before = self.style_.axes[self._side]
        if self._unit_written:  # (a unit that is not SI: the one written; an SI one: the prefix of its numbers)
            unit, unit_text = before.unit, self._written_unit()
        else:
            unit, unit_text = self.combo_axis_unit.currentData() or "", before.unit_text
            if not before.unit and unit == self._unit_as_shown.get(self._side):
                unit = ""  # (left as the axis shows it: kept as it is — the prefix the graph chose, see CurveAxis)
        self.style_.axes[self._side] = AxisStyle(
            show_axis=self.chk_axis.isChecked(), show_values=self.chk_values.isChecked(),
            show_ticks=self.chk_ticks.isChecked(), ticks_in=self.radio_ticks["in"].isChecked(),
            notation=_checked(self.radio_notation, "auto"),
            precision=self.spin_precision.value() if self.radio_precision_user.isChecked() else None,
            angle=_checked(self.radio_angle, 0), title=title,
            line_width=self.spin_line_width.value(), tick_width=self.spin_tick_width.value(),
            tick_length=self.spin_tick_length.value(), ticks_both=self.radio_ticks["both"].isChecked(),
            minor_ticks=self.spin_minor.value(), unit=unit, unit_text=unit_text, unsigned=self.chk_unsigned.isChecked())
        self.style_.zero_markers[DIRECTION[self._side]] = self.chk_zero.isChecked()
        mode = _checked(self.radio_scale, "auto")
        low, high, increment = self._scale_numbers()  # (typed in the unit of the axis's numbers: in SI)
        tick_start, tick_step, tick_values = self._tick_numbers()
        self.style_.scale[self._side_direction] = ScaleStyle(
            mode=mode, minimum=low if mode == "user" else None, maximum=high if mode == "user" else None,
            increment=increment, ticks=self.combo_ticks.currentData() or "auto", tick_start=tick_start,
            tick_step=abs(tick_step) if tick_step else None, tick_values=tick_values,
            log=self.radio_type["log"].isChecked(), log_step=number(self.edit_log_step) or 1.0,
            reverse=self.chk_reverse.isChecked())

    def _update_scale_enabled(self, *_args) -> None:
        user = self.radio_scale["user"].isChecked()
        log = self.radio_type["log"].isChecked()
        for edit in (self.edit_min, self.edit_max):
            edit.setEnabled(user)
        ticks = self.combo_ticks.currentData() if not log else "auto"
        self.edit_increment.setEnabled(user and not log and ticks == "auto")
        self.edit_log_step.setEnabled(user and log)
        self.combo_ticks.setEnabled(not log)  # (a log10 scale: its decades)
        for widget in (self.label_tick_start, self.edit_tick_start, self.label_tick_step, self.edit_tick_step):
            widget.setEnabled(ticks == "start")
        for widget in (self.label_tick_values, self.edit_tick_values):
            widget.setEnabled(ticks == "list")

    def _read_widgets(self) -> None:
        """Copy what the widgets show into the settings."""
        style = self.style_
        for key, swatch in self.swatches.items():
            setattr(style, key, swatch.colour)
        self._store_line()
        self._store_side()
        self._store_annotation()
        style.mode = _checked(self.radio_mode, "lines")
        style.bar_width = self.spin_bar_width.value() / 100
        style.colour_by = self.combo_colour_by.currentData() or ""
        palette = self.combo_curve_palette.currentData() or ""
        style.colour_map = "" if palette == colormaps.DEFAULT_COLORMAP else palette  # ("": the default one)
        style.colour_reverse = self.chk_palette_reverse.isChecked()
        style.colour_low, style.colour_high = self.palette_part()
        style.colour_range = self.combo_colour_range.currentData() or "all"
        style.stack_x, style.stack_y = self._quantity(self.edit_stack_x, "x"), self._quantity(self.edit_stack_y, "y")
        style.margin = self.spin_margin.value()
        style.text_size = self.spin_text.value()
        style.title_size = None if self.spin_title_size.value() == style.text_size + 1 else self.spin_title_size.value()
        style.bold_titles = self.chk_bold_titles.isChecked()
        style.font = self.combo_font.currentFont().family() if self.chk_font.isChecked() else ""
        style.grid_lines = GridStyle(x=self.chk_grid_x.isChecked(), y=self.chk_grid_y.isChecked(),
                                     minor=self.chk_grid_minor.isChecked(), style=self.combo_grid_style.currentData(),
                                     width=self.spin_grid_width.value(), opacity=self.spin_grid_opacity.value() / 100)
        style.legend = LegendStyle(show=self.combo_legend.currentData(),
                                   position=self.combo_legend_position.currentData(),
                                   size=self.spin_legend_size.value() or None, frame=self.chk_legend_frame.isChecked(),
                                   background=self.chk_legend_background.isChecked(),
                                   columns=self.spin_legend_columns.value(), order=self.legend_order())
        style.label = PanelLabel(text=self.edit_label.text().strip(), position=self.combo_label_position.currentData(),
                                 size=self.spin_label_size.value(), bold=self.chk_label_bold.isChecked())
        style.size_cm = (self.spin_width_cm.value(), self.spin_height_cm.value()) if self.chk_size.isChecked() else None
        style.size_part = self._size_part()

    # -- values ----------------------------------------------------------------
    def set_style(self, style: CurveStyle) -> None:
        self.style_ = style = style.copy()
        for key, swatch in self.swatches.items():
            swatch.set_colour(getattr(style, key))
        self.radio_mode[style.mode if style.mode in MODES else "lines"].setChecked(True)
        self.spin_bar_width.setValue(round(style.bar_width * 100))
        self.combo_colour_by.setCurrentIndex(max(0, self.combo_colour_by.findData(style.colour_by)))
        palette = style.colour_map or colormaps.DEFAULT_COLORMAP
        if self.combo_curve_palette.findData(palette) < 0:
            self.combo_curve_palette.addItem(_palette_icon(palette), palette, palette)
        self.combo_curve_palette.setCurrentIndex(max(0, self.combo_curve_palette.findData(palette)))
        self.chk_palette_reverse.setChecked(style.colour_reverse)
        for spin, value in ((self.spin_palette_low, style.colour_low), (self.spin_palette_high, style.colour_high)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self.combo_colour_range.setCurrentIndex(max(0, self.combo_colour_range.findData(style.colour_range)))
        self._palette_part_changed()
        self._colour_by_changed()
        self.edit_stack_x.setText(self._quantity_text(style.stack_x, "x"))
        self.edit_stack_y.setText(self._quantity_text(style.stack_y, "y"))
        self._unit_hint(self.edit_stack_x, "x")
        self._unit_hint(self.edit_stack_y, "y")
        self.spin_margin.setValue(style.margin)
        self.spin_text.setValue(style.text_size)
        self.spin_title_size.setValue(style.title_size if style.title_size is not None else style.text_size + 1)
        self.chk_bold_titles.setChecked(style.bold_titles)
        self.chk_font.setChecked(bool(style.font))
        self.combo_font.setEnabled(bool(style.font))
        if style.font:
            self.combo_font.setCurrentFont(QtGui.QFont(style.font))
        self._show_font_note(style.font)
        grid = style.grid_lines
        self.chk_grid_x.setChecked(grid.x)
        self.chk_grid_y.setChecked(grid.y)
        self.chk_grid_minor.setChecked(grid.minor)
        self.combo_grid_style.setCurrentIndex(max(self.combo_grid_style.findData(grid.style), 0))
        self.spin_grid_width.setValue(grid.width)
        self.spin_grid_opacity.setValue(round(grid.opacity * 100))
        legend = style.legend
        self.combo_legend.setCurrentIndex({None: 0, True: 1, False: 2}[legend.show])
        self.combo_legend_position.setCurrentIndex(max(self.combo_legend_position.findData(legend.position), 0))
        self.spin_legend_size.setValue(legend.size or 0)
        self.spin_legend_columns.setValue(legend.columns)
        self.chk_legend_frame.setChecked(legend.frame)
        self.chk_legend_background.setChecked(legend.background)
        self._show_legend_order(legend.order)
        label = style.label
        self.edit_label.setText(label.text)
        self.combo_label_position.setCurrentIndex(max(self.combo_label_position.findData(label.position), 0))
        self.spin_label_size.setValue(label.size)
        self.chk_label_bold.setChecked(label.bold)
        self.chk_size.setChecked(style.size_cm is not None)
        self.radio_size_part[style.size_part if style.size_part in SIZE_PARTS else "graph"].setChecked(True)
        now = self.box_size if self._size_part() == "box" else self.graph_size
        size = style.size_cm or now or (8.5, 6.5)
        self.spin_width_cm.setValue(size[0])
        self.spin_height_cm.setValue(size[1])
        self._size_part_changed()
        for spin in (self.spin_width_cm, self.spin_height_cm):
            spin.setEnabled(style.size_cm is not None)
        self._load_line()
        self._loading = True
        self.list_sides.setCurrentRow(SIDES.index(self._side))
        self._loading = False
        self._load_side()
        self._refresh_annotations(max(self._annotation, 0))

    def show_axis(self, side: str) -> None:
        """The Scale && axis settings tab on the axis ``side`` (its scale, ticks and title), e.g. for a double click
        on that axis of the graph."""
        if side not in SIDES:
            return
        self._tabs.setCurrentWidget(self._axis_page)
        self.list_sides.setCurrentRow(SIDES.index(side))
        self.edit_title.setFocus()

    def settings(self) -> CurveStyle:
        """The settings shown in the window."""
        self._read_widgets()
        return self.style_.copy()

    def apply_now(self) -> None:
        """The settings shown on the graph (each change, a moment later: :meth:`_follow_changes`)."""
        self._apply_timer.stop()
        if self._apply is not None:
            self._apply(self.settings())
        self._show_legend_colours()  # (a curve shown or hidden: the palette's colours of the others)

    def _changed(self, *_args) -> None:
        """A setting changed: the graph shows the settings a moment later (once, after a run of changes)."""
        self._apply_timer.start()

    def done(self, result: int) -> None:
        """Closed: a change not shown yet is not shown after (OK: the settings are given anyway; Cancel: the look
        before is put back)."""
        self._apply_timer.stop()
        super().done(result)

    def _follow_changes(self) -> None:
        """Every widget of a setting — ticks, choices, spin boxes, typed fields, colours, the B / I / U… and Ω buttons,
        the legend's order — shows the settings on the graph as it changes (Cancel puts the look before back)."""
        if self._apply is None:
            return
        closing = {self.btn_ok, self.btn_cancel, self.btn_all}
        for button in self.findChildren(QtWidgets.QAbstractButton):
            if button not in closing:
                (button.toggled if button.isCheckable() else button.clicked).connect(self._changed)
        for spin in self.findChildren(QtWidgets.QSpinBox) + self.findChildren(QtWidgets.QDoubleSpinBox):
            spin.valueChanged.connect(self._changed)
        for combo in self.findChildren(QtWidgets.QComboBox):
            combo.currentIndexChanged.connect(self._changed)
            combo.editTextChanged.connect(self._changed)
        for edit in self.findChildren(QtWidgets.QLineEdit):
            edit.textChanged.connect(self._changed)
        for swatch in self.findChildren(_Swatch):
            swatch.changed.connect(self._changed)
        self.list_legend_order.model().rowsMoved.connect(self._changed)

    def _ok_to_all(self) -> None:
        self.to_all = True
        self.accept()
