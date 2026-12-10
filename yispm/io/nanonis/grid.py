# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Grid spectroscopy files (``.3ds``), including line spectroscopy.

Header: ``Key=Value`` lines (CRLF) ending with ``:HEADER_END:``.  Important keys::

    Grid dim="64 x 64"                      (a line spectroscopy is "N x 1")
    Grid settings=cx;cy;width;height;angle  (m, m, m, m, deg clockwise)
    Sweep Signal="Bias (V)"
    Fixed parameters="Sweep Start;Sweep End"
    Experiment parameters="X (m);Y (m);Z (m);..."
    # Parameters (4 byte)=10
    Points=512
    Channels="Current (A);LI Demod 1 X (A)"

Data: big-endian float32.  For every grid point (x fastest, then y): the
parameter values, then ``Points`` values for each channel in turn.  Points
that were never measured (aborted grid) contain zeros or NaN.

With the backward sweep enabled, the channel list holds e.g. "Current [bwd]
(A)" next to "Current (A)": it becomes the backward channel of "Current", on
the same sweep axis (as in the .dat spectra; not checked on a real grid file
with backward sweeps, none was available).

Most versions also write the settings of the modules when the grid started,
``Module>Name=value`` (e.g. ``Bias>Bias (V)=500E-3``, ``Z-Controller>Setpoint=
500E-12``, ``Lock-in>Amplitude=2.5E-3``, ``Piezo Configuration>Calib. X (m/V)``,
``Scan>Scanfield``...; checked on 72 real grids and lines, 3 older ones have
none).  The whole header is kept (user's wish: for later uses), in the
dataset's ``metadata`` (:func:`header_tree`): the general entries, then one
group per module, every value typed — numbers (``Inf`` too), TRUE / FALSE,
lists (``;``), text; :func:`header_value` reads one by the file's own name.
The quantities tools need (bias, setpoint, feedback, sweep, times, lock-in,
current amplifier) are also in its ``info`` (:meth:`NanonisGridReader._info`).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData
from ...core.units import parse_unit
from .._common import fill_to_length, floats, split_name_unit, to_float, to_int
from ..registry import FileReader, ReaderError, register_reader
from .spec import channel_name


def parse_3ds_header(text: str) -> dict[str, str]:
    """Every ``key=value`` line of the header, the values as written (without their quotes); a quoted value going on
    over the next lines (a comment of several lines) is kept whole."""
    header: dict[str, str] = {}
    open_key: str | None = None  # (a quoted value not closed yet)
    for line in text.splitlines():
        if open_key is not None:
            header[open_key] += "\n" + line
            if line.rstrip().endswith('"'):
                header[open_key] = header[open_key].rstrip().strip('"')
                open_key = None
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if value.startswith('"') and (len(value) == 1 or not value.endswith('"')):
                header[key], open_key = value, key
                continue
            header[key] = value.strip('"')
    if open_key is not None:  # (never closed: as it is)
        header[open_key] = header[open_key].strip('"')
    return header


def typed_value(text: str):
    """A header value as what it is: a number (an integer when written as one; "Inf", "NaN" too), True / False
    ("TRUE", "FALSE"), a list of them (";"-separated), else the text ("ON", "log Current", "LN 10^9"...)."""
    text = str(text).strip()
    if ";" in text:
        return [typed_value(part) for part in text.split(";") if part.strip()]
    if text.upper() in ("TRUE", "FALSE"):
        return text.upper() == "TRUE"
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def header_tree(header: dict[str, str]) -> dict:
    """The whole header, typed (:func:`typed_value`) and grouped: the general entries ("Grid dim", "Points",
    "Comment"...), then one group per module of the "Module>Name" entries ("Bias", "Lock-in", "Z-Controller",
    "Piezo Configuration"...), in the file's order."""
    tree: dict = {}
    for key, value in header.items():
        *groups, name = [part.strip() for part in key.split(">")]
        node = tree
        for group in groups:
            node = node.setdefault(group, {})
            if not isinstance(node, dict):  # (a general entry of that name: kept, the group beside it)
                node = tree.setdefault(f"{group} (settings)", {})
        node[name] = typed_value(value)
    return tree


def header_value(metadata: dict, key: str, default=None):
    """The value of the header entry ``key`` as the file names it ("Lock-in>Amplitude", "Points"), in a header kept
    flat or as :func:`header_tree`; ``default`` without it."""
    if key in metadata:
        return metadata[key]
    node = metadata
    for part in key.split(">"):
        if not isinstance(node, dict) or part.strip() not in node:
            return default
        node = node[part.strip()]
    return node


def _split_list(value: str) -> list[str]:
    return [v.strip() for v in value.split(";") if v.strip()]


def _step(positions: np.ndarray, axis: int) -> np.ndarray | None:
    """The mean (x, y) step from the first to the last line of points along ``axis`` (0: from the first row to the
    last, 1: from the first column to the last) that were measured, over the points measured in both — a grid
    stopped early has its last lines unmeasured (NaN); None if fewer than two lines were measured."""
    measured = np.isfinite(positions).all(axis=2)
    lines = np.flatnonzero(measured.any(axis=1 - axis))
    if len(lines) < 2:
        return None
    first, last = np.take(positions, lines[0], axis=axis), np.take(positions, lines[-1], axis=axis)
    both = np.isfinite(first).all(axis=1) & np.isfinite(last).all(axis=1)
    return (last[both] - first[both]).mean(axis=0) if both.any() else None


@register_reader
class NanonisGridReader(FileReader):
    name = "Line/Grid spectroscopy"  # (user's wish: a .3ds file holds a grid or a line of spectra, "N x 1")
    vendor = "Nanonis"
    patterns = ("*.3ds",)
    data_kind = "grid"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if b"Grid dim=" in head[:300] else 0

    def read(self, path: Path) -> list[GridData]:
        path = Path(path)
        raw = path.read_bytes()
        end = raw.find(b":HEADER_END:")
        if end < 0:
            raise ReaderError(":HEADER_END: not found")
        offset = raw.find(b"\n", end) + 1
        header = parse_3ds_header(raw[:end].decode("latin-1"))

        dims = [int(v) for v in floats(header.get("Grid dim", ""))[:2]]
        if len(dims) != 2:
            raise ReaderError("Invalid 'Grid dim' entry")
        nx, ny = dims
        n_params = to_int(header.get("# Parameters (4 byte)"))
        n_points = to_int(header.get("Points"))
        channel_labels = _split_list(header.get("Channels", ""))
        param_labels = (_split_list(header.get("Fixed parameters", ""))
                        + _split_list(header.get("Experiment parameters", "")))
        if len(param_labels) != n_params:
            param_labels = [f"Parameter {k + 1}" for k in range(n_params)]
        per_point = n_params + n_points * len(channel_labels)
        if per_point <= 0:
            raise ReaderError("Invalid grid header (no parameters/points/channels)")

        values = np.frombuffer(raw, ">f4", offset=offset, count=(len(raw) - offset) // 4).astype(float)
        values = fill_to_length(values, nx * ny * per_point).reshape(ny, nx, per_point)
        unmeasured = np.all(values == 0, axis=2)
        values[unmeasured] = np.nan

        params = values[:, :, :n_params]
        channels = []
        for k, label in enumerate(channel_labels):
            name, unit, direction = channel_name(label)  # "Current [bwd] (A)": backward sweep
            factor, si = parse_unit(unit)
            start = n_params + k * n_points
            channels.append(Channel(name=name, unit=si, direction=direction,
                                    data=values[:, :, start:start + n_points] * factor))
        parameters = []
        for k, label in enumerate(param_labels):
            name, unit = split_name_unit(label)
            parameters.append(Channel(name=name, unit=unit, data=params[:, :, k]))

        sweep = self._sweep_axis(header, param_labels, params, n_points)
        settings = (floats(header.get("Grid settings", "")) + [0.0] * 5)[:5]
        cx, cy, width, height, angle = settings
        positions = self._positions(param_labels, params)
        flip_rows, flip_cols = self._orientation(positions, angle)
        if flip_rows or flip_cols:
            sl = (slice(None, None, -1 if flip_rows else 1), slice(None, None, -1 if flip_cols else 1))
            for ch in channels + parameters:
                ch.data = ch.data[sl]
            if positions is not None:
                positions = positions[sl]

        grid = GridData(name=path.name, source_path=path, source_format=self.name,
                        channels=channels, metadata=header_tree(header), info=self._info(header),
                        sweep=sweep, x_size=width, y_size=height, x_offset=cx, y_offset=cy,
                        angle=0.0 - angle, parameters=parameters, positions=positions)  # (counter-clockwise)
        z_param = next((p for p in parameters if p.name == "Z"), None)
        if z_param is not None and ny > 1:
            grid.topography = ImageData(name=f"{path.name} (Z)", source_path=path,
                                        source_format=self.name,
                                        channels=[Channel(name="Z", unit="m", data=z_param.data)],
                                        x_size=width, y_size=height, x_offset=cx, y_offset=cy,
                                        angle=0.0 - angle)
        return [grid]

    @staticmethod
    def _sweep_axis(header, param_labels, params, n_points) -> Axis:
        name, unit = split_name_unit(header.get("Sweep Signal", "Sweep"))
        factor, si = parse_unit(unit)
        try:
            i_start, i_end = param_labels.index("Sweep Start"), param_labels.index("Sweep End")
            starts, ends = params[:, :, i_start].ravel(), params[:, :, i_end].ravel()
            valid = np.isfinite(starts) & np.isfinite(ends)
            start, end = starts[valid][0], ends[valid][0]
            values = np.linspace(start, end, n_points) * factor
        except (ValueError, IndexError):
            values = np.arange(n_points, dtype=float)
            name, si = "Point", ""
        return Axis(name=name, unit=si, values=values)

    @staticmethod
    def _positions(param_labels, params) -> np.ndarray | None:
        if "X (m)" in param_labels and "Y (m)" in param_labels:
            return np.stack([params[:, :, param_labels.index("X (m)")],
                             params[:, :, param_labels.index("Y (m)")]], axis=2)
        return None

    @staticmethod
    def _orientation(positions, angle_deg) -> tuple[bool, bool]:
        """Decide flips so that row 0 is the top line and x grows to the right.

        Uses the recorded tip positions, projected on the rotated grid frame.
        The file's angle is clockwise (checked on real line spectroscopies:
        a line with angle -19.55° runs at +19.55° from the x axis).  A line
        spectroscopy keeps the measured order (first spectrum = start point).
        A grid stopped early (its last lines unmeasured, NaN) is turned as a
        complete one: its first and last measured lines tell the direction.
        """
        if positions is None or positions.shape[0] == 1:
            return False, False
        a = math.radians(angle_deg)
        ex, ey = np.array([math.cos(a), -math.sin(a)]), np.array([math.sin(a), math.cos(a)])
        d_col, d_row = _step(positions, axis=1), _step(positions, axis=0)
        return d_row is not None and bool(d_row @ ey > 0), d_col is not None and bool(d_col @ ex < 0)

    @staticmethod
    def _info(header: dict[str, str]) -> dict:
        """The quantities shown first in the Info tab (General) and used by the tools — values with their units as
        (value, unit) —, from the general entries and the settings of the modules when they are written (most
        versions; the whole header is the dataset's ``metadata``)."""
        info: dict = {}
        for label, key in (("Experiment", "Experiment"), ("Start time", "Start time"),
                           ("End time", "End time"), ("User", "User"), ("Comment", "Comment"),
                           ("Sweep type", "Filetype")):
            if header.get(key):
                info[label] = header[key]
        if "MLS" in header.get("Filetype", "").upper():
            info["Warning"] = "Multi-segment (MLS) sweep: sweep axis approximated as linear"

        def number(key: str) -> float:
            return to_float(header.get(key))

        def quantity(label: str, key: str, unit: str) -> None:
            if math.isfinite(value := number(key)):
                info[label] = (value, unit)

        quantity("Bias", "Bias>Bias (V)", "V")
        if math.isfinite(setpoint := number("Z-Controller>Setpoint")):
            info["Set point"] = (setpoint, header.get("Z-Controller>Setpoint unit", ""))
        if header.get("Z-Controller>Controller name"):
            status = header.get("Z-Controller>Controller status", "")
            info["Feedback"] = header["Z-Controller>Controller name"] + (f" ({status.lower()})" if status else "")
        quantity("Sweep start", "Bias Spectroscopy>Sweep Start (V)", "V")
        quantity("Sweep end", "Bias Spectroscopy>Sweep End (V)", "V")
        quantity("Settling time", "Bias Spectroscopy>Settling time (s)", "s")
        quantity("Integration time", "Bias Spectroscopy>Integration time (s)", "s")
        for label, key in (("Z-controller hold", "Bias Spectroscopy>Z-controller hold"),
                           ("Backward sweep", "Bias Spectroscopy>backward sweep")):
            if header.get(key, "").upper() in ("TRUE", "FALSE"):
                info[label] = "yes" if header[key].upper() == "TRUE" else "no"
        if header.get("Bias Spectroscopy>Number of sweeps"):
            info["Sweeps"] = header["Bias Spectroscopy>Number of sweeps"]
        if header.get("Lock-in>Lock-in status"):
            info["Lock-in"] = (f"{header['Lock-in>Lock-in status'].lower()}, "
                               f"{header.get('Lock-in>Modulated signal', '?')} modulated, "
                               f"{header.get('Lock-in>Demodulated signal', '?')} demodulated")
        modulated = split_name_unit(header.get("Lock-in>Modulated signal", "Bias (V)"))[1]  # (the amplitude's unit)
        quantity("Lock-in modulation", "Lock-in>Amplitude", parse_unit(modulated)[1] or modulated)
        quantity("Lock-in frequency", "Lock-in>Frequency (Hz)", "Hz")
        if header.get("Lock-in>Harmonic D1"):
            info["Lock-in harmonic"] = header["Lock-in>Harmonic D1"]
        quantity("Lock-in phase", "Lock-in>Reference phase D1 (deg)", "deg")
        if header.get("Current>Gain"):
            info["Current amplifier gain"] = header["Current>Gain"]
        return info
