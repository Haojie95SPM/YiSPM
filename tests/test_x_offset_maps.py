# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Bias auto offset correction in the windows of spectra on one sweep — line, gate and grid
spectroscopies: one bias offset for every spectrum, where the median current of the spectra crosses zero (forward and
backward: their mean); the map, the cuts, the normalisations and what is made of the window against the corrected
bias, never shifted twice."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
import warnings
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_tools import average_spectrum  # noqa: E402
from yispm.gui.data_windows import X_OFFSET_META, GridWindow, SpectrumWindow  # noqa: E402
from yispm.gui.gate_window import GateWindow  # noqa: E402
from yispm.gui.line_window import LineWindow  # noqa: E402
from yispm.gui.qpi_window import DispersionWindow, QPIWindow  # noqa: E402
from yispm.processing import bias_offset, current_zero, median_spectrum, median_zero  # noqa: E402
from yispm.processing.spectra import MEDIAN_SPECTRA, current_zeros, spread_spectra  # noqa: E402
from yispm.processing.gate import GATE_FORMAT  # noqa: E402

BIAS = np.linspace(-0.02, 0.02, 401)  # ±20 mV
ZERO = 1e-3                           # the bias offset: every current crosses zero there (forward and backward: mean)
SHIFT = 0.5e-3                        # the sweep's capacitive current: forward +, backward − (cancelled by the mean)
SPECTRA = 9


def current(zero: float, amplitude: float = 1e-10) -> np.ndarray:
    return amplitude * np.tanh((BIAS - zero) / 5e-3)


def spectra(direction: str, outlier: bool = True) -> np.ndarray:
    """(SPECTRA, points): currents of other amplitudes (a gate, a place along the line) crossing zero at the bias
    offset, the last one a tip change — saturated, far from zero — with ``outlier``."""
    zero = ZERO + (SHIFT if direction == "forward" else -SHIFT)
    rows = [current(zero, 1e-10 * (1 + k)) for k in range(SPECTRA)]
    if outlier:
        rows[-1] = np.full(BIAS.size, 1e-8)
    return np.array(rows)


def channels(shape: tuple[int, ...], with_current: bool = True, crossing: bool = True) -> list[Channel]:
    """dI/dV and current, forward and backward, as ``shape`` (..., points)."""
    out = []
    for direction in ("forward", "backward"):
        currents = spectra(direction)
        if not crossing:
            currents = np.abs(currents) + 1e-12
        out.append(Channel(name="LI Demod 1 X", unit="A", data=np.gradient(currents, axis=-1).reshape(shape),
                           direction=direction))
        if with_current:
            out.append(Channel(name="Current", unit="A", data=currents.reshape(shape), direction=direction))
    return out


def line(with_current: bool = True, unit: str = "V", crossing: bool = True) -> GridData:
    return GridData(name="line.3ds", source_path=Path("line.3ds"), source_format="test",
                    channels=channels((1, SPECTRA, BIAS.size), with_current, crossing),
                    sweep=Axis(name="Bias calc", unit=unit, values=BIAS.copy()))


def gate() -> GridData:
    gates = np.linspace(-40.0, 40.0, SPECTRA)
    return GridData(name="gate.dat", source_path=Path("gate.dat"), source_format=GATE_FORMAT,
                    channels=channels((1, SPECTRA, BIAS.size)), sweep=Axis(name="Bias calc", unit="V",
                                                                           values=BIAS.copy()),
                    line_axis=Axis(name="Gate", unit="V", values=gates[::-1].copy()))  # (files in falling gate)


def grid() -> GridData:
    return GridData(name="grid.3ds", source_path=Path("grid.3ds"), source_format="test",
                    channels=channels((3, 3, BIAS.size)), sweep=Axis(name="Bias calc", unit="V", values=BIAS.copy()),
                    x_size=3e-9, y_size=3e-9)


# ----------------------------------------------------------------------------------- processing
class MedianZeroTests(unittest.TestCase):
    def test_each_zero_as_a_single_spectrum_s(self):
        """All at once, the zero :func:`current_zero` finds for each spectrum: noisy, gapped, missing points."""
        rng = np.random.default_rng(1)
        gap = np.where(abs(BIAS - 1e-3) < 3e-3, 0.0, 1e-10 * np.sign(BIAS - 1e-3) * (abs(BIAS - 1e-3) - 3e-3))
        rows = [current(z, a) + rng.normal(0, 3e-13, BIAS.size) for z, a in zip(rng.uniform(-5e-3, 5e-3, 40),
                                                                                  rng.uniform(1e-11, 1e-9, 40))]
        rows += [gap, np.abs(current(0.0)) + 1e-12, np.zeros(BIAS.size), current(2e-3)[::-1]]
        stopped = current(-1e-3).copy()
        stopped[300:] = np.nan                                         # (a spectrum stopped early)
        stack = np.array(rows + [stopped])
        expected = [current_zero(BIAS, row) for row in stack]
        np.testing.assert_allclose(current_zeros(BIAS, stack), expected, rtol=0, atol=1e-15, equal_nan=True)
        np.testing.assert_allclose(current_zeros(BIAS[::-1], stack[:, ::-1]), expected, atol=1e-15, equal_nan=True)

    def test_the_median_of_the_zeros(self):
        zeros = np.array([0.2, 0.5, 1.0, 1.4, 3.0]) * 1e-3
        self.assertAlmostEqual(median_zero(BIAS, np.array([current(z) for z in zeros])), 1.0e-3, delta=1e-7)
        self.assertTrue(math.isnan(median_zero(BIAS, np.abs(spectra("forward")) + 1e-12)))  # none crosses zero

    def test_a_tip_change_does_not_move_it(self):
        currents = spectra("forward")                                  # the last spectrum saturated
        self.assertAlmostEqual(median_zero(BIAS, currents), ZERO + SHIFT, delta=1e-7)
        self.assertTrue(math.isnan(current_zero(BIAS, currents.mean(axis=0))))  # (their mean: no zero at all)

    def test_spectra_of_other_amplitudes(self):
        """Other conductances along the line, at other gates, and a tip change: the zero of their median current is a
        part of a bias step off (the spectra swap places at it, and the current is smoothed) — not the median of their
        zeros."""
        currents = spectra("forward")
        self.assertAlmostEqual(median_zero(BIAS, currents), ZERO + SHIFT, delta=1e-7)
        step = BIAS[1] - BIAS[0]
        self.assertGreater(abs(current_zero(BIAS, median_spectrum(currents)) - (ZERO + SHIFT)), 0.05 * step)

    def test_bias_offset_of_lines_and_grids(self):
        """The spectra of each direction: the median of their zeros; forward and backward: their mean."""
        line_offset = bias_offset([(BIAS, spectra(d)) for d in ("forward", "backward")])
        self.assertAlmostEqual(line_offset, ZERO, delta=1e-7)
        cubes = [(BIAS, spectra(d).reshape(3, 3, BIAS.size)) for d in ("forward", "backward")]
        self.assertAlmostEqual(bias_offset(cubes), ZERO, delta=1e-7)
        amplifier = 2e-11                                              # (an offset of the current amplifier)
        shifted = [(BIAS, spectra(d) + amplifier) for d in ("forward", "backward")]
        self.assertAlmostEqual(bias_offset(shifted, amplifier), ZERO, delta=1e-7)
        with self.assertRaisesRegex(ValueError, "does not cross zero"):
            bias_offset([(BIAS, np.abs(spectra("forward")) + 1e-12)])

    def test_large_grids_and_missing_points(self):
        many = np.tile(spectra("forward", outlier=False), (600, 1))    # 5400 spectra: 2048 of them, spread
        self.assertEqual(len(spread_spectra(many)), MEDIAN_SPECTRA)
        self.assertAlmostEqual(median_zero(BIAS, many), ZERO + SHIFT, delta=1e-7)
        cube = spectra("backward").reshape(3, 3, BIAS.size).copy()
        cube[..., :3] = np.nan                                         # (sweep points no spectrum has)
        cube[0, 0, :] = np.nan                                         # (a spectrum not measured)
        with warnings.catch_warnings():
            warnings.simplefilter("error")                             # no numpy warnings
            values = median_spectrum(cube)
            zero = median_zero(BIAS, cube)
        self.assertTrue(np.isnan(values[:3]).all() and np.isfinite(values[3:]).all())
        self.assertAlmostEqual(zero, ZERO - SHIFT, delta=1e-7)


# ----------------------------------------------------------------------------------- the windows
class WindowCase(unittest.TestCase):
    def open(self, window_class, dataset):
        window = window_class(dataset)
        window.show()
        APP.processEvents()
        self.addCleanup(window.close)
        return window


class LineWindowTests(WindowCase):
    def test_offered_before_the_lock_in_calibration(self):
        window = self.open(LineWindow, line())
        check = window.x_offset_check
        self.assertEqual(check.text(), "Bias auto offset")
        self.assertTrue(check.isVisibleTo(window) and check.isEnabled())
        self.assertFalse(check.isChecked())                            # off at first
        self.assertEqual(check.toolTip(), window._x_offset_tip())       # what it does, no more (user's wish)
        self.assertTrue(check.toolTip().startswith("Bias auto offset correction: "))
        bar = window.view.layout().itemAt(0).layout()
        self.assertLess(bar.indexOf(check), bar.indexOf(window.lockin.check))
        for dataset in (line(with_current=False), line(unit="m")):      # no current; not against a voltage
            other = self.open(LineWindow, dataset)
            self.assertFalse(other.x_offset_offered())
            self.assertFalse(other.x_offset_check.isVisibleTo(other))
            self.assertEqual(other.x_offset(), 0.0)
        never = self.open(LineWindow, line(crossing=False))             # the current never crosses zero
        self.assertTrue(never.x_offset_check.isVisibleTo(never))
        self.assertFalse(never.x_offset_check.isEnabled())
        self.assertIn("does not cross zero", never.x_offset_check.toolTip())
        never.apply_view_state({"x_offset": True})                      # (a saved state: not applied)
        self.assertFalse(never.x_offset_check.isChecked())

    def test_the_map_and_the_cuts_against_the_corrected_bias(self):
        window = self.open(LineWindow, line())
        window.select(i_pos=3, i_sweep=250)
        window.x_offset_check.setChecked(True)
        self.assertAlmostEqual(window.x_offset(), ZERO, delta=1e-7)     # the tip change left out (median)
        np.testing.assert_allclose(window.v, BIAS - window.x_offset())
        np.testing.assert_allclose(window.dataset.sweep.values, BIAS)   # the dataset itself untouched
        (x, x_name, _), (y, y_name, _) = window.map_axes()
        np.testing.assert_allclose(y, window.v)                         # the map's sweep axis
        np.testing.assert_allclose(window.spectrum_curve.getData()[0], window.v)  # the spectrum cut
        self.assertEqual((window.i_pos, window.i_sweep), (3, 250))      # the cuts on their data points
        self.assertAlmostEqual(window.cursor_sweep.value(), window.v[250])
        self.assertAlmostEqual(window.cursor_sweep.maxRange[0], window.v[0])
        np.testing.assert_allclose(window.norm.sweep, window.v)         # the normalisation point chosen on it
        self.assertIn("<b>Processing:</b> Bias auto offsetted by −1 mV", window.processing_label.text())
        self.assertEqual(window.processing_steps()[0], window.x_offset_text())
        window.x_offset_check.setChecked(False)                         # off: as recorded again
        np.testing.assert_allclose(window.v, BIAS)
        self.assertEqual(window.processing_steps(), [])

    def test_the_conductance_normalisation_of_the_corrected_bias(self):
        window = self.open(LineWindow, line())
        window.combo_channel.setCurrentText("Current")
        window.norm.combo.setCurrentIndex(window.norm.combo.findData("conductance"))   # I ÷ V
        window.x_offset_check.setChecked(True)
        data, _label, _unit = window.signal()
        measured = window._measured("Current")[0]
        with np.errstate(divide="ignore", invalid="ignore"):
            np.testing.assert_allclose(data, measured / window.v, equal_nan=True)

    def test_kept_by_the_display_settings(self):
        window = self.open(LineWindow, line())
        self.assertNotIn("x_offset", window.view_state())
        window.x_offset_check.setChecked(True)
        state = window.view_state()
        self.assertIs(state["x_offset"], True)
        again = self.open(LineWindow, line())
        again.apply_view_state(state)                                   # (copy / paste, duplicate, sessions)
        self.assertTrue(again.x_offset_check.isChecked())
        np.testing.assert_allclose(again.v, BIAS - again.x_offset())
        np.testing.assert_allclose(again.spectrum_curve.getData()[0], again.v)

    def test_saved_and_derived_not_shifted_twice(self):
        window = self.open(LineWindow, line())
        window.x_offset_check.setChecked(True)
        offset = window.x_offset()
        processed, state = window.processed_dataset()                   # File ▸ Save As ▸ processed data
        self.assertNotIn("x_offset", state)
        self.assertEqual(len(processed.channels), len(window.dataset.channels))  # (only the bias corrected)
        np.testing.assert_allclose(processed.sweep.values, BIAS - offset)
        self.assertEqual(processed.info[X_OFFSET_META], window.x_offset_text())
        opened = self.open(LineWindow, processed)
        opened.apply_view_state(state)
        np.testing.assert_allclose(opened.v, BIAS - offset)              # as shown before
        self.assertFalse(opened.x_offset_check.isEnabled())             # not offered again
        self.assertIn("corrected already", opened.x_offset_check.toolTip())
        zoom, zoom_state = window.zoomed([0, 401, 0, SPECTRA])          # a new window made of it (Zoom...)
        np.testing.assert_allclose(zoom.sweep.values, window.v)
        self.assertNotIn("x_offset", zoom_state)
        self.assertIn(X_OFFSET_META, zoom.info)

    def test_saved_with_a_processed_signal(self):
        window = self.open(LineWindow, line())
        window.x_offset_check.setChecked(True)
        window.norm.combo.setCurrentIndex(window.norm.combo.findData("iv"))
        processed, _state = window.processed_dataset()
        first = processed.channels[0]                                   # the signal shown, processed
        self.assertTrue(first.meta["Processing"].startswith(window.x_offset_text()))
        np.testing.assert_allclose(processed.sweep.values, BIAS - window.x_offset())

    def test_curves_made_of_the_window_not_shifted_again(self):
        window = self.open(LineWindow, line())
        window.combo_channel.setCurrentText("Current")
        window.x_offset_check.setChecked(True)
        curves = window.curves_dataset(window.spectrum)                 # Create window of the spectrum cut
        self.assertEqual(curves.channels[0].meta[X_OFFSET_META], window.x_offset_text())
        np.testing.assert_allclose(curves.x.values, window.v)
        opened = self.open(SpectrumWindow, curves)                      # a current against the corrected bias
        self.assertFalse(opened.x_offset_check.isEnabled())
        self.assertIn("corrected already", opened.x_offset_check.toolTip())
        self.assertNotIn(X_OFFSET_META, window.curves_dataset(window.profile).channels[0].meta)  # (against the line)
        average = average_spectrum(window)                              # Average spectrum
        np.testing.assert_allclose(average.x.values, window.v)
        self.assertIn(X_OFFSET_META, average.channels[0].meta)

    def test_not_in_the_cuts_of_qpi_stacks(self):
        self.assertFalse(DispersionWindow.x_offset_supported)
        self.assertFalse(QPIWindow.x_offset_supported)


class GateWindowTests(WindowCase):
    def test_the_bias_axis_of_the_gate_map(self):
        window = self.open(GateWindow, gate())
        self.assertTrue(window.x_offset_check.isEnabled())
        gates = window.r.copy()
        window.x_offset_check.setChecked(True)
        self.assertAlmostEqual(window.x_offset(), ZERO, delta=1e-7)
        (x, x_name, _), (y, y_name, _) = window.map_axes()             # bias along X, gate along Y
        self.assertEqual((x_name, y_name), ("Bias calc", "Gate"))
        np.testing.assert_allclose(x, BIAS - window.x_offset())
        np.testing.assert_allclose(window.r, gates)                     # the gate axis untouched
        self.assertIn("Bias auto offsetted by", window.processing_label.text())

    def test_saved_in_the_gate_order(self):
        """Only the bias corrected: every channel in the order of the gate axis (no processed channel first)."""
        window = self.open(GateWindow, gate())
        window.set_gate_calibration("x")                                # (the gates ascending: the files reordered)
        self.assertFalse(np.array_equal(window.gate_order, np.arange(SPECTRA)))
        window.x_offset_check.setChecked(True)
        processed, _state = window.processed_dataset()
        self.assertEqual(len(processed.channels), len(window.dataset.channels))
        for before, after in zip(window.dataset.channels, processed.channels):
            np.testing.assert_allclose(after.data, before.data[:, window.gate_order])
        np.testing.assert_allclose(processed.line_axis.values, window.r)
        np.testing.assert_allclose(processed.sweep.values, BIAS - window.x_offset())


class GridWindowTests(WindowCase):
    def test_the_spectrum_and_the_maps_against_the_corrected_bias(self):
        window = self.open(GridWindow, grid())
        check = window.x_offset_check
        self.assertTrue(check.isVisibleTo(window) and check.isEnabled())
        bar = window.view.layout().itemAt(0).layout()
        self.assertLess(bar.indexOf(check), bar.indexOf(window.lockin.check))
        window.slider.setValue(250)
        check.setChecked(True)
        self.assertAlmostEqual(window.x_offset(), ZERO, delta=1e-7)
        np.testing.assert_allclose(window.v, BIAS - window.x_offset())
        np.testing.assert_allclose(window.curve.getData()[0], window.v)  # the spectrum
        self.assertAlmostEqual(window.sweep_line.value(), window.v[250])  # the map's sweep value
        self.assertEqual(window.slider.value(), 250)
        self.assertIn("Bias auto offsetted by −1 mV", window.processing_label.text())
        points = window.points_dataset([(0, 0), (1, 2)])                 # Select points
        np.testing.assert_allclose(points.x.values, window.v)
        self.assertTrue(all(X_OFFSET_META in c.meta for c in points.channels))
        processed, state = window.processed_dataset()
        self.assertNotIn("x_offset", state)
        np.testing.assert_allclose(processed.sweep.values, BIAS - window.x_offset())
        self.assertIn(X_OFFSET_META, processed.info)
        again = self.open(GridWindow, grid())
        again.apply_view_state(window.view_state())                     # (copy / paste, duplicate, sessions)
        self.assertTrue(again.x_offset_check.isChecked())
        np.testing.assert_allclose(again.curve.getData()[0], BIAS - again.x_offset())
        check.setChecked(False)
        np.testing.assert_allclose(window.v, BIAS)
        np.testing.assert_allclose(window.curve.getData()[0], BIAS)


# ----------------------------------------------------------------------------------- main window
class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1700, 1100)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_the_button_acts_on_lines_gate_maps_and_grids(self):
        main = self.main
        action = main.act_x_offset
        for dataset, kind in ((line(), LineWindow), (gate(), GateWindow), (grid(), GridWindow)):
            with self.subTest(window=kind.__name__):
                window = main.add_data_window(dataset).widget()
                APP.processEvents()
                self.assertIsInstance(window, kind)
                self.assertTrue(action.isEnabled())
                self.assertFalse(action.isChecked())
                action.trigger()                                        # on: the window's tick box too
                self.assertTrue(window.x_offset_check.isChecked())
                self.assertAlmostEqual(window.x_offset(), ZERO, delta=1e-7)
                self.assertEqual(main.statusBar().currentMessage(), window.x_offset_text())
                window.x_offset_check.setChecked(False)                 # the tick box: the button follows
                self.assertFalse(action.isChecked())
        main.add_data_window(line(with_current=False))
        APP.processEvents()
        self.assertFalse(action.isEnabled())                            # no current

    def test_the_button_in_the_image_tool_bar(self):
        """The curve tool bar's button, also in the image tool bar just before Lock-in calibration (as there): for
        the map of a line, gate or grid window."""
        main = self.main
        action = main.act_x_offset
        tools = [a for group in main._image_tool_groups for a in group]
        self.assertEqual(tools.index(action) + 1, tools.index(main.act_lockin))
        self.assertIn(action, main.image_toolbar.actions())
        self.assertEqual(main.image_toolbar.widgetForAction(action).toolButtonStyle(),
                         QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)  # (its icon, as in the curve tool bar)
        window = main.add_data_window(grid()).widget()
        APP.processEvents()
        self.assertIs(window.active_plot(), window.map)                 # the map: the image tool bar shown
        self.assertTrue(main.image_toolbar.isVisible())
        self.assertTrue(action.isEnabled())
        main.image_toolbar.widgetForAction(action).click()             # its button there
        self.assertTrue(window.x_offset_check.isChecked())
        self.assertTrue(main.image_toolbar.widgetForAction(action).isChecked())
        np.testing.assert_allclose(window.v, BIAS - window.x_offset())


if __name__ == "__main__":
    unittest.main()
