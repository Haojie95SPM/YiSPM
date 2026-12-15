# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Miscellaneous ▸ Color palette generator: WSxM and Createc STMAFM palette files, palettes
made of colours (control points evenly spaced or where the colours bend), colours read along a picture, the colour maps
of Matplotlib, the window and its menu."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import colormaps, palettes  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.palette_generator import (IMAGE, MATPLOTLIB, PaletteGeneratorDialog, matplotlib_colours,  # noqa: E402
                                          matplotlib_group, matplotlib_names, read_image, sample_line)
from yispm.gui.palettes import (ADAPTIVE, CREATEC_FORMAT, EVEN, NANONIS_FORMAT, PROGRAM_FORMAT,  # noqa: E402
                                 WSXM_FORMAT, Palette, control_entries, createc_palette_text, nanonis_palette_folder,
                                 nanonis_palette_text, palette_from_colours, read_createc_palette, read_nanonis_palette,
                                 read_palette, wsxm_palette_text, write_wsxm_palette)

ROOT = Path(__file__).resolve().parents[1]
CREATEC = ROOT / "Real file examples" / "Palette for Createc"
WSXM_PALETTES = ROOT / "Real file examples" / "WSxM palettes"
# palettes of Nanonis (its folder C:\ProgramData\Nanonis\Color palettes), as Nanonis writes them
NANONIS_EXAMPLES = {
    "HSV": "[ramp]\r\nindexes=0,42,84,130,172,214,252\r\ncolors=41DC,FF0000,FF1C00,FFF200,64FF00,2AFBFF,121DFF,FF00C8,"
           "FF0000\r\n[colors]\r\nbkg=5A5A5A\r\ninfo=FFFFFF\r\npiezo=FF24\r\nframe=FFFFFF\r\nline=0\r\ngrid=0\r\n"
           "tip=0\r\n",
    "Copper": "[ramp]\r\nindexes=0,126,252\r\ncolors=41DC,FF0000,0,E87400,FFB488\r\n[colors]\r\nbkg=5A5A5A\r\n"
              "info=FFD22A\r\npiezo=FF24\r\nframe=3399FF\r\nline=41DC\r\ngrid=0\r\ntip=41DC\r\n",
}


def save_picture(pixels: np.ndarray, path: Path) -> Path:
    height, width = pixels.shape[:2]
    data = np.ascontiguousarray(pixels.astype(np.uint8))
    QtGui.QImage(data.data, width, height, 3 * width, QtGui.QImage.Format.Format_RGB888).copy().save(str(path))
    return path


def colour_bar(colours: np.ndarray, length: int = 512, thickness: int = 40, frame: int = 6) -> np.ndarray:
    """A horizontal colour bar of ``colours`` ((n, 3)) inside a white frame."""
    bar = palettes.resample_colours(colours, length)
    pixels = np.full((thickness + 2 * frame, length + 2 * frame, 3), 255.0)
    pixels[frame:frame + thickness, frame:frame + length] = bar[None, :, :]
    return np.round(pixels).astype(np.uint8)


class FileTests(unittest.TestCase):
    @unittest.skipUnless(WSXM_PALETTES.exists(), "WSxM palette files not available")
    def test_wsxm_palette_as_wsxm_writes_it(self):
        """The sections of WSxM's Gray.lut written byte for byte, "Image header size" the size of the file."""
        original = (WSXM_PALETTES / "Gray.lut").read_bytes().decode("latin-1").replace("\r\n", "\n")
        text = wsxm_palette_text(read_palette(WSXM_PALETTES / "Gray.lut"))
        self.assertEqual(text.splitlines()[2], f"Image header size: {len(text.encode('latin-1'))}")
        expected = original.replace("\n", "\r\n").replace("Nanotec Electronica", "UAM").replace(
            "Image header size: 748", f"Image header size: {len(text.encode('latin-1'))}")
        self.assertEqual(text, expected)

    def test_program_palettes_in_wsxm_format(self):
        folder = Path(tempfile.mkdtemp())
        for palette in (read_palette(ROOT / "palettes" / "viridis.lut"), read_palette(ROOT / "palettes" / "Default.lut")):
            path = write_wsxm_palette(folder / f"{palette.name}.lut", palette.copy())
            self.assertEqual(palettes.file_format(path), WSXM_FORMAT)
            np.testing.assert_array_equal(read_palette(path).table(), palette.table())
        discrete = read_palette(ROOT / "palettes" / "Default.lut")
        discrete.discrete = True                                                   # (WSxM has no bands: points)
        path = write_wsxm_palette(folder / "bands.lut", discrete.copy())
        self.assertLessEqual(np.abs(read_palette(path).table().astype(int) - discrete.table()).max(), 1)

    def test_createc_palettes(self):
        """The example of STMAFM's manual and the palettes made for STMAFM: read, then written byte for byte."""
        examples = [CREATEC / "example_palette.pal", *sorted((CREATEC / "Color palettes").glob("*.pal"))]
        for path in [p for p in examples if p.is_file()]:  # (Real file examples: on the authors' computers only)
            with self.subTest(file=path.name):
                table = read_createc_palette(path)
                self.assertEqual(table.shape, (256, 3))
                self.assertEqual(createc_palette_text(table).encode("ascii"), path.read_bytes())
        with self.assertRaises(ValueError):
            createc_palette_text(np.zeros((255, 3)))
        short = Path(tempfile.mkdtemp()) / "short.pal"
        short.write_text("STMAFM-Palette\n0\n0\n1 2 3\n", encoding="ascii")
        with self.assertRaises(ValueError):
            read_createc_palette(short)

    def test_nanonis_palettes(self):
        """Nanonis's own palettes read, then written byte for byte; a palette made here on Nanonis's scale."""
        folder = Path(tempfile.mkdtemp())
        paths = []
        for name, text in NANONIS_EXAMPLES.items():
            paths.append(folder / f"{name}.cpal")
            paths[-1].write_bytes(text.encode("ascii"))
        installed = nanonis_palette_folder()                                     # (where Nanonis is installed)
        paths += sorted(installed.glob("*.cpal")) if installed.is_dir() else []
        for path in paths:
            with self.subTest(file=path.name):
                palette, window = read_nanonis_palette(path)
                self.assertEqual(palette.file_format, NANONIS_FORMAT)
                self.assertEqual(nanonis_palette_text(palette, window).encode("ascii"), path.read_bytes())
        hsv, _window = read_nanonis_palette(folder / "HSV.cpal")
        np.testing.assert_array_equal(hsv.table()[0], [255, 28, 0])
        np.testing.assert_array_equal(hsv.table()[255], [255, 0, 0])
        viridis, ideal = palette_from_colours("viridis", matplotlib_colours("viridis"), 16)
        text = nanonis_palette_text(viridis)
        lines = text.split("\r\n")
        places = [int(v) for v in lines[1].removeprefix("indexes=").split(",")]
        self.assertEqual(places, [round(e * 252 / 255) for e, _v in viridis.points["red"]])
        self.assertEqual(lines[2].split(",")[:2], ["colors=41DC", "FF0000"])     # (as every palette of Nanonis)
        self.assertEqual(len(lines[2].split(",")), 2 + 16)
        self.assertEqual(lines[3:5], ["[colors]", "bkg=5A5A5A"])
        path = folder / "viridis.cpal"
        path.write_bytes(text.encode("ascii"))
        back, _window = read_nanonis_palette(path)
        self.assertLessEqual(np.abs(back.table().astype(int) - viridis.table()).max(), 3)
        every, _ideal = palette_from_colours("jet", matplotlib_colours("jet"), 256)  # 256 entries: 253 places
        places = [int(v) for v in nanonis_palette_text(every).split("\r\n")[1].removeprefix("indexes=").split(",")]
        self.assertEqual(places, list(range(253)))
        path.write_text("[ramp]\r\nindexes=0,252\r\n", encoding="ascii")
        with self.assertRaises(ValueError):
            read_nanonis_palette(path)


class GenerationTests(unittest.TestCase):
    def test_control_points(self):
        table = palettes.resample_colours([[0, 0, 0], [255, 0, 0], [255, 255, 0], [255, 255, 255]])  # kinks
        self.assertEqual(control_entries(table, 16), [round(k * 255 / 15) for k in range(16)])
        self.assertEqual(control_entries(table, 256), list(range(256)))
        self.assertEqual(control_entries(table, 1), [0, 255])                      # (2 at least)
        adaptive = control_entries(table, 4, ADAPTIVE)
        self.assertEqual(adaptive, [0, 85, 170, 255])                              # the kinks found
        for count in (5, 12, 40):                                                  # as many as asked
            self.assertEqual(len(control_entries(table, count, ADAPTIVE)), count)
        jet = matplotlib_colours("jet")                                            # (straight between ~10 kinks)
        errors = {}
        for placement in (EVEN, ADAPTIVE):
            palette, ideal = palette_from_colours("jet", jet, 12, placement)
            errors[placement] = np.abs(palette.table() - ideal).max()
        self.assertLess(errors[ADAPTIVE], 2.0)
        self.assertGreater(errors[EVEN], 10 * errors[ADAPTIVE])

    def test_matplotlib_maps_as_made_for_stmafm(self):
        """Every colour (256 control points): the palettes made for STMAFM from Matplotlib's maps."""
        names = matplotlib_names()
        self.assertIn("viridis", names)
        self.assertIn("viridis_r", names)
        self.assertEqual(matplotlib_group("viridis_r"), "Perceptually uniform sequential")
        self.assertEqual(matplotlib_group("RdBu"), "Diverging")
        for path in sorted((CREATEC / "Color palettes").glob("*.pal")):
            if path.stem not in names:
                continue  # (palettes of other sources)
            with self.subTest(colour_map=path.stem):
                palette, _ideal = palette_from_colours(path.stem, matplotlib_colours(path.stem), 256)
                difference = np.abs(palette.table().astype(int) - read_createc_palette(path)).max()
                self.assertLessEqual(difference, 3 if path.stem == "bone" else 1)  # (bone: Matplotlib's changed)

    def test_colours_along_a_picture(self):
        colours = np.array([[255, 0, 0], [0, 0, 255]], dtype=float)
        pixels = colour_bar(colours, length=256, thickness=30, frame=10)          # 276 × 50
        line, direction = sample_line(pixels)
        self.assertEqual(direction, "horizontal")
        self.assertEqual(len(line), 276)
        np.testing.assert_array_equal(line[0], [255, 255, 255])                   # the frame
        inside, _ = sample_line(pixels, start=10 / 275, end=265 / 275)
        np.testing.assert_allclose(inside[[0, -1]], [[255, 0, 0], [0, 0, 255]], atol=1)
        top, _ = sample_line(pixels, position=0.0)
        self.assertTrue(np.all(top == 255))                                       # (the frame's top row)
        band, _ = sample_line(pixels, position=10 / 49, width=3)                  # rows 9-11: 1 white, 2 colour
        np.testing.assert_allclose(band[138], (2 * pixels[25, 138].astype(float) + 255) / 3)
        column, direction = sample_line(np.transpose(pixels, (1, 0, 2)))           # standing: down the bar
        self.assertEqual(direction, "vertical")
        np.testing.assert_array_equal(column, line)
        self.assertEqual(sample_line(pixels, "vertical")[0].shape, (50, 3))

    def test_pictures_read(self):
        folder = Path(tempfile.mkdtemp())
        pixels = colour_bar(matplotlib_colours("plasma"))
        for suffix in (".png", ".tif", ".jpg"):
            with self.subTest(format=suffix):
                read = read_image(save_picture(pixels, folder / f"bar{suffix}"))
                self.assertEqual(read.shape, pixels.shape)
                inside = (slice(16, 36), slice(16, 508))                           # (JPEG: lossy, rings at the frame)
                tolerance = 20 if suffix == ".jpg" else 0
                self.assertLessEqual(np.abs(read[inside].astype(int) - pixels[inside]).max(), tolerance)
        (folder / "not.png").write_bytes(b"not a picture")
        with self.assertRaises(ValueError):
            read_image(folder / "not.png")


class _Dialog(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.store = QtCore.QSettings(str(self.folder / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        self.dialogs = []

    def tearDown(self):
        for dialog in self.dialogs:
            dialog.close()
            dialog.deleteLater()
        colormaps.use_palette_folder(None)                                        # (the program's folder again)
        APP.processEvents()

    def dialog(self, source: str) -> PaletteGeneratorDialog:
        dialog = PaletteGeneratorDialog(source, store=self.store)
        dialog.program_folder = self.folder / "palettes"                          # (not the program's own folder)
        dialog.program_folder.mkdir(exist_ok=True)
        dialog.nanonis_folder = self.folder / "Nanonis" / "Color palettes"         # (not Nanonis's own folder)
        dialog.nanonis_folder.mkdir(parents=True, exist_ok=True)
        dialog._format_changed()
        dialog.show()
        APP.processEvents()
        self.dialogs.append(dialog)
        return dialog


class ImageDialogTests(_Dialog):
    def test_palette_from_a_picture(self):
        dialog = self.dialog(IMAGE)
        self.assertEqual(dialog.windowTitle(), "Palette from Image")
        self.assertFalse(dialog.btn_save.isEnabled())                              # (no picture yet)
        viridis = matplotlib_colours("viridis")
        path = save_picture(colour_bar(viridis), self.folder / "my bar.png")
        self.assertTrue(dialog.load_image(path))
        self.assertEqual(dialog.edit_name.text(), "my bar")
        self.assertFalse(dialog.label_picture.pixmap().isNull())                   # the picture, the line
        self.assertGreater(np.abs(dialog.palette.table()[0].astype(int) - viridis[0]).max(), 100)  # (the frame)
        dialog.spin_start.setValue(100 * 6 / 523)                                 # the frame left out
        dialog.spin_end.setValue(100 * 517 / 523)
        dialog.spin_points.setValue(32)
        self.assertEqual(len(dialog.palette.points["red"]), 32)
        self.assertIn("32 control points", dialog.label_quality.text())
        self.assertLessEqual(np.abs(dialog.palette.table().astype(int) - np.round(viridis)).max(), 4)
        # WSxM, straight in the palettes folder
        dialog.set_output_format(WSXM_FORMAT)
        self.assertTrue(dialog.check_folder.isEnabled())
        dialog.check_folder.setChecked(True)
        saved = dialog.save()
        self.assertEqual(saved, dialog.program_folder / "my bar.lut")
        self.assertEqual(palettes.file_format(saved), WSXM_FORMAT)
        np.testing.assert_array_equal(read_palette(saved).table(), dialog.palette.table())
        self.assertIsNone(dialog.save(overwrite=False))                           # there already: not replaced
        self.assertEqual(dialog.save(overwrite=True), saved)
        # Createc: a file chosen (no palettes folder), 256 colours
        dialog.set_output_format(CREATEC_FORMAT)
        self.assertFalse(dialog.check_folder.isEnabled())
        dialog.check_reverse.setChecked(True)
        pal = dialog.save(self.folder / "out" / "my bar.pal")
        np.testing.assert_array_equal(read_createc_palette(pal), dialog.palette.table())
        self.assertLessEqual(np.abs(read_createc_palette(pal)[0].astype(int) - np.round(viridis[-1])).max(), 4)
        # a name typed stays when another picture is loaded
        dialog.edit_name.setText("Mine")
        dialog.edit_name.textEdited.emit("Mine")
        dialog.load_image(save_picture(colour_bar(matplotlib_colours("magma")), self.folder / "other.png"))
        self.assertEqual(dialog.edit_name.text(), "Mine")
        self.assertFalse(dialog.load_image(self.folder / "missing.png"))
        self.assertIn("missing.png", dialog.label_status.text())

    def test_offered_at_once_and_settings_kept(self):
        dialog = self.dialog(IMAGE)
        colormaps.use_palette_folder(dialog.program_folder)                       # the colour maps from there
        dialog.load_image(save_picture(colour_bar(matplotlib_colours("cividis")), self.folder / "Bar.png"))
        dialog.set_output_format(PROGRAM_FORMAT)
        dialog.check_folder.setChecked(True)
        dialog.spin_points.setValue(24)
        dialog.combo_placement.setCurrentIndex(dialog.combo_placement.findData(ADAPTIVE))
        saved = dialog.save()
        self.assertEqual(palettes.file_format(saved), PROGRAM_FORMAT)
        self.assertIn("Bar", colormaps.colormap_names())                          # offered in Palette Settings
        self.assertIn("offered in Palette Settings", dialog.label_status.text())
        dialog.close()
        again = self.dialog(IMAGE)
        self.assertEqual(again.spin_points.value(), 24)
        self.assertEqual(again.combo_placement.currentData(), ADAPTIVE)
        self.assertEqual(again.output_format(), PROGRAM_FORMAT)


class MatplotlibDialogTests(_Dialog):
    def test_formats_named_by_their_software(self):
        for source in (IMAGE, MATPLOTLIB):
            dialog = self.dialog(source)
            self.assertEqual([b.text() for b in dialog.format_buttons.values()],
                             ["YiSPM (.lut)", "WSxM (.lut)", "Createc (.pal)", "Nanonis (.cpal)"])
            dialog.close()

    def test_palette_from_matplotlib(self):
        dialog = self.dialog(MATPLOTLIB)
        self.assertEqual(dialog.list_maps.count(), len(matplotlib_names()))       # every colour map
        self.assertEqual(dialog.list_maps.currentItem().text(), "viridis")
        self.assertEqual(dialog.edit_name.text(), "viridis")
        dialog.combo_group.setCurrentText("Diverging")
        shown = [dialog.list_maps.item(r).text() for r in range(dialog.list_maps.count())
                 if not dialog.list_maps.item(r).isHidden()]
        self.assertIn("RdBu_r", shown)
        self.assertNotIn("viridis", shown)
        dialog.combo_group.setCurrentIndex(0)
        dialog.edit_filter.setText("magm")
        self.assertIn("2 of", dialog.label_count.text())                          # magma, magma_r
        self.assertTrue(dialog.choose_map("magma"))
        self.assertEqual(dialog.edit_name.text(), "magma")
        dialog.spin_points.setValue(256)
        dialog.set_output_format(CREATEC_FORMAT)
        pal = dialog.save(self.folder / "magma.pal")
        if (CREATEC / "Color palettes" / "magma.pal").is_file():  # (Real file examples: on the authors' computers only)
            self.assertLessEqual(np.abs(read_createc_palette(pal).astype(int)
                                        - read_createc_palette(CREATEC / "Color palettes" / "magma.pal")).max(), 1)
        dialog.spin_points.setValue(8)
        dialog.set_output_format(PROGRAM_FORMAT)
        dialog.check_folder.setChecked(True)
        saved = dialog.save()
        self.assertEqual(saved.name, "magma.lut")
        self.assertEqual(len(read_palette(saved).points["green"]), 8)
        # Nanonis: straight in its colour palettes folder
        dialog.set_output_format(NANONIS_FORMAT)
        self.assertTrue(dialog.check_folder.isEnabled())
        self.assertEqual(dialog.check_folder.text(), "Save in the Color palettes folder of Nanonis")
        self.assertEqual(dialog.label_folder.text(), str(dialog.nanonis_folder))
        cpal = dialog.save()
        self.assertEqual(cpal, dialog.nanonis_folder / "magma.cpal")
        self.assertIn("the Color palettes folder of Nanonis", dialog.label_status.text())
        palette, _window = read_nanonis_palette(cpal)
        self.assertEqual(len(palette.points["red"]), 8)
        self.assertLessEqual(np.abs(palette.table().astype(int) - dialog.palette.table()).max(), 3)
        dialog.nanonis_folder = self.folder / "no Nanonis here"                   # (Nanonis not installed)
        dialog._format_changed()
        self.assertFalse(dialog.check_folder.isEnabled())
        self.assertIn("No Color palettes folder of Nanonis was found", dialog.label_folder.text())
        self.assertEqual(dialog.save(self.folder / "elsewhere.cpal"), self.folder / "elsewhere.cpal")


class MenuTests(unittest.TestCase):
    def test_menu_without_a_window(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            self.assertEqual([a.text() for a in main.palette_menu.actions()],
                             ["Palette from &image...", "Palette from &Matplotlib..."])
            main._update_advanced_actions()
            self.assertTrue(main.act_palette_image.isEnabled())                   # (no window of data needed)
            self.assertTrue(main.act_palette_matplotlib.isEnabled())
            dialog = main.palette_generator_dialog("matplotlib")
            self.assertIsInstance(dialog, PaletteGeneratorDialog)
            self.assertIs(main.palette_generator_dialog("matplotlib"), dialog)    # one window: shown again
            self.assertIsNot(main.palette_generator_dialog("image"), dialog)
            for opened in list(main._palette_generators.values()):
                opened.close()
            APP.processEvents()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
