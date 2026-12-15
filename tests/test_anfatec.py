# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the readers of the Anfatec SXM software (``yispm/io/anfatec``): a scan's parameter file with its ``.int``
images, grid spectroscopy (``_Matrix.dat``) and single spectra — small synthetic files, and the real example files
("Real file examples/Anfatec", see SOURCE.md there)."""

from __future__ import annotations

import math
import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

import yispm.io  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import detect_reader, load_file
from yispm.io.anfatec.header import caption_parts, find_header, parse, scan_info, unit_from_name
from yispm.io.anfatec.scan import AnfatecScanReader, spectroscopy_caption
from yispm.io.anfatec.spectra import AnfatecGridReader, AnfatecSpectrumReader, grid_shape, orient
from yispm.processing.force_deconvolution import cantilever_from_header, frequency_shift_curves

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "Anfatec"
NM = 1e-9


def parameter_file(blocks: str, xres=4, yres=3, unit="µm", size=(2.0, 1.5), centre=(0.5, -0.25), angle=0.0,
                   extra: str = "") -> bytes:
    """A parameter file as the program writes it (cp1252: µ, °)."""
    text = ("\r\n;ANFATEC Parameterfile\r\n\r\nVersion : 1.12\r\nDate : 4/20/2018\r\nTime : 7:57:13 PM\r\n"
            "UserName : Supervisor\r\n\r\nSetPoint         :  5.0E-0010\r\nSetPointPhysUnit : A\r\n"
            "FeedBackModus    : STM2\r\nBias             : -1200.000\r\nBiasPhysUnit     : mV\r\n\r\n"
            f"XScanRange : {size[0]}\r\nYScanRange : {size[1]}\r\nXPhysUnit  : {unit}\r\nYPhysUnit  : {unit}\r\n"
            f"Speed      :  2.000 ; lines/sec\r\nAngle      : {angle}\r\nxPixel     :    {xres}\r\n"
            f"yPixel     :    {yres}\r\nyCenter    : {centre[1]}\r\nxCenter    : {centre[0]}\r\n"
            "dzdx       : dz/dx=0.000°\r\n" + extra + "\r\n" + blocks + "\r\n;(at 2025/05/08 14:58:48): Completed scan\r\n")
    return text.encode("cp1252")


def file_block(name: str, caption: str, scale: float, unit: str, offset: float = 0.0, extra: str = "") -> str:
    return (f"FileDescBegin\r\nFileName : {name}\r\nCaption  : {caption}\r\nScale    : {scale:.14E}\r\n"
            f"PhysUnit : {unit}\r\n{extra}Offset   : {offset:.14E}\r\nFileDescEnd\r\n\r\n")


def matrix_block(name: str, caption: str) -> str:
    return (f"FileDescBegin\r\nFileName : {name}\r\nCaption  : {caption}\r\nHeaderCols : 3\r\nHeaderRows : 2\r\n"
            "Delays 1/Aqu/3/4/dead: 0.003/0.0079872/1.5E-5/1.5E-5/0\r\nFileDescEnd\r\n\r\n")


def matrix_text(xs, ys, bias_mv, values, units=("s", "nm", "mV")) -> str:
    """A grid spectroscopy file: values[sweep][point]."""
    lines = ["\t".join(["time", "dz", "Bias"] + [f"{x:.5E}" for x in xs]),
             "\t".join(list(units) + [f"{y:.5E}" for y in ys])]
    for k, bias in enumerate(bias_mv):
        lines.append("\t".join([f"{0.008 * (k + 1):.5E}", "0.00000E+00", f"{bias:.5E}"]
                               + [f"{v:.5E}" for v in values[k]]))
    return "\n".join(lines) + "\n"


class AnfatecTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_int(self, name: str, raw) -> None:
        (self.folder / name).write_bytes(np.asarray(raw, "<i4").tobytes())


class HeaderTests(AnfatecTestCase):
    def test_fields_notes_blocks_and_comments(self):
        header = parse(parameter_file(file_block("a.int", "TopoFwd", 1e-6, "nm")
                                      + "FileDesc2Begin\r\nFileName : s.int\r\nBytesPerPixel : 8\r\nFileDesc2End\r\n"
                                      + "AFMSpectrumDescBegin\r\nFileName : o.txt\r\nTime: 30 ; sec\r\n"
                                        "AFMSpectrumDescEnd\r\n").decode("cp1252"))
        self.assertEqual(header.fields["Time"], "7:57:13 PM")          # (split at the first colon only)
        self.assertEqual(header.fields["Speed"], "2.000")
        self.assertEqual(header.notes["Speed"], "lines/sec")           # (the comment after the value)
        self.assertEqual(header.fields["XPhysUnit"], "µm")
        self.assertEqual(header.fields["dzdx"], "dz/dx=0.000°")
        self.assertEqual(header.files, [{"FileName": "a.int", "Caption": "TopoFwd", "Scale": "1.00000000000000E-06",
                                         "PhysUnit": "nm", "Offset": "0.00000000000000E+00"}])
        self.assertEqual(header.spectrograms[0]["BytesPerPixel"], "8")
        self.assertEqual(header.spectra[0]["Time"], "30")
        self.assertIn("(at 2025/05/08 14:58:48): Completed scan", header.comments)
        self.assertNotIn("FileName", header.fields)                    # (the blocks' keys stay in the blocks)

    def test_captions_and_units_from_names(self):
        self.assertEqual(caption_parts("TopoFwd"), ("Topo", "forward"))
        self.assertEqual(caption_parts("Sweep PiFMBwd"), ("Sweep PiFM", "backward"))
        self.assertEqual(caption_parts("ScanSensor-XFwd"), ("ScanSensor-X", "forward"))
        self.assertEqual(caption_parts("Df"), ("Df", ""))
        self.assertEqual(spectroscopy_caption("X(U)-It_to_PC(100/100)"), ("X(U)", "It_to_PC", 100, 100))
        self.assertEqual(spectroscopy_caption("X(U) CL-It(10/20)"), ("X(U) CL", "It", 10, 20))
        self.assertEqual(spectroscopy_caption("X(t) z-Step-T-B(5/5)"), ("X(t) z-Step", "T-B", 5, 5))
        self.assertEqual(spectroscopy_caption("X(z)-Df(1/1)"), ("X(z)", "Df", 1, 1))
        self.assertIsNone(spectroscopy_caption("TopoFwd"))
        for name, unit in (("Df", "Hz"), ("df", "Hz"), ("Frequency Shift", "Hz"), ("It_to_PC", "A"), ("It", "A"),
                           ("I", "A"), ("Topo", "nm"), ("Amplitude", "V"), ("T-B", "V"), ("Phase", "°"),
                           ("Lia1R", "")):
            self.assertEqual(unit_from_name(name), unit, name)

    def test_info(self):
        info = scan_info(parse(parameter_file("", extra="dncFreq          : 259216.703\r\nCantilever Q     :  295.9\r\n"
                                                        "LockInFreq : 23803.10\r\nLockInFreqPhysUnit : Hz\r\n")
                               .decode("cp1252")))
        self.assertEqual(info["Date"], "20/04/2018 19:57:13")            # (month/day/year, 12-hour clock)
        self.assertEqual(info["Mode"], "STM2")
        self.assertAlmostEqual(info["Bias"][0], -1.2)
        self.assertEqual(info["Bias"][1], "V")
        self.assertEqual(info["Set point"], (5e-10, "A"))
        self.assertEqual(info["Line rate"], (2.0, "Hz"))
        self.assertEqual(info["Lock-in frequency"], (23803.1, "Hz"))
        self.assertEqual(info["Q factor"], 295.9)
        found = cantilever_from_header(ImageData(name="x", source_path=Path("x"), source_format="", info=info,
                                                 x_size=1.0, y_size=1.0))
        self.assertAlmostEqual(found["f0"], 259216.703)                   # (for the frequency shift deconvolution)


class ScanTests(AnfatecTestCase):
    def test_images_scaled_oriented_and_framed(self):
        rows = np.arange(12).reshape(3, 4) * 1000                       # stored rows: the top one first
        self.write_int("s00TopoFwd.int", rows)
        self.write_int("s00TopoBwd.int", rows + 7)
        self.write_int("s00DfFwd.int", -rows)
        path = self.folder / "s00.txt"
        path.write_bytes(parameter_file(file_block("s00TopoFwd.int", "TopoFwd", -2e-6, "nm")
                                        + file_block("S00TOPOBWD.INT", "TopoBwd", -2e-6, "nm")   # (any letter case)
                                        + file_block("s00DfFwd.int", "DfFwd", 0.01, "Hz", offset=-5.0)
                                        + matrix_block("s00It_Matrix.dat", "X(U)-It(10/10)"), angle=-20.0))
        self.assertIs(detect_reader(path), AnfatecScanReader)
        (image,) = load_file(path)
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["Topo (forward)", "Topo (backward)", "Df (forward)"])
        topo = image.channel("Topo", "forward")
        self.assertEqual(topo.unit, "m")
        np.testing.assert_allclose(topo.data, rows * -2e-6 * NM)          # (the first stored row on top)
        np.testing.assert_allclose(image.channel("Topo", "backward").data, (rows + 7) * -2e-6 * NM)  # (as stored)
        df = image.channel("Df")
        self.assertEqual(df.unit, "Hz")
        np.testing.assert_allclose(df.data, -rows * 0.01 - 5.0)           # raw × Scale + Offset
        self.assertAlmostEqual(image.x_size, 2e-6)
        self.assertAlmostEqual(image.y_size, 1.5e-6)
        self.assertAlmostEqual(image.x_offset, 0.5e-6)
        self.assertAlmostEqual(image.y_offset, -0.25e-6)
        self.assertEqual(image.angle, -20.0)
        self.assertEqual(image.info["Date"], "20/04/2018 19:57:13")
        self.assertIn("X(U), 10 × 10 points: It", image.info["Grid spectroscopy"])
        self.assertIn("Header", image.metadata)

    def test_stopped_scan_missing_files_and_nanometres(self):
        self.write_int("b00TopoFwd.int", np.arange(8))                   # two of three lines
        path = self.folder / "b00.txt"
        path.write_bytes(parameter_file(file_block("b00TopoFwd.int", "TopoFwd", 1.0, "nm")
                                        + file_block("b00TopoBwd.int", "TopoBwd", 1.0, "nm"), unit="nm",
                                        size=(5.0, 5.0)))
        (image,) = load_file(path)
        z = image.channels[0].data
        self.assertFalse(np.isnan(z[:2]).any())
        self.assertTrue(np.isnan(z[2]).all())                            # (the bottom line was never scanned)
        self.assertIn("incomplete image (2 of 3 lines)", image.info["Note"])
        self.assertIn("1 image file not found next to the parameter file: TopoBwd", image.info["Note"])
        self.assertAlmostEqual(image.x_size, 5e-9)

    def test_no_image_found(self):
        path = self.folder / "n00.txt"
        path.write_bytes(parameter_file(file_block("n00TopoFwd.int", "TopoFwd", 1.0, "nm")))
        with self.assertRaisesRegex(Exception, "No image"):
            load_file(path)

    def test_spectrogram_per_pixel(self):
        readings = 3
        cube = np.arange(4 * 3 * readings).reshape(3, 4, readings)
        self.write_int("p00Sweep PiFMFwd.int", cube)
        self.write_int("p00TopoFwd.int", np.zeros(12))
        (self.folder / "p00Wavelengths.txt").write_text("1000\n2000\n3000\n")
        path = self.folder / "p00.txt"
        path.write_bytes(parameter_file(
            file_block("p00TopoFwd.int", "TopoFwd", 1.0, "nm")
            + "FileDesc2Begin\r\nFileName : p00Sweep PiFMFwd.int\r\nCaption  : Sweep PiFMFwd\r\n"
              f"BytesPerPixel : {4 * readings}\r\nScale    : 0.5\r\nPhysUnit : V\r\nOffset   : 0\r\n"
              "DataType : Spectrogram\r\nBytesPerReading : 4\r\nFileNameWavelengths : p00Wavelengths.txt\r\n"
              "PhysUnitWavelengths : Hz\r\nFileDesc2End\r\n"))
        image, grid = load_file(path)
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (3, 4, readings))
        np.testing.assert_allclose(grid.channels[0].data, cube * 0.5)
        np.testing.assert_allclose(grid.sweep.values, [1000, 2000, 3000])
        self.assertEqual(grid.sweep.unit, "Hz")
        self.assertIs(grid.topography, image)


class GridTests(AnfatecTestCase):
    def grid_files(self, nx=3, ny=2, angle=0.0, upward=False, header=True, sweep=(-500.0, 0.0, 500.0)):
        """A scan (nm) and its grid of ny × nx points, 1 nm apart, the lines from the top (``upward``: from the
        bottom), its values = 100 × point + sweep index."""
        a = math.radians(angle)
        ux, uy = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        centre = np.array([10.0, 20.0])
        points, values = [], []
        for row in range(ny):
            for col in range(nx):
                v = (row - (ny - 1) / 2) * (1 if upward else -1)
                points.append(centre + (col - (nx - 1) / 2) * ux + v * uy)
        points = np.array(points)
        values = [[100 * k + s for k in range(len(points))] for s in range(len(sweep))]
        name = "g00It_Matrix.dat"
        (self.folder / name).write_text(matrix_text(points[:, 0], points[:, 1], sweep, values))
        if header:
            self.write_int("g00TopoFwd.int", np.zeros(12))
            (self.folder / "g00.txt").write_bytes(parameter_file(
                file_block("g00TopoFwd.int", "TopoFwd", 1.0, "nm") + file_block("g00ItFwd.int", "ItFwd", 1e-12, "pA")
                + matrix_block(name, f"X(U)-It({nx}/{ny})"), unit="nm", centre=tuple(centre), angle=angle))
        return self.folder / name, points

    def test_grid_layout_places_and_unit(self):
        path, points = self.grid_files()
        self.assertIs(detect_reader(path), AnfatecGridReader)
        self.assertEqual(find_header(path), self.folder / "g00.txt")
        (grid,) = load_file(path)
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (2, 3, 3))
        self.assertEqual((grid.sweep.name, grid.sweep.unit), ("Bias", "V"))
        np.testing.assert_allclose(grid.sweep.values, [-0.5, 0.0, 0.5])
        channel = grid.channels[0]
        self.assertEqual((channel.name, channel.unit), ("It", "A"))      # (the unit of its image: pA)
        np.testing.assert_allclose(channel.data[0, 0], np.array([0, 1, 2]) * 1e-12)            # first point
        np.testing.assert_allclose(channel.data[1, 2], (500 + np.array([0, 1, 2])) * 1e-12)  # last point
        np.testing.assert_allclose(grid.positions[0, 0], points[0] * NM)
        self.assertGreater(grid.positions[0, 0, 1], grid.positions[1, 0, 1])                  # row 0: the top
        self.assertAlmostEqual(grid.x_offset, 10 * NM)
        self.assertAlmostEqual(grid.y_offset, 20 * NM)
        self.assertAlmostEqual(grid.x_size, 3 * NM)
        self.assertAlmostEqual(grid.y_size, 2 * NM)
        self.assertEqual(grid.info["Spectroscopy"], "X(U)")
        self.assertEqual(grid.info["Spectra"], 6)
        self.assertIsInstance(grid.topography, ImageData)

    def test_lines_from_the_bottom_and_turned_frame(self):
        path, points = self.grid_files(upward=True, angle=-90.0)
        (grid,) = load_file(path)
        self.assertEqual(grid.angle, -90.0)
        # the frame turned by −90°: its top is the scanner's +X; the file's last line is the top one
        self.assertGreater(grid.positions[0, 0, 0], grid.positions[1, 0, 0])
        np.testing.assert_allclose(grid.positions[0, 0], points[3] * NM)
        np.testing.assert_allclose(grid.channels[0].data[0, 0], (300 + np.arange(3)) * 1e-12)

    def test_there_and_back_sweep(self):
        path, _points = self.grid_files(sweep=(-500.0, 0.0, 500.0, 0.0, -500.0))
        (grid,) = load_file(path)
        self.assertEqual(grid.channel_labels(), ["It (forward)", "It (backward)"])
        np.testing.assert_allclose(grid.sweep.values, [-0.5, 0.0, 0.5])

    def test_without_parameter_file(self):
        path, points = self.grid_files(header=False)
        (grid,) = load_file(path)
        self.assertEqual(grid.channels[0].name, "It")                    # (from the file's name)
        self.assertEqual(grid.channels[0].unit, "A")                     # (guessed from its name)
        self.assertIn("guessed", grid.info["Unit"])
        self.assertIn("nm", grid.info["Places"])
        self.assertIsNone(grid.topography)
        np.testing.assert_allclose(grid.positions[0, 0], points[0] * NM)

    def test_line_single_point_and_scattered_points(self):
        path, _points = self.grid_files(nx=4, ny=1)
        (line,) = load_file(path)
        self.assertTrue(line.is_line)
        self.assertEqual(line.shape, (1, 4, 3))
        self.assertAlmostEqual(line.x_size, 3 * NM)
        path, points = self.grid_files(nx=1, ny=1)
        (single,) = load_file(path)
        self.assertIsInstance(single, SpectrumData)
        self.assertEqual(single.channel_labels(), ["It"])
        np.testing.assert_allclose(single.channels[0].position, points[0] * NM)
        scattered = np.array([[0.0, 0.0], [1.0, 0.0], [5.0, 3.0]])
        self.assertIsNone(grid_shape(scattered * NM))
        (self.folder / "h00Df_Matrix.dat").write_text(
            matrix_text(scattered[:, 0], scattered[:, 1], [-1.0, 1.0], [[1, 2, 3], [4, 5, 6]]))
        (curves,) = load_file(self.folder / "h00Df_Matrix.dat")
        self.assertIsInstance(curves, SpectrumData)
        self.assertEqual(curves.channel_labels(), ["Df #1", "Df #2", "Df #3"])
        self.assertEqual(curves.channels[0].unit, "Hz")

    def test_grid_shape_and_orientation_helpers(self):
        places = np.array([[c, -r] for r in range(3) for c in range(4)], dtype=float)
        self.assertEqual(grid_shape(places), (3, 4))
        self.assertEqual(grid_shape(places, (4, 3)), (3, 4))
        positions = places.reshape(3, 4, 2)[:, ::-1]                     # (lines going right to left)
        cube = np.arange(12).reshape(3, 4, 1)
        turned, data, angle = orient(positions, cube, 0.0)
        self.assertLess(turned[0, 0, 0], turned[0, -1, 0])
        np.testing.assert_array_equal(data[:, :, 0], cube[:, ::-1, 0])
        self.assertEqual(angle, 0.0)


class SpectrumTests(AnfatecTestCase):
    def test_frequency_shift_against_bias(self):
        bias = np.concatenate([np.linspace(-2000, 2000, 5), np.linspace(2000, -2000, 5)])  # (there and back, mV)
        df = -0.5 * (bias / 1000 - 0.3) ** 2 - 2
        lines = ["time\tdz\tBias\tDf\tAmplitude", "s\tnm\tmV\tHz\tV"]
        lines += [f"{0.01 * k:.5E}\t0.00000E+00\t{b:.5E}\t{d:.5E}\t{0.2:.5E}" for k, (b, d) in enumerate(zip(bias, df))]
        path = self.folder / "kpfm0001.dat"
        path.write_text("\n".join(lines) + "\n")
        self.assertIs(detect_reader(path), AnfatecSpectrumReader)
        (spectrum,) = load_file(path)
        self.assertIsInstance(spectrum, SpectrumData)
        self.assertEqual((spectrum.x.name, spectrum.x.unit), ("Bias", "V"))
        np.testing.assert_allclose(spectrum.x.values, np.linspace(-2, 2, 5))
        self.assertEqual(spectrum.channel_labels(), ["Df (forward)", "Df (backward)", "Amplitude (forward)",
                                                     "Amplitude (backward)"])
        self.assertEqual(spectrum.channels[0].unit, "Hz")
        np.testing.assert_allclose(spectrum.channels[0].data, df[:5])
        found = frequency_shift_curves([(c.name, None, None, c.unit) for c in spectrum.channels])
        self.assertEqual(found, [0, 1])                                  # (for the KPFM analysis)
        self.assertNotIn("Units", spectrum.info)
        self.assertEqual(spectrum.info["Swept"], "the bias (X(U))")

    def test_frequency_shift_against_height_without_units(self):
        dz = np.linspace(0, -3, 7)                                       # nm: approach (negative: retract)
        lines = ["time;dz;Bias;Df;It"] + [f"{0.01 * k};{z:.4f};100.0;{-5 * k};{1e-9 * k}" for k, z in enumerate(dz)]
        path = self.folder / "dfz0001.dat"
        path.write_text("\n".join(lines) + "\n")
        (spectrum,) = load_file(path)
        self.assertEqual((spectrum.x.name, spectrum.x.unit), ("Z", "m"))
        np.testing.assert_allclose(spectrum.x.values, dz * NM)          # (dz in nm, a monotonic sweep)
        self.assertEqual([c.unit for c in spectrum.channels], ["Hz", "A"])
        self.assertIn("Df: Hz", spectrum.info["Units"])                  # (guessed: said in the Info)

    def test_height_that_changes_with_the_bias_is_a_curve(self):
        bias = np.linspace(-1000, 1000, 6)
        lines = ["time\tdz\tBias\tIt"] + [f"{0.01 * k}\t{0.1 * k}\t{b}\t{1e-10 * k}" for k, b in enumerate(bias)]
        path = self.folder / "cl0001.dat"
        path.write_text("Comment: X(U) CL on Au(111)\n" + "\n".join(lines) + "\n")
        (spectrum,) = load_file(path)
        self.assertEqual(spectrum.x.name, "Bias")
        self.assertEqual(spectrum.channel_labels(), ["Z", "It"])
        np.testing.assert_allclose(spectrum.channel("Z").data, 0.1 * np.arange(6) * NM)
        self.assertIn("X(U) CL", spectrum.info["Comment"])

    def test_other_text_files_are_not_taken(self):
        path = self.folder / "other.dat"
        path.write_text("Bias (V)\tCurrent (A)\n-1\t1e-9\n0\t0\n1\t1e-9\n")
        self.assertNotIn(detect_reader(path), (AnfatecSpectrumReader, AnfatecGridReader))
        text = self.folder / "notes.txt"
        text.write_text("Some notes\nwith : colons\n")
        self.assertIsNot(detect_reader(text), AnfatecScanReader)


@unittest.skipUnless(REAL.exists(), "Anfatec real files not available")
class RealAnfatecFiles(unittest.TestCase):
    JANUS = "20250425_Janus Stacking SiO2_13K_457"

    def test_vendor_example_scans(self):
        (image,) = load_file(REAL / "Nanotubes0001.txt")
        self.assertEqual(image.shape, (256, 256))
        self.assertEqual(image.channel_labels(), ["Topography (forward)"])
        self.assertAlmostEqual(image.x_size, 1e-6)
        topo = image.channels[0]
        self.assertEqual(topo.unit, "m")
        self.assertLess(np.ptp(topo.data), 100e-9)                       # (a few tens of nm of nanotubes)
        self.assertEqual(image.info["Mode"], "ncAFM R")
        self.assertEqual(image.info["Date"], "08/05/2025 14:58:48")     # (UTCDateTime 2025/05/08: May)
        self.assertEqual(image.info["Lock-in amplitude (physical)"], (2e-9, "m"))
        (phase,) = load_file(REAL / "1u_DNC_N15b_00.txt")
        self.assertEqual(phase.channels[0].unit, "deg")
        self.assertEqual(phase.angle, -20.0)
        np.testing.assert_allclose((phase.x_offset, phase.y_offset), (2.149e-6, 0.831e-6))
        self.assertAlmostEqual(cantilever_from_header(phase)["f0"], 259216.703)

    def test_images_are_stored_as_displayed(self):
        """The .bmp pictures the software saved: the .int images as stored (first row on top, backward as shown)."""
        (image,) = load_file(REAL / f"{self.JANUS}.txt")
        self.assertEqual(image.channel_labels(), ["Topo (forward)", "Topo (backward)"])
        self.assertEqual(image.angle, -90.0)

        def bmp(path: Path) -> np.ndarray:
            raw = path.read_bytes()
            offset = struct.unpack_from("<I", raw, 10)[0]
            width, height = struct.unpack_from("<ii", raw, 18)
            pixels = np.frombuffer(raw, np.uint8, offset=offset, count=width * abs(height) * 4)
            shown = pixels.reshape(abs(height), width, 4)[::-1 if height > 0 else 1]
            return shown[..., :3].astype(float).mean(axis=2)

        def levelled(z):
            z = z - z.mean(axis=1, keepdims=True)
            return np.clip(z, *np.percentile(z, [1, 99]))

        def corr(a, b):
            return float(np.corrcoef(levelled(a).ravel(), levelled(b).ravel())[0, 1])

        for direction, word in (("forward", "Fwd"), ("backward", "Bwd")):
            z = image.channel("Topo", direction).data
            picture = bmp(REAL / f"{self.JANUS}Topo  {word}.bmp")
            as_stored = corr(z, picture)
            self.assertGreater(as_stored, 0.5, direction)
            for variant in (z[::-1], z[:, ::-1]):
                self.assertGreater(as_stored, corr(variant, picture) + 0.2, direction)

    def test_grid_spectroscopy(self):
        (grid,) = load_file(REAL / f"{self.JANUS}It_to_PC_Matrix.dat")
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (100, 100, 7))                      # (the example keeps 7 sweep values)
        self.assertEqual(grid.channels[0].name, "It_to_PC")
        self.assertEqual(grid.channels[0].unit, "A")
        self.assertEqual(grid.info["Spectroscopy"], "X(U)")
        np.testing.assert_allclose(grid.sweep.values[:3], [-1.95, -1.936, -1.922])
        self.assertAlmostEqual(grid.channels[0].data[0, 0, 0], -7.04756e-09)
        image = grid.topography
        self.assertIsInstance(image, ImageData)
        # the grid covers the scan's frame: the same centre and angle, its points inside
        self.assertAlmostEqual(grid.x_offset, image.x_offset, delta=0.05e-9)
        self.assertAlmostEqual(grid.y_offset, image.y_offset, delta=0.05e-9)
        self.assertEqual(grid.angle, image.angle)
        self.assertAlmostEqual(grid.x_size, image.x_size, delta=0.1e-9)
        np.testing.assert_allclose(grid.positions[0, 0], (-401.56e-9, -330.93e-9))
        # a frame turned by −90°: its top is the scanner's +X, its X axis the scanner's −Y
        self.assertGreater(grid.positions[0, 0, 0], grid.positions[-1, 0, 0])
        self.assertGreater(grid.positions[0, 0, 1], grid.positions[0, -1, 1])


if __name__ == "__main__":
    unittest.main()
