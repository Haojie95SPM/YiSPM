# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The axes of the data browser's previews (user's wish): curves, lines and grids drawn inside their axes — names,
units, the numbers at their ends —; images and small previews without."""

from __future__ import annotations

import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from yispm.core.data import Axis, Channel, GridData, SpectrumData  # noqa: E402
from yispm.gui import thumbnails  # noqa: E402
from yispm.gui.preview_cache import CACHE_FORMAT  # noqa: E402


def dark_pixels(image: QtGui.QImage, x0: int, y0: int, x1: int, y1: int) -> int:
    """Pixels of the axes' colour (dark grey: lines and texts) in a part of ``image``."""
    count = 0
    for x in range(max(x0, 0), min(x1, image.width())):
        for y in range(max(y0, 0), min(y1, image.height())):
            colour = QtGui.QColor(image.pixel(x, y))
            if max(colour.red(), colour.green(), colour.blue()) < 140 and abs(colour.red() - colour.blue()) < 40:
                count += 1
    return count


def spectrum() -> SpectrumData:
    bias = np.linspace(-1.0, 1.0, 101)
    return SpectrumData(name="s", source_path=Path("s.dat"), source_format="test",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=2.25e-12 + 3e-11 * bias ** 2)],
                        x=Axis(name="Bias calc", unit="V", values=bias))


class PreviewAxesTests(unittest.TestCase):
    def test_numbers_with_their_prefix(self):
        self.assertEqual(thumbnails._ends((2.25e-12, 3.5e-11), "A"), ("2.25", "35", "pA"))
        self.assertEqual(thumbnails._ends((-1.0, 1.0), "V"), ("-1", "1", "V"))
        self.assertEqual(thumbnails._ends((-0.002, 0.002), "V"), ("-2", "2", "mV"))
        self.assertEqual(thumbnails._ends((0.0, 64.0), ""), ("0", "64", ""))
        self.assertEqual(thumbnails._label("LI Demod 1 X", "pA"), "LI Demod 1 X [pA]")
        plot, texts = thumbnails._axes_layout(thumbnails.Axes("Bias calc", "V", (-1.0, 1.0), "LI Demod 1 X", "A",
                                                              (2.25e-12, 3.5e-11)), 256)
        self.assertEqual((texts["x_label"], texts["y_label"]), ("Bias calc [V]", "LI Demod 1 X [pA]"))
        self.assertGreater(plot.left(), 10)                               # (room for the numbers and the name)
        self.assertLess(plot.bottom(), 256 - 10)
        self.assertGreater(plot.width(), 150)                             # (the curve still large)

    def test_curve_drawn_inside_its_axes(self):
        ds = spectrum()
        image = thumbnails._draw_spectrum(ds, ds.channels[0], 256)
        plot, _texts = thumbnails._axes_layout(thumbnails.Axes("Bias calc", "V", (-1, 1), "LI Demod 1 X", "A",
                                                               (2.25e-12, 3.225e-11)), 256)
        left, bottom = int(plot.left()), int(plot.bottom())
        self.assertGreater(dark_pixels(image, 0, 0, left, 256), 40)       # the Y axis: its line, numbers, name
        self.assertGreater(dark_pixels(image, 0, bottom + 1, 256, 256), 40)  # the X axis below the plot
        small = thumbnails._draw_spectrum(ds, ds.channels[0], 64)         # a small preview: the curve alone
        self.assertEqual(dark_pixels(small, 0, 0, 64, 64), 0)

    def test_grid_and_line_framed(self):
        cube = np.random.default_rng(0).normal(size=(8, 8, 5))
        grid = GridData(name="g", source_path=Path("g.3ds"), source_format="test",
                        channels=[Channel(name="dI/dV", unit="S", data=cube)],
                        sweep=Axis(name="Bias", unit="V", values=np.linspace(-0.5, 0.5, 5)), x_size=20e-9,
                        y_size=20e-9)
        axes = thumbnails._map_axes(grid)
        self.assertEqual((axes.x_name, axes.x_unit, axes.x_range), ("X", "m", (0.0, 20e-9)))
        self.assertEqual((axes.y_name, axes.y_range), ("Y", (0.0, 20e-9)))
        line = GridData(name="l", source_path=Path("l.3ds"), source_format="test",
                        channels=[Channel(name="dI/dV", unit="S", data=cube[:1])],
                        sweep=Axis(name="Bias", unit="V", values=np.linspace(-0.5, 0.5, 5)), x_size=7e-9)
        axes = thumbnails._map_axes(line)
        self.assertEqual((axes.x_name, axes.x_range, axes.y_name, axes.y_unit, axes.y_range),
                         ("Distance", (0.0, 7e-9), "Bias", "V", (-0.5, 0.5)))
        picture = QtGui.QImage(64, 64, QtGui.QImage.Format.Format_RGB32)
        picture.fill(QtGui.QColor(250, 200, 100))
        framed = thumbnails._framed_map(picture, axes, 256)
        self.assertEqual((framed.width(), framed.height()), (256, 256))
        self.assertGreater(dark_pixels(framed, 0, 0, 40, 256), 40)       # numbers and name of the sweep
        self.assertEqual(QtGui.QColor(framed.pixel(128, 100)).getRgb()[:3], (250, 200, 100))  # the map inside
        self.assertGreaterEqual(CACHE_FORMAT, 2)                          # (the previews kept on disk: drawn again)


if __name__ == "__main__":
    unittest.main()
