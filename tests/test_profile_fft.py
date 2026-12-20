# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Profile, Multiple profile and the 2D FFT filter window."""

from __future__ import annotations

import dataclasses
import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, ImageData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow, SpectrumWindow  # noqa: E402
from yispm.gui.fft_window import DEFAULT_OPTIONS, FFTFilterDialog, length_text, length_unit  # noqa: E402
from yispm.gui.image_tools import ProfileSelection, zoom_mapping  # noqa: E402
from yispm.gui import portable, representation  # noqa: E402
from yispm.processing import fourier2d, influence_profile, line_profile, profile_points  # noqa: E402

ROWS, COLS = 40, 60  # 0.1 nm pixels: 6 nm × 4 nm


def ramp() -> np.ndarray:
    """1 pm per column to the right, 10 pm per row downwards."""
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 1e-12 * cols + 1e-11 * rows


def image(z: np.ndarray, name: str = "ramp", pixel: float = 1e-10) -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * pixel,
                     y_size=rows * pixel, channels=[Channel(name="Z", unit="m", data=z, direction="forward")])


def flush_deletes() -> None:
    """Delete now the windows given to deleteLater (the event loop's job; otherwise they are left to the end of
    the interpreter, whose order of deletion upsets pyqtgraph's axes)."""
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def at(col: float, row_from_top: float, rows: int = ROWS) -> tuple[float, float]:
    """Axis coordinates (m) of the centre of pixel (row, col) of a 0.1 nm image."""
    return (col + 0.5) * 1e-10, (rows - row_from_top - 0.5) * 1e-10


def send(plot, kind, x: float, y: float, button=QtCore.Qt.MouseButton.LeftButton,
         modifiers=QtCore.Qt.KeyboardModifier.NoModifier) -> None:
    """A mouse event at axis coordinates (x, y) of ``plot``."""
    scene = plot.plot.vb.mapViewToScene(QtCore.QPointF(x, y))
    point = QtCore.QPointF(plot.mapFromScene(scene))
    buttons = QtCore.Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseButtonRelease else button
    pressed = button if kind != QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.NoButton
    QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
        kind, point, plot.viewport().mapToGlobal(point.toPoint()).toPointF(), pressed, buttons, modifiers))


def click(plot, x: float, y: float, modifiers=QtCore.Qt.KeyboardModifier.NoModifier,
          button=QtCore.Qt.MouseButton.LeftButton) -> None:
    send(plot, QtCore.QEvent.Type.MouseButtonPress, x, y, button=button, modifiers=modifiers)
    send(plot, QtCore.QEvent.Type.MouseButtonRelease, x, y, button=button, modifiers=modifiers)


def point_marks(panel) -> list:
    """The marks on points (crosses, spots) shown on a picture of the 2D FFT window: none — lines and the outlines
    of boxes only (user's wish)."""
    return [item for item in panel.box.childGroup.childItems()  # (all of them: also those added ignoring bounds)
            if isinstance(item, pg.ScatterPlotItem) and item.isVisible()]


def outlines(panel) -> list:
    """The outlines (boxes, ellipses) shown on a picture of the 2D FFT window."""
    return [item for item in panel.box.childGroup.childItems()
            if isinstance(item, pg.PlotCurveItem) and item.isVisible()]


def lattice(rows: int = 64, cols: int = 64, pixel: float = 1e-10, period: float = 8e-10,
            angle: float = 0.0) -> np.ndarray:
    """A hexagonal lattice of ``period`` (the distance between rows of atoms) rotated by ``angle`` degrees."""
    y, x = np.indices((rows, cols), dtype=float) * pixel
    y = (rows - 1) * pixel - y  # rows from the top: y upwards
    z = np.zeros((rows, cols))
    for k in range(3):
        theta = math.radians(angle + 60 * k)
        z += np.cos(2 * math.pi / period * (x * math.cos(theta) + y * math.sin(theta)))
    return 1e-11 * z


# ------------------------------------------------------------------------------- processing
class ProfileProcessingTests(unittest.TestCase):
    def test_values_along_the_line_are_interpolated(self):
        z = ramp()
        values = line_profile(z, (5.0, 10.0), (5.0, 20.0))                # along row 5, columns 10 → 20
        self.assertEqual(len(values), 11)                                   # one point per pixel crossed
        np.testing.assert_allclose(values, 1e-12 * np.arange(10, 21) + 5e-11, rtol=1e-12)
        diagonal = line_profile(z, (2.5, 3.5), (12.5, 13.5), points=3)      # between pixel centres
        np.testing.assert_allclose(diagonal, 1e-12 * np.array([3.5, 8.5, 13.5]) + 1e-11 * np.array([2.5, 7.5, 12.5]))

    def test_outside_the_image_and_missing_pixels(self):
        z = ramp()
        values = line_profile(z, (5.0, -3.0), (5.0, 3.0), points=7)          # starts 3 pixels left of the image
        self.assertTrue(np.all(np.isnan(values[:3])))                       # beyond the half pixel at the edge
        self.assertAlmostEqual(values[3], z[5, 0])
        self.assertAlmostEqual(line_profile(z, (5.0, -0.4), (5.0, 2.0))[0], z[5, 0])  # (-0.5 … 0: the edge pixel)
        z[5, 4] = np.nan
        self.assertTrue(np.isfinite(line_profile(z, (5.0, 3.0), (5.0, 3.0), points=2)).all())  # weight 0: ignored
        self.assertEqual(profile_points((0, 0), (0, 0.2)), 2)
        self.assertEqual(profile_points((0, 0), (3, 4)), 6)

    def test_influence_radius(self):
        z = np.zeros((9, 9))
        z[2, 4], z[6, 4] = 5.0, -3.0                                         # one bump above the line, one pit below
        highest, chosen = influence_profile(z, (4.0, 0.0), (4.0, 8.0), radius=2.0, look_for="maximum")
        self.assertEqual(highest[4], 5.0)                                    # 2 pixels away: within the radius
        self.assertEqual(highest[0], 0.0)                                    # far from it: the line's own value
        self.assertEqual(tuple(chosen[4]), (2.0, 4.0))                       # the pixel taken
        lowest, _ = influence_profile(z, (4.0, 0.0), (4.0, 8.0), radius=2.0, look_for="minimum")
        self.assertEqual(lowest[4], -3.0)
        mean, chosen = influence_profile(z, (4.0, 0.0), (4.0, 8.0), radius=1.0, look_for="average")
        self.assertTrue(np.all(mean == 0.0) and np.isnan(chosen).all())     # radius 1: neither is near enough
        outside, _ = influence_profile(z, (4.0, -5.0), (4.0, 3.0), radius=2.0, points=9)
        self.assertTrue(np.isnan(outside[:4]).all())                         # (as line_profile: outside → NaN)


class FourierProcessingTests(unittest.TestCase):
    def test_fast_transforms_equal_numpy(self):
        """The transforms (scipy's threads; k = 0 moved to the middle by a sign on the image, not by copying the
        transform) are numpy's centred ones — every type, even and odd sizes, with a pixel missing."""
        rng = np.random.default_rng(4)
        for shape in ((16, 16), (15, 17), (9, 8)):
            z = rng.normal(size=shape)
            z[1, 2] = np.nan
            for fft_type, (_name, axes, padded) in fourier2d.FFT_TYPES.items():
                with self.subTest(shape=shape, fft_type=fft_type):
                    t = fourier2d.forward(z, (0.5, 0.25), "rectangle", fft_type)
                    up = z[::-1]
                    data = np.where(np.isfinite(up), up - t.mean, 0.0)
                    sizes = [fourier2d.next_power_of_two(shape[a]) if padded else shape[a] for a in axes]
                    expected = np.fft.fftshift(np.fft.fftn(data, s=sizes, axes=axes), axes=axes)
                    np.testing.assert_allclose(t.coefficients, expected, atol=1e-12)
                    weights = rng.uniform(size=expected.shape)
                    back = np.fft.ifftn(np.fft.ifftshift(expected * weights, axes=axes), axes=axes).real
                    image_back = np.where(np.isnan(z), np.nan, (back[:shape[0], :shape[1]] + t.mean)[::-1])
                    np.testing.assert_allclose(fourier2d.inverse(t, t.coefficients * weights), image_back,
                                               atol=1e-12)

    def test_region_weights_only_in_their_boxes(self):
        """Each area is weighed over its box only: the same weights as over the whole transform."""
        t = fourier2d.forward(lattice(), (1.0, 1.0))
        regions = [{"shape": "ellipse", "corners": (0.05, 0.02, 0.2, 0.15), "window": "hann1"},
                   {"shape": "rect", "corners": (-0.3, 0.1, -0.1, 0.4), "window": "blackman"},
                   {"shape": "circle", "centre": (0.1, -0.2), "radius": 0.07},
                   {"shape": "rect", "corners": (0.9, 0.9, 1.2, 1.2), "window": "rectangle"}]  # (outside: nothing)
        u, v = t.axis_values(1)[None, :], t.axis_values(0)[:, None]
        expected = np.zeros(t.coefficients.shape)
        for region in regions:
            for area in (region, fourier2d.mirrored_region(t, region)):
                expected = np.maximum(expected, fourier2d._region_weight(t, area, u, v))
        np.testing.assert_array_equal(fourier2d.region_weights(t, regions), expected)

    def test_normalized_without_sign_as_with_it(self):
        values = np.abs(np.random.default_rng(2).normal(size=(30, 20)))
        values[0, 0] = 0.0
        floor = values.max() * fourier2d.LOG_RANGE
        np.testing.assert_allclose(fourier2d.normalized(values, "sqrt"), np.sqrt(values))
        np.testing.assert_allclose(fourier2d.normalized(values, "log"), np.log10(1 + values / floor))
        signed = values - 0.5                                                # (signed values: the sign kept)
        np.testing.assert_allclose(fourier2d.normalized(signed, "sqrt"), np.sign(signed) * np.sqrt(np.abs(signed)))

    def test_a_wave_gives_two_spots_at_its_k(self):
        x = np.arange(64) * 0.1                                             # nm
        z = np.tile(2.0 * np.cos(2 * np.pi * x / 0.8), (32, 1))             # 8 periods along X
        t = fourier2d.forward(z, (0.1, 0.1), "rectangle", "2d")
        modulus = t.display("modulus")
        row, col = np.unravel_index(np.argmax(modulus), modulus.shape)
        self.assertAlmostEqual(abs(t.axis_values(1)[col]), 1 / 0.8)         # k = 1/λ in 1/nm
        self.assertAlmostEqual(t.axis_values(0)[row], 0.0)
        self.assertAlmostEqual(modulus.max(), 1.0)                          # amplitude 2 → two spots of 1
        np.testing.assert_allclose(fourier2d.inverse(t), z, atol=1e-12)     # back again (mean added)
        np.testing.assert_allclose(t.display("rms") ** 2, t.display("power"), rtol=1e-9)  # (rectangle window)
        self.assertAlmostEqual(float(np.sum(t.display("rms") ** 2)), float(np.mean((z - z.mean()) ** 2)))

    def test_padding_and_1d_types(self):
        z = np.random.default_rng(0).normal(size=(30, 50))
        self.assertEqual(fourier2d.forward(z, fft_type="2d").coefficients.shape, (32, 64))
        self.assertEqual(fourier2d.forward(z, fft_type="rows").coefficients.shape, (30, 64))
        self.assertEqual(fourier2d.forward(z, fft_type="columns_nopad").coefficients.shape, (30, 50))
        for kind in fourier2d.FFT_TYPES:
            t = fourier2d.forward(z, (1.0, 1.0), "rectangle", kind)
            np.testing.assert_allclose(fourier2d.inverse(t), z, atol=1e-10)  # padding cut off again
        rows = fourier2d.forward(z, (0.5, 2.0), "hann1", "rows")
        self.assertEqual(rows.mirror((0.3, 4.0)), (-0.3, 4.0))               # 1D along X: positions along Y stay
        np.testing.assert_allclose(rows.axis_values(0), (np.arange(30) + 0.5) * 0.5)

    def test_windows(self):
        for kind in fourier2d.FFT_WINDOWS:
            window = fourier2d.window_array((20, 30), kind)
            self.assertEqual(window.shape, (20, 30))
            self.assertLessEqual(window.max(), 1.0 + 1e-12)
        self.assertEqual(fourier2d.window_array((20, 30), "ellipse")[0, 0], 0.0)
        hann = fourier2d.window_array((1, 31), "hann2", axes=(1,))[0]
        np.testing.assert_allclose(hann, np.hanning(31) ** 2)

    def test_window_centred_on_a_point(self):
        """Window on the image (user's wish): 1 at the point, 0 at its radius; a wave inside it keeps spots of a/2,
        a window beside a wave's domain sees no spot."""
        step = (0.1, 0.1)
        x = (np.arange(128) + 0.5) * 0.1
        weights = fourier2d.point_window((128, 128), step, (6.4, 6.4), 3.0, "hann1")
        self.assertAlmostEqual(weights[63, 63], 1.0, places=2)                    # (the pixel at the centre)
        self.assertEqual(weights[0, 0], 0.0)                                       # beyond the radius
        self.assertEqual(fourier2d.point_window((128, 128), step, (6.4, 6.4), 3.0, "ellipse").sum(),
                         np.sum(np.hypot(*np.meshgrid(x - 6.4, x - 6.4)) <= 3.0))  # Disc: the pixels inside
        top = fourier2d.point_window((128, 128), step, (6.4, 12.0), 1.0, "ellipse")   # (y from the bottom)
        self.assertGreater(top[:20].sum(), 0.0)
        self.assertEqual(top[20:].sum(), 0.0)
        wave = 2.0 * np.cos(2 * np.pi * x[None, :] / 0.8) + 5.0 + 0.0 * x[:, None]
        for kind in ("ellipse", "hann1", "blackman"):
            windowed = fourier2d.forward(wave, step, weights=fourier2d.point_window(wave.shape, step, (6.4, 6.4), 3.0,
                                                                                     kind))
            self.assertAlmostEqual(float(windowed.display("modulus").max()), 1.0, delta=0.01)
        domain = np.where(x[None, :] < 6.4, wave - 5.0, 0.0) + 0.0 * x[:, None]
        left = fourier2d.point_window(domain.shape, step, (3.2, 6.4), 2.5, "hann1")
        right = fourier2d.point_window(domain.shape, step, (9.6, 6.4), 2.5, "hann1")
        self.assertAlmostEqual(float(fourier2d.forward(domain, step, weights=left).display("modulus").max()), 1.0,
                               delta=0.01)
        self.assertAlmostEqual(float(fourier2d.forward(domain, step, weights=right).display("modulus").max()), 0.0,
                               delta=1e-9)

    def test_pass_and_cut_filters(self):
        x = np.arange(64) * 0.1
        wave = np.tile(np.cos(2 * np.pi * x / 0.8), (64, 1))
        noise = 0.3 * np.tile(np.cos(2 * np.pi * x / 0.2), (64, 1))       # a finer wave
        t = fourier2d.forward(wave + noise + 5.0, (0.1, 0.1))
        spot = {"shape": "circle", "centre": (1.25, 0.0), "radius": 0.3}    # its mirror (−1.25, 0) is added
        kept = fourier2d.inverse(t, fourier2d.filtered_coefficients(t, [("pass", [spot])]))
        np.testing.assert_allclose(kept, wave + 5.0, atol=1e-9)
        removed = fourier2d.inverse(t, fourier2d.filtered_coefficients(t, [("cut", [spot])]))
        np.testing.assert_allclose(removed, noise + 5.0, atol=1e-9)
        band = {"shape": "rect", "corners": (4.0, -10.0, 6.0, 10.0)}
        np.testing.assert_allclose(fourier2d.inverse(t, fourier2d.filtered_coefficients(t, [("cut", [band])])),
                                   wave + 5.0, atol=1e-9)
        self.assertEqual(fourier2d.filter_text([("pass", [spot, band]), ("cut", [spot])]),
                         "2D FFT filter: pass 2 areas → cut 1 area")

    def test_windows_shape_the_areas_of_the_filter(self):
        """The Window of the 2D FFT filter: a box (Rectangle), the ellipse in it, or the box with a weight falling
        to its edges (a soft filter); mirror images get the same weight, so the filtered image stays real."""
        x = np.arange(64) * 0.1
        z = np.tile(np.cos(2 * np.pi * x / 0.8), (64, 1))                   # spots at k = ±1.25, 0
        t = fourier2d.forward(z, (0.1, 0.1))
        u, v = t.axis_values(1), t.axis_values(0)
        centre = (u[32 + 8], v[32])                                          # the spot (k = 1.25 = 8/6.4)
        du = u[1] - u[0]
        box = (centre[0] - 4 * du, centre[1] - 4 * du, centre[0] + 4 * du, centre[1] + 4 * du)
        hard = fourier2d.region_weights(t, [{"shape": "rect", "corners": box, "window": "rectangle"}])
        self.assertEqual(int(hard.sum()), 2 * 81)                            # 9 × 9 points, and the mirror
        ellipse = fourier2d.region_weights(t, [{"shape": "ellipse", "corners": box, "window": "ellipse"}])
        self.assertLess(ellipse.sum(), hard.sum())
        self.assertEqual(ellipse[32, 40 - 4], 1.0)                           # its left end, within
        self.assertEqual(ellipse[32 - 4, 40 - 4], 0.0)                       # a corner of the box, outside
        hann = fourier2d.region_weights(t, [{"shape": "ellipse", "corners": box, "window": "hann1"}])  # (2D: round)
        self.assertAlmostEqual(hann[32, 40], 1.0)                            # 1 in the centre
        self.assertAlmostEqual(hann[32, 36], 0.0)                            # 0 at the edge
        self.assertAlmostEqual(hann[32, 38], 0.5)                            # halfway: 0.5 (cos²)
        self.assertAlmostEqual(hann[30, 40], 0.5)                            # alike in every direction
        self.assertEqual(hann[32 - 4, 40 - 4], 0.0)                          # a corner of the box: outside
        np.testing.assert_allclose(hann[32, 24:29], hann[32, 36:41][::-1])  # the mirror image alike
        flat = (centre[0] - 4 * du, centre[1] - 2 * du, centre[0] + 4 * du, centre[1] + 2 * du)  # a wide box
        oval = fourier2d.region_weights(t, [{"shape": "ellipse", "corners": flat, "window": "blackman"}])
        self.assertAlmostEqual(oval[32, 42], oval[33, 40])                   # half its width = half its height
        self.assertEqual(oval[32 + 2, 40], 0.0)                              # its top edge
        soft = fourier2d.inverse(t, fourier2d.filtered_coefficients(t, [("pass", [
            {"shape": "ellipse", "corners": box, "window": "hann1"}])]))
        np.testing.assert_allclose(soft, z, atol=1e-9)                       # the spot in the centre: kept fully
        self.assertTrue(np.isrealobj(soft))
        shifted = (box[0] + 2 * du, box[1], box[2] + 2 * du, box[3])         # the spot halfway to the edge
        half = fourier2d.inverse(t, fourier2d.filtered_coefficients(t, [("pass", [
            {"shape": "ellipse", "corners": shifted, "window": "hann1"}])]))
        np.testing.assert_allclose(half, 0.5 * z, atol=1e-9)                 # kept with the weight there
        cut = fourier2d.inverse(t, fourier2d.filtered_coefficients(t, [("cut", [
            {"shape": "ellipse", "corners": shifted, "window": "hann1"}])]))
        np.testing.assert_allclose(cut, 0.5 * z, atol=1e-9)                  # Cut keeps 1 − the weight
        self.assertEqual(fourier2d.filter_text([("pass", [{"shape": "ellipse", "corners": box, "window": "ellipse"}] * 2)]),
                         "2D FFT filter: pass 2 areas (Ellipse)")
        rows = fourier2d.forward(z, (0.1, 0.1), fft_type="rows")             # 1D: the weight along k only
        band = fourier2d.region_weights(rows, [{"shape": "rect", "corners": (1.0, 0.0, 1.5, 6.4), "window": "hann1"}])
        self.assertTrue(np.allclose(band, band[:1]))                         # the same on every line

    def test_peak_search_and_density(self):
        y, x = np.indices((41, 41), dtype=float)
        values = np.exp(-((x - 20.3) ** 2 + (y - 11.8) ** 2) / 8.0)
        row, col = fourier2d.peak_near(values, 13, 18, 10)
        self.assertAlmostEqual(row, 11.8, delta=0.1)
        self.assertAlmostEqual(col, 20.3, delta=0.1)
        x = np.arange(64) * 0.1
        z = np.tile(np.cos(2 * np.pi * x / 0.8), (64, 1))
        k, density = fourier2d.radial_density(fourier2d.forward(z, (0.1, 0.1)))
        self.assertAlmostEqual(k[int(np.nanargmax(density))], 1.25)
        k, density = fourier2d.radial_density(fourier2d.forward(z, (0.1, 0.1), fft_type="rows_nopad"))
        self.assertAlmostEqual(k[int(np.argmax(density))], 1.25)
        self.assertGreaterEqual(k.min(), 0.0)


# ------------------------------------------------------------------------------- profile
class ProfileDatasetTests(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(image(ramp()))
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        flush_deletes()

    def test_profile_of_the_displayed_values(self):
        w = self.window
        start, end = QtCore.QPointF(*at(10, 5)), QtCore.QPointF(*at(30, 5))
        profile = w.profile_dataset([start, end], number=2)
        self.assertEqual(profile.name, "Profile 2 from ramp")
        self.assertEqual((profile.x.name, profile.x.unit), ("Distance", "m"))
        self.assertAlmostEqual(profile.x.values[-1], 20e-10)
        self.assertEqual(len(profile.x.values), 21)
        channel = profile.channels[0]
        self.assertEqual((channel.label, channel.unit), ("Z (forward)", "m"))
        np.testing.assert_allclose(channel.data, w.displayed_data()[5, 10:31], atol=1e-20)  # (relative Z: as shown)
        self.assertIn("relative Z", profile.info["Processed before"])
        self.assertEqual(profile.info["Angle"], "0.0°")
        w.apply_step("plane")
        planed = w.profile_dataset([start, end])
        np.testing.assert_allclose(planed.channels[0].data, w.displayed_data()[5, 10:31], atol=1e-20)
        self.assertIn("global plane subtracted", planed.info["Processed before"])  # (the profile window's bar)

    def test_influence_radius_from_the_representation_settings(self):
        saved = representation.current()
        representation.set_current(dataclasses.replace(saved, influence_radius=True, radius=3, look_for="maximum"))
        try:
            profile = self.window.profile_dataset([QtCore.QPointF(*at(10, 10)), QtCore.QPointF(*at(30, 10))])
        finally:
            representation.set_current(saved)
        shown = self.window.displayed_data()
        np.testing.assert_allclose(profile.channels[0].data, shown[13, 10:31], atol=1e-20)  # 3 rows lower: higher
        self.assertIn("3 px, maximum", profile.info["Influence radius"])
        self.assertEqual(profile.metadata["Profile line"]["selected"][0], [13, 10])

    def test_images_with_their_own_axes(self):
        z = np.arange(20, dtype=float).reshape(4, 5)
        ds = ImageData(name="curves", source_path=Path("c"), source_format="test", x_size=0, y_size=0,
                       channels=[Channel(name="dI/dV", unit="S", data=z)],
                       axes=[Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 5)),
                             Axis(name="Line", unit="", values=np.arange(4.0))])
        window = ImageWindow(ds)
        profile = window.profile_dataset([QtCore.QPointF(-1.0, 3.0), QtCore.QPointF(1.0, 3.0)])  # the top line
        self.assertEqual((profile.x.name, profile.x.unit), ("Bias", "V"))
        np.testing.assert_allclose(profile.x.values, np.linspace(-1, 1, 5))
        np.testing.assert_allclose(profile.channels[0].data, z[0])
        slanted = window.profile_dataset([QtCore.QPointF(-1.0, 0.0), QtCore.QPointF(1.0, 3.0)])
        self.assertEqual(slanted.x.unit, "px")                              # V and lines: a distance in pixels
        window.deleteLater()


class ProfileSelectionTests(unittest.TestCase):
    def setUp(self):
        self.windows = []
        for _ in range(2):
            window = ImageWindow(image(ramp()))
            window.resize(640, 520)
            window.show()
            self.windows.append(window)
        APP.processEvents()
        self.plot = self.windows[0].plot

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        flush_deletes()

    def test_two_clicks_draw_a_line_and_more_can_follow(self):
        selection = ProfileSelection(self.plot)
        drawn = []
        selection.drawn.connect(drawn.append)
        before = self.plot.plot.vb.viewRange()
        click(self.plot, *at(10, 5))
        self.assertEqual(drawn, [])
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(20, 15))
        dark, light = selection._items[self.plot][2:]
        self.assertTrue(light.isVisible())                                  # the line follows the mouse
        click(self.plot, *at(30, 25))
        self.assertEqual(len(drawn), 1)
        plot, start, end = drawn[0][0]
        self.assertIs(plot, self.plot)
        self.assertAlmostEqual(start.x(), at(10, 5)[0])
        self.assertAlmostEqual(end.y(), at(30, 25)[1])
        self.assertEqual(self.plot.plot.vb.viewRange(), before)             # the image did not move
        click(self.plot, *at(5, 5))                                         # a second line
        click(self.plot, *at(5, 30))
        self.assertEqual(len(drawn), 2)
        self.assertTrue(selection._active)                                  # still drawing
        selection.stop()

    def test_shift_makes_the_line_horizontal_or_vertical(self):
        selection = ProfileSelection(self.plot)
        drawn = []
        selection.drawn.connect(drawn.append)
        click(self.plot, *at(10, 10))
        click(self.plot, *at(30, 14), modifiers=QtCore.Qt.KeyboardModifier.ShiftModifier)
        _, start, end = drawn[0][0]
        self.assertAlmostEqual(end.y(), start.y())                          # mostly sideways: horizontal
        click(self.plot, *at(10, 10))
        click(self.plot, *at(13, 30), modifiers=QtCore.Qt.KeyboardModifier.ShiftModifier)
        _, start, end = drawn[1][0]
        self.assertAlmostEqual(end.x(), start.x())                          # mostly up-down: vertical
        selection.stop()

    def test_escape_drops_the_line_and_right_click_ends(self):
        selection = ProfileSelection(self.plot)
        drawn, ended, hints = [], [], []
        selection.drawn.connect(drawn.append)
        selection.ended.connect(lambda: ended.append(True))
        selection.hint.connect(hints.append)
        click(self.plot, *at(10, 10))
        click(self.plot, *at(10.3, 10.2))                                   # less than a pixel: try again
        self.assertIn("at least one pixel", hints[-1])
        selection.escape()                                                  # the line begun is dropped
        self.assertIsNone(selection._start)
        self.assertEqual(ended, [])
        click(self.plot, *at(10, 10))
        click(self.plot, *at(25, 10), button=QtCore.Qt.MouseButton.RightButton)  # a line begun: its end
        self.assertEqual(len(drawn), 1)
        self.assertEqual(ended, [])
        click(self.plot, *at(10, 10), button=QtCore.Qt.MouseButton.RightButton)  # none begun: the end
        self.assertEqual(ended, [True])

    def test_followers_get_the_same_line(self):
        other = self.windows[1]
        selection = ProfileSelection(self.plot, [(other.plot, zoom_mapping(*self.windows[0].frame(), *other.frame()))])
        drawn = []
        selection.drawn.connect(drawn.append)
        click(self.plot, *at(10, 5))
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(20, 5))
        self.assertTrue(selection._items[other.plot][3].isVisible())        # shown on the other image too
        click(self.plot, *at(20, 5))
        (_, s0, e0), (plot, s1, e1) = drawn[0]
        self.assertIs(plot, other.plot)
        self.assertEqual((s0, e0), (s1, e1))                                # same unit: the same coordinates
        selection.stop()


class MainWindowProfileTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 900)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def test_profile_button(self):
        main = self.main
        source = main.add_data_window(image(ramp()))
        source.setGeometry(0, 0, 500, 450)
        widget = source.widget()
        APP.processEvents()
        action = main.process_actions["profile"]
        self.assertIs(main.profile_button.defaultAction(), action)           # the drop-down button: Profile first
        self.assertFalse(action.icon().isNull())
        main.profile_button.click()
        self.assertTrue(action.isChecked())
        before = len(main.data_windows())
        click(widget.plot, *at(10, 5))
        click(widget.plot, *at(30, 5))
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        profile_window = main.data_windows()[-1]
        self.assertIsInstance(profile_window.widget(), SpectrumWindow)
        self.assertEqual(profile_window.widget().dataset.name, "Profile 1 from ramp")
        self.assertGreaterEqual(profile_window.geometry().left(), source.geometry().right())  # next to the image
        self.assertFalse(profile_window.widget().side_panel_shown())        # the graph alone
        self.assertIs(profile_window.widget().view_state()["side_panel"], False)  # (kept by copies, sessions)
        self.assertIs(main.mdi.currentSubWindow(), source)                   # the image stays active
        self.assertIsNotNone(main._profile)                                  # ...ready for the next line
        self.assertIs(main.profile_manager.active.window, profile_window)    # the arrow keys move the line drawn
        self.assertTrue(main.profile_manager.keys)
        self.assertIn("the arrow keys move the line", main.statusBar().currentMessage())
        start = QtCore.QPointF(main.profile_manager.active.points[0])
        key(widget.plot, QtCore.Qt.Key.Key_Down)
        self.assertAlmostEqual(main.profile_manager.active.points[0].y(), start.y() - 1e-10, delta=1e-15)
        self.assertEqual(len(main.data_windows()), before + 1)              # (no new line)
        click(widget.plot, *at(5, 5))
        click(widget.plot, *at(5, 30))
        APP.processEvents()
        self.assertEqual(main.data_windows()[-1].widget().dataset.name, "Profile 2 from ramp")
        labels = lambda: [i.toPlainText() for i in widget.plot.plot.vb.childGroup.childItems()  # noqa: E731
                          if isinstance(i, pg.TextItem) and i.isVisible()]  # (Measure two points' numbers: hidden)
        self.assertEqual(sorted(labels()), ["1", "2"])                       # numbered lines on the image
        main.data_windows()[-1].close()
        flush_deletes()
        self.assertEqual(labels(), ["1"])                                    # its line left with it
        action.trigger()                                                     # Profile again: ended
        self.assertIsNone(main._profile)
        self.assertFalse(action.isChecked())

    def test_multiple_profile(self):
        main = self.main
        windows = [main.add_data_window(image(ramp() * (k + 1), f"image {k}")) for k in range(3)]
        main.mdi.setActiveSubWindow(windows[1])
        APP.processEvents()
        active = windows[1].widget()

        def choose(dialog):
            self.assertEqual(dialog.selected_windows(), [active])
            dialog.tile(2).setSelected(True)

        original = main_module.CurveSelectionDialog.exec
        main_module.CurveSelectionDialog.exec = lambda d: (choose(d), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.profile_button.menu().actions()[1].trigger()                # Multiple profile, from the list
        finally:
            main_module.CurveSelectionDialog.exec = original
        self.assertIs(main.profile_button.defaultAction(), main.process_actions["profile"])  # Profile always first
        widget, selection, kind = main._profile
        self.assertIs(widget, active)
        self.assertEqual(kind, "multiple_profile")
        before = len(main.data_windows())
        click(active.plot, *at(10, 5))
        click(active.plot, *at(30, 5))
        APP.processEvents()
        new = [w.widget() for w in main.data_windows()[before:]]
        self.assertEqual([w.dataset.name for w in new], ["Profile 1 from image 1", "Profile 1 from image 2"])
        np.testing.assert_allclose(new[1].dataset.channels[0].data, 1.5 * new[0].dataset.channels[0].data)
        manager = main.profile_manager
        self.assertIs(manager.active.image, active)                         # the arrow keys: the line drawn on...
        first, second = manager.profiles[-2:]
        before = [first.points[0].y(), second.points[0].y()]
        key(active.plot, QtCore.Qt.Key.Key_Up)
        self.assertAlmostEqual(first.points[0].y(), before[0] + 1e-10, delta=1e-15)
        self.assertAlmostEqual(second.points[0].y(), before[1] + 1e-10, delta=1e-15)  # ...and the other image's


def drag(plot, start, end, modifiers=QtCore.Qt.KeyboardModifier.NoModifier) -> None:
    send(plot, QtCore.QEvent.Type.MouseButtonPress, *start)
    send(plot, QtCore.QEvent.Type.MouseMove, *end, modifiers=modifiers)
    send(plot, QtCore.QEvent.Type.MouseButtonRelease, *end, modifiers=modifiers)


def key(plot, code, modifiers=QtCore.Qt.KeyboardModifier.NoModifier, kind=QtCore.QEvent.Type.KeyPress) -> bool:
    """A key event on the map ``plot`` (which has the focus); True if it was accepted — a ShortcutOverride accepted:
    the key is not left to the map's shortcuts."""
    event = QtGui.QKeyEvent(kind, code, modifiers)
    event.ignore()  # (as Qt sends a ShortcutOverride)
    QtWidgets.QApplication.sendEvent(plot, event)
    return event.isAccepted()


class ProfileEditingTests(unittest.TestCase):
    """The lines of profiles once drawn: dragged, and their right-click menu."""

    def setUp(self):
        self.saved = representation.current()
        self.main = main_module.MainWindow()
        self.main.resize(1500, 900)
        self.main.show()
        APP.processEvents()
        self.frame = self.main.add_data_window(image(ramp()))
        self.frame.setGeometry(0, 0, 500, 450)
        self.image = self.frame.widget()
        APP.processEvents()
        self.manager = self.main.profile_manager
        self.profile = self.manager.create(self.image, [QtCore.QPointF(*at(10, 5)), QtCore.QPointF(*at(30, 5))])
        self.main.mdi.setActiveSubWindow(self.frame)
        APP.processEvents()

    def tearDown(self):
        representation.set_current(self.saved)
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def curve(self) -> np.ndarray:
        return self.profile.window.widget().dataset.channels[0].data

    def menu(self, hit):
        menu = self.manager.menu(hit)
        self.menus = getattr(self, "menus", []) + [menu]  # (kept: without a parent the menu and its actions go)
        return menu

    def menu_texts(self, hit) -> list[str]:
        return [a.text() for a in self.menu(hit).actions() if not a.isSeparator()]

    def action(self, hit, text: str):
        menu = self.menu(hit)
        found = [a for a in menu.actions() if a.text() == text]
        for sub in (a.menu() for a in menu.actions() if a.menu() is not None):
            found += [a for a in sub.actions() if a.text() == text]
        return found[0]

    def test_drag_an_end_and_the_profile_follows(self):
        plot = self.image.plot
        drag(plot, at(30, 5), at(30, 25))                                  # the end, 20 pixels down
        self.assertAlmostEqual(self.profile.points[1].y(), at(30, 25)[1])
        self.assertAlmostEqual(self.profile.points[0].x(), at(10, 5)[0])   # the start stayed
        dataset = self.profile.window.widget().dataset
        self.assertAlmostEqual(dataset.x.values[-1], math.hypot(20, 20) * 1e-10, delta=3e-11)  # (screen pixels)
        shown = self.image.displayed_data()
        self.assertAlmostEqual(self.curve()[-1], shown[25, 30], delta=3e-12)  # the profile along the new line
        self.assertEqual(self.image.dataset.shape, (ROWS, COLS))           # the image itself is not changed
        drag(plot, at(30, 25), at(40, 28), modifiers=QtCore.Qt.KeyboardModifier.ShiftModifier)
        self.assertAlmostEqual(self.profile.points[1].y(), self.profile.points[0].y())  # Shift: horizontal

    def test_a_click_on_a_line_brings_its_window_forward(self):
        """Among many lines: a click on one brings its profile window to the front (the image stays active)."""
        second = self.manager.create(self.image, [QtCore.QPointF(*at(10, 25)), QtCore.QPointF(*at(30, 25))])
        self.main.mdi.setActiveSubWindow(self.frame)
        APP.processEvents()
        order = QtWidgets.QMdiArea.WindowOrder.StackingOrder
        self.profile.window.lower()
        self.assertIsNot(self.main.mdi.subWindowList(order)[-1], self.profile.window)
        click(self.image.plot, *at(20, 5))                                 # line 1
        self.assertIs(self.main.mdi.subWindowList(order)[-1], self.profile.window)
        self.assertIs(self.manager.active, self.profile)                   # (drawn in the active colour)
        self.assertIs(self.main.mdi.activeSubWindow(), self.frame)
        second.window.showMinimized()
        click(self.image.plot, *at(20, 25))                                # line 2: shown again, in front
        self.assertFalse(second.window.isMinimized())
        self.assertIs(self.main.mdi.subWindowList(order)[-1], second.window)
        self.assertEqual([p.points[0].y() for p in (self.profile, second)], [at(10, 5)[1], at(10, 25)[1]])  # unmoved

    def test_drag_the_whole_line(self):
        before = [QtCore.QPointF(p) for p in self.profile.points]
        drag(self.image.plot, at(20, 5), at(20, 15))                       # the middle of the line, 10 rows down
        for old, new in zip(before, self.profile.points):
            self.assertAlmostEqual(new.x(), old.x(), delta=1e-12)
            self.assertAlmostEqual(old.y() - new.y(), 10e-10, delta=0.3e-10)

    def test_arrow_keys_move_the_chosen_line(self):
        """(user's wish) The line drawn last — or clicked, dragged — moves with the arrow keys by a pixel of the image
        (Shift: ten), its profile following, up to the edge of the image; a point of it clicked: that point alone (its
        square larger); a click elsewhere on the map: the arrow keys are no longer the line's."""
        keys, plot, m = QtCore.Qt.Key, self.image.plot, self.manager
        modifier, override = QtCore.Qt.KeyboardModifier, QtCore.QEvent.Type.ShortcutOverride
        start, end = (QtCore.QPointF(p) for p in self.profile.points)
        self.assertTrue(m.keys)                                             # the line drawn: the whole line
        self.assertIsNone(m.chosen_point)
        self.assertTrue(key(plot, keys.Key_Right, kind=override))           # (the map's own arrow keys wait)
        self.assertFalse(key(plot, keys.Key_Right, modifier.AltModifier, kind=override))  # (Alt: a lattice's)
        key(plot, keys.Key_Right)
        key(plot, keys.Key_Up)
        key(plot, keys.Key_Left, modifier.ShiftModifier)                    # ten pixels
        for old, new in zip((start, end), self.profile.points):
            self.assertAlmostEqual(new.x(), old.x() - 9e-10, delta=1e-15)
            self.assertAlmostEqual(new.y(), old.y() + 1e-10, delta=1e-15)   # (up: the row above)
        np.testing.assert_allclose(self.curve(), self.image.displayed_data()[4, 1:22], atol=1e-20)  # the profile there
        self.assertIn("Profile 1: length 2 nm", self.main.statusBar().currentMessage())
        for _ in range(3):
            key(plot, keys.Key_Left, modifier.ShiftModifier)                # stops at the left edge of the image
        self.assertAlmostEqual(self.profile.points[0].x(), 0.0, delta=1e-15)
        self.assertAlmostEqual(self.profile.points[1].x(), 20e-10, delta=1e-15)  # (its length kept)
        click(plot, self.profile.points[1].x(), self.profile.points[1].y())  # its end clicked: the end alone
        self.assertEqual(m.chosen_point, 1)
        sizes = self.profile.line.handles.data["size"]
        self.assertGreater(sizes[1], sizes[0])                              # (its square larger)
        before = [QtCore.QPointF(p) for p in self.profile.points]
        key(plot, keys.Key_Down)
        self.assertEqual(self.profile.points[0], before[0])
        self.assertAlmostEqual(self.profile.points[1].y(), before[1].y() - 1e-10, delta=1e-15)
        self.assertAlmostEqual(self.profile.points[1].x(), before[1].x(), delta=1e-15)
        click(plot, *at(45, 30))                                            # elsewhere on the map
        self.assertFalse(m.keys)
        sizes = self.profile.line.handles.data["size"]
        self.assertEqual(sizes[0], sizes[1])
        self.assertFalse(key(plot, keys.Key_Right, kind=override))
        before = [QtCore.QPointF(p) for p in self.profile.points]
        key(plot, keys.Key_Right)
        self.assertEqual(self.profile.points, before)                       # not moved
        middle = (self.profile.points[0] + self.profile.points[1]) * 0.5
        click(plot, middle.x(), middle.y())                                 # the line clicked: the whole line again
        self.assertTrue(m.keys)
        self.assertIsNone(m.chosen_point)
        key(plot, keys.Key_Right)
        self.assertAlmostEqual(self.profile.points[0].x(), before[0].x() + 1e-10, delta=1e-15)
        self.assertAlmostEqual(self.profile.points[1].x(), before[1].x() + 1e-10, delta=1e-15)
        from yispm.gui.image_style import ImageText, TextOnImage
        text = TextOnImage(ImageText("(a)"))
        plot.plot.vb.addItem(text, ignoreBounds=True)
        text.setFocus()                                                     # a text chosen on the map keeps the keys
        self.assertFalse(key(plot, keys.Key_Right, kind=override))
        click(plot, middle.x() + 1e-10, middle.y())                         # the line clicked: the keys are its own
        self.assertFalse(text.is_chosen())
        self.assertTrue(key(plot, keys.Key_Right, kind=override))
        plot.plot.vb.removeItem(text)

    def test_the_line_menu(self):
        hit = self.manager.hit(self.image.plot, QtCore.QPointF(self.manager.screen_point(
            self.image.plot, QtCore.QPointF(*at(20, 5)))))
        self.assertEqual(hit.kind, "line")
        self.assertEqual(self.menu_texts(hit),
                         ["Add point", "Remove point", "Change active profile color", "Change default profile color",
                          "Copy profile", "Paste profile", "Remove profile", "Measure distance", "Rotate profile",
                          "Flip horizontally", "Flip vertically", "Enable influence radius", "Show selected points",
                          "Copy XYZ to clipboard"])
        enabled = {a.text(): a.isEnabled() for a in self.menu(hit).actions()}
        self.assertTrue(enabled["Add point"])
        self.assertFalse(enabled["Remove point"])                         # (a click on the line, 2 points only)
        self.assertFalse(enabled["Paste profile"])                        # nothing copied yet
        self.action(hit, "Add point").trigger()
        self.assertEqual(len(self.profile.points), 3)
        middle = self.manager.hit(self.image.plot, self.manager.screen_point(self.image.plot, self.profile.points[1]))
        self.assertEqual((middle.kind, middle.index), ("point", 1))
        drag(self.image.plot, (self.profile.points[1].x(), self.profile.points[1].y()), at(20, 20))
        self.assertIn("Through", self.profile.window.widget().dataset.info)  # a line of two segments
        middle = self.manager.hit(self.image.plot, self.manager.screen_point(self.image.plot, self.profile.points[1]))
        self.assertTrue(self.action(middle, "Remove point").isEnabled())
        self.action(middle, "Remove point").trigger()
        self.assertEqual(len(self.profile.points), 2)

    def test_influence_radius_from_the_menu(self):
        hit = self.manager.hit(self.image.plot, self.manager.screen_point(self.image.plot, self.profile.points[0]))
        plain = self.curve().copy()
        self.action(hit, "Enable influence radius").trigger()
        self.assertTrue(self.profile.options.influence)
        self.assertIn("Influence radius", self.profile.window.widget().dataset.info)
        self.assertTrue(np.all(self.curve() > plain))                       # maximum around the line: lower rows
        self.assertTrue(self.profile.line.band.isVisible())                 # the band of the radius on the image
        texts = self.menu_texts(hit)
        self.assertIn("Disable influence radius", texts)
        self.assertIn("Influence radius looks for", texts)
        looks = next(a.menu() for a in self.menu(hit).actions() if a.text() == "Influence radius looks for")
        self.assertEqual([a.text() for a in looks.actions() if a.isCheckable()], ["Maximum", "Minimum", "Average"])
        self.assertTrue(looks.actions()[0].isChecked())
        self.action(hit, "Minimum").trigger()
        self.assertEqual(self.profile.options.look_for, "minimum")
        self.assertTrue(np.all(self.curve() < plain))
        self.action(hit, "Show selected points").trigger()
        self.assertTrue(self.profile.line.selected.isVisible())
        self.action(hit, "Disable influence radius").trigger()
        np.testing.assert_allclose(self.curve(), plain)
        self.assertFalse(self.profile.line.band.isVisible())

    def test_rotate_flip_measure_xyz(self):
        m = self.manager
        self.assertTrue(m.rotate(self.profile, 90.0))                       # about its centre: now vertical
        a, b = self.profile.points
        self.assertAlmostEqual(a.x(), b.x(), delta=1e-15)
        self.assertAlmostEqual(abs(a.y() - b.y()), 20e-10, delta=1e-15)
        self.assertAlmostEqual(a.x(), at(20, 5)[0], delta=1e-15)
        m.flip(self.profile, horizontal=False)                              # top ↔ bottom: the ends swap
        self.assertAlmostEqual(self.profile.points[0].y(), b.y(), delta=1e-15)
        text = m.measure_text(self.profile)
        self.assertIn("Profile 1: length 2 nm", text)
        self.assertIn("ΔZ", text)
        xyz = m.xyz_text(self.profile).splitlines()
        self.assertEqual(xyz[0].split("\t")[0], "X (nm)")
        self.assertEqual(len(xyz) - 1, len(self.curve()))

    def test_copy_paste_and_remove(self):
        other = self.main.add_data_window(image(2 * ramp(), "other")).widget()
        APP.processEvents()
        self.assertFalse(self.main.act_paste_profile.isEnabled())
        self.manager.copy(self.profile)
        self.assertTrue(self.main.act_paste_profile.isEnabled())            # Edit ▸ Paste Profile (Ctrl+Shift+V)
        self.main.act_paste_profile.trigger()                               # on the active image: "other"
        pasted = self.manager.profiles[-1]
        self.assertIs(pasted.image, other)
        self.assertEqual([(p.x(), p.y()) for p in pasted.points], [(p.x(), p.y()) for p in self.profile.points])
        np.testing.assert_allclose(pasted.window.widget().dataset.channels[0].data, 2 * self.curve(), rtol=1e-9)
        before = len(self.main.data_windows())
        self.manager.remove(self.profile)
        flush_deletes()
        self.assertEqual(len(self.main.data_windows()), before - 1)
        self.assertNotIn(self.profile, self.manager.profiles)
        self.assertEqual(self.profile.line.items, [])                       # its line left the image

    def test_delete_key_removes_the_chosen_profile(self):
        """Delete on the image: the profile chosen (drawn or clicked last: the active one) goes with its window; the
        others stay; with none chosen, nothing.  Remove profile in the menu shows the key."""
        from PySide6 import QtTest
        main, m = self.main, self.manager
        second = m.create(self.image, [QtCore.QPointF(*at(10, 25)), QtCore.QPointF(*at(30, 25))])
        main.mdi.setActiveSubWindow(self.frame)
        APP.processEvents()
        self.assertIs(m.active, second)                                     # the one drawn last
        hit = m.hit(self.image.plot, m.screen_point(self.image.plot, QtCore.QPointF(*at(20, 5))))
        self.assertEqual(self.action(hit, "Remove profile").shortcut(), portable.delete_keys()[0])  # (macOS: ⌫)
        click(self.image.plot, *at(20, 5))                                  # line 1 chosen
        self.assertIs(m.active, self.profile)
        before = len(main.data_windows())
        self.image.plot.setFocus()
        APP.processEvents()
        QtTest.QTest.keyClick(self.image.plot, QtCore.Qt.Key.Key_Delete)
        APP.processEvents()
        if self.profile in m.profiles and self.profile.window.isVisible():  # (no active window for the key offscreen)
            main._delete_key.activated.emit()
        flush_deletes()
        APP.processEvents()
        self.assertNotIn(self.profile, m.profiles)                          # its line and its window gone
        self.assertEqual(self.profile.line.items, [])
        self.assertEqual(len(main.data_windows()), before - 1)
        self.assertIn(second, m.profiles)                                   # the other one stays
        self.assertIn("Removed Profile 1", main.statusBar().currentMessage())
        self.assertIsNone(m.active)
        self.assertFalse(main.delete_on_map())                              # none chosen now: nothing
        self.assertIn(second, m.profiles)
        click(self.image.plot, *at(20, 25))                                 # chosen again: Delete takes it
        self.assertTrue(main.delete_on_map())
        flush_deletes()
        self.assertNotIn(second, m.profiles)

    def test_the_profile_follows_the_image_processing(self):
        before = self.curve().copy()
        self.image.apply_step("plane")
        np.testing.assert_allclose(self.curve(), self.image.displayed_data()[5, 10:31], atol=1e-20)
        self.assertFalse(np.allclose(self.curve(), before, rtol=1e-3, atol=1e-15))  # (the ramp was a plane)

    def test_measure_two_points_shows_on_the_image(self):
        """Measure two points in a profile's window: crosses 1 and 2 on its line on the image, where the
        lines of the graph are; they follow the lines, the line edited, and go when the measure stops."""
        widget = self.profile.window.widget()
        line = self.profile.line
        self.assertFalse(line.marks.isVisible())
        self.main.mdi.setActiveSubWindow(self.profile.window)
        APP.processEvents()
        self.main.toggle_measure()
        first, second = widget.measurement.lines
        first.setValue(0.5e-9)                                              # the line: 2 nm to the right
        second.setValue(1.5e-9)
        self.assertTrue(line.marks.isVisible())
        xs, ys = line.marks.getData()
        np.testing.assert_allclose(xs, [at(15, 5)[0], at(25, 5)[0]], atol=1e-14)
        np.testing.assert_allclose(ys, [at(15, 5)[1]] * 2, atol=1e-14)
        self.assertEqual([label.textItem.toPlainText() for label in line.mark_labels], ["1", "2"])
        self.assertAlmostEqual(line.mark_labels[1].pos().x(), at(25, 5)[0], delta=1e-14)
        self.assertNotIn("P1", widget.readout.text())                       # (the read-out: distances and area)
        drag(self.image.plot, at(30, 5), at(30, 25))                         # the line edited: the crosses on it
        start, end = self.profile.points
        direction = (end - start) / math.hypot((end - start).x(), (end - start).y())
        xs, ys = line.marks.getData()
        self.assertAlmostEqual(xs[0], start.x() + 0.5e-9 * direction.x(), delta=1e-14)
        self.assertAlmostEqual(ys[0], start.y() + 0.5e-9 * direction.y(), delta=1e-14)
        widget.apply_curve_step({"step": "invert_x"})                       # x → −x in the graph
        first.setValue(-1.0e-9)
        xs, ys = line.marks.getData()
        self.assertAlmostEqual(xs[0], start.x() + 1.0e-9 * direction.x(), delta=1e-14)
        self.main.toggle_measure()                                          # stopped: the crosses go
        self.assertFalse(line.marks.isVisible())
        self.assertFalse(line.mark_labels[0].isVisible())

    def test_lines_of_a_multiple_profile_move_together(self):
        other = self.main.add_data_window(image(ramp(), "other")).widget()
        APP.processEvents()
        group = []
        first = self.manager.create(self.image, [QtCore.QPointF(*at(5, 30)), QtCore.QPointF(*at(25, 30))], group)
        second = self.manager.create(other, list(first.points), group)
        self.manager.set_points(first, [first.points[0], QtCore.QPointF(*at(25, 35))])
        self.assertAlmostEqual(second.points[1].y(), at(25, 35)[1])         # the other image's line too
        self.manager.set_options(first, influence=True)
        self.assertTrue(second.options.influence)

    def test_active_and_default_colours(self):
        self.manager.set_colours(active=(255, 0, 0), default=(0, 0, 255))
        self.assertEqual(representation.current().active_profile_colour, (255, 0, 0))
        self.assertIs(self.manager.active, self.profile)
        self.assertEqual(self.profile.line.light.opts["pen"].color().getRgb()[:3], (255, 0, 0))
        second = self.manager.create(self.image, [QtCore.QPointF(*at(5, 30)), QtCore.QPointF(*at(25, 30))])
        self.assertIs(self.manager.active, second)                          # the newest is the active one
        self.assertEqual(self.profile.line.light.opts["pen"].color().getRgb()[:3], (0, 0, 255))
        self.manager.window_activated(self.profile.window)                  # its window clicked: active again
        self.assertIs(self.manager.active, self.profile)

    def test_right_click_opens_the_menu_and_profile_tool_lets_lines_be_dragged(self):
        shown = []
        original = self.manager.show_menu
        self.manager.show_menu = lambda hit, position: shown.append(hit)
        try:
            send(self.image.plot, QtCore.QEvent.Type.MouseButtonPress, *at(20, 5),
                 button=QtCore.Qt.MouseButton.RightButton)
            send(self.image.plot, QtCore.QEvent.Type.MouseButtonRelease, *at(20, 5),
                 button=QtCore.Qt.MouseButton.RightButton)
        finally:
            self.manager.show_menu = original
        self.assertEqual([h.profile for h in shown], [self.profile])
        self.main.profile_button.click()                                    # the Profile tool on
        windows = len(self.main.data_windows())
        drag(self.image.plot, at(30, 5), at(35, 15))                         # on the end of the line: dragged
        self.assertAlmostEqual(self.profile.points[1].x(), at(35, 15)[0])
        self.assertEqual(len(self.main.data_windows()), windows)            # no new line begun
        self.assertFalse(self.main._profile[1].pending())


# ------------------------------------------------------------------------------- 2D FFT
class FFTDialogTests(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(image(lattice(angle=10.0), "graphene"))
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()
        self.dialog = FFTFilterDialog(self.window)
        self.dialog.show()
        APP.processEvents()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        self.window.close()
        self.window.deleteLater()
        flush_deletes()

    def test_status_texts_never_resize_the_pictures(self):
        d = self.dialog
        panels = (d.panel_image, d.panel_fft, d.panel_filtered, d.panel_filtered_fft)
        before = (d.size(), [p.size() for p in panels])
        long = "a long text in the status bar " * 30
        for label in (d.label_k, d.label_real):
            label.setText(long)
        APP.processEvents()
        self.assertEqual((d.size(), [p.size() for p in panels]), before)     # (it used to widen the window)
        self.assertEqual(d.label_k.toolTip(), long.strip())                  # the whole text: its tool tip
        self.assertEqual(d.label_k.text(), long)
        self.assertLessEqual(d.status_bar.height(), d.fontMetrics().lineSpacing() + 8)  # one line (user's wish)
        self.assertEqual(set(d.status_bar.findChildren(QtWidgets.QLabel)), {d.label_k, d.label_real})  # k | λ only

    def test_centre_cross_white(self):
        """The centre cross of the transforms: both its lines white and dashed (user's wish)."""
        for panel in (self.dialog.panel_fft, self.dialog.panel_filtered_fft):
            self.assertEqual({(line.pen.color().name(), line.pen.style()) for line in panel.cross},
                             {("#e6e6e6", QtCore.Qt.PenStyle.DashLine)})

    def test_shown_values_computed_once(self):
        """Measure, Filter on or off: the transform shown again without computing its values again."""
        d = self.dialog
        calls = []
        original = d.displayed
        d.displayed = lambda transform: (calls.append(transform), original(transform))[1]
        for button in (d.btn_measure, d.btn_filter):
            button.setChecked(True)
            button.setChecked(False)
        self.assertEqual(calls, [])
        d.set_option("normalization", "log")                                 # other values: computed
        self.assertEqual(len(calls), 1)

    def test_spots_seen_at_any_zoom(self):
        """A large image (1000 × 1000: a 1024 × 1024 transform in a panel of ~200 pixels): the panel draws one value
        per screen pixel at most, the largest of its points — a sharp spot stays seen (drawn whole, Qt's scaling
        skipped most points: the transform looked black); zoomed in, the part in view at full detail."""
        n = 1000
        x = np.arange(n) * 1e-10
        z = 1e-11 * np.cos(2 * np.pi * x / 8e-10)[None, :] * np.ones((n, 1))
        window = ImageWindow(image(z, "large"))
        window.show()
        APP.processEvents()
        d = FFTFilterDialog(window)
        d.show()
        APP.processEvents()
        try:
            panel = d.panel_fft
            values, _levels = d._display_values(d.transform)
            self.assertEqual(panel.values_shape, values.shape)
            scale = panel.devicePixelRatioF()
            drawn = panel.image.image
            self.assertLessEqual(drawn.shape[1], panel.box.width() * scale + 1)
            self.assertLessEqual(drawn.shape[0], panel.box.height() * scale + 1)
            self.assertEqual(float(drawn.max()), float(values.max()))        # the spot kept
            d.set_zoom(16.0)
            APP.processEvents()
            drawn = panel.image.image
            self.assertLessEqual(drawn.shape[1], values.shape[1] / 16 + 2)    # only the centre, point by point
        finally:
            d.close()
            d.deleteLater()
            window.close()
            window.deleteLater()
            flush_deletes()

    def test_search_box_seen_at_x1_and_zoomed_with_the_transform(self):
        """Calculate maximum: the box is Window size pixels of the screen at ×1 whatever the number of points of the
        transform (user's wish: 20 points of a 1024-point transform were a dot), and grows with the zoom — the same
        frequencies searched; the period, 0.8 nm, written 8 Å (user's wish)."""
        n = 1000                                                             # (100 nm wide: lengths in nm)
        x = np.arange(n) * 1e-10
        z = 1e-11 * np.cos(2 * np.pi * x / 8e-10)[None, :] * np.ones((n, 1))
        window = ImageWindow(image(z, "large"))
        window.show()
        APP.processEvents()
        d = FFTFilterDialog(window)
        d.show()
        APP.processEvents()
        try:
            self.assertEqual(d.source.units, ("nm", "nm"))
            canvas = d.panel_filtered_fft
            d.chk_maximum.setChecked(True)
            d.spin_window.setValue(20)
            d.btn_measure.setChecked(True)
            canvas.moved.emit(QtCore.QPointF(1.26, 0.01), QtCore.Qt.KeyboardModifier.NoModifier)

            def on_screen() -> float:  # the box's width in pixels of the screen
                xs, _ys = d._search_box.getData()
                (x0, x1), (y0, y1) = canvas.box.viewRange()
                return (xs.max() - xs.min()) * min(canvas.box.width() / (x1 - x0), canvas.box.height() / (y1 - y0))

            self.assertTrue(d._search_box.isVisible())
            self.assertAlmostEqual(on_screen(), 20, delta=1)                 # seen at ×1
            self.assertGreater(d.search_size()[0], 60)                       # (many points of the transform)
            self.assertIn("λ = 8 Å", d.label_real.text())                    # 0.8 nm: in Å
            box = d._measure_box
            d.set_zoom(4.0)
            self.assertAlmostEqual(on_screen(), 80, delta=4)                 # grows with the transform...
            self.assertEqual(d._measure_box, box)                            # ...the same frequencies
            self.assertEqual(d.search_box((1.26, 0.01)), box)
        finally:
            d.close()
            d.deleteLater()
            window.close()
            window.deleteLater()
            flush_deletes()

    def test_lengths_under_1_nm_in_angstrom(self):
        """0.2125 nm is written 2.125 Å, 2.2 nm stays in nm (user's wish); under 1 µm in nm; other units as they are."""
        self.assertEqual(length_text(0.2125, "nm"), "2.125 Å")
        self.assertEqual(length_text(2.2, "nm"), "2.2 nm")
        self.assertEqual(length_text(0.25, "µm"), "250 nm")
        self.assertEqual(length_text(0.0004, "µm"), "4 Å")
        self.assertEqual(length_text(0.5, "Å"), "0.5 Å")
        self.assertEqual(length_text(0.5, "px"), "0.5 px")

    def test_the_mouse_is_the_arrow_over_the_transforms(self):
        """Measure and Filter: the mouse stays the arrow, its tip on the point (user's wish: no cross)."""
        d = self.dialog
        arrow = QtCore.Qt.CursorShape.ArrowCursor
        for button in (d.btn_measure, d.btn_filter):
            button.setChecked(True)
            for panel in (d.panel_fft, d.panel_filtered_fft):
                self.assertEqual(panel.viewport().cursor().shape(), arrow)

    def test_opens_with_the_default_options(self):
        """Every 2D FFT window opens with the same options, whatever was chosen in an earlier one."""
        def assert_defaults(dialog):
            self.assertEqual({name: dialog.option(name) for name in DEFAULT_OPTIONS}, DEFAULT_OPTIONS)
            self.assertEqual([dialog.combo_norm.currentText(), dialog.combo_filter.currentText(),
                              dialog.combo_window.currentText(), dialog.combo_display.currentText(),
                              dialog.combo_type.currentText(), dialog.combo_k.currentText()],
                             ["Square root", "Pass", "Rectangle", "Modulus", "2D-FFT", "k= 1/wavelength"])
            self.assertEqual(dialog.spin_zoom.value(), 1.0)
            self.assertTrue(dialog.chk_cross.isChecked())
            self.assertFalse(dialog.chk_maximum.isChecked())
            self.assertEqual((dialog.spin_window.value(), dialog.spin_window.isEnabled()), (10, False))

        d = self.dialog
        assert_defaults(d)
        d.set_option("normalization", "log")
        d.set_option("display", "power")
        d.set_option("k", "2pi")
        d.chk_maximum.setChecked(True)
        d.spin_window.setValue(21)
        d.close()
        again = FFTFilterDialog(self.window)
        try:
            assert_defaults(again)
        finally:
            again.close()
            again.deleteLater()

    def test_working_units(self):
        self.assertEqual(length_unit(6.4e-9, "m"), (1e-10, "Å"))
        self.assertEqual(length_unit(500e-9, "m"), (1e-9, "nm"))
        self.assertEqual(length_unit(50e-6, "m"), (1e-6, "µm"))
        self.assertEqual(self.dialog.source.units, ("Å", "Å"))
        self.assertEqual(self.dialog.k_unit(), "1/Å")

    def test_measure_a_spot_in_real_space_units(self):
        d = self.dialog
        d.chk_maximum.setChecked(True)
        d.btn_measure.setChecked(True)
        theta = math.radians(10.0)
        k = 1 / 8.0                                                          # 1/Å: rows of atoms 8 Å apart
        guess = (k * math.cos(theta) + 0.01, k * math.sin(theta) - 0.01)     # clicked near the spot
        statuses = []
        d.status.connect(statuses.append)
        k_text, real_text = d.measure(d.panel_fft, guess)
        _, point = d.measured
        self.assertAlmostEqual(math.hypot(*point), k, delta=0.03 * k)
        self.assertIn("1/Å", k_text)
        period = float(real_text.split("λ = ")[1].split()[0])
        self.assertAlmostEqual(period, 8.0, delta=0.3)
        self.assertIn("hexagonal lattice", real_text)
        self.assertTrue(statuses and "λ =" in statuses[-1])                  # also for the main status bar
        d.set_option("k", "2pi")                                             # another convention: k × 2π
        self.assertIn(f"k = {2 * math.pi * math.hypot(*point):.4g}", d.label_k.text())
        self.assertIn("λ =", d.label_real.text())

    def test_measure_follows_the_mouse_on_the_copy_of_the_transform(self):
        """Measure: a copy of the transform appears bottom right (same zoom); the lines and the k, λ in the status
        bar follow the mouse without clicking; a click fixes the point, another one frees it."""
        d = self.dialog
        canvas = d.panel_filtered_fft
        none = QtCore.Qt.KeyboardModifier.NoModifier
        self.assertFalse(canvas.has_picture())                               # nothing yet bottom right
        d.set_zoom(2.0)
        d.btn_measure.setChecked(True)
        self.assertEqual(d.mode(), "measure")
        self.assertTrue(canvas.has_picture())                                # the copy of the transform
        self.assertIs(d.canvas_transform(), d.transform)
        (x0, x1), _ = canvas.box.viewRange()
        (a0, a1), _ = d.panel_fft.box.viewRange()
        self.assertAlmostEqual(x1 - x0, a1 - a0, delta=0.05 * (a1 - a0))    # with the same zoom
        self.assertAlmostEqual(x1 - x0, d.panel_fft.extent.width() / 2, delta=0.05 * (a1 - a0))
        self.assertFalse(d.panel_filtered.has_picture())
        statuses = []
        d.status.connect(statuses.append)
        canvas.moved.emit(QtCore.QPointF(0.125, 0.0), none)                  # no click: measured at once
        self.assertIn("λ = 8 Å", d.label_real.text())
        for panel in (d.panel_image, d.panel_fft, d.panel_filtered, canvas):
            self.assertEqual(panel.toolTip(), "")                            # no text over the pictures
        vertical, mirror_vertical, horizontal, _ = d._measure_lines
        self.assertTrue(vertical.isVisible())
        self.assertAlmostEqual(vertical.value(), 0.125)
        self.assertAlmostEqual(mirror_vertical.value(), -0.125)              # and through the mirror image
        self.assertAlmostEqual(horizontal.value(), 0.0)
        self.assertEqual(point_marks(canvas), [])                            # no coloured marks: the lines' crossing
        self.assertFalse(d._search_box.isVisible())
        self.assertEqual(d.measured[1], (0.125, 0.0))                        # the point under the mouse
        d.panel_fft.moved.emit(QtCore.QPointF(0.0, 0.25), none)              # the top transform works too
        self.assertAlmostEqual(d._measure_lines[2].value(), 0.25)
        self.assertIn("λ = 4 Å", d.label_real.text())
        self.assertEqual(statuses, [])                                       # (the main window: on a click only)
        canvas.pressed.emit(QtCore.QPointF(0.0, 0.25), QtCore.Qt.MouseButton.LeftButton, none)
        self.assertTrue(d.measure_fixed)
        self.assertTrue(statuses and "λ = 4 Å" in statuses[-1])
        canvas.moved.emit(QtCore.QPointF(0.125, 0.0), none)                  # fixed: the mouse is not followed
        self.assertIn("λ = 4 Å", d.label_real.text())
        canvas.moved.emit(None, none)                                        # leaving keeps the values
        self.assertIn("λ = 4 Å", d.label_real.text())
        canvas.pressed.emit(QtCore.QPointF(0.125, 0.0), QtCore.Qt.MouseButton.LeftButton, none)
        self.assertFalse(d.measure_fixed)
        self.assertIn("λ = 8 Å", d.label_real.text())
        d.chk_maximum.setChecked(True)                                       # the box at once, around the mouse
        self.assertTrue(d._search_box.isVisible())
        canvas.moved.emit(QtCore.QPointF(0.13, 0.005), none)
        self.assertTrue(d._search_box.isVisible())
        self.assertAlmostEqual(vertical.value(), 0.13)                       # the lines stay on the mouse...
        self.assertAlmostEqual(horizontal.value(), 0.005)
        peak = d.measured[1]                                                 # ...the maximum in the box is measured
        self.assertNotAlmostEqual(peak[0], 0.13, places=3)
        self.assertEqual(point_marks(canvas), [])                            # the maximum not marked (user's wish)
        self.assertEqual(outlines(canvas), [d._search_box])                  # (the box searched: the only outline)
        u0, v0, u1, v1 = d.search_box((0.13, 0.005))
        self.assertTrue(u0 <= peak[0] <= u1 and v0 <= peak[1] <= v1)         # inside the box drawn
        pu = d._pixel()[0]
        self.assertAlmostEqual((u1 - u0) / pu, d.search_size()[0])           # the points searched
        self.assertIn("Maximum in the box", d.label_k.text())
        d.spin_window.setValue(30)                                           # another size: at once
        self.assertGreater(d.search_size()[0], 3)
        self.assertAlmostEqual(d._measure_box[2] - d._measure_box[0], d.search_size()[0] * pu)
        d.spin_window.setValue(3)                                            # (at least 3 points)
        self.assertAlmostEqual((d.search_box((0.13, 0.005))[2] - d.search_box((0.13, 0.005))[0]) / pu, 3)
        d.chk_maximum.setChecked(False)                                      # off: the mouse's point again
        self.assertEqual(d.measured[1], (0.13, 0.005))
        self.assertFalse(d._search_box.isVisible())
        d.btn_measure.setChecked(False)                                      # off: the copy and the marks go
        self.assertFalse(canvas.has_picture())
        self.assertFalse(vertical.isVisible())
        self.assertEqual(d.label_k.text(), "")

    def test_filter_create_windows_and_psd(self):
        d = self.dialog
        opened = []
        d.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        self.assertFalse(d.apply_filter())                                    # nothing drawn yet
        self.assertFalse(d.btn_create_filtered.isEnabled())
        theta = math.radians(10.0)
        for j in range(3):                                                   # pass the three spots (and mirrors)
            angle = theta + j * math.pi / 3
            d.add_region({"shape": "circle", "centre": (math.cos(angle) / 8, math.sin(angle) / 8), "radius": 0.03})
        self.assertTrue(d.apply_filter())
        self.assertEqual(d.regions, [])
        self.assertTrue(d.btn_create_filtered.isEnabled())
        original = self.window.processed_data()
        correlation = np.corrcoef(d.filtered_image.ravel(), original.ravel())[0, 1]
        self.assertGreater(correlation, 0.95)                                # the lattice is kept
        d._create("filtered")
        d._create("fft")
        psd_window = d.open_psd()
        psd_window.create_window()
        filtered, state = opened[0]
        self.assertEqual(filtered.name, "graphene (FFT filtered)")
        self.assertAlmostEqual(filtered.x_size, 6.4e-9)
        self.assertIn("2D FFT filter: pass 3 areas", filtered.channels[0].meta["Processing"])
        self.assertEqual(state["colormap"], self.window.colormap_name)
        transform = opened[1][0]
        self.assertEqual([a.unit for a in transform.axes], ["1/Å", "1/Å"])
        self.assertEqual(transform.channels[0].data.shape, (64, 64))
        psd, psd_state = opened[2]
        self.assertIsInstance(psd, SpectrumData)
        self.assertAlmostEqual(psd.x.values[int(np.nanargmax(psd.channels[0].data))], 1 / 8.0, delta=0.02)
        self.assertEqual(psd.channels[0].unit, "Å⁴")
        self.assertGreater(psd.x.values[0], 0.0)                             # k = 0 left out
        self.assertEqual(len(psd.x.values), round(32 * math.sqrt(2)))        # rings out to the corners
        self.assertIn("slope", psd.info["Linear fit"])
        self.assertTrue(psd_state["curve_styles"]["0"]["scale"]["x"]["log"])  # on the scales shown: log-log
        psd_window.close()
        window = ImageWindow(transform)                                      # it opens as an image
        window.deleteLater()
        d.undo_filter()
        self.assertIsNone(d.filtered_image)
        self.assertFalse(d.btn_undo.isEnabled())

    def test_dynamic_pass_and_cut(self):
        """Dynamic pass / cut (user's wish): Filter on at once; the filtered image (bottom left) follows the areas while
        one is dragged, added or removed — the transform (bottom right) staying as it was —; Create Window takes the
        image as shown; a right-click removes the areas to draw again (user's wish), Filter again keeps the filter; Pass /
        Cut: the right-click applies, as before."""
        d = self.dialog
        opened = []
        d.open_dataset.connect(lambda dataset, _state: opened.append(dataset))
        none, left = QtCore.Qt.KeyboardModifier.NoModifier, QtCore.Qt.MouseButton.LeftButton
        right = QtCore.Qt.MouseButton.RightButton
        canvas = d.panel_filtered_fft
        d.set_option("filter", "dynamic_pass")
        self.assertEqual(d.mode(), "filter")                                 # (drawing at once)
        self.assertTrue(d.dynamic_active())
        self.assertFalse(d.panel_filtered.has_picture())                     # (nothing drawn yet)
        self.assertFalse(d.btn_create_filtered.isEnabled())
        theta = math.radians(10.0)
        spots = [(math.cos(theta + j * math.pi / 3) / 8, math.sin(theta + j * math.pi / 3) / 8) for j in range(3)]
        start = QtCore.QPointF(*spots[0])
        canvas.pressed.emit(start, left, none)
        canvas.moved.emit(QtCore.QPointF(spots[0][0] + 0.03, spots[0][1] + 0.03), none)   # dragged...
        self.assertTrue(d._dynamic_timer.isActive())
        d.update_dynamic()                                                   # (the timer's, a moment later)
        self.assertTrue(d.panel_filtered.has_picture())                      # ...the filtered image follows
        self.assertEqual((d.regions, d.filters), ([], []))                   # (nothing kept yet)
        canvas.released.emit(QtCore.QPointF(spots[0][0] + 0.03, spots[0][1] + 0.03), left, none)
        self.assertEqual(len(d.regions), 1)
        d.update_dynamic()

        def filtered(mode, regions):
            return fourier2d.inverse(d.transform, fourier2d.filtered_coefficients(d.transform, [(mode, regions)]))

        np.testing.assert_allclose(d.dynamic_image, filtered("pass", d.regions), atol=1e-12)
        self.assertIs(d.canvas_transform(), d.transform)                     # the transform bottom right as it was
        for spot in spots[1:]:                                               # the other spots: the whole lattice
            d.add_region({"shape": "circle", "centre": spot, "radius": 0.03})
        d.update_dynamic()
        original = self.window.processed_data()
        self.assertGreater(np.corrcoef(d.dynamic_image.ravel(), original.ravel())[0, 1], 0.95)
        d.remove_last_region()                                               # (Backspace)
        d.update_dynamic()
        np.testing.assert_allclose(d.dynamic_image, filtered("pass", d.regions), atol=1e-12)
        passed = d.dynamic_image.copy()
        self.assertTrue(d.btn_create_filtered.isEnabled())
        d._create("filtered")                                                # Create Window: as shown
        np.testing.assert_allclose(opened[-1].channels[0].data, passed)
        self.assertIn("2D FFT filter: pass 2 areas", opened[-1].channels[0].meta["Processing"])
        d._create("filtered_fft")
        self.assertEqual(opened[-1].channels[0].data.shape, (64, 64))
        self.assertIn("pass 2 areas", opened[-1].info["Filter"])
        d.set_option("filter", "dynamic_cut")                                # the same areas removed
        self.assertTrue(d.dynamic_active())
        cut = d.dynamic_image.copy()
        np.testing.assert_allclose(passed + cut, filtered("cut", []), atol=1e-9)  # (pass + cut: the whole image)
        # right-click (user's wish): the areas go and the drawing starts again — nothing applied, Filter still on
        canvas.pressed.emit(start, right, none)
        self.assertEqual((d.mode(), d.regions, d.filters), ("filter", [], []))
        self.assertTrue(d.dynamic_active())
        self.assertIsNone(d.dynamic_image)
        self.assertFalse(d.panel_filtered.has_picture())                     # (no filter applied before: empty)
        self.assertEqual(outlines(canvas), [])
        self.assertFalse(d.btn_create_filtered.isEnabled())
        corner = QtCore.QPointF(spots[0][0] + 0.03, spots[0][1] + 0.03)
        canvas.pressed.emit(start, left, none)                               # a drag...
        canvas.moved.emit(corner, none)
        canvas.pressed.emit(start, right, none)                              # ...dropped by a right-click
        self.assertIsNone(d._drawing)
        self.assertFalse(d._dynamic_timer.isActive())
        canvas.released.emit(corner, left, none)
        self.assertEqual(d.regions, [])                                      # (no area left from it)
        self.assertFalse(d.panel_filtered.has_picture())
        for spot in spots:                                                   # drawn again...
            d.add_region({"shape": "circle", "centre": spot, "radius": 0.03})
        d.update_dynamic()
        cut = d.dynamic_image.copy()
        np.testing.assert_allclose(cut, filtered("cut", d.regions), atol=1e-12)
        d.btn_filter.setChecked(False)                                       # ...Filter again: the filter kept
        self.assertIsNone(d.mode())
        self.assertEqual(([mode for mode, _areas in d.filters], d.regions), (["cut"], []))
        np.testing.assert_allclose(d.filtered_image, cut, atol=1e-12)
        self.assertTrue(d.btn_undo.isEnabled())
        d.btn_filter.setChecked(True)                                        # a next filter: drawn, then dropped —
        d.add_region({"shape": "circle", "centre": spots[1], "radius": 0.03})
        d.update_dynamic()
        self.assertIsNotNone(d.dynamic_image)
        canvas.pressed.emit(start, right, none)
        self.assertEqual((d.mode(), d.regions, len(d.filters)), ("filter", [], 1))
        self.assertIsNone(d.dynamic_image)
        self.assertTrue(d.panel_filtered.has_picture())                      # — the filter kept before, shown alone
        self.assertIs(d.shown_filtered_image(), d.filtered_image)
        d.set_option("filter", "pass")                                       # a static filter again: no live picture,
        self.assertFalse(d.dynamic_active())
        d.add_region({"shape": "circle", "centre": spots[1], "radius": 0.03})
        canvas.pressed.emit(start, right, none)                              # and the right-click applies, as before
        self.assertIsNone(d.mode())
        self.assertEqual(([mode for mode, _areas in d.filters], d.regions), (["cut", "pass"], []))

    def test_drawing_areas_with_the_mouse(self):
        """Filter: the copy of the transform bottom right, guide lines following the mouse through the point and its
        mirror image — no box following it, no mark (user's wish) —, areas dragged on it (shown while dragged and as
        drawn, their outlines only); right-click applies them, the filtered image appears bottom left."""
        d = self.dialog
        canvas = d.panel_filtered_fft
        none = QtCore.Qt.KeyboardModifier.NoModifier
        d.btn_filter.setChecked(True)
        self.assertEqual(d.mode(), "filter")
        self.assertTrue(canvas.has_picture())
        k = 1 / 8.0
        canvas.moved.emit(QtCore.QPointF(k, 0.0), none)                      # the guide lines follow the mouse...
        self.assertEqual((outlines(canvas), point_marks(canvas)), ([], []))  # ...nothing else
        guides = [line.value() for line in d._filter_lines]                 # guide lines through both
        self.assertTrue(all(line.isVisible() for line in d._filter_lines))
        np.testing.assert_allclose(guides, [k, -k, 0.0, 0.0], atol=1e-12)
        self.assertIn("k = 0.125", d.label_k.text())                        # not measuring: k and λ under the mouse,
        self.assertIn("λ = 8 Å", d.label_real.text())                       # in the same fields
        start = QtCore.QPointF(k, 0.0)
        canvas.pressed.emit(start, QtCore.Qt.MouseButton.LeftButton, none)    # the centre of the area
        canvas.moved.emit(QtCore.QPointF(k + 0.03, 0.02), none)               # ...dragged out to a corner
        self.assertEqual(len(d._overlays), 2)                                # the box being drawn, its mirror: outlines
        self.assertEqual(outlines(canvas), d._overlays)                      # (and nothing else)
        np.testing.assert_allclose([line.value() for line in d._filter_lines], [k, -k, 0.0, 0.0], atol=1e-12)
        canvas.released.emit(QtCore.QPointF(k + 0.03, 0.02), QtCore.Qt.MouseButton.LeftButton, none)
        self.assertEqual(d.regions[0]["shape"], "rect")
        np.testing.assert_allclose(d.regions[0]["corners"], (k - 0.03, -0.02, k + 0.03, 0.02))  # centred on the click
        self.assertEqual(len(d._overlays), 2)                                # its outline and its mirror's
        for outline in d._overlays:                                          # (closed outlines: nothing inside)
            xs, ys = outline.getData()
            self.assertEqual((xs[0], ys[0]), (xs[-1], ys[-1]))
        d.set_option("window", "ellipse")                                    # the Window shapes the next areas
        shift = QtCore.Qt.KeyboardModifier.ShiftModifier
        d.panel_fft.pressed.emit(start, QtCore.Qt.MouseButton.LeftButton, shift)
        d.panel_fft.released.emit(QtCore.QPointF(k + 0.05, 0.04), QtCore.Qt.MouseButton.LeftButton,
                                  shift)                                     # (on the top transform too)
        self.assertEqual(d.regions[1]["shape"], "ellipse")
        np.testing.assert_allclose(d.regions[1]["corners"], (k - 0.05, -0.05, k + 0.05, 0.05))  # Shift: a square box
        self.assertEqual(d.regions[0]["shape"], "rect")                      # (the first one stays a box)
        d.remove_last_region()                                               # (Backspace)
        self.assertEqual(len(d.regions), 1)
        d.set_option("k", "2pi")                                             # display ×2π, the area stays put
        np.testing.assert_allclose(d.regions[0]["corners"], (k - 0.03, -0.02, k + 0.03, 0.02))
        canvas.pressed.emit(start, QtCore.Qt.MouseButton.RightButton, none)  # right-click: applied
        self.assertIsNone(d.mode())
        self.assertEqual((len(d.filters), d.regions), (1, []))
        self.assertTrue(d.panel_filtered.has_picture())                      # the filtered image, bottom left
        self.assertIs(d.canvas_transform(), d.filtered_transform)            # its transform, bottom right
        self.assertEqual(d._overlays, [])
        self.assertEqual(outlines(canvas), [])
        d.btn_filter.setChecked(True)                                        # a second filter on top of the first
        self.assertIs(d.canvas_transform(), d.filtered_transform)            # (chosen on the filtered transform)
        theta = math.radians(10.0)
        d.add_region({"shape": "circle", "centre": (math.cos(theta) / 8, math.sin(theta) / 8), "radius": 0.03})
        d.btn_filter.setChecked(False)                                       # Filter again: applied too
        self.assertEqual([mode for mode, _ in d.filters], ["pass", "pass"])
        d.undo_filter()
        self.assertTrue(d.panel_filtered.has_picture())                      # the first filter's image again
        d.undo_filter()                                                      # the last one: the bottom row empties
        self.assertFalse(d.panel_filtered.has_picture())
        self.assertFalse(canvas.has_picture())
        d.btn_filter.setChecked(True)
        d.add_region({"shape": "circle", "centre": (k, 0.0), "radius": 0.02})
        d.set_option("type", "rows")                                         # another type: areas dropped
        self.assertEqual(d.regions, [])
        d.btn_measure.setChecked(True)                                       # Measure turns Filter off
        self.assertEqual(d.mode(), "measure")
        self.assertFalse(d.btn_filter.isChecked())
        self.assertEqual(d.filters, [])

    def test_psd_window(self):
        """The Power Spectral Density window: log-log graph, its numbers, a linear fit between limits, linear
        scales, Create PSD window."""
        rng = np.random.default_rng(5)
        noise = np.fft.ifft2(np.fft.fft2(rng.normal(size=(128, 128))) / np.maximum(
            np.hypot(*np.meshgrid(np.fft.fftfreq(128), np.fft.fftfreq(128))), 1 / 128) ** 1.5).real
        window = ImageWindow(image(1e-11 * noise / noise.std(), "rough"))  # PSD ∝ k^-3
        d = FFTFilterDialog(window)
        psd = d.open_psd()
        try:
            self.assertEqual(psd.fields["points"].text(), str(round(64 * math.sqrt(2))))
            self.assertEqual(psd.labels["x_max"].text(), "X-Max [log(1/Å)]:")
            self.assertEqual(psd.labels["y_min"].text(), "Y-Min [log(Å⁴)]:")
            self.assertAlmostEqual(float(psd.fields["x_min"].text()), math.log10(1 / 128), places=2)  # k = 1/(128 Å)
            self.assertAlmostEqual(psd.slope, -3.0, delta=0.25)               # the power law of the surface
            self.assertEqual(psd.field_slope.text(), f"{psd.slope:.4g}")
            low, high = psd.fit_range
            self.assertEqual(psd.edit_min.text(), f"{low:.4g}")
            psd.edit_min.setText("-0.9")                                    # between limits written
            psd.edit_max.setText("-0.4")
            psd.btn_fit.click()
            self.assertEqual(psd.fit_range, (-0.9, -0.4))
            inside = (psd.log_k >= -0.9) & (psd.log_k <= -0.4)
            self.assertAlmostEqual(psd.slope, np.polyfit(psd.log_k[inside], psd.log_values[inside], 1)[0])
            x, y = psd.fit_line.getData()
            np.testing.assert_allclose(x, [-0.9, -0.4])
            psd.btn_scales.click()                                           # linear scales
            self.assertFalse(psd.logarithmic)
            self.assertEqual(psd.btn_scales.text(), "Logarithmic scales")
            self.assertEqual(psd.labels["x_max"].text(), "X-Max [1/Å]:")
            self.assertAlmostEqual(float(psd.fields["x_max"].text()), psd.k.max(), delta=psd.k.max() * 1e-3)
            opened = []
            psd.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
            psd.btn_create.click()
            self.assertFalse(opened[0][1]["curve_styles"]["0"]["scale"]["y"]["log"])
            self.assertIn("slope", psd.full_info())
            self.assertEqual(psd.comments(), "")
        finally:
            psd.close()
            d.close()
            d.deleteLater()
            window.deleteLater()
            flush_deletes()

    def test_window_on_the_image(self):
        """A window centred on a point clicked on the image (user's wish): the transforms of the image so windowed,
        its circle on the image; the filters on the whole image; the windows created say so."""
        d = self.dialog
        opened = []
        d.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        self.assertEqual(d.combo_point.currentData(), "none")                       # at first: the whole image
        self.assertFalse(d.spin_radius.isEnabled())
        self.assertIsNone(d.point_weights())
        whole = d.transform
        size = 64 * d.source.step[1]                                                # (6.4 nm: in Å)
        self.assertEqual(d.source.units[0], "Å")
        d._image_pressed(QtCore.QPointF(1.0, 1.0), QtCore.Qt.MouseButton.LeftButton, None)  # (no window: nothing)
        self.assertEqual(d.point_centre, (size / 2, size / 2))                      # the image's centre
        d.combo_point.setCurrentIndex(d.combo_point.findData("hann1"))
        d.spin_radius.setValue(20.0)
        d._point_window_changed()                                                   # (a moment after: the timer)
        self.assertTrue(d.spin_radius.isEnabled())
        self.assertIsNot(d.transform, whole)
        self.assertEqual(len(d._point_marks), 3)                                    # its circle and centre
        d._image_pressed(QtCore.QPointF(20.0, 40.0), QtCore.Qt.MouseButton.LeftButton, None)
        self.assertEqual(d.point_centre, (20.0, 40.0))
        d.set_point_centre(-5.0, 999.0)                                             # kept on the image
        self.assertEqual(d.point_centre, (0.0, size))
        d.set_point_centre(size / 2, size / 2)
        weights = d.point_weights()
        expected = fourier2d.forward(self.window.processed_data(), d.source.step, weights=weights)
        np.testing.assert_allclose(d.transform.coefficients, expected.coefficients)
        theta = math.radians(10.0)
        for j in range(3):                                                         # the lattice's spots
            angle = theta + j * math.pi / 3
            d.add_region({"shape": "circle", "centre": (math.cos(angle) / 8, math.sin(angle) / 8), "radius": 0.03})
        self.assertTrue(d.apply_filter())
        original = self.window.processed_data()
        self.assertGreater(np.corrcoef(d.filtered_image.ravel(), original.ravel())[0, 1], 0.95)  # the whole image
        d._create("fft")
        self.assertIn("Hann 1, radius 20 Å, centred at (32, 32) Å", opened[-1].info["Window on the image"])
        self.assertIn("Window on the image", d.psd_dataset().info)
        d.combo_point.setCurrentIndex(d.combo_point.findData("none"))
        d._point_window_changed()
        self.assertEqual(d._point_marks, [])
        np.testing.assert_allclose(d.transform.coefficients, whole.coefficients)

    def test_options_zoom_and_types(self):
        d = self.dialog
        d.set_zoom(4.0)
        (x0, x1), _ = d.panel_fft.box.viewRange()
        whole = d.panel_fft.extent
        self.assertAlmostEqual(x1 - x0, whole.width() / 4, delta=whole.width() * 0.02)
        for display in fourier2d.FFT_DISPLAYS:
            for norm in fourier2d.FFT_NORMALIZATIONS:
                d.set_option("display", display)
                d.set_option("normalization", norm)
                self.assertTrue(np.isfinite(d.displayed(d.transform)).all())
        for kind in fourier2d.FFT_TYPES:
            d.set_option("type", kind)
            self.assertEqual(d.transform.fft_type, kind)
            d._create("fft")
        before = d.transform
        d.set_option("window", "blackman_harris")                            # the areas of the filter only
        self.assertIs(d.transform, before)                                   # the transform: the image as it is
        self.assertEqual(d.transform.window, "rectangle")
        d.set_option("type", "2d")
        area = d._click_region((0.1, 0.1))
        self.assertEqual((area["shape"], area["window"]), ("ellipse", "blackman_harris"))  # (only Rectangle: a box)
        d.set_option("window", "rectangle")
        self.assertEqual(d._click_region((0.1, 0.1))["shape"], "rect")
        d.set_option("type", "rows")                                         # 1D: bands, the weight along k
        d.set_option("window", "hann2")
        self.assertEqual((d._click_region((0.1, 0.1))["shape"], d._click_region((0.1, 0.1))["window"]),
                         ("rect", "hann2"))


def wait_follow(ms: int = 400) -> None:
    """Let Follow the image window act (its transform is made again a moment after the image changed)."""
    deadline = QtCore.QDeadlineTimer(ms)
    while not deadline.hasExpired():
        APP.processEvents()
        QtCore.QThread.msleep(10)


def small_grid(rows: int = 16, cols: int = 20, points: int = 5):
    """A grid of 1 nm pixels whose map at sweep index k is k + a pattern (each map different)."""
    from yispm.core.data import GridData

    pattern = np.sin(np.arange(cols) / 2.0)[None, :] * np.cos(np.arange(rows) / 3.0)[:, None]
    cube = np.stack([pattern + k for k in range(points)], axis=2)
    return GridData(name="grid", source_path=Path("grid"), source_format="test",
                    channels=[Channel(name="dIdV", unit="S", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=np.linspace(-1.0, 1.0, points)),
                    x_size=cols * 1e-9, y_size=rows * 1e-9), cube


class FFTFollowTests(unittest.TestCase):
    """Follow the image window (user's wish): the 2D FFT keeps in step with its image window — picture, cursor, zoom —
    and opens beside it."""

    def setUp(self):
        self.window = ImageWindow(image(ramp() + lattice(ROWS, COLS, angle=10.0), "ramp"))  # (tilted atoms)
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()
        self.dialog = FFTFilterDialog(self.window)
        self.dialog.show()
        APP.processEvents()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        if self.window is not None:
            self.window.close()
            self.window.deleteLater()
        flush_deletes()

    def test_the_transform_follows_the_processing(self):
        d, w = self.dialog, self.window
        self.assertTrue(d.chk_follow.isChecked() and d.following())             # on when it opens
        before = d.source.data.copy()
        w.apply_step("plane")
        wait_follow()
        self.assertFalse(np.allclose(before, d.source.data, rtol=0, atol=1e-14))  # the tilt is gone...
        np.testing.assert_allclose(d.source.data, w.processed_data(), rtol=0, atol=1e-18)  # ...as in the window
        expected = fourier2d.forward(w.processed_data(), d.source.step, "rectangle", "2d")
        np.testing.assert_allclose(d.transform.coefficients, expected.coefficients)
        d.chk_follow.setChecked(False)                                           # unticked: the image as it was
        levelled = d.source.data.copy()
        w.undo_step()
        wait_follow()
        np.testing.assert_array_equal(d.source.data, levelled)
        self.assertFalse(np.allclose(d.source.data, w.processed_data(), rtol=0, atol=1e-14))
        d.chk_follow.setChecked(True)                                            # ticked again: as it is now
        np.testing.assert_allclose(d.source.data, w.processed_data(), rtol=0, atol=1e-18)

    def test_filters_and_measurement_stay_on_the_new_image(self):
        d, w = self.dialog, self.window
        d.add_region(d._click_region((0.1, 0.1)))
        self.assertTrue(d.apply_filter())
        filters = list(d.filters)
        w.apply_step("plane")
        wait_follow()
        self.assertEqual(d.filters, filters)                                     # the same frequencies, kept...
        whole = fourier2d.forward(w.processed_data(), d.source.step, "rectangle", "2d")
        again = fourier2d.inverse(whole, fourier2d.filtered_coefficients(whole, filters))
        np.testing.assert_allclose(d.filtered_image, again, rtol=0, atol=1e-18)  # ...applied to the new image
        self.assertTrue(d.panel_filtered.has_picture())

    def test_the_cursor_is_kept_in_step(self):
        d, w = self.dialog, self.window
        x, y = at(15, 10)                                                         # pixel (row 10, column 15)
        w.plot.hovered.emit((x, y, 10, 15, 0.0))
        rect = d._image_rect()
        cursor = d._cursors[d.panel_image].shown()
        self.assertAlmostEqual(cursor[0], (15.5 / COLS) * rect.width())
        self.assertAlmostEqual(cursor[1], (1 - 10.5 / ROWS) * rect.height())
        self.assertIsNone(d._map_cursor.shown())                                 # (not on the map the mouse is on)
        w.plot.hovered.emit(None)                                                # left the map: no cross
        self.assertIsNone(d._cursors[d.panel_image].shown())
        d.panel_image.moved.emit(QtCore.QPointF(rect.width() / 4, rect.height() / 2), None)  # over the image here
        mx, my = d._map_cursor.shown()
        x0, y0, width, height = w.plot.extent
        self.assertAlmostEqual(mx, x0 + width / 4)
        self.assertAlmostEqual(my, y0 + height / 2)
        self.assertIsNone(d._cursors[d.panel_filtered].shown())                  # (no filtered image yet)
        d.add_region(d._click_region((0.1, 0.1)))
        d.apply_filter()
        d.panel_image.moved.emit(QtCore.QPointF(rect.width() / 4, rect.height() / 2), None)
        self.assertEqual(d._cursors[d.panel_filtered].shown(), (rect.width() / 4, rect.height() / 2))
        d.chk_follow.setChecked(False)                                           # not following: not on the map
        d.panel_image.moved.emit(QtCore.QPointF(rect.width() / 3, rect.height() / 3), None)
        self.assertIsNone(d._map_cursor.shown())

    def test_the_zoom_is_kept_in_step(self):
        d, w = self.dialog, self.window
        whole = d._image_rect()
        x0, y0, width, height = w.plot.extent
        w.plot.plot.vb.setRange(QtCore.QRectF(x0, y0, width / 2, height / 2), padding=0)  # its bottom-left quarter
        w.plot.plot.vb.sigRangeChangedManually.emit([True, True])                # (zoomed as by the mouse: kept)
        wait_follow(100)
        left, right, top, bottom = w.plot.view_fractions()
        part = QtCore.QRectF(left * whole.width(), (1 - bottom) * whole.height(), (right - left) * whole.width(),
                             (bottom - top) * whole.height())                    # the part its window shows
        (px0, px1), (py0, py1) = d.panel_image.box.viewRange()
        tolerance = whole.width() * 0.02
        self.assertAlmostEqual((px0 + px1) / 2, part.center().x(), delta=tolerance)  # centred on it...
        self.assertAlmostEqual((py0 + py1) / 2, part.center().y(), delta=tolerance)
        self.assertTrue(px0 <= part.left() + tolerance and px1 >= part.right() - tolerance)  # ...showing all of it
        self.assertTrue(py0 <= part.top() + tolerance and py1 >= part.bottom() - tolerance)
        self.assertLess(px1 - px0, whole.width() * 0.75)                         # zoomed in, as the window
        d.chk_follow.setChecked(False)                                           # not following: the whole image
        (px0, px1), _ = d.panel_image.box.viewRange()
        self.assertGreaterEqual(px1 - px0, whole.width() * 0.99)

    def test_a_closed_image_window_leaves_the_image_as_it_is(self):
        d = self.dialog
        data = d.source.data.copy()
        self.window.close()
        self.window.deleteLater()
        flush_deletes()
        self.window = None
        APP.processEvents()
        self.assertFalse(d.chk_follow.isEnabled())
        self.assertFalse(d.following())
        d.follow_now()                                                           # nothing to follow: no error
        np.testing.assert_array_equal(d.source.data, data)
        d.add_region(d._click_region((0.1, 0.1)))
        self.assertTrue(d.apply_filter())                                        # still usable

    def test_the_map_of_a_grid_follows_its_slider(self):
        from yispm.gui.data_windows import create_data_window

        grid, cube = small_grid()
        window = create_data_window(grid)
        window.resize(700, 600)
        window.show()
        APP.processEvents()
        d = FFTFilterDialog(window)
        try:
            index = window.slider.value()
            np.testing.assert_allclose(d.source.data, cube[:, :, index])          # the map shown
            self.assertEqual(d.source.units, ("nm", "nm"))
            self.assertIn("at", d.windowTitle())                                  # "grid (dIdV at -1 V)"
            window.slider.setValue(4)
            wait_follow()
            np.testing.assert_allclose(d.source.data, cube[:, :, 4])              # the next map
            self.assertIn("1 V", d.windowTitle())
        finally:
            d.close()
            d.deleteLater()
            window.close()
            window.deleteLater()
            flush_deletes()

    def test_opened_beside_its_image_window(self):
        from yispm.gui.fft_window import beside

        screen = QtCore.QRect(0, 0, 1920, 1080)
        size = QtCore.QSize(800, 600)
        self.assertEqual(beside(QtCore.QRect(100, 50, 600, 500), size, screen), QtCore.QPoint(708, 50))  # right
        self.assertEqual(beside(QtCore.QRect(1300, 50, 600, 500), size, screen), QtCore.QPoint(492, 50))  # left
        self.assertEqual(beside(QtCore.QRect(500, 700, 900, 500), size, screen), QtCore.QPoint(1120, 480))  # no room
        self.assertEqual(beside(QtCore.QRect(100, 900, 600, 100), size, screen).y(), 480)  # kept on the screen


class MainWindowFFTTests(unittest.TestCase):
    def test_grid_windows_have_the_2d_fft(self):
        """2D FFT of the map of a grid at the sweep value shown (user's wish), opened beside it."""
        main = main_module.MainWindow()
        main.resize(1300, 900)
        main.show()
        APP.processEvents()
        try:
            grid, cube = small_grid()
            main.add_data_window(grid)
            APP.processEvents()
            self.assertTrue(main.process_actions["fft2d"].isEnabled())
            dialog = main.fft_dialog()
            self.assertIsInstance(dialog, FFTFilterDialog)
            np.testing.assert_allclose(dialog.source.data, cube[:, :, main.active_data_window().slider.value()])
            frame = main.active_data_window().parentWidget()
            left = frame.mapToGlobal(QtCore.QPoint(0, 0)).x()
            self.assertTrue(dialog.frameGeometry().left() >= left + frame.width()
                            or dialog.frameGeometry().right() <= left
                            or dialog.frameGeometry().right() >= dialog.screen().availableGeometry().right() - 1)
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            flush_deletes()

    def test_fft_button_opens_the_window(self):
        main = main_module.MainWindow()
        main.resize(1300, 900)
        main.show()
        APP.processEvents()
        try:
            main.add_data_window(image(lattice(), "graphene"))
            APP.processEvents()
            action = main.process_actions["fft2d"]
            self.assertFalse(action.icon().isNull())
            self.assertTrue(action.isEnabled())
            dialog = main.fft_dialog()
            self.assertIsInstance(dialog, FFTFilterDialog)
            before = len(main.data_windows())
            dialog._create("fft")
            APP.processEvents()
            self.assertEqual(len(main.data_windows()), before + 1)
            self.assertEqual(main.data_windows()[-1].widget().dataset.name, "graphene (FFT)")
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            flush_deletes()


if __name__ == "__main__":
    unittest.main()
