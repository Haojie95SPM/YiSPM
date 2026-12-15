# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the flat-file reader (``*_flat``) on synthetic files written after the format's layout (no real flat file
was available), and against the result-file reader: a real ``*_mtrx`` image written again as a flat file must read the
same."""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

import yispm.io.omicron  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import ReaderError, detect_reader, load_file
from yispm.io.omicron.flat import OmicronFlatReader
from yispm.io.omicron.layout import Pass, interval_passes, unravel
from yispm.io.omicron.matrix import load_experiment, parameter_files, read_data_file

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "Omicron MATRIX"
LINEAR = ("TFF_Linear1D", {"Offset": 0.0, "Factor": 1e9})  # raw / 1e9: raw counts in nm (or nA...)


def text(value: str) -> bytes:
    return struct.pack("<I", len(value)) + value.encode("utf-16-le")


def axis(name: str, parent: str, unit: str, clocks: int, start: float, step: float, mirrored: bool,
         tables: list[tuple[str, list[tuple[int, int, int]]]] = ()) -> dict:
    return {"name": name, "parent": parent, "unit": unit, "clocks": clocks, "start": start, "step": step,
            "mirrored": mirrored, "tables": list(tables)}


def write_flat(path: Path, axes: list[dict], channel: str, unit: str, raw: np.ndarray, intended: int | None = None,
               transfer=LINEAR, views=(3,), places=(), parameters=None, run=3, scan=1, created=1_600_000_000) -> Path:
    """A flat file after the layout of :mod:`yispm.io.omicron.flat`."""
    out = bytearray(b"FLAT0100")
    out += struct.pack("<I", len(axes))
    for a in axes:
        out += text(a["name"]) + text(a["parent"]) + text(a["unit"])
        out += struct.pack("<Iiiddi", a["clocks"], 0, 1, a["start"], a["step"], int(a["mirrored"]))
        out += struct.pack("<I", len(a["tables"]))
        for name, intervals in a["tables"]:
            out += text(name) + struct.pack("<I", len(intervals))
            for interval in intervals:
                out += struct.pack("<iii", *interval)
    out += text(channel) + text(transfer[0]) + text(unit)
    out += struct.pack("<I", len(transfer[1]))
    for name, value in transfer[1].items():
        out += text(name) + struct.pack("<d", value)
    out += struct.pack("<I", len(views)) + b"".join(struct.pack("<I", v) for v in views)
    out += struct.pack("<Q", created) + text("")
    raw = np.asarray(raw, dtype="<i4")
    out += struct.pack("<II", len(raw) if intended is None else intended, len(raw)) + raw.tobytes()
    out += struct.pack("<I", len(places)) + b"".join(struct.pack("<dd", *p) for p in places)
    for value in ("Default", "V1.0", "", "", "MATRIX V3.1-1", "MATRIX V3.1-1", "user", "account",
                  "C:\\data\\test_0001.mtrx"):
        out += text(value)
    out += struct.pack("<II", run, scan)
    parameters = parameters or {}
    out += struct.pack("<I", len(parameters))
    for instance, group in parameters.items():
        out += text(instance) + struct.pack("<I", len(group))
        for name, (kind, unit_name, value) in group.items():
            out += text(name) + struct.pack("<I", kind) + text(unit_name) + text(value)
    out += struct.pack("<I", 1) + text("Deployment") + struct.pack("<I", 1) + text("Host") + text("lab")
    path.write_bytes(bytes(out))
    return path


SCANNER = {"XYScanner": {"Width": (2, "Meter", "4e-09"), "Height": (2, "Meter", "3e-09"),
                         "X_Offset": (2, "Meter", "1e-08"), "Y_Offset": (2, "Meter", "-2e-08"),
                         "Angle": (2, "Degree", "0")},
           "GapVoltageControl": {"Voltage": (2, "Volt", "0.5")},
           "Regulator": {"Setpoint_1": (2, "Ampere", "1e-10")}}


class LayoutTests(unittest.TestCase):
    def test_passes_of_intervals(self):
        passes, n = interval_passes(20, True, [(1, 10, 3), (11, 20, 3)])
        self.assertEqual(n, 10)
        np.testing.assert_array_equal(passes[0].index, [0, 3, 6, 9])
        self.assertFalse(passes[0].backward)
        np.testing.assert_array_equal(passes[1].index, [9, 6, 3, 0])  # (clocks 11, 14, 17, 20 from the far end)
        self.assertTrue(passes[1].backward)
        with self.assertRaises(ReaderError):
            interval_passes(20, True, [(1, 25, 1)])

    def test_unravel_puts_points_in_forward_order(self):
        # 2 lines (Y one way) × 3 points there and back: line 0 = 0 1 2 | 5 4 3 (stored right to left)
        values = np.array([0, 1, 2, 5, 4, 3, 10, 11, 12, 15, 14, 13], dtype=float)
        x = [Pass(np.arange(3)), Pass(np.arange(3)[::-1], True)]
        blocks = unravel(values, [x, [Pass(np.arange(2))]])
        np.testing.assert_array_equal(blocks[(0, 0)], [[0, 1, 2], [10, 11, 12]])
        np.testing.assert_array_equal(blocks[(0, 1)], [[3, 4, 5], [13, 14, 15]])


class SyntheticFlatFiles(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)

    def tearDown(self):
        self._folder.cleanup()

    def test_image_up_down_forward_backward(self):
        nx, ny = 4, 3
        # the scan as measured: line k up from the bottom; each line forward then backward (right to left)
        surface = np.arange(ny * nx, dtype=float).reshape(ny, nx)  # [line from the bottom, column]
        raw = []
        for line in list(range(ny)) + list(range(ny))[::-1]:  # up, then down from the top
            raw += list(surface[line]) + list(surface[line][::-1] + 100)
        path = write_flat(self.folder / "test--3_1.Z_flat",
                          [axis("Default::XYScanner::X", "Default::XYScanner::Y", "m", 2 * nx, -2e-9, 1e-9, True),
                           axis("Default::XYScanner::Y", "", "m", 2 * ny, -1.5e-9, 1e-9, True)],
                          "Z", "m", np.array(raw), parameters=SCANNER)
        self.assertIs(detect_reader(path), OmicronFlatReader)
        image = load_file(path)[0]
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["Z up (forward)", "Z up (backward)", "Z down (forward)",
                                                  "Z down (backward)"])
        top_first = surface[::-1] * 1e-9  # (raw / 1e9 in m)
        for name in ("Z up", "Z down"):
            np.testing.assert_allclose(image.channel(name, "forward").data, top_first)
            np.testing.assert_allclose(image.channel(name, "backward").data, top_first + 100e-9)
        self.assertAlmostEqual(image.x_size, 4e-9)
        self.assertAlmostEqual(image.y_size, 3e-9)
        self.assertEqual((image.x_offset, image.y_offset), (1e-8, -2e-8))  # (the scanner's parameters)
        self.assertEqual(image.info["Bias"], (0.5, "V"))
        self.assertEqual(image.info["Set point"], (1e-10, "A"))
        self.assertEqual(image.info["Cycle"], "3_1")

    def test_stopped_image(self):
        nx, ny = 4, 3
        raw = np.arange(2 * nx * 2, dtype=float)  # two lines (forward and backward) of the up image only
        path = write_flat(self.folder / "test--3_2.Z_flat",
                          [axis("X", "Y", "m", 2 * nx, 0, 1e-9, True), axis("Y", "", "m", 2 * ny, 0, 1e-9, True)],
                          "Z", "m", raw, intended=4 * nx * ny)
        image = load_file(path)[0]
        up = image.channel("Z up", "forward").data
        self.assertTrue(np.isnan(up[0]).all())  # (the top line: never reached)
        self.assertFalse(np.isnan(up[-2:]).any())  # (the two bottom lines: measured)
        self.assertIn("incomplete measurement", image.info["Note"])
        self.assertIn("Z down (forward)", image.info["Not measured"])

    def test_curve_there_and_back_with_place(self):
        n = 5
        raw = np.array([1, 2, 3, 4, 5, 50, 40, 30, 20, 10])  # forward, then back from the end
        path = write_flat(self.folder / "test--7_1.I(V)_flat",
                          [axis("Default::Spectroscopy::V", "", "V", 2 * n, -1.0, 0.5, True)],
                          "I(V)", "A", raw, views=(5,), places=[(2e-9, 3e-9)], parameters=SCANNER)
        curve = load_file(path)[0]
        self.assertIsInstance(curve, SpectrumData)
        self.assertEqual(curve.channel_labels(), ["I (forward)", "I (backward)"])
        self.assertEqual((curve.x.name, curve.x.unit), ("Bias", "V"))
        np.testing.assert_allclose(curve.x.values, [-1.0, -0.5, 0.0, 0.5, 1.0])
        np.testing.assert_allclose(curve.channel("I", "forward").data, np.array([1, 2, 3, 4, 5]) * 1e-9)
        np.testing.assert_allclose(curve.channel("I", "backward").data, np.array([10, 20, 30, 40, 50]) * 1e-9)
        self.assertEqual(curve.position, (2e-9, 3e-9))
        self.assertIn("and back", curve.info["Sweep"])

    def test_time_curve(self):
        raw = np.arange(6)
        path = write_flat(self.folder / "test--8_1.I(t)_flat", [axis("Default::Clock2::t2", "", "s", 6, 0, 0.01,
                                                                          False)],
                          "I(t)", "A", raw, views=(9,))
        curve = load_file(path)[0]
        self.assertEqual((curve.x.name, curve.x.unit), ("Time", "s"))
        self.assertEqual(curve.channel_labels(), ["I"])

    def test_grid_with_table_sets(self):
        """Spectra at every 2nd pixel of a 6 × 4 scan, on the forward and backward lines, the sweep there and back."""
        nv, nx, ny = 3, 6, 4
        cols, rows = [0, 2, 4], [0, 2]
        # X: clocks 1, 3, 5 (pixels 0, 2, 4), then back over the same pixels: clocks 8, 10, 12 of 12 (pixels 4, 2, 0)
        tables = [("Default::XYScanner::X", [(1, 6, 2), (8, 12, 2)]), ("Default::XYScanner::Y", [(1, 4, 2)])]
        raw = []
        for row in rows:  # (the up lines measured, from the bottom)
            for backward in (False, True):
                for col in (cols[::-1] if backward else cols):  # (backward: right to left)
                    spectrum = [1000 * row + 10 * col + k + (500 if backward else 0) for k in range(nv)]
                    raw += spectrum + [v + 0.5 for v in spectrum[::-1]]  # (the sweep back: + 0.5)
        raw = np.round(np.array(raw) * 2)  # (whole numbers: raw counts; read back / 2 below)
        path = write_flat(self.folder / "grid--5_1.I(V)_flat",
                          [axis("Default::Spectroscopy::V", "Default::XYScanner::X", "V", 2 * nv, -1.0, 1.0, True,
                                tables),
                           axis("Default::XYScanner::X", "Default::XYScanner::Y", "m", 2 * nx, 0.0, 1e-9, True),
                           axis("Default::XYScanner::Y", "", "m", 2 * ny, 0.0, 1e-9, True)],
                          "I(V)", "A", raw, views=(4,), parameters=SCANNER)
        grids = load_file(path)
        self.assertEqual(len(grids), 1)
        grid = grids[0]
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.channel_labels(), ["I (forward)", "I (backward)", "I retrace (forward)",
                                                 "I retrace (backward)"])
        self.assertEqual(grid.shape, (2, 3, 3))
        np.testing.assert_allclose(grid.sweep.values, [-1.0, 0.0, 1.0])
        forward = grid.channel("I", "forward").data * 1e9 / 2
        # row 0 = the top grid line (pixel row 2 from the bottom), columns left to right
        np.testing.assert_allclose(forward[0, :, 0], [2000, 2020, 2040])
        np.testing.assert_allclose(forward[1, :, 0], [0, 20, 40])
        np.testing.assert_allclose(forward[1, 1, :], [20, 21, 22])
        back = grid.channel("I", "backward").data * 1e9 / 2
        np.testing.assert_allclose(back[1, 1, :], [20.5, 21.5, 22.5])  # (the sweep back, in the forward order)
        retrace = grid.channel("I retrace", "forward").data * 1e9 / 2
        np.testing.assert_allclose(retrace[1, :, 0], [500, 520, 540])
        # the places: pixel columns 0, 2, 4 of the frame (6 pixels of 1 nm: the X axis), around the scanner's offset
        pixel = 1e-9
        np.testing.assert_allclose(grid.positions[1, :, 0], 1e-8 - 3e-9 + (np.array(cols) + 0.5) * pixel)
        self.assertAlmostEqual(grid.x_size, 3 * 2 * pixel)

    def test_layout_not_understood_is_refused(self):
        path = write_flat(self.folder / "bad--1_1.Z_flat",
                          [axis("X", "Y", "m", 8, 0, 1e-9, True), axis("Y", "", "m", 6, 0, 1e-9, True)],
                          "Z", "m", np.zeros(10), intended=10)
        with self.assertRaises(ReaderError) as error:
            load_file(path)
        self.assertIn("not understood", str(error.exception))

    def test_other_version_and_damaged_file(self):
        path = self.folder / "old--1_1.Z_flat"
        path.write_bytes(b"FLAT0200" + bytes(40))
        with self.assertRaises(ReaderError) as error:
            load_file(path)
        self.assertIn("0100", str(error.exception))
        good = write_flat(self.folder / "cut--1_1.Z_flat",
                          [axis("X", "Y", "m", 8, 0, 1e-9, True), axis("Y", "", "m", 6, 0, 1e-9, True)],
                          "Z", "m", np.zeros(24))
        good.write_bytes(good.read_bytes()[:150])
        with self.assertRaises(ReaderError):
            load_file(good)


@unittest.skipUnless(REAL.exists(), "Omicron MATRIX real files not available")
class AgainstResultFiles(unittest.TestCase):
    def test_a_result_file_image_written_as_a_flat_file_reads_the_same(self):
        source = REAL / "2015May26-125631--1_1.Z_mtrx"
        matrix_image = load_file(source)[0]
        data = read_data_file(source)
        experiment = load_experiment(parameter_files(source)[0])
        index = experiment.saved(source.name, "Z", data.time)
        signal, (fast, slow) = experiment.definitions(data.key, index).chain(data.key)
        with tempfile.TemporaryDirectory() as folder:
            path = write_flat(Path(folder) / "2015May26-125631--1_1.Z_flat",
                              [axis(fast.name, slow.name, "m", fast.length, 0.0, 50e-9 / 300, fast.mirrored),
                               axis(slow.name, "", "m", slow.length, 0.0, 50e-9 / 300, slow.mirrored)],
                              "Z", signal.unit, data.raw, intended=data.intended, transfer=signal.transfer)
            flat_image = load_file(path)[0]
        self.assertEqual(flat_image.channel_labels(), matrix_image.channel_labels())
        for a, b in zip(flat_image.channels, matrix_image.channels):
            np.testing.assert_array_equal(a.data, b.data)
        self.assertAlmostEqual(flat_image.x_size, matrix_image.x_size)


if __name__ == "__main__":
    unittest.main()
