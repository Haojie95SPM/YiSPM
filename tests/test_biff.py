# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the BIFF8 spreadsheet workbook that Edit ▸ Copy of a graph puts on the clipboard."""

from __future__ import annotations

import struct
import unittest

import numpy as np

from yispm.gui import biff

ENDOFCHAIN = 0xFFFFFFFE


def read_stream(data: bytes, name: str = "Workbook") -> bytes:
    """A stream of an OLE compound file (512-byte sectors, no mini stream), read independently."""
    if data[:8] != bytes.fromhex("D0CF11E0A1B11AE1"):
        raise ValueError("not a compound file")
    sector = 1 << struct.unpack_from("<H", data, 0x1E)[0]
    fat_sectors, first_directory = struct.unpack_from("<II", data, 0x2C)
    difat = struct.unpack_from("<109I", data, 0x4C)[:fat_sectors]

    def at(index: int) -> bytes:
        return data[sector * (index + 1):sector * (index + 2)]

    fat = [entry for index in difat for entry in struct.unpack(f"<{sector // 4}I", at(index))]

    def chain(start: int) -> bytes:
        out, seen = b"", set()
        while start != ENDOFCHAIN:
            if start in seen or start >= len(fat):
                raise ValueError("broken sector chain")
            seen.add(start)
            out += at(start)
            start = fat[start]
        return out

    directory = chain(first_directory)
    for k in range(len(directory) // 128):
        entry = directory[128 * k:128 * (k + 1)]
        length = struct.unpack_from("<H", entry, 0x40)[0]
        if entry[0x42] == 2 and entry[:max(length - 2, 0)].decode("utf-16-le") == name:
            start, size = struct.unpack_from("<IQ", entry, 0x74)
            return chain(start)[:size]
    raise KeyError(name)


def records(stream: bytes) -> list[tuple[int, bytes]]:
    """The BIFF records of a stream, up to the last EOF."""
    out, pos = [], 0
    while pos + 4 <= len(stream):
        kind, length = struct.unpack_from("<HH", stream, pos)
        if kind == 0 and length == 0:  # padding after the last record
            break
        out.append((kind, stream[pos + 4:pos + 4 + length]))
        pos += 4 + length
    return out


def workbook_table(data: bytes) -> np.ndarray:
    """The numbers of the (only) sheet of a clipboard workbook, NaN for empty cells."""
    found = records(read_stream(data))
    dimensions = next(body for kind, body in found if kind == 0x0200)
    _, rows, _, columns, _ = struct.unpack("<2I3H", dimensions)
    table = np.full((rows, columns), np.nan)
    for kind, body in found:
        if kind == 0x0203:  # NUMBER
            row, column, _, value = struct.unpack("<3Hd", body)
            table[row, column] = value
    return table


class WorkbookTests(unittest.TestCase):
    def test_numbers_and_empty_cells(self):
        table = np.array([[-1.5, 1e-3], [0.25, np.nan], [1.0, 30.123456789012345]])
        data = biff.workbook(table)
        self.assertEqual(len(data) % 512, 0)
        np.testing.assert_array_equal(workbook_table(data), table)  # exact doubles, NaN = empty
        kinds = [kind for kind, _ in records(read_stream(data))]
        self.assertEqual(kinds[0], 0x0809)                       # globals: BOF ...
        self.assertEqual(kinds.count(0x0809), 2)                 # ... and one sheet
        self.assertEqual(kinds.count(0x000A), 2)                 # each ends with EOF
        self.assertEqual(kinds.count(0x0203), 5)                 # no cell for NaN
        # The sheet's BOF is where the BOUNDSHEET record says.
        stream = read_stream(data)
        offset = struct.unpack_from("<I", next(b for k, b in records(stream) if k == 0x0085))[0]
        self.assertEqual(struct.unpack_from("<HHH", stream, offset), (0x0809, 16, 0x0600))
        self.assertEqual(struct.unpack_from("<H", stream, offset + 6)[0], 0x0010)  # a worksheet

    def test_stream_is_never_in_the_mini_stream(self):
        stream = read_stream(biff.workbook(np.ones((1, 1))))
        self.assertGreaterEqual(len(stream), 4096)  # spreadsheets ignore workbooks of the mini stream

    def test_large_table_uses_several_allocation_sectors(self):
        rng = np.random.default_rng(1)
        table = rng.normal(size=(2000, 30))  # 60000 cells: ~1 MB, several FAT sectors
        np.testing.assert_array_equal(workbook_table(biff.workbook(table)), table)

    def test_one_column_and_limits(self):
        np.testing.assert_array_equal(workbook_table(biff.workbook(np.arange(3.0))), [[0.0], [1.0], [2.0]])
        self.assertTrue(biff.fits((65536, 256)))
        self.assertFalse(biff.fits((10, 257)))
        self.assertFalse(biff.fits((0, 0)))
        with self.assertRaises(ValueError):
            biff.workbook(np.zeros((3, 300)))


if __name__ == "__main__":
    unittest.main()
