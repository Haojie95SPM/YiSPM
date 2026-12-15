# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the RHK SM4 reader: a small synthetic file, and the real example files ("Real file examples/RHK SM4", from
open-source projects' test data, see SOURCE.md there)."""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

import yispm.io.rhk  # noqa: F401  (registers the reader)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import detect_reader, load_file
from yispm.io.rhk.sm4 import RHKSM4Reader

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "RHK SM4"


def _strings(texts: list[str]) -> bytes:
    return b"".join(struct.pack("<H", len(t)) + t.encode("utf-16-le") for t in texts)


def write_sm4(path: Path, pages: list[dict]) -> Path:
    """A minimal SM4 file: each page a dict with data_type (0 image, 1 curves), raw (int32, [rows, columns] =
    [curves, points] for curves), scales, offsets, strings (label, ..., units), scan, places (curves)."""
    body = bytearray()
    base = 58 + 12  # the file header and its one object

    def put(data: bytes) -> int:
        offset = base + len(body)
        body.extend(data)
        return offset

    entries = []
    for page in pages:
        raw = np.asarray(page["raw"], dtype="<i4")
        rows, cols = raw.shape
        data_offset = put(raw.tobytes())
        strings = page.get("strings", ["Topography", "", "", "", "", "07/18/23", "13:30:24", "m", "m", "m"])
        strings_offset = put(_strings(strings))
        objects = [(10, strings_offset, len(_strings(strings)))]
        if page.get("places") is not None:
            drift = np.zeros((rows, 7), "<f4")
            drift[:, 1:3] = page["places"]
            objects.append((8, put(drift.tobytes()), drift.nbytes))
        x_scale, y_scale, z_scale = page.get("scales", (1e-10, 1e-10, 1e-12))
        x_offset, y_offset = page.get("offsets", (0.0, 0.0))
        grid = page.get("grid", (0, 0))
        header = struct.pack("<HH", 180 + 12 * len(objects), len(strings))
        header += struct.pack("<IIIiiIIIIIIii", page.get("page_type", 1), 0, page.get("line_type", 0), 0, 0, cols,
                              rows, 0, page.get("scan", 0), 0, raw.nbytes, 0, 0)
        header += struct.pack("<11f", x_scale, y_scale, z_scale, 0.0, x_offset, y_offset, 0.0, 1e-3,
                              page.get("bias", 0.5), page.get("current", 1e-10), 0.0)
        header += struct.pack("<IIII", 0, grid[0], grid[1], len(objects)) + bytes(64)
        header += b"".join(struct.pack("<III", *o) for o in objects)
        entries.append((page.get("data_type", 0), put(header), len(header), data_offset, raw.nbytes))
    array = b"".join(bytes(16) + struct.pack("<IIII", kind, 0, 2, 0) + struct.pack("<III", 3, h, hs)
                     + struct.pack("<III", 4, d, ds) for kind, h, hs, d, ds in entries)
    array_offset = put(array)
    index_offset = put(struct.pack("<IIII", len(pages), 1, 0, 0) + struct.pack("<III", 2, array_offset, len(array)))
    head = struct.pack("<H", 36) + "STiMage 005.006 1".ljust(18).encode("utf-16-le")
    head += struct.pack("<IIIII", len(pages), 1, 12, 0, 0) + struct.pack("<III", 1, index_offset, 28)
    path.write_bytes(head + bytes(body))
    return path


class SyntheticSM4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_image_orientation_from_the_scales(self):
        raw = np.arange(12).reshape(3, 4)                 # stored: x falls along a row, y falls down the rows
        path = write_sm4(self.folder / "a.sm4", [
            {"raw": raw, "scales": (-1e-10, -2e-10, 1e-12), "offsets": (5e-9, -3e-9)},
            {"raw": raw * 2, "scales": (-1e-10, -2e-10, 1e-12), "offsets": (5e-9, -3e-9), "scan": 1,
             "strings": ["Current", "", "", "", "", "07/18/23", "13:30:24", "m", "m", "A"], "page_type": 2}])
        self.assertIs(detect_reader(path), RHKSM4Reader)
        (image,) = load_file(path)
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["Topography (forward)", "Current (backward)"])
        z = image.channel("Topography").data
        np.testing.assert_allclose(z[0], raw[0, ::-1] * 1e-12)   # the first row on top, x growing to the right
        self.assertAlmostEqual(image.x_size, 4e-10)
        self.assertAlmostEqual(image.y_size, 6e-10)
        self.assertAlmostEqual(image.x_offset, 5e-9)
        self.assertEqual(image.channel("Current").unit, "A")
        self.assertEqual(image.info["Date"], "18/07/2023 13:30:24")
        positive = write_sm4(self.folder / "b.sm4", [{"raw": raw, "scales": (1e-10, 1e-10, 1.0)}])
        np.testing.assert_allclose(load_file(positive)[0].channels[0].data, raw[::-1])  # y up the rows: flipped

    def test_curves_and_grid(self):
        curves = np.array([[0, 10, 20], [1, 11, 21]])
        strings = ["Current", "", "", "", "", "07/18/23", "13:30:24", "V", " ", "A"]
        path = write_sm4(self.folder / "c.sm4", [
            {"data_type": 1, "line_type": 7, "raw": curves, "scales": (0.5, 1.0, 1e-12), "offsets": (-0.5, 0.0),
             "strings": strings, "places": [[1e-9, 2e-9], [3e-9, 4e-9]]}])
        (spectrum,) = load_file(path)
        self.assertIsInstance(spectrum, SpectrumData)
        np.testing.assert_allclose(spectrum.x.values, [-0.5, 0.0, 0.5])
        self.assertEqual(spectrum.channel_labels(), ["Current #1", "Current #2"])
        np.testing.assert_allclose(spectrum.channels[1].data, [1e-12, 11e-12, 21e-12])
        np.testing.assert_allclose(spectrum.channels[1].position, (3e-9, 4e-9), rtol=1e-6)  # (float32 in the file)
        # a 2 × 2 grid measured from the top right, to the left, then down
        places = [[2e-9, 2e-9], [1e-9, 2e-9], [2e-9, 1e-9], [1e-9, 1e-9]]
        grid_path = write_sm4(self.folder / "g.sm4", [
            {"data_type": 1, "line_type": 7, "raw": np.arange(12).reshape(4, 3), "scales": (0.5, 1.0, 1.0),
             "offsets": (-0.5, 0.0), "strings": strings, "places": places, "grid": (2, 2), "page_type": 16}])
        (grid,) = load_file(grid_path)
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (2, 2, 3))
        np.testing.assert_allclose(grid.channels[0].data[0, 0], [3, 4, 5])   # top left: the 2nd spectrum
        np.testing.assert_allclose(grid.positions[0, 0], (1e-9, 2e-9), rtol=1e-6)


@unittest.skipUnless(REAL.exists(), "RHK SM4 real files not available")
class RealSM4Files(unittest.TestCase):
    @staticmethod
    def levelled(z):
        z = np.array(z, dtype=float)
        x = np.arange(z.shape[1])
        for row in z:
            row -= np.polyval(np.polyfit(x, row, 1), x)
        return z

    def best_lag(self, f, b, lag=10):
        inner = slice(lag, -lag)
        return max(np.corrcoef(f[:, inner].ravel(), np.roll(b, s, axis=1)[:, inner].ravel())[0, 1]
                   for s in range(-lag, lag + 1))

    def test_four_channel_image(self):
        (image,) = load_file(REAL / "test_stm_4ch.SM4")
        self.assertEqual(image.channel_labels(), ["Current (forward)", "Current (backward)", "Topography (forward)",
                                                  "Topography (backward)"])
        self.assertEqual(image.shape, (512, 512))
        self.assertAlmostEqual(image.x_size, 80e-9, delta=0.01e-9)
        self.assertAlmostEqual(image.angle, 42.0)
        current = image.channel("Current", "forward").data
        self.assertAlmostEqual(np.median(current) / image.info["Set point"][0], 1.0, delta=0.15)
        forward, backward = (self.levelled(image.channel("Topography", d).data) for d in ("forward", "backward"))
        self.assertGreater(self.best_lag(forward, backward), 0.4)          # the backward image overlays as read
        self.assertLess(self.best_lag(forward, backward[:, ::-1]), 0.1)

    def test_curves_at_their_place(self):
        (spectrum,) = load_file(REAL / "test_iv.SM4")
        self.assertEqual(len(spectrum.x), 299)
        self.assertEqual((spectrum.x.name, spectrum.x.unit), ("Bias", "V"))
        self.assertAlmostEqual(spectrum.x.values[0], -1.501, places=3)
        self.assertEqual(len(spectrum.channels), 25)                        # 5 signals × 5 curves
        self.assertEqual(spectrum.channel("DC Current #1").unit, "A")
        np.testing.assert_allclose(spectrum.position, (-26.8376e-9, 22.9515e-9), rtol=1e-4)

    def test_grid_spectroscopy_with_its_image(self):
        image, grid = load_file(REAL / "Vanadium_0179.sm4")
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (128, 128, 201))
        self.assertEqual(grid.channel_labels(), ["LIA Current", "Current"])
        self.assertIs(grid.topography, image)
        # the grid covers the image's frame, row 0 on top and x growing to the right
        self.assertAlmostEqual(grid.x_size, image.x_size, delta=0.01 * image.x_size)
        self.assertAlmostEqual(grid.x_offset, image.x_offset, delta=0.01 * image.x_size)
        self.assertGreater(grid.positions[0, 0, 1], grid.positions[-1, 0, 1])
        self.assertGreater(grid.positions[0, -1, 0], grid.positions[0, 0, 0])
        forward, backward = (self.levelled(image.channel("Topography", d).data) for d in ("forward", "backward"))
        self.assertGreater(self.best_lag(forward, backward), 0.9)


if __name__ == "__main__":
    unittest.main()
