# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the program's behaviour at the edges (the audit before publishing): damaged files, featureless frames,
formulas that would never end, files saved whole or not at all, sessions from another system, the cache folder,
the names Windows keeps for itself, palettes in capitals, settings of another shape."""

from __future__ import annotations

import json
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

import yispm.gui.routine_blocks  # noqa: E402,F401 (before routine_logic, as the program loads them)
from yispm.core import compat, serialize, session  # noqa: E402
from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import export, palettes, preview_cache  # noqa: E402
from yispm.gui.name_fields import NameFields  # noqa: E402
from yispm.gui.routine_logic import evaluate, formula  # noqa: E402
from yispm.io import _common, load_file, registry  # noqa: E402
from yispm.io import _tiff  # noqa: E402
from yispm.io.jpk import jpk  # noqa: E402
from yispm.io.wsxm import session as wsxm_session  # noqa: E402
from yispm.processing.drift import image_shift  # noqa: E402


def image(name: str = "scan") -> ImageData:
    z = np.add.outer(np.arange(8.0), np.arange(8.0))
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=1e-9, y_size=1e-9,
                     channels=[Channel(name="Z", unit="m", data=z)])


class LibraryVersionTests(unittest.TestCase):
    def test_trapezoid(self):
        self.assertAlmostEqual(compat.trapezoid([0.0, 1.0, 2.0], [0.0, 1.0, 2.0]), 2.0)
        if hasattr(np, "trapezoid"):  # (NumPy 2: its own; NumPy 1.x: trapz)
            self.assertIs(compat.trapezoid, np.trapezoid)


class DamagedFileTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def reader_raising(self, error: BaseException):
        class Broken(registry.FileReader):
            name = "Broken"
            patterns = ("*.broken",)

            @classmethod
            def sniff(cls, path, head):
                return 100 if path.suffix == ".broken" else 0

            def read(self, path):
                raise error
        return Broken

    def test_low_level_errors_reported_as_a_damaged_file(self):
        path = self.dir / "x.broken"
        path.write_bytes(b"data")
        for error in (struct.error("unpack_from requires a buffer of at least 18 bytes"), OverflowError("too large"),
                      EOFError("end"), MemoryError()):
            with self.subTest(error=type(error).__name__):
                with mock.patch.object(registry, "_READERS", [self.reader_raising(error)]):
                    with self.assertRaises(registry.ReaderError) as caught:
                        load_file(path)
                    self.assertTrue("damaged" in str(caught.exception))

    def test_size_of_a_damaged_header_refused(self):
        with self.assertRaises(registry.ReaderError):
            _common.fill_to_length(np.zeros(4), 10 ** 15)  # (8 PB: never tried)
        self.assertEqual(_common.fill_to_length(np.ones(2), 4).tolist()[:2], [1.0, 1.0])  # (an aborted scan: padded)

    def test_tiff_cut_short(self):
        for raw in (b"II*\x00\x08", b"II*\x00\x08\x00\x00\x00\x05\x00" + b"\x00" * 6):
            with self.subTest(raw=raw):
                with self.assertRaises(registry.ReaderError):
                    _tiff.read_tags(raw)
                with self.assertRaises(registry.ReaderError):
                    jpk.tiff_directories(raw) if len(raw) < 8 else jpk._strip_data(
                        raw, {256: (4, 4), 257: "text"}, "<")

    def test_jpk_tags_cut_short_give_what_is_there(self):
        raw = b"II*\x00\x08\x00\x00\x00\x05\x00" + b"\x00" * 6  # (5 entries announced, none complete)
        directories, order = jpk.tiff_directories(raw)
        self.assertEqual((directories, order), ([{}], "<"))


class FeaturelessFrameTests(unittest.TestCase):
    def test_nothing_to_align_on_stays(self):
        rng = np.random.default_rng(0)
        reference = rng.standard_normal((32, 32))
        for frame in (np.full((32, 32), 2.0), np.full((32, 32), np.nan), np.zeros((32, 32))):
            with self.subTest(frame=frame[0, 0]):
                self.assertEqual(image_shift(reference, frame), (0.0, 0.0))
                self.assertEqual(image_shift(frame, reference), (0.0, 0.0))

    def test_a_real_shift_still_found(self):
        reference = np.random.default_rng(1).standard_normal((64, 64)) * 1e-10 + 3e-9
        dy, dx = image_shift(reference, np.roll(reference, (3, -5), axis=(0, 1)))
        self.assertAlmostEqual(dy, 3.0, places=2)
        self.assertAlmostEqual(dx, -5.0, places=2)


class FormulaTests(unittest.TestCase):
    def value(self, text, values=None):
        values = values or {}
        return evaluate(formula(text, tuple(values)), values)

    def test_huge_powers_end_at_once(self):
        for text in ("9^9^9", "10^5000", "n^n^n"):
            with self.subTest(text=text):
                start = time.perf_counter()
                with self.assertRaises(OverflowError):
                    self.value(text, {"n": 9})
                self.assertLess(time.perf_counter() - start, 1.0)

    def test_small_powers_exact(self):
        self.assertEqual(self.value("2^10"), 1024)
        self.assertIsInstance(self.value("2^10"), int)
        self.assertEqual(self.value("2^-1"), 0.5)
        self.assertEqual(self.value("round(x, 2)", {"x": 1.23456}), 1.23)


class AtomicWriteTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_failure_keeps_the_file_saved_before(self):
        target = self.dir / "scan.yidata"
        target.write_bytes(b"saved before")
        with mock.patch.object(session.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                session.write_atomically(target, b"new")
        self.assertEqual(target.read_bytes(), b"saved before")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["scan.yidata"])  # (nothing left behind)

    def test_data_file_round_trip(self):
        target = self.dir / "scan.yidata"
        session.write_data_file(target, image(), {"colormap": "Default"})
        dataset, state = session.read_data_file(target)
        self.assertEqual((dataset.name, state), ("scan", {"colormap": "Default"}))


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_malformed_entries_do_not_stop_the_others(self):
        path = session.save_session(self.dir / "s", session.Session(windows=[
            session.SessionWindow(dataset=image("a"), geometry=(1, 2, 300, 200)),
            session.SessionWindow(dataset=image("b"))]))
        document = json.loads(path.read_text(encoding="utf-8"))
        document["windows"][0]["geometry"] = ["x", None]
        document["windows"].insert(1, "not a window")
        document["preview"] = {"data": "%%% not base64 %%%"}
        path.write_text(json.dumps(document), encoding="utf-8")
        loaded, errors = session.load_session(path)
        self.assertEqual([w.dataset.name for w in loaded.windows], ["a", "b"])
        self.assertIsNone(loaded.windows[0].geometry)
        self.assertEqual(len(errors), 1)

    def test_windows_path_read_on_linux_and_macos(self):
        with mock.patch.object(serialize.os, "sep", "/"):
            for text in (r"C:\Users\me\data\scan.sxm", r"\\server\share\data\scan.sxm"):
                with self.subTest(text=text):
                    path = serialize.portable_path(text)
                    self.assertEqual((path.name, path.parent.name), ("scan.sxm", "data"))

    def test_wsxm_documents_in_subfolders(self):
        (self.dir / "Set 1").mkdir()
        (self.dir / "Set 1" / "Scan.stp").write_bytes(b"x")
        for name in ("Set 1\\Scan.stp", "set 1/scan.STP", "Set 1/../Set 1/Scan.stp"):
            with self.subTest(name=name):
                found = wsxm_session._find(self.dir, name)
                self.assertIsNotNone(found)
                self.assertTrue(found.samefile(self.dir / "Set 1" / "Scan.stp"))
        self.assertIsNone(wsxm_session._find(self.dir, "Set 2\\Scan.stp"))


class ReservedNameTests(unittest.TestCase):
    def test_names_windows_keeps(self):
        cases = {"con": "con_", "NUL": "NUL_", "com1": "com1_", "LPT9": "LPT9_", "aux.backup": "aux_.backup",
                 "console": "console", "scan": "scan", "nul_": "nul_"}
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(session.not_reserved(name), expected)
        self.assertEqual(export.file_stem("CON.sxm"), "CON_")


class CacheFolderTests(unittest.TestCase):
    def test_only_its_own_folders_cleared(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "ab").mkdir()
        (folder / "ab" / "tmp123.part").write_bytes(b"x")
        (folder / "Documents").mkdir()
        (folder / "Documents" / "draft.part").write_bytes(b"x")
        (folder / "Empty folder of the user").mkdir()
        preview_cache.PreviewCache(folder).clear()
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["Documents", "Empty folder of the user"])
        self.assertTrue((folder / "Documents" / "draft.part").exists())

    def test_online_only_files(self):
        info = mock.Mock(st_flags=preview_cache.SF_DATALESS, st_file_attributes=0)
        self.assertTrue(preview_cache.online_only(info, "darwin"))     # (iCloud Drive: in the cloud only)
        self.assertFalse(preview_cache.online_only(info, "win32"))
        info = mock.Mock(st_flags=0, st_file_attributes=0x00400000)
        self.assertTrue(preview_cache.online_only(info, "win32"))      # (OneDrive: kept online)
        self.assertFalse(preview_cache.online_only(mock.Mock(spec=[]), "linux"))


class PaletteFolderTests(unittest.TestCase):
    def test_palettes_in_capitals_listed(self):
        folder = Path(tempfile.mkdtemp())
        source = next(palettes.BUNDLED_FOLDER.glob("*.lut"))
        (folder / "MINE.LUT").write_bytes(source.read_bytes())
        (folder / "other.lut").write_bytes(source.read_bytes())
        self.assertEqual(sorted(f.name for f in palettes.palette_files(folder)), ["MINE", "other"])


class SettingsShapeTests(unittest.TestCase):
    def test_name_fields_saved_as_a_list(self):
        self.assertEqual(NameFields.from_json("[1, 2, 3]"), NameFields())


if __name__ == "__main__":
    unittest.main()
