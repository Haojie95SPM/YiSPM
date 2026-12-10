# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Spectroscopic maps ▸ Iso-surface (3D) (user's wish): the surface where the signal of a grid (or
a QPI stack) equals a level, in its box of X, Y and the energy, seen at an angle.

The surface is traced by marching tetrahedra (:func:`.contours.isosurface`) on the stack as shown in its window,
reduced to at most *Size* points along each side (the mean of the points merged).  It is drawn by QPainter — the
triangles from the farthest to the nearest (no depth buffer needed), each shaded by the light falling on it (both of
its sides lit alike) —, in the box framing the stack.  Drag in the view to turn (sideways) and tilt (up and down); the
wheel zooms.  *Copy picture* copies the view, *Save picture…* writes it.
"""

from __future__ import annotations

import math

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import format_quantity, prefixed_unit
from ..processing.contours import face_normals, isosurface
from .clipboard import copy_image
from .portable import wheel_factor
from .spectral_maps_dialog import _GridSource
from .tool_help import HELP_TIP, show_tool_help

HELP = """
<h3>Iso-surface (3D)</h3>
<p><b>What it does</b><br>
Draws the surface where the signal of the grid equals the <i>Level</i>, in the box of X, Y and the energy: the 3D
counterpart of the contour lines of a map — e.g. a constant-conductance surface showing how a feature of the maps
moves with the energy (a dispersion surface of a QPI stack).  The surface is traced by marching tetrahedra on the
stack as shown in its window, reduced to at most <i>Size</i> points along each side.</p>
<p><b>How to use it</b><br>
Choose the level (the slider runs through the values of the stack), the size, the height of the energy axis and the
colour.  Drag the view to turn and tilt it, the wheel zooms.</p>
"""


def _reduced(cube: np.ndarray, size: int) -> tuple[np.ndarray, tuple[float, float, float]]:
    """The stack averaged over blocks so that no side has more than ``size`` points; (stack, block sizes)."""
    factors = [max(1, math.ceil(n / size)) for n in cube.shape]
    if factors == [1, 1, 1]:
        return cube, (1.0, 1.0, 1.0)
    shape = [n // f for n, f in zip(cube.shape, factors)]
    cut = cube[:shape[0] * factors[0], :shape[1] * factors[1], :shape[2] * factors[2]]
    blocks = cut.reshape(shape[0], factors[0], shape[1], factors[1], shape[2], factors[2])
    with np.errstate(invalid="ignore"):
        reduced = np.nanmean(blocks, axis=(1, 3, 5))
    return reduced, tuple(float(f) for f in factors)


class IsoView(QtWidgets.QWidget):
    """The view: the triangles of a surface in its box, turned and tilted with the mouse."""

    turned = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 420)
        self.vertices = np.zeros((0, 3))
        self.faces = np.zeros((0, 3), dtype=int)
        self.normals = np.zeros((0, 3))
        self.box = (1.0, 1.0, 1.0)
        self.rotation, self.tilt, self.zoom = 35.0, 55.0, 1.0
        self.colour = QtGui.QColor(230, 140, 40)
        self.labels = ("X", "Y", "E")
        self._drag: QtCore.QPointF | None = None

    def set_mesh(self, vertices: np.ndarray, faces: np.ndarray, box: tuple[float, float, float]) -> None:
        """The surface (vertices in the box's coordinates, X, Y, Z from 0) and the box's sides."""
        self.vertices, self.faces, self.box = vertices, faces, box
        self.normals = face_normals(vertices, faces) if len(faces) else np.zeros((0, 3))
        self.update()

    def _transform(self, points: np.ndarray) -> np.ndarray:
        """The points turned (about the vertical, the energy axis) and tilted: (X on screen, Y on screen, depth)."""
        centre = np.array(self.box) / 2.0
        p = points - centre
        a, b = math.radians(self.rotation), math.radians(self.tilt)
        x = p[:, 0] * math.cos(a) - p[:, 1] * math.sin(a)
        y = p[:, 0] * math.sin(a) + p[:, 1] * math.cos(a)
        z = p[:, 2]
        screen_y = y * math.cos(b) + z * math.sin(b)
        depth = -y * math.sin(b) + z * math.cos(b)  # (towards the viewer: larger)
        return np.stack([x, screen_y, depth], axis=1)

    QUICK = 8000  # triangles drawn at most while the view is dragged (all of them, smoothed, once released)

    def render(self, painter: QtGui.QPainter, rect: QtCore.QRectF, quick: bool = False) -> None:
        """The surface and its box in ``rect``; ``quick`` (while dragged): without smoothing, at most :attr:`QUICK`
        triangles."""
        painter.fillRect(rect, QtGui.QColor("white"))
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, not quick)
        corners = np.array([(x, y, z) for x in (0, self.box[0]) for y in (0, self.box[1]) for z in (0, self.box[2])])
        tc = self._transform(corners)
        extent = max(float(np.ptp(tc[:, 0])), float(np.ptp(tc[:, 1])), 1e-12)
        scale = 0.82 * min(rect.width(), rect.height()) / extent * self.zoom
        cx, cy = rect.center().x(), rect.center().y()

        def screen(t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            return cx + t[:, 0] * scale, cy - t[:, 1] * scale

        edges = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        sx, sy = screen(tc)
        back = int(np.argmin(tc[:, 2]))  # (the corner farthest away: its edges behind the surface)

        def draw_edges(front: bool) -> None:
            for i, j in edges:
                behind = back in (i, j)
                if behind != front:
                    pen = QtGui.QPen(QtGui.QColor(150, 150, 150), 1.0,
                                     QtCore.Qt.PenStyle.DashLine if behind else QtCore.Qt.PenStyle.SolidLine)
                    painter.setPen(pen)
                    painter.drawLine(QtCore.QPointF(sx[i], sy[i]), QtCore.QPointF(sx[j], sy[j]))

        draw_edges(front=False)
        if len(self.faces):
            t = self._transform(self.vertices)
            px, py = screen(t)
            depth = t[self.faces, 2].mean(axis=1)
            order = np.argsort(depth)  # (the farthest first)
            if quick and len(order) > self.QUICK:
                order = order[::math.ceil(len(order) / self.QUICK)]
            light = np.array([-0.4, 0.5, 0.75])
            light /= np.linalg.norm(light)
            normals = self._transform(self.normals + np.array(self.box) / 2.0)  # (turned like the points)
            shade = 0.3 + 0.7 * np.abs(normals @ light)
            base = np.array([self.colour.red(), self.colour.green(), self.colour.blue()], dtype=float)
            for k in order:
                f = self.faces[k]
                colour = QtGui.QColor(*np.clip(base * shade[k], 0, 255).astype(int))
                painter.setPen(QtGui.QPen(colour, 0.6))
                painter.setBrush(colour)
                painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(px[i], py[i]) for i in f]))
        draw_edges(front=True)
        painter.setPen(QtGui.QColor(60, 60, 60))
        for (i, j), label in zip(((0, 4), (0, 2), (0, 1)), self.labels):
            painter.drawText(QtCore.QPointF((sx[i] + sx[j]) / 2 + 6, (sy[i] + sy[j]) / 2 + 4), label)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        self.render(painter, QtCore.QRectF(self.rect()), quick=self._drag is not None)
        painter.end()

    def picture(self, width: int = 1200, height: int = 1000) -> QtGui.QImage:
        image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_ARGB32)
        painter = QtGui.QPainter(image)
        self.render(painter, QtCore.QRectF(0, 0, width, height))
        painter.end()
        return image

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._drag = event.position()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            return
        delta = event.position() - self._drag
        self._drag = event.position()
        self.rotation = (self.rotation + delta.x() * 0.5) % 360.0
        self.tilt = min(90.0, max(0.0, self.tilt - delta.y() * 0.4))
        self.turned.emit()
        self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._drag = None
        self.update()  # (the whole surface again)

    def wheelEvent(self, event) -> None:  # noqa: N802
        # (1.1 a notch; a touchpad's small turns in proportion: .portable)
        self.zoom = min(8.0, max(0.2, self.zoom * wheel_factor(event.angleDelta().y(), 1.1)))
        self.update()


class IsosurfaceDialog(QtWidgets.QDialog):
    """Iso-surface (3D) of a grid window (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    def __init__(self, window, parent=None, store: QtCore.QSettings | None = None):
        self.source = _GridSource(window)
        super().__init__(parent)
        self.store = store
        ds = self.source.dataset
        self.setWindowTitle(f"Iso-surface (3D) — {ds.name}")
        cube = self.source.cube
        finite = cube[np.isfinite(cube)]
        if not finite.size:
            raise ValueError("The grid has no data")
        self.low, self.high = float(np.percentile(finite, 1)), float(np.percentile(finite, 99))
        name, unit = self.source.signal
        self.unit = unit
        self.factor, self.shown = prefixed_unit(max(abs(self.low), abs(self.high)) or 1.0, unit) if unit else (1.0, "")
        self.spin_level = QtWidgets.QDoubleSpinBox()
        self.spin_level.setDecimals(4)
        self.spin_level.setRange(float(finite.min()) / self.factor, float(finite.max()) / self.factor)
        self.spin_level.setSuffix(f" {self.shown}" if self.shown else "")
        self.spin_level.setValue(float(np.median(finite)) / self.factor)
        self.spin_level.setKeyboardTracking(False)
        self.spin_level.setToolTip("The value the surface is drawn at")
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setToolTip("The level, from the lowest to the highest values of the stack (1 … 99 %)")
        self.spin_size = QtWidgets.QSpinBox()
        self.spin_size.setRange(8, 160)
        self.spin_size.setValue(int(store.value("isosurface/size", 40, type=int)) if store else 40)
        self.spin_size.setToolTip("At most this many points along each side of the stack (more: finer, slower)")
        self.spin_height = QtWidgets.QDoubleSpinBox()
        self.spin_height.setRange(0.1, 5.0)
        self.spin_height.setSingleStep(0.1)
        self.spin_height.setValue(1.0)
        self.spin_height.setToolTip("The height of the energy axis, as a fraction of the larger side of the map")
        self.btn_colour = QtWidgets.QPushButton()
        self.btn_colour.setToolTip("Colour of the surface")
        self.label_info = QtWidgets.QLabel()
        self.label_info.setWordWrap(True)
        self.view = IsoView()
        self.view.labels = ("X", "Y", ds.sweep.name or "E")
        form = QtWidgets.QFormLayout()
        form.addRow(QtWidgets.QLabel(f"<b>{name}</b> of {ds.name}"))
        form.addRow("Level:", self.spin_level)
        form.addRow("", self.slider)
        form.addRow("Size:", self.spin_size)
        form.addRow("Energy axis:", self.spin_height)
        form.addRow("Colour:", self.btn_colour)
        form.addRow(self.label_info)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help).setToolTip(HELP_TIP)
        btn_copy = buttons.addButton("Copy picture", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        btn_save = buttons.addButton("Save picture...", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(lambda: show_tool_help(self, "Iso-surface (3D)", HELP))
        btn_copy.clicked.connect(self.copy_picture)
        btn_save.clicked.connect(self.save_picture)
        left = QtWidgets.QVBoxLayout()
        left.addLayout(form)
        left.addStretch(1)
        right = QtWidgets.QVBoxLayout()
        right.addWidget(self.view, 1)
        right.addWidget(buttons)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self._colour = QtGui.QColor(230, 140, 40)
        self._show_colour()
        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.update_surface)
        self.spin_level.valueChanged.connect(self._level_typed)
        self.slider.valueChanged.connect(self._level_slid)
        self.spin_size.valueChanged.connect(lambda *_: self._timer.start())
        self.spin_height.valueChanged.connect(lambda *_: self._timer.start())
        self.btn_colour.clicked.connect(self._choose_colour)
        self._busy = False
        self._level_typed()
        self.resize(1100, 700)
        self._timer.stop()
        self.update_surface()

    def level(self) -> float:
        return self.spin_level.value() * self.factor

    def _level_typed(self, *_args) -> None:
        if self._busy:
            return
        self._busy = True
        span = self.high - self.low
        self.slider.setValue(int(round(1000 * (self.level() - self.low) / span)) if span > 0 else 500)
        self._busy = False
        self._timer.start()

    def _level_slid(self, value: int) -> None:
        if self._busy:
            return
        self._busy = True
        self.spin_level.setValue((self.low + (self.high - self.low) * value / 1000) / self.factor)
        self._busy = False
        self._timer.start()

    def update_surface(self) -> None:
        """The surface at the level, in the box of the stack (X and Y in their lengths, the energy as tall as asked)."""
        cube, blocks = _reduced(self.source.cube, self.spin_size.value())
        vertices, faces = isosurface(cube, self.level())
        rows, cols, layers = cube.shape
        x0, y0, w, h = self.source.rect
        side = max(abs(w), abs(h)) or 1.0
        box = (abs(w) / side, abs(h) / side, self.spin_height.value())
        if len(vertices):
            # (row, column, layer) -> X, Y (up), Z: each point at the middle of its block
            x = (vertices[:, 1] + 0.5) / cols * box[0]
            y = (rows - 0.5 - vertices[:, 0]) / rows * box[1]
            z = vertices[:, 2] / max(layers - 1, 1) * box[2]
            vertices = np.stack([x, y, z], axis=1)
        self.view.colour = self._colour
        self.view.set_mesh(vertices, faces, box)
        energies = self.source.energies
        level = format_quantity(self.level(), self.unit, 4) if self.unit else f"{self.level():.4g}"
        self.label_info.setText(f"{len(faces)} triangles at {level}; the stack {self.source.cube.shape[0]} × "
                                f"{self.source.cube.shape[1]} × {len(energies)} points"
                                + (f", drawn {rows} × {cols} × {layers}" if blocks != (1.0, 1.0, 1.0) else "")
                                + f"; energy from {self.source.energy_text(energies[0])} (bottom) to "
                                  f"{self.source.energy_text(energies[-1])} (top)")
        if self.store is not None:
            self.store.setValue("isosurface/size", self.spin_size.value())

    def _show_colour(self) -> None:
        self.btn_colour.setText(self._colour.name())
        dark = self._colour.lightnessF() < 0.5
        self.btn_colour.setStyleSheet(f"background:{self._colour.name()}; color:{'white' if dark else 'black'};")

    def _choose_colour(self) -> None:
        colour = QtWidgets.QColorDialog.getColor(self._colour, self, "Colour of the surface")
        if colour.isValid():
            self._colour = colour
            self._show_colour()
            self.view.colour = colour
            self.view.update()

    def copy_picture(self) -> None:
        copy_image(self.view.picture())
        self.status.emit("Iso-surface: the picture copied")

    def save_picture(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save picture", f"{self.source.dataset.name} "
                                                        "isosurface.png", "Pictures (*.png *.jpg *.tif)")
        if path:
            self.view.picture().save(path)
            self.status.emit(f"Iso-surface: saved {path}")
