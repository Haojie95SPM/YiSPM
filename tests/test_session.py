# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sessions (File ▸ Session ▸ Save / Load): files on disk and the restored windows."""

from __future__ import annotations

import json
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
from yispm.io import detect_reader, load_file  # noqa: E402
from yispm.io.createc import read_vert_line  # noqa: E402

from . import synthetic_files as sf  # noqa: E402
from .test_serialize import assert_same  # noqa: E402


def tearDownModule():
    from yispm.gui import clipboard

    clipboard.release_clipboard()


class SessionFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.image = load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0]
        self.spectrum = load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0]
        self.line = read_vert_line(sf.write_createc_line(self.dir, n=3))

    def tearDown(self):
        self.tmp.cleanup()

    def windows(self):
        return [session.SessionWindow(self.image, {"channel": 1, "colormap": "viridis", "plane": True},
                                      geometry=(10, 20, 400, 300)),
                session.SessionWindow(self.spectrum, {"tab": 1}, minimized=True),
                session.SessionWindow(self.line, {"position": 2}, maximized=True)]

    def test_round_trip(self):
        path = session.save_session(self.dir / "out" / "My session", session.Session(
            self.windows(), active=2, comment="test", preview_jpeg=b"\xff\xd8 picture"))
        self.assertEqual(path, self.dir / "out" / "My session.yisession")  # extension added
        loaded, errors = session.load_session(path)
        self.assertEqual(errors, [])
        self.assertEqual(len(loaded.windows), 3)
        for original, back in zip(self.windows(), loaded.windows):
            assert_same(self, original.dataset, back.dataset, original.dataset.name)
            self.assertEqual(back.state, original.state)
            self.assertEqual(back.geometry, original.geometry)
            self.assertEqual((back.minimized, back.maximized), (original.minimized, original.maximized))
        self.assertEqual((loaded.active, loaded.comment, loaded.preview_jpeg), (2, "test", b"\xff\xd8 picture"))

    def test_files_on_disk(self):
        path = session.save_session(self.dir / "S.yisession", session.Session(self.windows()))
        folder = self.dir / "S_files"
        self.assertEqual(session.files_folder(path), folder)
        index = json.loads(path.read_text(encoding="utf-8"))  # the session file is readable text
        self.assertEqual(index["files_folder"], "S_files")
        self.assertEqual([w["title"] for w in index["windows"]], ["scan.sxm", "spec.dat", self.line.name])
        for entry in index["windows"]:
            self.assertTrue((folder / entry["file"]).is_file())
            metadata = json.loads((folder / entry["metadata_file"]).read_text(encoding="utf-8"))
            self.assertIn("file_header", metadata)
            self.assertIn("display_and_processing", metadata)
        metadata = json.loads((folder / index["windows"][0]["metadata_file"]).read_text(encoding="utf-8"))
        self.assertEqual(set(metadata["file_header"]), {str(k) for k in self.image.metadata})  # all of it
        self.assertTrue(metadata["display_and_processing"]["plane"])

    def test_saved_window_opens_alone(self):
        session.save_session(self.dir / "S", session.Session(self.windows()[:1]))
        data_file = next((self.dir / "S_files").glob("*" + session.DATA_EXTENSION))
        self.assertEqual(detect_reader(data_file).name, "Saved data window")
        assert_same(self, self.image, load_file(data_file)[0])

    def test_saving_again_replaces_the_old_files(self):
        path = self.dir / "S.yisession"
        session.save_session(path, session.Session(self.windows()))
        other = self.dir / "S_files" / "notes.txt"  # not written by the program: kept
        other.write_text("mine")
        session.save_session(path, session.Session(self.windows()[:1]))
        names = sorted(p.name for p in (self.dir / "S_files").iterdir())
        self.assertEqual(names, sorted(["01 scan.sxm.yidata", "01 scan.sxm.json", "notes.txt"]))
        self.assertEqual(len(session.load_session(path)[0].windows), 1)

    def test_damaged_window_is_reported_not_fatal(self):
        path = session.save_session(self.dir / "S", session.Session(self.windows()))
        (self.dir / "S_files" / "02 spec.dat.yidata").write_bytes(b"damaged")
        loaded, errors = session.load_session(path)
        self.assertEqual([w.dataset.name for w in loaded.windows], ["scan.sxm", self.line.name])
        self.assertEqual(len(errors), 1)
        self.assertIn("spec.dat", errors[0])

    def test_refuses_other_files(self):
        other = self.dir / "other.yisession"
        other.write_text("[General]\nnot ours")
        with self.assertRaises(ValueError):
            session.load_session(other)


class SessionMenuTests(unittest.TestCase):
    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main.close()
        self.main.deleteLater()
        self.tmp.cleanup()

    def flush(self):
        APP.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)  # closed windows

    def open_windows(self):
        main = self.main
        image = main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0], {"plane": True})
        spectrum = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        line = main.add_data_window(read_vert_line(sf.write_createc_line(self.dir, n=3)))
        APP.processEvents()
        image.setGeometry(10, 20, 420, 360)
        spectrum.setGeometry(450, 20, 400, 300)
        widget = image.widget()
        widget.combo_channel.setCurrentIndex(1)
        widget.set_colormap("viridis")
        widget.plot.colorbar.setLevels((3.0, 9.0))
        line.widget().set_colormap("magma")
        main.mdi.setActiveSubWindow(spectrum)
        APP.processEvents()
        return image, spectrum, line

    def test_menu(self):
        menus = {m.title(): m for m in self.main.menuBar().findChildren(QtWidgets.QMenu)}
        self.assertIs(menus["Session"].parent(), menus["&File"])
        self.assertEqual([a.text() for a in menus["Session"].actions()], ["Load...", "Save..."])

    def test_save_close_and_load(self):
        main = self.main
        image, spectrum, line = self.open_windows()
        before = [(w.windowTitle(), w.geometry().getRect()) for w in main.data_windows()]
        states = [w.widget().view_state() for w in main.data_windows()]
        path = main.save_session_to(self.dir / "work.yisession")
        self.assertTrue(path.is_file())
        self.assertTrue(session.load_session(path)[0].preview_jpeg.startswith(b"\xff\xd8"))  # a JPEG

        self.assertEqual(main.load_session_from(path, close_open=True), 3)
        self.flush()
        windows = main.data_windows()
        # (the window of curves: in its place, at the size every window of curves opens at — user's wish)
        curves = main._opening_size(windows[1], windows[1].widget()).toTuple()
        before[1] = (before[1][0], (450, 20, *curves))
        self.assertEqual([(w.windowTitle(), w.geometry().getRect()) for w in windows], before)
        self.assertIs(main.mdi.currentSubWindow(), windows[1])  # the active window again
        restored = windows[0].widget()
        self.assertEqual(restored.combo_channel.currentIndex(), 1)
        self.assertEqual(restored.colormap_name, "viridis")
        self.assertEqual(restored.history, ["plane"])
        np.testing.assert_allclose(restored.plot.colorbar.levels(), (3.0, 9.0))
        self.assertEqual(windows[2].widget().colormap_name, "magma")
        for state, window in zip(states, windows):
            new = window.widget().view_state()
            for key, value in state.items():
                if "range" not in key and key != "map":  # zoom: compared with a tolerance below
                    self.assertEqual(new[key], value, f"{window.windowTitle()}: {key}")
        np.testing.assert_allclose(restored.plot.view_state()["levels"], states[0]["map"]["levels"])

    def test_load_keeps_open_windows_when_asked(self):
        main = self.main
        self.open_windows()
        path = main.save_session_to(self.dir / "work")
        self.assertEqual(main.load_session_from(path, close_open=False), 3)
        self.flush()
        self.assertEqual(len(main.data_windows()), 6)

    def test_file_open_accepts_sessions_and_saved_windows(self):
        main = self.main
        self.open_windows()
        path = main.save_session_to(self.dir / "work")
        main.close_data_windows()
        self.flush()
        main.open_paths([path])                       # File ▸ Open of a session (nothing open: no question)
        self.flush()
        self.assertEqual(len(main.data_windows()), 3)
        main.open_paths([next((self.dir / "work_files").glob("01 *.yidata"))])  # one saved window
        self.flush()
        window = main.active_data_window()
        self.assertEqual(window.dataset.name, "scan.sxm")
        self.assertEqual(window.history, ["plane"])
        self.assertEqual(window.colormap_name, "viridis")


if __name__ == "__main__":
    unittest.main()
