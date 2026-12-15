# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The program's name and version, and what it writes with them: the window title, settings, palettes, data matrices,
copied windows, sessions, drawn settings and fit functions."""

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

import yispm  # noqa: E402
from yispm import APP_NAME, APP_TAGLINE, VERSION, __version__  # noqa: E402
from yispm.core import session  # noqa: E402
from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import app as app_module, clipboard, curve_style, custom_fit_dialog, export, image_style  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.palettes import PROGRAM_FORMAT, PROGRAM_HEADER, file_format, read_palette, write_palette  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.io.native import DataMatrixReader  # noqa: E402
from yispm.processing import custom_fit  # noqa: E402

SHIPPED = Path(__file__).resolve().parents[1] / "palettes"


def _dataset(name: str = "scan") -> ImageData:
    return ImageData(name=name, source_path=Path("scan"), source_format="test", x_size=1e-9, y_size=1e-9,
                     channels=[Channel(name="Z", unit="m", data=np.arange(4.0).reshape(2, 2))])


class ProgramNameTests(unittest.TestCase):
    def test_version(self):
        """Two numbers x.y and nothing else (user's wish: no stage such as "Beta")."""
        self.assertRegex(VERSION, r"^\d+\.\d+$")
        self.assertEqual(__version__, VERSION)
        self.assertFalse(hasattr(yispm, "RELEASE_STAGE"))

    def test_the_name(self):
        self.assertEqual(APP_NAME, "YiSPM")
        self.assertEqual(APP_TAGLINE, "A software for SPM data analysis and processing")
        main = main_module.MainWindow()
        try:
            self.assertEqual(main.windowTitle(), f"YiSPM {__version__} — {APP_TAGLINE}")
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
        self.assertEqual((main_module.SETTINGS_ORG, main_module.SETTINGS_APP), ("YiSPM", "YiSPM"))

    def test_the_logo(self):
        self.assertEqual(app_module.LOGO_FILE.name, "YiSPM-Logo.svg")
        self.assertIn("<title id=\"yispm-title\">YiSPM</title>", app_module.LOGO_FILE.read_text(encoding="utf-8"))
        self.assertFalse(app_module.app_icon().isNull())

    def test_palettes_and_data_matrices(self):
        self.assertEqual(PROGRAM_HEADER, "YiSPM palette file")
        written = write_palette(Path(tempfile.mkdtemp()) / "Mine.lut", read_palette(SHIPPED / "Blue-White-Red.lut"))
        self.assertTrue(written.read_text(encoding="utf-8").startswith("YiSPM palette file"))
        self.assertEqual(file_format(written), PROGRAM_FORMAT)
        # The palettes folder: all the program's own palettes, with its name.
        own = [path for path in SHIPPED.glob("*.lut") if file_format(path) == PROGRAM_FORMAT]
        self.assertTrue(own)
        for path in own:
            self.assertTrue(path.read_text(encoding="utf-8").startswith("YiSPM palette file"), path.name)
        self.assertEqual(export.MATRIX_SIGNATURE, "YiSPM data matrix")
        head = b"# YiSPM data matrix\n# Channel: Z\n1\t2\n"
        self.assertEqual(DataMatrixReader.sniff(Path("m.txt"), head), 100)

    def test_copied_windows(self):
        self.assertEqual(clipboard.WINDOW_MIME, "application/x-yispm-window")
        payload = clipboard.window_payload(_dataset("copied"), {"tab": 1})
        self.assertTrue(payload.startswith(b"YISPM-WINDOW\x00"))
        pasted, state = clipboard.read_window_payload(payload)
        self.assertEqual((pasted.name, state), ("copied", {"tab": 1}))
        with self.assertRaises(ValueError):
            clipboard.read_window_payload(b"OTHER-WINDOW\x00" + payload[13:])
        mime = QtCore.QMimeData()
        mime.setData(clipboard.WINDOW_MIME, payload)
        self.assertTrue(clipboard.has_window(mime))

    def test_sessions_and_saved_windows(self):
        self.assertEqual((session.SESSION_EXTENSION, session.DATA_EXTENSION), (".yisession", ".yidata"))
        folder = Path(tempfile.mkdtemp())
        saved = session.save_session(folder / "work", session.Session([session.SessionWindow(_dataset())]))
        self.assertEqual(saved.name, "work.yisession")
        self.assertEqual([p.suffix for p in (folder / "work_files").iterdir() if p.suffix != ".json"], [".yidata"])
        self.assertEqual(session._read_index(saved)["program"], "YiSPM")
        loaded, errors = session.load_session(saved)
        self.assertEqual(([w.dataset.name for w in loaded.windows], errors), (["scan"], []))
        window = next((folder / "work_files").glob("*.yidata"))
        self.assertEqual(load_file(window)[0].name, "scan")                # File ▸ Open
        main = main_module.MainWindow()
        try:
            self.assertTrue(main.is_session_file(saved))
            self.assertIn("*.yisession", main.SESSION_FILTERS[0])
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()

    def test_drawn_settings_and_fit_functions(self):
        self.assertEqual(curve_style.STYLE_FILTER, "Curve drawn settings (*.yistyle)")
        self.assertEqual(image_style.STYLE_FILTER, "Image drawn settings (*.yiimagestyle)")
        self.assertEqual(custom_fit.FILE_EXTENSION, ".yifit")
        self.assertEqual(custom_fit_dialog.FILE_FILTER, "Fit functions (*.yifit)")


if __name__ == "__main__":
    unittest.main()
