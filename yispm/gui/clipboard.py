# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit ▸ Copy... / Paste: put plots and data of the data windows on the clipboard.

* :func:`copy_image`   - a bitmap (Copy of a map, Copy With Scale)
* :func:`copy_plot`    - a graph of curves (Copy): the bitmap and, on Windows,
  the plotted numbers as a BIFF8 workbook (:mod:`.biff`).  Spreadsheets and
  data-analysis programs paste the numbers as columns, presentations and texts the picture
* :func:`copy_vector`  - a vector picture (Copy Enhanced Metafile, Copy Enhanced
  Metafile With Scale): on Windows an EMF (pastes as a scalable picture in
  presentation and drawing programs), on macOS a PDF (:func:`pdf_from_svg_parts`, :mod:`.macos`), SVG elsewhere.
  Axes, numbers,
  labels, curves and the scale bar are vector graphics; a map itself stays a
  picture inside (its data pixels).  No background (transparent on a coloured
  slide), and only the part of the plot where something is drawn
* :func:`copy_scale_bar` - the colour bar of a map alone, as a vector picture
* :func:`copy_text`    - numbers (Copy Data Matrix), tab-separated, so they
  paste into a spreadsheet as a table

Plots are pyqtgraph ``QGraphicsView``s; they are copied as currently displayed
(zoom, contrast, colour map).

Every copy also carries the whole window (dataset + display settings) in the
private format :data:`WINDOW_MIME`, so Edit ▸ Paste in another running copy
of the program opens the same window.  It is produced only when a program
asks for it (:class:`WindowMimeData`), so copying large grids stays fast.
"""

from __future__ import annotations

import contextlib
import html
import io
import re
import struct
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable

import numpy as np
from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

from .. import APP_NAME, __version__
from ..core import serialize
from ..core.data import SPMData
from ..core.units import prefixed_unit
from . import portable

BITMAP_SCALE = 2.0  # "Copy With Scale" renders the plot at twice the screen resolution
# QGraphicsItem.data() key: True for an item only there for the mouse (e.g. the frame of a text chosen on a map), left
# out of copies and saved pictures as the buttons are (:func:`export_look`)
HIDDEN_IN_COPIES = 0x4858
# px: the screen's text has its letters' widths rounded to whole pixels; drawing programs zoomed in... draw the
# fonts' own widths, up to ~½ px wider a letter: the room left beside a vector copy, so that no number is cut off
TEXT_ROOM = 3
WINDOW_MIME = "application/x-yispm-window"
BIFF8_MIME = 'application/x-qt-windows-mime;value="Biff8"'  # Qt's name of the Windows format "Biff8"
_MAGIC = b"YISPM-WINDOW\x00"


# ------------------------------------------------------- window copy / paste
def window_payload(dataset: SPMData, state: dict) -> bytes:
    """Bytes describing a data window: its dataset and display settings."""
    body = serialize.to_bytes(dataset, extra={"state": state, "program_version": __version__})
    return _MAGIC + struct.pack("<Q", len(body)) + body


def read_window_payload(data: bytes) -> tuple[SPMData, dict]:
    """Inverse of :func:`window_payload`: ``(dataset, display settings)``."""
    data = bytes(data)
    if not data.startswith(_MAGIC) or len(data) < len(_MAGIC) + 8:
        raise ValueError("The clipboard does not hold a window of this program")
    (length,) = struct.unpack_from("<Q", data, len(_MAGIC))
    start = len(_MAGIC) + 8
    if len(data) < start + length:
        raise ValueError("The copied window data are incomplete")
    dataset, extra = serialize.from_bytes(data[start:start + length])  # extra bytes may follow (Windows)
    return dataset, extra.get("state", {})


def has_window(mime: QtCore.QMimeData | None) -> bool:
    """True if the clipboard content ``mime`` holds a window of this program."""
    return mime is not None and mime.hasFormat(WINDOW_MIME)


def window_on_clipboard() -> bool:
    """True if the clipboard holds a window of this program (Edit ▸ Paste is possible).

    Asked at each change of the clipboard, just when the programs watching it (Windows' clipboard history...)
    open it to read the new content: on Windows the clipboard is not read then — our own copy is looked at in the
    program, another one by the names of its formats only — else Qt found it in use and printed "qt.qpa.mime:
    Retrying to obtain clipboard."."""
    board = QtGui.QGuiApplication.clipboard()
    if board.ownsClipboard() or QtGui.QGuiApplication.platformName() != "windows":
        return has_window(board.mimeData())
    from . import emf

    return emf.has_format(WINDOW_MIME)


def clipboard_window() -> bytes | None:
    """The window payload on the clipboard, if any."""
    mime = QtGui.QGuiApplication.clipboard().mimeData()
    if not has_window(mime):
        return None
    data = bytes(mime.data(WINDOW_MIME))
    return data or None


class WindowMimeData(QtCore.QMimeData):
    """Clipboard content whose window payload is built only when it is requested."""

    def __init__(self, payload: Callable[[], bytes] | None = None):
        super().__init__()
        self._payload_factory = payload
        self._payload: bytes | None = None

    def formats(self) -> list[str]:
        formats = list(super().formats())
        if self._payload_factory is not None and WINDOW_MIME not in formats:
            formats.append(WINDOW_MIME)
        return formats

    def hasFormat(self, mimetype: str) -> bool:
        return mimetype in self.formats()

    def retrieveData(self, mimetype: str, preferred_type):
        if mimetype == WINDOW_MIME and self._payload_factory is not None:
            if self._payload is None:
                self._payload = self._payload_factory()
            return QtCore.QByteArray(self._payload)
        return super().retrieveData(mimetype, preferred_type)


def _set_clipboard(mime: QtCore.QMimeData) -> None:
    QtGui.QGuiApplication.clipboard().setMimeData(mime)


def _release_qt_copy() -> None:
    """Before the Windows clipboard is written directly: Qt lets go of a copy of ours it still holds (now, while Python
    runs).  Only then — emptying the clipboard is one more change for the programs watching it to read."""
    board = QtGui.QGuiApplication.clipboard()
    if board.ownsClipboard():
        board.clear()


def release_clipboard(hwnd: int | None = None) -> None:
    """Hand our on-demand clipboard content over before the program quits.

    Call it on ``QApplication.aboutToQuit`` (``hwnd``: a window of this
    program, used on Windows).  Two reasons: a clipboard object created from
    Python is deleted twice when the program closes (PySide6), which crashes
    it; and the copy must stay available to other programs afterwards.

    * Windows: every format is written to the Windows clipboard directly.
    * elsewhere: Qt creates the content (``setImage`` / ``setText``) and the
      other formats are added to it.
    """
    board = QtGui.QGuiApplication.clipboard()
    mime = board.mimeData()
    if not isinstance(mime, WindowMimeData):
        return
    extra = {name: bytes(mime.data(name)) for name in (WINDOW_MIME, "image/svg+xml", BIFF8_MIME)
             if name in mime.formats()}
    image = mime.imageData() if mime.hasImage() else None
    text = mime.text() if mime.hasText() else None
    if sys.platform == "win32" and hwnd:
        from . import emf

        formats: dict = {"Biff8" if name == BIFF8_MIME else name: data for name, data in extra.items()}
        if image is not None:
            formats.update({emf.CF_DIB: emf.dib_bytes(image), "PNG": png_bytes(image)})
        if text is not None:
            formats[emf.CF_UNICODETEXT] = emf.text_bytes(text)
        board.clear()  # Qt deletes our object now, while Python still runs
        emf.set_clipboard(hwnd, None, formats)
        return
    if image is not None:
        board.setImage(image)
    elif text is not None:
        board.setText(text)
    else:
        board.clear()
        return
    content = board.mimeData()
    for name, data in extra.items():
        content.setData(name, data)


# ------------------------------------------------------------------ bitmaps
def _scaled_pen(pen: QtGui.QPen, scale: float) -> QtGui.QPen:
    pen = QtGui.QPen(pen)
    pen.setWidthF(max(pen.widthF(), 1.0) * scale)  # width 0 = 1 pixel
    return pen


class _ScaledPenPainter(QtGui.QPainter):
    """A painter that draws fixed-width ("cosmetic") pens ``scale`` times wider.

    pyqtgraph draws curves and lines with cosmetic pens (a width in pixels),
    so a plot rendered ``scale`` times larger would otherwise get hairlines.
    It works for items painted in Python, i.e. pyqtgraph's items.
    """

    def __init__(self, device: QtGui.QPaintDevice, scale: float):
        super().__init__(device)
        self._pen_scale = scale

    def setPen(self, pen):  # noqa: N802 (Qt name)
        if isinstance(pen, QtGui.QPen) and pen.isCosmetic() and self._pen_scale != 1:
            pen = _scaled_pen(pen, self._pen_scale)
        super().setPen(pen)


@contextlib.contextmanager
def export_look(view: QtWidgets.QGraphicsView, scale: float = 1.0):
    """Prepare ``view`` for rendering into a picture.

    Items that are only there for the mouse (the "A" auto-range button, the
    colour bar's contrast handles, items marked :data:`HIDDEN_IN_COPIES`) are hidden, and for ``scale`` > 1 the lines
    pyqtgraph records in advance (axes, ticks, grid) and the symbol sizes are
    scaled like :class:`_ScaledPenPainter` scales the other lines.  The program's colours of the view are those of
    the copies meanwhile (:func:`.graph_colours.copy_colours`: light, whatever the theme — unless chosen otherwise).
    """
    from . import graph_colours

    with graph_colours.copy_colours(view), _export_items(view, scale):
        yield


@contextlib.contextmanager
def _export_items(view: QtWidgets.QGraphicsView, scale: float):
    """:func:`export_look` once the view has the colours of the copies: the items hidden or scaled meanwhile."""
    import pyqtgraph as pg

    hidden, axes, scatters, legends = [], [], [], []
    ignores_transform = QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations
    for item in view.scene().items():
        # (Qt's data(): pyqtgraph's scatter plots have a "data" array of their own)
        marked = QtWidgets.QGraphicsItem.data(item, HIDDEN_IN_COPIES)
        if (isinstance(item, pg.ButtonItem) or marked) and item.isVisible():
            hidden.append(item)
        elif isinstance(item, pg.ColorBarItem):
            region = getattr(item, "region", None)
            if region is not None and region.isVisible():
                hidden.append(region)
        elif isinstance(item, pg.AxisItem) and scale != 1:
            axes.append((item, item._pen, item._tickPen))
            item._pen = _scaled_pen(item.pen(), scale)
            if item._tickPen is not None:
                item._tickPen = _scaled_pen(item.tickPen(), scale)
            item.picture = None  # drawn again with the wider pens
        elif isinstance(item, pg.ScatterPlotItem) and scale != 1:
            scatters.append(item)
            item.setExportMode(True, {"resolutionScale": scale})
        elif isinstance(item, pg.LegendItem) and scale != 1 and item.flags() & ignores_transform:
            legends.append(item)  # it would keep its screen size: enlarge it with the rest
            item.setFlag(ignores_transform, False)
    for item in hidden:
        item.setVisible(False)
    try:
        yield
    finally:
        for item in legends:
            item.setFlag(ignores_transform, True)
        for item in hidden:
            item.setVisible(True)
        for item, pen, tick_pen in axes:
            item._pen, item._tickPen, item.picture = pen, tick_pen, None
        for item in scatters:
            item.setExportMode(False)


def render_view(view: QtWidgets.QGraphicsView, scale: float = BITMAP_SCALE,
                area: QtCore.QRect | None = None, transparent: bool = False) -> QtGui.QImage:
    """The plot as displayed (axes, labels, colour bar), ``scale`` times larger (only the ``area`` part of the
    viewport if given); ``transparent`` (Save As ▸ Transparent background, user's wish): no white around and behind
    the plot — the axes, texts, curves and maps on a transparent page.

    Fonts and line widths grow with the picture, so it looks like the screen.
    """
    area = view.viewport().rect() if area is None else area
    image = QtGui.QImage(max(1, round(area.width() * scale)), max(1, round(area.height() * scale)),
                         QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.GlobalColor.transparent if transparent else QtGui.QColor("white"))
    with export_look(view, scale), (_no_background(view) if transparent else contextlib.nullcontext()):
        painter = _ScaledPenPainter(image, scale)
        painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing
                               | QtGui.QPainter.RenderHint.TextAntialiasing)
        view.render(painter, QtCore.QRectF(image.rect()), area)
        painter.end()
    return image


def png_bytes(image: QtGui.QImage) -> bytes:
    """``image`` as a PNG file (bytes)."""
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def copy_image(image: QtGui.QImage, payload: Callable[[], bytes] | None = None) -> None:
    """Copy a picture (and, optionally, the window it comes from)."""
    mime = WindowMimeData(payload)
    mime.setImageData(image)
    _set_clipboard(mime)


def copy_plot(image: QtGui.QImage, table: np.ndarray, payload: Callable[[], bytes] | None = None) -> bool:
    """Copy a graph of curves: its picture and, on Windows, its numbers (``table``: rows × columns).

    The numbers go on the clipboard as a spreadsheet workbook ("Biff8"), not as
    text: spreadsheets paste them as columns, while presentation programs,
    texts and other programs without tables ignore them and paste the
    picture (with text, a presentation would paste text instead of the picture).
    Returns whether the numbers are included (a BIFF8 sheet holds at
    most 65536 rows × 256 columns).
    """
    from . import biff

    mime = WindowMimeData(payload)
    mime.setImageData(image)
    included = sys.platform == "win32" and biff.fits(np.shape(table))
    if included:
        mime.setData(BIFF8_MIME, biff.workbook(table))
    _set_clipboard(mime)
    return included


# ------------------------------------------------------------------ vectors
@contextlib.contextmanager
def _no_background(view: QtWidgets.QGraphicsView):
    """Meanwhile ``view`` paints no background: vector pictures are transparent around the plot (a white rectangle
    on a coloured slide, and over the axis lines on the edges of a plot area, otherwise)."""
    brush = view.backgroundBrush()
    view.setBackgroundBrush(QtGui.QBrush(QtCore.Qt.BrushStyle.NoBrush))
    try:
        yield
    finally:
        view.setBackgroundBrush(brush)


# -------------------------------------------------- the pieces of a text line in vector copies
#: The font families Qt writes for its generic fonts, as Windows (and the metafiles of :mod:`.emf`) draw them
GENERIC_FONTS = {"sans serif": "Arial", "sans-serif": "Arial", "serif": "Times New Roman",
                 "monospace": "Consolas", "ms shell dlg 2": "Segoe UI"}
_RUN_SCALE = 20  # the advances measured at this many times a font's size (QFont's pixel sizes are whole numbers)
_SVG_GROUP = re.compile(r"(<g\b[^>]*>)(.*?)(</g>)", re.S)
_SVG_TEXT = re.compile(r"<text\b([^>]*)>(.*?)</text>", re.S)
_SVG_ATTRIBUTE = re.compile(r'([\w:-]+)="([^"]*)"')


def run_advance(text: str, family: str, size: float, weight: int = 400, italic: bool = False) -> float:
    """How far ``text`` goes in ``family`` at ``size`` pixels: its width in the font's design (not fitted to the
    screen's pixels) — as drawing programs and metafiles lay it out."""
    font = QtGui.QFont(GENERIC_FONTS.get(family.lower(), family))
    font.setPixelSize(max(1, round(size * _RUN_SCALE)))
    font.setBold(weight >= 600)
    font.setItalic(italic)
    font.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)
    return QtGui.QFontMetricsF(font).horizontalAdvance(text) / _RUN_SCALE


def _number(value: str | None, default: float | None = None) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def joined_text_runs(svg: bytes) -> bytes:
    """``svg`` (Qt's) with the pieces of each line of a text joined: a text whose words differ in style (italic,
    bold, a subscript… — e.g. "d<i>I</i>/d<i>V</i>") is written as one ``<text>`` per piece, each placed where the
    screen shows it — after the piece before it as wide as the screen's pixels make it (rounded at each letter: a few
    pixels more or less than its true width over a long piece).  Drawing programs and metafiles draw each piece as
    wide as the font makes it, so a gap opened before the next piece (Inkscape took it for a space: "d I/dV") or the
    pieces overlapped.  Here each piece after the first begins where the one before it ends, measured as they draw it
    (:func:`run_advance`).  A piece continues the one before it when it is in the same group (the same text item),
    in another style, on the same line (a subscript or superscript too) and begins about where it ends."""
    text = svg.decode("utf-8")
    if "<text" not in text:
        return svg

    def group(match: re.Match) -> str:
        defaults = dict(_SVG_ATTRIBUTE.findall(match.group(1)))
        previous = None  # (its x, where it ends, y, size, style)

        def piece(found: re.Match) -> str:
            nonlocal previous
            attributes = {**defaults, **dict(_SVG_ATTRIBUTE.findall(found.group(1)))}
            x, y = _number(attributes.get("x")), _number(attributes.get("y"))
            size = _number(attributes.get("font-size"), 12.0) or 12.0
            content = html.unescape(re.sub(r"<[^>]*>", "", found.group(2)))
            family = attributes.get("font-family", "").strip("'\"")
            weight_text = attributes.get("font-weight", "400")
            weight = int(weight_text) if weight_text.isdigit() else (700 if weight_text == "bold" else 400)
            italic = attributes.get("font-style") in ("italic", "oblique")
            style = (family, size, weight, italic, attributes.get("fill"))
            if x is None or y is None:  # (several positions, or none: left as it is)
                previous = None
                return found.group(0)
            written = found.group(0)
            if previous is not None:
                start, end, line_y, line_size, line_style = previous
                reach = max(size, line_size)
                if (style != line_style and abs(y - line_y) <= 0.6 * reach and x > start
                        and abs(x - end) <= 0.5 * reach + 0.1 * (end - start)):
                    x = end
                    value = f"{x:.3f}".rstrip("0").rstrip(".")
                    written = found.group(0).replace(f' x="{attributes["x"]}"', f' x="{value}"', 1)
            previous = (x, x + run_advance(content, family, size, weight, italic), y, size, style)
            return written

        return match.group(1) + _SVG_TEXT.sub(piece, match.group(2)) + match.group(3)

    return _SVG_GROUP.sub(group, text).encode("utf-8")


def view_svg(view: QtWidgets.QGraphicsView, source: QtCore.QRect | None = None,
             area: QtCore.QRect | None = None) -> bytes:
    """SVG of the plot as displayed, without the view's background: the ``area`` part of the viewport (default: all
    of it; its top left corner the origin of the SVG), of which only the ``source`` part is drawn if given.

    Note: Qt's SVG generator does not record clipping; :func:`vector_parts`
    takes care of the plot areas.
    """
    area = view.viewport().rect() if area is None else area
    source = area if source is None else source
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    generator = QtSvg.QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(area.size())
    generator.setViewBox(QtCore.QRect(QtCore.QPoint(0, 0), area.size()))
    resolution = round(view.logicalDpiX())
    generator.setResolution(resolution)  # fonts in points -> same pixel size as on screen
    generator.setTitle(f"{APP_NAME} plot")
    painter = QtGui.QPainter(generator)
    with _no_background(view):
        view.render(painter, QtCore.QRectF(source.translated(-area.topLeft())), source)
    painter.end()
    svg = physical_size(bytes(buffer.data()), area.width(), area.height(), resolution)
    return joined_text_runs(svg)  # ("d<i>I</i>/d<i>V</i>": no gap between its pieces)


def physical_size(svg: bytes, width: float, height: float, resolution: int,
                  dpi: float = portable.FIGURE_DPI) -> bytes:
    """Qt's SVG of a ``width × height`` pixel picture, written at ``resolution`` dots per inch (the screen's, which
    its fonts in points were turned into pixels with), given the size of ``dpi`` pixels per inch (the figures': 96) —
    on macOS (72 dots per inch) it was a third larger.  The SVG itself where the two are the same (Windows, Linux)."""
    if resolution == round(dpi):
        return svg
    size = f'<svg width="{width / dpi * 25.4:.3f}mm" height="{height / dpi * 25.4:.3f}mm"'.encode()
    return re.sub(rb'<svg width="[^"]*" height="[^"]*"', size, svg, count=1)


def _view_boxes(view: QtWidgets.QGraphicsView) -> list:
    import pyqtgraph as pg

    return [item for item in view.scene().items()
            if isinstance(item, pg.ViewBox) and item.isVisible() and item.effectiveOpacity() > 0]


@contextlib.contextmanager
def _transparent(items: list[QtWidgets.QGraphicsItem]):
    """Meanwhile ``items`` (and their children) are not drawn: made transparent, not hidden — the layout of the plot
    stays as it is, and a legend still draws the sample of a curve (not the icon of a hidden one)."""
    changed = [(item, item.opacity()) for item in items if item.opacity() > 0]
    for item, _opacity in changed:
        item.setOpacity(0.0)
    try:
        yield
    finally:
        for item, opacity in changed:
            item.setOpacity(opacity)


def other_items(view: QtWidgets.QGraphicsView, *items: QtWidgets.QGraphicsItem) -> list[QtWidgets.QGraphicsItem]:
    """The items of ``view`` but ``items``, their children and the items holding them."""
    return [other for other in view.scene().items()
            if not any(other is item or item.isAncestorOf(other) or other.isAncestorOf(item) for item in items)]


def _contents(box) -> list[QtWidgets.QGraphicsItem]:
    """What a pyqtgraph ``ViewBox`` shows inside its plot area: its items and its background (if it has a colour)."""
    return [box.childGroup, box.background]


def plot_area(view: QtWidgets.QGraphicsView, box) -> QtCore.QRectF:
    """The plot area of a pyqtgraph ``ViewBox`` in viewport pixels, exactly: where its range is shown, the lines of
    the frame drawn on its edges (its bounding rectangle is half a pixel wider and higher, for a border)."""
    return view.viewportTransform().mapRect(box.mapRectToScene(box.rect()))


def drawn_rect(view: QtWidgets.QGraphicsView, leave_out: list[QtWidgets.QGraphicsItem] = (),
               margin: int = 3) -> QtCore.QRect:
    """The part of the viewport where the plot draws something — its background, the items ``leave_out`` (and their
    children), the buttons and the colour bar's contrast handles aside —, ``margin`` pixels wider (and
    :data:`TEXT_ROOM` more on the left and right): what a vector copy holds, without the empty room around the plot
    (wide beside a map with true proportions)."""
    viewport = view.viewport().rect()
    image = QtGui.QImage(viewport.size(), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    with export_look(view), _transparent(list(leave_out)), _no_background(view):
        painter = QtGui.QPainter(image)
        painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        view.render(painter, QtCore.QRectF(image.rect()), viewport)
        painter.end()
    alpha = image.convertToFormat(QtGui.QImage.Format.Format_Alpha8)
    pixels = np.frombuffer(alpha.constBits(), np.uint8).reshape(alpha.height(), alpha.bytesPerLine())
    pixels = pixels[:, :alpha.width()]
    rows, columns = np.flatnonzero(pixels.any(axis=1)), np.flatnonzero(pixels.any(axis=0))
    if not rows.size:
        return viewport
    drawn = QtCore.QRect(QtCore.QPoint(int(columns[0]), int(rows[0])), QtCore.QPoint(int(columns[-1]), int(rows[-1])))
    side = margin + TEXT_ROOM
    return drawn.adjusted(-side, -margin, side, margin).intersected(viewport)


def vector_parts(view: QtWidgets.QGraphicsView,
                 area: QtCore.QRect | None = None) -> list[tuple[bytes, QtCore.QRectF | None]]:
    """The plot as SVG pieces ``(svg, clip rectangle or None)``, drawn in order, without the view's background.

    First the contents of each plot area alone, clipped to it (:func:`plot_area`: cut on the middle of the frame's
    lines), so that zoomed curves and a map's edges do not run over the axes, then everything else over them (axes,
    labels, legend...), as on screen: the frame of a map is drawn over the map's edges
    (and nothing is drawn twice).  The buttons and the contrast handles of the
    colour bar are left out.  ``area``: only that part of the viewport, its top
    left corner the origin of the pieces (default: all of it).
    """
    area = view.viewport().rect() if area is None else area
    boxes = _view_boxes(view)
    parts = []
    with export_look(view):
        for box in boxes:
            clip = plot_area(view, box).intersected(QtCore.QRectF(area))
            if not clip.isEmpty():
                with _transparent(other_items(view, *_contents(box))):
                    parts.append((view_svg(view, clip.toAlignedRect(), area),
                                  clip.translated(-QtCore.QPointF(area.topLeft()))))
        with _transparent([item for box in boxes for item in _contents(box)]):
            parts.append((view_svg(view, area=area), None))
    return parts


def view_vector(view: QtWidgets.QGraphicsView, area: QtCore.QRect | None = None,
                leave_out: list[QtWidgets.QGraphicsItem] = ()) -> tuple[list, tuple[int, int], QtGui.QImage]:
    """The plot as displayed for a vector copy, without the items ``leave_out`` (e.g. a map's colour bar): its SVG
    pieces (:func:`vector_parts`) of the ``area`` part of the viewport — by default where something is drawn
    (:func:`drawn_rect`) —, their size and the same as a bitmap (see :func:`copy_vector`)."""
    with _transparent(list(leave_out)):
        area = drawn_rect(view) if area is None else area
        return vector_parts(view, area), (area.width(), area.height()), render_view(view, area=area)


SVG_NS, XLINK_NS = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"


def combined_svg(parts: list[tuple[bytes, QtCore.QRectF | None]], width: float, height: float,
                 dpi: float = 96.0) -> bytes:
    """One SVG document of the pieces of :func:`vector_parts` (``width × height`` pixels, ``dpi`` per inch), each one
    clipped to its rectangle — Qt's SVG generator records no clipping — for programs reading SVG."""
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)
    root = ET.Element(f"{{{SVG_NS}}}svg", {"version": "1.1", "width": f"{width / dpi * 25.4:.3f}mm",
                                           "height": f"{height / dpi * 25.4:.3f}mm",
                                           "viewBox": f"0 0 {width:g} {height:g}"})
    ET.SubElement(root, f"{{{SVG_NS}}}title").text = f"{APP_NAME} plot"
    defs = ET.SubElement(root, f"{{{SVG_NS}}}defs")
    for k, (svg, clip) in enumerate(parts):
        text = svg.decode("utf-8")  # the ids of each piece (gradients...) made unique in the document
        text = re.sub(r'\bid="([^"]+)"', lambda m: f'id="p{k}_{m.group(1)}"', text)
        text = re.sub(r"url\(#([^)\s]+)\)", lambda m: f"url(#p{k}_{m.group(1)})", text)
        text = re.sub(r'href="#([^"]+)"', lambda m: f'href="#p{k}_{m.group(1)}"', text)
        group = ET.SubElement(root, f"{{{SVG_NS}}}g")
        if clip is not None:
            clip_path = ET.SubElement(defs, f"{{{SVG_NS}}}clipPath", {"id": f"clip{k}"})
            ET.SubElement(clip_path, f"{{{SVG_NS}}}rect",
                          {"x": f"{clip.left():g}", "y": f"{clip.top():g}", "width": f"{clip.width():g}",
                           "height": f"{clip.height():g}"})
            group.set("clip-path", f"url(#clip{k})")
        for child in ET.fromstring(text.encode("utf-8")):
            if child.tag not in (f"{{{SVG_NS}}}title", f"{{{SVG_NS}}}desc"):
                group.append(child)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def picture_parts(picture: QtGui.QImage, width: int, height: int,
                  overlay: Callable[[QtGui.QPainter, QtCore.QRectF], None] | None = None,
                  dpi: float = 96.0) -> list[tuple[bytes, QtCore.QRect | None]]:
    """A picture (e.g. an STM map: a bitmap inside) ``width × height`` pixels large with, as vector graphics,
    ``overlay(painter, rect)`` drawn over it (e.g. its scale bar), as SVG pieces (see :func:`vector_parts`)."""
    def paint(painter: QtGui.QPainter) -> None:
        rect = QtCore.QRectF(0, 0, width, height)
        painter.drawImage(rect, picture)
        if overlay is not None:
            overlay(painter, rect)

    return [(drawing_svg(paint, width, height, round(dpi)), None)]


def copy_scale_bar(view: QtWidgets.QGraphicsView, rect: QtCore.QRect, window: QtWidgets.QWidget,
                   bar: QtWidgets.QGraphicsItem, payload: Callable[[], bytes] | None = None) -> str:
    """Copy the colour scale bar ``bar`` (a graphics item of ``view``) alone as a vector picture of the ``rect`` part
    of the viewport: nothing else of the view (the map, its axes), no background, nor the bar's contrast handles.

    Windows: an Enhanced Metafile — ticks, numbers and label stay editable
    vector objects (e.g. in a drawing or presentation program), the colour gradient is a
    picture inside it.  macOS: a PDF (:func:`copy_on_mac`).  Elsewhere: SVG.
    """
    with export_look(view), _transparent(other_items(view, bar)):
        svg = view_svg(view, area=rect)
        image = render_view(view, area=rect) if not portable.WINDOWS else None
    if portable.MAC:
        kind = copy_on_mac([(svg, None)], rect.width(), rect.height(), image, payload, svg)
        if kind is not None:
            return kind
    if portable.WINDOWS:
        from . import emf

        data = emf.emf_from_svg_parts([(svg, None)], rect.width(), rect.height(), dpi=view.logicalDpiX())
        extra = {WINDOW_MIME: payload()} if payload is not None else {}
        _release_qt_copy()
        emf.set_clipboard(int(window.winId()), data, extra)
        return "Enhanced Metafile"
    mime = WindowMimeData(payload)
    mime.setData("image/svg+xml", svg)
    mime.setImageData(image)
    _set_clipboard(mime)
    return "SVG"


def drawing_svg(paint: Callable[[QtGui.QPainter], None], width: int, height: int, dpi: int = 96) -> bytes:
    """SVG of what ``paint(painter)`` draws in a ``width × height`` pixel picture, ``dpi`` pixels per inch."""
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    generator = QtSvg.QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(QtCore.QSize(width, height))
    generator.setViewBox(QtCore.QRect(0, 0, width, height))
    resolution = round(portable.font_dpi())  # (its fonts as on screen; its size, ``dpi``: physical_size)
    generator.setResolution(resolution)
    painter = QtGui.QPainter(generator)
    paint(painter)
    painter.end()
    return joined_text_runs(physical_size(bytes(buffer.data()), width, height, resolution, dpi))


def copy_drawing(paint: Callable[[QtGui.QPainter], None], width: int, height: int,
                 window: QtWidgets.QWidget) -> str:
    """Copy what ``paint(painter)`` draws (``width × height`` pixels) as vector graphics; return the format.

    Windows: an Enhanced Metafile — presentation and drawing programs paste it as shapes and text to edit
    (Ungroup) — with the same drawing as SVG.  macOS: a PDF and a bitmap (:func:`copy_on_mac`).  Elsewhere: SVG and a
    bitmap.
    """
    svg = drawing_svg(paint, width, height)
    if portable.WINDOWS:
        from . import emf

        data = emf.emf_from_svg_parts([(svg, None)], width, height)
        _release_qt_copy()
        emf.set_clipboard(int(window.winId()), data, {"image/svg+xml": svg})
        return "Enhanced Metafile"
    image = QtGui.QImage(width * 2, height * 2, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(image)
    painter.scale(2, 2)
    paint(painter)
    painter.end()
    if portable.MAC:
        kind = copy_on_mac([(svg, None)], width, height, image, None, svg)
        if kind is not None:
            return kind
    mime = WindowMimeData(None)
    mime.setData("image/svg+xml", svg)
    mime.setImageData(image)
    _set_clipboard(mime)
    return "SVG"


def image_svg(image: QtGui.QImage, width: float, height: float, dpi: int = 96) -> bytes:
    """SVG holding only ``image``, ``width × height`` pixels large (``dpi`` pixels per inch)."""
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    generator = QtSvg.QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(QtCore.QSize(round(width), round(height)))
    generator.setViewBox(QtCore.QRectF(0, 0, width, height))
    generator.setResolution(dpi)
    painter = QtGui.QPainter(generator)
    painter.drawImage(QtCore.QRectF(0, 0, width, height), image)
    painter.end()
    return bytes(buffer.data())


def copy_vector(view: QtWidgets.QGraphicsView, window: QtWidgets.QWidget,
                payload: Callable[[], bytes] | None = None,
                parts: list[tuple[bytes, QtCore.QRect | None]] | None = None, size: tuple[int, int] | None = None,
                image: QtGui.QImage | None = None) -> str:
    """Copy as a vector picture; return a description of the format used.

    Default: the plot as displayed (:func:`view_vector`: axes, numbers, labels,
    curves as vector graphics, a map a picture inside; around what is drawn, no
    background).  Else the SVG ``parts`` of ``size`` = (width, height) pixels (e.g.
    a map alone with its scale bar, :func:`picture_parts`), ``image`` the same as
    a bitmap (other systems).

    Windows: an Enhanced Metafile alone — presentation, text and drawing programs
    paste it as vector graphics (Ungroup: shapes and text to edit).  No
    SVG with it: a presentation program would take that instead and draw its clipped plot area
    black.  macOS: a PDF and a bitmap (:func:`copy_on_mac`).  Elsewhere: SVG (:func:`combined_svg`) and a bitmap.
    """
    dpi = view.logicalDpiX()
    if parts is None:
        parts, size, image = view_vector(view)
    width, height = size
    if portable.WINDOWS:
        from . import emf

        data = emf.emf_from_svg_parts(parts, width, height, dpi=dpi)
        extra = {WINDOW_MIME: payload()} if payload is not None else {}
        _release_qt_copy()
        emf.set_clipboard(int(window.winId()), data, extra)
        return "Enhanced Metafile"
    svg = combined_svg(parts, width, height, portable.FIGURE_DPI)  # (96 px per inch)
    image = image if image is not None else render_view(view)
    if portable.MAC:
        kind = copy_on_mac(parts, width, height, image, payload, svg)
        if kind is not None:
            return kind
    mime = WindowMimeData(payload)
    mime.setData("image/svg+xml", svg)
    mime.setImageData(image)
    _set_clipboard(mime)
    return "SVG"


def pdf_from_svg_parts(parts: list[tuple[bytes, QtCore.QRectF | QtCore.QRect | None]], width: float, height: float,
                       title: str = f"{APP_NAME} plot") -> bytes:
    """A one-page PDF (bytes) of SVG pieces ``(svg, clip rectangle or None)`` of ``width × height`` pixels (96 per
    inch, :data:`.portable.FIGURE_DPI`, as the other vector copies): the vector graphics of the clipboard on macOS, as
    an Enhanced Metafile is on Windows (:func:`.emf.emf_from_svg_parts`, from the same pieces).  Each piece is drawn
    by Qt's SVG renderer, cut to its rectangle; lines and texts stay vector graphics (texts: their fonts in the PDF), a
    map a picture inside."""
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    writer = QtGui.QPdfWriter(buffer)
    writer.setCreator(f"{APP_NAME} {__version__}")
    writer.setTitle(title)
    writer.setResolution(round(portable.FIGURE_DPI))  # (1 unit = 1 pixel of the picture)
    points = QtCore.QSizeF(width * 72 / portable.FIGURE_DPI, height * 72 / portable.FIGURE_DPI)
    writer.setPageSize(QtGui.QPageSize(points, QtGui.QPageSize.Unit.Point, "",
                                       QtGui.QPageSize.SizeMatchPolicy.ExactMatch))
    writer.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0))
    painter = QtGui.QPainter()
    if not painter.begin(writer):
        raise OSError("Could not make the PDF picture")
    try:
        painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        target = QtCore.QRectF(0, 0, width, height)
        for svg, clip in parts:
            painter.save()
            if clip is not None:
                painter.setClipRect(QtCore.QRectF(clip))
            QtSvg.QSvgRenderer(QtCore.QByteArray(svg)).render(painter, target)
            painter.restore()
    finally:
        painter.end()
    return bytes(buffer.data())


def copy_on_mac(parts: list[tuple[bytes, QtCore.QRectF | QtCore.QRect | None]], width: float, height: float,
                image: QtGui.QImage, payload: Callable[[], bytes] | None, svg: bytes) -> str | None:
    """macOS (user's wish: vector graphics pasted as such there too): the copy written on the clipboard itself
    (:func:`.macos.set_pasteboard`; Qt cannot name a PDF for other programs) — the picture as a PDF
    (:func:`pdf_from_svg_parts`), which presentation, text and drawing programs paste as vector graphics, and as a
    bitmap (for the others); with the window (Edit ▸ Paste) and the SVG under the names Qt reads them by.  "PDF";
    None if the clipboard did not take it (the caller then copies through Qt, as before: SVG)."""
    from . import macos

    formats = {macos.PDF_TYPE: pdf_from_svg_parts(parts, width, height), macos.PNG_TYPE: png_bytes(image),
               macos.qt_type("image/svg+xml"): svg}
    if payload is not None:
        formats[macos.qt_type(WINDOW_MIME)] = payload()
    _release_qt_copy()
    if not macos.set_pasteboard(formats):
        return None
    # Qt learns of a change of the clipboard made without it only when the program is next activated: Edit ▸ Paste
    # (:meth:`.MainWindow._update_paste_action`) told now
    QtGui.QGuiApplication.clipboard().dataChanged.emit()
    return "PDF"


# -------------------------------------------------------------------- numbers
def _scaled(values: np.ndarray, unit: str) -> tuple[np.ndarray, str]:
    """Values in a readable prefixed unit (nm, pA...)."""
    finite = np.abs(values[np.isfinite(values)])
    factor, shown = prefixed_unit(float(finite.max()) if finite.size else 0.0, unit)
    return values / factor, shown


def matrix_text(data: np.ndarray, unit: str, digits: int = 6) -> tuple[str, str]:
    """A 2D array as tab-separated rows (no header); returns (text, unit used).

    ``digits``: significant digits (files use more than the clipboard, so that
    small details on a large offset are kept).
    """
    values, shown = _scaled(np.asarray(data, dtype=float), unit)
    buffer = io.StringIO()
    np.savetxt(buffer, values, fmt=f"%.{digits}g", delimiter="\t")
    return buffer.getvalue(), shown


def _scaled_columns(columns: list[tuple[str, str, np.ndarray]]) -> tuple[list[str], list[np.ndarray]]:
    """Column labels "name (prefixed unit)" and the values in those units, as plotted."""
    labels, scaled = [], []
    for name, unit, values in columns:
        values, shown = _scaled(np.asarray(values, dtype=float), unit)
        labels.append(f"{name} ({shown})" if shown else name)
        scaled.append(values)
    return labels, scaled


def columns_text(columns: list[tuple[str, str, np.ndarray]], digits: int = 6, header: bool = True) -> str:
    """Columns (name, unit, values) as a tab-separated table.

    With ``header`` the first line holds the names and units (files); without
    it the text is only the numbers (Edit ▸ Copy Data Matrix).
    """
    labels, scaled = _scaled_columns(columns)
    length = max((len(v) for v in scaled), default=0)
    table = np.full((length, len(scaled)), np.nan)
    for k, values in enumerate(scaled):
        table[:len(values), k] = values
    buffer = io.StringIO()
    np.savetxt(buffer, table, fmt=f"%.{digits}g", delimiter="\t",
               header="\t".join(labels) if header else "", comments="")
    return buffer.getvalue()


def curve_data(columns: list[tuple[str, str, np.ndarray]], description: str, digits: int = 6,
               header: bool = True) -> tuple[str, str]:
    """``(text, description)`` of plotted curves, for the windows' ``data_text``.

    Without a header line the copied text is only the numbers; the column
    names and units then go into the description (shown in the status bar).
    """
    text = columns_text(columns, digits, header)
    if not header:
        labels = _scaled_columns(columns)[0]
        if len(labels) > 4:  # e.g. a waterfall: one column per spectrum
            labels = [labels[0], labels[1], "…", labels[-1]]
        description = f"{description}: {', '.join(labels)}"
    return text, description


def text_table(text: str) -> np.ndarray:
    """The numbers of a tab-separated table without header line (as from ``data_text``), rows × columns."""
    if not text.strip():
        return np.empty((0, 0))
    return np.loadtxt(io.StringIO(text), delimiter="\t", ndmin=2)


def copy_text(text: str, payload: Callable[[], bytes] | None = None) -> None:
    """Copy text (and, optionally, the window it comes from)."""
    mime = WindowMimeData(payload)
    mime.setText(text)
    _set_clipboard(mime)
