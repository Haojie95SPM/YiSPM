# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""vdW heterostructure edges (user's wish), no GUI code: the outlines of the 2D materials of a stack (graphene, hBN,
graphite...) drawn on its optical picture, from AFM images — which show the stacking, on a small field — and from the
optical picture — which shows the whole device, but hardly the stacking.

* **AFM frames** (:class:`Frame`): an image's size, centre and rotation in the scanner's coordinates (metres, Y up) and
  its pixels.  Every frame keeps its true size and proportions on the picture.
* **Placement on the picture** (:class:`Placement`): a similarity from the scanner's coordinates to the picture's pixels
  (X to the right, Y down, (0, 0) the top-left corner of the picture): the picture's calibration (metres per pixel),
  a rotation, a position, the scanner's X maybe mirrored.  Frames moved together keep their places relative to each
  other (:meth:`Placement.moved_like`).
* **From point pairs** (:func:`fit_placement`, :func:`fit_shared`): the placement that maps points clicked on the AFM
  images best onto the same points clicked on the picture (least squares; scans placed apart share the angle and the
  calibration); two pairs fix it, more average the clicks out.
* **Automatic alignment** (:func:`align_frames`): the edges of the AFM images (the size of their smoothed gradient,
  particles and scan-line jumps removed first) found among the edges of the picture — normalized cross-correlation
  with masks (the frames' footprints; the metal contacts left out), computed for every position at once by Fourier
  transforms, for every angle and, the picture's calibration unknown, every calibration that puts the frames on it at
  a sensible size: the frames' true sizes then give the picture's calibration.  The scans of one session share the
  angle and the calibration, each at its own place (the stage moved between them).  Coarse, then finer around the best
  matches; the score (−1…1) tells how good a match is.
* **Region of a material** (:func:`grow_region`): the pixels connected to points picked on it whose features — the
  ticked AFM channels, each scaled to its range (:func:`afm_features`), or the picture's colours in CIE L*a*b*
  (:func:`lab_colours`) — are within a tolerance of a picked point's; cleaned by :func:`clean_region` (holes filled,
  smoothed, specks removed).
* **Metal contacts** (:func:`contacts_mask`): the gold pads of the picture (bright yellow, or the colour picked on
  them), left out of the regions grown on the picture and of the alignment.
* **Outlines** (:func:`material_outlines`): the material inside the AFM frames where it was picked from their regions,
  elsewhere from the picture's, put together on a grid finer than the picture's pixels (as fine as the AFM images); its
  border by marching squares, simplified (Douglas–Peucker: :func:`simplify_polygon`) into closed polygons in picture
  pixels.
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
import math
import os
import warnings
from collections.abc import Callable, Sequence

import numpy as np

from .contours import contour_lines
from .geometry import bilinear
from .masks import fill_holes, grow, remove_small, shrink

#: The first (coarse) search of the automatic alignment: each group of AFM frames about this many pixels across (its
#: diagonal), on pixels of the picture made larger for it — and the picture at most ``COARSE_SIDE`` pixels across.
COARSE_DIAGONAL, COARSE_SIDE = 56, 200
#: The best distinct matches of the coarse search at each calibration (``PER_SCALE``) checked once with each group about
#: ``CHECK_DIAGONAL`` pixels across (scores of one size, compared); the best of those refined (each group then at most
#: ``MEDIUM_DIAGONAL`` pixels across), and the best of them refined further, down to the picture's pixels.
PER_SCALE, CHECK_DIAGONAL, COARSE_PICKS, MEDIUM_DIAGONAL, FINE_PICKS = 4, 96, 6, 128, 2
#: The coarse search made with this many scans at most (those of the most structure; the others are placed after).
LEADS = 2
#: The correlations computed at once (threads: the transforms let go of Python meanwhile).
THREADS = max(1, min(8, (os.cpu_count() or 2) - 1))
#: The finer searches around the matches: at most this many pixels across the part of the picture searched.
FINE_SIDE = 200
#: The smallest share of an AFM frame's footprint that must lie on the picture (outside the metal contacts) for a match.
MIN_OVERLAP = 0.5
#: The calibration unknown: the frames from 8 % to 100 % of the picture's shorter side, in steps of 12 %.
FOOTPRINT_RANGE, SCALE_STEP = (0.08, 1.0), 1.12
#: The source format of an optical picture with the outlines of its materials, shown in a window of its own
#: (:class:`yispm.gui.heterostructure_window.HeterostructureWindow`); its metadata keep them under the same key.
HETEROSTRUCTURE_FORMAT = "vdW heterostructure edges"


def is_heterostructure(dataset) -> bool:
    """An optical picture with the outlines of its materials (made by vdW heterostructures edges)."""
    return getattr(dataset, "source_format", "") == HETEROSTRUCTURE_FORMAT


def picture_to_frame(points, shape: tuple[int, int], scale: float) -> np.ndarray:
    """Points of a picture (n × 2: X, Y in pixels, Y down, from its top-left corner) in the coordinates of its frame
    (metres, Y up, (0, 0) its centre), the picture having ``shape`` (rows, columns) and ``scale`` metres per pixel."""
    rows, cols = shape
    p = np.asarray(points, dtype=float).reshape(-1, 2)
    return np.column_stack([(p[:, 0] - cols / 2) * scale, (rows / 2 - p[:, 1]) * scale])


# ------------------------------------------------------------------------------------------------------- AFM frames
@dataclasses.dataclass(frozen=True)
class Frame:
    """An AFM frame: its size (``width``, ``height``, metres), its centre (``x``, ``y``) in the scanner's coordinates
    and its rotation (``angle``, degrees counter-clockwise), and its pixels (``rows``, ``cols``; row 0 on top)."""

    width: float
    height: float
    rows: int
    cols: int
    x: float = 0.0
    y: float = 0.0
    angle: float = 0.0

    @classmethod
    def of(cls, dataset, shape: tuple[int, int] | None = None) -> Frame:
        """The frame of an image (its size, offset and scan angle); ``shape``: of the channel used (default the
        image's)."""
        rows, cols = shape if shape is not None else dataset.shape
        return cls(float(dataset.x_size), float(dataset.y_size), int(rows), int(cols), float(dataset.x_offset),
                   float(dataset.y_offset), float(dataset.angle or 0.0))

    @property
    def pixel(self) -> float:
        """The size of a pixel (metres; the longer of its sides)."""
        return max(abs(self.width) / max(self.cols, 1), abs(self.height) / max(self.rows, 1))

    def scanner(self, rows, cols) -> tuple[np.ndarray, np.ndarray]:
        """The scanner's X, Y (metres) of positions in the image (fractional rows and columns, pixel centres at whole
        numbers)."""
        lx = (np.asarray(cols, dtype=float) + 0.5) / self.cols * self.width - self.width / 2
        ly = self.height / 2 - (np.asarray(rows, dtype=float) + 0.5) / self.rows * self.height
        c, s = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        return self.x + lx * c - ly * s, self.y + lx * s + ly * c

    def pixels(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """The positions in the image (fractional rows, columns) of scanner coordinates."""
        dx, dy = np.asarray(x, dtype=float) - self.x, np.asarray(y, dtype=float) - self.y
        c, s = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        lx, ly = dx * c + dy * s, -dx * s + dy * c
        return (self.height / 2 - ly) / self.height * self.rows - 0.5, \
            (lx + self.width / 2) / self.width * self.cols - 0.5

    def corners(self) -> np.ndarray:
        """The scanner's X, Y of the frame's corners (4 × 2): top left, top right, bottom right, bottom left."""
        rows = np.array([-0.5, -0.5, self.rows - 0.5, self.rows - 0.5])
        cols = np.array([-0.5, self.cols - 0.5, self.cols - 0.5, -0.5])
        return np.column_stack(self.scanner(rows, cols))


# -------------------------------------------------------------------------------------------- placement on the picture
@dataclasses.dataclass
class Placement:
    """Where AFM frames lie on the optical picture: a similarity from the scanner's coordinates (metres, Y up) to the
    picture's pixels (X to the right, Y down; (0, 0) the top-left corner of the picture).

    The scanner point (``x0``, ``y0``) lies at the picture point (``x``, ``y``); ``scale``: metres per picture pixel
    (the picture's calibration); ``angle``: the frames turned counter-clockwise on the picture (degrees);
    ``mirrored``: the scanner's X reversed (a camera that mirrors the picture)."""

    scale: float = 1e-7
    angle: float = 0.0
    x: float = 0.0
    y: float = 0.0
    x0: float = 0.0
    y0: float = 0.0
    mirrored: bool = False

    def _w(self) -> complex:
        """The rotation and scaling as one complex number (picture pixels per metre)."""
        turn = math.radians(self.angle)
        return complex(math.cos(turn), math.sin(turn)) / self.scale

    def to_picture(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """The picture's X, Y (pixels, Y down) of scanner coordinates (metres)."""
        dx = np.asarray(x, dtype=float) - self.x0
        dy = np.asarray(y, dtype=float) - self.y0
        if self.mirrored:
            dx = -dx
        w = self._w()
        return self.x + w.real * dx - w.imag * dy, self.y - (w.imag * dx + w.real * dy)

    def to_scanner(self, px, py) -> tuple[np.ndarray, np.ndarray]:
        """The scanner's X, Y (metres) of points of the picture (pixels, Y down)."""
        u = np.asarray(px, dtype=float) - self.x
        v = self.y - np.asarray(py, dtype=float)
        w = self._w()
        n = abs(w) ** 2
        dx, dy = (u * w.real + v * w.imag) / n, (v * w.real - u * w.imag) / n
        if self.mirrored:
            dx = -dx
        return self.x0 + dx, self.y0 + dy

    def matrix(self) -> tuple[np.ndarray, np.ndarray]:
        """(A, t): picture = A @ scanner + t."""
        w = self._w()
        rotation = np.array([[w.real, -w.imag], [w.imag, w.real]])
        mirror = np.diag([-1.0, 1.0]) if self.mirrored else np.eye(2)
        a = np.diag([1.0, -1.0]) @ rotation @ mirror
        return a, np.array([self.x, self.y]) - a @ np.array([self.x0, self.y0])

    @classmethod
    def from_matrix(cls, a: np.ndarray, t: np.ndarray, x0: float = 0.0, y0: float = 0.0) -> Placement:
        """The placement of picture = ``a`` @ scanner + ``t`` (``a``: a similarity, maybe mirrored), referred to the
        scanner point (``x0``, ``y0``)."""
        b = np.diag([1.0, -1.0]) @ np.asarray(a, dtype=float)  # (Y up again: a rotation × scale, maybe mirrored)
        mirrored = bool(np.linalg.det(b) < 0)
        if mirrored:
            b = b @ np.diag([-1.0, 1.0])
        k = math.sqrt(abs(float(np.linalg.det(b))))
        if not k > 0:
            raise ValueError("Not a placement: the frames would have no size")
        x, y = np.asarray(a, dtype=float) @ np.array([x0, y0]) + np.asarray(t, dtype=float)
        return cls(scale=1.0 / k, angle=normal_angle(math.degrees(math.atan2(b[1, 0], b[0, 0]))), x=float(x),
                   y=float(y), x0=float(x0), y0=float(y0), mirrored=mirrored)

    def referred_to(self, x0: float, y0: float) -> Placement:
        """The same placement referred to another scanner point (e.g. the centre of another frame)."""
        x, y = self.to_picture(x0, y0)
        return dataclasses.replace(self, x=float(x), y=float(y), x0=float(x0), y0=float(y0))

    def moved_like(self, old: Placement, new: Placement) -> Placement:
        """This placement moved on the picture as ``old`` became ``new`` (frames moved together)."""
        a_old, t_old = old.matrix()
        a_new, t_new = new.matrix()
        a, t = self.matrix()
        change = a_new @ np.linalg.inv(a_old)
        return Placement.from_matrix(change @ a, change @ (t - t_old) + t_new, self.x0, self.y0)

    def to_dict(self) -> dict:
        return {"scale": self.scale, "angle": self.angle, "x": self.x, "y": self.y, "x0": self.x0, "y0": self.y0,
                "mirrored": self.mirrored}

    @classmethod
    def from_dict(cls, values) -> Placement:
        """The placement of :meth:`to_dict`; ValueError for wrong values."""
        try:
            placement = cls(scale=float(values["scale"]), angle=float(values.get("angle", 0.0)),
                            x=float(values.get("x", 0.0)), y=float(values.get("y", 0.0)),
                            x0=float(values.get("x0", 0.0)), y0=float(values.get("y0", 0.0)),
                            mirrored=bool(values.get("mirrored", False)))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"Not a placement: {exc}") from None
        numbers = (placement.scale, placement.angle, placement.x, placement.y, placement.x0, placement.y0)
        if not all(math.isfinite(v) for v in numbers) or placement.scale <= 0:
            raise ValueError("Not a placement")
        return placement


def normal_angle(degrees: float) -> float:
    """An angle in (−180°, 180°]."""
    angle = math.fmod(float(degrees), 360.0)
    if angle <= -180.0:
        angle += 360.0
    elif angle > 180.0:
        angle -= 360.0
    return angle


def fit_placement(scanner_points, picture_points, start: Placement,
                  fixed_scale: bool = False) -> tuple[Placement, float]:
    """The placement that maps the scanner points (n × 2, metres) best onto the picture points (n × 2, pixels, Y down):
    least squares — one pair only moves ``start``; ``fixed_scale``: the calibration of ``start`` kept.  Mirrored as
    ``start`` is.  Returns it and the root-mean-square distance (picture pixels) between the picture points and where it
    puts the scanner points.  ValueError without pairs, or for pairs whose scanner points all coincide."""
    a = np.asarray(scanner_points, dtype=float).reshape(-1, 2)
    b = np.asarray(picture_points, dtype=float).reshape(-1, 2)
    if not len(a) or len(a) != len(b):
        raise ValueError("No point pairs")
    sign = -1.0 if start.mirrored else 1.0
    za = sign * (a[:, 0] - start.x0) + 1j * (a[:, 1] - start.y0)  # (the scanner, X maybe mirrored)
    zb = b[:, 0] - 1j * b[:, 1]  # (the picture with Y up)
    w = start._w()
    if len(a) > 1:
        ca, cb = za - za.mean(), zb - zb.mean()
        spread = float(np.sum(np.abs(ca) ** 2))
        if not spread > 0:
            raise ValueError("The points of the AFM images coincide")
        fitted = complex(np.sum(np.conj(ca) * cb) / spread)
        if abs(fitted) == 0:
            raise ValueError("The points of the picture coincide")
        w = fitted / abs(fitted) * abs(w) if fixed_scale else fitted
    t = complex(zb.mean() - w * za.mean())
    placement = Placement(scale=1.0 / abs(w), angle=normal_angle(math.degrees(math.atan2(w.imag, w.real))), x=t.real,
                          y=-t.imag, x0=start.x0, y0=start.y0, mirrored=start.mirrored)
    residual = zb - (w * za + t)
    return placement, float(np.sqrt(np.mean(np.abs(residual) ** 2)))


# ---------------------------------------------------------------------------------------------------------- colours
def lab_colours(rgb: np.ndarray) -> np.ndarray:
    """CIE L*a*b* (D65 white) of sRGB colours (… × 3, 0–255), as float32: L* 0…100, a* and b* about −100…100; the
    distance between two colours is their difference ΔE (1: barely seen)."""
    c = np.asarray(rgb, dtype=np.float32) / 255.0
    linear = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = linear[..., 0], linear[..., 1], linear[..., 2]
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    edge = (6.0 / 29.0) ** 3

    def f(t):
        return np.where(t > edge, np.cbrt(np.maximum(t, edge)), t / (3 * (6.0 / 29.0) ** 2) + 4.0 / 29.0)

    fx, fy, fz = f(x), f(y), f(z)
    return np.stack([116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)], axis=-1).astype(np.float32)


def afm_features(images: Sequence[np.ndarray]) -> np.ndarray:
    """The AFM images of one frame (each rows × cols, one shape) as features (rows × cols × images): each scaled so that
    its 1st…99th percentiles span 0…100 (a tolerance is then a percentage of each image's range); NaN kept."""
    layers = []
    for image in images:
        z = np.asarray(image, dtype=np.float32)
        finite = z[np.isfinite(z)]
        if finite.size:
            low, high = np.percentile(finite, [1.0, 99.0])
            span = float(high - low) or float(np.ptp(finite)) or 1.0
            z = (z - low) * np.float32(100.0 / span)
        layers.append(z)
    if not layers:
        raise ValueError("No AFM image")
    if len({layer.shape for layer in layers}) > 1:
        raise ValueError("The AFM images of one frame have different sizes")
    return np.stack(layers, axis=-1)


def smooth_features(features: np.ndarray, sigma: float = 1.0) -> np.ndarray:
    """Features (rows × cols [× k]) smoothed by a Gaussian of ``sigma`` pixels (missing pixels stay missing, without
    spreading)."""
    from scipy import ndimage

    values = np.asarray(features, dtype=np.float32)
    if sigma <= 0:
        return values.copy()
    flat = values.ndim == 2
    if flat:
        values = values[..., None]
    out = np.empty_like(values)
    for k in range(values.shape[2]):
        layer = values[..., k]
        good = np.isfinite(layer)
        weight = ndimage.gaussian_filter(good.astype(np.float32), sigma)
        total = ndimage.gaussian_filter(np.where(good, layer, 0.0).astype(np.float32), sigma)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[..., k] = np.where(good & (weight > 1e-3), total / weight, np.nan)
    return out[..., 0] if flat else out


# ---------------------------------------------------------------------------------------------------------- regions
def seed_values(features: np.ndarray, seeds: Sequence[tuple[int, int]], radius: int = 1) -> list[np.ndarray | None]:
    """The features of each picked point: their mean over the (2 × ``radius`` + 1)² pixels around it (None for a point
    outside the image or without data)."""
    f = np.asarray(features)
    if f.ndim == 2:
        f = f[..., None]
    rows, cols = f.shape[:2]
    values: list[np.ndarray | None] = []
    for row, col in seeds:
        row, col = int(row), int(col)
        if not (0 <= row < rows and 0 <= col < cols):
            values.append(None)
            continue
        block = f[max(row - radius, 0):row + radius + 1, max(col - radius, 0):col + radius + 1].reshape(-1, f.shape[2])
        block = block[np.all(np.isfinite(block), axis=1)]
        values.append(block.mean(axis=0) if len(block) else None)
    return values


def grow_region(features: np.ndarray, seeds: Sequence[tuple[int, int]], tolerance: float,
                exclude: np.ndarray | None = None) -> np.ndarray:
    """The region of a material: the pixels connected (along X and Y) to a picked point (row, column) whose features
    (rows × cols [× k]) are within ``tolerance`` (their distance) of that point's (:func:`seed_values`); pixels without
    data and those of ``exclude`` (e.g. the metal contacts) never in it."""
    from scipy import ndimage

    f = np.asarray(features, dtype=np.float32)
    if f.ndim == 2:
        f = f[..., None]
    valid = np.all(np.isfinite(f), axis=2)
    if exclude is not None and np.shape(exclude) == valid.shape:
        valid &= ~np.asarray(exclude, dtype=bool)
    region = np.zeros(valid.shape, dtype=bool)
    tolerance2 = float(tolerance) ** 2
    for (row, col), reference in zip(seeds, seed_values(f, seeds)):
        row, col = int(row), int(col)
        if reference is None or not valid[row, col]:
            continue
        near = valid & (np.sum((f - reference.astype(np.float32)) ** 2, axis=2) <= tolerance2)
        near[row, col] = True
        labels, _count = ndimage.label(near)
        region |= labels == labels[row, col]
    return region


def clean_region(mask: np.ndarray, fill: bool = True, smooth: float = 0.0, smallest: int = 0) -> np.ndarray:
    """A region cleaned: smoothed (``smooth`` pixels: opened then closed, which removes thin spikes and fills narrow
    gaps), its holes filled (``fill``) and its parts of fewer than ``smallest`` pixels removed."""
    region = np.asarray(mask, dtype=bool).copy()
    if not region.any():
        return region
    radius = int(round(smooth))
    if radius >= 1:
        region = grow(shrink(region, radius), radius)  # (opened: thin spikes and specks gone)
        region = shrink(grow(region, radius), radius)  # (closed: narrow gaps and dents filled)
    if fill:
        region = fill_holes(region)
    if smallest > 1:
        region = remove_small(region, int(smallest))
    return region


def contacts_mask(lab: np.ndarray, reference: Sequence[float] | None = None, tolerance: float = 15.0,
                  margin: int = 2) -> np.ndarray:
    """The metal contacts of a picture (its colours in L*a*b*, rows × cols × 3): the pixels within ``tolerance`` (ΔE)
    of ``reference`` (the colour picked on them), else of the usual colour of the picture's gold-like pixels (bright
    and yellow); parts smaller than a thousandth of the picture left out (a speck of the same colour), the rest grown
    by ``margin`` pixels (their rims).  Without gold-like pixels (less than 0.2 % of the picture) and no reference:
    none."""
    lab = np.asarray(lab, dtype=np.float32)
    count = lab.shape[0] * lab.shape[1]
    if reference is None:
        lightness, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
        gold = (lightness > 50.0) & (b > 18.0) & (b > 1.5 * np.abs(a))
        if gold.sum() < 0.002 * count:
            return np.zeros(lab.shape[:2], dtype=bool)
        reference = np.median(lab[gold], axis=0)
        smallest = max(int(0.001 * count), 4)
    else:
        smallest = max(int(0.0002 * count), 4)
    ref = np.asarray(reference, dtype=np.float32).reshape(1, 1, 3)
    mask = np.sum((lab - ref) ** 2, axis=2) <= float(tolerance) ** 2
    mask = remove_small(mask, smallest)
    return grow(mask, int(margin)) if margin > 0 else mask


# ----------------------------------------------------------------------------------------------- automatic alignment
@dataclasses.dataclass
class Alignment:
    """The result of :func:`auto_align`: the placement found and its score — the normalized cross-correlation of the
    edges there (−1…1; above about 0.4 a good match, below 0.25 doubtful)."""

    placement: Placement
    score: float


def edge_strength(values: np.ndarray, sigma: float = 1.0) -> np.ndarray:
    """The edges of an image (rows × cols) or of colours (rows × cols × k): the size of the gradient smoothed by a
    Gaussian of ``sigma`` pixels (the channels' summed in quadrature), scaled so that its 99th percentile is 1 and
    clipped there; missing pixels 0."""
    from scipy import ndimage

    v = np.asarray(values, dtype=np.float32)
    if v.ndim == 2:
        v = v[..., None]
    total = np.zeros(v.shape[:2], dtype=np.float32)
    for k in range(v.shape[2]):
        layer = v[..., k]
        good = np.isfinite(layer)
        if not good.any():
            continue
        if not good.all():
            layer = np.where(good, layer, np.float32(np.median(layer[good])))
        gy = ndimage.gaussian_filter(layer, sigma, order=(1, 0))
        gx = ndimage.gaussian_filter(layer, sigma, order=(0, 1))
        total += gx * gx + gy * gy
    strength = np.sqrt(total)
    top = float(np.percentile(strength, 99.0)) if strength.size else 0.0
    return np.minimum(strength / top, 1.0) if top > 0 else strength


def _plane_removed(image: np.ndarray) -> np.ndarray:
    """An image with its best plane subtracted (a tilt would add to every gradient)."""
    z = np.asarray(image, dtype=float)
    good = np.isfinite(z)
    if good.sum() < 3:
        return z
    rows, cols = np.nonzero(good)
    design = np.column_stack([np.ones(len(rows)), rows, cols])
    coef, *_ = np.linalg.lstsq(design, z[good], rcond=None)
    all_rows, all_cols = np.indices(z.shape)
    return z - (coef[0] + coef[1] * all_rows + coef[2] * all_cols)


def _block_mean(values: np.ndarray, factor: int) -> np.ndarray:
    """``values`` (rows × cols [× k]) averaged over blocks of ``factor`` × ``factor`` pixels (a last partial block
    left out)."""
    if factor <= 1:
        return np.asarray(values, dtype=np.float32)
    rows, cols = values.shape[0] // factor, values.shape[1] // factor
    v = np.asarray(values[:rows * factor, :cols * factor], dtype=np.float32)
    return v.reshape(rows, factor, cols, factor, *v.shape[2:]).mean(axis=(1, 3))


def _block_any(mask: np.ndarray, factor: int) -> np.ndarray:
    """Blocks of ``factor`` × ``factor`` pixels with a pixel of ``mask``."""
    if factor <= 1:
        return np.asarray(mask, dtype=bool)
    rows, cols = mask.shape[0] // factor, mask.shape[1] // factor
    m = np.asarray(mask[:rows * factor, :cols * factor], dtype=bool)
    return m.reshape(rows, factor, cols, factor).any(axis=(1, 3))


class _Correlator:
    """Masked normalized cross-correlation of templates against one picture, at every position at once (six
    correlations by Fourier transforms, in single precision; the picture's three transforms computed once)."""

    def __init__(self, image: np.ndarray, mask: np.ndarray, largest: tuple[int, int]):
        from scipy import fft

        self._fft = fft
        self.workers = 1  # (threads of the transforms: the searches run several correlations at once)
        self.shape = image.shape
        self.size = (fft.next_fast_len(image.shape[0] + largest[0], real=True),
                     fft.next_fast_len(image.shape[1] + largest[1], real=True))
        image = np.asarray(image, dtype=np.float32)
        mask = np.asarray(mask, dtype=np.float32)
        f = image * mask
        self._parts = fft.rfft2(np.stack([mask, f, f * image]), self.size, workers=self.workers)

    def best(self, template: np.ndarray, tmask: np.ndarray, overlap: float = MIN_OVERLAP) -> tuple[float, float, float]:
        """(score, row, column) of the best match: the template's top-left pixel on that (fractional) pixel of the
        picture — negative when the template sticks out on the top or the left.  The score: the correlation times the
        square root of the share of the template compared (on the picture, outside the masked pixels); −inf: no
        position with at least ``overlap`` of it there."""
        return self.best_many([template], tmask, overlap)[0]

    def best_many(self, templates: Sequence[np.ndarray], tmask: np.ndarray,
                  overlap: float = MIN_OVERLAP) -> list[tuple[float, float, float]]:
        """:meth:`best` of several templates of one footprint (``tmask``): the correlations of the mask computed
        once."""
        fft = self._fft
        p_m, p_f, p_f2 = self._parts
        tmask = np.asarray(tmask, dtype=np.float32)
        m_hat = np.conj(fft.rfft2(tmask, self.size, workers=self.workers))
        n, sf, sff = fft.irfft2(np.stack([p_m * m_hat, p_f * m_hat, p_f2 * m_hat]), self.size, workers=self.workers)
        area = float(tmask.sum())
        good = n > max(overlap * area, 6.0) - 0.5
        if not good.any():
            return [(-math.inf, 0.0, 0.0)] * len(templates)
        n = np.where(good, n, np.float32(1.0))
        inverse = (1.0 / n).astype(np.float32)
        mean_f = (sf * inverse).astype(np.float32)
        var_f = sff - sf * mean_f
        good &= var_f > 1e-6 * n
        # (a frame partly off the picture, or on the contacts left out, is compared on less: its score weighs less —
        # else matching the half of a frame along the picture's edge would be easy)
        weight = np.where(good, np.sqrt(np.clip(n / area, 0.0, 1.0) / np.maximum(var_f, 1e-30)), 0.0).astype(np.float32)
        floor = (1e-6 * n).astype(np.float32)
        found = []
        for template in templates:
            t = np.asarray(template, dtype=np.float32) * tmask
            t_hat, t2_hat = np.conj(fft.rfft2(np.stack([t, t * template]).astype(np.float32), self.size,
                                              workers=self.workers))
            st, stt, sft = fft.irfft2(np.stack([p_m * t_hat, p_m * t2_hat, p_f * t_hat]), self.size,
                                      workers=self.workers)
            var_t = stt - st * st * inverse
            score = (sft - mean_f * st) * weight
            score /= np.sqrt(np.maximum(var_t, floor))
            score[var_t <= floor] = -np.inf
            score[~good] = -np.inf
            found.append(self._peak(score))
        return found

    def _peak(self, score: np.ndarray) -> tuple[float, float, float]:
        index = int(np.argmax(score))
        i, j = divmod(index, self.size[1])
        peak = float(score[i, j])
        if not math.isfinite(peak):
            return -math.inf, 0.0, 0.0

        def offset(before: float, after: float) -> float:  # (the top of a parabola through three scores)
            if not (math.isfinite(before) and math.isfinite(after)):
                return 0.0
            curve = before - 2 * peak + after
            return float(np.clip(0.5 * (before - after) / curve, -0.5, 0.5)) if curve < 0 else 0.0

        di = offset(float(score[(i - 1) % self.size[0], j]), float(score[(i + 1) % self.size[0], j]))
        dj = offset(float(score[i, (j - 1) % self.size[1]]), float(score[i, (j + 1) % self.size[1]]))
        row = i if i < self.shape[0] else i - self.size[0]
        col = j if j < self.shape[1] else j - self.size[1]
        return peak, row + di, col + dj


def _afm_for_edges(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """An AFM image made ready for its edges, and the pixels that were scanned: lines (or columns) that are exactly
    flat were not scanned (an interrupted scan) and are left out; the best plane of the rest subtracted; single scan
    lines that jumped removed by a median along Y, narrow bumps (particles, scratches) by a median; the heights clipped
    to their 1…99 % range — what is left are the large steps (flakes, terraces) that the picture shows too."""
    from scipy import ndimage

    z = np.asarray(image, dtype=float)
    valid = np.isfinite(z)
    if not valid.any():
        return np.zeros(z.shape, dtype=np.float32), valid
    span = float(np.nanmax(z) - np.nanmin(z)) or 1.0
    with np.errstate(invalid="ignore"):
        flat_rows = np.nanmax(z, axis=1) - np.nanmin(z, axis=1) <= 1e-9 * span
        flat_cols = np.nanmax(z, axis=0) - np.nanmin(z, axis=0) <= 1e-9 * span
    valid &= ~flat_rows[:, None] & ~flat_cols[None, :]
    if valid.sum() < 16:
        return np.zeros(z.shape, dtype=np.float32), np.zeros(z.shape, dtype=bool)
    z = _plane_removed(np.where(valid, z, np.nan))
    z = np.where(valid, z, np.median(z[valid])).astype(np.float32)
    z = ndimage.median_filter(z, size=(5, 1))
    z = ndimage.median_filter(z, size=5)
    low, high = np.percentile(z[valid], [1.0, 99.0])
    return np.clip(z, low, high), valid


def _afm_edges(z: np.ndarray, valid: np.ndarray, sigma: float) -> tuple[np.ndarray, np.ndarray]:
    """The edges of a prepared AFM image (:func:`_afm_for_edges`) smoothed by ``sigma`` pixels, and where they are
    known (the scanned pixels away from the unscanned ones).  The part of the Y derivative common to a whole scan line
    (an offset of the line, its levelling) and of the X derivative common to a whole column (the scanner's bow) are the
    scan's, not the sample's: taken away."""
    from scipy import ndimage

    sigma = max(0.7, float(sigma))
    gy = ndimage.gaussian_filter(z, sigma, order=(1, 0))
    gx = ndimage.gaussian_filter(z, sigma, order=(0, 1))
    known = ndimage.binary_erosion(valid, iterations=max(1, int(math.ceil(2 * sigma))), border_value=1) \
        if not valid.all() else valid
    if known.any():
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            common_y = np.nanmedian(np.where(known, gy, np.nan), axis=1)  # (offsets of the lines)
            common_x = np.nanmedian(np.where(known, gx, np.nan), axis=0)  # (the scanner's bow, the same each line)
        gy = gy - np.nan_to_num(common_y)[:, None]
        gx = gx - np.nan_to_num(common_x)[None, :]
    strength = np.hypot(gx, gy).astype(np.float32)
    strength[~known] = 0.0
    top = float(np.percentile(strength[known], 99.0)) if known.any() else 0.0
    return (np.minimum(strength / top, 1.0) if top > 0 else strength), known


def _template(parts: Sequence[tuple[np.ndarray, np.ndarray | None, Frame]], placement: Placement, factor: int
              ) -> tuple[np.ndarray, np.ndarray, tuple[float, float]]:
    """The edges of a group of AFM frames (``parts``: each frame's edges, where they are known — None: everywhere —
    and the frame) where ``placement`` puts them on the picture, on pixels of ``factor`` picture pixels: (values, mask
    of their known footprints, picture X, Y of the template's top-left corner).  Where frames overlap, the stronger
    edge."""
    from scipy import ndimage

    corners = np.vstack([frame_footprint(frame, placement) for _edges, _known, frame in parts])
    u0, v0 = float(corners[:, 0].min()), float(corners[:, 1].min())
    width = int(math.ceil((float(corners[:, 0].max()) - u0) / factor)) + 1
    height = int(math.ceil((float(corners[:, 1].max()) - v0) / factor)) + 1
    values = np.zeros((height, width), dtype=np.float32)
    mask = np.zeros((height, width), dtype=bool)
    rows_t, cols_t = np.arange(height, dtype=float)[:, None], np.arange(width, dtype=float)[None, :]
    for edges, known, frame in parts:
        # the template's pixel (i, j) → the frame's pixel (row, column): an affine map, from three points
        i, j = np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0])
        frame_rows, frame_cols = frame.pixels(*placement.to_scanner(u0 + (j + 0.5) * factor,
                                                                   v0 + (i + 0.5) * factor))
        matrix = np.array([[frame_rows[1] - frame_rows[0], frame_rows[2] - frame_rows[0]],
                           [frame_cols[1] - frame_cols[0], frame_cols[2] - frame_cols[0]]])
        offset = np.array([frame_rows[0], frame_cols[0]])
        r = matrix[0, 0] * rows_t + matrix[0, 1] * cols_t + offset[0]
        c = matrix[1, 0] * rows_t + matrix[1, 1] * cols_t + offset[1]
        inside = (r >= -0.5) & (r <= edges.shape[0] - 0.5) & (c >= -0.5) & (c <= edges.shape[1] - 0.5)
        found = ndimage.affine_transform(np.asarray(edges, dtype=np.float32), matrix, offset=offset,
                                         output_shape=(height, width), order=1, mode="nearest")
        if known is not None and not known.all():
            inside &= ndimage.affine_transform(known.astype(np.float32), matrix, offset=offset,
                                               output_shape=(height, width), order=1, mode="nearest") >= 0.5
        values = np.where(inside & (~mask | (found > values)), found, values).astype(np.float32)
        mask |= inside
    return values, mask.astype(np.float32), (u0, v0)


def _picture_edges(part: np.ndarray, part_exclude: np.ndarray | None, level: int) -> tuple[np.ndarray, np.ndarray]:
    """(edges, mask) of a part of the picture on pixels of ``level`` picture pixels: the metal contacts and their rims
    masked out."""
    small = _block_mean(part, level)
    edges = edge_strength(small, 1.0)
    mask = np.ones(edges.shape, dtype=np.float32)
    if part_exclude is not None and part_exclude.any():
        out = grow(_block_any(part_exclude, level)[:edges.shape[0], :edges.shape[1]], 2)
        mask[out] = 0.0
    return edges, mask


@dataclasses.dataclass
class FramesAlignment:
    """The result of :func:`align_frames`: the calibration (``scale``, metres per picture pixel) and the angle shared by
    every AFM frame, the placement of each group of frames, the score of each group — the normalized
    cross-correlation of the edges there (−1…1; above about 0.4 a good match, below 0.25 doubtful) — and their mean."""

    scale: float
    angle: float
    placements: list[Placement]
    scores: list[float]
    score: float


LEVELS = (1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 14, 16, 20, 24, 28, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 256)


def _level_below(value: float) -> int:
    """The largest of the pixel sizes of the searches (:data:`LEVELS`) not above ``value``."""
    return max([level for level in LEVELS if level <= value] or [1])


def _level_above(value: float) -> int:
    """The smallest of the pixel sizes of the searches not below ``value``."""
    return min([level for level in LEVELS if level >= value] or [LEVELS[-1]])


def _best_of_templates(correlator: _Correlator, templates: Sequence[tuple[np.ndarray, np.ndarray]]
                       ) -> list[tuple[float, float, float]]:
    """:meth:`_Correlator.best` of each (template, mask), those of one footprint together (the scans of one size)."""
    found: list = [None] * len(templates)
    buckets: dict = {}
    for k, (_template_values, tmask) in enumerate(templates):
        buckets.setdefault((tmask.shape, tmask.tobytes()), []).append(k)
    for indices in buckets.values():
        tmask = templates[indices[0]][1]
        for k, result in zip(indices, correlator.best_many([templates[k][0] for k in indices], tmask)):
            found[k] = result
    return found


def _angles(centre: float, angle_range: float, step: float) -> np.ndarray:
    if angle_range >= 180.0:
        count = max(1, int(round(360.0 / step)))
        return centre + np.arange(count) * (360.0 / count) - 180.0
    count = max(1, int(math.ceil(angle_range / step)))
    return centre + np.linspace(-angle_range, angle_range, 2 * count + 1)


def align_frames(picture: np.ndarray, groups: Sequence[Sequence[tuple[np.ndarray, Frame]]], angle: float = 0.0,
                 angle_range: float = 180.0, scale: float | None = None,
                 scale_bounds: tuple[float, float] | None = None, mirrored: bool = False,
                 exclude: np.ndarray | None = None,
                 progress: Callable[[float], bool] | None = None) -> list[FramesAlignment] | None:
    """The AFM frames found on the optical picture (its colours, rows × cols × 3 in L*a*b*, or a grey picture) by their
    edges, the best matches first.

    ``groups``: the frames, each group a list of (an AFM image, its frame) kept together by their scanner offsets (one
    scan, or scans of one stage position); every group has its own position on the picture, all share the angle and
    the calibration (scans of one session: the stage only moved).  ``scale`` (metres per picture pixel): the picture's
    calibration when known; else searched — within ``scale_bounds``, by default the calibrations that make the frames
    between :data:`FOOTPRINT_RANGE` of the picture's shorter side: the frames' true sizes then give the picture's
    calibration.  Angles within ``angle_range`` degrees of ``angle`` (180: a whole turn); ``mirrored``: the picture
    mirrored; ``exclude``: pixels of the picture left out (the metal contacts).

    A coarse search over the whole picture (each group about :data:`COARSE_DIAGONAL` pixels across), every
    calibration (steps of :data:`SCALE_STEP`) and angle, each group at its best place for each; then, around the
    best distinct matches, searches on pixels half as large each time over half the steps, down to the picture's pixels
    (or :data:`FINE_SIDE` pixels across the part searched).  ``progress(done 0…1)`` is called meanwhile; when it returns
    False the search stops (None).  ValueError: no frame, a frame too small or too large on the picture, or none that
    fits on it."""
    picture = np.asarray(picture, dtype=np.float32)
    rows, cols = picture.shape[:2]
    short = min(rows, cols)
    groups = [[(np.asarray(image, dtype=float), frame) for image, frame in group] for group in groups if len(group)]
    if not groups:
        raise ValueError("No AFM image to align")
    prepared = [[(*_afm_for_edges(image), frame) for image, frame in group] for group in groups]
    references = [(group[0][2].x, group[0][2].y) for group in prepared]

    def diagonal(group) -> float:  # (of the group on the scanner, metres)
        corners = np.vstack([frame.corners() for _image, _valid, frame in group])
        return math.hypot(*(corners.max(axis=0) - corners.min(axis=0)))

    diagonals = [diagonal(group) for group in prepared]
    sides = [max(abs(frame.width), abs(frame.height)) for group in prepared for _image, _valid, frame in group]
    if scale is not None:
        smallest = min(diagonals) / scale
        if smallest < 8:
            raise ValueError("The AFM frames are only a few pixels on the picture: check the picture's calibration")
        if smallest > 4 * math.hypot(rows, cols):
            raise ValueError("The AFM frames are much larger than the picture: check the picture's calibration")
        scales, ratio_step = [float(scale)], 1.0
    else:
        low, high = scale_bounds or (max(sides) / (FOOTPRINT_RANGE[1] * short),
                                     min(sides) / (FOOTPRINT_RANGE[0] * short))
        low, high = min(low, high), max(low, high)
        if scale_bounds:  # (steps from the middle: bounds around a calibration found before try it exactly)
            middle = math.sqrt(low * high)
            half = int(math.ceil(math.log(high / middle) / math.log(SCALE_STEP) - 1e-9)) if high > low else 0
            scales = [middle * SCALE_STEP ** k for k in range(-half, half + 1)]
            ratio_step = SCALE_STEP
        else:
            count = max(1, int(math.ceil(math.log(high / low) / math.log(SCALE_STEP)))) if high > low else 0
            scales = list(low * (high / low) ** (np.arange(count + 1) / max(count, 1))) if count else [low]
            ratio_step = (high / low) ** (1.0 / count) if count else SCALE_STEP
    excluded = np.asarray(exclude, dtype=bool) if exclude is not None and np.shape(exclude) == (rows, cols) else None

    # the coarse search: each calibration on pixels that make the smallest group about COARSE_DIAGONAL across
    by_level: dict[int, list[float]] = {}
    for s in scales:
        # pixels that make the smallest group at most COARSE_DIAGONAL across and the picture at most COARSE_SIDE
        # across —
        # larger ones for a small footprint, as long as the group keeps 16 of them
        smallest = min(diagonals) / s
        level = max(_level_above(smallest / COARSE_DIAGONAL), _level_above(max(rows, cols) / COARSE_SIDE))
        level = min(level, _level_below(smallest / 20.0))
        level = max(1, min(level, _level_below(short / 24.0)))
        by_level.setdefault(level, []).append(s)
    plan = []
    for level, level_scales in by_level.items():
        for s in level_scales:
            radius = 0.5 * max(diagonals) / (s * level)
            step = float(np.clip(math.degrees(2.0 / max(radius, 1e-9)), 2.0, 8.0))
            plan.append((level, s, step, _angles(angle, angle_range, step)))
    refine_steps = 15 * (3 if scale is None else 1) * len(prepared)
    total = (sum(len(a) for *_rest, a in plan) * min(len(prepared), LEADS) + PER_SCALE * len(plan) * len(prepared)
             + (COARSE_PICKS * 3 + FINE_PICKS * 3) * refine_steps)
    done = [0]
    edges_cache: dict[tuple[int, int, int], tuple[np.ndarray, np.ndarray]] = {}

    def edges_of(g: int, k: int, sigma: float) -> tuple[np.ndarray, np.ndarray]:
        step = int(round(math.log(max(sigma, 0.7)) / math.log(1.1)))  # (smoothings 10 % apart)
        found = edges_cache.get((g, k, step))
        if found is None:
            image, valid, _frame = prepared[g][k]
            found = edges_cache[(g, k, step)] = _afm_edges(image, valid, 1.1 ** step)
        return found

    def parts(g: int, s: float, level: int):
        return [(*edges_of(g, k, level * s / frame.pixel), frame)
                for k, (_image, _valid, frame) in enumerate(prepared[g])]

    def tick() -> bool:
        done[0] += 1
        return progress is None or bool(progress(min(done[0] / max(total, 1), 0.99)))

    def trial(g: int, s: float, a: float) -> Placement:
        return Placement(scale=float(s), angle=float(a), x=0.0, y=0.0, x0=references[g][0], y0=references[g][1],
                         mirrored=mirrored)

    # the coarse search with the scans of the most structure (the others are placed when the matches are checked)
    def structure(g: int) -> float:
        total = 0.0
        for k, (_image, valid, _frame) in enumerate(prepared[g]):
            edges, known = edges_of(g, k, 2.0)
            total += float(edges[known].mean()) * float(known.mean()) if known.any() else 0.0
        return total

    leads = sorted(range(len(prepared)), key=structure, reverse=True)[:LEADS]
    for g in range(len(prepared)):  # (the smoothings of the coarse search made first: the threads only read them)
        for _level, s, _step, _angles_list in plan:
            parts(g, s, _level)
    coarse: list[tuple[float, float, float, list, list[float], int, float]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=THREADS) as pool:  # (the angles in parallel)
        for level in sorted(by_level):
            level_picture, level_mask = _picture_edges(picture, excluded, level)
            if min(level_picture.shape) < 8:
                continue
            level_plan = [p for p in plan if p[0] == level]
            largest = max(int(math.ceil(max(diagonals) / (s * level))) + 3 for _l, s, _st, _a in level_plan)
            correlator = _Correlator(level_picture, level_mask, (largest, largest))
            for _level, s, step, angle_list in level_plan:
                group_parts = {g: parts(g, s, level) for g in leads}

                def at_angle(a: float, s=s, group_parts=group_parts, level=level, correlator=correlator):
                    tests = {g: trial(g, s, a) for g in leads}
                    templates = {g: _template(group_parts[g], tests[g], level) for g in leads}
                    results = _best_of_templates(correlator, [(templates[g][0], templates[g][1]) for g in leads])
                    placements: list = [None] * len(prepared)
                    scores = []
                    for g, (score, row, col) in zip(leads, results):
                        u0, v0 = templates[g][2]
                        scores.append(score)
                        placements[g] = dataclasses.replace(tests[g], x=col * level - u0, y=row * level - v0)
                    return float(a), placements, scores

                for a, placements, scores in pool.map(at_angle, angle_list):
                    for _g in leads:
                        if not tick():
                            return None
                    if all(math.isfinite(v) for v in scores):
                        coarse.append((float(np.mean(scores)), s, a, placements, scores, level, step))
    if not coarse:
        raise ValueError("The AFM frames do not fit on the picture")
    coarse.sort(key=lambda c: c[0], reverse=True)

    def distinct(one, other) -> bool:
        turned = abs(normal_angle(one[2] - other[2])) > 1.6 * max(one[6], other[6])
        scaled = abs(math.log(one[1] / other[1])) > 0.6 * math.log(max(ratio_step, 1.0001))
        moved = any(p is not None and q is not None and math.hypot(p.x - q.x, p.y - q.y) > 0.15 * d / p.scale
                    for p, q, d in zip(one[3], other[3], diagonals))
        return turned or scaled or moved

    # the best few of each calibration (a small footprint matches somewhere by chance with a high score: the coarse
    # scores of different sizes are not compared)
    by_scale: dict[float, list] = {}
    for candidate in coarse:
        kept = by_scale.setdefault(candidate[1], [])
        if len(kept) < PER_SCALE and all(distinct(candidate, other) for other in kept):
            kept.append(candidate)
    shortlist = [candidate for kept in by_scale.values() for candidate in kept]

    def on_picture(g: int, placement: Placement) -> float:
        """The share of group ``g``'s footprint that ``placement`` puts on the picture."""
        inside = []
        for _image, _valid, frame in prepared[g]:
            grid = (np.arange(24) + 0.5) / 24
            frame_rows, frame_cols = np.meshgrid(grid * frame.rows - 0.5, grid * frame.cols - 0.5, indexing="ij")
            x, y = placement.to_picture(*frame.scanner(frame_rows, frame_cols))
            inside.append(((x >= 0) & (x <= cols) & (y >= 0) & (y <= rows)).ravel())
        return float(np.concatenate(inside).mean())

    def refine(candidate, smallest_template: float, angle_offsets, scale_offsets=(-0.5, 0.0, 0.5),
               steps: int = 1000, jump: bool = False) -> tuple | None:
        """``candidate`` searched again on smaller and smaller pixels around it (at most ``steps`` times), while each
        group keeps at most ``smallest_template`` of them across (and the part searched at most FINE_SIDE): (joint,
        scale, angle, placements, scores, level, angle step, scale step); None: stopped."""
        joint, s, a, placements, scores, level, step, r_step = candidate
        while level > 1 and steps > 0:
            steps -= 1
            # (each group as much on the picture as now: the edges of the part searched are not the picture's)
            overlaps = [max(MIN_OVERLAP, on_picture(g, p) - 0.08) for g, p in enumerate(placements)]
            crops = []
            for g, placement in enumerate(placements):
                corners = np.vstack([frame_footprint(frame, placement) for _image, _valid, frame in prepared[g]])
                margin = 3 * level + 0.03 * diagonals[g] / placement.scale
                c0 = max(0, int(corners[:, 0].min() - margin))
                c1 = min(cols, int(math.ceil(corners[:, 0].max() + margin)))
                r0 = max(0, int(corners[:, 1].min() - margin))
                r1 = min(rows, int(math.ceil(corners[:, 1].max() + margin)))
                crops.append((r0, r1, c0, c1))
            biggest = max(max(r1 - r0, c1 - c0) for r0, r1, c0, c1 in crops)
            finer = max(1 if jump else _level_below(level / 2.0), int(math.ceil(biggest / FINE_SIDE)),
                        _level_above(max(diagonals) / s / smallest_template))
            if finer >= level or any(r1 - r0 < 8 or c1 - c0 < 8 for r0, r1, c0, c1 in crops):
                break
            q_values = [1.0] if scale is not None else [r_step ** q for q in scale_offsets]
            candidates = [(s * q, a + d * step) for q in q_values for d in angle_offsets]
            correlators = []
            for g, (r0, r1, c0, c1) in enumerate(crops):
                part_picture, part_mask = _picture_edges(picture[r0:r1, c0:c1],
                                                         excluded[r0:r1, c0:c1] if excluded is not None else None,
                                                         finer)
                largest = max(int(math.ceil(diagonals[g] / (cs * finer))) + 3 for cs, _ca in candidates)
                correlators.append(_Correlator(part_picture, part_mask, (largest, largest))
                                   if min(part_picture.shape) >= 4 else None)
            best = None
            for cs, ca in candidates:
                new_placements, new_scores = [], []
                for g, (r0, r1, c0, c1) in enumerate(crops):
                    test = trial(g, cs, ca)
                    if correlators[g] is None:
                        new_scores.append(-math.inf)
                        new_placements.append(test)
                        continue
                    template, tmask, (u0, v0) = _template(parts(g, cs, finer), test, finer)
                    score, row, col = correlators[g].best(template, tmask, overlaps[g])
                    new_scores.append(score)
                    new_placements.append(dataclasses.replace(test, x=c0 + col * finer - u0, y=r0 + row * finer - v0))
                    if not tick():
                        return None
                if all(math.isfinite(v) for v in new_scores):
                    value = float(np.mean(new_scores))
                    if best is None or value > best[0]:
                        best = (value, cs, ca, new_placements, new_scores)
            if best is None:  # (no place left for it: not a match)
                return -math.inf, s, a, placements, scores, level, step, r_step
            joint, s, a, placements, scores = best
            level, step, r_step = finer, step / 2.0, math.sqrt(r_step)
        return joint, s, a, placements, scores, level, step, r_step

    # the shortlist checked once on pixels that make every group about CHECK_DIAGONAL across (scores of one size:
    # compared), the best of it refined on medium pixels, and the best two of those down to fine ones
    whole: dict[int, tuple] = {}

    def place_whole(g: int, s: float, a: float, level: int) -> Placement:
        """Group ``g`` placed anywhere on the picture (pixels of ``level``) at calibration ``s`` and angle ``a``."""
        need = int(math.ceil(max(diagonals) / (s * level))) + 3
        found = whole.get(level)
        if found is None or found[1] < need:
            level_picture, level_mask = _picture_edges(picture, excluded, level)
            found = whole[level] = (_Correlator(level_picture, level_mask, (2 * need, 2 * need)), 2 * need)
        test = trial(g, s, a)
        template, tmask, (u0, v0) = _template(parts(g, s, level), test, level)
        _score, row, col = found[0].best(template, tmask)
        return dataclasses.replace(test, x=col * level - u0, y=row * level - v0)

    verified = []
    for joint, s, a, placements, scores, level, step in shortlist:
        if any(p is None for p in placements):  # (the scans left out of the coarse search: placed now, as coarsely)
            placements = [p if p is not None else place_whole(g, s, a, level) for g, p in enumerate(placements)]
        result = refine((joint, s, a, placements, scores, level, step, ratio_step), CHECK_DIAGONAL, (0.0,), (0.0,), 1,
                        jump=True)
        if result is None:
            return None
        if math.isfinite(result[0]):  # (it goes on from the pixels of the check)
            verified.append((result[0], s, a, result[3], result[4], result[5], step))
    verified.sort(key=lambda c: c[0], reverse=True)
    picks = verified[:COARSE_PICKS] or shortlist[:COARSE_PICKS]
    refined = []
    for joint, s, a, placements, scores, level, step in picks:
        # (its first step tries a whole step of the coarse calibrations either way: the calibration is the coarsest
        # of the coarse search)
        result = refine((joint, s, a, placements, scores, level, step, ratio_step), MEDIUM_DIAGONAL,
                        (-0.5, -0.25, 0.0, 0.25, 0.5), (-1.0, -0.5, 0.0, 0.5, 1.0))
        if result is None:
            return None
        refined.append(result)
    refined = sorted((r for r in refined if math.isfinite(r[0])), key=lambda r: r[0], reverse=True)
    if not refined:
        raise ValueError("The AFM frames do not fit on the picture")
    fine = []
    for candidate in refined[:FINE_PICKS]:
        result = refine(candidate, 1e9, (-0.5, 0.0, 0.5))
        if result is None:
            return None
        if math.isfinite(result[0]):
            fine.append(result)
    # (scores on smaller pixels are lower: the matches refined further are compared among themselves, first)
    fine.sort(key=lambda r: r[0], reverse=True)
    finals = fine + refined[FINE_PICKS:]
    found: list[FramesAlignment] = []
    for joint, s, a, placements, scores, *_rest in finals:
        result = FramesAlignment(scale=float(s), angle=normal_angle(a),
                                 placements=[dataclasses.replace(p, angle=normal_angle(p.angle)) for p in placements],
                                 scores=[float(v) for v in scores], score=float(joint))
        if all(abs(normal_angle(result.angle - other.angle)) > 1.0 or abs(math.log(result.scale / other.scale)) > 0.02
               or any(math.hypot(p.x - q.x, p.y - q.y) > 3 for p, q in zip(result.placements, other.placements))
               for other in found):
            found.append(result)
    if progress is not None:
        progress(1.0)
    return found


def auto_align(picture: np.ndarray, image: np.ndarray, frame: Frame, start: Placement, angle_range: float = 180.0,
               fixed_scale: bool = True, exclude: np.ndarray | None = None,
               progress: Callable[[float], bool] | None = None) -> list[Alignment] | None:
    """One AFM image (``image``, of ``frame``) found on the picture (:func:`align_frames`): angles within
    ``angle_range`` degrees of ``start``'s, its calibration kept (``fixed_scale``) or searched; mirrored as ``start``
    is.  The placements found, the best first, referred to ``start``'s scanner point (None: stopped)."""
    found = align_frames(picture, [[(image, frame)]], angle=start.angle, angle_range=angle_range,
                         scale=start.scale if fixed_scale else None, mirrored=start.mirrored, exclude=exclude,
                         progress=progress)
    if found is None:
        return None
    return [Alignment(a.placements[0].referred_to(start.x0, start.y0), a.scores[0]) for a in found]


def fit_shared(pairs: dict, starts: dict, fixed_scale: bool = False) -> tuple[dict, float]:
    """Point pairs of several frames placed together: ``pairs`` {key: (scanner points n × 2, picture points n × 2)},
    ``starts`` {key: its placement} (every frame, mirrored alike).  The frames share one calibration and angle — the
    least squares of every pair, each frame its own position (a frame with one pair: only placed) —, ``fixed_scale``:
    the calibration of the starts kept.  Returns {key: placement} for every frame of ``starts`` (those without pairs
    turned and scaled about their own reference point) and the root-mean-square distance (picture pixels) between the
    picture points and where the placements put the scanner points.  ValueError without pairs."""
    used = {key: (np.asarray(a, dtype=float).reshape(-1, 2), np.asarray(b, dtype=float).reshape(-1, 2))
            for key, (a, b) in pairs.items() if key in starts and len(a) and len(a) == len(b)}
    if not used:
        raise ValueError("No point pairs")
    first = starts[next(iter(used))]
    sign = -1.0 if first.mirrored else 1.0
    centred_a, centred_b, sums = [], [], {}
    for key, (a, b) in used.items():
        start = starts[key]
        za = sign * (a[:, 0] - start.x0) + 1j * (a[:, 1] - start.y0)
        zb = b[:, 0] - 1j * b[:, 1]
        sums[key] = (za, zb)
        centred_a.append(za - za.mean())
        centred_b.append(zb - zb.mean())
    ca, cb = np.concatenate(centred_a), np.concatenate(centred_b)
    w = first._w()
    spread = float(np.sum(np.abs(ca) ** 2))
    if spread > 0:
        fitted = complex(np.sum(np.conj(ca) * cb) / spread)
        if abs(fitted) > 0:
            w = fitted / abs(fitted) * abs(w) if fixed_scale else fitted
    scale, angle = 1.0 / abs(w), normal_angle(math.degrees(math.atan2(w.imag, w.real)))
    placements, residuals = {}, []
    for key, start in starts.items():
        if key in sums:
            za, zb = sums[key]
            t = complex(zb.mean() - w * za.mean())
            placements[key] = dataclasses.replace(start, scale=scale, angle=angle, x=t.real, y=-t.imag)
            residuals.append(zb - (w * za + t))
        else:
            placements[key] = dataclasses.replace(start, scale=scale, angle=angle)
    residual = np.concatenate(residuals)
    return placements, float(np.sqrt(np.mean(np.abs(residual) ** 2)))


# --------------------------------------------------------------------------------------------------------- outlines
def polygon_area(points: np.ndarray) -> float:
    """The area enclosed by a closed polygon (n × 2; its last point not repeated), positive counter-clockwise in X, Y
    with Y up."""
    p = np.asarray(points, dtype=float)
    if len(p) < 3:
        return 0.0
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def simplify_polygon(points: np.ndarray, tolerance: float) -> np.ndarray:
    """A closed polygon (n × 2; its last point not repeated) without the points that change it by less than
    ``tolerance`` (Douglas–Peucker, from its first point and the point farthest from it)."""
    p = np.asarray(points, dtype=float)
    n = len(p)
    if tolerance <= 0 or n <= 4:
        return p.copy()
    far = int(np.argmax(np.sum((p - p[0]) ** 2, axis=1)))
    if far == 0:
        return p[:1].copy()
    keep = np.zeros(n, dtype=bool)
    keep[0] = keep[far] = True
    ring = np.vstack([p, p[:1]])  # (index n is the first point again)
    pending = [(0, far), (far, n)]
    while pending:
        a, b = pending.pop()
        if b - a < 2:
            continue
        start, end = ring[a], ring[b]
        between = ring[a + 1:b]
        d = end - start
        length = math.hypot(d[0], d[1])
        if length > 0:
            distance = np.abs(d[0] * (between[:, 1] - start[1]) - d[1] * (between[:, 0] - start[0])) / length
        else:
            distance = np.hypot(between[:, 0] - start[0], between[:, 1] - start[1])
        k = int(np.argmax(distance))
        if distance[k] > tolerance:
            middle = a + 1 + k
            keep[middle % n] = True
            pending += [(a, middle), (middle, b)]
    return p[keep]


def frame_footprint(frame: Frame, placement: Placement) -> np.ndarray:
    """The corners of an AFM frame on the picture (4 × 2, picture X, Y)."""
    corners = frame.corners()
    return np.column_stack(placement.to_picture(corners[:, 0], corners[:, 1]))


def material_outlines(shape: tuple[int, int], optical: np.ndarray | None = None,
                      afm: Sequence[tuple[np.ndarray, Frame, Placement]] = (), smooth: float = 1.0,
                      simplify: float = 0.7, smallest: float = 20.0, max_cells: int = 3_000_000) -> list[np.ndarray]:
    """The outlines of a material on the picture (``shape``: its rows, columns): closed polygons (n × 2, picture X, Y in
    pixels; the last point not repeated).

    Inside the footprint of the AFM frames of ``afm`` — (its region in the frame's pixels, the frame, its placement):
    the frames where the material was picked — the material is where their regions say; elsewhere where the picture's
    region ``optical`` (its pixels; None: nowhere) says.  Both are put together on a grid finer than the picture's
    pixels (as fine as the AFM images, at most 8 × 8 cells a pixel and ``max_cells`` cells), smoothed by ``smooth``
    picture pixels, outlined at half-way (marching squares) and simplified by ``simplify`` pixels; parts enclosing less
    than ``smallest`` square pixels left out."""
    from scipy import ndimage

    rows, cols = int(shape[0]), int(shape[1])
    boxes = []
    if optical is not None and np.shape(optical) == (rows, cols) and np.any(optical):
        found_rows = np.nonzero(np.any(optical, axis=1))[0]
        found_cols = np.nonzero(np.any(optical, axis=0))[0]
        boxes.append((found_rows[0], found_rows[-1] + 1, found_cols[0], found_cols[-1] + 1))
    else:
        optical = None
    regions = []
    for mask, frame, placement in afm:
        corners = frame_footprint(frame, placement)
        regions.append((np.asarray(mask, dtype=bool), frame, placement, corners))
        if np.any(mask):
            boxes.append((math.floor(corners[:, 1].min()), math.ceil(corners[:, 1].max()),
                          math.floor(corners[:, 0].min()), math.ceil(corners[:, 0].max())))
    if not boxes:
        return []
    r0, r1 = max(0, min(b[0] for b in boxes) - 2), min(rows, max(b[1] for b in boxes) + 2)
    c0, c1 = max(0, min(b[2] for b in boxes) - 2), min(cols, max(b[3] for b in boxes) + 2)
    if r1 <= r0 or c1 <= c0:
        return []
    k = 1
    for mask, frame, placement, _corners in regions:
        if mask.any() and frame.pixel > 0:
            k = max(k, min(8, int(round(placement.scale / frame.pixel))))
    while k > 1 and (r1 - r0) * (c1 - c0) * k * k > max_cells:
        k -= 1
    height, width = (r1 - r0) * k, (c1 - c0) * k
    if optical is not None:
        value = np.repeat(np.repeat(optical[r0:r1, c0:c1].astype(np.float32), k, axis=0), k, axis=1)
    else:
        value = np.zeros((height, width), dtype=np.float32)
    decided = np.zeros((height, width), dtype=bool)  # (cells under the footprint of a frame where it was picked)
    for mask, frame, placement, corners in regions:
        # (only the cells of the grid under the frame's footprint)
        i0 = max(0, int(math.floor((corners[:, 1].min() - r0) * k)) - 1)
        i1 = min(height, int(math.ceil((corners[:, 1].max() - r0) * k)) + 1)
        j0 = max(0, int(math.floor((corners[:, 0].min() - c0) * k)) - 1)
        j1 = min(width, int(math.ceil((corners[:, 0].max() - c0) * k)) + 1)
        if i1 <= i0 or j1 <= j0:
            continue
        x, y = np.meshgrid(c0 + (np.arange(j0, j1) + 0.5) / k, r0 + (np.arange(i0, i1) + 0.5) / k)
        frame_rows, frame_cols = frame.pixels(*placement.to_scanner(x, y))
        inside = ((frame_rows >= -0.5) & (frame_rows <= frame.rows - 0.5)
                  & (frame_cols >= -0.5) & (frame_cols <= frame.cols - 0.5))
        if not inside.any():
            continue
        found = np.nan_to_num(bilinear(mask.astype(float), frame_rows[inside], frame_cols[inside]))
        # the frames where the material was picked decide under their footprints (any of them that finds it there)
        block, held = value[i0:i1, j0:j1], decided[i0:i1, j0:j1]
        earlier = np.where(held[inside], block[inside], 0.0)
        block[inside] = np.maximum(earlier, found).astype(np.float32)
        held[inside] = True
    if smooth > 0:
        value = ndimage.gaussian_filter(value, float(smooth) * k)
    padded = np.pad(value, 1)  # (closed lines along the edges of the part)
    polygons = []
    for line in contour_lines(padded, 0.5):
        if len(line) < 4:
            continue
        if np.allclose(line[0], line[-1]):
            line = line[:-1]
        points = np.column_stack([c0 + (line[:, 1] - 0.5) / k, r0 + (line[:, 0] - 0.5) / k])
        if abs(polygon_area(points)) < smallest:
            continue
        points = simplify_polygon(points, simplify)
        if len(points) >= 3:
            polygons.append(points)
    return polygons
