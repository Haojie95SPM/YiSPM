# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""``.wsxm`` sessions: ``Name.wsxm`` + folder ``Name_files``, saved by another program's session command.

The index file is Windows-1252 text laid out as the text file headers (without their first lines)::

    [General]
        Comments: <text; "\\n" for a new line>
        Directory for files: Raw Data_files\\        (beside the session file; "\\" is written doubled)
        Version: 1.0
    [Images]                                         (one section per kind of document: the
        View 0 name: scan.stp                         View keys of every section are read)
        View 0 placement: 44, 0, 1, -1, -1, -1, -1, 280, 18, 910, 671
        View 1 name: ...                             (keys sorted as text: View 0, View 1, View 10...)
    [Preview]
        Preview data: <base64 picture of the screen when saved>
        Preview data format: base64/jpg              (or base64/bmp)
    [Representation Settings]                        (some of the saving program's options)
        Interpolate method: Linear

``View N placement`` is the Windows WINDOWPLACEMENT of the document's window: length (44),
flags, show command (1: normal, 2: minimized, 3: maximized), minimized position, maximized
position, then the normal rectangle left, top, right, bottom (pixels of the saving program's workspace).
Views of curves may have flags such as ``View N save curves: Yes``.  The documents are
ordinary text-header files of the folder; copies of one file are numbered (``scan.stp``, ``scan1.stp``,
``scan2.stp``...).  Images keep in their own header what their window showed (palette,
scale bar, 2D / 3D view, processing), read by :mod:`.modern` into ``dataset.metadata``.

Checked on three sessions (images, curves, grid and line spectroscopies).
"""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass, field
from pathlib import Path

SESSION_EXTENSION = ".wsxm"
SHOW_MINIMIZED = (2, 6, 7)  # SW_SHOWMINIMIZED, SW_MINIMIZE, SW_SHOWMINNOACTIVE
SHOW_MAXIMIZED = 3          # SW_SHOWMAXIMIZED
_VIEW_KEY = re.compile(r"^View\s+(\d+)\s+(.+)$", re.IGNORECASE)


@dataclass
class Placement:
    """Where a document's window was (Windows WINDOWPLACEMENT)."""

    show: int = 1                                  # 1: normal, 2: minimized, 3: maximized
    flags: int = 0
    rect: tuple[int, int, int, int] | None = None  # normal position: left, top, right, bottom

    @property
    def minimized(self) -> bool:
        return self.show in SHOW_MINIMIZED

    @property
    def maximized(self) -> bool:
        return self.show == SHOW_MAXIMIZED

    @property
    def geometry(self) -> tuple[int, int, int, int] | None:
        """x, y, width, height of the window when neither minimized nor maximized."""
        if self.rect is None:
            return None
        left, top, right, bottom = self.rect
        return (left, top, right - left, bottom - top) if right > left and bottom > top else None


@dataclass
class SessionView:
    """One document (window) of a session."""

    number: int                     # N of "View N"
    section: str                    # "Images", "Spectroscopy"...
    name: str                       # its file in the session's folder
    path: Path | None               # that file, None if it is missing
    placement: Placement | None = None
    options: dict[str, str] = field(default_factory=dict)  # other keys of the view ("save curves": "Yes"...)


@dataclass
class WSxMSession:
    path: Path
    folder: Path                    # where the documents are
    views: list[SessionView]
    comments: str = ""
    version: str = ""
    preview: bytes | None = None    # the picture of the screen when saved
    preview_format: str = ""        # "jpg", "bmp"
    sections: dict[str, dict[str, str]] = field(default_factory=dict)  # every section, as read

    @property
    def missing(self) -> list[str]:
        """Files of the session that are not in its folder."""
        return [view.name for view in self.views if view.path is None]


def unescape(text: str) -> str:
    """Escaped strings: "\\\\" is a backslash, "\\n" a new line, "\\t" a tab."""
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": ""}.get(m.group(1), m.group(1)), text)


def read_sections(text: str) -> dict[str, dict[str, str]]:
    """``sections[section][key] = value`` of a text in the text-header layout."""
    sections: dict[str, dict[str, str]] = {}
    section = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip()
            sections.setdefault(section, {})
        elif ":" in stripped:
            key, value = stripped.split(":", 1)
            sections.setdefault(section, {})[key.strip()] = value.strip()
    return sections


def is_wsxm_session(path: str | Path) -> bool:
    """A ``.wsxm`` session index: "[General]" with "Directory for files" at its start."""
    try:
        with open(path, "rb") as f:
            head = f.read(4096).decode("cp1252", errors="replace")
    except OSError:
        return False
    return head.lstrip().startswith("[General]") and "Directory for files" in head


def _placement(text: str) -> Placement | None:
    try:
        numbers = [int(float(v)) for v in text.split(",")]
    except ValueError:
        return None
    if len(numbers) < 11:
        return None
    return Placement(show=numbers[2], flags=numbers[1], rect=tuple(numbers[7:11]))


def _folder(path: Path, directory: str, names: list[str]) -> Path:
    """The folder of the documents: as written (beside the session file, or absolute), else
    ``Name_files`` beside it (e.g. the session file renamed), else the session's own folder."""
    written = Path(directory.replace("\\", "/").rstrip("/")) if directory else None
    candidates = []
    if written is not None and str(written) not in ("", "."):
        candidates.append(written if written.is_absolute() else path.parent / written)
    candidates += [path.with_name(path.stem + "_files"), path.parent]
    existing = [c for c in candidates if c.is_dir()]
    for candidate in existing:
        if any(_find(candidate, name) is not None for name in names):
            return candidate
    return existing[0] if existing else candidates[0]


def _find(folder: Path, name: str) -> Path | None:
    """``name`` in ``folder`` (whatever the case of its letters, e.g. after a copy).  A name with folders (``Set
    1\\file.stp``, as the sessions write them: with backslashes) is found on Linux and macOS too, each folder in
    turn."""
    exact = folder / name
    if exact.is_file():
        return exact
    parts = [part for part in name.replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts:
        return None
    current = folder
    try:
        for part in parts:
            lower = part.lower()
            current = next((p for p in current.iterdir() if p.name.lower() == lower), None) \
                if part != ".." else current.parent
            if current is None:
                return None
    except OSError:
        return None
    return current if current.is_file() else None


def read_session(path: str | Path) -> WSxMSession:
    """Read a ``.wsxm`` session index (the documents are not read).  Raises ValueError if it is not one."""
    path = Path(path)
    text = path.read_bytes().decode("cp1252", errors="replace")
    sections = read_sections(text)
    general = {k.lower(): v for k, v in sections.get("General", {}).items()}
    if "directory for files" not in general:
        raise ValueError(f"{path.name}: not a .wsxm session (no [General] Directory for files)")
    found: dict[tuple[str, int], dict[str, str]] = {}
    for section, keys in sections.items():
        for key, value in keys.items():
            match = _VIEW_KEY.match(key)
            if match:
                found.setdefault((section, int(match.group(1))), {})[match.group(2).strip().lower()] = value
    documents = [(section, number, keys) for (section, number), keys in found.items() if keys.get("name")]
    names = [unescape(keys["name"]) for _, _, keys in documents]
    folder = _folder(path, unescape(general["directory for files"]), names)
    views = []
    for (section, number, keys), name in sorted(zip(documents, names), key=lambda d: (d[0][1], d[0][0])):
        options = {k: v for k, v in keys.items() if k not in ("name", "placement")}
        views.append(SessionView(number=number, section=section, name=name, path=_find(folder, name),
                                 placement=_placement(keys.get("placement", "")), options=options))
    preview, preview_format = None, ""
    previews = {k.lower(): v for k, v in sections.get("Preview", {}).items()}
    if previews.get("preview data"):
        try:
            preview = base64.b64decode(previews["preview data"], validate=False)
            preview_format = previews.get("preview data format", "base64/jpg").split("/")[-1].lower()
        except (binascii.Error, ValueError):
            preview = None
    return WSxMSession(path=path, folder=folder, views=views, comments=unescape(general.get("comments", "")),
                       version=general.get("version", ""), preview=preview, preview_format=preview_format,
                       sections=sections)
