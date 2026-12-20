# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Icons drawn with QPainter, so the program needs no image files."""

from __future__ import annotations

import functools
import math

from PySide6 import QtCore, QtGui

from .portable import named_font

ICON_SIZE = 32  # drawn at this size; Qt scales them down for the tool bar
# The tool icons also drawn at 48 and 64 px (_every_size): sharp at the large sizes of View ▸ Icon Size (Qt never
# enlarges an icon beyond its largest picture) and on high-resolution screens
RENDER_SCALES = (1.0, 1.5, 2.0)


def preview_size_icon(tiles_per_side: int) -> QtGui.QIcon:
    """A grid of ``n × n`` orange thumbnails: 4 = small previews ... 1 = extra large."""
    pixmap = QtGui.QPixmap(ICON_SIZE, ICON_SIZE)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
    margin, gap = 2, 2
    cell = (ICON_SIZE - 2 * margin - (tiles_per_side - 1) * gap) / tiles_per_side
    for row in range(tiles_per_side):
        for col in range(tiles_per_side):
            rect = QtCore.QRectF(margin + col * (cell + gap), margin + row * (cell + gap), cell, cell)
            gradient = QtGui.QLinearGradient(rect.bottomLeft(), rect.topRight())
            gradient.setColorAt(0.0, QtGui.QColor(150, 60, 10))
            gradient.setColorAt(0.6, QtGui.QColor(230, 140, 40))
            gradient.setColorAt(1.0, QtGui.QColor(255, 225, 150))
            painter.fillRect(rect, gradient)
            painter.setPen(QtGui.QPen(QtGui.QColor(90, 40, 0), 1))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_bulb(painter: QtGui.QPainter, x: float, y: float, size: float) -> None:
    """A yellow light bulb in the square (x, y, size)."""
    glass = QtCore.QRectF(x + 0.15 * size, y, 0.7 * size, 0.7 * size)
    gradient = QtGui.QRadialGradient(glass.center() - QtCore.QPointF(0.1 * size, 0.1 * size), 0.45 * size)
    gradient.setColorAt(0.0, QtGui.QColor(255, 255, 210))
    gradient.setColorAt(1.0, QtGui.QColor(245, 200, 20))
    painter.setPen(QtGui.QPen(QtGui.QColor(150, 110, 0), max(1.0, size / 16)))
    painter.setBrush(gradient)
    painter.drawEllipse(glass)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(110, 110, 120))
    painter.drawRoundedRect(QtCore.QRectF(x + 0.33 * size, y + 0.68 * size, 0.34 * size, 0.3 * size), 2, 2)


def lightbulb_icon() -> QtGui.QIcon:
    """The "suggest" light bulb of the Heuristic Open window."""
    pixmap = QtGui.QPixmap(ICON_SIZE, ICON_SIZE)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    _draw_bulb(painter, 3, 2, ICON_SIZE - 6)
    painter.end()
    return QtGui.QIcon(pixmap)


def heuristic_open_icon() -> QtGui.QIcon:
    """An open folder with a light bulb: File ▸ Heuristic Open."""
    pixmap = QtGui.QPixmap(ICON_SIZE, ICON_SIZE)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    outline = QtGui.QPen(QtGui.QColor(150, 95, 10), 1.2)
    painter.setPen(outline)
    painter.setBrush(QtGui.QColor(225, 160, 40))  # back of the folder with its tab
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in
                                         ((2, 9), (11, 9), (13, 12), (24, 12), (24, 28), (2, 28))]))
    painter.setBrush(QtGui.QColor(250, 205, 90))  # open front
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in ((6, 16), (30, 16), (25, 28), (2, 28))]))
    _draw_bulb(painter, 17, 0, 14)
    painter.end()
    return QtGui.QIcon(pixmap)


# ------------------------------------------------------------------ curve tools
DERIVATIVE_RED = QtGui.QColor(190, 25, 25)


_render_scale = 1.0  # the canvas this many times ICON_SIZE while an icon is drawn at its larger sizes (_every_size)


def _canvas(size: int = ICON_SIZE) -> tuple[QtGui.QPixmap, QtGui.QPainter]:
    """A transparent pixmap of ``size`` × ``size`` units to draw in (larger by the render scale, the painter scaled to
    match: the drawing code is the same at every size)."""
    pixels = round(size * _render_scale)
    pixmap = QtGui.QPixmap(pixels, pixels)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
    if pixels != size:
        painter.scale(pixels / size, pixels / size)
    return pixmap, painter


def _peak_path(points: list[tuple[float, float]]) -> QtGui.QPainterPath:
    path = QtGui.QPainterPath(QtCore.QPointF(*points[0]))
    for x, y in points[1:]:
        path.lineTo(x, y)
    return path


def merge_curves_icon() -> QtGui.QIcon:
    """Curves ▸ Merge curves: two curves in one graph (green and red)."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.2))
    painter.drawLine(3, 29, 30, 29)  # x axis
    painter.drawLine(3, 29, 3, 3)    # y axis
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    green = [(5, 26), (9, 22), (12, 9), (15, 24), (19, 25), (23, 12), (26, 23), (30, 25)]
    red = [(5, 24), (9, 19), (12.5, 13), (16, 21), (19.5, 22), (22.5, 7), (26.5, 20), (30, 22)]
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 2.2))
    painter.drawPath(_peak_path(green))
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 2.2))
    painter.drawPath(_peak_path(red))
    painter.end()
    return QtGui.QIcon(pixmap)


def subtract_curve_icon() -> QtGui.QIcon:
    """Curves ▸ Subtract curve: a curve (blue), a reference (grey, dashed) and a minus sign."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.2))
    painter.drawLine(3, 29, 30, 29)  # x axis
    painter.drawLine(3, 29, 3, 3)    # y axis
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    curve = [(4, 27), (9, 25), (13, 21), (16, 11), (19, 21), (24, 24), (30, 25)]
    reference = [(4, 23), (10, 22), (16, 20), (22, 19), (30, 18)]
    painter.setPen(QtGui.QPen(QtGui.QColor(130, 130, 130), 1.6, QtCore.Qt.PenStyle.DashLine))
    painter.drawPath(_peak_path(reference))
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200), 2.2))
    painter.drawPath(_peak_path(curve))
    painter.setPen(QtGui.QPen(QtGui.QColor(200, 30, 30), 3.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    painter.drawLine(20, 6, 29, 6)  # the minus sign
    painter.end()
    return QtGui.QIcon(pixmap)


def show_average_icon() -> QtGui.QIcon:
    """Curves ▸ Show average: two thin curves and their mean (thick, black)."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    upper = [(3, 9), (8, 5), (13, 12), (18, 7), (23, 14), (29, 9)]
    lower = [(3, 23), (8, 19), (13, 26), (18, 21), (23, 28), (29, 23)]
    for curve, colour in ((upper, QtGui.QColor(215, 30, 30)), (lower, QtGui.QColor(20, 150, 40))):
        painter.setPen(QtGui.QPen(colour, 1.6))
        painter.drawPath(_peak_path(curve))
    mean = [(x, (y1 + y2) / 2) for (x, y1), (_, y2) in zip(upper, lower)]
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 3.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(_peak_path(mean))
    painter.end()
    return QtGui.QIcon(pixmap)


_CURVE = [(0.00, 0.80), (0.18, 0.62), (0.32, 0.20), (0.46, 0.55), (0.62, 0.48), (0.78, 0.30), (1.00, 0.36)]


def _mirror_icon(vertical_axis: bool) -> QtGui.QIcon:
    """A curve (green) and its mirror image (red, dashed) about a dotted axis, with a double arrow."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    size = ICON_SIZE
    if vertical_axis:  # Invert X: mirrored left-right about x = middle
        half = [(size / 2 + 1 + t * (size / 2 - 3), 4 + y * (size - 14)) for t, y in _CURVE]
        mirror = [(size - x, y) for x, y in half]
        axis = (QtCore.QPointF(size / 2, 2), QtCore.QPointF(size / 2, size - 9))
        arrow = [(7, size - 4), (size - 7, size - 4)]
    else:  # Invert Y: mirrored up-down about y = middle
        half = [(9 + t * (size - 11), 2 + y * (size / 2 - 4)) for t, y in _CURVE]
        mirror = [(x, size - y) for x, y in half]
        axis = (QtCore.QPointF(8, size / 2), QtCore.QPointF(size - 1, size / 2))
        arrow = [(4, 7), (4, size - 7)]
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1, QtCore.Qt.PenStyle.DotLine))
    painter.drawLine(*axis)
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 2.0))
    painter.drawPath(_peak_path(half))
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 2.0, QtCore.Qt.PenStyle.DashLine))
    painter.drawPath(_peak_path(mirror))
    (x0, y0), (x1, y1) = arrow  # double arrow along the inversion
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 60, 160), 1.6))
    painter.drawLine(QtCore.QPointF(x0, y0), QtCore.QPointF(x1, y1))
    painter.setBrush(QtGui.QColor(30, 60, 160))
    for (tx, ty), (bx, by) in (((x0, y0), (x1, y1)), ((x1, y1), (x0, y0))):
        dx, dy = (bx - tx), (by - ty)
        length = max((dx * dx + dy * dy) ** 0.5, 1e-9)
        ux, uy = dx / length, dy / length
        tip = QtCore.QPointF(tx, ty)
        painter.drawPolygon(QtGui.QPolygonF([tip, QtCore.QPointF(tx + 4 * ux - 3 * uy, ty + 4 * uy + 3 * ux),
                                             QtCore.QPointF(tx + 4 * ux + 3 * uy, ty + 4 * uy - 3 * ux)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def invert_y_icon() -> QtGui.QIcon:
    """Curves ▸ Invert the curve (Y-axis): the curve and its upside-down image."""
    return _mirror_icon(vertical_axis=False)


def invert_x_icon() -> QtGui.QIcon:
    """Curves ▸ Invert the curve (X-axis): the curve and its left-right image."""
    return _mirror_icon(vertical_axis=True)


def measure_icon() -> QtGui.QIcon:
    """Curves ▸ Measure two points: two lines with crossed boxes and the distance between them."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 1.6))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(_peak_path([(1, 28), (6, 24), (11, 17), (16, 19), (21, 13), (26, 15), (31, 10)]))
    for x in (8, 24):
        painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1.2))
        painter.setBrush(QtGui.QColor("white"))
        box = QtCore.QRectF(x - 4.5, 1, 9, 9)
        painter.drawRect(box)
        painter.drawLine(box.topLeft(), box.bottomRight())
        painter.drawLine(box.topRight(), box.bottomLeft())
        painter.drawLine(QtCore.QPointF(x, 10), QtCore.QPointF(x, 31))
    painter.setPen(QtGui.QPen(QtGui.QColor(210, 30, 30), 1.6))  # the distance
    painter.drawLine(QtCore.QPointF(10, 6), QtCore.QPointF(22, 6))
    painter.setBrush(QtGui.QColor(210, 30, 30))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(10, 6), QtCore.QPointF(13.5, 3.8), QtCore.QPointF(13.5, 8.2)]))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(22, 6), QtCore.QPointF(18.5, 3.8), QtCore.QPointF(18.5, 8.2)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def point_measure_icon() -> QtGui.QIcon:
    """Curves ▸ Measure: a blue cross on a data point of a curve, dashed lines from it to the axes, and the mouse
    pointer beside it."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.2))
    painter.drawLine(QtCore.QPointF(2, 2), QtCore.QPointF(2, 30))  # axes
    painter.drawLine(QtCore.QPointF(2, 30), QtCore.QPointF(30, 30))
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 1.6))
    painter.drawPath(_peak_path([(3, 25), (7, 21), (12, 12), (17, 17), (22, 9), (27, 14), (31, 11)]))
    blue = QtGui.QColor(0, 90, 230)
    painter.setPen(QtGui.QPen(blue, 1.0, QtCore.Qt.PenStyle.DashLine))
    painter.drawLine(QtCore.QPointF(2, 12), QtCore.QPointF(12, 12))
    painter.drawLine(QtCore.QPointF(12, 12), QtCore.QPointF(12, 30))
    painter.setPen(QtGui.QPen(blue, 2.0))
    painter.drawLine(QtCore.QPointF(8, 12), QtCore.QPointF(16, 12))
    painter.drawLine(QtCore.QPointF(12, 8), QtCore.QPointF(12, 16))
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 1.0))  # the mouse pointer
    painter.setBrush(QtGui.QColor("white"))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in
                                         ((16, 15), (16, 27), (19, 24), (21.5, 29.5), (23.5, 28.5), (21, 23.5),
                                          (25, 23.5))]))
    painter.end()
    return QtGui.QIcon(pixmap)


def fourier_icon() -> QtGui.QIcon:
    """Curves ▸ 1D Fourier transform: a wave (top) and its spectrum, one sharp peak (bottom)."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    wave = QtGui.QPainterPath(QtCore.QPointF(2, 8))
    for k in range(4):  # a sine wave from cubic segments
        x = 2 + 7 * k
        sign = -1 if k % 2 == 0 else 1
        wave.cubicTo(QtCore.QPointF(x + 2.3, 8 + 7 * sign), QtCore.QPointF(x + 4.7, 8 + 7 * sign),
                     QtCore.QPointF(x + 7, 8))
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 80, 190), 1.8))
    painter.drawPath(wave)
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.2))
    painter.drawLine(2, 30, 30, 30)  # k axis
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 140, 40), 1.8))
    painter.drawPath(_peak_path([(2, 29), (8, 28.5), (12, 28), (14, 18), (16, 28), (22, 29), (30, 29.5)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_small_window(painter: QtGui.QPainter, rect: QtCore.QRectF) -> QtCore.QRectF:
    """A small window (blue title bar, white inside); returns the inside."""
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 60, 110), 1.0))
    painter.setBrush(QtGui.QColor("white"))
    painter.drawRect(rect)
    bar = QtCore.QRectF(rect.left(), rect.top(), rect.width(), 3.5)
    painter.setBrush(QtGui.QColor(50, 100, 200))
    painter.drawRect(bar)
    return QtCore.QRectF(rect.left() + 1.5, bar.bottom() + 1.5, rect.width() - 3, rect.bottom() - bar.bottom() - 3)


def _draw_arrow(painter: QtGui.QPainter, start: QtCore.QPointF, end: QtCore.QPointF) -> None:
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 80, 190), 1.6))
    painter.drawLine(start, end)
    dx, dy = end.x() - start.x(), end.y() - start.y()
    length = max((dx * dx + dy * dy) ** 0.5, 1e-9)
    ux, uy = dx / length, dy / length
    painter.setBrush(QtGui.QColor(30, 80, 190))
    painter.drawPolygon(QtGui.QPolygonF([end, QtCore.QPointF(end.x() - 4 * ux + 3 * uy, end.y() - 4 * uy - 3 * ux),
                                         QtCore.QPointF(end.x() - 4 * ux - 3 * uy, end.y() - 4 * uy + 3 * ux)]))


_THIN_CURVES = [([(1, 22), (4, 18), (7, 21), (10, 15), (13, 19), (16, 16)], QtGui.QColor(215, 30, 30)),
                ([(1, 27), (4, 24), (7, 27), (10, 21), (13, 25), (16, 22)], QtGui.QColor(20, 150, 40)),
                ([(1, 31), (4, 29), (7, 31), (10, 26), (13, 29), (16, 27)], QtGui.QColor(30, 80, 190))]


def average_line_icon() -> QtGui.QIcon:
    """Curves ▸ Average line: thin curves whose mean (thick, black) goes to a new window."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for points, colour in _THIN_CURVES:
        painter.setPen(QtGui.QPen(colour, 1.2))
        painter.drawPath(_peak_path(points))
    inside = _draw_small_window(painter, QtCore.QRectF(13, 1, 18, 15))
    mean = [(inside.left() + inside.width() * t, inside.top() + inside.height() * y)
            for t, y in ((0, 0.8), (0.2, 0.55), (0.4, 0.75), (0.6, 0.25), (0.8, 0.6), (1, 0.4))]
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(_peak_path(mean))
    _draw_arrow(painter, QtCore.QPointF(5, 13), QtCore.QPointF(11, 8))
    painter.end()
    return QtGui.QIcon(pixmap)


def average_spectrum_icon() -> QtGui.QIcon:
    """Grid / line spectroscopy ▸ Average spectrum: a map whose measured points (white dots) give one mean
    spectrum (thick, black) in a new window."""
    pixmap, painter = _canvas()
    tile = QtCore.QRectF(1.5, 16.5, 14, 14)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    for r in range(4):
        for c in range(4):
            value = 0.5 + 0.5 * math.sin(1.4 * c + 0.8 * r)  # a map in the default palette's colours
            painter.setBrush(QtGui.QColor(int(60 + 195 * value), int(25 + 200 * value ** 1.5),
                                          int(10 + 120 * value ** 3)))
            painter.drawRect(QtCore.QRectF(tile.left() + c * 3.5, tile.top() + r * 3.5, 3.8, 3.8))
    painter.setBrush(QtGui.QColor("white"))
    for r in range(3):
        for c in range(3):
            painter.drawEllipse(QtCore.QPointF(tile.left() + 3 + c * 4, tile.top() + 3 + r * 4), 1.1, 1.1)
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(tile)
    inside = _draw_small_window(painter, QtCore.QRectF(13, 1, 18, 15))
    mean = [(inside.left() + inside.width() * t, inside.top() + inside.height() * y)
            for t, y in ((0, 0.3), (0.25, 0.45), (0.45, 0.95), (0.55, 0.95), (0.75, 0.35), (1, 0.5))]
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(_peak_path(mean))
    _draw_arrow(painter, QtCore.QPointF(5, 14), QtCore.QPointF(11, 8))
    painter.end()
    return QtGui.QIcon(pixmap)


def extract_line_icon() -> QtGui.QIcon:
    """Curves ▸ Extract line: one of several curves (red) taken out into a new window."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for points, colour in _THIN_CURVES:
        painter.setPen(QtGui.QPen(colour if colour.red() > 200 else QtGui.QColor(165, 165, 165),
                                  1.8 if colour.red() > 200 else 1.0))
        painter.drawPath(_peak_path(points))
    inside = _draw_small_window(painter, QtCore.QRectF(13, 1, 18, 15))
    line = [(inside.left() + inside.width() * t, inside.top() + inside.height() * y)
            for t, y in ((0, 0.85), (0.2, 0.45), (0.4, 0.75), (0.6, 0.15), (0.8, 0.6), (1, 0.35))]
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 1.8))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(_peak_path(line))
    _draw_arrow(painter, QtCore.QPointF(5, 13), QtCore.QPointF(11, 8))
    painter.end()
    return QtGui.QIcon(pixmap)


def curve_to_image_icon() -> QtGui.QIcon:
    """Curves ▸ Curve to image: stacked curves (left) become the rows of a colour image (right)."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for k, colour in enumerate((QtGui.QColor(215, 30, 30), QtGui.QColor(20, 150, 40), QtGui.QColor(30, 80, 190))):
        top = 4 + 9 * k
        painter.setPen(QtGui.QPen(colour, 1.4))
        painter.drawPath(_peak_path([(1, top + 5), (3.5, top + 2), (6, top + 6), (8.5, top), (11, top + 4)]))
    _draw_arrow(painter, QtCore.QPointF(11.5, 16), QtCore.QPointF(16.5, 16))
    rows, cols = 6, 6
    image = QtCore.QRectF(17.5, 4, 13.5, 24)
    cell_w, cell_h = image.width() / cols, image.height() / rows
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    for r in range(rows):
        for c in range(cols):
            value = 0.5 + 0.5 * math.sin(1.3 * c + 0.9 * r)  # a smooth pattern, coloured as the default palette
            painter.setBrush(QtGui.QColor(int(60 + 195 * value), int(25 + 200 * value ** 1.5), int(10 + 120 * value ** 3)))
            painter.drawRect(QtCore.QRectF(image.left() + c * cell_w, image.top() + r * cell_h, cell_w + 0.3, cell_h + 0.3))
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(image)
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_image_tile(painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
    """A small topography image (terraces in the default palette's colours, pale so that text on it reads)."""
    bands = 5
    width = rect.width() / bands
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    for k in range(bands):
        value = k / (bands - 1)
        painter.setBrush(QtGui.QColor(int(200 + 50 * value), int(160 + 80 * value), int(110 + 110 * value)))
        painter.drawRect(QtCore.QRectF(rect.left() + k * width, rect.top(), width + 0.4, rect.height()))
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 85, 40), 1.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(rect)


def _draw_d_dx_halo(painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
    """The red d/dx with a white outline, readable on an image."""
    painter.save()
    font = named_font("Times New Roman")
    font.setItalic(True)
    font.setBold(True)
    font.setPixelSize(round(rect.height() * 0.46))
    path = QtGui.QPainterPath()
    metrics = QtGui.QFontMetricsF(font)
    for text, top in (("d", True), ("dx", False)):
        width = metrics.horizontalAdvance(text)
        x = rect.center().x() - width / 2
        y = rect.top() + rect.height() * 0.46 - metrics.descent() if top else rect.top() + rect.height() * 0.54 + metrics.ascent()
        path.addText(QtCore.QPointF(x, y), font, text)
    y_line = rect.top() + rect.height() * 0.5
    line = QtGui.QPainterPath(QtCore.QPointF(rect.left() + rect.width() * 0.18, y_line))
    line.lineTo(rect.right() - rect.width() * 0.18, y_line)
    painter.setPen(QtGui.QPen(QtGui.QColor("white"), 3.2, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                              QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    painter.drawPath(line)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(DERIVATIVE_RED)
    painter.drawPath(path)
    painter.setPen(QtGui.QPen(DERIVATIVE_RED, max(1.5, rect.height() / 16)))
    painter.drawPath(line)
    painter.restore()


def image_derivative_icon() -> QtGui.QIcon:
    """Image ▸ Derivative (conventional, along the scan lines): d/dx on a small image — also Curves ▸ Derivative (the
    same tool for curves: one look in both tool bars)."""
    pixmap, painter = _canvas()
    _draw_image_tile(painter, QtCore.QRectF(1.5, 1.5, ICON_SIZE - 3, ICON_SIZE - 3))
    _draw_d_dx_halo(painter, QtCore.QRectF(2, 2, ICON_SIZE - 4, ICON_SIZE - 4))
    painter.end()
    return QtGui.QIcon(pixmap)


def image_derivative_advanced_icon() -> QtGui.QIcon:
    """Image ▸ Derivative advanced: d/dx on a small image with a gear (the settings) — also Curves ▸ Curve derivative
    settings."""
    pixmap, painter = _canvas()
    _draw_image_tile(painter, QtCore.QRectF(1.5, 1.5, ICON_SIZE - 3, ICON_SIZE - 3))
    _draw_d_dx_halo(painter, QtCore.QRectF(0, 4, ICON_SIZE - 9, ICON_SIZE - 5))
    centre, outer, inner = QtCore.QPointF(ICON_SIZE - 8.0, 8.0), 7.2, 5.0  # the gear
    teeth = QtGui.QPolygonF()
    for k in range(16):
        angle = math.pi * 2 * k / 16
        radius = outer if k % 2 == 0 else inner
        for da in (-0.17, 0.17):
            teeth.append(QtCore.QPointF(centre.x() + radius * math.cos(angle + da),
                                        centre.y() + radius * math.sin(angle + da)))
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 50, 70), 1.0))
    painter.setBrush(QtGui.QColor(110, 125, 150))
    painter.drawPolygon(teeth)
    painter.setBrush(QtGui.QColor("white"))
    painter.drawEllipse(centre, 2.2, 2.2)
    painter.end()
    return QtGui.QIcon(pixmap)


_PLANE = [QtCore.QPointF(2, 24), QtCore.QPointF(11, 6), QtCore.QPointF(30, 9), QtCore.QPointF(22, 28)]


def _draw_plane(painter: QtGui.QPainter) -> None:
    """A tilted plane in perspective, shaded from front to back."""
    shade = QtGui.QLinearGradient(QtCore.QPointF(16, 28), QtCore.QPointF(16, 6))
    shade.setColorAt(0.0, QtGui.QColor(120, 170, 230))
    shade.setColorAt(1.0, QtGui.QColor(225, 238, 252))
    painter.setPen(QtGui.QPen(QtGui.QColor(25, 55, 120), 1.4, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtGui.QBrush(shade))
    painter.drawPolygon(QtGui.QPolygonF(_PLANE))


def global_plane_icon() -> QtGui.QIcon:
    """Image ▸ Global plane: a tilted plane."""
    pixmap, painter = _canvas()
    _draw_plane(painter)
    painter.end()
    return QtGui.QIcon(pixmap)


def local_plane_icon() -> QtGui.QIcon:
    """Image ▸ Local plane: the tilted plane with two areas drawn on it (green)."""
    pixmap, painter = _canvas()
    _draw_plane(painter)
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 150, 0), 1.6))
    painter.setBrush(QtGui.QColor(120, 220, 120, 110))
    for corners in (((9, 12), (15, 11.2), (12.5, 17), (6.5, 17.8)), ((15, 19), (22, 18), (19.5, 24), (12.5, 25))):
        painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in corners]))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_bowed_sheet(painter: QtGui.QPainter) -> None:
    """The tilted sheet of the plane buttons, bent upwards (a 2nd-order surface), with a red parabola."""
    p0, p1, p2, p3 = _PLANE
    path = QtGui.QPainterPath(p0)
    path.lineTo(p1)
    path.quadTo(QtCore.QPointF(20, -2), p2)   # back edge: bent
    path.lineTo(p3)
    path.quadTo(QtCore.QPointF(12, 18), p0)   # front edge: bent
    path.closeSubpath()
    shade = QtGui.QLinearGradient(QtCore.QPointF(16, 28), QtCore.QPointF(16, 4))
    shade.setColorAt(0.0, QtGui.QColor(120, 170, 230))
    shade.setColorAt(1.0, QtGui.QColor(225, 238, 252))
    painter.setPen(QtGui.QPen(QtGui.QColor(25, 55, 120), 1.4, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtGui.QBrush(shade))
    painter.drawPath(path)
    painter.setPen(QtGui.QPen(QtGui.QColor(200, 30, 30), 1.6, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    parabola = QtGui.QPainterPath(QtCore.QPointF(6.5, 15))
    parabola.quadTo(QtCore.QPointF(16, 3), QtCore.QPointF(26, 18.5))
    painter.drawPath(parabola)


def global_fit2_icon() -> QtGui.QIcon:
    """Image ▸ Fit 2nd (global): the sheet bent into a 2nd-order surface."""
    pixmap, painter = _canvas()
    _draw_bowed_sheet(painter)
    painter.end()
    return QtGui.QIcon(pixmap)


def local_fit2_icon() -> QtGui.QIcon:
    """Image ▸ Fit 2nd (local): the bent sheet with two areas drawn on it (green, as Local plane)."""
    pixmap, painter = _canvas()
    _draw_bowed_sheet(painter)
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 150, 0), 1.6))
    painter.setBrush(QtGui.QColor(120, 220, 120, 110))
    for corners in (((8, 16), (13, 15.2), (11, 20.5), (6, 21.3)), ((16, 20), (22, 19), (20, 24.5), (14, 25.5))):
        painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in corners]))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_waved_sheet(painter: QtGui.QPainter) -> None:
    """The tilted sheet of the plane buttons, waved (a surface of higher order), with a red wave of a polynomial on
    it and an italic "n" (any order) in the free corner, white-edged."""
    p0, p1, p2, p3 = _PLANE
    path = QtGui.QPainterPath(p0)
    path.lineTo(p1)
    path.cubicTo(QtCore.QPointF(17, -1), QtCore.QPointF(23, 14), p2)   # back edge: a wave
    path.lineTo(p3)
    path.cubicTo(QtCore.QPointF(16, 21), QtCore.QPointF(9, 31), p0)    # front edge: a wave
    path.closeSubpath()
    shade = QtGui.QLinearGradient(QtCore.QPointF(16, 28), QtCore.QPointF(16, 4))
    shade.setColorAt(0.0, QtGui.QColor(120, 170, 230))
    shade.setColorAt(1.0, QtGui.QColor(225, 238, 252))
    painter.setPen(QtGui.QPen(QtGui.QColor(25, 55, 120), 1.4, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtGui.QBrush(shade))
    painter.drawPath(path)
    painter.setPen(QtGui.QPen(QtGui.QColor(200, 30, 30), 1.6, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    wave = QtGui.QPainterPath(QtCore.QPointF(6.5, 17))
    wave.cubicTo(QtCore.QPointF(12, 4), QtCore.QPointF(19, 25), QtCore.QPointF(26.5, 12))
    painter.drawPath(wave)
    font = named_font("Times New Roman")
    font.setItalic(True)
    font.setBold(True)
    font.setPixelSize(15)
    letter = QtGui.QPainterPath()
    letter.addText(QtCore.QPointF(0.5, 11), font, "n")
    painter.setPen(QtGui.QPen(QtGui.QColor("white"), 3.0, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                              QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(letter)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(200, 30, 30))
    painter.drawPath(letter)


def global_poly_fit_icon() -> QtGui.QIcon:
    """Image ▸ Polynomial fit (global): the sheet waved into a surface of order n."""
    pixmap, painter = _canvas()
    _draw_waved_sheet(painter)
    painter.end()
    return QtGui.QIcon(pixmap)


def local_poly_fit_icon() -> QtGui.QIcon:
    """Image ▸ Polynomial fit (local): the waved sheet with two areas drawn on it (green, as Local plane)."""
    pixmap, painter = _canvas()
    _draw_waved_sheet(painter)
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 150, 0), 1.6))
    painter.setBrush(QtGui.QColor(120, 220, 120, 110))
    for corners in (((9, 17), (14, 16.2), (12, 21.5), (7, 22.3)), ((17, 20), (23, 19), (21, 24.5), (15, 25.5))):
        painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in corners]))
    painter.end()
    return QtGui.QIcon(pixmap)


def flatten_icon() -> QtGui.QIcon:
    """Image ▸ Flatten: scan lines at different heights (striped, left) made even (right)."""
    pixmap, painter = _canvas()
    tile = QtCore.QRectF(1.5, 3.5, ICON_SIZE - 3, ICON_SIZE - 7)
    lines = 6
    height = tile.height() / lines
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    for k, value in enumerate((0.25, 0.85, 0.45, 1.0, 0.15, 0.65)):  # the offsets of the scan lines
        top = tile.top() + k * height
        painter.setBrush(QtGui.QColor(int(110 + 140 * value), int(60 + 150 * value), int(20 + 90 * value)))
        painter.drawRect(QtCore.QRectF(tile.left(), top, tile.width() / 2, height + 0.3))
        painter.setBrush(QtGui.QColor(200, 150, 70) if k % 2 else QtGui.QColor(196, 146, 66))  # even
        painter.drawRect(QtCore.QRectF(tile.center().x(), top, tile.width() / 2, height + 0.3))
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 85, 40), 1.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(tile)
    centre = tile.center()  # the arrow: striped -> even
    painter.setPen(QtGui.QPen(QtGui.QColor("white"), 4.0, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
    painter.drawLine(QtCore.QPointF(centre.x() - 6, centre.y()), QtCore.QPointF(centre.x() + 3, centre.y()))
    _draw_arrow(painter, QtCore.QPointF(centre.x() - 6, centre.y()), QtCore.QPointF(centre.x() + 6, centre.y()))
    painter.end()
    return QtGui.QIcon(pixmap)


def reverse_icon() -> QtGui.QIcon:
    """Process ▸ Reverse: a bold "-Z" (the colour scale turned upside down)."""
    pixmap, painter = _canvas()
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize(22)
    _haloed_text(painter, font, "-Z", QtGui.QColor(0, 0, 0))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_scale_s(painter: QtGui.QPainter, colour: QtGui.QColor, right: float) -> None:
    """A bold "S" over a little scale bar with ticks (the scale bar buttons)."""
    font = named_font("Times New Roman")
    font.setBold(True)
    font.setPixelSize(19)
    painter.setFont(font)
    painter.setPen(colour)
    painter.drawText(QtCore.QRectF(0, -1, right, 22), QtCore.Qt.AlignmentFlag.AlignCenter, "S")
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 40, 150), 2.0, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.FlatCap))
    left, end, y = 4.0, right - 4.0, 23.0
    painter.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(end, y))
    for k in range(5):
        x = left + (end - left) * k / 4
        painter.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x, y + (6 if k in (0, 4) else 3.5)))


def show_scale_bar_icon() -> QtGui.QIcon:
    """Image ▸ Show scale bar: "S" over a scale bar (blue)."""
    pixmap, painter = _canvas()
    _draw_scale_s(painter, QtGui.QColor(20, 40, 150), ICON_SIZE)
    painter.end()
    return QtGui.QIcon(pixmap)


def edit_scale_bar_icon() -> QtGui.QIcon:
    """Image ▸ Edit scale bar: the scale bar "S" (yellow) with a pencil."""
    pixmap, painter = _canvas()
    _draw_scale_s(painter, QtGui.QColor(225, 175, 0), ICON_SIZE - 6)
    painter.translate(23, 9)  # a small pencil at the top right
    painter.rotate(-45)
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 70, 0), 0.8))
    painter.setBrush(QtGui.QColor(250, 200, 30))
    painter.drawRect(QtCore.QRectF(2, -2.2, 9, 4.4))
    painter.setBrush(QtGui.QColor(245, 220, 175))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(2, -2.2), QtCore.QPointF(2, 2.2), QtCore.QPointF(-2.5, 0)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def _haloed_text(painter: QtGui.QPainter, font: QtGui.QFont, text: str, colour: QtGui.QColor) -> None:
    """``text`` centred in the icon, in ``colour`` with a thin light halo: dark letters seen on a dark tool bar too
    (View ▸ Theme: Dark), the halo barely seen on a light one."""
    letters = QtGui.QPainterPath()
    letters.addText(0, 0, font, text)
    box = letters.boundingRect()
    letters.translate((ICON_SIZE - box.width()) / 2 - box.left(), (ICON_SIZE - box.height()) / 2 - box.top())
    painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 200), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(letters)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawPath(letters)


def _view_text_icon(text: str, colour: QtGui.QColor) -> QtGui.QIcon:
    pixmap, painter = _canvas()
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize(20)
    _haloed_text(painter, font, text, colour)
    painter.end()
    return QtGui.QIcon(pixmap)


def view_2d_icon() -> QtGui.QIcon:
    """Image ▸ Top view: "2D" (blue; capitals, user's wish)."""
    return _view_text_icon("2D", QtGui.QColor(20, 40, 150))


def view_3d_icon() -> QtGui.QIcon:
    """Image ▸ 3D view: "3D" (red; capitals, user's wish)."""
    return _view_text_icon("3D", QtGui.QColor(210, 25, 25))


def settings_3d_icon() -> QtGui.QIcon:
    """Image ▸ 3D settings: a lit surface on its base, seen at an angle, with a gear and the letters "3D" (user's wish:
    clearer)."""
    pixmap, painter = _canvas()
    painter.translate(0, 3)  # (the surface lower: room for "3D" at the top left)
    top = [QtCore.QPointF(2, 16), QtCore.QPointF(14, 9), QtCore.QPointF(29, 13), QtCore.QPointF(17, 21)]
    painter.setPen(QtGui.QPen(QtGui.QColor(70, 70, 70), 1.0))
    painter.setBrush(QtGui.QColor(170, 170, 170))  # base walls
    painter.drawPolygon(QtGui.QPolygonF([top[0], top[3], QtCore.QPointF(17, 26), QtCore.QPointF(2, 21)]))
    painter.setBrush(QtGui.QColor(120, 120, 120))
    painter.drawPolygon(QtGui.QPolygonF([top[3], top[2], QtCore.QPointF(29, 18), QtCore.QPointF(17, 26)]))
    surface = QtGui.QLinearGradient(top[0], top[2])
    surface.setColorAt(0.0, QtGui.QColor(140, 50, 10))
    surface.setColorAt(0.5, QtGui.QColor(240, 150, 30))
    surface.setColorAt(1.0, QtGui.QColor(255, 235, 120))
    painter.setBrush(QtGui.QBrush(surface))
    path = QtGui.QPainterPath(top[0])  # the surface with a bump
    path.lineTo(top[1])
    path.lineTo(top[2])
    path.lineTo(top[3])
    path.cubicTo(QtCore.QPointF(13, 14), QtCore.QPointF(9, 6), QtCore.QPointF(6, 15))
    path.closeSubpath()
    painter.drawPath(path)
    painter.translate(0, -3)
    font = named_font("Arial")  # "3D", red as the 3D view's, on a light halo over the surface
    font.setBold(True)
    font.setPixelSize(13)
    letters = QtGui.QPainterPath()
    letters.addText(0, 0, font, "3D")
    box = letters.boundingRect()
    letters.translate(1.0 - box.left(), 1.0 - box.top())
    painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 220), 2.4, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(letters)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(200, 20, 20))
    painter.drawPath(letters)
    centre, outer, inner = QtCore.QPointF(ICON_SIZE - 7.0, 7.0), 6.3, 4.2  # the gear: settings
    teeth = QtGui.QPolygonF()
    for k in range(16):
        angle = math.pi * 2 * k / 16
        radius = outer if k % 2 == 0 else inner
        for da in (-0.17, 0.17):
            teeth.append(QtCore.QPointF(centre.x() + radius * math.cos(angle + da),
                                        centre.y() + radius * math.sin(angle + da)))
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 50, 70), 1.0))
    painter.setBrush(QtGui.QColor(110, 125, 150))
    painter.drawPolygon(teeth)
    painter.setBrush(QtGui.QColor("white"))
    painter.drawEllipse(centre, 2.0, 2.0)
    painter.end()
    return QtGui.QIcon(pixmap)


def equalize_icon() -> QtGui.QIcon:
    """Image ▸ Equalize: a peaked height distribution made flat (green bars, as the chart of the Equalize
    window), an arrow between them."""
    pixmap, painter = _canvas()
    base, width = 27.0, 2.2
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(30, 160, 60))
    for k, height in enumerate((5, 14, 20, 9)):  # before: most heights in a narrow range
        painter.drawRect(QtCore.QRectF(2 + k * 2.8, base - height, width, height))
    for k in range(4):  # after: spread evenly
        painter.drawRect(QtCore.QRectF(19.5 + k * 2.8, base - 12, width, 12))
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1.0))
    painter.drawLine(QtCore.QPointF(1, base + 0.5), QtCore.QPointF(31, base + 0.5))  # the axis
    _draw_arrow(painter, QtCore.QPointF(13.5, 16), QtCore.QPointF(18.5, 16))
    painter.end()
    return QtGui.QIcon(pixmap)


def image_smooth_icon() -> QtGui.QIcon:
    """Image ▸ Smooth: the 3 × 3 pixels averaged (a pale grid of 3 × 3 pixels), a jagged red line made a
    smooth dark arch over it — also Curves ▸ Smooth (the 3-point average)."""
    pixmap, painter = _canvas()
    cell, x0, y0 = 8.4, 3.4, 3.4
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    for r, row in enumerate(((236, 214, 190), (222, 198, 238), (206, 230, 214))):
        for c in range(3):
            shade = row[c]
            painter.setBrush(QtGui.QColor(shade, shade - 18, shade - 52))  # pale orange pixels
            painter.drawRect(QtCore.QRectF(x0 + c * cell, y0 + r * cell, cell, cell))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(150, 120, 90), 0.8))
    for k in (1, 2):
        painter.drawLine(QtCore.QPointF(x0 + k * cell, y0), QtCore.QPointF(x0 + k * cell, y0 + 3 * cell))
        painter.drawLine(QtCore.QPointF(x0, y0 + k * cell), QtCore.QPointF(x0 + 3 * cell, y0 + k * cell))
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 70, 50), 1.0))
    painter.drawRect(QtCore.QRectF(x0, y0, 3 * cell, 3 * cell))
    jagged = _peak_path([(5, 26), (9, 20), (11, 22), (14, 14), (17, 16), (20, 9), (22, 13), (25, 11), (28, 19)])
    painter.setPen(QtGui.QPen(QtGui.QColor(225, 25, 25), 1.6))
    painter.drawPath(jagged)
    arch = QtGui.QPainterPath(QtCore.QPointF(5, 26))
    arch.cubicTo(QtCore.QPointF(9, 12), QtCore.QPointF(15, 7), QtCore.QPointF(20, 9))
    arch.cubicTo(QtCore.QPointF(24, 10.5), QtCore.QPointF(26.5, 14), QtCore.QPointF(28, 19))
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 2.4, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    painter.drawPath(arch)
    painter.end()
    return QtGui.QIcon(pixmap)


def gaussian_smooth_icon() -> QtGui.QIcon:
    """Image ▸ Gaussian smooth: three Gaussians of one height, wide (black), middle (red) and narrow
    (green)."""
    pixmap, painter = _canvas()
    base, top, centre = 28.0, 5.0, 16.0
    for width, colour in ((7.5, QtGui.QColor(30, 30, 30)), (4.6, QtGui.QColor(220, 30, 30)),
                          (2.6, QtGui.QColor(20, 170, 40))):
        path = QtGui.QPainterPath()
        for k in range(61):
            x = 1.5 + 29 * k / 60
            y = base - (base - top) * math.exp(-((x - centre) / width) ** 2)
            path.lineTo(x, y) if k else path.moveTo(x, y)
        painter.setPen(QtGui.QPen(colour, 2.2, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
        painter.drawPath(path)
    painter.end()
    return QtGui.QIcon(pixmap)


def matrix_convolution_icon() -> QtGui.QIcon:
    """Image ▸ Matrix convolution: a 3 × 3 matrix of white cells with signs (− + −)."""
    pixmap, painter = _canvas()
    cell, x0, y0 = 9.0, 2.5, 2.5
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 1.6))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    for r in range(3):
        for c in range(3):
            painter.drawRect(QtCore.QRectF(x0 + c * cell, y0 + r * cell, cell, cell))
    signs = ("−", "▲", "−", "−", "+", "−", "■", "▲", "■")
    font = named_font("Arial")
    font.setBold(True)
    for k, sign in enumerate(signs):
        font.setPixelSize(11 if sign in "+−" else 6)
        painter.setFont(font)
        rect = QtCore.QRectF(x0 + (k % 3) * cell, y0 + (k // 3) * cell, cell, cell)
        painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, sign)
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_magnifier(painter: QtGui.QPainter, cx: float, cy: float, radius: float) -> None:
    """A magnifying glass: cyan lens, dark rim, blue handle to the lower right."""
    handle = QtGui.QPen(QtGui.QColor(20, 50, 200), radius * 0.62, QtCore.Qt.PenStyle.SolidLine,
                        QtCore.Qt.PenCapStyle.RoundCap)
    painter.setPen(handle)
    d = radius / math.sqrt(2)
    painter.drawLine(QtCore.QPointF(cx + d * 1.1, cy + d * 1.1), QtCore.QPointF(cx + d * 2.3, cy + d * 2.3))
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), max(1.2, radius / 5)))
    lens = QtGui.QRadialGradient(QtCore.QPointF(cx - radius / 3, cy - radius / 3), radius * 1.2)
    lens.setColorAt(0.0, QtGui.QColor(210, 255, 255))
    lens.setColorAt(1.0, QtGui.QColor(0, 215, 235))
    painter.setBrush(QtGui.QBrush(lens))
    painter.drawEllipse(QtCore.QPointF(cx, cy), radius, radius)


def image_zoom_icon() -> QtGui.QIcon:
    """Image ▸ Zoom: a magnifying glass with a cyan lens and a blue handle — also Curves ▸ Zoom."""
    pixmap, painter = _canvas()
    _draw_magnifier(painter, 12.5, 12.5, 8.5)
    painter.end()
    return QtGui.QIcon(pixmap)


def multiple_zoom_icon() -> QtGui.QIcon:
    """Image ▸ Multiple zoom: the magnifying glass inside two nested yellow frames."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for inset, colour in ((2.0, QtGui.QColor(230, 190, 0)), (6.5, QtGui.QColor(250, 220, 0))):
        painter.setPen(QtGui.QPen(QtGui.QColor(120, 95, 0), 3.4))
        painter.drawRect(QtCore.QRectF(inset, inset, ICON_SIZE - 2 * inset, ICON_SIZE - 2 * inset))
        painter.setPen(QtGui.QPen(colour, 2.0))
        painter.drawRect(QtCore.QRectF(inset, inset, ICON_SIZE - 2 * inset, ICON_SIZE - 2 * inset))
    _draw_magnifier(painter, 14.0, 14.0, 4.6)
    painter.end()
    return QtGui.QIcon(pixmap)


def centred_zoom_icon() -> QtGui.QIcon:
    """Image ▸ Centred zoom: a dashed area (a rectangle, its size typed) with a red cross at its centre, and the
    magnifying glass of Zoom at its lower right."""
    pixmap, painter = _canvas()
    area = QtCore.QRectF(2.5, 5.5, 23.0, 16.0)
    painter.setBrush(QtGui.QColor(255, 236, 150))
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 95, 0), 2.2))
    painter.drawRect(area)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(250, 220, 0), 1.4, QtCore.Qt.PenStyle.DashLine))
    painter.drawRect(area)
    centre = area.center()
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    for dx, dy in ((5.5, 0.0), (0.0, 5.5)):
        painter.drawLine(QtCore.QPointF(centre.x() - dx, centre.y() - dy),
                         QtCore.QPointF(centre.x() + dx, centre.y() + dy))
    _draw_magnifier(painter, 21.5, 21.5, 4.6)
    painter.end()
    return QtGui.QIcon(pixmap)


def polygon_zoom_icon() -> QtGui.QIcon:
    """Image ▸ Polygon zoom: a dashed hexagon (an area of any shape) with a red cross at its centre, and the
    magnifying glass of Zoom at its lower right."""
    pixmap, painter = _canvas()
    centre = QtCore.QPointF(13.0, 13.0)
    hexagon = QtGui.QPolygonF([centre + QtCore.QPointF(11.0 * math.cos(math.radians(60 * k)),
                                                       11.0 * math.sin(math.radians(60 * k))) for k in range(6)])
    painter.setBrush(QtGui.QColor(255, 236, 150))
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 95, 0), 2.2))
    painter.drawPolygon(hexagon)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(250, 220, 0), 1.4, QtCore.Qt.PenStyle.DashLine))
    painter.drawPolygon(hexagon)
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    for dx, dy in ((4.5, 0.0), (0.0, 4.5)):
        painter.drawLine(QtCore.QPointF(centre.x() - dx, centre.y() - dy),
                         QtCore.QPointF(centre.x() + dx, centre.y() + dy))
    _draw_magnifier(painter, 22.5, 22.5, 4.6)
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_profile_frame(painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
    """A small graph (white, dark red frame) with a green profile and its axes."""
    painter.setPen(QtGui.QPen(QtGui.QColor(150, 30, 20), 1.6))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(rect)
    left, bottom = rect.left() + 0.2 * rect.width(), rect.bottom() - 0.2 * rect.height()
    painter.setPen(QtGui.QPen(QtGui.QColor(70, 70, 70), 1.0))
    painter.drawLine(QtCore.QPointF(left, rect.top() + 0.15 * rect.height()), QtCore.QPointF(left, bottom))
    painter.drawLine(QtCore.QPointF(left, bottom), QtCore.QPointF(rect.right() - 0.12 * rect.width(), bottom))
    shape = [(0.0, 0.85), (0.22, 0.55), (0.42, 0.1), (0.6, 0.6), (0.78, 0.35), (1.0, 0.7)]
    x0, x1 = left + 1.5, rect.right() - 0.12 * rect.width()
    y0, y1 = rect.top() + 0.18 * rect.height(), bottom - 1.5
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 140, 40), 1.8))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(_peak_path([(x0 + fx * (x1 - x0), y0 + fy * (y1 - y0)) for fx, fy in shape]))


def profile_icon() -> QtGui.QIcon:
    """Image ▸ Profile: a small graph with a green profile."""
    pixmap, painter = _canvas()
    _draw_profile_frame(painter, QtCore.QRectF(2.5, 2.5, ICON_SIZE - 5, ICON_SIZE - 5))
    painter.end()
    return QtGui.QIcon(pixmap)


def multiple_profile_icon() -> QtGui.QIcon:
    """Image ▸ Multiple profile: two of the profile graphs, one behind the other."""
    pixmap, painter = _canvas()
    _draw_profile_frame(painter, QtCore.QRectF(9.5, 1.5, ICON_SIZE - 11, ICON_SIZE - 11))
    _draw_profile_frame(painter, QtCore.QRectF(1.5, 9.5, ICON_SIZE - 11, ICON_SIZE - 11))
    painter.end()
    return QtGui.QIcon(pixmap)


def fft2d_icon() -> QtGui.QIcon:
    """Image ▸ 2D FFT: red "FFT" over a wave."""
    pixmap, painter = _canvas()
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize(13)
    painter.setFont(font)
    painter.setPen(QtGui.QColor(215, 25, 25))
    painter.drawText(QtCore.QRectF(0, 1, ICON_SIZE, 15), QtCore.Qt.AlignmentFlag.AlignCenter, "FFT")
    wave = QtGui.QPainterPath(QtCore.QPointF(3, 23))
    for k in range(4):
        x = 3 + 6.5 * k
        sign = -1 if k % 2 == 0 else 1
        wave.cubicTo(QtCore.QPointF(x + 2.2, 23 + 6 * sign), QtCore.QPointF(x + 4.3, 23 + 6 * sign),
                     QtCore.QPointF(x + 6.5, 23))
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1.8))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(wave)
    painter.end()
    return QtGui.QIcon(pixmap)


def image_redimension_icon() -> QtGui.QIcon:
    """Image ▸ Redimension: a small square with an arrow to the corner of a larger one — also Curves ▸ Redimension."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0, QtCore.Qt.PenStyle.DashLine))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(QtCore.QRectF(3.5, 3.5, 25, 25))
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1.2))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(3.5, 18.5, 10, 10))
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 2.0))
    painter.drawLine(QtCore.QPointF(11, 21), QtCore.QPointF(26, 6))
    painter.setBrush(QtGui.QColor(20, 20, 20))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(28, 4), QtCore.QPointF(19, 6.5), QtCore.QPointF(25.5, 13)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def merge_icon() -> QtGui.QIcon:
    """Image ▸ Merge: a bold black "+"."""
    pixmap, painter = _canvas()
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(15, 15, 15))
    painter.drawRect(QtCore.QRectF(13, 5, 6, 22))
    painter.drawRect(QtCore.QRectF(5, 13, 22, 6))
    painter.end()
    return QtGui.QIcon(pixmap)


def mirror_icon(kind: str) -> QtGui.QIcon:
    """Image ▸ Horizontal mirror (▶|◀) / Vertical mirror (the same turned)."""
    pixmap, painter = _canvas()
    if kind == "vertical":
        painter.translate(ICON_SIZE / 2, ICON_SIZE / 2)
        painter.rotate(90)
        painter.translate(-ICON_SIZE / 2, -ICON_SIZE / 2)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(15, 15, 15))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(3, 8), QtCore.QPointF(14, 16), QtCore.QPointF(3, 24)]))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(29, 8), QtCore.QPointF(18, 16), QtCore.QPointF(29, 24)]))
    painter.setPen(QtGui.QPen(QtGui.QColor(15, 15, 15), 1.6))
    painter.drawLine(QtCore.QPointF(16, 3), QtCore.QPointF(16, 29))
    painter.end()
    return QtGui.QIcon(pixmap)


def rotate_icon(kind: str) -> QtGui.QIcon:
    """Image ▸ Rotate: a blue circular arrow (counter-clockwise for +90°, clockwise for −90°) around the angle
    ("90", "-90", "180", or "θ" for a chosen angle)."""
    pixmap, painter = _canvas()
    clockwise = kind == "-90"
    rect = QtCore.QRectF(4, 4, 24, 24)
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 80, 190), 2.2))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawArc(rect, 110 * 16, 290 * 16 * (-1 if clockwise else 1))
    end = math.radians(110 + (-290 if clockwise else 290))   # the arrow head at the arc's end
    x, y = 16 + 12 * math.cos(end), 16 - 12 * math.sin(end)
    tangent = end + (-math.pi / 2 if clockwise else math.pi / 2)
    tx, ty = math.cos(tangent), -math.sin(tangent)
    nx, ny = -ty, tx
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(30, 80, 190))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x + 5 * tx, y + 5 * ty),
                                         QtCore.QPointF(x - 2 * tx + 4 * nx, y - 2 * ty + 4 * ny),
                                         QtCore.QPointF(x - 2 * tx - 4 * nx, y - 2 * ty - 4 * ny)]))
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize({"90": 10, "-90": 8, "180": 8}.get(kind, 12))
    painter.setFont(font)
    painter.setPen(QtGui.QColor(20, 20, 20))
    painter.drawText(QtCore.QRectF(4, 4, 24, 24), QtCore.Qt.AlignmentFlag.AlignCenter,
                     {"90": "90", "-90": "−90", "180": "180"}.get(kind, "θ"))
    painter.end()
    return QtGui.QIcon(pixmap)


def image_recalibrate_icon(multiple: bool = False) -> QtGui.QIcon:
    """Image ▸ Recalibrate an image (a framed white square with an X) / multiple images (yellow) — also Curves ▸
    Recalibrate a curve / Multiple recalibrate."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 2.0))
    painter.setBrush(QtGui.QColor(250, 215, 40) if multiple else QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(4, 4, 24, 24))
    painter.setPen(QtGui.QPen(QtGui.QColor(15, 15, 15), 3.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    painter.drawLine(QtCore.QPointF(10, 10), QtCore.QPointF(22, 22))
    painter.drawLine(QtCore.QPointF(22, 10), QtCore.QPointF(10, 22))
    painter.end()
    return QtGui.QIcon(pixmap)


def lockin_icon() -> QtGui.QIcon:
    """Process ▸ Lock-in Calibration (images and curves): the lock-in's modulation (a blue sine wave) turned into
    siemens (a bold green "S")."""
    pixmap, painter = _canvas()
    wave = QtGui.QPainterPath(QtCore.QPointF(2, 8))
    for k in range(1, 41):
        x = 2 + 18 * k / 40
        wave.lineTo(x, 8 - 5 * math.sin(2 * math.pi * 2 * k / 40))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 80, 190), 2.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(wave)
    _draw_arrow(painter, QtCore.QPointF(5, 16), QtCore.QPointF(12, 25))
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize(22)
    painter.setFont(font)
    painter.setPen(QtGui.QColor(20, 140, 60))
    painter.drawText(QtCore.QRectF(12, 10, 20, 22), QtCore.Qt.AlignmentFlag.AlignCenter, "S")
    painter.end()
    return QtGui.QIcon(pixmap)


def x_offset_icon() -> QtGui.QIcon:
    """Curves ▸ Bias auto offset correction: an I(V) curve (green, dashed) crossing zero right of V = 0, moved (a
    blue arrow along the bias) to cross it at V = 0 (red)."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.2))
    painter.drawLine(QtCore.QPointF(2, 15), QtCore.QPointF(30, 15))  # I = 0
    painter.drawLine(QtCore.QPointF(11, 2), QtCore.QPointF(11, 26))  # V = 0

    def current(zero: float) -> list[tuple[float, float]]:
        return [(x, 15 - 9 * math.tanh((x - zero) / 4.5)) for x in range(2, 31)]

    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 1.8, QtCore.Qt.PenStyle.DashLine))
    painter.drawPath(_peak_path(current(21)))
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(_peak_path(current(11)))
    _draw_arrow(painter, QtCore.QPointF(22, 29), QtCore.QPointF(12, 29))
    painter.end()
    return QtGui.QIcon(pixmap)


def remove_lines_icon(multiple: bool = False, auto: bool = False) -> QtGui.QIcon:
    """Image ▸ Remove Lines: scan lines, one of them crossed out in red (multiple: in a red frame; auto — Auto Remove
    Lines —: a blue "A" in the corner)."""
    pixmap, painter = _canvas()
    if multiple:
        painter.setPen(QtGui.QPen(QtGui.QColor(200, 30, 30), 1.6))
        painter.setBrush(QtGui.QColor(255, 255, 255))
        painter.drawRect(QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.2))
    for y in (7, 11, 21, 25):
        painter.drawLine(QtCore.QPointF(5, y), QtCore.QPointF(27, y))
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 2.4, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    painter.drawLine(QtCore.QPointF(4, 16), QtCore.QPointF(28, 16))
    painter.drawLine(QtCore.QPointF(10, 9), QtCore.QPointF(22, 23))
    painter.drawLine(QtCore.QPointF(22, 9), QtCore.QPointF(10, 23))
    if auto:  # (found by itself: an "A" badge, bottom right)
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255), 1.2))
        painter.setBrush(QtGui.QColor(30, 80, 190))
        painter.drawEllipse(QtCore.QRectF(17.5, 17.5, 13, 13))
        font = painter.font()
        font.setPixelSize(10)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QtCore.QRectF(17.5, 17.5, 13, 13), QtCore.Qt.AlignmentFlag.AlignCenter, "A")
    painter.end()
    return QtGui.QIcon(pixmap)


def correlation_icon(cross: bool = False) -> QtGui.QIcon:
    """Image ▸ Correlation: a dark square with the bright central peak and its neighbours (cross: a second,
    shifted square behind it)."""
    pixmap, painter = _canvas()
    if cross:
        painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1.0))
        painter.setBrush(QtGui.QColor(120, 60, 20))
        painter.drawRect(QtCore.QRectF(9.5, 1.5, 21, 21))
    square = QtCore.QRectF(1.5, 9.5 if cross else 3.5, 21 if cross else 25, 21 if cross else 25)
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.0))
    painter.setBrush(QtGui.QColor(40, 15, 5))
    painter.drawRect(square)
    centre = square.center()
    step = square.width() / 3.4
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    for dx, dy, radius in ((0, 0, 3.6), (step, 0, 1.8), (-step, 0, 1.8), (step / 2, step * 0.87, 1.8),
                           (-step / 2, step * 0.87, 1.8), (step / 2, -step * 0.87, 1.8), (-step / 2, -step * 0.87, 1.8)):
        glow = QtGui.QRadialGradient(centre + QtCore.QPointF(dx, dy), radius)
        glow.setColorAt(0.0, QtGui.QColor(255, 250, 200))
        glow.setColorAt(1.0, QtGui.QColor(230, 120, 20, 0))
        painter.setBrush(QtGui.QBrush(glow))
        painter.drawEllipse(centre + QtCore.QPointF(dx, dy), radius, radius)
    painter.end()
    return QtGui.QIcon(pixmap)


def intensity_histogram_icon() -> QtGui.QIcon:
    """Image ▸ Correlation ▸ Intensity Histogram (user's wish): the counts of two images' values — bright cells along
    the diagonal of a dark square, as two correlated images give."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.0))
    painter.setBrush(QtGui.QColor(20, 20, 60))
    painter.drawRect(QtCore.QRectF(3.5, 3.5, 25, 25))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    cell = 25 / 6
    for col, row, level in ((0, 5, 70), (1, 4, 150), (1, 5, 90), (2, 3, 230), (2, 4, 140), (3, 2, 255), (3, 3, 200),
                            (4, 1, 170), (4, 2, 120), (5, 0, 90), (3, 4, 70), (2, 2, 80)):
        painter.setBrush(QtGui.QColor(255, 120 + level // 2, level // 3))
        painter.drawRect(QtCore.QRectF(3.5 + col * cell, 3.5 + row * cell, cell, cell))
    painter.end()
    return QtGui.QIcon(pixmap)


def symmetrize_icon() -> QtGui.QIcon:
    """Image ▸ Rotate ▸ Symmetrize (user's wish): six spots on a hexagon, made alike by the rotations — a circular
    arrow around them."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 80, 190), 2.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawArc(QtCore.QRectF(3, 3, 26, 26), 100 * 16, 300 * 16)
    end = math.radians(40)
    x, y = 16 + 13 * math.cos(end), 16 - 13 * math.sin(end)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(30, 80, 190))
    tx, ty = math.cos(end + math.pi / 2), -math.sin(end + math.pi / 2)
    nx, ny = -ty, tx
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x + 5 * tx, y + 5 * ty),
                                         QtCore.QPointF(x - 2 * tx + 4 * nx, y - 2 * ty + 4 * ny),
                                         QtCore.QPointF(x - 2 * tx - 4 * nx, y - 2 * ty - 4 * ny)]))
    painter.setBrush(QtGui.QColor(230, 120, 20))
    for k in range(6):
        angle = math.radians(60 * k + 30)
        painter.drawEllipse(QtCore.QPointF(16 + 7 * math.cos(angle), 16 - 7 * math.sin(angle)), 2.2, 2.2)
    painter.end()
    return QtGui.QIcon(pixmap)


def roughness_icon() -> QtGui.QIcon:
    """Image ▸ Roughness Analysis: a green mountain."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.setPen(QtGui.QPen(QtGui.QColor(10, 90, 20), 1.2))
    painter.setBrush(QtGui.QColor(20, 160, 40))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(5, 27), QtCore.QPointF(16, 6), QtCore.QPointF(27, 27)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def flooding_icon() -> QtGui.QIcon:
    """Image ▸ Flooding: holes as black dots."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(15, 15, 15))
    for x, y in ((9, 9), (23, 9), (16, 16), (9, 23), (23, 23)):
        painter.drawEllipse(QtCore.QPointF(x, y), 3.0, 3.0)
    painter.end()
    return QtGui.QIcon(pixmap)


def image_to_curve_icon() -> QtGui.QIcon:
    """Image ▸ Image to curve: a small image and a green curve."""
    pixmap, painter = _canvas()
    _draw_image_tile(painter, QtCore.QRectF(1.5, 1.5, 17, 17))
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(11.5, 13.5, 19, 17))
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 1.6))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(_peak_path([(13, 27), (16, 22), (19, 25), (23, 17), (26, 23), (29, 19)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def extremes_icon() -> QtGui.QIcon:
    """Image ▸ Find Maximum and Minimum: a dashed area with a green ▲ (maximum) and a red ▼ (minimum)."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1.0, QtCore.Qt.PenStyle.DashLine))
    painter.setBrush(QtGui.QColor(245, 245, 245))
    painter.drawRect(QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.setPen(QtGui.QPen(QtGui.QColor(10, 90, 20), 1.0))
    painter.setBrush(QtGui.QColor(30, 170, 50))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(6, 15), QtCore.QPointF(12, 5), QtCore.QPointF(18, 15)]))
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 10, 10), 1.0))
    painter.setBrush(QtGui.QColor(215, 30, 30))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(14, 17), QtCore.QPointF(26, 17), QtCore.QPointF(20, 27)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_map_tile(painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
    """A small map in the default palette's colours (dark brown to pale yellow, a bright spot), framed."""
    gradient = QtGui.QRadialGradient(rect.center() + QtCore.QPointF(rect.width() * 0.12, -rect.height() * 0.12),
                                     rect.width() * 0.75)
    gradient.setColorAt(0.0, QtGui.QColor(255, 236, 180))
    gradient.setColorAt(0.45, QtGui.QColor(215, 130, 50))
    gradient.setColorAt(1.0, QtGui.QColor(90, 35, 10))
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 30, 10), 1.0))
    painter.setBrush(QtGui.QBrush(gradient))
    painter.drawRect(rect)


def data_readout_icon() -> QtGui.QIcon:
    """Image ▸ Data readout: a map with a white cross on a data point and the box of its values beside it."""
    pixmap, painter = _canvas()
    _draw_map_tile(painter, QtCore.QRectF(1.5, 5.5, 27, 25))
    for pen in (QtGui.QPen(QtGui.QColor(0, 0, 0, 160), 3.0), QtGui.QPen(QtGui.QColor(255, 255, 255), 1.2)):
        painter.setPen(pen)
        painter.drawLine(QtCore.QPointF(11, 6), QtCore.QPointF(11, 30))
        painter.drawLine(QtCore.QPointF(2, 21), QtCore.QPointF(28, 21))
    painter.setPen(QtGui.QPen(QtGui.QColor(70, 70, 70), 1.0))  # the values
    painter.setBrush(QtGui.QColor(255, 255, 255, 235))
    box = QtCore.QRectF(13.5, 1.5, 17, 16)
    painter.drawRect(box)
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 70, 200), 1.6))
    for k, length in enumerate((11, 8, 12)):
        y = box.top() + 4 + 4 * k
        painter.drawLine(QtCore.QPointF(box.left() + 2.5, y), QtCore.QPointF(box.left() + 2.5 + length, y))
    painter.end()
    return QtGui.QIcon(pixmap)


def measure_data_icon() -> QtGui.QIcon:
    """Image ▸ Measure data: a map with two numbered points joined by a dashed line."""
    pixmap, painter = _canvas()
    _draw_map_tile(painter, QtCore.QRectF(1.5, 1.5, 29, 29))
    points = (QtCore.QPointF(8.5, 23.5), QtCore.QPointF(23.5, 8.5))
    painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255), 1.8, QtCore.Qt.PenStyle.DashLine))
    painter.drawLine(*points)
    font = QtGui.QFont()
    font.setPixelSize(7)
    font.setBold(True)
    painter.setFont(font)
    for number, point in enumerate(points, start=1):
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.4))
        painter.setBrush(QtGui.QColor(255, 255, 255))
        painter.drawEllipse(point, 5.0, 5.0)
        painter.drawText(QtCore.QRectF(point.x() - 5, point.y() - 5, 10, 10), QtCore.Qt.AlignmentFlag.AlignCenter,
                         str(number))
    painter.end()
    return QtGui.QIcon(pixmap)


def lattice_icon() -> QtGui.QIcon:
    """Process ▸ Lattice: a map with a hexagonal lattice over it — touching green circles with a dot on each site, the
    centre site ringed in blue (as WSxM draws its lattices)."""
    pixmap, painter = _canvas()
    _draw_map_tile(painter, QtCore.QRectF(1.5, 1.5, 29, 29))
    spacing, radius = 9.6, 4.8
    sites = [(16.0, 16.0)] + [(16.0 + spacing * math.cos(math.radians(a)), 16.0 + spacing * math.sin(math.radians(a)))
                              for a in range(0, 360, 60)]
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for pen in (QtGui.QPen(QtGui.QColor(0, 60, 0, 170), 2.8), QtGui.QPen(QtGui.QColor(40, 235, 40), 1.4)):
        painter.setPen(pen)
        for x, y in sites:
            painter.drawEllipse(QtCore.QPointF(x, y), radius, radius)
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 140, 255), 2.2))  # the centre
    painter.drawEllipse(QtCore.QPointF(16.0, 16.0), radius, radius)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(255, 255, 255))
    for x, y in sites:
        painter.drawEllipse(QtCore.QPointF(x, y), 1.3, 1.3)
    painter.end()
    return QtGui.QIcon(pixmap)


def duplicate_icon() -> QtGui.QIcon:
    """Duplicate: a blue "=" in a framed white square."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.6))
    painter.setBrush(QtGui.QColor(250, 250, 250))
    painter.drawRect(QtCore.QRectF(3.5, 3.5, 25, 25))
    painter.setPen(QtGui.QPen(QtGui.QColor(15, 15, 60), 1.0))
    painter.setBrush(QtGui.QColor(30, 70, 210))
    for top in (9.5, 17.5):
        painter.drawRect(QtCore.QRectF(8.5, top, 15, 5))
    painter.end()
    return QtGui.QIcon(pixmap)


def palette_settings_icon() -> QtGui.QIcon:
    """Image ▸ Palette setting: a framed square of red, green and blue bands, each from black (bottom) to
    its colour (top) — the three curves of a palette."""
    pixmap, painter = _canvas()
    frame = QtCore.QRectF(3.5, 3.5, ICON_SIZE - 7, ICON_SIZE - 7)
    width = frame.width() / 3
    for k, colour in enumerate((QtGui.QColor(230, 30, 30), QtGui.QColor(30, 190, 50), QtGui.QColor(40, 80, 240))):
        band = QtCore.QRectF(frame.left() + k * width, frame.top(), width, frame.height())
        gradient = QtGui.QLinearGradient(band.bottomLeft(), band.topLeft())
        gradient.setColorAt(0.0, QtGui.QColor(0, 0, 0))
        gradient.setColorAt(1.0, colour)
        painter.fillRect(band, QtGui.QBrush(gradient))
    painter.setPen(QtGui.QPen(QtGui.QColor(200, 200, 200), 2.0))  # a light frame
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(frame)
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1.0))
    painter.drawRect(frame.adjusted(-1.5, -1.5, 1.5, 1.5))
    painter.end()
    return QtGui.QIcon(pixmap)


def colour_bar_icon() -> QtGui.QIcon:
    """Image ▸ Colour Bar: a colour scale bar — a framed vertical band from dark brown (bottom) to white
    (top), in the default palette's colours — with ticks and their numbers (grey dashes) on its right."""
    pixmap, painter = _canvas()
    band = QtCore.QRectF(8.5, 3.5, 9, 25)
    gradient = QtGui.QLinearGradient(band.bottomLeft(), band.topLeft())
    for k in range(5):
        value = k / 4
        gradient.setColorAt(value, QtGui.QColor(int(60 + 195 * value), int(25 + 200 * value ** 1.5),
                                                int(10 + 120 * value ** 3)))
    gradient.setColorAt(1.0, QtGui.QColor(255, 250, 235))
    painter.fillRect(band, QtGui.QBrush(gradient))
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(band)
    for k in range(5):
        y = band.bottom() - band.height() * k / 4
        painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.2))
        painter.drawLine(QtCore.QPointF(band.right(), y), QtCore.QPointF(band.right() + 3, y))
        painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.6))
        painter.drawLine(QtCore.QPointF(band.right() + 5, y), QtCore.QPointF(band.right() + 11, y))
    painter.end()
    return QtGui.QIcon(pixmap)


# --------------------------------------------------------------------- movies
def _draw_frame_tile(painter: QtGui.QPainter, rect: QtCore.QRectF, phase: float = 0.0) -> None:
    """A small STM image in the default palette's colours (a frame of a movie); ``phase`` shifts its pattern."""
    cells = 4
    width, height = rect.width() / cells, rect.height() / cells
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    for r in range(cells):
        for c in range(cells):
            value = 0.5 + 0.5 * math.sin(1.3 * c + 0.9 * r + phase)
            painter.setBrush(QtGui.QColor(int(60 + 195 * value), int(25 + 200 * value ** 1.5),
                                          int(10 + 120 * value ** 3)))
            painter.drawRect(QtCore.QRectF(rect.left() + c * width, rect.top() + r * height, width + 0.3, height + 0.3))
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(rect)


def _draw_film(painter: QtGui.QPainter, rect: QtCore.QRectF) -> list[QtCore.QRectF]:
    """A film strip (dark, with sprocket holes above and below); returns the places of its two frames."""
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(45, 45, 55))
    painter.drawRoundedRect(rect, 2, 2)
    painter.setBrush(QtGui.QColor(235, 235, 235))
    holes = 5
    for k in range(holes):
        x = rect.left() + 2 + k * (rect.width() - 4) / holes
        for y in (rect.top() + 1.2, rect.bottom() - 3.4):
            painter.drawRect(QtCore.QRectF(x, y, 2.8, 2.2))
    inner = rect.adjusted(2, 4.6, -2, -4.6)
    width = (inner.width() - 2) / 2
    return [QtCore.QRectF(inner.left() + k * (width + 2), inner.top(), width, inner.height()) for k in range(2)]


def _draw_f(painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
    """A blue "F" (a frame of a movie) in a white square with a blue frame."""
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 90, 200), 1.2))
    painter.setBrush(QtGui.QColor("white"))
    painter.drawRect(rect)
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize(round(rect.height() * 0.85))
    painter.setFont(font)
    painter.setPen(QtGui.QColor(20, 40, 150))
    painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter, "F")


def movie_icon() -> QtGui.QIcon:
    """Image ▸ Movie: a film strip with two frames (STM images)."""
    pixmap, painter = _canvas()
    for k, frame in enumerate(_draw_film(painter, QtCore.QRectF(1, 6, 30, 20))):
        _draw_frame_tile(painter, frame, phase=1.6 * k)
    painter.end()
    return QtGui.QIcon(pixmap)


def average_frames_icon() -> QtGui.QIcon:
    """Movie ▸ Average frames: the frames of a movie (stacked) give one image."""
    pixmap, painter = _canvas()
    for k in range(3):
        _draw_frame_tile(painter, QtCore.QRectF(1.5 + 3 * k, 1.5 + 3 * k, 12, 12), phase=1.2 * k)
    _draw_arrow(painter, QtCore.QPointF(15, 18), QtCore.QPointF(19.5, 22.5))
    _draw_frame_tile(painter, QtCore.QRectF(18.5, 18.5, 12, 12), phase=0.6)
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.8))  # the mean: a bar over the image
    painter.drawLine(QtCore.QPointF(19, 16), QtCore.QPointF(30, 16))
    painter.end()
    return QtGui.QIcon(pixmap)


def average_images_icon() -> QtGui.QIcon:
    """Image ▸ Average Image: three images side by side (each noisy) give one image, under the bar of the mean."""
    pixmap, painter = _canvas()
    for k in range(3):
        _draw_frame_tile(painter, QtCore.QRectF(1.5 + 10 * k, 1.5, 9, 9), phase=0.4 * k)
    for x in (6, 16, 26):
        _draw_arrow(painter, QtCore.QPointF(x, 12), QtCore.QPointF(16 + 0.45 * (x - 16), 18))
    _draw_frame_tile(painter, QtCore.QRectF(10, 19.5, 12, 11), phase=0.4)
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.6))  # the mean: a bar beside the image
    painter.drawLine(QtCore.QPointF(24, 21), QtCore.QPointF(30, 21))
    painter.end()
    return QtGui.QIcon(pixmap)


def remove_frames_icon() -> QtGui.QIcon:
    """Movie ▸ Remove frames: a film strip, one frame crossed out in red."""
    pixmap, painter = _canvas()
    frames = _draw_film(painter, QtCore.QRectF(1, 6, 30, 20))
    _draw_frame_tile(painter, frames[0])
    _draw_frame_tile(painter, frames[1], phase=1.6)
    painter.setPen(QtGui.QPen(QtGui.QColor(220, 20, 20), 2.6, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    box = frames[1].adjusted(1, 1, -1, -1)
    painter.drawLine(box.topLeft(), box.bottomRight())
    painter.drawLine(box.topRight(), box.bottomLeft())
    painter.end()
    return QtGui.QIcon(pixmap)


def frame_to_image_icon(all_frames: bool = False) -> QtGui.QIcon:
    """Movie ▸ Frame to image: the frame ("F") as an image window; ``all_frames``: every frame, several images."""
    pixmap, painter = _canvas()
    _draw_f(painter, QtCore.QRectF(1.5, 1.5, 14, 14))
    _draw_arrow(painter, QtCore.QPointF(10, 18), QtCore.QPointF(15, 23))
    if all_frames:
        for k in range(3):
            _draw_frame_tile(painter, QtCore.QRectF(14.5 + 3 * k, 13.5 + 3 * k, 11, 11), phase=1.2 * k)
    else:
        _draw_frame_tile(painter, QtCore.QRectF(16.5, 16.5, 14, 14))
    painter.end()
    return QtGui.QIcon(pixmap)


# --------------------------------------------------------- grid spectroscopy
def select_points_icon() -> QtGui.QIcon:
    """Grid ▸ Select points: red crosses on a map in a framed square."""
    pixmap, painter = _canvas()
    _draw_frame_tile(painter, QtCore.QRectF(3.5, 3.5, 25, 25), phase=0.4)
    painter.setPen(QtGui.QPen(QtGui.QColor(230, 20, 20), 2.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    for x, y in ((9, 9), (20, 8), (14, 15), (24, 17), (9, 22), (19, 24)):
        painter.drawLine(QtCore.QPointF(x - 2.5, y - 2.5), QtCore.QPointF(x + 2.5, y + 2.5))
        painter.drawLine(QtCore.QPointF(x - 2.5, y + 2.5), QtCore.QPointF(x + 2.5, y - 2.5))
    painter.end()
    return QtGui.QIcon(pixmap)


def select_areas_icon() -> QtGui.QIcon:
    """Grid ▸ Select areas: blue rectangles on a map."""
    pixmap, painter = _canvas()
    _draw_frame_tile(painter, QtCore.QRectF(3.5, 3.5, 25, 25), phase=0.4)
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 150, 255), 2.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for rect in (QtCore.QRectF(6, 6, 9, 7), QtCore.QRectF(17, 10, 8, 12), QtCore.QRectF(7, 18, 8, 8)):
        painter.drawRect(rect)
    painter.end()
    return QtGui.QIcon(pixmap)


def localize_icon() -> QtGui.QIcon:
    """Localize acquisition: on an image of the sample, where data were measured — a cross (a spectrum), a line
    (a line spectroscopy) and a box (a grid), cyan on black as they are drawn."""
    pixmap, painter = _canvas()
    _draw_frame_tile(painter, QtCore.QRectF(3.5, 3.5, 25, 25), phase=0.7)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for colour, width in ((QtGui.QColor(0, 0, 0), 3.8), (QtGui.QColor(0, 230, 255), 1.8)):
        painter.setPen(QtGui.QPen(colour, width, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
        painter.drawRect(QtCore.QRectF(15.5, 7, 9.5, 9))                         # a grid's box
        painter.drawLine(QtCore.QPointF(7, 24.5), QtCore.QPointF(24, 20))       # a line
        painter.drawLine(QtCore.QPointF(5.5, 11), QtCore.QPointF(13.5, 11))     # a cross
        painter.drawLine(QtCore.QPointF(9.5, 7), QtCore.QPointF(9.5, 15))
    painter.end()
    return QtGui.QIcon(pixmap)


def expanded_mode_icon() -> QtGui.QIcon:
    """Grid ▸ Expanded mode: a window of 2 × 2 maps."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 60, 160), 1.6))
    painter.setBrush(QtGui.QColor(225, 235, 250))
    painter.drawRect(QtCore.QRectF(3.5, 3.5, 25, 25))
    painter.setBrush(QtGui.QColor(40, 110, 220))
    for x in (6.5, 16.5):
        for y in (6.5, 16.5):
            painter.drawRect(QtCore.QRectF(x, y, 9, 9))
    painter.end()
    return QtGui.QIcon(pixmap)


def window_layout_icon(kind: str) -> QtGui.QIcon:
    """Window ▸ Cascade ("cascade"), Tile Horizontally ("horizontal": one above the other) and
    Tile Vertically ("vertical": side by side): small windows with blue title bars."""
    pixmap, painter = _canvas()
    if kind == "cascade":
        rects = [QtCore.QRectF(2 + 6 * k, 2 + 6 * k, 18, 16) for k in range(3)]
    elif kind == "horizontal":
        rects = [QtCore.QRectF(2, 2, 28, 13), QtCore.QRectF(2, 17, 28, 13)]
    else:
        rects = [QtCore.QRectF(2, 2, 13, 28), QtCore.QRectF(17, 2, 13, 28)]
    for rect in rects:
        _draw_small_window(painter, rect)
    painter.end()
    return QtGui.QIcon(pixmap)


def grid_layout_icon(boxes: list[tuple[float, float, float, float]]) -> QtGui.QIcon:
    """View ▸ Grid Workspace ▸ Edit, a ready-made layout: its panels — each box (x, y, width, height) as fractions of
    the workspace — drawn as small windows."""
    pixmap, painter = _canvas()
    for x, y, width, height in boxes:
        _draw_small_window(painter, QtCore.QRectF(2 + 28 * x + 0.75, 2 + 28 * y + 0.75, 28 * width - 1.5,
                                                  28 * height - 1.5))
    painter.end()
    return QtGui.QIcon(pixmap)


# ------------------------------------------------------------- File menu: export, sessions
def _draw_export_badge(painter: QtGui.QPainter, cx: float, cy: float, radius: float) -> None:
    """A round green badge with a white arrow pointing out to the right: export (Batch Export, Export Video)."""
    gradient = QtGui.QLinearGradient(QtCore.QPointF(cx, cy - radius), QtCore.QPointF(cx, cy + radius))
    gradient.setColorAt(0.0, QtGui.QColor(90, 200, 105))
    gradient.setColorAt(1.0, QtGui.QColor(20, 125, 50))
    painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255), 1.2))
    painter.setBrush(gradient)
    painter.drawEllipse(QtCore.QPointF(cx, cy), radius, radius)
    pen = QtGui.QPen(QtGui.QColor(255, 255, 255), 0.26 * radius, QtCore.Qt.PenStyle.SolidLine,
                     QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    tip = cx + 0.52 * radius
    painter.drawLine(QtCore.QPointF(cx - 0.5 * radius, cy), QtCore.QPointF(tip - 0.1 * radius, cy))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(tip, cy), QtCore.QPointF(tip - 0.42 * radius, cy - 0.4 * radius),
                                         QtCore.QPointF(tip - 0.42 * radius, cy + 0.4 * radius)]))


def batch_export_icon() -> QtGui.QIcon:
    """File ▸ Batch Export: a pile of maps (every window of the workspace) and the export badge."""
    pixmap, painter = _canvas()
    for k in range(3):
        _draw_map_tile(painter, QtCore.QRectF(1.5 + 4.5 * k, 1.5 + 4.5 * k, 15, 15))
    _draw_export_badge(painter, 23.5, 23.5, 7.5)
    painter.end()
    return QtGui.QIcon(pixmap)


def export_video_icon() -> QtGui.QIcon:
    """File ▸ Export Video: a film strip of two frames (maps) and the export badge."""
    pixmap, painter = _canvas()
    for k, frame in enumerate(_draw_film(painter, QtCore.QRectF(1, 3, 28, 19))):
        _draw_frame_tile(painter, frame, phase=1.6 * k)
    _draw_export_badge(painter, 23.5, 23.5, 7.5)
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_session_windows(painter: QtGui.QPainter) -> None:
    """Two windows of the workspace, one on the other, the front one showing a map: a session."""
    _draw_small_window(painter, QtCore.QRectF(1.5, 1.5, 18, 14))
    inside = _draw_small_window(painter, QtCore.QRectF(7.5, 7.5, 18, 14))
    _draw_map_tile(painter, inside.adjusted(0.5, 0.5, -0.5, -0.5))


def load_session_icon() -> QtGui.QIcon:
    """File ▸ Session ▸ Load: the windows of a session and an open folder."""
    pixmap, painter = _canvas()
    _draw_session_windows(painter)
    painter.setPen(QtGui.QPen(QtGui.QColor(150, 95, 10), 1.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtGui.QColor(225, 160, 40))  # back of the folder with its tab (as Heuristic Open's)
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in
                                         ((13.5, 17), (19, 17), (20.5, 19), (28.5, 19), (28.5, 30.5), (13.5, 30.5))]))
    painter.setBrush(QtGui.QColor(250, 205, 90))  # open front
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in
                                         ((16.5, 23), (31, 23), (27.5, 30.5), (13.5, 30.5))]))
    painter.end()
    return QtGui.QIcon(pixmap)


def save_session_icon() -> QtGui.QIcon:
    """File ▸ Session ▸ Save: the windows of a session and a floppy disk."""
    pixmap, painter = _canvas()
    _draw_session_windows(painter)
    disk = QtCore.QRectF(16.5, 16.5, 14, 14)
    corner = 3.0
    body = QtGui.QPolygonF([QtCore.QPointF(disk.left(), disk.top()), QtCore.QPointF(disk.right() - corner, disk.top()),
                            QtCore.QPointF(disk.right(), disk.top() + corner), disk.bottomRight(), disk.bottomLeft()])
    gradient = QtGui.QLinearGradient(disk.topLeft(), disk.bottomRight())
    gradient.setColorAt(0.0, QtGui.QColor(70, 130, 230))
    gradient.setColorAt(1.0, QtGui.QColor(25, 70, 170))
    painter.setPen(QtGui.QPen(QtGui.QColor(15, 40, 110), 1.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(gradient)
    painter.drawPolygon(body)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(215, 220, 230))  # the metal shutter, with its slot
    painter.drawRect(QtCore.QRectF(disk.left() + 3, disk.top() + 0.5, 7, 4.5))
    painter.setBrush(QtGui.QColor(25, 70, 170))
    painter.drawRect(QtCore.QRectF(disk.left() + 7, disk.top() + 1.3, 1.8, 3))
    painter.setBrush(QtGui.QColor(255, 255, 255))  # the label
    painter.drawRect(QtCore.QRectF(disk.left() + 2.2, disk.top() + 7.2, disk.width() - 4.4, disk.height() - 8.4))
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 150, 210), 0.8))
    for y in (disk.top() + 9.5, disk.top() + 11.5):
        painter.drawLine(QtCore.QPointF(disk.left() + 3.6, y), QtCore.QPointF(disk.right() - 3.6, y))
    painter.end()
    return QtGui.QIcon(pixmap)


def curve_drawing_icon() -> QtGui.QIcon:
    """Curves ▸ Curve drawn settings: a yellow pencil drawing a curve."""
    pixmap, painter = _canvas()
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 2.0))
    painter.drawPath(_peak_path([(2, 29), (6, 25), (9, 27), (13, 22)]))  # the line it has drawn
    painter.translate(15, 18)
    painter.rotate(-45)
    outline = QtGui.QPen(QtGui.QColor(90, 70, 0), 1.0)
    painter.setPen(outline)
    painter.setBrush(QtGui.QColor(250, 200, 30))       # body
    painter.drawRect(QtCore.QRectF(4, -3.5, 16, 7))
    painter.setBrush(QtGui.QColor(230, 120, 140))      # eraser
    painter.drawRect(QtCore.QRectF(20, -3.5, 4, 7))
    painter.setBrush(QtGui.QColor(245, 220, 175))      # sharpened wood
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(4, -3.5), QtCore.QPointF(4, 3.5), QtCore.QPointF(-3, 0)]))
    painter.setBrush(QtGui.QColor(40, 40, 40))          # lead
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(-0.6, -1.2), QtCore.QPointF(-0.6, 1.2),
                                         QtCore.QPointF(-3, 0)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def image_drawing_icon() -> QtGui.QIcon:
    """Image drawn settings: the yellow pencil of the Curve drawn settings over a small image with its axes."""
    pixmap, painter = _canvas()
    _draw_frame_tile(painter, QtCore.QRectF(7.5, 2.5, 22, 20), phase=0.3)
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1.6))
    painter.drawLine(QtCore.QPointF(6, 2.5), QtCore.QPointF(6, 24))       # the left axis
    painter.drawLine(QtCore.QPointF(6, 24), QtCore.QPointF(29.5, 24))     # the bottom axis
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30), 1.0))
    for k in range(4):                                                   # ticks
        painter.drawLine(QtCore.QPointF(10 + 6.5 * k, 24), QtCore.QPointF(10 + 6.5 * k, 26.5))
        painter.drawLine(QtCore.QPointF(6, 6 + 5.5 * k), QtCore.QPointF(3.5, 6 + 5.5 * k))
    painter.translate(17, 22)
    painter.rotate(-45)
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 70, 0), 1.0))
    painter.setBrush(QtGui.QColor(250, 200, 30))       # body
    painter.drawRect(QtCore.QRectF(4, -3, 13, 6))
    painter.setBrush(QtGui.QColor(230, 120, 140))      # eraser
    painter.drawRect(QtCore.QRectF(17, -3, 3.5, 6))
    painter.setBrush(QtGui.QColor(245, 220, 175))      # sharpened wood
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(4, -3), QtCore.QPointF(4, 3), QtCore.QPointF(-2.5, 0)]))
    painter.setBrush(QtGui.QColor(40, 40, 40))          # lead
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(-0.5, -1), QtCore.QPointF(-0.5, 1),
                                         QtCore.QPointF(-2.5, 0)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def insert_texts_icon() -> QtGui.QIcon:
    """Insert texts: a white "T" (outlined in black) written on a small image, with a blue text cursor beside it."""
    pixmap, painter = _canvas()
    _draw_frame_tile(painter, QtCore.QRectF(2.5, 4.5, 27, 23), phase=1.1)
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize(22)
    letter = QtGui.QPainterPath()
    letter.addText(QtCore.QPointF(5, 24), font, "T")
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 1.6))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawPath(letter)
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 90, 220), 2.0))                # the text cursor
    painter.drawLine(QtCore.QPointF(23.5, 8), QtCore.QPointF(23.5, 25))
    painter.drawLine(QtCore.QPointF(21, 8), QtCore.QPointF(26, 8))
    painter.drawLine(QtCore.QPointF(21, 25), QtCore.QPointF(26, 25))
    painter.end()
    return QtGui.QIcon(pixmap)


def text_generator_icon() -> QtGui.QIcon:
    """Text generator: a card of metadata fields (a coloured mark and a grey line each), an arrow, and the line of text
    made of them ("V=…" as a blue "T" with lines), with a spark: the text made by itself."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0))
    painter.setBrush(QtGui.QColor(250, 250, 250))
    painter.drawRoundedRect(QtCore.QRectF(1.5, 2.5, 15, 21), 2.0, 2.0)  # the card of fields
    for k, colour in enumerate((QtGui.QColor(30, 110, 220), QtGui.QColor(240, 140, 20), QtGui.QColor(30, 160, 70),
                                QtGui.QColor(200, 40, 40))):
        y = 6.5 + 4.6 * k
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawRect(QtCore.QRectF(4, y - 1.4, 2.8, 2.8))
        painter.setPen(QtGui.QPen(QtGui.QColor(140, 140, 140), 1.4, QtCore.Qt.PenStyle.SolidLine,
                                  QtCore.Qt.PenCapStyle.RoundCap))
        painter.drawLine(QtCore.QPointF(8.5, y), QtCore.QPointF(14, y))
    arrow = QtGui.QPen(QtGui.QColor(240, 140, 20), 2.0, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                       QtCore.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(arrow)  # into the text
    painter.drawLine(QtCore.QPointF(13, 26.5), QtCore.QPointF(19, 26.5))
    painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(16.5, 24), QtCore.QPointF(19.3, 26.5),
                                          QtCore.QPointF(16.5, 29)]))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)  # the text: a "T" and its line
    painter.setBrush(QtGui.QColor(25, 70, 180))
    painter.drawRect(QtCore.QRectF(19, 9, 12, 3.4))
    painter.drawRect(QtCore.QRectF(23.3, 9, 3.4, 13.5))
    painter.setPen(QtGui.QPen(QtGui.QColor(25, 70, 180), 2.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    painter.drawLine(QtCore.QPointF(22, 26.5), QtCore.QPointF(30.5, 26.5))
    spark = QtGui.QPainterPath()  # a four-pointed star
    centre, long, short = QtCore.QPointF(20.5, 4.0), 3.6, 1.0
    for k in range(8):
        angle = math.pi / 4 * k - math.pi / 2
        radius = long if k % 2 == 0 else short
        point = QtCore.QPointF(centre.x() + radius * math.cos(angle), centre.y() + radius * math.sin(angle))
        spark.moveTo(point) if k == 0 else spark.lineTo(point)
    spark.closeSubpath()
    painter.setPen(QtGui.QPen(QtGui.QColor(190, 130, 0), 0.6))
    painter.setBrush(QtGui.QColor(255, 210, 40))
    painter.drawPath(spark)
    painter.end()
    return QtGui.QIcon(pixmap)


def contour_lines_icon() -> QtGui.QIcon:
    """Contour lines: nested closed lines (white, the inner one yellow) over a small image in the default palette."""
    pixmap, painter = _canvas()
    _draw_frame_tile(painter, QtCore.QRectF(2.5, 2.5, 27, 27), phase=0.4)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    centre = QtCore.QPointF(15.5, 16.5)
    for k, (radius, colour) in enumerate(((11.0, QtGui.QColor(255, 255, 255)), (7.2, QtGui.QColor(255, 255, 255)),
                                          (3.6, QtGui.QColor(255, 225, 60)))):
        path = QtGui.QPainterPath()
        for j in range(49):  # (a wavy ring: contour lines are not circles)
            angle = 2 * math.pi * j / 48
            r = radius * (1.0 + 0.12 * math.sin(3 * angle + k) + 0.06 * math.cos(5 * angle))
            point = QtCore.QPointF(centre.x() + r * math.cos(angle), centre.y() + 0.85 * r * math.sin(angle))
            path.moveTo(point) if j == 0 else path.lineTo(point)
        painter.setPen(QtGui.QPen(QtGui.QColor(30, 30, 30, 160), 3.0))  # (a dark edge: seen on light colours)
        painter.drawPath(path)
        painter.setPen(QtGui.QPen(colour, 1.6))
        painter.drawPath(path)
    painter.end()
    return QtGui.QIcon(pixmap)


def axis_side_icon(side: str) -> QtGui.QIcon:
    """A small graph with its ``side`` axis in red (axis list of the curve drawn settings)."""
    width, height = 40, 28
    pixmap = QtGui.QPixmap(width, height)
    pixmap.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    frame = QtCore.QRectF(3, 3, width - 6, height - 6)
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1))
    painter.drawRect(frame)
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 170, 40), 1.6))
    painter.drawPath(_peak_path([(5, 21), (10, 17), (14, 8), (18, 19), (24, 16), (29, 9), (35, 15)]))
    painter.setPen(QtGui.QPen(QtGui.QColor(220, 20, 20), 3))
    ends = {"bottom": (frame.bottomLeft(), frame.bottomRight()), "top": (frame.topLeft(), frame.topRight()),
            "left": (frame.topLeft(), frame.bottomLeft()), "right": (frame.topRight(), frame.bottomRight())}
    painter.drawLine(*ends[side])
    painter.end()
    return QtGui.QIcon(pixmap)


def grid_pixmap(size: int = 14) -> QtGui.QPixmap:
    """Small grid symbol for the "grid lines" button inside curve graphs (next to pyqtgraph's "A")."""
    pixmap, painter = _canvas(size)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1))
    painter.drawRect(0, 0, size - 1, size - 1)
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1, QtCore.Qt.PenStyle.DotLine))
    for k in (1, 2):
        position = round(k * (size - 1) / 3)
        painter.drawLine(position, 1, position, size - 2)
        painter.drawLine(1, position, size - 2, position)
    painter.end()
    return pixmap


def remove_scars_icon() -> QtGui.QIcon:
    """Image ▸ Remove Scars: grey scan lines, a short bright streak along one of them (yellow) and a red arrow
    pressing it down into place."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.2))
    for y in (6, 11, 16, 21, 26):
        painter.drawLine(QtCore.QPointF(4, y), QtCore.QPointF(28, y))
    painter.setPen(QtGui.QPen(QtGui.QColor(235, 170, 0), 3.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap))
    painter.drawLine(QtCore.QPointF(9, 13.5), QtCore.QPointF(23, 13.5))
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 1.8))
    painter.drawLine(QtCore.QPointF(16, 2), QtCore.QPointF(16, 10))
    painter.setBrush(QtGui.QColor(215, 30, 30))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(13, 8), QtCore.QPointF(19, 8), QtCore.QPointF(16, 12)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def remove_spots_icon() -> QtGui.QIcon:
    """Image ▸ Remove Spots: a small image with a dark spot inside a dashed green ellipse."""
    pixmap, painter = _canvas()
    _draw_image_tile(painter, QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(40, 20, 10))
    painter.drawEllipse(QtCore.QPointF(15, 17), 3.4, 3.0)
    painter.setPen(QtGui.QPen(QtGui.QColor(0, 160, 0), 1.6, QtCore.Qt.PenStyle.DashLine))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QtCore.QPointF(15, 17), 8.5, 7.5)
    painter.end()
    return QtGui.QIcon(pixmap)


def rank_filter_icon() -> QtGui.QIcon:
    """Image ▸ Nonlinear Filters: a 3 × 3 window of pixels, its odd bright one (the spike) crossed, an "M" (median)
    in the middle."""
    pixmap, painter = _canvas()
    cell, x0, y0 = 9.0, 2.5, 2.5
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1.0))
    for r in range(3):
        for c in range(3):
            shade = 200 + 12 * ((r + 2 * c) % 3)
            painter.setBrush(QtGui.QColor(shade, shade - 30, shade - 70))
            painter.drawRect(QtCore.QRectF(x0 + c * cell, y0 + r * cell, cell, cell))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(x0 + 2 * cell, y0, cell, cell))  # the spike
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 1.4))
    painter.drawLine(QtCore.QPointF(x0 + 2 * cell + 1.5, y0 + 1.5), QtCore.QPointF(x0 + 3 * cell - 1.5, y0 + cell - 1.5))
    painter.drawLine(QtCore.QPointF(x0 + 3 * cell - 1.5, y0 + 1.5), QtCore.QPointF(x0 + 2 * cell + 1.5, y0 + cell - 1.5))
    painter.setBrush(QtGui.QColor(20, 120, 40))
    painter.setPen(QtGui.QPen(QtGui.QColor(10, 70, 20), 1.0))
    painter.drawRect(QtCore.QRectF(x0 + cell, y0 + cell, cell, cell))
    font = named_font("Arial")
    font.setBold(True)
    font.setPixelSize(8)
    painter.setFont(font)
    painter.setPen(QtGui.QColor(255, 255, 255))
    painter.drawText(QtCore.QRectF(x0 + cell, y0 + cell, cell, cell), QtCore.Qt.AlignmentFlag.AlignCenter, "M")
    painter.end()
    return QtGui.QIcon(pixmap)


def mask_icon(kind: str = "editor") -> QtGui.QIcon:
    """Image ▸ Mask: a small image with a red blob (the mask); "fill": the blob filled in (a green arrow),
    "plane" / "fit2": a tilted plane or a bow under it, "remove": crossed out."""
    pixmap, painter = _canvas()
    _draw_image_tile(painter, QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.setPen(QtGui.QPen(QtGui.QColor(160, 10, 10), 1.0))
    painter.setBrush(QtGui.QColor(230, 30, 30, 170))
    blob = QtGui.QPainterPath(QtCore.QPointF(8, 14))
    blob.cubicTo(QtCore.QPointF(8, 6), QtCore.QPointF(19, 5), QtCore.QPointF(21, 11))
    blob.cubicTo(QtCore.QPointF(24, 17), QtCore.QPointF(17, 22), QtCore.QPointF(12, 20))
    blob.cubicTo(QtCore.QPointF(9, 19), QtCore.QPointF(8, 17), QtCore.QPointF(8, 14))
    painter.drawPath(blob)
    if kind == "fill":
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 150, 40), 2.0))
        painter.drawLine(QtCore.QPointF(22, 27), QtCore.QPointF(15, 16))
        painter.setBrush(QtGui.QColor(0, 150, 40))
        painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(13, 13), QtCore.QPointF(19, 17),
                                             QtCore.QPointF(14, 19)]))
    elif kind in ("plane", "fit2"):
        painter.setPen(QtGui.QPen(QtGui.QColor(20, 60, 200), 2.0))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        if kind == "plane":
            painter.drawLine(QtCore.QPointF(4, 28), QtCore.QPointF(28, 22))
        else:
            arc = QtGui.QPainterPath(QtCore.QPointF(4, 22))
            arc.quadTo(QtCore.QPointF(16, 32), QtCore.QPointF(28, 22))
            painter.drawPath(arc)
    elif kind == "remove":
        painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 2.4, QtCore.Qt.PenStyle.SolidLine,
                                  QtCore.Qt.PenCapStyle.RoundCap))
        painter.drawLine(QtCore.QPointF(6, 6), QtCore.QPointF(26, 26))
        painter.drawLine(QtCore.QPointF(26, 6), QtCore.QPointF(6, 26))
    painter.end()
    return QtGui.QIcon(pixmap)


def terraces_icon() -> QtGui.QIcon:
    """Image ▸ Terraces & Step Height: a staircase profile (brown) with a red double arrow measuring one step."""
    pixmap, painter = _canvas()
    stairs = QtGui.QPolygonF([QtCore.QPointF(*p) for p in ((2, 29), (2, 23), (10, 23), (10, 16), (18, 16), (18, 9),
                                                           (30, 9), (30, 29))])
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 70, 30), 1.2))
    painter.setBrush(QtGui.QColor(225, 180, 120))
    painter.drawPolygon(stairs)
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 1.4))
    painter.drawLine(QtCore.QPointF(14, 9.5), QtCore.QPointF(14, 15.5))
    painter.setBrush(QtGui.QColor(215, 30, 30))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(12, 11), QtCore.QPointF(16, 11), QtCore.QPointF(14, 8)]))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(12, 14), QtCore.QPointF(16, 14), QtCore.QPointF(14, 17)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def curvature_icon() -> QtGui.QIcon:
    """Image ▸ Curvature: the contour lines of a dome (seen from above, tilted ellipses) crossed by its two principal
    directions, red and blue, through its centre."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.save()
    painter.translate(16, 16)
    painter.rotate(-30)
    for (rx, ry), shade in (((12.5, 7.5), 205), ((8.5, 5.0), 165), ((4.5, 2.6), 120)):
        painter.setPen(QtGui.QPen(QtGui.QColor(150, 95, 40), 1.0))
        painter.setBrush(QtGui.QColor(240, shade, 110))
        painter.drawEllipse(QtCore.QPointF(0, 0), rx, ry)
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 1.8))
    painter.drawLine(QtCore.QPointF(-13, 0), QtCore.QPointF(13, 0))
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 220), 1.8))
    painter.drawLine(QtCore.QPointF(0, -9), QtCore.QPointF(0, 9))
    painter.restore()
    painter.end()
    return QtGui.QIcon(pixmap)


def distortion_icon(kind: str) -> QtGui.QIcon:
    """Image ▸ Distortion: a grid (grey-blue) as the correction sees it — "drift": lines bending as the scan goes on;
    "affine": a sheared grid; "perspective": a trapezoid; "polynomial": a bowed grid; "straighten": a curved band and a
    straight one; "unrotate": a turned square and the arrow turning it back; "displacement": arrows of a field."""
    pixmap, painter = _canvas()
    grid_pen = QtGui.QPen(QtGui.QColor(40, 90, 170), 1.3)
    red = QtGui.QPen(QtGui.QColor(215, 30, 30), 1.8)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    point = QtCore.QPointF
    if kind == "drift":
        painter.setPen(grid_pen)
        for x0 in (7, 14, 21):
            painter.drawPath(_peak_path([(x0 + 0.012 * (y - 3) ** 2, y) for y in range(3, 30, 3)]))
        painter.setPen(red)
        _draw_arrow(painter, point(26, 24), point(26, 8))
    elif kind in ("affine", "perspective"):
        if kind == "affine":
            corners = [point(9, 4), point(29, 4), point(23, 28), point(3, 28)]
        else:
            corners = [point(11, 5), point(21, 5), point(30, 28), point(2, 28)]
        painter.setPen(grid_pen)
        painter.drawPolygon(QtGui.QPolygonF(corners))
        for t in (1 / 3, 2 / 3):
            top = corners[0] + (corners[1] - corners[0]) * t
            bottom = corners[3] + (corners[2] - corners[3]) * t
            left = corners[0] + (corners[3] - corners[0]) * t
            right = corners[1] + (corners[2] - corners[1]) * t
            painter.drawLine(top, bottom)
            painter.drawLine(left, right)
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.0))
        painter.setBrush(QtGui.QColor(255, 200, 0))
        for corner in corners:
            painter.drawEllipse(corner, 2.2, 2.2)
    elif kind == "polynomial":
        painter.setPen(grid_pen)
        for k in range(4):
            y0 = 5 + 7.3 * k
            painter.drawPath(_peak_path([(x, y0 + 0.018 * (x - 16) ** 2 - 2.3) for x in range(3, 31, 2)]))
            x0 = 5 + 7.3 * k
            painter.drawPath(_peak_path([(x0 + 0.012 * (x0 - 16) * abs(y - 16) / 4, y) for y in range(3, 31, 2)]))
    elif kind == "straighten":
        painter.setPen(QtGui.QPen(QtGui.QColor(40, 90, 170), 4.0))
        path = QtGui.QPainterPath(point(3, 22))
        path.cubicTo(point(10, 4), point(18, 4), point(29, 16))
        painter.drawPath(path)
        painter.setPen(QtGui.QPen(QtGui.QColor(40, 150, 60), 4.0))
        painter.drawLine(point(4, 28), point(28, 28))
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 200, 0), 1.2))
        painter.drawPath(path)
    elif kind == "unrotate":
        painter.save()
        painter.translate(16, 16)
        painter.rotate(-20)
        painter.setPen(grid_pen)
        painter.drawRect(QtCore.QRectF(-9, -9, 18, 18))
        painter.drawLine(point(-9, 0), point(9, 0))
        painter.drawLine(point(0, -9), point(0, 9))
        painter.restore()
        painter.setPen(red)
        arc = QtGui.QPainterPath()
        arc.arcMoveTo(QtCore.QRectF(2, 2, 28, 28), 70)
        arc.arcTo(QtCore.QRectF(2, 2, 28, 28), 70, 40)
        painter.drawPath(arc)
        end = arc.currentPosition()
        painter.setBrush(QtGui.QColor(215, 30, 30))
        painter.drawPolygon(QtGui.QPolygonF([end + point(-1, -4), end + point(4, 1), end + point(-3, 3)]))
    elif kind == "displacement":
        painter.setPen(QtGui.QPen(QtGui.QColor(160, 160, 160), 1.0))
        painter.drawRect(QtCore.QRectF(2.5, 2.5, 27, 27))
        for (x, y), (dx, dy) in (((8, 8), (5, 2)), ((20, 8), (3, -2)), ((8, 20), (4, 3)), ((20, 20), (6, 1)),
                                 ((14, 14), (-3, 4))):
            painter.setPen(grid_pen)
            _draw_arrow(painter, point(x, y), point(x + dx, y + dy))
    painter.end()
    return QtGui.QIcon(pixmap)


def graph_level_icon() -> QtGui.QIcon:
    """Curves ▸ Graph level: a tilted curve (grey, dashed) with its straight line, and the curve levelled (blue)."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.2))
    painter.drawLine(3, 29, 30, 29)  # x axis
    painter.drawLine(3, 29, 3, 3)    # y axis
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    tilted = [(4, 25), (8, 21), (11, 23), (15, 15), (19, 15), (22, 10), (26, 11), (30, 5)]
    painter.setPen(QtGui.QPen(QtGui.QColor(140, 140, 140), 1.4, QtCore.Qt.PenStyle.DashLine))
    painter.drawPath(_peak_path(tilted))
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 1.4))
    painter.drawLine(QtCore.QPointF(4, 25), QtCore.QPointF(30, 6))
    level = [(4, 22), (8, 20.5), (11, 24), (15, 18.5), (19, 21), (22, 18.5), (26, 22), (30, 19.5)]
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200), 2.2))
    painter.drawPath(_peak_path(level))
    painter.end()
    return QtGui.QIcon(pixmap)


def graph_align_icon() -> QtGui.QIcon:
    """Curves ▸ Graph align: two curves of one shape shifted along X (blue, red) and an arrow laying one onto the
    other."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.2))
    painter.drawLine(3, 29, 30, 29)  # x axis
    painter.drawLine(3, 29, 3, 3)    # y axis
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    shape = [(0, 26), (4, 24), (7, 14), (10, 24), (13, 20), (16, 25)]
    for dx, colour in ((4, QtGui.QColor(30, 90, 200)), (13, QtGui.QColor(215, 30, 30))):
        painter.setPen(QtGui.QPen(colour, 2.0))
        painter.drawPath(_peak_path([(x + dx, y) for x, y in shape]))
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.6))
    _draw_arrow(painter, QtCore.QPointF(22, 7), QtCore.QPointF(10, 7))
    painter.end()
    return QtGui.QIcon(pixmap)


def statistics_icon() -> QtGui.QIcon:
    """Curves ▸ Statistics: the bars of a height distribution (blue) under a bell curve (red)."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.2))
    painter.drawLine(3, 29, 30, 29)  # x axis
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 70, 160), 1.0))
    painter.setBrush(QtGui.QColor(70, 130, 220))
    for k, height in enumerate((3, 8, 15, 20, 15, 8, 3)):
        painter.drawRect(QtCore.QRectF(4.5 + 3.4 * k, 28.5 - height, 3.0, height))
    painter.setPen(QtGui.QPen(QtGui.QColor(215, 30, 30), 1.8))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    bell = [(3 + 0.5 * k, 28.5 - 23 * math.exp(-((0.5 * k - 13.5) / 5.0) ** 2)) for k in range(55)]
    painter.drawPath(_peak_path(bell))
    painter.end()
    return QtGui.QIcon(pixmap)


def find_peaks_icon() -> QtGui.QIcon:
    """Curves ▸ Find peaks: a curve with two peaks, each marked by a red triangle and numbered."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1.2))
    painter.drawLine(3, 29, 30, 29)  # x axis
    painter.drawLine(3, 29, 3, 3)    # y axis
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 2.0))
    painter.drawPath(_peak_path([(4, 27), (8, 25), (11, 12), (14, 25), (18, 26), (22, 17), (25, 25), (30, 27)]))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(215, 30, 30))
    for x, y in ((11, 9), (22, 14)):
        painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x - 3, y - 5), QtCore.QPointF(x + 3, y - 5),
                                             QtCore.QPointF(x, y)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def grains_icon() -> QtGui.QIcon:
    """Image ▸ Grain Analysis: grains of several sizes in different colours, outlined in yellow."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(2.5, 2.5, 27, 27))
    painter.setPen(QtGui.QPen(QtGui.QColor(230, 190, 0), 1.2))
    for (x, y, r), colour in zip(((10, 10, 5.0), (22, 9, 3.2), (20, 21, 6.0), (8, 23, 3.0)),
                                 ((40, 110, 255), (255, 140, 0), (30, 170, 60), (200, 40, 200))):
        painter.setBrush(QtGui.QColor(*colour))
        painter.drawEllipse(QtCore.QPointF(x, y), r, r * 0.85)
    painter.end()
    return QtGui.QIcon(pixmap)


# ------------------------------------------------------------------ help
def _paint_user_manual(painter: QtGui.QPainter, lines: int = 3) -> None:
    """A white open book on a rounded tile (indigo to blue), in a 32 × 32 frame that the painter scales: two pages
    with ``lines`` lines of text each, the book's cover showing beside and under them, an orange bookmark."""
    point = QtCore.QPointF

    def round_pen(brush, width: float) -> QtGui.QPen:
        return QtGui.QPen(QtGui.QBrush(brush), width, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                          QtCore.Qt.PenJoinStyle.RoundJoin)

    # the tile, with a faint light at the top
    tile = QtCore.QRectF(1, 1, 30, 30)
    blue = QtGui.QLinearGradient(tile.topLeft(), tile.bottomRight())
    blue.setColorAt(0.0, QtGui.QColor(110, 99, 246))
    blue.setColorAt(1.0, QtGui.QColor(29, 99, 232))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(blue)
    painter.drawRoundedRect(tile, 7.5, 7.5)
    light = QtGui.QLinearGradient(tile.topLeft(), point(1, 17))
    light.setColorAt(0.0, QtGui.QColor(255, 255, 255, 60))
    light.setColorAt(1.0, QtGui.QColor(255, 255, 255, 0))
    painter.setBrush(light)
    painter.drawRoundedRect(tile, 7.5, 7.5)

    # the cover, seen beside and under the pages (translucent white)
    cover = QtGui.QPainterPath(point(4.5, 11.0))
    cover.lineTo(4.5, 23.2)
    cover.quadTo(point(10.6, 22.6), point(16, 25.6))
    cover.quadTo(point(21.4, 22.6), point(27.5, 23.2))
    cover.lineTo(27.5, 11.0)
    cover.closeSubpath()
    painter.setPen(round_pen(QtGui.QColor(255, 255, 255, 105), 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255, 105))
    painter.drawPath(cover)

    # the two pages, a little apart at the spine
    for side in (-1, 1):
        def x(u: float) -> float:
            return 16 + side * u

        page = QtGui.QPainterPath(point(x(0.75), 11.0))
        page.quadTo(point(x(5.5), 8.3), point(x(10.3), 8.9))
        page.lineTo(x(10.3), 21.6)
        page.quadTo(point(x(5.5), 21.0), point(x(0.75), 23.6))
        page.closeSubpath()
        painter.setPen(round_pen(QtGui.QColor(255, 255, 255), 0.8))
        painter.setBrush(QtGui.QColor(255, 255, 255))
        painter.drawPath(page)
        # lines of text, following the page's curve (lower towards the spine)
        painter.setPen(round_pen(QtGui.QColor(129, 140, 248), 1.15))
        for y in ((13.2, 16.0, 18.8) if lines >= 3 else (13.9, 17.7)):
            painter.drawLine(point(x(2.8), y + 0.45), point(x(8.2), y - 0.2))

    # the bookmark, hanging from the top of the right page
    ribbon = QtGui.QPolygonF([point(21.2, 7.4), point(23.8, 7.7), point(23.8, 15.6), point(22.5, 14.3),
                              point(21.2, 15.6)])
    orange = QtGui.QLinearGradient(point(21.2, 7.4), point(23.8, 15.6))
    orange.setColorAt(0.0, QtGui.QColor(253, 186, 116))
    orange.setColorAt(1.0, QtGui.QColor(249, 115, 22))
    painter.setPen(round_pen(orange, 0.5))
    painter.setBrush(orange)
    painter.drawPolygon(ribbon)


def user_manual_icon() -> QtGui.QIcon:
    """Help ▸ User manual (and the manual's window): an open book on a rounded tile, in a flat, modern style —
    painted at each size, not scaled from one picture, so that it stays sharp in menus (16 px) and on
    high-resolution screens (fewer lines of text at the smallest sizes)."""
    icon = QtGui.QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        pixmap, painter = _canvas(size)
        painter.scale(size / ICON_SIZE, size / ICON_SIZE)
        _paint_user_manual(painter, lines=3 if size >= 24 else 2)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def theme_icon(name: str) -> QtGui.QIcon:
    """A standard icon of the desktop theme (e.g. ``"EditCopy"``), or an empty icon."""
    theme = getattr(QtGui.QIcon.ThemeIcon, name, None)
    return QtGui.QIcon.fromTheme(theme) if theme is not None else QtGui.QIcon()


# ------------------------------------------------------------------ data books
def _draw_sheet(painter: QtGui.QPainter, rect: QtCore.QRectF, columns: int = 3, rows: int = 5) -> None:
    """A small sheet of a data book in ``rect``: a tinted row of names on top, then rows of cells, grid lines."""
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(rect)
    height = rect.height() / (rows + 1)
    painter.setBrush(QtGui.QColor(255, 222, 120))  # (the rows of names, units… on top)
    painter.drawRect(QtCore.QRectF(rect.left(), rect.top(), rect.width(), height))
    painter.setPen(QtGui.QPen(QtGui.QColor(150, 150, 150), 0.8))
    for k in range(1, rows + 1):
        y = rect.top() + k * height
        painter.drawLine(QtCore.QPointF(rect.left(), y), QtCore.QPointF(rect.right(), y))
    for k in range(1, columns):
        x = rect.left() + k * rect.width() / columns
        painter.drawLine(QtCore.QPointF(x, rect.top()), QtCore.QPointF(x, rect.bottom()))
    painter.setPen(QtGui.QPen(QtGui.QColor(70, 90, 120), 1.2))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(rect)


def data_book_icon() -> QtGui.QIcon:
    """Window ▸ Open Data Book (and a book's window): a sheet of columns, a second sheet behind it."""
    pixmap, painter = _canvas()
    _draw_sheet(painter, QtCore.QRectF(8, 3, 21, 22), columns=3, rows=4)
    _draw_sheet(painter, QtCore.QRectF(3, 7, 22, 22), columns=3, rows=5)
    painter.end()
    return QtGui.QIcon(pixmap)


def xy_plot_icon(kind: str = "lines") -> QtGui.QIcon:
    """Data book tool bar ▸ XY plot and the other kinds of plot (``kind``, the modes of the Curve drawn settings):
    between two axes, "lines" a line, "circles" points (scatter), "lines_circles" a line through points, "bars" columns —
    a small sheet in the corner."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.4))
    painter.drawLine(4, 29, 30, 29)  # x axis
    painter.drawLine(4, 29, 4, 5)    # y axis
    points = [(8, 24), (12.5, 19), (17, 21), (21.5, 13), (26, 9)]
    if kind == "bars":
        painter.setPen(QtGui.QPen(QtGui.QColor(20, 50, 130), 0.8))
        painter.setBrush(QtGui.QColor(60, 120, 215))
        for x, y in points:
            painter.drawRect(QtCore.QRectF(x - 1.8, y, 3.6, 29 - y))
    if kind in ("lines", "lines_circles"):
        painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200), 2.2 if kind == "lines" else 2.0,
                                  QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                                  QtCore.Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawPath(_peak_path(points))
    if kind in ("circles", "lines_circles"):
        painter.setPen(QtGui.QPen(QtGui.QColor(20, 50, 130), 1.0))
        painter.setBrush(QtGui.QColor(215, 40, 40))
        for x, y in points:
            painter.drawEllipse(QtCore.QPointF(x, y), 2.4 if kind == "circles" else 2.3, 2.4 if kind == "circles"
                                else 2.3)
    _draw_sheet(painter, QtCore.QRectF(19, 2, 11, 8), columns=2, rows=2)
    painter.end()
    return QtGui.QIcon(pixmap)


_BLUE, _RED, _AXIS = QtGui.QColor(30, 90, 200), QtGui.QColor(215, 40, 40), QtGui.QColor(110, 110, 110)
_PALETTE = (QtGui.QColor(40, 60, 190), QtGui.QColor(20, 160, 170), QtGui.QColor(120, 190, 40),
            QtGui.QColor(240, 170, 20), QtGui.QColor(215, 40, 40))  # (a palette's colours, low to high)


def _axes(painter: QtGui.QPainter, rect: QtCore.QRectF, right: bool = False) -> None:
    """The X and Y axes along the bottom and left edges of ``rect`` (``right``: a second Y axis on its right)."""
    painter.setPen(QtGui.QPen(_AXIS, 1.3))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawLine(QtCore.QPointF(rect.left(), rect.bottom()), QtCore.QPointF(rect.right(), rect.bottom()))
    painter.drawLine(QtCore.QPointF(rect.left(), rect.bottom()), QtCore.QPointF(rect.left(), rect.top()))
    if right:
        painter.drawLine(QtCore.QPointF(rect.right(), rect.bottom()), QtCore.QPointF(rect.right(), rect.top()))


def _curve(painter: QtGui.QPainter, points, colour, width: float = 2.0, dx: float = 0.0, dy: float = 0.0) -> None:
    pen = QtGui.QPen(colour, width, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                     QtCore.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawPath(_peak_path([(x + dx, y + dy) for x, y in points]))


def _bars(painter: QtGui.QPainter, left: float, bottom: float, width: float, heights, colour,
          base: list[float] | None = None) -> None:
    """Touching bars from ``bottom`` (or from ``base`` above it) up, ``width`` wide, from ``left``."""
    painter.setPen(QtGui.QPen(QtGui.QColor(colour).darker(170), 0.7))
    painter.setBrush(colour)
    for k, height in enumerate(heights):
        under = base[k] if base else 0.0
        painter.drawRect(QtCore.QRectF(left + k * width, bottom - under - height, width, height))


def _bell(left: float, right: float, bottom: float, height: float, centre: float, spread: float):
    """The points of a bell curve."""
    import math

    steps = 24
    return [(left + (right - left) * k / steps,
             bottom - height * math.exp(-0.5 * ((left + (right - left) * k / steps - centre) / spread) ** 2))
            for k in range(steps + 1)]


def _rug(painter: QtGui.QPainter, xs, bottom: float, colour) -> None:
    painter.setPen(QtGui.QPen(colour, 1.0))
    for x in xs:
        painter.drawLine(QtCore.QPointF(x, bottom), QtCore.QPointF(x, bottom - 3.2))


def _frame(painter: QtGui.QPainter, rect: QtCore.QRectF, curve: bool = True, bars: bool = False) -> None:
    """A small panel: its frame and a curve (or bars) in it."""
    painter.setPen(QtGui.QPen(_AXIS, 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255, 170))
    painter.drawRect(rect)
    inner = rect.adjusted(1.5, 1.5, -1.5, -1.5)
    if bars:
        heights = [0.3, 0.7, 1.0, 0.55, 0.25]
        width = inner.width() / len(heights)
        _bars(painter, inner.left(), inner.bottom(), width, [h * inner.height() for h in heights],
              QtGui.QColor(60, 120, 215))
    elif curve:
        shape = [(0.0, 0.8), (0.25, 0.55), (0.45, 0.65), (0.7, 0.2), (1.0, 0.35)]
        _curve(painter, [(inner.left() + a * inner.width(), inner.top() + b * inner.height()) for a, b in shape],
               _BLUE, 1.4 if inner.width() < 8 else 1.7)


def book_plot_icon(kind: str) -> QtGui.QIcon:
    """Data book tool bar: the plots of several curves (Double-Y, waterfalls, stacked lines), of panels and the
    histograms (``kind``: a key of :data:`.data_book.ALL_PLOTS` beyond the line, scatter… plots)."""
    pixmap, painter = _canvas()
    area = QtCore.QRectF(4, 4, 25, 25)
    peak = [(7, 24), (11, 21), (14, 12), (17, 22), (21, 20), (25, 15)]
    if kind == "double_y":
        _axes(painter, area, right=True)
        _curve(painter, [(6, 25), (11, 20), (16, 17), (21, 11), (27, 7)], _BLUE)
        _curve(painter, [(6, 8), (11, 12), (16, 20), (21, 23), (27, 25)], _RED)
        painter.setPen(QtGui.QPen(_BLUE, 1.6))
        painter.drawLine(QtCore.QPointF(2.2, 8), QtCore.QPointF(2.2, 27))
        painter.setPen(QtGui.QPen(_RED, 1.6))
        painter.drawLine(QtCore.QPointF(30.8, 8), QtCore.QPointF(30.8, 27))
    elif kind in ("waterfall", "waterfall_y", "waterfall_z"):
        _axes(painter, area)
        base = [(6, 27), (9, 26), (11, 19), (13, 26), (16, 25), (18, 22), (20, 27)]
        for k in range(4):
            dx, dy = 2.6 * k, -5.0 * k
            if kind == "waterfall":
                colour = QtGui.QColor(30 + 40 * k, 90 + 25 * k, 200)
            elif kind == "waterfall_z":
                colour = _PALETTE[k + 1 if k else 0]
            else:  # (along its values: from the palette's low end at the bottom to its high end at the top)
                gradient = QtGui.QLinearGradient(0, 27 + dy, 0, 18 + dy)
                gradient.setColorAt(0.0, _PALETTE[0])
                gradient.setColorAt(0.5, _PALETTE[2])
                gradient.setColorAt(1.0, _PALETTE[4])
                colour = QtGui.QBrush(gradient)
            pen = QtGui.QPen(colour, 1.8, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                             QtCore.Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(_peak_path([(x + dx, y + dy) for x, y in base]))
    elif kind == "stacked_lines":
        _axes(painter, area)
        base = [(6, 0), (10, -1), (13, -5), (16, 0), (20, -2), (24, -1), (28, 0)]
        for k, colour in enumerate((_BLUE, QtGui.QColor(20, 150, 60), _RED)):
            _curve(painter, [(x, 26 - 8 * k + y) for x, y in base], colour, 1.8)
    elif kind in ("panels_vertical", "panels_horizontal", "panels_4", "panels_9"):
        rows, columns = {"panels_vertical": (2, 1), "panels_horizontal": (1, 2), "panels_4": (2, 2),
                         "panels_9": (3, 3)}[kind]
        gap = 2.0
        width, height = (28 - gap * (columns - 1)) / columns, (28 - gap * (rows - 1)) / rows
        for row in range(rows):
            for column in range(columns):
                _frame(painter, QtCore.QRectF(2 + column * (width + gap), 2 + row * (height + gap), width, height))
    elif kind == "panels_stack":
        for row in range(3):
            _frame(painter, QtCore.QRectF(5, 2 + row * 8.5, 25, 8.5))
        painter.setPen(QtGui.QPen(_AXIS, 1.0))
        for x in (9, 15, 21, 27):  # (one X axis below them all)
            painter.drawLine(QtCore.QPointF(x, 27.5), QtCore.QPointF(x, 29.5))
    elif kind in ("histogram", "histogram_labels"):
        _axes(painter, area)
        heights = [5, 11, 18, 13, 7, 3] if kind == "histogram" else [6, 13, 9]
        width = 3.8 if kind == "histogram" else 7.6
        _bars(painter, 5.5, 29, width, heights, QtGui.QColor(60, 120, 215))
        if kind == "histogram_labels":
            font = painter.font()
            font.setPixelSize(9)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QtGui.QColor(30, 30, 30))
            for k, (height, text) in enumerate(zip(heights, "385")):
                painter.drawText(QtCore.QRectF(5.5 + k * width - 1, 29 - height - 10, width + 2, 10),
                                 QtCore.Qt.AlignmentFlag.AlignCenter, text)
    elif kind == "histogram_rug":
        _axes(painter, area)
        _bars(painter, 5.5, 25, 3.6, [4, 10, 15, 8, 3], QtGui.QColor(60, 120, 215, 150))
        _bars(painter, 12.7, 25, 3.6, [3, 8, 14, 9, 4], QtGui.QColor(215, 60, 60, 150))
        _rug(painter, (7, 9, 10.5, 12, 13, 15, 16.5), 29, _BLUE)
        _rug(painter, (17.5, 19, 20, 22, 23.5, 25, 27), 29, _RED)
    elif kind == "histogram_probabilities":
        _axes(painter, area, right=True)
        _bars(painter, 5.5, 29, 3.8, [5, 11, 17, 12, 6, 3], QtGui.QColor(60, 120, 215))
        painter.setPen(QtGui.QPen(_RED, 1.8))
        painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in
                                              ((5.5, 28), (9.3, 26), (13.1, 21), (16.9, 13), (20.7, 8), (24.5, 5.5),
                                               (28.3, 4.5))]))
    elif kind == "histogram_panels":
        for row in range(2):
            _frame(painter, QtCore.QRectF(3, 2 + row * 14.5, 27, 13), bars=True)
    elif kind == "distribution":
        _axes(painter, area)
        _bars(painter, 5.5, 29, 3.8, [4, 10, 17, 14, 7, 3], QtGui.QColor(60, 120, 215))
        _curve(painter, _bell(5, 29, 29, 19, 15.5, 4.2), QtGui.QColor(25, 25, 25), 1.6)
    elif kind == "distribution_rug":
        _axes(painter, area)
        _curve(painter, _bell(5, 29, 25, 17, 12.5, 3.2), _BLUE, 1.8)
        _curve(painter, _bell(5, 29, 25, 14, 19.5, 3.4), _RED, 1.8)
        _rug(painter, (8, 10, 11.5, 12.5, 13.5, 15), 29, _BLUE)
        _rug(painter, (16.5, 18, 19.5, 20.5, 22, 24.5), 29, _RED)
    elif kind == "histogram_stacked":
        _axes(painter, area)
        low = [3, 7, 11, 8, 4, 2]
        _bars(painter, 5.5, 29, 3.8, low, QtGui.QColor(30, 70, 170))
        _bars(painter, 5.5, 29, 3.8, [3, 6, 8, 7, 4, 2], QtGui.QColor(120, 170, 235), base=low)
    elif kind == "pyramid":
        painter.setPen(QtGui.QPen(_AXIS, 1.3))
        painter.drawLine(QtCore.QPointF(16, 3), QtCore.QPointF(16, 29))
        for k, (left, right) in enumerate(((3, 4), (5, 6), (8, 8), (10, 9), (12, 11), (13, 13))):
            y = 4 + k * 4.2
            painter.setPen(QtGui.QPen(QtGui.QColor(20, 50, 130), 0.7))
            painter.setBrush(QtGui.QColor(60, 120, 215))
            painter.drawRect(QtCore.QRectF(16 - left, y, left, 4.2))
            painter.setPen(QtGui.QPen(QtGui.QColor(140, 20, 20), 0.7))
            painter.setBrush(QtGui.QColor(225, 70, 70))
            painter.drawRect(QtCore.QRectF(16, y, right, 4.2))
    else:  # (a curve between axes)
        _axes(painter, area)
        _curve(painter, peak, _BLUE)
    painter.end()
    return QtGui.QIcon(pixmap)


def merge_cells_icon() -> QtGui.QIcon:
    """Data book tool bar ▸ Merge Cells: a table whose middle cells are one (arrows pointing to each other)."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.2))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    painter.drawRect(QtCore.QRectF(3, 5, 26, 22))
    for y in (12.3, 19.6):  # (rows above and below the merged one)
        painter.drawLine(QtCore.QPointF(3, y), QtCore.QPointF(29, y))
    for x in (11.7, 20.3):
        painter.drawLine(QtCore.QPointF(x, 5), QtCore.QPointF(x, 12.3))
        painter.drawLine(QtCore.QPointF(x, 19.6), QtCore.QPointF(x, 27))
    painter.fillRect(QtCore.QRectF(3.7, 12.9, 24.6, 6.1), QtGui.QColor(200, 222, 250))
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200), 1.5))
    for start, tip, head in ((7, 14, 1), (25, 18, -1)):  # (two arrows meeting in the middle)
        painter.drawLine(QtCore.QPointF(start, 15.95), QtCore.QPointF(tip, 15.95))
        painter.drawLine(QtCore.QPointF(tip, 15.95), QtCore.QPointF(tip - 2.2 * head, 14))
        painter.drawLine(QtCore.QPointF(tip, 15.95), QtCore.QPointF(tip - 2.2 * head, 17.9))
    painter.end()
    return QtGui.QIcon(pixmap)


def border_icon(kind: str) -> QtGui.QIcon:
    """Data book tool bar ▸ Borders (``kind``: a key of :data:`.databook.BORDERS`): a block of 2 × 2 cells, dotted,
    the lines the border draws dark."""
    pixmap, painter = _canvas()
    left, top, size = 5.0, 5.0, 22.0
    middle = size / 2
    dotted = QtGui.QPen(QtGui.QColor(140, 140, 140), 1.0, QtCore.Qt.PenStyle.DotLine)
    painter.setPen(dotted)
    for k in range(3):
        painter.drawLine(QtCore.QPointF(left, top + k * middle), QtCore.QPointF(left + size, top + k * middle))
        painter.drawLine(QtCore.QPointF(left + k * middle, top), QtCore.QPointF(left + k * middle, top + size))
    lines = {"left": ["v0"], "top": ["h0"], "right": ["v2"], "bottom": ["h2"], "frame": ["h0", "h2", "v0", "v2"],
             "inside_h": ["h1"], "inside_v": ["v1"], "inside": ["h1", "v1"], "all_h": ["h0", "h1", "h2"],
             "all_v": ["v0", "v1", "v2"], "all": ["h0", "h1", "h2", "v0", "v1", "v2"], "none": []}[kind]
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 2.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.SquareCap))
    for line in lines:
        k = int(line[1]) * middle
        if line[0] == "h":
            painter.drawLine(QtCore.QPointF(left, top + k), QtCore.QPointF(left + size, top + k))
        else:
            painter.drawLine(QtCore.QPointF(left + k, top), QtCore.QPointF(left + k, top + size))
    painter.end()
    return QtGui.QIcon(pixmap)


def fill_icon(colour: str | None) -> QtGui.QIcon:
    """Data book tool bar ▸ Fill Colour: a paint bucket over a bar of ``colour`` (None: No Fill, a red slash)."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1.3))
    painter.setBrush(QtGui.QColor(245, 245, 245))
    bucket = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in ((9, 9), (19, 3), (27, 13), (17, 21))])
    painter.drawPolygon(bucket)
    painter.drawLine(QtCore.QPointF(13, 6.5), QtCore.QPointF(10, 2.5))  # (its handle)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(colour) if colour else QtGui.QColor(255, 255, 255))
    painter.drawEllipse(QtCore.QPointF(7.5, 15), 2.2, 3.2)  # (paint dripping)
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 0.8))
    painter.drawRect(QtCore.QRectF(3, 23.5, 26, 6))
    if colour:
        painter.fillRect(QtCore.QRectF(3.5, 24, 25, 5), QtGui.QColor(colour))
    else:
        painter.setPen(QtGui.QPen(QtGui.QColor(210, 30, 30), 2.0))
        painter.drawLine(QtCore.QPointF(5, 29), QtCore.QPointF(27, 3))
    painter.end()
    return QtGui.QIcon(pixmap)


def sort_icon(kind: str) -> QtGui.QIcon:
    """Data book tool bar ▸ Sort (``kind``: a key of :data:`.databook.SORTS`): "A Z" and an arrow down (ascending) or
    up (descending) beside a column — the whole sheet, one column, the rows selected or a list of keys."""
    pixmap, painter = _canvas()
    descending = kind.endswith("_down")
    font = painter.font()
    font.setPixelSize(10)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QtGui.QColor(30, 90, 200))
    first, last = ("Z", "A") if descending else ("A", "Z")
    painter.drawText(QtCore.QRectF(1, 1, 12, 13), QtCore.Qt.AlignmentFlag.AlignCenter, first)
    painter.drawText(QtCore.QRectF(1, 15, 12, 13), QtCore.Qt.AlignmentFlag.AlignCenter, last)
    painter.setPen(QtGui.QPen(QtGui.QColor(40, 40, 40), 1.6))
    painter.drawLine(QtCore.QPointF(16, 4), QtCore.QPointF(16, 27))
    tip, back = (27.5, 23.5) if not descending else (4, 8)
    painter.drawLine(QtCore.QPointF(16, tip), QtCore.QPointF(13, back))
    painter.drawLine(QtCore.QPointF(16, tip), QtCore.QPointF(19, back))
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.0))
    painter.setBrush(QtGui.QColor(255, 255, 255))
    if kind == "custom":  # (a list of keys)
        for k in range(3):
            painter.drawRect(QtCore.QRectF(21, 5 + k * 8, 9, 6))
    else:
        columns = 2 if kind.startswith("sheet") else 1
        for k in range(columns):
            painter.drawRect(QtCore.QRectF(21 + k * 5, 4, 5, 25))
        if kind.startswith("range"):
            painter.fillRect(QtCore.QRectF(21.5, 11, 4, 11), QtGui.QColor(60, 120, 215, 150))
        elif kind.startswith("sheet"):
            painter.fillRect(QtCore.QRectF(21.5, 4.5, 4, 24), QtGui.QColor(60, 120, 215, 150))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_sigma(painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:
    """A red Σ in ``rect`` (statistics)."""
    painter.setPen(QtGui.QPen(QtGui.QColor(200, 30, 30), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    left, right, top, bottom = rect.left(), rect.right(), rect.top(), rect.bottom()
    painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(right, top + 1.5), QtCore.QPointF(right, top),
                                          QtCore.QPointF(left, top), QtCore.QPointF((left + right) / 2 + 1, rect.center().y()),
                                          QtCore.QPointF(left, bottom), QtCore.QPointF(right, bottom),
                                          QtCore.QPointF(right, bottom - 1.5)]))


def statistics_columns_icon() -> QtGui.QIcon:
    """Data book tool bar ▸ Statistics on Columns: a sheet, one of its columns marked, and Σ."""
    pixmap, painter = _canvas()
    _draw_sheet(painter, QtCore.QRectF(2, 3, 18, 26), columns=3, rows=6)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(60, 120, 215, 120))
    painter.drawRect(QtCore.QRectF(8, 3 + 26 / 7, 6, 26 - 26 / 7))  # (the column taken)
    _draw_sigma(painter, QtCore.QRectF(21, 9, 9, 13))
    painter.end()
    return QtGui.QIcon(pixmap)


def statistics_rows_icon() -> QtGui.QIcon:
    """Data book tool bar ▸ Statistics on Rows: a sheet, one of its rows marked, and Σ."""
    pixmap, painter = _canvas()
    _draw_sheet(painter, QtCore.QRectF(2, 3, 18, 26), columns=3, rows=6)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(60, 120, 215, 120))
    height = 26 / 7
    painter.drawRect(QtCore.QRectF(2, 3 + 3 * height, 18, height))  # (the row taken)
    _draw_sigma(painter, QtCore.QRectF(21, 9, 9, 13))
    painter.end()
    return QtGui.QIcon(pixmap)


def _draw_green_arrow(painter: QtGui.QPainter, start: QtCore.QPointF, end: QtCore.QPointF) -> None:
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 140, 50), 2.6, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.drawLine(start, end)
    direction = end - start
    length = math.hypot(direction.x(), direction.y()) or 1.0
    ux, uy = direction.x() / length, direction.y() / length
    for side in (1, -1):
        painter.drawLine(end, QtCore.QPointF(end.x() - 5 * ux + side * 4 * uy, end.y() - 5 * uy - side * 4 * ux))


def import_text_icon() -> QtGui.QIcon:
    """Data book tool bar ▸ Import Text Files: a page of text and an arrow into a sheet."""
    pixmap, painter = _canvas()
    _draw_sheet(painter, QtCore.QRectF(13, 9, 17, 20), columns=2, rows=4)
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0))
    painter.setBrush(QtGui.QColor(250, 250, 250))
    painter.drawRect(QtCore.QRectF(2, 2, 11, 14))
    for k in range(3):
        painter.drawLine(QtCore.QPointF(4, 6 + 3 * k), QtCore.QPointF(11, 6 + 3 * k))
    _draw_green_arrow(painter, QtCore.QPointF(6, 20), QtCore.QPointF(14, 26))
    painter.end()
    return QtGui.QIcon(pixmap)


def export_text_icon() -> QtGui.QIcon:
    """Data book tool bar ▸ Export Sheet as Text: a sheet and an arrow out of it to a page of text."""
    pixmap, painter = _canvas()
    _draw_sheet(painter, QtCore.QRectF(2, 9, 17, 20), columns=2, rows=4)
    painter.setPen(QtGui.QPen(QtGui.QColor(90, 90, 90), 1.0))
    painter.setBrush(QtGui.QColor(250, 250, 250))
    painter.drawRect(QtCore.QRectF(19, 2, 11, 14))
    for k in range(3):
        painter.drawLine(QtCore.QPointF(21, 6 + 3 * k), QtCore.QPointF(28, 6 + 3 * k))
    _draw_green_arrow(painter, QtCore.QPointF(14, 18), QtCore.QPointF(23, 22))
    painter.end()
    return QtGui.QIcon(pixmap)


def undo_icon(redo: bool = False) -> QtGui.QIcon:
    """Undo (a curved arrow turning back, to the left) — ``redo``: the same, to the right."""
    pixmap, painter = _canvas()
    if redo:
        painter.translate(ICON_SIZE, 0)
        painter.scale(-1, 1)
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200), 3.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    path = QtGui.QPainterPath(QtCore.QPointF(26, 26))
    path.cubicTo(QtCore.QPointF(29, 14), QtCore.QPointF(20, 8), QtCore.QPointF(8, 11))
    painter.drawPath(path)
    painter.setBrush(QtGui.QColor(30, 90, 200))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(3, 11.5), QtCore.QPointF(11, 5), QtCore.QPointF(11, 18)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def curves_to_book_icon() -> QtGui.QIcon:
    """Curve tool bar ▸ Send to Data Book: a curve and an arrow into a sheet."""
    pixmap, painter = _canvas()
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.2))
    painter.drawLine(2, 16, 15, 16)
    painter.drawLine(2, 16, 2, 3)
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200), 1.8))
    painter.drawPath(_peak_path([(3, 14), (6, 11), (9, 12), (12, 6), (15, 4)]))
    _draw_sheet(painter, QtCore.QRectF(14, 13, 16, 17), columns=2, rows=4)
    _draw_green_arrow(painter, QtCore.QPointF(7, 21), QtCore.QPointF(14, 25))
    painter.end()
    return QtGui.QIcon(pixmap)


def plot_columns_icon() -> QtGui.QIcon:
    """Data book tool bar ▸ Choose Columns to Plot: a sheet with two of its columns ticked, an arrow to a graph."""
    pixmap, painter = _canvas()
    _draw_sheet(painter, QtCore.QRectF(2, 4, 16, 24), columns=2, rows=5)
    painter.setPen(QtGui.QPen(QtGui.QColor(20, 150, 40), 2.2, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))
    for left in (3.5, 11.5):  # (both columns chosen: a tick on each)
        painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(left, 2.5), QtCore.QPointF(left + 1.8, 4.5),
                                              QtCore.QPointF(left + 4.5, 0.8)]))
    painter.setPen(QtGui.QPen(QtGui.QColor(110, 110, 110), 1.2))
    painter.drawLine(21, 28, 31, 28)
    painter.drawLine(21, 28, 21, 15)
    painter.setPen(QtGui.QPen(QtGui.QColor(30, 90, 200), 1.8))
    painter.drawPath(_peak_path([(22, 25), (25, 21), (28, 23), (31, 16)]))
    painter.end()
    return QtGui.QIcon(pixmap)


# ------------------------------------------------------------------ every size
def _every_size(function):
    """``function`` (an icon drawn on :func:`_canvas`) drawn once at each of :data:`RENDER_SCALES`, the pictures in one
    icon: Qt takes the smallest that is at least the size wanted and scales it down (at the Medium icon size, 24 px,
    the 32 px picture, as before), so the icons stay sharp at the Large and Extra large icon sizes (user's wish)."""
    @functools.wraps(function)
    def drawn(*args, **kwargs) -> QtGui.QIcon:
        global _render_scale
        icon = QtGui.QIcon()
        try:
            for scale in RENDER_SCALES:
                _render_scale = scale
                single = function(*args, **kwargs)
                for size in single.availableSizes():
                    icon.addPixmap(single.pixmap(size, 1.0))
        finally:
            _render_scale = 1.0
        return icon
    return drawn


# Not drawn on _canvas at 32 units: their own pixmaps (main tool bar, dialogs), sizes (the manual's book) or the theme's
_OWN_SIZES = {"preview_size_icon", "lightbulb_icon", "heuristic_open_icon", "axis_side_icon", "user_manual_icon",
              "theme_icon"}
for _name, _function in list(globals().items()):
    if _name.endswith("_icon") and not _name.startswith("_") and callable(_function) and _name not in _OWN_SIZES:
        globals()[_name] = _every_size(_function)
del _name, _function
