# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the geometric phase analysis (Advanced process ▸ Geometric phase analysis): the lock-in's amplitude and
phase, the local wave vector, topological defects (charge and Burgers vector), the lattice (displacement, strain and
rotation in Hÿtch's convention), a modulation's phase relative to the lattice, the commensurability, adaptive
references, a moiré's twist angle and heterostrain, two modulations compared, the curves against the energy and the
gap map of a grid — each on synthetic data whose answer is known (signs included)."""

from __future__ import annotations

import math
import unittest
import warnings

import numpy as np

from yispm.processing import gpa
from yispm.processing import lawler_fujita as lf

N = 128


def coordinates(shape=(N, N), step=(1.0, 1.0)):
    """Physical X, Y (y upwards, from the first pixel) of each pixel."""
    rows, cols = shape
    row, col = np.indices(shape, dtype=float)
    return col * step[1], -row * step[0]


def wave(k, phase=0.0, shape=(N, N), step=(1.0, 1.0), u=None):
    """cos(k·(r − u) + phase), k physical (rad per unit, y upwards); u = (ux, uy) physical or None."""
    x, y = coordinates(shape, step)
    if u is not None:
        x, y = x - u[0], y - u[1]
    return np.cos(k[0] * x + k[1] * y + phase)


def polar(length, degrees):
    t = math.radians(degrees)
    return np.array([length * math.cos(t), length * math.sin(t)])


def peak(name, k, shape=(N, N), step=(1.0, 1.0), kind="modulation", fraction=None):
    kx, ky = lf.peak_of(np.asarray(k, dtype=float), shape, step)
    return gpa.Peak(name=name, kx=kx, ky=ky, kind=kind, fraction=fraction)


class LockInTests(unittest.TestCase):
    def test_amplitude_and_phase(self):
        k = polar(2 * math.pi / 8.3, 20.0)
        image = 3.0 * wave(k, 0.7) + 5.0
        result = gpa.analyse(image, gpa.GPASettings(peaks=[peak("Q", k)], sigma=10.0))
        inner = result.inner()
        np.testing.assert_allclose(result.waves[0].amplitude[inner], 3.0, rtol=0.01)
        np.testing.assert_allclose(np.angle(np.exp(1j * (result.waves[0].phase[inner] - 0.7))), 0.0, atol=0.01)
        np.testing.assert_allclose(result.waves[0].filtered()[inner], (image - 5.0)[inner], atol=0.05)
        np.testing.assert_allclose(gpa.wave_quantity(result, 0, "period")[inner], 8.3, rtol=1e-3)
        np.testing.assert_allclose(gpa.wave_quantity(result, 0, "direction")[inner], 20.0, atol=0.05)

    def test_local_wave_vector_without_unwrapping(self):
        k = polar(2 * math.pi / 9.0, -35.0)
        delta = polar(0.04, 70.0)              # the wave is off the reference by δ: its phase turns many times
        image = wave(k + delta)
        result = gpa.analyse(image, gpa.GPASettings(peaks=[peak("Q", k)], sigma=8.0))
        inner = result.inner()
        np.testing.assert_allclose(gpa.wave_quantity(result, 0, "dqx")[inner], delta[0], atol=2e-3)
        np.testing.assert_allclose(gpa.wave_quantity(result, 0, "dqy")[inner], delta[1], atol=2e-3)
        np.testing.assert_allclose(gpa.wave_quantity(result, 0, "q")[inner], np.hypot(*(k + delta)), rtol=2e-3)
        step = (0.05, 0.1)                     # non-square pixels: physical vectors
        shape = (160, 96)
        k2 = polar(2 * math.pi / 0.9, 50.0)
        result = gpa.analyse(wave(k2, shape=shape, step=step) + 0.0,
                             gpa.GPASettings(peaks=[peak("Q", k2 + polar(0.3, 0.0), shape, step)], sigma=10.0), step)
        inner = result.inner()
        self.assertAlmostEqual(float(np.median(gpa.wave_quantity(result, 0, "direction")[inner])), 50.0, delta=0.05)
        self.assertAlmostEqual(float(np.median(gpa.wave_quantity(result, 0, "dqx")[inner])), -0.3, delta=0.005)

    def test_adaptive_amplitude_off_the_reference(self):
        sigma = 8.0
        k = polar(2 * math.pi / 7.0, 10.0)
        delta = polar(1.5 / sigma, 100.0)      # far off: a fixed reference's amplitude falls to e^{−1.125}
        image = 2.0 * wave(k + delta)
        settings = gpa.GPASettings(peaks=[peak("Q", k)], sigma=sigma)
        fixed = gpa.analyse(image, settings)
        inner = fixed.inner()
        self.assertAlmostEqual(float(np.median(fixed.waves[0].amplitude[inner])), 2.0 * math.exp(-1.125), delta=0.05)
        calls = []
        adaptive = gpa.analyse(image, gpa.GPASettings(peaks=[peak("Q", k)], sigma=sigma, adaptive=True),
                               progress=lambda done, total: calls.append((done, total)) or True)
        self.assertEqual(calls[-1], (25, 25))  # (5 × 5 references)
        np.testing.assert_allclose(adaptive.waves[0].amplitude[inner], 2.0, rtol=0.05)
        np.testing.assert_allclose(gpa.wave_quantity(adaptive, 0, "dqx")[inner], delta[0], atol=3e-3)
        np.testing.assert_allclose(gpa.wave_quantity(adaptive, 0, "dqy")[inner], delta[1], atol=3e-3)
        with self.assertRaises(gpa.Cancelled):
            gpa.analyse(image, adaptive.settings, progress=lambda done, total: done < 3)


class DefectTests(unittest.TestCase):
    def test_vortex_charge_counter_clockwise(self):
        k = polar(2 * math.pi / 6.0, 30.0)
        x, y = coordinates()
        for charge in (1, -1):
            with self.subTest(charge=charge):
                turn = charge * np.arctan2(y + 70.0, x - 50.0)  # (row 70, column 50)
                image = np.cos(k[0] * x + k[1] * y + turn)
                result = gpa.analyse(image, gpa.GPASettings(peaks=[peak("Q", k)], sigma=6.0))
                found = result.defects(0)
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0].charge, charge)
                self.assertAlmostEqual(found[0].row, 70.0, delta=1.5)
                self.assertAlmostEqual(found[0].col, 50.0, delta=1.5)
                self.assertEqual(gpa.winding_around(result.waves[0].wave, 70.0, 50.0, 12.0), charge)
        plain = gpa.analyse(np.cos(k[0] * x + k[1] * y), gpa.GPASettings(peaks=[peak("Q", k)], sigma=6.0))
        self.assertEqual(plain.defects(0), [])

    def test_noise_and_pairs_left_out(self):
        """Where there is no modulation its phase is noise, full of singularities: they are not counted (the
        amplitude there is far below the modulation's); a pair of vortices closer than σ is not resolved."""
        k = polar(2 * math.pi / 6.0, 30.0)
        x, y = coordinates()
        rng = np.random.default_rng(1)
        image = np.where(x < 80, np.cos(k[0] * x + k[1] * y), 0.0) + 0.3 * rng.normal(size=(N, N))
        result = gpa.analyse(image, gpa.GPASettings(peaks=[peak("Q", k)], sigma=6.0))
        everything = gpa.find_defects(result.waves[0].wave, 6.0, share=0.0, pair=0.0)
        self.assertGreater(len(everything), 5)           # singularities in the noise on the right ...
        self.assertEqual(result.defects(0), [])          # ... none counted
        for distance, expected in ((24.0, 2), (3.0, 0)):  # a vortex pair 4σ apart: both; 0.5σ apart: neither
            with self.subTest(distance=distance):
                turn = np.arctan2(y + 64, x - 64 + distance / 2) - np.arctan2(y + 64, x - 64 - distance / 2)
                pair = gpa.analyse(np.cos(k[0] * x + k[1] * y + turn), gpa.GPASettings(peaks=[peak("Q", k)],
                                                                                    sigma=6.0))
                found = pair.defects(0)
                self.assertEqual(len(found), expected)
                self.assertEqual(sum(d.charge for d in found), 0)

    def test_burgers_vector_of_an_edge_dislocation(self):
        a = 8.0
        x, y = coordinates()
        ux = a / (2 * math.pi) * np.arctan2(y + 64.0, x - 64.0)  # b = (a, 0) around (row 64, column 64)
        g1, g2 = np.array([2 * math.pi / a, 0.0]), np.array([0.0, 2 * math.pi / a])
        image = wave(g1, u=(ux, 0 * ux)) + wave(g2, u=(ux, 0 * ux))
        peaks = [peak("G1", g1, kind="lattice"), peak("G2", g2, kind="lattice")]
        result = gpa.analyse(image, gpa.GPASettings(peaks=peaks, sigma=8.0))
        found = result.defects(0)
        self.assertEqual(len(found), 1)
        self.assertEqual(result.defects(1), [])
        b, counts = gpa.burgers_vector(result, found[0])
        self.assertEqual(counts, [-1, 0])
        np.testing.assert_allclose(b, [a, 0.0], atol=1e-9)
        self.assertEqual(gpa.coincident(found, found, 2.0), 1)
        self.assertEqual(gpa.coincident(found, [gpa.Defect(row=10.0, col=10.0, charge=1)], 2.0), 0)


def hexagonal(a, x, y, u=(0.0, 0.0), turn=0.0):
    """A hexagonal lattice of constant a (its three Bragg directions at turn, turn + 60°, turn + 120°)."""
    g = 4 * math.pi / (math.sqrt(3) * a)
    vectors = [polar(g, turn + 30.0 + 60.0 * k) for k in range(3)]
    return sum(np.cos(v[0] * (x - u[0]) + v[1] * (y - u[1])) for v in vectors), vectors


class LatticeTests(unittest.TestCase):
    def test_strain_and_rotation_signs(self):
        a = 9.0
        x, y = coordinates()
        cases = {"expanded along x": ((0.01 * x, 0 * y), {"exx": 1.0, "eyy": 0.0, "exy": 0.0, "rotation": 0.0}),
                 "turned counter-clockwise": ((-math.radians(1.0) * y, math.radians(1.0) * x),
                                              {"exx": 0.0, "eyy": 0.0, "exy": 0.0, "rotation": 1.0}),
                 "sheared": ((0.005 * y, 0.005 * x), {"exx": 0.0, "eyy": 0.0, "exy": 0.5, "rotation": 0.0})}
        for name, (u, expected) in cases.items():
            with self.subTest(name):
                image, vectors = hexagonal(a, x, y, u)
                peaks = [peak(f"G{k}", v, kind="lattice") for k, v in enumerate(vectors)]  # the mean-free lattice
                result = gpa.analyse(image, gpa.GPASettings(peaks=peaks, sigma=10.0))
                inner = result.inner()
                for key, value in expected.items():
                    self.assertAlmostEqual(float(np.mean(gpa.lattice_quantity(result, key)[inner])), value,
                                           delta=0.03, msg=key)
                ux, uy = gpa.displacement(result.lattice)
                centre = (slice(60, 68), slice(60, 68))
                np.testing.assert_allclose(ux[inner] - ux[centre].mean(), (u[0] - u[0][centre].mean())[inner],
                                           atol=0.05)  # (u: the atoms' displacement itself, up to a constant)

    def test_non_square_pixels(self):
        step = (0.05, 0.08)  # nm
        shape = (160, 100)
        x, y = coordinates(shape, step)
        image, vectors = hexagonal(0.8, x, y, (0.02 * x, 0 * y))
        peaks = [peak(f"G{k}", v, shape, step, kind="lattice") for k, v in enumerate(vectors)]
        result = gpa.analyse(image, gpa.GPASettings(peaks=peaks, sigma=15.0), step)
        inner = result.inner()
        self.assertAlmostEqual(float(np.mean(gpa.lattice_quantity(result, "exx")[inner])), 2.0, delta=0.05)
        self.assertAlmostEqual(float(np.mean(gpa.lattice_quantity(result, "eyy")[inner])), 0.0, delta=0.05)
        self.assertAlmostEqual(float(np.mean(gpa.lattice_quantity(result, "rotation")[inner])), 0.0, delta=0.05)

    def test_modulation_relative_to_the_lattice_and_commensurability(self):
        a = 10.0
        x, y = coordinates((192, 192))
        creep = (2.5 * np.sin(2 * math.pi * y / 192), 1.5 * np.cos(2 * math.pi * x / 192))  # a slow distortion
        lattice, vectors = hexagonal(a, x, y, creep)
        cdw = 2.0 / 7.0 * vectors[0]
        image = lattice + 0.5 * wave(cdw, 1.1, (192, 192), u=creep)  # a commensurate CDW riding on the lattice
        peaks = [peak(f"G{k}", v, (192, 192), kind="lattice") for k, v in enumerate(vectors)]
        peaks.append(gpa.Peak(name="Q", kx=0.0, ky=0.0, fraction=(2, 7, 0)))
        result = gpa.analyse(image, gpa.GPASettings(peaks=peaks, sigma=16.0))
        np.testing.assert_allclose(result.waves[3].q, 2.0 / 7.0 * result.waves[0].q)  # (from G₁)
        inner = result.inner()
        raw = gpa.wave_quantity(result, 3, "phase")[inner]
        self.assertLess(gpa.circular_mean(raw)[1], 0.97)                 # the scan's distortion moves its phase ...
        relative = gpa.wave_quantity(result, 3, "phase_lattice")[inner]
        mean, coherence = gpa.circular_mean(relative)
        self.assertGreater(coherence, 0.995)                             # ... relative to the lattice: one value
        self.assertAlmostEqual(math.remainder(mean - 1.1, 2 * math.pi), 0.0, delta=0.05)  # (its registration)
        np.testing.assert_allclose(gpa.wave_quantity(result, 3, "ratio")[inner], 2 / 7, atol=2e-3)
        np.testing.assert_allclose(gpa.wave_quantity(result, 3, "incommensurability")[inner], 0.0, atol=2e-3)
        self.assertIn("incommensurability", gpa.available(result, 3))
        self.assertNotIn("incommensurability", gpa.available(result, 0))
        self.assertEqual(gpa.bragg_for(result, 3), 0)
        self.assertEqual(peaks[3].fraction_text(), "2/7·G₁")

    def test_incommensurate_domain(self):
        """A CDW at 2/7·G on the left half and at 2/7·G + δ on the right one (as 4Ha-NbSe₂'s 1Q / 3Q regions): the
        incommensurability map tells them apart."""
        a = 8.0
        x, y = coordinates((128, 256))
        lattice, vectors = hexagonal(a, x, y)
        g = vectors[0]
        q_c = 2 / 7 * g
        delta = 0.03 * float(np.hypot(*g)) * g / np.hypot(*g)
        right = x > 128
        phase = np.where(right, delta[0] * (x - 128) + delta[1] * y, 0.0)
        image = lattice + 0.6 * np.cos(q_c[0] * x + q_c[1] * y + phase)
        peaks = [peak(f"G{k}", v, (128, 256), kind="lattice") for k, v in enumerate(vectors)]
        peaks.append(gpa.Peak(name="Q", kx=0.0, ky=0.0, fraction=(2, 7, 0)))
        result = gpa.analyse(image, gpa.GPASettings(peaks=peaks, sigma=12.0))
        values = gpa.wave_quantity(result, 3, "incommensurability")
        self.assertAlmostEqual(float(np.median(values[20:-20, 20:100])), 0.0, delta=2e-3)
        self.assertAlmostEqual(float(np.median(values[20:-20, 160:236])), 0.03, delta=3e-3)


class MoireTests(unittest.TestCase):
    def test_twist_angle_and_heterostrain(self):
        a0, theta, strain, nu = 0.246, math.radians(1.6), 0.003, 0.16
        step = (0.2, 0.2)  # nm
        shape = (256, 256)
        g = 4 * math.pi / (math.sqrt(3) * a0)
        atoms = [polar(g, 7.0 + 60.0 * k) for k in range(3)]
        alpha = math.radians(25.0)
        rot = np.array([[math.cos(alpha), -math.sin(alpha)], [math.sin(alpha), math.cos(alpha)]])
        e = rot @ np.diag([strain, -nu * strain]) @ rot.T
        t = theta * np.array([[0.0, -1.0], [1.0, 0.0]]) - e
        moire = [t @ v for v in atoms]
        x, y = coordinates(shape, step)
        image = sum(np.cos(k[0] * x + k[1] * y) for k in moire)
        peaks = [peak(f"K{k}", v, shape, step, kind="lattice") for k, v in enumerate(moire)]
        settings = gpa.GPASettings(peaks=peaks, sigma=30.0, moire=True, constant=a0, poisson=nu)
        result = gpa.analyse(image, settings, step)
        fields = gpa.moire_fields(result)
        inner = result.inner()
        self.assertAlmostEqual(float(np.median(fields["twist"][inner])), 1.6, delta=0.01)
        self.assertAlmostEqual(float(np.median(fields["heterostrain"][inner])), 0.3, delta=0.01)
        period = 4 * math.pi / (math.sqrt(3) * np.mean([np.hypot(*k) for k in moire]))
        self.assertAlmostEqual(float(np.median(fields["moire_period"][inner])), period, delta=0.01 * period)
        with self.assertRaisesRegex(ValueError, "three peaks"):
            two = gpa.analyse(image, gpa.GPASettings(peaks=peaks[:2], sigma=30.0, moire=True), step)
            gpa.moire_fields(two)


class CompareTests(unittest.TestCase):
    def test_phase_relation_of_two_modulations(self):
        k = polar(2 * math.pi / 12.0, 15.0)
        x, y = coordinates()
        slow = 0.8 * np.sin(2 * math.pi * x / N) + 0.6 * np.cos(2 * math.pi * y / N)  # their common phase wanders
        pdw = 1.0 + 0.3 * np.cos(k[0] * x + k[1] * y + slow)                    # e.g. a gap map, at Q
        cdw = 0.2 * np.cos(2 * k[0] * x + 2 * k[1] * y + 2 * slow + 0.9)          # its CDW at 2Q
        a = gpa.lockin(pdw, gpa.wave_vector(lf.peak_of(k, (N, N), (1, 1)), (N, N)), 12.0)
        b = gpa.lockin(cdw, gpa.wave_vector(lf.peak_of(2 * k, (N, N), (1, 1)), (N, N)), 12.0)
        result = gpa.compare(a, b, 2, 12.0)
        self.assertAlmostEqual(math.remainder(result.mean - 0.9, 2 * math.pi), 0.0, delta=0.03)
        self.assertGreater(result.coherence, 0.99)
        self.assertLess(result.spread, 0.15)
        unrelated = gpa.compare(a, b, 1, 12.0)                                  # (n wrong: no fixed relation)
        self.assertLess(unrelated.coherence, 0.9)
        with self.assertRaisesRegex(ValueError, "same number of pixels"):
            gpa.compare(a, b[:10], 1, 12.0)


class FindingTests(unittest.TestCase):
    def test_default_peaks_lattice_and_modulation(self):
        a = 8.0
        x, y = coordinates((256, 256))
        lattice, vectors = hexagonal(a, x, y, turn=4.0)
        cdw = 2 / 7 * vectors[1]
        image = lattice + 0.3 * np.cos(cdw[0] * x + cdw[1] * y)
        peaks = gpa.default_peaks(image)
        kinds = [p.kind for p in peaks]
        self.assertEqual(kinds.count("lattice"), 3)
        self.assertEqual(kinds.count("modulation"), 1)
        self.assertEqual([p.name for p in peaks], ["G₁", "G₂", "G₃", "Q₁"])
        found = gpa.wave_vector(peaks[3].place, (256, 256))
        expected = gpa.wave_vector(lf.peak_of(cdw, (256, 256), (1, 1)), (256, 256))
        self.assertTrue(np.allclose(found, expected, atol=2e-3) or np.allclose(found, -expected, atol=2e-3))
        self.assertGreater(peaks[3].contrast, gpa.PEAK_CONTRAST)
        sigma = gpa.default_sigma(peaks, (256, 256))
        self.assertAlmostEqual(sigma, 2 * 2 * math.pi / float(np.hypot(*cdw)), delta=0.1)  # 2 periods of the CDW
        rows, cols = image.shape
        snapped = gpa.snap_peak(image, rows // 2 + peaks[3].ky + 2, cols // 2 + peaks[3].kx - 1)
        np.testing.assert_allclose(snapped[0], peaks[3].place, atol=0.05)
        self.assertIsNone(gpa.snap_peak(image, rows // 2, cols // 2))     # (q = 0: no modulation)


class EnergyTests(unittest.TestCase):
    def test_amplitude_and_contrast_reversal(self):
        k = polar(2 * math.pi / 7.0, 40.0)
        energies = np.linspace(-0.05, 0.05, 11)
        x, y = coordinates((64, 64))
        maps = []
        for e in energies:
            amplitude = 1.0 + 10 * abs(e)
            flip = math.pi if e < 0 else 0.0  # the CDW's contrast reversed below the Fermi level
            maps.append(3.0 + amplitude * np.cos(k[0] * x + k[1] * y + 0.4 + flip))
        cube = np.stack(maps, axis=2)
        cube[:, :, 5] = np.nan  # (a map without data)
        q = gpa.wave_vector(lf.peak_of(k, (64, 64), (1, 1)), (64, 64))
        stack = gpa.energy_curves(cube, [q], 6.0)[0]
        with warnings.catch_warnings():  # (the mean of the map without data: NaN)
            warnings.simplefilter("ignore", RuntimeWarning)
            means = np.nanmean(cube, axis=(0, 1))
        curves = gpa.curves_of(stack, "opposite", energies, means)
        for e in (0, 1, 3, 7, 9, 10):
            self.assertAlmostEqual(curves["amplitude"][e], 1.0 + 10 * abs(energies[e]), delta=0.03)
            self.assertAlmostEqual(abs(curves["phase"][e]), math.pi, delta=0.03)
            self.assertGreater(curves["coherence"][e], 0.99)
            self.assertAlmostEqual(curves["relative"][e], curves["amplitude"][e] / 3.0, delta=1e-4)
        self.assertTrue(math.isnan(curves["amplitude"][5]))
        self.assertLess(float(np.nanmax(curves["phase"]) - np.nanmin(curves["phase"])), 0.1)  # (π, never ±π mixed)
        np.testing.assert_allclose(gpa.continuous([3.1, -3.1, 3.12, np.nan, -3.13]),
                                   [3.1, 2 * math.pi - 3.1, 3.12, np.nan, 2 * math.pi - 3.13])
        same = gpa.curves_of(stack, 10)
        self.assertAlmostEqual(same["phase"][9], 0.0, delta=0.03)
        amplitude, phase = gpa.stack_maps(cube, q, 6.0)
        self.assertEqual(amplitude.shape, cube.shape)
        self.assertAlmostEqual(float(np.median(amplitude[:, :, 10])), 1.5, delta=0.03)
        self.assertTrue(np.isnan(phase[:, :, 5]).all())

    def test_gap_map(self):
        energies = np.linspace(-0.005, 0.005, 201)
        x, y = coordinates((40, 40))
        k = polar(2 * math.pi / 8.0, 0.0)
        delta = 0.001 * (1 + 0.1 * np.cos(k[0] * x + k[1] * y))  # a gap modulated as by a PDW
        e = energies[None, None, :]
        width = 0.0002
        cube = 1.0 + 2.0 * np.exp(-(e - delta[..., None]) ** 2 / (2 * width ** 2)) \
            + 1.5 * np.exp(-(e + delta[..., None]) ** 2 / (2 * width ** 2))
        maps = gpa.gap_map(cube, energies, 0.0004, 0.003)
        np.testing.assert_allclose(maps["delta"], delta, atol=2e-6)
        np.testing.assert_allclose(maps["plus"], delta, atol=2e-6)
        np.testing.assert_allclose(maps["centre"], 0.0, atol=2e-6)
        np.testing.assert_allclose(maps["height_plus"], 3.0, atol=0.01)
        np.testing.assert_allclose(maps["asymmetry"], 3.0 / 2.5, atol=0.01)
        np.testing.assert_allclose(maps["zero"], 1.0, atol=1e-3)  # (the peaks' tails reach E = 0)
        self.assertEqual(list(maps), list(gpa.GAP_QUANTITIES))
        narrow = gpa.gap_map(cube, energies, 0.0004, 0.0009)  # (the peaks beyond the range: none inside)
        self.assertTrue(np.isnan(narrow["delta"]).mean() > 0.4)
        with self.assertRaisesRegex(ValueError, "from < to"):
            gpa.gap_map(cube, energies, 0.002, 0.001)


if __name__ == "__main__":
    unittest.main()
