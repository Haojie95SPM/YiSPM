# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the tunnelling resistance at the setpoint, shown by the windows of curves on request (a tick box)."""

from __future__ import annotations

import math
import os
import re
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

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui.data_windows import SpectrumWindow, times_ten  # noqa: E402
from yispm.processing import CONDUCTANCE_QUANTUM, tunnelling_resistance  # noqa: E402

BIAS = np.linspace(1.1e-3, -1.1e-3, 221)  # swept down from the setpoint, as the user's Al(111) spectrum


def spectrum(setpoint: tuple | None = (1.1e-3, 2e-7), unit: str = "V", current: bool = True,
             zero: float = 0.0) -> SpectrumData:
    """A spectrum of 181.8 µS (200 nA at 1.1 mV), the file giving ``setpoint`` (V, A) or not (None); ``zero``: a
    bias offset (the current through zero there)."""
    info = {} if setpoint is None else {"Bias": (setpoint[0], "V"), "Set point": (setpoint[1], "A")}
    channels = [Channel(name="LI Demod 1 X", unit="A", data=np.full(BIAS.size, 0.9e-9))]
    if current:
        channels.append(Channel(name="Current", unit="A", data=(BIAS - zero) / 5500.0))
    return SpectrumData(name="PS_Al(111)_241111_340mK_00049.dat", source_path=Path("al.dat"), source_format="test",
                        channels=channels, x=Axis(name="Bias calc", unit=unit, values=BIAS.copy()), info=info)


def shown(label: QtWidgets.QLabel) -> str:
    """The label's text as read (no tags, line breaks as " / ")."""
    return re.sub(r"<[^>]+>", "", label.text().replace("<br>", " / ")).replace("&nbsp;", " ")


class ResistanceTests(unittest.TestCase):
    def test_resistance_and_conductance(self):
        resistance, conductance = tunnelling_resistance(1.1e-3, 2e-7)
        self.assertAlmostEqual(resistance, 5500.0)
        self.assertAlmostEqual(conductance, 1 / 5500.0)
        self.assertAlmostEqual(tunnelling_resistance(-1.1e-3, -2e-7)[0], 5500.0)  # (|V / I|)
        # offsets taken off: the junction's bias V − V₀ and current I − I₀ (a setpoint given as |I|: with the
        # bias's sign, as measured)
        resistance, _ = tunnelling_resistance(-1.2e-3, 2.5e-7, -8.4e-6, 1.179e-9)
        self.assertAlmostEqual(resistance, abs((-1.2e-3 + 8.4e-6) / (-2.5e-7 - 1.179e-9)))
        for bias, current in ((math.nan, 2e-7), (1e-3, math.nan), (0.0, 2e-7), (1e-3, 0.0)):
            with self.assertRaises(ValueError):
                tunnelling_resistance(bias, current)
        self.assertAlmostEqual(CONDUCTANCE_QUANTUM, 7.748091729e-5)

    def test_times_ten(self):
        self.assertEqual(times_ten(6.45e-4), "6.45 × 10⁻⁴")
        self.assertEqual(times_ten(9.9996e-5), "1 × 10⁻⁴")
        self.assertEqual(times_ten(1.234e12), "1.23 × 10¹²")


class WindowTests(unittest.TestCase):
    def open(self, dataset: SpectrumData) -> SpectrumWindow:
        window = SpectrumWindow(dataset)
        window.show()
        APP.processEvents()
        self.addCleanup(window.close)
        return window

    def test_shown_when_ticked_hidden_when_not(self):
        window = self.open(spectrum())
        check, label = window.resistance_check, window.resistance_label
        self.assertTrue(check.isVisibleTo(window))
        self.assertFalse(check.isChecked())                                  # off at first
        self.assertFalse(label.isVisibleTo(window))
        layout = check.parentWidget().layout()                               # (below Lock-in calibration)
        self.assertGreater(layout.indexOf(check), layout.indexOf(window.lockin.check))
        self.assertEqual(layout.indexOf(label), layout.indexOf(check) + 1)
        check.setChecked(True)
        self.assertTrue(label.isVisibleTo(window))
        self.assertEqual(shown(label), "R = 5.5 kΩ / G = 181.8 µS (2.347 G₀) / Setpoint: 1.1 mV, 200 nA")
        self.assertIn("given by the file", label.toolTip())
        self.assertNotIn("first point", label.toolTip())
        self.assertEqual(window.processing_steps(), [])                       # a read-out: the data unchanged
        np.testing.assert_allclose(window.curve(window.dataset.channels[0])[0], BIAS)
        check.setChecked(False)
        self.assertFalse(label.isVisibleTo(window))

    def test_setpoint_from_the_first_point_without_one_in_the_file(self):
        window = self.open(spectrum(setpoint=None))
        self.assertEqual(window.setpoint()[2], "spectra")                     # where the feedback left the tip
        window.resistance_check.setChecked(True)
        self.assertIn("Setpoint (first point): 1.1 mV, 200 nA", shown(window.resistance_label))
        self.assertIn("first point of the sweep", window.resistance_label.toolTip())

    def test_not_offered_without_a_setpoint(self):
        for dataset in (spectrum(setpoint=None, current=False),             # no setpoint, no current
                        spectrum(unit="m")):                                  # not against a voltage
            window = self.open(dataset)
            self.assertFalse(window.resistance_check.isVisibleTo(window))
            window.apply_view_state({"resistance": True})                    # (a saved state: not applied)
            self.assertFalse(window.resistance_check.isChecked())

    def test_kept_by_the_display_settings(self):
        window = self.open(spectrum())
        self.assertNotIn("resistance", window.view_state())
        window.resistance_check.setChecked(True)
        state = window.view_state()
        self.assertIs(state["resistance"], True)
        again = self.open(spectrum())
        again.apply_view_state(state)                                         # (copy / paste, sessions)
        self.assertTrue(again.resistance_check.isChecked())
        self.assertTrue(again.resistance_label.isVisibleTo(again))

    def test_with_the_x_axis_auto_offset(self):
        """Bias auto offset on: the junction's bias is the setpoint's less the bias offset."""
        window = self.open(spectrum(zero=20e-6))                             # the current through zero at 20 µV
        window.resistance_check.setChecked(True)
        self.assertIn("R = 5.5 kΩ", shown(window.resistance_label))
        window.x_offset_check.setChecked(True)
        self.assertAlmostEqual(window.x_offset(), 20e-6, delta=1e-8)
        self.assertAlmostEqual(window.resistance()[0], (1.1e-3 - 20e-6) / 2e-7, delta=0.5)
        text = shown(window.resistance_label)
        self.assertIn("R = 5.4 kΩ", text)
        self.assertIn("(offsets taken off)", text)
        self.assertIn("Bias auto offset is on", window.resistance_label.toolTip())
        window.x_offset_check.setChecked(False)
        self.assertNotIn("offsets", shown(window.resistance_label))


if __name__ == "__main__":
    unittest.main()
