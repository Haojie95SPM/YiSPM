# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""MATLAB data files (``.mat``, the level 5 layout: versions 5 to 7.2) — YiSPM's own reader of the published layout.

Layout
------
* A 128-byte header: a text (``MATLAB 5.0 MAT-file, …``) in 116 bytes, 8 bytes of subsystem offset, the version
  (0x0100) and the byte order: ``IM`` little-endian, ``MI`` big-endian.
* Then data elements, each a tag — its type and its size in bytes, two 32-bit integers; a *small* element (4 bytes of
  data at most) packs both in one: size in the upper 16 bits, type in the lower — and its data, padded to a multiple
  of 8 bytes (a compressed element is not padded).
* Types: 1 int8, 2 uint8, 3 int16, 4 uint16, 5 int32, 6 uint32, 7 single, 9 double, 12 int64, 13 uint64, 14 matrix,
  15 compressed (zlib: one element inside), 16 UTF-8, 17 UTF-16, 18 UTF-32.
* A matrix: its array flags (uint32: the class in the lowest byte; complex 0x800, logical 0x200), its dimensions
  (int32), its name (int8), then by class — numbers (classes 6 double … 15 uint64): the real part, the imaginary part
  if complex, stored column after column; text (4): the characters; structure (2): the length of the field names, the
  names (each that many bytes), then for each element each field as a matrix; cell (1): a matrix per element.
  Sparse (5) and object (3) matrices are left out.

Version 7.3 files are HDF5 files: not read (MATLAB writes the level 5 layout with ``save(…, '-v7')``).

The variables become datasets as arrays do (:mod:`.arrays`): a structure's fields named ``s.field`` (``s(2).field``
in a structure array), a cell's elements ``c{1}``…; numbers and texts of one element: the datasets' information.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np

from ...core.data import SPMData
from ..registry import FileReader, ReaderError, register_reader
from .arrays import datasets_from_arrays

NUMBER_TYPES = {1: "i1", 2: "u1", 3: "i2", 4: "u2", 5: "i4", 6: "u4", 7: "f4", 9: "f8", 12: "i8", 13: "u8"}
MATRIX, COMPRESSED = 14, 15
TEXT_TYPES = {16: "utf-8", 17: "utf-16", 18: "utf-32"}
CELL, STRUCTURE, OBJECT, CHARACTERS, SPARSE = 1, 2, 3, 4, 5
NUMBER_CLASSES = range(6, 16)
COMPLEX, LOGICAL = 0x800, 0x200


def _elements(raw: bytes, order: str, start: int = 0, end: int | None = None):
    """The data elements in ``raw[start:end]``: (type, data bytes) each, compressed ones opened."""
    end = len(raw) if end is None else end
    pos = start
    while pos + 8 <= end:
        (word,) = struct.unpack_from(order + "I", raw, pos)
        if word >> 16:  # (a small element: its size and type in one word, its data in the next 4 bytes)
            kind, size = word & 0xFFFF, word >> 16
            data, pos = raw[pos + 4:pos + 4 + size], pos + 8
        else:
            kind, size = word, struct.unpack_from(order + "I", raw, pos + 4)[0]
            if pos + 8 + size > end:
                raise ReaderError("A data element runs past the end of the file (truncated file?)")
            data = raw[pos + 8:pos + 8 + size]
            pos += 8 + (size if kind == COMPRESSED else -(-size // 8) * 8)
        if kind == COMPRESSED:
            try:
                inner = zlib.decompress(data)
            except zlib.error as exc:
                raise ReaderError(f"A compressed variable cannot be opened: {exc}") from exc
            yield from _elements(inner, order)
        else:
            yield kind, data


def _values(kind: int, data: bytes, order: str) -> np.ndarray | str:
    if kind in NUMBER_TYPES:
        return np.frombuffer(data, dtype=np.dtype(NUMBER_TYPES[kind]).newbyteorder(order)).copy()
    if kind in TEXT_TYPES:
        encoding = TEXT_TYPES[kind]
        if encoding != "utf-8":
            encoding += "-le" if order == "<" else "-be"
        return data.decode(encoding, errors="replace")
    raise ReaderError(f"Unknown type of data ({kind})")


def _matrix(data: bytes, order: str):
    """(name, value) of a matrix element: an array, a text, a dict (structure), a list (cell or structure array), or
    None (left out)."""
    if not data:
        return "", None
    parts = _elements(data, order)
    _kind, flags = next(parts)
    flag_word = struct.unpack_from(order + "I", flags, 0)[0]
    kind, complex_, logical = flag_word & 0xFF, flag_word & COMPLEX, flag_word & LOGICAL
    dims = tuple(int(d) for d in _values(*next(parts), order))
    name_kind, name_data = next(parts)
    name = name_data.decode("latin-1").rstrip("\0") if name_kind in NUMBER_TYPES else str(_values(name_kind,
                                                                                                    name_data, order))
    count = int(np.prod(dims)) if dims else 0
    if kind in NUMBER_CLASSES:
        real = np.asarray(_values(*next(parts), order))
        values = real.astype(float) if logical else real
        if complex_:
            values = real.astype(float) + 1j * np.asarray(_values(*next(parts), order), dtype=float)
        if values.size != count:
            raise ReaderError(f"The variable {name!r} has {values.size} values for its {count} elements")
        return name, values.reshape(dims, order="F")
    if kind == CHARACTERS:
        kind_, chars = next(parts, (2, b""))
        text = _values(kind_, chars, order)
        if isinstance(text, np.ndarray):  # (characters as numbers: their codes)
            codes = text.reshape(dims, order="F") if text.size == count and dims else text
            rows = codes if codes.ndim == 2 else codes.reshape(1, -1)
            text = "\n".join("".join(chr(int(c)) for c in row).rstrip() for row in rows)
        return name, text
    if kind == STRUCTURE:
        (length,) = np.asarray(_values(*next(parts), order)).astype(int)
        _k, names = next(parts)
        fields = [names[k:k + length].split(b"\0")[0].decode("latin-1") for k in range(0, len(names), length)]
        elements = []
        for _element in range(count):
            elements.append({field: _matrix(next(parts)[1], order)[1] for field in fields})
        return name, elements[0] if count == 1 else elements
    if kind == CELL:
        return name, [_matrix(next(parts)[1], order)[1] for _element in range(count)]
    return name, None  # (sparse, object: left out)


def read_variables(raw: bytes) -> dict[str, object]:
    """The variables of a MAT file (level 5) by name."""
    if raw.startswith(b"\x89HDF") or raw[512:516] == b"\x89HDF" or b"MATLAB 7.3" in raw[:116]:
        raise ReaderError("A MATLAB 7.3 (HDF5) file: not read — save it with save(…, '-v7') in MATLAB")
    if len(raw) < 128 or not raw.startswith(b"MATLAB 5.0 MAT-file"):
        raise ReaderError("Not a MATLAB 5 to 7.2 data file")
    order = {b"IM": "<", b"MI": ">"}.get(raw[126:128])
    if order is None:
        raise ReaderError("The byte order of the MAT file is unknown")
    variables = {}
    for kind, data in _elements(raw, order, 128):
        if kind == MATRIX:
            name, value = _matrix(data, order)
            if name:
                variables[name] = value
    return variables


def flattened(variables: dict[str, object], prefix: str = "") -> dict[str, object]:
    """Structures and cells opened: ``s.field``, ``s(2).field``, ``c{1}`` (1-based, as MATLAB writes them)."""
    out: dict[str, object] = {}
    for name, value in variables.items():
        full = f"{prefix}{name}"
        if isinstance(value, dict):
            out.update(flattened(value, f"{full}."))
        elif isinstance(value, list):
            for k, element in enumerate(value, start=1):
                if isinstance(element, dict):
                    out.update(flattened(element, f"{full}({k})."))
                elif element is not None:
                    out.update(flattened({f"{full}{{{k}}}": element}))
        elif value is not None:
            out[full] = value
    return out


@register_reader
class MatlabReader(FileReader):
    name = "MATLAB data"
    vendor = "MATLAB"
    patterns = ("*.mat",)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.startswith(b"MATLAB 5.0 MAT-file"):
            return 95
        return 40 if cls.matches_name(path) else 0  # (a 7.3 file: told why it is not read)

    def read(self, path: Path) -> list[SPMData]:
        path = Path(path)
        return datasets_from_arrays(path, self.name, flattened(read_variables(path.read_bytes())))
