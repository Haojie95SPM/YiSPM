# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Vendor-independent data model.

Every file reader converts its file into one or more of the classes below, so
the GUI and future analysis tools never need to know where the data came from.

Conventions (please keep them when adding readers)
---------------------------------------------------
* Values are stored in SI base units (m, V, A, Hz, ...). ``Channel.unit``
  names the unit of ``Channel.data``.  Unknown/raw units use ``"a.u."``.
* 2D arrays are indexed ``[row, column]`` = ``[y, x]`` with ``data[0, 0]``
  being the **top-left** pixel as the image should be displayed (first row on
  top, x increasing to the right).  Backward-scan images are already flipped
  so that they overlay the forward image.
* Grid (3D) arrays are indexed ``[y, x, sweep]`` with the same spatial
  convention.  A line spectroscopy is a grid with ``ny == 1``.
* ``metadata`` holds the raw header of the file (nested dicts allowed) and is
  meant for display/inspection.  ``info`` holds a few standardized,
  human-readable quantities (bias, set point, date, ...) used by the GUI.
* Places on the sample (tip positions, the centres of image and grid frames)
  are in the scanner's X, Y (m), as the file gives them.  A frame's ``angle``
  is the scan rotation in degrees **counter-clockwise** (its X axis turned by
  ``angle`` from the scanner's): readers convert clockwise conventions (.sxm,
  .3ds, .top...) so that frames of every format compare (Localize acquisition).
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, ClassVar

import numpy as np

# A physical quantity as (value in SI, unit) used in ``SPMData.info``.
Quantity = tuple[float, str]


@dataclass(kw_only=True)
class Axis:
    """A 1D coordinate axis, e.g. the bias sweep of a spectrum."""

    name: str
    unit: str
    values: np.ndarray

    def __len__(self) -> int:
        return len(self.values)


@dataclass(kw_only=True)
class Channel:
    """One measured signal (topography, current, dI/dV, ...)."""

    name: str
    unit: str
    data: np.ndarray
    direction: str = ""  # "forward", "backward" or "" (not applicable)
    meta: dict[str, Any] = field(default_factory=dict)  # e.g. unit-conversion notes
    # Spectra only: sweep values of this channel when they differ from the
    # dataset's axis (e.g. .cur F(z) curves whose backward sweep covers another Z range).
    x: np.ndarray | None = None
    # Spectra only: (x, y) of the tip in m when the curves of one dataset were measured at different places
    # (the curves of chosen grid points, merged curves); else the dataset's ``position``.
    position: tuple[float, float] | None = None

    @property
    def label(self) -> str:
        """Name used in menus, e.g. ``"Z (forward)"``."""
        return f"{self.name} ({self.direction})" if self.direction else self.name


@dataclass(kw_only=True)
class SPMData:
    """Base class of all datasets returned by the readers."""

    kind: ClassVar[str] = "generic"

    name: str
    source_path: Path
    source_format: str
    channels: list[Channel] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    info: dict[str, Any] = field(default_factory=dict)

    def channel(self, name: str, direction: str | None = None) -> Channel:
        """Return the first channel called ``name`` (optionally with a direction)."""
        for ch in self.channels:
            if ch.name == name and (direction is None or ch.direction == direction):
                return ch
        raise KeyError(f"No channel {name!r} (direction={direction!r}) in {self.name}")

    def channel_labels(self) -> list[str]:
        return [ch.label for ch in self.channels]

    def summary(self) -> str:
        """One-line description used by the GUI."""
        return f"{self.kind}, {len(self.channels)} channel(s)"


@dataclass(kw_only=True)
class ImageData(SPMData):
    """2D maps sharing one scan frame (topography, current, ... images)."""

    kind: ClassVar[str] = "image"

    x_size: float  # physical width of the frame (``xy_unit``)
    y_size: float  # physical height of the frame
    x_offset: float = 0.0  # frame centre
    y_offset: float = 0.0
    angle: float = 0.0  # scan rotation in degrees, counter-clockwise
    xy_unit: str = "m"
    # Images that are not scans (e.g. curves turned into an image): [x axis, y axis], the values
    # at the pixel centres (columns left to right, rows bottom to top), each with its own name
    # and unit (e.g. Bias in V against Line).  None for scans: X and Y in ``xy_unit`` from ``origin``.
    axes: list[Axis] | None = None
    # Scans: X and Y (``xy_unit``) of the frame's left and bottom edges as shown — (0, 0) as measured, other
    # values after a recalibration with an offset (Recalibrate ▸ Offset).
    origin: tuple[float, float] = (0.0, 0.0)

    @property
    def shape(self) -> tuple[int, int]:
        return self.channels[0].data.shape if self.channels else (0, 0)

    def summary(self) -> str:
        from .units import format_quantity

        ny, nx = self.shape
        if self.axes:
            x, y = self.axes
            return (f"{nx}×{ny} px, {x.name} {format_quantity(x.values[0], x.unit, 4)} … "
                    f"{format_quantity(x.values[-1], x.unit, 4)} × {y.name} "
                    f"{format_quantity(y.values[0], y.unit, 4)} … {format_quantity(y.values[-1], y.unit, 4)}")
        return (f"{nx}×{ny} px, {format_quantity(self.x_size, self.xy_unit, 3)} × "
                f"{format_quantity(self.y_size, self.xy_unit, 3)}")


@dataclass(kw_only=True)
class MovieData(ImageData):
    """A movie (Image tool bar ▸ Movie, ``.mpp`` files): frames shown one after the other.

    Each channel is one frame (all of one shape), in the order played; they share the first frame's scan
    frame (``x_size``, ``y_size``, ...).  ``frame_delay``: seconds between two frames when the movie plays.
    """

    kind: ClassVar[str] = "movie"

    frame_delay: float = 1.0

    def frame_name(self, index: int) -> str:
        """Where frame ``index`` (0 = the first) came from, e.g. the image it was made of."""
        return str(self.channels[index].meta.get("Frame", f"Frame {index + 1}"))

    def summary(self) -> str:
        return f"{len(self.channels)} frames of {super().summary()}"


def plain_image(dataset: ImageData) -> ImageData:
    """``dataset`` as an :class:`ImageData` (a movie: its frames as the channels of an image), for a tool
    that makes one image of the frame shown (2D FFT, a frame alone...)."""
    if type(dataset) is ImageData:
        return dataset
    return ImageData(**{f.name: getattr(dataset, f.name) for f in fields(ImageData)})


@dataclass(kw_only=True)
class SpectrumData(SPMData):
    """1D curves measured against a common sweep axis (I(V), Z(V), I(z), ...)."""

    kind: ClassVar[str] = "spectrum"

    x: Axis
    position: tuple[float, float] | None = None  # (x, y) of the tip, in m
    # (x, y) of the tip in m from the centre of the scan frame it was measured in, when the file gives only that
    # (.cur curves: "Acquisition point"); the frame's own axes (turned with it)
    frame_position: tuple[float, float] | None = None

    def summary(self) -> str:
        return f"{len(self.x)} points, sweep {self.x.name} [{self.x.unit}], {len(self.channels)} channel(s)"


@dataclass(kw_only=True)
class GridData(SPMData):
    """Spectra on a spatial grid: CITS, grid spectroscopy, line spectroscopy.

    Also used for image stacks (movies), with ``sweep`` being the frame index.
    """

    kind: ClassVar[str] = "grid"

    sweep: Axis
    x_size: float = 0.0
    y_size: float = 0.0
    x_offset: float = 0.0
    y_offset: float = 0.0
    angle: float = 0.0  # counter-clockwise degrees, as ImageData's
    xy_unit: str = "m"
    # Per-point scalar values (e.g. "Z (m)" of a .3ds grid) as 2D (ny, nx) channels.
    parameters: list[Channel] = field(default_factory=list)
    # Optional topography image acquired together with the grid.
    topography: ImageData | None = None
    # Optional real tip positions, shape (ny, nx, 2) = (x, y) in m.
    positions: np.ndarray | None = None
    # Line spectroscopy: the place of each spectrum along the line (e.g. Distance in m), when it is given rather
    # than measured between the tip ``positions`` (a zoom, redimension or recalibration of a line).
    line_axis: Axis | None = None

    @property
    def shape(self) -> tuple[int, int, int]:
        return self.channels[0].data.shape if self.channels else (0, 0, 0)

    @property
    def is_line(self) -> bool:
        """True for a line spectroscopy (a single row of spectra)."""
        return self.shape[0] == 1

    def spectrum_at(self, row: int, col: int) -> SpectrumData:
        """Extract the spectrum measured at one grid point."""
        channels = [Channel(name=c.name, unit=c.unit, data=c.data[row, col, :].copy(),
                            direction=c.direction) for c in self.channels]
        position = None
        if self.positions is not None:
            position = (float(self.positions[row, col, 0]), float(self.positions[row, col, 1]))
        return SpectrumData(name=f"{self.name} [{row}, {col}]", source_path=self.source_path,
                            source_format=self.source_format, channels=channels,
                            metadata=self.metadata, info=dict(self.info), x=self.sweep,
                            position=position)

    def summary(self) -> str:
        ny, nx, n = self.shape
        what = f"line of {nx} spectra" if self.is_line else f"{nx}×{ny} grid"
        return f"{what}, {n} points along {self.sweep.name}"


def spectra_to_line(spectra: list[SpectrumData], name: str | None = None) -> GridData:
    """Combine single spectra (e.g. ``*.L0001.VERT`` files) into a line.

    Channels are matched by label (name + direction); every spectrum must have
    the channels of the first one.  The sweep axis is the one with the most
    points; the spectra are placed on it by sweep value (a spectrum stopped
    early fills only part of it, the rest is NaN), or by index when the axis
    is not monotonic.
    """
    if not spectra:
        raise ValueError("No spectra given")
    first = spectra[0]
    sweep = max(spectra, key=lambda s: int(np.isfinite(s.x.values).sum())).x
    n = len(sweep)
    channels = []
    for ref in first.channels:
        cube = np.full((1, len(spectra), n), np.nan)
        for i, s in enumerate(spectra):
            match = next((c for c in s.channels if c.label == ref.label), None)
            if match is None:
                raise ValueError(f"{s.name} has no channel {ref.label!r} (unlike {first.name})")
            cube[0, i] = _on_axis(s.x.values, match.data, sweep.values)
        channels.append(Channel(name=ref.name, unit=ref.unit, data=cube,
                                direction=ref.direction, meta=dict(ref.meta)))
    positions = None
    if all(s.position is not None for s in spectra):
        positions = np.array([[s.position for s in spectra]], dtype=float)
    length = 0.0
    if positions is not None and len(spectra) > 1:
        length = float(np.hypot(*(positions[0, -1] - positions[0, 0])))
    # Per-spectrum details (position, notes) do not describe the line.
    info = {k: v for k, v in first.info.items() if k not in ("Position", "Note", "Points")}
    return GridData(name=name or f"Line: {first.name}", source_path=first.source_path,
                    source_format=first.source_format, channels=channels,
                    metadata={"spectra": [str(s.source_path) for s in spectra]},
                    info=info, sweep=sweep, x_size=length, positions=positions)


def _monotonic(values: np.ndarray) -> bool:
    step = np.diff(values[np.isfinite(values)])
    return step.size > 0 and (bool(np.all(step > 0)) or bool(np.all(step < 0)))


def _on_axis(x: np.ndarray, y: np.ndarray, axis: np.ndarray) -> np.ndarray:
    """y(x) placed on ``axis``: by value when both are monotonic, otherwise by index."""
    if len(x) == len(axis) and np.allclose(x, axis, rtol=1e-9, atol=0.0, equal_nan=True):
        return y
    ok = np.isfinite(x) & np.isfinite(y)
    if _monotonic(axis) and _monotonic(x) and ok.sum() > 1:
        order = np.argsort(x[ok])
        return np.interp(axis, x[ok][order], y[ok][order], left=np.nan, right=np.nan)
    out = np.full(len(axis), np.nan)
    out[:min(len(y), len(axis))] = y[:len(axis)]
    return out
