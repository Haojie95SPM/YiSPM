# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the data browser's folder model (folders read in the background, one thread each)."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from yispm.gui import folder_model  # noqa: E402
from yispm.gui.folder_model import FolderModel  # noqa: E402


def wait(condition, seconds: float = 5.0) -> bool:
    deadline = time.perf_counter() + seconds
    while time.perf_counter() < deadline:
        APP.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def hide(path: Path) -> None:
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), folder_model.FILE_ATTRIBUTE_HIDDEN)
    else:
        path.rename(path.with_name("." + path.name))


class FolderModelTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        for name in ("img10", "img2", "Beta", "alpha", "secret", "deep/a/b"):
            (self.dir / name).mkdir(parents=True)
        (self.dir / "file.txt").write_text("not a folder")
        hide(self.dir / "secret")
        self.model = FolderModel()
        self.loaded = []
        self.model.directoryLoaded.connect(self.loaded.append)

    def tearDown(self):
        self.model.deleteLater()
        shutil.rmtree(self.dir, ignore_errors=True)

    def names(self, index) -> list[str]:
        return [self.model.fileName(self.model.index(k, 0, index)) for k in range(self.model.rowCount(index))]

    def test_folders_in_natural_order_without_hidden_ones_or_files(self):
        index = self.model.index(str(self.dir))
        self.assertEqual(Path(self.model.filePath(index)), self.dir)
        self.assertTrue(self.model.canFetchMore(index) or self.names(index) is not None)
        self.model.fetchMore(index)
        self.assertTrue(wait(lambda: Path(self.dir).as_posix() in [Path(p).as_posix() for p in self.loaded]))
        self.assertEqual(self.names(index), ["alpha", "Beta", "deep", "img2", "img10"])
        child = self.model.index(3, 0, index)
        # (by path: the folder's row changes as its own parent folder is listed, e.g. the many folders of Temp)
        self.assertEqual(Path(self.model.filePath(self.model.parent(child))), self.dir)
        self.assertEqual(Path(self.model.filePath(child)), self.dir / "img2")
        self.assertIsNone(self.model.parent())                           # QObject.parent(): none

    def test_a_folder_asked_for_by_its_path(self):
        deep = self.model.index(str(self.dir / "deep" / "a" / "b"))      # its path at once, as QFileSystemModel
        self.assertEqual(Path(self.model.filePath(deep)), self.dir / "deep" / "a" / "b")
        top = self.model.index(str(self.dir))
        self.assertTrue(wait(lambda: self.model.rowCount(top) == 5))     # the other folders come
        hidden = self.model.index(str(self.dir / "secret"))              # hidden, but asked for: shown
        self.assertEqual(self.model.fileName(hidden), "secret")
        self.assertTrue(wait(lambda: self.model.rowCount(top) == 6))
        root = QtCore.QModelIndex()
        drives = [self.model.filePath(self.model.index(k, 0, root)) for k in range(self.model.rowCount(root))]
        self.assertIn(Path(self.dir.anchor).as_posix(), drives)

    def test_f5_reads_the_folders_again(self):
        top = self.model.index(str(self.dir))
        self.model.fetchMore(top)
        self.assertTrue(wait(lambda: self.model.rowCount(top) == 5))
        (self.dir / "new").mkdir()
        shutil.rmtree(self.dir / "alpha")
        self.model.refresh()
        self.assertTrue(wait(lambda: "new" in self.names(top) and "alpha" not in self.names(top)))
        self.assertEqual(self.names(top), ["Beta", "deep", "img2", "img10", "new"])

    def test_a_folder_that_hangs_does_not_hold_the_others(self):
        """An unreachable network drive held Qt's model (one thread for every folder) for minutes."""
        release = threading.Event()
        original = folder_model.list_folders

        def slow(path):
            if Path(path).name == "img10":
                release.wait(10)                                         # e.g. a network timeout
            return original(path)

        folder_model.list_folders = slow
        try:
            top = self.model.index(str(self.dir))
            self.model.fetchMore(self.model.index(str(self.dir / "img10")))  # hangs...
            self.model.fetchMore(top)
            self.assertTrue(wait(lambda: self.model.rowCount(top) == 5, 3))  # ...the others come meanwhile
            alpha = self.model.index(str(self.dir / "alpha"))
            self.model.fetchMore(alpha)
            self.assertTrue(wait(lambda: not self.model.hasChildren(alpha), 3))  # empty: no arrow
            self.assertTrue(self.model.hasChildren(self.model.index(str(self.dir / "img10"))))  # still reading
        finally:
            release.set()
            folder_model.list_folders = original

    @unittest.skipUnless(sys.platform == "win32", "drive letters")
    def test_drives_listed_without_reading_them(self):
        roots = dict(folder_model.drives())
        self.assertIn(Path(os.environ.get("SystemDrive", "C:") + "/").as_posix(), roots)


if __name__ == "__main__":
    unittest.main()
