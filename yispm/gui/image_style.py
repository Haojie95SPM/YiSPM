# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image drawn settings (Process ▸ Image drawn settings, the Image tool bar): the look of a map, for figures, as the
Curve drawn settings of graphs (:mod:`.curve_style`) — for each of the four axes (bottom and top: X, left and right:
Y) whether it is shown, its title (or none), its numbers (or none), the numbered ticks (how many, or at the
multiples of a spacing), whether the two ends are numbered, the decimals and the angle of the numbers, how many small
ticks between the numbered ones, and the side of its ticks (outside, inside, both, none); a log10 scale of X and of
Y; the widths of the axis lines and of the ticks, their length; the colours of the lines and ticks, numbers and
titles, and of the background around and behind the map (user's wish: e.g. dark; the lines, numbers and titles left
on Auto turn light on a dark background, :meth:`ImageDrawStyle.shown_colours`); the font of the numbers, titles and texts, the size of the numbers and of the titles, bold or italic titles,
and how the unit follows the title ("X (nm)", "X [nm]", "X / nm"); the texts written on the map (Insert texts,
the Image tool bar); and the size of the image alone (Image size, in px or cm: the window fitted to it) — kept with
the window (:meth:`.data_windows.ImagePlot.view_state`) and shown in its copies.  The
defaults: the map as it always was (the top and right axes plain lines framing it).  The look can be saved in a file
(:func:`write_style`, :func:`read_style`) and kept for new maps (:func:`saved_default`).

* :class:`AxisLook`, :class:`ImageText`, :class:`ImageDrawStyle` - the settings
* :class:`TextOnImage` - a text written on the map: dragged with the mouse, Delete removes it, a double click changes it
* :func:`paint_text` - such a text painted on a picture of the map (its copies); :func:`text_html` - its subscripts
  and superscripts
* :func:`log_resample` - a map on a log10 scale: its pixels spread evenly over the logarithm of the axis
* :class:`ImageDrawSettingsDialog` - the window of the axes (the map follows each change; Cancel puts it back)
* :class:`ImageTextsDialog` - Insert texts: the texts written on the map (the same)
"""

from __future__ import annotations

import dataclasses
import html
import json
import math
import re
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import parse_quantity
from . import graph_colours, portable
from .clipboard import HIDDEN_IN_COPIES
from .colour_bar import TICK_LENGTH
from .math_text import DOLLAR, math_parts, tex_html
from .representation import colour_dialog
from .text_format import letter_buttons

SIDES = ("bottom", "left", "top", "right")
MAX_TICKS = 21   # numbered ticks along an axis
MAX_MINOR = 9    # small ticks between two numbered ones
MAX_DECIMALS = 8
LOG_PIXELS = (256, 4096)  # pixels along an axis on a log10 scale: at least, at most (4 per pixel of the map)
# where the ticks point from the axis line: away from the image, into it, across the line, or no ticks
TICK_DIRECTIONS = {"out": "Outside", "in": "Inside", "both": "Both sides", "none": "None"}
ANGLES = (0, 90, 180, 270)  # the numbers turned by (degrees, anticlockwise)
UNIT_STYLES = {"()": "X (nm)", "[]": "X [nm]", "/": "X / nm"}  # how the unit follows the title
DIRECTION_OF = {"bottom": "x", "top": "x", "left": "y", "right": "y"}
STYLE_FILTER = "Image drawn settings (*.yiimagestyle)"
STYLE_KEY = "image drawn settings"  # (the entry of a file of settings, write_style)
DEFAULT_KEY = "images/default_style"  # QSettings: the look of new maps (Set as default for new maps)
CHOSEN_COLOUR = QtGui.QColor(0, 160, 255)  # the frame of the text chosen on the map (not in copies)
SCREEN_DPI = 96.0  # pixels per inch of the maps on screen and as copied and saved (as the graphs')
SIZE_UNITS = {"px": 1.0, "cm": SCREEN_DPI / 2.54}  # Image size: pixels per unit
SIZE_LIMITS = {"px": (16.0, 20000.0), "cm": (0.5, 500.0)}  # Image size: the smallest and largest width or height
# (in a text escaped: its <sub>, </sup>...; <b>, <i>, <u> too — the labels of the Text generator)
_SCRIPT_TAG = re.compile(r"&lt;(/?)(sub|sup|b|i|u)&gt;", re.IGNORECASE)


@dataclasses.dataclass
class AxisLook:
    """One axis of a map: the bottom or top one (X), the left or right one (Y)."""

    title: str | None = None  # None: the window's own (e.g. "X"); the unit is added and follows the numbers
    show_title: bool = True   # the title written along the axis (without it the numbers keep their unit's prefix)
    show_numbers: bool = True  # the numbers of the ticks
    ticks: int = 0            # numbered ticks evenly spaced from end to end (both ends included); 0: automatic
    minor: int = 0            # small ticks between two numbered ones
    log: bool = False         # log10 scale of X / Y (an axis whose values are all above 0): the bottom / left one's
    tick_direction: str = "out"  # "out" (away from the image), "in", "both" or "none" (TICK_DIRECTIONS)
    step: float = 0.0         # numbered ticks at the multiples of this (axis units, e.g. 2e-9 m); 0: as ``ticks``
    number_ends: bool = True  # the two ends numbered too (e.g. 25.52 nm), the round values close to them left out
    decimals: int = -1        # digits after the decimal point of the numbers; -1: automatic
    angle: int = 0            # the numbers turned by (ANGLES)


def frame_look() -> AxisLook:
    """The top or right axis as it always was: a plain line framing the image."""
    return AxisLook(show_title=False, show_numbers=False, tick_direction="none")


def _colour(value) -> tuple[int, int, int] | None:
    return tuple(int(v) for v in value)[:3] if value is not None else None


WHITE = (255, 255, 255)          # the program's background of maps
LIGHT_ON_DARK = (235, 235, 235)  # the program's (Auto) lines, numbers and titles on a dark background


def is_dark(colour) -> bool:
    """``colour`` (r, g, b; None: the program's white) is dark — light lines and texts are read on it: its luminance
    (as the eye weighs red, green and blue) below half."""
    if colour is None:
        return False
    r, g, b = colour
    return 0.299 * r + 0.587 * g + 0.114 * b < 128


@dataclasses.dataclass
class ImageText:
    """A text written on the map, its top left corner at a fraction of the image from its left and top edges (it
    stays at its place on the image when the window is resized or zoomed).  ``text`` as typed, but the characters
    between <sub> and </sub> a subscript, between <sup> and </sup> a superscript (:func:`text_html`)."""

    text: str = "Text"
    x: float = 0.05
    y: float = 0.05
    size: float = 14.0                                # pt
    colour: tuple[int, int, int] = (255, 255, 255)
    bold: bool = False
    italic: bool = False
    underline: bool = False

    @classmethod
    def from_dict(cls, values: dict) -> "ImageText":
        names = {field.name for field in dataclasses.fields(cls)}
        text = cls(**{key: value for key, value in values.items() if key in names})
        text.text, text.x, text.y, text.size = str(text.text), float(text.x), float(text.y), float(text.size)
        text.colour = tuple(int(v) for v in text.colour)[:3]
        text.bold, text.italic, text.underline = bool(text.bold), bool(text.italic), bool(text.underline)
        return text


CONTOUR_STYLES = {"solid": "Solid", "dash": "Dashed", "dot": "Dotted"}


@dataclasses.dataclass
class ContourLook:
    """The contour lines drawn on a map (Contour lines; user's wish): shown or not, their levels — ``count`` evenly
    spaced between the lowest and highest values, every ``step`` from ``start``, or the ``levels`` given (data units,
    SI) —, colour, width, line style and a smoothing of the map first (``smooth`` pixels, Gaussian)."""

    show: bool = False
    mode: str = "count"
    count: int = 5
    start: float = 0.0
    step: float = 0.0
    levels: list[float] = dataclasses.field(default_factory=list)
    colour: tuple[int, int, int] = (255, 255, 255)
    width: float = 1.0
    style: str = "solid"
    smooth: float = 0.0

    @classmethod
    def from_dict(cls, values: dict) -> "ContourLook":
        names = {field.name for field in dataclasses.fields(cls)}
        try:
            look = cls(**{key: value for key, value in (values or {}).items() if key in names})
            look.show, look.count = bool(look.show), max(1, min(int(look.count), 100))
            look.start, look.step = float(look.start), max(0.0, float(look.step))
            look.levels = [float(v) for v in look.levels if math.isfinite(float(v))]
            look.colour = tuple(int(v) for v in look.colour)[:3]
            look.width, look.smooth = max(0.1, float(look.width)), max(0.0, float(look.smooth))
            look.mode = look.mode if look.mode in ("count", "step", "list") else "count"
            look.style = look.style if look.style in CONTOUR_STYLES else "solid"
        except (TypeError, ValueError):
            look = cls()
        return look


def contour_segments_of(data: np.ndarray, look: ContourLook) -> list[tuple[float, np.ndarray]]:
    """(level, segments (n × 4: row, column of both ends)) of the contour lines of a map with ``look``."""
    from ..processing.contours import contour_levels, contour_segments

    values = np.asarray(data, dtype=float)
    if look.smooth > 0:
        from scipy import ndimage

        finite = np.isfinite(values)
        if finite.any():
            filled = np.where(finite, values, float(np.nanmean(values)))
            values = np.where(finite, ndimage.gaussian_filter(filled, look.smooth), np.nan)
    levels = contour_levels(values, look.mode, look.count, look.start, look.step, look.levels)
    return [(level, contour_segments(values, level)) for level in levels]


def contour_pen(look: ContourLook, scale: float = 1.0) -> QtGui.QPen:
    pen = QtGui.QPen(QtGui.QColor(*look.colour), look.width * scale)
    pen.setStyle({"dash": QtCore.Qt.PenStyle.DashLine, "dot": QtCore.Qt.PenStyle.DotLine}.get(
        look.style, QtCore.Qt.PenStyle.SolidLine))
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    return pen


def _sides() -> dict[str, bool]:
    return {side: True for side in SIDES}


def _image_size(value) -> tuple[float, float, str] | None:
    """An Image size as kept — (width, height, "px" or "cm") —, or None (none, or not one)."""
    try:
        width, height, unit = float(value[0]), float(value[1]), str(value[2])
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    if unit not in SIZE_UNITS or not all(math.isfinite(v) and v > 0 for v in (width, height)):
        return None
    return width, height, unit


def size_in_pixels(size: tuple[float, float, str] | None) -> tuple[float, float] | None:
    """An Image size (width, height, unit) in screen pixels (1 cm = 37.8 px, as copied and saved); None: none."""
    if size is None:
        return None
    width, height, unit = size
    return width * SIZE_UNITS[unit], height * SIZE_UNITS[unit]


@dataclasses.dataclass
class ImageDrawStyle:
    """The look of a map: its four axes — ``x`` the bottom one, ``y`` the left one (they carry the ticks, numbers
    and titles at first), ``top`` and ``right`` (plain lines framing the image at first) —, the texts written on
    it and the size of the image itself (``image_size``: width, height and "px" or "cm"; None: as the window
    gives it)."""

    x: AxisLook = dataclasses.field(default_factory=AxisLook)
    y: AxisLook = dataclasses.field(default_factory=AxisLook)
    top: AxisLook = dataclasses.field(default_factory=frame_look)
    right: AxisLook = dataclasses.field(default_factory=frame_look)
    shown: dict[str, bool] = dataclasses.field(default_factory=_sides)
    line_width: float = 1.0  # px: the axis lines
    tick_width: float = 1.0  # px: the ticks
    tick_length: int = TICK_LENGTH  # px: the numbered ticks (the small ones: shorter)
    font_family: str = ""        # of the numbers, titles and texts (and of the colour bar); "": the program's font
    font_size: float = 0.0       # pt of the numbers (and of the titles, unless title_size); 0: the program's
    texts: list[ImageText] = dataclasses.field(default_factory=list)
    title_size: float = 0.0      # pt of the titles; 0: as the numbers
    bold_titles: bool = False
    italic_titles: bool = False
    unit_style: str = "()"       # how the unit follows the title (UNIT_STYLES)
    line_colour: tuple[int, int, int] | None = None    # the axis lines and ticks; None: the program's (black)
    number_colour: tuple[int, int, int] | None = None  # the numbers; None: the program's
    title_colour: tuple[int, int, int] | None = None   # the titles; None: the program's
    # around and behind the map — its margins, axes and colour bar (user's wish); None: the program's (white)
    background: tuple[int, int, int] | None = None
    image_size: tuple[float, float, str] | None = None  # the image alone (no axes): width, height, "px" / "cm"
    contours: ContourLook = dataclasses.field(default_factory=ContourLook)  # the contour lines (Contour lines)

    def axis(self, side: str) -> AxisLook:
        """The look of the axis ``side`` ("bottom", "left", "top", "right")."""
        return {"bottom": self.x, "left": self.y, "top": self.top, "right": self.right}[side]

    def shown_colours(self, palette: "graph_colours.GraphColours | None" = None) -> tuple[tuple[int, int, int], ...]:
        """The colours as drawn — of the background, the axis lines and ticks, the numbers and the titles: each one's
        own, else (Auto) the program's in ``palette`` (default: those in use, View ▸ Theme ▸ Graph Colours); with a
        background of its own, the lines, numbers and titles on Auto contrast with it — black on a light one,
        :data:`LIGHT_ON_DARK` on a dark one (they stay readable when only the background is changed)."""
        palette = palette or graph_colours.current()
        if self.background is not None:
            background = tuple(self.background)
            auto = LIGHT_ON_DARK if is_dark(self.background) else (0, 0, 0)
            autos = (auto, auto, auto)
        else:
            background = palette.background
            autos = (palette.lines, palette.numbers, palette.titles)
        own = (self.line_colour, self.number_colour, self.title_colour)
        return (background, *(tuple(o) if o is not None else a for o, a in zip(own, autos)))

    def look_only(self) -> "ImageDrawStyle":
        """The look without what belongs to this map — its titles, log10 scales, texts and image size —, for other
        maps (a file of settings, the default of new maps)."""
        return self.given_to(ImageDrawStyle())

    def given_to(self, own: "ImageDrawStyle") -> "ImageDrawStyle":
        """This look with the titles, log10 scales, texts and image size of another map (``own``: its settings)."""
        look = self.copy()
        for side in SIDES:
            look.axis(side).title = own.axis(side).title
            look.axis(side).log = own.axis(side).log
        look.texts = [ImageText.from_dict(dataclasses.asdict(text)) for text in own.texts]
        look.image_size = own.image_size
        look.contours = ContourLook.from_dict(dataclasses.asdict(own.contours))  # (levels of its own data)
        return look

    def journal(self) -> None:
        """The usual look of published figures: black on white, Arial, numbers 9 pt and titles 10 pt, round numbers
        only (not the odd values of the ends), a small tick between numbered ones, ticks outside on the bottom and left
        axes, the top and right ones plain lines framing the image (the titles, log10 scales and texts kept)."""
        self.line_colour = self.number_colour = self.title_colour = (0, 0, 0)
        self.background = WHITE
        self.font_family, self.font_size, self.title_size = "Arial", 9.0, 10.0
        self.bold_titles = self.italic_titles = False
        self.line_width = self.tick_width = 1.0
        self.tick_length = TICK_LENGTH
        self.shown = _sides()
        for side in SIDES:
            look = self.axis(side)
            numbered = side in ("bottom", "left")
            look.show_title = look.show_numbers = numbered
            look.tick_direction = "out" if numbered else "none"
            look.ticks, look.step, look.minor, look.number_ends, look.decimals, look.angle = 0, 0.0, 1, False, -1, 0

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, values: dict) -> "ImageDrawStyle":
        values = values or {}
        names = {field.name for field in dataclasses.fields(AxisLook)}
        style = cls()
        # (kept before the axes had their own ticks: one side for the bottom and left ones, the top and right ones
        # with the same ticks or none)
        former = values.get("tick_direction") if values.get("tick_direction") in TICK_DIRECTIONS else "out"
        for key in ("x", "y", "top", "right"):
            given = values.get(key)
            given = {k: v for k, v in given.items() if k in names} if isinstance(given, dict) else None
            if key in ("x", "y"):
                look = AxisLook(**{"tick_direction": former, **(given or {})})
            elif given is not None:
                look = dataclasses.replace(frame_look(), **given)
                look.log = False  # (X / Y: the bottom / left axis's)
            elif values.get("mirror_ticks"):
                source = style.x if key == "top" else style.y
                look = dataclasses.replace(frame_look(), ticks=source.ticks, minor=source.minor,
                                           tick_direction=source.tick_direction)
            else:
                continue
            if look.tick_direction not in TICK_DIRECTIONS:
                look.tick_direction = "out"
            look.step = max(0.0, float(look.step)) if math.isfinite(float(look.step)) else 0.0
            look.decimals = min(max(-1, int(look.decimals)), MAX_DECIMALS)
            look.angle = int(look.angle) if int(look.angle) in ANGLES else 0
            look.number_ends = bool(look.number_ends)
            setattr(style, key, look)
        if isinstance(values.get("shown"), dict):
            style.shown = {side: bool(values["shown"].get(side, True)) for side in SIDES}
        if isinstance(values.get("contours"), dict):
            style.contours = ContourLook.from_dict(values["contours"])
        for name in ("line_width", "tick_width", "font_size", "title_size"):
            if name in values:
                setattr(style, name, float(values[name]))
        if "tick_length" in values:
            style.tick_length = int(round(float(values["tick_length"])))
        style.font_family = str(values.get("font_family") or "")
        style.bold_titles, style.italic_titles = bool(values.get("bold_titles")), bool(values.get("italic_titles"))
        if values.get("unit_style") in UNIT_STYLES:
            style.unit_style = values["unit_style"]
        for name in ("line_colour", "number_colour", "title_colour", "background"):
            setattr(style, name, _colour(values.get(name)))
        style.texts = [ImageText.from_dict(text) for text in values.get("texts") or [] if isinstance(text, dict)]
        style.image_size = _image_size(values.get("image_size"))
        return style

    def copy(self) -> "ImageDrawStyle":
        return ImageDrawStyle.from_dict(self.to_dict())


def saved_default() -> ImageDrawStyle | None:
    """The look saved for new maps (*Set as default for new maps*), None if none."""
    text = QtCore.QSettings().value(DEFAULT_KEY, "")
    try:
        return ImageDrawStyle.from_dict(json.loads(text)) if text else None
    except (ValueError, TypeError):
        return None


def save_default(style: ImageDrawStyle | None) -> None:
    """Keep the look of ``style`` (:meth:`ImageDrawStyle.look_only`) for new maps (None: the program's look again)."""
    settings = QtCore.QSettings()
    if style is None:
        settings.remove(DEFAULT_KEY)
    else:
        settings.setValue(DEFAULT_KEY, json.dumps(style.look_only().to_dict()))


def write_style(path: str | Path, style: ImageDrawStyle) -> Path:
    """Save the look of ``style`` (:meth:`ImageDrawStyle.look_only`) in a file (JSON), to give it to other maps
    (*Save…*)."""
    path = Path(path)
    path.write_text(json.dumps({STYLE_KEY: style.look_only().to_dict()}, indent=1), encoding="utf-8")
    return path


def read_style(path: str | Path) -> ImageDrawStyle:
    """The look saved in a file (:func:`write_style`).  Raises ValueError."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return ImageDrawStyle.from_dict(data[STYLE_KEY])
    except (OSError, KeyError, TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Not a file of image drawn settings: {exc}") from exc


def font(family: str = "", size: float = 0.0, bold: bool = False, italic: bool = False,
         underline: bool = False) -> QtGui.QFont | None:
    """The program's font in ``family`` (""): the program's) and ``size`` pt (0: the program's); None when it is the
    program's font itself."""
    if not family and size <= 0 and not (bold or italic or underline):
        return None
    chosen = QtGui.QFont()  # (not QFont(family): 12 pt, not the program's size)
    if family:
        chosen.setFamily(family)
        if not portable.WINDOWS and not portable.installed(family):  # (Arial on Linux: a sans serif in its place)
            chosen.setStyleHint(portable.named_font(family).styleHint())
    if size > 0:
        chosen.setPointSizeF(portable.figure_pt(size))  # (as large on macOS as elsewhere: .portable)
    chosen.setBold(bold)
    chosen.setItalic(italic)
    chosen.setUnderline(underline)
    return chosen


def text_font(look: ImageText, family: str = "") -> QtGui.QFont:
    """The font of a text written on the map."""
    return font(family, look.size, look.bold, look.italic, look.underline) or QtGui.QFont()


def marked_html(text: str) -> str:
    """A text as typed (spaces, "<", "&" kept) as HTML, but the characters between <sub> and </sub> lowered (a
    subscript), those between <sup> and </sup> raised (a superscript), and <b>, <i>, <u> kept (bold, italic,
    underlined) — and LaTeX math between $ signs as printed (:mod:`.math_text`)."""
    return "".join(tex_html(part) if formula else
                   _SCRIPT_TAG.sub(lambda m: f"<{m.group(1)}{m.group(2).lower()}>",
                                   html.escape(part, quote=False).replace("$", DOLLAR))
                   for formula, part in math_parts(text))


def text_html(text: str) -> str:
    """A text written on the map as HTML (:func:`marked_html`), its lines and spaces kept."""
    return f'<span style="white-space:pre">{marked_html(text)}</span>'


def text_label(text: str) -> str:
    """A text written on the map without its <sub>, <sup>, <b>, <i>, <u> marks (e.g. Bi2Se3: its name in a list)."""
    return re.sub(r"</?(sub|sup|b|i|u)>", "", text, flags=re.IGNORECASE)


def paint_text(painter: QtGui.QPainter, point: QtCore.QPointF, look: ImageText, family: str = "",
               scale: float = 1.0) -> None:
    """A text written on the map, painted on a picture of it (its copies): its top left corner at ``point`` (painter
    units), ``scale`` times as big as on the screen (pixels of the picture per pixel of the screen)."""
    document = QtGui.QTextDocument()  # (laid out as on the screen: subscripts, superscripts)
    document.setDocumentMargin(0)
    document.setDefaultFont(text_font(look, family))
    document.setHtml(text_html(look.text))
    context = QtGui.QAbstractTextDocumentLayout.PaintContext()
    context.palette.setColor(QtGui.QPalette.ColorRole.Text, QtGui.QColor(*look.colour))
    painter.save()
    painter.translate(point)
    painter.scale(scale, scale)
    document.documentLayout().draw(painter, context)
    painter.restore()


class TextOnImage(pg.TextItem):
    """A text written on the map (:class:`ImageText`), at its place on the image (its size on the screen whatever the
    zoom): drag it with the mouse; a click chooses it (a dashed frame, left out of copies) and Delete or Backspace
    removes it; a double click changes it."""

    moved = QtCore.Signal(object)    # (this item) dropped at another place
    removed = QtCore.Signal(object)  # Delete or Backspace
    edit = QtCore.Signal(object)     # a double click

    def __init__(self, look: ImageText, family: str = ""):
        super().__init__(anchor=(0, 0))
        self.textItem.document().setDocumentMargin(0)  # (its top left corner: that of its line of letters)
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, True)
        self.setCursor(QtCore.Qt.CursorShape.SizeAllCursor)
        self.setZValue(18)  # over the map and its scale bar
        self._frame = QtWidgets.QGraphicsRectItem(self)
        pen = QtGui.QPen(CHOSEN_COLOUR, 1, QtCore.Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self._frame.setPen(pen)
        self._frame.setData(HIDDEN_IN_COPIES, True)
        self._frame.hide()
        self._grab: QtCore.QPointF | None = None
        self.look = look
        self.set_look(look, family)

    def set_look(self, look: ImageText, family: str = "") -> None:
        self.look = look
        self.setColor(QtGui.QColor(*look.colour))
        self.setHtml(text_html(look.text))
        self.setFont(text_font(look, family))
        self._frame.setRect(self.textItem.mapRectToParent(self.textItem.boundingRect()).adjusted(-3, -2, 3, 2))

    def is_chosen(self) -> bool:
        return self.scene() is not None and self.scene().focusItem() is self

    # -- mouse and keys (pyqtgraph's events) ----------------------------------
    def hoverEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        if not ev.isExit():  # (the text, not the map under it, takes the drag: the map is not moved)
            ev.acceptDrags(QtCore.Qt.MouseButton.LeftButton)
            ev.acceptClicks(QtCore.Qt.MouseButton.LeftButton)

    def mouseDragEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        if ev.button() != QtCore.Qt.MouseButton.LeftButton:
            ev.ignore()
            return
        ev.accept()
        parent = self.parentItem()
        if ev.isStart():
            self._grab = self.pos() - parent.mapFromScene(ev.buttonDownScenePos())
            self.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)
        if self._grab is None:
            return
        self.setPos(parent.mapFromScene(ev.scenePos()) + self._grab)
        if ev.isFinish():
            self._grab = None
            self.moved.emit(self)

    def mouseClickEvent(self, ev):  # noqa: N802 (pyqtgraph name)
        if ev.button() != QtCore.Qt.MouseButton.LeftButton:
            ev.ignore()
            return
        ev.accept()
        self.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)
        if ev.double():
            self.edit.emit(self)

    def focusInEvent(self, event):  # noqa: N802 (Qt name)
        super().focusInEvent(event)
        self._frame.show()

    def focusOutEvent(self, event):  # noqa: N802 (Qt name)
        super().focusOutEvent(event)
        self._frame.hide()

    def sceneEvent(self, event):  # noqa: N802 (Qt name)
        # Delete is also the main window's key for Localize acquisition: the text chosen keeps it
        if event.type() == QtCore.QEvent.Type.ShortcutOverride and event.key() in (QtCore.Qt.Key.Key_Delete,
                                                                                    QtCore.Qt.Key.Key_Backspace):
            event.accept()
            return True
        return super().sceneEvent(event)

    def keyPressEvent(self, event):  # noqa: N802 (Qt name)
        if event.key() in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace):
            event.accept()
            self.removed.emit(self)
            return
        super().keyPressEvent(event)


def log_resample(values: np.ndarray, start: float, size: float, axis: int, smooth: bool = False) -> np.ndarray:
    """``values`` along ``axis`` — pixels spread evenly from ``start`` to ``start + size`` (> 0), the first one at
    ``start`` — on pixels spread evenly over log10 of that range (4 per pixel, :data:`LOG_PIXELS`): each the nearest
    pixel's value, or (``smooth``) the linear interpolation between the two nearest ones."""
    count = values.shape[axis]
    new = min(max(4 * count, LOG_PIXELS[0]), LOG_PIXELS[1])
    low, high = math.log10(start), math.log10(start + size)
    centres = 10.0 ** (low + (np.arange(new) + 0.5) * (high - low) / new)
    position = (centres - start) / size * count - 0.5  # in pixels of the map, from the first one's centre
    if not smooth:
        return np.take(values, np.clip(np.floor(position + 0.5).astype(int), 0, count - 1), axis=axis)
    below = np.clip(np.floor(position).astype(int), 0, count - 1)
    above = np.clip(below + 1, 0, count - 1)
    shape = [1] * values.ndim
    shape[axis] = new
    weight = np.clip(position - below, 0.0, 1.0).reshape(shape)
    return np.take(values, below, axis=axis) * (1.0 - weight) + np.take(values, above, axis=axis) * weight


def _spin(low: float, high: float, step: float, suffix: str, tip: str, decimals: int = 2) -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setSingleStep(step)
    spin.setDecimals(decimals)
    spin.setSuffix(suffix)
    spin.setToolTip(tip)
    return spin


class _ColourChoice(QtWidgets.QWidget):
    """A colour swatch (click it to choose a colour) and *Auto* (the program's colour: :attr:`colour` None — shown as
    ``auto``, default the foreground's black; :meth:`set_auto`)."""

    changed = QtCore.Signal()

    def __init__(self, title: str, tip: str, auto=None):
        super().__init__()
        self.title = title
        self._auto = QtGui.QColor(*auto) if auto is not None else None
        self.colour: tuple[int, int, int] | None = None
        self.swatch = QtWidgets.QPushButton()
        self.swatch.setObjectName("imageColourSwatch")
        self.swatch.setFixedSize(46, 20)
        self.swatch.setToolTip(f"{tip} (click to choose)")
        self.auto = QtWidgets.QToolButton()
        self.auto.setText("Auto")
        self.auto.setToolTip("The program's colour")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.swatch)
        layout.addWidget(self.auto)
        layout.addStretch(1)
        self.swatch.clicked.connect(self._choose)
        self.auto.clicked.connect(lambda: self.set_colour(None, emit=True))
        self.set_colour(None)

    def shown_colour(self) -> QtGui.QColor:
        if self.colour:
            return QtGui.QColor(*self.colour)
        return QtGui.QColor(self._auto) if self._auto is not None else pg.mkColor(pg.getConfigOption("foreground"))

    def set_auto(self, auto) -> None:
        """The program's colour as it is drawn now (r, g, b; None: the foreground's), shown while on Auto."""
        self._auto = QtGui.QColor(*auto) if auto is not None else None
        self.set_colour(self.colour)

    def set_colour(self, colour, emit: bool = False) -> None:
        self.colour = _colour(colour)
        # (scoped to the button: the colour window opened from it keeps its own look)
        self.swatch.setStyleSheet(f"QPushButton#imageColourSwatch {{ background-color: {self.shown_colour().name()}; "
                                  "border: 1px solid #8a8a8a; border-radius: 3px; }")
        self.auto.setEnabled(self.colour is not None)
        if emit:
            self.changed.emit()

    def _choose(self) -> None:
        dialog = colour_dialog(self.shown_colour(), self.window(), self.title)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            chosen = dialog.selectedColor()
            self.set_colour((chosen.red(), chosen.green(), chosen.blue()), emit=True)
        dialog.deleteLater()


class ImageDrawSettingsDialog(QtWidgets.QDialog):
    """Image drawn settings, on three tabs.

    * *Axes* — for each of the four axes (bottom, top: X; left, right: Y): whether it is shown, the title (empty: the
      window's own) and whether it is written; whether the numbers are, the numbered ticks (Auto: round values and
      the two ends; else that many, evenly spaced from end to end; or at the multiples of a *Tick spacing*), whether
      the two ends are numbered, the decimals and the angle of the numbers, the small ticks between two numbered
      ones, the side of the ticks (outside, inside, both, none); a log10 scale of X and of Y (only for an axis whose
      values are all above 0); the *Image size* — the image alone, without axes, numbers or colour bar, in pixels or
      cm (as copied and saved) —, the window resized to it (an image that keeps its proportions: the height follows
      the width, and back).
    * *Lines, colours and font* — the widths of the axis lines and of the ticks, the length of the ticks; the colours
      of the background (around and behind the map), of the lines and ticks, of the numbers and of the titles (also
      the colour bar's; on Auto: light on a dark background); the font of the numbers,
      titles and texts (and of the colour bar), the size of the numbers and of the titles, bold or italic titles, how
      the unit follows the title.
    * *Saved settings* — Journal style; the look saved in a file (Save…) and given to this map (Load…); the look of
      new maps (Set as default for new maps, Program's look for new maps).

    The map follows each change; Cancel puts it back, *Default* gives the map's look at first, *OK to all* gives the
    settings to every map in the workspace (:attr:`to_all`).  The texts written on the map
    (:class:`ImageTextsDialog`) are kept as they are."""

    def __init__(self, style: ImageDrawStyle, titles: dict[str, str], log_possible: dict[str, bool],
                 log_note: str = "", apply=None, parent=None, units: dict[str, tuple[float, str]] | None = None,
                 image_area: tuple[float, float] | None = None, aspect: float | None = None,
                 palette: "graph_colours.GraphColours | None" = None):
        """``titles``: the window's own title of X and Y; ``log_possible``: which directions can take a log10 scale
        (``log_note``: why none can, e.g. profiles drawn on the image); ``apply(style)`` shows a style on the map;
        ``units``: the numbers of X and Y as (factor, unit), e.g. (1e-9, "nm") — a tick spacing typed without a unit
        is in it; ``image_area``: the image's width and height on screen now (pixels); ``aspect``: its width ÷ height
        when it keeps its proportions (the Image size's height follows its width), None when it fills its room;
        ``palette``: the program's colours the map shows (those of the colours on Auto; default: those in use)."""
        super().__init__(parent)
        self.setWindowTitle("Image drawn settings")
        self.palette = palette or graph_colours.current()
        self.original = style.copy()
        self.titles = dict(titles)
        self.units = {"x": (1.0, ""), "y": (1.0, ""), **(units or {})}
        self.image_area = tuple(float(v) for v in image_area) if image_area else (400.0, 400.0)
        self.aspect = float(aspect) if aspect and math.isfinite(aspect) and aspect > 0 else None
        self.to_all = False
        self._apply = apply
        self._busy = False
        self._steps = {side: 0.0 for side in SIDES}  # (the tick spacings: as typed, in axis units)
        self._texts: list[ImageText] = []  # (the texts written on the map: kept, Insert texts changes them)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._axes_page(log_possible, log_note), "Axes")
        self.tabs.addTab(self._lines_page(), "Titles, lines, colours and font")
        self.tabs.addTab(self._saved_page(), "Saved settings")
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                                  | QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults)
        default = self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults)
        default.setText("Default")
        default.setToolTip("The map's look at first (the texts written on it are kept)")
        self.btn_all = self.buttons.addButton("OK to all", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_all.setToolTip("Give this look to every map in the workspace (images, grids, lines...; the titles, "
                                "log10 scales and texts of each map stay its own)")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        default.clicked.connect(lambda: self.set_style(ImageDrawStyle(texts=self._current_texts())))
        self.btn_all.clicked.connect(self._ok_to_all)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(self.buttons)
        self._show(style)
        for side in SIDES:
            self.edit_title[side].textChanged.connect(self._changed)  # (typed, or B, I, U… and Ω)
            self.edit_step[side].editingFinished.connect(lambda side=side: self._step_edited(side))
            for check in (self.check_shown[side], self.check_title[side], self.check_numbers[side],
                          self.check_ends[side]):
                check.toggled.connect(self._changed)
            for spin in (self.spin_ticks[side], self.spin_minor[side], self.spin_decimals[side]):
                spin.valueChanged.connect(self._changed)
            for combo in (self.combo_direction[side], self.combo_angle[side]):
                combo.currentIndexChanged.connect(self._changed)
        for check in (*self.check_log.values(), self.check_bold, self.check_italic):
            check.toggled.connect(self._changed)
        self.check_size.toggled.connect(self._size_toggled)
        self.spin_width.valueChanged.connect(lambda _v: self._size_edited("width"))
        self.spin_height.valueChanged.connect(lambda _v: self._size_edited("height"))
        self.combo_size_unit.currentIndexChanged.connect(self._size_unit_changed)
        for spin in (self.spin_line, self.spin_tick, self.spin_length, self.spin_font, self.spin_title_font):
            spin.valueChanged.connect(self._changed)
        for combo in (self.combo_font, self.combo_unit):
            combo.currentIndexChanged.connect(self._changed)
        self.combo_font.currentIndexChanged.connect(self._update_font_note)
        for choice in self.colours.values():
            choice.changed.connect(self._changed)
        self.colours["background"].changed.connect(self._show_auto_colours)

    def _show_auto_colours(self, *_args) -> None:
        """The colours on Auto shown as they are drawn: the background the program's (light or dark with the theme),
        the lines, numbers and titles the program's — or, on a background chosen, contrasting with it."""
        shown = ImageDrawStyle(background=self.colours["background"].colour).shown_colours(self.palette)
        self.colours["background"].set_auto(self.palette.background)
        for name, colour in zip(("line_colour", "number_colour", "title_colour"), shown[1:]):
            self.colours[name].set_auto(colour)

    def _update_font_note(self, *_args) -> None:
        """The font chosen is not on this computer: which one is drawn in its place (:func:`.portable.font_note`)."""
        note = portable.font_note(self.combo_font.currentData() or "")
        self.label_font_note.setText(note)
        self._font_form.setRowVisible(self.label_font_note, bool(note))

    def show_axis(self, side: str) -> None:
        """The titles' tab, at the title of the axis ``side`` ("bottom", "top", "left", "right"), e.g. for a double
        click on that axis of the map."""
        if side not in self.edit_title:
            return
        self.tabs.setCurrentIndex(1)
        self.edit_title[side].setFocus()

    # -- pages ---------------------------------------------------------------------------------------------------
    COLUMNS = (("bottom", "Bottom"), ("top", "Top"), ("left", "Left"), ("right", "Right"))

    def _axes_page(self, log_possible: dict[str, bool], log_note: str) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        axes = QtWidgets.QGroupBox("Axes")
        grid = QtWidgets.QGridLayout(axes)
        for column, text in ((1, "<b>X</b>"), (3, "<b>Y</b>")):
            label = QtWidgets.QLabel(text)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(label, 0, column, 1, 2)
        # (the titles: in the second tab, with their size, bold, italic and unit)
        rows = ("", "Show axis:", None, "Show numbers:", "Numbered ticks:", "Tick spacing:", "Number the ends:",
                "Decimals:", "Numbers turned:", "Small ticks between:", "Ticks:", "Log10 scale:")
        for row, text in enumerate(rows, start=1):
            if text is None:  # (a line between the axes and their numbers)
                line = QtWidgets.QFrame()
                line.setFrameShape(QtWidgets.QFrame.Shape.HLine)
                line.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
                grid.addWidget(line, row, 0, 1, len(self.COLUMNS) + 1)
            else:
                grid.addWidget(QtWidgets.QLabel(text), row, 0)
        self.check_shown, self.check_numbers = {}, {}
        self.spin_ticks, self.spin_minor, self.combo_direction, self.check_log = {}, {}, {}, {}
        self.edit_step, self.check_ends, self.spin_decimals, self.combo_angle = {}, {}, {}, {}
        for column, (side, name) in enumerate(self.COLUMNS, start=1):
            frame = side in ("top", "right")
            factor, unit = self.units[DIRECTION_OF[side]]
            shown = QtWidgets.QCheckBox()
            shown.setToolTip(f"Show the {side} axis" + (" (at first a plain line framing the image)" if frame else ""))
            numbers = QtWidgets.QCheckBox()
            numbers.setToolTip("Write the numbers of the ticks")
            ticks = QtWidgets.QSpinBox()
            ticks.setRange(1, MAX_TICKS)
            ticks.setSpecialValueText("Auto")
            ticks.setToolTip("How many numbered ticks, evenly spaced from one end of the axis to the other (both ends "
                             "included); Auto: round values and the two ends")
            step = QtWidgets.QLineEdit()
            step.setPlaceholderText("Auto")
            step.setToolTip(f"A numbered tick at every multiple of this value, e.g. 2{(' ' + unit) if unit else ''} "
                            f"(a number alone: in {unit or 'the unit of the numbers'}; empty: as Numbered ticks says; "
                            "not on a log10 scale)")
            ends = QtWidgets.QCheckBox()
            ends.setToolTip("Number the two ends of the axis too (e.g. 25.52 nm), the round values too close to them "
                            "left out; unticked: round values only")
            decimals = QtWidgets.QSpinBox()
            decimals.setRange(-1, MAX_DECIMALS)
            decimals.setSpecialValueText("Auto")
            decimals.setToolTip("Digits after the decimal point of every number (Auto: as the spacing of the ticks "
                                "needs)")
            angle = QtWidgets.QComboBox()
            for degrees in ANGLES:
                angle.addItem(f"{degrees}°", degrees)
            angle.setToolTip("The numbers turned anticlockwise by this angle (e.g. 90°: along a vertical axis)")
            minor = QtWidgets.QSpinBox()
            minor.setRange(0, MAX_MINOR)
            minor.setToolTip("Small ticks (without numbers) between two numbered ones")
            direction = QtWidgets.QComboBox()
            for key, text in TICK_DIRECTIONS.items():
                direction.addItem(text, key)
            direction.setToolTip("Where the ticks point from the axis line: away from the image, into it, across the "
                                 "line, or no ticks")
            heading = QtWidgets.QLabel(name)
            heading.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            for row, widget in enumerate((heading, shown, None, numbers, ticks, step, ends, decimals, angle, minor,
                                          direction), start=1):
                if widget is not None:
                    grid.addWidget(widget, row, column)
            self.check_shown[side] = shown
            self.check_numbers[side], self.spin_ticks[side], self.spin_minor[side] = numbers, ticks, minor
            self.combo_direction[side], self.edit_step[side], self.check_ends[side] = direction, step, ends
            self.spin_decimals[side], self.combo_angle[side] = decimals, angle
            ticks.valueChanged.connect(lambda _value, side=side: self._enable(side))
        for column, direction in ((1, "x"), (3, "y")):  # (one scale for both axes of X / Y)
            log = QtWidgets.QCheckBox(f"{direction.upper()} (both axes)")
            possible = bool(log_possible.get(direction))
            log.setEnabled(possible)
            log.setToolTip("The axis on a log10 scale: the image is drawn with its pixels spread over the logarithm "
                           "of the axis" if possible else
                           (log_note or "Only for an axis whose values are all above 0 (e.g. not one starting at 0)"))
            grid.addWidget(log, len(rows), column, 1, 2)
            self.check_log[direction] = log
        layout = QtWidgets.QVBoxLayout(page)
        layout.addWidget(axes)
        layout.addWidget(self._size_box())
        layout.addStretch(1)
        return page

    def _size_box(self) -> QtWidgets.QGroupBox:
        """Image size: the image alone (without axes, numbers or colour bar), the window resized to it."""
        box = QtWidgets.QGroupBox("Image size (the image alone: without axes, numbers or colour bar)")
        row = QtWidgets.QHBoxLayout(box)
        self.check_size = QtWidgets.QCheckBox("Set to:")
        self.check_size.setToolTip("Draw the image exactly this size — the window is resized to it; Edit ▸ Copy and "
                                   "File ▸ Save As keep it (1 cm = 37.8 px).  Unticked: the image fills the window")
        self.spin_width, self.spin_height = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        linked = " (the image keeps its proportions: the other side follows)" if self.aspect else ""
        for spin, side in ((self.spin_width, "Width"), (self.spin_height, "Height")):
            spin.setKeyboardTracking(False)  # (the window resized once the number is typed, not at each digit)
            spin.setToolTip(f"{side} of the image itself{linked}")
            spin.setMinimumWidth(80)
        self.combo_size_unit = QtWidgets.QComboBox()
        for unit in SIZE_UNITS:
            self.combo_size_unit.addItem(unit, unit)
        self.combo_size_unit.setToolTip("Pixels on screen, or cm as copied and saved (96 pixels per inch)")
        width, height = self.image_area
        self.label_size_now = QtWidgets.QLabel(f"now {width:.0f} × {height:.0f} px")
        self.label_size_now.setStyleSheet("color:#555;")
        row.addWidget(self.check_size)
        row.addWidget(self.spin_width)
        row.addWidget(QtWidgets.QLabel("×"))
        row.addWidget(self.spin_height)
        row.addWidget(self.combo_size_unit)
        row.addSpacing(10)
        row.addWidget(self.label_size_now)
        row.addStretch(1)
        return box

    def _titles_box(self) -> QtWidgets.QGroupBox:
        """Titles and font: for each axis whether its title is written and its text — with B, I, U, X₂, X² (the
        letters chosen bold, italic, underlined, lowered, raised) and Ω (Greek letters and symbols) beside it —, then
        the font (of the titles, numbers, texts and colour bar), the size of the numbers and of the titles, bold or
        italic titles and how the unit follows them."""
        box = QtWidgets.QGroupBox("Titles and font")
        grid = QtWidgets.QGridLayout(box)
        self.edit_title, self.check_title, self.btn_title_tag = {}, {}, {}
        for row, (side, name) in enumerate(self.COLUMNS):
            direction = DIRECTION_OF[side]
            show = QtWidgets.QCheckBox(f"{name} ({direction.upper()}):")
            show.setToolTip(f"Write the title (and unit) along the {side} axis; without it the numbers keep the "
                            "prefix of their unit (nm...)")
            title = QtWidgets.QLineEdit()
            title.setMinimumWidth(160)
            title.setPlaceholderText(self.titles.get(direction, "") or "(no title)")
            title.setToolTip("The title of the axis (its unit is added, and follows the numbers); empty: the window's "
                             "own.  The buttons beside it: the letters chosen bold, italic, underlined, lowered or "
                             "raised (e.g. V<sub>bias</sub>, 10<sup>12</sup>), Greek letters and symbols (HTML "
                             "allowed: <b>, <i>, <u>, <sub>, <sup>)")
            letters, buttons = letter_buttons(title, hint=False)
            grid.addWidget(show, row, 0)
            grid.addWidget(title, row, 1)
            grid.addWidget(letters, row, 2)
            self.edit_title[side], self.check_title[side], self.btn_title_tag[side] = title, show, buttons
        grid.setColumnStretch(1, 1)
        hint = QtWidgets.QLabel("Ticked: the title written along the axis; empty: the window's own.  B, I, U, X₂, X²: "
                                "the letters chosen (or what is typed next); Ω: Greek letters and symbols.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#666;")
        grid.addWidget(hint, len(self.COLUMNS), 0, 1, 3)
        self.spin_title_font = _spin(0.0, 48.0, 1.0, " pt", "Size of the titles; Auto: as the numbers", 1)
        self.spin_title_font.setSpecialValueText("Auto")
        self.check_bold = QtWidgets.QCheckBox("Bold")
        self.check_italic = QtWidgets.QCheckBox("Italic")
        title_look = QtWidgets.QHBoxLayout()
        title_look.addWidget(self.check_bold)
        title_look.addWidget(self.check_italic)
        title_look.addStretch(1)
        self.combo_unit = QtWidgets.QComboBox()
        for key, text in UNIT_STYLES.items():
            self.combo_unit.addItem(text, key)
        self.combo_unit.setToolTip("How the unit follows the title of an axis (journals differ: X (nm), X [nm] or "
                                   "X / nm)")
        self.combo_font = QtWidgets.QComboBox()
        self.combo_font.addItem("Default (the program's font)", "")
        for family in QtGui.QFontDatabase.families():
            self.combo_font.addItem(family, family)
        self.combo_font.setToolTip("The font of the numbers and titles of the axes, of the texts written on the map "
                                   "and of the colour bar (journals often ask for Arial or Helvetica)")
        self.spin_font = _spin(0.0, 48.0, 1.0, " pt", "Size of the numbers (and of the titles, unless their own size "
                               "is given); Auto: the program's", 1)
        self.spin_font.setSpecialValueText("Auto")
        # A font not on this computer (a look made elsewhere; the journal style's Arial on Linux): what is drawn
        self.label_font_note = QtWidgets.QLabel()
        self.label_font_note.setWordWrap(True)
        self.label_font_note.setStyleSheet("color:#a05a00;")
        form = QtWidgets.QFormLayout()
        form.addRow("Font:", self.combo_font)
        form.addRow("", self.label_font_note)
        form.setRowVisible(self.label_font_note, False)
        self._font_form = form
        form.addRow("Size of numbers:", self.spin_font)
        form.addRow("Size of titles:", self.spin_title_font)
        form.addRow("Titles:", title_look)
        form.addRow("Unit in titles:", self.combo_unit)
        grid.addLayout(form, len(self.COLUMNS) + 1, 0, 1, 3)
        return box

    def _lines_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        titles = self._titles_box()
        lines = QtWidgets.QGroupBox("Lines and ticks")
        form = QtWidgets.QFormLayout(lines)
        self.spin_line = _spin(0.25, 10.0, 0.25, " px", "Width of the axis lines")
        self.spin_tick = _spin(0.25, 10.0, 0.25, " px", "Width of the ticks")
        self.spin_length = QtWidgets.QSpinBox()
        self.spin_length.setRange(0, 30)
        self.spin_length.setSuffix(" px")
        self.spin_length.setToolTip("Length of the numbered ticks (the small ones: shorter); their side: the Axes tab")
        form.addRow("Axis line width:", self.spin_line)
        form.addRow("Tick width:", self.spin_tick)
        form.addRow("Tick length:", self.spin_length)
        colours = QtWidgets.QGroupBox("Colours")
        form = QtWidgets.QFormLayout(colours)
        self.colours = {"background": _ColourChoice("Colour of the background",
                                                    "The colour around and behind the map: its margins, axes and "
                                                    "colour bar (as copied; on a dark one, the lines, numbers and "
                                                    "titles on Auto turn light)", auto=self.palette.background),
                        "line_colour": _ColourChoice("Colour of the axis lines and ticks",
                                                     "The colour of the axis lines and ticks (and of the colour bar's "
                                                     "frame)"),
                        "number_colour": _ColourChoice("Colour of the numbers",
                                                       "The colour of the numbers (and of the colour bar's)"),
                        "title_colour": _ColourChoice("Colour of the titles",
                                                      "The colour of the titles (and of the colour bar's label)")}
        form.addRow("Background:", self.colours["background"])
        form.addRow("Axis lines and ticks:", self.colours["line_colour"])
        form.addRow("Numbers:", self.colours["number_colour"])
        form.addRow("Titles:", self.colours["title_colour"])
        layout = QtWidgets.QVBoxLayout(page)
        layout.addWidget(titles)  # (with the font and the sizes of the numbers and titles)
        layout.addWidget(lines)
        layout.addWidget(colours)
        layout.addStretch(1)
        return page

    def _saved_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        ready = QtWidgets.QGroupBox("Ready-made look")
        ready_layout = QtWidgets.QHBoxLayout(ready)
        self.btn_journal = QtWidgets.QPushButton("Journal style")
        self.btn_journal.setToolTip("The usual look of published figures: black, Arial, numbers 9 pt and titles 10 pt, "
                                    "round numbers only, a small tick between numbered ones, ticks outside on the "
                                    "bottom and left axes, the top and right ones framing the image")
        ready_layout.addWidget(self.btn_journal)
        ready_layout.addStretch(1)
        saved = QtWidgets.QGroupBox("Saved settings")
        saved_layout = QtWidgets.QGridLayout(saved)
        self.btn_save_style = QtWidgets.QPushButton("Save…")
        self.btn_save_style.setToolTip("Save this look in a file, to give it to other maps (Load…)")
        self.btn_load_style = QtWidgets.QPushButton("Load…")
        self.btn_load_style.setToolTip("Give this map the look saved in a file (its titles, log10 scales and texts "
                                       "kept)")
        self.btn_set_default = QtWidgets.QPushButton("Set as default for new maps")
        self.btn_set_default.setToolTip("Maps opened from now on get this look (images, grids, lines...)")
        self.btn_clear_default = QtWidgets.QPushButton("Program's look for new maps")
        self.btn_clear_default.setToolTip("Maps opened from now on get the program's look again")
        self.btn_clear_default.setEnabled(saved_default() is not None)
        for k, button in enumerate((self.btn_save_style, self.btn_load_style, self.btn_set_default,
                                    self.btn_clear_default)):
            saved_layout.addWidget(button, k // 2, k % 2)
        note = QtWidgets.QLabel("Saved and given to other maps: the look — lines, ticks, numbers, colours, font. "
                                "Not the titles, log10 scales or texts of this map.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#555;")
        saved_layout.addWidget(note, 2, 0, 1, 2)
        self.btn_journal.clicked.connect(self._journal)
        self.btn_save_style.clicked.connect(self._save_style)
        self.btn_load_style.clicked.connect(self._load_style)
        self.btn_set_default.clicked.connect(self._set_default)
        self.btn_clear_default.clicked.connect(self._clear_default)
        layout = QtWidgets.QVBoxLayout(page)
        layout.addWidget(ready)
        layout.addWidget(saved)
        layout.addStretch(1)
        return page

    # -- the settings in the controls ------------------------------------------------------------------------------
    def _show(self, style: ImageDrawStyle) -> None:
        self._busy = True
        for side in SIDES:
            look = style.axis(side)
            self.check_shown[side].setChecked(style.shown.get(side, True))
            self.edit_title[side].setText(look.title or "")
            self.check_title[side].setChecked(look.show_title)
            self.check_numbers[side].setChecked(look.show_numbers)
            self.spin_ticks[side].setValue(look.ticks if look.ticks >= 2 else 1)
            self._steps[side] = look.step
            self.edit_step[side].setText(self._step_text(side, look.step))
            self.check_ends[side].setChecked(look.number_ends)
            self.spin_decimals[side].setValue(look.decimals)
            self.combo_angle[side].setCurrentIndex(max(0, self.combo_angle[side].findData(look.angle)))
            self.spin_minor[side].setValue(look.minor)
            combo = self.combo_direction[side]
            combo.setCurrentIndex(max(0, combo.findData(look.tick_direction)))
            self._enable(side)
        for direction, check in self.check_log.items():
            check.setChecked(getattr(style, direction).log and check.isEnabled())
        self.spin_line.setValue(style.line_width)
        self.spin_tick.setValue(style.tick_width)
        self.spin_length.setValue(style.tick_length)
        for name, choice in self.colours.items():
            choice.set_colour(getattr(style, name))
        self._show_auto_colours()
        index = self.combo_font.findData(style.font_family)
        if index < 0:  # (a font not on this computer: kept)
            self.combo_font.addItem(style.font_family, style.font_family)
            index = self.combo_font.count() - 1
        self.combo_font.setCurrentIndex(index)
        self._update_font_note()
        self.spin_font.setValue(style.font_size)
        self.spin_title_font.setValue(style.title_size)
        self.check_bold.setChecked(style.bold_titles)
        self.check_italic.setChecked(style.italic_titles)
        self.combo_unit.setCurrentIndex(max(0, self.combo_unit.findData(style.unit_style)))
        self._texts = [ImageText.from_dict(dataclasses.asdict(text)) for text in style.texts]
        size = style.image_size or (*self.image_area, "px")  # (none set: the image's size now, to start from)
        self.check_size.setChecked(style.image_size is not None)
        self.combo_size_unit.setCurrentIndex(max(0, self.combo_size_unit.findData(size[2])))
        self._size_spins(size[2])
        self.spin_width.setValue(size[0])
        self.spin_height.setValue(size[1])
        for spin in (self.spin_width, self.spin_height, self.combo_size_unit):
            spin.setEnabled(style.image_size is not None)
        self._busy = False

    def _current_texts(self) -> list[ImageText]:
        return [ImageText.from_dict(dataclasses.asdict(text)) for text in self._texts]

    def draw_style(self) -> ImageDrawStyle:  # (not "style": QWidget.style())
        """The settings chosen."""
        looks = {}
        for side in SIDES:
            title = self.edit_title[side].text().strip()
            ticks = self.spin_ticks[side].value()
            looks[side] = AxisLook(title=title or None, show_title=self.check_title[side].isChecked(),
                                   show_numbers=self.check_numbers[side].isChecked(),
                                   ticks=ticks if ticks >= 2 else 0, minor=self.spin_minor[side].value(),
                                   log=side in ("bottom", "left") and self.check_log[DIRECTION_OF[side]].isChecked(),
                                   tick_direction=self.combo_direction[side].currentData(), step=self._steps[side],
                                   number_ends=self.check_ends[side].isChecked(),
                                   decimals=self.spin_decimals[side].value(),
                                   angle=self.combo_angle[side].currentData())
        colours = {name: choice.colour for name, choice in self.colours.items()}
        return ImageDrawStyle(x=looks["bottom"], y=looks["left"], top=looks["top"], right=looks["right"],
                              shown={side: check.isChecked() for side, check in self.check_shown.items()},
                              line_width=self.spin_line.value(), tick_width=self.spin_tick.value(),
                              tick_length=self.spin_length.value(), font_family=self.combo_font.currentData(),
                              font_size=self.spin_font.value(), texts=self._current_texts(),
                              title_size=self.spin_title_font.value(), bold_titles=self.check_bold.isChecked(),
                              italic_titles=self.check_italic.isChecked(), unit_style=self.combo_unit.currentData(),
                              image_size=((self.spin_width.value(), self.spin_height.value(),
                                           self.combo_size_unit.currentData()) if self.check_size.isChecked()
                                          else None),
                              **colours)

    def set_style(self, style: ImageDrawStyle) -> None:
        """New settings: the controls and the map follow."""
        self._show(style)
        self._changed()

    def _changed(self, *_args) -> None:
        if not self._busy and self._apply is not None:
            self._apply(self.draw_style())

    # -- image size ------------------------------------------------------------------------------------------------
    def _size_spins(self, unit: str) -> None:
        """The width and height boxes for ``unit``: whole pixels, or cm to 0.01."""
        low, high = SIZE_LIMITS[unit]
        for spin in (self.spin_width, self.spin_height):
            spin.blockSignals(True)
            spin.setDecimals(0 if unit == "px" else 2)
            spin.setSingleStep(10.0 if unit == "px" else 0.1)
            spin.setRange(low, high)
            spin.setSuffix(f" {unit}")
            spin.blockSignals(False)

    def _size_toggled(self, on: bool) -> None:
        for widget in (self.spin_width, self.spin_height, self.combo_size_unit):
            widget.setEnabled(on)
        if on and not self._busy and self.aspect:  # (the proportions of the image from the first)
            self._size_edited("width")
            return
        self._changed()

    def _size_edited(self, side: str) -> None:
        """A width or height typed: an image that keeps its proportions gets the other side to match."""
        if self._busy:
            return
        if self.aspect:
            self._busy = True
            if side == "width":
                self.spin_height.setValue(self.spin_width.value() / self.aspect)
            else:
                self.spin_width.setValue(self.spin_height.value() * self.aspect)
            self._busy = False
        self._changed()

    def _size_unit_changed(self, *_args) -> None:
        """Pixels ↔ cm: the same size in the other unit."""
        if self._busy:
            return
        unit = self.combo_size_unit.currentData()
        factor = SIZE_UNITS["px"] / SIZE_UNITS["cm"] if unit == "cm" else SIZE_UNITS["cm"]
        width, height = self.spin_width.value() * factor, self.spin_height.value() * factor
        self._busy = True
        self._size_spins(unit)
        self.spin_width.setValue(width)
        self.spin_height.setValue(height)
        self._busy = False
        self._changed()

    # -- tick spacing ----------------------------------------------------------------------------------------------
    def _step_text(self, side: str, step: float) -> str:
        factor, unit = self.units[DIRECTION_OF[side]]
        return f"{step / factor:.6g} {unit}".strip() if step > 0 else ""

    def _step_value(self, side: str) -> float:
        """The tick spacing typed (axis units; 0: none, or not a number): a number alone in the unit of the numbers
        (e.g. nm), else with its own unit ("500 pm")."""
        text = self.edit_step[side].text().strip().replace(",", ".")
        factor, unit = self.units[DIRECTION_OF[side]]
        if not text:
            return 0.0
        try:
            value = float(text) * factor
        except ValueError:
            value, _unit = parse_quantity(text, unit)
        return float(value) if math.isfinite(value) and value > 0 else 0.0

    def _step_edited(self, side: str) -> None:
        step = self._step_value(side)
        self.edit_step[side].setText(self._step_text(side, step))  # (as understood: "2 nm"; not a number: empty)
        changed, self._steps[side] = step != self._steps[side], step
        self._enable(side)
        if changed:
            self._changed()

    def _enable(self, side: str) -> None:
        """A tick spacing takes the place of Numbered ticks; evenly spaced ticks number the ends anyway."""
        self.spin_ticks[side].setEnabled(self._steps[side] <= 0)
        self.check_ends[side].setEnabled(self._steps[side] > 0 or self.spin_ticks[side].value() < 2)

    # -- saved settings --------------------------------------------------------------------------------------------
    def _journal(self) -> None:
        style = self.draw_style()
        style.journal()
        self.set_style(style)

    def _save_style(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save image drawn settings", "", STYLE_FILTER)
        if path:
            write_style(path if path.lower().endswith(".yiimagestyle") else path + ".yiimagestyle", self.draw_style())

    def _load_style(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Load image drawn settings", "", STYLE_FILTER)
        if not path:
            return
        try:
            loaded = read_style(path)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, "Load image drawn settings", str(exc))
            return
        self.set_style(loaded.given_to(self.draw_style()))  # (this map's titles, log10 scales and texts kept)

    def _set_default(self) -> None:
        save_default(self.draw_style())
        self.btn_clear_default.setEnabled(True)

    def _clear_default(self) -> None:
        save_default(None)
        self.btn_clear_default.setEnabled(False)

    def _ok_to_all(self) -> None:
        self.to_all = True
        self.accept()

    def reject(self) -> None:
        if self._apply is not None:  # Cancel: the map as before
            self._apply(self.original.copy())
        super().reject()


class ImageTextsDialog(QtWidgets.QDialog):
    """Insert texts (the Image tool bar; any map: an image, the map of a grid or of a line spectroscopy): the texts
    written on the map — Add, Remove, and for each its text (*X₂* / *X²*: the characters chosen as a subscript /
    superscript), size, colour, and Bold, Italic, Underline.  On the map a text is dragged with the mouse, a click and
    Delete removes it, a double click changes it.  The map follows each change; Cancel puts it back.  The rest of its
    look (Image drawn settings) is kept as it is."""

    SCRIPTS = {"sub": ("X₂", "Subscript: the characters chosen in the text lowered, e.g. E<sub>F</sub> (written "
                              "E&lt;sub&gt;F&lt;/sub&gt;; nothing chosen: typed next)"),
               "sup": ("X²", "Superscript: the characters chosen in the text raised, e.g. 10<sup>3</sup> (written "
                              "10&lt;sup&gt;3&lt;/sup&gt;; nothing chosen: typed next)")}

    def __init__(self, style: ImageDrawStyle, apply=None, parent=None):
        """``style``: the map's (its texts shown here); ``apply(style)`` shows a style on the map."""
        super().__init__(parent)
        self.setWindowTitle("Insert texts")
        self.original = style.copy()
        self._apply = apply
        self._busy = False
        self._texts = [ImageText.from_dict(dataclasses.asdict(text)) for text in style.texts]
        self.list_texts = QtWidgets.QListWidget()
        self.list_texts.setToolTip("The texts written on the map")
        self.btn_add_text = QtWidgets.QPushButton("Add")
        self.btn_add_text.setToolTip("Write a new text on the map (top left; drag it to its place on the map)")
        self.btn_remove_text = QtWidgets.QPushButton("Remove")
        self.btn_remove_text.setToolTip("Remove the text chosen in the list")
        buttons = QtWidgets.QVBoxLayout()
        buttons.addWidget(self.btn_add_text)
        buttons.addWidget(self.btn_remove_text)
        buttons.addStretch(1)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(self.list_texts, 1)
        top.addLayout(buttons)
        self.edit_text = QtWidgets.QLineEdit()
        self.edit_text.setToolTip("The text written on the map (X₂ / X²: a subscript / superscript)")
        text_row = QtWidgets.QHBoxLayout()
        text_row.addWidget(self.edit_text, 1)
        self.btn_script: dict[str, QtWidgets.QToolButton] = {}
        for tag, (label, tip) in self.SCRIPTS.items():
            button = QtWidgets.QToolButton()
            button.setText(label)
            button.setToolTip(tip)
            button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)  # (the characters chosen in the text stay chosen)
            button.clicked.connect(lambda _checked=False, tag=tag: self.script(tag))
            text_row.addWidget(button)
            self.btn_script[tag] = button
        self.spin_text_size = _spin(4.0, 96.0, 1.0, " pt", "Size of the text", 1)
        self.btn_text_colour = QtWidgets.QPushButton()
        self.btn_text_colour.setToolTip("Colour of the text")
        look = QtWidgets.QHBoxLayout()
        look.addWidget(self.spin_text_size)
        look.addWidget(self.btn_text_colour)
        look.addStretch(1)
        self.check_text_bold = QtWidgets.QCheckBox("Bold")
        self.check_text_italic = QtWidgets.QCheckBox("Italic")
        self.check_text_underline = QtWidgets.QCheckBox("Underline")
        styles = QtWidgets.QHBoxLayout()
        for check in (self.check_text_bold, self.check_text_italic, self.check_text_underline):
            styles.addWidget(check)
        styles.addStretch(1)
        self.text_fields = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(self.text_fields)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("Text:", text_row)
        form.addRow("Size, colour:", look)
        form.addRow("Style:", styles)
        hint = QtWidgets.QLabel("On the map: drag a text to move it; click it and press Delete to remove it; "
                                "double-click it to change it.  X₂ / X²: the characters chosen in the text as a "
                                "subscript / superscript.  The font: Image drawn settings ▸ Lines and font.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#555;")
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top, 1)
        layout.addWidget(self.text_fields)
        layout.addWidget(hint)
        layout.addWidget(self.buttons)
        self.list_texts.currentRowChanged.connect(self._text_chosen)
        self.btn_add_text.clicked.connect(lambda: self.add_text())  # (not clicked's "checked" as the text)
        self.btn_remove_text.clicked.connect(self.remove_text)
        self.edit_text.textEdited.connect(self._text_edited)
        self.spin_text_size.valueChanged.connect(self._text_edited)
        for check in (self.check_text_bold, self.check_text_italic, self.check_text_underline):
            check.toggled.connect(self._text_edited)
        self.btn_text_colour.clicked.connect(self._choose_colour)
        self._list_texts(0 if self._texts else -1)
        self.resize(440, 420)

    def draw_style(self) -> ImageDrawStyle:  # (not "style": QWidget.style())
        """The map's look with the texts chosen."""
        return dataclasses.replace(self.original.copy(), texts=self.texts())

    def texts(self) -> list[ImageText]:
        return [ImageText.from_dict(dataclasses.asdict(text)) for text in self._texts]

    def _changed(self, *_args) -> None:
        if not self._busy and self._apply is not None:
            self._apply(self.draw_style())

    def _list_texts(self, current: int) -> None:
        busy, self._busy = self._busy, True
        self.list_texts.clear()
        for text in self._texts:
            self.list_texts.addItem(text_label(text.text))
        self._busy = busy
        self.list_texts.setCurrentRow(current)
        self._text_chosen(current)

    def _text_chosen(self, row: int) -> None:
        """The fields show the text chosen in the list (none: they are off)."""
        chosen = 0 <= row < len(self._texts)
        self.text_fields.setEnabled(chosen)
        self.btn_remove_text.setEnabled(chosen)
        if not chosen:
            return
        text = self._texts[row]
        busy, self._busy = self._busy, True
        self.edit_text.setText(text.text)
        self.spin_text_size.setValue(text.size)
        self.check_text_bold.setChecked(text.bold)
        self.check_text_italic.setChecked(text.italic)
        self.check_text_underline.setChecked(text.underline)
        self._busy = busy
        self._show_colour(QtGui.QColor(*text.colour))

    def _show_colour(self, colour: QtGui.QColor) -> None:
        self.btn_text_colour.setText(colour.name())
        dark = colour.lightnessF() < 0.5
        self.btn_text_colour.setStyleSheet(f"background:{colour.name()}; color:{'white' if dark else 'black'};")

    def _chosen_text(self) -> ImageText | None:
        row = self.list_texts.currentRow()
        return self._texts[row] if 0 <= row < len(self._texts) else None

    def _text_edited(self, *_args) -> None:
        text = self._chosen_text()
        if self._busy or text is None:
            return
        text.text = self.edit_text.text()
        text.size = self.spin_text_size.value()
        text.bold = self.check_text_bold.isChecked()
        text.italic = self.check_text_italic.isChecked()
        text.underline = self.check_text_underline.isChecked()
        self.list_texts.currentItem().setText(text_label(text.text))
        self._changed()

    def script(self, tag: str) -> None:
        """X₂ (``sub``) / X² (``sup``): the characters chosen in the text between <sub> and </sub> (a subscript) or
        <sup> and </sup> (a superscript); none chosen: the two put at the cursor, for what is typed next."""
        edit = self.edit_text
        if self._chosen_text() is None:
            return
        chosen = edit.selectedText()
        edit.insert(f"<{tag}>{chosen}</{tag}>")  # (in place of the characters chosen; Ctrl+Z undoes it; textEdited)
        if not chosen:
            edit.setCursorPosition(edit.cursorPosition() - len(f"</{tag}>"))
        edit.setFocus()

    def _choose_colour(self) -> None:
        text = self._chosen_text()
        if text is None:
            return
        colour = QtWidgets.QColorDialog.getColor(QtGui.QColor(*text.colour), self, "Colour of the text")
        if colour.isValid():
            text.colour = (colour.red(), colour.green(), colour.blue())
            self._show_colour(colour)
            self._changed()

    def add_text(self, text: str = "Text") -> ImageText:
        """Add: a new text on the map, under the earlier ones at the top left; its text box ready to type in."""
        new = ImageText(text=text, y=0.05 + 0.1 * (len(self._texts) % 8))
        self._texts.append(new)
        self._list_texts(len(self._texts) - 1)
        self.edit_text.setFocus()
        self.edit_text.selectAll()
        self._changed()
        return new

    def remove_text(self) -> None:
        row = self.list_texts.currentRow()
        if 0 <= row < len(self._texts):
            del self._texts[row]
            self._list_texts(min(row, len(self._texts) - 1))
            self._changed()

    def reject(self) -> None:
        if self._apply is not None:  # Cancel: the texts as before
            self._apply(self.original.copy())
        super().reject()


class ContourLinesDialog(QtWidgets.QDialog):
    """Contour lines (the Image tool bar; any map: an image, the map of a grid or of a line spectroscopy; user's wish):
    the lines where the map equals levels — evenly spaced between its lowest and highest values, every step from a
    level, or the levels typed —, their colour, width and style, a smoothing of the map first; the total length of
    each level's lines.  The map follows each change; Cancel puts it back.  The lines are part of the map's design:
    drawn in its copies and saved pictures, kept in sessions (:func:`.contours.contour_segments`)."""

    def __init__(self, style: ImageDrawStyle, data: np.ndarray, quantity: tuple[str, str], step: tuple[float, float],
                 length_unit: str, apply=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Contour lines")
        self.original = style.copy()
        self._apply = apply
        self._busy = True
        self.data = np.asarray(data, dtype=float)
        self.step, self.length_unit = step, length_unit
        name, unit = quantity
        self.unit = unit
        finite = np.abs(self.data[np.isfinite(self.data)])
        from ..core.units import prefixed_unit
        self.factor, self.shown_unit = prefixed_unit(float(finite.max()) if finite.size else 1.0, unit) \
            if unit else (1.0, "")
        look = style.contours
        self.check_show = QtWidgets.QCheckBox("Show the contour lines")
        self.check_show.setChecked(look.show or not self.original.contours.show)
        from ..processing.contours import LEVEL_MODES
        self.combo_mode = QtWidgets.QComboBox()
        for key, text in LEVEL_MODES.items():
            self.combo_mode.addItem(text, key)
        self.combo_mode.setCurrentIndex(max(0, self.combo_mode.findData(look.mode)))
        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(1, 100)
        self.spin_count.setValue(look.count)
        self.spin_count.setToolTip("Levels evenly spaced strictly between the lowest and the highest value")
        suffix = f" {self.shown_unit}" if self.shown_unit else ""
        self.spin_start = _spin(-1e12, 1e12, 1.0, suffix, "The first level (and every step from it)", 4)
        self.spin_step = _spin(0.0, 1e12, 1.0, suffix, "The step between two levels", 4)
        self.spin_start.setValue(look.start / self.factor)
        self.spin_step.setValue(look.step / self.factor if look.step > 0 else self._default_step())
        self.edit_levels = QtWidgets.QLineEdit(", ".join(f"{v / self.factor:g}" for v in look.levels))
        self.edit_levels.setPlaceholderText("e.g. 0.5, 1, 2")
        self.edit_levels.setToolTip(f"The levels, separated by commas or spaces{f' ({self.shown_unit})' if suffix else ''}")
        self.btn_colour = QtWidgets.QPushButton()
        self.btn_colour.setToolTip("Colour of the lines")
        self._colour = QtGui.QColor(*look.colour)
        self.spin_width = _spin(0.1, 20.0, 0.5, " px", "Width of the lines", 1)
        self.spin_width.setValue(look.width)
        self.combo_style = QtWidgets.QComboBox()
        for key, text in CONTOUR_STYLES.items():
            self.combo_style.addItem(text, key)
        self.combo_style.setCurrentIndex(max(0, self.combo_style.findData(look.style)))
        self.spin_smooth = _spin(0.0, 50.0, 0.5, " px", "A Gaussian smoothing of the map before the lines are traced "
                                 "(noisy maps: smoother lines; 0: none)", 1)
        self.spin_smooth.setValue(look.smooth)
        self.label_info = QtWidgets.QLabel()
        self.label_info.setWordWrap(True)
        self.label_info.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        form = QtWidgets.QFormLayout()
        form.addRow(QtWidgets.QLabel(f"<b>{html.escape(name)}</b>"))
        form.addRow(self.check_show)
        form.addRow("Levels:", self.combo_mode)
        form.addRow("Number:", self.spin_count)
        form.addRow("From:", self.spin_start)
        form.addRow("Step:", self.spin_step)
        form.addRow("Levels:", self.edit_levels)
        form.addRow("Colour:", self.btn_colour)
        form.addRow("Width:", self.spin_width)
        form.addRow("Style:", self.combo_style)
        form.addRow("Smoothing:", self.spin_smooth)
        self.form = form
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.label_info)
        layout.addWidget(buttons)
        self._show_colour()
        self._busy = False
        for widget in (self.combo_mode, self.combo_style):
            widget.currentIndexChanged.connect(self._changed)
        for widget in (self.spin_count, self.spin_start, self.spin_step, self.spin_width, self.spin_smooth):
            widget.valueChanged.connect(self._changed)
        self.check_show.toggled.connect(self._changed)
        self.edit_levels.textChanged.connect(self._changed)
        self.btn_colour.clicked.connect(self._choose_colour)
        self.resize(420, 420)
        self._changed()

    def _default_step(self) -> float:
        finite = self.data[np.isfinite(self.data)]
        if not finite.size or np.ptp(finite) <= 0:
            return 1.0
        return float(f"{np.ptp(finite) / 6 / self.factor:.1g}")

    def look(self) -> ContourLook:
        """The contour lines chosen."""
        levels = []
        for part in self.edit_levels.text().replace(";", ",").replace(",", " ").split():
            try:
                levels.append(float(part) * self.factor)
            except ValueError:
                continue
        return ContourLook(show=self.check_show.isChecked(), mode=self.combo_mode.currentData(),
                           count=self.spin_count.value(), start=self.spin_start.value() * self.factor,
                           step=self.spin_step.value() * self.factor, levels=levels,
                           colour=(self._colour.red(), self._colour.green(), self._colour.blue()),
                           width=self.spin_width.value(), style=self.combo_style.currentData(),
                           smooth=self.spin_smooth.value())

    def draw_style(self) -> ImageDrawStyle:  # (not "style": QWidget.style())
        return dataclasses.replace(self.original.copy(), contours=self.look())

    def _changed(self, *_args) -> None:
        if self._busy:
            return
        mode = self.combo_mode.currentData()
        self.form.setRowVisible(self.spin_count, mode == "count")
        self.form.setRowVisible(self.spin_start, mode == "step")
        self.form.setRowVisible(self.spin_step, mode == "step")
        self.form.setRowVisible(self.edit_levels, mode == "list")
        look = self.look()
        lines = contour_segments_of(self.data, look)
        from ..core.units import format_quantity
        from ..processing.contours import segment_length
        rows = []
        for level, segments in lines[:12]:
            length = segment_length(segments, self.step)
            level_text = format_quantity(level, self.unit, 4) if self.unit else f"{level:.4g}"
            rows.append(f"{level_text}: {format_quantity(length, self.length_unit, 4) if self.length_unit else f'{length:.4g} px'}")
        more = f" (+ {len(lines) - 12} more)" if len(lines) > 12 else ""
        self.label_info.setText(("<b>Levels and the length of their lines</b><br>" + "<br>".join(rows) + more)
                                if rows else "No level within the values of the map")
        if self._apply is not None:
            self._apply(self.draw_style())

    def _show_colour(self) -> None:
        self.btn_colour.setText(self._colour.name())
        dark = self._colour.lightnessF() < 0.5
        self.btn_colour.setStyleSheet(f"background:{self._colour.name()}; color:{'white' if dark else 'black'};")

    def _choose_colour(self) -> None:
        colour = QtWidgets.QColorDialog.getColor(self._colour, self, "Colour of the contour lines")
        if colour.isValid():
            self._colour = colour
            self._show_colour()
            self._changed()

    def reject(self) -> None:
        if self._apply is not None:  # Cancel: the map as before
            self._apply(self.original.copy())
        super().reject()

