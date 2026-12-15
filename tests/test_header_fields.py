# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the header of exported data files (File ▸ Batch Export ▸ Header contents...)."""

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

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import batch_export, export, header_fields, name_fields  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.batch_export import BatchExportDialog  # noqa: E402
from yispm.gui.data_windows import GridWindow, ImageWindow, SpectrumWindow  # noqa: E402
from yispm.gui.header_fields import (DEFAULT, ITEMS, LABELS, TITLE, HeaderFields, HeaderFieldsDialog,  # noqa: E402
                                      entries)
from yispm.io import load_file  # noqa: E402

BIAS = np.linspace(1.1e-3, -1.1e-3, 320)  # 1.1 mV down to −1.1 mV
EVERYTHING = HeaderFields(ticked=[item.key for item in ITEMS])


def spectrum(name: str = "PS_Al(111)_00049.dat", folder: Path = Path(".")) -> SpectrumData:
    """An Al(111) spectrum: 200 nA at 1.1 mV, a 5 µV / 833 Hz lock-in, gain 10^6, a Nanonis header."""
    header = {"X (m)": "-234.808E-9", "Y (m)": "-259.534E-9", "Current>Gain": "LN 10^6",
              "Lock-in>Frequency (Hz)": "833E+0", "Lock-in>Amplitude": "5E-6"}
    return SpectrumData(name=name, source_path=folder / name, source_format="Nanonis spectrum",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=0.9e-9 + 1e-10 * np.cos(BIAS / 2e-4)),
                                  Channel(name="Current", unit="A", data=BIAS / 5500.0)],
                        x=Axis(name="Bias calc", unit="V", values=BIAS.copy()), metadata=header,
                        info={"Date": "13.11.2024 21:38:20", "Comment": "ac 5 uV, 200 nA: Gain 10E6",
                              "Bias": (1.1e-3, "V"), "Set point": (2e-7, "A")})


def image(folder: Path = Path(".")) -> ImageData:
    """A Createc-like topography: 324.4 mV, 137.1 pA, 10.09 nm × 5.045 nm, 256 × 128 pixels; its header has keys of
    a data matrix's own (Width, Value units) and a comment of two lines."""
    rows, cols = np.mgrid[0:128, 0:256]
    return ImageData(name="A261017.182818.dat", source_path=folder / "A261017.182818.dat",
                     source_format="Createc image", x_size=10.09e-9, y_size=5.045e-9,
                     channels=[Channel(name="Topography", unit="m", data=(rows + 2 * cols) * 1e-12)],
                     info={"Bias": (0.3244, "V"), "Set point": (137.1e-12, "A"), "Comment": "Au(111)\nafter anneal"},
                     metadata={"Gainpreamp / GainPre 10^": "9", "LockinAmpl": "20.000", "LockinFreq": "833.33",
                               "Width": "999 nm", "Value units": "V"})


def grid() -> GridData:
    sweep = np.linspace(-0.02, 0.02, 21)
    ones = np.ones((3, 4, 1))
    return GridData(name="Grid Spectroscopy002.3ds", source_path=Path("grid.3ds"), source_format="test",
                    channels=[Channel(name="Current", unit="A", data=ones * 1e-10 * np.tanh(sweep / 5e-3))],
                    sweep=Axis(name="Bias", unit="V", values=sweep), x_size=4e-9, y_size=3e-9,
                    info={"Bias": (0.02, "V"), "Set point": (1e-10, "A")},
                    metadata={"Temperature 1>Temperature 1 (K)": "0.34", "Magnet>Field (T)": "-0.5"})


def window(kind, dataset):
    widget = kind(dataset)
    widget.show()
    APP.processEvents()
    return widget


def found(widget) -> dict[str, dict[str, str]]:
    """Each part of a window's header: {key: value}."""
    return {item.key: dict(entries(item, widget)) for item in ITEMS}


class ChoiceTests(unittest.TestCase):
    def test_saved_choice(self):
        self.assertEqual(HeaderFields().ticked, [TITLE, LABELS, "source", "processing"])  # at first
        self.assertEqual(HeaderFields().summary(),
                         "Title and content + Column labels and units + Source file + Processing")
        fields = HeaderFields(ticked=["file_header", LABELS, "gone", "setpoint"])
        self.assertEqual(fields.ticked, [LABELS, "setpoint", "file_header"])  # in the order of the list
        self.assertEqual(HeaderFields.from_json(fields.to_json()).ticked, [LABELS, "setpoint", "file_header"])
        self.assertEqual(HeaderFields.from_json(HeaderFields(ticked=[]).to_json()).ticked, [])  # (nothing: kept)
        self.assertEqual(HeaderFields.from_json('{"ticked": ["source", "setpoint"]}').ticked,
                         [TITLE, LABELS, "source", "setpoint"])  # (saved when the title and labels were always written)
        self.assertEqual(HeaderFields.from_json("not json").ticked, list(DEFAULT))
        self.assertEqual(HeaderFields(ticked=[]).summary(), "Nothing: the numbers alone")

    def test_one_line(self):
        self.assertEqual(header_fields.one_line("Au(111)\r\n  after anneal\n\n"), "Au(111) / after anneal")
        self.assertEqual(header_fields.one_line("a\x00b"), "a b")
        self.assertEqual(header_fields.quantity(-5e-3, "T"), "-5 mT")          # (a unit without SI prefixes too)
        self.assertEqual(header_fields.quantity(5500.0, "Ω"), "5.5 kΩ")


class PartTests(unittest.TestCase):
    def tearDown(self):
        for widget in QtWidgets.QApplication.topLevelWidgets():
            widget.close()

    def test_parts_of_a_spectrum(self):
        parts = found(window(SpectrumWindow, spectrum()))
        setpoint = parts["setpoint"]
        self.assertEqual((setpoint["Setpoint bias"], setpoint["Setpoint current"]), ("1.1 mV", "200 nA"))
        self.assertEqual(setpoint["Tunnelling resistance"], "5.5 kΩ")
        self.assertRegex(setpoint["Conductance"], r"^181\.818 .S = 2\.3466\d* G₀$")
        self.assertEqual(parts["lockin"], {"Lock-in modulation": "5 µV", "Lock-in frequency": "833 Hz",
                                           "Current amplifier gain": "10^6 V/A"})
        self.assertEqual(parts["date"], {"Date": "2024-11-13 21:38"})
        self.assertEqual(parts["frame"], {"Sweep": "Bias calc from 1.1 to -1.1 mV, 320 points"})
        self.assertEqual(parts["position"], {"Tip position": "x = -234.808 nm, y = -259.534 nm"})
        self.assertEqual(parts["comment"], {"Comment": "ac 5 uV, 200 nA: Gain 10E6"})
        self.assertEqual(parts["conditions"], {})                            # (not in the file)
        self.assertEqual(parts["source"], {"Source file": "PS_Al(111)_00049.dat", "Format": "Nanonis spectrum"})
        self.assertEqual(parts["summary"]["Bias"], "1.1 mV")                 # Metadata ▸ General
        self.assertEqual(parts["file_header"]["Current>Gain"], "LN 10^6")    # (grouped by module, as Metadata shows)

    def test_parts_of_an_image_and_a_grid(self):
        parts = found(window(ImageWindow, image()))
        self.assertEqual(parts["setpoint"]["Setpoint bias"], "324.4 mV")
        self.assertEqual(parts["lockin"], {"Lock-in modulation": "20 mV", "Lock-in frequency": "833.33 Hz",
                                           "Current amplifier gain": "10^9 V/A"})  # (Createc keys)
        self.assertEqual(parts["frame"], {"Scan size": "10.09 × 5.045 nm", "Pixels": "256 × 128 (columns × rows)"})
        self.assertEqual(parts["comment"], {"Comment": "Au(111) / after anneal"})   # (on one line)
        self.assertEqual((parts["position"], parts["date"]), ({}, {}))
        parts = found(window(GridWindow, grid()))
        self.assertEqual(parts["conditions"], {"Temperature": "340 mK", "Magnetic field": "-500 mT"})
        self.assertEqual(parts["frame"]["Sweep"], "Bias from -20 to 20 mV, 21 points")

    @staticmethod
    def compose(widget, fields: HeaderFields = HeaderFields()):
        return fields.compose(widget, widget.plot, widget.export_details(widget.plot))

    def test_processing_step_by_step(self):
        widget = window(ImageWindow, image())
        widget.set_history(["plane", "flatten"])
        header = self.compose(widget)
        self.assertEqual(header.head[:4], ["Source file: A261017.182818.dat", "Format: Createc image",
                                           "Processing: 2 steps, in the order applied",
                                           "Processing 1: global plane subtracted"])
        self.assertTrue(header.head[4].startswith("Processing 2: lines flattened"), header.head[4])
        self.assertTrue(header.title and header.labels)
        self.assertIn("Channel: Topography", header.content)                # (what the plot shows: the content)
        self.assertEqual(header.tail, [])                                    # (nothing else chosen)
        widget.set_history([])
        self.assertIn("Processing: none (the data as read from the file)", self.compose(widget).head)
        nothing = self.compose(widget, HeaderFields(ticked=[]))
        self.assertEqual((nothing.title, nothing.content, nothing.head, nothing.labels, nothing.tail),
                         (False, [], [], False, []))
        labels = self.compose(widget, HeaderFields(ticked=[LABELS]))       # (the content goes with the title)
        self.assertEqual((labels.title, labels.content, labels.labels), (False, [], True))

    def test_processing_done_before(self):
        """A WSxM session's image (its processes noted on the channel): before this window's."""
        dataset = image()
        dataset.channels[0].meta["Processing"] = "plane → smooth"
        widget = window(ImageWindow, dataset)
        widget.set_history([])
        head = self.compose(widget).head
        self.assertIn("Processed before: plane → smooth", head)
        self.assertIn("Processing: none in this window", head)

    def test_long_parts_under_their_title(self):
        widget = window(ImageWindow, image())
        tail = self.compose(widget, EVERYTHING).tail
        self.assertLess(tail.index("Setpoint bias: 324.4 mV"), tail.index("[Measurement summary]"))
        self.assertLess(tail.index("[Measurement summary]"), tail.index("[File header]"))
        self.assertIn("Width: 999 nm", tail[tail.index("[File header]"):])
        self.assertLess(tail.index("Program: " + f"{header_fields.APP_NAME} {header_fields.__version__}"),
                        tail.index("[Measurement summary]"))                 # (the export: before the long parts)


class ExportTests(unittest.TestCase):
    """The files written by Batch Export with the header chosen (and opened again)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "exported"
        self.main = main_module.MainWindow()
        self.main.resize(1500, 1000)
        self.main.show()
        self.main.settings.setValue(batch_export.FOLDER_KEY, str(self.out))
        self.main.settings.remove(name_fields.SETTINGS_KEY)
        self.main.settings.remove(header_fields.SETTINGS_KEY)              # (at first: the defaults)
        APP.processEvents()

    def tearDown(self):
        self.main.settings.remove(header_fields.SETTINGS_KEY)              # (the next tests: the defaults)
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def export(self, dataset, fmt: export.SaveFormat, fields: HeaderFields | None = None, history=None) -> str:
        """``dataset`` opened (None: the window open) and exported in ``fmt``; the text of the file."""
        if dataset is not None:
            self.main.add_data_window(dataset)
            APP.processEvents()
        if history is not None:
            self.main.batch_export_windows()[-1].set_history(history)
        dialog = BatchExportDialog(self.main.batch_export_windows(), self.main.settings, self.main,
                                   ask=lambda _count: QtWidgets.QMessageBox.StandardButton.Yes)
        self.addCleanup(dialog.deleteLater)
        dialog.combo_format.setCurrentIndex(dialog.combo_format.findData(fmt.key))
        if fields is not None:
            dialog.set_header_fields(fields)
        dialog.accept()
        saved = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
        self.assertEqual(len(saved), 1)
        self.path = saved[0]
        return saved[0].read_text(encoding="utf-8")

    def test_data_matrix_with_every_part(self):
        text = self.export(image(self.dir), export.MATRIX, EVERYTHING, history=["plane"])
        lines = text.splitlines()
        self.assertEqual(lines[0], "# " + export.MATRIX_SIGNATURE)
        for line in ("# Processing 1: global plane subtracted", "# Channel: Topography", "# Width: 10.09 nm",
                     "# Setpoint bias: 324.4 mV", "# Tunnelling resistance: 2.36616 GΩ",
                     "# Comment: Au(111) / after anneal", "# [File header]", "# Width: 999 nm"):
            self.assertIn(line, lines)
        order = [lines.index(line) for line in ("# Channel: Topography",
                                                "# Source file: " + str(self.dir / "A261017.182818.dat"),
                                                "# Processing 1: global plane subtracted", "# Width: 10.09 nm",
                                                "# Size: 256 × 128 (columns × rows)", "# Setpoint bias: 324.4 mV",
                                                "# [File header]")]
        self.assertEqual(order, sorted(order))                               # the labels and units before the rest
        self.assertEqual(np.loadtxt(self.path).shape, (128, 256))           # (the header: comments)
        back = load_file(self.path)[0]                                       # opens again: the matrix's own keys
        self.assertAlmostEqual(back.x_size, 10.09e-9)                        # (not the file header's "999 nm")
        self.assertEqual(back.channels[0].unit, "m")

    def test_data_matrix_with_or_without_its_title_and_labels(self):
        text = self.export(image(self.dir), export.MATRIX)                  # at first: the four first parts
        self.assertTrue(text.startswith(f"# {export.MATRIX_SIGNATURE}\n# Channel: Topography\n"), text[:80])
        for line in ("# Source file: ", "# Processing", "# Width: 10.09 nm", "# Value units: "):
            self.assertIn(line, text)
        self.assertNotIn("# Setpoint bias", text)
        self.assertAlmostEqual(load_file(self.path)[0].y_size, 5.045e-9)
        text = self.export(None, export.MATRIX, HeaderFields(ticked=[LABELS]))  # the labels alone
        self.assertTrue(text.startswith("# Width: 10.09 nm\n"), text[:80])
        for gone in (export.MATRIX_SIGNATURE, "Channel", "Source file", "Processing"):
            self.assertNotIn(gone, text)
        text = self.export(None, export.MATRIX, HeaderFields(ticked=[TITLE]))   # the title alone
        self.assertTrue(text.startswith(f"# {export.MATRIX_SIGNATURE}\n# Channel: Topography\n"), text[:80])
        self.assertNotIn("# Width", text)
        back = load_file(self.path)[0]                                       # (opens again: no size nor unit)
        self.assertEqual((back.xy_unit, back.channels[0].unit), ("px", "a.u."))
        text = self.export(None, export.MATRIX, HeaderFields(ticked=[]))    # nothing: the numbers alone
        self.assertNotIn("#", text)
        self.assertEqual(np.loadtxt(self.path).shape, (128, 256))

    def test_curve_data_with_or_without_its_title_and_labels(self):
        self.export(spectrum(folder=self.dir), export.CURVES_DAT, HeaderFields(ticked=[]))  # nothing
        widget = self.main.batch_export_windows()[0]
        names, *numbers = widget.data_text(widget.plot, export.FILE_DIGITS)[0].splitlines()
        self.assertEqual(self.path.read_text(encoding="utf-8").splitlines(), numbers)  # (as without header)
        lines = self.export(None, export.CURVES_DAT, HeaderFields(ticked=[LABELS])).splitlines()
        self.assertEqual(lines, [names, *numbers])                           # the columns' names alone
        lines = self.export(None, export.CURVES_DAT, HeaderFields(ticked=[TITLE])).splitlines()
        self.assertEqual(lines[:2], ["# " + export.CURVES_SIGNATURE, "# Content: 1 curve(s) against Bias calc"])
        self.assertEqual(lines[2:], numbers)                                 # (no line of names)
        lines = self.export(None, export.CURVES_DAT, HeaderFields(ticked=[LABELS, "setpoint"])).splitlines()
        self.assertEqual(lines[:2], ["# Setpoint bias: 1.1 mV", "# Setpoint current: 200 nA"])  # (no title)
        self.assertEqual(lines[4:], [names, *numbers])

    def test_curve_data_with_its_names_last(self):
        text = self.export(spectrum(folder=self.dir), export.CURVES_DAT, EVERYTHING)
        lines = text.splitlines()
        names = next(k for k, line in enumerate(lines) if not line.startswith("#"))
        widget = self.main.batch_export_windows()[0]
        self.assertEqual(lines[names], widget.data_text(widget.plot)[0].splitlines()[0])  # the columns' names
        self.assertIn("# Setpoint bias: 1.1 mV", lines[:names])
        self.assertIn("# Lock-in modulation: 5 µV", lines[:names])
        self.assertIn("# Processing: none (the data as read from the file)", lines[:names])
        table = np.loadtxt(self.path, skiprows=names + 1)
        self.assertEqual(table.shape[0], 320)


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.settings = QtCore.QSettings()
        self.settings.clear()
        self.settings.setValue("batch_export/folder", tempfile.mkdtemp())
        bare = spectrum("bare.dat")
        bare.metadata, bare.info = {}, {}
        self.widgets = [window(SpectrumWindow, spectrum()), window(SpectrumWindow, bare),
                        window(ImageWindow, image())]

    def tearDown(self):
        for widget in self.widgets:
            widget.close()
        self.settings.clear()

    def files(self, *indices):
        return [(f"file{k}", self.widgets[k], self.widgets[k].active_plot()) for k in indices]

    def test_header_contents_window(self):
        dialog = HeaderFieldsDialog(HeaderFields(), self.files(0, 1), export.CURVES_DAT)
        self.addCleanup(dialog.deleteLater)
        items = {dialog.list.item(k).data(QtCore.Qt.ItemDataRole.UserRole): dialog.list.item(k)
                 for k in range(dialog.list.count())}
        self.assertEqual(list(items), [item.key for item in ITEMS])
        for key in (TITLE, LABELS):                                          # ticked at first, and free
            self.assertEqual(items[key].checkState(), QtCore.Qt.CheckState.Checked)
            self.assertTrue(items[key].flags() & QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            self.assertNotIn("(", items[key].text())                         # (every file has them)
        self.assertIn("(1 of 2 files)", items["lockin"].text())             # (the bare spectrum has none)
        self.assertIn("(0 of 2 files)", items["conditions"].text())
        names = self.widgets[0].data_text(self.widgets[0].plot)[0].splitlines()[0]
        preview = dialog.preview.toPlainText().splitlines()
        self.assertEqual(preview[:2], ["# " + export.CURVES_SIGNATURE, "# Content: 1 curve(s) against Bias calc"])
        self.assertIn("# Processing: none (the data as read from the file)", preview)
        self.assertNotIn("# Setpoint bias: 1.1 mV", preview)
        self.assertEqual(preview[-1], names)                                 # (the columns' names: last)
        dialog.set_ticked("setpoint", True)                                  # seen at once
        self.assertIn("# Setpoint bias: 1.1 mV", dialog.preview.toPlainText())
        self.assertIn("header lines, the last one the columns' names", dialog.preview_note.text())
        dialog.set_ticked(LABELS, False)                                     # no line of names
        self.assertNotIn(names, dialog.preview.toPlainText())
        dialog.set_ticked(TITLE, False)                                      # no title nor content
        preview = dialog.preview.toPlainText()
        self.assertNotIn(export.CURVES_SIGNATURE, preview)
        self.assertNotIn("# Content:", preview)
        self.assertTrue(preview.startswith("# Source file: PS_Al(111)_00049.dat"), preview[:60])
        dialog.combo_file.setCurrentIndex(1)                                 # the other file: none in its file
        self.assertIn("# Setpoint bias: 1.1 mV (the first point of the sweep)", dialog.preview.toPlainText())
        dialog.btn_none.click()                                              # the numbers alone
        self.assertEqual(dialog.fields().ticked, [])
        self.assertEqual(dialog.preview.toPlainText(), "")
        self.assertIn("No header", dialog.preview_note.text())
        dialog.btn_all.click()
        self.assertEqual(dialog.fields().ticked, [item.key for item in ITEMS])
        dialog.btn_defaults.click()
        self.assertEqual(dialog.fields().ticked, list(DEFAULT))

    def test_preview_of_a_data_matrix(self):
        dialog = HeaderFieldsDialog(HeaderFields(ticked=[TITLE, LABELS, "setpoint"]), self.files(2), export.MATRIX)
        self.addCleanup(dialog.deleteLater)
        lines = dialog.preview.toPlainText().splitlines()
        self.assertEqual(lines[0], "# " + export.MATRIX_SIGNATURE)
        self.assertLess(lines.index("# Width: 10.09 nm"), lines.index("# Setpoint bias: 324.4 mV"))
        self.assertIn("then the 128 rows of 256 values", dialog.preview_note.text())
        self.assertNotIn("YiSPM", dialog.preview_note.text())              # (it opens again as it is)
        dialog.set_ticked(LABELS, False)                                     # what it loses: said
        self.assertIn("no size nor unit", dialog.preview_note.text())
        dialog.set_ticked(TITLE, False)
        self.assertIn("will not recognise the file as a data matrix", dialog.preview_note.text())
        empty = HeaderFieldsDialog(HeaderFields(), [], export.MATRIX)        # (no file in this format)
        self.addCleanup(empty.deleteLater)
        self.assertIn("No file to export", empty.preview_note.text())

    def test_in_the_batch_export(self):
        dialog = BatchExportDialog(self.widgets, self.settings)
        self.addCleanup(dialog.deleteLater)

        def choose(fmt):
            dialog.combo_format.setCurrentIndex(dialog.combo_format.findData(fmt.key))

        choose(export.PNG)                                                   # pictures: no header
        self.assertFalse(dialog.form.isRowVisible(dialog.header_row))
        for fmt in (export.MATRIX, export.CURVES_DAT, export.CURVES_TXT):
            choose(fmt)
            self.assertTrue(dialog.form.isRowVisible(dialog.header_row), fmt.key)
        choose(export.CURVES_TXT_PLAIN)                                      # the numbers alone
        self.assertFalse(dialog.form.isRowVisible(dialog.header_row))
        choose(export.CURVES_DAT)
        self.assertEqual(dialog.btn_header.text(), "Header contents...")
        self.assertEqual(dialog.header_summary.text(),
                         "Title and content + Column labels and units + Source file + Processing")
        self.assertEqual([name for name, _w, _p in dialog.header_files()], ["PS_Al(111)_00049.dat", "bare.dat"])
        original = HeaderFieldsDialog.exec

        def tick(fields_dialog):
            fields_dialog.set_ticked("setpoint", True)
            return QtWidgets.QDialog.DialogCode.Accepted

        HeaderFieldsDialog.exec = tick
        try:
            self.assertTrue(dialog.choose_header_fields())
        finally:
            HeaderFieldsDialog.exec = original
        self.assertIn("+ Setpoint", dialog.header_summary.text())
        chosen = [TITLE, LABELS, "source", "processing", "setpoint"]
        self.assertEqual(HeaderFields.load(self.settings).ticked, chosen)   # (kept)
        self.assertIs(dialog.options()["header_fields"], dialog.header_fields)
        again = BatchExportDialog(self.widgets, self.settings)              # the next export: the same choice
        self.addCleanup(again.deleteLater)
        self.assertEqual(again.header_fields.ticked, chosen)


if __name__ == "__main__":
    unittest.main()
