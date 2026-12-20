# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The colour scale bar of maps, shared by the map windows and the Z scale control.

Both show the same bar (:class:`ContrastBar`): the colours from the first (bottom) to the last
(top), its two ends numbered in the same unit (fA, pm...) and two arrows at its ends to drag.

* :class:`EndValuesAxis` - an axis that always numbers its two ends (its line on the plot's edge, so that the
  ticks at its ends are on the frame: pyqtgraph draws the lines one pixel outside)
* :class:`CurveAxis` - the axes of graphs of curves: a tick at each end of the axis, minor ticks, ticks in and
  out, grid lines of their own look
* :class:`ColourBarStyle` - the look of a colour bar (Z scale control ▸ Colour Bar): ticks, decimals,
  font size, label, width, unit
* :class:`ContrastBar` - the colour bar with its two contrast arrows (coloured to stand out on its end colours)
* :class:`ColourBarView` - a colour bar on its own (the Z scale control's *Final Z Scale*)
* :func:`colour_bar_unit` - the unit the bar's numbers are in (:func:`fixed_unit`: a unit chosen)
* :func:`contrast_colour` - a colour that stands out on another one
* :func:`tick_decimals`, :func:`number_text` - the numbers of evenly spaced ticks
* :func:`style_axis`, :func:`set_axis_label` - the look and the label of every axis
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import BASE_UNITS, parse_unit, written_unit
from . import math_text, portable

math_text.install()  # (LaTeX math between $ signs in the axis titles, legends and plot titles of every graph)

TICK_LENGTH = 5      # px; positive: ticks point outward (away from the data)
TICK_DENSITY = 0.8   # < 1: fewer ticks than pyqtgraph's default
COLOUR_BAR_WIDTH = 15  # px: the colour bar next to a map
COLOUR_BAR_AXIS_WIDTH = 45  # px: its numbers and label (as pyqtgraph's), unless their look is changed
MAX_TICKS = 21       # numbered ticks of a colour bar (Z scale control)
MAX_DECIMALS = 8


def style_axis(axis: pg.AxisItem) -> None:
    """The look of every axis: outward ticks, major (numbered) ticks only, not too many."""
    axis.setStyle(tickLength=TICK_LENGTH, maxTickLevel=0, maxTextLevel=0)
    axis.setTickDensity(TICK_DENSITY)


def title_text(name: str, unit: str) -> str:
    """The title of an axis whose unit is not SI: "dI/dV (a. u.)" — the unit as written (:func:`written_unit`)."""
    return f"{name} ({written_unit(unit)})" if unit else name


def set_axis_label(target, name: str, unit: str) -> None:
    """Label a pyqtgraph axis; only SI units get automatic prefixes (nm, pA...); another unit written in the title as
    a title writes it ("a. u.": :func:`title_text`)."""
    target.title_parts = (name, unit)  # (the unit apart: EndValuesAxis.unit_style)
    if unit in BASE_UNITS:
        target.enableAutoSIPrefix(True)
        target.setLabel(name, units=unit)
        if getattr(target, "fixed_unit", ""):  # (pyqtgraph's setLabel forgets the prefix: the unit chosen again)
            target.updateAutoSIPrefix()
    else:  # plain numbers (no "×0.001" scaling of e.g. equalized values 0...1)
        target.enableAutoSIPrefix(False)
        # pyqtgraph keeps the last prefix scale (e.g. ×1e12 from pA) when the prefix is
        # switched off: normalised values ~1 were then labelled "4e+12".
        target.autoSIPrefixScale = 1.0
        target.labelUnitPrefix = ""
        target.setLabel(title_text(name, unit))


def colour_bar_unit(low: float, high: float, unit: str, fixed: str = "") -> tuple[float, str]:
    """``(factor, prefixed unit)`` of the numbers of a colour bar from ``low`` to ``high``: the prefix
    pyqtgraph gives the bar's axis (:func:`set_axis_label`), e.g. ``(1e-15, "fA")`` for -9.6 … 381 fA — or
    ``fixed`` (e.g. "nm", :attr:`ColourBarStyle.unit`) when it is a prefixed form of ``unit``.
    Divide values by ``factor`` to write them as the bar does."""
    chosen = fixed_unit(fixed, unit)
    if chosen is not None:
        return chosen
    largest = max(abs(low), abs(high))
    if unit not in BASE_UNITS or not math.isfinite(largest):
        return 1.0, unit
    scale, prefix = pg.siScale(largest)
    return 1.0 / scale, prefix + unit


def prefixed_units(unit: str) -> list[str]:
    """The prefixed forms of the SI unit ``unit`` the numbers of a colour bar can be written in (fm … km); [] for
    another unit."""
    if unit not in BASE_UNITS:
        return []
    return [f"{prefix}{unit}" for prefix in ("f", "p", "n", "µ", "m", "")] + ([f"k{unit}"] if unit != "m" else [])


def fixed_unit(fixed: str, unit: str) -> tuple[float, str] | None:
    """``(factor, fixed)`` when ``fixed`` (e.g. "nm") is a prefixed form of the SI unit ``unit`` ("m"), else None."""
    if not fixed or unit not in BASE_UNITS:
        return None
    factor, base = parse_unit(fixed)
    return (factor, fixed) if base == unit and factor > 0 else None


NEUTRAL_CONTRAST = QtGui.QColor(235, 85, 0)  # on grey, black or white: orange-red


def contrast_colour(colour: QtGui.QColor) -> QtGui.QColor:
    """A colour standing out on ``colour`` and on white (the crosses of the points measured on a curve, the arrows of
    a colour bar on the colours at its ends): the opposite hue, fully saturated, dark enough on white (yellows,
    greens and cyans darker); on grey, black or white, orange-red."""
    colour = QtGui.QColor(colour)
    if colour.hsvHueF() < 0 or colour.hsvSaturationF() < 0.25:
        return QtGui.QColor(NEUTRAL_CONTRAST)
    opposite = (colour.hsvHueF() + 0.5) % 1.0
    return QtGui.QColor.fromHsvF(opposite, 1.0, 0.7 if 0.1 <= opposite <= 0.55 else 0.9)


def tick_decimals(values: list[float]) -> int:
    """Digits after the decimal point for evenly spaced tick ``values``: to ~1/1000 of their range, without a
    trailing zero that every one of them would have (0.0, 0.5, 1.0 rather than 0.000, 0.500, 1.000)."""
    span = max(values) - min(values) if values else 0.0
    if not (math.isfinite(span) and span > 0):
        return 0
    places = min(max(0, math.ceil(-math.log10(span / 1000))), 12)
    while places > 0 and all(f"{v:.{places}f}".endswith("0") for v in values):
        places -= 1
    return places


def number_text(value: float, places: int) -> str:
    """``value`` with ``places`` digits after the decimal point (0.00 rather than -0.00)."""
    text = f"{value:.{places}f}"
    return text[1:] if text.startswith("-") and float(text) == 0 else text


@dataclasses.dataclass
class ColourBarStyle:
    """The look of the colour scale bar of a map (Z scale control ▸ Colour Bar), kept with the window
    (:meth:`.ImagePlot.view_state`) and shown in its copies.  The defaults: the bar as it always was."""

    ticks: int = 0              # numbered ticks evenly spaced from end to end (both ends included); 0: automatic
    decimals: int = -1          # digits after the decimal point of the numbers; -1: automatic
    font_size: float = 0.0      # pt of the numbers and the label; 0: the program's font
    label: str | None = None    # the name on the bar (its unit added); None: the quantity of the map
    show_label: bool = True     # False: no label (the numbers stay in its prefixed unit, e.g. pA)
    width: int = COLOUR_BAR_WIDTH  # px: the thickness of the colour bar
    unit: str = ""              # the numbers in this prefixed unit (e.g. "nm" for a height in m); "": automatic

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, values: dict) -> "ColourBarStyle":
        names = {field.name for field in dataclasses.fields(cls)}
        return cls(**{key: value for key, value in (values or {}).items() if key in names})

    def numbers_changed(self) -> bool:
        """Its numbers or label look different from the default bar's (their room then fits them)."""
        return dataclasses.replace(self, width=COLOUR_BAR_WIDTH) != ColourBarStyle()


def nice_limits(low: float, high: float, spacing: float) -> tuple[float, float]:
    """``low`` … ``high`` widened to multiples of ``spacing`` (values already on one stay)."""
    tolerance = 1e-9 * spacing
    return (math.floor((low + tolerance) / spacing) * spacing, math.ceil((high - tolerance) / spacing) * spacing)


def round_range(axis: pg.AxisItem, low: float, high: float, size: float) -> tuple[float, float]:
    """``low`` … ``high`` widened to the numbered ticks of ``axis`` (``size`` pixels long) around it."""
    if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
        return low, high
    limits = (low, high)
    for _ in range(4):  # (wider limits may take a wider spacing: until it stays)
        spacing = axis.tickSpacing(limits[0] * axis.scale, limits[1] * axis.scale, size)
        if not spacing or spacing[0][0] <= 0:
            break
        new = nice_limits(low, high, spacing[0][0] / axis.scale)
        if new == limits:
            break
        limits = new
    return limits


def end_label_room(item: pg.PlotItem) -> tuple[int, int, int, int]:
    """Room (left, top, right, bottom pixels) around a graph of curves for the half of the numbers at the ends of
    its axes that sticks out of them (the last number of the X axis, the top one of the Y axis)."""
    font = item.getAxis("bottom").style["tickFont"] or QtGui.QFont()
    metrics = QtGui.QFontMetrics(font)
    return 2, metrics.height() // 2 + 2, metrics.horizontalAdvance("0.00") // 2 + 2, 2


def chosen_text(shown: float) -> str:
    """A tick placed by the user, as typed: 6 significant digits at most, no float noise (0.1 + 3 × 0.2 → "0.7")."""
    text = f"{shown:.6g}"
    return "0" if text in ("-0", "0") else text


def plain_strings(values, scale: float, spacing: float) -> list[str]:
    """pyqtgraph's tick numbers (as many decimals as the spacing needs), without its rounding slip: "1.0", "2.0"
    for a spacing of 1 nm (log10 of 1e-9 × 1e9 a hair below 0)."""
    step = abs(spacing * scale)
    places = max(0, math.ceil(-math.log10(step) - 1e-6)) if step > 0 else 0
    strings = []
    for value in values:
        shown = value * scale
        strings.append(f"{shown:g}" if abs(shown) < 0.001 or abs(shown) >= 10000 else f"{shown:.{places}f}")
    return strings


class EndValuesAxis(pg.AxisItem):
    """Axis of a map that always labels its two ends: the lowest and highest value shown.

    The ends are the extent of the data (:meth:`set_data_range`), or the edges
    of the view when zoomed in.  A regular tick too close to an end (in tick
    spacings, or on screen: a narrow map) is left out so that the numbers do
    not overlap, and the ends get up to 4 significant digits (25.52 nm rather
    than a rounded 26).

    :attr:`tick_count` (≥ 2) numbers that many ticks instead, evenly spaced from
    end to end, and :attr:`decimals` (≥ 0) writes every number with that many
    digits after the decimal point (the colour bar's style, :class:`ColourBarStyle`).
    :attr:`tick_step` numbers the multiples of a value, :attr:`number_ends` off
    leaves the ends unnumbered (round values only), :attr:`unit_style` writes the
    unit after the title as "X (nm)", "X [nm]" or "X / nm" (Image drawn settings).
    """

    END_GAP = 0.45  # regular ticks closer than this fraction of their spacing to an end are dropped...
    END_GAP_PIXELS = {"bottom": 34, "top": 34, "left": 16, "right": 16}  # ...or than this on screen (narrow maps)
    # (class defaults: pyqtgraph's __init__ already calls updateAutoSIPrefix)
    tick_count = 0     # numbered ticks from end to end; 0: round values and the two ends
    decimals = -1      # digits after the decimal point; -1: automatic
    show_label = True
    minor_ticks = 0    # small ticks between two numbered ones (a linear scale; drawn with maxTickLevel 1)
    tick_step = 0.0    # numbered ticks at the multiples of this (axis values, a linear scale); 0: automatic
    number_ends = True  # the two ends numbered too (the round values too close to them left out)
    unit_style = "()"  # the unit after the title: "()" X (nm), "[]" X [nm], "/" X / nm (UNIT_STYLES)
    title_parts: tuple[str, str] | None = None  # (title, unit) as set_axis_label gave them
    fixed_unit = ""    # the numbers in this prefixed form of the axis's SI unit (e.g. "nS"); "": automatic prefix

    def __init__(self, orientation: str, **kwargs):
        super().__init__(orientation, **kwargs)
        self.data_range: tuple[float, float] | None = None
        self._ends: list[float] = []
        if orientation in ("bottom", "top"):
            # The end labels stick out of the axis by half their width; pyqtgraph hides
            # such labels on horizontal axes unless they are allowed to extend (pixels).
            self.setStyle(hideOverlappingLabels=40)

    def set_data_range(self, start: float, end: float) -> None:
        self.data_range = (float(min(start, end)), float(max(start, end)))
        self.picture = None  # redraw the ticks
        self.update()

    def set_numbers(self, tick_count: int = 0, decimals: int = -1) -> None:
        """``tick_count`` numbered ticks evenly spaced from end to end (< 2: automatic), ``decimals`` digits after
        the decimal point (-1: automatic)."""
        self.tick_count = int(tick_count) if tick_count >= 2 else 0
        self.decimals = int(decimals) if decimals >= 0 else -1
        self.picture = None
        self.update()

    def set_label_shown(self, shown: bool) -> None:
        """Show or hide the label (call after setting its text: pyqtgraph shows a label as its text is set)."""
        self.show_label = bool(shown)
        self.showLabel(self.show_label and bool(self.labelText or self.labelUnits))

    def _updateLabel(self):  # noqa: N802 (pyqtgraph name)
        """The title written again — and placed again at the middle of the axis: pyqtgraph places it only when the
        axis changes size, so a title made longer, larger or bold stayed where the one before was centred."""
        super()._updateLabel()
        if getattr(self, "label", None) is not None:
            self.resizeEvent()

    def labelString(self):  # noqa: N802 (pyqtgraph name)
        """pyqtgraph's title "X (nm)", or with the unit in brackets "X [nm]" or after a slash "X / nm"."""
        if self.unit_style not in ("[]", "/"):
            return super().labelString()
        name, unit = self.labelText, (self.labelUnitPrefix + self.labelUnits) if self.labelUnits else ""
        if not self.labelUnits:
            parts = self.title_parts
            if parts is not None and parts[1] and self.labelText == title_text(*parts):
                name, unit = parts[0], written_unit(parts[1])  # (a unit that is not SI: written in the title)
            elif self.autoSIPrefix and self.autoSIPrefixScale != 1.0:
                return super().labelString()  # (pyqtgraph's "(x1e-09)")
        text = name if not unit else f"{name} [{unit}]" if self.unit_style == "[]" else f"{name} / {unit}"
        style = ";".join(f"{key}: {value}" for key, value in self.labelStyle.items())
        return f"<span style='{style}'>{text}</span>"

    def updateAutoSIPrefix(self):  # noqa: N802 (pyqtgraph name)
        chosen = fixed_unit(self.fixed_unit, self.labelUnits) if self.autoSIPrefix else None
        if chosen is not None:  # a unit chosen (e.g. nS for 0.34 nS, which the automatic prefix writes 340 pS)
            factor, unit = chosen
            self.autoSIPrefixScale, self.labelUnitPrefix = 1.0 / factor, unit[:len(unit) - len(self.labelUnits)]
            self._updateLabel()
            self.picture = None
            self.update()
            return
        super().updateAutoSIPrefix()
        if not self.show_label and self.autoSIPrefix and not self.label.isVisible():
            # pyqtgraph writes the raw numbers (1e-12) when the label is hidden: these keep its prefix (pA).
            value = max(abs(self.range[0]), abs(self.range[1])) * self.scale
            if any(low <= value <= high for low, high in self.getSIPrefixEnableRanges()):
                self.autoSIPrefixScale, self.labelUnitPrefix = pg.siScale(value, power=self.unitPower)
                self._updateLabel()

    def tickValues(self, minVal, maxVal, size):
        levels = self._numbered_values(minVal, maxVal, size)
        if not self.minor_ticks or self.logMode or not levels:
            return levels
        spacing, values = levels[0]
        if self.tick_count >= 2 and len(values) >= 2:  # between the evenly spaced numbered ticks
            step = (values[1] - values[0]) / (self.minor_ticks + 1)
            minor = [a + k * step for a in values[:-1] for k in range(1, self.minor_ticks + 1)]
        else:  # the round values between round numbered ones (not on them)
            step = spacing / (self.minor_ticks + 1)
            low, high = sorted((minVal, maxVal))
            minor = [k * step for k in range(math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9) + 1)
                     if abs(k * step / spacing - round(k * step / spacing)) > 1e-6]
        return [levels[0], (step, minor)]

    @staticmethod
    def log_values(low: float, high: float) -> list:
        """Ticks of a log10 scale from ``low`` to ``high`` (exponents): the decades numbered and 2 … 9 times them as
        small ticks — or, within less than two decades, 1, 2 and 5 times them numbered (pyqtgraph numbers every one
        of 1 … 9 there: crowded)."""
        def inside(value: float) -> bool:
            return low - 1e-9 <= value <= high + 1e-9
        decades = range(math.floor(low), math.ceil(high) + 1)
        numbered = [float(k) for k in decades if inside(k)]
        if len(numbered) < 2:
            numbered = sorted(v for v in (k + math.log10(m) for k in decades for m in (1, 2, 5)) if inside(v))
        small = [v for v in (k + math.log10(m) for k in decades for m in range(2, 10)) if inside(v)
                 and all(abs(v - n) > 1e-9 for n in numbered)]
        return [(1.0, numbered), (None, small)]

    def _numbered_values(self, minVal, maxVal, size):  # noqa: N803 (pyqtgraph names)
        if self.tick_count >= 2 and self.data_range is not None:
            low, high = sorted((minVal, maxVal))
            ends = [max(low, self.data_range[0]), min(high, self.data_range[1])]
            if ends[1] > ends[0]:
                step = (ends[1] - ends[0]) / (self.tick_count - 1)
                self._ends = ends
                return [(step, [ends[0] + k * step for k in range(self.tick_count - 1)] + [ends[1]])]
        if self.logMode and self.data_range is not None:  # (a map's axis on a log10 scale)
            levels = self.log_values(*sorted((minVal, maxVal)))
        else:
            levels = self._step_values(minVal, maxVal) or super().tickValues(minVal, maxVal, size)
        self._ends = []
        if self.data_range is None or not levels or not self.number_ends:
            return levels
        low, high = sorted((minVal, maxVal))
        ends = [max(low, self.data_range[0]), min(high, self.data_range[1])]
        if ends[0] > ends[1]:  # the data are out of view
            return levels
        self._ends = ends if ends[1] > ends[0] else ends[:1]
        spacing, values = levels[0]
        per_pixel = (high - low) / size if size > 0 else 0.0
        # (a log10 scale: the gap on screen only)
        gap = max(0.0 if self.logMode else self.END_GAP * (spacing or 0.0),
                  self.END_GAP_PIXELS.get(self.orientation, 16) * per_pixel)
        kept = [v for v in values if all(abs(v - e) > gap for e in self._ends)]
        levels[0] = (spacing, sorted(kept + self._ends))
        return levels

    def _step_values(self, low: float, high: float) -> list | None:
        """The multiples of :attr:`tick_step` from ``low`` to ``high`` (None: no step, or too many of them)."""
        step = self.tick_step
        if not (step > 0 and math.isfinite(step)) or self.logMode:
            return None
        low, high = sorted((low, high))
        first, last = math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9)
        if not (math.isfinite(low) and math.isfinite(high)) or last - first > 200:
            return None
        return [(step, [k * step for k in range(first, last + 1)])]

    def tickStrings(self, values, scale, spacing):
        if self.logMode and (self.tick_count >= 2 or self._ends):  # a log10 scale: the values are exponents
            strings = [f"{10.0 ** value * scale:.3g}" for value in values]
            if self.tick_count < 2:  # (round decades: pyqtgraph's own numbers)
                own = super().tickStrings(values, scale, spacing)
                strings = [text if any(abs(value - end) <= 1e-6 * (spacing or 1.0) for end in self._ends) else plain
                           for value, text, plain in zip(values, strings, own)]
            return strings
        if self.tick_count >= 2 or self.decimals >= 0:
            shown = [value * scale for value in values]
            places = self.decimals if self.decimals >= 0 else tick_decimals(shown)
            return [number_text(value, places) for value in shown]
        strings = super().tickStrings(values, scale, spacing) if self.logMode else plain_strings(values, scale, spacing)
        if self._ends:
            span = abs(self._ends[-1] - self._ends[0]) * scale
            for k, value in enumerate(values):
                if any(abs(value - end) <= 1e-6 * spacing for end in self._ends):
                    shown = value * scale
                    strings[k] = "0" if abs(shown) <= 1e-9 * span else f"{shown:.4g}"
        return strings

    # -- drawing ---------------------------------------------------------------
    ticks_both = False   # ticks across the axis line, in and out
    grid_look: dict | None = None  # grid lines: colour, width, style (Qt pen style), opacity 0…1, minor (bool)

    def generateDrawSpecs(self, p):  # noqa: N802 (pyqtgraph name)
        """pyqtgraph's, with the axis line on the edge of the plot (the ticks at its ends on the frame), the ticks
        also drawn with grid lines (pyqtgraph draws grid lines instead of them) and the grid lines' own look."""
        grid, self.grid = self.grid, False  # (the ticks as without a grid; the grid lines are added below)
        try:
            specs = super().generateDrawSpecs(p)
        finally:
            self.grid = grid
        if specs is None:
            return None
        axis_spec, tick_specs, text_specs = specs
        bounds = self.mapRectFromParent(self.geometry())
        edge = {"bottom": (bounds.topLeft(), bounds.topRight()), "top": (bounds.bottomLeft(), bounds.bottomRight()),
                "left": (bounds.topRight(), bounds.bottomRight()),
                "right": (bounds.topLeft(), bounds.bottomLeft())}[self.orientation]
        axis_spec = (axis_spec[0], pg.Point(edge[0]), pg.Point(edge[1]))
        if not self.style["tickLength"]:  # (no ticks: not even the dot of a tick of no length)
            tick_specs = []
        elif self.ticks_both:
            tick_specs = [(pen, start - (end - start), end) for pen, start, end in tick_specs]
        if grid is not False and self.linkedView() is not None:
            tick_specs = self._grid_specs(bounds, grid) + tick_specs  # (under the ticks)
        return axis_spec, tick_specs, text_specs

    def _grid_specs(self, bounds: QtCore.QRectF, alpha: int) -> list:
        """Grid lines across the plot at the major ticks (and the minor ones if wanted)."""
        low, high = self.range
        if high == low:
            return []
        vertical = self.orientation in ("left", "right")
        length = bounds.height() if vertical else bounds.width()
        if vertical:
            scale, offset = -bounds.height() / (high - low), low * (-bounds.height() / (high - low)) - bounds.height()
        else:
            scale, offset = bounds.width() / (high - low), low * (bounds.width() / (high - low))
        view = self.linkedView().mapRectToItem(self, self.linkedView().boundingRect())
        look = self.grid_look or {}
        levels = self.tickValues(low, high, length)[:2 if look.get("minor") else 1]
        specs = []
        for level, (_spacing, values) in enumerate(levels):
            rgb = look.get("colour")
            colour = QtGui.QColor(*rgb) if rgb is not None else QtGui.QColor(self.tickPen().color())
            opacity = look.get("opacity", alpha / 255)
            colour.setAlphaF(max(0.0, min(1.0, opacity * (0.5 if level else 1.0))))
            pen = QtGui.QPen(colour, look.get("width", 1.0) * (0.75 if level else 1.0))
            pen.setCosmetic(True)
            pen.setStyle(look.get("style", QtCore.Qt.PenStyle.SolidLine))
            for value in values:
                at = value * scale - offset
                if not 0 <= at <= length:
                    continue
                if vertical:
                    specs.append((pen, pg.Point(view.left(), at), pg.Point(view.right(), at)))
                else:
                    specs.append((pen, pg.Point(at, view.top()), pg.Point(at, view.bottom())))
        return specs

    def boundingRect(self):  # noqa: N802 (pyqtgraph name)
        """pyqtgraph's, with the axis line on the plot's edge and the inner half of the ticks (in and out); with
        grid lines, also the plot they cross — and still the numbers at the ends of the axis, which stick out of
        it (pyqtgraph's grid area leaves them out: Qt, repainting only that area, erased their outer part)."""
        grid, self.grid = self.grid, False  # (the area as without a grid: with room for the end numbers)
        try:
            rect = super().boundingRect()
        finally:
            self.grid = grid
        view = self.linkedView()
        if grid is not False and view is not None:
            rect |= view.mapRectToItem(self, view.boundingRect())  # (the grid lines)
        inner = abs(self.style["tickLength"]) if self.ticks_both else 0
        return {"bottom": rect.adjusted(-1, -1 - inner, 1, 0), "top": rect.adjusted(-1, 0, 1, 1 + inner),
                "left": rect.adjusted(0, -1, 1 + inner, 1),
                "right": rect.adjusted(-1 - inner, -1, 0, 1)}[self.orientation]


class CurveAxis(EndValuesAxis):
    """An axis of a graph of curves: a tick at each of its ends, numbered (the axis line ends on a tick, whatever
    the range: a round one with the automatic range — :func:`.data_windows.style_plot` —, else its value), with
    :attr:`minor_ticks` unnumbered ticks between the numbered ones, all as dark (printed graphs)."""

    minor_ticks = 0
    # Curve drawn settings ▸ Scale ▸ Ticks (data units; a linear scale): numbered ticks only at these values
    # ("Custom positions"), or at the first one then every step ("First tick + step": (first, step)); None: automatic
    tick_values: tuple[float, ...] | None = None
    tick_origin: tuple[float, float] | None = None
    MAX_CHOSEN_TICKS = 500
    _chosen = False  # (the ticks drawn now are those chosen: their numbers written as typed)
    # The prefix of the numbers (user's wish): chosen as the graph fits its data — when it opens, Auto scale —, then
    # kept when the range is set by hand (a zoom, a range typed in Curve drawn settings): 0.8 mV stays 0.8 mV, not
    # 800 µV.  (unit, scale, prefix) last chosen
    _kept_prefix: tuple[str, float, str] | None = None
    # An axis whose range follows other graphs' (the X axes of stacked panels, linked: pyqtgraph turns their automatic
    # range off): its prefix follows the data shown
    shared = False

    def __init__(self, orientation: str, **kwargs):
        super().__init__(orientation, **kwargs)
        self.setStyle(tickAlpha=255)

    def fitting_data(self) -> bool:
        """Whether the graph fits its range to the data along this axis (pyqtgraph's automatic range), not a range set
        by hand (pyqtgraph turns the automatic range off before it shows a range set by hand)."""
        try:
            view = self.linkedView()
        except AttributeError:  # (pyqtgraph's __init__: not linked yet)
            return True
        if view is None or self.shared:
            return True
        return bool(view.state["autoRange"][0 if self.orientation in ("bottom", "top") else 1])

    def updateAutoSIPrefix(self):  # noqa: N802 (pyqtgraph name)
        kept = self._kept_prefix
        automatic = self.autoSIPrefix and fixed_unit(self.fixed_unit, self.labelUnits) is None
        if automatic and kept is not None and kept[0] == self.labelUnits and not self.fitting_data():
            if (self.autoSIPrefixScale, self.labelUnitPrefix) != kept[1:]:
                self.autoSIPrefixScale, self.labelUnitPrefix = kept[1:]
                self._updateLabel()
                self.picture = None
                self.update()
            return
        super().updateAutoSIPrefix()
        if automatic and self.labelUnits:
            self._kept_prefix = (self.labelUnits, self.autoSIPrefixScale, self.labelUnitPrefix)

    def chosen_ticks(self, low: float, high: float) -> list[float] | None:
        """The numbered ticks chosen (Ticks: Custom positions, First tick + step) from ``low`` to ``high``; None: none
        chosen (or too many: a step too small for the range)."""
        low, high = sorted((low, high))
        slack = 1e-9 * max(abs(high - low), abs(low), abs(high), 1e-300)
        if self.tick_values is not None:
            return [v for v in self.tick_values if low - slack <= v <= high + slack]
        if self.tick_origin is None:
            return None
        first, step = self.tick_origin
        start = max(0, math.ceil((low - first) / step - 1e-9))  # (none before the first one)
        end = math.floor((high - first) / step + 1e-9)
        if end - start > self.MAX_CHOSEN_TICKS:
            return None
        return [first + k * step for k in range(start, end + 1)]

    def tickValues(self, minVal, maxVal, size):  # noqa: N802 (pyqtgraph names)
        if self.logMode:
            self.data_range, self._ends, self._chosen = None, [], False
            return pg.AxisItem.tickValues(self, minVal, maxVal, size)
        self.data_range = (float(min(minVal, maxVal)), float(max(minVal, maxVal)))  # the ends of the axis
        chosen = self.chosen_ticks(minVal, maxVal)
        self._chosen = chosen is not None
        if chosen is not None:  # only them numbered (not the ends), the minor ticks evenly between them
            self._ends = []
            gaps = [b - a for a, b in zip(chosen, chosen[1:]) if b > a]
            spacing = (min(gaps) if gaps else
                       self.tick_origin[1] if self.tick_origin is not None else abs(maxVal - minVal) or 1.0)
            levels = [(spacing, chosen)]
            if self.minor_ticks and len(chosen) >= 2:
                parts = self.minor_ticks + 1
                levels.append((spacing / parts, [a + (b - a) * j / parts for a, b in zip(chosen, chosen[1:])
                                                 for j in range(1, parts)]))
            return levels
        levels = super().tickValues(minVal, maxVal, size)[:1]
        if not self.minor_ticks or not levels:
            return levels
        major = levels[0][0]
        step = major / (self.minor_ticks + 1)
        low, high = self.data_range
        values = [k * step for k in range(math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9) + 1)
                  if abs(k * step / major - round(k * step / major)) > 1e-6]  # (not on a numbered tick)
        return levels + [(step, values)]

    def tickStrings(self, values, scale, spacing):  # noqa: N802 (pyqtgraph name)
        """The ends that are round values written as the other ticks (0.0 … 1.0), the others with 4 digits; the
        ticks chosen (Custom positions, First tick + step) as they were typed (0.25, 150)."""
        if self._chosen and not self.logMode:
            return [chosen_text(value * scale) for value in values]
        strings = super().tickStrings(values, scale, spacing)
        if self.logMode or not spacing:
            return strings
        regular = plain_strings(values, scale, spacing)
        return [plain if abs(value / spacing - round(value / spacing)) < 1e-6 else text
                for value, text, plain in zip(values, strings, regular)]


class ContrastBar(pg.ColorBarItem):
    """A colour bar whose two contrast handles sit at its ends, so the bar always shows the
    whole colour range: drag a handle inwards to stretch the colours over part of it
    (pyqtgraph's own handles rest at 25 % and 75 % of the bar, which looked like a scale
    extending beyond the data).  Its axis numbers the two ends (:class:`EndValuesAxis`); its look
    (ticks, decimals, font size, label, width) is a :class:`ColourBarStyle` (:meth:`set_style`)."""

    LOW, HIGH = 2.0, 254.0  # handle positions in the bar's 0...256 coordinates (just inside its ends)
    font_family = ""  # of its numbers and label: the map's (Image drawn settings ▸ Font); "": the program's
    # the colours of its frame, numbers and label (None: the program's) and how the unit follows the label: the map's
    # (Image drawn settings ▸ Colours, Unit in titles)
    axes_look: tuple = (None, None, None, "()")

    def __init__(self, *args, **kwargs):
        # No red veil over the colours while the mouse is on the bar (the part between the arrows cannot
        # be dragged anyway); the arrows thicken under the mouse.
        kwargs.setdefault("hoverBrush", (0, 0, 0, 0))
        super().__init__(*args, **kwargs)
        self._rest()
        self.region.setBounds((self.LOW, self.HIGH))
        self._colour_handles()
        self._number_ends()
        # (not "style": QGraphicsWidget.style())
        self.bar_style = ColourBarStyle(width=int(kwargs.get("width", 25)))  # (pyqtgraph's default width: 25)
        self.quantity = ("", "")  # (name, unit) of the map's values: the label, unless the style gives another
        self._label_style = dict(self.axis.labelStyle)
        self._overlap = self.axis.style["hideOverlappingLabels"]
        self.sigLevelsChanged.connect(lambda bar: self.axis.set_data_range(*bar.levels()))

    def set_quantity(self, name: str, unit: str) -> None:
        """The quantity of the colours (the label: "LI Demod 1 X (fA)"; see :attr:`ColourBarStyle.label`)."""
        self.quantity = (name, unit)
        self._show_label()

    def _show_label(self) -> None:
        name, unit = self.quantity
        name = name if self.bar_style.label is None else self.bar_style.label
        fixed = fixed_unit(self.bar_style.unit, unit)
        if fixed is None:  # the prefix follows the range (pA, nA...)
            set_axis_label(self.axis, name, unit)
            self.axis.setScale(1.0)
        else:  # always in the chosen unit (e.g. nm)
            factor, shown = fixed
            set_axis_label(self.axis, name, shown)
            self.axis.setScale(1.0 / factor)
        self.axis.set_label_shown(self.bar_style.show_label)

    def setColorMap(self, colorMap):  # noqa: N802, N803 (pyqtgraph names)
        super().setColorMap(colorMap)
        if getattr(self, "region", None) is not None:  # (pyqtgraph sets the colours before it makes the arrows)
            self._colour_handles()

    def _colour_handles(self) -> None:
        """The two arrows in colours that stand out on the colours at their ends (white arrows were lost on a palette
        ending in white): :func:`contrast_colour` of the first colour for the bottom arrow, of the last one for the
        top arrow; thicker under the mouse."""
        colour_map = self.colorMap()
        if colour_map is None:
            return
        ends = colour_map.map(np.array([0.0, 1.0]), mode="qcolor")
        for line, colour in zip(self.region.lines, ends):  # (lines[0]: the bottom arrow, at the first colour)
            shown = contrast_colour(colour)
            line.setPen(pg.mkPen(shown, width=2))
            line.setHoverPen(pg.mkPen(shown, width=4))

    def set_style(self, style: ColourBarStyle) -> None:
        """The look of the bar: its numbered ticks, their decimals, the font size, the label and its width."""
        self.bar_style = dataclasses.replace(style)
        axis = self.axis
        axis.set_numbers(style.ticks, style.decimals)
        font = None
        label_style = dict(self._label_style)
        if style.font_size > 0 or self.font_family:
            font = QtGui.QFont()
            if style.font_size > 0:
                size = portable.figure_pt(float(style.font_size))  # (as large on macOS as elsewhere)
                font.setPointSizeF(size)
                label_style["font-size"] = f"{size:g}pt"
            if self.font_family:
                font.setFamily(self.font_family)
                label_style["font-family"] = self.font_family
        axis.setTickFont(font)
        # The numbers at the ends stick out of the axis by half their height: pyqtgraph hides them unless allowed to
        # (pixels), which bigger fonts need.
        axis.setStyle(hideOverlappingLabels=self._overlap if font is None
                      else QtGui.QFontMetrics(font).height() // 2 + 2)
        line, numbers, label, unit_style = self.axes_look
        if label is not None:
            label_style["color"] = QtGui.QColor(*label).name()
        for item in (axis, *(self.getAxis(side) for side in ("left", "top", "bottom"))):
            item.setPen(*(() if line is None else (QtGui.QColor(*line),)))  # (none: the program's colour)
        axis.setTextPen(*(() if numbers is None else (QtGui.QColor(*numbers),)))
        axis.unit_style = unit_style
        axis.labelStyle = label_style
        self._show_label()
        # The default bar: its numbers and label in pyqtgraph's 45 px; another look: as wide as they need.
        axis.setWidth(None if style.numbers_changed() or self.font_family else COLOUR_BAR_AXIS_WIDTH)
        self.layout.setColumnFixedWidth(1, max(1, int(style.width)))
        axis.picture = None
        axis.update()

    def set_font_family(self, family: str) -> None:
        """The font of its numbers and label ("": the program's), as the map's (Image drawn settings ▸ Font)."""
        if family != self.font_family:
            self.font_family = family
            self.set_style(self.bar_style)

    def set_axes_look(self, line=None, numbers=None, label=None, unit_style: str = "()") -> None:
        """The colours (r, g, b) of its frame, numbers and label (None: the program's) and how the unit follows the
        label ("()", "[]", "/"), as the map's (Image drawn settings)."""
        look = (line, numbers, label, unit_style)
        if look != self.axes_look:
            self.axes_look = look
            self.set_style(self.bar_style)

    def _number_ends(self) -> None:
        """Number the two ends of the colour scale: the lowest and highest colour level.  The frame around the
        colours (the other three axes) on their edges too: pyqtgraph draws it one pixel outside, a white line
        between the frame and the colours, the end ticks inside the frame's corners."""
        olds = [self.getAxis(side) for side in ("right", "left", "top", "bottom")]
        axis = EndValuesAxis("right")
        frame = {side: EndValuesAxis(side) for side in ("left", "top", "bottom")}
        self.setAxisItems({"right": axis, **frame})
        for side, item in frame.items():  # (as pyqtgraph's frame: no ticks, no numbers)
            item.setTicks([])
            item.setStyle(showValues=False)
            item.setZValue(0.5)
        # pyqtgraph takes the old axes out of the scene only if the bar is in one already: before that they
        # stayed children of the bar (the right one numbering 0 … 1 over its top).  Not left behind for the exit.
        for old in olds:
            old.setParentItem(None)
            old.deleteLater()
        axis.unlinkFromView()  # its range is the colour levels, not the bar's view (as in ColorBarItem)
        axis.setZValue(0.5)
        axis.setWidth(COLOUR_BAR_AXIS_WIDTH)
        axis.setStyle(showValues=True)
        self.axis = axis
        axis.setRange(*self.levels())
        axis.set_data_range(*self.levels())

    def set_range(self, lo: float, hi: float) -> None:
        """Colour-scale limits (numbered at the ends of the bar).

        The handles move the limits in steps of ``rounding`` (pyqtgraph's default, 1, would make
        SI data such as 1e-12 A jump to 0 and turn the image black): the step is set to ~1/1000
        of the range.
        """
        span = abs(hi - lo)
        if math.isfinite(span) and span > 0:
            self.rounding = 10.0 ** math.floor(math.log10(span / 1000))
        self.setLevels((lo, hi))
        self.axis.set_data_range(*self.levels())

    def _rest(self) -> None:
        self.region_changed_enable = False
        self.region.setRegion((self.LOW, self.HIGH))
        self.region_changed_enable = True

    def _regionChanging(self):  # noqa: N802 (pyqtgraph name)
        if not self.region_changed_enable:
            return
        bottom, top = sorted(self.region.getRegion())
        span = self.hi_prv - self.lo_prv

        def level(position: float) -> float:  # value at a handle position, in rounding steps
            value = self.lo_prv + span * (position - self.LOW) / (self.HIGH - self.LOW)
            return self.rounding * round(value / self.rounding)

        # An arrow left at its end keeps its value exactly (-9.6483 fA did become -9.6 fA)
        lo = level(bottom) if bottom > self.LOW else self.lo_prv
        hi = level(top) if top < self.HIGH else self.hi_prv
        if hi - lo < self.rounding:  # at least one rounding step: the dragged arrow gives way
            if top < self.HIGH:
                hi = lo + self.rounding
            else:
                lo = hi - self.rounding
        self.values = (lo, hi)
        self._update_items()
        self.sigLevelsChanged.emit(self)

    def _regionChanged(self):  # noqa: N802 (pyqtgraph name)
        self.lo_prv, self.hi_prv = self.values
        self._rest()
        self.sigLevelsChangeFinished.emit(self)


class ColourBarView(pg.GraphicsLayoutWidget):
    """A colour bar on its own, the same as next to the maps (colours, numbers, unit, arrows):
    drag an arrow inwards and the colours spread over part of the range; when it is let go the
    bar shows the new range from end to end, as the map's bar."""

    levels_changed = QtCore.Signal(float, float)  # (first, last colour) while an arrow is dragged

    def __init__(self, colormap: pg.ColorMap, levels: tuple[float, float], quantity: tuple[str, str] = ("", ""),
                 width: int = 20, parent=None):
        super().__init__(parent)
        self.setBackground("w")
        self.bar = ContrastBar(values=tuple(levels), colorMap=colormap, interactive=True, width=width,
                               colorMapMenu=False)
        self.addItem(self.bar)
        style_axis(self.bar.axis)
        self.bar.set_quantity(*quantity)
        self.bar.set_range(*levels)
        self.bar.sigLevelsChanged.connect(lambda bar: self.levels_changed.emit(*map(float, bar.levels())))
        self.bar.axis.geometryChanged.connect(self._fit_width)  # (wider numbers: a bigger font, more decimals)
        self.setMinimumSize(120, 200)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setToolTip("Drag the arrows at the ends of the bar inwards: the colours spread over part of the range")

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 (Qt name)
        return QtCore.QSize(max(130, self.minimumWidth()), 230)  # as tall as the Z scale control's preview

    def _fit_width(self) -> None:
        """At least as wide as the bar with its numbers and label."""
        needed = self.bar.effectiveSizeHint(QtCore.Qt.SizeHint.MinimumSize).width()
        left, _top, right, _bottom = self.ci.layout.getContentsMargins()
        width = max(120, math.ceil(needed + left + right + 4))
        if width != self.minimumWidth():
            self.setMinimumWidth(width)
            self.updateGeometry()

    def levels(self) -> tuple[float, float]:
        return tuple(float(v) for v in self.bar.levels())

    def set_range(self, lo: float, hi: float) -> None:
        self.bar.set_range(lo, hi)

    def set_style(self, style: ColourBarStyle) -> None:
        self.bar.set_style(style)
