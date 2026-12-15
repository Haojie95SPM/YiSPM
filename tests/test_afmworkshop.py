# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the AFMWorkshop readers: force-distance curves (``.csv``) and maps (``.zip``) on the real example files
("Real file examples/AFMWorkshop", from the afmformats project's test data, see SOURCE.md there) and on synthetic
files; text images (``.wsf``) on synthetic files written after the format's description (no example file)."""

from __future__ import annotations

import io
import math
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

import yispm.io  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import ReaderError, UnsupportedFileError, detect_reader, load_file
from yispm.io.afmworkshop.force import AFMWorkshopCurveReader, AFMWorkshopMapReader
from yispm.io.afmworkshop.wsf import WSFReader
from yispm.processing.nanomechanics import header_value

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "AFMWorkshop"
SINGLE_2018 = "fmt-afm-workshop-fd_single_2018-08-01_13.06.09.csv"
SINGLE_2020 = "fmt-afm-workshop-fd_single_2020-02-14_13.41.25.csv"
SINGLE_V4 = "fmt-afm-workshop-fd_single_2021-01-15.csv"
MAP = "fmt-afm-workshop-fd_mapping_16_2018-08-01_13.07.zip"


def curve_text(point: int = 1, x: float = 25.0, y: float = 25.0, mode: str = "Single", calibration=None,
               n: int = 6, shift: float = 0.0) -> str:
    """A curve file after the layout of the real ones (version 4 header when ``calibration`` = (gain, k))."""
    lines = ["Force-Distance Curve"]
    lines += ["Software Version:\t4.0.0.62"] if calibration else ["File Format:\t3"]
    lines += ["", "Date:\t15 January 2021", "Time:\t1:02:03 PM", f"Mode:\t{mode}", f"Point:\t{point}",
              f"X, um:\t{x:.6f}", f"Y, um:\t{y:.6f}"]
    if calibration:
        lines += [f"Light Lever Gain, mV/nm:\t{calibration[0]:.6f}", f"Force Constant, nN/nm:\t{calibration[1]:.6f}",
                  "Z Rate, nm/s:\t500.000000"]
    lines += ["", "Extend Z-Sense(nm),Extend T-B(V),Retract Z-Sense(nm),Retract T-B(V)"]
    z = 1000.0 + 10.0 * np.arange(n)
    for k in range(n):
        lines.append(f"{z[k]:.4f},{0.1 * k + shift:.4f},{z[n - 1 - k]:.4f},{0.2 * (n - 1 - k) + shift:.4f}")
    return "\r\n".join(lines) + "\r\n\r\n"


class RealCurveFiles(unittest.TestCase):
    @unittest.skipUnless(REAL.exists(), "AFMWorkshop real files not available")
    def test_single_curves(self):
        for name, signal, unit in ((SINGLE_2018, "Deflection", "V"), (SINGLE_2020, "Force", "N"),
                                   (SINGLE_V4, "Deflection", "V")):
            with self.subTest(file=name):
                self.assertIs(detect_reader(REAL / name), AFMWorkshopCurveReader)
                curve = load_file(REAL / name)[0]
                self.assertIsInstance(curve, SpectrumData)
                self.assertEqual(curve.channel_labels(), [f"{signal} (forward)", f"{signal} (backward)"])
                self.assertEqual({c.unit for c in curve.channels}, {unit})
                self.assertEqual((curve.x.name, curve.x.unit), ("Z sensor", "m"))
                self.assertTrue(all(c.x is None for c in curve.channels))  # (the retract on the extend's Z)
                self.assertGreater(np.diff(curve.x.values).min(), 0)  # (the extend: Z sensor increasing)

    @unittest.skipUnless(REAL.exists(), "AFMWorkshop real files not available")
    def test_values_header_and_retract_order(self):
        curve = load_file(REAL / SINGLE_2018)[0]
        self.assertAlmostEqual(curve.x.values[0], 13843.58e-9)
        self.assertAlmostEqual(curve.x.values[-1], 14355.68e-9)
        extend, retract = (curve.channel("Deflection", d).data for d in ("forward", "backward"))
        self.assertAlmostEqual(extend[0], 0.6861)  # (first row of the file)
        self.assertAlmostEqual(retract[-1], 1.2196)  # (the retract's first row: at the turning point, 14355.68 nm)
        self.assertAlmostEqual(retract[0], 0.6860)  # (its last row: back at 13843.58 nm)
        np.testing.assert_allclose(curve.position, (25e-6, 25e-6))
        self.assertEqual(curve.info["Date"], "01/08/2018 13:06:09")
        self.assertIn("default 1", curve.info["Calibration"])
        force = load_file(REAL / SINGLE_2020)[0]
        self.assertAlmostEqual(force.channel("Force", "forward").data[0], 1276.4373e-9)
        np.testing.assert_allclose(force.position, (25e-6, 40e-6))
        self.assertNotIn("Calibration", force.info)

    @unittest.skipUnless(REAL.exists(), "AFMWorkshop real files not available")
    def test_version_4_header_with_default_calibration(self):
        curve = load_file(REAL / SINGLE_V4)[0]
        self.assertEqual(curve.info["Software"], "version 4.0.0.62")
        self.assertEqual(curve.info["Date"], "15/01/2021 13:11:45")
        self.assertAlmostEqual(curve.info["Z rate"][0], 500e-9)
        self.assertNotIn("Spring constant", curve.info)  # (1 nN/nm: the software's default, not a calibration)
        self.assertEqual(curve.metadata["Header"]["Force Constant"], "1.000000 nN/nm")
        # the nanomechanical tools do not take the default for a spring constant
        self.assertTrue(math.isnan(header_value(curve.info, curve.metadata, ("force", "constant"), ("N/m",))))

    @unittest.skipUnless(REAL.exists(), "AFMWorkshop real files not available")
    def test_map_archive(self):
        self.assertIs(detect_reader(REAL / MAP), AFMWorkshopMapReader)
        grid = load_file(REAL / MAP)[0]
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape[:2], (4, 4))
        self.assertEqual(grid.channel_labels(), ["Deflection (forward)", "Deflection (backward)"])
        self.assertEqual((grid.sweep.name, grid.sweep.unit), ("Z sensor", "m"))
        # point 1 at (1, 2) µm: bottom-left; point 16 at (20, 21) µm: top-right
        np.testing.assert_allclose(grid.positions[3, 0], (1e-6, 2e-6))
        np.testing.assert_allclose(grid.positions[0, 3], (20e-6, 21e-6))
        self.assertAlmostEqual(grid.x_offset, 10.5e-6)
        self.assertAlmostEqual(grid.x_size, 4 * 19e-6 / 3)
        self.assertIn("4 × 4 points, 16 curves", grid.info["Map"])
        # the curve of point 1 at its place: its first extend value (13761.9288 nm) only there
        first = load_file(REAL / MAP)[0].channel("Deflection", "forward").data
        self.assertTrue(np.isfinite(first[3, 0, 0]))
        self.assertTrue(np.isnan(first[0, 3, 0]))


class SyntheticCurveFiles(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)

    def tearDown(self):
        self._folder.cleanup()

    def test_calibration_in_the_info(self):
        path = self.folder / "FD Curve, Single, 13_02_03, 15.01.2021.csv"
        path.write_text(curve_text(calibration=(20.0, 0.5)), encoding="utf-8")
        curve = load_file(path)[0]
        self.assertEqual(curve.info["Spring constant"], (0.5, "N/m"))
        self.assertAlmostEqual(curve.info["Deflection sensitivity"][0], 5e-8)  # (1 / 20 mV/nm = 50 nm/V)
        self.assertNotIn("Calibration", curve.info)
        self.assertEqual(header_value(curve.info, curve.metadata, ("spring", "constant"), ("N/m",)), 0.5)
        self.assertEqual(curve.info["Date"], "15/01/2021 13:02:03")

    def test_retract_on_its_own_z_when_it_differs(self):
        text = curve_text().replace("0.0000,1050.0000,", "0.0000,1049.0000,")  # (the retract's first Z changed)
        path = self.folder / "curve.csv"
        path.write_text(text, encoding="utf-8")
        curve = load_file(path)[0]
        retract = curve.channel("Deflection", "backward")
        self.assertIsNotNone(retract.x)
        self.assertAlmostEqual(retract.x[0], 1049e-9)

    def test_not_a_curve_file(self):
        path = self.folder / "table.csv"
        path.write_text("a,b\n1,2\n", encoding="utf-8")
        self.assertIsNot(detect_reader(path), AFMWorkshopCurveReader)

    def _archive(self, members: dict[str, str], name: str = "map.zip") -> Path:
        path = self.folder / name
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for member, text in members.items():
                archive.writestr(member, text)
        return path

    def test_map_in_folders_with_extras_and_a_missing_point(self):
        members = {"map/": "", "__MACOSX/map/._p1.csv": "junk", "map/readme.txt": "notes"}
        k = 0
        for row in range(3):  # serpentine from the bottom-left, 3 × 2 points 0.5 µm apart; point 6 never measured
            for col in (range(3) if row % 2 == 0 else range(2, -1, -1)):
                k += 1
                if row < 2 and k < 6:
                    members[f"map/FD Curve, Mapping, Point {k:02d}, 10_00_{k:02d}, 01.02.2022.csv"] = curve_text(
                        k, 10 + 0.5 * col, 20 + 0.5 * row, "Mapping", shift=k)
        path = self._archive(members)
        self.assertIs(detect_reader(path), AFMWorkshopMapReader)
        grid = load_file(path)[0]
        self.assertEqual(grid.shape[:2], (2, 3))
        data = grid.channel("Deflection", "forward").data
        # bottom row (Y = 20 µm): points 1, 2, 3 left to right; top row: points 6 (missing), 5, 4 right to left
        np.testing.assert_allclose(data[1, :, 0], [1, 2, 3])
        np.testing.assert_allclose(data[0, 1:, 0], [5, 4])
        self.assertTrue(np.isnan(data[0, 0]).all())
        np.testing.assert_allclose(grid.positions[0, 2], (11e-6, 20.5e-6))
        self.assertTrue(np.isnan(grid.positions[0, 0]).all())

    def test_map_of_one_row_is_a_line(self):
        path = self._archive({f"p{k}.csv": curve_text(k, 1.0 + k, 5.0, "Mapping") for k in range(1, 5)})
        line = load_file(path)[0]
        self.assertIsInstance(line, GridData)
        self.assertTrue(line.is_line)
        self.assertEqual(line.shape[1], 4)
        self.assertAlmostEqual(line.x_size, 3e-6)

    def test_archives_that_are_not_maps(self):
        other = self._archive({"a.txt": "hello"}, "other.zip")
        self.assertIs(detect_reader(other), AFMWorkshopMapReader)  # (the only reader of .zip: it says why not)
        with self.assertRaises(ReaderError) as error:
            load_file(other)
        self.assertIn("No force-distance curve", str(error.exception))
        table = self._archive({"t.csv": "a,b\n1,2\n"}, "table.zip")
        with self.assertRaises(UnsupportedFileError):
            load_file(table)
        buffer = io.BytesIO()
        np.savez(buffer, a=np.arange(3))
        npz = self.folder / "arrays.npz"
        npz.write_bytes(buffer.getvalue())
        self.assertIsNot(detect_reader(npz), AFMWorkshopMapReader)


class SyntheticTextImages(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)

    def tearDown(self):
        self._folder.cleanup()

    def write(self, header: str, rows: list[list[float]], end: str = "\r\n") -> Path:
        body = end.join(" ".join(f"{v:g}" for v in row) for row in rows)
        path = self.folder / "image.wsf"
        path.write_bytes((f"C:\\Data\\image.wsf{end}{end}" + header.replace("\n", end) + end + end + body + end)
                         .encode("latin-1"))
        return path

    def test_topography_in_nm(self):
        rows = [[0, 1, 2], [3, 4, 5]]
        path = self.write("Pixels in X: 3\nLines in Y: 2\nX Range: 1.5\nY Range: 1.0\nDisplay Type: Z_DRIVE", rows)
        self.assertIs(detect_reader(path), WSFReader)
        image = load_file(path)[0]
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channels[0].name, "Z drive")
        self.assertEqual(image.channels[0].unit, "m")
        np.testing.assert_allclose(image.channels[0].data, np.array(rows) * 1e-9)  # (first row on top, as written)
        self.assertAlmostEqual(image.x_size, 1.5e-6)
        self.assertAlmostEqual(image.y_size, 1.0e-6)
        self.assertEqual(image.info["Saved as"], "C:\\Data\\image.wsf")

    def test_units_and_other_channels(self):
        header = "Pixels in X: 2\nLines in Y: 2\nX Range (nm): 500\nY Range (nm): 500\nDisplay Type: Z_PHASE"
        image = load_file(self.write(header, [[1, 2], [3, 4]], end="\r"))[0]
        self.assertEqual((image.channels[0].name, image.channels[0].unit), ("Phase", "V"))  # (mV without Units)
        self.assertAlmostEqual(image.channels[0].data[0, 0], 1e-3)
        self.assertAlmostEqual(image.x_size, 500e-9)
        image = load_file(self.write(header + "\nUnits: deg", [[1, 2], [3, 4]]))[0]
        self.assertEqual(image.channels[0].unit, "deg")

    def test_incomplete_and_damaged(self):
        header = "Pixels in X: 3\nLines in Y: 2\nX Range: 1\nY Range: 1\nDisplay Type: Z_SENSE"
        image = load_file(self.write(header, [[1, 2, 3], [4]]))[0]
        self.assertTrue(np.isnan(image.channels[0].data[1, 1:]).all())
        self.assertIn("incomplete", image.info["Note"])
        with self.assertRaises(ReaderError):
            load_file(self.write("Pixels in X: 3\nLines in Y: 2\nDisplay Type: Z_SENSE", [[1, 2, 3]]))


if __name__ == "__main__":
    unittest.main()
