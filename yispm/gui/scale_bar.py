# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The scale bar drawn on images (Image tool bar ▸ Show scale bar, Edit scale bar).

A white bar with its length written above it (e.g. "2.8 nm"), at the bottom left of the image at first.  Its sizes
are fractions of the image, so it looks the same on screen, in copies and in saved pictures, and it measures the
sample when the image is zoomed.

Its **design** (user's wish: chosen in Edit Scale Bar among several, a single line by default) follows the ways scale
bars are drawn in microscopy and SPM figures: a plain bar with its length above it (the most common in STM / AFM
papers), below it or beside it; thin, thick or with round ends; a dimension line with end caps (|—|) or arrows (←→);
a ruler with ticks (YiSPM's former look, as WSxM's); dashed, dotted or in pieces (user's wish); a bold sans-serif label
(journals ask for Arial / Helvetica in figures), larger for slides; on a translucent or solid box, or with a dark
outline, readable on bright and dark parts of an image alike; the bar alone, its length given in the caption.
:data:`DESIGNS` are those; each one's parts (:data:`DESIGN_FIELDS`: any font of the computer) can be changed one by
one, and a design kept for new images (:func:`save_default_design`).

* :class:`ScaleBarSettings` - shown, length (% of the width or a length), place, colour, design
* :func:`new_scale_bar`     - the scale bar of a new image: the design kept for new images, in the bottom-left corner
* :func:`paint_scale_bar`   - draws it over an image drawn in a given rectangle
* :func:`paint_scale_bar_along` - draws it between two points (the 3D view: its ends projected)
* :func:`design_picture`    - a small picture of a design (Edit Scale Bar's gallery)
* :class:`ScaleBarItem`     - the bar on a map (pyqtgraph item, in the map's units)
* :class:`ScaleBarDialog`   - Edit Scale Bar: place, length, colour and design, with a preview
"""

from __future__ import annotations

import dataclasses
import json
import math

import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import format_quantity, prefixed_unit
from .portable import named_font
from .representation import ColourButton

MEASURES = {"percent": "Percent", "length": "Length"}
MARGIN = 0.04        # from the edges of the image (fraction)
TICK = 0.022         # length of the ruler's end ticks (fraction of the image height)
CAP = 0.016          # half the height of the end caps (|—|)
HEAD = 0.022         # length of the arrow heads (←→)
TEXT = 0.065         # height of the text (fraction of the image height)
GAP = 0.009          # between the bar and its text
LINE = 0.005         # thickness of the bar at thickness 1 (fraction of the image height; at least 1.5 pixels)
SEGMENTS = 5         # the parts of a bar in pieces: pieces and gaps in turn (3 pieces, 2 gaps)
DASH_GAP = 0.6       # a dashed line: each gap × the dashes
BOX_PAD = 0.014      # room around the bar and its text on the box
STEP = 0.02          # one click on an arrow of Edit Scale Bar
MAX_PIXELS = 20000   # images drawn larger than this (zoomed in very far): no bar
DEFAULT_COLOUR = (255, 255, 255)
DEFAULT_FONT = "Times New Roman"
DEFAULT_KEY = "images/scale_bar_design"  # QSettings: the design of the scale bar of new images

STYLES = {"line": "Line", "rounded": "Line, round ends", "caps": "Line with end caps |—|",
          "arrows": "Double arrow ←→", "ruler": "Ruler (ticks below)", "dashed": "Dashed line",
          "dotted": "Dotted line", "segments": "Pieces (thick dashes)"}
LABELS = {"above": "Above", "below": "Below", "right": "Right", "left": "Left", "none": "None (in the caption)"}
OLD_FONTS = {"serif": DEFAULT_FONT, "sans": "Arial"}  # (the fonts' names before any font could be chosen)
DESIGN_FIELDS = ("style", "label", "thickness", "text_size", "font", "bold", "italic", "box", "box_opacity", "outline")
_PLAIN = {"style": "line", "label": "above", "thickness": 1.5, "text_size": 1.0, "font": DEFAULT_FONT, "bold": False,
          "italic": False, "box": False, "box_opacity": 0.55, "outline": False}
_SANS = {**_PLAIN, "font": "Arial"}
# The designs offered (Edit Scale Bar's gallery): (name, tool tip, its parts)
DESIGNS: dict[str, tuple[str, str, dict]] = {
    "line": ("Line", "A plain bar, its length above it — the most common in STM / AFM figures (default)", _PLAIN),
    "line_below": ("Label below", "A plain bar, its length below it", {**_PLAIN, "label": "below"}),
    "line_beside": ("Label right", "A plain bar, its length beside it: compact, for a corner",
                    {**_PLAIN, "label": "right"}),
    "line_left": ("Label left", "A plain bar, its length on its left: for the right-hand corners",
                  {**_PLAIN, "label": "left"}),
    "thin": ("Thin", "A thin line and a small label: unobtrusive on small panels",
             {**_PLAIN, "thickness": 0.8, "text_size": 0.8}),
    "rounded": ("Rounded", "A thick bar with round ends", {**_SANS, "style": "rounded", "thickness": 3.0}),
    "caps": ("End caps", "A dimension line |—|: the ends of the length marked",
             {**_PLAIN, "style": "caps", "thickness": 1.2}),
    "arrows": ("Arrows", "A double arrow ←→ from one end of the length to the other",
               {**_PLAIN, "style": "arrows", "thickness": 1.2}),
    "ruler": ("Ruler", "Ticks below the bar every quarter of it (YiSPM's former look, as WSxM's)",
              {**_PLAIN, "style": "ruler", "thickness": 1.0}),
    "dashed": ("Dashed", "A dashed line, a dash at each end of the length", {**_PLAIN, "style": "dashed"}),
    "dotted": ("Dotted", "A dotted line, a dot at each end of the length",
               {**_PLAIN, "style": "dotted", "thickness": 2.0}),
    "segments": ("Pieces", "A thick bar in equal pieces, gaps between them (a dashed bar)",
                 {**_PLAIN, "style": "segments"}),
    "bold": ("Bold bar", "A thick bar, its length in bold sans-serif (journal figures: Arial / Helvetica)",
             {**_SANS, "thickness": 3.0, "bold": True}),
    "large": ("Large label", "A bold sans-serif length, 1.5 × larger: readable on slides and posters",
              {**_SANS, "thickness": 2.0, "text_size": 1.5, "bold": True}),
    "boxed": ("On a box", "Bar and length on a translucent box: readable on any image",
              {**_SANS, "thickness": 2.0, "box": True}),
    "solid_box": ("Solid box", "Bar and length on an opaque box, like a label stuck on the image",
                  {**_SANS, "thickness": 2.0, "box": True, "box_opacity": 1.0}),
    "outlined": ("Outlined", "Bar and length edged in a dark colour: readable on bright and dark parts alike",
                 {**_SANS, "thickness": 2.0, "bold": True, "outline": True}),
    "bar_only": ("Bar only", "No label: give the length of the bar in the figure caption",
                 {**_PLAIN, "label": "none", "thickness": 2.5}),
}
DEFAULT_DESIGN = "line"


@dataclasses.dataclass
class ScaleBarSettings:
    """``x``, ``y``: the left end of the bar, in fractions of the image (from the left, from the bottom).  The design:
    ``style`` (:data:`STYLES`), ``label`` (where its length is written: :data:`LABELS`), ``thickness`` and
    ``text_size`` (× the program's sizes), ``font`` (a font family), ``bold``, ``italic``, ``box`` (on a box of the
    contrasting colour, ``box_opacity`` 0 … 1: see-through … solid), ``outline`` (edged in the contrasting colour)."""

    show: bool = True
    measure: str = "percent"   # "percent": ``percent`` of the image width; "length": ``length`` (image units)
    percent: float = 20.0
    length: float = 0.0
    x: float = MARGIN
    y: float = MARGIN + TICK
    default_colour: bool = True
    colour: tuple[int, int, int] = DEFAULT_COLOUR
    style: str = _PLAIN["style"]
    label: str = _PLAIN["label"]
    thickness: float = _PLAIN["thickness"]
    text_size: float = _PLAIN["text_size"]
    font: str = _PLAIN["font"]
    bold: bool = _PLAIN["bold"]
    italic: bool = _PLAIN["italic"]
    box: bool = _PLAIN["box"]
    box_opacity: float = _PLAIN["box_opacity"]
    outline: bool = _PLAIN["outline"]

    def to_dict(self) -> dict:
        data = dataclasses.asdict(self)
        data["colour"] = list(self.colour)
        return data

    @classmethod
    def from_dict(cls, data: dict | None) -> "ScaleBarSettings":
        settings = cls()
        for field in dataclasses.fields(cls):
            if data and field.name in data:
                value, default = data[field.name], getattr(settings, field.name)
                try:
                    value = (tuple(int(v) for v in value)[:3] if isinstance(default, tuple) else
                             bool(value) if isinstance(default, bool) else
                             float(value) if isinstance(default, float) else str(value))
                except (TypeError, ValueError):
                    continue
                setattr(settings, field.name, value)
        settings._check()
        return settings

    def _check(self) -> None:
        """Unknown choices back to the program's, sizes within reason; the fonts' former names ("serif", "sans") as
        fonts."""
        if self.measure not in MEASURES:
            self.measure = "percent"
        for name, known in (("style", STYLES), ("label", LABELS)):
            if getattr(self, name) not in known:
                setattr(self, name, _PLAIN[name])
        self.font = OLD_FONTS.get(self.font, self.font).strip() or DEFAULT_FONT
        for name, low, high in (("thickness", 0.25, 10.0), ("text_size", 0.25, 5.0), ("box_opacity", 0.05, 1.0)):
            value = getattr(self, name)
            setattr(self, name, min(max(value, low), high) if math.isfinite(value) else _PLAIN[name])

    def copy(self) -> "ScaleBarSettings":
        return dataclasses.replace(self)

    # -- the design -----------------------------------------------------------------------
    def design(self) -> dict:
        """Its design: :data:`DESIGN_FIELDS` and their values."""
        return {name: getattr(self, name) for name in DESIGN_FIELDS}

    def set_design(self, design: dict) -> None:
        """Take the parts of ``design`` (e.g. one of :data:`DESIGNS`); unknown values: the program's."""
        for name in DESIGN_FIELDS:
            if name in design:
                default = _PLAIN[name]
                try:
                    value = (bool(design[name]) if isinstance(default, bool) else
                             float(design[name]) if isinstance(default, float) else str(design[name]))
                except (TypeError, ValueError):
                    continue
                setattr(self, name, value)
        self._check()

    def design_key(self) -> str:
        """The key of the design of :data:`DESIGNS` it has, "" for one of its own."""
        mine = self.design()
        for key, (_name, _tip, design) in DESIGNS.items():
            if all(mine[name] == design[name] for name in DESIGN_FIELDS):
                return key
        return ""

    # -- the length and the place ------------------------------------------------------
    def bar_length(self, width: float) -> float:
        """The length of the bar (image units) on an image ``width`` wide: the length chosen, or about
        ``percent`` of the width, rounded to 2 significant digits (2.8 nm, not 2.79 nm)."""
        if self.measure == "length" and self.length > 0:
            return self.length
        length = width * self.percent / 100.0
        if length <= 0 or not math.isfinite(length):
            return length
        digits = 1 - math.floor(math.log10(length))
        return round(length, digits)

    def drawn_colour(self) -> tuple[int, int, int]:
        return DEFAULT_COLOUR if self.default_colour else self.colour

    def thick(self) -> float:
        """The thickness of the bar, in fractions of the image height (in pieces: thicker, its pieces seen)."""
        return LINE * self.thickness * (2.5 if self.style == "segments" else 1.0)

    def extents(self, fraction: float = 0.0) -> tuple[float, float, float, float]:
        """How far the bar's design reaches (fractions of the image, about) beyond the bar itself: left of its left
        end, right of its right end, below and above its middle line — its label, caps, heads, ticks and box;
        ``fraction``: the bar's length (a label above or below it wider than it reaches beyond its ends)."""
        half = self.thick() / 2
        if self.style == "dotted":
            half = 0.75 * self.thick()
        above = below = half
        if self.style == "caps":
            above = below = max(half, CAP)
        elif self.style == "arrows":
            above = below = max(half, 0.45 * max(HEAD, 3 * self.thick()))
        elif self.style == "ruler":
            below = max(half, TICK)
        text = TEXT * self.text_size
        wide = 3.2 * text  # (about the width of "2.8 nm")
        left = right = 0.0
        if self.label in ("above", "below"):
            if self.label == "above":
                above += GAP + text
            else:
                below += GAP + text
            left = right = max(0.0, (wide - fraction) / 2)
        elif self.label in ("right", "left"):
            beside = 2 * GAP + wide
            right, left = (beside, 0.0) if self.label == "right" else (0.0, beside)
            above, below = max(above, text / 2), max(below, text / 2)
        if self.box:
            left, right, below, above = (v + BOX_PAD for v in (left, right, below, above))
        return left, right, below, above

    def _corners(self, fraction: float) -> dict[str, tuple[float, float]]:
        left, right, below, above = self.extents(fraction)
        low_x, high_x = MARGIN + left, 1.0 - MARGIN - fraction - right
        low_y, high_y = MARGIN + below, 1.0 - MARGIN - above
        return {"bottom-left": (low_x, low_y), "bottom-right": (high_x, low_y), "top-left": (low_x, high_y),
                "top-right": (high_x, high_y),
                "centre": (0.5 - (fraction + right - left) / 2, 0.5 - (above - below) / 2)}

    def _fraction(self, width: float) -> float:
        return min(self.bar_length(width) / width, 1.0) if width else 0.2

    def placed(self, where: str, width: float) -> None:
        """Move the bar to a corner ("bottom-left", ...), the centre ("centre") or one step
        ("up", "down", "left", "right" and their combinations, e.g. "up-left")."""
        fraction = self._fraction(width)
        corners = self._corners(fraction)
        if where in corners:
            self.x, self.y = corners[where]
            return
        left, right, below, above = self.extents(fraction)
        dx = (STEP if "right" in where else -STEP if "left" in where else 0.0)
        dy = (STEP if "up" in where else -STEP if "down" in where else 0.0)
        self.x = min(max(self.x + dx, left), max(1.0 - fraction - right, left))
        self.y = min(max(self.y + dy, below), max(1.0 - above, below))

    def corner(self, width: float) -> str:
        """The corner (or "centre") the bar is in, "" when it was moved elsewhere."""
        for where, (x, y) in self._corners(self._fraction(width)).items():
            if abs(self.x - x) < 1e-6 and abs(self.y - y) < 1e-6:
                return where
        return ""


# ------------------------------------------------------------------ the design kept for new images
def saved_design() -> dict | None:
    """The design kept for the scale bar of new images (*Set as default for new images*), None if none."""
    text = QtCore.QSettings().value(DEFAULT_KEY, "")
    try:
        design = json.loads(text) if text else None
    except (ValueError, TypeError):
        return None
    return design if isinstance(design, dict) else None


def save_default_design(settings: ScaleBarSettings | None) -> None:
    """Keep the design of ``settings`` for the scale bar of new images (None: the program's design again)."""
    store = QtCore.QSettings()
    if settings is None:
        store.remove(DEFAULT_KEY)
    else:
        store.setValue(DEFAULT_KEY, json.dumps(settings.design()))


def new_scale_bar(**changes) -> ScaleBarSettings:
    """The scale bar of a new image: the design kept for new images (else the program's: a line, its length above),
    in the bottom-left corner; ``changes``: other values (e.g. show=False)."""
    settings = ScaleBarSettings()
    design = saved_design()
    if design:
        settings.set_design(design)
    settings.placed("bottom-left", 1.0)
    for name, value in changes.items():
        setattr(settings, name, value)
    return settings


# --------------------------------------------------------------------------- drawing
def contrast_colour(colour: QtGui.QColor) -> QtGui.QColor:
    """Black for a light colour, white for a dark one (the box, the outline)."""
    luma = 0.299 * colour.red() + 0.587 * colour.green() + 0.114 * colour.blue()
    return QtGui.QColor(0, 0, 0) if luma > 140 else QtGui.QColor(255, 255, 255)


def _font(settings: ScaleBarSettings, pixels: float) -> QtGui.QFont:
    font = named_font(settings.font)  # (Times New Roman on Linux: a serif in its place)
    font.setPixelSize(min(max(9, round(pixels)), 1000))
    font.setBold(settings.bold)
    font.setItalic(settings.italic)
    return font


@dataclasses.dataclass
class _Parts:
    """The bar's shapes, in its own coordinates (from (0, 0) to (length, 0), y downwards): ``lines`` (start, end,
    width, round ends) — lines in vector copies, e.g. in PowerPoint —, filled ``shapes`` (pieces, arrow heads) and
    ``dots`` (centre, radius)."""

    lines: list[tuple[QtCore.QPointF, QtCore.QPointF, float, bool]] = dataclasses.field(default_factory=list)
    shapes: list[QtGui.QPolygonF] = dataclasses.field(default_factory=list)
    dots: list[tuple[QtCore.QPointF, float]] = dataclasses.field(default_factory=list)


def _bar_parts(length: float, thick: float, size: float, style: str) -> _Parts:
    """The shapes of a bar ``length`` pixels long and ``thick`` thick in ``style`` (:data:`STYLES`); every style spans
    exactly the length — round ends, arrow tips, the first and last dash or dot on its ends."""
    parts = _Parts()
    point = QtCore.QPointF
    if style == "segments":  # pieces and gaps in turn, a piece at each end
        step = length / SEGMENTS
        parts.shapes = [QtGui.QPolygonF(QtCore.QRectF(k * step, -thick / 2, step, thick))
                        for k in range(0, SEGMENTS, 2)]
    elif style == "dashed":  # dashes and gaps (× DASH_GAP) fitted to the length, a dash at each end
        dash = max(3.0 * thick, size * 0.012)
        count = max(2, round((length + DASH_GAP * dash) / (dash * (1 + DASH_GAP))))
        dash = length / (count + (count - 1) * DASH_GAP)
        parts.lines = [(point(k * dash * (1 + DASH_GAP), 0), point(k * dash * (1 + DASH_GAP) + dash, 0), thick, False)
                       for k in range(count)]
    elif style == "dotted":  # round dots fitted to the length, the outer edges of the end dots on its ends
        radius = min(0.75 * thick, length / 4)
        count = max(2, round((length - 2 * radius) / (3.2 * thick)) + 1)
        parts.dots = [(point(radius + (length - 2 * radius) * k / (count - 1), 0), radius) for k in range(count)]
    elif style == "rounded":  # (the round ends within the length)
        inset = min(thick / 2, length / 2)
        parts.lines = [(point(inset, 0), point(length - inset, 0), thick, True)]
    elif style == "arrows":  # ←→: the tips on the ends
        head = min(max(size * HEAD, 3.0 * thick), length / 2.5)
        half = 0.45 * max(size * HEAD, 3.0 * thick)
        parts.lines = [(point(head * 0.9, 0), point(length - head * 0.9, 0), thick, False)]
        parts.shapes = [QtGui.QPolygonF([point(0, 0), point(head, -half), point(head, half)]),
                        QtGui.QPolygonF([point(length, 0), point(length - head, -half), point(length - head, half)])]
    else:
        parts.lines = [(point(0, 0), point(length, 0), thick, False)]
        if style == "ruler":  # five ticks under the bar, the ends longer (from its middle line, as wide as it is thick)
            for k in range(5):
                x = length * k / 4
                parts.lines.append((point(x, 0), point(x, size * TICK * (1.0 if k in (0, 4) else 0.6)), thick, False))
        elif style == "caps":  # |—|: the ends across the bar, above and below it
            width, half = max(1.5, 0.8 * thick), max(size * CAP, 1.2 * thick)
            parts.lines += [(point(x, -half), point(x, half), width, False) for x in (0.0, length)]
    return parts


def _line_rect(start: QtCore.QPointF, end: QtCore.QPointF, width: float, rounded: bool) -> QtCore.QRectF:
    """What a level or upright line of ``width`` covers (round ends: half its width beyond them)."""
    extra = width / 2 if rounded else 0.0
    if abs(start.y() - end.y()) < 1e-9:
        return QtCore.QRectF(min(start.x(), end.x()) - extra, start.y() - width / 2,
                             abs(end.x() - start.x()) + 2 * extra, width)
    return QtCore.QRectF(start.x() - width / 2, min(start.y(), end.y()) - extra, width,
                         abs(end.y() - start.y()) + 2 * extra)


def _paint(painter: QtGui.QPainter, start: QtCore.QPointF, end: QtCore.QPointF, size: float, text: str,
           settings: ScaleBarSettings, colour: QtGui.QColor, inside: QtCore.QRectF | None = None,
           centred: bool = False) -> None:
    """The scale bar from ``start`` to ``end`` (painter pixels; turned with them — the 3D view) in the design of
    ``settings``, its text ``text`` written level (above / below its middle, beside its ends); ``size``: the size the
    design is a fraction of (pixels).  ``inside``: moved, if needed, so that the whole of it is in that rectangle
    (``centred``: put in its middle — the gallery's pictures)."""
    along = end - start
    span = math.hypot(along.x(), along.y())
    if span < 1 or not math.isfinite(span):
        return
    thick = max(1.5, size * settings.thick())
    parts = _bar_parts(span, thick, size, settings.style)
    turn = QtGui.QTransform()
    turn.translate(start.x(), start.y())
    turn.rotate(math.degrees(math.atan2(along.y(), along.x())))
    if along.x() < 0:  # (a bar pointing left: its ticks still down the picture)
        turn.scale(1, -1)
    bar = QtCore.QRectF()
    for rect in ([_line_rect(*line) for line in parts.lines] + [shape.boundingRect() for shape in parts.shapes]
                 + [QtCore.QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r) for c, r in parts.dots]):
        bar = bar.united(turn.mapRect(rect))
    # the text, level
    font = _font(settings, size * TEXT * settings.text_size)
    metrics = QtGui.QFontMetricsF(font)
    width, ascent, descent = metrics.horizontalAdvance(text), metrics.ascent(), metrics.descent()
    gap = size * GAP
    middle = (start + end) / 2
    baseline: QtCore.QPointF | None = None
    if settings.label == "above":
        baseline = QtCore.QPointF(middle.x() - width / 2, bar.top() - gap * 0.5 - descent)
    elif settings.label == "below":
        baseline = QtCore.QPointF(middle.x() - width / 2, bar.bottom() + gap * 0.5 + ascent)
    elif settings.label in ("right", "left"):
        right_end = start if start.x() > end.x() else end
        left_end = end if right_end is start else start
        level = (right_end if settings.label == "right" else left_end).y() + metrics.capHeight() / 2
        x = bar.right() + 2 * gap if settings.label == "right" else bar.left() - 2 * gap - width
        baseline = QtCore.QPointF(x, level)
    group = QtCore.QRectF(bar)
    if baseline is not None:
        group = group.united(QtCore.QRectF(baseline.x(), baseline.y() - ascent, width, ascent + descent))
    pad = size * BOX_PAD
    if settings.box:
        group = group.adjusted(-pad, -pad, pad, pad)
    # where: inside the rectangle (or in its middle)
    dx = dy = 0.0
    if inside is not None and centred:
        dx, dy = inside.center().x() - group.center().x(), inside.center().y() - group.center().y()
    elif inside is not None:
        if group.width() <= inside.width():
            dx = max(inside.left() - group.left(), 0.0) + min(inside.right() - group.right(), 0.0)
        if group.height() <= inside.height():
            dy = max(inside.top() - group.top(), 0.0) + min(inside.bottom() - group.bottom(), 0.0)
    place = turn * QtGui.QTransform.fromTranslate(dx, dy)  # (the bar's points to the painter's)
    group.translate(dx, dy)
    if baseline is not None:
        baseline += QtCore.QPointF(dx, dy)
    contrast = contrast_colour(colour)
    painter.save()
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
    if settings.box:
        shade = QtGui.QColor(contrast)
        shade.setAlphaF(settings.box_opacity)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(shade)
        painter.drawRoundedRect(group, pad * 0.6, pad * 0.6)

    def draw(fill: QtGui.QColor, extra: float) -> None:
        """The bar's shapes in ``fill``; ``extra``: each one that much larger all round (the outline under them)."""
        for a, b, line_width, rounded in parts.lines:
            unit = (b - a) / max(math.hypot((b - a).x(), (b - a).y()), 1e-9)
            cap = QtCore.Qt.PenCapStyle.RoundCap if rounded else QtCore.Qt.PenCapStyle.FlatCap
            painter.setPen(QtGui.QPen(fill, line_width + 2 * extra, QtCore.Qt.PenStyle.SolidLine, cap))
            ends = (a, b) if rounded else (a - unit * extra, b + unit * extra)
            painter.drawLine(place.map(ends[0]), place.map(ends[1]))
        painter.setBrush(fill)
        painter.setPen(QtGui.QPen(fill, 2 * extra, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.SquareCap,
                                  QtCore.Qt.PenJoinStyle.MiterJoin) if extra else QtCore.Qt.PenStyle.NoPen)
        for shape in parts.shapes:
            painter.drawPolygon(place.map(shape))
        for centre, radius in parts.dots:
            painter.drawEllipse(place.map(centre), radius, radius)  # (the outline: the pen around it)

    words = QtGui.QPainterPath()
    if baseline is not None and settings.outline:
        words.addText(baseline, font, text)
    edge = max(0.75, size * 0.003)
    if settings.outline:  # (first the edges, in the contrasting colour; then the bar and its text over them)
        draw(contrast, edge)
        if not words.isEmpty():
            painter.strokePath(words, QtGui.QPen(contrast, 2 * edge, QtCore.Qt.PenStyle.SolidLine,
                                                 QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    draw(colour, 0.0)
    if baseline is not None:
        if settings.outline:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.fillPath(words, colour)
        else:  # (as text: still text in vector copies)
            painter.setPen(colour)
            painter.setFont(font)
            painter.drawText(baseline, text)
    painter.restore()


def paint_scale_bar(painter: QtGui.QPainter, rect: QtCore.QRectF, width: float, unit: str,
                    settings: ScaleBarSettings) -> None:
    """Draw the scale bar over an image drawn in ``rect`` (painter units: pixels), ``width`` its width in
    image units (``unit``): the bar in its design and its length; kept inside the image."""
    if not settings.show or rect.width() <= 0 or rect.height() <= 0 or width <= 0:
        return
    if not (math.isfinite(rect.width()) and math.isfinite(rect.height())) or rect.height() > MAX_PIXELS:
        return  # an image zoomed in enormously: the bar would be far bigger than the screen
    length = settings.bar_length(width)
    fraction = length / width
    x0 = rect.left() + settings.x * rect.width()
    x1 = x0 + fraction * rect.width()
    y = rect.bottom() - settings.y * rect.height()
    size = min(rect.height(), rect.width())  # (a tall narrow map, e.g. a line's: its text fits its width)
    _paint(painter, QtCore.QPointF(x0, y), QtCore.QPointF(x1, y), size, format_quantity(length, unit, 3), settings,
           QtGui.QColor(*settings.drawn_colour()), inside=rect)


def paint_scale_bar_along(painter: QtGui.QPainter, start: QtCore.QPointF, end: QtCore.QPointF, length: float,
                          unit: str, colour: QtGui.QColor, text_size: float,
                          settings: ScaleBarSettings | None = None) -> None:
    """A scale bar from ``start`` to ``end`` (painter pixels; e.g. its ends projected in the 3D view) in the design of
    ``settings`` (default: the program's), turned with them; its length written level, ``text_size`` pixels high at
    text size 1."""
    _paint(painter, start, end, text_size / TEXT, format_quantity(length, unit, 3), settings or ScaleBarSettings(),
           colour)


def design_picture(design: dict, colour: tuple[int, int, int] = DEFAULT_COLOUR,
                   size: QtCore.QSize = QtCore.QSize(132, 60)) -> QtGui.QPixmap:
    """A small picture of a scale bar of ``design`` on a dark image (Edit Scale Bar's gallery)."""
    pixmap = QtGui.QPixmap(size)
    painter = QtGui.QPainter(pixmap)
    shade = QtGui.QLinearGradient(0, 0, size.width(), size.height())
    shade.setColorAt(0.0, QtGui.QColor(70, 28, 6))
    shade.setColorAt(0.55, QtGui.QColor(150, 70, 20))
    shade.setColorAt(1.0, QtGui.QColor(220, 150, 70))
    painter.fillRect(pixmap.rect(), shade)
    settings = ScaleBarSettings()
    settings.set_design(design)
    settings.default_colour, settings.colour = False, tuple(colour)
    scale = size.height() * 3.4  # (the picture: a corner of an image of that size)
    length = size.width() * 0.42
    middle = QtCore.QPointF(size.width() / 2, size.height() / 2)
    _paint(painter, middle - QtCore.QPointF(length / 2, 0), middle + QtCore.QPointF(length / 2, 0), scale, "5 nm",
           settings, QtGui.QColor(*colour), inside=QtCore.QRectF(pixmap.rect()), centred=True)
    painter.end()
    return pixmap


class ScaleBarItem(pg.GraphicsObject):
    """The scale bar on a map (an item of its view, in the map's units): it follows the image when
    it is zoomed or moved; the text keeps its size relative to the image."""

    def __init__(self, plot):
        super().__init__()
        self.plot = plot  # the ImagePlot: extent, units, scale-bar settings
        self.setZValue(15)

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        if self.plot.data is None:  # no image yet: its frame (a placeholder of 1 × 1 unit, i.e. metres!)
            return QtCore.QRectF()  # would cover billions of screen pixels
        x0, y0, w, h = self.plot.extent
        return QtCore.QRectF(x0, y0, w, h)

    def paint(self, painter, *_args) -> None:
        settings = self.plot.scale_bar
        if settings is None or not settings.show or self.plot.data is None:
            return  # (no image yet: its frame is not known)
        # (placed in the part of the map the axes frame: a line map's axes end on its first and last points — the
        # outer halves of its first and last rows lie outside, a large share of its height for a few rows, e.g. the
        # gate voltages of a cut: the bar would be cut by the frame)
        x0, y0, w, h = getattr(self.plot, "framed_extent", self.plot.extent)
        # the painter's transform maps the map's units to pixels (pyqtgraph's deviceTransform() looks
        # for the view widget and crashed in grid windows)
        rect = painter.transform().mapRect(QtCore.QRectF(x0, y0, w, h)).normalized()
        painter.save()
        painter.resetTransform()
        paint_scale_bar(painter, rect, w, self.plot.labels["x"][1], settings)
        painter.restore()


# --------------------------------------------------------------------- dialog
def _arrow_icon(where: str) -> QtGui.QIcon:
    """A green square with a red arrow pointing ``where`` ("up", "down-left", ...) or a red dot ("centre")."""
    pixmap = QtGui.QPixmap(28, 22)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtGui.QPen(QtGui.QColor(10, 80, 10), 1))
    painter.setBrush(QtGui.QColor(20, 130, 20))
    painter.drawRect(QtCore.QRectF(0.5, 0.5, 27, 21))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(235, 20, 20))
    centre = QtCore.QPointF(14, 11)
    if where == "centre":
        painter.drawEllipse(centre, 7, 6)
    else:
        dx = 1 if "right" in where else -1 if "left" in where else 0
        dy = -1 if "up" in where else 1 if "down" in where else 0
        angle = math.atan2(dy, dx)
        direction = QtCore.QPointF(math.cos(angle), math.sin(angle))
        side = QtCore.QPointF(-math.sin(angle), math.cos(angle))
        tip, neck, tail = centre + direction * 8.5, centre + direction * 1.5, centre - direction * 8
        painter.setPen(QtGui.QPen(QtGui.QColor(235, 20, 20), 3.2, QtCore.Qt.PenStyle.SolidLine,
                                  QtCore.Qt.PenCapStyle.FlatCap))
        painter.drawLine(tail, neck + direction)  # the shaft
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.drawPolygon(QtGui.QPolygonF([tip, neck + side * 5, neck - side * 5]))  # the head
    painter.end()
    return QtGui.QIcon(pixmap)


class _DesignTile(QtWidgets.QStyledItemDelegate):
    """A tile of the design gallery: the picture and its name; the design chosen stands out (user's wish: the grey of
    the system was hardly seen) — a light blue tile, a thick blue frame, a ✓ badge and its name in bold."""

    ACCENT = QtGui.QColor(21, 101, 192)
    CHOSEN = QtGui.QColor(214, 232, 255)
    HOVER = QtGui.QColor(238, 245, 255)

    def __init__(self, cell: QtCore.QSize, parent=None):
        super().__init__(parent)
        self.cell = cell  # (the gallery's grid: each tile fills its cell, the frame around the name too)

    def sizeHint(self, option, index) -> QtCore.QSize:  # noqa: N802 (Qt name)
        return self.cell - QtCore.QSize(4, 4)

    def paint(self, painter, option, index) -> None:  # noqa: D102 (Qt's)
        chosen = bool(option.state & QtWidgets.QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QtWidgets.QStyle.StateFlag.State_MouseOver)
        tile = QtCore.QRectF(option.rect).adjusted(2, 2, -2, -2)
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if chosen or hover:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(self.CHOSEN if chosen else self.HOVER)
            painter.drawRoundedRect(tile, 6, 6)
        painter.restore()
        plain = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(plain, index)
        flags = QtWidgets.QStyle.StateFlag
        plain.state = plain.state & ~flags.State_Selected & ~flags.State_HasFocus & ~flags.State_MouseOver
        plain.backgroundBrush = QtGui.QBrush(QtCore.Qt.BrushStyle.NoBrush)
        if chosen:
            plain.font.setBold(True)
            plain.palette.setColor(QtGui.QPalette.ColorRole.Text, self.ACCENT)
        style = option.widget.style() if option.widget is not None else QtWidgets.QApplication.style()
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, plain, painter, option.widget)
        if chosen:
            painter.save()
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            painter.setPen(QtGui.QPen(self.ACCENT, 3))
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(tile.adjusted(1, 1, -1, -1), 6, 6)
            badge = QtCore.QRectF(tile.right() - 20, tile.top() + 3, 17, 17)
            painter.setPen(QtGui.QPen(QtGui.QColor("white"), 1.5))
            painter.setBrush(self.ACCENT)
            painter.drawEllipse(badge)
            painter.setPen(QtGui.QPen(QtGui.QColor("white"), 2.2, QtCore.Qt.PenStyle.SolidLine,
                                      QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
            c = badge.center()
            painter.drawPolyline(QtGui.QPolygonF([c + QtCore.QPointF(-4.5, 0.5), c + QtCore.QPointF(-1.5, 3.5),
                                                  c + QtCore.QPointF(4.5, -3.5)]))
            painter.restore()


class ScaleBarDialog(QtWidgets.QDialog):
    """Edit Scale Bar: the outer arrows put the bar in a corner, the circle in the centre,
    the inner arrows move it one step; its length as a % of the image width or as a length; its
    colour; its **design** (user's wish): a gallery of designs (:data:`DESIGNS`, pictures of each; the one chosen framed
    in blue) and their parts one by one — bar, label, thickness, text size, font (any of the computer), bold, italic,
    box and its opacity, outline —; *Set as default for new images* keeps the design for the scale bar of the images
    opened next.  A bar in a corner stays in it when its design changes.  The map follows each change; Cancel puts the
    bar back."""

    ICON = QtCore.QSize(132, 60)
    TILE = QtCore.QSize(148, 88)
    COLUMNS = 4

    def __init__(self, settings: ScaleBarSettings, width: float, unit: str, preview, apply=None, parent=None):
        """``preview(settings)`` -> QImage of the image with the bar; ``apply(settings)``: shows it on the map."""
        super().__init__(parent)
        self.setWindowTitle("Edit Scale Bar")
        self.settings = settings.copy()
        self.original = settings.copy()
        self.width_units, self.unit = width, unit
        self._preview, self._apply = preview, apply
        self._busy = False

        self.picture = QtWidgets.QLabel()
        self.picture.setFixedSize(230, 230)
        self.picture.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.picture.setStyleSheet("border: 1px solid #888;")
        pad = QtWidgets.QGridLayout()
        pad.setSpacing(6)
        self.buttons: dict[str, QtWidgets.QToolButton] = {}
        places = {(0, 0): "top-left", (0, 4): "top-right", (4, 0): "bottom-left", (4, 4): "bottom-right",
                  (1, 1): "up-left", (1, 2): "up", (1, 3): "up-right", (2, 1): "left", (2, 2): "centre",
                  (2, 3): "right", (3, 1): "down-left", (3, 2): "down", (3, 3): "down-right"}
        corner_arrows = {"top-left": "up-left", "top-right": "up-right", "bottom-left": "down-left",
                         "bottom-right": "down-right"}
        for (row, column), where in places.items():
            button = QtWidgets.QToolButton()
            button.setIcon(_arrow_icon(corner_arrows.get(where, where)))
            button.setIconSize(QtCore.QSize(28, 22))
            button.setAutoRaise(True)
            tip = (f"Put the bar in the {where.replace('-', ' ')} corner" if where in corner_arrows else
                   "Put the bar in the centre" if where == "centre" else f"Move the bar {where.replace('-', ' and ')}")
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False, w=where: self.place(w))
            pad.addWidget(button, row, column)
            self.buttons[where] = button
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.picture)
        left.addLayout(pad)
        left.addStretch(1)

        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_ok.setDefault(True)
        self.btn_cancel = QtWidgets.QPushButton("Cancel")
        self.chk_show = QtWidgets.QCheckBox("Show scale bar")
        self.chk_default = QtWidgets.QCheckBox("Use default color")
        self.chk_default.setToolTip("White")
        self.btn_colour = ColourButton(self.settings.colour, "Scale bar colour")
        self.combo_measure = QtWidgets.QComboBox()
        for key, label in MEASURES.items():
            self.combo_measure.addItem(label if key == "percent" else f"{label} ({unit})", key)
        self.combo_measure.setToolTip("The length of the bar as a share of the image width, or as a length")
        self.label_size = QtWidgets.QLabel()
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setDecimals(3)
        self.spin_size.setKeyboardTracking(False)
        right = QtWidgets.QVBoxLayout()
        right.addWidget(self.btn_ok)
        right.addWidget(self.btn_cancel)
        right.addSpacing(16)
        right.addWidget(self.chk_show)
        right.addWidget(self.chk_default)
        right.addSpacing(10)
        right.addWidget(QtWidgets.QLabel("Change color"))
        right.addWidget(self.btn_colour)
        right.addSpacing(10)
        right.addWidget(QtWidgets.QLabel("Scale measures :"))
        right.addWidget(self.combo_measure)
        size_row = QtWidgets.QHBoxLayout()
        size_row.addWidget(self.label_size)
        size_row.addWidget(self.spin_size)
        right.addLayout(size_row)
        right.addStretch(1)

        # the design: the gallery, then its parts one by one
        self.gallery = QtWidgets.QListWidget()
        self.gallery.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.gallery.setMovement(QtWidgets.QListView.Movement.Static)
        self.gallery.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.gallery.setWrapping(True)
        self.gallery.setWordWrap(True)
        self.gallery.setIconSize(self.ICON)
        self.gallery.setGridSize(self.TILE)
        self.gallery.setMouseTracking(True)  # (the tile under the mouse lit)
        self.gallery.setItemDelegate(_DesignTile(self.TILE, self.gallery))
        self.gallery.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        for policy in (self.gallery.setHorizontalScrollBarPolicy, self.gallery.setVerticalScrollBarPolicy):
            policy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # (sized to show every design: no scroll bar)
        rows = -(-len(DESIGNS) // self.COLUMNS)
        frame = 2 * self.gallery.frameWidth()
        self.gallery.setFixedSize(self.COLUMNS * self.TILE.width() + frame + 6, rows * self.TILE.height() + frame + 6)
        for key, (name, tip, _design) in DESIGNS.items():
            item = QtWidgets.QListWidgetItem(name)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
            item.setToolTip(f"<b>{name}</b><br>{tip}")
            item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
            self.gallery.addItem(item)
        self.combo_style = QtWidgets.QComboBox()
        for key, text in STYLES.items():
            self.combo_style.addItem(text, key)
        self.combo_label = QtWidgets.QComboBox()
        for key, text in LABELS.items():
            self.combo_label.addItem(text, key)
        self.combo_label.setToolTip("Where the length of the bar is written (None: give it in the figure caption)")
        self.spin_thickness = QtWidgets.QDoubleSpinBox()
        self.spin_thickness.setRange(0.25, 10.0)
        self.spin_thickness.setSingleStep(0.25)
        self.spin_thickness.setDecimals(2)
        self.spin_thickness.setPrefix("× ")
        self.spin_thickness.setToolTip("The thickness of the bar, × the program's (0.5 % of the image height)")
        self.spin_text = QtWidgets.QDoubleSpinBox()
        self.spin_text.setRange(0.25, 5.0)
        self.spin_text.setSingleStep(0.1)
        self.spin_text.setDecimals(2)
        self.spin_text.setPrefix("× ")
        self.spin_text.setToolTip("The size of the text, × the program's (6.5 % of the image height)")
        self.combo_font = QtWidgets.QFontComboBox()
        self.combo_font.setFontFilters(QtWidgets.QFontComboBox.FontFilter.ScalableFonts)
        self.combo_font.setMaxVisibleItems(16)
        self.combo_font.setToolTip("Any font of the computer, each shown in its own letters.  Journals often ask for a "
                                   "sans-serif font in figures (Arial, Helvetica)")
        self.chk_bold = QtWidgets.QCheckBox("Bold")
        self.chk_italic = QtWidgets.QCheckBox("Italic")
        self.chk_box = QtWidgets.QCheckBox("Background box")
        self.chk_box.setToolTip("Bar and length on a box of the contrasting colour (black under a light bar): "
                                "readable on any image")
        self.spin_opacity = QtWidgets.QSpinBox()
        self.spin_opacity.setRange(5, 100)
        self.spin_opacity.setSingleStep(5)
        self.spin_opacity.setSuffix(" %")
        self.spin_opacity.setToolTip("How solid the box is: 100 % hides the image under it")
        self.chk_outline = QtWidgets.QCheckBox("Outline")
        self.chk_outline.setToolTip("Bar and length edged in the contrasting colour: readable on bright and dark "
                                    "parts of the image alike")
        self.btn_set_default = QtWidgets.QPushButton("Set as default for new images")
        self.btn_set_default.setToolTip("The scale bar of the images opened from now on gets this design")
        self.btn_clear_default = QtWidgets.QPushButton("Program default")
        self.btn_clear_default.setToolTip("New images get the program's design again (a line, its length above)")
        details = QtWidgets.QGridLayout()
        details.addWidget(QtWidgets.QLabel("Bar:"), 0, 0)
        details.addWidget(self.combo_style, 0, 1)
        details.addWidget(QtWidgets.QLabel("Label:"), 0, 2)
        details.addWidget(self.combo_label, 0, 3)
        details.addWidget(QtWidgets.QLabel("Thickness:"), 1, 0)
        details.addWidget(self.spin_thickness, 1, 1)
        details.addWidget(QtWidgets.QLabel("Text size:"), 1, 2)
        details.addWidget(self.spin_text, 1, 3)
        details.addWidget(QtWidgets.QLabel("Font:"), 2, 0)
        details.addWidget(self.combo_font, 2, 1)
        looks = QtWidgets.QHBoxLayout()
        looks.addWidget(self.chk_bold)
        looks.addWidget(self.chk_italic)
        looks.addWidget(self.chk_outline)
        looks.addStretch(1)
        details.addLayout(looks, 2, 2, 1, 2)
        details.addWidget(self.chk_box, 3, 0, 1, 2)
        details.addWidget(QtWidgets.QLabel("Box opacity:"), 3, 2)
        details.addWidget(self.spin_opacity, 3, 3)
        details.setColumnStretch(1, 1)
        details.setColumnStretch(3, 1)
        defaults = QtWidgets.QHBoxLayout()
        defaults.addWidget(self.btn_set_default)
        defaults.addWidget(self.btn_clear_default)
        self.label_default = QtWidgets.QLabel()
        self.label_default.setStyleSheet("color: #555;")
        design_box = QtWidgets.QGroupBox("Design")
        design_layout = QtWidgets.QVBoxLayout(design_box)
        design_layout.addWidget(self.gallery)
        design_layout.addLayout(details)
        design_layout.addLayout(defaults)
        design_layout.addWidget(self.label_default)
        design_layout.addStretch(1)

        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addWidget(design_box)
        layout.addLayout(right)

        self.chk_show.toggled.connect(self._changed)
        self.chk_default.toggled.connect(self._changed)
        self.btn_colour.colour_changed.connect(self._changed)
        self.combo_measure.currentIndexChanged.connect(self._measure_changed)
        self.spin_size.valueChanged.connect(self._changed)
        self.gallery.itemClicked.connect(lambda item: self.choose_design(item.data(QtCore.Qt.ItemDataRole.UserRole)))
        for combo in (self.combo_style, self.combo_label):
            combo.currentIndexChanged.connect(self._design_changed)
        for spin in (self.spin_thickness, self.spin_text, self.spin_opacity):
            spin.valueChanged.connect(self._design_changed)
        for check in (self.chk_bold, self.chk_italic, self.chk_box, self.chk_outline):
            check.toggled.connect(self._design_changed)
        self.combo_font.currentFontChanged.connect(self._font_changed)
        self.btn_set_default.clicked.connect(self.set_as_default)
        self.btn_clear_default.clicked.connect(self.clear_default)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self._load()

    def _factor(self) -> float:
        """Display factor of lengths (e.g. 1e-9: nm)."""
        return prefixed_unit(self.width_units, self.unit)[0] if self.unit else 1.0

    def _load(self) -> None:
        self._busy = True
        s = self.settings
        self.chk_show.setChecked(s.show)
        self.chk_default.setChecked(s.default_colour)
        self.btn_colour.set_colour(s.colour)
        self.combo_measure.setCurrentIndex(max(0, self.combo_measure.findData(s.measure)))
        self._size_box()
        self._load_design()
        self._busy = False
        self._gallery_pictures()
        self._show_default()
        self._refresh()

    def _load_design(self) -> None:
        """The design's parts shown, and its picture chosen in the gallery (none: a design of its own)."""
        busy, self._busy = self._busy, True
        s = self.settings
        self.combo_style.setCurrentIndex(max(0, self.combo_style.findData(s.style)))
        self.combo_label.setCurrentIndex(max(0, self.combo_label.findData(s.label)))
        self.spin_thickness.setValue(s.thickness)
        self.spin_text.setValue(s.text_size)
        self.combo_font.blockSignals(True)  # (a font missing here would come back as another: the design's kept)
        self.combo_font.setCurrentFont(QtGui.QFont(s.font))
        self.combo_font.blockSignals(False)
        self.chk_bold.setChecked(s.bold)
        self.chk_italic.setChecked(s.italic)
        self.chk_box.setChecked(s.box)
        self.spin_opacity.setValue(round(100 * s.box_opacity))
        self.chk_outline.setChecked(s.outline)
        key = s.design_key()
        self.gallery.clearSelection()
        for row in range(self.gallery.count()):
            item = self.gallery.item(row)
            if item.data(QtCore.Qt.ItemDataRole.UserRole) == key:
                item.setSelected(True)
                self.gallery.setCurrentItem(item)
        self._busy = busy

    def chosen_design(self) -> str:
        """The key of the design chosen in the gallery ("": a design of its own)."""
        items = self.gallery.selectedItems()
        return items[0].data(QtCore.Qt.ItemDataRole.UserRole) if items else ""

    def _gallery_pictures(self) -> None:
        """The gallery's pictures, in the bar's colour."""
        colour = self.settings.drawn_colour()
        for row in range(self.gallery.count()):
            item = self.gallery.item(row)
            design = DESIGNS[item.data(QtCore.Qt.ItemDataRole.UserRole)][2]
            picture = design_picture(design, colour, self.ICON)
            icon = QtGui.QIcon(picture)
            icon.addPixmap(picture, QtGui.QIcon.Mode.Selected)  # (chosen: the picture as it is, not tinted)
            item.setIcon(icon)

    def _size_box(self) -> None:
        if self.combo_measure.currentData() == "percent":
            self.label_size.setText("X axis % :")
            self.spin_size.setRange(0.5, 100.0)
            self.spin_size.setValue(self.settings.percent)
        else:
            _factor, shown = prefixed_unit(self.width_units, self.unit) if self.unit else (1.0, "")
            self.label_size.setText(f"X axis ({shown}) :" if shown else "X axis :")
            factor = self._factor()
            self.spin_size.setRange(self.width_units / factor * 0.005, self.width_units / factor)
            self.spin_size.setValue(self.settings.bar_length(self.width_units) / factor)

    def _measure_changed(self, *_args) -> None:
        if self._busy:
            return
        length = self.settings.bar_length(self.width_units)  # the same bar, measured the other way
        self.settings.measure = self.combo_measure.currentData()
        self.settings.length = length
        self.settings.percent = length / self.width_units * 100.0 if self.width_units else 20.0
        self._busy = True
        self._size_box()
        self._busy = False
        self._refresh()

    def _changed(self, *_args) -> None:
        if self._busy:
            return
        s = self.settings
        colour = s.drawn_colour()
        s.show = self.chk_show.isChecked()
        s.default_colour = self.chk_default.isChecked()
        s.colour = self.btn_colour.colour
        if self.combo_measure.currentData() == "percent":
            s.percent = self.spin_size.value()
        else:
            s.length = self.spin_size.value() * self._factor()
        if s.drawn_colour() != colour:
            self._gallery_pictures()
        self._refresh()

    # -- the design -------------------------------------------------------------------------
    def _with_design(self, design: dict) -> None:
        """``design`` on the bar; a bar in a corner (or the centre) stays there (its label or box may reach further)."""
        corner = self.settings.corner(self.width_units)
        self.settings.set_design(design)
        if corner:
            self.settings.placed(corner, self.width_units)
        self._load_design()
        self._refresh()

    def choose_design(self, key: str) -> None:
        """A design of the gallery (:data:`DESIGNS`)."""
        if key in DESIGNS:
            self._with_design(DESIGNS[key][2])

    def _design_changed(self, *_args) -> None:
        if self._busy:
            return
        self._with_design({"style": self.combo_style.currentData(), "label": self.combo_label.currentData(),
                           "thickness": self.spin_thickness.value(), "text_size": self.spin_text.value(),
                           "bold": self.chk_bold.isChecked(), "italic": self.chk_italic.isChecked(),
                           "box": self.chk_box.isChecked(), "box_opacity": self.spin_opacity.value() / 100,
                           "outline": self.chk_outline.isChecked()})

    def _font_changed(self, font: QtGui.QFont) -> None:
        if not self._busy:
            self._with_design({"font": font.family()})

    def set_as_default(self) -> None:
        """Keep the design for the scale bar of new images."""
        save_default_design(self.settings)
        self._show_default()

    def clear_default(self) -> None:
        """New images: the program's design again."""
        save_default_design(None)
        self._show_default()

    def _show_default(self) -> None:
        design = saved_design()
        self.btn_clear_default.setEnabled(design is not None)
        if design is None:
            self.label_default.setText("New images: the program's design (Line)")
            return
        kept = ScaleBarSettings()
        kept.set_design(design)
        key = kept.design_key()
        self.label_default.setText(f"New images: {DESIGNS[key][0] if key else 'a design of its own'}")

    def place(self, where: str) -> None:
        """A corner, the centre, or one step (the arrow buttons)."""
        self.settings.placed(where, self.width_units)
        self._refresh()

    def _refresh(self) -> None:
        self.btn_colour.setEnabled(not self.settings.default_colour)
        for button in self.buttons.values():
            button.setEnabled(self.settings.show)
        labelled = self.settings.label != "none"
        for widget in (self.spin_text, self.combo_font, self.chk_bold, self.chk_italic):
            widget.setEnabled(labelled)
        self.spin_opacity.setEnabled(self.settings.box)
        if self._apply is not None:
            self._apply(self.settings.copy())
        picture = self._preview(self.settings.copy())
        if picture is not None and not picture.isNull():
            self.picture.setPixmap(QtGui.QPixmap.fromImage(picture).scaled(
                self.picture.size() - QtCore.QSize(4, 4), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation))

    def reject(self) -> None:
        if self._apply is not None:  # Cancel: the bar as before
            self._apply(self.original.copy())
        super().reject()
