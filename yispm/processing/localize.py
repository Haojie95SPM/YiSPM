# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Localize acquisition: where curves, a line spectroscopy or a grid spectroscopy were measured, on an image of the
sample.  No GUI code.

Places on the sample are in the scanner's X, Y and frames turn counter-clockwise (see :mod:`yispm.core.data`): a
spectrum's ``position`` (or the own place of each of its curves), a line's tip ``positions`` (else its frame), a grid's
frame.  An image shows its frame: :func:`on_image` tells where places of the sample are on it, as fractions of the
image from its left and bottom.  ``.cur`` curves give their place only from the centre of the scan frame they were
measured in (``frame_position``): it is then taken from the centre of the image, in its own axes.

* :class:`Acquisition` - where a dataset was measured (:func:`acquisition`)
* :func:`on_image`, :func:`coverage` - its places on an image, and how much of it the image shows
* :func:`best_image` - the image to draw it on, among several
* :func:`find_on_images` - the data browser's Find: where all the spectroscopy data of a folder were measured, each
  on the nearest image that shows it (:class:`Site` of each file: :func:`site_of`)
"""

from __future__ import annotations

import dataclasses
import math
import re
from datetime import datetime
from pathlib import Path

import numpy as np

from ..core.data import GridData, ImageData, MovieData, SPMData, SpectrumData
from ..core.units import format_quantity
from .grid import frame_of, to_frame, to_sample

INSIDE, PARTLY, OUTSIDE = "inside", "partly", "outside"
SAME_PLACE = 1e-13  # m: curves measured closer than this are at one place (one cross)
SAME_SPOT = 0.01    # Find: data drawn closer than this (a fraction of the image) are one place measured again
SAME_SCAN = 120.0   # s: Find: images of one frame this close in time are the channels of one scan (.top: a file each)
# The dates and times the readers give (the formats of the supported files), day first.
TIME_FORMATS = ("%d.%m.%Y %H:%M:%S", "%d/%m/%Y, %H:%M:%S.%f", "%d/%m/%Y, %H:%M:%S", "%d/%m/%Y %H:%M:%S",
                "%d-%m-%Y %H:%M:%S", "%d-%m-%y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%I:%M:%S %p %a %b %d %Y")
DATED_NAME = re.compile(r"A(\d{6})\.(\d{6})")  # .dat / .vert files are named after when they were measured


@dataclasses.dataclass
class Acquisition:
    """Where a dataset was measured.

    ``kind``: "points" (curves: ``places`` one per place, ``labels`` their names), "line" (``places``: its first and
    last point) or "grid" (``places``: the corners of its frame counter-clockwise from the bottom left of the grid as
    shown; ``frame``: (x_size, y_size, x_offset, y_offset, angle)).  ``relative``: the places are from the centre of
    the scan frame they were measured in, in its axes (.cur curves), instead of on the sample."""

    kind: str
    places: list[tuple[float, float]]
    labels: list[str] = dataclasses.field(default_factory=list)
    frame: tuple[float, float, float, float, float] | None = None
    unit: str = "m"
    relative: bool = False
    place_text: str = ""  # one curve: its place as its file writes it (e.g. .vert axes, Y down), for describe()

    def describe(self) -> str:
        """E.g. "a line 25.52 nm long, from x = 184.3 nm, y = 18.84 nm to …"."""
        def at(place) -> str:
            return f"x = {format_quantity(place[0], self.unit, 4)}, y = {format_quantity(place[1], self.unit, 4)}"
        if self.kind == "points":
            if self.relative:
                return (f"1 point, {at(self.places[0])} from the centre of the scan frame it was measured in (the "
                        "file does not say where that frame was: it is placed from the centre of the image)")
            if len(self.places) > 1:
                return f"{len(self.places)} points"
            return f"1 point at {self.place_text or at(self.places[0])}"
        if self.kind == "line":
            (x0, y0), (x1, y1) = self.places
            return (f"a line {format_quantity(math.hypot(x1 - x0, y1 - y0), self.unit, 4)} long, from {at(self.places[0])} "
                    f"to {at(self.places[1])}")
        x_size, y_size, x_offset, y_offset, angle = self.frame
        turned = f", turned by {angle:.4g}°" if angle else ""
        return (f"a grid of {format_quantity(x_size, self.unit, 4)} × {format_quantity(y_size, self.unit, 4)} about "
                f"{at((x_offset, y_offset))}{turned}")


def acquisition(dataset: SPMData, channels=None) -> Acquisition | None:
    """Where ``dataset`` was measured; None if its file does not say.  Curves: the places of ``channels`` (default:
    all), one per place; a line: its two ends; a grid: its frame."""
    if isinstance(dataset, SpectrumData):
        return _curves(dataset, list(channels) if channels else dataset.channels)
    if isinstance(dataset, GridData):
        return _line(dataset) if dataset.is_line else _grid(dataset)
    return None


def _curve_label(channel) -> str:
    """The name of a curve's place: its file (merged curves), else its name (e.g. "[3, 4]": a point of a grid)."""
    source = channel.meta.get("Source file") if isinstance(channel.meta, dict) else None
    return Path(str(source)).name if source else channel.name


def _curves(dataset: SpectrumData, channels: list) -> Acquisition | None:
    places: list[tuple[float, float]] = []
    labels: list[str] = []
    for channel in channels:
        place = channel.position if channel.position is not None else dataset.position
        if place is None or not all(math.isfinite(float(v)) for v in place):
            continue
        place = (float(place[0]), float(place[1]))
        if any(math.hypot(place[0] - x, place[1] - y) < SAME_PLACE for x, y in places):
            continue  # (e.g. its forward and backward curves)
        places.append(place)
        labels.append(_curve_label(channel))
    if places:
        written = dataset.info.get("Position") if len(places) == 1 and dataset.position is not None else None
        return Acquisition("points", places, [dataset.name] if len(places) == 1 else labels,
                           place_text=written if isinstance(written, str) else "")
    if dataset.frame_position is not None:
        return Acquisition("points", [tuple(float(v) for v in dataset.frame_position)], [dataset.name], relative=True)
    return None


def _line(grid: GridData) -> Acquisition | None:
    if grid.positions is not None:
        points = np.asarray(grid.positions[0], dtype=float)
        points = points[np.isfinite(points).all(axis=1)]
        if len(points) >= 2:
            return Acquisition("line", [tuple(map(float, points[0])), tuple(map(float, points[-1]))], [grid.name],
                               unit="m")
    if grid.x_size > 0:
        a = math.radians(grid.angle)
        dx, dy = grid.x_size / 2 * math.cos(a), grid.x_size / 2 * math.sin(a)
        return Acquisition("line", [(grid.x_offset - dx, grid.y_offset - dy), (grid.x_offset + dx, grid.y_offset + dy)],
                           [grid.name], unit=grid.xy_unit)
    return None


def _grid(grid: GridData) -> Acquisition | None:
    if not (grid.x_size > 0 and grid.y_size > 0):
        return None
    frame = frame_of(grid)
    corners = [to_sample(frame, fx, fy) for fx, fy in ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))]
    return Acquisition("grid", corners, [grid.name], frame=frame, unit=grid.xy_unit)


def image_frame(image: ImageData) -> tuple[float, float, float, float, float] | None:
    """The frame of ``image`` on the sample; None for an image without one (axes of other quantities, no size)."""
    if image.axes or not (image.x_size > 0 and image.y_size > 0):
        return None
    return frame_of(image)


def on_image(acq: Acquisition, image: ImageData) -> list[tuple[float, float]] | None:
    """Where the places of ``acq`` are on ``image``: fractions from its left and bottom (outside 0…1: off the image).
    None if the image has no frame on the sample, or one in another unit."""
    frame = image_frame(image)
    if frame is None or image.xy_unit != acq.unit:
        return None
    if acq.relative:  # from the centre of the frame, in its own axes
        return [(u / frame[0] + 0.5, v / frame[1] + 0.5) for u, v in acq.places]
    return [to_frame(frame, x, y) for x, y in acq.places]


def _inside(fx: float, fy: float, margin: float = 1e-9) -> bool:
    return -margin <= fx <= 1 + margin and -margin <= fy <= 1 + margin


def coverage(acq: Acquisition, places: list[tuple[float, float]] | None) -> str | None:
    """How much of the acquisition an image shows, from its ``places`` there (:func:`on_image`): :data:`INSIDE` (all
    of it), :data:`PARTLY` or :data:`OUTSIDE`; None if the image has no frame (``places`` None)."""
    if places is None:
        return None
    if acq.kind == "points":
        inside = [_inside(*p) for p in places]
    elif acq.kind == "line":
        (x0, y0), (x1, y1) = places
        t = np.linspace(0.0, 1.0, 201)
        inside = [_inside(x0 + s * (x1 - x0), y0 + s * (y1 - y0)) for s in t]
    else:  # the grid's area: its frame is a parallelogram on the image
        (x0, y0), (x1, y1), _, (x3, y3) = places
        s, t = (g.ravel() for g in np.meshgrid(np.linspace(0.0, 1.0, 21), np.linspace(0.0, 1.0, 21)))
        inside = [_inside(x0 + a * (x1 - x0) + b * (x3 - x0), y0 + a * (y1 - y0) + b * (y3 - y0)) for a, b in zip(s, t)]
    return INSIDE if all(inside) else (PARTLY if any(inside) else OUTSIDE)


def best_image(acq: Acquisition, images: list[ImageData], prefer: str = "", folder: Path | None = None) -> int | None:
    """The index of the image to draw ``acq`` on: one that shows all of it — the one named ``prefer`` (the image the
    data were measured on, when their file says), else one from ``folder`` (the data's), the smallest first (the
    finest view) —, else one that shows part of it; None if none does.  (Places are the scanner's: an image of
    another sample may show them too.)"""
    ranked = []
    for index, image in enumerate(images):
        state = coverage(acq, on_image(acq, image))
        if state in (INSIDE, PARTLY):
            named = bool(prefer) and Path(image.name).stem == Path(prefer).stem
            near = folder is not None and Path(image.source_path).parent == Path(folder)
            ranked.append((state != INSIDE, not named, not near, image.x_size * image.y_size, index))
    return min(ranked)[-1] if ranked else None


def linked_image(dataset: SPMData) -> str:
    """The name of the image ``dataset`` was measured on when its file says (``LinkFilename`` of .vert files; a grid's
    topography), else ""."""
    topography = getattr(dataset, "topography", None)
    if topography is not None:
        return topography.name
    metadata = dataset.metadata if isinstance(dataset.metadata, dict) else {}
    for key, value in metadata.items():
        if str(key).split("/")[-1].strip().lower() == "linkfilename" and isinstance(value, str) and value.strip():
            return value.strip()
    return ""


# ------------------------------------------------------------------ Find (data browser)
@dataclasses.dataclass
class Site:
    """A file as the data browser's Find sees it (:func:`site_of`): an image with its ``frame`` on the sample, or
    spectroscopy data with their ``acquisition``; ``time``: when it was measured (s since the epoch)."""

    name: str
    time: float
    frame: tuple[float, float, float, float, float] | None = None  # an image
    unit: str = "m"
    rank: int = 0  # an image: the channels of one scan by preference — 0 topography, 1 current, 2 other (+3 backward)
    acquisition: Acquisition | None = None  # spectroscopy data
    linked: str = ""  # spectroscopy data: the image their file says they were measured on


@dataclasses.dataclass
class Mark:
    """Spectroscopy data found on an image: ``kind`` as :class:`Acquisition`'s, ``places`` as fractions of the image
    from its left and bottom; ``names``: the files measured there (several: the same place measured again);
    ``sources``: their indices among the sites given to :func:`find_on_images`."""

    kind: str
    places: list[tuple[float, float]]
    names: list[str]
    sources: list[int] = dataclasses.field(default_factory=list)


def acquired_at(dataset: SPMData, name: str = "") -> float | None:
    """When ``dataset`` was measured (s since the epoch) as its file gives it (most formats: its date and time; a
    .3ds grid: its start; .dat / .vert files: its file ``name``, e.g. "A260813.171722"); None if it gives nothing
    readable."""
    for key in ("Start time", "Date"):
        text = dataset.info.get(key)
        if isinstance(text, str) and text.strip():
            text = " ".join(text.split())
            for pattern in TIME_FORMATS:
                try:
                    return datetime.strptime(text, pattern).timestamp()
                except ValueError:
                    continue
    match = DATED_NAME.match(name or Path(dataset.source_path).name)
    if match:
        try:
            return datetime.strptime("".join(match.groups()), "%y%m%d%H%M%S").timestamp()
        except ValueError:
            pass
    return None


def site_of(dataset: SPMData, name: str, saved: float) -> Site | None:
    """``dataset`` (of the file ``name``) for :func:`find_on_images`; ``saved``: when its file was saved, its time
    when the file gives none.  None if it cannot take part: an image without a place on the sample, a movie (an
    image stack, also as a grid of frames: ``.mot``), data whose place is not known, or known only from the
    centre of a scan frame not given (.cur curves)."""
    if isinstance(dataset, GridData) and dataset.sweep.name == "Frame" and not dataset.sweep.unit:
        return None
    time = acquired_at(dataset, name)
    time = saved if time is None else time
    if isinstance(dataset, ImageData):
        frame = image_frame(dataset)
        if frame is None or isinstance(dataset, MovieData) or not dataset.channels:
            return None
        channel = dataset.channels[0]
        rank = {"m": 0, "A": 1}.get(channel.unit, 2) + (3 if channel.direction == "backward" else 0)
        return Site(name, time, frame=frame, unit=dataset.xy_unit, rank=rank)
    acq = acquisition(dataset)
    if acq is None or acq.relative:
        return None
    return Site(name, time, unit=acq.unit, acquisition=acq, linked=linked_image(dataset))


def find_on_images(sites: list[Site | None]) -> dict[int, list[Mark]]:
    """The data browser's Find: where the spectroscopy data among ``sites`` (files in the order listed) were measured,
    as marks on the images among them (by index).  Each data go on one image only, among those that show all of
    them: the image their file names, else the image measured last before them (the one the tip was placed on), else
    the first one after; of the files of that scan (one frame, within :data:`SAME_SCAN`), the topography, else the
    current.  Data that no image shows are left out; data drawn at the same place of an image (closer than
    :data:`SAME_SPOT`) are one mark."""
    images = [(k, site) for k, site in enumerate(sites) if site is not None and site.frame is not None]
    found: dict[int, list[Mark]] = {}
    cells: dict[tuple[int, int, int], list[Mark]] = {}  # (image, cell of the first place) -> its marks there
    for k, site in enumerate(sites):
        if site is None or site.acquisition is None:
            continue
        showing = []
        for index, image in images:
            if image.unit == site.unit:
                places = [to_frame(image.frame, x, y) for x, y in site.acquisition.places]
                if all(_inside(*place) for place in places):
                    showing.append((index, image, places))
        if not showing:
            continue  # (its image was not kept, or is not among the files)
        index, _, places = _nearest(site, k, showing)
        mark = Mark(site.acquisition.kind, places, [site.name], [k])
        cx, cy = (math.floor(f / SAME_SPOT) for f in places[0])
        same = next((other for dx in (-1, 0, 1) for dy in (-1, 0, 1) for other in cells.get((index, cx + dx, cy + dy), ())
                     if _same_mark(other, mark)), None)
        if same is not None:
            same.names.append(site.name)
            same.sources.append(k)
        else:
            found.setdefault(index, []).append(mark)
            cells.setdefault((index, cx, cy), []).append(mark)
    return found


def _nearest(site: Site, k: int, showing: list) -> tuple:
    """The (index, image, places) of :func:`find_on_images` that ``site`` (at index ``k``) goes on."""
    linked = [shown for shown in showing if site.linked and Path(shown[1].name).stem == Path(site.linked).stem]
    if linked:
        return linked[0]
    when = (site.time, k)  # (the order listed when the times are the same)
    before = [shown for shown in showing if (shown[1].time, shown[0]) < when]
    last = max(before, key=lambda s: (s[1].time, s[0])) if before else min(showing, key=lambda s: (s[1].time, s[0]))
    scan = [shown for shown in showing
            if abs(shown[1].time - last[1].time) <= SAME_SCAN and _same_frame(shown[1].frame, last[1].frame)]
    return min(scan, key=lambda s: (s[1].rank, abs(s[1].time - site.time)))


def _same_frame(a, b) -> bool:
    size = max(abs(a[0]), abs(a[1]))
    return all(abs(p - q) <= 1e-3 * size for p, q in zip(a[:4], b[:4])) and abs(a[4] - b[4]) < 1e-6


def _same_mark(a: Mark, b: Mark) -> bool:
    return a.kind == b.kind and len(a.places) == len(b.places) and all(
        math.hypot(p[0] - q[0], p[1] - q[1]) < SAME_SPOT for p, q in zip(a.places, b.places))
