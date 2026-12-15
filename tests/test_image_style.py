# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Image drawn settings (the axes of a map: titles, ticks, log10 scales, axes shown, widths), of the colour
bar's arrows (coloured to stand out on its end colours) and of its numbers in a unit chosen (Z scale control ▸
Unit, a Z recalibrated into another unit)."""

from __future__ import annotations

import dataclasses
import math
import os
import re
import tempfile
import time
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

from yispm.core.data import Axis, Channel, GridData, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.colour_bar import (ColourBarStyle, ColourBarView, EndValuesAxis, colour_bar_unit,  # noqa: E402
                                   contrast_colour)
from yispm.gui.curve_tools import AxisRecalibration  # noqa: E402
from yispm.gui.data_windows import ImagePlot, ImageWindow  # noqa: E402
from yispm.gui import clipboard  # noqa: E402
from yispm.gui.image_style import (LIGHT_ON_DARK, SIDES, AxisLook, ImageDrawSettingsDialog,  # noqa: E402
                                    ImageDrawStyle, ImageText, ImageTextsDialog, TextOnImage, log_resample, read_style, save_default,
                                    saved_default, write_style)
from yispm.gui.image_tools import ZScaleDialog  # noqa: E402
from yispm.gui.image_transforms import ImageRecalibrateDialog  # noqa: E402

NM, PM = 1e-9, 1e-12


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def ramp_image(top: float = 257.769 * PM, name: str = "ramp") -> ImageData:
    """A 10 nm × 10 nm scan, 0 … ``top`` from left to right."""
    z = np.tile(np.linspace(0.0, top, 40), (40, 1))
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=10 * NM, y_size=10 * NM,
                     channels=[Channel(name="Topography", unit="m", data=z)])


def mouse(plot, kind, scene: QtCore.QPointF, button=QtCore.Qt.MouseButton.NoButton) -> None:
    """A mouse event on ``plot`` at a point of its scene (``button`` held), as pyqtgraph sees them (paced)."""
    point = QtCore.QPointF(plot.mapFromScene(scene))
    QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
        kind, point, plot.viewport().mapToGlobal(point.toPoint()).toPointF(),
        button if kind != QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.NoButton,
        button if kind != QtCore.QEvent.Type.MouseButtonRelease else QtCore.Qt.MouseButton.NoButton,
        QtCore.Qt.KeyboardModifier.NoModifier))
    QtCore.QThread.msleep(25)  # (pyqtgraph drops mouse moves closer together than its rate limit)
    APP.processEvents()


def positive_axes() -> ImageData:
    """An image with its own axes, all above 0 (pixel edges too): Frequency 10 Hz … 1 kHz × Bias 0.5 … 10 V (pixel
    centres)."""
    x, y = np.linspace(10.0, 1000.0, 100), np.linspace(0.5, 10.0, 50)
    z = np.tile(np.log10(x), (50, 1))
    return ImageData(name="positive", source_path=Path("positive"), source_format="test", x_size=0.0, y_size=0.0,
                     channels=[Channel(name="Signal", unit="V", data=z)],
                     axes=[Axis(name="Frequency", unit="Hz", values=x), Axis(name="Bias", unit="V", values=y)])


class ColourBarTests(unittest.TestCase):
    def test_arrows_stand_out_on_the_end_colours(self):
        """The arrows were white: lost on a palette ending in white.  Each takes a colour standing out on the colour
        at its end of the bar."""
        blue_yellow = pg.ColorMap([0.0, 1.0], [(0, 0, 200), (255, 230, 0)])
        view = ColourBarView(blue_yellow, (0.0, 1.0))
        bottom, top = view.bar.region.lines
        self.assertEqual(bottom.pen.color(), contrast_colour(QtGui.QColor(0, 0, 200)))     # orange on the blue end
        self.assertEqual(top.pen.color(), contrast_colour(QtGui.QColor(255, 230, 0)))      # blue on the yellow end
        self.assertGreater(top.hoverPen.widthF(), top.pen.widthF())                        # thicker under the mouse
        grey = pg.ColorMap([0.0, 1.0], [(0, 0, 0), (255, 255, 255)])
        view.bar.setColorMap(grey)                                                         # another palette: follows
        for line in view.bar.region.lines:
            self.assertNotIn(line.pen.color().name(), ("#ffffff", "#000000"))              # seen on white and black
        view.deleteLater()
        flush_deletes()

    def test_numbers_in_a_unit_chosen(self):
        self.assertEqual(colour_bar_unit(0.0, 257 * PM, "m"), (1e-12, "pm"))
        np.testing.assert_allclose(colour_bar_unit(0.0, 257 * PM, "m", "nm")[0], 1e-9)
        self.assertEqual(colour_bar_unit(0.0, 257 * PM, "m", "nA")[1], "pm")             # (not a form of m)
        plot = ImagePlot()
        plot.set_labels(("X", "m"), ("Y", "m"), ("Topography", "m"))
        plot.set_image(ramp_image().channels[0].data, (0.0, 0.0, 10 * NM, 10 * NM))
        axis = plot.colorbar.axis
        self.assertIn("(pm)", axis.labelString())
        plot.set_colorbar_style(ColourBarStyle(unit="nm"))
        self.assertIn("(nm)", axis.labelString())
        lo, hi = axis.range
        (spacing, values), *_ = axis.tickValues(lo, hi, 300)
        strings = axis.tickStrings(values, axis.autoSIPrefixScale * axis.scale, spacing)
        self.assertEqual(strings[-1], "0.2578")                                            # 257.8 pm in nm
        self.assertEqual(ColourBarStyle.from_dict(plot.view_state()["colorbar_style"]).unit, "nm")
        plot.deleteLater()
        flush_deletes()

    def test_z_scale_control_unit(self):
        dialog = ZScaleDialog(ramp_image().channels[0].data, (0.0, 257.769 * PM), (0.0, 257.769 * PM), "Default",
                              quantity=("Topography", "m"))
        try:
            self.assertEqual(dialog.shown, "pm")
            self.assertEqual(dialog.combo_unit.itemText(0), "Auto")
            dialog.combo_unit.setCurrentIndex(dialog.combo_unit.findData("nm"))
            self.assertEqual((dialog.shown, dialog.bar_style().unit), ("nm", "nm"))
            self.assertAlmostEqual(dialog.spin_top.value(), 0.2578, places=4)              # the boxes in nm too
        finally:
            dialog.deleteLater()
            flush_deletes()

    def test_recalibration_notes(self):
        to_nm = AxisRecalibration(factor=0.001, source_unit="pm", unit="nm")               # the same heights, in nm
        self.assertTrue(to_nm.is_identity())
        self.assertEqual((to_nm.display_unit(), to_nm.note("Z")), ("nm", "Z in nm"))
        same = AxisRecalibration(source_unit="pm", unit="pm")
        self.assertEqual((same.display_unit(), same.note("Z")), ("", ""))
        double = AxisRecalibration(factor=2.0, source_unit="pm", unit="pm")
        self.assertEqual(double.note("Z"), "Z × 2 + 0 (pm)")


class DrawStyleTests(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(ramp_image())
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()
        self.plot = self.window.plot

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        flush_deletes()

    def test_titles_ticks_axes_and_widths(self):
        plot = self.plot
        bottom, left = plot.plot.getAxis("bottom"), plot.plot.getAxis("left")
        self.assertEqual(plot.draw_style(), ImageDrawStyle())                              # the map as it always was
        self.assertNotIn("draw_style", plot.view_state())
        style = ImageDrawStyle(x=AxisLook(title="Distance", ticks=5, minor=1), y=AxisLook(minor=3),
                               shown={"bottom": True, "left": True, "top": False, "right": False},
                               line_width=2.5, tick_width=1.5)
        plot.set_draw_style(style)
        self.assertEqual(bottom.labelText, "Distance")
        self.assertIn("(nm)", bottom.labelString())                                        # its unit kept
        self.assertEqual(left.labelText, "Y")
        lo, hi = bottom.range
        levels = bottom.tickValues(lo, hi, 400)
        np.testing.assert_allclose(levels[0][1], np.linspace(0, 10 * NM, 5), atol=1e-20)   # 5 numbered ticks
        np.testing.assert_allclose(levels[1][1], np.linspace(0, 10 * NM, 9)[1::2], atol=1e-20)  # one between each
        self.assertEqual(bottom.style["maxTickLevel"], 1)
        lo, hi = left.range
        major, minor = left.tickValues(lo, hi, 400)
        self.assertEqual(len(minor[1]), 3 * (len(major[1]) - 1))                            # 3 between the numbered
        self.assertFalse(plot.plot.getAxis("top").isVisible())
        self.assertTrue(bottom.isVisible())
        self.assertEqual((bottom.pen().widthF(), bottom.tickPen().widthF()), (2.5, 1.5))
        other = ImagePlot()                                                                # kept with the window
        try:
            other.set_labels(("X", "m"), ("Y", "m"), ("Topography", "m"))
            other.set_image(ramp_image().channels[0].data, (0.0, 0.0, 10 * NM, 10 * NM))
            other.apply_view_state(plot.view_state())
            self.assertEqual(other.draw_style(), style)
            self.assertEqual(other.plot.getAxis("bottom").labelText, "Distance")
        finally:
            other.deleteLater()

    def test_log_scale_only_above_zero(self):
        plot = self.plot
        self.assertFalse(plot.log_possible("x"))                                           # a scan starts at 0
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(log=True)))
        self.assertEqual(plot.log_axes(), (False, False))
        self.assertFalse(plot.draw_style().x.log)

    def test_defaults_draw_the_map_as_before(self):
        plot = self.plot
        bottom, left, top = (plot.plot.getAxis(side) for side in ("bottom", "left", "top"))
        for axis in (bottom, left):
            self.assertEqual(axis.style["tickLength"], 5)                                  # outward ticks of 5 px
            self.assertTrue(axis.style["showValues"] and axis.label.isVisible())
            self.assertFalse(axis.ticks_both)
            self.assertIsNone(axis.style["tickFont"])
        self.assertEqual((top.style["tickLength"], top._tickLevels), (0, [[]]))           # the frame: a plain line
        self.assertFalse(top.style["showValues"] or top.label.isVisible())
        self.assertEqual(plot.colorbar.font_family, "")
        self.assertEqual(plot.texts(), [])
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(tick_direction="in"), top=AxisLook(tick_direction="both"),
                                           font_size=14))
        plot.set_draw_style(ImageDrawStyle())                                              # and back
        self.assertEqual((top.style["tickLength"], top._tickLevels), (0, [[]]))
        self.assertFalse(top.style["showValues"] or top.label.isVisible() or top.ticks_both)
        self.assertEqual((bottom.style["tickLength"], bottom.style["tickFont"]), (5, None))
        self.assertNotIn("font-size", bottom.labelStyle)

    def test_titles_numbers_ticks_and_font(self):
        plot = self.plot
        bottom, left, top, right = (plot.plot.getAxis(side) for side in ("bottom", "left", "top", "right"))
        family = "Arial"
        ticks_only = AxisLook(show_title=False, show_numbers=False, tick_direction="in")           # (no numbers)
        style = ImageDrawStyle(x=AxisLook(show_title=False, tick_direction="in"),
                               y=AxisLook(show_numbers=False, tick_direction="in"), top=ticks_only, right=ticks_only,
                               tick_length=8, font_family=family, font_size=14)
        plot.set_draw_style(style)
        self.assertFalse(bottom.label.isVisible())                                          # no X title...
        self.assertEqual(bottom.autoSIPrefixScale, 1e9)                                     # ...the numbers in nm
        self.assertTrue(bottom.style["showValues"])
        self.assertFalse(left.style["showValues"])                                          # no Y numbers
        self.assertTrue(left.label.isVisible())
        self.assertEqual((bottom.style["tickLength"], left.style["tickLength"]), (-8, -8))   # inside the image
        lo, hi = bottom.range
        self.assertIsNone(top._tickLevels)                                                  # the frame ticked too...
        self.assertEqual(top.tickValues(lo, hi, 400), bottom.tickValues(lo, hi, 400))       # ...at the same places
        self.assertEqual(top.style["tickLength"], -8)
        self.assertFalse(top.style["showValues"] or right.style["showValues"])              # (no numbers there)
        self.assertEqual(bottom.style["tickFont"].family(), family)
        self.assertEqual(bottom.style["tickFont"].pointSizeF(), 14)
        self.assertEqual(left.labelStyle["font-size"], "14pt")
        self.assertEqual(plot.colorbar.font_family, family)                                 # the colour bar's too
        self.assertEqual(plot.colorbar.axis.style["tickFont"].family(), family)
        both = AxisLook(show_title=False, tick_direction="both")
        plot.set_draw_style(dataclasses.replace(style, x=both, top=dataclasses.replace(ticks_only,
                                                                                         tick_direction="both")))
        self.assertTrue(bottom.ticks_both and top.ticks_both)
        self.assertFalse(left.ticks_both or right.ticks_both)                               # (each axis its own)
        self.assertEqual((bottom.style["tickLength"], left.style["tickLength"]), (8, -8))
        other = ImagePlot()                                                                 # kept with the window
        try:
            other.set_labels(("X", "m"), ("Y", "m"), ("Topography", "m"))
            other.set_image(ramp_image().channels[0].data, (0.0, 0.0, 10 * NM, 10 * NM))
            other.apply_view_state(plot.view_state())
            self.assertEqual(other.draw_style(), plot.draw_style())
        finally:
            other.deleteLater()

    def test_top_and_right_axes_of_their_own(self):
        plot = self.plot
        bottom, left, top, right = (plot.plot.getAxis(side) for side in ("bottom", "left", "top", "right"))
        style = ImageDrawStyle(x=AxisLook(tick_direction="none"),                          # numbers without ticks
                               top=AxisLook(title="Distance", ticks=3, minor=1, tick_direction="in"),
                               right=AxisLook(show_title=False, tick_direction="out"))
        plot.set_draw_style(style)
        APP.processEvents()
        self.assertEqual((bottom.style["tickLength"], bottom.style["showValues"]), (0, True))
        picture = QtGui.QImage(10, 10, QtGui.QImage.Format.Format_ARGB32)
        painter = QtGui.QPainter(picture)
        try:
            _line, ticks, numbers = bottom.generateDrawSpecs(painter)
        finally:
            painter.end()
        self.assertEqual(ticks, [])                                                         # no ticks...
        self.assertTrue(numbers)                                                            # ...the numbers kept
        self.assertEqual(top.labelText, "Distance")                                         # the top axis: a title,
        self.assertTrue(top.label.isVisible() and top.style["showValues"])                  # numbers,
        self.assertEqual(top.style["tickLength"], -5)                                       # ticks inside
        lo, hi = top.range
        major, minor = top.tickValues(lo, hi, 400)
        np.testing.assert_allclose(major[1], np.linspace(0, 10 * NM, 3), atol=1e-20)       # its own numbered ticks
        np.testing.assert_allclose(minor[1], [2.5 * NM, 7.5 * NM], atol=1e-20)
        self.assertEqual(top.autoSIPrefixScale, 1e9)                                        # (in nm, as the bottom)
        self.assertTrue(right.style["showValues"])                                          # the right axis: numbers,
        self.assertFalse(right.label.isVisible())                                           # no title
        self.assertEqual((right.style["tickLength"], left.style["tickLength"]), (5, 5))
        self.assertEqual(left.labelText, "Y")                                               # (the left one as before)
        other = ImagePlot()                                                                 # kept with the window
        try:
            other.set_labels(("X", "m"), ("Y", "m"), ("Topography", "m"))
            other.set_image(ramp_image().channels[0].data, (0.0, 0.0, 10 * NM, 10 * NM))
            other.apply_view_state(plot.view_state())
            self.assertEqual(other.draw_style(), plot.draw_style())
            self.assertEqual(other.plot.getAxis("top").labelText, "Distance")
        finally:
            other.deleteLater()

    def test_spacing_ends_decimals_angle_and_unit(self):
        plot = self.plot
        bottom, left = plot.plot.getAxis("bottom"), plot.plot.getAxis("left")

        def numbered():
            return bottom.tickValues(0.0, 10 * NM, 400)[0][1]
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(step=3 * NM, number_ends=False)))
        np.testing.assert_allclose(numbered(), np.array([0, 3, 6, 9]) * NM, atol=1e-20)    # every 3 nm
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(step=3 * NM)))                       # and the ends
        np.testing.assert_allclose(numbered(), np.array([0, 3, 6, 10]) * NM, atol=1e-20)   # (9: too close to 10)
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(step=2.5 * NM, number_ends=False, decimals=2)))
        values = numbered()
        self.assertEqual(bottom.tickStrings(values, bottom.autoSIPrefixScale * bottom.scale, 2.5 * NM),
                         ["0.00", "2.50", "5.00", "7.50", "10.00"])                       # 2 decimals
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(ticks=3, step=2 * NM)))              # a spacing: not a count
        np.testing.assert_allclose(numbered(), np.arange(0, 11, 2) * NM, atol=1e-20)
        plot.set_draw_style(ImageDrawStyle(y=AxisLook(angle=90)))
        self.assertIn("drawPicture", left.__dict__)                                         # numbers turned
        bar = plot.colorbar.axis
        for unit_style, text in (("[]", "Y [nm]"), ("/", "Y / nm"), ("()", "Y (nm)")):
            plot.set_draw_style(ImageDrawStyle(unit_style=unit_style))
            self.assertEqual(re.sub("<[^>]+>", "", left.labelString()).strip(), text)
            self.assertIn({"[]": "[pm]", "/": "/ pm", "()": "(pm)"}[unit_style],
                          re.sub("<[^>]+>", "", bar.labelString()))                          # the colour bar's too
        self.assertNotIn("drawPicture", left.__dict__)                                      # (back upright)
        plot.set_labels(("X", "m"), ("Gate", "a.u."), ("Topography", "m"))                 # a unit not SI
        plot.set_draw_style(ImageDrawStyle(unit_style="[]"))
        self.assertEqual(re.sub("<[^>]+>", "", left.labelString()).strip(), "Gate [a. u.]")  # (written "a. u.")

    def test_colours_and_titles(self):
        plot = self.plot
        bottom, bar = plot.plot.getAxis("bottom"), plot.colorbar.axis
        program = (bottom.pen().color().name(), bottom.textPen().color().name(), dict(bottom.labelStyle),
                   dict(bar.labelStyle))
        style = ImageDrawStyle(line_colour=(200, 0, 0), number_colour=(0, 120, 0), title_colour=(0, 0, 255),
                               font_size=11, title_size=15, bold_titles=True, italic_titles=True)
        plot.set_draw_style(style)
        for side in SIDES:
            axis = plot.plot.getAxis(side)
            self.assertEqual(axis.pen().color().getRgb()[:3], (200, 0, 0))                # lines
            self.assertEqual(axis.tickPen().color().getRgb()[:3], (200, 0, 0))            # and ticks
            self.assertEqual(axis.textPen().color().getRgb()[:3], (0, 120, 0))            # numbers
        self.assertEqual(bottom.labelStyle["color"], "#0000ff")                             # titles
        self.assertEqual((bottom.labelStyle["font-size"], bottom.labelStyle["font-weight"],
                          bottom.labelStyle["font-style"]), ("15pt", "bold", "italic"))
        self.assertEqual(bottom.style["tickFont"].pointSizeF(), 11)                         # (the numbers: 11 pt)
        self.assertEqual((bar.pen().color().getRgb()[:3], bar.textPen().color().getRgb()[:3]),
                         ((200, 0, 0), (0, 120, 0)))                                        # the colour bar's too
        self.assertEqual(bar.labelStyle["color"], "#0000ff")
        other = ImagePlot()                                                                 # kept with the window
        try:
            other.set_labels(("X", "m"), ("Y", "m"), ("Topography", "m"))
            other.set_image(ramp_image().channels[0].data, (0.0, 0.0, 10 * NM, 10 * NM))
            other.apply_view_state(plot.view_state())
            self.assertEqual(other.draw_style(), style)
        finally:
            other.deleteLater()
        plot.set_draw_style(ImageDrawStyle())                                               # back: the program's
        self.assertEqual((bottom.pen().color().name(), bottom.textPen().color().name(), bottom.labelStyle,
                          bar.labelStyle), program)

    def test_background_and_readable_numbers(self):
        """Background (user's wish): around and behind the map — its margins, axes and colour bar —, kept with the map
        and in its raster copies; the lines, numbers and titles on Auto turn light on a dark background (not those
        given their own colour), back to the program's black on a light one."""
        plot = self.plot
        bottom, bar = plot.plot.getAxis("bottom"), plot.colorbar.axis
        self.assertEqual(plot.backgroundBrush().color().getRgb()[:3], (255, 255, 255))   # the program's: white
        program = (bottom.pen().color().name(), bottom.textPen().color().name())
        plot.set_draw_style(ImageDrawStyle(background=(30, 30, 40), title_colour=(255, 200, 0)))
        self.assertEqual(plot.backgroundBrush().color().getRgb()[:3], (30, 30, 40))
        self.assertEqual(bottom.pen().color().getRgb()[:3], LIGHT_ON_DARK)               # Auto: light lines
        self.assertEqual(bottom.textPen().color().getRgb()[:3], LIGHT_ON_DARK)           # and numbers
        self.assertEqual(bar.textPen().color().getRgb()[:3], LIGHT_ON_DARK)              # the colour bar's too
        self.assertEqual(bottom.labelStyle["color"], "#ffc800")                           # its own colour: kept
        picture = clipboard.render_view(plot, 1.0)                                         # copied as shown
        self.assertEqual(picture.pixelColor(2, 2).getRgb()[:3], (30, 30, 40))
        plot.set_draw_style(ImageDrawStyle(background=(250, 250, 200)))                  # a light one: black
        self.assertEqual((bottom.pen().color().name(), bottom.textPen().color().name()), program)
        style = ImageDrawStyle(background=(30, 30, 40))
        self.assertEqual(ImageDrawStyle.from_dict(style.to_dict()), style)                # (sessions, files)
        self.assertEqual(style.look_only().background, (30, 30, 40))                      # given to other maps
        style.journal()
        self.assertEqual(style.background, (255, 255, 255))                               # Journal: on white
        plot.set_draw_style(ImageDrawStyle())                                              # back: the program's
        self.assertEqual(plot.backgroundBrush().color().getRgb()[:3], (255, 255, 255))
        self.assertEqual((bottom.pen().color().name(), bottom.textPen().color().name()), program)

    def test_journal_style_files_and_the_default_of_new_maps(self):
        style = ImageDrawStyle(x=AxisLook(title="Distance", step=2 * NM), texts=[ImageText("(a)")])
        style.journal()
        self.assertEqual((style.font_family, style.font_size, style.title_size, style.line_colour),
                         ("Arial", 9.0, 10.0, (0, 0, 0)))
        self.assertEqual((style.x.tick_direction, style.x.minor, style.x.number_ends, style.x.step),
                         ("out", 1, False, 0.0))
        self.assertEqual((style.top.tick_direction, style.top.show_numbers), ("none", False))  # the frame
        self.assertEqual((style.x.title, len(style.texts)), ("Distance", 1))                # (its own kept)
        with tempfile.TemporaryDirectory() as folder:
            path = write_style(Path(folder) / "figure.yiimagestyle", style)
            loaded = read_style(path)
            self.assertEqual(loaded, style.look_only())                                     # the look only:
            self.assertEqual((loaded.x.title, loaded.texts, loaded.font_family), (None, [], "Arial"))
            (Path(folder) / "other.json").write_text("{}")
            with self.assertRaises(ValueError):
                read_style(Path(folder) / "other.json")
        self.assertNotIn("draw_style", self.plot.view_state())
        save_default(style)
        try:
            self.assertEqual(saved_default(), style.look_only())
            self.assertIn("draw_style", self.plot.view_state())                             # (a duplicate keeps
            window = ImageWindow(ramp_image())                                              # the program's look)
            try:
                self.assertEqual(window.plot.draw_style(), style.look_only())               # a new map: the default
            finally:
                window.deleteLater()
        finally:
            save_default(None)
        self.assertIsNone(saved_default())

    def test_settings_kept_before_each_axis_had_its_ticks(self):
        style = ImageDrawStyle.from_dict({"x": {"title": "Distance", "ticks": 5, "minor": 1}, "y": {},
                                          "tick_direction": "in", "mirror_ticks": True})
        self.assertEqual((style.x.title, style.x.tick_direction, style.y.tick_direction), ("Distance", "in", "in"))
        self.assertEqual(style.top, AxisLook(show_title=False, show_numbers=False, ticks=5, minor=1,
                                             tick_direction="in"))                          # the ticks of the bottom
        self.assertEqual(style.right, AxisLook(show_title=False, show_numbers=False, tick_direction="in"))
        plain = ImageDrawStyle.from_dict({"x": {}, "y": {}, "tick_direction": "both"})
        self.assertEqual((plain.x.tick_direction, plain.top, plain.right),
                         ("both", ImageDrawStyle().top, ImageDrawStyle().right))           # the frame: plain lines
        self.assertEqual(ImageDrawStyle.from_dict(ImageDrawStyle().to_dict()), ImageDrawStyle())

    def test_texts_written_on_the_map(self):
        plot = self.plot
        x0, y0, w, h = plot.extent
        plot.set_draw_style(ImageDrawStyle(texts=[ImageText("(a)", x=0.1, y=0.1, size=16, colour=(255, 255, 0),
                                                            bold=True)]))  # (yellow on the dark left of the ramp)
        text, = plot.texts()
        self.assertEqual(text.toPlainText(), "(a)")
        self.assertAlmostEqual(text.pos().x(), x0 + 0.1 * w)                                # 10 % from the left
        self.assertAlmostEqual(text.pos().y(), y0 + 0.9 * h)                                # 10 % from the top
        self.assertTrue(text.textItem.font().bold())
        # In the copies: the map alone (bitmap, vector) and with its axes
        plain = ImagePlot.map_image.__get__(plot)
        with_text = plain(min_size=400)
        style = plot.draw_style()
        plot.set_draw_style(ImageDrawStyle())
        without = plain(min_size=400)
        plot.set_draw_style(style)
        def pixels(picture: QtGui.QImage) -> np.ndarray:
            picture = picture.convertToFormat(QtGui.QImage.Format.Format_ARGB32)
            return np.frombuffer(picture.constBits(), np.uint8).reshape(picture.height(), picture.bytesPerLine())
        rows, columns = np.nonzero(np.any((pixels(with_text) != pixels(without)).reshape(400, 400, 4), axis=2))
        self.assertTrue(rows.size)
        self.assertTrue(columns.min() >= 40 and rows.min() >= 40)                          # (only at its place:
        self.assertTrue(columns.max() < 160 and rows.max() < 120)                          #  10 % from the corner)
        self.assertTrue(any(b">(a)<" in svg for svg, _ in plot.vector_map()[0]))
        self.assertTrue(any(b">(a)<" in svg for svg, _ in plot.vector_plot()[0]))
        # Dragged with the mouse: kept at its new place
        text, = plot.texts()
        before = plot.plot.vb.viewRange()
        corner = text.mapToScene(text.textItem.boundingRect().center())
        mouse(plot, QtCore.QEvent.Type.MouseMove, corner)
        left = QtCore.Qt.MouseButton.LeftButton
        mouse(plot, QtCore.QEvent.Type.MouseButtonPress, corner, left)
        for step in range(1, 6):
            mouse(plot, QtCore.QEvent.Type.MouseMove, corner + QtCore.QPointF(20 * step, 15 * step), left)
        mouse(plot, QtCore.QEvent.Type.MouseButtonRelease, corner + QtCore.QPointF(100, 75), left)
        look = plot.draw_style().texts[0]
        self.assertGreater(look.x, 0.15)
        self.assertGreater(look.y, 0.15)
        self.assertEqual(plot.plot.vb.viewRange(), before)                                  # (the map not moved)
        self.assertTrue(text.is_chosen())                                                   # chosen: its frame
        self.assertTrue(text._frame.isVisible())
        parts = clipboard.vector_parts(plot)                                                # (not in copies)
        self.assertFalse(any(b"#00a0ff" in svg for svg, _ in parts))
        self.assertTrue(text._frame.isVisible())
        # Double click: changed; Delete: gone
        original = QtWidgets.QInputDialog.getText
        QtWidgets.QInputDialog.getText = staticmethod(lambda *args, **kwargs: ("(b)", True))
        try:
            plot.edit_text(text)
        finally:
            QtWidgets.QInputDialog.getText = original
        self.assertEqual((text.toPlainText(), plot.draw_style().texts[0].text), ("(b)", "(b)"))
        text.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Delete,
                                           QtCore.Qt.KeyboardModifier.NoModifier))
        self.assertEqual((plot.texts(), plot.draw_style().texts), ([], []))
        self.assertIsNone(text.scene())

    def test_text_formats_on_the_map_and_in_copies(self):
        plot = self.plot
        plain = ImageText("T < 1 K  &  x_2", x=0.1, y=0.1, size=16)                         # (no tags: as typed)
        scripts = ImageText("E<sub>F</sub> 10<SUP>3</SUP>", x=0.1, y=0.5, size=16, italic=True, underline=True)
        plot.set_draw_style(ImageDrawStyle(texts=[plain, scripts]))
        first, second = plot.texts()
        self.assertEqual(first.toPlainText(), "T < 1 K  &  x_2")
        self.assertEqual(second.toPlainText(), "EF 103")
        self.assertIn("vertical-align:sub", second.toHtml())
        self.assertIn("vertical-align:super", second.toHtml())
        self.assertEqual(ImageText.from_dict({"text": "(a)"}), ImageText("(a)"))            # (older texts)
        svg = b"".join(part for part, _ in plot.vector_map()[0])
        self.assertIn(b"T &lt; 1 K", svg)
        self.assertIn(b'font-style="italic"', svg)
        letters = re.findall(rb'font-size="([\d.]+)"[^>]*>([^<]*)<', svg)
        sizes = {text: float(size) for size, text in letters}
        self.assertLess(sizes[b"F"], sizes[b"E"])                                           # (smaller, lowered)
        self.assertLess(sizes[b"3"], sizes[b" 10"] if b" 10" in sizes else sizes[b"10"])

    def test_insert_texts_dialog(self):
        plot = self.plot
        plot.set_draw_style(ImageDrawStyle(font_size=12))                                   # (another look: kept)
        dialog = ImageTextsDialog(plot.draw_style(), apply=plot.set_draw_style)
        try:
            self.assertEqual(dialog.windowTitle(), "Insert texts")
            self.assertFalse(dialog.text_fields.isEnabled())                                # none yet
            dialog.btn_add_text.click()                                                     # Add (the button)
            self.assertEqual([t.toPlainText() for t in plot.texts()], ["Text"])             # on the map at once
            self.assertEqual((dialog.list_texts.count(), dialog.edit_text.text()), (1, "Text"))
            self.assertTrue(dialog.text_fields.isEnabled())
            dialog.edit_text.setText("2 nm")
            dialog.edit_text.textEdited.emit("2 nm")
            dialog.spin_text_size.setValue(20)
            dialog.check_text_bold.setChecked(True)
            look = plot.draw_style().texts[0]
            self.assertEqual((look.text, look.size, look.bold), ("2 nm", 20.0, True))
            self.assertEqual(dialog.list_texts.item(0).text(), "2 nm")
            dialog.check_text_italic.setChecked(True)                                       # Italic, Underline
            dialog.check_text_underline.setChecked(True)
            look = plot.draw_style().texts[0]
            self.assertEqual((look.bold, look.italic, look.underline), (True, True, True))
            item_font = plot.texts()[0].textItem.font()
            self.assertTrue(item_font.bold() and item_font.italic() and item_font.underline())
            dialog.check_text_italic.setChecked(False)
            self.assertFalse(plot.draw_style().texts[0].italic)
            # X₂ / X²: the characters chosen as a subscript / superscript; nothing chosen: at the cursor
            dialog.edit_text.setText("Bi2Se3")
            dialog.edit_text.textEdited.emit("Bi2Se3")
            dialog.edit_text.setSelection(2, 1)
            dialog.btn_script["sub"].click()
            dialog.edit_text.setSelection(len("Bi<sub>2</sub>Se"), 1)                       # (the 3)
            dialog.btn_script["sub"].click()
            self.assertEqual(plot.draw_style().texts[0].text, "Bi<sub>2</sub>Se<sub>3</sub>")
            self.assertEqual(plot.texts()[0].toPlainText(), "Bi2Se3")
            self.assertIn("vertical-align:sub", plot.texts()[0].toHtml())
            self.assertEqual(dialog.list_texts.item(0).text(), "Bi2Se3")                    # (the list: plain)
            dialog.edit_text.setCursorPosition(len(dialog.edit_text.text()))
            dialog.btn_script["sup"].click()
            self.assertEqual(dialog.edit_text.text(), "Bi<sub>2</sub>Se<sub>3</sub><sup></sup>")
            self.assertEqual(dialog.edit_text.cursorPosition(), len("Bi<sub>2</sub>Se<sub>3</sub><sup>"))
            dialog.edit_text.undo()                                                         # Ctrl+Z: the map follows
            self.assertNotIn("<sup>", dialog.edit_text.text())
            self.assertEqual(plot.draw_style().texts[0].text, dialog.edit_text.text())
            self.assertEqual(plot.draw_style().font_size, 12.0)                             # the rest of the look
            dialog.remove_text()
            self.assertEqual(plot.texts(), [])
            dialog.add_text("(a)")
            dialog.reject()                                                                 # Cancel: as before
            self.assertEqual(plot.draw_style(), ImageDrawStyle(font_size=12))
            self.assertEqual(plot.texts(), [])
        finally:
            dialog.deleteLater()
        # Image drawn settings: the axes only (no Texts tab), the texts kept as they are
        plot.set_draw_style(ImageDrawStyle(texts=[ImageText("(a)")]))
        settings = ImageDrawSettingsDialog(plot.draw_style(), {"x": "X", "y": "Y"}, {"x": False, "y": False},
                                           apply=plot.set_draw_style)
        try:
            self.assertEqual([settings.tabs.tabText(k) for k in range(settings.tabs.count())],
                             ["Axes", "Titles, lines, colours and font", "Saved settings"])
            settings.spin_font.setValue(16)
            settings.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.RestoreDefaults).click()
            self.assertEqual(plot.draw_style(), ImageDrawStyle(texts=[ImageText("(a)")]))  # Default: texts kept
        finally:
            settings.deleteLater()

    def test_titles_stay_centred_on_the_image(self):
        """The titles of the axes of a map (and of the colour bar) at the middle of the image's sides whenever their
        text changes — renamed longer, larger or bold — not where the title before was centred."""
        plot = self.plot
        item = plot.plot

        def off_centre(side: str) -> float:
            axis = item.getAxis(side)
            title = axis.label.mapRectToScene(axis.label.boundingRect()).center()
            area = item.vb.sceneBoundingRect().center()  # (the image: the plot area is fitted to it)
            return abs(title.x() - area.x()) if side in ("bottom", "top") else abs(title.y() - area.y())

        plot.set_draw_style(ImageDrawStyle(font_size=11, bold_titles=True))  # the look first (fonts)...
        APP.processEvents()
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(title="Distance along the fast scan direction"),  # ...renamed
                                           y=AxisLook(title="Distance along the slow scan direction"),
                                           font_size=11, bold_titles=True))
        APP.processEvents()
        for side in ("bottom", "left"):  # (pyqtgraph alone: where the short titles "X", "Y" were centred)
            self.assertLess(off_centre(side), 2.0, side)
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(title="X"), font_size=11, bold_titles=True))  # shorter again
        APP.processEvents()
        self.assertLess(off_centre("bottom"), 2.0)
        bar = plot.colorbar.axis
        bar.setLabel("Topography, the height of the surface", units="m")       # the colour bar's title renamed
        APP.processEvents()
        title = bar.label.mapRectToScene(bar.label.boundingRect()).center()
        self.assertLess(abs(title.y() - bar.sceneBoundingRect().center().y()), 2.0)

    def test_dialog_titles_with_letters_formatted_and_symbols(self):
        """The titles in the second tab (not Axes), with their size, bold / italic and unit: each with B, I, U, X₂, X²
        for the letters chosen and Ω for Greek letters and symbols — drawn formatted on the map at once."""
        plot = self.plot
        dialog = ImageDrawSettingsDialog(plot.draw_style(), {"x": "X", "y": "Y"}, {"x": False, "y": False},
                                         apply=plot.set_draw_style)
        try:
            titles_tab = dialog.tabs.widget(1)
            for side in SIDES:
                self.assertTrue(titles_tab.isAncestorOf(dialog.edit_title[side]), side)
                self.assertTrue(titles_tab.isAncestorOf(dialog.check_title[side]), side)
            self.assertFalse(dialog.tabs.widget(0).isAncestorOf(dialog.edit_title["bottom"]))
            titles_box = dialog.edit_title["bottom"].parentWidget()                          # Titles and font:
            self.assertEqual(titles_box.title(), "Titles and font")
            for widget in (dialog.combo_font, dialog.spin_font, dialog.spin_title_font, dialog.check_bold,
                           dialog.check_italic, dialog.combo_unit):                         # (the font with them)
                self.assertTrue(titles_box.isAncestorOf(widget))
            buttons = dialog.btn_title_tag["left"]
            self.assertEqual([b.text() for b in buttons.values()], ["B", "I", "U", "X₂", "X²", "Ω", "$x$"])
            edit = dialog.edit_title["left"]
            edit.setText("dIdV")
            edit.setSelection(0, 2)                                                         # "dI"
            buttons["i"].click()
            edit.setSelection(len("<i>dI</i>"), 0)
            edit.setCursorPosition(len("<i>dI</i>"))
            edit.insert("/")
            edit.setSelection(len("<i>dI</i>/"), 2)                                         # "dV"
            buttons["i"].click()
            edit.setCursorPosition(len(edit.text()))
            buttons["sub"].click()                                                          # nothing chosen: next
            edit.insert("tip")
            edit.setCursorPosition(0)
            table = buttons["symbols"].menu().actions()[0].defaultWidget()
            next(c for c in table.findChildren(QtWidgets.QToolButton) if c.text() == "Δ").click()
            self.assertEqual(edit.text(), "Δ<i>dI</i>/<i>dV</i><sub>tip</sub>")
            APP.processEvents()
            self.assertEqual(plot.draw_style().y.title, "Δ<i>dI</i>/<i>dV</i><sub>tip</sub>")  # the map follows
            label = plot.plot.getAxis("left").label
            self.assertTrue(label.toPlainText().startswith("ΔdI/dVtip"))                    # (tags: formatting)
            fragments, block = [], label.document().begin()
            while block.isValid():
                it = block.begin()
                while not it.atEnd():
                    fragments.append(it.fragment())
                    it += 1
                block = block.next()
            looks = {f.text(): f.charFormat() for f in fragments if f.isValid()}
            self.assertTrue(looks["dI"].fontItalic())
            self.assertEqual(looks["tip"].verticalAlignment(), QtGui.QTextCharFormat.VerticalAlignment.AlignSubScript)
            dialog.show_axis("bottom")                                                      # (a double click)
            self.assertEqual(dialog.tabs.currentIndex(), 1)
        finally:
            dialog.reject()
            dialog.deleteLater()

    def test_dialog_numbers_colours_font_and_journal(self):
        plot = self.plot
        dialog = ImageDrawSettingsDialog(plot.draw_style(), {"x": "X", "y": "Y"}, {"x": False, "y": False},
                                         apply=plot.set_draw_style, units={"x": (NM, "nm"), "y": (NM, "nm")})

        def type_step(side: str, text: str) -> None:
            dialog.edit_step[side].setText(text)
            dialog.edit_step[side].editingFinished.emit()
        try:
            type_step("bottom", "2")                                                        # a number alone: nm
            self.assertEqual(dialog.edit_step["bottom"].text(), "2 nm")
            self.assertAlmostEqual(plot.draw_style().x.step, 2 * NM)
            self.assertFalse(dialog.spin_ticks["bottom"].isEnabled())                       # (the spacing instead)
            type_step("left", "500 pm")                                                     # with its own unit
            self.assertEqual(dialog.edit_step["left"].text(), "0.5 nm")
            self.assertAlmostEqual(plot.draw_style().y.step, 0.5 * NM)
            type_step("left", "abc")                                                        # not a number: none
            self.assertEqual((dialog.edit_step["left"].text(), plot.draw_style().y.step), ("", 0.0))
            dialog.spin_ticks["left"].setValue(5)
            self.assertFalse(dialog.check_ends["left"].isEnabled())                         # (5 from end to end)
            dialog.spin_decimals["bottom"].setValue(1)
            dialog.check_ends["bottom"].setChecked(False)
            dialog.combo_angle["left"].setCurrentIndex(dialog.combo_angle["left"].findData(90))
            look = plot.draw_style()
            self.assertEqual((look.x.decimals, look.x.number_ends, look.y.angle), (1, False, 90))
            dialog.colours["line_colour"].set_colour((255, 0, 0), emit=True)
            self.assertEqual(plot.draw_style().line_colour, (255, 0, 0))
            self.assertEqual(plot.plot.getAxis("left").pen().color().getRgb()[:3], (255, 0, 0))
            dialog.colours["line_colour"].auto.click()                                      # Auto: the program's
            self.assertIsNone(plot.draw_style().line_colour)
            numbers = dialog.colours["number_colour"]
            dialog.colours["background"].set_colour((20, 20, 20), emit=True)                # a dark background
            self.assertEqual(plot.draw_style().background, (20, 20, 20))
            self.assertEqual(plot.backgroundBrush().color().getRgb()[:3], (20, 20, 20))
            self.assertEqual(numbers.shown_colour().getRgb()[:3], LIGHT_ON_DARK)            # Auto shown as drawn
            dialog.colours["background"].auto.click()                                       # Auto: white again
            self.assertIsNone(plot.draw_style().background)
            self.assertEqual(dialog.colours["background"].shown_colour().getRgb()[:3], (255, 255, 255))
            self.assertEqual(numbers.shown_colour().getRgb()[:3],                           # (the program's)
                             pg.mkColor(pg.getConfigOption("foreground")).getRgb()[:3])
            dialog.combo_unit.setCurrentIndex(dialog.combo_unit.findData("[]"))
            dialog.spin_title_font.setValue(14)
            dialog.check_bold.setChecked(True)
            look = plot.draw_style()
            self.assertEqual((look.unit_style, look.title_size, look.bold_titles), ("[]", 14.0, True))
            dialog.edit_title["bottom"].setText("Distance")
            dialog.edit_title["bottom"].textEdited.emit("Distance")
            dialog.btn_journal.click()                                                      # Journal style
            look = plot.draw_style()
            self.assertEqual((look.font_family, look.line_colour, look.x.title), ("Arial", (0, 0, 0), "Distance"))
            self.assertEqual(dialog.edit_step["bottom"].text(), "")                         # (round numbers)
            dialog.reject()                                                                 # Cancel: as before
            self.assertEqual(plot.draw_style(), ImageDrawStyle())
        finally:
            dialog.deleteLater()

    def test_dialog_live_and_cancel(self):
        plot = self.plot
        dialog = ImageDrawSettingsDialog(plot.draw_style(), {"x": "X", "y": "Y"}, {"x": False, "y": False},
                                         apply=plot.set_draw_style)
        try:
            self.assertEqual(dialog.edit_title["bottom"].placeholderText(), "X")
            self.assertEqual(dialog.edit_title["top"].placeholderText(), "X")
            self.assertEqual(dialog.edit_title["right"].placeholderText(), "Y")
            self.assertFalse(dialog.check_log["x"].isEnabled())                             # values from 0: no log
            self.assertEqual(dialog.combo_direction["top"].currentData(), "none")           # (the frame at first)
            self.assertFalse(dialog.check_numbers["top"].isChecked())
            dialog.spin_line.setValue(3.0)                                                  # the map follows
            self.assertEqual(plot.draw_style().line_width, 3.0)
            dialog.check_shown["right"].setChecked(False)
            self.assertFalse(plot.plot.getAxis("right").isVisible())
            top = plot.plot.getAxis("top")
            dialog.check_numbers["top"].setChecked(True)                                    # the top axis numbered,
            dialog.combo_direction["top"].setCurrentIndex(dialog.combo_direction["top"].findData("both"))
            self.assertTrue(top.style["showValues"] and top.ticks_both)                     # ticks across its line
            dialog.combo_direction["left"].setCurrentIndex(dialog.combo_direction["left"].findData("in"))
            self.assertEqual(plot.plot.getAxis("left").style["tickLength"], -5)
            self.assertEqual(plot.plot.getAxis("bottom").style["tickLength"], 5)            # (the others as they were)
            self.assertEqual(plot.draw_style().top.tick_direction, "both")
            dialog.reject()                                                                 # Cancel: as before
            self.assertEqual(plot.draw_style(), ImageDrawStyle())
            self.assertTrue(plot.plot.getAxis("right").isVisible())
            self.assertFalse(top.style["showValues"] or top.ticks_both)
        finally:
            dialog.deleteLater()


def settle(seconds: float = 0.5) -> None:
    """Let the layouts and the window follow (a few rounds of resizing, each after the event loop)."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.01)


class ImageSizeTests(unittest.TestCase):
    """Image drawn settings ▸ Image size: the image alone drawn exactly that size, the window fitted to it."""

    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        flush_deletes()

    def open(self, dataset):
        from yispm.gui.data_windows import create_data_window
        window = create_data_window(dataset)
        window.resize(1000, 800)
        window.show()
        settle(0.2)
        self.windows.append(window)
        return window, window.map_plot()

    @staticmethod
    def wide_image() -> ImageData:
        z = np.random.default_rng(1).normal(size=(64, 128))
        return ImageData(name="wide", source_path=Path("wide"), source_format="test", x_size=200 * NM,
                         y_size=100 * NM, channels=[Channel(name="Z", unit="m", data=z)])

    def test_image_keeping_its_proportions(self):
        window, plot = self.open(self.wide_image())
        self.assertAlmostEqual(plot.fixed_aspect(), 2.0)
        before = window.size()
        plot.set_draw_style(ImageDrawStyle(image_size=(500.0, 250.0, "px")))
        settle()
        np.testing.assert_allclose(plot.image_area(), (500.0, 250.0), atol=0.5)        # the image itself
        self.assertLess(window.width(), before.width())                                 # the window fitted to it
        free = plot._plot_room()
        self.assertLess(max(abs(free[0] - 500.0), abs(free[1] - 250.0)), 2.0)          # (no white room around)
        plot.set_draw_style(ImageDrawStyle(image_size=(8.0, 4.0, "cm")))                # 8 cm as copied and saved
        settle()
        np.testing.assert_allclose(plot.image_area(), (8.0 / 2.54 * 96, 4.0 / 2.54 * 96), atol=0.5)
        state = plot.view_state()                                                       # kept: copies, sessions
        _other, other_plot = self.open(self.wide_image())
        other_plot.apply_view_state(state)
        settle()
        self.assertEqual(other_plot.draw_style().image_size, (8.0, 4.0, "cm"))
        np.testing.assert_allclose(other_plot.image_area(), (8.0 / 2.54 * 96, 4.0 / 2.54 * 96), atol=0.5)
        self.assertIsNone(other_plot.draw_style().look_only().image_size)              # (not given to other maps)
        plot.set_draw_style(ImageDrawStyle())                                           # none: the image fills
        window.resize(900, 700)
        settle(0.3)
        self.assertGreater(plot.image_area()[0], 600)

    def test_gate_map_filling_its_room(self):
        from yispm.processing.gate import GATE_FORMAT
        v, g = np.linspace(-0.3, 0.3, 61), np.linspace(-40, 40, 41)
        gate = GridData(name="gate.dat", source_path=Path("gate.dat"), source_format=GATE_FORMAT,
                        channels=[Channel(name="dIdV", unit="S", data=(np.abs(v)[None, :] + 0 * g[:, None])[None])],
                        sweep=Axis(name="Bias", unit="V", values=v), line_axis=Axis(name="Gate", unit="V", values=g))
        window, plot = self.open(gate)
        self.assertIsNone(plot.fixed_aspect())                                          # any width and height
        plot.set_draw_style(ImageDrawStyle(image_size=(420.0, 300.0, "px")))
        settle()
        np.testing.assert_allclose(plot.image_area(), (420.0, 300.0), atol=0.5)
        self.assertGreater(window.cuts.width(), 100)                                    # the cuts beside it kept

    def test_dialog_size_box(self):
        plot = ImagePlot()
        try:
            dialog = ImageDrawSettingsDialog(ImageDrawStyle(), {"x": "X", "y": "Y"}, {"x": False, "y": False},
                                             apply=plot.set_draw_style, image_area=(400.0, 200.0), aspect=2.0)
            self.assertFalse(dialog.check_size.isChecked())
            self.assertEqual((dialog.spin_width.value(), dialog.spin_height.value()), (400.0, 200.0))  # (as now)
            self.assertFalse(dialog.spin_width.isEnabled())
            dialog.check_size.setChecked(True)
            self.assertEqual(plot.draw_style().image_size, (400.0, 200.0, "px"))
            dialog.spin_width.setValue(600)                                             # the proportions kept
            self.assertEqual(dialog.spin_height.value(), 300.0)
            self.assertEqual(plot.draw_style().image_size, (600.0, 300.0, "px"))
            dialog.combo_size_unit.setCurrentIndex(dialog.combo_size_unit.findData("cm"))  # the same size in cm
            self.assertAlmostEqual(dialog.spin_width.value(), 600 / 96 * 2.54, delta=0.006)  # (to 0.01 cm)
            self.assertEqual(plot.draw_style().image_size[2], "cm")
            dialog.reject()                                                             # Cancel: as before
            self.assertIsNone(plot.draw_style().image_size)
            dialog.deleteLater()
            free = ImageDrawSettingsDialog(ImageDrawStyle(image_size=(5.0, 3.0, "cm")), {"x": "X", "y": "Y"},
                                           {"x": False, "y": False}, image_area=(400.0, 200.0))
            self.assertTrue(free.check_size.isChecked())
            self.assertEqual(free.combo_size_unit.currentData(), "cm")
            free.spin_width.setValue(7.0)                                               # (fills its room: free)
            self.assertEqual(free.draw_style().image_size, (7.0, 3.0, "cm"))
            free.deleteLater()
        finally:
            plot.deleteLater()
            flush_deletes()

    def test_kept_and_read_back(self):
        style = ImageDrawStyle(image_size=(6.5, 4.0, "cm"))
        self.assertEqual(ImageDrawStyle.from_dict(style.to_dict()).image_size, (6.5, 4.0, "cm"))
        for wrong in ([0, 4, "cm"], [5, 4, "in"], "big", [5]):
            self.assertIsNone(ImageDrawStyle.from_dict({"image_size": wrong}).image_size)
        own = ImageDrawStyle(image_size=(300.0, 300.0, "px"))
        self.assertEqual(ImageDrawStyle(font_size=12).given_to(own).image_size, (300.0, 300.0, "px"))


class LogScaleTests(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(positive_axes())
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()
        self.plot = self.window.plot

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        flush_deletes()

    def test_log10_axis(self):
        plot = self.plot
        x0, y0, w, h = plot.extent
        self.assertTrue(plot.log_possible("x") and plot.log_possible("y"))
        plot.set_draw_style(ImageDrawStyle(x=AxisLook(log=True)))
        self.assertEqual(plot.log_axes(), (True, False))
        bottom = plot.plot.getAxis("bottom")
        self.assertTrue(bottom.logMode)
        rect = plot.image.mapRectToParent(plot.image.boundingRect())                         # drawn over log10 of X
        self.assertAlmostEqual(rect.left(), math.log10(x0))
        self.assertAlmostEqual(rect.right(), math.log10(x0 + w))
        self.assertFalse(plot.plot.vb.state["aspectLocked"])
        # The mouse at log10(100 Hz) reads the pixel of 100 Hz
        scene = plot.plot.vb.mapViewToScene(QtCore.QPointF(2.0, y0 + h / 2))
        x, _y, _row, col = plot._pixel_at(scene)
        self.assertAlmostEqual(x, 100.0, places=6)
        self.assertEqual(col, int((100.0 - x0) / w * 100))
        lo, hi = bottom.range
        numbered = bottom.tickValues(lo, hi, 400)[0][1]
        self.assertTrue({1.0, 2.0, 3.0} <= {round(v, 9) for v in numbered})                # decades: 10 Hz … 1 kHz
        state = plot.view_state()                                                          # kept with the window
        plot.set_draw_style(ImageDrawStyle())
        self.assertEqual(plot.log_axes(), (False, False))
        plot.apply_view_state(state)
        self.assertEqual(plot.log_axes(), (True, False))
        picture = plot.map_image(min_size=10)                                              # copies: as shown
        self.assertGreater(picture.width(), 100)                                           # (resampled on log X)

    def test_log_resample(self):
        values = np.arange(4.0)[None, :]                                                   # 4 pixels: 1 … 5 (edges)
        resampled = log_resample(values, 1.0, 4.0, axis=1)
        self.assertEqual(resampled.shape, (1, 256))
        centres = 10 ** (np.log10(5.0) * (np.arange(256) + 0.5) / 256)
        np.testing.assert_array_equal(resampled[0], np.clip(np.floor(centres - 1.0), 0, 3))  # each the pixel there
        smooth = log_resample(values, 1.0, 4.0, axis=1, smooth=True)
        self.assertTrue(np.all(np.diff(smooth[0]) >= 0))
        self.assertEqual(EndValuesAxis.log_values(0.0, 2.0)[0][1], [0.0, 1.0, 2.0])         # decades numbered
        self.assertEqual(len(EndValuesAxis.log_values(0.0, 2.0)[1][1]), 16)                 # 2 … 9 of two decades
        np.testing.assert_allclose(EndValuesAxis.log_values(0.0, 0.9)[0][1], [0.0, math.log10(2), math.log10(5)])


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1400, 900)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def test_action_and_tools_on_log_axes(self):
        main = self.main
        window = main.add_data_window(positive_axes()).widget()
        APP.processEvents()
        self.assertTrue(main.act_image_drawing.isEnabled())
        button = main.image_drawing_button                                                 # (its list: copy, paste)
        self.assertIs(button.defaultAction(), main.act_image_drawing)
        self.assertIn(button, [main.image_toolbar.widgetForAction(a) for a in main.image_toolbar.actions()])
        self.assertEqual(button.menu().actions()[1:], [main.act_copy_image_design, main.act_paste_image_design])
        self.assertFalse(main.act_image_drawing.icon().isNull())
        original = ImageDrawSettingsDialog.exec

        def log_x(dialog):
            self.assertTrue(dialog.check_log["x"].isEnabled())
            dialog.check_log["x"].setChecked(True)
            return QtWidgets.QDialog.DialogCode.Accepted
        ImageDrawSettingsDialog.exec = log_x
        try:
            self.assertTrue(main.image_drawing_dialog())
        finally:
            ImageDrawSettingsDialog.exec = original
        self.assertEqual(window.plot.log_axes(), (True, False))
        main.toggle_profile()                                                              # drawn in linear axes:
        self.assertIsNone(main._profile)                                                   # refused, with a message
        self.assertIn("log10 axis", main.statusBar().currentMessage())

    def test_ok_to_all_maps(self):
        main = self.main
        first = main.add_data_window(ramp_image(name="a"))
        second = main.add_data_window(ramp_image(name="b")).widget()
        APP.processEvents()
        second.plot.set_draw_style(ImageDrawStyle(x=AxisLook(title="Distance"), texts=[ImageText("(b)")]))
        main.mdi.setActiveSubWindow(first)
        original = ImageDrawSettingsDialog.exec
        ImageDrawSettingsDialog.exec = lambda dialog: (dialog.btn_journal.click(), dialog.btn_all.click(),
                                                       QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            self.assertTrue(main.image_drawing_dialog())
        finally:
            ImageDrawSettingsDialog.exec = original
        for window in (first.widget(), second):
            self.assertEqual(window.plot.draw_style().font_family, "Arial")                 # the look to every map
        look = second.plot.draw_style()
        self.assertEqual((look.x.title, [t.text for t in look.texts]), ("Distance", ["(b)"]))  # its own kept
        self.assertIn("2 map(s)", main.statusBar().currentMessage())

    def test_copy_and_paste_image_design(self):
        """Copy Image Design on a map, Paste Image Design on another: its drawn settings (titles, fonts, texts, image
        size), colour bar, scale bar look and palette; its data and contrast its own."""
        main = self.main
        first = main.add_data_window(ramp_image(name="a"))
        second = main.add_data_window(ramp_image(top=1 * NM, name="b"))
        APP.processEvents()
        source, target = first.widget(), second.widget()
        self.assertFalse(main.act_paste_image_design.isEnabled())                          # nothing copied yet
        source.plot.set_draw_style(ImageDrawStyle(x=AxisLook(title="Distance"), font_family="Arial",
                                                  texts=[ImageText("(a)")]))
        source.plot.set_colorbar_style(ColourBarStyle(ticks=3, decimals=1, width=30))
        source.plot.set_colorbar_visible(False)
        source.set_colormap("Gray")
        source.set_colours_reversed(True)
        main._set_scale_bar(source.plot, dataclasses.replace(source.plot.scale_bar, percent=35.0,
                                                             colour=(255, 0, 0), default_colour=False))
        levels = target.plot.image.getLevels()
        main.mdi.setActiveSubWindow(first)
        APP.processEvents()
        self.assertIsNotNone(main.copy_image_design())
        main.mdi.setActiveSubWindow(second)
        APP.processEvents()
        self.assertTrue(main.act_paste_image_design.isEnabled())
        self.assertTrue(main.paste_image_design())
        look = target.plot.draw_style()
        self.assertEqual((look.x.title, look.font_family, [t.text for t in look.texts]), ("Distance", "Arial", ["(a)"]))
        self.assertEqual((target.plot.colorbar_style().ticks, target.plot.colorbar_style().width), (3, 30))
        self.assertFalse(target.plot.colorbar_visible())
        self.assertEqual((target.colormap_name, target.reversed_colours), ("Gray", True))
        self.assertEqual((target.plot.scale_bar.percent, target.plot.scale_bar.colour), (35.0, (255, 0, 0)))
        np.testing.assert_allclose(target.plot.image.getLevels(), levels)                  # its contrast its own
        self.assertEqual(source.plot.draw_style().texts[0].text, "(a)")                    # (the source unchanged)

    def test_insert_texts_on_every_map(self):
        """Image tool bar ▸ Insert texts: on an image, the map of a grid and the map of a line spectroscopy."""
        from yispm.io import load_file
        from yispm.io.createc import read_vert_line

        from . import synthetic_files as sf

        main = self.main
        self.assertIn(main.act_insert_texts, main.image_toolbar.actions())
        self.assertFalse(main.act_insert_texts.icon().isNull())
        tmp = tempfile.TemporaryDirectory()
        grid_path, _ = sf.write_nanonis_3ds(Path(tmp.name) / "grid.3ds")
        datasets = {"image": ramp_image(), "grid": load_file(grid_path)[0],
                    "line": read_vert_line(sf.write_createc_line(Path(tmp.name), n=5))}
        original = ImageTextsDialog.exec
        ImageTextsDialog.exec = lambda dialog: (dialog.btn_add_text.click(), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            for name, dataset in datasets.items():
                with self.subTest(window=name):
                    window = main.add_data_window(dataset).widget()
                    APP.processEvents()
                    self.assertTrue(main.act_insert_texts.isEnabled())
                    self.assertTrue(main.insert_texts_dialog())
                    self.assertEqual([t.toPlainText() for t in window.map_plot().texts()], ["Text"])
                    self.assertEqual([t.text for t in window.map_plot().draw_style().texts], ["Text"])
        finally:
            ImageTextsDialog.exec = original
            tmp.cleanup()

    def test_delete_key_removes_the_chosen_text(self):
        """The main window's Delete (also Localize acquisition's key): the text chosen on the map goes first."""
        main = self.main
        window = main.add_data_window(ramp_image()).widget()
        APP.processEvents()
        window.plot.set_draw_style(ImageDrawStyle(texts=[ImageText("(a)"), ImageText("(b)", y=0.5)]))
        self.assertFalse(main.delete_on_map())                                             # none chosen: nothing
        first, second = window.plot.texts()
        second.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)                            # (clicked)
        self.assertTrue(second.is_chosen())
        self.assertTrue(main.delete_on_map())
        self.assertEqual([t.text for t in window.plot.draw_style().texts], ["(a)"])
        self.assertEqual(window.plot.texts(), [first])

    def test_z_recalibrated_into_nm(self):
        """The user's case: heights 0 … 257.769 pm recalibrated with the destination unit nm (× 0.001): the new
        window's colour bar writes nm (it chose pm again, "recalibrated (no change)")."""
        main = self.main
        source = main.add_data_window(ramp_image())
        APP.processEvents()
        original = ImageRecalibrateDialog.exec

        def to_nm(dialog):
            self.assertEqual(dialog.page_z.source_unit, "pm")
            dialog.page_z.combo_unit.setCurrentText("nm")
            return QtWidgets.QDialog.DialogCode.Accepted
        ImageRecalibrateDialog.exec = to_nm
        try:
            main.mdi.setActiveSubWindow(source)
            new = main.recalibrate_image_dialog().widget()
        finally:
            ImageRecalibrateDialog.exec = original
        self.assertEqual(new.plot.colorbar_style().unit, "nm")
        self.assertIn("(nm)", new.plot.colorbar.axis.labelString())
        self.assertIn("Z in nm", new.processing_label.text())


if __name__ == "__main__":
    unittest.main()
