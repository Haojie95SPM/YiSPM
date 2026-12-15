# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ QPI data analysis: the dI/dV channel and the bias of maps, the stacks of maps and of
grids, the Fourier transform (peaks at the q of the waves, symmetrization, centred axes), line cuts, the QPI window
(its cut, dispersion, spectrum on the cut, display settings), Open cut, the q-space window, and the main window."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtTest, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core import serialize  # noqa: E402
from yispm.core.data import Axis, Channel, GridData, ImageData  # noqa: E402
from yispm.core.units import format_quantity  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import GridWindow, create_data_window  # noqa: E402
from yispm.gui.qpi_dialog import QPIStackDialog, QPITransformDialog, stack_name  # noqa: E402
from yispm.gui import export  # noqa: E402
from yispm.gui.drift_dialog import DriftCorrectionDialog  # noqa: E402
from yispm.gui.qpi_window import DispersionWindow, QPIWindow  # noqa: E402
from yispm.gui.stack3d import Stack3DSettings, StackScene, stack_picture  # noqa: E402
from yispm.gui.stack3d_window import Stack3DWindow  # noqa: E402
from yispm.processing import drift, qpi  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

SIZE = 20e-9      # the maps: 20 nm, 96 pixels
PIXELS = 96
BIASES = np.linspace(-0.2, 0.2, 9)


def wave_q(bias: float) -> float:
    """q (1/Å, q = 2π/λ) of the synthetic wave at a bias: 0.25 + 0.5·E."""
    return 0.25 + 0.5 * bias


def wave_map(bias: float, pixels: int = PIXELS, tilt: float = 0.0) -> np.ndarray:
    """A plane wave along X of q = :func:`wave_q` (1/Å), on 1 nS, first row on top."""
    x = (np.arange(pixels) + 0.5) / pixels * SIZE
    q = wave_q(bias) * 1e10
    row = 1e-9 * (1.0 + 0.2 * np.cos(q * x))
    return np.tile(row, (pixels, 1)) + tilt * np.linspace(0, 1, pixels)[:, None]


def map_image(bias: float | None, name: str | None = None, channels=None, pixels: int = PIXELS,
              size: float = SIZE) -> ImageData:
    """A Nanonis-like map: LI_Demod_1_X forward / backward, Current, Z; its bias in the header."""
    data = wave_map(bias if bias is not None else 0.0, pixels)
    channels = channels or [Channel(name="Z", unit="m", data=np.zeros((pixels, pixels)), direction="forward"),
                            Channel(name="Current", unit="A", data=data * 0.1, direction="forward"),
                            Channel(name="LI_Demod_1_X", unit="A", data=data, direction="forward"),
                            Channel(name="LI_Demod_1_X", unit="A", data=data * 1.5, direction="backward"),
                            Channel(name="LI_Demod_1_Y", unit="A", data=data * 0.0, direction="forward")]
    name = name or f"qpi_{0 if bias is None else bias * 1e3:+.0f}mV_001.sxm"
    return ImageData(name=name, source_path=Path(name), source_format="test", channels=channels,
                     info={"Bias": (bias, "V")} if bias is not None else {}, x_size=size, y_size=size,
                     x_offset=1e-9, y_offset=2e-9)


def stack(energy: str = "sample") -> GridData:
    frames = [map_image(b) for b in BIASES]
    maps = [f.channels[2].data for f in frames]
    return qpi.map_stack(maps, list(BIASES), frames, ("LI_Demod_1_X", "A"), energy, "test (QPI maps)")


class ChannelAndBiasTests(unittest.TestCase):
    def test_didv_channel_of_each_format(self):
        def channels(*names):
            return [Channel(name=n, unit="A", data=np.zeros((2, 2))) for n in names]

        for names, expected in ((("Z", "Current", "LI_Demod_1_Y", "LI_Demod_1_X"), "LI_Demod_1_X"),  # Nanonis .sxm
                                (("Z", "LI Demod 1 X", "LI Demod 2 X"), "LI Demod 1 X"),           # spaces
                                (("Topography", "Current", "Lock-in X(2f)", "Lock-in X"), "Lock-in X"),  # Createc
                                (("dI/dV",), "dI/dV"),                                              # WSxM
                                (("Topography", "Current"), None)):
            with self.subTest(names=names):
                self.assertEqual(qpi.didv_map_channel(channels(*names)), expected)

    def test_bias_from_the_header_else_the_file_name(self):
        self.assertEqual(qpi.map_bias(map_image(-0.05)), (-0.05, "header"))
        image = map_image(None, name="dIdV_map_-35mV_007.sxm")
        image.info["Bias"] = (-35.0, "mV")                                    # (a unit with a prefix)
        self.assertAlmostEqual(qpi.map_bias(image)[0], -0.035)
        image.info.clear()
        self.assertEqual(qpi.map_bias(image)[1], "file name")
        self.assertAlmostEqual(qpi.map_bias(image)[0], -0.035)
        self.assertAlmostEqual(qpi.bias_from_filename("QPI 0.3V.dat"), 0.3)
        self.assertIsNone(qpi.bias_from_filename("map_007.sxm"))             # a counter is not a bias
        self.assertEqual(qpi.map_bias(map_image(None, name="map_007.sxm")), (None, ""))


class StackTests(unittest.TestCase):
    def test_maps_stacked_by_energy(self):
        frames = [map_image(b) for b in BIASES[::-1]]                        # (any order)
        result = qpi.map_stack([f.channels[2].data for f in frames], list(BIASES[::-1]), frames,
                               ("LI_Demod_1_X", "A"), "sample", "s")
        self.assertTrue(qpi.is_qpi_stack(result))
        self.assertFalse(qpi.is_qpi_transform(result))
        self.assertEqual(result.shape, (PIXELS, PIXELS, len(BIASES)))
        self.assertEqual((result.sweep.name, result.sweep.unit), ("E − E_F", "eV"))
        np.testing.assert_allclose(result.sweep.values, BIASES)
        np.testing.assert_allclose(result.channels[0].data[:, :, 0], wave_map(BIASES[0]))
        self.assertEqual((result.x_size, result.y_size, result.x_offset, result.xy_unit), (SIZE, SIZE, 1e-9, "m"))
        self.assertEqual(result.topography.channels[0].name, "Z")            # (kept with the stack)
        self.assertEqual(format_quantity(-0.05, "eV"), "-50 meV")             # (energies shown in meV)

    def test_tip_bias_reverses_the_energies(self):
        result = stack("tip")
        np.testing.assert_allclose(result.sweep.values, -BIASES[::-1])
        np.testing.assert_allclose(result.channels[0].data[:, :, 0], wave_map(BIASES[-1]))
        self.assertEqual(stack("bias").sweep.unit, "V")

    def test_same_bias_averaged_other_sizes_resampled(self):
        frames = [map_image(0.0), map_image(0.0), map_image(0.1, pixels=48)]
        maps = [np.full((PIXELS, PIXELS), 1.0), np.full((PIXELS, PIXELS), 3.0), np.full((48, 48), 5.0)]
        result = qpi.map_stack(maps, [0.0, 0.0, 0.1], frames, ("dIdV", "S"))
        self.assertEqual(result.shape, (PIXELS, PIXELS, 2))
        np.testing.assert_allclose(result.channels[0].data[:, :, 0], 2.0)
        np.testing.assert_allclose(result.channels[0].data[:, :, 1], 5.0)
        notes = " ".join(str(v) for k, v in result.info.items() if k.startswith("Note"))
        self.assertIn("resampled", notes)
        self.assertIn("averaged", notes)

    def test_refused(self):
        frames = [map_image(0.0), map_image(0.1)]
        maps = [f.channels[2].data for f in frames]
        for args, words in ((([maps[0]], [0.0], frames[:1]), "at least two"),
                            ((maps, [0.0, None], frames), "No bias"),
                            ((maps, [0.0, 0.0], frames), "two different biases"),
                            ((maps, [0.0, 0.1], [frames[0], map_image(0.1, size=2 * SIZE)]), "not all of one area")):
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, words):
                qpi.map_stack(*args, ("dIdV", "S"))

    def test_grid_stack(self):
        sweep = np.linspace(0.1, -0.1, 5)                                     # (descending, as some files)
        cube = np.stack([wave_map(v, 32) for v in sweep], axis=2)
        grid = GridData(name="cits.3ds", source_path=Path("cits.3ds"), source_format="test",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=cube)],
                        sweep=Axis(name="Bias", unit="V", values=sweep), x_size=SIZE, y_size=SIZE)
        result = qpi.grid_stack(grid, cube, sweep, ("LI Demod 1 X", "A"))
        self.assertTrue(qpi.is_qpi_stack(result))
        np.testing.assert_allclose(result.sweep.values, np.sort(sweep))
        np.testing.assert_allclose(result.channels[0].data[:, :, 0], cube[:, :, -1])
        self.assertEqual(result.name, "cits.3ds (QPI maps)")


class TransformTests(unittest.TestCase):
    def test_peaks_at_the_wave_vectors(self):
        result = qpi.qpi_transform(stack(), qpi.QPISettings())
        self.assertTrue(qpi.is_qpi_transform(result))
        self.assertEqual(result.xy_unit, "1/Å")
        dq = 2 * math.pi / (SIZE / 1e-10)                                    # q step: 2π / 200 Å
        self.assertAlmostEqual(result.x_size / PIXELS, dq)
        rect, unit = qpi.map_rect(result)
        self.assertAlmostEqual(rect[0] + rect[2] / 2, -dq / 2)               # (centred: q = 0 at index n // 2)
        places, values = qpi.line_cut(result.channels[0].data, rect, (-1.0, 0.0), (1.0, 0.0), width=1,
                                      count=2 * int(1.0 / dq * 8) + 1, centred=True)
        for k, bias in enumerate(BIASES):
            with self.subTest(bias=bias):
                positive = places > 0.05
                found = places[positive][np.nanargmax(values[positive, k])]
                self.assertAlmostEqual(found, wave_q(bias), delta=dq * 0.75)
                negative = places < -0.05
                self.assertAlmostEqual(places[negative][np.nanargmax(values[negative, k])], -wave_q(bias),
                                       delta=dq * 0.75)

    def test_settings_text_and_options(self):
        settings = qpi.QPISettings(symmetry="c6v", smooth=1.0, centre=2, padding=2, scale="log")
        self.assertEqual(qpi.QPISettings.from_dict(settings.to_dict()), settings)
        text = settings.text()
        for words in ("plane subtracted", "Hann 1", "×2", "C6 + mirrors", "σ = 1", "logarithmic", "2π/λ"):
            self.assertIn(words, text)
        result = qpi.qpi_transform(stack(), settings)
        self.assertEqual(result.shape[:2], (2 * PIXELS, 2 * PIXELS))
        self.assertEqual(result.channels[0].unit, "a.u.")
        with self.assertRaises(ValueError):
            qpi.QPISettings(symmetry="c5").checked()

    def test_q_range_kept(self):
        full = qpi.qpi_transform(stack(), qpi.QPISettings())
        kept = qpi.qpi_transform(stack(), qpi.QPISettings(q_max=0.5))
        dq = full.x_size / PIXELS
        half = int(0.5 / dq)
        self.assertEqual(kept.shape[:2], (2 * half + 1, 2 * half + 1))      # (odd: q = 0 in the middle)
        self.assertEqual((kept.x_offset, kept.y_offset), (0.0, 0.0))
        centre = PIXELS // 2                                                 # (q = 0: index n // 2 from the bottom)
        top = PIXELS - 1 - (centre + half)
        np.testing.assert_allclose(kept.channels[0].data,
                                   full.channels[0].data[top:top + 2 * half + 1, centre - half:centre + half + 1])
        with self.assertRaisesRegex(ValueError, "less than one q step"):
            qpi.qpi_transform(stack(), qpi.QPISettings(q_max=0.01))
        (q_y, q_x), unit = qpi.q_limits(*qpi.pixel_step(stack()))
        self.assertAlmostEqual(q_x, math.pi / (SIZE / PIXELS / 1e-10))       # the Nyquist limit, 2π / (2 pixels)
        self.assertEqual(unit, "1/Å")

    def test_symmetrization(self):
        n = 65
        values = np.zeros((n, n))
        values[32, 32 + 10] = 1.0                                           # a spot at (+10, 0) pixels
        c4 = qpi.symmetrized(values, (1.0, 1.0), "c4")
        for row, col in ((32, 42), (42, 32), (32, 22), (22, 32)):           # and at its quarter turns
            self.assertAlmostEqual(c4[row, col], 0.25)
        mirrored = qpi.symmetrized(values, (1.0, 1.0), "mirror", mirror_angle=90.0)  # mirror line along qy
        self.assertAlmostEqual(mirrored[32, 22], 0.5)
        self.assertEqual(len(qpi.symmetry_operations("c6v")), 12)

    def test_cancel(self):
        with self.assertRaises(qpi.Cancelled):
            qpi.qpi_transform(stack(), qpi.QPISettings(), progress=lambda done, total: done < 3)


class CutTests(unittest.TestCase):
    def test_line_cut_of_a_linear_cube(self):
        rows, cols = 40, 50
        r, c = np.indices((rows, cols), dtype=float)
        cube = np.stack([c, c + 10.0 * r], axis=2)                          # (value = column; column + 10 row)
        rect = (0.0, 0.0, 50.0, 40.0)                                       # one unit per pixel
        places, values = qpi.line_cut(cube, rect, (5.5, 20.5), (35.5, 20.5), width=3)
        self.assertEqual(len(places), 31)
        np.testing.assert_allclose(places, np.arange(31.0))
        np.testing.assert_allclose(values[:, 0], np.arange(5.0, 36.0))
        np.testing.assert_allclose(values[:, 1], np.arange(5.0, 36.0) + 10.0 * 19.0)  # (row 19 from the top)
        centred, _ = qpi.line_cut(cube, rect, (5.5, 20.5), (35.5, 20.5), centred=True)
        np.testing.assert_allclose(centred, np.arange(31.0) - 15.0)
        _, outside = qpi.line_cut(cube, rect, (-10.0, 20.5), (5.0, 20.5), count=16)
        self.assertTrue(np.isnan(outside[0]).all() and np.isfinite(outside[-1]).all())
        np.testing.assert_allclose(qpi.symmetric_cut(np.array([[1.0], [2.0], [5.0]])), [[3.0], [2.0], [3.0]])

    def test_per_energy_and_even_rows(self):
        values = np.array([[1.0, 10.0], [3.0, 30.0]])
        np.testing.assert_allclose(qpi.per_energy(values, "range"), [[0.0, 0.0], [1.0, 1.0]])
        np.testing.assert_allclose(qpi.per_energy(values, "mean"), [[0.5, 0.5], [1.5, 1.5]])
        np.testing.assert_allclose(qpi.per_energy(values, "std"), [[-1.0, -1.0], [1.0, 1.0]])
        centred = values - values.mean(axis=0)                              # (a map whose mean was subtracted)
        self.assertTrue(np.isnan(qpi.per_energy(centred, "mean")).all())   # no ratio to a mean of 0
        pattern = np.arange(6.0).reshape(2, 3)
        cube = np.stack([pattern, 10.0 + 2.0 * pattern], axis=2)            # two maps: other offset and contrast
        for kind in ("std", "range"):
            with self.subTest(kind=kind):
                maps = qpi.per_energy(cube, kind)                           # each map over all its pixels
                self.assertEqual(maps.shape, cube.shape)
                np.testing.assert_allclose(maps[:, :, 0], maps[:, :, 1])
        np.testing.assert_allclose(qpi.per_energy(cube, "std")[:, :, 0].std(), 1.0)
        grid, pick = qpi.even_rows(np.array([-0.3, -0.2, -0.1, -0.05, 0.0, 0.05]))
        np.testing.assert_allclose(np.diff(grid), 0.05)
        self.assertEqual(list(pick[[0, 2, -1]]), [0, 1, 5])
        same, rows = qpi.even_rows(np.array([0.0, 1.0, 2.0]))
        self.assertEqual(list(rows), [0, 1, 2])

    def test_cut_dataset_opens_as_a_dispersion(self):
        source = stack()
        places = np.linspace(0.0, SIZE, 11)
        values = np.ones((11, len(BIASES)))
        cut = qpi.cut_dataset(source, places, values, source.sweep.values, ("dIdV", "A"), (0.0, 1e-9), (SIZE, 1e-9))
        self.assertTrue(qpi.is_qpi_cut(cut))
        self.assertEqual((cut.line_axis.name, cut.line_axis.unit), ("Distance", "m"))
        for dataset, kind in ((cut, DispersionWindow), (source, QPIWindow)):
            window = create_data_window(serialize.from_bytes(serialize.to_bytes(dataset))[0])  # (a session, a paste)
            self.addCleanup(window.deleteLater)
            self.assertIsInstance(window, kind)


LATTICE = 8.0     # pixels: the period of the synthetic square lattice
N = 128


def lattice_map(shift=(0.0, 0.0), creep: float = 1.0, defects: bool = True) -> np.ndarray:
    """A square lattice (period :data:`LATTICE`) with a slow creep along X (``creep`` pixels, one period of a sine over
    the image) and a few defects, moved by ``shift`` (dy, dx): map(r) = original(r − shift)."""
    y, x = np.indices((N, N), dtype=float)
    ry, rx = y - shift[0], x - shift[1]
    ux = creep * np.sin(2 * np.pi * ry / N)
    image = np.cos(2 * np.pi * (rx + ux) / LATTICE) + np.cos(2 * np.pi * ry / LATTICE)
    if defects:
        for dy, dx in ((30, 40), (80, 90), (100, 25), (50, 105)):
            image -= 3.0 * np.exp(-((ry - dy) ** 2 + (rx - dx) ** 2) / 18.0)
    return image


class DriftTests(unittest.TestCase):
    def test_shift_found_despite_the_lattice(self):
        reference = lattice_map()
        waves = [drift.wave_vector(p, (N, N)) for p in drift.bragg_peaks(reference)]
        for shift in ((3.3, -2.1), (-4.6, 5.2), (10.0, 7.0), (0.4, 0.2)):
            with self.subTest(shift=shift):
                image = lattice_map(shift)
                coarse = drift.image_shift(reference, image, smooth=LATTICE)   # the right lattice vector...
                np.testing.assert_allclose(coarse, shift, atol=LATTICE / 4)
                fine = drift.image_shift(reference, image, smooth=LATTICE, qs=waves)  # ... then the lattice's phases
                np.testing.assert_allclose(fine, shift, atol=0.03)

    def test_bragg_peaks_of_a_hexagonal_lattice(self):
        y, x = np.indices((N, N), dtype=float)
        period = 6.4
        image = sum(np.cos(2 * np.pi / period * (x * np.cos(a) + y * np.sin(a))) for a in (0.3, 0.3 + 2 * np.pi / 3,
                                                                                           0.3 + 4 * np.pi / 3))
        peaks = drift.bragg_peaks(image)
        self.assertEqual(len(peaks), 2)
        for peak in peaks:
            self.assertAlmostEqual(float(np.hypot(*peak)), N / period, delta=0.05)  # |k| = N / period
        angles = [math.degrees(math.atan2(p[1], p[0])) for p in peaks]
        difference = abs((angles[0] - angles[1] + 90) % 180 - 90)
        self.assertAlmostEqual(difference, 60.0, delta=0.5)                  # two directions, 60° apart
        self.assertAlmostEqual(drift.lattice_period(peaks, (N, N)), period, delta=0.01)
        self.assertEqual(drift.bragg_peaks(np.zeros((N, N))), [])             # no lattice

    def test_lawler_fujita_makes_the_lattice_phase_uniform(self):
        image = lattice_map(creep=1.5, defects=False)
        peaks = [(N / LATTICE, 0.0), (0.0, N / LATTICE)]
        corrected, ux, uy = drift.lattice_corrected(image, peaks, sigma=6.0)
        y, _x = np.indices((N, N), dtype=float)
        inner = (slice(16, -16), slice(16, -16))
        creep = 1.5 * np.sin(2 * np.pi * y / N)[inner]                        # the displacement put in
        np.testing.assert_allclose(ux[inner] - ux[inner].mean(), creep - creep.mean(), atol=0.12)
        np.testing.assert_allclose(uy[inner], 0.0, atol=0.12)
        ideal = lattice_map(creep=0.0, defects=False)
        before = np.corrcoef(image[inner].ravel(), ideal[inner].ravel())[0, 1]
        after = np.corrcoef(np.nan_to_num(corrected[inner]).ravel(), ideal[inner].ravel())[0, 1]
        self.assertLess(before, 0.9)
        self.assertGreater(after, 0.97)

    def test_correct_stack_aligns_and_corrects_every_channel(self):
        shifts = [(0.0, 0.0), (2.4, -1.7), (-3.1, 3.6)]
        maps = np.stack([lattice_map(s, creep=0.8) for s in shifts], axis=2)
        stack = GridData(name="s", source_path=Path("s"), source_format=qpi.STACK_FORMAT,
                         channels=[Channel(name="dIdV", unit="S", data=2 * maps),
                                   Channel(name="Z", unit="m", data=maps)],
                         sweep=Axis(name="E", unit="eV", values=np.array([-0.1, 0.0, 0.1])), x_size=1e-8,
                         y_size=1e-8)
        corrected, found = drift.correct_stack(stack, maps, drift.DriftSettings(), index=0)
        for k, shift in enumerate(shifts):
            np.testing.assert_allclose(found["shifts"][k], shift, atol=0.2)
        self.assertEqual(len(found["peaks"]), 2)
        r0, r1, c0, c1 = found["area"]
        self.assertLess(r1 - r0, N)                                          # (the edges not in every map: cut)
        self.assertEqual(corrected.shape, (r1 - r0, c1 - c0, 3))
        self.assertTrue(all(np.isfinite(c.data).all() for c in corrected.channels))
        self.assertAlmostEqual(corrected.x_size, 1e-8 * (c1 - c0) / N)
        z = corrected.channels[1].data
        np.testing.assert_allclose(corrected.channels[0].data, 2 * z)         # (every channel alike)
        inner = (slice(10, -10), slice(10, -10))
        for k in (1, 2):                                                     # the maps on one another
            self.assertGreater(np.corrcoef(z[inner + (k,)].ravel(), z[inner + (0,)].ravel())[0, 1], 0.97)
        single, found_single = drift.correct_stack(stack, maps[:, :, 0], drift.DriftSettings(single=True, crop=False))
        self.assertEqual(single.shape, stack.shape)
        self.assertEqual(found_single["shifts"], [(0.0, 0.0)] * 3)
        with self.assertRaisesRegex(ValueError, "Choose the alignment"):
            drift.correct_stack(stack, maps, drift.DriftSettings(align=False, lawler_fujita=False))
        with self.assertRaisesRegex(ValueError, "No lattice"):
            drift.correct_stack(stack, np.zeros_like(maps), drift.DriftSettings(align=False))
        self.assertEqual(drift.measured_area(np.pad(np.ones((5, 6), bool), ((1, 2), (3, 0)))), [1, 6, 3, 9])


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
        window.resize(1240, 720)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class QPIWindowTests(_Windows):
    def test_real_space_cut_and_spectrum_on_the_cut(self):
        window = self.window(stack())
        self.assertIsInstance(window, QPIWindow)
        self.assertFalse(window.q_space)
        self.assertTrue(window.btn_fft.isVisible())
        self.assertFalse(window.check_centred.isVisible())
        rows, cols = window.dispersion.data.shape
        self.assertEqual(rows, len(BIASES))                                 # (one row per energy, evenly spaced)
        self.assertGreater(cols, PIXELS * 0.8)
        y, half_pixel = SIZE / 2, SIZE / PIXELS / 2
        window.set_cut((half_pixel, y), (SIZE - half_pixel, y))             # from the first to the last pixel centre
        self.assertAlmostEqual(window.spin_angle.value(), 0.0)
        self.assertEqual(len(window.cut_places), PIXELS)
        np.testing.assert_allclose(window.cut_values[:, 0], wave_map(BIASES[0])[48], rtol=1e-9)
        window.spin_angle.setValue(90.0)                                    # turned about its middle
        (x0, y0), (x1, y1) = window.cut()
        self.assertAlmostEqual(x0 / SIZE, 0.5)
        self.assertAlmostEqual(abs(y1 - y0) / SIZE, 1 - 1 / PIXELS)
        window._on_dispersion_clicked(0, 5)                                 # the top row: the highest energy
        self.assertEqual(window.slider.value(), len(BIASES) - 1)
        self.assertEqual(window._cut_index, 5)
        x, y = window.curve.getData()
        np.testing.assert_allclose(y, window.cut_values[5])
        text, description = window.data_text(window.spectrum, header=False)
        self.assertIn("spectrum on the cut", description)
        text, description = window.data_text(window.dispersion)
        self.assertEqual(len(text.strip().splitlines()), len(BIASES))
        opened = []
        window.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        self.assertIs(window.spectrum.parentWidget(), window.right)              # (beside the dispersion)
        window.spectrum.create_button.clicked.emit(window.spectrum.create_button)  # Create window: the spectrum
        np.testing.assert_allclose(opened[-1][0].channels[0].data, window.cut_values[5])
        self.assertIn("spectrum on the cut", opened[-1][0].name)
        window.combo_energy.setCurrentIndex(2)                              # each energy 0 … 1
        self.assertAlmostEqual(float(np.nanmax(window.dispersion.data)), 1.0)
        window._on_map_clicked(3, 4)                                         # the spectrum of a point again
        self.assertIsNone(window._cut_index)

    def test_create_window_in_each_panel_and_the_3d_window(self):
        """Create window in the corner of the map, the dispersion and the 3D view, beside the "A" button (user's
        wish; shown with the mouse over it): the map shown as an image, the cut as a dispersion window, the 3D view as
        a window of its own — drawn again from its own data, kept by sessions and copies."""
        window = self.window(stack())
        opened = []
        window.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        for plot in (window.map, window.dispersion):
            button, item = plot.create_button, plot.plot
            self.assertEqual(button.text, "Create window")
            self.assertFalse(button.isVisible())                            # (with the mouse over the map only)
            item.mouseHovering = True
            item.updateButtons()
            self.assertTrue(button.isVisible())
            auto = item.mapRectFromItem(item.autoBtn, item.autoBtn.boundingRect())
            self.assertGreaterEqual(button.pos().x(), auto.width())          # (right of the "A")
            self.assertAlmostEqual(button.pos().y() + button.boundingRect().height(), item.size().height())
            item.mouseHovering = False
            item.updateButtons()
            self.assertFalse(button.isVisible())
        corner = window.panel3d.create_button
        self.assertEqual(corner.text(), "Create window")
        self.assertIs(corner.parentWidget(), window.panel3d.view)           # (in the view's lower left corner)
        window.slider.setValue(2)
        window.map.create_button.clicked.emit(window.map.create_button)
        image, _state = opened[-1]
        self.assertIsInstance(image, ImageData)
        np.testing.assert_allclose(image.channels[0].data, window.processed_map())
        window.dispersion.create_button.clicked.emit(window.dispersion.create_button)
        self.assertTrue(qpi.is_qpi_cut(opened[-1][0]))
        window.set_cut((2e-9, 3e-9), (15e-9, 12e-9))
        window.combo_energy.setCurrentIndex(2)                              # (each energy 0 … 1: the sheet too)
        corner.click()
        dataset, state = opened[-1]
        view = self.window(dataset)
        view.apply_view_state(state)
        self.assertIsInstance(view, Stack3DWindow)
        self.assertIsNone(view.active_plot())                               # (no tool bar: a picture)
        self.assertIs(view.picture_view(), view.panel.view)
        mine, theirs = view.stack_scene(), window.stack_scene()
        self.assertEqual([e for e, _ in mine.maps], [e for e, _ in theirs.maps])
        self.assertEqual(mine.current, theirs.current)
        np.testing.assert_allclose(np.ravel(mine.cut), np.ravel(theirs.cut))
        np.testing.assert_allclose(mine.dispersion_edges, theirs.dispersion_edges)
        self.assertEqual(mine.dispersion.size(), theirs.dispersion.size())
        self.assertEqual(mine.maps[0][1].pixel(10, 10), theirs.maps[0][1].pixel(10, 10))  # (the same colours)
        view.slider.setValue(0)                                              # the map outlined: its own
        self.assertEqual(view.stack_scene().current, float(BIASES[0]))
        self.assertEqual(window.slider.value(), 2)                           # (the source window unchanged)
        saved = serialize.to_bytes(dataset, {"state": view.view_state()})    # (sessions, Edit ▸ Paste)
        again, extra = serialize.from_bytes(saved)
        reopened = self.window(again)
        reopened.apply_view_state(extra["state"])
        self.assertIsInstance(reopened, Stack3DWindow)
        self.assertEqual(reopened.slider.value(), 0)
        self.assertEqual(len(reopened.stack_scene().maps), len(view.stack_scene().maps))
        window.set_3d_shown(False)                                           # 3D view off: its Create window too
        self.assertFalse(corner.isVisibleTo(window))

    def test_line_cut_hidden(self):
        """Line cut off (user's wish): its line, controls, dispersion and sheet in the 3D view go — Drift correction
        and the Fourier transform stay; the spectrum of the point clicked; kept with the window; on again: as it was."""
        window = self.window(stack())
        self.assertTrue(window.check_cut.isChecked())
        window.set_cut((2e-9, 3e-9), (15e-9, 12e-9))
        window._on_dispersion_clicked(0, 5)                                  # the spectrum of a place on the cut
        self.assertIsNotNone(window._cut_index)
        window.check_cut.setChecked(False)
        self.assertFalse(window.dispersion.isVisible())
        self.assertFalse(window.cut_controls.isVisible())
        self.assertFalse(window.roi.isVisible())
        self.assertTrue(window.btn_fft.isVisible() and window.btn_drift.isVisible())
        self.assertTrue(window.spectrum.isVisible())
        self.assertIsNone(window._cut_index)                                 # (the point clicked)
        self.assertIn("at point", window.spectrum.getPlotItem().titleLabel.text)
        scene = window.stack_scene()
        self.assertIsNone(scene.cut)
        self.assertIsNone(scene.dispersion)
        self.assertEqual(window.stack3d_dataset()[0].metadata["Stack 3D view"]["cut"], {})
        window.spin_width.setValue(7)                                        # (not drawn while off)
        other = self.window(stack())
        other.apply_view_state(window.view_state())
        self.assertFalse(other.cut_shown())
        self.assertFalse(other.dispersion.isVisibleTo(other))
        window.check_cut.setChecked(True)
        self.assertTrue(window.dispersion.isVisible() and window.roi.isVisible())
        np.testing.assert_allclose(np.ravel(window.cut()), [2e-9, 3e-9, 15e-9, 12e-9])  # where it was
        self.assertIsNotNone(window.stack_scene().cut)
        other.apply_view_state(window.view_state())
        self.assertTrue(other.cut_shown())
        self.assertTrue(other.dispersion.isVisibleTo(other))

    def test_create_window_of_a_grid_map(self):
        """A grid spectroscopy window: Create window in the map's corner too (user's wish): the map shown."""
        sweep = np.linspace(-0.1, 0.1, 5)
        cube = np.stack([wave_map(v, 32) for v in sweep], axis=2)
        grid = GridData(name="cits.3ds", source_path=Path("cits.3ds"), source_format="test",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=cube)],
                        sweep=Axis(name="Bias", unit="V", values=sweep), x_size=SIZE, y_size=SIZE)
        window = self.window(grid)
        self.assertIsInstance(window, GridWindow)
        self.assertNotIsInstance(window, QPIWindow)
        opened = []
        window.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        window.slider.setValue(3)
        window.map.create_button.clicked.emit(window.map.create_button)
        image, state = opened[-1]
        self.assertIsInstance(image, ImageData)
        np.testing.assert_allclose(image.channels[0].data, cube[:, :, 3])
        self.assertIn("50 mV", image.name)                                  # (the map at that bias)
        self.assertIsNotNone(window.spectrum.create_button)                 # (the spectrum's: in its corner too)

    def test_view_state_round_trip_and_open_cut(self):
        window = self.window(stack())
        window.set_cut((2e-9, 3e-9), (15e-9, 12e-9))
        window.spin_width.setValue(5)
        window.combo_energy.setCurrentIndex(1)
        state = window.view_state()
        other = self.window(stack())
        other.apply_view_state(state)
        np.testing.assert_allclose(np.ravel(other.cut()), np.ravel(window.cut()))
        self.assertEqual(other.spin_width.value(), 5)
        self.assertEqual(other.energy_normalisation(), "mean")
        opened = []
        window.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        window.open_cut()
        cut, cut_state = opened[0]
        self.assertTrue(qpi.is_qpi_cut(cut))
        self.assertEqual(cut.positions.shape, (1, len(window.cut_places), 2))  # (on the sample: Localize)
        self.assertAlmostEqual(cut.positions[0, 0, 0], 1e-9 - SIZE / 2 + 2e-9)
        line = self.window(cut)
        line.apply_view_state(cut_state)
        self.assertIsInstance(line, DispersionWindow)
        self.assertEqual(line.r_name, "Distance")
        self.assertIn("each energy", line.label)

    def test_colour_scale_of_the_maps_and_each_map_normalised(self):
        frames = [map_image(b) for b in BIASES]
        maps = [f.channels[2].data.copy() for f in frames]
        maps[4][10, 10] = 5e-9                                              # a bright spot (an impurity)
        result = qpi.map_stack(maps, list(BIASES), frames, ("LI_Demod_1_X", "A"))
        window = self.window(result)
        window.slider.setValue(4)
        self.assertFalse(window.robust_maps)                                # (as the map's image window)
        np.testing.assert_allclose(window.map.colorbar.levels(), (maps[4].min(), 5e-9), rtol=1e-9)
        np.testing.assert_allclose(window.map_levels(maps[4]), (maps[4].min(), 5e-9), rtol=1e-9)  # (the 3D view)
        self.assertGreater(float(np.nanmax(window.dispersion.data)), 0.0)
        image, _state = window.map_dataset()                                # the map's Create window: the same colours
        self.assertNotIn("Colour scale", image.info)
        sweep = np.linspace(-0.1, 0.1, 5)                                   # the maps of a grid: as its window
        cube = np.stack([wave_map(v, 32) for v in sweep], axis=2)
        cube[5, 5, 2] = 5e-9
        grid = GridData(name="cits.3ds", source_path=Path("cits.3ds"), source_format="test",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=cube)],
                        sweep=Axis(name="Bias", unit="V", values=sweep), x_size=SIZE, y_size=SIZE)
        grid_window = self.window(qpi.grid_stack(grid, cube, sweep, ("LI Demod 1 X", "A")))
        grid_window.slider.setValue(2)
        self.assertTrue(grid_window.robust_maps)
        self.assertLess(grid_window.map.colorbar.levels()[1], 2e-9)        # (the spike left out)
        self.assertTrue(self.window(qpi.qpi_transform(result)).robust_maps)  # (q-space: the peaks at q = 0)

        window.set_map_normalisation("std")                                 # Each map: (x − mean) ÷ σ
        shown = window.processed_map()
        self.assertAlmostEqual(float(shown.mean()), 0.0, places=9)
        self.assertAlmostEqual(float(shown.std()), 1.0, places=9)
        self.assertEqual(window.unit(), "")
        self.assertIn("each map (x − mean) ÷ σ", window.label())
        self.assertIn("each map", window.processing_label.text())
        window._on_map_clicked(3, 4)                                         # the spectra follow
        np.testing.assert_allclose(window.curve.yData, window.cube()[3, 4, :])
        self.assertEqual(window.dispersion_quantity()[1], "")
        self.assertIn("each map", window.fourier_transform(qpi.QPISettings()).info["Processing of the maps"])
        other = self.window(result)
        other.apply_view_state(window.view_state())
        self.assertEqual(other.map_normalisation(), "std")
        self.assertEqual(other.combo_maps.currentText(), "(x − mean) ÷ σ")
        np.testing.assert_allclose(other.cube(), window.cube())
        saved, state = window.processed_dataset()                           # Save As: the maps normalised
        self.assertIn("each map", saved.channels[0].name)
        np.testing.assert_allclose(saved.channels[0].data[:, :, 4].std(), 1.0)
        self.assertEqual(state["map_normalisation"], "none")
        window.set_map_normalisation("none")
        np.testing.assert_allclose(window.processed_map(), maps[4])         # the values as measured again

    def test_fourier_transform_window(self):
        window = self.window(stack())
        window.apply_step("smooth")                                         # (the maps as shown are transformed)
        result = window.fourier_transform(qpi.QPISettings())
        self.assertIn("smooth", result.info["Processing of the maps"].lower())
        q_window = self.window(result)
        self.assertTrue(q_window.q_space)
        self.assertFalse(q_window.btn_fft.isVisible())
        self.assertEqual(q_window.map.labels["x"][0], "qx")
        (x0, y0), (x1, y1) = q_window.cut()
        self.assertAlmostEqual(x0, -x1)                                     # through q = 0
        handles = q_window.roi.getHandles()
        q_window.roi.movePoint(handles[1], QtCore.QPointF(0.6, 0.0))        # one end dragged: the other follows
        APP.processEvents()
        (x0, y0), (x1, y1) = q_window.cut()
        self.assertAlmostEqual(x0, -0.6, places=6)
        dq = q_window.dataset.x_size / q_window.dataset.shape[1]
        for k, bias in enumerate(BIASES):
            with self.subTest(bias=bias):
                places, values = q_window.cut_places, q_window.cut_values[:, k]
                positive = places > 0.05
                self.assertAlmostEqual(places[positive][np.nanargmax(values[positive])], wave_q(bias), delta=dq)
        q_window.check_symmetric.setChecked(True)
        np.testing.assert_allclose(q_window.cut_values, q_window.cut_values[::-1])
        image, _state = q_window.map_dataset()                              # the map as an image: qx, qy axes
        self.assertEqual([a.name for a in image.axes], ["qx", "qy"])
        self.assertAlmostEqual(float(np.mean(image.axes[0].values)), -dq / 2)
        hovered = []
        q_window.readout.setText = hovered.append
        q_window._on_hover((0.25, 0.0, 10, 10, 1.0))
        self.assertIn("λ = 25.13 Å", hovered[-1])                           # 2π / 0.25 Å⁻¹

    def test_derivative_and_filters_of_the_maps(self):
        """Image tool bar ▸ Derivative / Nonlinear filters on a QPI stack (user's wish): every map, the spectra as
        they are; the map, the dispersion and the Fourier transform named after them."""
        window = self.window(stack())
        spectrum = np.array(window.cube()[3, 4, :])
        window.apply_step("derivative")
        k = window.slider.value()
        np.testing.assert_allclose(window.processed_map(), np.gradient(wave_map(BIASES[k]), axis=1), atol=1e-20)
        np.testing.assert_allclose(window.cube()[3, 4, :], spectrum)       # (the spectra as they are)
        name = f"d{window.label()}/dx (per pixel)"
        self.assertEqual(window.displayed_quantity(), (name, "A"))
        self.assertEqual(window.map.labels["z"], (name, "A"))
        self.assertEqual(window.dispersion_quantity()[0], name)            # the cut through the maps as shown
        rect, _unit = window._spatial_rect()
        places, values = qpi.line_cut(window.shown_cube(), rect, *window.cut(), window.spin_width.value())
        np.testing.assert_allclose(window.cut_values, values)
        self.assertEqual(window.transform_source()[1], (name, "A"))
        self.assertIn("derivative", window.fourier_transform(qpi.QPISettings()).info["Processing of the maps"])
        window.set_history([{"step": "rank_filter", "filter": "median", "size": 3}])
        self.assertIn("maps median filter", window.processing_text())
        self.assertEqual(window.displayed_quantity(), (window.label(), "A"))

    def test_mirror_of_a_stack_and_its_cut(self):
        """Image tool bar ▸ Mirror of a QPI stack (user's wish): a new stack mirrored with its line cut (the same
        dispersion); in q-space about q = 0 exactly (qx → −qx: q = 0 stays on its pixel)."""
        window = self.window(stack())
        window.apply_step("smooth")
        window.set_cut((2e-9, 3e-9), (15e-9, 12e-9))
        mirrored, state = window.mirrored("horizontal")
        self.assertEqual(mirrored.name, f"{window.dataset.name} (horizontal mirror)")
        np.testing.assert_allclose(mirrored.channels[0].data, window.dataset.channels[0].data[:, ::-1])
        other = self.window(mirrored)
        other.apply_view_state(state)
        self.assertIsInstance(other, QPIWindow)
        self.assertEqual(other.history, ["smooth"])                         # the maps processed as here
        np.testing.assert_allclose(np.ravel(other.cut()), [SIZE - 2e-9, 3e-9, SIZE - 15e-9, 12e-9])
        np.testing.assert_allclose(other.cut_values, window.cut_values, rtol=1e-9, atol=1e-22)  # the same cut

        q_window = self.window(qpi.qpi_transform(stack()))
        q_window.set_cut((-0.5, 0.1), (0.5, -0.1))
        for kind, axis in (("horizontal", 1), ("vertical", 0)):
            with self.subTest(kind=kind):
                flipped, state = q_window.mirrored(kind)
                np.testing.assert_allclose(flipped.channels[0].data,
                                           np.flip(q_window.dataset.channels[0].data, axis=axis))
                (x0, y0, w, h), _ = qpi.map_rect(q_window.dataset)
                (nx0, ny0, nw, nh), _ = qpi.map_rect(flipped)
                count = q_window.dataset.shape[1 - axis]
                old = ((x0, w) if axis == 1 else (y0, h))
                new = ((nx0, nw) if axis == 1 else (ny0, nh))
                centres = lambda start, size: start + (np.arange(count) + 0.5) * size / count  # noqa: E731
                np.testing.assert_allclose(centres(*new), -centres(*old)[::-1], atol=1e-12)  # q → −q, exactly
                other = self.window(flipped)
                other.apply_view_state(state)
                self.assertTrue(other.q_space)
                (sx, sy), (ex, ey) = other.cut()
                expected = [0.5, 0.1, -0.5, -0.1] if kind == "horizontal" else [-0.5, -0.1, 0.5, 0.1]
                np.testing.assert_allclose([sx, sy, ex, ey], expected, atol=1e-9)  # (still through q = 0)
                np.testing.assert_allclose(other.cut_values, q_window.cut_values, rtol=1e-7, atol=1e-30)

    def test_symmetric_axis_of_a_cut_anywhere(self):
        window = self.window(stack())                                       # real space: the distance from the middle
        window.set_cut((2e-9, 10e-9), (14e-9, 10e-9))
        np.testing.assert_allclose(window.cut_places[[0, -1]], [0.0, 12e-9])
        window.check_middle.setChecked(True)
        np.testing.assert_allclose(window.cut_places[[0, -1]], [-6e-9, 6e-9])
        self.assertIn("axis from the middle", window.cut_dataset().info["Processing"])

        q_window = self.window(qpi.qpi_transform(stack()))
        self.assertTrue(q_window.check_middle.isChecked())                  # through q = 0: always symmetric
        self.assertFalse(q_window.check_middle.isEnabled())
        self.assertFalse(q_window.check_symmetric.isEnabled())              # (|F(q)| = |F(−q)|: nothing to average)
        q_window.check_centred.setChecked(False)
        self.assertFalse(q_window.check_middle.isChecked())                 # (as chosen: off)
        self.assertFalse(q_window.check_symmetric.isEnabled())
        q_window.set_cut((0.05, 0.1), (0.45, 0.1))                           # a line not through q = 0
        self.assertAlmostEqual(q_window.cut_places[0], 0.0)
        q_window.check_middle.setChecked(True)
        np.testing.assert_allclose(q_window.cut_places[[0, -1]], [-0.2, 0.2])
        self.assertTrue(q_window.check_symmetric.isEnabled())
        symmetric = qpi.symmetric_cut(q_window.cut_values)
        q_window.check_symmetric.setChecked(True)                           # averaged about the middle of the line
        np.testing.assert_allclose(q_window.cut_values, symmetric)
        np.testing.assert_allclose(symmetric, symmetric[::-1])
        self.assertIn("about its middle", q_window.cut_dataset().info["Processing"])
        other = self.window(qpi.qpi_transform(stack()))
        other.apply_view_state(q_window.view_state())
        self.assertTrue(other.check_middle.isChecked() and other.check_middle.isEnabled())
        np.testing.assert_allclose(other.cut_values, q_window.cut_values)
        q_window.check_centred.setChecked(True)                             # through q = 0 again
        self.assertTrue(q_window.check_middle.isChecked() and not q_window.check_symmetric.isEnabled())

    def test_normalisations_explained_under_the_mouse(self):
        window = self.window(stack())
        for combo in (window.combo_energy, window.combo_maps):
            tips = [combo.itemData(k, QtCore.Qt.ItemDataRole.ToolTipRole) for k in range(combo.count())]
            self.assertEqual(tips, [text for _name, text in qpi.ENERGY_NORMALISATIONS.values()])
            self.assertIn("standard deviation", combo.toolTip())

    def test_3d_view_shown_copied_and_saved(self):
        window = self.window(stack())
        self.assertTrue(window.check_3d.isChecked() and window.panel3d.isVisible())  # (shown at first)
        indices = window.stack_indices()
        self.assertIn(window.slider.value(), indices)
        self.assertEqual(indices, sorted(set(indices)))
        self.assertGreaterEqual(len(indices), min(window.panel3d.settings.slices, len(BIASES)))
        scene = window.stack_scene()
        self.assertEqual([energy for energy, _ in scene.maps], [float(window.v[k]) for k in indices])
        self.assertIsNotNone(scene.dispersion)
        (sx, sy), (ex, ey) = scene.cut
        self.assertTrue(0 <= min(sx, sy, ex, ey) and max(sx, sy, ex, ey) <= 1)
        picture = window.panel3d.view.picture()
        pixels = np.frombuffer(picture.convertToFormat(picture.Format.Format_RGB32).constBits(), np.uint8)
        pixels = pixels.reshape(picture.height(), picture.width(), 4)
        self.assertGreater(np.count_nonzero(pixels[..., :3].min(axis=2) < 200), 1000)  # the maps drawn
        red = (pixels[..., 2] > 180) & (pixels[..., 1] < 90) & (pixels[..., 0] < 90)  # (BGRA): the map shown
        self.assertGreater(np.count_nonzero(red), 30)
        self.assertIsNone(window.picture_view())                            # Copy, Save As: the plots...
        QtTest.QTest.mouseClick(window.panel3d.view, QtCore.Qt.MouseButton.LeftButton)
        self.assertIs(window.picture_view(), window.panel3d.view)           # ... the 3D view once clicked
        with tempfile.TemporaryDirectory() as folder:
            message = export.save(Path(folder) / "stack.png", export.PNG, window, window.map, dpi=96)
            self.assertIn("3D view", message)
            self.assertTrue((Path(folder) / "stack.png").stat().st_size > 1000)
        QtTest.QTest.mouseClick(window.map.viewport(), QtCore.Qt.MouseButton.LeftButton)
        self.assertIsNone(window.picture_view())                            # another plot clicked
        window.panel3d.spin_slices.setValue(3)
        window.panel3d.spin_opacity.setValue(60)
        window.check_3d.setChecked(False)
        self.assertFalse(window.panel3d.isVisible())
        state = window.view_state()
        other = self.window(stack())
        other.apply_view_state(state)
        self.assertFalse(other.check_3d.isChecked() or other.panel3d.isVisible())
        self.assertEqual((other.panel3d.settings.slices, other.panel3d.settings.opacity), (3, 0.6))
        render = stack_picture(StackScene(maps=[]), Stack3DSettings(), 50, 40)  # (nothing to draw: blank)
        self.assertEqual((render.width(), render.height()), (50, 40))
        self.assertEqual(Stack3DSettings.from_dict({"tilt": 120, "slices": 0}).tilt, 85.0)

    def test_drift_correction_of_a_stack(self):
        shifts = [(0.0, 0.0), (1.6, -2.2), (-2.5, 1.9)]
        energies = [-0.1, 0.0, 0.1]
        frames = [ImageData(name=f"m_{e * 1e3:+.0f}mV.sxm", source_path=Path("m.sxm"), source_format="test",
                            channels=[Channel(name="Z", unit="m", data=1e-10 * lattice_map(s, creep=0.8)),
                                      Channel(name="LI_Demod_1_X", unit="A", data=1e-12 * lattice_map(s, creep=0.8))],
                            info={"Bias": (e, "V")}, x_size=1e-8, y_size=1e-8) for s, e in zip(shifts, energies)]
        source = qpi.map_stack([f.channels[1].data for f in frames], energies, frames, ("LI_Demod_1_X", "A"),
                               extra=[("Z", "m", [f.channels[0].data for f in frames])])
        self.assertEqual([c.name for c in source.channels], ["LI_Demod_1_X", "Z"])  # (the topography of each map)
        window = self.window(source)
        window.slider.setValue(0)
        dialog = DriftCorrectionDialog(window)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.combo_reference.currentData(), "Z")          # the topography of each map, at first
        self.assertEqual(len(dialog.peaks), 2)
        self.assertAlmostEqual(dialog.spin_sigma.value(), 2 * LATTICE * 1e-8 / N / 1e-9, delta=0.05)  # 2 periods, nm
        dialog.preview()
        self.assertIn("displaced by up to", dialog.label_found.text())
        settings = dialog.settings()
        self.assertTrue(settings.align and settings.lawler_fujita and not settings.single)
        corrected, found = window.drift_corrected(settings, dialog.reference())
        for k, shift in enumerate(shifts):
            np.testing.assert_allclose(found["shifts"][k], shift, atol=0.2)
        self.assertIn("Lawler–Fujita", corrected.info["Drift correction"])
        self.assertIn("Drift: largest shift", corrected.info)
        self.assertTrue(qpi.is_qpi_stack(corrected))
        opened = []
        window.open_with_state.connect(lambda dataset, state: opened.append((dataset, state)))
        original = DriftCorrectionDialog.exec
        DriftCorrectionDialog.exec = lambda d: QtWidgets.QDialog.DialogCode.Accepted
        try:
            result = window.drift_correction_dialog()
        finally:
            DriftCorrectionDialog.exec = original
        self.assertIs(opened[-1][0], result)
        self.assertNotIn("map", opened[-1][1])                               # (another frame: its own zoom)
        new = self.window(result)
        new.apply_view_state(opened[-1][1])
        self.assertIsInstance(new, QPIWindow)
        self.assertEqual(new.dataset.shape[2], 3)

    def test_drift_pictures_keep_the_proportions(self):
        """Points twice as high as wide (N × N over 10 nm × 20 nm): the pictures in the frame's proportions, the
        transform in its k ranges (1/W × 1/H) — never squared by force."""
        energies = [-0.1, 0.1]
        frames = [ImageData(name=f"m_{e * 1e3:+.0f}mV.sxm", source_path=Path("m.sxm"), source_format="test",
                            channels=[Channel(name="Z", unit="m", data=1e-10 * lattice_map()),
                                      Channel(name="LI_Demod_1_X", unit="A", data=1e-12 * lattice_map())],
                            info={"Bias": (e, "V")}, x_size=1e-8, y_size=2e-8) for e in energies]
        source = qpi.map_stack([f.channels[1].data for f in frames], energies, frames, ("LI_Demod_1_X", "A"),
                               extra=[("Z", "m", [f.channels[0].data for f in frames])])
        dialog = DriftCorrectionDialog(self.window(source))
        self.addCleanup(dialog.deleteLater)
        dialog.check_lf.setChecked(False)                                     # (the corrected picture: the map)
        dialog.preview()
        ratios = [float(box.state["aspectLocked"]) for box in dialog.boxes]  # screen px per X ÷ per Y unit
        self.assertAlmostEqual(ratios[0], 0.5)                                # a point: ½ as wide as high
        self.assertAlmostEqual(ratios[1], 2.0)                                # in k: 1/10 nm × 1/20 nm
        self.assertAlmostEqual(ratios[2], 0.5)

    def test_transform_dialog_settings_kept(self):
        store = QtCore.QSettings(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, "qpi_test")
        store.clear()
        dialog = QPITransformDialog(store=store)
        self.assertEqual(dialog.settings(), qpi.QPISettings())
        dialog.combo_symmetry.setCurrentIndex(dialog.combo_symmetry.findData("c6v"))
        dialog.spin_smooth.setValue(1.5)
        self.assertTrue(dialog.spin_mirror.isEnabled())
        dialog.accept()
        again = QPITransformDialog(store=store, step=qpi.pixel_step(stack()))
        self.assertEqual((again.settings().symmetry, again.settings().smooth), ("c6v", 1.5))
        self.assertIn("±1.51 1/Å", again.label_limits.text())                # (the whole transform)
        again.combo_unit.setCurrentIndex(again.combo_unit.findData("nm"))
        self.assertIn("±15.1 1/nm", again.label_limits.text())
        again.spin_qmax.setValue(0.6)
        self.assertEqual(again.settings().q_max, 0.6)
        for d in (dialog, again):
            d.deleteLater()


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1300, 850)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_menu_dialog_and_windows(self):
        main = self.main
        self.assertIn("&QPI data analysis...", [a.text() for a in main.advanced_menu.actions()])
        for bias in BIASES[::-1]:
            main.add_data_window(map_image(bias))
        topography = map_image(0.3, name="topo.sxm", channels=[Channel(name="Z", unit="m",
                                                                         data=np.zeros((PIXELS, PIXELS)))])
        main.add_data_window(topography)
        APP.processEvents()
        dialog = QPIStackDialog(main.image_windows(), [], parent=main, store=main.settings)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.table.rowCount(), len(BIASES) + 1)
        self.assertEqual(len(dialog.ticked_rows()), len(BIASES))           # (the topography: no dI/dV, unticked)
        first = dialog.ticked_rows()[0]
        self.assertEqual(dialog.row_signal(first), "LI_Demod_1_X")
        self.assertAlmostEqual(dialog.row_bias(0), -0.2)                     # (sorted by bias)
        self.assertEqual(dialog.edit_name.text(), "qpi (QPI maps)")
        dialog.combo_direction.setCurrentText("Average")
        result = dialog.make_stack()
        np.testing.assert_allclose(result.channels[0].data[:, :, 0], 1.25 * wave_map(-0.2))  # (fwd/bwd average)
        dialog.table.item(0, 3).setText("")                                 # a bias missing
        with self.assertRaisesRegex(ValueError, "No bias"):
            dialog.make_stack()
        follower = main.qpi_dialog()                                         # a window of its own (not modal)
        self.assertIsInstance(follower, QPIStackDialog)
        self.assertTrue(follower.isVisible())
        self.assertIs(main.qpi_dialog(), follower)                         # (one at a time: brought to the front)
        self.assertNotIn("Add files...", [b.text() for b in follower.findChildren(QtWidgets.QPushButton)])
        follower.accept()                                                    # Make stack: the stack in a new window
        APP.processEvents()
        self.assertIsNone(main.qpi_stack_dialog)
        widget = main.data_windows()[-1].widget()
        self.assertIsInstance(widget, QPIWindow)
        self.assertIs(widget.store, main.settings)
        before = len(main.data_windows())
        widget.open_cut()                                                   # opened by the main window
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        self.assertIsInstance(main.data_windows()[-1].widget(), DispersionWindow)

    def test_dialog_follows_the_image_browser(self):
        """QPI data analysis follows the files selected in the data browser (no Add buttons), with Auto-select
        similar files, as Gate dependent STS analysis does — also when the browser's selection changes while it is
        open."""
        folder = Path(tempfile.mkdtemp())
        series = [sf.write_createc_dat(folder / f"dIdV_{b:+d}mV_{k:03d}.dat") for k, b in enumerate((-20, 0, 20), 1)]
        selected = []

        class Browser:  # (the data browser's side of it)
            def selected_paths(self):
                return chosen

            def listed_paths(self):
                return [*series, folder / "topo.dat"]

            def select_paths(self, paths):
                selected.append(list(paths))

        chosen = series[:1]
        dialog = self.main.qpi_dialog(Browser())
        self.assertNotIn("Add the files selected in the data browser",
                         [b.text() for b in dialog.findChildren(QtWidgets.QPushButton)])
        self.assertEqual(dialog.file_paths(), series[:1])
        chosen = series[:2]
        self.main._gate_follow(Browser())                                   # the browser's selection changed
        self.assertEqual(dialog.file_paths(), series[:2])
        self.assertEqual(len(dialog.ticked_rows()), 2)
        dialog.check_similar.setChecked(True)
        self.assertEqual(dialog.file_paths(), series)
        self.assertEqual(selected[-1], series)
        chosen = series[2:]
        dialog.check_similar.setChecked(False)
        self.main._gate_follow(Browser())
        self.assertEqual(dialog.file_paths(), series[2:])
        dialog.close()
        APP.processEvents()
        self.assertIsNone(self.main.qpi_stack_dialog)

    def test_image_tools_of_a_qpi_stack(self):
        """Derivative, Derivative advanced, Nonlinear filters, Mirror and Find Maximum and Minimum on a QPI stack
        (user's wish), in q-space too: the extremes at their qx, qy."""
        main = self.main
        window = main.add_data_window(qpi.qpi_transform(stack()))
        w = window.widget()
        APP.processEvents()
        main._update_process_actions()
        self.assertTrue(w.q_space)
        for key in ("derivative", "derivative_advanced", "rank_filter", "mirror_horizontal", "mirror_vertical",
                    "extremes"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        for key in ("image_redimension", "image_recalibrate"):              # (still a grid's only)
            self.assertFalse(main.process_actions[key].isEnabled(), key)
        main.apply_process("derivative")
        self.assertEqual(w.history, ["derivative"])
        main.undo_process()
        self.assertEqual(w.history, [])
        mirrored = main.mirror_image("vertical").widget()
        self.assertIsInstance(mirrored, QPIWindow)
        self.assertTrue(mirrored.q_space)
        main.mdi.setActiveSubWindow(window)
        main.toggle_extremes()
        self.assertIs(main._extremes[0], w)
        rows, cols = w.map.data.shape
        high, low = main._extremes_drawn(w, [0, rows, 0, cols])
        self.assertAlmostEqual(high, float(np.nanmax(w.processed_map())))
        self.assertAlmostEqual(low, float(np.nanmin(w.processed_map())))
        qx, qy = (float(v[0]) for v in main._extremes[2][2].getData())     # ▲ at the wave's peak: ±q along qx
        dq = w.dataset.x_size / cols
        self.assertAlmostEqual(abs(qx), wave_q(BIASES[w.slider.value()]), delta=dq)
        self.assertAlmostEqual(qy, 0.0, delta=dq)
        self.assertIn("Maximum", w.readout.text())
        main.toggle_extremes()
        self.assertIsNone(main._extremes)

    def test_grid_source(self):
        sweep = np.linspace(-0.1, 0.1, 5)
        cube = np.stack([wave_map(v, 32) for v in sweep], axis=2)
        grid = GridData(name="cits.3ds", source_path=Path("cits.3ds"), source_format="test",
                        channels=[Channel(name="Current", unit="A", data=cube * 0.1),
                                  Channel(name="LI Demod 1 X", unit="A", data=cube)],
                        sweep=Axis(name="Bias", unit="V", values=sweep), x_size=SIZE, y_size=SIZE)
        sub = self.main.add_data_window(grid)
        widget = sub.widget()
        self.assertIsInstance(widget, GridWindow)
        dialog = QPIStackDialog([], [widget], active=widget, parent=self.main)
        self.addCleanup(dialog.deleteLater)
        self.assertTrue(dialog.radio_grid.isChecked())
        self.assertEqual(dialog.combo_grid_signal.currentData(), "LI Demod 1 X")  # (the grid shows the current)
        result = dialog.make_stack()
        np.testing.assert_allclose(result.channels[0].data, cube)
        dialog.combo_grid_signal.setCurrentIndex(0)                         # as shown: the current
        self.assertEqual(dialog.make_stack().channels[0].name, "Current")
        self.assertEqual(stack_name(["a.sxm"]), "QPI maps (1 maps)")


if __name__ == "__main__":
    unittest.main()
