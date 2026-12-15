# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Remove Lines, Correlation, Roughness Analysis, Flooding, Image to curve and Find Maximum and Minimum."""

from __future__ import annotations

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

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import colormaps  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.analysis_tools import (CorrelationDialog, FloodingDialog, RemoveLinesDialog,  # noqa: E402
                                            RoughnessDialog, correlation_dataset, image_to_curves)
from yispm.gui.data_windows import ImageWindow, SpectrumWindow  # noqa: E402
from yispm.processing import REMOVE_LINES, analysis, apply_history, image_step_text, is_image_step  # noqa: E402

ROWS, COLS = 40, 60  # 0.1 nm pixels: 6 nm × 4 nm
ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted


def ramp() -> np.ndarray:
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 1e-12 * cols + 1e-11 * rows


def pits() -> np.ndarray:
    """A flat surface 1 nm high with three square pits (4×4, 6×6 and 2×2 pixels) 0.5 nm deep."""
    z = np.full((ROWS, COLS), 1e-9)
    for r, c, s in ((5, 5, 4), (20, 30, 6), (30, 50, 2)):
        z[r:r + s, c:c + s] = 0.5e-9
    return z


def image(z: np.ndarray, name: str = "ramp", pixel: float = 1e-10) -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * pixel,
                     y_size=rows * pixel, channels=[Channel(name="Z", unit="m", data=z, direction="forward")])


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def send(plot, kind, x: float, y: float, button=QtCore.Qt.MouseButton.LeftButton) -> None:
    scene = plot.plot.vb.mapViewToScene(QtCore.QPointF(x, y))
    point = QtCore.QPointF(plot.mapFromScene(scene))
    buttons = QtCore.Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseButtonRelease else button
    pressed = button if kind != QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.NoButton
    QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
        kind, point, plot.viewport().mapToGlobal(point.toPoint()).toPointF(), pressed, buttons,
        QtCore.Qt.KeyboardModifier.NoModifier))


def drag(plot, start, end) -> None:
    send(plot, QtCore.QEvent.Type.MouseButtonPress, *start)
    send(plot, QtCore.QEvent.Type.MouseMove, *end)
    send(plot, QtCore.QEvent.Type.MouseButtonRelease, *end)


def at(col: float, row_from_top: float) -> tuple[float, float]:
    return col * 1e-10, (ROWS - row_from_top) * 1e-10


# ------------------------------------------------------------------------------- processing
class ProcessingTests(unittest.TestCase):
    def test_remove_lines_step(self):
        z = ramp()
        z[10] = 1e-6  # a spike line
        step = {"step": REMOVE_LINES, "removals": [[10, 1, 0, COLS, "average", 0.0]]}
        self.assertTrue(is_image_step(step))
        np.testing.assert_allclose(apply_history(z, [step]), ramp(), atol=1e-20)  # (the ramp is linear)
        self.assertEqual(image_step_text(step), "lines removed (1 line, 1 time)")
        part = apply_history(z, [{"step": REMOVE_LINES, "removals": [[10, 1, 5, 10, "zero", -2.0]]}])
        self.assertTrue(np.all(part[10, 5:15] == -2.0) and part[10, 4] == 1e-6)
        self.assertFalse(is_image_step({"step": REMOVE_LINES, "removals": [[0, 1, 0, 1, "nothing"]]}))

    def test_flooding_numbers(self):
        r = analysis.flood(pits(), (1e-10, 1e-10), level=0.75e-9, mode="holes")
        self.assertEqual(r.count, 3)
        np.testing.assert_allclose(sorted(r.area), np.array([4, 16, 36]) * 1e-20)
        np.testing.assert_allclose(sorted(r.perimeter), np.array([8, 16, 24]) * 1e-10)
        np.testing.assert_allclose(sorted(r.volume), np.array([4, 16, 36]) * 1e-20 * 0.25e-9)
        np.testing.assert_allclose(r.max_height, 0.25e-9)
        self.assertAlmostEqual(r.bearing_ratio(), 56 / (ROWS * COLS))
        bigger = analysis.flood(pits(), (1e-10, 1e-10), level=0.75e-9, min_area=10e-20)
        self.assertEqual(bigger.count, 2)                                    # Min. Size
        hills = analysis.flood(pits(), (1e-10, 1e-10), level=0.75e-9, mode="hills")
        self.assertEqual(hills.count, 1)                                     # the surface around the pits
        filled = analysis.flood(pits(), (1e-10, 1e-10), level=0.75e-9, mode="hills", fill_hills=True)
        self.assertAlmostEqual(filled.area[0], ROWS * COLS * 1e-20)         # Include hills in holes: the pits too

    def test_correlation_and_roughness(self):
        z = np.random.default_rng(0).normal(size=(32, 48))
        auto = analysis.correlation(z, normalize=True)
        self.assertEqual(auto.shape, (96, 96))                               # square, size × 2
        self.assertAlmostEqual(auto[48, 48], 1.0)
        self.assertEqual(analysis.correlation(z, duplicate=False, periodic=True).shape, (48, 48))
        r = analysis.roughness(np.array([[0.0, 1.0], [2.0, 3.0]]), bins=3)
        self.assertAlmostEqual(r.rms, math.sqrt(1.25))
        self.assertAlmostEqual(r.average_roughness, 1.0)
        self.assertEqual(list(r.counts), [1, 1, 2])
        limited = analysis.roughness(np.array([[0.0, 1.0], [2.0, 3.0]]), limits=(0.5, 3.0))
        self.assertEqual((limited.count, limited.minimum), (3, 1.0))
        slope = np.add.outer(np.zeros(11), np.arange(11.0))                  # z = x: a 45° slope
        self.assertAlmostEqual(analysis.surface_area(slope, (1.0, 1.0)), 121 * math.sqrt(2))

    def test_extremes(self):
        z = ramp()
        (high, hr, hc), (low, lr, lc) = analysis.extremes(z, [5, 15, 10, 20])
        self.assertEqual((hr, hc, lr, lc), (14, 19, 5, 10))
        self.assertAlmostEqual(high, z[14, 19])
        self.assertAlmostEqual(low, z[5, 10])


# ------------------------------------------------------------------------------- windows
class DialogTests(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(image(ramp()))
        self.window.resize(500, 450)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        flush_deletes()

    def test_remove_lines_dialog(self):
        dialog = RemoveLinesDialog(self.window.processed_data(), "Gray", zero=0.0)
        dialog.slider.setValue(12)                                           # the vertical slider: the line
        self.assertEqual(dialog.spin_first_line.value(), 12)
        from PySide6 import QtTest
        QtTest.QTest.keyClick(dialog.slider, QtCore.Qt.Key.Key_Up)          # Up: the line up on the image...
        self.assertEqual(dialog.spin_first_line.value(), 11)                 # (line 0 at the top)
        QtTest.QTest.keyClick(dialog.slider, QtCore.Qt.Key.Key_Down)         # ...Down: down
        QtTest.QTest.keyClick(dialog.slider, QtCore.Qt.Key.Key_Down)
        self.assertEqual(dialog.spin_first_line.value(), 13)
        dialog.slider.setValue(12)
        dialog.range.set_values(10, 30)                                      # the bar on top: the columns
        self.assertEqual((dialog.spin_first_col.value(), dialog.spin_cols.value()), (10, 20))
        dialog.spin_lines.setValue(2)
        self.assertEqual(dialog.preview.regions, [[12, 14, 10, 30]])        # shown on the image
        dialog.apply()
        dialog.style_radios["zero"].setChecked(True)
        dialog.spin_first_line.setValue(30)
        dialog.apply()
        self.assertEqual(len(dialog.removals), 2)
        dialog.undo()
        self.assertEqual(len(dialog.removals), 1)
        self.assertTrue(dialog.btn_redo.isEnabled())
        dialog.redo()
        step = dialog.step()
        self.assertEqual(step["removals"][1][4], "zero")
        np.testing.assert_allclose(dialog.result(), apply_history(self.window.processed_data(), [step]))
        dialog.btn_end.click()                                               # >|: to the right edge
        self.assertEqual(dialog.range.values(), (10, COLS))
        dialog.deleteLater()

    def test_remove_lines_arrow_keys(self):
        """Up / Down: the lines, as a block; Left / Right: the handle of the bar clicked last; Shift: ten at a time;
        in a number field, its own arrows (user's wish)."""
        from PySide6 import QtTest
        dialog = RemoveLinesDialog(self.window.processed_data(), "Gray", zero=0.0)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        APP.processEvents()
        key, keys, shift = QtTest.QTest.keyClick, QtCore.Qt.Key, QtCore.Qt.KeyboardModifier.ShiftModifier
        dialog.spin_first_line.setValue(12)
        dialog.spin_lines.setValue(3)
        key(dialog.btn_apply, keys.Key_Down)                                 # wherever the focus (a button too)
        self.assertEqual(dialog.spin_first_line.value(), 13)
        self.assertEqual(len(dialog.removals), 0)                            # (the button not pressed)
        key(dialog.slider, keys.Key_Up, shift)                               # ten lines up
        self.assertEqual(dialog.spin_first_line.value(), 3)
        key(dialog.slider, keys.Key_Up, shift)                               # stops at the top
        self.assertEqual(dialog.spin_first_line.value(), 0)
        dialog.spin_first_line.setValue(ROWS - 4)
        for _ in range(3):
            key(dialog.slider, keys.Key_Down)                                # stops at the bottom, as a block
        self.assertEqual((dialog.spin_first_line.value(), dialog.spin_lines.value()), (ROWS - 3, 3))
        self.assertEqual(dialog.preview.regions[0][:2], [ROWS - 3, ROWS])

        dialog.range.set_values(10, 30)
        self.assertEqual(dialog.range.active, "low")                         # at first: the left handle
        key(dialog.slider, keys.Key_Right)
        self.assertEqual(dialog.range.values(), (11, 30))
        self.assertEqual((dialog.spin_first_col.value(), dialog.spin_cols.value()), (11, 19))
        key(dialog.style_radios["average"], keys.Key_Left, shift)            # (a radio button: not the other style)
        self.assertEqual(dialog.range.values(), (1, 30))
        self.assertTrue(dialog.style_radios["average"].isChecked())
        key(dialog.slider, keys.Key_Left, shift)                             # stops at the edge
        self.assertEqual(dialog.range.values(), (0, 30))
        QtTest.QTest.mouseClick(dialog.range, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier,
                                QtCore.QPoint(round(dialog.range._x(30)), 10))  # the right handle clicked
        self.assertEqual((dialog.range.active, dialog.range.values()), ("high", (0, 30)))
        key(dialog.range, keys.Key_Right)
        self.assertEqual(dialog.range.values(), (0, 31))
        for _ in range(4):
            key(dialog.range, keys.Key_Left, shift)                          # stops a column after the left one
        self.assertEqual(dialog.range.values(), (0, 1))
        dialog.btn_end.click()                                               # >|: the right handle's
        dialog.btn_start.click()                                             # |<: the left handle's
        self.assertEqual(dialog.range.active, "low")
        key(dialog.slider, keys.Key_Right, shift)
        self.assertEqual(dialog.range.values(), (10, COLS))

        dialog.spin_first_line.setValue(20)                                  # a number field: its own arrows
        key(dialog.spin_first_line, keys.Key_Up)
        self.assertEqual(dialog.spin_first_line.value(), 21)
        dialog.spin_first_col.setFocus()
        key(dialog.spin_first_col, keys.Key_Left)
        self.assertEqual(dialog.range.values(), (10, COLS))

    def test_remove_lines_see_through(self):
        """The lines chosen stay visible under their tint (user's wish: no misclick onto the next line) — nothing
        opaque on them, the arrows beside the image; all in the colour that stands out on the palette.  Under the
        tint: the lines as the removal would repair them (the live preview)."""
        z = np.zeros((ROWS, COLS))
        z[19:22:2, 10:20] = 1.0                                              # bright above and below line 20...
        z[20, 35:45] = 1.0                                                   # ...and a spike on line 20
        dialog = RemoveLinesDialog(z, "Gray", zero=0.0)
        self.addCleanup(dialog.deleteLater)
        dialog.spin_first_line.setValue(20)
        preview = dialog.preview
        picture = preview.grab().toImage()
        band, frame = preview._rect(preview.regions[0]), preview._frame()
        self.assertGreater(band.height(), 4)                                 # (a few pixels a line: room to look)

        def colour(col: float, y: float) -> QtGui.QColor:
            return picture.pixelColor(round(frame.left() + col * frame.width() / COLS), math.floor(y))  # (the
            # pixel y falls in: one wholly inside the band, not one its smoothed edge half covers)

        mark = preview.mark.getRgb()[:3]
        self.assertEqual(mark, colormaps.mark_colour(dialog.lut, z, dialog.levels))
        for y in (band.top() + 1, band.center().y(), band.bottom() - 1):     # its edges too: no outline on them
            bright, dark = colour(15, y), colour(40, y)                      # (interpolated bright; the spike gone)
            self.assertGreater(bright.lightness() - dark.lightness(), 100)   # the line seen through the tint...
            for got, want in zip(dark.getRgb()[:3], mark):                   # ...tinted (on black: the colour ×
                self.assertAlmostEqual(got, want * preview.TINT / 255, delta=6)  # its opacity)
        self.assertEqual(colour(40, band.top() - 3).getRgb()[:3], (0, 0, 0))  # the line above: untouched
        arrow = picture.pixelColor(round(frame.left() - 7), round(band.center().y()))
        self.assertEqual(arrow.getRgb()[:3], mark)                           # an arrow beside the image

    def test_remove_lines_live_preview(self):
        """The lines chosen are shown removed as they move (user's wish) — a preview: only Apply keeps it, and OK
        or Create window leave the preview out."""
        z = ramp()
        z[10] = 1e-6                                                         # a spike line
        dialog = RemoveLinesDialog(z, "Gray", zero=0.0)
        self.addCleanup(dialog.deleteLater)
        shown = []                                                           # (what the picture is given)
        set_data = dialog.preview.set_data
        dialog.preview.set_data = lambda data, *args, **kw: (shown.append(np.array(data)), set_data(data, *args, **kw))
        dialog.slider.setValue(10)                                           # on the spike: shown repaired...
        np.testing.assert_allclose(shown[-1], ramp(), atol=1e-20)
        self.assertEqual(dialog.removals, [])                                # ...but not applied
        np.testing.assert_array_equal(dialog.result(), z)
        self.assertEqual(dialog.step()["removals"], [])                      # (OK now: nothing on the image)
        self.assertFalse(dialog.btn_create.isEnabled())                      # (nothing to open in a new window)
        self.assertIn("Applied: 0", dialog.label_state.text())
        dialog.slider.setValue(11)                                           # moved on: the spike back
        self.assertEqual(shown[-1][10, 0], 1e-6)
        dialog.style_radios["zero"].setChecked(True)                         # the other style: previewed at once
        self.assertTrue(np.all(shown[-1][11] == 0.0))

        dialog.btn_apply.click()                                             # Apply: kept
        self.assertEqual(dialog.removals, [[11, 1, 0, COLS, "zero", 0.0]])
        self.assertTrue(np.all(dialog.result()[11] == 0.0))
        self.assertTrue(dialog.btn_create.isEnabled())
        self.assertIn("Applied: 1", dialog.label_state.text())
        dialog.style_radios["average"].setChecked(True)
        dialog.slider.setValue(10)                                           # the next one, on top of the first
        self.assertTrue(np.all(shown[-1][11] == 0.0) and shown[-1][10, 0] < 1e-6)
        self.assertEqual(dialog.result()[10, 0], 1e-6)                       # (still only previewed)
        self.assertEqual(len(dialog.step()["removals"]), 1)
        dialog.btn_apply.click()
        np.testing.assert_allclose(dialog.result(), apply_history(z, [dialog.step()]))
        dialog.undo()                                                        # Undo last: the spike back in the
        self.assertEqual(dialog.result()[10, 0], 1e-6)                       # result, still previewed repaired
        self.assertLess(shown[-1][10, 0], 1e-6)
        dialog.redo()
        self.assertEqual(len(dialog.removals), 2)

    def test_remove_lines_spike_in_a_small_picture(self):
        """More lines than the picture's pixels (856 lines in 330, as in a 5 µm scan): every single spike line
        shows — the lines sharing a pixel averaged, as in the image window; the painter's own scaling kept one line in
        2.6 and skipped most of them (user's report).  On one, the preview repairs it."""
        rows = 856
        z = np.zeros((rows, rows))
        spikes = list(range(300, 500, 20))
        z[spikes] = 1.0
        dialog = RemoveLinesDialog(z, "Gray", zero=0.0)
        self.addCleanup(dialog.deleteLater)
        preview = dialog.preview

        def seen(row: int, tinted: bool = True) -> int:
            """The brightest pixel where ``row`` is (a pixel above and below too): in the picture shown, or in the
            image as drawn under the tint of the lines chosen."""
            frame = preview._frame()
            if tinted:
                picture, top, scale, x = preview.grab().toImage(), frame.top(), frame.height() / rows, frame.center().x()
            else:
                picture = preview._on_screen(frame)
                top, scale, x = 0.0, picture.height() / rows, picture.width() / 2
            y0, y1 = top + row * scale, top + (row + 1) * scale
            return max(picture.pixelColor(round(x), y).red()
                       for y in range(max(0, math.floor(y0) - 1), min(picture.height(), math.ceil(y1) + 2)))

        self.assertLess(preview._frame().height(), rows / 2)                 # (fewer pixels than lines)
        for row in spikes:
            self.assertGreater(seen(row), 25, msg=f"line {row}")             # (the background: black)
        dialog.slider.setValue(spikes[3])                                    # the lines chosen on one spike
        self.assertLess(seen(spikes[3], tinted=False), 10)                   # it vanishes (under the tint)...
        self.assertGreater(seen(spikes[4], tinted=False), 25)                # ...the others stay
        self.assertGreater(seen(spikes[4]), 25)

    def test_mark_colour_stands_out(self):
        """The colour of the lines chosen: the one farthest from the colours the image shows (user's wish)."""
        gray = colormaps.lookup_table("Gray")
        self.assertEqual(colormaps.mark_colour(gray), (255, 0, 220))         # grey, black and white: magenta
        self.assertEqual(colormaps.mark_colour(gray, np.zeros((4, 4)), (0.0, 1.0)), (255, 225, 0))  # black: yellow
        magenta = (np.linspace(0, 1, 256)[:, None] * np.array([255, 0, 220])).astype(np.uint8)
        self.assertNotEqual(colormaps.mark_colour(magenta), (255, 0, 220))  # never the palette's own colour
        default = colormaps.lookup_table("Default")                          # (brown, orange, cream: not yellow)
        self.assertNotIn(colormaps.mark_colour(default), [(255, 225, 0), (255, 30, 30)])

    def test_remove_lines_columns_follow_the_bar(self):
        """The bar's columns, whatever the number field held before (it once cut the bar's range short)."""
        dialog = RemoveLinesDialog(self.window.processed_data(), "Gray", zero=0.0)
        self.addCleanup(dialog.deleteLater)
        dialog.spin_first_col.setValue(20)                                   # (Number of Columns: 40 at most)
        dialog.range.set_values(10, COLS)                                    # the left handle 10 to the left
        self.assertEqual((dialog.spin_first_col.value(), dialog.spin_cols.value()), (10, COLS - 10))
        self.assertEqual(dialog.preview.regions[0][2:], [10, COLS])

    def test_correlation_dataset(self):
        dataset = correlation_dataset(self.window, duplicate=True, normalize=True)
        self.assertEqual(dataset.shape, (2 * COLS, 2 * COLS))
        self.assertAlmostEqual(dataset.x_size, 2 * COLS * 1e-10)
        shown = ImageWindow(dataset)
        x0, y0, w, h = shown.plot.extent
        self.assertAlmostEqual(x0 + w / 2, -0.5e-10, delta=1e-15)           # Δ = 0 at the central pixel
        self.assertEqual(dataset.channels[0].unit, "")
        shown.deleteLater()
        dialog = CorrelationDialog(None)
        self.assertEqual(dialog.options(), {"duplicate": True, "periodic": False, "normalize": False})
        dialog.deleteLater()

    def test_roughness_dialog(self):
        dialog = RoughnessDialog(self.window)
        self.assertEqual(dialog.combo_unit.currentText(), "pm")
        shown = self.window.displayed_data()
        self.assertAlmostEqual(float(dialog.fields["maximum"].text()), float(np.ptp(shown)) / 1e-12, places=1)
        self.assertEqual(float(dialog.fields["minimum"].text()), 0.0)        # (relative Z, as shown)
        self.assertEqual(int(dialog.bars.opts["height"].sum()), ROWS * COLS)
        dialog.spin_bins.setValue(10)
        dialog.radio_custom.setChecked(True)
        dialog.edit_min.setText("100")
        dialog.edit_max.setText("200")
        r = dialog.apply()
        self.assertEqual(len(r.counts), 10)
        self.assertGreaterEqual(r.minimum, 100e-12)
        self.assertIn("Ironed surface", dialog.label_ironed.text())
        text = dialog.text()
        self.assertIn("RMS roughness", text)
        self.assertIn("Number of events", text)
        dialog.deleteLater()

    def test_flooding_dialog(self):
        window = ImageWindow(image(pits(), "pits"))
        try:
            dialog = FloodingDialog(window)
            opened = []
            dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
            self.assertFalse(dialog.btn_window.isEnabled())                 # nothing until Apply
            dialog.spin_max.setValue(0.25)                                   # (nm: relative Z, the pits at 0)
            result = dialog.apply()
            self.assertEqual(result.count, 3)
            self.assertEqual(dialog.info["count"].text(), "3")
            self.assertIn("%", dialog.info["bearing"].text())
            dialog.chk_perimeters.setChecked(True)
            dialog.chk_centres.setChecked(True)
            self.assertEqual(len(dialog.flooded.centres), 3)
            dialog.open_histogram("area")
            dialog.btn_centres.click()
            dialog.btn_window.click()
            self.assertEqual([d.name for d in opened], ["pits (area histogram)", "pits (center map)", "pits (flooded)"])
            self.assertEqual(int(opened[0].channels[0].data.sum()), 3)
            self.assertEqual(int(opened[1].channels[0].data.sum()), 3)
            self.assertEqual([c.name for c in opened[2].channels], ["Z flooded", "Regions"])
            self.assertEqual(len(dialog.table().splitlines()), 4)            # header + 3 holes
            dialog.mode_radios["intervals"].setChecked(True)
            self.assertTrue(dialog.spin_min.isEnabled())
            dialog.close()
            dialog.deleteLater()
        finally:
            window.deleteLater()

    def test_image_to_curves(self):
        dataset = image_to_curves(self.window)
        self.assertEqual(len(dataset.channels), ROWS)
        np.testing.assert_allclose(dataset.channels[0].data, self.window.displayed_data()[-1])  # the bottom line
        self.assertEqual((dataset.x.name, dataset.x.unit), ("X", "m"))
        window = SpectrumWindow(dataset)
        window.apply_view_state({"shown": [True] * ROWS})
        self.assertFalse(window.legend.isVisible())                         # 40 curves: no legend
        window.close()
        window.deleteLater()


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1300, 900)
        self.main.show()
        APP.processEvents()
        self.frame = self.main.add_data_window(image(ramp()))
        self.frame.setGeometry(0, 0, 500, 450)
        self.widget = self.frame.widget()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def test_remove_lines_in_place_and_undo(self):
        main = self.main
        self.assertIs(main.remove_lines_button.defaultAction(), main.process_actions["remove_lines"])
        original = main_module.RemoveLinesDialog.exec
        main_module.RemoveLinesDialog.exec = lambda d: (d.slider.setValue(3), ACCEPTED)[-1]  # OK without Apply
        try:
            self.assertEqual(main.remove_lines_dialog(), [])
            self.assertEqual(self.widget.history, [])                        # the preview only: not on the image
            self.assertIn("nothing applied", main.statusBar().currentMessage())
            main_module.RemoveLinesDialog.exec = lambda d: (d.slider.setValue(3), d.apply(), ACCEPTED)[-1]
            main.remove_lines_button.click()
        finally:
            main_module.RemoveLinesDialog.exec = original
        self.assertEqual(self.widget.history[-1]["step"], REMOVE_LINES)     # Apply, OK: on the image
        self.assertEqual(self.widget.history[-1]["removals"][0][:4], [3, 1, 0, COLS])
        self.assertIn("lines removed", self.widget.processing_label.text())
        main.act_undo_process.trigger()                                      # Ctrl+Z
        self.assertEqual(self.widget.history, [])

    def test_find_maximum_and_minimum(self):
        main = self.main
        main.process_actions["extremes"].trigger()
        self.assertTrue(main.process_actions["extremes"].isChecked())
        drag(self.widget.plot, at(10.2, 5.2), at(19.8, 14.8))               # columns 10…19, rows 5…14
        text = main.statusBar().currentMessage()
        self.assertIn("Maximum", text)
        self.assertIn("Minimum", text)
        marks = [i for i in self.widget.plot.plot.vb.childGroup.childItems() if isinstance(i, pg.TextItem)]
        self.assertEqual(len(marks), 2)                                      # max and min labelled
        drag(self.widget.plot, at(30.2, 5.2), at(39.8, 14.8))               # another area: still on
        marks = [i for i in self.widget.plot.plot.vb.childGroup.childItems() if isinstance(i, pg.TextItem)]
        self.assertEqual(len(marks), 2)                                      # (the first ones replaced)
        main.process_actions["extremes"].trigger()                          # ended
        marks = [i for i in self.widget.plot.plot.vb.childGroup.childItems() if isinstance(i, pg.TextItem)]
        self.assertEqual(marks, [])
        self.assertIsNone(main._extremes)

    def test_correlation_flooding_image_to_curve(self):
        main = self.main
        original = main_module.CorrelationDialog.exec
        main_module.CorrelationDialog.exec = lambda d: ACCEPTED
        try:
            window = main.correlation_dialog()
        finally:
            main_module.CorrelationDialog.exec = original
        self.assertEqual(window.widget().dataset.name, "ramp (autocorrelation)")
        main.mdi.setActiveSubWindow(self.frame)
        window = main.image_to_curve()
        self.assertEqual(len(window.widget().shown_channels()), ROWS)
        main.mdi.setActiveSubWindow(self.frame)
        dialog = main.flooding_dialog()
        self.assertIsInstance(dialog, FloodingDialog)
        dialog.close()


if __name__ == "__main__":
    unittest.main()
