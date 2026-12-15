# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reader registry: maps files to the reader class that understands them.

How detection works
-------------------
Each reader declares file-name ``patterns`` (used for the GUI filters) and a
``sniff()`` method that returns a confidence score (0-100) from the file name
and the first bytes of the file.  :func:`detect_reader` picks the reader with
the highest score, so content checks ("magic" strings) win over extensions.
This matters because e.g. ``.dat`` is used both by images and by spectra, and
one format may use many different extensions.

Adding a new format
-------------------
1. Write a subclass of :class:`FileReader` in a sub-package of ``io`` and
   decorate it with ``@register_reader``.
2. Make sure the module is imported in that sub-package's ``__init__.py``.
That's all: the GUI picks it up automatically.
"""

from __future__ import annotations

import fnmatch
import struct
import sys
import zipfile
import zlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar

from ..core.data import SPMData
from ..processing.spectra import split_sweep_directions

HEAD_SIZE = 4096  # bytes passed to sniff()
# What a file cut short or corrupted makes the Python libraries raise inside a reader (binary fields read past the
# end, a damaged compressed or zip archive, a number too large): :func:`load_file` reports it as a damaged file
DAMAGED_FILE_ERRORS: tuple[type[BaseException], ...] = (struct.error, zlib.error, zipfile.BadZipFile, EOFError,
                                                         OverflowError)


class ReaderError(Exception):
    """Raised when a file cannot be read (corrupt, unsupported variant, ...)."""


class UnsupportedFileError(ReaderError):
    """Raised when no registered reader recognizes a file."""


class FileReader(ABC):
    """Base class of all file readers."""

    #: Human-readable format name shown in the GUI, e.g. "Scan image" (the kind of data, no product names).
    name: ClassVar[str] = ""
    #: The software or maker whose files these are: shown only in Help ▸ Supported File Formats, whose table has one row
    #: per vendor (the readers of one vendor are lines of its row).
    vendor: ClassVar[str] = ""
    #: Lower-case glob patterns, e.g. ("*.sxm",).
    patterns: ClassVar[tuple[str, ...]] = ()
    #: What the reader returns: "image", "spectrum", "grid" or "mixed".
    data_kind: ClassVar[str] = "mixed"
    #: Set to True while a reader is based on assumptions not yet checked on real files.
    experimental: ClassVar[bool] = False
    #: False: not a line of the table of Help ▸ Supported File Formats — only its extensions, listed under it (user's
    #: wish: the less common formats of :mod:`yispm.io.others`).
    listed: ClassVar[bool] = True

    @classmethod
    def matches_name(cls, path: Path) -> bool:
        name = path.name.lower()
        return any(fnmatch.fnmatch(name, p) for p in cls.patterns)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        """Return a confidence score 0-100 that this reader handles ``path``.

        The default only looks at the file name.  Override it to check magic
        bytes in ``head`` (the first :data:`HEAD_SIZE` bytes of the file).
        """
        return 30 if cls.matches_name(path) else 0

    @abstractmethod
    def read(self, path: Path) -> list[SPMData]:
        """Read the file and return one or more datasets."""


_READERS: list[type[FileReader]] = []


def register_reader(cls: type[FileReader]) -> type[FileReader]:
    """Class decorator adding a reader to the registry."""
    if cls not in _READERS:
        _READERS.append(cls)
    return cls


def registered_readers() -> list[type[FileReader]]:
    return list(_READERS)


def read_head(path: Path, size: int = HEAD_SIZE) -> bytes:
    with open(path, "rb") as f:
        return f.read(size)


def detect_reader(path: str | Path) -> type[FileReader] | None:
    """Return the best reader class for ``path`` or ``None``."""
    path = Path(path)
    try:
        head = read_head(path)
    except OSError:
        return None
    best, best_score = None, 0
    for reader in _READERS:
        try:
            score = reader.sniff(path, head)
        except Exception:  # a buggy sniff must never break detection
            score = 0
        if score > best_score:
            best, best_score = reader, score
    return best


def load_file(path: str | Path) -> list[SPMData]:
    """Read any supported file and return its datasets.

    Whatever the format, a sweep that goes back and forth becomes a monotonic
    sweep axis with forward and backward channels
    (:func:`~yispm.processing.spectra.split_sweep_directions`).
    """
    path = Path(path)
    reader = detect_reader(path)
    if reader is None:
        raise UnsupportedFileError(f"Unsupported or unrecognized file: {path.name}")
    try:
        datasets = reader().read(path)
    except MemoryError as exc:  # (a size in a damaged header, or a file larger than the memory)
        raise ReaderError("Not enough memory to read the file: it is too large for this computer, or its header is "
                          "damaged") from exc
    except DAMAGED_FILE_ERRORS as exc:  # (raised deep inside a reader by data cut short or corrupted)
        raise ReaderError(f"The file seems damaged or incomplete ({type(exc).__name__}: {exc})") from exc
    return [split_sweep_directions(dataset) for dataset in datasets]


# File types the program leaves out of its lists of supported files (File ▸ Settings ▸ File Types,
# user's wish — e.g. *.jpg, *.jpeg: pictures saved next to the data): the patterns of the readers' ``patterns``.  The
# readers still read them: a file of an ignored type opened on its own opens.
_IGNORED: frozenset[str] = frozenset()


def set_ignored_patterns(patterns) -> None:
    """The file types (readers' patterns, e.g. "*.jpg") left out of :func:`file_patterns` and :func:`format_patterns`
    and refused by :func:`is_ignored`."""
    global _IGNORED
    _IGNORED = frozenset(str(p).strip().lower() for p in patterns if str(p).strip())


def ignored_patterns() -> frozenset[str]:
    return _IGNORED


def is_ignored(path: str | Path) -> bool:
    """A file of an ignored type (its name matches an ignored pattern)."""
    if not _IGNORED:
        return False
    name = Path(path).name.lower()
    return any(fnmatch.fnmatch(name, p) for p in _IGNORED)


def file_patterns(include_ignored: bool = False) -> list[str]:
    """All glob patterns of the registered readers — but the ignored ones (``include_ignored``: those too)."""
    patterns: list[str] = []
    for reader in _READERS:
        patterns.extend(p for p in reader.patterns if p not in patterns and (include_ignored or p not in _IGNORED))
    return patterns


def format_patterns(include_ignored: bool = False) -> list[tuple[str, list[str]]]:
    """(format name, glob patterns) for the file filters of the GUI: readers of the same name together, in the
    registry's order — the ignored patterns left out (a format with none left: not listed)."""
    formats: dict[str, list[str]] = {}
    for reader in _READERS:
        patterns = formats.setdefault(reader.name, [])
        patterns.extend(p for p in reader.patterns if p not in patterns and (include_ignored or p not in _IGNORED))
    return [(name, patterns) for name, patterns in formats.items() if patterns]


# The systems whose file dialogs match the patterns whatever the case of the letters (Windows; macOS: Qt's dialog
# compares the names without it).  Elsewhere (Linux...) "*.stm" does not list "SIPI06.STM".
CASE_BLIND_DIALOGS = ("win32", "darwin")


def dialog_patterns(patterns, platform: str | None = None) -> list[str]:
    """``patterns`` (the readers' patterns, in small letters) for the filter of a file dialog: where the dialogs match
    the case of the letters (not :data:`CASE_BLIND_DIALOGS`), each one also in capitals — "*.stm" and "*.STM", as the
    files of older acquisition programs are often named; the readers take both.  ``platform``: ``sys.platform``."""
    if (sys.platform if platform is None else platform) in CASE_BLIND_DIALOGS:
        return list(patterns)
    return list(dict.fromkeys(variant for pattern in patterns for variant in (pattern, pattern.upper())))


def pattern_formats() -> list[tuple[str, list[str]]]:
    """Every file type of the registered readers (ignored ones too), with the formats that read it: (pattern, format
    names) — for choosing the types to ignore."""
    found: dict[str, list[str]] = {}
    for reader in _READERS:
        for pattern in reader.patterns:
            names = found.setdefault(pattern, [])
            if reader.name not in names:
                names.append(reader.name)
    return list(found.items())
