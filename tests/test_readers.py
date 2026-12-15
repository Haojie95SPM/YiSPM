# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reader tests.  Run from the project folder with:  python -m unittest -v"""

from __future__ import annotations

import math
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from yispm.core import GridData, ImageData, SpectrumData, format_quantity, parse_quantity
from yispm.io import detect_reader, load_file
from yispm.io._common import find_file
from yispm.io.createc import line_series, read_vert_line

from . import synthetic_files as sf

_PROJECT = Path(__file__).resolve().parents[1]
EXAMPLES = next((p for p in (_PROJECT / "Real file examples" / "WSxM data format", _PROJECT / "WSxM data format")
                 if p.exists()), _PROJECT / "Real file examples" / "WSxM data format")


class UnitTests(unittest.TestCase):
    def test_parse_quantity(self):
        value, unit = parse_quantity("500 nm")
        self.assertAlmostEqual(value, 500e-9, places=18)
        self.assertEqual(unit, "m")
        self.assertEqual(parse_quantity("-2 mV")[1], "V")
        value, unit = parse_quantity("3 Å")
        self.assertAlmostEqual(value, 3e-10)
        self.assertEqual(unit, "m")

    def test_format_quantity(self):
        self.assertEqual(format_quantity(5.16e-9, "m", 3), "5.16 nm")
        self.assertEqual(format_quantity(0.1, "V"), "100 mV")


@unittest.skipUnless(EXAMPLES.exists(), "WSxM example folder not available")
class WSxMLegacyExampleTests(unittest.TestCase):
    """Values checked against what WSxM 5.0 displays for the example files."""

    def load_one(self, relative):
        datasets = load_file(EXAMPLES / relative)
        self.assertEqual(len(datasets), 1)
        return datasets[0]

    def test_c60_image(self):
        img = self.load_one("spm/C60 on Silicon.top")
        self.assertIsInstance(img, ImageData)
        self.assertEqual(img.shape, (232, 220))
        self.assertAlmostEqual(img.x_size, 5.15625e-9, places=13)  # WSxM: 5.2 nm x 5.4 nm
        self.assertAlmostEqual(img.y_size, 5.4375e-9, places=13)
        self.assertAlmostEqual(img.info["Bias"][0], 2.0)              # WSxM: 2 V

    def test_scan_sizes_and_bias_match_wsxm(self):
        expected = {"Cell.top": (37e-6, 0.1), "DNA.top": (500e-9, 0.0),
                    "Gold 1 1 0.top": (11.29e-9, 0.0016), "Hard disk.top": (50e-6, 0.0)}
        for name, (size, bias) in expected.items():
            img = self.load_one(f"spm/{name}")
            self.assertAlmostEqual(img.x_size / size, 1.0, places=2, msg=name)
            self.assertAlmostEqual(img.info["Bias"][0], bias, places=3, msg=name)

    def test_image_is_rotated_by_180_degrees(self):
        raw = (EXAMPLES / "spm/Cell.top").read_bytes()
        first_stored = struct.unpack_from("<h", raw, 512)[0]
        img = self.load_one("spm/Cell.top")
        z = img.channels[0].data
        span = z.max() - z.min()
        scale = img.metadata["Z amplitude (Å)"] * 1e-10 / (
            img.metadata["Maximum (raw)"] - img.metadata["Minimum (raw)"])
        self.assertAlmostEqual(z[-1, -1], first_stored * scale)
        self.assertAlmostEqual(span, img.metadata["Z amplitude (Å)"] * 1e-10)

    def test_cits(self):
        grid = self.load_one("cits/SI1CIT01.CIT")
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (128, 128, 44))
        self.assertAlmostEqual(grid.sweep.values[0], 5.0, places=5)   # stored as float32
        self.assertAlmostEqual(grid.sweep.values[-1], -5.0, places=5)
        self.assertIsNotNone(grid.topography)
        self.assertEqual(grid.info["Comment"], "=-25V Ic=20nA Vp=2 It=2nA t=10ms")
        mean_curve = np.nanmean(grid.channels[0].data, axis=(0, 1))
        self.assertGreater(mean_curve[0], 0)   # tunnelling current: positive at +5 V,
        self.assertLess(mean_curve[-1], 0)     # negative at -5 V

    def test_movie(self):
        grid = self.load_one("mov/LYSO02.MOT")
        self.assertEqual(grid.shape, (128, 128, 25))

    def test_iv_curve(self):
        spec = self.load_one("iv/SIPO03.IV")
        self.assertIsInstance(spec, SpectrumData)
        self.assertEqual(spec.x.unit, "V")
        self.assertAlmostEqual(spec.x.values[0], -2.0)
        self.assertEqual([c.direction for c in spec.channels], ["forward", "backward"])
        self.assertAlmostEqual(spec.channels[0].data[0], 5.992097e-9)

    def test_other_curves(self):
        for name in ("zv/SIPI06.ZV", "iz/AU111200.IZ0", "fz/50_DL02.FZ0"):
            spec = self.load_one(name)
            self.assertEqual(len(spec.x), 512, msg=name)
            self.assertEqual(len(spec.channels), 2, msg=name)


class SyntheticNanonisTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sxm(self):
        img = load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0]
        self.assertEqual([c.label for c in img.channels],
                         ["Z (forward)", "Z (backward)", "Current (forward)"])
        np.testing.assert_allclose(img.channels[0].data, sf.TRUE_IMAGE)
        np.testing.assert_allclose(img.channels[1].data, sf.TRUE_IMAGE * 2)
        self.assertAlmostEqual(img.x_size, 4e-9)
        self.assertAlmostEqual(img.info["Set point"][0], 1e-10)
        self.assertAlmostEqual(img.info["Bias"][0], 0.5)
        self.assertNotIn("Note", img.info)

    def test_sxm_listed_as_both_with_one_scan_per_channel(self):
        """The safety check (user's wish): every channel listed "both", one scan stored per channel (files of some
        .3ds-to-.sxm converters) — each channel read once, as stored, not shifted into the next one's place."""
        path = sf.write_nanonis_sxm(self.dir / "scan.sxm")
        raw = path.read_bytes().replace(b"\t0\tCurrent\tA\tforward\t", b"\t0\tCurrent\tA\tboth\t")
        marker = raw.find(b"\x1a\x04")
        z, current = sf.TRUE_IMAGE[::-1, :], sf.TRUE_IMAGE[::-1, :] * 1e-12  # (scan "up": bottom line first)
        path.write_bytes(raw[:marker + 2] + np.concatenate([z.ravel(), current.ravel()]).astype(">f4").tobytes())
        img = load_file(path)[0]
        self.assertEqual([c.label for c in img.channels], ["Z (forward)", "Current (forward)"])
        np.testing.assert_allclose(img.channels[0].data, sf.TRUE_IMAGE)
        np.testing.assert_allclose(img.channels[1].data, sf.TRUE_IMAGE * 1e-12, rtol=1e-6)  # (not Z's backward)
        self.assertIn("one scan", img.info["Note"])
        # a file cut short is still read as listed (what is missing: empty)
        path.write_bytes(raw[:marker + 2] + z.ravel().astype(">f4").tobytes())
        cut = load_file(path)[0]
        self.assertEqual(len(cut.channels), 4)
        self.assertNotIn("Note", cut.info)
        self.assertTrue(np.isnan(cut.channels[1].data).all())

    def test_dat_spectrum(self):
        spec = load_file(sf.write_nanonis_dat(self.dir / "Bias-Spectroscopy001.dat"))[0]
        self.assertEqual(spec.x.name, "Bias calc")
        self.assertEqual(spec.channels[1].direction, "backward")
        self.assertEqual(spec.position, (1.5e-9, -2.5e-9))
        self.assertAlmostEqual(spec.channels[0].data[-1], 1e-9)

    def test_3ds_backward_channels(self):
        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        path.write_bytes(path.read_bytes().replace(b"LI Demod 1 X (A)", b"Current [bwd] (A)"))
        grid = load_file(path)[0]
        self.assertEqual(grid.channel_labels(), ["Current (forward)", "Current (backward)"])

    def test_3ds_grid(self):
        path, expected = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        grid = load_file(path)[0]
        self.assertEqual(grid.shape, (2, 3, 4))
        np.testing.assert_allclose(grid.channels[0].data, expected, rtol=1e-6)
        np.testing.assert_allclose(grid.sweep.values, np.linspace(-1, 1, 4))
        self.assertIsNotNone(grid.topography)
        self.assertTrue(math.isnan(grid.channels[0].data[0, 2, 0]))  # unmeasured point
        self.assertNotIn("Set point", grid.info)                     # (older versions write no module settings)

    def test_3ds_whole_header_kept_typed_and_shown(self):
        """The whole header of a grid (user's wish: for later uses): its general entries and, by module, the settings
        most versions write, every value typed; the bias, setpoint, sweep, lock-in... in its info; saved with it and
        shown in the Info tab."""
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # (the Info tab below: before Qt is used)
        from PySide6 import QtWidgets

        from yispm.core.serialize import from_bytes, to_bytes
        from yispm.gui.metadata_view import MetadataView
        from yispm.io.nanonis.grid import header_value, parse_3ds_header

        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

        path, expected = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        settings = ('Comment="ac 20 uV\r\nsecond line"\r\nBias>Bias (V)=1.2E-3\r\nBias Spectroscopy>Sweep Start (V)=1E+0'
                    '\r\nBias Spectroscopy>Sweep End (V)=-1E+0\r\nBias Spectroscopy>Settling time (s)=40E-3\r\n'
                    'Bias Spectroscopy>backward sweep=FALSE\r\nBias Spectroscopy>Max Slew rate (V/s)=Inf\r\n'
                    'Bias Spectroscopy>Channels="Current (A);LI Demod 1 X (A)"\r\nCurrent>Gain="LN 10^9"\r\n'
                    'Lock-in>Lock-in status=ON\r\nLock-in>Modulated signal="Bias (V)"\r\n'
                    'Lock-in>Demodulated signal="Current (A)"\r\nLock-in>Amplitude=20E-6\r\n'
                    'Lock-in>Frequency (Hz)=833E+0\r\nLock-in>Harmonic D1=1\r\nScan>Scanfield=1E-9;2E-9;20E-9;20E-9;0E+0\r\n'
                    'Z-Controller>Controller name="log Current"\r\nZ-Controller>Controller status=ON\r\n'
                    'Z-Controller>Setpoint=1E-9\r\nZ-Controller>Setpoint unit=A\r\n:HEADER_END:').encode("latin-1")
        path.write_bytes(path.read_bytes().replace(b":HEADER_END:", settings, 1))
        grid = load_file(path)[0]
        np.testing.assert_allclose(grid.channels[0].data, expected, rtol=1e-6)  # (the data where they were)
        raw = path.read_bytes()
        header = parse_3ds_header(raw[:raw.find(b":HEADER_END:")].decode("latin-1"))
        self.assertEqual(header["Comment"], "ac 20 uV\nsecond line")             # (a comment of two lines, whole)
        for key in header:                                                         # every entry kept
            self.assertIsNotNone(header_value(grid.metadata, key), key)
        meta = grid.metadata
        self.assertEqual((meta["Points"], meta["Grid dim"]), (4, "3 x 2"))         # general entries, typed
        self.assertEqual(meta["Lock-in"]["Amplitude"], 20e-6)                      # one group per module
        self.assertEqual(meta["Bias Spectroscopy"]["backward sweep"], False)
        self.assertEqual(meta["Bias Spectroscopy"]["Max Slew rate (V/s)"], math.inf)
        self.assertEqual(meta["Bias Spectroscopy"]["Channels"], ["Current (A)", "LI Demod 1 X (A)"])
        self.assertEqual(meta["Scan"]["Scanfield"], [1e-9, 2e-9, 20e-9, 20e-9, 0.0])
        self.assertEqual(meta["Current"]["Gain"], "LN 10^9")
        self.assertEqual(header_value(meta, "Z-Controller>Setpoint unit"), "A")
        info = grid.info
        self.assertEqual((info["Bias"], info["Set point"]), ((1.2e-3, "V"), (1e-9, "A")))
        self.assertEqual((info["Sweep start"], info["Sweep end"], info["Settling time"]),
                         ((1.0, "V"), (-1.0, "V"), (0.04, "s")))
        self.assertEqual((info["Lock-in modulation"], info["Lock-in frequency"]), ((20e-6, "V"), (833.0, "Hz")))
        self.assertEqual((info["Feedback"], info["Backward sweep"], info["Current amplifier gain"]),
                         ("log Current (on)", "no", "LN 10^9"))
        again, _extra = from_bytes(to_bytes(grid))                                 # saved with the grid
        self.assertEqual(repr(again.metadata), repr(meta))
        self.assertEqual(again.info, info)
        view = MetadataView(grid)                                                  # the Info tab
        nodes = {view.topLevelItem(k).text(0): view.topLevelItem(k) for k in range(view.topLevelItemCount())}
        self.assertEqual(list(nodes), ["General", "Channels", "Per-point parameters", "File header"])
        general = {nodes["General"].child(k).text(0): nodes["General"].child(k).text(1)
                   for k in range(nodes["General"].childCount())}
        self.assertEqual((general["Set point"], general["Lock-in modulation"]), ("1 nA", "20 µV"))
        groups = {nodes["File header"].child(k).text(0): nodes["File header"].child(k)
                  for k in range(nodes["File header"].childCount())}
        lockin = {groups["Lock-in"].child(k).text(0): groups["Lock-in"].child(k).text(1)
                  for k in range(groups["Lock-in"].childCount())}
        self.assertEqual((lockin["Amplitude"], lockin["Lock-in status"]), ("2e-05", "ON"))
        self.assertEqual({groups[g].text(0) for g in ("Bias", "Z-Controller", "Scan")}, {"Bias", "Z-Controller", "Scan"})
        self.assertEqual(groups["Channels"].text(1), "Current (A); LI Demod 1 X (A)")
        parameters = {nodes["Per-point parameters"].child(k).text(0) for k in
                      range(nodes["Per-point parameters"].childCount())}
        self.assertEqual(parameters, {"Sweep Start", "Sweep End", "X", "Y", "Z"})
        view.deleteLater()

    def test_3ds_grid_stopped_early_turned_as_a_complete_one(self):
        """A grid stopped before its last line (its positions NaN) was left upside down, with "RuntimeWarning: Mean
        of empty slice": the direction of its lines is taken between its first and last lines measured."""
        import warnings

        from yispm.io.nanonis.grid import NanonisGridReader

        y, x = np.mgrid[0:4, 0:3] * 1e-9                       # stored from the bottom line up, columns to the right
        complete = np.stack([x, y], axis=-1).astype(float)
        stopped = complete.copy()
        stopped[2, 1:] = np.nan                               # the third line stopped after its first point
        stopped[3] = np.nan                                   # the last one never measured
        one_line = complete.copy()
        one_line[1:] = np.nan
        with warnings.catch_warnings():
            warnings.simplefilter("error")                    # no warning
            for positions in (complete, stopped):
                self.assertEqual(NanonisGridReader._orientation(positions, 0.0), (True, False))  # rows flipped
            self.assertEqual(NanonisGridReader._orientation(one_line, 0.0), (False, False))  # (rows: not known)


class SyntheticCreatecTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_dat_image(self):
        path = sf.write_createc_dat(self.dir / "A261015.120000.dat")
        self.assertEqual(detect_reader(path).__name__, "CreatecImageReader")
        img = load_file(path)[0]
        self.assertEqual([c.name for c in img.channels], ["Topography", "Current"])
        dac = 20 / 2 ** 20
        np.testing.assert_allclose(img.channels[0].data, sf.TRUE_IMAGE * 1000 * dac * 10 * 20 * 1e-10)
        np.testing.assert_allclose(img.channels[1].data, sf.TRUE_IMAGE * 10 * dac / 1e9)
        self.assertAlmostEqual(img.x_size, 4 * 16 * dac * 10 * 10 * 1e-10)
        self.assertAlmostEqual(img.info["Bias"][0], 0.5)

    def test_vert_and_line(self):
        paths = [sf.write_createc_vert(self.dir / f"A261015.120000.L{k:04d}.VERT") for k in (2, 1)]
        spec = load_file(paths[0])[0]
        self.assertEqual([c.name for c in spec.channels], ["Z", "Current", "Lock-in X"])
        np.testing.assert_allclose(spec.x.values, np.linspace(-1, 1, 5))
        np.testing.assert_allclose(spec.position, (1.5e-9, -2.5e-9))  # Createc's Y grows down the image
        line = read_vert_line(paths)
        self.assertTrue(line.is_line)
        self.assertEqual(line.shape, (1, 2, 5))

    def test_vert_forward_and_backward(self):
        spec = load_file(sf.write_createc_line(self.dir, n=1)[0])[0]
        np.testing.assert_allclose(spec.x.values, [1.0, 0.5, 0.0, -0.5, -1.0])  # forward ramp only
        self.assertEqual(spec.channel_labels(), ["Current (forward)", "Current (backward)",
                                                 "Lock-in X (forward)", "Lock-in X (backward)"])  # Z (= 0) dropped
        dac = 20 / 2 ** 20
        forward, backward = spec.channel("Lock-in X", "forward").data, spec.channel("Lock-in X", "backward").data
        np.testing.assert_allclose(backward - forward, [dac, dac, dac, dac, 0.0])  # turning point shared
        self.assertTrue(spec.info["Points not shown"].startswith("2 "))  # constant bias before/after

    def test_line_series_with_stopped_spectrum(self):
        paths = sf.write_createc_line(self.dir, n=4, stop_last_after=4)  # last: stopped at 0 V (forward)
        other = sf.write_createc_dat(self.dir / "A261015.110000.dat")
        series, others = line_series(paths[::-1] + [other])
        self.assertEqual(others, [other])
        (files,) = series.values()
        self.assertEqual(files, paths)  # sorted by L index
        last = load_file(paths[-1])[0]
        self.assertIn("stopped after 4", last.info["Note"])
        self.assertEqual(last.channel_labels()[:2], ["Current (forward)", "Current (backward)"])

        line = read_vert_line(files)
        self.assertEqual(line.shape, (1, 4, 5))
        self.assertAlmostEqual(line.x_size, 1.5e-9, places=15)
        current = line.channel("Current", "forward").data[0] / (20 / 2 ** 20 / 1e9)
        np.testing.assert_allclose(current[1], [1100, 600, 100, -400, -900])
        np.testing.assert_allclose(current[3, :3], [1300, 800, 300])  # measured part, at the right biases
        self.assertTrue(np.isnan(current[3, 3:]).all())
        self.assertTrue(np.isnan(line.channel("Current", "backward").data[0, 3]).all())
        self.assertIn("L0004", line.info["Note"])

    def test_specgrid_without_parameter_file(self):
        path, expected = sf.write_createc_specgrid(self.dir / "A261015.120000.specgrid")
        grid = load_file(path)[0]
        self.assertEqual(grid.shape, (2, 3, 4))
        self.assertEqual([c.name for c in grid.channels], ["Current", "Lock-in X"])
        np.testing.assert_allclose(grid.channels[0].data, expected * 20 / 2 ** 20 / 1e9)
        np.testing.assert_allclose(grid.sweep.values, np.linspace(1, -1, 4))
        self.assertIn("5 of 6", grid.info["Note"])

    def test_companion_files_whatever_their_capitals(self):
        """Linux tells "A.DAT" from "a.dat" (user's wish: the program runs there too): the parameter file of a grid and
        the image a line was taken on are found with other capitals than the data file names them."""
        with mock.patch.object(Path, "is_file", case_sensitive_is_file):  # (a Linux disk, also on Windows)
            image = sf.write_createc_dat(self.dir / "A261015.110000.DAT")
            self.assertEqual(find_file(self.dir, "a261015.110000.dat"), image)
            self.assertEqual(find_file(self.dir, r"C:\data\A261015.110000.dat"), image)  # (a folder written before)
            self.assertIsNone(find_file(self.dir, "A261015.110001.dat"))
            self.assertIsNone(find_file(self.dir, ""))

            paths = sf.write_createc_line(self.dir, n=2)
            for path in paths:  # (the image they were taken on, named in small letters)
                link_image(path, "a261015.110000.dat")
            line = read_vert_line(paths)
            self.assertIsInstance(line.topography, ImageData)
            self.assertEqual(line.info["Linked image"], "a261015.110000.dat")

            path, _expected = sf.write_createc_specgrid(self.dir / "A261015.120000.specgrid")
            sf.write_createc_dat(self.dir / "A261015.120000.SPECGRID.DAT")  # (its parameter file, in capitals)
            grid = load_file(path)[0]
            self.assertIn("Parameters (.specgrid.dat)", grid.metadata)
            self.assertIsInstance(grid.topography, ImageData)


def case_sensitive_is_file(path: Path) -> bool:
    """``Path.is_file`` of a disk that tells capitals apart (Linux): only the name exactly as it is in its folder."""
    try:
        return path.name in os.listdir(path.parent) and os.path.isfile(path)
    except OSError:
        return False


def link_image(vert: Path, name: str) -> None:
    """Write ``LinkFilename=name`` (the image a spectrum was taken on) into the header of the Createc file ``vert``,
    its size kept (the line in the blanks before "DATA")."""
    line = f"LinkFilename / LinkFilename={name}\r\n".encode("cp1252")
    raw = vert.read_bytes()
    raw = raw.replace(b"\r\n", b"\r\n" + line, 1).replace(b" " * len(line) + b"DATA", b"DATA", 1)
    vert.write_bytes(raw)


class SyntheticWSxMTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_image(self):
        img = load_file(sf.write_wsxm_image(self.dir / "image.f.top"))[0]
        z = img.channels[0].data
        np.testing.assert_allclose(z, sf.TRUE_IMAGE * 1e-9)  # Z amplitude 11 nm over 0..11
        self.assertEqual(img.channels[0].direction, "forward")
        self.assertAlmostEqual(img.x_size, 40e-9)
        self.assertAlmostEqual(img.info["Bias"][0], 0.5)

    def test_nanoscope_force_curve(self):
        path, raw = sf.write_nanoscope_force(self.dir / "force.000")
        spec = load_file(path)[0]
        self.assertEqual([c.label for c in spec.channels],
                         ["Deflection Error (forward)", "Deflection Error (backward)"])
        np.testing.assert_allclose(spec.channels[0].data, raw[:4] * 0.000375 * 50e-9)
        np.testing.assert_allclose(spec.channels[1].x, np.linspace(0, 200e-9, 4))  # 10 V × 20 nm/V

    def test_curve(self):
        spec = load_file(sf.write_wsxm_curve(self.dir / "iv.cur"))[0]
        np.testing.assert_allclose(spec.x.values, [-1, 0, 1])
        np.testing.assert_allclose(spec.channels[1].data, [-4e-9, 0, 4e-9])


if __name__ == "__main__":
    unittest.main()
