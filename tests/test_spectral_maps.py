# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Spectroscopic maps (no GUI): fit maps of a grid (a peak, a superconducting gap),
feature and integral maps, setpoint-free ratio maps, radial averages and vortex-core fits — on synthetic data whose
answer is known."""

from __future__ import annotations

import math
import unittest

import numpy as np

from yispm.processing import spectral_maps as sm
from yispm.processing.fitting import fit_mask
from yispm.processing.gap import GapSetup, gap_function
from yispm.processing.nonlinear import FUNCTIONS


def gauss(x, centre, height, sigma):
    return height * np.exp(-(x - centre) ** 2 / (2 * sigma ** 2))


class OrderTests(unittest.TestCase):
    def test_snake_and_binning(self):
        self.assertEqual(sm.snake(2, 3), [(0, 0), (0, 1), (0, 2), (1, 2), (1, 1), (1, 0)])
        cube = np.arange(5 * 4 * 2, dtype=float).reshape(5, 4, 2)
        cube[0, 0, 0] = np.nan
        out = sm.binned(cube, 2)
        self.assertEqual(out.shape, (2, 2, 2))                                   # (the 5th row left out)
        self.assertAlmostEqual(out[0, 0, 0], np.nanmean([cube[0, 1, 0], cube[1, 0, 0], cube[1, 1, 0]]))
        self.assertAlmostEqual(out[1, 1, 1], cube[2:4, 2:4, 1].mean())
        np.testing.assert_array_equal(sm.binned(cube, 1), cube)
        with self.assertRaisesRegex(ValueError, "fewer than"):
            sm.binned(cube, 6)


class FitGridTests(unittest.TestCase):
    def setUp(self):
        self.x = np.linspace(-1.0, 1.0, 121)
        rows, cols = 6, 7
        row, col = np.indices((rows, cols), dtype=float)
        self.centres = 0.05 * (col - 3) + 0.03 * (row - 2.5)
        self.cube = 0.2 + gauss(self.x[None, None, :], self.centres[..., None], 1.5, 0.12) \
            + 0.01 * np.random.default_rng(0).normal(size=(rows, cols, len(self.x)))

    def test_peak_positions_every_start(self):
        function = FUNCTIONS["Gauss"]
        names = function.names
        select = lambda x, y: fit_mask(x, y, -0.8, 0.8)  # noqa: E731
        window = function.initialize(self.x, self.cube[0, 0])
        for start in sm.STARTS:
            with self.subTest(start=start):
                result = sm.fit_grid(lambda x, y: function, self.x, self.cube, select, window_values=window,
                                     start=start)
                self.assertEqual(result.names, names)
                self.assertEqual(result.done, self.cube.shape[0] * self.cube.shape[1])
                self.assertTrue(result.converged.all())
                np.testing.assert_allclose(result.values[..., names.index("xc")], self.centres, atol=3e-3)
                np.testing.assert_allclose(result.values[..., names.index("w")], 0.24, atol=0.01)  # (w = 2σ)
                self.assertGreater(float(np.min(result.r2)), 0.99)
                self.assertTrue(np.all(result.errors[..., names.index("xc")] < 0.01))

    def test_fixed_parameter_stop_and_failures(self):
        function = FUNCTIONS["Gauss"]
        names = function.names
        cube = self.cube.copy()
        cube[2, 3] = np.nan                                                       # (a point without data)
        fixed = {names.index("y0"): 0.2}
        calls = []

        def progress(done, total, result):
            calls.append(done)
            return done < 10

        result = sm.fit_grid(lambda x, y: function, self.x, cube, lambda x, y: np.ones(len(x), bool), fixed=fixed,
                             progress=progress)
        self.assertEqual(result.done, 10)                                          # stopped: the fits made kept
        self.assertTrue(np.all(result.values[0, :, names.index("y0")] == 0.2))   # (fixed)
        self.assertTrue(np.isnan(result.values[-1, -1]).all())
        full = sm.fit_grid(lambda x, y: function, self.x, cube, lambda x, y: np.ones(len(x), bool), fixed=fixed)
        self.assertEqual(full.messages[(2, 3)], "no data")
        self.assertFalse(full.fitted[2, 3])
        self.assertEqual(full.done, cube.shape[0] * cube.shape[1] - 1)
        narrow = sm.fit_grid(lambda x, y: function, self.x, cube, lambda x, y: fit_mask(x, y, 0.0, 0.02))
        self.assertEqual(narrow.done, 0)                                           # (too few points everywhere)
        self.assertIn("points in the range", narrow.messages[(0, 0)])

    def test_superconducting_gap_map(self):
        """The fit window's function can be any of the program's: here its superconducting gap fit."""
        x = np.linspace(-4e-3, 4e-3, 161)
        setup = GapSetup(model="dynes", temperature=1.0, background="constant")
        template = gap_function(setup, x, np.ones_like(x))
        names = template.names
        values = template.initialize(x, 1 + np.exp(-((np.abs(x) - 1e-3) / 2e-4) ** 2))
        gaps = np.array([[1.0e-3, 1.1e-3, 1.2e-3], [1.05e-3, 1.15e-3, 1.25e-3]])
        cube = np.empty(gaps.shape + (len(x),))
        delta = names.index("Δ")
        for r in range(gaps.shape[0]):
            for c in range(gaps.shape[1]):
                v = values.copy()
                v[delta] = gaps[r, c]
                v[names.index("Γ")] = 2e-5
                cube[r, c] = template.evaluate(x, v)
        result = sm.fit_grid(lambda xx, yy: gap_function(setup, xx, yy), x, cube,
                             lambda xx, yy: np.ones(len(xx), bool))
        np.testing.assert_allclose(result.values[..., delta], gaps, rtol=1e-3)


class FeatureTests(unittest.TestCase):
    def test_peak_dip_and_integrals(self):
        x = np.linspace(-5.0, 5.0, 1001)
        centres = np.array([[1.0, 1.5], [2.0, 2.5]])
        background = 0.3 + 0.05 * x                                               # (a sloping background)
        cube = background + gauss(x[None, None, :], centres[..., None], 2.0, 0.3) \
            - gauss(x[None, None, :], -2.0, 0.5, 0.2)
        measures = [sm.Measure("peak", -0.8, 4.0), sm.Measure("dip", -3.5, -0.5), sm.Measure("value", 0.0),
                    sm.Measure("integral", -1.0, 3.0), sm.Measure("mean", -1.0, 3.0)]
        peak, dip, value, integral, mean = sm.feature_maps(cube, x, measures)
        self.assertEqual(set(peak), set(sm.MEASURE_QUANTITIES["peak"]))
        np.testing.assert_allclose(peak["energy"], centres, atol=2e-3)
        np.testing.assert_allclose(peak["prominence"], 2.0, atol=0.02)          # (above the sloping line)
        np.testing.assert_allclose(peak["fwhm"], 2.3548 * 0.3, atol=0.01)
        np.testing.assert_allclose(peak["area"], 2.0 * 0.3 * math.sqrt(2 * math.pi), rtol=0.01)
        np.testing.assert_allclose(dip["energy"], -2.0, atol=2e-3)
        np.testing.assert_allclose(dip["prominence"], 0.5, atol=0.01)
        np.testing.assert_allclose(dip["height"], 0.3 - 0.1 - 0.5, atol=0.01)   # (its value: below the background)
        expected = 0.3 + 2.0 * np.exp(-centres ** 2 / (2 * 0.09)) - 0.5 * math.exp(-4 / 0.08)
        np.testing.assert_allclose(value["value"], expected, atol=1e-3)
        reference = [np.trapezoid(cube[r, c][(x >= -1) & (x <= 3)], x[(x >= -1) & (x <= 3)]) for r, c in
                     np.ndindex(2, 2)]
        np.testing.assert_allclose(integral["integral"].ravel(), reference, rtol=1e-6)
        np.testing.assert_allclose(mean["mean"], integral["integral"] / 4.0)
        # no peak inside the range (it rises to the range's end): no value
        edge, = sm.feature_maps(cube, x, [sm.Measure("peak", 0.0, 0.8)])
        self.assertTrue(np.isnan(edge["energy"]).all())
        with self.assertRaisesRegex(ValueError, "ascending"):
            sm.feature_maps(cube, x[::-1], measures)

    def test_smoothing_and_text(self):
        x = np.linspace(-1, 1, 401)
        rng = np.random.default_rng(2)
        cube = gauss(x, 0.3, 1.0, 0.05)[None, None, :] + 0.2 * rng.normal(size=(3, 3, len(x)))
        rough, = sm.feature_maps(cube, x, [sm.Measure("peak", 0.0, 0.6)])
        smooth, = sm.feature_maps(cube, x, [sm.Measure("peak", 0.0, 0.6)], smooth=4.0)
        self.assertLess(np.nanstd(smooth["energy"] - 0.3), np.nanstd(rough["energy"] - 0.3) + 1e-12)
        self.assertEqual(sm.Measure("peak", 5e-4, 3e-3).text("mV", 1e-3), "Peak in 0.5 … 3 mV")
        self.assertEqual(sm.Measure("value", 0.0).text("mV", 1e-3), "Value at 0 mV")


class RatioTests(unittest.TestCase):
    def test_setpoint_factor_cancels(self):
        x = np.linspace(-0.1, 0.1, 41)
        dos = 1 + 0.5 * x / 0.1 + 0.3 * np.cos(30 * x)                           # an asymmetric density of states
        factor = np.array([[1.0, 2.5], [0.4, 7.0]])                               # the setpoint effect: per point
        cube = factor[..., None] * dos
        energies, z, mismatch = sm.ratio_stack(cube, x, 0.01, 0.1)
        self.assertTrue(np.all(energies > 0))
        self.assertAlmostEqual(mismatch, 0.0, places=12)
        expected = np.interp(energies, x, dos) / np.interp(-energies, x, dos)
        for r, c in np.ndindex(2, 2):
            np.testing.assert_allclose(z[r, c], expected, rtol=1e-12)            # (the factor gone)
        current = factor[..., None] * np.cumsum(dos) * np.sign(x)                # (negative at −E)
        _e, ratio, _m = sm.ratio_stack(current, x, 0.0, 0.1, absolute=True)
        self.assertTrue(np.all(ratio > 0))

    def test_asymmetric_energies_interpolated(self):
        x = np.array([-0.1, -0.07, -0.02, 0.0, 0.03, 0.05, 0.1])
        cube = np.broadcast_to(2 + x, (2, 2, len(x))).copy()
        energies, z, mismatch = sm.ratio_stack(cube, x, 0.0, 1.0)
        np.testing.assert_allclose(energies, [0.03, 0.05, 0.1])
        np.testing.assert_allclose(z[0, 0], (2 + energies) / (2 - energies))     # (−E between the points)
        self.assertAlmostEqual(mismatch, 0.02)                                    # (−0.05: 0.02 from −0.07)
        with self.assertRaisesRegex(ValueError, "both sides"):
            sm.ratio_stack(cube[..., 3:], x[3:], 0.0, 1.0)


class RadialTests(unittest.TestCase):
    def test_vortex_core_profile_and_fit(self):
        step = (0.5, 0.5)  # nm
        row, col = np.indices((101, 121), dtype=float)
        centres = [(40.3, 50.6), (70.0, 90.2)]
        image = np.full(row.shape, 0.2)
        for r0, c0 in centres:
            r = np.hypot((row - r0) * step[0], (col - c0) * step[1])
            image += 0.8 * (1 - np.tanh(r / 4.0))                                  # ξ = 4 nm
        found = sm.refine_centre(image, 42, 52, "max", reach=6)
        np.testing.assert_allclose(found, centres[0], atol=0.2)
        self.assertEqual(sm.refine_centre(image, 42, 52, "click"), (42.0, 52.0))
        r, mean, spread, number = sm.radial_profile(image, [centres[0]], step, 12.0, 0.5)
        self.assertEqual(len(r), sm.ring_count(12.0, 0.5))
        self.assertTrue(np.all(np.diff(r[number > 0]) > 0))
        self.assertLess(float(np.nanmax(spread[1:10])), 0.05)                    # (round: little spread in a ring)
        fit = sm.fit_core(r, mean, "tanh")
        self.assertAlmostEqual(fit.values[2], 4.0, delta=0.1)
        self.assertAlmostEqual(fit.values[0], 0.2, delta=0.02)
        self.assertGreater(fit.r2, 0.999)
        both = sm.radial_profile(image, centres, step, 12.0, 0.5)
        np.testing.assert_allclose(both[1][:10], mean[:10], atol=0.02)          # (two alike vortices: one profile)
        for model in ("exp", "gauss"):
            self.assertGreater(sm.fit_core(r, mean, model).values[2], 0)
        with self.assertRaisesRegex(ValueError, "centre"):
            sm.radial_profile(image, [], step, 12.0, 0.5)

    def test_radial_stack_matches_each_map(self):
        rng = np.random.default_rng(4)
        cube = rng.normal(size=(30, 40, 5))
        cube[3, 4, 2] = np.nan
        centres = [(14.5, 20.0), (10.0, 10.0)]
        r, profiles, pixels = sm.radial_stack(cube, centres, (1.0, 1.0), 9.0, 1.0)
        self.assertEqual(profiles.shape, (len(r), 5))
        for e in range(5):
            r_e, mean, _spread, _number = sm.radial_profile(cube[:, :, e], centres, (1.0, 1.0), 9.0, 1.0)
            np.testing.assert_allclose(profiles[:, e], mean, equal_nan=True)
            np.testing.assert_allclose(r, r_e)


if __name__ == "__main__":
    unittest.main()
