# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""2D Fourier transform of images (the 2D FFT filter window): windows, the quantities shown,
k axes, filters (areas of the transform kept or removed), power spectral density, peak search.

Conventions (the GUI relies on them):

* The image is given with its first row on top (as everywhere in the program); internally its rows run
  **from the bottom**, so that the transform's row frequency is +y (ky up, as kx to the right).
* The transform is centred (k = 0 at index ``n // 2`` of each transformed axis) and its axis values are
  in "base" units: k = 1 / wavelength in 1 / (the unit of the pixel size given), positions along an
  axis that is not transformed in the pixel size's unit.  The k convention (2π / wavelength...) only
  scales the k axes for display (:data:`K_CONVENTIONS`).
* The mean of the image is subtracted before the transform (k = 0 would outshine everything else) and
  added back by :func:`inverse`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

# Windows: the areas of a filter (the 2D FFT window: the box dragged on the transform, the frequencies in it
# kept or removed with this weight; :func:`region_weights`), or windows over an image (:func:`window_array`).
# key -> (name in the list, explanation of the area).
# Every window but Rectangle is an ellipse (in the box dragged, 2D-FFT), its weight falling from its centre to its
# edge alike in every direction (1D-FFT: a band, the weight along k).
FFT_WINDOWS: dict[str, tuple[str, str]] = {
    "rectangle": ("Rectangle", "The box dragged, every frequency in it fully"),
    "ellipse": ("Ellipse", "The ellipse inscribed in the box dragged, every frequency in it fully"),
    "blackman": ("Blackman", "The ellipse in the box with a Blackman weight: 1 in its centre, 0 at its edge, a soft "
                             "filter"),
    "blackman_harris": ("Blackman-Harris", "The ellipse with a Blackman-Harris weight: the narrowest, softest"),
    "hann1": ("Hann 1", "The ellipse with a Hann weight (cos²): 1 in its centre, 0 at its edge"),
    "hann2": ("Hann 2", "The ellipse with the Hann weight squared: narrower"),
    "hann3": ("Hann 3", "The ellipse with the Hann weight cubed: the narrowest Hann"),
    "hamming": ("Hamming", "The ellipse with a Hamming weight: 1 in its centre, 0.08 at its edge"),
}
HARD_WINDOWS = ("rectangle", "ellipse")  # areas without a weight: every frequency in them fully
# A window centred on a point of the image, multiplying it before the transform (user's wish): the Fourier transform
# of a part of the image — a domain, a defect's surroundings — the weight 1 at the point falling to 0 at its radius
# alike in every direction (Disc: 1 inside, 0 outside).  key -> (name in the list, explanation).
POINT_WINDOWS: dict[str, tuple[str, str]] = {
    "none": ("None (the whole image)", "The image as it is"),
    "ellipse": ("Disc", "The image inside the circle only, every point fully"),
    **{k: (v[0], f"{v[0]} weight: 1 at the point, 0 at the radius") for k, v in FFT_WINDOWS.items()
       if k not in HARD_WINDOWS},
}
# What is shown of the transform: key -> (name in the list, explanation).
FFT_DISPLAYS: dict[str, tuple[str, str]] = {
    "modulus": ("Modulus", "|F|: a wave of amplitude a gives two spots of height a/2"),
    "power": ("Power Spectrum", "|F|²: the square of the modulus"),
    "real": ("Real Part", "Real part of F"),
    "imaginary": ("Imaginary Part", "Imaginary part of F"),
    "modulus_power": ("Modulus (Power)", "Power spectral density: |F|² per unit area of k (value² × length²)"),
    "rms": ("RMS", "Each point's share of the RMS of the image: the root of the sum of their squares is "
                   "the RMS roughness"),
    "phase": ("Phase", "Phase of F (radians, −π … π)"),
}
# Kinds of transform: key -> (name in the list, transformed axes (0: along Y, 1: along X), padded).
FFT_TYPES: dict[str, tuple[str, tuple[int, ...], bool]] = {
    "2d": ("2D-FFT", (0, 1), True),
    "rows": ("1D-FFT (rows)", (1,), True),
    "columns": ("1D-FFT (columns)", (0,), True),
    "rows_nopad": ("1D-No Pad FT (rows)", (1,), False),
    "columns_nopad": ("1D-No Pad FT (columns)", (0,), False),
}
# k conventions: key -> (name in the list, factor: k = factor / wavelength).
K_CONVENTIONS: dict[str, tuple[str, float]] = {
    "inverse": ("k= 1/wavelength", 1.0),
    "2pi": ("k= 2Pi/wavelength", 2 * math.pi),
    "pi": ("k= Pi/wavelength", math.pi),
}
# How the values are spread over the colours: key -> name in the list.
FFT_NORMALIZATIONS: dict[str, str] = {"linear": "Linear", "log": "Logarithmic", "sqrt": "Square root"}
LOG_RANGE = 1e-4  # Logarithmic: values below this share of the largest one are shown as the lowest colour


def next_power_of_two(n: int) -> int:
    return 1 << max(0, int(n) - 1).bit_length()


def window_function(kind: str, s: np.ndarray) -> np.ndarray:
    """The window ``kind`` at fractions ``s`` (0 … 1) of its width (Rectangle, Ellipse: 1)."""
    s = np.asarray(s, dtype=float)
    if kind in HARD_WINDOWS:
        return np.ones_like(s)
    t = 2 * np.pi * s
    if kind == "blackman":
        return 0.42 - 0.5 * np.cos(t) + 0.08 * np.cos(2 * t)
    if kind == "blackman_harris":
        return 0.35875 - 0.48829 * np.cos(t) + 0.14128 * np.cos(2 * t) - 0.01168 * np.cos(3 * t)
    if kind == "hamming":
        return 0.54 - 0.46 * np.cos(t)
    if kind in ("hann1", "hann2", "hann3"):
        return (0.5 - 0.5 * np.cos(t)) ** int(kind[-1])
    raise ValueError(f"Unknown window {kind!r}")


def _window_1d(kind: str, n: int) -> np.ndarray:
    if n < 2:
        return np.ones(n)
    return np.clip(window_function(kind, np.arange(n) / (n - 1)), 0.0, 1.0)


def window_array(shape: tuple[int, int], kind: str, axes: tuple[int, ...] = (0, 1)) -> np.ndarray:
    """The window over an image of ``shape``: the product of 1D windows along the transformed ``axes``
    (Ellipse: 1 inside the ellipse inscribed in the image, 0 outside; 2D only)."""
    rows, cols = shape
    if kind == "ellipse" and len(axes) == 2:
        y = (np.arange(rows) + 0.5) / rows * 2 - 1
        x = (np.arange(cols) + 0.5) / cols * 2 - 1
        return (x[None, :] ** 2 + y[:, None] ** 2 <= 1.0).astype(float)
    window = np.ones(shape)
    if 0 in axes:
        window = window * _window_1d(kind, rows)[:, None]
    if 1 in axes:
        window = window * _window_1d(kind, cols)[None, :]
    return window


def point_window(shape: tuple[int, int], step: tuple[float, float], centre: tuple[float, float], radius: float,
                 kind: str) -> np.ndarray:
    """The window of :data:`POINT_WINDOWS` ``kind`` over an image of ``shape`` (first row on top), pixel size ``step``
    (along Y, along X), centred on ``centre`` = (x from the image's left edge, y from its **bottom** edge, in the
    units of ``step``): at a distance r from it the weight :func:`window_function` (s = ½ − ½·r / ``radius``) — 1 at
    the centre, its edge value at the radius —, 0 beyond (Disc: 1 inside)."""
    rows, cols = shape
    dy, dx = step
    x = (np.arange(cols) + 0.5) * dx - centre[0]
    y = (rows - np.arange(rows) - 0.5) * dy - centre[1]
    r = np.hypot(x[None, :], y[:, None]) / max(float(radius), 1e-300)
    inside = r <= 1.0
    if kind == "ellipse":
        return inside.astype(float)
    weights = np.clip(window_function(kind, 0.5 - 0.5 * np.minimum(r, 1.0)), 0.0, 1.0)
    return np.where(inside, weights, 0.0)


@dataclass
class Transform:
    """The centred Fourier transform of an image (see the module's conventions)."""

    coefficients: np.ndarray        # complex, rows from the bottom, k = 0 at index n // 2
    shape: tuple[int, int]          # of the image
    step: tuple[float, float]       # pixel size (along Y, along X)
    fft_type: str
    window: str
    mean: float                     # subtracted before the transform
    window_sum: float               # sum of the window over one transformed line / the image
    window_power: float             # mean of the window²
    missing: np.ndarray             # the image's pixels without data (rows from the top)

    @property
    def axes(self) -> tuple[int, ...]:
        return FFT_TYPES[self.fft_type][1]

    @property
    def samples(self) -> int:
        """Number of image pixels along the transformed axes (one line, or the whole image)."""
        return int(np.prod([self.shape[a] for a in self.axes]))

    def axis_values(self, axis: int) -> np.ndarray:
        """Values at the pixel centres along ``axis`` (0: rows from the bottom, 1: columns): k = 1/wavelength
        for a transformed axis, else the position from the edge of the image."""
        n = self.coefficients.shape[axis]
        if axis in self.axes:
            return (np.arange(n) - n // 2) / (n * self.step[axis])
        return (np.arange(n) + 0.5) * self.step[axis]

    def mirror(self, point: tuple[float, float]) -> tuple[float, float]:
        """The point (along X, along Y) where the transform of a real image has the conjugate value."""
        u, v = point
        return (-u if 1 in self.axes else u, -v if 0 in self.axes else v)

    def amplitudes(self) -> np.ndarray:
        """F divided by the window's sum: a wave of amplitude a gives spots of a/2 (as :data:`FFT_DISPLAYS`)."""
        return self.coefficients / (self.window_sum or 1.0)

    def display(self, kind: str) -> np.ndarray:
        """The quantity ``kind`` of :data:`FFT_DISPLAYS`, real, on the transform's grid (real arrays divided:
        not a complex copy of millions of coefficients)."""
        scale = self.window_sum or 1.0
        if kind == "modulus":
            return np.abs(self.coefficients) / scale
        if kind == "power":
            values = np.abs(self.coefficients) / scale
            return np.multiply(values, values, out=values)
        if kind == "real":
            return self.coefficients.real / scale
        if kind == "imaginary":
            return self.coefficients.imag / scale
        if kind == "phase":
            return np.angle(self.coefficients)
        if kind == "rms":
            return np.abs(self.coefficients) / (self.samples * math.sqrt(self.window_power or 1.0))
        if kind == "modulus_power":
            return self.density()
        raise ValueError(f"Unknown FFT display {kind!r}")

    def density(self) -> np.ndarray:
        """Power spectral density |F|² × (pixel size) / (number of pixels × mean of the window²), per unit
        of k (1/wavelength) along each transformed axis."""
        cell = float(np.prod([self.step[a] for a in self.axes]))
        return np.abs(self.coefficients) ** 2 * cell / (self.samples * (self.window_power or 1.0))


def forward(z: np.ndarray, step: tuple[float, float] = (1.0, 1.0), window: str = "rectangle",
            fft_type: str = "2d", weights: np.ndarray | None = None) -> Transform:
    """The transform of image ``z`` (first row on top; pixel size ``step`` = (along Y, along X)); ``weights`` (of the
    image's shape, first row on top: :func:`point_window`) multiply it too — the mean subtracted then the mean they
    weigh, the amplitudes divided by their sum (a wave inside them: its spots of a/2 still)."""
    if fft_type not in FFT_TYPES:
        raise ValueError(f"Unknown FFT type {fft_type!r}")
    _, axes, padded = FFT_TYPES[fft_type]
    image = np.asarray(z, dtype=float)
    if image.ndim != 2 or min(image.shape) < 2:
        raise ValueError("The Fourier transform needs an image of at least 2 × 2 pixels")
    missing = ~np.isfinite(image)
    up = image[::-1]
    finite = np.isfinite(up)
    mean = float(up[finite].mean()) if finite.any() else 0.0
    window_weights = window_array(image.shape, window, axes)
    if weights is not None:
        extra = np.asarray(weights, dtype=float)[::-1]
        if extra.shape != image.shape:
            raise ValueError("The weights must have the image's shape")
        total = float(extra[finite].sum())
        if total > 0:
            mean = float((extra * np.where(finite, up, 0.0)).sum() / total)
        window_weights = window_weights * extra
    weights = window_weights
    data = np.where(finite, up - mean, 0.0) * weights
    sizes = [next_power_of_two(image.shape[a]) if padded else image.shape[a] for a in axes]
    from scipy import fft  # here: keeps start-up quick (its threads: ~3× faster than numpy's on large images)

    even = [a for a, n in zip(axes, sizes) if n % 2 == 0]
    data = _alternate(data, even)  # k = 0 in the middle along these axes (fftshift, without copying the transform)
    coefficients = fft.fftn(data, s=sizes, axes=axes, workers=-1)
    odd = [a for a in axes if a not in even]
    if odd:
        coefficients = fft.fftshift(coefficients, axes=odd)
    other = int(np.prod([image.shape[a] for a in (0, 1) if a not in axes]))
    return Transform(coefficients=coefficients, shape=image.shape, step=(float(step[0]), float(step[1])),
                     fft_type=fft_type, window=window, mean=mean, window_sum=float(weights.sum()) / other,
                     window_power=float(np.mean(weights ** 2)), missing=missing)


def inverse(transform: Transform, coefficients: np.ndarray | None = None) -> np.ndarray:
    """The image (first row on top) of ``coefficients`` (default: the transform's own), cut to the image's
    size, with the mean added back and the pixels without data left without data.  Meant for transforms
    made with the Rectangle window (a window would stay in the image)."""
    from scipy import fft  # here: keeps start-up quick

    values = transform.coefficients if coefficients is None else coefficients
    axes = transform.axes
    even = [a for a in axes if values.shape[a] % 2 == 0]
    odd = [a for a in axes if a not in even]
    if odd:
        values = fft.ifftshift(values, axes=odd)
    rows, cols = transform.shape
    data = _alternate(fft.ifftn(values, axes=axes, workers=-1)[:rows, :cols].real, even)  # (ifftshift: a sign)
    image = (data + transform.mean)[::-1]
    return np.where(transform.missing, np.nan, image)


def _alternate(data: np.ndarray, axes: list[int]) -> np.ndarray:
    """``data`` × (−1)ⁿ along each of ``axes`` (n: the index from 0).  For an even number of points, the sign on an
    image moves the k = 0 of its transform to the middle (fftshift; on a transform's inverse: ifftshift) — the
    same values, without copying the transform (millions of points)."""
    if not axes:
        return data
    data = np.array(data, dtype=float)
    for axis in axes:
        signs = 1.0 - 2.0 * (np.arange(data.shape[axis]) % 2)
        data *= signs[:, None] if axis == 0 else signs[None, :]
    return data


def normalized(values: np.ndarray, kind: str) -> np.ndarray:
    """Values for the colours: as they are ("linear"), or their logarithm / square root (sign kept)."""
    if kind == "linear":
        return values
    if kind in ("sqrt", "log") and values.size and not np.any(values < 0):  # (modulus, power...: no sign to keep)
        if kind == "sqrt":
            return np.sqrt(values)
        floor = float(np.max(values)) * LOG_RANGE or 1.0
        shown = values / floor
        shown += 1.0
        return np.log10(shown, out=shown)
    magnitude = np.abs(values)
    sign = np.sign(values)
    if kind == "sqrt":
        return sign * np.sqrt(magnitude)
    if kind == "log":
        largest = float(np.max(magnitude)) if magnitude.size else 0.0
        floor = largest * LOG_RANGE or 1.0
        return sign * np.log10(1.0 + magnitude / floor)
    raise ValueError(f"Unknown normalization {kind!r}")


# --------------------------------------------------------------------------- filters
def mirrored_region(transform: Transform, region: dict) -> dict:
    """The mirror image of a region (the conjugate points, filtered with it)."""
    shown = dict(region)
    if region["shape"] == "circle":
        shown["centre"] = transform.mirror(region["centre"])
    else:
        u0, v0, u1, v1 = region["corners"]
        (u0, v0), (u1, v1) = transform.mirror((u0, v0)), transform.mirror((u1, v1))
        shown["corners"] = (u0, v0, u1, v1)
    return shown


def _fraction(values: np.ndarray, low: float, high: float) -> np.ndarray:
    """Where ``values`` are between ``low`` and ``high`` (0 … 1; the middle when they are equal)."""
    return (values - low) / (high - low) if high > low else np.full(values.shape, 0.5)


def _region_weight(transform: Transform, region: dict, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    if region["shape"] == "circle":
        (cu, cv), radius = region["centre"], float(region["radius"])
        return ((u - cu) ** 2 + (v - cv) ** 2 <= radius ** 2).astype(float)
    u0, v0, u1, v1 = region["corners"]
    (low_u, high_u), (low_v, high_v) = sorted((u0, u1)), sorted((v0, v1))
    window = region.get("window", "rectangle")
    if region["shape"] == "ellipse":
        a, b = (high_u - low_u) / 2, (high_v - low_v) / 2
        if a <= 0 or b <= 0:
            return np.zeros(np.broadcast_shapes(u.shape, v.shape))
        radius = np.sqrt(((u - (low_u + high_u) / 2) / a) ** 2 + ((v - (low_v + high_v) / 2) / b) ** 2)  # 1: its edge
        inside = (radius <= 1.0).astype(float)
        if window in HARD_WINDOWS:
            return inside
        # the window along every radius: its middle (1) at the centre, its end at the edge
        return inside * np.clip(window_function(window, 0.5 * (1.0 - np.minimum(radius, 1.0))), 0.0, 1.0)
    weight = ((u >= low_u) & (u <= high_u) & (v >= low_v) & (v <= high_v)).astype(float)
    if window not in HARD_WINDOWS:  # a weight falling to the edges of the box, along the k axes only
        if 1 in transform.axes:
            weight = weight * np.clip(window_function(window, _fraction(u, low_u, high_u)), 0.0, 1.0)
        if 0 in transform.axes:
            weight = weight * np.clip(window_function(window, _fraction(v, low_v, high_v)), 0.0, 1.0)
    return weight


def region_weights(transform: Transform, regions: list[dict]) -> np.ndarray:
    """How much of each point of the transform the ``regions`` and their mirror images (the conjugate points:
    the filtered image stays real) take, 0 … 1 (overlapping areas: the largest).  A region, in the transform's
    axis values (u along X): ``{"shape": "rect", "corners": (u0, v0, u1, v1), "window": "rectangle"}`` — a box,
    fully (Rectangle) or with the weight of a window along the k axes (1D-FFT bands) —,
    ``{"shape": "ellipse", "corners": ..., "window": "hann1"}`` — the ellipse inscribed in the box, fully
    (Ellipse) or with the weight of the window from its centre to its edge alike in every direction
    (:data:`FFT_WINDOWS`) — or ``{"shape": "circle", "centre": (u, v), "radius": r}``.  Each area is weighed
    over the points of its box only (a few of the millions of a large transform)."""
    weights = np.zeros(transform.coefficients.shape)
    for region in regions:
        for area in (region, mirrored_region(transform, region)):
            rows, cols, weight = region_points(transform, area)
            if weight.size:
                part = weights[rows, cols]
                np.maximum(part, weight, out=part)
    return weights


def region_points(transform: Transform, region: dict) -> tuple[slice, slice, np.ndarray]:
    """The points of the transform one region covers (not its mirror image): the rows and columns of its box and the
    weight of each point of the box (0 … 1; an empty array when the box holds no point)."""
    u, v = transform.axis_values(1), transform.axis_values(0)  # (increasing)
    if region["shape"] == "circle":
        (cu, cv), radius = region["centre"], abs(float(region["radius"]))
        (low_u, high_u), (low_v, high_v) = (cu - radius, cu + radius), (cv - radius, cv + radius)
    else:
        u0, v0, u1, v1 = region["corners"]
        (low_u, high_u), (low_v, high_v) = sorted((u0, u1)), sorted((v0, v1))
    cols = slice(int(np.searchsorted(u, low_u, "left")), int(np.searchsorted(u, high_u, "right")))
    rows = slice(int(np.searchsorted(v, low_v, "left")), int(np.searchsorted(v, high_v, "right")))
    if cols.stop > cols.start and rows.stop > rows.start:
        return rows, cols, _region_weight(transform, region, u[None, cols], v[rows, None])
    return rows, cols, np.zeros((0, 0))


def filtered_coefficients(transform: Transform, filters: list[tuple[str, list[dict]]]) -> np.ndarray:
    """The transform's coefficients after ``filters``, in order: ("pass", regions) keeps only the points in
    the regions (times their weight), ("cut", regions) removes them (keeps 1 − their weight)."""
    values = transform.coefficients.copy()
    for mode, regions in filters:
        weights = region_weights(transform, regions)
        values *= weights if mode == "pass" else 1.0 - weights
    return values


def filter_text(filters: list[tuple[str, list[dict]]]) -> str:
    """The filters for the processing bar, e.g. "2D FFT filter: pass 2 areas (Ellipse) → cut 1 area"."""
    parts = []
    for mode, regions in filters:
        windows = dict.fromkeys(FFT_WINDOWS[r["window"]][0] for r in regions if r.get("window") in FFT_WINDOWS)
        parts.append(f"{mode} {len(regions)} area{'s' if len(regions) != 1 else ''}"
                     + (f" ({', '.join(windows)})" if windows else ""))
    return "2D FFT filter: " + " → ".join(parts) if parts else ""


# ------------------------------------------------------------------- measuring
def peak_near(values: np.ndarray, row: float, col: float, size: int | tuple[int, int]) -> tuple[float, float]:
    """The highest point of ``values`` in a square of ``size`` pixels — or a box of (rows, columns) — around
    (row, col), refined to a fraction of a pixel by a parabola through it and its neighbours along each axis."""
    rows, cols = values.shape
    size_r, size_c = size if isinstance(size, tuple) else (size, size)
    half_r, half_c = max(1, int(size_r) // 2), max(1, int(size_c) // 2)
    r0, r1 = max(0, int(round(row)) - half_r), min(rows, int(round(row)) + half_r + 1)
    c0, c1 = max(0, int(round(col)) - half_c), min(cols, int(round(col)) + half_c + 1)
    if r1 <= r0 or c1 <= c0:
        return row, col
    block = values[r0:r1, c0:c1]
    if not np.isfinite(block).any():
        return row, col
    r, c = np.unravel_index(int(np.nanargmax(block)), block.shape)
    r, c = r + r0, c + c0

    def vertex(a: float, b: float, d: float) -> float:
        curvature = a - 2 * b + d
        offset = 0.5 * (a - d) / curvature if curvature < 0 else 0.0
        return offset if math.isfinite(offset) else 0.0

    dr = vertex(values[r - 1, c], values[r, c], values[r + 1, c]) if 0 < r < rows - 1 else 0.0
    dc = vertex(values[r, c - 1], values[r, c], values[r, c + 1]) if 0 < c < cols - 1 else 0.0
    return float(r + dr), float(c + dc)


def radial_density(transform: Transform) -> tuple[np.ndarray, np.ndarray]:
    """The power spectral density against |k| (k = 1/wavelength): 2D-FFT: averaged over rings of |k| one pixel
    wide, out to the corners of the transform (e.g. 362 rings for 512 × 512 points; beyond the
    largest circle inside the transform the rings are only partly there, in its corners); 1D types: averaged
    over the lines and folded onto k ≥ 0 (one-sided: the two signs added)."""
    density = transform.density()
    if len(transform.axes) == 1:
        axis = transform.axes[0]
        line = density.mean(axis=1 - axis)
        k = transform.axis_values(axis)
        centre = len(k) // 2
        positive = k[centre:]
        values = line[centre:].copy()
        mirror = line[:centre][::-1]
        values[1:1 + len(mirror)] += mirror[:len(values) - 1]
        return positive, values
    kx, ky = transform.axis_values(1), transform.axis_values(0)
    radius = np.hypot(kx[None, :], ky[:, None])
    width = min(abs(kx[1] - kx[0]), abs(ky[1] - ky[0]))
    bins = np.floor(radius / width + 0.5).astype(int).ravel()
    count = int(bins.max()) + 1
    totals = np.bincount(bins, weights=density.ravel(), minlength=count)
    numbers = np.bincount(bins, minlength=count)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.arange(count) * width, np.where(numbers > 0, totals / np.maximum(numbers, 1), np.nan)
