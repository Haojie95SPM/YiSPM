# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Miscellaneous ▸ Synthetic image (user's wish): plane waves (their values, periodic wave
vectors), lattices of Gaussian atoms (places, widths, Bragg peaks, bases, a domain wall, a periodic modulation,
vacancies), steps, islands and bumps, imperfections (tilt, noise, line noise), the dataset made; the window (models,
materials, waves, settings kept, Create window) and its menu."""

from __future__ import annotations

import json
import math
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.lattice import LatticeSettings  # noqa: E402
from yispm.gui.synthesis_dialog import STATE_KEY, SyntheticImageDialog, fourier_picture  # noqa: E402
from yispm.processing import synthesis as syn  # noqa: E402

NM, PM = 1e-9, 1e-12


def peak_k(z: np.ndarray, frame: syn.Frame) -> tuple[float, float]:
    """(kₓ, k_y) of the strongest Fourier component of ``z`` (cycles per metre; y upwards)."""
    modulus = np.abs(np.fft.fftshift(np.fft.fft2((z - z.mean())[::-1])))
    rows, cols = z.shape
    r, c = np.unravel_index(int(np.argmax(modulus)), modulus.shape)
    return (c - cols // 2) / frame.width, (r - rows // 2) / frame.height


class PlaneWaveTests(unittest.TestCase):
    def test_values_of_a_wave(self):
        frame = syn.Frame(10 * NM, 8 * NM, 100, 80)
        z = syn.plane_waves(frame, [syn.Wave(2.0, 2.5 * NM, 0.0, 30.0)])
        x, y = frame.coordinates()
        np.testing.assert_allclose(z, 2.0 * np.cos(2 * math.pi * x / (2.5 * NM) - math.radians(30)), atol=1e-12)
        self.assertAlmostEqual(float(x[0, 0]), -5 * NM + 0.05 * NM)       # (pixel centres, from the frame's centre)
        self.assertAlmostEqual(float(y[0, 0]), 4 * NM - 0.05 * NM)        # (row 0 on top: y upwards)
        z = syn.plane_waves(frame, [syn.Wave(1.0, 2 * NM, 90.0)])          # (along Y: each row one value)
        self.assertLess(float(np.ptp(z, axis=1).max()), 1e-12)

    def test_waves_add_up_and_their_peaks(self):
        frame = syn.Frame(16 * NM, 16 * NM, 128, 128)
        waves = [syn.Wave(1.0, 2 * NM, angle) for angle in (0.0, 60.0, 120.0)]
        z = syn.plane_waves(frame, waves, periodic=True)
        self.assertAlmostEqual(float(z.max()), 3.0, delta=0.15)           # (the three in phase near the centre)
        kx, ky = peak_k(z, frame)
        self.assertAlmostEqual(math.hypot(kx, ky), 0.5 / NM, delta=0.04 / NM)

    def test_periodic_wave_vectors(self):
        frame = syn.Frame(10 * NM, 10 * NM, 64, 64)
        wave = syn.periodic_wave(syn.Wave(1.0, 1.03 * NM, 10.0), frame)
        kx, ky = wave.vector()
        self.assertAlmostEqual(kx * frame.width, round(kx * frame.width), places=9)   # whole periods across
        self.assertAlmostEqual(ky * frame.height, round(ky * frame.height), places=9)
        moved = wave.vector() - syn.Wave(1.0, 1.03 * NM, 10.0).vector()       # (the nearest point of the k grid)
        self.assertLessEqual(abs(moved[0]), 0.5 / frame.width + 1e-3)
        self.assertLessEqual(abs(moved[1]), 0.5 / frame.height + 1e-3)
        self.assertEqual((round(kx * frame.width), round(ky * frame.height)), (10, 2))
        z = syn.plane_waves(frame, [syn.Wave(1.0, 1.03 * NM, 10.0)], periodic=True)
        np.testing.assert_allclose(np.abs(np.fft.fft2(z)).max() / z.size, 0.5, atol=1e-9)  # (one sharp peak each)
        flat = syn.periodic_wave(syn.Wave(3.0, 50 * NM, 0.0, 60.0), frame)  # (longer than the frame: a constant)
        self.assertTrue(math.isinf(flat.period))
        np.testing.assert_allclose(syn.plane_waves(frame, [syn.Wave(3.0, 50 * NM, 0.0, 60.0)], periodic=True), 1.5)

    def test_errors(self):
        with self.assertRaises(ValueError):
            syn.plane_waves(syn.Frame(0.0, 1 * NM, 10, 10), [])
        with self.assertRaises(ValueError):
            syn.plane_waves(syn.Frame(1 * NM, 1 * NM, 1, 10), [])
        with self.assertRaises(ValueError):
            syn.plane_waves(syn.Frame(1 * NM, 1 * NM, 10, 10), [syn.Wave(1.0, 0.0)])


def square(a: float = 0.5 * NM, **kwargs) -> syn.LatticeModel:
    return syn.LatticeModel((a, 0.0), (0.0, a), fwhm=kwargs.pop("fwhm", 0.1 * NM), height=kwargs.pop("height", 1.0),
                            **kwargs)


class LatticeTests(unittest.TestCase):
    def test_atoms_on_the_sites(self):
        frame = syn.Frame(5 * NM, 5 * NM, 201, 201)                      # (odd: the centre on a pixel's centre)
        places, heights = syn.lattice_sites(square(), frame)
        inside = (places[:, 0] >= 0) & (places[:, 0] < frame.width) & (places[:, 1] >= 0)             & (places[:, 1] < frame.height)
        self.assertEqual(int(inside.sum()), 100)                         # 10 × 10 sites on the frame (one at the centre)
        self.assertTrue(np.any(np.all(np.isclose(places, [2.5 * NM, 2.5 * NM], atol=1e-15), axis=1)))
        np.testing.assert_allclose(heights, 1.0)
        z = syn.lattice(frame, square())
        self.assertAlmostEqual(float(z.max()), 1.0, delta=0.02)
        kx, ky = peak_k(z, frame)
        self.assertAlmostEqual(math.hypot(kx, ky), 2.0 / NM, delta=0.01 / NM)  # the Bragg peak at 1/a

    def test_the_width_of_an_atom(self):
        frame = syn.Frame(4 * NM, 4 * NM, 401, 401)
        z = syn.gaussian_atoms(frame, np.array([[2 * NM, 2 * NM]]), np.array([3.0]), 0.6 * NM)
        row = z[200]
        self.assertAlmostEqual(float(row.max()), 3.0, places=6)
        above = np.flatnonzero(row >= 1.5)
        width = (above[-1] - above[0] + 1) * frame.width / frame.columns
        self.assertAlmostEqual(width, 0.6 * NM, delta=0.02 * NM)          # FWHM
        self.assertAlmostEqual(float(z.sum()) * (frame.width / 401) ** 2,  # its volume: 2π σ² h
                               2 * math.pi * (0.6 * NM / syn.FWHM_SIGMA) ** 2 * 3.0, delta=1e-21)

    def test_bases_of_the_lattice_tool(self):
        frame = syn.Frame(6 * NM, 6 * NM, 64, 64)
        counts = {}
        for kind in ("hexagonal", "honeycomb", "kagome"):
            settings = LatticeSettings(kind=kind, a=0.5 * NM).checked()
            v1, v2 = settings.vectors_xy()
            places, _h = syn.lattice_sites(syn.LatticeModel(tuple(v1), tuple(v2), settings.basis(), 0.05 * NM),
                                           frame)
            inside = np.all((places > 0.5 * NM) & (places < 5.5 * NM), axis=1)
            counts[kind] = int(inside.sum())
        self.assertAlmostEqual(counts["honeycomb"] / counts["hexagonal"], 2.0, delta=0.15)
        self.assertAlmostEqual(counts["kagome"] / counts["hexagonal"], 3.0, delta=0.2)

    def test_domain_wall(self):
        frame = syn.Frame(5 * NM, 5 * NM, 100, 100)
        wall = syn.DomainWall(angle=90.0, offset=0.0, shift=(0.5, 0.0))  # along +Y: its left is x < 0
        places, _h = syn.lattice_sites(square(wall=wall), frame)
        x = (places[:, 0] - 2.5 * NM) / (0.5 * NM)
        left, right = x[x < -0.3], x[x > 0.3]
        np.testing.assert_allclose(left - np.round(left - 0.5) - 0.5, 0.0, atol=1e-9)  # half a cell moved
        np.testing.assert_allclose(right - np.round(right), 0.0, atol=1e-9)            # the others in place

    def test_periodic_modulation(self):
        frame = syn.Frame(10 * NM, 10 * NM, 64, 64)
        modulation = syn.Modulation(period=2 * NM, angle=0.0, displacement=20 * PM, height=0.3)  # (4 sites a period)
        places, heights = syn.lattice_sites(square(modulation=modulation), frame)
        ideal = np.round((places - 5 * NM) / (0.5 * NM)) * 0.5 * NM + 5 * NM
        moved = places - ideal
        self.assertAlmostEqual(float(np.abs(moved[:, 0]).max()), 20 * PM, delta=0.5 * PM)  # along q
        self.assertLess(float(np.abs(moved[:, 1]).max()), 1e-20)
        self.assertAlmostEqual(float(heights.max()), 1.3, delta=0.01)
        self.assertAlmostEqual(float(heights.min()), 0.7, delta=0.01)
        across = syn.Modulation(period=2 * NM, angle=0.0, displacement=20 * PM, transverse=True)
        places, _h = syn.lattice_sites(square(modulation=across), frame)
        moved = places - (np.round((places - 5 * NM) / (0.5 * NM)) * 0.5 * NM + 5 * NM)
        self.assertLess(float(np.abs(moved[:, 0]).max()), 1e-20)
        self.assertAlmostEqual(float(np.abs(moved[:, 1]).max()), 20 * PM, delta=0.5 * PM)  # across q

    def test_vacancies_from_the_seed(self):
        frame = syn.Frame(20 * NM, 20 * NM, 64, 64)
        full, _h = syn.lattice_sites(square(), frame)
        some, _h = syn.lattice_sites(square(vacancies=0.25, seed=7), frame)
        again, _h = syn.lattice_sites(square(vacancies=0.25, seed=7), frame)
        other, _h = syn.lattice_sites(square(vacancies=0.25, seed=8), frame)
        self.assertAlmostEqual(1 - len(some) / len(full), 0.25, delta=0.03)
        np.testing.assert_array_equal(some, again)
        self.assertFalse(len(other) == len(some) and np.array_equal(other, some))

    def test_errors(self):
        frame = syn.Frame(5 * NM, 5 * NM, 32, 32)
        with self.assertRaises(ValueError):
            syn.lattice_sites(syn.LatticeModel((NM, 0.0), (2 * NM, 0.0)), frame)          # along one line
        with self.assertRaises(ValueError):
            syn.lattice_sites(square(fwhm=0.0), frame)
        with self.assertRaises(ValueError):                                              # too many atoms
            syn.lattice_sites(square(a=0.001 * NM), syn.Frame(100 * NM, 100 * NM, 64, 64))


class StepsIslandsTests(unittest.TestCase):
    def test_steps(self):
        frame = syn.Frame(10 * NM, 10 * NM, 100, 50)
        z = syn.steps(frame, 2.0, count=3, terrace=3 * NM, angle=0.0, edge=0.0)
        self.assertEqual(sorted(set(np.round(z[0], 9))), [0.0, 2.0, 4.0, 6.0])  # four terraces up along +X
        self.assertTrue(np.all(np.diff(z[0]) >= 0))
        self.assertLess(float(np.ptp(z, axis=0).max()), 1e-12)                   # edges along Y
        np.testing.assert_allclose(z[:, :20], 0.0)
        smooth = syn.steps(frame, 1.0, count=1, angle=90.0, edge=2 * NM)          # one step, up along +Y
        column = smooth[::-1, 0]                                                  # (from the bottom)
        y = (np.arange(50) + 0.5) * 0.2 * NM - 5 * NM
        self.assertAlmostEqual(float(np.interp(0.9, column, y) - np.interp(0.1, column, y)), 2 * NM, delta=0.05 * NM)
        with self.assertRaises(ValueError):
            syn.steps(frame, 1.0, count=2, terrace=0.0)

    def test_one_disc_and_one_bump(self):
        frame = syn.Frame(10 * NM, 10 * NM, 200, 200)
        disc = syn.islands(frame, "disc", 1, 4 * NM, 5.0)
        area = float(np.count_nonzero(disc > 2.5)) * (frame.width / 200) ** 2
        self.assertAlmostEqual(area, math.pi * (2 * NM) ** 2, delta=0.02 * math.pi * (2 * NM) ** 2)
        self.assertAlmostEqual(float(disc.max()), 5.0)
        self.assertEqual(float(disc[0, 0]), 0.0)
        bump = syn.islands(frame, "gaussian", 1, 2 * NM, -1.0)                   # (a pit)
        self.assertAlmostEqual(float(bump.min()), -1.0, delta=0.01)
        row = bump[100]
        width = np.count_nonzero(row <= -0.5) * frame.width / 200
        self.assertAlmostEqual(width, 2 * NM, delta=0.1 * NM)

    def test_many_islands_from_the_seed(self):
        frame = syn.Frame(50 * NM, 50 * NM, 128, 128)
        first = syn.islands(frame, "disc", 30, 3 * NM, 1.0, spread=0.2, edge=0.5 * NM, seed=3)
        np.testing.assert_array_equal(first, syn.islands(frame, "disc", 30, 3 * NM, 1.0, spread=0.2, edge=0.5 * NM,
                                                         seed=3))
        self.assertFalse(np.array_equal(first, syn.islands(frame, "disc", 30, 3 * NM, 1.0, spread=0.2,
                                                           edge=0.5 * NM, seed=4)))
        self.assertLessEqual(float(first.max()), 1.0 + 1e-12)                    # (overlapping discs: merged)
        self.assertGreater(float(np.mean(first > 0.5)), 0.03)
        with self.assertRaises(ValueError):
            syn.islands(frame, "cube", 3, NM, 1.0)
        with self.assertRaises(ValueError):
            syn.islands(frame, "disc", 0, NM, 1.0)


class ImperfectionTests(unittest.TestCase):
    def test_tilt_noise_and_line_noise(self):
        frame = syn.Frame(10 * NM, 10 * NM, 128, 128)
        flat = np.zeros((128, 128))
        tilted = syn.imperfections(flat, frame, tilt=(0.01, -0.02))
        x, y = frame.coordinates()
        np.testing.assert_allclose(tilted, 0.01 * x - 0.02 * y)
        noisy = syn.imperfections(flat, frame, noise=3.0, seed=5)
        self.assertAlmostEqual(float(noisy.std()), 3.0, delta=0.1)
        np.testing.assert_array_equal(noisy, syn.imperfections(flat, frame, noise=3.0, seed=5))
        lines = syn.imperfections(flat, frame, line_noise=2.0, seed=5)
        self.assertLess(float(np.ptp(lines, axis=1).max()), 1e-12)                # one offset per scan line
        self.assertAlmostEqual(float(lines[:, 0].std()), 2.0, delta=0.4)
        np.testing.assert_array_equal(flat, 0.0)                                  # (the image given: unchanged)

    def test_dataset(self):
        frame = syn.Frame(10 * NM, 5 * NM, 20, 10)
        ds = syn.synthetic_dataset("Synthetic steps", frame, np.ones((10, 20)), "Topography", "m", {"Model": "x"})
        self.assertIsInstance(ds, ImageData)
        self.assertEqual((ds.x_size, ds.y_size, ds.xy_unit, ds.shape), (10 * NM, 5 * NM, "m", (10, 20)))
        self.assertEqual(ds.channels[0].unit, "m")
        self.assertEqual(ds.metadata["Synthetic image"], {"Model": "x"})
        self.assertEqual(ds.source_format, "Synthetic image")


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.store = QtCore.QSettings(os.path.join(SETTINGS_DIR, f"{self.id()}.ini"), QtCore.QSettings.Format.IniFormat)
        self.dialog = SyntheticImageDialog(store=self.store)
        self.opened = []
        self.dialog.open_dataset.connect(lambda ds, state: self.opened.append((ds, state)))

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        APP.processEvents()

    def model(self, key: str) -> None:
        self.dialog.combo_model.setCurrentIndex(self.dialog.combo_model.findData(key))
        self.dialog.update_result()

    def test_every_model_makes_an_image(self):
        d = self.dialog
        for key, name in (("lattice", "Synthetic hexagonal lattice"), ("waves", "Synthetic plane waves"),
                          ("steps", "Synthetic steps"), ("islands", "Synthetic islands")):
            with self.subTest(model=key):
                self.model(key)
                self.assertIsNotNone(d.result)
                self.assertTrue(d.btn_create.isEnabled())
                d.create_window()
                dataset, state = self.opened[-1]
                self.assertEqual(dataset.name, name)
                self.assertEqual(dataset.shape, (256, 256))
                self.assertEqual(state, {})
                self.assertEqual(dataset.metadata["Synthetic image"]["Model"], d.combo_model.currentText())
        self.assertIsNot(self.opened[0][0].channels[0].data, self.opened[1][0].channels[0].data)

    def test_material_and_kind(self):
        d = self.dialog
        index = d.combo_material.findData("Graphene")
        d.combo_material.setCurrentIndex(index)
        d.combo_material.activated.emit(index)
        self.assertEqual(d.combo_kind.currentData(), "honeycomb")
        self.assertAlmostEqual(d.spin_a.value(), 0.2461)
        self.assertFalse(d.spin_b.isEnabled())
        self.assertFalse(d.spin_gamma.isEnabled())
        dataset = d.dataset()
        self.assertEqual(dataset.name, "Synthetic Graphene lattice")
        self.assertIn("first Bragg peaks at |b₁| = 4.692 nm⁻¹", d.label_note.text())
        d.spin_a.setValue(0.3)                                                   # (a value of one's own)
        self.assertEqual(d.combo_material.currentData(), "")
        d.combo_kind.setCurrentIndex(d.combo_kind.findData("oblique"))
        self.assertTrue(d.spin_b.isEnabled())
        self.assertTrue(d.spin_gamma.isEnabled())

    def test_waves_table(self):
        d = self.dialog
        self.model("waves")
        self.assertEqual(len(d.wave_rows()), 3)                                  # (hexagonal at first)
        d.add_wave()
        self.assertEqual(d.wave_rows()[-1][2], 180.0)                            # (the last one turned by 60°)
        d.table.selectRow(0)
        d.remove_wave()
        self.assertEqual([row[2] for row in d.wave_rows()], [60.0, 120.0, 180.0])
        index = d.combo_preset.findData("square")
        d.combo_preset.setCurrentIndex(index)
        d.combo_preset.activated.emit(index)
        self.assertEqual([row[2] for row in d.wave_rows()], [60.0, 150.0])
        self.assertEqual(d.combo_preset.currentIndex(), 0)
        d.table.cellWidget(0, 1).setValue(1.03)
        d.check_periodic.setChecked(True)
        d.update_result()
        self.assertIn("Waves used: λ = ", d.label_note.text())
        while d.table.rowCount():
            d.remove_wave()
        d.update_result()
        self.assertIsNone(d.result)
        self.assertFalse(d.btn_create.isEnabled())
        self.assertIn("Add a wave", d.label_note.text())

    def test_signal_without_unit_and_errors(self):
        d = self.dialog
        d.combo_signal.setCurrentIndex(d.combo_signal.findData("signal"))
        self.model("steps")
        self.assertEqual(d.spin_step.suffix(), "")
        self.assertEqual(d.spin_tilt_x.suffix(), " a.u./nm")
        dataset = d.dataset()
        self.assertEqual((dataset.channels[0].name, dataset.channels[0].unit), ("Signal", "a.u."))
        self.assertAlmostEqual(float(dataset.channels[0].data.max()), 3 * 235.0)
        d.spin_terrace.setValue(0.0)
        d.update_result()
        self.assertFalse(d.btn_create.isEnabled())
        self.assertIn("terrace width", d.label_note.text())

    def test_imperfections_and_the_fourier_picture(self):
        d = self.dialog
        self.model("waves")
        clean = d.dataset().channels[0].data
        d.spin_noise.setValue(5.0)
        d.spin_seed.setValue(9)
        noisy = d.dataset().channels[0].data
        self.assertAlmostEqual(float((noisy - clean).std()) / PM, 5.0, delta=0.3)
        self.assertEqual(d.dataset().metadata["Synthetic image"]["Seed"], "9")
        picture = fourier_picture(clean)
        self.assertEqual(picture.shape, clean.shape)
        self.assertTrue(np.all(np.isfinite(picture)))

    def test_settings_kept(self):
        d = self.dialog
        self.model("islands")
        d.combo_shape.setCurrentIndex(d.combo_shape.findData("gaussian"))
        d.spin_number.setValue(7)
        d.group_wall.setChecked(True)
        d.update_result()
        state = json.loads(self.store.value(STATE_KEY))
        self.assertEqual(state["combos"]["combo_model"], "islands")
        again = SyntheticImageDialog(store=self.store)
        try:
            self.assertEqual(again.combo_model.currentData(), "islands")
            self.assertEqual(again.combo_shape.currentData(), "gaussian")
            self.assertEqual(again.spin_number.value(), 7)
            self.assertTrue(again.group_wall.isChecked())
            self.assertFalse(again.spin_island_edge.isEnabled())                 # (a bump has no edge)
            self.assertEqual(again.dataset().name, "Synthetic bumps")
        finally:
            again.deleteLater()


class MenuTests(unittest.TestCase):
    def test_menu_and_create_window(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            self.assertIn(main.act_synthetic, main.misc_menu.actions())          # (Miscellaneous: not SPM)
            main._update_advanced_actions()
            self.assertTrue(main.act_synthetic.isEnabled())                       # (no window of data needed)
            dialog = main.synthetic_image_dialog()
            self.assertIsInstance(dialog, SyntheticImageDialog)
            self.assertIs(main.synthetic_image_dialog(), dialog)                  # one window: shown again
            dialog.combo_model.setCurrentIndex(dialog.combo_model.findData("steps"))
            dialog.btn_create.click()
            APP.processEvents()
            widget = main.active_data_window()
            self.assertIsInstance(widget, ImageWindow)
            self.assertEqual(widget.dataset.name, "Synthetic steps")
            self.assertTrue(dialog.isVisible())                                   # (stays open)
            dialog.close()
            APP.processEvents()
            self.assertIsNot(main.synthetic_image_dialog(), dialog)
            main.synthetic_image_dialog().close()
            APP.processEvents()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
