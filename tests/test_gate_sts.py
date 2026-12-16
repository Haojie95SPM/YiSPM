# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Gate dependent STS analysis: gate voltages from file names and headers, the gate map,
formulas, derivatives, the gate window and its tools, and opening gate windows from the data browser."""

from __future__ import annotations

import math
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.core.units import format_quantity  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.gate_dialog import GateMapDialog, natural_key, series_name  # noqa: E402
from yispm.gui.gate_window import GateCalibrationDialog, GateWindow, cut_colour, nice_ticks  # noqa: E402
from yispm.gui.line_window import LineWindow  # noqa: E402
from yispm.gui.map_tools import MapMeasurement  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing.gate import (DIELECTRICS, ELEMENTARY_CHARGE, EPSILON_0, GATE_FORMAT, HBAR,  # noqa: E402
                                    DielectricLayer, GateStack, compile_formula, filename_pattern, gate_derivative,
                                    gate_from_filename, gate_from_header, gate_map, gates_from_filenames,
                                    header_gate_keys, is_gate_map, similar_files)

LEVER = 0.004  # the synthetic level moves by 4 mV per volt of gate


def write_series(folder: Path, gates, points: int = 301, header: bool = True, backward: bool = True) -> list[Path]:
    """Nanonis bias spectroscopy files "STS_Vg-40V_000.dat"...: a level at V = LEVER × Vg on a background, measured a
    minute apart (their modification times in that order: the data browser lists them by date)."""
    paths = []
    start = time.time() - 3600
    for k, vg in enumerate(gates):
        v = np.linspace(-0.5, 0.5, points)
        didv = 1e-9 * (0.3 + np.exp(-(v - LEVER * vg) ** 2 / 0.0006))
        lines = ["Experiment\tbias spectroscopy\t"] + ([f"Gate>Voltage (V)\t{vg:.6E}\t"] if header else [])
        names = "Bias calc (V)\tCurrent (A)\tLI Demod 1 X (A)" + ("\tLI Demod 1 X [bwd] (A)" if backward else "")
        lines += ["[DATA]", names]
        for a, b in zip(v, didv):
            row = f"{a:.8E}\t{a * 1e-9:.8E}\t{b:.8E}" + (f"\t{1.1 * b:.8E}" if backward else "")
            lines.append(row)
        path = folder / f"STS_Vg{vg:+g}V_{k:03d}.dat"
        path.write_text("\n".join(lines) + "\n")
        os.utime(path, (start + 60 * k, start + 60 * k))
        paths.append(path)
    return paths


def spectrum(name: str, x, y, unit: str = "S", direction: str = "") -> SpectrumData:
    return SpectrumData(name=name, source_path=Path(name), source_format="test", x=Axis(name="Bias", unit="V",
                                                                                         values=np.asarray(x, float)),
                        channels=[Channel(name="dIdV", unit=unit, data=np.asarray(y, float), direction=direction)])


def settle() -> None:
    """The events waiting handled, a few times over: what was changed just before laid out (the windows as shown)."""
    for _ in range(3):
        APP.processEvents()


def gate_dataset(gates, points: int = 41) -> GridData:
    v = np.linspace(-1.0, 1.0, points)
    gates = np.asarray(gates, dtype=float)
    data = 1e-9 * (2.0 * v[np.newaxis, :] + 3.0 * gates[:, np.newaxis])  # dI/dV = 2 nS/V · V + 3 nS/V · Vg
    return GridData(name="gate.dat", source_path=Path("gate.dat"), source_format=GATE_FORMAT,
                    channels=[Channel(name="dIdV", unit="S", data=data[np.newaxis])],
                    sweep=Axis(name="Bias", unit="V", values=v), line_axis=Axis(name="Gate", unit="V", values=gates))


class GateValueTests(unittest.TestCase):
    def test_gate_from_file_names(self):
        for name, value in (("STS_Vg-10V_003.dat", -10.0), ("gate=2.5mV.dat", 2.5e-3), ("sample_-3V_gate.dat", -3.0),
                            ("Vg_+12.dat", 12.0), ("didv_gate 1.5 V.dat", 1.5), ("spec_vg=-0.25.dat", -0.25)):
            with self.subTest(name=name):
                self.assertAlmostEqual(gate_from_filename(name), value)
        self.assertIsNone(gate_from_filename("STS_5K_001.dat"))           # a temperature, not a gate voltage
        self.assertIsNone(gate_from_filename("topography_003.dat"))       # no "gate" in the name
        # the number that changes from name to name (no "gate" written)
        self.assertEqual(gates_from_filenames(["spec_-1.5.dat", "spec_0.dat", "spec_2.dat"]), [-1.5, 0.0, 2.0])
        self.assertEqual(gates_from_filenames(["Pb_4K_m10V.dat", "Pb_4K_5V.dat", "Pb_4K_20V.dat"]), [10.0, 5.0, 20.0])
        self.assertEqual(gates_from_filenames(["run_01_+1V.dat", "run_02_-1V.dat"]), [1.0, -1.0])
        self.assertIsNone(gates_from_filenames(["a.dat", "b.dat"]))       # nothing changes

    def test_gate_from_headers(self):
        header = {"Experiment": "bias spectroscopy", "Gate>Voltage (V)": "-1.000E+1", "Bias>Bias (V)": "0.1"}
        self.assertEqual(gate_from_header(header, "Gate>Voltage (V)"), -10.0)
        self.assertEqual(gate_from_header(header, "Voltage"), -10.0)       # the last part of the key, no unit
        self.assertEqual(gate_from_header({"Instrument": {"Back gate": "500 mV"}}, "Back gate"), 0.5)
        self.assertIsNone(gate_from_header(header, "Gate>Frequency"))
        with tempfile.TemporaryDirectory() as folder:  # a text file whose header the reader does not keep
            path = Path(folder) / "curve.txt"
            path.write_text("# Sample: graphene\n# Gate Voltage = 3.5 V\n0.1 0.2\n0.2 0.3\n")
            self.assertEqual(gate_from_header({}, "Gate Voltage", path), 3.5)
        headers = [{"Gate>Voltage (V)": str(g), "Bias>Bias (V)": "0.1", "Temperature (K)": str(4 + 0.01 * g),
                    "Date": f"1{g + 2}.10.2026 12:00:00"} for g in (-1, 0, 2)]  # (a date changes too: not offered)
        self.assertEqual(header_gate_keys(headers), ["Gate>Voltage (V)", "Temperature (K)"])  # gate-like first

    def test_similar_files(self):
        self.assertEqual(filename_pattern("STS_Vg-10V_003.dat"), filename_pattern("STS_Vg+20V_017.dat"))
        self.assertNotEqual(filename_pattern("STS_Vg-10V_003.dat"), filename_pattern("Map_Vg-10V_003.dat"))
        listed = [Path(n) for n in ("STS_Vg-10V_003.dat", "STS_Vg0V_004.dat", "image_001.sxm", "Map_Vg-10V_1.dat",
                                    "STS_Vg+5V_005.dat")]
        self.assertEqual([p.name for p in similar_files([listed[1]], listed)],
                         ["STS_Vg-10V_003.dat", "STS_Vg0V_004.dat", "STS_Vg+5V_005.dat"])
        self.assertEqual(sorted(["Vg+10V.dat", "Vg-10V.dat", "Vg+2V.dat"], key=natural_key),
                         ["Vg-10V.dat", "Vg+2V.dat", "Vg+10V.dat"])
        self.assertEqual(series_name([Path("STS_Vg-10V_003.dat"), Path("STS_Vg+5V_005.dat")]), "STS_Vg (gate map)")


class GateMapTests(unittest.TestCase):
    def test_common_bias_axis_order_and_replicates(self):
        a = spectrum("a", np.linspace(-1.0, 1.0, 101), np.full(101, 1.0))
        b = spectrum("b", np.linspace(-0.8, 1.2, 201), np.full(201, 2.0))
        c = spectrum("c", np.linspace(-1.0, 0.9, 151), np.full(151, 3.0))
        d = spectrum("d", np.linspace(-1.0, 1.0, 101), np.full(101, 5.0))  # (at the gate of a: averaged with it)
        line = gate_map([a, b, c, d], [5.0, -2.0, 0.0, 5.0])
        self.assertTrue(is_gate_map(line) and line.is_line)
        np.testing.assert_allclose(line.line_axis.values, [-2.0, 0.0, 5.0])  # rising gate
        bias = line.sweep.values
        self.assertAlmostEqual(bias[0], -0.8)                                 # the range common to all
        self.assertAlmostEqual(bias[-1], 0.9)
        self.assertEqual(len(bias), 110)  # the median of the points the files have there (86, 171, 135, 86)
        np.testing.assert_allclose(line.channels[0].data[0, :, 10], [2.0, 3.0, 3.0])  # b, c, mean of a and d
        self.assertIn("averaged", " ".join(str(v) for v in line.info.values()))
        self.assertEqual(line.metadata[GATE_FORMAT]["Files per gate"], [1, 1, 2])

    def test_channels_directions_and_gaps(self):
        x = np.linspace(-1, 1, 21)
        y = np.ones(21)
        holed = y.copy()
        holed[8:12] = np.nan  # (a stretch not measured: blank, not bridged)
        first = SpectrumData(name="a", source_path=Path("a"), source_format="t", x=Axis(name="Bias", unit="V", values=x),
                             channels=[Channel(name="LI", unit="S", data=y, direction="forward"),
                                       Channel(name="LI", unit="S", data=2 * y, direction="backward"),
                                       Channel(name="Z", unit="m", data=y)])
        second = SpectrumData(name="b", source_path=Path("b"), source_format="t", x=Axis(name="Bias", unit="V", values=x),
                              channels=[Channel(name="LI", unit="S", data=holed, direction="forward"),
                                        Channel(name="LI", unit="S", data=2 * y, direction="backward")])
        line = gate_map([first, second], [0.0, 1.0])
        self.assertEqual([c.label for c in line.channels], ["LI (forward)", "LI (backward)"])  # Z: not in both
        self.assertTrue(any("Z" in str(v) and "left out" in str(v) for v in line.info.values()))
        row = line.channels[0].data[0, 1]
        self.assertTrue(np.isnan(row[9:11]).all() and np.isfinite(row[:8]).all())
        with self.assertRaises(ValueError):
            gate_map([first, second], [1.0, 1.0])                          # one gate voltage only
        with self.assertRaises(ValueError):
            gate_map([spectrum("a", [0, 1], [1, 1]), spectrum("b", [2, 3], [1, 1])], [0, 1])  # no common bias
        z_sweep = SpectrumData(name="z", source_path=Path("z"), source_format="t", x=Axis(name="Z", unit="m",
                                                                                          values=x), channels=[])
        with self.assertRaises(ValueError):
            gate_map([first, z_sweep], [0, 1])                             # other sweep quantity

    def test_formulas(self):
        formula = compile_formula("(x - 0.8) * 7.2")
        np.testing.assert_allclose(formula(np.array([0.8, 1.8])), [0.0, 7.2])
        np.testing.assert_allclose(compile_formula("max(abs(x), 2) + round(pi, 2)")(np.array([-3.0, 1.0])),
                                   [6.14, 5.14])
        np.testing.assert_allclose(compile_formula("log10(x) ** 2")(np.array([10.0, 100.0])), [1.0, 4.0])
        for bad in ("import os", "x.__class__", "foo(x)", "__import__('os')", "x if x else 1", "'a'"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compile_formula(bad)
        with self.assertRaises(ValueError):
            compile_formula("sqrt(x)")(np.array([4.0, -1.0]))               # no value at x = -1

    def test_derivatives(self):
        gates, bias = np.array([-1.0, 0.0, 2.0]), np.linspace(-1, 1, 11)
        data = 2.0 * bias[np.newaxis] + 3.0 * gates[:, np.newaxis]
        along, name, unit = gate_derivative(data, gates, bias, "gate", "dIdV", "S")
        np.testing.assert_allclose(along, 3.0)
        self.assertEqual((name, unit), ("d(dIdV)/d(Gate)", "S/V"))
        shuffled = np.array([2, 0, 1])                                      # (any order of the gate voltages)
        np.testing.assert_allclose(gate_derivative(data[shuffled], gates[shuffled], bias, "gate", "y", "")[0], 3.0)
        magnitude, name, unit = gate_derivative(data, gates, bias, "gradient", "dIdV", "S")
        np.testing.assert_allclose(magnitude, math.hypot(2.0, 3.0))
        self.assertEqual((name, unit), ("|∇(dIdV)|", "S/V"))
        self.assertEqual(gate_derivative(data, gates, bias, "gradient", "y", "S", ("n", "cm⁻²"))[2], "")  # mixed
        self.assertEqual(list(nice_ticks(-293.8, 282.2)), [-200.0, 0.0, 200.0])
        self.assertEqual(list(nice_ticks(0.0, 1.0)), [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def window(self, dataset) -> GateWindow:
        window = create_data_window(dataset)
        window.resize(1180, 720)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class GateWindowTests(_Windows):
    def test_opens_as_a_gate_window_bias_along_x(self):
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        self.assertIsInstance(w, GateWindow)
        self.assertIsInstance(w, LineWindow)                                # every line window tool works on it
        self.assertTrue(w.swapped)                                          # bias along X, gate along Y
        (x, x_name, _), (y, y_name, _) = w.map_axes()
        self.assertEqual((x_name, y_name), ("Bias", "Gate"))
        self.assertFalse(w.uneven_gates())
        self.assertEqual(w.map.data.shape, (5, 41))
        self.assertFalse(w.map.plot.vb.state["aspectLocked"])               # the map fills its room
        self.assertFalse(w.map.scale_bar.show)
        self.assertIsInstance(create_data_window(dataclass_line(gate_dataset([0, 1]))), LineWindow)
        map_width, cuts_width = w.map.parentWidget().sizes()                # the map wider than the cuts
        self.assertAlmostEqual(map_width / (map_width + cuts_width), 708 / (708 + 391), delta=0.01)

    def test_uneven_gate_voltages_at_their_places(self):
        gates = [-40.0, -10.0, 0.0, 2.0, 4.0, 40.0]
        w = self.window(gate_dataset(gates))
        self.assertTrue(w.uneven_gates())
        rows = w.map.data.shape[0]
        self.assertEqual(rows, 41)                                          # 80 V in steps of 2 V
        for gate in gates:  # the pixel at each gate voltage shows that spectrum
            row, col = w.map.pixel_coordinates(QtCore.QPointF(0.0, gate))
            index, _ = w._indices(int(round(row)), int(round(col)))
            self.assertEqual(w.r[index], gate)
        for gate, nearest in ((24.0, 40.0), (20.0, 4.0)):                  # between 4 and 40 V: the nearer one
            row, col = w.map.pixel_coordinates(QtCore.QPointF(0.0, gate))
            self.assertEqual(w.r[w._indices(int(round(row)), 0)[0]], nearest)
        np.testing.assert_allclose(w.data[:, 20], 3e-9 * np.array(gates), atol=1e-18)  # the cuts: the spectra
        (s0, s1), _ = w._region_indices([0, 9, 0, 41])                      # the top 9 rows: 24 … 40 V
        self.assertEqual((s0, s1), (5, 6))
        (s0, s1), _ = w._region_indices([18, 41, 0, 41])                    # 4 V and below
        self.assertEqual((s0, s1), (0, 5))

    def test_gate_recalibration_and_second_axis(self):
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        w.select(i_pos=3)                                                   # the spectrum at +1 V
        w.set_gate_calibration("(x + 3) * 2", "n", "10^12 cm^-2")
        np.testing.assert_allclose(w.r, [2.0, 4.0, 6.0, 8.0, 10.0])
        self.assertEqual((w.r_name, w.r_unit), ("n", "10^12 cm^-2"))
        w.set_gate_calibration("-x")                                        # falling: the spectra the other way round
        np.testing.assert_allclose(w.r, [-2.0, -1.0, 0.0, 1.0, 2.0])
        self.assertEqual(w.r[w.i_pos], -1.0)                                # still the spectrum measured at +1 V
        np.testing.assert_allclose(w.data[:, 20], 3e-9 * np.array([2.0, 1.0, 0.0, -1.0, -2.0]), atol=1e-18)
        self.assertIn("gate axis = -x", w.processing_text())
        with self.assertRaises(ValueError):
            w.set_gate_calibration("x ** 2")                                # two gate voltages, one value
        np.testing.assert_allclose(w.r, [-2.0, -1.0, 0.0, 1.0, 2.0])        # unchanged
        w.set_gate_calibration("x")
        w.set_second_axis("(x - 0.5) * 10", "n", "10^12 cm^-2", True, hide_gate=True)
        APP.processEvents()
        axis = w.map.plot.getAxis("right")                                  # (the gate along Y: on the right)
        ticks = axis._tickLevels[0]
        self.assertTrue(ticks)
        for position, text in ticks:  # each round value where the gate gives it
            self.assertAlmostEqual((position - 0.5) * 10, float(text), places=6)
        self.assertEqual(axis.labelText, "n (10^12 cm^-2)")
        self.assertFalse(w.map.plot.getAxis("left").style["showValues"])    # the gate axis without numbers
        w.set_swapped(False)
        APP.processEvents()
        self.assertTrue(w.map.plot.getAxis("top")._tickLevels[0])           # gate along X: on top
        self.assertFalse(w.map.plot.getAxis("right").style["showValues"])   # (the right one a frame again)
        w.set_second_axis("x", shown=False)
        self.assertTrue(w.map.plot.getAxis("bottom").style["showValues"])

    def test_no_signal_recalibration_derivatives_and_cuts(self):
        """No Recalibrate dI/dV (the Lock-in calibration (S) tick box instead): a window saved with one shows the
        signal as measured.  No Derivative box, Axis origin, Data readout, Measure data nor the cuts' own Smooth and
        Derivative in the window (user's wish: the tool bars' instead): a window saved with the derivative along the
        gate shows the map's (Derivative advanced, in the gate's units); the cuts, in two graphs of one height."""
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        self.assertFalse(hasattr(w, "btn_signal_cal"))
        buttons = [b.text() for b in w.findChildren(QtWidgets.QPushButton)]
        self.assertNotIn("Recalibrate dI/dV...", buttons)
        self.assertNotIn("Measure data", buttons)
        checks = [c.text() for c in w.findChildren(QtWidgets.QCheckBox)]
        for text in ("Data readout", "Axis origin", "Smooth", "Derivative"):
            self.assertNotIn(text, checks)
        self.assertNotIn("Derivative:", [label.text() for label in w.findChildren(QtWidgets.QLabel)])
        self.assertFalse(hasattr(w.spectrum, "cut_box"))                    # (no row of tools above the cuts)
        measured = np.array(w.data)
        w.apply_view_state({**w.view_state(), "signal_calibration": {"formula": "x * 2 + 1", "input_unit": "nS",
                                                                     "label": "G", "unit": "nS"}})
        np.testing.assert_allclose(w.data, measured)
        self.assertEqual((w.label, w.unit), ("dIdV", "S"))
        self.assertNotIn("signal_calibration", w.view_state())
        old = {**w.view_state(), "gate_derivative": "gate", "axis_origin": True,  # (saved before)
               "cut_smooth": {"gate": True, "bias": False}, "cut_derivative": {"pos": True, "sweep": True}}
        w.apply_view_state(old)
        self.assertEqual(len(w.history), 1)                                 # the map's derivative along the gate
        np.testing.assert_allclose(w.data, 3e-9, rtol=1e-6)
        self.assertEqual((w.label, w.unit), ("d(dIdV)/d(Gate)", "S/V"))
        for key in ("gate_derivative", "axis_origin", "cut_smooth", "cut_derivative"):
            self.assertNotIn(key, w.view_state())
        w.set_history([])
        sizes = None
        for mode, gate_shown, bias_shown in (("both", True, True), ("pos", True, False), ("sweep", False, True),
                                             ("multi_pos", True, False), ("multi_sweep", False, True)):
            w.set_cut_mode(mode)
            APP.processEvents()
            self.assertEqual(w.combo_cuts.currentText(), {"pos": "At fixed gate", "sweep": "At fixed bias",
                                                          "multi_pos": "Multiple at fixed gate",
                                                          "multi_sweep": "Multiple at fixed bias"}.get(mode, "Both"))
            # both graphs in every mode, at the same sizes (the same layout); a kind not chosen: its graph empty
            self.assertTrue(w.spectrum.isVisibleTo(w) and w.profile.isVisibleTo(w))
            sizes = sizes or w.cuts.sizes()
            self.assertEqual(w.cuts.sizes(), sizes)
            self.assertLessEqual(abs(sizes[0] - sizes[1]), 1)                # (one height: user's wish)
            self.assertIs(w.cuts.widget(0), w.spectrum)                      # (at a fixed gate on top)
            for kind, plot, on in (("pos", w.spectrum, gate_shown), ("sweep", w.profile, bias_shown)):
                drawn = [c for c in plot.getPlotItem().listDataItems() if c.getData()[0] is not None
                         and len(c.getData()[0])]
                self.assertEqual(bool(drawn), on, (mode, kind))
                if not on:
                    self.assertTrue(plot.getPlotItem().titleLabel.text.startswith("No cut"))
            self.assertEqual(w.cursor_pos.isVisible(), gate_shown)
            self.assertEqual(w.cursor_sweep.isVisible(), bias_shown)
            self.assertFalse(w.profile_marker.isVisible() and not bias_shown)  # (no marker in an empty graph)
        w.set_cut_mode("off")
        self.assertFalse(w.cuts.isVisibleTo(w))

    @staticmethod
    def y_range(plot) -> tuple[float, float]:
        box = plot.getPlotItem().getViewBox()
        box.updateAutoRange()  # (pyqtgraph: at the next paint)
        return tuple(box.viewRange()[1])

    def assert_fits(self, plot, low: float, high: float) -> None:
        """The Y axis of ``plot`` on the curve from ``low`` to ``high``: all of it, within round values."""
        shown_low, shown_high = self.y_range(plot)
        self.assertLessEqual(shown_low, low + 1e-15)
        self.assertGreaterEqual(shown_high, high - 1e-15)
        self.assertLessEqual(shown_high - shown_low, 2 * (high - low))

    def test_cut_y_axis_fits_the_curve_shown(self):
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        w.spectrum.getPlotItem().setYRange(-50e-9, 50e-9)                   # a mouse zoom: auto range off
        w.profile.getPlotItem().setYRange(-50e-9, 50e-9)
        w.select(i_pos=4, i_sweep=40)                                       # Vg = 2 V, V = 1 V
        self.assert_fits(w.spectrum, 4e-9, 8e-9)                            # 2 nS/V · V + 6 nS
        self.assert_fits(w.profile, -4e-9, 8e-9)                            # 2 nS + 3 nS/V · Vg
        w.select(i_pos=0)                                                   # dragged on: Vg = −2 V
        self.assert_fits(w.spectrum, -8e-9, -4e-9)
        state = w.view_state()                                              # (a window made of this one: Smooth)
        state["spectrum_range"] = [[-1.0, 1.0], [-1e-6, 1e-6]]
        other = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        other.apply_view_state(state)
        self.assert_fits(other.spectrum, -8e-9, -4e-9)                      # not the range of the other window
        from yispm.gui.curve_style import CurveStyle, ScaleStyle
        style = CurveStyle()
        style.scale["y"] = ScaleStyle(mode="user", minimum=-20e-9, maximum=20e-9)
        w.spectrum.curve_style = style                                      # Graph settings: a range of its own
        w.select(i_pos=3)
        np.testing.assert_allclose(self.y_range(w.spectrum), (-20e-9, 20e-9))

    def test_map_derivative_of_the_image_tool_bar_in_axis_units(self):
        from yispm.gui.gate_window import CONVENTIONAL_Y
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        before = np.array(w.data)
        w.apply_step("derivative")                                          # along X: the bias
        np.testing.assert_allclose(w.data, 2e-9)                            # 2 nS/V, not per pixel
        self.assertEqual((w.label, w.unit), ("d(dIdV)/d(Bias)", "S/V"))
        self.assertEqual(w._cut_labels["pos"], ("d(dIdV)/d(Bias)", "S/V"))  # the cuts follow
        self.assertIn("map derivative along bias", w.processing_text())
        w.swap_axes()                                                       # gate along X: still along the bias
        self.assertEqual(w.history, [CONVENTIONAL_Y])
        np.testing.assert_allclose(w.data, 2e-9)
        self.assertEqual(w.label, "d(dIdV)/d(Bias)")
        self.assertIn("map derivative along bias", w.processing_text())
        w.swap_axes()
        self.assertEqual(w.history, ["derivative"])
        self.assertTrue(w.undo_last())
        np.testing.assert_allclose(w.data, before)
        self.assertEqual((w.label, w.unit), ("dIdV", "S"))
        w.apply_step({"step": "derivative_advanced", "interval": "points", "value": 3, "model": "linear",
                      "direction": "y"})                                    # along Y: the gate
        np.testing.assert_allclose(w.data, 3e-9)
        self.assertEqual((w.label, w.unit), ("d(dIdV)/d(Gate)", "S/V"))
        self.assertIn("map derivative advanced along gate (linear fit, interval 3 points)", w.processing_text())
        w.set_gate_calibration("x * 2", "Vg2", "V")                         # per volt of the axis shown
        np.testing.assert_allclose(w.data, 1.5e-9)
        self.assertEqual(w.label, "d(dIdV)/d(Vg2)")
        state = w.view_state()
        other = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        other.apply_view_state(state)                                       # (sessions, copies)
        np.testing.assert_allclose(other.data, 1.5e-9)
        self.assertEqual(other.label, "d(dIdV)/d(Vg2)")

    @staticmethod
    def click_map(w, x: float, y: float, button) -> None:
        """A click on the map at (x, y) in axis units, as the mouse makes it (moved there first: hover) — on the map as
        it is drawn when each event comes: what was changed just before (a legend, a title) laid out first, as it is
        on the screen before the user can click (with other fonts — macOS' — the map may still move then)."""
        plot = w.map
        viewport = plot.viewport()
        settle()
        for kind, pressed, held in ((QtCore.QEvent.Type.MouseMove, QtCore.Qt.MouseButton.NoButton,
                                     QtCore.Qt.MouseButton.NoButton),
                                    (QtCore.QEvent.Type.MouseButtonPress, button, button),
                                    (QtCore.QEvent.Type.MouseButtonRelease, button, QtCore.Qt.MouseButton.NoButton)):
            point = QtCore.QPointF(plot.mapFromScene(plot.plot.vb.mapViewToScene(QtCore.QPointF(x, y))))
            QtWidgets.QApplication.sendEvent(viewport, QtGui.QMouseEvent(
                kind, point, viewport.mapToGlobal(point.toPoint()).toPointF(), pressed, held,
                QtCore.Qt.KeyboardModifier.NoModifier))
            QtCore.QThread.msleep(30)  # (pyqtgraph drops mouse moves closer together than its rate limit)
            APP.processEvents()
        APP.processEvents()

    @staticmethod
    def drag_map(w, start: tuple[float, float], end: tuple[float, float]) -> None:
        """A drag on the map with the left button from ``start`` to ``end`` (axis units), as the mouse makes it (on the
        map laid out first: see :meth:`click_map`)."""
        plot, viewport = w.map, w.map.viewport()
        settle()
        left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton

        def at(x, y):
            return QtCore.QPointF(plot.mapFromScene(plot.plot.vb.mapViewToScene(QtCore.QPointF(x, y))))

        a, b = at(*start), at(*end)
        steps = [(QtCore.QEvent.Type.MouseMove, a, none, none), (QtCore.QEvent.Type.MouseButtonPress, a, left, left)]
        steps += [(QtCore.QEvent.Type.MouseMove, a + (b - a) * t, none, left) for t in (0.3, 0.6, 1.0)]
        steps += [(QtCore.QEvent.Type.MouseButtonRelease, b, left, none)]
        for kind, point, pressed, held in steps:
            QtWidgets.QApplication.sendEvent(viewport, QtGui.QMouseEvent(
                kind, point, viewport.mapToGlobal(point.toPoint()).toPointF(), pressed, held,
                QtCore.Qt.KeyboardModifier.NoModifier))
            QtCore.QThread.msleep(30)
            APP.processEvents()

    def test_multiple_cuts_move_once_chosen(self):
        """Multiple line cuts: a cut's line moves only once chosen (a click on it: drawn solid and thicker), the others
        stay — a drag on them or a click on the map moves nothing (no move by mistake)."""
        gates = [-2.0, -1.0, 0.0, 1.0, 2.0]
        w = self.window(gate_dataset(gates))
        w.set_cut_mode("multi_both")                                        # gate cuts at 0 and 1 V, bias at 0, 0.5 V
        extra = w.extra_cuts["pos"][0]
        lines = [w.cursor_pos, w.cursor_sweep, extra.line, w.extra_cuts["sweep"][0].line]
        self.assertIsNone(w.active_line)                                    # none chosen at first:
        self.assertFalse(any(line.movable for line in lines))               # none moves
        before = (w.i_pos, w.i_sweep, extra.index)
        self.drag_map(w, (w.v[10], gates[3]), (w.v[10], gates[4] - 0.1))     # a drag on a line not chosen
        self.assertEqual((w.i_pos, w.i_sweep, extra.index), before)        # nothing moved
        self.click_map(w, w.v[10], gates[3], QtCore.Qt.MouseButton.LeftButton)  # a click on it: chosen
        self.assertIs(w.active_line, extra.line)
        self.assertTrue(extra.line.movable)
        self.assertFalse(w.cursor_pos.movable or w.cursor_sweep.movable)
        self.assertEqual((extra.line.pen.widthF(), extra.line.pen.style()), (3.5, QtCore.Qt.PenStyle.SolidLine))
        self.assertEqual(w.cursor_pos.pen.style(), QtCore.Qt.PenStyle.DashLine)
        self.assertEqual((w.i_pos, w.i_sweep), before[:2])                 # (the map's click: no cut moved)
        self.drag_map(w, (w.v[10], gates[3]), (w.v[10], gates[4] - 0.1))     # chosen: it moves
        self.assertEqual(extra.index, 4)
        self.assertEqual((w.i_pos, w.i_sweep), before[:2])
        w._arrow(0, -1)                                                     # an arrow key: the cut chosen, one gate
        self.assertEqual(extra.index, 3)
        w._arrow(1, 0)                                                      # (along bias: not this cut's way)
        self.assertEqual((w.i_pos, w.i_sweep, extra.index), (*before[:2], 3))
        self.click_map(w, w.v[5], gates[1], QtCore.Qt.MouseButton.LeftButton)  # a click beside: none chosen
        self.assertIsNone(w.active_line)
        self.assertFalse(extra.line.movable)
        self.assertEqual((w.i_pos, w.i_sweep), before[:2])                 # (and nothing moved)
        w._arrow(0, 1)
        self.assertEqual(extra.index, 3)                                    # (none chosen: the keys move nothing)
        self.click_map(w, w.v[10], gates[2], QtCore.Qt.MouseButton.LeftButton)  # the window's own cut, chosen...
        self.assertIs(w.active_line, w.cursor_pos)
        self.click_map(w, w.v[10], gates[2], QtCore.Qt.MouseButton.LeftButton)  # ...a click again: no longer
        self.assertIsNone(w.active_line)
        self.click_map(w, w.v[7], gates[1], QtCore.Qt.MouseButton.RightButton)  # a cut added: chosen at once?
        self.assertIsNone(w.active_line)                                    # (one of each kind added: none)
        w.set_cut_mode("multi_pos")
        self.click_map(w, w.v[7], gates[0] + 0.2, QtCore.Qt.MouseButton.RightButton)
        self.assertIs(w.active_line, w.extra_cuts["pos"][-1].line)          # (the one cut added: chosen)
        w.set_cut_mode("both")                                              # one cut each: they move as before
        self.assertTrue(w.cursor_pos.movable and w.cursor_sweep.movable)
        self.assertIsNone(w.active_line)
        w.map.clicked.emit(0, 0)
        self.assertNotEqual((w.i_pos, w.i_sweep), before[:2])               # (a click on the map moves them)

    def test_multiple_line_cuts(self):
        gates = [-2.0, -1.0, 0.0, 1.0, 2.0]
        w = self.window(gate_dataset(gates))
        self.assertEqual(w.cut_indices("pos"), [w.i_pos])                  # one cut of each kind at first
        w.set_cut_mode("multi_both")
        self.assertEqual(w.combo_cuts.currentText(), "Multiple (both)")
        self.assertEqual((len(w.cut_indices("pos")), len(w.cut_indices("sweep"))), (2, 2))  # two of each at first
        self.assertFalse(w.map.plot.vb.menuEnabled())                       # a right click adds a cut
        curves = w.spectrum.getPlotItem().listDataItems()
        self.assertEqual(len(curves), 2)                                    # in the same graph
        for curve, index in zip(curves, w.cut_indices("pos")):
            np.testing.assert_allclose(curve.getData()[1], w.data[index])   # each the spectrum at its gate
            self.assertEqual(curve.name(), f"Gate = {format_quantity(gates[index], 'V', 4)}")
        legend = w.spectrum.getPlotItem().legend
        self.assertTrue(legend.isVisible() and len(legend.items) == 2)
        self.assertEqual(w.cursor_pos.pen.color(), cut_colour(0))            # each cut in its colour
        self.assertEqual(w.extra_cuts["pos"][0].line.pen.color(), cut_colour(1))
        self.assertEqual(curves[1].opts["pen"].color(), cut_colour(1))
        self.assertTrue(w.spectrum.getPlotItem().titleLabel.text.startswith("At 2 values of Gate"))
        self.assertEqual((w.cut_indices("pos"), w.cut_indices("sweep")), ([2, 3], [20, 30]))
        # a right click on the map: one more cut of each kind there; one per gate voltage at most
        self.click_map(w, w.v[5], gates[1], QtCore.Qt.MouseButton.RightButton)
        self.assertEqual((w.cut_indices("pos"), w.cut_indices("sweep")), ([2, 3, 1], [20, 30, 5]))
        self.assertFalse(w.add_cut("pos", 1))                              # one there already
        for index in range(5):
            w.add_cut("pos", index)
        self.assertEqual(sorted(w.cut_indices("pos")), [0, 1, 2, 3, 4])    # every gate voltage, no more
        self.assertEqual(len(w.spectrum.getPlotItem().listDataItems()), 5)
        # a right click on a cut removes it (not a new cut there)
        removed = next(e for e in w.extra_cuts["pos"] if e.index == 1)
        self.click_map(w, w.v[25], gates[1], QtCore.Qt.MouseButton.RightButton)
        self.assertNotIn(removed, w.extra_cuts["pos"])
        self.assertEqual(sorted(w.cut_indices("pos")), [0, 2, 3, 4])
        self.assertEqual(len(w.cut_indices("sweep")), 3)
        # dragged: the curve of the gate voltage nearest
        extra = next(e for e in w.extra_cuts["pos"] if e.index == 3)
        extra.line.setValue(gates[1] + 0.2)
        self.assertEqual(extra.index, 1)
        np.testing.assert_allclose(extra.curve.getData()[1], w.data[1])
        first_extra = w.extra_cuts["pos"][0].index
        self.assertTrue(w.remove_cut("pos"))                               # the first one: the next takes its place
        self.assertEqual(w.i_pos, first_extra)
        while w.extra_cuts["pos"]:
            w.remove_cut("pos", w.extra_cuts["pos"][0])
        self.assertFalse(w.remove_cut("pos"))                              # the last one stays
        w.add_cut("pos", (w.i_pos + 2) % 5)
        # Edit ▸ Copy: a column each
        text, title = w.data_text(w.spectrum)
        self.assertIn("2 cuts at fixed gate", title)
        self.assertEqual(text.splitlines()[0].count("dIdV at Gate"), 2)
        # other modes: one cut a graph, the others kept for later
        w.set_cut_mode("both")
        self.assertEqual(len(w.spectrum.getPlotItem().listDataItems()), 1)
        self.assertFalse(w.spectrum.getPlotItem().legend.isVisible())
        self.assertTrue(w.map.plot.vb.menuEnabled())
        self.assertFalse(any(e.line.isVisible() for e in w.extra_cuts["pos"]))
        self.assertIsNone(w.spectrum_curve.name())
        w.set_cut_mode("multi_gate")                                        # (its name before: understood)
        self.assertEqual(w.cut_mode, "multi_pos")
        self.assertEqual(len(w.spectrum.getPlotItem().listDataItems()), 2)  # (kept)
        self.assertTrue(w.profile.isVisibleTo(w))                           # (its graph kept, empty)
        self.assertEqual(len(w.profile.getPlotItem().listDataItems()), 1)
        self.assertIsNone(w.profile_curve.getData()[0])                     # (no data)
        text, _title = w.data_text(w.profile)                               # Edit ▸ Copy on it: no values
        self.assertEqual(len(text.strip().splitlines()), 1)
        free = next(i for i in range(1, 4) if i not in w.cut_indices("pos"))
        self.click_map(w, w.v[10], gates[free], QtCore.Qt.MouseButton.RightButton)
        self.assertEqual(len(w.cut_indices("pos")), 3)                     # of the kind shown only
        self.assertEqual(len(w.cut_indices("sweep")), 3)
        # kept with the window; X/Y axis swap keeps them
        state = w.view_state()
        other = self.window(gate_dataset(gates))
        other.apply_view_state(state)
        self.assertEqual((other.cut_mode, other.cut_indices("pos")), ("multi_pos", w.cut_indices("pos")))
        old = {**state, "cut_mode": "multi_gate", "multiple_cuts": {"gate": [0, 4], "bias": [7]},
               "cut_smooth": {"gate": True, "bias": False}}                 # (saved before: the names of then)
        other.apply_view_state(old)
        self.assertEqual((other.cut_mode, other.cut_indices("pos")[1:], other.cut_indices("sweep")[1:]),
                         ("multi_pos", [0, 4], [7]))
        w.swap_axes()
        self.assertEqual(len(w.cut_indices("pos")), 3)
        self.assertTrue(all(e.line.angle == w.cursor_pos.angle == 90 for e in w.extra_cuts["pos"]))
        self.assertTrue(all(e.line.isVisible() for e in w.extra_cuts["pos"]))

    def test_create_window_of_a_cut(self):
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        opened = []
        w.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        button = w.spectrum.create_button                                   # in the graph, beside the grid button
        self.assertIs(button.parentItem(), w.spectrum.getPlotItem())
        grid = w.spectrum.grid_button
        self.assertGreater(button.pos().x(), grid.pos().x() + grid.boundingRect().width())
        w.apply_curve_step({"step": "derivative", "interval": "points", "value": 3})  # as plotted: the derivative
        button.clicked.emit(button)
        dataset, state = opened[-1]
        self.assertIsInstance(dataset, SpectrumData)
        self.assertEqual((dataset.x.name, dataset.x.unit), ("Bias voltage", "V"))  # (titled as in the graph)
        np.testing.assert_allclose(dataset.x.values, w.v)
        self.assertEqual((dataset.channels[0].name, dataset.channels[0].unit), ("d(dIdV)/d(Bias)", "S/V"))
        np.testing.assert_allclose(dataset.channels[0].data, 2e-9)          # 2 nS/V
        self.assertIn("at Gate = 0 V", dataset.name)
        self.assertEqual(state["shown"], [True])
        w.undo_curve_step()
        w.set_cut_mode("multi_bias")
        w.profile.create_button.clicked.emit(w.profile.create_button)       # several cuts: a curve each
        dataset, state = opened[-1]
        self.assertEqual(len(dataset.channels), 2)
        self.assertTrue(all(c.name.startswith("dIdV at Bias = ") for c in dataset.channels))
        self.assertEqual(state["shown"], [True, True])
        np.testing.assert_allclose(dataset.channels[1].data, w.data[:, w.cut_indices("sweep")[1]])

    def test_create_window_of_the_map(self):
        """Create window in the map's corner, beside its "A" button (user's wish): the gate map as shown in an image
        window of its own — its processing, axes titled as here, colours, contrast and zoom —, filling its window (bias
        and gate both in volts: not in true X/Y proportions)."""
        from yispm.gui.data_windows import FREE_ASPECT_INFO, ImageWindow, locked_proportions
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        button = w.map.create_button
        self.assertIs(button.parentItem(), w.map.plot)                      # in the map's corner
        auto = w.map.plot.autoBtn
        self.assertGreater(button.pos().x(), auto.pos().x())                # right of the "A" button
        opened = []
        w.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        button.clicked.emit(button)
        image, state = opened[-1]
        self.assertIsInstance(image, ImageData)
        np.testing.assert_allclose(image.channels[0].data, w.map_data)      # the map as shown
        self.assertEqual([(a.name, a.unit) for a in image.axes], [("Bias voltage", "V"), ("Gate voltage", "V")])
        self.assertIn(FREE_ASPECT_INFO, image.info)
        self.assertFalse(locked_proportions(image))
        self.assertEqual(state["map"]["levels"], [float(v) for v in w.map.colorbar.levels()])
        other = ImageWindow(image)
        self.windows.append(other)
        other.apply_view_state(state)
        self.assertFalse(other.plot.plot.vb.state["aspectLocked"])          # it fills its window
        np.testing.assert_allclose(other.plot.colorbar.levels(), w.map.colorbar.levels())
        self.assertEqual(other.plot.labels["y"], ("Gate voltage", "V"))

    def test_narrow_window_with_the_line_cuts_off(self):
        """The window can be made narrower than its rows of controls (user's wish): they wrap onto more lines, none
        hidden or cut; Line cuts off hides the cuts' own controls (averaging, Show cursors) — narrower still."""
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        natural = w.controls.sizeHint().width()
        self.assertLess(w.minimumSizeHint().width(), natural)               # not held at the rows' width
        self.assertEqual(len(w.controls.lines(None)), 2)                    # two rows, as before
        both = w.minimumSizeHint().width()
        w.set_cut_mode("off")
        APP.processEvents()
        self.assertFalse(w.cut_controls.isVisibleTo(w) or w.check_cursors.isVisibleTo(w))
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
        self.assertTrue(w.cut_controls.isEnabled())

    def test_measure_lever_arm_readout_and_settings(self):
        """Image tool bar ▸ Measure data and Data readout on a gate map: the gate voltages and the slope ΔBias/ΔGate
        (a lever arm), the second gate axis; titles "Bias voltage" and "Gate voltage"; the window's settings."""
        w = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        self.assertEqual((w.map.labels["x"][0], w.map.labels["y"][0]), ("Bias voltage", "Gate voltage"))
        self.assertEqual(w.spectrum.getAxis("bottom").labelText, "Bias voltage")
        self.assertEqual(w.profile.getAxis("bottom").labelText, "Gate voltage")
        measurement = MapMeasurement(w, w.map)
        self.assertIs(w.measurement, measurement)
        for target, (bias, gate) in zip(measurement.targets, ((-0.5, -1.0), (0.5, 2.0))):
            target.setPos(bias, gate)
            measurement._snap(target)
        text = w.readout.text()
        self.assertIn("ΔBias = 1 V", text)
        self.assertIn("ΔGate = 3 V", text)
        self.assertIn("ΔBias/ΔGate = 0.3333", text)                         # the slope: a lever arm
        self.assertIn("ΔdIdV = 11 nS", text)                                # 2 × 1 + 3 × 3
        self.assertNotIn("Distance", text)                                  # (bias and gate: both in V, no distance)
        w.swap_axes()                                                       # the gate along X: still ΔBias/ΔGate
        for target, (gate, bias) in zip(measurement.targets, ((-1.0, -0.5), (2.0, 0.5))):
            target.setPos(gate, bias)
            measurement._snap(target)
        self.assertIn("ΔBias/ΔGate = 0.3333", w.readout.text())
        w.swap_axes()
        measurement.remove()
        self.assertIsNone(w.measurement)
        self.assertEqual(w.readout.text(), " ")
        w.set_data_readout(True)
        row, col = (int(round(v)) for v in w.map.pixel_coordinates(QtCore.QPointF(0.5, 1.0)))
        hit = (0.5, 1.0, row, col, float(w.map.data[row, col]))
        w.map.hovered.emit(hit)
        self.assertIn("Gate = 1 V", w.map_readout.text_of(w.map))
        self.assertIn("Bias = 500 mV", w.readout.text())
        w.set_gate_calibration("x * 2", "Vg2", "V")
        w.set_second_axis("x + 1", "shifted", "V")
        w.map.hovered.emit(hit)
        self.assertIn("shifted = 2 V", w.map_readout.text_of(w.map))         # (the second gate axis too)
        self.assertEqual(w.map.labels["y"][0], "Vg2")                        # (another quantity: its own name)
        w.set_cut_mode("bias")
        state = w.view_state()
        other = self.window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0]))
        other.apply_view_state(state)
        np.testing.assert_allclose(other.r, w.r)
        self.assertEqual((other.cut_mode, other.second_axis["shown"]), ("sweep", True))
        self.assertIsNotNone(other.map_readout)                             # (Data readout kept with the window)
        processed, state = w.processed_dataset()
        self.assertEqual(processed.line_axis.name, "Vg2")
        np.testing.assert_allclose(processed.line_axis.values, w.r)
        line, derived_state = w.zoomed([0, 3, 0, 41])
        self.assertIsInstance(create_data_window(line), GateWindow)         # a zoom of a gate map: a gate map
        self.assertEqual(derived_state["cut_mode"], "sweep")
        self.assertTrue(derived_state["data_readout"])
        w.set_data_readout(False)
        self.assertIsNone(w.map_readout)
        self.assertNotIn("data_readout", w.view_state())


def dataclass_line(line: GridData) -> GridData:
    """A gate map's data as an ordinary line spectroscopy."""
    import dataclasses
    return dataclasses.replace(line, source_format="test", metadata={})


class CarrierDensityTests(_Windows):
    """Recalibrate gate voltage ▸ Model: the carrier density of the gated stack."""

    def test_capacitance_and_density_of_known_back_gates(self):
        """SiO₂ back gates: 300 nm 7.2×10¹⁰ cm⁻²/V (the usual number), 285 nm 7.56×10¹⁰; hBN in series lowers it;
        monolayer graphene's quantum capacitance solved exactly (e n / C + ħ v_F √(π|n|) / e = Vg − V₀), smaller n on
        a thin dielectric; bilayer: a constant one in series; neutrality shifts; wrong stacks refused."""
        sio2 = lambda t: GateStack(layers=[DielectricLayer("SiO₂", t, 3.9)], sample="none")  # noqa: E731
        self.assertAlmostEqual(sio2(300.0).per_volt() * 100, 7.18, places=2)  # (10¹⁰ cm⁻² per V)
        self.assertAlmostEqual(sio2(285.0).per_volt() * 100, 7.56, places=2)
        self.assertAlmostEqual(sio2(285.0).capacitance() * 1e5, 12.12, places=2)  # nF/cm²
        stack = GateStack()                                                 # 20 nm hBN + 285 nm SiO₂, monolayer
        self.assertLess(stack.per_volt(), sio2(285.0).per_volt())
        expected = EPSILON_0 / (20e-9 / DIELECTRICS["hBN"] + 285e-9 / 3.9)
        self.assertAlmostEqual(stack.capacitance(), expected, delta=1e-12 * expected)
        x = np.array([-40.0, -3.0, -0.2, 0.0, 0.2, 3.0, 40.0])
        n = compile_formula(stack.formula())(x) * 1e16                       # m⁻²
        back = (ELEMENTARY_CHARGE * n / stack.capacitance()
                + np.sign(n) * HBAR * 1e6 * np.sqrt(np.pi * np.abs(n)) / ELEMENTARY_CHARGE)
        np.testing.assert_allclose(back, x, atol=1e-7)                      # the equation solved
        thin = GateStack(layers=[DielectricLayer("hBN", 10.0, 3.76)])
        linear = GateStack(layers=[DielectricLayer("hBN", 10.0, 3.76)], sample="none")
        at_one = compile_formula(thin.formula())(np.array([1.0]))[0]
        self.assertLess(at_one, 0.9 * linear.per_volt())                     # (the quantum capacitance in series)
        bilayer = GateStack(layers=[DielectricLayer("hBN", 10.0, 3.76)], sample="bilayer")
        self.assertLess(bilayer.per_volt(), linear.per_volt())
        np.testing.assert_allclose(compile_formula(bilayer.formula())(x), bilayer.per_volt() * x)
        shifted = GateStack(neutrality=0.8, sample="none")
        np.testing.assert_allclose(compile_formula(shifted.formula())(np.array([0.8, 1.8])),
                                   [0.0, shifted.per_volt()], atol=1e-12)
        self.assertEqual(GateStack.from_dict(shifted.to_dict()), shifted)  # (sessions)
        for wrong in ([], [DielectricLayer("SiO₂", 0.0, 3.9)], [DielectricLayer("SiO₂", 100.0, 0.0)],
                      [DielectricLayer("SiO₂", -5.0, 3.9)]):
            with self.subTest(layers=wrong), self.assertRaises(ValueError):
                GateStack(layers=wrong).formula()

    def test_dialog_models_on_the_gate_axis_and_kept(self):
        """The dialog: Graphene / hBN / SiO₂ / Si⁺⁺ writes its formula (read only), n in 10¹² cm⁻²; Apply: the gate
        axis in carrier density, the model in words in the processing line, kept with the window and shown again
        by the dialog; a dielectric stack of its own (a material: its ε); the second axis; Formula as before."""
        w = self.window(gate_dataset([-40.0, -20.0, 0.0, 20.0, 40.0]))
        dialog = GateCalibrationDialog(w)
        try:
            self.assertEqual([dialog.combo_model.itemText(k) for k in range(dialog.combo_model.count())],
                             ["Formula", "Graphene / hBN / SiO₂ / Si⁺⁺", "Dielectric stack (layers)"])
            self.assertFalse(dialog.edit_formula.isReadOnly())
            dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("simple"))
            self.assertTrue(dialog.edit_formula.isReadOnly())
            dialog.spin_hbn.setValue(15.0)
            dialog.spin_sio2.setValue(300.0)
            dialog.spin_neutrality.setValue(2.0)
            self.assertEqual((dialog.edit_label.text(), dialog.edit_unit.text()), ("n", "10¹² cm⁻²"))
            stack = GateStack(layers=[DielectricLayer("hBN", 15.0, DIELECTRICS["hBN"]),
                                      DielectricLayer("SiO₂", 300.0, 3.9)], neutrality=2.0)
            self.assertEqual(dialog.edit_formula.text(), stack.formula())
            self.assertIn("nF/cm²", dialog.label_capacitance.text())
            self.assertTrue(dialog.apply())
            np.testing.assert_allclose(w.r, compile_formula(stack.formula())(np.array([-40.0, -20.0, 0.0, 20.0, 40.0])))
            self.assertEqual((w.r_name, w.r_unit), ("n", "10¹² cm⁻²"))
            self.assertIn("carrier density n from hBN 15 nm / SiO₂ 300 nm", w.processing_text())
            self.assertEqual(w.view_state()["gate_calibration"]["model"]["layers"][1]["thickness_nm"], 300.0)
        finally:
            dialog.deleteLater()
        again = GateCalibrationDialog(w)                                    # shown again as applied
        try:
            self.assertEqual(again.model(), "simple")
            self.assertEqual((again.spin_hbn.value(), again.spin_sio2.value(), again.spin_neutrality.value()),
                             (15.0, 300.0, 2.0))
            again.combo_model.setCurrentIndex(again.combo_model.findData("stack"))   # layers of its own:
            self.assertEqual([(layer.material, layer.thickness_nm) for layer in again.stack().layers],
                             [("hBN", 15.0), ("SiO₂", 300.0)])               # (the two above to begin with)
            again.table_layers.selectRow(0)
            again.edit_layers("add")                                        # under the one chosen
            material = again.table_layers.cellWidget(again.table_layers.currentRow(), 0)
            material.setCurrentText("Al₂O₃")
            self.assertEqual(again.table_layers.cellWidget(again.table_layers.currentRow(), 2).value(), 9.0)
            layers = again.stack().layers
            self.assertEqual([layer.material for layer in layers], ["hBN", "Al₂O₃", "SiO₂"])
            again.combo_sample.setCurrentIndex(again.combo_sample.findData("none"))
            gate_axis = np.array(w.r)
            again.radio_second.setChecked(True)                             # on a second axis, the gate axis kept
            self.assertTrue(again.apply())
            self.assertTrue(w.second_axis["shown"])
            self.assertEqual(w.second_axis["model"]["kind"], "stack")
            np.testing.assert_allclose(w.r, gate_axis)
            again.combo_model.setCurrentIndex(again.combo_model.findData("formula"))  # Formula: typed again
            self.assertFalse(again.edit_formula.isReadOnly())
            again.radio_axis.setChecked(True)
            again.edit_formula.setText("x * 0.05")
            again.edit_label.setText("Potential")
            again.edit_unit.setText("V")
            self.assertTrue(again.apply())
            np.testing.assert_allclose(w.r, [-2.0, -1.0, 0.0, 1.0, 2.0])
            self.assertNotIn("model", w.gate_calibration)
        finally:
            again.deleteLater()


    def test_title_typed_for_the_gate_axis_gives_way_to_the_new_quantity(self):
        """The user's case: "Gate voltage" typed for the gate axis in Image drawn settings, the gate axis then
        recalibrated into a carrier density named "n": the axis wrote "Gate voltage (10¹² cm⁻²)"; now "n (10¹² cm⁻²)".
        The same quantity (another formula): the title kept.  X/Y axis swap: the titles follow their quantities."""
        w = self.window(gate_dataset([-40.0, -20.0, 0.0, 20.0, 40.0]))
        look = w.map.draw_style()
        look.x.title, look.y.title = "Bias voltage", "Gate voltage"
        w.map.set_draw_style(look)
        APP.processEvents()
        left = w.map.plot.getAxis("left")                                   # (the gate along Y)
        self.assertIn("Gate voltage", left.labelText)
        w.set_gate_calibration("x * 1.0", "", "V")                           # the same quantity: kept
        self.assertEqual(w.map.draw_style().y.title, "Gate voltage")
        w.set_gate_calibration(GateStack().formula(), "n", "10¹² cm⁻²", model=GateStack().to_dict())
        APP.processEvents()
        self.assertIsNone(w.map.draw_style().y.title)
        self.assertEqual(left.labelText, "n (10¹² cm⁻²)")
        self.assertEqual(w.map.draw_style().x.title, "Bias voltage")         # (the other axis's own)
        w.swap_axes()                                                        # gate along X: the titles follow
        APP.processEvents()
        self.assertEqual((w.map.draw_style().x.title, w.map.draw_style().y.title), (None, "Bias voltage"))
        self.assertIn("Bias voltage", left.labelText)


class GateDialogTests(_Windows):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        super().tearDown()
        self.tmp.cleanup()

    def test_dialog_from_names_headers_and_typed_values(self):
        gates = [-40, -20, -5, 0, 5, 20, 40]
        paths = write_series(self.folder, gates)
        (self.folder / "image_001.txt").write_text("not a spectrum\n")
        chosen = []
        dialog = GateMapDialog(paths[:1], listed=[*paths, self.folder / "image_001.txt"], select=chosen.append)
        self.assertFalse(dialog.check_similar.isChecked())
        dialog.check_similar.setChecked(True)                               # the whole series from one file
        self.assertEqual(dialog.table.rowCount(), 7)
        self.assertEqual(len(chosen[-1]), 7)                                # selected in the browser too
        self.assertEqual(sorted(dialog.gates().values()), gates)
        self.assertEqual(dialog.table.item(0, 1).text(), "STS_Vg-40V_000.dat")  # (in the order of the gate)
        dialog.radio_header.setChecked(True)
        self.assertEqual(dialog.combo_key.currentText(), "Gate>Voltage (V)")  # found in the headers
        self.assertEqual(sorted(dialog.gates().values()), gates)
        dialog.table.item(3, 2).setText("1.5")                              # a gate voltage typed
        self.assertEqual(dialog.gates()[dialog.paths[3]], 1.5)
        dialog.table.item(6, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)  # a file left out
        result = dialog.plot()
        self.assertIsNotNone(result)
        np.testing.assert_allclose(result.line_axis.values, [-40, -20, -5, 1.5, 5, 20])
        self.assertEqual([c.label for c in result.channels],
                         ["Current", "LI Demod 1 X (forward)", "LI Demod 1 X (backward)"])
        self.assertIn("typed", result.info["Gate from"])
        w = self.window(result)
        w.combo_direction.setCurrentText("Backward")
        self.assertAlmostEqual(float(np.nanmax(w.data)), 1.1 * 1.3e-9, delta=2e-11)
        peak = w.v[np.nanargmax(w.data, axis=1)]                            # the level moves with the gate
        measured = np.array([-40, -20, -5, 0, 5, 20])                       # (the file typed 1.5 V: measured at 0 V)
        np.testing.assert_allclose(peak, LEVER * measured, atol=0.004)
        dialog.deleteLater()


class MainWindowTests(_Windows):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.main = main_module.MainWindow()
        self.main.resize(1300, 850)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()
        self.tmp.cleanup()

    def test_gate_windows_from_the_image_browser(self):
        main = self.main
        self.assertTrue(main.act_gate_sts.isEnabled())
        messages = []
        original_info = main_module.QtWidgets.QMessageBox.information
        main_module.QtWidgets.QMessageBox.information = lambda *args: messages.append(args[2])
        try:
            self.assertIsNone(main.gate_sts_dialog())                       # nothing selected: a message
        finally:
            main_module.QtWidgets.QMessageBox.information = original_info
        self.assertIn("data browser", messages[0])
        paths = write_series(self.folder, [-10, 0, 10, 20])
        browser = main.browser_window.widget()
        browser.set_folder(str(self.folder))
        APP.processEvents()
        browser.select_paths(paths[:2])
        self.assertEqual(browser.selected_paths(), paths[:2])
        menu = browser.file_menu()
        self.assertIn("Load as gate dependent STS...", [a.text() for a in menu.actions()])
        menu.deleteLater()
        main.settings.setValue("gate/auto_similar", True)                   # (ticked by an earlier version)
        dialog = main.gate_sts_dialog()
        self.assertFalse(dialog.isModal())                                  # the browser stays usable
        self.assertFalse(dialog.check_similar.isChecked())                  # unticked at each opening
        self.assertEqual(dialog.paths, paths[:2])
        dialog.table.item(1, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)
        browser.select_paths(paths[1:3])                                    # the browser's selection followed
        self.assertEqual(dialog.paths, paths[1:3])
        self.assertEqual(dialog.table.item(0, 0).checkState(), QtCore.Qt.CheckState.Unchecked)  # (kept)
        self.assertIs(main.gate_sts_dialog(), dialog)                       # one at a time
        dialog.check_similar.setChecked(True)
        self.assertEqual(dialog.paths, paths)                               # the whole series
        self.assertEqual(browser.selected_paths(), paths)                   # selected in the browser too
        self.assertEqual(dialog.table.item(1, 0).checkState(), QtCore.Qt.CheckState.Unchecked)
        dialog.table.item(1, 0).setCheckState(QtCore.Qt.CheckState.Checked)
        dialog.plot()
        APP.processEvents()
        self.assertIsNone(main.gate_dialog)                                 # closed by Plot
        browser.select_paths(paths[:2])                                     # (no window to follow)
        main.mdi.setActiveSubWindow(main.browser_window)
        second = main.gate_sts_dialog()                                     # one more, at the same time
        self.assertIsNot(second, dialog)
        self.assertFalse(second.check_similar.isChecked())
        second.plot()
        APP.processEvents()
        gate_windows = [w for w in main.data_windows() if isinstance(w.widget(), GateWindow)]
        self.assertEqual(len(gate_windows), 2)
        first = gate_windows[0]
        self.assertEqual(len(first.widget().r), 4)                          # (auto-selected: the whole series)
        self.assertEqual(len(gate_windows[1].widget().r), 2)
        main.mdi.setActiveSubWindow(first)
        main._update_process_actions()
        self.assertTrue(main.process_actions["equalize"].isEnabled())       # the image tools of line maps
        self.assertFalse(main.act_localize.isEnabled())
        for key in ("derivative", "derivative_advanced", "rank_filter", "mirror_horizontal", "mirror_vertical",
                    "extremes"):                                            # and the line map's other tools
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        main.apply_process("derivative")
        self.assertEqual(first.widget().history, ["derivative"])
        self.assertTrue(main.act_undo_process.isEnabled())

    def test_mirror_and_extremes_of_a_gate_map(self):
        """Image tool bar ▸ Mirror (horizontal, vertical) and Find Maximum and Minimum on a gate map (user's wish),
        of uneven gate voltages too: a new gate window mirrored; the extremes at the gate voltage of their spectrum,
        not at the row of its band."""
        main = self.main
        gates = [-40.0, -10.0, 0.0, 2.0, 4.0, 40.0]
        window = main.add_data_window(gate_dataset(gates))
        w = window.widget()
        APP.processEvents()
        main._update_process_actions()
        self.assertTrue(w.uneven_gates())
        for key in ("mirror_horizontal", "mirror_vertical", "extremes", "rank_filter"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)

        mirrored = main.mirror_image("horizontal").widget()                 # bias along X: each spectrum reversed
        self.assertIsInstance(mirrored, GateWindow)
        self.assertTrue(mirrored.swapped)                                   # (shown as the gate window is)
        self.assertEqual(mirrored.dataset.name, "gate.dat (horizontal mirror)")
        np.testing.assert_allclose(mirrored.data, w.data[:, ::-1])
        np.testing.assert_allclose(mirrored.v, w.v)
        np.testing.assert_allclose(mirrored.r, gates)
        main.mdi.setActiveSubWindow(window)
        mirrored = main.mirror_image("vertical").widget()                   # gate along Y: the spectra reversed
        self.assertIsInstance(mirrored, GateWindow)
        np.testing.assert_allclose(mirrored.data, w.data[::-1])
        np.testing.assert_allclose(mirrored.r, [-40.0, -4.0, -2.0, 0.0, 10.0, 40.0])  # the rows' places mirrored

        main.mdi.setActiveSubWindow(window)
        main.toggle_extremes()
        self.assertIs(main._extremes[0], w)
        rows, cols = w.map.data.shape                                       # 41 rows: −40 … 40 V in steps of 2 V
        high, low = main._extremes_drawn(w, [0, rows, 0, cols])
        self.assertAlmostEqual(high, 122e-9)                                # 2 nS/V · 1 V + 3 nS/V · 40 V
        self.assertAlmostEqual(low, -122e-9)
        high, low = main._extremes_drawn(w, [1, 9, 0, cols])               # rows of 38 … 24 V: the band of 40 V
        self.assertAlmostEqual(high, 122e-9)
        text = w.readout.text().replace("−", "-")
        self.assertIn("at (1 V, 40 V)", text)                               # its gate voltage, not the row's 38 V
        self.assertIn("at (-1 V, 40 V)", text)
        marks = main._extremes[2]                                           # ▲ ▼ drawn there too
        self.assertEqual([float(v[0]) for v in marks[2].getData()], [1.0, 40.0])
        self.assertEqual([float(v[0]) for v in marks[4].getData()], [-1.0, 40.0])
        main.toggle_extremes()
        self.assertIsNone(main._extremes)

    def test_create_window_opens_a_curve_window(self):
        from yispm.gui.data_windows import SpectrumWindow
        main = self.main
        gate = main.add_data_window(gate_dataset([-2.0, -1.0, 0.0, 1.0, 2.0])).widget()
        APP.processEvents()
        gate.set_cut_mode("multi_gate")
        before = len(main.data_windows())
        gate.spectrum.create_button.clicked.emit(gate.spectrum.create_button)
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        curves = main.mdi.activeSubWindow().widget()
        self.assertIsInstance(curves, SpectrumWindow)
        self.assertEqual(len(curves.plot.getPlotItem().listDataItems()), 2)  # every cut shown
        self.assertEqual(main.mdi.activeSubWindow().size().toTuple(), SpectrumWindow.preferred_size)
        # its Y axis: the cut's signal as shown (not "Signal": the curves are named each after its gate voltage)
        self.assertEqual(curves.plot.getAxis("left").title_parts, ("dIdV", "S"))
        gate.apply_curve_step({"step": "derivative", "interval": "points", "value": 3})  # (derived: so titled too)
        gate.spectrum.create_button.clicked.emit(gate.spectrum.create_button)
        APP.processEvents()
        derived = main.data_windows()[-1].widget()                          # (the window opened last)
        self.assertIsInstance(derived, SpectrumWindow)
        self.assertEqual(derived.plot.getAxis("left").title_parts, ("d(dIdV)/d(Bias)", "S/V"))

    def test_opening_size_keeps_the_aspect(self):
        width, height = GateWindow.preferred_size
        gate = GateWindow(gate_dataset([-1.0, 0.0, 1.0]))
        frame = QtWidgets.QMdiSubWindow()  # (empty: no minimum size of the controls; offscreen fonts are too wide)
        self.windows += [gate, frame]
        for area in ((1500, 1150), (1300, 850)):                            # room for it / smaller
            with self.subTest(area=area):
                self.main.resize(*area)
                APP.processEvents()
                viewport = self.main.mdi.viewport().size()
                size = self.main._opening_size(frame, gate)
                if viewport.width() >= width and viewport.height() >= height:
                    self.assertEqual(size.toTuple(), (width, height))
                else:
                    self.assertLessEqual(size.height(), viewport.height())
                self.assertAlmostEqual(size.width() / size.height(), width / height, delta=0.01)


if __name__ == "__main__":
    unittest.main()
