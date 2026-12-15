# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Snap lattice (user's wish): the lattice of the Bragg peaks chosen in the 2D FFT window — the computation
(yispm.processing.fft_lattice) and the window: the peaks marked with their periods, the lattice over the image, the
window created with it, Process ▸ Lattice on it."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui.data_windows import ImageWindow, image_extent  # noqa: E402
from yispm.gui.fft_window import PEAK_COLOURS, FFTFilterDialog, lattice_in_frame  # noqa: E402
from yispm.gui.lattice import LatticeDialog, LatticeSettings  # noqa: E402
from yispm.processing import fft_lattice, fourier2d  # noqa: E402

A_HEX = 0.83  # nm (the window works in Å for images under 20 nm wide: 8.3 Å)


def atoms(shape, step, v1, v2, origin, sigma=None, noise=0.05, seed=0) -> np.ndarray:
    """Gaussian atoms (height 1) on the lattice v1, v2 through ``origin`` (positions from the image's bottom-left
    corner, in the unit of the pixel size ``step`` = (along Y, along X)); first row on top."""
    rows, cols = shape
    dy, dx = step
    v1, v2 = np.asarray(v1, dtype=float), np.asarray(v2, dtype=float)
    sigma = 0.12 * min(np.hypot(*v1), np.hypot(*v2)) if sigma is None else sigma
    x, y = np.meshgrid((np.arange(cols) + 0.5) * dx, (rows - np.arange(rows) - 0.5) * dy)
    matrix = np.column_stack([v1, v2])
    fractions = np.linalg.solve(matrix, np.stack([x.ravel() - origin[0], y.ravel() - origin[1]]))
    offset = (matrix @ (fractions - np.round(fractions))).reshape(2, rows, cols)
    z = np.exp(-(offset[0] ** 2 + offset[1] ** 2) / (2 * sigma ** 2))
    return z + noise * np.random.default_rng(seed).standard_normal(z.shape)


def hexagonal(a: float = A_HEX, degrees: float = 12.0) -> tuple[np.ndarray, np.ndarray]:
    turn = math.radians(degrees)
    return (a * np.array([math.cos(turn), math.sin(turn)]),
            a * np.array([math.cos(turn + math.pi / 3), math.sin(turn + math.pi / 3)]))


def reciprocal(v1, v2) -> np.ndarray:
    """G₁, G₂ (rows) of the lattice v1, v2: aᵢ·Gⱼ = δᵢⱼ."""
    return np.linalg.inv(np.array([v1, v2], dtype=float)).T


def off_site(point, v1, v2, origin) -> float:
    """How far ``point`` is from the nearest site of the lattice v1, v2 through ``origin``."""
    matrix = np.column_stack([v1, v2])
    fractions = np.linalg.solve(matrix, np.asarray(point, dtype=float) - origin)
    return float(np.hypot(*(matrix @ (fractions - np.round(fractions)))))


def same_lattice(measured, true, tolerance: float) -> bool:
    """The measured vectors make the lattice of the true ones: each true vector a whole combination of them."""
    m = np.column_stack(measured)
    for vector in true:
        fractions = np.linalg.solve(m, vector)
        if np.any(np.abs(fractions - np.round(fractions)) > tolerance):
            return False
    return abs(abs(np.linalg.det(m)) - abs(np.linalg.det(np.column_stack(true)))) <= tolerance * abs(
        np.linalg.det(np.column_stack(true)))


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


# -------------------------------------------------------------------------------------------------- the computation
class SnapComputationTests(unittest.TestCase):
    STEP = (0.05, 0.05)  # nm
    ORIGIN = np.array([6.13, 5.71])

    def snap(self, v1, v2, shape=(256, 256), extra=(), centre_shift=(0.6, -0.4), **options):
        """The lattice of the Bragg peaks G₁, G₂, G₂ − G₁ (and ``extra`` peaks) of a lattice of atoms, each area drawn
        a little off its peak (``centre_shift`` transform pixels)."""
        z = atoms(shape, self.STEP, v1, v2, self.ORIGIN)
        transform = fourier2d.forward(z, self.STEP)
        g = reciprocal(v1, v2)
        du = 1 / (transform.coefficients.shape[1] * self.STEP[1])
        regions = [{"shape": "circle", "centre": (float(p[0]) + centre_shift[0] * du,
                                                  float(p[1]) + centre_shift[1] * du), "radius": 3 * du}
                   for p in (g[0], g[1], g[1] - g[0], *extra)]
        rows, cols = shape
        near = (cols * self.STEP[1] / 2, rows * self.STEP[0] / 2)
        return fft_lattice.snap_lattice(transform, z, self.STEP, regions, near, **options), z

    def test_hexagonal_lattice_its_constant_rotation_and_a_site_on_an_atom(self):
        v1, v2 = hexagonal()
        result, _ = self.snap(v1, v2)
        self.assertEqual(result.kind, "hexagonal")
        self.assertAlmostEqual(result.a, A_HEX, delta=1e-3 * A_HEX)
        self.assertAlmostEqual(result.rotation, 12.0, delta=0.05)
        self.assertEqual(result.gamma, 60.0)
        self.assertLess(off_site(result.centre, v1, v2, self.ORIGIN), 0.01 * A_HEX)   # on an atom
        self.assertLess(math.dist(result.centre, (6.4, 6.4)), A_HEX)                # the one nearest the centre
        self.assertEqual(result.waves, 3)
        self.assertTrue(same_lattice(result.vectors, (v1, v2), 0.01))
        self.assertIsNone(result.more_symmetric())

    def test_square_rectangular_and_oblique(self):
        turn = math.radians(12)
        square = (0.5 * np.array([math.cos(turn), math.sin(turn)]), 0.5 * np.array([-math.sin(turn), math.cos(turn)]))
        result, _ = self.snap(*square)
        self.assertEqual((result.kind, round(result.a, 3), round(result.rotation, 1)), ("square", 0.5, 12.0))
        result, _ = self.snap(np.array([0.5, 0.0]), np.array([0.0, 0.8]))
        self.assertEqual((result.kind, round(result.a, 3), round(result.b, 3)), ("rectangular", 0.5, 0.8))
        oblique = (np.array([0.6, 0.05]), np.array([0.21, 0.83]))
        result, _ = self.snap(*oblique)
        self.assertEqual(result.kind, "oblique")                                      # kept as measured
        self.assertTrue(same_lattice(result.vectors, oblique, 0.01))
        settings = LatticeSettings(kind="oblique", a=result.a, b=result.b, gamma=result.gamma, rotation=result.rotation)
        self.assertTrue(same_lattice(settings.vectors_xy(), oblique, 0.01))           # as Process ▸ Lattice draws it

    def test_ideal_kind_only_where_it_fits_the_whole_image(self):
        """A hexagonal lattice sheared by 3 %: on a small image the ideal hexagonal lattice stays on the atoms (taken);
        on a large one it would be off by a third of a period at the corners — the lattice kept as measured."""
        shear = np.array([[1.0, 0.03], [0.0, 1.0]])
        v1, v2 = shear @ np.array([A_HEX, 0.0]), shear @ np.array([A_HEX / 2, A_HEX * math.sqrt(3) / 2])
        small, _ = self.snap(v1, v2, shape=(96, 96))
        self.assertEqual(small.kind, "hexagonal")
        large, _ = self.snap(v1, v2, shape=(512, 512))
        self.assertEqual(large.kind, "oblique")
        self.assertTrue(same_lattice(large.vectors, (v1, v2), 0.01))
        self.assertGreater(large.misfits["hexagonal"], fft_lattice.SNAP_TOLERANCE)
        self.assertIsNotNone(large.more_symmetric())                                   # said: close to an ideal kind
        stretched = (np.array([1.03 * A_HEX, 0.0]), np.array([1.03 * A_HEX / 2, A_HEX * math.sqrt(3) / 2]))
        result, _ = self.snap(*stretched, shape=(512, 512))                           # stretched along a row of atoms:
        self.assertEqual(result.kind, "centred_rectangular")                           # exactly centred rectangular
        settings = LatticeSettings(kind=result.kind, a=result.a, b=result.b, rotation=result.rotation)
        v, w = settings.vectors_xy()
        self.assertTrue(same_lattice(((v - w) / 2, (v + w) / 2), stretched, 0.01))     # (its sites: corners, centre)
        self.assertEqual(result.more_symmetric()[0], "hexagonal")

    def test_a_stray_peak_left_out_a_mirror_image_one_wave(self):
        v1, v2 = hexagonal(degrees=0.0)
        g = reciprocal(v1, v2)
        result, _ = self.snap(v1, v2, extra=(-g[0], 0.5 * g[0] + 0.3 * g[1]))         # (the stray one: shorter)
        self.assertEqual(result.kind, "hexagonal")
        self.assertAlmostEqual(result.a, A_HEX, delta=2e-3 * A_HEX)
        self.assertIsNone(result.indices[4])                                           # not of the lattice
        self.assertEqual(sum(i is not None for i in result.indices), 4)
        self.assertEqual(result.waves, 3)                                              # (−G₁: the wave of G₁)

    def test_no_lattice(self):
        v1, v2 = hexagonal()
        z = atoms((128, 128), self.STEP, v1, v2, self.ORIGIN)
        transform = fourier2d.forward(z, self.STEP)
        g = reciprocal(v1, v2)
        du = 1 / (transform.coefficients.shape[1] * self.STEP[1])
        along = [{"shape": "circle", "centre": tuple(float(c) for c in p), "radius": 3 * du} for p in (g[0], -g[0])]
        with self.assertRaisesRegex(ValueError, "one direction"):
            fft_lattice.snap_lattice(transform, z, self.STEP, along, (3.2, 3.2))
        with self.assertRaisesRegex(ValueError, "no Bragg peak"):
            flat = np.zeros((128, 128))
            fft_lattice.snap_lattice(fourier2d.forward(flat, self.STEP), flat, self.STEP, along, (3.2, 3.2))
        rows = fourier2d.forward(z, self.STEP, fft_type="rows")
        with self.assertRaisesRegex(ValueError, "2D-FFT"):
            fft_lattice.snap_lattice(rows, z, self.STEP, along, (3.2, 3.2))

    def test_peak_in_an_area_not_k0(self):
        v1, v2 = hexagonal()
        sloped = atoms((128, 128), self.STEP, v1, v2, self.ORIGIN) + 5.0 * np.linspace(0, 1, 128)[None, :]
        transform = fourier2d.forward(sloped, self.STEP)
        du = 1 / (transform.coefficients.shape[1] * self.STEP[1])
        found = fft_lattice.peak_in_region(transform, {"shape": "circle", "centre": (0.0, 0.0), "radius": 2.5 * du})
        self.assertTrue(found is None or math.hypot(*found) >= du)                     # k = 0 is no peak
        transform = fourier2d.forward(atoms((128, 128), self.STEP, v1, v2, self.ORIGIN), self.STEP)
        g = reciprocal(v1, v2)[0]
        found = fft_lattice.peak_in_region(transform, {"shape": "rect", "window": "rectangle", "corners":
                                                       (g[0] - 3 * du, g[1] - 3 * du, g[0] + 3 * du, g[1] + 3 * du)})
        self.assertLess(math.dist(found, g), du)

    def test_window_on_the_image(self):
        """The transform of a part of the image (its window's weights): the peaks as found, the site near its centre."""
        v1, v2 = hexagonal()
        shape = (256, 256)
        z = atoms(shape, self.STEP, v1, v2, self.ORIGIN)
        centre = (4.0, 8.0)
        weights = fourier2d.point_window(shape, self.STEP, centre, 3.0, "hann1")
        transform = fourier2d.forward(z, self.STEP, weights=weights)
        g = reciprocal(v1, v2)
        du = 1 / (transform.coefficients.shape[1] * self.STEP[1])
        regions = [{"shape": "circle", "centre": tuple(float(c) for c in p), "radius": 3 * du} for p in (g[0], g[1])]
        result = fft_lattice.snap_lattice(transform, z, self.STEP, regions, centre, weights=weights, refine=False)
        self.assertEqual(result.kind, "hexagonal")
        self.assertAlmostEqual(result.a, A_HEX, delta=0.01 * A_HEX)
        self.assertLess(off_site(result.centre, v1, v2, self.ORIGIN), 0.03 * A_HEX)
        self.assertLess(math.dist(result.centre, centre), A_HEX)

    def test_same_waves(self):
        """The waves of the peaks (their colours): a peak and its mirror image, or the same peak again (within 1.5
        pixels of the transform), one wave; numbered in the order they first come."""
        transform = fourier2d.forward(np.zeros((64, 64)), self.STEP)
        du = 1 / (transform.coefficients.shape[1] * self.STEP[1])
        p, q = (5 * du, 2 * du), (-du, 6 * du)
        peaks = [p, q, (-p[0] + 0.5 * du, -p[1]), None, (p[0], p[1] + 3 * du), q]
        self.assertEqual(fft_lattice.same_waves(transform, peaks), [0, 1, 0, None, 2, 1])
        self.assertEqual(fft_lattice.same_waves(transform, []), [])

    def test_region_weights_unchanged(self):
        """region_weights (the filters) built from region_points: the areas and their mirror images, the largest."""
        transform = fourier2d.forward(np.random.default_rng(3).standard_normal((40, 60)), (0.1, 0.1))
        regions = [{"shape": "ellipse", "corners": (0.5, 0.4, 1.5, 1.2), "window": "hann1"},
                   {"shape": "circle", "centre": (-1.0, 0.6), "radius": 0.4},
                   {"shape": "rect", "corners": (0.9, 0.2, 2.0, 0.9), "window": "rectangle"}]
        weights = fourier2d.region_weights(transform, regions)
        expected = np.zeros(transform.coefficients.shape)
        for region in regions:
            for area in (region, fourier2d.mirrored_region(transform, region)):
                rows, cols, weight = fourier2d.region_points(transform, area)
                if weight.size:
                    expected[rows, cols] = np.maximum(expected[rows, cols], weight)
        np.testing.assert_array_equal(weights, expected)
        self.assertGreater(weights.sum(), 0)


# ------------------------------------------------------------------------------------------------------- the window
def image(z: np.ndarray, pixel: float = 0.05e-9, origin=(0.0, 0.0), name: str = "lattice") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * pixel, y_size=rows * pixel,
                     origin=origin, channels=[Channel(name="Z", unit="m", data=1e-11 * z, direction="forward")])


class SnapWindowTests(unittest.TestCase):
    """The 2D FFT window's Snap lattice: a 10 nm image (lengths in Å there, metres in the image windows)."""

    ORIGIN_NM = np.array([5.13, 4.71])

    def setUp(self):
        self.v1, self.v2 = hexagonal()                                                 # nm
        self.z = atoms((200, 200), (0.05, 0.05), self.v1, self.v2, self.ORIGIN_NM)
        self.windows = []
        self.window = self.image_window(image(self.z))
        self.dialog = self.fft(self.window)

    def tearDown(self):
        for widget in self.windows:
            widget.close()
            widget.deleteLater()
        flush_deletes()

    def image_window(self, dataset: ImageData) -> ImageWindow:
        window = ImageWindow(dataset)
        window.resize(560, 520)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def fft(self, window) -> FFTFilterDialog:
        dialog = FFTFilterDialog(window)
        dialog.show()
        APP.processEvents()
        self.windows.insert(0, dialog)
        return dialog

    def choose(self, dialog: FFTFilterDialog, peaks=None) -> None:
        """Snap lattice, Filter on, an area around each peak (default: G₁, G₂ — 1/Å)."""
        dialog.set_option("filter", "snap")
        dialog.btn_filter.setChecked(True)
        g = reciprocal(self.v1, self.v2) / 10.0                                        # 1/nm → 1/Å
        for p in (peaks if peaks is not None else (g[0], g[1])):
            dialog.add_region({"shape": "circle", "centre": (float(p[0]) * 1.01, float(p[1]) * 0.99), "radius": 0.012})

    def texts(self, panel) -> list[str]:
        """The texts written on a picture (its items: not in addedItems — added without bounds)."""
        return [item.textItem.toPlainText() for item in panel.box.childGroup.childItems()
                if isinstance(item, pg.TextItem)]

    def test_lattice_made_drawn_and_its_window(self):
        d = self.dialog
        self.choose(d)
        marked = self.texts(d.panel_filtered_fft)                                      # while choosing: their periods
        self.assertEqual(len(marked), 2)
        self.assertTrue(all(t.startswith("λ = 7.") and t.endswith("Å") for t in marked))
        self.assertTrue(d.apply_filter())                                              # (a right-click)
        APP.processEvents()
        self.assertFalse(d.btn_filter.isChecked())
        self.assertEqual(d.lattice.kind, "hexagonal")
        self.assertAlmostEqual(d.lattice.a, 8.3, delta=0.01)                           # Å
        self.assertAlmostEqual(d.lattice.rotation, 12.0, delta=0.05)
        self.assertTrue(d.lattice.whole)                                               # (a few hundred sites)
        self.assertLess(off_site((d.lattice.x / 10, d.lattice.y / 10), self.v1, self.v2, self.ORIGIN_NM), 0.01)
        periods = [float(t.split()[2]) for t in self.texts(d.panel_fft)]              # "λ = 7.188 Å"
        np.testing.assert_allclose(periods, [8.3 * math.sqrt(3) / 2] * 2, atol=0.003)  # refined: a√3/2 (rows)
        self.assertTrue(d.panel_filtered.has_picture())                                # the image as it is, under it
        np.testing.assert_array_equal(d.panel_filtered._shown[0], d.source.data[::-1])
        self.assertTrue(d._lattice_overlay.isVisible())
        d.grab()                                                                       # (drawn)
        self.assertTrue(d.btn_create_filtered.isEnabled())
        self.assertFalse(d.btn_create_filtered_fft.isEnabled())                        # (no filtered image)
        self.assertTrue(d.btn_undo.isEnabled())
        self.assertIn("Hexagonal (triangular), a = 8.3", d.lattice_text())

        emitted = []
        d.open_dataset.connect(lambda dataset, state: emitted.append((dataset, state)))
        d.btn_create_filtered.click()
        dataset, state = emitted[0]
        self.assertEqual(dataset.name, "lattice (FFT lattice)")
        np.testing.assert_array_equal(dataset.channels[0].data, d.source.dataset.channels[0].data)  # not filtered
        self.assertIn("Lattice (2D FFT, Snap lattice)", dataset.info)
        created = self.image_window(dataset)
        created.apply_view_state(state)
        APP.processEvents()
        self.assertEqual(len(created.plot.lattices.items), 1)
        s = created.plot.lattices.items[0].settings
        self.assertEqual(s.kind, "hexagonal")
        self.assertAlmostEqual(s.a, 8.3e-10, delta=1e-12)                              # metres, as the map
        self.assertAlmostEqual(s.rotation, 12.0, delta=0.05)
        self.assertLess(off_site((s.x * 1e9, s.y * 1e9), self.v1, self.v2, self.ORIGIN_NM), 0.01)  # on an atom
        lattice = LatticeDialog(created.plot, None)                                    # Process ▸ Lattice: it
        self.windows.insert(0, lattice)
        self.assertEqual(lattice.combo_kind.currentData(), "hexagonal")
        self.assertAlmostEqual(lattice.spin_a.value(), 0.83, delta=0.001)              # nm
        lattice.nudge(3, 0)                                                            # moved: its constants kept
        self.assertAlmostEqual(s.a, 8.3e-10, delta=1e-12)
        self.assertAlmostEqual(s.rotation, 12.0, delta=0.05)

    def test_offset_frame_and_lattice_in_frame(self):
        """An image recalibrated with an offset: the lattice of the window created on the same atoms (its axes)."""
        origin = (2e-9, -1e-9)
        window = self.image_window(image(self.z, origin=origin))
        d = self.fft(window)
        self.choose(d)
        self.assertTrue(d.apply_filter())
        dataset, state = d.lattice_window()
        self.assertEqual(state["map"]["lattices"]["frame"], list(image_extent(dataset, self.z.shape)))
        created = self.image_window(dataset)
        created.apply_view_state(state)
        s = created.plot.lattices.items[0].settings
        self.assertEqual(tuple(created.plot.extent), tuple(state["map"]["lattices"]["frame"]))
        atom = (np.array([s.x, s.y]) - origin) * 1e9                                   # from the image's corner, nm
        self.assertLess(off_site(atom, self.v1, self.v2, self.ORIGIN_NM), 0.01)
        # a picture of other scales along X and Y (or mirrored): an oblique lattice of the vectors so mapped
        hexagon = LatticeSettings(kind="hexagonal", a=1.0, rotation=0.0, x=1.0, y=1.0)
        mapped = lattice_in_frame(hexagon, QtCore.QRectF(0, 0, 10, 10), (5.0, 5.0, 20.0, -10.0))
        self.assertEqual(mapped.kind, "oblique")
        v, w = mapped.vectors_xy()
        self.assertTrue(same_lattice((v, w), (np.array([2.0, 0.0]), np.array([1.0, -math.sqrt(3) / 2])), 1e-9))
        self.assertEqual((mapped.x, mapped.y), (7.0, 4.0))

    def test_each_peak_its_colour_and_its_rows_on_the_lattice(self):
        """Each wave chosen in a colour of its own (an area on a peak's mirror image: the peak's colour, marked once),
        the same once the lattice is made, its rows of atoms on the lattice in it — kept in the window created, shown
        in Process ▸ Lattice there and following the lattice when it is resized (user's wish)."""
        d = self.dialog
        g = reciprocal(self.v1, self.v2) / 10.0
        self.choose(d, peaks=(g[0], g[1], g[0] + g[1], -g[0]))                        # (the last: the first's mirror)
        found = [fft_lattice.peak_in_region(d.transform, region) for region in d.regions]
        self.assertEqual(d.peak_colours(found), [PEAK_COLOURS[0], PEAK_COLOURS[1], PEAK_COLOURS[2], PEAK_COLOURS[0]])

        def colours() -> list:
            return [mark.getRgb()[:3] for _peak, _text, mark in d.peak_marks()]

        self.assertEqual(colours(), list(PEAK_COLOURS[:3]))                           # each wave marked once
        self.assertEqual(len(self.texts(d.panel_filtered_fft)), 3)
        self.assertTrue(d.apply_filter())
        self.assertEqual(colours(), list(PEAK_COLOURS[:3]))                           # the same colours
        self.assertEqual(len(self.texts(d.panel_fft)), 3)
        lattice = d.lattice
        self.assertEqual([colour for _h, _k, colour in lattice.bragg], list(PEAK_COLOURS[:3]))
        for (k, colour), (peak, _text, mark) in zip(lattice.bragg_vectors(), d.peak_marks()):
            self.assertEqual(colour, mark.getRgb()[:3])
            self.assertLess(min(math.dist(k, peak), math.dist(-k, peak)), 1e-3)       # the rows of its own peak
        rows = d._lattice_overlay._geometry.rows                                      # drawn over the image
        self.assertEqual([colour for colour, _segments in rows], list(PEAK_COLOURS[:3]))
        for (k, _colour), (_colour2, segments) in zip(lattice.bragg_vectors(), rows):
            self.assertGreater(len(segments), 5)
            values = (segments - (lattice.x, lattice.y)) @ k                           # through the sites
            np.testing.assert_allclose(values, np.round(values), atol=1e-6)
        d.grab()                                                                       # (drawn)

        dataset, state = d.lattice_window()
        created = self.image_window(dataset)
        created.apply_view_state(state)
        s = created.plot.lattices.items[0].settings
        self.assertEqual(s.bragg, lattice.bragg)                                       # (the same scale along X, Y)
        periods = [1 / np.hypot(*k) for k, _colour in s.bragg_vectors()]
        np.testing.assert_allclose(periods, [8.3e-10 * math.sqrt(3) / 2] * 3, rtol=2e-3)  # metres
        dialog = LatticeDialog(created.plot, None)                                     # Process ▸ Lattice there
        self.windows.insert(0, dialog)
        self.assertFalse(dialog.check_rows.isHidden())
        self.assertTrue(dialog.check_rows.isChecked())
        self.assertEqual(dialog.rows_text(s).count("λ = 0.7188 nm"), 3)
        dialog.spin_a.setValue(1.66)                                                   # twice as large: the rows too
        self.assertEqual(dialog.rows_text(s).count("λ = 1.438 nm"), 3)
        dialog.check_rows.setChecked(False)
        self.assertFalse(s.rows)
        dialog.add_lattice()                                                           # another one: no Bragg peaks
        self.assertTrue(dialog.check_rows.isHidden())
        self.assertTrue(dialog.rows_info.isHidden())

    def test_rows_in_a_stretched_frame(self):
        """A picture of other scales along X and Y: the lattice oblique, its rows the same rows of atoms (a centred
        rectangular lattice's peaks on its primitive vectors)."""
        centred = LatticeSettings(kind="centred_rectangular", a=1.0, b=1.6, rotation=20.0, x=1.0, y=1.0,
                                  bragg=[(1, 1, PEAK_COLOURS[0]), (2, 0, PEAK_COLOURS[1]), (1, 0, PEAK_COLOURS[2])])
        mapped = lattice_in_frame(centred, QtCore.QRectF(0, 0, 10, 10), (5.0, 5.0, 20.0, -10.0))
        self.assertEqual(mapped.kind, "oblique")
        self.assertEqual([colour for _h, _k, colour in mapped.bragg], list(PEAK_COLOURS[:2]))  # ((1, 0): no peak)
        for (k, _colour), (mapped_k, _colour2) in zip(centred.bragg_vectors(), mapped.bragg_vectors()):
            np.testing.assert_allclose(mapped_k, k / (2.0, -1.0), atol=1e-12)          # (x × 2, y × −1)

    def test_undo_reset_and_a_later_filter(self):
        d = self.dialog
        self.choose(d)
        d.apply_filter()
        d.undo_filter()                                                                # the lattice goes first
        self.assertIsNone(d.lattice)
        self.assertFalse(d.panel_filtered.has_picture())
        self.assertFalse(d._lattice_overlay.isVisible())
        self.assertEqual(self.texts(d.panel_fft), [])
        self.choose(d)
        d.apply_filter()
        d.set_option("filter", "pass")                                                 # a filter after it
        d.btn_filter.setChecked(True)
        d.add_region(d._click_region((0.1, 0.1)))
        self.assertTrue(d.apply_filter())
        self.assertIsNone(d.lattice)                                                   # the filtered image shown
        self.assertIsNotNone(d.filtered_image)
        self.assertFalse(d._lattice_overlay.isVisible())
        self.choose(d)
        d.apply_filter()                                                               # over the image, not filtered
        np.testing.assert_array_equal(d.panel_filtered._shown[0], d.source.data[::-1])
        d.undo_filter()
        np.testing.assert_array_equal(d.panel_filtered._shown[0], d.filtered_image[::-1])  # the filtered image again
        self.choose(d)
        d.apply_filter()
        d.reset()
        self.assertIsNone(d.lattice)
        self.assertEqual(d.filters, [])

    def test_not_possible_keeps_the_areas(self):
        d = self.dialog
        g = reciprocal(self.v1, self.v2) / 10.0
        self.choose(d, peaks=(g[0], -g[0]))                                            # one direction only
        self.assertFalse(d.apply_filter())
        self.assertTrue(d.btn_filter.isChecked())                                      # Filter stays on…
        self.assertEqual(len(d.regions), 2)                                            # … the areas too
        self.assertIsNone(d.lattice)
        d.add_region({"shape": "circle", "centre": (float(g[1][0]), float(g[1][1])), "radius": 0.012})
        self.assertTrue(d.apply_filter())                                              # one more: a lattice
        self.assertEqual(d.lattice.kind, "hexagonal")

    def test_a_peak_not_of_the_lattice_marked_left_out(self):
        d = self.dialog
        g = reciprocal(self.v1, self.v2) / 10.0
        self.choose(d, peaks=(g[0], g[1], 0.5 * g[0] + 0.3 * g[1]))
        self.assertTrue(d.apply_filter())
        self.assertEqual(d.lattice.kind, "hexagonal")
        self.assertEqual(sum(t.endswith("left out") for t in self.texts(d.panel_fft)), 1)
        self.assertIn("1 left out", d.lattice_text())

    def test_only_on_a_2d_fft(self):
        d = self.dialog
        d.set_option("filter", "snap")
        item = d.combo_filter.model().item(d.combo_filter.findData("snap"))
        self.assertTrue(item.isEnabled())
        d.set_option("type", "rows")                                                   # 1D: no lattice
        self.assertFalse(item.isEnabled())
        self.assertEqual(d.option("filter"), "pass")
        d.set_option("type", "2d")
        self.assertTrue(item.isEnabled())

    def test_follow_makes_it_again(self):
        """A processing step applied to the image followed: the lattice made again from its areas."""
        d = self.dialog
        self.choose(d)
        d.apply_filter()
        before = d._lattice_of
        self.window.apply_step("flatten")
        d.follow_now()
        self.assertIsNotNone(d.lattice)
        self.assertIsNot(d._lattice_of, before)
        self.assertIs(d._lattice_of, d.transform)
        self.assertAlmostEqual(d.lattice.a, 8.3, delta=0.01)

    def test_window_on_the_image(self):
        d = self.dialog
        d.set_option("filter", "snap")
        d.combo_point.setCurrentIndex(d.combo_point.findData("hann1"))
        d.spin_radius.setValue(25.0)                                                   # Å
        d.set_point_centre(30.0, 70.0)
        self.choose(d)
        self.assertTrue(d.apply_filter())
        self.assertLess(math.dist((d.lattice.x, d.lattice.y), (30.0, 70.0)), 8.3)     # the site near its centre
        self.assertLess(off_site((d.lattice.x / 10, d.lattice.y / 10), self.v1, self.v2, self.ORIGIN_NM), 0.03)


if __name__ == "__main__":
    unittest.main()
