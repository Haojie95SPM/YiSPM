# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of palettes (*.lut files of WSxM and of this program) and of Process ▸ Palette Settings."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import clipboard, colormaps, palettes, representation  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.image_tools import gradient_stops  # noqa: E402
from yispm.gui.palette_dialog import MergePaletteDialog, PaletteDialog  # noqa: E402
from yispm.gui.representation import RepresentationSettings  # noqa: E402
from yispm.gui.palettes import (PROGRAM_FORMAT, PROGRAM_HEADER, WSXM_FORMAT, ZERO, Palette, file_format,  # noqa: E402
                                      merge_palettes, palette_files, palette_text, read_palette, write_palette)

from .capture import (EMR_EXTTEXTOUTW, EMR_FILLPATH, EMR_GRADIENTFILL, EMR_STRETCHDIBITS,  # noqa: E402
                      captured_copy, emf_records)

WSXM_FOLDER = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "WSxM"


def tearDownModule():
    clipboard.release_clipboard()  # Copy to Clipboard is tested here


def wsxm_lut(path: Path, copyright: str = "Nanotec Electronica") -> Path:
    """A WSxM palette written as WSxM writes it: keys sorted as text, y = 255 − intensity, LF.
    Red: a ramp (11 points); green: 0; blue: the opposite ramp; entry 128 in the colour (1, 2, 3)."""
    red_x = [0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 255]
    red = sorted((f"Control Point {k}", f"({x} , {255 - x})") for k, x in enumerate(red_x))  # 0, 1, 10, 2...
    lines = [f"WSxM file copyright {copyright}", "New Format Palette. 2001", "Image header size: 900", "",
             "[Blue Info]", "", "    Control Point 0: (0 , 0)", "    Control Point 1: (255 , 255)",
             "    Number of Control Points: 2", "", "[Green Info]", "", "    Control Point 0: (0 , 255)",
             "    Control Point 1: (255 , 255)", "    Number of Control Points: 2", "",
             "[Palette Generation Settings]", "", "    Derivate Mode for the last blue Point: Automatic",
             "    Derivate Mode for the last green Point: Zero", "    Derivate Mode for the last red Point: Automatic",
             "    Is there a particular palette index colored?: Yes",
             "    Level of R,G,B Color for the particular palette index: (1 , 2 , 3)",
             "    Particular palette index colored: 128", "    Smooth Blue: No", "    Smooth Green: No",
             "    Smooth Red: No", "", "[Red Info]", ""]
    lines += [f"    {key}: {value}" for key, value in red] + ["    Number of Control Points: 11", "", "[Header end]", ""]
    path.write_text("\n".join(lines), encoding="ascii")
    return path


class OwnFolderMixin:
    """Each test has its own palette folder (the one source of colour maps), empty at first, and starts
    with no other palette."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.folder = self.dir / "palettes"
        self.folder.mkdir()
        colormaps._PALETTES.clear()
        colormaps._TABLES.clear()
        representation.set_current(RepresentationSettings(palette_folder=str(self.folder)))

    def tearDown(self):
        colormaps._PALETTES.clear()
        colormaps._TABLES.clear()
        representation.set_current(RepresentationSettings())  # the program's palettes folder again
        self.tmp.cleanup()


class ProgramFolderTests(unittest.TestCase):
    """The program's palettes folder: its "palettes" folder; the single-file program (YiSPM.exe), whose own files are
    unpacked anew at each start and deleted when it closes: a lasting folder — next to it, else in the user's
    application data, given the program's own colour maps it lacks."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.bundled = self.dir / "unpacked" / "palettes"
        self.bundled.mkdir(parents=True)
        for name in ("Gray.lut", "jet.lut"):
            (self.bundled / name).write_text(name, encoding="ascii")
        self.exe = self.dir / "program" / "YiSPM.exe"
        self.exe.parent.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def frozen(self):
        return mock.patch.multiple(sys, frozen=True, executable=str(self.exe), create=True)

    def test_from_the_source(self):
        self.assertEqual(palettes.program_palette_folder(self.bundled), self.bundled)
        self.assertEqual(palettes.DEFAULT_FOLDER, palettes.BUNDLED_FOLDER)   # (python main.py: as it was)
        self.assertTrue(any(palettes.DEFAULT_FOLDER.glob("*.lut")))

    def own_data_folder(self):
        """The user's application data (each system's: %APPDATA%, ~/Library/Application Support...) in the test's
        folder — the user's own left alone."""
        appdata = self.dir / "AppData" / "YiSPM"
        return appdata, mock.patch.object(palettes, "user_data_folder", lambda platform=None: appdata)

    def test_single_file_program(self):
        appdata, own = self.own_data_folder()
        with self.frozen(), own:
            folder = palettes.program_palette_folder(self.bundled)
            self.assertEqual(folder, appdata / "palettes")                   # in the user's application data...
            self.assertEqual(sorted(p.name for p in folder.glob("*.lut")), ["Gray.lut", "jet.lut"])  # ...filled
            (folder / "Mine.lut").write_text("mine", encoding="ascii")       # the user's palettes kept,
            (folder / "jet.lut").write_text("edited", encoding="ascii")      # edited ones too,
            (folder / "Gray.lut").unlink()                                   # the program's own given again
            self.assertEqual(palettes.program_palette_folder(self.bundled), folder)
            self.assertEqual(sorted(p.name for p in folder.glob("*.lut")), ["Gray.lut", "Mine.lut", "jet.lut"])
            self.assertEqual((folder / "jet.lut").read_text(encoding="ascii"), "edited")
            beside = self.exe.parent / "palettes"                            # a palettes folder next to it: that one
            beside.mkdir()
            self.assertEqual(palettes.program_palette_folder(self.bundled), beside.resolve())

    def test_macos_application(self):
        # YiSPM.app: its files inside it, never written (its signature) — none beside its executable (Contents/MacOS)
        appdata, own = self.own_data_folder()
        executable = self.dir / "YiSPM.app" / "Contents" / "MacOS" / "YiSPM"
        executable.parent.mkdir(parents=True)
        with mock.patch.multiple(sys, frozen=True, executable=str(executable), create=True), own:
            self.assertEqual(palettes.program_palette_folder(self.bundled), appdata / "palettes")


class FileTests(OwnFolderMixin, unittest.TestCase):
    def test_wsxm_palette(self):
        palette = read_palette(wsxm_lut(self.dir / "Test.lut"))
        self.assertEqual((palette.name, palette.file_format), ("Test", WSXM_FORMAT))
        self.assertEqual([x for x, _ in palette.points["red"]], [0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 255])
        table = palette.table()
        expected = np.arange(256)
        expected_red = expected.copy()
        expected_red[128] = 1
        np.testing.assert_array_equal(table[:, 0], expected_red)        # red: 255 − y, in point order
        self.assertEqual(int(table[:, 1].max()), 2)                       # green: 0 (but entry 128)
        self.assertEqual(table[0, 2], 255)                                # blue: the opposite ramp
        self.assertEqual(table[255, 2], 0)
        self.assertEqual(tuple(table[128]), (1, 2, 3))                    # the particular palette index
        self.assertEqual(palette.derivative["green"], ZERO)

    def test_program_format(self):
        palette = read_palette(wsxm_lut(self.dir / "Test.lut"))
        path = write_palette(self.dir / "own" / "Mine.lut", palette)
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertEqual(lines[:3], [PROGRAM_HEADER, "Format version: 1", "Palette mode: Continuous"])
        self.assertNotIn("WSxM", text)                                    # this program's header
        self.assertIn(b"\r\n", path.read_bytes())
        # the sections, in this order, with their keys and values (y = 255 − intensity)
        sections = [line for line in lines if line.startswith("[")]
        self.assertEqual(sections, ["[Blue Info]", "[Green Info]", "[Palette Generation Settings]", "[Red Info]",
                                    "[Header end]"])
        self.assertIn("    Control Point 0: (0 , 0)", lines)              # blue: intensity 255 at entry 0
        self.assertIn("    Level of R,G,B Color for the particular palette index: (1 , 2 , 3)", lines)
        self.assertIn("    Derivate Mode for the last green Point: Zero", lines)
        again = read_palette(path)
        self.assertEqual((again.name, again.file_format), ("Mine", PROGRAM_FORMAT))
        self.assertEqual(again.points, palette.points)
        np.testing.assert_array_equal(again.table(), palette.table())
        palette.discrete = True                                           # the palette mode: in our header
        self.assertIn("Palette mode: Discrete", palette_text(palette))
        self.assertTrue(read_palette(write_palette(self.dir / "d.lut", palette)).discrete)

    def test_recognition(self):
        self.assertEqual(file_format(wsxm_lut(self.dir / "a.lut")), WSXM_FORMAT)
        self.assertEqual(file_format(wsxm_lut(self.dir / "b.lut", copyright="UAM")), WSXM_FORMAT)
        self.assertEqual(file_format(write_palette(self.dir / "c.lut", Palette())), PROGRAM_FORMAT)
        other = self.dir / "other.lut"
        other.write_text("[Red Info]\nControl Point 0: (0 , 0)\n")
        self.assertIsNone(file_format(other))
        with self.assertRaises(ValueError):
            read_palette(other)

    def test_interpolation(self):
        palette = Palette()
        palette.points["red"] = [(0, 0), (128, 255), (255, 0)]
        linear = palette.channel("red")
        self.assertAlmostEqual(linear[64], 127.5)
        palette.smooth["red"] = True
        palette.derivative["red"] = ZERO
        flat = palette.channel("red")
        self.assertLess(flat[2], linear[2] / 2)                           # leaves the ends flat
        self.assertAlmostEqual(flat[128], 255.0)
        palette.derivative["red"] = "automatic"
        self.assertAlmostEqual(palette.channel("red")[2], linear[2], delta=1.5)  # with the end segments' slope
        palette.smooth["red"], palette.discrete = False, True
        bands = palette.channel("red")
        self.assertEqual((bands[127], bands[128], bands[254]), (0.0, 255.0, 255.0))  # each point's value until the next

    def test_no_duplicates_between_folders(self):
        own, other = self.dir / "own", self.dir / "wsxm"
        own.mkdir()
        other.mkdir()
        write_palette(own / "Same.lut", Palette())
        wsxm_lut(other / "same.lut")                                      # same name (any case), WSxM's
        wsxm_lut(other / "Other.lut")
        wsxm_lut(own / "Mixed.lut")
        write_palette(other / "Mixed.lut", Palette())                      # this program's, in the other folder
        files = palette_files(own, other, own)
        self.assertEqual([f.name for f in files], ["Mixed", "Other", "Same"])
        chosen = {f.name: (f.path.parent.name, f.file_format) for f in files}
        self.assertEqual(chosen["Same"], ("own", PROGRAM_FORMAT))
        self.assertEqual(chosen["Mixed"], ("wsxm", PROGRAM_FORMAT))       # this program's file wins
        self.assertEqual(chosen["Other"], ("wsxm", WSXM_FORMAT))

    @unittest.skipUnless(WSXM_FOLDER.exists(), "WSxM is not installed")
    def test_palettes_of_the_installed_wsxm(self):
        folders = sorted(WSXM_FOLDER.glob("*/lut"))
        self.assertTrue(folders)
        files = palette_files(folders[-1])
        self.assertGreater(len(files), 50)
        for entry in files:                                               # read only
            read_palette(entry.path).table()
        default = next(f for f in files if f.name == "Default")
        table = read_palette(default.path).table()
        self.assertEqual(tuple(table[0]), (0, 0, 0))                      # WSxM's default: black ... white
        self.assertGreater(int(table[255].min()), 240)
        by_name = {f.name: read_palette(f.path) for f in files if f.name in ("Default", "Nanox")}
        for name in ("Default", "Nanox"):                                 # the program's palettes: the same colours
            np.testing.assert_array_equal(colormaps._points_palette(name).table(), by_name[name].table())
            self.assertEqual(colormaps._points_palette(name).derivative, by_name[name].derivative)
        self.assertEqual(colormaps.DEFAULT_COLORMAP, "Default")


class RegistryTests(OwnFolderMixin, unittest.TestCase):
    def test_this_program_s_palette_wins(self):
        wsxm = read_palette(wsxm_lut(self.dir / "Same.lut"))
        mine = Palette(name="Same")
        write_palette(self.dir / "own" / "Same.lut", mine)
        self.assertEqual(colormaps.register_palette(wsxm), "Same")
        self.assertEqual(colormaps.register_palette(mine), "Same")
        self.assertEqual(colormaps.register_palette(wsxm), "Same")         # WSxM's does not replace it
        np.testing.assert_array_equal(colormaps.lookup_table("Same"), mine.table())
        self.assertEqual(colormaps.colormap_names().count("Same"), 1)

    def test_any_map_can_be_edited(self):
        for name in ("Default", "Nanox", "viridis"):
            palette = colormaps.palette_for(name)
            self.assertLessEqual(np.abs(palette.table().astype(int) - colormaps.lookup_table(name)).max(), 2)
            self.assertLess(max(len(p) for p in palette.points.values()), 60)

    def test_palettes_go_with_the_windows(self):
        edited = Palette(name="Mine (edited)")
        edited.points["red"] = [(0, 255), (255, 0)]
        name = colormaps.register_palette(edited)
        state = colormaps.colormap_state(name)
        self.assertIsNone(colormaps.colormap_state("viridis"))           # built-in maps: the name is enough
        colormaps._PALETTES.clear()                                       # e.g. a session opened later
        colormaps._TABLES.clear()
        self.assertEqual(colormaps.restore_colormap(name, state), name)
        np.testing.assert_array_equal(colormaps.lookup_table(name), edited.table())

    def test_colour_maps_come_from_the_palette_folder(self):
        self.assertEqual(colormaps.folder_names(), [])                    # an empty folder...
        self.assertEqual(colormaps.colormap_names(), ["Default"])          # ...the default map of the program only
        np.testing.assert_array_equal(colormaps.lookup_table("Default"), colormaps._points_palette("Default").table())
        np.testing.assert_array_equal(colormaps.lookup_table("anything"), colormaps.lookup_table("Default"))
        np.testing.assert_array_equal(colormaps.lookup_table("Julio"), colormaps.lookup_table("Default"))  # former name
        wsxm_lut(self.folder / "Test.lut")
        write_palette(self.folder / "Mine.lut", Palette())
        colormaps.use_palette_folder(self.folder)                          # (read again)
        self.assertEqual(colormaps.folder_names(), ["Mine", "Test"])
        edited = Palette(name="Test (edited)")
        colormaps.register_palette(edited)                                 # e.g. changed in Palette Settings
        other = self.dir / "other"
        other.mkdir()
        write_palette(other / "Elsewhere.lut", Palette())
        colormaps.use_palette_folder(other)                                # another folder: its maps only
        self.assertEqual(colormaps.folder_names(), ["Elsewhere"])
        self.assertIn("Test (edited)", colormaps.colormap_names())         # (not a file: kept)
        self.assertNotIn("Test", colormaps.colormap_names())
        self.assertEqual(palettes.palette_folder(), other)

    def test_merge(self):
        gray = colormaps.palette_for("Gray")
        merged = merge_palettes(gray, gray.inverted(), 128)
        table = merged.table().astype(int)
        self.assertLessEqual(table[0].max(), 1)
        self.assertGreaterEqual(table[128].min(), 254)
        self.assertLessEqual(table[255].max(), 1)


def ramp_image() -> np.ndarray:
    return np.tile(np.linspace(0.0, 1e-9, 40), (30, 1))


class DialogTests(OwnFolderMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        wsxm_lut(self.folder / "Test.lut")                                   # a WSxM palette in the palette folder
        write_palette(self.folder / "Gray.lut", colormaps.palette_for("Gray"))
        colormaps.use_palette_folder(self.folder)
        self.dialog = PaletteDialog(colormaps.palette_for("Gray"), ramp_image(), (0.0, 1e-9), ("Z", "m"),
                                    store=QtCore.QSettings())
        self.dialog.resize(900, 520)
        self.dialog.show()
        APP.processEvents()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        super().tearDown()

    def mouse(self, kind, point, button=QtCore.Qt.MouseButton.LeftButton):
        editor = self.dialog.editor
        buttons = button if kind != QtCore.QEvent.Type.MouseButtonRelease else QtCore.Qt.MouseButton.NoButton
        pressed = button if kind != QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.NoButton
        QtWidgets.QApplication.sendEvent(editor, QtGui.QMouseEvent(
            kind, point, editor.mapToGlobal(point.toPoint()).toPointF(), pressed, buttons,
            QtCore.Qt.KeyboardModifier.NoModifier))

    def drag(self, start, end):
        self.mouse(QtCore.QEvent.Type.MouseButtonPress, start)
        self.mouse(QtCore.QEvent.Type.MouseMove, end)
        self.mouse(QtCore.QEvent.Type.MouseButtonRelease, end)

    def test_curves_with_the_mouse_undo_redo(self):
        d = self.dialog
        d.radio_colour["green"].setChecked(True)
        editor = d.editor
        self.drag(editor.to_screen(255, 255), editor.to_screen(255, 0))      # the green end point down
        self.assertEqual(d.current.points["green"][-1][0], 255)
        self.assertLessEqual(d.current.points["green"][-1][1], 2)
        self.assertLessEqual(int(d.current.table()[255, 1]), 2)
        self.assertEqual(d.current.points["red"], [(0, 0), (255, 255)])      # only the selected colour
        self.assertTrue(d.modified())
        d.btn_undo.click()
        self.assertEqual(d.current.points["green"], [(0, 0), (255, 255)])
        d.btn_redo.click()
        self.assertLessEqual(d.current.points["green"][-1][1], 2)
        self.drag(editor.to_screen(128, 200), editor.to_screen(128, 200))    # a click: a new point
        self.assertEqual(len(d.current.points["green"]), 3)
        self.assertTrue(any(abs(x - 128) <= 1 and abs(v - 200) <= 2 for x, v in d.current.points["green"]))
        point = next(p for p in d.current.points["green"] if abs(p[0] - 128) <= 1)
        self.mouse(QtCore.QEvent.Type.MouseButtonPress, editor.to_screen(*point), QtCore.Qt.MouseButton.RightButton)
        self.assertEqual(len(d.current.points["green"]), 2)                  # right click: removed

    def test_controls(self):
        d = self.dialog
        d.spin_brightness.setValue(50)
        self.assertEqual(d.current.points["red"][0], (0, 50))
        d.spin_brightness.setValue(20)                                       # on the palette before the change
        self.assertEqual(d.current.points["red"][0], (0, 20))
        d.btn_invert.click()                                                 # an edit: the brightness stays in the palette
        self.assertEqual(d.spin_brightness.value(), 0)
        self.assertEqual(d.current.points["red"][0], (0, 255))
        d.check_smooth.setChecked(True)
        self.assertTrue(d.group_derivative.isEnabled() and d.current.smooth["red"])
        d.radio_zero.setChecked(True)
        self.assertEqual(d.current.derivative["red"], ZERO)
        d.check_active.setChecked(True)
        d.spin_index.setValue(10)
        d.btn_particular.set_colour((0, 0, 255))
        d.btn_particular.colour_changed.emit((0, 0, 255))
        self.assertEqual(tuple(d.current.table()[10]), (0, 0, 255))
        d.radio_discrete.setChecked(True)
        self.assertTrue(d.current.discrete)
        self.assertEqual(d.bar.texts(), ("1 nm", "0 nm"))                    # the map's range, in its unit

    def test_fields_with_small_arrows_outside(self):
        d = self.dialog
        for spin, field, widest in ((d.spin_brightness, d.field_brightness, "-255"),
                                    (d.spin_contrast, d.field_contrast, "10.00"), (d.spin_index, d.field_index, "255")):
            self.assertEqual(spin.buttonSymbols(), QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)  # not inside
            self.assertGreater(spin.width(), spin.fontMetrics().horizontalAdvance(widest))  # the value never hidden
            arrows = field.arrows
            self.assertLessEqual(arrows.width(), 14)                         # small...
            self.assertGreaterEqual(arrows.geometry().left(), spin.geometry().right())  # ...beside the field
        arrows = d.field_brightness.arrows
        for y, expected in ((2, 1), (arrows.height() - 2, 0)):               # up, then down: one step each
            point = QtCore.QPointF(arrows.width() / 2, y)
            for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
                QtWidgets.QApplication.sendEvent(arrows, QtGui.QMouseEvent(
                    kind, point, arrows.mapToGlobal(point.toPoint()).toPointF(), QtCore.Qt.MouseButton.LeftButton,
                    QtCore.Qt.MouseButton.LeftButton if kind == QtCore.QEvent.Type.MouseButtonPress
                    else QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier))
            self.assertEqual(d.spin_brightness.value(), expected)
        self.assertEqual(d.current.points["red"][0], (0, 0))                # the palette followed
        d.field_contrast.arrows.step(1)
        self.assertAlmostEqual(d.spin_contrast.value(), 1.05)
        self.assertIs(QtWidgets.QApplication.focusWidget(), d.list_palettes)  # the arrow keys: the palettes

    def test_copy_to_clipboard_as_vector_graphics(self):
        """The colour bar: one rectangle with a gradient of the palette's colours (the user: 256 rectangles
        were too many objects), not a picture; the SVG or the metafile is pasted."""
        d = self.dialog
        d.list_palettes.setCurrentRow(d.palette_names().index("Test.lut"))  # a WSxM palette, 3 points a colour
        copied = captured_copy(d.copy_scale)
        svg = copied["svg"].decode("utf-8")
        self.assertNotIn("<image", svg)                                      # no picture inside: shapes
        self.assertIn(">1 nm<", svg.replace(" </text>", "</text>"))         # the values: text to edit
        self.assertEqual(svg.count("<linearGradient"), 1)                    # the colours: one gradient...
        self.assertLess(svg.count("<stop"), 20)                              # ...of a few stops
        self.assertEqual(svg.count("<rect"), 2)                              # the bar, its frame
        if sys.platform == "darwin":  # (the Mac's clipboard: a PDF, pasted as vector graphics)
            self.assertEqual(copied["format"], "PDF")
            self.assertTrue(copied["pdf"].startswith(b"%PDF"))
        if sys.platform == "win32":
            self.assertEqual(copied["format"], "Enhanced Metafile")
            records = emf_records(copied["emf"])
            self.assertNotIn(EMR_STRETCHDIBITS, records)                     # no bitmap
            self.assertIn(EMR_EXTTEXTOUTW, records)                          # text
            self.assertEqual(records.count(EMR_GRADIENTFILL), 1)             # the bar: one gradient fill
            self.assertNotIn(EMR_FILLPATH, records)                          # no rectangle per colour

    def test_gradient_stops(self):
        default = colormaps.lookup_table("Default")
        stops = gradient_stops(default)
        self.assertLess(len(stops), 20)                                      # piecewise linear: its points
        positions = np.array([p for p, _ in stops])
        colours = np.array([c for _, c in stops], dtype=float)
        centres = (np.arange(256) + 0.5) / 256
        redrawn = np.stack([np.interp(centres, positions, colours[:, k]) for k in range(3)], axis=1)
        self.assertLessEqual(np.abs(redrawn - default).max(), 1.5)          # the same colours
        discrete = colormaps.palette_for("Default")
        discrete.discrete = True
        table = discrete.table()
        stops = gradient_stops(table)
        edge = next(k for k in range(255) if not np.array_equal(table[k], table[k + 1]))
        at_edge = [c for p, c in stops if abs(p - (edge + 1) / 256) < 1e-9]
        self.assertEqual(at_edge, [tuple(table[edge]), tuple(table[edge + 1])])  # a sharp edge: two stops

    def test_arrow_keys_go_through_the_palettes(self):
        d = self.dialog
        self.assertEqual(d.list_palettes.currentItem().text(), "Gray.lut")   # the map's palette, at once
        self.assertFalse(d.btn_undo.isEnabled())                             # (nothing loaded again)
        d.list_palettes.setFocus()
        QtTest.QTest.keyClick(d.list_palettes, QtCore.Qt.Key.Key_Down)       # no click: shown at once
        self.assertEqual(d.current.name, "Test")
        np.testing.assert_array_equal(d.current.table(), read_palette(self.folder / "Test.lut").table())
        self.assertEqual(tuple(d.bar.table[0]), tuple(d.current.table()[0]))  # the colour bar follows
        QtTest.QTest.keyClick(d.list_palettes, QtCore.Qt.Key.Key_Up)
        self.assertEqual(d.current.name, "Gray")
        d.btn_undo.click()                                                   # each one can be undone
        self.assertEqual(d.current.name, "Test")

    def test_palettes_listed_loaded_and_saved(self):
        d = self.dialog
        self.assertEqual(Path(d.edit_folder.text()), self.folder)            # the palette folder of the program
        self.assertEqual(d.palette_names(), ["Gray.lut", "Test.lut"])        # its palettes only
        item = d.list_palettes.findItems("Test.lut", QtCore.Qt.MatchFlag.MatchExactly)[0]
        self.assertIn("classic palette", item.toolTip())
        d._load_item(item)
        self.assertEqual(d.current.name, "Test")
        self.assertFalse(d.modified())
        self.assertEqual(d.chosen_colormap(), "Test")                        # chosen as it is
        d.btn_invert.click()
        self.assertEqual(d.chosen_colormap(), "Test (edited)")               # changed: not the file's palette
        path = d.save_to(self.folder / "Mine.lut")                           # saved in the palette folder
        self.assertEqual(file_format(path), PROGRAM_FORMAT)
        self.assertEqual(d.palette_names(), ["Gray.lut", "Mine.lut", "Test.lut"])
        self.assertIn("this program's palette", d.list_palettes.findItems("Mine.lut", QtCore.Qt.MatchFlag.MatchExactly)[0].toolTip())
        self.assertIn("Mine", colormaps.colormap_names())
        self.assertEqual(d.chosen_colormap(), "Mine")
        self.assertEqual(colormaps.lookup_table("Mine")[0, 0], 255)          # the inverted (saved) one

    def test_selected_folder_is_the_program_s_palette_folder(self):
        d = self.dialog
        other = self.dir / "other"
        other.mkdir()
        write_palette(other / "Elsewhere.lut", Palette())
        d.set_folder(str(other))                                             # "...": another folder
        self.assertEqual(d.palette_names(), ["Gray", "Elsewhere.lut"])       # its palettes, and the map's first
        self.assertEqual(d.list_palettes.currentItem().text(), "Gray")
        self.assertEqual(palettes.palette_folder(), other)                   # for the whole program...
        self.assertEqual(representation.current().palette_folder, str(other))  # ...Settings too
        self.assertEqual(colormaps.folder_names(), ["Elsewhere"])
        stored = RepresentationSettings.load(QtCore.QSettings())             # and saved
        self.assertEqual(stored.palette_folder, str(other))
        RepresentationSettings().save(QtCore.QSettings())                    # (the next tests: the defaults)

    def test_opens_on_the_map_s_palette_without_a_file(self):
        """A palette of no file (edited and not saved, brought by a session): an entry of its own, first and
        current — not the first file loaded in its place when the list takes the focus."""
        edited = colormaps.palette_for("Test").inverted()
        edited.name, edited.path = "Test (edited)", None
        name = colormaps.register_palette(edited)
        d = PaletteDialog(colormaps.palette_for(name), ramp_image(), (0.0, 1e-9), ("Z", "m"))
        try:
            d.show()
            APP.processEvents()
            d.list_palettes.setFocus()
            APP.processEvents()
            item = d.list_palettes.currentItem()
            self.assertEqual(item.text(), "Test (edited)")
            self.assertTrue(item.font().italic())
            self.assertEqual(d.palette_names(), ["Test (edited)", "Gray.lut", "Test.lut"])
            self.assertTrue(d.current.same_colours(edited))                  # the map's colours, not Gray's
            self.assertEqual(d.chosen_colormap(), "Test (edited)")
            QtTest.QTest.keyClick(d.list_palettes, QtCore.Qt.Key.Key_Down)   # another palette...
            self.assertEqual(d.current.name, "Gray")
            QtTest.QTest.keyClick(d.list_palettes, QtCore.Qt.Key.Key_Up)     # ...and back to the map's
            self.assertTrue(d.current.same_colours(edited))
            self.assertEqual(d.chosen_colormap(), "Test (edited)")
        finally:
            d.close()
            d.deleteLater()

    def test_focus_does_not_load_the_first_palette(self):
        d = self.dialog
        d.list_palettes.blockSignals(True)
        d.list_palettes.setCurrentItem(None)                                 # (no palette chosen in the list)
        d.list_palettes.blockSignals(False)
        d.btn_ok.setFocus()
        APP.processEvents()
        d.list_palettes.setFocus(QtCore.Qt.FocusReason.TabFocusReason)
        APP.processEvents()
        self.assertEqual(d.current.name, "Gray")                             # not changed by the focus
        self.assertFalse(d.btn_undo.isEnabled())

    def test_merged_palette(self):
        d = self.dialog
        merge = MergePaletteDialog(d.palette_names(), d.load_palette, parent=d)
        merge.combo_first.setCurrentText("Gray.lut")
        merge.combo_second.setCurrentText("Test.lut")
        merge.spin_at.setValue(100)
        palette = merge.merged()
        self.assertEqual(palette.name, "Gray + Test")
        table = palette.table().astype(int)
        self.assertLessEqual(table[0].max(), 1)                              # Gray from black...
        self.assertGreaterEqual(table[100].min(), 250)                       # ...to white at entry 100
        self.assertGreater(table[101, 2], 200)                               # then Test: blue first
        merge.deleteLater()


class MainWindowTests(OwnFolderMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()

    def test_palette_setting_button(self):
        main = self.main
        dataset = ImageData(name="ramp", source_path=Path("ramp"), source_format="test", x_size=5e-9, y_size=4e-9,
                            channels=[Channel(name="Z", unit="m", data=ramp_image())])
        window = main.add_data_window(dataset).widget()
        APP.processEvents()
        self.assertTrue(main.act_palette.isEnabled())
        self.assertIn(main.act_palette, main.image_toolbar.actions())
        before = window.colormap_name
        labels = [label.text() for label in window.findChildren(QtWidgets.QLabel)]
        self.assertNotIn("Colours:", labels)                                 # Palette setting: the only way
        self.assertFalse(any(box.findText(before) >= 0 for box in window.findChildren(QtWidgets.QComboBox)))
        original = main_module.PaletteDialog.exec
        main_module.PaletteDialog.exec = lambda d: (d.btn_invert.click(), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            self.assertTrue(main.palette_settings_dialog())
        finally:
            main_module.PaletteDialog.exec = original
        name = f"{before} (edited)"
        self.assertEqual(window.colormap_name, name)                        # the window shows it
        self.assertEqual(window.plot._colormap, name)
        expected = colormaps.palette_for(before).inverted().table()           # the window's palette, inverted
        np.testing.assert_array_equal(colormaps.lookup_table(name), expected)
        np.testing.assert_array_equal(window.plot.map_image(min_size=40).pixelColor(0, 0).getRgb()[:3],
                                      expected[0])                           # the lowest value: the old top colour
        state = window.view_state()                                          # copy / session: the palette goes along
        colormaps._PALETTES.clear()
        colormaps._TABLES.clear()
        other = ImageWindow(dataset)
        other.apply_view_state(state)
        self.assertEqual(other.colormap_name, name)
        np.testing.assert_array_equal(colormaps.lookup_table(name), expected)
        other.deleteLater()


if __name__ == "__main__":
    unittest.main()
