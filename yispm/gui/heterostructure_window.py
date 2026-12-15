# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The outlines of vdW heterostructures edges (user's wish): the materials of a stack outlined on its optical picture —
in the tool's window (:mod:`.heterostructure_dialog`) and in the window of its result (:class:`HeterostructureWindow`),
where they are kept, restyled and adjusted by hand.

* :class:`Material`: a material's name, its line (colour, width, style: solid, dashed, dotted...), whether it is shown
  and in the legend, and its outlines — closed polygons in the coordinates of the host: picture pixels in the tool, the
  frame's metres in the window (they then follow a zoom of the window).
* :class:`Legend`: the legend of the lines (its corner, text size, box).
* :class:`OutlineLayer`: the outlines on a map (an item of its view) — drawn, and edited: the points of the chosen
  material dragged, added (double click on a side), removed (right click, Delete); a new outline drawn point by point
  (*Draw by hand*).
* :func:`paint_outlines`: the outlines and the legend on any picture (copies and saved images: the map's
  :attr:`~.data_windows.ImagePlot.overlay_painters`).
* :class:`OutlinesEditor`: the table of the materials (name, colour, width, line style, shown, in the legend), the
  buttons that add, remove, draw and edit them, Undo, and the legend's settings.
* :class:`HeterostructureWindow`: the result — the optical picture in its natural colours (or a channel in the colour
  map), its scale bar, the outlines and their legend; *Outlines...* opens their editor.
"""

from __future__ import annotations

import copy
import dataclasses
import math
from collections.abc import Callable

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..processing.heterostructure import HETEROSTRUCTURE_FORMAT
from . import portable
from .clipboard import HIDDEN_IN_COPIES
from .curve_style import LINE_STYLES
from .data_windows import ImageWindow
from .representation import ColourButton

#: The materials offered first, and the lines of the next ones: (name, colour, style).
DEFAULT_MATERIALS = (("Graphene", (230, 25, 25), "dash"), ("hBN", (0, 120, 255), "solid"))
NEXT_LINES = (((255, 255, 255), "solid"), ((255, 190, 0), "dash-dot"), ((0, 200, 90), "dot"),
              ((210, 0, 210), "dash"), ((0, 210, 230), "dash-dot-dot"), ((40, 40, 40), "solid"))
LEGEND_CORNERS = {"bottom-right": "Bottom right", "bottom-left": "Bottom left", "top-right": "Top right",
                  "top-left": "Top left"}
GRAB_PIXELS = 7      # how near (screen pixels) the mouse must be to a point or a side to take it
HANDLE_PIXELS = 7    # the size of the squares of the points edited
LAYER_Z = 13         # over the map and the lattices (12), under the handles of other tools
UNDO_DEPTH = 100


def line_style_text(key: str) -> str:
    """The name of a line style shown in the lists ("dash-dot" -> "Dash dot")."""
    return key.replace("-", " ").capitalize()


# --------------------------------------------------------------------------------------------------------- materials
@dataclasses.dataclass
class Material:
    """A material of the stack: its name, line and outlines (closed polygons, n × 2 arrays in the host's
    coordinates; the last point not repeated).  ``detection``: what the tool found it from (its picked points, its
    tolerances...: :mod:`.heterostructure_dialog`), not kept in the result window."""

    name: str = "Graphene"
    colour: tuple[int, int, int] = (230, 25, 25)
    width: float = 2.0
    style: str = "dash"
    shown: bool = True
    legend: bool = True
    polygons: list[np.ndarray] = dataclasses.field(default_factory=list)
    detection: dict | None = None

    def copy(self) -> Material:
        return dataclasses.replace(self, polygons=[np.array(p, dtype=float) for p in self.polygons],
                                   detection=copy.deepcopy(self.detection))

    def to_dict(self, convert: Callable[[np.ndarray], np.ndarray] | None = None) -> dict:
        """JSON-compatible values (the outlines through ``convert`` first, e.g. into other coordinates)."""
        polygons = [convert(p) if convert is not None else p for p in self.polygons]
        return {"name": self.name, "colour": [int(v) for v in self.colour], "width": float(self.width),
                "style": self.style, "shown": bool(self.shown), "legend": bool(self.legend),
                "polygons": [np.asarray(p, dtype=float).round(12).tolist() for p in polygons]}

    @classmethod
    def from_dict(cls, values) -> Material:
        """The material of :meth:`to_dict`; ValueError for wrong values."""
        if not isinstance(values, dict):
            raise ValueError("Not a material")
        try:
            colour = tuple(int(min(max(int(v), 0), 255)) for v in values.get("colour", (230, 25, 25)))[:3]
            polygons = []
            for points in values.get("polygons", []):
                array = np.asarray(points, dtype=float).reshape(-1, 2)
                if len(array) >= 3 and np.all(np.isfinite(array)):
                    polygons.append(array)
            style = str(values.get("style", "solid"))
            return cls(name=str(values.get("name", "Material")), colour=colour if len(colour) == 3 else (230, 25, 25),
                       width=float(min(max(float(values.get("width", 2.0)), 0.1), 50.0)),
                       style=style if style in LINE_STYLES else "solid", shown=bool(values.get("shown", True)),
                       legend=bool(values.get("legend", True)), polygons=polygons)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Not a material: {exc}") from None


def materials_from_list(values) -> list[Material]:
    """The materials of a list of :meth:`Material.to_dict` (wrong ones left out)."""
    materials = []
    for item in values if isinstance(values, list) else []:
        try:
            materials.append(Material.from_dict(item))
        except ValueError:
            continue
    return materials


def default_materials() -> list[Material]:
    return [Material(name=name, colour=colour, style=style) for name, colour, style in DEFAULT_MATERIALS]


def next_material(materials: list[Material]) -> Material:
    """A new material: the next line of :data:`NEXT_LINES`, a name not used yet."""
    used = {m.name for m in materials}
    number = len(materials) + 1
    while f"Material {number}" in used:
        number += 1
    colour, style = NEXT_LINES[max(len(materials) - len(DEFAULT_MATERIALS), 0) % len(NEXT_LINES)]
    return Material(name=f"Material {number}", colour=colour, style=style)


@dataclasses.dataclass
class Legend:
    """The legend of the outlines: shown, its corner (:data:`LEGEND_CORNERS`), text size (points), a white box behind
    it, the text's colour."""

    shown: bool = True
    corner: str = "bottom-right"
    size: float = 11.0
    box: bool = True
    text: tuple[int, int, int] = (0, 0, 0)

    def to_dict(self) -> dict:
        return {"shown": self.shown, "corner": self.corner, "size": self.size, "box": self.box,
                "text": [int(v) for v in self.text]}

    @classmethod
    def from_dict(cls, values) -> Legend:
        legend = cls()
        if not isinstance(values, dict):
            return legend
        try:
            legend.shown = bool(values.get("shown", legend.shown))
            corner = str(values.get("corner", legend.corner))
            legend.corner = corner if corner in LEGEND_CORNERS else legend.corner
            legend.size = float(min(max(float(values.get("size", legend.size)), 4.0), 72.0))
            legend.box = bool(values.get("box", legend.box))
            text = tuple(int(min(max(int(v), 0), 255)) for v in values.get("text", legend.text))
            legend.text = text if len(text) == 3 else legend.text
        except (TypeError, ValueError):
            return cls()
        return legend


# ---------------------------------------------------------------------------------------------------------- painting
def outline_pen(material: Material, scale: float = 1.0) -> QtGui.QPen:
    """The pen of a material's outlines (``scale``: its width times this, for pictures larger than the screen)."""
    pen = QtGui.QPen(QtGui.QColor(*material.colour))
    pen.setWidthF(max(0.1, material.width * scale))
    pen.setStyle(LINE_STYLES.get(material.style, QtCore.Qt.PenStyle.SolidLine))
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap if material.style == "dot" else QtCore.Qt.PenCapStyle.FlatCap)
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    return pen


def _polygon(points: np.ndarray) -> QtGui.QPolygonF:
    return QtGui.QPolygonF([QtCore.QPointF(float(x), float(y)) for x, y in points])


def paint_outlines(painter: QtGui.QPainter, materials: list[Material], to_device, legend: Legend | None,
                   area: QtCore.QRectF, scale: float = 1.0) -> None:
    """The outlines of the materials shown (``to_device``: the host's coordinates (n × 2) to the painter's), and the
    legend in a corner of ``area`` (the map, in the painter's units); ``scale``: line widths and text times this."""
    painter.save()
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for material in materials:
        if not material.shown or not material.polygons:
            continue
        painter.setPen(outline_pen(material, scale))
        for points in material.polygons:
            if len(points) >= 2:
                painter.drawPolygon(_polygon(to_device(np.asarray(points, dtype=float))))
    if legend is not None and legend.shown:
        paint_legend(painter, materials, legend, area, scale)
    painter.restore()


def paint_legend(painter: QtGui.QPainter, materials: list[Material], legend: Legend, area: QtCore.QRectF,
                 scale: float = 1.0) -> None:
    """The legend — a piece of each material's line and its name — in its corner of ``area``."""
    entries = [m for m in materials if m.shown and m.legend]
    if not entries or area.width() < 10 or area.height() < 10:
        return
    font = QtGui.QFont(painter.font())
    font.setPixelSize(max(1, round(legend.size * 96.0 / 72.0 * scale)))
    painter.setFont(font)
    metrics = QtGui.QFontMetricsF(font)
    line_height = metrics.height() * 1.25
    pad = 0.45 * metrics.height()
    sample = 2.6 * metrics.height()
    text_width = max(metrics.horizontalAdvance(m.name) for m in entries)
    width = pad + sample + pad + text_width + pad
    height = pad + line_height * len(entries) + pad - 0.25 * metrics.height()
    margin = 8.0 * scale
    left = area.left() + margin if legend.corner.endswith("left") else area.right() - margin - width
    top = area.top() + margin if legend.corner.startswith("top") else area.bottom() - margin - height
    box = QtCore.QRectF(left, top, width, height)
    painter.save()
    if legend.box:
        painter.setPen(QtGui.QPen(QtGui.QColor(120, 120, 120), max(0.5, scale)))
        painter.setBrush(QtGui.QColor(255, 255, 255, 225))
        painter.drawRect(box)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for k, material in enumerate(entries):
        middle = top + pad + (k + 0.5) * line_height - 0.125 * metrics.height()
        painter.setPen(outline_pen(material, scale))
        painter.drawLine(QtCore.QPointF(left + pad, middle), QtCore.QPointF(left + pad + sample, middle))
        painter.setPen(QtGui.QColor(*legend.text))
        painter.drawText(QtCore.QPointF(left + 2 * pad + sample, middle + (metrics.ascent() - metrics.descent()) / 2),
                         material.name)
    painter.restore()


# --------------------------------------------------------------------------------------------------------- the layer
class OutlineLayer(pg.GraphicsObject):
    """The outlines of the materials on a map (an item of its view): drawn with their legend, and edited.

    ``to_view`` / ``from_view`` turn the host's coordinates (n × 2) into the view's (the map's axis units) and back.
    Modes (:meth:`set_mode`): "view" (the mouse pans and zooms the map), "edit" (the points of the chosen material:
    dragged; a double click on a side adds one; a right click or Delete removes one), "draw" (each click adds a point
    of a new outline of the chosen material; a double click or Enter closes it, Esc gives it up, a right click takes
    the last point back)."""

    edited = QtCore.Signal()           # an outline changed by hand (point moved, added, removed; outline drawn)
    picked = QtCore.Signal(int)        # a material chosen by a click on its outline (edit mode)
    mode_changed = QtCore.Signal(str)  # the mode set (also by the layer itself: an outline drawn, back to "edit")

    own_clicks = True  # (its clicks are not the map's: see ImagePlot._on_mouse_clicked)

    def __init__(self, plot, to_view: Callable[[np.ndarray], np.ndarray],
                 from_view: Callable[[np.ndarray], np.ndarray]):
        super().__init__()
        self.plot = plot
        self.to_view = to_view
        self.from_view = from_view
        self.materials: list[Material] = []
        self.legend = Legend()
        self.selected: int | None = None
        self.mode = "view"
        self.before_change: Callable[[], None] | None = None  # called before a change by hand (Undo keeps the state)
        self._drawing: list[tuple[float, float]] = []  # the points of the outline being drawn (view coordinates)
        self._hover: QtCore.QPointF | None = None
        self._drag: tuple[int, int] | None = None      # (outline, point) dragged
        self._vertex: tuple[int, int] | None = None    # the point chosen last (Delete removes it)
        self._bounds = QtCore.QRectF()
        self.setZValue(LAYER_Z)
        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)
        self.marks = _EditMarks(self)
        plot.plot.vb.addItem(self, ignoreBounds=True)
        plot.plot.vb.addItem(self.marks, ignoreBounds=True)
        self.refresh()

    # -- state
    def material(self) -> Material | None:
        if self.selected is None or not 0 <= self.selected < len(self.materials):
            return None
        return self.materials[self.selected]

    def set_materials(self, materials: list[Material]) -> None:
        self.materials = materials
        if self.selected is not None and self.selected >= len(materials):
            self.selected = len(materials) - 1 if materials else None
        self._vertex = None
        self.refresh()

    def select(self, index: int | None) -> None:
        self.selected = index if index is not None and 0 <= index < len(self.materials) else None
        self._vertex = None
        if self.mode == "draw":
            self._drawing = []
        self.refresh()

    def set_mode(self, mode: str) -> None:
        """"view", "edit" or "draw" (see the class)."""
        self.mode = mode if mode in ("view", "edit", "draw") else "view"
        self._drawing, self._drag, self._vertex = [], None, None
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton if self.mode == "view"
                                     else QtCore.Qt.MouseButton.LeftButton | QtCore.Qt.MouseButton.RightButton)
        if self.mode == "view":
            self.unsetCursor()
        self.refresh()
        self.mode_changed.emit(self.mode)

    def refresh(self) -> None:
        """Drawn again (the outlines, a style, the map's frame changed)."""
        bounds = self._compute_bounds()
        if bounds != self._bounds:
            self.prepareGeometryChange()
            self.marks.prepareGeometryChange()
            self._bounds = bounds
        self.update()
        self.marks.update()

    def _compute_bounds(self) -> QtCore.QRectF:
        if self.plot.data is None:
            return QtCore.QRectF()
        x0, y0, w, h = self.plot.extent
        rect = QtCore.QRectF(x0, y0, w, h).normalized()
        for material in self.materials:
            for points in material.polygons:
                if len(points):
                    view = self.to_view(np.asarray(points, dtype=float))
                    rect = rect.united(QtCore.QRectF(QtCore.QPointF(view[:, 0].min(), view[:, 1].min()),
                                                     QtCore.QPointF(view[:, 0].max(), view[:, 1].max())))
        return rect.adjusted(-0.02 * rect.width(), -0.02 * rect.height(), 0.02 * rect.width(), 0.02 * rect.height())

    def _drawable(self) -> bool:
        return self.plot.data is not None and not any(self.plot.log_axes())

    # -- painting
    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        return self._bounds

    def _device(self, transform: QtGui.QTransform):
        def to_device(points: np.ndarray) -> np.ndarray:
            view = self.to_view(points)
            x = transform.m11() * view[:, 0] + transform.m21() * view[:, 1] + transform.dx()
            y = transform.m12() * view[:, 0] + transform.m22() * view[:, 1] + transform.dy()
            return np.column_stack([x, y])
        return to_device

    def visible_area(self, transform: QtGui.QTransform) -> QtCore.QRectF:
        """The part of the map in view, in device pixels (the legend's corner is that of it)."""
        x0, y0, w, h = self.plot.extent
        frame = QtCore.QRectF(x0, y0, w, h).normalized()
        view = self.getViewBox()
        shown = frame.intersected(view.viewRect()) if view is not None else frame
        return transform.mapRect(shown if shown.isValid() else frame).normalized()

    def paint(self, painter, *_args) -> None:
        if not self._drawable():
            return
        transform = painter.transform()
        painter.save()
        painter.resetTransform()
        paint_outlines(painter, self.materials, self._device(transform), self.legend, self.visible_area(transform))
        painter.restore()

    def paint_picture(self, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The outlines and the legend on a picture of the whole map drawn in ``rect`` (for the map's
        :attr:`~.data_windows.ImagePlot.overlay_painters`)."""
        if self.plot.data is None:
            return
        x0, y0, w, h = self.plot.extent
        sx, sy = rect.width() / (w or 1.0), rect.height() / (h or 1.0)

        def to_device(points: np.ndarray) -> np.ndarray:
            view = self.to_view(points)
            return np.column_stack([rect.x() + (view[:, 0] - x0) * sx, rect.y() + (y0 + h - view[:, 1]) * sy])

        paint_outlines(painter, self.materials, to_device, self.legend, rect, scale)

    # -- the mouse
    def _pixel_size(self) -> tuple[float, float] | None:
        view = self.getViewBox()
        if view is None:
            return None
        try:
            sx, sy = view.viewPixelSize()
        except Exception:  # noqa: BLE001 (not laid out yet)
            return None
        return (abs(sx), abs(sy)) if sx and sy else None

    def near_point(self, pos: QtCore.QPointF, index: int | None = None) -> tuple[int, int] | None:
        """(outline, point) of the chosen material (or of material ``index``) within :data:`GRAB_PIXELS` of ``pos``
        (view coordinates)."""
        index = self.selected if index is None else index
        size = self._pixel_size()
        if size is None or index is None or not 0 <= index < len(self.materials):
            return None
        best, best_distance = None, float(GRAB_PIXELS)
        for p, points in enumerate(self.materials[index].polygons):
            if not len(points):
                continue
            view = self.to_view(np.asarray(points, dtype=float))
            distance = np.hypot((view[:, 0] - pos.x()) / size[0], (view[:, 1] - pos.y()) / size[1])
            k = int(np.argmin(distance))
            if distance[k] <= best_distance:
                best, best_distance = (p, k), float(distance[k])
        return best

    def near_side(self, pos: QtCore.QPointF, index: int | None = None) -> tuple[int, int, float] | None:
        """(outline, index of the side's first point, distance in screen pixels) of the side of material ``index``
        (default the chosen one) nearest to ``pos``, within :data:`GRAB_PIXELS`."""
        index = self.selected if index is None else index
        size = self._pixel_size()
        if size is None or index is None or not 0 <= index < len(self.materials):
            return None
        point = np.array([pos.x() / size[0], pos.y() / size[1]])
        best = None
        for p, points in enumerate(self.materials[index].polygons):
            if len(points) < 2:
                continue
            view = self.to_view(np.asarray(points, dtype=float)) / size
            start, end = view, np.roll(view, -1, axis=0)
            along = end - start
            length = np.einsum("ij,ij->i", along, along)
            with np.errstate(invalid="ignore", divide="ignore"):
                t = np.clip(np.einsum("ij,ij->i", point - start, along) / np.where(length > 0, length, 1.0), 0, 1)
            distance = np.hypot(*(start + along * t[:, None] - point).T)
            k = int(np.argmin(distance))
            if distance[k] <= GRAB_PIXELS and (best is None or distance[k] < best[2]):
                best = (p, k, float(distance[k]))
        return best

    def material_at(self, pos: QtCore.QPointF) -> int | None:
        """The material (shown) whose outline passes nearest to ``pos``, within :data:`GRAB_PIXELS`."""
        best = None
        for index, material in enumerate(self.materials):
            if not material.shown:
                continue
            side = self.near_side(pos, index)
            if side is not None and (best is None or side[2] < best[1]):
                best = (index, side[2])
        return None if best is None else best[0]

    def _changing(self) -> None:
        if self.before_change is not None:
            self.before_change()

    def hoverEvent(self, event) -> None:  # noqa: N802 (pyqtgraph's name)
        if self.mode == "view" or not self._drawable():
            return
        if event.isExit():
            self._hover = None
            self.unsetCursor()
            self.marks.update()
            return
        pos = event.pos()
        if self.mode == "draw":
            event.acceptClicks(QtCore.Qt.MouseButton.LeftButton)
            event.acceptClicks(QtCore.Qt.MouseButton.RightButton)
            self._hover = pos
            self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
            self.marks.update()
            return
        if self.near_point(pos) is not None:
            event.acceptDrags(QtCore.Qt.MouseButton.LeftButton)
            event.acceptClicks(QtCore.Qt.MouseButton.LeftButton)
            event.acceptClicks(QtCore.Qt.MouseButton.RightButton)
            self.setCursor(QtCore.Qt.CursorShape.SizeAllCursor)
        elif self.near_side(pos) is not None or self.material_at(pos) is not None:
            event.acceptClicks(QtCore.Qt.MouseButton.LeftButton)
            self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()

    def mouseClickEvent(self, event) -> None:  # noqa: N802 (pyqtgraph's name)
        if self.mode == "view" or not self._drawable():
            event.ignore()
            return
        pos = event.pos()
        left = event.button() == QtCore.Qt.MouseButton.LeftButton
        right = event.button() == QtCore.Qt.MouseButton.RightButton
        if self.mode == "draw":
            if self.material() is None:
                event.ignore()
                return
            if left and event.double():
                self.finish_drawing()
            elif left:
                self._drawing.append((pos.x(), pos.y()))
            elif right and self._drawing:
                self._drawing.pop()
            else:
                event.ignore()
                return
            event.accept()
            self.marks.update()
            return
        material = self.material()
        if left and event.double() and material is not None:
            side = self.near_side(pos)
            if side is not None:
                p, k, _distance = side
                self._changing()
                point = self.from_view(np.array([[pos.x(), pos.y()]]))[0]
                material.polygons[p] = np.insert(np.asarray(material.polygons[p], dtype=float), k + 1, point, axis=0)
                self._vertex = (p, k + 1)
                event.accept()
                self.refresh()
                self.edited.emit()
                return
        near = self.near_point(pos)
        if left and near is not None:
            self._vertex = near
            event.accept()
            self.marks.update()
            return
        if right and near is not None:
            self._vertex = near
            self.delete_point()
            event.accept()
            return
        if left:
            index = self.material_at(pos)
            if index is not None and index != self.selected:
                event.accept()
                self.picked.emit(index)
                return
        event.ignore()

    def mouseDragEvent(self, event) -> None:  # noqa: N802 (pyqtgraph's name)
        if self.mode != "edit" or event.button() != QtCore.Qt.MouseButton.LeftButton or self.material() is None:
            event.ignore()
            return
        if event.isStart():
            near = self.near_point(event.buttonDownPos())
            if near is None:
                event.ignore()  # (the view pans)
                return
            self._changing()
            self._drag = self._vertex = near
        if self._drag is None:
            event.ignore()
            return
        event.accept()
        p, k = self._drag
        pos = event.pos()
        points = self.material().polygons[p]
        points[k] = self.from_view(np.array([[pos.x(), pos.y()]]))[0]
        self.update()
        self.marks.update()
        if event.isFinish():
            self._drag = None
            self.refresh()
            self.edited.emit()

    # -- editing by the keys (the host's shortcuts)
    def delete_point(self) -> bool:
        """The point chosen last removed (an outline left with fewer than three points: removed whole)."""
        material = self.material()
        if self.mode != "edit" or material is None or self._vertex is None:
            return False
        p, k = self._vertex
        if not (0 <= p < len(material.polygons) and 0 <= k < len(material.polygons[p])):
            self._vertex = None
            return False
        self._changing()
        points = np.delete(np.asarray(material.polygons[p], dtype=float), k, axis=0)
        if len(points) < 3:
            del material.polygons[p]
            self._vertex = None
        else:
            material.polygons[p] = points
            self._vertex = (p, min(k, len(points) - 1))
        self.refresh()
        self.edited.emit()
        return True

    def finish_drawing(self) -> bool:
        """The outline being drawn closed and added to the chosen material (at least three points); back to "edit"."""
        material = self.material()
        points = list(self._drawing)
        if len(points) >= 2 and math.dist(points[-1], points[-2]) < 1e-12:
            points.pop()  # (the double click's first click)
        size = self._pixel_size()
        if size is not None and len(points) >= 2:  # (a double click: its first click added a point there)
            (x1, y1), (x2, y2) = points[-1], points[-2]
            if math.hypot((x1 - x2) / size[0], (y1 - y2) / size[1]) < 3:
                points.pop()
        if material is None or len(points) < 3:
            return False
        self._changing()
        material.polygons.append(self.from_view(np.array(points, dtype=float)))
        self._drawing = []
        self.set_mode("edit")
        self.edited.emit()
        return True

    def cancel_drawing(self) -> None:
        if self._drawing:
            self._drawing = []
            self.marks.update()


class _EditMarks(pg.GraphicsObject):
    """The points of the material edited and the outline being drawn (left out of copies)."""

    def __init__(self, layer: OutlineLayer):
        super().__init__()
        self.layer = layer
        self.setZValue(LAYER_Z + 1)
        self.setData(HIDDEN_IN_COPIES, True)
        self.setAcceptedMouseButtons(QtCore.Qt.MouseButton.NoButton)

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        bounds = QtCore.QRectF(self.layer.boundingRect())  # (and around it: the line to the mouse while drawing)
        return bounds.adjusted(-bounds.width(), -bounds.height(), bounds.width(), bounds.height())

    def paint(self, painter, *_args) -> None:
        layer = self.layer
        material = layer.material()
        if layer.mode == "view" or material is None or not layer._drawable():
            return
        transform = painter.transform()
        to_device = layer._device(transform)
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colour = QtGui.QColor(*material.colour)
        half = HANDLE_PIXELS / 2
        if layer.mode == "edit":
            painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.0))
            for p, points in enumerate(material.polygons):
                for k, (x, y) in enumerate(to_device(np.asarray(points, dtype=float))):
                    painter.setBrush(colour if layer._vertex == (p, k) else QtGui.QColor(255, 255, 255))
                    painter.drawRect(QtCore.QRectF(x - half, y - half, HANDLE_PIXELS, HANDLE_PIXELS))
        else:
            points = list(layer._drawing)
            if layer._hover is not None and points:
                points.append((layer._hover.x(), layer._hover.y()))
            if points:
                device = np.column_stack([
                    transform.m11() * np.array([p[0] for p in points]) + transform.m21() * np.array(
                        [p[1] for p in points]) + transform.dx(),
                    transform.m12() * np.array([p[0] for p in points]) + transform.m22() * np.array(
                        [p[1] for p in points]) + transform.dy()])
                pen = outline_pen(material)
                painter.setPen(pen)
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawPolyline(_polygon(device))
                painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0), 1.0))
                painter.setBrush(colour)
                for x, y in device[:len(layer._drawing)]:
                    painter.drawEllipse(QtCore.QPointF(x, y), half * 0.8, half * 0.8)
        painter.restore()


# -------------------------------------------------------------------------------------------------------- the editor
def _cell_checkbox(checked: bool, tip: str) -> QtWidgets.QTableWidgetItem:
    item = QtWidgets.QTableWidgetItem()
    item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable
                  | QtCore.Qt.ItemFlag.ItemIsSelectable)
    item.setCheckState(QtCore.Qt.CheckState.Checked if checked else QtCore.Qt.CheckState.Unchecked)
    item.setToolTip(tip)
    return item


class OutlinesEditor(QtWidgets.QWidget):
    """The materials of an :class:`OutlineLayer`: a table (name, colour, width, line style, shown, in the legend), the
    buttons that add and remove a material, draw an outline by hand and edit the points of one, Undo; the legend's
    settings.  ``changed``: anything changed (the host redraws its pictures, keeps the state)."""

    changed = QtCore.Signal()
    selection_changed = QtCore.Signal(int)  # the material chosen (−1: none)
    material_added = QtCore.Signal(int)
    material_removed = QtCore.Signal(int)

    COLUMNS = ("Material", "Colour", "Width", "Line", "Shown", "Legend")

    def __init__(self, layer: OutlineLayer, parent=None):
        super().__init__(parent)
        self.layer = layer
        self._undo: list[list[Material]] = []
        self._filling = False
        layer.before_change = self.remember
        layer.edited.connect(self._edited_by_hand)
        layer.picked.connect(self.select)
        layer.mode_changed.connect(self._mode_changed_by_layer)

        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for column in range(1, len(self.COLUMNS)):
            header.setSectionResizeMode(column, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.table.setToolTip("The materials outlined: double-click a name to change it; the line of each (colour, "
                              "width, style), whether it is drawn and listed in the legend")
        self.table.itemChanged.connect(self._item_changed)
        self.table.itemSelectionChanged.connect(self._selection_changed)

        self.btn_add = QtWidgets.QPushButton("Add material")
        self.btn_add.setToolTip("Add a material to outline (another flake of the stack)")
        self.btn_remove = QtWidgets.QPushButton("Remove")
        self.btn_remove.setToolTip("Remove the chosen material and its outlines")
        self.btn_draw = QtWidgets.QPushButton("Draw by hand")
        self.btn_draw.setCheckable(True)
        self.btn_draw.setToolTip("Draw an outline of the chosen material on the map, point by point: click each "
                                 "corner; double-click (or Enter) closes it, Esc gives it up, a right click takes back "
                                 "the last point")
        self.btn_edit = QtWidgets.QPushButton("Edit points")
        self.btn_edit.setCheckable(True)
        delete = portable.delete_keys()[0].toString(QtGui.QKeySequence.SequenceFormat.NativeText)
        self.btn_edit.setToolTip(f"Adjust the outlines of the chosen material on the map: drag a point; double-click a "
                                 f"side to add one; right-click a point (or choose it and press {delete}) to remove "
                                 f"it; click another outline to choose its material")
        self.btn_clear = QtWidgets.QPushButton("Clear outlines")
        self.btn_clear.setToolTip("Remove the outlines of the chosen material (its line and name stay)")
        self.btn_undo = QtWidgets.QPushButton("Undo")
        self.btn_undo.setToolTip("Undo the last change of the outlines (Ctrl+Z)")
        self.btn_undo.setEnabled(False)
        self.btn_add.clicked.connect(self.add_material)
        self.btn_remove.clicked.connect(self.remove_material)
        self.btn_clear.clicked.connect(self.clear_outlines)
        self.btn_undo.clicked.connect(self.undo)
        self.btn_draw.toggled.connect(lambda on: self._mode_button("draw", on))
        self.btn_edit.toggled.connect(lambda on: self._mode_button("edit", on))
        buttons = QtWidgets.QGridLayout()
        for k, button in enumerate((self.btn_add, self.btn_remove, self.btn_clear, self.btn_draw, self.btn_edit,
                                    self.btn_undo)):
            buttons.addWidget(button, k // 3, k % 3)

        # -- the legend
        self.check_legend = QtWidgets.QCheckBox("Legend")
        self.check_legend.setToolTip("Show the legend of the lines on the map (and on its copies and saved pictures)")
        self.combo_corner = QtWidgets.QComboBox()
        for key, text in LEGEND_CORNERS.items():
            self.combo_corner.addItem(text, key)
        self.combo_corner.setToolTip("The corner of the map where the legend is")
        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(4.0, 72.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setSuffix(" pt")
        self.spin_size.setToolTip("The size of the legend's text")
        self.check_box = QtWidgets.QCheckBox("Box")
        self.check_box.setToolTip("A white box behind the legend")
        self.btn_text = ColourButton((0, 0, 0), "Legend text colour")
        self.btn_text.setToolTip("The colour of the legend's text")
        legend = QtWidgets.QHBoxLayout()
        for widget in (self.check_legend, self.combo_corner, self.spin_size, self.check_box, self.btn_text):
            legend.addWidget(widget)
        legend.addStretch(1)
        self.check_legend.toggled.connect(self._legend_changed)
        self.combo_corner.currentIndexChanged.connect(self._legend_changed)
        self.spin_size.valueChanged.connect(self._legend_changed)
        self.check_box.toggled.connect(self._legend_changed)
        self.btn_text.colour_changed.connect(self._legend_changed)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons)
        layout.addLayout(legend)
        self.fill()

    # -- the table
    def fill(self) -> None:
        """The table and the legend's settings from the layer."""
        self._filling = True
        try:
            selected = self.layer.selected
            self.table.setRowCount(0)
            for row, material in enumerate(self.layer.materials):
                self.table.insertRow(row)
                name = QtWidgets.QTableWidgetItem(material.name)
                name.setToolTip("The material's name (in the legend): double-click to change it")
                self.table.setItem(row, 0, name)
                colour = ColourButton(material.colour, "Line colour")
                colour.colour_changed.connect(lambda value, m=material: self._set(m, "colour", tuple(value)))
                self.table.setCellWidget(row, 1, colour)
                width = QtWidgets.QDoubleSpinBox()
                width.setRange(0.1, 50.0)
                width.setDecimals(1)
                width.setSingleStep(0.5)
                width.setSuffix(" px")
                width.setValue(material.width)
                width.setToolTip("The width of the line (screen pixels; pictures saved larger scale it)")
                width.valueChanged.connect(lambda value, m=material: self._set(m, "width", float(value)))
                self.table.setCellWidget(row, 2, width)
                style = QtWidgets.QComboBox()
                for key in LINE_STYLES:
                    style.addItem(line_style_text(key), key)
                style.setCurrentIndex(max(0, style.findData(material.style)))
                style.setToolTip("Solid, dashed, dotted... line")
                style.currentIndexChanged.connect(
                    lambda _i, m=material, s=style: self._set(m, "style", s.currentData()))
                self.table.setCellWidget(row, 3, style)
                self.table.setItem(row, 4, _cell_checkbox(material.shown, "Draw the outlines of this material"))
                self.table.setItem(row, 5, _cell_checkbox(material.legend, "List this material in the legend"))
            if selected is not None and 0 <= selected < self.table.rowCount():
                self.table.selectRow(selected)
            legend = self.layer.legend
            self.check_legend.setChecked(legend.shown)
            self.combo_corner.setCurrentIndex(max(0, self.combo_corner.findData(legend.corner)))
            self.spin_size.setValue(legend.size)
            self.check_box.setChecked(legend.box)
            self.btn_text.set_colour(legend.text)
        finally:
            self._filling = False
        self._update_buttons()

    def _set(self, material: Material, name: str, value) -> None:
        if self._filling or getattr(material, name) == value:
            return
        self.remember()
        setattr(material, name, value)
        self.layer.refresh()
        self.changed.emit()

    def _item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if self._filling or not 0 <= item.row() < len(self.layer.materials):
            return
        material = self.layer.materials[item.row()]
        if item.column() == 0:
            text = item.text().strip() or material.name
            if text != material.name:
                self._set(material, "name", text)
            if item.text() != text:
                self._filling = True
                item.setText(text)
                self._filling = False
        elif item.column() in (4, 5):
            self._set(material, "shown" if item.column() == 4 else "legend",
                      item.checkState() == QtCore.Qt.CheckState.Checked)

    def _selection_changed(self) -> None:
        if self._filling:
            return
        rows = {index.row() for index in self.table.selectedIndexes()}
        index = min(rows) if rows else None
        self.layer.select(index)
        self._update_buttons()
        self.selection_changed.emit(-1 if index is None else index)

    def select(self, index: int) -> None:
        """Choose material ``index`` (its row selected)."""
        if 0 <= index < self.table.rowCount():
            self.table.selectRow(index)

    def selected(self) -> int | None:
        return self.layer.selected

    def _update_buttons(self) -> None:
        chosen = self.layer.material() is not None
        for button in (self.btn_remove, self.btn_draw, self.btn_edit, self.btn_clear):
            button.setEnabled(chosen)
        self.btn_undo.setEnabled(bool(self._undo))
        if not chosen:
            self.stop_editing()

    # -- the materials
    def add_material(self) -> None:
        self.remember()
        self.layer.materials.append(next_material(self.layer.materials))
        index = len(self.layer.materials) - 1
        self.layer.selected = index
        self.fill()
        self.material_added.emit(index)
        self.layer.refresh()
        self.changed.emit()

    def remove_material(self) -> None:
        index = self.layer.selected
        if index is None:
            return
        self.remember()
        del self.layer.materials[index]
        self.layer.selected = min(index, len(self.layer.materials) - 1) if self.layer.materials else None
        self.fill()
        self.material_removed.emit(index)
        self.layer.refresh()
        self.changed.emit()
        self.selection_changed.emit(-1 if self.layer.selected is None else self.layer.selected)

    def clear_outlines(self) -> None:
        material = self.layer.material()
        if material is None or not material.polygons:
            return
        self.remember()
        material.polygons = []
        self.layer.refresh()
        self._edited_by_hand()

    # -- the modes
    def _mode_button(self, mode: str, on: bool) -> None:
        if on:
            self.layer.set_mode(mode)
        elif self.layer.mode == mode:
            self.layer.set_mode("view")

    def _mode_changed_by_layer(self, mode: str) -> None:
        for button, own in ((self.btn_draw, "draw"), (self.btn_edit, "edit")):
            button.blockSignals(True)
            button.setChecked(mode == own)
            button.blockSignals(False)

    def stop_editing(self) -> None:
        """Back to the "view" mode (the editor's window closed)."""
        if self.layer.mode != "view":
            self.layer.set_mode("view")

    # -- the legend
    def _legend_changed(self, *_args) -> None:
        if self._filling:
            return
        legend = self.layer.legend
        legend.shown = self.check_legend.isChecked()
        legend.corner = self.combo_corner.currentData() or legend.corner
        legend.size = float(self.spin_size.value())
        legend.box = self.check_box.isChecked()
        legend.text = tuple(self.btn_text.colour)
        self.layer.refresh()
        self.changed.emit()

    # -- undo
    def remember(self) -> None:
        """The materials as they are, for Undo (before a change)."""
        self._undo.append([m.copy() for m in self.layer.materials])
        del self._undo[:-UNDO_DEPTH]
        self.btn_undo.setEnabled(True)

    def undo(self) -> None:
        if not self._undo:
            return
        materials = self._undo.pop()
        self.layer.set_materials(materials)
        self.fill()
        self.layer.refresh()
        self.btn_undo.setEnabled(bool(self._undo))
        self.changed.emit()
        self._edited_by_hand(remembered=False)

    def _edited_by_hand(self, remembered: bool = True) -> None:
        """An outline changed by hand: the material is no more redrawn from what the tool finds (until its points or
        settings change there)."""
        material = self.layer.material()
        if remembered and material is not None and isinstance(material.detection, dict):
            material.detection["by_hand"] = True
        self.changed.emit()

    def install_undo(self, widget: QtWidgets.QWidget) -> QtGui.QShortcut:
        """Ctrl+Z (Undo) on ``widget`` and its children — a window of its own: in a data window the main window's
        Ctrl+Z undoes the last process."""
        shortcut = QtGui.QShortcut(QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Undo), widget)
        shortcut.setContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.undo)
        return shortcut


def install_layer_keys(layer: OutlineLayer, widget: QtWidgets.QWidget) -> list[QtGui.QShortcut]:
    """The keys of an outline layer on ``widget`` and its children: Delete — on a Mac the key marked delete — (the
    point chosen; while editing points), Enter (close the outline drawn) and Esc (give it up; while drawing) — on only
    in those modes, so that they keep their usual work elsewhere."""
    shortcuts = []
    keys = [(key, layer.delete_point, "edit") for key in portable.delete_keys()]
    keys += [(QtGui.QKeySequence(key), action, "draw")
             for key, action in ((QtCore.Qt.Key.Key_Return, layer.finish_drawing),
                                 (QtCore.Qt.Key.Key_Enter, layer.finish_drawing),
                                 (QtCore.Qt.Key.Key_Escape, layer.cancel_drawing))]
    for key, action, mode in keys:
        shortcut = QtGui.QShortcut(key, widget)
        shortcut.setContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(action)
        shortcut.setEnabled(layer.mode == mode)
        shortcuts.append((shortcut, mode))

    def update(current: str) -> None:
        for shortcut, mode in shortcuts:
            try:
                shortcut.setEnabled(current == mode)
            except RuntimeError:  # (the widget is gone)
                pass

    layer.mode_changed.connect(update)
    return [s for s, _mode in shortcuts]


# -------------------------------------------------------------------------------------------------------- the window
def picture_colours(dataset, data: Callable[[int], np.ndarray] | None = None) -> np.ndarray | None:
    """The natural colours of a picture's channels (*Red*, *Green*, *Blue*, or *Intensity* / *Grey* alone), rows × cols
    × 3 in 0…255 (16-bit pictures brought down), or None; ``data(k)``: channel k's values (default its data)."""
    names = [c.name for c in dataset.channels]
    values = data if data is not None else (lambda k: dataset.channels[k].data)
    if all(name in names for name in ("Red", "Green", "Blue")):
        layers = [np.asarray(values(names.index(name)), dtype=float) for name in ("Red", "Green", "Blue")]
    else:
        grey = next((names.index(n) for n in ("Intensity", "Grey") if n in names), None)
        if grey is None:
            return None
        layers = [np.asarray(values(grey), dtype=float)] * 3
    if len({layer.shape for layer in layers}) != 1:
        return None
    rgb = np.stack(layers, axis=-1)
    top = float(np.nanmax(rgb)) if rgb.size and np.isfinite(rgb).any() else 0.0
    if top > 255.0:  # (a 16-bit picture)
        rgb = rgb * (255.0 / 65535.0 if top <= 65535.0 else 255.0 / top)
    return np.clip(np.nan_to_num(rgb), 0.0, 255.0)


class HeterostructureWindow(ImageWindow):
    """The result of vdW heterostructures edges: the optical picture (its channels *Grey*, *Red*, *Green*, *Blue*, its
    true size) in its natural colours (*Natural colours*; else the channel chosen, in the colour map), the outlines of
    the materials and their legend over it — kept with the window, drawn on its copies and saved pictures, restyled and
    adjusted in *Outlines...*.  The outlines are in the frame's coordinates (metres): a zoom of the window keeps
    them."""

    def __init__(self, dataset, parent=None, options: dict | None = None):
        super().__init__(dataset, parent, options=options)
        stored = (dataset.metadata or {}).get(HETEROSTRUCTURE_FORMAT)
        stored = stored if isinstance(stored, dict) else {}
        self.layer = OutlineLayer(self.plot, self._to_view, self._from_view)
        self.layer.set_materials(materials_from_list(stored.get("materials")))
        self.layer.legend = Legend.from_dict(stored.get("legend"))
        self.layer.edited.connect(self._outlines_changed)
        self.plot.overlay_painters.append(lambda _plot, painter, rect, scale: self.layer.paint_picture(painter, rect,
                                                                                                         scale))
        self._editor_window: QtWidgets.QDialog | None = None
        self._colorbar_before: bool | None = None
        self.check_natural = QtWidgets.QCheckBox("Natural colours")
        self.check_natural.setToolTip("Show the picture in its own colours (off: the channel chosen, in the colour "
                                      "map)")
        self.check_natural.setEnabled(picture_colours(dataset) is not None)
        self.check_natural.setChecked(self.check_natural.isEnabled() and bool(stored.get("natural", True)))
        self.btn_outlines = QtWidgets.QPushButton("Outlines...")
        self.btn_outlines.setToolTip("The outlined materials: their lines (colour, width, solid or dashed...), the "
                                     "legend, and the points of the outlines adjusted by hand")
        self.btn_outlines.clicked.connect(self.edit_outlines)
        bar = self.view.layout().itemAt(0).layout()
        index = bar.indexOf(self.combo_channel) + 1
        bar.insertSpacing(index, 12)
        bar.insertWidget(index + 1, self.check_natural)
        bar.insertSpacing(index + 2, 12)
        bar.insertWidget(index + 3, self.btn_outlines)
        self.check_natural.toggled.connect(self._show_natural)
        self.displayed_changed.connect(self._displayed_changed)
        install_layer_keys(self.layer, self.plot)
        self._show_natural()

    # -- coordinates: the frame's metres (as the scanner's: its centre, its rotation) to the view's
    def _frame(self) -> tuple[float, float, float, float, float, float, float]:
        ds = self.dataset
        x0, y0, w, h = self.plot.extent
        return float(ds.x_offset), float(ds.y_offset), math.radians(float(ds.angle or 0.0)), x0, y0, w, h

    def _to_view(self, points: np.ndarray) -> np.ndarray:
        xc, yc, angle, x0, y0, w, h = self._frame()
        p = np.asarray(points, dtype=float).reshape(-1, 2)
        dx, dy = p[:, 0] - xc, p[:, 1] - yc
        c, s = math.cos(angle), math.sin(angle)
        return np.column_stack([x0 + w / 2 + dx * c + dy * s, y0 + h / 2 - dx * s + dy * c])

    def _from_view(self, points: np.ndarray) -> np.ndarray:
        xc, yc, angle, x0, y0, w, h = self._frame()
        p = np.asarray(points, dtype=float).reshape(-1, 2)
        lx, ly = p[:, 0] - x0 - w / 2, p[:, 1] - y0 - h / 2
        c, s = math.cos(angle), math.sin(angle)
        return np.column_stack([xc + lx * c - ly * s, yc + lx * s + ly * c])

    # -- natural colours
    def natural_colours(self) -> np.ndarray | None:
        """The picture's colours as processed (rows × cols × 3), or None (no colour channels)."""
        return picture_colours(self.dataset, self.processed_data)

    def _show_natural(self, *_args) -> None:
        natural = self.check_natural.isChecked()
        self.plot.set_true_colours(self.natural_colours() if natural else None)
        if natural and self.plot.true_colours_shown():
            if self._colorbar_before is None:
                self._colorbar_before = self.plot.colorbar_visible()
            self.plot.set_colorbar_visible(False)  # (the colour map does not colour the picture)
        elif self._colorbar_before is not None:
            self.plot.set_colorbar_visible(self._colorbar_before)
            self._colorbar_before = None
        self.layer.refresh()

    def _displayed_changed(self) -> None:
        if getattr(self, "check_natural", None) is not None and self.check_natural.isChecked():
            self.plot.set_true_colours(self.natural_colours())
        if getattr(self, "layer", None) is not None:
            self.layer.refresh()

    # -- the outlines
    def outlines_state(self) -> dict:
        """The outlines and the legend as JSON-compatible values (the frame's metres)."""
        colorbar = self._colorbar_before if self._colorbar_before is not None else self.plot.colorbar_visible()
        return {"materials": [m.to_dict() for m in self.layer.materials], "legend": self.layer.legend.to_dict(),
                "natural": self.check_natural.isChecked(), "colorbar": bool(colorbar)}

    def set_outlines_state(self, state: dict) -> None:
        if not isinstance(state, dict):
            return
        if isinstance(state.get("materials"), list):
            self.layer.set_materials(materials_from_list(state["materials"]))
        if "legend" in state:
            self.layer.legend = Legend.from_dict(state["legend"])
        if "natural" in state and self.check_natural.isEnabled():
            self.check_natural.blockSignals(True)
            self.check_natural.setChecked(bool(state["natural"]))
            self.check_natural.blockSignals(False)
        if "colorbar" in state:  # (the colour bar wanted without the natural colours: shown again when they are off)
            if self.check_natural.isChecked():
                self._colorbar_before = bool(state["colorbar"])
            else:
                self._colorbar_before = None
                self.plot.set_colorbar_visible(bool(state["colorbar"]))
        self._show_natural()
        if self._editor_window is not None:
            editor = self._editor_window.findChild(OutlinesEditor)
            if editor is not None:
                editor.fill()
        self.layer.refresh()

    def _outlines_changed(self) -> None:
        self.layer.refresh()
        self.displayed_changed.emit()

    def edit_outlines(self) -> QtWidgets.QDialog:
        """*Outlines...*: the editor of the outlines (one window per data window)."""
        window = self._editor_window
        if window is not None:
            try:
                window.show()
                window.raise_()
                window.activateWindow()
                return window
            except RuntimeError:  # (already gone)
                self._editor_window = None
        window = QtWidgets.QDialog(self)
        window.setWindowTitle(f"Outlines — {self.dataset.name}")
        window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        editor = OutlinesEditor(self.layer, window)
        editor.changed.connect(self._outlines_changed)
        editor.install_undo(window)
        install_layer_keys(self.layer, window)
        if self.layer.materials and self.layer.selected is None:
            editor.select(0)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(window.close)
        layout = QtWidgets.QVBoxLayout(window)
        hint = QtWidgets.QLabel("Choose a material, then <i>Edit points</i> to drag, add (double-click a side) or "
                                "remove (right click) the points of its outlines on the map, or <i>Draw by hand</i> to "
                                "draw a new outline.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addWidget(editor, 1)
        layout.addWidget(buttons)
        window.finished.connect(lambda *_args: editor.stop_editing())
        window.destroyed.connect(lambda *_args: setattr(self, "_editor_window", None))
        window.resize(560, 380)
        self._editor_window = window
        window.show()
        return window

    # -- kept with the window
    def view_state(self) -> dict:
        state = super().view_state()
        state["outlines"] = self.outlines_state()
        return state

    def apply_view_state(self, state: dict) -> None:
        super().apply_view_state(state)
        if isinstance(state.get("outlines"), dict):
            self.set_outlines_state(state["outlines"])
        else:
            self._show_natural()

    def processed_dataset(self):
        """The dataset with the outlines as they are now (a zoom or a duplicate keeps them)."""
        dataset, state = super().processed_dataset()
        metadata = dict(dataset.metadata or {})
        metadata[HETEROSTRUCTURE_FORMAT] = self.outlines_state()
        return dataclasses.replace(dataset, metadata=metadata), state
