# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Omicron SCALA reader (``.par`` + data files): small synthetic files, and the real example files
("Real file examples/Omicron SCALA": STM images of graphene on nickel, CC BY 4.0, see SOURCE.md there)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

import yispm.io.omicron  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import detect_reader, load_file
from yispm.io.omicron.scala import ScalaReader, parse_par

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "Omicron SCALA"


def topographic(name, direction, low, high, unit, file):
    return (f"Topographic Channel             : {name}   ;Channel\n"
            f"                                  {direction}\n"
            "                                  -32768   ;Minimum raw value\n"
            "                                  32767   ;Maximum raw value\n"
            f"                                  {low}   ;Minimum value in physical unit\n"
            f"                                  {high}   ;Maximum value in physical unit\n"
            f"                                  {(high - low) / 65535:.8g}   ;Resolution\n"
            f"                                  {unit}   ;Physical unit\n"
            f"                                  {file}   ;Filename\n"
            f"                                  {name}   ;Display name\n\n")


def spectroscopy(file, points=5, start=-1.0, end=1.0):
    return ("Spectroscopy Channel            : I   ;Channel\n"
            "                                  V   ;Parameter\n"
            "                                  Forward \n"
            "                                  -32768   ;Minimum raw value\n"
            "                                  32767   ;Maximum raw value\n"
            "                                  -5.0000   ;Minimum value in physical unit\n"
            "                                  5.0000   ;Maximum value in physical unit\n"
            "                                  0.0001   ;Resolution\n"
            "                                  nA   ;Physical unit\n"
            f"                                  {points}   ;Number of spectroscopy points\n"
            f"                                  {start}   ;Start point spectroscopy\n"
            f"                                  {end}   ;End point spectroscopy\n"
            "                                  0.5   ;Increment point spectroscopy\n"
            "                                  0.0003   ;Acquisition time per spectroscopy point\n"
            "                                  5.0e-05   ;Delay time per spectroscopy point\n"
            "                                  Off   ;Feedback On/Off\n"
            f"                                  {file}   ;Filename\n"
            "                                  I   ;Display name\n\n")


def par_text(channels: str, xres=4, yres=3, grid=(1, 1, 1, 1), angle=0.0) -> str:
    gx, gy, step_x, step_y = grid
    return (";\n;               Omicron SPM Control.\n;           Parameter file for SPM data.\n;\n\n"
            "Format                          : 1\n\nVersion                         : V2.2\n"
            "System                          : SCALA\n\n;\n; User Information.\n;\n\n"
            "Date                            : 03.07.13 17:00\nUser                            : spm\n"
            "Comment                         : terrace\n\n"
            "Field X Size in nm              : 40.0000     ;[nm]\n"
            "Field Y Size in nm              : 30.0000     ;[nm]\n"
            f"Image Size in X                 : {xres}\nImage Size in Y                 : {yres}\n"
            f"Scan Angle                      : {angle}     ;[Degree]\n"
            "X Offset                        : 100.000     ;[nm]\n"
            "Y Offset                        : -50.0000     ;[nm]\n\n"
            + channels +
            "SPM Method                      : STM\n"
            "Gap Voltage                     : -0.300000     ;[V]\n"
            "Feedback Set                    : 0.200000     ;[nA]\n"
            "Scan Speed                      : 100.000     ;[nm/s]\n"
            f"Spectroscopy Grid Value in X    : {step_x}\nSpectroscopy Grid Value in Y    : {step_y}\n"
            f"Spectroscopy Points in X        : {gx}\nSpectroscopy Lines in Y         : {gy}\n"
            "V Parameter                     : \n     Off   ;ramp speed enabled\n     200   ;T1 [us]\n\n")


class SyntheticScalaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name: str, raw: np.ndarray) -> None:
        (self.folder / name).write_bytes(np.asarray(raw, ">i2").tobytes())

    def test_header_fields_and_blocks(self):
        header, blocks = parse_par(par_text(topographic("Z", "Forward", -10.0, 10.0, "nm", "a.tf0")))
        self.assertEqual(header["Field X Size in nm"], "40.0000 nm")       # the ;[unit] comment kept
        self.assertEqual(header["V Parameter"], "Off (ramp speed enabled), 200 (T1 [us])")
        self.assertEqual(blocks[0]["kind"], "topographic")
        self.assertEqual((blocks[0]["direction"], blocks[0]["unit"], blocks[0]["file"]), ("Forward", "nm", "a.tf0"))

    def test_image_scaling_orientation_and_directions(self):
        rows = np.arange(12).reshape(3, 4) * 100            # stored rows: the bottom one first
        self.write("a.tf0", rows)
        self.write("a.tb1", rows * 2)
        par = self.folder / "a.par"
        par.write_text(par_text(topographic("Z", "Forward", -10.0, 10.0, "nm", "a.tf0")
                                + topographic("I", "Backward", -5.0, 5.0, "nA", "A.TB1")))  # (any letter case)
        self.assertIs(detect_reader(par), ScalaReader)
        (image,) = load_file(par)
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["Z (forward)", "I (backward)"])
        z = image.channel("Z").data
        q = 20e-9 / 65535
        np.testing.assert_allclose(z[-1], rows[0] * q)       # first stored row: the bottom one
        np.testing.assert_allclose(z[0], rows[-1] * q)
        self.assertEqual(image.channel("I").unit, "A")
        self.assertAlmostEqual(image.x_size, 40e-9)
        self.assertAlmostEqual(image.y_size, 30e-9)
        self.assertAlmostEqual(image.x_offset, 100e-9)
        self.assertAlmostEqual(image.y_offset, -50e-9)
        self.assertEqual(image.info["Bias"], (-0.3, "V"))
        self.assertAlmostEqual(image.info["Set point"][0], 0.2e-9)
        self.assertEqual(image.info["Date"], "03/07/2013 17:00")
        self.assertEqual(image.info["Comment"], "terrace")

    def test_stopped_scan_and_missing_file(self):
        self.write("b.tf0", np.arange(8))                      # two of three lines
        par = self.folder / "b.par"
        par.write_text(par_text(topographic("Z", "Forward", -10.0, 10.0, "nm", "b.tf0")
                                + topographic("Z", "Backward", -10.0, 10.0, "nm", "b.tb0")))
        (image,) = load_file(par)
        z = image.channels[0].data
        self.assertTrue(np.isnan(z[0]).all())                 # the top line was never scanned
        self.assertFalse(np.isnan(z[1:]).any())
        self.assertIn("incomplete", image.info["Note"])
        self.assertIn("b.tb0 missing", image.info["Note"])

    def test_point_spectra_at_their_places(self):
        self.write("c.tf0", np.zeros(12))
        (self.folder / "c.cs0").write_text(
            "; OMICRON SPM SINGLE POINT SPECTROSCOPY\n;\n;n_curves:            2\nBEGIN COORD\n"
            "       10.0        5.0\n       30.0        25.0\nEND COORD\nBEGIN        0\n"
            + "".join(f"    {v:.3f}    {int(1000 * v)}\n" for v in np.linspace(-1, 1, 5)) + "END        0\n"
            "BEGIN        1\n" + "".join(f"    {v:.3f}    {int(-2000 * v)}\n" for v in np.linspace(-1, 1, 5))
            + "END        1\n")
        par = self.folder / "c.par"
        par.write_text(par_text(topographic("Z", "Forward", -10.0, 10.0, "nm", "c.tf0") + spectroscopy("c.cs0")))
        image, spectrum = load_file(par)
        self.assertIsInstance(spectrum, SpectrumData)
        self.assertEqual(spectrum.channel_labels(), ["I #1 (forward)", "I #2 (forward)"])
        np.testing.assert_allclose(spectrum.x.values, np.linspace(-1, 1, 5))
        self.assertEqual(spectrum.x.unit, "V")
        np.testing.assert_allclose(spectrum.channels[0].data, np.linspace(-1000, 1000, 5) * 0.0001e-9)  # raw × nA
        # 10 nm right of the left edge and 5 nm above the bottom of a 40 × 30 nm frame centred on (100, -50) nm
        np.testing.assert_allclose(spectrum.channels[0].position, (90e-9, -60e-9), atol=1e-15)
        np.testing.assert_allclose(spectrum.channels[1].position, (110e-9, -40e-9), atol=1e-15)
        self.assertEqual(spectrum.info["Spectra"], 2)

    def test_rotated_frame_places(self):
        self.write("r.tf0", np.zeros(12))
        (self.folder / "r.cs0").write_text("BEGIN COORD\n 40.0 15.0\nEND COORD\nBEGIN 0\n 0 1\n 1 2\nEND 0\n")
        par = self.folder / "r.par"
        par.write_text(par_text(topographic("Z", "Forward", -10.0, 10.0, "nm", "r.tf0")
                                + spectroscopy("r.cs0", points=2), angle=90.0))
        _, spectrum = load_file(par)
        # the middle of the frame's right edge, the frame turned by 90°: above the centre
        np.testing.assert_allclose(spectrum.position, (100e-9, -30e-9), atol=1e-15)

    def test_grid_spectroscopy(self):
        self.write("g.tf0", np.zeros(12))
        n, gx, gy = 3, 2, 3
        maps = np.arange(n * gy * gx).reshape(n, gy, gx)       # one map per sweep point, bottom row first
        self.write("g.sf0", maps)
        par = self.folder / "g.par"
        par.write_text(par_text(topographic("Z", "Forward", -10.0, 10.0, "nm", "g.tf0")
                                + spectroscopy("g.sf0", points=n), grid=(gx, gy, 2, 1)))
        image, grid = load_file(par)
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (gy, gx, n))
        q = 10e-9 / 65535
        offset = -5e-9 + 32768 * q
        np.testing.assert_allclose(grid.channels[0].data[-1, 0], maps[:, 0, 0] * q + offset)  # bottom-left point
        np.testing.assert_allclose(grid.sweep.values, np.linspace(-1, 1, n))
        self.assertIs(grid.topography, image)
        # every 2nd pixel along x (10 nm pixels): the points at 5 and 25 nm from the left edge
        self.assertAlmostEqual(grid.positions[0, 1, 0] - grid.positions[0, 0, 0], 20e-9)
        self.assertGreater(grid.positions[0, 0, 1], grid.positions[-1, 0, 1])  # row 0: the top


@unittest.skipUnless(REAL.exists(), "Omicron SCALA real files not available")
class RealScalaFiles(unittest.TestCase):
    def test_forward_and_backward_overlay_as_stored(self):
        image = load_file(REAL / "44001.par")[0]
        self.assertEqual(image.shape, (400, 400))
        self.assertAlmostEqual(image.x_size, 30e-9)
        forward, backward = (image.channel("Z", d).data for d in ("forward", "backward"))
        x = np.arange(400)

        def levelled(z):
            return np.array([row - np.polyval(np.polyfit(x, row, 1), x) for row in z])

        def best_match(f, b, lag=12):  # the backward scan lags a few pixels behind
            inner = slice(lag, -lag)
            return max(np.corrcoef(f[:, inner].ravel(), np.roll(b, shift, axis=1)[:, inner].ravel())[0, 1]
                       for shift in range(-lag, lag + 1))

        f, b = levelled(forward), levelled(backward)
        self.assertGreater(best_match(f, b), 0.8)
        self.assertLess(best_match(f, b[:, ::-1]), 0.3)

    def test_current_images_match_the_set_point(self):
        for name in ("81803", "73010"):
            image = load_file(REAL / f"{name}.par")[0]
            set_point = image.info["Set point"][0]
            for channel in (c for c in image.channels if c.name == "I"):
                ratio = abs(np.median(channel.data)) / set_point
                self.assertAlmostEqual(ratio, 1.0, delta=0.1, msg=f"{name} {channel.label}")
        self.assertIn("I (backward)", load_file(REAL / "73010.par")[0].info["Note"])  # its range was corrected

    def test_point_spectra(self):
        image, spectrum = load_file(REAL / "56656.par")
        self.assertEqual(len(spectrum.channels), 4)
        self.assertEqual(len(spectrum.x), 250)
        self.assertAlmostEqual(spectrum.x.values[0], -0.998993)
        self.assertAlmostEqual(spectrum.x.values[-1], 1.0)
        first = spectrum.channels[0]
        self.assertAlmostEqual(first.data[0], -10011 * 0.00015259e-9)
        # 3.2625 nm right of the left edge, 7.9125 nm above the bottom of the 15 nm frame centred on (835.35, 1712.33)
        np.testing.assert_allclose(first.position, (835.35e-9 - 7.5e-9 + 3.2625e-9, 1712.33e-9 - 7.5e-9 + 7.9125e-9),
                                   atol=1e-14)
        for channel in spectrum.channels:                    # every curve inside the image's frame
            self.assertLess(abs(channel.position[0] - image.x_offset), image.x_size / 2)
            self.assertLess(abs(channel.position[1] - image.y_offset), image.y_size / 2)

    def test_two_channels_both_directions(self):
        image = load_file(REAL / "81803.par")[0]
        self.assertEqual(image.channel_labels(), ["Z (forward)", "I (forward)", "Z (backward)", "I (backward)"])
        self.assertEqual(image.shape, (384, 384))
        self.assertEqual(image.info["Date"], "20/12/2017 16:27")


if __name__ == "__main__":
    unittest.main()
