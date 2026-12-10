# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""What macOS offers and Qt does not, asked of macOS itself through its Objective-C runtime (``ctypes``: no package to
install) — as :mod:`.emf` asks Windows' graphics library (user's wish: the program runs on macOS too).

* :func:`name_in_menu` — the menu bar names the program "YiSPM".  Started from its source, the program runs as the
  Python.app of the Python installed, whose name ("Python") the menu bar showed.
* :func:`set_pasteboard` — Copy Vector Graphics puts a PDF on the clipboard (macOS: the "pasteboard"): macOS's vector
  graphics, which Keynote, Pages, PowerPoint, Word, Illustrator, Affinity... paste as such (Windows: an Enhanced
  Metafile).  Qt cannot: other programs see only the formats its clipboard has names for (texts, pictures...), and a
  PDF is not one of them.

Every function does nothing and returns False outside macOS, or when macOS does not answer as expected: the program
then goes on as before (the menu bar's "Python"; the vector copies as SVG and a bitmap, through Qt).  Each object is
checked before it is sent a message: a message macOS refused would end the program (an Objective-C exception).
"""

from __future__ import annotations

import contextlib
import ctypes

from . import portable

LIBOBJC = "/usr/lib/libobjc.A.dylib"
FRAMEWORKS = ("/System/Library/Frameworks/Foundation.framework/Foundation",    # NSBundle, NSString, NSData
              "/System/Library/Frameworks/AppKit.framework/AppKit")            # NSPasteboard
PDF_TYPE = "com.adobe.pdf"  # (NSPasteboardTypePDF)
PNG_TYPE = "public.png"     # (NSPasteboardTypePNG)
QT_TYPE_PREFIX = "com.trolltech.anymime."  # Qt's names on the pasteboard of the formats it has no name for
FAILURES = (OSError, AttributeError, TypeError, ValueError)  # (ctypes: no such library, function, argument...)


def qt_type(mime: str) -> str:
    """The pasteboard type under which Qt on macOS writes the format ``mime`` it has no name of its own for (e.g. the
    program's window, :data:`.clipboard.WINDOW_MIME`) — and reads it back as ``mime``: "/" written "--"."""
    return QT_TYPE_PREFIX + mime.replace("/", "--")


class Runtime:
    """The Objective-C runtime of macOS: classes, messages and the few objects the functions here need.  OSError when
    it cannot be loaded (not macOS)."""

    def __init__(self):
        self.lib = ctypes.CDLL(LIBOBJC)
        for framework in FRAMEWORKS:
            ctypes.CDLL(framework)
        for name, result, arguments in (("objc_getClass", ctypes.c_void_p, [ctypes.c_char_p]),
                                        ("sel_registerName", ctypes.c_void_p, [ctypes.c_char_p]),
                                        ("objc_autoreleasePoolPush", ctypes.c_void_p, []),
                                        ("objc_autoreleasePoolPop", None, [ctypes.c_void_p])):
            function = getattr(self.lib, name)
            function.restype, function.argtypes = result, arguments
        self._senders: dict = {}

    def cls(self, name: str) -> int | None:
        """The class ``name`` (None if macOS has none of that name)."""
        return self.lib.objc_getClass(name.encode("ascii"))

    def send(self, receiver: int | None, selector: str, *args, argtypes=None, result=ctypes.c_void_p):
        """``[receiver selector]`` with ``args`` — objects (int) and C strings (bytes), or of the ``argtypes`` given;
        the answer of type ``result`` (an object: int, or None for nil).  OSError if there is no ``receiver``."""
        if not receiver:
            raise OSError(f"Nothing to send {selector} to")
        if argtypes is None:
            argtypes = [ctypes.c_char_p if isinstance(arg, bytes) else ctypes.c_void_p for arg in args]
        key = (result, tuple(argtypes))
        sender = self._senders.get(key)
        if sender is None:  # (objc_msgSend called with the exact types of its arguments: required on Apple silicon)
            prototype = ctypes.CFUNCTYPE(result, ctypes.c_void_p, ctypes.c_void_p, *argtypes)
            sender = self._senders[key] = prototype(("objc_msgSend", self.lib))
        return sender(receiver, self.lib.sel_registerName(selector.encode("ascii")), *args)

    def string(self, text: str) -> int:
        """An NSString of ``text``."""
        made = self.send(self.cls("NSString"), "stringWithUTF8String:", text.encode("utf-8"))
        if not made:
            raise OSError("No NSString")
        return made

    def is_a(self, obj: int | None, class_name: str) -> bool:
        """Whether ``obj`` is an object of the class ``class_name`` (or of one derived from it)."""
        kind = self.cls(class_name)
        return bool(obj and kind and self.send(obj, "isKindOfClass:", kind, result=ctypes.c_bool))

    def text(self, obj: int | None) -> str | None:
        """The text of the NSString ``obj`` (None if it is not one)."""
        if not self.is_a(obj, "NSString"):
            return None
        raw = self.send(obj, "UTF8String", result=ctypes.c_char_p)
        return raw.decode("utf-8", "replace") if raw is not None else None

    def data(self, content: bytes) -> int:
        """An NSData holding a copy of ``content``."""
        made = self.send(self.cls("NSData"), "dataWithBytes:length:", content, len(content),
                         argtypes=[ctypes.c_char_p, ctypes.c_size_t])
        if not made:
            raise OSError("No NSData")
        return made

    @contextlib.contextmanager
    def pool(self):
        """The objects made meanwhile are freed at the end (those kept by macOS excepted: it holds its own)."""
        pool = self.lib.objc_autoreleasePoolPush()
        try:
            yield
        finally:
            self.lib.objc_autoreleasePoolPop(pool)


_runtime: Runtime | None = None


def runtime() -> Runtime:
    """The runtime, loaded at the first use.  OSError outside macOS."""
    global _runtime
    if _runtime is None:
        _runtime = Runtime()
    return _runtime


# ============================================================================================== the menu bar
def name_in_menu(name: str, objc: Runtime | None = None) -> bool:
    """macOS: ``name`` in the menu bar, in place of the name of the Python running the program ("Python": the
    ``CFBundleName`` of its Python.app) — changed in the program's copy of that application's description before the
    application is made (:func:`.app.run`): macOS takes the menu bar's name from it when the program starts, and Qt
    names the items About, Hide and Quit with it.  True if the name was changed; False elsewhere, when it is ``name``
    already (YiSPM.app, made by PyInstaller), or when the Python has no such name (the menu bar then shows the name of
    its program, e.g. "python3.12": left so)."""
    if not portable.MAC:
        return False
    try:
        objc = objc or runtime()
        with objc.pool():
            bundle = objc.send(objc.cls("NSBundle"), "mainBundle")
            info = objc.send(bundle, "infoDictionary")
            if not objc.is_a(info, "NSMutableDictionary"):
                return False
            key = objc.string("CFBundleName")
            current = objc.text(objc.send(info, "objectForKey:", key))
            if current is None or current == name:  # (read from Python.app's Info.plist: a description it may change)
                return False
            objc.send(info, "setObject:forKey:", objc.string(name), key, result=None)
            return objc.text(objc.send(info, "objectForKey:", key)) == name
    except FAILURES:
        return False


# ============================================================================================== the clipboard
def set_pasteboard(formats: dict[str, bytes], objc: Runtime | None = None) -> bool:
    """macOS: ``formats`` ({pasteboard type: content}, e.g. :data:`PDF_TYPE`, :data:`PNG_TYPE`, :func:`qt_type`) on
    the clipboard, in place of what it held.  True if every one was put there; False elsewhere or if the clipboard did
    not take them (it is then left empty: the caller copies through Qt)."""
    if not portable.MAC or not formats:
        return False
    try:
        objc = objc or runtime()
        with objc.pool():
            board = objc.send(objc.cls("NSPasteboard"), "generalPasteboard")
            objc.send(board, "clearContents", result=ctypes.c_long)
            for kind, content in formats.items():
                if not objc.send(board, "setData:forType:", objc.data(bytes(content)), objc.string(kind),
                                 result=ctypes.c_bool):
                    objc.send(board, "clearContents", result=ctypes.c_long)
                    return False
            return True
    except FAILURES:
        return False
