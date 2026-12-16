# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a vector "Copy to Clipboard" would put on the clipboard, without touching the user's clipboard."""

from __future__ import annotations

import struct
import sys

from PySide6 import QtGui

EMR_FILLPATH, EMR_STRETCHDIBITS, EMR_EXTTEXTOUTW, EMR_GRADIENTFILL = 62, 81, 84, 118


def emf_records(data: bytes) -> list[int]:
    """Record types of an Enhanced Metafile."""
    types, offset = [], 0
    while offset + 8 <= len(data):
        kind, size = struct.unpack_from("<II", data, offset)
        types.append(kind)
        offset += max(size, 8)
    return types


def _qt_svg() -> bytes:
    return bytes(QtGui.QGuiApplication.clipboard().mimeData().data("image/svg+xml"))


def captured_copy(copy) -> dict:
    """Run ``copy()`` (returns the format used); on Windows the metafile sent to the clipboard, on macOS what is
    written on the pasteboard (:func:`yispm.gui.clipboard.copy_on_mac`: the PDF, the SVG...) is caught before it gets
    there.  {"format", "svg" (bytes), "emf" (bytes, Windows only), "pdf" (bytes, macOS only)}."""
    if sys.platform == "darwin":
        from yispm.gui import macos

        written: dict = {}
        original = macos.set_pasteboard
        macos.set_pasteboard = lambda formats, objc=None: written.update(formats) or True
        try:
            fmt = copy()
        finally:
            macos.set_pasteboard = original
        if written:
            return {"format": fmt, "svg": written[macos.qt_type("image/svg+xml")], "pdf": written[macos.PDF_TYPE]}
        return {"format": fmt, "svg": _qt_svg()}  # (copied through Qt)
    if sys.platform != "win32":
        fmt = copy()
        return {"format": fmt, "svg": _qt_svg()}
    from yispm.gui import emf

    captured: dict = {}
    original = emf.set_clipboard
    emf.set_clipboard = lambda hwnd, data, extra=None: captured.update(emf=data, extra=extra or {})
    try:
        fmt = copy()
    finally:
        emf.set_clipboard = original
    return {"format": fmt, "emf": captured["emf"], "svg": captured["extra"]["image/svg+xml"]}
