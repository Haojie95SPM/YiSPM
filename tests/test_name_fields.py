# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the metadata in exported file names (File ▸ Batch Export ▸ Metadata fields...)."""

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
from yispm.gui import name_fields  # noqa: E402
from yispm.gui.batch_export import BatchExportDialog  # noqa: E402
from yispm.gui.data_windows import GridWindow, ImageWindow, SpectrumWindow  # noqa: E402
from yispm.gui.name_fields import FIELDS, NameFields, NameFieldsDialog, compose, field_text, quantity  # noqa: E402

BIAS = np.linspace(1.1e-3, -1.1e-3, 320)  # as the user's Al(111) spectrum: 1.1 mV down to −1.1 mV


def spectrum(name: str = "PS_Al(111)_241111_340mK_00049.dat", **metadata) -> SpectrumData:
    """The user's Al(111) spectrum: 200 nA at 1.1 mV, a 5 µV / 833 Hz lock-in, gain 10^6, a Nanonis header."""
    header = {"X (m)": "-234.808E-9", "Y (m)": "-259.534E-9", "Current>Gain": "LN 10^6",
              "Lock-in>Frequency (Hz)": "833E+0", "Lock-in>Amplitude": "5E-6", **metadata}
    return SpectrumData(name=name, source_path=Path(name), source_format="test",
                        channels=[Channel(name="LI Demod 1 X", unit="A", data=0.9e-9 + 1e-10 * np.cos(BIAS / 2e-4)),
                                  Channel(name="Current", unit="A", data=BIAS / 5500.0)],
                        x=Axis(name="Bias calc", unit="V", values=BIAS.copy()), metadata=header,
                        info={"Date": "13.11.2024 21:38:20", "Comment": "ac 5 uV, 200 nA: Gain 10E6",
                              "Bias": (1.1e-3, "V"), "Set point": (2e-7, "A")})


def image() -> ImageData:
    """A Createc-like topography: 324.4 mV, 137.1 pA, 10.09 nm, 256 × 128 pixels."""
    return ImageData(name="A261017.182818.dat", source_path=Path("A261017.182818.dat"), source_format="test",
                     x_size=10.09e-9, y_size=5.045e-9,
                     channels=[Channel(name="Topography", unit="m", data=np.zeros((128, 256)))],
                     info={"Bias": (0.3244, "V"), "Set point": (137.1e-12, "A")},
                     metadata={"Gainpreamp / GainPre 10^": "9", "LockinAmpl": "20.000", "LockinFreq": "833.33"})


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


EVERYTHING = NameFields(ticked=[f.key for f in FIELDS])


def texts(widget, fields: NameFields = EVERYTHING) -> dict[str, str]:
    return {f.key: field_text(widget, f, fields) for f in FIELDS}


class FieldTests(unittest.TestCase):
    def tearDown(self):
        for widget in QtWidgets.QApplication.topLevelWidgets():
            widget.close()

    def test_quantity(self):
        self.assertEqual(quantity(-1.2e-3, "V"), "-1.2mV")
        self.assertEqual(quantity(2.5e-7, "A"), "250nA")
        self.assertEqual(quantity(0.34, "K"), "340mK")
        self.assertEqual(quantity(-5e-3, "T"), "-5mT")                        # (a unit without SI prefixes too)
        self.assertEqual(quantity(5500.0, "Ω"), "5.5kΩ")

    def test_fields_of_a_spectrum(self):
        """The user's Al(111) spectrum: every field it has, as written in a name."""
        found = texts(window(SpectrumWindow, spectrum()))
        self.assertEqual(found, {
            "name": "PS_Al(111)_241111_340mK_00049", "bias": "V1.1mV", "current": "I200nA",
            "resistance": "R5.5kOhm", "conductance": "G181.8uS", "quantum": "G2.347G0", "modulation": "Vmod5uV",
            "frequency": "f833Hz", "gain": "Gain1e6", "temperature": "", "field": "", "date": "2024-11-13",
            "time": "2138", "channel": "LI-Demod-1-X", "size": "", "pixels": "", "sweep": "1.1to-1.1mV",
            "points": "320pts", "position": "X-234.8nm_Y-259.5nm", "comment": "ac-5-uV-200-nA-Gain-10E6"})

    def test_fields_of_an_image_and_a_grid(self):
        found = texts(window(ImageWindow, image()))
        self.assertEqual((found["bias"], found["current"], found["resistance"]), ("V324.4mV", "I137.1pA",
                                                                                   "R2.366GOhm"))
        self.assertEqual(found["quantum"], "G5.455e-6G0")                     # (no "e-06")
        self.assertEqual((found["modulation"], found["frequency"], found["gain"]), ("Vmod20mV", "f833.3Hz",
                                                                                   "Gain1e9"))  # (Createc keys)
        self.assertEqual((found["size"], found["pixels"], found["channel"]), ("10.09x5.045nm", "256x128px",
                                                                               "Topography"))
        self.assertEqual((found["sweep"], found["points"], found["date"]), ("", "", ""))  # (not in the file)
        found = texts(window(GridWindow, grid()))
        self.assertEqual((found["temperature"], found["field"]), ("T340mK", "B-500mT"))   # from its header
        self.assertEqual((found["sweep"], found["points"], found["pixels"]), ("-20to20mV", "21pts", "4x3px"))

    def test_how_they_are_written(self):
        widget = window(SpectrumWindow, spectrum())
        plain = NameFields(ticked=["name", "bias", "resistance", "position"])
        self.assertEqual(compose(widget, plain), "PS_Al(111)_241111_340mK_00049_V1.1mV_R5.5kOhm_X-234.8nm_Y-259.5nm")
        bare = NameFields(ticked=["bias", "resistance", "position"], labels=False, plain=False, separator=" ")
        self.assertEqual(compose(widget, bare), "1.1mV 5.5kΩ -234.8nm -259.5nm")  # (minus signs kept)
        ordered = NameFields(order=["resistance", "name"] + [f.key for f in FIELDS], ticked=["name", "resistance"],
                             separator="-")
        self.assertEqual(compose(widget, ordered), "R5.5kOhm-PS_Al(111)_241111_340mK_00049")  # in the order chosen
        self.assertEqual(compose(widget, NameFields(ticked=["temperature"])), "")  # (none it has: "")

    def test_dates(self):
        for date, expected in (("13.11.2024 21:38:20", ("2024-11-13", "2138")), ("2026-10-17T09:05:00", ("2026-10-17",
                               "0905")), ("1/2/2024", ("2024-02-01", "")), ("26.10.23 11:40", ("2023-10-26", "1140")),
                               ("not a date", ("", ""))):
            with self.subTest(date=date):
                dataset = spectrum()
                dataset.info["Date"] = date
                self.assertEqual(name_fields._date_parts(window(SpectrumWindow, dataset)), expected)

    def test_saved_choice(self):
        fields = NameFields(order=["bias", "name"], ticked=["bias", "name"], separator="-", labels=False)
        again = NameFields.from_json(fields.to_json())
        self.assertEqual(again.order[:2], ["bias", "name"])
        self.assertEqual(again.order[2:], [f.key for f in FIELDS if f.key not in ("bias", "name")])  # (new: added)
        self.assertEqual(again.ticked, ["bias", "name"])
        self.assertEqual((again.separator, again.labels, again.plain), ("-", False, True))
        self.assertEqual(NameFields.from_json('{"ticked": ["gone", "name"], "separator": "/"}').ticked, ["name"])
        self.assertEqual(NameFields.from_json('{"separator": "/"}').separator, "_")  # (not one offered)
        self.assertEqual(NameFields.from_json("not json").ticked, ["name"])
        self.assertEqual(NameFields().summary(), "Window name")


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.settings = QtCore.QSettings()
        self.settings.clear()
        self.settings.setValue("batch_export/folder", tempfile.mkdtemp())
        self.widgets = [window(SpectrumWindow, spectrum()), window(ImageWindow, image())]

    def tearDown(self):
        for widget in self.widgets:
            widget.close()
        self.settings.clear()  # (the next tests: the windows' names alone)

    def test_fields_window(self):
        dialog = NameFieldsDialog(NameFields(), self.widgets, ".png")
        self.addCleanup(dialog.deleteLater)
        items = [dialog.list.item(k) for k in range(dialog.list.count())]
        self.assertEqual([i.data(QtCore.Qt.ItemDataRole.UserRole) for i in items], [f.key for f in FIELDS])
        self.assertIn("e.g. V1.1mV", items[1].text())                       # an example of the first window
        temperature = next(i for i in items if i.data(QtCore.Qt.ItemDataRole.UserRole) == "temperature")
        self.assertIn("0 of 2 windows", temperature.text())                 # (in neither of them)
        self.assertIn("<b>PS_Al(111)_241111_340mK_00049.png</b>", dialog.preview.text())
        dialog.set_ticked("bias", True)
        dialog.set_ticked("current", True)
        self.assertIn("PS_Al(111)_241111_340mK_00049_V1.1mV_I200nA.png", dialog.preview.text())
        dialog.list.setCurrentRow(2)                                         # Current one place up
        dialog.move(-1)
        self.assertEqual(dialog.fields().ticked, ["name", "current", "bias"])
        self.assertIn("_I200nA_V1.1mV.png", dialog.preview.text())
        dialog.combo_separator.setCurrentIndex(dialog.combo_separator.findData("-"))
        dialog.check_labels.setChecked(False)
        self.assertIn("PS_Al(111)_241111_340mK_00049-200nA-1.1mV.png", dialog.preview.text())
        dialog.window_name_only()
        self.assertEqual(dialog.fields().ticked, ["name"])

    def test_in_the_batch_export(self):
        dialog = BatchExportDialog(self.widgets, self.settings, ask=lambda _n: QtWidgets.QMessageBox.StandardButton.Yes)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual([row.stem for row in dialog.rows], ["PS_Al(111)_241111_340mK_00049", "A261017.182818"])
        self.assertEqual(dialog.fields_summary.text(), "Window name")
        dialog.set_name(1, "my topography")                                  # typed: kept as typed
        dialog.set_name_fields(NameFields(ticked=["name", "bias", "current", "resistance", "sweep"]))
        self.assertEqual(dialog.rows[0].stem, "PS_Al(111)_241111_340mK_00049_V1.1mV_I200nA_R5.5kOhm_1.1to-1.1mV")
        self.assertEqual(dialog.rows[1].stem, "my topography")
        self.assertIn("Window name + Bias + Current + Tunnelling resistance + Sweep range",
                      dialog.fields_summary.text())
        dialog.reset_names()                                                 # the image: its fields (no sweep)
        self.assertEqual(dialog.rows[1].stem, "A261017.182818_V324.4mV_I137.1pA_R2.366GOhm")
        self.assertEqual(NameFields.load(self.settings).ticked, ["name", "bias", "current", "resistance", "sweep"])
        again = BatchExportDialog(self.widgets, self.settings)              # (the next export: the same fields)
        self.addCleanup(again.deleteLater)
        self.assertEqual(again.rows[0].stem, dialog.rows[0].stem)
        dialog.set_name_fields(NameFields(ticked=["temperature"]))          # none of them has it: their names
        self.assertEqual([row.stem for row in dialog.rows], ["PS_Al(111)_241111_340mK_00049", "A261017.182818"])
        dialog.accept()
        self.assertEqual([path.name for _w, _p, path in dialog.jobs()],
                         ["PS_Al(111)_241111_340mK_00049.png", "A261017.182818.png"])

    def test_metadata_button_opens_the_fields_window(self):
        dialog = BatchExportDialog(self.widgets, self.settings)
        self.addCleanup(dialog.deleteLater)
        original = NameFieldsDialog.exec

        def choose(fields_dialog):
            fields_dialog.set_ticked("resistance", True)
            return QtWidgets.QDialog.DialogCode.Accepted

        NameFieldsDialog.exec = choose
        try:
            self.assertTrue(dialog.choose_name_fields())
        finally:
            NameFieldsDialog.exec = original
        self.assertEqual(dialog.rows[0].stem, "PS_Al(111)_241111_340mK_00049_R5.5kOhm")
        self.assertEqual(dialog.btn_fields.text(), "Metadata fields...")


if __name__ == "__main__":
    unittest.main()
