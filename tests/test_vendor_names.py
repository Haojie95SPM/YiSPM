# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Names of other software and companies (user's wish): only in Help ▸ Supported File Formats — the formats are named
by their kind of data elsewhere (file filters, the data browser, the windows' info)."""

from __future__ import annotations

import os
import re
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm import TRADEMARK_NOTICE  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.image_browser import file_type_choices, guess_format  # noqa: E402
from yispm.io import format_patterns, registered_readers  # noqa: E402

VENDORS = re.compile(r"wsxm|nanonis|createc|stmafm|nanotec|bruker|nanoscope|nanosurf|omicron|\brhk\b|\bjpk\b|asylum|"
                     r"park systems|\bscala\b|\bigor\b|anfatec|afm ?workshop|vernissage", re.IGNORECASE)


class VendorNameTests(unittest.TestCase):
    def test_formats_are_named_by_their_data(self):
        for reader in registered_readers():
            with self.subTest(reader=reader.__name__):
                self.assertIsNone(VENDORS.search(reader.name), reader.name)
                self.assertTrue(reader.vendor)                                  # (for Supported File Formats)
        for label, _patterns in format_patterns() + file_type_choices():
            name = label.split(" (")[0]                                         # (the file patterns: extensions)
            self.assertIsNone(VENDORS.search(name), label)
        for name in ("scan.sxm", "a.dat", "grid.3ds", "x.top", "s.sm4", "m.ibw", "p.par", "i.tiff", "f.jpk-force",
                     "s00.txt", "s00It_Matrix.dat", "c.csv", "map.zip", "i.wsf", "x--1_1.Z_flat"):
            self.assertIsNone(VENDORS.search(guess_format(name)), name)

    def test_supported_formats_window_names_them(self):
        main = main_module.MainWindow()
        try:
            dialog = main.show_formats()
            text = " ".join(label.text() for label in dialog.findChildren(QtWidgets.QLabel))
            for vendor in ("WSxM", "Nanonis", "Createc", "Park Systems", "Bruker", "Nanosurf", "Omicron SCALA",
                           "Omicron MATRIX", "Omicron (Vernissage)", "RHK", "JPK", "Asylum Research", "Anfatec",
                           "AFMWorkshop"):
                self.assertIn(vendor, text)
            self.assertIn(TRADEMARK_NOTICE, text)
            self.assertNotIn("Ignored", text)  # (user's wish: the file types ignored are no longer listed there)
            # one row per software (user's wish): every format of Nanosurf in its row, .ps-ppt in Park Systems' row
            table = next(label.text() for label in dialog.findChildren(QtWidgets.QLabel) if "<table" in label.text())
            rows: dict[str, str] = {}
            vendor = ""
            for row in table.split("<tr>")[2:]:  # (the software's cell spans the lines of its formats)
                if "rowspan" in row:
                    vendor = re.sub(r"<[^>]+>", "", row.split("</td>")[0]).strip()
                rows[vendor] = rows.get(vendor, "") + row
            for vendor, patterns in (("Nanosurf", ("*.nid", "*.ezd", "*.plt", "*.nhf")),
                                     ("Park Systems", ("*.tiff", "*.ps-ppt")),
                                     ("Asylum Research", ("*.ibw", "*.ardf"))):
                for pattern in patterns:
                    self.assertIn(pattern, rows[vendor], f"{pattern} in the {vendor} row")
            also = next(label.text() for label in dialog.findChildren(QtWidgets.QLabel)
                        if label.text().startswith("Also read"))
            for extension in (".ezd", ".plt", ".ps-ppt"):
                self.assertNotIn(extension, also)
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()


if __name__ == "__main__":
    unittest.main()
