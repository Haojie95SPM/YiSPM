# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Asylum Research reader (Igor binary waves): small synthetic waves, and the real example files ("Real
file examples/Asylum Research", from open-source projects' test data, see SOURCE.md there)."""

from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

import yispm.io.asylum  # noqa: F401  (registers the reader)
from yispm.core import ImageData, SpectrumData
from yispm.io import ReaderError, detect_reader, load_file
from yispm.io.asylum.ibw import AsylumIBWReader, channel_name

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "Asylum Research"


def write_ibw(path: Path, data: np.ndarray, steps=(1.0, 1.0, 1.0, 1.0), units: str = "",
              dim_units=("m", "m", "", ""), labels: dict[int, list[str]] | None = None, note: str = "") -> Path:
    """An Igor binary wave version 5 of float32 ``data`` (numpy shape = the dimensions, the first one fastest:
    data[k] is the k-th layer; ``labels``: {dimension: [its own label, then one per index]})."""
    shape = list(reversed(data.shape))                  # Igor dimensions, the first one fastest
    values = np.asarray(data, "<f4").tobytes()
    label_blocks = []
    for k in range(4):
        texts = (labels or {}).get(k, [])
        label_blocks.append(b"".join(t.encode("latin-1").ljust(32, b"\0") for t in texts))
    note_bytes = note.encode("latin-1")
    header = struct.pack("<hhiiii4i4iiii", 5, 0, 320 + len(values), 0, len(note_bytes), 0, 0, 0, 0, 0,
                         *(len(b) for b in label_blocks), 0, 0, 0)
    wave = bytearray(320)
    struct.pack_into("<ih", wave, 12, data.size, 2)
    wave[30:30 + 5] = b"wave1"
    struct.pack_into("<4i", wave, 68, *(shape + [0] * (4 - len(shape))))
    struct.pack_into("<4d", wave, 84, *steps)
    wave[148:148 + len(units)] = units.encode()
    for k, unit in enumerate(dim_units):
        wave[152 + 4 * k:152 + 4 * k + len(unit)] = unit.encode()
    path.write_bytes(header + bytes(wave) + values + note_bytes + b"".join(label_blocks))
    return path


class SyntheticWaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_image_channels_units_and_orientation(self):
        layers = np.arange(2 * 3 * 4, dtype=float).reshape(2, 3, 4)   # 2 channels of 3 lines × 4 points
        note = "ScanSize: 4e-08\rXOffset: 1e-06\rYOffset: -2e-06\rScanAngle: 30\rSetPoint: 0.5\rPhaseUnit: deg\r"
        path = write_ibw(self.folder / "scan.ibw", layers * 1e-9, steps=(1e-8, 1e-8, 1.0, 1.0),
                         labels={2: ["", "HeightTrace", "PhaseRetrace"]}, note=note)
        self.assertIs(detect_reader(path), AsylumIBWReader)
        (image,) = load_file(path)
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["Height (forward)", "Phase (backward)"])
        np.testing.assert_allclose(image.channel("Height").data, layers[0][::-1] * 1e-9)  # first line: the bottom
        self.assertEqual(image.channel("Height").unit, "m")
        self.assertEqual(image.channel("Phase").unit, "deg")
        self.assertAlmostEqual(image.x_size, 4e-8)
        self.assertAlmostEqual(image.y_size, 3e-8)
        self.assertEqual((image.x_offset, image.y_offset, image.angle), (1e-6, -2e-6, 30.0))

    def test_force_curve_segments(self):
        n = 10
        z = np.concatenate([np.linspace(0, 1e-6, 5), np.linspace(1e-6, 0, 5)])
        deflection = np.concatenate([np.zeros(3), [1e-9, 2e-9], [2e-9, 1e-9], np.zeros(3)])
        columns = np.stack([z, deflection, z])               # Raw, Defl, ZSnsr
        note = "SpringConstant: 2\rIndexes: 0,4,9\rDirection: NaN,1,-1,\r"
        path = write_ibw(self.folder / "fd.ibw", columns, steps=(1e-3, 1.0, 1.0, 1.0), units="m",
                         dim_units=("s", "", "", ""), labels={1: ["", "Raw", "Defl", "ZSnsr"]}, note=note)
        (curve,) = load_file(path)
        self.assertIsInstance(curve, SpectrumData)
        self.assertEqual((curve.x.name, curve.x.unit), ("Z sensor", "m"))
        force = curve.channel("Force", "forward")
        np.testing.assert_allclose(force.data, deflection[:4] * 2)
        retract = curve.channel("Defl", "backward")
        np.testing.assert_allclose(retract.x, z[4:n])
        self.assertEqual(curve.channel("Defl").unit, "m")

    def test_channel_names_and_other_versions(self):
        self.assertEqual(channel_name("AmplitudeRetrace"), ("Amplitude", "backward"))
        self.assertEqual(channel_name("Trace"), ("Trace", ""))
        old = self.folder / "old.ibw"
        old.write_bytes(struct.pack("<h", 2) + bytes(500))
        with self.assertRaises(ReaderError):
            load_file(old)


@unittest.skipUnless(REAL.exists(), "Asylum Research real files not available")
class RealAsylumFiles(unittest.TestCase):
    def test_image(self):
        (image,) = load_file(REAL / "sample_0.ibw")
        self.assertEqual(image.shape, (512, 512))
        self.assertEqual(image.channel_labels()[:4], ["Height (forward)", "Height (backward)", "ZSensor (forward)",
                                                      "ZSensor (backward)"])
        self.assertAlmostEqual(image.x_size, 8.0157e-7, delta=1e-10)
        self.assertEqual(image.channel("ZSensor").unit, "V")               # ZLVDTSens -1: not calibrated
        height = image.channel("Height", "forward").data
        self.assertTrue(10e-9 < np.ptp(height) < 50e-9)                      # molecules on a flat surface

        def levelled(z):
            z = np.array(z, dtype=float)
            x = np.arange(z.shape[1])
            for row in z:
                row -= np.polyval(np.polyfit(x, row, 1), x)
            return z

        def best(f, b, lag=10):
            inner = slice(lag, -lag)
            return max(np.corrcoef(f[:, inner].ravel(), np.roll(b, s, axis=1)[:, inner].ravel())[0, 1]
                       for s in range(-lag, lag + 1))
        forward, backward = levelled(height), levelled(image.channel("Height", "backward").data)
        self.assertGreater(best(forward, backward), 0.55)                   # the retrace overlays as read
        self.assertLess(best(forward, backward[:, ::-1]), 0.1)

    def test_force_curves(self):
        curve = load_file(REAL / "fmt-igor-fd_SiN_FD_plot.ibw")[0]
        self.assertEqual(curve.channel_labels(), ["Raw (forward)", "Defl (forward)", "Force (forward)",
                                                  "Raw (backward)", "Defl (backward)", "Force (backward)"])
        self.assertEqual(len(curve.x), 1008)
        self.assertEqual(curve.info["Spring constant"], (1.1841, "N/m"))
        approach = curve.channel("Force", "forward").data
        np.testing.assert_allclose(approach, curve.channel("Defl", "forward").data * 1.1841)
        self.assertTrue(1e-9 < np.ptp(approach) < 1e-6)                    # nN, not kN
        self.assertIsNotNone(curve.position)


if __name__ == "__main__":
    unittest.main()
