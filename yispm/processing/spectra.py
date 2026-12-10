# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Helpers for spectra, grid and line spectroscopies (plain numpy, no Qt).

:func:`split_sweep_directions` is applied by ``load_file`` to every dataset:
a sweep that goes back and forth (e.g. a .vert 1 V -> -1 V -> 1 V) becomes a
monotonic sweep axis with forward and backward channels.
"""

from __future__ import annotations

import dataclasses
import math
import warnings

import numpy as np

from ..core.compat import trapezoid
from ..core.data import Axis, GridData, SPMData, SpectrumData
from ..core.units import format_quantity


def sweep_ramps(values: np.ndarray, min_points: int = 3) -> list[slice]:
    """Monotonic ramps of a swept signal (bias, Z...), in measurement order.

    Points where the signal stays constant (settling before or after the sweep)
    belong to no ramp; a turning point belongs to both ramps around it.  For a
    sweep 2.5 V (20 points) -> -1 V -> 2.5 V (20 points) this returns
    the slices of the two ramps.
    """
    v = np.asarray(values, dtype=float)
    finite = v[np.isfinite(v)]
    if finite.size < 2:
        return []
    tolerance = 1e-9 * max(float(np.ptp(finite)), 1e-300)
    step = np.diff(v)
    sign = np.where(step > tolerance, 1, np.where(step < -tolerance, -1, 0))
    ramps, k = [], 0
    while k < len(sign):
        if sign[k] == 0:
            k += 1
            continue
        end = k
        while end + 1 < len(sign) and sign[end + 1] == sign[k]:
            end += 1
        if end - k + 2 >= min_points:
            ramps.append(slice(k, end + 2))  # points k .. end+1
        k = end + 1
    return ramps


def forward_backward(values: np.ndarray, min_points: int = 3) -> tuple[slice, slice | None] | None:
    """(forward ramp, backward ramp or None) of a swept signal; None if it is never swept.

    The forward ramp is the first one; the backward ramp is the next ramp
    going the other way.  Further repetitions are ignored.
    """
    ramps = sweep_ramps(values, min_points)
    if not ramps:
        return None
    v = np.asarray(values, dtype=float)
    forward = ramps[0]
    rising = v[forward.stop - 1] > v[forward.start]
    backward = next((r for r in ramps[1:] if (v[r.stop - 1] > v[r.start]) != rising), None)
    return forward, backward


def resample(x_from: np.ndarray, y_from: np.ndarray, x_to: np.ndarray) -> np.ndarray:
    """Linear interpolation of y(x) at ``x_to``; NaN outside the range of ``x_from``.

    ``y_from`` may hold many spectra: shape (..., len(x_from)), all sampled at
    ``x_from`` (in any monotonic order).  Points that coincide are copied exactly.
    """
    x_from = np.asarray(x_from, dtype=float)
    y_from = np.asarray(y_from, dtype=float)
    x_to = np.asarray(x_to, dtype=float)
    order = np.argsort(x_from, kind="stable")
    xs, ys = x_from[order], y_from[..., order]
    if xs.size == 1:  # a single point: only an exact match has a value
        out = np.full(ys.shape[:-1] + x_to.shape, np.nan)
        out[..., x_to == xs[0]] = ys[..., :1]
        return out
    left = np.clip(np.searchsorted(xs, x_to) - 1, 0, xs.size - 2)
    x0, x1 = xs[left], xs[left + 1]
    with np.errstate(invalid="ignore", divide="ignore"):
        weight = np.where(x1 > x0, (x_to - x0) / (x1 - x0), 0.0)
    y0, y1 = ys[..., left], ys[..., left + 1]
    out = np.where(weight <= 0, y0, np.where(weight >= 1, y1, y0 * (1 - weight) + y1 * weight))
    out[..., (x_to < xs[0]) | (x_to > xs[-1]) | ~np.isfinite(x_to)] = np.nan
    return out


def nanmean(stack: np.ndarray, axis: int) -> np.ndarray:
    """Mean ignoring NaN, NaN where there is no value (without numpy's warnings)."""
    stack = np.asarray(stack, dtype=float)
    ok = np.isfinite(stack)
    count = ok.sum(axis=axis)
    total = np.where(ok, stack, 0.0).sum(axis=axis)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count > 0, total / count, np.nan)


def is_monotonic(values: np.ndarray) -> bool:
    """True if the finite values strictly increase or strictly decrease."""
    v = np.asarray(values, dtype=float)
    step = np.diff(v[np.isfinite(v)])
    return step.size == 0 or bool(np.all(step > 0)) or bool(np.all(step < 0))


def split_sweep_directions(dataset: SPMData) -> SPMData:
    """A grid or spectrum whose sweep goes back and forth, as forward + backward channels.

    The sweep axis becomes the forward ramp (strictly monotonic); each channel
    is split into a forward and a backward channel, the backward ramp being
    interpolated on the forward sweep values when it was measured at other
    values (e.g. a fast return sweep with fewer points).  Points where the
    sweep stands still (settling before/after the ramps) are left out; the
    Info lists both ramps.  Datasets with a monotonic sweep, or whose channels
    already have a direction, are returned unchanged (except that a channel
    with a backward partner is marked "forward").
    """
    if isinstance(dataset, GridData):
        axis_field, axis = "sweep", dataset.sweep
    elif isinstance(dataset, SpectrumData) and all(c.x is None for c in dataset.channels):
        axis_field, axis = "x", dataset.x
    else:
        return dataset
    v = np.asarray(axis.values, dtype=float)
    ramps = None if is_monotonic(v) or any(c.direction for c in dataset.channels) else forward_backward(v)
    if ramps is None:
        return _mark_forward(dataset)
    forward, backward = ramps
    new_axis = Axis(name=axis.name, unit=axis.unit, values=v[forward].copy())
    # Backward ramp measured at the forward values (only reversed)?
    exact = (backward is not None and backward.stop - backward.start == len(new_axis)
             and np.allclose(np.sort(v[backward]), np.sort(new_axis.values), rtol=0,
                             atol=1e-9 * float(np.ptp(new_axis.values) or 1.0)))
    channels = []
    for channel in dataset.channels:
        forward_data = np.ascontiguousarray(channel.data[..., forward])
        if backward is None:
            channels.append(dataclasses.replace(channel, data=forward_data))
            continue
        backward_data = resample(v[backward], channel.data[..., backward], new_axis.values)
        meta = dict(channel.meta)
        if not exact:
            meta["Backward sweep"] = (f"{backward.stop - backward.start} points, interpolated on the "
                                      f"{len(new_axis)} forward {axis.name.lower()} values")
        channels.append(dataclasses.replace(channel, data=forward_data, direction="forward"))
        channels.append(dataclasses.replace(channel, data=backward_data, direction="backward", meta=meta))

    used = np.zeros(len(v), dtype=bool)
    for part in (forward, backward):
        if part is not None:
            used[part] = True
    info = dict(dataset.info)

    def ramp_text(part: slice) -> str:
        return (f"{format_quantity(v[part.start], axis.unit, 4)} → {format_quantity(v[part.stop - 1], axis.unit, 4)}"
                f" ({part.stop - part.start} points)")

    info["Sweep"] = f"forward {ramp_text(forward)}" + (f", backward {ramp_text(backward)}" if backward else "")
    if not used[np.isfinite(v)].all():
        info["Points not shown"] = f"{int((~used & np.isfinite(v)).sum())} (constant {axis.name.lower()})"
    return dataclasses.replace(dataset, channels=channels, info=info, **{axis_field: new_axis})


def _mark_forward(dataset: SPMData) -> SPMData:
    """Channels without direction that have a backward partner (e.g. "Current" and
    "Current [bwd]") are the forward sweep."""
    backward = {c.name for c in dataset.channels if c.direction == "backward"}
    if not any(c.direction == "" and c.name in backward for c in dataset.channels):
        return dataset
    channels = [dataclasses.replace(c, direction="forward") if c.direction == "" and c.name in backward else c
                for c in dataset.channels]
    return dataclasses.replace(dataset, channels=channels)


def distances_along(positions: np.ndarray) -> np.ndarray | None:
    """Distance of each point from the first one, following the path (positions (N, 2))."""
    positions = np.asarray(positions, dtype=float)
    if positions.ndim != 2 or len(positions) == 0 or not np.isfinite(positions).all():
        return None
    steps = np.hypot(*np.diff(positions, axis=0).T)
    return np.concatenate([[0.0], np.cumsum(steps)])


def derivative(y: np.ndarray, x: np.ndarray, axis: int = -1) -> np.ndarray:
    """dy/dx along ``axis`` (e.g. numerical dI/dV from I(V) spectra)."""
    return np.gradient(np.asarray(y, dtype=float), np.asarray(x, dtype=float), axis=axis)


# ------------------------------------------------------------- curve processing
# Steps of the curve processing history of spectrum, grid and line windows, e.g.
# {"step": "derivative", "interval": "points", "value": 51}; applied in order,
# before the normalisation.  "interval": "auto" (neighbouring points), "percent"
# (of the curve's points) or "points" (Curve derivative settings).
DERIVATIVE_INTERVALS = ("auto", "percent", "points")


def interval_points(n: int, mode: str, value: float = 0.0) -> int:
    """Number of points (odd, at least 3) of the derivative interval of a curve of ``n`` points."""
    if mode == "auto":
        return 3
    if mode == "percent":
        points = round(n * float(value) / 100.0)
    elif mode == "points":
        points = round(float(value))
    else:
        raise ValueError(f"Unknown derivative interval {mode!r}")
    points = max(3, int(points))
    return points if points % 2 else points + 1


def interval_derivative(y: np.ndarray, x: np.ndarray, points: int) -> np.ndarray:
    """dy/dx of spectra ``y`` (shape (..., len(x))): at each point, the slope of the straight
    line fitted (least squares) to the ``points`` points centred on it — fewer at the ends of
    the curve.  A wider interval smooths the noise.  NaN values are left out of the fits."""
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    n = y.shape[-1]
    if points > n:
        raise ValueError(f"The derivative interval ({points} points) is longer than the curve ({n} points): "
                         "choose a smaller interval")
    finite_x = x[np.isfinite(x)]
    xc = np.broadcast_to(x - (finite_x.mean() if finite_x.size else 0.0), y.shape)  # centred: precise sums
    ok = np.isfinite(y) & np.isfinite(xc)
    xw, yw = np.where(ok, xc, 0.0), np.where(ok, y, 0.0)

    def windowed(values: np.ndarray) -> np.ndarray:
        summed = np.concatenate([np.zeros(values.shape[:-1] + (1,)), np.cumsum(values, axis=-1)], axis=-1)
        half = points // 2
        index = np.arange(n)
        return summed[..., np.clip(index + half + 1, 0, n)] - summed[..., np.clip(index - half, 0, n)]

    if y.size and ok.all():  # (no point left out: the sums of x are those of one curve, alike for every curve)
        row = xw[(0,) * (y.ndim - 1)]
        count, sx, sxx = windowed(np.ones(n)), windowed(row), windowed(row * row)
    else:
        count, sx, sxx = windowed(ok.astype(float)), windowed(xw), windowed(xw * xw)
    sy, sxy = windowed(yw), windowed(xw * yw)
    denominator = count * sxx - sx * sx
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where((count >= 2) & (denominator > 0), (count * sxy - sx * sy) / denominator, np.nan)


def derivative_unit(unit: str, x_unit: str) -> str:
    """Unit of dy/dx, e.g. A / V -> S."""
    if (unit, x_unit) == ("A", "V"):
        return "S"
    if not x_unit:
        return unit
    return f"{unit}/{x_unit}" if unit else f"1/{x_unit}"


SMOOTH_POINTS = 3  # Smooth: average over 3 points (each point and its two neighbours)


def smooth_average(y: np.ndarray, points: int = SMOOTH_POINTS) -> np.ndarray:
    """Spectra ``y`` (shape (..., n)) smoothed along the last axis (Smooth, as the image's 3 × 3
    Smooth): each point replaced by the average of the ``points`` points centred on it (equal
    weights: 1-1-1 for 3 points).  NaN values are left out (and stay NaN); the ends use the
    points available."""
    return _smooth(y, np.ones(max(1, int(points) | 1)))  # odd


def smooth_gaussian(y: np.ndarray, points: int = SMOOTH_POINTS) -> np.ndarray:
    """Spectra ``y`` (shape (..., n)) smoothed along the last axis with a Gaussian of ``points``
    points (binomial weights: 1-2-1 for 3 points; the Smooth of windows saved before
    :func:`smooth_average`).  NaN values are left out (and stay NaN); the ends use the points
    available."""
    points = max(1, int(points) | 1)  # odd
    return _smooth(y, np.array([math.comb(points - 1, k) for k in range(points)], dtype=float))


# Curve smooth settings (user's wish): the ways of smoothing curves and the ranges of their numbers
SMOOTH_KERNELS = {"average": "Moving average", "gaussian": "Gaussian", "savgol": "Savitzky–Golay"}
SMOOTH_POINTS_RANGE = (3, 1001)   # points of a moving average or of a Savitzky–Golay window (odd)
SMOOTH_SIGMA_RANGE = (0.3, 200.0)  # σ of a Gaussian, in points
SAVGOL_ORDER_RANGE = (1, 6)


def smooth_gaussian_sigma(y: np.ndarray, sigma: float) -> np.ndarray:
    """Spectra ``y`` (shape (..., n)) smoothed along the last axis with a Gaussian of standard deviation ``sigma``
    points (out to 3 σ).  NaN values are left out (and stay NaN); the ends use the points available."""
    sigma = float(sigma)
    if not sigma > 0:
        raise ValueError("The width σ of the Gaussian must be above 0")
    half = max(1, int(math.ceil(3.0 * sigma)))
    k = np.arange(-half, half + 1, dtype=float)
    return _smooth(y, np.exp(-0.5 * (k / sigma) ** 2))


def savgol_coefficients(points: int, order: int, at: int | None = None) -> np.ndarray:
    """The weights of a Savitzky–Golay smoothing over ``points`` (odd) points: the value at position ``at`` (0 …
    points − 1; None: the middle) of the polynomial of ``order`` fitted by least squares to the window."""
    m = points // 2
    positions = np.arange(points, dtype=float) - m
    design = np.vander(positions / max(m, 1), order + 1, increasing=True)  # (scaled: well conditioned)
    where = (m if at is None else at) - m
    row = (where / max(m, 1)) ** np.arange(order + 1)
    return row @ np.linalg.pinv(design)


def smooth_savgol(y: np.ndarray, points: int, order: int) -> np.ndarray:
    """Spectra ``y`` (shape (..., n)) smoothed along the last axis by Savitzky–Golay: at each point the value of the
    polynomial of ``order`` fitted by least squares to the ``points`` (odd) points centred on it — the noise smoothed,
    the heights and widths of peaks kept better than by an average.  At the ends, the polynomial fitted to the first (or
    last) window gives the first (last) half window; a window holding a NaN gives NaN."""
    points, order = int(points) | 1, int(order)
    if order < 0 or order >= points:
        raise ValueError(f"The polynomial order must be below the number of points ({points})")
    y = np.asarray(y, dtype=float)
    n = y.shape[-1]
    if n < points:
        raise ValueError(f"Savitzky–Golay over {points} points needs curves of at least {points} points")
    from scipy import ndimage  # here: keeps start-up quick

    m = points // 2
    bad = ~np.isfinite(y)
    values = np.where(bad, 0.0, y)
    out = ndimage.correlate1d(values, savgol_coefficients(points, order), axis=-1, mode="constant", cval=0.0)
    for k in range(m):  # the ends: the first / last window's polynomial
        out[..., k] = values[..., :points] @ savgol_coefficients(points, order, k)
        out[..., n - 1 - k] = values[..., n - points:] @ savgol_coefficients(points, order, points - 1 - k)
    touched = ndimage.correlate1d(bad.astype(float), np.ones(points), axis=-1, mode="constant", cval=0.0) > 0
    if bad.any():  # (a NaN in the window: no value; at the ends, the window used there)
        first = bad[..., :points].any(axis=-1, keepdims=True)
        last = bad[..., n - points:].any(axis=-1, keepdims=True)
        touched[..., :m] = np.broadcast_to(first, touched[..., :m].shape)
        touched[..., n - m:] = np.broadcast_to(last, touched[..., n - m:].shape)
    return np.where(touched, np.nan, out)


def smoothed(y: np.ndarray, step: dict) -> np.ndarray:
    """``y`` after a "smooth" step: its "kernel" — "average" (``points``), "gaussian" (``sigma`` points), "savgol"
    (``points``, ``order``) — or none: the binomial Smooth of windows saved before."""
    kernel = step.get("kernel")
    if kernel == "average":
        return smooth_average(y, step.get("points", SMOOTH_POINTS))
    if kernel == "gaussian":
        return smooth_gaussian_sigma(y, step.get("sigma", 1.0))
    if kernel == "savgol":
        return smooth_savgol(y, step.get("points", 11), step.get("order", 3))
    return smooth_gaussian(y, step.get("points", SMOOTH_POINTS))


def _smooth_whole(y: np.ndarray, points: int) -> np.ndarray:
    """:func:`smooth_average` of spectra ``y`` (spectra × sweep) without NaN — the same values, faster: the number of
    points averaged (fewer at the ends) is that of every spectrum."""
    from scipy import ndimage  # here: keeps start-up quick

    weights = np.ones(max(1, int(points) | 1))
    y = np.asarray(y, dtype=float)
    if weights.size == 1 or y.shape[-1] < 2:
        return y.copy()
    total = ndimage.correlate1d(y, weights, axis=-1, mode="constant", cval=0.0)
    norm = ndimage.correlate1d(np.ones(y.shape[-1]), weights, mode="constant", cval=0.0)
    total /= norm
    return total


def _smooth(y: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """``y`` smoothed along the last axis with the (odd number of) ``weights``, NaN values left out."""
    from scipy import ndimage  # here: keeps start-up quick

    y = np.asarray(y, dtype=float)
    if weights.size == 1 or y.shape[-1] < 2:
        return y.copy()
    ok = np.isfinite(y)
    # Σ_k weights[k]·y[i − half + k] over the points with values (zeros beyond the ends: they add nothing)
    total = ndimage.correlate1d(np.where(ok, y, 0.0), weights, axis=-1, mode="constant", cval=0.0)
    norm = ndimage.correlate1d(ok.astype(float), weights, axis=-1, mode="constant", cval=0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(ok & (norm > 0), total / norm, np.nan)


MAX_POINTS = 1_000_000  # Redimension: largest number of points of a curve


def redimension_x(x: np.ndarray, points: int) -> np.ndarray:
    """``points`` evenly spaced values from the first to the last finite value of ``x`` (Redimension)."""
    points = int(points)
    if not 2 <= points <= MAX_POINTS:
        raise ValueError(f"The new number of points must be between 2 and {MAX_POINTS:,}")
    finite = np.asarray(x, dtype=float)
    finite = finite[np.isfinite(finite)]
    if finite.size < 2:
        raise ValueError("Redimension needs curves of at least 2 points")
    return np.linspace(finite[0], finite[-1], points)


def redimension(x: np.ndarray, y: np.ndarray, points: int) -> tuple[np.ndarray, np.ndarray]:
    """Curves ``y`` (shape (..., len(x))) on ``points`` evenly spaced x values over the same range
    and in the same direction (Redimension), linearly interpolated: ``(new x, new y)``."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    new_x = redimension_x(x, points)
    ok = np.isfinite(x)
    return new_x, resample(x[ok], y[..., ok], new_x)


X_STEPS = ("invert_x", "redimension")  # steps that change the x values (only for windows of curves)


def curve_steps_x(x: np.ndarray, steps: list[dict]) -> np.ndarray:
    """The x values ``x`` after the steps that change them (Invert X, Redimension)."""
    x = np.asarray(x, dtype=float)
    for step in steps:
        if step.get("step") == "invert_x":
            x = -x
        elif step.get("step") == "redimension":
            x = redimension_x(x, step.get("points", len(x)))
    return x


def stack_curves(curves: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray, bool]:
    """Curves (x, y) as the rows of a matrix (Curve to image): ``(x values, rows, interpolated)``.

    The x values rise and are evenly spaced (pixels of an image): the curves' own values when
    they all have the same ones (in either direction, e.g. forward and backward sweeps), else
    as many points as the longest curve over the range of all of them, with every curve
    interpolated linearly (NaN where it was not measured; ``interpolated`` is then True).
    """
    if not curves:
        raise ValueError("No curve to stack")
    ordered = []
    for x, y in curves:
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        ok = np.isfinite(x)
        order = np.argsort(x[ok], kind="stable")
        ordered.append((x[ok][order], y[ok][order]))
    first = ordered[0][0]
    if first.size < 2:
        raise ValueError("Curve to image needs curves of at least 2 points")
    same = all(xs.shape == first.shape and np.allclose(xs, first, rtol=0, atol=1e-9 * np.ptp(first))
               for xs, _ in ordered)
    even = np.allclose(np.diff(first), (first[-1] - first[0]) / (first.size - 1), rtol=1e-3,
                       atol=1e-9 * np.ptp(first))
    if same and even:
        return first.copy(), np.stack([ys for _, ys in ordered]), False
    low = min(xs[0] for xs, _ in ordered if xs.size)
    high = max(xs[-1] for xs, _ in ordered if xs.size)
    grid = np.linspace(low, high, max(xs.size for xs, _ in ordered))
    rows = [resample(xs, ys, grid) if xs.size >= 2 else np.full(grid.shape, np.nan) for xs, ys in ordered]
    return grid, np.stack(rows), True


def curve_step_text(step: dict) -> str:
    """A curve processing step as written in the processing bar, e.g. "derivative (interval 51 points)"."""
    kind = step.get("step")
    if kind == "invert_y":
        return "curve inverted (Y-axis)"
    if kind == "invert_x":
        return "curve inverted (X-axis: x → −x)"
    if kind == "smooth":
        points = int(step.get("points", SMOOTH_POINTS))
        if step.get("kernel") == "average":
            return f"smoothed (average of {points} points)"
        if step.get("kernel") == "gaussian":
            return f"smoothed (Gaussian, σ = {float(step.get('sigma', 1.0)):g} points)"
        if step.get("kernel") == "savgol":
            return f"smoothed (Savitzky–Golay, {points} points, order {int(step.get('order', 3))})"
        return f"smoothed (Gaussian, {points} points)"
    if kind == "redimension":
        return f"redimensioned ({int(step.get('points', 0))} points)"
    if kind == "level":
        return "graph levelled (each curve's straight line subtracted)"
    if kind != "derivative":
        return str(kind or "?")
    mode, value = step.get("interval", "auto"), step.get("value", 0)
    if mode == "percent":
        return f"derivative (interval {float(value):g} % of the points)"
    if mode == "points":
        return f"derivative (interval {int(value)} points)"
    return "derivative"


def curve_steps_name(name: str, steps: list[dict], x_name: str) -> str:
    """Name of a signal after the curve processing, e.g. "d(Current)/d(Bias)"."""
    for step in steps:
        if step.get("step") == "derivative":
            name = f"d({name})/d({x_name})" if x_name else f"d({name})"
    return name


def process_curves(x: np.ndarray, y: np.ndarray, steps: list[dict], unit: str = "",
                   x_unit: str = "") -> tuple[np.ndarray, np.ndarray, str]:
    """Curves ``y`` (shape (..., len(x))) after the curve processing ``steps``; returns (x, values, unit).

    Steps: "derivative" (see :func:`interval_derivative`), "invert_y" (y -> -y), "invert_x"
    (x -> -x: the curve mirrored about x = 0), "smooth" (:func:`smoothed`: a moving average, a Gaussian of σ points or
    Savitzky–Golay — Curve smooth settings, user's wish), "redimension" (:func:`redimension`), "level" (Graph
    level: each curve minus its least-squares straight line, :func:`.graphs.level_curves`).
    Raises ValueError for an impossible step (e.g. a derivative interval longer than the curve).
    """
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    for step in steps:
        kind = step.get("step")
        if kind == "invert_y":
            y = -y
        elif kind == "level":
            from .graphs import level_curves

            y = level_curves(x, y)
        elif kind == "invert_x":
            x = -x
        elif kind == "redimension":
            x, y = redimension(x, y, step.get("points", x.size))
        elif kind == "smooth":  # (no "kernel": the Gaussian Smooth of windows saved before)
            y = smoothed(y, step)
        elif kind == "derivative":
            mode = step.get("interval", "auto")
            if mode == "auto":
                y = derivative(y, x) if y.shape[-1] > 1 else np.full_like(y, np.nan)
            else:
                y = interval_derivative(y, x, interval_points(y.shape[-1], mode, step.get("value", 0)))
            unit = derivative_unit(unit, x_unit)
        else:
            raise ValueError(f"Unknown curve processing step {kind!r}")
    return x, y, unit


def apply_curve_steps(y: np.ndarray, x: np.ndarray, steps: list[dict], unit: str = "",
                      x_unit: str = "") -> tuple[np.ndarray, str]:
    """Spectra ``y`` (shape (..., len(x))) after the curve processing ``steps``; returns (values, unit).

    For spectra on a fixed sweep axis (grids, lines): steps that change x are refused.
    Raises ValueError for an impossible step.
    """
    if any(step.get("step") in X_STEPS for step in steps):
        raise ValueError("Invert the curve (X-axis) and Redimension are only possible in windows of curves")
    _x, y, unit = process_curves(x, y, steps, unit, x_unit)
    return y, unit


def _finite_sorted(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    order = np.argsort(x[ok], kind="stable")
    return x[ok][order], y[ok][order]


def profile_info(x: np.ndarray, y: np.ndarray) -> dict[str, float]:
    """Numbers of a curve (Fourier transform window, "Profile info"):
    average, max height (highest − lowest value), roughness (RMS about the average) and
    average slope (of the straight line fitted to the curve, y unit per x unit)."""
    xs, ys = _finite_sorted(x, y)
    if not ys.size:
        return {"average": math.nan, "max_height": math.nan, "roughness": math.nan, "slope": math.nan}
    slope = float(np.polyfit(xs, ys, 1)[0]) if xs.size >= 2 and np.ptp(xs) > 0 else math.nan
    return {"average": float(ys.mean()), "max_height": float(np.ptp(ys)),
            "roughness": float(np.sqrt(np.mean((ys - ys.mean()) ** 2))), "slope": slope}


# 1D Fourier transform (Curve tool bar ▸ 1D Fourier transform; user's wish: windows, trend, padding, components)
FFT_WINDOWS = {"none": "None (rectangular)", "hann": "Hann", "hamming": "Hamming", "tukey": "Tukey (tapered cosine)",
               "blackman": "Blackman", "blackman_harris": "Blackman–Harris", "flattop": "Flat top (exact amplitudes)"}
FFT_DETRENDS = {"none": "None", "mean": "Mean subtracted", "line": "Straight line subtracted"}
FFT_COMPONENTS = {"amplitude": "Amplitude", "phase": "Phase", "real": "Real part", "imaginary": "Imaginary part",
                  "power": "Power", "psd": "Power spectral density"}


def window_function(name: str, n: int, alpha: float = 0.5) -> np.ndarray:
    """The weights of a window of ``n`` points: rectangular, Hann, Hamming, Tukey (a cosine taper over the fraction
    ``alpha`` of the curve, half at each end), Blackman, Blackman–Harris (4 terms) or flat top (5 terms: the
    amplitude of a sine read exactly even between two k steps)."""
    if n < 2 or name == "none":
        return np.ones(n)
    phase = 2.0 * np.pi * np.arange(n) / (n - 1)

    def cosines(*a):
        return sum((-1) ** j * c * np.cos(j * phase) for j, c in enumerate(a))

    if name == "hann":
        return cosines(0.5, 0.5)
    if name == "hamming":
        return cosines(0.54, 0.46)
    if name == "blackman":
        return cosines(0.42, 0.5, 0.08)
    if name == "blackman_harris":
        return cosines(0.35875, 0.48829, 0.14128, 0.01168)
    if name == "flattop":
        return cosines(0.21557895, 0.41663158, 0.277263158, 0.083578947, 0.006947368)
    if name == "tukey":
        alpha = min(max(float(alpha), 0.0), 1.0)
        if alpha <= 0:
            return np.ones(n)
        u = np.arange(n) / (n - 1)
        weights = np.ones(n)
        edge = alpha / 2.0
        left, right = u < edge, u > 1.0 - edge
        weights[left] = 0.5 * (1.0 - np.cos(np.pi * u[left] / edge))
        weights[right] = 0.5 * (1.0 - np.cos(np.pi * (1.0 - u[right]) / edge))
        return weights
    raise ValueError(f"Unknown window: {name}")


@dataclasses.dataclass
class FourierTransform:
    """A 1D Fourier transform: ``k`` (rad per x unit, 0 … π/Δx), ``spectrum`` — the complex single-sided amplitude
    (|·| the amplitude of a sine there, whatever the window; its angle the phase at the first point; k = 0 the
    average) — and ``psd`` the one-sided power spectral density per unit of k (its integral over k ≥ 0: the mean
    square of the curve as weighted)."""

    k: np.ndarray
    spectrum: np.ndarray
    psd: np.ndarray
    points: int
    step: float

    def component(self, name: str) -> np.ndarray:
        """``name`` of :data:`FFT_COMPONENTS`."""
        return {"amplitude": np.abs(self.spectrum), "phase": np.angle(self.spectrum), "real": self.spectrum.real,
                "imaginary": self.spectrum.imag, "power": np.abs(self.spectrum) ** 2, "psd": self.psd}[name]


def component_unit(name: str, unit: str, x_unit: str) -> str:
    """The unit of a component of the transform of a curve in ``unit`` against ``x_unit``."""
    if name == "phase":
        return "rad"
    if name == "power":
        return f"{unit}²" if unit else ""
    if name == "psd":
        if unit and x_unit:
            return f"{unit}²·{x_unit}/rad"
        return f"{unit}²/rad" if unit else ""
    return unit


def fourier_transform(x: np.ndarray, y: np.ndarray, window: str = "none", detrend: str = "none", padding: int = 1,
                      alpha: float = 0.5) -> FourierTransform:
    """The 1D Fourier transform of a curve (unevenly spaced points or gaps first resampled linearly on as many evenly
    spaced points): the trend removed (``detrend``: the mean, a straight line), weighted by a window (the amplitude
    divided by the window's sum: a sine still reads its amplitude), padded with zeros to ``padding`` times its length
    (a finer k grid, the same peaks)."""
    xs, ys = _finite_sorted(x, y)
    n = xs.size
    if n < 2 or np.ptp(xs) <= 0:
        raise ValueError("The Fourier transform needs a curve of at least 2 points")
    grid = np.linspace(xs[0], xs[-1], n)
    if not np.allclose(xs, grid, rtol=0, atol=1e-6 * np.ptp(xs)):
        ys = np.interp(grid, xs, ys)
    step = grid[1] - grid[0]
    if detrend == "mean":
        ys = ys - ys.mean()
    elif detrend == "line":
        ys = ys - np.polyval(np.polyfit(grid, ys, 1), grid)
    weights = window_function(window, n, alpha)
    length = n * max(1, int(padding))
    transform = np.fft.rfft(ys * weights, length)
    spectrum = transform / weights.sum()
    spectrum[1:] *= 2
    if length % 2 == 0:
        spectrum[-1] /= 2  # the Nyquist term has no pair
    psd = 2.0 * step * np.abs(transform) ** 2 / np.sum(weights ** 2) / (2.0 * np.pi)
    psd[0] /= 2.0
    if length % 2 == 0:
        psd[-1] /= 2.0
    return FourierTransform(2 * np.pi * np.fft.rfftfreq(length, step), spectrum, psd, n, step)


def fourier_amplitude(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """1D Fourier transform of a curve: ``(k, amplitude)`` with k = 2π / period (rad per x unit)
    from 0 to π / Δx, and the single-sided amplitude (a sine of amplitude a gives a peak of
    height a; k = 0 is the average).  Unevenly spaced points (or gaps) are first resampled
    linearly on as many evenly spaced points."""
    transform = fourier_transform(x, y)
    return transform.k, np.abs(transform.spectrum)


def integral_between(x: np.ndarray, y: np.ndarray, start: float, end: float) -> float:
    """∫ y dx from ``start`` to ``end`` (trapezoids, values at the ends interpolated; negative if
    ``end`` < ``start``) — the area of Measure two points."""
    xs, ys = _finite_sorted(x, y)
    if xs.size < 2:
        return math.nan
    low, high = sorted((float(start), float(end)))
    inside = (xs > low) & (xs < high)
    segment_x = np.concatenate([[low], xs[inside], [high]])
    segment_y = np.interp(segment_x, xs, ys)
    area = float(trapezoid(segment_y, segment_x))
    return area if end >= start else -area


def fourier_peak(k: np.ndarray, amplitude: np.ndarray) -> tuple[float, float] | None:
    """(k, amplitude) of the highest peak of a Fourier transform, leaving out k = 0 (the average)."""
    if len(k) < 2:
        return None
    index = 1 + int(np.argmax(amplitude[1:]))
    return float(k[index]), float(amplitude[index])


def stacked_curves(curves: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    """(x, stack): curves (x, y) on the x values of the first one, one row each — curves sampled elsewhere
    interpolated linearly, NaN where a curve was not measured."""
    x0 = np.asarray(curves[0][0], dtype=float)
    stack = []
    for x, y in curves:
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        if x.shape == x0.shape and np.allclose(x, x0, equal_nan=True):
            stack.append(y)
            continue
        ok = np.isfinite(x) & np.isfinite(y)
        stack.append(resample(x[ok], y[ok], x0) if ok.sum() >= 2 else np.full(x0.shape, np.nan))
    return x0, np.stack(stack)


def average_curves(curves: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    """Mean of curves (x, y) on the x values of the first one (Show average).

    Curves sampled elsewhere are interpolated linearly; where a curve was not
    measured it is left out of the mean.
    """
    x0, stack = stacked_curves(curves)
    return x0, nanmean(stack, axis=0)


def spread(stack: np.ndarray, axis: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(standard deviation, standard error, count) of the values along ``axis``, NaN left out (user's wish: the spread of
    an average): the sample standard deviation s = √(Σ(y − ȳ)²/(n − 1)) — the scatter of the curves — and the standard
    error s/√n — the uncertainty of their mean; NaN with fewer than two values."""
    stack = np.asarray(stack, dtype=float)
    ok = np.isfinite(stack)
    count = ok.sum(axis=axis)
    mean = nanmean(stack, axis=axis)
    deviation = np.where(ok, stack - np.expand_dims(mean, axis), 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        variance = np.where(count > 1, (deviation ** 2).sum(axis=axis) / (count - 1), np.nan)
        standard = np.sqrt(variance)
        return standard, np.where(count > 1, standard / np.sqrt(np.maximum(count, 1)), np.nan), count


# ---------------------------------------------------------------- normalisation
# Normalisations offered by the spectrum, grid and line windows: (key, menu text, explanation).
# Windows save the position in this list: add new entries at the end.
NORMALISATIONS: tuple[tuple[str, str, str], ...] = (
    ("none", "None", "Data as measured"),
    ("mean", "Each spectrum ÷ its mean", "Each spectrum divided by its mean (removes set-point / tip-height differences)"),
    ("max", "Each spectrum ÷ its maximum", "Each spectrum divided by its largest |value|"),
    ("ends", "Each spectrum ÷ its value at the sweep ends",
     "Each spectrum divided by its mean over the 5 % lowest and 5 % highest sweep values "
     "(background / normal-state normalisation, e.g. superconducting gaps)"),
    ("iv", "(dI/dV) ÷ (I/V)",
     "Normalised conductance, with the current of the same spectrum (and sweep direction); "
     "noisy near 0 V, where I and V both go to 0"),
    ("iv_broadened", "(dI/dV) ÷ broadened (I/V)",
     "Feenstra's normalised conductance: I/V averaged with weights exp(-|V'-V|/ΔV), "
     "ΔV = 10 % of the sweep range, so that it does not diverge at 0 V"),
    ("conductance", "I ÷ V", "The curve divided by the sweep value: total conductance I/V of I(V) curves"),
    ("log", "log₁₀|value|", "Decimal logarithm of the absolute value (semi-log view of I(V) or I(z) curves)"),
    ("left", "Each spectrum ÷ its value at the left end",
     "Each spectrum divided by its value at the lowest sweep value (left end of the x axis)"),
    ("right", "Each spectrum ÷ its value at the right end",
     "Each spectrum divided by its value at the highest sweep value (right end of the x axis)"),
    ("point", "Each spectrum ÷ its value at a chosen point…",
     "Then click the graph: each spectrum is divided by its value at the clicked sweep value "
     "(the nearest measured point). Choose this item again to pick another point"),
    ("value", "Each spectrum ÷ its value at a typed X value…",
     "Then type the sweep value (X axis): each spectrum is divided by its value there, interpolated linearly "
     "between the measured points either side. Choose this item again to type another value"),
)
NORMALISATION_KEYS = tuple(key for key, _, _ in NORMALISATIONS)
NEEDS_CURRENT = ("iv", "iv_broadened")  # need the I(V) curve of the same spectrum
# Need a sweep value chosen by the user: "point" clicked on the graph (the nearest measured one), "value" typed
# (user's wish: exactly that value)
NEEDS_POINT = ("point", "value")
BROADENING = 0.1  # ΔV of the broadened I/V, as a fraction of the sweep range
END_FRACTION = 0.05  # "ends": share of the sweep points at each end


# Names of dI/dV signals (lock-in outputs), the most specific first: the in-phase (X) output of the first lock-in.
DIDV_KEYS = ("lock-in x", "li demod 1 x", "lix", "di/dv", "didv", "lock-in", "lock in", "li demod")


def didv_channel_names(channels) -> list[str]:
    """Names of the dI/dV signals among ``channels`` — lock-in outputs ("Lock-in X", "LI Demod 1 X"...)
    or channels called dI/dV — the most likely one first (see :data:`DIDV_KEYS`); [] without any."""
    names = list(dict.fromkeys(c.name for c in channels))
    return list(dict.fromkeys(n for key in DIDV_KEYS for n in names if key in n.lower()))


def current_channel_name(channels) -> str | None:
    """Name of the tunnelling current among ``channels`` (for the I/V normalisations)."""
    names = list(dict.fromkeys(c.name for c in channels))
    exact = [n for n in names if n.lower() == "current"]
    if exact:
        return exact[0]
    for channel in channels:  # e.g. "Current (A)" with another spelling, but not a lock-in output
        name = channel.name.lower()
        if channel.unit == "A" and "current" in name and not any(k in name for k in ("li ", "lock", "demod")):
            return channel.name
    return None


def current_zero(x: np.ndarray, current: np.ndarray) -> float:
    """The bias (``x``) where the current goes through zero, NaN where it does not (or fewer than 2 points).

    The points sorted along ``x``; the current smoothed over about 1 % of them (a single noisy point does not cross
    zero); each crossing interpolated linearly between the points either side of it, a point at exactly 0 counting as
    one.  Several crossings (noise about zero, or I ≈ 0 across a gap): their median — the middle of the gap."""
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(current, dtype=float).ravel()
    if x.size != y.size:
        return math.nan
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if x.size < 2:
        return math.nan
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    y = smooth_average(y, 2 * (x.size // 200) + 1)  # (fewer than 200 points: as measured)
    sign = np.sign(y)
    changes = np.flatnonzero(sign[:-1] * sign[1:] < 0)
    x0, x1, y0, y1 = x[changes], x[changes + 1], y[changes], y[changes + 1]
    crossings = np.concatenate([x0 - y0 * (x1 - x0) / (y1 - y0), x[sign == 0]])
    return float(np.median(crossings)) if crossings.size else math.nan


def bias_offset(currents: list[tuple[np.ndarray, np.ndarray]], current_offset: float = 0.0) -> float:
    """The bias offset of spectra: where their current, less ``current_offset`` (an offset of the current amplifier,
    see :func:`choose_current_offset`), goes through zero (:func:`current_zero`), as ``(x, current)`` pairs — with
    several (forward and backward sweeps) the mean of their zeros, which also cancels the opposite shifts a sweep's
    capacitive current gives the two directions.  A ``current`` of several spectra (..., sweep) — those of a line or
    a grid, on the one sweep ``x`` — gives the median of their zeros (:func:`median_zero`).  Raises ValueError if no
    current crosses zero."""
    zeros = []
    for x, current in currents:
        current = np.asarray(current, dtype=float)
        zero = (median_zero(x, current, current_offset) if current.ndim > 1
                else current_zero(x, current - current_offset))
        if math.isfinite(zero):
            zeros.append(zero)
    if not zeros:
        raise ValueError("the current does not cross zero within the sweep")
    return float(np.mean(zeros))


MEDIAN_SPECTRA = 2048  # median_zero, median_spectrum: at most this many spectra (more: a sample spread over them)


def spread_spectra(data: np.ndarray, limit: int = MEDIAN_SPECTRA) -> np.ndarray:
    """Spectra ``data`` (..., sweep) as rows (spectra × sweep): at most ``limit`` of them, evenly spread over the grid
    or the line."""
    data = np.asarray(data, dtype=float)
    flat = data.reshape(-1, data.shape[-1]) if data.ndim else data.reshape(1, 1)
    if len(flat) > limit:
        flat = flat[np.unique(np.linspace(0, len(flat) - 1, limit).round().astype(int))]
    return flat


def median_zero(x: np.ndarray, currents: np.ndarray, current_offset: float = 0.0,
                limit: int = MEDIAN_SPECTRA) -> float:
    """The median of the zeros of spectra ``currents`` (..., sweep) — those of a line or a grid — against their sweep
    ``x``, each less ``current_offset`` (:func:`current_zero` of each, as a single spectrum's; those that do not cross
    zero left out), of at most ``limit`` of them evenly spread; NaN when none crosses zero.

    The median: a bias offset of the instrument is that of every spectrum, and a few spectra far off — a tip change, a
    saturated current, a spectrum of noise — do not move it, as they would move a mean.  (The zero of the median
    current would not do: spectra of other amplitudes — other conductances along the line, at other gates — swap
    places at their zero, and the smoothing of :func:`current_zero` would move it by a part of a bias step.)"""
    zeros = current_zeros(x, spread_spectra(currents, limit) - current_offset)
    zeros = zeros[np.isfinite(zeros)]
    return float(np.median(zeros)) if zeros.size else math.nan


def current_zeros(x: np.ndarray, currents: np.ndarray) -> np.ndarray:
    """:func:`current_zero` of each spectrum of ``currents`` (spectra × sweep) on the one sweep ``x``: the same values,
    those of the spectra measured at every sweep point found at once (a grid of thousands of spectra: a fraction of a
    second), the others one by one."""
    x = np.asarray(x, dtype=float).ravel()
    y = np.asarray(currents, dtype=float)
    y = y.reshape(-1, y.shape[-1]) if y.ndim else y.reshape(1, 1)
    zeros = np.full(len(y), np.nan)
    if y.shape[1] != x.size:
        return zeros
    measured = np.isfinite(x)
    every = bool(measured.all())
    whole = np.isfinite(y if every else y[:, measured]).all(axis=1)  # (the same points for each: their sweep shared)
    for k in np.flatnonzero(~whole):
        zeros[k] = current_zero(x, y[k])
    rows = np.flatnonzero(whole)
    if not rows.size or measured.sum() < 2:
        return zeros
    ys = y if rows.size == len(y) else y[rows]
    xs = x if every else x[measured]
    ys = ys if every else ys[:, measured]
    order = np.argsort(xs, kind="stable")
    if np.any(order != np.arange(xs.size)):
        xs, ys = xs[order], ys[:, order]
    ys = _smooth_whole(ys, 2 * (xs.size // 200) + 1)  # (as current_zero: smooth_average)
    sign = np.sign(ys)
    # Each crossing (spectrum, place): interpolated between the points either side, or a point at exactly 0
    spectrum, k = np.nonzero(sign[:, :-1] * sign[:, 1:] < 0)
    y0, y1 = ys[spectrum, k], ys[spectrum, k + 1]
    x0, x1 = xs[k], xs[k + 1]
    exact, at = np.nonzero(sign == 0)
    spectrum = np.concatenate([spectrum, exact])
    places = np.concatenate([x0 - y0 * (x1 - x0) / (y1 - y0), xs[at]])
    # The median of the crossings of each spectrum: sorted by spectrum, then by place
    order = np.lexsort((places, spectrum))
    places = places[order]
    count = np.bincount(spectrum, minlength=len(rows))
    first = np.concatenate([[0], np.cumsum(count)[:-1]])
    if places.size:
        upper = places[np.minimum(first + count // 2, places.size - 1)]
        lower = places[np.clip(first + count // 2 - 1, 0, places.size - 1)]
        zeros[rows] = np.where(count == 0, np.nan, np.where(count % 2 == 1, upper, (lower + upper) / 2))
    return zeros


def median_spectrum(data: np.ndarray, limit: int = MEDIAN_SPECTRA) -> np.ndarray:
    """The median, point by point, of spectra ``data`` (..., sweep) — those of a line or a grid —, NaN left out (NaN
    at a sweep point no spectrum has), of at most ``limit`` of them evenly spread: a typical spectrum, not moved by a
    few spectra far off."""
    flat = spread_spectra(data, limit)
    if np.isfinite(flat).all():
        return np.median(flat, axis=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # (a sweep point without any value: NaN)
        return np.nanmedian(flat, axis=0)


CONDUCTANCE_QUANTUM = 7.748091729e-5  # G₀ = 2e²/h (S)


def tunnelling_resistance(bias: float, current: float, bias_offset: float = 0.0,
                          current_offset: float = 0.0) -> tuple[float, float]:
    """(R in Ω, G in S) of the tunnel junction at the setpoint — the bias and current the feedback loop held before it
    was opened: R = |V / I|, G = 1 / R.

    ``bias_offset``, ``current_offset``: offsets of the bias and of the current amplifier to take off first (Bias
    auto offset correction: the junction's bias is V − V₀, its current I − I₀).  A setpoint current may be given as a
    magnitude (the feedback regulates |I|): with a current offset, the current is taken with the sign of the bias, as
    it is measured.  Raises ValueError without a usable setpoint (not given, or 0)."""
    if not (math.isfinite(bias) and math.isfinite(current)):
        raise ValueError("the setpoint is not known")
    measured = math.copysign(abs(current), bias) if current_offset else current
    v, i = bias - bias_offset, measured - current_offset
    if v == 0 or i == 0:
        raise ValueError("the setpoint bias or current is 0")
    resistance = abs(v / i)
    return resistance, 1.0 / resistance


def symmetry_centre(x: np.ndarray, y: np.ndarray, low: float, high: float, half_width: float) -> float:
    """The bias between ``low`` and ``high`` about which the curve ``y`` (e.g. a dI/dV) is most mirror-symmetric:
    least squares of y(c + u) − y(c − u) over 0 < u ≤ ``half_width`` (interpolated between the points, refined
    between them by a parabola); NaN when the best is at ``low`` or ``high`` (not a centre within the range) or the
    curve is too short."""
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if x.size < 5 or not (high > low) or not half_width > 0:
        return math.nan
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    u = np.linspace(0.0, half_width, 201)[1:]
    centres = np.linspace(low, high, 401)
    costs = np.array([np.mean((np.interp(c + u, x, y) - np.interp(c - u, x, y)) ** 2) for c in centres])
    k = int(np.argmin(costs))
    if k in (0, centres.size - 1):
        return math.nan
    before, best, after = costs[k - 1:k + 2]
    curvature = before - 2 * best + after
    step = centres[1] - centres[0]
    return float(centres[k] + (0.5 * step * (before - after) / curvature if curvature > 0 else 0.0))


def choose_current_offset(spectra: list[tuple[np.ndarray, np.ndarray, np.ndarray | None]],
                          file_offset: float) -> float:
    """The offset of the recorded current to remove before its zero is taken (:func:`bias_offset`): the one a file
    gives for its current amplifier (``file_offset``) or none, as the spectra show.  ``spectra``: (x, current,
    dI/dV or None — then the current's numerical derivative) of each sweep.

    Near zero bias the conductance is at its lowest (a gap, a dip), so a small offset of the current moves its zero
    a lot (offset ÷ conductance: 1 nA ÷ 150 µS = 7 µV).  A file may give such an offset of its amplifier, still in the
    recorded current or already taken out of it: the zero kept is the one the centre of the dI/dV agrees with — the
    bias it is mirror-symmetric about (:func:`symmetry_centre`), within one difference between the two zeros of the
    nearer one.  A dI/dV not symmetric enough to tell (no centre near either zero): the file's offset.  The spectra of
    a line or a grid (current and dI/dV of shape (..., sweep)): the median of their zeros (:func:`bias_offset`), the
    centre of their median dI/dV (:func:`median_spectrum`)."""
    if not (math.isfinite(file_offset) and file_offset != 0.0):
        return 0.0
    currents = [(x, current) for x, current, _didv in spectra]
    try:
        corrected = bias_offset(currents, file_offset)
    except ValueError:  # (only as recorded does it cross zero)
        return 0.0
    try:
        recorded = bias_offset(currents)
    except ValueError:
        return file_offset
    gap = abs(corrected - recorded)
    if gap == 0.0:
        return file_offset
    low, high = min(recorded, corrected) - 4 * gap, max(recorded, corrected) + 4 * gap  # (where the centre is sought)
    centres = []
    for x, current, didv in spectra:
        x = np.asarray(x, dtype=float)
        if np.ndim(current) > 1:  # (the spectra of a line or a grid: a typical one)
            current = median_spectrum(current)
        if didv is not None and np.ndim(didv) > 1:
            didv = median_spectrum(didv)
        if didv is None:  # (the current's own derivative, smoothed over ~2 % of the points)
            order = np.argsort(x, kind="stable")
            didv = np.full(x.size, np.nan)
            didv[order] = smooth_average(np.gradient(np.asarray(current, float)[order], x[order]),
                                         2 * (x.size // 100) + 1)
        room = min(low - np.nanmin(x), np.nanmax(x) - high)  # (the dI/dV compared on both sides of the centre)
        centre = symmetry_centre(x, didv, low, high, 0.4 * room) if room > 0 else math.nan
        if math.isfinite(centre):
            centres.append(centre)
    if not centres:
        return file_offset
    centre = float(np.mean(centres))
    if min(abs(recorded - centre), abs(corrected - centre)) > gap:  # (the dI/dV cannot tell: the file's)
        return file_offset
    return 0.0 if abs(recorded - centre) < abs(corrected - centre) else file_offset


def reference_x(x: np.ndarray, method: str, at: float | None = None) -> float | None:
    """The sweep value whose data point "left", "right", "point" and "value" divide by.

    "left"/"right": the lowest/highest sweep value; "point": the measured sweep
    value nearest to ``at``; "value": ``at`` itself, if it is within the measured
    sweep (a rounding error beyond an end: that end).  None for the other methods
    (or nothing measured, or "value" outside the sweep).
    """
    x = np.asarray(x, dtype=float)
    finite = x[np.isfinite(x)]
    if method not in ("left", "right", "point", "value") or not finite.size:
        return None
    low, high = float(finite.min()), float(finite.max())
    if method == "left":
        return low
    if method == "right":
        return high
    if at is None or not np.isfinite(at):
        return None
    if method == "value":
        slack = 1e-9 * max(high - low, abs(low), abs(high))  # (500 mV typed, 0.49999999 V recorded)
        return min(max(float(at), low), high) if low - slack <= at <= high + slack else None
    return float(finite[np.argmin(np.abs(finite - at))])


def _value_at(y: np.ndarray, x: np.ndarray, at: float) -> np.ndarray:
    """The values of spectra ``y`` (..., len(x)) at the sweep value ``at`` (within the measured sweep), shape (..., 1):
    the point measured there, else interpolated linearly between the measured points either side (NaN where either
    has no data)."""
    finite = np.flatnonzero(np.isfinite(x))
    order = finite[np.argsort(x[finite], kind="stable")]
    xs = x[order]
    j = int(np.searchsorted(xs, at))  # xs[j - 1] < at <= xs[j]
    if j < xs.size and xs[j] == at:
        return y[..., order[j]:order[j] + 1]
    below, above = order[j - 1], order[j]
    weight = (at - xs[j - 1]) / (xs[j] - xs[j - 1])
    return y[..., below:below + 1] * (1.0 - weight) + y[..., above:above + 1] * weight


def normalise(y: np.ndarray, x: np.ndarray, method: str, current: np.ndarray | None = None,
              signal_is_current: bool = False, unit: str = "", x_unit: str = "",
              at: float | None = None) -> tuple[np.ndarray, str]:
    """Spectra ``y`` (shape (..., len(x))) normalised by ``method`` (a key of :data:`NORMALISATIONS`).

    ``current``: the I(V) spectra of the same points and direction (same shape), needed by
    "iv" and "iv_broadened"; ``signal_is_current``: ``y`` is that current, so dI/dV is
    computed numerically (the result is then d ln I / d ln V).  ``at``: the sweep value
    chosen for "point" (each spectrum is divided by its value at the nearest measured
    sweep value) and "value" (by its value at ``at``, interpolated linearly between
    the measured points either side).  Returns (values, unit).
    """
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        if method == "none":
            return y, unit
        if method == "mean":
            return y / nanmean(y, axis=-1)[..., None], "a.u."
        if method == "max":
            peak = np.where(np.isfinite(y), np.abs(y), -np.inf).max(axis=-1)
            return y / np.where(np.isfinite(peak), peak, np.nan)[..., None], "a.u."
        if method == "ends":
            finite = np.flatnonzero(np.isfinite(x))
            order = finite[np.argsort(x[finite])]
            k = max(1, round(END_FRACTION * len(order)))
            ends = np.concatenate([order[:k], order[-k:]])
            return y / nanmean(y[..., ends], axis=-1)[..., None], "a.u."
        if method in ("left", "right"):
            # The first measured value from that end (a spectrum may miss its last points).
            finite = np.flatnonzero(np.isfinite(x))
            order = finite[np.argsort(x[finite], kind="stable")]
            values = y[..., order[::-1] if method == "right" else order]
            measured = np.isfinite(values)
            first = np.argmax(measured, axis=-1)[..., None]
            reference = np.take_along_axis(values, first, axis=-1)
            return y / np.where(measured.any(axis=-1)[..., None], reference, np.nan), "a.u."
        if method in NEEDS_POINT:
            target = reference_x(x, method, at)
            if target is None:
                raise ValueError("choose the sweep value to normalise by (click the graph)" if method == "point"
                                 else "type a sweep value within the measured sweep to normalise by")
            if method == "value":
                return y / _value_at(y, x, target), "a.u."
            k = int(np.flatnonzero(x == target)[0])
            return y / y[..., k:k + 1], "a.u."
        if method in NEEDS_CURRENT:
            if current is None:
                raise ValueError("this normalisation needs the current (I) of the spectra")
            current = np.asarray(current, dtype=float)
            didv = derivative(current, x) if signal_is_current else y
            i_over_v = np.where(x != 0, current / x, np.nan)
            if method == "iv_broadened":
                i_over_v = _broadened(i_over_v, x)
            return didv / i_over_v, "a.u."
        if method == "conductance":
            conductance_unit = "S" if (unit, x_unit) == ("A", "V") else f"{unit}/{x_unit}" if unit else ""
            return np.where(x != 0, y / x, np.nan), conductance_unit
        if method == "log":
            magnitude = np.abs(y)
            return np.where(magnitude > 0, np.log10(magnitude), np.nan), ""
    raise ValueError(f"Unknown normalisation {method!r}")


def normalised_name(name: str, method: str) -> str:
    """Name of a normalised signal, e.g. "Current (normalised)", "log₁₀|Current|"."""
    if method == "none":
        return name
    if method == "conductance":
        return f"{name} ÷ V"
    if method == "log":
        return f"log₁₀|{name}|"
    return f"{name} (normalised)"


def _broadened(values: np.ndarray, x: np.ndarray) -> np.ndarray:
    """``values`` averaged along the sweep with weights exp(-|x'-x|/ΔV) (Feenstra), NaN ignored."""
    finite_x = x[np.isfinite(x)]
    width = BROADENING * float(np.ptp(finite_x)) if finite_x.size > 1 else 0.0
    if width <= 0:
        return values
    with np.errstate(invalid="ignore"):
        weights = np.exp(-np.abs(x[:, None] - x[None, :]) / width)  # [target, source]
    weights[~np.isfinite(weights)] = 0.0
    ok = np.isfinite(values)
    n = values.shape[-1]  # (every spectrum as a row of one matrix: one product, much faster than a stack of them)
    total = (np.where(ok, values, 0.0).reshape(-1, n) @ weights.T).reshape(values.shape)
    norm = (ok.reshape(-1, n).astype(float) @ weights.T).reshape(values.shape)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(norm > 0, total / norm, np.nan)
