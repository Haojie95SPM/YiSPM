# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Process ▸ Lattice (user's wish, as WSxM's): the lattices' geometry (every kind), Find (WSxM's Look for),
the handles and the drag on the image, the Lattice window, the lattices kept with the window and drawn in its
copies (not their handles)."""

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
from yispm.gui import clipboard  # noqa: E402
from yispm.gui import lattice as L  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

NM = 1e-9
ATOM_A, ATOM_TURN = 1.0 * NM, 12.0  # the lattice of the synthetic atoms: hexagonal, 1 nm, turned by 12°
ATOM_CENTRE = (10.13 * NM, 9.87 * NM)


def atoms_image(size: float = 20 * NM, pixels: int = 200) -> ImageData:
    """A synthetic atomic image: a Gaussian bump on each site of a hexagonal lattice (:data:`ATOM_A`, turned by
    :data:`ATOM_TURN`, a site at :data:`ATOM_CENTRE`), row 0 at the top."""
    s = L.LatticeSettings(kind="hexagonal", a=ATOM_A, rotation=ATOM_TURN, x=ATOM_CENTRE[0], y=ATOM_CENTRE[1],
                          whole=True)
    sites = L.lattice_geometry(s, (0.0, 0.0, size, size)).sites
    step = size / pixels
    x = (np.arange(pixels) + 0.5) * step
    y = size - (np.arange(pixels) + 0.5) * step  # (row 0: the top)
    xx, yy = np.meshgrid(x, y)
    z = np.zeros_like(xx)
    width = 0.18 * ATOM_A
    for sx, sy in sites:
        near = (np.abs(xx - sx) < 4 * width) & (np.abs(yy - sy) < 4 * width)
        z[near] += np.exp(-((xx[near] - sx) ** 2 + (yy[near] - sy) ** 2) / (2 * width ** 2))
    return ImageData(name="atoms", source_path=Path("atoms.sxm"), source_format="test",
                     channels=[Channel(name="Z", unit="m", data=z * 1e-10)], x_size=size, y_size=size, xy_unit="m")


# ------------------------------------------------------------------------------------------------------ geometry
class GeometryTests(unittest.TestCase):
    EXPECTED_NEAREST = {"hexagonal": 1.0, "square": 1.0, "rectangular": 1.0,
                        "centred_rectangular": math.hypot(1.0, 1.5) / 2, "oblique": 1.0,
                        "honeycomb": 1 / math.sqrt(3), "kagome": 0.5}

    def test_every_kind(self):
        """Each kind: its nearest-neighbour distance, its sites (a rhombus of 2·cells + 1 cells a side, as WSxM's
        Element #), its density, and its lines — the bonds as long as the nearest neighbours are far (honeycomb,
        kagome), the net along V1 and V2 (the others)."""
        for kind in L.KINDS:
            with self.subTest(kind=kind):
                s = L.LatticeSettings(kind=kind, a=1.0, b=1.5, gamma=75.0, rotation=23.0, x=0.3, y=-0.2, cells=2)
                self.assertAlmostEqual(s.nearest(), self.EXPECTED_NEAREST[kind], places=9)
                g = L.lattice_geometry(s, (-10, -10, 20, 20))
                self.assertEqual(len(g.sites), 25 * len(s.basis()))
                self.assertEqual(sorted(set(g.sublattice.tolist())), list(range(len(s.basis()))))
                self.assertTrue(np.any(np.all(np.isclose(g.sites, (0.3, -0.2)), axis=1)))  # (the centre: a site)
                self.assertAlmostEqual(s.density(), len(s.basis()) / s.cell_area(), places=12)
                lengths = np.hypot(*(g.segments[:, 1] - g.segments[:, 0]).T)
                v1, v2 = s.vectors_xy()
                if kind in ("honeycomb", "kagome", "square", "hexagonal"):
                    np.testing.assert_allclose(lengths, s.nearest(), rtol=1e-9)
                else:
                    allowed = [np.hypot(*v1), np.hypot(*v2)]
                    self.assertTrue(all(np.isclose(allowed, length).any() for length in lengths))
                self.assertGreater(len(g.segments), 0)
        hexagonal = L.LatticeSettings(kind="hexagonal", a=2.0)
        self.assertAlmostEqual(hexagonal.density(), 2 / (math.sqrt(3) * 4), places=12)  # (1 site per √3/2 a²)
        self.assertAlmostEqual(L.LatticeSettings(kind="honeycomb", a=1.0).density(), 4 / math.sqrt(3), places=12)

    def test_vectors(self):
        """V1 along the rotation, V2 at the kind's angle from it (oblique: one's own), |V2| = |V1| for the lattices of
        equal sides."""
        s = L.LatticeSettings(kind="hexagonal", a=2.0, b=5.0, rotation=30.0)
        v1, v2 = s.vectors_xy()
        np.testing.assert_allclose(v1, [2 * math.cos(math.radians(30)), 2 * math.sin(math.radians(30))])
        np.testing.assert_allclose(v2, [0.0, 2.0], atol=1e-12)  # (30° + 60°, |V2| = a)
        s = L.LatticeSettings(kind="oblique", a=1.0, b=3.0, gamma=100.0)
        np.testing.assert_allclose(s.vectors_xy()[1], [3 * math.cos(math.radians(100)), 3 * math.sin(math.radians(100))])
        s = L.LatticeSettings(kind="rectangular", a=1.0, b=3.0, gamma=10.0)  # (its own angle: 90°)
        np.testing.assert_allclose(s.vectors_xy()[1], [0.0, 3.0], atol=1e-12)

    def test_whole_image(self):
        """Whole image: every point of the image near a site (a hexagonal lattice: within a/√3), no site far
        outside; a lattice far too dense for the image: none drawn, said so."""
        s = L.LatticeSettings(kind="hexagonal", a=1.0, rotation=17.0, x=3.3, y=-40.0, whole=True)
        extent = (0.0, 0.0, 20.0, 10.0)
        g = L.lattice_geometry(s, extent)
        self.assertFalse(g.too_dense)
        xx, yy = np.meshgrid(np.linspace(0, 20, 41), np.linspace(0, 10, 21))
        points = np.stack([xx.ravel(), yy.ravel()], axis=1)
        nearest = np.min(np.hypot(points[:, None, 0] - g.sites[None, :, 0], points[:, None, 1] - g.sites[None, :, 1]),
                         axis=1)
        self.assertLessEqual(nearest.max(), 1 / math.sqrt(3) + 1e-9)
        self.assertTrue(np.all((g.sites >= -1.0 - 1e-9) & (g.sites <= np.array([21.0, 11.0]) + 1e-9)))
        dense = L.lattice_geometry(L.LatticeSettings(a=0.01, whole=True), extent)
        self.assertTrue(dense.too_dense)
        self.assertEqual(len(dense.sites), 0)

    def test_saved_settings(self):
        """A lattice as saved and read again; values out of range (another version, a file changed by hand)
        brought back."""
        s = L.LatticeSettings(kind="kagome", a=2.5e-10, rotation=12.5, x=1e-9, y=2e-9, cells=7, whole=True,
                              lines=True, colour=(1, 2, 3), look="minimum", look_radius=9, material="Cu(111)")
        self.assertEqual(L.LatticeSettings.from_dict(s.to_dict()), s)
        odd = L.LatticeSettings.from_dict({"kind": "pentagonal", "a": -1, "b": "x", "gamma": 0.0, "rotation": 400.0,
                                           "cells": 999, "colour": [300, -5, 7], "look": "sideways", "unknown": 1})
        self.assertEqual(odd.kind, "hexagonal")
        self.assertEqual(odd.a, 1.0)
        self.assertEqual(odd.cells, 200)
        self.assertEqual(odd.colour, (255, 0, 7))
        self.assertEqual(odd.look, "none")
        self.assertAlmostEqual(odd.rotation, 40.0)
        self.assertEqual(odd.gamma, 60.0)  # (V1 and V2 along one line: no lattice)

    def test_bragg_rows(self):
        """The rows of atoms of each Bragg peak (2D FFT ▸ Snap lattice): the lines k · (r − centre) = n through the
        sites, 1/|k| apart, over the image (and its margin) or the patch of sites drawn; turned with the lattice."""
        cyan, magenta = (0, 220, 255), (255, 70, 255)
        s = L.LatticeSettings(kind="square", a=1.0, x=0.3, y=0.2, whole=True, bragg=[(1, 0, cyan), (1, 1, magenta)])
        g = L.lattice_geometry(s, (0.0, 0.0, 10.0, 10.0))
        (colour1, rows1), (colour2, rows2) = g.rows
        self.assertEqual((colour1, colour2), (cyan, magenta))
        np.testing.assert_allclose(rows1[:, 0, 0], rows1[:, 1, 0])                    # (1, 0): along Y…
        np.testing.assert_allclose(sorted(rows1[:, 0, 0]), 0.3 + np.arange(-1, 11), atol=1e-12)  # …1 apart
        np.testing.assert_allclose(np.sort(rows1[:, :, 1], axis=1), [[-1.0, 11.0]] * 12)  # (the image and its margin)
        sums = rows2 @ np.array([1.0, 1.0]) - 0.5                                     # (1, 1): x + y = 0.5 + n
        np.testing.assert_allclose(sums, np.round(sums), atol=1e-9)
        np.testing.assert_allclose(sums[:, 0], sums[:, 1], atol=1e-9)
        self.assertEqual(len(rows2), 24)                                               # (x + y from −2 to 22)
        s.rotation = 30.0                                                              # turned: the rows with it
        turned = L.lattice_geometry(s, (0.0, 0.0, 10.0, 10.0)).rows
        for (k, _colour), (_colour2, rows) in zip(s.bragg_vectors(), turned):
            self.assertGreater(len(rows), 10)
            values = (rows - (0.3, 0.2)) @ k
            np.testing.assert_allclose(values, np.round(values), atol=1e-9)
        s.whole, s.rotation, s.cells = False, 0.0, 2                                   # the sites around the centre
        rows1 = L.lattice_geometry(s, (0.0, 0.0, 10.0, 10.0)).rows[0][1]
        np.testing.assert_allclose(sorted(rows1[:, 0, 0]), 0.3 + np.arange(-2, 3), atol=1e-12)
        np.testing.assert_allclose(np.sort(rows1[:, :, 1], axis=1), [[-1.8, 2.2]] * 5, atol=1e-12)
        self.assertEqual(L.lattice_geometry(L.LatticeSettings(), (0, 0, 10, 10)).rows, [])  # (none: no Bragg peaks)
        self.assertEqual(len(L.lines_across(np.array([(0, 0), (1, 0), (1, 1), (0, 1)], dtype=float),
                                            np.array([1e6, 0.0]), 0.0)), 0)            # (too many: none)

    def test_bragg_rows_saved_and_drawn(self):
        """The Bragg peaks kept with the lattice (JSON), those that make no sense left out; their rows drawn in their
        colours when Bragg rows is on."""
        import json
        s = L.LatticeSettings(kind="hexagonal", a=1.0, bragg=[(1, 0, (0, 220, 255)), (-1, 2, (255, 70, 255))],
                              rows=False)
        again = L.LatticeSettings.from_dict(json.loads(json.dumps(s.to_dict())))
        self.assertEqual(again, s)
        self.assertEqual(L.LatticeSettings.from_dict({"kind": "square"}).bragg, [])    # (older versions: none)
        self.assertTrue(L.LatticeSettings.from_dict({"kind": "square"}).rows)
        odd = L.LatticeSettings.from_dict({"bragg": [[0, 0, [1, 2, 3]], ["a", 1, [1, 2, 3]], [1, 2], 5,
                                                     [2, -1, [300, -5, 10]]]})
        self.assertEqual(odd.bragg, [(2, -1, (255, 0, 10))])

        def cyan_pixels(settings: L.LatticeSettings) -> int:
            picture = QtGui.QImage(200, 200, QtGui.QImage.Format.Format_RGB32)
            picture.fill(QtGui.QColor(90, 40, 10))
            painter = QtGui.QPainter(picture)
            rect = QtCore.QRectF(0, 0, 200, 200)
            extent = (0.0, 0.0, 10.0, 10.0)
            L.paint_lattice(painter, settings, L.lattice_geometry(settings, extent), L.picture_transform(extent, rect),
                            rect)
            painter.end()
            pixels = np.frombuffer(picture.constBits(), dtype=np.uint8).reshape(200, 200, 4)  # (B, G, R, A)
            return int(np.sum((pixels[..., 2] < 90) & (pixels[..., 1] > 120) & (pixels[..., 0] > 150)))  # (smoothed)

        s = L.LatticeSettings(kind="square", a=1.0, x=5.0, y=5.0, whole=True, bragg=[(1, 0, (0, 220, 255))])
        self.assertGreater(cyan_pixels(s), 500)                                        # 11 rows across the picture
        s.rows = False
        self.assertEqual(cyan_pixels(s), 0)

    def test_find(self):
        """Find (WSxM's Look for): the highest (lowest) point within the distance chosen, to a fraction of a pixel;
        nothing there (no data, Find off): None."""
        rows, cols = np.mgrid[0:40, 0:40]
        peak = np.exp(-((rows - 10.3) ** 2 + (cols - 20.7) ** 2) / (2 * 2.0 ** 2))
        row, col = L.find_extremum(peak, 12.0, 18.0, "maximum", 5)
        self.assertAlmostEqual(row, 10.3, delta=0.1)
        self.assertAlmostEqual(col, 20.7, delta=0.1)
        row, col = L.find_extremum(-peak, 12.0, 18.0, "minimum", 5)
        self.assertAlmostEqual(col, 20.7, delta=0.1)
        self.assertIsNone(L.find_extremum(peak, 12.0, 18.0, "none", 5))
        self.assertIsNone(L.find_extremum(np.full((10, 10), np.nan), 5.0, 5.0, "maximum", 3))
        far = L.find_extremum(peak, 35.0, 5.0, "maximum", 2)  # (the peak out of reach: the highest near the point)
        self.assertLessEqual(math.hypot(far[0] - 35.0, far[1] - 5.0), 2.5 + 0.5)


# ------------------------------------------------------------------------------------------------- on an image
class _Image(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def window(self, dataset=None) -> ImageWindow:
        window = create_data_window(dataset or atoms_image())
        window.resize(700, 650)
        window.show()
        for _ in range(4):
            APP.processEvents()
        self.windows.append(window)
        return window


class HandleTests(_Image):
    def test_handles_and_drag(self):
        """While edited: the centre handle moves the lattice, V1 sets its constant and direction, V2 the second
        vector as its kind allows (rectangular: |V2| along its own direction; oblique: |V2| and the angle, V1 then
        leaving V2 where it is; equal sides: as V1); a drag on a line moves it, elsewhere not."""
        w = self.window()
        layers = w.plot.lattices
        item = layers.add(L.LatticeSettings(kind="rectangular", a=1 * NM, b=2 * NM, x=10 * NM, y=10 * NM))
        layers.edit(item)
        names = {h.handle_name for h in layers._handles}
        self.assertEqual(names, {"centre", "v1", "v2"})
        self.assertTrue(all(h.data(clipboard.HIDDEN_IN_COPIES) for h in layers._handles))  # (not in copies)
        s = item.settings
        layers.set_point("centre", 12 * NM, 11 * NM)
        self.assertEqual((s.x, s.y), (12 * NM, 11 * NM))
        v1 = layers.handle("v1").pos()
        self.assertAlmostEqual(v1.x(), 13 * NM, delta=1e-15)            # (the handles follow)
        layers.set_point("v1", 12 * NM, 13 * NM)                         # V1 straight up, 2 nm: turned by 90°
        self.assertAlmostEqual(s.a, 2 * NM, delta=1e-15)
        self.assertAlmostEqual(s.rotation, 90.0)
        layers.set_point("v2", 12 * NM - 3 * NM, 11 * NM + 0.4 * NM)     # rectangular: |V2| along −X only
        self.assertAlmostEqual(s.b, 3 * NM, delta=1e-15)
        self.assertAlmostEqual(s.rotation, 90.0)
        s.kind = "oblique"
        s.gamma = 90.0
        layers.set_point("v2", 12 * NM + 1 * NM, 11 * NM + 1 * NM)       # oblique: |V2| and its direction
        self.assertAlmostEqual(s.b, math.sqrt(2) * NM, delta=1e-15)
        self.assertAlmostEqual(s.rotation + s.gamma, 45.0)
        layers.set_point("v1", 12 * NM + 1 * NM, 11 * NM)                # V1 along +X: V2 stays where it is
        self.assertAlmostEqual(s.rotation, 0.0)
        self.assertAlmostEqual(s.gamma, 45.0)
        s.kind = "hexagonal"
        layers.set_point("v2", 12 * NM, 11 * NM + 1.5 * NM)              # equal sides: V2 turns and sizes it all
        self.assertAlmostEqual(s.a, 1.5 * NM, delta=1e-15)
        self.assertAlmostEqual(s.rotation, 30.0)
        self.assertEqual(s.material, "")

        class Drag:  # (pyqtgraph's drag event: from a site of the lattice, then 2 nm to the right)
            def __init__(self, start, end, finish):
                self.start, self.end, self.finish = start, end, finish
                self.accepted = None

            def button(self):
                return QtCore.Qt.MouseButton.LeftButton

            def isStart(self):  # noqa: N802
                return True

            def isFinish(self):  # noqa: N802
                return self.finish

            def buttonDownPos(self):  # noqa: N802
                return self.start

            def pos(self):
                return self.end

            def accept(self):
                self.accepted = True

            def ignore(self):
                self.accepted = False

        APP.processEvents()
        site = item.geometry().sites[0]
        before = (s.x, s.y)
        drag = Drag(QtCore.QPointF(*site), QtCore.QPointF(site[0] + 2 * NM, site[1]), True)
        item.mouseDragEvent(drag)
        self.assertTrue(drag.accepted)
        self.assertAlmostEqual(s.x - before[0], 2 * NM, delta=1e-15)
        away = Drag(QtCore.QPointF(0.5 * NM, 19.5 * NM), QtCore.QPointF(3 * NM, 19.5 * NM), True)  # (no line there)
        s.circles = s.dots = False
        item.mouseDragEvent(away)
        self.assertFalse(away.accepted)                                  # (the view pans instead)
        layers.edit(None)
        self.assertEqual(layers._handles, [])
        self.assertFalse(item.editing)
        drag = Drag(QtCore.QPointF(s.x, s.y), QtCore.QPointF(s.x + NM, s.y), True)
        item.mouseDragEvent(drag)                                         # (not edited: not dragged)
        self.assertFalse(drag.accepted)

    def test_find_puts_the_lattice_on_the_atoms(self):
        """The user's way: Find on maxima, the centre and the tips of V1 and V2 let go near three atoms — the lattice
        then is the atoms' (its constant to 1 %, its direction to 1°)."""
        w = self.window()
        layers = w.plot.lattices
        item = layers.add(L.LatticeSettings(kind="hexagonal", a=1.15 * NM, rotation=5.0, x=11.0 * NM, y=9.5 * NM,
                                            look="maximum", look_radius=6))
        layers.edit(item)
        for name in ("centre", "v1", "v2"):
            layers._handle_let_go(layers.handle(name))
        s = item.settings
        self.assertAlmostEqual(s.a, ATOM_A, delta=0.01 * ATOM_A)
        self.assertAlmostEqual(((s.rotation - ATOM_TURN + 30) % 60) - 30, 0.0, delta=1.0)
        sites = L.lattice_geometry(s, w.plot.extent).sites
        atoms = L.lattice_geometry(L.LatticeSettings(a=ATOM_A, rotation=ATOM_TURN, x=ATOM_CENTRE[0], y=ATOM_CENTRE[1],
                                                     cells=3), w.plot.extent).sites
        gaps = np.min(np.hypot(sites[:, None, 0] - atoms[None, :, 0], sites[:, None, 1] - atoms[None, :, 1]), axis=1)
        self.assertLess(np.median(gaps), 0.05 * ATOM_A)                  # (every site on an atom)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = main_module.MainWindow()
        self.main.resize(1300, 850)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def image(self, dataset=None):
        window = self.main.add_data_window(dataset or atoms_image())
        window.resize(700, 650)
        for _ in range(4):
            APP.processEvents()
        return window.widget()

    def test_lattice_button_and_window(self):
        """Process ▸ Lattice and its button (after Measure data): on image windows only; it opens the Lattice window
        with a hexagonal lattice at the centre of the image; the window's values change the lattice (a material too),
        Add / Remove, Alt + arrow keys; closed: the lattice stays, without its handles."""
        main = self.main
        action = main.process_actions["lattice"]
        actions = main.image_toolbar.actions() + main.image_toolbar_2.actions()
        tools = [a for group in main.image_rows.groups for a in group]
        self.assertEqual(tools.index(action), tools.index(main.process_actions["measure_data"]) + 1)
        self.assertFalse(action.icon().isNull())
        self.assertEqual(action.iconText(), "Lattice")
        main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "s.dat"))[0])     # curves: no lattice
        APP.processEvents()
        self.assertFalse(action.isEnabled())
        self.assertIsNone(main.lattice_dialog())
        widget = self.image()
        main._update_process_actions()
        self.assertTrue(action.isEnabled())
        self.assertIn(action, actions + tools)
        dialog = main.lattice_dialog()
        self.assertIsInstance(dialog, L.LatticeDialog)
        layers = widget.plot.lattices
        self.assertEqual(len(layers.items), 1)
        s = layers.items[0].settings
        x0, y0, w, h = widget.plot.extent
        self.assertEqual((s.kind, s.x, s.y), ("hexagonal", x0 + w / 2, y0 + h / 2))
        self.assertIs(layers.edited, layers.items[0])                        # (its handles on the image)
        self.assertIs(main.lattice_dialog(), dialog)                         # (again: the same window)
        self.assertEqual(dialog.unit, "nm")
        dialog.spin_a.setValue(0.75)
        self.assertAlmostEqual(s.a, 0.75 * NM, delta=1e-16)
        dialog.spin_rotation.setValue(15.0)
        self.assertAlmostEqual(s.rotation, 15.0)
        dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("rectangular"))
        self.assertEqual(s.kind, "rectangular")
        self.assertTrue(dialog.spin_b.isEnabled())
        self.assertAlmostEqual(s.b, s.a)                                     # (V2 as V1 at first)
        dialog.set_material("Si(100)-(2×1)")
        self.assertEqual((s.kind, s.material), ("rectangular", "Si(100)-(2×1)"))
        self.assertAlmostEqual(s.a, 0.768 * NM, delta=1e-15)
        self.assertAlmostEqual(s.b, 0.384 * NM, delta=1e-15)
        self.assertAlmostEqual(s.rotation, 15.0)                             # (kept)
        dialog.check_lines.setChecked(True)                                  # (another value: the material stays)
        self.assertEqual(s.material, "Si(100)-(2×1)")
        self.assertAlmostEqual(s.a, 0.768 * NM, delta=1e-18)                 # (not rounded by the box's decimals)
        dialog.radio_whole.setChecked(True)
        self.assertTrue(s.whole)
        self.assertIn("Nearest neighbours: 0.384 nm", dialog.info.text())
        before = s.x
        dialog.nudge(1, 0)                                                   # Alt + Right: one pixel
        self.assertAlmostEqual(s.x - before, w / widget.plot.data.shape[1], delta=1e-18)
        second = dialog.add_lattice()                                        # Add: another, in the next colour
        self.assertEqual(len(layers.items), 2)
        self.assertIs(layers.edited, second)
        self.assertNotEqual(second.settings.colour, s.colour)
        dialog.remove_lattice()
        self.assertEqual(len(layers.items), 1)
        self.assertIs(layers.edited, layers.items[0])
        dialog.close()
        APP.processEvents()
        self.assertEqual(len(layers.items), 1)                               # closed: the lattice stays...
        self.assertIsNone(layers.edited)                                     # ...without its handles
        self.assertEqual(layers._handles, [])

    def test_kept_with_the_window_and_in_its_copies(self):
        """The lattices kept with the window (a copy of it, a session: there again; another frame: not) and drawn in
        its copies and pictures — not their handles; hidden: not."""
        widget = self.image()
        plot = widget.plot
        layers = plot.lattices
        item = layers.add(L.LatticeSettings(kind="square", a=2 * NM, x=10 * NM, y=10 * NM, whole=True, lines=True,
                                            colour=(0, 255, 0), circles=False, dots=False, width=3.0))
        layers.edit(item)
        state = widget.view_state()
        self.assertIn("lattices", state["map"])
        again = self.image()
        again.apply_view_state(state)
        restored = again.plot.lattices.items
        self.assertEqual([i.settings for i in restored], [item.settings])
        self.assertIsNone(again.plot.lattices.edited)                       # (restored without handles)
        other = self.image(atoms_image(size=10 * NM, pixels=100))           # another frame: not there
        other.apply_view_state(state)
        self.assertEqual(other.plot.lattices.items, [])

        def green(image: QtGui.QImage) -> int:
            array = image.convertToFormat(QtGui.QImage.Format.Format_RGB32)
            pixels = np.frombuffer(array.constBits(), np.uint8).reshape(array.height(), array.bytesPerLine())
            pixels = pixels[:, :array.width() * 4].reshape(array.height(), array.width(), 4)
            b, g, r = pixels[..., 0].astype(int), pixels[..., 1].astype(int), pixels[..., 2].astype(int)
            return int(np.sum((g > 200) & (r < 80) & (b < 80)))

        copy = plot.map_image()
        self.assertGreater(green(copy), 1000)                               # (the lines of the lattice)
        item.settings.shown = False
        self.assertEqual(green(plot.map_image()), 0)
        item.settings.shown = True
        with clipboard.export_look(plot):                                   # (copies of the plot with its axes)
            self.assertFalse(any(h.isVisible() for h in layers._handles))
        self.assertTrue(all(h.isVisible() for h in layers._handles))
        parts, _size, _image = plot.vector_map()                            # (vector copies of the map alone)
        self.assertTrue(any(b"<path" in svg or b"<polyline" in svg for svg, _clip in parts))


if __name__ == "__main__":
    unittest.main()
