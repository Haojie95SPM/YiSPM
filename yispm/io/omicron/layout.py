# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""How the values of a result file (``*_mtrx``) or a flat file (``*_flat``) are laid out: shared by both readers.

The values are stored in the order measured, along axes from the fastest to the slowest — e.g. the bias of a
spectrum, then X, then Y.  Each axis is gone along in one or more **passes**: once (one way), or there and back (an
axis "mirrored" / ``triangular``: the forward pass, then the backward one from the far end), or in the intervals a flat
file lists (start clock, stop clock, step: e.g. every 4th pixel of a line, forward then backward).  For every pass of
the slowest axis, every point of it, every pass of the next one... down to the fastest axis.  So a grid spectroscopy
is stored line after line (the "up" lines from the bottom, then the "down" lines from the top), each line's forward
points then its backward ones (right to left), each point's sweep there and then back.

:func:`unravel` cuts the values into one block per combination of passes, each block's points put in the forward
order of every axis (index 0 first: the left column, the bottom line, the sweep's start).
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np

from ...core.data import Channel
from ..registry import ReaderError


@dataclass
class Pass:
    """One pass along an axis: the index (0 … n−1, in the forward order) of each point, in the order measured."""

    index: np.ndarray
    backward: bool = False  # the way back of an axis measured there and back


def default_passes(count: int, mirrored: bool) -> tuple[list[Pass], int]:
    """The passes of an axis of ``count`` values (both ways when ``mirrored``) and its points per pass."""
    n = count // 2 if mirrored else count
    if n < 1:
        raise ReaderError(f"An axis of {count} values{' there and back' if mirrored else ''}")
    passes = [Pass(np.arange(n))]
    if mirrored:
        passes.append(Pass(np.arange(n)[::-1], backward=True))
    return passes, n


def interval_passes(count: int, mirrored: bool, intervals: list[tuple[int, int, int]]) -> tuple[list[Pass], int]:
    """The passes of an axis measured in ``intervals`` of its clocks (start, stop: from 1, both included; step):
    a clock in the second half of an axis measured there and back is the point that far from its end."""
    n = count // 2 if mirrored else count
    passes = []
    for start, stop, step in intervals:
        if step < 1 or start < 1 or stop > count or stop < start:
            raise ReaderError(f"Interval {start}…{stop} step {step} of an axis of {count} values")
        clocks = np.arange(start - 1, stop, step)
        backward = bool(mirrored and clocks[0] >= n)
        index = np.where(clocks < n, clocks, count - 1 - clocks) if mirrored else clocks
        passes.append(Pass(index, backward))
    if not passes:
        raise ReaderError("An axis without any interval")
    return passes, n


def unravel(values: np.ndarray, axes: list[list[Pass]]) -> dict[tuple[int, ...], np.ndarray]:
    """The blocks of the values measured along ``axes`` (each a list of passes; the fastest axis first), by the
    numbers of their passes (the slowest axis first): arrays [slowest, …, fastest], the points of each axis in its
    forward order.  Values never measured (a measurement stopped early) are NaN."""
    sizes = [sum(len(p.index) for p in passes) for passes in axes]
    total = math.prod(sizes)
    full = np.full(total, np.nan)
    count = min(len(values), total)
    full[:count] = values[:count]
    cube = full.reshape(sizes[::-1])
    slowest_first = axes[::-1]
    starts = [np.cumsum([0] + [len(p.index) for p in passes]) for passes in slowest_first]
    blocks = {}
    for combination in itertools.product(*(range(len(passes)) for passes in slowest_first)):
        block = cube[tuple(slice(starts[d][k], starts[d][k + 1]) for d, k in enumerate(combination))]
        for d, k in enumerate(combination):
            block = np.take(block, np.argsort(slowest_first[d][k].index, kind="stable"), axis=d)
        blocks[combination] = block
    return blocks


@dataclass
class Frame:
    """A scan frame: its centre and angle (counter-clockwise) on the scanner, its size (m)."""

    width: float
    height: float
    centre: tuple[float, float] = (0.0, 0.0)
    angle: float = 0.0

    def place(self, u, v) -> tuple:
        """Scanner X, Y of points at ``u``, ``v`` (m) from the frame's bottom-left corner."""
        a = math.radians(self.angle)
        du, dv = np.asarray(u, dtype=float) - self.width / 2, np.asarray(v, dtype=float) - self.height / 2
        return (self.centre[0] + du * math.cos(a) - dv * math.sin(a),
                self.centre[1] + du * math.sin(a) + dv * math.cos(a))

    def grid(self, columns: np.ndarray, rows: np.ndarray, nx: int, ny: int) -> dict:
        """The frame and the places of a grid of points at the pixels ``columns`` (from the left) and ``rows`` (from
        the bottom) of an image of ``nx`` × ``ny`` pixels in this frame: x_size, y_size, x_offset, y_offset, angle and
        positions [row from the top, column, (x, y)]."""
        pixel_x, pixel_y = self.width / nx, self.height / ny
        step_x = float(np.median(np.diff(columns))) if len(columns) > 1 else 1.0
        step_y = float(np.median(np.diff(rows))) if len(rows) > 1 else 1.0
        u, v = np.meshgrid((np.asarray(columns) + 0.5) * pixel_x, (np.asarray(rows) + 0.5) * pixel_y)
        px, py = self.place(u, v)
        positions = np.stack([px, py], axis=2)[::-1]  # (rows from the top)
        left, bottom = (columns[0] + 0.5 - step_x / 2) * pixel_x, (rows[0] + 0.5 - step_y / 2) * pixel_y
        width, height = len(columns) * step_x * pixel_x, len(rows) * step_y * pixel_y
        cx, cy = self.place(left + width / 2, bottom + height / 2)
        return {"x_size": abs(width), "y_size": abs(height), "x_offset": float(cx), "y_offset": float(cy),
                "angle": self.angle, "positions": positions}


def grid_channels(blocks: dict[tuple[int, ...], np.ndarray], v_passes: list[Pass], x_passes: list[Pass],
                  y_passes: list[Pass], base: str, unit: str, meta: dict) -> tuple[dict[tuple, list[Channel]], list[str]]:
    """The channels of a grid spectroscopy's blocks (:func:`unravel` of the sweep, X and Y axes), by the points they
    were measured at (normally one set: the forward and backward passes over the same points), and those never
    measured.  Names: the signal, "up" / "down" (when both were measured), "retrace" (the backward lines); direction:
    the sweep's (forward / backward when it went there and back)."""
    groups: dict[tuple, list[Channel]] = {}
    empty: list[str] = []
    for (iy, ix, iv), block in blocks.items():
        name = base
        if len(y_passes) > 1:
            name += " down" if y_passes[iy].backward else " up"
        if x_passes[ix].backward:
            name += " retrace"
        direction = ("backward" if v_passes[iv].backward else "forward") if len(v_passes) > 1 else ""
        data = np.ascontiguousarray(block[::-1])  # [y, x, sweep], row 0 on top
        if not np.isfinite(data).any():
            empty.append(f"{name} ({direction})" if direction else name)
            continue
        key = tuple(tuple(int(i) for i in np.sort(p.index)) for p in (x_passes[ix], y_passes[iy], v_passes[iv]))
        channels = groups.setdefault(key, [])
        if any((c.name, c.direction) == (name, direction) for c in channels):
            name = f"{name} #{sum(c.name.startswith(name) for c in channels) + 1}"
        channels.append(Channel(name=name, unit=unit, data=data, direction=direction, meta=dict(meta)))
    return groups, empty


def sweep_name(axis_name: str, unit: str) -> str:
    """The name of a curve's sweep from its axis (``Default::Spectroscopy::V`` -> Bias, ``…::Z`` -> Z,
    ``Default::Clock2::t2`` -> Time)."""
    parts = axis_name.split("::")
    short = parts[-1]
    instance = parts[-2] if len(parts) > 1 else ""
    if short == "V" or (unit == "V" and instance == "Spectroscopy"):
        return "Bias"
    if instance.startswith("Clock") or (short.startswith("t") and unit == "s"):
        return "Time"
    return short or "Point"
