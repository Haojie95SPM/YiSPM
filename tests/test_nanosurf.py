# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Nanosurf .nid reader on small synthetic files (layout of docs/FILE_FORMATS.md).

The real example files are checked in test_real_files.py.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402

from yispm.core import GridData, ImageData, SpectrumData  # noqa: E402
from yispm.io import ReaderError, detect_reader, load_file  # noqa: E402
from yispm.io.nanosurf.nid import NanosurfNidReader  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

LSB16 = 2e-6 / 65536  # value of one step of a 16-bit block with Dim2Range = 2 µm, Dim2Min = -1 µm


def lines(*rows) -> np.ndarray:
    """Stored lines, line 0 first (the bottom line of an image)."""
    return np.array(rows)


SCAN_INFO = [("-- Scan --", "--------"), ("Image size", "2µm"), ("Scan direction", "Up"), ("Time/Line", "600ms"),
             ("Rotation", "-45 °"), ("X-Pos", "1.5µm"), ("Y-Pos", "-2µm"), ("Date", "24-01-2008"),
             ("Time", "15:53:53"), ("-- Feedback --", "--------"), ("Setpoint", "61 %"), ("Tip voltage", "0.5 V"),
             ("-- Global --", "--------"), ("Op. mode", "Dynamic Force"), ("Cantilever type", "NCLR"),
             ("Head type", "FlexAFM")]
FRAME = {"Dim0Range": "2e-06", "Dim1Range": "1.5e-06"}


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_scaling_orientation_channels_and_a_stopped_up_scan(self):
        z = lines([0, 1, 2, 3], [10, 11, 12, 13], [20, 21, 22, 23])
        path = sf.write_nanosurf_nid(self.folder / "image.nid", [
            {"frame": "Scan forward", "raw": z, "entries": dict(FRAME, CurLine="1")},
            {"frame": "Scan forward", "raw": z, "entries": dict(FRAME, CurLine="1", Dim2Name="Phase",
                                                                 Dim2Unit="°", Dim2Range="360", Dim2Min="-180")},
            {"frame": "Scan backward", "raw": -z, "entries": dict(FRAME, CurLine="1")},
            {"frame": "2nd scan forward", "raw": z, "entries": dict(FRAME, CurLine="1", Dim2Name="Amplitude",
                                                                     Dim2Unit="V", Dim2Range="20", Dim2Min="-10")},
        ], info=SCAN_INFO)
        self.assertIs(detect_reader(path), NanosurfNidReader)
        (image,) = load_file(path)
        self.assertIsInstance(image, ImageData)
        self.assertEqual([c.label for c in image.channels],
                         ["Z-Axis (forward)", "Phase (forward)", "Z-Axis (backward)", "Amplitude (2nd scan) (forward)"])
        topo = image.channel("Z-Axis", "forward")
        self.assertEqual(topo.unit, "m")
        self.assertTrue(np.all(np.isnan(topo.data[0])))                      # the top line was not scanned (Up, CurLine 1)
        np.testing.assert_allclose(topo.data[1:], z[1::-1] * LSB16)          # line 0 at the bottom
        self.assertIn("incomplete image: 1 of 3 lines", image.info["Note"])
        phase = image.channel("Phase")
        self.assertEqual(phase.unit, "deg")
        np.testing.assert_allclose(phase.data[2, 0], (0 + 32768) / 65536 * 360 - 180)
        np.testing.assert_allclose(image.channel("Z-Axis", "backward").data[2], -z[0] * LSB16)
        self.assertAlmostEqual(image.x_size, 2e-6)
        self.assertAlmostEqual(image.y_size, 1.5e-6)
        self.assertAlmostEqual(image.x_offset, 1.5e-6)                       # X-Pos / Y-Pos without Parameters
        self.assertAlmostEqual(image.y_offset, -2e-6)
        self.assertAlmostEqual(image.angle, -45.0)
        self.assertEqual(image.info["Set point"], (61.0, "%"))
        self.assertEqual(image.info["Tip voltage"], (0.5, "V"))
        self.assertEqual(image.info["Time/line"], (0.6, "s"))
        self.assertEqual(image.info["Date"], "24/01/2008 15:53:53")
        self.assertEqual((image.info["Mode"], image.info["Cantilever"]), ("Dynamic Force", "NCLR"))
        self.assertIn("Scan", image.metadata)                                # Info tab: the header's groups
        self.assertIn("Scan forward: Phase", image.metadata["Data sets"])

    def test_down_scan_32_bit_unsigned_big_endian_and_parameters(self):
        raw = lines([0, 2**31, 2**32 - 1], [2**30, 2**30, 2**30])
        info = [(k, "Down" if k == "Scan direction" else v) for k, v in SCAN_INFO]
        sections = {"DataSet\\Parameters": {"SubSectionCount": "1", "SubSection0": "Imaging"},
                    "DataSet\\Parameters\\Imaging": {"ScanOffset": "V[1e-06,2e-06,0]*[m,m,m]",
                                                     "ScanRotation": "V[30,30,0]*[°,°,°]",
                                                     "ScanTime": "D[0.6]*[s]"}}
        path = sf.write_nanosurf_nid(self.folder / "down.nid", [
            {"frame": "Scan forward", "raw": raw, "dtype": ">u4", "sign": "Unsigned", "order": "Motorola",
             "entries": dict(FRAME, CurLine="0")}], info=info, sections=sections)
        (image,) = load_file(path)
        z = image.channels[0].data
        self.assertFalse(np.isnan(z).any())                                  # Down, CurLine 0: complete
        np.testing.assert_allclose(z[1], raw[0] / 2**32 * 2e-6 - 1e-6)
        self.assertNotIn("Note", image.info)
        self.assertAlmostEqual(image.x_offset, 1e-6)                         # ScanOffset wins over X-Pos
        self.assertAlmostEqual(image.y_offset, 2e-6)
        self.assertAlmostEqual(image.angle, 30.0)
        self.assertEqual(image.metadata["Parameters"]["Imaging"]["ScanTime"], (0.6, "s"))

    def test_stopped_down_scan(self):
        z = lines([1, 1], [2, 2], [3, 3], [4, 4])
        info = [(k, "Down" if k == "Scan direction" else v) for k, v in SCAN_INFO]
        path = sf.write_nanosurf_nid(self.folder / "stopped.nid", [
            {"frame": "Scan forward", "raw": z, "entries": dict(FRAME, CurLine="2")}], info=info)
        z = load_file(path)[0].channels[0].data
        self.assertEqual(np.isnan(z).all(axis=1).tolist(), [False, False, True, True])  # lines 0, 1: bottom


def spec_map_sections(nx: int, ny: int) -> dict:
    return {"DataSet\\SpecInfos": {"SubSectionCount": "2", "SubSection0": "SpecHeader", "SubSection1": "SpecMapTable"},
            "DataSet\\SpecInfos\\SpecHeader": {"SpecMode": "Map"},
            "DataSet\\SpecInfos\\SpecMapTable": {"Count": "1", "Map0": f"0;2e-06;0;1e-06;{nx};{ny};0;1"}}


def curve_entries(n_curves: int, points: int, starts, span: float) -> dict:
    entries = {"Dim0Name": "Z-Axis", "Dim0Unit": "m", "Dim0Min": "1e-06", "Dim0Range": "1e-06",
               "Dim1Name": "SpecPoint", "Dim1Unit": "", "Dim1Range": str(n_curves - 1), "Dim1Min": "1",
               "Dim2Name": "Deflection", "Dim2Unit": "N"}
    for i in range(n_curves):
        entries.update({f"LineDim{i}Range": str(span), f"LineDim{i}Min": str(starts[i]), f"LineDim{i}Points": str(points)})
    return entries


class SpectroscopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_one_curve_each_direction_with_its_own_points_and_range(self):
        forward = curve_entries(1, 5, [1e-6], 4e-7)
        backward = curve_entries(1, 4, [1.1e-6], 3e-7)
        path = sf.write_nanosurf_nid(self.folder / "curve.nid", [
            {"frame": "Spec forward", "raw": lines([0, 100, 200, 300, 400, 9999]), "entries": forward},
            {"frame": "Spec backward", "raw": lines([400, 300, 200, 100, 9999, 9999]), "entries": backward},
            {"frame": "Scan forward", "raw": lines([0, 1], [2, 3])},
        ], info=[("-- Spec --", "--------"), ("Mod. output", "Z-Axis")])
        image, curve = load_file(path)                                        # the image scanned with it, then the curve
        self.assertIsInstance(image, ImageData)
        self.assertIsInstance(curve, SpectrumData)
        fwd, bwd = curve.channel("Deflection", "forward"), curve.channel("Deflection", "backward")
        self.assertEqual(fwd.unit, "N")
        np.testing.assert_allclose(fwd.x, np.linspace(1e-6, 1.4e-6, 5))      # its own points: padding dropped
        np.testing.assert_allclose(fwd.data, np.array([0, 100, 200, 300, 400]) * LSB16)
        np.testing.assert_allclose(bwd.x, np.linspace(1.1e-6, 1.4e-6, 4))    # stored with Z increasing too
        np.testing.assert_allclose(bwd.data, np.array([400, 300, 200, 100]) * LSB16)
        self.assertEqual((curve.x.name, curve.x.unit), ("Z-Axis", "m"))
        self.assertIn("modulated: Z-Axis", curve.info["Spectroscopy"])

    def test_map_in_serpentine_order_with_its_topography(self):
        starts = [1e-6 + 1e-7 * i for i in range(6)]
        raw = np.array([[1000 * i] * 3 + [32000] for i in range(6)])         # curve i: 1000·i, then padding
        blocks = [{"frame": "Spec forward", "raw": raw, "entries": curve_entries(6, 3, starts, 3e-7)},
                  {"frame": "Spec backward", "raw": raw, "entries": curve_entries(6, 3, starts, 3e-7)},
                  {"frame": "Scan forward", "raw": lines([0, 1], [2, 3])}]
        path = sf.write_nanosurf_nid(self.folder / "map.nid", blocks, sections=spec_map_sections(3, 2))
        (grid,) = load_file(path)                                             # one dataset: the image is its topography
        self.assertIsInstance(grid, GridData)
        self.assertIsInstance(grid.topography, ImageData)
        self.assertEqual(grid.shape[:2], (2, 3))
        level = np.nanmean(grid.channel("Deflection", "forward").data, axis=2) / LSB16
        np.testing.assert_allclose(level, [[5000, 4000, 3000],                # the second line: right to left
                                           [0, 1000, 2000]])                  # the first line: bottom, left to right
        np.testing.assert_allclose(grid.positions[1, 0], (0.0, 0.0))          # curve 0: bottom-left (xmin, ymin)
        np.testing.assert_allclose(grid.positions[0, 2], (2e-6, 1e-6))
        self.assertAlmostEqual(grid.x_size, 3e-6)                             # 3 points 1 µm apart
        self.assertAlmostEqual(grid.y_size, 2e-6)
        self.assertAlmostEqual(grid.x_offset, 1e-6)
        self.assertAlmostEqual(grid.y_offset, 0.5e-6)
        sweep = grid.sweep.values                                             # covers every curve...
        self.assertAlmostEqual(sweep[0], 1e-6)
        self.assertAlmostEqual(sweep[-1], 1.8e-6)
        last = grid.channel("Deflection", "forward").data[0, 0]               # ...empty outside a curve's own range
        inside = (sweep >= starts[5] - 1e-12) & (sweep <= starts[5] + 3e-7 + 1e-12)
        self.assertTrue(np.all(np.isfinite(last[inside])) and np.all(np.isnan(last[~inside])))
        self.assertIn("serpentine", grid.info["Map"])

    def test_curves_without_a_map_make_a_line(self):
        raw = np.array([[10 * i] * 4 for i in range(4)])
        path = sf.write_nanosurf_nid(self.folder / "list.nid", [
            {"frame": "Spec forward", "raw": raw, "entries": curve_entries(4, 4, [1e-6] * 4, 1e-7)}])
        (line,) = load_file(path)
        self.assertIsInstance(line, GridData)
        self.assertTrue(line.is_line)
        self.assertEqual(line.shape[:2], (1, 4))
        np.testing.assert_allclose(np.nanmean(line.channels[0].data[0], axis=1) / LSB16, [0, 10, 20, 30])

    def test_thermal_tune(self):
        entries = {"Dim0Name": "Frequency", "Dim0Unit": "Hz", "Dim0Min": "0", "Dim0Range": "400",
                   "Dim2Name": "Amplitude Spectral Density", "Dim2Unit": "m/sqrt(Hz)"}
        path = sf.write_nanosurf_nid(self.folder / "thermal.nid", [
            {"frame": "Spectrum FFT", "raw": lines([0, 10, 50, 10, 0]), "entries": entries},
            {"frame": "Spectrum Fit", "raw": lines([0, 12, 48, 12, 0]), "entries": entries}],
            info=[("-- Thermal Tuning --", "--------"), ("Cantilever temperature", "40 °C"),
                  ("Frequency:", "179.8kHz"), ("Q Factor:", "1.2k"), ("Spring Constant:", "27.13 N/m")])
        (spectrum,) = load_file(path)
        self.assertIsInstance(spectrum, SpectrumData)
        self.assertEqual([c.name for c in spectrum.channels], ["Amplitude Spectral Density", "Amplitude Spectral Density fit"])
        np.testing.assert_allclose(spectrum.x.values, [0, 100, 200, 300, 400])  # first and last point included
        self.assertEqual(spectrum.channels[0].unit, "m/sqrt(Hz)")
        self.assertEqual(spectrum.info["Resonance frequency"], (179800.0, "Hz"))
        self.assertEqual(spectrum.info["Q factor"], 1200.0)
        self.assertEqual(spectrum.info["Spring constant"], (27.13, "N/m"))
        self.assertEqual(spectrum.info["Cantilever temperature"], (40.0, "°C"))


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_recognition(self):
        self.assertEqual(NanosurfNidReader.sniff(Path("a.nid"), b"[DataSet]\r\nVersion=2"), 100)
        self.assertEqual(NanosurfNidReader.sniff(Path("a.dat"), b"[DataSet]\r\nVersion=2"), 100)  # by its content
        self.assertEqual(NanosurfNidReader.sniff(Path("a.nid"), b"something else"), 25)
        self.assertEqual(NanosurfNidReader.sniff(Path("a.txt"), b"something else"), 0)

    def test_broken_files(self):
        no_data = self.folder / "header_only.nid"
        no_data.write_bytes(b"[DataSet]\r\nVersion=2\r\nGroupCount=0\r\n")
        with self.assertRaises(ReaderError):
            load_file(no_data)
        good = sf.write_nanosurf_nid(self.folder / "good.nid", [{"frame": "Scan forward", "raw": lines([0, 1], [2, 3])}])
        truncated = self.folder / "truncated.nid"
        truncated.write_bytes(good.read_bytes()[:-4])
        with self.assertRaisesRegex(ReaderError, "truncated"):
            load_file(truncated)
        results = sf.write_nanosurf_nid(self.folder / "results.nid", [{"frame": "SlopeOut00", "raw": lines([0, 1])}])
        with self.assertRaisesRegex(ReaderError, "SlopeOut00"):
            load_file(results)

    def test_other_data_sets_are_listed(self):
        path = sf.write_nanosurf_nid(self.folder / "mixed.nid", [
            {"frame": "Scan forward", "raw": lines([0, 1], [2, 3])}, {"frame": "SlopeOut00", "raw": lines([5, 6])}])
        (image,) = load_file(path)
        self.assertIn("SlopeOut00", image.info["Not shown"])
        np.testing.assert_allclose(image.channels[0].data, [[2 * LSB16, 3 * LSB16], [0, LSB16]])  # offsets right

    def test_latin_1_header(self):
        path = sf.write_nanosurf_nid(self.folder / "old.nid", [{"frame": "Scan forward", "raw": lines([0, 1], [2, 3])}],
                                     info=[("Image size", "2µm")])
        path.write_bytes(path.read_bytes().replace("2µm".encode("utf-8"), "2µm".encode("latin-1")))
        (image,) = load_file(path)
        self.assertEqual(image.metadata["Info"]["Image size"], "2µm")


class WindowTests(unittest.TestCase):
    """The datasets open in the program's windows (image, grid with its Z sweep, curves)."""

    @classmethod
    def setUpClass(cls):
        from PySide6 import QtCore, QtWidgets
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
        QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope,
                                 tempfile.mkdtemp())  # keep the user's settings untouched

    def test_force_map_window(self):
        from PySide6 import QtWidgets
        from yispm.gui.data_windows import GridWindow, create_data_window
        with tempfile.TemporaryDirectory() as folder:
            starts = [1e-6 + 1e-7 * i for i in range(6)]
            raw = np.array([[1000 * i] * 3 + [0] for i in range(6)])
            path = sf.write_nanosurf_nid(Path(folder) / "map.nid", [
                {"frame": "Spec forward", "raw": raw, "entries": curve_entries(6, 3, starts, 3e-7)},
                {"frame": "Scan forward", "raw": lines([0, 1], [2, 3])}], sections=spec_map_sections(3, 2))
            grid = load_file(path)[0]
        window = create_data_window(grid)
        try:
            self.assertIsInstance(window, GridWindow)
            window.show()
            self.app.processEvents()
            labels = [label.text() for label in window.findChildren(QtWidgets.QLabel)]
            self.assertIn("Z-Axis:", labels)                                 # the slider moves along Z
            self.assertTrue(any(b.text() == "Topography" for b in window.findChildren(QtWidgets.QPushButton)))
        finally:
            window.close()
            window.deleteLater()


if __name__ == "__main__":
    unittest.main()
