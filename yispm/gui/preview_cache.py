# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Data Browser's previews kept on disk, and drawn in the background (user's wish).

Set in File ▸ Settings ▸ Preview Cache.

* :class:`PreviewCache` — every preview the browser draws is saved as a small PNG file in a cache folder, so a folder
  shows at once the next time, also after the program was closed.  A preview is found again by its file (its path, size
  and time of last change), the size it is drawn at, the browser's options (Plane, Flatten…), the palette, the colours
  of the spectra's curves (Settings ▸ General) and the program's version: a file changed, other options,
  another palette, other curve colours — the preview is drawn again.  Each PNG keeps the
  texts of its tile (description, tool tip, bias) and the file it shows (for *Clean*).  A file that cannot be previewed
  is remembered too (not read again until it changes), except when it could not be read at all (an I/O error: tried
  again).  The folder holds at most :attr:`PreviewCache.max_bytes`: beyond, the previews used longest ago go.
  :func:`configure` sets the cache in use (:func:`active`: None when previews are not kept); the browser's worker
  threads use it (:mod:`.preview`).
* :class:`PreviewScanner` — goes through *watched folders* in a thread of its own, at the lowest priority, and draws
  the previews not in the cache yet (the browser's options and preview size, the default palette), one file at a time
  with a pause between two (the computer stays free for other work); after a pass it waits, then looks again for new
  or changed files.  Files that OneDrive (or another cloud folder) keeps only online are left out, as the browser's
  list does: reading one would download it.

The cache is a folder of the computer (by default in the user's local application data, not synchronised); nothing
in it is needed: deleting it only means the previews are drawn again.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat as stat_module
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui

from .. import APP_NAME, __version__
from .garbage import collect_in_gui_thread
from .thumbnails import DEFAULT_CURVE_COLOURS, Thumbnail, curve_colours, render_thumbnail

CACHE_FORMAT = 2           # changed when previews are drawn differently: every preview drawn again (2: with axes)
META_KEY = "YiSPM-preview"  # the PNG text entry with the tile's texts and the file shown (JSON, ASCII; no space in
#                             the key: Qt's image reader would not find it, see clean)
SUFFIX = ".png"
DEFAULT_MAX_MB = 2048
TRIM_TO = 0.9              # beyond the limit: the oldest previews go until the folder is at 90 % of it
# Windows file attributes of a file kept only online (OneDrive "Files On-Demand" and other cloud folders)
ONLINE_ONLY = 0x00001000 | 0x00040000 | 0x00400000  # OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS
SF_DATALESS = 0x40000000   # macOS (st_flags): a file whose contents are in the cloud only (iCloud Drive, File Provider)
SCAN_ORDERS = {"newest": "Newest files first", "oldest": "Oldest files first", "name": "By name"}
_NAME = re.compile(r"^[0-9a-f]{40}\.png$")
# The cache's own subfolders (the first two letters of the previews' names, :meth:`PreviewCache.file_of`): the only ones
# it looks into and removes — a cache folder chosen in Settings may hold other folders of the user's
_SUBFOLDER = re.compile(r"^[0-9a-f]{2}$")
_PARTIAL = "tmp*.part"  # a preview being written (tempfile.mkstemp in PreviewCache.save)


def default_folder() -> Path:
    """The cache folder when none is chosen: the user's local cache folder (not synchronised), ``YiSPM/previews``."""
    base = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.GenericCacheLocation)
    return Path(base or tempfile.gettempdir()) / APP_NAME / "previews"


def online_only(info: os.stat_result, platform: str | None = None) -> bool:
    """A file kept only online: its contents not on this computer — Windows: OneDrive and other cloud folders (their
    attributes); macOS: iCloud Drive and the cloud folders of the File Provider (its "dataless" flag); Linux: no
    such mark (never)."""
    platform = sys.platform if platform is None else platform
    if platform == "darwin":
        return bool(getattr(info, "st_flags", 0) & SF_DATALESS)
    return bool(getattr(info, "st_file_attributes", 0) & ONLINE_ONLY)


def lut_digest(lut) -> str:
    return hashlib.sha1(np.ascontiguousarray(lut).tobytes()).hexdigest()[:12]


def preview_key(path: Path, size_bytes: int, mtime_ns: int, options: dict, lut_id: str, size: int,
                curves=DEFAULT_CURVE_COLOURS) -> str:
    """The name of a preview: its file (path, size, time of last change), the options, the palette, the colours of
    the curves (user's wish; the default ones: not written, so the previews kept before stay good), the size drawn
    and the program's version."""
    flags = ",".join(f"{key}={int(bool(value))}" for key, value in sorted(options.items()))
    colours = curve_colours(curves)
    if colours != DEFAULT_CURVE_COLOURS:
        lut_id += "|curves=" + ",".join(f"{r:02x}{g:02x}{b:02x}" for r, g, b in colours)
    text = "|".join((str(CACHE_FORMAT), __version__, os.path.normcase(os.path.abspath(str(path))), str(size_bytes),
                     str(mtime_ns), str(int(size)), flags, lut_id))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


@dataclass
class CacheStats:
    previews: int = 0
    bytes: int = 0

    def text(self) -> str:
        return f"{self.previews:,} preview{'s' if self.previews != 1 else ''}, {self.bytes / 2 ** 20:,.1f} MB"


class PreviewCache:
    """The previews of one cache folder (see the module); safe to use from several threads."""

    def __init__(self, folder: str | Path, max_mb: int = DEFAULT_MAX_MB):
        self.folder = Path(folder)
        self.max_bytes = max(1, int(max_mb)) * 2 ** 20
        self._lock = threading.Lock()
        self._total: int | None = None  # bytes in the folder (counted when first needed, then kept up to date)

    # ------------------------------------------------------------------ one preview
    def file_of(self, key: str) -> Path:
        return self.folder / key[:2] / f"{key}{SUFFIX}"

    def key(self, path: Path, options: dict, lut, size: int, info: os.stat_result | None = None,
            curves=DEFAULT_CURVE_COLOURS) -> str | None:
        """The name of the preview of ``path`` (None: the file is gone)."""
        try:
            info = info if info is not None else os.stat(path)
        except OSError:
            return None
        lut_id = lut if isinstance(lut, str) else lut_digest(lut)
        return preview_key(path, info.st_size, info.st_mtime_ns, options, lut_id, size, curves)

    def has(self, path: Path, options: dict, lut, size: int, info: os.stat_result | None = None,
            curves=DEFAULT_CURVE_COLOURS) -> bool:
        key = self.key(path, options, lut, size, info, curves)
        return key is not None and self.file_of(key).is_file()

    def lookup(self, path: Path, options: dict, lut, size: int, curves=DEFAULT_CURVE_COLOURS) -> Thumbnail | str | None:
        """The preview kept of ``path``: a :class:`~.thumbnails.Thumbnail`, the message of a file that could not be
        previewed, or None (none kept)."""
        key = self.key(path, options, lut, size, curves=curves)
        if key is None:
            return None
        file = self.file_of(key)
        if not file.is_file():
            return None
        image = QtGui.QImage(str(file))
        try:
            meta = json.loads(image.text(META_KEY)) if not image.isNull() else None
        except ValueError:
            meta = None
        if not isinstance(meta, dict):  # (a damaged file: drawn again)
            self._remove(file)
            return None
        try:
            os.utime(file)  # (used now: kept longest when the folder is full)
        except OSError:
            pass
        if meta.get("failed"):
            return str(meta["failed"])
        return Thumbnail(image, str(meta.get("text", "")), str(meta.get("tooltip", "")), str(meta.get("bias", "")))

    def save(self, path: Path, options: dict, lut, size: int, result: Thumbnail | str,
             curves=DEFAULT_CURVE_COLOURS) -> bool:
        """Keep the preview of ``path`` (a thumbnail, or the message of a file that could not be previewed); False:
        not kept (the file is gone, the folder cannot be written)."""
        try:
            info = os.stat(path)
        except OSError:
            return False
        key = self.key(path, options, lut, size, info, curves)
        meta = {"source": str(Path(path).resolve()), "size": info.st_size, "mtime_ns": info.st_mtime_ns}
        if isinstance(result, Thumbnail):
            image = QtGui.QImage(result.image)
            meta.update(text=result.text, tooltip=result.tooltip, bias=result.bias)
        else:
            image = QtGui.QImage(1, 1, QtGui.QImage.Format.Format_ARGB32)
            image.fill(QtCore.Qt.GlobalColor.transparent)
            meta["failed"] = str(result) or "no preview"
        image.setText(META_KEY, json.dumps(meta, ensure_ascii=True))
        file = self.file_of(key)
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(prefix="tmp", suffix=".part", dir=file.parent)
            os.close(handle)
        except OSError:
            return False
        try:
            if not image.save(temporary, "PNG"):
                raise OSError("not written")
            old = file.stat().st_size if file.exists() else 0
            os.replace(temporary, file)  # (whole or not at all: never half a preview)
            written = file.stat().st_size
        except OSError:  # (e.g. the same preview being read by another thread on Windows: kept as it is)
            try:
                os.remove(temporary)
            except OSError:
                pass
            return False
        self._added(written - old)
        return True

    # ------------------------------------------------------------------ the folder
    def _subfolders(self) -> list[Path]:
        """The cache's own subfolders (:data:`_SUBFOLDER`); none when the folder is missing or unreadable."""
        try:
            return [Path(sub.path) for sub in os.scandir(self.folder)
                    if _SUBFOLDER.match(sub.name) and sub.is_dir(follow_symlinks=False)]
        except OSError:
            return []

    def _entries(self):
        """(file, size, time of last use) of every preview in the folder."""
        for sub in self._subfolders():
            try:
                entries = list(os.scandir(sub))
            except OSError:  # (removed meanwhile by another thread or program)
                continue
            for entry in entries:
                if _NAME.match(entry.name):
                    try:
                        info = entry.stat()
                    except OSError:
                        continue
                    yield Path(entry.path), info.st_size, info.st_mtime

    def stats(self) -> CacheStats:
        result = CacheStats()
        for _file, size, _used in self._entries():
            result.previews += 1
            result.bytes += size
        with self._lock:
            self._total = result.bytes
        return result

    def _remove(self, file: Path) -> int:
        try:
            size = file.stat().st_size
            file.unlink()
        except OSError:
            return 0
        self._added(-size)
        return size

    def _added(self, size: int) -> None:
        with self._lock:
            if self._total is not None:
                self._total += size
            over = self._total is not None and self._total > self.max_bytes
        if self._total is None:
            self.stats()
            with self._lock:
                over = self._total > self.max_bytes
        if over:
            self.trim()

    def trim(self) -> int:
        """Beyond :attr:`max_bytes`, the previews used longest ago removed (down to :data:`TRIM_TO` of it); how many."""
        entries = sorted(self._entries(), key=lambda entry: entry[2])
        total = sum(size for _file, size, _used in entries)
        removed = 0
        if total > self.max_bytes:
            goal = self.max_bytes * TRIM_TO
            for file, size, _used in entries:
                if total <= goal:
                    break
                try:
                    file.unlink()
                except OSError:
                    continue
                total -= size
                removed += 1
        with self._lock:
            self._total = total
        return removed

    def clean(self) -> int:
        """Remove the previews of files that are gone or changed since (and damaged ones); how many."""
        removed = 0
        for file, _size, _used in list(self._entries()):
            reader = QtGui.QImageReader(str(file))
            try:
                meta = json.loads(reader.text(META_KEY))
                info = os.stat(meta["source"])
                stale = info.st_size != meta["size"] or info.st_mtime_ns != meta["mtime_ns"]
            except (ValueError, KeyError, TypeError, OSError):
                stale = True
            del reader  # (the file closed before it is removed)
            if stale and self._remove(file):
                removed += 1
        self._remove_empty_folders()
        return removed

    def clear(self) -> int:
        """Remove every preview (they are drawn again when needed); how many."""
        removed = 0
        for file, _size, _used in list(self._entries()):
            try:
                file.unlink()
                removed += 1
            except OSError:
                pass
        for sub in self._subfolders():
            for leftover in sub.glob(_PARTIAL):  # (a preview being written when the program stopped)
                try:
                    leftover.unlink()
                except OSError:
                    pass
        self._remove_empty_folders()
        with self._lock:
            self._total = None
        return removed

    def _remove_empty_folders(self) -> None:
        """The cache's own subfolders left empty removed (never another folder: see :data:`_SUBFOLDER`)."""
        for sub in self._subfolders():
            try:
                sub.rmdir()  # (only when empty)
            except OSError:
                pass


_ACTIVE: PreviewCache | None = None


def configure(enabled: bool, folder: str = "", max_mb: int = DEFAULT_MAX_MB) -> PreviewCache | None:
    """The cache the browser uses from now on (None: previews not kept); ``folder`` "": :func:`default_folder`."""
    global _ACTIVE
    _ACTIVE = PreviewCache(Path(folder) if folder else default_folder(), max_mb) if enabled else None
    return _ACTIVE


def active() -> PreviewCache | None:
    """The cache in use (None: the previews are not kept on disk)."""
    return _ACTIVE


def render_and_keep(path: Path, options: dict, lut, size: int,
                    cache: PreviewCache | None = None, curves=DEFAULT_CURVE_COLOURS) -> Thumbnail | str:
    """The preview of ``path``: from ``cache`` if it is there, else drawn (and kept); a file that could not be
    previewed: the message (kept too, unless the file could not be read at all — tried again next time); ``curves``:
    the colours of a spectrum's curves."""
    if cache is not None:
        found = cache.lookup(path, options, lut, size, curves)
        if found is not None:
            return found
    try:
        result: Thumbnail | str = render_thumbnail(path, options, lut, size, curves)
        keep = True
    except OSError as exc:  # (locked, offline, gone: not remembered)
        result, keep = f"{type(exc).__name__}: {exc}", False
    except Exception as exc:  # unreadable or unsupported file: reported on its tile
        result, keep = f"{type(exc).__name__}: {exc}", True
    if cache is not None and keep:
        cache.save(path, options, lut, size, result, curves)
    return result


# ------------------------------------------------------------------------ the scanner
@dataclass
class ScanSettings:
    folders: tuple[str, ...] = ()
    subfolders: bool = True
    order: str = "newest"
    delay_ms: int = 200        # between two files drawn
    pause_min: int = 30        # between two passes
    skip_online: bool = True
    options: dict | None = None  # the browser's options (Plane, Flatten...)
    size: int = 256
    lut: object = None          # (256, 3) colour table of the default palette
    curves: tuple = DEFAULT_CURVE_COLOURS  # the colours of a spectrum's curves (Settings)


def files_to_scan(settings: ScanSettings, match: Callable[[str], object] | None,
                  stop: Callable[[], bool] = lambda: False) -> list[tuple[Path, os.stat_result]]:
    """The files of the watched folders the browser can show (``match``: of their lower-case names), in the order
    chosen; hidden folders, and files kept only online (if so chosen), left out."""
    found: list[tuple[Path, os.stat_result]] = []
    pending = [Path(folder) for folder in settings.folders if folder]
    seen: set[str] = set()
    while pending and not stop():
        folder = pending.pop()
        key = os.path.normcase(str(folder))
        if key in seen:
            continue
        seen.add(key)
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if settings.subfolders and not entry.name.startswith("."):
                        pending.append(Path(entry.path))
                    continue
                if not entry.is_file() or (match is not None and not match(entry.name.lower())):
                    continue
                info = entry.stat()
            except OSError:
                continue
            if settings.skip_online and online_only(info):
                continue
            if stat_module.S_ISREG(info.st_mode):
                found.append((Path(entry.path), info))
    if settings.order == "name":
        found.sort(key=lambda item: str(item[0]).lower())
    else:
        found.sort(key=lambda item: item[1].st_mtime, reverse=settings.order == "newest")
    return found


class _ScanThread(QtCore.QThread):
    status = QtCore.Signal(str)

    def __init__(self, settings: ScanSettings, match, parent=None):
        super().__init__(parent)
        self.settings, self.match = settings, match
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _rest(self, seconds: float) -> bool:
        """Wait ``seconds`` (False: stopped meanwhile)."""
        return not self._stop.wait(max(0.0, seconds))

    def run(self) -> None:
        s = self.settings
        while not self._stop.is_set():
            cache = active()
            if cache is None:  # (previews not kept: nothing to do)
                self.status.emit("Not running: previews are not kept on disk")
                return
            self.status.emit("Listing the watched folders...")
            files = files_to_scan(s, self.match, self._stop.is_set)
            drawn = 0
            for index, (path, _info) in enumerate(files, 1):
                if self._stop.is_set():
                    return
                cache = active()
                if cache is None:
                    break
                if cache.has(path, s.options or {}, s.lut, s.size, curves=s.curves):  # (the file now, as the browser)
                    continue
                render_and_keep(path, s.options or {}, s.lut, s.size, cache, s.curves)
                drawn += 1
                self.status.emit(f"Drawing previews: {index:,} of {len(files):,} files checked, {drawn:,} drawn")
                if not self._rest(s.delay_ms / 1000.0):
                    return
            stamp = time.strftime("%H:%M")
            self.status.emit(f"Up to date at {stamp}: {len(files):,} files, {drawn:,} previews drawn; next pass in "
                             f"{s.pause_min} min")
            if not self._rest(s.pause_min * 60.0):
                return


class PreviewScanner(QtCore.QObject):
    """The background drawing of the watched folders' previews (see the module): :meth:`start`, :meth:`stop`."""

    status_changed = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread: _ScanThread | None = None
        self._finishing: list[_ScanThread] = []  # stopped, still drawing their last file (kept until they end)
        self._status = "Off"

    def start(self, settings: ScanSettings, match: Callable[[str], object] | None) -> None:
        """Start (again) with ``settings``: a new pass now."""
        self.stop()
        if not any(settings.folders):
            self._set_status("Off: no watched folder")
            return
        collect_in_gui_thread()  # (its thread runs Python: no garbage collection there, see .garbage)
        thread = _ScanThread(settings, match)
        thread.status.connect(self._set_status)
        self._thread = thread
        thread.start(QtCore.QThread.Priority.LowestPriority)

    def stop(self, wait_ms: int = 10000) -> None:
        """Stop drawing (the file being drawn finishes first: waited for up to ``wait_ms``)."""
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.stop()
            thread.status.disconnect(self._set_status)
            if not thread.wait(wait_ms):  # (a large file still being read: kept until it ends — never deleted running)
                self._finishing.append(thread)
                thread.finished.connect(lambda t=thread: self._finishing.remove(t) if t in self._finishing else None)
            self._set_status("Off")

    def running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def status_text(self) -> str:
        return self._status

    def _set_status(self, text: str) -> None:
        self._status = text
        self.status_changed.emit(text)
