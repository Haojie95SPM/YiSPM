# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the windows of the robust Flatten, Remove Scars, Remove Spots, Nonlinear Filters, masks, Terraces & Step
Height and Grain Analysis in the main window (the computations: test_image_corrections.py)."""

from __future__ import annotations

import dataclasses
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
from yispm.gui.correction_tools import MaskEditorDialog, NonlinearFilterDialog, RemoveScarsDialog  # noqa: E402
from yispm.gui.image_tools import FlattenDialog, ImagePreview  # noqa: E402
from yispm.gui.surface_analysis import GrainDialog, TerraceDialog  # noqa: E402
from yispm.processing import FLATTEN_SIMPLE  # noqa: E402
from yispm.processing.defects import REMOVE_SCARS, REMOVE_SPOTS  # noqa: E402
from yispm.processing.filters import RANK_FILTER  # noqa: E402
from yispm.processing.masks import FILL_MASK, MASK_LEVEL  # noqa: E402
from yispm.processing.terraces import TERRACE_LEVEL  # noqa: E402

NM = 1e-9
ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
RNG = np.random.default_rng(3)


def stepped(shape=(80, 100)) -> np.ndarray:
    rows, cols = np.indices(shape, dtype=float)
    levels = np.select([cols < 30, cols < 65], [0, 1], 3)
    return (levels * 0.2e-9 + 0.003e-9 * cols + 0.001e-9 * rows + RNG.normal(0, 0.003e-9, shape))


def image(z: np.ndarray, name: str = "scan") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * NM, y_size=rows * NM,
                     channels=[Channel(name="Z", unit="m", data=z)])


def particles(shape=(80, 100)) -> np.ndarray:
    rows, cols = np.indices(shape)
    z = RNG.normal(0, 0.02e-9, shape)
    for r, c, radius in ((20, 20, 6), (50, 70, 9), (60, 25, 5)):
        z[(rows - r) ** 2 + (cols - c) ** 2 <= radius ** 2] += 2e-9
    return z


class NewToolsTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 950)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)

    def open(self, z: np.ndarray):
        window = self.main.add_data_window(image(z)).widget()
        APP.processEvents()
        return window

    def run_dialog(self, cls, action, answer):
        """Trigger ``action`` with ``cls.exec`` answered by ``answer(dialog)``."""
        own = cls.__dict__.get("exec")  # (usually none: QDialog's)
        cls.exec = lambda dialog: answer(dialog)
        try:
            action.trigger()
        finally:
            if own is None:
                del cls.exec  # (no copy of QDialog.exec left on the class)
            else:
                cls.exec = own
        APP.processEvents()

    def test_menus_and_tool_bar(self):
        main, p = self.main, self.main.process_actions
        self.open(stepped())
        for key in ("rank_filter", "remove_scars", REMOVE_SPOTS, "mask_editor", "grains", "terraces"):
            self.assertTrue(p[key].isEnabled(), key)
            self.assertFalse(p[key].icon().isNull(), key)
        for key in ("mask_fill", "mask_plane", "mask_fit2", "mask_remove"):
            self.assertFalse(p[key].isEnabled(), key)                    # no mask yet
        self.assertIn(p["rank_filter"], main.image_toolbar.actions())
        self.assertEqual(main.remove_lines_button.menu().actions()[4:], [p["remove_scars"], p[REMOVE_SPOTS]])
        self.assertIs(main.mask_button.defaultAction(), p["mask_editor"])

    def test_robust_flatten(self):
        z = stepped() + RNG.normal(0, 1e-9, (80, 1))
        window = self.open(z)

        def median(dialog):
            dialog.tabs.setCurrentIndex(dialog.SIMPLE)  # (the tab used last is remembered)
            dialog.simple_subtract["median_difference"].setChecked(True)
            return ACCEPTED
        self.run_dialog(FlattenDialog, self.main.process_actions["flatten"], median)
        self.assertEqual(window.history[-1], {"step": FLATTEN_SIMPLE, "subtract": "median_difference",
                                              "direction": "rows"})
        self.assertIn("median of differences", window.processing_label.text())

    def test_remove_scars(self):
        z = stepped()
        z[40, 10:50] += 1e-9
        window = self.open(z)

        def ok(dialog):
            self.assertIn("pixels in scars", dialog.label_count.text())
            return ACCEPTED
        self.run_dialog(RemoveScarsDialog, self.main.process_actions["remove_scars"], ok)
        self.assertEqual(window.history[-1]["step"], REMOVE_SCARS)
        self.assertLess(np.abs(window.processed_data()[40, 10:50] - z[39, 10:50]).max(), 0.2e-9)
        self.main.act_undo_process.trigger()
        self.assertEqual(window.history, [])

    def test_nonlinear_filter_in_a_new_window(self):
        z = stepped()
        z[10, 10] = 50e-9
        self.open(z)

        def create(dialog):
            dialog.combo_size.setCurrentIndex(dialog.combo_size.findData(5))
            dialog._create()
            return ACCEPTED
        self.run_dialog(NonlinearFilterDialog, self.main.process_actions["rank_filter"], create)
        new = self.main.active_data_window()
        self.assertEqual(new.history[-1], {"step": RANK_FILTER, "filter": "median", "size": 5})
        self.assertLess(new.processed_data()[10, 10], 2e-9)

    def test_pictures_keep_the_proportions_of_the_image(self):
        """Points not square — 128 points × 64 lines over a square frame (e.g. a scan with fewer lines): the pictures
        of every tool's window are square, as the image in its window (they were twice as wide as high)."""
        z = RNG.normal(0, 0.1e-9, (64, 128))
        square = dataclasses.replace(image(z), x_size=100 * NM, y_size=100 * NM)
        self.main.add_data_window(dataclasses.replace(square, name="second"))           # (Merge: two images)
        window = self.main.add_data_window(square).widget()                              # the active one
        APP.processEvents()
        self.assertAlmostEqual(window.plot.pixel_aspect(), 0.5)                          # each point: ½ × 1
        seen: dict[str, list[float]] = {}

        def inspect(dialog):
            for preview in dialog.findChildren(ImagePreview):
                frame = preview._frame()
                seen.setdefault(type(dialog).__name__, []).append(frame.width() / frame.height())

        # every window's exec looked at instead of shown — QDialog's, and those other tests left on a dialog class
        classes, k = [QtWidgets.QDialog], 0
        while k < len(classes):
            classes += [cls for cls in classes[k].__subclasses__() if cls not in classes]
            k += 1
        originals = {cls: cls.__dict__["exec"] for cls in classes if "exec" in cls.__dict__}
        for cls in originals:
            cls.exec = lambda dialog: inspect(dialog) or QtWidgets.QDialog.DialogCode.Rejected
        try:
            for key in ("flatten", "equalize", "gaussian_smooth", "matrix_convolution", "rank_filter", "merge",
                        "rotate_angle", "remove_lines", "remove_scars", "mask_editor", "flooding", "grains",
                        "terraces"):
                self.main.process_actions[key].trigger()
                APP.processEvents()
            self.main.act_palette.trigger()
            window.plot.open_scale_dialog()
        finally:
            for cls, original in originals.items():
                cls.exec = original
        for dialog in self.main.findChildren(QtWidgets.QDialog):                         # (those that stay open)
            if dialog.isVisible():
                inspect(dialog)
                dialog.close()
        self.assertEqual(set(seen), {"FlattenDialog", "EqualizeDialog", "GaussianSmoothDialog",
                                     "MatrixConvolutionDialog", "NonlinearFilterDialog", "MergeDialog", "RotateDialog",
                                     "RemoveLinesDialog", "RemoveScarsDialog", "MaskEditorDialog", "FloodingDialog",
                                     "GrainDialog", "TerraceDialog", "PaletteDialog", "ZScaleDialog"})
        for name, ratios in seen.items():
            for ratio in ratios:
                self.assertAlmostEqual(ratio, 1.0, delta=0.02, msg=name)                 # (45° turned too)

    def test_help_of_each_window(self):
        window = self.open(stepped())
        data = window.processed_data()
        for dialog, title in ((TerraceDialog(window, self.main), "Terraces & Step Height"),
                              (GrainDialog(window, self.main), "Grain Analysis"),
                              (RemoveScarsDialog(data, "gray", parent=self.main), "Remove Scars"),
                              (MaskEditorDialog(data, "gray", parent=self.main), "Mask Editor")):
            with self.subTest(title=title):
                dialog.show()
                self.assertEqual(dialog.btn_help.text().replace("&", ""), "Help")
                dialog.btn_help.click()                                     # (the help does not block)
                dialog.btn_help.click()                                     # the same window again
                windows = dialog.findChildren(QtWidgets.QDialog, "tool_help")
                self.assertEqual(len(windows), 1)
                self.assertTrue(windows[0].isVisible())
                self.assertEqual(windows[0].windowTitle(), f"{title} — Help")
                text = windows[0].findChild(QtWidgets.QTextBrowser).toPlainText()
                for part in (title, "What it does", "How to use it", "Good for"):
                    self.assertIn(part, text)
                windows[0].close()
                self.assertTrue(dialog.isVisible())                          # the tool stays open
                dialog.close()
                dialog.deleteLater()

    def test_remove_spots_with_the_mouse_tool(self):
        z = stepped()
        z[20:24, 40:44] += 5e-9
        window = self.open(z)
        main = self.main
        main.process_actions[REMOVE_SPOTS].trigger()
        self.assertTrue(main.process_actions[REMOVE_SPOTS].isChecked())
        main._local_plane_drawn(window, [[17, 27, 37, 47]], REMOVE_SPOTS)
        self.assertEqual(window.history[-1]["step"], REMOVE_SPOTS)
        self.assertLess(window.processed_data()[21, 41], 1e-9)
        self.assertFalse(main.process_actions[REMOVE_SPOTS].isChecked())

    def test_mask_editor_and_its_uses(self):
        z = particles()
        rows, cols = np.indices(z.shape)
        z = z + 0.01e-9 * cols                                             # a tilt under the particles
        window = self.open(z)
        main, p = self.main, self.main.process_actions

        def otsu(dialog):
            dialog.btn_otsu.click()                                         # above Otsu's level
            dialog.mark()
            dialog.spin_pixels.setValue(2)
            dialog.btn_grow.click()
            return ACCEPTED
        self.run_dialog(MaskEditorDialog, p["mask_editor"], otsu)
        self.assertIsNotNone(window.mask)
        self.assertTrue(window.mask[50, 70] and not window.mask[5, 5])
        self.assertTrue(p["mask_plane"].isEnabled())
        self.assertTrue(window.plot._mask_item.isVisible())                 # drawn in red over the map
        p["mask_plane"].trigger()                                           # the tilt fitted outside the particles
        self.assertEqual(window.history[-1]["step"], MASK_LEVEL)
        outside = window.processed_data()[~window.mask]
        self.assertLess(np.std(outside), 0.05e-9)
        p["mask_fill"].trigger()                                            # the particles filled in
        self.assertEqual(window.history[-1]["step"], FILL_MASK)
        self.assertLess(np.abs(window.processed_data()[50, 70]), 0.2e-9)
        main.act_show_mask.trigger()                                        # hidden, kept
        self.assertFalse(window.plot._mask_item.isVisible())
        self.assertIsNotNone(window.mask)
        state = window.view_state()                                         # saved with the window
        duplicate = main.open_window_with_state(window.dataset, state).widget()
        np.testing.assert_array_equal(duplicate.mask, window.mask)
        main.mdi.setActiveSubWindow(next(w for w in main.data_windows() if w.widget() is window))
        p["mask_remove"].trigger()
        self.assertIsNone(window.mask)
        self.assertFalse(p["mask_fill"].isEnabled())

    def test_terraces(self):
        window = self.open(stepped())
        seen = {}

        def ok(dialog):
            seen["text"] = dialog.label_result.text()
            seen["step"] = dialog.fit.step
            seen["copy"] = dialog.results()
            return ACCEPTED
        self.run_dialog(TerraceDialog, self.main.process_actions["terraces"], ok)
        self.assertAlmostEqual(seen["step"], 0.2e-9, delta=0.01e-9)
        self.assertIn("Step height", seen["text"])
        self.assertIn("Step height (", seen["copy"])
        self.assertEqual(window.history[-1]["step"], TERRACE_LEVEL)
        flat = window.processed_data()
        self.assertLess(np.std(flat[:, 2:26]), 0.02e-9)                    # the first terrace flat

    def test_grains(self):
        window = self.open(particles())
        dialog = self.main.process_actions["grains"].trigger() or None
        dialog = next(d for d in self.main.findChildren(GrainDialog))
        APP.processEvents()
        self.assertEqual(dialog.grains.count, 3)
        self.assertIn("3 grains", dialog.label_summary.text())
        dialog.show_grain(int(dialog.labels[50, 70]))
        self.assertIn("Grain", dialog.label_grain.text())
        header, rows = dialog.table()
        self.assertEqual(len(rows), 3)
        self.assertIn("Equivalent diameter (nm)", header)
        histogram = dialog.histogram_dataset("diameter")
        self.assertEqual(histogram.channels[0].data.sum(), 3)
        dialog.combo_filter.setCurrentIndex(dialog.combo_filter.findData("diameter"))
        dialog.edit_low.setText("11")                                       # nm: the two larger grains
        dialog.apply()
        self.assertEqual(dialog.grains.count, 2)
        dialog.btn_set_mask.click()
        self.assertIsNotNone(window.mask)
        self.assertEqual(int(window.mask.sum()), int((dialog.labels > 0).sum()))
        image = dialog.grain_image()
        self.assertEqual([c.name for c in image.channels], ["Z (grains)", "Grains"])
        dialog.close()


if __name__ == "__main__":
    unittest.main()
