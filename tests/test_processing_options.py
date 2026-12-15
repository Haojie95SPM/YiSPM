# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Image processing history (browser options, Process menu, repeated steps) and the processing bar."""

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

from yispm.core import session  # noqa: E402
from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import clipboard, export  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.io.createc import read_vert_line  # noqa: E402
from yispm.processing import (BROWSER_FLATTEN, DEFAULT_EQUALIZE, apply_history, apply_steps,  # noqa: E402
                                    default_equalize, flatten_lines, flatten_simple, subtract_plane)

from . import synthetic_files as sf  # noqa: E402

ALL = {"plane": True, "flatten": True, "derivative": False, "equalize": True, "reverse": False}


def tearDownModule():
    clipboard.release_clipboard()


def rough_image() -> ImageData:
    rng = np.random.default_rng(3)
    y, x = np.mgrid[0:30, 0:40]
    z = (0.03 * x + 0.02 * y + rng.normal(0, 0.05, (30, 40)) + 0.5 * (y % 2)) * 1e-9  # tilt + line offsets
    return ImageData(name="rough.dat", source_path=Path("rough.dat"), source_format="test",
                     channels=[Channel(name="Topography", unit="m", data=z, direction="forward")],
                     x_size=10e-9, y_size=8e-9)


class PipelineTests(unittest.TestCase):
    def test_order_and_repeats(self):
        z = rough_image().channels[0].data
        # the browser's Flatten and Equalize: a parabola per scan line, mean ± 2.25 σ
        np.testing.assert_allclose(apply_steps(z, ALL),
                                   default_equalize(flatten_simple(subtract_plane(z), "parabola", "rows")))
        np.testing.assert_allclose(apply_history(z, ["flatten", "plane", "plane"]),
                                   subtract_plane(subtract_plane(flatten_lines(z))))
        np.testing.assert_array_equal(apply_history(z, []), z)


class ProcessingTests(unittest.TestCase):
    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = MainWindow()
        self.main.resize(1100, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main.close()
        self.main.deleteLater()
        self.tmp.cleanup()

    def open(self, dataset, options=None):
        self.main.add_data_window(dataset, options)
        APP.processEvents()
        return self.main.active_data_window()

    def test_no_processing_buttons_in_the_window(self):
        window = self.open(rough_image())
        # (the lock-in calibration's tick box only on a dI/dV map: hidden on a topography)
        boxes = [b.text() for b in window.findChildren(QtWidgets.QCheckBox) if b.isVisibleTo(window)]
        self.assertEqual(boxes, [])
        # Topography is shown relative to its minimum (Settings ▸ Relative Z: Auto)
        self.assertEqual(window.processing_label.text(), "No processing: data as read from the file"
                                                         "  ·  <b>Display:</b> relative Z (minimum = 0)")

    def test_all_browser_options_reach_the_window(self):
        """Bug: with Plane, Flatten and Equalize ticked in the browser, only Plane was applied."""
        browser = self.main.browser_window.widget()
        for name, box in (("plane", browser.chk_plane), ("flatten", browser.chk_flatten),
                          ("equalize", browser.chk_equalize), ("derivative", browser.chk_derivative),
                          ("reverse", browser.chk_reverse)):
            box.setChecked(ALL[name] or name == "reverse")
        browser.load_requested.emit([sf.write_nanonis_sxm(self.dir / "scan.sxm")])
        APP.processEvents()
        window = self.main.active_data_window()
        self.assertEqual(window.history, ["plane", BROWSER_FLATTEN, DEFAULT_EQUALIZE])
        self.assertTrue(window.reversed_colours)
        processed = apply_steps(window.dataset.channels[0].data, ALL)
        np.testing.assert_allclose(window.processed_data(), processed, equal_nan=True)
        np.testing.assert_allclose(window.plot.data, processed - np.nanmin(processed), equal_nan=True)  # relative Z
        self.assertEqual(window.processing_label.text(),
                         "<b>Processing:</b> global plane subtracted → lines flattened (parabola) → equalized "
                         "(default: mean ± 2.25 σ)  ·  <b>Display:</b> reversed colours, relative Z (minimum = 0)")

    def test_process_menu_and_repeated_steps(self):
        dataset = rough_image()
        window = self.open(dataset)
        main = self.main
        main._update_process_actions()
        self.assertTrue(main.process_actions["plane"].isEnabled())
        self.assertFalse(main.act_undo_process.isEnabled())       # nothing to undo yet
        source = window
        main.process_actions["plane"].trigger()                   # Global plane: a new window
        main.process_actions["plane"].trigger()                   # the same step twice (on the new window)
        window = main.active_data_window()
        self.assertEqual(source.history, [])                      # the first window is not changed
        self.assertEqual(window.dataset.name, f"{dataset.name} (global plane) (global plane)")
        accept = main_module.FlattenDialog.exec
        main_module.FlattenDialog.exec = lambda d: (d.tabs.setCurrentIndex(d.SIMPLE),          # Flatten window: OK
                                                    d.simple_subtract["offset"].setChecked(True),
                                                    d.radio_rows.setChecked(True), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.process_actions["flatten"].trigger()             # Simple Flatten, Offset, Rows
        finally:
            main_module.FlattenDialog.exec = accept
        self.assertEqual(window.history, ["plane", "plane", "flatten"])
        z = dataset.channels[0].data
        processed = flatten_lines(subtract_plane(subtract_plane(z)))
        np.testing.assert_allclose(window.processed_data(), processed)
        np.testing.assert_allclose(window.plot.data, processed - np.nanmin(processed))  # relative Z
        self.assertEqual(window.processing_label.text(),
                         "<b>Processing:</b> global plane subtracted → global plane subtracted → lines flattened"
                         "  ·  <b>Display:</b> relative Z (minimum = 0)")
        self.assertTrue(main.act_undo_process.isEnabled())
        main.act_undo_process.trigger()
        self.assertEqual(window.history, ["plane", "plane"])
        main.act_restore.trigger()
        self.assertEqual(window.history, [])
        np.testing.assert_array_equal(window.processed_data(), z)
        np.testing.assert_array_equal(window.dataset.channels[0].data, z)  # never changed

    def test_units_follow_the_processing(self):
        window = self.open(rough_image())
        window.apply_step("equalize")
        self.assertEqual(window.plot.labels["z"], ("Topography equalized", ""))  # ranks 0...1, no unit
        self.assertLessEqual(np.nanmax(window.plot.data), 1.0)
        window.set_history(["derivative"])
        self.assertEqual(window.plot.labels["z"], ("dTopography/dx (per pixel)", "m"))

    def test_reverse_colours(self):
        window = self.open(rough_image())
        before = window.plot.map_image().pixelColor(0, 0)
        self.main.act_reverse.trigger()
        self.assertTrue(window.reversed_colours)
        self.assertNotEqual(window.plot.map_image().pixelColor(0, 0), before)
        self.assertIn("reversed colours", window.processing_label.text())
        self.assertEqual(window.processing_steps(), [])  # the data are not changed
        spectrum = self.open(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        self.main._update_process_actions()
        self.assertFalse(self.main.act_reverse.isEnabled())  # no map
        self.assertEqual(spectrum.processing_label.text(), "No processing: data as read from the file")

    def test_history_survives_paste_and_old_states(self):
        window = self.open(rough_image(), {"reverse": True})
        for step in ("plane", "plane", "equalize"):
            window.apply_step(step)
        self.main.copy_active("map")
        self.main.paste_window()
        APP.processEvents()
        pasted = self.main.active_data_window()
        self.assertIsNot(pasted, window)
        self.assertEqual(pasted.history, ["plane", "plane", "equalize"])
        self.assertTrue(pasted.reversed_colours)
        np.testing.assert_allclose(pasted.plot.data, window.plot.data)
        pasted.apply_view_state({"plane": True, "flatten": True})  # settings saved by the on/off version
        self.assertEqual(pasted.history, ["plane", "flatten"])

    def test_processed_data_contain_every_step(self):
        dataset = rough_image()
        window = self.open(dataset)
        for step in ("plane", "flatten", "plane"):
            window.apply_step(step)
        path = self.dir / "flat.yidata"
        self.assertTrue(self.main.save_active_as(path, export.PROCESSED))
        saved, state = session.read_data_file(path)
        np.testing.assert_allclose(saved.channels[0].data,
                                   apply_history(dataset.channels[0].data, ["plane", "flatten", "plane"]))
        self.assertEqual(saved.info["Processing"], "global plane subtracted → lines flattened → global plane subtracted")
        self.assertEqual(state["processing"], [])  # not applied twice when opened again

    def test_line_and_grid_windows(self):
        line = self.open(read_vert_line(sf.write_createc_line(self.dir, n=3)), {"reverse": True})
        self.assertTrue(line.reversed_colours)
        # No processing check boxes in the window (processing is in the Process menu) but the lock-in calibration's
        # (on / off, user's wish; its settings in their own window) and Bias auto offset correction's (Bias auto
        # offset: on / off, as in the windows of curves, user's wish); "Line cuts" turns the cuts on/off, "Show
        # cursors" only shows/hides the draggable lines.
        self.assertEqual([b.text() for b in line.findChildren(QtWidgets.QCheckBox)
                          if b not in (line.check_linecuts, line.check_cursors, line.lockin.check,
                                       line.x_offset_check)], [])
        self.assertFalse(line.lockin.check.isChecked())  # (off at first)
        line.combo_norm.setCurrentIndex(1)
        self.assertIn("each spectrum ÷ its mean", line.processing_label.text())
        self.assertIn("reversed colours", line.processing_label.text())
        grid_path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        grid = self.open(load_file(grid_path)[0], {"plane": True, "reverse": True})
        self.assertTrue(grid.reversed_colours)
        self.main._update_process_actions()
        self.assertEqual(grid.history, [])  # (the browser's Plane option: images only)
        self.assertTrue(self.main.process_actions["plane"].isEnabled())  # Global plane: every map (user's wish)
        self.assertFalse(self.main.process_actions["fit2"].isEnabled())  # the other image processing: images only
        self.assertTrue(self.main.act_reverse.isChecked())


if __name__ == "__main__":
    unittest.main()
