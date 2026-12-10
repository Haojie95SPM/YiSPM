# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The 3D view of a QPI window: the maps of the stack at several energies, one above the other along the energy axis
in perspective, the line cut drawn on each of them and its dispersion as a vertical sheet through the stack.

Drawn by QPainter, each map projected onto its plane (an exact projective transform of its picture), from the lowest
energy to the highest with the sheet between two maps after the lower one: seen from above, a map lies in front of
everything below it and the sheet under a map in front of the map below — so no depth buffer is needed, and the
picture is the same everywhere (copied and saved like the other plots).  The camera turns as in the 3D view of images
(:mod:`.surface3d`): rotation about the energy axis, tilt (0: from above), orthogonal or perspective projection.

* :class:`Stack3DSettings` - the maps drawn, the camera, the sheet, the labels
* :class:`StackScene`      - what is drawn (made by the window: the pictures of the maps, the cut, the dispersion)
* :func:`render_stack`     - the picture
* :class:`Stack3DPanel`    - the view (mouse: rotate, tilt, zoom, move) with its controls
"""

from __future__ import annotations

import dataclasses
import math

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import format_quantity
from .portable import figure_pt  # (texts of figures as large on macOS as elsewhere)

PROJECTIONS = {"orthogonal": "Orthogonal", "perspective": "Perspective"}
STACK3D_FORMAT = "Stack 3D view"  # source_format of a 3D view opened in a window of its own (.stack3d_window)
CAMERA_DISTANCE = 2.5   # perspective: the eye this many sizes of the stack away
LABEL_ROOM = 92         # pixels on the right for the energies
TITLE_ROOM = 22         # pixels on top for the name of the energy axis
MAP_PEN = QtGui.QColor(90, 90, 90)
CURRENT_PEN = QtGui.QColor(220, 40, 40)   # the map shown in the window (as the red line of the spectrum)
CUT_COLOUR = QtGui.QColor(255, 190, 0)     # the line cut (as on the map)
EDGE_COLOUR = QtGui.QColor(170, 170, 170)


@dataclasses.dataclass
class Stack3DSettings:
    """How the stack is drawn (angles in degrees; offsets in % of the picture)."""

    slices: int = 7               # maps drawn, spread evenly over the energies (the map shown is added)
    rotation: float = 35.0        # around the energy axis
    tilt: float = 60.0            # 0: seen from above, 90: from the side (kept within 5 … 85)
    height: float = 1.6           # length of the energy axis, in sizes of the maps
    projection: str = "orthogonal"
    cut_plane: bool = True        # the dispersion as a sheet through the stack
    opacity: float = 0.85         # of the maps (below 1: the sheet and the maps below show through)
    labels: bool = True           # the energy of each map
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "Stack3DSettings":
        settings = cls()
        for field in dataclasses.fields(cls):
            if not data or field.name not in data:
                continue
            default = getattr(settings, field.name)
            try:
                value = (bool(data[field.name]) if isinstance(default, bool) else
                         int(data[field.name]) if isinstance(default, int) else
                         float(data[field.name]) if isinstance(default, float) else str(data[field.name]))
            except (TypeError, ValueError):
                continue
            setattr(settings, field.name, value)
        if settings.projection not in PROJECTIONS:
            settings.projection = "orthogonal"
        settings.tilt = min(max(settings.tilt, 5.0), 85.0)
        settings.slices = min(max(settings.slices, 1), 64)
        settings.opacity = min(max(settings.opacity, 0.1), 1.0)
        return settings


@dataclasses.dataclass
class StackScene:
    """What the 3D view draws (see :meth:`.qpi_window.QPIWindow.stack_scene`)."""

    maps: list[tuple[float, QtGui.QImage]]       # (energy, picture: first row on top), energies ascending
    width: float = 1.0                           # the frame's proportions (the larger side 1)
    length: float = 1.0
    current: float | None = None                 # the energy of the map shown in the window (outlined in red)
    energy_quantity: tuple[str, str] = ("E", "")
    # the line cut: (start, end) as fractions of the frame (x from the left, y from the bottom)
    cut: tuple[tuple[float, float], tuple[float, float]] | None = None
    dispersion: QtGui.QImage | None = None       # the dispersion: columns along the cut, rows the energy (highest on top)
    # its picture's edges: the fractions of the way along the cut at its left and right, the energies at its top, bottom
    dispersion_edges: tuple[float, float, float, float] | None = None


def _project(x: float, y: float, z: float, s: Stack3DSettings, size: float) -> tuple[float, float]:
    """World -> screen (x right, y up), before fitting (as :func:`.surface3d._project`)."""
    phi, theta = math.radians(s.rotation), math.radians(s.tilt)
    x1 = x * math.cos(phi) - y * math.sin(phi)
    y1 = x * math.sin(phi) + y * math.cos(phi)
    sx, sy = x1, y1 * math.cos(theta) + z * math.sin(theta)
    if s.projection == "perspective":
        depth = -y1 * math.sin(theta) + z * math.cos(theta)
        factor = CAMERA_DISTANCE * size / (CAMERA_DISTANCE * size - depth)
        sx, sy = sx * factor, sy * factor
    return sx, sy


class _Geometry:
    """The stack in world units (the larger side of the maps 1, the energy axis ``height`` long, centred on the origin)
    and its projection onto a picture."""

    def __init__(self, scene: StackScene, settings: Stack3DSettings, rect: QtCore.QRectF, labels: bool):
        self.scene, self.s = scene, settings
        energies = [e for e, _ in scene.maps]
        self.low, self.high = (min(energies), max(energies)) if energies else (0.0, 1.0)
        self.height = settings.height
        self.size = max(scene.width, scene.length, self.height)
        w, l, h = scene.width, scene.length, self.height
        corners = [_project(x, y, z, settings, self.size) for x in (-w / 2, w / 2) for y in (-l / 2, l / 2)
                   for z in (-h / 2, h / 2)]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        area = rect.adjusted(8, 8 + (TITLE_ROOM if labels else 0), -(LABEL_ROOM if labels else 8), -8)
        span_x, span_y = max(max(xs) - min(xs), 1e-9), max(max(ys) - min(ys), 1e-9)
        self.scale = min(area.width() / span_x, area.height() / span_y) * settings.zoom
        self.cx, self.cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        self.origin = QtCore.QPointF(area.center().x() + settings.offset_x / 100.0 * rect.width(),
                                     area.center().y() - settings.offset_y / 100.0 * rect.height())

    def z(self, energy: float) -> float:
        if self.high <= self.low:
            return 0.0
        return (energy - self.low) / (self.high - self.low) * self.height - self.height / 2

    def point(self, fx: float, fy: float, energy: float) -> QtCore.QPointF:
        """A place of the frame (fractions from its left and bottom) at an energy, on the picture."""
        x, y = (fx - 0.5) * self.scene.width, (fy - 0.5) * self.scene.length
        sx, sy = _project(x, y, self.z(energy), self.s, self.size)
        return QtCore.QPointF(self.origin.x() + (sx - self.cx) * self.scale,
                              self.origin.y() - (sy - self.cy) * self.scale)

    def plane(self, energy: float) -> QtGui.QPolygonF:
        """The corners of a map — top left, top right, bottom right, bottom left as its picture's."""
        return QtGui.QPolygonF([self.point(0, 1, energy), self.point(1, 1, energy), self.point(1, 0, energy),
                                self.point(0, 0, energy)])


def _draw_picture(painter: QtGui.QPainter, image: QtGui.QImage, corners: QtGui.QPolygonF,
                  source: QtCore.QRectF | None = None, opacity: float = 1.0) -> None:
    """``image`` mapped onto the quadrilateral ``corners`` (its top left, top right, bottom right, bottom left);
    ``source``: only that part of it (drawn where it falls on the quadrilateral)."""
    whole = QtCore.QRectF(0, 0, image.width(), image.height())
    transform = QtGui.QTransform()
    if not QtGui.QTransform.quadToQuad(QtGui.QPolygonF(whole), corners, transform):
        return
    painter.save()
    painter.setTransform(transform, True)
    painter.setOpacity(opacity)
    part = source if source is not None else whole
    painter.drawImage(part, image, part)
    painter.restore()


def render_stack(painter: QtGui.QPainter, rect: QtCore.QRectF, scene: StackScene, settings: Stack3DSettings) -> None:
    """Draw the stack in ``rect`` (see the module's description)."""
    painter.fillRect(rect, QtGui.QColor(255, 255, 255))
    if not scene.maps:
        return
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    geometry = _Geometry(scene, settings, rect, settings.labels)
    low, high = geometry.low, geometry.high
    edge = QtGui.QPen(EDGE_COLOUR, 1.0, QtCore.Qt.PenStyle.DashLine)
    edge.setCosmetic(True)
    painter.setPen(edge)
    for fx, fy in ((0, 0), (1, 0), (1, 1), (0, 1)):  # the box (behind everything)
        painter.drawLine(geometry.point(fx, fy, low), geometry.point(fx, fy, high))
    sheet = None
    if settings.cut_plane and scene.cut is not None and scene.dispersion is not None and scene.dispersion_edges:
        (x0, y0), (x1, y1) = scene.cut
        t0, t1, top, bottom = scene.dispersion_edges

        def along(t: float, energy: float) -> QtCore.QPointF:
            return geometry.point(x0 + t * (x1 - x0), y0 + t * (y1 - y0), energy)

        sheet = (QtGui.QPolygonF([along(t0, top), along(t1, top), along(t1, bottom), along(t0, bottom)]), top, bottom)
    font = painter.font()
    font.setPointSizeF(figure_pt(8.5))
    painter.setFont(font)
    metrics = QtGui.QFontMetricsF(font)
    name, unit = scene.energy_quantity
    labels: list[tuple[bool, QtCore.QPointF, str]] = []  # (the map shown, where, text): drawn last
    for k, (energy, image) in enumerate(scene.maps):
        corners = geometry.plane(energy)
        _draw_picture(painter, image, corners, opacity=settings.opacity)
        current = scene.current is not None and math.isclose(energy, scene.current, rel_tol=0, abs_tol=1e-12)
        outline = QtGui.QPen(CURRENT_PEN if current else MAP_PEN, 2.0 if current else 1.0)
        outline.setCosmetic(True)
        painter.setPen(outline)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawPolygon(corners)
        if scene.cut is not None:
            line = QtGui.QPen(CUT_COLOUR, 1.6)
            line.setCosmetic(True)
            painter.setPen(line)
            (x0, y0), (x1, y1) = scene.cut
            painter.drawLine(geometry.point(x0, y0, energy), geometry.point(x1, y1, energy))
        if settings.labels:
            right = max((corners[i] for i in range(4)), key=lambda p: p.x())
            labels.append((current, QtCore.QPointF(right.x() + 6, right.y() + metrics.ascent() / 2 - 1),
                           format_quantity(energy, unit, 4)))
        if sheet is not None and k + 1 < len(scene.maps):  # the sheet up to the next map, in front of this one
            polygon, top, bottom = sheet
            upper = scene.maps[k + 1][0]
            rows = scene.dispersion.height()
            span = top - bottom
            if span > 0:
                row_top = (top - upper) / span * rows
                row_bottom = (top - energy) / span * rows
                source = QtCore.QRectF(0, row_top, scene.dispersion.width(), max(row_bottom - row_top, 0.0))
                _draw_picture(painter, scene.dispersion, polygon, source, settings.opacity)
                frame = QtGui.QPen(CUT_COLOUR, 1.0)
                frame.setCosmetic(True)
                painter.setPen(frame)
                (x0, y0), (x1, y1) = scene.cut
                for fx, fy in ((x0, y0), (x1, y1)):  # the sheet's sides
                    painter.drawLine(geometry.point(fx, fy, energy), geometry.point(fx, fy, upper))
    if settings.labels:  # the map shown first; a label that would overlap one drawn is left out
        drawn: list[QtCore.QRectF] = []
        for current, place, text in sorted(labels, key=lambda label: not label[0]):
            box = QtCore.QRectF(place.x(), place.y() - metrics.ascent(), metrics.horizontalAdvance(text),
                                metrics.height())
            if not current and any(box.intersects(other) for other in drawn):
                continue
            drawn.append(box)
            painter.setPen(CURRENT_PEN if current else QtGui.QColor(40, 40, 40))
            painter.drawText(place, text)
        painter.setPen(QtGui.QColor(40, 40, 40))  # (the energies carry their unit: the axis by its name)
        painter.drawText(QtCore.QRectF(rect.right() - LABEL_ROOM - 40, rect.top() + 4, LABEL_ROOM + 36, TITLE_ROOM),
                         QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter, name)


def stack_picture(scene: StackScene, settings: Stack3DSettings, width: int, height: int) -> QtGui.QImage:
    """The 3D view as a picture of ``width`` × ``height`` pixels."""
    image = QtGui.QImage(max(int(width), 8), max(int(height), 8), QtGui.QImage.Format.Format_RGB32)
    painter = QtGui.QPainter(image)
    try:
        render_stack(painter, QtCore.QRectF(image.rect()), scene, settings)
    finally:
        painter.end()
    return image


class Stack3DView(QtWidgets.QWidget):
    """The stack in 3D.  Mouse: drag with the left button to rotate (sideways) and tilt (up and down), wheel to zoom,
    drag with the right button to move the picture."""

    settings_changed = QtCore.Signal()  # by the mouse

    def __init__(self, source, settings: Stack3DSettings | None = None, parent=None):
        """``source()`` -> the :class:`StackScene` to draw."""
        super().__init__(parent)
        self.source = source
        self.settings = settings or Stack3DSettings()
        self._scene: StackScene | None = None
        self._drag: tuple | None = None
        self.corner_button: QtWidgets.QToolButton | None = None  # (Create window: lower left, with the mouse over it)
        self.setMinimumSize(160, 160)
        self.setToolTip("Left drag: rotate and tilt   ·   wheel: zoom   ·   right drag: move")

    def set_corner_button(self, button: QtWidgets.QToolButton) -> None:
        """A button in the lower left corner of the view, shown while the mouse is over it (as the "A" and Create
        window buttons of the maps and graphs); never in its pictures (they are drawn, not grabbed)."""
        button.setParent(self)
        button.hide()
        self.corner_button = button
        self._place_corner()

    def _place_corner(self) -> None:
        if self.corner_button is not None:
            hint = self.corner_button.sizeHint()
            self.corner_button.setGeometry(4, self.height() - hint.height() - 4, hint.width(), hint.height())

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._place_corner()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        if self.corner_button is not None:
            self._place_corner()
            self.corner_button.show()
            self.corner_button.raise_()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        if self.corner_button is not None and not self.corner_button.underMouse():
            self.corner_button.hide()

    def refresh(self) -> None:
        """Take the scene again (the maps, the cut or the colours changed) and draw it."""
        self._scene = None
        self.update()

    def scene(self) -> StackScene:
        if self._scene is None:
            self._scene = self.source()
        return self._scene

    def picture(self) -> QtGui.QImage:
        """The 3D view as shown (Edit ▸ Copy)."""
        return stack_picture(self.scene(), self.settings, self.width(), self.height())

    def picture_at(self, width: int, height: int) -> QtGui.QImage:
        """The 3D view drawn at another size (File ▸ Save As: more pixels for printing), the same framing."""
        image = QtGui.QImage(max(int(width), 8), max(int(height), 8), QtGui.QImage.Format.Format_RGB32)
        painter = QtGui.QPainter(image)
        try:
            factor = image.width() / max(self.width(), 1)
            painter.scale(factor, factor)  # (labels and lines as large as on screen, relative to the picture)
            render_stack(painter, QtCore.QRectF(0, 0, self.width(), self.height()), self.scene(), self.settings)
        finally:
            painter.end()
        return image

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        try:
            render_stack(painter, QtCore.QRectF(self.rect()), self.scene(), self.settings)
        finally:
            painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        s = self.settings
        self._drag = (event.button(), event.position(), s.rotation, s.tilt, s.offset_x, s.offset_y)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            return
        button, start, rotation, tilt, offset_x, offset_y = self._drag
        delta = event.position() - start
        if button == QtCore.Qt.MouseButton.LeftButton:
            self.settings.rotation = (rotation - delta.x() * 0.5) % 360.0
            self.settings.tilt = min(max(tilt - delta.y() * 0.4, 5.0), 85.0)
        elif button == QtCore.Qt.MouseButton.RightButton:
            self.settings.offset_x = offset_x + delta.x() / max(self.width(), 1) * 100.0
            self.settings.offset_y = offset_y - delta.y() / max(self.height(), 1) * 100.0
        self.update()
        self.settings_changed.emit()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._drag = None

    def wheelEvent(self, event) -> None:  # noqa: N802
        self.settings.zoom = min(max(self.settings.zoom * 1.1 ** (event.angleDelta().y() / 120.0), 0.2), 10.0)
        self.update()
        self.settings_changed.emit()


class Stack3DPanel(QtWidgets.QWidget):
    """The 3D view with its controls: the number of maps, the height of the stack, the sheet of the dispersion, the
    projection, Reset view."""

    changed = QtCore.Signal()  # the number of maps (the window makes the scene again)

    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.view = Stack3DView(source)
        self.spin_slices = QtWidgets.QSpinBox()
        self.spin_slices.setRange(1, 64)
        self.spin_slices.setToolTip("Maps drawn, spread evenly over the energies (the map shown is added, outlined "
                                    "in red)")
        self.spin_height = QtWidgets.QDoubleSpinBox()
        self.spin_height.setRange(0.2, 10.0)
        self.spin_height.setSingleStep(0.2)
        self.spin_height.setDecimals(1)
        self.spin_height.setToolTip("Length of the energy axis, in sizes of the maps")
        self.spin_opacity = QtWidgets.QSpinBox()
        self.spin_opacity.setRange(10, 100)
        self.spin_opacity.setSingleStep(5)
        self.spin_opacity.setSuffix(" %")
        self.spin_opacity.setToolTip("Opacity of the maps and of the sheet (below 100 %: what is behind shows through)")
        self.check_sheet = QtWidgets.QCheckBox("Cut")
        self.check_sheet.setToolTip("The dispersion along the line cut, as a sheet through the stack")
        self.check_perspective = QtWidgets.QCheckBox("Perspective")
        self.check_perspective.setToolTip("Perspective projection (off: orthogonal)")
        self.btn_reset = QtWidgets.QToolButton()
        self.btn_reset.setText("Reset")
        self.btn_reset.setToolTip("The view as at first: angles, zoom, place")
        bar = QtWidgets.QHBoxLayout()
        bar.setContentsMargins(2, 0, 2, 0)
        bar.addWidget(QtWidgets.QLabel("<b>3D</b>  Maps:"))
        bar.addWidget(self.spin_slices)
        bar.addWidget(QtWidgets.QLabel("Height:"))
        bar.addWidget(self.spin_height)
        bar.addWidget(QtWidgets.QLabel("Opacity:"))
        bar.addWidget(self.spin_opacity)
        bar.addWidget(self.check_sheet)
        bar.addWidget(self.check_perspective)
        bar.addStretch(1)
        bar.addWidget(self.btn_reset)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(bar)
        layout.addWidget(self.view, 1)
        self._show_settings()
        self.spin_slices.valueChanged.connect(self._slices_changed)
        self.spin_height.valueChanged.connect(lambda value: self._set("height", float(value)))
        self.spin_opacity.valueChanged.connect(lambda value: self._set("opacity", value / 100.0))
        self.check_sheet.toggled.connect(lambda on: self._set("cut_plane", bool(on)))
        self.check_perspective.toggled.connect(
            lambda on: self._set("projection", "perspective" if on else "orthogonal"))
        self.btn_reset.clicked.connect(self.reset_view)

    @property
    def settings(self) -> Stack3DSettings:
        return self.view.settings

    def add_create_button(self, create, tip: str) -> QtWidgets.QToolButton:
        """*Create window* (``create()``) in the lower left corner of the view, shown while the mouse is over it — as
        the maps' beside their "A" button.  It is :attr:`create_button`."""
        button = QtWidgets.QToolButton()
        button.setText("Create window")
        button.setToolTip(tip)
        button.setAutoRaise(False)
        button.setStyleSheet("QToolButton {background: rgba(255, 255, 255, 235); color: rgb(30, 30, 30); "
                             "border: 1px solid rgb(90, 90, 90); border-radius: 3px; padding: 0px 5px; "
                             "font-size: 8pt;} QToolButton:hover {background: rgb(255, 243, 225);}")
        button.clicked.connect(lambda _checked=False: create())
        self.view.set_corner_button(button)
        self.create_button = button
        return button

    def set_settings(self, settings: Stack3DSettings) -> None:
        self.view.settings = dataclasses.replace(settings)
        self._show_settings()
        self.changed.emit()

    def _show_settings(self) -> None:
        s = self.view.settings
        for widget, value in ((self.spin_slices, s.slices), (self.spin_height, s.height),
                              (self.spin_opacity, round(s.opacity * 100)), (self.check_sheet, s.cut_plane),
                              (self.check_perspective, s.projection == "perspective")):
            widget.blockSignals(True)
            if isinstance(widget, QtWidgets.QCheckBox):
                widget.setChecked(bool(value))
            else:
                widget.setValue(value)
            widget.blockSignals(False)

    def _set(self, key: str, value) -> None:
        setattr(self.view.settings, key, value)
        self.view.update()

    def _slices_changed(self, value: int) -> None:
        self.view.settings.slices = int(value)
        self.changed.emit()

    def reset_view(self) -> None:
        default = Stack3DSettings()
        s = self.view.settings
        s.rotation, s.tilt, s.zoom, s.offset_x, s.offset_y = (default.rotation, default.tilt, default.zoom,
                                                              default.offset_x, default.offset_y)
        self.view.update()
