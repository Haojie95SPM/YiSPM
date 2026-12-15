# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Process ▸ Duplicate: the active window again, in an independent new window."""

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
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


def image() -> ImageData:
    rows, cols = np.indices((30, 40), dtype=float)
    z = 0.1 * cols + 0.05 * rows + np.random.default_rng(2).normal(0, 0.01, (30, 40))
    return ImageData(name="terraces", source_path=Path("terraces"), source_format="test", x_size=4e-9,
                     y_size=3e-9, channels=[Channel(name="Z", unit="m", data=z)])


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def test_image_window_duplicated_as_it_is_and_independent(self):
        main = self.main
        self.assertFalse(main.act_duplicate.isEnabled())                 # no data window yet
        source = main.add_data_window(image())
        widget = source.widget()
        widget.apply_step("plane")
        widget.set_colormap("Gray")
        widget.toggle_reversed() if hasattr(widget, "toggle_reversed") else None
        APP.processEvents()
        self.assertTrue(main.act_duplicate.isEnabled())
        self.assertIn(main.act_duplicate, [a for bar in main.image_rows.rows for a in bar.actions()])
        self.assertIn(main.act_duplicate, main.curve_toolbar.actions())
        self.assertEqual(main.act_duplicate.shortcut().toString(), "Ctrl+D")
        before = len(main.data_windows())
        main.act_duplicate.trigger()
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        copy_window = main.data_windows()[-1]
        copy = copy_window.widget()
        self.assertEqual(copy.dataset.name, "terraces (duplicate)")
        self.assertEqual(copy.history, ["plane"])                         # as it is now
        self.assertEqual(copy.colormap_name, "Gray")
        self.assertEqual(copy.reversed_colours, widget.reversed_colours)
        np.testing.assert_array_equal(copy.processed_data(), widget.processed_data())
        self.assertFalse(np.shares_memory(copy.dataset.channels[0].data, widget.dataset.channels[0].data))
        self.assertEqual(copy_window.geometry().topLeft() - source.geometry().topLeft(), QtCore.QPoint(28, 28))
        copy.apply_step("flatten")                                         # changing one...
        self.assertEqual(widget.history, ["plane"])                        # ...leaves the other as it was
        source.close()                                                     # closing one...
        APP.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.assertIn(copy_window, main.data_windows())                    # ...keeps the other
        self.assertTrue(copy_window.isVisible())
        self.assertEqual(copy.history, ["plane", "flatten"])
        main.mdi.setActiveSubWindow(copy_window)
        main.act_duplicate.trigger()                                       # a duplicate of the duplicate
        self.assertEqual(main.data_windows()[-1].widget().dataset.name, "terraces (duplicate) (duplicate)")

    def test_curves_and_grids(self):
        main = self.main
        tmp = Path(self.tmp.name)
        spectrum = main.add_data_window(load_file(sf.write_nanonis_dat(tmp / "spec.dat"))[0])
        APP.processEvents()
        main.act_duplicate.trigger()
        copy = main.data_windows()[-1].widget()
        self.assertEqual(type(copy), type(spectrum.widget()))
        self.assertEqual(copy.dataset.name, f"{spectrum.widget().dataset.name} (duplicate)")
        path, _ = sf.write_nanonis_3ds(tmp / "grid.3ds")
        grid = main.add_data_window(load_file(path)[0])
        APP.processEvents()
        main.act_duplicate.trigger()
        copy = main.data_windows()[-1].widget()
        self.assertEqual(type(copy), type(grid.widget()))
        self.assertEqual(copy.view_state().get("channel"), grid.widget().view_state().get("channel"))


if __name__ == "__main__":
    unittest.main()
