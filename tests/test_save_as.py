# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Save As...: pictures, data files and SPM processed data."""

from __future__ import annotations

import os
import re
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core import session  # noqa: E402
from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import clipboard, export, header_fields  # noqa: E402
from yispm.io import detect_reader, load_file  # noqa: E402
from yispm.io.createc import read_vert_line  # noqa: E402
from yispm.processing import subtract_plane  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"
DOTS_PER_METER_300_DPI = 300 / 0.0254


def tearDownModule():
    clipboard.release_clipboard()


def random_image(rows: int = 40, cols: int = 50) -> ImageData:
    """A tilted, rough image (not a pure plane) of 20 nm × 16 nm."""
    rng = np.random.default_rng(1)
    y, x = np.mgrid[0:rows, 0:cols]
    z = (0.02 * x + 0.05 * y + rng.normal(0, 0.01, (rows, cols))) * 1e-9
    return ImageData(name="rough.sxm", source_path=Path("rough.sxm"), source_format="test",
                     channels=[Channel(name="Z", unit="m", data=z, direction="forward")],
                     x_size=20e-9, y_size=16e-9)


class FormatChoiceTests(unittest.TestCase):
    def test_formats_offered(self):
        emf = ["emf"] if sys.platform == "win32" else []  # (Enhanced Metafile: Windows, user's wish)
        keys = [f.key for f in export.formats_for(True)]
        self.assertEqual(keys, ["png", "tiff", "jpeg", "svg", "pdf", *emf, "matrix", "matrix_plain", "processed", "nexus"])
        keys = [f.key for f in export.formats_for(False)]
        self.assertEqual(keys, ["png", "tiff", "jpeg", "svg", "pdf", *emf, "curves_dat", "curves_txt", "curves_dat_plain",
                                "curves_txt_plain", "processed", "nexus"])
        self.assertEqual(export.PROCESSED.filter, "SPM processed data (*.yidata)")
        self.assertEqual([f.filter for f in export.formats_for(False) if f.kind == "curves"],
                         ["Curve data with header (*.dat)", "Curve data with header, text (*.txt)",
                          "Curve data without header (*.dat)", "Curve data without header, text (*.txt)"])

    def test_file_type_chosen_under_its_former_name(self):
        formats = export.formats_for(False)
        self.assertEqual(export.find_filter("Curve data (*.dat)", formats), export.CURVES_DAT.filter)
        self.assertEqual(export.find_filter("Curve data, text (*.txt)", formats), export.CURVES_TXT.filter)
        self.assertEqual(export.find_filter(export.CURVES_TXT_PLAIN.filter, formats), export.CURVES_TXT_PLAIN.filter)
        self.assertEqual(export.find_filter("Unknown (*.xyz)", formats), export.PNG.filter)

    def test_choose_curve_format(self):
        """A typed extension keeps the header choice of the type selected."""
        formats = export.formats_for(False)
        for name, chosen, expected_name, expected in [
                ("a.txt", export.CURVES_DAT_PLAIN, "a.txt", export.CURVES_TXT_PLAIN),   # without header, as .txt
                ("a.dat", export.CURVES_TXT_PLAIN, "a.dat", export.CURVES_DAT_PLAIN),
                ("a.txt", export.CURVES_DAT, "a.txt", export.CURVES_TXT),               # with header, as .txt
                ("a", export.CURVES_TXT_PLAIN, "a.txt", export.CURVES_TXT_PLAIN),       # extension added
                ("a.dat", export.PNG, "a.dat", export.CURVES_DAT)]:                     # (a picture: with header)
            with self.subTest(name=name, chosen=chosen.key):
                path, fmt = export.choose_format(Path(name), chosen.filter, formats)
                self.assertEqual((path.name, fmt), (expected_name, expected))

    def test_choose_format(self):
        formats = export.formats_for(True)
        for name, chosen, expected_name, expected in [
                ("a.png", export.PNG, "a.png", export.PNG),
                ("a", export.TIFF, "a.tiff", export.TIFF),             # extension added
                ("a.tif", export.PNG, "a.tif", export.TIFF),           # typed extension wins
                ("a.txt", export.MATRIX_PLAIN, "a.txt", export.MATRIX_PLAIN),
                ("a.yidata", export.PNG, "a.yidata", export.PROCESSED),
                ("a.b", export.PDF, "a.b.pdf", export.PDF)]:
            with self.subTest(name=name):
                path, fmt = export.choose_format(Path(name), chosen.filter, formats)
                self.assertEqual((path.name, fmt), (expected_name, expected))

    def test_file_stem(self):
        self.assertEqual(export.file_stem("scan.sxm"), "scan")
        self.assertEqual(export.file_stem("Line: A.L0001.VERT"), "Line_ A.L0001")


class LineWidthTests(unittest.TestCase):
    def test_lines_grow_with_the_resolution(self):
        plot = pg.PlotWidget(background="w")
        plot.plot([0, 1], [0.5, 0.5], pen=pg.mkPen((255, 0, 0), width=2))
        plot.resize(300, 200)
        plot.show()
        APP.processEvents()

        def thickness(image: QtGui.QImage) -> int:
            image = image.convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
            a = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)
            red = (a[..., 0] > 200) & (a[..., 1] < 80) & (a[..., 2] < 80)
            return int(red[:, image.width() // 2].sum())

        self.assertEqual(thickness(clipboard.render_view(plot, 1)), 2)
        self.assertEqual(thickness(clipboard.render_view(plot, 3)), 6)  # not a 2-pixel hairline
        plot.close()


class SaveAsTests(unittest.TestCase):
    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = MainWindow()
        self.main.resize(1100, 800)
        self.main.show()
        self.main.settings.remove(header_fields.SETTINGS_KEY)  # (data files: the header at first)
        APP.processEvents()

    def tearDown(self):
        self.main.close()
        self.main.deleteLater()
        self.tmp.cleanup()

    def open(self, dataset, options=None):
        self.main.add_data_window(dataset, options)
        APP.processEvents()
        return self.main.active_data_window()

    def save(self, name: str, fmt, **options) -> Path:
        path = self.dir / name
        self.assertTrue(self.main.save_active_as(path, fmt, **options), name)
        self.assertTrue(path.is_file(), name)
        return path

    def test_menu_entry(self):
        self.assertFalse(self.main.act_save_as.isEnabled())  # only the browser is open
        self.open(random_image())
        self.assertTrue(self.main.act_save_as.isEnabled())
        self.assertEqual(self.main.act_save_as.text(), "Save &As...")

    def test_bitmaps_have_the_chosen_resolution(self):
        window = self.open(random_image())
        expected = export.pixel_size(window.plot, True, 300)
        for name, fmt in (("map.png", export.PNG), ("map.tiff", export.TIFF), ("map.jpg", export.JPEG)):
            with self.subTest(file=name):
                image = QtGui.QImage(str(self.save(name, fmt, map_only=True, dpi=300)))
                self.assertEqual((image.width(), image.height()), expected)
                self.assertAlmostEqual(image.dotsPerMeterX(), DOTS_PER_METER_300_DPI, delta=2)
        small = QtGui.QImage(str(self.save("map96.png", export.PNG, map_only=True, dpi=96)))
        self.assertEqual(small.width(), round(window.plot.shown_size().width()))  # 96 dpi = screen size
        whole = QtGui.QImage(str(self.save("plot.png", export.PNG, map_only=False, dpi=192)))
        viewport = window.plot.viewport().size()
        self.assertEqual((whole.width(), whole.height()), (2 * viewport.width(), 2 * viewport.height()))

    def test_vector_pictures(self):
        window = self.open(random_image())
        root = ET.parse(self.save("map.svg", export.SVG, map_only=True)).getroot()
        self.assertEqual(len(root.findall(f".//{SVG}image")), 1)  # the map alone
        self.assertEqual(root.findall(f".//{SVG}text") + root.findall(f".//{SVG}clipPath"), [])
        root = ET.parse(self.save("plot.svg", export.SVG, map_only=False)).getroot()
        self.assertGreaterEqual(len(root.findall(f".//{SVG}clipPath")), 2)  # map area + colour bar
        self.assertNotIn("baseProfile", root.attrib)
        pdf = self.save("plot.pdf", export.PDF, map_only=False).read_bytes()
        self.assertTrue(pdf.startswith(b"%PDF"))
        box = [float(v) for v in re.search(rb"/MediaBox\s*\[([^\]]*)\]", pdf).group(1).split()]
        viewport = window.plot.viewport().size()
        np.testing.assert_allclose(box[2:], [viewport.width() * 0.75, viewport.height() * 0.75], atol=1)

    @unittest.skipUnless(sys.platform == "win32", "Enhanced Metafiles: Windows")
    def test_enhanced_metafile(self):
        """Save As ▸ Enhanced Metafile (user's wish): the vector picture of Copy Enhanced Metafile, as a file — of the
        plot's size on screen; a map alone, or as displayed with its texts."""
        window = self.open(random_image())
        for name, map_only in (("map.emf", True), ("plot.emf", False)):
            with self.subTest(name=name):
                data = self.save(name, export.EMF, map_only=map_only).read_bytes()
                kind, size = struct.unpack_from("<II", data, 0)
                self.assertEqual(kind, 1)                                          # EMR_HEADER
                self.assertEqual(data[40:44], b" EMF")                             # its signature
                (total,) = struct.unpack_from("<I", data, 48)
                self.assertEqual(total, len(data))                                 # the whole file
                left, top, right, bottom = struct.unpack_from("<4i", data, 24)     # frame: 0.01 mm
                shown = export.picture_size(window.plot, map_only)
                self.assertAlmostEqual((right - left) / 100 / 25.4 * 96, shown.width(), delta=2)
                self.assertAlmostEqual((bottom - top) / 100 / 25.4 * 96, shown.height(), delta=2)
                kinds, at = [], 0
                while at + 8 <= len(data):                                         # its records, one after another
                    record, length = struct.unpack_from("<II", data, at)
                    kinds.append(record)
                    at += length
                self.assertEqual((at, kinds[-1]), (len(data), 14))                 # … to EMR_EOF
                self.assertIn(81, kinds)                                           # EMR_STRETCHDIBITS: the map
                self.assertEqual(84 in kinds, not map_only)                        # EMR_EXTTEXTOUTW: the numbers

    def test_graph_pictures(self):
        self.open(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        root = ET.parse(self.save("curve.svg", export.SVG)).getroot()
        self.assertGreaterEqual(len(root.findall(f".//{SVG}clipPath")), 1)  # curves clipped to the plot area
        self.assertTrue(self.save("curve.pdf", export.PDF).read_bytes().startswith(b"%PDF"))
        image = QtGui.QImage(str(self.save("curve.png", export.PNG, dpi=300)))
        self.assertFalse(image.isNull())

    def test_data_matrix_with_and_without_header(self):
        dataset = random_image()
        window = self.open(dataset, {"plane": True})
        plain = self.save("plain.txt", export.MATRIX_PLAIN)
        values = np.loadtxt(plain)
        self.assertNotIn("#", plain.read_text(encoding="utf-8"))
        expected = subtract_plane(dataset.channels[0].data)
        expected -= np.nanmin(expected)  # as displayed: topography relative to its minimum (relative Z)
        factor = np.max(np.abs(expected)) / np.max(np.abs(values))  # values are in a readable unit (pm)
        self.assertAlmostEqual(factor, 1e-12, delta=1e-16)
        np.testing.assert_allclose(values * 1e-12, expected, rtol=1e-8, atol=1e-21)  # 9 digits

        path = self.save("matrix.txt", export.MATRIX)
        text = path.read_text(encoding="utf-8")
        for line in ("# Processing 1: global plane subtracted", "# Channel: Z (forward)", "# Width: 20 nm",
                     "# Height: 16 nm", "# Value units: pm",
                     "# Z values: relative (minimum = 0; Settings ▸ Relative Z)"):
            self.assertIn(line + "\n", text)
        np.testing.assert_allclose(np.loadtxt(path), values)  # header lines are comments
        self.assertEqual(detect_reader(path).name, "ASCII data matrix")
        back = load_file(path)[0]                              # it opens again in the program
        np.testing.assert_allclose(back.channels[0].data, expected, rtol=1e-8, atol=1e-21)
        self.assertEqual(back.channels[0].unit, "m")
        self.assertAlmostEqual(back.x_size, 20e-9)
        self.assertAlmostEqual(back.y_size, 16e-9)
        self.assertEqual(window.plot.data.shape, back.channels[0].data.shape)

    def test_header_chosen_in_save_as(self):
        """A data file with header: Save As asks what the header holds (Header contents, with a Save button), and
        the choice is the next Save As's and Batch Export's too."""
        self.open(random_image(), {"plane": True})
        path = self.dir / "chosen.txt"
        shown = []

        def choose(dialog):
            shown.append((dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).text(),
                          dialog.combo_file.currentText(), dialog.fields().ticked))
            dialog.set_ticked("export", True)
            dialog.set_ticked("source", False)
            return QtWidgets.QDialog.DialogCode.Accepted

        originals = QtWidgets.QFileDialog.getSaveFileName, header_fields.HeaderFieldsDialog.exec
        QtWidgets.QFileDialog.getSaveFileName = lambda *_args: (str(path), export.MATRIX.filter)
        header_fields.HeaderFieldsDialog.exec = choose
        try:
            self.main.save_as_dialog()
        finally:
            QtWidgets.QFileDialog.getSaveFileName, header_fields.HeaderFieldsDialog.exec = originals
        self.assertEqual(shown, [("Save", "chosen.txt", list(header_fields.DEFAULT))])  # (at first: the defaults)
        text = path.read_text(encoding="utf-8")
        self.assertIn("# Processing 1: global plane subtracted\n", text)
        self.assertIn("# Program: ", text)                                   # ticked
        self.assertNotIn("# Source file:", text)                             # unticked
        self.assertIn("# Value units: pm\n", text)                           # (the column labels and units)
        self.assertEqual(header_fields.HeaderFields.load(self.main.settings).ticked,
                         ["title", "labels", "processing", "export"])
        again = self.save("again.txt", export.MATRIX)                       # (the choice kept)
        self.assertNotIn("# Source file:", again.read_text(encoding="utf-8"))
        self.main.settings.remove(header_fields.SETTINGS_KEY)

        cancelled = self.dir / "cancelled.txt"                               # Cancel: nothing saved
        originals = QtWidgets.QFileDialog.getSaveFileName, header_fields.HeaderFieldsDialog.exec
        QtWidgets.QFileDialog.getSaveFileName = lambda *_args: (str(cancelled), export.MATRIX.filter)
        header_fields.HeaderFieldsDialog.exec = lambda _dialog: QtWidgets.QDialog.DialogCode.Rejected
        try:
            self.main.save_as_dialog()
        finally:
            QtWidgets.QFileDialog.getSaveFileName, header_fields.HeaderFieldsDialog.exec = originals
        self.assertFalse(cancelled.exists())

    def test_curve_data(self):
        window = self.open(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        for name, fmt in (("curves.dat", export.CURVES_DAT), ("curves.txt", export.CURVES_TXT)):
            path = self.save(name, fmt)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines[0], "# " + export.CURVES_SIGNATURE)
            names = next(line for line in lines if not line.startswith("#"))
            self.assertEqual(names, window.data_text(window.plot)[0].splitlines()[0])  # same columns as Copy
            table = np.loadtxt(path, comments="#", skiprows=lines.index(names) + 1)
            np.testing.assert_allclose(table[:, 0], np.linspace(-1, 1, 5))

    def test_curve_data_without_header(self):
        """The numbers alone (user's wish): the columns of the file with a header, no "#" lines nor names."""
        window = self.open(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        path = self.save("with.dat", export.CURVES_DAT)
        lines = path.read_text(encoding="utf-8").splitlines()
        names = next(k for k, line in enumerate(lines) if not line.startswith("#"))  # (the columns' names)
        with_header = np.loadtxt(path, skiprows=names + 1)
        for name, fmt in (("plain.dat", export.CURVES_DAT_PLAIN), ("plain.txt", export.CURVES_TXT_PLAIN)):
            with self.subTest(fmt=fmt.key):
                path = self.save(name, fmt)
                lines = path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(lines), 5)                              # 5 points, nothing else
                self.assertFalse(any(line.startswith("#") for line in lines))
                table = np.loadtxt(path)                                     # (every line numbers)
                np.testing.assert_allclose(table, with_header)               # the same columns
                self.assertEqual(lines, window.data_text(window.plot, export.FILE_DIGITS, header=False)[0]
                                 .splitlines())                               # (as Copy Data Matrix)
        self.assertIn("without header", self.main.statusBar().currentMessage())
        self.assertIn("Bias calc", self.main.statusBar().currentMessage())   # (the columns: in the message)

    def test_processed_image(self):
        dataset = random_image()
        window = self.open(dataset, {"plane": True})
        window.set_colormap("viridis")
        path = self.save("rough_flat.yidata", export.PROCESSED)
        saved, state = session.read_data_file(path)
        np.testing.assert_allclose(saved.channels[0].data, subtract_plane(dataset.channels[0].data))
        self.assertEqual(saved.info["Processing"], "global plane subtracted")
        self.assertEqual(saved.channels[0].meta["Processing"], "global plane subtracted")
        self.assertEqual(saved.name, "rough_flat.yidata")
        self.assertEqual(state["processing"], [])             # already applied: not applied twice
        np.testing.assert_array_equal(window.dataset.channels[0].data, dataset.channels[0].data)  # untouched

        self.main.open_paths([path])                          # File ▸ Open
        APP.processEvents()
        reopened = self.main.active_data_window()
        self.assertIsNot(reopened, window)
        self.assertEqual(reopened.history, [])
        self.assertEqual(reopened.colormap_name, "viridis")
        np.testing.assert_allclose(reopened.plot.data, window.plot.data)
        np.testing.assert_allclose(reopened.plot.colorbar.levels(), window.plot.colorbar.levels())

    def test_processed_line_spectroscopy(self):
        window = self.open(read_vert_line(sf.write_createc_line(self.dir, n=3)))
        window.combo_norm.setCurrentIndex(1)  # each spectrum ÷ its mean
        APP.processEvents()
        shown = window.map.data.copy()
        path = self.save("line.yidata", export.PROCESSED)
        saved, state = session.read_data_file(path)
        first = saved.channels[0]
        self.assertTrue(first.name.endswith("(normalised)"), first.name)
        self.assertEqual(first.unit, "a.u.")
        self.assertEqual(len(saved.channels), len(window.dataset.channels) + 1)  # the file's channels are kept
        self.assertEqual((state["channel"], state["normalisation"]), (first.name, 0))
        self.main.open_paths([path])
        APP.processEvents()
        reopened = self.main.active_data_window()
        self.assertEqual(reopened.combo_channel.currentText(), first.name)
        np.testing.assert_allclose(reopened.map.data, shown, equal_nan=True)

    def test_unprocessed_window_is_saved_as_is(self):
        self.open(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        saved, _ = session.read_data_file(self.save("spec.yidata", export.PROCESSED))
        self.assertNotIn("Processing", saved.info)
        self.assertEqual(len(saved.channels), 3)

    def test_dialog_flow(self):
        """File ▸ Save As...: file dialog, then picture options; choices are remembered."""
        main = self.main
        self.open(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        main.settings.setValue("save_as/type_curves", export.CURVES_DAT.filter)
        asked = {}

        def file_dialog(parent, caption, start, filters, selected):
            asked.update(start=Path(start), filters=filters.split(";;"), selected=selected)
            return str(self.dir / "out"), export.PNG.filter  # no extension typed

        original_dialog = QtWidgets.QFileDialog.getSaveFileName
        original_exec = export.PictureOptionsDialog.exec
        QtWidgets.QFileDialog.getSaveFileName = staticmethod(file_dialog)
        export.PictureOptionsDialog.exec = lambda dialog: (dialog.spin_dpi.setValue(150),
                                                           QtWidgets.QDialog.DialogCode.Accepted)[1]
        try:
            main.save_as_dialog()
        finally:
            QtWidgets.QFileDialog.getSaveFileName = original_dialog
            export.PictureOptionsDialog.exec = original_exec
        self.assertEqual(asked["start"].name, "spec_saved.dat")  # never the measured file itself
        self.assertEqual(asked["selected"], export.CURVES_DAT.filter)  # the type used last time
        self.assertIn("SPM processed data (*.yidata)", asked["filters"])
        image = QtGui.QImage(str(self.dir / "out.png"))
        self.assertAlmostEqual(image.dotsPerMeterX(), 150 / 0.0254, delta=2)
        self.assertEqual(main.settings.value("save_as/type_curves"), export.PNG.filter)
        self.assertEqual(main.settings.value("save_as/dpi", type=int), 150)

    def test_picture_options_dialog(self):
        window = self.open(random_image())
        dialog = export.PictureOptionsDialog(export.JPEG, window.plot, map_only=True, dpi=300, quality=80)
        width, height = export.pixel_size(window.plot, True, 300)
        self.assertIn(f"{width} × {height} pixels", dialog.size_label.text())
        self.assertEqual(dialog.options(), {"map_only": True, "dpi": 300, "quality": 80})
        dialog.radio_plot.setChecked(True)
        self.assertFalse(dialog.options()["map_only"])
        save = dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Save)
        limit = export.MAX_PIXELS
        export.MAX_PIXELS = 1000
        try:
            dialog.spin_dpi.setValue(600)
            self.assertFalse(save.isEnabled())                 # too many pixels
            self.assertIn("too large", dialog.size_label.text())
        finally:
            export.MAX_PIXELS = limit
        dialog.spin_dpi.setValue(300)
        self.assertTrue(save.isEnabled())


if __name__ == "__main__":
    unittest.main()
