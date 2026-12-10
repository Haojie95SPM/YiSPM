# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""HDF5 / NeXus files (``.nxs``, ``.h5``; user's wish): processed data written for other programs — MATLAB
(``h5read``), Python (h5py, xarray), Origin (its HDF connector), Igor, Fiji, HDFView, NOMAD — and read again.  The
program's own format stays ``.yidata`` (the data with the window's look and editable processing); an HDF5 / NeXus file
holds the data, their axes and units, the file's header and the processing history.  Written from the published NeXus
conventions (NXentry, NXdata with its ``signal`` / ``axes`` attributes, ``<signal>_errors``, NXprocess,
NXcollection); no code of other programs.

Layout of a file written here::

    /                        @NX_class=NXroot @default=entry @creator="YiSPM 1.0" @file_time @file_name
    /entry                   NXentry @default=data: title, program_name (@version), source_file, source_format
    /entry/data              NXdata: the data (below) @signal @auxiliary_signals @axes @<axis>_indices
    /entry/topography        NXdata: a grid's topography (an image)
    /entry/parameters        NXdata: a grid's values per point (Z…), on its X and Y
    /entry/positions         a grid's tip positions (rows, columns, 2: x, y) in m
    /entry/process           NXprocess: program, version, date, the processing steps (one per line)
    /entry/info              NXcollection: the summary of the file (bias, setpoint, date…) as attributes
    /entry/original_header   NXcollection: the header of the file read, as groups and attributes (header_json: all of
                             it as JSON)
    /entry/yispm             NXcollection: layout_json — how the program rebuilds the dataset (other programs need not
                             read it)

The data (each array with ``units`` and ``long_name``; a channel σ(X) or "X error" written as ``X_errors``, NeXus's
uncertainty of X):

* an image: one array per channel [y, x], **row 0 at the bottom** (y increasing, as plotting programs draw it), on the
  axes ``x``, ``y`` (pixel centres, in the image's length unit, from its left and bottom edges — the scan frame's centre
  and rotation as attributes ``x_offset``, ``y_offset``, ``angle``); an image that is not a scan (curves turned into an
  image) on its own two axes;
* curves: one array per channel on the sweep axis (a channel with a sweep of its own: an NXdata group of its own,
  ``data_2``…);
* a grid spectroscopy: one array per channel [y, x, sweep] (row 0 at the bottom) on ``y``, ``x`` and the sweep (its
  values as recorded: uneven steps kept); a line spectroscopy, a gate dependent STS map: [point, sweep] on the line's
  own axis (the gate voltages, the distance along it);
* a movie: [frame, y, x] on ``frame``, ``y``, ``x``, the frames' names in ``frame_names``.

Files of other programs: the NXdata group of each NXentry (its ``@default``, else the first) is read — 1D: curves,
2D: an image (a scan when both axes are lengths), 3D: a grid [y, x, sweep] — with its auxiliary signals as channels.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import numpy as np

from ..core.data import Axis, Channel, GridData, ImageData, MovieData, SPMData, SpectrumData
from .registry import FileReader, ReaderError, register_reader

HDF5_MAGIC = b"\x89HDF\r\n\x1a\n"
EXTENSIONS = (".nxs", ".h5", ".hdf5", ".nx5")
FORMAT_VERSION = 1
COMPRESS_FROM = 4096   # arrays of more values than this: compressed (gzip, lossless)
MAX_ATTRIBUTE = 16000  # characters of a header value written as an attribute at most
LENGTHS = {"m": 1.0, "mm": 1e-3, "um": 1e-6, "µm": 1e-6, "μm": 1e-6, "nm": 1e-9, "pm": 1e-12, "Å": 1e-10,
           "angstrom": 1e-10, "Angstrom": 1e-10}
_ERROR = re.compile(r"^(?:σ\((?P<a>.+)\)|(?P<b>.+?) error)$")


def _h5py():
    try:
        import h5py
    except ImportError:  # (a requirement of the program; missing: said how to install it)
        raise ImportError("HDF5 files need the h5py package: pip install h5py") from None
    return h5py


# ------------------------------------------------------------------------------------------------- writing
def _name(text: str, taken: set[str]) -> str:
    """A name for an HDF5 object (letters, digits and _: NeXus's advice), not among ``taken`` (then added to it)."""
    spelled = []
    for character in str(text):  # (Greek letters by their names: Δ → Delta, μ → mu)
        name = unicodedata.name(character, "")
        if name.startswith("GREEK") or name == "MICRO SIGN":
            word = name.split()[-1] if name != "MICRO SIGN" else "MU"
            spelled.append(word.capitalize() if "CAPITAL" in name else word.lower())
        else:
            spelled.append(character)
    ascii_text = unicodedata.normalize("NFKD", "".join(spelled)).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9]+", "_", ascii_text).strip("_") or "signal"
    if base[0].isdigit():
        base = f"s_{base}"
    name, k = base, 2
    while name in taken:
        name, k = f"{base}_{k}", k + 1
    taken.add(name)
    return name


def _jsonable(value):
    """``value`` as JSON can hold it (arrays as lists — very large ones as a note —, paths and bytes as text)."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.tolist() if value.size <= 100_000 else f"<array {value.shape} {value.dtype}>"
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return str(value)


def _strings(texts) -> np.ndarray:
    """Texts as an HDF5 array of variable-length UTF-8 strings (h5py has no numpy unicode arrays)."""
    import h5py

    return np.array([str(t) for t in texts], dtype=h5py.string_dtype())


def _array(group, name: str, values, units: str = "", long_name: str = "", **attrs):
    values = np.asarray(values)
    if values.dtype.kind in "OUS":
        values = _strings(values.ravel()).reshape(values.shape)
    options = {"compression": "gzip", "compression_opts": 4, "shuffle": True} \
        if values.size > COMPRESS_FROM and values.dtype.kind in "fciub" else {}
    dataset = group.create_dataset(name, data=values, **options)
    if units:
        dataset.attrs["units"] = units
    if long_name:
        dataset.attrs["long_name"] = long_name
    for key, value in attrs.items():
        dataset.attrs[key] = value
    return dataset


def _group(parent, name: str, nx_class: str):
    group = parent.create_group(name)
    group.attrs["NX_class"] = nx_class
    return group


def _attribute_value(value):
    value = _jsonable(value)
    if isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, ensure_ascii=False)


def _collection(parent, name: str, mapping: dict, depth: int = 0) -> None:
    """A dict as an NXcollection: a group per nested dict, an attribute per value (lists and others as JSON)."""
    group = _group(parent, name, "NXcollection")
    taken: set[str] = set()
    for key, value in (mapping or {}).items():
        if isinstance(value, dict) and depth < 6:
            child = _name(key, taken)
            _collection(group, child, value, depth + 1)
            group[child].attrs["name"] = str(key)
        else:
            value = _attribute_value(value)
            if isinstance(value, str) and len(value) > MAX_ATTRIBUTE:  # (HDF5 attributes: 64 kB at most)
                value = value[:MAX_ATTRIBUTE] + " … (the whole header: header_json)"
            group.attrs[str(key).replace("/", "∕") or "(no name)"] = value


def _split_errors(channels: list[Channel]) -> tuple[list[int], dict[int, int]]:
    """The channels that are values and, for each, the channel of its uncertainty (σ(X), "X error")."""
    names = {c.name: k for k, c in enumerate(channels)}
    errors: dict[int, int] = {}
    for k, channel in enumerate(channels):
        match = _ERROR.match(channel.name)
        if match:
            base = names.get(match.group("a") or match.group("b"))
            if base is not None and base != k and channels[base].direction == channel.direction:
                errors[base] = k
    values = [k for k in range(len(channels)) if k not in errors.values()]
    return values, errors


def _signals(group, channels: list[Channel], shape_of, layout: list, path: str, flip: bool) -> list[str]:
    """Each channel as an array of ``group`` (its uncertainty as <name>_errors); the names of the value arrays."""
    taken = set(group.keys())
    values, errors = _split_errors(channels)
    names = []
    for k in values:
        channel = channels[k]
        name = _name(channel.label, taken)
        data = shape_of(np.asarray(channel.data))
        _array(group, name, data, channel.unit, channel.label, direction=channel.direction)
        layout.append({"index": k, "path": f"{path}/{name}", "flip": flip})
        names.append(name)
        if k in errors:
            error = channels[errors[k]]
            taken.add(f"{name}_errors")
            _array(group, f"{name}_errors", shape_of(np.asarray(error.data)), error.unit, error.label,
                   direction=error.direction)
            layout.append({"index": errors[k], "path": f"{path}/{name}_errors", "flip": flip})
    return names


def _set_signals(group, names: list[str], axes: list[str]) -> None:
    group.attrs["signal"] = names[0]
    if len(names) > 1:
        group.attrs["auxiliary_signals"] = _strings(names[1:])
    group.attrs["axes"] = _strings(axes)
    for k, axis in enumerate(axes):
        if axis != ".":
            group.attrs[f"{axis}_indices"] = k


def _image_axes(image: ImageData) -> tuple[tuple, tuple]:
    """((x values, name, unit), (y values bottom to top, name, unit)) of an image."""
    rows, cols = image.shape
    if image.axes:
        x_axis, y_axis = image.axes
        return ((np.asarray(x_axis.values, dtype=float), x_axis.name, x_axis.unit),
                (np.asarray(y_axis.values, dtype=float), y_axis.name, y_axis.unit))
    px = image.x_size / cols if cols else 1.0
    py = image.y_size / rows if rows else 1.0
    x0, y0 = image.origin
    return ((x0 + (np.arange(cols) + 0.5) * px, "X", image.xy_unit),
            (y0 + (np.arange(rows) + 0.5) * py, "Y", image.xy_unit))


def _write_image(parent, name: str, image: ImageData, layout: dict, path: str) -> None:
    group = _group(parent, name, "NXdata")
    (x, x_name, x_unit), (y, y_name, y_unit) = _image_axes(image)
    taken = {"x", "y"}
    x_key = "x" if not image.axes else _name(x_name, taken)
    y_key = "y" if not image.axes else _name(y_name, taken)
    channels: list = []
    names = _signals(group, image.channels, lambda a: a[::-1], channels, path, True)
    _array(group, x_key, x, x_unit, x_name)
    _array(group, y_key, y, y_unit, y_name)
    _set_signals(group, names, [y_key, x_key])
    if not image.axes:
        group.attrs["x_offset"], group.attrs["y_offset"] = float(image.x_offset), float(image.y_offset)
        group.attrs["angle"] = float(image.angle)
    layout.update(channels=channels)


def _write_spectrum(entry, spectrum: SpectrumData, layout: dict) -> None:
    base = np.asarray(spectrum.x.values, dtype=float)
    shared = all(c.x is None or (len(c.x) == len(base) and np.allclose(c.x, base, equal_nan=True))
                 for c in spectrum.channels)
    groups = [list(range(len(spectrum.channels)))] if shared else [[k] for k in range(len(spectrum.channels))]
    channels: list = []
    for g, members in enumerate(groups):
        name = "data" if g == 0 else f"data_{g + 1}"
        group = _group(entry, name, "NXdata")
        first = spectrum.channels[members[0]]
        x = base if shared or first.x is None else np.asarray(first.x, dtype=float)
        x_key = _name(spectrum.x.name or "x", set())
        part = [spectrum.channels[k] for k in members]
        local: list = []
        names = _signals(group, part, lambda a: a, local, f"/entry/{name}", False)
        for item in local:
            item["index"] = members[item["index"]]
        channels += local
        _array(group, x_key, x, spectrum.x.unit, spectrum.x.name)
        _set_signals(group, names, [x_key])
    layout.update(channels=channels)
    if spectrum.position is not None:
        _array(entry, "sample_position", np.asarray(spectrum.position, dtype=float), "m", "Tip position (x, y)")


def _line_axis(grid: GridData) -> tuple[np.ndarray, str, str]:
    if grid.line_axis is not None:
        return np.asarray(grid.line_axis.values, dtype=float), grid.line_axis.name, grid.line_axis.unit
    if grid.positions is not None:
        points = np.asarray(grid.positions, dtype=float)[0]
        steps = np.hypot(*np.diff(points, axis=0).T)
        return np.concatenate([[0.0], np.cumsum(steps)]), "Distance", "m"
    return np.arange(grid.shape[1], dtype=float), "Point", ""


def _write_grid(entry, grid: GridData, layout: dict) -> None:
    group = _group(entry, "data", "NXdata")
    ny, nx, _ns = grid.shape
    taken: set[str] = set()
    sweep_key = _name(grid.sweep.name or "sweep", taken)
    channels: list = []
    if grid.is_line:
        line, line_name, line_unit = _line_axis(grid)
        line_key = _name(line_name, taken)
        names = _signals(group, grid.channels, lambda a: a[0], channels, "/entry/data", False)
        _array(group, line_key, line, line_unit, line_name)
        _array(group, sweep_key, grid.sweep.values, grid.sweep.unit, grid.sweep.name)
        _set_signals(group, names, [line_key, sweep_key])
        layout["line"] = True
    else:
        if grid.x_size > 0 and grid.y_size > 0:
            x = (np.arange(nx) + 0.5) * grid.x_size / nx
            y = (np.arange(ny) + 0.5) * grid.y_size / ny
            unit = grid.xy_unit
        else:
            x, y, unit = np.arange(nx, dtype=float), np.arange(ny, dtype=float), ""
        names = _signals(group, grid.channels, lambda a: a[::-1], channels, "/entry/data", True)
        _array(group, "x", x, unit, "X")
        _array(group, "y", y, unit, "Y")
        _array(group, sweep_key, grid.sweep.values, grid.sweep.unit, grid.sweep.name)
        _set_signals(group, names, ["y", "x", sweep_key])
        group.attrs["x_offset"], group.attrs["y_offset"] = float(grid.x_offset), float(grid.y_offset)
        group.attrs["angle"] = float(grid.angle)
        layout["line"] = False
    layout.update(channels=channels)
    if grid.topography is not None and grid.topography.channels:
        topography: dict = {}
        _write_image(entry, "topography", grid.topography, topography, "/entry/topography")
        layout["topography"] = {"fields": _fields(grid.topography),
                                "channels": _channel_records(grid.topography.channels, topography["channels"]),
                                "metadata": _jsonable(grid.topography.metadata), "info": _jsonable(grid.topography.info)}
    if grid.parameters:
        params = _group(entry, "parameters", "NXdata")
        items: list = []
        flip = not grid.is_line
        names = _signals(params, grid.parameters, (lambda a: a[::-1]) if flip else (lambda a: a), items,
                         "/entry/parameters", flip)
        if grid.is_line:
            _set_signals(params, names, [".", "."])
        else:
            params["x"], params["y"] = group["x"], group["y"]  # (the grid's axes, linked)
            _set_signals(params, names, ["y", "x"])
        layout["parameters"] = items
    if grid.positions is not None:
        positions = np.asarray(grid.positions, dtype=float)
        _array(entry, "positions", positions[::-1] if not grid.is_line else positions, "m", "Tip positions (x, y)")
        layout["positions"] = {"path": "/entry/positions", "flip": not grid.is_line}


def _write_movie(entry, movie: MovieData, layout: dict) -> None:
    group = _group(entry, "data", "NXdata")
    frames = np.stack([np.asarray(c.data, dtype=float)[::-1] for c in movie.channels])
    first = movie.channels[0]
    _array(group, "frames", frames, first.unit, first.name)
    (x, _xn, x_unit), (y, _yn, y_unit) = _image_axes(movie)
    _array(group, "frame", np.arange(len(movie.channels), dtype=float), "", "Frame")
    _array(group, "x", x, x_unit, "X")
    _array(group, "y", y, y_unit, "Y")
    _array(group, "frame_names", np.array([movie.frame_name(k) for k in range(len(movie.channels))], dtype=object),
           long_name="The frames' names")
    _set_signals(group, ["frames"], ["frame", "y", "x"])
    group.attrs["frame_delay"] = float(movie.frame_delay)
    layout.update(channels=[{"index": k, "path": "/entry/data/frames", "frame": k, "flip": True}
                            for k in range(len(movie.channels))])


def _fields(dataset: SPMData) -> dict:
    """The dataset's values that are not arrays (name, frame, units…), as JSON can hold them."""
    skip = {"channels", "metadata", "info", "axes", "x", "sweep", "parameters", "topography", "positions",
            "line_axis"}
    return {f.name: _jsonable(getattr(dataset, f.name)) for f in dataclasses.fields(dataset) if f.name not in skip}


def _channel_records(channels: list[Channel], items: list) -> list[dict]:
    """Each channel's own values (name, unit, direction, notes) with where its array is."""
    by_index = {}
    for item in items:
        by_index.setdefault(item["index"], item)
    return [{"name": c.name, "unit": c.unit, "direction": c.direction, "meta": _jsonable(c.meta),
             "position": _jsonable(c.position), **{k: v for k, v in by_index.get(k, {}).items() if k != "index"}}
            for k, c in enumerate(channels)]


def write_nexus(path: str | Path, dataset: SPMData, processing: list[str] | tuple[str, ...] = (),
                source: str | Path = "") -> Path:
    """Write ``dataset`` as an HDF5 / NeXus file (see the module's description); ``processing``: the steps applied
    (written in the NXprocess group); ``source``: the file the data were read from."""
    h5py = _h5py()
    from .. import APP_NAME, __version__

    path = Path(path)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    layout: dict = {"format": FORMAT_VERSION, "class": type(dataset).__name__, "fields": _fields(dataset)}
    with h5py.File(path, "w") as f:
        f.attrs.update({"NX_class": "NXroot", "default": "entry", "file_name": path.name, "file_time": now,
                        "creator": f"{APP_NAME} {__version__}", "HDF5_Version": h5py.version.hdf5_version,
                        "h5py_version": h5py.version.version})
        entry = _group(f, "entry", "NXentry")
        entry.attrs["default"] = "data"
        entry["title"] = dataset.name
        entry["program_name"] = APP_NAME
        entry["program_name"].attrs["version"] = __version__
        entry["source_file"] = str(source or dataset.source_path)
        entry["source_format"] = dataset.source_format
        items: dict = {}
        if isinstance(dataset, MovieData):
            _write_movie(entry, dataset, items)
        elif isinstance(dataset, ImageData):
            _write_image(entry, "data", dataset, items, "/entry/data")
            if dataset.axes:
                layout["axes"] = [{"name": a.name, "unit": a.unit} for a in dataset.axes]
        elif isinstance(dataset, SpectrumData):
            _write_spectrum(entry, dataset, items)
            layout["x"] = {"name": dataset.x.name, "unit": dataset.x.unit}
            layout["channel_x"] = [None if c.x is None else _jsonable(np.asarray(c.x)) for c in dataset.channels]
        elif isinstance(dataset, GridData):
            _write_grid(entry, dataset, items)
            layout["sweep"] = {"name": dataset.sweep.name, "unit": dataset.sweep.unit}
            if dataset.line_axis is not None:
                layout["line_axis"] = {"name": dataset.line_axis.name, "unit": dataset.line_axis.unit,
                                       "values": _jsonable(np.asarray(dataset.line_axis.values))}
        else:
            raise ValueError(f"{type(dataset).__name__} data cannot be written as HDF5 / NeXus")
        layout["channels"] = _channel_records(dataset.channels, items.pop("channels"))
        if isinstance(dataset, GridData) and dataset.parameters:
            layout["parameters"] = _channel_records(dataset.parameters, items.pop("parameters"))
        layout.update(items)
        process = _group(entry, "process", "NXprocess")
        process["program"] = APP_NAME
        process["version"] = __version__
        process["date"] = now
        steps = [str(s) for s in processing] or [str(dataset.info.get("Processing", "") or "none")]
        notes = _group(process, "notes", "NXnote")
        notes["type"] = "text/plain"
        notes["data"] = "\n".join(steps)
        _array(process, "steps", np.array(steps, dtype=object), long_name="Processing steps, in order")
        _collection(entry, "info", dataset.info)
        _collection(entry, "original_header", dataset.metadata)
        entry["original_header"]["header_json"] = json.dumps(_jsonable(dataset.metadata), ensure_ascii=False)
        private = _group(entry, "yispm", "NXcollection")
        private.attrs["description"] = f"How {APP_NAME} rebuilds the dataset; other programs need not read it"
        private["layout_json"] = json.dumps(layout, ensure_ascii=False)
        private["info_json"] = json.dumps(_jsonable(dataset.info), ensure_ascii=False)
    return path


# ------------------------------------------------------------------------------------------------- reading
def _text(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, np.ndarray) and value.shape == ():
        return _text(value.item())
    return str(value)


def _read_array(f, item: dict) -> np.ndarray:
    data = np.asarray(f[item["path"]][item["frame"]] if "frame" in item else f[item["path"]][()])
    return data[::-1].copy() if item.get("flip") else data


def _channels(f, records: list[dict]) -> list[Channel]:
    out = []
    for record in records:
        position = record.get("position")
        data = _read_array(f, record)
        if data.dtype.kind != "c":
            data = data.astype(float, copy=False)
        out.append(Channel(name=record["name"], unit=record["unit"], direction=record.get("direction", ""), data=data,
                           meta=dict(record.get("meta") or {}), position=tuple(position) if position else None))
    return out


def _dataset_of(f, path: Path) -> SPMData:
    """A file written by this program: the dataset as it was."""
    layout = json.loads(_text(f["/entry/yispm/layout_json"][()]))
    if layout.get("format", 0) > FORMAT_VERSION:
        raise ReaderError("Written by a newer version of the program")
    metadata = json.loads(_text(f["/entry/original_header/header_json"][()]))
    info = json.loads(_text(f["/entry/yispm/info_json"][()]))
    fields = dict(layout["fields"])
    fields.pop("source_path", None)
    common = {"metadata": metadata, "info": info, "source_path": path}
    channels = _channels(f, layout["channels"])
    kind = layout["class"]
    for key in ("origin", "position", "frame_position"):
        if isinstance(fields.get(key), list):
            fields[key] = tuple(fields[key])
    if kind in ("ImageData", "MovieData"):
        axes = None
        if layout.get("axes"):
            group = f["/entry/data"]
            names = [_text(n) for n in group.attrs["axes"]]
            axes = [Axis(name=layout["axes"][0]["name"], unit=layout["axes"][0]["unit"], values=group[names[1]][()]),
                    Axis(name=layout["axes"][1]["name"], unit=layout["axes"][1]["unit"], values=group[names[0]][()])]
        cls = MovieData if kind == "MovieData" else ImageData
        return cls(**fields, **common, channels=channels, axes=axes)
    if kind == "SpectrumData":
        group = f["/entry/data"]
        names = [_text(n) for n in group.attrs["axes"]]
        x = Axis(name=layout["x"]["name"], unit=layout["x"]["unit"], values=group[names[0]][()])
        for channel, own in zip(channels, layout.get("channel_x") or []):
            if own is not None:
                channel.x = np.asarray(own, dtype=float)
        return SpectrumData(**fields, **common, channels=channels, x=x)
    if kind == "GridData":
        group = f["/entry/data"]
        names = [_text(n) for n in group.attrs["axes"]]
        sweep = Axis(name=layout["sweep"]["name"], unit=layout["sweep"]["unit"], values=group[names[-1]][()])
        if layout.get("line"):
            for channel in channels:
                channel.data = channel.data[np.newaxis]
        parameters = _channels(f, layout.get("parameters") or [])
        if layout.get("line"):
            for channel in parameters:
                channel.data = np.atleast_2d(channel.data)
        topography = None
        if layout.get("topography"):
            t = layout["topography"]
            t_fields = dict(t["fields"])
            t_fields.pop("source_path", None)
            if isinstance(t_fields.get("origin"), list):
                t_fields["origin"] = tuple(t_fields["origin"])
            topography = ImageData(**t_fields, source_path=path, metadata=t.get("metadata") or {},
                                   info=t.get("info") or {}, channels=_channels(f, t["channels"]))
        positions = None
        if layout.get("positions"):
            positions = _read_array(f, layout["positions"])
        line_axis = None
        if layout.get("line_axis"):
            a = layout["line_axis"]
            line_axis = Axis(name=a["name"], unit=a["unit"], values=np.asarray(a["values"], dtype=float))
        return GridData(**fields, **common, channels=channels, sweep=sweep, parameters=parameters,
                        topography=topography, positions=positions, line_axis=line_axis)
    raise ReaderError(f"Unknown kind of data {kind!r}")


def _length_factor(unit: str) -> float | None:
    return LENGTHS.get(unit.strip()) if unit else None


def _generic(entry, path: Path, h5py) -> SPMData | None:
    """The NXdata group of an entry written by another program, as curves, an image or a grid."""
    name = _text(entry.attrs.get("default", ""))
    group = entry.get(name) if name else None
    if group is None or _text(group.attrs.get("NX_class", "")) != "NXdata":
        group = next((g for g in entry.values() if isinstance(g, h5py.Group)
                      and _text(g.attrs.get("NX_class", "")) == "NXdata"), None)
    if group is None:
        return None
    signal = _text(group.attrs.get("signal", ""))
    if not signal or signal not in group:  # (an older convention: the array with @signal = 1)
        signal = next((k for k, v in group.items() if isinstance(v, h5py.Dataset)
                       and str(v.attrs.get("signal", "")).strip() in ("1", "b'1'")), "")
    if not signal:
        return None
    axes = group.attrs.get("axes", [])
    axes = [_text(a) for a in (axes if not isinstance(axes, (str, bytes)) else _text(axes).split(":"))]
    extra = [_text(a) for a in group.attrs.get("auxiliary_signals", [])]
    data = np.asarray(group[signal][()])
    title = _text(entry["title"][()]) if "title" in entry else path.stem

    def channel(key):
        array = np.asarray(group[key][()], dtype=float)
        return Channel(name=_text(group[key].attrs.get("long_name", key)), unit=_text(group[key].attrs.get("units", "")),
                       data=array)

    def axis(k, length):
        key = axes[k] if k < len(axes) else "."
        if key != "." and key in group:
            values = np.asarray(group[key][()], dtype=float).ravel()
            if len(values) == length + 1:  # (bin edges: their centres)
                values = 0.5 * (values[1:] + values[:-1])
            if len(values) == length:
                return values, _text(group[key].attrs.get("long_name", key)), _text(group[key].attrs.get("units", ""))
        return np.arange(length, dtype=float), f"Index {k}", ""

    keys = [signal] + [k for k in extra if k in group and np.asarray(group[k]).shape == data.shape]
    common = {"name": title, "source_path": path, "source_format": "HDF5 / NeXus",
              "metadata": {"File": {"NXdata": group.name, "signal": signal, "axes": axes}}, "info": {}}
    if data.ndim == 1:
        x, x_name, x_unit = axis(0, len(data))
        return SpectrumData(**common, channels=[channel(k) for k in keys], x=Axis(name=x_name, unit=x_unit, values=x))
    if data.ndim == 2:
        (y, y_name, y_unit), (x, x_name, x_unit) = axis(0, data.shape[0]), axis(1, data.shape[1])
        rising = len(y) < 2 or y[-1] >= y[0]
        channels = [channel(k) for k in keys]
        for c in channels:
            c.data = c.data[::-1] if rising else c.data  # (row 0 on top, as the program keeps images)
        fx, fy = _length_factor(x_unit), _length_factor(y_unit)
        if fx and fy and len(x) > 1 and len(y) > 1:
            px, py = abs(x[1] - x[0]) * fx, abs(y[1] - y[0]) * fy
            return ImageData(**common, channels=channels, x_size=px * len(x), y_size=py * len(y), xy_unit="m",
                             origin=(min(x[0], x[-1]) * fx - px / 2, min(y[0], y[-1]) * fy - py / 2))
        y_up = y if rising else y[::-1]
        return ImageData(**common, channels=channels, x_size=0.0, y_size=0.0,
                         axes=[Axis(name=x_name, unit=x_unit, values=x), Axis(name=y_name, unit=y_unit, values=y_up)])
    if data.ndim == 3:
        (y, _yn, y_unit), (x, _xn, x_unit), (s, s_name, s_unit) = (axis(0, data.shape[0]), axis(1, data.shape[1]),
                                                                   axis(2, data.shape[2]))
        rising = len(y) < 2 or y[-1] >= y[0]
        channels = [channel(k) for k in keys]
        for c in channels:
            c.data = c.data[::-1] if rising else c.data
        fx, fy = _length_factor(x_unit), _length_factor(y_unit)
        size = {}
        if fx and fy and len(x) > 1 and len(y) > 1:
            size = {"x_size": abs(x[1] - x[0]) * fx * len(x), "y_size": abs(y[1] - y[0]) * fy * len(y)}
        return GridData(**common, channels=channels, sweep=Axis(name=s_name, unit=s_unit, values=s), **size)
    return None


def read_nexus(path: str | Path) -> list[SPMData]:
    """The datasets of an HDF5 / NeXus file: those written by this program as they were, the NXdata of others."""
    h5py = _h5py()
    path = Path(path)
    out: list[SPMData] = []
    with h5py.File(path, "r") as f:
        entries = [g for g in f.values() if isinstance(g, h5py.Group) and _text(g.attrs.get("NX_class", "")) == "NXentry"]
        for entry in entries:
            if "yispm" in entry and "layout_json" in entry["yispm"]:
                out.append(_dataset_of(f, path) if entry.name == "/entry" else _generic(entry, path, h5py))
            else:
                dataset = _generic(entry, path, h5py)
                if dataset is not None:
                    out.append(dataset)
    out = [d for d in out if d is not None]
    if not out:
        raise ReaderError("No data found (no NXentry with an NXdata group of 1, 2 or 3 dimensions)")
    return out


@register_reader
class NexusReader(FileReader):
    """HDF5 / NeXus files (see the module's description)."""

    name = "HDF5 / NeXus data"
    vendor = "NeXus (HDF5), also written by this program"
    patterns = tuple(f"*{e}" for e in EXTENSIONS)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 90 if cls.matches_name(path) and head.startswith(HDF5_MAGIC) else 0

    def read(self, path: Path) -> list[SPMData]:
        return read_nexus(path)
