# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the robust line corrections (Flatten), scars, spots, nonlinear filters, masks, the terrace / step height
fit and the grain analysis (processing only; the windows are tested in test_image_tools_new.py)."""

from __future__ import annotations

import math
import unittest

import numpy as np

from yispm.processing import apply_history, flatten_simple, image_step_text, is_image_step, robust_line_offsets
from yispm.processing import defects, filters, grains, masks, terraces

RNG = np.random.default_rng(7)


def disc(shape, centre, radius, height=1.0):
    rows, cols = np.indices(shape)
    return np.where((rows - centre[0]) ** 2 + (cols - centre[1]) ** 2 <= radius ** 2, height, 0.0)


class RobustLineTests(unittest.TestCase):
    def setUp(self):
        self.surface = RNG.normal(0, 0.01, (60, 80))
        self.offsets = RNG.normal(0, 1.0, 60)[:, None]
        self.island = np.zeros((60, 80))
        self.island[10:40, 20:50] = 5.0          # 3/8 of each line it crosses: the mean is thrown off, not the median

    def test_median_ignores_an_island(self):
        z = self.surface + self.offsets + self.island
        flat = flatten_simple(z, "median")
        outside = self.island == 0
        self.assertLess(np.std(flat[outside]), 0.05)                     # the substrate level again
        mean_flat = flatten_simple(z, "offset")
        self.assertGreater(np.std(mean_flat[outside]), 0.5)               # (the mean: lines with the island sink)

    def test_median_of_differences_keeps_continuing_features(self):
        z = self.surface + self.offsets
        z[:, 40:] += np.linspace(0, 3, 60)[:, None]                       # a ramp from line to line on one side
        flat = flatten_simple(z, "median_difference")
        steps = np.diff(flat[:, :40].mean(axis=1))
        self.assertLess(np.abs(steps).max(), 0.05)                        # the lines matched
        self.assertAlmostEqual(robust_line_offsets(z, "median_difference")[0], 0.0)  # the first line kept

    def test_trimmed_mean(self):
        line = np.array([[0.0, 1, 2, 3, 4, 5, 6, 7, 8, 1000]])
        self.assertAlmostEqual(robust_line_offsets(line, "trimmed_mean", 10)[0], 4.5)  # without 0 and 1000
        self.assertAlmostEqual(robust_line_offsets(line, "trimmed_mean", 0)[0], line.mean())
        with_nan = np.array([[np.nan, 1.0, 2.0, 3.0, np.nan]])
        self.assertAlmostEqual(robust_line_offsets(with_nan, "median")[0], 2.0)

    def test_steps_and_columns(self):
        z = self.surface.T + self.offsets.T                               # offsets along the columns
        step = {"step": "flatten_simple", "subtract": "median", "direction": "columns"}
        self.assertTrue(is_image_step(step))
        self.assertLess(np.std(apply_history(z, [step])), 0.05)
        self.assertEqual(image_step_text(step), "lines flattened (median, columns)")
        trimmed = {"step": "flatten_simple", "subtract": "trimmed_mean", "trim": 15}
        self.assertEqual(image_step_text(trimmed), "lines flattened (trimmed mean, 15 % left out)")
        self.assertFalse(is_image_step({"step": "flatten_plus", "subtract": "median"}))  # (Flatten plus: fits only)


class ScarTests(unittest.TestCase):
    def test_bright_and_dark_scars_marked_and_removed(self):
        z = RNG.normal(0, 0.05, (50, 100)) + np.linspace(0, 1, 50)[:, None]
        clean = z.copy()
        z[20, 10:60] += 2.0        # a bright scar one line wide
        z[30:32, 40:90] -= 1.5     # a dark one, two lines wide
        z[10, 5:9] += 2.0          # too short: kept
        mask = defects.mark_scars(z, threshold=4.0, min_length=16, max_width=3)
        self.assertTrue(mask[20, 10:60].all() and mask[30:32, 40:90].all())
        self.assertFalse(mask[10].any())
        self.assertLess(mask.sum(), 50 + 100 + 10)
        fixed = defects.remove_scars(z, 4.0, 16, 3)
        self.assertLess(np.abs(fixed[20, 10:60] - clean[20, 10:60]).max(), 0.3)
        self.assertLess(np.abs(fixed[30:32, 40:90] - clean[30:32, 40:90]).max(), 0.3)
        self.assertFalse(defects.mark_scars(z, 4.0, 16, 3, kind="bright")[30:32].any())
        step = {"step": defects.REMOVE_SCARS, "threshold": 4.0, "min_length": 16, "max_width": 3, "kind": "both"}
        self.assertTrue(is_image_step(step))
        np.testing.assert_allclose(apply_history(z, [step]), fixed)
        self.assertIn("scars removed", image_step_text(step))

    def test_flat_image(self):
        self.assertFalse(defects.mark_scars(np.zeros((10, 10))).any())


class FillTests(unittest.TestCase):
    def test_laplace_fill_of_a_plane_is_exact(self):
        rows, cols = np.indices((30, 40), dtype=float)
        plane = 0.3 * rows - 0.2 * cols + 1.0
        z = plane.copy()
        z[10:20, 15:25] = 50.0                                            # a defect
        mask = np.zeros(z.shape, dtype=bool)
        mask[10:20, 15:25] = True
        np.testing.assert_allclose(defects.fill_laplace(z, mask), plane, atol=1e-9)

    def test_area_without_values_around(self):
        z = np.ones((5, 5))
        self.assertTrue(np.isnan(defects.fill_laplace(z, np.ones((5, 5), dtype=bool))).all())

    def test_spots(self):
        z = np.zeros((40, 40))
        z += disc(z.shape, (20, 20), 4, 9.0)
        regions = [[14, 27, 14, 27, "ellipse"]]
        mask = defects.spots_mask(z.shape, regions)
        self.assertTrue(mask[20, 20] and not mask[14, 14])                # a disc, not the rectangle's corners
        np.testing.assert_allclose(defects.remove_spots(z, regions), 0.0, atol=1e-9)
        step = {"step": defects.REMOVE_SPOTS, "regions": regions}
        self.assertTrue(is_image_step(step))
        self.assertEqual(image_step_text(step), "spots removed (1 area)")
        with self.assertRaises(ValueError):
            defects.remove_spots(z, [[5, 5, 2, 2]])


class FilterTests(unittest.TestCase):
    def test_median_removes_spikes(self):
        z = np.tile(np.linspace(0, 1, 30), (30, 1))
        z[10, 10] = 100.0
        out = filters.rank_filter(z, "median", 3)
        self.assertLess(out[10, 10], 1.0)
        self.assertAlmostEqual(out[20, 15], z[20, 15])

    def test_conservative_minimum_maximum(self):
        z = np.zeros((9, 9))
        z[4, 4] = 5.0
        self.assertEqual(filters.rank_filter(z, "conservative", 3)[4, 4], 0.0)
        self.assertEqual(filters.rank_filter(z, "maximum", 3)[3, 3], 5.0)
        self.assertEqual(filters.rank_filter(z, "minimum", 3)[4, 4], 0.0)

    def test_kuwahara_keeps_an_edge(self):
        z = np.zeros((20, 20))
        z[:, 10:] = 1.0
        z += RNG.normal(0, 0.05, z.shape)
        out = filters.rank_filter(z, "kuwahara", 5)
        self.assertLess(out[:, 5].std(), z[:, 5].std())                  # smoother
        self.assertGreater(out[:, 11].mean() - out[:, 8].mean(), 0.9)     # the edge still sharp

    def test_missing_pixels_and_steps(self):
        z = np.ones((8, 8))
        z[2, 2] = np.nan
        out = filters.rank_filter(z, "median", 5)
        self.assertTrue(np.isnan(out[2, 2]) and np.isfinite(out[3, 3]))
        with self.assertRaises(ValueError):
            filters.rank_filter(z, "median", 4)
        step = {"step": filters.RANK_FILTER, "filter": "median", "size": 5}
        self.assertTrue(is_image_step(step))
        self.assertFalse(is_image_step({"step": filters.RANK_FILTER, "filter": "median", "size": 2}))
        self.assertEqual(image_step_text(step), "median filter (5 × 5 px)")


class MaskTests(unittest.TestCase):
    def test_pack_and_steps(self):
        mask = RNG.random((7, 13)) > 0.5
        np.testing.assert_array_equal(masks.unpack_mask(masks.pack_mask(mask), mask.shape), mask)
        with self.assertRaises(ValueError):
            masks.unpack_mask("not base64!", (2, 2))
        rows, cols = np.indices((30, 30), dtype=float)
        plane = 0.1 * rows + 0.2 * cols
        z = plane + disc((30, 30), (15, 15), 5, 3.0)
        particle = disc((30, 30), (15, 15), 6) > 0
        level = {"step": masks.MASK_LEVEL, "mask": masks.pack_mask(particle), "shape": [30, 30], "order": 1}
        self.assertTrue(is_image_step(level))
        levelled = apply_history(z, [level])
        self.assertLess(np.abs(levelled[~particle]).max(), 1e-9)          # the plane through the rest only
        fill = {"step": masks.FILL_MASK, "mask": masks.pack_mask(particle), "shape": [30, 30]}
        np.testing.assert_allclose(apply_history(z, [fill]), plane, atol=1e-9)
        self.assertEqual(image_step_text(fill), f"masked data interpolated ({int(particle.sum())} px)")
        with self.assertRaises(ValueError):
            apply_history(np.zeros((10, 10)), [fill])                     # made for another size

    def test_threshold_otsu_outliers(self):
        z = np.concatenate([RNG.normal(0, 0.1, 500), RNG.normal(5, 0.1, 300)]).reshape(20, 40)
        level = masks.otsu_threshold(z)
        self.assertTrue(0.5 < level < 4.5)
        self.assertEqual(int(masks.threshold_mask(z, low=level).sum()), 300)
        flat = RNG.normal(0, 0.1, (30, 30))
        flat[5, 5] = 10.0
        found = masks.outlier_mask(flat)
        self.assertTrue(found[5, 5])
        self.assertLess(found.sum(), 5)

    def test_shape_changes(self):
        mask = disc((21, 21), (10, 10), 3) > 0
        self.assertGreater(masks.grow(mask, 2).sum(), mask.sum())
        self.assertLess(masks.shrink(mask, 1).sum(), mask.sum())
        ring = (disc((21, 21), (10, 10), 6) > 0) & ~mask
        np.testing.assert_array_equal(masks.fill_holes(ring), disc((21, 21), (10, 10), 6) > 0)
        speck = mask.copy()
        speck[0, 0] = True
        np.testing.assert_array_equal(masks.remove_small(speck, 5), mask)
        self.assertEqual(masks.combine(speck, mask, "remove").sum(), 1)  # the speck alone is left
        self.assertEqual(masks.combine(mask, speck, "intersect").sum(), mask.sum())


def stepped_surface(step=0.2, tilt=(0.004, -0.002), noise=0.003, shape=(120, 160)):
    """Four terraces (levels 0, 1, 3, 2 steps) separated by sharp edges, on a tilted plane."""
    rows, cols = np.indices(shape, dtype=float)
    levels = np.select([cols < 40, cols < 80, cols < 120], [0, 1, 3], 2)
    z = levels * step + tilt[0] * cols + tilt[1] * rows + RNG.normal(0, noise, shape)
    return z, levels


class TerraceTests(unittest.TestCase):
    def test_step_height_and_levels(self):
        z, levels = stepped_surface()
        labels = terraces.segment_terraces(z, threshold=5.0, min_area=200, grow=1)
        self.assertEqual(int(labels.max()), 4)
        fit = terraces.fit_terraces(z, labels, degree=1, mode="step")
        self.assertAlmostEqual(fit.step, 0.2, delta=0.003)
        self.assertLess(fit.step_error, 0.01)
        found = {int(levels[labels == k][0]): int(fit.levels[k - 1]) for k in range(1, 5)}
        self.assertEqual(found, {0: 0, 1: 1, 3: 3, 2: 2})
        flat = fit.levelled(z)
        for level in range(4):                                            # each terrace flat at its height
            part = flat[(levels == level) & (labels > 0)]
            self.assertAlmostEqual(float(np.mean(part)), level * fit.step, delta=0.01)
            self.assertLess(float(np.std(part)), 0.01)
        self.assertLess(fit.residual_rms, 0.01)

    def test_free_heights_and_given_step(self):
        z, levels = stepped_surface()
        labels = terraces.segment_terraces(z, 5.0, 200, 1)
        free = terraces.fit_terraces(z, labels, 1, "free")
        self.assertTrue(math.isnan(free.step))
        self.assertAlmostEqual(float(free.heights.max()), 0.6, delta=0.01)
        given = terraces.fit_terraces(z, labels, 1, "step", expected=0.21)
        self.assertAlmostEqual(given.step, 0.2, delta=0.003)

    def test_step(self):
        z, _ = stepped_surface()
        step = {"step": terraces.TERRACE_LEVEL, "degree": 1, "threshold": 5.0, "min_area": 200, "grow": 1,
                "mode": "step", "expected": 0.0}
        self.assertTrue(is_image_step(step))
        out = apply_history(z, [step])
        self.assertLess(np.nanstd(out[:, :35]), 0.01)
        self.assertIn("terraces levelled", image_step_text(step))
        with self.assertRaises(ValueError):
            terraces.fit_terraces(z, np.zeros(z.shape, dtype=int))


class GrainTests(unittest.TestCase):
    def test_marking_and_measuring(self):
        shape = (80, 100)
        z = disc(shape, (20, 20), 6, 2.0) + disc(shape, (50, 70), 10, 3.0) + RNG.normal(0, 0.02, shape)
        labels, level = grains.mark_grains(z, kind="hills")               # Otsu's level
        self.assertTrue(0.1 < level < 1.9)
        self.assertEqual(int(labels.max()), 2)
        g = grains.measure_grains(z, labels, pixel=(1e-9, 1e-9), level=level)
        order = np.argsort(g.values["area"])
        self.assertAlmostEqual(g.values["diameter"][order[0]], 12e-9, delta=0.5e-9)  # discs of radius 6 and 10 px
        self.assertAlmostEqual(g.values["diameter"][order[1]], 20e-9, delta=0.5e-9)
        self.assertAlmostEqual(g.values["maximum"][order[1]], 3.0, delta=0.1)
        self.assertAlmostEqual(g.values["major"][order[1]] / g.values["minor"][order[1]], 1.0, delta=0.05)
        self.assertAlmostEqual(g.values["centre_x"][order[1]], 70.5e-9, delta=0.5e-9)
        self.assertAlmostEqual(g.values["centre_y"][order[1]], (80 - 50 - 0.5) * 1e-9, delta=0.5e-9)
        self.assertFalse(g.touches_edge.any())
        self.assertAlmostEqual(g.coverage(), g.values["area"].sum() / (80e-9 * 100e-9))
        kept = grains.filter_grains(g, {"area": (200e-18, None)})
        self.assertEqual(int(kept.max()), 1)

    def test_ellipse_orientation_and_edge(self):
        rows, cols = np.indices((60, 60))
        u, v = cols - 30, 30 - rows                                        # y up
        angle = math.radians(30)
        ellipse = ((u * math.cos(angle) + v * math.sin(angle)) / 15) ** 2 + \
                  ((-u * math.sin(angle) + v * math.cos(angle)) / 5) ** 2 <= 1
        z = ellipse.astype(float)
        z[:5, :5] = 1.0                                                    # a grain in the corner
        labels, _ = grains.mark_grains(z, 0.5)
        g = grains.measure_grains(z, labels, level=0.5)
        big = int(np.argmax(g.values["area"]))
        self.assertAlmostEqual(g.values["orientation"][big], 30.0, delta=2.0)
        self.assertAlmostEqual(g.values["major"][big], 30.0, delta=1.5)
        self.assertEqual(int(g.touches_edge.sum()), 1)
        self.assertEqual(int(grains.filter_grains(g, drop_edge=True).max()), 1)

    def test_watershed_splits_touching_grains(self):
        shape = (60, 80)
        rows, cols = np.indices(shape)
        z = (np.exp(-((rows - 30) ** 2 + (cols - 30) ** 2) / 80) + np.exp(-((rows - 30) ** 2 + (cols - 46) ** 2) / 80))
        joined, _ = grains.mark_grains(z, 0.2)
        self.assertEqual(int(joined.max()), 1)
        split, _ = grains.mark_grains(z, 0.2, split=True, min_distance=4)
        self.assertEqual(int(split.max()), 2)

    def test_holes(self):
        z = -disc((40, 40), (20, 20), 5, 1.0)
        labels, _ = grains.mark_grains(z, -0.5, kind="holes")
        g = grains.measure_grains(z, labels, level=-0.5, kind="holes")
        self.assertEqual(g.count, 1)
        self.assertAlmostEqual(g.values["height"][0], 0.5)               # depth below the level


if __name__ == "__main__":
    unittest.main()
