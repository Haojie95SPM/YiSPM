# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of what the program asks of macOS itself (yispm.gui.macos; user's wish: the program runs on macOS too): its
name in the menu bar ("YiSPM", not "Python"), and Copy Vector Graphics as a PDF on the clipboard
(yispm.gui.clipboard.copy_on_mac).  No Mac here: a stand-in for macOS's Objective-C runtime (:class:`FakeMac`) answers
as macOS does, checks the C types of every message, and fails the test where macOS would end the program (an
Objective-C exception).  On Windows and Linux nothing of it runs."""

from __future__ import annotations

import contextlib
import ctypes
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtPdf, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm import APP_NAME  # noqa: E402
from yispm.gui import clipboard, macos, portable  # noqa: E402

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def on(system: str):
    """The program as on ``system`` ("darwin", "linux", "win32")."""
    return mock.patch.multiple(portable, WINDOWS=system == "win32", MAC=system == "darwin", LINUX=system == "linux")


class FakeDictionary:
    def __init__(self, entries: dict, mutable: bool):
        self.entries, self.mutable = entries, mutable


class FakeBoard:
    def __init__(self):
        self.items: dict[str, bytes] = {}
        self.changes = 0


class FakeMac(macos.Runtime):
    """macOS's Objective-C runtime as the program uses it: its objects are numbers standing for Python objects
    (classes, the bundle, NSStrings as str, NSData as bytes, the info dictionary, the pasteboard).  The answer types
    (``result``) and the argument types of the messages are checked: wrong C types would crash on a Mac."""

    CLASSES = ("NSBundle", "NSString", "NSData", "NSPasteboard", "NSDictionary", "NSMutableDictionary")
    RESULTS = {"isKindOfClass:": ctypes.c_bool, "UTF8String": ctypes.c_char_p, "setObject:forKey:": None,
               "clearContents": ctypes.c_long, "setData:forType:": ctypes.c_bool}

    def __init__(self, bundle_name: str | None = "Python", mutable: bool = True, refused: tuple[str, ...] = ()):
        self.objects: dict[int, object] = {}
        self.classes = {name: self._new(("class", name)) for name in self.CLASSES}
        self.bundle = self._new("bundle")
        self.info = FakeDictionary({} if bundle_name is None else {"CFBundleName": bundle_name}, mutable)
        self.info_id = self._new(self.info)
        self.board = FakeBoard()
        self.board_id = self._new(self.board)
        self.refused = refused
        self.sent: list[str] = []
        self.pools = 0

    def _new(self, obj) -> int:
        number = 1000 + len(self.objects)
        self.objects[number] = obj
        return number

    def cls(self, name: str) -> int | None:
        return self.classes.get(name)

    @contextlib.contextmanager
    def pool(self):
        self.pools += 1
        yield

    def send(self, receiver, selector: str, *args, argtypes=None, result=ctypes.c_void_p):
        if not receiver:
            raise OSError(f"Nothing to send {selector} to")
        assert result is self.RESULTS.get(selector, ctypes.c_void_p), f"{selector}: answer of the wrong C type"
        obj = self.objects[receiver]
        self.sent.append(selector)
        if selector == "isKindOfClass:":
            kind = self.objects[args[0]][1]
            if kind == "NSString":
                return isinstance(obj, str)
            if kind in ("NSDictionary", "NSMutableDictionary"):
                return isinstance(obj, FakeDictionary) and (obj.mutable or kind == "NSDictionary")
            return False
        if obj == ("class", "NSBundle") and selector == "mainBundle":
            return self.bundle
        if obj == "bundle" and selector == "infoDictionary":
            return self.info_id
        if obj == ("class", "NSString") and selector == "stringWithUTF8String:":
            assert isinstance(args[0], bytes)
            return self._new(args[0].decode("utf-8"))
        if isinstance(obj, str) and selector == "UTF8String":
            return obj.encode("utf-8")
        if isinstance(obj, FakeDictionary) and selector == "objectForKey:":
            value = obj.entries.get(self.objects[args[0]])
            return None if value is None else self._new(value)
        if isinstance(obj, FakeDictionary) and selector == "setObject:forKey:":
            assert obj.mutable, "an immutable dictionary changed: an Objective-C exception, the program's end"
            obj.entries[self.objects[args[1]]] = self.objects[args[0]]
            return None
        if obj == ("class", "NSData") and selector == "dataWithBytes:length:":
            assert list(argtypes) == [ctypes.c_char_p, ctypes.c_size_t], "the length is an NSUInteger"
            return self._new(bytes(args[0][:args[1]]))
        if obj == ("class", "NSPasteboard") and selector == "generalPasteboard":
            return self.board_id
        if isinstance(obj, FakeBoard) and selector == "clearContents":
            obj.items.clear()
            obj.changes += 1
            return obj.changes
        if isinstance(obj, FakeBoard) and selector == "setData:forType:":
            data, kind = self.objects[args[0]], self.objects[args[1]]
            assert isinstance(data, bytes) and isinstance(kind, str)
            if kind in self.refused:
                return False
            obj.items[kind] = data
            return True
        raise AssertionError(f"{selector} sent to {obj!r}: unrecognized, an Objective-C exception (the program's end)")


class MenuNameTests(unittest.TestCase):
    def test_python_renamed(self):
        mac = FakeMac("Python")
        with on("darwin"):
            self.assertTrue(macos.name_in_menu(APP_NAME, mac))
        self.assertEqual(mac.info.entries["CFBundleName"], "YiSPM")
        self.assertEqual(mac.pools, 1)

    def test_left_as_it_is(self):
        for mac, why in ((FakeMac("YiSPM"), "YiSPM.app: its own name already"),
                         (FakeMac(None), "a Python without Python.app: its program's name"),
                         (FakeMac("Python", mutable=False), "a description macOS does not let change")):
            with self.subTest(why), on("darwin"):
                self.assertFalse(macos.name_in_menu(APP_NAME, mac))
                self.assertNotIn("setObject:forKey:", mac.sent)

    def test_other_systems_and_no_runtime(self):
        untouched = mock.Mock(side_effect=AssertionError("macOS asked"))
        for system in ("win32", "linux"):
            with self.subTest(system), on(system), mock.patch.object(macos, "runtime", untouched):
                self.assertFalse(macos.name_in_menu(APP_NAME))
                self.assertFalse(macos.set_pasteboard({macos.PDF_TYPE: b"%PDF"}))
        with on("darwin"), mock.patch.object(macos, "_runtime", None), \
                mock.patch.object(macos, "LIBOBJC", "no-such-library-here.dylib"):
            self.assertFalse(macos.name_in_menu(APP_NAME))           # (no runtime: the program goes on as before)
            self.assertFalse(macos.set_pasteboard({macos.PDF_TYPE: b"%PDF"}))


class PasteboardTests(unittest.TestCase):
    def test_types(self):
        self.assertEqual(macos.qt_type(clipboard.WINDOW_MIME), "com.trolltech.anymime.application--x-yispm-window")
        self.assertEqual(macos.qt_type("image/svg+xml"), "com.trolltech.anymime.image--svg+xml")

    def test_written_in_place_of_the_clipboard(self):
        mac = FakeMac()
        mac.board.items["public.utf8-plain-text"] = b"before"
        with on("darwin"):
            self.assertTrue(macos.set_pasteboard({macos.PDF_TYPE: b"%PDF-1.4 a\x00b", macos.PNG_TYPE: PNG_MAGIC}, mac))
            self.assertEqual(mac.board.items, {macos.PDF_TYPE: b"%PDF-1.4 a\x00b", macos.PNG_TYPE: PNG_MAGIC})
            self.assertFalse(macos.set_pasteboard({}, mac))

    def test_refused_leaves_nothing(self):
        mac = FakeMac(refused=(macos.PNG_TYPE,))
        with on("darwin"):
            self.assertFalse(macos.set_pasteboard({macos.PDF_TYPE: b"%PDF", macos.PNG_TYPE: PNG_MAGIC}, mac))
        self.assertEqual(mac.board.items, {})


def pdf_document(data: bytes) -> QtPdf.QPdfDocument:
    buffer = QtCore.QBuffer()
    buffer.setData(QtCore.QByteArray(data))
    buffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
    document = QtPdf.QPdfDocument()
    document.load(buffer)
    document._buffer = buffer  # (read while the document lives)
    return document


class PdfTests(unittest.TestCase):
    def test_size_and_clip(self):
        """The page: the picture's size at 96 pixels per inch; each piece cut to its rectangle (a zoomed curve does not
        run over the axes)."""
        def paint(painter):
            painter.fillRect(QtCore.QRectF(0, 0, 100, 80), QtGui.QColor("red"))

        svg = clipboard.drawing_svg(paint, 100, 80)
        data = clipboard.pdf_from_svg_parts([(svg, QtCore.QRectF(10, 10, 30, 20))], 100, 80)
        self.assertTrue(data.startswith(b"%PDF"))
        document = pdf_document(data)
        self.assertEqual(document.pageCount(), 1)
        self.assertEqual(document.pagePointSize(0), QtCore.QSizeF(75, 60))       # 100 × 80 px at 96 per inch
        page = document.render(0, QtCore.QSize(100, 80))
        self.assertEqual(page.pixelColor(25, 20).red(), 255)                       # inside the rectangle
        self.assertEqual(page.pixelColor(25, 20).green(), 0)
        for x, y in ((5, 5), (60, 20), (25, 50)):                                  # outside: no red
            colour = page.pixelColor(x, y)
            self.assertFalse(colour.alpha() > 128 and colour.red() > 200 and colour.green() < 60, (x, y))


class MacCopyTests(unittest.TestCase):
    """Edit ▸ Copy Vector Graphics, Copy Scale Bar and the colour scale's copy as on macOS: a PDF, a bitmap, the window
    (Edit ▸ Paste) and the SVG under Qt's names — written on the clipboard itself."""

    def setUp(self):
        self.mac = FakeMac()
        patches = [on("darwin"), mock.patch.object(macos, "_runtime", self.mac)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.plot = pg.PlotWidget()
        self.plot.resize(300, 200)
        x = np.linspace(-1, 1, 50)
        self.plot.plot(x, x ** 2, pen="r")
        self.plot.show()
        self.addCleanup(self.plot.deleteLater)
        APP.processEvents()
        self.changes = []
        QtGui.QGuiApplication.clipboard().dataChanged.connect(self._changed)
        self.addCleanup(QtGui.QGuiApplication.clipboard().dataChanged.disconnect, self._changed)

    def _changed(self):
        self.changes.append(1)

    def check_board(self, window: bool):
        items = self.mac.board.items
        expected = {macos.PDF_TYPE, macos.PNG_TYPE, macos.qt_type("image/svg+xml")}
        self.assertEqual(set(items), expected | ({macos.qt_type(clipboard.WINDOW_MIME)} if window else set()))
        self.assertTrue(items[macos.PDF_TYPE].startswith(b"%PDF"))
        self.assertTrue(items[macos.PNG_TYPE].startswith(PNG_MAGIC))
        self.assertIn(b"<svg", items[macos.qt_type("image/svg+xml")])
        self.assertTrue(self.changes)  # (Edit ▸ Paste told: Qt did not see the change)
        return items

    def test_copy_vector(self):
        kind = clipboard.copy_vector(self.plot, self.plot, lambda: b"the window")
        self.assertEqual(kind, "PDF")
        items = self.check_board(window=True)
        self.assertEqual(items[macos.qt_type(clipboard.WINDOW_MIME)], b"the window")
        _parts, (width, height), _image = clipboard.view_vector(self.plot)
        page = pdf_document(items[macos.PDF_TYPE]).pagePointSize(0)  # (a PDF's page: whole points)
        self.assertAlmostEqual(page.width(), width * 0.75, delta=0.5)
        self.assertAlmostEqual(page.height(), height * 0.75, delta=0.5)

    def test_copy_scale_bar_and_drawing(self):
        bar = pg.TextItem("bar")
        self.plot.addItem(bar)
        self.assertEqual(clipboard.copy_scale_bar(self.plot, QtCore.QRect(0, 0, 60, 120), self.plot, bar,
                                                  lambda: b"w"), "PDF")
        self.check_board(window=True)
        self.assertEqual(pdf_document(self.mac.board.items[macos.PDF_TYPE]).pagePointSize(0), QtCore.QSizeF(45, 90))

        def paint(painter):
            painter.drawLine(0, 0, 40, 40)

        self.assertEqual(clipboard.copy_drawing(paint, 40, 40, self.plot), "PDF")
        self.check_board(window=False)

    def test_through_qt_when_refused(self):
        """The clipboard refused the PDF (or no runtime): the copy as before — SVG and a bitmap, through Qt."""
        self.mac.refused = (macos.PDF_TYPE,)
        self.assertEqual(clipboard.copy_vector(self.plot, self.plot, lambda: b"the window"), "SVG")
        content = QtGui.QGuiApplication.clipboard().mimeData()
        self.assertTrue(content.hasFormat("image/svg+xml") and content.hasImage())
        self.assertTrue(clipboard.has_window(content))


class MacTextTests(unittest.TestCase):
    def test_copy_items_say_pdf(self):
        """What the copy items do, as macOS shows them (PDF), translated in the manual's languages."""
        from yispm.gui import main_window
        from yispm.gui.manual import translation

        with on("darwin"):
            window = main_window.MainWindow(open_browser=False)
        self.addCleanup(window.deleteLater)
        tips = [action.statusTip() for action in (window.act_copy_vector, window.act_copy_vector_scale,
                                                  window.act_copy_scale_bar)]
        for tip in tips:
            self.assertIn("PDF", tip)
            self.assertNotIn("SVG", tip)
        for code in ("es", "zh_CN"):
            texts = translation.load(code).tips
            self.assertEqual([tip for tip in tips if not texts.get(tip)], [], code)


if __name__ == "__main__":
    unittest.main()
