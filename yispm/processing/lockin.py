# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lock-in calibration of dI/dV signals: the lock-in signal re-gauged as a conductance in siemens (no GUI code).

A lock-in amplifier gives dI/dV in its own units — the volts of its output, the amperes of a demodulated current, an
arbitrary scale —, proportional to the conductance and often with an offset: G = m · L + y0 (in S), L the signal as
recorded.  The windows of curves, images, grids and lines offer it (their "Lock-in calibration" option, off at first);
the factor m and the offset y0 come from one of :data:`METHODS`:

* "integral" — the integral of the signal fitted to the current recorded with it (least squares, linear):
  I(V) = c + y0·V + m·∫L dV, one constant c per spectrum.  Integrating averages the noise of the signal out, where a
  derivative of the current amplifies the current's: the method recommended when the current was recorded.
* "derivative" — the signal fitted to the numerical derivative of the current, its slope over a few points (which
  smooths the current first): dI/dV = y0 + m·L.

  Both fit the offset y0 only when asked: where the conductance changes little, it trades against the factor and a
  little noise moves both a lot (y0 = 0: a lock-in without an offset).
* "setpoint" — the setpoint conductance: the signal at the setpoint bias taken as |I_set / V_set| (an ohmic junction
  there) and every other bias scaled alike, no offset; a map: its mean (at constant current I/V is I_set / V_set
  everywhere).
* "settings" — the lock-in's settings: the current's first harmonic I₁ (the signal in A, or the output in V ×
  sensitivity / full-scale output ÷ the gain of the current amplifier) over the modulation, both as amplitudes
  (0-to-peak): G = I₁ / V_mod — an RMS value is × √2, a peak-to-peak one ÷ 2 (:data:`AMPLITUDES`).
* "factor" — a factor and an offset typed, e.g. those found on spectra measured with the same lock-in settings, for a
  map.

The fits take every spectrum given; windows give the average spectrum of a grid or a line (the model is linear: the
average follows it, with the average constant).
"""

from __future__ import annotations

import dataclasses
import math
import re

import numpy as np

from ..core.units import format_quantity
from .spectra import DIDV_KEYS, interval_derivative, nanmean

# key -> (name in the list, explanation)
METHODS: dict[str, tuple[str, str]] = {
    "integral": ("Integral fitted to the current",
                 "The integral of the signal fitted to the current recorded with it: I(V) = c + y0·V + m·∫signal dV "
                 "(the noise averaged out, not amplified as by a derivative). Recommended when the current was "
                 "recorded"),
    "derivative": ("Fitted to the current's derivative",
                   "The signal fitted to the numerical derivative of the current (its slope over a few points, which "
                   "smooths it): dI/dV = m·signal + y0"),
    "setpoint": ("Setpoint conductance",
                 "The signal at the setpoint bias taken as |I/V| of the setpoint, every other bias scaled alike (an "
                 "ohmic junction at the setpoint); a map: its mean"),
    "settings": ("Lock-in settings",
                 "From the lock-in's settings: the current's first harmonic (the signal in A, or the output in V × "
                 "sensitivity / full-scale output ÷ the amplifier gain) over the modulation amplitude"),
    "factor": ("Factor and offset",
               "A factor (S per unit of the signal) and an offset typed — e.g. those found on spectra measured with "
               "the same lock-in settings"),
}
SPECTRA_METHODS = ("integral", "derivative")  # need spectra against the bias with their current
# 0-to-peak amplitude = value × factor (key -> (name, factor))
AMPLITUDES: dict[str, tuple[str, float]] = {"rms": ("RMS", math.sqrt(2.0)), "peak": ("Amplitude (0-to-peak)", 1.0),
                                            "pp": ("Peak-to-peak", 0.5)}
OUTPUTS = ("rms", "peak")  # the lock-in's output: RMS or amplitude (keys of AMPLITUDES)
DEFAULT_POINTS = 11  # "derivative": the slope over this many points (fewer: the current's noise dominates)


def _slack(x: np.ndarray) -> float:
    """Half the mean step of sweep values ``x``: a bias that much beyond an end is at the end (a value typed as shown,
    −700 µV, for a sweep stored as −0.000699999975)."""
    finite = x[np.isfinite(x)]
    return 0.5 * float(np.ptp(finite)) / max(finite.size - 1, 1) if finite.size else 0.0
_MORE_KEYS = ("conductance", "lia")  # more names of dI/dV signals than the spectra's (DIDV_KEYS), after them


def _plain(name: str) -> str:
    """A channel name for matching: lower case, underscores as spaces ("LI_Demod_1_X" -> "li demod 1 x")."""
    return re.sub(r"[\s_]+", " ", str(name).lower()).strip()


def lockin_channel_names(channels) -> list[str]:
    """Names of the dI/dV signals among ``channels`` that are not conductances yet (unit "S"): lock-in outputs
    ("Lock-in X", "LI Demod 1 X", "LI_Demod_1_X"...) or channels called dI/dV, the most likely first; second harmonics
    ("Lock-in X(2f)", "Lock-in X2": d²I/dV²) left out."""
    names = list(dict.fromkeys(c.name for c in channels if c.unit != "S"))
    plain = {name: _plain(name) for name in names}
    found = dict.fromkeys(name for key in (*DIDV_KEYS, *_MORE_KEYS) for name in names if key in plain[name])
    return [name for name in found if "2f" not in plain[name] and not plain[name].endswith(("x2", "y2"))]


@dataclasses.dataclass
class LockinSettings:
    """What a window's "Lock-in calibration" options say (values in SI; NaN: not given)."""

    method: str = "integral"
    signal: str = ""                                # the channel calibrated
    fit_range: tuple[float, float] | None = None    # fits: the sweep values used (either order, NaN: an open end)
    offset: bool = False                            # fits: with the lock-in's offset y0
    points: int = DEFAULT_POINTS                    # "derivative": the slope over this many points
    setpoint_bias: float = math.nan                 # V
    setpoint_current: float = math.nan              # A
    modulation: float = math.nan                    # V
    modulation_kind: str = "rms"                    # a key of AMPLITUDES
    output_kind: str = "rms"                        # a key of AMPLITUDES (OUTPUTS)
    gain: float = 9.0                               # the current amplifier: 10^gain V/A
    sensitivity: float = 10.0                       # V: the lock-in's full-scale input...
    full_scale: float = 10.0                        # V: ...and output (a digital lock-in: equal)
    factor: float = math.nan                        # "factor": S per unit of the signal
    offset_value: float = 0.0                       # "factor": S

    def to_dict(self) -> dict:
        state = dataclasses.asdict(self)
        state["fit_range"] = [None if math.isnan(v) else v for v in self.fit_range] if self.fit_range else None
        return {key: (None if isinstance(value, float) and math.isnan(value) else value)
                for key, value in state.items()}

    @classmethod
    def from_dict(cls, state: dict) -> LockinSettings:
        settings = cls()
        for field in dataclasses.fields(cls):
            if field.name not in state:
                continue
            value = state[field.name]
            default = getattr(settings, field.name)
            if field.name == "fit_range":
                value = tuple(math.nan if v is None else float(v) for v in value) \
                    if value is not None and len(value) == 2 else None
            elif isinstance(default, bool):
                value = bool(value)
            elif isinstance(default, int):
                value = int(value)
            elif isinstance(default, float):
                value = math.nan if value is None else float(value)
            else:
                value = str(value)
            setattr(settings, field.name, value)
        if settings.method not in METHODS:
            settings.method = cls.method
        return settings


@dataclasses.dataclass(frozen=True)
class Calibration:
    """A signal re-gauged in siemens: G = factor × signal + offset."""

    signal: str
    unit: str           # of the signal as recorded
    method: str
    factor: float       # S per unit of the signal
    offset: float = 0.0  # S
    quality: str = ""   # e.g. "R² = 0.998, 632 points"

    def apply(self, values: np.ndarray) -> np.ndarray:
        values = np.asarray(values, dtype=float)
        return values * self.factor + self.offset if self.offset else values * self.factor

    def factor_text(self) -> str:
        """The factor with its unit, e.g. "2.31 nS/V" (S per unit of the signal)."""
        per = self.unit if self.unit not in ("", "a.u.") else ""
        return f"{format_quantity(self.factor, 'S')}/{per}" if per else f"{format_quantity(self.factor, 'S')} per unit"

    def formula(self) -> str:
        """e.g. "G = 2.31 nS/V × Lock-in X − 12 pS"."""
        text = f"G = {self.factor_text()} × {self.signal}"
        if self.offset:
            text += f" {'−' if self.offset < 0 else '+'} {format_quantity(abs(self.offset), 'S')}"
        return text

    def text(self) -> str:
        """The calibration in the processing bar, e.g. "Lock-in X in siemens (integral fitted to the current:
        G = 2.31 nS/V × Lock-in X)"."""
        return f"{self.signal} in siemens ({METHODS[self.method][0].lower()}: {self.formula()})"


# ------------------------------------------------------------------------------- the fits
def _in_range(x: np.ndarray, fit_range: tuple[float, float] | None) -> np.ndarray:
    ok = np.isfinite(x)
    if fit_range is None or not ok.any():
        return ok
    low, high = fit_range
    if math.isfinite(low) and math.isfinite(high) and low > high:
        low, high = high, low
    slack = _slack(x)  # (an end typed as shown)
    with np.errstate(invalid="ignore"):
        if math.isfinite(low):
            ok &= x >= low - slack
        if math.isfinite(high):
            ok &= x <= high + slack
    return ok


def _sorted_curve(x, signal, current) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A spectrum with its sweep values rising (the points without a sweep value left out)."""
    x, signal = np.asarray(x, dtype=float), np.asarray(signal, dtype=float)
    current = np.asarray(current, dtype=float) if current is not None else np.full(x.shape, np.nan)
    n = min(len(x), len(signal), len(current))
    x, signal, current = x[:n], signal[:n], current[:n]
    keep = np.flatnonzero(np.isfinite(x))
    order = keep[np.argsort(x[keep], kind="stable")]
    return x[order], signal[order], current[order]


def _integral_fit(curves, fit_range, offset: bool) -> tuple[float, float, str]:
    """(m, y0, quality) of I = c + y0·V + m·∫signal dV over ``curves`` (one constant c per spectrum: each spectrum's
    values taken about their mean)."""
    sums = np.zeros(6)  # Σ J'J', Σ J'V', Σ V'V', Σ I'J', Σ I'V', Σ I'I'
    count = 0
    for x, signal, current in curves:
        x, signal, current = _sorted_curve(x, signal, current)
        ok = _in_range(x, fit_range) & np.isfinite(signal) & np.isfinite(current)
        if ok.sum() < 3:
            continue
        v, s, i = x[ok], signal[ok], current[ok]
        j = np.concatenate([[0.0], np.cumsum(0.5 * (s[1:] + s[:-1]) * np.diff(v))])  # ∫ signal dV (trapezoids)
        v, j, i = v - v.mean(), j - j.mean(), i - i.mean()
        sums += [j @ j, j @ v, v @ v, i @ j, i @ v, i @ i]
        count += len(v)
    if count < 3:
        raise ValueError("Too few points with both the signal and the current in the fit range")
    sjj, sjv, svv, sij, siv, sii = sums
    if offset:
        det = sjj * svv - sjv * sjv
        if not det > 1e-12 * sjj * svv:
            raise ValueError("The signal's integral is a straight line in the bias: the factor and the offset cannot "
                             "be told apart (untick Offset, or fit a wider range)")
        m, y0 = (sij * svv - siv * sjv) / det, (siv * sjj - sij * sjv) / det
    else:
        if not sjj > 0:
            raise ValueError("The signal is flat: nothing to fit")
        m, y0 = sij / sjj, 0.0
    residual = sii - 2 * m * sij - 2 * y0 * siv + m * m * sjj + 2 * m * y0 * sjv + y0 * y0 * svv
    quality = f"R² = {1 - residual / sii:.4f}, {count} points" if sii > 0 else f"{count} points"
    return float(m), float(y0), quality


def _derivative_fit(curves, fit_range, offset: bool, points: int) -> tuple[float, float, str]:
    """(m, y0, quality) of dI/dV = m·signal + y0, dI/dV the slope of the current over ``points`` points."""
    sums = np.zeros(5)  # Σ L, Σ LL, Σ D, Σ DL, Σ DD
    count = 0
    for x, signal, current in curves:
        x, signal, current = _sorted_curve(x, signal, current)
        width = min(max(3, int(points) | 1), len(x) if len(x) % 2 else len(x) - 1)  # (odd, within the curve)
        if width < 3 or np.isfinite(current).sum() < 3:
            continue
        slope = interval_derivative(current, x, width)
        ok =_in_range(x, fit_range) & np.isfinite(signal) & np.isfinite(slope)
        s, d = signal[ok], slope[ok]
        sums += [s.sum(), s @ s, d.sum(), d @ s, d @ d]
        count += len(s)
    if count < 3:
        raise ValueError("Too few points with both the signal and the current in the fit range")
    sl, sll, sd, sdl, sdd = sums
    if offset:
        det = count * sll - sl * sl
        if not det > 1e-12 * count * sll:
            raise ValueError("The signal is flat: nothing to fit")
        m = (count * sdl - sl * sd) / det
        y0 = (sd - m * sl) / count
    else:
        if not sll > 0:
            raise ValueError("The signal is zero: nothing to fit")
        m, y0 = sdl / sll, 0.0
    residual = sdd - 2 * m * sdl - 2 * y0 * sd + m * m * sll + 2 * m * y0 * sl + y0 * y0 * count
    total = sdd - sd * sd / count
    quality = f"R² = {1 - residual / total:.4f}, {count} points" if total > 0 else f"{count} points"
    return float(m), float(y0), quality


def signal_at(curves, bias: float) -> float:
    """The mean of the signal of ``curves`` (sweep values, signal, current) at ``bias`` (interpolated, over the
    spectra that reach it); NaN if none does."""
    values = []
    for x, signal, current in curves:
        x, signal, _current = _sorted_curve(x, signal, current)
        ok = np.isfinite(signal)
        if ok.sum() < 2:
            continue
        xs, ys = x[ok], signal[ok]
        slack = _slack(x)  # (the ends themselves: −700 µV typed, −0.000699999975 measured)
        if xs[0] - slack <= bias <= xs[-1] + slack:
            values.append(float(np.interp(min(max(bias, xs[0]), xs[-1]), xs, ys)))
    return float(np.mean(values)) if values else math.nan


def setpoint_from_curves(curves) -> tuple[float, float]:
    """(bias, current) of the setpoint where the file does not give it: the first point of the first spectrum that has
    its current — a spectrum starts where the feedback left the tip —; (NaN, NaN) without one.  ``curves``: (bias
    values in the order measured, signal, current or None)."""
    for x, _signal, current in curves:
        if current is None:
            continue
        x, current = np.asarray(x, dtype=float), np.asarray(current, dtype=float)
        ok = np.flatnonzero(np.isfinite(x[:len(current)]) & np.isfinite(current[:len(x)]))
        if ok.size:
            return float(x[ok[0]]), float(current[ok[0]])
    return math.nan, math.nan


def setpoint_conductance(settings: LockinSettings) -> float:
    """|I_set / V_set| (S) of the settings; raises ValueError without a usable setpoint."""
    bias, current = settings.setpoint_bias, settings.setpoint_current
    if not (math.isfinite(bias) and math.isfinite(current)):
        raise ValueError("Give the setpoint bias (V) and current (A)")
    if bias == 0 or current == 0:
        raise ValueError("The setpoint bias and current must not be 0")
    return abs(current / bias)


# ---------------------------------------------------------------------------- the calibration
def find_calibration(settings: LockinSettings, unit: str, curves: list | None = None,
                     values: np.ndarray | None = None) -> Calibration:
    """The calibration of the signal ``settings.signal`` (recorded in ``unit``) by ``settings.method``, from ``curves``
    — spectra as recorded, a list of (bias values in V, signal, current in A or None) — or, for a map, its ``values``.
    Raises ValueError, saying what is missing, when it cannot be found."""
    method = settings.method
    make = lambda m, y0=0.0, quality="": Calibration(signal=settings.signal, unit=unit, method=method,  # noqa: E731
                                                     factor=m, offset=y0, quality=quality)
    if method in SPECTRA_METHODS:
        if not curves or all(c[2] is None for c in curves):
            raise ValueError("This method needs spectra against the bias with their current")
        curves = [c for c in curves if c[2] is not None]
        if method == "integral":
            return make(*_integral_fit(curves, settings.fit_range, settings.offset))
        return make(*_derivative_fit(curves, settings.fit_range, settings.offset, settings.points))
    if method == "setpoint":
        conductance = setpoint_conductance(settings)
        if curves:
            reference = signal_at(curves, settings.setpoint_bias)
            if not math.isfinite(reference):
                raise ValueError(f"The setpoint bias ({format_quantity(settings.setpoint_bias, 'V')}) is outside the "
                                 "measured bias range")
            where = f"the signal at {format_quantity(settings.setpoint_bias, 'V')}"
        else:
            finite = np.asarray(values, dtype=float) if values is not None else np.zeros(0)
            finite = finite[np.isfinite(finite)]
            if not finite.size:
                raise ValueError("No value to calibrate")
            reference, where = float(finite.mean()), "the mean of the map"
        if reference == 0:
            raise ValueError(f"{where[0].upper()}{where[1:]} is 0: no factor")
        return make(conductance / reference, 0.0, f"{where} = {format_quantity(conductance, 'S')}")
    if method == "settings":
        modulation = settings.modulation
        if not (math.isfinite(modulation) and modulation > 0):
            raise ValueError("Give the modulation amplitude")
        peak = modulation * AMPLITUDES[settings.modulation_kind][1]
        first_harmonic = AMPLITUDES[settings.output_kind][1]  # (the signal's amplitude per unit of its reading)
        if unit != "A":  # the lock-in's output (in V): its input in V, then the current through the amplifier
            if not (math.isfinite(settings.gain) and settings.full_scale > 0 and settings.sensitivity > 0):
                raise ValueError("Give the amplifier gain, the sensitivity and the full-scale output")
            first_harmonic *= settings.sensitivity / settings.full_scale / 10.0 ** settings.gain
        return make(first_harmonic / peak)
    if method == "factor":
        if not (math.isfinite(settings.factor) and settings.factor != 0):
            raise ValueError("Give the factor (S per unit of the signal)")
        return make(settings.factor, settings.offset_value if math.isfinite(settings.offset_value) else 0.0)
    raise ValueError(f"Unknown calibration method {method!r}")


def setpoint_check(calibration: Calibration, settings: LockinSettings, curves: list | None = None,
                   values: np.ndarray | None = None) -> str:
    """The order-of-magnitude check of a calibration: |I/V| of the setpoint beside the calibrated signal there (a map:
    its mean), e.g. "At the setpoint (300 mV): |I/V| = 1 nS, dI/dV = 0.97 nS"; "" without a setpoint, or for the
    setpoint method (equal by construction)."""
    if calibration.method == "setpoint":
        return ""
    try:
        conductance = setpoint_conductance(settings)
    except ValueError:
        return ""
    if curves:
        reference = signal_at(curves, settings.setpoint_bias)
        what = "dI/dV"
    elif values is not None:
        finite = np.asarray(values, dtype=float)
        finite = finite[np.isfinite(finite)]
        reference, what = (float(finite.mean()) if finite.size else math.nan), "mean dI/dV"
    else:
        return ""
    if not math.isfinite(reference):
        return ""
    calibrated = float(calibration.apply(np.array([reference]))[0])
    return (f"At the setpoint ({format_quantity(settings.setpoint_bias, 'V')}): |I/V| = "
            f"{format_quantity(conductance, 'S')}, {what} = {format_quantity(calibrated, 'S')}")


def mean_spectra(data: np.ndarray) -> np.ndarray:
    """The average spectrum of spectra ``data`` (..., sweep) — those of a grid or a line —, NaN left out."""
    data = np.asarray(data, dtype=float)
    return nanmean(data.reshape(-1, data.shape[-1]), axis=0)
