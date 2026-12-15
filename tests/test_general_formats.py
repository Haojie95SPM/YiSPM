# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the general formats (user's wish): NumPy arrays, MATLAB data, ordinary pictures as data, LF STM maps."""

from __future__ import annotations

import os
import struct
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from yispm.core.data import GridData, ImageData, MovieData, SpectrumData  # noqa: E402
from yispm.io import detect_reader, load_file  # noqa: E402
from yispm.io.general import matlab  # noqa: E402
from yispm.io.general.pictures import tiff_numbers  # noqa: E402


class _Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()


class TextColumnsTests(_Files):
    """Generic text data (user's wish): .dat and .txt files of numbers in columns, with or without a header."""

    def read(self, name: str, text: str, encoding: str = "utf-8"):
        path = self.dir / name
        path.write_bytes(text.encode(encoding))
        self.assertEqual(detect_reader(path).name, "Generic text data")
        (dataset,) = load_file(path)
        return dataset

    def test_columns_without_and_with_a_header(self):
        bias = np.linspace(-1, 1, 21)
        plain = self.read("plain.dat", "".join(f"{v:.4f}\t{v ** 2:.6f}\n" for v in bias))
        self.assertIsInstance(plain, SpectrumData)
        self.assertEqual((plain.x.name, [c.name for c in plain.channels]), ("Column 1", ["Column 2"]))
        np.testing.assert_allclose(plain.x.values, bias, atol=1e-4)
        named = self.read("named.txt", "# sample: TaS2\n# T = 4.2 K\nBias (mV)\tCurrent [nA]\tdI/dV (a.u.)\n"
                          + "".join(f"{v:.1f}\t{v * 2:.1f}\t{v * v:.1f}\n" for v in range(-5, 6)))
        self.assertEqual((named.x.name, named.x.unit), ("Bias", "V"))
        np.testing.assert_allclose(named.x.values, np.arange(-5, 6) * 1e-3)        # (mV: kept in V)
        self.assertEqual([(c.name, c.unit) for c in named.channels], [("Current", "A"), ("dI/dV", "a.u.")])
        np.testing.assert_allclose(named.channels[0].data, np.arange(-5, 6) * 2e-9)
        self.assertEqual((named.metadata["sample"], named.metadata["T"]), ("TaS2", "4.2 K"))
        units = self.read("units.dat", "Bias\tCurrent\nmV\tpA\n" + "".join(f"{k}\t{k * 2}\n" for k in range(5)))
        self.assertEqual([(units.x.name, units.x.unit), (units.channels[0].name, units.channels[0].unit)],
                         [("Bias", "V"), ("Current", "A")])                     # (a line of units)
        np.testing.assert_allclose(units.channels[0].data, np.arange(5) * 2e-12)
        saved = self.read("saved.txt", "# Bias (V) Current (A)\n" + "".join(f"{v:.3e} {v * 1e-9:.3e}\n"
                                                                              for v in (-1, -0.5, 0, 0.5, 1)))
        self.assertEqual((saved.x.name, saved.channels[0].name), ("Bias", "Current"))  # (names split at spaces)

    def test_separators_decimal_comma_and_missing_values(self):
        euro = self.read("euro.txt", "Energie;Signal\n" + "".join(f"{k / 5:.2f};{k:.2f}\n".replace(".", ",")
                                                                for k in range(6)))
        np.testing.assert_allclose(euro.x.values, np.arange(6) / 5)
        csv = self.read("table.txt", '"x","y1","y2"\n' + "".join(f"{k},{k * k},{k * 3}\n" for k in range(6)))
        self.assertEqual([c.name for c in csv.channels], ["y1", "y2"])
        gaps = self.read("gaps.txt", "a\tb\tc\n1\t2\t3\n4\t\t6\n7\t8\t9\n10\t11\t12\n")
        self.assertTrue(np.isnan(gaps.channels[0].data[1]))                      # (an empty field: missing)
        trailing = self.read("trailing.dat", "".join(f"{k}\t{k * 2}\t\n" for k in range(6)))
        self.assertEqual(len(trailing.channels), 1)                              # (a tab at each line's end)
        latin = self.read("latin.txt", "Z (\u00b5m)\tF (nN)\n" + "".join(f"{k}\t{k}\n" for k in range(5)),
                          encoding="latin-1")
        self.assertEqual(latin.x.unit, "m")
        footer = self.read("footer.dat", "Time (s)\tSignal (V)\n" + "".join(f"{k / 10}\t{k}\n" for k in range(5))
                           + "END of data\n")
        self.assertEqual((len(footer.x), footer.metadata["After the numbers"]), (5, "END of data"))

    def test_sweeps_rows_and_a_matrix(self):
        there_and_back = np.r_[np.linspace(-1, 1, 11), np.linspace(1, -1, 11)[1:]]
        sweep = self.read("sweep.dat", "".join(f"{v:.2f}\t{2 * v:.2f}\n" for v in there_and_back))
        self.assertEqual([c.label for c in sweep.channels], ["Column 2 (forward)", "Column 2 (backward)"])
        self.assertEqual(len(sweep.x), 11)
        single = self.read("single.txt", "".join(f"{v}\n" for v in np.random.default_rng(0).random(20)))
        self.assertEqual((single.x.name, len(single.x)), ("Point", 20))
        rows = self.read("rows.txt", " ".join(str(k) for k in range(20)) + "\n"
                         + " ".join(str(k * k) for k in range(20)) + "\n")
        self.assertEqual((rows.x.name, rows.channels[0].name, len(rows.x)), ("Row 1", "Row 2", 20))
        matrix = self.read("matrix.txt", "\n".join(" ".join(f"{v:.3f}" for v in row)
                                                  for row in np.arange(100.0 * 80).reshape(80, 100)) + "\n")
        self.assertIsInstance(matrix, ImageData)
        self.assertEqual(matrix.channels[0].data.shape, (80, 100))
        self.assertEqual(matrix.channels[0].data[0, 1], 1.0)                     # (the first row on top)

    def test_the_programs_own_curve_data_open_again(self):
        dataset = self.read("export.txt", "# YiSPM curve data\n# Content: 1 curve\n# File: a.dat\n"
                            "Bias (mV)\tLock-in X (\u00b5V)\n" + "".join(f"{k}\t{2 * k}\n" for k in range(-3, 4)))
        self.assertEqual([(dataset.x.name, dataset.x.unit), (dataset.channels[0].name, dataset.channels[0].unit)],
                         [("Bias", "V"), ("Lock-in X", "V")])
        np.testing.assert_allclose(dataset.channels[0].data, np.arange(-3, 4) * 2e-6)
        self.assertEqual(dataset.metadata["File"], "a.dat")

    def test_other_files_left_to_their_readers(self):
        from tests import synthetic_files as sf
        from yispm.io import ReaderError

        self.assertEqual(detect_reader(sf.write_nanonis_dat(self.dir / "spec.dat")).__name__, "NanonisSpecReader")
        long_header = "".join(f"Parameter {k}>Setting (V)\t{k}E-3\t\n" for k in range(300))  # (> the bytes sniffed)
        nanonis = self.dir / "long.dat"
        nanonis.write_text("Experiment\tbias spectroscopy\t\n" + long_header + "\n[DATA]\nBias calc (V)\tCurrent (A)\n"
                           + "".join(f"{v}\t{v * 1e-9}\n" for v in np.linspace(-1, 1, 11)), encoding="utf-8")
        self.assertEqual(detect_reader(nanonis).__name__, "NanonisSpecReader")
        tab_first = self.dir / "tabbed.dat"  # (a tab on the first line: no longer taken for a spectrum file)
        tab_first.write_text("Bias (V)\tCurrent (A)\n" + "".join(f"{v}\t{v}\n" for v in range(5)), encoding="utf-8")
        self.assertEqual(detect_reader(tab_first).name, "Generic text data")
        notes = self.dir / "notes.txt"
        notes.write_text("Measured on Monday.\nTip changed twice.\n", encoding="utf-8")
        binary = self.dir / "raw.dat"
        binary.write_bytes(bytes(range(256)) * 8)
        for path in (notes, binary):  # (not data / binary: not this reader's; refused as before)
            self.assertNotEqual(getattr(detect_reader(path), "name", None), "Generic text data")
            with self.assertRaises(ReaderError):
                load_file(path)
        reader = detect_reader(tab_first)
        self.assertFalse(reader.listed)                                          # (Supported formats: extensions)
        self.assertEqual(reader.patterns, ("*.dat", "*.txt"))

    def test_a_long_header_and_a_large_file(self):
        header = "".join(f"# note {k}: {'x' * 40}\n" for k in range(200))     # (> the bytes sniffed)
        dataset = self.read("long.txt", header + "".join(f"{k}\t{k * k}\n" for k in range(50)))
        self.assertEqual(len(dataset.x), 50)
        x = np.linspace(0, 1, 100_000)
        path = self.dir / "large.dat"
        np.savetxt(path, np.c_[x, np.sin(x)], header="t (s)\ta (V)", delimiter="\t", fmt="%.6g")
        (large,) = load_file(path)
        self.assertEqual((large.x.name, len(large.x), large.channels[0].name), ("t", 100_000, "a"))


class NumpyTests(_Files):
    def test_arrays_of_1_2_and_3_axes(self):
        image = np.arange(20.0 * 30).reshape(20, 30)
        np.save(self.dir / "map.npy", image)
        (dataset,) = load_file(self.dir / "map.npy")
        self.assertIsInstance(dataset, ImageData)
        np.testing.assert_array_equal(dataset.channels[0].data, image)     # first row on top
        self.assertEqual((dataset.x_size, dataset.y_size, dataset.xy_unit), (30.0, 20.0, "px"))
        columns = np.column_stack([np.linspace(-1, 1, 50), np.linspace(0, 5, 50) ** 2, np.ones(50)])
        np.save(self.dir / "curves.npy", columns)
        (curves,) = load_file(self.dir / "curves.npy")
        self.assertIsInstance(curves, SpectrumData)
        np.testing.assert_allclose(curves.x.values, columns[:, 0])        # the first column: X (monotonic)
        self.assertEqual(len(curves.channels), 2)
        stack = np.random.default_rng(1).random((7, 16, 24))                # (layers, rows, columns)
        np.save(self.dir / "stack.npy", stack)
        (grid,) = load_file(self.dir / "stack.npy")
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (16, 24, 7))
        np.testing.assert_allclose(grid.channels[0].data[:, :, 3], stack[3])
        np.save(self.dir / "objects.npy", np.array([{"a": 1}], dtype=object), allow_pickle=True)
        with self.assertRaises(Exception):                                  # (pickles are never loaded)
            load_file(self.dir / "objects.npy")

    def test_npz_with_x_named_and_complex(self):
        bias = np.linspace(-0.5, 0.5, 40)
        np.savez(self.dir / "spectra.npz", bias=bias, didv=bias ** 2, current=bias * 3,
                 fft=np.exp(1j * np.arange(5.0)), setpoint=np.array(0.1))
        datasets = load_file(self.dir / "spectra.npz")
        self.assertEqual(detect_reader(self.dir / "spectra.npz").name, "NumPy array")
        first = datasets[0]
        self.assertEqual(first.x.name, "bias")                             # named as an X
        self.assertEqual([c.name for c in first.channels], ["didv", "current"])
        self.assertEqual(first.metadata["setpoint"], 0.1)                  # one element: information
        names = [c.name for d in datasets for c in d.channels]
        self.assertIn("fft (real part)", names)
        self.assertIn("fft (imaginary part)", names)


class MatlabTests(_Files):
    def write(self, name: str, variables: dict, compression: bool) -> Path:
        from scipy.io import savemat  # (a writer of MAT files, to check our own reader against)

        path = self.dir / name
        savemat(path, variables, do_compression=compression)
        return path

    def test_variables_structures_cells_texts(self):
        for compression in (False, True):
            with self.subTest(compression=compression):
                path = self.write(f"m{compression}.mat", {
                    "img": np.arange(12.0).reshape(3, 4), "v": np.linspace(-1, 1, 5), "di": np.arange(5.0) ** 2,
                    "z": np.array([1 + 2j, 3 - 1j]), "flag": np.array([True, False, True]),
                    "s": {"bias": 0.25, "name": "Si(111)", "map": np.ones((2, 2), np.int16)},
                    "cel": np.array([np.arange(3.0), "abc"], dtype=object)}, compression)
                variables = matlab.read_variables(path.read_bytes())
                np.testing.assert_array_equal(variables["img"], np.arange(12.0).reshape(3, 4))  # (column-major)
                np.testing.assert_array_equal(variables["z"].ravel(), [1 + 2j, 3 - 1j])
                np.testing.assert_array_equal(variables["flag"].ravel(), [1.0, 0.0, 1.0])
                self.assertEqual(variables["s"]["name"], "Si(111)")
                self.assertEqual(float(variables["s"]["bias"].ravel()[0]), 0.25)
                self.assertEqual(variables["cel"][1], "abc")
                self.assertEqual(sorted(matlab.flattened(variables)),
                                 ["cel{1}", "cel{2}", "di", "flag", "img", "s.bias", "s.map", "s.name", "v", "z"])
                datasets = load_file(path)
                spectrum = datasets[0]
                self.assertEqual(spectrum.x.name, "v")
                self.assertEqual(spectrum.metadata["s.name"], "Si(111)")
                images = [d for d in datasets if isinstance(d, ImageData)]
                self.assertEqual(sorted(c.name for d in images for c in d.channels), ["img", "s.map"])

    def test_version_7_3_is_told(self):
        path = self.dir / "new.mat"
        path.write_bytes(b"MATLAB 7.3 MAT-file, Platform: x" + b" " * 480 + b"\x89HDF\r\n\x1a\n" + b"\0" * 64)
        self.assertEqual(detect_reader(path).name, "MATLAB data")
        with self.assertRaisesRegex(Exception, "7.3"):
            load_file(path)


def _exif_jpeg(image: QtGui.QImage, orientation: int) -> bytes:
    """A JPEG with an EXIF orientation (APP1 after its start)."""
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPG", 100)
    jpeg = bytes(buffer.data())
    tiff = b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<HHIHH", 0x0112, 3, 1,
                                                                                    orientation, 0) + b"\0\0\0\0"
    payload = b"Exif\x00\x00" + tiff
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload + jpeg[2:]


def _float_tiff(values: np.ndarray, rows_per_strip: int) -> bytes:
    """An uncompressed TIFF of float32 values, in strips."""
    rows, cols = values.shape
    strips = -(-rows // rows_per_strip)
    data = values.astype("<f4").tobytes()
    entries = [(256, 4, 1, cols), (257, 4, 1, rows), (258, 3, 1, 32), (259, 3, 1, 1), (262, 3, 1, 1),
               (273, 4, strips, None), (277, 3, 1, 1), (278, 4, 1, rows_per_strip), (279, 4, strips, None),
               (339, 3, 1, 3)]
    ifd_size = 2 + 12 * len(entries) + 4
    arrays_at = 8 + ifd_size
    data_at = arrays_at + 8 * strips
    offsets = [data_at + k * rows_per_strip * cols * 4 for k in range(strips)]
    counts = [min(rows_per_strip, rows - k * rows_per_strip) * cols * 4 for k in range(strips)]
    ifd = struct.pack("<H", len(entries))
    for tag, kind, count, value in entries:
        if tag in (273, 279):
            where = arrays_at + (0 if tag == 273 else 4 * strips)
            ifd += struct.pack("<HHII", tag, kind, count, where if count > 1 else (offsets if tag == 273 else counts)[0])
        elif kind == 3:
            ifd += struct.pack("<HHIHH", tag, kind, count, value, 0)
        else:
            ifd += struct.pack("<HHII", tag, kind, count, value)
    ifd += b"\0\0\0\0"
    return (b"II*\x00" + struct.pack("<I", 8) + ifd + struct.pack(f"<{strips}I", *offsets)
            + struct.pack(f"<{strips}I", *counts) + data)


class PictureTests(_Files):
    def test_grey_16_bit_and_colour(self):
        values = (np.arange(40 * 30).reshape(30, 40) * 50).astype(np.uint16)
        grey = QtGui.QImage(values.tobytes(), 40, 30, 80, QtGui.QImage.Format.Format_Grayscale16).copy()
        grey.save(str(self.dir / "deep.png"))
        (dataset,) = load_file(self.dir / "deep.png")
        self.assertEqual([c.name for c in dataset.channels], ["Intensity"])
        np.testing.assert_array_equal(dataset.channels[0].data, values)   # 16 bits kept
        self.assertEqual((dataset.x_size, dataset.y_size, dataset.xy_unit), (40.0, 30.0, "px"))
        colour = QtGui.QImage(8, 6, QtGui.QImage.Format.Format_RGB32)
        colour.fill(QtGui.QColor(200, 100, 50))
        colour.setPixelColor(0, 0, QtGui.QColor(0, 0, 255))
        colour.save(str(self.dir / "colour.bmp"))
        (dataset,) = load_file(self.dir / "colour.bmp")
        self.assertEqual([c.name for c in dataset.channels], ["Grey", "Red", "Green", "Blue"])
        self.assertEqual(dataset.channels[1].data[0, 1], 200.0)
        self.assertEqual(dataset.channels[3].data[0, 0], 255.0)                # (the top-left pixel)
        self.assertAlmostEqual(dataset.channels[0].data[0, 1], 0.299 * 200 + 0.587 * 100 + 0.114 * 50)

    def test_exif_orientation_applied(self):
        image = QtGui.QImage(20, 10, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor("white"))
        (self.dir / "photo.jpg").write_bytes(_exif_jpeg(image, 6))          # 6: turned a quarter clockwise
        (dataset,) = load_file(self.dir / "photo.jpg")
        self.assertEqual(dataset.channels[0].data.shape, (20, 10))          # shown upright: 10 wide, 20 high

    def test_float_tiff_as_stored(self):
        values = np.random.default_rng(3).normal(size=(9, 7)).astype(np.float32)
        raw = _float_tiff(values, rows_per_strip=4)
        np.testing.assert_array_equal(tiff_numbers(raw), values)
        (self.dir / "heights.tif").write_bytes(raw)
        self.assertEqual(detect_reader(self.dir / "heights.tif").name, "Picture")
        (dataset,) = load_file(self.dir / "heights.tif")
        np.testing.assert_array_equal(dataset.channels[0].data, values.astype(float))

    def test_animated_gif_is_a_movie(self):
        from yispm.gui.video import write_gif

        frames = []
        for shade in (0, 120, 240):
            frame = QtGui.QImage(16, 12, QtGui.QImage.Format.Format_RGB32)
            frame.fill(QtGui.QColor(shade, shade, shade))
            frames.append(frame)
        write_gif(self.dir / "anim.gif", frames, fps=5)
        (movie,) = load_file(self.dir / "anim.gif")
        self.assertIsInstance(movie, MovieData)
        self.assertEqual(len(movie.channels), 3)
        self.assertEqual([round(float(c.data.mean())) for c in movie.channels], [0, 120, 240])
        self.assertAlmostEqual(movie.frame_delay, 0.2)


class LfTests(_Files):
    def write(self, name: str, cols: int, rows: int, layers: int, data: np.ndarray) -> Path:
        header = bytearray(2112)
        struct.pack_into("<ii", header, 406, cols, rows)
        struct.pack_into("<h", header, 480, layers)
        struct.pack_into("<ff", header, 1046, 100.0, 0.5)     # 100 mV, 0.5 nA
        struct.pack_into("<f", header, 1058, 250.0)           # 250 Å
        struct.pack_into("<ff", header, 1280, -0.02, 0.02)    # -20 … 20 mV
        path = self.dir / name
        path.write_bytes(bytes(header) + data.astype("<u2").tobytes())
        return path

    def test_map_and_topography(self):
        data = np.arange(5 * 4 * 6, dtype=np.uint16).reshape(5, 4, 6)       # (biases, lines, points)
        path = self.write("map.1fl", 6, 4, 5, data)
        self.assertEqual(detect_reader(path).name, "LF dI/dV map")
        (grid,) = load_file(path)
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (4, 6, 5))
        np.testing.assert_allclose(grid.sweep.values, np.linspace(-0.02, 0.02, 5))
        np.testing.assert_array_equal(grid.channels[0].data[:, :, 2], data[2])
        self.assertAlmostEqual(grid.x_size, 250e-10)
        self.assertEqual(grid.metadata["Bias set point (mV)"], 100.0)
        topography = self.write("topo.tfr", 6, 4, 1, data[:1])
        (image,) = load_file(topography)
        self.assertIsInstance(image, ImageData)
        np.testing.assert_array_equal(image.channels[0].data, data[0])
        short = self.dir / "short.1fl"
        short.write_bytes(self.write("x.1fl", 6, 4, 5, data).read_bytes()[:2200])  # (its values cut)
        with self.assertRaises(Exception):
            load_file(short)


if __name__ == "__main__":
    unittest.main()
