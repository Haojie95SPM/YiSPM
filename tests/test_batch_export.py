# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of File ▸ Batch Export: every image and curve window saved at once in one of the Save As formats, into one
folder, under names that can be changed first."""

from __future__ import annotations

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

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import batch_export, export, name_fields  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.batch_export import NAME, PART, TARGET, BatchExportDialog  # noqa: E402
from yispm.io.createc import read_vert_line  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

YES, NO, CANCEL = (QtWidgets.QMessageBox.StandardButton.Yes, QtWidgets.QMessageBox.StandardButton.No,
                   QtWidgets.QMessageBox.StandardButton.Cancel)


def spectrum(folder: Path, name: str) -> SpectrumData:
    bias = np.linspace(-0.02, 0.02, 41)
    return SpectrumData(name=name, source_path=folder / name, source_format="test",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=1e-11 * (3 + 100 * np.abs(bias))),
                                  Channel(name="Current", unit="A", data=1e-10 * np.tanh(bias / 5e-3))],
                        x=Axis(name="Bias calc", unit="V", values=bias))


def grid(folder: Path, name: str) -> GridData:
    bias = np.linspace(-0.02, 0.02, 21)
    ones = np.ones((3, 4, 1))
    return GridData(name=name, source_path=folder / name, source_format="test",
                    channels=[Channel(name="Current", unit="A", data=ones * 1e-10 * np.tanh(bias / 5e-3)),
                              Channel(name="LI_Demod_1_X", unit="A", data=ones * 1e-11 * (3 + 100 * np.abs(bias)))],
                    sweep=Axis(name="Bias", unit="V", values=bias), x_size=4e-9, y_size=3e-9)


def image(folder: Path, name: str) -> ImageData:
    rows, cols = np.mgrid[0:16, 0:16]
    return ImageData(name=name, source_path=folder / name, source_format="test", x_size=1e-8, y_size=1e-8,
                     channels=[Channel(name="Z", unit="m", data=(rows + 2 * cols) * 1e-11)])


class BatchExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.data = self.dir / "data"
        self.data.mkdir()
        self.out = self.dir / "exported"
        self.main = main_module.MainWindow()
        self.main.resize(1500, 1000)
        self.main.show()
        self.main.settings.setValue(batch_export.FOLDER_KEY, str(self.out))
        self.main.settings.setValue(batch_export.FORMAT_KEY, export.PNG.key)
        self.main.settings.remove(name_fields.SETTINGS_KEY)  # (the windows' names alone, whatever was chosen before)
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def open(self, *datasets):
        for dataset in datasets:
            self.main.add_data_window(dataset)
        APP.processEvents()
        return self.main.batch_export_windows()

    def dialog(self, answer=YES) -> BatchExportDialog:
        dialog = BatchExportDialog(self.main.batch_export_windows(), self.main.settings, self.main,
                                   ask=lambda _count: answer)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def choose(self, dialog: BatchExportDialog, fmt: export.SaveFormat) -> None:
        dialog.combo_format.setCurrentIndex(dialog.combo_format.findData(fmt.key))

    def test_in_the_file_menu_after_save_as(self):
        main = self.main
        actions = main.file_menu.actions()
        self.assertEqual(actions.index(main.act_batch_export), actions.index(main.act_save_as) + 1)
        self.assertEqual(main.act_batch_export.text(), "&Batch Export...")
        main._update_edit_actions()
        self.assertFalse(main.act_batch_export.isEnabled())                  # nothing to export yet
        self.open(spectrum(self.data, "a.dat"))
        self.assertTrue(main.act_batch_export.isEnabled())

    def test_formats_of_the_save_as_list(self):
        self.open(spectrum(self.data, "a.dat"), spectrum(self.data, "b.dat"))
        curves = [fmt.filter for fmt in self.dialog().formats]
        self.assertEqual(curves, [f.filter for f in export.formats_for(False)])  # curves only: their Save As list
        self.open(image(self.data, "scan.sxm"))
        both = self.dialog().formats
        for fmt in (*export.PICTURES, export.MATRIX, export.MATRIX_PLAIN, export.CURVES_DAT, export.CURVES_TXT,
                    export.PROCESSED):
            self.assertIn(fmt, both)
        self.assertNotIn(export.MOVIE, both)                                 # (no movie window)
        self.assertEqual(both[:len(export.PICTURES)], list(export.PICTURES))  # in the order of Save As

    def test_names_of_the_windows_at_first_and_made_unique(self):
        self.open(spectrum(self.data, "PS_TaSSe_00038.dat"), spectrum(self.data, "PS_TaSSe_00038.dat"),
                  image(self.data, "scan.sxm"))
        dialog = self.dialog()
        self.assertEqual([row.stem for row in dialog.rows], ["PS_TaSSe_00038", "PS_TaSSe_00038_2", "scan"])
        self.assertEqual(dialog.table.item(0, TARGET).text(), "PS_TaSSe_00038.png")
        self.assertEqual([dialog.table.item(k, PART).text() for k in range(3)], ["Graph", "Graph", "Image"])
        self.assertTrue(dialog.btn_export.isEnabled())
        self.assertIn("3 windows exported as PNG image", dialog.summary.text())

    def test_never_replaces_a_measured_file(self):
        self.open(spectrum(self.data, "spec.dat"))
        (self.data / "spec.dat").write_text("measured")
        dialog = self.dialog()
        dialog.edit_folder.setText(str(self.data))                           # its own folder, as curve data (.dat)
        self.choose(dialog, export.CURVES_DAT)
        self.assertEqual(dialog.rows[0].stem, "spec_saved")                  # (as Save As offers it)
        dialog.set_name(0, "spec")                                           # typed: refused
        self.assertEqual(dialog.rows[0].status, "error")
        self.assertIn("measured file", dialog.table.item(0, TARGET).text())
        self.assertFalse(dialog.btn_export.isEnabled())
        dialog.accept()
        self.assertEqual(dialog.result(), 0)                                 # (not exported)
        self.assertEqual((self.data / "spec.dat").read_text(), "measured")

    def test_names_typed_checked(self):
        self.open(spectrum(self.data, "a.dat"), spectrum(self.data, "b.dat"))
        dialog = self.dialog()
        dialog.set_name(0, "b")                                              # the other window's name
        self.assertEqual(dialog.rows[0].stem, "b")
        self.assertEqual(dialog.rows[1].stem, "b_2")                         # (a name not typed: moved aside)
        self.assertTrue(dialog.btn_export.isEnabled())
        dialog.set_name(1, "b.png")                                          # typed with its extension: the same
        self.assertEqual(dialog.rows[1].status, "error")
        self.assertFalse(dialog.btn_export.isEnabled())
        dialog.set_name(1, "bad:name")
        self.assertIn("not a file name", dialog.table.item(1, TARGET).text())
        dialog.set_name(1, "  ")
        self.assertIn("no file name", dialog.table.item(1, TARGET).text())
        dialog.set_name(1, "second")
        self.assertTrue(dialog.btn_export.isEnabled())
        dialog.reset_names()                                                 # the windows' names again
        self.assertEqual([row.stem for row in dialog.rows], ["a", "b"])

    def test_windows_of_another_kind_left_out(self):
        self.open(spectrum(self.data, "a.dat"), image(self.data, "scan.sxm"))
        dialog = self.dialog()
        self.choose(dialog, export.MATRIX)                                   # a data matrix: images only
        self.assertEqual(dialog.rows[0].status, "other kind")
        self.assertIn("not offered for this window", dialog.table.item(0, TARGET).text())
        self.assertFalse(dialog.table.item(0, NAME).flags() & QtCore.Qt.ItemFlag.ItemIsEditable)
        self.assertEqual(dialog.exported_rows(), [1])
        self.assertIn("1 window left out", dialog.summary.text())
        self.choose(dialog, export.CURVES_TXT)                               # curve data: curves only
        self.assertEqual(dialog.exported_rows(), [0])
        dialog.table.item(0, 0).setCheckState(QtCore.Qt.CheckState.Unchecked)  # unticked: nothing left
        self.assertFalse(dialog.btn_export.isEnabled())

    def test_options_shown_for_the_format(self):
        self.open(spectrum(self.data, "a.dat"), image(self.data, "scan.sxm"))
        dialog = self.dialog()
        dialog.show()
        APP.processEvents()
        form = dialog.pictures.layout()
        rows = dialog._picture_rows
        self.assertTrue(dialog.pictures.isVisible())                         # PNG: content and resolution
        self.assertTrue(form.isRowVisible(rows["content"]) and form.isRowVisible(rows["dpi"]))
        self.assertFalse(form.isRowVisible(rows["quality"]))
        self.choose(dialog, export.JPEG)
        self.assertTrue(form.isRowVisible(rows["quality"]))
        self.choose(dialog, export.SVG)                                      # vector: no resolution
        self.assertFalse(form.isRowVisible(rows["dpi"]))
        self.choose(dialog, export.CURVES_DAT)                               # numbers: no picture options
        self.assertFalse(dialog.pictures.isVisible())

    def test_export_every_window(self):
        self.open(spectrum(self.data, "a.dat"), spectrum(self.data, "b.dat"), image(self.data, "scan.sxm"))
        dialog = self.dialog()
        dialog.set_name(1, "second curve")                                   # renamed before exporting
        dialog.spin_dpi.setValue(96)
        dialog.accept()
        self.assertEqual(dialog.result(), QtWidgets.QDialog.DialogCode.Accepted)
        self.assertTrue(self.out.is_dir())                                   # (a new folder: made)
        saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
        self.assertEqual(sorted(p.name for p in saved), ["a.png", "scan.png", "second curve.png"])
        for path in saved:
            self.assertFalse(QtGui.QImage(str(path)).isNull(), path)
        self.assertIn("3 files saved as PNG image", self.main.statusBar().currentMessage())
        self.assertEqual(self.main.settings.value(batch_export.FOLDER_KEY), str(self.out))  # (the next start)

    def test_curve_data_and_processed_data(self):
        self.open(spectrum(self.data, "a.dat"), image(self.data, "scan.sxm"))
        dialog = self.dialog()
        self.choose(dialog, export.CURVES_DAT)
        dialog.accept()
        saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
        self.assertEqual([p.name for p in saved], ["a.dat"])                 # the image: no curve data
        self.assertTrue(saved[0].read_text(encoding="utf-8").startswith(f"# {export.CURVES_SIGNATURE}"))
        self.assertEqual(self.main.settings.value(batch_export.FORMAT_KEY), export.CURVES_DAT.key)
        for fmt in (export.CURVES_DAT_PLAIN, export.CURVES_TXT_PLAIN):     # the numbers alone (user's wish)
            with self.subTest(fmt=fmt.key):
                dialog = self.dialog()
                self.choose(dialog, fmt)
                self.assertEqual(dialog.exported_rows(), [0])                # (curves only, as with a header)
                dialog.accept()
                saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
                self.assertEqual([p.name for p in saved], ["a" + fmt.extensions[0]])
                text = saved[0].read_text(encoding="utf-8")
                self.assertNotIn("#", text)
                self.assertEqual(np.loadtxt(saved[0]).shape, (41, 2))       # the bias and the curve shown, 41 points
                saved[0].unlink()
        dialog = self.dialog()
        self.assertIs(dialog.format(), export.CURVES_TXT_PLAIN)              # the format chosen last
        self.choose(dialog, export.PROCESSED)                                # every window
        dialog.accept()
        saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
        self.assertEqual(sorted(p.name for p in saved), ["a.yidata", "scan.yidata"])

    def test_files_already_in_the_folder(self):
        self.open(spectrum(self.data, "a.dat"), spectrum(self.data, "b.dat"))
        self.out.mkdir()
        (self.out / "a.png").write_bytes(b"old")
        dialog = self.dialog(answer=NO)                                      # kept: that window not exported
        self.assertEqual(dialog.rows[0].status, "replace")
        self.assertIn("replaces a file", dialog.table.item(0, TARGET).text())
        dialog.accept()
        self.assertEqual([path.name for _w, _p, path in dialog.jobs()], ["b.png"])
        dialog = self.dialog(answer=CANCEL)                                  # back to the list
        dialog.accept()
        self.assertNotEqual(dialog.result(), QtWidgets.QDialog.DialogCode.Accepted)
        dialog = self.dialog(answer=YES)                                     # replaced
        dialog.accept()
        saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
        self.assertEqual(sorted(p.name for p in saved), ["a.png", "b.png"])
        self.assertNotEqual((self.out / "a.png").read_bytes(), b"old")

    def test_from_the_menu(self):
        self.open(spectrum(self.data, "a.dat"))
        original = BatchExportDialog.exec
        BatchExportDialog.exec = lambda d: (d.accept(), d.result())[-1]
        try:
            saved = self.main.batch_export_dialog()
        finally:
            BatchExportDialog.exec = original
        self.assertEqual([p.name for p in saved], ["a.png"])
        self.assertTrue((self.out / "a.png").is_file())

    def test_grid_and_line_windows_with_their_parts(self):
        """Windows with a map and graphs (as Save As: the part clicked last, chosen in the list): a grid, a line
        spectroscopy."""
        self.open(spectrum(self.data, "a.dat"), grid(self.data, "grid.3ds"),
                  read_vert_line(sf.write_createc_line(self.data, n=3)))
        windows = self.main.batch_export_windows()
        self.assertEqual(len(windows), 3)                                   # every data window
        windows[1]._clicked_plot = windows[1].spectrum                       # (the grid's spectrum clicked last)
        dialog = self.dialog()
        self.assertEqual([dialog.table.item(k, 1).text() for k in range(3)], ["Curves", "Grid", "Line spectroscopy"])
        self.assertNotIn(0, dialog.part_boxes)                               # (one part: no list)
        grid_parts = dialog.part_boxes[1]
        self.assertEqual([grid_parts.itemText(k) for k in range(grid_parts.count())], ["Map", "Spectrum"])
        self.assertEqual(grid_parts.currentText(), "Spectrum")               # the part clicked last
        line_parts = dialog.part_boxes[2]
        self.assertEqual(line_parts.itemText(0), "Map")
        self.assertIn("Spectrum", [line_parts.itemText(k) for k in range(line_parts.count())])
        self.assertEqual(line_parts.currentText(), "Map")                    # (nothing clicked: its map)
        self.assertEqual(dialog.exported_rows(), [0, 1, 2])                  # PNG: all of them

        self.choose(dialog, export.MATRIX)                                   # a data matrix: the maps
        self.assertEqual(grid_parts.currentText(), "Map")                    # (the spectrum is not offered)
        self.assertFalse(grid_parts.model().item(1).isEnabled())
        self.assertEqual(dialog.exported_rows(), [1, 2])
        self.choose(dialog, export.CURVES_DAT)                               # curve data: the graphs
        self.assertEqual(grid_parts.currentText(), "Spectrum")
        self.assertEqual(line_parts.currentText(), "Spectrum")               # (its first graph)
        self.assertEqual(dialog.exported_rows(), [0, 1, 2])
        self.choose(dialog, export.PROCESSED)                                # the whole window: no part to choose
        self.assertFalse(grid_parts.isEnabled())
        self.choose(dialog, export.PNG)
        self.assertTrue(grid_parts.isEnabled())
        self.assertEqual(line_parts.currentText(), "Map")                    # (back to the part chosen)
        dialog.set_part(2, "Spectrum")                                       # chosen in the list
        dialog.accept()
        plots = {path.stem: plot for _widget, plot, path in dialog.jobs()}
        self.assertIs(plots["grid"], windows[1].spectrum)
        self.assertIs(plots[dialog.rows[2].stem], windows[2].spectrum)
        saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
        self.assertEqual(len(saved), 3)
        for path in saved:
            self.assertFalse(QtGui.QImage(str(path)).isNull(), path)

    def test_grid_as_data_matrix_and_curve_data(self):
        self.open(grid(self.data, "grid.3ds"))
        for fmt, signature in ((export.MATRIX, export.MATRIX_SIGNATURE), (export.CURVES_TXT, export.CURVES_SIGNATURE)):
            with self.subTest(fmt=fmt.label):
                dialog = self.dialog()
                self.choose(dialog, fmt)
                dialog.accept()
                saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
                self.assertEqual(len(saved), 1)
                self.assertTrue(saved[0].read_text(encoding="utf-8").startswith(f"# {signature}"))
                saved[0].unlink()

    def test_one_failure_does_not_stop_the_others(self):
        self.open(spectrum(self.data, "a.dat"), spectrum(self.data, "b.dat"))
        dialog = self.dialog()
        dialog.accept()
        jobs = dialog.jobs()
        jobs[0] = (jobs[0][0], jobs[0][1], self.dir / "missing folder" / "a.png")  # (cannot be written)
        saved, errors = batch_export.run_batch(jobs, dialog.format(), dialog.options())
        self.assertEqual([p.name for p in saved], ["b.png"])
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("a.png: "))


if __name__ == "__main__":
    unittest.main()
