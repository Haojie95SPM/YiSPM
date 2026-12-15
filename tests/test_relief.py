# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the relief of height maps for the 3D view: heights as drawn, ambient occlusion, cast shadows."""

from __future__ import annotations

import unittest

import numpy as np

from yispm.processing import relief


def pillar(size: int = 101, height: float = 1.0) -> np.ndarray:
    z = np.zeros((size, size))
    middle = size // 2
    z[middle - 5:middle + 6, middle - 5:middle + 6] = height
    return z


class HeightsTests(unittest.TestCase):
    def test_range_smoothing_and_missing_data(self):
        z = np.tile(np.linspace(0.0, 10.0, 50), (40, 1))
        z[3, 3] = 1000.0                                                      # a spike
        full = relief.prepare_heights(z)
        self.assertEqual((full.low, full.high), (0.0, 1000.0))
        self.assertLess(float(full.values[20, 49]), 0.02)                     # the ramp flattened by the spike
        robust = relief.prepare_heights(z, "robust")
        self.assertLess(robust.high, 11.0)
        self.assertEqual(float(robust.values[3, 3]), 1.0)                     # the spike clipped
        self.assertGreater(float(robust.values[20, 49]), 0.9)
        self.assertEqual(robust.values.dtype, np.float32)
        noisy = np.random.default_rng(0).normal(size=(60, 60))
        smooth = relief.prepare_heights(noisy, smoothing=3.0)
        self.assertLess(float(np.std(np.diff(smooth.values, axis=1))), float(np.std(np.diff(
            relief.prepare_heights(noisy).values, axis=1))) / 3)
        holes = z.copy()
        holes[10:20, 10:20] = np.nan
        holed = relief.prepare_heights(holes)
        self.assertFalse(holed.mask[15, 15])
        self.assertTrue(np.isfinite(holed.values).all())                      # filled from the nearest data
        self.assertAlmostEqual(float(holed.values[15, 15]), float(holed.values[15, 9]), places=2)
        empty = relief.prepare_heights(np.full((5, 5), np.nan))
        self.assertFalse(empty.mask.any())

    def test_cubic_mesh_for_small_images(self):
        z = np.add.outer(np.sin(np.linspace(0, 3, 32)), np.cos(np.linspace(0, 3, 24)))  # 32 rows × 24 columns
        cubic = relief.prepare_heights(z, interpolation="cubic")
        self.assertEqual(cubic.values.shape, (256, 192))                      # 8 × finer at most, proportions kept
        self.assertEqual(cubic.mask.shape, cubic.values.shape)
        self.assertAlmostEqual(cubic.factor[1], 8.0)
        self.assertEqual(relief.prepare_heights(np.zeros((128, 100)), interpolation="cubic").values.shape,
                         (512, 400))                                          # to about 512 points
        self.assertEqual(relief.prepare_heights(z).values.shape, z.shape)     # linear: as measured
        large = relief.prepare_heights(np.zeros((600, 600)), interpolation="cubic")
        self.assertEqual(large.values.shape, (600, 600))                      # large images: as measured

    def test_resample(self):
        colours = np.random.default_rng(1).random((7, 9, 3))
        out = relief.resample(colours, (20, 31), 1)
        self.assertEqual(out.shape, (20, 31, 3))
        np.testing.assert_allclose(out[0, 0], colours[0, 0])                  # the corners stay in place
        np.testing.assert_allclose(out[-1, -1], colours[-1, -1])


class OcclusionTests(unittest.TestCase):
    def test_pits_are_darker_than_peaks(self):
        pit = -pillar(80)
        hidden = relief.ambient_occlusion(pit, 0.05, 0.05, 1.0)
        self.assertEqual(hidden.shape, pit.shape)
        self.assertGreater(float(hidden[40, 40]), 0.8)                        # the bottom of a deep pit
        self.assertLess(float(hidden[5, 5]), 0.01)                            # a flat surface
        self.assertLess(float(relief.ambient_occlusion(-pit, 0.05, 0.05, 1.0)[40, 40]), 0.01)  # a peak
        foot = float(relief.ambient_occlusion(pillar(80), 0.05, 0.05, 1.0)[40, 33])  # beside a pillar
        self.assertGreater(foot, 0.05)
        self.assertLess(foot, float(hidden[40, 40]))


class ShadowTests(unittest.TestCase):
    def test_shadows_fall_away_from_the_light(self):
        z = pillar()
        for rotation, dark, bright in ((0, (50, 30), (50, 70)),               # from +x (the right): shadow left
                                       (180, (50, 70), (50, 30)),
                                       (90, (70, 50), (30, 50)),               # from +y (the top): shadow below
                                       (270, (30, 50), (70, 50))):
            with self.subTest(rotation=rotation):
                seen = relief.cast_shadows(z, 0.1, 0.1, rotation, 60)
                self.assertEqual(seen.shape, z.shape)
                self.assertLess(float(seen[dark]), 0.1)
                self.assertGreater(float(seen[bright]), 0.9)

    def test_length_softness_and_light_from_above(self):
        z = pillar()
        np.testing.assert_array_equal(relief.cast_shadows(z, 0.1, 0.1, 0, 0), 1.0)  # from straight above
        low = relief.cast_shadows(z, 0.1, 0.1, 0, 75)[50, :45]
        high = relief.cast_shadows(z, 0.1, 0.1, 0, 30)[50, :45]
        self.assertGreater(int((low < 0.5).sum()), int((high < 0.5).sum()) * 2)  # a low sun: longer shadows
        # length: height 1 at 30° above the horizon (tilt 60°) → 1 / tan 30° = 1.73 = 17 points of 0.1
        length = int((relief.cast_shadows(z, 0.1, 0.1, 0, 60)[50, :45] < 0.5).sum())
        self.assertAlmostEqual(length, 17, delta=2)
        sharp = relief.cast_shadows(z, 0.1, 0.1, 0, 60, 0.0)[30:70, 20]
        soft = relief.cast_shadows(z, 0.1, 0.1, 0, 60, 8.0)[30:70, 33]
        between = lambda values: int(((values > 0.1) & (values < 0.9)).sum())  # noqa: E731
        self.assertGreater(between(soft), between(sharp))                     # soft edges


if __name__ == "__main__":
    unittest.main()
