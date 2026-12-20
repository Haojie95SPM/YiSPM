# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of File ▸ Settings, the colour scale and the tool bars that follow the active window."""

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

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import colormaps, representation  # noqa: E402
from yispm.gui.data_windows import GridWindow, ImageWindow, create_data_window, spline_factor  # noqa: E402
from yispm.gui.representation import RepresentationDialog, RepresentationSettings  # noqa: E402
from yispm.io import load_file, registry  # noqa: E402
from yispm.processing import cubic_upsample, data_levels, robust_levels  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

LUT = """WSxM file copyright Nanotec Electronica
New Format Palette. 2001
Image header size: 400

[Blue Info]

    Control Point 0: (0 , 255)
    Control Point 1: (255 , 255)
    Number of Control Points: 2

[Green Info]

    Control Point 0: (0 , 255)
    Control Point 1: (128 , 0)
    Control Point 2: (255 , 0)
    Number of Control Points: 3

[Palette Generation Settings]

    Smooth Red: No

[Red Info]

    Control Point 0: (0 , 255)
    Control Point 1: (255 , 0)
    Number of Control Points: 2

[Header end]
"""


def use(**changes) -> RepresentationSettings:
    """Representation settings in use for the next windows (defaults + ``changes``)."""
    settings = RepresentationSettings(**changes)
    representation.set_current(settings)
    return settings


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.windows = []
        use()

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        use()
        self.tmp.cleanup()

    def window(self, dataset):
        window = create_data_window(dataset)
        window.resize(640, 480)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def image(self):
        return load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0]


class SettingsTests(_Base):
    def test_saved_and_read_again(self):
        path = self.dir / "settings.ini"
        store = QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat)
        changed = RepresentationSettings(ask_discard=True, browser_file_type="All Files (*.*)",
                                         thumbnail_filters={"plane": False, "flatten": True, "equalize": True,
                                                            "derivative": False, "reverse": False},
                                         interpolation="spline", show_scale_bar=False, relative_z="never",
                                         movie_palette="frame", z_fit="center", multiple_images="ask",
                                         profile_line_width=5, active_profile_colour=(1, 2, 3),
                                         preview_curve_colour=(0, 160, 0), preview_second_colour=(150, 0, 200))
        changed.save(store)
        store.sync()
        again = RepresentationSettings.load(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
        self.assertEqual(again, changed)
        self.assertEqual(RepresentationSettings.load(QtCore.QSettings(str(self.dir / "empty.ini"),
                                                                      QtCore.QSettings.Format.IniFormat)),
                         RepresentationSettings())  # nothing saved: the defaults
        self.assertEqual(RepresentationSettings(interpolation="cubic").checked().interpolation, "linear")

    def test_dialog_shows_and_returns_the_settings(self):
        settings = RepresentationSettings(interpolation="none", relative_z="always", z_fit="maximum",
                                          movie_palette="frame", show_scale_bar=False, influence_radius=True)
        dialog = RepresentationDialog(settings, ["All Supported Files", "All Files (*.*)"])
        self.assertEqual(dialog.settings(), settings)
        self.assertTrue(dialog.spin_radius.isEnabled())  # influence radius ticked
        dialog.radio_interpolation["spline"].setChecked(True)
        dialog.chk_filters["equalize"].setChecked(True)
        dialog.combo_file_type.setCurrentText("All Files (*.*)")
        dialog.chk_influence.setChecked(False)
        result = dialog.settings()
        self.assertEqual((result.interpolation, result.browser_file_type), ("spline", "All Files (*.*)"))
        self.assertTrue(result.thumbnail_filters["equalize"])
        self.assertFalse(dialog.spin_radius.isEnabled())
        # the curves of the browser's previews (user's wish): blue, the backward sweep orange, at first
        self.assertEqual(result.preview_curves(), ((30, 90, 200), (230, 120, 20)))
        dialog.btn_curve_colour.set_colour((0, 160, 0))
        dialog.btn_second_colour.set_colour((150, 0, 200))
        self.assertEqual(dialog.settings().preview_curves(), ((0, 160, 0), (150, 0, 200)))
        next(b for b in dialog.findChildren(QtWidgets.QPushButton)
             if b.text() == "Default colors" and b.parent() is dialog.btn_curve_colour.parent()).click()
        self.assertEqual(dialog.settings().preview_curves(), ((30, 90, 200), (230, 120, 20)))
        tabs = dialog.findChild(QtWidgets.QTabWidget)
        self.assertEqual([tabs.tabText(k) for k in range(tabs.count())],
                         ["General Settings", "File Types", "Image && Movie Settings", "Profile Settings",
                          "Preview Cache"])
        dialog.deleteLater()

    def test_colour_window_has_the_program_look(self):
        """Bug: the colour window opened from a swatch took the swatch's colour as its background."""
        dialog = RepresentationDialog(RepresentationSettings(), ["All Supported Files"])
        button = dialog.btn_active_colour
        self.assertIn("#colourSwatch", button.styleSheet())  # the swatch style applies to the swatch only
        window = representation.colour_dialog(QtGui.QColor(*button.colour), button.window(), "Profile colour")
        self.assertIs(window.parent(), dialog)
        self.assertEqual(window.styleSheet(), "")
        self.assertEqual(window.palette().color(QtGui.QPalette.ColorRole.Window), QtGui.QColor("white"))
        self.assertEqual(window.currentColor(), QtGui.QColor(*button.colour))
        window.deleteLater()
        dialog.deleteLater()

    def test_wsxm_palette_files(self):
        path = self.dir / "Test palette.lut"
        path.write_text(LUT, encoding="latin-1")
        table = colormaps.read_lut(path)
        self.assertEqual(table.shape, (256, 3))
        np.testing.assert_array_equal(table[0], [0, 0, 0])      # intensity = 255 - y
        np.testing.assert_array_equal(table[255], [255, 255, 0])
        self.assertEqual(table[128, 1], 255)                    # green reaches its top at index 128
        name = colormaps.register_lut(path)
        self.assertEqual(name, "Test palette")
        self.assertIn(name, colormaps.colormap_names())
        np.testing.assert_array_equal(colormaps.lookup_table(name)[[0, -1]], [[0, 0, 0], [255, 255, 0]])
        use(palette_folder=str(self.dir), default_palette="Test palette")  # the one folder of colour maps
        self.assertEqual(colormaps.folder_names(), ["Test palette"])
        self.assertEqual(colormaps.colormap_names(), ["Default", "Test palette"])  # + the default map of the program
        w = self.window(self.image())
        self.assertEqual(w.colormap_name, "Test palette")                  # new windows use the default palette
        use(default_palette=str(path))                                     # a file path saved by an older version
        self.assertEqual(representation.current().palette_name(), "Default")  # not in the (default) folder
        use(default_palette="Julio")                                       # the default map's former name
        self.assertEqual(representation.current().palette_name(), "Default")
        with self.assertRaises(ValueError):
            bad = self.dir / "bad.lut"
            bad.write_text("not a palette", encoding="latin-1")
            colormaps.read_lut(bad)

    def test_one_palette_folder(self):
        use()                                                              # the program's palettes folder
        files = {path.stem for path in representation.DEFAULT_FOLDER.glob("*.lut")}
        self.assertEqual(set(colormaps.folder_names()), files)            # every *.lut file of it
        self.assertGreater(len(files), 50)                                 # many palettes...
        for path in representation.DEFAULT_FOLDER.glob("*.lut"):           # ...all in the program's own format
            self.assertEqual(colormaps.palettes.file_format(path), colormaps.PROGRAM_FORMAT, path.name)
        program = ["Blue-White-Red", "Default", "Gray", "inferno", "magma", "Nanox", "plasma", "viridis"]
        self.assertLessEqual(set(program), files)                          # ...and the program's maps
        for name in program:                                               # the same as their definitions
            if name in colormaps._POINTS:                                  # Default and Nanox: exactly
                reference = colormaps._points_palette(name).table()
            elif name in colormaps._CUSTOM:
                reference = colormaps.Palette.from_stops(name, colormaps._CUSTOM[name]).table()
            else:
                reference = np.asarray(colormaps.pg.colormap.get(name).getLookupTable(0.0, 1.0, 256, alpha=False))
            # (the files magma, plasma, viridis: within 6 / 255 of matplotlib's)
            self.assertLessEqual(np.abs(colormaps.lookup_table(name).astype(int) - reference.astype(int)).max(),
                                 0 if name in colormaps._POINTS else 6, name)
        self.assertEqual(representation.current().palette_name(), "Default")  # the default map
        self.assertEqual(colormaps.restore_colormap("WSxM", None), "Nanox")  # former names, in saved windows
        self.assertEqual(colormaps.restore_colormap("Julio", None), "Default")
        (self.dir / "Mine.lut").write_text(LUT, encoding="latin-1")
        dialog = RepresentationDialog(RepresentationSettings(), ["All Supported Files"])
        self.assertEqual(Path(dialog.edit_palette_folder.text()), representation.DEFAULT_FOLDER)
        self.assertIn("viridis", [dialog.combo_palette.itemText(k) for k in range(dialog.combo_palette.count())])
        dialog._set_palette_folder(str(self.dir))                          # Browse...
        self.assertEqual([dialog.combo_palette.itemText(k) for k in range(dialog.combo_palette.count())],
                         ["Default", "Mine"])
        dialog.combo_palette.setCurrentText("Mine")
        result = dialog.settings()
        self.assertEqual((result.palette_folder, result.default_palette), (str(self.dir), "Mine"))
        dialog._set_palette_folder("")                                     # Default
        self.assertEqual(dialog.settings().palette_folder, "")
        dialog.deleteLater()
        representation.set_current(result)                                 # OK: the colour maps come from there
        self.assertEqual(colormaps.folder_names(), ["Mine"])
        self.assertEqual(colormaps.palettes.palette_folder(), self.dir)


class FileTypesTests(_Base):
    """File Types (user's wish): supported file types the program ignores — the JPEG pictures at first."""

    def test_ignored_types_left_out_of_the_lists(self):
        self.assertEqual(RepresentationSettings().ignored_file_types, ["*.jpeg", "*.jpg"])  # JPEG only at first
        self.assertEqual(registry.ignored_patterns(), {"*.jpeg", "*.jpg"})                # (in use: set_current)
        self.assertNotIn("*.jpg", registry.file_patterns())
        self.assertIn("*.jpg", registry.file_patterns(include_ignored=True))
        self.assertIn("*.png", registry.file_patterns())
        formats = dict(registry.format_patterns())
        self.assertNotIn("*.jpg", formats["Picture"])                                   # the format still listed
        self.assertIn("*.png", formats["Picture"])
        self.assertTrue(registry.is_ignored("C:/data/Photo.JPG"))                          # (the case ignored)
        self.assertFalse(registry.is_ignored("scan.sxm"))
        self.assertEqual(len(load_file(self._jpeg())), 1)                                  # still opens on its own
        use(ignored_file_types=["*.png", "*.jpg", "*.jpeg", "*.tif", "*.tiff", "*.bmp", "*.webp", "*.gif"])
        names = [name for name, _ in registry.format_patterns()]
        self.assertNotIn("Picture", names)                                                 # none of its types left
        self.assertNotIn("TIFF image", names)
        use(ignored_file_types=[])                                                         # none ignored
        self.assertEqual(registry.file_patterns(), registry.file_patterns(include_ignored=True))
        self.assertFalse(registry.is_ignored("Photo.jpg"))
        types = dict(registry.pattern_formats())                                           # every type, what reads it
        self.assertIn("Picture", types["*.jpg"])
        self.assertLessEqual({"Spectrum", "Image"}, set(types["*.dat"]))

    def _jpeg(self) -> Path:
        path = self.dir / "photo.jpg"
        if not path.exists():
            picture = QtGui.QImage(8, 6, QtGui.QImage.Format.Format_RGB32)
            picture.fill(QtGui.QColor(90, 90, 90))
            picture.save(str(path), "JPG")
        return path

    def test_saved_and_read_again(self):
        for ignored, expected in ((["*.PNG", "*.jpg", " *.png "], ["*.jpg", "*.png"]), ([], [])):
            with self.subTest(ignored=ignored):
                path = self.dir / f"settings{len(ignored)}.ini"
                store = QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat)
                RepresentationSettings(ignored_file_types=ignored).save(store)
                store.sync()
                again = RepresentationSettings.load(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
                self.assertEqual(again.ignored_file_types, expected)                       # (none ignored: kept so)

    def test_dialog(self):
        dialog = RepresentationDialog(RepresentationSettings(), ["All Supported Files", "All Files (*.*)"])
        try:
            tree = dialog.tree_file_types
            listed = [tree.topLevelItem(k).text(0) for k in range(tree.topLevelItemCount())]
            self.assertEqual(sorted(listed), sorted(registry.file_patterns(include_ignored=True)))  # every type
            self.assertEqual(dialog.ignored_types(), ["*.jpeg", "*.jpg"])                  # ticked at first
            self.assertEqual(dialog.settings(), RepresentationSettings())
            self.assertIn("2 of", dialog.label_ignored.text())
            jpg = next(tree.topLevelItem(k) for k in range(tree.topLevelItemCount())
                       if tree.topLevelItem(k).text(0) == "*.jpg")
            self.assertIn("Picture", jpg.text(1))                                          # Read as
            dialog.edit_type_search.setText("spectrum")                                    # Search: a format...
            shown = [tree.topLevelItem(k).text(0) for k in range(tree.topLevelItemCount())
                     if not tree.topLevelItem(k).isHidden()]
            self.assertIn("*.dat", shown)
            self.assertNotIn("*.jpg", shown)
            dialog.edit_type_search.setText("")
            self.assertFalse(any(tree.topLevelItem(k).isHidden() for k in range(tree.topLevelItemCount())))
            buttons = {b.text(): b for b in dialog.findChildren(QtWidgets.QPushButton)}
            buttons["None"].click()
            self.assertEqual(dialog.settings().ignored_file_types, [])
            buttons["Pictures"].click()
            self.assertEqual(dialog.ignored_types(), list(representation.PICTURE_TYPES))  # (not *.tif: TIFF data)
            buttons["JPEG only (default)"].click()
            self.assertEqual(dialog.ignored_types(), ["*.jpeg", "*.jpg"])
            jpg.setCheckState(0, QtCore.Qt.CheckState.Unchecked)                           # a type ticked off by hand
            self.assertEqual(dialog.settings().ignored_file_types, ["*.jpeg"])
            self.assertIn("1 of", dialog.label_ignored.text())
            again = RepresentationDialog(RepresentationSettings(ignored_file_types=["*.sxm"]), ["All Supported Files"])
            self.assertEqual(again.ignored_types(), ["*.sxm"])
            again.deleteLater()
        finally:
            dialog.deleteLater()

    def test_browser_does_not_list_them(self):
        from yispm.gui.image_browser import ImageBrowser, file_type_choices, file_type_index

        data = self.dir / "data"
        data.mkdir()
        for name in ("photo.jpg", "photo2.JPEG", "plot.png"):
            (data / name).write_bytes(b"\xff\xd8\xff not really a picture")
        sf.write_nanonis_sxm(data / "scan.sxm")
        settings = QtCore.QSettings(str(self.dir / "browser.ini"), QtCore.QSettings.Format.IniFormat)
        browser = ImageBrowser(str(data), settings=settings)
        try:
            browser.show()
            APP.processEvents()
            self.assertEqual(browser.combo_type.currentText(), "All Supported Files")
            self.assertEqual(sorted(browser.file_model.names()), ["plot.png", "scan.sxm"])      # no JPEG
            browser.apply_settings("All Files (*.*)", {})                                      # every file
            self.assertEqual(len(browser.file_model.names()), 4)
            picture = next(label for label, _ in file_type_choices() if label.startswith("Picture ("))
            self.assertNotIn("*.jpg", picture)
            use(ignored_file_types=[])                                                         # none ignored: OK
            browser.apply_settings(picture, {})                        # (the label saved before: the same format)
            self.assertTrue(browser.combo_type.currentText().startswith("Picture ("))
            self.assertIn("*.jpg", browser.combo_type.currentText())
            self.assertEqual(sorted(browser.file_model.names()), ["photo.jpg", "photo2.JPEG", "plot.png"])
            browser.apply_settings("All Supported Files", {})
            self.assertEqual(len(browser.file_model.names()), 4)
            labels = [label for label, _ in file_type_choices()]
            self.assertEqual(file_type_index(labels, "Picture (*.png)"), file_type_index(labels, picture))
            self.assertEqual(file_type_index(labels, "No such format (*.xyz1)"), -1)
            # a format renamed (user's wish: the .3ds files are Line/Grid spectroscopy): saved under its former name,
            # the File Type that lists its files now
            line_grid = next(k for k, label in enumerate(labels) if label.startswith("Line/Grid spectroscopy ("))
            self.assertIn("*.3ds", labels[line_grid])
            self.assertEqual(file_type_index(labels, "Grid spectroscopy (*.3ds;*.specgrid;*_matrix.dat)"), line_grid)
            grid = file_type_index(labels, "Grid spectroscopy (*.specgrid)")
            self.assertTrue(labels[grid].startswith("Grid spectroscopy (") and "*.specgrid" in labels[grid])
        finally:
            browser.preview.clear()
            browser.close()
            browser.deleteLater()
            APP.processEvents()

    def test_routine_folders_skip_them(self):
        from yispm.gui import routine_blocks

        for name in ("a.jpg", "b.sxm", "c.JPEG", "d.png"):
            (self.dir / name).write_bytes(b"x")
        params = {"source": "folder", "folder": str(self.dir), "mask": "*", "subfolders": False}
        taken, left_out = routine_blocks.folder_files(params)
        self.assertEqual([p.name for p in taken], ["b.sxm", "d.png"])
        self.assertEqual([p.name for p in left_out], ["a.jpg", "c.JPEG"])
        self.assertEqual(routine_blocks._files(params), taken)
        taken, left_out = routine_blocks.folder_files(dict(params, mask="*.jpg"))      # the mask names the type
        self.assertEqual(([p.name for p in taken], left_out), (["a.jpg"], []))
        use(ignored_file_types=[])
        self.assertEqual(len(routine_blocks._files(params)), 4)


class ColourScaleTests(_Base):
    def test_colour_bar_spans_the_data_and_numbers_its_ends(self):
        use(relative_z="never")
        w = self.window(self.image())
        data = w.processed_data()
        self.assertEqual(w.plot.colorbar.levels(), (float(data.min()), float(data.max())))  # 0 ... 11, not percentiles
        axis = w.plot.colorbar.axis
        self.assertEqual(axis.data_range, (0.0, 11.0))
        ticks = axis.tickValues(0.0, 11.0, 300)[0][1]
        self.assertIn(0.0, ticks)
        self.assertIn(11.0, ticks)  # both ends numbered
        w.apply_step("plane")       # after processing: the processed data's range
        processed = w.processed_data()
        np.testing.assert_allclose(w.plot.colorbar.levels(), (np.nanmin(processed), np.nanmax(processed)))
        w.plot.set_levels(1.0, 2.0)  # contrast changed with the handles...
        w.plot.reset_levels()        # ... the full range again
        np.testing.assert_allclose(w.plot.colorbar.levels(), (np.nanmin(processed), np.nanmax(processed)))
        self.assertEqual(data_levels(np.full((2, 2), 5.0))[0] < 5.0 < data_levels(np.full((2, 2), 5.0))[1], True)

    def test_contrast_handles_rest_at_the_ends_of_the_bar(self):
        use(relative_z="never")
        w = self.window(self.image())
        bar = w.plot.colorbar
        self.assertEqual(tuple(bar.region.getRegion()), (bar.LOW, bar.HIGH))  # the whole bar = the colour range
        bar.region.setRegion((bar.LOW, (bar.LOW + bar.HIGH) / 2))  # drag the top handle to the middle
        np.testing.assert_allclose(bar.levels(), (0.0, 5.5), atol=bar.rounding)  # colours over the lower half
        bar.region.sigRegionChangeFinished.emit(bar.region)        # release
        self.assertEqual(tuple(bar.region.getRegion()), (bar.LOW, bar.HIGH))
        self.assertEqual(bar.axis.data_range, tuple(bar.levels()))  # the ends are numbered again
        w.plot.reset_levels()
        self.assertEqual(bar.levels(), (0.0, 11.0))

    def test_colour_bar_can_be_hidden(self):
        use(show_scale_bar=False)
        w = self.window(self.image())
        self.assertFalse(w.plot.colorbar_visible())
        self.assertFalse(w.plot.colorbar.isVisible())
        w.plot.set_colorbar_visible(True)
        self.assertTrue(w.plot.colorbar.isVisible())
        state = w.view_state()
        self.assertTrue(state["map"]["colorbar"])
        w.plot.set_colorbar_visible(False)
        w.apply_view_state(state)
        self.assertTrue(w.plot.colorbar_visible())

    def test_interpolation(self):
        use(interpolation="none")
        w = self.window(self.image())
        sharp = w.plot.map_image(min_size=400)
        self.assertEqual(sharp.pixelColor(10, 10), sharp.pixelColor(90, 90))   # one block per data point
        w.plot.set_interpolation("linear")
        self.assertTrue(w.plot.image.smooth)
        smooth = w.plot.map_image(min_size=400)
        self.assertNotEqual(smooth.pixelColor(10, 150), smooth.pixelColor(90, 150))  # graded inside a point
        w.plot.set_interpolation("spline")
        factor = spline_factor((3, 4))
        self.assertEqual(w.plot.image.image.shape, (3 * factor, 4 * factor))  # resampled for display
        self.assertEqual(w.plot.data.shape, (3, 4))                           # the data are not changed
        ramp = np.add.outer(np.arange(6.0), 2 * np.arange(8.0))
        fine = cubic_upsample(ramp, 4)
        self.assertEqual(fine.shape, (24, 32))
        centre = (np.arange(24) + 0.5) / 4 - 0.5, (np.arange(32) + 0.5) / 4 - 0.5
        inside = (slice(6, 14), slice(6, 22))  # away from the edges (where the edge values are repeated)
        np.testing.assert_allclose(fine[inside], np.add.outer(centre[0], 2 * centre[1])[inside],
                                   atol=1e-12)  # a plane stays a plane

    def test_large_images_are_averaged_on_screen(self):
        """More data points than screen pixels (1024 points in about 310 pixels): each pixel shows the mean of the
        points it covers — the finest lattice, a checkerboard, is an even colour, not stripes that are not in the
        data (moiré: the points skipped by the painter's own scaling).  Vector pictures keep every point."""
        rows, cols = np.indices((1024, 1024))
        checkerboard = ImageData(name="checkerboard", source_path=Path("checkerboard"), source_format="test",
                                 x_size=50e-9, y_size=50e-9,
                                 channels=[Channel(name="Z", unit="m", data=((rows + cols) % 2) * 1e-11)])
        for mode in ("none", "linear"):
            use(interpolation=mode)
            plot = self.window(checkerboard).plot
            shown = plot.mapFromScene(plot.image.mapRectToScene(plot.image.boundingRect())).boundingRect()
            self.assertLess(shown.width(), 512)                             # (drawn smaller than its data)
            top_half = shown.adjusted(2, 2, -2, -shown.height() // 2)  # (the scale bar: bottom left)
            picture = plot.grab(top_half).toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
            pixels = np.frombuffer(picture.constBits(), np.uint8).reshape(picture.height(), picture.bytesPerLine())
            pixels = pixels[:, :4 * picture.width()].reshape(picture.height(), picture.width(), 4)[..., :3]
            self.assertLess(int(np.ptp(pixels, axis=(0, 1)).max()), 40, mode)  # (0 and 1: dark and light)
        item = plot.image
        bitmap = QtGui.QImage(200, 200, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        painter = QtGui.QPainter(bitmap)
        painter.scale(0.1, 0.1)
        self.assertEqual(item._on_screen(painter, 1024, 1024).size(), QtCore.QSize(102, 102))  # its pixels
        painter.scale(20, 20)                                               # 2 screen pixels per data point
        self.assertIs(item._on_screen(painter, 1024, 1024), item.qimage)
        painter.end()
        vector = QtGui.QPicture()
        painter = QtGui.QPainter(vector)
        painter.scale(0.1, 0.1)
        self.assertIs(item._on_screen(painter, 1024, 1024), item.qimage)    # every point
        painter.end()

    def test_movie_palette_of_grids(self):
        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        use(movie_palette="movie")
        w = self.window(load_file(path)[0])
        self.assertIsInstance(w, GridWindow)
        cube = w.cube()
        whole = robust_levels(cube)  # grid maps: without the 0.5 % most extreme values (spikes)
        np.testing.assert_allclose(w.map.colorbar.levels(), whole)
        w.slider.setValue(0)
        np.testing.assert_allclose(w.map.colorbar.levels(), whole)  # the same scale at every bias
        w.apply_representation(use(movie_palette="frame"))
        layer = cube[:, :, w.slider.value()]
        np.testing.assert_allclose(w.map.colorbar.levels(), robust_levels(layer))


class RelativeZTests(_Base):
    def test_topography_relative_to_its_minimum_centre_or_maximum(self):
        w = self.window(self.image())  # defaults: Auto, fit to minimum
        z = w.processed_data()
        self.assertTrue(w.relative_z())
        np.testing.assert_allclose(w.plot.data, z - z.min())
        self.assertEqual(w.plot.colorbar.levels(), (0.0, 11.0))
        self.assertIn("relative Z (minimum = 0)", w.processing_label.text())
        for fit, zero in (("maximum", z.max()), ("center", (z.min() + z.max()) / 2)):
            w.apply_representation(use(z_fit=fit))
            np.testing.assert_allclose(w.plot.data, z - zero)
        w.apply_representation(use(relative_z="never"))
        np.testing.assert_allclose(w.plot.data, z)
        self.assertNotIn("relative Z", w.processing_label.text())
        w.apply_step("plane")
        saved, _ = w.processed_dataset()
        np.testing.assert_allclose(saved.channels[0].data, w.processed_data())  # saved: never relative

    def test_auto_is_for_topography_only(self):
        w = self.window(self.image())
        w.combo_channel.setCurrentIndex(2)  # Current (A)
        self.assertFalse(w.relative_z())
        np.testing.assert_allclose(w.plot.data, w.processed_data())
        w.apply_representation(use(relative_z="always"))
        self.assertTrue(w.relative_z())
        self.assertEqual(float(np.nanmin(w.plot.data)), 0.0)
        w.combo_channel.setCurrentIndex(0)
        w.apply_step("derivative")  # a derivative is never "topography" for Auto
        w.apply_representation(use(relative_z="auto"))
        self.assertFalse(w.relative_z())


class MainWindowTests(_Base):
    def setUp(self):
        super().setUp()
        from yispm.gui.main_window import MainWindow

        self.main = MainWindow()
        self.main.resize(1100, 750)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        RepresentationSettings().save(self.main.settings)  # the next tests start from the defaults
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()

    def click(self, window, plot) -> None:
        """A mouse press on ``plot`` (what makes it the active plot)."""
        point = QtCore.QPointF(plot.viewport().rect().center())
        event = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseButtonPress, point, point,
                                  QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.LeftButton,
                                  QtCore.Qt.KeyboardModifier.NoModifier)
        window.eventFilter(plot.viewport(), event)
        APP.processEvents()

    def test_menu_bar(self):
        main = self.main
        self.assertEqual([a.text().replace("&", "") for a in main.menuBar().actions()],
                         ["File", "Edit", "View", "Process", "Advanced process", "Programming interface", "Window",
                          "Help"])
        # the advanced tools (user's wish): fitting, peaks and baselines of curve windows; the superconducting gap
        # fits (one curve, several); the Kondo resonance fit; gate dependent STS; QPI; the geometric phase analysis
        # (an image, maps against the energy, the gap map of a grid); the spectroscopic maps (fit maps, feature maps,
        # ratio maps, radial average); the ncAFM tools (frequency shift deconvolution, KPFM); the miscellaneous tools
        # (no window needed: synthetic images, the color palette generator, vdW heterostructures edges)
        self.assertEqual([a.text().replace("&", "") for a in main.advanced_menu.actions() if not a.isSeparator()],
                         ["Fitting", "Peaks/dips and baseline...", "Superconducting gap", "Kondo resonance",
                          "Gate dependent STS analysis...", "Gate dependent imaging analysis...",
                          "Lawler–Fujita correction...", "QPI data analysis...",
                          "Geometric phase analysis (GPA)", "Spectroscopic maps", "Frequency shift deconvolution...",
                          "KPFM analysis...", "Magnetic force microscopy...", "Nanomechanical analysis...",
                          "Miscellaneous"])

    def test_tool_bars_follow_the_active_window_and_plot(self):
        main = self.main
        main.act_full_image_toolbar.setChecked(False)  # (one row: every image tool on the first tool bar, in order)
        self.assertFalse(main.image_toolbar.isVisible() or main.curve_toolbar.isVisible())  # the browser only
        main.add_data_window(self.image())
        APP.processEvents()
        self.assertTrue(main.image_toolbar.isVisible())
        self.assertFalse(main.curve_toolbar.isVisible())
        self.assertTrue(main.process_actions["plane"].isEnabled())
        # Undo / Original are in the Process menu (Ctrl+Z), not repeated in the image tool bar.  The full
        # colour range is Restore Image Z scale in the Z scale control: neither in the tool bar nor in a menu.
        # Grouped by purpose (user's wish): display first (palette and colours, scale bar, 2D / 3D), then
        # levelling, filters, geometry, analysis, new windows.
        self.assertEqual([a.iconText() for a in main.image_toolbar.actions() if not a.isSeparator() and a.iconText()],
                         ["Palette setting", "Colour Bar", "Insert texts", "Text generator",
                          # (Image drawn settings: a list)
                          "3D settings", "Flatten", "Equalize", "Smooth", "Gaussian smooth",
                          "Matrix convolution", "Nonlinear filters", "Redimension", "Reverse",
                          "Bias auto offset correction", "Lock-in calibration",
                          "Data Readout", "Measure Data",  # (any map: user's wish)
                          "Lattice",  # (an artificial lattice over the image, after Measure Data: user's wish)
                          "Find Maximum and Minimum",
                          "Roughness Analysis", "Flooding", "Grain Analysis", "Terraces & Step Height", "Curvature",
                          "Contour lines", "2D FFT",  # (Contour lines just left of 2D FFT: user's wish)
                          "Merge", "Average image", "Image to Curve", "Average spectrum",
                          "Duplicate", "Select points", "Select areas", "Expanded mode",
                          "Localize acquisition", "Movie", "Average frames", "Remove frames"])
        def groups(rows):  # the tools between separators (a drop-down button: its tool at start), on all the rows
            found, group_of, last = [], {id(action): number for number, action in rows.tools}, None
            for toolbar in rows.used_rows():  # (a row filled: its last group may go on in the next row, user's wish)
                for action in toolbar.actions():
                    if action is rows.title:  # (the "Image:" / "Curve:" label)
                        continue
                    if action.isSeparator():
                        found.append([])
                        continue
                    if not found or (last is not None and found[-1] and group_of[id(action)] != last):
                        found.append([])  # (a row starting with another group than the row before ended with)
                    button = toolbar.widgetForAction(action)
                    found[-1].append(button if button is main.view_button else button.defaultAction())
                    last = group_of[id(action)]
            return found

        p = main.process_actions
        image_groups = groups(main.image_rows)
        self.assertEqual(image_groups, [
            [main.act_palette, main.act_colorbar, main.act_image_drawing, main.act_insert_texts,
             main.act_text_generator],                                         # (user's wish)
            [main.act_show_scale_bar],                                                      # Edit: in its list
            [main.view_button, main.act_3d_settings],
            [p["plane"], p["flatten"], p["equalize"]],                                       # Equalize beside Flatten
            [p["smooth"], p["gaussian_smooth"], p["derivative"], p["matrix_convolution"],   # Derivative: one list
             p["rank_filter"]],
            [p["zoom"], p["centred_zoom"], p["profile"], p["image_redimension"], p["mirror_horizontal"],  # Centred
             p["rotate_90"], p["distortion_drift"], main.act_reverse, p["image_recalibrate"],  # zoom right of Zoom,
             main.act_x_offset, main.act_lockin],                         # Profile beside, Distortion beside Rotate
            [p["data_readout"], p["measure_data"], p["lattice"], p["extremes"], p["roughness"], p["flooding"],
             p["grains"],
             p["terraces"], p["curvature"], p["autocorrelation"], p["mask_editor"], p["remove_lines"],  # Remove Lines,
             main.act_contours, p["fft2d"]],
            # Contour lines: before 2D FFT (user's wish)
            [p["merge"], p["average_images"], p["image_to_curve"], main.act_average_spectrum, main.act_duplicate],
            [main.act_select_points, main.act_select_areas, main.act_expanded, main.act_localize],  # grids
            [main.act_movie, main.act_average_frames, main.act_remove_frames, main.act_frame_to_image]])  # movies
        for action in (main.process_actions["equalize"], main.process_actions["smooth"], main.act_palette,  # icons
                       main.act_colorbar):
            self.assertEqual(main.image_toolbar.widgetForAction(action).toolButtonStyle(),
                             QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
            self.assertFalse(action.icon().isNull())
        for action in main.menuBar().findChildren(QtGui.QAction):  # descriptions without other programs (user's wish)
            for text in (action.toolTip(), action.statusTip()):
                self.assertNotIn("as WSxM", text)
                self.assertNotIn("as in WSxM", text)
        menu_texts = [a.text().replace("&", "") for a in main.menuBar().findChildren(QtGui.QAction)]
        self.assertFalse(any("Full Colour Range" in text or "Full Range" in text for text in menu_texts))
        # Plane: first of the levelling, one button with a drop-down list (Global plane at start, Local plane)
        self.assertIn(main.plane_button, [main.image_toolbar.widgetForAction(a) for a in main.image_toolbar.actions()])
        self.assertIs(main.plane_button.defaultAction(), main.process_actions["plane"])
        self.assertEqual([a.iconText() for a in main.plane_button.menu().actions()],
                         ["Global plane", "Local plane", "Fit 2nd (global)", "Fit 2nd (local)",
                          "Polynomial fit (global)", "Polynomial fit (local)"])
        # Derivative: one button with a drop-down list, the simple derivative first and at start (user's wish)
        self.assertIn(main.derivative_button,
                      [main.image_toolbar.widgetForAction(a) for a in main.image_toolbar.actions()])
        self.assertIs(main.derivative_button.defaultAction(), main.process_actions["derivative"])
        self.assertEqual([a.iconText() for a in main.derivative_button.menu().actions()],
                         ["Derivative", "Derivative advanced"])
        # Image drawn settings: at start, Copy / Paste Image Design in its list (user's wish)
        self.assertIs(main.image_drawing_button.defaultAction(), main.act_image_drawing)
        self.assertEqual([a.iconText() for a in main.image_drawing_button.menu().actions()],
                         ["Image drawn settings", "Copy Image Design", "Paste Image Design"])
        # Zoom: one button with a drop-down list, Zoom first and at start (user's wish)
        self.assertIn(main.zoom_button, [main.image_toolbar.widgetForAction(a) for a in main.image_toolbar.actions()])
        self.assertIs(main.zoom_button.defaultAction(), main.process_actions["zoom"])
        self.assertEqual([a.iconText() for a in main.zoom_button.menu().actions()], ["Zoom", "Multiple zoom"])
        # Centred zoom and Polygon zoom: a button of their own, right of Zoom, Centred zoom on it (user's wish)
        self.assertIs(main.centred_zoom_button.defaultAction(), main.process_actions["centred_zoom"])
        self.assertEqual([a.iconText() for a in main.centred_zoom_button.menu().actions()],
                         ["Centred zoom", "Polygon zoom"])
        tools = [a.defaultWidget() if isinstance(a, QtWidgets.QWidgetAction) else a
                 for group in main._image_tool_groups for a in group]
        self.assertIs(tools[tools.index(main.zoom_button) + 1], main.centred_zoom_button)
        # Profile: the same, Profile first and at start (user's wish)
        self.assertIn(main.profile_button, [main.image_toolbar.widgetForAction(a) for a in main.image_toolbar.actions()])
        self.assertIs(main.profile_button.defaultAction(), main.process_actions["profile"])
        self.assertEqual([a.iconText() for a in main.profile_button.menu().actions()], ["Profile", "Multiple profile"])
        # Mirror, Rotate and Recalibrate: buttons with drop-down lists (user's wish)
        self.assertEqual([a.iconText() for a in main.mirror_button.menu().actions()],
                         ["Horizontal mirror", "Vertical mirror"])
        self.assertEqual([a.iconText() for a in main.rotate_button.menu().actions()],
                         ["Rotate +90°", "Rotate −90°", "Rotate 180°", "Rotate by an angle", "Symmetrize"])
        self.assertEqual([a.iconText() for a in main.recalibrate_button.menu().actions()],
                         ["Recalibrate an Image", "Recalibrate Multiple Images"])
        self.assertNotIn(main.act_undo_process, main.image_toolbar.actions())
        self.assertNotIn(main.act_restore, main.image_toolbar.actions())
        reverse = main.image_toolbar.widgetForAction(main.act_reverse)   # "-Z" icon
        self.assertEqual(reverse.toolButtonStyle(), QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.assertFalse(main.act_reverse.icon().isNull())
        self.assertIn("Reverse", main.act_reverse.toolTip())
        self.assertIn("<b>Colour Bar</b>", main.act_colorbar.toolTip())      # its name, as the other icons
        image_window = main.active_data_window()
        main.act_reverse.trigger()                                            # same function: reversed colours
        self.assertTrue(image_window.reversed_colours and main.act_reverse.isChecked())
        main.act_reverse.trigger()
        self.assertFalse(image_window.reversed_colours)
        main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        APP.processEvents()
        self.assertTrue(main.curve_toolbar.isVisible())
        self.assertFalse(main.image_toolbar.isVisible())
        spectrum = main.active_data_window()
        # Only the curve tools, as icon buttons: Normalise (in the window), Undo / Original (Process menu),
        # zoom and grid (buttons inside the graph) are not repeated in the tool bar.
        # Grouped by purpose, in the order of the image tool bar: display, processing, axes, measurements, new windows
        for _ in range(4):  # (the curve tools on the rows the window's width wants)
            APP.processEvents()
        curve_groups = groups(main.curve_rows)
        self.assertEqual([[a.iconText() for a in group] for group in curve_groups],
                         [["Curve drawn settings", "Show average", "Text generator"],
                          ["Smooth", "Derivative", "Invert the curve (Y-axis)", "Invert the curve (X-axis)",
                           "Graph level"],
                          ["Zoom", "Redimension", "Recalibrate a curve", "Bias auto offset correction",
                           "Lock-in calibration"],                                  # (left of Lock-in: user's wish)
                          ["Measure", "Measure two points", "1D Fourier transform", "Find peaks", "Statistics",
                           "Localize acquisition"],
                          ["Merge curves", "Subtract curve", "Graph align", "Average line", "Average spectrum",
                           "Extract line", "Curve to image", "Send to Data Book", "Duplicate"]])
        self.assertTrue(all(not a.icon().isNull() for group in curve_groups for a in group))
        # Recalibrate: a button with a drop-down list (user's wish), Recalibrate a curve at first
        self.assertEqual([a.iconText() for a in main.curve_recalibrate_button.menu().actions()],
                         ["Recalibrate a curve", "Multiple recalibrate"])
        self.assertIs(main.curve_recalibrate_button.defaultAction(), main.act_recalibrate)
        # Derivative: the same (user's wish), the simple derivative at first
        self.assertEqual([a.iconText() for a in main.curve_derivative_button.menu().actions()],
                         ["Derivative", "Curve derivative settings"])
        self.assertIs(main.curve_derivative_button.defaultAction(), main.act_curve_derivative)
        # Zoom: the same (user's wish), Zoom at first, Multiple zoom (several windows of curves) in its list
        self.assertEqual([a.iconText() for a in main.curve_zoom_button.menu().actions()], ["Zoom", "Multiple zoom"])
        self.assertIs(main.curve_zoom_button.defaultAction(), main.act_zoom)
        self.assertEqual(main.curve_toolbar.toolButtonStyle(), QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.assertNotIn(main.act_undo_process, main.curve_toolbar.actions())
        item = spectrum.plot.getPlotItem()
        self.assertIn("whole curves", item.autoBtn.toolTip())    # what the "A" button does
        self.assertIn("whole image", main.data_windows()[0].widget().plot.plot.autoBtn.toolTip())
        self.assertTrue(main.act_invert_x.isEnabled())           # a window of curves
        button = spectrum.plot.grid_button                       # grid button inside the graph, right of "A"
        self.assertGreater(button.pos().x(), item.autoBtn.pos().x())
        self.assertAlmostEqual(button.pos().y(), item.autoBtn.pos().y())
        item.mouseHovering = True
        item.updateButtons()
        self.assertTrue(button.isVisible())                       # shown while the mouse is over the graph
        self.assertFalse(item.ctrl.xGridCheck.isChecked())        # no grid at first
        button.clicked.emit(button)
        self.assertTrue(item.ctrl.xGridCheck.isChecked())         # grid lines on
        item.mouseHovering = False
        item.updateButtons()
        self.assertFalse(button.isVisible())

        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        main.add_data_window(load_file(path)[0])
        APP.processEvents()
        grid = main.active_data_window()
        self.assertTrue(main.image_toolbar.isVisible())            # the map first
        self.assertTrue(main.process_actions["plane"].isEnabled())  # Global plane: every map (user's wish)
        self.assertFalse(main.process_actions["fit2"].isEnabled())  # (the other image processing: images only)
        self.assertTrue(main.act_colorbar.isEnabled())
        self.click(grid, grid.spectrum)
        self.assertTrue(main.curve_toolbar.isVisible())            # clicked the spectrum: curve tools
        self.assertFalse(main.image_toolbar.isVisible())
        self.assertTrue(main.act_invert_y.isEnabled() and main.act_smooth.isEnabled())
        self.assertFalse(main.act_invert_x.isEnabled())           # the bias axis of a grid stays
        self.click(grid, grid.map)
        self.assertTrue(main.image_toolbar.isVisible())
        main.act_colorbar.trigger()                                # Image tool bar ▸ Colour Bar
        self.assertFalse(grid.map.colorbar_visible())

    def test_full_image_toolbar(self):
        """View ▸ Full image toolbar (user's wish): the groups of image tools that do not fit in the window's width on
        the rows below, instead of behind the » button — as many rows as needed: a tool added later pushes the others
        down (user's wish), at the window's width of before (1100 px)."""
        main = self.main
        self.addCleanup(main.settings.remove, "view/image_tools_two_rows")  # (the next tests: one row again)

        def settle():
            for _ in range(4):
                APP.processEvents()

        def overflowing(toolbar):  # (its » button: tools hidden behind it)
            button = toolbar.findChild(QtWidgets.QToolButton, "qt_toolbar_ext_button")
            return button is not None and button.isVisible()

        def check_rows(rows, every):
            """Every tool once, in order, on the rows shown; no row starts or ends with a separator, none
            overflows, and every row but the last is full (user's wish): the first tool of the next row would not
            have fitted at its end — a group goes on in the next row rather than leaving a row half empty."""
            used = rows.used_rows()
            self.assertTrue(all(toolbar.isVisible() for toolbar in used))
            self.assertFalse(any(toolbar.isVisible() for toolbar in rows.rows[len(used):]))
            placed = [a for toolbar in used for a in toolbar.actions() if not a.isSeparator() and a is not rows.title]
            self.assertEqual(placed, every)
            style = used[0].style()
            spacing = style.pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ToolBarItemSpacing, None, used[0])
            separator = style.pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ToolBarSeparatorExtent, None, used[0])
            group_of = {id(action): number for number, action in rows.tools}
            for number, toolbar in enumerate(used):
                actions = [a for a in toolbar.actions() if a is not rows.title]
                self.assertFalse(actions[0].isSeparator() or actions[-1].isSeparator())
                self.assertFalse(overflowing(toolbar), f"row {number + 1} overflows")
                if number + 1 < len(used):  # (its next tool at its end: with the spacing, and a separator if it
                    following = used[number + 1]  # starts another group)
                    first = next(a for a in following.actions() if not a.isSeparator() and a is not rows.title)
                    new_group = group_of[id(first)] != group_of[id(actions[-1])]
                    room = main.width() - (toolbar.x() if number == 0 else 0) - 4
                    needed = (toolbar.sizeHint().width() + following.widgetForAction(first).sizeHint().width()
                              + spacing + ((separator + spacing) if new_group else 0))
                    # (within a few pixels: the program measures a row's own width — title, handle, margins — from
                    # the tool bars before they change, which with fonts of fractional widths, macOS', may differ by a
                    # pixel or two from the sizes measured here afterwards)
                    self.assertGreater(needed + 4, room, f"row {number + 1} is not full")
            return used

        self.assertIn(main.act_full_image_toolbar, main._view_menu.actions())
        self.assertEqual(main.act_full_image_toolbar.text(), "Full image toolbar")
        self.assertTrue(main.act_full_image_toolbar.isChecked())                   # at first: ticked (user's wish),
        self.assertTrue(main.settings.value("view/image_tools_two_rows", type=bool))  # kept from the first start
        main.act_full_image_toolbar.setChecked(False)                              # unticked: one row
        main.add_data_window(self.image())
        settle()
        self.assertFalse(main.image_toolbar_2.isVisible())
        self.assertTrue(overflowing(main.image_toolbar))                           # (1100 px: too narrow)
        every = [action for group in main._image_tool_groups for action in group]
        main.act_full_image_toolbar.setChecked(True)
        settle()
        self.assertTrue(main.settings.value("view/image_tools_two_rows", False, type=bool))  # kept (the key of its
        # former name, Image tool bar on two rows: a choice made then stays)
        rows = check_rows(main.image_rows, every)
        self.assertGreaterEqual(len(rows), 2)
        self.assertIs(rows[1], main.image_toolbar_2)
        last = rows[-1]
        movie = last.widgetForAction(main.act_movie)                               # (an icon button there too)
        self.assertEqual(movie.toolButtonStyle(), QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.assertIn(main.frame_to_image_button, [last.widgetForAction(a) for a in last.actions()])  # (with a list)
        main.resize(1720, 750)                                                     # a little too narrow: the
        settle()                                                                   # last tools below
        self.assertEqual(len(check_rows(main.image_rows, every)), 2)
        main.resize(2600, 750)                                                     # wide enough: one row again
        settle()
        self.assertEqual(len(check_rows(main.image_rows, every)), 1)
        self.assertFalse(main.image_toolbar_2.isVisible())
        main.resize(800, 750)                                                      # narrow: more rows, all shown
        settle()
        self.assertGreater(len(check_rows(main.image_rows, every)), len(rows))
        main.resize(1100, 750)
        settle()
        self.assertEqual(len(check_rows(main.image_rows, every)), len(rows))
        main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        settle()
        self.assertFalse(any(toolbar.isVisible() for toolbar in main.image_rows.rows))  # curve tools: their own rows
        check_rows(main.curve_rows, [a for group in main._curve_tool_groups for a in group])
        main.mdi.setActiveSubWindow(main.data_windows()[0])
        settle()
        self.assertTrue(main.image_toolbar_2.isVisible())
        self.assertFalse(any(toolbar.isVisible() for toolbar in main.curve_rows.rows))
        main.act_full_image_toolbar.setChecked(False)                              # off: one row
        settle()
        self.assertFalse(main.image_toolbar_2.isVisible())
        self.assertEqual(main.image_toolbar_2.actions(), [])
        self.assertTrue(overflowing(main.image_toolbar))

    def test_curve_tools_always_on_rows_that_fit(self):
        """The curve tools are never hidden behind a » button: those that do not fit go to the rows below (user's
        wish), whatever View ▸ Full image toolbar says."""
        main = self.main
        main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        every = [a for group in main._curve_tool_groups for a in group]
        for width, many in ((2600, False), (1100, True), (700, True)):
            main.resize(width, 750)
            for _ in range(4):
                APP.processEvents()
            used = main.curve_rows.used_rows()
            self.assertEqual(len(used) > 1, many, width)
            placed = [a for toolbar in used for a in toolbar.actions()
                      if not a.isSeparator() and a is not main.curve_rows.title]
            self.assertEqual(placed, every)
            for toolbar in used:
                button = toolbar.findChild(QtWidgets.QToolButton, "qt_toolbar_ext_button")
                self.assertFalse(button is not None and button.isVisible(), width)

    def test_icon_size(self):
        """View ▸ Icon Size (user's wish): Extra small … Extra large icons in every row of the Image and Curve tool bars
        and on their buttons with a list — Medium (24 px, the size of before) at start, kept for the next start —, the
        tools laid out again in the window's width: on one row when they fit, on more when they do not."""
        from yispm.gui.main_window import MainWindow

        main = self.main
        self.addCleanup(main.settings.remove, "view/tool_icon_size")
        self.addCleanup(main.settings.remove, "view/image_tools_two_rows")

        def settle():
            for _ in range(4):
                APP.processEvents()

        menu = next(m for m in main._view_menu.findChildren(QtWidgets.QMenu) if m.title() == "Icon Size")
        self.assertEqual([a.text() for a in menu.actions()], ["Extra small", "Small", "Medium", "Large", "Extra large"])
        self.assertTrue(all(a.isCheckable() for a in menu.actions()))
        self.assertEqual(main.icon_size(), "Medium")
        self.assertEqual(main.image_toolbar.iconSize(), QtCore.QSize(24, 24))
        main.act_full_image_toolbar.setChecked(True)
        # (1300 px: the curve tools beside the main tool bar — Open … Data Browser, with Save As and the sessions
        # since the user's wish — fit on one row with the smallest icons, not with Medium ones)
        main.resize(1300, 750)
        image = main.add_data_window(self.image())
        curves = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        settle()
        rows = {}
        for name, pixels in (("Extra small", 16), ("Medium", 24), ("Extra large", 40)):
            main.icon_size_actions[name].trigger()
            settle()
            size = QtCore.QSize(pixels, pixels)
            self.assertTrue(all(t.iconSize() == size for t in (*main.image_rows.rows, *main.curve_rows.rows)), name)
            self.assertTrue(all(b.iconSize() == size for b in (*main._dropdown_buttons, main.view_button)), name)
            self.assertEqual(main.curve_smooth_button.iconSize(), size)  # (Smooth: a button with a drop-down list)
            counts = []
            for window, tools in ((curves, main.curve_rows), (image, main.image_rows)):
                main.mdi.setActiveSubWindow(window)
                settle()
                used = tools.used_rows()
                self.assertEqual([a for toolbar in used for a in toolbar.actions()
                                  if not a.isSeparator() and a is not tools.title],
                                 [a for group in tools.groups for a in group])  # every tool, in order
                for toolbar in used:
                    self.assertTrue(toolbar.isVisible())
                    self.assertEqual(toolbar.iconSize(), size)                   # (the rows made for it too)
                    button = toolbar.findChild(QtWidgets.QToolButton, "qt_toolbar_ext_button")
                    self.assertFalse(button is not None and button.isVisible(), name)  # nothing hidden
                counts.append(len(used))
            rows[name] = counts
        self.assertEqual(rows["Extra small"][0], 1)                              # 1300 px: the curve tools on one row
        self.assertGreater(rows["Medium"][0], rows["Extra small"][0])             # (two, as before)
        self.assertGreater(rows["Extra large"][1], rows["Medium"][1])             # the image tools: one more row
        self.assertGreater(main.image_toolbar.height(), 40)
        self.assertEqual(main.settings.value("view/tool_icon_size"), "Extra large")
        again = MainWindow()                                                      # the next start: the same size
        try:
            self.assertEqual(again.icon_size(), "Extra large")
            self.assertTrue(again.icon_size_actions["Extra large"].isChecked())
            self.assertEqual(again.curve_toolbar.iconSize(), QtCore.QSize(40, 40))
            self.assertEqual(again.zoom_button.iconSize(), QtCore.QSize(40, 40))
        finally:
            again._quitting = True
            again.close()
            again.deleteLater()

    def test_tool_bar_position(self):
        """View ▸ Tool Bar Position (user's wish): every tool bar at the top (at first) or the bottom, horizontal, or on
        the left or the right, vertical — the Image and Curve tools on as many rows (columns) as they need, every tool
        shown, in order —, kept for the next start."""
        from yispm.gui.main_window import TOOL_BAR_AREA_KEY, MainWindow

        main = self.main
        self.addCleanup(main.settings.remove, TOOL_BAR_AREA_KEY)
        self.addCleanup(main.settings.remove, "view/image_tools_two_rows")
        area = QtCore.Qt.ToolBarArea

        def settle():
            for _ in range(6):
                APP.processEvents()

        menu = next(m for m in main._view_menu.findChildren(QtWidgets.QMenu) if m.title() == "Tool Bar Position")
        self.assertEqual([a.text() for a in menu.actions()], ["Top", "Bottom", "Left", "Right"])
        self.assertEqual(main.tool_bar_area(), "Top")                             # (at first: as always)
        self.assertEqual(main.toolBarArea(main.main_toolbar), area.TopToolBarArea)
        main.act_full_image_toolbar.setChecked(True)
        image = main.add_data_window(self.image())
        curves = main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        settle()
        expected = {"Top": area.TopToolBarArea, "Bottom": area.BottomToolBarArea, "Left": area.LeftToolBarArea,
                    "Right": area.RightToolBarArea}
        for name in ("Left", "Right", "Bottom", "Top"):
            main.tool_bar_area_actions[name].trigger()
            settle()
            standing = name in ("Left", "Right")
            orientation = QtCore.Qt.Orientation.Vertical if standing else QtCore.Qt.Orientation.Horizontal
            self.assertTrue(main.tool_bar_area_actions[name].isChecked())
            self.assertTrue(main.main_toolbar.isVisible())
            for window, tools in ((curves, main.curve_rows), (image, main.image_rows)):
                with self.subTest(position=name, tools=tools.rows[0].objectName()):
                    main.mdi.setActiveSubWindow(window)
                    settle()
                    used = tools.used_rows()
                    self.assertEqual([a for toolbar in used for a in toolbar.actions()
                                      if not a.isSeparator() and a is not tools.title],
                                     [a for group in tools.groups for a in group])  # every tool, in order
                    workspace = main.centralWidget().geometry()
                    for toolbar in (main.main_toolbar, *used):
                        self.assertEqual(main.toolBarArea(toolbar), expected[name])
                        self.assertEqual(toolbar.orientation(), orientation)
                        self.assertTrue(toolbar.isVisible())
                        button = toolbar.findChild(QtWidgets.QToolButton, "qt_toolbar_ext_button")
                        self.assertFalse(button is not None and button.isVisible())  # nothing hidden behind »
                        if standing:                                      # (a column: beside the workspace)
                            self.assertLessEqual(toolbar.geometry().bottom(), workspace.bottom())
                            self.assertTrue(toolbar.geometry().right() < workspace.left() if name == "Left"
                                            else toolbar.geometry().left() > workspace.right())
                        else:
                            self.assertTrue(toolbar.geometry().bottom() < workspace.top() if name == "Top"
                                            else toolbar.geometry().top() > workspace.bottom())
                    self.assertEqual(tools.title.isVisible(), not standing)  # ("Image:" only on rows)
                    if standing and tools is main.image_rows:
                        self.assertGreater(len(used), 1)                  # (750 px high: more than one column)
        self.assertEqual(main.settings.value(TOOL_BAR_AREA_KEY), "Top")
        main.set_tool_bar_area("Left")
        again = MainWindow()                                                     # the next start: on the left
        try:
            self.assertEqual(again.tool_bar_area(), "Left")
            self.assertTrue(again.tool_bar_area_actions["Left"].isChecked())
            for toolbar in (again.main_toolbar, again.image_toolbar, again.curve_toolbar, again.curve_toolbar_2):
                self.assertEqual(again.toolBarArea(toolbar), area.LeftToolBarArea)
            self.assertFalse(again.image_rows.title.isVisible())
        finally:
            again._quitting = True
            again.close()
            again.deleteLater()

    def test_settings_dialog_applies_to_open_windows_and_is_saved(self):
        main = self.main
        main.add_data_window(self.image())
        APP.processEvents()
        window = main.active_data_window()
        self.assertEqual(window.plot.interpolation(), "linear")
        main.apply_representation(RepresentationSettings(interpolation="none", relative_z="never",
                                                         browser_file_type="All Files (*.*)",
                                                         thumbnail_filters={"plane": False, "flatten": True}))
        self.assertEqual(window.plot.interpolation(), "none")
        np.testing.assert_allclose(window.plot.data, window.processed_data())
        browser = main.browser_window.widget()
        self.assertEqual(browser.combo_type.currentText(), "All Files (*.*)")
        self.assertEqual((browser.chk_plane.isChecked(), browser.chk_flatten.isChecked()), (False, True))
        self.assertEqual(RepresentationSettings.load(main.settings).interpolation, "none")
        main.apply_representation(RepresentationSettings(preview_curve_colour=(0, 160, 0)))  # (user's wish)
        self.addCleanup(representation.set_current, RepresentationSettings())
        self.assertEqual(browser.preview.curve_colours, ((0, 160, 0), (230, 120, 20)))
        self.assertIn(main.act_representation, main.file_menu.actions())

    def test_ask_before_discarding_processed_windows(self):
        main = self.main
        asked = []
        main.ask_discard = lambda widgets: asked.append(widgets) or False  # answer "No"
        main.add_data_window(self.image())
        APP.processEvents()
        window = main.mdi.currentSubWindow()
        window.close()  # no processing: no question
        APP.processEvents()
        self.assertEqual(asked, [])
        main.apply_representation(RepresentationSettings(ask_discard=True))
        main.add_data_window(self.image(), {"plane": True})
        APP.processEvents()
        window = main.mdi.currentSubWindow()
        window.close()
        APP.processEvents()
        self.assertEqual(len(asked), 1)
        self.assertIn(window, main.data_windows())  # "No": the window stays
        event = QtGui.QCloseEvent()
        main.closeEvent(event)
        self.assertFalse(event.isAccepted())        # quitting asks too
        main.ask_discard = lambda widgets: True
        window.close()
        APP.processEvents()
        APP.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)
        self.assertEqual(main.data_windows(), [])

    def test_files_with_several_images(self):
        main = self.main
        path = sf.write_nanonis_sxm(self.dir / "scan.sxm")  # Z forward, Z backward, Current
        main.open_paths([path])
        self.assertEqual(len(main.data_windows()), 1)       # one window with a channel box
        main.apply_representation(RepresentationSettings(multiple_images="extract"))
        main.open_paths([path])
        windows = main.data_windows()[1:]
        self.assertEqual(len(windows), 3)                   # one window per image
        self.assertTrue(all(isinstance(w.widget(), ImageWindow) for w in windows))
        self.assertIn("[Current", windows[2].widget().dataset.name)
        self.assertEqual([len(w.widget().dataset.channels) for w in windows], [1, 1, 1])
        main.apply_representation(RepresentationSettings(multiple_images="ask"))
        main.ask_extract_images = lambda dataset: False
        main.open_paths([path])
        self.assertEqual(len(main.data_windows()), 5)


if __name__ == "__main__":
    unittest.main()
