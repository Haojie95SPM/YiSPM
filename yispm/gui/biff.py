# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""A table of numbers as a BIFF8 spreadsheet workbook, for the clipboard.

Edit ▸ Copy of a graph puts the plotted numbers on the Windows clipboard in
the "Biff8" format, next to the picture.  Spreadsheets paste them as
columns, while presentation and text programs, which ignore this format,
paste the picture.  Plain text cannot be used for this: a presentation program
pastes text rather than a picture whenever the clipboard holds text.

The workbook (one sheet of numbers, no formatting) is a stream "Workbook"
inside an OLE compound file, as spreadsheets write it on the clipboard.
"""

from __future__ import annotations

import struct

import numpy as np

MAX_ROWS, MAX_COLUMNS = 65536, 256  # limits of a BIFF8 sheet
CELL_XF = 15  # the default cell format (General)
# a NUMBER record (struct "<HHHHHd": 18 bytes, no padding): id, length, row, column, XF, value
_NUMBER = np.dtype([("id", "<u2"), ("length", "<u2"), ("row", "<u2"), ("column", "<u2"), ("xf", "<u2"),
                    ("value", "<f8")])

_SECTOR = 512
_MIN_STREAM = 4096  # smaller streams would go into the "mini stream", which spreadsheets do not read
_FREE, _END, _FAT, _NONE = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFF


def fits(shape: tuple[int, ...]) -> bool:
    """Whether a table of this (rows, columns) shape fits on a BIFF8 sheet."""
    rows, columns = (tuple(shape) + (1, 1))[:2]
    return 0 < rows <= MAX_ROWS and 0 < columns <= MAX_COLUMNS


def _record(kind: int, body: bytes = b"") -> bytes:
    return struct.pack("<HH", kind, len(body)) + body


def _bof(substream: int) -> bytes:
    return _record(0x0809, struct.pack("<4H2I", 0x0600, substream, 0x0DBB, 0x07CC, 0, 0x06))


def _globals(sheet_offset: int, sheet_name: str = "Data") -> bytes:
    font = _record(0x0031, struct.pack("<5H4B", 200, 0, 0x7FFF, 400, 0, 0, 0, 0, 0)
                   + bytes([5, 0]) + b"Arial")  # 10 pt Arial
    style_xf = _record(0x00E0, struct.pack("<3H4B2IH", 0, 0, 0xFFF5, 0x20, 0, 0, 0, 0, 0, 0x20C0))
    cell_xf = _record(0x00E0, struct.pack("<3H4B2IH", 0, 0, 0x0001, 0x20, 0, 0, 0, 0, 0, 0x20C0))
    name = sheet_name.encode("latin-1")
    return b"".join([
        _bof(0x0005),
        _record(0x0042, struct.pack("<H", 1200)),  # CODEPAGE: UTF-16
        _record(0x003D, struct.pack("<9H", 0, 0, 0x4000, 0x2000, 0x0038, 0, 0, 1, 0x0258)),  # WINDOW1
        _record(0x0022, struct.pack("<H", 0)),  # DATEMODE 1900
        font * 4,  # fonts 0-3 (index 4 does not exist in BIFF)
        style_xf * CELL_XF, cell_xf,  # XF 0-14 styles, XF 15 the cell format
        _record(0x0293, struct.pack("<HBB", 0x8000, 0, 0xFF)),  # STYLE "Normal" -> XF 0
        _record(0x0085, struct.pack("<I2B", sheet_offset, 0, 0) + bytes([len(name), 0]) + name),  # BOUNDSHEET
        _record(0x000A),  # EOF
    ])


def _sheet(table: np.ndarray) -> bytes:
    rows, columns = table.shape
    parts = [_bof(0x0010),
             _record(0x0200, struct.pack("<2I3H", 0, rows, 0, columns, 0))]  # DIMENSIONS
    at_rows, at_columns = np.nonzero(np.isfinite(table))  # row by row; empty cells for NaN
    cells = np.empty(at_rows.size, dtype=_NUMBER)  # NUMBER records, all made at once
    cells["id"], cells["length"], cells["xf"] = 0x0203, 14, CELL_XF
    cells["row"], cells["column"], cells["value"] = at_rows, at_columns, table[at_rows, at_columns]
    parts.append(cells.tobytes())
    parts += [_record(0x023E, struct.pack("<7HI", 0x06B6, 0, 0, 0x40, 0, 0, 0, 0)),  # WINDOW2
              _record(0x001D, struct.pack("<B4H2H2B", 3, 0, 0, 0, 1, 0, 0, 0, 0)),  # SELECTION: A1
              _record(0x000A)]
    return b"".join(parts)


def workbook_stream(table: np.ndarray) -> bytes:
    """The BIFF8 "Workbook" stream of a sheet holding ``table`` (NaN = empty cell)."""
    table = np.asarray(table, dtype=float)
    if table.ndim == 1:
        table = table[:, None]
    if table.ndim != 2 or not fits(table.shape):
        raise ValueError(f"A table of shape {table.shape} does not fit on a BIFF8 sheet "
                         f"({MAX_ROWS} rows × {MAX_COLUMNS} columns at most)")
    offset = len(_globals(0))  # the globals do not change length with the offset
    return _globals(offset) + _sheet(table)


def _directory_entry(name: str, kind: int, colour: int, child: int, start: int, size: int) -> bytes:
    encoded = name.encode("utf-16-le") + b"\0\0" if name else b""
    return (encoded.ljust(64, b"\0")
            + struct.pack("<HBBIII", len(encoded), kind, colour, _NONE, _NONE, child)
            + bytes(16 + 4 + 16)  # class id, state bits, times
            + struct.pack("<IQ", start, size))


def compound_file(stream: bytes, name: str = "Workbook") -> bytes:
    """An OLE compound file (version 3, 512-byte sectors) holding one stream."""
    if len(stream) < _MIN_STREAM:
        stream += bytes(_MIN_STREAM - len(stream))  # zeros after the last record are ignored
    data_sectors = -(-len(stream) // _SECTOR)
    fat_sectors = 1
    while fat_sectors * (_SECTOR // 4) < fat_sectors + 1 + data_sectors:
        fat_sectors += 1
    if fat_sectors > 109:  # more would need extra "DIFAT" sectors
        raise ValueError("The table is too large for the clipboard workbook")
    directory_sector, first = fat_sectors, fat_sectors + 1
    fat = [_FAT] * fat_sectors + [_END] + list(range(first + 1, first + data_sectors)) + [_END]
    fat += [_FREE] * (fat_sectors * _SECTOR // 4 - len(fat))
    difat = list(range(fat_sectors)) + [_FREE] * (109 - fat_sectors)
    header = (bytes.fromhex("D0CF11E0A1B11AE1") + bytes(16)
              + struct.pack("<5H", 0x003E, 0x0003, 0xFFFE, 9, 6) + bytes(6)
              + struct.pack("<9I", 0, fat_sectors, directory_sector, 0, _MIN_STREAM, _END, 0, _END, 0)
              + struct.pack("<109I", *difat))
    directory = (_directory_entry("Root Entry", 5, 0, 1, _END, 0)
                 + _directory_entry(name, 2, 1, _NONE, first, len(stream))
                 + _directory_entry("", 0, 0, _NONE, 0, 0) * 2)
    body = stream + bytes(data_sectors * _SECTOR - len(stream))
    return header + struct.pack(f"<{len(fat)}I", *fat) + directory + body


def workbook(table: np.ndarray) -> bytes:
    """``table`` (rows × columns, NaN = empty) as the data of the clipboard format "Biff8"."""
    return compound_file(workbook_stream(table))
