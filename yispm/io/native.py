# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""This program's own files.

* ``.yidata``: one data window, written by File ▸ Session ▸ Save and by
  File ▸ Save As ▸ SPM processed data.  It holds the dataset (data, units,
  complete file header) plus the display/processing settings of its window;
  see :mod:`yispm.core.session`.  Through ``load_file`` only the
  dataset is returned; the GUI also restores the settings.
* ``.mpp``: a movie (Image tool bar ▸ Movie), the same kind of file holding a
  :class:`~yispm.core.data.MovieData` (its frames) and its window's settings.
  (Other programs' ``.mpp`` movies are another, undocumented format: not read.)
* Data matrices saved with a header by File ▸ Save As (``#`` header lines,
  then the values; first row = top of the image).  "ASCII data matrix"
  exports that use the same header keys are read too.
"""

from __future__ import annotations

import io
import math
from pathlib import Path

import numpy as np

from ..core import serialize
from ..core.data import Channel, ImageData, SPMData
from ..core.session import DATA_EXTENSION, MOVIE_EXTENSION
from ..core.units import parse_quantity, parse_unit
from .registry import FileReader, ReaderError, register_reader

from .. import APP_NAME

MATRIX_SIGNATURE = f"# {APP_NAME} data matrix".encode()


def _is_data_archive(head: bytes) -> bool:
    """An .npz (zip) archive whose first entry is the JSON description (:mod:`yispm.core.serialize`)."""
    return head.startswith(b"PK\x03\x04") and b"__json__" in head[:200]


def _read_archive(path: Path) -> list[SPMData]:
    try:
        dataset, _ = serialize.from_bytes(Path(path).read_bytes())
    except ValueError as exc:
        raise ReaderError(str(exc)) from None
    return [dataset]


@register_reader  # (registered before the data window reader: a movie file is named as such)
class MovieFileReader(FileReader):
    name = "Movie"
    vendor = APP_NAME
    patterns = ("*" + MOVIE_EXTENSION,)
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if cls.matches_name(path) and _is_data_archive(head) else 0

    def read(self, path: Path) -> list[SPMData]:
        return _read_archive(path)


@register_reader
class NativeDataReader(FileReader):
    name = "Saved data window"
    vendor = APP_NAME
    patterns = ("*" + DATA_EXTENSION,)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if _is_data_archive(head) else 0

    def read(self, path: Path) -> list[SPMData]:
        return _read_archive(path)


@register_reader
class DataMatrixReader(FileReader):
    """Data matrix with a ``# Key: value`` header (Save As, and exports with the same keys)."""

    name = "ASCII data matrix"
    vendor = APP_NAME
    patterns = ("*.txt", "*.dat", "*.matrix")
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.startswith(MATRIX_SIGNATURE):
            return 100
        if head.startswith(b"# Channel:") and b"# Width:" in head and b"# Value units:" in head:
            return 60  # an export with the same keys
        return 0

    def read(self, path: Path) -> list[ImageData]:
        path = Path(path)
        text = path.read_bytes().decode("utf-8", errors="replace")
        header = {}
        for line in text.splitlines():
            if not line.startswith("#"):
                break
            key, sep, value = line[1:].partition(":")
            if sep:  # (the first of a key: the matrix's own, before a file header written after it — Batch Export)
                header.setdefault(key.strip(), value.strip())
        try:
            data = np.loadtxt(io.StringIO(text), comments="#", ndmin=2)
        except ValueError as exc:
            raise ReaderError(f"Invalid number in the matrix: {exc}") from None
        if data.size == 0:
            raise ReaderError("No data found")
        factor, unit = parse_unit(header.get("Value units", ""))
        width, x_unit = parse_quantity(header.get("Width", ""))
        height, y_unit = parse_quantity(header.get("Height", ""))
        # a physical frame only when both sides have the same length unit (not for e.g. distance × bias)
        frame = math.isfinite(width) and math.isfinite(height) and x_unit == y_unit and x_unit not in ("", "px")
        name = header.get("Channel") or header.get("Value") or "Z"
        channel = Channel(name=name, unit=unit or "a.u.", data=data * factor)
        return [ImageData(name=path.name, source_path=path, source_format=self.name, channels=[channel],
                          metadata=header, x_size=width if frame else 0.0,
                          y_size=height if frame else 0.0, xy_unit=x_unit if frame else "px")]
