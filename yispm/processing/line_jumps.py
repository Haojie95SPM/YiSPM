# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Auto Remove Lines: line jumps found automatically, then removed as Remove Lines removes the lines chosen by hand.

A **line jump** is a band of 1 to ``max_width`` neighbouring scan lines (rows; row 0 at the top) that sits higher (up)
or lower (down) than *both* the line above and the line below the band — a tip change for a few lines, a burst of
noise.  Compared with both neighbours, a plain step (a terrace edge, or a lasting tip change: everything below it
higher) is never taken for a jump: the line after it differs from the line above it only.

* :func:`find_line_jumps` — the jumps of an image: whole lines (each line's difference to its neighbours taken as the
  median over the line: features on the line do not count) or parts of lines (along each line, the running median of
  the differences over ``min_length`` pixels).  A jump is kept when every line of the band is off by more than
  ``threshold`` × the line noise.
* The **line noise** (:attr:`LineJumps.noise`): the typical difference between neighbouring lines (1.4826 × the median
  absolute deviation, which the jumps themselves do not inflate), never less than pixel noise alone would give it; a
  tilt along Y (the median difference between neighbouring lines) is subtracted first.
* :func:`auto_lines_step` — the jumps as a Remove Lines history step: each one a removal (Set Zero / Average).

Plain numpy / scipy functions, no Qt.
"""

from __future__ import annotations

import dataclasses
import math
import warnings

import numpy as np

from .defects import _long_runs, line_step_noise

AUTO_LINE_MODES: dict[str, str] = {"lines": "Whole lines", "segments": "Parts of lines"}
AUTO_LINE_KINDS: dict[str, str] = {"both": "Up and down", "up": "Up only (brighter)", "down": "Down only (darker)"}
AUTO_LINE_DEFAULTS: dict = {"max_width": 2, "threshold": 5.0, "mode": "lines", "min_length": 16, "kind": "both",
                            "edges": True}
MAX_JUMP_WIDTH = 20  # (the widest band looked for, in lines)


@dataclasses.dataclass
class LineJump:
    """A band of lines that jumps: lines ``first … first + lines − 1``, columns ``col0 … col0 + cols − 1``;
    ``offset``: how far it is off (the median difference from the lines around it, interpolated across it; data units,
    signed: > 0 up), ``score``: |offset| in units of the line noise."""

    first: int
    lines: int
    col0: int
    cols: int
    offset: float
    score: float

    def removal(self, style: str, value: float = 0.0) -> list:
        """The Remove Lines removal [first line, lines, first column, columns, style, value]."""
        return [int(self.first), int(self.lines), int(self.col0), int(self.cols), str(style), float(value)]


@dataclasses.dataclass
class LineJumps:
    """What :func:`find_line_jumps` found: the ``jumps`` (top to bottom), each line's ``scores`` (its deviation from
    the lines around it in units of the line noise, signed: > 0 up; 0 when it is off from neither side), the line
    ``noise`` (data units) and ``limit`` (the threshold in data units)."""

    jumps: list[LineJump]
    scores: np.ndarray
    noise: float
    limit: float

    def lines(self) -> int:
        """How many lines the jumps take in all."""
        return sum(j.lines for j in self.jumps)


def _quiet_median(values: np.ndarray, axis=None):
    with warnings.catch_warnings():  # (a line without data: NaN, no warning)
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(values, axis=axis)


def _running_median(values: np.ndarray, length: int) -> np.ndarray:
    """The median of ``length`` pixels around each pixel along the rows (pixels without data: no difference)."""
    filled = np.where(np.isfinite(values), values, 0.0)
    if length <= 1 or filled.shape[1] < 2:
        return filled
    from scipy.ndimage import median_filter

    return median_filter(filled, size=(1, min(int(length), filled.shape[1])), mode="nearest")


def _band_scores(gaps: dict[int, np.ndarray], rows: int, width: int, slope: float, edges: bool
                 ) -> tuple[np.ndarray, np.ndarray]:
    """For each band of ``width`` lines (starting at line r = 0 … rows − width): how far up (> 0) every line of the
    band is from both lines around it — the smallest of those differences — and how far down (< 0) — the largest.
    ``gaps[g][r]``: line r + g minus line r (per line, or per pixel along it), less ``g`` × ``slope`` (the tilt).
    ``edges``: the first and last bands with their one neighbour; else never jumps."""
    n = rows - width + 1
    shape = (n,) + gaps[1].shape[1:]
    up_most = np.full(shape, np.inf)       # the smallest rise of the band's lines
    down_most = np.full(shape, -np.inf)    # the largest (least negative) difference
    for k in range(width):
        above = np.full(shape, np.nan)     # line r + k minus line r − 1
        above[1:] = gaps[k + 1][:n - 1] - (k + 1) * slope
        below = np.full(shape, np.nan)     # line r + k minus line r + width
        below[:n - 1] = -gaps[width - k][k:k + n - 1] + (width - k) * slope
        low, high = np.fmin(above, below), np.fmax(above, below)  # (one neighbour at an edge: that one)
        up_most = np.minimum(up_most, np.where(np.isfinite(low), low, -np.inf))
        down_most = np.maximum(down_most, np.where(np.isfinite(high), high, np.inf))
    if not edges:
        for r in {0, n - 1}:
            up_most[r], down_most[r] = -np.inf, np.inf
    return up_most, down_most


def _signed(up_most: np.ndarray, down_most: np.ndarray, kind: str) -> np.ndarray:
    """The deviation of the bands (> 0 up, < 0 down, 0 neither) for the ``kind`` of jumps looked for."""
    score = np.zeros(up_most.shape)
    if kind in ("both", "up"):
        score = np.where(up_most > 0, up_most, score)
    if kind in ("both", "down"):
        score = np.where(down_most < 0, down_most, score)
    return score


def _stronger(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.where(np.abs(b) > np.abs(a), b, a)


def _jump(z: np.ndarray, r0: int, r1: int, c0: int, c1: int, noise: float) -> LineJump:
    """The jump of lines r0 … r1 − 1, columns c0 … c1 − 1, with its offset from the lines around it."""
    rows = z.shape[0]
    above = z[r0 - 1, c0:c1] if r0 > 0 else None
    below = z[r1, c0:c1] if r1 < rows else None
    above = below if above is None else above
    below = above if below is None else below
    if above is None:
        offset = 0.0
    else:
        t = ((np.arange(r1 - r0) + 1) / (r1 - r0 + 1))[:, None]
        reference = (1 - t) * above[None, :] + t * below[None, :]
        offset = float(_quiet_median(z[r0:r1, c0:c1] - reference))
        offset = offset if math.isfinite(offset) else 0.0
    return LineJump(first=r0, lines=r1 - r0, col0=c0, cols=c1 - c0, offset=offset,
                    score=abs(offset) / noise if noise > 0 else 0.0)


class LineJumpFinder:
    """Finds the line jumps of an image (see the module) for ``mode`` "lines" (whole lines: the median over each line)
    or "segments" (parts of lines: the running median over ``min_length`` pixels along each line).  The differences
    between lines are worked out once (:meth:`find` again with other settings is quick: e.g. a window's threshold)."""

    def __init__(self, z: np.ndarray, mode: str = "lines", min_length: int = 16):
        if mode not in AUTO_LINE_MODES:
            raise ValueError(f"Unknown way to look for line jumps {mode!r}")
        self.z = np.asarray(z, dtype=float)
        self.segments = mode == "segments"
        rows, cols = self.z.shape if self.z.ndim == 2 else (0, 0)
        self.rows, self.cols = rows, cols
        self.length = max(1, min(int(min_length), max(cols, 1)))
        self._gaps: dict[int, np.ndarray] = {}
        self.slope = self.noise = 0.0
        self.empty = rows < 2 or cols < 1 or not np.isfinite(self.z).any()
        if self.empty:
            return
        with np.errstate(invalid="ignore"):
            line_steps = _quiet_median(self.z[1:] - self.z[:-1], axis=1)  # each line minus the one above it
            slope = float(_quiet_median(line_steps))  # (a tilt along Y: every line a little higher than the one above)
            self.slope = slope if math.isfinite(slope) else 0.0
            pixel_noise = line_step_noise(self.z)
            if self.segments:
                spread = self.gap(1) - self.slope
                floor = 1.2533 * pixel_noise / math.sqrt(self.length)  # (the median of ``length`` pixels of noise)
            else:
                spread = line_steps - self.slope
                floor = 1.2533 * pixel_noise / math.sqrt(cols)
            spread = spread[np.isfinite(spread)]
            noise = float(1.4826 * np.median(np.abs(spread - np.median(spread)))) if spread.size else 0.0
        noise = max(noise if math.isfinite(noise) else 0.0, floor if math.isfinite(floor) else 0.0)
        if noise <= 0:  # (no noise at all, e.g. a computed image: any jump at all)
            noise = 1e-9 * float(np.nanmax(np.abs(self.z))) or 1e-300
        self.noise = noise

    def gap(self, g: int) -> np.ndarray:
        """Line r + ``g`` minus line r: per line (the median over it; a line without data: no difference beyond the
        tilt) or, for parts of lines, per pixel (the running median along the line)."""
        if g not in self._gaps:
            with np.errstate(invalid="ignore"):
                difference = self.z[g:] - self.z[:-g]
                if self.segments:
                    self._gaps[g] = _running_median(difference, self.length)
                else:
                    self._gaps[g] = np.nan_to_num(_quiet_median(difference, axis=1), nan=self.slope * g)
        return self._gaps[g]

    def find(self, max_width: int = 2, threshold: float = 5.0, kind: str = "both", edges: bool = True) -> LineJumps:
        """The bands of 1 … ``max_width`` lines all up (or all down) from both lines around them by more than
        ``threshold`` × the line noise; ``kind``: "both", "up" or "down"; ``edges``: the first and last lines too,
        against their one neighbour.  Parts of lines: at least ``min_length`` pixels long, one pixel more each side
        (the edge of the jump)."""
        if kind not in AUTO_LINE_KINDS:
            raise ValueError(f"Unknown kind of line jumps {kind!r}")
        rows, cols, z = self.rows, self.cols, self.z
        if self.empty:
            return LineJumps([], np.zeros(rows), 0.0, 0.0)
        width_most = max(1, min(int(max_width), MAX_JUMP_WIDTH, rows - 1))
        gaps = {g: self.gap(g) for g in range(1, width_most + 2)}
        noise = self.noise
        limit = float(threshold) * noise
        marked = np.zeros((rows, cols) if self.segments else rows, dtype=bool)
        scores = np.zeros(rows)
        with np.errstate(invalid="ignore"):
            for width in range(1, width_most + 1):
                signed = _signed(*_band_scores(gaps, rows, width, self.slope, edges), kind)
                found = np.abs(signed) > limit
                line_score = signed if not self.segments else np.take_along_axis(
                    signed, np.argmax(np.abs(signed), axis=1)[:, None], axis=1)[:, 0]
                for k in range(width):
                    marked[k:k + len(found)] |= found
                    scores[k:k + len(line_score)] = _stronger(scores[k:k + len(line_score)], line_score)
        jumps: list[LineJump] = []
        if self.segments:
            marked = _long_runs(marked, self.length)
            if marked.any():
                from scipy.ndimage import binary_dilation, find_objects, label

                marked = binary_dilation(marked, structure=np.ones((1, 3), dtype=bool))  # (the edge pixel of the jump)
                labels, _count = label(marked)
                for part in find_objects(labels):
                    if part is not None:
                        jumps.append(_jump(z, part[0].start, part[0].stop, part[1].start, part[1].stop, noise))
                jumps.sort(key=lambda j: (j.first, j.col0))
        else:
            ends = np.diff(np.concatenate([[0], marked.astype(np.int8), [0]]))
            for r0, r1 in zip(np.flatnonzero(ends == 1), np.flatnonzero(ends == -1)):
                jumps.append(_jump(z, int(r0), int(r1), 0, cols, noise))
        return LineJumps(jumps, scores / noise, noise, limit)


def find_line_jumps(z: np.ndarray, max_width: int = 2, threshold: float = 5.0, mode: str = "lines",
                    min_length: int = 16, kind: str = "both", edges: bool = True) -> LineJumps:
    """The line jumps of ``z`` (see the module and :class:`LineJumpFinder`): bands of 1 … ``max_width`` lines all up
    (or all down) from both lines around them by more than ``threshold`` × the line noise.  ``mode`` "lines": whole
    lines; "segments": parts of lines, at least ``min_length`` pixels long.  Raises ValueError for unknown settings."""
    return LineJumpFinder(z, mode, min_length).find(max_width, threshold, kind, edges)


def auto_lines_step(jumps: list[LineJump], style: str = "average", value: float = 0.0, **settings) -> dict:
    """The jumps as a Remove Lines history step (each one a removal, in order), noted as found automatically with
    ``settings`` (max_width, threshold, mode: shown in the processing text)."""
    from .image import REMOVE_LINES

    step = {"step": REMOVE_LINES, "removals": [j.removal(style, value) for j in jumps], "auto": True}
    for key in ("max_width", "threshold", "mode"):
        if key in settings:
            step[key] = settings[key]
    return step


def auto_lines_text(step: dict) -> str:
    """The processing text of a Remove Lines step made by Auto Remove Lines."""
    from .image import REMOVE_STYLES

    removals = step.get("removals", [])
    lines = sum(int(r[1]) for r in removals)
    places = len(removals)
    style = REMOVE_STYLES.get(str(removals[0][4]), "") if removals else ""
    details = [f"{lines} line{'s' if lines != 1 else ''} in {places} place{'s' if places != 1 else ''}"]
    if "threshold" in step:
        details.append(f"{float(step['threshold']):g} × line noise")
    if "max_width" in step:
        details.append(f"≤ {int(step['max_width'])} line{'s' if int(step['max_width']) != 1 else ''} wide")
    if step.get("mode") == "segments":
        details.append("parts of lines")
    if style:
        details.append(style.lower())
    return f"line jumps removed automatically ({', '.join(details)})"
