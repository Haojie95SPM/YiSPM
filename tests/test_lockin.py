# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the lock-in calibration: dI/dV re-gauged in siemens (processing.lockin, the windows' option)."""

from __future__ import annotations

import copy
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

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import lockin_dialog  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.image_style import SIDES  # noqa: E402
from yispm.gui.lockin_dialog import LockinDialog  # noqa: E402
from yispm.gui.data_windows import GridWindow, ImageWindow, SpectrumWindow, create_data_window  # noqa: E402
from yispm.gui.line_window import LineWindow  # noqa: E402
from yispm.processing.lockin import (Calibration, LockinSettings, find_calibration, lockin_channel_names,  # noqa: E402
                                      setpoint_check, setpoint_from_curves, signal_at)

BIAS = np.linspace(0.3, -0.3, 201)  # a sweep from +300 mV down
M, Y0 = 2.5e-7, 0.0                 # S per V of the lock-in: G = M · signal + Y0


def conductance(v: np.ndarray) -> np.ndarray:
    """A dI/dV(V) in S: 1 nS with a parabola and a peak."""
    return 1e-9 * (1 + 2 * v ** 2 + 0.3 * np.exp(-((v - 0.05) / 0.03) ** 2))


def current_of(v: np.ndarray, g: np.ndarray) -> np.ndarray:
    """I(V) = ∫₀^V G dV (A)."""
    order = np.argsort(v)
    vs, gs = v[order], g[order]
    integral = np.concatenate([[0.0], np.cumsum(0.5 * (gs[1:] + gs[:-1]) * np.diff(vs))])
    integral -= np.interp(0.0, vs, integral)
    out = np.empty_like(integral)
    out[order] = integral
    return out


G = conductance(BIAS)
CURRENT = current_of(BIAS, G)
SIGNAL = (G - Y0) / M  # the lock-in's output (V)
SETPOINT = (0.3, float(CURRENT[0]))  # (V, A): the sweep starts at the setpoint


def spectrum() -> SpectrumData:
    return SpectrumData(name="spec.VERT", source_path=Path("spec.VERT"), source_format="test",
                        channels=[Channel(name="Current", unit="A", data=CURRENT.copy()),
                                  Channel(name="Lock-in X", unit="V", data=SIGNAL.copy()),
                                  Channel(name="Lock-in X(2f)", unit="V", data=np.gradient(SIGNAL))],
                        x=Axis(name="Bias", unit="V", values=BIAS.copy()),
                        info={"Bias": (SETPOINT[0], "V"), "Set point": (SETPOINT[1], "A")},
                        metadata={"LockinAmpl": "10.000", "Gainpreamp / GainPre 10^": "9"})


def grid(rows: int = 1, cols: int = 4) -> GridData:
    ones = np.ones((rows, cols, 1))
    return GridData(name="grid.3ds", source_path=Path("grid.3ds"), source_format="test",
                    channels=[Channel(name="Current", unit="A", data=ones * CURRENT),
                              Channel(name="LI_Demod_1_X", unit="V", data=ones * SIGNAL)],
                    sweep=Axis(name="Bias", unit="V", values=BIAS.copy()), x_size=4e-9, y_size=float(rows) * 1e-9,
                    info={"Bias": (SETPOINT[0], "V"), "Set point": (SETPOINT[1], "A")})


def close(window) -> None:
    window.close()
    window.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


# ----------------------------------------------------------------------------------- processing
class CalibrationTests(unittest.TestCase):
    def curves(self, signal=SIGNAL, current=CURRENT):
        return [(BIAS, signal, current)]

    def test_signals_found(self):
        channels = [Channel(name=n, unit=u, data=np.zeros(3)) for n, u in
                    (("Current", "A"), ("LI_Demod_1_X", "A"), ("Lock-in X(2f)", "V"), ("Lock-in X2", "V"),
                     ("dI/dV", "S"), ("Z", "m"), ("Lock-in Y", "V"))]
        # underscores read as spaces; no second harmonic (d²I/dV²), no conductance already in S
        self.assertEqual(lockin_channel_names(channels), ["LI_Demod_1_X", "Lock-in Y"])

    def test_fits_find_the_factor(self):
        for method in ("integral", "derivative"):
            for offset in (False, True):  # (the derivative over 5 points: the peak hardly smoothed)
                found = find_calibration(LockinSettings(method=method, signal="Lock-in X", offset=offset, points=5),
                                         "V", curves=self.curves())
                self.assertAlmostEqual(found.factor / M, 1.0, delta=0.02, msg=(method, offset))
                self.assertIn("R² = ", found.quality)
        shifted = (G - 3e-11) / M  # a lock-in with an offset: found when asked for
        found = find_calibration(LockinSettings(method="integral", signal="L", offset=True), "V",
                                 curves=self.curves(shifted))
        self.assertAlmostEqual(found.factor / M, 1.0, places=6)
        self.assertAlmostEqual(found.offset / 3e-11, 1.0, places=4)
        np.testing.assert_allclose(found.apply(shifted), G, rtol=1e-6)

    def test_fit_range(self):
        settings = LockinSettings(method="integral", signal="L", fit_range=(-0.1, math.nan))  # an open end
        found = find_calibration(settings, "V", curves=self.curves())
        self.assertAlmostEqual(found.factor / M, 1.0, delta=0.01)
        self.assertIn(f"{int(np.sum(BIAS >= -0.1))} points", found.quality)
        with self.assertRaisesRegex(ValueError, "Too few points"):
            find_calibration(LockinSettings(method="integral", signal="L", fit_range=(1.0, 2.0)), "V",
                             curves=self.curves())
        with self.assertRaisesRegex(ValueError, "current"):
            find_calibration(LockinSettings(method="derivative", signal="L"), "V", curves=[(BIAS, SIGNAL, None)])

    def test_setpoint_conductance(self):
        settings = LockinSettings(method="setpoint", signal="Lock-in X", setpoint_bias=SETPOINT[0],
                                  setpoint_current=-SETPOINT[1])  # (a current given as a magnitude: |I/V|)
        found = find_calibration(settings, "V", curves=self.curves())
        self.assertAlmostEqual(found.apply(np.array([SIGNAL[0]]))[0], abs(SETPOINT[1] / SETPOINT[0]), delta=1e-15)
        self.assertEqual(found.offset, 0.0)
        mean_map = find_calibration(settings, "A", values=np.full((4, 4), 2.0))  # a map: its mean is I/V
        self.assertAlmostEqual(mean_map.factor * 2.0, abs(SETPOINT[1] / SETPOINT[0]))
        with self.assertRaisesRegex(ValueError, "outside"):
            find_calibration(LockinSettings(method="setpoint", signal="L", setpoint_bias=1.0,
                                            setpoint_current=1e-10), "V", curves=self.curves())
        with self.assertRaisesRegex(ValueError, "setpoint"):
            find_calibration(LockinSettings(method="setpoint", signal="L"), "V", curves=self.curves())

    def test_sweep_ends_typed_as_shown(self):
        """A sweep stored in single precision (±0.000699999975 V): −700 µV and +700 µV, as shown, are its ends — not
        outside the measured range (user's report); beyond half a step they are."""
        x = np.linspace(7e-4, -7e-4, 150).astype(np.float32).astype(float)
        curves = [(x, np.linspace(1.0, 2.0, 150), None)]
        self.assertAlmostEqual(signal_at(curves, -0.0007), 2.0, places=6)
        self.assertAlmostEqual(signal_at(curves, 0.0007), 1.0, places=6)
        self.assertTrue(math.isnan(signal_at(curves, 0.0008)))
        settings = LockinSettings(method="setpoint", signal="L", setpoint_bias=-0.0007, setpoint_current=1e-9)
        self.assertAlmostEqual(find_calibration(settings, "A", curves=curves).factor, 1e-9 / 0.0007 / 2.0)

    def test_setpoint_from_the_curves(self):
        """No setpoint in the file: the first point of the spectra (where the feedback left the tip) and the current
        measured there."""
        bias, current = setpoint_from_curves([(BIAS, SIGNAL, None), (BIAS, SIGNAL, CURRENT)])
        self.assertEqual((bias, current), (BIAS[0], CURRENT[0]))
        self.assertTrue(all(math.isnan(v) for v in setpoint_from_curves([(BIAS, SIGNAL, None)])))

    def test_lockin_settings(self):
        demodulated = LockinSettings(method="settings", signal="LI Demod 1 X", modulation=0.01,
                                     modulation_kind="rms", output_kind="rms")  # both RMS: G = I₁ / V_mod
        self.assertAlmostEqual(find_calibration(demodulated, "A").factor, 100.0)
        demodulated.modulation_kind = "pp"  # peak-to-peak: half of it is the amplitude, an RMS output × √2
        self.assertAlmostEqual(find_calibration(demodulated, "A").factor, math.sqrt(2) / 0.005)
        output = LockinSettings(method="settings", signal="Lock-in X", modulation=0.01, modulation_kind="rms",
                                output_kind="peak", gain=9, sensitivity=0.01, full_scale=10.0)
        # the output (V) × sensitivity / full scale = the input (V), ÷ 10^9 V/A = the current's amplitude
        self.assertAlmostEqual(find_calibration(output, "V").factor, 1e-3 / 1e9 / (math.sqrt(2) * 0.01))
        with self.assertRaisesRegex(ValueError, "modulation"):
            find_calibration(LockinSettings(method="settings", signal="L"), "V")

    def test_factor_texts_and_check(self):
        found = find_calibration(LockinSettings(method="factor", signal="Lock-in X", factor=2.5e-7,
                                                offset_value=-1.2e-11), "V")
        self.assertEqual(found.formula(), "G = 250 nS/V × Lock-in X − 12 pS")
        self.assertTrue(found.text().startswith("Lock-in X in siemens (factor and offset: G = 250 nS/V"))
        settings = LockinSettings(method="integral", setpoint_bias=SETPOINT[0], setpoint_current=SETPOINT[1])
        check = setpoint_check(Calibration("Lock-in X", "V", "integral", M), settings, curves=self.curves())
        self.assertTrue(check.startswith("At the setpoint (300 mV): |I/V| = "), check)
        self.assertIn("dI/dV = 1.", check)
        with self.assertRaisesRegex(ValueError, "factor"):
            find_calibration(LockinSettings(method="factor", signal="L"), "V")

    def test_settings_saved_and_read(self):
        settings = LockinSettings(method="derivative", signal="Lock-in X", fit_range=(0.2, math.nan), points=21,
                                  setpoint_bias=0.3, modulation_kind="pp")
        state = settings.to_dict()
        self.assertEqual(state["fit_range"], [0.2, None])  # (JSON: no NaN)
        self.assertIsNone(state["setpoint_current"])
        again = LockinSettings.from_dict(state)
        self.assertEqual(repr(again), repr(settings))
        self.assertEqual(LockinSettings.from_dict({"method": "unknown"}).method, "integral")


# ----------------------------------------------------------------------------------- windows
def tick(window) -> LockinDialog:
    """Tick the window's "Lock-in calibration": its settings open in their own window."""
    window.lockin.check.setChecked(True)
    APP.processEvents()
    dialog = window._lockin_dialog
    assert isinstance(dialog, LockinDialog)
    return dialog


def choose(dialog: LockinDialog, method: str) -> None:
    dialog.combo_method.setCurrentIndex(dialog.combo_method.findData(method))


class SpectrumWindowTests(unittest.TestCase):
    def setUp(self):
        lockin_dialog.LAST.clear()
        self.window = SpectrumWindow(spectrum())
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        if self.window._lockin_dialog is not None:
            self.window._lockin_dialog.accept()
        close(self.window)

    def lockin_curve(self, window=None):
        window = window or self.window
        channel = next(c for c in window.dataset.channels if c.name == "Lock-in X")
        return window.curve(channel)

    def test_off_at_first_settings_in_their_own_window(self):
        window = self.window
        option = window.lockin
        self.assertTrue(option.check.isVisibleTo(window))
        self.assertFalse(option.check.isChecked())                           # off at first (user's wish)
        self.assertIsNone(window._lockin_dialog)
        self.assertEqual(self.lockin_curve()[3], "V")
        dialog = tick(window)                                                # ticked: the settings window opens
        self.assertFalse(window.isAncestorOf(dialog))                        # (not inside the data window)
        self.assertTrue(dialog.isWindow() and dialog.isVisible())
        self.assertIsNone(dialog.parent())                                   # (may go behind the others)
        self.assertEqual(dialog.windowModality(), QtCore.Qt.WindowModality.NonModal)  # the others stay usable
        self.assertIsNone(QtWidgets.QApplication.activeModalWidget())
        self.assertEqual(dialog.windowTitle(), "Lock-in Calibration — spec.VERT")
        self.assertEqual([dialog.combo_signal.itemText(k) for k in range(dialog.combo_signal.count())], ["Lock-in X"])
        self.assertEqual(dialog.combo_method.currentData(), "integral")      # the recommended one: current recorded
        self.assertAlmostEqual(dialog.edit_bias.value(), SETPOINT[0])        # from the file
        self.assertAlmostEqual(dialog.edit_current.value(), SETPOINT[1])
        self.assertAlmostEqual(dialog.edit_modulation.value(), 0.01)         # its lock-in amplitude (mV)
        self.assertEqual(dialog.spin_gain.value(), 9.0)                      # its amplifier gain
        self.assertEqual(self.lockin_curve()[3], "S")                       # the data follow at once
        self.assertIn("G = ", dialog.result.text())
        self.assertIn("At the setpoint (300 mV)", dialog.result.text())
        dialog.reject()                                                      # Cancel: unticked, as recorded
        self.assertFalse(option.check.isChecked())
        self.assertEqual(self.lockin_curve()[3], "V")
        self.assertIsNone(window._lockin_dialog)
        dialog = tick(window)
        choose(dialog, "derivative")
        dialog.accept()                                                      # OK: kept
        self.assertTrue(option.check.isChecked())
        self.assertEqual(option.settings().method, "derivative")
        dialog = window.edit_lockin()                                        # (Process ▸ Lock-in Calibration)
        choose(dialog, "setpoint")
        dialog.reject()                                                      # Cancel: the settings before
        self.assertTrue(option.check.isChecked())
        self.assertEqual(option.settings().method, "derivative")
        option.check.setChecked(False)                                       # unticked: off, no settings window
        self.assertIsNone(window._lockin_dialog)
        np.testing.assert_allclose(self.lockin_curve()[1], SIGNAL)
        dialog = tick(window)
        option.check.setChecked(False)                                       # unticked meanwhile: it closes
        self.assertFalse(dialog.isVisible())
        self.assertIsNone(window._lockin_dialog)
        self.assertEqual(option.settings().method, "derivative")            # (its settings kept)

    def test_fields_and_units(self):
        dialog = tick(self.window)
        rows = lambda: {w for w in (dialog.edit_bias, dialog.edit_current, dialog.edit_from, dialog.spin_points,  # noqa
                                    dialog.edit_modulation, dialog.edit_factor) if w.isVisibleTo(dialog)}
        self.assertEqual(rows(), {dialog.edit_from})                         # integral: its fit range, no setpoint
        self.assertEqual(dialog._form.labelForField(dialog.edit_bias).text(), "Setpoint bias (V):")  # (its unit)
        self.assertEqual(dialog._form.labelForField(dialog.edit_current).text(), "Setpoint current (A):")
        choose(dialog, "derivative")
        self.assertEqual(rows(), {dialog.edit_from, dialog.spin_points})
        choose(dialog, "setpoint")                                           # the setpoint only where it is used
        self.assertEqual(rows(), {dialog.edit_bias, dialog.edit_current})
        self.assertEqual(dialog.setpoint_note.text(), "From the file.")
        choose(dialog, "settings")
        self.assertEqual(rows(), {dialog.edit_modulation})
        choose(dialog, "factor")
        self.assertEqual(rows(), {dialog.edit_factor})
        choose(dialog, "setpoint")
        dialog.edit_current.setText("1")                                     # a number alone: in the unit shown
        dialog.edit_current.editingFinished.emit()
        self.assertEqual(dialog.edit_current.text(), "1 A")                  # (shown as understood)
        dialog.edit_bias.setText("-0.0007")
        dialog.edit_bias.editingFinished.emit()
        self.assertEqual(dialog.edit_bias.text(), "-700 µV")
        dialog.edit_current.setText("300 pV")                                # another unit: not understood, in red
        dialog.edit_current.editingFinished.emit()
        self.assertIn("b00000", dialog.edit_current.styleSheet())
        self.assertIn("Not calibrated: Give the setpoint bias (V) and current (A)", dialog.result.text())
        dialog.edit_current.setText("300 pA")
        dialog.edit_current.editingFinished.emit()
        self.assertEqual(dialog.edit_current.styleSheet(), "")
        self.assertTrue(math.isnan(dialog.edit_current.value()) is False)
        dialog.edit_bias.setText("300 mV")
        dialog.edit_bias.editingFinished.emit()
        self.assertEqual(self.lockin_curve()[3], "S")

    def test_closes_with_its_window(self):
        window = SpectrumWindow(spectrum())
        window.show()
        dialog = tick(window)
        self.assertTrue(dialog.isVisible())
        close(window)                                                        # (nothing to go back to)
        self.assertFalse(dialog.isVisible())

    def test_curves_in_siemens_for_the_other_tools(self):
        window = self.window
        tick(window).accept()
        x, y, name, unit = self.lockin_curve()
        self.assertEqual(unit, "S")
        np.testing.assert_allclose(y, G, rtol=0.02)
        self.assertIn("[S]", window.channel_list.item(1).text())
        self.assertIn("[V]", window.channel_list.item(2).text())            # (the second harmonic as it is)
        self.assertIn("Lock-in X in siemens (integral fitted to the current", window.processing_text())
        self.assertEqual(window.plotted_curves(window.plot)[0][3], "S")      # (fits, peaks, zoom... read these)
        window.combo_norm.setCurrentIndex(window.combo_norm.findData("iv"))  # (dI/dV in S) ÷ (I/V in S)
        self.assertEqual(self.lockin_curve()[3], "a.u.")
        window.combo_norm.setCurrentIndex(0)
        window.apply_curve_step({"step": "derivative", "interval": "auto"})
        self.assertEqual(self.lockin_curve()[3], "S/V")
        window.undo_curve_step()
        processed, state = window.processed_dataset()                       # Save As: the curves in S
        self.assertEqual(processed.channels[0].unit, "S")
        self.assertIn("in siemens", processed.channels[0].meta["Processing"])
        self.assertNotIn("lockin", state)                                    # (not calibrated twice)
        self.assertNotIn("lockin", window.processed_dataset()[1])

    def test_methods(self):
        window = self.window
        dialog = tick(window)
        choose(dialog, "derivative")
        np.testing.assert_allclose(self.lockin_curve()[1], G, rtol=0.05)
        choose(dialog, "setpoint")                                           # dI/dV there taken as I/V
        self.assertAlmostEqual(self.lockin_curve()[1][0] / (SETPOINT[1] / SETPOINT[0]), 1.0, places=5)  # (6 digits)
        choose(dialog, "settings")
        self.assertTrue(dialog.spin_gain.isVisibleTo(dialog))                # (an output in V: its gain)
        self.assertFalse(dialog.edit_from.isVisibleTo(dialog))               # (no fit)
        self.assertEqual(self.lockin_curve()[3], "S")
        choose(dialog, "factor")
        self.assertIn("Not calibrated", dialog.result.text())               # no factor yet: as recorded
        self.assertEqual(self.lockin_curve()[3], "V")
        self.assertEqual(window.processing_steps(), [])
        dialog.use_last()                                                    # the last one found (settings)
        self.assertEqual(self.lockin_curve()[3], "S")
        dialog.edit_factor.setText("250 nS")
        dialog.edit_factor.editingFinished.emit()
        np.testing.assert_allclose(self.lockin_curve()[1], G, rtol=1e-6)
        dialog.accept()
        window.lockin.check.setChecked(False)                                # off: as recorded again
        np.testing.assert_allclose(self.lockin_curve()[1], SIGNAL)

    def test_saved_window_opens_calibrated_once(self):
        window = self.window
        dialog = tick(window)
        choose(dialog, "derivative")
        dialog.accept()
        expected = self.lockin_curve()[1]
        state = copy.deepcopy(window.view_state())
        self.assertTrue(state["lockin"]["on"])
        again = create_data_window(copy.deepcopy(window.dataset))            # Paste, Duplicate, sessions
        again.apply_view_state(state)
        try:
            self.assertIsNone(again._lockin_dialog)                          # (no settings window opened)
            self.assertTrue(again.lockin.check.isChecked())
            self.assertEqual(again.lockin.settings().method, "derivative")
            np.testing.assert_allclose(self.lockin_curve(again)[1], expected)
        finally:
            close(again)

    def test_no_option_without_a_lockin_signal(self):
        data = spectrum()
        data.channels = [c for c in data.channels if c.name == "Current"]
        window = SpectrumWindow(data)
        try:
            self.assertFalse(window.lockin.check.isVisibleTo(window))
            self.assertNotIn("lockin", window.view_state())
        finally:
            close(window)


class MapWindowTests(unittest.TestCase):
    def test_image(self):
        rng = np.random.default_rng(0)
        didv = 2e-12 * (1 + 0.1 * rng.standard_normal((16, 16)))  # a demodulated current (A)
        image = ImageData(name="map.sxm", source_path=Path("map.sxm"), source_format="test", x_size=5e-9,
                          y_size=5e-9, channels=[Channel(name="Z", unit="m", data=np.zeros((16, 16))),
                                                 Channel(name="LI_Demod_1_X", unit="A", data=didv)],
                          info={"Bias": (0.1, "V"), "Set point": (1e-10, "A")})
        window = ImageWindow(image)
        window.show()
        try:
            self.assertTrue(window.lockin.check.isVisibleTo(window))
            window.combo_channel.setCurrentIndex(1)
            dialog = tick(window)
            for method in ("integral", "derivative"):  # a map has one bias: no I(V) to fit — said so
                item = dialog.combo_method.model().item(dialog.combo_method.findData(method))
                self.assertFalse(item.isEnabled())
                self.assertIn("one bias", item.toolTip())
            self.assertIn("Use the last calibration", dialog.note.text())
            self.assertEqual(dialog.combo_method.currentData(), "setpoint")  # a map: its mean is |I/V| = 1 nS
            dialog.accept()
            self.assertEqual(window.displayed_quantity(), ("LI_Demod_1_X", "S"))
            self.assertAlmostEqual(float(np.mean(window.processed_data())), 1e-9)
            self.assertEqual(window.plot.labels["z"][1], "S")
            self.assertEqual(window.displayed_quantity(0), ("Z", "m"))        # the other channels as they are
            window.apply_step("smooth")
            self.assertEqual(window.processing_steps()[0][:24], "LI_Demod_1_X in siemens ")
            processed, state = window.processed_dataset()
            self.assertEqual([c.unit for c in processed.channels], ["m", "S"])
            self.assertNotIn("in siemens", processed.channels[0].meta["Processing"])
            self.assertNotIn("lockin", state)
            zoom = window.zoom_dataset([0, 8, 0, 8])                        # (a new window: already in S)
            self.assertEqual(zoom.channels[1].unit, "S")
        finally:
            close(window)

    def test_grid_and_line(self):
        for data, kind in ((grid(rows=2), GridWindow), (grid(rows=1), LineWindow)):
            window = create_data_window(data)
            self.assertIsInstance(window, kind)
            window.show()
            try:
                option = window.lockin
                self.assertTrue(option.check.isVisibleTo(window))
                window.combo_channel.setCurrentText("LI_Demod_1_X")
                dialog = tick(window)
                self.assertTrue(dialog.combo_method.model().item(0).isEnabled())  # (spectra with their current)
                self.assertEqual(dialog.note.text(), "")
                dialog.accept()
                spectra, label, unit = window.displayed_spectra()
                self.assertEqual(unit, "S", kind)
                np.testing.assert_allclose(spectra[0], G[::-1], rtol=0.02)  # (the sweep ascending)
                self.assertIn("in siemens", window.processing_text())
                processed, state = window.processed_dataset()
                self.assertEqual(processed.channels[0].unit, "S")
                self.assertNotIn("lockin", state)
                option.check.setChecked(False)
                self.assertEqual(window.displayed_spectra()[2], "V")
            finally:
                close(window)

    def test_grid_without_a_setpoint_in_its_file(self):
        """A grid whose file gives no setpoint (user's file): that of its spectra — their first point and the current
        measured there."""
        data = grid(rows=2)
        data.info = {}
        window = create_data_window(data)
        window.show()
        try:
            window.combo_channel.setCurrentText("LI_Demod_1_X")
            dialog = tick(window)
            choose(dialog, "setpoint")
            self.assertEqual(window.lockin.setpoint_source, "spectra")
            self.assertTrue(dialog.setpoint_note.text().startswith("Not in the file: from the spectra"))
            self.assertAlmostEqual(dialog.edit_bias.value(), BIAS[0])
            self.assertAlmostEqual(dialog.edit_current.value() / CURRENT[0], 1.0, places=5)
            self.assertIn("G = ", dialog.result.text())
            dialog.accept()
            self.assertEqual(window.displayed_spectra()[2], "S")
        finally:
            close(window)


class ProcessActionTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1200, 760)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    def test_process_lockin_calibration(self):
        """Process ▸ Lock-in Calibration, a button of the image and curve tool bars (its own icon): the settings of
        the active window's calibration, enabled only for a window with a dI/dV signal."""
        main = self.main
        action = main.act_lockin
        self.assertFalse(action.icon().isNull())
        self.assertIn(action, main.curve_toolbar.actions())
        self.assertIn(action, [a for group in main._image_tool_groups for a in group])
        main.add_data_window(ImageData(name="topo", source_path=Path("topo"), source_format="test", x_size=1e-9,
                                       y_size=1e-9, channels=[Channel(name="Z", unit="m", data=np.zeros((4, 4)))]))
        APP.processEvents()
        main._update_process_actions()
        self.assertFalse(action.isEnabled())                                 # no dI/dV signal
        main.add_data_window(spectrum())
        APP.processEvents()
        main._update_process_actions()
        self.assertTrue(action.isEnabled())
        window = main.active_data_window()
        action.trigger()
        dialog = window._lockin_dialog
        self.assertIsInstance(dialog, LockinDialog)
        self.assertTrue(window.lockin.check.isChecked())                     # (shown calibrated meanwhile)
        dialog.reject()                                                      # Cancel: off again
        self.assertFalse(window.lockin.check.isChecked())

    def test_button_follows_the_tick_box(self):
        """The button of Lock-in calibration is pressed while the active window's calibration is on, as Bias auto
        offset's follows its tick box (user's report: ticked in an image window, the button not pressed) — ticked in
        the window or by the button, another window made active, a window restored calibrated."""
        main = self.main
        action = main.act_lockin
        self.assertTrue(action.isCheckable())
        didv = 2e-12 * np.ones((8, 8))
        main.add_data_window(ImageData(name="map.sxm", source_path=Path("map.sxm"), source_format="test",
                                       x_size=5e-9, y_size=5e-9,
                                       channels=[Channel(name="LI_Demod_1_X", unit="A", data=didv)],
                                       info={"Bias": (0.1, "V"), "Set point": (1e-10, "A")}))
        APP.processEvents()
        image = main.active_data_window()
        self.assertFalse(action.isChecked())                                 # off at first
        dialog = tick(image)                                                 # ticked in the image window: pressed
        self.assertTrue(action.isChecked())
        dialog.accept()
        self.assertTrue(action.isChecked())
        main.add_data_window(spectrum())                                     # another window, not calibrated
        APP.processEvents()
        window = main.active_data_window()
        self.assertFalse(action.isChecked())
        action.trigger()                                                     # the button: on, its settings
        self.assertTrue(window.lockin.check.isChecked())
        self.assertTrue(action.isChecked())
        window._lockin_dialog.accept()
        action.trigger()                                                     # clicked again: its settings, still on
        self.assertIsInstance(window._lockin_dialog, LockinDialog)
        self.assertTrue(window.lockin.check.isChecked())
        self.assertTrue(action.isChecked())
        window._lockin_dialog.reject()                                       # Cancel: as before (on)
        self.assertTrue(action.isChecked())
        window.lockin.check.setChecked(False)                                # unticked: not pressed
        self.assertFalse(action.isChecked())
        main.mdi.setActiveSubWindow(next(w for w in main.mdi.subWindowList() if w.widget() is image))
        APP.processEvents()
        self.assertTrue(action.isChecked())                                  # the image: still calibrated
        main.open_window_with_state(image.dataset, image.view_state())       # restored calibrated (paste, session)
        APP.processEvents()
        self.assertTrue(main.active_data_window().lockin.active())
        self.assertTrue(action.isChecked())

    def calibrate(self, window, signal: str | None = None) -> None:
        """Calibrated by a factor of 75 nS per unit of the signal: dI/dV of 300…350 pS (shown in pS)."""
        if signal is not None:
            window.combo_channel.setCurrentText(signal)
        dialog = tick(window)
        choose(dialog, "factor")
        dialog.edit_factor.setText("75 nS")
        dialog.edit_factor.editingFinished.emit()
        dialog.accept()

    def test_recalibrate_curves_in_siemens_to_nS(self):
        """Calibrated curves (pS) recalibrated to nS (user's report: nothing seemed to change): the values are the
        same (SI), the new window writes them in nS — its Y axis, kept with its drawn settings."""
        main = self.main
        main.add_data_window(spectrum())
        APP.processEvents()
        window = main.active_data_window()
        self.calibrate(window)
        expected = window.curve(window.dataset.channels[1])[1]
        self.assertLess(float(np.nanmax(expected)), 1e-9)                    # (pS, as the user's)
        original = main_module.RecalibrateDialog.exec
        main_module.RecalibrateDialog.exec = lambda d: (d.page_y.combo_unit.setCurrentText("nS"),
                                                        QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.recalibrate_dialog()
        finally:
            main_module.RecalibrateDialog.exec = original
        new = main.active_data_window()
        self.assertTrue(new.dataset.name.endswith("(recalibrated)"))
        np.testing.assert_allclose(new.curve(new.dataset.channels[0])[1], expected)  # the same values (SI)
        axis = new.plot.getPlotItem().getAxis("left")
        self.assertEqual(axis.labelUnitPrefix + axis.labelUnits, "nS")      # written in nS
        self.assertEqual(axis.tickStrings([3e-10], axis.autoSIPrefixScale * axis.scale, 1e-10), ["0.3"])
        self.assertEqual(new.view_state()["curve_styles"]["0"]["axes"]["left"]["unit"], "nS")  # (kept)
        new.update_plot()                                                    # (drawn again: still nS)
        self.assertEqual(axis.labelUnitPrefix, "n")
        # Curve drawn settings ▸ Unit: the unit shown, kept by OK; another one chosen (user's wish: no automatic
        # prefix there)
        from yispm.gui.curve_style import CurveDrawSettingsDialog, apply_style, axis_units, curve_names
        settings = CurveDrawSettingsDialog(new.plot.curve_style, curve_names(new.plot), units=axis_units(new.plot))
        settings.list_sides.setCurrentRow(SIDES.index("left"))
        self.assertEqual(settings.combo_axis_unit.currentText(), "nS")
        items = [settings.combo_axis_unit.itemText(k) for k in range(settings.combo_axis_unit.count())]
        self.assertIn("µS", items)
        self.assertNotIn("Automatic", items)
        self.assertEqual(settings.settings().axes["left"].unit, "nS")
        settings.combo_axis_unit.setCurrentText("pS")
        apply_style(new.plot, settings.settings())
        self.assertEqual(axis.labelUnitPrefix, "p")
        settings.deleteLater()

    def test_recalibrate_a_calibrated_map_to_nS(self):
        main = self.main
        rng = np.random.default_rng(0)
        image = ImageData(name="map.sxm", source_path=Path("map.sxm"), source_format="test", x_size=5e-9,
                          y_size=5e-9, channels=[Channel(name="Z", unit="m", data=np.zeros((8, 8))),
                                                 Channel(name="LI_Demod_1_X", unit="A",
                                                         data=4e-9 * (1 + 0.1 * rng.standard_normal((8, 8))))])
        main.add_data_window(image)
        APP.processEvents()
        window = main.active_data_window()
        window.combo_channel.setCurrentIndex(1)
        self.calibrate(window)
        self.assertLess(float(np.mean(window.processed_data())), 1e-9)       # (pS)
        original = main_module.ImageRecalibrateDialog.exec
        main_module.ImageRecalibrateDialog.exec = lambda d: (d.page_z.combo_unit.setCurrentText("nS"),
                                                             QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.recalibrate_image_dialog()
        finally:
            main_module.ImageRecalibrateDialog.exec = original
        new = main.active_data_window()
        self.assertEqual(new.map_plot().colorbar_style().unit, "nS")         # the colour bar in nS
        self.assertEqual(new.displayed_quantity()[1], "S")
        np.testing.assert_allclose(new.processed_data(), window.processed_data())

    def test_grid_redimension_and_recalibrate(self):
        """Grid windows: Redimension and Recalibrate (user's wish), of the signal as displayed — calibrated in
        siemens —; recalibrated to nS, the new grid's colour bar and spectrum in nS."""
        main = self.main
        main.add_data_window(grid(rows=4, cols=4))
        APP.processEvents()
        window = main.active_data_window()
        self.assertIsInstance(window, GridWindow)
        main._update_process_actions()
        for key in ("image_redimension", "image_recalibrate"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        self.calibrate(window, "LI_Demod_1_X")
        expected = window.displayed_spectra()[0][0]
        original = main_module.RedimensionImageDialog.exec
        main_module.RedimensionImageDialog.exec = lambda d: (d.spin_rows.setValue(8),
                                                             QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.process_actions["image_redimension"].trigger()
        finally:
            main_module.RedimensionImageDialog.exec = original
        new = main.active_data_window()
        self.assertIsInstance(new, GridWindow)
        self.assertEqual(new.dataset.shape[:2], (8, 8))
        self.assertEqual((new.channel.name, new.unit()), ("LI_Demod_1_X (processed)", "S"))  # calibrated, once
        self.assertFalse(new.lockin.check.isChecked())
        np.testing.assert_allclose(new.displayed_spectra()[0][0], expected, rtol=1e-9)
        main.mdi.setActiveSubWindow(window.parentWidget())
        original = main_module.ImageRecalibrateDialog.exec
        main_module.ImageRecalibrateDialog.exec = lambda d: (d.page_z.combo_unit.setCurrentText("nS"),
                                                             QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.process_actions["image_recalibrate"].trigger()
        finally:
            main_module.ImageRecalibrateDialog.exec = original
        new = main.active_data_window()
        self.assertTrue(new.dataset.name.endswith("(recalibrated)"))
        self.assertEqual(new.map_plot().colorbar_style().unit, "nS")
        axis = new.spectrum.getPlotItem().getAxis("left")
        self.assertEqual(axis.labelUnitPrefix + axis.labelUnits, "nS")
        np.testing.assert_allclose(new.displayed_spectra()[0][0], expected, rtol=1e-9)


if __name__ == "__main__":
    unittest.main()
