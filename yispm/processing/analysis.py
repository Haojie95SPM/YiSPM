# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Analysis of images (no GUI code): correlation, roughness, flooding (holes, hills), extremes of a region.

Images are 2D arrays, first row on top, pixels without data NaN; ``pixel`` = (size along Y, size along X).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


# --------------------------------------------------------------------- correlation
def correlation(a: np.ndarray, b: np.ndarray | None = None, duplicate: bool = True, periodic: bool = False,
                normalize: bool = False) -> np.ndarray:
    """Correlation: the autocorrelation of ``a`` (``b`` None) or its cross-correlation with ``b``,
    C(Δx, Δy) = Σ (a − ā)(x, y) · (b − b̄)(x + Δx, y + Δy), computed with Fourier transforms; centred
    (Δ = 0 at index ``n // 2`` of each side).

    A non-square image is first made square — ``periodic``: by repeating it, else with zeros; ``duplicate``:
    then twice as large with zeros (every shift seen once, no wrap-around), else the shifts wrap around the
    image (periodic correlation).  ``normalize``: divided by √(Σ(a − ā)² · Σ(b − b̄)²) (the autocorrelation is 1
    at Δ = 0).  Missing pixels count as the average."""

    def prepared(z: np.ndarray) -> np.ndarray:
        z = np.asarray(z, dtype=float)
        finite = np.isfinite(z)
        mean = float(z[finite].mean()) if finite.any() else 0.0
        return np.where(finite, z - mean, 0.0)

    a = prepared(a)
    b = a if b is None else prepared(b)
    if a.shape != b.shape:
        raise ValueError("Images of the same number of pixels are needed")
    rows, cols = a.shape
    side = max(rows, cols)

    def squared(z: np.ndarray) -> np.ndarray:
        if rows == cols:
            return z
        if periodic:
            return np.pad(z, ((0, side - rows), (0, side - cols)), mode="wrap")
        return np.pad(z, ((0, side - rows), (0, side - cols)))

    from scipy import fft  # here: keeps start-up quick (transforms of real images, on several threads)

    a2, b2 = squared(a), squared(b)
    size = 2 * side if duplicate else side
    fa = fft.rfft2(a2, s=(size, size), workers=-1)
    fb = fa if b is a else fft.rfft2(b2, s=(size, size), workers=-1)
    # row k: a shift of k − size // 2 rows downwards, so the first row is the largest shift upwards (on top, as
    # in the image); column k: k − size // 2 columns to the right
    values = np.fft.fftshift(fft.irfft2(np.conj(fa) * fb, s=(size, size), workers=-1))
    if normalize:
        scale = math.sqrt(float(np.sum(a2 ** 2)) * float(np.sum(b2 ** 2)))
        values = values / scale if scale > 0 else values
    return values


# ----------------------------------------------------------------------- roughness
@dataclass
class IntensityHistogram:
    """:func:`intensity_histogram`: the counts (rows: B's values, ascending; columns: A's values, ascending), the
    centres of the bins of A and B, and how the two images' values go together."""
    counts: np.ndarray
    a_centres: np.ndarray
    b_centres: np.ndarray
    used: int          # pixels counted (both with a value, within the ranges)
    total: int         # pixels of the images
    r: float           # Pearson correlation coefficient of the pixels counted
    slope: float       # least-squares line B = slope · A + intercept
    intercept: float


def intensity_histogram(a: np.ndarray, b: np.ndarray, bins: int = 100, sigma: float | None = 3.0
                        ) -> IntensityHistogram:
    """The 2-D histogram of the values of two images of one shape, pixel by pixel (user's wish: does a bright place
    of one map go with a bright, or a dark, place of the other?): ``bins`` × ``bins`` cells from the lowest to the
    highest value counted; ``sigma``: only the pixels whose two values are within ± sigma standard deviations of their
    images' means (spikes left out; None: all).  With the correlation coefficient r and the least-squares line."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("The two images must have the same number of pixels")
    bins = int(bins)
    if bins < 2:
        raise ValueError("The histogram needs at least 2 bins")
    keep = np.isfinite(a) & np.isfinite(b)
    if sigma is not None and keep.any():
        within = keep.copy()
        for z in (a, b):
            values = z[keep]
            mean, spread = values.mean(), values.std()
            if spread > 0:
                with np.errstate(invalid="ignore"):
                    within &= np.abs(z - mean) <= float(sigma) * spread
        keep = within
    va, vb = a[keep], b[keep]
    if va.size < 2:
        raise ValueError("Too few pixels with a value in both images")
    ranges = []
    for v in (vb, va):
        lo, hi = float(v.min()), float(v.max())
        ranges.append((lo, hi) if hi > lo else (lo - 0.5, lo + 0.5))
    counts, b_edges, a_edges = np.histogram2d(vb, va, bins=bins, range=ranges)
    if va.std() > 0 and vb.std() > 0:
        r = float(np.corrcoef(va, vb)[0, 1])
        slope, intercept = (float(c) for c in np.polyfit(va, vb, 1))
    else:
        r, slope, intercept = math.nan, math.nan, math.nan
    return IntensityHistogram(counts=counts, a_centres=(a_edges[:-1] + a_edges[1:]) / 2,
                              b_centres=(b_edges[:-1] + b_edges[1:]) / 2, used=int(va.size), total=int(a.size), r=r,
                              slope=slope, intercept=intercept)


@dataclass
class Roughness:
    """Roughness Analysis: statistics of the heights (within the limits) and their histogram."""

    rms: float                  # √ mean (z − z̄)²
    minimum: float
    maximum: float
    peak_to_peak: float
    average_roughness: float    # mean |z − z̄|  (Ra)
    average_height: float       # z̄
    skewness: float             # mean (z − z̄)³ / rms³
    kurtosis: float             # mean (z − z̄)⁴ / rms⁴ (3 for a normal distribution)
    count: int                  # heights counted
    edges: np.ndarray           # histogram: bin edges
    counts: np.ndarray          # number of heights in each bin
    ironed_area: float = math.nan     # the surface's own area (heights and lengths in one unit), else NaN
    projected_area: float = math.nan  # the frame's area


def surface_area(z: np.ndarray, pixel: tuple[float, float]) -> float:
    """"Ironed surface": the area of the surface itself, from two triangles between each four neighbouring
    pixel centres (cells with a missing pixel left out), for the whole frame (the cells' area scaled from the
    pixel centres' extent to the frame's)."""
    z = np.asarray(z, dtype=float)
    rows, cols = z.shape
    if rows < 2 or cols < 2:
        return math.nan
    dy, dx = pixel
    p00, p01, p10, p11 = z[:-1, :-1], z[:-1, 1:], z[1:, :-1], z[1:, 1:]

    def triangle(dzx: np.ndarray, dzy: np.ndarray) -> np.ndarray:
        # half the cross product of (dx, 0, dzx) and (0, dy, dzy)
        return 0.5 * np.sqrt((dzx * dy) ** 2 + (dzy * dx) ** 2 + (dx * dy) ** 2)

    areas = triangle(p01 - p00, p10 - p00) + triangle(p11 - p10, p11 - p01)
    finite = np.isfinite(areas)
    if not finite.any():
        return math.nan
    cells = float(areas[finite].sum()) * areas.size / finite.sum()
    return cells * (rows * cols) / ((rows - 1) * (cols - 1))


def roughness(z: np.ndarray, pixel: tuple[float, float] = (1.0, 1.0), bins: int = 100,
              limits: tuple[float, float] | None = None, heights_are_lengths: bool = True) -> Roughness:
    """The statistics of the heights of ``z`` (``limits``: only those between them, Customize) and their
    histogram in ``bins`` intervals over the limits (default: from the lowest to the highest height)."""
    values = np.asarray(z, dtype=float).ravel()
    values = values[np.isfinite(values)]
    if limits is not None:
        low, high = sorted(float(v) for v in limits)
        values = values[(values >= low) & (values <= high)]
    if not values.size:
        raise ValueError("No height within the limits")
    low, high = (sorted(float(v) for v in limits) if limits is not None
                 else (float(values.min()), float(values.max())))
    mean = float(values.mean())
    deviation = values - mean
    rms = float(np.sqrt(np.mean(deviation ** 2)))
    counts, edges = np.histogram(values, bins=max(1, int(bins)), range=(low, high if high > low else low + 1.0))
    rows, cols = np.shape(z)
    return Roughness(rms=rms, minimum=float(values.min()), maximum=float(values.max()),
                     peak_to_peak=float(values.max() - values.min()),
                     average_roughness=float(np.mean(np.abs(deviation))), average_height=mean,
                     skewness=float(np.mean(deviation ** 3) / rms ** 3) if rms > 0 else math.nan,
                     kurtosis=float(np.mean(deviation ** 4) / rms ** 4) if rms > 0 else math.nan,
                     count=int(values.size), edges=edges, counts=counts,
                     ironed_area=surface_area(z, pixel) if heights_are_lengths else math.nan,
                     projected_area=rows * cols * pixel[0] * pixel[1])


# ------------------------------------------------------------------------ regions
def label_regions(mask: np.ndarray) -> tuple[np.ndarray, int]:
    """The connected regions of ``mask`` (neighbours along X and Y): labels 1…n (0 outside), and n — numbered in
    the order of their first pixel, row by row."""
    from scipy import ndimage  # here: keeps start-up quick

    labels, count = ndimage.label(np.asarray(mask, dtype=bool))  # (its default structure: the X and Y neighbours)
    return labels.astype(np.int64, copy=False), int(count)


def fill_enclosed(mask: np.ndarray) -> np.ndarray:
    """``mask`` with the parts of the rest it encloses (not touching the image's edge) added: "Include hills in
    holes"."""
    outside, count = label_regions(~np.asarray(mask, dtype=bool))
    if not count:
        return np.asarray(mask, dtype=bool).copy()
    border = np.unique(np.concatenate([outside[0], outside[-1], outside[:, 0], outside[:, -1]]))
    enclosed = ~np.isin(outside, border) & (outside > 0)
    return np.asarray(mask, dtype=bool) | enclosed


# ------------------------------------------------------------------------- flooding
FLOOD_MODES = {"holes": "Find Holes", "hills": "Find Hills", "intervals": "Find Intervals"}


@dataclass
class Flooding:
    """The regions found by :func:`flood` and their numbers (areas in pixel size², heights in the image's unit)."""

    labels: np.ndarray             # 0 outside, 1…n
    area: np.ndarray               # of each region
    perimeter: np.ndarray          # length of its edge
    volume: np.ndarray             # Σ depth × pixel area
    max_height: np.ndarray         # deepest point (holes), highest (hills), above the minimum height (intervals)
    average_height: np.ndarray     # volume / area
    centre_x: np.ndarray           # centres (axis units)
    centre_y: np.ndarray
    image_area: float
    level: float
    mode: str = "holes"
    extra: dict = field(default_factory=dict)

    @property
    def count(self) -> int:
        return len(self.area)

    def nearest_distance(self) -> float:
        """Mean distance from each region's centre to the nearest other one (first neighbours distance)."""
        if self.count < 2:
            return math.nan
        dx = self.centre_x[:, None] - self.centre_x[None, :]
        dy = self.centre_y[:, None] - self.centre_y[None, :]
        distance = np.hypot(dx, dy)
        np.fill_diagonal(distance, np.inf)
        return float(distance.min(axis=1).mean())

    def bearing_ratio(self) -> float:
        """The share of the image the regions cover."""
        return float(self.area.sum() / self.image_area) if self.image_area > 0 else math.nan

    def fractal_dimension(self) -> tuple[float, int]:
        """Perimeter–area fractal dimension D (perimeter ∝ area^(D/2)): the slope of log perimeter against log
        area of the regions of more than 2 pixels, × 2; and the number of regions used."""
        pixel_area = self.extra.get("pixel_area", 0.0)
        keep = (self.area > 2 * pixel_area) & (self.perimeter > 0)
        if keep.sum() < 2 or np.ptp(np.log(self.area[keep])) == 0:
            return math.nan, int(keep.sum())
        slope = np.polyfit(np.log10(self.area[keep]), np.log10(self.perimeter[keep]), 1)[0]
        return float(2 * slope), int(keep.sum())


def flood(z: np.ndarray, pixel: tuple[float, float] = (1.0, 1.0), level: float | None = None, mode: str = "holes",
          low: float | None = None, min_area: float = 0.0, ignore_borders: bool = False,
          fill_hills: bool = False, frame: tuple[float, float] | None = None) -> Flooding:
    """Flooding: the image flooded up to ``level`` — "holes": the regions below it; "hills": above it;
    "intervals": between ``low`` and ``level``.  Regions smaller than ``min_area`` are left out, and with
    ``ignore_borders`` those touching the image's edge; ``fill_hills`` ("Include hills in holes"): what a region
    encloses belongs to it.  ``frame``: X and Y of the image's left and bottom edges (for the centres)."""
    if mode not in FLOOD_MODES:
        raise ValueError(f"Unknown flooding mode {mode!r}")
    z = np.asarray(z, dtype=float)
    rows, cols = z.shape
    finite = np.isfinite(z)
    if level is None:
        level = float(np.nanmean([np.nanmin(z), np.nanmax(z)]))
    if mode == "holes":
        mask, depth = finite & (z < level), level - z
    elif mode == "hills":
        mask, depth = finite & (z > level), z - level
    else:
        low = float(np.nanmin(z)) if low is None else float(low)
        mask, depth = finite & (z >= low) & (z <= level), z - low
    if fill_hills and mode != "intervals":
        mask = fill_enclosed(mask)
    depth = np.where(mask & finite, np.maximum(depth, 0.0), 0.0)
    labels, count = label_regions(mask)
    dy, dx = pixel
    pixel_area = dx * dy
    n = count + 1
    pixels = np.bincount(labels.ravel(), minlength=n).astype(float)
    volume = np.bincount(labels.ravel(), weights=depth.ravel(), minlength=n) * pixel_area
    max_height = np.zeros(n)
    np.maximum.at(max_height, labels.ravel(), depth.ravel())
    x0, y0 = frame if frame is not None else (0.0, 0.0)
    r_idx, c_idx = np.indices((rows, cols))
    xs = x0 + (c_idx + 0.5) * dx
    ys = y0 + (rows - r_idx - 0.5) * dy
    with np.errstate(invalid="ignore", divide="ignore"):
        centre_x = np.bincount(labels.ravel(), weights=xs.ravel(), minlength=n) / pixels
        centre_y = np.bincount(labels.ravel(), weights=ys.ravel(), minlength=n) / pixels
    perimeter = np.zeros(n)
    padded = np.pad(labels, 1)
    for axis, length in ((1, dy), (0, dx)):  # edges between neighbours along X (length dy) and along Y (dx)
        first = padded[:, :-1] if axis == 1 else padded[:-1, :]
        second = padded[:, 1:] if axis == 1 else padded[1:, :]
        differ = first != second
        perimeter += np.bincount(first[differ], minlength=n) * length
        perimeter += np.bincount(second[differ], minlength=n) * length
    keep = np.ones(n, dtype=bool)
    keep[0] = False
    keep &= pixels * pixel_area >= min_area
    if ignore_borders and count:
        border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
        keep[border] = False
    keep[0] = False
    new_index = np.zeros(n, dtype=np.int64)
    new_index[keep] = np.arange(1, keep.sum() + 1)
    area = pixels[keep] * pixel_area
    with np.errstate(invalid="ignore", divide="ignore"):
        average = np.where(area > 0, volume[keep] / np.where(area > 0, area, 1.0), 0.0)
    return Flooding(labels=new_index[labels], area=area, perimeter=perimeter[keep], volume=volume[keep],
                    max_height=max_height[keep], average_height=average, centre_x=centre_x[keep],
                    centre_y=centre_y[keep], image_area=rows * cols * pixel_area, level=float(level), mode=mode,
                    extra={"pixel_area": pixel_area, "low": low})


def region_perimeters(labels: np.ndarray) -> np.ndarray:
    """The pixels of each region next to a pixel of another region or of the outside (for View perimeters)."""
    labels = np.asarray(labels)
    padded = np.pad(labels, 1)
    centre = padded[1:-1, 1:-1]
    edge = np.zeros(labels.shape, dtype=bool)
    for shifted in (padded[:-2, 1:-1], padded[2:, 1:-1], padded[1:-1, :-2], padded[1:-1, 2:]):
        edge |= shifted != centre
    return edge & (labels > 0)


# ------------------------------------------------------------------------ extremes
def extremes(z: np.ndarray, region: list[int] | None = None) -> tuple[tuple[float, int, int], tuple[float, int, int]]:
    """Find Maximum and Minimum: ((highest value, row, col), (lowest value, row, col)) within ``region`` =
    [row0, row1, col0, col1] (ends excluded; default: the whole image); missing pixels left out."""
    z = np.asarray(z, dtype=float)
    row0, row1, col0, col1 = region if region is not None else (0, z.shape[0], 0, z.shape[1])
    part = z[row0:row1, col0:col1]
    if not np.isfinite(part).any():
        raise ValueError("No value in this area")
    high = np.unravel_index(int(np.nanargmax(part)), part.shape)
    low = np.unravel_index(int(np.nanargmin(part)), part.shape)
    return ((float(part[high]), int(high[0] + row0), int(high[1] + col0)),
            (float(part[low]), int(low[0] + row0), int(low[1] + col0)))
