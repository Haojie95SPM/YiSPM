# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Grid spectroscopy (CITS): its points, a part of it, its points on another image, a grid mirrored; a part of a line
spectroscopy, a line on other numbers of points and a line mirrored.  No GUI code.

Grid arrays are ``[row, column, sweep]`` with row 0 at the top (see :mod:`yispm.core.data`).  A grid's frame
(``x_size``, ``y_size``, centre ``x_offset``, ``y_offset``, ``angle``) places it on the sample, as an image's.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from ..core.data import GridData, ImageData
from . import geometry

SAME_FRAME = 1e-3  # frames whose sizes and centres differ by less than this share (fraction of the size)


def region_points(regions: list[list[int]], shape: tuple[int, ...]) -> list[tuple[int, int]]:
    """The points ``(row, column)`` inside the areas ``regions`` ([row0, row1, col0, col1], ends excluded) of a grid
    of ``shape`` (rows, columns, ...), each once, row by row."""
    rows, cols = shape[0], shape[1]
    inside = np.zeros((rows, cols), dtype=bool)
    for row0, row1, col0, col1 in regions:
        inside[max(row0, 0):min(row1, rows), max(col0, 0):min(col1, cols)] = True
    return [(int(r), int(c)) for r, c in zip(*np.nonzero(inside))]


def point_fractions(shape: tuple[int, ...], row: int, col: int) -> tuple[float, float]:
    """Where the centre of grid point (``row``, ``col``) is in its frame: fractions from the left and the bottom."""
    rows, cols = shape[0], shape[1]
    return (col + 0.5) / cols, (rows - row - 0.5) / rows


def to_sample(frame, fx: float, fy: float) -> tuple[float, float]:
    """A point of a frame (fractions from its left and bottom) on the sample (its frame turned by ``angle``,
    counter-clockwise)."""
    x_size, y_size, x_offset, y_offset, angle = frame
    u, v = (fx - 0.5) * x_size, (fy - 0.5) * y_size
    a = math.radians(angle)
    return x_offset + u * math.cos(a) - v * math.sin(a), y_offset + u * math.sin(a) + v * math.cos(a)


def to_frame(frame, x: float, y: float) -> tuple[float, float]:
    """A point of the sample in a frame: fractions from its left and bottom (the inverse of :func:`to_sample`)."""
    x_size, y_size, x_offset, y_offset, angle = frame
    a = math.radians(angle)
    dx, dy = x - x_offset, y - y_offset
    u, v = dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)
    return u / x_size + 0.5, v / y_size + 0.5


def frame_of(data) -> tuple[float, float, float, float, float]:
    """The frame of an image or a grid on the sample: (x_size, y_size, x_offset, y_offset, angle)."""
    return data.x_size, data.y_size, data.x_offset, data.y_offset, data.angle


def point_position(grid: GridData, row: int, col: int) -> tuple[float, float] | None:
    """Where grid point (``row``, ``col``) was measured on the sample: its recorded tip position, else its place in
    the grid's frame; None if the grid has neither."""
    if grid.positions is not None:
        x, y = (float(v) for v in grid.positions[row, col])
        if math.isfinite(x) and math.isfinite(y):
            return x, y
    if grid.x_size > 0 and grid.y_size > 0 and grid.xy_unit == "m":
        return to_sample(frame_of(grid), *point_fractions(grid.shape, row, col))
    return None


def same_frame(grid: GridData, image: ImageData) -> bool:
    """The image covers the grid's area exactly (its own topography), or has no frame on the sample to compare."""
    if not (grid.x_size > 0 and grid.y_size > 0 and image.x_size > 0 and image.y_size > 0) or image.axes \
            or grid.xy_unit != image.xy_unit:
        return True
    size = max(grid.x_size, grid.y_size)
    return all(abs(a - b) <= SAME_FRAME * size for a, b in zip(frame_of(grid)[:4], frame_of(image)[:4])) \
        and abs(grid.angle - image.angle) < 1e-6


def point_on_image(grid: GridData, row: int, col: int, image: ImageData) -> tuple[float, float]:
    """Where grid point (``row``, ``col``) is on ``image`` (its topography, or another image of the sample):
    fractions from the image's left and bottom (outside 0…1: off the image).

    By the frames on the sample (sizes, centres, angles) when both have one, in the same unit, and they overlap;
    else the image is taken as the grid's own area (the same fractions).
    """
    return fractions_on_image(grid, *point_fractions(grid.shape, row, col), image)


def fractions_on_image(grid: GridData, fx: float, fy: float, image: ImageData) -> tuple[float, float]:
    """Where the place (``fx``, ``fy``) of the grid's frame (fractions from its left and bottom; e.g. the corner of
    an area) is on ``image``, as :func:`point_on_image`."""
    if same_frame(grid, image):
        return fx, fy
    centre = to_frame(frame_of(image), grid.x_offset, grid.y_offset)
    if not (0.0 <= centre[0] <= 1.0 and 0.0 <= centre[1] <= 1.0):  # (frames apart: offsets not comparable)
        return fx, fy
    return to_frame(frame_of(image), *to_sample(frame_of(grid), fx, fy))


def region_corners(grid: GridData, region: list[int], image: ImageData | None = None) -> list[tuple[float, float]]:
    """The four corners of the area ``region`` = [row0, row1, col0, col1] (ends excluded, row 0 at the top) of a grid:
    fractions from the left and bottom of its frame or, with ``image``, of that image (a turned frame: a turned
    area), counter-clockwise from the bottom left."""
    rows, cols = grid.shape[:2]
    row0, row1, col0, col1 = region
    left, right, bottom, top = col0 / cols, col1 / cols, 1 - row1 / rows, 1 - row0 / rows
    corners = [(left, bottom), (right, bottom), (right, top), (left, top)]
    return corners if image is None else [fractions_on_image(grid, fx, fy, image) for fx, fy in corners]


def crop_image_like(image: ImageData, grid: GridData, region: list[int]) -> ImageData | None:
    """The part of ``image`` (the grid's topography) under the area ``region`` of the grid ([row0, row1, col0,
    col1]), when it covers the grid's frame exactly; else None."""
    if not same_frame(grid, image):
        return None
    rows, cols = grid.shape[:2]
    row0, row1, col0, col1 = region
    image_rows, image_cols = image.shape
    r0, c0 = round(row0 / rows * image_rows), round(col0 / cols * image_cols)
    r1, c1 = max(round(row1 / rows * image_rows), r0 + 1), max(round(col1 / cols * image_cols), c0 + 1)
    channels = [dataclasses.replace(c, data=np.array(c.data[r0:r1, c0:c1], dtype=float)) for c in image.channels]
    changes = dict(name=f"{image.name} (zoom)", channels=channels)
    if image.x_size > 0 and image.y_size > 0 and not image.axes:
        changes.update(x_size=image.x_size * (c1 - c0) / image_cols, y_size=image.y_size * (r1 - r0) / image_rows)
        changes.update(zip(("x_offset", "y_offset"), to_sample(frame_of(image), (c0 + c1) / 2 / image_cols,
                                                                 1 - (r0 + r1) / 2 / image_rows)))
        changes["origin"] = (0.0, 0.0)
    return dataclasses.replace(image, **changes)


def crop_grid(grid: GridData, region: list[int]) -> GridData:
    """Zoom of a grid: the spectra of the area ``region`` ([row0, row1, col0, col1], ends excluded, row 0 at the
    top) as a new grid "… (zoom)", its frame that part of the grid's (its topography too, when it covers the
    grid's frame exactly)."""
    row0, row1, col0, col1 = (int(v) for v in region)
    rows, cols, _ = grid.shape
    if not (0 <= row0 < row1 <= rows and 0 <= col0 < col1 <= cols):
        raise ValueError("The area is outside the grid")
    channels = [dataclasses.replace(c, data=np.array(c.data[row0:row1, col0:col1], dtype=float)) for c in grid.channels]
    parameters = [dataclasses.replace(p, data=np.array(p.data[row0:row1, col0:col1]))
                  if np.ndim(p.data) >= 2 and np.shape(p.data)[:2] == (rows, cols) else p for p in grid.parameters]
    changes: dict = dict(name=f"{grid.name} (zoom)", channels=channels, parameters=parameters,
                         info={**grid.info, "Zoom": f"{col1 - col0}×{row1 - row0} points at column {col0}, row {row0}"})
    if grid.positions is not None:
        changes["positions"] = np.array(grid.positions[row0:row1, col0:col1])
    if grid.x_size > 0 and grid.y_size > 0:
        centre = to_sample(frame_of(grid), (col0 + col1) / 2 / cols, 1 - (row0 + row1) / 2 / rows)
        changes.update(x_size=grid.x_size * (col1 - col0) / cols, y_size=grid.y_size * (row1 - row0) / rows,
                       x_offset=centre[0], y_offset=centre[1])
    if grid.topography is not None:
        changes["topography"] = crop_image_like(grid.topography, grid, [row0, row1, col0, col1])
    return dataclasses.replace(grid, **changes)


def _per_point(grid: GridData, values) -> bool:
    """True for per-point values of ``grid`` (``parameters``, ``positions``): one (or one pair) per point."""
    return values is not None and np.ndim(values) >= 2 and np.shape(values)[:2] == grid.shape[:2]


def redimension_grid(grid: GridData, rows: int, cols: int) -> GridData:
    """Redimension of a grid: ``rows`` × ``cols`` points over the same frame as a new grid "… (redimension)", every
    spectrum of a new point interpolated between those around it (more points) or the average of those it covers
    (fewer; :func:`.geometry.redimension`, points without data left out).  The sweep, the frame and the topography
    stay; the tip positions and the per-point parameters follow."""
    if rows < 1 or cols < 1:
        raise ValueError("The new grid needs at least 1 × 1 points")
    old_rows, old_cols, n = grid.shape
    channels = [dataclasses.replace(c, data=geometry.redimension(c.data, rows, cols)) for c in grid.channels]
    parameters = [dataclasses.replace(p, data=geometry.redimension(p.data, rows, cols)) if _per_point(grid, p.data)
                  else p for p in grid.parameters]
    changes: dict = dict(name=f"{grid.name} (redimension)", channels=channels, parameters=parameters,
                         info={**grid.info, "Redimension": f"{old_cols}×{old_rows} points → {cols}×{rows} "
                                                          f"({n} points along {grid.sweep.name.lower()} each)"})
    if _per_point(grid, grid.positions):
        changes["positions"] = geometry.redimension(grid.positions, rows, cols)
    return dataclasses.replace(grid, **changes)


def recalibrate_grid_frame(grid: GridData, x_factor: float, y_factor: float, unit: str | None = None) -> GridData:
    """The frame of a grid recalibrated: its width × ``x_factor`` and height × ``y_factor`` (SI values; ``unit``: a new
    unit of X and Y), a negative factor mirroring it (its points, positions and topography); the tip positions scaled
    about the frame's centre alike (a piezo calibration corrected)."""
    rows, cols, _n = grid.shape
    flips = (("horizontal", x_factor < 0, 1), ("vertical", y_factor < 0, 0))

    def mirrored(values: np.ndarray) -> np.ndarray:
        values = np.asarray(values)
        for _kind, flip, axis in flips:
            if flip:
                values = np.flip(values, axis=axis)
        return np.array(values)

    channels = [dataclasses.replace(c, data=mirrored(c.data)) for c in grid.channels]
    parameters = [dataclasses.replace(p, data=mirrored(p.data)) if _per_point(grid, p.data) else p
                  for p in grid.parameters]
    changes: dict = dict(channels=channels, parameters=parameters,
                         x_size=abs(grid.x_size * x_factor), y_size=abs(grid.y_size * y_factor))
    if unit is not None:
        changes["xy_unit"] = unit
    if _per_point(grid, grid.positions):
        positions = np.array(grid.positions, dtype=float)
        centre = np.array([grid.x_offset, grid.y_offset])
        a = math.radians(grid.angle)  # (the factors along the frame's own axes, turned by its angle)
        ex, ey = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        u, v = (positions - centre) @ ex, (positions - centre) @ ey
        changes["positions"] = mirrored(centre + (u * abs(x_factor))[..., None] * ex
                                        + (v * abs(y_factor))[..., None] * ey)
    if grid.topography is not None and any(flip for _kind, flip, _axis in flips):
        image = grid.topography
        topography_channels = [dataclasses.replace(c, data=mirrored(c.data)) for c in image.channels]
        changes["topography"] = dataclasses.replace(image, channels=topography_channels)
    return dataclasses.replace(grid, **changes)


# Image tool bar ▸ Mirror: what each one does, as noted in the processing of the new window
MIRROR_NOTES = {"horizontal": "horizontal mirror (left ↔ right)", "vertical": "vertical mirror (top ↔ bottom)"}


def mirror_grid(grid: GridData, kind: str) -> GridData:
    """Horizontal (left ↔ right) or vertical (top ↔ bottom) mirror of a grid as a new grid "… (horizontal mirror)":
    its spectra, tip positions, per-point values and topography in the mirrored places, the frame kept (each spectrum
    keeps the tip position it was measured at)."""
    if kind not in MIRROR_NOTES:
        raise ValueError(f"Unknown mirror {kind!r}")
    mirrored = recalibrate_grid_frame(grid, -1.0 if kind == "horizontal" else 1.0,
                                      -1.0 if kind == "vertical" else 1.0)
    return dataclasses.replace(mirrored, name=f"{grid.name} ({kind} mirror)",
                               info={**grid.info, "Mirror": MIRROR_NOTES[kind]})


def _turned_maps(values: np.ndarray, degrees: float, pixel: tuple[float, float], expand: bool, fill: str
                 ) -> np.ndarray:
    """Every map of ``values`` (rows × columns, or rows × columns × layers) turned as :func:`.geometry.rotate` turns an
    image."""
    values = np.asarray(values, dtype=float)
    if values.ndim == 2:
        return geometry.rotate(values, degrees, pixel, expand, fill)
    layers = [geometry.rotate(values[:, :, k], degrees, pixel, expand, fill) for k in range(values.shape[2])]
    return np.stack(layers, axis=2)


def rotate_grid(grid: GridData, degrees: float, expand: bool = True, fill: str = "none") -> GridData:
    """A grid turned by ``degrees`` (counter-clockwise) about the centre of its frame (user's wish: the image tools of
    a grid), as a new grid "… (rotated …°)": every map of every channel turned as an image is (:func:`.geometry.rotate`:
    quarter turns exactly, other angles interpolated — each new point's spectrum interpolated between the measured
    ones —, ``expand``: the whole turned frame, else the grid's size; the corners without data empty or filled,
    ``fill``), the per-point values, tip positions and topography alike; the frame turned the other way, so that every
    spectrum stays where it was measured on the sample."""
    rows, cols, _n = grid.shape
    sized = grid.x_size > 0 and grid.y_size > 0
    pixel = (grid.y_size / rows, grid.x_size / cols) if sized else (1.0, 1.0)
    turns = geometry.quarter_turns(degrees)
    exact = turns is not None and (expand or turns % 2 == 0 or rows == cols)
    new_rows, new_cols = geometry.rotated_shape((rows, cols), degrees, pixel, expand)

    def turned(values: np.ndarray) -> np.ndarray:
        return _turned_maps(values, degrees, pixel, expand, fill)

    channels = [dataclasses.replace(c, data=turned(c.data)) for c in grid.channels]
    parameters = [dataclasses.replace(p, data=turned(p.data)) if _per_point(grid, p.data) else p
                  for p in grid.parameters]
    direction = "counter-clockwise" if degrees > 0 else "clockwise"
    note = f"rotated by {abs(degrees):g}°" + (f" ({direction})" if degrees % 180 else "")
    if turns is None:
        note += ", whole frame" if expand else ", corners cut"
    if fill != "none" and not exact:
        note += f", empty corners filled: {geometry.CORNER_FILLS[fill].lower()}"
    changes: dict = dict(name=f"{grid.name} (rotated {degrees:g}°)", channels=channels, parameters=parameters,
                         angle=(grid.angle - degrees + 180.0) % 360.0 - 180.0,
                         info={**grid.info, "Rotation": note})
    if sized:
        if exact and turns % 2:  # a quarter turn: the frame's sides swap
            changes.update(x_size=grid.y_size, y_size=grid.x_size)
        else:
            changes.update(x_size=new_cols * pixel[1], y_size=new_rows * pixel[0])
    if _per_point(grid, grid.positions):
        positions = np.asarray(grid.positions, dtype=float)
        changes["positions"] = np.stack([turned(positions[:, :, k]) for k in range(positions.shape[2])], axis=2)
    if grid.topography is not None:
        topo = grid.topography
        t_rows, t_cols = topo.shape
        t_pixel = (topo.y_size / t_rows, topo.x_size / t_cols) if topo.x_size > 0 and topo.y_size > 0 else (1.0, 1.0)
        t_turns = geometry.quarter_turns(degrees)
        t_exact = t_turns is not None and (expand or t_turns % 2 == 0 or t_rows == t_cols)
        t_rows2, t_cols2 = geometry.rotated_shape((t_rows, t_cols), degrees, t_pixel, expand)
        t_changes: dict = dict(channels=[dataclasses.replace(c, data=geometry.rotate(c.data, degrees, t_pixel, expand,
                                                                                     fill)) for c in topo.channels],
                               angle=(topo.angle - degrees + 180.0) % 360.0 - 180.0)
        if topo.x_size > 0 and topo.y_size > 0:
            if t_exact and t_turns % 2:
                t_changes.update(x_size=topo.y_size, y_size=topo.x_size)
            else:
                t_changes.update(x_size=t_cols2 * t_pixel[1], y_size=t_rows2 * t_pixel[0])
        changes["topography"] = dataclasses.replace(topo, **t_changes)
    return dataclasses.replace(grid, **changes)


def mirrored_step(step, kind: str, shape: tuple[int, int]):
    """A processing step of a map for the map mirrored (``kind``: "horizontal" or "vertical"; ``shape``: its rows and
    columns): the areas it holds ([row0, row1, col0, col1, …], ends excluded, row 0 at the top — e.g. the regions
    discarded by Flatten plus) in their mirrored places; any other step as it is."""
    if not (isinstance(step, dict) and isinstance(step.get("regions"), list)):
        return step
    rows, cols = shape
    regions = []
    for region in step["regions"]:
        row0, row1, col0, col1, *rest = region
        if kind == "horizontal":
            col0, col1 = cols - col1, cols - col0
        else:
            row0, row1 = rows - row1, rows - row0
        regions.append([row0, row1, col0, col1, *rest])
    return {**step, "regions": regions}


def _per_spectrum(line: GridData, values: np.ndarray, count: int) -> bool:
    """True for per-point values of ``line`` (``parameters``), one per spectrum."""
    return np.ndim(values) >= 2 and np.shape(values)[:2] == (1, count)


def crop_line(line: GridData, spectra: tuple[int, int], points: tuple[int, int]) -> GridData:
    """Zoom of a line spectroscopy: the spectra ``spectra`` = (first, end) and, of each, the points ``points`` =
    (first, end) along the sweep (ends excluded) as a new line "… (zoom)".  The tip positions, the place of each
    spectrum along the line (``line_axis``), the per-spectrum parameters and the length follow; the topography
    stays (the line still lies on it)."""
    s0, s1 = (int(v) for v in spectra)
    p0, p1 = (int(v) for v in points)
    _rows, count, n = line.shape
    if not (0 <= s0 < s1 <= count and 0 <= p0 < p1 <= n):
        raise ValueError("The area is outside the line")
    channels = [dataclasses.replace(c, data=np.array(c.data[:, s0:s1, p0:p1], dtype=float)) for c in line.channels]
    parameters = [dataclasses.replace(p, data=np.array(p.data[:, s0:s1])) if _per_spectrum(line, p.data, count) else p
                  for p in line.parameters]
    changes: dict = dict(name=f"{line.name} (zoom)", channels=channels, parameters=parameters,
                         sweep=dataclasses.replace(line.sweep, values=np.array(line.sweep.values[p0:p1], dtype=float)),
                         info={**line.info, "Zoom": f"spectra {s0 + 1}…{s1} of {count}, points {p0 + 1}…{p1} of {n}"})
    if line.positions is not None:
        changes["positions"] = np.array(line.positions[:, s0:s1])
    if line.line_axis is not None:
        changes["line_axis"] = dataclasses.replace(line.line_axis,
                                                   values=np.array(line.line_axis.values[s0:s1], dtype=float))
    if line.x_size > 0:
        changes["x_size"] = line.x_size * (s1 - s0) / count
    return dataclasses.replace(line, **changes)


def redimension_line(line: GridData, spectra: int, points: int) -> GridData:
    """Redimension of a line spectroscopy: ``spectra`` spectra of ``points`` points each, over the same line and
    sweep range, as a new line "… (redimension)" (interpolated when there are more, averaged when fewer: see
    :func:`.geometry.redimension`).  The tip positions, the place of each spectrum along the line and the
    per-spectrum parameters follow."""
    if spectra < 1 or points < 1:
        raise ValueError("The new line needs at least 1 spectrum of 1 point")
    _rows, count, n = line.shape
    channels = [dataclasses.replace(c, data=geometry.redimension(c.data[0], spectra, points)[np.newaxis])
                for c in line.channels]
    parameters = [dataclasses.replace(p, data=geometry.redimension(p.data, 1, spectra))
                  if _per_spectrum(line, p.data, count) and np.ndim(p.data) == 2 else p for p in line.parameters]
    changes: dict = dict(name=f"{line.name} (redimension)", channels=channels, parameters=parameters,
                         sweep=dataclasses.replace(line.sweep,
                                                   values=geometry.resampled_values(line.sweep.values, points)),
                         info={**line.info, "Redimension": f"{count} spectra × {n} points → {spectra} × {points}"})
    if line.positions is not None:
        changes["positions"] = geometry.redimension(line.positions[0], spectra, 2)[np.newaxis]
    if line.line_axis is not None:
        changes["line_axis"] = dataclasses.replace(
            line.line_axis, values=geometry.resampled_values(line.line_axis.values, spectra))
    return dataclasses.replace(line, **changes)


def mirror_line(line: GridData, along: str) -> GridData:
    """A line spectroscopy mirrored ``along`` "position" (its spectra in the other order: the first one at the end of
    the line) or "sweep" (each spectrum's points in the other order: its value at the lowest sweep value at the
    highest), the line and the sweep keeping their values.  The tip positions and the per-spectrum parameters follow
    the spectra (each keeps where it was measured)."""
    _rows, count, _n = line.shape
    if along == "sweep":
        channels = [dataclasses.replace(c, data=np.array(np.asarray(c.data)[..., ::-1], dtype=float))
                    for c in line.channels]
        return dataclasses.replace(line, channels=channels)
    if along != "position":
        raise ValueError(f"Unknown direction {along!r}")
    channels = [dataclasses.replace(c, data=np.array(np.asarray(c.data)[:, ::-1], dtype=float)) for c in line.channels]
    parameters = [dataclasses.replace(p, data=np.array(p.data[:, ::-1])) if _per_spectrum(line, p.data, count) else p
                  for p in line.parameters]
    changes: dict = dict(channels=channels, parameters=parameters)
    if line.positions is not None:
        changes["positions"] = np.array(line.positions[:, ::-1])
    if line.line_axis is not None:  # (the same values, increasing along the line: first + last − each, reversed)
        values = np.asarray(line.line_axis.values, dtype=float)
        changes["line_axis"] = dataclasses.replace(line.line_axis, values=values[0] + values[-1] - values[::-1])
    return dataclasses.replace(line, **changes)
