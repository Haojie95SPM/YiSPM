# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Kelvin probe force spectroscopy (Advanced process ▸ KPFM analysis), no GUI code.

The electrostatic force between tip and sample — a capacitor C(z) at the bias V — shifts the frequency of an FM-AFM
cantilever (resonance f0, spring constant k) by a parabola in the bias; for a small amplitude

    Δf(V) = −(f0/(4k))·∂²C/∂z²·(V − V*)² + Δf*,

whose vertex V* is the bias compensating the contact potential difference: V_CPD = V* with the bias applied to the
sample, −V* with the bias applied to the tip (Nonnenmacher et al., Appl. Phys. Lett. 58, 2921 (1991); Gross et al.,
Science 324, 1428 (2009); Mohn et al., Nat. Nanotechnol. 7, 227 (2012)).  Each Δf(V) curve is fitted by
Δf = c0 + c1·V + c2·V² (linear least squares, the bias centred and scaled; vectorised over the spectra of a grid):
V* = −c1/(2c2), Δf* = c0 − c1²/(4c2), their standard errors from the covariance of the coefficients, R²; with f0 and
k, ∂²C/∂z² = −4k·c2/f0.  A parabola opening upwards (c2 > 0), too few points or a vertex outside the bias range are
flagged.
"""

from __future__ import annotations

import dataclasses
import math
import re

import numpy as np

BIAS_ON = {"sample": "Sample (V_CPD = V*)", "tip": "Tip (V_CPD = −V*)"}
FORMULA = "Δf(V) = c0 + c1·V + c2·V² = −(f0/(4k))·∂²C/∂z²·(V − V*)² + Δf*,  V* = −c1/(2c2)"
LATEX = (r"\Delta f(V) = -\dfrac{f_{0}}{4k}\,\dfrac{\partial^{2}C}{\partial z^{2}}\left(V - V^{*}\right)^{2} + "
         r"\Delta f^{*},\qquad V_{CPD} = \pm V^{*}")
REFERENCES = ("Nonnenmacher, O'Boyle & Wickramasinghe, Appl. Phys. Lett. 58, 2921 (1991); Gross et al., Science 324, "
              "1428 (2009); Mohn et al., Nat. Nanotechnol. 7, 227 (2012)")


@dataclasses.dataclass
class ParabolaFits:
    """The parabolas of several Δf(V) curves (arrays, one value per curve): the vertex V* (V) and its standard error,
    Δf* (Hz) at the vertex, the curvature c2 (Hz/V²), R², the points fitted and a status ("ok", or what is wrong);
    ``coefficients`` (curves × 3): c0, c1, c2."""

    vertex: np.ndarray
    vertex_error: np.ndarray
    top: np.ndarray
    curvature: np.ndarray
    r2: np.ndarray
    points: np.ndarray
    status: list[str]
    coefficients: np.ndarray

    def vcpd(self, bias_on: str = "sample") -> np.ndarray:
        """V_CPD: V* with the bias on the sample, −V* with the bias on the tip."""
        return self.vertex if bias_on == "sample" else -self.vertex

    def capacitance(self, f0: float, k: float) -> np.ndarray:
        """∂²C/∂z² (F/m²) of the curvature (small amplitude): −4k·c2/f0."""
        return -4 * k * self.curvature / f0 if f0 > 0 and k > 0 else np.full(self.curvature.shape, np.nan)

    def __len__(self) -> int:
        return self.vertex.size


def fit_parabolas(v, spectra, low: float | None = None, high: float | None = None) -> ParabolaFits:
    """The parabola of each spectrum (rows of ``spectra``, against the biases ``v``), over ``low`` … ``high`` (None:
    the whole sweep); NaN points left out."""
    v = np.asarray(v, dtype=float)
    y = np.atleast_2d(np.asarray(spectra, dtype=float))
    if y.shape[-1] != v.size:
        raise ValueError("The spectra and the bias values do not match")
    inside = np.isfinite(v) & (v >= (low if low is not None else -np.inf)) & (v <= (high if high is not None
                                                                                     else np.inf))
    mask = np.isfinite(y) & inside[np.newaxis, :]
    if not inside.any():
        raise ValueError("No bias value in the range fitted")
    middle = 0.5 * (np.nanmin(v[inside]) + np.nanmax(v[inside]))
    half = 0.5 * (np.nanmax(v[inside]) - np.nanmin(v[inside])) or 1.0
    u = np.where(inside, (v - middle) / half, 0.0)                    # (centred and scaled: well conditioned)
    w = mask.astype(float)
    yw = np.where(mask, y, 0.0)
    powers = [w @ u ** p for p in range(5)]                          # Σ u^p over each spectrum's points
    normal = np.stack([np.stack([powers[i + j] for j in range(3)], axis=-1) for i in range(3)], axis=-2)
    rhs = np.stack([(yw * u ** p).sum(axis=1) for p in range(3)], axis=-1)
    count = mask.sum(axis=1)
    usable = (count >= 4) & (np.abs(np.linalg.det(normal)) > 1e-12 * np.maximum(powers[0], 1.0) ** 3)
    b = np.full((y.shape[0], 3), np.nan)
    inverse = np.full((y.shape[0], 3, 3), np.nan)
    if usable.any():
        inverse[usable] = np.linalg.inv(normal[usable])
        b[usable] = np.einsum("nij,nj->ni", inverse[usable], rhs[usable])
    fitted = b[:, :1] + b[:, 1:2] * u + b[:, 2:3] * u * u
    residual = np.where(mask, y - fitted, 0.0)
    rss = (residual ** 2).sum(axis=1)
    mean = np.where(count > 0, yw.sum(axis=1) / np.maximum(count, 1), np.nan)
    tss = (np.where(mask, y - mean[:, np.newaxis], 0.0) ** 2).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        sigma2 = rss / np.maximum(count - 3, 1)
        b0, b1, b2 = b[:, 0], b[:, 1], b[:, 2]
        vertex = middle - half * b1 / (2 * b2)
        top = b0 - b1 * b1 / (4 * b2)
        gradient = np.stack([np.zeros_like(b1), -half / (2 * b2), half * b1 / (2 * b2 * b2)], axis=-1)
        variance = sigma2 * np.einsum("ni,nij,nj->n", gradient, inverse, gradient)
        vertex_error = np.sqrt(np.clip(variance, 0.0, None))
        r2 = np.where(tss > 0, 1 - rss / tss, np.nan)
        c2 = b2 / half ** 2
        c1 = b1 / half - 2 * b2 * middle / half ** 2
        c0 = b0 - b1 * middle / half + b2 * middle ** 2 / half ** 2
    vmin, vmax = float(np.nanmin(v[inside])), float(np.nanmax(v[inside]))
    status = []
    for n in range(y.shape[0]):
        if not usable[n]:
            status.append("too few points")
        elif not math.isfinite(vertex[n]) or b2[n] == 0:
            status.append("no curvature")
        elif b2[n] > 0:
            status.append("opens upwards (c2 > 0)")
        elif not vmin <= vertex[n] <= vmax:
            status.append("vertex outside the range")
        else:
            status.append("ok")
    return ParabolaFits(vertex, vertex_error, top, c2, r2, count, status, np.stack([c0, c1, c2], axis=-1))


def fit_curves(curves: list[tuple[np.ndarray, np.ndarray]], low: float | None = None,
               high: float | None = None) -> ParabolaFits:
    """The parabolas of curves of their own bias axes ((x, y) each)."""
    fits = [fit_parabolas(x, y, low, high) for x, y in curves]
    if not fits:
        raise ValueError("No curve to fit")
    return ParabolaFits(*(np.concatenate([getattr(f, name) for f in fits]) for name in
                          ("vertex", "vertex_error", "top", "curvature", "r2", "points")),
                        [s for f in fits for s in f.status], np.concatenate([f.coefficients for f in fits]))


def parabola(coefficients, v) -> np.ndarray:
    """c0 + c1·V + c2·V² at the biases v."""
    c0, c1, c2 = coefficients
    v = np.asarray(v, dtype=float)
    return c0 + c1 * v + c2 * v * v


def arrange(values, columns: int) -> np.ndarray:
    """Values (one per curve, in order) as a map of ``columns`` columns, filled row by row from the top left (NaN
    where there is no curve)."""
    values = np.asarray(values, dtype=float).ravel()
    columns = max(1, min(int(columns), values.size or 1))
    rows = int(math.ceil(values.size / columns)) if values.size else 1
    out = np.full(rows * columns, np.nan)
    out[:values.size] = values
    return out.reshape(rows, columns)


def statistics(values) -> dict[str, float]:
    """Mean, standard deviation, minimum and maximum of the finite values, and their count."""
    values = np.asarray(values, dtype=float)
    finite = values[np.isfinite(values)]
    if not finite.size:
        return {"count": 0, "mean": math.nan, "std": math.nan, "min": math.nan, "max": math.nan}
    return {"count": int(finite.size), "mean": float(finite.mean()), "std": float(finite.std(ddof=1)) if finite.size > 1
            else 0.0, "min": float(finite.min()), "max": float(finite.max())}


# ------------------------------------------------------------------ forward and backward sweeps
_DIRECTION = re.compile(r"\s*[\(\[]?\b(forward|backward|fwd|bwd)\b[\)\]]?", re.IGNORECASE)


def direction_of(name: str) -> str:
    """"backward", "forward" or "" (none written) of a curve's name ("Freq. Shift (backward)", "… [bwd]"...)."""
    found = [m.group(1).lower() for m in _DIRECTION.finditer(name)]
    if any(word in ("backward", "bwd") for word in found):
        return "backward"
    return "forward" if found else ""


def direction_pairs(names: list[str]) -> list[tuple[int, int]]:
    """(forward, backward) indices of the curves measured both ways — names alike but for their sweep direction
    ("Freq. Shift (forward)" and "Freq. Shift (backward)", "Δf" and "Δf [bwd]"...) —, in the order of the forward
    ones; each backward curve paired once."""
    base = [_DIRECTION.sub("", name).strip().lower() for name in names]
    pairs, used = [], set()
    for i, name in enumerate(names):
        if direction_of(name) == "backward":
            continue
        j = next((j for j, other in enumerate(names) if j not in used and j != i
                  and direction_of(other) == "backward" and base[j] == base[i]), None)
        if j is not None:
            pairs.append((i, j))
            used.add(j)
    return pairs


# ------------------------------------------------------------------ charging steps
STEP_THRESHOLD = 6.0  # a step: a jump of Δf between two points larger than this many times their noise


@dataclasses.dataclass
class Step:
    """A charging step of a Δf(V) curve: the bias between the two points (V), the jump of Δf beyond the parabola's own
    change (Hz), and its place (between the points ``index`` and ``index`` + 1, the bias ascending)."""

    bias: float
    jump: float
    index: int


@dataclasses.dataclass
class Branch:
    """The part of a Δf(V) curve between two steps (one charge state): its biases (V) and its own parabola (None: fewer
    than 5 points)."""

    low: float
    high: float
    fit: ParabolaFits | None


def _sorted(v, df, low: float | None, high: float | None) -> tuple[np.ndarray, np.ndarray]:
    v, df = np.asarray(v, dtype=float), np.asarray(df, dtype=float)
    keep = np.isfinite(v) & np.isfinite(df) & (v >= (low if low is not None else -np.inf)) & \
        (v <= (high if high is not None else np.inf))
    order = np.argsort(v[keep], kind="stable")
    return v[keep][order], df[keep][order]


def find_steps(v, df, threshold: float = STEP_THRESHOLD, low: float | None = None,
               high: float | None = None) -> list[Step]:
    """The charging steps of a Δf(V) curve (e.g. Gross et al., Science 324, 1428 (2009); Steurer et al., Phys. Rev. Lett.
    114, 036801 (2015); Fatayer et al., Nat. Nanotechnol. 13, 376 (2018)) — an electron hopping between the tip and an
    adsorbate or a quantum dot changes Δf at once: where Δf jumps between two neighbouring points (the bias ascending)
    by more than ``threshold`` times the noise of the differences (their median absolute deviation), the parabola's own
    change left aside (the differences less their running median over 7); at most one step in 3 points."""
    v, df = _sorted(v, df, low, high)
    if v.size < 8:
        return []
    from scipy.ndimage import median_filter

    d = np.diff(df)
    r = d - median_filter(d, size=7, mode="nearest")
    noise = 1.4826 * float(np.median(np.abs(r - np.median(r))))
    noise = max(noise, 1e-9 * float(np.max(np.abs(df))))  # (a curve without noise: still a scale)
    large = np.flatnonzero(np.abs(r) > threshold * noise)
    chosen: list[int] = []
    for i in sorted(large, key=lambda k: -abs(r[k])):
        if all(abs(i - j) >= 3 for j in chosen):
            chosen.append(int(i))
    return [Step(float((v[i] + v[i + 1]) / 2), float(r[i]), i) for i in sorted(chosen)]


def fit_branches(v, df, steps: list[Step], low: float | None = None, high: float | None = None) -> list[Branch]:
    """The curve cut at its ``steps`` (:func:`find_steps`, with the same range): each part — one charge state — fitted
    by its own parabola (at least 5 points)."""
    v, df = _sorted(v, df, low, high)
    edges = [0] + [s.index + 1 for s in steps] + [v.size]
    branches = []
    for start, end in zip(edges[:-1], edges[1:]):
        if end <= start:
            continue
        fit = None
        if end - start >= 5:
            try:
                fit = fit_parabolas(v[start:end], df[start:end])
            except ValueError:
                fit = None
        branches.append(Branch(float(v[start]), float(v[end - 1]), fit))
    return branches
