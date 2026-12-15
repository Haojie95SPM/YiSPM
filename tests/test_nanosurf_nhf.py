# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the ``.nhf`` (HDF5) reader on synthetic files written after the format's layout (the manufacturer's
published readers): no example file was available."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import h5py
import numpy as np

import yispm.io  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import ReaderError, detect_reader, load_file
from yispm.io.nanosurf.nhf import NanosurfNhfReader

INT32_MIN, INT32_MAX = -2 ** 31, 2 ** 31 - 1


def scaled(values: np.ndarray, low: float, high: float, version=(2, 0)) -> np.ndarray:
    """int32 raw values whose calibration [low, high] gives ``values`` (2.x: the range without the minimum)."""
    raw_low = INT32_MIN + 1 if version >= (2, 0) else INT32_MIN
    return np.round((values - low) / (high - low) * (INT32_MAX - raw_low) + raw_low).astype(np.int32)


def channel(group, key: str, name: str, raw: np.ndarray, low: float, high: float, unit: str, version=(2, 0), **attrs):
    dataset = group.create_dataset(key, data=raw)
    prefix = "signal" if version >= (2, 0) else "base"
    dataset.attrs["signal_name" if version >= (2, 0) else "name"] = name
    dataset.attrs[f"{prefix}_calibration_min"] = low
    dataset.attrs[f"{prefix}_calibration_max"] = high
    dataset.attrs[f"{prefix}_calibration_unit"] = unit
    for key2, value in attrs.items():
        dataset.attrs[key2] = value
    return dataset


class SyntheticNhf(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.folder = Path(self._folder.name)

    def tearDown(self):
        self._folder.cleanup()

    def image_file(self, lines_written: int | None = None) -> tuple[Path, np.ndarray]:
        nx, ny = 4, 3
        height = np.arange(ny * nx, dtype=float).reshape(ny, nx) * 1e-9  # [line from the bottom, point]
        path = self.folder / "scan.nhf"
        with h5py.File(path, "w") as f:
            f.attrs["nsf_file_version_major"], f.attrs["nsf_file_version_minor"] = 2, 1
            m = f.create_group("measurement_0")
            m.attrs.update({"measurement_name": "Topography", "group_type": "image_line_based",
                            "rect_axis_size": [ny, nx], "rect_axis_range": [3e-6, 4e-6], "scanner_offset_x": 1e-6,
                            "scanner_offset_y": -2e-6, "scanner_rotation": 30.0,
                            "spm_probe_calibration_spring_constant": 2.5})
            for segment, offset in (("Forward", 0.0), ("Backward", 1e-9)):
                s = m.create_group(f"segment_{segment.lower()}")
                s.attrs["segment_name"] = segment
                raw = scaled((height + offset).reshape(-1), -1e-6, 1e-6)
                if lines_written is not None:
                    raw[lines_written * nx:] = INT32_MIN  # (not measured)
                channel(s, "ch0", "Z-Axis Sensor", raw, -1e-6, 1e-6, "meter (m)")
                channel(s, "ch1", "Deflection", scaled(np.full(nx * ny, 0.25), 0.0, 1.0), 0.0, 1.0, "volt (V)")
        return path, height

    def test_image_orientation_frame_and_values(self):
        path, height = self.image_file()
        self.assertIs(detect_reader(path), NanosurfNhfReader)
        (image,) = load_file(path)
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["Z-Axis Sensor (forward)", "Deflection (forward)",
                                                  "Z-Axis Sensor (backward)", "Deflection (backward)"])
        np.testing.assert_allclose(image.channel("Z-Axis Sensor", "forward").data, height[::-1], atol=1e-15)
        np.testing.assert_allclose(image.channel("Z-Axis Sensor", "backward").data, height[::-1] + 1e-9, atol=1e-15)
        self.assertEqual(image.channel("Deflection", "forward").unit, "V")
        self.assertEqual((image.x_size, image.y_size), (4e-6, 3e-6))      # (rect_axis_range is [y, x])
        self.assertEqual((image.x_offset, image.y_offset, image.angle), (1e-6, -2e-6, 30.0))
        self.assertEqual(image.info["Spring constant"], (2.5, "N/m"))

    def test_stopped_scan(self):
        path, _ = self.image_file(lines_written=2)
        (image,) = load_file(path)
        z = image.channel("Z-Axis Sensor", "forward").data
        self.assertTrue(np.isnan(z[0]).all())        # (the top line: never scanned)
        self.assertFalse(np.isnan(z[1:]).any())

    def test_calibration_graph(self):
        """A channel stored as the raw signal, shown as its selected signal: raw → volts → metres."""
        path = self.folder / "calibrated.nhf"
        raw = np.array([0, 100, 200, 300], dtype=np.int32)
        with h5py.File(path, "w") as f:
            f.attrs["nsf_file_version_major"], f.attrs["nsf_file_version_minor"] = 2, 0
            cal = f.create_group("calibration")
            cal.attrs["group_type"] = "calibration"
            for key, source, sink, unit_src, unit_sink, params, way in (
                    ("c0", "defl-raw", "defl-volt", "int", "volt (V)", [0.01, -1.0], "two_way"),
                    ("c1", "defl-volt", "defl-metre", "volt (V)", "nanometer (nm)", [50.0, 0.0], "right")):
                d = cal.create_dataset(key, data=np.zeros(1))
                d.attrs.update({"signal_calibration_id": key, "signal_source_id": source, "signal_sink_id": sink,
                                "signal_source_unit": unit_src, "signal_sink_unit": unit_sink,
                                "signal_mapping_type": "linear", "signal_mapping_parameters": params,
                                "signal_invertibility": way})
            m = f.create_group("m")
            m.attrs.update({"measurement_name": "Scan", "group_type": "image_line_based", "rect_axis_size": [2, 2],
                            "rect_axis_range": [1e-6, 1e-6]})
            s = m.create_group("s")
            s.attrs["segment_name"] = "Forward"
            channel(s, "d", "Deflection", raw, 0.0, 1.0, "int", signal_id="defl-raw", signal_selected="defl-metre")
        (image,) = load_file(path)
        deflection = image.channel("Deflection", "forward")
        self.assertEqual(deflection.unit, "m")
        expected = ((raw * 0.01 - 1.0) * 50.0 * 1e-9).reshape(2, 2)[::-1]
        np.testing.assert_allclose(deflection.data, expected)

    def test_spectroscopy_grid_in_snake_order(self):
        nx, ny, n = 3, 2, 5
        path = self.folder / "map.nhf"
        with h5py.File(path, "w") as f:
            f.attrs["nsf_file_version_major"], f.attrs["nsf_file_version_minor"] = 2, 0
            m = f.create_group("spec")
            m.attrs.update({"measurement_name": "Force map", "group_type": "spectroscopy", "rect_axis_size": [ny, nx],
                            "rect_axis_range": [2e-6, 3e-6]})
            for segment, sign in (("Approach", 1.0), ("Retract 1", -1.0), ("Wait", 0.0)):
                s = m.create_group(segment.replace(" ", "_"))
                s.attrs["segment_name"] = segment
                z, defl = [], []
                for k in range(nx * ny):  # (k: the order measured, snake from the bottom-left corner)
                    zz = np.linspace(0, 1e-6, n) if sign >= 0 else np.linspace(1e-6, 0, n)
                    z.append(zz)
                    defl.append(np.full(n, float(k)))
                sizes = s.create_dataset("block_sizes", data=np.full(nx * ny, n, dtype=np.int64))
                sizes.attrs["dataset_block_size_id"] = "blocks"
                for key, name, values, unit in (("z", "Position Z", np.concatenate(z), "meter (m)"),
                                                ("d", "Deflection", np.concatenate(defl), "volt (V)")):
                    d = channel(s, key, name, values.astype(float), 0.0, 1.0, unit,
                                dataset_block_size_source="blocks", signal_data_pattern="snake")
            coords_x = m.create_dataset("cx", data=np.arange(nx * ny, dtype=float))
            coords_x.attrs["signal_name"] = "coordinates_x"
            coords_y = m.create_dataset("cy", data=np.arange(nx * ny, dtype=float) * 10)
            coords_y.attrs["signal_name"] = "coordinates_y"
        (grid,) = load_file(path)
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape[:2], (ny, nx))
        self.assertEqual(grid.channel_labels(), ["Deflection (forward)", "Deflection (backward)"])
        self.assertEqual((grid.sweep.name, grid.sweep.unit), ("Position Z", "m"))
        number = grid.channel("Deflection", "forward").data[:, :, 0]
        # bottom row (row 1): curves 0, 1, 2 left to right; top row: 3, 4, 5 from the right (snake)
        np.testing.assert_array_equal(number, [[5, 4, 3], [0, 1, 2]])
        np.testing.assert_array_equal(grid.positions[..., 0], [[5, 4, 3], [0, 1, 2]])
        self.assertIn("Wait", grid.info["Segments"])

    def test_version_1_image_and_single_curve(self):
        path = self.folder / "old.nhf"
        with h5py.File(path, "w") as f:
            f.attrs["nsf_file_version_major"], f.attrs["nsf_file_version_minor"] = 1, 1
            m = f.create_group("m0")
            m.attrs.update({"name": "Image", "measurement_type": "image_line_based", "image_points_per_line": 2,
                            "image_number_of_lines": 2, "image_size_x": 1e-6, "image_size_y": 1e-6})
            s = m.create_group("s0")
            s.attrs["name"] = "Forward"
            values = np.array([0.0, 1.0, 2.0, 3.0]) * 1e-9  # (1.1: the raw minimum means "not measured": a range
            channel(s, "c", "Height", scaled(values, -1e-8, 1e-8, (1, 1)), -1e-8, 1e-8, "m", version=(1, 1))  # around)
            p = f.create_group("m1")
            p.attrs.update({"name": "Point", "measurement_type": "spectroscopy_grid"})
            for segment in ("Approach", "Retract"):
                s = p.create_group(segment)
                s.attrs["name"] = segment
                channel(s, "z", "Position Z", np.linspace(0, 1e-6, 4), 0.0, 1.0, "m", version=(1, 1))
                channel(s, "d", "Deflection", np.arange(4.0), 0.0, 1.0, "V", version=(1, 1))
                s.create_dataset("channel_data_offsets", data=np.array([0]))
                s.create_dataset("number_of_datapoints_acquired", data=np.array([4]))
        image, curve = load_file(path)
        np.testing.assert_allclose(image.channels[0].data, values.reshape(2, 2)[::-1], atol=1e-15)
        self.assertIsInstance(curve, SpectrumData)
        self.assertEqual(curve.channel_labels(), ["Deflection (forward)", "Deflection (backward)"])
        np.testing.assert_allclose(curve.x.values, np.linspace(0, 1e-6, 4))

    def test_not_these_files(self):
        path = self.folder / "other.nhf"
        with h5py.File(path, "w") as f:
            f.create_dataset("x", data=np.zeros(3))
        with self.assertRaises(ReaderError):
            load_file(path)
        newer = self.folder / "newer.nhf"
        with h5py.File(newer, "w") as f:
            f.attrs["nsf_file_version_major"], f.attrs["nsf_file_version_minor"] = 3, 0
        with self.assertRaises(ReaderError) as error:
            load_file(newer)
        self.assertIn("3.0", str(error.exception))


if __name__ == "__main__":
    unittest.main()
