# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the image tools on the map of a line spectroscopy window: Smooth, Flatten and Equalize (the cuts follow
the processed map), Zoom, Redimension, Recalibrate, Rotate ±90° (the axes swap, the cuts swap places), 2D FFT and
Palette setting; and of Measure (the data point under the mouse) on its cuts."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core import serialize  # noqa: E402
from yispm.core.data import Axis, Channel, GridData, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_tools import (AxisRecalibration, CurveMeasurement, CurvePointer,  # noqa: E402
                                    contrast_colour)
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.gui.fft_window import fft_source  # noqa: E402
from yispm.gui.image_transforms import ImageRecalibrateDialog  # noqa: E402
from yispm.gui.line_window import LineWindow  # noqa: E402
from yispm.processing import geometry  # noqa: E402
from yispm.processing.grid import crop_line, mirror_line, redimension_line  # noqa: E402

SPECTRA, POINTS = 6, 9


def line(reverse_sweep: bool = False) -> GridData:
    """6 spectra 0.5 nm apart, 9 bias values from -1 V to 1 V: the signal is 10·spectrum + (bias index) pA (the
    file's sweep from 1 V down to -1 V with ``reverse_sweep``)."""
    positions = np.zeros((1, SPECTRA, 2))
    positions[0, :, 0] = np.arange(SPECTRA) * 0.5e-9
    data = (10.0 * np.arange(SPECTRA)[:, None] + np.arange(POINTS)[None, :]) * 1e-12
    bias = np.linspace(-1.0, 1.0, POINTS)
    if reverse_sweep:
        data, bias = data[:, ::-1], bias[::-1]
    return GridData(name="line.3ds", source_path=Path("line.3ds"), source_format="test",
                    channels=[Channel(name="LI Demod 1 X", unit="A", data=data[np.newaxis].copy()),
                              Channel(name="Current", unit="A", data=2 * data[np.newaxis])],
                    sweep=Axis(name="Bias", unit="V", values=bias), x_size=2.5e-9, positions=positions,
                    parameters=[Channel(name="Z", unit="m", data=np.arange(SPECTRA, dtype=float)[np.newaxis])])


def signal(spectrum, point):
    return (10.0 * np.asarray(spectrum) + np.asarray(point)) * 1e-12


class LineFunctionTests(unittest.TestCase):
    def test_crop_line(self):
        part = crop_line(line(), (1, 4), (2, 7))
        self.assertEqual(part.name, "line.3ds (zoom)")
        self.assertEqual(part.shape, (1, 3, 5))
        np.testing.assert_allclose(part.channels[0].data[0], signal(np.arange(1, 4)[:, None], np.arange(2, 7)))
        np.testing.assert_allclose(part.sweep.values, np.linspace(-1, 1, POINTS)[2:7])
        np.testing.assert_allclose(part.positions[0, :, 0], [0.5e-9, 1e-9, 1.5e-9])
        np.testing.assert_allclose(part.parameters[0].data, [[1, 2, 3]])
        self.assertAlmostEqual(part.x_size, 2.5e-9 * 3 / SPECTRA)
        self.assertIn("Zoom", part.info)
        with self.assertRaises(ValueError):
            crop_line(line(), (4, 4), (0, 2))

    def test_redimension_line(self):
        source = line()
        source.line_axis = Axis(name="Distance", unit="m", values=np.arange(SPECTRA) * 0.5e-9)
        bigger = redimension_line(source, 12, 17)
        self.assertEqual(bigger.name, "line.3ds (redimension)")
        self.assertEqual(bigger.shape, (1, 12, 17))
        np.testing.assert_allclose(bigger.sweep.values[[0, -1]], [-1.125 + 1.125 / 17, 1.125 - 1.125 / 17])
        self.assertEqual(bigger.positions.shape, (1, 12, 2))
        self.assertEqual(bigger.line_axis.values.shape, (12,))
        self.assertEqual(bigger.parameters[0].data.shape, (1, 12))
        smaller = redimension_line(source, 3, 3)                       # averaged: 2 spectra × 3 points each
        np.testing.assert_allclose(smaller.channels[0].data[0, 0, 0], signal(0.5, 1.0))
        with self.assertRaises(ValueError):
            redimension_line(source, 0, 3)

    def test_mirror_line(self):
        source = line()
        source.line_axis = Axis(name="Distance", unit="m", values=np.array([0.0, 0.5, 1.5, 2.0, 2.5, 3.5]) * 1e-9)
        along = mirror_line(source, "position")                        # the spectra in the other order
        np.testing.assert_allclose(along.channels[0].data[0], signal(np.arange(SPECTRA)[::-1, None],
                                                                     np.arange(POINTS)))
        np.testing.assert_allclose(along.positions[0, :, 0], np.arange(SPECTRA)[::-1] * 0.5e-9)  # (where measured)
        np.testing.assert_allclose(along.parameters[0].data, [np.arange(SPECTRA)[::-1]])
        np.testing.assert_allclose(along.line_axis.values, np.array([0.0, 1.0, 1.5, 2.0, 3.0, 3.5]) * 1e-9)
        np.testing.assert_allclose(along.sweep.values, source.sweep.values)
        across = mirror_line(source, "sweep")                          # each spectrum's points in the other order
        np.testing.assert_allclose(across.channels[0].data[0], signal(np.arange(SPECTRA)[:, None],
                                                                      np.arange(POINTS)[::-1]))
        np.testing.assert_allclose(across.sweep.values, source.sweep.values)
        np.testing.assert_allclose(across.positions, source.positions)
        with self.assertRaises(ValueError):
            mirror_line(source, "diagonal")

    def test_line_axis_is_serialized(self):
        source = crop_line(line(), (0, 2), (0, 3))
        source.line_axis = Axis(name="Distance", unit="m", values=np.array([1e-9, 2e-9]))
        copy, _extra = serialize.from_bytes(serialize.to_bytes(source))
        np.testing.assert_allclose(copy.line_axis.values, [1e-9, 2e-9])


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()

    def window(self, dataset=None, state: dict | None = None) -> LineWindow:
        window = create_data_window(dataset or line())
        window.resize(1100, 640)
        window.show()
        APP.processEvents()
        if state is not None:
            window.apply_view_state(state)
        self.windows.append(window)
        return window


class LineWindowTests(_Windows):
    def test_line_cuts_modes_and_multiple_cuts(self):
        """Line cuts as in gate windows: Spectrum cut, Profile cut, Both, Multiple … — both graphs in every mode (a
        kind not chosen: its graph empty), several cuts in a graph (right click on the map: one more, on a cut: it
        goes), a legend; kept with the window."""
        from yispm.gui.line_window import cut_colour
        w = self.window()
        self.assertEqual([w.combo_cuts.itemText(k) for k in range(w.combo_cuts.count())],
                         ["Off", "Spectrum cut", "Profile cut", "Both", "Multiple spectrum cuts",
                          "Multiple profile cuts", "Multiple (both)"])
        self.assertEqual(w.combo_cuts.currentText(), "Both")
        w.combo_cuts.setCurrentText("Profile cut")
        self.assertEqual(w.cut_mode, "sweep")
        self.assertTrue(w.spectrum.isVisibleTo(w) and w.profile.isVisibleTo(w))  # both graphs stay
        self.assertIsNone(w.spectrum_curve.getData()[0])                         # the spectrum's graph empty
        self.assertTrue(w.spectrum.getPlotItem().titleLabel.text.startswith("No cut"))
        self.assertFalse(w.cursor_pos.isVisible())
        self.assertTrue(w.cursor_sweep.isVisible())
        w.set_cut_mode("multi_pos")                                              # several spectra together
        self.assertEqual(w.cut_indices("pos"), [SPECTRA // 2, SPECTRA // 2 + 1])  # two at first
        self.assertFalse(w.map.plot.vb.menuEnabled())
        w.map.right_clicked.emit(0, 0)                                           # (unswapped: the first spectrum)
        self.assertEqual(w.cut_indices("pos")[-1], 0)
        self.assertFalse(w.add_cut("pos", 0))                                    # one per spectrum at most
        curves = w.spectrum.getPlotItem().listDataItems()
        self.assertEqual(len(curves), 3)
        for curve, index in zip(curves, w.cut_indices("pos")):
            np.testing.assert_allclose(curve.getData()[1], signal(index, np.arange(POINTS)))
        self.assertEqual(curves[2].name(), "Distance = 0 m")
        self.assertEqual(curves[1].opts["pen"].color(), cut_colour(1))
        self.assertEqual(len(w.spectrum.getPlotItem().legend.items), 3)
        self.assertTrue(w.spectrum.getPlotItem().titleLabel.text.startswith("At 3 values of Distance"))
        self.assertIsNone(w.profile_curve.getData()[0])                          # (profiles not chosen)
        text, title = w.data_text(w.spectrum)
        self.assertEqual(title, "3 spectrum cuts")
        self.assertEqual(text.splitlines()[0].count("LI Demod 1 X at Distance"), 3)
        self.assertTrue(w.remove_cut("pos", w.extra_cuts["pos"][0]))
        self.assertEqual(w.cut_indices("pos"), [SPECTRA // 2, 0])
        state = w.view_state()
        other = self.window(state=state)
        self.assertEqual((other.cut_mode, other.cut_indices("pos")), ("multi_pos", [SPECTRA // 2, 0]))
        w.set_cut_mode("both")                                                    # one cut a graph again
        self.assertEqual(len(w.spectrum.getPlotItem().listDataItems()), 1)
        self.assertTrue(w.map.plot.vb.menuEnabled())

    def test_create_window_of_each_cut(self):
        """Create window in each cut's graph, beside its grid lines button (shown with the mouse over the graph, left
        out of copies as that one): a curve window with the curve as plotted."""
        from yispm.gui import clipboard
        w = self.window()
        opened = []
        w.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        for plot, curve, x in ((w.spectrum, w.spectrum_curve, w.v), (w.profile, w.profile_curve, w.r)):
            self.assertFalse(hasattr(plot, "cut_box"))                     # (no row of tools above the graph)
            button = plot.create_button
            self.assertEqual(button.text, "Create window")
            self.assertIs(button.parentItem(), plot.getPlotItem())         # inside the graph...
            grid = plot.grid_button
            self.assertGreater(button.pos().x(), grid.pos().x() + grid.boundingRect().width())  # ...right of the grid
            self.assertAlmostEqual(button.pos().y() + button.boundingRect().height(),
                                   grid.pos().y() + grid.boundingRect().height(), delta=1.0)  # (bottoms aligned)
            item = plot.getPlotItem()
            self.assertFalse(button.isVisible())                           # with the mouse over the graph only
            item.mouseHovering = True
            item.updateButtons()
            self.assertTrue(button.isVisible())
            with clipboard.export_look(plot):
                self.assertFalse(button.isVisible())                       # not in copies
            item.mouseHovering = False
            item.updateButtons()
            button.clicked.emit(button)
            dataset, state = opened[-1]
            np.testing.assert_allclose(dataset.x.values, x)
            np.testing.assert_allclose(dataset.channels[0].data, curve.getData()[1])  # as plotted
            self.assertEqual(state["shown"], [True])
        self.assertEqual(opened[1][0].x.name, w.r_name)
        self.assertIn("profile at Bias", opened[1][0].name)

    def test_create_window_of_the_map_and_the_waterfall(self):
        """Create window on every plot of a line window (user's wish), shown with the mouse over it only: the map (in its
        corner, beside its "A" button) as an image window — the map as shown, its contrast —; the waterfall as a window
        of curves: its spectra unshifted, drawn there as a waterfall (each moved from the one before as here)."""
        from yispm.core.data import SpectrumData
        w = self.window()
        for plot, item in ((w.map, w.map.plot), (w.waterfall, w.waterfall.getPlotItem())):
            button = plot.create_button
            self.assertEqual(button.text, "Create window")
            self.assertFalse(button.isVisible())                           # with the mouse over the plot only
            item.mouseHovering = True
            item.updateButtons()
            self.assertTrue(button.isVisible())
            item.mouseHovering = False
            item.updateButtons()
            self.assertFalse(button.isVisible())
        self.assertGreater(w.map.create_button.pos().x(), w.map.plot.autoBtn.pos().x())  # right of the "A" button
        opened = []
        w.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        w.map.create_button.clicked.emit(w.map.create_button)
        image, state = opened[-1]
        self.assertIsInstance(image, ImageData)
        np.testing.assert_allclose(image.channels[0].data, w.map_data)      # the map as shown
        self.assertEqual(state["map"]["levels"], [float(v) for v in w.map.colorbar.levels()])
        w.spin_every.setValue(2)
        w.tabs.setCurrentWidget(w.waterfall_tab)
        w.waterfall.create_button.clicked.emit(w.waterfall.create_button)
        curves, state = opened[-1]
        self.assertIsInstance(curves, SpectrumData)
        shown = list(range(0, len(w.r), 2))                                 # one spectrum in every 2
        self.assertEqual(len(curves.channels), len(shown))
        for channel, k in zip(curves.channels, shown):
            np.testing.assert_allclose(channel.data, w.data[k])              # not shifted
        self.assertIn(w._cut_name("pos", 2), curves.channels[1].name)       # named after its place
        self.assertAlmostEqual(state["curve_styles"]["0"]["stack_y"], 2 * w._waterfall_offset())

    def test_narrow_window_with_the_line_cuts_off(self):
        """The window can be made narrower than its rows of controls (user's wish): they wrap onto more lines, in their
        order, none cut off; Line cuts off hides the cuts' own controls (averaging, Show cursors) — narrower still."""
        w = self.window()
        self.assertEqual(len(w.controls.lines(None)), 2)                    # two rows, as before
        self.assertLess(w.minimumSizeHint().width(), w.controls.sizeHint().width())
        both = w.minimumSizeHint().width()
        w.set_cut_mode("off")
        APP.processEvents()
        self.assertFalse(w.cut_controls.isVisibleTo(w) or w.check_cursors.isVisibleTo(w))
        self.assertFalse(w.cut_controls.isEnabled())
        self.assertLess(w.minimumSizeHint().width(), both)
        w.resize(w.minimumSizeHint().width(), 600)
        APP.processEvents()
        self.assertGreater(len(w.controls.lines(w.view.width())), 2)        # wrapped
        for control in w.view.findChildren(QtWidgets.QWidget):
            if control.isVisible() and isinstance(control, (QtWidgets.QComboBox, QtWidgets.QAbstractButton)):
                right = control.mapTo(w.view, QtCore.QPoint(control.width(), 0)).x()
                self.assertLessEqual(right, w.view.width() + 1, control)    # none cut off
        w.set_cut_mode("both")
        self.assertTrue(w.cut_controls.isVisibleTo(w) and w.check_cursors.isVisibleTo(w))

    def test_map_processing_and_the_cuts(self):
        w = self.window()
        self.assertIsInstance(w, LineWindow)
        self.assertEqual(w.map.data.shape, (POINTS, SPECTRA))              # rows: the bias, the highest on top
        self.assertAlmostEqual(w.map.data[0, 0], signal(0, POINTS - 1))
        w.apply_step("smooth")
        self.assertEqual(w.history, ["smooth"])
        np.testing.assert_allclose(w.data, w.map_data[::-1].T)             # the cuts and the waterfall: the map's
        _, spectrum = w.spectrum_curve.getData()
        np.testing.assert_allclose(spectrum, w.data[w.i_pos])
        self.assertEqual(w.processing_text(), "map smoothed (3 × 3)")
        w.apply_curve_step({"step": "invert_y"})
        self.assertTrue(w.undo_last())                                      # the last one first: the curves
        self.assertEqual((w.curve_steps, w.history), ([], ["smooth"]))
        self.assertTrue(w.undo_last())
        self.assertEqual(w.history, [])
        np.testing.assert_allclose(w.data, signal(np.arange(SPECTRA)[:, None], np.arange(POINTS)))
        w.apply_step({"step": "flatten_simple", "subtract": "offset", "direction": "rows"})
        np.testing.assert_allclose(np.nanmean(w.map_data, axis=1), 0.0, atol=1e-25)  # each profile's mean removed
        other = self.window()
        other.apply_view_state(w.view_state())                              # copied / saved with the window
        self.assertEqual(other.history, w.history)
        np.testing.assert_allclose(other.data, w.data)
        dataset, state = w.processed_dataset()                              # Save As ▸ SPM processed data
        self.assertEqual(dataset.channels[0].name, "LI Demod 1 X (map processed)")
        self.assertIn("map lines flattened", dataset.channels[0].meta["Processing"])
        self.assertEqual(state["map_processing"], [])

    def test_map_derivatives_in_axis_units(self):
        """Image tool bar ▸ Derivative / Derivative advanced on the map (user's wish): in the units of the axis they
        are taken along — the place along the line or the bias —, not per pixel; the cuts follow."""
        w = self.window()
        w.apply_step("derivative")                                          # along X: the place along the line
        np.testing.assert_allclose(w.data, 10e-12 / 0.5e-9)                 # 10 pA per spectrum, 0.5 nm apart
        self.assertEqual((w.label, w.unit), ("d(LI Demod 1 X)/d(Distance)", "A/m"))
        self.assertEqual(w.displayed_quantity(), (w.label, w.unit))
        self.assertEqual(w.map.labels["z"], (w.label, w.unit))
        _, spectrum = w.spectrum_curve.getData()
        np.testing.assert_allclose(spectrum, w.data[w.i_pos])               # the cuts follow
        self.assertEqual(w.processing_text(), "map derivative along distance")
        w.set_history([{"step": "derivative_advanced", "interval": "points", "value": 3, "model": "linear",
                        "direction": "y"}])                                 # along Y: the bias
        np.testing.assert_allclose(w.data, 1e-12 / 0.25)                    # 1 pA per bias point, 0.25 V apart
        self.assertEqual((w.label, w.unit), ("d(LI Demod 1 X)/d(Bias)", "S"))
        self.assertIn("map derivative advanced along bias (linear fit, interval 3 points)", w.processing_text())
        w.set_history([{"step": "rank_filter", "filter": "median", "size": 3}])  # Nonlinear filters
        self.assertEqual((w.label, w.unit), ("LI Demod 1 X", "A"))
        self.assertIn("map median filter", w.processing_text())
        w.set_history([])
        np.testing.assert_allclose(w.data, signal(np.arange(SPECTRA)[:, None], np.arange(POINTS)))

    def test_swapped_axes(self):
        w = self.window(state={"swapped": True})
        self.assertTrue(w.swapped)
        self.assertEqual(w.map.data.shape, (SPECTRA, POINTS))               # rows: the spectra, the last on top
        self.assertAlmostEqual(w.map.data[0, 0], signal(SPECTRA - 1, 0))
        self.assertEqual((w.map.labels["x"], w.map.labels["y"]), (("Bias", "V"), ("Distance", "m")))
        self.assertIs(w.cuts.widget(0), w.profile)                          # the cuts swap places
        self.assertEqual((w.cursor_pos.angle, w.cursor_sweep.angle), (0, 90))
        self.assertIn("axes swapped (Bias along X)", w.processing_label.text())
        w.map.clicked.emit(0, 2)                                            # top row: the last spectrum
        self.assertEqual((w.i_pos, w.i_sweep), (SPECTRA - 1, 2))
        w._arrow(1, 0)                                                      # right: the next bias
        self.assertEqual((w.i_pos, w.i_sweep), (SPECTRA - 1, 3))
        w._arrow(0, -1)                                                     # down: the spectrum before
        self.assertEqual((w.i_pos, w.i_sweep), (SPECTRA - 2, 3))
        _, profile = w.profile_curve.getData()
        np.testing.assert_allclose(profile, signal(np.arange(SPECTRA), 3))
        w.apply_step({"step": "flatten_simple", "subtract": "offset", "direction": "rows"})  # rows: the spectra now
        np.testing.assert_allclose(np.nanmean(w.data, axis=1), 0.0, atol=1e-25)
        self.assertIn("rows: Distance from high to low, columns: bias", w.data_text(w.map)[1])
        w.set_swapped(False)
        self.assertIs(w.cuts.widget(0), w.spectrum)
        self.assertEqual((w.cursor_pos.angle, w.cursor_sweep.angle), (90, 0))

    def test_square_data_points(self):
        def proportions(window) -> float:
            APP.processEvents()
            shown = window.map.shown_size()
            return shown.width() / shown.height()

        w = self.window()                                                   # 6 spectra of 9 points
        self.assertAlmostEqual(proportions(w), SPECTRA / POINTS, delta=0.02)  # not stretched over the panel
        w.resize(700, 640)                                                  # (at any window size)
        self.assertAlmostEqual(proportions(w), SPECTRA / POINTS, delta=0.02)
        square = self.window(*w.redimensioned(POINTS, POINTS))              # Redimension: 9 × 9, a square
        self.assertAlmostEqual(proportions(square), 1.0, delta=0.02)
        swapped = self.window(*w.turned(90))                                # axes swapped: 9 wide, 6 high
        self.assertAlmostEqual(proportions(swapped), POINTS / SPECTRA, delta=0.03)

    def test_sweep_stored_downwards(self):
        w = self.window(line(reverse_sweep=True))                            # shown ascending all the same
        np.testing.assert_allclose(w.data, signal(np.arange(SPECTRA)[:, None], np.arange(POINTS)))
        zoomed, _state = w.zoomed([0, 3, 0, 2])                              # the top 3 rows: the highest biases
        np.testing.assert_allclose(zoomed.sweep.values, [0.5, 0.75, 1.0])
        np.testing.assert_allclose(zoomed.channels[0].data[0, 1], signal(1, [6, 7, 8]))

    def test_new_lines_from_a_line(self):
        w = self.window()
        zoomed, state = w.zoomed([2, 6, 1, 4])                              # bias rows 2…5 from the top, spectra 1…3
        self.assertEqual(zoomed.name, "line.3ds (zoom)")
        self.assertEqual(zoomed.shape, (1, 3, 4))
        np.testing.assert_allclose(zoomed.line_axis.values, [0.5e-9, 1e-9, 1.5e-9])  # the places kept
        np.testing.assert_allclose(zoomed.sweep.values, [-0.25, 0.0, 0.25, 0.5])
        self.assertEqual(state["channel"], "LI Demod 1 X")
        self.assertNotIn("map", state)                                      # (its own frame and colour range)
        part = self.window(zoomed, state)
        np.testing.assert_allclose(part.r, [0.5e-9, 1e-9, 1.5e-9])
        self.assertIn("Processed before:</b> zoom 3 spectra × 4 points", part.processing_label.text())

        w.apply_step("smooth")                                              # processed: the map as shown
        shown = np.array(w.data)
        resized, state = w.redimensioned(POINTS, 2 * SPECTRA)               # rows: bias points, columns: spectra
        self.assertEqual(resized.shape, (1, 2 * SPECTRA, POINTS))
        self.assertEqual(resized.channels[0].name, "LI Demod 1 X (map processed)")
        self.assertEqual(state["channel"], resized.channels[0].name)
        np.testing.assert_allclose(resized.channels[0].data[0], geometry.redimension(shown, 2 * SPECTRA, POINTS))

        turned, state = w.turned(90)
        self.assertEqual(turned.name, "line.3ds (rotated +90°)")
        self.assertTrue(state["swapped"])
        rotated = self.window(turned, state)
        np.testing.assert_allclose(rotated.data, shown)                     # the same values, the axes swapped
        np.testing.assert_allclose(rotated.map.data, shown[::-1])
        back = self.window(*w.turned(-90))
        self.assertTrue(back.swapped)
        twice = self.window(*rotated.turned(90))
        self.assertFalse(twice.swapped)

    def test_recalibrate(self):
        w = self.window()
        x_cal = AxisRecalibration(factor=2.0, offset=1.0, source_unit="nm", unit="nm")     # the distance
        y_cal = AxisRecalibration(factor=1.0, offset=0.0, source_unit="V", unit="mV")      # V read as mV
        z_cal = AxisRecalibration(factor=3.0, offset=0.0, source_unit="pA", unit="pA")
        dataset, state = w.recalibrated(x_cal, y_cal, z_cal)
        self.assertEqual(dataset.name, "line.3ds (recalibrated)")
        np.testing.assert_allclose(dataset.line_axis.values, (2 * np.arange(SPECTRA) * 0.5 + 1) * 1e-9)
        np.testing.assert_allclose(dataset.sweep.values, np.linspace(-1, 1, POINTS) * 1e-3)
        shown = next(c for c in dataset.channels if c.name == state["channel"])
        np.testing.assert_allclose(shown.data[0], 3 * signal(np.arange(SPECTRA)[:, None], np.arange(POINTS)))
        current = next(c for c in dataset.channels if c.name == "Current")
        np.testing.assert_allclose(current.data[0], 2 * signal(np.arange(SPECTRA)[:, None], np.arange(POINTS)))
        self.assertIn("recalibrated: X × 2 + 1 (nm)", shown.meta["Processing"])
        mirrored, _state = w.recalibrated(AxisRecalibration(-1.0, 0.0, "nm", "nm"), AxisRecalibration(),
                                          AxisRecalibration())
        np.testing.assert_allclose(mirrored.line_axis.values, -np.arange(SPECTRA)[::-1] * 0.5e-9)  # increasing
        np.testing.assert_allclose(mirrored.channels[0].data[0, 0], signal(SPECTRA - 1, np.arange(POINTS)))
        np.testing.assert_allclose(mirrored.parameters[0].data, [np.arange(SPECTRA)[::-1]])
        dialog = ImageRecalibrateDialog(w)                                  # the map's axes and the signal
        self.assertEqual((dialog.page_x.source_unit, dialog.page_y.source_unit, dialog.page_z.source_unit),
                         ("nm", "V", "pA"))
        dialog.deleteLater()

    def test_map_as_an_image_and_its_fft(self):
        w = self.window()
        image, state = w.map_dataset()
        self.assertIs(type(image), ImageData)
        self.assertEqual([a.name for a in image.axes], ["Distance", "Bias"])
        np.testing.assert_allclose(image.channels[0].data, w.map.data)
        source = fft_source(w)
        self.assertEqual(source.units, ("Å", "V"))                          # lengths as on images
        np.testing.assert_allclose(source.step, (0.25, 5.0))                 # (along Y, along X)
        self.assertEqual(source.quantity, ("LI Demod 1 X", "A"))

    def test_measure_on_the_cuts(self):
        w = self.window()
        pointer = CurvePointer(w)
        self.assertIs(w.measurement, pointer)
        box = w.spectrum.getPlotItem().vb
        x, y = w.spectrum_curve.getData()
        pointer._moved(w.spectrum, box.mapViewToScene(QtCore.QPointF(x[2], y[2])))
        self.assertEqual(pointer._point, (0, 2))
        self.assertIn("Bias = -500 mV", w.readout.text())
        self.assertIn("(point 3 of 9)", w.readout.text())
        w._on_hover(None)                                                   # the map's read-out waits
        self.assertIn("Measure:", w.readout.text())
        pointer.fixed = True
        w.select(i_pos=0)                                                   # the cut drawn again: the same point
        self.assertEqual(pointer._point, (0, 2))
        self.assertIn(f"= {signal(0, 2) * 1e12:g} pA", w.readout.text())
        pointer.remove()
        self.assertIsNone(w.measurement)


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

    def test_image_tools_of_a_line(self):
        main = self.main
        window = main.add_data_window(line())
        w = window.widget()
        APP.processEvents()
        main._update_process_actions()
        for key in ("plane", "zoom", "smooth", "flatten", "equalize", "fft2d", "rotate_90", "rotate_-90",
                    "image_redimension", "image_recalibrate", "profile"):   # the image tools asked for
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        for key in ("fit2", "rotate_180", "rotate_angle", "multiple_zoom", "multiple_profile"):
            self.assertFalse(main.process_actions[key].isEnabled(), key)
        self.assertTrue(main.act_palette.isEnabled())
        self.assertTrue(main.image_toolbar.isVisible())                     # the map first

        smoothed = main.smooth_image().widget()                             # its map smoothed, in a new window
        self.assertIsInstance(smoothed, LineWindow)
        self.assertEqual(smoothed.history, ["smooth"])
        main.mdi.setActiveSubWindow(window)
        planed = main.global_plane().widget()                               # (user's wish): the map's plane
        self.assertIsInstance(planed, LineWindow)
        self.assertEqual(planed.history, ["plane"])
        rows, cols = np.indices(planed.map_data.shape)
        fit = np.linalg.lstsq(np.column_stack([np.ones(rows.size), rows.ravel(), cols.ravel()]),
                              planed.map_data.ravel(), rcond=None)[0]
        np.testing.assert_allclose(fit, 0.0, atol=1e-9 * float(np.ptp(w.map_data) or 1.0))  # (no plane left)
        main.mdi.setActiveSubWindow(window)
        zoomed = main._zoom_drawn(w, [], [(w.map, [0, 4, 2, 5])])[0].widget()  # Zoom: the spectra of the area
        self.assertIsInstance(zoomed, LineWindow)
        self.assertEqual(zoomed.dataset.shape, (1, 3, 4))

        main.mdi.setActiveSubWindow(window)
        rotated = main.rotate_image(90).widget()                             # the axes swap, in a new window
        self.assertTrue(rotated.swapped)
        self.assertEqual(rotated.dataset.name, "line.3ds (rotated +90°)")
        main.mdi.setActiveSubWindow(window)
        shown = []
        original = main_module.QtWidgets.QMessageBox.information
        main_module.QtWidgets.QMessageBox.information = lambda *args: shown.append(args[-1])
        try:
            self.assertIsNone(main.rotate_image(180))                        # a quarter turn only
        finally:
            main_module.QtWidgets.QMessageBox.information = original
        self.assertIn("+90° or −90° only", shown[0])

        main.mdi.setActiveSubWindow(window)
        self.accept(main_module.RedimensionImageDialog, lambda d: (d.radios["disabled"].setChecked(True),
                                                                   d.spin_rows.setValue(5), d.spin_cols.setValue(3)))
        resized = main.redimension_image_dialog().widget()
        self.assertEqual(resized.dataset.shape, (1, 3, 5))                   # 3 spectra of 5 points

        main.mdi.setActiveSubWindow(window)

        def double_z(dialog):
            dialog.tabs.setCurrentIndex(2)
            dialog.page_z.edit_factor.setText("2")
            dialog.page_z.edit_factor.editingFinished.emit()

        self.accept(main_module.ImageRecalibrateDialog, double_z)
        recalibrated = main.recalibrate_image_dialog().widget()
        np.testing.assert_allclose(recalibrated.data, 2 * w.data)

        main.mdi.setActiveSubWindow(window)
        dialog = main.fft_dialog()                                           # the map as shown
        self.assertIsNotNone(dialog)
        self.assertEqual(dialog.source.data.shape, (POINTS, SPECTRA))
        filtered = dialog.source.dataset
        self.assertEqual([a.unit for a in filtered.axes], ["m", "V"])
        dialog.close()

        main.mdi.setActiveSubWindow(window)
        self.accept(main_module.FlattenDialog, lambda d: None)               # OK: the step on this map
        main.flatten_dialog()
        self.accept(main_module.EqualizeDialog, lambda d: None)
        main.equalize_dialog()
        self.assertEqual(len(w.history), 2)
        self.assertRegex(w.processing_text(), r"^map (lines flattened|flatten plus)")  # (the tab chosen last)
        self.assertIn("→ map equalized", w.processing_text())
        np.testing.assert_allclose(w.data, w.map_data[::-1].T)
        w.set_history([])
        w.apply_step("equalize")
        main._update_process_actions()
        self.assertTrue(main.act_undo_process.isEnabled())
        main.undo_process()
        self.assertEqual(w.history, [])
        w.apply_step("smooth")
        main.restore_original_data()
        self.assertEqual(w.history, [])

    def test_derivative_filters_mirror_and_extremes_of_a_line(self):
        """Image tool bar ▸ Derivative, Derivative advanced, Nonlinear filters, Mirror (horizontal, vertical) and Find
        Maximum and Minimum on the map of a line spectroscopy (user's wish)."""
        main = self.main
        self.keep_settings(*(f"image/derivative_{key}" for key in ("interval", "percent", "points", "model",
                                                                    "direction")), "image/rank_filter", "image/rank_size")
        window = main.add_data_window(line())
        w = window.widget()
        APP.processEvents()
        main._update_process_actions()
        for key in ("derivative", "derivative_advanced", "rank_filter", "mirror_horizontal", "mirror_vertical",
                    "extremes"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        self.assertTrue(main.derivative_button.isEnabled() and main.mirror_button.isEnabled())  # (their buttons)

        main.apply_process("derivative")                                    # Derivative: on the map, in A/m
        self.assertEqual(w.history, ["derivative"])
        self.assertEqual(w.unit, "A/m")
        main.undo_process()
        self.assertEqual(w.history, [])
        directions = []

        def along_bias(dialog):
            directions.extend(radio.text() for radio in dialog.direction_radios.values())
            dialog.radio_auto.setChecked(True)
            dialog.model_radios["linear"].setChecked(True)
            dialog.direction_radios["y"].setChecked(True)

        self.accept(main_module.DerivativeAdvancedDialog, along_bias)
        main.derivative_advanced_dialog()
        self.assertEqual(directions, ["X: Distance", "Y: Bias"])             # the map's quantities
        self.assertEqual(w.history[-1]["direction"], "y")
        self.assertEqual((w.label, w.unit), ("d(LI Demod 1 X)/d(Bias)", "S"))
        w.set_history([])
        self.accept(main_module.NonlinearFilterDialog,                      # Apply: on this map (Undo: Ctrl+Z)
                    lambda d: (d.combo_filter.setCurrentIndex(d.combo_filter.findData("median")),
                               d.combo_size.setCurrentIndex(d.combo_size.findData(3))))
        main.rank_filter_dialog()
        self.assertEqual(w.history, [{"step": "rank_filter", "filter": "median", "size": 3}])
        w.set_history([])

        main.mdi.setActiveSubWindow(window)
        mirrored = main.mirror_image("horizontal").widget()                 # the spectra in the other order
        self.assertIsInstance(mirrored, LineWindow)
        self.assertEqual(mirrored.dataset.name, "line.3ds (horizontal mirror)")
        np.testing.assert_allclose(mirrored.data, signal(np.arange(SPECTRA)[::-1, None], np.arange(POINTS)))
        np.testing.assert_allclose(mirrored.r, w.r)                         # the axes keep their values
        np.testing.assert_allclose(mirrored.dataset.positions[0, :, 0], np.arange(SPECTRA)[::-1] * 0.5e-9)
        self.assertIn("horizontal mirror (left ↔ right)", mirrored.processing_label.text())
        main.mdi.setActiveSubWindow(window)
        mirrored = main.mirror_image("vertical").widget()                   # each spectrum upside down
        np.testing.assert_allclose(mirrored.data, signal(np.arange(SPECTRA)[:, None], np.arange(POINTS)[::-1]))
        np.testing.assert_allclose(mirrored.v, w.v)
        main.mdi.setActiveSubWindow(window)
        w.apply_step("smooth")
        smoothed = np.array(w.data)
        turned = main.rotate_image(90).widget()                             # axes swapped: horizontal is the bias
        main.mdi.setActiveSubWindow(turned.parentWidget())
        mirrored = main.mirror_image("horizontal").widget()
        self.assertTrue(mirrored.swapped)
        np.testing.assert_allclose(mirrored.data, smoothed[:, ::-1])        # as displayed: the map's processing in
        w.set_history([])

        main.mdi.setActiveSubWindow(window)
        main.toggle_extremes()                                              # Find Maximum and Minimum on the map
        self.assertIs(main._extremes[0], w)
        self.assertTrue(main._mouse_tool_on(w.map))
        high, low = main._extremes_drawn(w, [0, POINTS, 0, SPECTRA])
        self.assertAlmostEqual(high, signal(SPECTRA - 1, POINTS - 1))
        self.assertAlmostEqual(low, signal(0, 0))
        self.assertIn("at (2.5 nm, 1 V)", w.readout.text())                 # where: its Distance and Bias
        self.assertIn("at (0 m, -1 V)", w.readout.text().replace("−", "-"))
        main.toggle_extremes()
        self.assertIsNone(main._extremes)

    def test_profile_on_the_map(self):
        """Image tool bar ▸ Profile on the map of a line spectroscopy (user's wish): a horizontal line gives the signal
        along the line at that bias, a vertical one the spectrum at that place — each against its own quantity —, an
        oblique one is against the distance in pixels (X and Y in other units); the profiles follow the map."""
        main = self.main
        window = main.add_data_window(line())
        w = window.widget()
        main.mdi.setActiveSubWindow(window)
        APP.processEvents()
        main.toggle_profile()
        widget, selection, _kind = main._profile
        self.assertIs(widget, w)
        manager = main.profile_manager
        selection.click(QtCore.QPointF(0.0, 0.0))                           # along the line at 0 V (bias index 4)
        selection.click(QtCore.QPointF(2.5e-9, 0.0))
        along = manager.profiles[-1]
        self.assertIs(along.image, w)
        self.assertIs(along.line.light.getViewBox(), w.map.plot.vb)         # its line on the map
        data = along.dataset()
        self.assertEqual(data.name, "Profile 1 from line.3ds")
        self.assertEqual(data.x.name, "Distance")
        np.testing.assert_allclose(data.x.values, np.arange(SPECTRA) * 0.5e-9, atol=1e-21)
        np.testing.assert_allclose(data.channels[0].data, signal(np.arange(SPECTRA), 4), rtol=1e-9)
        self.assertEqual(data.info["Profile of"], "line.3ds: LI Demod 1 X")
        selection.click(QtCore.QPointF(1.0e-9, -1.0))                       # across, at spectrum 2: its spectrum
        selection.click(QtCore.QPointF(1.0e-9, 1.0))
        across = manager.profiles[-1].dataset()
        self.assertEqual((across.x.name, across.x.unit), ("Bias", "V"))
        np.testing.assert_allclose(across.x.values, np.linspace(-1.0, 1.0, POINTS))
        np.testing.assert_allclose(across.channels[0].data, signal(2, np.arange(POINTS)), rtol=1e-9)
        selection.click(QtCore.QPointF(0.0, -1.0))                          # oblique: Distance and Bias
        selection.click(QtCore.QPointF(2.5e-9, 1.0))
        self.assertEqual(manager.profiles[-1].dataset().x.unit, "px")
        w.combo_channel.setCurrentText("Current")                           # another signal: the profiles follow
        np.testing.assert_allclose(along.dataset().channels[0].data, 2 * signal(np.arange(SPECTRA), 4), rtol=1e-9)
        main.toggle_profile()
        self.assertIsNone(main._profile)

    def test_measure_tools(self):
        main = self.main
        window = main.add_data_window(line())
        w = window.widget()
        APP.processEvents()
        w._clicked_plot = w.spectrum                                         # the spectrum cut clicked
        main._update_tool_context()
        self.assertTrue(main.curve_toolbar.isVisible())
        self.assertIn(main.act_point_measure, main.curve_toolbar.actions())
        self.assertFalse(main.act_point_measure.icon().isNull())
        self.assertEqual(main.act_point_measure.iconText(), "Measure")
        main.act_point_measure.trigger()
        self.assertIsInstance(w.measurement, CurvePointer)
        self.assertTrue(main.act_point_measure.isChecked() and not main.act_measure.isChecked())
        main.act_measure.trigger()                                           # one or the other
        self.assertIsInstance(w.measurement, CurveMeasurement)
        self.assertTrue(main.act_measure.isChecked() and not main.act_point_measure.isChecked())
        cut = w.spectrum_curve.opts["pen"].color()                           # the cut: blue
        crosses = w.measurement.points.opts["pen"].color()                   # the crosses: standing out on it
        self.assertEqual(crosses, contrast_colour(cut))
        self.assertGreater(abs(crosses.hsvHueF() - cut.hsvHueF()), 0.4)
        main.act_point_measure.trigger()
        self.assertIsInstance(w.measurement, CurvePointer)
        main.act_point_measure.trigger()
        self.assertIsNone(w.measurement)


if __name__ == "__main__":
    unittest.main()
