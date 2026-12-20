# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the grid spectroscopy tools: Select points / areas, the map as an image (Create window), Expanded mode, the topography's marker
and Replace image, and the image tools on the maps (Smooth, Flatten, Equalize, Zoom)."""

from __future__ import annotations

import dataclasses
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.colormaps import DEFAULT_COLORMAP  # noqa: E402
from yispm.gui.data_windows import (ROBUST_INFO, GridWindow, ImageWindow, SpectrumWindow,  # noqa: E402
                                     create_data_window)
from yispm.gui.image_tools import EqualizeDialog, FlattenDialog, PointSelection  # noqa: E402
from yispm.processing.grid import (crop_grid, mirror_grid, mirrored_step, point_on_image,  # noqa: E402
                                   region_corners, region_points)

ROWS, COLS, POINTS = 5, 6, 7


def topography(name: str = "topo.sxm", size=(6e-9, 5e-9), offset=(0.0, 0.0), shape=(10, 12)) -> ImageData:
    rows, cols = shape
    z = 1e-11 * np.add.outer(np.arange(rows), np.arange(cols))
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=size[0], y_size=size[1],
                     x_offset=offset[0], y_offset=offset[1], channels=[Channel(name="Z", unit="m", data=z)])


def grid(with_topography: bool = True) -> GridData:
    """5 × 6 points, 7 bias values: the signal is 10·row + column + 0.1·(bias index) pA."""
    r, c, k = np.meshgrid(np.arange(ROWS), np.arange(COLS), np.arange(POINTS), indexing="ij")
    data = (10.0 * r + c + 0.1 * k) * 1e-12
    return GridData(name="grid.3ds", source_path=Path("grid.3ds"), source_format="test",
                    channels=[Channel(name="LI Demod 1 X", unit="A", data=data)],
                    sweep=Axis(name="Bias", unit="V", values=np.linspace(-1.0, 1.0, POINTS)),
                    x_size=6e-9, y_size=5e-9, topography=topography() if with_topography else None)


def click_map(plot, x: float, y: float) -> None:
    """A left click (press and release, as the mouse gives them) at axis coordinates (x, y) of the map ``plot``."""
    point = QtCore.QPointF(plot.mapFromScene(plot.plot.vb.mapViewToScene(QtCore.QPointF(x, y))))
    where = plot.viewport().mapToGlobal(point.toPoint()).toPointF()
    left = QtCore.Qt.MouseButton.LeftButton
    for kind, buttons in ((QtCore.QEvent.Type.MouseButtonPress, left),
                          (QtCore.QEvent.Type.MouseButtonRelease, QtCore.Qt.MouseButton.NoButton)):
        QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
            kind, point, where, left, buttons, QtCore.Qt.KeyboardModifier.NoModifier))


class GridFunctionTests(unittest.TestCase):
    def test_points_crop_and_places(self):
        self.assertEqual(region_points([[0, 2, 1, 3], [1, 3, 2, 4]], (5, 6)),
                         [(0, 1), (0, 2), (1, 1), (1, 2), (1, 3), (2, 2), (2, 3)])  # each point once
        g = grid()
        part = crop_grid(g, [1, 3, 2, 5])
        self.assertEqual(part.shape, (2, 3, POINTS))
        np.testing.assert_allclose(part.channels[0].data[0, 0], g.channels[0].data[1, 2])
        self.assertAlmostEqual(part.x_size, 3e-9)
        self.assertAlmostEqual(part.y_size, 2e-9)
        self.assertAlmostEqual(part.x_offset, 0.5e-9)  # the centre moved: columns 2…5 of 6 (1 nm each)
        self.assertAlmostEqual(part.y_offset, 0.5e-9)  # rows 1…3 of 5, from the top
        self.assertEqual(part.topography.shape, (4, 6))  # its topography too (the same frame)
        with self.assertRaises(ValueError):
            crop_grid(g, [3, 3, 0, 2])
        self.assertEqual(point_on_image(g, 0, 0, g.topography), (0.5 / COLS, 1 - 0.5 / ROWS))  # same frame
        larger = topography("large.sxm", size=(12e-9, 10e-9))                  # twice larger, the same centre
        fx, fy = point_on_image(g, 0, 0, larger)
        self.assertAlmostEqual(fx, 0.25 + 0.5 * 0.5 / COLS)
        self.assertAlmostEqual(fy, 0.25 + 0.5 * (1 - 0.5 / ROWS))
        apart = topography("apart.sxm", offset=(1e-6, 1e-6))                  # frames apart: as the grid's own
        self.assertEqual(point_on_image(g, 0, 0, apart), (0.5 / COLS, 1 - 0.5 / ROWS))
        np.testing.assert_allclose(region_corners(g, [1, 3, 2, 5]),          # its pixels' edges, from bottom left
                                   [(2 / 6, 0.4), (5 / 6, 0.4), (5 / 6, 0.8), (2 / 6, 0.8)])
        np.testing.assert_allclose(region_corners(g, [0, ROWS, 0, COLS], larger),  # the whole grid on a larger image
                                   [(0.25, 0.25), (0.75, 0.25), (0.75, 0.75), (0.25, 0.75)])

    def test_mirror_grid_and_its_steps(self):
        g = grid()
        g.positions = np.stack(np.meshgrid(np.arange(COLS) * 1e-9, np.arange(ROWS)[::-1] * 1e-9), axis=-1)
        g.parameters = [Channel(name="Z", unit="m", data=np.add.outer(10.0 * np.arange(ROWS), np.arange(COLS)))]
        left_right = mirror_grid(g, "horizontal")                          # columns in the other order
        self.assertEqual(left_right.name, "grid.3ds (horizontal mirror)")
        np.testing.assert_allclose(left_right.channels[0].data, g.channels[0].data[:, ::-1])
        np.testing.assert_allclose(left_right.positions, g.positions[:, ::-1])  # (each spectrum: where measured)
        np.testing.assert_allclose(left_right.parameters[0].data, g.parameters[0].data[:, ::-1])
        np.testing.assert_allclose(left_right.topography.channels[0].data, g.topography.channels[0].data[:, ::-1])
        self.assertEqual((left_right.x_size, left_right.y_size), (g.x_size, g.y_size))  # the frame kept
        top_bottom = mirror_grid(g, "vertical")                            # rows in the other order
        np.testing.assert_allclose(top_bottom.channels[0].data, g.channels[0].data[::-1])
        np.testing.assert_allclose(top_bottom.topography.channels[0].data, g.topography.channels[0].data[::-1])
        with self.assertRaises(ValueError):
            mirror_grid(g, "diagonal")
        step = {"step": "flatten_plus", "subtract": "offset", "regions": [[0, 2, 1, 3]]}  # 5 × 6 points
        self.assertEqual(mirrored_step(step, "horizontal", (ROWS, COLS))["regions"], [[0, 2, 3, 5]])
        self.assertEqual(mirrored_step(step, "vertical", (ROWS, COLS))["regions"], [[3, 5, 1, 3]])
        self.assertEqual(step["regions"], [[0, 2, 1, 3]])                  # (the step itself unchanged)
        self.assertEqual(mirrored_step("derivative", "horizontal", (ROWS, COLS)), "derivative")


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()

    def window(self, dataset):
        window = create_data_window(dataset)
        window.resize(900, 560)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class GridWindowTests(_Windows):
    def test_create_window_of_the_spectrum(self):
        w = self.window(grid(with_topography=False))
        opened = []
        w.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        w._on_map_clicked(2, 3)
        self.assertIs(w.spectrum.create_button.parentItem(), w.spectrum.getPlotItem())  # in the graph's corner
        w.spectrum.create_button.clicked.emit(w.spectrum.create_button)
        dataset, state = opened[-1]
        np.testing.assert_allclose(dataset.channels[0].data, w.cube()[2, 3, :])      # the spectrum shown
        self.assertEqual((dataset.x.name, dataset.x.unit), ("Bias", "V"))
        self.assertIn("spectrum at point [2, 3]", dataset.name)

    def test_map_processing_leaves_the_spectra(self):
        w = self.window(grid())
        self.assertIsInstance(w, GridWindow)
        spectrum = np.array(w.cube()[2, 3, :])
        raw_map = np.array(w.processed_map())
        w.apply_step("equalize")
        self.assertFalse(np.allclose(w.processed_map(), raw_map))
        np.testing.assert_allclose(w.cube()[2, 3, :], spectrum)              # the spectra as they were
        self.assertIn("maps", w.processing_text())
        w.apply_curve_step({"step": "invert_y"})
        self.assertTrue(w.undo_last())                                        # the last one first: the curves
        self.assertEqual((w.curve_steps, w.history), ([], ["equalize"]))
        self.assertTrue(w.undo_last())
        self.assertEqual(w.history, [])
        state = w.view_state()
        self.assertEqual(state["map_processing"], [])
        w.apply_step("smooth")
        other = self.window(grid())
        other.apply_view_state(w.view_state())                                # copied / saved with the window
        self.assertEqual(other.history, ["smooth"])

    def test_map_derivative_and_filters_leave_the_spectra(self):
        """Image tool bar ▸ Derivative and Nonlinear filters on a grid (user's wish): every map, a change per pixel
        as on an image — named so on the map —, the spectra as they were."""
        w = self.window(grid())
        spectrum = np.array(w.cube()[2, 3, :])
        w.apply_step("derivative")                                          # along X: 1 pA per column
        np.testing.assert_allclose(w.processed_map(), 1e-12)
        np.testing.assert_allclose(w.cube()[2, 3, :], spectrum)
        self.assertEqual(w.displayed_quantity(), ("dLI Demod 1 X/dx (per pixel)", "A"))
        self.assertEqual(w.map.labels["z"], w.displayed_quantity())        # (its colour bar)
        self.assertIn("dLI Demod 1 X/dx (per pixel)", w.data_text(w.map)[1])
        self.assertEqual(w.processing_text(), "maps derivative along x")
        w.slider.setValue(0)                                                # another bias: its map derived too
        np.testing.assert_allclose(w.processed_map(), 1e-12)
        w.set_history([{"step": "derivative_advanced", "interval": "auto", "model": "difference",
                        "direction": "y"}])                                 # along Y: 10 pA per row, upwards
        np.testing.assert_allclose(w.processed_map(), -10e-12)             # (row 0 at the top)
        self.assertEqual(w.displayed_quantity()[0], "dLI Demod 1 X/dy (per pixel)")
        w.set_history([{"step": "rank_filter", "filter": "median", "size": 3}])
        self.assertIn("maps median filter", w.processing_text())
        self.assertEqual(w.displayed_quantity(), ("LI Demod 1 X", "A"))
        np.testing.assert_allclose(w.cube()[2, 3, :], spectrum)

    def test_points_areas_and_extract(self):
        w = self.window(grid())
        curves = w.points_dataset([(0, 0), (2, 3)])
        self.assertEqual(curves.name, "Curve from grid.3ds")
        self.assertEqual([c.name for c in curves.channels], ["[0, 0]", "[2, 3]"])
        np.testing.assert_allclose(curves.channels[1].data, (23 + 0.1 * np.arange(POINTS)) * 1e-12)
        np.testing.assert_allclose(curves.x.values, np.linspace(-1, 1, POINTS))
        every = w.areas_dataset([[0, 2, 0, 2], [1, 2, 1, 3]])
        self.assertEqual(every.name, "All curves from grid.3ds")
        self.assertEqual(len(every.channels), 5)                              # 4 + 1 new point
        w.slider.setValue(4)
        image, state = w.map_dataset()
        self.assertIs(type(image), ImageData)
        self.assertEqual(image.name, "grid.3ds (LI Demod 1 X at 333.3 mV)")
        np.testing.assert_allclose(image.channels[0].data, w.cube()[:, :, 4])
        self.assertEqual((image.x_size, image.y_size), (6e-9, 5e-9))
        self.assertEqual(state["map"]["levels"], [float(v) for v in w.map.colorbar.levels()])  # the same contrast
        self.assertIn(ROBUST_INFO, image.info)                                # and colour scale (without spikes)
        w.add_selection("points", points=[(0, 0), (1, 1)])
        w.add_selection("areas", regions=[[0, 2, 0, 2]])
        self.assertEqual(len(w._selection_items), 2)                          # the crosses, one rectangle
        w.remove_selection("points")
        w.remove_selection("areas")
        self.assertEqual(w._selection_items, [])

    def test_selections_of_several_curves_windows(self):
        w = self.window(grid())
        w.add_selection(1, points=[(0, 0), (1, 1)])
        w.add_selection(2, regions=[[0, 2, 0, 2]])                            # the newest: active
        green, blue = GridWindow.ACTIVE_SELECTION_COLOUR, GridWindow.SELECTION_COLOUR
        self.assertEqual(w.selection_points, [(0, 0), (1, 1)])                # both kept (none forgotten)
        self.assertEqual(w.selection_regions, [[0, 2, 0, 2]])
        crosses, area = w._selection_items
        self.assertEqual(crosses.opts["pen"].color(), blue)
        self.assertEqual(area.pen().color(), green)
        self.assertTrue(w.set_active_selection(1))                            # its curves window activated
        area, crosses = w._selection_items                                    # (the active one drawn last)
        self.assertEqual((crosses.opts["pen"].color(), area.pen().color()), (green, blue))
        self.assertFalse(w.set_active_selection(3))                           # not one of this grid
        w.set_expanded(True)
        tile = w.expanded.map_tiles()[0]
        self.assertEqual(len(tile.active_crosses.getData()[0]), 2)
        self.assertEqual(len(tile.crosses.getData()[0]), 0)
        self.assertEqual(tile.areas[0].pen().color(), blue)
        np.testing.assert_allclose([(p.x(), p.y()) for p in tile.areas[0].polygon()],
                                   [(0, ROWS - 2), (2, ROWS - 2), (2, ROWS), (0, ROWS)])  # its pixels' edges
        w.remove_selection(1)
        self.assertEqual(w.selection_points, [])
        self.assertIsNone(w.active_selection)

    def test_expanded_bars(self):
        w = self.window(grid())
        w.set_expanded(True)
        tile = w.expanded.map_tiles()[1]
        self.assertTrue(tile.slider.isVisibleTo(tile))
        self.assertEqual((tile.slider.maximum(), tile.slider.value()), (POINTS - 1, tile.index))
        tile.slider.setValue(5)                                               # dragged: another bias for this map
        self.assertEqual(tile.index, 5)
        self.assertEqual(w.expanded.indices[1], 5)
        self.assertEqual(tile.label.text(), "666.7 mV")                       # (-1 … 1 V in 7 points)
        tile.btn_previous.click()                                             # the arrows move the bar too
        self.assertEqual((tile.index, tile.slider.value()), (4, 4))
        topography = next(t for t in w.expanded.tiles if t.topography)
        self.assertFalse(topography.slider.isVisibleTo(topography))

    def test_expanded_maps_keep_the_proportions(self):
        w = self.window(dataclasses.replace(grid(), y_size=10e-9))                  # points twice as high as wide
        self.assertAlmostEqual(w.map_plot().pixel_aspect(), 0.5)
        w.set_expanded(True)
        tile = w.expanded.map_tiles()[0]
        self.assertAlmostEqual(float(tile.box.state["aspectLocked"]), 0.5)          # as the grid's map
        topography = next(t for t in w.expanded.tiles if t.topography)
        self.assertAlmostEqual(float(topography.box.state["aspectLocked"]), 1.0)    # its own square pixels

    def test_flatten_and_equalize_without_spikes(self):
        data = 1e-12 * (np.add.outer(np.arange(40), np.arange(40)) % 7)     # 0 … 6 pA
        data[0, 0] = 1e-9                                                     # one spike, as in dI/dV maps

        def colours(preview) -> int:  # how many colours the picture shows
            image = preview._image
            return len({image.pixel(x, y) for x in range(image.width()) for y in range(image.height())})

        for robust in (False, True):
            flatten = FlattenDialog(data, DEFAULT_COLORMAP, robust=robust)
            equalize = EqualizeDialog(data, DEFAULT_COLORMAP, robust=robust)
            busy = int((equalize.chart.counts > 0).sum())                     # bars of the height chart
            if robust:                                                        # the map seen (as on the grid)
                self.assertGreaterEqual(colours(flatten.simple_actual), 7)
                self.assertGreaterEqual(colours(equalize.actual), 7)
                self.assertGreaterEqual(busy, 7)
            else:                                                             # the spike takes the whole scale
                self.assertLessEqual(colours(flatten.simple_actual), 3)
                self.assertEqual(busy, 2)
            for dialog in (flatten, equalize):
                dialog.deleteLater()

    def test_expanded_mode(self):
        w = self.window(grid())
        w.set_expanded(True)
        self.assertTrue(w.is_expanded())
        self.assertFalse(w.sweep_bar.isVisible())
        view = w.expanded
        self.assertEqual(view.count(), 8)                                     # 9 pictures at first, fewer for fewer
        self.assertEqual([t.topography for t in view.tiles].index(True), 3)    # biases: the 7 and the topography (in
        self.assertEqual(view.indices, [0, 1, 2, 3, 4, 5, 6])                 # the middle) — each map once
        many = self.window(dataclasses.replace(grid(), channels=[Channel(name="LI Demod 1 X", unit="A",
                                                                         data=np.zeros((ROWS, COLS, 40)))],
                                               sweep=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 40))))
        many.set_expanded(True)
        self.assertEqual(many.expanded.count(), 9)                            # (more biases: 9)
        tile = view.map_tiles()[0]
        tile.btn_next.click()
        self.assertEqual(tile.index, 1)
        self.assertIn("mV", tile.label.text())
        view.spin_count.setValue(4)
        self.assertEqual((len(view.tiles), len(view.map_tiles())), (4, 3))
        view.check_topography.setChecked(False)
        self.assertEqual(len(view.map_tiles()), 4)
        view.clicked(2.5, ROWS - 1.5)                                         # a click: the point of the spectrum
        self.assertEqual(w.selected, (1, 2))
        state = w.view_state()["expanded"]
        self.assertEqual((state["on"], state["count"], state["topography"]), (True, 4, False))
        other = self.window(grid())
        other.apply_view_state(w.view_state())
        self.assertTrue(other.is_expanded())
        self.assertEqual(other.expanded.indices, view.indices)
        w.set_expanded(False)
        self.assertFalse(w.is_expanded())
        self.assertTrue(w.sweep_bar.isVisible())

    def test_expanded_mode_spectrum_and_create_window(self):
        """The expanded mode of a grid (user's wish): *dI/dV curve* (unticked at first) shows the spectrum of the point
        marked as the last picture — the maps keep their biases, its red line hidden: each map has its own bias —,
        back beside the map after; nothing on the right of the maps any more, no line of hints; Create window under
        each map, shown with the mouse over it: that map as drawn there in an image window (the topography's: its
        window)."""
        w = self.window(grid())
        sizes = w.split.sizes()
        w.set_expanded(True)
        view = w.expanded
        texts = [label.text() for label in view.findChildren(QtWidgets.QLabel)]
        self.assertFalse(any("the wheel" in text for text in texts))          # (the hints: gone, user's wish)
        self.assertTrue(view.check_curve.isVisibleTo(view))
        self.assertFalse(view.check_curve.isChecked())                        # not shown at first
        self.assertIsNone(view.curve_tile)
        self.assertFalse(w.spectrum.isVisible())                              # (beside the hidden map)
        self.assertEqual(w.split.indexOf(w.spectrum), 1)
        self.assertFalse(w.sweep_line.isVisible())
        view.spin_count.setValue(5)                                           # 4 maps and the topography
        indices = list(view.indices)
        view.check_curve.setChecked(True)                                     # the curve: the last picture
        APP.processEvents()                                                   # (the new pictures shown)
        self.assertIsNotNone(view.curve_tile)
        self.assertTrue(view.curve_tile.holds(w.spectrum))
        self.assertTrue(w.spectrum.isVisible())
        self.assertEqual(len(view.map_tiles()), 3)                            # (it counts among the pictures)
        self.assertEqual(view.indices, indices[:3])                           # the maps kept at their biases
        position = view.area.getItemPosition(view.area.indexOf(view.curve_tile))
        self.assertEqual(position[:2], (1, 1))                                # the last of the 3 + 2
        self.assertEqual([t.topography for t in view.tiles].index(True), 2)   # (the topography in the middle)
        view.clicked(2.5, ROWS - 1.5)                                         # a map clicked: its spectrum there
        self.assertEqual(w.selected, (1, 2))
        np.testing.assert_allclose(w.curve.getData()[1], w.cube()[1, 2, :])
        self.assertTrue(w.view_state()["expanded"]["curve"])
        view.spin_count.setValue(6)                                           # (pictures made again: it moves along)
        self.assertTrue(view.curve_tile.holds(w.spectrum))
        tile = view.map_tiles()[2]
        self.assertFalse(tile.btn_create.isVisibleTo(tile))                   # only with the mouse over the map
        QtWidgets.QApplication.sendEvent(tile, QtGui.QEnterEvent(QtCore.QPointF(5, 5), QtCore.QPointF(5, 5),
                                                                 QtCore.QPointF(5, 5)))
        self.assertTrue(tile.btn_create.isVisibleTo(tile))
        opened = []
        w.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        tile.btn_create.click()
        image, state = opened[-1]
        self.assertIsInstance(image, ImageData)
        np.testing.assert_allclose(image.channels[0].data, w.cube()[:, :, tile.index])  # that map, not the slider's
        self.assertIn(tile.label.text(), image.name)
        self.assertEqual(state["map"]["levels"], list(tile.levels))           # its colour range, the whole map
        self.assertNotIn("range", state["map"])
        QtWidgets.QApplication.sendEvent(tile, QtCore.QEvent(QtCore.QEvent.Type.Leave))
        self.assertFalse(tile.btn_create.isVisibleTo(tile))
        asked = []
        w.topography_requested.connect(lambda: asked.append(True))
        topography = next(t for t in view.tiles if t.topography)
        topography.btn_create.click()                                         # the topography: its window
        self.assertEqual(asked, [True])
        w.set_expanded(False)                                                 # back beside the map, at its width
        self.assertEqual(w.split.indexOf(w.spectrum), 1)
        self.assertEqual(w.split.sizes(), sizes)
        self.assertTrue(w.sweep_line.isVisible())
        self.assertTrue(w.spectrum.isVisible())
        w.set_expanded(True)                                                  # (again: in its picture again)
        self.assertTrue(view.curve_tile.holds(w.spectrum))
        view.check_curve.setChecked(False)                                    # unticked: back beside the map
        self.assertIsNone(view.curve_tile)
        self.assertEqual(w.split.indexOf(w.spectrum), 1)
        self.assertEqual(len(view.map_tiles()), 5)                            # (its picture: a map again)
        w.set_expanded(False)
        self.assertEqual(w.split.sizes(), sizes)
        no_topography = self.window(grid(with_topography=False))
        no_topography.set_expanded(True)
        self.assertFalse(no_topography.expanded.check_topography.isVisibleTo(no_topography.expanded))

    def test_arrow_keys_move_the_point(self):
        """The map clicked (user's wish): the arrow keys move the point of the spectrum one grid point as shown — Up:
        the row above —, stopping at the edges; the bar of the bias keeps its own arrow keys."""
        w = self.window(grid(with_topography=False))
        keys = QtCore.Qt.Key
        QtTest.QTest.mouseClick(w.map.viewport(), QtCore.Qt.MouseButton.LeftButton)  # (the map has the focus)
        self.assertIs(QtWidgets.QApplication.focusWidget(), w.map)
        w._on_map_clicked(2, 3)
        for key, point in ((keys.Key_Up, (1, 3)), (keys.Key_Left, (1, 2)), (keys.Key_Down, (2, 2)),
                           (keys.Key_Right, (2, 3))):
            QtTest.QTest.keyClick(w.map, key)
            self.assertEqual(w.selected, point)
        self.assertEqual(w.spectrum.plotItem.titleLabel.text, "Spectrum at point [2, 3]")
        np.testing.assert_allclose(w.curve.getData()[1], w.cube()[2, 3, :])  # its spectrum shown
        for _ in range(COLS + 1):
            QtTest.QTest.keyClick(w.map, keys.Key_Right)
        self.assertEqual(w.selected, (2, COLS - 1))                           # stops at the edge
        index = w.slider.value()
        w.slider.setFocus()
        QtTest.QTest.keyClick(w.slider, keys.Key_Left)
        self.assertEqual((w.slider.value(), w.selected), (index - 1, (2, COLS - 1)))
        w.set_expanded(True)                                                  # the maps of the expanded mode too
        tile = w.expanded.map_tiles()[0]
        QtTest.QTest.mouseClick(tile.graphics.viewport(), QtCore.Qt.MouseButton.LeftButton)
        self.assertIs(QtWidgets.QApplication.focusWidget(), tile.graphics)
        w._on_map_clicked(2, 3)
        QtTest.QTest.keyClick(tile.graphics, keys.Key_Up)
        QtTest.QTest.keyClick(tile.graphics, keys.Key_Left)
        self.assertEqual(w.selected, (1, 2))
        np.testing.assert_allclose([v[0] for v in tile.marker.getData()], [2.5, ROWS - 1.5])  # its cross follows

    def test_expanded_curve_selector(self):
        """Expanded mode ▸ Curve selector (user's wish; ticked at first): the cross of the point of the dI/dV curve on
        every map, moved by a click and the arrow keys; unticked, no cross and neither a click nor an arrow key moves
        the point; kept with the window's settings."""
        w = self.window(grid())
        w.set_expanded(True)
        view = w.expanded
        self.assertTrue(view.check_selector.isVisibleTo(view))
        self.assertTrue(view.check_selector.isChecked())
        w._on_map_clicked(2, 3)
        tile = view.map_tiles()[0]
        self.assertEqual(len(tile.marker.getData()[0]), 1)                    # the cross
        view.check_selector.setChecked(False)
        for t in view.tiles:
            self.assertEqual(len(t.marker.getData()[0]), 0)                   # no cross on any picture
        view.clicked(0.5, ROWS - 0.5)                                         # a click chooses nothing
        view.arrow(1, 0)
        self.assertEqual(w.selected, (2, 3))
        state = w.view_state()["expanded"]
        self.assertFalse(state["selector"])
        other = self.window(grid())
        other.apply_view_state(w.view_state())
        self.assertFalse(other.expanded.check_selector.isChecked())
        view.check_selector.setChecked(True)
        view.clicked(0.5, ROWS - 0.5)
        self.assertEqual(w.selected, (0, 0))
        self.assertEqual(len(tile.marker.getData()[0]), 1)

    def test_expanded_curve_takes_a_picture_when_none_is_left(self):
        """dI/dV curve ticked with no picture left for it (one map, or one and the topography): one picture more."""
        w = self.window(grid())
        w.set_expanded(True)
        view = w.expanded
        view.spin_count.setValue(2)                                           # a map and the topography
        view.check_curve.setChecked(True)
        self.assertEqual(view.count(), 3)
        self.assertEqual((len(view.map_tiles()), sum(t.topography for t in view.tiles)), (1, 1))
        self.assertTrue(view.curve_tile.holds(w.spectrum))

    def test_point_selection(self):
        w = self.window(grid())
        chosen = []
        selection = PointSelection(w.map)
        selection.finished.connect(chosen.append)
        selection.toggle(1, 2)
        selection.toggle(3, 4)
        selection.toggle(1, 2)                                                # again: out
        selection.finish()
        self.assertEqual(chosen, [[(3, 4)]])


class MainWindowTests(_Windows):
    def setUp(self):
        super().setUp()
        self.main = main_module.MainWindow()
        self.main.resize(1300, 850)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()

    def test_profile_on_the_map(self):
        """Image tool bar ▸ Profile on the map of a grid (user's wish): the map shown along the line — its profile
        follows the sweep value —; the clicks that draw the line leave the spectrum's point where it was."""
        main = self.main
        window = main.add_data_window(grid())
        w = window.widget()
        main.mdi.setActiveSubWindow(window)
        APP.processEvents()
        main._update_process_actions()
        self.assertTrue(main.process_actions["profile"].isEnabled())
        self.assertFalse(main.process_actions["multiple_profile"].isEnabled())  # (images only)
        selected = w.selected
        main.toggle_profile()
        self.assertIs(main._profile[0], w)
        y = (ROWS - 2 - 0.5) * 1e-9                                          # row 2 from the top (1 nm points)
        click_map(w.map, 0.5e-9, y)                                          # the centres of columns 0 and 5
        click_map(w.map, 5.5e-9, y)
        self.assertEqual(w.selected, selected)                               # (drawing: no spectrum chosen)
        profile = main.profile_manager.profiles[-1]
        self.assertIs(profile.image, w)
        data = profile.dataset()
        self.assertEqual(data.name, "Profile 1 from grid.3ds")
        self.assertAlmostEqual(data.x.values[-1], 5e-9, delta=0.1e-9)
        k = w.slider.value()
        np.testing.assert_allclose(data.channels[0].data, (20.0 + np.linspace(0, 5, len(data.x.values)) + 0.1 * k)
                                   * 1e-12, atol=0.3e-12)                    # 10·row + column + 0.1·(bias index)
        self.assertEqual(data.info["Processed before"], "map at Bias = 0 V")
        w.slider.setValue(0)                                                 # another bias: the profile follows
        data = profile.dataset()
        np.testing.assert_allclose(data.channels[0].data, (20.0 + np.linspace(0, 5, len(data.x.values))) * 1e-12,
                                   atol=0.3e-12)
        self.assertEqual(data.info["Processed before"], "map at Bias = -1 V")
        main.toggle_profile()                                                # ended: a click chooses a spectrum
        click_map(w.map, 0.5e-9, 0.5e-9)
        self.assertEqual(w.selected, (ROWS - 1, 0))

    def test_arrow_keys_in_the_workspace(self):
        """In the main window too, the arrow keys move the point of the map clicked (no shortcut of the main window
        takes them)."""
        window = self.main.add_data_window(grid())
        w = window.widget()
        self.main.mdi.setActiveSubWindow(window)
        self.main.activateWindow()  # (off screen, the main window is no longer active once a window opened)
        self.assertTrue(QtTest.QTest.qWaitForWindowActive(self.main))
        QtTest.QTest.mouseClick(w.map.viewport(), QtCore.Qt.MouseButton.LeftButton)
        self.assertIs(QtWidgets.QApplication.focusWidget(), w.map)
        w._on_map_clicked(2, 3)
        QtTest.QTest.keyClick(w.map, QtCore.Qt.Key.Key_Down)
        QtTest.QTest.keyClick(w.map, QtCore.Qt.Key.Key_Right)
        self.assertEqual(w.selected, (3, 4))

    def test_arrow_keys_move_the_profile_drawn_then_the_point(self):
        """A profile line drawn on the map (user's wish): the arrow keys move it, one grid point, the spectrum's point
        staying; the map clicked elsewhere: they move the spectrum's point again, the line staying."""
        main = self.main
        window = main.add_data_window(grid())
        w = window.widget()
        main.mdi.setActiveSubWindow(window)
        main.activateWindow()
        self.assertTrue(QtTest.QTest.qWaitForWindowActive(main))
        QtTest.QTest.mouseClick(w.map.viewport(), QtCore.Qt.MouseButton.LeftButton)  # (the map has the focus)
        w._on_map_clicked(2, 3)
        main.toggle_profile()
        y = (ROWS - 2 - 0.5) * 1e-9                                          # row 2 from the top (1 nm points)
        click_map(w.map, 0.5e-9, y)                                          # columns 0 to 4
        click_map(w.map, 4.5e-9, y)
        profile = main.profile_manager.profiles[-1]
        drawn = [p.x() for p in profile.points]
        self.assertIs(QtWidgets.QApplication.focusWidget(), w.map)           # (the keys at once)
        QtTest.QTest.keyClick(w.map, QtCore.Qt.Key.Key_Right)
        for x, before in zip((p.x() for p in profile.points), drawn):
            self.assertAlmostEqual(x, before + 1e-9, delta=1e-15)           # the line: one grid point
        self.assertEqual(w.selected, (2, 3))                                 # the spectrum's point stays
        main.toggle_profile()                                                # (ended)
        click_map(w.map, 5.5e-9, 0.5e-9)                                     # elsewhere: a spectrum there
        self.assertEqual(w.selected, (ROWS - 1, 5))
        QtTest.QTest.keyClick(w.map, QtCore.Qt.Key.Key_Left)
        self.assertEqual(w.selected, (ROWS - 1, 4))                          # the point moves again...
        self.assertAlmostEqual(profile.points[0].x(), drawn[0] + 1e-9, delta=1e-15)  # ...not the line

    def test_tools_of_a_grid(self):
        main = self.main
        window = main.add_data_window(grid())
        w = window.widget()
        APP.processEvents()
        main._update_process_actions()
        for action in main.grid_actions:
            self.assertTrue(action.isEnabled(), action.text())
            self.assertIn(action, [a for bar in main.image_rows.rows for a in bar.actions()])
        self.assertFalse(hasattr(main, "act_extract_image"))                  # (user's wish) no Extract image: the
        self.assertNotIn("Extract Image", [a.text().replace("&", "") for a in main.grid_menu.actions()])  # Create
        # window of the map (and of each map of the expanded mode) does it
        for key in ("plane", "zoom", "smooth", "flatten", "equalize"):        # the image tools asked for
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        self.assertFalse(main.process_actions["fit2"].isEnabled())
        self.assertTrue(main.act_palette.isEnabled())

        curves = main._grid_chosen(w, [(0, 0), (4, 5)], "points")             # Select points: right click
        self.assertIsInstance(curves.widget(), SpectrumWindow)
        self.assertEqual(len(curves.widget().shown_channels()), 2)            # every curve shown
        self.assertEqual(w.selection_points, [(0, 0), (4, 5)])                # marked on the map
        curves.close()
        APP.processEvents()
        APP.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.assertEqual(w.selection_points, [])                              # its window closed: cleared
        main.mdi.setActiveSubWindow(window)
        areas = main._grid_chosen(w, [[0, 2, 0, 3]], "areas")
        self.assertEqual(len(areas.widget().dataset.channels), 6)
        self.assertEqual(w.selection_regions, [[0, 2, 0, 3]])

        main.mdi.setActiveSubWindow(window)
        before = len(main.data_windows())
        w.map.create_button.clicked.emit(w.map.create_button)                 # the map's Create window
        self.assertEqual(len(main.data_windows()), before + 1)
        image = main.data_windows()[-1].widget()
        self.assertIs(type(image), ImageWindow)
        self.assertTrue(image.plot.robust)                                    # the map as shown on the grid
        np.testing.assert_allclose(image.plot.colorbar.levels(), w.map.colorbar.levels())
        main.mdi.setActiveSubWindow(window)
        smoothed = main.smooth_image().widget()                               # every map, in a new grid window
        self.assertIsInstance(smoothed, GridWindow)
        self.assertEqual(smoothed.history, ["smooth"])
        main.mdi.setActiveSubWindow(window)
        planed = main.global_plane().widget()                                 # (user's wish): every map's plane
        self.assertIsInstance(planed, GridWindow)
        self.assertEqual(planed.history, ["plane"])
        layer = planed.processed_map()
        rows, cols = np.indices(layer.shape)
        fit = np.linalg.lstsq(np.column_stack([np.ones(layer.size), rows.ravel(), cols.ravel()]), layer.ravel(),
                              rcond=None)[0]
        np.testing.assert_allclose(fit, 0.0, atol=1e-9 * float(np.ptp(w.processed_map()) or 1.0))  # (no plane left)
        main.mdi.setActiveSubWindow(window)
        zoomed = main._zoom_drawn(w, [], [(w.map, [1, 3, 2, 5])])[0].widget()  # Zoom: the spectra of the area
        self.assertIsInstance(zoomed, GridWindow)
        self.assertEqual(zoomed.dataset.shape, (2, 3, POINTS))

        main.mdi.setActiveSubWindow(window)
        before = window.geometry()
        main.toggle_expanded()
        self.assertTrue(w.is_expanded())
        self.assertGreaterEqual(window.width(), before.width())               # a larger window
        area = main.mdi.viewport().rect()                                     # (not the whole workspace)
        wanted = main.expanded_size(w)                                        # (the spectrum: one of the pictures)
        self.assertEqual(wanted, main.EXPANDED_SIZE)
        self.assertEqual(window.width(), max(min(wanted[0], area.width()), before.width()))
        self.assertEqual(window.height(), max(min(wanted[1], area.height()), before.height()))
        self.assertTrue(area.contains(window.geometry()) or window.width() > area.width())
        main.toggle_expanded()
        self.assertFalse(w.is_expanded())
        self.assertEqual(window.geometry(), before)                           # back to its size

    def accept(self, cls, fill):
        """Patch ``cls.exec``: ``fill(dialog)`` instead of the user, then OK."""
        original = cls.exec

        def exec_(dialog):
            fill(dialog)
            return QtWidgets.QDialog.DialogCode.Accepted

        cls.exec = exec_
        self.addCleanup(setattr, cls, "exec", original)

    def keep_settings(self, *keys: str) -> None:
        """The settings ``keys`` back as they were after the test (the tools' windows remember the last choices: the
        other tests' windows must not open with this one's)."""
        settings = self.main.settings
        before = {key: settings.value(key) for key in keys}

        def restore():
            for key, value in before.items():
                settings.remove(key) if value is None else settings.setValue(key, value)

        self.addCleanup(restore)

    def test_derivative_filters_mirror_and_extremes_of_a_grid(self):
        """Image tool bar ▸ Derivative, Derivative advanced, Nonlinear filters, Mirror (horizontal, vertical) and Find
        Maximum and Minimum on the maps of a grid spectroscopy (user's wish)."""
        main = self.main
        self.keep_settings(*(f"image/derivative_{key}" for key in ("interval", "percent", "points", "model",
                                                                    "direction")), "image/rank_filter", "image/rank_size")
        window = main.add_data_window(grid())
        w = window.widget()
        APP.processEvents()
        main._update_process_actions()
        for key in ("derivative", "derivative_advanced", "rank_filter", "mirror_horizontal", "mirror_vertical",
                    "extremes"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        self.assertTrue(main.derivative_button.isEnabled() and main.mirror_button.isEnabled())  # (their buttons)
        spectrum = np.array(w.cube()[2, 3, :])

        main.apply_process("derivative")                                    # every map
        self.assertEqual(w.history, ["derivative"])
        main._update_process_actions()
        self.assertTrue(main.act_undo_process.isEnabled())
        main.undo_process()
        self.assertEqual(w.history, [])
        self.accept(main_module.DerivativeAdvancedDialog, lambda d: (d.radio_auto.setChecked(True),
                                                                     d.model_radios["linear"].setChecked(True),
                                                                     d.direction_radios["y"].setChecked(True)))
        main.derivative_advanced_dialog()
        self.assertEqual(w.history[-1]["direction"], "y")
        w.set_history([])
        self.accept(main_module.NonlinearFilterDialog,                      # Apply: every map (Undo: Ctrl+Z)
                    lambda d: (d.combo_filter.setCurrentIndex(d.combo_filter.findData("median")),
                               d.combo_size.setCurrentIndex(d.combo_size.findData(3))))
        main.rank_filter_dialog()
        self.assertEqual(w.history, [{"step": "rank_filter", "filter": "median", "size": 3}])
        np.testing.assert_allclose(w.cube()[2, 3, :], spectrum)              # the spectra as they were
        w.set_history(["smooth"])

        main.mdi.setActiveSubWindow(window)
        mirrored = main.mirror_image("horizontal").widget()                 # a new grid: columns the other way
        self.assertIsInstance(mirrored, GridWindow)
        self.assertEqual(mirrored.dataset.name, "grid.3ds (horizontal mirror)")
        np.testing.assert_allclose(mirrored.dataset.channels[0].data, w.dataset.channels[0].data[:, ::-1])
        np.testing.assert_allclose(mirrored.dataset.topography.channels[0].data,
                                   w.dataset.topography.channels[0].data[:, ::-1])  # its topography too
        self.assertEqual(mirrored.history, ["smooth"])                       # the maps processed as here
        np.testing.assert_allclose(mirrored.processed_map(), w.processed_map()[:, ::-1])
        self.assertEqual(mirrored.dataset.info["Mirror"], "horizontal mirror (left ↔ right)")
        self.assertIn("horizontal mirror", mirrored.dataset.channels[0].meta["Processing"])
        main.mdi.setActiveSubWindow(window)
        mirrored = main.mirror_image("vertical").widget()                   # rows the other way
        np.testing.assert_allclose(mirrored.dataset.channels[0].data, w.dataset.channels[0].data[::-1])
        w.set_history([])

        main.mdi.setActiveSubWindow(window)
        main.toggle_extremes()                                              # Find Maximum and Minimum on the map
        self.assertIs(main._extremes[0], w)
        self.assertTrue(main._mouse_tool_on(w.map))
        k = w.slider.value()
        high, low = main._extremes_drawn(w, [0, ROWS, 0, COLS])
        self.assertAlmostEqual(high, (10.0 * (ROWS - 1) + COLS - 1 + 0.1 * k) * 1e-12)  # the map at that bias
        self.assertAlmostEqual(low, 0.1 * k * 1e-12)
        self.assertIn("Maximum 45.3 pA at (5.5 nm, 500 pm)", w.readout.text())  # bottom right (1 nm points)
        self.assertIn("Minimum 300 fA at (500 pm, 4.5 nm)", w.readout.text())   # top left
        self.assertEqual(len(main._extremes[2]), 6)                         # the area, ▲ ▼ and their values
        w.slider.setValue(0)                                                # another bias: found again on its map
        self.assertIn("Maximum 45 pA at (5.5 nm, 500 pm)", w.readout.text())
        self.assertEqual(len(main._extremes[2]), 6)
        main.toggle_extremes()
        self.assertIsNone(main._extremes)

    def test_selections_follow_their_curves_windows(self):
        main = self.main
        window = main.add_data_window(grid())
        w = window.widget()
        w.btn_topography.click()                                              # its topography in the workspace
        main.mdi.setActiveSubWindow(window)
        points = main._grid_chosen(w, [(0, 0), (4, 5)], "points")
        main.mdi.setActiveSubWindow(window)
        areas = main._grid_chosen(w, [[0, 2, 0, 3]], "areas")
        self.assertEqual(w.selection_points, [(0, 0), (4, 5)])                # the first selection is kept
        self.assertEqual(w.active_selection, id(areas))
        main.mdi.setActiveSubWindow(points)                                   # its curves window clicked: green
        self.assertEqual(w.active_selection, id(points))
        main.mdi.setActiveSubWindow(window)                                   # (stays green on the grid)
        self.assertEqual(w.active_selection, id(points))
        crosses = next(i for i in w._topography_items if isinstance(i, pg.ScatterPlotItem))
        area = next(i for i in w._topography_items if isinstance(i, QtWidgets.QGraphicsPolygonItem))
        self.assertEqual(crosses.opts["pen"].color(), GridWindow.ACTIVE_SELECTION_COLOUR)  # on the topography too
        self.assertEqual(area.pen().color(), GridWindow.SELECTION_COLOUR)
        x, y = crosses.getData()
        np.testing.assert_allclose([x[0], y[0]], [0.5e-9, 4.5e-9])            # the point [0, 0] on it
        np.testing.assert_allclose([(p.x(), p.y()) for p in area.polygon()],
                                   [(0, 3e-9), (3e-9, 3e-9), (3e-9, 5e-9), (0, 5e-9)])
        points.close()
        APP.processEvents()
        APP.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.assertEqual(w.selection_points, [])                              # its window closed: gone
        self.assertEqual(w.selection_regions, [[0, 2, 0, 3]])
        self.assertEqual(len(w._topography_items), 1)

    def test_topography_marker_and_replace(self):
        main = self.main
        window = main.add_data_window(grid())
        w = window.widget()
        other = main.add_data_window(topography("other.sxm", size=(12e-9, 10e-9), shape=(20, 24))).widget()
        main.mdi.setActiveSubWindow(window)
        w.btn_topography.click()                                              # the Topography button
        topo = w.topography_window
        self.assertIsInstance(topo, ImageWindow)
        self.assertTrue(topo.btn_replace.isVisibleTo(topo))
        w._on_map_clicked(0, 0)                                               # the marker follows the map
        x, y = w._topography_marker.getData()
        np.testing.assert_allclose([x[0], y[0]], [0.5e-9, 4.5e-9])
        w.btn_topography.click()
        self.assertIs(w.topography_window, topo)                              # once (to the front again)

        original = main_module.CurveSelectionDialog.exec

        def choose_other(dialog):  # instead of the user: the other image
            dialog.tile(dialog.windows.index(other)).setSelected(True)
            return QtWidgets.QDialog.DialogCode.Accepted

        main_module.CurveSelectionDialog.exec = choose_other
        try:
            self.assertTrue(main.replace_topography(w, topo))
        finally:
            main_module.CurveSelectionDialog.exec = original
        self.assertEqual(topo.dataset.name, "other.sxm")                       # shown in the topography window
        self.assertEqual(w.dataset.topography.name, "other.sxm")               # the grid's topography now
        x, y = w._topography_marker.getData()
        np.testing.assert_allclose([x[0], y[0]], [3.5e-9, 7e-9])               # the same place on the sample


if __name__ == "__main__":
    unittest.main()
