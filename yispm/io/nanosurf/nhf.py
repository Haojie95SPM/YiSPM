# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Files of the newer acquisition software (``.nhf``, HDF5).

Layout, from the manufacturer's published readers (MIT); no example file was available (docs/FILE_FORMATS.md):

* An HDF5 file whose attributes ``nsf_file_version_major`` / ``_minor`` give its version (1.1, 2.x).
* Each measurement is a group — named by its attribute ``measurement_name`` (``name`` in 1.1), of a kind:
  ``group_type`` (2.x) or ``measurement_type`` (1.1) ``image_line_based``, ``spectroscopy`` (``spectroscopy_grid``),
  ``wavemode_nma`` — with the frame as attributes: ``rect_axis_size`` [lines, points] and ``rect_axis_range``
  [height, width] in m (1.1: ``image_points_per_line``, ``image_number_of_lines``, ``image_size_x`` / ``_y``;
  ``grid_number_of_columns`` / ``_rows``, ``grid_width`` / ``_height``), ``scanner_offset_x`` / ``_y`` (m), the
  rotation ``rect_rotation`` or ``scanner_rotation`` (taken in degrees: **not checked**), the probe's
  ``spm_probe_calibration_spring_constant`` and ``_deflection_sensitivity``.  Its segments are sub-groups
  (``segment_name``; ``name`` in 1.1): Forward and Backward for images, the parts of the curves for spectroscopy.
  A group whose ``group_type`` is ``calibration`` holds the conversions between signals.
* A channel is a dataset (``signal_name``; ``name`` in 1.1) of integers or floats.  Its values: the integer type's
  range mapped onto [``signal_calibration_min``, ``signal_calibration_max``] (``base_calibration_…`` in 1.1) in
  ``signal_calibration_unit`` ("meter (m)": the symbol in brackets).  In 2.x the type's extreme value (the dataset's
  fill value) means "not measured" and is left out of the range.  A channel whose ``signal_selected`` is not its
  ``signal_id`` goes on through the calibration's conversions (``signal_source_id`` → ``signal_sink_id``:
  ``linear`` a·x + b, ``linear_non_invertible``, ``exponential`` b·exp((x − c)/a), ``logarithmic`` a·ln(x/b) + c;
  ``signal_invertibility`` right, left or two_way: which ways they may be used).
* Images: the points of each line, line after line, the first line at the bottom (the manufacturer's reader turns
  every image upside down, whatever the scan direction).  A stopped scan: the lines missing are empty.
* Spectroscopy: every curve of a segment one after the other in each channel; their lengths in the segment's dataset
  whose ``dataset_block_size_id`` is the channels' ``dataset_block_size_source`` (empty: ``dataset_block_size_max``
  values each); 1.1: the datasets ``channel_data_offsets`` and ``number_of_datapoints_acquired``.  The points of a
  grid in snake order from the bottom-left corner (``signal_data_pattern``), their places in the measurement's
  ``coordinates_x`` / ``coordinates_y`` when there are any; the curves against ``Position Z``.
* WaveMode NMA: its image channels; the curves stored for every pixel are not read.
"""

from __future__ import annotations

import json
import math
import re
from collections import deque
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ...core.units import parse_unit
from .._common import check_size, common_axis
from ..registry import FileReader, ReaderError, register_reader

HDF5_MAGIC = b"\x89HDF\r\n\x1a\n"
META_NAME = re.compile(r"^[a-z0-9_]+$")  # datasets of offsets, block sizes, per-curve values: not channels
FORWARD = ("forward", "approach", "advance", "extend", "ext", "trace")
BACKWARD = ("backward", "retract", "ret", "retrace", "withdraw")
Z_NAMES = ("position z", "z-axis", "z axis", "z sensor", "z position", "height")
MAX_RESAMPLING = 4  # a grid's common Z axis has at most this many times the points of a curve
MAX_TEXT = 200
# what h5py raises reading a damaged file (a broken link gives None for a group's member: AttributeError)
DAMAGED_HDF5 = (OSError, RuntimeError, KeyError, ValueError, AttributeError, TypeError)


def _h5py():
    try:
        import h5py  # (a requirement of the program)
    except ImportError:
        raise ReaderError("These files are HDF5 files: they need the h5py package (pip install h5py)") from None
    return h5py


def _text(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, np.ndarray) and value.size == 1:
        return _text(value.reshape(-1)[0])
    return str(value)


def _plain(value):
    """An attribute as a plain value for the Info tab (texts decoded, long texts shortened)."""
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, np.ndarray):
        value = value.tolist() if value.size <= 16 else f"array {value.shape}"
    if isinstance(value, str) and len(value) > MAX_TEXT:
        value = f"{value[:MAX_TEXT]}… ({len(value)} characters)"
    return value


def _number(attrs, key: str, default: float = math.nan) -> float:
    try:
        value = attrs[key]
    except KeyError:
        return default
    try:
        return float(np.asarray(value, dtype=float).reshape(-1)[0])
    except (TypeError, ValueError, IndexError):
        return default


def unit_of(text) -> tuple[float, str]:
    """"meter (m)" -> (1, "m"); "nanometer (nm)" -> (1e-9, "m"); "degree (°)" -> (1, "deg")."""
    text = _text(text).strip()
    found = re.findall(r"\(([^()]+)\)", text)
    symbol = (found[0] if found else text).strip()
    if symbol in ("°", "deg", "degree"):
        return 1.0, "deg"
    if symbol.lower() in ("int", ""):
        return 1.0, ""
    return parse_unit(symbol)


def _direction(segment: str) -> str:
    word = segment.strip().lower().split(" ")[0] if segment.strip() else ""
    return "forward" if word in FORWARD else "backward" if word in BACKWARD else ""


# ----------------------------------------------------------------------- calibration
class _Calibration:
    """The conversions of the calibration group: {signal: [(target signal, unit, kind, parameters, forward)]}."""

    def __init__(self, h5file):
        self.graph: dict[str, list] = {}
        for group in h5file.values():
            if not hasattr(group, "values") or _text(group.attrs.get("group_type", "")) != "calibration":
                continue
            for dataset in group.values():
                a = dataset.attrs
                try:
                    source, sink = _text(a["signal_source_id"]), _text(a["signal_sink_id"])
                    kind, way = _text(a["signal_mapping_type"]), _text(a["signal_invertibility"])
                    parameters = [float(v) for v in np.asarray(a["signal_mapping_parameters"]).reshape(-1)]
                    sink_unit, source_unit = a.get("signal_sink_unit", ""), a.get("signal_source_unit", "")
                except (KeyError, TypeError, ValueError):
                    continue
                if way in ("right", "two_way"):
                    self.graph.setdefault(source, []).append((sink, sink_unit, kind, parameters, True))
                if way in ("left", "two_way"):
                    self.graph.setdefault(sink, []).append((source, source_unit, kind, parameters, False))

    def path(self, source: str, target: str) -> list | None:
        """The conversions from ``source`` to ``target`` (the shortest way), None if there is none."""
        paths, queue = {source: []}, deque([source])
        while queue:
            signal = queue.popleft()
            for step in self.graph.get(signal, []):
                if step[0] not in paths:
                    paths[step[0]] = paths[signal] + [step]
                    queue.append(step[0])
        return paths.get(target)

    @staticmethod
    def apply(step, values: np.ndarray) -> np.ndarray:
        _, _, kind, p, forward = step
        if kind in ("linear", "linear_non_invertible"):
            if not forward and kind == "linear_non_invertible":
                raise ReaderError("A conversion that cannot be inverted is used backwards")
            return values * p[0] + p[1] if forward else (values - p[1]) / p[0]
        if kind in ("exponential", "logarithmic") and len(p) >= 3:
            exponential = (kind == "exponential") == forward
            with np.errstate(invalid="ignore", divide="ignore"):
                return p[1] * np.exp((values - p[2]) / p[0]) if exponential else p[0] * np.log(values / p[1]) + p[2]
        raise ReaderError(f"Conversion of kind {kind!r} is not supported")


def _type_range(dtype: np.dtype, version: tuple[int, int]) -> tuple[float, float]:
    """The raw values mapped onto the calibration's range: the integer type's range (2.x: without its extreme value,
    which means "not measured"); floats: [0, 1]."""
    if not np.issubdtype(dtype, np.integer):
        return 0.0, 1.0
    info = np.iinfo(dtype)
    if version >= (2, 0):
        return (0.0, float(info.max) - 1.0) if info.min == 0 else (float(info.min) + 1.0, float(info.max))
    return float(info.min), float(info.max)


class _File:
    def __init__(self, h5file, version: tuple[int, int]):
        self.h5, self.version = h5file, version
        self.calibration = _Calibration(h5file)

    def channel_values(self, dataset, selection=slice(None)) -> tuple[np.ndarray, str, str]:
        """(values in SI with NaN where nothing was measured, SI unit, how they were converted)."""
        attrs = dataset.attrs
        raw = np.asarray(dataset[selection])
        dtype = raw.dtype
        invalid = None
        if np.issubdtype(dtype, np.integer):
            info = np.iinfo(dtype)
            if self.version >= (2, 0):  # ("not measured": the type's extreme value, its smallest or for unsigned
                invalid = raw == (info.min if info.min < 0 else info.max)  # integers its largest)
            elif info.min < 0:
                invalid = raw == info.min  # (1.1: the lines never measured hold the minimum)
        values = raw.astype(float)
        selected, own = _text(attrs.get("signal_selected", "")), _text(attrs.get("signal_id", ""))
        steps = self.calibration.path(own, selected) if selected and own and selected != own else None
        prefix = "signal" if "signal_calibration_min" in attrs else "base"
        low, high = attrs.get(f"{prefix}_calibration_min"), attrs.get(f"{prefix}_calibration_max")
        unit_text = attrs.get(f"{prefix}_calibration_unit", attrs.get("signal_unit", ""))
        if steps:  # (the conversions start from the stored values: the channel's own signal)
            for step in steps:
                values = self.calibration.apply(step, values)
            unit_text = steps[-1][1]
            how = f"{own} → {selected} ({len(steps)} conversion{'s' if len(steps) > 1 else ''})"
        elif low is not None and high is not None and _text(unit_text).strip().lower() != "int":
            raw_low, raw_high = _type_range(dtype, self.version)
            values = (values - raw_low) * ((float(high) - float(low)) / (raw_high - raw_low)) + float(low)
            how = f"raw {raw_low:g}…{raw_high:g} → {float(low):g}…{float(high):g} {_text(unit_text)}"
        else:
            how = "as stored"
        factor, unit = unit_of(unit_text)
        values = values * factor
        if invalid is not None and invalid.any():
            values[invalid] = np.nan
        return values, unit, how


# ----------------------------------------------------------------------- the file's parts
def _channels(group, version: tuple[int, int]) -> dict:
    """The channels of a group: {name: dataset}."""
    key = "signal_name" if version >= (2, 0) else "name"
    out = {}
    for dataset in group.values():
        if not hasattr(dataset, "dtype"):
            continue
        name = _text(dataset.attrs.get(key, dataset.attrs.get("signal_name", dataset.attrs.get("name", ""))))
        if name and not META_NAME.match(name):
            out[name] = dataset
    return out


def _segments(group, version: tuple[int, int]) -> dict:
    out = {}
    for item in group.values():
        if hasattr(item, "dtype"):
            continue
        base = _text(item.attrs.get("segment_name", item.attrs.get("name", item.name.rsplit("/", 1)[-1])))
        name, number = base, 2
        while name in out:  # (segments of the same name, e.g. two "Wait")
            name, number = f"{base} {number}", number + 1
        out[name] = item
    return out


def _shape(group, segments: dict) -> tuple[int, int]:
    """(lines, points) of an image or a grid."""
    for attrs in [group.attrs] + [s.attrs for s in segments.values()]:
        if "rect_axis_size" in attrs:
            size = np.asarray(attrs["rect_axis_size"]).reshape(-1)
            return int(size[0]), int(size[1])
        if "image_points_per_line" in attrs:
            return int(_number(attrs, "image_number_of_lines", 1)), int(_number(attrs, "image_points_per_line", 1))
        if "grid_number_of_columns" in attrs:
            return int(_number(attrs, "grid_number_of_rows", 1)), int(_number(attrs, "grid_number_of_columns", 1))
    return 1, 1


def _range(group) -> tuple[float, float]:
    """(width, height) in m."""
    a = group.attrs
    if "rect_axis_range" in a:
        size = np.asarray(a["rect_axis_range"], dtype=float).reshape(-1)
        return float(size[1]), float(size[0])
    if "image_size_x" in a:
        return _number(a, "image_size_x", 0.0), _number(a, "image_size_y", 0.0)
    if "grid_width" in a:
        return _number(a, "grid_width", 0.0), _number(a, "grid_height", 0.0)
    return 0.0, 0.0


def _attributes(item) -> dict:
    out = {}
    for key, value in item.attrs.items():
        text = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
        if key in ("segment_configuration", "scan_configuration") and isinstance(text, str):
            try:  # (JSON of the segment's settings: {"property": {name: {"value", "unit"}}})
                settings = json.loads(text).get("property", {})
                out[key] = {name: (f"{v.get('value')} {v.get('unit', '')}".strip() if isinstance(v, dict) else _plain(v))
                            for name, v in settings.items()}
                continue
            except (ValueError, AttributeError):
                pass
        out[key] = _plain(value)
    return out


@register_reader
class NanosurfNhfReader(FileReader):
    name = "Studio data (HDF5)"
    vendor = "Nanosurf"
    patterns = ("*.nhf",)
    data_kind = "mixed"
    experimental = True  # (no example file: written from the manufacturer's published readers)

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.startswith(HDF5_MAGIC):
            return 100 if cls.matches_name(path) else 0
        return 10 if cls.matches_name(path) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        h5py = _h5py()
        try:
            h5file = h5py.File(path, "r")
        except OSError as exc:
            raise ReaderError(f"Not a readable HDF5 file ({exc})") from exc
        with h5file:
            try:
                return self._read(path, h5file)
            except DAMAGED_HDF5 as exc:  # (what h5py raises on a damaged file: a broken link, a cut block...)
                raise ReaderError(f"The HDF5 file seems damaged ({type(exc).__name__}: {exc})") from exc

    def _read(self, path: Path, h5file) -> list:
        try:
            version = (int(_number(h5file.attrs, "nsf_file_version_major")),
                       int(_number(h5file.attrs, "nsf_file_version_minor")))
        except (ValueError, OverflowError):
            version = (0, 0)
        if version == (0, 0) and "nsf_file_version_major" not in h5file.attrs:
            raise ReaderError("An HDF5 file without the version of these files (nsf_file_version_major)")
        if not (version == (1, 1) or (2, 0) <= version < (3, 0)):
            raise ReaderError(f"File version {version[0]}.{version[1]}: only versions 1.1 and 2.x are known")
        nhf = _File(h5file, version)
        file_attrs = _attributes(h5file)
        datasets, notes = [], []
        for key, group in h5file.items():
            if hasattr(group, "dtype") or _text(group.attrs.get("group_type", "")) in ("calibration", "analysis"):
                continue
            kind = _text(group.attrs.get("group_type", group.attrs.get("measurement_type", "")))
            name = _text(group.attrs.get("measurement_name", group.attrs.get("name", key)))
            try:
                if kind.startswith("spectroscopy"):
                    found = self._spectroscopy(path, nhf, group, name, file_attrs)
                elif kind in ("image_line_based", "wavemode_nma") or not kind:
                    found = self._image(path, nhf, group, name, kind, file_attrs)
                else:
                    notes.append(f"measurement {name!r} of kind {kind!r} not read")
                    continue
            except ReaderError as exc:
                notes.append(f"{name}: {exc}")
                continue
            except DAMAGED_HDF5 as exc:  # (a damaged measurement: the others still count)
                notes.append(f"{name}: damaged data ({type(exc).__name__}: {exc})")
                continue
            if found is not None:
                datasets.append(found)
        if not datasets:
            raise ReaderError("No measurement could be read" + (f" ({'; '.join(notes)})" if notes else ""))
        if notes:
            for dataset in datasets:
                dataset.info["Not read"] = "; ".join(notes)
        return datasets

    # ----------------------------------------------------------------- information
    @staticmethod
    def _info(group, name: str, kind: str, version: tuple[int, int]) -> dict:
        info: dict = {"Measurement": name, "File version": f"{version[0]}.{version[1]}"}
        if kind:
            info["Kind"] = kind.replace("_", " ")
        a = group.attrs
        spring = _number(a, "spm_probe_calibration_spring_constant")
        if math.isfinite(spring) and spring > 0:
            info["Spring constant"] = (spring, "N/m")
        sensitivity = _number(a, "spm_probe_calibration_deflection_sensitivity")
        if math.isfinite(sensitivity) and sensitivity > 0:
            info["Deflection sensitivity"] = (sensitivity, "m/V")
        return info

    @staticmethod
    def _frame(group) -> tuple[float, float, float, float, float]:
        width, height = _range(group)
        offset = (_number(group.attrs, "scanner_offset_x", 0.0), _number(group.attrs, "scanner_offset_y", 0.0))
        angle = _number(group.attrs, "scanner_rotation", _number(group.attrs, "rect_rotation", 0.0))
        return width, height, offset[0], offset[1], angle if math.isfinite(angle) else 0.0

    # ----------------------------------------------------------------- images
    def _image(self, path, nhf: _File, group, name: str, kind: str, file_attrs: dict) -> ImageData | None:
        segments = _segments(group, nhf.version)
        lines, points = _shape(group, segments)
        if lines < 1 or points < 1:
            raise ReaderError("no image size")
        check_size(lines * points)
        channels, skipped, notes = [], [], []
        rank = {"forward": 0, "backward": 1, "": 2}  # (forward first, whatever the order of the groups in the file)
        for segment_name, segment in sorted(segments.items(), key=lambda item: rank[_direction(item[0])]):
            direction = _direction(segment_name)
            for channel_name, dataset in _channels(segment, nhf.version).items():
                count = int(np.prod(dataset.shape))
                if count > lines * points:  # (curves stored at every pixel: WaveMode NMA)
                    skipped.append(f"{channel_name} ({segment_name})")
                    continue
                values, unit, how = nhf.channel_values(dataset)
                values = values.reshape(-1)
                if values.size < lines * points:
                    notes.append(f"{channel_name}: {values.size // points} of {lines} lines")
                    values = np.concatenate([values, np.full(lines * points - values.size, np.nan)])
                data = values.reshape(lines, points)[::-1]  # (the first line is the bottom one)
                label = channel_name if direction else f"{channel_name} ({segment_name})"
                channels.append(Channel(name=label, unit=unit or "a.u.", data=np.ascontiguousarray(data),
                                        direction=direction, meta={"Segment": segment_name, "Conversion": how}))
        if not channels:
            if skipped:
                raise ReaderError("only the curves stored at every pixel, which are not read")
            return None
        width, height, x0, y0, angle = self._frame(group)
        info = self._info(group, name, kind, nhf.version)
        if notes:
            info["Note"] = "incomplete image: " + "; ".join(notes) + " (the rest empty)"
        if skipped:
            info["Not shown"] = "curves stored at every pixel: " + ", ".join(skipped)
        metadata = {"File": file_attrs, "Measurement": _attributes(group),
                    "Segments": {n: _attributes(s) for n, s in segments.items()}}
        return ImageData(name=f"{path.name} ({name})", source_path=path, source_format=self.name, channels=channels,
                         metadata=metadata, info=info, x_size=width or float(points), y_size=height or float(lines),
                         xy_unit="m" if width else "", x_offset=x0, y_offset=y0, angle=angle)

    # ----------------------------------------------------------------- spectroscopy
    @staticmethod
    def _blocks(segment, channels: dict, version: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
        """(start, count) of every curve of a segment."""
        first = next(iter(channels.values()), None)
        if first is None:
            return np.zeros(0, int), np.zeros(0, int)
        datasets = {k: v for k, v in segment.items() if hasattr(v, "dtype")}
        if "channel_data_offsets" in datasets and "number_of_datapoints_acquired" in datasets:  # (1.1)
            starts = np.asarray(datasets["channel_data_offsets"][()], dtype=np.int64).reshape(-1)
            counts = np.asarray(datasets["number_of_datapoints_acquired"][()], dtype=np.int64).reshape(-1)
            return starts[:counts.size], counts[:starts.size]
        source = first.attrs.get("dataset_block_size_source")
        if source is not None:
            for dataset in datasets.values():
                if _text(dataset.attrs.get("dataset_block_size_id", "")) == _text(source):
                    if dataset.shape and dataset.shape[0] > 0:
                        counts = np.asarray(dataset[()], dtype=np.int64).reshape(-1)
                        return np.concatenate([[0], np.cumsum(counts)[:-1]]), counts
                    size = int(_number(dataset.attrs, "dataset_block_size_max", 0))
                    number = int(np.prod(first.shape)) // max(size, 1)
                    return np.arange(number, dtype=np.int64) * size, np.full(number, size, dtype=np.int64)
        count = int(_number(segment.attrs, "number_of_datapoints_acquired", np.prod(first.shape)))
        return np.zeros(1, dtype=np.int64), np.array([min(count, int(np.prod(first.shape)))], dtype=np.int64)

    def _spectroscopy(self, path, nhf: _File, group, name: str, file_attrs: dict):
        segments = _segments(group, nhf.version)
        lines, points = _shape(group, segments)
        curves: dict[str, dict[str, list[np.ndarray]]] = {}  # segment -> signal -> curves
        units: dict[str, str] = {}
        snake = True
        skipped = []
        rank = {"forward": 0, "backward": 1, "": 2}  # (the approach first, whatever the order of the groups)
        for segment_name, segment in sorted(segments.items(), key=lambda item: rank[_direction(item[0])]):
            channels = _channels(segment, nhf.version)
            if not channels:
                continue
            if not _direction(segment_name):
                skipped.append(segment_name)
                continue
            starts, counts = self._blocks(segment, channels, nhf.version)
            check_size(int(counts.sum()) * len(channels))
            curves[segment_name] = {}
            for channel_name, dataset in channels.items():
                if "signal_data_pattern" in dataset.attrs:
                    snake = "snake" in _text(dataset.attrs["signal_data_pattern"]).lower()
                values, unit, _how = nhf.channel_values(dataset)
                values = values.reshape(-1)
                units[channel_name] = unit or "a.u."
                curves[segment_name][channel_name] = [values[s:s + c] for s, c in zip(starts, counts)]
        if not curves:
            raise ReaderError("no approach or retract curves" + (f" (segments {', '.join(skipped)})" if skipped else ""))
        names = list(next(iter(curves.values())))
        z_name = next((n for n in names if n.strip().lower() in Z_NAMES), None)
        n_curves = max(len(c) for signals in curves.values() for c in signals.values())
        info = self._info(group, name, "spectroscopy", nhf.version)
        info["Segments"] = ", ".join(f"{s} ({_direction(s)})" for s in curves) + (
            f"; not shown: {', '.join(skipped)}" if skipped else "")
        metadata = {"File": file_attrs, "Measurement": _attributes(group),
                    "Segments": {n: _attributes(s) for n, s in segments.items()}}
        if n_curves == 1:
            return self._single(path, name, curves, units, z_name, info, metadata, group)
        return self._grid(path, name, curves, units, z_name, info, metadata, group, lines, points, n_curves, snake)

    def _single(self, path, name, curves, units, z_name, info, metadata, group) -> SpectrumData:
        channels = []
        axis = None
        for segment_name, signals in curves.items():
            direction = _direction(segment_name)
            z = signals[z_name][0] if z_name and signals.get(z_name) else None
            for signal, values in signals.items():
                if signal == z_name or not values or not values[0].size:
                    continue
                x = z if z is not None else np.arange(float(values[0].size))
                if axis is None:
                    axis = x
                same = x.size == axis.size and np.array_equal(x, axis, equal_nan=True)
                channels.append(Channel(name=signal, unit=units[signal], data=values[0].copy(), direction=direction,
                                        x=None if same else x.copy(), meta={"Segment": segment_name}))
        if not channels or axis is None:
            raise ReaderError("no curve values")
        position = None
        coordinates = self._coordinates(group)
        if coordinates is not None:
            position = (float(coordinates[0][0]), float(coordinates[1][0]))
        return SpectrumData(name=f"{path.name} ({name})", source_path=path, source_format=self.name,
                            channels=channels, metadata=metadata, info=info, position=position,
                            x=Axis(name=z_name or "Point", unit=units.get(z_name, "") if z_name else "", values=axis))

    def _grid(self, path, name, curves, units, z_name, info, metadata, group, lines, points, n_curves, snake):
        if lines * points < n_curves:
            lines, points = 1, n_curves  # (no grid size: a line of the curves in the order measured)
        cells = []
        for k in range(n_curves):
            line, col = divmod(k, points)
            if snake and line % 2:
                col = points - 1 - col
            cells.append((lines - 1 - line, col))  # (row 0 of the grid: its top line)
        if z_name:
            heights = [c for signals in curves.values() for c in signals.get(z_name, []) if np.isfinite(c).sum() > 1]
            if not heights:
                raise ReaderError(f"no curve with two values of {z_name} or more")
            sweep = common_axis(heights, MAX_RESAMPLING)
        else:
            sweep = np.arange(float(max(c.size for s in curves.values() for v in s.values() for c in v)))
        check_size(lines * points * sweep.size * max(1, len(units)) * len(curves))
        channels = []
        for segment_name, signals in curves.items():
            direction = _direction(segment_name)
            if z_name and z_name not in signals:
                continue  # (a segment without the Z of its curves: they cannot be placed on the axis)
            for signal, values in signals.items():
                if signal == z_name:
                    continue
                cube = np.full((lines, points, sweep.size), np.nan)
                for k, curve in enumerate(values[:len(cells)]):
                    row, col = cells[k]
                    if z_name:
                        z = signals[z_name][k]
                        ok = np.isfinite(z) & np.isfinite(curve)
                        if ok.sum() > 1:
                            order = np.argsort(z[ok])
                            cube[row, col] = np.interp(sweep, z[ok][order], curve[ok][order], left=np.nan,
                                                       right=np.nan)
                    else:
                        cube[row, col, :curve.size] = curve
                channels.append(Channel(name=signal, unit=units[signal], data=cube, direction=direction,
                                        meta={"Segment": segment_name}))
        width, height, x0, y0, angle = self._frame(group)
        positions = None
        coordinates = self._coordinates(group)
        if coordinates is not None and len(coordinates[0]) >= n_curves:
            positions = np.full((lines, points, 2), np.nan)
            for k, (row, col) in enumerate(cells):
                positions[row, col] = (coordinates[0][k], coordinates[1][k])
        elif width and height:
            a = math.radians(angle)
            positions = np.full((lines, points, 2), np.nan)
            for row in range(lines):
                for col in range(points):
                    u = (col + 0.5) / points * width - width / 2
                    v = height / 2 - (row + 0.5) / lines * height
                    positions[row, col] = (x0 + u * math.cos(a) - v * math.sin(a), y0 + u * math.sin(a) + v * math.cos(a))
        info["Grid"] = f"{points} × {lines} points, {n_curves} curves, {'snake' if snake else 'line by line'} order"
        if z_name:
            info["Note"] = (f"each curve has its own range of {z_name}: the curves are placed on a common axis (linear "
                            "interpolation; empty outside their own range)")
        return GridData(name=f"{path.name} ({name})", source_path=path, source_format=self.name, channels=channels,
                        metadata=metadata, info=info,
                        sweep=Axis(name=z_name or "Point", unit=units.get(z_name, "") if z_name else "", values=sweep),
                        x_size=width, y_size=height, x_offset=x0, y_offset=y0, angle=angle, positions=positions)

    @staticmethod
    def _coordinates(group) -> tuple[np.ndarray, np.ndarray] | None:
        """The places of the curves (in the order measured), when the measurement has them."""
        for names in (("coordinates_x", "coordinates_y"), ("x_coordinates", "y_coordinates")):
            found = {}
            for dataset in group.values():
                if hasattr(dataset, "dtype"):
                    label = _text(dataset.attrs.get("signal_name", dataset.attrs.get("name",
                                                                                     dataset.name.rsplit("/", 1)[-1])))
                    if label in names:
                        found[label] = np.asarray(dataset[()], dtype=float).reshape(-1)
            if len(found) == 2:
                return found[names[0]], found[names[1]]
        return None
