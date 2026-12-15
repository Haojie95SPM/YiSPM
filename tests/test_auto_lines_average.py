# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Auto Remove Lines (line jumps found automatically) and Average Image."""

from __future__ import annotations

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

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.analysis_tools import AutoRemoveLinesDialog  # noqa: E402
from yispm.gui.average_images import AverageImagesDialog, averaged_image, why_not_averaged  # noqa: E402
from yispm.processing import REMOVE_LINES, apply_history, image_step_text, is_image_step  # noqa: E402
from yispm.processing.averaging import average_images, moved_back  # noqa: E402
from yispm.processing.line_jumps import auto_lines_step, find_line_jumps  # noqa: E402

ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
RNG = np.random.default_rng(7)
ROWS, COLS = 64, 80


def surface(dy: float = 0.0, dx: float = 0.0, rows: int = ROWS, cols: int = COLS) -> np.ndarray:
    """Atoms (a corrugation of 10 pm) and a bump, moved by (dy, dx) pixels, plus a tilt along Y."""
    y, x = np.indices((rows, cols), dtype=float)
    return (1e-11 * np.sin((x - dx) / 2.5) * np.cos((y - dy) / 3.0)
            + 3e-11 * np.exp(-((x - dx - 40) ** 2 + (y - dy - 30) ** 2) / 60) + 1e-12 * y)


def jumpy() -> np.ndarray:
    """A noisy surface with a bright line (20), two dark lines (40, 41) and a line bright from column 60 on (52)."""
    z = surface() + RNG.normal(0, 1e-12, (ROWS, COLS))
    z[20] += 3e-11
    z[40:42] -= 2.5e-11
    z[52, 60:] += 3e-11
    return z


def image(z: np.ndarray, name: str = "scan", pixel: float = 1e-10, unit: str = "m") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * pixel,
                     y_size=rows * pixel, channels=[Channel(name="Z", unit=unit, data=z, direction="forward")])


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


# ------------------------------------------------------------------------------- line jumps
class LineJumpTests(unittest.TestCase):
    def test_whole_lines(self):
        found = find_line_jumps(jumpy(), max_width=2, threshold=5.0)
        self.assertEqual([(j.first, j.lines, j.col0, j.cols) for j in found.jumps],
                         [(20, 1, 0, COLS), (40, 2, 0, COLS)])        # (line 52: a quarter of it jumps)
        self.assertAlmostEqual(found.jumps[0].offset, 3e-11, delta=3e-12)
        self.assertAlmostEqual(found.jumps[1].offset, -2.5e-11, delta=3e-12)
        self.assertGreater(found.scores[20], 5.0)
        self.assertLess(found.scores[40], -5.0)
        self.assertEqual(found.lines(), 3)
        # a band wider than the width looked for: not found
        self.assertEqual([j.first for j in find_line_jumps(jumpy(), max_width=1).jumps], [20])

    def test_parts_of_lines(self):
        found = find_line_jumps(jumpy(), max_width=2, threshold=5.0, mode="segments", min_length=12)
        partial = [j for j in found.jumps if j.first == 52]
        self.assertEqual(len(partial), 1)
        self.assertEqual(partial[0].lines, 1)
        self.assertLessEqual(abs(partial[0].col0 - 60), 2)               # from where it jumps...
        self.assertEqual(partial[0].col0 + partial[0].cols, COLS)        # ...to the end of the line
        self.assertIn(20, [j.first for j in found.jumps])

    def test_kinds_edges_and_steps(self):
        z = jumpy()
        self.assertEqual([j.first for j in find_line_jumps(z, 2, 5.0, kind="up").jumps], [20])
        self.assertEqual([j.first for j in find_line_jumps(z, 2, 5.0, kind="down").jumps], [40])
        step = surface() + RNG.normal(0, 1e-12, (ROWS, COLS))
        step[30:] += 5e-11                                                  # a lasting step: never a jump
        self.assertEqual(find_line_jumps(step, 3, 5.0).jumps, [])
        edge = surface() + RNG.normal(0, 1e-12, (ROWS, COLS))
        edge[0] += 4e-11                                                    # the first line
        self.assertEqual([j.first for j in find_line_jumps(edge, 2, 5.0).jumps], [0])
        self.assertEqual(find_line_jumps(edge, 2, 5.0, edges=False).jumps, [])
        self.assertEqual(find_line_jumps(np.zeros((1, 5))).jumps, [])       # too few lines
        with self.assertRaises(ValueError):
            find_line_jumps(z, mode="columns")

    def test_the_step_removes_them(self):
        z = jumpy()
        found = find_line_jumps(z, 2, 5.0)
        step = auto_lines_step(found.jumps, "average", 0.0, max_width=2, threshold=5.0, mode="lines")
        self.assertTrue(is_image_step(step))
        self.assertEqual(step["step"], REMOVE_LINES)
        text = image_step_text(step)
        self.assertIn("line jumps removed automatically", text)
        self.assertIn("3 lines in 2 places", text)
        repaired = apply_history(z, [step])
        clean = surface()
        self.assertLess(np.abs(repaired[20] - clean[20]).max(), 1e-11)     # (was 3e-11 off)
        self.assertLess(np.abs(repaired[40:42] - clean[40:42]).max(), 1.2e-11)
        zero = apply_history(z, [auto_lines_step(found.jumps, "zero", 1e-9)])
        np.testing.assert_allclose(zero[20], 1e-9)


# ------------------------------------------------------------------------------- averaging
class AveragingTests(unittest.TestCase):
    def test_mean_lowers_the_noise(self):
        clean = surface()
        images = [clean + RNG.normal(0, 4e-12, clean.shape) for _ in range(9)]
        result = average_images(images)
        self.assertLess(np.std(result.values - clean), 0.45 * np.std(images[0] - clean))   # ≈ ÷ 3
        self.assertAlmostEqual(result.scatter, 4e-12, delta=6e-13)
        self.assertAlmostEqual(result.noise, result.scatter / 3)
        self.assertTrue((result.count == 9).all())

    def test_aligned_and_offsets_matched(self):
        shifts = [(0.0, 0.0), (2.0, -3.0), (-1.0, 4.0)]
        images = [surface(dy, dx) + 1e-10 * k for k, (dy, dx) in enumerate(shifts)]
        result = average_images(images, align=True, match_offsets=True)
        for found, true in zip(result.shifts, shifts):
            self.assertAlmostEqual(found[0], true[0], delta=0.15)
            self.assertAlmostEqual(found[1], true[1], delta=0.15)
        self.assertAlmostEqual(result.offsets[2], 2e-10, delta=1e-11)
        inner = (slice(6, -6), slice(6, -6))
        self.assertLess(np.nanmax(np.abs(result.values - images[0])[inner]), 2e-12)
        self.assertTrue((result.count < 3).any())                                         # moved in from outside
        common = average_images(images, align=True, common_only=True, shifts=result.shifts)
        self.assertTrue(np.isnan(common.values[result.count < 3]).all())
        np.testing.assert_allclose(moved_back(images[0], (0.0, 0.0)), images[0])

    def test_copies_of_one_scan(self):
        """(user's test) Copies of one scan: their average is that scan — the noise is not lowered, and not said to be."""
        noisy = surface() + RNG.normal(0, 4e-12, (ROWS, COLS))
        result = average_images([noisy.copy() for _ in range(12)])
        np.testing.assert_allclose(result.values, noisy)
        self.assertEqual(result.independent, 1)
        self.assertEqual(result.copies, [0] * 12)
        self.assertTrue(np.isnan(result.scatter) and np.isnan(result.noise))         # unknown, not 0
        other = surface() + RNG.normal(0, 4e-12, (ROWS, COLS))
        mixed = average_images([noisy, noisy.copy(), noisy.copy(), other])         # a scan weighs 3, the other 1
        self.assertEqual((mixed.independent, mixed.copies), (2, [0, 0, 0, 3]))
        self.assertAlmostEqual(mixed.scatter, 4e-12, delta=1e-12)
        self.assertAlmostEqual(mixed.noise, mixed.scatter * np.sqrt(10) / 4)

    def test_median_and_errors(self):
        clean = surface()
        spiked = clean.copy()
        spiked[10, 10] = 1e-8
        result = average_images([clean, spiked, clean.copy()], "median")
        self.assertAlmostEqual(result.values[10, 10], clean[10, 10])
        with self.assertRaises(ValueError):
            average_images([clean])
        with self.assertRaises(ValueError):
            average_images([clean, clean[:-1]])
        with self.assertRaises(ValueError):
            average_images([clean, clean], "mode")


# ------------------------------------------------------------------------------- windows
class DialogTests(unittest.TestCase):
    def test_auto_remove_lines_dialog(self):
        z = jumpy()
        dialog = AutoRemoveLinesDialog(z, "Gray", zero=0.0, unit="m", max_width=2, threshold=5.0)
        try:
            self.assertEqual(dialog.table.rowCount(), 2)
            self.assertIn("Line noise", dialog.label_noise.text())
            self.assertIn("2 jumps to remove (3 lines)", dialog.label_count.text())
            self.assertEqual(len(dialog.preview_found.regions), 2)
            dialog.table.item(1, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)   # keep lines 40, 41
            self.assertEqual([j.first for j in dialog.chosen_jumps()], [20])
            self.assertIn("1 left out", dialog.label_count.text())
            self.assertEqual(dialog.step()["removals"][0][:4], [20, 1, 0, COLS])
            np.testing.assert_allclose(dialog.result()[40:42], z[40:42])           # not removed
            dialog.spin_threshold.setValue(4.5)                                      # found again: still unticked
            dialog.update_found()
            self.assertEqual([j.first for j in dialog.chosen_jumps()], [20])
            dialog.choose_line(41)                                                   # a click on the picture
            self.assertEqual(dialog.preview_found.outline, [40, 42, 0, COLS])
            dialog.btn_all.click()
            self.assertEqual(len(dialog.chosen_jumps()), 2)
            dialog.style_radios["zero"].setChecked(True)
            self.assertEqual(dialog.step()["removals"][0][4], "zero")
            dialog.combo_mode.setCurrentIndex(dialog.combo_mode.findData("segments"))
            self.assertTrue(dialog.spin_length.isEnabled())
            dialog.update_found()
            self.assertIn(52, [j.first for j in dialog.found.jumps])
            self.assertTrue(dialog.show_help().isVisible())
        finally:
            dialog.close()
            dialog.deleteLater()
            flush_deletes()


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
        flush_deletes()

    def open(self, z, name="scan", **kwargs):
        frame = self.main.add_data_window(image(z, name, **kwargs))
        APP.processEvents()
        return frame.widget()

    def test_auto_remove_lines_in_place_new_window_and_several(self):
        main, p = self.main, self.main.process_actions
        widget = self.open(jumpy())
        menu = main.remove_lines_button.menu().actions()
        self.assertEqual(menu[2:4], [p["auto_remove_lines"], p["multiple_auto_remove_lines"]])
        self.assertTrue(p["auto_remove_lines"].isEnabled())
        self.assertFalse(p["auto_remove_lines"].icon().isNull())
        original = main_module.AutoRemoveLinesDialog.exec
        main_module.AutoRemoveLinesDialog.exec = lambda d: ACCEPTED
        try:
            p["auto_remove_lines"].trigger()
            self.assertEqual(widget.history[-1]["step"], REMOVE_LINES)
            self.assertTrue(widget.history[-1]["auto"])
            self.assertEqual([r[0] for r in widget.history[-1]["removals"]], [20, 40])
            self.assertIn("line jumps removed automatically", widget.processing_label.text())
            main.act_undo_process.trigger()                                          # Ctrl+Z
            self.assertEqual(widget.history, [])
            main_module.AutoRemoveLinesDialog.exec = lambda d: (d.spin_threshold.setValue(1000.0), d.update_found(),
                                                                ACCEPTED)[-1]
            self.assertEqual(main.auto_remove_lines_dialog(), [])                    # nothing found
            self.assertIn("no line jump found", main.statusBar().currentMessage())
            self.assertEqual(main.settings.value("auto_lines/threshold", type=float), 1000.0)   # remembered
            main_module.AutoRemoveLinesDialog.exec = lambda d: (d.spin_threshold.setValue(5.0), d._create(),
                                                                ACCEPTED)[-1]
            created = main.auto_remove_lines_dialog()
            self.assertEqual(len(created), 1)
            self.assertIn("line jumps removed", created[0].widget().dataset.name)
            self.assertEqual(widget.history, [])                                     # the image unchanged
            # several images: each one's own jumps
            other_z = surface() + RNG.normal(0, 1e-12, (ROWS, COLS))
            other_z[10] += 4e-11
            other = self.open(other_z, "other")
            original_choose = main._choose_images
            main._choose_images = lambda *args: [widget, other]
            main_module.AutoRemoveLinesDialog.exec = lambda d: ACCEPTED
            try:
                results = main.auto_remove_lines_dialog(multiple=True)
            finally:
                main._choose_images = original_choose
            self.assertEqual(results, [widget, other])
            self.assertEqual([r[0] for r in widget.history[-1]["removals"]], [20, 40])
            self.assertEqual([r[0] for r in other.history[-1]["removals"]], [10])
        finally:
            main_module.AutoRemoveLinesDialog.exec = original

    def test_average_image(self):
        main, p = self.main, self.main.process_actions
        clean = surface()
        first = self.open(clean + RNG.normal(0, 4e-12, clean.shape), "a")
        second = self.open(clean + RNG.normal(0, 4e-12, clean.shape), "b")
        third = self.open(clean + RNG.normal(0, 4e-12, clean.shape), "c")
        bigger = self.open(surface(rows=ROWS, cols=COLS), "bigger frame", pixel=2e-10)       # same pixels, 2× frame
        fewer = self.open(surface(rows=32, cols=40), "fewer pixels")
        current = self.open(clean, "current", unit="A")
        self.assertTrue(p["average_images"].isEnabled())
        self.assertFalse(p["average_images"].icon().isNull())
        self.assertEqual(why_not_averaged(second, first), "")
        self.assertIn("frame", why_not_averaged(bigger, first))
        self.assertIn("pixels", why_not_averaged(fewer, first))
        self.assertIn("values in A", why_not_averaged(current, first))
        dialog = AverageImagesDialog(main.image_windows(), main, selected=[first])
        try:
            enabled = [bool(dialog.tile(k).flags() & QtCore.Qt.ItemFlag.ItemIsSelectable)
                       for k in range(len(dialog.windows))]
            self.assertEqual(enabled, [True, True, True, False, False, False])      # greyed: the others
            self.assertIn("Not available", dialog.tile(4).toolTip())
            dialog.select_all()
            self.assertEqual(dialog.selected_windows(), [first, second, third])
            dialog.update_preview()
            self.assertIn("3 images", dialog.label_info.text())
            self.assertIn("Noise of the average", dialog.label_info.text())
            self.assertTrue(dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).isEnabled())
            for k in range(3):                                                       # none chosen: all available
                dialog.tile(k).setSelected(False)
            self.assertTrue(all(dialog.tile(k).flags() & QtCore.Qt.ItemFlag.ItemIsSelectable
                                for k in range(len(dialog.windows))))
        finally:
            dialog.close()
            dialog.deleteLater()
        dataset = averaged_image([first, second, third])
        self.assertEqual(dataset.name, "a (average of 3 images)")
        self.assertLess(np.std(dataset.channels[0].data - clean), 0.7 * np.std(first.processed_data() - clean))
        self.assertIn("average of 3 images", dataset.channels[0].meta["Processing"])
        with self.assertRaises(ValueError):
            averaged_image([first, fewer])
        main.mdi.setActiveSubWindow(first.parentWidget())
        original = main_module.AverageImagesDialog.exec
        main_module.AverageImagesDialog.exec = lambda d: (d.select_all(), d.check_align.setChecked(True), ACCEPTED)[-1]
        try:
            window = main.average_images_dialog()
        finally:
            main_module.AverageImagesDialog.exec = original
        self.assertIsNotNone(window)
        self.assertEqual(window.widget().dataset.name, "a (average of 3 images)")
        self.assertIn("aligned", window.widget().dataset.info["Averaging"])
        self.assertEqual(str(main.settings.value("average_images/align")).lower(), "true")   # remembered

    def test_copies_are_found_and_not_averaged(self):
        """(user's test) Duplicates of one scan: the window says they are copies; OK opens nothing."""
        main = self.main
        first = self.open(surface() + RNG.normal(0, 4e-12, (ROWS, COLS)), "scan")
        main.act_duplicate.trigger()
        APP.processEvents()
        copy = main.image_windows()[-1]
        self.assertIsNot(copy, first)
        independent = self.open(surface() + RNG.normal(0, 4e-12, (ROWS, COLS)), "next scan")
        dialog = AverageImagesDialog(main.image_windows(), main, selected=[first])
        try:
            self.assertIn("A copy of", dialog.tile(1).toolTip())
            self.assertNotIn("A copy of", dialog.tile(2).toolTip())
            dialog.tile(1).setSelected(True)
            dialog.update_preview()
            self.assertIn("all copies of one scan", dialog.label_info.text())
            dialog.tile(2).setSelected(True)
            dialog.update_preview()
            self.assertIn("1 of them copies of others", dialog.label_info.text())
            self.assertIn("2 independent images", dialog.label_info.text())
        finally:
            dialog.close()
            dialog.deleteLater()
        with self.assertRaises(ValueError) as raised:
            averaged_image([first, copy])
        self.assertIn("copies of one scan", str(raised.exception))
        self.assertEqual(averaged_image([first, copy, independent]).info["Independent images"], "2 of 3")
        main.mdi.setActiveSubWindow(first.parentWidget())
        original_exec = main_module.AverageImagesDialog.exec
        original_info = QtWidgets.QMessageBox.information
        told = []
        main_module.AverageImagesDialog.exec = lambda d: (d.tile(1).setSelected(True), ACCEPTED)[-1]
        QtWidgets.QMessageBox.information = lambda *args: told.append(args[2])
        try:
            count = len(main.image_windows())
            self.assertIsNone(main.average_images_dialog())
        finally:
            main_module.AverageImagesDialog.exec = original_exec
            QtWidgets.QMessageBox.information = original_info
        self.assertEqual(len(main.image_windows()), count)                          # no new window
        self.assertIn("copies of one scan", told[0])


if __name__ == "__main__":
    unittest.main()
