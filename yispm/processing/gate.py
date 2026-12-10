# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gate dependent STS (Advanced process ▸ Gate dependent STS analysis), no GUI code.

Spectra measured at several gate voltages (one file each) become one map of the signal against bias and gate — a
line spectroscopy whose place along the line is the gate voltage (:class:`~yispm.core.data.GridData` with
``line_axis`` = the gate, :func:`gate_map`):

* the gate voltage of each file from its name (:func:`gates_from_filenames`: "Vg=-10V", "gate_2.5V",
  "STS_-40V_001", or the number that changes between the names) or from a key of its header
  (:func:`gate_from_header`, :func:`header_gate_keys` lists the candidates);
* files named like a chosen one (:func:`similar_files`: the same name with another gate voltage);
* the spectra interpolated on one bias axis — the bias range common to every file, as many points as the files
  have there (their median) — rows in increasing gate, files measured at the same gate averaged; every channel
  and sweep direction kept;
* the gate recalibrated with a formula (:func:`compile_formula`: e.g. "(x - 0.8) * 7.2e15") or into the carrier
  density of a gated stack (:class:`GateStack`: dielectric layers in series, the quantum capacitance of graphene),
  the map's derivative along the gate or the magnitude of its gradient (:func:`gate_derivative`).
"""

from __future__ import annotations

import ast
import dataclasses
import math
import re
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ..core.data import Axis, Channel, GridData, SpectrumData
from ..core.units import format_quantity, parse_unit
from .spectra import derivative_unit, nanmean, resample

GATE_FORMAT = "Gate dependent STS"  # source_format of the maps: opened in a gate window
MAX_BIAS_POINTS = 10000
GATE_KEYWORD = re.compile(r"(?i)(?:gate|vg)")
_NUMBER = r"[+\-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-]?\d+)?"
_VOLT_UNITS = r"kilov(?:olt)?s?|milliv(?:olt)?s?|microv(?:olt)?s?|nanov(?:olt)?s?|volts?|kv|mv|[uµμ]v|nv|v"
_VOLT_SCALES = {"v": 1.0, "volt": 1.0, "volts": 1.0, "mv": 1e-3, "milliv": 1e-3, "millivolt": 1e-3,
                "millivolts": 1e-3, "uv": 1e-6, "microv": 1e-6, "microvolt": 1e-6, "microvolts": 1e-6,
                "nv": 1e-9, "nanov": 1e-9, "nanovolt": 1e-9, "nanovolts": 1e-9, "kv": 1e3, "kilov": 1e3,
                "kilovolt": 1e3, "kilovolts": 1e3}


# --------------------------------------------------------------------- gate from file names
def _volts(value: str, unit: str) -> float | None:
    """``value`` (text) in volts, with ``unit`` (V, mV...; "" = V); None for another unit."""
    try:
        number = float(value)
    except ValueError:
        return None
    unit = unit.strip().lower().replace("µ", "u").replace("μ", "u").replace("_", "")
    scale = 1.0 if not unit else _VOLT_SCALES.get(unit)
    return number * scale if scale is not None and math.isfinite(number) else None


def filename_tokens(stem: str) -> list[dict]:
    """The numbers of a file name (without extension), each with its value in V (a unit after it: V, mV...), its
    place and the text around it (``context``: the text before and after it, up to the next numbers, and its unit).
    A number followed by a word that is not a voltage unit (e.g. "12K") is left out."""
    number, unit = re.compile(rf"(?P<value>{_NUMBER})"), re.compile(rf"(?i)^[\s_]*(?P<unit>{_VOLT_UNITS})(?![A-Za-z])")
    tokens = []
    for match in number.finditer(stem):
        end, unit_text, unit_length = match.end(), "", 0
        found = unit.match(stem[end:])
        if found is not None:
            unit_text, unit_length = found.group("unit"), found.end()
        else:
            rest = stem[end:]
            if rest[:1].isalpha() or (rest[:1].isspace() and rest.lstrip()[:1].isalpha()):
                continue  # (e.g. "12K", "3 nm": not a voltage)
        value = _volts(match.group("value"), unit_text)
        if value is None:
            continue
        tokens.append({"value": value, "start": match.start(), "value_end": end, "end": end + unit_length,
                       "unit": unit_text.strip().lower().replace("µ", "u").replace("μ", "u")})
    for k, token in enumerate(tokens):
        before = tokens[k - 1]["end"] if k else 0
        after = tokens[k + 1]["start"] if k + 1 < len(tokens) else len(stem)
        token["context"] = (re.sub(r"\s+", "", stem[before:token["start"]].lower()),
                            re.sub(r"\s+", "", stem[token["end"]:after].lower()), token["unit"])
    return tokens


def gate_from_filename(name: str) -> float | None:
    """The gate voltage written in a file name, in V: "Vg=-10V", "gate_2.5mV", "-3V_gate"..., else the number
    nearest to the word "gate" / "Vg"; None without one."""
    stem = Path(name).stem
    tail = r"(?!(?:[A-Za-z0-9.]|\s+[A-Za-zµμ]))"
    for pattern in (rf"(?i)(?:^|[^a-z0-9])(?:gate|vg)(?![a-z0-9])(?:\s*[:=_]\s*|\s*)(?P<value>{_NUMBER})"
                    rf"(?:[\s_]*(?P<unit>{_VOLT_UNITS}))?{tail}",
                    rf"(?i)(?:^|[^a-z0-9])(?P<value>{_NUMBER})(?:[\s_]*(?P<unit>{_VOLT_UNITS}))?{tail}"
                    rf"(?:\s*[:=_]\s*|\s+)(?:gate|vg)(?:$|[^a-z0-9])"):
        match = re.search(pattern, stem)
        if match is not None:
            value = _volts(match.group("value"), match.group("unit") or "")
            if value is not None:
                return value
    tokens = filename_tokens(stem)
    keywords = list(GATE_KEYWORD.finditer(stem))
    if not tokens or not keywords:
        return None
    best, best_distance, best_keyword = None, math.inf, False
    for token in tokens:
        end = token["value_end"]
        if not token["unit"] and end < len(stem) and stem[end].isalpha():
            continue
        near = GATE_KEYWORD.search(f"{token['context'][0]} {token['context'][1]}") is not None
        distance = min(token["start"] - k.end() if k.end() < token["start"] else
                       (k.start() - token["end"] if k.start() > token["end"] else 0) for k in keywords)
        if distance < best_distance or (distance == best_distance and near and not best_keyword):
            best, best_distance, best_keyword = token["value"], distance, near
    if best is None or (best_distance > 12 and not best_keyword):
        return None
    return float(best)


def gates_from_filenames(names: list[str]) -> list[float] | None:
    """The gate voltage of each file from the names (in V): written with "gate" / "Vg" (:func:`gate_from_filename`),
    else the number that varies between the names — the same place in every name (from its end or its start) or
    the same text around it.  None if the names do not give one for every file (at least two different values)."""
    if not names:
        return None
    stems = [Path(n).stem for n in names]
    direct = [gate_from_filename(n) for n in names]
    if all(v is not None for v in direct):
        return [float(v) for v in direct]
    tokens = [filename_tokens(s) for s in stems]
    best, best_score = None, -1

    def consider(candidate: list[float | None], bonus: int) -> None:
        nonlocal best, best_score
        merged = []
        for known, value in zip(direct, candidate):
            if known is not None:
                if value is not None and not math.isclose(value, known, rel_tol=1e-9, abs_tol=1e-12):
                    return
                merged.append(known)
            elif value is None or not math.isfinite(value):
                return
            else:
                merged.append(float(value))
        unique = len({round(v, 12) for v in merged})
        if unique < 2:
            return
        score = sum(v is not None for v in candidate) * 100 + unique + bonus
        if score > best_score:
            best, best_score = merged, score

    longest = max((len(t) for t in tokens), default=0)
    for k in range(1, longest + 1):  # the k-th number from the end of each name
        consider([t[-k]["value"] if len(t) >= k else None for t in tokens], max(0, 40 - k))
    for k in range(longest):  # from the start
        consider([t[k]["value"] if len(t) > k else None for t in tokens], max(0, 25 - k))
    by_context: dict[tuple, list[float | None]] = {}
    for f, file_tokens in enumerate(tokens):  # the same text around the number in every name (e.g. "Test_+1V")
        counts: dict[tuple, int] = {}
        for token in file_tokens:
            counts[token["context"]] = counts.get(token["context"], 0) + 1
        for token in file_tokens:
            if counts[token["context"]] == 1:
                by_context.setdefault(token["context"], [None] * len(names))[f] = token["value"]
    for (left, right, unit), values in by_context.items():
        bonus = 120 + (120 if GATE_KEYWORD.search(f"{left} {right}") else 0) + (30 if unit else 0)
        consider(values, bonus)
    return best


# ------------------------------------------------------------------------- gate from headers
def _normal(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def _name_unit(label: str) -> tuple[str, str]:
    """``"Gate Voltage (V)"`` / ``"Gate [mV]"`` -> (name, unit)."""
    match = re.match(r"^(.*?)\s*[(\[]([^()\[\]]*)[)\]]\s*$", str(label).strip())
    return (match.group(1).strip(), match.group(2).strip()) if match else (str(label).strip(), "")


def flat_header(metadata: dict, prefix: str = "") -> dict[str, str]:
    """A file's header (nested dicts allowed) as {"Section>Key": "value text"}."""
    out: dict[str, str] = {}
    for key, value in (metadata or {}).items():
        name = f"{prefix}>{key}" if prefix else str(key)
        if isinstance(value, dict):
            out.update(flat_header(value, name))
        elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
            out[name] = str(value)
    return out


def _value_in_volts(text: str, unit: str = "") -> float | None:
    """The number at the start of a header value, in V (a unit after it, or ``unit``: V, mV, uV...; none: V)."""
    match = re.match(rf"^\s*[:=]?\s*(?P<value>{_NUMBER.replace('[eE]', '[eEdD]')})\s*(?:[(\[]\s*)?(?P<unit>[A-Za-zµμ]+)?",
                     str(text))
    if match is None:
        return None
    value = match.group("value").replace("D", "E").replace("d", "e")
    for candidate in (match.group("unit") or "", unit):
        if candidate:
            volts = _volts(value, candidate)
            if volts is not None:
                return volts
            scale, base = parse_unit(candidate)
            if base == "V":
                return float(value) * scale
    return _volts(value, "")


def gate_from_header(metadata: dict, key: str, path: Path | None = None) -> float | None:
    """The gate voltage (V) given by ``key`` in a file's header: the entry of that name (its unit in brackets
    optional, e.g. "Gate Voltage" finds "Gate Voltage (V)"); without it, a line "key = value" or "key<TAB>value" at
    the top of the file ``path`` (text files).  None if not found."""
    want, want_unit = _name_unit(key)
    wanted = _normal(want)
    if not wanted:
        return None
    for name, value in flat_header(metadata).items():
        base, unit = _name_unit(name)
        last = base.split(">")[-1]
        if wanted in (_normal(base), _normal(last), _normal(name)):
            volts = _value_in_volts(value, unit or want_unit)
            if volts is not None:
                return volts
    if path is None:
        return None
    try:
        with open(path, "rb") as handle:
            head = handle.read(256 * 1024).decode("latin-1")
    except OSError:
        return None
    lines = head.splitlines()
    for k, line in enumerate(lines):
        parts = re.split(r"\s*[:=\t]\s*", line.strip().lstrip("#;!%/ "), maxsplit=1)
        if not parts[0]:
            continue
        base, unit = _name_unit(parts[0])
        if _normal(base) != wanted:
            continue
        text = parts[1] if len(parts) > 1 and parts[1] else (lines[k + 1] if k + 1 < len(lines) else "")
        volts = _value_in_volts(text, unit or want_unit)
        if volts is not None:
            return volts
    return None


def header_gate_keys(headers: list[dict]) -> list[str]:
    """Header entries that could hold the gate voltage: a number in every file, not the same in all of them;
    names with "gate" / "Vg" / "back" first."""
    flat = [flat_header(h) for h in headers]
    if not flat:
        return []
    alone = re.compile(rf"^\s*{_NUMBER}\s*(?:[(\[]?\s*[A-Za-zµμ]{{0,8}}\s*[)\]]?)?\s*$")  # a number (+ unit) alone

    keys = []
    for key in flat[0]:
        if not all(alone.match(f.get(key, "")) for f in flat):  # (not a date, a time, a list of numbers...)
            continue
        values = [_value_in_volts(f.get(key, ""), _name_unit(key)[1]) for f in flat]
        if any(v is None for v in values) or len({round(v, 12) for v in values}) < 2:
            continue
        keys.append(key)
    gate_like = re.compile(r"(?i)gate|vg|back")
    return sorted(keys, key=lambda k: (gate_like.search(k) is None, k.lower()))


# ------------------------------------------------------------------------------- similar files
def filename_pattern(name: str) -> str:
    """A file name with its gate voltage replaced by a mark, and the other whole numbers without a unit (counters of
    the acquisition software) by another: files of the same series have the same pattern ("sts_vg=<var:v>_<n>.dat"
    for "STS_Vg=-10V_003.dat")."""
    path = Path(name)
    stem, suffix = path.stem.strip().lower(), path.suffix.lower()
    tokens = filename_tokens(stem)
    if tokens:
        def score(k: int, token: dict) -> int:
            value = 120 if token["unit"] else 0
            value += 220 if GATE_KEYWORD.search(f"{token['context'][0]} {token['context'][1]}") else 0
            value += (45 if k == len(tokens) - 1 else 0) + (8 if k == 0 else 0)
            before = stem[token["start"] - 1] if token["start"] else ""
            after = stem[token["end"]] if token["end"] < len(stem) else ""
            value += 18 if not before or before in "_-+ .()[]{}" else (-10 if before.isalnum() else 0)
            value += 18 if not after or after in "_-+ .()[]{}" else (-10 if after.isalnum() else 0)
            return value
        k = max(range(len(tokens)), key=lambda i: (score(i, tokens[i]), i))
        parts, last = [], 0
        for j, token in enumerate(tokens):
            text = stem[token["start"]:token["value_end"]]
            if j == k:
                mark = f"<var:{token['unit']}>" if token["unit"] else "<var>"
            elif not token["unit"] and text.isdigit():
                mark = "<n>"
            else:
                continue
            parts.append(stem[last:token["start"]] + mark)
            last = token["end"]
        return re.sub(r"\s+", "", "".join(parts) + stem[last:]) + suffix
    match = re.match(r"^(?P<prefix>.*?)(?P<sep>[_\-\s])(?P<token>[a-z]+)$", stem)
    if match and match.group("prefix"):
        return f"{match.group('prefix')}{match.group('sep')}<var>{suffix}"
    return re.sub(_NUMBER, "<num>", stem) + suffix


def similar_files(seeds: list[Path], listed: list[Path]) -> list[Path]:
    """The ``listed`` files named like one of ``seeds`` (:func:`filename_pattern`), in their order, and the seeds."""
    patterns = {filename_pattern(p.name) for p in seeds}
    out = [p for p in listed if filename_pattern(p.name) in patterns]
    return out + [p for p in seeds if p not in out]


# ---------------------------------------------------------------------------------- the map
def _on_grid(x: np.ndarray, y: np.ndarray, grid: np.ndarray) -> np.ndarray:
    """y(x) interpolated at ``grid`` within each run of measured points (no value across a gap or outside)."""
    out = np.full(grid.shape, np.nan)
    measured = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
    if measured.size < 2:
        return out
    for run in np.split(measured, np.flatnonzero(np.diff(measured) > 1) + 1):
        if run.size < 2:
            continue
        xs, ys = x[run], y[run]
        inside = (grid >= xs.min()) & (grid <= xs.max()) & np.isnan(out)
        if inside.any():
            out[inside] = resample(xs, ys, grid[inside])
    return out


def _x_of(spectrum: SpectrumData, channel: Channel) -> np.ndarray:
    return np.asarray(channel.x if channel.x is not None else spectrum.x.values, dtype=float)


def gate_map(spectra: list[SpectrumData], gates: list[float], name: str = "Gate map",
             gate_source: str = "file names") -> GridData:
    """The map of the ``spectra`` (one per file, measured at ``gates``, in V) against bias and gate: a line
    spectroscopy whose place along the line is the gate (``line_axis``), every channel (and sweep direction) that
    every file has, on the bias range common to them all (as many points as the files have there: their median),
    rows in increasing gate, files at the same gate averaged.  ValueError if they cannot make one."""
    if len(spectra) != len(gates):
        raise ValueError("One gate voltage per file is needed")
    if len(spectra) < 2:
        raise ValueError("Select at least two spectrum files")
    if any(not math.isfinite(float(g)) for g in gates):
        raise ValueError("Every file needs a gate voltage")
    first = spectra[0]
    sweep_base = parse_unit(first.x.unit)[1]
    other = [s.name for s in spectra if parse_unit(s.x.unit)[1] != sweep_base]
    if other:
        raise ValueError(f"The files are not swept in the same quantity ({first.x.unit or 'no unit'} in {first.name}; "
                         f"not in {', '.join(other[:4])})")
    notes = []
    labels = []  # (name, direction) of the channels every file has, in one unit
    for channel in first.channels:
        key = (channel.name, channel.direction)
        if key in labels:
            continue
        found = [next((c for c in s.channels if (c.name, c.direction) == key), None) for s in spectra]
        if any(c is None for c in found):
            notes.append(f"{channel.label}: not in every file, left out")
        elif len({parse_unit(c.unit)[1] for c in found}) > 1:
            notes.append(f"{channel.label}: in other units in some files, left out")
        else:
            labels.append(key)
    if not labels:
        raise ValueError("The files have no channel in common (same name and sweep direction)")
    lows, highs, counts = [], [], []
    for s in spectra:
        for key in labels:
            channel = next(c for c in s.channels if (c.name, c.direction) == key)
            x = _x_of(s, channel)
            measured = x[np.isfinite(x) & np.isfinite(np.asarray(channel.data, dtype=float))]
            if measured.size < 2:
                raise ValueError(f"{s.name}: fewer than two measured points in {channel.label}")
            lows.append(measured.min())
            highs.append(measured.max())
    low, high = max(lows), min(highs)
    if not low < high:
        raise ValueError(f"The files have no bias range in common (from {format_quantity(low, first.x.unit)} to "
                         f"{format_quantity(high, first.x.unit)})")
    for s in spectra:
        x = np.unique(_x_of(s, next(c for c in s.channels if (c.name, c.direction) == labels[0])))
        counts.append(max(2, int(np.count_nonzero((x >= low) & (x <= high)))))
    points = int(round(float(np.median(counts))))
    if points > MAX_BIAS_POINTS:
        points = MAX_BIAS_POINTS
        notes.append(f"bias axis limited to {MAX_BIAS_POINTS} points")
    bias = np.linspace(low, high, points)
    gates = np.asarray(gates, dtype=float)
    order = np.argsort(gates, kind="stable")
    groups: list[list[int]] = []
    for index in order:
        if groups and abs(gates[index] - gates[groups[-1][0]]) <= max(1e-15, 1e-12 * max(abs(gates[index]),
                                                                                          abs(gates[groups[-1][0]]))):
            groups[-1].append(int(index))
        else:
            groups.append([int(index)])
    if len(groups) < 2:
        raise ValueError("At least two different gate voltages are needed")
    replicates = sum(len(g) - 1 for g in groups)
    if replicates:
        notes.append(f"{replicates} file(s) at a gate voltage measured before: averaged with it")
    channels = []
    for key in labels:
        rows = []
        for group in groups:
            stack = []
            for index in group:
                s = spectra[index]
                channel = next(c for c in s.channels if (c.name, c.direction) == key)
                stack.append(_on_grid(_x_of(s, channel), np.asarray(channel.data, dtype=float), bias))
            rows.append(nanmean(np.stack(stack), axis=0))
        source = next(c for c in first.channels if (c.name, c.direction) == key)
        channels.append(Channel(name=key[0], unit=source.unit, direction=key[1],
                                data=np.asarray(rows, dtype=float)[np.newaxis], meta=dict(source.meta)))
    gate_values = np.array([float(np.mean(gates[g])) for g in groups])
    files = [str(spectra[i].source_path) for g in groups for i in g]
    missing = int(np.count_nonzero(~np.isfinite(channels[0].data)))
    if missing:
        notes.append(f"{missing} point(s) of {channels[0].label} not measured (left blank)")
    step = np.diff(gate_values)
    info = {"Gate dependent STS of": f"{len(spectra)} files", "Folder": str(Path(first.source_path).parent),
            "Gate from": gate_source,
            "Gate": f"{format_quantity(gate_values[0], 'V', 5)} … {format_quantity(gate_values[-1], 'V', 5)} "
                    f"({len(gate_values)} values" + (", uneven steps)" if step.size and not
                                                     np.allclose(step, step.mean(), rtol=1e-3) else ")"),
            first.x.name: f"{format_quantity(low, first.x.unit, 5)} … {format_quantity(high, first.x.unit, 5)} "
                          f"({points} points)"}
    for k, note in enumerate(notes, start=1):
        info[f"Note {k}"] = note
    metadata = {GATE_FORMAT: {"Files": files, "Gate values (V)": [float(gates[i]) for g in groups for i in g],
                              "Gate from": gate_source, "Files per gate": [len(g) for g in groups]}}
    return GridData(name=name, source_path=Path(first.source_path), source_format=GATE_FORMAT, channels=channels,
                    metadata=metadata, info=info, sweep=Axis(name=first.x.name, unit=first.x.unit, values=bias),
                    line_axis=Axis(name="Gate", unit="V", values=gate_values))


def is_gate_map(dataset) -> bool:
    """A map made by :func:`gate_map` (or a window made of one: zoom, recalibration...)."""
    return isinstance(dataset, GridData) and (dataset.source_format == GATE_FORMAT
                                              or GATE_FORMAT in (dataset.metadata or {}))


# ------------------------------------------------------------------------------- formulas
_FUNCTIONS = {"abs": np.abs, "sqrt": np.sqrt, "log": np.log, "ln": np.log, "log10": np.log10, "exp": np.exp,
              "sin": np.sin, "cos": np.cos, "tan": np.tan, "asin": np.arcsin, "acos": np.arccos, "atan": np.arctan,
              "sinh": np.sinh, "cosh": np.cosh, "tanh": np.tanh, "floor": np.floor, "ceil": np.ceil,
              "sign": np.sign, "pow": np.power, "min": np.minimum, "max": np.maximum}
_OPERATORS = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.divide, ast.Pow: np.power,
              ast.Mod: np.mod}
FORMULA_HELP = ("x: the value; + − * / ** (power) %; numbers (1.5e-3), pi, e; abs, sqrt, log (ln), log10, exp, sin, "
                "cos, tan, asin, acos, atan, sinh, cosh, tanh, floor, ceil, sign, round, pow, min, max")


def compile_formula(text: str) -> Callable[[np.ndarray], np.ndarray]:
    """A formula of x (e.g. "(x - 0.8) * 7.2e15", "log10(abs(x))") as a function of arrays; only numbers, x, pi,
    e, the operators and the functions of :data:`FORMULA_HELP`.  ValueError for anything else."""
    text = (text or "").strip() or "x"
    try:
        tree = ast.parse(text, mode="eval").body
    except SyntaxError as exc:
        raise ValueError(f"The formula is not valid: {exc.msg}") from None

    def check(node: ast.AST) -> None:
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float)) or isinstance(node.value, bool):
                raise ValueError("Only numbers are allowed in the formula")
        elif isinstance(node, ast.Name):
            if node.id not in ("x", "pi", "e"):
                raise ValueError(f"Unknown name {node.id!r} in the formula (use x for the value)")
        elif isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, (ast.UAdd, ast.USub)):
                raise ValueError("Unknown operator in the formula")
            check(node.operand)
        elif isinstance(node, ast.BinOp):
            if type(node.op) not in _OPERATORS:
                raise ValueError("Unknown operator in the formula")
            check(node.left)
            check(node.right)
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or (node.func.id not in _FUNCTIONS and node.func.id != "round"):
                raise ValueError(f"Unknown function in the formula ({ast.unparse(node.func)})")
            if node.keywords or not node.args:
                raise ValueError(f"{node.func.id}() takes its values in brackets, without names")
            for argument in node.args:
                check(argument)
        else:
            raise ValueError(f"Not allowed in a formula: {ast.unparse(node)}")

    check(tree)

    def evaluate(node: ast.AST, x: np.ndarray):
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.Name):
            return x if node.id == "x" else (math.pi if node.id == "pi" else math.e)
        if isinstance(node, ast.UnaryOp):
            value = evaluate(node.operand, x)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            return _OPERATORS[type(node.op)](evaluate(node.left, x), evaluate(node.right, x))
        args = [evaluate(argument, x) for argument in node.args]
        if node.func.id == "round":
            return np.round(args[0], int(args[1]) if len(args) > 1 else 0)
        function = _FUNCTIONS[node.func.id]
        if node.func.id in ("min", "max") and len(args) > 2:
            result = args[0]
            for value in args[1:]:
                result = function(result, value)
            return result
        return function(*args)

    def formula(values) -> np.ndarray:
        x = np.asarray(values, dtype=float)
        with np.errstate(all="ignore"):
            out = np.broadcast_to(np.asarray(evaluate(tree, x), dtype=float), x.shape).astype(float)
        bad = np.isfinite(x) & ~np.isfinite(out)
        if bad.any():
            raise ValueError(f"The formula has no value at x = {float(x[bad].flat[0]):.6g}")
        return out

    formula.text = text
    return formula


def is_identity(text: str | None) -> bool:
    return not text or text.replace(" ", "") == "x"


def monotonic(values: np.ndarray) -> int:
    """+1 if the finite ``values`` strictly increase, −1 if they strictly decrease, 0 otherwise."""
    step = np.diff(np.asarray(values, dtype=float)[np.isfinite(values)])
    if step.size and np.all(step > 0):
        return 1
    if step.size and np.all(step < 0):
        return -1
    return 0


# ----------------------------------------------------------------------------- carrier density
EPSILON_0 = 8.8541878128e-12      # F/m (CODATA 2018)
ELEMENTARY_CHARGE = 1.602176634e-19  # C
HBAR = 1.054571817e-34            # J s
ELECTRON_MASS = 9.1093837015e-31  # kg
DENSITY_SCALE = 1e16              # m⁻² in one 10¹² cm⁻²
DENSITY_LABEL, DENSITY_UNIT = "n", "10¹² cm⁻²"
# Gate dielectrics and a typical static relative permittivity (hBN: out of plane, bulk); change ε to your own
DIELECTRICS = {"hBN": 3.76, "SiO₂": 3.9, "Al₂O₃": 9.0, "HfO₂": 20.0, "Si₃N₄": 7.5, "PMMA": 2.6, "Vacuum / air": 1.0}
# What is gated: how its own density of states adds (a quantum capacitance in series with the dielectrics)
GATED_SAMPLES = {"monolayer": "Monolayer graphene (quantum capacitance, v_F)",
                 "bilayer": "Bilayer graphene (quantum capacitance, m*)",
                 "none": "Geometric capacitance only (as a metal)"}
GATE_MODELS = {"formula": "Formula", "simple": "Graphene / hBN / SiO₂ / Si⁺⁺", "stack": "Dielectric stack (layers)"}


@dataclasses.dataclass
class DielectricLayer:
    """One dielectric between the sample and the gate: its name, thickness (nm) and relative permittivity."""

    material: str = "SiO₂"
    thickness_nm: float = 285.0
    permittivity: float = 3.9


@dataclasses.dataclass
class GateStack:
    """The carrier density that a back gate puts in the sample (Recalibrate gate voltage ▸ Model): the dielectric
    layers between the sample and the gate (from the sample down) are parallel-plate capacitors in series,
    C = ε₀ / Σ tᵢ/εᵢ, and n = C (Vg − V₀)/e, V₀ the gate voltage of charge neutrality (the Dirac point) — electrons
    for n > 0.  The sample's own density of states adds its quantum capacitance in series: monolayer graphene
    Vg − V₀ = e n / C + ħ v_F √(π|n|) / e (solved exactly for n), bilayer graphene C_Q = 2 e² m* / (π ħ²) (a
    constant density of states), none: the geometric capacitance alone.  ``kind``: "simple" (Graphene / hBN /
    SiO₂ / Si⁺⁺: an hBN layer on SiO₂) or "stack" (layers of its own) — how the window shows it."""

    layers: list[DielectricLayer] = dataclasses.field(default_factory=lambda: [
        DielectricLayer("hBN", 20.0, DIELECTRICS["hBN"]), DielectricLayer("SiO₂", 285.0, DIELECTRICS["SiO₂"])])
    neutrality: float = 0.0        # V
    sample: str = "monolayer"
    fermi_velocity: float = 1.0e6  # m/s (monolayer graphene)
    effective_mass: float = 0.033  # in mₑ (bilayer graphene)
    kind: str = "simple"

    def check(self) -> None:
        """ValueError for a stack that is not one: no layer, a negative thickness, a permittivity ≤ 0."""
        if not self.layers or all(layer.thickness_nm <= 0 for layer in self.layers):
            raise ValueError("The dielectric between the sample and the gate must have a thickness")
        for layer in self.layers:
            if not (math.isfinite(layer.thickness_nm) and layer.thickness_nm >= 0):
                raise ValueError(f"{layer.material}: its thickness must be 0 or more")
            if not (math.isfinite(layer.permittivity) and layer.permittivity > 0):
                raise ValueError(f"{layer.material}: its permittivity ε must be above 0")
        if self.sample == "monolayer" and not self.fermi_velocity > 0:
            raise ValueError("The Fermi velocity must be above 0")
        if self.sample == "bilayer" and not self.effective_mass > 0:
            raise ValueError("The effective mass must be above 0")

    def capacitance(self) -> float:
        """The geometric capacitance of the dielectrics per area, F/m² (layers in series)."""
        self.check()
        return EPSILON_0 / sum(layer.thickness_nm * 1e-9 / layer.permittivity for layer in self.layers)

    def total_capacitance(self) -> float:
        """With the quantum capacitance of a bilayer (constant) in series; the dielectrics' alone otherwise (a
        monolayer's depends on the density: :meth:`formula` solves it)."""
        geometric = self.capacitance()
        if self.sample != "bilayer":
            return geometric
        quantum = 2 * ELEMENTARY_CHARGE ** 2 * self.effective_mass * ELECTRON_MASS / (math.pi * HBAR ** 2)
        return 1.0 / (1.0 / geometric + 1.0 / quantum)

    def per_volt(self) -> float:
        """The density per volt of gate, in 10¹² cm⁻² (a monolayer: far from neutrality, as the dielectrics alone)."""
        return self.total_capacitance() / ELEMENTARY_CHARGE / DENSITY_SCALE

    def formula(self) -> str:
        """n in 10¹² cm⁻² as a formula of x, the gate voltage in V (for :func:`compile_formula`)."""
        shift = (f"x - {self.neutrality:.10g}" if self.neutrality > 0 else
                 f"x + {-self.neutrality:.10g}" if self.neutrality < 0 else "x")
        if self.sample != "monolayer":
            return f"({shift}) * {self.per_volt():.10g}"
        # a s² + b s = |V| for s = √|n| (m⁻¹): a = e / C (V m²), b = ħ v_F √π / e (V m); n = sign(V) s²
        a = ELEMENTARY_CHARGE / self.capacitance()
        b = HBAR * self.fermi_velocity * math.sqrt(math.pi) / ELEMENTARY_CHARGE
        return (f"sign({shift}) * ((sqrt({b * b:.10g} + {4 * a:.10g} * abs({shift})) - {b:.10g}) / {2 * a:.10g}) ** 2"
                f" / {DENSITY_SCALE:.0e}")

    def describe(self) -> str:
        """In words, for the processing line: the stack, its capacitance, the neutrality and the sample."""
        layers = " / ".join(f"{layer.material} {layer.thickness_nm:g} nm" for layer in self.layers
                            if layer.thickness_nm > 0)
        sample = {"monolayer": f"monolayer graphene, v_F = {self.fermi_velocity / 1e6:g}×10⁶ m/s",
                  "bilayer": f"bilayer graphene, m* = {self.effective_mass:g} mₑ",
                  "none": "geometric capacitance"}.get(self.sample, self.sample)
        return (f"carrier density n from {layers} (C = {self.capacitance() * 1e5:.4g} nF/cm²), neutrality at "
                f"{self.neutrality:g} V, {sample}")

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "GateStack":
        data = dict(data or {})
        known = {field.name for field in dataclasses.fields(cls)}
        layers = [DielectricLayer(**{k: v for k, v in layer.items()
                                     if k in {f.name for f in dataclasses.fields(DielectricLayer)}})
                  for layer in data.pop("layers", []) if isinstance(layer, dict)]
        stack = cls(**{k: v for k, v in data.items() if k in known and k != "layers"})
        if layers:
            stack.layers = layers
        return stack


# ----------------------------------------------------------------------------- derivatives
GATE_DERIVATIVES = {"off": "Off", "gate": "d/d(Gate)", "gradient": "|∇| (bias and gate)"}


def _along(data: np.ndarray, x: np.ndarray, axis: int) -> np.ndarray:
    """d(data)/dx along ``axis`` (``x`` in any order, its values distinct)."""
    x = np.asarray(x, dtype=float)
    if x.size < 2:
        return np.full(data.shape, np.nan)
    order = np.argsort(x, kind="stable")
    moved = np.moveaxis(np.asarray(data, dtype=float), axis, 0)[order]
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.gradient(moved, x[order], axis=0)
    out = np.empty_like(result)
    out[order] = result
    return np.moveaxis(out, 0, axis)


def gate_derivative(data: np.ndarray, gate: np.ndarray, bias: np.ndarray, kind: str, label: str, unit: str,
                    gate_quantity: tuple[str, str] = ("Gate", "V"), bias_quantity: tuple[str, str] = ("Bias", "V")
                    ) -> tuple[np.ndarray, str, str]:
    """The map ``data`` (gates × bias) derived (:data:`GATE_DERIVATIVES`): along the gate, or the magnitude of its
    gradient √((∂/∂V)² + (∂/∂Vg)²) (where only one is known: its magnitude); with its name and unit."""
    if kind == "gate":
        return (_along(data, gate, 0), f"d({label})/d({gate_quantity[0]})",
                derivative_unit(unit, gate_quantity[1]))
    if kind == "gradient":
        d_gate, d_bias = _along(data, gate, 0), _along(data, bias, 1)
        with np.errstate(invalid="ignore", over="ignore"):
            both = np.hypot(d_gate, d_bias)
        out = np.where(np.isfinite(d_gate) & np.isfinite(d_bias), both,
                       np.where(np.isfinite(d_bias), np.abs(d_bias), np.abs(d_gate)))
        same = parse_unit(gate_quantity[1]) == parse_unit(bias_quantity[1])
        return out, f"|∇({label})|", derivative_unit(unit, bias_quantity[1]) if same else ""
    return data, label, unit
