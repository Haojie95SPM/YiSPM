# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Files given to the program from outside (user's wish): opened in its window.

* the files named when the program starts — *Open with ▸ YiSPM* or a double click on a file of a type associated with
  the program, ``python main.py file ...`` (:func:`paths_in_arguments`); on macOS the Finder hands them to the program
  as events instead (:class:`Application`);
* **one program for all** (:class:`FileServer`): a file opened with the program while it runs opens in the program
  running — the new copy started for it hands the file over and closes at once.  Several files opened together
  (Windows starts the program once for each) thus open in one window, without a welcome window each.  A copy started
  without files is a program of its own (several can run side by side);
* the files dropped on the main window (:meth:`.MainWindow.dropEvent`, :func:`dropped_paths`);
* :class:`IncomingFiles` — what arrives is kept until the program has started (the welcome window accepted) and is
  not busy (files loading, a question or a dialog open), then opened (:meth:`.MainWindow.open_from_outside`).

The copies of the program find each other by a local socket (a named pipe on Windows) whose name is the user's own
(:func:`server_name`); a lock file keeps two copies started together from both deciding to be the program running.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path

from PySide6 import QtCore, QtNetwork, QtWidgets

from .. import APP_NAME

PROTOCOL = 1               # the version of the message a copy hands over (the next copies may add to it)
CONNECT_WAIT_MS = 2000     # for the program running to take the connection
REPLY_WAIT_MS = 60000      # for it to answer (it may be busy loading a file for a while)
LOCK_WAIT_MS = 10000       # for another copy deciding at the same moment
MAX_MESSAGE = 4 * 2 ** 20  # bytes: a message longer than this is refused (never kept in memory without end)
RETRY_MS = 300             # files arrived while the program is busy: tried again after this


# --------------------------------------------------------------------------------------------- what is given
def paths_in_arguments(arguments: Iterable[str]) -> list[Path]:
    """The files and folders named in the command line ``arguments`` (``sys.argv``: the program's own name first,
    left out), in their order, each once: those that exist, made absolute.  Options (``-...``, e.g. macOS's
    ``-psn_...``) are left out; ``file://`` addresses (some Linux desktops) are read as the file they name."""
    found: list[Path] = []
    for argument in list(arguments)[1:]:
        argument = str(argument)
        if not argument or argument.startswith("-"):
            continue
        if argument.lower().startswith("file:"):
            argument = QtCore.QUrl(argument).toLocalFile()
            if not argument:
                continue
        path = Path(argument).expanduser()
        try:
            if path.exists():
                found.append(path.absolute())
        except (OSError, ValueError):  # (a name the system refuses)
            continue
    return list(dict.fromkeys(found))


def dropped_paths(mime: QtCore.QMimeData | None) -> list[Path]:
    """The files and folders of the computer that a drag carries (none: other data, e.g. text or a web address)."""
    if mime is None or not mime.hasUrls():
        return []
    found: list[Path] = []
    for url in mime.urls():
        if not url.isLocalFile():
            continue
        path = Path(url.toLocalFile())
        try:
            if path.exists():
                found.append(path)
        except (OSError, ValueError):
            continue
    return list(dict.fromkeys(found))


def accept_file_drag(event) -> bool:
    """Accept a drag (enter, move or drop event) that carries files of the computer, as a copy — never a move: the
    program that the files are dragged from must not delete them.  False: not such a drag (left to the widget)."""
    if not dropped_paths(event.mimeData()):
        return False
    actions = event.possibleActions()
    for action in (QtCore.Qt.DropAction.CopyAction, QtCore.Qt.DropAction.LinkAction):
        if actions & action:
            event.setDropAction(action)
            event.accept()
            return True
    return False


# ------------------------------------------------------------------------------------------------ macOS
class Application(QtWidgets.QApplication):
    """The application: on macOS the files opened with the program from the Finder come as events (also the one it
    was started for) — handed to :attr:`files_opened`, and kept until something is connected to it
    (:meth:`take_early_files`)."""

    files_opened = QtCore.Signal(list)

    def __init__(self, argv: list[str]):
        super().__init__(argv)
        self._early: list[Path] = []
        self._connected = False

    def take_early_files(self) -> list[Path]:
        """The files that came before :attr:`files_opened` was used; from now on they go there."""
        self._connected = True
        early, self._early = self._early, []
        return early

    def event(self, event) -> bool:  # noqa: D401 (Qt's name)
        if event.type() == QtCore.QEvent.Type.FileOpen:
            name = event.file() or event.url().toLocalFile()
            if name:
                if self._connected:
                    self.files_opened.emit([Path(name)])
                else:
                    self._early.append(Path(name))
            return True
        return super().event(event)


# ------------------------------------------------------------------------------------- one program for all
def server_name() -> str:
    """The name the program running listens on: the same for every copy of the user, another for each user of the
    computer (the user's name and home folder, as a digest: no characters a pipe or socket name refuses)."""
    try:
        user = getpass.getuser()
    except Exception:  # (no user name in the environment)
        user = ""
    digest = hashlib.sha1(f"{user}|{QtCore.QDir.homePath()}".encode("utf-8", "replace")).hexdigest()[:16]
    return f"{APP_NAME}-files-{digest}"


def _connect(name: str, wait_ms: int = CONNECT_WAIT_MS) -> QtNetwork.QLocalSocket | None:
    """A connection to the program running (None: none answers)."""
    socket = QtNetwork.QLocalSocket()
    socket.connectToServer(name)
    if socket.waitForConnected(wait_ms):
        return socket
    socket.abort()
    return None


def _allow_foreground() -> None:
    """Windows: let the program running come to the front for the files handed to it (Windows lets only the program
    the user started — this copy — do so; it passes that right on)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
    except (AttributeError, OSError):
        pass


def _send(socket: QtNetwork.QLocalSocket, paths: list[Path], reply_ms: int = REPLY_WAIT_MS) -> bool:
    """Hand ``paths`` over on ``socket``: True when the program running has taken them."""
    _allow_foreground()
    message = json.dumps({"protocol": PROTOCOL, "paths": [str(p) for p in paths]}, ensure_ascii=True)
    socket.write(message.encode("ascii") + b"\n")
    socket.flush()
    socket.waitForBytesWritten(min(reply_ms, 5000))
    reply = b""
    clock = QtCore.QElapsedTimer()
    clock.start()
    while b"\n" not in reply:
        left = reply_ms - clock.elapsed()
        if left <= 0:
            break
        if not socket.bytesAvailable() and not socket.waitForReadyRead(int(left)):
            if socket.state() != QtNetwork.QLocalSocket.LocalSocketState.ConnectedState or not socket.bytesAvailable():
                break
        reply += bytes(socket.readAll().data())
    socket.abort()
    return reply.split(b"\n", 1)[0].strip() == b"ok"


def _parse(line: bytes) -> list[Path] | None:
    """The files of a message (None: not a message of the program)."""
    try:
        message = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(message, dict) or not isinstance(message.get("paths"), list):
        return None
    return [Path(p) for p in message["paths"] if isinstance(p, str) and p]


class FileServer(QtCore.QObject):
    """One program for all (see the module): :meth:`start` hands the files of a new copy to the program running, or
    makes this copy the one the next copies hand theirs to (:meth:`deliver_to`)."""

    def __init__(self, parent: QtCore.QObject | None = None, name: str | None = None):
        super().__init__(parent)
        self.name = name or server_name()
        self._server = QtNetwork.QLocalServer(self)
        self._server.setSocketOptions(QtNetwork.QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept)
        self._buffers: dict[QtNetwork.QLocalSocket, bytearray] = {}
        self._receive = None
        # (files handed over before deliver_to: kept — the program takes connections from its start, while its main
        # window is still being made, and that processes events)
        self._early: list[Path] = []

    def deliver_to(self, receive) -> None:
        """The files handed over go to ``receive`` (a function of a list of paths) from now on — those that came
        before at once."""
        self._receive = receive
        early, self._early = self._early, []
        if early:
            receive(early)

    def start(self, paths: list[Path]) -> bool:
        """``paths`` (the files this copy was started for) handed to the program running: True — it opens them, this
        copy has nothing more to do.  False: this copy is the program (it listens for the next copies' files, unless
        another one already does) and opens ``paths`` itself."""
        lock = QtCore.QLockFile(str(Path(QtCore.QDir.tempPath()) / f"{self.name}.lock"))
        locked = lock.tryLock(LOCK_WAIT_MS)  # (not got: decided without it — never kept from starting)
        try:
            socket = _connect(self.name) if paths else None
            if socket is None:
                self._listen()
        finally:
            if locked:
                lock.unlock()
        return socket is not None and _send(socket, paths)

    def listening(self) -> bool:
        return self._server.isListening()

    def close(self) -> None:
        """No more files taken (the program closing: a file opened from now on starts a new copy)."""
        self._server.close()

    def _listen(self) -> bool:
        if self._server.listen(self.name):
            return True
        # (Linux, macOS: the name is a file, left behind by a copy that stopped without closing it — or the name of a
        # copy running, which keeps it)
        other = _connect(self.name, 500)
        if other is not None:
            other.abort()
            return False
        QtNetwork.QLocalServer.removeServer(self.name)
        return self._server.listen(self.name)

    def _accept(self) -> None:
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                break
            self._buffers[socket] = bytearray()
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(lambda s=socket: self._forget(s))
            self._read(socket)  # (what came already)

    def _forget(self, socket: QtNetwork.QLocalSocket) -> None:
        self._buffers.pop(socket, None)
        socket.deleteLater()

    def _read(self, socket: QtNetwork.QLocalSocket) -> None:
        buffer = self._buffers.get(socket)
        if buffer is None:
            return
        buffer += bytes(socket.readAll().data())
        if b"\n" not in buffer:
            if len(buffer) > MAX_MESSAGE:
                self._buffers.pop(socket, None)
                socket.abort()
            return
        del self._buffers[socket]
        paths = _parse(bytes(buffer).split(b"\n", 1)[0])
        socket.write(b"ok\n" if paths is not None else b"no\n")
        socket.flush()
        socket.disconnectFromServer()  # (once the answer is written)
        if paths:
            if self._receive is None:
                self._early.extend(paths)
            else:
                self._receive(paths)


# ------------------------------------------------------------------------------------------- to the window
class IncomingFiles(QtCore.QObject):
    """The files to open from outside (see the module): kept until :meth:`set_ready` (the program started), then
    handed to ``open_files`` — when nothing else is going on (no files loading, no question nor dialog open),
    else a moment later."""

    def __init__(self, open_files, parent: QtCore.QObject | None = None, ready: bool = True):
        super().__init__(parent)
        self._open = open_files
        self._pending: list[Path] = []
        self._ready = ready
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._deliver)

    def add(self, paths) -> None:
        self._pending.extend(Path(p) for p in paths)
        if self._ready and self._pending:
            self._timer.start(0)

    def set_ready(self) -> None:
        self._ready = True
        if self._pending:
            self._timer.start(0)

    def pending(self) -> list[Path]:
        return list(self._pending)

    @staticmethod
    def busy() -> bool:
        """Files loading (the wait cursor), a question, a dialog or a menu open."""
        app = QtWidgets.QApplication
        return (app.overrideCursor() is not None or app.activeModalWidget() is not None
                or app.activePopupWidget() is not None)

    def _deliver(self) -> None:
        if not self._pending:
            return
        if self.busy():
            self._timer.start(RETRY_MS)
            return
        paths, self._pending = list(dict.fromkeys(self._pending)), []
        self._open(paths)
