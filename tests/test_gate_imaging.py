# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Gate dependent imaging analysis: the stack of images against the gate (every channel
shared, one bias, repeated gate voltages, the topography levelled), the order of acquisition and the sweeps of the
gate, the directions of the lattice, the gate imaging window (its texts, the bias of each map, Direction and Find
lattice, the Fourier transform keeping the lattice), the dialog and the main window."""

from __future__ import annotations

import dataclasses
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

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui import gate_imaging_dialog as dialog_module  # noqa: E402
from yispm.gui.gate_imaging_dialog import GATE, USE, GateImagingDialog  # noqa: E402
from yispm.gui.gate_imaging_window import REACH, GateImagingWindow  # noqa: E402
from yispm.gui.qpi_dialog import MapSource  # noqa: E402
from yispm.gui.qpi_window import DispersionWindow, QPIWindow  # noqa: E402
from yispm.processing import gate_imaging as gi, qpi  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

SIZE = 12e-9       # the images: 12 nm, 96 pixels
PIXELS = 96
PERIOD = 0.6e-9    # a square lattice of 0.6 nm (4.8 pixels), turned by ANGLE
ANGLE = 20.0


def lattice(pixels: int = PIXELS, angle: float = ANGLE) -> np.ndarray:
    """A square lattice of period :data:`PERIOD` along ``angle`` (degrees from X), first row on top (y up)."""
    x = (np.arange(pixels) + 0.5) / pixels * SIZE
    X, Y = np.meshgrid(x, x[::-1])
    q, a = 2 * math.pi / PERIOD, math.radians(angle)
    return np.cos(q * (X * math.cos(a) + Y * math.sin(a))) + np.cos(q * (-X * math.sin(a) + Y * math.cos(a)))


def tilt(pixels: int = PIXELS) -> np.ndarray:
    return np.tile(np.linspace(0.0, 1.0, pixels)[:, None], (1, pixels))


def current(gate: float, extra: float = 0.0) -> float:
    """The current of the image at a gate voltage (A): it rises with the gate."""
    return 1e-10 * (1.0 + 0.01 * gate) + extra


def image(gate: float, counter: int = 1, bias: float = 0.5, extra: float = 0.0, pixels: int = PIXELS,
          size: float = SIZE, name: str | None = None) -> ImageData:
    """A constant-current image at ``gate`` (V): Topography (a lattice, a tilt and an offset that change with the gate)
    and Current, forward and backward; its bias in the header, the gate and a counter in its name."""
    topo = 2e-11 * lattice(pixels) + 1e-10 * (1 + gate) * tilt(pixels) + 1e-9 * gate
    signal = current(gate, extra) + 1e-12 * lattice(pixels)
    channels = [Channel(name="Topography", unit="m", data=topo, direction="forward"),
                Channel(name="Current", unit="A", data=signal, direction="forward"),
                Channel(name="Topography", unit="m", data=topo + 1e-12, direction="backward"),
                Channel(name="Current", unit="A", data=signal * 1.01, direction="backward")]
    name = name or f"Image_CC_Vg{gate:+g}V_Vbias{bias:+g}V_{counter}.dat"
    return ImageData(name=name, source_path=Path(name), source_format="test", channels=channels,
                     info={"Bias": (bias, "V"), "Set point": (1e-10, "A")}, x_size=size, y_size=size)


# a gate swept up from 10 V to 30 V, down to −10 V and up to 0 V: (gate, counter)
LOOP = [(10, 1), (20, 2), (30, 3), (20, 4), (10, 5), (0, 6), (-10, 7), (0, 8)]


class StackTests(unittest.TestCase):
    def test_images_stacked_against_the_gate(self):
        frames = [image(g, k) for k, g in enumerate((10, -10, 0, 20), start=1)]
        result = gi.gate_stack(frames, [10, -10, 0, 20], name="test (gate maps)")
        self.assertTrue(gi.is_gate_stack(result))
        self.assertFalse(qpi.is_qpi_stack(result))
        self.assertEqual(result.shape, (PIXELS, PIXELS, 4))
        self.assertEqual((result.sweep.name, result.sweep.unit), ("Gate voltage", "V"))  # (its axes' title)
        np.testing.assert_allclose(result.sweep.values, [-10, 0, 10, 20])
        self.assertEqual([c.label for c in result.channels], ["Topography (forward)", "Current (forward)",
                                                             "Topography (backward)", "Current (backward)"])
        topography = result.channels[0].data
        for k in range(4):                                                   # (each map's plane subtracted)
            self.assertAlmostEqual(float(topography[:, :, k].mean()), 0.0, delta=1e-13)
            self.assertLess(float(np.ptp(topography[:, :, k])), 1e-10)       # (only the lattice is left)
        np.testing.assert_allclose(result.channels[1].data[:, :, 0].mean(), current(-10), rtol=1e-3)  # (as measured)
        self.assertIn("plane subtracted", result.channels[0].meta["Processing"])
        self.assertNotIn("Processing", result.channels[1].meta)
        self.assertEqual(result.info["Bias"], "500 mV")
        self.assertEqual(result.metadata[gi.GATE_STACK_FORMAT]["Bias per gate (V)"], [0.5] * 4)
        self.assertEqual((result.x_size, result.xy_unit), (SIZE, "m"))
        first = gi.gate_stack(frames, [10, -10, 0, 20], first="Current", levelling="none")
        self.assertEqual([c.label for c in first.channels], ["Current (forward)", "Current (backward)",  # (shown
                                                            "Topography (forward)", "Topography (backward)"])  # first)
        np.testing.assert_allclose(first.channels[2].data[:, :, 0], frames[1].channels[0].data)  # (as measured)

    def test_one_bias_unless_allowed(self):
        frames = [image(-10), image(0), image(10, bias=0.3)]
        with self.assertRaisesRegex(ValueError, "not all measured at one bias"):
            gi.gate_stack(frames, [-10, 0, 10])
        result = gi.gate_stack(frames, [-10, 0, 10], allow_biases=True)
        self.assertEqual(gi.bias_per_gate(result), [0.5, 0.5, 0.3])
        self.assertIn("2 biases", result.info["Bias"])
        self.assertTrue(gi.same_bias(0.5, 0.5004))                            # (within 1 %)
        self.assertFalse(gi.same_bias(0.5, 0.45))
        self.assertTrue(gi.same_bias(0.0, 5e-5))                              # (within 0.1 mV near 0)
        self.assertEqual(gi.bias_groups([0.5, None, 0.3, 0.5])[0], (0.5, [0, 3]))  # (the most maps first)
        self.assertAlmostEqual(gi.reference_bias([0.3, 0.5, 0.5]), 0.5)
        self.assertIsNone(gi.reference_bias([None]))
        self.assertIn("unknown for 1 map", gi.bias_text([0.5, None]))

    def test_order_sweeps_and_repeated_gates(self):
        names = [image(g, k).name for g, k in LOOP]
        ranks, source = gi.acquisition_order(names[::-1], None)              # (listed in any order)
        self.assertEqual(ranks, [8, 7, 6, 5, 4, 3, 2, 1])
        self.assertIn("counter", source)
        gates = [g for g, _k in LOOP]
        self.assertEqual(gi.sweep_branches(gates, list(range(1, 9))),
                         ["up", "up", "up", "down", "down", "down", "down", "up"])
        frames = [image(g, k, extra=1e-12 * k) for g, k in LOOP]                # (each map's current: its own)
        averaged = gi.gate_stack(frames, gates, ranks=[k for _g, k in LOOP])
        np.testing.assert_allclose(averaged.sweep.values, [-10, 0, 10, 20, 30])
        at_ten = 2  # (index of 10 V)
        self.assertAlmostEqual(float(averaged.channels[1].data[:, :, at_ten].mean()),
                               current(10, 3e-12), delta=1e-14)               # (counters 1 and 5 averaged)
        self.assertIn("averaged", " ".join(v for k, v in averaged.info.items() if k.startswith("Note")))
        first = gi.gate_stack(frames, gates, ranks=[k for _g, k in LOOP], repeats="first")
        last = gi.gate_stack(frames, gates, ranks=[k for _g, k in LOOP], repeats="last")
        self.assertAlmostEqual(float(first.channels[1].data[:, :, at_ten].mean()), current(10, 1e-12), delta=1e-14)
        self.assertAlmostEqual(float(last.channels[1].data[:, :, at_ten].mean()), current(10, 5e-12), delta=1e-14)
        self.assertEqual(first.metadata[gi.GATE_STACK_FORMAT]["Maps per gate"], [1] * 5)
        up = [k for k, b in enumerate(gi.sweep_branches(gates, list(range(1, 9)))) if b == "up"]
        branch = gi.gate_stack([frames[k] for k in up], [gates[k] for k in up])
        np.testing.assert_allclose(branch.sweep.values, [0, 10, 20, 30])     # (one sweep: each gate once)
        self.assertEqual(gi.sweep_branches([5.0, None, 5.0], [1, 2, 3]), ["", "", ""])  # (the gate never changes)

    def test_order_from_names_times_or_list(self):
        self.assertEqual(gi.counter_from_filename("Image_Vg+10V_Vbias+0.5V_16.dat"), 16)
        self.assertEqual(gi.counter_from_filename("topo_003.sxm"), 3)
        self.assertIsNone(gi.counter_from_filename("map_-50mV.sxm"))         # (a voltage, not a counter)
        self.assertIsNone(gi.counter_from_filename("A241022.173350.dat"))   # (a time: the files' times instead)
        ranks, source = gi.acquisition_order(["a_Vg1V.dat", "b_Vg2V.dat", "c_Vg3V.dat"], [30.0, 10.0, 20.0])
        self.assertEqual((ranks, source), ([3, 1, 2], "the times of the files"))
        ranks, source = gi.acquisition_order(["x_1.dat", "y_1.dat"], [None, 5.0])  # (counters alike, a time missing)
        self.assertEqual((ranks, source), ([1, 2], "the order of the list"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "f.dat"
            path.write_text("x")
            self.assertIsNotNone(gi.file_time(path))
        self.assertIsNone(gi.file_time(Path("no such file.dat")))

    def test_refused_and_resampled(self):
        frames = [image(0), image(10)]
        for args, kwargs, words in (((frames[:1], [0]), {}, "at least two"),
                                    ((frames, [0, None]), {}, "No gate voltage"),
                                    ((frames, [5, 5]), {}, "two different gate voltages"),
                                    (([image(0), image(10, size=2 * SIZE)], [0, 10]), {}, "not all of one area"),
                                    ((frames, [0, 10]), {"repeats": "never"}, "Unknown")):
            with self.subTest(words=words):
                with self.assertRaisesRegex(ValueError, words):
                    gi.gate_stack(*args, **kwargs)
        other = image(10)
        other.channels = [Channel(name="LI X", unit="A", data=np.zeros((PIXELS, PIXELS)))]
        with self.assertRaisesRegex(ValueError, "no channel in common"):
            gi.gate_stack([image(0), other], [0, 10])
        result = gi.gate_stack([image(0), image(10, pixels=48), image(20)], [0, 10, 20])
        self.assertEqual(result.shape, (PIXELS, PIXELS, 3))
        self.assertIn("resampled", " ".join(v for k, v in result.info.items() if k.startswith("Note")))
        processed = gi.gate_stack(frames, [0, 10], data=[{("Current", "forward"): np.full((PIXELS, PIXELS), 7.0)}, {}])
        np.testing.assert_allclose(processed.channels[1].data[:, :, 0], 7.0)  # (the processing of a window)

    def test_stack_name(self):
        self.assertEqual(gi.stack_name([image(10, 1).name, image(-20, 2).name]), "Image_CC (gate maps)")
        self.assertEqual(gi.stack_name(["Topo_Vg=-10V_001.sxm", "Topo_Vg=20V_002.sxm"]), "Topo (gate maps)")
        self.assertEqual(gi.stack_name(["a.sxm", "b.sxm"]), "Gate maps (2 maps)")


class LatticeTests(unittest.TestCase):
    def test_lattice_of_a_map_and_its_directions(self):
        vectors = gi.lattice_vectors(lattice(), (SIZE / PIXELS, SIZE / PIXELS))
        self.assertEqual(len(vectors), 2)
        for v in vectors:
            self.assertAlmostEqual(2 * math.pi / float(np.hypot(*v)), PERIOD, delta=0.02 * PERIOD)
        names = {name: angle for name, angle, _length in gi.lattice_directions(vectors, q_space=False)}
        self.assertEqual(set(names), {"Atomic rows a₁", "Atomic rows a₂", "Diagonal a₁ + a₂", "Diagonal a₁ − a₂"})
        angles = sorted(names.values())
        for found, expected in zip(angles, sorted(gi.line_angle(a) for a in (ANGLE, ANGLE + 90, ANGLE + 45,
                                                                             ANGLE - 45))):
            self.assertAlmostEqual(found, expected, delta=0.5)
        q = gi.lattice_directions(gi.lattice_in_q(vectors, 2 * math.pi, 1e-10), q_space=True)
        self.assertEqual(q[0][0], "Γ → Q₁")
        self.assertAlmostEqual(q[0][2], 2 * math.pi / (PERIOD / 1e-10), delta=0.02)  # (|Q| in 1/Å)
        rng = np.random.default_rng(1)
        self.assertEqual(gi.lattice_vectors(rng.normal(size=(PIXELS, PIXELS)), (1.0, 1.0)), [])  # (noise: none)

    def test_hexagonal_and_single_directions(self):
        b1, b2 = np.array([1.0, 0.0]), np.array([0.5, math.sqrt(3) / 2])     # (60° apart)
        q = {name: round(angle, 6) for name, angle, _length in gi.lattice_directions([b1, b2], True)}
        self.assertEqual(q, {"Γ → Q₁": 0.0, "Γ → Q₂": 60.0, "Γ → Q₁ + Q₂": 30.0, "Γ → Q₁ − Q₂": -60.0})
        real = {name: round(angle, 6) for name, angle, _length in gi.lattice_directions([b2, b1], False)}
        self.assertEqual(real["Atomic rows a₁"], -30.0)                      # (a₁ ⟂ Q₂, whichever peak came first)
        self.assertEqual(real["Atomic rows a₂"], 90.0)
        self.assertEqual(real["Diagonal a₁ + a₂"], 30.0)                     # (the third row of a hexagonal lattice)
        one = gi.lattice_directions([np.array([0.0, 2.0])], False)
        self.assertEqual(one[0][:2], ("Rows ⟂ Q₁", 0.0))
        self.assertAlmostEqual(one[0][2], math.pi)                           # (a period apart)
        self.assertEqual(gi.lattice_directions([], True), [])
        self.assertEqual(gi.line_angle(135.0), -45.0)
        self.assertEqual(gi.line_angle(-90.0), 90.0)
        self.assertTrue(gi.same_direction(179.5, -0.3))

    def test_peaks_of_a_transform(self):
        result = qpi.qpi_transform(gi.gate_stack([image(0), image(10)], [0, 10], levelling="plane"))
        rect, _unit = qpi.map_rect(result)
        peaks = gi.transform_peaks(result.channels[0].data[:, :, 0], rect)
        self.assertEqual(len(peaks), 2)
        expected = 2 * math.pi / (PERIOD / 1e-10)                            # (|Q| in 1/Å, q = 2π/λ)
        dq = result.x_size / result.shape[1]
        for peak in peaks:
            self.assertAlmostEqual(float(np.hypot(*peak)), expected, delta=1.5 * dq)
        self.assertEqual(gi.transform_peaks(np.zeros((32, 32)), (-1.0, -1.0, 2.0, 2.0)), [])


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def window(self, dataset):
        window = create_data_window(dataset)
        window.resize(1400, 760)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


def stack(**kwargs):
    gates = [-20, -10, 0, 10, 20]
    return gi.gate_stack([image(g, k) for k, g in enumerate(gates, start=1)], gates, name="test (gate maps)",
                         **kwargs)


class WindowTests(_Windows):
    def test_a_qpi_window_against_the_gate(self):
        window = self.window(stack())
        self.assertIsInstance(window, GateImagingWindow)
        self.assertIsInstance(window, QPIWindow)
        self.assertFalse(window.q_space)
        texts = [label.text() for label in window.view.findChildren(QtWidgets.QLabel)]
        self.assertIn("Scan:", texts)                                        # (forward, backward, average)
        self.assertNotIn("Sweep:", texts)
        self.assertIn("Each gate voltage:", texts)
        self.assertIn("Gate voltage:", texts)                               # (the slider's: user's wish)
        self.assertEqual(window.btn_fft.text(), "Fourier transform (each map)...")
        self.assertEqual(window.dispersion.data.shape[0], 5)                # (one row per gate voltage)
        window.combo_energy.setCurrentIndex(1)
        self.assertIn("each gate voltage ÷ its mean", window.dispersion_quantity()[0])
        self.assertIn("Against the gate at point", window.spectrum.getPlotItem().titleLabel.text)
        window._on_dispersion_clicked(0, 4)                                  # the top row: the highest gate
        self.assertEqual(window.slider.value(), 4)
        self.assertIn("Against the gate on the cut", window.spectrum.getPlotItem().titleLabel.text)
        disabled = [window.combo_norm.itemData(k) for k in range(window.combo_norm.count())
                    if not window.combo_norm.model().item(k).isEnabled()]
        self.assertEqual(sorted(disabled), ["conductance", "iv", "iv_broadened"])
        window.combo_channel.setCurrentText("Current")
        window._on_map_clicked(10, 10)
        np.testing.assert_allclose(window.curve.yData, [current(g) + 1e-12 * lattice()[10, 10]
                                                        for g in (-20, -10, 0, 10, 20)], rtol=1e-9)
        window.combo_direction.setCurrentText("Average")                    # (the scan directions)
        self.assertIn("average", window.label())
        opened = []
        window.open_with_state.connect(lambda dataset, state: opened.append(dataset))
        window.open_cut()
        line = self.window(opened[0])
        self.assertIsInstance(line, DispersionWindow)
        self.assertEqual((line.dataset.sweep.name, line.dataset.sweep.unit), ("Gate voltage", "V"))

    def test_bias_of_each_map_shown_when_they_differ(self):
        frames = [image(-10), image(0, bias=0.45), image(10, bias=0.4)]
        window = self.window(gi.gate_stack(frames, [-10, 0, 10], allow_biases=True))
        self.assertTrue(window.biases_differ())
        window.slider.setValue(2)
        self.assertIn("(bias voltage 400 mV)", window.sweep_label.text())
        self.assertAlmostEqual(window.map_bias(0), 0.5)
        window.set_expanded(True)                                            # under each map of the expanded mode too
        tile = window.expanded.map_tiles()[0]
        self.assertEqual(tile.label.text(), window.sweep_value_text(tile.index))
        self.assertIn("bias voltage", tile.label.text())
        plain = self.window(stack())
        self.assertFalse(plain.biases_differ())
        self.assertNotIn("bias", plain.sweep_label.text())

    def test_axes_titled_gate_voltage(self):
        """The axes of the gate titled "Gate voltage" (user's wish, as the gate STS window's): the graph against the
        gate, the cut, the 3D view, the slider's label; a stack made before (its sweep named "Gate") too."""
        old = stack()
        old = dataclasses.replace(old, sweep=dataclasses.replace(old.sweep, name="Gate"))
        for dataset in (stack(), old):
            window = self.window(dataset)
            self.assertEqual(window.dataset.sweep.name, "Gate voltage")
            self.assertEqual(window.spectrum.getAxis("bottom").title_parts, ("Gate voltage", "V"))
            self.assertEqual(window.dispersion._labels["y"], ("Gate voltage", "V"))
            self.assertEqual(window.stack_scene().energy_quantity, ("Gate voltage", "V"))
            texts = [label.text() for label in window.view.findChildren(QtWidgets.QLabel)]
            self.assertIn("Gate voltage:", texts)
            self.assertNotIn("Gate:", texts)
        self.assertEqual(dialog_module.COLUMNS[GATE], "Gate voltage (V)")     # (the window making the stack)
        self.assertEqual(dialog_module.COLUMNS[dialog_module.BIAS], "Bias voltage (mV)")

    def test_expanded_mode_in_real_and_q_space(self):
        """The expanded mode (user's wish): the maps at several gate voltages side by side — the maps alone (no
        spectrum, line cut or 3D view) —, of the stack and of its Fourier transform; Create window under each map."""
        for dataset in (stack(), None):
            window = self.window(dataset if dataset is not None else
                                 self.window(stack()).fourier_transform(qpi.QPISettings(q_max=1.6)))
            window.set_expanded(True)
            view = window.expanded
            self.assertTrue(window.is_expanded())
            self.assertFalse(window.expanded_spectrum)
            self.assertIsNone(view.curve)                                    # (the maps alone)
            for widget in (window.cut_bar, window.check_cut, window.check_3d, view.check_topography,
                           view.check_curve, view.check_selector):
                self.assertFalse(widget.isVisible())
            # no cross of the point chosen on the maps, nor a click / an arrow key moving it, nor hints (user's wish)
            selected = window.selected
            view.clicked(0.5, 0.5)
            view.arrow(1, 1)
            self.assertEqual(window.selected, selected)
            for tile in view.tiles:
                self.assertEqual(len(tile.marker.getData()[0]), 0)
            texts = [label.text() for label in view.findChildren(QtWidgets.QLabel)]
            self.assertFalse(any("the wheel" in text for text in texts))
            self.assertEqual([t.index for t in view.map_tiles()], [0, 1, 2, 3, 4])  # (each gate voltage once)
            opened = []
            window.open_with_state.connect(lambda ds, state: opened.append(ds))
            tile = view.map_tiles()[-1]
            tile.btn_create.click()
            np.testing.assert_allclose(opened[-1].channels[0].data, window.processed_map(tile.index))
            if window.q_space:                                               # (in q-space: the axes qx, qy)
                self.assertEqual([axis.name for axis in opened[-1].axes], ["qx", "qy"])
            window.set_expanded(False)
            for widget in (window.cut_bar, window.check_cut, window.check_3d):
                self.assertTrue(widget.isVisible())

    def test_directions_of_the_cut(self):
        window = self.window(stack())
        combo = window.combo_cut_direction
        self.assertEqual([combo.itemText(k) for k in range(combo.count())],
                         ["Free (drag the line)", "Along X (0°)", "Along Y (90°)"])
        found = window.find_lattice()
        self.assertEqual(len(found), 4)
        self.assertIn("Bragg peak", window.readout.text())
        index = next(k for k in range(combo.count()) if combo.itemText(k).startswith("Atomic rows a₁"))
        combo.setCurrentIndex(index)
        window._on_direction_chosen(index)
        (x0, y0), (x1, y1) = window.cut()
        angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
        self.assertTrue(gi.same_direction(angle, combo.itemData(index)[0], 0.01))
        self.assertTrue(gi.same_direction(angle, ANGLE, 0.5) or gi.same_direction(angle, ANGLE + 90, 0.5))
        self.assertEqual(combo.currentIndex(), index)
        window.set_cut((1e-9, 1e-9), (5e-9, 2e-9))                           # dragged: Free again
        self.assertEqual(combo.currentIndex(), 0)
        window._on_direction_chosen(2)                                       # along Y
        self.assertAlmostEqual(abs(window.spin_angle.value()), 90.0)
        self.assertEqual(combo.currentIndex(), 2)
        other = self.window(stack())
        other.apply_view_state(window.view_state())                         # (the lattice kept with the window)
        self.assertEqual([d[0] for d in other.directions()], [d[0] for d in found])
        flat = self.window(gi.gate_stack([image(0), image(10)], [0, 10], first="Current", levelling="none"))
        flat.combo_channel.setCurrentText("Topography")
        flat.set_history(["plane"])
        self.assertEqual(len(flat.find_lattice()), 4)
        noise = gi.gate_stack([image(0), image(10)], [0, 10])
        rng = np.random.default_rng(3)
        for channel in noise.channels:
            channel.data = rng.normal(size=channel.data.shape)
        empty = self.window(noise)
        self.assertEqual(empty.find_lattice(), [])
        self.assertIn("no atomic lattice", empty.readout.text())

    def test_fourier_transform_keeps_the_lattice(self):
        window = self.window(stack())
        result = window.fourier_transform(qpi.QPISettings(q_max=1.6))
        self.assertTrue(gi.is_gate_stack(result))
        self.assertTrue(qpi.is_qpi_transform(result))
        self.assertEqual(result.name, "test (gate maps) (FFT)")
        self.assertIn("Fourier transform of", result.info)
        self.assertNotIn("QPI of", result.info)
        self.assertEqual(len(result.metadata[gi.GATE_STACK_FORMAT]["Lattice (q)"]), 2)  # (found for it)
        q_window = self.window(result)
        self.assertIsInstance(q_window, GateImagingWindow)
        self.assertTrue(q_window.q_space)
        names = [d[0] for d in q_window.directions()]
        self.assertEqual(names[:2], ["Γ → Q₁", "Γ → Q₂"])                    # (offered at once)
        combo = q_window.combo_cut_direction
        index = next(k for k in range(combo.count()) if combo.itemText(k).startswith("Γ → Q₁ ("))
        q_window._on_direction_chosen(index)
        (x0, y0), (x1, y1) = q_window.cut()
        length = q_window.directions()[0][2]
        self.assertAlmostEqual(x0, -x1)                                      # (through q = 0)
        self.assertAlmostEqual(math.hypot(x1, y1), REACH * length, delta=1e-6)  # (to reach the Bragg peak)
        places, values = q_window.cut_places, q_window.cut_values[:, 0]
        positive = places > 0.2
        self.assertAlmostEqual(float(places[positive][np.nanargmax(values[positive])]), length,
                               delta=2 * result.x_size / result.shape[1])    # (the Bragg peak on the cut)
        q_window.find_lattice()                                              # (in q-space: the peaks of the map)
        self.assertEqual(len(q_window.directions()), 4)
        angles = sorted(angle for _name, angle, _length in q_window.directions())
        mirrored, state = q_window.mirrored("horizontal")                    # Mirror: the directions mirrored too
        other = self.window(mirrored)
        other.apply_view_state(state)
        for found, expected in zip(sorted(a for _n, a, _l in other.directions()),
                                   sorted(gi.line_angle(-a) for a in angles)):
            self.assertAlmostEqual(found, expected, places=6)
        kept = mirrored.metadata[gi.GATE_STACK_FORMAT]["Lattice (q)"]
        np.testing.assert_allclose(np.array(kept)[:, 0], -np.array(result.metadata[gi.GATE_STACK_FORMAT]
                                                                   ["Lattice (q)"])[:, 0])


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1400, 900)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_menu_dialog_and_window(self):
        main = self.main
        self.assertIn("Gate dependent &imaging analysis...", [a.text() for a in main.advanced_menu.actions()])
        for gate, counter in LOOP:
            main.add_data_window(image(gate, counter))
        main.add_data_window(image(40, 9, bias=0.2))                         # (another bias)
        APP.processEvents()
        dialog = GateImagingDialog(main.image_windows(), parent=main, store=main.settings)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.table.rowCount(), len(LOOP) + 1)
        self.assertEqual(dialog.gate(dialog.rows[0]), -10)                   # (sorted by gate)
        self.assertEqual(len(dialog.ticked()), len(LOOP))                    # (the map at 200 mV: unticked)
        self.assertEqual(dialog.edit_name.text(), "Image_CC (gate maps)")
        self.assertIn("averaged", dialog.label_summary.text())
        result = dialog.make_stack()
        np.testing.assert_allclose(result.sweep.values, [-10, 0, 10, 20, 30])
        dialog.tick_sweep("down")
        self.assertEqual(sorted(dialog.gate(k) for k in dialog.ticked()), [-10, 0, 10, 20])
        np.testing.assert_allclose(dialog.make_stack().sweep.values, [-10, 0, 10, 20])
        dialog.tick(lambda k: True)                                          # the map at another bias too
        self.assertFalse(dialog.btn_make.isEnabled())
        self.assertIn("allow different biases", dialog.label_summary.text())
        with self.assertRaisesRegex(ValueError, "one bias"):
            dialog.make_stack()
        dialog.check_biases.setChecked(True)
        self.assertTrue(dialog.btn_make.isEnabled())
        self.assertEqual(len(dialog.make_stack().sweep.values), 6)
        row = dialog.rows.index(dialog.ticked()[0])
        dialog.table.item(row, GATE).setText("-15")                          # a gate voltage typed
        self.assertEqual(dialog.gate(dialog.rows[row]), -15)
        dialog.table.item(row, USE).setCheckState(QtCore.Qt.CheckState.Unchecked)
        self.assertNotIn(dialog.rows[row], dialog.ticked())

        follower = main.gate_imaging_dialog()                                # a window of its own (not modal)
        self.assertIsInstance(follower, dialog_module.GateImagingDialog)
        self.assertIs(main.gate_imaging_dialog(), follower)                # (one at a time)
        follower.accept()                                                    # Make stack: the stack in a new window
        APP.processEvents()
        self.assertIsNone(main.gate_imaging)
        window = main.data_windows()[-1]
        widget = window.widget()
        self.assertIsInstance(widget, GateImagingWindow)
        self.assertIs(widget.store, main.settings)
        main.mdi.setActiveSubWindow(window)
        main._update_advanced_actions()
        self.assertTrue(main.act_gpa_stack.isEnabled())                      # (maps against the gate: GPA, features)
        self.assertTrue(main.act_feature_map.isEnabled())
        self.assertFalse(main.act_ratio_map.isEnabled())                     # (±E and the gap: not the gate)
        self.assertFalse(main.act_gap_map.isEnabled())
        main._update_process_actions()                                       # Image tool bar ▸ Expanded mode (user's
        self.assertTrue(main.act_expanded.isEnabled())                       # wish): the maps at several gate voltages
        self.assertIn(main.act_expanded, [a for row in main.image_rows.rows for a in row.actions()])
        main.act_expanded.trigger()
        self.assertTrue(widget.is_expanded())
        self.assertTrue(main.act_expanded.isChecked())
        self.assertEqual(main.expanded_size(widget), main.EXPANDED_SIZE)    # (the maps alone: no spectrum beside)
        main.act_expanded.trigger()
        self.assertFalse(widget.is_expanded())
        before = len(main.data_windows())
        widget.open_cut()
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)

    def test_follows_the_image_browser(self):
        """The window follows the files selected in the data browser (no Add buttons); Auto-select similar files
        lists the whole series and selects it in the browser; a file's tick is kept while it stays listed."""
        folder = Path(tempfile.mkdtemp())
        series = [sf.write_createc_dat(folder / f"Topo_Vg{g:+d}V_{k}.dat") for k, g in enumerate((-10, 0, 10, 20), 1)]
        other = sf.write_createc_dat(folder / "survey_scan.dat")
        selected = []
        dialog = GateImagingDialog([], paths=series[:1], listed=[*series, other], select=selected.append,
                                   parent=self.main)
        self.addCleanup(dialog.deleteLater)
        buttons = [b.text() for b in dialog.findChildren(QtWidgets.QPushButton)]
        self.assertNotIn("Add files...", buttons)
        self.assertNotIn("Add the files selected in the data browser", buttons)
        self.assertFalse(dialog.check_similar.isChecked())                   # (unticked at each opening)
        self.assertEqual(dialog.file_paths(), series[:1])
        dialog.follow(series[:2])                                            # Ctrl + click: one more
        self.assertEqual(sorted(dialog.file_paths()), sorted(series[:2]))
        row = next(r for r, k in enumerate(dialog.rows) if Path(dialog.sources[k].dataset.source_path) == series[1])
        dialog.table.item(row, USE).setCheckState(QtCore.Qt.CheckState.Unchecked)
        dialog.follow(series[:3])
        self.assertEqual(len(dialog.file_paths()), 3)
        unticked = [Path(dialog.sources[k].dataset.source_path) for k in range(len(dialog.sources))
                    if not dialog.ticks[dialog.keys[k]]]
        self.assertEqual(unticked, [series[1]])                              # (kept while it stays listed)
        dialog.follow([])                                                    # (another folder, nothing chosen: kept)
        self.assertEqual(len(dialog.file_paths()), 3)
        dialog.check_similar.setChecked(True)                                # the whole series, not the other file
        self.assertEqual(sorted(dialog.file_paths()), sorted(series))
        self.assertEqual(sorted(selected[-1]), sorted(series))               # (selected in the browser too)
        dialog.check_similar.setChecked(False)
        self.assertEqual(len(dialog.file_paths()), 3)
        dialog.follow([other, folder / "no_such_file.dat"])
        self.assertEqual(dialog.file_paths(), [other])
        self.assertIn("without an image", dialog.label_summary.text())

    def test_files_and_header_key(self):
        frames = []
        for k, gate in enumerate((-5.0, 0.0, 5.0), start=1):
            frame = image(gate, k, name=f"scan_{k:03d}.dat")                 # (no gate in the names)
            frame.metadata = {"Gate": {"Voltage (V)": str(gate)}, "Other": "1"}
            frames.append(frame)
        dialog = GateImagingDialog([], parent=self.main)
        self.addCleanup(dialog.deleteLater)
        dialog.add_sources([MapSource(f) for f in frames])
        dialog.add_sources([MapSource(frames[0])])                          # (listed once)
        self.assertEqual(dialog.table.rowCount(), 3)
        self.assertEqual(dialog.ticked(), [])                                # (no gate voltage found: unticked)
        self.assertFalse(dialog.btn_make.isEnabled())
        dialog.radio_header.setChecked(True)
        dialog.combo_key.setEditText("Gate>Voltage")
        self.assertEqual([dialog.gate(k) for k in dialog.rows], [-5.0, 0.0, 5.0])
        dialog.tick(lambda k: True)
        self.assertTrue(dialog.btn_make.isEnabled())
        result = dialog.make_stack()
        self.assertIn("header key", result.info["Gate from"])
        self.assertEqual(dialog.combo_first.currentText(), "Topography")


if __name__ == "__main__":
    unittest.main()
