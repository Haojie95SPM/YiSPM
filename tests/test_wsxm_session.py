# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of WSxM sessions (``Name.wsxm`` + ``Name_files``) opened in this program."""

from __future__ import annotations

import os
import shutil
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

from yispm.core.data import GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import colormaps  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.colormaps import lookup_table  # noqa: E402
from yispm.gui.image_browser import guess_format  # noqa: E402
from yispm.gui.palettes import Palette, palette_from_sections  # noqa: E402
from yispm.gui.thumbnails import render_thumbnail  # noqa: E402
from yispm.gui.wsxm_session import image_window, load_wsxm_session  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.io.wsxm.session import is_wsxm_session, read_session, unescape  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "WSxM session files" / "Raw Data.wsxm"

PALETTE = """[Blue Info]
    Control Point 0: (0 , 255)
    Control Point 1: (255 , 0)
    Number of Control Points: 2
[Green Info]
    Control Point 0: (0 , 255)
    Control Point 1: (128 , 0)
    Control Point 2: (255 , 0)
    Control Point 3: (255 , 200)
    Number of Control Points: 3
[Palette Generation Settings]
    Smooth Red: No
[Red Info]
    Control Point 0: (0 , 0)
    Control Point 1: (255 , 0)
    Number of Control Points: 2
"""
SCALE_BAR = """[Graphic Layers]
    Layer 0: Name: Base Image; Active: Yes;
    Layer 1: Name: Scalebar; Active: Yes;
[Scale Bar Settings]
    Color: rgb(255, 0, 0)
    Default Color: No
    Position: (0.3, 0.8)
    Size X: 0.25
"""
VIEW_3D = """[3D Representation Params]
    Display type: 1
    Perspective projection: Yes
    Rotation angle: 40
    Tilt angle: 60
    Background color: rgb(10, 20, 30)
[Miscellaneous]
    Document title: scan.sxm (40nm x 30nm) :plane :smooth
    View type: 3d
"""


def index(views: list[tuple[str, str, str]], directory: str = "Session_files\\\\", extra: str = "") -> str:
    """A session index: views = [(section, name, placement), ...] numbered in order."""
    sections: dict[str, list[str]] = {}
    for number, (section, name, placement) in enumerate(views):
        sections.setdefault(section, []).append(f"    View {number} name: {name}\r\n"
                                                f"    View {number} placement: {placement}\r\n")
    text = f"[General]\r\n\r\n    Comments: two\\nlines\r\n    Directory for files: {directory}\r\n    Version: 1.0\r\n\r\n"
    for section, lines in sections.items():
        text += f"[{section}]\r\n\r\n" + "".join(lines) + "\r\n"
    return text + extra


NORMAL = "44, 0, 1, -1, -1, -1, -1, 10, 20, 410, 380"
MAXIMIZED = "44, 2, 3, -1, -1, -1, -1, 30, 40, 330, 300"


class SyntheticSessionTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.files = self.dir / "Session_files"
        self.files.mkdir()
        sf.write_wsxm_image(self.files / "scan.stp", extra=PALETTE + SCALE_BAR, processes="plane, smooth")
        sf.write_wsxm_image(self.files / "Scan1.STP", extra=VIEW_3D)
        sf.write_wsxm_curve(self.files / "curve.cur")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def write(self, text: str, name: str = "Session.wsxm") -> Path:
        path = self.dir / name
        path.write_bytes(text.encode("cp1252"))
        return path

    def test_index(self):
        path = self.write(index([("Images", "scan.stp", NORMAL), ("Images", "scan1.stp", MAXIMIZED),
                                 ("Spectroscopy", "curve.cur", NORMAL), ("Images", "gone.stp", NORMAL)]))
        self.assertTrue(is_wsxm_session(path))
        self.assertFalse(is_wsxm_session(self.files / "scan.stp"))
        session = read_session(path)
        self.assertEqual(session.folder, self.files)                      # "Session_files\\" (doubled "\")
        self.assertEqual(session.comments, "two\nlines")
        self.assertEqual([(v.number, v.section, v.name) for v in session.views],
                         [(0, "Images", "scan.stp"), (1, "Images", "scan1.stp"), (2, "Spectroscopy", "curve.cur"),
                          (3, "Images", "gone.stp")])
        # whatever the case of the letters — the file itself (Windows and macOS find it by the name as written,
        # their file names not telling capitals apart; Linux by searching the folder)
        self.assertTrue(session.views[1].path.samefile(self.files / "Scan1.STP"))
        self.assertEqual(session.missing, ["gone.stp"])
        self.assertEqual(session.views[0].placement.geometry, (10, 20, 400, 360))
        self.assertTrue(session.views[1].placement.maximized)
        self.assertEqual(unescape("a\\\\b\\nc"), "a\\b\nc")

    def test_renamed_session_file(self):
        """The index renamed (or "Directory for files" pointing elsewhere): its Name_files folder is used."""
        path = self.write(index([("Images", "scan.stp", NORMAL)], directory="Old name_files\\\\"), "Session.wsxm")
        self.assertEqual(read_session(path).folder, self.files)

    def test_windows(self):
        path = self.write(index([("Images", "scan.stp", NORMAL), ("Images", "scan1.stp", MAXIMIZED),
                                 ("Spectroscopy", "curve.cur", NORMAL), ("Images", "gone.stp", NORMAL)]))
        session, errors = load_wsxm_session(path)
        self.assertEqual(len(errors), 1)
        self.assertIn("Couldn't find the following files", errors[0])
        self.assertIn("gone.stp", errors[0])
        image, image3d, curve = session.windows
        self.assertIsInstance(image.dataset, ImageData)
        self.assertIsInstance(curve.dataset, SpectrumData)                 # every kind of document
        self.assertEqual(image.geometry, (10, 20, 400, 360))
        self.assertTrue(image3d.maximized)
        # the image's palette, as its header describes it
        expected = palette_from_sections(Palette(), load_file(self.files / "scan.stp")[0].metadata).table()
        np.testing.assert_array_equal(lookup_table(image.state["colormap"]), expected)
        self.assertEqual(int(lookup_table(image.state["colormap"])[255, 1]), 255)  # the 4th green point: not counted
        bar = image.state["map"]["scale_bar"]
        self.assertTrue(bar["show"])
        self.assertAlmostEqual(bar["percent"], 25.0)
        self.assertAlmostEqual(bar["x"], 0.3 - 0.125)                     # WSxM: the centre, ours: the left end
        self.assertAlmostEqual(bar["y"], 0.2)                             # WSxM: from the top, ours: from the bottom
        self.assertEqual(tuple(bar["colour"]), (255, 0, 0))
        self.assertFalse(bar["default_colour"])
        self.assertEqual(image.dataset.channels[0].meta["Processing"], "plane → smooth")
        # the 3D view and the title
        self.assertEqual(image3d.state["view_mode"], "3d")
        self.assertEqual(image3d.state["surface3d"]["projection"], "perspective")
        self.assertEqual((image3d.state["surface3d"]["rotation"], image3d.state["surface3d"]["tilt"]), (40.0, 60.0))
        self.assertEqual(tuple(image3d.state["surface3d"]["background"]), (10, 20, 30))
        self.assertEqual(image3d.dataset.name, "scan.sxm :plane :smooth")   # the frame size: written by us
        self.assertNotIn("colormap", image3d.state)                       # no palette saved: the default one

    def test_same_palette_as_the_program(self):
        """A palette with the colours of one of the program's (here Gray): that one, no new palette."""
        gray = ("[Blue Info]\n    Control Point 0: (0 , 255)\n    Control Point 1: (255 , 0)\n"
                "[Green Info]\n    Control Point 0: (0 , 255)\n    Control Point 1: (255 , 0)\n"
                "[Red Info]\n    Control Point 0: (0 , 255)\n    Control Point 1: (255 , 0)\n")
        path = sf.write_wsxm_image(self.files / "gray.stp", extra=gray)
        _dataset, state = image_window(load_file(path)[0])
        self.assertEqual(state["colormap"], "Gray")


CURVES = """WSxM file copyright UAM\r
Generic curve file\r
Image header size: 0\r
\r
[Curve Settings]\r
    Background color: rgb(250, 250, 250)\r
    Bottom scale, Show zero marker: No\r
    Document title: curves.dat (LI Demod 1 X) :converted\r
    Left scale, Scale type: Logarithmic\r
    Left scale, Values presicion: 2\r
    Line 0, Line color: rgb(255, 0, 0)\r
    Line 0, Pen width: 2\r
    Line 1, Line color: rgb(0, 255, 0)\r
    Line 1, Show line: No\r
    Line 2, Line color: rgb(0, 0, 255)\r
    Line 2, Pen style: 1\r
\r
[General Info]\r
    Curve processes: converted, Smooth\r
    Number of lines: 3\r
    Number of points: 3\r
    X axis text: Bias[#x]\r
    X axis unit: mV\r
    Y axis text: LI Demod 1 X[#y]\r
    Y axis unit: pA\r
\r
[Names of lines]\r
    Name of line0: first\r
    Name of line1: second\r
    Name of line2: third\r
\r
[Header end]\r
-1 1 -1 2 -1 3\r
0 4 0 5 0 6\r
1 7 1 8 1 9\r
"""


class SpectroscopyImagingTests(unittest.TestCase):
    """WSxM's .gsi files (grid and line spectroscopy), e.g. Nanonis grids saved in a WSxM session."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_grid(self):
        path, topo, spectra = sf.write_wsxm_gsi(self.dir / "grid.gsi")
        grid = load_file(path)[0]
        self.assertEqual(grid.shape, (2, 3, 4))
        np.testing.assert_allclose(grid.channels[0].data, spectra, atol=1e-25)    # as displayed (180° turned back)
        self.assertEqual((grid.channels[0].name, grid.channels[0].unit), ("LI Demod 1 X", "A"))  # stored in pA
        self.assertEqual((grid.sweep.name, grid.sweep.unit), ("Bias", "V"))
        np.testing.assert_allclose(grid.sweep.values, [0.004, 0.003, 0.002, 0.001])  # "Image 000: 4 mV"...
        np.testing.assert_allclose(grid.topography.channels[0].data, topo, atol=1e-25)
        self.assertEqual(grid.parameters[0].name, "Z")
        self.assertAlmostEqual(grid.x_size, 3e-9)
        self.assertEqual(guess_format("grid.gsi"), "Spectroscopy imaging")

    def test_line(self):
        # X / Y Amplitude (3 nm, 2 nm) are a line's extents along X and Y when they give its angle: 33.7°
        path, _topo, spectra = sf.write_wsxm_gsi(self.dir / "line.gsi", rows=1, cols=6, angle=-34)
        line = load_file(path)[0]
        self.assertTrue(line.is_line)
        np.testing.assert_allclose(line.channels[0].data, spectra, atol=1e-25)
        np.testing.assert_allclose(line.positions[0, -1] - line.positions[0, 0], (3e-9, 2e-9))  # first to last point
        np.testing.assert_allclose(line.positions[0].mean(axis=0), (1e-9, 0.0), atol=1e-20)     # about X / Y Offset
        self.assertAlmostEqual(line.angle, 34.0)                                   # WSxM's angle is clockwise
        # Else: X Amplitude long along the angle, one point every length / points (WSxM's distance axis)
        path, _topo, _spectra = sf.write_wsxm_gsi(self.dir / "line30.gsi", rows=1, cols=6, angle=30)
        line = load_file(path)[0]
        steps = np.hypot(*np.diff(line.positions[0], axis=0).T)
        np.testing.assert_allclose(steps, 3e-9 / 6)
        direction = np.diff(line.positions[0], axis=0)[0]
        self.assertAlmostEqual(np.degrees(np.arctan2(direction[1], direction[0])), -30.0)  # clockwise

    def test_curve_names_and_window(self):
        from yispm.gui.wsxm_session import curve_window
        path = self.dir / "curves.cur"
        path.write_bytes(CURVES.encode("latin-1"))
        curves = load_file(path)[0]
        self.assertEqual([c.name for c in curves.channels], ["first", "second", "third"])  # [Names of lines]
        dataset, state = curve_window(curves)
        self.assertEqual(dataset.name, "curves.dat (LI Demod 1 X) :converted")
        self.assertEqual(dataset.info["Processed before"], "converted → Smooth")
        self.assertEqual(state["shown"], [True, False, True])                      # "Line 1, Show line: No"
        style = state["curve_styles"]["0"]
        self.assertEqual(tuple(style["lines"]["0"]["colour"]), (255, 0, 0))
        self.assertEqual(style["lines"]["0"]["width"], 2.0)
        self.assertEqual(tuple(style["lines"]["1"]["colour"]), (0, 0, 255))       # the 2nd curve drawn is Line 2
        self.assertEqual(style["lines"]["1"]["style"], "dash")
        self.assertEqual(tuple(style["background"]), (250, 250, 250))
        self.assertFalse(style["zero_markers"]["x"])
        self.assertTrue(style["scale"]["y"]["log"])
        self.assertEqual(style["axes"]["left"]["precision"], 2)


SETS = REAL.parent


@unittest.skipUnless((SETS / "Set 1").exists() and (SETS / "Set 2").exists(), "WSxM session sets not available")
class RealSetsTests(unittest.TestCase):
    """The two sessions of curves and spectroscopy grids / lines (Set 1, Set 2)."""

    def test_grid_matches_the_curves_wsxm_extracted(self):
        files = SETS / "Set 2" / "Raw Data_files"
        grid = load_file(files / "GS_FeSe_240802_340mK_003.gsi")[0]
        curves = load_file(files / "Curve from GS_FeSe_240802_340mK_003.cur")[0]
        rows, cols, points = grid.shape
        self.assertEqual((rows, cols, points, len(curves.channels)), (7, 7, 300, 49))
        np.testing.assert_allclose(grid.sweep.values, curves.x.values)
        for k, curve in enumerate(curves.channels):                               # WSxM's curve k: stored pixel k,
            r, c = divmod(k, cols)                                                # i.e. turned by 180° on screen
            np.testing.assert_allclose(grid.channels[0].data[rows - 1 - r, cols - 1 - c], curve.data, rtol=1e-12)

    def test_line_matches_wsxm_profile_and_3d_modes_image(self):
        files = SETS / "Set 1" / "Raw Data_files"
        line = load_file(files / "LS_FeSeTe_BLG_SiC(0001)_240515a_001.gsi")[0]
        profile = load_file(files / "Curves from profile LS_FeSeTe_BLG_SiC(0001)_240515a_001.cur")[0]
        self.assertTrue(line.is_line)
        for k, curve in enumerate(profile.channels):                              # the profile, left to right
            np.testing.assert_allclose(line.channels[0].data[0, k], curve.data, rtol=1e-12)
        modes = load_file(files / "3dModes from LS_FeSeTe_BLG_SiC(0001)_240515a_001.3ds_2 (18.2nm x 19.stp")[0]
        x, y = modes.axes                                                         # distance × bias, not 80 mm
        self.assertEqual((x.name, x.unit, y.name, y.unit), ("Distance", "m", "Bias", "V"))
        np.testing.assert_allclose([y.values[0], y.values[-1]], [-0.04, 0.04])
        distances = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(line.positions[0], axis=0).T))])
        # The line itself: its extents along X and Y, 18.17 nm × 19.01 nm (WSxM's own distance axis, 17.87 nm =
        # X Amplitude × 59/60, takes only the first)
        self.assertAlmostEqual(distances[-1], np.hypot(line.x_size, line.y_size), delta=1e-12)
        self.assertAlmostEqual(x.values[-1], line.x_size * 59 / 60, delta=1e-11)

    def test_sessions(self):
        session, errors = load_wsxm_session(SETS / "Set 1" / "Raw Data.wsxm")
        self.assertEqual((len(session.windows), errors), (11, []))
        kinds = [type(w.dataset).__name__ for w in session.windows]
        self.assertEqual(kinds.count("GridData"), 1)
        self.assertEqual(kinds.count("SpectrumData"), 8)
        profile = next(w for w in session.windows if "Curves from profile" in w.dataset.name)
        self.assertEqual(sum(profile.state["shown"]), 60)                         # all its curves
        session, errors = load_wsxm_session(SETS / "Set 2" / "Raw Data.wsxm")
        self.assertEqual((len(session.windows), errors), (25, []))
        self.assertEqual(sum(w.minimized for w in session.windows), 10)           # "Line 39 ..." minimized
        grids = [w for w in session.windows if isinstance(w.dataset, GridData)]
        self.assertEqual(len(grids), 3)
        self.assertEqual(grids[0].state["colormap"], "Default")                   # the default palette's colours
        merged = next(w for w in session.windows if w.dataset.name == "Merged Curves")
        self.assertEqual(sum(merged.state["shown"]), 47)
        self.assertTrue(merged.dataset.channels[0].name.startswith("Line 0 from Line 4 from Curve from GS"))


@unittest.skipUnless(REAL.exists(), "real WSxM session not available")
class RealSessionTests(unittest.TestCase):
    def test_index(self):
        session = read_session(REAL)
        self.assertEqual(len(session.views), 15)
        self.assertEqual([v.number for v in session.views], list(range(15)))  # (keys sorted as text in the file)
        self.assertEqual(session.missing, [])
        self.assertEqual(session.folder.name, "Raw Data_files")
        self.assertEqual(session.views[0].name, "FeSeTe_BLG_SiC(0001)_240515a_4 Image Z (m).2K_0071.stp")
        self.assertEqual(session.views[0].placement.geometry, (280, 18, 630, 653))
        self.assertEqual(session.preview[:2], b"\xff\xd8")                   # a JPEG picture of WSxM's screen
        self.assertEqual(session.sections["Representation Settings"]["Interpolate method"], "Linear")

    def test_windows(self):
        session, errors = load_wsxm_session(REAL)
        self.assertEqual(errors, [])
        self.assertEqual(len(session.windows), 15)
        names = {w.state["colormap"] for w in session.windows}
        self.assertEqual(len(names), 1)                                      # one palette, WSxM's, for all
        table = lookup_table(names.pop()).astype(int)                        # black, blue, orange, white:
        self.assertEqual(tuple(table[0]), (0, 0, 0))                         # as WSxM's picture of the session
        self.assertGreater(table[64, 2], table[64, 0] + 40)                  # blue
        self.assertGreater(table[192, 0], table[192, 2] + 100)               # orange
        self.assertEqual(tuple(table[255]), (255, 255, 255))
        by_title = {w.dataset.name: w for w in session.windows}
        zoomed = by_title["FeSe2_BLG_SiC(0001)_240422b_0038 Image Z (m).sxm :converted :plane :smooth :zoom"]
        self.assertFalse(zoomed.state["map"]["scale_bar"]["show"])           # "Scalebar; Active: No"
        shown = [w for w in session.windows if "2K_0060" in w.dataset.name][0]
        self.assertTrue(shown.state["map"]["scale_bar"]["show"])             # as in WSxM's picture
        self.assertEqual(zoomed.dataset.channels[0].meta["Processing"], "converted → plane → smooth → zoom")

    def test_browser(self):
        self.assertEqual(guess_format(REAL.name), "Session (.wsxm)")
        thumb = render_thumbnail(REAL, {}, lookup_table("Default"))
        self.assertFalse(thumb.image.isNull())
        self.assertEqual(thumb.text, "Session (.wsxm): 15 windows")


class PaletteNamesTests(unittest.TestCase):
    """The palettes of a session's images: a palette of the program with the same colours, else a new one."""

    def test_names(self):
        from yispm.gui.palettes import read_palette
        from yispm.gui.representation import DEFAULT_FOLDER
        from yispm.gui.wsxm_session import _PaletteNames

        colormaps.use_palette_folder(None)
        names = _PaletteNames("Raw Data")
        self.assertEqual(names.name_for(read_palette(DEFAULT_FOLDER / "Sky.lut")), "Sky")  # one of the folder's
        odd = [(0.0, (3, 140, 7)), (0.4, (250, 3, 200)), (1.0, (9, 9, 251))]
        first = names.name_for(Palette.from_stops("odd", odd))
        self.assertEqual(first, "Raw Data palette 1")                                     # colours of its own
        self.assertEqual(names.name_for(Palette.from_stops("same", odd)), first)          # once per set of colours
        np.testing.assert_array_equal(lookup_table(first), Palette.from_stops("odd", odd).table())
        other = names.name_for(Palette.from_stops("other", [(0.0, (255, 0, 0)), (1.0, (0, 1, 2))]))
        self.assertEqual(other, "Raw Data palette 2")


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1400, 900)
        self.main.show()
        APP.processEvents()
        self.messages = []
        self._warning = QtWidgets.QMessageBox.warning
        QtWidgets.QMessageBox.warning = lambda *args, **kwargs: self.messages.append(args[2])

    def tearDown(self):
        QtWidgets.QMessageBox.warning = self._warning
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    @unittest.skipUnless(REAL.exists(), "real WSxM session not available")
    def test_open_the_real_session(self):
        main = self.main
        main.open_paths([REAL])                                              # File ▸ Open, the browser's Load
        APP.processEvents()
        windows = main.data_windows()
        self.assertEqual(len(windows), 15)
        self.assertEqual(self.messages, [])
        area = main.mdi.viewport().rect()
        for window in windows:                                               # fitted into the workspace
            self.assertTrue(area.contains(window.geometry()), window.windowTitle())
        widget = windows[0].widget()
        self.assertEqual(widget.colormap_name, "Sky")                        # a palette of the palette folder
        self.assertIn("Processed before:", widget.processing_label.text())
        self.assertIn("converted → plane → local plane", widget.processing_label.text())
        self.assertNotIn("WSxM", widget.processing_label.text())
        state = widget.view_state()                                          # File ▸ Session ▸ Save keeps it all
        self.assertIsNotNone(state["palette"])
        table = lookup_table(widget.colormap_name)
        folder = Path(tempfile.mkdtemp())
        try:
            saved = main.save_session_to(folder / "Migrated.yisession")    # saved as this program's session...
            colormaps._PALETTES.pop(widget.colormap_name, None)              # (e.g. opened another day)
            colormaps._TABLES.pop(widget.colormap_name, None)
            self.assertEqual(main.load_session_from(saved, close_open=True), 15)  # ...and opened again
            again = main.data_windows()[0].widget()
            np.testing.assert_array_equal(lookup_table(again.colormap_name), table)
            self.assertIn("converted → plane → local plane", again.processing_label.text())
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @unittest.skipUnless((SETS / "Set 2").exists(), "WSxM session sets not available")
    def test_open_a_session_of_grids_and_curves(self):
        main = self.main
        self.assertEqual(main.load_session_from(SETS / "Set 2" / "Raw Data.wsxm", close_open=True), 25)
        APP.processEvents()
        windows = main.data_windows()
        self.assertEqual(self.messages, [])
        self.assertEqual(sum(w.isMinimized() for w in windows), 10)
        grid = next(w.widget() for w in windows if w.widget().dataset.name == "GS_FeSe_240802_340mK_002.gsi")
        self.assertEqual(grid.colormap_name, "Default")
        curves = next(w.widget() for w in windows if w.widget().dataset.name.startswith("Curve from GS_FeSe_240802_340mK_003"))
        self.assertEqual(len(curves.shown_channels()), 49)                        # all the curves WSxM showed

    def test_missing_files_are_reported(self):
        folder = Path(tempfile.mkdtemp())
        try:
            (folder / "S_files").mkdir()
            sf.write_wsxm_image(folder / "S_files" / "scan.stp", extra=PALETTE)
            path = folder / "S.wsxm"
            path.write_bytes(index([("Images", "scan.stp", NORMAL), ("Images", "lost.stp", NORMAL)],
                                   directory="S_files\\\\").encode("cp1252"))
            self.assertEqual(self.main.load_session_from(path, close_open=True), 1)
            self.assertEqual(len(self.messages), 1)
            self.assertIn("lost.stp", self.messages[0])
            window = self.main.data_windows()[0]
            self.assertEqual(window.geometry().getRect(), (10, 20, 400, 360))  # WSxM's place (it fits)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
