# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows and mouse tools of the image tools (Image tool bar and Process menu).

* :class:`DerivativeAdvancedDialog` - "Derivative advanced": the interval of pixels of the
  derivative (Auto, % of the image, number of points), the
  model of the numerical derivative and the direction
* :class:`AreaSelection` - areas drawn on an image with the mouse (Local plane, Select areas of a grid)
* :class:`PointSelection` - points clicked on a map (Select points of a grid)
* :class:`ZoomSelection` - the area of a zoom drawn with the mouse (Zoom, Multiple zoom: the same area
  shown on the other images, :func:`zoom_mapping`)
* :class:`ProfileSelection` - the lines of profiles clicked on an image (Profile, Multiple profile: the
  same lines on the other images); once drawn, the lines are edited with :mod:`.profiles`
* :class:`FlattenDialog` - "Flatten filter": Simple Flatten and Flatten plus, with
  previews of the image before and after
* :class:`EqualizeDialog` - "Equalize": the default equalize, or a range of heights
  chosen on the height distribution chart (:class:`HeightHistogram`)
* :class:`GaussianSmoothDialog` - "Gaussian Smooth": X and Y decay distances, previews
* :class:`PolynomialFitDialog` - "Polynomial Fit (global / local)": the order of the surface subtracted, previews
* :class:`MatrixConvolutionDialog` - "Matrix Convolution": a 5 × 5 matrix, the
  predefined matrices (Laplacian at first) and the user's saved ones, previews
* :class:`ZScaleDialog` - "Z scale control" (a double click on the colour bar of any map): the
  range of values the colours spread over, with the map's colour bar and its arrows
  (:class:`.colour_bar.ColourBarView`), and the look of that bar (numbered ticks, decimals, font size,
  label, width: :class:`.colour_bar.ColourBarStyle`)
"""

from __future__ import annotations

import dataclasses
import html
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import format_quantity
from ..processing import (CONVOLUTION, CONVOLUTION_MATRICES, CONVOLUTION_SIZE, DEFAULT_CONVOLUTION, DEFAULT_EQUALIZE,
                          DEFAULT_EQUALIZE_SIGMA, DERIVATIVE_ADVANCED, DERIVATIVE_DIRECTIONS, DERIVATIVE_MODELS,
                          EQUALIZE_RANGE, FLATTEN_PLUS, FLATTEN_ROBUST, FLATTEN_SIMPLE, FLATTEN_SUBTRACT, FLATTEN_TRIM,
                          GAUSSIAN_SMOOTH, LOCAL_POLY_FIT, POLY_FIT, POLY_FIT_MAX_ORDER, POLY_FIT_ORDER, apply_history,
                          convolution_matrix, convolve_matrix, data_levels, default_equalize_range, equalize_range,
                          flatten_plus_substrate, flatten_simple, gaussian_smooth, poly_fit_order, robust_levels,
                          surface_terms)
from ..processing.image import FLATTEN_PLUS_DOI, FLATTEN_PLUS_REFERENCE, FLATTEN_PLUS_SUBSTRATE
from . import language, portable
from .clipboard import copy_drawing
from .colormaps import get_colormap, lookup_table
from .colour_bar import (MAX_DECIMALS, MAX_TICKS, ColourBarStyle, ColourBarView, colour_bar_unit, number_text,
                         prefixed_units, tick_decimals)
from .spin_field import spin_field

AREA_COLOUR = QtGui.QColor(0, 200, 0)  # green


class _AreaRect(QtWidgets.QGraphicsRectItem):
    """A rectangle on an image (in its axis units) drawn with a pen of fixed pixel width.

    Qt's own item adds the pen width to the area it repaints *in the item's units*: on an image
    of nanometres (units of metres) that area becomes metres wide, overflows in screen pixels and
    nothing was repainted while a rectangle was dragged.  Here the area is the rectangle plus a
    few screen pixels.
    """

    MARGIN = 3  # screen pixels around the rectangle

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        rect = self.rect().normalized()
        views = self.scene().views() if self.scene() is not None else []
        if not views:
            return rect
        transform = self.deviceTransform(views[0].viewportTransform())
        sx, sy = abs(transform.m11()) or 1.0, abs(transform.m22()) or 1.0  # screen pixels per unit
        dx, dy = self.MARGIN / sx, self.MARGIN / sy
        return rect.adjusted(-dx, -dy, dx, dy)

    def shape(self) -> QtGui.QPainterPath:
        path = QtGui.QPainterPath()
        path.addRect(self.boundingRect())
        return path


class AreaSelection(QtCore.QObject):
    """Areas drawn on an image with the mouse: drag with the left button
    to draw a green rectangle (as many as wanted), right-click to finish, Backspace removes the
    last one, Esc cancels.  The rectangles snap to the pixels they cover.  While drawing, the
    mouse does not move the image (the wheel still zooms) and the read-out line keeps showing
    the pixel under the mouse."""

    finished = QtCore.Signal(list)   # the areas: [[row0, row1, col0, col1], ...] (ends excluded)
    cancelled = QtCore.Signal()
    hint = QtCore.Signal(str)        # a message for the status bar

    def __init__(self, plot, parent=None, name: str = "Local plane", action: str = "apply",
                 colour: QtGui.QColor = AREA_COLOUR):
        """``name``, ``action``: the tool and what the right click does (in the hints); ``colour``: the rectangles'."""
        super().__init__(parent)
        self.plot = plot                       # an ImagePlot
        self.name, self.action, self.colour = name, action, QtGui.QColor(colour)
        self.regions: list[list[int]] = []
        self._items: list[QtWidgets.QGraphicsRectItem] = []
        self._start: QtCore.QPointF | None = None
        self._drawing: QtWidgets.QGraphicsRectItem | None = None
        self._active = True
        plot.viewport().installEventFilter(self)
        plot.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self._shortcuts = []
        for key, slot in (("Escape", self.cancel), ("Backspace", self.remove_last)):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), plot.window())
            shortcut.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

    # -- drawing ---------------------------------------------------------------
    def _view_point(self, event) -> QtCore.QPointF | None:
        scene = self.plot.mapToScene(event.position().toPoint())
        box = self.plot.plot.vb
        return box.mapSceneToView(scene) if box.sceneBoundingRect().contains(scene) else None

    def _rect_item(self, rect: QtCore.QRectF, dashed: bool) -> QtWidgets.QGraphicsRectItem:
        item = _AreaRect(rect)
        pen = QtGui.QPen(self.colour, 1.6, QtCore.Qt.PenStyle.DashLine if dashed else QtCore.Qt.PenStyle.SolidLine)
        pen.setCosmetic(True)
        item.setPen(pen)
        item.setZValue(20)
        self.plot.plot.vb.addItem(item, ignoreBounds=True)
        return item

    def eventFilter(self, watched, event) -> bool:
        if not self._active or watched is not self.plot.viewport():
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseButtonPress:
            if event.button() == QtCore.Qt.MouseButton.RightButton:
                self.finish()
            elif event.button() == QtCore.Qt.MouseButton.LeftButton:
                point = self._view_point(event)
                if point is not None:
                    self._start = point
                    self._drawing = self._rect_item(QtCore.QRectF(point, point), dashed=True)
            return True  # the image does not move while areas are drawn
        if kind == QtCore.QEvent.Type.MouseMove and self._drawing is not None:
            point = self._view_point(event)
            if point is not None:
                self._drawing.setRect(QtCore.QRectF(self._start, point).normalized())
            return False  # the read-out line still follows the mouse
        if kind == QtCore.QEvent.Type.MouseButtonRelease and event.button() == QtCore.Qt.MouseButton.LeftButton:
            if self._drawing is not None:
                region = self.plot.pixel_region(self._drawing.rect())
                self.plot.plot.vb.removeItem(self._drawing)
                self._drawing = None
                if region is not None and self._drawing_size_ok(region):
                    self.regions.append(region)
                    self._items.append(self._rect_item(self.plot.region_rect(region), dashed=False))
                    self.hint.emit(f"{self.name}: {len(self.regions)} area(s) — draw more, right-click to "
                                   f"{self.action}, Backspace removes the last one, Esc cancels")
            return True
        if kind in (QtCore.QEvent.Type.MouseButtonRelease, QtCore.QEvent.Type.MouseButtonDblClick,
                    QtCore.QEvent.Type.ContextMenu):
            return True  # no pyqtgraph menu, no automatic range
        return False

    @staticmethod
    def _drawing_size_ok(region: list[int]) -> bool:
        row0, row1, col0, col1 = region
        return (row1 - row0) * (col1 - col0) >= 1

    def remove_last(self) -> None:
        if self._active and self.regions:
            self.regions.pop()
            self.plot.plot.vb.removeItem(self._items.pop())

    # -- end -----------------------------------------------------------------
    def finish(self) -> None:
        """Right-click: the areas drawn are given to :attr:`finished` (nothing drawn: a hint)."""
        if not self.regions:
            self.hint.emit(f"{self.name}: first draw an area with the left mouse button (Esc cancels)")
            return
        regions = [list(region) for region in self.regions]
        self.stop()
        self.finished.emit(regions)

    def cancel(self) -> None:
        if self._active:
            self.stop()
            self.cancelled.emit()

    def stop(self) -> None:
        """Remove the rectangles and give the mouse back to the image."""
        if not self._active:
            return
        self._active = False
        try:
            box = self.plot.plot.vb
            for item in [*self._items, *([self._drawing] if self._drawing is not None else [])]:
                box.removeItem(item)
            self.plot.viewport().removeEventFilter(self)
            self.plot.viewport().unsetCursor()
        except RuntimeError:  # the window was closed
            pass
        self._items, self._drawing = [], None
        for shortcut in self._shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self._shortcuts = []


class PointSelection(QtCore.QObject):
    """Points clicked on a map (Select points of a grid): a left click marks the pixel under the mouse
    (a green cross; a click on a marked one takes it out again), right-click to finish, Backspace removes the
    last one, Esc cancels.  While choosing, the mouse does not move the map (the wheel still zooms)."""

    finished = QtCore.Signal(list)   # the points: [(row, col), ...] in the order clicked
    cancelled = QtCore.Signal()
    hint = QtCore.Signal(str)
    COLOUR = QtGui.QColor(60, 230, 60)

    def __init__(self, plot, parent=None, name: str = "Select points", action: str = "show their curves"):
        super().__init__(parent)
        self.plot = plot                       # an ImagePlot
        self.name, self.action = name, action
        self.points: list[tuple[int, int]] = []
        self._crosses = pg.ScatterPlotItem(size=12, symbol="+", pen=pg.mkPen(self.COLOUR, width=2))
        self._crosses.setZValue(20)
        plot.plot.vb.addItem(self._crosses, ignoreBounds=True)
        self._active = True
        plot.viewport().installEventFilter(self)
        plot.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self._shortcuts = []
        for key, slot in (("Escape", self.cancel), ("Backspace", self.remove_last)):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(key), plot.window())
            shortcut.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

    def _pixel(self, event) -> tuple[int, int] | None:
        scene = self.plot.mapToScene(event.position().toPoint())
        box = self.plot.plot.vb
        if not box.sceneBoundingRect().contains(scene):
            return None
        point = box.mapSceneToView(scene)
        region = self.plot.pixel_region(QtCore.QRectF(point, point))
        return (region[0], region[2]) if region is not None else None

    def toggle(self, row: int, col: int) -> None:
        """Mark the pixel (``row``, ``col``), or take it out if it was marked."""
        point = (int(row), int(col))
        if point in self.points:
            self.points.remove(point)
        else:
            self.points.append(point)
        self._show()
        self.hint.emit(f"{self.name}: {len(self.points)} point(s) — click more (a marked one: out again), right-click "
                       f"to {self.action}, Backspace removes the last one, Esc cancels")

    def _show(self) -> None:
        places = [self.plot.region_rect([r, r + 1, c, c + 1]).center() for r, c in self.points]
        self._crosses.setData([p.x() for p in places], [p.y() for p in places])

    def eventFilter(self, watched, event) -> bool:
        if not self._active or watched is not self.plot.viewport():
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseButtonPress:
            if event.button() == QtCore.Qt.MouseButton.RightButton:
                self.finish()
            elif event.button() == QtCore.Qt.MouseButton.LeftButton:
                pixel = self._pixel(event)
                if pixel is not None:
                    self.toggle(*pixel)
            return True  # the map does not move while points are chosen
        if kind in (QtCore.QEvent.Type.MouseButtonRelease, QtCore.QEvent.Type.MouseButtonDblClick,
                    QtCore.QEvent.Type.ContextMenu):
            return True
        return False

    def remove_last(self) -> None:
        if self._active and self.points:
            self.points.pop()
            self._show()

    def finish(self) -> None:
        """Right-click: the points chosen are given to :attr:`finished` (none: a hint)."""
        if not self.points:
            self.hint.emit(f"{self.name}: first click a point with the left mouse button (Esc cancels)")
            return
        points = list(self.points)
        self.stop()
        self.finished.emit(points)

    def cancel(self) -> None:
        if self._active:
            self.stop()
            self.cancelled.emit()

    def stop(self) -> None:
        """Remove the crosses and give the mouse back to the map."""
        if not self._active:
            return
        self._active = False
        try:
            self.plot.plot.vb.removeItem(self._crosses)
            self.plot.viewport().removeEventFilter(self)
            self.plot.viewport().unsetCursor()
        except RuntimeError:  # the window was closed
            pass
        for shortcut in self._shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self._shortcuts = []


ZOOM_CROSS_COLOUR = QtGui.QColor(0, 120, 215)  # the blue cross that follows the mouse
ZOOM_MINIMUM = 2  # pixels along each side of a zoomed area
ZOOM_SIZE_GAP = 6  # screen pixels between the corner of the area and its size written beside it


def zoom_area_items(target) -> tuple:
    """The marks of an area to zoom on the map ``target`` (hidden at first): a blue cross across the image (vertical
    and horizontal lines) and the area's outline — light dashes on a dark line, seen on any colours (Zoom, Multiple
    zoom, Centred zoom)."""
    box = target.plot.vb
    lines = []
    for angle in (90, 0):
        pen = QtGui.QPen(ZOOM_CROSS_COLOUR, 1)
        pen.setCosmetic(True)
        line = pg.InfiniteLine(angle=angle, movable=False, pen=pen)
        line.setZValue(25)
        line.hide()
        box.addItem(line, ignoreBounds=True)
        lines.append(line)
    outlines = []
    for colour, style in ((QtGui.QColor(0, 0, 0), QtCore.Qt.PenStyle.SolidLine),
                          (QtGui.QColor(255, 255, 255), QtCore.Qt.PenStyle.DashLine)):
        item = _AreaRect(QtCore.QRectF())
        pen = QtGui.QPen(colour, 1.2, style)  # dark under light dashes: seen on any colours
        pen.setCosmetic(True)
        item.setPen(pen)
        item.setZValue(24)
        item.hide()
        box.addItem(item, ignoreBounds=True)
        outlines.append(item)
    return (*lines, *outlines)


class ZoomSelection(QtCore.QObject):
    """Zoom: a blue cross follows the mouse over the image; drag with the left button to draw
    the area to zoom (a dashed rectangle), release to zoom.  While dragging, the size of the area — its
    length along X and Y and its pixels, as the zoomed image will be — is written beside the corner under
    the mouse and in the status bar.  Shift: a square (on the screen) kept inside the image as shown, its
    corner under the blue cross — the mouse's place while Shift is held.  Esc or a right click cancels.
    ``followers`` (Multiple zoom): other images, each with a function mapping a rectangle of
    this image (axis units) to its own — they show the same cross and rectangle, and their areas are
    given too.  While it is on, the mouse does not move the images (the wheel still zooms the view)."""

    finished = QtCore.Signal(list)   # [(plot, [row0, row1, col0, col1] or None), ...]: this image first
    cancelled = QtCore.Signal()
    hint = QtCore.Signal(str)

    def __init__(self, plot, followers=(), parent=None, name: str = "Zoom", minimum: int = ZOOM_MINIMUM):
        """``name``: of the tool in the messages; ``minimum``: pixels along each side of an area (Find Maximum and
        Minimum also uses this tool, with 1)."""
        super().__init__(parent)
        self.plot = plot
        self.followers = list(followers)  # [(plot, map_rect), ...]
        self.name, self.minimum = name, int(minimum)
        self._start: QtCore.QPointF | None = None
        self._rect: QtCore.QRectF | None = None
        self._active = True
        self._items: dict = {}  # plot -> (vertical line, horizontal line, dark outline, light dashes)
        for target in [plot] + [p for p, _ in self.followers]:
            self._items[target] = self._make_items(target)
        # The size of the area, beside its corner under the mouse (on this image only; put on it when dragging)
        self._size_label = pg.TextItem(color=(255, 255, 255), fill=pg.mkBrush(0, 0, 0, 170), anchor=(0, 0))
        self._size_label.setZValue(26)
        self._pointer_hidden = False  # Shift: the blue cross on the square's corner is the mouse's place
        plot.viewport().installEventFilter(self)
        plot.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self._shortcut = QtGui.QShortcut(QtGui.QKeySequence("Escape"), plot.window())
        self._shortcut.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        self._shortcut.activated.connect(self.cancel)

    @staticmethod
    def _make_items(target):
        return zoom_area_items(target)

    # -- mouse -----------------------------------------------------------------
    def _view_point(self, event) -> QtCore.QPointF | None:
        scene = self.plot.mapToScene(event.position().toPoint())
        box = self.plot.plot.vb
        return box.mapSceneToView(scene) if box.sceneBoundingRect().contains(scene) else None

    def _mapped(self, target, rect: QtCore.QRectF) -> QtCore.QRectF:
        if target is self.plot:
            return rect
        return next(mapping for p, mapping in self.followers if p is target)(rect)

    def _show(self, point: QtCore.QPointF | None, rect: QtCore.QRectF | None) -> None:
        """The cross at ``point`` and the area ``rect`` (this image's units) on every image."""
        for target, (vertical, horizontal, dark, light) in self._items.items():
            try:
                if point is None:
                    vertical.hide()
                    horizontal.hide()
                else:
                    at = self._mapped(target, QtCore.QRectF(point, point)).topLeft()
                    vertical.setValue(at.x())
                    horizontal.setValue(at.y())
                    vertical.show()
                    horizontal.show()
                for item in (dark, light):
                    if rect is None:
                        item.hide()
                    else:
                        item.setRect(self._mapped(target, rect).normalized())
                        item.show()
            except RuntimeError:  # a follower was closed
                continue
        if rect is None:
            self._size_label.hide()

    def _shown_image(self) -> QtCore.QRectF:
        """The part of the image shown (axis units)."""
        (x0, x1), (y0, y1) = self.plot.plot.vb.viewRange()
        view = QtCore.QRectF(QtCore.QPointF(x0, y0), QtCore.QPointF(x1, y1)).normalized()
        return QtCore.QRectF(*self.plot.extent).normalized().intersected(view)

    def _corner(self, point: QtCore.QPointF, square: bool) -> QtCore.QPointF:
        """The corner of the area opposite the one where the drag began: the mouse; Shift: the corner of a square on
        the screen, as wide as the mouse is far from the start along X or Y (the farther), inside the image shown."""
        if not square:
            return point
        start = self._start
        dx, dy = point.x() - start.x(), point.y() - start.y()
        px, py = self.plot.plot.vb.viewPixelSize()  # a screen pixel along X and Y (axis units)
        scale = float(f"{py / px:.12g}")  # axis units along Y as long on the screen as one along X
        image = self._shown_image()
        room_x = image.right() - start.x() if dx >= 0 else start.x() - image.left()
        room_y = image.bottom() - start.y() if dy >= 0 else start.y() - image.top()  # (bottom(): the highest Y)
        side = min(max(abs(dx), abs(dy) / scale), max(room_x, 0.0), max(room_y, 0.0) / scale)  # along X
        return QtCore.QPointF(start.x() + math.copysign(side, dx or 1.0),
                              start.y() + math.copysign(side * scale, dy or 1.0))

    def _hide_pointer(self, hidden: bool) -> None:
        """Shift held while dragging: the mouse pointer hidden — the blue cross on the square's corner shows where the
        mouse is."""
        if hidden != self._pointer_hidden:
            self._pointer_hidden = hidden
            self.plot.viewport().setCursor(QtCore.Qt.CursorShape.BlankCursor if hidden
                                           else QtCore.Qt.CursorShape.CrossCursor)

    def size_text(self, rect: QtCore.QRectF) -> str | None:
        """The size of the area ``rect`` as zoomed (the pixels it touches): "13 nm × 13 nm" over "166 × 166 px" (the
        lengths left out on axes without a unit, or in pixels); None if it misses the image."""
        region = self.plot.pixel_region(rect)
        if region is None:
            return None
        rows, cols = region[1] - region[0], region[3] - region[2]
        pixels = f"{cols} × {rows} px"
        covered = self.plot.region_rect(region)
        (_, x_unit), (_, y_unit) = self.plot.labels["x"], self.plot.labels["y"]
        if not x_unit or not y_unit or "px" in (x_unit, y_unit):
            return pixels
        return f"{format_quantity(covered.width(), x_unit, 3)} × {format_quantity(covered.height(), y_unit, 3)}\n{pixels}"

    def _show_size(self, corner: QtCore.QPointF) -> None:
        """The size of the area beside its ``corner`` under the mouse, outside it where there is room; and in the
        status bar."""
        text = self.size_text(self._rect)
        if text is None:
            self._size_label.hide()
            return
        label = self._size_label
        label.setText(text)
        box = self.plot.plot.vb
        if label.scene() is None:
            box.addItem(label, ignoreBounds=True)
        at, start = box.mapViewToScene(corner), box.mapViewToScene(self._start)  # (scene: Y downwards)
        size, area, gap = label.textItem.boundingRect().size(), box.sceneBoundingRect(), ZOOM_SIZE_GAP

        def place(position: float, outward: float, length: float, low: float, high: float) -> float:
            """The text's start along one axis: beyond the corner, away from the area (``outward``: +1 or -1), or
            back inside it when the image ends there."""
            begin = position + gap if outward > 0 else position - gap - length
            if begin < low or begin + length > high:
                begin = position - gap - length if outward > 0 else position + gap
            return begin

        x = place(at.x(), 1 if at.x() >= start.x() else -1, size.width(), area.left(), area.right())
        y = place(at.y(), 1 if at.y() >= start.y() else -1, size.height(), area.top(), area.bottom())
        label.setPos(box.mapSceneToView(QtCore.QPointF(x, y)))
        label.show()
        summary = text.replace("\n", " — ")
        self.hint.emit(f"{self.name}: {summary}  (release to take it; Shift: a square; Esc cancels)")

    def eventFilter(self, watched, event) -> bool:
        if not self._active or watched is not self.plot.viewport():
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseMove:
            point = self._view_point(event)
            if point is not None and self._start is not None:
                square = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
                point = self._corner(point, square)  # (Shift: the mouse's place held on the square's corner)
                self._rect = QtCore.QRectF(self._start, point).normalized()
                self._hide_pointer(square)
                self._show_size(point)
            self._show(point, self._rect)
            return False  # the read-out line still follows the mouse
        if kind == QtCore.QEvent.Type.Leave:
            self._show(None, self._rect)
            return False
        if kind == QtCore.QEvent.Type.MouseButtonPress:
            if event.button() == QtCore.Qt.MouseButton.RightButton:
                self.cancel()
            elif event.button() == QtCore.Qt.MouseButton.LeftButton:
                point = self._view_point(event)
                if point is not None:
                    self._start, self._rect = point, QtCore.QRectF(point, point)
            return True  # the image does not move
        if kind == QtCore.QEvent.Type.MouseButtonRelease and event.button() == QtCore.Qt.MouseButton.LeftButton:
            if self._rect is not None:
                self.finish(self._rect)
            return True
        if kind in (QtCore.QEvent.Type.MouseButtonRelease, QtCore.QEvent.Type.MouseButtonDblClick,
                    QtCore.QEvent.Type.ContextMenu):
            return True  # no pyqtgraph menu, no automatic range
        return False

    # -- end -----------------------------------------------------------------
    def finish(self, rect: QtCore.QRectF) -> None:
        """The area ``rect`` (this image's axis units) drawn: the pixels it covers on every image."""
        region = self.plot.pixel_region(rect)
        if region is None or region[1] - region[0] < self.minimum or region[3] - region[2] < self.minimum:
            self._start = self._rect = None
            self._show(None, None)
            self._hide_pointer(False)
            self.hint.emit(f"{self.name}: drag over at least {self.minimum} × {self.minimum} pixel"
                           f"{'s' if self.minimum > 1 else ''} of the image (Esc cancels)")
            return
        regions = [(self.plot, region)]
        for target, mapping in self.followers:
            try:
                regions.append((target, target.pixel_region(mapping(rect))))
            except RuntimeError:  # closed meanwhile
                continue
        self.stop()
        self.finished.emit(regions)

    def cancel(self) -> None:
        if self._active:
            self.stop()
            self.cancelled.emit()

    def stop(self) -> None:
        """Remove the cross and the rectangles; the mouse back to the images."""
        if not self._active:
            return
        self._active = False
        for target, items in self._items.items():
            try:
                for item in items:
                    target.plot.vb.removeItem(item)
            except RuntimeError:  # the window was closed
                pass
        try:
            if self._size_label.scene() is not None:
                self.plot.plot.vb.removeItem(self._size_label)
            self.plot.viewport().removeEventFilter(self)
            self.plot.viewport().unsetCursor()
        except RuntimeError:
            pass
        self._items = {}
        self._shortcut.setEnabled(False)
        self._shortcut.deleteLater()


def zoom_mapping(source_rect: QtCore.QRectF, source_unit: str, target_rect: QtCore.QRectF, target_unit: str):
    """How Multiple zoom (and Multiple profile) carries an area from one image to another: the same coordinates
    when both images have lengths in the same unit (the same nanometres from the frame's corner), else the same
    place relative to the frame (e.g. images in pixels)."""
    if source_unit == target_unit and source_unit != "px":
        return lambda rect: QtCore.QRectF(rect)

    def mapping(rect: QtCore.QRectF) -> QtCore.QRectF:
        sx = target_rect.width() / (source_rect.width() or 1.0)
        sy = target_rect.height() / (source_rect.height() or 1.0)
        return QtCore.QRectF(target_rect.left() + (rect.left() - source_rect.left()) * sx,
                             target_rect.top() + (rect.top() - source_rect.top()) * sy,
                             rect.width() * sx, rect.height() * sy)
    return mapping


# --------------------------------------------------------------------- profile
def _pen(colour: QtGui.QColor, width: float, dashed: bool = False) -> QtGui.QPen:
    pen = QtGui.QPen(colour, width, QtCore.Qt.PenStyle.DashLine if dashed else QtCore.Qt.PenStyle.SolidLine)
    pen.setCosmetic(True)
    return pen


DASH, GAP = 6.0, 4.0  # screen pixels: the dashes of the lines and boxes of Localize acquisition


def dash_pen(colour: QtGui.QColor, width: float, dash: float = DASH, gap: float = GAP) -> QtGui.QPen:
    """A dashed cosmetic pen whose dashes and gaps are ``dash`` and ``gap`` pixels long whatever its width (Qt counts
    them in widths of the pen): a dark line under a lighter one dashes with it, as its halo."""
    pen = QtGui.QPen(colour, width)
    pen.setCosmetic(True)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
    pen.setDashPattern([dash / width, gap / width])
    return pen


class ProfileSelection(QtCore.QObject):
    """Profile: click the start of a line on the image, then its end with the left or the right
    button (with **Shift** the line is horizontal or vertical, whichever is nearer); each line drawn is given
    to :attr:`drawn` and the next one can be drawn.  A blue cross follows the mouse and a line (``colour``:
    the active profile colour) joins the start to it.  Esc drops the line begun; Esc again or a right click
    without a line begun ends (:attr:`ended`).  ``followers`` (Multiple profile): other images, each with a
    function mapping a rectangle of this image (axis units) to its own (see :func:`zoom_mapping`): they show
    the same cross and lines, and get the same lines.  ``defer(position)``: True for a press (no line begun)
    that is for something else — the lines already drawn, which can be dragged and have their menu
    (:mod:`.profiles`).  While it is on, the mouse does not move the images (the wheel still zooms the view).
    The lines drawn are kept by :class:`.profiles.ProfileManager`."""

    drawn = QtCore.Signal(list)   # [(plot, start, end), ...] in each image's axis units, this image first
    ended = QtCore.Signal()
    hint = QtCore.Signal(str)

    def __init__(self, plot, followers=(), parent=None, colour: QtGui.QColor | tuple = (255, 255, 255), defer=None):
        super().__init__(parent)
        self.plot = plot
        self.followers = list(followers)  # [(plot, map_rect), ...]
        self.colour = QtGui.QColor(*colour) if isinstance(colour, (tuple, list)) else QtGui.QColor(colour)
        self.defer = defer
        self._deferred = False  # a press passed on: its release too
        self._start: QtCore.QPointF | None = None
        self._active = True
        self._items: dict = {}  # plot -> (vertical line, horizontal line, dark line, light dashes)
        for target in [plot] + [p for p, _ in self.followers]:
            self._items[target] = self._make_items(target)
        # Kept: the filter compares with it without asking the plot (which may be deleted first when the program
        # closes while the tool is on).
        self._viewport = plot.viewport()
        self._viewport.installEventFilter(self)
        self._viewport.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self._shortcut = QtGui.QShortcut(QtGui.QKeySequence("Escape"), plot.window())
        self._shortcut.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        self._shortcut.activated.connect(self.escape)

    def _make_items(self, target):
        box = target.plot.vb
        items = []
        for angle in (90, 0):
            line = pg.InfiniteLine(angle=angle, movable=False, pen=_pen(ZOOM_CROSS_COLOUR, 1))
            items.append(line)
        items += [pg.PlotCurveItem(pen=_pen(QtGui.QColor(0, 0, 0), 2.6)),
                  pg.PlotCurveItem(pen=_pen(self.colour, 1.4, dashed=True))]
        for item in items:
            item.setZValue(25)
            item.hide()
            box.addItem(item, ignoreBounds=True)
        return tuple(items)

    # -- geometry --------------------------------------------------------------
    def _view_point(self, event) -> QtCore.QPointF | None:
        scene = self.plot.mapToScene(event.position().toPoint())
        box = self.plot.plot.vb
        return box.mapSceneToView(scene) if box.sceneBoundingRect().contains(scene) else None

    def _mapped(self, target, point: QtCore.QPointF) -> QtCore.QPointF:
        if target is self.plot:
            return QtCore.QPointF(point)
        mapping = next(mapping for p, mapping in self.followers if p is target)
        return mapping(QtCore.QRectF(point, point)).topLeft()

    def constrained(self, point: QtCore.QPointF) -> QtCore.QPointF:
        """Shift: the end of the line moved so that the line is horizontal or vertical (the nearer one, as seen
        on the screen)."""
        width, height = self.plot.plot.vb.viewPixelSize()  # axis units per screen pixel
        dx = (point.x() - self._start.x()) / (width or 1.0)
        dy = (point.y() - self._start.y()) / (height or 1.0)
        if abs(dx) >= abs(dy):
            return QtCore.QPointF(point.x(), self._start.y())
        return QtCore.QPointF(self._start.x(), point.y())

    def _show(self, point: QtCore.QPointF | None) -> None:
        """The cross at ``point`` and the line from the start to it, on every image."""
        for target, (vertical, horizontal, dark, light) in self._items.items():
            try:
                if point is None:
                    vertical.hide()
                    horizontal.hide()
                else:
                    at = self._mapped(target, point)
                    vertical.setValue(at.x())
                    horizontal.setValue(at.y())
                    vertical.show()
                    horizontal.show()
                for item in (dark, light):
                    if self._start is None or point is None:
                        item.hide()
                    else:
                        a, b = self._mapped(target, self._start), self._mapped(target, point)
                        item.setData([a.x(), b.x()], [a.y(), b.y()])
                        item.show()
            except RuntimeError:  # a follower was closed
                continue

    # -- mouse -----------------------------------------------------------------
    @staticmethod
    def _shift(event) -> bool:
        return bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)

    def eventFilter(self, watched, event) -> bool:
        if not self._active or watched is not self._viewport:
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseMove:
            point = self._view_point(event)
            if point is not None and self._start is not None and self._shift(event):
                point = self.constrained(point)
            self._show(point)
            return False  # the read-out line still follows the mouse
        if kind == QtCore.QEvent.Type.Leave:
            self._show(None)
            return False
        if kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonDblClick) \
                and self._start is None and self.defer is not None and self.defer(event.position()):
            self._deferred = True  # e.g. a point of a line already drawn, to drag
            return False
        if kind == QtCore.QEvent.Type.MouseButtonRelease and self._deferred:
            self._deferred = False
            return False
        if kind == QtCore.QEvent.Type.MouseButtonPress:
            point = self._view_point(event)
            if event.button() == QtCore.Qt.MouseButton.RightButton:
                if self._start is not None and point is not None:  # the end of the line (its last point)
                    self.click(point, self._shift(event))
                else:
                    self.end()
            elif event.button() == QtCore.Qt.MouseButton.LeftButton and point is not None:
                self.click(point, self._shift(event))
            return True  # the image does not move
        if kind in (QtCore.QEvent.Type.MouseButtonRelease, QtCore.QEvent.Type.MouseButtonDblClick,
                    QtCore.QEvent.Type.ContextMenu):
            return True  # no pyqtgraph menu, no automatic range
        return False

    def click(self, point: QtCore.QPointF, shift: bool = False) -> None:
        """A left click at ``point`` (axis units): the start of a line, or its end (``shift``: horizontal or
        vertical)."""
        if self._start is None:
            self._start = QtCore.QPointF(point)
            self._show(point)
            self.hint.emit("Profile: click the end of the line (Shift: horizontal or vertical; Esc: drop it)")
            return
        end = self.constrained(point) if shift else QtCore.QPointF(point)
        (r0, c0), (r1, c1) = self.plot.pixel_coordinates(self._start), self.plot.pixel_coordinates(end)
        if math.hypot(r1 - r0, c1 - c0) < 1.0:
            self.hint.emit("Profile: click the end of the line at least one pixel away from its start "
                           "(Esc: drop the line)")
            return
        start, self._start = self._start, None  # (the next line can be begun while this one is handled)
        self._show(end)
        lines = [(self.plot, start, end)]
        for target, _mapping in self.followers:
            try:
                lines.append((target, self._mapped(target, start), self._mapped(target, end)))
            except RuntimeError:  # closed meanwhile
                continue
        self.drawn.emit(lines)

    def pending(self) -> bool:
        """A line begun (its start clicked, not its end)."""
        return self._active and self._start is not None

    # -- end -----------------------------------------------------------------
    def escape(self) -> None:
        """Esc: drop the line begun; without one, end."""
        if not self._active:
            return
        if self._start is not None:
            self._start = None
            self._show(None)
            self.hint.emit("Profile: line dropped — click its start again (Esc again or a right click ends)")
        else:
            self.end()

    def end(self) -> None:
        if self._active:
            self.stop()
            self.ended.emit()

    def stop(self) -> None:
        """Remove the cross and the line being drawn; the mouse back to the images (the lines drawn stay)."""
        if not self._active:
            return
        self._active = False
        for target, items in self._items.items():
            try:
                for item in items:
                    target.plot.vb.removeItem(item)
            except RuntimeError:  # the window was closed
                pass
        try:
            self._viewport.removeEventFilter(self)
            self._viewport.unsetCursor()
        except RuntimeError:
            pass
        self._items = {}
        try:
            self._shortcut.setEnabled(False)
            self._shortcut.deleteLater()
        except RuntimeError:  # (deleted with the main window)
            pass


class DerivativeAdvancedDialog(QtWidgets.QDialog):
    """Derivative advanced: Interval Width, Model and Direction of the derivative (``directions``: other names of
    the directions, e.g. a gate map's "X: Bias" and "Y: Gate")."""

    def __init__(self, interval: str = "auto", percent: float = 7.0, points: int = 36, model: str = "linear",
                 direction: str = "x", parent=None, directions: dict[str, str] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Derivative Advanced")

        box = QtWidgets.QGroupBox("Interval Width")
        grid = QtWidgets.QGridLayout(box)
        self.radio_auto = QtWidgets.QRadioButton("Auto")
        self.radio_percent = QtWidgets.QRadioButton("%")
        self.radio_points = QtWidgets.QRadioButton("Points")
        self.spin_percent = QtWidgets.QDoubleSpinBox()
        self.spin_percent.setRange(0.1, 100.0)
        self.spin_percent.setDecimals(1)
        self.spin_percent.setSuffix(" %")
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(3, 100_000)
        self.radio_auto.setToolTip("The neighbouring pixels (3 points): the conventional derivative")
        for widget in (self.radio_percent, self.spin_percent):
            widget.setToolTip("Interval: this share of the image's width (X) or height (Y)")
        for widget in (self.radio_points, self.spin_points):
            widget.setToolTip("Interval: this number of pixels (an even number gets one more pixel)")
        grid.addWidget(self.radio_auto, 0, 0)
        grid.addWidget(self.radio_percent, 1, 0)
        grid.addWidget(self.spin_percent, 1, 1)
        grid.addWidget(self.radio_points, 2, 0)
        grid.addWidget(self.spin_points, 2, 1)
        grid.setColumnStretch(0, 1)

        model_box = QtWidgets.QGroupBox("Model")
        model_layout = QtWidgets.QVBoxLayout(model_box)
        self.model_radios: dict[str, QtWidgets.QRadioButton] = {}
        for key, (label, tip) in DERIVATIVE_MODELS.items():
            radio = QtWidgets.QRadioButton(label)
            radio.setToolTip(tip)
            radio.toggled.connect(self._update)
            model_layout.addWidget(radio)
            self.model_radios[key] = radio
        self.model_help = QtWidgets.QLabel()
        self.model_help.setWordWrap(True)
        self.model_help.setStyleSheet("color: #555;")
        model_layout.addWidget(self.model_help)

        direction_box = QtWidgets.QGroupBox("Direction")
        direction_layout = QtWidgets.QHBoxLayout(direction_box)
        self.direction_radios: dict[str, QtWidgets.QRadioButton] = {}
        for key, label in DERIVATIVE_DIRECTIONS.items():
            radio = QtWidgets.QRadioButton((directions or {}).get(key, label))
            radio.setToolTip("d/dx: left to right" if key == "x" else "d/dy: bottom to top")
            direction_layout.addWidget(radio)
            self.direction_radios[key] = radio

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(box)
        layout.addWidget(model_box)
        layout.addWidget(direction_box)
        layout.addWidget(buttons)

        for radio in (self.radio_auto, self.radio_percent, self.radio_points):
            radio.toggled.connect(self._update)
        self.spin_percent.setValue(percent)
        self.spin_points.setValue(points)
        {"percent": self.radio_percent, "points": self.radio_points}.get(interval, self.radio_auto).setChecked(True)
        self.model_radios.get(model, self.model_radios["linear"]).setChecked(True)
        self.direction_radios.get(direction, self.direction_radios["x"]).setChecked(True)
        self.setMinimumWidth(380)
        self._update()

    def _update(self, *_args) -> None:
        self.spin_percent.setEnabled(self.radio_percent.isChecked())
        self.spin_points.setEnabled(self.radio_points.isChecked())
        self.model_help.setText(DERIVATIVE_MODELS[self.model()][1])

    def interval(self) -> str:
        return "percent" if self.radio_percent.isChecked() else "points" if self.radio_points.isChecked() else "auto"

    def model(self) -> str:
        return next((key for key, radio in self.model_radios.items() if radio.isChecked()), "linear")

    def direction(self) -> str:
        return next((key for key, radio in self.direction_radios.items() if radio.isChecked()), "x")

    def step(self) -> dict:
        """The history step chosen (see :func:`~yispm.processing.derivative_advanced`)."""
        interval = self.interval()
        value = {"percent": self.spin_percent.value(), "points": self.spin_points.value()}.get(interval, 0)
        return {"step": DERIVATIVE_ADVANCED, "interval": interval, "value": value, "model": self.model(),
                "direction": self.direction()}


# ----------------------------------------------------------------------- flatten
class ImagePreview(QtWidgets.QWidget):
    """A small picture of an image (row 0 at the top) in the window's colours, with optional
    white pixels (e.g. the substrate of Flatten plus) and rectangles (discarded regions).
    With :meth:`start_drawing`, one rectangle can be drawn with the mouse (left button).

    Its proportions: those of the image's window — :attr:`pixel_aspect`, the width ÷ height of one data point as
    the window shows it (:func:`set_pixel_aspect`), e.g. 0.5 for 512 points × 256 lines over a square frame."""

    region_drawn = QtCore.Signal(list)   # [row0, row1, col0, col1], ends excluded
    region_clicked = QtCore.Signal(int)  # index of the rectangle clicked (-1: none)

    def __init__(self, size: int = 260, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._image = QtGui.QImage()
        self._shape = (0, 0)
        self.pixel_aspect = 1.0  # width ÷ height of one data point (1: square)
        self.side_margin = 1  # room left free beside the image, left and right (pixels)
        self.regions: list[list[int]] = []
        self.show_regions = True
        self.selected = -1
        self._drawing = False
        self._start: tuple[float, float] | None = None
        self._current: list[int] | None = None
        self._shrunk: tuple | None = None  # ((picture's cache key, width, height), the picture averaged down)

    def set_data(self, z: np.ndarray, lut: np.ndarray, white: np.ndarray | None = None,
                 levels: tuple[float, float] | None = None) -> None:
        """Show ``z`` in the colours ``lut`` over ``levels`` (default: its lowest to highest value)."""
        z = np.asarray(z, dtype=float)
        lo, hi = data_levels(z) if levels is None else levels
        scaled = np.clip((z - lo) / ((hi - lo) or 1.0), 0.0, 1.0)
        rgb = lut[(np.nan_to_num(scaled) * (len(lut) - 1)).astype(np.intp)][..., :3].astype(np.uint8)
        rgb[~np.isfinite(z)] = (225, 225, 225)
        if white is not None:
            rgb[np.asarray(white, dtype=bool)] = (255, 255, 255)
        rows, cols = z.shape
        self._shape = (rows, cols)
        pixels = np.ascontiguousarray(rgb).tobytes()  # kept alive until the QImage is copied
        self._image = QtGui.QImage(pixels, cols, rows, 3 * cols, QtGui.QImage.Format.Format_RGB888).copy()
        self.update()

    def set_pixel_aspect(self, aspect: float) -> None:
        """The width ÷ height of one data point (1: square; not a number above 0: square)."""
        self.pixel_aspect = float(aspect) if np.isfinite(aspect) and aspect > 0 else 1.0
        self.update()

    def _frame(self) -> QtCore.QRectF:
        """Where the image is drawn (its proportions kept — :attr:`pixel_aspect` —, centred)."""
        rows, cols = self._shape
        if not rows or not cols:
            return QtCore.QRectF(self.rect())
        wide = cols * self.pixel_aspect  # (the width in heights of a data point)
        scale = min((self.width() - 2 * self.side_margin) / wide, (self.height() - 2) / rows)
        width, height = wide * scale, rows * scale
        return QtCore.QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def _pixel(self, pos: QtCore.QPointF) -> tuple[float, float]:
        frame = self._frame()
        rows, cols = self._shape
        return ((pos.y() - frame.top()) / frame.height() * rows, (pos.x() - frame.left()) / frame.width() * cols)

    def _rect(self, region: list[int]) -> QtCore.QRectF:
        frame = self._frame()
        rows, cols = self._shape
        row0, row1, col0, col1 = region
        return QtCore.QRectF(frame.left() + col0 * frame.width() / cols, frame.top() + row0 * frame.height() / rows,
                             (col1 - col0) * frame.width() / cols, (row1 - row0) * frame.height() / rows)

    def _on_screen(self, frame: QtCore.QRectF) -> QtGui.QImage:
        """The picture to draw in ``frame``: with more points than the screen pixels ``frame`` covers, first averaged
        down to them (Qt's smooth scaling), as the image windows do (:class:`.data_windows._InterpolatedImageItem`).
        The painter's own scaling keeps only every n-th line — 856 lines in 330 pixels: one in 2.6 — and a single bad
        line, a spike, then vanished from the picture though the image's window shows it (user's report)."""
        image = self._image
        ratio = self.devicePixelRatioF()
        size = (min(image.width(), max(1, round(frame.width() * ratio))),
                min(image.height(), max(1, round(frame.height() * ratio))))
        if size == (image.width(), image.height()):  # (as many pixels as points, or more: sharp blocks)
            return image
        key = (image.cacheKey(), *size)
        if self._shrunk is None or self._shrunk[0] != key:
            self._shrunk = (key, image.scaled(*size, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                              QtCore.Qt.TransformationMode.SmoothTransformation))
        return self._shrunk[1]

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor(245, 245, 245))
        frame = self._frame()
        if not self._image.isNull():
            painter.drawImage(frame, self._on_screen(frame))
        painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1))
        painter.drawRect(frame.adjusted(-0.5, -0.5, 0.5, 0.5))
        if self.show_regions:
            for k, region in enumerate(self.regions):
                pen = QtGui.QPen(QtGui.QColor(255, 220, 0) if k == self.selected else QtGui.QColor(0, 200, 0), 1.6)
                painter.setPen(pen)
                painter.drawRect(self._rect(region))
        if self._current is not None:
            painter.setPen(QtGui.QPen(QtGui.QColor(0, 200, 0), 1.4, QtCore.Qt.PenStyle.DashLine))
            painter.drawRect(self._rect(self._current))

    def start_drawing(self) -> None:
        """The next rectangle drawn with the left mouse button becomes a region (:attr:`region_drawn`)."""
        self._drawing = True
        self.setCursor(QtCore.Qt.CursorShape.CrossCursor)

    def _region(self, a: tuple[float, float], b: tuple[float, float]) -> list[int]:
        rows, cols = self._shape
        row0, row1 = sorted((a[0], b[0]))
        col0, col1 = sorted((a[1], b[1]))
        return [int(max(0, np.floor(row0))), int(min(rows, np.ceil(row1))),
                int(max(0, np.floor(col0))), int(min(cols, np.ceil(col1)))]

    def mousePressEvent(self, event) -> None:  # noqa: N802
        point = self._pixel(event.position())
        if self._drawing and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._start = point
            self._current = self._region(point, point)
        elif event.button() == QtCore.Qt.MouseButton.LeftButton:
            row, col = point
            hit = next((k for k in range(len(self.regions) - 1, -1, -1)
                        if self.regions[k][0] <= row < self.regions[k][1] and self.regions[k][2] <= col < self.regions[k][3]),
                       -1)
            self.region_clicked.emit(hit)
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._start is not None:
            self._current = self._region(self._start, self._pixel(event.position()))
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._start is None or event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        region = self._region(self._start, self._pixel(event.position()))
        self._start, self._current, self._drawing = None, None, False
        self.unsetCursor()
        if region[1] > region[0] and region[3] > region[2]:
            self.region_drawn.emit(region)
        self.update()


def set_pixel_aspect(widget: QtWidgets.QWidget, aspect: float) -> None:
    """Every :class:`ImagePreview` of ``widget`` (a tool's window) in the proportions of the image's data points:
    ``aspect``, the width ÷ height of one of them as the image's window shows it (:meth:`.ImagePlot.pixel_aspect`) —
    the pictures look like the image, also when its pixels are not square."""
    for preview in widget.findChildren(ImagePreview):
        preview.set_pixel_aspect(aspect)


_SUBTRACT_TIPS = {
    "offset": "Subtract the average of each line",
    "line": "Subtract the straight line fitted to each line",
    "parabola": "Subtract the parabola fitted to each line",
    "median": "Subtract the median of each line: adsorbates, islands and spikes on a line (less than half of it) "
              "do not move it",
    "median_difference": "Match each line to the one before: moved by the median of its differences to it, pixel by "
                         "pixel (the first line kept) — steps and features that go on from line to line do not move "
                         "the lines",
    "trimmed_mean": "Subtract the mean of each line without its highest and lowest values (Trim: the % left out at "
                    "each end)",
}
_SUBTRACT_NAMES = {"median_difference": "Median of differences", "trimmed_mean": "Trimmed mean"}


def _subtract_box(title: str, choice: str,
                  robust: bool = False) -> tuple[QtWidgets.QGroupBox, dict[str, QtWidgets.QRadioButton]]:
    """The radio buttons of what is subtracted from each line: the fits, and with ``robust`` the robust line
    corrections (a second row)."""
    box = QtWidgets.QGroupBox(title)
    layout = QtWidgets.QGridLayout(box)
    radios = {}
    keys = [*FLATTEN_SUBTRACT, *(FLATTEN_ROBUST if robust else ())]
    for k, key in enumerate(keys):
        radio = QtWidgets.QRadioButton(_SUBTRACT_NAMES.get(key, key.capitalize()))
        radio.setToolTip(_SUBTRACT_TIPS[key])
        layout.addWidget(radio, k // 3, k % 3)
        radios[key] = radio
    radios.get(choice, radios["offset"]).setChecked(True)
    return box, radios


def _checked(radios: dict[str, QtWidgets.QRadioButton]) -> str:
    return next((key for key, radio in radios.items() if radio.isChecked()), next(iter(radios)))


def _previews(left: ImagePreview, right: ImagePreview) -> QtWidgets.QWidget:
    widget = QtWidgets.QWidget()
    grid = QtWidgets.QGridLayout(widget)
    grid.setContentsMargins(0, 0, 0, 0)
    for column, (title, preview) in enumerate((("Actual", left), ("Filtered", right))):
        label = QtWidgets.QLabel(title)
        label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        grid.addWidget(label, 0, column)
        grid.addWidget(preview, 1, column)
    return widget


class FlattenDialog(QtWidgets.QDialog):
    """Flatten filter: *Simple Flatten* (from each line or column, its average, the straight
    line or the parabola fitted to it — or a robust offset: its median, the median of its differences to the line
    before, its trimmed mean) and *Flatten plus* (the fits to the substrate only:
    the lowest pixels of the image, outside regions drawn on the left picture).  The pictures show
    the image before ("Actual") and after ("Filtered").  OK applies the flatten to the window,
    *Create window* opens the result in a new window.  ``robust``: the pictures without the most extreme values
    (as the maps of grids)."""

    SIMPLE, PLUS = range(2)
    OLD_PLUS = 3  # the tab of Flatten plus when two (disabled) tabs stood before it: remembered by older versions

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, parent=None, tab: int = 0,
                 subtract: str = "offset", direction: str = "rows", plus_subtract: str = "offset",
                 substrate: float = FLATTEN_PLUS_SUBSTRATE, robust: bool = False, trim: float = FLATTEN_TRIM):
        super().__init__(parent)
        self.setWindowTitle("Flatten filter")
        self._trim = float(trim)
        self.data = np.asarray(data, dtype=float)
        self.lut = lookup_table(colormap, reverse=reverse)
        self.robust = robust
        self.create_window = False
        self.substrate_mask: np.ndarray | None = None

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._simple_tab(subtract, direction), "Simple Flatten")
        self.tabs.addTab(self._plus_tab(plus_subtract, substrate), "Flatten plus")
        tab = self.PLUS if tab == self.OLD_PLUS else tab
        self.tabs.setCurrentIndex(tab if tab in (self.SIMPLE, self.PLUS) else self.SIMPLE)
        self.tabs.currentChanged.connect(self._tab_changed)

        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the filtered image in a new window (this window is not changed)")
        self.btn_create.clicked.connect(self._create)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setToolTip(
            "Apply the flatten to the image of the window (Undo: Ctrl+Z)")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        bottom = QtWidgets.QHBoxLayout()
        bottom.addWidget(self.btn_create)
        bottom.addStretch(1)
        bottom.addWidget(buttons)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(bottom)

        self._plus_timer = QtCore.QTimer(self, singleShot=True, interval=400)  # after the last change
        self._plus_timer.timeout.connect(self.apply_plus)
        self._update_simple()
        self._plus_stale = True
        if self.tabs.currentIndex() == self.PLUS:
            self.apply_plus()
        else:
            self._show_plus_actual()

    # -- Simple Flatten ----------------------------------------------------------
    def _simple_tab(self, subtract: str, direction: str) -> QtWidgets.QWidget:
        tab = QtWidgets.QWidget()
        subtract_box, self.simple_subtract = _subtract_box("Subtract Type", subtract, robust=True)
        self.spin_trim = QtWidgets.QDoubleSpinBox()
        self.spin_trim.setRange(0.0, 49.0)
        self.spin_trim.setDecimals(0)
        self.spin_trim.setSuffix(" %")
        self.spin_trim.setValue(self._trim)
        self.spin_trim.setToolTip("Trimmed mean: the % of each line's values left out at each end (the highest and "
                                  "the lowest)")
        trim_row = QtWidgets.QHBoxLayout()
        trim_row.addWidget(QtWidgets.QLabel("Trim:"))
        trim_row.addWidget(self.spin_trim)
        trim_row.addStretch(1)
        subtract_box.layout().addLayout(trim_row, 2, 2)
        direction_box = QtWidgets.QGroupBox("Direction")
        row = QtWidgets.QHBoxLayout(direction_box)
        self.radio_rows = QtWidgets.QRadioButton("Rows")
        self.radio_rows.setToolTip("Each scan line (horizontal)")
        self.radio_columns = QtWidgets.QRadioButton("Columns")
        self.radio_columns.setToolTip("Each column (vertical)")
        row.addWidget(self.radio_rows)
        row.addWidget(self.radio_columns)
        (self.radio_columns if direction == "columns" else self.radio_rows).setChecked(True)
        self.simple_actual, self.simple_filtered = ImagePreview(), ImagePreview()
        top = QtWidgets.QHBoxLayout()
        top.addWidget(subtract_box)
        top.addWidget(direction_box)
        layout = QtWidgets.QVBoxLayout(tab)
        layout.addLayout(top)
        layout.addWidget(_previews(self.simple_actual, self.simple_filtered))
        layout.addStretch(1)
        for radio in (*self.simple_subtract.values(), self.radio_rows, self.radio_columns):
            radio.toggled.connect(self._update_simple)
        self.spin_trim.valueChanged.connect(self._update_simple)
        return tab

    def _picture(self, preview: ImagePreview, z: np.ndarray, white: np.ndarray | None = None) -> None:
        preview.set_data(z, self.lut, white, levels=robust_levels(z) if self.robust else None)

    def _update_simple(self, *_args) -> None:
        subtract = _checked(self.simple_subtract)
        self.spin_trim.setEnabled(subtract == "trimmed_mean")
        self._picture(self.simple_actual, self.data)
        self._picture(self.simple_filtered, flatten_simple(self.data, subtract, self.direction(),
                                                           self.spin_trim.value()))

    def direction(self) -> str:
        return "columns" if self.radio_columns.isChecked() else "rows"

    # -- Flatten plus --------------------------------------------------------------
    def _plus_tab(self, subtract: str, substrate: float) -> QtWidgets.QWidget:
        tab = QtWidgets.QWidget()
        subtract_box, self.plus_subtract = _subtract_box("Subtract Type", subtract)
        left_box = QtWidgets.QGroupBox("Left pane image")
        row = QtWidgets.QHBoxLayout(left_box)
        self.radio_unfiltered = QtWidgets.QRadioButton("Unfiltered")
        self.radio_substrate = QtWidgets.QRadioButton("Calculated substrate")
        self.radio_substrate.setToolTip("The pixels taken as the substrate, in white")
        row.addWidget(self.radio_unfiltered)
        row.addWidget(self.radio_substrate)
        self.radio_unfiltered.setChecked(True)
        self.plus_actual, self.plus_filtered = ImagePreview(), ImagePreview()
        self.plus_filtered.show_regions = False

        regions_box = QtWidgets.QGroupBox("Discarding Regions Options")
        regions_layout = QtWidgets.QGridLayout(regions_box)
        self.chk_mark = QtWidgets.QCheckBox("Mark regions in filtered image")
        self.btn_new_region = QtWidgets.QPushButton("New region")
        self.btn_new_region.setToolTip("Then drag a rectangle on the left picture with the mouse: a zone left out "
                                       "of the fit (e.g. an island)")
        self.btn_remove_region = QtWidgets.QPushButton("Remove region")
        self.btn_remove_region.setToolTip("Remove the region selected (click it on the left picture), or the last one")
        self.btn_remove_all = QtWidgets.QPushButton("Remove all regions")
        regions_layout.addWidget(self.chk_mark, 0, 0, 1, 3)
        regions_layout.addWidget(self.btn_new_region, 1, 0)
        regions_layout.addWidget(self.btn_remove_region, 1, 1)
        regions_layout.addWidget(self.btn_remove_all, 1, 2)

        substrate_box = QtWidgets.QWidget()
        substrate_layout = QtWidgets.QGridLayout(substrate_box)
        substrate_layout.setContentsMargins(0, 0, 0, 0)
        self.spin_substrate = QtWidgets.QDoubleSpinBox()
        self.spin_substrate.setRange(1.0, 100.0)
        self.spin_substrate.setDecimals(0)
        self.spin_substrate.setValue(substrate)
        self.spin_substrate.setToolTip("Estimated substrate area, in % of the image: the lowest pixels, used for "
                                       "the fit of each line (100 %: every pixel outside the regions)")
        self.slider_substrate = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider_substrate.setRange(1, 100)
        self.slider_substrate.setValue(round(substrate))
        self.btn_apply_plus = QtWidgets.QPushButton("Apply Flatten Plus")
        self.btn_apply_plus.setToolTip("Find the substrate and flatten (the previews also follow each change)")
        substrate_layout.addWidget(QtWidgets.QLabel("Substrate area (%):"), 0, 0)
        substrate_layout.addWidget(self.spin_substrate, 0, 1)
        substrate_layout.addWidget(self.slider_substrate, 1, 0, 1, 2)
        substrate_layout.addWidget(self.btn_apply_plus, 2, 0, 1, 2)

        self.plus_message = QtWidgets.QLabel()  # e.g. regions covering the whole image
        self.plus_message.setStyleSheet("color: #b00020;")
        self.plus_message.setWordWrap(True)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(subtract_box)
        top.addWidget(left_box)
        bottom = QtWidgets.QHBoxLayout()
        bottom.addWidget(regions_box, 1)
        bottom.addWidget(substrate_box)
        # The article Flatten plus is adapted from (user's wish: shown faintly at the bottom of its tab, as a watermark)
        reference = FLATTEN_PLUS_REFERENCE.replace(f"DOI: {FLATTEN_PLUS_DOI}", "")
        self.plus_credit = QtWidgets.QLabel(
            f"<i>{html.escape(language.tr('Adapted from'))}: {html.escape(reference)}DOI: "
            f"<a href='https://doi.org/{FLATTEN_PLUS_DOI}'>{FLATTEN_PLUS_DOI}</a></i>")
        self.plus_credit.setWordWrap(True)
        self.plus_credit.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.plus_credit.setOpenExternalLinks(True)
        self.plus_credit.setForegroundRole(QtGui.QPalette.ColorRole.PlaceholderText)  # (faint, in every theme)
        font = self.plus_credit.font()
        font.setPointSizeF(max(font.pointSizeF() - 1.0, 7.0))
        self.plus_credit.setFont(font)
        self.plus_credit.setToolTip("Flatten plus is adapted from this article (click the DOI to open it)")
        layout = QtWidgets.QVBoxLayout(tab)
        layout.addLayout(top)
        layout.addWidget(_previews(self.plus_actual, self.plus_filtered))
        layout.addWidget(self.plus_message)
        layout.addLayout(bottom)
        layout.addWidget(self.plus_credit)

        for radio in self.plus_subtract.values():
            radio.toggled.connect(self._plus_changed)
        self.radio_substrate.toggled.connect(self._show_plus_actual)
        self.chk_mark.toggled.connect(self._mark_regions)
        self.btn_new_region.clicked.connect(self.plus_actual.start_drawing)
        self.btn_remove_region.clicked.connect(self.remove_region)
        self.btn_remove_all.clicked.connect(self.remove_all_regions)
        self.plus_actual.region_drawn.connect(self.add_region)
        self.plus_actual.region_clicked.connect(self._select_region)
        self.spin_substrate.valueChanged.connect(lambda value: self.slider_substrate.setValue(round(value)))
        self.slider_substrate.valueChanged.connect(lambda value: self.spin_substrate.setValue(value))
        self.spin_substrate.valueChanged.connect(self._plus_changed)
        self.btn_apply_plus.clicked.connect(self.apply_plus)
        return tab

    @property
    def regions(self) -> list[list[int]]:
        return self.plus_actual.regions

    def add_region(self, region: list[int]) -> None:
        self.plus_actual.regions.append(list(region))
        self._regions_changed()

    def remove_region(self) -> None:
        if self.regions:
            index = self.plus_actual.selected if 0 <= self.plus_actual.selected < len(self.regions) else -1
            self.regions.pop(index)
            self.plus_actual.selected = -1
            self._regions_changed()

    def remove_all_regions(self) -> None:
        self.regions.clear()
        self.plus_actual.selected = -1
        self._regions_changed()

    def _select_region(self, index: int) -> None:
        self.plus_actual.selected = index
        self.plus_actual.update()

    def _regions_changed(self) -> None:
        self.plus_filtered.regions = self.regions
        self.plus_actual.update()
        self.plus_filtered.update()
        self._plus_changed()

    def _mark_regions(self, shown: bool) -> None:
        self.plus_filtered.regions = self.regions
        self.plus_filtered.show_regions = shown
        self.plus_filtered.update()

    def _plus_changed(self, *_args) -> None:
        self._plus_stale = True
        self._plus_timer.start()

    def _show_plus_actual(self, *_args) -> None:
        white = self.substrate_mask if self.radio_substrate.isChecked() else None
        self._picture(self.plus_actual, self.data, white)

    def apply_plus(self) -> None:
        """Find the substrate and show the image flattened with it (Apply Flatten Plus)."""
        self._plus_timer.stop()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            flat, self.substrate_mask = flatten_plus_substrate(self.data, _checked(self.plus_subtract),
                                                               self.spin_substrate.value(), self.regions)
        except ValueError as exc:  # shown in the window: no message box (this also runs from a timer)
            self.plus_message.setText(str(exc))
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.plus_message.clear()
        self._plus_stale = False
        self._picture(self.plus_filtered, flat)
        self._show_plus_actual()

    def done(self, result: int) -> None:
        self._plus_timer.stop()  # no preview after the window is closed
        super().done(result)

    def _tab_changed(self, index: int) -> None:
        if index == self.PLUS and self._plus_stale:
            self.apply_plus()

    # -- result --------------------------------------------------------------------
    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def choices(self) -> dict:
        """The settings to offer again next time (the regions belong to this image: not kept; the substrate area:
        60 % every time, user's wish)."""
        return {"tab": self.tabs.currentIndex(), "subtract": _checked(self.simple_subtract),
                "direction": self.direction(), "plus_subtract": _checked(self.plus_subtract),
                "trim": float(self.spin_trim.value())}

    def step(self) -> str | dict:
        """The history step chosen: "flatten" (Offset, Rows), or a step with settings."""
        if self.tabs.currentIndex() == self.PLUS:
            return {"step": FLATTEN_PLUS, "subtract": _checked(self.plus_subtract),
                    "substrate": float(self.spin_substrate.value()), "regions": [list(r) for r in self.regions]}
        subtract, direction = _checked(self.simple_subtract), self.direction()
        if (subtract, direction) == ("offset", "rows"):
            return "flatten"
        step = {"step": FLATTEN_SIMPLE, "subtract": subtract, "direction": direction}
        if subtract == "trimmed_mean":
            step["trim"] = float(self.spin_trim.value())
        return step


# ---------------------------------------------------------------------- equalize
class HeightHistogram(QtWidgets.QWidget):
    """Height distribution chart: green bars, the number of pixels at each
    height (left: lowest).  Two vertical lines mark the range of heights: the **left** mouse button
    moves the left line (start), the **right** button the right line (end) — click or drag."""

    range_changed = QtCore.Signal(float, float)  # (start, end), in the units of the heights
    BINS = 100

    def __init__(self, values: np.ndarray, parent=None, robust: bool = False):
        """``robust``: the chart without the most extreme heights (as the maps of grids: a few spikes would put every
        other pixel in one bar); those beyond it count in its end bars."""
        super().__init__(parent)
        values = np.asarray(values, dtype=float)
        values = values[np.isfinite(values)]
        lo, hi = (float(values.min()), float(values.max())) if values.size else (0.0, 1.0)
        if robust and values.size:
            lo, hi = robust_levels(values)
            values = np.clip(values, lo, hi)
        if hi <= lo:
            lo, hi = lo - 0.5, hi + 0.5
        self.minimum, self.maximum = lo, hi
        self.counts, _edges = np.histogram(values, bins=self.BINS, range=(lo, hi))
        self.start, self.end = lo, hi
        self.active = False  # False: the default equalize (grey lines)
        self._button = None
        self.setMinimumSize(320, 210)
        self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self.setToolTip("Left click: start of the range (left line)\nRight click: end of the range (right line)\n"
                        "Heights below the start become the start, above the end become the end")

    def _plot(self) -> QtCore.QRectF:
        return QtCore.QRectF(self.rect()).adjusted(3, 6, -3, -3)

    def value_at(self, x: float) -> float:
        plot = self._plot()
        fraction = min(max((x - plot.left()) / plot.width(), 0.0), 1.0)
        return self.minimum + fraction * (self.maximum - self.minimum)

    def x_of(self, value: float) -> float:
        plot = self._plot()
        return plot.left() + (value - self.minimum) / (self.maximum - self.minimum) * plot.width()

    def set_range(self, start: float, end: float, active: bool = True) -> None:
        self.start = min(max(float(start), self.minimum), self.maximum)
        self.end = min(max(float(end), self.minimum), self.maximum)
        self.active = active
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor("white"))
        plot = self._plot()
        top = max(int(self.counts.max()), 1)
        width = plot.width() / self.BINS
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 110, 0), 0.6))
        painter.setBrush(QtGui.QColor(0, 190, 0))
        for k, count in enumerate(self.counts):
            if count:
                height = count / top * plot.height()
                painter.drawRect(QtCore.QRectF(plot.left() + k * width, plot.bottom() - height, width, height))
        low, high = sorted((self.start, self.end))  # the clipped heights, shaded
        shade = QtGui.QColor(0, 0, 0, 28)
        painter.fillRect(QtCore.QRectF(plot.left(), plot.top(), self.x_of(low) - plot.left(), plot.height()), shade)
        painter.fillRect(QtCore.QRectF(self.x_of(high), plot.top(), plot.right() - self.x_of(high), plot.height()),
                         shade)
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0) if self.active else QtGui.QColor(150, 150, 150), 1.5))
        for value in (self.start, self.end):
            x = self.x_of(value)
            painter.drawLine(QtCore.QPointF(x, plot.top()), QtCore.QPointF(x, plot.bottom()))
        painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), 1))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawRect(plot)

    def _move_line(self, x: float) -> None:
        value = self.value_at(x)
        if self._button == QtCore.Qt.MouseButton.LeftButton:
            self.set_range(value, self.end)
        else:
            self.set_range(self.start, value)
        self.range_changed.emit(self.start, self.end)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() in (QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.RightButton):
            self._button = event.button()
            self._move_line(event.position().x())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._button is not None:
            self._move_line(event.position().x())

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._button = None


class EqualizeDialog(QtWidgets.QDialog):
    """Equalize: the picture of the image as it is ("Actual image") and equalized, and its
    height distribution.  It opens with the **default equalize** (as the data browser's option):
    the heights clipped to their mean ± 2.25 standard deviations, the lines of the chart there.
    Moving the lines (left mouse button: start, right: end) equalizes that range of heights
    instead — the heights below it take its start value, those above its end value.  *Default
    equalize* goes back.  OK applies it to the window, *Create window* opens the result in a new
    window.  ``robust``: the pictures and the chart without the most extreme values (as the maps of
    grids)."""

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, unit: str = "",
                 offset: float = 0.0, parent=None, robust: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Equalize")
        self.data = np.asarray(data, dtype=float)
        self.unit = unit
        self.offset = float(offset)  # subtracted from the heights shown (relative Z), not from the step
        self.lut = lookup_table(colormap, reverse=reverse)
        self.robust = robust
        self.create_window = False
        self.actual, self.equalized = ImagePreview(220), ImagePreview(220)
        self.chart = HeightHistogram(self.data, robust=robust)
        self.range_label = QtWidgets.QLabel()
        self.range_label.setWordWrap(True)

        previews = QtWidgets.QGridLayout()
        previews.addWidget(QtWidgets.QLabel("Actual image:"), 0, 0)
        previews.addWidget(QtWidgets.QLabel("Equalized image:"), 0, 1)
        previews.addWidget(self.actual, 1, 0)
        previews.addWidget(self.equalized, 1, 1)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("Open the equalized image in a new window (this window is not changed)")
        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_ok.setToolTip("Equalize the image of the window (Undo: Ctrl+Z)")
        self.btn_ok.setDefault(True)
        self.btn_cancel = QtWidgets.QPushButton("Cancel")
        self.btn_default = QtWidgets.QPushButton("Default equalize")
        self.btn_default.setToolTip(f"Back to the default equalize (mean ± {DEFAULT_EQUALIZE_SIGMA:g} standard "
                                    "deviations of the heights)")
        buttons = QtWidgets.QVBoxLayout()
        for button in (self.btn_create, self.btn_ok, self.btn_cancel):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_default)
        chart_row = QtWidgets.QHBoxLayout()
        chart_row.addWidget(self.chart, 1)
        chart_row.addLayout(buttons)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(previews)
        layout.addWidget(QtWidgets.QLabel("Height distribution chart:"))
        layout.addLayout(chart_row, 1)
        layout.addWidget(self.range_label)

        self.chart.range_changed.connect(self._range_changed)
        self.btn_create.clicked.connect(self._create)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_default.clicked.connect(self.default_equalize)
        self._picture(self.actual, self.data)
        self.default_equalize()

    def _picture(self, preview: ImagePreview, z: np.ndarray) -> None:
        preview.set_data(z, self.lut, levels=robust_levels(z) if self.robust else None)

    def _height(self, value: float) -> str:
        return format_quantity(value - self.offset, self.unit, 4)

    def default_equalize(self) -> None:
        """The default equalize: the lines go to the mean height ± 2.25 standard deviations."""
        low, high = default_equalize_range(self.data)
        self.chart.set_range(low, high, active=False)
        self._picture(self.equalized, equalize_range(self.data, low, high))
        self.range_label.setText(f"Default equalize: heights {self._height(low)} … {self._height(high)} (mean ± "
                                 f"{DEFAULT_EQUALIZE_SIGMA:g} standard deviations).  To choose the range: left click "
                                 "on the chart sets its start, right click its end.")

    def _range_changed(self, start: float, end: float) -> None:
        low, high = sorted((start, end))
        self._picture(self.equalized, equalize_range(self.data, low, high))
        self.range_label.setText(f"Range of heights: {self._height(low)} … {self._height(high)} — below it the "
                                 "start value, above it the end value.")

    def range(self) -> tuple[float, float] | None:
        """The range of heights chosen (data values), None for the default equalize."""
        return tuple(sorted((self.chart.start, self.chart.end))) if self.chart.active else None

    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def step(self) -> dict:
        """The default equalize (as the data browser's option: its range found from the image when it
        is applied) or the range chosen."""
        chosen = self.range()
        if chosen is None:
            return dict(DEFAULT_EQUALIZE)
        return {"step": EQUALIZE_RANGE, "low": float(chosen[0]), "high": float(chosen[1]), "unit": self.unit}


# ------------------------------------------------------------- Gaussian smooth
class GaussianSmoothDialog(QtWidgets.QDialog):
    """Gaussian Smooth: the image as it is (*Raw data*) and smoothed (*Filtered data*), with the
    *X* and *Y Decay Distance (matrix points)*: the distances, in pixels, at which the Gaussian weight of
    the neighbours falls to 1/e (0: no smoothing along that direction).  The filtered picture follows
    each change.  *Apply* smooths the image of the window, *Create Window* opens the result in a new
    window, *Exit* closes without change."""

    MAX_DECAY = 50.0

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, x: float = 1.0, y: float = 1.0,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gaussian Smooth")
        self.data = np.asarray(data, dtype=float)
        self.lut = lookup_table(colormap, reverse=reverse)
        self.create_window = False
        self.raw, self.filtered = ImagePreview(260), ImagePreview(260)
        self.spin_x, self.spin_y = QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox()
        for spin, value, axis in ((self.spin_x, x, "X: along the scan lines"), (self.spin_y, y, "Y: across them")):
            spin.setRange(0.0, self.MAX_DECAY)
            spin.setDecimals(1)
            spin.setSingleStep(0.5)
            spin.setValue(float(value))
            spin.setToolTip(f"Decay distance of the Gaussian, in pixels ({axis}): the weight of a neighbour "
                            "falls to 1/e at this distance; 0: no smoothing in this direction")
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_apply.setToolTip("Smooth the image of the window (Undo: Ctrl+Z)")
        self.btn_apply.setDefault(True)
        self.btn_create = QtWidgets.QPushButton("Create Window")
        self.btn_create.setToolTip("Open the smoothed image in a new window (this window is not changed)")
        self.btn_exit = QtWidgets.QPushButton("Exit")

        grid = QtWidgets.QGridLayout(self)
        grid.setHorizontalSpacing(24)
        for column, (title, preview) in enumerate((("Raw data", self.raw), ("Filtered data", self.filtered))):
            label = QtWidgets.QLabel(title)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(label, 0, column)
            grid.addWidget(preview, 1, column)
        fields = QtWidgets.QGridLayout()
        fields.setVerticalSpacing(4)
        for row, (text, spin) in enumerate((("X  Decay Distance (matrix points)", self.spin_x),
                                            ("Y  Decay Distance (matrix points)", self.spin_y))):
            fields.addWidget(QtWidgets.QLabel(text), row, 0)
            fields.addWidget(spin_field(spin, "50.0"), row, 1)
        fields.setColumnStretch(2, 1)
        buttons = QtWidgets.QVBoxLayout()
        buttons.setSpacing(6)
        for button in (self.btn_apply, self.btn_create, self.btn_exit):
            button.setMinimumWidth(110)
            buttons.addWidget(button)
        grid.addLayout(fields, 2, 0, QtCore.Qt.AlignmentFlag.AlignBottom)
        grid.addLayout(buttons, 2, 1, QtCore.Qt.AlignmentFlag.AlignRight)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=120)  # one smoothing per burst of changes
        self._timer.timeout.connect(self.update_filtered)
        self.spin_x.valueChanged.connect(self._timer.start)
        self.spin_y.valueChanged.connect(self._timer.start)
        self.btn_apply.clicked.connect(self.accept)
        self.btn_create.clicked.connect(self._create)
        self.btn_exit.clicked.connect(self.reject)
        self.raw.set_data(self.data, self.lut)
        self.update_filtered()
        self.btn_apply.setFocus()

    def update_filtered(self) -> None:
        self._timer.stop()
        self.filtered.set_data(gaussian_smooth(self.data, self.spin_x.value(), self.spin_y.value()), self.lut)

    def _create(self) -> None:
        self.create_window = True
        self.accept()

    def step(self) -> dict:
        return {"step": GAUSSIAN_SMOOTH, "x": float(self.spin_x.value()), "y": float(self.spin_y.value())}


# -------------------------------------------------------------- polynomial fit
class PolynomialFitDialog(QtWidgets.QDialog):
    """Polynomial fit (user's wish), global or local: the *Order* n of the surface subtracted — every x^i·y^j with
    i + j ≤ n, fitted by least squares to the whole image (global) or to the ``regions`` drawn on it (local: shown in
    green on the *Actual* picture) —, with the image before (*Actual*) and after (*Fit subtracted*), which follows
    each change of the order.  *OK* opens the result in a new window (the image's window is not changed), *Cancel*
    closes.  Areas holding too few pixels for the order (as many as its coefficients) are said under the pictures
    and OK waits for a lower order.  ``robust``: the pictures without the most extreme values (as the maps of
    grids)."""

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, order: int = POLY_FIT_ORDER,
                 regions: list | None = None, robust: bool = False, parent=None):
        super().__init__(parent)
        self.regions = [list(region) for region in regions] if regions else None
        self.setWindowTitle("Polynomial Fit (local)" if self.regions else "Polynomial Fit (global)")
        self.data = np.asarray(data, dtype=float)
        self.lut = lookup_table(colormap, reverse=reverse)
        self.robust = robust
        self.actual, self.subtracted = ImagePreview(260), ImagePreview(260)
        if self.regions:
            self.actual.regions = [list(region) for region in self.regions]
        self.spin_order = QtWidgets.QSpinBox()
        self.spin_order.setRange(1, POLY_FIT_MAX_ORDER)
        try:
            self.spin_order.setValue(poly_fit_order(order))
        except (TypeError, ValueError):
            self.spin_order.setValue(POLY_FIT_ORDER)
        where = "the areas drawn" if self.regions else "the whole image"
        self.spin_order.setToolTip(f"Order n of the polynomial surface fitted to {where}: every x^i·y^j with i + j ≤ n "
                                   "(1: a plane, 2: a 2nd-order surface, 3: also x³, x²y, xy², y³...)")
        self.label_terms = QtWidgets.QLabel()
        self.label_terms.setStyleSheet("color: #555;")
        self.label_problem = QtWidgets.QLabel()  # (local: too few pixels for the order)
        self.label_problem.setStyleSheet("color: #b00020;")
        self.label_problem.setWordWrap(True)
        self.label_problem.hide()
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.btn_ok = self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.btn_ok.setToolTip("Open the image with the fitted surface subtracted in a new window (this window is not "
                               "changed)")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(24)
        for column, (title, preview) in enumerate((("Actual", self.actual), ("Fit subtracted", self.subtracted))):
            label = QtWidgets.QLabel(title)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(label, 0, column)
            grid.addWidget(preview, 1, column)
        order_row = QtWidgets.QHBoxLayout()
        order_row.addWidget(QtWidgets.QLabel("Order (n):"))
        order_row.addWidget(spin_field(self.spin_order, "20"))
        order_row.addSpacing(12)
        order_row.addWidget(self.label_terms)
        order_row.addStretch(1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addLayout(order_row)
        layout.addWidget(self.label_problem)
        layout.addWidget(self.buttons)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)  # one fit per burst of changes
        self._timer.timeout.connect(self.update_subtracted)
        self.spin_order.valueChanged.connect(self._order_changed)
        self._picture(self.actual, self.data)
        self._order_changed()
        self.update_subtracted()
        self.spin_order.setFocus()
        self.spin_order.selectAll()

    def _picture(self, preview: ImagePreview, z: np.ndarray) -> None:
        preview.set_data(z, self.lut, levels=robust_levels(z) if self.robust else None)

    def order(self) -> int:
        return int(self.spin_order.value())

    def _order_changed(self, *_args) -> None:
        count = surface_terms(self.order())
        self.label_terms.setText(f"{count} coefficients: x<sup>i</sup>·y<sup>j</sup> with i + j ≤ {self.order()}")
        self._timer.start()

    def update_subtracted(self) -> None:
        """The *Fit subtracted* picture for the order shown (local: a message instead if the areas hold too few
        pixels for it, and OK disabled)."""
        self._timer.stop()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            result = apply_history(self.data, [self.step()])
        except ValueError as exc:
            self._picture(self.subtracted, np.full(self.data.shape, np.nan))
            self.label_problem.setText(str(exc))
            self.label_problem.show()
            self.btn_ok.setEnabled(False)
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._picture(self.subtracted, result)
        self.label_problem.hide()
        self.btn_ok.setEnabled(True)

    def accept(self) -> None:
        if self._timer.isActive():  # (OK pressed right after a change: its picture and check first)
            self.update_subtracted()
        if self.btn_ok.isEnabled():
            super().accept()

    def step(self) -> dict:
        """The history step: {"step": POLY_FIT, "order": n}, or LOCAL_POLY_FIT with the areas too."""
        if self.regions:
            return {"step": LOCAL_POLY_FIT, "order": self.order(), "regions": [list(r) for r in self.regions]}
        return {"step": POLY_FIT, "order": self.order()}


# ---------------------------------------------------------- matrix convolution
def _coefficient_text(value: float) -> str:
    """"2", "-12", "0.111" (1/9), "0.04"."""
    return f"{value:.3g}" if value != int(value) else str(int(value))


class MatrixConvolutionDialog(QtWidgets.QDialog):
    """Matrix Convolution: a matrix of up to 5 × 5 coefficients convolved with the image
    (:func:`.processing.convolve_matrix`).  *Matrix selection*: the predefined matrices (Laplacian at first,
    Derivative_x / _y / _xy, Identity, Smooth 3×3 and 5×5, plain or normalized) and the user's own;
    typing a coefficient makes a *User defined* matrix, which *Save* keeps under a name (for the next
    times; *Remove* forgets one).  *FILTER* shows the result of the typed coefficients (a matrix chosen
    in the list is shown at once).  *OK* opens the filtered image in a new window, *Cancel* closes."""

    USER_DEFINED = "User defined"
    SETTINGS_KEY = "image/convolution_matrices"

    def __init__(self, data: np.ndarray, colormap: str, reverse: bool = False, parent=None,
                 store: QtCore.QSettings | None = None):
        """``store``: where the user's matrices are kept (default: QSettings())."""
        super().__init__(parent)
        self.setWindowTitle("Matrix Convolution")
        self.data = np.asarray(data, dtype=float)
        self.lut = lookup_table(colormap, reverse=reverse)
        self._store = store if store is not None else QtCore.QSettings()
        self.saved = self._read_saved()
        self.matrix = np.zeros((CONVOLUTION_SIZE, CONVOLUTION_SIZE))
        self.create_window = True  # (OK: a new window)

        coefficients = QtWidgets.QGroupBox("Matrix coefficients:")
        coefficients.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        cells = QtWidgets.QGridLayout(coefficients)
        cells.setSpacing(6)
        self.fields: list[list[QtWidgets.QLineEdit]] = []
        validator = QtGui.QDoubleValidator(self)
        validator.setNotation(QtGui.QDoubleValidator.Notation.StandardNotation)
        for r in range(CONVOLUTION_SIZE):
            row = []
            for c in range(CONVOLUTION_SIZE):
                field = QtWidgets.QLineEdit()
                field.setFixedWidth(46)
                field.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                field.setValidator(validator)
                field.setToolTip("A coefficient: the centre is the pixel itself, the top row the pixels above it "
                                 "(0: the pixel there is left out)")
                field.textEdited.connect(lambda text, r=r, c=c: self._edited(r, c, text))
                field.returnPressed.connect(self.filter)
                cells.addWidget(field, r, c)
                row.append(field)
            self.fields.append(row)
        selection = QtWidgets.QGroupBox("Matrix selection:")
        selection.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        selection_layout = QtWidgets.QGridLayout(selection)
        self.combo = QtWidgets.QComboBox()
        self.combo.setToolTip("The predefined matrices and your own (saved with Save)")
        self.btn_save = QtWidgets.QPushButton("Save")
        self.btn_save.setToolTip("Keep the typed matrix under a name, for the next times")
        self.btn_remove = QtWidgets.QPushButton("Remove")
        self.btn_remove.setToolTip("Forget this saved matrix")
        selection_layout.addWidget(self.combo, 0, 0, 1, 2)
        selection_layout.addWidget(self.btn_save, 1, 0)
        selection_layout.addWidget(self.btn_remove, 1, 1)
        self.btn_filter = QtWidgets.QPushButton("FILTER")
        self.btn_filter.setToolTip("Show the image filtered with the coefficients as typed")

        self.raw, self.filtered = ImagePreview(200), ImagePreview(200)
        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_ok.setToolTip("Open the filtered image in a new window (this window is not changed)")
        self.btn_ok.setDefault(True)
        self.btn_cancel = QtWidgets.QPushButton("Cancel")

        grid = QtWidgets.QGridLayout(self)  # the matrix on the left, the pictures
        grid.setHorizontalSpacing(16)       # on the right, FILTER / OK / Cancel along the bottom
        grid.setVerticalSpacing(8)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(coefficients)
        left.addWidget(selection)
        left.addStretch(1)
        grid.addLayout(left, 0, 0, 2, 1)
        for column, (title, preview) in enumerate((("RAW DATA", self.raw), ("FILTERED DATA", self.filtered)), 1):
            label = QtWidgets.QLabel(title)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            label.setFrameShape(QtWidgets.QFrame.Shape.Panel)
            label.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
            label.setFixedSize(130, label.sizeHint().height() + 6)
            grid.addWidget(label, 0, column, QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignTop)
            grid.addWidget(preview, 1, column, QtCore.Qt.AlignmentFlag.AlignTop)
        for column, button in enumerate((self.btn_filter, self.btn_ok, self.btn_cancel)):
            button.setMinimumWidth(90)
            grid.addWidget(button, 2, column, QtCore.Qt.AlignmentFlag.AlignHCenter)
        grid.setRowStretch(1, 1)

        self._fill_combo()
        self.combo.currentTextChanged.connect(self._chosen)
        self.btn_save.clicked.connect(lambda: self.save())
        self.btn_remove.clicked.connect(self.remove)
        self.btn_filter.clicked.connect(self.filter)
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self.raw.set_data(self.data, self.lut)
        self.select(DEFAULT_CONVOLUTION)  # (always the Laplacian at first, as the user wants)
        self.btn_ok.setFocus()

    # ------------------------------------------------------------ matrices
    def _read_saved(self) -> dict[str, list[list[float]]]:
        import json
        try:
            saved = json.loads(self._store.value(self.SETTINGS_KEY, "{}") or "{}")
        except (TypeError, ValueError):
            return {}
        result = {}
        for name, matrix in saved.items() if isinstance(saved, dict) else ():
            try:
                result[str(name)] = convolution_matrix(matrix).tolist()
            except (TypeError, ValueError):
                continue
        return result

    def _write_saved(self) -> None:
        import json
        self._store.setValue(self.SETTINGS_KEY, json.dumps(self.saved))

    def names(self) -> list[str]:
        return [self.combo.itemText(k) for k in range(self.combo.count())]

    def _fill_combo(self, current: str | None = None) -> None:
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(list(CONVOLUTION_MATRICES) + sorted(self.saved, key=str.casefold))
        if current == self.USER_DEFINED:
            self.combo.addItem(self.USER_DEFINED)
        if current is not None:
            self.combo.setCurrentText(current)
        self.combo.blockSignals(False)

    def current_name(self) -> str:
        return self.combo.currentText()

    def select(self, name: str) -> None:
        """Show the matrix ``name`` (a predefined or a saved one) and the image filtered with it."""
        if self.current_name() != name:
            self.combo.setCurrentText(name)  # (-> _chosen)
        else:
            self._chosen(name)

    def _chosen(self, name: str) -> None:
        matrix = CONVOLUTION_MATRICES.get(name, self.saved.get(name))
        if matrix is not None:
            self.matrix = convolution_matrix(matrix)
            self._show_matrix()
            self.filter()
        self._update_buttons()

    def _show_matrix(self) -> None:
        for r, row in enumerate(self.fields):
            for c, field in enumerate(row):
                field.setText(_coefficient_text(float(self.matrix[r, c])))

    def _edited(self, r: int, c: int, text: str) -> None:
        """A coefficient typed: the matrix becomes "User defined" (filtered with FILTER or Enter)."""
        try:
            value = float(text.replace(",", ".")) if text.strip() not in ("", "-", "+", ".") else 0.0
        except ValueError:
            return
        self.matrix[r, c] = value
        if self.current_name() != self.USER_DEFINED:
            self._fill_combo(self.USER_DEFINED)
        self._update_buttons()

    def _update_buttons(self) -> None:
        name = self.current_name()
        self.btn_save.setEnabled(name == self.USER_DEFINED)
        self.btn_remove.setEnabled(name in self.saved)

    def save(self, name: str | None = None) -> bool:
        """Keep the typed matrix as ``name`` (asked for if None); False if not saved."""
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(self, "Save matrix", "Name of the matrix:")
            if not ok:
                return False
        name = name.strip()
        if not name or name == self.USER_DEFINED or name in CONVOLUTION_MATRICES:
            QtWidgets.QMessageBox.information(self, "Save matrix", "Choose a name that is not one of the predefined "
                                                                   "matrices.")
            return False
        self.saved[name] = self.matrix.tolist()
        self._write_saved()
        self._fill_combo(name)
        self._update_buttons()
        return True

    def remove(self) -> None:
        name = self.current_name()
        if name in self.saved:
            del self.saved[name]
            self._write_saved()
            self._fill_combo()
            self.select(DEFAULT_CONVOLUTION)

    # -------------------------------------------------------------- result
    def filter(self) -> None:
        """The filtered picture, with the coefficients as they are."""
        self.filtered.set_data(convolve_matrix(self.data, self.matrix), self.lut)

    def step(self) -> dict:
        name = self.current_name()
        return {"step": CONVOLUTION, "name": "user matrix" if name == self.USER_DEFINED else name,
                "matrix": self.matrix.tolist()}


# --------------------------------------------------------------------- Z scale
COLOUR_SCALE_HEIGHT = 300  # pixels of a copied colour scale (Copy to Clipboard)
COLOUR_SCALE_BAR = 30      # width of its bar


def _scale_texts(low: float, high: float, unit: str,
                 style: ColourBarStyle | None = None) -> list[tuple[float, str]]:
    """The numbers of a colour scale, (position from the bottom 0 … 1, text), in the unit of the map's colour
    bar: its two ends (the bottom first), or the numbered ticks and decimals of ``style``."""
    style = style or ColourBarStyle()
    factor, shown = colour_bar_unit(low, high, unit, style.unit)
    count = style.ticks if style.ticks >= 2 else 2
    values = [(low + (high - low) * k / (count - 1)) / factor for k in range(count)]
    if style.ticks >= 2 or style.decimals >= 0:
        places = style.decimals if style.decimals >= 0 else tick_decimals(values)
        texts = [number_text(value, places) for value in values]
    else:
        texts = [f"{value:.4g}" for value in values]
    return [(k / (count - 1), f"{text} {shown}".strip()) for k, text in enumerate(texts)]


def _scale_font(style: ColourBarStyle | None = None) -> QtGui.QFont:
    font = portable.named_font("Arial")  # (on Linux, a sans serif in its place)
    font.setPixelSize(round(style.font_size * 4 / 3) if style is not None and style.font_size > 0 else 13)
    return font


def colour_scale_size(low: float, high: float, unit: str, height: int = COLOUR_SCALE_HEIGHT,
                      style: ColourBarStyle | None = None) -> tuple[int, int]:
    """(width, height) of the picture of a colour scale (the bar, its ticks and its values)."""
    metrics = QtGui.QFontMetrics(_scale_font(style))
    widest = max(metrics.horizontalAdvance(text) for _position, text in _scale_texts(low, high, unit, style))
    return COLOUR_SCALE_BAR + 15 + widest + 6, height


GRADIENT_TOLERANCE = 1.0  # intensity levels: a colour bar drawn as a gradient differs from its colours by less
HARD_EDGE = 6            # a step of more levels between two colours, unlike its neighbours': a sharp edge


def _simplify_colours(colours: np.ndarray, tolerance: float) -> list[int]:
    """Rows of ``colours`` (n × 3) to keep so that straight lines between them stay within ``tolerance``
    in each of red, green and blue (Ramer–Douglas–Peucker)."""
    keep = {0, len(colours) - 1}
    stack = [(0, len(colours) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        t = (np.arange(a, b + 1) - a) / (b - a)
        line = colours[a] + (colours[b] - colours[a]) * t[:, None]
        error = np.abs(colours[a:b + 1] - line).max(axis=1)
        worst = int(np.argmax(error))
        if error[worst] > tolerance:
            keep.add(a + worst)
            stack += [(a, a + worst), (a + worst, b)]
    return sorted(keep)


def gradient_stops(table: np.ndarray, tolerance: float = GRADIENT_TOLERANCE) -> list[tuple[float, tuple[int, int, int]]]:
    """The colours of a palette (``table``: n × 3, the first at position 0) as the few stops of a linear
    gradient, (position 0…1, (r, g, b)): each colour at the middle of its 1/n of the bar, within
    ``tolerance`` levels, and a sharp edge where the palette jumps (discrete palettes, one entry in a
    colour of its own) — a continuous colour bar in one shape (Copy to Clipboard) instead of n rectangles."""
    colours = np.asarray(table)[:, :3].astype(float)
    count = len(colours)
    steps = np.abs(np.diff(colours, axis=0)).max(axis=1)  # between entries k and k + 1
    edges = [k for k in range(count - 1)
             if steps[k] > HARD_EDGE and steps[k] > 3 * max(steps[k - 1] if k > 0 else 0.0,
                                                            steps[k + 1] if k + 1 < count - 1 else 0.0)]
    stops: list[tuple[float, tuple[int, int, int]]] = []
    for a, b in zip([0] + [k + 1 for k in edges], edges + [count - 1]):  # the pieces between sharp edges
        piece = colours[a:b + 1]
        colour = lambda k: tuple(int(round(v)) for v in piece[k])  # noqa: E731
        stops.append((a / count, colour(0)))                          # its first colour from its edge...
        stops += [((a + k + 0.5) / count, colour(k)) for k in _simplify_colours(piece, tolerance)]
        stops.append(((b + 1) / count, colour(b - a)))                # ...its last one up to its edge
    return stops


def paint_colour_scale(painter: QtGui.QPainter, table: np.ndarray, low: float, high: float, unit: str,
                       size: tuple[int, int], gradient: bool = False, style: ColourBarStyle | None = None) -> None:
    """The colour scale of a map (Copy to Clipboard): its colour bar (``table``: the colours, the last one at
    the top) with a frame, ticks and its two values — or the numbered ticks, decimals and font size of
    ``style`` —, in a picture of ``size`` = (width, height).
    ``gradient``: the bar as one rectangle filled with a linear gradient through :func:`gradient_stops`
    (vector copies: one shape, continuous colours, quick to edit), instead of a picture."""
    width, height = size
    table = np.asarray(table)[:, :3].astype(int)
    count = len(table)
    font = _scale_font(style)
    line = QtGui.QFontMetrics(font).height() + 2  # a number, centred on its tick
    margin = max(10.0, line / 2)                    # the numbers at the ends inside the picture
    bar = QtCore.QRectF(1, margin, COLOUR_SCALE_BAR, height - 2 * margin)
    if gradient:
        fill = QtGui.QLinearGradient(bar.bottomLeft(), bar.topLeft())  # the first colour at the bottom
        last = -1.0
        for position, colour in gradient_stops(table):  # (Qt replaces a stop at the same position: a sharp
            last = min(max(position, last + 1e-6), 1.0)  # edge's second stop just after the first one)
            fill.setColorAt(last, QtGui.QColor(*colour))
        painter.fillRect(bar, QtGui.QBrush(fill))
    else:
        column = np.ascontiguousarray(np.repeat(table[::-1, None, :], 2, axis=1)).astype(np.uint8)
        pixels = column.tobytes()  # kept alive until the QImage is copied
        painter.drawImage(bar, QtGui.QImage(pixels, 2, count, 6, QtGui.QImage.Format.Format_RGB888).copy())
    painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(bar)
    texts = _scale_texts(low, high, unit, style)
    numbered = style is not None and style.ticks >= 2
    marks = [position for position, _text in texts] if numbered else [k / 5 for k in range(6)]
    for position in marks:  # ticks
        y = bar.bottom() - bar.height() * position
        painter.drawLine(QtCore.QPointF(bar.right(), y), QtCore.QPointF(bar.right() + 5, y))
    painter.setFont(font)
    painter.setPen(QtGui.QColor("black"))
    x = bar.right() + 9
    align =QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
    for position, text in texts:  # the two ends, or every numbered tick
        y = bar.bottom() - bar.height() * position
        painter.drawText(QtCore.QRectF(x, y - line / 2, width - x, line), align, text)


def scale_bar_picture(lut: np.ndarray, low: float, high: float, unit: str, height: int = COLOUR_SCALE_HEIGHT,
                      style: ColourBarStyle | None = None) -> QtGui.QImage:
    """The colour scale from ``low`` (bottom) to ``high`` (top) with its values, as a picture."""
    size = colour_scale_size(low, high, unit, height, style)
    picture = QtGui.QImage(size[0], size[1], QtGui.QImage.Format.Format_RGB32)
    picture.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(picture)
    paint_colour_scale(painter, lut, low, high, unit, size, style=style)
    painter.end()
    return picture


def copy_colour_scale(table: np.ndarray, low: float, high: float, unit: str, window: QtWidgets.QWidget,
                      style: ColourBarStyle | None = None) -> str:
    """Copy to Clipboard: the colour scale as vector graphics — the bar as one rectangle with a gradient of
    the palette's colours, the ticks and values as lines and text (``style``: its numbered ticks, decimals
    and font size), to edit in a presentation or drawing program; returns the format used."""
    size = colour_scale_size(low, high, unit, style=style)
    return copy_drawing(lambda painter: paint_colour_scale(painter, table, low, high, unit, size, gradient=True,
                                                           style=style),
                        size[0], size[1], window)


class ZScaleDialog(QtWidgets.QDialog):
    """Z scale control (a double click on the colour bar of a map): the range of values the colours
    spread over.  The numbers are in the unit of the map's colour bar (fA, pm...), which follows the
    range as the bar's numbers do.

    * *Image Z Scale*: the map's own colour range, where *Restore Image Z scale* (and Process ▸ Full
      Colour Range) go back to: the lowest to the highest value; grid and line maps leave out the
      0.5 % most extreme values, so that a spike does not wash the map out
    * *User Z Scale*: the range the colours spread over; *User Z Offset*: where it starts, above the
      start of the image's range (0 at first)
    * *Saturate … at each end*: the colours spread over the values but the given percentage of the lowest
      and of the highest ones (0 %: the lowest to the highest value); *Symmetric About 0*: from −m to +m,
      m the larger of the two ends (difference maps, phase)
    * *Final Z Scale*: the colour bar as next to the map (:class:`.ColourBarView`: the same colours,
      numbers, unit and arrows), its two ends typed in or set by dragging the arrows
    * *Colour Bar*: the look of the map's colour bar (:class:`.ColourBarStyle`): how many numbered ticks
      (evenly spaced from end to end; Auto: round values and the two ends), the decimals of the numbers,
      the font size of the numbers and the label, the label itself (the map's quantity at first; its unit
      follows) or none, and the width of the bar; *Default* goes back to the bar as it was at first

    The map follows each change; Cancel puts the colours and the bar back, *Copy to Clipboard* copies the
    colour scale (with the ticks, decimals and font size chosen) as vector graphics."""

    def __init__(self, data: np.ndarray, levels: tuple[float, float], default_levels: tuple[float, float],
                 colormap: str, reverse: bool = False, quantity: tuple[str, str] = ("", ""), apply=None,
                 parent=None, style: ColourBarStyle | None = None, apply_style=None):
        """``apply(low, high)``: shows the colour range on the map (called at each change); ``style``: the look of
        the map's colour bar, ``apply_style(style)`` shows a new one on the map."""
        super().__init__(parent)
        self.setWindowTitle("Z scale control")
        data = np.asarray(data, dtype=float)
        finite = data[np.isfinite(data)]
        self.minimum, self.maximum = (float(finite.min()), float(finite.max())) if finite.size else (0.0, 1.0)
        self.original = tuple(float(v) for v in levels)
        self.default_levels = tuple(sorted(float(v) for v in default_levels))
        self.quantity_name, self.unit = quantity
        self.lut = lookup_table(colormap, reverse=reverse)
        self._apply = apply
        self._apply_style = apply_style
        self.original_style = dataclasses.replace(style) if style is not None else ColourBarStyle()
        self._style = dataclasses.replace(self.original_style)
        self._busy = False
        self._from_bar = False  # the range comes from the colour bar's arrows (the bar follows them itself)
        self.factor, self.shown = 1.0, None  # unit of the numbers (_show_unit)

        settings = QtWidgets.QGroupBox("Z Scale Settings")
        form = QtWidgets.QFormLayout(settings)
        self.edit_image_scale = QtWidgets.QLineEdit()
        self.edit_image_scale.setReadOnly(True)
        self.edit_image_scale.setEnabled(False)  # grey
        self.edit_image_scale.setToolTip("The map's own colour range (highest − lowest value; grid and line maps "
                                         "leave out the 0.5 % most extreme values)")
        self.spin_scale = self._spin("The range of values the colours spread over (from the first to the last "
                                     "colour)", minimum=0.0)
        self.spin_offset = self._spin("Where the colours start, above the start of the image's range")
        self.label_image_scale, self.label_scale, self.label_offset = (QtWidgets.QLabel() for _ in range(3))
        form.addRow(self.label_image_scale, self.edit_image_scale)
        form.addRow(self.label_scale, self.spin_scale)
        form.addRow(self.label_offset, self.spin_offset)
        self.spin_saturate = QtWidgets.QDoubleSpinBox()
        self.spin_saturate.setRange(0.0, 25.0)
        self.spin_saturate.setDecimals(2)
        self.spin_saturate.setSingleStep(0.1)
        self.spin_saturate.setValue(0.5)
        self.spin_saturate.setSuffix(" %")
        self.spin_saturate.setToolTip("The part of the lowest and of the highest values left out of the colour range "
                                      "(they take the first or the last colour); 0 %: the lowest to the highest value")
        self.btn_saturate = QtWidgets.QPushButton("Apply")
        self.btn_saturate.setToolTip("Spread the colours over the values but this part of the lowest and highest ones "
                                     "(a spike does not wash the map out)")
        saturate = QtWidgets.QHBoxLayout()
        saturate.addWidget(self.spin_saturate, 1)
        saturate.addWidget(self.btn_saturate)
        form.addRow("Saturate each end:", saturate)
        self.label_values = QtWidgets.QLabel(f"Values in the map: {format_quantity(self.minimum, self.unit)} … "
                                             f"{format_quantity(self.maximum, self.unit)}")
        self.label_values.setToolTip("The lowest and highest value of the map (a spike may lie far outside "
                                     "its colour range)")
        self.btn_restore = QtWidgets.QPushButton("Restore Image Z scale")
        self.btn_restore.setToolTip("Back to the map's own colour range (the lowest to the highest value)")
        self.btn_symmetric = QtWidgets.QPushButton("Symmetric About 0")
        self.btn_symmetric.setToolTip("Colours from −m to +m, m the larger of the two ends: zero in the middle of the "
                                      "colour bar (difference maps, phase...)")
        range_buttons = QtWidgets.QHBoxLayout()
        range_buttons.addWidget(self.btn_restore)
        range_buttons.addWidget(self.btn_symmetric)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(settings)
        left.addWidget(self.label_values)
        left.addWidget(self._colour_bar_settings())
        left.addStretch(1)
        left.addLayout(range_buttons)

        self.data = data
        self.preview = ImagePreview(230)

        final = QtWidgets.QGroupBox("Final Z Scale")
        final_layout = QtWidgets.QGridLayout(final)
        self.spin_top = self._spin("The value of the last colour (top of the colour bar)")
        self.spin_bottom = self._spin("The value of the first colour (bottom of the colour bar)")
        self.label_top_unit, self.label_bottom_unit = QtWidgets.QLabel(), QtWidgets.QLabel()
        self.bar = ColourBarView(get_colormap(colormap, reverse), self.original, quantity)
        self.bar.set_style(self._style)  # as the map's bar
        final_layout.addWidget(self.spin_top, 0, 0)
        final_layout.addWidget(self.label_top_unit, 0, 1)
        final_layout.addWidget(self.bar, 1, 0, 1, 2)
        final_layout.addWidget(self.spin_bottom, 2, 0)
        final_layout.addWidget(self.label_bottom_unit, 2, 1)

        columns = QtWidgets.QHBoxLayout()
        columns.addLayout(left)
        columns.addWidget(self.preview)
        columns.addWidget(final)
        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_ok.setDefault(True)
        self.btn_cancel = QtWidgets.QPushButton("Cancel")
        self.btn_copy = QtWidgets.QPushButton("Copy to Clipboard")
        self.btn_copy.setToolTip("Copy the colour scale (the bar with its values) as vector graphics, to edit "
                                 "in a presentation or drawing program")
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.btn_ok)
        buttons.addWidget(self.btn_cancel)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_copy)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(columns)
        layout.addLayout(buttons)

        self.spin_scale.valueChanged.connect(self._from_scale)
        self.spin_offset.valueChanged.connect(self._from_scale)
        self.spin_top.valueChanged.connect(self._from_ends)
        self.spin_bottom.valueChanged.connect(self._from_ends)
        self.bar.levels_changed.connect(self._from_colour_bar)
        self.btn_restore.clicked.connect(lambda: self.set_levels(*self.default_levels))
        self.btn_saturate.clicked.connect(self.saturate)
        self.btn_symmetric.clicked.connect(self.symmetric)
        for spin in (self.spin_ticks, self.spin_decimals, self.spin_font, self.spin_width):
            spin.valueChanged.connect(self._style_from_controls)
        self.chk_label.toggled.connect(self._style_from_controls)
        self.combo_unit.currentIndexChanged.connect(self._style_from_controls)
        self.edit_label.textEdited.connect(self._style_from_controls)
        self.btn_style_default.clicked.connect(lambda: self.set_bar_style(ColourBarStyle()))
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_copy.clicked.connect(self.copy_scale)
        self.set_levels(*self.original)

    def _colour_bar_settings(self) -> QtWidgets.QGroupBox:
        """The *Colour Bar* group: the look of the map's colour bar (see :class:`.ColourBarStyle`)."""
        group = QtWidgets.QGroupBox("Colour Bar")
        form = QtWidgets.QFormLayout(group)

        def spin(low: int, high: int, auto: str | None, suffix: str, tip: str) -> QtWidgets.QSpinBox:
            box = QtWidgets.QSpinBox()
            box.setRange(low, high)
            if auto is not None:
                box.setSpecialValueText(auto)  # shown at the lowest value
            box.setSuffix(suffix)
            box.setToolTip(tip)
            return box
        self.spin_ticks = spin(1, MAX_TICKS, "Auto", "", "How many numbered ticks, evenly spaced from the bottom to the "
                               "top of the bar (both ends included); Auto: round values and the two ends")
        self.spin_decimals = spin(-1, MAX_DECIMALS, "Auto", "", "Digits after the decimal point of the numbers; "
                                  "Auto: as many as the range needs")
        self.spin_font = spin(5, 48, "Auto", " pt", "Font size of the numbers and the label; Auto: the program's font")
        self.spin_width = spin(4, 80, None, " px", "Width of the colour bar")
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItem("Auto", "")
        for choice in prefixed_units(self.unit):
            self.combo_unit.addItem(choice, choice)
        self.combo_unit.setEnabled(self.combo_unit.count() > 1)
        self.combo_unit.setToolTip("The unit of the numbers (e.g. nm for heights in pm); Auto: the prefix follows "
                                   "the range")
        self.chk_label = QtWidgets.QCheckBox()
        self.chk_label.setToolTip("Show the label of the bar (its unit added)")
        self.edit_label = QtWidgets.QLineEdit()
        self.edit_label.setPlaceholderText("(no name)")
        self.edit_label.setToolTip(f"The name on the bar (the map's: {self.quantity_name or 'none'}); the unit "
                                   "follows the numbers (pA, nm...)")
        label = QtWidgets.QHBoxLayout()
        label.addWidget(self.chk_label)
        label.addWidget(self.edit_label, 1)
        self.btn_style_default = QtWidgets.QPushButton("Default")
        self.btn_style_default.setToolTip("The colour bar as at first: automatic ticks and decimals, the program's "
                                          "font, the map's quantity as the label")
        form.addRow("Numbered ticks:", self.spin_ticks)
        form.addRow("Decimals:", self.spin_decimals)
        form.addRow("Font size:", self.spin_font)
        form.addRow("Bar width:", self.spin_width)
        form.addRow("Unit:", self.combo_unit)
        form.addRow("Label:", label)
        form.addRow("", self.btn_style_default)
        self._show_style(self._style)
        return group

    def _show_style(self, style: ColourBarStyle) -> None:
        """The controls of the Colour Bar group set to ``style``."""
        self._busy = True
        self.spin_ticks.setValue(style.ticks if style.ticks >= 2 else 1)
        self.spin_decimals.setValue(style.decimals if style.decimals >= 0 else -1)
        self.spin_font.setValue(round(style.font_size) if style.font_size > 0 else self.spin_font.minimum())
        self.spin_width.setValue(style.width)
        self.combo_unit.setCurrentIndex(max(0, self.combo_unit.findData(style.unit)))
        self.chk_label.setChecked(style.show_label)
        self.edit_label.setText(self.quantity_name if style.label is None else style.label)
        self.edit_label.setEnabled(style.show_label)
        self._busy = False

    def bar_style(self) -> ColourBarStyle:
        """The look chosen for the map's colour bar."""
        return dataclasses.replace(self._style)

    def set_bar_style(self, style: ColourBarStyle) -> None:
        """A new look of the colour bar: the controls, the bar here and the map's follow."""
        self._style = dataclasses.replace(style)
        self._show_style(style)
        self.bar.set_style(style)
        if self._apply_style is not None:
            self._apply_style(self.bar_style())
        self.set_levels(self.low, self.high)  # (the boxes in the bar's unit)

    def _style_from_controls(self, *_args) -> None:
        if self._busy:
            return
        font = self.spin_font.value()
        name = self.edit_label.text()
        self.edit_label.setEnabled(self.chk_label.isChecked())
        self.set_bar_style(ColourBarStyle(
            ticks=self.spin_ticks.value() if self.spin_ticks.value() >= 2 else 0,
            decimals=self.spin_decimals.value(),
            font_size=float(font) if font > self.spin_font.minimum() else 0.0,
            label=None if name == self.quantity_name else name,
            show_label=self.chk_label.isChecked(),
            width=self.spin_width.value(), unit=self.combo_unit.currentData() or ""))

    def saturate(self) -> None:
        """The colours over the values but the chosen part of the lowest and of the highest ones."""
        part = self.spin_saturate.value()
        self.set_levels(*robust_levels(self.data, part, 100.0 - part))

    def symmetric(self) -> None:
        """The colours from −m to +m, m the larger of the two ends (0 in the middle of the bar)."""
        largest = max(abs(self.low), abs(self.high))
        if largest > 0:
            self.set_levels(-largest, largest)

    @staticmethod
    def _spin(tip: str, minimum: float = -1e9) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(minimum, 1e9)
        spin.setDecimals(4)  # in the prefixed unit (pm, nm, pA...): enough digits
        spin.setKeyboardTracking(False)
        spin.setToolTip(tip)
        return spin

    def levels(self) -> tuple[float, float]:
        """(low, high): the values of the first and last colour, in the image's unit."""
        return self.low, self.high

    def set_levels(self, low: float, high: float) -> None:
        """A new colour range: every box, the colour bar, the preview and the map follow."""
        if high <= low:  # a tiny range at least
            span = self.default_levels[1] - self.default_levels[0]
            high = low + (span or abs(low) or 1.0) * 1e-6
        self.low, self.high = float(low), float(high)
        self._show_unit(*colour_bar_unit(self.low, self.high, self.unit, self._style.unit))
        step = max(10.0 ** np.floor(np.log10((self.high - self.low) / self.factor / 100)), 1e-4)
        self._busy = True
        for spin, value in ((self.spin_scale, self.high - self.low),
                            (self.spin_offset, self.low - self.default_levels[0]),
                            (self.spin_top, self.high), (self.spin_bottom, self.low)):
            spin.setSingleStep(step)  # the arrows of the boxes: ~1 % of the range
            spin.setValue(value / self.factor)
        self._busy = False
        if not self._from_bar:  # while its arrows are dragged the bar follows them itself
            self.bar.set_range(self.low, self.high)
        self.preview.set_data(self.data, self.lut, levels=(self.low, self.high))
        if self._apply is not None:
            self._apply(self.low, self.high)

    def _show_unit(self, factor: float, shown: str) -> None:
        """The numbers in ``shown`` (e.g. fA: the unit of the map's colour bar for this range)."""
        if (factor, shown) == (self.factor, self.shown):
            return
        self.factor, self.shown = factor, shown
        label = f" [{shown}]" if shown else ""
        self.label_image_scale.setText(f"Image Z Scale{label}:")
        self.label_scale.setText(f"User Z Scale{label}:")
        self.label_offset.setText(f"User Z Offset{label}:")
        self.label_top_unit.setText(shown)
        self.label_bottom_unit.setText(shown)
        low, high = self.default_levels
        self.edit_image_scale.setText(f"{(high - low) / factor:.6g}")

    def _from_scale(self, *_args) -> None:
        if not self._busy:
            low = self.default_levels[0] + self.spin_offset.value() * self.factor
            self.set_levels(low, low + self.spin_scale.value() * self.factor)

    def _from_ends(self, *_args) -> None:
        if not self._busy:
            self.set_levels(self.spin_bottom.value() * self.factor, self.spin_top.value() * self.factor)

    def _from_colour_bar(self, low: float, high: float) -> None:
        self._from_bar = True
        try:
            self.set_levels(low, high)
        finally:
            self._from_bar = False

    def copy_scale(self) -> str:
        return copy_colour_scale(self.lut, self.low, self.high, self.unit, self, style=self._style)

    def reject(self) -> None:
        if self._apply is not None:  # Cancel: the colours as before
            self._apply(*self.original)
        if self._apply_style is not None and self._style != self.original_style:  # ...and the colour bar
            self._apply_style(dataclasses.replace(self.original_style))
        super().reject()
