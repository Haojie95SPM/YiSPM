# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the files given to the program from outside (:mod:`yispm.gui.launch`): the command line (Open with ▸
YiSPM), files dropped on the main window, one program for all (a new copy hands its files to the one running), and
the files kept until the program has started."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtNetwork, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import launch  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# A second copy of the program, as far as the hand-over: its files given to the one running (HANDED) or kept
COPY = (
    "import sys, pathlib; sys.path.insert(0, sys.argv[1]);"
    "from PySide6 import QtCore; app = QtCore.QCoreApplication([]);"
    "from yispm.gui import launch;"
    "server = launch.FileServer(app, name=sys.argv[2]);"
    "handed = server.start([pathlib.Path(p) for p in sys.argv[3:]]);"
    "print('HANDED' if handed else 'KEPT', server.listening())"
)


def not_busy(test: unittest.TestCase) -> None:
    """The files from outside open only when the program is not busy: a window, cursor or menu that an earlier test
    left behind would keep them waiting — said plainly rather than as a time-out."""
    app = QtWidgets.QApplication
    modal = app.activeModalWidget()
    test.assertFalse(launch.IncomingFiles.busy(), "an earlier test left the program busy: "
                     f"wait cursor {app.overrideCursor() is not None}, "
                     f"modal window {None if modal is None else modal.windowTitle()!r}, "
                     f"menu {app.activePopupWidget() is not None}")


def wait_for(condition, seconds: float = 30.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        APP.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 50)
        if condition():
            return True
    return condition()


class ArgumentTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.a, self.b = self.dir / "a scan.sxm", self.dir / "b.dat"
        self.a.write_bytes(b"a")
        self.b.write_bytes(b"b")

    def test_files_and_folders_named(self):
        url = QtCore.QUrl.fromLocalFile(str(self.b)).toString()
        found = launch.paths_in_arguments(["YiSPM", str(self.a), "-psn_0_42", str(self.dir / "missing.sxm"),
                                           str(self.a), url, str(self.dir)])
        self.assertEqual(found, [self.a, self.b, self.dir])  # (in order, once; options and missing files left out)

    def test_relative_names_made_absolute(self):
        here = os.getcwd()
        os.chdir(self.dir)
        try:
            found = launch.paths_in_arguments(["YiSPM", "b.dat"])
            self.assertTrue(all(path.is_absolute() for path in found))
            # (the same file: on macOS the temporary folder /var/... is a link to /private/var/..., the name the
            # current folder is given by the system)
            self.assertEqual([path.resolve() for path in found], [self.b.resolve()])
        finally:
            os.chdir(here)

    def test_program_name_alone(self):
        self.assertEqual(launch.paths_in_arguments(["main.py"]), [])


class DragTests(unittest.TestCase):
    def setUp(self):
        self.file = Path(tempfile.mkdtemp()) / "scan.sxm"
        self.file.write_bytes(b"x")

    def event(self, mime, actions=QtCore.Qt.DropAction.CopyAction):
        return QtGui.QDragEnterEvent(QtCore.QPoint(5, 5), actions, mime, QtCore.Qt.MouseButton.LeftButton,
                                     QtCore.Qt.KeyboardModifier.NoModifier)

    def test_files_taken_as_a_copy_never_a_move(self):
        mime = QtCore.QMimeData()
        mime.setUrls([QtCore.QUrl.fromLocalFile(str(self.file))])
        event = self.event(mime, QtCore.Qt.DropAction.MoveAction | QtCore.Qt.DropAction.CopyAction)
        self.assertTrue(launch.accept_file_drag(event))
        self.assertEqual(event.dropAction(), QtCore.Qt.DropAction.CopyAction)  # (the files' program must not delete them)

    def test_other_drags_left_alone(self):
        text = QtCore.QMimeData()
        text.setText("some text")
        web = QtCore.QMimeData()
        web.setUrls([QtCore.QUrl("https://example.org/scan.sxm")])
        for mime in (text, web):
            with self.subTest(mime=mime.formats()):
                self.assertEqual(launch.dropped_paths(mime), [])
                self.assertFalse(launch.accept_file_drag(self.event(mime)))


class HandOverTests(unittest.TestCase):
    """Two copies of the program: the second hands its files to the first (separate processes, as in use)."""

    def setUp(self):
        # (a short name: on macOS and Linux the server is a socket file in the temporary folder, whose whole path may
        # not be longer than 104 bytes — /var/folders/…/T/ on macOS takes half of it)
        self.name = f"YiSPM-t{os.getpid()}-{hashlib.sha1(self.id().encode('utf-8')).hexdigest()[:8]}"
        self.server = launch.FileServer(APP, name=self.name)
        self.addCleanup(self.server.close)
        self.received: list[Path] = []
        self.server.deliver_to(self.received.extend)
        self.dir = Path(tempfile.mkdtemp())

    def copy(self, *paths: Path) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, "-c", COPY, str(ROOT), self.name, *map(str, paths)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def finish(self, process: subprocess.Popen) -> str:
        self.assertTrue(wait_for(lambda: process.poll() is not None, 60), "the copy did not end")
        out, err = process.communicate(timeout=10)
        return out.strip() or err.strip()

    def test_program_name_short_enough_for_a_socket(self):
        socket = Path(QtCore.QDir.tempPath()) / launch.server_name()  # (macOS, Linux: the server's socket file)
        self.assertLess(len(str(socket).encode("utf-8")), 104)

    def test_second_copy_hands_its_files_over(self):
        self.assertFalse(self.server.start([]))  # (the first copy: nobody to hand to — it listens)
        self.assertTrue(self.server.listening())
        files = [self.dir / "one.sxm", self.dir / "two.dat"]
        self.assertEqual(self.finish(self.copy(*files)), "HANDED False")
        self.assertTrue(wait_for(lambda: len(self.received) == 2, 10))
        self.assertEqual(self.received, files)

    def test_copies_started_together(self):
        self.server.start([])
        files = [self.dir / f"f{k}.dat" for k in range(4)]
        copies = [self.copy(f) for f in files]
        self.assertEqual([self.finish(c).split()[0] for c in copies], ["HANDED"] * 4)
        self.assertTrue(wait_for(lambda: len(self.received) == 4, 10))
        self.assertEqual(sorted(self.received), sorted(files))

    def test_files_handed_over_before_the_window_is_made(self):
        """The program takes connections from its start; files that come before its main window is made are kept."""
        server = launch.FileServer(APP, name=self.name + "-early")
        self.addCleanup(server.close)
        server.start([])
        process = subprocess.Popen([sys.executable, "-c", COPY, str(ROOT), server.name, str(self.dir / "early.sxm")],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertTrue(wait_for(lambda: process.poll() is not None, 60))
        self.assertEqual(process.communicate(timeout=10)[0].split()[0], "HANDED")
        received = []
        server.deliver_to(received.extend)
        self.assertEqual(received, [self.dir / "early.sxm"])

    def test_nobody_running(self):
        self.assertEqual(self.finish(self.copy(self.dir / "one.sxm")), "KEPT True")  # (it opens them and listens)

    def test_message_not_of_the_program(self):
        self.server.start([])
        socket = QtNetwork.QLocalSocket()
        socket.connectToServer(self.name)
        self.assertTrue(socket.waitForConnected(2000))
        socket.write(b"[1, 2, 3]\n")
        socket.flush()
        self.assertTrue(wait_for(lambda: socket.bytesAvailable() > 0, 5))
        self.assertEqual(bytes(socket.readAll().data()), b"no\n")
        self.assertEqual(self.received, [])


class IncomingTests(unittest.TestCase):
    def setUp(self):
        not_busy(self)

    def test_kept_until_ready_then_opened_once(self):
        opened = []
        incoming = launch.IncomingFiles(opened.append, ready=False)
        incoming.add([Path("a.sxm"), Path("b.sxm"), Path("a.sxm")])
        wait_for(lambda: False, 0.2)
        self.assertEqual(opened, [])  # (the welcome window not accepted yet)
        incoming.set_ready()
        self.assertTrue(wait_for(lambda: bool(opened), 5))
        self.assertEqual(opened, [[Path("a.sxm"), Path("b.sxm")]])

    def test_waits_while_files_load(self):
        opened = []
        incoming = launch.IncomingFiles(opened.append)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)  # (as open_paths while loading)
        try:
            incoming.add([Path("a.sxm")])
            wait_for(lambda: False, 0.5)
            self.assertEqual(opened, [])
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.assertTrue(wait_for(lambda: bool(opened), 5))


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        not_busy(self)
        self.main = main_module.MainWindow(open_browser=False)
        self.addCleanup(self.main.deleteLater)
        self.addCleanup(self.main.close)
        self.main.show()
        self.dir = Path(tempfile.mkdtemp())
        self.file = self.dir / "scan.sxm"
        self.file.write_bytes(b"x")

    def drop(self, *paths: Path) -> bool:
        mime = QtCore.QMimeData()
        mime.setUrls([QtCore.QUrl.fromLocalFile(str(p)) for p in paths])
        handle = self.main.windowHandle()
        point = QtCore.QPoint(self.main.width() // 2, self.main.height() // 2)
        events = [QtGui.QDragEnterEvent(point, QtCore.Qt.DropAction.CopyAction, mime, QtCore.Qt.MouseButton.LeftButton,
                                        QtCore.Qt.KeyboardModifier.NoModifier),
                  QtGui.QDropEvent(QtCore.QPointF(point), QtCore.Qt.DropAction.CopyAction, mime,
                                   QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier)]
        for event in events:
            QtWidgets.QApplication.sendEvent(handle, event)
        return all(event.isAccepted() for event in events)

    def test_files_dropped_kept_until_the_program_starts(self):
        with mock.patch.object(self.main, "open_paths") as open_paths:
            self.assertTrue(self.drop(self.file))
            wait_for(lambda: False, 0.3)
            open_paths.assert_not_called()  # (MainWindow(open_browser=False): the welcome window not accepted yet)
            self.main.incoming.set_ready()
            self.assertTrue(wait_for(lambda: open_paths.called, 5))
            open_paths.assert_called_once_with([self.file])

    def test_folder_dropped_shown_in_the_browser(self):
        self.main.incoming.set_ready()
        with mock.patch.object(self.main, "show_folder") as show_folder, \
                mock.patch.object(self.main, "open_paths") as open_paths:
            self.assertTrue(self.drop(self.dir))
            self.assertTrue(wait_for(lambda: show_folder.called, 5))
            show_folder.assert_called_once_with(self.dir)
            open_paths.assert_not_called()

    def test_server_closed_with_the_program(self):
        server = launch.FileServer(APP, name=f"YiSPM-test-close-{os.getpid()}")
        server.start([])
        self.main.file_server = server
        self.assertTrue(server.listening())
        self.main.close()
        self.assertFalse(server.listening())  # (a file opened from now on starts a new copy)


class StartUpTests(unittest.TestCase):
    def test_python_version_checked_before_the_program(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertLess(source.index("MINIMUM_PYTHON"), source.index("from yispm"))

    def test_hand_over_before_the_programs_modules(self):
        """A copy that hands its files over ends at once: app.run loads the main window only after."""
        source = (ROOT / "yispm" / "gui" / "app.py").read_text(encoding="utf-8")
        self.assertLess(source.index("server.start(files)"), source.index("from .main_window import"))


if __name__ == "__main__":
    unittest.main()
