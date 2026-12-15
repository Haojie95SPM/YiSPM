# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the preview sizes (tool bar) and of Edit ▸ Copy... (no window is shown)."""

from __future__ import annotations

import os
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import clipboard  # noqa: E402
from yispm.gui.colormaps import lookup_table  # noqa: E402
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.gui.image_browser import ImageBrowser  # noqa: E402
from yispm.gui.preview import TILE_PADDING  # noqa: E402
from yispm.gui.thumbnails import PREVIEW_SIZES, render_thumbnail  # noqa: E402
from yispm.core.units import format_quantity, parse_unit  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402
from .test_biff import workbook_table  # noqa: E402


EMR_STRETCHDIBITS, EMR_EXTTEXTOUTW, EMR_STROKEPATH = 81, 84, 64
REAL = Path(__file__).resolve().parents[1] / "Real file examples"


def tearDownModule():
    # As the program does when it quits: no on-demand (Python) clipboard content
    # may be left for Qt to read while the interpreter shuts down.
    clipboard.release_clipboard()


def emf_records(data: bytes) -> list[int]:
    """Record types of an EMF."""
    types, offset = [], 0
    while offset + 8 <= len(data):
        kind, size = struct.unpack_from("<II", data, offset)
        types.append(kind)
        offset += max(size, 8)
    return types


def emf_picture_sizes(data: bytes) -> list[tuple[int, int]]:
    """(width, height) on the page (cxDest, cyDest) of the pictures of an EMF."""
    sizes, offset = [], 0
    while offset + 8 <= len(data):
        kind, size = struct.unpack_from("<II", data, offset)
        if kind == EMR_STRETCHDIBITS:
            sizes.append(struct.unpack_from("<ii", data, offset + 72))
        offset += max(size, 8)
    return sizes


def emf_frame(data: bytes) -> tuple[int, int, int, int]:
    """The picture's frame (rclFrame, 0.01 mm) in the header of an EMF."""
    return struct.unpack_from("<4i", data, 24)


def emf_blocks(data: bytes) -> list[dict]:
    """What an EMF draws between each SaveDC and RestoreDC (a piece of :func:`.clipboard.vector_parts`), in logical
    units: its clip rectangle (None: none), lines (lists of points: MoveToEx, LineTo...), pictures (x, y, width,
    height) and the styles of its pens."""
    blocks, offset = [], 0
    while offset + 8 <= len(data):
        kind, size = struct.unpack_from("<II", data, offset)
        body = offset + 8
        if kind == 33:  # EMR_SAVEDC
            blocks.append({"clip": None, "lines": [], "pictures": [], "pens": []})
        elif blocks:
            block = blocks[-1]
            if kind == 30:  # EMR_INTERSECTCLIPRECT
                block["clip"] = struct.unpack_from("<4i", data, body)
            elif kind == 27:  # EMR_MOVETOEX
                block["lines"].append([struct.unpack_from("<2i", data, body)])
            elif kind == 54 and block["lines"]:  # EMR_LINETO
                block["lines"][-1].append(struct.unpack_from("<2i", data, body))
            elif kind == EMR_STRETCHDIBITS:
                block["pictures"].append((*struct.unpack_from("<2i", data, body + 16),
                                          *struct.unpack_from("<2i", data, body + 64)))
            elif kind == 95:  # EMR_EXTCREATEPEN: its elpPenStyle
                block["pens"].append(struct.unpack_from("<I", data, body + 20)[0])
        offset += max(size, 8)
    return blocks


def white_rects(svg: bytes) -> list[dict]:
    """The rectangles of an SVG filled white (a background)."""
    found = []

    def walk(node, fill):
        fill = node.get("fill", fill)
        if node.tag == f"{{{clipboard.SVG_NS}}}rect" and (fill or "").lower() in ("#ffffff", "white"):
            found.append(dict(node.attrib))
        for child in node:
            walk(child, fill)

    walk(ElementTree.fromstring(svg), None)
    return found


def wait_until(condition, timeout_ms: int = 10000) -> bool:
    deadline = QtCore.QDeadlineTimer(timeout_ms)
    while not condition():
        if deadline.hasExpired():
            return False
        APP.processEvents()
        QtCore.QThread.msleep(5)
    return True


class PreviewSizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        sf.write_nanonis_sxm(self.dir / "scan.sxm")
        sf.write_nanonis_dat(self.dir / "spec.dat")

    def tearDown(self):
        self.tmp.cleanup()

    def test_thumbnail_sizes(self):
        lut = lookup_table()
        for size in PREVIEW_SIZES.values():
            thumb = render_thumbnail(self.dir / "scan.sxm", {"plane": True}, lut, size)
            self.assertEqual((thumb.image.width(), thumb.image.height()), (size, size * 3 // 4))
            thumb = render_thumbnail(self.dir / "spec.dat", {}, lut, size)
            self.assertEqual((thumb.image.width(), thumb.image.height()), (size, size))

    def test_changing_the_size_rescales_then_redraws(self):
        browser = ImageBrowser(str(self.dir))
        try:
            browser.show_previews()
            panel = browser.preview
            tiles = lambda: [panel.tile(p) for p in browser.listed_paths()]  # noqa: E731
            self.assertTrue(wait_until(lambda: all(t is not None and t.rendered_size for t in tiles())))
            browser.set_preview_size(PREVIEW_SIZES["Small"])
            self.assertEqual(panel.tile_size().width(), PREVIEW_SIZES["Small"] + TILE_PADDING)  # at once
            self.assertTrue(all(t.pixmap is not None for t in tiles()))  # the thumbnails rescaled until redrawn
            panel.viewport().grab()
            self.assertTrue(wait_until(lambda: all(t.rendered_size == PREVIEW_SIZES["Small"] for t in tiles())))
            browser.set_preview_size(PREVIEW_SIZES["Extra large"])
            self.assertTrue(wait_until(lambda: all(t.rendered_size == 512 for t in tiles())))
            self.assertEqual(tiles()[0].pixmap.width(), 512)
        finally:
            browser.close()
            browser.deleteLater()


class CopyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.image = load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0]
        self.spectrum = load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0]
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        self.tmp.cleanup()

    def window(self, dataset):
        window = create_data_window(dataset)
        window.resize(600, 450)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    def test_map_copy_is_the_map_alone_with_sharp_pixels(self):
        w = self.window(self.image)
        self.assertIsInstance(w, ImageWindow)
        w.plot.set_interpolation("none")  # Settings ▸ Interpolation: None
        image = w.active_plot().map_image(min_size=400)
        # 4 x 3 pixels of 1 nm: aspect 4:3, every data point a block of 100 x 100 pixels
        self.assertEqual((image.width(), image.height()), (400, 300))
        lo, hi = w.plot.colorbar.levels()
        lut = lookup_table()
        value = w.plot.data[0, 0]  # as displayed (relative Z: TRUE_IMAGE - its minimum)
        expected = lut[int(np.clip((value - lo) / (hi - lo), 0, 1) * (len(lut) - 1))]
        pixel = image.pixelColor(50, 50)
        self.assertEqual((pixel.red(), pixel.green(), pixel.blue()), tuple(int(v) for v in expected))

    def test_data_matrix_and_columns(self):
        text, description = self.window(self.image).data_text(None)
        rows = [line.split("\t") for line in text.strip().splitlines()]
        self.assertEqual((len(rows), len(rows[0])), (3, 4))
        self.assertAlmostEqual(float(rows[2][3]), 11.0)  # the synthetic Z is TRUE_IMAGE metres
        self.assertIn("in m", description)
        text, description = self.window(self.spectrum).data_text(None)
        self.assertIn("LI Demod 1 X", text.splitlines()[0])  # the curve shown at first: the dI/dV signal
        w = self.window(self.spectrum)
        sf.show_current(w)
        text, _ = w.data_text(w.active_plot())
        header, *lines = text.strip().splitlines()
        self.assertTrue(header.startswith("Bias calc (V)\tCurrent"))
        self.assertEqual(len(lines), 5)

    def test_clicked_plot_is_the_copy_target(self):
        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        w = self.window(load_file(path)[0])
        self.assertIs(w.active_plot(), w.map)
        w.eventFilter(w.spectrum.viewport(), QtGui.QMouseEvent(
            QtCore.QEvent.Type.MouseButtonPress, QtCore.QPointF(5, 5), QtCore.QPointF(5, 5),
            QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.LeftButton,
            QtCore.Qt.KeyboardModifier.NoModifier))
        self.assertIs(w.active_plot(), w.spectrum)
        text, description = w.data_text(w.active_plot())
        self.assertIn("spectrum", description)
        self.assertEqual(len(text.strip().splitlines()), 1 + 4)  # header + 4 points

    def test_vector_parts_clip_the_plot_area(self):
        w = self.window(self.spectrum)
        parts = clipboard.vector_parts(w.active_plot())
        self.assertEqual(parts[-1][1], None)           # axes, labels: not clipped, drawn last (over the plot area)
        self.assertTrue(all(clip is not None for _, clip in parts[:-1]))
        self.assertTrue(parts[0][0].startswith(b"<?xml"))
        # No background: a white rectangle would hide a coloured slide, and the axis lines on the plot area's edges
        self.assertEqual([rect for svg, _clip in parts for rect in white_rects(svg)], [])
        self.assertEqual(w.active_plot().backgroundBrush().color(), QtGui.QColor("white"))  # (the window: as it was)
        texts = [text for svg, _clip in parts for text in re.findall(rb"<text[^>]*>([^<]*)<", svg)]
        once = re.findall(rb"<text[^>]*>([^<]*)<", clipboard.view_svg(w.active_plot()))  # the view drawn once
        self.assertEqual(sorted(texts), sorted(once))  # nothing drawn twice (hidden under the clip)
        size = w.active_plot().viewport().size()
        svg = clipboard.combined_svg(parts, size.width(), size.height())  # one SVG, the plot clipped
        root = ElementTree.fromstring(svg)
        ns = {"s": clipboard.SVG_NS}
        self.assertEqual(len(root.findall(".//s:clipPath", ns)), len(parts) - 1)
        self.assertEqual(len(root.findall("s:g[@clip-path]", ns)), len(parts) - 1)
        self.assertEqual(sorted(t.text for t in root.iter(f"{{{clipboard.SVG_NS}}}text") if t.text),
                         sorted(t.decode() for t in texts))

    def test_vector_map(self):
        w = self.window(self.image)
        plot = w.active_plot()
        parts, (width, height), image = plot.vector_map()  # Copy Enhanced Metafile: the map, its scale bar
        shown = plot.shown_size()
        self.assertEqual((width, height), (round(shown.width()), round(shown.height())))
        svg = parts[0][0]
        self.assertEqual(svg.count(b"<image"), 1)              # the map: a picture
        length = format_quantity(plot.scale_bar.bar_length(plot.extent[2]), plot.labels["x"][1], 3)
        self.assertEqual(re.findall(rb"<text[^>]*>\s*([^<]*?)\s*<", svg), [length.encode()])  # the bar's length
        self.assertFalse(image.isNull())
        before = plot.image.isVisible()
        with plot.vector_picture():                            # With Scale: the map drawn as that picture
            self.assertFalse(plot.image.isVisible())
            parts = clipboard.vector_parts(plot)
        self.assertEqual(plot.image.isVisible(), before)
        self.assertEqual(sum(svg.count(b"<image") for svg, _ in parts), 2)  # the map and the colour bar
        self.assertTrue(any(b"<text" in svg for svg, _ in parts))
        # Copy Enhanced Metafile With Scale: the map with its axes, without the colour bar (Copy Scale Bar copies it)
        parts, (width, height), image = plot.vector_plot()
        self.assertEqual(plot.image.isVisible(), before)
        self.assertEqual(sum(svg.count(b"<image") for svg, _ in parts), 1)  # the map alone
        self.assertEqual(parts[-1][1], None)                                 # the axes over it
        self.assertEqual([rect for svg, _clip in parts for rect in white_rects(svg)], [])
        area, bar = plot.copy_areas()
        self.assertEqual((width, height), (area.width(), area.height()))
        self.assertFalse(image.isNull())
        gradient = plot.mapFromScene(plot.colorbar.vb.sceneBoundingRect()).boundingRect()
        self.assertFalse(area.contains(gradient.center()))                  # not the colour bar...
        self.assertTrue(bar.contains(gradient))                              # ...which Copy Scale Bar copies,
        self.assertEqual((bar.top(), bar.bottom()), (area.top(), area.bottom()))  # from the same top to bottom
        frame = plot.mapFromScene(plot.plot.vb.sceneBoundingRect()).boundingRect()
        self.assertTrue(area.contains(frame))                                # the map with its frame...
        self.assertLess(area.width(), plot.viewport().width())               # ...not the empty room beside it

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_enhanced_metafile(self):
        from yispm.gui import emf

        w = self.window(self.image)
        plot = w.active_plot()
        size = plot.viewport().size()
        data = emf.emf_from_svg_parts(clipboard.vector_parts(plot), size.width(), size.height())
        record_type, = struct.unpack_from("<I", data, 0)
        self.assertEqual(record_type, 1)               # EMR_HEADER
        self.assertEqual(data[40:44], b" EMF")         # EMF signature
        self.assertGreater(len(data), 1000)

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_metafile_cuts_the_drawing_on_the_frame(self):
        from yispm.gui import emf
        from yispm.io.createc import read_vert_line

        # Presentation programs drop a metafile's clipping (in a PDF once the picture holds text, after Ungroup): the
        # outer half pixels of a line map (its axes end on the pixel centres) and the curves of a zoomed graph are cut
        # off in the drawing itself, where the frame's lines are
        line = self.window(read_vert_line(sf.write_createc_line(self.dir, n=5)))
        graph = self.window(self.spectrum)
        box = graph.active_plot().getPlotItem().vb
        (x0, x1), (y0, y1) = box.viewRange()
        box.setRange(xRange=(x0 + 0.3 * (x1 - x0), x1 - 0.3 * (x1 - x0)),
                     yRange=(y0 + 0.3 * (y1 - y0), y1 - 0.3 * (y1 - y0)), padding=0)
        APP.processEvents()
        for name, plot in (("map", line.active_plot()), ("graph", graph.active_plot())):
            with self.subTest(name):
                parts, size, _image = plot.vector_plot() if name == "map" else clipboard.view_vector(plot)
                area = parts[0][1]
                self.assertIsInstance(area, QtCore.QRectF)  # the plot area exactly, not whole pixels around it
                blocks = emf_blocks(emf.emf_from_svg_parts(parts, *size, dpi=plot.logicalDpiX()))
                inside, axes = blocks[0], blocks[-1]
                left, top, right, bottom = inside["clip"]
                self.assertEqual((left, top, right, bottom),
                                 tuple(round(v * emf.SCALE) for v in (area.left(), area.top(), area.right(),
                                                                      area.bottom())))
                points = [point for drawn in inside["lines"] for point in drawn]
                points += [corner for x, y, w, h in inside["pictures"] for corner in ((x, y), (x + w, y + h))]
                self.assertTrue(points)
                for x, y in points:
                    self.assertTrue(left - 1 <= x <= right + 1 and top - 1 <= y <= bottom + 1, (x, y))
                # the frame's lines on the edges of the clip: the left and bottom axes
                lines = [drawn for drawn in axes["lines"] if len(drawn) == 2]
                self.assertTrue(any(abs(a[0] - left) <= 1 and abs(b[0] - left) <= 1
                                    and abs(a[1] - b[1]) > 0.9 * (bottom - top) for a, b in lines))
                self.assertTrue(any(abs(a[1] - bottom) <= 1 and abs(b[1] - bottom) <= 1
                                    and abs(a[0] - b[0]) > 0.9 * (right - left) for a, b in lines))
                # dashes (the cut lines, a marker line) drawn one by one with solid pens: with a dashed pen of the
                # metafile, a presentation program saves the whole picture as a bitmap in a PDF
                self.assertEqual([style for block in blocks for style in block["pens"] if style & 0xF], [])
                if name == "map":  # the picture: exactly the plot area
                    (x, y, w, h), = inside["pictures"]
                    for got, wanted in zip((x, y, x + w, y + h), (left, top, right, bottom)):
                        self.assertAlmostEqual(got, wanted, delta=1)
                else:  # the curves end on the edges, with flat ends there (a square end would run over them)
                    on_edge = [p for p in points if min(abs(p[0] - left), abs(p[0] - right), abs(p[1] - top),
                                                        abs(p[1] - bottom)) <= 1]
                    self.assertTrue(on_edge)
                    self.assertIn(0x200, {style & 0xF00 for style in inside["pens"]})

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_metafile_cutting_geometry(self):
        from yispm.gui.emf import _clip_polygon, _clip_polyline, _cut_picture, _dash_pieces

        rect = (0.0, 0.0, 10.0, 10.0)
        # a line coming in, going out and in again: its pieces inside, ending on the edge
        pieces = _clip_polyline([(-5.0, 5.0), (5.0, 5.0), (5.0, 15.0), (8.0, 5.0)], rect)
        self.assertEqual(pieces, [[(0.0, 5.0), (5.0, 5.0), (5.0, 10.0)], [(6.5, 10.0), (8.0, 5.0)]])
        # a filling: its part inside, along the edge
        self.assertEqual(_clip_polygon([(-10.0, 0.0), (10.0, 0.0), (10.0, 10.0)], rect),
                         [(0.0, 5.0), (0.0, 0.0), (10.0, 0.0), (10.0, 10.0)])
        # dashes of 4 and gaps of 2 along a line 13 long
        dashes = _dash_pieces([([(0.0, 0.0), (13.0, 0.0)], False)], [4.0, 2.0])
        np.testing.assert_allclose([piece for piece, _closed in dashes],
                                   [[(0.0, 0.0), (4.0, 0.0)], [(6.0, 0.0), (10.0, 0.0)], [(12.0, 0.0), (13.0, 0.0)]])
        # a picture of 4 × 2 pixels drawn 400 × 200 units large, cut at 150: through its second pixel, every pixel
        # repeated 10 times so that the cut falls between two of them; the colours kept
        image = QtGui.QImage(4, 2, QtGui.QImage.Format.Format_ARGB32)
        for column in range(4):
            for row in range(2):
                image.setPixelColor(column, row, QtGui.QColor(60 * column, 100 * row, 200))
        area = (150.0, 0.0, 400.0, 200.0)
        cut, shown = _cut_picture(image, 0.0, 0.0, 400.0, 200.0, area)
        self.assertEqual(shown, area)
        self.assertEqual((cut.width(), cut.height()), (25, 20))
        self.assertEqual([cut.pixelColor(x, 15) for x in (0, 4, 5, 14, 15, 24)],
                         [image.pixelColor(c, 1) for c in (1, 1, 2, 2, 3, 3)])
        cut, shown = _cut_picture(image, 400.0, 0.0, 0.0, 200.0, area)  # drawn mirrored: the picture comes upright
        self.assertEqual([cut.pixelColor(x, 0) for x in (0, 5, 24)], [image.pixelColor(c, 0) for c in (2, 1, 0)])
        self.assertIsNone(_cut_picture(image, 0.0, 0.0, 400.0, 200.0, (-1.0, -1.0, 500.0, 500.0)))  # inside
        self.assertEqual(_cut_picture(image, 0.0, 0.0, 400.0, 200.0, (500.0, 0.0, 600.0, 100.0)), (None, None))

    def test_colour_bar_handles_rescale_si_data(self):
        w = self.window(self.image)
        w.combo_channel.setCurrentIndex(2)          # Current: TRUE_IMAGE pA, i.e. ~1e-12 A
        bar = w.plot.colorbar
        lo, hi = bar.levels()
        # the handles rest at the ends of the bar: drag the top one down by a quarter of the bar
        bar.region.setRegion((bar.LOW, bar.HIGH - (bar.HIGH - bar.LOW) / 4))
        bar._regionChanged()                        # mouse released
        new_lo, new_hi = bar.levels()
        self.assertLessEqual(bar.rounding, (hi - lo) / 100)  # fine steps, in the data's own unit
        self.assertAlmostEqual(new_lo, lo, delta=bar.rounding)
        self.assertLess(new_hi, hi)                 # the upper limit came down...
        self.assertAlmostEqual(new_hi, lo + 0.75 * (hi - lo), delta=bar.rounding)  # ...in pA (not rounded to 0 or 1)
        np.testing.assert_allclose(w.plot.image.levels, (new_lo, new_hi))

    def test_axes_frame_the_image_exactly(self):
        path = REAL / "Bruker AFM data" / "Graphene SiO2_CM_00000.0_00009.spm"
        dataset = load_file(path)[0] if path.exists() else self.image
        w = self.window(dataset)
        for size in ((760, 460), (420, 620)):
            w.resize(*size)
            APP.processEvents()
            vb = w.plot.plot.vb
            (x0, x1), (y0, y1) = vb.viewRange()
            rx, ry, rw, rh = w.plot._rect
            np.testing.assert_allclose([x0, x1, y0, y1], [rx, rx + rw, ry, ry + rh], atol=1e-6 * rw)
            self.assertAlmostEqual(vb.width() / vb.height(), rw / rh, delta=0.02 * rw / rh)
        self.assertTrue(w.plot.plot.getAxis("top").isVisible() and w.plot.plot.getAxis("right").isVisible())

    def test_every_window_restores_its_settings(self):
        from yispm.io.createc import read_vert_line

        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        line = read_vert_line(sf.write_createc_line(self.dir, n=5))
        settings = {
            "grid": (load_file(path)[0], lambda w: (w.combo_channel.setCurrentIndex(1), w.slider.setValue(3),
                                                    w._on_map_clicked(1, 2), w.set_colormap("magma"))),
            "line": (line, lambda w: (w.combo_direction.setCurrentText("Backward"), w.combo_norm.setCurrentIndex(1),
                                      w.spin_avg_pos.setValue(1), w.select(3, 2), w.tabs.setCurrentIndex(1))),
            "spectrum": (self.spectrum, lambda w: w.channel_list.item(2).setCheckState(QtCore.Qt.CheckState.Checked)),
        }
        keys_not_compared = {"map", "range", "spectrum_range", "profile_range"}  # depend on the layout
        for name, (dataset, change) in settings.items():
            with self.subTest(window=name):
                first = self.window(dataset)
                change(first)
                state = first.view_state()
                second = self.window(dataset)
                second.apply_view_state(state)
                restored = second.view_state()
                for key in set(state) - keys_not_compared:
                    self.assertEqual(restored[key], state[key], key)
                np.testing.assert_allclose(restored.get("map", {}).get("levels", [0, 0]),
                                           state.get("map", {}).get("levels", [0, 0]))

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_clipboard_formats_known_without_reading_it(self):
        from yispm.gui import emf

        # (Edit ▸ Paste on or off at each change of the clipboard: by its formats' names, the clipboard not opened)
        self.assertFalse(emf.has_format("application/x-yispm-no-such-format"))

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_metafile_text_spacing(self):
        from yispm.gui.emf import _advances

        # The letters of a text spaced as the font's design gives them, in the metafile's units (here 12 px × 20):
        # not the widths of the screen's font rounded to whole pixels, which presentations spread unevenly ("X (nm )")
        font = QtGui.QFont("Arial")
        font.setPixelSize(240)
        font.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)
        dx = list(_advances("X (nm)", "Arial", 240, 400, 0))
        self.assertEqual(len(dx), 6)
        self.assertTrue(all(step > 0 for step in dx))
        self.assertAlmostEqual(sum(dx), QtGui.QFontMetricsF(font).horizontalAdvance("X (nm)"), delta=1)
        self.assertIsNone(_advances("\U0001d465", "Arial", 240, 400, 0))  # (two UTF-16 units: GDI's own spacing)

    def test_pieces_of_a_text_line_are_joined(self):
        """The pieces of a line of a text in several styles (here "d<i>I</i>/d<i>V</i>", a superscript): each begins
        where the one before it ends as drawing programs draw it — not where the screen's pixels put it, a few pixels
        off.  Not joined: texts in one style (tick values), texts far apart, another line, another group."""
        tnr, size, small = "Times New Roman", 14.6667, 9.33

        def run(x, y, text, style="normal", font_size=size):
            return (f'<text fill="#000000" xml:space="preserve" x="{x:.4f}" y="{y}" font-family="{tnr}" '
                    f'font-size="{font_size}" font-weight="400" font-style="{style}"\n >{text}</text>')

        def advance(text, style="normal", font_size=size):
            return clipboard.run_advance(text.replace("&amp;", "&"), tnr, font_size, 400, style == "italic")

        # The pieces of the line where the screen put them: each a few pixels off the end of the one before it
        line = [("Normalized d", "normal", size, 17), ("I", "italic", size, 17), ("/d", "normal", size, 17),
                ("V", "italic", size, 17), (" (m", "normal", size, 17), ("2", "normal", small, 11),
                (") &amp; more", "normal", size, 17)]
        offsets = [0.0, 4.85, -1.5, 2.0, 0.6, -0.4, 1.0]
        pieces, x = [], 4.0
        for (text, style, font_size, y), offset in zip(line, offsets):
            x += offset
            pieces.append(run(x, y, text, style, font_size))
            x += advance(text, style, font_size)
        tick = advance("0.2")
        svg = ('<svg xmlns="http://www.w3.org/2000/svg"><g transform="matrix(0,-1,1,0,-2,357)" font-size="12">'
               + "".join(pieces) + run(4, 35, "second line", "italic") + '</g>'
               + '<g>' + run(10, 50, "0.2") + run(10 + tick + 2, 50, "0.4") + '</g>'  # (one style: not joined)
               + '<g>' + run(10 + 2 * tick + 6, 50, "A", "italic") + '</g></svg>').encode()
        out = clipboard.joined_text_runs(svg).decode()
        found = [(float(x), float(y), text) for x, y, text in
                 re.findall(r'<text[^>]* x="([^"]+)" y="([^"]+)"[^>]*>([^<]*)</text>', out)]

        expected = 4.0
        for (x, _y, text), (_text, style, font_size, _line_y) in zip(found[:7], line):
            self.assertAlmostEqual(x, expected, delta=0.001, msg=text)     # each where the one before it ends
            expected = x + advance(text, style, font_size)
        self.assertEqual(found[5][1], 11.0)                                # (a superscript: raised still)
        self.assertEqual(found[7][:2], (4.0, 35.0))                        # another line: as it was
        self.assertEqual([round(x, 3) for x, _y, _t in found[8:]],
                         [10.0, round(10 + tick + 2, 3), round(10 + 2 * tick + 6, 3)])  # (ticks, another group)
        self.assertEqual(clipboard.joined_text_runs(b"<svg><g><path d='M0,0'/></g></svg>"),
                         b"<svg><g><path d='M0,0'/></g></svg>")            # (no text: untouched)

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_italic_pieces_meet_in_the_metafile(self):
        """The user's case: an axis title "Normalized d<i>I</i>/d<i>V</i>" (Times New Roman, 11 pt and 20 pt: sizes
        where the screen's pixels put the italic I about 5 px after the d) copied as an Enhanced Metafile — Inkscape
        put a space between the d and the I.  Now each text record of the title begins where the one before it ends
        (its own letter spacing summed), up to the metafile's rounding."""
        from yispm.gui import export
        from yispm.gui.curve_style import AxisStyle, CurveStyle, apply_style

        w = self.window(self.spectrum)
        for title_size in (11, 20):
            with self.subTest(title_size=title_size):
                style = CurveStyle(font="Times New Roman", text_size=12, title_size=title_size)
                style.axes["left"] = AxisStyle(show_axis=True, title="Normalized d<i>I</i>/d<i>V</i> (Arb. units)")
                apply_style(w.plot, style)
                APP.processEvents()
                data = export.emf_picture(w.plot, False)
                records, offset = [], 0
                while offset + 8 <= len(data):
                    kind, size = struct.unpack_from("<II", data, offset)
                    if kind == EMR_EXTTEXTOUTW:
                        x, y, count, at_text = struct.unpack_from("<iiII", data, offset + 36)
                        at_dx = struct.unpack_from("<I", data, offset + 72)[0]
                        text = data[offset + at_text: offset + at_text + 2 * count].decode("utf-16-le")
                        records.append((x, y, text, sum(struct.unpack_from(f"<{count}i", data, offset + at_dx))))
                    offset += max(size, 8)
                start = next(k for k, record in enumerate(records) if record[2] == "Normalized d")
                title = records[start:start + 5]
                self.assertEqual([text for *_, text, _w in title], ["Normalized d", "I", "/d", "V", " (Arb. units) (pA)"])
                for (x0, y0, _t, width), (x1, y1, text, _w) in zip(title, title[1:]):
                    self.assertEqual(x1, x0)                                # (turned: the text goes up the page)
                    self.assertAlmostEqual(y0 - width, y1, delta=4, msg=text)  # (4 units: a fifth of a pixel)

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_svg_path_parser(self):
        from yispm.gui.emf import _path_segments

        segments = _path_segments("M1,2 L3,4 h2 v-1 C0,0 1,1 2,2 Z m1,1 l1,0")
        self.assertEqual(segments[:4], [("M", 1, 2), ("L", 3, 4), ("L", 5, 4), ("L", 5, 3)])
        self.assertEqual(segments[4], ("C", 0, 0, 1, 1, 2, 2))
        self.assertEqual(segments[5:], [("Z",), ("M", 2, 3), ("L", 3, 3)])
        self.assertEqual(_path_segments("M0,0 L1"), [("M", 0, 0)])  # truncated data are ignored


class EditMenuTests(unittest.TestCase):
    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = MainWindow()
        self.main.resize(1000, 700)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main.close()
        self.main.deleteLater()
        self.tmp.cleanup()

    def test_copy_data_of_a_curve_is_only_numbers(self):
        main = self.main
        sf.show_current(main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0]).widget())
        APP.processEvents()
        main.copy_active("data")
        rows = [line.split("\t") for line in QtGui.QGuiApplication.clipboard().text().strip().splitlines()]
        self.assertEqual(len(rows), 5)                       # the 5 points, no header line
        self.assertEqual({len(r) for r in rows}, {3})        # x and the two plotted curves (fwd, bwd)
        self.assertEqual([float(v) for v in rows[0]], [-1.0, -1.0, -2.0])  # V, nA: the plotted units
        message = main.statusBar().currentMessage()
        self.assertIn("Bias calc (V)", message)              # names and units: in the status bar
        self.assertIn("Current (forward) (nA)", message)

    def test_copy_of_a_graph_carries_its_numbers(self):
        main = self.main
        sf.show_current(main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0]).widget())
        APP.processEvents()
        main.copy_active("data")
        expected = clipboard.text_table(QtGui.QGuiApplication.clipboard().text())
        self.assertEqual(expected.shape, (5, 3))
        main.copy_active("map")  # Edit ▸ Copy (Ctrl+C)
        mime = QtGui.QGuiApplication.clipboard().mimeData()
        self.assertTrue(mime.hasImage())  # pasted by presentation and text programs
        self.assertFalse(mime.hasText())  # with text, a presentation would paste the text, not the picture
        self.assertTrue(mime.hasFormat(clipboard.WINDOW_MIME))
        if sys.platform == "win32":  # the numbers, as a BIFF8 workbook (pasted by spreadsheets)
            np.testing.assert_allclose(workbook_table(bytes(mime.data(clipboard.BIFF8_MIME))), expected,
                                       rtol=1e-5)
            self.assertIn("spreadsheets paste the numbers", main.statusBar().currentMessage())
            clipboard.release_clipboard()  # the program quits: the numbers stay on the clipboard
            kept = QtGui.QGuiApplication.clipboard().mimeData()
            self.assertTrue(kept.hasImage())
            np.testing.assert_allclose(workbook_table(bytes(kept.data(clipboard.BIFF8_MIME))), expected,
                                       rtol=1e-5)
        main.copy_active("scale")  # Copy With Scale: the picture only
        self.assertFalse(QtGui.QGuiApplication.clipboard().mimeData().hasFormat(clipboard.BIFF8_MIME))

    def test_copy_commands(self):
        main = self.main
        self.assertFalse(main.act_copy.isEnabled())  # only the browser is open
        main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0])
        APP.processEvents()
        self.assertTrue(main.act_copy.isEnabled())
        main.copy_active("data")
        self.assertEqual(len(QtGui.QGuiApplication.clipboard().text().strip().splitlines()), 3)
        main.copy_active("map")
        self.assertFalse(QtGui.QGuiApplication.clipboard().image().isNull())
        main.copy_active("scale")
        self.assertFalse(QtGui.QGuiApplication.clipboard().image().isNull())
        APP.processEvents()
        self.assertTrue(main.act_paste.isEnabled())           # a window was copied
        self.assertFalse(main.act_paste_profile.isEnabled())  # no profile copied yet

    def test_paste_opens_the_same_window(self):
        main = self.main
        main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0])
        APP.processEvents()
        original = main.active_data_window()
        original.combo_channel.setCurrentIndex(1)   # Z (backward)
        original.set_colormap("viridis")
        original.plot.colorbar.setLevels((3.0, 9.0))
        main.copy_active("map")
        APP.processEvents()
        self.assertTrue(main.act_paste.isEnabled())
        self.assertFalse(QtGui.QGuiApplication.clipboard().image().isNull())  # the picture is there too
        main.paste_window()
        APP.processEvents()
        pasted = main.active_data_window()
        self.assertIsNot(pasted, original)
        self.assertEqual(pasted.combo_channel.currentIndex(), 1)
        self.assertEqual(pasted.colormap_name, "viridis")
        np.testing.assert_allclose(pasted.plot.colorbar.levels(), (3.0, 9.0))
        np.testing.assert_array_equal(pasted.dataset.channels[1].data, original.dataset.channels[1].data)
        self.assertEqual(pasted.dataset.info, original.dataset.info)

    def test_browser_plane_option_applies_to_loaded_images(self):
        main = self.main
        path = sf.write_nanonis_sxm(self.dir / "scan.sxm")  # Z = TRUE_IMAGE: a pure plane
        browser = main.browser_window.widget()
        for plane in (True, False):
            browser.chk_plane.setChecked(plane)
            browser.load_requested.emit([path])            # Load / double-click in the browser
            APP.processEvents()
            window = main.active_data_window()
            self.assertEqual(window.history, ["plane"] if plane else [])
            shown = window.plot.data
            if plane:
                np.testing.assert_allclose(shown, 0.0, atol=1e-9)  # the plane is removed
            else:
                np.testing.assert_array_equal(shown, window.dataset.channels[0].data)
        np.testing.assert_array_equal(window.dataset.channels[0].data, sf.TRUE_IMAGE)  # file data untouched

    def test_plane_is_kept_by_copy_paste_and_data_matrix(self):
        main = self.main
        main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0], {"plane": True})
        APP.processEvents()
        window = main.active_data_window()
        text, description = window.data_text(window.plot)
        self.assertIn("plane subtracted", description)
        factor, _ = parse_unit(description.rsplit(" in ", 1)[1])  # values are in a prefixed unit (fm...)
        self.assertLess(max(abs(float(v)) for v in text.split()) * factor, 1e-9)
        main.copy_active("map")
        main.paste_window()
        APP.processEvents()
        pasted = main.active_data_window()
        self.assertIsNot(pasted, window)
        self.assertEqual(pasted.history, ["plane"])
        np.testing.assert_allclose(pasted.plot.data, 0.0, atol=1e-9)
        pasted.undo_step()                                     # Process ▸ Undo Last Process
        np.testing.assert_array_equal(pasted.plot.data, sf.TRUE_IMAGE)

    def test_file_open_does_not_apply_browser_options(self):
        main = self.main
        main.browser_window.widget().chk_plane.setChecked(True)
        main.open_paths([sf.write_nanonis_sxm(self.dir / "scan.sxm")])  # File ▸ Open
        APP.processEvents()
        self.assertEqual(main.active_data_window().history, [])

    def test_clipboard_is_kept_when_the_program_quits(self):
        main = self.main
        main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0])
        APP.processEvents()
        main.copy_active("map")
        clipboard.release_clipboard()  # what happens on QApplication.aboutToQuit
        mime = QtGui.QGuiApplication.clipboard().mimeData()
        self.assertNotIsInstance(mime, clipboard.WindowMimeData)
        self.assertTrue(mime.hasImage())
        dataset, state = clipboard.read_window_payload(bytes(mime.data(clipboard.WINDOW_MIME)))
        self.assertEqual(dataset.name, "scan.sxm")

    def test_paste_needs_a_copied_window(self):
        QtGui.QGuiApplication.clipboard().setText("some text")
        APP.processEvents()
        self.assertFalse(self.main.act_paste.isEnabled())

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_metafile_of_a_map_holds_only_the_map(self):
        from yispm.gui import emf

        captured = {}
        original = emf.set_clipboard
        emf.set_clipboard = lambda hwnd, data, extra=None: captured.update(data=data, extra=extra)
        try:
            main = self.main
            window = main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0])
            APP.processEvents()
            main.copy_active("vector")
            records = emf_records(captured["data"])
            self.assertEqual(records.count(EMR_STRETCHDIBITS), 1)      # the map (a picture)...
            self.assertEqual(records.count(EMR_EXTTEXTOUTW), 1)        # ...its scale bar's length (text), no axes
            self.assertGreaterEqual(records.count(EMR_STROKEPATH), 1)  # the bar (a single line by default): a line
            self.assertNotIn("image/svg+xml", captured["extra"])       # (an SVG was taken instead: black plots)
            dataset, state = clipboard.read_window_payload(captured["extra"][clipboard.WINDOW_MIME])
            self.assertEqual(dataset.name, "scan.sxm")
            plot = window.widget().plot
            settings = plot.scale_bar.copy()
            settings.show = False
            plot.set_scale_bar(settings)
            main.copy_active("vector")                                 # no scale bar: the map alone
            self.assertNotIn(EMR_EXTTEXTOUTW, emf_records(captured["data"]))
            self.assertEqual(main.act_copy_vector_scale.text().replace("&", ""), "Copy Enhanced Metafile With Scale")
            main.act_copy_vector_scale.trigger()                       # with its axes: their numbers as text
            records = emf_records(captured["data"])
            self.assertGreaterEqual(records.count(EMR_EXTTEXTOUTW), 4)
            self.assertEqual(records.count(EMR_STRETCHDIBITS), 1)      # the map (a picture), not the colour bar
            self.assertTrue(plot.image.isVisible())                    # (the window as it was)
            self.assertEqual(plot.colorbar.opacity(), 1.0)
            main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
            APP.processEvents()
            for mode in ("vector", "vector_scale"):                    # a graph: vector with text, the EMF alone
                main.copy_active(mode)
                self.assertIn(EMR_EXTTEXTOUTW, emf_records(captured["data"]))
                self.assertNotIn(EMR_STRETCHDIBITS, emf_records(captured["data"]))
                self.assertEqual(set(captured["extra"]), {clipboard.WINDOW_MIME})
        finally:
            emf.set_clipboard = original

    @unittest.skipUnless(sys.platform == "win32", "EMF is Windows only")
    def test_copy_scale_bar(self):
        from yispm.gui import emf

        captured = {}
        original = emf.set_clipboard
        emf.set_clipboard = lambda hwnd, data, extra=None: captured.update(data=data, extra=extra)
        try:
            main = self.main
            main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
            APP.processEvents()
            self.assertFalse(main.act_copy_scale_bar.isEnabled())   # a graph has no scale bar
            main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0])
            APP.processEvents()
            self.assertTrue(main.act_copy_scale_bar.isEnabled())
            main.act_copy_scale_bar.trigger()
            records = emf_records(captured["data"])
            self.assertEqual(records.count(EMR_STRETCHDIBITS), 1)  # the colour gradient
            self.assertIn(EMR_EXTTEXTOUTW, records)                 # tick values and label: editable text
            width, height = emf_frame(captured["data"])[2:]         # rclFrame (0.01 mm)
            self.assertGreater(height, 2 * width)                    # a tall, narrow picture: the bar only
            self.assertIn(clipboard.WINDOW_MIME, captured["extra"])
            # The gradient (Y of the bar's view points up) with its pixels mirrored, not a negative height: presentation
            # and drawing programs put such a picture below the bar
            self.assertTrue(all(w > 0 and h > 0 for w, h in emf_picture_sizes(captured["data"])))
            main.act_copy_vector_scale.trigger()                    # the map with its axes: as tall, so that...
            self.assertEqual(emf_frame(captured["data"])[3], height)  # ...with their tops aligned, the bar is level
            self.assertGreater(emf_frame(captured["data"])[2], 5 * width)
        finally:
            emf.set_clipboard = original

    def test_preview_size_buttons(self):
        from yispm.gui.main_window import MainWindow

        main = self.main
        self.assertEqual(len(main.preview_size_actions), 4)
        self.assertEqual(main.preview_size(), "Large")  # at start
        self.assertEqual(main.browser_window.widget().preview.thumbnail_size, PREVIEW_SIZES["Large"])
        self.assertEqual(main.preview_size_actions["Small"].toolTip(), "Small previews")
        main.preview_size_actions["Medium"].trigger()
        self.assertEqual(main.preview_size(), "Medium")
        self.assertEqual(main.browser_window.widget().preview.thumbnail_size, PREVIEW_SIZES["Medium"])
        other = MainWindow()  # a new start is again Large
        try:
            self.assertEqual(other.preview_size(), "Large")
        finally:
            other.close()
            other.deleteLater()


if __name__ == "__main__":
    unittest.main()
