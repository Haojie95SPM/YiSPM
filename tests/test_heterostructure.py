# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges: the placement of AFM frames on an optical
picture (point pairs, automatic alignment), the regions of the materials (AFM channels, colours), the metal contacts,
the outlines, the tool's window, the window of its result (natural colours, outlines kept, drawn on pictures, edited by
hand) and the menu."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.heterostructure_dialog import HeterostructureDialog  # noqa: E402
from yispm.gui.heterostructure_window import (HeterostructureWindow, Legend, Material, OutlinesEditor,  # noqa: E402
                                               materials_from_list, picture_colours)
from yispm.processing import heterostructure as hs  # noqa: E402

RED = (230, 25, 25)


def gone(*widgets) -> None:
    for widget in widgets:
        widget.hide()
        widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def device(rows: int = 300, cols: int = 400, seed: int = 3):
    """A synthetic device: (picture colours, masks of hBN, graphene, graphite and the gold pad)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:rows, 0:cols]
    hbn = ((xx - 200) * math.cos(0.3) + (yy - 150) * math.sin(0.3)) ** 2 / 110 ** 2 + \
        (-(xx - 200) * math.sin(0.3) + (yy - 150) * math.cos(0.3)) ** 2 / 50 ** 2 < 1
    graphite = (xx > 215) & (yy > 150) & ((xx - 215) + (yy - 150) < 40)
    graphene = (xx > 150) & (xx < 260) & (yy > 120) & (yy < 175) & hbn
    pad = yy < 30
    rgb = np.zeros((rows, cols, 3))
    rgb[:] = (120, 90, 160)
    rgb[hbn] = (90, 190, 200)
    rgb[graphene] = (93, 186, 197)
    rgb[graphite] = (110, 110, 115)
    rgb[pad] = (230, 200, 90)
    rgb = np.clip(rgb + rng.normal(0, 2, rgb.shape), 0, 255).astype(np.uint8)
    return rgb, hbn, graphene, graphite, pad


TRUE = hs.Placement(scale=1e-7, angle=20.0, x=205.5, y=150.5)
FRAME = hs.Frame(width=10e-6, height=10e-6, rows=200, cols=200)


def afm_images(seed: int = 4):
    """The AFM topography and phase of the device's centre, as the frame FRAME placed at TRUE sees it."""
    rng = np.random.default_rng(seed)
    rgb, hbn, graphene, graphite, _pad = device()
    rows, cols = np.mgrid[0:FRAME.rows, 0:FRAME.cols]
    px, py = TRUE.to_picture(*FRAME.scanner(rows, cols))
    ix = np.clip(np.floor(px).astype(int), 0, rgb.shape[1] - 1)
    iy = np.clip(np.floor(py).astype(int), 0, rgb.shape[0] - 1)
    height = (np.where(hbn[iy, ix], 20e-9, 0.0) + np.where(graphene[iy, ix], 0.6e-9, 0.0)
              + np.where(graphite[iy, ix], 8e-9, 0.0) + rng.normal(0, 0.05e-9, rows.shape))
    phase = np.where(graphene[iy, ix], 5.0, 0.0) + rng.normal(0, 0.2, rows.shape)
    return height, phase, graphene[iy, ix]


def save_picture(rgb: np.ndarray, path: Path) -> Path:
    rows, cols = rgb.shape[:2]
    data = np.ascontiguousarray(rgb)
    QtGui.QImage(data.data, cols, rows, 3 * cols, QtGui.QImage.Format.Format_RGB888).copy().save(str(path))
    return path


def image_pixels(image: QtGui.QImage) -> np.ndarray:
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    data = np.frombuffer(image.constBits(), np.uint8, count=image.bytesPerLine() * image.height())
    return data.reshape(image.height(), image.bytesPerLine())[:, :image.width() * 3].reshape(
        image.height(), image.width(), 3).copy()


# ------------------------------------------------------------------------------------------------- the computations
class PlacementTests(unittest.TestCase):
    def test_round_trip_matrix_and_moving_together(self):
        rng = np.random.default_rng(1)
        x, y = rng.normal(0, 5e-6, (2, 40))
        for mirrored in (False, True):
            placement = hs.Placement(scale=2e-7, angle=33.0, x=120.0, y=80.0, x0=1e-6, y0=-2e-6, mirrored=mirrored)
            px, py = placement.to_picture(x, y)
            back = placement.to_scanner(px, py)
            self.assertLess(np.max(np.abs(back[0] - x)), 1e-18)
            self.assertLess(np.max(np.abs(back[1] - y)), 1e-18)
            again = hs.Placement.from_matrix(*placement.matrix(), placement.x0, placement.y0)
            self.assertAlmostEqual(again.scale, placement.scale, delta=1e-20)
            self.assertAlmostEqual(again.angle, 33.0, places=9)
            self.assertEqual(again.mirrored, mirrored)
            self.assertEqual(hs.Placement.from_dict(placement.to_dict()), placement)
        # Y down on the picture: a scanner point above the reference is higher up (smaller Y)
        plain = hs.Placement(scale=1e-7, x=50.0, y=50.0)
        self.assertEqual(tuple(float(v) for v in plain.to_picture(0.0, 1e-6)), (50.0, 40.0))
        self.assertEqual(tuple(float(v) for v in plain.to_picture(1e-6, 0.0)), (60.0, 50.0))
        turned = hs.Placement(scale=1e-7, angle=90.0, x=50.0, y=50.0)  # (counter-clockwise: X goes up)
        px, py = turned.to_picture(1e-6, 0.0)
        self.assertAlmostEqual(float(px), 50.0, places=9)
        self.assertAlmostEqual(float(py), 40.0, places=9)
        # frames moved together keep their places relative to each other
        first = hs.Placement(scale=1e-7, angle=10.0, x=100.0, y=90.0)
        second = first.referred_to(4e-6, 3e-6)
        moved = hs.Placement(scale=1.2e-7, angle=25.0, x=130.0, y=70.0)
        followed = second.moved_like(first, moved)
        self.assertLess(np.max(np.abs(np.array(followed.to_picture(x, y)) - np.array(moved.to_picture(x, y)))), 1e-9)
        flipped = hs.Placement(scale=1e-7, angle=10.0, x=100.0, y=90.0, mirrored=True)  # (mirrored together)
        followed = second.moved_like(first, flipped)
        self.assertTrue(followed.mirrored)
        self.assertLess(np.max(np.abs(np.array(followed.to_picture(x, y)) - np.array(flipped.to_picture(x, y)))), 1e-9)
        for wrong in ({}, {"scale": 0}, {"scale": "x"}, {"scale": float("nan")}, None):
            with self.assertRaises(ValueError):
                hs.Placement.from_dict(wrong)

    def test_frames(self):
        frame = hs.Frame(width=10e-6, height=8e-6, rows=80, cols=100, x=1e-6, y=2e-6, angle=15.0)
        rows, cols = np.array([0.0, 40.3, 79.0]), np.array([0.0, 50.7, 99.0])
        back = frame.pixels(*frame.scanner(rows, cols))
        self.assertLess(np.max(np.abs(back[0] - rows)), 1e-9)
        self.assertLess(np.max(np.abs(back[1] - cols)), 1e-9)
        corners = hs.Frame(width=10e-6, height=8e-6, rows=80, cols=100).corners()
        self.assertTrue(np.allclose(corners, [[-5e-6, 4e-6], [5e-6, 4e-6], [5e-6, -4e-6], [-5e-6, -4e-6]]))
        dataset = ImageData(name="scan", source_path=Path("scan"), source_format="test", x_size=2e-6, y_size=1e-6,
                            x_offset=3e-6, y_offset=-1e-6, angle=30.0,
                            channels=[Channel(name="Z", unit="m", data=np.zeros((50, 64)))])
        self.assertEqual(hs.Frame.of(dataset), hs.Frame(2e-6, 1e-6, 50, 64, 3e-6, -1e-6, 30.0))
        self.assertAlmostEqual(hs.Frame.of(dataset).pixel, 2e-6 / 64)

    def test_point_pairs(self):
        rng = np.random.default_rng(2)
        true = hs.Placement(scale=2e-7, angle=-47.0, x=210.0, y=95.0, x0=1e-6, y0=1e-6, mirrored=True)
        scanner = rng.normal(0, 5e-6, (5, 2))
        picture = np.column_stack(true.to_picture(scanner[:, 0], scanner[:, 1]))
        start = hs.Placement(scale=1e-7, x0=1e-6, y0=1e-6, mirrored=True)
        fitted, rms = hs.fit_placement(scanner, picture, start)
        self.assertAlmostEqual(fitted.scale, true.scale, delta=1e-15)
        self.assertAlmostEqual(fitted.angle, true.angle, places=6)
        self.assertAlmostEqual(fitted.x, true.x, places=6)
        self.assertLess(rms, 1e-6)
        fixed, rms = hs.fit_placement(scanner[:2], picture[:2], start, fixed_scale=True)
        self.assertEqual(fixed.scale, start.scale)                    # (the calibration kept)
        self.assertAlmostEqual(fixed.angle, true.angle, places=6)    # (turned all the same)
        self.assertGreater(rms, 1.0)
        moved, _rms = hs.fit_placement(scanner[:1], picture[:1], start)  # one pair: only moved
        self.assertEqual((moved.scale, moved.angle), (start.scale, start.angle))
        self.assertTrue(np.allclose(moved.to_picture(*scanner[0]), picture[0]))
        with self.assertRaises(ValueError):
            hs.fit_placement([], [], start)
        with self.assertRaises(ValueError):
            hs.fit_placement([[0, 0], [0, 0]], [[1, 1], [5, 5]], start)

    def test_point_pairs_of_scans_apart(self):
        """Pairs on two scans placed apart: one angle and calibration for both, each its own position."""
        true = hs.Placement(scale=2e-7, angle=33.0, x=100.0, y=80.0)
        other = hs.Placement(scale=2e-7, angle=33.0, x=260.0, y=150.0)
        rng = np.random.default_rng(4)
        a1, a2 = rng.normal(0, 5e-6, (3, 2)), rng.normal(0, 5e-6, (1, 2))
        pairs = {"one": (a1, np.column_stack(true.to_picture(a1[:, 0], a1[:, 1]))),
                 "two": (a2, np.column_stack(other.to_picture(a2[:, 0], a2[:, 1])))}
        starts = {"one": hs.Placement(scale=1e-7), "two": hs.Placement(scale=1e-7), "three": hs.Placement(scale=1e-7)}
        fitted, rms = hs.fit_shared(pairs, starts)
        self.assertLess(rms, 1e-6)
        for key, expected in (("one", true), ("two", other)):
            self.assertAlmostEqual(fitted[key].scale, 2e-7, delta=1e-15)
            self.assertAlmostEqual(fitted[key].angle, 33.0, places=6)
            self.assertAlmostEqual(fitted[key].x, expected.x, places=6)
        self.assertEqual((fitted["three"].angle, fitted["three"].x), (fitted["one"].angle, 0.0))  # (turned in place)
        with self.assertRaises(ValueError):
            hs.fit_shared({}, starts)

    def test_picture_to_frame(self):
        points = hs.picture_to_frame([[0, 0], [400, 300], [200, 150]], (300, 400), 1e-7)
        self.assertTrue(np.allclose(points, [[-2e-5, 1.5e-5], [2e-5, -1.5e-5], [0, 0]]))


class AlignmentTests(unittest.TestCase):
    def test_auto_align_finds_the_frame(self):
        rgb, *_masks, pad = device()
        lab = hs.lab_colours(rgb)
        height, _phase, _graphene = afm_images()
        start = hs.Placement(scale=1e-7, angle=0.0, x=200.0, y=150.0)
        found = hs.auto_align(lab, height, FRAME, start, exclude=pad)
        best = found[0].placement
        self.assertLess(abs(hs.normal_angle(best.angle - TRUE.angle)), 1.0)
        self.assertLess(math.hypot(best.x - TRUE.x, best.y - TRUE.y), 1.5)
        self.assertEqual(best.scale, start.scale)                     # (the calibration fixed)
        self.assertGreater(found[0].score, 0.6)
        self.assertTrue(all(a.score <= found[0].score for a in found))
        # the calibration searched too (every size of the frame on the picture), around a guess of the angle
        loose = hs.auto_align(lab, height, FRAME, hs.Placement(scale=1.12e-7, angle=8.0, x=190.0, y=160.0),
                              angle_range=30.0, fixed_scale=False)[0].placement
        self.assertLess(abs(loose.scale / TRUE.scale - 1.0), 0.03)
        self.assertLess(abs(hs.normal_angle(loose.angle - TRUE.angle)), 1.5)
        self.assertLess(math.hypot(loose.x - TRUE.x, loose.y - TRUE.y), 2.5)
        calls = []
        self.assertIsNone(hs.auto_align(lab, height, FRAME, start, progress=lambda done: calls.append(done) and False))
        self.assertEqual(len(calls), 1)                               # (stopped at once)
        with self.assertRaises(ValueError):                           # (a frame of a few pixels: a wrong calibration)
            hs.auto_align(lab, height, FRAME, hs.Placement(scale=1e-5))

    def test_scans_of_one_session_found_together(self):
        """Two scans with the same scanner offset (the stage moved between them): the calibration unknown, found from
        their true sizes; one angle for both, each at its own place."""
        rgb, *_masks = device()
        lab = hs.lab_colours(rgb)
        rng = np.random.default_rng(6)
        _rgb, hbn, graphene, graphite, _pad = device()
        frame = hs.Frame(width=10e-6, height=10e-6, rows=150, cols=150)
        places = [hs.Placement(scale=1e-7, angle=20.0, x=215.5, y=160.5), hs.Placement(scale=1e-7, angle=20.0,
                                                                                    x=130.5, y=140.5)]
        scans = []
        for place in places:
            rows, cols = np.mgrid[0:frame.rows, 0:frame.cols]
            px, py = place.to_picture(*frame.scanner(rows, cols))
            ix = np.clip(np.floor(px).astype(int), 0, rgb.shape[1] - 1)
            iy = np.clip(np.floor(py).astype(int), 0, rgb.shape[0] - 1)
            height = (np.where(hbn[iy, ix], 20e-9, 0.0) + np.where(graphene[iy, ix], 0.6e-9, 0.0)
                      + np.where(graphite[iy, ix], 8e-9, 0.0) + rng.normal(0, 0.05e-9, rows.shape))
            height[40, :] += 30e-9  # (a scan line that jumped)
            height[70:74, 70:74] += 80e-9  # (a particle)
            scans.append([(height, frame)])
        found = hs.align_frames(lab, scans)
        best = found[0]
        self.assertLess(abs(best.scale / 1e-7 - 1.0), 0.03)
        self.assertLess(abs(hs.normal_angle(best.angle - 20.0)), 1.5)
        for placement, true in zip(best.placements, places):
            self.assertLess(math.hypot(placement.x - true.x, placement.y - true.y), 2.5)
        self.assertEqual(len(best.scores), 2)

    def test_edges_and_contacts(self):
        rgb, hbn, _graphene, _graphite, pad = device()
        lab = hs.lab_colours(rgb)
        white, black, red = hs.lab_colours(np.array([[[255, 255, 255], [0, 0, 0], [255, 0, 0]]], dtype=np.uint8))[0]
        self.assertTrue(np.allclose(white, [100, 0, 0], atol=0.05))
        self.assertTrue(np.allclose(black, [0, 0, 0], atol=0.05))
        self.assertTrue(np.allclose(red, [53.24, 80.09, 67.20], atol=0.05))
        contacts = hs.contacts_mask(lab, margin=0)
        self.assertGreater((contacts & pad).sum(), 0.97 * pad.sum())   # the gold pad found by its colour
        self.assertLess((contacts & ~pad).sum(), 0.02 * pad.sum())
        self.assertGreater(hs.contacts_mask(lab, margin=2).sum(), contacts.sum())  # (its rim too)
        picked = hs.contacts_mask(lab, lab[150, 200], tolerance=8.0, margin=0)  # (a colour picked: hBN's)
        self.assertGreater((picked & hbn).sum(), 0.6 * hbn.sum())
        self.assertFalse(hs.contacts_mask(lab[40:, :]).any())           # (no gold-like pixels: none)
        edges = hs.edge_strength(lab)
        self.assertEqual(edges.shape, hbn.shape)
        self.assertLessEqual(float(edges.max()), 1.0)
        self.assertGreater(edges[150, 200 + 104], edges[150, 200])      # (stronger on the flake's edge than inside)


class RegionTests(unittest.TestCase):
    def test_regions_from_points(self):
        rng = np.random.default_rng(5)
        z = np.zeros((60, 80))
        z[10:40, 10:50] = 10.0
        z[20:25, 20:25] = 0.0  # (a hole)
        z[50:55, 60:65] = 10.0  # (another flake, not connected)
        z += rng.normal(0, 0.3, z.shape)
        features = hs.afm_features([z])
        self.assertEqual(features.shape, (60, 80, 1))
        region = hs.grow_region(hs.smooth_features(features, 1.0), [(15, 15)], 20.0)
        self.assertTrue(region[30, 45] and not region[52, 62] and not region[22, 22] and not region[5, 5])
        both = hs.grow_region(features, [(15, 15), (52, 62)], 20.0)
        self.assertTrue(both[52, 62])
        cut = np.zeros_like(region)
        cut[:, 30] = True  # (an excluded line splits the flake)
        self.assertFalse(hs.grow_region(features, [(15, 15)], 20.0, exclude=cut)[15, 40])
        cleaned = hs.clean_region(region, fill=True, smooth=1.0, smallest=50)
        self.assertTrue(cleaned[22, 22])                               # (holes filled)
        specks = region.copy()
        specks[2, 70] = True
        self.assertFalse(hs.clean_region(specks, smallest=5)[2, 70])
        self.assertEqual(hs.seed_values(features, [(-1, 5), (15, 15)])[0], None)
        with self.assertRaises(ValueError):
            hs.afm_features([np.zeros((4, 4)), np.zeros((5, 5))])


class OutlineTests(unittest.TestCase):
    def test_simplify_and_area(self):
        t = np.linspace(0, 2 * np.pi, 400, endpoint=False)
        circle = np.column_stack([50 + 20 * np.cos(t), 50 + 20 * np.sin(t)])
        simple = hs.simplify_polygon(circle, 0.5)
        self.assertLess(len(simple), 40)
        self.assertAlmostEqual(abs(hs.polygon_area(simple)), math.pi * 400, delta=0.05 * math.pi * 400)
        self.assertAlmostEqual(hs.polygon_area([[0, 0], [2, 0], [2, 1], [0, 1]]), 2.0)

    def test_optical_and_afm_regions_together(self):
        optical = np.zeros((100, 120), dtype=bool)
        optical[20:80, 20:100] = True
        outlines = hs.material_outlines(optical.shape, optical, smooth=0.0, simplify=0.3, smallest=10)
        self.assertEqual(len(outlines), 1)
        self.assertAlmostEqual(abs(hs.polygon_area(outlines[0])), 60 * 80, delta=60)
        xs, ys = outlines[0][:, 0], outlines[0][:, 1]
        self.assertAlmostEqual(float(xs.min()), 20.0, delta=0.6)
        self.assertAlmostEqual(float(ys.max()), 80.0, delta=0.6)
        # an AFM frame (20 × 20 picture pixels at 0.5 nm per AFM pixel: finer than the picture) over the left end of
        # the flake: the AFM sees the material only in its right half — inside the frame the AFM decides
        frame = hs.Frame(width=2e-6, height=2e-6, rows=40, cols=40)
        placement = hs.Placement(scale=1e-7, x=25.0, y=50.0)            # (centre at picture (25, 50))
        afm = np.zeros((40, 40), dtype=bool)
        afm[:, 20:] = True
        together = hs.material_outlines(optical.shape, optical, [(afm, frame, placement)], smooth=0.0, simplify=0.3,
                                        smallest=10)
        self.assertEqual(len(together), 1)
        expected = 60 * 80 - 20 * 5  # (the frame covers x 15…35: its left half from x 15 to 25, 5 px in the flake)
        self.assertAlmostEqual(abs(hs.polygon_area(together[0])), expected, delta=40)
        # AFM alone (nothing found on the picture): clipped to the frame
        alone = hs.material_outlines(optical.shape, None, [(afm, frame, placement)], smooth=0.0, simplify=0.3,
                                     smallest=10)
        self.assertAlmostEqual(abs(hs.polygon_area(alone[0])), 10 * 20, delta=8)
        self.assertEqual(hs.material_outlines(optical.shape, None, []), [])


# ------------------------------------------------------------------------------------------------- the windows
class DialogTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        rgb, *_rest = device()
        self.rgb = rgb
        self.path = save_picture(rgb, self.folder / "device.png")
        height, phase, self.graphene_seen = afm_images()
        afm = ImageData(name="scan.sxm", source_path=Path("scan.sxm"), source_format="test",
                        channels=[Channel(name="Z", unit="m", data=height), Channel(name="Phase", unit="deg",
                                                                                     data=phase)],
                        x_size=10e-6, y_size=10e-6, xy_unit="m")
        self.window = create_data_window(afm)
        self.opened = []
        self.dialog = HeterostructureDialog(lambda: [self.window], store=QtCore.QSettings(), active=self.window)
        self.dialog.open_dataset.connect(lambda dataset, state: self.opened.append((dataset, state)))
        self.dialog.show()
        APP.processEvents()

    def tearDown(self):
        gone(self.dialog, self.window)

    def test_from_the_afm_images_and_the_picture_to_a_window(self):
        dialog = self.dialog
        self.assertEqual([(s.channel, s.window) for s in dialog.ticked_sources()], [(0, self.window)])  # (shown one)
        self.assertEqual(len(dialog.sources), 2)
        self.assertTrue(dialog.open_picture(str(self.path)))  # (the AFM frame found on it at once)
        self.assertEqual(dialog.picture.shape, (300, 400))
        self.assertTrue(dialog.optical_plot.true_colours_shown())
        key = dialog.sources[0].key
        self.assertFalse(dialog.check_fixed.isChecked())
        self.assertAlmostEqual(dialog.spin_calibration.value(), 100.0, delta=3.0)  # (its true size: the calibration)
        self.assertIn("calibration", dialog.label_place.text())
        self.assertAlmostEqual(dialog.remembered_calibration() * 1e9, dialog.spin_calibration.value(), delta=1e-3)
        self.assertTrue(dialog.auto_align())                          # (again: near the calibration found)
        self.assertAlmostEqual(dialog.spin_calibration.value(), 100.0, delta=3.0)
        dialog.check_fixed.setChecked(True)
        dialog.spin_calibration.setValue(100.0)
        dialog.combo_contacts.setCurrentIndex(dialog.combo_contacts.findData("auto"))
        self.assertTrue(dialog.contacts_left_out())
        self.assertTrue(dialog.auto_align())
        placement = dialog.placements[key]
        self.assertLess(abs(hs.normal_angle(placement.angle - TRUE.angle)), 1.0)
        self.assertLess(math.hypot(placement.x - TRUE.x, placement.y - TRUE.y), 1.5)
        self.assertIn("score", dialog.label_place.text())
        self.assertAlmostEqual(dialog.spin_angle.value(), placement.angle, places=2)
        # graphene picked on the AFM image (topography and phase), hBN on the picture
        dialog.list_afm.item(1).setCheckState(QtCore.Qt.CheckState.Checked)
        inside = np.argwhere(self.graphene_seen)
        row, col = inside[len(inside) // 2]
        dialog._afm_clicked(QtCore.Qt.MouseButton.LeftButton, float(row), float(col))
        dialog.editor.select(1)
        dialog._optical_clicked(QtCore.Qt.MouseButton.LeftButton, 150.0, 120.0)
        dialog.update_outlines()
        graphene, hbn = dialog.layer.materials
        self.assertEqual((len(graphene.polygons), len(hbn.polygons)), (1, 1))
        footprint = hs.frame_footprint(FRAME, placement)
        self.assertTrue(np.all((graphene.polygons[0][:, 0] >= footprint[:, 0].min() - 1)
                               & (graphene.polygons[0][:, 0] <= footprint[:, 0].max() + 1)))  # (inside its frame)
        self.assertGreater(abs(hs.polygon_area(graphene.polygons[0])), 3000)
        self.assertGreater(abs(hs.polygon_area(hbn.polygons[0])), 15000)
        self.assertIn("1 on the picture", dialog.label_material.text())
        dialog._optical_clicked(QtCore.Qt.MouseButton.RightButton, 151.0, 121.0)  # (a right click: the point removed)
        dialog.update_outlines()
        self.assertEqual(hbn.polygons, [])
        dialog.editor.undo()                                           # (the point back)
        dialog.update_outlines()
        self.assertEqual(len(dialog.layer.materials[1].polygons), 1)
        # Create window: the picture at its true size, the outlines in the frame's metres
        dialog.create_window()
        dataset, _state = self.opened[-1]
        self.assertEqual(dataset.source_format, hs.HETEROSTRUCTURE_FORMAT)
        self.assertAlmostEqual(dataset.x_size, 400 * 1e-7)
        self.assertAlmostEqual(dataset.y_size, 300 * 1e-7)
        self.assertEqual([c.name for c in dataset.channels], ["Grey", "Red", "Green", "Blue"])
        stored = materials_from_list(dataset.metadata[hs.HETEROSTRUCTURE_FORMAT]["materials"])
        self.assertEqual([m.name for m in stored], ["Graphene", "hBN"])
        expected = hs.picture_to_frame(dialog.layer.materials[0].polygons[0], (300, 400), 1e-7)
        self.assertTrue(np.allclose(stored[0].polygons[0], expected))
        window = create_data_window(dataset)
        try:
            self.assertIsInstance(window, HeterostructureWindow)
            self.assertEqual([len(m.polygons) for m in window.layer.materials], [1, 1])
        finally:
            gone(window)

    def test_point_pairs_and_scale_bar(self):
        dialog = self.dialog
        dialog.open_picture(str(self.path))
        dialog.check_fixed.setChecked(False)  # (the settings of the window are kept: set again)
        dialog.spin_calibration.setValue(250.0)
        key = dialog.sources[0].key
        dialog.btn_pairs.setChecked(True)
        for row, col in ((20.0, 30.0), (180.0, 40.0), (100.0, 170.0)):
            dialog._afm_clicked(QtCore.Qt.MouseButton.LeftButton, row, col)
            px, py = TRUE.to_picture(*FRAME.scanner(row, col))
            dialog._optical_clicked(QtCore.Qt.MouseButton.LeftButton, float(py) - 0.5, float(px) - 0.5)
        placement = dialog.placements[key]
        self.assertAlmostEqual(placement.scale, TRUE.scale, delta=1e-12)  # (not fixed: the calibration found)
        self.assertAlmostEqual(placement.angle, TRUE.angle, places=6)
        self.assertAlmostEqual(dialog.spin_calibration.value(), 100.0, places=3)
        self.assertIn("3 point pairs", dialog.label_place.text())
        dialog.clear_pairs()
        self.assertEqual(dialog.pairs, [])
        dialog.btn_pairs.setChecked(False)
        self.assertIsNone(dialog.click_mode)


class ResultWindowTests(unittest.TestCase):
    def make(self, materials=None, legend=None) -> HeterostructureWindow:
        rows, cols = 120, 160
        rgb = np.zeros((rows, cols, 3))
        rgb[...] = (120, 90, 160)
        rgb[30:90, 40:120] = (90, 190, 200)
        channels = [Channel(name=name, unit="", data=rgb[..., k] if k >= 0 else rgb.mean(axis=2))
                    for name, k in (("Grey", -1), ("Red", 0), ("Green", 1), ("Blue", 2))]
        square = [[-3e-6, -2e-6], [3e-6, -2e-6], [3e-6, 2e-6], [-3e-6, 2e-6]]
        materials = materials if materials is not None else [
            {"name": "Graphene", "colour": list(RED), "width": 3, "style": "solid", "polygons": [square]}]
        stored = {"materials": materials, "legend": legend or {"shown": False}}
        dataset = ImageData(name="device.png (vdW heterostructure edges)", source_path=Path("device.png"),
                            source_format=hs.HETEROSTRUCTURE_FORMAT, channels=channels,
                            metadata={hs.HETEROSTRUCTURE_FORMAT: stored}, x_size=cols * 1e-7, y_size=rows * 1e-7,
                            xy_unit="m")
        window = create_data_window(dataset)
        window.resize(600, 600)
        window.show()
        APP.processEvents()
        return window

    def test_natural_colours_outlines_on_pictures_and_kept(self):
        window = self.make()
        try:
            self.assertIsInstance(window, HeterostructureWindow)
            self.assertTrue(window.check_natural.isChecked())
            self.assertTrue(window.plot.true_colours_shown())
            self.assertFalse(window.plot.colorbar_visible())          # (the colour map does not colour the picture)
            pixels = image_pixels(window.plot.map_image())
            rows, cols = pixels.shape[:2]
            colour = np.array([90, 190, 200])
            self.assertLess(np.abs(pixels[rows // 2, cols // 2].astype(int) - colour).max(), 6)  # natural colours
            red = (pixels[..., 0] > 180) & (pixels[..., 1] < 90) & (pixels[..., 2] < 90)
            ys, xs = np.nonzero(red)
            # the square: x −3…3 µm, y −2…2 µm of a frame 16 × 12 µm centred on 0
            self.assertAlmostEqual(xs.min() / cols, 5 / 16, delta=0.01)
            self.assertAlmostEqual(xs.max() / cols, 11 / 16, delta=0.01)
            self.assertAlmostEqual(ys.min() / rows, 4 / 12, delta=0.01)
            self.assertAlmostEqual(ys.max() / rows, 8 / 12, delta=0.01)
            window.check_natural.setChecked(False)                   # a channel in the colour map
            self.assertFalse(window.plot.true_colours_shown())
            self.assertTrue(window.plot.colorbar_visible())
            window.check_natural.setChecked(True)
            # kept with the window, and in a zoom
            state = window.view_state()
            again = self.make(materials=[])
            try:
                again.apply_view_state(state)
                self.assertEqual(len(again.layer.materials), 1)
                self.assertTrue(np.allclose(again.layer.materials[0].polygons[0],
                                            window.layer.materials[0].polygons[0]))
                self.assertTrue(again.plot.true_colours_shown())
                self.assertFalse(again.plot.colorbar_visible())
                again.check_natural.setChecked(False)                  # (its colour bar back without them)
                self.assertTrue(again.plot.colorbar_visible())
            finally:
                gone(again)
            zoom = window.zoom_dataset([20, 100, 30, 130])
            self.assertEqual(zoom.source_format, hs.HETEROSTRUCTURE_FORMAT)
            zoomed = create_data_window(zoom)
            try:
                view = zoomed._to_view(zoomed.layer.materials[0].polygons[0][:1])  # (−3, −2) µm of the frame
                self.assertTrue(np.allclose(view, [[2e-6, 2e-6]]))          # → 2 µm, 2 µm in the zoom (10 × 8 µm)
            finally:
                gone(zoomed)
            parts, _size, _bitmap = window.plot.vector_map()                # (Copy Enhanced Metafile: drawn too)
            self.assertTrue(parts)
        finally:
            gone(window)

    def test_styles_legend_and_editing_by_hand(self):
        legend = {"shown": True, "corner": "top-left", "size": 12, "box": True}
        window = self.make(legend=legend)
        try:
            editor_window = window.edit_outlines()
            self.assertIs(window.edit_outlines(), editor_window)       # (one editor per window)
            editor = editor_window.findChild(OutlinesEditor)
            editor.select(0)
            pixels = image_pixels(window.plot.map_image())
            rows, cols = pixels.shape[:2]
            corner = pixels[:rows // 5, :cols // 4]
            self.assertGreater((corner.min(axis=2) > 228).sum(), 200)  # (the legend's box: white over the picture)
            # the line's style, colour and width (the table's widgets)
            style = editor.table.cellWidget(0, 3)
            style.setCurrentIndex(style.findData("dash"))
            self.assertEqual(window.layer.materials[0].style, "dash")
            editor.table.cellWidget(0, 2).setValue(5.0)
            self.assertEqual(window.layer.materials[0].width, 5.0)
            editor.undo()
            self.assertEqual(window.layer.materials[0].width, 3.0)
            # points removed and drawn by hand
            editor.btn_edit.setChecked(True)
            self.assertEqual(window.layer.mode, "edit")
            layer = window.layer
            layer._vertex = (0, 1)
            self.assertTrue(layer.delete_point())
            self.assertEqual(len(layer.materials[0].polygons[0]), 3)
            editor.undo()
            self.assertEqual(len(layer.materials[0].polygons[0]), 4)
            editor.btn_draw.setChecked(True)
            self.assertEqual(layer.mode, "draw")
            self.assertFalse(editor.btn_edit.isChecked())
            corners = window._to_view(np.array([[-1e-6, -1e-6], [1e-6, -1e-6], [0.0, 1e-6]]))
            layer._drawing = [tuple(p) for p in corners]
            self.assertTrue(layer.finish_drawing())
            self.assertEqual(len(layer.materials[0].polygons), 2)
            self.assertTrue(np.allclose(layer.materials[0].polygons[1], [[-1e-6, -1e-6], [1e-6, -1e-6], [0.0, 1e-6]]))
            self.assertEqual(layer.mode, "edit")                        # (an outline drawn: back to editing points)
            self.assertTrue(editor.btn_edit.isChecked())
            editor.add_material()
            self.assertEqual([m.name for m in layer.materials], ["Graphene", "Material 2"])
            editor.remove_material()
            self.assertEqual(len(layer.materials), 1)
            editor_window.close()
            APP.processEvents()
            self.assertEqual(layer.mode, "view")
        finally:
            gone(window)

    def test_materials_and_legend_values(self):
        material = Material(name="hBN", colour=(0, 120, 255), width=2.5, style="dash-dot",
                            polygons=[np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]])])
        again = Material.from_dict(material.to_dict())
        self.assertEqual((again.name, again.colour, again.width, again.style), ("hBN", (0, 120, 255), 2.5, "dash-dot"))
        self.assertTrue(np.allclose(again.polygons[0], material.polygons[0]))
        self.assertEqual(Material.from_dict({"style": "wavy", "polygons": [[[0, 0]]]}).style, "solid")
        self.assertEqual(materials_from_list([{"name": "a"}, "wrong", 3]), [Material(name="a", colour=(230, 25, 25),
                                                                                        style="solid")])
        self.assertEqual(Legend.from_dict({"corner": "middle", "size": 1000}).corner, "bottom-right")
        self.assertEqual(Legend.from_dict({"size": 1000}).size, 72.0)
        grey = ImageData(name="grey", source_path=Path("grey"), source_format="test", x_size=1.0, y_size=1.0,
                         channels=[Channel(name="Intensity", unit="", data=np.full((2, 2), 40000.0))])
        colours = picture_colours(grey)
        self.assertEqual(colours.shape, (2, 2, 3))
        self.assertAlmostEqual(float(colours[0, 0, 0]), 40000 * 255 / 65535, places=6)  # (16 bits brought down)


class MenuTests(unittest.TestCase):
    def test_menu_opens_one_window(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            self.assertEqual([a.text() for a in main.misc_menu.actions() if not a.isSeparator()],
                             ["Synthetic &image...", "Color &palette generator", "&vdW heterostructures edges (Beta)..."])
            self.assertIs(main.advanced_menu.actions()[-1], main.misc_menu.menuAction())
            self.assertTrue(main.act_vdw_edges.isEnabled())               # (no window needed)
            dialog = main.heterostructure_dialog()
            self.assertIsInstance(dialog, HeterostructureDialog)
            self.assertIs(main.heterostructure_dialog(), dialog)          # one window: shown again
            dialog.close()
            APP.processEvents()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
