# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sessions: all open data windows saved together (File ▸ Session ▸ Save / Load).

A session file and a folder of the same name beside it::

    Name.yisession        index (JSON text): list of windows, their position
                           and size on screen, a preview picture
    Name_files/
        01 scan.sxm.yidata     one per window: data + complete file header +
                                display/processing settings (exact, reloadable;
                                also opens alone with File ▸ Open)
        01 scan.sxm.json        the same header and settings, readable as text
        02 MOVIE_1.mpp          a movie window: the same, as a movie file (``.mpp``)
        ...
        01 Data book 1.yibook   a data book (Window ▸ Open Data Book): its sheets, columns and values
                                (JSON text, :mod:`.databook`)

``.yidata`` and ``.mpp`` files are NumPy ``.npz`` archives written by
:mod:`.serialize` (arrays + JSON, never pickle).  Nothing here uses Qt: the
GUI passes window placements as plain numbers.  (The books are listed under
"books" in the index: a session of an older version, without them, still opens,
and an older version opens a session's windows without its books.)
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import json
import math
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from . import serialize
from .data import GridData, ImageData, MovieData, SPMData, SpectrumData
from .databook import BOOK_EXTENSION, DataBook

SESSION_EXTENSION = ".yisession"
DATA_EXTENSION = ".yidata"
MOVIE_EXTENSION = ".mpp"  # a movie (Image tool bar ▸ Movie): written as a data file, with this extension
WINDOW_EXTENSIONS = (DATA_EXTENSION, MOVIE_EXTENSION)  # files of one window, opened with its settings
FORMAT_VERSION = 1


@dataclass
class SessionWindow:
    """One window of a session."""

    dataset: SPMData
    state: dict = field(default_factory=dict)      # DataWindow.view_state()
    geometry: tuple[int, int, int, int] | None = None  # x, y, width, height in the workspace
    minimized: bool = False
    maximized: bool = False


@dataclass
class SessionBook:
    """One data book of a session (Window ▸ Open Data Book)."""

    book: DataBook
    state: dict = field(default_factory=dict)      # its window's: the sheet shown
    geometry: tuple[int, int, int, int] | None = None
    minimized: bool = False
    maximized: bool = False
    active: bool = False                           # the active window of the workspace


@dataclass
class Session:
    windows: list[SessionWindow]
    active: int | None = None          # index of the active window
    comment: str = ""
    preview_jpeg: bytes | None = None  # picture of the workspace
    # choices of the program kept with the session (JSON values), e.g. the Text generator's ("text_generator")
    settings: dict = field(default_factory=dict)
    books: list[SessionBook] = field(default_factory=list)  # the data books


def write_data_file(path: str | Path, dataset: SPMData, state: dict | None = None, **extra: Any) -> None:
    """Write one ``.yidata`` file (a movie: ``.mpp``): the dataset and the display settings of its window.

    Used by sessions, by File ▸ Save As ▸ SPM processed data / Movie and by Image tool bar ▸ Movie; ``extra``:
    more JSON-compatible information (e.g. the processing applied).
    """
    write_atomically(path, serialize.to_bytes(dataset, {"state": state or {}, **extra}, compress=True))


def write_atomically(path: str | Path, data: bytes) -> None:
    """``data`` written to ``path`` whole or not at all: into a new file beside it, then put in its place — a failure
    while writing (a full disk, the program stopped) leaves the file saved before as it was."""
    path = Path(path)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.part")
    try:
        with open(temporary, "xb") as file:  # (a new file: the system's usual permissions)
            file.write(data)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(temporary)
        raise


def data_extension(dataset: SPMData) -> str:
    """The extension of ``dataset``'s file in a session: ``.mpp`` for a movie, else ``.yidata``."""
    return MOVIE_EXTENSION if isinstance(dataset, MovieData) else DATA_EXTENSION


def read_data_file(path: str | Path) -> tuple[SPMData, dict]:
    """``(dataset, display settings)`` of a ``.yidata`` or ``.mpp`` file."""
    dataset, extra = serialize.from_bytes(Path(path).read_bytes())
    return dataset, extra.get("state", {})


def files_folder(session_path: Path) -> Path:
    """The data folder of a session: ``Name.yisession`` -> ``Name_files``."""
    session_path = Path(session_path)
    return session_path.with_name(session_path.stem + "_files")


def _safe_name(text: str) -> str:
    """A file name valid on Windows, macOS and Linux."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .")
    return not_reserved(text[:80] or "data")


# The names of devices Windows keeps for itself, whatever the case and the extension ("con.png", "NUL.sxm.png"): a file
# of that name can be neither written nor read there
_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?$", re.IGNORECASE)


def not_reserved(stem: str) -> str:
    """``stem`` (a file name made from a window's title) usable on Windows: a reserved device name gets an underscore
    after it ("con" -> "con_", "nul.sxm" -> "nul_.sxm"); other names as they are."""
    match = _RESERVED.match(stem)
    return f"{match.group(1)}_{match.group(2) or ''}" if match else stem


def _kind(dataset: SPMData) -> str:
    if isinstance(dataset, GridData):
        return "line spectroscopy" if dataset.is_line else "grid"
    if isinstance(dataset, MovieData):
        return "movie"
    if isinstance(dataset, ImageData):
        return "image"
    if isinstance(dataset, SpectrumData):
        return "spectrum"
    return dataset.kind


def _readable(obj: Any) -> Any:
    """JSON-friendly version of header values (large arrays summarised)."""
    if isinstance(obj, dict):
        return {str(k): _readable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_readable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.tolist() if obj.size <= 64 else f"<array {obj.shape} {obj.dtype}>"
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, bytes):
        return obj.decode("latin-1")
    return str(obj)


def _metadata_document(window: SessionWindow) -> dict:
    ds = window.dataset
    return {
        "name": ds.name,
        "kind": _kind(ds),
        "source_file": str(ds.source_path),
        "source_format": ds.source_format,
        "summary": ds.summary(),
        "display_and_processing": _readable(window.state),
        "info": _readable(ds.info),
        "channels": [{"name": c.name, "direction": c.direction, "unit": c.unit,
                      "shape": list(c.data.shape), **_readable(c.meta)} for c in ds.channels],
        "file_header": _readable(ds.metadata),
    }


def save_session(path: str | Path, session: Session) -> Path:
    """Write ``Name.yisession`` and the folder ``Name_files``; return the session path.

    Saving again under the same name replaces the files of the previous save
    (other files in the folder are left alone).
    """
    path = Path(path)
    if path.suffix.lower() != SESSION_EXTENSION:
        path = path.with_name(path.name + SESSION_EXTENSION)
    folder = files_folder(path)
    folder.mkdir(parents=True, exist_ok=True)
    old_files = _files_of(path) if path.exists() else []

    entries, written = [], set()
    for k, window in enumerate(session.windows, start=1):
        base = f"{k:02d} {_safe_name(window.dataset.name)}"
        data_file, meta_file = base + data_extension(window.dataset), base + ".json"
        write_data_file(folder / data_file, window.dataset, window.state)
        write_atomically(folder / meta_file, json.dumps(_metadata_document(window), indent=2,
                                                        ensure_ascii=False).encode("utf-8"))
        written.update({data_file, meta_file})
        entries.append({"title": window.dataset.name, "kind": _kind(window.dataset),
                        "file": data_file, "metadata_file": meta_file,
                        "source_file": str(window.dataset.source_path),
                        "source_format": window.dataset.source_format,
                        "geometry": list(window.geometry) if window.geometry else None,
                        "minimized": window.minimized, "maximized": window.maximized})
    books = []
    for k, entry in enumerate(session.books, start=1):
        book_file = f"{k:02d} {_safe_name(entry.book.name)}{BOOK_EXTENSION}"
        write_atomically(folder / book_file, entry.book.to_text().encode("utf-8"))
        written.add(book_file)
        books.append({"title": entry.book.name, "file": book_file, "state": _readable(entry.state),
                      "geometry": list(entry.geometry) if entry.geometry else None,
                      "minimized": entry.minimized, "maximized": entry.maximized, "active": entry.active})
    for name in old_files:  # files of the previous save that are not used any more
        if name not in written:
            (folder / name).unlink(missing_ok=True)

    from .. import APP_NAME, __version__  # here: avoid an import cycle at start-up

    document = {
        "program": APP_NAME, "program_version": __version__, "format_version": FORMAT_VERSION,
        "saved": datetime.now().isoformat(timespec="seconds"),
        "comment": session.comment,
        "files_folder": folder.name,
        "active_window": session.active,
        "windows": entries,
        "books": books,
        "settings": session.settings or {},
        "preview": ({"format": "jpg", "data": base64.b64encode(session.preview_jpeg).decode("ascii")}
                    if session.preview_jpeg else None),
    }
    write_atomically(path, json.dumps(document, indent=2, ensure_ascii=False).encode("utf-8"))
    return path


def _read_index(path: Path) -> dict:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Not a session file: {exc}") from None
    if not isinstance(document, dict) or not isinstance(document.get("windows"), list):
        raise ValueError("Not a session file of this program")
    if document.get("format_version", 0) > FORMAT_VERSION:
        raise ValueError("The session was saved by a newer version of the program")
    return document


def _files_of(path: Path) -> list[str]:
    """Data and metadata files written by a previous save of this session."""
    try:
        document = _read_index(path)
    except ValueError:
        return []
    names = []
    books = document.get("books")
    for entry in [*document["windows"], *(books if isinstance(books, list) else [])]:
        if isinstance(entry, dict):
            names += [entry.get("file"), entry.get("metadata_file")]
    return [n for n in names if isinstance(n, str) and n and Path(n).name == n]  # plain file names only


def load_session(path: str | Path) -> tuple[Session, list[str]]:
    """Read a session; returns it and the problems met (windows that could not be read)."""
    path = Path(path)
    document = _read_index(path)
    folder_name = document.get("files_folder")
    if not isinstance(folder_name, str) or not folder_name or Path(folder_name).name != folder_name:
        folder_name = files_folder(path).name
    folder = path.parent / folder_name
    windows, errors = [], []
    for number, entry in enumerate(document["windows"], start=1):
        if not isinstance(entry, dict):
            errors.append(f"window {number}: not readable in the session file")
            continue
        name = entry.get("file", "")
        try:
            if not isinstance(name, str) or not name or Path(name).name != name:
                raise ValueError("invalid file name")
            dataset, state = read_data_file(folder / name)
        except Exception as exc:  # a damaged or missing file must not stop the others
            errors.append(f"{entry.get('title', name)}: {type(exc).__name__}: {exc}")
            continue
        windows.append(SessionWindow(dataset=dataset, state=state if isinstance(state, dict) else {},
                                     geometry=_geometry(entry.get("geometry")),
                                     minimized=bool(entry.get("minimized")),
                                     maximized=bool(entry.get("maximized"))))
    books = []
    entries = document.get("books")
    for number, entry in enumerate(entries if isinstance(entries, list) else [], start=1):
        if not isinstance(entry, dict):
            errors.append(f"data book {number}: not readable in the session file")
            continue
        name = entry.get("file", "")
        try:
            if not isinstance(name, str) or not name or Path(name).name != name:
                raise ValueError("invalid file name")
            book = DataBook.read(folder / name)
        except Exception as exc:  # a damaged or missing file must not stop the others
            errors.append(f"{entry.get('title', name)}: {type(exc).__name__}: {exc}")
            continue
        state = entry.get("state")
        books.append(SessionBook(book=book, state=state if isinstance(state, dict) else {},
                                 geometry=_geometry(entry.get("geometry")), minimized=bool(entry.get("minimized")),
                                 maximized=bool(entry.get("maximized")), active=bool(entry.get("active"))))
    preview = document.get("preview")
    active = document.get("active_window")
    settings = document.get("settings")
    comment = document.get("comment", "")
    session = Session(windows=windows, active=active if isinstance(active, int) else None,
                      comment=comment if isinstance(comment, str) else "",
                      preview_jpeg=_preview(preview), settings=settings if isinstance(settings, dict) else {},
                      books=books)
    return session, errors


def _geometry(value) -> tuple[int, int, int, int] | None:
    """A window's place and size as saved (None: none, or not four numbers — the window opens where it would)."""
    try:
        numbers = tuple(int(v) for v in value) if value else None
    except (TypeError, ValueError, OverflowError):
        return None
    return numbers if numbers is not None and len(numbers) == 4 else None


def _preview(value) -> bytes | None:
    """The picture of the workspace saved with a session (None: none, or not readable)."""
    if not isinstance(value, dict) or not isinstance(value.get("data"), str) or not value["data"]:
        return None
    try:
        return base64.b64decode(value["data"])
    except (binascii.Error, ValueError):
        return None
