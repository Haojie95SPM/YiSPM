# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Polygon zoom (Process ▸ Polygon Zoom, in the Zoom button's list): a part of the image in a shape — circle,
ellipse, rectangle, regular polygon, star — opened in a new window, the pixels outside without data (or zero, or the
mean inside); the shapes' geometry (:mod:`yispm.processing.shapes`)."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import GridWindow  # noqa: E402
from yispm.gui.movie import MovieWindow  # noqa: E402
from yispm.gui.shape_zoom import ShapeZoomDialog  # noqa: E402
from yispm.processing.movie import make_movie  # noqa: E402
from yispm.processing.shapes import Shape, corners, describe, fill_outside, inside, pixel_mask  # noqa: E402

from .test_centred_zoom import grid_data, line_data  # noqa: E402
from .test_zoom import at, image, send, surface  # noqa: E402  (a 60 × 40 px image of 0.1 nm pixels)

PRESS, MOVE, RELEASE = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseMove,
                        QtCore.QEvent.Type.MouseButtonRelease)


class ShapeTests(unittest.TestCase):
    """The shapes: the pixels they take (as many as their areas), their corners, the values outside."""

    XS = np.arange(200) + 0.5          # (the centres of 200 columns, X rising)
    YS = np.arange(200)[::-1] + 0.5    # (… of 200 rows, the first on top: Y falling)

    def taken(self, shape: Shape) -> int:
        region, mask = pixel_mask(shape, self.XS, self.YS)
        return int(mask.sum())

    def test_areas(self):
        for shape, area in ((Shape("circle", 100, 100, radius=50), math.pi * 50 ** 2),
                            (Shape("ellipse", 100, 100, a=60, b=30, angle=30), math.pi * 60 * 30),
                            (Shape("rectangle", 100, 100, width=80, height=40, angle=90), 80 * 40),
                            (Shape("polygon", 100, 100, radius=40, sides=6), 3 * math.sqrt(3) / 2 * 40 ** 2),
                            (Shape("star", 100, 100, radius=60, sides=5, inner=0.5), 5 * 60 * 30 * math.sin(math.pi / 5))):
            with self.subTest(kind=shape.kind):
                self.assertAlmostEqual(self.taken(shape) / area, 1.0, delta=0.01)
        square = Shape("polygon", 100, 100, radius=50 * math.sqrt(2), sides=4)   # a square, sides along X and Y
        self.assertEqual(pixel_mask(square, self.XS, self.YS)[0], [50, 150, 50, 150])
        self.assertEqual(self.taken(square), 100 * 100)

    def test_corners_and_inside(self):
        triangle = corners(Shape("polygon", 0, 0, radius=1, sides=3))
        np.testing.assert_allclose(triangle[1], [0, 1], atol=1e-12)               # its tip up, standing on a side
        np.testing.assert_allclose(corners(Shape("star", 0, 0, radius=1, sides=5))[0], [0, 1], atol=1e-12)
        star = Shape("star", 0, 0, radius=1, sides=5, inner=0.4)
        self.assertTrue(inside(star, 0.0, 0.0))
        self.assertTrue(inside(star, 0.0, 0.9))                                    # in a tip
        self.assertFalse(inside(star, 0.0, -0.6))                                  # between two tips
        turned = Shape("rectangle", 0, 0, width=4, height=1, angle=90)
        self.assertTrue(inside(turned, 0.0, 1.8) and not inside(turned, 1.8, 0.0))

    def test_outside_and_words(self):
        data = np.arange(12.0).reshape(3, 4)
        mask = np.zeros((3, 4), dtype=bool)
        mask[1, 1:3] = True
        self.assertTrue(np.isnan(fill_outside(data, mask, "none")[0, 0]))
        self.assertEqual(fill_outside(data, mask, "mean")[0, 0], 5.5)
        self.assertEqual(fill_outside(data, mask, "zero")[2, 3], 0.0)
        np.testing.assert_array_equal(fill_outside(data, mask, "none")[1, 1:3], [5.0, 6.0])  # inside: kept
        cube = np.ones((3, 4, 5))                                                   # spectra: each one whole
        self.assertEqual(int(np.isnan(fill_outside(cube, mask)).sum()), 10 * 5)
        self.assertEqual(describe(Shape("polygon", 1e-8, 2e-8, radius=5e-9, sides=6, angle=15), "m"),
                         "regular polygon, 6 sides, radius 5 nm, turned by 15°, about (10 nm, 20 nm)")


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1300, 900)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def open(self, dataset):
        window = self.main.add_data_window(dataset)
        self.main.mdi.setActiveSubWindow(window)
        APP.processEvents()
        return window.widget()

    def test_polygon_zoom_of_an_image(self):
        main = self.main
        widget = self.open(image(surface()))
        widget.apply_step("plane")
        action = main.process_actions["polygon_zoom"]
        self.assertIn(action, main.centred_zoom_button.menu().actions())     # in the Centred zoom button's list
        self.assertFalse(action.icon().isNull())
        action.trigger()
        dialog = main._shape_zoom
        self.assertIsInstance(dialog, ShapeZoomDialog)
        shape = dialog.shape()
        self.assertEqual((shape.kind, round(shape.cx, 12), round(shape.cy, 12)), ("circle", 3e-9, 2e-9))
        self.assertAlmostEqual(shape.radius, 1e-9)                             # (half the smaller side wide)
        self.assertTrue(dialog.spin_radius.isVisible() and not dialog.spin_sides.isVisible())
        dialog.set_kind("polygon")                                             # its own numbers shown
        self.assertTrue(dialog.spin_sides.isVisible() and dialog.spin_angle.isVisible())
        self.assertFalse(dialog.spin_a.isVisible())
        dialog.set_shape(Shape("ellipse", 3e-9, 2e-9, a=1.5e-9, b=0.8e-9, angle=20))
        curve = dialog._items[1]
        x, y = curve.getData()                                                  # drawn on the image
        self.assertAlmostEqual(float(np.mean(x[:-1])), 3e-9, delta=1e-11)
        region, mask, cut = dialog.region_mask()
        self.assertFalse(cut)
        before = len(main.data_windows())
        dialog.apply()
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "lattice (ellipse zoom)")
        row0, row1, col0, col1 = region
        data, source = new.processed_data(), widget.processed_data()[row0:row1, col0:col1]
        self.assertEqual(data.shape, mask.shape)
        np.testing.assert_allclose(data[mask], source[mask])                    # inside: the image as displayed
        self.assertTrue(np.isnan(data[~mask]).all())                            # outside: no data
        self.assertIn("ellipse, semi-axes", new.dataset.channels[0].meta["Processing"])
        dialog.combo_fill.setCurrentIndex(dialog.combo_fill.findData("mean"))  # the mean inside, outside
        dialog.apply(close=True)
        APP.processEvents()
        filled = main.data_windows()[-1].widget().processed_data()
        self.assertAlmostEqual(float(filled[~mask][0]), float(np.mean(source[mask])), delta=1e-15)
        self.assertIsNone(main._shape_zoom)                                     # OK: the window closed
        self.assertEqual(widget.history, ["plane"])                             # the image is not changed

    def test_dragged_and_resized_on_the_image(self):
        main = self.main
        widget = self.open(image(surface()))
        main.process_actions["polygon_zoom"].trigger()
        dialog = main._shape_zoom
        plot = widget.plot
        dialog.set_shape(Shape("circle", 3e-9, 2e-9, radius=1e-9))
        send(plot, MOVE, *at(30, 20), button=QtCore.Qt.MouseButton.NoButton)
        self.assertEqual(plot.viewport().cursor().shape(), QtCore.Qt.CursorShape.SizeAllCursor)  # inside: moves
        send(plot, PRESS, *at(30, 20))
        send(plot, MOVE, *at(35, 18))                                           # 0.5 nm right, 0.2 nm up
        send(plot, RELEASE, *at(35, 18))
        shape = dialog.shape()
        self.assertAlmostEqual(shape.cx, 3.5e-9, delta=2e-11)
        self.assertAlmostEqual(shape.cy, 2.2e-9, delta=2e-11)
        edge = (45, 18)                                                         # (its edge: 1 nm to the right)
        send(plot, MOVE, *at(*edge), button=QtCore.Qt.MouseButton.NoButton)
        self.assertEqual(plot.viewport().cursor().shape(), QtCore.Qt.CursorShape.SizeFDiagCursor)
        send(plot, PRESS, *at(*edge))
        send(plot, MOVE, *at(50, 18))                                           # 1.5 nm from the centre
        send(plot, RELEASE, *at(50, 18))
        self.assertAlmostEqual(dialog.shape().radius, 1.5e-9, delta=3e-11)    # larger about its centre
        self.assertAlmostEqual(dialog.shape().cx, 3.5e-9, delta=2e-11)
        send(plot, PRESS, *at(2, 2))                                            # elsewhere: the image's own
        send(plot, RELEASE, *at(2, 2))
        self.assertAlmostEqual(dialog.shape().cx, 3.5e-9, delta=2e-11)
        dialog.set_shape(Shape("circle", 0.2e-9, 2e-9, radius=1e-9))           # beyond the image: cut there
        self.assertTrue(dialog.region_mask()[2])
        self.assertFalse(dialog.warning.isHidden())
        dialog.set_shape(Shape("circle", 3e-9, 2e-9, radius=0.04e-9))          # too small: nothing to zoom
        self.assertIsNone(dialog.apply())
        dialog.close()
        APP.processEvents()
        self.assertFalse(any(item in plot.plot.vb.addedItems for item in dialog._items))  # its drawing gone

    def test_movies_and_grids(self):
        main = self.main
        frames = [image(surface(k), f"frame {k}") for k in range(3)]
        movie = self.open(make_movie(frames, "MOVIE", Path("MOVIE.mpp")))
        self.assertIsInstance(movie, MovieWindow)
        main.process_actions["polygon_zoom"].trigger()
        dialog = main._shape_zoom
        dialog.apply(close=True)
        APP.processEvents()
        zoomed = main.data_windows()[-1].widget()
        self.assertIsInstance(zoomed, MovieWindow)                              # every frame, a new movie
        self.assertEqual(zoomed.frame_count(), 3)
        self.assertTrue(all(np.isnan(c.data).any() for c in zoomed.dataset.channels))
        grid = self.open(grid_data())
        self.assertTrue(main.process_actions["polygon_zoom"].isEnabled())
        main.process_actions["polygon_zoom"].trigger()
        dialog = main._shape_zoom
        self.assertFalse(dialog.combo_fill.isEnabled())                         # spectra: no data outside
        dialog.set_shape(Shape("circle", 2e-9, 1.6e-9, radius=1.3e-9))
        region, mask, _cut = dialog.region_mask()
        dialog.apply(close=True)
        APP.processEvents()
        new = main.data_windows()[-1].widget()
        self.assertIsInstance(new, GridWindow)
        cube = new.dataset.channels[0].data
        self.assertEqual(cube.shape[:2], mask.shape)
        self.assertTrue(np.isnan(cube[~mask]).all() and np.isfinite(cube[mask]).all())
        self.assertIsNotNone(grid)

    def test_not_for_lines_nor_mixed_units(self):
        main = self.main
        self.open(line_data())
        self.assertFalse(main.process_actions["polygon_zoom"].isEnabled())     # a line map: Zoom, Centred zoom
        self.assertIsNone(main.polygon_zoom())
        z = surface()
        mixed = ImageData(name="gate map", source_path=Path("gate map"), source_format="test", x_size=1.0, y_size=1.0,
                          channels=[Channel(name="dI/dV", unit="S", data=z)],
                          axes=[Axis(name="Bias", unit="V", values=np.linspace(-1, 1, z.shape[1])),
                                Axis(name="Gate", unit="V·s", values=np.linspace(0, 1, z.shape[0]))])
        self.open(mixed)
        self.assertIsNone(main.polygon_zoom())                                  # X and Y in two units
        self.assertIn("not in one unit", main.statusBar().currentMessage())


if __name__ == "__main__":
    unittest.main()
