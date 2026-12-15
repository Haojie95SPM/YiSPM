# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the processing functions.  Run from the project folder with:  python -m unittest -v"""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from yispm.core.data import Axis, Channel, GridData, SpectrumData

from yispm.processing import (current_channel_name, derivative, derivative_x, distances_along, downsample,
                                    equalize, flatten_lines, forward_backward, normalise, reference_x, resample,
                                    robust_levels, split_sweep_directions, subtract_plane, sweep_ramps)


class ProcessingTests(unittest.TestCase):
    def test_subtract_plane(self):
        rows, cols = np.indices((5, 7))
        z = 0.3 * cols - 2.0 * rows + 4.0
        z[2, 3] = np.nan
        out = subtract_plane(z)
        np.testing.assert_allclose(out[np.isfinite(out)], 0.0, atol=1e-12)
        self.assertTrue(np.isnan(out[2, 3]))

    def test_flatten_lines(self):
        z = np.arange(4)[:, None] * 10.0 + np.array([[0.0, 1.0, 2.0]])  # line offsets 0, 10, 20, 30
        np.testing.assert_allclose(flatten_lines(z), np.tile([-1.0, 0.0, 1.0], (4, 1)))

    def test_derivative(self):
        z = np.tile(np.arange(5.0) ** 2, (2, 1))
        np.testing.assert_allclose(derivative_x(z)[0], np.gradient(np.arange(5.0) ** 2))

    def test_equalize(self):
        out = equalize(np.array([[10.0, -5.0], [np.nan, 1000.0]]))
        np.testing.assert_allclose(out[np.isfinite(out)], [0.5, 0.0, 1.0])
        self.assertTrue(np.isnan(out[1, 0]))

    def test_downsample_ignores_nan(self):
        z = np.arange(16.0).reshape(4, 4)
        z[0, 0] = np.nan
        out = downsample(z, 2)
        self.assertEqual(out.shape, (2, 2))
        self.assertAlmostEqual(out[0, 0], (1 + 4 + 5) / 3)
        self.assertAlmostEqual(out[1, 1], (10 + 11 + 14 + 15) / 4)

    def test_robust_levels(self):
        z = np.concatenate([np.linspace(0, 1, 1000), [1e6]])
        lo, hi = robust_levels(z, 1, 99)
        self.assertLess(hi, 2)
        self.assertEqual(robust_levels(np.full(3, np.nan)), (0.0, 1.0))


class SweepTests(unittest.TestCase):
    # Like a Createc sweep: 3 points at 2.5 V, ramp to -1 V, ramp back, 2 points at 2.5 V.
    bias = np.concatenate([[2.5] * 3, np.linspace(2.5, -1, 8)[1:], np.linspace(-1, 2.5, 8)[1:], [2.5] * 2])

    def test_ramps(self):
        ramps = sweep_ramps(self.bias)
        self.assertEqual(ramps, [slice(2, 10), slice(9, 17)])  # the turning point (9) is in both
        forward, backward = forward_backward(self.bias)
        self.assertEqual((forward, backward), tuple(ramps))
        self.assertIsNone(forward_backward(np.full(10, 0.3)))  # constant: never swept
        self.assertIsNone(forward_backward(np.linspace(0, 1, 10))[1])  # one way only

    def test_resample_and_derivative(self):
        x = np.linspace(1, -1, 5)
        np.testing.assert_allclose(resample(x, 2 * x, [-0.5, 0.25, 3.0]), [-1.0, 0.5, np.nan])
        many = np.stack([2 * x, 3 * x])  # several spectra at once
        np.testing.assert_allclose(resample(x, many, [0.25, 1.0]), [[0.5, 2.0], [0.75, 3.0]])
        y = 2 * x
        y[0] = np.nan  # a missing point only affects its neighbours
        np.testing.assert_allclose(resample(x, y, [-1.0, 0.75]), [-2.0, np.nan])
        np.testing.assert_allclose(derivative(np.array([[0.0, 1.0, 4.0]]), [0.0, 1.0, 2.0]), [[1.0, 2.0, 3.0]])

    def test_split_back_and_forth_grid(self):
        # Like the Createc specgrid: 2 points at 1 V, ramp to -1 V (5 points), fast return (3 points).
        bias = np.array([1.0, 1.0, 0.5, 0.0, -0.5, -1.0, 0.0, 1.0])
        data = np.broadcast_to(bias * 10, (2, 3, len(bias))).copy()  # signal = 10 x bias
        grid = GridData(name="g", source_path=Path("g"), source_format="test",
                        channels=[Channel(name="Current", unit="A", data=data)],
                        sweep=Axis(name="Bias", unit="V", values=bias))
        split = split_sweep_directions(grid)
        np.testing.assert_allclose(split.sweep.values, [1.0, 0.5, 0.0, -0.5, -1.0])
        self.assertEqual(split.channel_labels(), ["Current (forward)", "Current (backward)"])
        np.testing.assert_allclose(split.channel("Current", "forward").data[1, 2], [10, 5, 0, -5, -10])
        # backward measured at -1, 0, 1 V: interpolated on the forward values (linear signal: exact)
        np.testing.assert_allclose(split.channel("Current", "backward").data[0, 0], [10, 5, 0, -5, -10])
        self.assertIn("interpolated", split.channel("Current", "backward").meta["Backward sweep"])
        self.assertIn("backward -1 V → 1 V (3 points)", split.info["Sweep"])
        self.assertTrue(split.info["Points not shown"].startswith("1 "))
        self.assertIs(split_sweep_directions(split), split)  # monotonic now: unchanged

    def test_monotonic_sweeps_are_unchanged_and_bwd_partners_marked(self):
        x = Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 4))
        spec = SpectrumData(name="s", source_path=Path("s"), source_format="test", x=x,
                            channels=[Channel(name="I", unit="A", data=np.zeros(4)),
                                      Channel(name="I", unit="A", data=np.ones(4), direction="backward"),
                                      Channel(name="Z", unit="m", data=np.zeros(4))])
        result = split_sweep_directions(spec)
        self.assertEqual(result.channel_labels(), ["I (forward)", "I (backward)", "Z"])
        self.assertIs(result.x, spec.x)

    def test_normalisations(self):
        v = np.linspace(-1, 1, 21)
        i = np.stack([2e-9 * v, 4e-9 * v])  # two ohmic spectra
        for method in ("iv", "iv_broadened"):  # (dI/dV)/(I/V) = 1 for an ohmic junction
            y, unit = normalise(i, v, method, current=i, signal_is_current=True)
            np.testing.assert_allclose(y[np.isfinite(y)], 1.0)
            self.assertEqual(unit, "a.u.")
        self.assertTrue(np.isnan(normalise(i, v, "iv", current=i, signal_is_current=True)[0][:, 10]).all())  # 0 V
        self.assertTrue(np.isfinite(normalise(i, v, "iv_broadened", current=i, signal_is_current=True)[0]).all())
        lock_in = np.full_like(i, 3.0)  # a dI/dV signal: divided by the current's I/V
        np.testing.assert_allclose(normalise(lock_in, v, "iv_broadened", current=i)[0][0], 3.0 / 2e-9)
        np.testing.assert_allclose(normalise(i, v, "mean")[0][0], i[0] / i[0].mean())
        np.testing.assert_allclose(normalise(i, v, "max")[0][1, -1], 1.0)
        ends = normalise(np.abs(i), v, "ends")[0]  # 5 % of 21 points: 1 point at each end
        np.testing.assert_allclose(ends[:, [0, -1]], 1.0)
        conductance, unit = normalise(i, v, "conductance", unit="A", x_unit="V")
        self.assertEqual(unit, "S")
        np.testing.assert_allclose(conductance[1, :3], 4e-9)
        log, _ = normalise(np.array([1e-10, -1e-9, 0.0]), np.array([1.0, 2.0, 3.0]), "log")
        np.testing.assert_allclose(log, [-10, -9, np.nan])
        with self.assertRaises(ValueError):
            normalise(i, v, "iv")  # needs the current

    def test_normalisation_at_a_point(self):
        v = np.array([0.5, -1.0, 0.0, 1.0, -0.5])  # sweep values in any order
        y = np.stack([v + 2.0, 3.0 * (v + 2.0)])
        y[1, 3] = np.nan  # the second spectrum misses its highest point
        left, unit = normalise(y, v, "left")
        np.testing.assert_allclose(left, y / np.array([[1.0], [3.0]]))  # ÷ value at -1 V
        self.assertEqual(unit, "a.u.")
        right = normalise(y, v, "right")[0]
        np.testing.assert_allclose(right[0], y[0] / 3.0)
        np.testing.assert_allclose(right[1], y[1] / 7.5)  # the first measured point from the right: 0.5 V
        self.assertEqual((reference_x(v, "left"), reference_x(v, "right")), (-1.0, 1.0))
        self.assertEqual(reference_x(v, "point", 0.2), 0.0)  # the nearest measured sweep value
        point = normalise(y, v, "point", at=-0.4)[0]
        np.testing.assert_allclose(point, y / y[:, [4]])  # ÷ value at -0.5 V
        np.testing.assert_allclose(point[:, 4], 1.0)
        grid = normalise(np.broadcast_to(y[0], (3, 4, 5)), v, "point", at=1.0)[0]  # any leading shape
        np.testing.assert_allclose(grid[..., 3], 1.0)
        self.assertTrue(np.isnan(normalise(np.full((2, 5), np.nan), v, "left")[0]).all())
        with self.assertRaises(ValueError):
            normalise(y, v, "point")  # needs the point
        self.assertIsNone(reference_x(v, "mean"))

    def test_normalisation_at_a_typed_value(self):
        v = np.array([0.5, -1.0, 0.0, 1.0, -0.5])  # sweep values in any order
        y = np.stack([v + 2.0, (v + 2.0) ** 2])
        self.assertEqual(reference_x(v, "value", 0.2), 0.2)  # exactly as typed, not the nearest measured value
        self.assertEqual(reference_x(v, "value", 1.0 + 1e-12), 1.0)  # a rounding error beyond an end
        self.assertIsNone(reference_x(v, "value", 1.1))  # outside the sweep
        typed, unit = normalise(y, v, "value", at=0.2)
        self.assertEqual(unit, "a.u.")
        # Between 0 and 0.5 V: 2.2 for the line, 0.6·4 + 0.4·6.25 = 4.9 for the parabola (linear interpolation)
        np.testing.assert_allclose(typed, y / np.array([[2.2], [4.9]]))
        np.testing.assert_allclose(normalise(y, v, "value", at=-0.5)[0], normalise(y, v, "point", at=-0.5)[0])
        np.testing.assert_allclose(normalise(y, v, "value", at=-1.0)[0], normalise(y, v, "left")[0])
        grid = normalise(np.broadcast_to(y[0], (3, 4, 5)), v, "value", at=0.75)[0]  # any leading shape
        np.testing.assert_allclose(grid[..., 3], 3.0 / 2.75)
        gap = y.copy()
        gap[1, 0] = np.nan  # no data at 0.5 V: nothing to interpolate from
        self.assertTrue(np.isnan(normalise(gap, v, "value", at=0.2)[0][1]).all())
        self.assertEqual(normalise(gap, v, "value", at=0.0)[0][1, 2], 1.0)  # on a measured value: that one only
        with self.assertRaises(ValueError):
            normalise(y, v, "value", at=2.0)

    def test_current_channel(self):
        def channels(*names):
            return [Channel(name=n, unit="A", data=np.zeros(2)) for n in names]
        self.assertEqual(current_channel_name(channels("LI Demod 1 X", "Current")), "Current")
        self.assertEqual(current_channel_name(channels("Lock-in X", "Tunnel current")), "Tunnel current")
        self.assertIsNone(current_channel_name(channels("LI Demod 1 X", "LI Demod 1 Y")))

    def test_distances_along(self):
        np.testing.assert_allclose(distances_along([[0, 0], [3, 4], [3, 5]]), [0, 5, 6])
        self.assertIsNone(distances_along([[0, 0], [np.nan, 1]]))


if __name__ == "__main__":
    unittest.main()
