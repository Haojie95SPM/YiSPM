# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The folders of the data browser's tree: drives, then folders, read lazily in the background.

Qt's ``QFileSystemModel`` reads every folder in one thread, one after the other, and it touches every
drive when it lists them: on Windows a mapped network drive that cannot be reached (e.g. the
university's share, at home) holds that thread for the network timeout — 20 s to minutes — and no
folder appears meanwhile but those of the start folder's path.  :class:`FolderModel` lists the drives
from their letters and types only (nothing is read on them), and reads each folder in a thread of its
own: an unreachable drive only delays itself, when it is opened.

The interface used by the browser is that of ``QFileSystemModel``: :meth:`FolderModel.index` with a
path, :meth:`FolderModel.filePath`, the ``directoryLoaded`` signal; :meth:`FolderModel.refresh` reads
the folders shown again (F5).  Hidden folders are not listed (a hidden folder asked for by its path,
e.g. AppData, is shown on that path).
"""

from __future__ import annotations

import os
import re
import string
import sys
import threading
from pathlib import Path, PurePath

from PySide6 import QtCore, QtGui, QtWidgets

from . import portable

WINDOWS = sys.platform == "win32"
FILE_ATTRIBUTE_HIDDEN = 0x2
DRIVE_REMOVABLE, DRIVE_FIXED, DRIVE_REMOTE, DRIVE_CDROM = 2, 3, 4, 5
UNLISTED, LISTING, LISTED = range(3)


def _key(name: str) -> str:
    """Names compared as the file system does (Windows: whatever the case)."""
    return name.casefold() if WINDOWS else name


def _sort_key(name: str) -> list:
    """Natural order, whatever the case: "Image2" before "Image10" (as Explorer and Qt's model)."""
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", name)]


def list_folders(path: str) -> list[str]:
    """The folders in ``path`` (not hidden), in natural order.  Raises OSError."""
    names = []
    with os.scandir(path) as entries:
        for entry in entries:
            try:
                if not entry.is_dir():
                    continue
                if WINDOWS:
                    if entry.stat(follow_symlinks=False).st_file_attributes & FILE_ATTRIBUTE_HIDDEN:
                        continue
                elif entry.name.startswith("."):
                    continue
            except OSError:
                continue
            names.append(entry.name)
    return sorted(names, key=_sort_key)


def places(platform: str | None = None, home: str | None = None, user: str | None = None,
           mounts: dict[str, str] | None = None) -> list[tuple[str, str, str]]:
    """(path, name, kind) of the folders the tree lists besides "/" on macOS and Linux (user's wish: the program runs
    there too), as their file managers do: the home folder first ("name (~)"), then the drives mounted — USB sticks,
    disks, network shares: /Volumes/* on macOS; /media/<user>/*, /run/media/<user>/*, /mnt/* and the desktop's
    network places (/run/user/<id>/gvfs/*) on Linux.  Only the names in those folders are read, not the drives (one
    that cannot be reached does not hold the tree); links are left out (/Volumes/Macintosh HD is "/").  ``mounts``:
    {folder: kind} to look in, for tests (default: the system's)."""
    platform = platform or portable.system()
    if platform == "win32":
        return []
    home = home if home is not None else str(Path.home())
    found = [(home.replace("\\", "/"), f"{PurePath(home).name or home} (~)", "home")] if home else []
    if mounts is None:
        user = user if user is not None else (os.environ.get("USER") or os.environ.get("LOGNAME") or "")
        if platform == "darwin":
            mounts = {"/Volumes": "drive"}
        else:
            mounts = {f"/media/{user}": "removable", f"/run/media/{user}": "removable", "/mnt": "drive"}
            if hasattr(os, "getuid"):
                mounts[f"/run/user/{os.getuid()}/gvfs"] = "network"
    for folder, kind in mounts.items():
        try:
            with os.scandir(folder) as entries:
                names = sorted((entry.name for entry in entries
                                if not entry.name.startswith(".") and entry.is_dir(follow_symlinks=False)),
                               key=_sort_key)
        except OSError:
            continue
        found.extend((f"{folder.rstrip('/')}/{name}", name, kind) for name in names)
    return found


def drives() -> list[tuple[str, int]]:
    """(root, drive type) of the drives, e.g. ("C:/", DRIVE_FIXED): from the drive letters and types only,
    nothing is read on the drives (Windows; elsewhere the root "/", the other places: :func:`places`)."""
    if not WINDOWS:
        return [("/", DRIVE_FIXED)]
    import ctypes
    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    return [(f"{letter}:/", kernel32.GetDriveTypeW(f"{letter}:\\"))
            for k, letter in enumerate(string.ascii_uppercase) if mask & (1 << k)]


def network_drive_name(root: str) -> str:
    """"commonshare (\\\\fileservices.ad.jyu.fi)" for a mapped drive (from the local connection list:
    no network access), "" if unknown."""
    if not WINDOWS:
        return ""
    import ctypes
    from ctypes import wintypes
    buffer = ctypes.create_unicode_buffer(1024)
    size = wintypes.DWORD(len(buffer))
    try:
        if ctypes.windll.mpr.WNetGetConnectionW(root[:2], buffer, ctypes.byref(size)) != 0:
            return ""
    except OSError:
        return ""
    server, _, share = buffer.value.lstrip("\\").partition("\\")
    return f"{share} (\\\\{server})" if share else buffer.value


def volume_label(root: str) -> str:
    """The volume name of a local drive ("Windows-SSD"), "" if none (Windows)."""
    if not WINDOWS:
        return ""
    import ctypes
    name = ctypes.create_unicode_buffer(261)
    if ctypes.windll.kernel32.GetVolumeInformationW(root.replace("/", "\\"), name, 261, None, None, None, None, 0):
        return name.value
    return ""


class _Node:
    __slots__ = ("path", "name", "label", "parent", "children", "row", "state", "pinned", "kind")

    def __init__(self, path: str, name: str, parent: _Node | None, kind: str = "folder"):
        self.path, self.name, self.label = path, name, name
        self.parent = parent
        self.children: list[_Node] = []
        self.row = 0
        self.state = UNLISTED
        self.pinned = False  # asked for by its path (kept even if its folder does not list it: hidden)
        self.kind = kind     # "folder", "drive", "network", "removable", "cdrom"


class _Results(QtCore.QObject):
    """Results of the reading threads, delivered in the GUI thread."""
    listed = QtCore.Signal(object)    # (node, names or None, existing pinned names)
    labelled = QtCore.Signal(object)  # (node, label)


class FolderModel(QtCore.QAbstractItemModel):
    """Drives and folders, read in the background (see the module)."""

    directoryLoaded = QtCore.Signal(str)  # a folder was read: its path ("C:/Users")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._root = _Node("", "", None)
        self._root.state = LISTED
        self._removed: list[_Node] = []
        self._results = _Results(self)
        self._results.listed.connect(self._on_listed)
        self._results.labelled.connect(self._on_labelled)
        provider = QtWidgets.QFileIconProvider()  # icons of the kinds only: no call per folder
        kinds = QtGui.QAbstractFileIconProvider.IconType
        self._icons = {"folder": provider.icon(kinds.Folder), "drive": provider.icon(kinds.Drive),
                       "removable": provider.icon(kinds.Drive), "cdrom": provider.icon(kinds.Drive),
                       "network": provider.icon(kinds.Network)}
        if not WINDOWS:  # macOS, Linux: the home folder and the drives mounted, before "/" (:func:`places`)
            self._icons["home"] = QtWidgets.QApplication.style().standardIcon(
                QtWidgets.QStyle.StandardPixmap.SP_DirHomeIcon)
            for path, name, kind in places():
                node = _Node(path, name, self._root, kind)
                node.row = len(self._root.children)
                self._root.children.append(node)
        kind_of = {DRIVE_REMOTE: "network", DRIVE_REMOVABLE: "removable", DRIVE_CDROM: "cdrom"}
        for root, drive_type in drives():
            node = _Node(root, root.rstrip("/") or root, self._root, kind_of.get(drive_type, "drive"))
            node.row = len(self._root.children)
            self._root.children.append(node)
            if node.kind == "network":  # (its name from the connection list, not from the drive)
                name = network_drive_name(root)
                node.label = f"{name} ({node.name})" if name else node.name
            else:
                self._start(self._label_drive, node)  # e.g. "Windows-SSD (C:)", when known

    # ------------------------------------------------------------ Qt model
    def _node(self, index: QtCore.QModelIndex) -> _Node:
        return index.internalPointer() if index.isValid() else self._root

    def _index(self, node: _Node) -> QtCore.QModelIndex:
        return QtCore.QModelIndex() if node is self._root else self.createIndex(node.row, 0, node)

    def index(self, row_or_path, column: int = 0, parent: QtCore.QModelIndex = QtCore.QModelIndex()):
        """``index(row, column, parent)`` (Qt), or ``index(path)``: the folder at ``path``, its path's
        folders added at once (as QFileSystemModel) and read in the background."""
        if isinstance(row_or_path, (str, PurePath)):
            return self._index(self._node_for(str(row_or_path)))
        node = self._node(parent)
        if column != 0 or not 0 <= row_or_path < len(node.children):
            return QtCore.QModelIndex()
        return self.createIndex(row_or_path, 0, node.children[row_or_path])

    def parent(self, index: QtCore.QModelIndex | None = None):  # noqa: D102 (Qt)
        if index is None:  # QObject.parent()
            return super().parent()
        if not index.isValid():
            return QtCore.QModelIndex()
        return self._index(self._node(index).parent)

    def rowCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:  # noqa: N802
        return len(self._node(parent).children) if parent.column() <= 0 else 0

    def columnCount(self, _parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:  # noqa: N802
        return 1

    def hasChildren(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> bool:  # noqa: N802
        node = self._node(parent)
        return node.state != LISTED or bool(node.children)  # not read yet: maybe (an arrow, as Explorer)

    def canFetchMore(self, parent: QtCore.QModelIndex) -> bool:  # noqa: N802
        return self._node(parent).state == UNLISTED

    def fetchMore(self, parent: QtCore.QModelIndex) -> None:  # noqa: N802
        self._fetch(self._node(parent))

    def flags(self, index: QtCore.QModelIndex) -> QtCore.Qt.ItemFlag:
        if not index.isValid():
            return QtCore.Qt.ItemFlag.NoItemFlags
        return QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable

    def data(self, index: QtCore.QModelIndex, role: int = QtCore.Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        node = self._node(index)
        if role == QtCore.Qt.ItemDataRole.DisplayRole:
            return node.label
        if role == QtCore.Qt.ItemDataRole.DecorationRole:
            return self._icons.get(node.kind)
        if role == QtCore.Qt.ItemDataRole.ToolTipRole:
            return str(Path(node.path))
        return None

    # ------------------------------------------------------- QFileSystemModel's
    def filePath(self, index: QtCore.QModelIndex) -> str:  # noqa: N802
        return self._node(index).path

    def fileName(self, index: QtCore.QModelIndex) -> str:  # noqa: N802
        return self._node(index).name

    def refresh(self) -> None:
        """Read again the folders read so far (F5): new folders appear, removed ones go; the open
        folders stay open."""
        stack = [self._root]
        while stack:
            node = stack.pop()
            stack.extend(node.children)
            if node is not self._root and node.state == LISTED:
                node.state = UNLISTED
                self._fetch(node)

    # ------------------------------------------------------------ inside
    def _node_for(self, path: str) -> _Node:
        """The node of ``path``, with the nodes of its path added (pinned) where not read yet."""
        parts = list(Path(path).parts)
        if not parts:
            return self._root
        node, first = self._root, parts[0].replace("\\", "/")
        first = first if first.endswith("/") else first + "/"
        for part in [first] + parts[1:]:
            name = part.rstrip("/") if node is self._root else part
            if node is self._root:  # a drive (or a network path \\server\share\)
                child = next((c for c in node.children if _key(c.path) == _key(part)), None)
            else:
                child = next((c for c in node.children if _key(c.name) == _key(name)), None)
            if child is None:
                child_path = part if node is self._root else node.path.rstrip("/") + "/" + name
                child = _Node(child_path, name or child_path, node,
                              "network" if node is self._root and child_path.startswith("//") else "folder")
                child.pinned = True
                self._insert(node, [child])
            if node is not self._root:
                self._fetch(node)  # its other folders (the view would ask for them anyway)
            node = child
        node.pinned = True
        return node

    def _insert(self, parent: _Node, nodes: list[_Node]) -> None:
        """Insert ``nodes`` under ``parent``, each at its place in the natural order (drives: at the end),
        in runs of neighbouring rows (thousands of folders at once stay quick)."""
        merged = parent.children + nodes
        if parent is not self._root:
            merged.sort(key=lambda c: _sort_key(c.name))  # (stable: the present folders keep their order)
        new = {id(node) for node in nodes}
        row = 0
        while row < len(merged):  # each run at its final row, top to bottom
            if id(merged[row]) not in new:
                row += 1
                continue
            end = row
            while end + 1 < len(merged) and id(merged[end + 1]) in new:
                end += 1
            self.beginInsertRows(self._index(parent), row, end)
            parent.children[row:row] = merged[row:end + 1]
            for k in range(row, len(parent.children)):
                parent.children[k].row = k
            self.endInsertRows()
            row = end + 1

    def _remove(self, parent: _Node, node: _Node) -> None:
        row = node.row
        self.beginRemoveRows(self._index(parent), row, row)
        del parent.children[row]
        for k in range(row, len(parent.children)):
            parent.children[k].row = k
        self.endRemoveRows()
        self._removed.append(node)  # kept alive: Qt indexes point at the nodes

    def _fetch(self, node: _Node) -> None:
        if node.state != UNLISTED or node is self._root:
            return
        node.state = LISTING
        pinned = [c.name for c in node.children if c.pinned]
        self._start(self._read, node, pinned)

    @staticmethod
    def _start(function, *args) -> None:
        # Daemon threads: one that waits for an unreachable drive does not keep the program from closing.
        threading.Thread(target=function, args=args, daemon=True).start()

    def _read(self, node: _Node, pinned: list[str]) -> None:
        try:
            names = list_folders(node.path)
            existing = {name for name in pinned if os.path.isdir(os.path.join(node.path, name))}
        except OSError:
            names, existing = None, set(pinned)  # unreadable (rights, drive not reachable): as it is
        try:
            self._results.listed.emit((node, names, existing))
        except RuntimeError:  # the model was deleted meanwhile
            pass

    def _label_drive(self, node: _Node) -> None:
        label = volume_label(node.path)
        if label:
            try:
                self._results.labelled.emit((node, f"{label} ({node.name})"))
            except RuntimeError:
                pass

    def _on_listed(self, result) -> None:
        node, names, existing = result
        if not self._alive(node):
            return
        node.state = LISTED
        if names is not None:
            wanted = {_key(n) for n in names}
            for child in list(node.children):  # gone (a pinned folder stays while it exists)
                if _key(child.name) not in wanted and not (child.pinned and child.name in existing):
                    self._remove(node, child)
            have = {_key(c.name) for c in node.children}
            new = [_Node(node.path.rstrip("/") + "/" + n, n, node) for n in names if _key(n) not in have]
            if new:
                self._insert(node, new)
        if not node.children:  # no arrow any more
            self.layoutAboutToBeChanged.emit()
            self.layoutChanged.emit()
        self.directoryLoaded.emit(node.path)

    def _on_labelled(self, result) -> None:
        node, label = result
        if self._alive(node):
            node.label = label
            index = self._index(node)
            self.dataChanged.emit(index, index, [QtCore.Qt.ItemDataRole.DisplayRole])

    def _alive(self, node: _Node) -> bool:
        """Whether ``node`` is still in the tree (not removed while it was read)."""
        while node.parent is not None:
            parent = node.parent
            if node.row >= len(parent.children) or parent.children[node.row] is not node:
                return False
            node = parent
        return node is self._root
