# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The blocks of the Programming interface (user's wish): each one of the program's own tools — the same functions the
menus use (the image processing steps, geometry, Fourier transform, analysis, curve and grid tools) — as a block with
typed inputs and outputs and its settings, to be wired into a routine (:mod:`.routine_engine`) and run on many files.

* The data flowing along the wires (:data:`TYPES`): a *file*, an *image* (an :class:`~yispm.core.data.ImageData` of one
  channel, processed), *curves* (a :class:`~yispm.core.data.SpectrumData`), a *grid* (a
  :class:`~yispm.core.data.GridData` of one channel) and *values* (named numbers with their units: what an analysis
  measures, gathered into a table).
* :class:`Block`: a tool — title, category, inputs, outputs, settings (:class:`Param`) and the function that runs it
  on its inputs (``run(inputs, params, state)``); a few (tables) also finish once every file is done.
* :data:`BLOCKS` / :data:`CATEGORIES`: every block, by category, in the order of the palette — these, the logic,
  numbers, texts, lists, loops and subroutines of :mod:`.routine_logic` and the further tools of :mod:`.routine_tools`.
* While a routine runs, a wire may carry :data:`INACTIVE` (the branch of an *If* not taken: the blocks after it do not
  run) or a :class:`Failure` (a block that could not run: its error flows on, to *Default on error* or to an output,
  which then reports the file failed).
"""

from __future__ import annotations

import copy
import csv
import dataclasses
import fnmatch
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..core.compat import trapezoid as _trapezoid
from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData, plain_image
from ..core.session import not_reserved
from ..core.units import format_quantity, parse_quantity
from ..processing import geometry
from ..processing import image as image_processing
from ..processing.defects import REMOVE_SCARS, SCAR_KINDS
from ..processing.filters import RANK_FILTER, RANK_FILTERS, RANK_SIZES
from ..processing.terraces import TERRACE_LEVEL, TERRACE_MODES

# ---------------------------------------------------------------- data types
FILE, IMAGE, CURVES, GRID, VALUES = "file", "image", "curves", "grid", "values"
NUMBER, BOOL, TEXT, LIST, ANY = "number", "boolean", "text", "list", "any"
DATA = (IMAGE, CURVES, GRID)  # (what a "save" or "show" block takes)
TYPES = {FILE: "File", IMAGE: "Image", CURVES: "Curves", GRID: "Grid", VALUES: "Values", NUMBER: "Number",
         BOOL: "Boolean", TEXT: "Text", LIST: "List", ANY: "Anything"}
TYPE_COLOURS = {FILE: "#8d6e63", IMAGE: "#e67e22", CURVES: "#2e86de", GRID: "#8e44ad", VALUES: "#27ae60",
                NUMBER: "#0097a7", BOOL: "#c62828", TEXT: "#d81b60", LIST: "#37474f", ANY: "#9e9e9e"}


class _Inactive:
    """What a wire carries from the branch of an *If* not taken: the blocks it reaches do not run (for this file)."""
    _one = None

    def __new__(cls):
        if cls._one is None:
            cls._one = super().__new__(cls)
        return cls._one

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "INACTIVE"


INACTIVE = _Inactive()


@dataclass(frozen=True)
class Failure:
    """A block that could not run: its error, carried on along the wires (to *Default on error*, or to an output block,
    which reports the file failed with it)."""
    message: str


class SkipFile(Exception):
    """*Skip file if*: this file left out (not a failure)."""


class StopRun(Exception):
    """*Stop run if*: the run ends after this file."""


def kind_of(value) -> str:
    """The type of a value flowing along a wire (:data:`TYPES`)."""
    if isinstance(value, Path):
        return FILE
    if isinstance(value, ImageData):
        return IMAGE
    if isinstance(value, SpectrumData):
        return CURVES
    if isinstance(value, GridData):
        return GRID
    if isinstance(value, dict):
        return VALUES
    if isinstance(value, (bool, np.bool_)):
        return BOOL
    if isinstance(value, (int, float, np.integer, np.floating)):
        return NUMBER
    if isinstance(value, str):
        return TEXT
    if isinstance(value, (list, tuple)):
        return LIST
    return ANY


def accepts(port_types: tuple[str, ...], value) -> bool:
    """Whether an input taking ``port_types`` takes ``value`` (a number also where a boolean is taken, and back)."""
    if ANY in port_types:
        return True
    kind = kind_of(value)
    return kind in port_types or (kind == NUMBER and BOOL in port_types) or (kind == BOOL and NUMBER in port_types)
RESULTS_FOLDER = "YiSPM results"  # (an output block without a folder: this folder next to each file)


@dataclass(frozen=True)
class Param:
    """A setting of a block.  ``kind``: "int", "float", "choice" (``choices``: key -> name), "bool", "text",
    "quantity" (a number with its unit or SI prefix, e.g. "100 mV", as typed), "folder", "save_file", "files"
    (a list of paths), "colormap"."""
    key: str
    label: str
    kind: str
    default: Any
    choices: dict[str, str] | None = None
    minimum: float = -1e12
    maximum: float = 1e12
    decimals: int = 3
    suffix: str = ""
    tip: str = ""

    def valid(self, value) -> Any:
        """``value`` as this setting takes it (its default when it cannot be)."""
        try:
            if self.kind == "int":
                return int(min(max(int(value), self.minimum), self.maximum))
            if self.kind == "float":
                number = float(value)
                return float(min(max(number, self.minimum), self.maximum)) if math.isfinite(number) else self.default
            if self.kind == "choice":
                return value if value in (self.choices or {}) else self.default
            if self.kind == "bool":
                return bool(value)
            if self.kind == "files":
                return [str(v) for v in value] if isinstance(value, (list, tuple)) else list(self.default)
            if self.kind == "body":  # (a loop's or a subroutine's diagram: a routine as a dict)
                return value if isinstance(value, dict) and "nodes" in value else dict(self.default)
            return str(value) if value is not None else self.default
        except (TypeError, ValueError):
            return self.default


@dataclass(frozen=True)
class Port:
    """An input or an output of a block: its name and the data types it takes (an output: one)."""
    name: str
    types: tuple[str, ...]
    optional: bool = False

    def __post_init__(self):
        if isinstance(self.types, str):  # (an output: its one type)
            object.__setattr__(self, "types", (self.types,))


@dataclass(frozen=True)
class Block:
    key: str
    title: str
    category: str
    description: str
    inputs: tuple[Port, ...] = ()
    outputs: tuple[Port, ...] = ()
    params: tuple[Param, ...] = ()
    run: Callable[[dict, dict, RunState], dict] | None = None
    finish: Callable[[dict, RunState, int], None] | None = None  # (once every file is done: e.g. write a table)
    summary: Callable[[dict], str] | None = None                 # (a line shown on the block: its main settings)
    structure: str = ""        # a loop or a subroutine: "for", "while", "foreach", "sub" (a diagram of its own)
    context: str = ""          # "loop" / "sub": only in such a diagram; "top": only in the routine itself
    inactive_ok: bool = False  # runs although an input comes from a branch not taken (Merge branches, Probe)
    errors_ok: bool = False    # takes the errors of the blocks before it (Default on error, Probe)
    output: bool = False       # an output although it has outputs (Probe, Collect across files...)

    def defaults(self) -> dict[str, Any]:
        return {p.key: copy.deepcopy(p.default) for p in self.params}  # (a list, a diagram: each block its own)

    def checked(self, params: dict) -> dict[str, Any]:
        """``params`` with every setting valid (missing ones: their default)."""
        return {p.key: p.valid(params[p.key]) if p.key in params else copy.deepcopy(p.default) for p in self.params}

    def param(self, key: str) -> Param:
        return next(p for p in self.params if p.key == key)

    def is_output(self) -> bool:
        """A block that saves, shows or gathers (nothing goes out of it, or marked so): what a routine runs for."""
        return self.output or (not self.outputs and bool(self.inputs) and self.key != "loop_next"
                               and self.key != "sub_output")


@dataclass
class RunState:
    """What a routine's blocks share while it runs: the file being processed, the files written, the tables gathered,
    the windows shown."""
    path: Path | None = None
    index: int = 0
    count: int = 0
    open_window: Callable[[Any], object] | None = None   # (the program: shows a dataset in a window)
    written: list[Path] = field(default_factory=list)
    tables: dict[int, list[dict]] = field(default_factory=dict)
    shown: dict[int, int] = field(default_factory=dict)
    first_folder: Path | None = None
    node_id: int = 0                                     # (the block running)
    controls: dict[int, Any] = field(default_factory=dict)        # (the front panel's values, by block)
    iteration: list[int] = field(default_factory=list)            # (the loops running: their iteration, innermost last)
    log: Callable[[str], None] | None = None                      # (Probe, Message: the editor's messages)
    messages: list[str] = field(default_factory=list)
    run_body: Callable[[dict, dict], dict] | None = None          # (a loop's or a subroutine's diagram run)
    open_3d: Callable[[Any], object] | None = None                # (the program: a window's 3D view)
    collected: dict[int, list] = field(default_factory=dict)       # (Collect across files: by block)
    texts: dict[int, list[str]] = field(default_factory=dict)      # (Write text file: its lines, by block)
    cache: dict = field(default_factory=dict)                      # (diagrams of loops read once)
    _loaded: dict = field(default_factory=dict)

    def begin(self, path: Path, index: int) -> None:
        self.path, self.index = Path(path), index
        self._loaded.clear()  # (one file's data at a time in memory)
        if self.first_folder is None:
            self.first_folder = Path(path).parent

    def tell(self, text: str) -> None:
        """A message of the routine (Probe, Message): kept in the report and shown at once in the editor."""
        self.messages.append(text)
        if self.log is not None:
            self.log(text)

    def load(self, path: Path) -> list:
        """The datasets of ``path`` (read once per file, whatever the number of blocks reading it)."""
        key = str(path)
        if key not in self._loaded:
            from ..io.registry import load_file  # (here: the readers are imported when a routine runs)

            self._loaded[key] = load_file(path)
        return self._loaded[key]


# ---------------------------------------------------------------- helpers
def _safe(text: str) -> str:
    """``text`` usable in a file name."""
    return not_reserved(re.sub(r'[\\/:*?"<>|]+', "-", str(text)).strip(" .") or "data")


def channel_of(dataset) -> Channel:
    if not dataset.channels:
        raise ValueError(f"{dataset.name}: no data")
    return dataset.channels[0]


def output_path(params: dict, state: RunState, dataset, extension: str) -> Path:
    """Where an output block writes: its folder (empty: :data:`RESULTS_FOLDER` next to the file), the name made of its
    pattern ({file}, {name}, {channel}, {n}); never the file read."""
    source = state.path or Path(dataset.source_path)
    # After every file (the blocks after Collect across files) no file is being read: next to the first file read,
    # as the table — never the program's working folder.
    beside = state.path.parent if state.path else (state.first_folder or source.parent)
    folder = Path(params.get("_folder") or params.get("folder") or (beside / RESULTS_FOLDER))
    channel = dataset.channels[0].name if getattr(dataset, "channels", None) else ""
    pattern = params.get("_name") or params.get("pattern") or "{file}_{channel}"
    iteration = state.iteration[-1] + 1 if state.iteration else 0
    try:
        name = pattern.format(file=source.stem, name=getattr(dataset, "name", source.stem), channel=channel,
                              n=state.index + 1, i=iteration)
    except (KeyError, IndexError, ValueError) as error:
        raise ValueError(f"The file name pattern “{pattern}” is not valid ({error}): use {{file}}, {{name}}, "
                         "{channel}, {n}, {i}") from error
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (_safe(name) + extension)
    if path.resolve() == source.resolve():
        raise ValueError(f"{path.name}: the file read would be overwritten")
    return path


def pixel_size(image: ImageData) -> tuple[float, float]:
    """(along Y, along X) of a pixel of ``image``: its frame divided by its pixels, or the step of its axes."""
    ny, nx = channel_of(image).data.shape
    if image.axes:
        x, y = image.axes
        dx = abs(float(x.values[-1] - x.values[0])) / max(1, len(x.values) - 1) if len(x.values) > 1 else 1.0
        dy = abs(float(y.values[-1] - y.values[0])) / max(1, len(y.values) - 1) if len(y.values) > 1 else 1.0
        return dy or 1.0, dx or 1.0
    return (image.y_size / ny if image.y_size and ny else 1.0), (image.x_size / nx if image.x_size and nx else 1.0)


def with_values(image: ImageData, z: np.ndarray, text: str, *, step=None, unit: str | None = None,
                name: str | None = None, **frame) -> ImageData:
    """``image`` with the values ``z`` (and ``frame``: its new size, offsets...), the processing ``text`` written in
    its notes (and ``step``, a history step, in its steps: the program's own record of the processing)."""
    channel = channel_of(image)
    meta = dict(channel.meta)
    meta["Processing"] = [*list(meta.get("Processing", [])), text]
    if step is not None:
        meta["Steps"] = [*list(meta.get("Steps", [])), image_processing.image_step_name(step)]
    new = Channel(name=name or channel.name, unit=channel.unit if unit is None else unit,
                  data=np.asarray(z, dtype=float), direction=channel.direction, meta=meta)
    return dataclasses.replace(image, channels=[new], **frame)


def _choose(channels: list[Channel], wanted: str, direction: str = "any") -> list[Channel]:
    """The channels whose name is ``wanted`` (else those containing it; "": all), of ``direction``."""
    if direction != "any":
        channels = [c for c in channels if (c.direction or "forward") == direction]
    wanted = wanted.strip().lower()
    if not wanted:
        return channels
    exact = [c for c in channels if wanted in (c.name.lower(), c.label.lower())]
    return exact or [c for c in channels if wanted in c.label.lower()]


def _names(channels: list[Channel]) -> str:
    return ", ".join(dict.fromkeys(c.label for c in channels)) or "none"


def _sweep_index(grid: GridData, text: str) -> int:
    value, _unit = parse_quantity(str(text))
    if not math.isfinite(value):
        raise ValueError(f"“{text}” is not a value of the sweep (e.g. 100 mV, or 0.1)")
    return int(np.nanargmin(np.abs(np.asarray(grid.sweep.values, dtype=float) - value)))


def _range(values: np.ndarray, start: str, end: str) -> np.ndarray:
    """The points of ``values`` between ``start`` and ``end`` (typed with their units; empty: the ends)."""
    low = parse_quantity(start)[0] if str(start).strip() else -math.inf
    high = parse_quantity(end)[0] if str(end).strip() else math.inf
    if math.isnan(low) or math.isnan(high):
        raise ValueError("The range must be numbers (with their unit or SI prefix: 100 mV, -0.2)")
    low, high = sorted((low, high))
    inside = (values >= low) & (values <= high)
    if inside.sum() < 2:
        raise ValueError("Fewer than 2 points in the range")
    return inside


def _values(*pairs) -> dict[str, tuple[float, str]]:
    return {name: (float(value), unit) for name, value, unit in pairs}


# ---------------------------------------------------------------- inputs
def _files(params: dict, selected: Callable[[], list] | None = None) -> list[Path]:
    """The files of a Files block: those selected in the data browser, those listed, or a folder's (its mask, its
    subfolders if chosen) — sorted by name."""
    source = params.get("source", "browser")
    if source == "browser":
        return [Path(p) for p in (selected() if selected is not None else [])]
    if source == "list":
        return [Path(p) for p in params.get("files", []) if str(p).strip()]
    return folder_files(params)[0]


def folder_files(params: dict) -> tuple[list[Path], list[Path]]:
    """The files of a Files block's folder taken by its mask (its subfolders if chosen), sorted by name — and those
    left out: of a file type ignored (File ▸ Settings ▸ File Types) that the mask does not name
    ("*.jpg" reads the pictures *.jpg even when ignored, "*" leaves them out)."""
    from ..io import registry

    folder = Path(params.get("folder") or "")
    if not str(params.get("folder") or "").strip() or not folder.is_dir():
        raise ValueError(f"The folder “{params.get('folder', '')}” does not exist")
    masks = [m.strip().lower() for m in re.split(r"[;,]", params.get("mask") or "*") if m.strip()] or ["*"]
    named = [m for m in masks if m in registry.ignored_patterns()]
    walker = folder.rglob("*") if params.get("subfolders") else folder.glob("*")
    found = sorted((p for p in walker if p.is_file() and any(fnmatch.fnmatch(p.name.lower(), m) for m in masks)),
                   key=lambda p: str(p).lower())
    taken, left_out = [], []
    for path in found:
        ignored = registry.is_ignored(path) and not any(fnmatch.fnmatch(path.name.lower(), m) for m in named)
        (left_out if ignored else taken).append(path)
    return taken, left_out


def _read_image(inputs, params, state):
    images = [plain_image(d) for d in state.load(inputs["File"]) if isinstance(d, ImageData)]
    if not images:
        raise ValueError("no image in this file")
    for dataset in images:
        found = _choose(dataset.channels, params["channel"], params["direction"])
        if found:
            return {"Image": dataclasses.replace(dataset, channels=[found[0]])}
    raise ValueError(f"no image channel “{params['channel']}” ({params['direction']}) — its channels: "
                     f"{_names([c for d in images for c in d.channels])}")


def _read_curves(inputs, params, state):
    spectra = [d for d in state.load(inputs["File"]) if isinstance(d, SpectrumData)]
    if not spectra:
        raise ValueError("no curves in this file")
    for dataset in spectra:
        found = _choose(dataset.channels, params["channel"])
        if found:
            return {"Curves": dataclasses.replace(dataset, channels=found)}
    raise ValueError(f"no curves “{params['channel']}” — its channels: "
                     f"{_names([c for d in spectra for c in d.channels])}")


def _read_grid(inputs, params, state):
    grids = [d for d in state.load(inputs["File"]) if isinstance(d, GridData)]
    if not grids:
        raise ValueError("no grid (spectroscopic map or line) in this file")
    for dataset in grids:
        found = _choose(dataset.channels, params["channel"])
        if found:
            return {"Grid": dataclasses.replace(dataset, channels=[found[0]])}
    raise ValueError(f"no grid channel “{params['channel']}” — its channels: "
                     f"{_names([c for d in grids for c in d.channels])}")


CHANNEL = Param("channel", "Channel", "text", "",
                tip="The channel's name (e.g. Z, Current, dI/dV, or part of it); empty: the first one")
DIRECTION = Param("direction", "Scan direction", "choice", "any",
                  {"any": "Any (the first found)", "forward": "Forward", "backward": "Backward"})


def _files_summary(p: dict) -> str:
    source = p.get("source", "browser")
    if source == "browser":
        return "files selected in the data browser"
    if source == "list":
        return f"{len(p.get('files', []))} file(s) listed"
    return f"{p.get('mask') or '*'} in {Path(p.get('folder') or '?').name}{' + subfolders' if p.get('subfolders') else ''}"


# ---------------------------------------------------------------- image tools
def image_step_block(key: str, title: str, description: str, make_step: Callable[[dict], Any],
                     params: tuple[Param, ...] = (), summary: Callable[[dict], str] | None = None) -> Block:
    """A block of a step of the image processing history (the same step the image windows apply)."""
    def run(inputs, p, state):
        image = inputs["Image"]
        step = make_step(p)
        z = image_processing.apply_history(channel_of(image).data, [step])
        return {"Image": with_values(image, z, image_processing.image_step_text(step), step=step)}

    return Block(key, title, "Image processing", description, (Port("Image", (IMAGE,)),), (Port("Image", IMAGE),),
                 params, run, summary=summary)


def _rotate(inputs, p, state):
    image = inputs["Image"]
    dy, dx = pixel_size(image)
    z = geometry.rotate(channel_of(image).data, float(p["angle"]), (dy, dx), bool(p["expand"]), p["fill"])
    ny, nx = z.shape
    frame = {} if image.axes else {"x_size": nx * dx, "y_size": ny * dy, "angle": image.angle + float(p["angle"])}
    return {"Image": with_values(image, z, f"rotated by {float(p['angle']):g}°", **frame)}


def _mirror(inputs, p, state):
    image = inputs["Image"]
    z = geometry.mirror(channel_of(image).data, p["kind"])
    return {"Image": with_values(image, z, geometry.MIRRORS[p["kind"]].lower())}


def _redimension(inputs, p, state):
    image = inputs["Image"]
    z = geometry.redimension(channel_of(image).data, int(p["rows"]), int(p["columns"]))
    frame = {}
    if image.axes:
        x, y = image.axes
        frame["axes"] = [Axis(name=x.name, unit=x.unit, values=geometry.resampled_values(x.values, int(p["columns"]))),
                         Axis(name=y.name, unit=y.unit, values=geometry.resampled_values(y.values, int(p["rows"])))]
    return {"Image": with_values(image, z, f"redimensioned ({int(p['columns'])} × {int(p['rows'])})", **frame)}


def _crop(inputs, p, state):
    """The part of the frame chosen in % of its width and height (left, top, width, height)."""
    image = inputs["Image"]
    z = channel_of(image).data
    ny, nx = z.shape
    c0 = int(round(nx * float(p["left"]) / 100))
    r0 = int(round(ny * float(p["top"]) / 100))
    c1 = min(nx, c0 + max(1, int(round(nx * float(p["width"]) / 100))))
    r1 = min(ny, r0 + max(1, int(round(ny * float(p["height"]) / 100))))
    if c1 - c0 < 2 or r1 - r0 < 2:
        raise ValueError("The part kept must be at least 2 × 2 pixels")
    part = z[r0:r1, c0:c1]
    frame = {}
    if image.axes:
        x, y = image.axes
        rows_from_bottom = slice(ny - r1, ny - r0)  # (the axes' rows go from the bottom)
        frame["axes"] = [Axis(name=x.name, unit=x.unit, values=np.asarray(x.values)[c0:c1]),
                         Axis(name=y.name, unit=y.unit, values=np.asarray(y.values)[rows_from_bottom])]
    else:
        dy, dx = pixel_size(image)
        centre_x = (c0 + c1) / 2 - nx / 2
        centre_y = ny / 2 - (r0 + r1) / 2
        turn = math.radians(image.angle)
        frame = {"x_size": (c1 - c0) * dx, "y_size": (r1 - r0) * dy,
                 "x_offset": image.x_offset + centre_x * dx * math.cos(turn) - centre_y * dy * math.sin(turn),
                 "y_offset": image.y_offset + centre_x * dx * math.sin(turn) + centre_y * dy * math.cos(turn)}
    return {"Image": with_values(image, part, f"cropped ({c1 - c0} × {r1 - r0} px)", **frame)}


def _symmetrize(inputs, p, state):
    from ..processing.qpi import SYMMETRIES

    image = inputs["Image"]
    z = geometry.symmetrize(channel_of(image).data, p["kind"], pixel_size(image))
    return {"Image": with_values(image, z, f"symmetrized ({SYMMETRIES[p['kind']][0]})")}


def _scale(inputs, p, state):
    image = inputs["Image"]
    z = channel_of(image).data * float(p["factor"]) + float(p["offset"])
    unit = p["unit"].strip() if p["unit"].strip() else None
    return {"Image": with_values(image, z, f"× {float(p['factor']):g} + {float(p['offset']):g}", unit=unit)}


def _fft(inputs, p, state):
    from ..processing import fourier2d

    image = inputs["Image"]
    dy, dx = pixel_size(image)
    transform = fourier2d.forward(channel_of(image).data, (dy, dx), p["window"])
    values = fourier2d.normalized(transform.display(p["display"]), p["normalization"])[::-1]  # (first row on top)
    xy_unit = image.axes[0].unit if image.axes else image.xy_unit
    y_unit = image.axes[1].unit if image.axes else image.xy_unit
    axes = [Axis(name="kx", unit=f"1/{xy_unit}" if xy_unit else "", values=transform.axis_values(1)),
            Axis(name="ky", unit=f"1/{y_unit}" if y_unit else "", values=transform.axis_values(0))]
    channel = channel_of(image)
    label = fourier2d.FFT_DISPLAYS[p["display"]][0]
    unit = {"power": f"{channel.unit}²", "phase": "rad"}.get(p["display"], channel.unit)
    if p["normalization"] != "linear":
        label, unit = f"{'log' if p['normalization'] == 'log' else '√'} {label}", ""
    fft = ImageData(name=f"{image.name} (FFT)", source_path=image.source_path, source_format="2D FFT",
                    channels=[Channel(name=f"{label} of {channel.name}", unit=unit, data=np.array(values),
                                      meta={"Processing": [*channel.meta.get("Processing", []), "2D FFT"]})],
                    x_size=0.0, y_size=0.0, axes=axes, metadata=image.metadata, info=dict(image.info))
    return {"Image": fft}


def _combine(inputs, p, state):
    a, b = inputs["Image A"], inputs["Image B"]
    z = geometry.merge([channel_of(a).data, channel_of(b).data], [float(p["factor_a"]), float(p["factor_b"])],
                       p["operation"])
    unit = geometry.merged_unit([channel_of(a).unit, channel_of(b).unit], p["operation"])
    symbol = geometry.MERGE_OPERATIONS[p["operation"]][1]
    text = f"{float(p['factor_a']):g}·A {symbol} {float(p['factor_b']):g}·B (B: {b.name})"
    return {"Image": with_values(a, z, text, unit=unit, name=f"{channel_of(a).name} {symbol} {channel_of(b).name}")}


# ---------------------------------------------------------------- analysis
def _statistics(inputs, p, state):
    channel = channel_of(inputs["Image"])
    z = np.asarray(channel.data, dtype=float)
    finite = z[np.isfinite(z)]
    if not finite.size:
        raise ValueError("no value in the image")
    u = channel.unit
    return {"Values": _values(("Mean", finite.mean(), u), ("Median", np.median(finite), u),
                              ("Standard deviation", finite.std(), u), ("Minimum", finite.min(), u),
                              ("Maximum", finite.max(), u), ("Range", np.ptp(finite), u))}


def _roughness(inputs, p, state):
    from ..processing.analysis import roughness

    image = inputs["Image"]
    channel = channel_of(image)
    lengths = channel.unit == (image.xy_unit if not image.axes else image.axes[0].unit)
    r = roughness(channel.data, pixel_size(image), heights_are_lengths=lengths)
    u = channel.unit
    found = [("RMS (Sq)", r.rms, u), ("Average roughness (Sa)", r.average_roughness, u),
             ("Peak to peak (Sz)", r.peak_to_peak, u), ("Average height", r.average_height, u),
             ("Skewness (Ssk)", r.skewness, ""), ("Kurtosis (Sku)", r.kurtosis, "")]
    if math.isfinite(r.ironed_area) and math.isfinite(r.projected_area) and r.projected_area > 0:
        found.append(("Surface area ratio", r.ironed_area / r.projected_area, ""))
    return {"Values": _values(*found)}


def _grains(inputs, p, state):
    from ..processing.analysis import FLOOD_MODES, flood

    image = inputs["Image"]
    z = np.asarray(channel_of(image).data, dtype=float)
    finite = z[np.isfinite(z)]
    if not finite.size:
        raise ValueError("no value in the image")
    low, high = float(finite.min()), float(finite.max())
    level = low + (high - low) * float(p["level"]) / 100
    found = flood(z, pixel_size(image), level, p["mode"], low=low, ignore_borders=bool(p["borders"]))
    unit = image.xy_unit if not image.axes else image.axes[0].unit
    area = float(found.area.mean()) if found.count else math.nan
    return {"Values": _values((f"{FLOOD_MODES[p['mode']]}: count", found.count, ""),
                              ("Mean area", area, f"{unit}²" if unit else ""),
                              ("Coverage", found.bearing_ratio(), ""),
                              ("Mean nearest distance", found.nearest_distance(), unit))}


def _extremes(inputs, p, state):
    from ..processing.analysis import extremes

    image = inputs["Image"]
    channel = channel_of(image)
    (high, hr, hc), (low, lr, lc) = extremes(channel.data)
    dy, dx = pixel_size(image)
    unit = image.xy_unit if not image.axes else image.axes[0].unit
    return {"Values": _values(("Maximum", high, channel.unit), ("Maximum X", (hc + 0.5) * dx, unit),
                              ("Maximum Y", (hr + 0.5) * dy, unit), ("Minimum", low, channel.unit),
                              ("Minimum X", (lc + 0.5) * dx, unit), ("Minimum Y", (lr + 0.5) * dy, unit))}


# ---------------------------------------------------------------- curves
def curves_step(spectrum: SpectrumData, steps: list[dict], text: str) -> SpectrumData:
    """``spectrum`` after the curve processing ``steps`` (the same as the windows of curves apply)."""
    from ..processing.spectra import process_curves

    if not spectrum.channels:
        raise ValueError("no curve")
    new_channels, axis_values = [], None
    for channel in spectrum.channels:
        x0 = channel.x if channel.x is not None else spectrum.x.values
        x1, y1, unit = process_curves(np.asarray(x0, dtype=float), channel.data, steps, channel.unit, spectrum.x.unit)
        if axis_values is None:
            axis_values = x1
        own_x = None if (len(x1) == len(axis_values) and np.allclose(x1, axis_values, equal_nan=True)) else x1
        meta = dict(channel.meta)
        meta["Processing"] = [*list(meta.get("Processing", [])), text]
        new_channels.append(dataclasses.replace(channel, data=np.asarray(y1, dtype=float), unit=unit, x=own_x,
                                                meta=meta))
    axis = Axis(name=spectrum.x.name, unit=spectrum.x.unit, values=np.asarray(axis_values, dtype=float))
    return dataclasses.replace(spectrum, x=axis, channels=new_channels)


def curve_step_block(key: str, title: str, description: str, make_step: Callable[[dict], dict],
                     params: tuple[Param, ...] = (), summary: Callable[[dict], str] | None = None) -> Block:
    def run(inputs, p, state):
        from ..processing.spectra import curve_step_text

        step = make_step(p)
        return {"Curves": curves_step(inputs["Curves"], [step], curve_step_text(step))}

    return Block(key, title, "Curves", description, (Port("Curves", (CURVES,)),), (Port("Curves", CURVES),), params,
                 run, summary=summary)


def _curves_xy(spectrum: SpectrumData) -> list[tuple[Channel, np.ndarray, np.ndarray]]:
    return [(c, np.asarray(c.x if c.x is not None else spectrum.x.values, dtype=float), np.asarray(c.data, dtype=float))
            for c in spectrum.channels]


def _average_curves(inputs, p, state):
    from ..processing.spectra import average_curves

    spectrum = inputs["Curves"]
    found = _curves_xy(spectrum)
    if not found:
        raise ValueError("no curve")
    x, y = average_curves([(x, y) for _c, x, y in found])
    first = found[0][0]
    channel = Channel(name=f"{first.name} (average of {len(found)})", unit=first.unit, data=np.asarray(y, dtype=float),
                      meta={"Processing": [f"average of {len(found)} curves"]})
    axis = Axis(name=spectrum.x.name, unit=spectrum.x.unit, values=np.asarray(x, dtype=float))
    return {"Curves": dataclasses.replace(spectrum, x=axis, channels=[channel])}


def _curve_values(inputs, p, state):
    spectrum = inputs["Curves"]
    found = []
    curves = _curves_xy(spectrum)
    if not curves:
        raise ValueError("no curve")
    xu = spectrum.x.unit
    for channel, x, y in curves:
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.sum() < 2:
            continue
        x, y = x[ok], y[ok]
        tag = f"{channel.label}: " if len(curves) > 1 else ""
        order = np.argsort(x)
        integral = float(_trapezoid(y[order], x[order]))
        integral_unit = f"{channel.unit}·{xu}" if channel.unit and xu else channel.unit or xu
        found += [(f"{tag}Maximum", y.max(), channel.unit), (f"{tag}X at maximum", x[int(np.argmax(y))], xu),
                  (f"{tag}Minimum", y.min(), channel.unit), (f"{tag}X at minimum", x[int(np.argmin(y))], xu),
                  (f"{tag}Mean", y.mean(), channel.unit), (f"{tag}Integral", integral, integral_unit)]
    if not found:
        raise ValueError("no curve with values")
    return {"Values": _values(*found)}


def _curve_integral(inputs, p, state):
    from ..processing.spectra import integral_between

    spectrum = inputs["Curves"]
    curves = _curves_xy(spectrum)
    if not curves:
        raise ValueError("no curve")
    found = []
    xu = spectrum.x.unit
    for channel, x, y in curves:
        inside = _range(x, p["start"], p["end"])
        start, end = float(np.nanmin(x[inside])), float(np.nanmax(x[inside]))
        unit = f"{channel.unit}·{xu}" if channel.unit and xu else channel.unit or xu
        tag = f"{channel.label}: " if len(curves) > 1 else ""
        found.append((f"{tag}Integral", integral_between(x, y, start, end), unit))
    return {"Values": _values(*found)}


def _curve_fft(inputs, p, state):
    from ..processing.spectra import FFT_COMPONENTS, component_unit, fourier_transform

    spectrum = inputs["Curves"]
    curves = _curves_xy(spectrum)
    if not curves:
        raise ValueError("no curve")
    channels, k_axis = [], None
    for channel, x, y in curves:
        transform = fourier_transform(x, y, p["window"], p["detrend"], 1)
        k, values = transform.k, transform.component(p["component"])
        if k_axis is None:
            k_axis = np.asarray(k, dtype=float)
        if len(k) != len(k_axis):
            continue
        channels.append(Channel(name=f"{FFT_COMPONENTS[p['component']]} of {channel.name}",
                                unit=component_unit(p["component"], channel.unit, spectrum.x.unit),
                                data=np.asarray(values, dtype=float), meta={"Processing": ["1D FFT"]}))
    unit = f"rad/{spectrum.x.unit}" if spectrum.x.unit else "rad"
    axis = Axis(name=f"k ({spectrum.x.name})", unit=unit, values=k_axis)
    return {"Curves": dataclasses.replace(spectrum, name=f"{spectrum.name} (FFT)", x=axis, channels=channels)}


# ---------------------------------------------------------------- grids
def _grid_image(grid: GridData, z: np.ndarray, name: str, unit: str, text: str) -> ImageData:
    channel = channel_of(grid)
    return ImageData(name=f"{grid.name} ({name})", source_path=grid.source_path, source_format=grid.source_format,
                     channels=[Channel(name=name, unit=unit, data=np.asarray(z, dtype=float), direction=channel.direction,
                                       meta={"Processing": [text]})],
                     x_size=grid.x_size, y_size=grid.y_size, x_offset=grid.x_offset, y_offset=grid.y_offset,
                     angle=grid.angle, xy_unit=grid.xy_unit, metadata=grid.metadata, info=dict(grid.info))


def _grid_map(inputs, p, state):
    grid = inputs["Grid"]
    channel = channel_of(grid)
    index = _sweep_index(grid, p["value"])
    at = format_quantity(float(grid.sweep.values[index]), grid.sweep.unit)
    return {"Image": _grid_image(grid, channel.data[:, :, index], f"{channel.name} at {at}", channel.unit,
                                 f"map at {grid.sweep.name} = {at}")}


def _grid_average(inputs, p, state):
    from ..processing.spectra import nanmean

    grid = inputs["Grid"]
    channel = channel_of(grid)
    data = np.asarray(channel.data, dtype=float)
    average = nanmean(data.reshape(-1, data.shape[-1]), axis=0)
    spectrum = SpectrumData(name=f"{grid.name} (average)", source_path=grid.source_path,
                            source_format=grid.source_format, x=grid.sweep,
                            channels=[Channel(name=f"{channel.name} (average)", unit=channel.unit, data=average,
                                              direction=channel.direction,
                                              meta={"Processing": [f"average of {data.shape[0] * data.shape[1]} "
                                                                   "spectra"]})],
                            metadata=grid.metadata, info=dict(grid.info))
    return {"Curves": spectrum}


def _grid_integral(inputs, p, state):
    grid = inputs["Grid"]
    channel = channel_of(grid)
    sweep = np.asarray(grid.sweep.values, dtype=float)
    inside = _range(sweep, p["start"], p["end"])
    order = np.argsort(sweep[inside])
    x = sweep[inside][order]
    data = np.asarray(channel.data, dtype=float)[:, :, inside][:, :, order]
    z = _trapezoid(data, x, axis=2)
    unit = f"{channel.unit}·{grid.sweep.unit}" if channel.unit and grid.sweep.unit else channel.unit
    span = f"{format_quantity(float(x[0]), grid.sweep.unit)} … {format_quantity(float(x[-1]), grid.sweep.unit)}"
    return {"Image": _grid_image(grid, z, f"integral of {channel.name}", unit, f"integral over {span}")}


# ---------------------------------------------------------------- outputs
def picture(z: np.ndarray, colormap: str = "Default", levels: str = "robust", scale: int = 1):
    """``z`` in the colours of ``colormap`` (its limits: "robust", 0.5–99.5 %, or "full"), each value ``scale`` ×
    ``scale`` pixels, as a QImage (no data: black)."""
    from PySide6 import QtGui

    from .colormaps import lookup_table

    z = np.asarray(z, dtype=float)
    lo, hi = image_processing.robust_levels(z) if levels == "robust" else image_processing.data_levels(z)
    table = lookup_table(colormap or "Default", 256)
    with np.errstate(invalid="ignore"):
        index = np.clip((z - lo) / ((hi - lo) or 1.0) * 255.0, 0, 255)
    rgb = table[np.nan_to_num(index, nan=0).astype(np.uint8)]
    rgb[~np.isfinite(z)] = 0
    if scale > 1:
        rgb = np.repeat(np.repeat(rgb, scale, axis=0), scale, axis=1)
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    height, width = rgb.shape[:2]
    return QtGui.QImage(rgb.data, width, height, 3 * width, QtGui.QImage.Format.Format_RGB888).copy()


PICTURE_FORMATS = {"png": "PNG", "tiff": "TIFF", "jpeg": "JPEG"}
PICTURE_EXTENSIONS = {"png": ".png", "tiff": ".tif", "jpeg": ".jpg"}


def wired_names(inputs: dict, p: dict) -> dict:
    """The settings of a saving block with the folder and the file name of its optional inputs (texts wired: e.g. a
    front panel's folder) in place of its own."""
    p = dict(p)
    for port, key in (("Folder", "_folder"), ("Name", "_name")):
        value = inputs.get(port)
        if isinstance(value, str) and value.strip():
            p[key] = value.strip()
    return p


def nice_length(width: float) -> float:
    """A round length (1, 2 or 5 × 10ⁿ) about a fifth of ``width``."""
    if not width or not math.isfinite(width):
        return 0.0
    target = width / 5
    power = 10 ** math.floor(math.log10(target))
    return next(f * power for f in (5, 2, 1) if f * power <= target * 1.0001)


def draw_scale_bar(image, length: float, width_physical: float, unit: str, position: str = "bottom left",
                   colour: str = "white") -> None:
    """A scale bar of ``length`` (in ``unit``) drawn on the picture ``image`` (QImage, ``width_physical`` wide)."""
    from PySide6 import QtCore, QtGui

    if length <= 0 or width_physical <= 0:
        return
    w, h = image.width(), image.height()
    bar = max(2, round(w * length / width_physical))
    thickness = max(2, round(h / 80))
    margin = max(4, round(w / 40))
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    pen_colour = QtGui.QColor(colour)
    font = painter.font()
    font.setPixelSize(max(9, round(h / 22)))
    font.setBold(True)
    painter.setFont(font)
    text = format_quantity(length, unit, 3)
    text_height = painter.fontMetrics().height()
    x = margin if "left" in position else w - margin - bar
    y = h - margin - thickness if "bottom" in position else margin + text_height + 2
    painter.fillRect(QtCore.QRect(x, y, bar, thickness), pen_colour)
    painter.setPen(pen_colour)
    painter.drawText(QtCore.QRect(x - bar, y - text_height - 2, 3 * bar, text_height),
                     int(QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignBottom), text)
    painter.end()


def _save_picture(inputs, p, state):
    image = inputs["Image"]
    p = wired_names(inputs, p)
    path = output_path(p, state, image, PICTURE_EXTENSIONS[p["format"]])
    z = channel_of(image).data
    qimage = picture(z, p["colormap"], p["levels"], int(p["scale"]))
    if p.get("scale_bar") and not image.axes and image.x_size:
        length = parse_quantity(p.get("bar_length") or "")[0]
        length = length if math.isfinite(length) and length > 0 else nice_length(image.x_size)
        draw_scale_bar(qimage, length, image.x_size, image.xy_unit, p.get("bar_position", "bottom left"),
                       p.get("bar_colour", "white"))
    if not qimage.save(str(path), PICTURE_FORMATS[p["format"]], 95):
        raise ValueError(f"{path}: the picture could not be written")
    state.written.append(path)
    return {}


def _save_data(inputs, p, state):
    from ..core.session import data_extension, write_data_file
    from ..io.nexus import write_nexus

    dataset = inputs["Data"]
    p = wired_names(inputs, p)
    processing = [t for c in dataset.channels for t in c.meta.get("Processing", [])]
    if p.get("format") == "nexus":  # (HDF5 / NeXus: the data for other programs)
        path = output_path(p, state, dataset, ".nxs")
        write_nexus(path, dataset, [str(t) for t in dict.fromkeys(processing)], source=state.path or dataset.source_path)
    else:
        path = output_path(p, state, dataset, data_extension(dataset))
        write_data_file(path, dataset, {}, routine_processing=processing)
    state.written.append(path)
    return {}


def _header(dataset, state: RunState) -> list[str]:
    channel = channel_of(dataset)
    lines = [f"# {dataset.name}", f"# File: {state.path or dataset.source_path}",
             f"# Channel: {channel.label} ({channel.unit or 'no unit'})"]
    processing = channel.meta.get("Processing", [])
    if processing:
        lines.append("# Processing: " + "; ".join(str(t) for t in processing))
    return lines


def _save_text(inputs, p, state):
    dataset = inputs["Data"]
    p = wired_names(inputs, p)
    separator = {"tab": "\t", "comma": ",", "semicolon": ";"}[p["separator"]]
    path = output_path(p, state, dataset, ".csv" if p["separator"] != "tab" else ".txt")
    lines = _header(dataset, state)
    if isinstance(dataset, ImageData):
        z = channel_of(dataset).data
        if dataset.axes:
            x, y = dataset.axes
            lines.append(f"# Columns: {x.name} ({x.unit}) {format_quantity(x.values[0], x.unit)} … "
                         f"{format_quantity(x.values[-1], x.unit)}; rows: {y.name} ({y.unit}), top row first")
        else:
            lines.append(f"# Size: {format_quantity(dataset.x_size, dataset.xy_unit)} × "
                         f"{format_quantity(dataset.y_size, dataset.xy_unit)}, {z.shape[1]} × {z.shape[0]} "
                         "points, top row first")
        lines += [separator.join(f"{v:.9g}" for v in row) for row in np.asarray(z, dtype=float)]
    elif isinstance(dataset, SpectrumData):
        curves = _curves_xy(dataset)
        names = [f"{dataset.x.name} ({dataset.x.unit})"]
        columns = [curves[0][1]] if curves else []
        for channel, x, y in curves:
            if channel.x is not None:
                names.append(f"{dataset.x.name} of {channel.label} ({dataset.x.unit})")
                columns.append(x)
            names.append(f"{channel.label} ({channel.unit})")
            columns.append(y)
        lines.append(separator.join(names))
        length = max((len(c) for c in columns), default=0)
        for i in range(length):
            lines.append(separator.join(f"{c[i]:.9g}" if i < len(c) else "" for c in columns))
    else:  # a grid: one row per point, the spectrum along it
        grid = dataset
        data = np.asarray(channel_of(grid).data, dtype=float)
        lines.append(f"# Rows: the {data.shape[0]} × {data.shape[1]} points (row by row from the top); columns: "
                     f"{grid.sweep.name} ({grid.sweep.unit})")
        lines.append(separator.join(["point"] + [f"{v:.9g}" for v in grid.sweep.values]))
        for n, spectrum in enumerate(data.reshape(-1, data.shape[-1])):
            lines.append(separator.join([str(n + 1)] + [f"{v:.9g}" for v in spectrum]))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    state.written.append(path)
    return {}


def _table(inputs, p, state):
    row: dict[str, tuple[float, str]] = {}
    for name in ("Values A", "Values B", "Values C"):
        for key, value in (inputs.get(name) or {}).items():
            row[key if key not in row else f"{key} ({name[-1]})"] = value
    if row:
        source = state.path
        state.tables.setdefault(state_node(state), []).append({"__file__": str(source) if source else "", **row})
    return {}


def state_node(state: RunState) -> int:
    return state.node_id


def table_path(p: dict, state: RunState) -> Path:
    if p.get("path"):
        return Path(p["path"])
    return (state.first_folder or Path.cwd()) / RESULTS_FOLDER / "routine table.csv"


def _finish_table(p: dict, state: RunState, node_id: int) -> None:
    rows = state.tables.get(node_id, [])
    if not rows:
        return
    columns: dict[str, str] = {}
    for row in rows:
        for key, (_value, unit) in ((k, v) for k, v in row.items() if k != "__file__"):
            columns.setdefault(key, unit)
    path = table_path(p, state)
    path.parent.mkdir(parents=True, exist_ok=True)
    delimiter = {"comma": ",", "semicolon": ";", "tab": "\t"}[p["separator"]]
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle, delimiter=delimiter)
        writer.writerow(["File"] + [f"{k} ({u})" if u else k for k, u in columns.items()])
        for row in rows:
            writer.writerow([Path(row["__file__"]).name]
                            + [f"{row[k][0]:.9g}" if k in row else "" for k in columns])
    state.written.append(path)


def _show(inputs, p, state):
    dataset = inputs["Data"]
    node = state_node(state)
    if state.open_window is not None and state.shown.get(node, 0) < int(p["most"]):
        window = state.open_window(dataset)
        state.shown[node] = state.shown.get(node, 0) + 1
        widget = window.widget() if hasattr(window, "widget") else None
        if p.get("colormap") and p["colormap"] != "(as set)" and hasattr(widget, "set_colormap"):
            widget.set_colormap(p["colormap"])
        if p.get("view3d") and isinstance(dataset, ImageData) and state.open_3d is not None:
            state.open_3d(window)
    return {}


# ---------------------------------------------------------------- the catalogue
def _folder_params(pattern: str = "{file}_{channel}") -> tuple[Param, ...]:
    return (Param("folder", "Folder", "folder", "",
                  tip=f"Where the files are written; empty: a folder “{RESULTS_FOLDER}” next to each file read (a "
                      "text wired into “Folder” takes its place)"),
            Param("pattern", "File name", "text", pattern,
                  tip="The name of each file written: {file} (the file read, without extension), {name} (the data's "
                      "name), {channel}, {n} (the number of the file in the run), {i} (the loop's iteration); a text "
                      "wired into “Name” takes its place"))


NAMES_IN = (Port("Folder", (TEXT,), optional=True), Port("Name", (TEXT,), optional=True))


def _colormap_default() -> str:
    return "Default"


IMAGE_IN, IMAGE_OUT = (Port("Image", (IMAGE,)),), (Port("Image", IMAGE),)
DATA_IN = (Port("Data", DATA),)
SCALE_BAR = (Param("scale_bar", "Scale bar", "bool", False, tip="A scale bar drawn on the picture (scans)"),
             Param("bar_length", "Its length", "quantity", "", tip="e.g. 5 nm; empty: a round fifth of the width"),
             Param("bar_position", "Its place", "choice", "bottom left",
                   {"bottom left": "Bottom left", "bottom right": "Bottom right", "top left": "Top left",
                    "top right": "Top right"}),
             Param("bar_colour", "Its colour", "choice", "white", {"white": "White", "black": "Black"}))


def _catalogue() -> list[Block]:
    from ..processing import fourier2d
    from ..processing.analysis import FLOOD_MODES
    from ..processing.qpi import SYMMETRIES
    from ..processing.spectra import (DERIVATIVE_INTERVALS, FFT_COMPONENTS, FFT_DETRENDS, FFT_WINDOWS,
                                      SMOOTH_KERNELS)

    ip = image_processing
    blocks = [
        # ------------------------------------------------------------ inputs
        Block("files", "Files", "Inputs",
              "The files the routine runs on, one after the other: those selected in the data browser when Run is "
              "pressed, the files listed here, or every file of a folder (its mask, its subfolders if chosen).",
              outputs=(Port("File", FILE),),
              params=(Param("source", "Files", "choice", "browser",
                            {"browser": "Selected in the data browser", "list": "These files",
                             "folder": "Every file of a folder"}),
                      Param("files", "Files listed", "files", [], tip="The files to run on (Files: These files)"),
                      Param("folder", "Folder", "folder", "", tip="The folder (Files: Every file of a folder)"),
                      Param("mask", "File mask", "text", "*",
                            tip="Which files of the folder: e.g. *.sxm, or *.sxm; *.dat (several masks)"),
                      Param("subfolders", "Include subfolders", "bool", False)),
              summary=_files_summary),
        Block("read_image", "Read image", "Inputs",
              "The image of a file: the channel named (e.g. Z, Current) in the scan direction chosen.",
              (Port("File", (FILE,)),), IMAGE_OUT, (CHANNEL, DIRECTION), _read_image,
              summary=lambda p: f"{p.get('channel') or 'first channel'}"
                                f"{'' if p.get('direction') == 'any' else ', ' + p.get('direction', '')}"),
        Block("read_curves", "Read curves", "Inputs",
              "The curves (spectra) of a file: the channels named, or all of them.",
              (Port("File", (FILE,)),), (Port("Curves", CURVES),), (dataclasses.replace(CHANNEL,
                                                                    tip="The channels' name (or part of it); empty: "
                                                                        "every channel"),), _read_curves,
              summary=lambda p: p.get("channel") or "every channel"),
        Block("read_grid", "Read grid", "Inputs",
              "The grid spectroscopy (or line spectroscopy) of a file: the channel named.",
              (Port("File", (FILE,)),), (Port("Grid", GRID),), (CHANNEL,), _read_grid,
              summary=lambda p: p.get("channel") or "first channel"),
        # ------------------------------------------------------------ image processing
        image_step_block("plane", "Plane", "The plane fitted to the whole image (least squares) subtracted.",
                         lambda p: "plane"),
        image_step_block("fit2", "2nd-order fit", "The 2nd-order surface fitted to the whole image subtracted.",
                         lambda p: "fit2"),
        image_step_block("poly_fit", "Polynomial fit", "The polynomial surface of the order chosen subtracted.",
                         lambda p: {"step": ip.POLY_FIT, "order": int(p["order"])},
                         (Param("order", "Order", "int", 3, minimum=1, maximum=ip.POLY_FIT_MAX_ORDER),),
                         lambda p: f"order {p.get('order')}"),
        image_step_block("flatten", "Flatten", "From each scan line (or column), its offset, straight line or parabola "
                                               "subtracted — or a robust offset.",
                         lambda p: {"step": ip.FLATTEN_SIMPLE, "subtract": p["subtract"], "direction": p["direction"],
                                    "trim": float(p["trim"])},
                         (Param("subtract", "Subtract", "choice", "line",
                                {"offset": "Offset", "line": "Straight line", "parabola": "Parabola",
                                 **{k: v.capitalize() for k, v in ip.FLATTEN_ROBUST.items()}}),
                          Param("direction", "Along", "choice", "rows", {"rows": "Rows (scan lines)",
                                                                         "columns": "Columns"}),
                          Param("trim", "Trimmed (trimmed mean)", "float", float(ip.FLATTEN_TRIM), minimum=0,
                                maximum=45, suffix=" %")),
                         lambda p: f"{p.get('subtract')}, {p.get('direction')}"),
        image_step_block("derivative", "Derivative", "The derivative of the image along X or Y, over an interval of "
                                                     "pixels, by the model chosen.",
                         lambda p: {"step": ip.DERIVATIVE_ADVANCED, "interval": p["interval"],
                                    "value": float(p["value"]), "model": p["model"], "direction": p["direction"]},
                         (Param("model", "Model", "choice", "linear", {k: v[0] for k, v in ip.DERIVATIVE_MODELS.items()}),
                          Param("direction", "Along", "choice", "x", {"x": "X (the scan lines)", "y": "Y"}),
                          Param("interval", "Interval", "choice", "auto",
                                {"auto": "Automatic (3 points)", "percent": "% of the image", "points": "Points"}),
                          Param("value", "Interval value", "float", 5.0, minimum=0, maximum=10000)),
                         lambda p: f"{p.get('model')}, along {p.get('direction')}"),
        image_step_block("equalize", "Equalize", "The colour range set to the mean ± a number of standard deviations "
                                                 "(the values outside it clipped).",
                         lambda p: {"step": ip.EQUALIZE_RANGE, "sigma": float(p["sigma"])},
                         (Param("sigma", "Mean ± σ ×", "float", ip.DEFAULT_EQUALIZE_SIGMA, minimum=0.1, maximum=20),),
                         lambda p: f"± {float(p.get('sigma', 0)):g} σ"),
        image_step_block("smooth", "Smooth 3 × 3", "Each pixel replaced by the average of the 3 × 3 pixels around it.",
                         lambda p: "smooth"),
        image_step_block("gaussian", "Gaussian smooth", "Each pixel the weighted average of those around it, the weight "
                                                        "falling to 1/e at the decay distances (pixels).",
                         lambda p: {"step": ip.GAUSSIAN_SMOOTH, "x": float(p["x"]), "y": float(p["y"])},
                         (Param("x", "Decay along X", "float", 2.0, minimum=0, maximum=500, suffix=" px"),
                          Param("y", "Decay along Y", "float", 2.0, minimum=0, maximum=500, suffix=" px")),
                         lambda p: f"{float(p.get('x', 0)):g} × {float(p.get('y', 0)):g} px"),
        image_step_block("convolution", "Matrix convolution", "The image convolved with one of the predefined "
                                                              "matrices.",
                         lambda p: {"step": ip.CONVOLUTION, "name": p["matrix"],
                                    "matrix": ip.CONVOLUTION_MATRICES[p["matrix"]]},
                         (Param("matrix", "Matrix", "choice", ip.DEFAULT_CONVOLUTION,
                                {k: k.replace("_", " ") for k in ip.CONVOLUTION_MATRICES}),),
                         lambda p: str(p.get("matrix", "")).replace("_", " ")),
        image_step_block("rank_filter", "Nonlinear filter", "Median, conservative denoise, minimum, maximum... over a "
                                                            "square of pixels.",
                         lambda p: {"step": RANK_FILTER, "filter": p["filter"], "size": int(p["size"])},
                         (Param("filter", "Filter", "choice", "median", dict(RANK_FILTERS)),
                          Param("size", "Size", "choice", "3", {str(s): f"{s} × {s}" for s in RANK_SIZES})),
                         lambda p: f"{p.get('filter')} {p.get('size')} × {p.get('size')}"),
        image_step_block("scars", "Remove scars", "Short bright or dark streaks along the scan lines replaced by the "
                                                  "lines beside them.",
                         lambda p: {"step": REMOVE_SCARS, "threshold": float(p["threshold"]),
                                    "min_length": int(p["min_length"]), "max_width": int(p["max_width"]),
                                    "kind": p["kind"]},
                         (Param("threshold", "Threshold", "float", 3.0, minimum=0.1, maximum=50, suffix=" σ"),
                          Param("min_length", "Minimum length", "int", 16, minimum=1, maximum=100000, suffix=" px"),
                          Param("max_width", "Maximum width", "int", 4, minimum=1, maximum=1000, suffix=" lines"),
                          Param("kind", "Scars", "choice", "both", {k: v.capitalize() for k, v in SCAR_KINDS.items()})),
                         lambda p: f"{p.get('kind')}, {float(p.get('threshold', 0)):g} σ"),
        image_step_block("terraces", "Terrace levelling", "The terraces found between the step edges levelled by one "
                                                          "background fitted to all of them.",
                         lambda p: {"step": TERRACE_LEVEL, "degree": int(p["degree"]),
                                    "threshold": float(p["threshold"]), "min_area": int(p["min_area"]),
                                    "grow": int(p["grow"]), "mode": p["mode"], "expected": 0.0},
                         (Param("degree", "Background degree", "int", 1, minimum=0, maximum=3),
                          Param("threshold", "Edge threshold", "float", 5.0, minimum=0.1, maximum=1000),
                          Param("min_area", "Smallest terrace", "int", 50, minimum=1, maximum=10_000_000, suffix=" px"),
                          Param("grow", "Edges widened by", "int", 1, minimum=0, maximum=50, suffix=" px"),
                          Param("mode", "Heights", "choice", "step", dict(TERRACE_MODES))),
                         lambda p: f"degree {p.get('degree')}, {p.get('mode')}"),
        # ------------------------------------------------------------ geometry
        Block("rotate", "Rotate", "Geometry", "The image turned by an angle (counter-clockwise) about its centre; "
                                              "multiples of 90° exactly.",
              IMAGE_IN, IMAGE_OUT,
              (Param("angle", "Angle", "float", 90.0, minimum=-360, maximum=360, decimals=2, suffix=" °"),
               Param("expand", "Keep the whole image (larger frame)", "bool", True),
               Param("fill", "Corners", "choice", "none", dict(geometry.CORNER_FILLS))),
              _rotate, summary=lambda p: f"{float(p.get('angle', 0)):g}°"),
        Block("mirror", "Mirror", "Geometry", "The image mirrored horizontally (left ↔ right) or vertically.",
              IMAGE_IN, IMAGE_OUT, (Param("kind", "Mirror", "choice", "horizontal", dict(geometry.MIRRORS)),), _mirror,
              summary=lambda p: p.get("kind", "")),
        Block("redimension", "Redimension", "Geometry", "The image resampled to the numbers of rows and columns chosen.",
              IMAGE_IN, IMAGE_OUT,
              (Param("columns", "Columns", "int", 256, minimum=2, maximum=20000),
               Param("rows", "Rows", "int", 256, minimum=2, maximum=20000)),
              _redimension, summary=lambda p: f"{p.get('columns')} × {p.get('rows')}"),
        Block("crop", "Crop", "Geometry", "A part of the image kept: its left and top edges, width and height in % of "
                                          "the image.",
              IMAGE_IN, IMAGE_OUT,
              (Param("left", "Left", "float", 25.0, minimum=0, maximum=99, suffix=" %"),
               Param("top", "Top", "float", 25.0, minimum=0, maximum=99, suffix=" %"),
               Param("width", "Width", "float", 50.0, minimum=1, maximum=100, suffix=" %"),
               Param("height", "Height", "float", 50.0, minimum=1, maximum=100, suffix=" %")),
              _crop, summary=lambda p: f"{float(p.get('width', 0)):g} × {float(p.get('height', 0)):g} %"),
        Block("symmetrize", "Symmetrize", "Geometry", "The image averaged over the operations of a symmetry about its "
                                                      "centre (rotations, mirrors).",
              IMAGE_IN, IMAGE_OUT,
              (Param("kind", "Symmetry", "choice", "c4", {k: v[0] for k, v in SYMMETRIES.items() if k != "none"}),),
              _symmetrize, summary=lambda p: SYMMETRIES.get(p.get("kind", ""), ("",))[0]),
        # ------------------------------------------------------------ Fourier
        Block("fft2d", "2D FFT", "Fourier", "The 2D Fourier transform of the image (its modulus, power, phase...), "
                                            "against kx and ky.",
              IMAGE_IN, IMAGE_OUT,
              (Param("display", "Display", "choice", "modulus", {k: v[0] for k, v in fourier2d.FFT_DISPLAYS.items()}),
               Param("normalization", "Normalization", "choice", "log", dict(fourier2d.FFT_NORMALIZATIONS)),
               Param("window", "Window", "choice", "rectangle",
                     {"rectangle": "None (rectangle)", **{k: v[0] for k, v in fourier2d.FFT_WINDOWS.items()
                                                          if k not in fourier2d.HARD_WINDOWS}})),
              _fft, summary=lambda p: f"{p.get('display')}, {p.get('normalization')}"),
        # ------------------------------------------------------------ arithmetic
        Block("combine", "Combine two images", "Arithmetic",
              "factor A · image A (+, × or ÷) factor B · image B, pixel by pixel (images of the same pixels): e.g. the "
              "difference of two images with factor B = −1.",
              (Port("Image A", (IMAGE,)), Port("Image B", (IMAGE,))), IMAGE_OUT,
              (Param("operation", "Operation", "choice", "add", {k: v[0] for k, v in geometry.MERGE_OPERATIONS.items()}),
               Param("factor_a", "Factor A", "float", 1.0, decimals=6),
               Param("factor_b", "Factor B", "float", -1.0, decimals=6)),
              _combine, summary=lambda p: f"{float(p.get('factor_a', 1)):g}·A "
                                          f"{geometry.MERGE_OPERATIONS.get(p.get('operation'), ('', '?'))[1]} "
                                          f"{float(p.get('factor_b', 1)):g}·B"),
        Block("scale", "Scale and offset", "Arithmetic", "Every value multiplied by a factor and shifted by an offset "
                                                         "(its unit kept, or the one typed).",
              IMAGE_IN, IMAGE_OUT,
              (Param("factor", "Factor", "float", 1.0, decimals=6), Param("offset", "Offset", "float", 0.0, decimals=12),
               Param("unit", "New unit", "text", "", tip="Empty: the unit kept")),
              _scale, summary=lambda p: f"× {float(p.get('factor', 1)):g} + {float(p.get('offset', 0)):g}"),
        # ------------------------------------------------------------ analysis
        Block("statistics", "Statistics", "Analysis", "Mean, median, standard deviation, minimum, maximum and range of "
                                                      "the image's values.",
              IMAGE_IN, (Port("Values", VALUES),), (), _statistics),
        Block("roughness", "Roughness", "Analysis", "The roughness parameters of the image: RMS (Sq), average (Sa), "
                                                    "peak to peak, skewness, kurtosis, surface area ratio.",
              IMAGE_IN, (Port("Values", VALUES),), (), _roughness),
        Block("grains", "Grains (flooding)", "Analysis", "The holes or hills of the image at a level (in % of its "
                                                         "height range): their count, mean area, coverage and "
                                                         "nearest-neighbour distance.",
              IMAGE_IN, (Port("Values", VALUES),),
              (Param("mode", "Find", "choice", "hills", {k: v for k, v in FLOOD_MODES.items() if k != "intervals"}),
               Param("level", "Level", "float", 50.0, minimum=0, maximum=100, suffix=" % of the range"),
               Param("borders", "Leave out those touching the edges", "bool", False)),
              _grains, summary=lambda p: f"{p.get('mode')} at {float(p.get('level', 0)):g} %"),
        Block("extremes", "Maximum and minimum", "Analysis", "The highest and the lowest value and where they are.",
              IMAGE_IN, (Port("Values", VALUES),), (), _extremes),
        # ------------------------------------------------------------ curves
        curve_step_block("curve_smooth", "Smooth curves", "Every curve smoothed: moving average, Gaussian or "
                                                          "Savitzky–Golay.",
                         lambda p: {"step": "smooth", "kernel": p["kernel"], "points": int(p["points"]),
                                    "sigma": float(p["sigma"]), "order": int(p["order"])},
                         (Param("kernel", "Kernel", "choice", "average", dict(SMOOTH_KERNELS)),
                          Param("points", "Points (odd)", "int", 5, minimum=3, maximum=1001),
                          Param("sigma", "σ (Gaussian)", "float", 2.0, minimum=0.3, maximum=200, suffix=" points"),
                          Param("order", "Order (Savitzky–Golay)", "int", 3, minimum=1, maximum=6)),
                         lambda p: str(SMOOTH_KERNELS.get(p.get("kernel"), ""))),
        curve_step_block("curve_derivative", "Derivative of curves", "The derivative of every curve along its X axis.",
                         lambda p: {"step": "derivative", "interval": p["interval"], "value": float(p["value"])},
                         (Param("interval", "Interval", "choice", "auto",
                                {k: {"auto": "Automatic (neighbours)", "percent": "% of the points",
                                     "points": "Points"}[k] for k in DERIVATIVE_INTERVALS}),
                          Param("value", "Interval value", "float", 5.0, minimum=0, maximum=100000))),
        curve_step_block("curve_invert", "Invert curves", "Every curve inverted: y → −y, or mirrored about x = 0.",
                         lambda p: {"step": p["axis"]},
                         (Param("axis", "Invert", "choice", "invert_y", {"invert_y": "Y (y → −y)",
                                                                         "invert_x": "X (x → −x)"}),)),
        curve_step_block("curve_level", "Level curves", "From every curve, its straight line (least squares) "
                                                        "subtracted.",
                         lambda p: {"step": "level"}),
        curve_step_block("curve_redimension", "Redimension curves", "Every curve resampled to the number of points "
                                                                    "chosen.",
                         lambda p: {"step": "redimension", "points": int(p["points"])},
                         (Param("points", "Points", "int", 500, minimum=2, maximum=1_000_000),),
                         lambda p: f"{p.get('points')} points"),
        Block("curve_average", "Average curves", "Curves", "The average of all the curves, as one curve.",
              (Port("Curves", (CURVES,)),), (Port("Curves", CURVES),), (), _average_curves),
        Block("curve_fft", "1D FFT of curves", "Curves", "The Fourier transform of every curve.",
              (Port("Curves", (CURVES,)),), (Port("Curves", CURVES),),
              (Param("component", "Component", "choice", "amplitude", dict(FFT_COMPONENTS)),
               Param("window", "Window", "choice", "none", dict(FFT_WINDOWS)),
               Param("detrend", "Detrend", "choice", "none", dict(FFT_DETRENDS))),
              _curve_fft, summary=lambda p: str(FFT_COMPONENTS.get(p.get("component"), ""))),
        Block("curve_values", "Curve statistics", "Curves", "Of every curve: maximum, minimum (and where), mean and "
                                                            "integral.",
              (Port("Curves", (CURVES,)),), (Port("Values", VALUES),), (), _curve_values),
        Block("curve_integral", "Integral of curves", "Curves", "The integral of every curve over a range of X (typed "
                                                                "with its unit: e.g. −100 mV to 100 mV).",
              (Port("Curves", (CURVES,)),), (Port("Values", VALUES),),
              (Param("start", "From", "quantity", "", tip="Empty: the first point"),
               Param("end", "To", "quantity", "", tip="Empty: the last point")),
              _curve_integral, summary=lambda p: f"{p.get('start') or 'start'} … {p.get('end') or 'end'}"),
        # ------------------------------------------------------------ grids
        Block("grid_map", "Map at a sweep value", "Grids", "The map of the grid at a value of its sweep (typed with its "
                                                           "unit: e.g. 100 mV), the nearest recorded.",
              (Port("Grid", (GRID,)),), IMAGE_OUT, (Param("value", "Sweep value", "quantity", "0"),), _grid_map,
              summary=lambda p: f"at {p.get('value')}"),
        Block("grid_integral", "Integral map", "Grids", "The integral of every spectrum of the grid over a range of the "
                                                        "sweep, as a map.",
              (Port("Grid", (GRID,)),), IMAGE_OUT,
              (Param("start", "From", "quantity", "", tip="Empty: the first point"),
               Param("end", "To", "quantity", "", tip="Empty: the last point")),
              _grid_integral, summary=lambda p: f"{p.get('start') or 'start'} … {p.get('end') or 'end'}"),
        Block("grid_average", "Average spectrum", "Grids", "The average of every spectrum of the grid.",
              (Port("Grid", (GRID,)),), (Port("Curves", CURVES),), (), _grid_average),
        # ------------------------------------------------------------ outputs
        Block("save_picture", "Save picture", "Outputs", "The image saved as a picture in the colours of a palette "
                                                         "(a scale bar on it if chosen).",
              (*IMAGE_IN, *NAMES_IN), (),
              (*_folder_params(),
               Param("format", "Format", "choice", "png", {"png": "PNG", "tiff": "TIFF", "jpeg": "JPEG"}),
               Param("colormap", "Palette", "colormap", "Default"),
               Param("levels", "Colour range", "choice", "robust",
                     {"robust": "Robust (0.5 … 99.5 % of the values)", "full": "Full (minimum … maximum)"}),
               Param("scale", "Pixels per point", "int", 1, minimum=1, maximum=16), *SCALE_BAR),
              _save_picture, summary=lambda p: f"{str(p.get('format', '')).upper()} → "
                                               f"{Path(p.get('folder') or RESULTS_FOLDER).name}"),
        Block("save_data", "Save data", "Outputs", "The data saved in the program's own format (.yidata: opens again "
                                                   "with its settings and processing notes), or as HDF5 / NeXus (.nxs: "
                                                   "for other programs — MATLAB, Python, Origin…).",
              (*DATA_IN, *NAMES_IN), (),
              (*_folder_params("{file}_{channel}_processed"),
               Param("format", "Format", "choice", "yidata", {"yidata": "This program's (.yidata)",
                                                             "nexus": "HDF5 / NeXus (.nxs)"})),
              _save_data, summary=lambda p: (".nxs" if p.get("format") == "nexus" else ".yidata")
              + f" → {Path(p.get('folder') or RESULTS_FOLDER).name}"),
        Block("save_text", "Save as text", "Outputs", "The data saved as text: an image as a matrix, curves in columns, "
                                                      "a grid one spectrum per row.",
              (*DATA_IN, *NAMES_IN), (),
              (*_folder_params(),
               Param("separator", "Separator", "choice", "tab", {"tab": "Tab (.txt)", "comma": "Comma (.csv)",
                                                                 "semicolon": "Semicolon (.csv)"})),
              _save_text, summary=lambda p: f"{p.get('separator')} → {Path(p.get('folder') or RESULTS_FOLDER).name}"),
        Block("table", "Table of values", "Outputs", "The values measured on every file gathered in one table (a row "
                                                     "per file), written as a CSV file when every file is done.",
              (Port("Values A", (VALUES,)), Port("Values B", (VALUES,), optional=True),
               Port("Values C", (VALUES,), optional=True)), (),
              (Param("path", "Table file", "save_file", "",
                     tip=f"Empty: “routine table.csv” in a folder “{RESULTS_FOLDER}” next to the first file"),
               Param("separator", "Separator", "choice", "comma", {"comma": "Comma", "semicolon": "Semicolon",
                                                                   "tab": "Tab"})),
              _table, _finish_table, summary=lambda p: Path(p.get("path") or "routine table.csv").name),
        Block("show", "Show in a window", "Outputs", "The data opened in a window of the workspace (at most the number "
                                                     "chosen: a long run does not fill the screen).",
              DATA_IN, (), (Param("most", "At most", "int", 10, minimum=1, maximum=500, suffix=" windows"),
                            Param("colormap", "Palette", "colormap", "(as set)", tip="The palette of the window (an "
                                                                                     "image's)"),
                            Param("view3d", "Its 3D view too", "bool", False, tip="An image: its 3D view opened")),
              _show,
              summary=lambda p: f"at most {p.get('most')}"),
        # ------------------------------------------------------------ notes
        Block("note", "Note", "Notes", "A note written on the diagram (not run).",
              params=(Param("text", "Text", "text", "A note"),), summary=lambda p: str(p.get("text", ""))),
    ]
    return blocks


CATEGORIES = ("Inputs", "Front panel", "Structures", "Loop body", "Subroutine body", "Decisions", "Numbers", "Text",
              "Lists", "Information", "Image processing", "Corrections", "Masks", "Geometry", "Fourier", "Arithmetic",
              "Analysis", "Curves", "Fitting & peaks", "Grids", "Advanced", "Outputs", "Probes", "Notes")
CATEGORY_COLOURS = {"Inputs": "#6d4c41", "Front panel": "#00838f", "Structures": "#263238", "Loop body": "#455a64",
                    "Subroutine body": "#455a64", "Decisions": "#ad1457", "Numbers": "#00796b", "Text": "#c2185b",
                    "Lists": "#37474f", "Information": "#5d4037", "Image processing": "#d35400",
                    "Corrections": "#bf360c", "Masks": "#8d6e63", "Geometry": "#b9770e", "Fourier": "#a04000",
                    "Arithmetic": "#7f8c8d", "Analysis": "#1e8449", "Curves": "#1f618d", "Fitting & peaks": "#154360",
                    "Grids": "#6c3483", "Advanced": "#4a235a", "Outputs": "#34495e", "Probes": "#00695c",
                    "Notes": "#b7950b"}
BLOCKS: dict[str, Block] = {block.key: block for block in _catalogue()}


def _extend() -> None:
    """The blocks of the logic, numbers, texts, lists, loops (:mod:`.routine_logic`), of the further tools
    (:mod:`.routine_tools`, :mod:`.routine_fits`) and of the texts, file names and headers (:mod:`.routine_text`)."""
    from . import routine_fits, routine_logic, routine_text, routine_tools

    for block in (*routine_logic.catalogue(), *routine_tools.catalogue(), *routine_fits.catalogue(),
                  *routine_text.catalogue()):
        if block.key in BLOCKS:
            raise ValueError(f"Two blocks named {block.key}")
        BLOCKS[block.key] = block


_extend()
