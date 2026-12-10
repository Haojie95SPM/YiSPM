# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The example pictures of the User manual: small synthetic images and curves processed by the program's own
functions (:mod:`yispm.processing`), so that each picture shows what the tool really does.  They are made when a
page shows them (``<fig name="…">``), in the default palette, drawn with as many pixels as the screen shows (its
device pixel ratio): the page never has to shrink them, which would lose thin lines such as minus signs."""

from __future__ import annotations

import math
from typing import Callable

import numpy as np
from PySide6 import QtCore, QtGui

SCALE = 2.0        # pixels drawn per pixel shown: the screen's device pixel ratio (set by :func:`figure`)
PANEL = 150        # side of an image panel, as shown
CAPTION = 34       # room for the caption under a panel
GAP = 14           # between panels
INK = QtGui.QColor(40, 44, 52)
TEXTS: dict[str, str] = {}  # the labels in the manual's language (set by :func:`figure`): English -> translation
SERIES = (QtGui.QColor(31, 100, 200), QtGui.QColor(214, 72, 40), QtGui.QColor(40, 150, 70),
          QtGui.QColor(140, 70, 170))


# ---------------------------------------------------------------------------------------------- synthetic data
def _grid(n: int = 128) -> tuple[np.ndarray, np.ndarray]:
    y, x = np.mgrid[0:n, 0:n].astype(float)
    return x / (n - 1), y / (n - 1)


def lattice(n: int = 128, period: float = 9.0, angle: float = 0.2) -> np.ndarray:
    """A hexagonal lattice of bright atoms (three plane waves 120° apart), heights 0 … 1."""
    y, x = np.mgrid[0:n, 0:n].astype(float)
    k = 4 * math.pi / (math.sqrt(3) * period)
    z = sum(np.cos(k * (x * math.cos(angle + a) + y * math.sin(angle + a)))
            for a in (0.0, 2 * math.pi / 3, 4 * math.pi / 3))
    return (z - z.min()) / (z.max() - z.min())


def _noise(n: int, amount: float, seed: int = 7) -> np.ndarray:
    return amount * np.random.default_rng(seed).standard_normal((n, n))


# ------------------------------------------------------------------------------------------------ drawing
def _t(text: str) -> str:
    """A label of a picture in the manual's language (:data:`TEXTS`; as it is when not translated)."""
    return TEXTS.get(text) or text


def _image(z: np.ndarray, size: int) -> QtGui.QImage:
    """``z`` in the default palette, from its lowest to its highest value, ``size`` pixels square."""
    from ..colormaps import lookup_table

    table = lookup_table()
    finite = np.isfinite(z)
    low, high = (float(z[finite].min()), float(z[finite].max())) if finite.any() else (0.0, 1.0)
    index = np.clip((np.nan_to_num(z, nan=low) - low) / ((high - low) or 1.0) * 255, 0, 255).astype(np.uint8)
    rgb = np.ascontiguousarray(table[index])
    rows, cols = index.shape
    image = QtGui.QImage(rgb.data, cols, rows, 3 * cols, QtGui.QImage.Format.Format_RGB888).copy()
    return image.scaled(size, size, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                        QtCore.Qt.TransformationMode.SmoothTransformation)


def _canvas(width: int, height: int) -> tuple[QtGui.QImage, QtGui.QPainter]:
    image = QtGui.QImage(round(width * SCALE), round(height * SCALE), QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor("white"))
    image.setDevicePixelRatio(SCALE)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
    return image, painter


def _font(points: float = 8.5, bold: bool = False) -> QtGui.QFont:
    font = QtGui.QFont()
    font.setPointSizeF(points)
    font.setBold(bold)
    return font


def panels(items: list[tuple[np.ndarray, str]]) -> QtGui.QImage:
    """Images side by side, each with its caption below (e.g. before → after)."""
    count = len(items)
    width = count * PANEL + (count - 1) * GAP + 2
    image, painter = _canvas(width, PANEL + CAPTION + 2)
    painter.setFont(_font())
    for k, (z, caption) in enumerate(items):
        left = 1 + k * (PANEL + GAP)
        painter.drawImage(QtCore.QRectF(left, 1, PANEL, PANEL), _image(z, round(PANEL * SCALE)))
        painter.setPen(QtGui.QPen(QtGui.QColor(150, 150, 150), 0.8))
        painter.drawRect(QtCore.QRectF(left, 1, PANEL, PANEL))
        painter.setPen(INK)
        painter.drawText(QtCore.QRectF(left, PANEL + 4, PANEL, CAPTION - 4),
                         int(QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignTop)
                         | int(QtCore.Qt.TextFlag.TextWordWrap), caption)
        if k:
            painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.4))
            mid = 1 + PANEL / 2
            painter.drawLine(QtCore.QPointF(left - GAP + 3, mid), QtCore.QPointF(left - 3, mid))
            painter.drawLine(QtCore.QPointF(left - 6, mid - 3), QtCore.QPointF(left - 3, mid))
            painter.drawLine(QtCore.QPointF(left - 6, mid + 3), QtCore.QPointF(left - 3, mid))
    painter.end()
    return image


def _ticks(low: float, high: float, count: int = 5) -> list[float]:
    span = (high - low) or 1.0
    raw = span / count
    step = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 2.5, 5, 10):
        if raw <= factor * step:
            step *= factor
            break
    first = math.ceil(low / step - 1e-9) * step
    return [round(first + k * step, 10) for k in range(int((high - first) / step + 1e-9) + 1)]


def curves(series: list[tuple[np.ndarray, np.ndarray, str]], x_title: str, y_title: str,
           width: int = 430, height: int = 250) -> QtGui.QImage:
    """A small graph of curves (x, y, name) with its axes and legend."""
    image, painter = _canvas(width, height)
    left, right, top, bottom = 52, 12, 10, 38
    box = QtCore.QRectF(left, top, width - left - right, height - top - bottom)
    xs = np.concatenate([s[0] for s in series])
    ys = np.concatenate([s[1] for s in series])
    x0, x1 = float(xs.min()), float(xs.max())
    y0, y1 = float(np.nanmin(ys)), float(np.nanmax(ys))
    pad = 0.06 * ((y1 - y0) or 1.0)
    y0, y1 = y0 - pad, y1 + pad

    def at(x, y):
        return QtCore.QPointF(box.left() + (x - x0) / (x1 - x0) * box.width(),
                              box.bottom() - (y - y0) / (y1 - y0) * box.height())

    painter.setFont(_font(8))
    painter.setPen(QtGui.QPen(INK, 1.0))
    painter.drawRect(box)
    for value in _ticks(x0, x1):
        p = at(value, y0)
        painter.drawLine(p, p + QtCore.QPointF(0, -4))
        painter.drawText(QtCore.QRectF(p.x() - 30, box.bottom() + 3, 60, 14),
                         int(QtCore.Qt.AlignmentFlag.AlignHCenter), f"{value:g}")
    for value in _ticks(y0, y1):
        p = at(x0, value)
        painter.drawLine(p, p + QtCore.QPointF(4, 0))
        painter.drawText(QtCore.QRectF(0, p.y() - 7, left - 5, 14),
                         int(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter), f"{value:g}")
    painter.setFont(_font(8.5))
    painter.drawText(QtCore.QRectF(left, height - 17, box.width(), 16), int(QtCore.Qt.AlignmentFlag.AlignHCenter),
                     x_title)
    painter.save()
    painter.translate(12, box.center().y())
    painter.rotate(-90)
    painter.drawText(QtCore.QRectF(-box.height() / 2, -8, box.height(), 16),
                     int(QtCore.Qt.AlignmentFlag.AlignHCenter), y_title)
    painter.restore()
    painter.setClipRect(box)
    for k, (x, y, _name) in enumerate(series):
        path = QtGui.QPainterPath()
        for i, (u, v) in enumerate(zip(x, y)):
            if i:
                path.lineTo(at(u, v))
            else:
                path.moveTo(at(u, v))
        painter.setPen(QtGui.QPen(SERIES[k % len(SERIES)], 1.8))
        painter.drawPath(path)
    painter.setClipping(False)
    painter.setFont(_font(8))
    metrics = QtGui.QFontMetricsF(painter.font())
    legend_width = max(metrics.horizontalAdvance(s[2]) for s in series) + 34
    for k, (_x, _y, name) in enumerate(series):
        y = box.top() + 10 + 15 * k
        x = box.right() - legend_width
        painter.setPen(QtGui.QPen(SERIES[k % len(SERIES)], 2.2))
        painter.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + 20, y))
        painter.setPen(INK)
        painter.drawText(QtCore.QPointF(x + 25, y + 4), name)
    painter.end()
    return image


# ------------------------------------------------------------------------------------------------ the figures
def _plane() -> QtGui.QImage:
    from ...processing import subtract_plane

    x, y = _grid()
    z = 0.04 * lattice() + 0.8 * x + 0.45 * y + _noise(128, 0.003)
    return panels([(z, _t("As measured: the tilt hides the atoms")), (subtract_plane(z), _t("Global plane"))])


def _fit2() -> QtGui.QImage:
    from ...processing import subtract_fit2, subtract_plane

    x, y = _grid()
    z = 0.04 * lattice() + 1.2 * ((x - 0.45) ** 2 + (y - 0.55) ** 2) + 0.3 * x + _noise(128, 0.003)
    return panels([(z, _t("Bowed scan")), (subtract_plane(z), _t("Global plane: the bow stays")),
                   (subtract_fit2(z), _t("Fit 2nd (global)"))])


def _flatten() -> QtGui.QImage:
    from ...processing import flatten_simple

    x, y = _grid()
    rng = np.random.default_rng(3)
    # (an island narrower than half of every line: the median of each line is the substrate's)
    island = ((x - 0.5) ** 2 + (y - 0.45) ** 2 < 0.035).astype(float)
    z = 0.05 * lattice() + 0.5 * island + rng.normal(0, 0.12, (128, 1)) + _noise(128, 0.004)
    return panels([(z, _t("Jumps between scan lines")),
                   (flatten_simple(z, "offset"), _t("Flatten, Offset: dark bands")),
                   (flatten_simple(z, "median"), _t("Flatten, Median: robust"))])


def _equalize() -> QtGui.QImage:
    from ...processing import default_equalize

    x, y = _grid()
    z = 0.1 * np.floor(3 * x + 0.3 * y) + 0.02 * lattice() + _noise(128, 0.002)
    z[40, 30] += 3.0
    z[90, 100] -= 2.0
    return panels([(z, _t("Two spikes: the rest in one colour")), (default_equalize(z), _t("Default equalize"))])


def _derivative() -> QtGui.QImage:
    from ...processing import derivative_x

    x, y = _grid()
    z = 0.3 * np.floor(3.2 * x + 0.8 * y) + 0.03 * lattice() + _noise(128, 0.002)
    return panels([(z, _t("Terraces")), (derivative_x(z), _t("Derivative: edges and atoms"))])


def _smooth() -> QtGui.QImage:
    from ...processing import gaussian_smooth, smooth_3x3

    z = lattice() + _noise(128, 0.35)
    return panels([(z, _t("Noisy lattice")), (smooth_3x3(z), _t("Smooth (3 × 3)")),
                   (gaussian_smooth(z, 1.5, 1.5), _t("Gaussian smooth, 1.5 px"))])


def _median() -> QtGui.QImage:
    from ...processing.filters import rank_filter

    z = lattice() + _noise(128, 0.05)
    rng = np.random.default_rng(11)
    spikes = rng.random((128, 128))
    z[spikes > 0.985] += 2.5
    z[spikes < 0.01] -= 2.0
    return panels([(z, _t("Spikes and bad pixels")), (rank_filter(z, "median", 3), _t("Median, 3 × 3"))])


def _fft() -> QtGui.QImage:
    from ...processing import fourier2d

    z = lattice(128, period=8.0) + _noise(128, 0.4)
    shown = fourier2d.normalized(fourier2d.forward(z, window="hann1").display("modulus"), "log")
    n = shown.shape[0]
    return panels([(z, _t("Noisy hexagonal lattice")), (shown[n // 4: 3 * n // 4, n // 4: 3 * n // 4],
                                                    _t("Its 2D FFT: six Bragg spots"))])


def _gap() -> QtGui.QImage:
    from ...processing import gap

    h = 0.005
    e = np.arange(-3.0, 3.0 + h / 2, h)
    bcs = gap.cell_dos(e, h, 1.0, 0.0)
    dynes = gap.cell_dos(e, h, 1.0, 0.1)
    thermal = gap.convolve(bcs, gap.thermal_kernel(0.15, h))
    return curves([(e, np.minimum(bcs, 4.0), _t("BCS (Γ = 0, T = 0)")), (e, dynes, _t("Dynes, Γ = 0.1 Δ")),
                   (e, thermal, _t("BCS at k·T = 0.15 Δ"))], _t("E / Δ"), _t("Density of states (normal state = 1)"))


def _kondo() -> QtGui.QImage:
    from ...processing import kondo

    e = np.linspace(-6.0, 6.0, 801)
    return curves([(e, kondo.fano(e, 1.0, q) / (q * q + 1), _t("Fano, q = {q}").format(q=f"{q:g}"))
                   for q in (0.0, 1.0, 3.0)]
                  + [(e, kondo.frota(e, 1.0 / 2.542, 0.0), _t("Frota, φ = 0"))],
                  _t("(E − E_K) / Γ"), _t("Line shape (scaled)"))


FIGURES: dict[str, Callable[[], QtGui.QImage]] = {
    "plane": _plane, "fit2": _fit2, "flatten": _flatten, "equalize": _equalize, "derivative": _derivative,
    "smooth": _smooth, "median": _median, "fft": _fft, "gap": _gap, "kondo": _kondo}


def placeholder(text: str) -> QtGui.QImage:
    image, painter = _canvas(320, 40)
    painter.setPen(QtGui.QColor(120, 120, 120))
    painter.setFont(_font(8.5))
    painter.drawText(QtCore.QRectF(0, 0, 320, 40), int(QtCore.Qt.AlignmentFlag.AlignCenter), text)
    painter.end()
    return image


def figure(name: str, scale: float = 2.0, texts: dict[str, str] | None = None) -> QtGui.QImage:
    """The picture ``name`` of :data:`FIGURES`, drawn with ``scale`` pixels per pixel shown (the screen's device pixel
    ratio; at least 1), its labels in ``texts`` (English -> the manual's language: :mod:`.translation`); a note instead
    if it cannot be made (the page still shows)."""
    global SCALE, TEXTS
    SCALE = max(1.0, float(scale))
    TEXTS = texts if texts is not None else {}
    make = FIGURES.get(name)
    if make is None:
        return placeholder(f"(no example picture “{name}”)")
    try:
        return make()
    except Exception as exc:  # noqa: BLE001 (a picture never keeps the manual from showing)
        return placeholder(f"(example picture unavailable: {type(exc).__name__})")
