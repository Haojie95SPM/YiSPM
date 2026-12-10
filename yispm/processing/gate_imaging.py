# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gate dependent imaging (Advanced process ▸ Gate dependent imaging analysis), no GUI code.

Images measured one after the other at several gate voltages — topography, constant-current or constant-height
current, dI/dV maps..., one image per gate voltage — become one stack against x, y and the gate (:func:`gate_stack`):
a :class:`~yispm.core.data.GridData` whose sweep is the gate voltage, with every channel the images share (both scan
directions).  It is shown as a QPI stack is (:mod:`.qpi`): the maps stacked in 3D, a line cut — the signal along a
line against the gate —, the Fourier transform of each map (the stack in q-space against the gate), the drift
correction...

* **the gate voltage** of each image from its file name or from a key of its header (:mod:`.gate`);
* **the bias**: an image at a fixed bias shows the states at one energy from the Fermi level, which the gate moves
  through the bands — so the maps of one stack must be measured at one bias (:func:`same_bias`,
  :func:`bias_groups`); maps at other biases (e.g. a bias changed with the gate to follow a feature) only when asked
  for, the bias of each map then kept and shown with it;
* **the order of acquisition** (:func:`acquisition_order`: the counter at the end of the file names, else the files'
  times) and **the sweep of the gate** each map belongs to (:func:`sweep_branches`: up or down) — a gate swept up and
  back down (a hysteresis, a ferroelectric or charge-trapping substrate) gives two branches, stacked apart;
* **gate voltages measured more than once**: averaged, or the first or the last measured kept (:data:`REPEATS`);
* **the topography of each map levelled** (:data:`LEVELLING`: its plane or each line's mean subtracted — absolute
  heights do not compare from image to image: drift, creep, tip changes); the other signals (current, dI/dV) stay as
  measured, their values compare from gate to gate;
* **the directions of the lattice** (:func:`lattice_vectors`, :func:`transform_peaks`, :func:`lattice_directions`):
  line cuts along the atomic rows in real space, from q = 0 towards the Bragg peaks (and between them) in q-space.
"""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from pathlib import Path

import numpy as np

from ..core.data import Axis, Channel, GridData, ImageData
from ..core.units import format_quantity, parse_unit
from . import drift, geometry
from .gate import filename_tokens
from .image import subtract_plane
from .qpi import SIZE_TOLERANCE, map_bias
from .spectra import nanmean

GATE_STACK_FORMAT = "Gate imaging maps"  # source_format of a stack of images against the gate (a key of its metadata)
# the sweep of the stack: "Gate voltage" on its axes, as the gate STS window's (user's wish); "Gate" in stacks made
# before (named so again when shown: GateImagingWindow)
GATE_NAME, GATE_UNIT = "Gate voltage", "V"
OLD_GATE_NAME = "Gate"
SAME_BIAS_ABS = 1e-4   # V: two biases closer than this (or than SAME_BIAS_REL of them) are one bias
SAME_BIAS_REL = 0.01
SAME_GATE = 1e-9       # V: gate voltages closer than this are one gate voltage
# Gate voltages measured more than once: key -> (name in the list, explanation)
REPEATS: dict[str, tuple[str, str]] = {
    "average": ("Average them", "The maps measured at one gate voltage averaged (less noise; a hysteresis between a "
                                "sweep up and a sweep down is averaged out)"),
    "first": ("Keep the first measured", "Only the map measured first at each gate voltage"),
    "last": ("Keep the last measured", "Only the map measured last at each gate voltage"),
}
# The topography (channels in metres) of each map: key -> (name in the list, explanation)
LEVELLING: dict[str, tuple[str, str]] = {
    "plane": ("Plane subtracted", "The least-squares plane of each map subtracted: heights from one image to the "
                                  "next do not compare (drift, creep, tip changes)"),
    "rows": ("Line by line", "Each scan line's mean subtracted (lines of different offsets)"),
    "none": ("As measured", "The heights as recorded"),
}
BRANCH_NAMES = {"up": "↑", "down": "↓", "": ""}
FRAME_SHIFT = 0.1      # frames whose centres differ by more than this share of their size: noted
PEAK_CONTRAST = 6.0    # a Bragg peak: this many times the transform's median around it, at least
CENTRE_SHARE = 0.06    # q-space peaks are looked for beyond this share of the half-size of the transform
SAME_DIRECTION = 1.0   # degrees: directions closer than this are one


# ------------------------------------------------------------------------------------- bias
def same_bias(a: float, b: float) -> bool:
    """Two biases (V) that are one bias: within :data:`SAME_BIAS_ABS` or :data:`SAME_BIAS_REL` of them."""
    return abs(a - b) <= max(SAME_BIAS_ABS, SAME_BIAS_REL * max(abs(a), abs(b)))


def bias_groups(biases: list[float | None]) -> list[tuple[float, list[int]]]:
    """The biases (V; None: unknown, left out) gathered into groups of one bias: (their mean, the indices), the group
    of the most maps first (then the lowest bias)."""
    groups: list[list[int]] = []
    known = sorted((float(b), k) for k, b in enumerate(biases) if b is not None and math.isfinite(float(b)))
    for value, index in known:
        if groups and same_bias(value, float(biases[groups[-1][0]])):
            groups[-1].append(index)
        else:
            groups.append([index])
    out = [(float(np.mean([float(biases[k]) for k in g])), sorted(g)) for g in groups]
    return sorted(out, key=lambda item: (-len(item[1]), item[0]))


def reference_bias(biases: list[float | None]) -> float | None:
    """The bias most maps were measured at (V); None when no bias is known."""
    groups = bias_groups(biases)
    return groups[0][0] if groups else None


def bias_text(biases: list[float | None]) -> str:
    """The bias of the maps in words: "500 mV", "450 mV … 550 mV (3 biases)", "unknown"."""
    groups = bias_groups(biases)
    if not groups:
        return "unknown"
    if len(groups) == 1:
        text = format_quantity(groups[0][0], "V", 4)
    else:
        values = sorted(value for value, _ in groups)
        text = (f"{format_quantity(values[0], 'V', 4)} … {format_quantity(values[-1], 'V', 4)} "
                f"({len(groups)} biases)")
    unknown = sum(b is None for b in biases)
    return text + (f", unknown for {unknown} map(s)" if unknown else "")


# ----------------------------------------------------------------------- order, sweeps of the gate
def counter_from_filename(name: str) -> int | None:
    """The counter of the acquisition software at the end of a file name: its last whole number without a unit
    ("Image_Vg+10V_Vbias+0.5V_16.dat" -> 16, "topo_003.sxm" -> 3); None without one."""
    stem = Path(str(name)).stem
    for token in reversed(filename_tokens(stem)):
        text = stem[token["start"]:token["value_end"]]
        if not token["unit"] and text.isdigit():
            return int(text)
        if token["unit"]:
            return None  # (the last number has a unit: a voltage, not a counter)
    return None


def file_time(path) -> float | None:
    """When a file was last written (seconds), None for a file that is not there."""
    try:
        return os.stat(path).st_mtime if path and Path(path).is_file() else None
    except (OSError, ValueError):
        return None


def acquisition_order(names: list[str], times: list[float | None] | None = None) -> tuple[list[int], str]:
    """The rank of each map in the order of acquisition (1 = measured first) and where it comes from: the counter at
    the end of the file names (:func:`counter_from_filename`) when every name has one and they differ, else the files'
    times when every one is known, else the order given."""
    n = len(names)
    counters = [counter_from_filename(name) for name in names]
    if n and all(c is not None for c in counters) and len(set(counters)) == n:
        keys, source = [(c, k) for k, c in enumerate(counters)], "the counter at the end of the file names"
    elif n and times is not None and all(t is not None for t in times):
        keys, source = [(t, k) for k, t in enumerate(times)], "the times of the files"
    else:
        keys, source = [(k, k) for k in range(n)], "the order of the list"
    ranks = [0] * n
    for rank, (_key, index) in enumerate(sorted(keys), start=1):
        ranks[index] = rank
    return ranks, source


def sweep_branches(gates: list[float | None], ranks: list[int]) -> list[str]:
    """For each map, the sweep of the gate it belongs to, in the order of acquisition: "up" (the gate rising),
    "down" (falling), "" (unknown: no gate, or the gate never changes).  A map belongs to the sweep that reaches it —
    the turning point to the sweep it ends —, the first one to the sweep that starts from it."""
    measured = sorted((ranks[k], k) for k, g in enumerate(gates) if g is not None and math.isfinite(float(g)))
    order = [k for _rank, k in measured]
    out = [""] * len(gates)
    for position, k in enumerate(order):
        step = 0.0
        for j in range(position - 1, -1, -1):  # the last change of the gate before it...
            step = float(gates[k]) - float(gates[order[j]])
            if abs(step) > SAME_GATE:
                break
            step = 0.0
        if step == 0.0:  # ... else the next change after it
            for j in range(position + 1, len(order)):
                step = float(gates[order[j]]) - float(gates[k])
                if abs(step) > SAME_GATE:
                    break
                step = 0.0
        out[k] = "up" if step > 0 else ("down" if step < 0 else "")
    return out


# ------------------------------------------------------------------------------------ the stack
def is_height(unit: str) -> bool:
    """A channel of heights (topography: its unit a length)."""
    return parse_unit(unit)[1] == "m"


def levelled(z: np.ndarray, kind: str) -> np.ndarray:
    """A map with its plane or each line's mean subtracted (:data:`LEVELLING`); "none": as it is."""
    z = np.asarray(z, dtype=float)
    if kind == "plane" and np.isfinite(z).sum() >= 3:
        return subtract_plane(z)
    if kind == "rows":
        return z - nanmean(z, axis=1)[:, np.newaxis]
    return z


def common_channels(frames: list[ImageData]) -> tuple[list[tuple[str, str]], list[str]]:
    """The channels (name, direction) every image has, in one base unit, in the order of the first image; and notes
    on those left out."""
    labels, notes = [], []
    for channel in frames[0].channels:
        key = (channel.name, channel.direction)
        if key in labels:
            continue
        found = [next((c for c in f.channels if (c.name, c.direction) == key), None) for f in frames]
        if any(c is None for c in found):
            notes.append(f"{channel.label}: not in every map, left out")
        elif len({parse_unit(c.unit)[1] for c in found}) > 1:
            notes.append(f"{channel.label}: in other units in some maps, left out")
        else:
            labels.append(key)
    return labels, notes


def _range_text(values: np.ndarray, unit: str) -> str:
    values = np.sort(np.asarray(values, dtype=float))
    step = np.diff(values)
    even = step.size == 0 or np.allclose(step, step.mean(), rtol=1e-3)
    return (f"{format_quantity(values[0], unit, 5)} … {format_quantity(values[-1], unit, 5)} ({len(values)} values"
            + (")" if even else ", uneven steps)"))


def gate_stack(frames: list[ImageData], gates: list[float | None], data: list[dict] | None = None,
               biases: list[float | None] | None = None, ranks: list[int] | None = None, repeats: str = "average",
               levelling: str = "plane", allow_biases: bool = False, first: str | None = None,
               name: str = "Gate maps", gate_source: str = "the file names", processing: str = "") -> GridData:
    """The images ``frames`` (one per map), measured at ``gates`` (V), as one stack against x, y and the gate
    (ascending): every channel they share (:func:`common_channels`; ``first``: the name of the channel put first, shown
    when the stack is opened), the topography levelled (``levelling``: :data:`LEVELLING`).  ``data``: for each map,
    {(name, direction): its image} to stack instead of the channels' own (e.g. with the processing of its window);
    ``biases``: of each map in V (default: from its header or file name, :func:`.qpi.map_bias`) — every map at one bias
    unless ``allow_biases``; ``ranks``: the order of acquisition (1 = first; default: the order given), for
    ``repeats`` (:data:`REPEATS`).  Maps of other numbers of pixels than most are resampled.  ValueError if the maps
    cannot make one stack."""
    n = len(frames)
    if len(gates) != n or (data is not None and len(data) != n) or (biases is not None and len(biases) != n) \
            or (ranks is not None and len(ranks) != n):
        raise ValueError("One gate voltage, bias and rank per map are needed")
    if n < 2:
        raise ValueError("Select at least two maps")
    if repeats not in REPEATS:
        raise ValueError(f"Unknown choice for repeated gate voltages {repeats!r}")
    if levelling not in LEVELLING:
        raise ValueError(f"Unknown levelling {levelling!r}")
    gates = [float(g) if g is not None else math.nan for g in gates]
    missing = [f.name for f, g in zip(frames, gates) if not math.isfinite(g)]
    if missing:
        raise ValueError(f"No gate voltage for {', '.join(missing[:4])}{' …' if len(missing) > 4 else ''}: type it in")
    biases = [map_bias(f)[0] for f in frames] if biases is None else [
        float(b) if b is not None and math.isfinite(float(b)) else None for b in biases]
    groups_of_bias = bias_groups(biases)
    if len(groups_of_bias) > 1 and not allow_biases:
        value = groups_of_bias[0][0]
        other = [frames[k].name for _v, members in groups_of_bias[1:] for k in members]
        raise ValueError(f"The maps were not all measured at one bias ({bias_text(biases)}): {len(other)} map(s) not at "
                         f"{format_quantity(value, 'V', 4)}, e.g. {', '.join(other[:3])}.  A map at a fixed bias shows "
                         "the states at one energy from the Fermi level: untick the others, or allow maps at different "
                         "biases")
    ranks = list(range(1, n + 1)) if ranks is None else [int(r) for r in ranks]
    labels, notes = common_channels(frames)
    if not labels:
        raise ValueError("The maps have no channel in common (the same name and scan direction)")
    if first is not None and any(label[0] == first for label in labels):
        labels = [label for label in labels if label[0] == first] + [label for label in labels if label[0] != first]

    def image(k: int, label: tuple[str, str]) -> np.ndarray:
        if data is not None and label in data[k]:
            return np.asarray(data[k][label], dtype=float)
        return np.asarray(next(c for c in frames[k].channels if (c.name, c.direction) == label).data, dtype=float)

    shapes = [image(k, labels[0]).shape for k in range(n)]
    if any(len(s) != 2 or min(s) < 2 for s in shapes):
        raise ValueError("Every map must be an image of at least 2 × 2 pixels")
    shape = Counter(shapes).most_common(1)[0][0]
    reference = frames[shapes.index(shape)]
    resampled = sum(s != shape for s in shapes)
    if resampled:
        notes.append(f"{resampled} map(s) resampled to {shape[1]}×{shape[0]} pixels")
    sized = reference.x_size > 0 and reference.y_size > 0 and not reference.axes
    if sized:
        other = [f.name for f in frames if not (f.x_size > 0 and f.y_size > 0) or f.xy_unit != reference.xy_unit
                 or abs(f.x_size - reference.x_size) > SIZE_TOLERANCE * reference.x_size
                 or abs(f.y_size - reference.y_size) > SIZE_TOLERANCE * reference.y_size]
        if other:
            raise ValueError(f"The maps are not all of one area: {', '.join(other[:4])}"
                             f"{' …' if len(other) > 4 else ''} not {format_quantity(reference.x_size, reference.xy_unit, 3)}"
                             f" × {format_quantity(reference.y_size, reference.xy_unit, 3)} as {reference.name}")
        shift = max(math.hypot(f.x_offset - reference.x_offset, f.y_offset - reference.y_offset) for f in frames)
        if shift > FRAME_SHIFT * max(reference.x_size, reference.y_size):
            notes.append(f"the frames' centres differ by up to {format_quantity(shift, reference.xy_unit, 3)}: not "
                         "quite the same area (Drift correction aligns the maps)")
    # the maps by gate voltage, ascending; those at one gate voltage: averaged, or the first / last measured
    order = sorted(range(n), key=lambda k: (gates[k], ranks[k]))
    groups: list[list[int]] = []
    for k in order:
        if groups and abs(gates[k] - gates[groups[-1][0]]) <= SAME_GATE:
            groups[-1].append(k)
        else:
            groups.append([k])
    if len(groups) < 2:
        raise ValueError("At least two different gate voltages are needed")
    used = [g if repeats == "average" else [min(g, key=lambda k: ranks[k]) if repeats == "first"
                                            else max(g, key=lambda k: ranks[k])] for g in groups]
    repeated = sum(len(g) - 1 for g in groups)
    if repeated:
        notes.append(f"{repeated} map(s) at a gate voltage measured before: "
                     + ("averaged with it" if repeats == "average" else
                        f"the {'first' if repeats == 'first' else 'last'} measured kept"))
    levelled_names = []
    channels = []
    for label in labels:
        source = next(c for c in reference.channels if (c.name, c.direction) == label)
        height = is_height(source.unit) and levelling != "none"
        maps = []
        for members in used:
            images = []
            for k in members:
                z = image(k, label)
                if z.shape != shape:
                    z = geometry.redimension(z, *shape)
                images.append(levelled(z, levelling) if height else z)
            maps.append(images[0] if len(images) == 1 else nanmean(np.stack(images), axis=0))
        meta = dict(source.meta)
        if height:
            meta["Processing"] = " → ".join(t for t in (meta.get("Processing", ""),
                                                        f"each map: {LEVELLING[levelling][0].lower()}") if t)
            if source.name not in levelled_names:
                levelled_names.append(source.name)
        channels.append(Channel(name=label[0], unit=source.unit, direction=label[1],
                                data=np.stack(maps, axis=2), meta=meta))
    gate_values = np.array([float(np.mean([gates[k] for k in g])) for g in used])
    gate_bias = [[biases[k] for k in g if biases[k] is not None] for g in used]
    info = {"Gate imaging of": f"{n} maps", "Folder": str(Path(reference.source_path).parent),
            "Gate from": gate_source, GATE_NAME: _range_text(gate_values, GATE_UNIT), "Bias": bias_text(biases)}
    for key in ("Set point", "Title"):
        if key in (reference.info or {}):
            info[key] = reference.info[key]
    info["Channels"] = ", ".join(dict.fromkeys(f"{name} ({direction})" if direction else name
                                               for name, direction in labels))
    if levelled_names:
        info["Topography"] = f"{', '.join(levelled_names)}: {LEVELLING[levelling][0].lower()} (each map)"
    if processing:
        info["Processing"] = processing
    for k, note in enumerate(notes, start=1):
        info[f"Note {k}"] = note
    every = [k for g in groups for k in g]
    metadata = {GATE_STACK_FORMAT: {
        "Maps": [frames[k].name for k in every], "Files": [str(frames[k].source_path) for k in every],
        "Gate (V)": [gates[k] for k in every], "Bias (V)": [biases[k] for k in every],
        "Order": [ranks[k] for k in every], "Used": [k in sum(used, []) for k in every],
        "Maps per gate": [len(g) for g in used], "Repeated gate voltages": repeats, "Levelling": levelling,
        "Gate from": gate_source,
        "Bias per gate (V)": [float(np.mean(b)) if b else None for b in gate_bias]}}
    return GridData(name=name, source_path=Path(reference.source_path), source_format=GATE_STACK_FORMAT,
                    channels=channels, metadata=metadata, info=info,
                    sweep=Axis(name=GATE_NAME, unit=GATE_UNIT, values=gate_values),
                    x_size=reference.x_size if sized else 0.0, y_size=reference.y_size if sized else 0.0,
                    x_offset=reference.x_offset, y_offset=reference.y_offset, angle=reference.angle,
                    xy_unit=reference.xy_unit if sized else "px")


def is_gate_stack(dataset) -> bool:
    """A stack of maps against the gate (:func:`gate_stack`), its Fourier transform, or a window made of either
    (zoom, mirror, drift correction...)."""
    return isinstance(dataset, GridData) and not dataset.is_line and (
        dataset.source_format == GATE_STACK_FORMAT or GATE_STACK_FORMAT in (dataset.metadata or {}))


def bias_per_gate(dataset: GridData) -> list[float | None]:
    """The bias (V) of the map at each gate voltage of a stack, in the order of its sweep; [] when not known."""
    values = ((dataset.metadata or {}).get(GATE_STACK_FORMAT) or {}).get("Bias per gate (V)")
    if not isinstance(values, list) or len(values) != len(dataset.sweep.values):
        return []
    return [float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None for v in values]


def stack_name(names: list[str]) -> str:
    """A name for a stack of maps: what their names have in common, without the gate voltage, the numbers and the
    separators at its end ("Image_CC_topography_Vg+10V_..." -> "Image_CC_topography (gate maps)")."""
    stems = [Path(n).stem for n in names]
    common = stems[0] if stems else ""
    for stem in stems[1:]:
        while common and not stem.startswith(common):
            common = common[:-1]
    common = re.sub(r"(?i)[\s_\-=.+]*(?:vg|gate)?[\s_\-=.+]*[+\-]?\d*\.?\d*$", "", common).strip(" _-=.+")
    return f"{common} (gate maps)" if len(common) >= 3 else f"Gate maps ({len(names)} maps)"


# ------------------------------------------------------------------------------- the lattice
def _contrast(modulus: np.ndarray, row: float, col: float, reach: int = 24) -> float:
    """How far a point of a transform stands above its surroundings (its value ÷ their median)."""
    rows, cols = modulus.shape
    r, c = int(round(row)), int(round(col))
    if not (0 <= r < rows and 0 <= c < cols):
        return 0.0
    around = modulus[max(0, r - reach):r + reach + 1, max(0, c - reach):c + reach + 1]
    median = float(np.median(around))
    return float(modulus[r, c]) / median if median > 0 else math.inf


def lattice_vectors(image: np.ndarray, step: tuple[float, float] = (1.0, 1.0)) -> list[np.ndarray]:
    """The reciprocal lattice vectors (rad per unit of ``step``; x to the right, y up) of the atomic lattice of a map
    (first row on top; ``step``: its pixel size along Y, along X): its Bragg peaks (two, three for a hexagonal lattice:
    :func:`.drift.lattice_peaks`) that stand :data:`PEAK_CONTRAST` times above their surroundings.  [] without a
    lattice."""
    image = np.asarray(image, dtype=float)
    if image.ndim != 2 or min(image.shape) < 8 or np.isfinite(image).sum() < 16:
        return []
    image = np.where(np.isfinite(image), image, float(np.nanmean(image)))
    peaks = drift.lattice_peaks(image, step)
    modulus = drift.transform_modulus(image)
    rows, cols = image.shape
    kept = [p for p in peaks if _contrast(modulus, p[1] + rows // 2, p[0] + cols // 2) >= PEAK_CONTRAST]
    return [drift._physical(p, image.shape, step) for p in kept]


def transform_peaks(values: np.ndarray, rect: tuple[float, float, float, float]) -> list[np.ndarray]:
    """The Bragg peaks of a map in q-space (first row on top, drawn over ``rect`` = (left, bottom, width, height),
    q = 0 inside): the strongest point away from q = 0, then the strongest at 30° … 150° from it — of about its length
    when one such stands out —, each standing :data:`PEAK_CONTRAST` times above its surroundings, as (qx, qy) in the
    unit of ``rect``.  [] without one."""
    values = np.asarray(values, dtype=float)
    rows, cols = values.shape
    x0, y0, w, h = rect
    modulus = np.where(np.isfinite(values), values, 0.0)
    modulus = modulus - min(0.0, float(modulus.min()))  # (a log scale: below 0)
    qx = x0 + (np.arange(cols) + 0.5) * w / cols
    qy = y0 + h - (np.arange(rows) + 0.5) * h / rows
    QX, QY = np.meshgrid(qx, qy)
    radius = np.hypot(QX / (w / 2), QY / (h / 2))
    length, angle = np.hypot(QX, QY), np.degrees(np.arctan2(QY, QX))
    candidates = np.where(radius > CENTRE_SHARE, modulus, 0.0)
    found: list[np.ndarray] = []
    while len(found) < 2 and candidates.max() > 0:
        r, c = np.unravel_index(int(np.argmax(candidates)), candidates.shape)
        if _contrast(modulus, r, c, reach=max(4, min(rows, cols) // 10)) < PEAK_CONTRAST:
            break
        found.append(np.array([float(QX[r, c]), float(QY[r, c])]))
        first = math.degrees(math.atan2(found[0][1], found[0][0]))
        difference = np.abs((angle - first + 90.0) % 180.0 - 90.0)
        candidates = np.where(difference >= 30.0, candidates, 0.0)
        first_length = float(np.hypot(*found[0]))
        alike = np.where(np.abs(length - first_length) <= drift.SAME_LENGTH * first_length, candidates, 0.0)
        if candidates.max() > 0 and alike.max() >= drift.PEAK_SHARE * candidates.max():
            candidates = alike
    return found


def line_angle(degrees: float) -> float:
    """A direction (either sense) as an angle in (−90°, 90°]."""
    a = (float(degrees) + 90.0) % 180.0 - 90.0
    return 90.0 if math.isclose(a, -90.0, abs_tol=1e-9) else a


def same_direction(a: float, b: float, tolerance: float = SAME_DIRECTION) -> bool:
    """Two angles (degrees) of one direction, either sense."""
    return abs((float(a) - float(b) + 90.0) % 180.0 - 90.0) <= tolerance


def lattice_directions(vectors: list[np.ndarray], q_space: bool) -> list[tuple[str, float, float]]:
    """The directions with a meaning for a line cut of a lattice of reciprocal vectors Q₁, Q₂ (from
    :func:`lattice_vectors` or :func:`transform_peaks`): (name, angle in degrees (−90 … 90, counter-clockwise from X),
    length).  In q-space: from q = 0 towards each Bragg peak (Γ → Q₁, Γ → Q₂) and between them (Q₁ + Q₂, Q₁ − Q₂: the
    diagonals Γ–M of a square lattice, Γ–K and the third peak of a hexagonal one), the length that of the vector.  In
    real space: the atomic rows a₁, a₂ (aᵢ·Qⱼ = 2π δᵢⱼ) and the diagonals a₁ ± a₂, the length a period along them.  A
    direction found twice is given once."""
    vectors = [np.asarray(v, dtype=float) for v in vectors if np.hypot(*v) > 0]
    if not vectors:
        return []
    # (the first two by their direction: the same names whichever peak was found first)
    vectors = sorted(vectors[:2], key=lambda v: line_angle(math.degrees(math.atan2(v[1], v[0]))))
    b1 = vectors[0]
    single = len(vectors) == 1 or abs(float(b1[0] * vectors[1][1] - b1[1] * vectors[1][0])) < 1e-9 * float(b1 @ b1)
    if q_space:
        base = [("Γ → Q₁", b1)] if single else [("Γ → Q₁", b1), ("Γ → Q₂", vectors[1]), ("Γ → Q₁ + Q₂", b1 + vectors[1]),
                                                ("Γ → Q₁ − Q₂", b1 - vectors[1])]
    elif single:  # (one peak: the rows of atoms across it, a period apart)
        base = [("Rows ⟂ Q₁", np.array([-b1[1], b1[0]]) * (2 * math.pi / float(np.dot(b1, b1))))]
    else:
        b2 = vectors[1]
        p1, p2 = np.array([-b2[1], b2[0]]), np.array([-b1[1], b1[0]])  # (⟂ Q₂, ⟂ Q₁)
        a1, a2 = 2 * math.pi * p1 / float(np.dot(p1, b1)), 2 * math.pi * p2 / float(np.dot(p2, b2))
        base = [("Atomic rows a₁", a1), ("Atomic rows a₂", a2), ("Diagonal a₁ + a₂", a1 + a2),
                ("Diagonal a₁ − a₂", a1 - a2)]
    out: list[tuple[str, float, float]] = []
    for label, v in base:
        length = float(np.hypot(*v))
        if length <= 0:
            continue
        angle = line_angle(math.degrees(math.atan2(v[1], v[0])))
        if not any(same_direction(angle, other) for _name, other, _length in out):
            out.append((label, angle, length))
    return out


def lattice_in_q(vectors: list[np.ndarray], k_factor: float, length_factor: float) -> list[np.ndarray]:
    """Reciprocal vectors (rad/m, from :func:`lattice_vectors` of maps in metres) in the q of a transform: q =
    ``k_factor``/λ in 1/(``length_factor`` m) — e.g. 2π and 1e-10 for q = 2π/λ in 1/Å."""
    return [np.asarray(v, dtype=float) / (2 * math.pi) * k_factor * length_factor for v in vectors]
