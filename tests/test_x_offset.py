# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Bias auto offset correction (the bias axis of curves shifted so that the current goes through zero at
0 V) and of the size every window of curves opens at (opened, profiles, sessions, paste, duplicate)."""

from __future__ import annotations

import math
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

from yispm.core.data import Axis, Channel, ImageData, SpectrumData  # noqa: E402
from yispm.core.units import parse_unit  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import X_OFFSET_META, SpectrumWindow  # noqa: E402
from yispm.processing import bias_offset, choose_current_offset, current_zero, symmetry_centre  # noqa: E402

BIAS = np.linspace(-0.02, 0.02, 401)  # ±20 mV, as the user's TaSSe spectrum
FORWARD_ZERO, BACKWARD_ZERO = 1.5e-3, 0.5e-3  # the current crosses zero there (their mean: 1 mV)


def current(zero: float, noise: float = 0.0, seed: int = 0) -> np.ndarray:
    values = 1e-10 * np.tanh((BIAS - zero) / 5e-3)
    return values + np.random.default_rng(seed).normal(0.0, noise, BIAS.size) if noise else values


def spectrum(currents: bool = True, unit: str = "V", crossing: bool = True) -> SpectrumData:
    """dI/dV and the current, forward and backward, against the bias (``unit``)."""
    forward, backward = current(FORWARD_ZERO), current(BACKWARD_ZERO)
    if not crossing:
        forward, backward = np.abs(forward) + 1e-12, np.abs(backward) + 1e-12
    channels = [Channel(name="LI Demod 1 X", unit="A", data=np.gradient(forward), direction="forward"),
                Channel(name="LI Demod 1 X", unit="A", data=np.gradient(backward), direction="backward")]
    if currents:
        channels += [Channel(name="Current", unit="A", data=forward, direction="forward"),
                     Channel(name="Current", unit="A", data=backward, direction="backward")]
    return SpectrumData(name="PS_TaSSe.dat", source_path=Path("PS_TaSSe.dat"), source_format="test",
                        channels=channels, x=Axis(name="Bias calc", unit=unit, values=BIAS.copy()))


# A gapped spectrum as the user's at 400 mK (±1.2 mV, 260 points, ~150 µS at its dip): its dI/dV symmetric about the
# true zero of the bias, GAP_ZERO; the current recorded with an offset of the amplifier, AMPLIFIER (as the file says)
GAP_BIAS = np.linspace(-1.2e-3, 1.2e-3, 260)
GAP_ZERO, AMPLIFIER = -8.5e-6, 1.179e-9


def gap_conductance(v: np.ndarray) -> np.ndarray:
    """S: a dip at the zero of the bias between two coherence peaks (±0.2 mV), symmetric about it."""
    u = v - GAP_ZERO
    return 1.5e-4 + 1.2e-4 * np.exp(-((np.abs(u) - 2e-4) / 6e-5) ** 2) - 4e-5 * np.exp(-(u / 3e-5) ** 2)


def gap_current(v: np.ndarray) -> np.ndarray:
    """A: ∫ G dV, zero at the zero of the bias."""
    g = gap_conductance(v)
    integral = np.concatenate([[0.0], np.cumsum(0.5 * (g[1:] + g[:-1]) * np.diff(v))])
    return integral - np.interp(GAP_ZERO, v, integral)


def gap_spectrum(recorded_offset: float, file_offset: float | None) -> SpectrumData:
    """The gapped spectrum, its current recorded ``recorded_offset`` off, the file giving ``file_offset`` (None: no
    such header key) for its amplifier."""
    metadata = {} if file_offset is None else {"Current>Offset (A)": f"{file_offset:.6E}", "Current>Gain": "LN 10^6"}
    return SpectrumData(name="PS_TaSSe_231019_400mK_00405.dat", source_path=Path("gap.dat"), source_format="test",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=gap_conductance(GAP_BIAS) * 20e-6),
                                  Channel(name="Current", unit="A", data=gap_current(GAP_BIAS) + recorded_offset)],
                        x=Axis(name="Bias calc", unit="V", values=GAP_BIAS.copy()), metadata=metadata)


def image() -> ImageData:
    rows, cols = np.mgrid[0:32, 0:32]
    return ImageData(name="topo", source_path=Path("topo"), source_format="test", x_size=1e-8, y_size=1e-8,
                     channels=[Channel(name="Z", unit="m", data=(rows + cols) * 1e-11)])


# ----------------------------------------------------------------------------------- processing
class CurrentZeroTests(unittest.TestCase):
    def test_crossing_interpolated_either_sweep_direction(self):
        self.assertAlmostEqual(current_zero(BIAS, current(1.2e-3)), 1.2e-3, delta=1e-6)
        self.assertAlmostEqual(current_zero(BIAS[::-1], current(1.2e-3)[::-1]), 1.2e-3, delta=1e-6)  # (swept down)

    def test_noise_about_zero(self):
        found = current_zero(BIAS, current(-0.8e-3, noise=2e-13, seed=3))
        self.assertAlmostEqual(found, -0.8e-3, delta=0.05e-3)          # (well within a bias step of 0.1 mV)

    def test_a_gap_gives_its_middle(self):
        gap = np.where(abs(BIAS - 1e-3) < 3e-3, 0.0, 1e-10 * np.sign(BIAS - 1e-3) * (abs(BIAS - 1e-3) - 3e-3))
        self.assertAlmostEqual(current_zero(BIAS, gap), 1e-3, delta=1e-6)

    def test_no_crossing(self):
        self.assertTrue(math.isnan(current_zero(BIAS, np.abs(current(0.0)) + 1e-12)))
        self.assertTrue(math.isnan(current_zero(BIAS[:1], current(0.0)[:1])))
        self.assertTrue(math.isnan(current_zero(BIAS, current(0.0)[:-1])))  # (other lengths)

    def test_symmetry_centre(self):
        g = gap_conductance(GAP_BIAS)
        self.assertAlmostEqual(symmetry_centre(GAP_BIAS, g, -6e-5, 6e-5, 4.6e-4), GAP_ZERO, delta=0.3e-6)
        self.assertTrue(math.isnan(symmetry_centre(GAP_BIAS, g, 1e-5, 6e-5, 4.6e-4)))  # (not within: at an end)
        self.assertTrue(math.isnan(symmetry_centre(GAP_BIAS[:3], g[:3], -6e-5, 6e-5, 1e-4)))

    def test_the_amplifier_offset_moves_the_zero(self):
        """The user's report: a current recorded 1.18 nA off (the file gives it) has its zero 7 µV away from the
        middle of the dip (1.18 nA ÷ the dip's conductance); less that offset, the zero is the middle of the dip."""
        current = gap_current(GAP_BIAS) + AMPLIFIER
        didv = gap_conductance(GAP_BIAS)
        self.assertGreater(abs(bias_offset([(GAP_BIAS, current)]) - GAP_ZERO), 5e-6)       # as recorded: off
        self.assertAlmostEqual(bias_offset([(GAP_BIAS, current)], AMPLIFIER), GAP_ZERO, delta=0.3e-6)
        for lockin in (didv, None):                                         # (no dI/dV: the current's derivative)
            with self.subTest(lockin=lockin is not None):
                self.assertEqual(choose_current_offset([(GAP_BIAS, current, lockin)], AMPLIFIER), AMPLIFIER)
                # the file gives an offset already taken out of the current: not taken out twice
                true = gap_current(GAP_BIAS)
                self.assertEqual(choose_current_offset([(GAP_BIAS, true, lockin)], AMPLIFIER), 0.0)
        self.assertEqual(choose_current_offset([(GAP_BIAS, current, didv)], 0.0), 0.0)  # none given
        self.assertEqual(choose_current_offset([(GAP_BIAS, current, didv)], math.nan), 0.0)
        flat = np.full(GAP_BIAS.size, 1.0)                                  # a dI/dV that cannot tell: the file's
        self.assertEqual(choose_current_offset([(GAP_BIAS, current, flat)], AMPLIFIER), AMPLIFIER)

    def test_bias_offset_is_the_mean_of_the_directions(self):
        offset = bias_offset([(BIAS, current(FORWARD_ZERO)), (BIAS, current(BACKWARD_ZERO))])
        self.assertAlmostEqual(offset, 1e-3, delta=1e-6)
        with self.assertRaisesRegex(ValueError, "does not cross zero"):
            bias_offset([(BIAS, np.abs(current(0.0)) + 1e-12)])
        with self.assertRaises(ValueError):
            bias_offset([])


# ----------------------------------------------------------------------------------- the window
class SpectrumWindowTests(unittest.TestCase):
    def open(self, dataset: SpectrumData) -> SpectrumWindow:
        window = SpectrumWindow(dataset)
        window.show()
        APP.processEvents()
        self.addCleanup(window.close)
        return window

    def test_offered_only_against_a_voltage_with_the_current(self):
        window = self.open(spectrum())
        check = window.x_offset_check
        self.assertEqual(check.text(), "Bias auto offset")
        self.assertTrue(check.isVisibleTo(window) and check.isEnabled())
        self.assertFalse(check.isChecked())                                  # off at first
        self.assertEqual(check.toolTip(), window._x_offset_tip())            # what it does, no more (user's wish)
        self.assertTrue(check.toolTip().startswith("Bias auto offset correction: "))
        layout = check.parentWidget().layout()                               # (before the lock-in calibration)
        self.assertLess(layout.indexOf(check), layout.indexOf(window.lockin.check))
        for dataset in (spectrum(currents=False), spectrum(unit="m")):       # no current; not against a voltage
            other = self.open(dataset)
            self.assertFalse(other.x_offset_offered())
            self.assertFalse(other.x_offset_check.isVisibleTo(other))
            self.assertEqual(other.x_offset(), 0.0)
        never = self.open(spectrum(crossing=False))                         # the current never crosses zero
        self.assertTrue(never.x_offset_check.isVisibleTo(never))
        self.assertFalse(never.x_offset_check.isEnabled())
        self.assertIn("does not cross zero", never.x_offset_check.toolTip())
        never.apply_view_state({"x_offset": True})                           # (a saved state: not applied)
        self.assertFalse(never.x_offset_check.isChecked())

    def test_every_channel_against_the_corrected_bias(self):
        window = self.open(spectrum())
        before = {(c.name, c.direction): window.curve(c)[0] for c in window.dataset.channels}
        window.x_offset_check.setChecked(True)
        self.assertAlmostEqual(window.x_offset(), 1e-3, delta=1e-6)          # forward and backward: their mean
        for channel in window.dataset.channels:                              # dI/dV, current, both directions
            np.testing.assert_allclose(window.curve(channel)[0], before[(channel.name, channel.direction)] - 1e-3,
                                       atol=1e-9)
        np.testing.assert_allclose(window.x_values(), BIAS - window.x_offset())  # (copied data, the norm. sweep)
        np.testing.assert_allclose(window.dataset.x.values, BIAS)            # the dataset itself untouched
        drawn = window.plot.getPlotItem().listDataItems()[0].xData
        np.testing.assert_allclose(drawn, BIAS - window.x_offset())          # the graph
        self.assertIn("<b>Processing:</b> Bias auto offsetted by −1 mV", window.processing_label.text())  # (just
        # the shift: user's wish)
        self.assertEqual(window.processing_steps()[0], window.x_offset_text())
        text, _description = window.data_text(window.plot)                  # Copy Data: the corrected bias
        header, first = text.splitlines()[:2]
        factor, unit = parse_unit(header.split("\t")[0].rsplit("(", 1)[1].rstrip(")"))  # e.g. "Bias calc (mV)"
        self.assertEqual(unit, "V")
        self.assertAlmostEqual(float(first.split("\t")[0]) * factor, BIAS[0] - window.x_offset(), places=9)
        window.x_offset_check.setChecked(False)                              # off: as recorded again
        np.testing.assert_allclose(window.curve(window.dataset.channels[0])[0], BIAS)
        self.assertEqual(window.processing_steps(), [])

    def test_the_dip_at_zero_with_the_amplifier_offset_of_the_file(self):
        """The user's report (dip not at 0 V after the correction): the current less the offset the file gives for
        its amplifier — the middle of the dip at 0 V, and the processing bar says so."""
        for recorded, given, taken in ((AMPLIFIER, AMPLIFIER, AMPLIFIER),  # in the current, as the user's files
                                       (0.0, AMPLIFIER, 0.0),              # already taken out: not twice
                                       (0.0, None, 0.0)):                  # a file without it: as before
            with self.subTest(recorded=recorded, given=given):
                window = self.open(gap_spectrum(recorded, given))
                window.x_offset_check.setChecked(True)
                self.assertAlmostEqual(window.x_offset(), GAP_ZERO, delta=0.3e-6)
                self.assertEqual(window.x_offset_current, taken)
                x, y, _name, _unit = window.curve(window.dataset.channels[0])
                self.assertAlmostEqual(symmetry_centre(x, y, -6e-5, 6e-5, 4.6e-4), 0.0, delta=0.5e-6)  # the dip at 0
                self.assertRegex(window.x_offset_text(), r"^Bias auto offsetted by \+8\.5\d* µV$")  # (just the
                # shift)
                self.assertIn(window.x_offset_text(), window.processing_label.text())
                self.assertNotIn("given by the file", window.processing_label.text())
                self.assertEqual(window.x_offset_check.toolTip(), window._x_offset_tip())  # (no details: user's wish)

    def test_kept_by_the_display_settings(self):
        window = self.open(spectrum())
        self.assertNotIn("x_offset", window.view_state())
        window.x_offset_check.setChecked(True)
        state = window.view_state()
        self.assertIs(state["x_offset"], True)
        again = self.open(spectrum())
        again.apply_view_state(state)                                        # (copy / paste, sessions)
        self.assertTrue(again.x_offset_check.isChecked())
        np.testing.assert_allclose(again.curve(again.dataset.channels[0])[0], BIAS - again.x_offset())

    def test_saved_processed_not_shifted_twice(self):
        window = self.open(spectrum())
        window.x_offset_check.setChecked(True)
        processed, state = window.processed_dataset()                        # File ▸ Save As ▸ processed data
        self.assertNotIn("x_offset", state)
        first = processed.channels[0]                                        # the curve shown, corrected
        np.testing.assert_allclose(first.x, BIAS - window.x_offset())
        self.assertIn(X_OFFSET_META, first.meta)
        opened = self.open(processed)
        opened.apply_view_state(state)
        np.testing.assert_allclose(opened.curve(first)[0], first.x)
        opened.x_offset_check.setChecked(True)                               # ticked again: the recorded currents
        self.assertAlmostEqual(opened.x_offset(), window.x_offset())
        np.testing.assert_allclose(opened.curve(opened.dataset.channels[0])[0], first.x)  # (already corrected)

    def test_normalised_by_the_current_over_the_corrected_bias(self):
        window = self.open(spectrum())
        window.norm.combo.setCurrentIndex(window.norm.combo.findData("iv"))
        window.x_offset_check.setChecked(True)
        x, y, _name, _unit = window.curve(window.dataset.channels[0])
        np.testing.assert_allclose(x, BIAS - window.x_offset())
        self.assertTrue(np.isfinite(y).any())


# ----------------------------------------------------------------------------------- main window
class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.main = main_module.MainWindow()
        self.main.resize(1700, 1100)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def standard(self, window) -> tuple[int, int]:
        """The size every window of curves opens at (850 × 540, the user's example, in a large enough workspace)."""
        return self.main._opening_size(window, window.widget()).toTuple()

    def test_button_left_of_lock_in_calibration(self):
        main = self.main
        action = main.act_x_offset
        self.assertFalse(action.icon().isNull())
        self.assertEqual(action.iconText(), "Bias auto offset correction")
        self.assertIn("<b>Bias auto offset correction</b>", action.toolTip())
        self.assertEqual(action.text(), "Bias auto &offset correction")       # (Process ▸ Curves)
        tools = main.curve_toolbar.actions()
        self.assertEqual(tools.index(action) + 1, tools.index(main.act_lockin))  # just before Lock-in calibration
        main.add_data_window(image())
        APP.processEvents()
        main._update_curve_actions()
        self.assertFalse(action.isEnabled())                                 # not a window of curves
        main.add_data_window(spectrum(currents=False))
        APP.processEvents()
        self.assertFalse(action.isEnabled())                                 # no current
        main.add_data_window(spectrum(crossing=False))
        APP.processEvents()
        self.assertFalse(action.isEnabled())                                 # the current never crosses zero
        window = main.add_data_window(spectrum()).widget()
        APP.processEvents()
        self.assertTrue(action.isEnabled())
        self.assertFalse(action.isChecked())
        action.trigger()                                                     # on: the window's tick box too
        self.assertTrue(window.x_offset_check.isChecked())
        self.assertAlmostEqual(window.x_offset(), 1e-3, delta=1e-6)
        self.assertEqual(main.statusBar().currentMessage(), window.x_offset_text())
        window.x_offset_check.setChecked(False)                              # the tick box: the button follows
        self.assertFalse(action.isChecked())
        window.x_offset_check.setChecked(True)
        self.assertTrue(action.isChecked())
        action.trigger()                                                     # off again
        self.assertFalse(window.x_offset_check.isChecked())

    def test_curve_windows_open_at_one_size(self):
        """Every window of curves opens at the size of the user's example: opened from a file, a profile of an
        image, a session saved with another size, paste and duplicate."""
        main = self.main
        self.assertEqual(SpectrumWindow.preferred_size, (850, 540))
        opened = main.add_data_window(spectrum())
        APP.processEvents()
        self.assertEqual(opened.size().toTuple(), (850, 540))               # (the workspace is larger)

        source = main.add_data_window(image())
        source.setGeometry(0, 0, 420, 400)
        APP.processEvents()
        profile = main.profile_manager.create(source.widget(), [QtCore.QPointF(1e-9, 5e-9),
                                                                QtCore.QPointF(9e-9, 5e-9)], [])
        APP.processEvents()
        self.assertEqual(profile.window.size().toTuple(), (850, 540))        # (was 560 wide, the image's height)
        self.assertGreaterEqual(profile.window.geometry().left(), source.geometry().right())  # still beside it

        opened.setGeometry(30, 40, 400, 300)                                 # resized, then saved in a session
        APP.processEvents()
        path = main.save_session_to(Path(self.tmp.name) / "work.yisession")
        self.assertEqual(main.load_session_from(path, close_open=True), 3)
        APP.processEvents()
        loaded = [w for w in main.data_windows() if isinstance(w.widget(), SpectrumWindow)]
        self.assertEqual(len(loaded), 2)
        for window in loaded:
            self.assertEqual(window.size().toTuple(), self.standard(window))
        self.assertEqual(loaded[0].pos().toTuple(), (30, 40))                # (its place kept)
        images = [w for w in main.data_windows() if not isinstance(w.widget(), SpectrumWindow)]
        self.assertEqual(images[0].geometry().getRect(), (0, 0, 420, 400))  # (other windows: as saved)

        main.mdi.setActiveSubWindow(loaded[0])
        loaded[0].resize(500, 320)
        duplicate = main.duplicate_window()
        self.assertEqual(duplicate.size().toTuple(), self.standard(duplicate))
        main.mdi.setActiveSubWindow(loaded[0])
        main.copy_active("data")
        main.paste_window()
        APP.processEvents()
        pasted = main.mdi.activeSubWindow()
        self.assertIsNot(pasted, loaded[0])
        self.assertEqual(pasted.size().toTuple(), self.standard(pasted))


if __name__ == "__main__":
    unittest.main()
