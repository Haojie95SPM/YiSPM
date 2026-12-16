# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the scale bar on images (Show scale bar, Edit scale bar)."""

from __future__ import annotations

import json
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

from yispm.core.data import Axis, Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui import scale_bar  # noqa: E402
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.gui.scale_bar import (DESIGNS, ScaleBarDialog, ScaleBarSettings, new_scale_bar,  # noqa: E402
                                 paint_scale_bar, paint_scale_bar_along, save_default_design)
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


def dark_image(name: str = "dark") -> ImageData:
    """A dark, smooth 14 nm × 14 nm image (the white bar stands out)."""
    z = np.tile(np.linspace(0.0, 1e-11, 100), (100, 1))
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=14e-9, y_size=14e-9,
                     channels=[Channel(name="Z", unit="m", data=z)])


def drawn_pixels(image: QtGui.QImage, background: QtGui.QColor) -> int:
    """The pixels clearly unlike the ``background`` colour — every one (a thin line is a single row of pixels), however
    smoothly its edges are drawn (text: as each system draws it)."""
    rgb = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    rows = np.frombuffer(rgb.constBits(), np.uint8, count=rgb.sizeInBytes()).reshape(rgb.height(), rgb.bytesPerLine())
    pixels = rows[:, :3 * rgb.width()].reshape(rgb.height(), rgb.width(), 3).astype(int)
    unlike = np.abs(pixels - [background.red(), background.green(), background.blue()]).max(axis=2)
    return int((unlike > 60).sum())


def white_pixels(image: QtGui.QImage, region: QtCore.QRect | None = None) -> int:
    region = region or image.rect()
    count = 0
    for y in range(region.top(), region.bottom() + 1, 2):
        for x in range(region.left(), region.right() + 1, 2):
            colour = image.pixelColor(x, y)
            count += colour.red() > 240 and colour.green() > 240 and colour.blue() > 240
    return count


class SettingsTests(unittest.TestCase):
    def test_length_place_and_round_trip(self):
        s = ScaleBarSettings()
        self.assertTrue(s.show)
        self.assertAlmostEqual(s.bar_length(14e-9), 2.8e-9)                  # 20 % of the width
        self.assertAlmostEqual(s.bar_length(13.9543e-9), 2.8e-9)             # rounded: "2.8 nm", not 2.79
        self.assertAlmostEqual(s.bar_length(0.5e-6), 0.1e-6)
        s.measure, s.length = "length", 5e-9
        self.assertAlmostEqual(s.bar_length(14e-9), 5e-9)
        s.placed("top-right", 14e-9)
        self.assertAlmostEqual(s.x + 5 / 14, 1 - 0.04)                       # its right end at the margin
        x, y = s.x, s.y
        s.placed("down-left", 14e-9)                                          # one step
        self.assertAlmostEqual((s.x, s.y), (x - 0.02, y - 0.02))
        for _ in range(100):
            s.placed("left", 14e-9)
        self.assertEqual(s.x, 0.0)                                            # never out of the image
        s.placed("centre", 14e-9)
        self.assertAlmostEqual(s.x + 5 / 28, 0.5)
        self.assertEqual(ScaleBarSettings.from_dict(json.loads(json.dumps(s.to_dict()))), s)
        self.assertEqual(ScaleBarSettings.from_dict({"measure": "inches", "colour": "red"}).measure, "percent")

    def test_painting(self):
        image = QtGui.QImage(400, 400, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor("black"))
        painter = QtGui.QPainter(image)
        paint_scale_bar(painter, QtCore.QRectF(0, 0, 400, 400), 14e-9, "m", ScaleBarSettings())
        painter.end()
        bottom_left = QtCore.QRect(0, 280, 200, 120)
        self.assertGreater(white_pixels(image, bottom_left), 60)              # bar, ticks and "2.8 nm"
        self.assertEqual(white_pixels(image, QtCore.QRect(200, 0, 200, 280)), 0)  # nothing elsewhere
        red = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
        red.fill(QtGui.QColor("black"))
        painter = QtGui.QPainter(red)
        paint_scale_bar(painter, QtCore.QRectF(0, 0, 400, 400), 14e-9, "m",
                        ScaleBarSettings(default_colour=False, colour=(255, 0, 0)))
        painter.end()
        self.assertEqual(white_pixels(red), 0)
        hidden = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
        hidden.fill(QtGui.QColor("black"))
        painter = QtGui.QPainter(hidden)
        paint_scale_bar(painter, QtCore.QRectF(0, 0, 400, 400), 14e-9, "m", ScaleBarSettings(show=False))
        painter.end()
        self.assertEqual(white_pixels(hidden), 0)

    def test_designs(self):
        """(user's wish) Several designs, a single line by default; each drawn whole inside the image."""
        s = ScaleBarSettings()
        self.assertEqual((s.style, s.label), ("line", "above"))
        self.assertEqual(s.design_key(), "line")
        drawn = {}
        background = QtGui.QColor(90, 40, 10)                                 # (a box: dark, not black)
        for key, (_name, _tip, design) in DESIGNS.items():
            s = ScaleBarSettings()
            s.set_design(design)
            self.assertEqual(s.design_key(), key)
            for corner in ("bottom-left", "top-right", "bottom-right"):
                s.placed(corner, 14e-9)
                image = QtGui.QImage(400, 400, QtGui.QImage.Format.Format_RGB32)
                image.fill(background)
                painter = QtGui.QPainter(image)
                paint_scale_bar(painter, QtCore.QRectF(50, 50, 300, 300), 14e-9, "m", s)
                painter.end()
                outside = sum(white_pixels(image, r) for r in (QtCore.QRect(0, 0, 400, 49), QtCore.QRect(0, 351, 400, 49),
                                                               QtCore.QRect(0, 0, 49, 400), QtCore.QRect(351, 0, 49, 400)))
                self.assertEqual(outside, 0, f"{key} in the {corner} corner: drawn out of the image")
                if corner == "bottom-left":
                    drawn[key] = image
            self.assertGreater(drawn_pixels(drawn[key], background), 15, key)
        bare = drawn_pixels(drawn["bar_only"], background)
        self.assertGreater(drawn_pixels(drawn["line"], background), bare)   # + its length
        self.assertGreater(drawn_pixels(drawn["bold"], background), drawn_pixels(drawn["line"], background))  # bold
        def shaded(key: str, below: int) -> int:
            return sum(drawn[key].pixelColor(x, y).red() < below for x in range(50, 200, 3) for y in range(250, 350, 3))

        self.assertGreater(shaded("boxed", 60), 20)                           # the box: darker than the image
        self.assertEqual(shaded("boxed", 20), 0)                              # (see-through)
        self.assertGreater(shaded("solid_box", 20), 20)                       # solid: black
        self.assertEqual((shaded("line", 60), shaded("segments", 60)), (0, 0))  # (pieces: no black parts)
        # dashed, dotted, in pieces: gaps along the bar, its two ends drawn (the length marked)
        for key in ("dashed", "dotted", "segments"):
            s = ScaleBarSettings()
            s.set_design(DESIGNS[key][2])
            s.placed("bottom-left", 14e-9)
            image = QtGui.QImage(300, 300, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor("black"))
            painter = QtGui.QPainter(image)
            paint_scale_bar(painter, QtCore.QRectF(0, 0, 300, 300), 14e-9, "m", s)
            painter.end()
            row = round(300 - s.y * 300)  # (along: the label may move it sideways to keep it in the image)
            lit = [image.pixelColor(x, row).red() > 128 for x in range(300)]
            ends = [x for x, on in enumerate(lit) if on]
            self.assertAlmostEqual(ends[-1] - ends[0] + 1, 60, delta=3, msg=key)   # from end to end: 2.8 nm
            changes = sum(a != b for a, b in zip(lit[ends[0]:ends[-1] + 1], lit[ends[0] + 1:ends[-1] + 1]))
            self.assertGreaterEqual(changes, 4, key)                          # two gaps at least
        # stored and read back; unknown values: the program's; any font
        s = ScaleBarSettings()
        s.set_design(DESIGNS["outlined"][2])
        s.italic, s.box_opacity, s.font = True, 0.8, "Calibri"
        self.assertEqual(ScaleBarSettings.from_dict(json.loads(json.dumps(s.to_dict()))), s)
        odd = ScaleBarSettings.from_dict({"style": "zigzag", "label": "inside", "font": "Comic Sans MS",
                                          "thickness": 1e9, "box_opacity": -3})
        self.assertEqual((odd.style, odd.label, odd.font, odd.thickness, odd.box_opacity),
                         ("line", "above", "Comic Sans MS", 10.0, 0.05))
        self.assertEqual(ScaleBarSettings.from_dict({"font": "sans"}).font, "Arial")   # (the former names)
        self.assertEqual(ScaleBarSettings.from_dict({"font": "serif"}).font, "Times New Roman")
        self.assertEqual(ScaleBarSettings.from_dict({"percent": 30}).style, "line")  # (saved before the designs)

    def test_drawn_along_in_any_design(self):
        """The 3D view: the bar between two points, turned with them, in its design."""
        for key, (_name, _tip, design) in DESIGNS.items():
            s = ScaleBarSettings()
            s.set_design(design)
            image = QtGui.QImage(300, 200, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor("black"))
            painter = QtGui.QPainter(image)
            paint_scale_bar_along(painter, QtCore.QPointF(60, 150), QtCore.QPointF(200, 120), 5e-9, "m",
                                  QtGui.QColor("white"), 14.0, s)
            painter.end()
            self.assertGreater(white_pixels(image), 10, key)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()

    def show(self, dataset):
        window = create_data_window(dataset)
        window.resize(700, 600)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def test_shown_at_first_on_images_and_in_copies(self):
        window = self.show(dark_image())
        plot = window.plot
        self.assertTrue(plot.scale_bar is not None and plot.scale_bar.show)
        copy = plot.map_image()                                               # Edit ▸ Copy, Save As: with the bar
        corner = QtCore.QRect(0, copy.height() * 2 // 3, copy.width() // 2, copy.height() // 3)
        self.assertGreater(white_pixels(copy, corner), 50)
        screen = plot.grab().toImage()                                        # on the screen, at the bottom left
        image_area = plot.mapFromScene(plot.image.mapRectToScene(plot.image.boundingRect())).boundingRect()
        lower_left = QtCore.QRect(image_area.left(), image_area.center().y() + image_area.height() // 4,
                                  image_area.width() // 2, image_area.height() // 4)
        self.assertGreater(white_pixels(screen, lower_left), 20)
        settings = plot.scale_bar.copy()
        settings.show = False
        plot.set_scale_bar(settings)
        self.assertLess(white_pixels(plot.map_image(), corner), 5)
        state = json.loads(json.dumps(window.view_state()))                    # copied / saved with the window
        other = ImageWindow(dark_image("other"))
        other.apply_view_state(state)
        self.assertFalse(other.plot.scale_bar.show)
        other.deleteLater()

    def test_on_every_image_and_map(self):
        """Shown on every image and map (user's wish), measuring the X axis in its unit."""
        tmp = tempfile.TemporaryDirectory()
        grid_path, _ = sf.write_nanonis_3ds(Path(tmp.name) / "grid.3ds")
        grid = self.show(load_file(grid_path)[0])
        self.assertTrue(grid.map_plot().scale_bar.show)                       # a grid map
        grid.map_plot().grab()                                                # drawn (this crashed once)
        from yispm.io.createc import read_vert_line
        line = self.show(read_vert_line(sf.write_createc_line(Path(tmp.name), n=5)))
        self.assertTrue(line.map_plot().scale_bar.show)                       # a line map: along the line
        line.map_plot().grab()
        curves = ImageData(name="curves", source_path=Path("c"), source_format="test", x_size=1.0, y_size=3.0,
                           xy_unit="V", channels=[Channel(name="I", unit="A", data=np.ones((3, 5)))],
                           axes=[Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 5)),
                                 Axis(name="Line", unit="", values=np.arange(3.0))])
        plot = self.show(curves).plot                                         # Bias against Line: in volts
        self.assertTrue(plot.scale_bar.show)
        self.assertEqual(plot.labels["x"][1], "V")
        self.assertAlmostEqual(plot.scale_bar.bar_length(plot.extent[2]), 0.5)  # 20 % of the 2.5 V wide map
        fft = ImageData(name="fft", source_path=Path("f"), source_format="test", x_size=0.0, y_size=0.0,
                        channels=[Channel(name="Modulus", unit="", data=np.ones((5, 5)))],
                        axes=[Axis(name="kx", unit="1/Å", values=np.linspace(-2.6, 2.6, 5)),
                              Axis(name="ky", unit="1/Å", values=np.linspace(-2.6, 2.6, 5))])
        plot = self.show(fft).plot                                            # a 2D FFT: in 1/Å
        self.assertTrue(plot.scale_bar.show)
        self.assertEqual(plot.labels["x"][1], "1/Å")
        self.assertAlmostEqual(plot.scale_bar.bar_length(plot.extent[2]), 1.3)
        no_size = ImageData(name="pixels", source_path=Path("p"), source_format="test", x_size=0.0, y_size=0.0,
                            channels=[Channel(name="Z", unit="m", data=np.ones((4, 4)))])
        plot = self.show(no_size).plot                                        # no size: in pixels
        self.assertTrue(plot.scale_bar.show)
        self.assertEqual(plot.labels["x"][1], "px")
        tmp.cleanup()

    def test_whole_bar_on_a_line_map_of_few_rows(self):
        """A line map's axes end on its first and last points: the outer halves of its first and last rows lie
        outside the frame — a large share of the height with a few rows (a cut through a gate imaging stack: 9 gate
        voltages).  The bar is placed in the frame, not in the whole image: never cut by it (user's report)."""
        from yispm.core.data import GridData
        from yispm.gui import scale_bar

        places = np.linspace(0, 18e-9, 200)
        gates = np.linspace(-40, 40, 9)
        line = GridData(name="cut", source_path=Path("cut"), source_format="test",
                        channels=[Channel(name="Z", unit="m", data=np.zeros((1, 200, 9)))],
                        sweep=Axis(name="Gate", unit="V", values=gates),
                        line_axis=Axis(name="Distance", unit="m", values=places), x_size=18e-9)
        window = self.show(line)
        window.set_swapped(False)                                             # the gate along Y: 9 rows
        plot = window.map_plot()
        x0, y0, w, h = plot.extent
        fx0, fy0, fw, fh = plot.framed_extent
        self.assertAlmostEqual(fh, 80.0)                                      # −40 … 40 V: from row centre to centre
        self.assertGreater(h, fh)                                             # (the whole image: 90 V high)
        drawn = []
        original = scale_bar.paint_scale_bar
        scale_bar.paint_scale_bar = lambda painter, rect, width, unit, settings: drawn.append((QtCore.QRectF(rect),
                                                                                              width))
        try:
            plot.grab()
        finally:
            scale_bar.paint_scale_bar = original
        rect, width = drawn[-1]
        box = plot.plot.vb.size()
        self.assertAlmostEqual(rect.height(), box.height(), delta=1.5)        # placed in the frame (the view)
        self.assertAlmostEqual(rect.width(), box.width(), delta=1.5)
        self.assertAlmostEqual(width, fw)

    def test_axes_on_the_image_edges(self):
        """The axis lines stay on the image's edges when an axis or the colour bar changes width later (wider
        numbers once drawn): no white gap between them (user's wish)."""
        plot = self.show(dark_image()).plot

        def gaps():  # empty pixels between the axis lines and the image (left, right, bottom, top)
            (vx0, vx1), (vy0, vy1) = plot.plot.vb.viewRange()
            x0, y0, w, h = plot.extent
            size = plot.plot.vb.size()
            px, py = size.width() / (vx1 - vx0), size.height() / (vy1 - vy0)
            return [(x0 - vx0) * px, (vx1 - x0 - w) * px, (y0 - vy0) * py, (vy1 - y0 - h) * py]

        def settle():  # the layout, then the fit (done once the layout has settled)
            for _ in range(3):
                APP.processEvents()

        np.testing.assert_allclose(gaps(), 0.0, atol=0.5)
        left = plot.plot.getAxis("left")
        left.setWidth(left.width() + 26)                                      # wider numbers on the Y axis
        settle()
        np.testing.assert_allclose(gaps(), 0.0, atol=0.5)
        plot.colorbar.axis.setWidth(plot.colorbar.axis.width() - 20)          # narrower numbers on the colour bar
        settle()
        np.testing.assert_allclose(gaps(), 0.0, atol=0.5)

    def test_dialog(self):
        window = self.show(dark_image())
        plot = window.plot
        applied = []
        dialog = ScaleBarDialog(plot.scale_bar, 14e-9, "m", preview=lambda s: plot.map_image(min_size=240),
                                apply=lambda s: (applied.append(s), plot.set_scale_bar(s)))
        self.assertEqual(dialog.label_size.text(), "X axis % :")
        self.assertEqual(dialog.spin_size.value(), 20.0)
        self.assertFalse(dialog.picture.pixmap().isNull())                   # the preview
        dialog.buttons["top-right"].click()                                   # the outer arrows: a corner
        self.assertGreater(plot.scale_bar.x, 0.5)
        self.assertGreater(plot.scale_bar.y, 0.5)
        y = plot.scale_bar.y
        dialog.buttons["down"].click()                                        # the inner arrows: one step
        self.assertAlmostEqual(plot.scale_bar.y, y - 0.02)
        dialog.combo_measure.setCurrentIndex(1)                               # as a length: the same bar
        self.assertEqual(dialog.label_size.text(), "X axis (nm) :")
        self.assertAlmostEqual(dialog.spin_size.value(), 2.8)
        dialog.spin_size.setValue(5.0)
        self.assertAlmostEqual(plot.scale_bar.bar_length(14e-9), 5e-9)
        self.assertFalse(dialog.btn_colour.isEnabled())                      # default colour (white)
        dialog.chk_default.setChecked(False)
        self.assertTrue(dialog.btn_colour.isEnabled())
        dialog.chk_show.setChecked(False)
        self.assertFalse(dialog.buttons["centre"].isEnabled())
        dialog.btn_cancel.click()                                             # Cancel: as before
        self.assertTrue(plot.scale_bar.show)
        self.assertEqual(plot.scale_bar.measure, "percent")
        self.assertLess(plot.scale_bar.y, 0.2)
        dialog.deleteLater()

    def test_dialog_designs(self):
        """(user's wish) Edit Scale Bar: a gallery of designs, their parts one by one, a default for new images."""
        window = self.show(dark_image())
        plot = window.plot
        self.assertEqual(plot.scale_bar.design_key(), "line")                # the new default: a single line
        dialog = ScaleBarDialog(plot.scale_bar, 14e-9, "m", preview=lambda s: plot.map_image(min_size=240),
                                apply=plot.set_scale_bar)
        try:
            self.assertEqual(dialog.gallery.count(), len(DESIGNS))
            self.assertGreaterEqual(len(DESIGNS), 18)                         # (user's wish: more of them)
            self.assertEqual(dialog.chosen_design(), "line")
            self.assertTrue(all(not dialog.gallery.item(k).icon().isNull() for k in range(len(DESIGNS))))
            self.assertIsInstance(dialog.gallery.itemDelegate(), scale_bar._DesignTile)  # (the one chosen: framed)
            self.assertEqual(plot.scale_bar.corner(14e-9), "bottom-left")
            dialog.choose_design("dashed")                                    # (user's wish: dashed lines)
            self.assertEqual((plot.scale_bar.style, dialog.chosen_design()), ("dashed", "dashed"))
            dialog.choose_design("boxed")                                     # a design of the gallery
            self.assertTrue(plot.scale_bar.box)
            self.assertTrue(dialog.chk_box.isChecked())
            self.assertTrue(dialog.spin_opacity.isEnabled())
            self.assertEqual(plot.scale_bar.font, "Arial")
            self.assertEqual(plot.scale_bar.corner(14e-9), "bottom-left")    # still in its corner (the box larger)
            dialog.spin_opacity.setValue(100)                                 # its parts: a solid box...
            self.assertEqual(dialog.chosen_design(), "solid_box")             # ...is a design of the gallery
            dialog.chk_italic.setChecked(True)
            self.assertTrue(plot.scale_bar.italic)
            self.assertEqual(dialog.chosen_design(), "")                      # a design of its own
            dialog._font_changed(QtGui.QFont("Courier New"))                  # (user's wish: any font)
            self.assertEqual(plot.scale_bar.font, "Courier New")
            self.assertTrue(plot.scale_bar.italic and plot.scale_bar.box)     # (the other parts kept)
            dialog.buttons["top-right"].click()
            dialog.combo_label.setCurrentIndex(dialog.combo_label.findData("right"))   # one part
            self.assertEqual(plot.scale_bar.label, "right")
            self.assertEqual(plot.scale_bar.corner(14e-9), "top-right")      # moved left: the label fits beside it
            self.assertIsNone(dialog.gallery.currentItem() if dialog.gallery.selectedItems() else None)  # its own
            dialog.combo_label.setCurrentIndex(dialog.combo_label.findData("none"))
            self.assertFalse(dialog.spin_text.isEnabled())                   # no label: no text to size
            dialog.choose_design("ruler")
            self.assertEqual((plot.scale_bar.style, plot.scale_bar.label), ("ruler", "above"))
            dialog.set_as_default()                                          # kept for new images
            self.assertIn("Ruler", dialog.label_default.text())
            self.assertTrue(dialog.btn_clear_default.isEnabled())
            self.assertEqual(new_scale_bar().design_key(), "ruler")
            self.assertEqual(self.show(dark_image("next")).plot.scale_bar.design_key(), "ruler")
            dialog.clear_default()
            self.assertEqual(new_scale_bar().design_key(), "line")
            self.assertFalse(dialog.btn_clear_default.isEnabled())
            dialog.btn_ok.click()
            self.assertEqual(plot.scale_bar.style, "ruler")
            state = window.view_state()                                       # kept with the window (sessions...)
            other = self.show(dark_image("restored"))
            other.apply_view_state(state)
            self.assertEqual(other.plot.scale_bar.style, "ruler")
        finally:
            save_default_design(None)
            dialog.deleteLater()


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    def test_buttons(self):
        main = self.main
        window = main.add_data_window(dark_image())
        plot = window.widget().plot
        APP.processEvents()
        self.assertTrue(main.act_show_scale_bar.isEnabled() and main.act_show_scale_bar.isChecked())
        button = main.scale_bar_button                                        # one button with a list (user's wish)
        self.assertEqual(button.menu().actions(), [main.act_show_scale_bar, main.act_edit_scale_bar])
        self.assertIs(button.defaultAction(), main.act_show_scale_bar)       # Show scale bar shown at start
        self.assertTrue(button.isChecked())
        for action in (main.act_show_scale_bar, main.act_edit_scale_bar):
            self.assertFalse(action.icon().isNull())
        main.act_show_scale_bar.trigger()                                     # hide
        self.assertFalse(plot.scale_bar.show)
        self.assertFalse(main.act_show_scale_bar.isChecked())
        main.act_show_scale_bar.trigger()                                     # show again
        self.assertTrue(plot.scale_bar.show)
        original = main_module.ScaleBarDialog.exec
        main_module.ScaleBarDialog.exec = lambda d: (d.buttons["centre"].click(), d.accept(),
                                                     QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.act_edit_scale_bar.trigger()
        finally:
            main_module.ScaleBarDialog.exec = original
        self.assertAlmostEqual(plot.scale_bar.x + 0.1, 0.5)                  # in the centre
        main.set_view_mode("3d")                                              # also in the 3D view (user's wish)
        self.assertTrue(main.act_show_scale_bar.isEnabled() and main.act_edit_scale_bar.isEnabled())
        view = window.widget().surface_view
        shown = white_pixels(view.render())                                   # (a dark surface: the white bar)
        main.act_show_scale_bar.trigger()                                     # hidden in 3D too
        self.assertFalse(plot.scale_bar.show)
        self.assertLess(white_pixels(view.render()), shown)
        main.act_show_scale_bar.trigger()
        main.set_view_mode("2d")
        self.assertTrue(main.act_edit_scale_bar.isEnabled())


if __name__ == "__main__":
    unittest.main()
