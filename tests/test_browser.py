# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the GUI logic: data browser, preview thumbnails, line window (no window is shown)."""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

from yispm.gui import thumbnails  # noqa: E402
from yispm.gui.colormaps import lookup_table  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.image_browser import ImageBrowser, files_to_show, guess_format  # noqa: E402
from yispm.gui.line_window import NUMERICAL_DIDV, LineWindow  # noqa: E402
from yispm.gui.palettes import read_createc_palette, read_palette  # noqa: E402
from yispm.gui.preview import PreviewPanel  # noqa: E402
from yispm.gui.thumbnails import THUMB_SIZE, render_thumbnail  # noqa: E402
from yispm.io import ReaderError, UnsupportedFileError  # noqa: E402
from yispm.processing import nanmean  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

REAL = Path(__file__).resolve().parents[1] / "Real file examples"
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SELECT_ROW = QtCore.QItemSelectionModel.SelectionFlag.Select | QtCore.QItemSelectionModel.SelectionFlag.Rows


def wait_until(condition, timeout_ms: int = 10000) -> bool:
    deadline = QtCore.QDeadlineTimer(timeout_ms)
    while not condition():
        if deadline.hasExpired():
            return False
        APP.processEvents()
        QtCore.QThread.msleep(5)
    return True


def click(panel: PreviewPanel, index: int, modifiers=QtCore.Qt.KeyboardModifier.NoModifier) -> None:
    """A left click on tile ``index`` of the preview area."""
    point = QtCore.QPointF(panel._tile_rect(index).center())
    for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
        QtWidgets.QApplication.sendEvent(panel.viewport(), QtGui.QMouseEvent(
            kind, point, panel.viewport().mapToGlobal(point.toPoint()).toPointF(),
            QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.LeftButton, modifiers))


class ShowSelectionTests(unittest.TestCase):
    listed = [Path(f"f{k}.sxm") for k in range(6)]

    def test_nothing_selected_shows_all(self):
        self.assertEqual(files_to_show(self.listed, []), self.listed)

    def test_one_selected_shows_it_and_the_following_files(self):
        self.assertEqual(files_to_show(self.listed, [self.listed[2]]), self.listed[2:])

    def test_several_selected_shows_only_them(self):
        selected = [self.listed[1], self.listed[2], self.listed[4]]
        self.assertEqual(files_to_show(self.listed, selected), selected)


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for k in range(3):
            sf.write_nanonis_dat(self.dir / f"spec_{k}.dat")
        self.browser = ImageBrowser(str(self.dir))

    def tearDown(self):
        self.browser.close()
        self.browser.deleteLater()
        self.tmp.cleanup()

    def test_new_files_appear_and_selection_is_kept(self):
        b = self.browser
        self.assertEqual(len(b.listed_paths()), 3)
        b.files.selectionModel().select(b.file_model.index(1, 0), SELECT_ROW)
        selected = b.selected_paths()
        self.assertEqual(selected, [self.dir / "spec_1.dat"])
        sf.write_nanonis_dat(self.dir / "spec_new.dat")  # "newly acquired" file
        b.refresh()
        self.assertEqual(len(b.listed_paths()), 4)
        self.assertIn(self.dir / "spec_new.dat", b.listed_paths())
        self.assertEqual(b.selected_paths(), selected)
        self.assertTrue(b.status.text().endswith("(1 new)"))

    def test_context_menu_offers_refresh_without_selection(self):
        menu = self.browser.file_menu()
        shown = [(a.text(), a.isEnabled()) for a in menu.actions() if a.text()]
        self.assertIn(("Refresh File List", True), shown)
        self.assertIn(("Load", False), shown)  # nothing selected
        menu.deleteLater()


class FileListTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        sf.write_nanonis_sxm(self.dir / "b_scan.sxm")
        sf.write_nanonis_dat(self.dir / "C_spec.dat")
        (self.dir / "a_notes.log").write_bytes(b"x" * 3000)
        for name, minutes in (("C_spec.dat", 0), ("b_scan.sxm", 2), ("a_notes.log", 5)):  # by date: not by name
            os.utime(self.dir / name, (1.7e9 + 60 * minutes, 1.7e9 + 60 * minutes))
        self.browser = ImageBrowser(str(self.dir))
        self.browser.combo_type.setCurrentIndex(self.browser.combo_type.findText("All Files (*.*)"))

    def tearDown(self):
        self.browser.preview.stop()
        for pool in (self.browser.preview._pool, self.browser.preview._find_pool):  # (no file still being read)
            pool.waitForDone(10000)
        self.browser.close()
        self.browser.deleteLater()
        self.tmp.cleanup()

    def names(self) -> list[str]:
        return [path.name for path in self.browser.listed_paths()]

    def test_by_date_at_first(self):
        """The list opens sorted by date, the oldest first; files saved at the same time by name."""
        b = self.browser
        header = b.files.header()
        self.assertEqual((header.sortIndicatorSection(), header.sortIndicatorOrder()),
                         (2, QtCore.Qt.SortOrder.AscendingOrder))                   # (the arrow on Date & Time)
        self.assertEqual(self.names(), ["C_spec.dat", "b_scan.sxm", "a_notes.log"])
        for name in ("a_notes.log", "b_scan.sxm"):
            os.utime(self.dir / name, (1.7e9, 1.7e9))                               # as old as C_spec.dat
        b.refresh()
        self.assertEqual(self.names(), ["a_notes.log", "b_scan.sxm", "C_spec.dat"])

    def test_sorted_by_every_column_with_the_selection(self):
        """Sorting by Format (no sort value of its own) recursed in QTreeWidgetItem.__lt__ until the
        stack overflowed ("RecursionError: Stack overflow")."""
        b = self.browser
        model = b.file_model
        b.files.selectionModel().select(model.index(model.row_of("C_spec.dat"), 0), SELECT_ROW)
        stats = {name: os.stat(self.dir / name) for name in self.names()}
        keys = {0: str.lower, 1: lambda name: (stats[name].st_size, name.lower()),
                2: lambda name: (stats[name].st_mtime, name.lower()), 3: lambda name: (guess_format(name), name.lower())}
        for column, key in keys.items():
            for order in (QtCore.Qt.SortOrder.AscendingOrder, QtCore.Qt.SortOrder.DescendingOrder):
                with self.subTest(column=column, order=order):
                    b.files.sortByColumn(column, order)
                    self.assertEqual(self.names(), sorted(self.names(), key=key,
                                                          reverse=order == QtCore.Qt.SortOrder.DescendingOrder))
                    self.assertEqual(b.selected_paths(), [self.dir / "C_spec.dat"])  # follows its file
        b.files.sortByColumn(3, QtCore.Qt.SortOrder.AscendingOrder)
        self.assertEqual(self.names()[0], "a_notes.log")                   # no format: first
        row = model.row_of("a_notes.log")
        self.assertEqual([model.index(row, c).data() for c in (1, 3)], ["3 KB", ""])
        self.assertEqual(model.index(model.row_of("b_scan.sxm"), 3).data(), "Scan image")  # its kind of data

    def test_masks_and_types(self):
        """File Mask (user's wish): the text typed turns the field yellow and waits for Enter — the list keeps the
        mask in use meanwhile —; Enter applies it and the field turns back."""
        b = self.browser
        every = self.names()
        QtTest.QTest.keyClicks(b.edit_mask, "SCAN;*.log")                  # typed...
        self.assertTrue(b.mask_pending())
        self.assertIn("background: #fff176", b.edit_mask.styleSheet())    # ...yellow: not applied yet
        b.refresh()
        self.assertEqual(self.names(), every)                              # (the list as it was)
        QtTest.QTest.keyClick(b.edit_mask, QtCore.Qt.Key.Key_Return)       # Enter: applied
        self.assertFalse(b.mask_pending())
        self.assertEqual(b.edit_mask.styleSheet(), "")
        self.assertEqual(self.names(), ["b_scan.sxm", "a_notes.log"])      # (no wildcard: anywhere in the name)
        QtTest.QTest.keyClick(b.edit_mask, QtCore.Qt.Key.Key_Backspace)    # changed: yellow again...
        self.assertTrue(b.edit_mask.styleSheet())
        QtTest.QTest.keyClicks(b.edit_mask, "g")                           # ...the mask in use again: not yellow
        self.assertEqual(b.edit_mask.styleSheet(), "")
        b.edit_mask.selectAll()
        QtTest.QTest.keyClick(b.edit_mask, QtCore.Qt.Key.Key_Delete)       # emptied, Enter: every file
        QtTest.QTest.keyClick(b.edit_mask, QtCore.Qt.Key.Key_Enter)
        self.assertEqual(self.names(), every)
        b.combo_type.setCurrentIndex(0)                                    # All Supported Files
        self.assertEqual(self.names(), ["C_spec.dat", "b_scan.sxm"])

    def test_clicking_a_tile_selects_its_file(self):
        b = self.browser
        b.resize(1000, 600)
        b.show()
        b.show_previews()
        click(b.preview, 1)
        self.assertEqual(b.selected_paths(), [self.dir / "b_scan.sxm"])
        click(b.preview, 2, QtCore.Qt.KeyboardModifier.ControlModifier)    # Ctrl: added
        self.assertEqual(b.selected_paths(), [self.dir / "b_scan.sxm", self.dir / "a_notes.log"])
        click(b.preview, 1, QtCore.Qt.KeyboardModifier.ControlModifier)    # and taken out again
        self.assertEqual(b.selected_paths(), [self.dir / "a_notes.log"])
        self.assertEqual([b.preview._is_selected(p) for p in b.listed_paths()], [False, False, True])  # highlighted


def spectrum_file(path: Path, x: float, y: float, date: str) -> Path:
    """A Nanonis spectrum measured at (``x``, ``y``) at ``date``."""
    text = sf.write_nanonis_dat(path).read_text(encoding="latin-1")
    text = text.replace("X (m)\t1.5E-9", f"X (m)\t{x:E}").replace("Y (m)\t-2.5E-9", f"Y (m)\t{y:E}")
    path.write_text(text.replace("15.10.2026 12:00:00", date), encoding="latin-1")
    return path


class FindTests(unittest.TestCase):
    """Find: where the spectra shown were measured, on the image previews."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.scan = sf.write_nanonis_sxm(self.dir / "scan_001.sxm")         # 4 × 3 nm about (1, 2) nm, at 12:00
        spectrum_file(self.dir / "PS_00001.dat", 1e-9, 2e-9, "15.10.2026 12:05:00")  # its centre
        spectrum_file(self.dir / "PS_00002.dat", 1e-9, 2e-9, "15.10.2026 12:06:00")  # measured there again
        spectrum_file(self.dir / "PS_00003.dat", 2e-9, 3e-9, "15.10.2026 12:07:00")
        sf.write_nanonis_dat(self.dir / "PS_00004.dat")                       # off the scan: left out
        self.browser = ImageBrowser(str(self.dir))
        self.browser.resize(1000, 600)
        self.browser.show()

    def tearDown(self):
        self.browser.close()
        self.browser.deleteLater()
        self.tmp.cleanup()

    def test_spectra_marked_on_their_image(self):
        b, panel = self.browser, self.browser.preview
        b.show_previews()
        self.assertEqual(panel.marks(self.scan), [])                         # not without Find
        b.chk_find.setChecked(True)
        self.assertTrue(wait_until(lambda: len(panel._sites) == 5 and not panel._find_running))
        marks = panel.marks(self.scan)
        self.assertEqual([(m.kind, m.names) for m in marks],
                         [("points", ["PS_00001.dat", "PS_00002.dat"]), ("points", ["PS_00003.dat"])])  # once each
        np.testing.assert_allclose(marks[0].places, [(0.5, 0.5)], atol=1e-9)
        np.testing.assert_allclose(marks[1].places, [(0.75, 5 / 6)], atol=1e-9)
        self.assertIn("Find: 5 of 5 files read, 3 located on 1 image(s)", b.status.text())
        self.assertTrue(wait_until(lambda: panel.tile(self.scan) is not None and panel.tile(self.scan).pixmap))
        panel.viewport().grab()                                              # the crosses on its tile
        b.show_previews()                                                    # Show again: found again
        self.assertTrue(wait_until(lambda: len(panel.marks(self.scan)) == 2))
        b.chk_find.setChecked(False)
        self.assertEqual(panel.marks(self.scan), [])

    def test_marks_of_the_selected_files_in_magenta(self):
        b, panel = self.browser, self.browser.preview
        b.show_previews()
        b.chk_find.setChecked(True)
        self.assertTrue(wait_until(lambda: len(panel._sites) == 5 and not panel._find_running))
        self.assertTrue(wait_until(lambda: panel.tile(self.scan) is not None and panel.tile(self.scan).pixmap))
        b.set_preview_size(64)                                               # (every tile in view)
        marks = panel.marks(self.scan)

        def magenta() -> int:
            """Pixels of the preview area of a magenta hue (the marks of the files selected, over their black
            halo: darker too)."""
            picture = panel.viewport().grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)
            bgr = np.frombuffer(picture.constBits(), np.uint8).reshape(
                picture.height(), picture.bytesPerLine())[:, :4 * picture.width()].reshape(
                picture.height(), picture.width(), 4).astype(int)
            return int(np.sum((bgr[..., 2] - bgr[..., 1] > 80) & (bgr[..., 0] - bgr[..., 1] > 60)))

        self.assertEqual([panel.mark_selected(m) for m in marks], [False, False])  # none selected
        none = magenta()
        b.select_paths([self.dir / "PS_00003.dat"])
        self.assertEqual([panel.mark_selected(m) for m in marks], [False, True])
        self.assertGreater(magenta(), none + 15)                             # drawn in magenta
        b.select_paths([self.dir / "PS_00002.dat"])                          # measured again at the first place
        self.assertEqual([panel.mark_selected(m) for m in marks], [True, False])
        b.select_paths([self.dir / "PS_00001.dat", self.dir / "PS_00003.dat", self.scan])
        self.assertEqual([panel.mark_selected(m) for m in marks], [True, True])
        b.select_paths([self.scan])                                          # the image itself: its marks as before
        self.assertEqual([panel.mark_selected(m) for m in marks], [False, False])
        self.assertEqual(magenta(), none)

    def test_find_below_reverse(self):
        grid = self.browser.chk_reverse.parentWidget().layout()
        below = grid.getItemPosition(grid.indexOf(self.browser.chk_reverse))
        self.assertEqual(grid.getItemPosition(grid.indexOf(self.browser.chk_find))[:2], (below[0] + 1, below[1]))


class PreviewPanelTests(unittest.TestCase):
    """The previews are read around the view only, whatever the number of files."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.panel = PreviewPanel()
        self.panel.resize(700, 500)
        self.panel.show()

    def tearDown(self):
        self.panel.close()
        self.panel.deleteLater()
        self.tmp.cleanup()

    def idle(self) -> bool:
        return wait_until(lambda: not self.panel._running and not self.panel._settle.isActive())

    def read(self, paths) -> list[int]:
        return [k for k, path in enumerate(paths) if self.panel.tile(path) is not None]

    def test_only_the_files_around_the_view_are_read(self):
        panel = self.panel
        paths = [self.dir / f"missing_{k:06d}.sxm" for k in range(200_000)]  # nothing to read: quick to fail
        panel.show_files(paths, {}, lambda path: "Nanonis")
        self.assertTrue(self.idle())
        visible = panel._visible_indices()
        read = self.read(paths[:5000])
        self.assertTrue(set(visible) <= set(read))                         # those in view
        self.assertGreater(len(read), len(visible))                        # and the next screens
        self.assertLess(len(read), 6 * len(visible))                       # not more
        self.assertTrue(panel.tile(paths[0]).failed)
        self.assertEqual(self.status(), f"Showing 200000 file(s): 1–{visible.stop} in view, "
                                        f"previews {len(visible)} of {len(visible)}")

        bar = panel.verticalScrollBar()
        bar.setValue(bar.maximum())                                        # the end of the list
        self.assertTrue(self.idle())
        self.assertIsNotNone(panel.tile(paths[-1]))
        self.assertIsNone(panel.tile(paths[100_000]))                      # nothing in between was read
        bar.setValue(bar.maximum() // 2)
        self.assertTrue(self.idle())
        self.assertTrue(set(panel._visible_indices()) <= set(self.read(paths)))

    def status(self) -> str:
        texts = []
        self.panel.status.connect(texts.append)
        self.panel._emit_status()
        self.panel.status.disconnect(texts.append)
        return texts[-1]

    def test_other_curve_colours_drawn_again(self):
        """Settings ▸ Curves of the previews (user's wish): the previews drawn again in the new colours."""
        panel = self.panel
        path = sf.write_nanonis_dat(self.dir / "spec.dat")
        panel.show_files([path], {})
        self.assertTrue(self.idle())
        self.assertEqual(panel.tile(path).rendered_curves, panel.curve_colours)
        chosen = ((0, 160, 0), (150, 0, 200))
        panel.set_curve_colours(chosen)
        self.assertEqual(panel.curve_colours, chosen)
        self.assertTrue(self.idle())
        self.assertEqual(panel.tile(path).rendered_curves, chosen)
        pixmap = panel.tile(path).pixmap.toImage()
        self.assertIn((0, 160, 0), {QtGui.QColor(pixmap.pixel(x, y)).getRgb()[:3]
                                    for x in range(pixmap.width()) for y in range(pixmap.height())})

    def test_scrolling_up_reads_ahead_upwards(self):
        panel = self.panel
        paths = [self.dir / f"missing_{k:05d}.sxm" for k in range(20_000)]
        panel.show_files(paths, {})
        bar = panel.verticalScrollBar()
        bar.setValue(bar.maximum() // 2)
        self.assertTrue(self.idle())
        bar.setValue(bar.value() - bar.pageStep())                         # one screen up
        self.assertTrue(self.idle())
        first = panel._visible_indices().start
        above = range(first - 2 * len(panel._visible_indices()), first)
        self.assertTrue(set(above) <= set(self.read(paths)))               # two screens above are read

    def test_stop_then_show_again(self):
        panel = self.panel
        paths = [self.dir / f"missing_{k:05d}.sxm" for k in range(20_000)]
        panel.show_files(paths, {})
        self.assertTrue(self.idle())
        panel.stop()
        bar = panel.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.assertTrue(self.idle())
        self.assertIsNone(panel.tile(paths[-1]))                           # stopped: nothing new is read
        self.assertTrue(self.status().endswith("(stopped)"))
        panel.viewport().grab()                                            # "stopped" on the tiles
        panel.show_files(paths, {})
        bar.setValue(bar.maximum())
        self.assertTrue(self.idle())
        self.assertIsNotNone(panel.tile(paths[-1]))

    def test_tiles_drawn_with_their_bias(self):
        panel = self.panel
        scan, spectrum = sf.write_nanonis_sxm(self.dir / "scan.sxm"), sf.write_nanonis_dat(self.dir / "spec.dat")
        panel.show_files([scan, spectrum, self.dir / "missing.sxm"], {"plane": True})
        panel.set_selected(lambda path: path == spectrum)
        panel.viewport().grab()                                            # "loading...", the selection
        self.assertTrue(self.idle())
        self.assertEqual((panel.tile(scan).bias, panel.tile(spectrum).bias), ("0.5 V", ""))
        self.assertEqual(panel.tile(scan).description, "4 nm × 3 nm")
        self.assertTrue(panel.tile(self.dir / "missing.sxm").failed)
        picture = panel.viewport().grab().toImage()                       # (a drawing error would raise)
        box = panel._tile_rect(0)
        thumbnail = panel.tile(scan).pixmap.toImage()
        inside = QtCore.QPoint(box.center().x(), box.y() + 4 + THUMB_SIZE // 2)
        self.assertEqual(picture.pixelColor(inside),
                         thumbnail.pixelColor(thumbnail.width() // 2, thumbnail.height() // 2))

    def test_thumbnails_kept_within_the_cache(self):
        from yispm.gui import preview

        panel = self.panel
        paths = [sf.write_nanonis_dat(self.dir / f"spec_{k}.dat") for k in range(3)]
        panel.show_files(paths, {})
        self.assertTrue(self.idle())
        self.assertTrue(all(panel.tile(p).pixmap is not None for p in paths))
        limit, preview.CACHE_BYTES = preview.CACHE_BYTES, 0                # no room: only those in view stay
        try:
            panel._keep(paths[0], panel.tile(paths[0]))
            self.assertTrue(all(panel.tile(p) is not None for p in paths))  # all three are in view
        finally:
            preview.CACHE_BYTES = limit


class ThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.lut = lookup_table()

    def tearDown(self):
        self.tmp.cleanup()

    def test_image_keeps_the_physical_aspect_ratio(self):
        thumb = render_thumbnail(sf.write_nanonis_sxm(self.dir / "scan.sxm"), {"plane": True}, self.lut)
        self.assertEqual((thumb.image.width(), thumb.image.height()), (THUMB_SIZE, THUMB_SIZE * 3 // 4))
        self.assertEqual(thumb.text, "4 nm × 3 nm")
        self.assertEqual(thumb.bias, "0.5 V")                              # the sample bias

    def test_bias_text(self):
        """Volts with up to 4 significant digits ("1 V", "0.8 V", "0.01 V")."""
        from yispm.core.data import Channel, ImageData

        def bias(value):
            ds = ImageData(name="a", source_path=Path("a"), source_format="test", x_size=1e-9, y_size=1e-9,
                           channels=[Channel(name="Z", unit="m", data=np.zeros((2, 2)))])
            if value is not None:
                ds.info["Bias"] = value
            return thumbnails.bias_text(ds)
        self.assertEqual([bias((v, "V")) for v in (1.0, 0.8, 0.01, -0.35, 1.23456)],
                         ["1 V", "0.8 V", "0.01 V", "-0.35 V", "1.235 V"])
        self.assertEqual(bias((800.0, "mV")), "0.8 V")
        self.assertEqual([bias(v) for v in (None, (float("nan"), "V"), (1.0, "A"), "0.5 V")], ["", "", "", ""])

    def test_browser_filters(self):
        """The browser's Flatten is a parabola per scan line and its Equalize the default equalize (mean ±
        2.25 σ, as the Equalize window); the colours span the processed image from its lowest to highest value."""
        from yispm.processing import default_equalize, flatten_simple, subtract_plane

        gray = lookup_table("Gray")
        y, x = np.mgrid[0:64, 0:64]
        bowed = 1e-9 * ((x / 32.0 - 1.0) ** 2 * (1 + 0.1 * (y % 3)))      # a different bow on each line
        flat = thumbnails._draw_map(bowed, 1.0, {"flatten": True}, gray, 64)
        z = flatten_simple(bowed, "parabola", "rows")
        self.assertLess(np.ptp(z), 1e-20)                                  # the parabolas removed exactly
        rng = np.random.default_rng(1)
        rough = rng.normal(0, 1e-10, (64, 64)) + 3e-11 * x
        picture = thumbnails._draw_map(rough, 1.0, {"plane": True, "equalize": True}, gray, 64)
        expected = default_equalize(subtract_plane(rough))
        scaled = (expected - expected.min()) / np.ptp(expected) * 255
        reds = np.array([[QtGui.QColor(picture.pixel(c, r)).red() for c in range(64)] for r in range(64)])
        np.testing.assert_allclose(reds, scaled, atol=1.5)
        self.assertGreater(np.mean(reds == 0), 0.005)                      # the clipped ends: black and white
        self.assertGreater(np.mean(reds == 255), 0.005)
        self.assertFalse(flat.isNull())

    def test_colours_as_in_the_window(self):
        """Images: the colours from the lowest to the highest value, as in the image window (the 2-98 %
        range used before looked equalized); grid maps leave out the most
        extreme values, as their window does."""
        gray = lookup_table("Gray")
        z = np.tile(np.linspace(0.0, 1.0, 256), (256, 1))                 # a ramp from left to right
        image = thumbnails._draw_map(z, 1.0, {}, gray, 128)
        intensity = [QtGui.QColor(image.pixel(x, 64)).red() for x in (3, 64, 124)]
        np.testing.assert_allclose(intensity, [3 / 127 * 255, 64 / 127 * 255, 124 / 127 * 255], atol=3)
        z[0, 0] = 50.0                                                     # one spike
        spiked = thumbnails._draw_map(z, 1.0, {}, gray, 128)
        grid = thumbnails._draw_map(z, 1.0, {}, gray, 128, thumbnails.GRID)
        self.assertLess(QtGui.QColor(spiked.pixel(124, 64)).red(), 10)    # an image: the spike takes the range
        self.assertGreater(QtGui.QColor(grid.pixel(124, 64)).red(), 240)  # a grid map: not

    def test_spectrum(self):
        thumb = render_thumbnail(sf.write_nanonis_dat(self.dir / "spec.dat"), {}, self.lut)
        self.assertEqual((thumb.image.width(), thumb.image.height()), (THUMB_SIZE, THUMB_SIZE))
        self.assertEqual(thumb.text, "LI Demod 1 X vs Bias calc")  # dI/dV (a lock-in), not the first column
        self.assertIn("Preview: LI Demod 1 X", thumb.tooltip)

    def test_spectrum_shows_didv_first(self):
        from yispm.core.data import Axis, Channel, SpectrumData
        from yispm.processing import didv_channel_names

        self.assertEqual(didv_channel_names([Channel(name=n, unit="A", data=np.zeros(2)) for n in
                                             ("Current", "Lock-in Y", "Lock-in X", "Z")]),
                         ["Lock-in X", "Lock-in Y"])                       # the X output first
        self.assertEqual(didv_channel_names([Channel(name=n, unit="", data=np.zeros(2)) for n in
                                             ("Current", "LI Demod 1 Y", "LI Demod 1 X")])[0], "LI Demod 1 X")
        self.assertEqual(didv_channel_names([Channel(name="Current", unit="A", data=np.zeros(2))]), [])
        ramp = np.linspace(0, 1, 5)

        def spectrum(*channels) -> SpectrumData:
            return SpectrumData(name="s", source_path=Path("s"), source_format="test", channels=list(channels),
                                x=Axis(name="Bias", unit="V", values=ramp))

        current = Channel(name="Current", unit="A", data=ramp * 1e-9)
        lock_in = Channel(name="Lock-in X", unit="V", data=ramp ** 2)
        backward = Channel(name="Lock-in X", unit="V", data=ramp ** 3, direction="backward")
        z = Channel(name="Z", unit="m", data=ramp * 1e-10)
        self.assertIs(thumbnails._preferred_channel([current, backward, lock_in]), lock_in)  # forward, both drawn
        unused = Channel(name="Lock-in X", unit="V", data=np.zeros(5))   # a lock-in recorded but not used: flat
        self.assertIs(thumbnails._preferred_channel([z, unused, current]), current)  # else the current
        self.assertIs(thumbnails._preferred_channel([unused, z]), z)      # else the first that varies
        image = thumbnails._draw_spectrum(spectrum(current, lock_in, backward), lock_in, 64)
        self.assertFalse(image.isNull())

    def test_spectrum_curve_colours(self):
        """Settings ▸ Curves of the previews (user's wish): the curve blue and the backward sweep orange
        at first, or the colours chosen."""
        from yispm.core.data import Axis, Channel, SpectrumData

        bias = np.linspace(-1, 1, 50)
        forward = Channel(name="Lock-in X", unit="V", data=np.ones(50))
        backward = Channel(name="Lock-in X", unit="V", data=np.zeros(50), direction="backward")

        def colours(*channels, curves=thumbnails.DEFAULT_CURVE_COLOURS) -> set:
            ds = SpectrumData(name="s", source_path=Path("s"), source_format="test", channels=list(channels),
                              x=Axis(name="Bias", unit="V", values=bias))
            image = thumbnails._draw_spectrum(ds, forward, 256, curves)
            return {QtGui.QColor(image.pixel(x, y)).getRgb()[:3] for x in range(256) for y in range(0, 256)}

        blue, orange, green, purple = (30, 90, 200), (230, 120, 20), (0, 160, 0), (150, 0, 200)
        self.assertEqual(thumbnails.DEFAULT_CURVE_COLOURS, (blue, orange))
        both = colours(forward, backward)
        self.assertTrue({blue, orange} <= both)                           # forward blue, backward orange
        self.assertNotIn(orange, colours(forward))                        # one curve: blue only
        chosen = colours(forward, backward, curves=(green, purple))
        self.assertTrue({green, purple} <= chosen)
        self.assertFalse({blue, orange} & chosen)
        self.assertEqual(thumbnails.curve_colours([[0, 160, 0], [150, 0, 300]]), (green, (150, 0, 255)))
        self.assertEqual(thumbnails.curve_colours(None), (blue, orange))  # (wrong: the defaults)

    @unittest.skipUnless((REAL / "CreaTec" / "A260813.171722.VERT").exists(), "real files not available")
    def test_createc_spectrum_shows_lock_in(self):
        thumb = render_thumbnail(REAL / "CreaTec" / "A260813.171722.VERT", {}, self.lut)  # Current, then Lock-in X
        self.assertEqual(thumb.text, "Lock-in X vs Bias")

    def test_grid(self):
        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        thumb = render_thumbnail(path, {"equalize": True, "reverse": True}, self.lut)
        self.assertFalse(thumb.image.isNull())
        self.assertEqual(thumb.text, "3×2 grid")

    @unittest.skipUnless(REAL.exists(), "real files not available")
    def test_all_real_files(self):
        """Every file of the examples, by what it is: data get a thumbnail; colour palettes and the files saved next
        to the data are refused by every data reader (the browser marks their tile unsupported) — never mistaken for
        data —, the palettes read as palettes."""
        options = {"plane": True, "flatten": True, "derivative": True, "equalize": True, "reverse": True}
        # colour palettes: Createc STMAFM's (made and read by the palette generator), WSxM's (read as palettes)
        palettes = (".pal", ".lut")
        # picture exports / camera images saved next to the data, notes on where examples come from, scripts
        not_data = (".md", ".py")  # (pictures, .jpg…: read as data too — user's wish)
        # parts of a measurement opened through another file: Omicron SCALA's channel files (through the .par) — no
        # reader takes them; Omicron MATRIX's parameter file (through the data files) — explains what to open
        # (and the Anfatec SXM software's .int images, opened through their parameter file .txt)
        scala_parts = re.compile(r"\.(t[fb]|cs|s[fb])\d$|\.int$", re.IGNORECASE)
        matrix_parameters = re.compile(r"_\d{4}\.mtrx$", re.IGNORECASE)
        for path in sorted(p for p in REAL.rglob("*") if p.is_file()):
            if ".L00" in path.name and not path.name.endswith("L0001.VERT"):
                continue  # one file of the line spectroscopy is enough
            suffix = path.suffix.lower()
            with self.subTest(file=path.name):
                if scala_parts.search(path.name):
                    with self.assertRaises(UnsupportedFileError):
                        render_thumbnail(path, options, self.lut)
                    continue
                if matrix_parameters.search(path.name):
                    with self.assertRaisesRegex(ReaderError, "parameter file"):
                        render_thumbnail(path, options, self.lut)
                    continue
                if suffix in palettes + not_data:
                    with self.assertRaises(UnsupportedFileError):
                        render_thumbnail(path, options, self.lut)
                    if suffix == ".pal":
                        self.assertEqual(read_createc_palette(path).shape, (256, 3))
                    elif suffix == ".lut":
                        self.assertEqual(read_palette(path).table().shape, (256, 3))
                    continue
                thumb = render_thumbnail(path, options, self.lut)
                self.assertFalse(thumb.image.isNull())
                self.assertLessEqual(max(thumb.image.width(), thumb.image.height()), THUMB_SIZE)


class TitleAndAxesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_size_in_title_and_plain_top_right_axes(self):
        from yispm.io import load_file

        grid_path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        cases = {"scan.sxm — 4 nm × 3 nm": load_file(sf.write_nanonis_sxm(self.dir / "scan.sxm"))[0],
                 "grid.3ds — 2 nm × 1 nm": load_file(grid_path)[0]}
        for title, dataset in cases.items():
            with self.subTest(title=title):
                window = create_data_window(dataset)
                self.assertEqual(window.windowTitle(), title)
                plot = window.map_plot().plot
                for side in ("top", "right"):
                    axis = plot.getAxis(side)
                    self.assertTrue(axis.isVisible())  # still framing the image
                    self.assertFalse(axis.style["showValues"])
                    self.assertEqual(axis.style["tickLength"], 0)
                self.assertTrue(plot.getAxis("bottom").style["showValues"])
                window.deleteLater()


class AxisEndTests(unittest.TestCase):
    """Map axes always number their two ends."""

    @staticmethod
    def labels(axis, low, high, scale=1e9):
        spacing, values = axis.tickValues(low, high, 400)[0]
        return axis.tickStrings(values, scale, spacing)

    def test_image_axes(self):
        from yispm.io import load_file

        tmp = tempfile.TemporaryDirectory()
        window = create_data_window(load_file(sf.write_nanonis_sxm(Path(tmp.name) / "scan.sxm"))[0])
        plot = window.map_plot().plot
        bottom, left = plot.getAxis("bottom"), plot.getAxis("left")
        x = self.labels(bottom, 0, 4e-9)  # 4 nm x 3 nm scan
        y = self.labels(left, 0, 3e-9)
        self.assertEqual((x[0], x[-1], y[0], y[-1]), ("0", "4", "0", "3"))
        self.assertEqual(self.labels(bottom, 1.234e-9, 2e-9)[0], "1.234")  # zoomed in: the view's edge
        window.deleteLater()
        tmp.cleanup()

    def test_line_map_axes_and_cursor_switch(self):
        from yispm.io.createc import read_vert_line

        tmp = tempfile.TemporaryDirectory()
        window = create_data_window(read_vert_line(sf.write_createc_line(Path(tmp.name), n=5)))
        bottom, left = window.map.plot.getAxis("bottom"), window.map.plot.getAxis("left")
        # Ends = first/last position (0, 2 nm) and bias (-1, 1 V), not the half-pixel image edges.
        self.assertEqual(bottom.data_range, (0.0, 2e-9))
        self.assertEqual(left.data_range, (-1.0, 1.0))
        x = self.labels(bottom, -0.25e-9, 2.25e-9)
        self.assertEqual((x[0], x[-1]), ("0", "2"))
        # The whole map is shown from them: the axes end on their end ticks (as an image's on its edges).
        window.resize(700, 500)
        window.show()
        QtWidgets.QApplication.processEvents()
        (x0, x1), (y0, y1) = window.map.plot.vb.viewRange()
        np.testing.assert_allclose((x0 / 1e-9, x1 / 1e-9, y0, y1), (0.0, 2.0, -1.0, 1.0), atol=1e-9)
        self.assertEqual((bottom.range[0], bottom.range[1]), (x0, x1))
        values = bottom.tickValues(x0, x1, 400)[0][1]
        self.assertEqual((values[0], values[-1]), (x0, x1))  # end ticks at the ends of the axis line
        window.map.plot.vb.setXRange(0.5e-9, 1.5e-9, padding=0)
        window.map.plot.vb.sigRangeChangedManually.emit([True, True])  # (a zoom with the mouse)
        window.map.show_whole_image()                       # the "A" button: back to the first … last point
        np.testing.assert_allclose(np.array(window.map.plot.vb.viewRange()[0]) / 1e-9, (0.0, 2.0), atol=1e-9)
        self.assertEqual(window.map.extent[2], 2.5e-9)      # (the image itself: its whole pixels)
        lines = (window.cursor_pos, window.cursor_sweep, window.spectrum_marker, window.profile_marker)
        window.check_cursors.setChecked(False)
        self.assertFalse(any(line.isVisible() for line in lines))
        window.select(3, 1)  # the cuts still move
        self.assertEqual((window.i_pos, window.i_sweep), (3, 1))
        self.assertFalse(window.view_state()["cursors"])
        window.set_cursors_visible(True)
        self.assertTrue(window.check_cursors.isChecked())
        dashed = QtCore.Qt.PenStyle.DashLine                 # the cursors dashed: told apart from the map's lines
        self.assertEqual({line.pen.style() for line in lines}, {dashed})
        # "Line cuts" (Both in a new window) Off: no cursors, the cuts stay put, the map takes the room of the graphs
        self.assertTrue(window.check_linecuts.isChecked() and window.cuts.isVisible())
        self.assertEqual(window.combo_cuts.currentText(), "Both")
        # the box just before "Show cursors" (in reading order: the rows of controls wrap in a narrow window)
        shown = [item.widget() for line in window.controls.lines(window.view.width()) for item in line]
        x = {name: next(k for k, item in enumerate(shown) if item is widget or item.isAncestorOf(widget))
             for name, widget in (("points", window.spin_avg_sweep), ("cuts", window.combo_cuts),
                                  ("cursors", window.check_cursors))}
        self.assertLess(x["points"], x["cuts"])
        self.assertLess(x["cuts"], x["cursors"])
        width = window.map.width()
        window.combo_cuts.setCurrentText("Off")
        QtWidgets.QApplication.processEvents()
        self.assertFalse(window.cuts.isVisible() or any(line.isVisible() for line in lines))
        self.assertFalse(window.band_pos.isVisible() or window.band_sweep.isVisible())
        self.assertFalse(window.cut_controls.isEnabled() or window.check_cursors.isEnabled())
        self.assertTrue(window.combo_cuts.isEnabled())       # (it turns them on again)
        self.assertGreater(window.map.width(), width)
        window.map.clicked.emit(0, 0)                        # a click on the map...
        window._arrow(1, 0)                                  # ...an arrow key: nothing moves
        self.assertEqual((window.i_pos, window.i_sweep), (3, 1))
        self.assertIs(window.active_plot(), window.map)      # (Edit ▸ Copy: not a hidden graph)
        self.assertFalse(window.view_state()["linecuts"])
        self.assertEqual(window.view_state()["cut_mode"], "off")
        window.set_cut_mode("both")                          # on again: the cuts where they were
        self.assertTrue(window.check_linecuts.isChecked() and window.cuts.isVisible())
        self.assertTrue(all(line.isVisible() for line in lines))
        window.map.clicked.emit(0, 0)                        # the top left corner: the first spectrum, the top bias
        self.assertEqual((window.i_pos, window.i_sweep), (0, len(window.v) - 1))
        window.deleteLater()
        tmp.cleanup()


class NormalisationWindowTests(unittest.TestCase):
    def setUp(self):
        from yispm.io import load_file

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.load = load_file

    def tearDown(self):
        self.tmp.cleanup()

    def test_spectrum_window(self):
        # Synthetic Nanonis .dat: Current = V nA (forward), 2V nA (backward), LI Demod 1 X = |V| pA
        w = create_data_window(self.load(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        self.assertEqual([c.label for c in w.shown_channels()], ["LI Demod 1 X"])  # the dI/dV signal at first
        sf.show_current(w)
        self.assertEqual(w.current_name, "Current")
        w.combo_norm.setCurrentIndex(w.combo_norm.findData("iv"))
        x, y, name, unit = w.curve(w.dataset.channel("Current", "forward"))
        np.testing.assert_allclose(y[np.isfinite(y)], 1.0)  # ohmic: d ln I / d ln V = 1
        self.assertEqual((name, unit), ("Current (forward) (normalised)", "a.u."))
        self.assertIn("(dI/dV) ÷ (I/V)", w.processing_label.text())
        text, _ = w.data_text(None, header=False)
        self.assertTrue(text.startswith("-1\t1\t1"))  # the copied numbers are the normalised ones
        saved, state = w.processed_dataset()
        self.assertEqual(saved.channels[0].name, "Current (normalised)")
        self.assertEqual(state["normalisation"], 0)
        w.combo_norm.setCurrentIndex(w.combo_norm.findData("conductance"))
        self.assertEqual(w.curve(w.dataset.channels[0])[3], "S")
        state = w.view_state()
        other = create_data_window(w.dataset)
        other.apply_view_state(state)
        self.assertEqual(other.normalisation(), "conductance")
        for window in (w, other):
            window.deleteLater()

    def test_grid_window_and_axis_prefix(self):
        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        w = create_data_window(self.load(path)[0])
        left = w.spectrum.getAxis("left")
        w.combo_norm.setCurrentIndex(w.combo_norm.findData("mean"))
        self.assertEqual(w.unit(), "a.u.")
        self.assertEqual(left.autoSIPrefixScale, 1.0)  # not the ×1e12 of the pA data shown before
        cube = w.cube()
        means = nanmean(cube, axis=-1)  # (NaN without a warning at the point without data)
        np.testing.assert_allclose(means[np.isfinite(means)], 1.0)
        self.assertIn("each spectrum ÷ its mean", w.processing_text())
        self.assertEqual(w.processed_dataset()[0].channels[0].name, "Current (normalised)")
        w.deleteLater()

    def test_end_values_and_a_point_chosen_with_the_mouse(self):
        w = create_data_window(self.load(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        w.resize(700, 450)
        w.show()
        APP.processEvents()
        current = w.dataset.channel("Current", "forward")  # V nA, V = -1 ... 1 V
        for key, end in (("left", np.argmin), ("right", np.argmax)):
            w.combo_norm.setCurrentIndex(w.combo_norm.findData(key))
            x, y = w.curve(current)[:2]
            np.testing.assert_allclose(y, current.data / current.data[end(x)])
            self.assertIn(f"÷ its value at the {key} end (Bias calc = ", w.processing_text())

        index = w.combo_norm.findData("point")
        w.combo_norm.setCurrentIndex(index)
        w.combo_norm.activated.emit(index)  # as when the item is chosen with the mouse
        self.assertTrue(w.norm.picking)
        self.assertEqual(w.normalisation(), "none")  # as measured until a point is chosen
        self.assertIn("Click the graph", w.plot.getPlotItem().titleLabel.text)
        self.assertEqual(w.plot.viewport().cursor().shape(), QtCore.Qt.CursorShape.CrossCursor)
        box = w.plot.getPlotItem().vb
        click = _Click(box.mapViewToScene(QtCore.QPointF(0.45, 0.0)))
        w.norm._on_click(w.plot, click)  # what the graph's scene sends on a click
        self.assertTrue(click.accepted)
        self.assertFalse(w.norm.picking)
        self.assertEqual(w.norm.point, 0.5)  # the nearest measured bias
        self.assertFalse(w.plot.getPlotItem().titleLabel.isVisible())  # the instructions are gone
        x, y = w.curve(current)[:2]
        np.testing.assert_allclose(y, current.data / current.data[x == 0.5])
        self.assertIn("each spectrum ÷ its value at Bias calc = ", w.processing_text())
        w.channel_list.item(1).setCheckState(QtCore.Qt.CheckState.Checked)  # the plot is drawn again
        # The point is not marked on the graph (user's wish: the line was in the way; the processing bar says it)
        self.assertFalse([item for item in w.plot.getPlotItem().items
                          if isinstance(item, pg.InfiniteLine) and item.value() == 0.5])
        self.assertFalse(w.norm.choose(5.0))  # outside the measured range
        w.norm.start_picking()
        w.norm.cancel()  # Esc: the point stays
        self.assertEqual((w.normalisation(), w.norm.point), ("point", 0.5))

        state = w.view_state()
        other = create_data_window(w.dataset)
        other.apply_view_state(state)
        self.assertEqual((other.normalisation(), other.norm.point), ("point", 0.5))
        np.testing.assert_allclose(other.curve(current)[1], y)
        fresh = create_data_window(w.dataset)
        fresh.combo_norm.setCurrentIndex(index)
        fresh.combo_norm.activated.emit(index)
        fresh.norm.cancel()  # Esc before any point was chosen: back to "None"
        self.assertEqual(fresh.combo_norm.currentData(), "none")
        for window in (w, other, fresh):
            window.close()
            window.deleteLater()

    def test_a_typed_x_value(self):
        from unittest import mock

        w = create_data_window(self.load(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        current = w.dataset.channel("Current", "forward")  # V nA, V = -1, -0.5 ... 1 V
        index = w.combo_norm.findData("value")
        self.assertEqual(w.combo_norm.itemText(index), "Each spectrum ÷ its value at a typed X value…")
        typed = [("abc", True), ("5", True), ("250 mV", True)]  # not understood, outside the sweep, then 0.25 V
        with mock.patch.object(QtWidgets.QInputDialog, "getText", side_effect=typed) as ask:
            w.combo_norm.setCurrentIndex(index)
            w.combo_norm.activated.emit(index)  # as when the item is chosen with the mouse
        labels = [call.args[2] for call in ask.call_args_list]
        self.assertEqual(len(labels), 3)
        self.assertIn("Bias calc", labels[0])
        self.assertTrue(labels[1].startswith("Not understood") and labels[2].startswith("Outside"))
        self.assertEqual((w.normalisation(), w.norm.point), ("value", 0.25))  # exactly as typed
        y = w.curve(current)[1]
        np.testing.assert_allclose(y, current.data / 0.25e-9)  # 0.25 nA interpolated between 0 and 0.5 V
        self.assertIn("each spectrum ÷ its value at Bias calc = 250 mV", w.processing_text())

        with mock.patch.object(QtWidgets.QInputDialog, "getText", return_value=("", False)) as ask:
            w.combo_norm.activated.emit(index)  # chosen again, then cancelled: the value stays
        self.assertEqual(ask.call_args.kwargs["text"], "0.25")  # the box shows the value in use
        self.assertEqual((w.normalisation(), w.norm.point), ("value", 0.25))
        self.assertEqual(w.norm.typed_value("0,5"), 0.5)  # a decimal comma
        self.assertEqual(w.norm.typed_value("−500 mV"), -0.5)  # a typographic minus, a prefix
        self.assertTrue(np.isnan(w.norm.typed_value("3 nm")))  # another unit
        self.assertFalse(w.norm.set_value(1.5))

        other = create_data_window(w.dataset)
        other.apply_view_state(w.view_state())
        self.assertEqual((other.normalisation(), other.norm.point), ("value", 0.25))
        np.testing.assert_allclose(other.curve(current)[1], y)
        fresh = create_data_window(w.dataset)
        with mock.patch.object(QtWidgets.QInputDialog, "getText", return_value=("", False)):
            fresh.combo_norm.setCurrentIndex(index)
            fresh.combo_norm.activated.emit(index)  # cancelled before any value was given: back to "None"
        self.assertEqual(fresh.combo_norm.currentData(), "none")
        for window in (w, other, fresh):
            window.deleteLater()

    def test_grid_and_line_windows_divide_by_the_chosen_point(self):
        from yispm.io.createc import read_vert_line

        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        grid = create_data_window(self.load(path)[0])
        line = create_data_window(read_vert_line(sf.write_createc_line(self.dir, n=5)))
        for w in (grid, line):
            with self.subTest(window=type(w).__name__):
                for k in (len(w.v) // 3, 2 * len(w.v) // 3):
                    self.assertTrue(w.norm.choose(float(w.v[k])))
                    self.assertEqual(w.combo_norm.currentData(), "point")
                    values = w.cube() if w is grid else w.data
                    at_point = values[..., k][np.isfinite(values[..., k])]
                    self.assertGreater(at_point.size, 0)
                    np.testing.assert_allclose(at_point, 1.0)
                    self.assertIn("÷ its value at", w.processing_text())
                other = create_data_window(w.dataset)
                other.apply_view_state(w.view_state())
                self.assertEqual(other.norm.point, w.norm.point)
                w.combo_norm.setCurrentIndex(w.combo_norm.findData("right"))
                values = w.cube() if w is grid else w.data
                np.testing.assert_allclose(values[..., -1][np.isfinite(values[..., -1])], 1.0)
                # A typed value between two measured ones: the spectra interpolated there
                k = len(w.v) // 2
                middle = float(w.v[k] + w.v[k + 1]) / 2
                self.assertTrue(w.norm.set_value(middle))
                self.assertEqual((w.combo_norm.currentData(), w.normalisation()), ("value", "value"))
                values = w.cube() if w is grid else w.data
                both = np.isfinite(values[..., k]) & np.isfinite(values[..., k + 1])
                self.assertGreater(both.sum(), 0)
                np.testing.assert_allclose((values[..., k] + values[..., k + 1])[both] / 2, 1.0)
                other.deleteLater()
                w.deleteLater()


class _Click:
    """A left click at a scene position, as pyqtgraph's scene sends it (sigMouseClicked)."""

    def __init__(self, pos):
        self.pos, self.accepted = pos, False

    def button(self):
        return QtCore.Qt.MouseButton.LeftButton

    def scenePos(self):  # noqa: N802 (Qt name)
        return self.pos

    def accept(self):
        self.accepted = True


class OpeningSizeTests(unittest.TestCase):
    """Grid and line windows open large enough to show every control."""

    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = MainWindow()
        self.main.show()
        self.main.showNormal()
        self.main.resize(1000, 650)
        APP.processEvents()

    def tearDown(self):
        self.main.close()
        self.main.deleteLater()
        self.tmp.cleanup()

    def test_grid_and_line_windows(self):
        from yispm.io import load_file
        from yispm.io.createc import read_vert_line

        path, _ = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        datasets = {"grid": load_file(path)[0], "line": read_vert_line(sf.write_createc_line(self.dir, n=5))}
        for name, dataset in datasets.items():
            with self.subTest(window=name):
                window = self.main.add_data_window(dataset)
                APP.processEvents()
                widget = window.widget()
                self.assertGreaterEqual(window.width(), window.minimumSizeHint().width())
                self.assertGreaterEqual(window.height(), window.minimumSizeHint().height())
                preferred = widget.preferred_size
                area = self.main.mdi.viewport().size()
                self.assertGreaterEqual(window.width(), min(preferred[0], area.width()))  # not the old 640 px
                controls = [c for kind in (QtWidgets.QComboBox, QtWidgets.QSlider)
                            for c in widget.view.findChildren(kind)]
                for control in controls:
                    self.assertLessEqual(control.geometry().right(), widget.view.width(), control)
                if name == "grid":
                    self.assertGreaterEqual(widget.slider.width(), 160)


class GridWindowDirectionTests(unittest.TestCase):
    """A grid swept 1 V -> -1 V -> 1 V (like Createc .specgrid files)."""

    def setUp(self):
        from yispm.core.data import Axis, Channel, GridData
        from yispm.processing import split_sweep_directions

        bias = np.array([1.0, 1.0, 0.5, 0.0, -0.5, -1.0, -0.5, 0.0, 0.5, 1.0])
        backward = np.arange(len(bias)) > 5
        data = np.broadcast_to(bias * 1e-10 + backward * 1e-11, (3, 4, len(bias))).copy()
        grid = GridData(name="g", source_path=Path("g"), source_format="test",
                        channels=[Channel(name="Current", unit="A", data=data)],
                        sweep=Axis(name="Bias", unit="V", values=bias), x_size=1e-9, y_size=1e-9)
        self.window = create_data_window(split_sweep_directions(grid))

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def test_slider_and_line_cover_the_bias_range_once(self):
        w = self.window
        np.testing.assert_allclose(w.v, [-1.0, -0.5, 0.0, 0.5, 1.0])  # ascending, no return sweep
        self.assertEqual(w.slider.maximum(), 4)
        w.slider.setValue(0)
        self.assertEqual(w.sweep_label.text(), "-1 V")
        w.sweep_line.setValue(5.0)  # dragging beyond the data stops at the highest bias
        self.assertAlmostEqual(w.sweep_line.value(), 1.0)
        self.assertEqual(w.slider.value(), 4)

    def test_forward_backward_average(self):
        w = self.window
        self.assertTrue(w.combo_direction.isEnabled())
        values = {}
        for direction in ("Forward", "Backward", "Average"):
            w.combo_direction.setCurrentText(direction)
            _, values[direction] = w.curve.getData()
        np.testing.assert_allclose(values["Forward"], np.array([-1, -0.5, 0, 0.5, 1]) * 1e-10)
        self.assertEqual(values["Backward"][0], values["Forward"][0])  # -1 V: the turning point
        np.testing.assert_allclose(values["Backward"][1:] - values["Forward"][1:], 1e-11)
        np.testing.assert_allclose(values["Average"], (values["Forward"] + values["Backward"]) / 2)
        self.assertEqual(w.processing_steps(), ["average of the forward and backward sweeps"])
        state = w.view_state()
        self.assertEqual((state["channel"], state["direction"]), ("Current", "Average"))


class LineWindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        from yispm.io.createc import read_vert_line
        self.line = read_vert_line(sf.write_createc_line(self.dir, n=5))
        self.window = create_data_window(self.line)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.tmp.cleanup()

    def test_map_and_cuts(self):
        w = self.window
        self.assertIsInstance(w, LineWindow)
        self.assertEqual(w.combo_channel.currentText(), "Lock-in X")  # dI/dV shown first
        self.assertEqual(w.data.shape, (5, 5))
        np.testing.assert_allclose(w.v, [-1.0, -0.5, 0.0, 0.5, 1.0])  # sweep ascending
        np.testing.assert_allclose(w.r * 1e9, [0, 0.5, 1.0, 1.5, 2.0])
        w.select(2, 4)
        w.spin_avg_pos.setValue(1)
        _, spectrum = w.spectrum_curve.getData()
        np.testing.assert_allclose(spectrum, w.data[1:4].mean(axis=0))
        _, profile = w.profile_curve.getData()
        np.testing.assert_allclose(profile, w.data[:, 4])

    def test_directions_and_numerical_didv(self):
        w = self.window
        dac = 20 / 2 ** 20
        w.combo_direction.setCurrentText("Backward")
        backward = w.data.copy()
        w.combo_direction.setCurrentText("Forward")
        np.testing.assert_allclose(backward[:, 1:] - w.data[:, 1:], dac)  # +1 raw on the way back
        w.combo_channel.setCurrentText(NUMERICAL_DIDV)
        self.assertEqual(w.unit, "S")
        np.testing.assert_allclose(w.data, np.full((5, 5), 1000 * dac / 1e9))  # raw current = V in mV
        w.combo_norm.setCurrentIndex(1)
        np.testing.assert_allclose(np.nanmean(w.data, axis=1), 1.0)


if __name__ == "__main__":
    unittest.main()
