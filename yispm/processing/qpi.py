# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Quasiparticle interference (Advanced process ▸ QPI data analysis), no GUI code.

dI/dV maps measured one bias at a time — one image each, its bias read from its header (:func:`map_bias`) — or the
maps of a grid spectroscopy become one stack: the signal against x, y and the energy (:func:`map_stack`,
:func:`grid_stack`), a :class:`~yispm.core.data.GridData` whose sweep is the energy (E − E_F = e·V with the bias on
the sample, −e·V with the bias on the tip, or the bias itself: :data:`ENERGY_AXES`).  Its maps Fourier transformed
one by one (:func:`qpi_transform`) make the QPI stack: the amplitude against qx, qy and the energy, the analogue of
ARPES data.  A line through either (:func:`line_cut`) gives the signal against the place along it and the energy:
the dispersion E(q) — or E(r) in real space —, as an ARPES cut (:func:`cut_dataset`: a line spectroscopy).

Conventions (as :mod:`.fourier2d`'s):

* maps and stacks have their first row on top; the transform of a map is made with its rows from the bottom
  (qy up, as qx to the right), q = 0 at index n // 2 of each axis counted from the bottom row and the left column;
* a q-space stack's frame is centred on q = 0: ``x_offset``, ``y_offset`` are the q of the frame's centre (half a
  pixel off 0 for an even number of pixels), ``xy_unit`` "1/Å" or "1/nm" (pixels: "1/px"), ``angle`` 0 (the axes
  of the maps' own frame);
* q = 2π/λ by default (:data:`.fourier2d.K_CONVENTIONS`).
"""

from __future__ import annotations

import dataclasses
import math
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ..core.data import Axis, Channel, GridData, ImageData
from ..core.units import format_quantity, parse_unit
from . import geometry
from .fourier2d import FFT_WINDOWS, K_CONVENTIONS, normalized, window_array
from .gate import filename_tokens
from .image import subtract_fit2, subtract_plane
from .spectra import DIDV_KEYS, nanmean

STACK_FORMAT = "QPI dI/dV maps"            # source_format of a stack of maps: opened in a QPI window
TRANSFORM_FORMAT = "QPI Fourier transform"  # of its Fourier transform: a QPI window in q-space
CUT_FORMAT = "QPI line cut"                 # of a cut through either: a dispersion window
# key -> (name in the list, name of the energy axis, its unit, energy per volt of bias)
ENERGY_AXES: dict[str, tuple[str, str, str, float]] = {
    "sample": ("E − E_F = e·V (bias applied to the sample)", "E − E_F", "eV", 1.0),
    "tip": ("E − E_F = −e·V (bias applied to the tip)", "E − E_F", "eV", -1.0),
    "bias": ("Bias (as measured)", "Bias", "V", 1.0),
}
SAME_BIAS = 1e-6       # V: maps whose biases differ by less are one energy (averaged)
SIZE_TOLERANCE = 0.02  # maps whose frames differ by more than this share in size are not of one area
MAX_ROWS = 2000        # uneven energies drawn as rows of an even grid: at most this many
# More names of dI/dV signals than the spectra's (:data:`.spectra.DIDV_KEYS`), after them
_MORE_DIDV_KEYS = ("conductance", "lia")
_TOPOGRAPHY = ("z", "topography", "topo", "height")


# ------------------------------------------------------------------------- what a map is
def _plain(name: str) -> str:
    """A channel name for matching: lower case, underscores as spaces ("LI_Demod_1_X" -> "li demod 1 x")."""
    return re.sub(r"[\s_]+", " ", str(name).lower()).strip()


def didv_map_channel(channels) -> str | None:
    """The name of the dI/dV signal among the channels of a map — a lock-in output ("LI_Demod_1_X" /
    "LI Demod 1 X", "Lock-in X"), a channel called dI/dV... —, the in-phase (X) output of the
    first lock-in first, the first harmonic before the second ("Lock-in X" before "Lock-in X(2f)"); None without
    one."""
    names = list(dict.fromkeys(c.name for c in channels))
    plain = {name: _plain(name) for name in names}
    for key in (*DIDV_KEYS, *_MORE_DIDV_KEYS):
        found = [name for name in names if key in plain[name]]
        if found:
            exact = [name for name in found if plain[name] == key]
            first = [name for name in found if "2f" not in plain[name] and not plain[name].endswith("x2")]
            return (exact or first or found)[0]
    return None


def bias_from_filename(name: str) -> float | None:
    """The bias written in a file name with its unit, in V ("map_-50mV_003.sxm" -> −0.05, "dIdV 0.3V" -> 0.3): the last
    number followed by a voltage unit; None without one (a number alone may be a counter)."""
    tokens = [t for t in filename_tokens(Path(name).stem) if t["unit"]]
    return float(tokens[-1]["value"]) if tokens else None


def map_bias(dataset) -> tuple[float | None, str]:
    """The bias (V) a map was measured at and where it was found: its header ("header": every reader gives it as
    ``info["Bias"]``), else its file name ("file name", :func:`bias_from_filename`); (None, "") without one."""
    value = (dataset.info or {}).get("Bias")
    if isinstance(value, (tuple, list)) and len(value) == 2:
        try:
            number = float(value[0])
        except (TypeError, ValueError):
            number = math.nan
        scale, base = parse_unit(str(value[1]))
        if math.isfinite(number) and base in ("V", ""):
            return number * scale, "header"
    for name in (Path(str(dataset.source_path)).name, dataset.name):
        bias = bias_from_filename(name) if name else None
        if bias is not None:
            return bias, "file name"
    return None, ""


def is_topography(name: str) -> bool:
    """A channel name of a topography (Z, Topography, Topo, Height)."""
    return _plain(name) in _TOPOGRAPHY


def topography_channel(dataset: ImageData):
    """The topography recorded with a map (Z, Topography... in m), the forward one first; None without one."""
    found = [c for c in dataset.channels if is_topography(c.name) and parse_unit(c.unit)[1] == "m"]
    found.sort(key=lambda c: c.direction != "forward")
    return found[0] if found else None


def energy_values(bias: np.ndarray, energy: str) -> np.ndarray:
    """The energies of biases (V) on the energy axis ``energy`` (:data:`ENERGY_AXES`)."""
    return np.asarray(bias, dtype=float) * ENERGY_AXES[energy][3]


def _energy_text(values: np.ndarray, name: str, unit: str) -> str:
    values = np.sort(np.asarray(values, dtype=float))
    step = np.diff(values)
    even = step.size == 0 or np.allclose(step, step.mean(), rtol=1e-3)
    return (f"{format_quantity(values[0], unit, 5)} … {format_quantity(values[-1], unit, 5)} ({len(values)} values"
            + (")" if even else ", uneven steps)"))


# ------------------------------------------------------------------------------ the stacks
def map_stack(maps: list[np.ndarray], biases: list[float], frames: list[ImageData], signal: tuple[str, str],
              energy: str = "sample", name: str = "QPI maps", topography: bool = True,
              extra: list[tuple[str, str, list[np.ndarray]]] | None = None) -> GridData:
    """The dI/dV ``maps`` (first row on top), measured at ``biases`` (V), as one stack against x, y and the energy
    (:data:`ENERGY_AXES` ``energy``), the energies ascending.  ``frames``: the image each map comes from (its frame,
    name, file); ``signal``: (name, unit) of the maps.  Maps of another number of pixels than most of them are
    resampled to it; maps at the same bias averaged.  ``topography``: the first map's topography (when its file has
    one) kept with the stack; ``extra``: more channels, (name, unit, one image per map) — e.g. the topography recorded
    with each map, the reference of the drift correction.  ValueError if they cannot make one (fewer than two, a bias
    missing, frames of different sizes)."""
    if not (len(maps) == len(biases) == len(frames)):
        raise ValueError("One bias and one image per map are needed")
    if any(len(images) != len(maps) for _name, _unit, images in extra or []):
        raise ValueError("One image per map is needed in every channel")
    if len(maps) < 2:
        raise ValueError("Select at least two dI/dV maps")
    biases = [float(b) if b is not None else math.nan for b in biases]
    missing = [f.name for f, b in zip(frames, biases) if not math.isfinite(b)]
    if missing:
        raise ValueError(f"No bias for {', '.join(missing[:4])}{' …' if len(missing) > 4 else ''}: type it in")
    if energy not in ENERGY_AXES:
        raise ValueError(f"Unknown energy axis {energy!r}")
    arrays = [np.asarray(m, dtype=float) for m in maps]
    if any(a.ndim != 2 or min(a.shape) < 2 for a in arrays):
        raise ValueError("Every map must be an image of at least 2 × 2 pixels")
    shape = Counter(a.shape for a in arrays).most_common(1)[0][0]
    reference = next(f for f, a in zip(frames, arrays) if a.shape == shape)
    notes = []
    resampled = [f.name for f, a in zip(frames, arrays) if a.shape != shape]

    def same_shape(images: list[np.ndarray]) -> list[np.ndarray]:
        images = [np.asarray(a, dtype=float) for a in images]
        return [a if a.shape == shape else geometry.redimension(a, *shape) for a in images]

    if resampled:
        notes.append(f"{len(resampled)} map(s) resampled to {shape[1]}×{shape[0]} pixels")
    arrays = same_shape(arrays)
    extra = [(name_, unit_, same_shape(images)) for name_, unit_, images in extra or []]
    sized = reference.x_size > 0 and reference.y_size > 0 and not reference.axes
    if sized:
        other = [f.name for f in frames if not (f.x_size > 0 and f.y_size > 0) or f.xy_unit != reference.xy_unit
                 or abs(f.x_size - reference.x_size) > SIZE_TOLERANCE * reference.x_size
                 or abs(f.y_size - reference.y_size) > SIZE_TOLERANCE * reference.y_size]
        if other:
            raise ValueError(f"The maps are not all of one area: {', '.join(other[:4])}"
                             f"{' …' if len(other) > 4 else ''} not {format_quantity(reference.x_size, reference.xy_unit, 3)}"
                             f" × {format_quantity(reference.y_size, reference.xy_unit, 3)} as {reference.name}")
    bias = np.asarray(biases, dtype=float)
    order = np.argsort(energy_values(bias, energy), kind="stable")
    groups: list[list[int]] = []
    for index in order:
        if groups and abs(bias[index] - bias[groups[-1][0]]) <= SAME_BIAS:
            groups[-1].append(int(index))
        else:
            groups.append([int(index)])
    if len(groups) < 2:
        raise ValueError("At least two different biases are needed")
    replicates = sum(len(g) - 1 for g in groups)
    if replicates:
        notes.append(f"{replicates} map(s) at a bias measured before: averaged with it")
    def stacked(images: list[np.ndarray]) -> np.ndarray:
        return np.stack([nanmean(np.stack([images[i] for i in g]), axis=0) for g in groups], axis=2)

    cube = stacked(arrays)
    group_bias = np.array([float(np.mean(bias[g])) for g in groups])
    _label, axis_name, axis_unit, _factor = ENERGY_AXES[energy]
    energies = energy_values(group_bias, energy)
    info = {"QPI maps of": f"{len(maps)} maps", "Signal": f"{signal[0]} ({signal[1]})" if signal[1] else signal[0],
            "Folder": str(Path(reference.source_path).parent), "Energy axis": ENERGY_AXES[energy][0],
            axis_name: _energy_text(energies, axis_name, axis_unit)}
    for k, note in enumerate(notes, start=1):
        info[f"Note {k}"] = note
    metadata = {STACK_FORMAT: {"Maps": [frames[i].name for g in groups for i in g],
                               "Files": [str(frames[i].source_path) for g in groups for i in g],
                               "Bias (V)": [float(bias[i]) for g in groups for i in g],
                               "Maps per energy": [len(g) for g in groups], "Energy axis": energy}}
    topo = None
    channel = topography_channel(reference) if topography else None
    if channel is not None:
        topo = dataclasses.replace(reference, name=f"{reference.name} (topography)", channels=[channel])
    channels = [Channel(name=signal[0], unit=signal[1], data=cube, meta={"Maps": f"{len(maps)} dI/dV maps, one per bias"})]
    channels += [Channel(name=name_, unit=unit_, data=stacked(images), meta={"Maps": "recorded with each map"})
                 for name_, unit_, images in extra if name_ != signal[0]]
    return GridData(name=name, source_path=Path(reference.source_path), source_format=STACK_FORMAT,
                    channels=channels,
                    metadata=metadata, info=info, sweep=Axis(name=axis_name, unit=axis_unit, values=energies),
                    x_size=reference.x_size if sized else 0.0, y_size=reference.y_size if sized else 0.0,
                    x_offset=reference.x_offset, y_offset=reference.y_offset, angle=reference.angle,
                    xy_unit=reference.xy_unit if sized else "px", topography=topo)


def grid_stack(grid: GridData, cube: np.ndarray, sweep: np.ndarray, signal: tuple[str, str], energy: str = "sample",
               name: str | None = None, processing: str = "") -> GridData:
    """The maps of a grid spectroscopy as a QPI stack: ``cube`` (rows from the top × columns × sweep), its signal
    measured at ``sweep`` (the bias, V) — the grid's signal as shown, e.g. after a derivative or a normalisation
    (``processing``) —, the energies ascending.  A sweep that is not a bias stays as it is."""
    cube = np.asarray(cube, dtype=float)
    sweep = np.asarray(sweep, dtype=float)
    if cube.ndim != 3 or cube.shape[2] != len(sweep):
        raise ValueError("The maps and the sweep values do not match")
    if cube.shape[0] < 2 or cube.shape[1] < 2:
        raise ValueError("The grid has too few points for maps (at least 2 × 2 are needed)")
    if len(sweep) < 2:
        raise ValueError("The grid needs at least two sweep values")
    scale, base = parse_unit(grid.sweep.unit)
    notes = []
    if base == "V":
        axis_name, axis_unit = ENERGY_AXES[energy][1:3]
        values = energy_values(sweep * scale, energy)
    else:
        axis_name, axis_unit, values, energy = grid.sweep.name, grid.sweep.unit, sweep, "bias"
        notes.append(f"the sweep ({grid.sweep.name}) is not a bias: kept as it is")
    order = np.argsort(values, kind="stable")
    info = {**{k: v for k, v in grid.info.items() if not k.startswith("Note")}, "QPI maps of": grid.name,
            "Signal": f"{signal[0]} ({signal[1]})" if signal[1] else signal[0],
            "Energy axis": ENERGY_AXES[energy][0], axis_name: _energy_text(values, axis_name, axis_unit)}
    if processing:
        info["Processing"] = processing
    for k, note in enumerate(notes, start=1):
        info[f"Note {k}"] = note
    channel = Channel(name=signal[0], unit=signal[1], data=np.ascontiguousarray(cube[:, :, order]),
                      meta={"Maps": f"grid spectroscopy {grid.name}", **({"Processing": processing} if processing
                                                                          else {})})
    metadata = {**(grid.metadata or {}), STACK_FORMAT: {"Grid": grid.name, "Energy axis": energy}}
    return dataclasses.replace(grid, name=name or f"{grid.name} (QPI maps)", source_format=STACK_FORMAT,
                               channels=[channel], metadata=metadata, info=info, parameters=[],
                               sweep=Axis(name=axis_name, unit=axis_unit, values=values[order]))


def is_qpi_transform(dataset) -> bool:
    """A QPI stack in q-space (:func:`qpi_transform`, or a window made of one: zoom, saved...)."""
    return isinstance(dataset, GridData) and not dataset.is_line and (
        dataset.source_format == TRANSFORM_FORMAT or TRANSFORM_FORMAT in (dataset.metadata or {}))


def is_qpi_stack(dataset) -> bool:
    """A stack of dI/dV maps (:func:`map_stack`, :func:`grid_stack`) or its Fourier transform."""
    return isinstance(dataset, GridData) and not dataset.is_line and (
        dataset.source_format in (STACK_FORMAT, TRANSFORM_FORMAT)
        or any(key in (dataset.metadata or {}) for key in (STACK_FORMAT, TRANSFORM_FORMAT)))


def is_grid_stack(dataset) -> bool:
    """A stack of the maps of a grid spectroscopy (:func:`grid_stack`), not of maps measured one at a time."""
    return isinstance(dataset, GridData) and "Grid" in ((dataset.metadata or {}).get(STACK_FORMAT) or {})


def is_qpi_cut(dataset) -> bool:
    """A line cut through a QPI stack (:func:`cut_dataset`)."""
    return isinstance(dataset, GridData) and dataset.is_line and (
        dataset.source_format == CUT_FORMAT or CUT_FORMAT in (dataset.metadata or {}))


# ------------------------------------------------------------------------ Fourier transform
# How each map is prepared: key -> (name in the list, explanation)
BACKGROUNDS: dict[str, tuple[str, str]] = {
    "mean": ("Mean", "Only the mean of each map subtracted"),
    "plane": ("Plane", "The least-squares plane of each map subtracted (a tilt would leave a cross at q = 0)"),
    "fit2": ("2nd-order surface", "The least-squares 2nd-order surface of each map subtracted"),
    "rows": ("Line by line", "Each row's mean subtracted (scan lines of different offsets; the column qx = 0 of the "
                             "transform is emptied)"),
}
MAP_NORMALISATIONS: dict[str, tuple[str, str]] = {
    "none": ("None", "The maps as they are: their amplitudes compare"),
    "mean": ("÷ its mean", "Each map divided by its mean (dI/dV relative to its average at that energy)"),
    "std": ("÷ its standard deviation", "Each map divided by its standard deviation: every energy alike"),
}
QUANTITIES: dict[str, tuple[str, str]] = {
    "modulus": ("Modulus |F|", "|F|: a wave of amplitude a gives two spots of height a/2"),
    "power": ("Power |F|²", "|F|²: the square of the modulus"),
}
SCALES: dict[str, str] = {"linear": "Linear", "sqrt": "Square root", "log": "Logarithmic"}
# key -> (name in the list, number of rotations, with mirrors)
SYMMETRIES: dict[str, tuple[str, int, bool]] = {
    "none": ("None", 1, False), "mirror": ("Mirror", 1, True), "c2": ("C2 (180°)", 2, False),
    "c3": ("C3 (120°)", 3, False), "c4": ("C4 (90°)", 4, False), "c6": ("C6 (60°)", 6, False),
    "c3v": ("C3 + mirrors", 3, True), "c4v": ("C4 + mirrors", 4, True), "c6v": ("C6 + mirrors", 6, True),
}
Q_UNITS: dict[str, float] = {"Å": 1e-10, "nm": 1e-9}  # q in 1/(this length), its size in m
PADDINGS = (1, 2, 4)
SYMMETRY_MEMORY = 200_000_000  # bytes: up to this, where a symmetry samples the transforms is kept for every map


class Cancelled(Exception):
    """The transform was stopped (its ``progress`` returned False)."""


@dataclasses.dataclass
class QPISettings:
    """How the maps of a stack are Fourier transformed (:func:`qpi_transform`)."""

    background: str = "plane"   # BACKGROUNDS
    normalise: str = "none"     # MAP_NORMALISATIONS
    window: str = "hann1"       # .fourier2d.FFT_WINDOWS (Rectangle: none)
    padding: int = 1            # zero padding: the map in a frame this many times larger (finer q steps)
    quantity: str = "modulus"   # QUANTITIES
    scale: str = "linear"       # SCALES
    centre: float = 0.0         # radius (q pixels) of the disc around q = 0 set to 0 (0: none)
    smooth: float = 0.0         # σ (q pixels) of a Gaussian smoothing of each transform (0: none)
    symmetry: str = "none"      # SYMMETRIES
    mirror_angle: float = 0.0   # degrees from qx (counter-clockwise) of a mirror line
    k: str = "2pi"              # .fourier2d.K_CONVENTIONS
    q_unit: str = "Å"           # Q_UNITS
    q_max: float = 0.0          # the transforms kept out to |qx|, |qy| ≤ q_max (in 1/q_unit; 0: whole)

    def checked(self) -> "QPISettings":
        """A copy with every choice known (ValueError otherwise)."""
        for value, known, what in ((self.background, BACKGROUNDS, "background"),
                                   (self.normalise, MAP_NORMALISATIONS, "normalisation"),
                                   (self.window, FFT_WINDOWS, "window"), (self.quantity, QUANTITIES, "quantity"),
                                   (self.scale, SCALES, "scale"), (self.symmetry, SYMMETRIES, "symmetry"),
                                   (self.k, K_CONVENTIONS, "q convention"), (self.q_unit, Q_UNITS, "q unit")):
            if value not in known:
                raise ValueError(f"Unknown {what} {value!r}")
        if int(self.padding) not in PADDINGS:
            raise ValueError(f"Zero padding must be one of {PADDINGS}")
        if not (self.centre >= 0 and self.smooth >= 0 and self.q_max >= 0):
            raise ValueError("The centre radius, the smoothing and the q range cannot be negative")
        return dataclasses.replace(self, padding=int(self.padding), centre=float(self.centre),
                                   smooth=float(self.smooth), mirror_angle=float(self.mirror_angle),
                                   q_max=float(self.q_max))

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "QPISettings":
        names = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in (data or {}).items() if k in names})

    def text(self) -> str:
        """The settings in a few words, e.g. "plane subtracted, Hann 1 window, modulus, C6 + mirrors, q = 2π/λ"."""
        parts = [f"{BACKGROUNDS[self.background][0].lower()} subtracted" if self.background != "rows"
                 else "each row's mean subtracted"]
        if self.normalise != "none":
            parts.insert(0, f"each map {MAP_NORMALISATIONS[self.normalise][0]}")
        if self.window != "rectangle":
            parts.append(f"{FFT_WINDOWS[self.window][0]} window")
        if self.padding > 1:
            parts.append(f"zero padding ×{self.padding}")
        parts.append(QUANTITIES[self.quantity][0].split()[0].lower())
        if self.centre > 0:
            parts.append(f"centre removed (radius {self.centre:g} px)")
        if self.symmetry != "none":
            mirrors = SYMMETRIES[self.symmetry][2]
            parts.append(f"symmetrized {SYMMETRIES[self.symmetry][0]}"
                         + (f" (mirror at {self.mirror_angle:g}°)" if mirrors else ""))
        if self.smooth > 0:
            parts.append(f"Gaussian smoothing σ = {self.smooth:g} px")
        if self.scale != "linear":
            parts.append(f"{SCALES[self.scale].lower()} scale")
        parts.append("q = 2π/λ" if self.k == "2pi" else ("q = π/λ" if self.k == "pi" else "q = 1/λ"))
        if self.q_max > 0:
            parts.append(f"kept to |qx|, |qy| ≤ {self.q_max:g}")
        return ", ".join(parts)


def prepared_map(z: np.ndarray, background: str = "plane", normalise: str = "none") -> np.ndarray:
    """A map ready for its transform: normalised (:data:`MAP_NORMALISATIONS`), its background subtracted
    (:data:`BACKGROUNDS`), its mean 0 and its pixels without data 0."""
    z = np.array(z, dtype=float)
    finite = np.isfinite(z)
    if not finite.any():
        return np.zeros(z.shape)
    if normalise == "mean":
        mean = float(z[finite].mean())
        if mean:
            z = z / mean
    elif normalise == "std":
        spread = float(z[finite].std())
        if spread > 0:
            z = (z - float(z[finite].mean())) / spread
    if background == "plane":
        z = subtract_plane(z)
    elif background == "fit2":
        z = subtract_fit2(z)
    elif background == "rows":
        z = z - nanmean(z, axis=1)[:, np.newaxis]
    finite = np.isfinite(z)
    if finite.any():
        z = z - float(z[finite].mean())
    return np.where(finite, z, 0.0)


def map_transform(z: np.ndarray, settings: QPISettings, weights: np.ndarray | None = None) -> np.ndarray:
    """|F| (or |F|²) of one map (first row on top), centred, **rows from the bottom** (qy up): divided by the
    window's sum, so that a wave of amplitude a gives two spots of a/2 (modulus).  ``weights``: the window over the
    map (None: made here; the same for every map of a stack)."""
    from scipy import fft  # here: keeps start-up quick (its threads: faster than numpy's on large maps)

    up = np.asarray(z, dtype=float)[::-1]
    data = prepared_map(up, settings.background, settings.normalise)
    weights = window_array(data.shape, settings.window) if weights is None else weights
    sizes = (data.shape[0] * settings.padding, data.shape[1] * settings.padding)
    coefficients = fft.fftshift(fft.fft2(data * weights, s=sizes, workers=-1))
    amplitude = np.abs(coefficients) / (float(weights.sum()) or 1.0)
    return amplitude ** 2 if settings.quantity == "power" else amplitude


def symmetry_operations(kind: str, mirror_angle: float = 0.0) -> list[np.ndarray]:
    """The 2 × 2 matrices (acting on (qx, qy)) of the symmetry ``kind`` (:data:`SYMMETRIES`): its rotations about
    q = 0 and, with mirrors, each of them after the mirror about the line at ``mirror_angle`` degrees from qx."""
    _name, turns, mirrors = SYMMETRIES[kind]
    rotations = []
    for k in range(turns):
        a = 2 * math.pi * k / turns
        rotations.append(np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]))
    if not mirrors:
        return rotations
    b = 2 * math.radians(mirror_angle)
    mirror = np.array([[math.cos(b), math.sin(b)], [math.sin(b), -math.cos(b)]])
    return rotations + [r @ mirror for r in rotations]


def symmetry_coordinates(shape: tuple[int, int], step: tuple[float, float], kind: str, mirror_angle: float = 0.0
                         ) -> list[tuple[np.ndarray, np.ndarray]]:
    """Where each operation of the symmetry ``kind`` takes the points of a transform of ``shape`` (see
    :func:`symmetrized`): (rows, columns) to sample, fractional, one pair per operation."""
    rows, cols = shape
    centre_row, centre_col = rows // 2, cols // 2
    # (qx varies along the columns only, qy along the rows only: each product with an operation's coefficient is
    # a row or a column, the same values as over the whole grid)
    qx = (np.arange(cols, dtype=float) - centre_col) * step[1]
    qy = (np.arange(rows, dtype=float) - centre_row) * step[0]
    places = []
    for op in symmetry_operations(kind, mirror_angle):
        sx = (op[0, 0] * qx)[None, :] + (op[0, 1] * qy)[:, None]
        sy = (op[1, 0] * qx)[None, :] + (op[1, 1] * qy)[:, None]
        places.append((sy / step[0] + centre_row, sx / step[1] + centre_col))
    return places


def symmetrized(values: np.ndarray, step: tuple[float, float], kind: str, mirror_angle: float = 0.0,
                coordinates: list[tuple[np.ndarray, np.ndarray]] | None = None) -> np.ndarray:
    """A transform (rows from the bottom, q = 0 at index n // 2 of each axis, q steps ``step`` = (along qy, along
    qx)) averaged over the operations of the symmetry ``kind`` (linear interpolation; where an operation lands
    outside the transform, the others only).  ``coordinates``: :func:`symmetry_coordinates` of these, made once for
    several transforms of one shape (None: made here)."""
    if len(symmetry_operations(kind, mirror_angle)) == 1:
        return values
    from scipy.ndimage import map_coordinates

    if coordinates is None:
        coordinates = symmetry_coordinates(values.shape, step, kind, mirror_angle)
    total, count = np.zeros(values.shape), np.zeros(values.shape)
    for rows, cols in coordinates:
        sample = map_coordinates(values, [rows, cols], order=1, mode="constant", cval=np.nan)
        ok = np.isfinite(sample)
        np.add(total, sample, out=total, where=ok)
        count += ok
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count > 0, total / count, 0.0)


def pixel_step(stack: GridData) -> tuple[tuple[float, float], str]:
    """The pixel size of the maps of a stack (along Y, along X) and its unit (m; "px" for maps without a size)."""
    rows, cols, _ = stack.shape
    if stack.x_size > 0 and stack.y_size > 0 and stack.xy_unit not in ("", "px"):
        return (stack.y_size / rows, stack.x_size / cols), stack.xy_unit
    return (1.0, 1.0), "px"


def q_limits(step: tuple[float, float], length_unit: str, k: str = "2pi", q_unit: str = "Å"
             ) -> tuple[tuple[float, float], str]:
    """The largest |q| of the transforms of maps of pixel size ``step`` (along Y, along X; in ``length_unit``):
    (along qy, along qx) — the Nyquist limit, half the sampling frequency — in the q unit, and that unit."""
    factor = Q_UNITS[q_unit] if length_unit == "m" else 1.0
    k_factor = K_CONVENTIONS[k][1]
    unit = f"1/{q_unit}" if length_unit == "m" else f"1/{length_unit}"
    return (k_factor / (2 * step[0] / factor), k_factor / (2 * step[1] / factor)), unit


def qpi_transform(stack: GridData, settings: QPISettings | None = None,
                  progress: Callable[[int, int], bool] | None = None, cube: np.ndarray | None = None,
                  signal: tuple[str, str] | None = None) -> GridData:
    """The QPI stack: each map of ``stack`` (its first channel, or ``cube`` = rows from the top × columns × its
    energies, the maps as shown; ``signal``: their name and unit) Fourier transformed (:class:`QPISettings`), against
    qx, qy (the frame centred on q = 0, see the module's conventions) and the energy.  ``progress(done, total)`` is
    called after each map; False stops (:class:`Cancelled`)."""
    settings = (settings or QPISettings()).checked()
    data = np.asarray(stack.channels[0].data if cube is None else cube, dtype=float)
    if data.ndim != 3 or data.shape[0] < 2 or data.shape[1] < 2:
        raise ValueError("The Fourier transform needs maps of at least 2 × 2 pixels")
    name, unit = signal or (stack.channels[0].name, stack.channels[0].unit)
    (step_y, step_x), length_unit = pixel_step(stack)
    if length_unit == "m":
        factor = Q_UNITS[settings.q_unit]
        step_y, step_x = step_y / factor, step_x / factor
        q_unit = f"1/{settings.q_unit}"
    else:
        q_unit = f"1/{length_unit}"
    k_factor = K_CONVENTIONS[settings.k][1]
    rows, cols = data.shape[0] * settings.padding, data.shape[1] * settings.padding
    dq_y, dq_x = k_factor / (rows * step_y), k_factor / (cols * step_x)
    centre_row, centre_col = rows // 2, cols // 2
    r, c = np.indices((rows, cols), dtype=float)
    centre = np.hypot(r - centre_row, c - centre_col) <= settings.centre if settings.centre > 0 else None
    kept = (slice(None), slice(None))
    if settings.q_max > 0:  # |qx|, |qy| ≤ q_max: an odd number of points about q = 0, within the transform
        half_r = min(int(math.floor(settings.q_max / dq_y + 1e-9)), centre_row, rows - 1 - centre_row)
        half_c = min(int(math.floor(settings.q_max / dq_x + 1e-9)), centre_col, cols - 1 - centre_col)
        if half_r < 1 or half_c < 1:
            raise ValueError(f"Keep |q| up to {settings.q_max:g} {q_unit}: less than one q step "
                             f"({max(dq_x, dq_y):.3g} {q_unit})")
        kept = (slice(centre_row - half_r, centre_row + half_r + 1), slice(centre_col - half_c, centre_col + half_c + 1))
        rows, cols = 2 * half_r + 1, 2 * half_c + 1
    out = np.empty((rows, cols, data.shape[2]))
    weights = window_array(data.shape[:2], settings.window)  # (the same for every map: made once)
    shape = (data.shape[0] * settings.padding, data.shape[1] * settings.padding)  # of each transform
    operations = len(symmetry_operations(settings.symmetry, settings.mirror_angle))
    places = None  # where the symmetry samples the transforms: made once, unless that takes too much memory
    if operations > 1 and 2 * operations * shape[0] * shape[1] * 8 <= SYMMETRY_MEMORY:
        places = symmetry_coordinates(shape, (dq_y, dq_x), settings.symmetry, settings.mirror_angle)
    for k in range(data.shape[2]):
        values = map_transform(data[:, :, k], settings, weights)
        if centre is not None:
            values[centre] = 0.0
        values = symmetrized(values, (dq_y, dq_x), settings.symmetry, settings.mirror_angle, places)
        if settings.smooth > 0:
            from scipy.ndimage import gaussian_filter

            values = gaussian_filter(values, settings.smooth, mode="constant")
        out[:, :, k] = normalized(values[kept], settings.scale)[::-1]  # (first row on top)
        if progress is not None and not progress(k + 1, data.shape[2]):
            raise Cancelled("The Fourier transform was stopped")
    symbol = "|F|²" if settings.quantity == "power" else "|F|"
    if settings.scale == "sqrt":
        symbol = f"√{symbol}"
    elif settings.scale == "log":
        symbol = f"log {symbol}"
    value_unit = "a.u." if settings.scale != "linear" or settings.normalise != "none" else (
        f"({unit})²" if settings.quantity == "power" and unit else unit)
    text = settings.text()
    info = {**{k: v for k, v in stack.info.items() if k != "Processing"}, "QPI of": stack.name,
            "Fourier transform": text, "q step": f"{dq_x:.4g} × {dq_y:.4g} {q_unit} ({cols}×{rows} points)"}
    if stack.info.get("Processing"):
        info["Processing of the maps"] = stack.info["Processing"]
    metadata = {**(stack.metadata or {}), TRANSFORM_FORMAT: {"From": stack.name, **settings.to_dict()}}
    channel = Channel(name=f"{symbol} of {name}", unit=value_unit, data=out,
                      meta={"Processing": f"Fourier transform of each map: {text}"})
    return GridData(name=f"{stack.name} (QPI)", source_path=stack.source_path, source_format=TRANSFORM_FORMAT,
                    channels=[channel], metadata=metadata, info=info, sweep=stack.sweep,
                    x_size=dq_x * cols, y_size=dq_y * rows, x_offset=-(1 - cols % 2) * dq_x / 2,
                    y_offset=-(1 - rows % 2) * dq_y / 2, angle=0.0, xy_unit=q_unit)


def map_rect(grid: GridData) -> tuple[tuple[float, float, float, float], str]:
    """Where the maps of a stack are drawn: (left, bottom, width, height) in their axis unit, and that unit — from 0
    in real space (as grids), centred on q = 0 in q-space; pixels without a frame."""
    rows, cols, _ = grid.shape
    if not (grid.x_size > 0 and grid.y_size > 0):
        return (0.0, 0.0, float(cols), float(rows)), "px"
    if is_qpi_transform(grid):
        return (grid.x_offset - grid.x_size / 2, grid.y_offset - grid.y_size / 2, grid.x_size, grid.y_size), \
            grid.xy_unit
    return (0.0, 0.0, grid.x_size, grid.y_size), grid.xy_unit


# ------------------------------------------------------------------------------- line cuts
def cut_samples(shape: tuple[int, int], rect: tuple[float, float, float, float], start: tuple[float, float],
                end: tuple[float, float], width: int = 1, count: int | None = None
                ) -> tuple[np.ndarray, np.ndarray, int]:
    """The pixel coordinates (rows from the top, columns; fractional) sampled along the line ``start`` → ``end``
    (axis units, on a map of ``shape`` drawn over ``rect`` = (left, bottom, width, height)): ``count`` points (default:
    one per pixel of its length, at least 2) times ``width`` parallel lines one pixel apart across it — arrays of
    (count, width) — and ``count``."""
    rows, cols = shape
    x0, y0, w, h = rect
    col0, col1 = ((p[0] - x0) / w * cols - 0.5 for p in (start, end))
    row0, row1 = ((y0 + h - p[1]) / h * rows - 0.5 for p in (start, end))
    d_col, d_row = col1 - col0, row1 - row0
    length = math.hypot(d_col, d_row)
    if count is None:
        count = max(2, int(math.ceil(length - 1e-6)) + 1)  # (a whole number of pixels: not one more for rounding)
    count = max(1, int(count))
    width = max(1, int(width))
    t = np.linspace(0.0, 1.0, count) if count > 1 else np.array([0.5])
    normal = (-d_row / length, d_col / length) if length > 0 else (0.0, 0.0)  # (col, row): across the line
    offsets = np.arange(width) - (width - 1) / 2
    sample_col = col0 + t[:, None] * d_col + offsets[None, :] * normal[0]
    sample_row = row0 + t[:, None] * d_row + offsets[None, :] * normal[1]
    return sample_row, sample_col, count


def bilinear(cube: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """``cube`` (rows × columns × …) at fractional pixel coordinates (any shape): its values (that shape × …), NaN
    farther than half a pixel outside the map."""
    n_rows, n_cols = cube.shape[:2]
    rows, cols = np.asarray(rows, dtype=float), np.asarray(cols, dtype=float)
    inside = (rows >= -0.5) & (rows <= n_rows - 0.5) & (cols >= -0.5) & (cols <= n_cols - 0.5)
    r = np.clip(rows, 0.0, n_rows - 1.0)
    c = np.clip(cols, 0.0, n_cols - 1.0)
    r0 = np.minimum(np.floor(r).astype(int), max(n_rows - 2, 0))
    c0 = np.minimum(np.floor(c).astype(int), max(n_cols - 2, 0))
    r1, c1 = np.minimum(r0 + 1, n_rows - 1), np.minimum(c0 + 1, n_cols - 1)
    fr, fc = (r - r0)[..., None], (c - c0)[..., None]
    values = ((1 - fr) * (1 - fc) * cube[r0, c0] + (1 - fr) * fc * cube[r0, c1]
              + fr * (1 - fc) * cube[r1, c0] + fr * fc * cube[r1, c1])
    values[~inside] = np.nan
    return values


def line_cut(cube: np.ndarray, rect: tuple[float, float, float, float], start: tuple[float, float],
             end: tuple[float, float], width: int = 1, count: int | None = None, centred: bool = False
             ) -> tuple[np.ndarray, np.ndarray]:
    """The values of ``cube`` (rows from the top × columns × energy, drawn over ``rect``) along the line ``start`` →
    ``end`` (axis units): (the places along it, the values: places × energy) — bilinear, averaged over ``width``
    parallel lines one pixel apart (:func:`cut_samples`); NaN off the map.  The places from ``start`` (0 … length),
    or with ``centred`` from the middle of the line (−length/2 … length/2: a cut through q = 0)."""
    cube = np.asarray(cube, dtype=float)
    rows, cols, count = cut_samples(cube.shape[:2], rect, start, end, width, count)
    values = nanmean(bilinear(cube, rows, cols), axis=1)
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    t = np.linspace(0.0, 1.0, count) if count > 1 else np.array([0.5])
    return (t - 0.5 if centred else t) * length, values


def symmetric_cut(values: np.ndarray) -> np.ndarray:
    """A cut centred on q = 0 (places × energy) averaged with its mirror image (q and −q)."""
    return nanmean(np.stack([values, values[::-1]]), axis=0)


# Each energy of a cut (the dispersion) or of the maps of a stack normalised: key -> (name in the list, explanation)
ENERGY_NORMALISATIONS: dict[str, tuple[str, str]] = {
    "none": ("As is", "No normalisation: the measured values, in their unit"),
    "mean": ("÷ its mean", "Divided by its mean, energy by energy: intensities relative to the average at each "
                           "energy (not for maps whose mean was subtracted, e.g. a plane: their mean is 0)"),
    "range": ("0 … 1", "Stretched from 0 (its lowest value) to 1 (its highest), energy by energy: every energy "
                       "fully contrasted"),
    "std": ("(x − mean) ÷ σ", "Its mean subtracted, then divided by its standard deviation σ, energy by energy: the "
                              "same contrast at every energy, values in units of σ"),
}


def per_energy(values: np.ndarray, kind: str) -> np.ndarray:
    """A cut (places × energy) or a stack of maps (rows × columns × energy) with each energy normalised over its
    places (:data:`ENERGY_NORMALISATIONS`).  ÷ its mean: NaN where the mean is 0 beside the spread of the values
    (subtracted: no ratio to it)."""
    values = np.asarray(values, dtype=float)
    if kind == "none":
        return values
    if kind not in ENERGY_NORMALISATIONS:
        raise ValueError(f"Unknown normalisation {kind!r}")
    flat = values.reshape(-1, values.shape[-1])  # (places or pixels) × energy
    with np.errstate(invalid="ignore", divide="ignore"):
        if kind == "range":
            finite = np.isfinite(flat)
            low = np.where(finite, flat, np.inf).min(axis=0)
            high = np.where(finite, flat, -np.inf).max(axis=0)
            span = high - low
            result = np.where(np.isfinite(span) & (span > 0), (flat - low) / span, 0.0)
        else:
            mean = nanmean(flat, axis=0)
            spread = np.sqrt(nanmean((flat - mean) ** 2, axis=0))
            if kind == "mean":
                result = np.where(np.abs(mean) > 1e-6 * spread, flat / mean, np.nan)
            else:
                result = np.where(spread > 0, (flat - mean) / spread, 0.0)
    return result.reshape(values.shape)


def even_rows(values: np.ndarray, max_rows: int = MAX_ROWS) -> tuple[np.ndarray, np.ndarray]:
    """For values (ascending) not evenly spaced, e.g. energies of maps measured closer together near E_F, drawn as
    the rows of an image: an even grid (one value per row, the smallest step apart, at most ``max_rows``) and, for
    each row, the index of the value nearest to it — the values themselves when they are evenly spaced."""
    values = np.asarray(values, dtype=float)
    n = len(values)
    steps = np.diff(values)
    if n < 3 or np.allclose(steps, steps.mean(), rtol=0.01):
        return values, np.arange(n)
    step = float(steps[steps > 0].min()) if (steps > 0).any() else 1.0
    count = int(np.clip(round((values[-1] - values[0]) / step) + 1, n, max_rows))
    grid = np.linspace(values[0], values[-1], count)
    return grid, np.searchsorted((values[:-1] + values[1:]) / 2, grid)


def cut_dataset(stack: GridData, places: np.ndarray, values: np.ndarray, energies: np.ndarray,
                signal: tuple[str, str], start: tuple[float, float], end: tuple[float, float], width: int = 1,
                centred: bool = False, processing: str = "", positions: np.ndarray | None = None) -> GridData:
    """A line cut of ``stack`` (:func:`line_cut`: ``values`` = places × ``energies`` ascending) as a line
    spectroscopy — the signal against the place along the line (q in q-space) and the energy, a dispersion as an
    ARPES cut —; ``positions``: (places × 2) of the points on the sample (real space: the line drawn on its
    images by Localize)."""
    q_space = is_qpi_transform(stack)
    unit = map_rect(stack)[1]
    place_name = "q" if q_space else "Distance"
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    angle = math.degrees(math.atan2(end[1] - start[1], end[0] - start[0]))
    where = (f"through q = 0 at {angle:.1f}° from qx" if q_space and centred else
             f"from ({format_quantity(start[0], unit, 4)}, {format_quantity(start[1], unit, 4)}) to "
             f"({format_quantity(end[0], unit, 4)}, {format_quantity(end[1], unit, 4)})")
    info = {"Line cut of": stack.name, "Line": where, "Length": format_quantity(length, unit, 4),
            "Width": f"{width} pixel{'s' if width != 1 else ''}", "Points": len(places)}
    if processing:
        info["Processing"] = processing
    metadata = {CUT_FORMAT: {"From": stack.name, "Start": [float(v) for v in start], "End": [float(v) for v in end],
                             "Width (pixels)": int(width), "Centred": bool(centred)}}
    channel = Channel(name=signal[0], unit=signal[1], data=np.asarray(values, dtype=float)[np.newaxis],
                      meta={"Processing": processing} if processing else {})
    return GridData(name=f"{stack.name} (cut)", source_path=stack.source_path, source_format=CUT_FORMAT,
                    channels=[channel], metadata=metadata, info=info,
                    sweep=Axis(name=stack.sweep.name, unit=stack.sweep.unit, values=np.asarray(energies, dtype=float)),
                    line_axis=Axis(name=place_name, unit=unit, values=np.asarray(places, dtype=float)),
                    x_size=length, xy_unit=unit,
                    positions=None if positions is None else np.asarray(positions, dtype=float)[np.newaxis])
