# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the force-map reader (``.ardf``) on the real example map ("Real file examples/Asylum Research", see
SOURCE.md there) and on synthetic files written after the format's layout."""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

import yispm.io  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData
from yispm.io import ReaderError, detect_reader, load_file
from yispm.io.asylum.ardf import AsylumArdfReader

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "Asylum Research" / "ForceMap001.ARDF"


# ----------------------------------------------------------------------------------------------- a writer
def block(kind: str, payload: bytes = b"") -> bytes:
    return struct.pack("<II4sI", 0, 16 + len(payload), kind.encode("latin-1"), 0) + payload


def table(kind: str, entries: list[tuple[str, bytes]], entry_size: int) -> bytes:
    body = b"".join(struct.pack("<II4sI", 0, entry_size, k.encode("latin-1"), 0) + payload.ljust(entry_size - 16, b"\0")
                    for k, payload in entries)
    return block(kind, struct.pack("<QII", 32 + len(body), len(entries), entry_size) + body)


def text(note: str) -> bytes:
    data = note.encode("latin-1")
    return block("TEXT", struct.pack("<II", 0, len(data)) + data)


def write_ardf(path: Path, note: dict, images: dict | None, curves: dict | None) -> Path:
    """``images``: {title: values [line 0 first]}; ``curves``: {"points", "lines", "parts", "channels", "extras",
    "data": {(line, point): ({channel: values}, starts, extras)}, "missing": lines never measured}."""
    out = bytearray(block("ARDF"))
    n_entries = (len(images) if images else 0) + (1 if curves else 0) + 1
    ftoc_at = len(out)
    out += table("FTOC", [("\0\0\0\0", b"")] * n_entries, 24)  # (pointers filled in below)
    ttoc_at = len(out)
    out += table("TTOC", [("TOFF", b""), ("\0\0\0\0", b"")], 32)
    text_at = len(out)
    out += text("\r".join(f"{k}: {v}" for k, v in note.items()) + "\r")
    struct.pack_into("<QQ", out, ttoc_at + 32 + 16, 0, text_at)
    pointers = []
    for title, values in (images or {}).items():
        lines, points = values.shape
        pointers.append(("IMAG", len(out)))
        out += table("IMAG", [("\0\0\0\0", b"")], 24)
        out += table("TTOC", [("\0\0\0\0", b"")], 32)
        out += block("IDEF", struct.pack("<II", points, lines) + bytes(96) + title.encode().ljust(32, b"\0") + bytes(8))
        out += table("IBOX", [("IDAT", np.asarray(row, "<f4").tobytes()) for row in values], 16 + 4 * points)
        out += block("GAMI")
    if curves:
        pointers.append(("VOLM", len(out)))
        points, lines = curves["points"], curves["lines"]
        out += table("VOLM", [("\0\0\0\0", b"")], 24)
        out += table("TTOC", [("\0\0\0\0", b"")], 32)
        out += block("VDEF", struct.pack("<II", points, lines) + bytes(144) + curves["parts"].encode().ljust(32, b"\0")
                     + bytes(8))
        for name in curves["channels"]:
            out += block("VCHN", name.encode().ljust(32, b"\0") + bytes(32))
        extras = ";".join(curves["extras"]) + ";"
        out += block("XDEF", struct.pack("<II", 0, len(extras)) + extras.encode() + bytes(4))
        vtoc_at = len(out)
        out += table("VTOC", [("VOFF", b"")] * lines, 40)
        out += block("MLOV")
        for line in range(lines):
            if line in curves.get("missing", ()):
                continue
            struct.pack_into("<IIQQ", out, vtoc_at + 32 + 40 * line + 16, points, line, 0, len(out))
            order = range(points) if line % 2 == 0 else range(points - 1, -1, -1)  # (snake order)
            for point in order:
                values, starts, extra = curves["data"][(line, point)]
                number = line * points + point
                out += block("VSET", struct.pack("<IIII", number, line, point, 0) + struct.pack("<QQ", 0, 0))
                name = f"Line{line:04d}Point{point:04d}".encode()
                out += block("VNAM", struct.pack("<IIII", number, line, point, len(name)) + name)
                for k, channel in enumerate(curves["channels"]):
                    data = np.asarray(values[channel], "<f4")
                    out += block("VDAT", struct.pack("<8I", number, line, point, data.size, k, *starts) + bytes(8)
                                 + data.tobytes())
                numbers = np.asarray([extra[e] for e in curves["extras"]], "<f8")
                out += block("XDAT", struct.pack("<IIII", number, line, point, numbers.size) + numbers.tobytes())
    for k, (kind, pointer) in enumerate(pointers):
        struct.pack_into("<II4sIQ", out, ftoc_at + 32 + 24 * k, 0, 24, kind.encode(), 0, pointer)
    path.write_bytes(bytes(out))
    return path


NOTE = {"FastScanSize": "2e-06", "SlowScanSize": "1e-06", "XOffset": "1e-06", "YOffset": "-2e-06", "ScanAngle": "0",
        "SpringConstant": "0.5", "InvOLS": "5e-08", "ImagingMode": "0", "ZLVDTSens": "1e-06"}


def synthetic_curves(points: int = 3, lines: int = 2, missing=()) -> dict:
    data = {}
    for line in range(lines):
        for point in range(points):
            ext = np.linspace(0.0, 1e-6, 6) + 1e-8 * point           # Z sensor up to the turning point
            ret = ext[::-1]
            z = np.concatenate([ext, ret, np.full(3, ret[-1])])     # Ext, Ret, then 3 points away
            defl = np.concatenate([np.linspace(0, 5e-9, 6), np.linspace(4e-9, 0, 6), np.zeros(3)]) + 1e-9 * line
            data[(line, point)] = ({"ZSnsr": z, "Defl": defl, "Cur": np.full(z.size, 1e-10)}, (0, 6, 12),
                                   {"XLVDT": 1e-6 * point, "YLVDT": 1e-6 * line, "Seconds": 100.0 + line * points + point})
    return {"points": points, "lines": lines, "parts": "Ext;Ret;Away;", "channels": ["Defl", "Cur", "ZSnsr"],
            "extras": ["XLVDT", "YLVDT", "Seconds"], "data": data, "missing": missing}


class SyntheticArdf(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)

    def tearDown(self):
        self._folder.cleanup()

    def test_map_placed_by_each_curves_line_and_point(self):
        image = np.arange(6, dtype=float).reshape(2, 3) * 1e-9  # (line 0 first)
        path = write_ardf(self.folder / "map.ARDF", NOTE, {"MapHeight": image}, synthetic_curves())
        self.assertIs(detect_reader(path), AsylumArdfReader)
        maps, grid = load_file(path)
        self.assertIsInstance(maps, ImageData)
        np.testing.assert_allclose(maps.channel("MapHeight").data, image[::-1])  # (line 0: the bottom one)
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape[:2], (2, 3))
        self.assertEqual({c.label for c in grid.channels},
                         {f"{n} ({d})" for n in ("Defl", "Cur", "Force") for d in ("forward", "backward")})
        defl = grid.channel("Defl", "forward").data
        # the deflection at the start of the approach: 1e-9 × line — row 0 (top) is line 1
        np.testing.assert_allclose(defl[:, :, 0][:, 0], [1e-9, 0.0], atol=1e-15)
        force = grid.channel("Force", "forward").data
        np.testing.assert_allclose(force, defl * 0.5, equal_nan=True)  # (Defl × SpringConstant)
        x_sensor = next(c for c in grid.parameters if c.name == "X sensor").data
        np.testing.assert_allclose(x_sensor[0], [0.0, 1e-6, 2e-6])  # (snake order undone: columns left to right)
        time = next(c for c in grid.parameters if c.name == "Time").data
        self.assertEqual(float(np.nanmin(time)), 0.0)
        # positions: the scan size from the first point to the last, around the offset
        np.testing.assert_allclose(grid.positions[1, :, 0], [0.0, 1e-6, 2e-6], atol=1e-15)
        np.testing.assert_allclose(grid.positions[:, 0, 1], [-1.5e-6, -2.5e-6], atol=1e-15)
        self.assertIs(grid.topography, maps)

    def test_line_never_measured(self):
        path = write_ardf(self.folder / "stopped.ARDF", NOTE, None, synthetic_curves(missing=(1,)))
        (grid,) = load_file(path)
        defl = grid.channel("Defl", "forward").data
        self.assertTrue(np.isnan(defl[0]).all())  # (line 1, the top row: never measured)
        self.assertTrue(np.isfinite(defl[1]).any())
        self.assertIn("3 curves", grid.info["Map"])  # (the 3 of line 0)

    def test_images_only_and_damaged(self):
        path = write_ardf(self.folder / "maps.ARDF", NOTE, {"MapAdhesion": np.ones((2, 2)) * 1e-9}, None)
        (image,) = load_file(path)
        self.assertEqual((image.channels[0].name, image.channels[0].unit), ("MapAdhesion", "N"))
        cut = self.folder / "cut.ARDF"
        cut.write_bytes(path.read_bytes()[:300])
        with self.assertRaises(ReaderError):
            load_file(cut)


@unittest.skipUnless(REAL.exists(), "ARDF example not available")
class RealArdf(unittest.TestCase):
    def test_images_and_curves_agree(self):
        maps, grid = load_file(REAL)
        self.assertEqual([(c.name, c.unit) for c in maps.channels], [("MapHeight", "m"), ("MapAdhesion", "N")])
        self.assertEqual(grid.shape[:2], (4, 4))
        self.assertEqual((grid.sweep.name, grid.sweep.unit), ("Z sensor", "m"))
        self.assertIn("Force (forward)", grid.channel_labels())
        # the height map is −(Z sensor at the turning point): the highest Z each approach reached, cell by cell
        zsensor = grid.sweep.values
        defl = grid.channel("Defl", "forward").data
        reached = np.array([[zsensor[np.nonzero(np.isfinite(defl[r, c]))[0][-1]] for c in range(4)] for r in range(4)])
        height = maps.channel("MapHeight").data
        self.assertGreater(np.corrcoef(height.ravel(), -reached.ravel())[0, 1], 0.99)
        self.assertLess(float(np.max(np.abs(height + reached))), 3e-9)

    def test_orientation_from_the_stored_positions(self):
        _, grid = load_file(REAL)
        x_sensor = next(c for c in grid.parameters if c.name == "X sensor").data
        y_sensor = next(c for c in grid.parameters if c.name == "Y sensor").data
        self.assertTrue((np.diff(x_sensor, axis=1) > 3e-7).all())   # (columns left to right)
        self.assertTrue((np.diff(y_sensor, axis=0) < -3e-7).all())  # (row 0: the top, the highest Y)
        span = grid.positions[0, -1, 0] - grid.positions[0, 0, 0]
        self.assertAlmostEqual(span, 1e-6)                          # (FastScanSize from the first point to the last)
        self.assertAlmostEqual(float(x_sensor[0, -1] - x_sensor[0, 0]), 1e-6, delta=2e-9)
        self.assertAlmostEqual(grid.x_offset, 1.7553e-6)
        self.assertEqual(grid.info["Spring constant"], (0.83236, "N/m"))


if __name__ == "__main__":
    unittest.main()
