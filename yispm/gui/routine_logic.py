# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The language of the Programming interface (user's wish): what makes a routine more than a chain of tools.

* **Front panel** — values asked when Run is pressed (a number, a text, a choice, a folder, yes / no).
* **Decisions** — *If* (the data down the True or the False branch: the other branch's blocks do not run),
  *Select*, *Merge branches*, comparisons, AND / OR / NOT, *Default on error* (an error caught), *Skip file if*,
  *Stop run if*.
* **Numbers** and **Text** — constants, arithmetic, functions, a *Formula* (also on whole images and curves), values
  made, taken apart and merged; texts joined, formatted ({a:.3g}), matched, made of numbers and back.
* **Lists** — ranges, the channels of a file, the maps of a grid, counting, items, appending, averaging images,
  statistics, a list as a curve; *Collect across files* (the blocks after it run once, when every file is done).
* **Structures** — *For loop*, *While loop*, *For each* and *Subroutine*: a diagram of their own (double-click), its
  *Loop iteration* block giving the value carried from one iteration to the next (a shift register), the item, the
  index; its *Loop next* block taking the next value, a result to collect (each iteration's, as a list) and *Continue*.
* **Information** of a file, an image, curves, a grid, their metadata; **Probes** writing values in the messages.

Formulas are read by the program itself (:func:`formula`), never run as code: numbers, the variables, + − × ÷ ^,
comparisons, and / or / not, ``x if c else y`` and a list of functions (:data:`FUNCTIONS`).
"""

from __future__ import annotations

import ast
import dataclasses
import fnmatch
import math
import operator
import re
from pathlib import Path

import numpy as np

from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData, plain_image
from ..core.units import format_quantity, parse_quantity
from .routine_blocks import (ANY, BOOL, CURVES, DATA, FILE, GRID, IMAGE, INACTIVE, LIST, NUMBER, TEXT, VALUES, Block,
                             Failure, Param, Port, SkipFile, StopRun, _choose, _names, channel_of, kind_of, pixel_size,
                             with_values)

# ---------------------------------------------------------------- formulas (read, never run as code)
EXACT_POWER_BITS = 4096  # whole numbers raised exactly up to about this many binary digits; beyond, as decimals


def _power(base, exponent):
    """``base ^ exponent``.  Python raises whole numbers exactly, however large: 9^9^9 (a number of 370 million digits)
    would keep the program busy for hours — such powers are taken as decimals (too large: an error, not a wait)."""
    if isinstance(base, int) and isinstance(exponent, int) \
            and abs(exponent) * max(abs(base).bit_length(), 1) > EXACT_POWER_BITS:
        return float(base) ** float(exponent)
    return operator.pow(base, exponent)


def _reduce(function):
    def call(*args):
        if len(args) == 1:
            return function(np.asarray(args[0], dtype=float))
        return function(np.stack(np.broadcast_arrays(*[np.asarray(a, dtype=float) for a in args])), axis=0)
    return call


FUNCTIONS = {"abs": np.abs, "sqrt": np.sqrt, "exp": np.exp, "ln": np.log, "log": np.log, "log10": np.log10,
             "log2": np.log2, "sin": np.sin, "cos": np.cos, "tan": np.tan, "asin": np.arcsin, "acos": np.arccos,
             "atan": np.arctan, "atan2": np.arctan2, "sinh": np.sinh, "cosh": np.cosh, "tanh": np.tanh,
             "floor": np.floor, "ceil": np.ceil, "round": np.round, "sign": np.sign, "hypot": np.hypot,
             "clip": np.clip, "where": np.where, "isnan": np.isnan, "pow": np.power,
             "min": _reduce(np.nanmin), "max": _reduce(np.nanmax), "mean": lambda a: np.nanmean(np.asarray(a, float)),
             "median": lambda a: np.nanmedian(np.asarray(a, float)), "std": lambda a: np.nanstd(np.asarray(a, float)),
             "sum": lambda a: np.nansum(np.asarray(a, float))}
CONSTANTS = {"pi": math.pi, "e": math.e, "inf": math.inf, "nan": math.nan}
_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: _power}
_COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Eq: operator.eq,
            ast.NotEq: operator.ne}


def formula(text: str, names: tuple[str, ...]) -> ast.Expression:
    """``text`` read as a formula of the variables ``names`` (ValueError: what is wrong in it).  ``^`` is a power."""
    source = str(text).replace("^", "**").strip()
    if not source:
        raise ValueError("The formula is empty")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as error:
        raise ValueError(f"The formula “{text}” cannot be read: {error.msg}") from error
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Call, ast.Name,
               ast.Constant, ast.Load, ast.USub, ast.UAdd, ast.Not, ast.And, ast.Or, *_BINARY, *_COMPARE)
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(f"The formula “{text}”: {type(node).__name__} is not allowed (numbers, variables, "
                             "+ − × ÷ ^, comparisons, and / or / not, x if c else y, functions)")
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
                                               and not node.keywords):
            raise ValueError(f"The formula “{text}”: unknown function (known: {', '.join(sorted(FUNCTIONS))})")
        if isinstance(node, ast.Name) and node.id not in names and node.id not in CONSTANTS \
                and node.id not in FUNCTIONS:
            raise ValueError(f"The formula “{text}”: unknown name “{node.id}” (its variables: {', '.join(names)})")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise ValueError(f"The formula “{text}”: only numbers")
    return tree


def evaluate(tree: ast.AST, values: dict):
    """The value of a formula read by :func:`formula` (numbers or numpy arrays: an image's values, a curve's)."""
    node = tree.body if isinstance(tree, ast.Expression) else tree
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in values:
            return values[node.id]
        return CONSTANTS[node.id]
    if isinstance(node, ast.BinOp):
        return _BINARY[type(node.op)](evaluate(node.left, values), evaluate(node.right, values))
    if isinstance(node, ast.UnaryOp):
        operand = evaluate(node.operand, values)
        return np.logical_not(operand) if isinstance(node.op, ast.Not) else (-operand if isinstance(node.op, ast.USub)
                                                                              else +operand)
    if isinstance(node, ast.BoolOp):
        parts = [evaluate(v, values) for v in node.values]
        combine = np.logical_and if isinstance(node.op, ast.And) else np.logical_or
        result = parts[0]
        for part in parts[1:]:
            result = combine(result, part)
        return result
    if isinstance(node, ast.Compare):
        left, result = evaluate(node.left, values), True
        for op, right_node in zip(node.ops, node.comparators):
            right = evaluate(right_node, values)
            result = np.logical_and(result, _COMPARE[type(op)](left, right))
            left = right
        return result
    if isinstance(node, ast.IfExp):
        return np.where(evaluate(node.test, values), evaluate(node.body, values), evaluate(node.orelse, values))
    if isinstance(node, ast.Call):
        return FUNCTIONS[node.func.id](*[evaluate(a, values) for a in node.args])
    raise ValueError(f"{type(node).__name__} is not allowed in a formula")


def _number(value) -> float:
    array = np.asarray(value, dtype=float)
    if array.size != 1:
        raise ValueError(f"A number was expected, not {array.size} values")
    return float(array.reshape(-1)[0])


def _given(inputs: dict, name: str):
    """The value wired into ``name`` (None: not wired, or from a branch not taken)."""
    value = inputs.get(name, INACTIVE)
    return None if value is INACTIVE else value


def _num_or(inputs: dict, name: str, fallback) -> float:
    value = _given(inputs, name)
    return float(fallback) if value is None else _number(value)


# ---------------------------------------------------------------- front panel
CONTROLS = {"number_control": "value", "text_control": "value", "boolean_control": "value",
            "folder_control": "value", "choice_control": "value"}  # (the setting each one asks at Run)


def choices_of(params: dict) -> list[str]:
    return [c.strip() for c in str(params.get("choices", "")).split(";") if c.strip()]


def _control(output: str):
    def run(inputs, p, state):
        value = state.controls.get(state.node_id, p["value"])
        if output == "Number":
            value = float(value)
        elif output == "Yes":
            value = bool(value)
        else:
            value = str(value)
        return {output: value}
    return run


# ---------------------------------------------------------------- numbers, logic, texts
MATH = {"+": ("A + B", operator.add), "-": ("A − B", operator.sub), "*": ("A × B", operator.mul),
        "/": ("A ÷ B", lambda a, b: a / b if b != 0 else math.nan), "^": ("A ^ B", lambda a, b: a ** b),
        "min": ("smaller of A, B", min), "max": ("larger of A, B", max),
        "mod": ("remainder of A ÷ B", lambda a, b: math.fmod(a, b) if b != 0 else math.nan),
        "hypot": ("√(A² + B²)", math.hypot), "atan2": ("angle of (B, A)", math.atan2)}
FUNCTION_KINDS = {"abs": "|A|", "neg": "−A", "sqrt": "√A", "square": "A²", "inverse": "1 / A", "exp": "exp(A)",
                  "ln": "ln(A)", "log10": "log₁₀(A)", "sin": "sin(A)", "cos": "cos(A)", "tan": "tan(A)",
                  "round": "rounded", "floor": "rounded down", "ceil": "rounded up"}
COMPARE = {">": "A > B", ">=": "A ≥ B", "<": "A < B", "<=": "A ≤ B", "=": "A = B", "!=": "A ≠ B"}
LOGIC = {"and": "A and B", "or": "A or B", "xor": "A or B, not both", "nand": "not (A and B)"}
MATCHES = {"contains": "Contains", "starts": "Starts with", "ends": "Ends with", "equals": "Is", "wildcard":
           "Wildcards (* ?)", "regex": "Regular expression"}


def _function(kind: str, a: float) -> float:
    with np.errstate(all="ignore"):
        return float({"abs": abs, "neg": operator.neg, "sqrt": np.sqrt, "square": lambda v: v * v,
                      "inverse": lambda v: 1.0 / v if v else math.nan, "exp": np.exp, "ln": np.log,
                      "log10": np.log10, "sin": np.sin, "cos": np.cos, "tan": np.tan, "round": round,
                      "floor": math.floor, "ceil": math.ceil}[kind](a))


def _compare(op: str, a, b) -> bool:
    if isinstance(a, str) or isinstance(b, str):
        a, b = str(a), str(b)
    else:
        a, b = _number(a), _number(b)
    return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b, "=": a == b, "!=": a != b}[op]


_FIELD = re.compile(r"\{(\w+)(?::([^{}]*))?\}")


def format_text(template: str, values: dict) -> str:
    """``template`` with its fields {name} or {name:format} replaced by ``values`` (numbers formatted: {a:.3g})."""
    def field(match):
        name, spec = match.group(1), match.group(2) or ""
        if name not in values:
            raise ValueError(f"“{{{name}}}” is not a field of the text (fields: {', '.join(sorted(values))})")
        value = values[name]
        if spec and spec[-1:] in "eEfFgG%" and not isinstance(value, str):
            return format(float(value), spec)
        return format(value, spec) if spec else str(value)
    return _FIELD.sub(field, str(template))


def text_matches(text: str, pattern: str, mode: str, case: bool = False) -> bool:
    if not case and mode != "regex":
        text, pattern = text.lower(), pattern.lower()
    if mode == "contains":
        return pattern in text
    if mode == "starts":
        return text.startswith(pattern)
    if mode == "ends":
        return text.endswith(pattern)
    if mode == "equals":
        return text == pattern
    if mode == "wildcard":
        return fnmatch.fnmatchcase(text, pattern)
    try:
        return re.search(pattern, text, 0 if case else re.IGNORECASE) is not None
    except re.error as error:
        raise ValueError(f"The regular expression “{pattern}”: {error}") from error


def describe(value) -> str:
    """A short description of a value (Probe)."""
    if value is INACTIVE:
        return "not run (branch not taken)"
    if isinstance(value, Failure):
        return f"error: {value.message}"
    kind = kind_of(value)
    if kind == NUMBER:
        return f"{float(value):.6g}"
    if kind == BOOL:
        return "true" if value else "false"
    if kind == TEXT:
        return f"“{value}”"
    if kind == FILE:
        return Path(value).name
    if kind == VALUES:
        return "; ".join(f"{k} = {format_quantity(v[0], v[1], 4)}" for k, v in list(value.items())[:8])
    if kind == IMAGE:
        z = np.asarray(channel_of(value).data, dtype=float)
        finite = z[np.isfinite(z)]
        span = (f", {format_quantity(float(finite.min()), channel_of(value).unit)} … "
                f"{format_quantity(float(finite.max()), channel_of(value).unit)}") if finite.size else ""
        return f"image {z.shape[1]} × {z.shape[0]} px of {channel_of(value).name}{span}"
    if kind == CURVES:
        return f"{len(value.channels)} curve(s) of {len(value.x)} points"
    if kind == GRID:
        shape = np.shape(channel_of(value).data)
        return f"grid {shape[1]} × {shape[0]} of {shape[2]} points"
    if kind == LIST:
        return f"list of {len(value)}: " + ", ".join(describe(v) for v in list(value)[:4]) + (" …" if len(value) > 4
                                                                                            else "")
    return str(value)


# ---------------------------------------------------------------- information
def _metadata(dataset, key: str):
    """The value named ``key`` (case not minded, also part of the name) in the data's information, then its header."""
    wanted = key.strip().lower()
    if not wanted:
        raise ValueError("Type the name of the metadata (e.g. Bias, Setpoint, Date)")

    def search(mapping, prefix=""):
        for name, value in mapping.items():
            label = f"{prefix}{name}"
            if isinstance(value, dict):
                found = search(value, f"{label}>")
                if found is not None:
                    return found
            elif wanted == str(name).lower() or wanted in label.lower():
                return value
        return None

    for source in (getattr(dataset, "info", {}) or {}, getattr(dataset, "metadata", {}) or {}):
        found = search(source)
        if found is not None:
            return found
    raise ValueError(f"No metadata “{key}” in {dataset.name}")


def _metadata_run(inputs, p, state):
    data = inputs["Data"]
    if isinstance(data, Path):  # (a file: its header, without reading an image or curves first; read once per file)
        value, errors = None, []
        for dataset in state.load(data):
            try:
                value = _metadata(dataset, p["key"])
                break
            except ValueError as error:
                errors.append(error)
        if value is None:
            raise errors[0] if errors else ValueError(f"No data in {data.name}")
    else:
        value = _metadata(data, p["key"])
    if isinstance(value, (tuple, list)) and value and isinstance(value[0], (int, float)):
        number, unit = float(value[0]), str(value[1]) if len(value) > 1 else ""
        return {"Number": number, "Text": format_quantity(number, unit, 6)}
    if isinstance(value, (int, float, np.integer, np.floating)):
        return {"Number": float(value), "Text": f"{float(value):g}"}
    text = str(value)
    number, _unit = parse_quantity(text)
    return {"Number": number if math.isfinite(number) else math.nan, "Text": text}


def _file_info(inputs, p, state):
    path = Path(inputs["File"])
    size = float(path.stat().st_size) if path.exists() else math.nan
    modified = ""
    if path.exists():
        import datetime  # (here: only this block needs it)

        modified = datetime.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    return {"Name": path.stem, "Folder": str(path.parent), "Extension": path.suffix.lstrip("."), "Size": size,
            "Number": float(state.index + 1), "Full name": path.name, "Parent folder": path.parent.name,
            "Path": str(path), "Modified": modified}


def _image_info(inputs, p, state):
    image = inputs["Image"]
    z = channel_of(image).data
    dy, dx = pixel_size(image)
    return {"Columns": float(z.shape[1]), "Rows": float(z.shape[0]), "Width": dx * z.shape[1],
            "Height": dy * z.shape[0], "Channel": channel_of(image).label, "Unit": channel_of(image).unit}


def _curves_info(inputs, p, state):
    curves = inputs["Curves"]
    x = np.asarray(curves.x.values, dtype=float)
    finite = x[np.isfinite(x)]
    return {"Count": float(len(curves.channels)), "Points": float(len(x)),
            "X from": float(finite.min()) if finite.size else math.nan,
            "X to": float(finite.max()) if finite.size else math.nan}


def _grid_info(inputs, p, state):
    grid = inputs["Grid"]
    rows, cols, points = np.shape(channel_of(grid).data)
    sweep = np.asarray(grid.sweep.values, dtype=float)
    return {"Columns": float(cols), "Rows": float(rows), "Points": float(points),
            "Sweep from": float(np.nanmin(sweep)), "Sweep to": float(np.nanmax(sweep))}


# ---------------------------------------------------------------- lists
def _range(inputs, p, state):
    start, stop, step = (_num_or(inputs, n, p[k]) for n, k in (("Start", "start"), ("Stop", "stop"), ("Step", "step")))
    if step == 0:
        raise ValueError("The step of a range cannot be 0")
    count = math.floor((stop - start) / step + 1e-9) + 1
    if count > 1_000_000:
        raise ValueError("More than a million numbers in the range")
    return {"List": [start + k * step for k in range(max(0, count))]}


def _number_list(inputs, p, state):
    numbers = []
    for part in re.split(r"[;,\s]+", p["numbers"].strip()):
        if part:
            value, _unit = parse_quantity(part)
            if not math.isfinite(value):
                raise ValueError(f"“{part}” is not a number")
            numbers.append(value)
    return {"List": numbers}


def _channels(inputs, p, state):
    images = [plain_image(d) for d in state.load(inputs["File"]) if isinstance(d, ImageData)]
    found = [dataclasses.replace(d, channels=[c]) for d in images
             for c in _choose(d.channels, p["channel"], p["direction"])]
    if not found:
        raise ValueError(f"no image channel “{p['channel']}” — its channels: "
                         f"{_names([c for d in images for c in d.channels])}")
    return {"List": found}


def _grid_maps(inputs, p, state):
    from .routine_blocks import _grid_image

    grid = inputs["Grid"]
    channel = channel_of(grid)
    every = max(1, int(p["every"]))
    maps = []
    for k in range(0, np.shape(channel.data)[2], every):
        at = format_quantity(float(grid.sweep.values[k]), grid.sweep.unit)
        maps.append(_grid_image(grid, channel.data[:, :, k], f"{channel.name} at {at}", channel.unit, f"map {k + 1}"))
    return {"List": maps}


def _item(inputs, p, state):
    items = list(inputs["List"])
    if not items:
        raise ValueError("The list is empty")
    index = int(_num_or(inputs, "Index", p["index"]))
    if not -len(items) <= index < len(items):
        raise ValueError(f"No item {index} in a list of {len(items)} (0: the first, −1: the last)")
    return {"Item": items[index]}


def _append(inputs, p, state):
    items = list(_given(inputs, "List") or [])
    return {"List": items + [inputs["Item"]]}


def _average_images(inputs, p, state):
    from ..processing.averaging import average_images

    images = [v for v in inputs["List"] if isinstance(v, ImageData)]
    if not images:
        raise ValueError("No image in the list")
    shape = channel_of(images[0]).data.shape
    used = [img for img in images if channel_of(img).data.shape == shape]
    result = average_images([channel_of(img).data for img in used], p["method"], bool(p["align"]),
                            bool(p["offsets"]))
    text = f"{p['method']} of {len(used)} images" + (" (aligned)" if p["align"] else "")
    return {"Image": with_values(used[0], result.values, text, name=f"{channel_of(used[0]).name} ({p['method']})")}


def _list_statistics(inputs, p, state):
    numbers = np.array([_number(v) for v in inputs["List"] if kind_of(v) in (NUMBER, BOOL)], dtype=float)
    finite = numbers[np.isfinite(numbers)]
    if not finite.size:
        raise ValueError("No number in the list")
    unit = p["unit"]
    return {"Values": {"Count": (float(finite.size), ""), "Mean": (float(finite.mean()), unit),
                       "Standard deviation": (float(finite.std()), unit), "Minimum": (float(finite.min()), unit),
                       "Maximum": (float(finite.max()), unit), "Median": (float(np.median(finite)), unit),
                       "Sum": (float(finite.sum()), unit)}}


def _list_to_curve(inputs, p, state):
    y = np.array([_number(v) for v in inputs["Y"]], dtype=float)
    x_given = _given(inputs, "X")
    x = np.array([_number(v) for v in x_given], dtype=float) if x_given is not None else np.arange(1, len(y) + 1.0)
    if len(x) != len(y):
        raise ValueError(f"X has {len(x)} numbers, Y {len(y)}")
    source = state.path or Path("routine")
    return {"Curves": SpectrumData(name=p["name"] or "List", source_path=source, source_format="Routine",
                                   x=Axis(name=p["x_name"] or "Number", unit=p["x_unit"], values=x),
                                   channels=[Channel(name=p["name"] or "Values", unit=p["y_unit"], data=y)])}


def _collect(inputs, p, state):
    state.collected.setdefault(state.node_id, []).append(inputs["Item"])
    return {}


# ---------------------------------------------------------------- decisions
def _if(inputs, p, state):
    data = inputs["Data"]
    return {"True": data, "False": INACTIVE} if bool(inputs["Condition"]) else {"True": INACTIVE, "False": data}


def _merge_branches(inputs, p, state):
    for name in ("A", "B"):
        value = inputs.get(name, INACTIVE)
        if value is not INACTIVE:
            return {"Result": value}
    return {"Result": INACTIVE}


def _default_on_error(inputs, p, state):
    data = inputs.get("Data", INACTIVE)
    if isinstance(data, Failure) or data is INACTIVE:
        if isinstance(data, Failure) and p["tell"]:
            state.tell(f"Caught: {data.message}")
        return {"Result": inputs.get("Fallback", INACTIVE)}
    return {"Result": data}


def _skip_if(inputs, p, state):
    if bool(inputs["Condition"]):
        raise SkipFile(p["reason"] or "Skip file if")
    return {}


def _stop_if(inputs, p, state):
    if bool(inputs["Condition"]):
        raise StopRun(p["reason"] or "Stop run if")
    return {}


# ---------------------------------------------------------------- structures
EMPTY = {"yispm_routine": 1, "name": "", "nodes": [], "wires": []}


def default_body(kind: str) -> dict:
    """The diagram a new loop or subroutine starts with: its iteration (inputs) block wired to its next (outputs)
    block — a loop that passes its value on; a While loop going on while Index < 9 (10 iterations)."""
    if kind == "sub":
        return {"yispm_routine": 1, "name": "", "nodes": [
            {"id": 1, "block": "sub_input", "params": {}, "x": 0, "y": 0},
            {"id": 2, "block": "sub_output", "params": {}, "x": 420, "y": 0}],
            "wires": [{"source": 1, "output": "In 1", "target": 2, "input": "Out 1"}]}
    nodes = [{"id": 1, "block": "loop_iteration", "params": {}, "x": 0, "y": 0},
             {"id": 2, "block": "loop_next", "params": {}, "x": 480, "y": 0}]
    wires = [{"source": 1, "output": "Value", "target": 2, "input": "Value"}]
    if kind == "while":
        nodes.append({"id": 3, "block": "compare", "params": {"op": "<", "b": 9.0}, "x": 240, "y": 140})
        wires += [{"source": 1, "output": "Index", "target": 3, "input": "A"},
                  {"source": 3, "output": "Result", "target": 2, "input": "Continue"}]
    if kind == "foreach":
        wires.append({"source": 1, "output": "Item", "target": 2, "input": "Collect"})
    return {"yispm_routine": 1, "name": "", "nodes": nodes, "wires": wires}


def _failures(result: dict) -> None:
    for value in result.values():
        if isinstance(value, Failure):
            raise ValueError(value.message)


def _loop(kind: str):
    def run(inputs, p, state):
        if state.run_body is None:
            raise ValueError("A loop runs only in a routine")
        value, extra = inputs.get("Start", INACTIVE), inputs.get("Extra", INACTIVE)
        if kind == "for":
            items = range(int(_num_or(inputs, "Count", p["count"])))
        elif kind == "foreach":
            items = list(inputs["List"])
        else:
            items = None
        collected, index = [], 0
        while True:
            if items is not None and index >= len(items):
                break
            if items is None and index >= int(p["most"]):
                raise ValueError(f"While loop: still going after {int(p['most'])} iterations (its Continue never "
                                 "turned false)")
            item = items[index] if kind == "foreach" else INACTIVE
            state.iteration.append(index)
            try:
                result = state.run_body(p["body"], {"Value": value, "Item": item, "Extra": extra,
                                                    "Index": float(index)})
            finally:
                state.iteration.pop()
            _failures(result)
            if result.get("Value", INACTIVE) is not INACTIVE:
                value = result["Value"]
            if result.get("Collect", INACTIVE) is not INACTIVE:
                collected.append(result["Collect"])
            index += 1
            going = result.get("Continue", INACTIVE)
            if going is INACTIVE:
                if items is None:
                    raise ValueError("While loop: wire a Boolean into “Continue” of its Loop next block (false: stop)")
            elif not bool(going):
                break
        return {"Last": value, "All": collected, "Iterations": float(index)}
    return run


def _subroutine(inputs, p, state):
    if state.run_body is None:
        raise ValueError("A subroutine runs only in a routine")
    result = state.run_body(p["body"], {name: inputs.get(name, INACTIVE) for name in ("In 1", "In 2", "In 3")})
    _failures(result)
    return {name: result.get(name, INACTIVE) for name in ("Out 1", "Out 2")}


def body_summary(p: dict) -> str:
    body = p.get("body") or {}
    count = len([n for n in body.get("nodes", []) if n.get("block") not in ("loop_iteration", "loop_next",
                                                                             "sub_input", "sub_output")])
    return f"{count} block(s) inside — double-click"


# ---------------------------------------------------------------- probes
def _probe(inputs, p, state):
    value = inputs.get("Value", INACTIVE)
    where = f"{state.path.name}" if state.path else ""
    if state.iteration:
        where += f", iteration {state.iteration[-1] + 1}"
    state.tell(f"[{p['label'] or 'Probe'}] {where}: {describe(value)}")
    return {"Value": value}


def _message(inputs, p, state):
    state.tell(str(inputs["Text"]))
    return {}


# ---------------------------------------------------------------- formulas on images and curves
def _formula_number(inputs, p, state):
    names = ("a", "b", "c", "d")
    values = {n: _number(inputs[n.upper()]) for n in names if _given(inputs, n.upper()) is not None}
    tree = formula(p["expression"], names)
    missing = [n for n in names if n not in values and any(isinstance(x, ast.Name) and x.id == n
                                                           for x in ast.walk(tree))]
    if missing:
        raise ValueError(f"The formula uses {', '.join(missing)}: wire it")
    result = evaluate(tree, values)
    return {"Result": _number(result) if np.ndim(result) == 0 or np.size(result) == 1 else math.nan}


def _formula_image(inputs, p, state):
    a = inputs["A"]
    z = np.asarray(channel_of(a).data, dtype=float)
    ny, nx = z.shape
    dy, dx = pixel_size(a)
    values = {"A": z, "x": (np.arange(nx)[None, :] + 0.5) * dx * np.ones((ny, 1)),
              "y": ((ny - 1 - np.arange(ny))[:, None] + 0.5) * dy * np.ones((1, nx))}
    b = _given(inputs, "B")
    if b is not None:
        zb = np.asarray(channel_of(b).data, dtype=float)
        if zb.shape != z.shape:
            raise ValueError(f"A has {nx} × {ny} pixels, B {zb.shape[1]} × {zb.shape[0]}")
        values["B"] = zb
    for name in ("c", "d"):
        value = _given(inputs, name.upper())
        if value is not None:
            values[name] = _number(value)
    tree = formula(p["expression"], ("A", "B", "c", "d", "x", "y"))
    with np.errstate(all="ignore"):
        result = np.broadcast_to(np.asarray(evaluate(tree, values), dtype=float), z.shape).copy()
    unit = p["unit"].strip() if p["unit"].strip() else channel_of(a).unit
    return {"Image": with_values(a, result, f"formula {p['expression']}", unit=unit,
                                 name=p["name"].strip() or None)}


def _formula_curves(inputs, p, state):
    from .routine_blocks import _curves_xy

    curves = inputs["Curves"]
    tree = formula(p["expression"], ("x", "y", "c"))
    extra = {"c": _number(inputs["C"])} if _given(inputs, "C") is not None else {}
    channels = []
    for channel, x, y in _curves_xy(curves):
        with np.errstate(all="ignore"):
            result = np.broadcast_to(np.asarray(evaluate(tree, {"x": x, "y": y, **extra}), dtype=float), y.shape)
        meta = dict(channel.meta)
        meta["Processing"] = [*list(meta.get("Processing", [])), f"formula {p['expression']}"]
        channels.append(dataclasses.replace(channel, data=result.copy(), meta=meta,
                                            unit=p["unit"].strip() or channel.unit))
    return {"Curves": dataclasses.replace(curves, channels=channels)}


# ---------------------------------------------------------------- values
def _get_value(inputs, p, state):
    values = inputs["Values"]
    wanted = p["name"].strip().lower()
    for name, (value, _unit) in values.items():
        if name.lower() == wanted:
            return {"Number": float(value)}
    for name, (value, _unit) in values.items():
        if wanted and wanted in name.lower():
            return {"Number": float(value)}
    raise ValueError(f"No value “{p['name']}” (the values: {', '.join(values)})")


def _make_values(inputs, p, state):
    made = {}
    for letter in "ABCD":
        value = _given(inputs, letter)
        if value is not None:
            made[p[f"name_{letter.lower()}"] or letter] = (_number(value), p[f"unit_{letter.lower()}"])
    return {"Values": made}


def _merge_values(inputs, p, state):
    merged = dict(inputs["A"])
    for name, value in (_given(inputs, "B") or {}).items():
        merged[name if name not in merged else f"{name} (B)"] = value
    return {"Values": merged}


# ---------------------------------------------------------------- the catalogue
def _b(name: str = "B", default: float = 0.0, tip: str = "B when its input is not wired") -> Param:
    return Param(name.lower(), f"{name} (not wired)", "float", default, decimals=6, tip=tip)


A_NUM, B_NUM_OPT = Port("A", (NUMBER,)), Port("B", (NUMBER,), optional=True)
ANY_OPT = lambda name: Port(name, (ANY,), optional=True)  # noqa: E731
NUMBER_OUT, BOOL_OUT, TEXT_OUT = Port("Result", NUMBER), Port("Result", BOOL), Port("Text", TEXT)


def catalogue() -> list[Block]:
    def body(kind: str) -> Param:
        return Param("body", "Diagram", "body", default_body(kind))

    loop_ins = (ANY_OPT("Start"), ANY_OPT("Extra"))
    loop_outs = (Port("Last", ANY), Port("All", LIST), Port("Iterations", NUMBER))
    return [
        # ------------------------------------------------------------ front panel
        Block("number_control", "Number control", "Front panel",
              "A number asked when Run is pressed (its label and value on the front panel).", (),
              (Port("Number", NUMBER),), (Param("label", "Label", "text", "A number"),
                                          Param("value", "Value", "float", 1.0, decimals=6)),
              _control("Number"), summary=lambda p: f"{p.get('label')} = {float(p.get('value', 0)):g}", context="top"),
        Block("text_control", "Text control", "Front panel", "A text asked when Run is pressed.", (),
              (Port("Text", TEXT),), (Param("label", "Label", "text", "A text"), Param("value", "Value", "text", "")),
              _control("Text"), summary=lambda p: f"{p.get('label')} = “{p.get('value')}”", context="top"),
        Block("boolean_control", "Yes / no control", "Front panel", "A yes / no asked when Run is pressed.", (),
              (Port("Yes", BOOL),), (Param("label", "Label", "text", "Yes or no"),
                                     Param("value", "Value", "bool", True)),
              _control("Yes"), summary=lambda p: f"{p.get('label')}: {'yes' if p.get('value') else 'no'}",
              context="top"),
        Block("choice_control", "Choice control", "Front panel",
              "One of a list of choices (typed: a; b; c), asked when Run is pressed: a text.", (),
              (Port("Text", TEXT),), (Param("label", "Label", "text", "A choice"),
                                      Param("choices", "Choices", "text", "first; second; third"),
                                      Param("value", "Value", "text", "first")),
              _control("Text"), summary=lambda p: f"{p.get('label')}: {p.get('value')}", context="top"),
        Block("folder_control", "Folder control", "Front panel",
              "A folder asked when Run is pressed: wire it into the Folder of saving blocks.", (),
              (Port("Text", TEXT),), (Param("label", "Label", "text", "Results folder"),
                                      Param("value", "Value", "folder", "")),
              _control("Text"), summary=lambda p: f"{p.get('label')}: {Path(p.get('value') or '?').name}",
              context="top"),
        # ------------------------------------------------------------ structures
        Block("for_loop", "For loop", "Structures",
              "Its diagram run Count times (double-click to draw it): the value carried from one iteration to the "
              "next (starting with Start), Extra the same each time, each iteration's Collect gathered in All.",
              (*loop_ins, Port("Count", (NUMBER,), optional=True)), loop_outs,
              (Param("count", "Count (not wired)", "int", 10, minimum=0, maximum=10_000_000), body("for")),
              _loop("for"), summary=lambda p: f"× {p.get('count')} — " + body_summary(p), structure="for"),
        Block("while_loop", "While loop", "Structures",
              "Its diagram run again and again while its Continue is true (double-click to draw it); the value "
              "carried from one iteration to the next, each Collect gathered in All.",
              loop_ins, loop_outs,
              (Param("most", "At most", "int", 10000, minimum=1, maximum=10_000_000, suffix=" iterations"),
               body("while")),
              _loop("while"), summary=body_summary, structure="while"),
        Block("for_each", "For each", "Structures",
              "Its diagram run for each item of a list (double-click to draw it): the item and its index, the value "
              "carried from one item to the next, each Collect gathered in All.",
              (Port("List", (LIST,)), *loop_ins), loop_outs, (body("foreach"),), _loop("foreach"),
              summary=body_summary,
              structure="foreach"),
        Block("subroutine", "Subroutine", "Structures",
              "A diagram of its own used as one block (double-click to draw it; Save it to use it in other routines): "
              "In 1–3 go into it, Out 1–2 come out.",
              (ANY_OPT("In 1"), ANY_OPT("In 2"), ANY_OPT("In 3")), (Port("Out 1", ANY), Port("Out 2", ANY)),
              (Param("title", "Name", "text", "Subroutine"), body("sub")), _subroutine,
              summary=lambda p: f"{p.get('title')}: " + body_summary(p), structure="sub"),
        Block("loop_iteration", "Loop iteration", "Loop body",
              "In a loop's diagram: the value carried from the iteration before (Start the first time), the item (For "
              "each), Extra, and the index of the iteration (0 the first).",
              (), (Port("Value", ANY), Port("Item", ANY), Port("Extra", ANY), Port("Index", NUMBER)), context="loop"),
        Block("loop_next", "Loop next", "Loop body",
              "In a loop's diagram: the value for the next iteration (its last one comes out of the loop), a result "
              "to collect (All: one per iteration) and Continue (false: the loop stops).",
              (ANY_OPT("Value"), ANY_OPT("Collect"), Port("Continue", (BOOL,), optional=True)), (), context="loop"),
        Block("sub_input", "Subroutine inputs", "Subroutine body", "In a subroutine's diagram: what goes into it.",
              (), (Port("In 1", ANY), Port("In 2", ANY), Port("In 3", ANY)), context="sub"),
        Block("sub_output", "Subroutine outputs", "Subroutine body", "In a subroutine's diagram: what comes out of it.",
              (ANY_OPT("Out 1"), ANY_OPT("Out 2")), (), context="sub"),
        # ------------------------------------------------------------ decisions
        Block("if", "If", "Decisions",
              "The data go down the True or the False branch as the condition is: the blocks of the other branch do "
              "not run (for this file).  Merge branches joins them again.",
              (Port("Condition", (BOOL,)), Port("Data", (ANY,))), (Port("True", ANY), Port("False", ANY)), (), _if),
        Block("select", "Select", "Decisions", "A if the condition is true, else B (both made).",
              (Port("Condition", (BOOL,)), Port("A", (ANY,)), Port("B", (ANY,))), (Port("Result", ANY),), (),
              lambda i, p, s: {"Result": i["A"] if bool(i["Condition"]) else i["B"]}),
        Block("merge", "Merge branches", "Decisions",
              "Whichever of A and B ran (the two branches of an If joined again).",
              (ANY_OPT("A"), ANY_OPT("B")), (Port("Result", ANY),), (), _merge_branches, inactive_ok=True),
        Block("compare", "Compare", "Decisions", "Compares two numbers (or texts): A > B, A ≥ B, A = B…",
              (Port("A", (NUMBER, TEXT)), Port("B", (NUMBER, TEXT), optional=True)), (BOOL_OUT,),
              (Param("op", "Is", "choice", ">", COMPARE), _b()),
              lambda i, p, s: {"Result": _compare(p["op"], i["A"], i["B"] if _given(i, "B") is not None
                                                  else p["b"])},
              summary=lambda p: COMPARE.get(p.get("op"), "").replace("B", f"{float(p.get('b', 0)):g}")),
        Block("in_range", "In range", "Decisions", "Whether X lies between Low and High.",
              (Port("X", (NUMBER,)), Port("Low", (NUMBER,), optional=True), Port("High", (NUMBER,), optional=True)),
              (BOOL_OUT,), (_b("Low", 0.0), _b("High", 1.0)),
              lambda i, p, s: {"Result": _num_or(i, "Low", p["low"]) <= _number(i["X"]) <= _num_or(i, "High",
                                                                                                    p["high"])},
              summary=lambda p: f"{float(p.get('low', 0)):g} ≤ X ≤ {float(p.get('high', 0)):g}"),
        Block("logic", "And / Or", "Decisions", "A and B, A or B, one of them only…",
              (Port("A", (BOOL,)), Port("B", (BOOL,))), (BOOL_OUT,), (Param("op", "Operation", "choice", "and", LOGIC),),
              lambda i, p, s: {"Result": {"and": bool(i["A"]) and bool(i["B"]), "or": bool(i["A"]) or bool(i["B"]),
                                          "xor": bool(i["A"]) != bool(i["B"]),
                                          "nand": not (bool(i["A"]) and bool(i["B"]))}[p["op"]]},
              summary=lambda p: LOGIC.get(p.get("op"), "")),
        Block("not", "Not", "Decisions", "True becomes false and back.", (Port("A", (BOOL,)),), (BOOL_OUT,), (),
              lambda i, p, s: {"Result": not bool(i["A"])}),
        Block("boolean", "Yes / no", "Decisions", "A constant: true or false.", (), (BOOL_OUT,),
              (Param("value", "Value", "bool", True),), lambda i, p, s: {"Result": bool(p["value"])},
              summary=lambda p: "true" if p.get("value") else "false"),
        Block("default_on_error", "Default on error", "Decisions",
              "The data if the blocks before could make them, else Fallback (the error caught: the file goes on).",
              (Port("Data", (ANY,)), ANY_OPT("Fallback")), (Port("Result", ANY),),
              (Param("tell", "Write the error in the messages", "bool", True),), _default_on_error, inactive_ok=True,
              errors_ok=True),
        Block("skip_if", "Skip file if", "Decisions", "This file left out when the condition is true (not a failure).",
              (Port("Condition", (BOOL,)),), (), (Param("reason", "Reason", "text", ""),), _skip_if),
        Block("stop_if", "Stop run if", "Decisions", "The run ends after this file when the condition is true.",
              (Port("Condition", (BOOL,)),), (), (Param("reason", "Reason", "text", ""),), _stop_if),
        # ------------------------------------------------------------ numbers
        Block("number", "Number", "Numbers", "A constant number.", (), (NUMBER_OUT,),
              (Param("value", "Value", "float", 1.0, decimals=9, minimum=-1e300, maximum=1e300),),
              lambda i, p, s: {"Result": float(p["value"])}, summary=lambda p: f"{float(p.get('value', 0)):g}"),
        Block("math", "Arithmetic", "Numbers", "A + B, A − B, A × B, A ÷ B, A ^ B, the smaller, the larger…",
              (A_NUM, B_NUM_OPT), (NUMBER_OUT,), (Param("op", "Operation", "choice", "+", {k: v[0] for k, v in
                                                                                          MATH.items()}), _b()),
              lambda i, p, s: {"Result": float(MATH[p["op"]][1](_number(i["A"]), _num_or(i, "B", p["b"])))},
              summary=lambda p: MATH.get(p.get("op"), ("",))[0].replace("B", f"{float(p.get('b', 0)):g}")),
        Block("function", "Function", "Numbers", "|A|, −A, √A, A², 1/A, exp, ln, log₁₀, sin, cos, tan, rounded…",
              (A_NUM,), (NUMBER_OUT,), (Param("op", "Function", "choice", "abs", FUNCTION_KINDS),),
              lambda i, p, s: {"Result": _function(p["op"], _number(i["A"]))},
              summary=lambda p: FUNCTION_KINDS.get(p.get("op"), "")),
        Block("formula", "Formula", "Numbers",
              "A formula of a, b, c, d (e.g. sqrt(a^2 + b^2) / c, a if a > 0 else -a): + − * / ^, comparisons, and / "
              "or / not, functions (sqrt, exp, ln, log10, sin, cos, atan2, min, max, round…), pi, e.",
              (Port("A", (NUMBER,), optional=True), Port("B", (NUMBER,), optional=True),
               Port("C", (NUMBER,), optional=True), Port("D", (NUMBER,), optional=True)), (NUMBER_OUT,),
              (Param("expression", "Formula", "text", "a * 2"),), _formula_number,
              summary=lambda p: p.get("expression", "")),
        Block("get_value", "Get a value", "Numbers", "One of the values (e.g. “RMS” of Roughness) as a number.",
              (Port("Values", (VALUES,)),), (Port("Number", NUMBER),), (Param("name", "Value", "text", "Mean",
                                                                              tip="Its name (or part of it)"),),
              _get_value, summary=lambda p: p.get("name", "")),
        Block("make_values", "Make values", "Numbers", "Up to four numbers as named values (for a table).",
              (Port("A", (NUMBER,), optional=True), Port("B", (NUMBER,), optional=True),
               Port("C", (NUMBER,), optional=True), Port("D", (NUMBER,), optional=True)), (Port("Values", VALUES),),
              tuple(q for letter in "abcd" for q in (Param(f"name_{letter}", f"Name of {letter.upper()}", "text",
                                                           letter.upper()),
                                                     Param(f"unit_{letter}", f"Unit of {letter.upper()}", "text", ""))),
              _make_values),
        Block("merge_values", "Merge values", "Numbers", "The values of A and of B together.",
              (Port("A", (VALUES,)), Port("B", (VALUES,), optional=True)), (Port("Values", VALUES),), (),
              _merge_values),
        # ------------------------------------------------------------ text
        Block("text", "Text", "Text", "A constant text.", (), (TEXT_OUT,), (Param("value", "Text", "text", ""),),
              lambda i, p, s: {"Text": p["value"]}, summary=lambda p: f"“{p.get('value', '')}”"),
        Block("join_text", "Join texts", "Text", "A and B joined (with a separator).",
              (Port("A", (ANY,)), Port("B", (ANY,))), (TEXT_OUT,), (Param("separator", "Separator", "text", "_"),),
              lambda i, p, s: {"Text": f"{i['A']}{p['separator']}{i['B']}"}),
        Block("format_text", "Format text", "Text",
              "A text with fields: {a} {b} {c} (wired), {file}, {n} (the file's number), {i} (the iteration); numbers "
              "formatted as asked: {a:.3g}, {b:.2f}.",
              (ANY_OPT("A"), ANY_OPT("B"), ANY_OPT("C")), (TEXT_OUT,),
              (Param("template", "Text", "text", "{file}: {a:.4g}"),),
              lambda i, p, s: {"Text": format_text(p["template"], {
                  **{k.lower(): v for k, v in i.items() if v is not INACTIVE},
                  "file": s.path.stem if s.path else "", "n": s.index + 1,
                  "i": s.iteration[-1] + 1 if s.iteration else 0})},
              summary=lambda p: p.get("template", "")),
        Block("text_match", "Text matches", "Text", "Whether a text contains, starts with, ends with… a pattern "
                                                    "(e.g. a file name with “dIdV”).",
              (Port("Text", (TEXT,)),), (BOOL_OUT,),
              (Param("mode", "Test", "choice", "contains", MATCHES), Param("pattern", "Pattern", "text", ""),
               Param("case", "Case matters", "bool", False)),
              lambda i, p, s: {"Result": text_matches(str(i["Text"]), p["pattern"], p["mode"], bool(p["case"]))},
              summary=lambda p: f"{MATCHES.get(p.get('mode'), '')} “{p.get('pattern')}”"),
        Block("number_to_text", "Number to text", "Text", "A number written as a text (with its unit and prefix: "
                                                          "5.16 nm).",
              (Port("Number", (NUMBER,)),), (TEXT_OUT,),
              (Param("unit", "Unit", "text", ""), Param("digits", "Digits", "int", 4, minimum=1, maximum=15)),
              lambda i, p, s: {"Text": format_quantity(_number(i["Number"]), p["unit"], int(p["digits"]))}),
        Block("text_to_number", "Text to number", "Text", "A text read as a number (“5 nm” → 5e-9).",
              (Port("Text", (TEXT,)),), (Port("Number", NUMBER),), (),
              lambda i, p, s: {"Number": parse_quantity(str(i["Text"]))[0]}),
        # ------------------------------------------------------------ lists
        Block("range", "Range", "Lists", "The numbers from Start to Stop by Step (e.g. 0, 0.5 … 5).",
              (Port("Start", (NUMBER,), optional=True), Port("Stop", (NUMBER,), optional=True),
               Port("Step", (NUMBER,), optional=True)), (Port("List", LIST),),
              (Param("start", "Start", "float", 0.0, decimals=6), Param("stop", "Stop", "float", 9.0, decimals=6),
               Param("step", "Step", "float", 1.0, decimals=6)),
              _range, summary=lambda p: f"{float(p.get('start', 0)):g} … {float(p.get('stop', 0)):g} by "
                                        f"{float(p.get('step', 1)):g}"),
        Block("number_list", "List of numbers", "Lists", "Numbers typed (1, 2, 5 or 10 mV; 20 mV…).", (),
              (Port("List", LIST),), (Param("numbers", "Numbers", "text", "1, 2, 3"),), _number_list,
              summary=lambda p: p.get("numbers", "")),
        Block("channels", "Channels of a file", "Lists", "Every image channel of a file (named, in a direction) as a "
                                                         "list of images (e.g. the frames of a movie).",
              (Port("File", (FILE,)),), (Port("List", LIST),),
              (Param("channel", "Channels", "text", "", tip="Their name (or part of it); empty: all"),
               Param("direction", "Scan direction", "choice", "any",
                     {"any": "Any", "forward": "Forward", "backward": "Backward"})), _channels),
        Block("grid_maps", "Maps of a grid", "Lists", "The maps of a grid (one per sweep value) as a list of images.",
              (Port("Grid", (GRID,)),), (Port("List", LIST),),
              (Param("every", "Every", "int", 1, minimum=1, maximum=100000, suffix=" map(s)"),), _grid_maps),
        Block("count", "Count", "Lists", "How many items a list has.", (Port("List", (LIST,)),), (NUMBER_OUT,), (),
              lambda i, p, s: {"Result": float(len(i["List"]))}),
        Block("item", "Item of a list", "Lists", "The item at an index (0 the first, −1 the last).",
              (Port("List", (LIST,)), Port("Index", (NUMBER,), optional=True)), (Port("Item", ANY),),
              (Param("index", "Index (not wired)", "int", 0, minimum=-10_000_000, maximum=10_000_000),), _item,
              summary=lambda p: f"[{p.get('index')}]"),
        Block("append", "Append", "Lists", "The list with the item added at its end (no list: a list of one).",
              (Port("List", (LIST,), optional=True), Port("Item", (ANY,))), (Port("List", LIST),), (), _append),
        Block("join_lists", "Join lists", "Lists", "The items of A then those of B.",
              (Port("A", (LIST,)), Port("B", (LIST,))), (Port("List", LIST),), (),
              lambda i, p, s: {"List": list(i["A"]) + list(i["B"])}),
        Block("reverse_list", "Reverse list", "Lists", "The items in the opposite order.", (Port("List", (LIST,)),),
              (Port("List", LIST),), (), lambda i, p, s: {"List": list(i["List"])[::-1]}),
        Block("average_images", "Average images", "Lists",
              "The images of a list averaged pixel by pixel (mean or median), aligned first if chosen.",
              (Port("List", (LIST,)),), (Port("Image", IMAGE),),
              (Param("method", "Average", "choice", "mean", {"mean": "Mean", "median": "Median"}),
               Param("align", "Align them first", "bool", False), Param("offsets", "Match their offsets", "bool",
                                                                       False)),
              _average_images, summary=lambda p: p.get("method", "")),
        Block("list_statistics", "Statistics of a list", "Lists", "Count, mean, standard deviation, minimum, maximum, "
                                                                  "median, sum of a list of numbers.",
              (Port("List", (LIST,)),), (Port("Values", VALUES),), (Param("unit", "Their unit", "text", ""),),
              _list_statistics),
        Block("list_to_curve", "List to curve", "Lists", "A list of numbers (Y; X optional, else 1, 2, 3…) as a curve "
                                                         "— e.g. a value of every file against its number.",
              (Port("Y", (LIST,)), Port("X", (LIST,), optional=True)), (Port("Curves", CURVES),),
              (Param("name", "Name", "text", "Values"), Param("y_unit", "Y unit", "text", ""),
               Param("x_name", "X name", "text", "File"), Param("x_unit", "X unit", "text", "")), _list_to_curve),
        Block("collect", "Collect across files", "Lists",
              "Gathers what it receives from every file into one list: the blocks after it run once, when every file "
              "is done (e.g. the average of all the images, a value against the file's number).",
              (Port("Item", (ANY,)),), (Port("List", LIST),), (), _collect, context="top", output=True),
        # ------------------------------------------------------------ information
        Block("file_info", "File information", "Information",
              "The file's name (without its extension), folder, extension, size (bytes), its number in the run, its "
              "full name (with the extension), the name of its folder alone, its whole path and when it was last "
              "changed (2026-11-30 14:15:00) — its parts: Part of a text, Scan text, Number in text.",
              (Port("File", (FILE,)),), (Port("Name", TEXT), Port("Folder", TEXT), Port("Extension", TEXT),
                                         Port("Size", NUMBER), Port("Number", NUMBER), Port("Full name", TEXT),
                                         Port("Parent folder", TEXT), Port("Path", TEXT), Port("Modified", TEXT)), (),
              _file_info),
        Block("image_info", "Image information", "Information", "The image's pixels, size, channel and unit.",
              (Port("Image", (IMAGE,)),), (Port("Columns", NUMBER), Port("Rows", NUMBER), Port("Width", NUMBER),
                                           Port("Height", NUMBER), Port("Channel", TEXT), Port("Unit", TEXT)), (),
              _image_info),
        Block("curves_info", "Curves information", "Information", "How many curves, their points, their X range.",
              (Port("Curves", (CURVES,)),), (Port("Count", NUMBER), Port("Points", NUMBER), Port("X from", NUMBER),
                                             Port("X to", NUMBER)), (), _curves_info),
        Block("grid_info", "Grid information", "Information", "The grid's points and sweep.",
              (Port("Grid", (GRID,)),), (Port("Columns", NUMBER), Port("Rows", NUMBER), Port("Points", NUMBER),
                                         Port("Sweep from", NUMBER), Port("Sweep to", NUMBER)), (), _grid_info),
        Block("metadata", "Metadata value", "Information",
              "A value of the file's header or information (e.g. Bias, Setpoint, Temperature, Date): as a number (SI) "
              "and as a text — of the data read, or of a file straight from the Files block.",
              (Port("Data", DATA + (FILE,)),), (Port("Number", NUMBER), Port("Text", TEXT)),
              (Param("key", "Name", "text", "Bias", tip="Its name, or part of it (case not minded)"),),
              _metadata_run, summary=lambda p: p.get("key", "")),
        # ------------------------------------------------------------ formulas on data
        Block("formula_image", "Image formula", "Arithmetic",
              "A new image computed pixel by pixel from A (and B, c, d; x, y: the pixel's place): e.g. "
              "log10(abs(A)), A - 0.5*B, where(A > c, A, c), A * exp(-(x^2 + y^2) / d).",
              (Port("A", (IMAGE,)), Port("B", (IMAGE,), optional=True), Port("C", (NUMBER,), optional=True),
               Port("D", (NUMBER,), optional=True)), (Port("Image", IMAGE),),
              (Param("expression", "Formula", "text", "A"), Param("unit", "Unit", "text", "", tip="Empty: A's"),
               Param("name", "Channel name", "text", "", tip="Empty: A's")),
              _formula_image, summary=lambda p: p.get("expression", "")),
        Block("formula_curves", "Curve formula", "Curves",
              "Every curve's Y computed from x, y (and c): e.g. y / max(y), y - c*x, log10(abs(y)).",
              (Port("Curves", (CURVES,)), Port("C", (NUMBER,), optional=True)), (Port("Curves", CURVES),),
              (Param("expression", "Formula", "text", "y"), Param("unit", "Unit", "text", "", tip="Empty: the "
                                                                                                  "curves'")),
              _formula_curves, summary=lambda p: p.get("expression", "")),
        # ------------------------------------------------------------ probes
        Block("probe", "Probe", "Probes", "Writes what flows along its wire in the messages (for each file, each "
                                          "iteration) and passes it on.",
              (ANY_OPT("Value"),), (Port("Value", ANY),), (Param("label", "Label", "text", "Probe"),), _probe,
              inactive_ok=True, errors_ok=True, output=True, summary=lambda p: p.get("label", "")),
        Block("message", "Message", "Probes", "Writes a text in the messages (e.g. made by Format text).",
              (Port("Text", (TEXT,)),), (), (), _message),
    ]
