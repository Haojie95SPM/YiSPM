# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview thumbnails for the data browser.

:func:`render_thumbnail` reads a file and draws a small ``QImage``:

* images: the first channel that is not flat, processed with the browser
  options (plane, flatten, derivative, equalize, reverse colours);
* grids (CITS, grid spectroscopy, movies): the topography if there is one,
  otherwise the map at the middle of the sweep; line spectroscopies show
  position (horizontal) against the sweep (vertical), without processing —
  their dI/dV, as spectra;
* spectra: the curve (forward and backward) of the dI/dV signal — a lock-in
  output — when it was measured, else of the current, else of the first channel
  that is not flat; in the colours of Settings ▸ General ▸ Curves
  of the previews (user's wish: blue, the backward sweep orange, at first).
* axes (user's wish, as another SPM program's browser draws them): curves, lines and grids are drawn inside their
  axes — the name and unit of each (the Y one turned along it), the numbers at their ends with the prefix that suits
  them (35 pA … 2.25 pA; −1 … 1 V) —; a line: the distance along it (else the spectrum's number) against the sweep;
  a grid: X and Y over its frame.  Images keep the picture alone (their size written under the tile).  A preview
  smaller than :data:`AXES_MIN_SIZE` pixels: no axes.

It runs in worker threads: creating and painting a ``QImage`` is thread-safe,
a ``QPixmap`` is not, so the GUI thread converts the result.  Reading a file
that OneDrive keeps only in the cloud downloads it.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui

from ..core.data import Channel, GridData, ImageData, SPMData, SpectrumData
from ..core.session import SESSION_EXTENSION
from ..core.units import format_quantity, parse_unit, prefixed_unit, written_unit
from ..io import load_file
from ..io.wsxm.session import SESSION_EXTENSION as WSXM_SESSION_EXTENSION
from ..io.wsxm.session import read_session as read_wsxm_session
from ..processing import (apply_steps, current_channel_name, data_levels, didv_channel_names, downsample,
                          robust_levels)

# Preview sizes offered in the tool bar (longest side of a thumbnail, in pixels).
PREVIEW_SIZES = {"Small": 64, "Medium": 128, "Large": 256, "Extra large": 512}
DEFAULT_PREVIEW_SIZE = "Large"
THUMB_SIZE = PREVIEW_SIZES[DEFAULT_PREVIEW_SIZE]  # default size of render_thumbnail()
# The colour scale as in the window the file opens in: images from their lowest to their highest value,
# grid maps and line maps without their most extreme values (percentiles).
IMAGE, GRID, LINE = "image", "grid", "line"
LEVEL_PERCENTILES = {GRID: (0.5, 99.5), LINE: (1.0, 99.0)}
LEVELS_SIZE = 1024  # the colour scale from the data at up to this size (a full STM image: exact)
NO_DATA_COLOR = (225, 225, 225)
# The curves of a spectrum's preview (Settings, user's wish): (the curve — the forward sweep —, the
# second curve — the backward sweep —), as (r, g, b)
DEFAULT_CURVE_COLOURS = ((30, 90, 200), (230, 120, 20))
# The axes of the previews of curves, lines and grids (user's wish: the names, units and ranges of X and Y)
AXES_MIN_SIZE = 100        # a smaller preview: the curve or the map alone (numbers that small could not be read)
AXES_FONT = 0.042          # the size of their texts, of the preview's size (8 to 16 pixels)
AXIS_COLOUR = (60, 60, 60)
TICK = 3.0                 # pixels


@dataclass
class Thumbnail:
    image: QtGui.QImage
    text: str     # short description shown under the tile
    tooltip: str
    bias: str = ""  # sample bias of an image, e.g. "0.8 V", shown on a line of its own ("": none)


def render_thumbnail(path: Path, options: dict[str, bool], lut: np.ndarray,
                     size: int = THUMB_SIZE, curves=DEFAULT_CURVE_COLOURS) -> Thumbnail:
    """Read ``path`` and draw its preview, ``size`` pixels on its longest side.

    ``lut`` is a (256, 3) uint8 colour table; ``curves``: the colours of a spectrum's curves (see
    :data:`DEFAULT_CURVE_COLOURS`).  A session (this program's or a .wsxm one) shows the picture of the workspace
    saved with it.
    """
    if Path(path).suffix.lower() in (SESSION_EXTENSION, WSXM_SESSION_EXTENSION):
        return _session_thumbnail(Path(path), size)
    dataset = load_file(path)[0]
    if isinstance(dataset, SpectrumData):
        channel = _preferred_channel(dataset.channels)
        image = _draw_spectrum(dataset, channel, size, curves)
        text = f"{channel.name} vs {dataset.x.name}"
    else:
        z, aspect, channel, text = _map_of(dataset)
        kind = IMAGE
        if isinstance(dataset, GridData):
            kind = LINE if dataset.is_line else IMAGE if dataset.topography is not None else GRID
        if kind == LINE:  # position vs bias: plane, flatten... make no sense, colours may be reversed
            options = {"reverse": options.get("reverse", False)}
        image = _draw_map(z, aspect, options, lut, size, kind)
        if isinstance(dataset, GridData) and size >= AXES_MIN_SIZE:  # (user's wish: inside its axes)
            image = _framed_map(image, _map_axes(dataset), size)
    bias = bias_text(dataset) if isinstance(dataset, ImageData) else ""
    return Thumbnail(image, text, _tooltip(path, dataset, channel), bias)


def bias_text(ds: SPMData) -> str:
    """The sample bias in volts, written as "1 V", "0.8 V", "0.01 V"; "" if unknown."""
    value = ds.info.get("Bias")
    if not isinstance(value, tuple) or len(value) != 2:
        return ""
    try:
        number = float(value[0])
    except (TypeError, ValueError):
        return ""
    factor, unit = parse_unit(str(value[1]))
    if unit != "V" or not np.isfinite(number):
        return ""
    return f"{number * factor:.4g} V"


def _session_thumbnail(path: Path, size: int) -> Thumbnail:
    """The picture saved with a session, and how many windows it opens."""
    if path.suffix.lower() == WSXM_SESSION_EXTENSION:
        index = read_wsxm_session(path)
        picture, count, kind = index.preview, len(index.views), f"Session ({WSXM_SESSION_EXTENSION})"
        lines = [path.name, kind, f"{count} window(s), files in {index.folder.name}"]
        if index.missing:
            lines.append(f"Missing: {', '.join(index.missing)}")
    else:
        document = json.loads(path.read_text(encoding="utf-8"))
        preview = (document.get("preview") or {}).get("data")
        picture, count, kind = (base64.b64decode(preview) if preview else None), len(document.get("windows", [])), \
            "Session"
        lines = [path.name, kind, f"{count} window(s), saved {document.get('saved', '?')}"]
    image = QtGui.QImage.fromData(picture) if picture else QtGui.QImage()
    if image.isNull():  # no picture: a plain tile
        image = QtGui.QImage(size, size * 3 // 4, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor(*NO_DATA_COLOR))
    image = image.scaled(size, size, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                         QtCore.Qt.TransformationMode.SmoothTransformation)
    return Thumbnail(image, f"{kind}: {count} window{'s' if count != 1 else ''}", "\n".join(lines))


# --------------------------------------------------------------- choosing data
def _varies(channel: Channel) -> bool:
    finite = channel.data[np.isfinite(channel.data)]
    return bool(finite.size and np.ptp(finite) > 0)


def _first_varying(channels: list[Channel]) -> Channel:
    """First channel with some contrast (e.g. skips the constant Z column of a .vert file)."""
    return next((channel for channel in channels if _varies(channel)), channels[0])


def _preferred_channel(channels: list[Channel]) -> Channel:
    """The channel of a spectrum's or a line's preview (as the window shows it first): dI/dV — a lock-in output
    (Lock-in X, LI Demod 1 X...) — when it was measured, else the current, else the first channel with some
    contrast; a channel left flat (e.g. a lock-in not used) is passed over.  Its forward sweep when it has both."""
    for name in (*didv_channel_names(channels), current_channel_name(channels)):
        found = [c for c in channels if c.name == name and _varies(c)]
        if found:
            return next((c for c in found if c.direction != "backward"), found[0])
    return _first_varying(channels)


def _aspect(width: float, height: float, nx: int, ny: int) -> float:
    """Width / height of the displayed frame (physical size if known, else pixels)."""
    return width / height if width > 0 and height > 0 else nx / max(ny, 1)


def _map_of(ds: SPMData) -> tuple[np.ndarray, float, Channel, str]:
    """Return (2D array with row 0 on top, width/height ratio, channel, description)."""
    if isinstance(ds, GridData):
        kind = ds.summary().split(",")[0]  # "64×64 grid" / "line of 80 spectra"
        if ds.topography is not None and not ds.is_line:
            z, aspect, channel, _ = _map_of(ds.topography)
            return z, aspect, channel, kind
        channel = _preferred_channel(ds.channels) if ds.is_line else _first_varying(ds.channels)
        if ds.is_line:
            z = channel.data[0].T  # rows = sweep points
            if ds.sweep.values[0] < ds.sweep.values[-1]:
                z = z[::-1]  # largest sweep value on top
            return z, 1.0, channel, kind
        ny, nx, n = ds.shape
        return channel.data[:, :, n // 2], _aspect(ds.x_size, ds.y_size, nx, ny), channel, kind
    channel = _first_varying(ds.channels)
    ny, nx = channel.data.shape
    if isinstance(ds, ImageData) and ds.x_size > 0 and ds.y_size > 0:
        text = f"{format_quantity(ds.x_size, ds.xy_unit, 3)} × {format_quantity(ds.y_size, ds.xy_unit, 3)}"
        return channel.data, _aspect(ds.x_size, ds.y_size, nx, ny), channel, text
    return channel.data, _aspect(0, 0, nx, ny), channel, f"{nx}×{ny} px"


# --------------------------------------------------------------------- drawing
def _target_size(aspect: float, size: int) -> tuple[int, int]:
    if aspect >= 1:
        return size, max(1, round(size / aspect))
    return max(1, round(size * aspect)), size


def _draw_map(z: np.ndarray, aspect: float, options: dict[str, bool], lut: np.ndarray,
              size: int, kind: str = IMAGE) -> QtGui.QImage:
    z = apply_steps(downsample(z, max(2 * size, LEVELS_SIZE)), options)  # as in the image windows
    lo, hi = data_levels(z) if kind == IMAGE else robust_levels(z, *LEVEL_PERCENTILES[kind])
    z = downsample(z, 2 * size)
    with np.errstate(invalid="ignore"):
        scaled = np.clip((z - lo) / (hi - lo), 0.0, 1.0)
    if options.get("reverse"):
        scaled = 1.0 - scaled
    rgb = lut[(np.nan_to_num(scaled) * (len(lut) - 1)).astype(np.intp)]
    rgb[~np.isfinite(z)] = NO_DATA_COLOR
    rows, cols = z.shape
    rgba = np.ascontiguousarray(np.dstack([rgb, np.full((rows, cols), 255, np.uint8)]))
    pixels = rgba.tobytes()  # kept alive until the QImage is copied
    image = QtGui.QImage(pixels, cols, rows, 4 * cols, QtGui.QImage.Format.Format_RGBA8888).copy()
    width, height = _target_size(aspect, size)
    mode = (QtCore.Qt.TransformationMode.SmoothTransformation if cols > width
            else QtCore.Qt.TransformationMode.FastTransformation)  # keep small images' pixels sharp
    return image.scaled(width, height, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, mode)


def curve_colours(curves) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """``curves`` as two (r, g, b) colours (missing or wrong: the defaults)."""
    try:
        first, second = (tuple(min(max(int(v), 0), 255) for v in colour) for colour in curves)
        if len(first) == len(second) == 3:
            return first, second
    except (TypeError, ValueError):
        pass
    return DEFAULT_CURVE_COLOURS


# ------------------------------------------------------------------------ axes (user's wish)
@dataclass
class Axes:
    """The axes drawn around a preview's curve or map: each one's name, unit (SI) and range — the number at each end
    written with the prefix that suits the range (pA, nm, mV…), as in the data windows."""
    x_name: str
    x_unit: str
    x_range: tuple[float, float]
    y_name: str
    y_unit: str
    y_range: tuple[float, float]


def _number(value: float) -> str:
    text = f"{value:.3g}"
    return "0" if text in ("-0", "0") else text


def _ends(span: tuple[float, float], unit: str) -> tuple[str, str, str]:
    """(the low end, the high end, the unit) as written: "2.25", "35", "pA"."""
    low, high = span
    factor, shown = prefixed_unit(max(abs(low), abs(high)), unit) if unit else (1.0, "")
    return _number(low / factor), _number(high / factor), written_unit(shown)


def _label(name: str, unit: str) -> str:
    return f"{name} [{unit}]" if unit else name


def _axes_font(size: int) -> QtGui.QFont:
    font = QtGui.QFont()
    font.setPixelSize(int(min(max(round(size * AXES_FONT), 8), 16)))
    return font


def _axes_layout(axes: Axes, size: int) -> tuple[QtCore.QRectF, dict]:
    """The plot's rectangle in a preview of ``size`` pixels — room left for the numbers and the names of the axes —
    and the texts to write."""
    font = _axes_font(size)
    metrics = QtGui.QFontMetricsF(font)
    line = metrics.height()
    x_low, x_high, x_unit = _ends(axes.x_range, axes.x_unit)
    y_low, y_high, y_unit = _ends(axes.y_range, axes.y_unit)
    texts = {"font": font, "x_low": x_low, "x_high": x_high, "y_low": y_low, "y_high": y_high,
             "x_label": _label(axes.x_name, x_unit), "y_label": _label(axes.y_name, y_unit)}
    numbers = max(metrics.horizontalAdvance(y_low), metrics.horizontalAdvance(y_high))
    left = line + numbers + 0.4 * line + TICK
    top = 0.6 * line
    right = max(0.5 * metrics.horizontalAdvance(x_high), 0.5 * line)
    bottom = 2.1 * line + TICK
    return QtCore.QRectF(left, top, max(size - left - right, 10.0), max(size - top - bottom, 10.0)), texts


def _draw_axes(painter: QtGui.QPainter, plot: QtCore.QRectF, texts: dict) -> None:
    """The left and bottom axes of ``plot``: their ends' ticks and numbers, their names (the Y one turned)."""
    font = texts["font"]
    metrics = QtGui.QFontMetricsF(font)
    line = metrics.height()
    painter.setFont(font)
    pen = QtGui.QPen(QtGui.QColor(*AXIS_COLOUR), 1)
    painter.setPen(pen)
    left, right, top, bottom = plot.left(), plot.right(), plot.top(), plot.bottom()
    painter.drawLine(QtCore.QPointF(left, top), QtCore.QPointF(left, bottom))
    painter.drawLine(QtCore.QPointF(left, bottom), QtCore.QPointF(right, bottom))
    for y in (top, bottom):  # ticks
        painter.drawLine(QtCore.QPointF(left - TICK, y), QtCore.QPointF(left, y))
    for x in (left, right):
        painter.drawLine(QtCore.QPointF(x, bottom), QtCore.QPointF(x, bottom + TICK))
    align_right = QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
    width = left - TICK - 0.2 * line
    painter.drawText(QtCore.QRectF(0, top - line / 2, width, line), align_right, texts["y_high"])
    painter.drawText(QtCore.QRectF(0, bottom - line / 2, width, line), align_right, texts["y_low"])
    numbers_top = bottom + TICK
    painter.drawText(QtCore.QRectF(left - 2 * line, numbers_top, 4 * line, line),
                     QtCore.Qt.AlignmentFlag.AlignHCenter, texts["x_low"])
    painter.drawText(QtCore.QRectF(right - 4 * line, numbers_top, 4 * line + metrics.horizontalAdvance(" "), line),
                     QtCore.Qt.AlignmentFlag.AlignRight, texts["x_high"])
    label = metrics.elidedText(texts["x_label"], QtCore.Qt.TextElideMode.ElideRight, right - left)
    painter.drawText(QtCore.QRectF(left, numbers_top + line, right - left, line),
                     QtCore.Qt.AlignmentFlag.AlignHCenter, label)
    painter.save()  # the Y axis' name, turned, along it
    painter.translate(0.1 * line, (top + bottom) / 2)
    painter.rotate(-90)
    label = metrics.elidedText(texts["y_label"], QtCore.Qt.TextElideMode.ElideRight, bottom - top)
    painter.drawText(QtCore.QRectF(-(bottom - top) / 2, 0, bottom - top, line), QtCore.Qt.AlignmentFlag.AlignHCenter,
                     label)
    painter.restore()


def _framed_map(picture: QtGui.QImage, axes: Axes, size: int) -> QtGui.QImage:
    """A map's picture (its proportions kept) inside axes: its X and Y ranges written around it."""
    plot, texts = _axes_layout(axes, size)
    shown = picture.scaled(int(plot.width()), int(plot.height()), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                           QtCore.Qt.TransformationMode.SmoothTransformation)
    plot = QtCore.QRectF(plot.left(), plot.bottom() - shown.height(), shown.width(), shown.height())  # (at the axes)
    image = QtGui.QImage(size, size, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(255, 255, 255))
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.drawImage(plot.topLeft(), shown)
    _draw_axes(painter, plot, texts)
    painter.end()
    return image


def _map_axes(ds: GridData) -> Axes:
    """The axes of a grid's preview (X and Y over the frame) or a line's (the place along the line, the sweep)."""
    if ds.is_line:
        sweep = np.asarray(ds.sweep.values, dtype=float)
        finite = sweep[np.isfinite(sweep)]
        low, high = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
        length = float(ds.x_size)
        if length <= 0 and ds.positions is not None and ds.shape[1] > 1:
            length = float(np.hypot(*(ds.positions[0, -1] - ds.positions[0, 0])))
        if length > 0:
            return Axes("Distance", ds.xy_unit, (0.0, length), ds.sweep.name, ds.sweep.unit, (low, high))
        return Axes("Spectrum", "", (1.0, float(ds.shape[1])), ds.sweep.name, ds.sweep.unit, (low, high))
    frame = ds.topography if ds.topography is not None else ds
    unit = getattr(frame, "xy_unit", "m")
    return Axes("X", unit, (0.0, float(frame.x_size)), "Y", unit, (0.0, float(frame.y_size)))


def _draw_spectrum(ds: SpectrumData, channel: Channel, size: int, curves=DEFAULT_CURVE_COLOURS) -> QtGui.QImage:
    """The channel's curve(s): the forward sweep (or the only curve) in the first colour of ``curves`` — blue at
    first —, the backward sweep in the second — orange at first —, inside its axes (user's wish: the names and units
    of X and Y, the numbers at their ends; a small preview: the curves alone)."""
    forward, backward = (QtGui.QColor(*colour) for colour in curve_colours(curves))
    curves = [c for c in ds.channels if c.name == channel.name and c.unit == channel.unit]
    data = [(c.x if c.x is not None else ds.x.values, c.data, c.direction) for c in curves]
    xs = np.concatenate([x[np.isfinite(x) & np.isfinite(y)] for x, y, _ in data])
    ys = np.concatenate([y[np.isfinite(x) & np.isfinite(y)] for x, y, _ in data])
    image = QtGui.QImage(size, size, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(255, 255, 255))
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    line_width = 1.2 * max(1.0, size / 128)
    if xs.size:
        x0, x1 = float(xs.min()), float(xs.max())
        y0, y1 = float(ys.min()), float(ys.max())
        if size >= AXES_MIN_SIZE:
            plot, texts = _axes_layout(Axes(ds.x.name, ds.x.unit, (x0, x1), channel.name, channel.unit, (y0, y1)),
                                       size)
        else:
            painter.setPen(QtGui.QColor(200, 200, 200))
            painter.drawRect(0, 0, size - 1, size - 1)
            margin = max(6, size // 16)
            plot, texts = QtCore.QRectF(margin, margin, size - 2 * margin, size - 2 * margin), None
        x1, y1 = (x1 if x1 > x0 else x0 + 1.0), (y1 if y1 > y0 else y0 + 1.0)
        inset = line_width  # (the curve's ends not on the axes)

        def to_px(x, y):
            return (plot.left() + inset + (x - x0) / (x1 - x0) * (plot.width() - 2 * inset),
                    plot.top() + inset + (y1 - y) / (y1 - y0) * (plot.height() - 2 * inset))

        if y0 < 0 < y1:  # zero line
            painter.setPen(QtGui.QPen(QtGui.QColor(210, 210, 210), 1))
            zero = to_px(x0, 0.0)[1]
            painter.drawLine(QtCore.QPointF(plot.left(), zero), QtCore.QPointF(plot.right(), zero))
        for x, y, direction in data:
            path, drawing = QtGui.QPainterPath(), False
            for px, py, ok in zip(*to_px(x, y), np.isfinite(x) & np.isfinite(y)):
                if not ok:
                    drawing = False
                elif drawing:
                    path.lineTo(px, py)
                else:
                    path.moveTo(px, py)
                    drawing = True
            painter.setPen(QtGui.QPen(backward if direction == "backward" else forward, line_width))
            painter.drawPath(path)
        if texts is not None:
            _draw_axes(painter, plot, texts)
    else:
        painter.setPen(QtGui.QColor(200, 200, 200))
        painter.drawRect(0, 0, size - 1, size - 1)
    painter.end()
    return image


def _tooltip(path: Path, ds: SPMData, channel: Channel) -> str:
    lines = [path.name, ds.source_format, ds.summary(), f"Preview: {channel.label}"]
    for key in ("Bias", "Set point", "Date", "Start time", "Note"):
        value = ds.info.get(key)
        if isinstance(value, tuple):
            value = format_quantity(float(value[0]), value[1])
        if value:
            lines.append(f"{key}: {value}")
    return "\n".join(lines)
