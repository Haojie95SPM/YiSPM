# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the JPK readers: small synthetic files (a TIFF image, a force curve zip), and the real example files
("Real file examples/JPK", from open-source projects' test data, see SOURCE.md there)."""

from __future__ import annotations

import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

import yispm.io.jpk  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import detect_reader, load_file
from yispm.io.jpk.jpk import JPKForceReader, JPKImageReader, parse_properties

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "JPK"


def _entry(tag: int, kind: int, count: int, value: bytes, extra: bytearray, base: int) -> bytes:
    """A TIFF IFD entry; values longer than 4 bytes go to ``extra`` (at ``base`` + its length)."""
    if len(value) <= 4:
        return struct.pack("<HHI", tag, kind, count) + value.ljust(4, b"\0")
    offset = base + len(extra)
    extra.extend(value)
    return struct.pack("<HHI", tag, kind, count) + struct.pack("<I", offset)


def write_jpk_tiff(path: Path, channels: list[tuple[str, bool, np.ndarray, float, float, str]],
                   u: float = 1e-6, v: float = 1e-6) -> Path:
    """A JPK TIFF: an empty first IFD with the frame, then one int32 IFD per (name, retrace, raw, multiplier,
    offset, unit) with a single LinearScaling slot "nominal"."""
    out = bytearray(b"II*\x00" + struct.pack("<I", 8))

    def directory(tags: list[tuple[int, int, int, bytes]]) -> int:
        start = len(out)
        size = 2 + 12 * len(tags) + 4
        extra = bytearray()
        entries = b"".join(_entry(t, k, n, val, extra, start + size) for t, k, n, val in sorted(tags))
        out.extend(struct.pack("<H", len(tags)) + entries + b"\0\0\0\0" + extra)
        return start

    def text(s: str) -> tuple[int, int, bytes]:
        data = s.encode() + b"\0"
        return 2, len(data), data

    def double(x: float) -> tuple[int, int, bytes]:
        return 12, 1, struct.pack("<d", x)

    pointers = [directory([(0x8000, *text("6.0")), (0x8040, *double(0.0)), (0x8041, *double(0.0)),
                           (0x8042, *double(u)), (0x8043, *double(v)), (0x8044, *double(0.0))])]
    for name, retrace, raw, multiplier, offset, unit in channels:
        raw = np.asarray(raw, "<i4")
        data_offset = len(out)
        out.extend(raw.tobytes())
        rows, cols = raw.shape
        pointers.append(directory([
            (256, 4, 1, struct.pack("<I", cols)), (257, 4, 1, struct.pack("<I", rows)), (258, 3, 1, b"\x20\0"),
            (259, 3, 1, b"\1\0"), (273, 4, 1, struct.pack("<I", data_offset)),
            (279, 4, 1, struct.pack("<I", raw.nbytes)), (339, 3, 1, b"\2\0"),
            (0x8050, *text(name)), (0x8051, 4, 1, struct.pack("<I", int(retrace))), (0x8080, 4, 1, b"\1\0\0\0"),
            (0x8081, *text("nominal")), (0x8090, *text("nominal")), (0x80A2, *text(unit)),
            (0x80A3, *text("LinearScaling")), (0x80A4, *double(multiplier)), (0x80A5, *double(offset))]))
    for k, start in enumerate(pointers):  # chain the directories
        (count,) = struct.unpack_from("<H", out, start)
        following = pointers[k + 1] if k + 1 < len(pointers) else 0
        struct.pack_into("<I", out, start + 2 + 12 * count, following)
    struct.pack_into("<I", out, 4, pointers[0])
    path.write_bytes(bytes(out))
    return path


def write_jpk_force(path: Path, extend: dict, retract: dict) -> Path:
    """A one-curve JPK force zip: {channel: int16 values}; height in m through "nominal", vDeflection through
    volts → distance → force."""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("header.properties", "#test\nforce-scan-series.header.position.x=1.0E-6\n"
                                              "force-scan-series.header.position.y=-2.0E-6\n")
        for index, (style, channels) in enumerate((("extend", extend), ("retract", retract))):
            lines = [f"force-segment-header.settings.style={style}",
                     f"channels.list={' '.join(channels)}"]
            for name, values in channels.items():
                prefix = f"channel.{name}."
                lines += [prefix + f"data.file.name=channels/{name}.dat", prefix + "data.type=short",
                          prefix + "data.encoder.type=signedshort", prefix + "data.encoder.scaling.offset=0.0",
                          prefix + "data.encoder.scaling.multiplier=0.001", prefix + "data.encoder.scaling.unit.unit=V"]
                if name == "height":
                    lines += [prefix + "conversion-set.conversions.base=volts",
                              prefix + "conversion-set.conversions.default=calibrated",
                              prefix + "conversion-set.conversions.list=nominal calibrated",
                              prefix + "conversion-set.conversion.calibrated.type=file",
                              prefix + "conversion-set.conversion.nominal.base-calibration-slot=volts",
                              prefix + "conversion-set.conversion.nominal.scaling.multiplier=1.0E-6",
                              prefix + "conversion-set.conversion.nominal.scaling.offset=0.0",
                              prefix + "conversion-set.conversion.nominal.scaling.unit.unit=m"]
                else:
                    lines += [prefix + "conversion-set.conversions.base=volts",
                              prefix + "conversion-set.conversions.default=force",
                              prefix + "conversion-set.conversions.list=distance force",
                              prefix + "conversion-set.conversion.distance.base-calibration-slot=volts",
                              prefix + "conversion-set.conversion.distance.scaling.multiplier=5.0E-8",
                              prefix + "conversion-set.conversion.distance.scaling.offset=0.0",
                              prefix + "conversion-set.conversion.distance.scaling.unit.unit=m",
                              prefix + "conversion-set.conversion.force.base-calibration-slot=distance",
                              prefix + "conversion-set.conversion.force.scaling.multiplier=0.1",
                              prefix + "conversion-set.conversion.force.scaling.offset=0.0",
                              prefix + "conversion-set.conversion.force.scaling.unit.unit=N"]
                archive.writestr(f"segments/{index}/channels/{name}.dat", np.asarray(values, ">i2").tobytes())
            archive.writestr(f"segments/{index}/segment-header.properties", "\n".join(lines))
    return path


class SyntheticJPKTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_image_slots_and_orientation(self):
        raw = np.arange(12).reshape(3, 4) * 1000
        path = write_jpk_tiff(self.folder / "a.jpk", [("height", False, raw, 1e-12, 5e-9, "m"),
                                                      ("height", True, raw * 2, 1e-12, 0.0, "m")], u=4e-7, v=3e-7)
        self.assertIs(detect_reader(path), JPKImageReader)
        (image,) = load_file(path)
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["height (forward)", "height (backward)"])
        np.testing.assert_allclose(image.channels[0].data, raw[::-1] * 1e-12 + 5e-9)  # first stored row: the bottom
        self.assertAlmostEqual(image.x_size, 4e-7)
        self.assertAlmostEqual(image.x_offset, 2e-7)                         # the centre of a frame from (0, 0)
        self.assertAlmostEqual(image.y_offset, 1.5e-7)

    def test_force_curve_conversions(self):
        z = np.arange(5) * 100
        path = write_jpk_force(self.folder / "c.jpk-force", {"height": z, "vDeflection": np.arange(5)},
                               {"height": z[::-1], "vDeflection": np.arange(5)[::-1] * 2})
        self.assertIs(detect_reader(path), JPKForceReader)
        (curve,) = load_file(path)
        self.assertIsInstance(curve, SpectrumData)
        self.assertEqual((curve.x.name, curve.x.unit), ("Height (piezo)", "m"))  # "calibrated": an external file
        np.testing.assert_allclose(curve.x.values, z * 0.001 * 1e-6)
        force = curve.channel("Vertical deflection", "forward")
        self.assertEqual(force.unit, "N")
        np.testing.assert_allclose(force.data, np.arange(5) * 0.001 * 5e-8 * 0.1)
        retract = curve.channel("Vertical deflection", "backward")
        np.testing.assert_allclose(retract.x, z[::-1] * 1e-9)
        self.assertEqual(curve.position, (1e-6, -2e-6))

    def test_properties(self):
        props = parse_properties("# comment\na.b=1\\:2\nc = x y\n")
        self.assertEqual(props, {"a.b": "1:2", "c": "x y"})


@unittest.skipUnless(REAL.exists(), "JPK real files not available")
class RealJPKFiles(unittest.TestCase):
    def test_image(self):
        (image,) = load_file(REAL / "sample_0.jpk")
        self.assertEqual(image.shape, (256, 256))
        self.assertEqual(image.channel_labels()[:2], ["Height (backward)", "Height (measured) (backward)"])
        self.assertEqual(image.channel("Lock-In Phase").unit, "deg")
        self.assertAlmostEqual(image.x_size, 326.9e-9, delta=0.1e-9)
        self.assertAlmostEqual(image.angle, 90.0)

    def test_qi_image(self):
        (image,) = load_file(REAL / "sample_0.jpk-qi-image")
        self.assertEqual(image.shape, (100, 100))
        self.assertEqual(image.channel("Adhesion").unit, "N")
        self.assertTrue(1e-11 < np.median(image.channel("Adhesion").data) < 1e-8)

    def test_force_curve(self):
        (curve,) = load_file(REAL / "fmt-jpk-fd_spot3-0192.jpk-force")
        self.assertEqual(curve.x.name, "Height (strain gauge)")
        self.assertEqual(len(curve.x), 2000)
        force = curve.channel("Vertical deflection", "forward")
        self.assertEqual(force.unit, "N")
        self.assertTrue(1e-10 < np.ptp(force.data) < 1e-7)                  # nN on a cell, not kN
        self.assertEqual(curve.position, (-1.6666666666666667e-5, -1.6666666666666667e-5))

    def test_force_map(self):
        (grid,) = load_file(REAL / "fmt-jpk-fd_map2x2_extracted.jpk-force-map")
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape[:2], (10, 10))
        measured = np.isfinite(grid.channel("Vertical deflection", "forward").data).any(axis=2)
        self.assertEqual(int(measured.sum()), 4)                              # the 4 curves kept in this file
        self.assertAlmostEqual(grid.x_size, 6e-4)
        self.assertEqual(grid.sweep.unit, "m")


if __name__ == "__main__":
    unittest.main()
