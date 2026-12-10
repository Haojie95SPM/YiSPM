# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""UDS data files (user's wish): ``.uds`` data, ``.apws`` workspaces, ``.scplot`` plots of an analysis program.
Read from their published layout (written here from that description; no code of that program).

A *UDS* item: an array with one axis per dimension (values, label, unit), a name and information (JSON).  Its kinds:

* (layers, rows, columns): an image (one layer) or a stack of maps — a grid, the layers along its first axis (a bias,
  an energy); the rows from the **bottom** up in the file (Y growing): turned top-first here;
* (curves, points): curves against the second axis, one channel each; (points,): one curve;
* complex values (a Fourier transform): the real and imaginary parts.

Files:

* ``.uds``: an HDF5 file (root attributes ``type_id`` = "uds", ``name``, ``info``; the array ``raw_data``; the axes
  ``axes/0``, ``axes/1``, … each with its ``values`` and the attributes ``label``, ``units``) — or the **older binary**
  .uds: text lines (name, ``Shape=``, ``DataType=``, ``Axis Name=``, ``Axis Value=``, ``key=value`` information up to
  ``:INFO_END:``, the processing up to ``:PROC_HISTORY_END:``) ending with ``:HEADER_END:``, then the raw array;
* ``.apws``: an HDF5 archive of a workspace: ``items/00000000``, … each with its ``name``, ``type_id`` and a
  ``payload`` group (a UDS laid out as above; plots: their curves);
* ``.scplot``: an HDF5 plot: its curves' UDS items under ``arrays/axes_<i>/artist_<j>``.

The HDF5 files are read with the ``h5py`` package (among the requirements; missing: the reader says how to install
it); the older binary .uds files are read without it.  Experimental: written from the layout, checked on files laid out
as it says, not yet on files of the program itself.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ...core.data import Axis, ImageData, SPMData
from ...core.units import parse_unit
from ..registry import FileReader, ReaderError, register_reader
from . import _shared as t

HDF5_MAGIC = b"\x89HDF\r\n\x1a\n"
FORMAT = "UDS data"
H5PY_HINT = ("Reading this HDF5 file needs the h5py package: install it (py -m pip install h5py) and open the file "
             "again.  The older binary .uds files are read without it.")
LENGTH_UNITS = {"m", "nm", "Å", "A", "pm", "um", "µm"}


def _h5py():
    try:
        import h5py  # optional: only for the HDF5 files of the program
    except ImportError as exc:
        raise ReaderError(H5PY_HINT) from exc
    return h5py


def _legacy_head(head: bytes) -> bool:
    """The older binary .uds: a name line, then ``Shape=`` and ``DataType=`` lines."""
    lines = head.split(b"\n", 4)
    return len(lines) >= 3 and lines[1].strip().lower().startswith(b"shape=") \
        and lines[2].strip().lower().startswith(b"datatype=")


# ------------------------------------------------------------------ one UDS item → YiSPM data
def _split_label(label: str, units: str) -> tuple[str, str]:
    """("Bias (V)", "V") → ("Bias", "V"): the name without its unit in brackets."""
    label = (label or "").strip()
    if label.endswith(")") and "(" in label:
        name, unit = label[:-1].rsplit("(", 1)
        return name.strip() or "Axis", units or unit.strip()
    return label or "Axis", units or ""


def _si(values: np.ndarray, unit: str) -> tuple[np.ndarray, str]:
    factor, si = parse_unit(unit or "")
    return np.asarray(values, dtype=float) * factor, si


def _parts(name: str, data: np.ndarray, unit: str) -> list[tuple[str, np.ndarray, str]]:
    """The array (complex: its real and imaginary parts) as (name, values, unit)."""
    if np.iscomplexobj(data):
        return [(f"{name} (real)", data.real.astype(float), unit), (f"{name} (imaginary)", data.imag.astype(float),
                                                                      unit)]
    return [(name, np.asarray(data, dtype=float), unit)]


def _span(values: np.ndarray) -> float:
    """The extent covered by pixels centred at ``values`` (first to last, plus one step)."""
    values = np.asarray(values, dtype=float)
    if values.size < 2 or not np.all(np.isfinite(values[[0, -1]])):
        return 0.0
    return abs(float(values[-1] - values[0])) * values.size / (values.size - 1)


def uds_datasets(path: Path, name: str, data: np.ndarray, axes: list[tuple[np.ndarray, str, str]], info: dict,
                 format_name: str = FORMAT) -> list[SPMData]:
    """A UDS item (``axes``: (values, label, units) of each dimension) as YiSPM data (see the module)."""
    data = np.asarray(data)
    if data.dtype.kind not in "biufc":
        raise ReaderError(f"{name}: the values are not numbers ({data.dtype})")
    axes = list(axes) + [(np.arange(n, dtype=float), "", "") for n in data.shape[len(axes):]]
    metadata = {str(k): (v if isinstance(v, (str, int, float)) else json.dumps(v, default=str))
                for k, v in (info or {}).items()}
    value_name, value_unit = _split_label(str((info or {}).get("label", name)), str((info or {}).get("units", "")))
    value_name = name or value_name
    if data.ndim == 1:
        x_name, x_unit = _split_label(axes[0][1], axes[0][2])
        x, x_si = _si(axes[0][0], x_unit)
        channels = [t.channel(part, values, unit) for part, values, unit in _parts(value_name, data, value_unit)]
        return [t.curves(path, format_name, Axis(name=x_name, unit=x_si, values=x), channels, metadata, name=name)]
    if data.ndim == 2:  # curves × points
        x_name, x_unit = _split_label(axes[1][1], axes[1][2])
        x, x_si = _si(axes[1][0], x_unit)
        c_name, c_unit = _split_label(axes[0][1], axes[0][2])
        channels = []
        for k in range(data.shape[0]):
            label = f"{c_name} {axes[0][0][k]:g} {c_unit}".strip() if data.shape[0] > 1 else value_name
            channels += [t.channel(part, values, unit) for part, values, unit in _parts(label, data[k], value_unit)]
        return [t.curves(path, format_name, Axis(name=x_name, unit=x_si, values=x), channels, metadata, name=name)]
    if data.ndim != 3:
        raise ReaderError(f"{name}: an array of {data.ndim} dimensions (images, stacks and curves only)")
    layers = data.shape[0]
    (y_values, y_label, y_units), (x_values, x_label, x_units) = axes[1], axes[2]
    _xn, x_unit = _split_label(x_label, x_units)
    _yn, y_unit = _split_label(y_label, y_units)
    x_si_values, x_si = _si(x_values, x_unit)
    y_si_values, _y_si = _si(y_values, y_unit)
    width, height = _span(x_si_values), _span(y_si_values)
    sized = x_si in ("m",) and width > 0 and height > 0
    cube = np.moveaxis(data, 0, -1)[::-1]  # (rows from the top, columns, layers)
    if layers == 1:
        channels = [t.channel(part, values[:, :, 0], unit) for part, values, unit in
                    _parts(value_name, cube, value_unit)]
        if sized:
            return [t.image(path, format_name, channels, width, height, "m",
                            left=float(np.nanmin(x_si_values)), top=float(np.nanmin(y_si_values)),
                            metadata=metadata, name=name)]
        image = ImageData(name=name or path.name, source_path=path, source_format=format_name, channels=channels,
                          metadata=metadata, x_size=0.0, y_size=0.0,
                          axes=[Axis(name=_xn, unit=x_si, values=x_si_values),
                                Axis(name=_yn, unit=_y_si, values=y_si_values)])
        return [image]
    s_name, s_unit = _split_label(axes[0][1], axes[0][2])
    sweep_values, sweep_si = _si(axes[0][0], s_unit)
    channels = [t.channel(part, values, unit) for part, values, unit in _parts(value_name, cube, value_unit)]
    grid = t.grid(path, format_name, channels, Axis(name=s_name or "Layer", unit=sweep_si, values=sweep_values),
                  width if sized else 0.0, height if sized else 0.0, "m" if sized else "px",
                  left=float(np.nanmin(x_si_values)) if sized else 0.0,
                  top=float(np.nanmin(y_si_values)) if sized else 0.0, metadata=metadata, name=name)
    return [grid]


# ------------------------------------------------------------------ the older binary .uds
def read_legacy_uds(raw: bytes) -> tuple[str, np.ndarray, list[tuple[np.ndarray, str, str]], dict]:
    """(name, array, axes, information) of an older binary .uds (see the module)."""
    end = raw.find(b":HEADER_END:")
    if end < 0:
        raise ReaderError("The .uds header has no :HEADER_END: line (not a .uds file?)")
    start = raw.find(b"\n", end)
    start = len(raw) if start < 0 else start + 1
    lines = raw[:end].decode("utf-8", errors="replace").splitlines()
    if len(lines) < 3:
        raise ReaderError("The .uds header is too short")
    name = lines[0].strip()
    try:
        shape = tuple(int(v) for v in lines[1].split("=", 1)[1].split(","))
        dtype = np.dtype(lines[2].split("=", 1)[1].strip())
    except (IndexError, ValueError, TypeError) as exc:
        raise ReaderError(f"The .uds header cannot be read: {exc}") from exc
    if dtype.hasobject or any(n < 0 for n in shape):
        raise ReaderError("The .uds header gives an impossible array")
    count = math.prod(shape)
    if len(raw) - start < count * dtype.itemsize:
        raise ReaderError(f"The .uds file holds fewer values than its shape {shape} (cut short?)")
    data = np.frombuffer(raw, dtype=dtype, count=count, offset=start).reshape(shape)
    names, values, info, position = [], [], {}, 3
    if len(lines) > 4 and lines[3].lower().startswith("axis name=") and lines[4].lower().startswith("axis value="):
        names = [n for n in lines[3].split("=", 1)[1].split(",")] if lines[3].split("=", 1)[1] else []
        for text in (lines[4].split("=", 1)[1].split(";") if lines[4].split("=", 1)[1] else []):
            try:
                if "&" in text:  # (pairs: their first number)
                    values.append(np.array([float(p.split("&")[0]) for p in text.split(",")]))
                else:
                    values.append(np.array([float(v) for v in text.split(",")]))
            except ValueError:
                values.append(None)
        position = 5
    for line in lines[position:]:
        line = line.strip()
        if line in (":INFO_END:", ":PROC_HISTORY_END:"):
            break
        if "=" in line:
            key, value = line.split("=", 1)
            info[key.strip()] = value.strip()
    axes = []
    for k, n in enumerate(shape):
        label = names[k] if k < len(names) else ""
        axis = values[k] if k < len(values) and values[k] is not None and len(values[k]) == n else \
            np.arange(n, dtype=float)
        axes.append((axis, label, ""))
    return name, data, axes, info


# ------------------------------------------------------------------ HDF5
def _text(value, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _json(value, default):
    try:
        return json.loads(_text(value)) if value is not None else default
    except ValueError:
        return default


def read_uds_group(group) -> tuple[str, np.ndarray, list[tuple[np.ndarray, str, str]], dict]:
    """(name, array, axes, information) of a UDS stored in an HDF5 group (see the module)."""
    if "raw_data" not in group:
        raise ReaderError("No raw_data array in this HDF5 group (not a UDS item)")
    data = np.asarray(group["raw_data"][()])
    axes = []
    if "axes" in group:
        holder = group["axes"]
        for k in sorted(holder.keys(), key=lambda key: int(key) if key.isdigit() else 10 ** 6):
            axis = holder[k]
            axes.append((np.asarray(axis["values"][()], dtype=float).ravel() if "values" in axis else
                         np.arange(data.shape[len(axes)], dtype=float),
                         _text(axis.attrs.get("label")), _text(axis.attrs.get("units"))))
    info = _json(group.attrs.get("info"), {})
    return _text(group.attrs.get("name")), data, axes, info if isinstance(info, dict) else {}


def _uds_payloads(group, prefix: str = "") -> list[tuple[str, object]]:
    """Every UDS group below ``group`` (itself included), with the name of its place."""
    found = []
    if "raw_data" in group:
        found.append((prefix, group))
    for key in group.keys():
        child = group[key]
        if hasattr(child, "keys") and key != "axes":
            found += _uds_payloads(child, f"{prefix}/{key}" if prefix else key)
    return found


def read_hdf5(path: Path) -> list[SPMData]:
    """The UDS items of an HDF5 file of the program: a .uds, an .apws archive or a .scplot plot."""
    h5py = _h5py()
    out: list[SPMData] = []
    with h5py.File(path, "r") as handle:
        kind = _text(handle.attrs.get("type_id"))
        if "items" in handle and kind != "uds":  # a workspace archive
            items = handle["items"]
            for key in sorted(items.keys()):
                item = items[key]
                item_name = _text(item.attrs.get("alias")) or _text(item.attrs.get("name"), key)
                payload = item["payload"] if "payload" in item else item
                for place, group in _uds_payloads(payload):
                    name, data, axes, info = read_uds_group(group)
                    label = item_name if not place else f"{item_name} ({name or place})"
                    out += uds_datasets(path, label, data, axes, info)
        else:
            for place, group in _uds_payloads(handle):
                name, data, axes, info = read_uds_group(group)
                out += uds_datasets(path, name or (place or path.stem), data, axes, info)
    if not out:
        raise ReaderError(f"No data item found in {path.name}")
    return out


@register_reader
class UdsReader(FileReader):
    name = "UDS data"
    vendor = "UDS data files"
    patterns = ("*.uds",)
    data_kind = "mixed"
    experimental = True
    listed = False  # (user's wish: only its extension, under the table of Help ▸ Supported File Formats)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if not cls.matches_name(path):
            return 0
        return 95 if head.startswith(HDF5_MAGIC) or _legacy_head(head) else 20

    def read(self, path: Path) -> list[SPMData]:
        path = Path(path)
        raw = path.read_bytes()
        if raw.startswith(HDF5_MAGIC):
            return read_hdf5(path)
        name, data, axes, info = read_legacy_uds(raw)
        return uds_datasets(path, name or path.stem, data, axes, info)


@register_reader
class UdsWorkspaceReader(FileReader):
    name = "UDS workspace / plot"
    vendor = "UDS data files"
    patterns = ("*.apws", "*.scplot")
    data_kind = "mixed"
    experimental = True
    listed = False  # (only its extensions, under the table)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 95 if cls.matches_name(path) and head.startswith(HDF5_MAGIC) else 0

    def read(self, path: Path) -> list[SPMData]:
        return read_hdf5(Path(path))

