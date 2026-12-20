# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Save As...: save the active plot of a data window to a file.

* pictures: PNG, TIFF and JPEG at a chosen resolution (dpi), SVG, PDF and (Windows) EMF — an Enhanced Metafile,
  user's wish: the vector picture of Copy Enhanced Metafile, as a file — as vector graphics.  Maps (images, grid and
  line maps) are saved alone or as displayed, with axes and colour bar.
* numbers: a map as a data matrix (with or without a header), curves as
  columns (``.dat`` / ``.txt``, with a header or the numbers alone); what a
  header holds is chosen in Header contents (:mod:`.header_fields`)
* "SPM processed data": the whole window in this program's format
  (``.yidata``) with its processing applied to the data
  (:meth:`.DataWindow.processed_dataset`); it opens again with File ▸ Open.
* "Movie" (movie windows): the movie file (``.mpp``) — its frames and the
  window's settings (processing, colours, delay).

Sizes: plots are 96 pixels per inch on screen (Qt's device-independent
pixels).  A picture keeps its on-screen size in cm; at 300 dpi it has 300/96
times more pixels, with fonts and lines enlarged alike.

To add a format: define a :class:`SaveFormat`, add it in :func:`formats_for`
and write it in :func:`save`.
"""

from __future__ import annotations

import dataclasses
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .. import APP_NAME, __version__
from ..core import session
from ..io import nexus
from ..core.units import format_quantity, prefixed_unit
from . import clipboard, portable

if TYPE_CHECKING:  # (header_fields imports this module)
    from .header_fields import HeaderFields

SCREEN_DPI = 96.0
MAX_PIXELS = 200_000_000  # larger pictures need too much memory
FILE_DIGITS = 9  # significant digits in data files (fine details on a large offset are kept)
MATRIX_SIGNATURE = f"{APP_NAME} data matrix"  # first header line (see io/native.py)
CURVES_SIGNATURE = f"{APP_NAME} curve data"


@dataclass(frozen=True)
class SaveFormat:
    key: str
    label: str
    extensions: tuple[str, ...]
    kind: str  # "raster", "vector", "matrix", "curves" or "processed"
    header: bool = True  # (data files) a header — "#" lines, the columns' names — before the numbers
    former: tuple[str, ...] = ()  # labels it had before (a file type chosen then is found again)

    @property
    def filter(self) -> str:
        """Entry of the file type list of the Save As dialog."""
        return self._filter(self.label)

    @property
    def data_header(self) -> bool:
        """Numbers with a header (a data matrix, curve data): what the header holds is chosen (Header contents,
        :mod:`.header_fields`)."""
        return self.kind in ("matrix", "curves") and self.header

    @property
    def former_filters(self) -> tuple[str, ...]:
        return tuple(self._filter(label) for label in self.former)

    def _filter(self, label: str) -> str:
        return f"{label} ({' '.join('*' + e for e in self.extensions)})"


PNG = SaveFormat("png", "PNG image", (".png",), "raster")
TIFF = SaveFormat("tiff", "TIFF image", (".tiff", ".tif"), "raster")
JPEG = SaveFormat("jpeg", "JPEG image", (".jpg", ".jpeg"), "raster")
SVG = SaveFormat("svg", "SVG vector graphics", (".svg",), "vector")
PDF = SaveFormat("pdf", "PDF document", (".pdf",), "vector")
EMF = SaveFormat("emf", "Enhanced Metafile", (".emf",), "vector")  # (Windows: written with its graphics library)
MATRIX = SaveFormat("matrix", "Data matrix with header", (".txt", ".dat", ".matrix"), "matrix")
MATRIX_PLAIN = SaveFormat("matrix_plain", "Data matrix without header", (".txt", ".dat", ".matrix"), "matrix",
                          header=False)
# Curves: with a header (the "#" lines and the columns' names), or the numbers alone (user's wish), each as .dat or
# .txt
CURVES_DAT = SaveFormat("curves_dat", "Curve data with header", (".dat",), "curves", former=("Curve data",))
CURVES_TXT = SaveFormat("curves_txt", "Curve data with header, text", (".txt",), "curves",
                        former=("Curve data, text",))
CURVES_DAT_PLAIN = SaveFormat("curves_dat_plain", "Curve data without header", (".dat",), "curves", header=False)
CURVES_TXT_PLAIN = SaveFormat("curves_txt_plain", "Curve data without header, text", (".txt",), "curves",
                              header=False)
PROCESSED = SaveFormat("processed", "SPM processed data", (session.DATA_EXTENSION,), "processed")
# HDF5 / NeXus (user's wish): the processed data for other programs (MATLAB, Python, Origin…) — an option beside the
# program's own format, which stays the default (its look and editable processing are kept only there)
NEXUS = SaveFormat("nexus", "HDF5 / NeXus", nexus.EXTENSIONS, "processed")
MOVIE = SaveFormat("movie", "Movie", (session.MOVIE_EXTENSION,), "movie")
PICTURES = (PNG, TIFF, JPEG, SVG, PDF, *([EMF] if sys.platform == "win32" else []))
TRANSPARENT_FORMATS = (PNG, TIFF)  # Save As ▸ Transparent background (user's wish): JPEG has none
_QT_FORMATS = {"png": b"png", "tiff": b"tiff", "jpeg": b"jpeg"}


def formats_for(is_map: bool, movie: bool = False) -> list[SaveFormat]:
    """The formats offered for a map (image, grid or line map) or for curves; ``movie``: a movie window (its
    movie file first; the pictures and numbers: the frame shown)."""
    numbers = [MATRIX, MATRIX_PLAIN] if is_map else [CURVES_DAT, CURVES_TXT, CURVES_DAT_PLAIN, CURVES_TXT_PLAIN]
    return [*([MOVIE] if movie else []), *PICTURES, *numbers, PROCESSED, NEXUS]


def find_filter(stored: str | None, formats: list[SaveFormat]) -> str:
    """The entry of ``formats`` a stored file type means (also by a label it had before); else the first one."""
    return next((f.filter for f in formats if stored in (f.filter, *f.former_filters)), formats[0].filter)


def choose_format(path: Path, selected_filter: str, formats: list[SaveFormat]) -> tuple[Path, SaveFormat]:
    """The format and file name to use: a known extension typed in the name wins
    over the selected file type — of the same kind, with a header or without one as the type selected (curve data
    without header typed ".txt": its text one) —; without one, the type's extension is added."""
    path = Path(path)
    chosen = next((f for f in formats if f.filter == selected_filter), formats[0])
    suffix = path.suffix.lower()
    if suffix not in chosen.extensions:
        typed = next((f for f in formats if suffix in f.extensions and (f.kind, f.header) == (chosen.kind,
                                                                                               chosen.header)),
                     None) or next((f for f in formats if suffix in f.extensions), None)
        if typed is not None:
            chosen = typed
        else:
            path = path.with_name(path.name + chosen.extensions[0])
    return path, chosen


def file_stem(name: str) -> str:
    """A file name (without extension) made from a window title."""
    stem = Path(name).stem if Path(name).suffix else name
    return session.not_reserved(re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem).strip(" .") or "data")


# ------------------------------------------------------------------ pictures
def picture_size(plot: QtWidgets.QGraphicsView, map_only: bool) -> QtCore.QSizeF:
    """Size of the saved picture on screen, in pixels (96 per inch)."""
    return plot.shown_size() if map_only else QtCore.QSizeF(plot.viewport().size())


def pixel_size(plot: QtWidgets.QGraphicsView, map_only: bool, dpi: float) -> tuple[int, int]:
    size = picture_size(plot, map_only)
    scale = dpi / SCREEN_DPI
    return max(1, round(size.width() * scale)), max(1, round(size.height() * scale))


def raster_picture(plot: QtWidgets.QGraphicsView, map_only: bool, dpi: float, transparent: bool = False
                   ) -> QtGui.QImage:
    """The plot (or its map alone) at ``dpi`` pixels per inch, the resolution stored in the image; ``transparent``
    (user's wish): the plot as displayed on a transparent page, not a white one (a map alone: its points without data
    are transparent anyway)."""
    width, height = pixel_size(plot, map_only, dpi)
    if width * height > MAX_PIXELS:
        raise ValueError(f"The picture would have {width} × {height} pixels: choose a lower resolution")
    if map_only:
        source = plot.map_image(min_size=0)
        # enlarged: every data point a sharp block; reduced: averaged
        mode = (QtCore.Qt.TransformationMode.FastTransformation if width >= source.width()
                else QtCore.Qt.TransformationMode.SmoothTransformation)
        image = source.scaled(width, height, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, mode)
    else:
        image = clipboard.render_view(plot, dpi / SCREEN_DPI, transparent=transparent)
    dots = round(dpi / 0.0254)
    image.setDotsPerMeterX(dots)
    image.setDotsPerMeterY(dots)
    return image


def write_raster(path: Path, image: QtGui.QImage, fmt: SaveFormat, quality: int = 95) -> None:
    if fmt is JPEG:  # no transparency in JPEG: points without data become white
        flat = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
        flat.fill(QtGui.QColor("white"))
        painter = QtGui.QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        flat.setDotsPerMeterX(image.dotsPerMeterX())
        flat.setDotsPerMeterY(image.dotsPerMeterY())
        image = flat
    writer = QtGui.QImageWriter(str(path), _QT_FORMATS[fmt.key])
    if fmt is JPEG:
        writer.setQuality(quality)
    elif fmt is TIFF:
        writer.setCompression(1)  # LZW: lossless
    if not writer.write(image):
        raise OSError(f"Could not write {path.name}: {writer.errorString()}")


_SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", _SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def merge_svg(parts: list[tuple[bytes, QtCore.QRectF | None]]) -> bytes:
    """One SVG document from :func:`.clipboard.vector_parts`.

    Qt's SVG output has no clipping, so each part comes as a separate SVG;
    here every part becomes a group clipped to its rectangle (``clipPath``).
    """
    root = defs = None
    for k, (svg, clip) in enumerate(parts):
        text = svg.decode("utf-8")
        if k:  # ids (gradients, patterns...) must stay unique in the merged document
            text = re.sub(r'\bid="([^"]+)"', rf'id="p{k}_\1"', text)
            text = re.sub(r"url\(#([^)]+)\)", rf"url(#p{k}_\1)", text)
            text = re.sub(r'href="#([^"]+)"', rf'href="#p{k}_\1"', text)
        part = ET.fromstring(text)
        if root is None:
            root = ET.Element(part.tag, part.attrib)  # (every part's <svg> element gives the same size)
            root.attrib.pop("baseProfile", None)  # clip paths are not part of SVG Tiny
            root.set("version", "1.1")
            root.extend(child for child in part if child.tag in (f"{{{_SVG_NS}}}title", f"{{{_SVG_NS}}}desc"))
        group = ET.SubElement(root, f"{{{_SVG_NS}}}g")
        if clip is not None:
            if defs is None:
                defs = ET.Element(f"{{{_SVG_NS}}}defs")
                root.insert(0, defs)
            clip_path = ET.SubElement(defs, f"{{{_SVG_NS}}}clipPath", id=f"plot_area_{k}")
            ET.SubElement(clip_path, f"{{{_SVG_NS}}}rect", x=f"{clip.x():g}", y=f"{clip.y():g}",
                          width=f"{clip.width():g}", height=f"{clip.height():g}")
            group.set("clip-path", f"url(#plot_area_{k})")
        for child in list(part):
            if child.tag not in (f"{{{_SVG_NS}}}title", f"{{{_SVG_NS}}}desc"):
                group.append(child)
    body = ET.tostring(root, encoding="unicode")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n' + body).encode("utf-8")


def svg_picture(plot: QtWidgets.QGraphicsView, map_only: bool) -> bytes:
    if map_only:
        size = plot.shown_size()
        return clipboard.image_svg(plot.map_image(), size.width(), size.height(), dpi=round(SCREEN_DPI))
    with clipboard.export_look(plot):
        parts = clipboard.vector_parts(plot)
    return merge_svg(parts)


def emf_picture(plot: QtWidgets.QGraphicsView, map_only: bool) -> bytes:
    """The plot (or its map alone) as an Enhanced Metafile (Windows; user's wish): the pieces of its SVG picture
    replayed with the Windows graphics library (:mod:`.emf`) — the picture Copy Enhanced Metafile copies, of the
    plot's size on screen; office programs take it as shapes and texts to edit (a map: a picture inside)."""
    from . import emf

    size = picture_size(plot, map_only)
    if map_only:
        parts = [(clipboard.image_svg(plot.map_image(), size.width(), size.height(), dpi=round(SCREEN_DPI)), None)]
    else:
        with clipboard.export_look(plot):
            parts = clipboard.vector_parts(plot)
    return emf.emf_from_svg_parts(parts, max(1, round(size.width())), max(1, round(size.height())), dpi=SCREEN_DPI)


def _pdf_writer(path: Path, size: QtCore.QSizeF, title: str) -> tuple[QtGui.QPdfWriter, int]:
    """A one-page PDF of ``size`` screen pixels, and its resolution."""
    writer = QtGui.QPdfWriter(str(path))
    resolution = round(portable.font_dpi())  # (see write_pdf)
    writer.setResolution(resolution)
    writer.setCreator(f"{APP_NAME} {__version__}")
    writer.setTitle(title)
    points = QtCore.QSizeF(size.width() * 72 / SCREEN_DPI, size.height() * 72 / SCREEN_DPI)
    writer.setPageSize(QtGui.QPageSize(points, QtGui.QPageSize.Unit.Point, "",
                                       QtGui.QPageSize.SizeMatchPolicy.ExactMatch))
    writer.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0))
    return writer, resolution


def write_figure_pdf(path: Path, figure, title: str = "") -> None:
    """A one-page PDF of the panels of a window of panels together (:class:`.panels_window.PanelFigure`), with
    their size on screen (vector graphics)."""
    writer, resolution = _pdf_writer(path, QtCore.QSizeF(figure.figure_size()), title)
    painter = QtGui.QPainter()
    if not painter.begin(writer):
        raise OSError(f"Could not write {path.name}")
    try:
        if resolution != round(SCREEN_DPI):
            painter.scale(resolution / SCREEN_DPI, resolution / SCREEN_DPI)
        painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        figure.render_figure(painter)
    finally:
        painter.end()


def write_pdf(path: Path, plot: QtWidgets.QGraphicsView, map_only: bool, title: str = "") -> None:
    """A one-page PDF with the size of the plot on screen (vector graphics)."""
    size = picture_size(plot, map_only)
    writer = QtGui.QPdfWriter(str(path))
    # 1 unit = 1 screen pixel: same fonts and line widths.  The fonts' points turned into units as on screen (macOS: 72
    # dots per inch, the page then drawn at 72/96 — .portable); 96 elsewhere
    resolution = round(portable.font_dpi())
    writer.setResolution(resolution)
    writer.setCreator(f"{APP_NAME} {__version__}")
    writer.setTitle(title)
    points = QtCore.QSizeF(size.width() * 72 / SCREEN_DPI, size.height() * 72 / SCREEN_DPI)
    writer.setPageSize(QtGui.QPageSize(points, QtGui.QPageSize.Unit.Point, "",
                                       QtGui.QPageSize.SizeMatchPolicy.ExactMatch))
    writer.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0))
    painter = QtGui.QPainter()
    if not painter.begin(writer):
        raise OSError(f"Could not write {path.name}")
    try:
        if resolution != round(SCREEN_DPI):
            painter.scale(resolution / SCREEN_DPI, resolution / SCREEN_DPI)
        target = QtCore.QRectF(0, 0, size.width(), size.height())
        if map_only:
            painter.drawImage(target, plot.map_image())  # data points as sharp blocks
        else:
            painter.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing
                                   | QtGui.QPainter.RenderHint.TextAntialiasing)
            with clipboard.export_look(plot):
                plot.render(painter, target, plot.viewport().rect())
    finally:
        painter.end()


# ------------------------------------------------------------------- numbers
def _header(lines: list[str]) -> str:
    return "".join(f"# {line}\n" for line in lines)


@dataclass
class HeaderLines:
    """What a data file's header holds, in its order (the lines without "# "): the title — the kind of file ("YiSPM
    data matrix", "YiSPM curve data"; curves: what the columns are) — and what the data are (``content``: the
    channel, the point…), the ``head`` lines, the column labels and units (a matrix: its axes, size and unit; curves:
    the line of the columns' names, after every "#" line), the ``tail`` lines."""

    title: bool = True
    content: list[str] = dataclasses.field(default_factory=list)
    head: list[str] = dataclasses.field(default_factory=list)
    labels: bool = True
    tail: list[str] = dataclasses.field(default_factory=list)


def header_parts(window, plot, header_fields: HeaderFields | None = None) -> HeaderLines:
    """What a data file's header holds: the parts chosen in Header contents (``header_fields``,
    :meth:`.header_fields.HeaderFields.compose`; Save As and Batch Export always give them); without them, every part
    of the header and :meth:`.DataWindow.export_details` as they are."""
    details = window.export_details(plot)
    if header_fields is None:
        return HeaderLines(content=[f"{key}: {value}" for key, value in details.items()])
    return header_fields.compose(window, plot, details)


def matrix_header(plot, header: HeaderLines, shown: str | None = None) -> list[str]:
    """The header lines of a map's data matrix (without "# "): the signature and the content, the ``head`` lines, the
    column labels and units — the usual keys of ASCII data matrices (Width, Height, Value units…) —, the ``tail``
    lines; the parts ``header`` has.  ``shown``: the unit of the values written (else the one
    :func:`.clipboard.matrix_text` would choose)."""
    lines = [*([MATRIX_SIGNATURE] if header.title else []), *header.content, *header.head]
    if header.labels:
        lines += matrix_labels(plot, shown)
    return lines + header.tail


def matrix_labels(plot, shown: str | None = None) -> list[str]:
    """The column labels and units of a map's data matrix: its axes with their ranges, its size, the name and the
    unit of its values."""
    name, unit = plot.labels["z"]
    data = plot.data
    if shown is None:
        finite = np.abs(np.asarray(data, dtype=float))
        finite = finite[np.isfinite(finite)]
        shown = prefixed_unit(float(finite.max()) if finite.size else 0.0, unit)[1]
    x0, y0, width, height = plot.extent
    (x_name, x_unit), (y_name, y_unit) = plot.labels["x"], plot.labels["y"]
    rows, cols = data.shape

    def q(value: float, unit: str) -> str:
        return format_quantity(value, unit, 6)

    def span(start: float, end: float, unit: str) -> str:  # both ends in the same unit
        factor, shown_unit = prefixed_unit(max(abs(start), abs(end)), unit)
        return f"from {start / factor:.6g} to {end / factor:.6g} {shown_unit}".rstrip()

    return [f"Width: {q(width, x_unit)}", f"Height: {q(height, y_unit)}",
            f"X: {x_name} {span(x0, x0 + width, x_unit)} (columns, left to right)",
            f"Y: {y_name} {span(y0 + height, y0, y_unit)} (rows, top to bottom)",
            f"Value: {name}", f"Value units: {shown}", f"Size: {cols} × {rows} (columns × rows)"]


def matrix_file_text(plot, header: HeaderLines | None) -> tuple[str, str]:
    """A map's data matrix as text (first row = top of the picture) and the unit of the values.

    The header (``#`` lines, skipped by ``numpy.loadtxt``...): :func:`matrix_header`; None: the numbers alone.
    """
    text, shown = clipboard.matrix_text(plot.data, plot.labels["z"][1], FILE_DIGITS)
    if header is None:
        return text, shown
    return _header(matrix_header(plot, header, shown)) + text, shown


def curves_header(description: str, header: HeaderLines) -> list[str]:
    """The ``#`` lines of curve data (without "# "): the signature and what the columns are (``description``), the
    content, the ``head`` and ``tail`` lines; the parts ``header`` has (the line of the columns' names and units
    follows them)."""
    title = [CURVES_SIGNATURE, f"Content: {description}"] if header.title else []
    return [*title, *header.content, *header.head, *header.tail]


def curves_file_text(window, plot, header: HeaderLines | None = None) -> str:
    """The curves of a plot as columns, with a ``#`` header and (with the column labels and units) a line of column
    names; ``header``: the parts written (None: every part, as :func:`header_parts` gives them)."""
    text, description = window.data_text(plot, FILE_DIGITS)
    header = header_parts(window, plot) if header is None else header
    if not header.labels:  # (the numbers alone after the "#" lines)
        text = text.split("\n", 1)[1] if "\n" in text else ""
    return _header(curves_header(description, header)) + text


def header_preview(window, plot, fmt: SaveFormat, header_fields: HeaderFields | None = None,
                   columns: tuple[str, str] | None = None) -> str:
    """The header a data file of ``fmt`` (with header) begins with — the ``#`` lines and, for curves, the line of the
    columns' names —, as written (Header contents: its preview); "" without any.  ``columns``: (description, line of
    names) of the curves, when known already (:func:`curve_columns`)."""
    header = header_parts(window, plot, header_fields)
    if fmt.kind == "matrix":
        return _header(matrix_header(plot, header))
    description, names = columns or curve_columns(window, plot)
    return _header(curves_header(description, header)) + (names + "\n" if header.labels else "")


def curve_columns(window, plot) -> tuple[str, str]:
    """(What the columns are, the line of their names and units) of a graph's curve data."""
    text, description = window.data_text(plot, FILE_DIGITS)
    return description, text.split("\n", 1)[0]


def save_processed(path: Path, window) -> list[str]:
    """The window as SPM processed data (``.yidata``); returns the processing applied."""
    dataset, state = window.processed_dataset()
    steps = window.processing_steps()
    info = dict(dataset.info)
    if steps:
        info["Processing"] = window.processing_text()  # in the order applied
    dataset = dataclasses.replace(dataset, name=path.name, info=info)
    session.write_data_file(path, dataset, state, processing=steps, saved_from=window.dataset.name)
    return steps


def save_nexus(path: Path, window) -> list[str]:
    """The window's data (its processing applied) as an HDF5 / NeXus file, for other programs; returns the processing
    applied.  The window's look is not written (only the program's own format keeps it)."""
    dataset, _state = window.processed_dataset()
    steps = window.processing_steps()
    info = dict(dataset.info)
    if steps:
        info["Processing"] = window.processing_text()
    dataset = dataclasses.replace(dataset, name=window.dataset.name, info=info)
    nexus.write_nexus(path, dataset, steps, source=window.dataset.source_path)
    return steps


# ---------------------------------------------------------------------- save
def save(path: Path, fmt: SaveFormat, window, plot, map_only: bool = True, dpi: float = 300,
         quality: int = 95, header_fields: HeaderFields | None = None, transparent: bool = False) -> str:
    """Write ``plot`` of ``window`` (or the whole window for SPM processed data); return a message.
    ``header_fields``: what the header of a data file holds (Header contents of Save As and Batch Export); None:
    every part, the window's :meth:`.DataWindow.export_details` as they are.  ``transparent``: a PNG or TIFF of the
    plot as displayed on a transparent background (user's wish; JPEG has none: white)."""
    path = Path(path)
    is_map = hasattr(plot, "map_image")
    map_only = map_only and is_map
    what = "map" if map_only else "plot"
    view = window.picture_view() if hasattr(window, "picture_view") else None
    shown = getattr(view, "picture_name", "3D view")  # (a 3D view, or the panels of a window of panels)
    figure = view if hasattr(view, "vector_parts") else None  # (the panels: vector graphics of them together)
    if fmt.kind == "raster" and view is not None:  # the 3D view (the panels), as shown
        factor = min(max(dpi / 96.0, 1.0), 4000 / max(view.width(), view.height(), 1))
        # (on a transparent background: the views that can draw without theirs — the images' 3D view)
        clear = transparent and fmt in TRANSPARENT_FORMATS and getattr(view, "transparent_pictures", False)
        size = (round(view.width() * factor), round(view.height() * factor))
        image = view.picture_at(*size, transparent=True) if clear else view.picture_at(*size)
        write_raster(path, image, fmt, quality)
        return (f"Saved the {shown} as {path.name} ({image.width()}×{image.height()} pixels"
                + (", transparent background)" if clear else ")"))
    if figure is not None and fmt in (SVG, PDF, EMF):
        if fmt is PDF:
            write_figure_pdf(path, figure, title=window.windowTitle())
        else:
            parts, (width, height) = figure.vector_parts()
            if fmt is SVG:
                path.write_bytes(merge_svg(parts))
            else:
                from . import emf

                path.write_bytes(emf.emf_from_svg_parts(parts, width, height, dpi=SCREEN_DPI))
        return f"Saved the {shown} as {path.name} (vector graphics)"
    if fmt.kind == "raster":
        clear = transparent and fmt in TRANSPARENT_FORMATS and not map_only
        image = raster_picture(plot, map_only, dpi, transparent=clear)
        write_raster(path, image, fmt, quality)
        return (f"Saved the {what} as {path.name} ({image.width()}×{image.height()} pixels, {dpi:g} dpi"
                + (", transparent background)" if clear else ")"))
    if fmt is SVG:
        path.write_bytes(svg_picture(plot, map_only))
        return f"Saved the {what} as {path.name} (vector graphics)"
    if fmt is PDF:
        write_pdf(path, plot, map_only, title=window.windowTitle())
        return f"Saved the {what} as {path.name} (vector graphics)"
    if fmt is EMF:
        path.write_bytes(emf_picture(plot, map_only))
        return f"Saved the {what} as {path.name} (Enhanced Metafile: vector graphics)"
    if fmt.kind == "matrix":
        text, unit = matrix_file_text(plot, header_parts(window, plot, header_fields) if fmt.header else None)
        path.write_text(text, encoding="utf-8")
        rows, cols = plot.data.shape
        return f"Saved the {rows}×{cols} data matrix as {path.name} (values in {unit})"
    if fmt.kind == "curves" and fmt.header:
        path.write_text(curves_file_text(window, plot, header_parts(window, plot, header_fields)), encoding="utf-8")
        return f"Saved the curves as {path.name}"
    if fmt.kind == "curves":  # the numbers alone: the columns of the file with a header (their units: the message)
        text, description = window.data_text(plot, FILE_DIGITS, header=False)
        path.write_text(text, encoding="utf-8")
        return f"Saved the curves as {path.name}, without header — {description}"
    if fmt is PROCESSED:
        steps = save_processed(path, window)
        return f"Saved {path.name} ({window.processing_text() if steps else 'no processing'})"
    if fmt is NEXUS:
        steps = save_nexus(path, window)
        return (f"Saved {path.name} as HDF5 / NeXus ({len(window.dataset.channels)} channel(s); "
                f"{window.processing_text() if steps else 'no processing'})")
    if fmt is MOVIE:  # the frames as they are and the window's settings: it opens again as it is now
        movie = dataclasses.replace(window.dataset, name=path.stem, source_path=path)
        session.write_data_file(path, movie, window.view_state())
        return f"Saved the movie as {path.name} ({len(movie.channels)} frames)"
    raise ValueError(f"Unknown format {fmt.label}")


class PictureOptionsDialog(QtWidgets.QDialog):
    """Options of a saved picture: content (maps), resolution (PNG, TIFF, JPEG), JPEG quality, and a transparent
    background (PNG, TIFF of the plot as displayed; user's wish)."""

    def __init__(self, fmt: SaveFormat, plot, map_only: bool = True, dpi: int = 300, quality: int = 95,
                 parent=None, transparent: bool = False):
        super().__init__(parent)
        self.setWindowTitle(f"Save as {fmt.label}")
        self._fmt, self._plot = fmt, plot
        self._is_map = hasattr(plot, "map_image")
        form = QtWidgets.QFormLayout(self)
        self.radio_map = QtWidgets.QRadioButton("Map only (no axes, no colour bar)")
        self.radio_plot = QtWidgets.QRadioButton("As displayed, with axes and colour bar")
        (self.radio_map if map_only else self.radio_plot).setChecked(True)
        if self._is_map:
            content = QtWidgets.QVBoxLayout()
            content.addWidget(self.radio_map)
            content.addWidget(self.radio_plot)
            form.addRow("Content:", content)
        self.spin_dpi = QtWidgets.QSpinBox()
        self.spin_dpi.setRange(30, 2400)
        self.spin_dpi.setSingleStep(50)
        self.spin_dpi.setSuffix(" dpi")
        self.spin_dpi.setValue(dpi)
        self.spin_dpi.setToolTip("Pixels per inch: 300 dpi for print, 600 dpi or more for fine details")
        if fmt.kind == "raster":
            form.addRow("Resolution:", self.spin_dpi)
        self.spin_quality = QtWidgets.QSpinBox()
        self.spin_quality.setRange(10, 100)
        self.spin_quality.setSuffix(" %")
        self.spin_quality.setValue(quality)
        if fmt is JPEG:
            form.addRow("JPEG quality:", self.spin_quality)
        self.chk_transparent = QtWidgets.QCheckBox("Transparent background")
        self.chk_transparent.setChecked(transparent)
        self.chk_transparent.setToolTip("No white around and behind the plot: the axes, texts, curves and map on a "
                                        "transparent page (e.g. on a coloured slide).  A map alone: its points "
                                        "without data are transparent anyway")
        if fmt in TRANSPARENT_FORMATS:
            form.addRow("Background:", self.chk_transparent)
        self.size_label = QtWidgets.QLabel()
        form.addRow("Size:", self.size_label)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Save
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        self.radio_map.toggled.connect(self._update_size)
        self.spin_dpi.valueChanged.connect(self._update_size)
        self._update_size()

    def map_only(self) -> bool:
        return self._is_map and self.radio_map.isChecked()

    def options(self) -> dict:
        """Keyword arguments of :func:`save`."""
        options = {"map_only": self.map_only(), "dpi": self.spin_dpi.value(), "quality": self.spin_quality.value()}
        if self._fmt in TRANSPARENT_FORMATS:
            options["transparent"] = self.chk_transparent.isChecked()
        return options

    def _update_size(self) -> None:
        self.chk_transparent.setEnabled(not self.map_only())  # (a map alone: no background around it)
        size = picture_size(self._plot, self.map_only())
        text = f"{size.width() / SCREEN_DPI * 2.54:.1f} × {size.height() / SCREEN_DPI * 2.54:.1f} cm"
        ok = True
        if self._fmt.kind == "raster":
            width, height = pixel_size(self._plot, self.map_only(), self.spin_dpi.value())
            ok = width * height <= MAX_PIXELS
            text += f"  =  {width} × {height} pixels" + ("" if ok else "  (too large)")
        self.size_label.setText(text)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Save).setEnabled(ok)
