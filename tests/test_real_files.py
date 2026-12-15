# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks on real files from Nanonis, Createc STMAFM, WSxM, Park Systems, Bruker and Nanosurf ("Real file examples").

The expected values come from the files themselves (set points, header
fields) or from cross-checks between files; see docs/FILE_FORMATS.md.
Run from the project folder with:  python -m unittest -v
"""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from yispm.core import GridData, ImageData, SpectrumData
from yispm.core.units import parse_quantity
from yispm.io import detect_reader, load_file
from yispm.io.createc import line_series, read_vert_line
from yispm.processing import distances_along

REAL = Path(__file__).resolve().parents[1] / "Real file examples"
CREATEC, NANONIS, WSXM = REAL / "CreaTec", REAL / "Nanonis", REAL / "WSxM"
PB = WSXM / "220606 Pb_Gr_SiC(000-1)_PtTip_5K"
PARK, BRUKER = REAL / "Park Systems AFM Data", REAL / "Bruker AFM data"
NANOSURF = REAL / "Nanosurf AFM data"  # Nanosurf's own examples (NSFopen), see SOURCE.md there


def load_one(path: Path):
    datasets = load_file(path)
    assert len(datasets) == 1, f"{path.name}: {len(datasets)} datasets"
    return datasets[0]


@unittest.skipUnless(CREATEC.exists(), "Createc real files not available")
class CreatecRealFiles(unittest.TestCase):
    def test_image(self):
        img = load_one(CREATEC / "A260813.171838.dat")
        self.assertIsInstance(img, ImageData)
        self.assertEqual(img.channel_labels(), ["Topography (forward)", "Current (forward)",
                                                "Topography (backward)", "Current (backward)"])
        rows_nan = np.all(np.isnan(img.channels[0].data), axis=1)
        self.assertEqual(int(rows_nan.sum()), 52)      # aborted: ImageYPosMax = 205
        self.assertFalse(rows_nan[:204].any())
        self.assertAlmostEqual(img.x_size, 98.7218e-10, places=14)
        self.assertAlmostEqual(img.x_offset, -49.8397e-9, places=13)
        self.assertAlmostEqual(img.info["Set point"][0] / 101e-12, 1.0)  # FBLogIset in pA

    def test_vert_current_matches_set_point(self):
        spec = load_one(CREATEC / "A260813.171722.VERT")
        self.assertIsInstance(spec, SpectrumData)
        at_set_point = np.isclose(spec.x.values, spec.info["Bias"][0])
        current = np.mean(spec.channel("Current").data[at_set_point])
        self.assertAlmostEqual(current / spec.info["Set point"][0], 1.0, delta=0.1)
        self.assertAlmostEqual(spec.position[0], -50.73127e-9, places=15)  # absolute, like the image offset

    def test_vert_sweep_split_into_forward_and_backward(self):
        spec = load_one(CREATEC / "LineSpectra_CreaTec" / "A260823.140200.L0001.VERT")
        self.assertEqual(len(spec.x), 493)  # 2.5 V -> -1 V; 20 + 19 points at 2.5 V left out
        self.assertAlmostEqual(spec.x.values[0], 2.5)
        self.assertAlmostEqual(spec.x.values[-1], -1.0)
        forward, backward = (spec.channel("Lock-in X", d).data for d in ("forward", "backward"))
        self.assertEqual(forward[-1], backward[-1])  # the turning point (-1 V) is shared

    def test_line_spectroscopy(self):
        series, _ = line_series(sorted((CREATEC / "LineSpectra_CreaTec").glob("*.VERT")))
        (files,) = series.values()
        self.assertEqual(len(files), 56)
        line = read_vert_line(files)
        self.assertEqual(line.shape, (1, 56, 493))
        self.assertAlmostEqual(line.x_size * 1e9, 29.67, places=2)
        steps = np.diff(distances_along(line.positions[0])) * 1e9
        np.testing.assert_allclose(steps, 0.539, atol=0.002)
        lock_in = line.channel("Lock-in X", "forward").data[0]
        self.assertEqual(int(np.isfinite(lock_in[-1]).sum()), 312)  # L0056 stopped at 0.29 V
        self.assertTrue(np.isfinite(lock_in[:-1]).all())
        self.assertIn("L0056", line.info["Note"])

    def test_specgrid(self):
        grid = load_one(CREATEC / "A260819.000143.specgrid")
        self.assertIsInstance(grid, GridData)
        # The file sweeps 1 V (20 points) -> -1 V (forward, 493 points) -> 1 V (backward, 89 points):
        # forward and backward channels on the forward bias values.
        self.assertEqual(grid.shape, (121, 121, 493))
        self.assertEqual(grid.channel_labels(), ["Current (forward)", "Current (backward)",
                                                 "Lock-in X (forward)", "Lock-in X (backward)"])
        self.assertAlmostEqual(grid.sweep.values[0], 1.0)
        self.assertAlmostEqual(grid.sweep.values[-1], -1.0)
        self.assertIn("89 points", grid.info["Sweep"])
        measured = ~np.isnan(grid.channels[0].data[:, :, 0])
        self.assertEqual(int(measured.sum()), 14286)   # grid stopped after 118 rows + 8 points
        self.assertTrue(measured[:118].all() and measured[118, :8].all())
        for direction, index in (("forward", 0), ("backward", 0)):  # both directions end/start at 1 V
            current = grid.channel("Current", direction).data[measured][:, index]
            self.assertAlmostEqual(np.median(current) / grid.info["Set point"][0], 1.0, delta=0.05)
        forward, backward = (grid.channel("Current", d).data[measured] for d in ("forward", "backward"))
        np.testing.assert_allclose(forward[:, -1], backward[:, -1])  # same turning point (-1 V)
        self.assertIsInstance(grid.topography, ImageData)
        self.assertEqual(grid.topography.shape, (612, 612))

    def test_specgrid_image_opens_as_image(self):
        self.assertEqual(detect_reader(CREATEC / "A260819.000143.specgrid.dat").__name__,
                         "CreatecImageReader")


@unittest.skipUnless(NANONIS.exists(), "Nanonis real files not available")
class NanonisRealFiles(unittest.TestCase):
    def test_line_keeps_measured_order(self):
        path = NANONIS / "LS_TaSSe_240206_340mK_009.3ds"
        raw = path.read_bytes()
        start = raw.find(b"\n", raw.find(b":HEADER_END:")) + 1
        first = np.frombuffer(raw, ">f4", count=4, offset=start)  # Sweep Start, Sweep End, X, Y
        line = load_one(path)
        self.assertTrue(line.is_line)
        self.assertEqual(line.shape, (1, 200, 250))
        np.testing.assert_allclose(line.positions[0, 0], first[2:4], rtol=1e-6)
        self.assertAlmostEqual(line.x_size, 2.032104e-8, places=14)

    def test_grid_row_zero_is_top(self):
        grid = load_one(NANONIS / "GS_TaSSe_240206_340mK_001.3ds")
        self.assertEqual(grid.shape, (64, 64, 150))
        pos = grid.positions
        self.assertGreater(pos[0, 0, 1], pos[-1, 0, 1])   # y decreases down the rows
        self.assertGreater(pos[0, -1, 0], pos[0, 0, 0])   # x increases along a row
        self.assertIsNotNone(grid.topography)

    def test_scan(self):
        img = load_one(NANONIS / "TaSSe_240206_340mK_142.sxm")
        self.assertEqual(img.channel_labels()[:2], ["LI_Demod_1_X (forward)", "LI_Demod_1_X (backward)"])
        self.assertEqual(img.shape, (176, 176))
        self.assertAlmostEqual(img.info["Set point"][0] / 5e-10, 1.0)

    def test_spectrum_date(self):
        spec = load_one(NANONIS / "PS_1T-TaSSe_240430_340mK_00006.dat")
        self.assertEqual(spec.info["Date"], "04.05.2024 01:38:06")
        self.assertEqual(spec.position, (-229.098e-9, 60.476e-9))


@unittest.skipUnless(PB.exists(), "WSxM real files not available")
class WSxMRealFiles(unittest.TestCase):
    def test_aborted_image(self):
        img = load_one(PB / "Pb_Gr_SiC(000-1)__9194.b.top")
        z = img.channels[0].data
        rows_nan = np.all(np.isnan(z), axis=1)
        # 56 lines never scanned: at the end of the file, at the top once rotated by 180°.
        self.assertTrue(rows_nan[:56].all() and not rows_nan[56:].any())
        # Header: Maximum 0, Minimum -13372 -> the minimum is -Z Amplitude.
        zamp = parse_quantity(img.metadata["General Info"]["Z Amplitude"])[0]
        self.assertAlmostEqual(np.nanmin(z) / zamp, -1.0)

    def test_rotation_by_180_degrees(self):
        """A zoom (100 nm) matches its region of the larger scan (215 nm) only in this orientation."""
        small, big = (load_one(PB / f"Pb_Gr_SiC(000-1)__{n}.f.top") for n in ("9208", "9201"))

        def levelled(img):
            z = img.channels[0].data
            return z - np.nanmedian(z, axis=1, keepdims=True)

        def best_correlation(s, b):
            n, nb = s.shape[0], b.shape[0]
            rows, cols = np.mgrid[0:n:4, 0:n:4]
            xs = small.x_offset + ((cols + 0.5) / n - 0.5) * small.x_size
            ys = small.y_offset + (0.5 - (rows + 0.5) / n) * small.y_size
            best = -1.0
            for dx in np.arange(-10e-9, 10.1e-9, 2e-9):
                for dy in np.arange(-10e-9, 10.1e-9, 2e-9):
                    c = np.floor((xs + dx - big.x_offset + big.x_size / 2) / big.x_size * nb).astype(int)
                    r = np.floor((big.y_offset + big.y_size / 2 - ys - dy) / big.y_size * nb).astype(int)
                    ok = (c >= 0) & (c < nb) & (r >= 0) & (r < nb)
                    a, v = s[::4, ::4][ok], b[r[ok], c[ok]]
                    m = np.isfinite(a) & np.isfinite(v)
                    best = max(best, np.corrcoef(a[m], v[m])[0, 1])
            return best

        s, b = levelled(small), levelled(big)
        as_read = best_correlation(s, b)
        unrotated = best_correlation(s[::-1, ::-1], b[::-1, ::-1])
        self.assertGreater(as_read, 0.7)
        self.assertLess(unrotated, 0.3)

    def test_fz_curve_with_different_ranges(self):
        spec = load_one(PB / "Pb_Gr_SiC(000-1)__9197_Current.fz.cur")
        self.assertEqual(spec.channel_labels(), ["Current (forward)", "Current (backward)"])
        self.assertIsNone(spec.channels[0].x)
        self.assertAlmostEqual(spec.channels[1].x[0], -4.4e-9, places=15)
        self.assertAlmostEqual(spec.x.values[-1], 0.6e-9, places=15)
        self.assertAlmostEqual(spec.info["Bias"][0], -0.03)   # "Bias: -30" is in mV

    def test_lithography_curves(self):
        image, spec = load_file(PB / "Pb_Gr_SiC(000-1)__9203_Freq. Shift.f.curves")
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.shape, (256, 256))
        self.assertAlmostEqual(np.nanmax(image.channels[0].data) - np.nanmin(image.channels[0].data),
                               10.437e-9, places=12)
        self.assertIsInstance(spec, SpectrumData)
        self.assertEqual(spec.channel_labels(), ["Freq. Shift (forward)", "Freq. Shift (backward)"])
        self.assertEqual(spec.channels[0].unit, "Hz")
        self.assertAlmostEqual(spec.channels[1].x[0], -4.6e-9, places=15)

    def test_channel_files_are_listed(self):
        reader = detect_reader(PB / "Pb_Gr_SiC(000-1)__9194.f.ch8")
        self.assertEqual(reader.__name__, "WSxMImageReader")
        self.assertTrue(reader.matches_name(PB / "Pb_Gr_SiC(000-1)__9194.f.ch8"))


def _gray_jpeg(path: Path) -> np.ndarray:
    """A JPEG picture as a 2D grey array (Qt reads it; offscreen, no window)."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtGui

    _ = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    image = QtGui.QImage(str(path)).convertToFormat(QtGui.QImage.Format.Format_RGB32)
    rgb = np.frombuffer(bytes(image.constBits()), np.uint8).reshape(image.height(), -1, 4)
    return rgb[:, :image.width(), :3].mean(axis=2)


@unittest.skipUnless(PARK.exists(), "Park Systems real files not available")
class ParkRealFiles(unittest.TestCase):
    def test_amplitude_matches_set_point(self):
        img = load_one(PARK / "Gr-hBN_S4_NCM Amplitude_Forward_001.tiff")
        self.assertIsInstance(img, ImageData)
        self.assertEqual(img.shape, (256, 256))
        self.assertAlmostEqual(img.x_size, 45e-6)
        amplitude = img.channels[0]
        self.assertEqual((amplitude.name, amplitude.unit, amplitude.direction), ("NCM Amplitude", "m", "forward"))
        self.assertAlmostEqual(np.median(amplitude.data) / img.info["Set point"][0], 1.0, delta=0.05)

    def test_orientation_matches_the_park_jpeg_export(self):
        for name in ("Gr-hBN_S4_Z Height_Backward_001", "Gr-hBN_S4_NCM Phase_Forward_001"):
            img = load_one(PARK / f"{name}.tiff")
            picture = _gray_jpeg(PARK / f"{name}.jpg")
            z = img.channels[0].data
            as_read = abs(np.corrcoef(z.ravel(), picture.ravel())[0, 1])
            upside_down = abs(np.corrcoef(z[::-1].ravel(), picture.ravel())[0, 1])
            self.assertGreater(as_read, 0.9, name)
            self.assertLess(upside_down, 0.7, name)

    def test_backward_direction_from_the_file_name(self):
        img = load_one(PARK / "Gr-hBN_S4_Z Height_Backward_002.tiff")
        self.assertEqual(img.channels[0].direction, "backward")
        self.assertEqual(img.channels[0].unit, "m")

    def test_exported_pictures_open_as_pictures(self):
        """Ordinary pictures are read as data (user's wish): the exported JPEG as a picture in pixels; the TIFF beside
        it stays the calibrated SPM image of its own reader."""
        self.assertEqual(detect_reader(PARK / "Gr-hBN_S4_Vision__001.jpg").name, "Picture")
        picture = load_one(PARK / "Gr-hBN_S4_Vision__001.jpg")
        self.assertEqual(picture.xy_unit, "px")
        self.assertEqual(detect_reader(next(PARK.glob("*.tiff"))).__name__, "ParkTiffReader")


@unittest.skipUnless(BRUKER.exists(), "Bruker real files not available")
class BrukerRealFiles(unittest.TestCase):
    def test_peakforce_qnm_channels(self):
        img = load_one(BRUKER / "Graphene_Flake_d_00000.0_00001.spm")
        self.assertEqual(img.shape, (512, 512))
        self.assertAlmostEqual(img.x_size, 30e-6)
        names = [c.name for c in img.channels]
        self.assertEqual(names, ["Height Sensor", "Peak Force Error", "Inphase", "LogDMTModulus",
                                 "Adhesion", "Quadrature", "Dissipation", "Height"])
        self.assertEqual(img.channel("Adhesion").unit, "N")
        # The two heights (sensor, 4-byte data, and piezo, "2-byte" data stored on 4 bytes) agree.
        spans = [np.subtract(*np.nanpercentile(img.channel(n).data, [99, 1])) for n in ("Height Sensor", "Height")]
        self.assertGreater(min(spans), 50e-9)
        peak_force_error = np.nanpercentile(np.abs(img.channel("Peak Force Error").data), 99)
        self.assertLess(peak_force_error, 1e-9)   # tens of pN, not 65536 times off
        self.assertGreater(peak_force_error, 1e-12)

    def test_incomplete_channels_of_different_sizes(self):
        first, second = load_file(BRUKER / "Graphene SiO2_CM_00000.0_00009.spm")
        self.assertEqual((first.shape, second.shape), ((255, 512), (361, 512)))
        self.assertAlmostEqual(first.y_size, 12e-6 * 255 / 512)
        self.assertIn("incomplete", second.info["Note"])
        deflection = second.channel("Deflection Error")
        self.assertEqual((deflection.unit, deflection.direction), ("m", "backward"))
        self.assertLess(np.nanpercentile(np.abs(deflection.data), 99), 10e-9)

    def test_log_units(self):
        img = load_one(BRUKER / "Gr_h-BN_Au flip_Annealed 350_.0_00003.spm")
        self.assertEqual(img.channel("LogDMTModulus").unit, "log(Pa)")


def _best_match(forward: np.ndarray, backward: np.ndarray, lag: int = 12) -> float:
    """Highest correlation of two images (line offsets removed) over horizontal shifts up to ``lag`` px."""
    f, b = (np.nan_to_num(z - np.nanmean(z, axis=1, keepdims=True)) for z in (forward, backward))
    inner = slice(lag, -lag)
    return max(np.corrcoef(f[:, inner].ravel(), np.roll(b, shift, axis=1)[:, inner].ravel())[0, 1]
               for shift in range(-lag, lag + 1))


@unittest.skipUnless(NANOSURF.exists(), "Nanosurf real files not available")
class NanosurfRealFiles(unittest.TestCase):
    def test_every_file_is_recognised(self):
        paths = sorted(NANOSURF.glob("*.nid"))
        self.assertEqual(len(paths), 9)
        for path in paths:
            self.assertEqual(detect_reader(path).vendor, "Nanosurf", path.name)

    def test_flexafm_phase_contrast_image(self):
        img = load_one(NANOSURF / "sapphire.nid")                            # 32-bit, software 3.8 (2018)
        self.assertIsInstance(img, ImageData)
        self.assertEqual(img.shape, (256, 256))
        self.assertAlmostEqual(img.x_size, 2.5e-6)
        self.assertEqual([c.label for c in img.channels][:4],
                         ["Z-Axis (forward)", "Amplitude (forward)", "Phase (forward)", "Z-Axis Sensor (forward)"])
        self.assertEqual(img.channel("Phase").unit, "deg")
        self.assertEqual((img.info["Mode"], img.info["Set point"]), ("Phase Contrast", (80.0, "%")))
        forward, backward = (img.channel("Z-Axis", d).data for d in ("forward", "backward"))
        self.assertLess(np.ptp(forward), 100e-9)                              # a flat sapphire surface, not µm of noise
        self.assertGreater(np.corrcoef(forward.ravel(), backward.ravel())[0, 1], 0.9)

    def test_easyscan2_16_bit_image(self):
        img = load_one(NANOSURF / "circles.nid")                             # easyScan 2, software 1.7 (2008)
        self.assertAlmostEqual(img.x_size, 50e-6)
        self.assertAlmostEqual(img.angle, -45.0)
        topo = img.channel("Topography", "forward").data
        self.assertTrue(0.5e-6 < np.ptp(topo) < 1.5e-6)                       # the grating's islands
        # The backward image is stored left to right too: it matches the forward one after the usual
        # lag of a few pixels, and does not match it mirrored.
        backward = img.channel("Topography", "backward").data
        self.assertGreater(_best_match(topo, backward), 0.95)
        self.assertLess(_best_match(topo, backward[:, ::-1]), 0.3)
        self.assertEqual(img.info["Date"], "24/01/2008 15:53:53")

    def test_rectangular_pixels(self):
        img = load_one(NANOSURF / "MoS2.nid")
        self.assertEqual(img.shape, (256, 512))
        self.assertAlmostEqual(img.x_size, img.y_size)

    def test_force_map_and_its_image(self):
        grid = load_one(NANOSURF / "spectroscopy.nid")
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape[:2], (10, 10))
        self.assertEqual((grid.sweep.name, grid.sweep.unit), ("Z-Axis", "m"))
        # Each curve stops when the force reaches the trigger (FwModStopValue = 2.72436e-07 N).
        deflection = grid.channel("Deflection", "forward").data
        self.assertAlmostEqual(float(np.median(np.nanmax(deflection, axis=2))), 2.72436e-7, delta=0.03e-7)
        # The image scanned with the map (Down, stopped at line 156): its 156 lowest lines are empty.
        topo = grid.topography
        z_sensor = topo.channel("Z-Axis Sensor", "forward").data
        self.assertEqual(np.flatnonzero(np.isnan(z_sensor).all(axis=1)).tolist(), list(range(100, 256)))
        self.assertIn("incomplete image", topo.info["Note"])
        # Serpentine order from the bottom-left corner: the Z sensor at the trigger of each curve follows
        # the Z sensor image at the curve's position (opposite signs: the image stores the height).
        height = np.array([[row[np.flatnonzero(np.isfinite(row))[-1]] for row in line]
                           for line in grid.channel("Z-Axis Sensor", "forward").data])
        rows, cols = z_sensor.shape
        top = topo.y_offset + topo.y_size / 2
        left = topo.x_offset - topo.x_size / 2
        r = np.round((top - grid.positions[..., 1]) / topo.y_size * rows - 0.5).astype(int)
        c = np.round((grid.positions[..., 0] - left) / topo.x_size * cols - 0.5).astype(int)
        image = z_sensor[r, c]
        scanned = np.isfinite(image)
        self.assertEqual(int(scanned.sum()), 40)
        self.assertLess(np.corrcoef(height[scanned], image[scanned])[0, 1], -0.9)
        self.assertLess(np.abs(np.mean(height[scanned] + image[scanned])), 200e-9)

    def test_thermal_tune(self):
        spectrum = load_one(NANOSURF / "thermal.nid")
        self.assertIsInstance(spectrum, SpectrumData)
        self.assertEqual((spectrum.x.name, spectrum.x.unit), ("Frequency", "Hz"))
        fft = spectrum.channel("Amplitude Spectral Density")
        f = spectrum.x.values
        peak = int(np.argmax(np.where(f > 100e3, fft.data, 0)))
        self.assertAlmostEqual(f[peak], 179.8e3, delta=0.5e3)                 # header: "Frequency:=179.8kHz"
        self.assertAlmostEqual(fft.data[peak], 772e-15, delta=0.05 * 772e-15)  # "Peak Value:=772fm/sqrt(Hz)"
        self.assertEqual(spectrum.info["Q factor"], 442.0)
        self.assertEqual(spectrum.info["Spring constant"], (27.13, "N/m"))
