# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Data Browser's previews kept on disk and the background scanner (Settings ▸ Preview
Cache, user's wish)."""

from __future__ import annotations

import os
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import preview_cache as pc  # noqa: E402
from yispm.gui.colormaps import lookup_table  # noqa: E402
from yispm.gui.image_browser import file_type_choices, name_matcher  # noqa: E402
from yispm.gui.preview import PreviewPanel  # noqa: E402
from yispm.gui.representation import RepresentationDialog, RepresentationSettings  # noqa: E402
from yispm.gui.thumbnails import Thumbnail  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

OPTIONS = {"plane": True, "flatten": False, "equalize": False, "derivative": False, "reverse": False}
SUPPORTED = name_matcher(file_type_choices()[0][1])


def wait_until(condition, timeout_ms: int = 20000) -> bool:
    deadline = QtCore.QDeadlineTimer(timeout_ms)
    while not condition():
        if deadline.hasExpired():
            return False
        APP.processEvents()
        QtCore.QThread.msleep(10)
    return True


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.data = self.dir / "data"
        (self.data / "sub").mkdir(parents=True)
        self.image = sf.write_nanonis_sxm(self.data / "scan.sxm")
        self.spectrum = sf.write_nanonis_dat(self.data / "sub" / "curve.dat")
        self.lut = lookup_table()
        self.cache = pc.configure(True, str(self.dir / "cache"), 64)
        self.addCleanup(pc.configure, False)  # (no cache left in use for the other tests)

    def tearDown(self):
        self.tmp.cleanup()


class CacheTests(_Base):
    def test_previews_kept_and_found_again(self):
        drawn = pc.render_and_keep(self.image, OPTIONS, self.lut, 128, self.cache)
        self.assertIsInstance(drawn, Thumbnail)
        self.assertEqual(self.cache.stats().previews, 1)
        with mock.patch.object(pc, "render_thumbnail", side_effect=AssertionError("drawn again")):
            again = pc.render_and_keep(self.image, OPTIONS, self.lut, 128, self.cache)  # from the disk
        self.assertEqual((again.text, again.tooltip, again.bias), (drawn.text, drawn.tooltip, drawn.bias))
        self.assertEqual(again.image.size(), drawn.image.size())
        self.assertEqual(again.image.pixelColor(10, 10), drawn.image.convertToFormat(again.image.format())
                         .pixelColor(10, 10))
        # other options, another size or palette, the file changed: not the same preview
        self.assertIsNone(self.cache.lookup(self.image, {**OPTIONS, "plane": False}, self.lut, 128))
        self.assertIsNone(self.cache.lookup(self.image, OPTIONS, self.lut, 256))
        self.assertIsNone(self.cache.lookup(self.image, OPTIONS, lookup_table(reverse=True), 128))
        later = time.time() + 10
        os.utime(self.image, (later, later))
        self.assertIsNone(self.cache.lookup(self.image, OPTIONS, self.lut, 128))

    def test_curve_colours_of_the_previews(self):
        """Other colours of the spectra's curves (Settings, user's wish): drawn again; the default
        colours: the same name as before, so the previews kept by earlier versions stay good."""
        from yispm.gui.thumbnails import DEFAULT_CURVE_COLOURS

        pc.render_and_keep(self.spectrum, OPTIONS, self.lut, 128, self.cache)
        self.assertIsNotNone(self.cache.lookup(self.spectrum, OPTIONS, self.lut, 128, DEFAULT_CURVE_COLOURS))
        info = os.stat(self.spectrum)
        plain = pc.preview_key(self.spectrum, info.st_size, info.st_mtime_ns, OPTIONS, "lut", 128)
        self.assertEqual(pc.preview_key(self.spectrum, info.st_size, info.st_mtime_ns, OPTIONS, "lut", 128,
                                        [[30, 90, 200], [230, 120, 20]]), plain)
        chosen = ((0, 160, 0), (150, 0, 200))
        self.assertNotEqual(pc.preview_key(self.spectrum, info.st_size, info.st_mtime_ns, OPTIONS, "lut", 128, chosen),
                            plain)
        self.assertIsNone(self.cache.lookup(self.spectrum, OPTIONS, self.lut, 128, chosen))
        pc.render_and_keep(self.spectrum, OPTIONS, self.lut, 128, self.cache, chosen)
        self.assertTrue(self.cache.has(self.spectrum, OPTIONS, self.lut, 128, curves=chosen))
        self.assertEqual(self.cache.stats().previews, 2)

    def test_unpreviewable_files_remembered_unreadable_ones_not(self):
        bad = self.data / "broken.sxm"
        bad.write_bytes(b"not a scan")
        message = pc.render_and_keep(bad, OPTIONS, self.lut, 128, self.cache)
        self.assertIsInstance(message, str)
        self.assertEqual(self.cache.lookup(bad, OPTIONS, self.lut, 128), message)  # not read again
        with mock.patch.object(pc, "render_thumbnail", side_effect=PermissionError("locked")):  # (I/O: tried again)
            locked = pc.render_and_keep(self.image, OPTIONS, self.lut, 128, self.cache)
        self.assertIn("locked", locked)
        self.assertIsNone(self.cache.lookup(self.image, OPTIONS, self.lut, 128))
        self.assertIsInstance(pc.render_and_keep(self.dir / "gone.sxm", OPTIONS, self.lut, 128, self.cache), str)
        self.assertEqual(self.cache.stats().previews, 1)  # only the broken file's message

    def test_clean_and_clear(self):
        for path in (self.image, self.spectrum):
            pc.render_and_keep(path, OPTIONS, self.lut, 128, self.cache)
        self.assertEqual(self.cache.clean(), 0)                       # both files as they were: kept
        later = time.time() + 10
        os.utime(self.image, (later, later))                           # changed since
        self.assertEqual(self.cache.clean(), 1)
        self.assertEqual(self.cache.stats().previews, 1)
        self.spectrum.unlink()                                         # gone
        self.assertEqual(self.cache.clean(), 1)
        pc.render_and_keep(self.image, OPTIONS, self.lut, 128, self.cache)
        self.assertEqual(self.cache.clear(), 1)
        self.assertEqual(self.cache.stats().previews, 0)

    def test_largest_size_removes_the_previews_used_longest_ago(self):
        third = sf.write_nanonis_sxm(self.data / "third.sxm")
        for path in (self.image, self.spectrum, third):
            pc.render_and_keep(path, OPTIONS, self.lut, 128, self.cache)
        files = [self.cache.file_of(self.cache.key(path, OPTIONS, self.lut, 128))
                 for path in (self.image, self.spectrum, third)]
        for age, file in zip((300, 200, 100), files):                 # the image's used longest ago
            stamp = time.time() - age
            os.utime(file, (stamp, stamp))
        sizes = [file.stat().st_size for file in files]
        self.cache.max_bytes = sum(sizes) - 1                          # one byte too many
        oldest = files[0].read_bytes()
        with mock.patch.object(pc, "TRIM_TO", 1.0):                   # (down to the limit itself: one goes)
            self.assertEqual(self.cache.trim(), 1)
        self.assertEqual([file.exists() for file in files], [False, True, True])
        # Down to 90 % of the limit, as the program trims: as many as that takes — always the ones used longest ago
        # (how many: the sizes of the pictures, which differ with each system's fonts and drawing)
        files[0].write_bytes(oldest)                                   # (the one removed, back)
        for age, file in zip((300, 200, 100), files):
            stamp = time.time() - age
            os.utime(file, (stamp, stamp))
        removed = self.cache.trim()
        self.assertGreaterEqual(removed, 1)
        self.assertEqual([file.exists() for file in files], [False] * removed + [True] * (3 - removed))
        left = sum(size for size, file in zip(sizes, files) if file.exists())
        self.assertLessEqual(left, pc.TRIM_TO * self.cache.max_bytes)

    def test_the_browser_keeps_its_previews(self):
        panel = PreviewPanel()
        panel.resize(800, 600)
        panel.show()
        panel.show_files([self.image, self.spectrum], OPTIONS)
        self.assertTrue(wait_until(lambda: all(panel.tile(p) is not None for p in (self.image, self.spectrum))))
        self.assertEqual(self.cache.stats().previews, 2)
        panel.deleteLater()
        again = PreviewPanel()  # (a new browser: e.g. after a restart)
        again.resize(800, 600)
        again.show()
        with mock.patch.object(pc, "render_thumbnail", side_effect=AssertionError("drawn again")):
            again.show_files([self.image, self.spectrum], OPTIONS)
            self.assertTrue(wait_until(lambda: all(again.tile(p) is not None for p in (self.image, self.spectrum))))
        self.assertFalse(any(again.tile(p).failed for p in (self.image, self.spectrum)))
        again.deleteLater()


class ScannerTests(_Base):
    def settings(self, **changes) -> pc.ScanSettings:
        return pc.ScanSettings(**{"folders": (str(self.data),), "options": OPTIONS, "size": 128, "lut": self.lut,
                                  "delay_ms": 0, "pause_min": 1, **changes})

    def test_files_of_the_watched_folders(self):
        (self.data / "notes.txt.bak").write_text("not data")
        (self.data / ".hidden").mkdir()
        sf.write_nanonis_sxm(self.data / ".hidden" / "skip.sxm")
        listed = [path for path, _ in pc.files_to_scan(self.settings(), SUPPORTED)]
        self.assertEqual(sorted(p.name for p in listed), ["curve.dat", "scan.sxm"])  # subfolders, no hidden ones
        top = [path.name for path, _ in pc.files_to_scan(self.settings(subfolders=False), SUPPORTED)]
        self.assertEqual(top, ["scan.sxm"])
        old, new = time.time() - 1000, time.time()
        os.utime(self.image, (old, old))
        os.utime(self.spectrum, (new, new))
        order = {key: [p.name for p, _ in pc.files_to_scan(self.settings(order=key), SUPPORTED)]
                 for key in pc.SCAN_ORDERS}
        self.assertEqual(order, {"newest": ["curve.dat", "scan.sxm"], "oldest": ["scan.sxm", "curve.dat"],
                                 "name": ["curve.dat", "scan.sxm"] if str(self.spectrum).lower() < str(self.image).lower()
                                 else ["scan.sxm", "curve.dat"]})

    def test_files_kept_only_online_are_left_out(self):
        windows = "win32"
        self.assertTrue(pc.online_only(types.SimpleNamespace(st_file_attributes=0x00400000), windows))  # recall on
        self.assertFalse(pc.online_only(types.SimpleNamespace(st_file_attributes=0x20), windows))  # access; archive
        self.assertTrue(pc.online_only(types.SimpleNamespace(st_flags=pc.SF_DATALESS), "darwin"))  # iCloud Drive...
        self.assertFalse(pc.online_only(types.SimpleNamespace(st_flags=0), "darwin"))
        self.assertFalse(pc.online_only(os.stat(self.image)))                                   # (on this disk)
        online = lambda info: info.st_size == self.image.stat().st_size  # noqa: E731 (the scan as if online only)
        with mock.patch.object(pc, "online_only", side_effect=online):
            names = [p.name for p, _ in pc.files_to_scan(self.settings(), SUPPORTED)]
            self.assertEqual(names, ["curve.dat"])
            names = [p.name for p, _ in pc.files_to_scan(self.settings(skip_online=False), SUPPORTED)]
            self.assertEqual(sorted(names), ["curve.dat", "scan.sxm"])

    def test_the_scanner_draws_the_missing_previews(self):
        pc.render_and_keep(self.image, OPTIONS, self.lut, 128, self.cache)  # (one there already)
        scanner = pc.PreviewScanner()
        scanner.start(self.settings(), SUPPORTED)
        self.assertTrue(wait_until(lambda: scanner.status_text().startswith("Up to date")), scanner.status_text())
        self.assertIn("2 files, 1 previews drawn", scanner.status_text())
        self.assertTrue(scanner.running())                               # (waiting for its next pass)
        scanner.stop()
        self.assertFalse(scanner.running())
        self.assertEqual(scanner.status_text(), "Off")
        self.assertTrue(self.cache.has(self.spectrum, OPTIONS, self.lut, 128))
        scanner.start(self.settings(folders=()), SUPPORTED)              # no folder: nothing to do
        self.assertFalse(scanner.running())

    def test_no_cache_no_scanning(self):
        pc.configure(False)
        scanner = pc.PreviewScanner()
        scanner.start(self.settings(), SUPPORTED)
        self.assertTrue(wait_until(lambda: "not kept" in scanner.status_text()), scanner.status_text())
        self.assertTrue(wait_until(lambda: not scanner.running()))
        scanner.stop()


class SettingsTests(_Base):
    def test_the_preview_cache_tab(self):
        self.assertFalse(RepresentationSettings().preview_disk_cache)       # unticked at first (user's wish)
        settings = RepresentationSettings(preview_disk_cache=True, preview_cache_folder=str(self.dir / "cache"),
                                          preview_cache_mb=512,
                                          scan_enabled=True, scan_folders=[str(self.data)], scan_subfolders=False,
                                          scan_order="name", scan_delay_ms=50, scan_pause_min=5, scan_skip_online=False)
        dialog = RepresentationDialog(settings, ["All Supported Files"])
        self.assertEqual(dialog.settings(), settings)
        self.assertTrue(dialog.list_scan_folders.isEnabled())
        dialog.chk_disk_cache.setChecked(False)                           # no cache: no scanner either
        self.assertFalse(dialog.chk_scan.isEnabled())
        self.assertFalse(dialog.list_scan_folders.isEnabled())
        dialog.chk_disk_cache.setChecked(True)
        dialog.add_scan_folder(str(self.dir))
        dialog.add_scan_folder(str(self.dir))                              # (not twice)
        self.assertEqual(dialog.settings().scan_folders, [str(self.data), str(self.dir)])
        dialog.list_scan_folders.item(0).setSelected(True)
        dialog.remove_scan_folders()
        self.assertEqual(dialog.scan_folders(), [str(self.dir)])
        pc.render_and_keep(self.image, OPTIONS, self.lut, 128, self.cache)
        pc.render_and_keep(self.spectrum, OPTIONS, self.lut, 128, self.cache)
        dialog.tabs.setCurrentWidget(dialog.cache_tab)                     # counted when first shown
        self.assertIn("2 previews", dialog.label_cache_stats.text())
        self.spectrum.unlink()
        self.assertEqual(dialog.clean_cache(), 1)
        self.assertIn("1 preview,", dialog.label_cache_stats.text())
        self.assertEqual(dialog.clear_cache(ask=False), 1)
        self.assertEqual(dialog.label_cache_stats.text(), "1 preview removed; 0 previews, 0.0 MB kept")
        dialog._set_cache_folder("")                                       # the default folder
        self.assertEqual(dialog.cache_folder(), pc.default_folder())
        self.assertEqual(dialog.settings().preview_cache_folder, "")
        dialog.deleteLater()

    def test_saved_and_read_again(self):
        path = self.dir / "settings.ini"
        changed = RepresentationSettings(preview_disk_cache=True, preview_cache_mb=100, scan_enabled=True,
                                         scan_folders=[str(self.data), str(self.dir / "other folder")],
                                         scan_order="oldest", scan_delay_ms=0, scan_pause_min=60)
        changed.save(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
        again = RepresentationSettings.load(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
        self.assertEqual(again, changed)
        one = RepresentationSettings(scan_folders=[str(self.data)])
        one.save(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
        self.assertEqual(RepresentationSettings.load(QtCore.QSettings(str(path), QtCore.QSettings.Format.IniFormat))
                         .scan_folders, [str(self.data)])
        odd = RepresentationSettings(scan_order="sideways", scan_delay_ms=-5, preview_cache_mb=1).checked()
        self.assertEqual((odd.scan_order, odd.scan_delay_ms, odd.preview_cache_mb), ("newest", 0, 16))


class MainWindowTests(_Base):
    def test_started_with_the_program_and_following_the_settings(self):
        from yispm.gui import representation
        from yispm.gui.main_window import MainWindow

        pc.configure(False)
        main = MainWindow()
        try:
            self.assertIsNone(pc.active())                                # (windows made in tests: nothing begun)
            settings = RepresentationSettings(preview_disk_cache=True, preview_cache_folder=str(self.dir / "cache"),
                                              scan_enabled=True, scan_folders=[str(self.data)], scan_delay_ms=0)
            main.apply_representation(settings)
            self.assertIsNone(pc.active())
            main.start_background_work()                                  # the program runs (app.run)
            self.assertEqual(pc.active().folder, self.dir / "cache")
            self.assertTrue(wait_until(lambda: main.preview_scanner.status_text().startswith("Up to date")))
            self.assertTrue(pc.active().has(self.image, representation.current().thumbnail_filters,
                                            lookup_table(representation.current().palette_name()), 256))
            main.apply_representation(RepresentationSettings(preview_disk_cache=False))
            self.assertIsNone(pc.active())
            self.assertFalse(main.preview_scanner.running())
        finally:
            RepresentationSettings().save(main.settings)  # the next tests start from the defaults
            main._quitting = True
            main.close()
            main.deleteLater()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
            representation.set_current(RepresentationSettings())


if __name__ == "__main__":
    unittest.main()
