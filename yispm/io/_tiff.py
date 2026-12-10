# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal TIFF reader: the tags of the first image file directory (IFD).

Enough for formats that keep their data in private TIFF tags.
"""

from __future__ import annotations

import struct

from .registry import ReaderError

# TIFF field type -> (struct code, size in bytes)
_TYPES = {1: ("B", 1), 2: ("s", 1), 3: ("H", 2), 4: ("I", 4), 5: ("II", 8), 6: ("b", 1), 7: ("B", 1),
          8: ("h", 2), 9: ("i", 4), 10: ("ii", 8), 11: ("f", 4), 12: ("d", 8), 16: ("Q", 8)}


def is_tiff(head: bytes) -> bool:
    return head[:4] in (b"II*\x00", b"MM\x00*")


def read_tags(raw: bytes) -> tuple[dict[int, bytes], str]:
    """Return ``({tag: raw value bytes}, byte order)`` of the first IFD."""
    if not is_tiff(raw):
        raise ReaderError("Not a TIFF file")
    if len(raw) < 8:
        raise ReaderError("TIFF file cut short (damaged or incomplete file?)")
    order = "<" if raw[:2] == b"II" else ">"
    (ifd,) = struct.unpack_from(order + "I", raw, 4)
    if ifd + 2 > len(raw):
        raise ReaderError("Invalid TIFF directory offset")
    (count,) = struct.unpack_from(order + "H", raw, ifd)
    if ifd + 2 + 12 * count > len(raw):
        raise ReaderError("TIFF directory cut short (truncated file?)")
    tags: dict[int, bytes] = {}
    for k in range(count):
        entry = ifd + 2 + 12 * k
        tag, kind, n = struct.unpack_from(order + "HHI", raw, entry)
        size = _TYPES.get(kind, ("B", 1))[1] * n
        if size <= 4:
            offset = entry + 8
        else:
            (offset,) = struct.unpack_from(order + "I", raw, entry + 8)
        if offset + size > len(raw):
            raise ReaderError(f"TIFF tag {tag} points outside the file (truncated file?)")
        tags[tag] = raw[offset:offset + size]
    return tags, order


def tag_int(tags: dict[int, bytes], tag: int, order: str = "<") -> int | None:
    """Value of a 32-bit (or 16-bit) integer tag, or ``None``."""
    value = tags.get(tag)
    if value is None:
        return None
    return struct.unpack_from(order + ("I" if len(value) >= 4 else "H"), value, 0)[0]
