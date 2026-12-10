# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Grid spectroscopy: the expanded mode of a grid window (Image tool bar ▸ Expanded mode).

* :class:`ExpandedGridView` - the maps of a grid at several sweep values side by side (9 at first), each with
  its own value (its bar, ◀ ▶, or the wheel over it), and the topography in the middle; a grid's *dI/dV curve* (its
  spectrum at the point marked, with its tools; unticked at first) as the last picture
  (:attr:`~.data_windows.GridWindow.expanded_spectrum`); *Curve selector* (ticked at first): the cross of that point on
  every map, a click on a map (then the arrow keys) moving it — unticked, no cross and the clicks choose nothing; the
  points and areas of Select points / Select areas are drawn on every map (those of the curves window used last in
  green).  *Create window* under each map, shown while the mouse is over it: that map in an image window of its own,
  as drawn (the topography: its window).  QPI and gate imaging windows (maps against the energy or the gate voltage,
  real space or q-space) have it too, their maps alone (a gate imaging window: without the cross, user's wish).

The other grid tools (Select points, Select areas, the map's Create window, the topography's marker) are in the
grid window itself (:class:`~.data_windows.GridWindow`) and the main window.
"""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..processing import robust_levels
from ..processing.grid import point_fractions, point_on_image, region_corners
from .colormaps import lookup_table
from .data_windows import add_arrow_keys, name_in_text
from .portable import WheelSteps

DEFAULT_TILES = 9      # maps shown at first (with the topography, when there is one: in the middle)
MAX_TILES = 64
MARKER_PEN = pg.mkPen((0, 200, 255), width=2)  # the point of the spectrum, as on the map
# Create window under a map: the look of the maps' and graphs' own (GraphTextButton: a small rounded box)
CREATE_STYLE = ("QToolButton { font-size: 8pt; color: #1e1e1e; background: rgba(255, 255, 255, 235); "
                "border: 1px solid #5a5a5a; border-radius: 3px; padding: 0px 4px; }"
                "QToolButton:hover { background: #e8f0fb; }")


class _Tile(QtWidgets.QFrame):
    """One picture of the expanded mode: a map at one sweep value (its bar below it — drag it —, ◀ ▶ or the wheel
    change it; a click chooses the point of the spectrum), or the topography.  *Create window* under it (left of its
    value), shown while the mouse is over the picture."""

    def __init__(self, view: "ExpandedGridView", topography: bool = False):
        super().__init__()
        self.view, self.topography, self.index = view, topography, 0
        self.levels: tuple[float, float] | None = None  # the colour range drawn (Create window: the same)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.graphics = pg.GraphicsLayoutWidget()
        self.graphics.setBackground("w")
        self.graphics.ci.setContentsMargins(1, 1, 1, 1)
        self.box = self.graphics.addViewBox(lockAspect=True, enableMouse=False, enableMenu=False)
        self.image = pg.ImageItem(axisOrder="row-major")
        self.box.addItem(self.image)
        window = view.window
        self.crosses = pg.ScatterPlotItem(size=10, symbol="+", pen=pg.mkPen(window.selection_colour(False), width=2))
        self.active_crosses = pg.ScatterPlotItem(size=10, symbol="+",
                                                 pen=pg.mkPen(window.selection_colour(True), width=2))
        self.marker = pg.ScatterPlotItem(size=12, symbol="+", pen=MARKER_PEN)
        for z, item in ((10, self.crosses), (11, self.active_crosses), (12, self.marker)):
            item.setZValue(z)
            self.box.addItem(item, ignoreBounds=True)
        self.areas: list[QtWidgets.QGraphicsPolygonItem] = []
        self.label = QtWidgets.QLabel()
        self.label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        sweep = name_in_text(window.dataset.sweep.name)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(len(window.v) - 1, 0))
        self.slider.setMinimumWidth(30)
        self.slider.setToolTip(f"Drag: the {sweep} of this map (◀ ▶ or the wheel over the map: one step)")
        self.slider.valueChanged.connect(lambda value: self.view.set_index(self, value))
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self.btn_previous = QtWidgets.QToolButton()
        self.btn_previous.setArrowType(QtCore.Qt.ArrowType.LeftArrow)
        self.btn_next = QtWidgets.QToolButton()
        self.btn_next.setArrowType(QtCore.Qt.ArrowType.RightArrow)
        for button, step in ((self.btn_previous, -1), (self.btn_next, 1)):
            button.setAutoRaise(True)
            button.setToolTip(f"{'Lower' if step < 0 else 'Higher'} {sweep} (the wheel over the map too)")
            button.clicked.connect(lambda _checked=False, s=step: self.step(s))
        for widget in (self.btn_previous, self.slider, self.btn_next):
            widget.setVisible(not topography)
        row.addWidget(self.btn_previous)
        row.addWidget(self.slider, 1)
        row.addWidget(self.btn_next)
        # Create window, under the picture at the left of its value (over it in a narrow picture): shown while the
        # mouse is over the picture, as the maps' and graphs' own (user's wish)
        self.btn_create = QtWidgets.QToolButton()
        self.btn_create.setText("Create window")
        self.btn_create.setStyleSheet(CREATE_STYLE)
        self.btn_create.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.btn_create.setToolTip(
            "The topography in an image window of its own (the point of the spectrum marked on it)" if topography
            else f"This map (at this {sweep}) in an image window of its own, as shown here: its processing, colours "
                 "and contrast")
        self.btn_create.clicked.connect(lambda _checked=False: self.view.create_window(self))
        self.btn_create.hide()
        self.label.setMinimumHeight(self.btn_create.sizeHint().height())  # (the picture keeps its size when shown)
        bottom = QtWidgets.QGridLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.addWidget(self.label, 0, 0)  # (centred in the whole width)
        bottom.addWidget(self.btn_create, 0, 0,
                         QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(1)
        layout.addWidget(self.graphics, 1)
        layout.addLayout(row)
        layout.addLayout(bottom)
        self.btn_create.raise_()  # (over the value when they meet)
        self.graphics.viewport().installEventFilter(self)
        self._wheel = WheelSteps()  # (a notch: one step; a touchpad's small turns add up to one)
        if not topography:  # (clicked: the arrow keys move the point of the spectrum, one grid point)
            add_arrow_keys(self.graphics, self.view.arrow)
        self.setMinimumSize(90, 110)

    def step(self, delta: int) -> None:
        if not self.topography:
            self.view.set_index(self, self.index + delta)

    def enterEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        self.btn_create.show()  # (the mouse over the picture: its Create window)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        self.btn_create.hide()
        super().leaveEvent(event)

    def show_index(self) -> None:
        """Its bar at its sweep value (moved by ◀ ▶ or the wheel)."""
        self.slider.blockSignals(True)
        self.slider.setValue(self.index)
        self.slider.blockSignals(False)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.graphics.viewport():
            if event.type() == QtCore.QEvent.Type.Wheel and not self.topography:
                steps = self._wheel.steps(event.angleDelta().y())
                if steps:
                    self.step(steps)
                return True
            if event.type() == QtCore.QEvent.Type.MouseButtonPress and event.button() == QtCore.Qt.MouseButton.LeftButton \
                    and not self.topography:
                point = self.box.mapSceneToView(self.graphics.mapToScene(event.position().toPoint()))
                self.view.clicked(point.x(), point.y())
                return True
        return super().eventFilter(watched, event)

    def show_data(self, data: np.ndarray, lut: np.ndarray, levels: tuple[float, float], text: str,
                  frame: tuple[float, float] = (0.0, 0.0)) -> None:
        """``data`` over the ``frame`` (width, height) it covers: its points in those proportions — e.g. 64 × 32
        points over a square area twice as high as wide — (no size: square points)."""
        rows, cols = data.shape
        self.levels = (float(levels[0]), float(levels[1]))
        self.image.setImage(np.ascontiguousarray(data[::-1]), autoLevels=False)  # (row 0 on top)
        self.image.setLookupTable(lut)
        self.image.setLevels(levels)
        self.image.setRect(QtCore.QRectF(0, 0, cols, rows))  # (in points: the clicks and marks)
        width, height = frame
        self.box.setAspectLocked(True, width / height * rows / cols if width > 0 and height > 0 else 1.0)
        self.box.setRange(QtCore.QRectF(0, 0, cols, rows), padding=0)
        self.label.setText(text)

    def show_overlays(self, marks: list[tuple[list, list, bool]], marker: tuple[float, float] | None) -> None:
        """The chosen points and areas — ``marks``: (points, areas as their corners, active), in the tile's pixels;
        those of the curves window used last (active) green, the others blue — and the point of the spectrum (cyan)."""
        for item, active in ((self.crosses, False), (self.active_crosses, True)):
            points = [p for places, _areas, chosen in marks if chosen == active for p in places]
            item.setData([p[0] for p in points], [p[1] for p in points])
        self.marker.setData(*(([marker[0]], [marker[1]]) if marker is not None else ([], [])))
        for item in self.areas:
            self.box.removeItem(item)
        self.areas = []
        for _places, areas, active in marks:
            for corners in areas:
                item = QtWidgets.QGraphicsPolygonItem(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in corners]))
                pen = QtGui.QPen(self.view.window.selection_colour(active), 2.0)
                pen.setCosmetic(True)
                item.setPen(pen)
                item.setZValue(9.5 if active else 9)
                self.box.addItem(item, ignoreBounds=True)
                self.areas.append(item)


class _CurveTile(QtWidgets.QFrame):
    """The picture of a grid's *dI/dV curve* in the expanded mode: the grid window's own spectrum graph (its curve at
    the point marked, its Create window, the curve tools and copies), lent while the picture is shown
    (:meth:`ExpandedGridView.place_curve`)."""

    def __init__(self):
        super().__init__()
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        self.setMinimumSize(90, 110)

    def holds(self, widget: QtWidgets.QWidget) -> bool:
        return self.layout().indexOf(widget) >= 0


class ExpandedGridView(QtWidgets.QWidget):
    """The expanded mode of a grid window: *Maps* pictures side by side (9 at first), the maps at sweep values spread
    over the whole sweep at first, each changed alone with its bar, ◀ ▶ or the wheel; *Topography* (when the grid has
    one): in the middle; a grid's *dI/dV curve* (unticked at first): its spectrum at the point marked, as the last
    picture; *Curve selector* (a grid's; ticked at first): the cross of that point on the maps, moved by a click (then
    the arrow keys) — unticked, no cross and a click chooses nothing.  The topography and the curve count among the
    pictures, as maps do.  The maps follow the window: signal, sweep direction, normalisation, processing, palette."""

    def __init__(self, window):
        super().__init__()
        self.window = window  # the GridWindow
        self.tiles: list[_Tile] = []  # the maps and the topography
        self.curve_tile: _CurveTile | None = None
        self.indices: list[int] = []
        # a grid's spectrum graph, shown as a picture when asked for (a QPI or gate imaging window: its maps alone)
        self.curve = window.spectrum if window.expanded_spectrum else None
        self.spin_count = QtWidgets.QSpinBox()
        self.spin_count.setRange(1, MAX_TILES)
        # 9 at first — fewer for fewer sweep values (e.g. a few gate voltages): each map once, with the topography
        values = len(window.v) + (1 if window.dataset.topography is not None else 0)
        self.spin_count.setValue(min(DEFAULT_TILES, max(values, 1)))
        self.spin_count.setToolTip("How many pictures (with the topography, in the middle, and the dI/dV curve, the "
                                   "last)" if self.curve is not None else
                                   "How many pictures (with the topography, in the middle)")
        self.check_topography = QtWidgets.QCheckBox("Topography")
        self.check_topography.setToolTip("The topography of the grid in the middle")
        self.check_topography.setChecked(window.dataset.topography is not None)
        self.check_topography.setVisible(window.dataset.topography is not None)  # (none: no box)
        self.check_curve = QtWidgets.QCheckBox("dI/dV curve")
        self.check_curve.setToolTip("The curve (the signal shown, e.g. dI/dV) at the point marked by the curve "
                                    "selector, as the last picture — with its Create window and the curve tools")
        self.check_selector = QtWidgets.QCheckBox("Curve selector")
        self.check_selector.setChecked(True)
        self.check_selector.setToolTip("The cross on the maps marking the point of the dI/dV curve: click a map to "
                                       "move it there, then the arrow keys.  Unticked: no cross, and a click on a map "
                                       "chooses nothing (the curve stays at its point)")
        for box in (self.check_curve, self.check_selector):
            box.setVisible(self.curve is not None)  # (a grid's only)
        controls = QtWidgets.QHBoxLayout()
        controls.addWidget(QtWidgets.QLabel("Maps:"))
        controls.addWidget(self.spin_count)
        controls.addWidget(self.check_topography)
        controls.addWidget(self.check_curve)
        controls.addWidget(self.check_selector)
        controls.addStretch(1)
        maps = QtWidgets.QWidget()
        self.area = QtWidgets.QGridLayout(maps)
        self.area.setContentsMargins(0, 0, 0, 0)
        self.area.setSpacing(4)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(controls)
        layout.addWidget(maps, 1)
        self.spin_count.valueChanged.connect(lambda _value: self._build())
        self.check_topography.toggled.connect(lambda _on: self._build())
        self.check_curve.toggled.connect(self._curve_toggled)
        self.check_selector.toggled.connect(lambda _on: self.refresh_overlays())
        self._build()

    # ----------------------------------------------------------- the tiles
    def _with_topography(self) -> bool:
        return self.check_topography.isChecked() and self.window.dataset.topography is not None

    def _with_curve(self) -> bool:
        return self.curve is not None and self.check_curve.isChecked()

    def selector_on(self) -> bool:
        """The cross of the point chosen shown on the maps, moved by a click and the arrow keys: a grid's when its
        Curve selector is ticked, a QPI window's always, a gate imaging window's never
        (:attr:`~.data_windows.GridWindow.expanded_marker`)."""
        if not getattr(self.window, "expanded_marker", True):
            return False
        return self.check_selector.isChecked() if self.curve is not None else True

    def count(self) -> int:
        return self.spin_count.value()

    def spread(self, maps: int) -> list[int]:
        """``maps`` sweep indices spread evenly from the lowest to the highest sweep value."""
        last = max(len(self.window.v) - 1, 0)
        if maps <= 1:
            return [last // 2]
        return [round(k * last / (maps - 1)) for k in range(maps)]

    def _build(self, indices: list[int] | None = None) -> None:
        """The pictures again: ``count`` of them — the topography in the middle and the dI/dV curve last when ticked
        (one map at least) —, the maps at the sweep indices ``indices`` (the first ones when there are more), else
        spread over the sweep."""
        self.release_curve()  # (the spectrum back in its window before its picture goes)
        for tile in self.tiles + ([self.curve_tile] if self.curve_tile is not None else []):
            self.area.removeWidget(tile)
            tile.deleteLater()
        self.curve_tile = None
        count = self.count()
        topography = self._with_topography() and count > 1
        curve = self._with_curve() and count > 1 + topography
        maps = count - topography - curve
        self.indices = (list(indices)[:maps] if indices is not None and len(indices) >= maps
                        else self.spread(maps))
        columns = math.ceil(math.sqrt(count))
        middle = (count - 1) // 2 if topography else -1
        self.tiles, k = [], 0
        for slot in range(count):
            if curve and slot == count - 1:
                self.curve_tile = _CurveTile()
                self.area.addWidget(self.curve_tile, slot // columns, slot % columns)
                continue
            tile = _Tile(self, topography=slot == middle)
            if not tile.topography:
                tile.index = self.indices[k]
                k += 1
            self.tiles.append(tile)
            self.area.addWidget(tile, slot // columns, slot % columns)
        if self.window.is_expanded():
            self.place_curve()
        self.refresh()

    def _curve_toggled(self, on: bool) -> None:
        """dI/dV curve ticked or not: the pictures again, the maps kept at their sweep values (ticked with no room
        left for it: one picture more)."""
        room = self.count() - 1 - (self._with_topography() and self.count() > 1)
        if on and room < 1 and self.count() < MAX_TILES:
            self.spin_count.blockSignals(True)
            self.spin_count.setValue(self.count() + 1)
            self.spin_count.blockSignals(False)
        self._build(self.indices)

    def set_index(self, tile: _Tile, index: int) -> None:
        """Another sweep value for one map."""
        index = int(min(max(index, 0), len(self.window.v) - 1))
        tile.index = index
        self.indices = [t.index for t in self.tiles if not t.topography]
        self._show(tile)

    def map_tiles(self) -> list[_Tile]:
        return [tile for tile in self.tiles if not tile.topography]

    def place_curve(self) -> None:
        """The expanded mode shown: the grid's spectrum graph in the dI/dV curve picture when there is one, else (or
        unticked) left beside the window's map (hidden with it)."""
        if self.curve is None:
            return
        if self.curve_tile is None:
            self.window.spectrum_home()
        elif not self.curve_tile.holds(self.curve):
            self.curve_tile.layout().addWidget(self.window.lend_spectrum())
            self.curve.show()

    def release_curve(self) -> None:
        """The grid's spectrum graph back beside the window's map (its picture going, or the expanded mode left)."""
        if self.curve is not None and self.curve_tile is not None and self.curve_tile.holds(self.curve):
            self.window.spectrum_home()

    def create_window(self, tile: _Tile) -> None:
        """Create window under a picture: its map in an image window of its own, as drawn here (its sweep value,
        processing, colours and colour range: :meth:`~.data_windows.GridWindow.open_map_window`); the topography:
        its window (as the Topography button)."""
        if tile.topography:
            self.window.topography_requested.emit()
        else:
            self.window.open_map_window(tile.index, tile.levels)

    # ------------------------------------------------------------ drawing
    def refresh(self) -> None:
        """Draw every picture again (another signal, processing, palette...)."""
        has_topography = self.window.dataset.topography is not None
        self.check_topography.setVisible(has_topography)  # (Replace image may give one)
        if not has_topography and self.check_topography.isChecked():
            self.check_topography.setChecked(False)  # (rebuilds the pictures without it)
            return
        for tile in self.tiles:
            self._show(tile)

    def _lut(self) -> np.ndarray:
        return lookup_table(self.window.colormap_name, reverse=self.window.reversed_colours)

    def _show(self, tile: _Tile) -> None:
        window = self.window
        if tile.topography:
            image = window.dataset.topography
            data = np.asarray(image.channels[0].data, dtype=float)
            tile.show_data(data, self._lut(), robust_levels(data), "Topography", (image.x_size, image.y_size))
        else:
            data = window.processed_map(tile.index)
            levels = window._cube_levels() if window.movie_palette() else window.map_levels(data)
            value = window.sweep_value_text(tile.index)
            tile.show_data(data, self._lut(), levels, value, (window.dataset.x_size, window.dataset.y_size))
            tile.show_index()
        self._overlays(tile)

    def refresh_overlays(self) -> None:
        for tile in self.tiles:
            self._overlays(tile)

    def _overlays(self, tile: _Tile) -> None:
        """The chosen points and areas and the point of the spectrum on a picture (on the topography: where they
        are on it, an area of a turned frame turned)."""
        window = self.window
        grid = window.dataset
        rows, cols = grid.shape[:2]
        image = grid.topography if tile.topography else None
        width, height = (image.shape[1], image.shape[0]) if image is not None else (cols, rows)

        def place(row: int, col: int) -> tuple[float, float]:
            fx, fy = point_on_image(grid, row, col, image) if image is not None else point_fractions(grid.shape, row,
                                                                                                    col)
            return fx * width, fy * height

        def corners(region: list[int]) -> list[tuple[float, float]]:
            return [(fx * width, fy * height) for fx, fy in region_corners(grid, region, image)]

        marks = [([place(r, c) for r, c in points], [corners(region) for region in regions], active)
                 for points, regions, active in window.selection_marks()]
        tile.show_overlays(marks, place(*window.selected) if self.selector_on() else None)

    def clicked(self, x: float, y: float) -> None:
        """A click on a map (its pixels): that point's spectrum (none without the curve selector)."""
        if not self.selector_on():
            return
        rows, cols = self.window.dataset.shape[:2]
        col, row = int(math.floor(x)), rows - 1 - int(math.floor(y))
        if 0 <= row < rows and 0 <= col < cols:
            self.window._on_map_clicked(row, col)

    def arrow(self, dx: int, dy: int) -> None:
        """An arrow key on a map (clicked first): the point of the spectrum one grid point to the right (``dx`` = 1),
        left, up (``dy`` = 1) or down — row 0 at the top —, within the grid (none without the curve selector)."""
        if not self.selector_on():
            return
        rows, cols = self.window.dataset.shape[:2]
        row, col = self.window.selected
        new_row, new_col = min(max(row - dy, 0), rows - 1), min(max(col + dx, 0), cols - 1)
        if (new_row, new_col) != (row, col):
            self.window._on_map_clicked(new_row, new_col)

    # ------------------------------------------------------------ settings
    def state(self) -> dict:
        return {"count": self.count(), "indices": list(self.indices), "topography": self.check_topography.isChecked(),
                "curve": self.check_curve.isChecked(), "selector": self.check_selector.isChecked()}

    def apply_state(self, state: dict) -> None:
        boxes = (self.spin_count, self.check_topography, self.check_curve, self.check_selector)
        for widget in boxes:
            widget.blockSignals(True)
        self.spin_count.setValue(int(state.get("count", self.count())))
        self.check_topography.setChecked(bool(state.get("topography", self.check_topography.isChecked())))
        self.check_curve.setChecked(bool(state.get("curve", self.check_curve.isChecked())))
        self.check_selector.setChecked(bool(state.get("selector", self.check_selector.isChecked())))
        for widget in boxes:
            widget.blockSignals(False)
        last = max(len(self.window.v) - 1, 0)
        indices = [min(max(int(k), 0), last) for k in state.get("indices", [])]
        self._build(indices or None)
