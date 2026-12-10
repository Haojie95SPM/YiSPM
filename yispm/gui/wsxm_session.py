# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""``.wsxm`` sessions (File ▸ Session ▸ Load, File ▸ Open, the data browser) opened as windows.

Every document of the session is read with this program's readers and opens where its window was in
the saving program (normal, minimized or maximized).  An image also gets what was saved in its own
header about its window:

* the palette (``[Red Info]``, ``[Green Info]``, ``[Blue Info]``, ``[Palette Generation Settings]``):
  a palette of the palette folder when the colours are the same, else a palette of its
  own, "<session> palette 1", "… 2" (one per different palette; File ▸ Session ▸ Save keeps them);
* the scale bar: shown or not (``[Graphic Layers]``), its length, place and colour
  (``[Scale Bar Settings]``: Position = its centre from the left and from the top, Size X = its length,
  in fractions of the image);
* the view: top view or 3D (``View type``), with its 3D settings (``[3D Representation Params]``);
* its title (``Document title``, without the frame size, which this program writes itself) and the
  processing applied before (``Image processes``; the data are saved processed): shown as
  "Processed before: plane → smooth → zoom".

A grid or line spectroscopy (``.gsi``) gets its palette and its processing; curves get the curves that
were shown and their drawing settings (``[Curve Settings]``, :func:`curve_window`), title and processing.

Not restored: the active window (not saved), the saving program's own options of the session
(``[Representation Settings]``) and linked profiles (``Multiple profiles``).
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import numpy as np

from ..core.data import GridData, ImageData, SpectrumData
from ..core.session import Session, SessionWindow
from ..io import detect_reader, load_file
from ..io import wsxm as text_header_formats
from ..io.wsxm.session import read_session
from . import colormaps
from .curve_style import ANGLES, SIDES, AxisStyle, CurveStyle, LineStyle
from .palettes import Palette, palette_from_sections
from .scale_bar import ScaleBarSettings
from .surface3d import DISPLAY_TYPES, Surface3DSettings

PEN_STYLES = {0: "solid", 1: "dash", 2: "dot", 3: "dash-dot", 4: "dash-dot-dot"}  # Windows PS_SOLID ... PS_DASHDOTDOT

_RGB = re.compile(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", re.IGNORECASE)
_FRAME_SIZE = re.compile(r"\s*\([^()]*\d[^()]*\sx\s[^()]*\d[^()]*\)")  # " (10.0nm x 10.0nm)"


def load_wsxm_session(path: str | Path) -> tuple[Session, list[str]]:
    """The windows of a ``.wsxm`` session and the problems met (missing files, unreadable documents)."""
    index = read_session(path)
    errors = []
    if index.missing:
        errors.append("Couldn't find the following files (in " + str(index.folder) + "): " + ", ".join(index.missing))
    palettes = _PaletteNames(Path(path).stem)
    windows = []
    for view in index.views:
        if view.path is None:
            continue
        try:
            datasets = load_file(view.path)
        except Exception as exc:  # one unreadable document must not stop the others
            errors.append(f"{view.name}: {type(exc).__name__}: {exc}")
            continue
        # a document of the session's own formats: its header describes its window
        own_header = getattr(detect_reader(view.path), "__module__", "").startswith(text_header_formats.__name__)
        for k, dataset in enumerate(datasets):
            state: dict = {}
            try:
                if own_header:
                    if isinstance(dataset, ImageData):
                        dataset, state = image_window(dataset, palettes)
                    elif isinstance(dataset, GridData):
                        dataset, state = grid_window(dataset, palettes)
                    elif isinstance(dataset, SpectrumData):
                        dataset, state = curve_window(dataset)
            except Exception as exc:  # the data are fine: open them with the default settings
                errors.append(f"{view.name}: display settings not restored ({type(exc).__name__}: {exc})")
            placement = view.placement if k == 0 else None  # (a file of several datasets: the others cascade)
            windows.append(SessionWindow(dataset=dataset, state=state,
                                         geometry=placement.geometry if placement else None,
                                         minimized=bool(placement and placement.minimized),
                                         maximized=bool(placement and placement.maximized)))
    preview = index.preview if index.preview_format in ("jpg", "jpeg") else None
    return Session(windows=windows, comment=index.comments, preview_jpeg=preview), errors


class _PaletteNames:
    """The palettes of a session's images: a palette of the program with the same colours, else one
    new palette per different set of colours ("Raw Data palette 1"...)."""

    def __init__(self, session_name: str):
        self.session_name = session_name
        self._known: list[tuple[str, np.ndarray]] | None = None
        self._new: list[tuple[str, np.ndarray]] = []

    def name_for(self, palette: Palette) -> str:
        table = palette.table()
        if self._known is None:
            self._known = [(name, colormaps.lookup_table(name)) for name in colormaps.colormap_names()]
        for name, known in self._known + self._new:
            if np.array_equal(known, table):
                return name
        palette.name = f"{self.session_name} palette {len(self._new) + 1}"
        name = colormaps.register_palette(palette)
        self._new.append((name, table))
        return name


def _lower(section: dict | None) -> dict[str, str]:
    return {str(k).strip().lower(): str(v).strip() for k, v in (section or {}).items()}


def _yes(value: str | None) -> bool:
    return str(value or "").strip().lower() in ("yes", "true", "1")


def _number(value: str | None, default: float) -> float:
    try:
        return float(str(value).strip().split()[0])
    except (ValueError, IndexError):
        return default


def _colour(value: str | None, default: tuple[int, int, int]) -> tuple[int, int, int]:
    match = _RGB.search(value or "")
    return tuple(int(np.clip(int(c), 0, 255)) for c in match.groups()) if match else default


def image_window(dataset: ImageData, palettes: _PaletteNames | None = None) -> tuple[ImageData, dict]:
    """An image of a session with the window state its header describes (see the module)."""
    header = dataset.metadata
    misc, general = _lower(header.get("Miscellaneous")), _lower(header.get("General Info"))
    state: dict = {"processing": [], **_palette_state(dataset, palettes)}  # (no palette saved: the default one)
    scale_bar = _scale_bar(header)
    if scale_bar is not None:
        state["map"] = {"scale_bar": scale_bar.to_dict()}
    if misc.get("view type", "").lower() == "3d":
        state["view_mode"] = "3d"
        state["surface3d"] = _surface3d(_lower(header.get("3D Representation Params"))).to_dict()
    title = _FRAME_SIZE.sub("", misc.get("document title", "")).strip()
    processes = [p.strip() for p in general.get("image processes", "").split(",") if p.strip()]
    changes: dict = {"name": title or dataset.name}
    if processes:
        note = " → ".join(processes)
        steps = (["derivative"] if any("deriv" in p.lower() for p in processes) else []) + \
                (["convolution"] if any(w in p.lower() for p in processes for w in ("laplac", "convol")) else [])
        changes["channels"] = [dataclasses.replace(c, meta={**c.meta, "Processing": note, "Steps": steps})
                               for c in dataset.channels]
    return dataclasses.replace(dataset, **changes), state


def _palette_state(dataset, palettes: _PaletteNames | None) -> dict:
    """``colormap`` / ``palette`` of a window from the palette in its header (none: {})."""
    try:
        palette = palette_from_sections(Palette(name=dataset.name), dataset.metadata, dataset.name)
    except ValueError:  # no palette in the header
        return {}
    name = (palettes or _PaletteNames("Session")).name_for(palette)
    return {"colormap": name, "palette": colormaps.colormap_state(name)}


def _processed_before(dataset, key: str):
    """The dataset with its earlier processing (``key`` of [General Info], e.g. "Curve processes") noted."""
    processes = [p.strip() for p in _lower(dataset.metadata.get("General Info")).get(key, "").split(",") if p.strip()]
    if not processes:
        return dataset
    return dataclasses.replace(dataset, info={**dataset.info, "Processed before": " → ".join(processes)})


def grid_window(dataset: GridData, palettes: _PaletteNames | None = None) -> tuple[GridData, dict]:
    """A grid or line spectroscopy (``.gsi``) of a session: its map in its palette."""
    return _processed_before(dataset, "image processes"), _palette_state(dataset, palettes)


def curve_window(dataset: SpectrumData) -> tuple[SpectrumData, dict]:
    """Curves of a session: the curves that were shown (``Line N, Show line``), their drawing settings
    (``[Curve Settings]``: colours, each line's colour / style / width, axes, zero markers, log scales)
    and their title.  The codes for scale modes, number notation and tick placement are not known:
    those keep the program's defaults."""
    settings = _lower(dataset.metadata.get("Curve Settings"))
    count = len(dataset.channels)
    shown = [_yes(settings.get(f"line {k}, show line", "yes")) for k in range(count)]
    if not any(shown):
        shown = [True] * count
    state: dict = {"shown": shown}
    if settings:
        state["curve_styles"] = {"0": _curve_style(settings, shown).to_dict()}
    title = _FRAME_SIZE.sub("", settings.get("document title", "")).strip()
    dataset = _processed_before(dataset, "curve processes")
    return (dataclasses.replace(dataset, name=title) if title else dataset), state


def _curve_style(settings: dict[str, str], shown: list[bool]) -> CurveStyle:
    style = CurveStyle()
    for key, attribute in (("background color", "background"), ("frame color", "frame"), ("axis color", "titles"),
                           ("grid color", "grid"), ("scales color", "scales")):
        if key in settings:
            setattr(style, attribute, _colour(settings[key], getattr(style, attribute)))
    drawn = [k for k, show in enumerate(shown) if show]  # the program numbers the curves it draws
    for j, k in enumerate(drawn):
        prefix = f"line {k}, "
        if not any(key.startswith(prefix) for key in settings):
            continue
        width = _number(settings.get(prefix + "pen width"), 0.0)
        style.lines[j] = LineStyle(colour=_colour(settings.get(prefix + "line color"), (0, 0, 0))
                                   if prefix + "line color" in settings else None,
                                   style=PEN_STYLES.get(int(_number(settings.get(prefix + "pen style"), 0)), "solid"),
                                   width=width if width > 0 else None)
    for side in SIDES:
        prefix = f"{side} scale, "
        if not any(key.startswith(prefix) for key in settings):
            continue
        axis = style.axes[side]
        precision = int(_number(settings.get(prefix + "values presicion"), -1))  # (sic, the file's key)
        angle = int(_number(settings.get(prefix + "text orientation"), 0))
        style.axes[side] = AxisStyle(show_axis=_yes(settings.get(prefix + "show axis", "yes" if axis.show_axis else "no")),
                                     show_values=_yes(settings.get(prefix + "show values", "yes")),
                                     show_ticks=_yes(settings.get(prefix + "show ticks", "yes")),
                                     precision=precision if precision >= 0 else None,
                                     angle=angle if angle in ANGLES else 0)
    for direction, side in (("x", "bottom"), ("y", "left")):
        marker = settings.get(f"{side} scale, show zero marker")
        if marker is not None:
            style.zero_markers[direction] = _yes(marker)
        style.scale[direction].log = settings.get(f"{side} scale, scale type", "").lower().startswith("log")
    return style


def _scale_bar(header: dict) -> ScaleBarSettings | None:
    """The scale bar of the image (None: nothing saved about it)."""
    layers = _lower(header.get("Graphic Layers"))
    settings = _lower(header.get("Scale Bar Settings"))
    shown = None
    for value in layers.values():  # "Name: Scalebar; Active: No;"
        fields = {k.strip().lower(): v.strip() for k, _, v in (part.partition(":") for part in value.split(";"))
                  if k.strip()}
        if fields.get("name", "").replace(" ", "").lower() == "scalebar":
            shown = _yes(fields.get("active"))
    if shown is None and not settings:
        return None
    bar = ScaleBarSettings()
    if shown is not None:
        bar.show = shown
    if settings:
        size = _number(settings.get("size x"), bar.percent / 100)
        position = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", settings.get("position", ""))
        if 0 < size <= 1:
            bar.measure, bar.percent = "percent", 100 * size
        if len(position) >= 2:  # the bar's centre, from the left and from the top
            bar.x = float(np.clip(float(position[0]) - size / 2, 0.0, 1.0))
            bar.y = float(np.clip(1.0 - float(position[1]), 0.0, 1.0))
        bar.default_colour = _yes(settings.get("default color", "yes"))
        bar.colour = _colour(settings.get("color"), bar.colour)
    return bar


def _surface3d(params: dict[str, str]) -> Surface3DSettings:
    """The 3D settings saved in an image's header, as this program's 3D settings (those it has)."""
    s = Surface3DSettings()
    kinds = list(DISPLAY_TYPES)
    display = int(_number(params.get("display type"), -1))
    if 0 <= display < len(kinds):
        s.display = kinds[display]
    if "perspective projection" in params:
        s.projection = "perspective" if _yes(params["perspective projection"]) else "orthogonal"
    for key, attribute in (("rotation angle", "rotation"), ("tilt angle", "tilt"), ("scale z", "z_scale"),
                           ("scale xy", "xy_scale"), ("offset x", "offset_x"), ("offset y", "offset_y"),
                           ("offset z", "offset_z"), ("light rotation angle", "light_rotation"),
                           ("light tilt angle", "light_tilt"), ("ambient light intensity", "ambient"),
                           ("diffuse light intensity", "diffuse"), ("specular light intensity", "specular")):
        if key in params:
            setattr(s, attribute, _number(params[key], getattr(s, attribute)))
    for key, attribute in (("keep proportions between scales", "keep_proportions"), ("draw profiles", "draw_profiles"),
                           ("draw base", "draw_base"), ("draw axes", "draw_axes"), ("draw text", "draw_amplitude"),
                           ("specular reflection", "specular_on")):
        if key in params:
            setattr(s, attribute, _yes(params[key]))
    for key, attribute in (("background color", "background"), ("base color", "base"), ("text color", "amplitude"),
                           ("axes color", "axes")):
        if key in params:
            setattr(s, attribute, _colour(params[key], getattr(s, attribute)))
    if "background color" in params:
        s.background_mode = "solid"  # (WSxM's background is one colour)
    return s
