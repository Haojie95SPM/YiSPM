# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows Enhanced Metafiles (EMF) for "Copy Enhanced Metafile".

Qt cannot write EMF, but it writes SVG (QSvgGenerator).  This module replays
that SVG with the Windows GDI into an EMF, which most Windows
programs paste as a scalable vector picture (images inside the plot stay
bitmaps).  Only the SVG subset produced by QSvgGenerator is
handled: ``<g>`` with style attributes and ``matrix()`` transforms, ``rect``,
``path`` (M L H V C S Q Z), ``polyline``, ``polygon``, ``line``, ``circle``,
``ellipse``, ``text`` and ``image`` (base64 PNG).  A rectangle filled with a
vertical or horizontal ``linearGradient`` (a colour bar) becomes one GDI
gradient fill (one record: one shape); other shapes take the gradient's middle colour.

GDI has no transparency: semi-transparent lines are blended with white and
fills more transparent than 50 % are left out.  Windows only.

What lies outside a plot area is cut off in the drawing itself (:meth:`_Painter.draw_svg`'s ``clip``): lines and
fillings cut along its edge, pictures cropped.  The metafile's clipping alone is not enough: presentation programs
drop it (a PDF saved by a presentation program once the picture holds text, a picture taken apart with Ungroup), and
curves or a map's edges then ran over the axes.  Dashed lines are drawn dash by dash with a solid pen: with a dashed
pen of the metafile, presentation programs save the whole picture as a bitmap in a PDF.

:func:`set_clipboard` writes the Windows clipboard directly (a metafile
cannot go through Qt's clipboard, and data written this way stay available
after the program has quit).
"""

from __future__ import annotations

import base64
import ctypes
import math
import re
import time
import xml.etree.ElementTree as ET
from ctypes import wintypes

import numpy as np
from PySide6 import QtCore, QtGui

from .clipboard import GENERIC_FONTS  # (the fonts the pieces of a text line were joined in: joined_text_runs)

SCALE = 20  # logical units per SVG pixel (GDI coordinates are integers)
SVG_NS = "{http://www.w3.org/2000/svg}"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
INHERITED = ("fill", "fill-opacity", "fill-rule", "stroke", "stroke-opacity", "stroke-width",
             "stroke-dasharray", "stroke-linecap", "stroke-linejoin", "font-family", "font-size",
             "font-weight", "font-style")

# GDI constants
MM_ANISOTROPIC, HORZSIZE, VERTSIZE, HORZRES, VERTRES = 8, 4, 6, 8, 10
PS_GEOMETRIC, PS_SOLID = 0x10000, 0
PS_ENDCAP = {"round": 0x0, "square": 0x100, "butt": 0x200}
PS_JOIN = {"round": 0x0, "bevel": 0x1000, "miter": 0x2000}
BS_SOLID, NULL_BRUSH, NULL_PEN = 0, 5, 8
ALTERNATE, WINDING, TRANSPARENT = 1, 2, 1
TA_BASELINE, COLORONCOLOR, DIB_RGB_COLORS, SRCCOPY, BI_RGB = 24, 3, 0, 0x00CC0020, 0
CF_DIB, CF_UNICODETEXT, CF_ENHMETAFILE, GMEM_MOVEABLE = 8, 13, 14, 0x0002


class LOGBRUSH(ctypes.Structure):
    _fields_ = [("lbStyle", wintypes.UINT), ("lbColor", wintypes.DWORD), ("lbHatch", ctypes.c_size_t)]


class TRIVERTEX(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("Red", wintypes.USHORT), ("Green", wintypes.USHORT),
                ("Blue", wintypes.USHORT), ("Alpha", wintypes.USHORT)]


class GRADIENT_RECT(ctypes.Structure):  # noqa: N801 (Windows name)
    _fields_ = [("UpperLeft", wintypes.ULONG), ("LowerRight", wintypes.ULONG)]


GRADIENT_FILL_RECT_H, GRADIENT_FILL_RECT_V = 0, 1


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def _api():
    """Load gdi32/user32/kernel32 with explicit signatures (handles are 64-bit)."""
    gdi, user, kernel = ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    H, I, B, U, P = wintypes.HANDLE, ctypes.c_int, wintypes.BOOL, wintypes.UINT, ctypes.c_void_p
    signatures = {
        (gdi, "CreateEnhMetaFileW"): (H, [H, wintypes.LPCWSTR, ctypes.POINTER(wintypes.RECT), wintypes.LPCWSTR]),
        (gdi, "CloseEnhMetaFile"): (H, [H]),
        (gdi, "DeleteEnhMetaFile"): (B, [H]),
        (gdi, "GetEnhMetaFileBits"): (U, [H, U, P]),
        (gdi, "SetEnhMetaFileBits"): (H, [U, ctypes.c_char_p]),
        (gdi, "GetDeviceCaps"): (I, [H, I]),
        (gdi, "SetMapMode"): (I, [H, I]),
        (gdi, "SetWindowExtEx"): (B, [H, I, I, P]),
        (gdi, "SetViewportExtEx"): (B, [H, I, I, P]),
        (gdi, "ExtCreatePen"): (H, [wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(LOGBRUSH), wintypes.DWORD, P]),
        (gdi, "CreateSolidBrush"): (H, [wintypes.DWORD]),
        (gdi, "GetStockObject"): (H, [I]),
        (gdi, "SelectObject"): (H, [H, H]),
        (gdi, "DeleteObject"): (B, [H]),
        (gdi, "SetPolyFillMode"): (I, [H, I]),
        (gdi, "BeginPath"): (B, [H]),
        (gdi, "EndPath"): (B, [H]),
        (gdi, "CloseFigure"): (B, [H]),
        (gdi, "MoveToEx"): (B, [H, I, I, P]),
        (gdi, "LineTo"): (B, [H, I, I]),
        (gdi, "PolyBezierTo"): (B, [H, P, wintypes.DWORD]),
        (gdi, "StrokePath"): (B, [H]),
        (gdi, "FillPath"): (B, [H]),
        (gdi, "StrokeAndFillPath"): (B, [H]),
        (gdi, "CreateFontW"): (H, [I, I, I, I, I, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                   wintypes.DWORD, wintypes.LPCWSTR]),
        (gdi, "SetTextColor"): (wintypes.DWORD, [H, wintypes.DWORD]),
        (gdi, "SetBkMode"): (I, [H, I]),
        (gdi, "SetTextAlign"): (U, [H, U]),
        (gdi, "ExtTextOutW"): (B, [H, I, I, U, P, wintypes.LPCWSTR, U, P]),
        (gdi, "SetStretchBltMode"): (I, [H, I]),
        (gdi, "StretchDIBits"): (I, [H, I, I, I, I, I, I, I, I, P, P, U, wintypes.DWORD]),
        (gdi, "SaveDC"): (I, [H]),
        (gdi, "RestoreDC"): (B, [H, I]),
        (gdi, "IntersectClipRect"): (I, [H, I, I, I, I]),
        (gdi, "GdiGradientFill"): (B, [H, ctypes.POINTER(TRIVERTEX), wintypes.ULONG, P, wintypes.ULONG,
                                       wintypes.ULONG]),
        (user, "OpenClipboard"): (B, [H]),
        (user, "EmptyClipboard"): (B, []),
        (user, "SetClipboardData"): (H, [U, H]),
        (user, "CloseClipboard"): (B, []),
        (user, "RegisterClipboardFormatW"): (U, [wintypes.LPCWSTR]),
        (user, "IsClipboardFormatAvailable"): (B, [U]),
        (kernel, "GlobalAlloc"): (H, [U, ctypes.c_size_t]),
        (kernel, "GlobalLock"): (P, [H]),
        (kernel, "GlobalUnlock"): (B, [H]),
        (kernel, "GlobalFree"): (H, [H]),
    }
    for (dll, name), (restype, argtypes) in signatures.items():
        function = getattr(dll, name)
        function.restype, function.argtypes = restype, argtypes
    return gdi, user, kernel


_DLLS = None


def _dlls():
    """(gdi32, user32, kernel32), loaded once."""
    global _DLLS
    if _DLLS is None:
        _DLLS = _api()
    return _DLLS


# ------------------------------------------------------------------ helpers
Matrix = tuple[float, float, float, float, float, float]  # SVG matrix(a, b, c, d, e, f)
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _multiply(m: Matrix, n: Matrix) -> Matrix:
    """m · n (apply n first)."""
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (a * a2 + c * b2, b * a2 + d * b2, a * c2 + c * d2, b * c2 + d * d2,
            a * e2 + c * f2 + e, b * e2 + d * f2 + f)


def _parse_transform(text: str | None) -> Matrix:
    result = IDENTITY
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = [float(x) for x in re.split(r"[\s,]+", args.strip()) if x]
        if name == "matrix" and len(v) == 6:
            m = tuple(v)
        elif name == "translate":
            m = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            m = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate":
            r = math.radians(v[0])
            m = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
        else:
            continue
        result = _multiply(result, m)
    return result


COORDINATE_LIMIT = 2 ** 26  # GDI coordinates are 32-bit integers; clamp far-away points


def _apply_exact(m: Matrix, x: float, y: float) -> tuple[float, float]:
    """The point (x, y) of the SVG in the metafile's logical units, not rounded."""
    a, b, c, d, e, f = m
    return (min(max((a * x + c * y + e) * SCALE, -COORDINATE_LIMIT), COORDINATE_LIMIT),
            min(max((b * x + d * y + f) * SCALE, -COORDINATE_LIMIT), COORDINATE_LIMIT))


def _apply(m: Matrix, x: float, y: float) -> tuple[int, int]:
    px, py = _apply_exact(m, x, y)
    return round(px), round(py)


def _color(text: str | None, opacity: float = 1.0) -> int | None:
    """SVG colour -> GDI COLORREF (0x00BBGGRR), blended with white for transparency."""
    if not text or text == "none":
        return None
    color = QtGui.QColor(text)
    if not color.isValid():
        return None
    r, g, b = (round(v * opacity + 255 * (1 - opacity)) for v in (color.red(), color.green(), color.blue()))
    return r | (g << 8) | (b << 16)


def _number(text: str | None, default: float = 0.0) -> float:
    try:
        return float(re.match(r"\s*([-+]?[\d.]+(?:[eE][-+]?\d+)?)", text).group(1))
    except (TypeError, AttributeError, ValueError):
        return default


def _gradient_stops(gradient) -> list[tuple[float, tuple[int, int, int]]]:
    """(offset 0…1, (r, g, b)) of a ``<linearGradient>``'s stops, transparency blended with white; the
    offsets never decrease (as SVG renders them)."""
    stops, last = [], 0.0
    for stop in gradient.iter(f"{SVG_NS}stop"):
        styles = dict(item.split(":", 1) for item in (stop.get("style") or "").split(";") if ":" in item)
        styles = {k.strip(): v.strip() for k, v in styles.items()}
        text = stop.get("offset", "0").strip()
        offset = _number(text[:-1]) / 100 if text.endswith("%") else _number(text)
        last = min(max(offset, last), 1.0)
        colour = _color(stop.get("stop-color") or styles.get("stop-color") or "#000000",
                        _number(stop.get("stop-opacity") or styles.get("stop-opacity"), 1.0))
        if colour is not None:
            stops.append((last, (colour & 0xFF, (colour >> 8) & 0xFF, (colour >> 16) & 0xFF)))
    return stops


def _middle_colour(gradient) -> str:
    """The colour half-way along a gradient ("none" without one): to fill a shape GDI cannot shade."""
    stops = _gradient_stops(gradient) if gradient is not None else []
    if not stops:
        return "none"
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t0 <= 0.5 <= t1:
            u = 0.0 if t1 == t0 else (0.5 - t0) / (t1 - t0)
            r, g, b = (round(a + (b - a) * u) for a, b in zip(c0, c1))
            return f"#{r:02x}{g:02x}{b:02x}"
    r, g, b = stops[0][1] if stops[0][0] > 0.5 else stops[-1][1]
    return f"#{r:02x}{g:02x}{b:02x}"


_PATH_TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_ARGUMENTS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def _path_segments(d: str) -> list[tuple]:
    """Parse SVG path data into absolute ('M', x, y), ('L', x, y), ('C', x1, y1, x2, y2, x, y), ('Z',).

    Arcs (A) and smooth quadratics (T) are drawn as straight lines (Qt does not write them).
    """
    tokens = _PATH_TOKEN.findall(d)
    segments: list[tuple] = []
    x = y = start_x = start_y = 0.0
    last_control = None
    command, i = None, 0
    while i < len(tokens):
        if tokens[i].isalpha():
            command, i = tokens[i], i + 1
        cmd = (command or "").upper()
        if cmd not in _ARGUMENTS:
            break
        if cmd == "Z":
            segments.append(("Z",))
            x, y, last_control = start_x, start_y, None
            command = None  # numbers after Z without a new command letter are invalid
            continue
        n = _ARGUMENTS[cmd]
        try:
            v = [float(t) for t in tokens[i:i + n]]
        except ValueError:  # a command letter where a number was expected
            break
        if len(v) < n:
            break
        i += n
        dx, dy = (x, y) if command.islower() else (0.0, 0.0)
        if cmd == "M":
            x, y = v[0] + dx, v[1] + dy
            start_x, start_y = x, y
            segments.append(("M", x, y))
            command = "l" if command.islower() else "L"  # further pairs are line-tos
        elif cmd in ("L", "T"):
            x, y = v[0] + dx, v[1] + dy
            segments.append(("L", x, y))
        elif cmd == "H":
            x = v[0] + dx
            segments.append(("L", x, y))
        elif cmd == "V":
            y = v[0] + dy
            segments.append(("L", x, y))
        elif cmd == "A":
            x, y = v[5] + dx, v[6] + dy
            segments.append(("L", x, y))
        elif cmd == "C":
            c = (v[0] + dx, v[1] + dy, v[2] + dx, v[3] + dy, v[4] + dx, v[5] + dy)
            segments.append(("C", *c))
            last_control, x, y = (c[2], c[3]), c[4], c[5]
            continue
        elif cmd == "S":
            x1, y1 = (2 * x - last_control[0], 2 * y - last_control[1]) if last_control else (x, y)
            c = (x1, y1, v[0] + dx, v[1] + dy, v[2] + dx, v[3] + dy)
            segments.append(("C", *c))
            last_control, x, y = (c[2], c[3]), c[4], c[5]
            continue
        elif cmd == "Q":  # quadratic -> cubic Bézier
            qx, qy, px, py = v[0] + dx, v[1] + dy, v[2] + dx, v[3] + dy
            segments.append(("C", x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y),
                             px + 2 / 3 * (qx - px), py + 2 / 3 * (qy - py), px, py))
            x, y = px, py
        last_control = None
    return segments


def _ellipse_path(cx: float, cy: float, rx: float, ry: float) -> str:
    k = 0.5522847498  # cubic Bézier approximation of a quarter circle
    return (f"M{cx + rx},{cy} C{cx + rx},{cy + k * ry} {cx + k * rx},{cy + ry} {cx},{cy + ry} "
            f"C{cx - k * rx},{cy + ry} {cx - rx},{cy + k * ry} {cx - rx},{cy} "
            f"C{cx - rx},{cy - k * ry} {cx - k * rx},{cy - ry} {cx},{cy - ry} "
            f"C{cx + k * rx},{cy - ry} {cx + rx},{cy - k * ry} {cx + rx},{cy} Z")


# ------------------------------------------------------------------ clipping
Point = tuple[float, float]
Rect = tuple[float, float, float, float]  # left, top, right, bottom (logical units)
# A picture cut by a plot area's edge: its pixels repeated until they are at most half a screen pixel large (logical
# units), so that the cut falls within a quarter of a pixel of a pixel boundary; and at most this many pixels a side
MAX_PIXEL = SCALE / 2
MAX_CUT_SIDE = 8192


def _inside(point: Point, rect: Rect, slack: float = 0.5) -> bool:
    x, y = point
    return rect[0] - slack <= x <= rect[2] + slack and rect[1] - slack <= y <= rect[3] + slack


def _figures(segments: list[tuple], m: Matrix) -> list[tuple[list[tuple], bool]]:
    """The figures (subpaths) of :func:`_path_segments` in logical units, not rounded: ``(items, closed)``, the first
    item ``("M", point)``, the others ``("L", point)`` or ``("C", control, control, point)``."""
    figures: list[list] = []
    start = None
    for segment in segments:
        kind = segment[0]
        if kind == "Z":
            if figures:
                figures[-1][1] = True
            continue
        if kind == "M":
            start = _apply_exact(m, segment[1], segment[2])
            figures.append([[("M", start)], False])
            continue
        if not figures or figures[-1][1]:  # (a line on after Z: from the start of the figure closed)
            figures.append([[("M", start if start is not None else _apply_exact(m, 0.0, 0.0))], False])
        figures[-1][0].append((kind, *(_apply_exact(m, segment[k], segment[k + 1])
                                       for k in range(1, len(segment), 2))))
    return [(items, closed) for items, closed in figures if len(items) > 1]


def _flattened(items: list[tuple]) -> list[Point]:
    """The points of a figure of :func:`_figures`, its Bézier curves as straight lines about 2 pixels long."""
    points = [items[0][1]]
    for item in items[1:]:
        if item[0] != "C":
            points.append(item[1])
            continue
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = points[-1], item[1], item[2], item[3]
        length = math.dist((x0, y0), (x1, y1)) + math.dist((x1, y1), (x2, y2)) + math.dist((x2, y2), (x3, y3))
        steps = min(256, max(4, math.ceil(length / (2 * SCALE))))
        for k in range(1, steps + 1):
            t = k / steps
            u = 1 - t
            points.append((u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3,
                           u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3))
    return points


def _clip_segment(p: Point, q: Point, rect: Rect) -> tuple[float, float] | None:
    """The part of the segment from p to q inside ``rect``: (t0, t1) along it (0 … 1); None if it misses it."""
    (px, py), (qx, qy) = p, q
    dx, dy = qx - px, qy - py
    t0, t1 = 0.0, 1.0
    for denominator, numerator in ((-dx, px - rect[0]), (dx, rect[2] - px), (-dy, py - rect[1]), (dy, rect[3] - py)):
        if denominator == 0:
            if numerator < 0:
                return None
        elif denominator < 0:
            t0 = max(t0, numerator / denominator)
        else:
            t1 = min(t1, numerator / denominator)
    return (t0, t1) if t0 <= t1 else None


def _clip_polyline(points: list[Point], rect: Rect) -> list[list[Point]]:
    """The parts inside ``rect`` of the line through ``points`` (the points kept are the same objects)."""
    pieces: list[list[Point]] = []
    current = None
    for p, q in zip(points, points[1:]):
        cut = _clip_segment(p, q, rect)
        if cut is None:
            current = None
            continue
        t0, t1 = cut
        if current is None or t0 > 0:
            current = [p if t0 == 0 else (p[0] + t0 * (q[0] - p[0]), p[1] + t0 * (q[1] - p[1]))]
            pieces.append(current)
        current.append(q if t1 == 1 else (p[0] + t1 * (q[0] - p[0]), p[1] + t1 * (q[1] - p[1])))
        if t1 < 1:
            current = None
    return pieces


def _clip_polygon(points: list[Point], rect: Rect) -> list[Point]:
    """The part of the polygon ``points`` inside ``rect`` (Sutherland–Hodgman: edges along the rectangle where the
    polygon goes out of it)."""
    left, top, right, bottom = rect

    def at_x(p: Point, q: Point, x: float) -> Point:
        return x, p[1] + (x - p[0]) / (q[0] - p[0]) * (q[1] - p[1])

    def at_y(p: Point, q: Point, y: float) -> Point:
        return p[0] + (y - p[1]) / (q[1] - p[1]) * (q[0] - p[0]), y

    sides = ((lambda p: p[0] >= left, lambda p, q: at_x(p, q, left)),
             (lambda p: p[0] <= right, lambda p, q: at_x(p, q, right)),
             (lambda p: p[1] >= top, lambda p, q: at_y(p, q, top)),
             (lambda p: p[1] <= bottom, lambda p, q: at_y(p, q, bottom)))
    for inside, crossing in sides:
        if not points:
            break
        kept, previous = [], points[-1]
        for point in points:
            if inside(point):
                if not inside(previous):
                    kept.append(crossing(previous, point))
                kept.append(point)
            elif inside(previous):
                kept.append(crossing(previous, point))
            previous = point
        points = kept
    return points


def _lengthened(points: list[Point], length: float) -> list[Point]:
    """An open line ``length`` longer at both ends: its square ends drawn as flat ones."""
    def beyond(end: Point, before: Point | None) -> Point:
        if before is None:
            return end
        dx, dy = end[0] - before[0], end[1] - before[1]
        norm = math.hypot(dx, dy)
        return end[0] + dx / norm * length, end[1] + dy / norm * length

    first = next((p for p in points[1:] if p != points[0]), None)
    if first is None:  # (a dot)
        return points
    last = next(p for p in reversed(points[:-1]) if p != points[-1])
    return [beyond(points[0], first), *points[1:-1], beyond(points[-1], last)]


def _dash_pieces(figures: list[tuple[list[Point], bool]], pattern: list[float],
                 offset: float = 0.0) -> list[tuple[list[Point], bool]]:
    """The dashes of the lines of ``figures`` (``(points, closed)``) as open lines ``(points, False)``: ``pattern``
    the lengths of the dashes and the gaps between them (repeated; an odd number of them: twice), from ``offset``
    along it at the start of each figure."""
    if len(pattern) % 2:
        pattern = pattern * 2
    period = sum(pattern)
    pieces: list[list[Point]] = []
    for points, closed in figures:
        if closed and points[-1] != points[0]:
            points = [*points, points[0]]
        k, left = 0, pattern[0]
        position = offset % period
        while position >= left:  # (where the pattern starts: part of it already done)
            position -= left
            k = (k + 1) % len(pattern)
            left = pattern[k]
        left -= position
        current = [points[0]] if k % 2 == 0 else None
        for p, q in zip(points, points[1:]):
            length, done = math.dist(p, q), 0.0
            while length - done > left:
                done += left
                t = done / length
                point = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
                if current is not None:  # a dash ends
                    current.append(point)
                    pieces.append(current)
                    current = None
                else:  # a gap ends
                    current = [point]
                k = (k + 1) % len(pattern)
                left = pattern[k]
            left -= length - done
            if current is not None:
                current.append(q)
        if current is not None and len(current) > 1:
            pieces.append(current)
    return [(piece, False) for piece in pieces]


def _clipped_lines(figures: list[tuple[list[Point], bool]], rect: Rect) -> list[tuple[list[Point], bool]]:
    """The lines of ``figures`` (``(points, closed)``) inside ``rect``, as ``(points, closed)``: a figure cut by the
    edge in open pieces ending on it."""
    lines = []
    for points, closed in figures:
        if closed and points[-1] != points[0]:
            points = [*points, points[0]]
        if all(_inside(point, rect, 0.0) for point in points):
            lines.append((points, closed))
            continue
        pieces = _clip_polyline(points, rect)
        if closed and len(pieces) > 1 and pieces[0][0] is points[0] and pieces[-1][-1] is points[-1]:
            pieces[0] = pieces.pop() + pieces[0][1:]  # (one line through the figure's start)
        lines += [(piece, False) for piece in pieces]
    return lines


def _cut_picture(image: QtGui.QImage, x0: float, y0: float, x1: float, y1: float,
                 rect: Rect) -> tuple[QtGui.QImage | None, Rect | None] | None:
    """The part inside ``rect`` of ``image`` drawn from (x0, y0) to (x1, y1) (logical units; reversed: mirrored):
    ``(picture, (left, top, right, bottom))``, the picture upright, to be drawn stretched over that rectangle.
    ``None`` if the picture lies inside ``rect`` (drawn whole), ``(None, None)`` if it lies outside.

    The picture is cut between its pixels, each one repeated (2 × 2, 3 × 3… as needed) until it is at most
    :data:`MAX_PIXEL` large: its pixels stay sharp, at their places within a quarter of a screen pixel."""
    left, right = sorted((x0, x1))
    top, bottom = sorted((y0, y1))
    if left >= rect[0] - 0.5 and top >= rect[1] - 0.5 and right <= rect[2] + 0.5 and bottom <= rect[3] + 0.5:
        return None
    shown = (max(left, rect[0]), max(top, rect[1]), min(right, rect[2]), min(bottom, rect[3]))
    if shown[2] - shown[0] < 1 or shown[3] - shown[1] < 1 or image.isNull():
        return None, None

    def kept(start: float, end: float, low: float, high: float, count: int) -> np.ndarray:
        """Which of the ``count`` pixels from ``start`` to ``end`` fill ``low`` … ``high`` (repeated as needed)."""
        size = (end - start) / count
        repeat = max(1, math.ceil(size / MAX_PIXEL))
        repeat = max(1, min(repeat, math.floor(MAX_CUT_SIDE * size / (high - low))))
        step = size / repeat
        first = min(max(round((low - start) / step), 0), count * repeat - 1)
        last = min(max(round((high - start) / step), first + 1), count * repeat)
        return np.arange(first, last) // repeat

    picture = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32)
    cols, rows = picture.width(), picture.height()
    pixels = np.frombuffer(picture.constBits(), np.uint8).reshape(rows, picture.bytesPerLine())
    pixels = pixels[:, :4 * cols].reshape(rows, cols, 4)
    if x1 < x0:
        pixels = pixels[:, ::-1]
    if y1 < y0:
        pixels = pixels[::-1]
    pixels = np.ascontiguousarray(pixels[kept(top, bottom, shown[1], shown[3], rows)]
                                  [:, kept(left, right, shown[0], shown[2], cols)])
    height, width = pixels.shape[:2]
    cut = QtGui.QImage(pixels.tobytes(), width, height, 4 * width, QtGui.QImage.Format.Format_ARGB32).copy()
    return cut, shown


# ------------------------------------------------------------------ drawing
class _Painter:
    """Draws SVG elements on a metafile device context."""

    def __init__(self, hdc):
        self.gdi = _dlls()[0]
        self.hdc = hdc
        self.gradients: dict[str, ET.Element] = {}
        self.clip: Rect | None = None

    def draw_svg(self, svg: bytes, clip: Rect | None = None) -> None:
        """Draw ``svg``; ``clip`` (left, top, right, bottom in logical units): only what lies inside it — lines and
        fillings cut along its edges, pictures cropped (texts are left as they are)."""
        root = ET.fromstring(svg)
        self.gradients = {g.get("id"): g for g in root.iter(f"{SVG_NS}linearGradient") if g.get("id")}
        self.clip = clip
        try:
            self._draw_children(root, {}, IDENTITY)
        finally:
            self.clip = None

    def _draw_children(self, node, style: dict, matrix: Matrix) -> None:
        for child in node:
            tag = child.tag.replace(SVG_NS, "")
            child_style = dict(style)
            child_style.update({k: v for k, v in child.attrib.items() if k in INHERITED})
            child_matrix = _multiply(matrix, _parse_transform(child.get("transform")))
            if tag == "g":
                self._draw_children(child, child_style, child_matrix)
            elif tag in ("title", "desc", "defs"):
                continue
            elif tag == "image":
                self._image(child, child_matrix)
            elif tag == "text":
                self._text(child, child_style, child_matrix)
            else:
                self._shape(tag, child, child_style, child_matrix)

    # -- shapes
    def _shape(self, tag: str, el, style: dict, m: Matrix) -> None:
        f = lambda name: _number(el.get(name))  # noqa: E731
        if tag == "rect":
            x, y, w, h = f("x"), f("y"), f("width"), f("height")
            d = f"M{x},{y} L{x + w},{y} L{x + w},{y + h} L{x},{y + h} Z"
        elif tag == "path":
            d = el.get("d", "")
        elif tag in ("polyline", "polygon"):
            points = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", el.get("points", ""))
            pairs = [f"{points[k]},{points[k + 1]}" for k in range(0, len(points) - 1, 2)]
            if not pairs:
                return
            d = "M" + " L".join(pairs) + (" Z" if tag == "polygon" else "")
        elif tag == "line":
            d = f"M{f('x1')},{f('y1')} L{f('x2')},{f('y2')}"
        elif tag in ("circle", "ellipse"):
            rx = f("r") if tag == "circle" else f("rx")
            ry = f("r") if tag == "circle" else f("ry")
            d = _ellipse_path(f("cx"), f("cy"), rx, ry)
        else:
            return
        fill = el.get("fill", style.get("fill")) or ""
        style = style if el.get("fill") is None else {**style, "fill": fill}
        filled = tag != "polyline" and tag != "line" and fill != "none"
        if filled and fill.startswith("url("):  # a gradient (e.g. a colour bar)
            gradient = self.gradients.get(fill.split("#", 1)[-1].rstrip(") ").strip())
            if gradient is not None and tag == "rect" and self._gradient_rect(gradient, f("x"), f("y"),
                                                                                f("width"), f("height"), m):
                filled = False  # drawn; its outline, if any, below
            else:  # other shapes: one colour, the gradient's middle one (GDI fills with one colour)
                style = {**style, "fill": _middle_colour(gradient)}
        self._path(d, style, m, filled, el.get("vector-effect") == "non-scaling-stroke")

    def _gradient_rect(self, gradient, x: float, y: float, w: float, h: float, m: Matrix) -> bool:
        """A rectangle filled with a vertical or horizontal linear gradient, as one GDI gradient fill: one
        record of the metafile (one shape in a presentation or drawing program), one band per pair of stops.
        False if the gradient or the transform is not of that kind (the caller fills with one colour)."""
        if gradient.get("gradientTransform") or m[1] or m[2] or not m[0] or not m[3] or w <= 0 or h <= 0:
            return False
        stops = _gradient_stops(gradient)
        if not stops:
            return False
        if gradient.get("gradientUnits") == "userSpaceOnUse":
            x1, y1, x2, y2 = (_number(gradient.get(k), d) for k, d in (("x1", 0), ("y1", 0), ("x2", 0), ("y2", 0)))
        else:  # fractions of the shape's box (the SVG default)
            fx1, fy1, fx2, fy2 = (_number(gradient.get(k), d) for k, d in (("x1", 0), ("y1", 0), ("x2", 1), ("y2", 0)))
            x1, y1, x2, y2 = x + fx1 * w, y + fy1 * h, x + fx2 * w, y + fy2 * h
        if self.clip is not None:  # only the part inside the plot area (the colours where they were)
            (ax, ay), (bx, by) = _apply_exact(m, x, y), _apply_exact(m, x + w, y + h)
            box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
            if not (_inside(box[:2], self.clip) and _inside(box[2:], self.clip)):
                c = self.clip
                left, top, right, bottom = max(box[0], c[0]), max(box[1], c[1]), min(box[2], c[2]), min(box[3], c[3])
                if right - left < 1 or bottom - top < 1:
                    return True  # (nothing of it in the plot area)
                ux0, ux1 = sorted(((v / SCALE - m[4]) / m[0] for v in (left, right)))
                uy0, uy1 = sorted(((v / SCALE - m[5]) / m[3] for v in (top, bottom)))
                x, y, w, h = ux0, uy0, ux1 - ux0, uy1 - uy0
        if x1 == x2 and y1 != y2:
            start, end, low, high, vertical = y1, y2, y, y + h, True
        elif y1 == y2 and x1 != x2:
            start, end, low, high, vertical = x1, x2, x, x + w, False
        else:
            return False
        points = [(start + offset * (end - start), colour) for offset, colour in stops]
        if end < start:  # (kept in order: two stops at one place make a sharp edge)
            points.reverse()

        def colour_at(t: float) -> tuple[int, int, int]:
            if t <= points[0][0]:
                return points[0][1]
            for (t0, c0), (t1, c1) in zip(points, points[1:]):
                if t0 <= t <= t1:
                    if t1 == t0:
                        return c1
                    u = (t - t0) / (t1 - t0)
                    return tuple(round(a + (b - a) * u) for a, b in zip(c0, c1))
            return points[-1][1]

        bands = [(low, colour_at(low))] + [p for p in points if low < p[0] < high] + [(high, colour_at(high))]
        vertices, mesh = [], []
        for (t0, c0), (t1, c1) in zip(bands, bands[1:]):
            (ax, ay), (bx, by) = ((_apply(m, x, t0), _apply(m, x + w, t1)) if vertical
                                  else (_apply(m, t0, y), _apply(m, t1, y + h)))
            if (by if vertical else bx) == (ay if vertical else ax):
                continue  # (a sharp edge: no band)
            if (vertical and by < ay) or (not vertical and bx < ax):  # the first vertex: top / left
                (ax, ay, c0), (bx, by, c1) = (bx, by, c1), (ax, ay, c0)
            left, right, top, bottom = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
            first = (left, top) if vertical else (ax, top)
            second = (right, bottom) if vertical else (bx, bottom)
            mesh.append(GRADIENT_RECT(len(vertices), len(vertices) + 1))
            vertices += [TRIVERTEX(first[0], first[1], c0[0] << 8, c0[1] << 8, c0[2] << 8, 0),
                         TRIVERTEX(second[0], second[1], c1[0] << 8, c1[1] << 8, c1[2] << 8, 0)]
        if not mesh:
            return False
        vertex_array = (TRIVERTEX * len(vertices))(*vertices)
        mesh_array = (GRADIENT_RECT * len(mesh))(*mesh)
        return bool(self.gdi.GdiGradientFill(self.hdc, vertex_array, len(vertices), mesh_array, len(mesh),
                                             GRADIENT_FILL_RECT_V if vertical else GRADIENT_FILL_RECT_H))

    def _path(self, d: str, style: dict, m: Matrix, filled: bool, cosmetic: bool) -> None:
        gdi, hdc = self.gdi, self.hdc
        fill_opacity = _number(style.get("fill-opacity"), 1.0)
        brush_color = _color(style.get("fill"), fill_opacity) if filled and fill_opacity >= 0.5 else None
        segments = _path_segments(d)
        if (self.clip is not None or self._dashes(style, m, cosmetic)) \
                and self._figure_path(segments, style, m, brush_color, cosmetic):
            return
        pen = self._pen(style, m, cosmetic)
        if pen is None and brush_color is None:
            return
        brush = gdi.CreateSolidBrush(brush_color) if brush_color is not None else None
        old_pen = gdi.SelectObject(hdc, pen if pen else gdi.GetStockObject(NULL_PEN))
        old_brush = gdi.SelectObject(hdc, brush if brush else gdi.GetStockObject(NULL_BRUSH))
        gdi.SetPolyFillMode(hdc, WINDING if style.get("fill-rule") == "nonzero" else ALTERNATE)
        gdi.BeginPath(hdc)
        for segment in segments:
            kind = segment[0]
            if kind == "M":
                gdi.MoveToEx(hdc, *_apply(m, segment[1], segment[2]), None)
            elif kind == "L":
                gdi.LineTo(hdc, *_apply(m, segment[1], segment[2]))
            elif kind == "C":
                points = (wintypes.POINT * 3)(*(wintypes.POINT(*_apply(m, segment[k], segment[k + 1]))
                                                for k in (1, 3, 5)))
                gdi.PolyBezierTo(hdc, points, 3)
            else:
                gdi.CloseFigure(hdc)
        gdi.EndPath(hdc)
        if pen and brush:
            gdi.StrokeAndFillPath(hdc)
        elif brush:
            gdi.FillPath(hdc)
        else:
            gdi.StrokePath(hdc)
        gdi.SelectObject(hdc, old_pen)
        gdi.SelectObject(hdc, old_brush)
        for handle in (pen, brush):
            if handle:
                gdi.DeleteObject(handle)

    def _figure_path(self, segments: list[tuple], style: dict, m: Matrix, brush_color: int | None,
                     cosmetic: bool) -> bool:
        """Draw a shape that the edge of :attr:`clip` cuts, or with a dashed line, as straight lines: only the part
        inside :attr:`clip` — the filling cut along the edge, the line cut where it crosses it, with flat ends there:
        a line's square ends (also its round ones) drawn as part of it, so that a curve beginning on the edge does not
        run over it by half its width —, and every dash a line of its own.  False if the shape lies inside
        :attr:`clip` and its line is not dashed (to be drawn as it is).

        (A dashed pen of the metafile would keep the dashes' lengths, but presentation programs then save the whole
        picture as a bitmap in a PDF.)"""
        rect = self.clip
        figures = _figures(segments, m)
        width = self._pen_width(style, m, cosmetic)
        dashes = self._dashes(style, m, cosmetic) if width is not None else []
        reach = width / 2 if width is not None and style.get("stroke-linecap", "square") != "butt" else 0.0
        if rect is not None:
            inner = (rect[0] + reach, rect[1] + reach, rect[2] - reach, rect[3] - reach)  # (no end reaches the edge)
            if all(_inside(point, inner) for items, _closed in figures for item in items for point in item[1:]):
                rect = None
        if rect is None and not dashes:
            return False
        flat = [(_flattened(items), closed) for items, closed in figures]
        lines = _dash_pieces(flat, dashes, self._dash_offset(style, m, cosmetic)) if dashes else flat
        if rect is not None:
            lengthened = [(points if closed or not reach else _lengthened(points, reach), closed)
                          for points, closed in lines]
            if all(_inside(point, rect) for points, _closed in lengthened for point in points):
                rect = None  # (only control points of its curves outside, or ends near the edge but inside)
                if not dashes:
                    return False
            else:
                lines = lengthened
        if brush_color is not None:
            polygons = [(polygon if rect is None else _clip_polygon(polygon, rect), True) for polygon, _ in flat]
            polygons = [(polygon, closed) for polygon, closed in polygons if len(polygon) >= 3]
            if polygons:
                self._draw_figures(polygons, None, self.gdi.CreateSolidBrush(brush_color),
                                   style.get("fill-rule") == "nonzero")
        if width is not None:
            lines = lines if rect is None else _clipped_lines(lines, rect)
            if lines:
                self._draw_figures(lines, self._pen(style, m, cosmetic, cap=None if rect is None else "butt"), None)
        return True

    @staticmethod
    def _dashes(style: dict, m: Matrix, cosmetic: bool) -> list[float]:
        """The dash pattern of a shape's line in logical units (empty: a solid line)."""
        values = [_number(v) for v in re.split(r"[\s,]+", style.get("stroke-dasharray", "none")) if v and v != "none"]
        if not values or sum(values) <= 0 or min(values) < 0:
            return []
        scale = SCALE * (1.0 if cosmetic else math.sqrt(abs(m[0] * m[3] - m[1] * m[2])))
        return [v * scale for v in values]

    @staticmethod
    def _dash_offset(style: dict, m: Matrix, cosmetic: bool) -> float:
        scale = SCALE * (1.0 if cosmetic else math.sqrt(abs(m[0] * m[3] - m[1] * m[2])))
        return _number(style.get("stroke-dashoffset"), 0.0) * scale

    def _draw_figures(self, figures: list[tuple[list[Point], bool]], pen, brush, winding: bool = False) -> None:
        """Fill (``brush``) or stroke (``pen``) one path of the figures ``(points, closed)``; deletes ``pen`` and
        ``brush``."""
        gdi, hdc = self.gdi, self.hdc
        old_pen = gdi.SelectObject(hdc, pen if pen else gdi.GetStockObject(NULL_PEN))
        old_brush = gdi.SelectObject(hdc, brush if brush else gdi.GetStockObject(NULL_BRUSH))
        gdi.SetPolyFillMode(hdc, WINDING if winding else ALTERNATE)
        gdi.BeginPath(hdc)
        for points, closed in figures:
            gdi.MoveToEx(hdc, round(points[0][0]), round(points[0][1]), None)
            for x, y in points[1:]:
                gdi.LineTo(hdc, round(x), round(y))
            if closed:
                gdi.CloseFigure(hdc)
        gdi.EndPath(hdc)
        if brush:
            gdi.FillPath(hdc)
        else:
            gdi.StrokePath(hdc)
        gdi.SelectObject(hdc, old_pen)
        gdi.SelectObject(hdc, old_brush)
        for handle in (pen, brush):
            if handle:
                gdi.DeleteObject(handle)

    @staticmethod
    def _pen_width(style: dict, m: Matrix, cosmetic: bool) -> int | None:
        """The width of a shape's line in logical units (None: no line)."""
        if _color(style.get("stroke"), _number(style.get("stroke-opacity"), 1.0)) is None \
                or _number(style.get("stroke-opacity"), 1.0) <= 0:
            return None
        width = _number(style.get("stroke-width"), 1.0) or 1.0  # Qt writes 0 for 1-pixel pens
        if not cosmetic:
            width *= math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
        return max(1, round(width * SCALE))

    def _pen(self, style: dict, m: Matrix, cosmetic: bool, cap: str | None = None):
        """The solid pen of a shape's line (None: no line; dashes are drawn as lines of their own, see
        :meth:`_figure_path`); ``cap``: its ends ("butt", "square", "round") instead of the shape's."""
        width = self._pen_width(style, m, cosmetic)
        if width is None:
            return None
        color = _color(style.get("stroke"), _number(style.get("stroke-opacity"), 1.0))
        pen_style = (PS_GEOMETRIC | PS_SOLID | PS_ENDCAP.get(cap or style.get("stroke-linecap", "square"), 0x100)
                     | PS_JOIN.get(style.get("stroke-linejoin", "bevel"), 0x1000))
        brush = LOGBRUSH(BS_SOLID, color, 0)
        return self.gdi.ExtCreatePen(pen_style, width, ctypes.byref(brush), 0, None)

    # -- text
    def _text(self, el, style: dict, m: Matrix) -> None:
        text = "".join(el.itertext())
        color = _color(style.get("fill", "#000000"), _number(style.get("fill-opacity"), 1.0))
        if not text.strip() or color is None:
            return
        gdi, hdc = self.gdi, self.hdc
        a, b, c, d, _, _ = m
        scale = math.sqrt(abs(a * d - b * c)) or 1.0
        angle = math.degrees(math.atan2(b, a))  # clockwise on screen (y points down)
        height = max(1, round(_number(style.get("font-size"), 9.0) * scale * SCALE))
        family = style.get("font-family", "Arial").strip("'\"")
        family = GENERIC_FONTS.get(family.lower(), family)
        font_weight = style.get("font-weight", "400")
        weight = int(font_weight) if font_weight.isdigit() else (700 if font_weight == "bold" else 400)
        italic = 1 if style.get("font-style") in ("italic", "oblique") else 0
        escapement = round(-angle * 10)
        font = gdi.CreateFontW(-height, 0, escapement, escapement, weight, italic, 0, 0, 1, 0, 0, 4, 0, family)
        old_font = gdi.SelectObject(hdc, font)
        gdi.SetTextColor(hdc, color)
        gdi.SetBkMode(hdc, TRANSPARENT)
        gdi.SetTextAlign(hdc, TA_BASELINE)
        x, y = _apply(m, _number(el.get("x")), _number(el.get("y")))
        gdi.ExtTextOutW(hdc, x, y, 0, None, text, len(text), _advances(text, family, height, weight, italic))
        gdi.SelectObject(hdc, old_font)
        gdi.DeleteObject(font)

    # -- images
    def _image(self, el, m: Matrix) -> None:
        href = el.get(XLINK_HREF) or el.get("href") or ""
        if "base64," not in href:
            return
        image = QtGui.QImage.fromData(base64.b64decode(href.split("base64,", 1)[1]))
        if image.isNull():
            return
        x, y, w, h = (_number(el.get(k)) for k in ("x", "y", "width", "height"))
        if self.clip is not None and not m[1] and not m[2]:  # (a turned picture: left to the metafile's clipping)
            cut = _cut_picture(image, *_apply_exact(m, x, y), *_apply_exact(m, x + w, y + h), self.clip)
            if cut is not None:
                picture, (left, top, right, bottom) = cut
                if picture is not None:
                    left, top, right, bottom = round(left), round(top), round(right), round(bottom)
                    _draw_image(self.gdi, self.hdc, picture, left, top, right - left, bottom - top)
                return
        x0, y0 = _apply(m, x, y)
        x1, y1 = _apply(m, x + w, y + h)
        if x1 != x0 and y1 != y0:
            _draw_image(self.gdi, self.hdc, image, x0, y0, x1 - x0, y1 - y0)


def _advances(text: str, family: str, height: int, weight: int, italic: int):
    """ExtTextOutW's character spacing (``lpDx``) of ``text``: from each character to the next, in logical units, as
    the font's design gives them (``height`` logical units high, not hinted).  Without it the metafile holds the
    widths of the screen's font at its size in pixels, rounded, which presentation programs spread unevenly as they enlarge the
    text ("X (nm )").  None if ``text`` has characters beyond U+FFFF (two UTF-16 units: GDI's own spacing)."""
    if any(ord(c) > 0xFFFF for c in text):
        return None
    font = QtGui.QFont(family)
    font.setPixelSize(height)
    font.setBold(weight >= 600)
    font.setItalic(bool(italic))
    font.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)
    metrics = QtGui.QFontMetricsF(font)
    edges = [round(metrics.horizontalAdvance(text[:k])) for k in range(len(text) + 1)]  # (kerning included)
    return (ctypes.c_int * len(text))(*(end - start for start, end in zip(edges, edges[1:])))


def _draw_image(gdi, hdc, image: QtGui.QImage, x: int, y: int, width: int, height: int) -> None:
    """Draw ``image`` stretched over (x, y, width, height) logical units (negative = mirrored).

    A mirrored picture is written with its pixels mirrored and a positive size (e.g. a colour bar's gradient: the
    view's Y axis points up): GDI mirrors a negative size, but presentation and drawing programs put the picture beside its place.
    """
    flat = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)  # transparent -> white
    flat.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(flat)
    painter.setTransform(QtGui.QTransform(-1 if width < 0 else 1, 0, 0, -1 if height < 0 else 1,
                                          flat.width() if width < 0 else 0, flat.height() if height < 0 else 0))
    painter.drawImage(0, 0, image)
    painter.end()
    if width < 0:
        x, width = x + width, -width
    if height < 0:
        y, height = y + height, -height
    cols, rows = flat.width(), flat.height()
    header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), cols, -rows, 1, 32, BI_RGB,
                              0, 0, 0, 0, 0)  # negative height: rows from the top
    bits = bytes(flat.constBits())[:4 * cols * rows]
    gdi.SetStretchBltMode(hdc, COLORONCOLOR)  # keep the data pixels sharp
    gdi.StretchDIBits(hdc, x, y, width, height, 0, 0, cols, rows, bits, ctypes.byref(header),
                      DIB_RGB_COLORS, SRCCOPY)


# -------------------------------------------------------------- metafiles
def _new_metafile(width: float, height: float, dpi: float):
    """A metafile device context of ``width × height`` pixels (``dpi`` pixels per inch);
    its logical units are pixels × :data:`SCALE`."""
    gdi = _dlls()[0]
    frame = wintypes.RECT(0, 0, round(width / dpi * 2540), round(height / dpi * 2540))  # 0.01 mm
    from .. import APP_NAME  # (here: this module is loaded early, on Windows only)

    description = ctypes.create_unicode_buffer(f"{APP_NAME}\0Plot\0\0")  # "app\0title\0\0"
    hdc = gdi.CreateEnhMetaFileW(None, None, ctypes.byref(frame), ctypes.cast(description, wintypes.LPCWSTR))
    if not hdc:
        raise OSError("Could not create the metafile")
    mm_w, mm_h = frame.right / 100, frame.bottom / 100
    gdi.SetMapMode(hdc, MM_ANISOTROPIC)
    gdi.SetWindowExtEx(hdc, round(width * SCALE), round(height * SCALE), None)
    gdi.SetViewportExtEx(hdc,
                         round(mm_w * gdi.GetDeviceCaps(hdc, HORZRES) / gdi.GetDeviceCaps(hdc, HORZSIZE)),
                         round(mm_h * gdi.GetDeviceCaps(hdc, VERTRES) / gdi.GetDeviceCaps(hdc, VERTSIZE)),
                         None)
    return hdc


def _close_metafile(hdc) -> bytes:
    gdi = _dlls()[0]
    handle = gdi.CloseEnhMetaFile(hdc)
    size = gdi.GetEnhMetaFileBits(handle, 0, None)
    buffer = ctypes.create_string_buffer(size)
    gdi.GetEnhMetaFileBits(handle, size, buffer)
    gdi.DeleteEnhMetaFile(handle)
    return buffer.raw


def emf_from_svg_parts(parts: list[tuple[bytes, QtCore.QRectF | QtCore.QRect | None]], width: int, height: int,
                       dpi: float = 96.0) -> bytes:
    """Build an EMF (bytes) from SVG pieces ``(svg, clip rectangle or None)`` of ``width × height`` px.

    What a piece draws outside its clip rectangle is cut off in the drawing itself (see the module's notes), and the
    metafile clips it too (texts).  The picture keeps the on-screen size: ``dpi`` pixels per inch.
    """
    gdi = _dlls()[0]
    hdc = _new_metafile(width, height, dpi)
    try:
        painter = _Painter(hdc)
        for svg, clip in parts:
            saved = gdi.SaveDC(hdc)
            area = None
            if clip is not None:
                clip = QtCore.QRectF(clip)  # (a QRect: its whole pixels)
                area = (clip.left() * SCALE, clip.top() * SCALE, clip.right() * SCALE, clip.bottom() * SCALE)
                gdi.IntersectClipRect(hdc, *(round(v) for v in area))
            painter.draw_svg(svg, area)
            gdi.RestoreDC(hdc, saved)
    finally:
        data = _close_metafile(hdc)
    return data


def emf_from_image(image: QtGui.QImage, width: float, height: float, dpi: float = 96.0) -> bytes:
    """An EMF holding only ``image`` (e.g. an STM map), ``width × height`` pixels large."""
    hdc = _new_metafile(width, height, dpi)
    try:
        _draw_image(_dlls()[0], hdc, image, 0, 0, round(width * SCALE), round(height * SCALE))
    finally:
        data = _close_metafile(hdc)
    return data


# ------------------------------------------------------------------ clipboard
def dib_bytes(image: QtGui.QImage) -> bytes:
    """``CF_DIB`` clipboard data of a picture (transparent pixels on white)."""
    flat = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
    flat.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(flat)
    painter.drawImage(0, 0, image)
    painter.end()
    cols, rows = flat.width(), flat.height()
    header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), cols, rows, 1, 32, BI_RGB,
                              4 * cols * rows, 0, 0, 0, 0)
    bits = bytes(flat.constBits())[:4 * cols * rows]
    bottom_up = b"".join(bits[4 * cols * r:4 * cols * (r + 1)] for r in range(rows - 1, -1, -1))
    return bytes(header) + bottom_up  # bottom-up rows: understood by every program


def text_bytes(text: str) -> bytes:
    """``CF_UNICODETEXT`` clipboard data."""
    return (text + "\0").encode("utf-16-le")


def has_format(*names: str) -> bool:
    """True if the Windows clipboard holds data in one of the formats ``names`` (registered names, e.g. the MIME types
    of Qt programs) — known without opening the clipboard, which another program may be reading."""
    user = _dlls()[1]
    return any(user.IsClipboardFormatAvailable(user.RegisterClipboardFormatW(name)) for name in names)


def set_clipboard(hwnd: int, emf: bytes | None = None, formats: dict | None = None) -> None:
    """Replace the Windows clipboard content (``hwnd``: a window of this program).

    ``emf``: an Enhanced Metafile; ``formats``: {format: bytes}, the format
    being a standard number (``CF_DIB``, ``CF_UNICODETEXT``) or a name — Qt
    programs read named formats with ``QMimeData.data(name)``.  The data
    belong to Windows afterwards, so they stay available when this program quits.
    """
    gdi, user, kernel = _dlls()
    for _ in range(10):  # another program may be reading the clipboard
        if user.OpenClipboard(hwnd):
            break
        time.sleep(0.05)
    else:
        raise OSError("The clipboard is in use by another program")
    try:
        user.EmptyClipboard()
        if emf is not None:
            handle = gdi.SetEnhMetaFileBits(len(emf), emf)
            if not handle or not user.SetClipboardData(CF_ENHMETAFILE, handle):
                if handle:
                    gdi.DeleteEnhMetaFile(handle)
                raise OSError("Could not put the metafile on the clipboard")
        for key, payload in (formats or {}).items():
            memory = kernel.GlobalAlloc(GMEM_MOVEABLE, max(1, len(payload)))
            pointer = kernel.GlobalLock(memory) if memory else None
            if not pointer:
                raise OSError("Not enough memory for the clipboard")
            ctypes.memmove(pointer, payload, len(payload))
            kernel.GlobalUnlock(memory)
            fmt = key if isinstance(key, int) else user.RegisterClipboardFormatW(key)
            if not user.SetClipboardData(fmt, memory):
                kernel.GlobalFree(memory)  # the clipboard did not take it
    finally:
        user.CloseClipboard()
