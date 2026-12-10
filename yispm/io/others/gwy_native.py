# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Native data files of the free SPM program Gwyddion (``.gwy``) and its XYZ point files (``.gxyzf``), from the
descriptions of these formats published in its user guide.

**.gwy**: the magic ``GWYP``, then one serialized object.  An object: its type name (NUL-terminated), its size
(uint32 LE), then its components; a component: its name (NUL-terminated), a type letter and the value — ``b``
boolean, ``c`` byte, ``i`` int32, ``q`` int64, ``d`` float64 (all LE), ``s`` a NUL-terminated string, ``o`` an
object; capital letters are arrays of them (a uint32 count first).  The file's object is a container whose
component names are paths:

* ``/<n>/data`` (``GwyDataField``: xres, yres, xreal, yreal, xoff, yoff, si_unit_xy, si_unit_z — ``GwySIUnit``
  objects with ``unitstr`` — and data, row after row from the top), with ``/<n>/data/title`` and ``/<n>/meta`` (a
  container of strings): images;
* ``/brick/<n>`` (``GwyBrick``: … zres, zreal, zoff, si_unit_x/y/z/w, data plane after plane, an optional
  ``calibration`` of the planes): a grid of spectra;
* ``/0/graph/graph/<n>`` (``GwyGraphModel``: curves — ``GwyGraphCurveModel`` with xdata, ydata, description —,
  title, x_unit, y_unit, bottom_label): curves;
* ``/sps/<n>`` (``GwySpectra``: coords — x, y pairs —, data — ``GwyDataLine`` objects: res, real, off, si_unit_x,
  si_unit_y, data —, spec_xlabel, spec_ylabel, title): spectra at points;
* ``/xyz/<n>`` (``GwySurface``: data — x, y, z triples): scattered points, shown as an image;
* ``/lawn/<n>`` (curves at every pixel: xres, yres, ncurves, curvelengths, data — each pixel's curves one after
  the other —, curve_labels, si_units_curves): a grid against the point number.

Values are in SI units (unit strings without prefix).  Files of the first version (``GWYO``) are not read.

**.gxyzf**: ``Gwyddion XYZ Field 1.0``, ``Key = Value`` lines (NChannels, XYUnits, ZUnits or ZUnits<k>, Title<k>),
NUL bytes up to the next multiple of 8, then each point's x, y and its value in every channel (float64 LE).
"""

from __future__ import annotations

import re
import struct
from pathlib import Path

import numpy as np

from ...core.data import Axis
from ..registry import FileReader, ReaderError, register_reader
from . import _shared as t

_SCALARS = {"b": "<?", "c": "<B", "i": "<i", "q": "<q", "d": "<d"}
_ARRAYS = {"C": "u1", "I": "<i4", "Q": "<i8", "D": "<f8"}


class Deserializer:
    """Objects of a ``.gwy`` file as dicts (their type under ``"type"``)."""

    def __init__(self, raw: bytes):
        self.raw = raw

    def _name(self, pos: int) -> tuple[str, int]:
        end = self.raw.find(b"\0", pos)
        if end < 0:
            raise ReaderError("Damaged file: a name has no end")
        return t.text_of(self.raw[pos:end]), end + 1

    def object(self, pos: int) -> tuple[dict, int]:
        kind, pos = self._name(pos)
        if pos + 4 > len(self.raw):
            raise ReaderError("Damaged file: an object is cut")
        end = pos + 4 + struct.unpack_from("<I", self.raw, pos)[0]
        if end > len(self.raw):
            raise ReaderError("Damaged file: an object goes past the end")
        result, pos = {"type": kind}, pos + 4
        while pos < end:
            name, pos = self._name(pos)
            letter = chr(self.raw[pos])
            result[name], pos = self._value(letter, pos + 1)
        return result, end

    def _value(self, letter: str, pos: int):
        if letter in _SCALARS:
            fmt = _SCALARS[letter]
            return struct.unpack_from(fmt, self.raw, pos)[0], pos + struct.calcsize(fmt)
        if letter == "s":
            return self._name(pos)
        if letter == "o":
            return self.object(pos)
        if letter not in "CIQDSO":
            raise ReaderError(f"Damaged file: unknown component type {letter!r}")
        count = struct.unpack_from("<I", self.raw, pos)[0]
        pos += 4
        if letter in _ARRAYS:
            size = np.dtype(_ARRAYS[letter]).itemsize * count
            if pos + size > len(self.raw):
                raise ReaderError("Damaged file: an array goes past the end")
            return np.frombuffer(self.raw, _ARRAYS[letter], count, pos).astype(float), pos + size
        items = []
        for _ in range(count):
            item, pos = self._name(pos) if letter == "S" else self.object(pos)
            items.append(item)
        return items, pos


def _unit(obj) -> str:
    return obj.get("unitstr", "") if isinstance(obj, dict) else ""


def _int(obj: dict, key: str) -> int:
    return int(obj.get(key, 0) or 0)


def _ordered(keys) -> list[str]:
    return sorted(keys, key=lambda k: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", k)])


@register_reader
class GwyReader(FileReader):
    name = "Native data (GWY)"
    vendor = "Gwyddion"
    patterns = ("*.gwy",)
    data_kind = "mixed"
    listed = False

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head[:4] in (b"GWYP", b"GWYO") else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        if raw.startswith(b"GWYO"):
            raise ReaderError("Files of the first version (GWYO) are not supported: save them again with a recent "
                              "version of the program that wrote them")
        if not raw.startswith(b"GWYP"):
            raise ReaderError("Not a native data file")
        root, _ = Deserializer(raw).object(4)
        if root.get("type") != "GwyContainer":
            raise ReaderError(f"Unexpected top object {root.get('type')!r}")
        frames = []
        for key in _ordered(root):
            number = re.fullmatch(r"/(\d+)/data", key)
            field = root[key]
            if number and isinstance(field, dict) and field.get("type") == "GwyDataField":
                title = root.get(f"{key}/title")
                frame = self._frame(field, title if isinstance(title, str) else f"Channel {number.group(1)}")
                notes = root.get(f"/{number.group(1)}/meta")
                if isinstance(notes, dict):
                    frame["channel"].meta.update({k: v for k, v in notes.items() if isinstance(v, str)})
                frames.append(frame)
        out = t.images(path, self.name, frames) if frames else []
        handlers = {"GwyBrick": self._brick, "GwyGraphModel": self._graph, "GwySpectra": self._spectra,
                    "GwySurface": self._points, "GwyLawn": self._curve_map}
        for key in _ordered(root):
            value = root[key]
            handler = handlers.get(value.get("type")) if isinstance(value, dict) else None
            if handler:
                title = root.get(f"{key}/title")
                try:
                    out.extend(handler(path, value, title if isinstance(title, str) else key.strip("/")))
                except (ReaderError, ValueError, IndexError):
                    continue  # (a damaged object does not hide the rest)
        if not out:
            raise ReaderError("The file holds no data that can be shown")
        return out

    @staticmethod
    def _frame(field: dict, title: str) -> t.Frame:
        cols, rows = _int(field, "xres"), _int(field, "yres")
        data = np.asarray(field.get("data", ()), dtype=float)
        if cols <= 0 or rows <= 0 or data.size < rows * cols:
            raise ReaderError("An image of the file is damaged")
        return t.Frame(channel=t.channel(title, data[:rows * cols].reshape(rows, cols), _unit(field.get("si_unit_z"))),
                       width=field.get("xreal", cols), height=field.get("yreal", rows),
                       xy_unit=_unit(field.get("si_unit_xy")) or "px", left=field.get("xoff", 0.0),
                       top=field.get("yoff", 0.0))

    def _brick(self, path: Path, brick: dict, title: str) -> list:
        cols, rows, planes = _int(brick, "xres"), _int(brick, "yres"), _int(brick, "zres")
        data = np.asarray(brick.get("data", ()), dtype=float)
        if min(cols, rows, planes) <= 0 or data.size < cols * rows * planes:
            raise ReaderError("Damaged volume data")
        cube = data[:cols * rows * planes].reshape(planes, rows, cols).transpose(1, 2, 0)
        calibration = brick.get("calibration")
        calibration = calibration[0] if isinstance(calibration, list) and calibration else calibration
        z_unit = _unit(brick.get("si_unit_z"))
        if isinstance(calibration, dict) and np.asarray(calibration.get("data", ())).size == planes:
            sweep = Axis(name="Z", unit=_unit(calibration.get("si_unit_y")) or z_unit,
                         values=np.asarray(calibration["data"], dtype=float))
        else:
            sweep = t.sampled_axis("Z", z_unit, planes, brick.get("zoff", 0.0), brick.get("zreal", planes))
        return [t.grid(path, self.name, [t.channel(title, cube, _unit(brick.get("si_unit_w")))], sweep,
                       brick.get("xreal", cols), brick.get("yreal", rows), _unit(brick.get("si_unit_x")) or "px",
                       brick.get("xoff", 0.0), brick.get("yoff", 0.0), name=f"{path.name} ({title})")]

    def _graph(self, path: Path, graph: dict, title: str) -> list:
        models = [c for c in graph.get("curves", []) if isinstance(c, dict) and np.size(c.get("xdata", ()))]
        if not models:
            return []
        x0 = np.asarray(models[0]["xdata"], dtype=float)
        channels = []
        for k, model in enumerate(models, start=1):
            x = np.asarray(model["xdata"], dtype=float)
            ch = t.channel(model.get("description") or f"Curve {k}", np.asarray(model.get("ydata", ()))[:x.size],
                           _unit(graph.get("y_unit")))
            if x.shape != x0.shape or not np.allclose(x, x0, equal_nan=True):
                ch.x = x
            channels.append(ch)
        axis = Axis(name=graph.get("bottom_label") or "X", unit=_unit(graph.get("x_unit")), values=x0)
        return [t.curves(path, self.name, axis, channels, name=f"{path.name} ({graph.get('title') or title})")]

    def _spectra(self, path: Path, spectra: dict, title: str) -> list:
        coords = np.asarray(spectra.get("coords", ()), dtype=float)
        out = []
        for k, line in enumerate(spectra.get("data", [])):
            values = np.asarray(line.get("data", ()), dtype=float) if isinstance(line, dict) else np.zeros(0)
            if not values.size:
                continue
            axis = t.sampled_axis(spectra.get("spec_xlabel") or "X", _unit(line.get("si_unit_x")), values.size,
                                  line.get("off", 0.0), line.get("real", values.size))
            where = (float(coords[2 * k]), float(coords[2 * k + 1])) if coords.size >= 2 * k + 2 else None
            label = spectra.get("spec_ylabel") or spectra.get("title") or "Spectrum"
            out.append(t.curves(path, self.name, axis, [t.channel(label, values, _unit(line.get("si_unit_y")))],
                                name=f"{path.name} ({spectra.get('title') or title} {k + 1})", position=where))
        return out

    def _points(self, path: Path, surface: dict, title: str) -> list:
        data = np.asarray(surface.get("data", ()), dtype=float)
        xyz = data[:data.size // 3 * 3].reshape(-1, 3)
        z, width, height, left, bottom = t.points_to_image(xyz[:, 0], xyz[:, 1], xyz[:, 2])
        return [t.image(path, self.name, [t.channel(title, z, _unit(surface.get("si_unit_z")))], width, height,
                        _unit(surface.get("si_unit_xy")) or "px", left, bottom, name=f"{path.name} ({title})",
                        metadata={"Points": len(xyz), "Note": "scattered points shown on a regular grid"})]

    def _curve_map(self, path: Path, value: dict, title: str) -> list:
        cols, rows, count = _int(value, "xres"), _int(value, "yres"), _int(value, "ncurves")
        lengths = np.asarray(value.get("curvelengths", ()), dtype=int)
        data = np.asarray(value.get("data", ()), dtype=float)
        if min(cols, rows, count) <= 0 or lengths.size < cols * rows:
            raise ReaderError("Damaged curve map")
        starts = np.concatenate([[0], np.cumsum(lengths[:cols * rows] * count)])
        pixels = [[data[s + k * n:s + (k + 1) * n] for k in range(count)] if n else []
                  for s, n in zip(starts, lengths[:cols * rows])]
        names = (list(value.get("curve_labels", [])) + [""] * count)[:count]
        units = [_unit(u) for u in value.get("si_units_curves", [])]
        return [t.curve_map(path, self.name, names, units, pixels, cols, rows, value.get("xreal", cols),
                            value.get("yreal", rows), _unit(value.get("si_unit_xy")) or "px", value.get("xoff", 0.0),
                            value.get("yoff", 0.0), name=f"{path.name} ({title})")]


@register_reader
class GxyzfReader(FileReader):
    name = "XYZ data"
    vendor = "Gwyddion (XYZ field)"
    patterns = ("*.gxyzf",)
    data_kind = "image"
    listed = False
    MAGIC = b"Gwyddion XYZ Field 1.0\n"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(cls.MAGIC) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        raw = path.read_bytes()
        end = raw.find(b"\0", len(self.MAGIC))
        if not raw.startswith(self.MAGIC) or end < 0:
            raise ReaderError("Not an XYZ field file (or its header is cut)")
        fields = t.key_values(t.text_of(raw[len(self.MAGIC):end]), "=")
        try:
            count = int(fields["NChannels"])
        except (KeyError, ValueError) as exc:
            raise ReaderError("Missing or invalid NChannels") from exc
        start = (end // 8 + 1) * 8
        if not 1 <= count <= 1024 or (len(raw) - start) % (8 * (count + 2)):
            raise ReaderError("The data are not a whole number of points")
        points = np.frombuffer(raw, "<f8", offset=start).reshape(-1, count + 2)
        frames = []
        for k in range(count):
            z, width, height, left, bottom = t.points_to_image(points[:, 0], points[:, 1], points[:, 2 + k])
            frames.append(t.Frame(channel=t.channel(fields.get(f"Title{k + 1}", f"Channel {k + 1}"), z,
                                                    fields.get("ZUnits", fields.get(f"ZUnits{k + 1}", ""))),
                                  width=width, height=height, xy_unit=fields.get("XYUnits", "") or "px", left=left,
                                  top=bottom))
        return t.images(path, self.name, frames, dict(fields, Points=len(points)))
