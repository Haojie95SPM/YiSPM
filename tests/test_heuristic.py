# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Heuristic Open: reading any file from a described layout, the suggestions, the window."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import ImageData, SpectrumData  # noqa: E402
from yispm.gui import clipboard  # noqa: E402
from yispm.io import ReaderError, heuristic, load_file  # noqa: E402
from yispm.io.heuristic import RawLayout  # noqa: E402

REAL = Path(__file__).resolve().parents[1] / "Real file examples"
RNG = np.random.default_rng(0)
Y, X = np.mgrid[0:256, 0:256]
SMOOTH = 1000 * np.sin(X / 9.0) * np.cos(Y / 13.0) + 3 * X + RNG.normal(0, 20, (256, 256))


def tearDownModule():
    clipboard.release_clipboard()


class Files:
    """Small files of known layout."""

    def __init__(self, folder: Path):
        self.folder = folder

    def int16_with_text_header(self) -> Path:
        header = ("Scan file\nSize: 256 x 256\n" + "x" * 400 + "\n").encode().ljust(512, b" ")
        path = self.folder / "a.raw"
        path.write_bytes(header + SMOOTH.astype("<i2").tobytes())
        return path

    def float32_big_endian_not_square(self) -> Path:
        path = self.folder / "b.bin"
        path.write_bytes((SMOOTH[:96, :128] * 1e-3).astype(">f4").tobytes())
        return path

    def uint16_three_images_padded_header(self) -> Path:
        images = [(SMOOTH[k * 64:(k + 1) * 64, :64] + 32768).astype("<u2") for k in range(3)]
        path = self.folder / "c.dat"
        path.write_bytes(b"HEADER v1\n".ljust(1000, b"\x00") + np.stack(images).tobytes())
        return path

    def ascii_matrix(self, decimal_comma: bool = False) -> Path:
        rows = ["\t".join(f"{v:.4f}" for v in row) for row in SMOOTH[:50, :60]]
        if decimal_comma:
            rows = [row.replace(".", ",") for row in rows]
        path = self.folder / ("d_comma.txt" if decimal_comma else "d.txt")
        path.write_text("\n".join(["# exported", "Width: 10 nm", "Data:"] + rows))
        return path

    def xyz(self) -> Path:
        points = [f"{i * 0.1:.3f} {j * 0.2:.3f} {SMOOTH[j, i]:.3f}" for j in range(20) for i in range(30)]
        path = self.folder / "e.xyz"
        path.write_text("X Y Z\n" + "\n".join(points))
        return path

    def curves(self) -> Path:
        path = self.folder / "f.dat"
        path.write_text("Bias\tCurrent\n" + "\n".join(f"{v:.4f}\t{v ** 3:.6f}" for v in np.linspace(-1, 1, 300)))
        return path


class LayoutTests(unittest.TestCase):
    def test_data_types(self):
        self.assertEqual(RawLayout(data_type="int16", big_endian=True).dtype(), np.dtype(">i2"))
        self.assertEqual(RawLayout(data_type="int16", unsigned=True).dtype(), np.dtype("<u2"))
        self.assertEqual(RawLayout(data_type="float64").dtype(), np.dtype("<f8"))
        self.assertEqual(RawLayout(header_size=10, columns=4, rows=3, images=2, image_gap=6).bytes_needed(),
                         10 + 48 + 6)

    def test_settings_round_trip(self):
        layout = RawLayout(data_type="float32", big_endian=True, columns=12, use_z=False, z_unit="pA")
        self.assertEqual(RawLayout.from_dict(layout.to_dict()), layout)
        self.assertEqual(RawLayout.from_dict({"columns": "7", "unknown": 1, "data_type": "bad"}).columns, 7)
        self.assertEqual(RawLayout.from_dict({"data_type": "bad"}).data_type, "int16")
        self.assertIn("float32 big endian, 12 × 256", layout.describe())


class ReadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.files = Files(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_binary_image(self):
        path = self.files.int16_with_text_header()
        layout = RawLayout(header_size=512, columns=256, rows=256, x_amplitude=20, y_amplitude=10,
                           z_amplitude=2, z_unit="nm")
        image = heuristic.read_raw(path, layout)
        self.assertIsInstance(image, ImageData)
        self.assertEqual((image.x_size, image.y_size, image.xy_unit), (20e-9, 10e-9, "m"))
        z = image.channels[0].data
        self.assertAlmostEqual(float(np.nanmin(z)), 0.0)            # range mode: 0 ... Z amplitude
        self.assertAlmostEqual(float(np.nanmax(z)), 2e-9)
        raw = SMOOTH.astype("<i2").astype(float)
        np.testing.assert_allclose(z, (raw - raw.min()) * 2e-9 / np.ptp(raw))
        flipped = heuristic.read_raw(path, layout.__class__(**{**layout.to_dict(), "invert_y": True}))
        np.testing.assert_allclose(flipped.channels[0].data, z[::-1])
        factor = heuristic.read_raw(path, RawLayout(header_size=512, z_mode="factor", z_amplitude=1, z_unit="pm"))
        np.testing.assert_allclose(factor.channels[0].data, raw * 1e-12)
        self.assertIn("File header", image.metadata)                 # the text before the data
        self.assertEqual(image.source_format, heuristic.SOURCE_FORMAT)

    def test_raw_values_and_errors(self):
        path = self.files.int16_with_text_header()
        image = heuristic.read_raw(path, RawLayout(header_size=512, use_z=False, x_unit="px"))
        self.assertEqual((image.channels[0].unit, image.x_size, image.xy_unit), ("a.u.", 0.0, "px"))
        with self.assertRaises(ReaderError):  # one row too many
            heuristic.read_raw(path, RawLayout(header_size=512, rows=257))

    def test_bytes_between_images(self):
        path = self.dir / "gap.bin"
        a, b = np.arange(16, dtype="<i2"), np.arange(16, 32, dtype="<i2")
        path.write_bytes(b"H" * 8 + a.tobytes() + b"\xff" * 4 + b.tobytes())
        stack = heuristic.read_raw(path, RawLayout(header_size=8, columns=4, rows=4, images=2, image_gap=4,
                                                   use_z=False))
        np.testing.assert_array_equal(stack.channels[1].data.ravel(), np.arange(16, 32))
        self.assertEqual([c.name for c in stack.channels], ["Z #1", "Z #2"])

    def test_ascii_formats(self):
        matrix = heuristic.read_raw(self.files.ascii_matrix(), RawLayout(
            data_type="ascii", header_size=3, columns=60, rows=50, use_z=False))
        np.testing.assert_allclose(matrix.channels[0].data, np.round(SMOOTH[:50, :60], 4))
        comma = heuristic.read_raw(self.files.ascii_matrix(decimal_comma=True), RawLayout(
            data_type="ascii", header_size=3, columns=60, rows=50, use_z=False, decimal_comma=True))
        np.testing.assert_allclose(comma.channels[0].data, matrix.channels[0].data)
        xyz = heuristic.read_raw(self.files.xyz(), RawLayout(data_type="ascii", ascii_mode="xyz", header_size=1,
                                                              x_unit="nm", use_z=False))
        np.testing.assert_allclose(xyz.channels[0].data, np.round(SMOOTH[:20, :30], 3)[::-1])  # top = largest y
        self.assertAlmostEqual(xyz.x_size, 3.0e-9)   # 30 points 0.1 nm apart
        self.assertAlmostEqual(xyz.y_size, 4.0e-9)   # 20 points 0.2 nm apart
        curves = heuristic.read_raw(self.files.curves(), RawLayout(
            data_type="ascii", kind="curve", header_size=1, columns=2, rows=300, x_unit="V", use_z=False))
        self.assertIsInstance(curves, SpectrumData)
        np.testing.assert_allclose(curves.x.values, np.linspace(-1, 1, 300), atol=1e-4)
        self.assertEqual(curves.x.unit, "V")


class SuggestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.files = Files(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, path: Path, **expected):
        layout = heuristic.suggest_all(path)
        for key, value in expected.items():
            self.assertEqual(getattr(layout, key), value, f"{path.name}: {key} ({layout.describe()})")
        heuristic.read_raw(path, layout)  # and the suggestion can be read
        return layout

    def test_binary_files(self):
        self.check(self.files.int16_with_text_header(), data_type="int16", big_endian=False, header_size=512,
                   columns=256, rows=256, images=1)
        self.check(self.files.float32_big_endian_not_square(), data_type="float32", big_endian=True,
                   header_size=0, columns=128, rows=96, images=1)
        self.check(self.files.uint16_three_images_padded_header(), data_type="int16", unsigned=True,
                   header_size=1000, columns=64, rows=64, images=3)

    def test_text_files(self):
        self.check(self.files.ascii_matrix(), data_type="ascii", ascii_mode="matrix", header_size=3,
                   columns=60, rows=50, kind="image")
        self.check(self.files.xyz(), data_type="ascii", ascii_mode="xyz", header_size=1, columns=30, rows=20)
        self.check(self.files.curves(), data_type="ascii", kind="curve", header_size=1, columns=2, rows=300)

    def test_single_suggestions(self):
        path = self.files.int16_with_text_header()
        layout = RawLayout(data_type="int16", columns=256, rows=256)
        self.assertEqual(heuristic.suggest_header(path, layout).header_size, 512)  # data end the file
        layout = RawLayout(data_type="int16", header_size=512, columns=1, rows=1)
        sized = heuristic.suggest_size(path, layout)
        self.assertEqual((sized.columns, sized.rows), (256, 256))
        self.assertEqual(heuristic.suggest_images(path, RawLayout(header_size=512, columns=128, rows=128)).images, 4)
        kept = heuristic.suggest_all(path, RawLayout(header_size=100), keep_header=True)  # "Fixed"
        self.assertEqual(kept.header_size, 100)

    @unittest.skipUnless(REAL.exists(), "real files not available")
    def test_real_nanonis_scan(self):
        path = sorted((REAL / "Nanonis").glob("*.sxm"))[0]
        reference = load_file(path)[0]
        layout = self.check(path, data_type="float32", big_endian=True, images=len(reference.channels))
        ny, nx = reference.channels[0].data.shape
        self.assertEqual((layout.columns, layout.rows), (nx, ny))
        self.assertEqual(layout.header_size, path.stat().st_size - layout.values_needed() * 4)
        raw = heuristic.read_raw(path, RawLayout(**{**layout.to_dict(), "use_z": False}))
        z = raw.channels[0].data
        forward = reference.channels[0].data
        self.assertTrue(np.allclose(z, forward, equal_nan=True) or np.allclose(z[::-1], forward, equal_nan=True))


class DialogTests(unittest.TestCase):
    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.tmp = tempfile.TemporaryDirectory()
        self.files = Files(Path(self.tmp.name))
        self.main = MainWindow()
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main.close()
        self.main.deleteLater()
        self.tmp.cleanup()

    def dialog(self, path=None):
        from yispm.gui.heuristic_dialog import HeuristicOpenDialog

        return HeuristicOpenDialog(self.main.settings, path, self.main)

    def test_menu_and_tool_bar(self):
        file_menu = next(m for m in self.main.menuBar().findChildren(QtWidgets.QMenu) if m.title() == "&File")
        texts = [a.text() for a in file_menu.actions()]
        self.assertEqual(texts[:2], ["&Open...", "&Heuristic Open..."])
        toolbar = self.main.findChild(QtWidgets.QToolBar)
        self.assertEqual(toolbar.actions()[:2], [self.main.act_open, self.main.act_heuristic])
        self.assertFalse(self.main.act_heuristic.icon().isNull())

    def test_suggest_preview_and_load(self):
        dialog = self.dialog(self.files.int16_with_text_header())  # the layout is suggested at once
        layout = dialog.layout_from_controls()
        self.assertEqual((layout.data_type, layout.header_size, layout.columns, layout.rows),
                         ("int16", 512, 256, 256))
        self.assertIs(dialog.preview.currentWidget(), dialog.preview_map)
        self.assertTrue(dialog.btn_load.isEnabled())
        self.assertIn("bytes 512 to 131,584", dialog.status.text())
        dialog.spin_rows.setValue(300)  # too many rows: the preview says why, Load is off
        dialog.update_preview()
        self.assertIs(dialog.preview.currentWidget(), dialog.preview_message)
        self.assertFalse(dialog.btn_load.isEnabled())
        self.assertIn("too short", dialog.status.text())
        dialog.spin_rows.setValue(256)
        dialog.load()
        self.assertEqual(dialog.result(), QtWidgets.QDialog.DialogCode.Accepted)
        self.assertEqual(dialog.dataset.channels[0].data.shape, (256, 256))
        self.assertIn("int16", self.main.settings.value("heuristic/layout"))  # remembered for next time

    def test_ascii_controls(self):
        dialog = self.dialog(self.files.xyz())
        self.assertTrue(dialog.type_buttons["ascii"].isChecked())
        self.assertTrue(dialog.ascii_buttons["xyz"].isChecked())
        self.assertTrue(dialog.ascii_box.isEnabled())
        self.assertFalse(dialog.chk_big_endian.isEnabled())
        self.assertEqual(dialog.spin_header.suffix(), " lines")
        dialog.type_buttons["int16"].setChecked(True)
        self.assertFalse(dialog.ascii_box.isEnabled())
        self.assertEqual(dialog.spin_header.suffix(), " bytes")

    def test_curves_preview(self):
        dialog = self.dialog(self.files.curves())
        dialog.update_preview()
        self.assertIs(dialog.preview.currentWidget(), dialog.preview_curve)

    def test_configurations(self):
        dialog = self.dialog(self.files.float32_big_endian_not_square())
        dialog.save_configuration("Big-endian floats")
        self.assertEqual(dialog.combo_config.currentText(), "Big-endian floats")
        dialog.set_layout(RawLayout())  # other settings...
        dialog.load_configuration()     # ...and back
        layout = dialog.layout_from_controls()
        self.assertEqual((layout.data_type, layout.big_endian, layout.columns), ("float32", True, 128))
        other = self.dialog()           # kept for the next time
        self.assertEqual(other.combo_config.currentText(), "Big-endian floats")
        other.delete_configuration(confirm=False)
        self.assertEqual(other.combo_config.count(), 0)

    def test_unknown_file_offers_heuristic_open(self):
        path = Path(self.tmp.name) / "unknown.xyz123"
        path.write_bytes(bytes(range(256)) * 16)
        asked, opened = [], []
        original_question = QtWidgets.QMessageBox.question
        original_dialog = self.main.heuristic_open_dialog
        QtWidgets.QMessageBox.question = staticmethod(
            lambda *args, **kwargs: asked.append(args[2]) or QtWidgets.QMessageBox.StandardButton.Yes)
        self.main.heuristic_open_dialog = lambda p=None: opened.append(p)
        try:
            self.main.open_paths([path])
        finally:
            QtWidgets.QMessageBox.question = original_question
            self.main.heuristic_open_dialog = original_dialog
        self.assertIn("Heuristic Open", asked[0])
        self.assertEqual(opened, [path])


if __name__ == "__main__":
    unittest.main()
