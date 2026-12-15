# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image tool bar ▸ Data readout and Measure data, on any map: an image (topography, current, dI/dV...), the map of
a line or grid spectroscopy, a gate map, a QPI stack or its dispersion.

* :class:`MapReadout` — **Data readout**: on every map of the window, a cross on the data point under the mouse and,
  beside it, its X, Y and value (and what the window adds, e.g. a second gate axis); the window's read-out line keeps
  its own text.
* :class:`MapMeasurement` — **Measure data**: two numbered points to drag on a map, each held on a data point when let
  go; the read-out line gives first — X and Y in one unit (a frame in lengths, q-space) — the distance between them
  and its direction, else the slope ΔY/ΔX (a gate map: ΔBias/ΔGate, a lever arm); then the differences ΔX, ΔY,
  Δvalue; then the values of the two points.

What a data point is comes from its window (:meth:`.data_windows.DataWindow.map_sample`): X, Y at the centre of the
pixel and the value the map shows there, named after the map's axes — a gate map gives the gate voltage of the
spectrum (not the place of its row when the gate voltages are unevenly spaced) and the second gate axis.
"""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..core.units import format_quantity, parse_unit

LINE_PEN = pg.mkPen((255, 255, 255, 230), width=1)     # the cross: a white line on a dark one, seen on any colour
SHADOW_PEN = pg.mkPen((0, 0, 0, 150), width=3)
MEASURE_PEN = pg.mkPen((255, 255, 255), width=2, style=QtCore.Qt.PenStyle.DashLine)
Z_VALUE = 40  # above the cursors, profiles and marks of the maps


def quantity_text(name: str, unit: str, value: float, digits: int = 4) -> str:
    return f"{name} = {format_quantity(value, unit, digits)}"


def sample_lines(sample: dict) -> list[str]:
    """The values of a data point (:meth:`.DataWindow.map_sample`), one per line: X, Y, the extras, the value."""
    return [quantity_text(*sample[key], digits=5) for key in ("x", "y")] + \
        [quantity_text(*extra, digits=5) for extra in sample.get("extra", [])] + [quantity_text(*sample["z"], digits=5)]


def measure_text(samples: list[dict], slope: tuple[str, str] | None = None) -> str:
    """Measure data's read-out line for its two points, most wanted first: the distance between them and its
    direction when X and Y are in one unit, else (or with ``slope``: (over, under), e.g. ("x", "y") for ΔX/ΔY) the
    slope; then ΔX, ΔY, Δvalue (and of the extras); then the values of P1 and P2."""
    p1, p2 = samples
    parts = []
    differences = {key: p2[key][2] - p1[key][2] for key in ("x", "y", "z")}
    (x_name, x_unit, _), (y_name, y_unit, _) = p1["x"], p1["y"]
    same_unit = bool(x_unit) and parse_unit(x_unit) == parse_unit(y_unit)
    if slope is None and same_unit:
        distance = math.hypot(differences["x"], differences["y"])
        parts.append(f"Distance = {format_quantity(distance, x_unit, 4)}")
        if distance > 0:
            parts.append(f"Angle = {math.degrees(math.atan2(differences['y'], differences['x'])):.1f}°")
    else:
        over, under = slope or ("y", "x")
        if differences[under]:
            units = {"x": x_unit, "y": y_unit}
            ratio_unit = (f" {units[over]}/{units[under]}"
                          if units[over] and units[under] and units[over] != units[under]
                          else (f" {units[over]}" if units[over] and not units[under] else ""))
            names = {"x": x_name, "y": y_name}
            parts.append(f"Δ{names[over]}/Δ{names[under]} = {differences[over] / differences[under]:.4g}{ratio_unit}")
    for key in ("x", "y", "z"):
        name, unit, _value = p1[key]
        parts.append(f"Δ{name} = {format_quantity(differences[key], unit, 4)}")
    for first, second in zip(p1.get("extra", []), p2.get("extra", [])):
        parts.append(f"Δ{first[0]} = {format_quantity(second[2] - first[2], first[1], 4)}")
    for k, sample in enumerate(samples, start=1):
        values = [format_quantity(sample[key][2], sample[key][1], 4) for key in ("x", "y")]
        values += [format_quantity(extra[2], extra[1], 4) for extra in sample.get("extra", [])]
        values.append(format_quantity(sample["z"][2], sample["z"][1], 4))
        parts.append(f"P{k} ({', '.join(values)})")
    return "  ".join(parts)


class MapReadout(QtCore.QObject):
    """Data readout on every map of a window (see the module's description); ``window.map_readout`` while on.  **Esc**
    in the window turns it off (as Zoom and Profile end), the window's ``data_readout_ended`` telling the main window —
    after the tools that end with Esc themselves (Zoom, Profile...: their shortcut takes the key first)."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._items: dict = {}  # map -> (its lines, the text)
        self._connections: list = []
        # Esc: the key reaches the window (or its frame, when the frame itself has the focus) unless a widget inside
        # uses it
        self._watched = [window] + [frame for frame in (window.parentWidget(),)
                                    if isinstance(frame, QtWidgets.QMdiSubWindow)]
        for widget in self._watched:
            widget.installEventFilter(self)
        for plot in window.map_plots():
            lines = [pg.InfiniteLine(angle=angle, pen=pen) for pen in (SHADOW_PEN, LINE_PEN) for angle in (90, 0)]
            text = pg.TextItem(color=(0, 0, 0), fill=pg.mkBrush(255, 255, 255, 220), border=pg.mkPen((90, 90, 90)),
                               anchor=(-0.05, 1.1))
            for item in (*lines, text):
                item.setZValue(Z_VALUE + (1 if item is text else 0))
                item.hide()
                plot.plot.addItem(item, ignoreBounds=True)
            slot = (lambda hit, p=plot: self.show(p, hit))
            plot.hovered.connect(slot)
            self._connections.append((plot.hovered, slot))
            self._items[plot] = (lines, text)
        window.map_readout = self

    def show(self, plot, hit) -> None:
        """The cross and the values of the data point under the mouse on ``plot`` (``hit``: the map's hovered signal;
        None: away from the map, hidden)."""
        lines, text = self._items[plot]
        sample = None
        if hit is not None:
            _x, _y, row, col, _value = hit
            try:
                sample = self.window.map_sample(plot, int(row), int(col))
            except (IndexError, ValueError):
                sample = None
        if sample is None:
            for item in (*lines, text):
                item.hide()
            return
        x, y = plot.to_view(*sample["pos"])
        for line in lines:
            line.setValue(x if line.angle == 90 else y)
            line.show()
        text.setText("\n".join(sample_lines(sample)))
        text.setPos(x, y)
        (x0, x1), (y0, y1) = plot.plot.vb.viewRange()
        text.setAnchor((1.05 if x > (x0 + x1) / 2 else -0.05, -0.1 if y > (y0 + y1) / 2 else 1.1))
        text.show()
        # (pyqtgraph undoes the map's scaling for the text only when painting it: on a map much wider in one unit than
        # in the other, the text not undone yet lies outside the view and would never be painted)
        text.updateTransform(force=True)

    def text_of(self, plot) -> str:
        """The values shown beside the cross on ``plot`` ("" when hidden)."""
        _lines, text = self._items.get(plot, ([], None))
        return text.textItem.toPlainText() if text is not None and text.isVisible() else ""

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt's name)
        """Esc (without a modifier) in the window: Data readout off."""
        if (event.type() == QtCore.QEvent.Type.KeyPress and event.key() == QtCore.Qt.Key.Key_Escape
                and not event.modifiers() & ~QtCore.Qt.KeyboardModifier.KeypadModifier
                and any(watched is widget for widget in self._watched)):
            window = self.window
            self.remove()
            window.data_readout_ended.emit()
            return True
        return False

    def remove(self) -> None:
        """Data readout off: the crosses go."""
        for widget in self._watched:
            try:
                widget.removeEventFilter(self)
            except RuntimeError:  # (the window was closed)
                pass
        self._watched = []
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):  # (the map was closed)
                pass
        self._connections = []
        for plot, (lines, text) in self._items.items():
            try:
                for item in (*lines, text):
                    if item.scene() is not None:
                        plot.plot.removeItem(item)
            except RuntimeError:
                pass
        self._items = {}
        if self.window.map_readout is self:
            self.window.map_readout = None


class MapMeasurement(QtCore.QObject):
    """Measure data on a map of a window (see the module's description); ``window.measurement`` while on."""

    def __init__(self, window, plot):
        super().__init__(window)
        self.window, self.plot = window, plot
        box = plot.plot.vb
        (x0, x1), (y0, y1) = box.viewRange()
        self.targets = []
        for k, fraction in enumerate((1 / 3, 2 / 3), start=1):
            target = pg.TargetItem(pos=(x0 + fraction * (x1 - x0), y0 + fraction * (y1 - y0)), size=13, symbol="o",
                                   pen=pg.mkPen((0, 0, 0), width=2), brush=pg.mkBrush(255, 255, 255, 170),
                                   hoverPen=pg.mkPen((255, 140, 0), width=3), label=str(k),
                                   labelOpts={"color": (0, 0, 0), "fill": (255, 255, 255, 220), "offset": (8, -8)})
            target.setZValue(Z_VALUE + 2)
            target.setToolTip(f"Point {k}: drag it on the map (it stays on the nearest data point)")
            target.sigPositionChanged.connect(self.update)
            target.sigPositionChangeFinished.connect(self._snap)
            box.addItem(target, ignoreBounds=True)
            self.targets.append(target)
        self.line = pg.PlotCurveItem(pen=MEASURE_PEN)
        self.line.setZValue(Z_VALUE + 1)
        box.addItem(self.line, ignoreBounds=True)
        window.measurement = self
        window.displayed_changed.connect(self.update)  # (another channel, processing...: the values again)
        for target in self.targets:
            self._snap(target)
        self.update()

    def samples(self) -> list[dict]:
        """The data point of each point (:meth:`.DataWindow.map_sample`)."""
        out = []
        data = self.plot.data
        rows, cols = data.shape[:2]
        for target in self.targets:
            x, y = self.plot._from_view(target.pos().x(), target.pos().y())
            row, col = self.plot.pixel_coordinates(QtCore.QPointF(x, y))
            row, col = int(np.clip(round(row), 0, rows - 1)), int(np.clip(round(col), 0, cols - 1))
            out.append(self.window.map_sample(self.plot, row, col))
        return out

    def _snap(self, target) -> None:
        """A point let go: on its data point."""
        sample = self.samples()[self.targets.index(target)]
        if sample is None:
            return
        target.blockSignals(True)
        target.setPos(*self.plot.to_view(*sample["pos"]))
        target.blockSignals(False)
        self.update()

    def update(self, *_args) -> None:
        try:
            samples = self.samples()
        except (RuntimeError, IndexError, AttributeError, ValueError, TypeError):  # (closed, the map changed)
            return
        if any(sample is None for sample in samples):
            return
        self.line.setData([t.pos().x() for t in self.targets], [t.pos().y() for t in self.targets])
        self.window.readout.setText(measure_text(samples, self.window.measure_slope()))

    def remove(self) -> None:
        """Measure data off: the points go, the read-out line is free again."""
        try:
            self.window.displayed_changed.disconnect(self.update)
        except (RuntimeError, TypeError):
            pass
        try:
            box = self.plot.plot.vb
            for item in (*self.targets, self.line):
                if item.scene() is not None:
                    box.removeItem(item)
        except RuntimeError:  # (the window was closed)
            pass
        if self.window.measurement is self:
            self.window.measurement = None
            self.window.readout.setText(" ")
        self.window.measurement_moved.emit()
