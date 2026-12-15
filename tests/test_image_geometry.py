# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Redimension, Merge, Mirror, Rotate and Recalibrate of images (each result in a new window)."""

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

from yispm.core import serialize  # noqa: E402
from yispm.core.data import Axis, Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_tools import AxisRecalibration  # noqa: E402
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.image_transforms import (ImageRecalibrateDialog, MergeDialog, RedimensionImageDialog,  # noqa: E402
                                              RotateDialog, merged_image, mirrored_image, recalibrated_image,
                                              redimensioned_image, rotated_image)
from yispm.processing import geometry  # noqa: E402

ROWS, COLS = 40, 60  # 0.1 nm pixels: 6 nm × 4 nm
ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted


def ramp() -> np.ndarray:
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 1e-12 * cols + 1e-11 * rows


def image(z: np.ndarray, name: str = "ramp", pixel: float = 1e-10, unit: str = "m") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * pixel,
                     y_size=rows * pixel, channels=[Channel(name="Z", unit=unit, data=z, direction="forward"),
                                                    Channel(name="Current", unit="A", data=1e-9 + 0 * z)])


def axes_image() -> ImageData:
    z = np.arange(20, dtype=float).reshape(4, 5)
    return ImageData(name="curves", source_path=Path("c"), source_format="test", x_size=0, y_size=0,
                     channels=[Channel(name="dI/dV", unit="S", data=z)],
                     axes=[Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 5)),
                           Axis(name="Line", unit="", values=np.arange(4.0))])


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


# ------------------------------------------------------------------------------- processing
class GeometryTests(unittest.TestCase):
    def test_redimension(self):
        z = ramp()
        bigger = geometry.redimension(z, 80, 120)
        self.assertEqual(bigger.shape, (80, 120))
        self.assertTrue(np.allclose(geometry.redimension(np.full((5, 7), 3.0), 11, 2), 3.0))  # flat stays flat
        smaller = geometry.redimension(z, 20, 30)
        np.testing.assert_allclose(smaller, z.reshape(20, 2, 30, 2).mean(axis=(1, 3)))  # 2 × 2 blocks averaged
        np.testing.assert_allclose(np.diff(bigger[40, 2:-2]), 0.5e-12)               # a ramp stays a ramp
        holes = z.copy()
        holes[0, 0] = np.nan
        self.assertAlmostEqual(geometry.redimension(holes, 20, 30)[0, 0], np.nanmean(z[:2, :2][~np.isnan(holes[:2, :2])]))
        np.testing.assert_allclose(geometry.resampled_values(np.linspace(-1, 1, 5), 10)[[0, -1]], [-1.125, 1.125])

    def test_mirror_and_rotate(self):
        z = ramp()
        np.testing.assert_array_equal(geometry.mirror(z, "horizontal"), z[:, ::-1])
        np.testing.assert_array_equal(geometry.mirror(z, "vertical"), z[::-1])
        np.testing.assert_array_equal(geometry.rotate(z, 90), np.rot90(z))                 # counter-clockwise
        np.testing.assert_array_equal(geometry.rotate(z, -90), np.rot90(z, -1))
        np.testing.assert_array_equal(geometry.rotate(geometry.rotate(z, 180), 180), z)
        turned = geometry.rotate(z, 45)
        self.assertEqual(turned.shape, geometry.rotated_shape(z.shape, 45))
        self.assertEqual(turned.shape, (round((40 + 60) / math.sqrt(2)),) * 2)
        self.assertTrue(np.isnan(turned[0, 0]))                                             # an empty corner
        tilted = geometry.rotate(z, 30)
        self.assertAlmostEqual(float(np.nanmean(tilted)), float(z.mean()), delta=0.02 * np.ptp(z))  # turned about
        self.assertAlmostEqual(np.isfinite(tilted).sum(), z.size, delta=0.03 * z.size)               # its centre
        cut = geometry.rotate(z, 30, expand=False)
        self.assertEqual(cut.shape, z.shape)
        self.assertEqual(geometry.rotate(z, 90, expand=False).shape, z.shape)              # (non-square: cut)

    def test_empty_corners_filled(self):
        """Rotate by an angle (user's wish): the corners the turned image leaves empty filled, as chosen."""
        z = ramp()
        empty = geometry.rotate(z, 30)
        corners = np.isnan(empty)
        self.assertTrue(corners.any())
        for fill in ("nearest", "mirror", "wrap", "mean"):
            with self.subTest(fill=fill):
                turned = geometry.rotate(z, 30, fill=fill)
                self.assertTrue(np.isfinite(turned).all())                              # no empty corner left
                np.testing.assert_allclose(turned[~corners], empty[~corners])          # the image itself unchanged
        self.assertTrue(np.allclose(geometry.rotate(z, 30, fill="mean")[corners], z.mean()))
        nearest = geometry.rotate(z, 30, fill="nearest")
        self.assertTrue((nearest[corners] >= z.min() - 1e-12).all() and (nearest[corners] <= z.max() + 1e-12).all())
        # the folding of positions outside the image (5 pixels: centres 0 … 4)
        outside = np.array([-1.0, -0.5, 4.5, 5.0, 6.5])
        np.testing.assert_allclose(geometry._folded(outside, 5, "nearest"), [0, 0, 4, 4, 4])
        np.testing.assert_allclose(geometry._folded(outside, 5, "mirror"), [0, 0, 4, 4, 2.5])
        np.testing.assert_allclose(geometry._folded(outside, 5, "wrap"), [4, 0, 0, 0, 1.5])  # (−0.5: the edge)
        self.assertTrue(np.isnan(geometry.rotate(z, 30, fill="none")).any())
        with self.assertRaises(ValueError):
            geometry.rotate(z, 30, fill="paint")

    def test_merge_and_units(self):
        a, b = np.full((3, 3), 2.0), np.full((3, 3), 4.0)
        np.testing.assert_allclose(geometry.merge([a, b, a], [1, 0.5, 2], "add"), 8.0)
        np.testing.assert_allclose(geometry.merge([a, b], [1, 1], "multiply"), 8.0)
        np.testing.assert_allclose(geometry.merge([b, a], [1, 1], "divide"), 2.0)
        self.assertTrue(np.isnan(geometry.merge([a, 0 * a], [1, 1], "divide")).all())    # ÷ 0: no data
        with self.assertRaises(ValueError):
            geometry.merge([a, np.ones((2, 2))], [1, 1])
        self.assertEqual(geometry.merged_unit(["m", "m"], "add"), "m")
        self.assertEqual(geometry.merged_unit(["m", "m"], "multiply"), "m²")
        self.assertEqual(geometry.merged_unit(["m", "A"], "multiply"), "m·A")
        self.assertEqual(geometry.merged_unit(["A", "A"], "divide"), "")
        self.assertEqual(geometry.merged_unit(["m", "A", "V"], "divide"), "m/(A·V)")


# ------------------------------------------------------------------------------- datasets
class ImageDatasetTests(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(image(ramp()))
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        flush_deletes()

    def test_redimension_mirror_rotate(self):
        w = self.window
        w.apply_step("plane")
        big = redimensioned_image(w, 80, 120)
        self.assertEqual((big.name, big.shape), ("ramp (redimension)", (80, 120)))
        self.assertAlmostEqual(big.x_size, 6e-9)                              # the same frame
        self.assertEqual(len(big.channels), 2)                                # every channel
        self.assertIn("global plane subtracted → redimension 60×40 → 120×80 px",
                      big.channels[0].meta["Processing"])
        mirrored = mirrored_image(w, "horizontal")
        np.testing.assert_allclose(mirrored.channels[0].data, w.processed_data()[:, ::-1])
        turned = rotated_image(w, 90)
        self.assertEqual(turned.shape, (COLS, ROWS))
        self.assertAlmostEqual(turned.x_size, 4e-9)                           # the frame turned too
        self.assertAlmostEqual(turned.y_size, 6e-9)
        np.testing.assert_allclose(turned.channels[0].data, np.rot90(w.processed_data()))
        self.assertIn("rotated by 90° (counter-clockwise)", turned.channels[0].meta["Processing"])
        tilted = rotated_image(w, -30, expand=True)
        self.assertGreater(tilted.x_size, 6e-9)                               # the whole turned image
        self.assertAlmostEqual(tilted.x_size / tilted.shape[1], 1e-10)        # pixels of the same size
        self.assertTrue(np.isnan(tilted.channels[0].data[0, 0]))
        window = ImageWindow(turned)                                          # it opens
        window.deleteLater()

    def test_images_with_their_own_axes(self):
        window = ImageWindow(axes_image())
        try:
            with self.assertRaises(ValueError):
                rotated_image(window, 90)
            np.testing.assert_allclose(rotated_image(window, 180).channels[0].data, np.rot90(window.processed_data(), 2))
            big = redimensioned_image(window, 8, 10)
            np.testing.assert_allclose(big.axes[0].values[[0, -1]], [-1.125, 1.125])
            self.assertEqual(len(big.axes[1].values), 8)
        finally:
            window.deleteLater()

    def test_merge(self):
        others = [ImageWindow(image(2 * ramp(), "double")), ImageWindow(image(ramp()[::2, ::2], "half size"))]
        try:
            merged = merged_image([self.window, *others], [1.0, 0.5, 1.0], "add")
            expected = ramp() + ramp() + geometry.redimension(ramp()[::2, ::2], ROWS, COLS)
            np.testing.assert_allclose(merged.channels[0].data, expected, atol=1e-20)
            self.assertEqual((merged.channels[0].name, merged.channels[0].unit), ("Z", "m"))
            self.assertIn("merge: 1·[ramp] + 0.5·[double] + 1·[half size]", merged.channels[0].meta["Processing"])
            self.assertEqual(merged.shape, (ROWS, COLS))
            product = merged_image([self.window, others[0]], [1, 1], "multiply")
            self.assertEqual(product.channels[0].unit, "m²")
            with self.assertRaises(ValueError):
                merged_image([self.window], [1])
        finally:
            for window in others:
                window.deleteLater()

    def test_recalibrate(self):
        w = self.window
        x = AxisRecalibration(factor=2.0, offset=1.0, source_unit="nm", unit="nm")    # 0…6 nm → 1…13 nm
        y = AxisRecalibration(factor=1.0, offset=0.0, source_unit="nm", unit="nm")
        z = AxisRecalibration(factor=1000.0, offset=0.0, source_unit="pm", unit="pm")
        new = recalibrated_image(w, x, y, z, relative=False)
        self.assertAlmostEqual(new.x_size, 12e-9)
        self.assertAlmostEqual(new.y_size, 4e-9)
        self.assertEqual(new.origin, (1e-9, 0.0))
        np.testing.assert_allclose(new.channels[0].data, 1000 * ramp(), rtol=1e-12)
        np.testing.assert_allclose(new.channels[1].data, 1e-9)               # Current (A): not the unit shown
        self.assertIn("recalibrated: X × 2 + 1 (nm)", new.channels[0].meta["Processing"])
        shown = ImageWindow(new)                                              # the origin as the left edge
        self.assertAlmostEqual(shown.plot.extent[0], 1e-9)
        shown.deleteLater()
        copied, _ = serialize.from_bytes(serialize.to_bytes(new))             # (kept by copy, sessions)
        self.assertEqual(copied.origin, (1e-9, 0.0))
        flipped = recalibrated_image(w, AxisRecalibration(factor=-1.0, source_unit="nm", unit="nm"), y,
                                     AxisRecalibration(source_unit="pm", unit="pm"))
        np.testing.assert_allclose(flipped.channels[0].data, w.processed_data()[:, ::-1])  # a negative factor
        relative = recalibrated_image(w, AxisRecalibration(source_unit="nm", unit="nm"), y,
                                      AxisRecalibration(factor=1.0, offset=5.0, source_unit="pm", unit="pm"),
                                      relative=True)
        self.assertAlmostEqual(float(np.nanmin(relative.channels[0].data)), 5e-12)  # (minimum = 0) + 5 pm
        mixed = recalibrated_image(w, AxisRecalibration(source_unit="nm", unit="V"), y,
                                   AxisRecalibration(source_unit="pm", unit="pm"))
        self.assertEqual([a.unit for a in mixed.axes], ["V", "m"])           # X and Y in other units: own axes


# ------------------------------------------------------------------------------- windows
class DialogTests(unittest.TestCase):
    def test_redimension_keeps_the_aspect_ratio(self):
        dialog = RedimensionImageDialog(40, 60, 6e-9, 2e-9)
        dialog.spin_rows.setValue(80)
        self.assertEqual(dialog.new_size(), (80, 120))                        # by number of points
        dialog.radios["amplitude"].setChecked(True)
        self.assertEqual(dialog.new_size(), (80, 240))                        # square pixels: 6 nm / 2 nm
        dialog.radios["disabled"].setChecked(True)
        dialog.spin_rows.setValue(10)
        self.assertEqual(dialog.new_size(), (10, 240))
        dialog.deleteLater()

    def test_rotate_dialog(self):
        dialog = RotateDialog(ramp(), (1e-10, 1e-10), "Gray", degrees=30)
        self.assertEqual(dialog.degrees(), 30)
        dialog.radio_cw.setChecked(True)
        self.assertEqual(dialog.degrees(), -30)
        dialog.radio_crop.setChecked(True)
        self.assertFalse(dialog.expand())
        self.assertEqual(dialog.fill(), "none")                       # the corners left empty unless asked
        self.assertFalse(dialog.combo_fill.isEnabled())
        dialog.chk_fill.setChecked(True)                              # (user's wish: the user chooses)
        self.assertEqual(dialog.fill(), "mirror")
        dialog.combo_fill.setCurrentIndex(dialog.combo_fill.findData("mean"))
        self.assertEqual(dialog.fill(), "mean")
        dialog.radio_expand.setChecked(True)
        dialog.spin_angle.setValue(90)                                # a quarter turn of the whole image: no corner
        self.assertFalse(dialog.chk_fill.isEnabled())
        dialog.deleteLater()
        again = RotateDialog(ramp(), (1e-10, 1e-10), "Gray", degrees=30, fill="wrap")  # (the last choice)
        self.assertEqual(again.fill(), "wrap")
        again.deleteLater()


class WindowDialogTests(unittest.TestCase):
    def setUp(self):
        self.windows = [ImageWindow(image(k * ramp(), f"image {k}")) for k in (1, 2, 3)]
        for window in self.windows:
            window.resize(400, 400)
            window.show()
        APP.processEvents()

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        flush_deletes()

    def test_merge_dialog_with_n_images(self):
        dialog = MergeDialog(self.windows, active=self.windows[1])
        self.assertEqual(dialog.count(), 3)                                   # 3 at first
        self.assertEqual(dialog.chosen[:3], [self.windows[1], self.windows[0], None])
        self.assertIsNotNone(dialog.result)                                    # (#1 + #2 shown at once)
        dialog.spin_count.setValue(5)                                         # the number chosen by the user
        self.assertTrue(dialog.slots[4][0].isVisibleTo(dialog))
        dialog.choose(4, self.windows[2])
        dialog.factor_edits[4].setText("-1")
        dialog.operation_radios["add"].setChecked(True)
        windows, factors = dialog.selection()
        self.assertEqual(windows, [self.windows[1], self.windows[0], self.windows[2]])
        self.assertEqual(factors, [1.0, 1.0, -1.0])
        np.testing.assert_allclose(dialog.apply(), (2 + 1 - 3) * ramp(), atol=1e-20)
        dialog.spin_count.setValue(2)
        self.assertEqual(len(dialog.selection()[0]), 2)                       # #5 left out again
        dialog.deleteLater()

    def test_merge_window_grows_to_the_right(self):
        """The pictures column after column in two rows (#1 over #2), the MERGED one after the last image: more
        images, more columns and a wider window — every picture seen, no scroll bar; Apply, OK and Cancel right
        under the settings."""
        dialog = MergeDialog(self.windows, active=self.windows[0])
        dialog._room = lambda: QtCore.QSize(4000, 3000)                       # a wide screen (offscreen: 800 × 600)
        dialog._count_changed()
        dialog.show()
        APP.processEvents()

        def place(widget):
            row, column, _rows, _columns = dialog.pictures.getItemPosition(dialog.pictures.indexOf(widget))
            return row, column

        def scroll_bars():
            return dialog.scroll.horizontalScrollBar().isVisible() or dialog.scroll.verticalScrollBar().isVisible()

        self.assertEqual(dialog.rows(), 2)
        self.assertEqual([place(dialog.slots[k][0]) for k in range(3)], [(0, 0), (1, 0), (0, 1)])
        self.assertEqual(place(dialog.merged_box), (1, 1))                    # (3 images: 2 × 2)
        ok = dialog.controls.findChild(QtWidgets.QDialogButtonBox)
        self.assertLess(ok.geometry().top() - dialog.btn_apply.geometry().bottom(), 20)   # no gap before them
        self.assertLess(dialog.btn_apply.geometry().top() - dialog.operation_radios["divide"].parentWidget()
                        .geometry().bottom(), 20)
        width, height = dialog.width(), dialog.height()
        dialog.spin_count.setValue(6)
        APP.processEvents()
        self.assertEqual(dialog.rows(), 2)
        self.assertEqual([place(dialog.slots[k][0]) for k in range(3)], [(0, 0), (1, 0), (0, 1)])  # (kept)
        self.assertEqual(place(dialog.merged_box), (0, 3))
        self.assertGreater(dialog.width(), width + 300)                      # wider ...
        self.assertLessEqual(dialog.height(), height + 100)                  # ... hardly higher (the factors)
        self.assertFalse(scroll_bars())                                      # every picture seen
        area = dialog.screen().availableGeometry()
        self.assertTrue(area.contains(dialog.frameGeometry().topLeft()))     # (on the screen)
        dialog.spin_count.setValue(3)
        APP.processEvents()
        self.assertLessEqual(dialog.width(), width + 1)                      # narrower again
        # a narrow screen: more rows instead, scroll bars only when even so the pictures do not fit
        margins, spacing = dialog.pictures.contentsMargins(), max(0, dialog.pictures.horizontalSpacing())
        three = 3 * dialog.merged_box.minimumWidth() + 2 * spacing + margins.left() + margins.right()
        dialog._room = lambda: QtCore.QSize(three + 5, 3000)                  # room for 3 columns
        dialog.spin_count.setValue(8)
        APP.processEvents()
        self.assertEqual(dialog.rows(), 3)                                    # 9 places: 3 × 3
        self.assertFalse(scroll_bars())
        dialog.deleteLater()

    def test_merge_create_window(self):
        """Create window under the MERGED image: the merge given to open (the Merge window stays open); OK then
        opens no second window of the same merge."""
        dialog = MergeDialog(self.windows, active=self.windows[0])
        opened = []
        dialog.open_dataset.connect(lambda dataset, source: opened.append((dataset, source)))
        self.assertTrue(dialog.btn_create.isEnabled())
        self.assertIs(dialog.btn_create.parentWidget(), dialog.merged_box)   # (under the MERGED image)
        dialog.btn_create.click()
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0][0].name, f"{self.windows[0].dataset.name} (merged)")
        self.assertIs(opened[0][1], self.windows[0])
        np.testing.assert_allclose(opened[0][0].channels[0].data, dialog.result)
        self.assertTrue(dialog.already_created())
        dialog.factor_edits[1].setText("2")                                  # another merge
        self.assertFalse(dialog.already_created())
        dialog.choose(1, None)                                               # one image: nothing to merge
        self.assertFalse(dialog.btn_create.isEnabled())
        self.assertIsNone(dialog.create_window())
        self.assertEqual(len(opened), 1)
        dialog.deleteLater()

    def test_recalibrate_dialog(self):
        dialog = ImageRecalibrateDialog(self.windows[0])
        self.assertEqual(dialog.page_x.source_unit, "nm")
        dialog.page_x.edit_factor.setText("2")
        dialog.page_x._from_factor()
        dialog.square[0].setChecked(True)                                     # the Y amplitude follows X
        x, y, z, relative = dialog.recalibrations()
        new = recalibrated_image(self.windows[0], x, y, z, relative)
        self.assertAlmostEqual(new.x_size / COLS, new.y_size / ROWS)          # square pixels
        self.assertAlmostEqual(new.x_size, 12e-9)
        self.assertTrue(dialog.square[1].isChecked())                         # (the same box on both tabs)
        self.assertTrue(relative)                                             # topography: relative at first
        dialog.combo_z.setCurrentIndex(1)                                     # absolute values
        self.assertAlmostEqual(dialog.page_z.low, 0.0)
        dialog.deleteLater()


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1300, 900)
        self.main.show()
        APP.processEvents()
        self.source = self.main.add_data_window(image(ramp())).widget()
        self.source.set_colormap("Gray")
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def newest(self):
        return self.main.data_windows()[-1].widget()

    def test_mirror_and_rotate_buttons(self):
        main = self.main
        self.assertIs(main.mirror_button.defaultAction(), main.process_actions["mirror_horizontal"])
        main.mirror_button.click()
        self.assertEqual(self.newest().dataset.name, "ramp (horizontal mirror)")
        self.assertEqual(self.newest().colormap_name, "Gray")                 # the same colours
        main.mdi.setActiveSubWindow(self.source.parentWidget())
        main.rotate_button.menu().actions()[1].trigger()                      # Rotate −90° from the list
        self.assertIs(main.rotate_button.defaultAction(), main.process_actions["rotate_90"])  # (always first)
        self.assertEqual(self.newest().dataset.shape, (COLS, ROWS))
        np.testing.assert_allclose(self.newest().processed_data(), np.rot90(ramp(), -1))
        self.assertIn("Processed before:", self.newest().processing_label.text())

    def test_redimension_merge_and_recalibrate(self):
        main = self.main
        original = main_module.RedimensionImageDialog.exec
        main_module.RedimensionImageDialog.exec = lambda d: (d.spin_rows.setValue(20), ACCEPTED)[-1]
        try:
            main.process_actions["image_redimension"].trigger()
        finally:
            main_module.RedimensionImageDialog.exec = original
        self.assertEqual(self.newest().dataset.shape, (20, 30))                # (by number of points)
        double = main.add_data_window(image(2 * ramp(), "double")).widget()
        main.mdi.setActiveSubWindow(self.source.parentWidget())
        original = main_module.MergeDialog.exec
        main_module.MergeDialog.exec = lambda d: (d.choose(1, double), d.operation_radios["divide"].setChecked(True),
                                                  ACCEPTED)[-1]
        try:
            main.process_actions["merge"].trigger()
        finally:
            main_module.MergeDialog.exec = original
        merged = self.newest()
        self.assertEqual(merged.dataset.name, "ramp (merged)")
        self.assertTrue(np.allclose(merged.processed_data()[1:, 1:], 0.5))    # ramp ÷ (2 × ramp)
        # Create window, then OK: one window of that merge (no second one), the new image offered to merge
        main.mdi.setActiveSubWindow(self.source.parentWidget())
        count, offered = len(main.data_windows()), []
        main_module.MergeDialog.exec = lambda d: (d.choose(1, double), d.btn_create.click(),
                                                  offered.extend(d.windows), ACCEPTED)[-1]
        try:
            main.process_actions["merge"].trigger()
        finally:
            main_module.MergeDialog.exec = original
        self.assertEqual(len(main.data_windows()), count + 1)
        self.assertIn(self.newest(), offered)
        np.testing.assert_allclose(self.newest().processed_data(), 3 * ramp())  # ramp + 2 × ramp
        main.mdi.setActiveSubWindow(self.source.parentWidget())
        chosen = []
        originals = (main_module.CurveSelectionDialog.exec, main_module.ImageRecalibrateDialog.exec)

        def select(dialog):
            for k in range(len(dialog.windows)):
                if dialog.windows[k].dataset.name in ("ramp", "double"):
                    dialog.tile(k).setSelected(True)
            return ACCEPTED

        def recalibrate(dialog):
            chosen.append(dialog.windowTitle())
            dialog.page_z.edit_factor.setText("2")
            dialog.page_z._from_factor()
            return ACCEPTED

        main_module.CurveSelectionDialog.exec = select
        main_module.ImageRecalibrateDialog.exec = recalibrate
        try:
            windows = main.recalibrate_images_dialog()
        finally:
            main_module.CurveSelectionDialog.exec, main_module.ImageRecalibrateDialog.exec = originals
        self.assertEqual(chosen, ["Recalibrate 2 image(s)"])
        self.assertEqual([w.widget().dataset.name for w in windows], ["ramp (recalibrated)", "double (recalibrated)"])
        np.testing.assert_allclose(windows[1].widget().processed_data(), 2 * (2 * ramp() - 0), atol=1e-20)


if __name__ == "__main__":
    unittest.main()
