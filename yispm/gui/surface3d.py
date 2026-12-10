# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""3D view of images (Image tool bar ▸ Top view / 3D, and 3D settings).

The image is drawn as a lit solid surface (user's wish: a better 3D picture than the classic ones of SPM programs, with
more ways to tune it):

* on the **graphics card** when it offers OpenGL 3.3 (:mod:`.gl_surface`): the heights as a mesh of triangles lit
  pixel by pixel, smooth edges (multisample anti-aliasing), turned and zoomed with the mouse at the screen's pace;
* else by a small **software renderer** of the program (numpy: the height field sampled at least as finely as the
  screen pixels, projected, kept per pixel by a depth buffer) — the same settings, no graphics card needed (remote
  desktops, virtual machines, the tests).

Both light the surface alike, in linear light: an ambient light dimmed where the surface hides the sky (ambient
occlusion), the light source stopped by the surface (cast shadows), a fill light from the other side and highlights
(Blinn–Phong); occlusion and shadows are worked out once per image and light (:mod:`yispm.processing.relief`).
Contour and grid lines can be drawn on the surface, axes with ticks and the colour scale around it.

* :class:`Surface3DSettings` - camera, surface, light, scene and output settings; :data:`LOOKS`: ready-made looks
* :func:`surface_model`      - what is drawn, ready for either renderer (heights, colours, occlusion, shadows)
* :class:`Camera`            - the projection: world → picture pixels, and its 4 × 4 matrix for the graphics card
* :func:`render_surface`     - the software renderer: an RGB (or RGBA) array
* :func:`render_picture`     - the picture with its annotations, on the graphics card if it can (a QImage)
* :class:`Surface3DView`     - the 3D view inside an image window (mouse: rotate, tilt, zoom, move)
* :class:`Surface3DDialog`   - the settings window: live preview, looks, picture and turntable animation
* :func:`write_stl`          - the solid (surface, walls, bottom) for 3D printing
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import struct
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets
from scipy import ndimage

from .. import APP_NAME
from ..core.units import format_quantity, prefixed_unit
from ..processing import relief
from ..processing.relief import HEIGHT_RANGES, INTERPOLATIONS
from .representation import ColourButton
from .scale_bar import TEXT, paint_scale_bar_along

# Display types and projections, in the order listed (the order of the display types is that of WSxM's numbers).
DISPLAY_TYPES = {"textured": "Colours only (no lighting)", "plain_shaded": "Lighting only (grey surface)",
                 "textured_shaded": "Colours and lighting"}
PROJECTIONS = {"orthogonal": "Orthogonal", "perspective": "Perspective"}
BACKGROUNDS = {"solid": "Plain colour", "gradient": "Gradient (top to bottom)"}
ANTIALIASING = {0: "Off", 2: "2 ×", 4: "4 ×", 8: "8 ×"}
VIDEO_FORMATS = {"gif": "Animated GIF", "mp4": "MP4 (H.264)", "avi": "AVI (Motion JPEG)"}
AUTO_HEIGHT = 0.3       # height of the surface at Z scale 1, as a fraction of its width
BASE_THICKNESS = 0.06   # of the surface base at first, as a fraction of the width (also the box framed in the picture)
PLAIN_COLOUR = (205, 205, 205)  # surface of the "lighting only" display
GAMMA = 2.2             # colours are lit in linear light: c_linear = c ** GAMMA
QUALITY_SAMPLES = (900_000, 400_000, 160_000, 60_000)  # software renderer: samples of the surface, High ... Low
SPACING = 0.7  # software renderer: largest distance between neighbouring points on the screen (pixels)
SETTINGS_GROUP = "surface3d"
VIEWS = {"Top": (0.0, 0.0), "Front": (0.0, 70.0), "Side": (90.0, 70.0), "Isometric": (45.0, 54.7)}


@dataclasses.dataclass
class Surface3DSettings:
    """How an image is drawn in 3D (angles in degrees; offsets and sizes in % of the picture or of the width)."""

    # camera
    display: str = "textured_shaded"
    projection: str = "orthogonal"
    fov: float = 25.0           # perspective: field of view (degrees)
    rotation: float = 30.0      # around the vertical axis
    tilt: float = 50.0          # 0: seen from above (as the top view), 90: from the side
    z_scale: float = 1.0        # heights (1: the height range is 30 % of the width)
    xy_scale: float = 1.0       # width and length
    keep_proportions: bool = False
    offset_x: float = 0.0
    offset_y: float = 0.0
    offset_z: float = 0.0       # lifts the surface above its base (% of the width)
    # surface
    height_range: str = "full"  # "full" or "robust" (without outliers)
    smoothing: float = 0.0      # Gaussian σ (pixels of the image) of the heights drawn
    interpolation: str = "linear"
    contours: int = 0           # contour lines on the surface (0: none)
    contour_colour: tuple[int, int, int] = (255, 255, 255)
    grid_lines: int = 0         # grid lines along the longer side (0: none)
    grid_colour: tuple[int, int, int] = (255, 255, 255)
    line_width: float = 1.2     # of the contour and grid lines (pixels of a picture 600 pixels high)
    # light
    light_rotation: float = 135.0  # light from the upper left of the image
    light_tilt: float = 45.0       # 0: from straight above
    light_colour: tuple[int, int, int] = (255, 255, 255)
    ambient: float = 0.45
    diffuse: float = 1.0
    fill: float = 0.2              # a second light from the other side, without shadows
    specular_on: bool = True
    specular: float = 0.25
    shininess: float = 40.0
    shadows: bool = True
    shadow_softness: float = 3.0   # the light's size (degrees): soft shadow edges
    occlusion: bool = True         # ambient occlusion
    occlusion_strength: float = 0.7
    occlusion_radius: float = 4.0  # % of the larger side
    # scene
    background_mode: str = "gradient"
    background: tuple[int, int, int] = (52, 56, 66)   # plain colour, or the top of the gradient
    background2: tuple[int, int, int] = (6, 6, 9)     # the bottom of the gradient
    draw_profiles: bool = False
    draw_base: bool = True
    base_thickness: float = 6.0    # % of the width
    base: tuple[int, int, int] = (192, 192, 192)
    draw_axes: bool = False
    axes_ticks: bool = True        # the axes with ticks and round values (else three lines with the sizes)
    axes: tuple[int, int, int] = (220, 220, 220)
    draw_amplitude: bool = False
    amplitude: tuple[int, int, int] = (255, 255, 80)
    draw_colour_bar: bool = False
    text_size: float = 100.0       # % of the program's size of the texts
    # output
    antialiasing: int = 4          # graphics card: samples per pixel (0: none)
    quality: int = 1               # software renderer's preview quality: 0 (high) ... 3 (low)

    COLOURS = ("contour_colour", "grid_colour", "light_colour", "background", "background2", "base", "axes",
               "amplitude")
    CHOICES = {"display": DISPLAY_TYPES, "projection": PROJECTIONS, "background_mode": BACKGROUNDS,
               "height_range": HEIGHT_RANGES, "interpolation": INTERPOLATIONS, "antialiasing": ANTIALIASING}

    def to_dict(self) -> dict:
        data = dataclasses.asdict(self)
        for key in self.COLOURS:
            data[key] = list(data[key])
        return data

    @classmethod
    def from_dict(cls, data: dict | None) -> "Surface3DSettings":
        settings = cls()
        for field in dataclasses.fields(cls):
            if not data or field.name not in data:
                continue
            value = data[field.name]
            default = getattr(settings, field.name)
            try:
                if isinstance(default, tuple):
                    value = tuple(int(v) for v in value)[:3]
                    if len(value) != 3:
                        continue
                elif isinstance(default, bool):
                    value = bool(value)
                elif isinstance(default, int):
                    value = int(value)
                elif isinstance(default, float):
                    value = float(value)
                else:
                    value = str(value)
            except (TypeError, ValueError):
                continue
            if isinstance(value, float) and not math.isfinite(value):
                continue
            setattr(settings, field.name, value)
        for name, choices in cls.CHOICES.items():
            if getattr(settings, name) not in choices:
                setattr(settings, name, getattr(cls(), name))
        return settings

    def copy(self) -> "Surface3DSettings":
        return dataclasses.replace(self)

    @classmethod
    def load(cls, store: QtCore.QSettings) -> "Surface3DSettings":
        """The defaults chosen with "Set as default" (else the program's)."""
        text = store.value(f"{SETTINGS_GROUP}/defaults", "")
        try:
            return cls.from_dict(json.loads(text)) if text else cls()
        except (TypeError, ValueError):
            return cls()

    def save(self, store: QtCore.QSettings) -> None:
        store.setValue(f"{SETTINGS_GROUP}/defaults", json.dumps(self.to_dict()))


# Ready-made looks (user's wish: a good picture in one click): the light and the scene; the camera, the surface's
# colours and the annotations' choices are kept.
LOOK_FIELDS = ("light_rotation", "light_tilt", "light_colour", "ambient", "diffuse", "fill", "specular_on", "specular",
               "shininess", "shadows", "shadow_softness", "occlusion", "occlusion_strength", "occlusion_radius",
               "background_mode", "background", "background2", "base", "axes", "amplitude")
LOOKS: dict[str, dict] = {
    "Default": {},
    "Soft studio": dict(light_tilt=35.0, ambient=0.5, fill=0.25, specular=0.15, shininess=25.0, shadow_softness=8.0,
                        occlusion_strength=0.9, occlusion_radius=6.0, background=(96, 100, 108),
                        background2=(30, 32, 36)),
    "Grazing light (fine detail)": dict(light_tilt=72.0, ambient=0.3, diffuse=1.2, fill=0.1, specular_on=False,
                                        shadow_softness=1.5, occlusion_strength=0.5, occlusion_radius=2.0,
                                        background_mode="solid", background=(0, 0, 0)),
    "Glossy": dict(ambient=0.4, specular=0.7, shininess=90.0, occlusion_strength=0.6),
    "Publication (white)": dict(ambient=0.5, fill=0.25, specular=0.15, shadow_softness=4.0,
                                background_mode="solid", background=(255, 255, 255), base=(200, 200, 200),
                                axes=(0, 0, 0), amplitude=(0, 0, 0)),
    "Classic (no shadows)": dict(ambient=0.6, fill=0.0, specular_on=False, shadows=False, occlusion=False,
                                 background_mode="solid", background=(0, 0, 0)),
}


def apply_look(settings: Surface3DSettings, name: str) -> Surface3DSettings:
    """``settings`` with the light and scene of the look ``name`` (:data:`LOOKS`)."""
    default = Surface3DSettings()
    values = {field: getattr(default, field) for field in LOOK_FIELDS}
    values.update(LOOKS.get(name, {}))
    return dataclasses.replace(settings, **values)


_DEFAULTS = Surface3DSettings()


def default_settings() -> Surface3DSettings:
    """The settings of new image windows ("Set as default" in the 3D settings window, else the program's)."""
    return _DEFAULTS.copy()


def set_default_settings(settings: Surface3DSettings) -> None:
    global _DEFAULTS
    _DEFAULTS = settings.copy()


# ------------------------------------------------------------------- what is drawn
@dataclasses.dataclass(eq=False)
class SurfaceModel:
    """What the 3D view draws, ready for either renderer: the heights (0 … 1, :class:`.relief.Heights`), the colours
    on their points (rows × cols × 3, uint8; None: the plain grey surface), the share of the sky hidden at each point
    (None: no ambient occlusion), the light reaching it (None: no shadows); the image's size (0: unknown, in pixels)
    and number of points."""
    heights: relief.Heights
    colours: np.ndarray | None
    occlusion: np.ndarray | None
    shadow: np.ndarray | None
    x_size: float
    y_size: float
    image_shape: tuple[int, int]

    @property
    def low(self) -> float:
        return self.heights.low

    @property
    def high(self) -> float:
        return self.heights.high

    def sizes(self) -> tuple[float, float]:
        """The image's sides (in its X-Y unit, or in pixels when it has no size)."""
        rows, cols = self.image_shape
        return (self.x_size, self.y_size) if self.x_size > 0 and self.y_size > 0 else (float(cols), float(rows))


_CACHE: OrderedDict = OrderedDict()   # (what, its inputs) -> heights, colours, occlusion or shadows
CACHE_SIZE = 16


def _cached(key: tuple, make):
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    value = make()
    _CACHE[key] = value
    while len(_CACHE) > CACHE_SIZE:
        _CACHE.popitem(last=False)
    return value


def _digest(array: np.ndarray) -> tuple:
    """A fingerprint of an array's values (the same values: the same work done once)."""
    data = np.ascontiguousarray(array)
    return data.shape, str(data.dtype), hashlib.blake2b(memoryview(data).cast("B"), digest_size=16).hexdigest()


def _proportions(x_size: float, y_size: float, shape: tuple[int, int]) -> tuple[float, float]:
    """Width and length of the surface in world units (the larger 1) at X-Y scale 1."""
    rows, cols = shape
    physical = (x_size, y_size) if x_size > 0 and y_size > 0 else (float(cols), float(rows))
    largest = max(physical)
    return physical[0] / largest, physical[1] / largest


def _colours_on(texture: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    colours = np.nan_to_num(np.asarray(texture, dtype=float)[..., :3], nan=0.88)  # (no data: light grey)
    colours = relief.resample(np.clip(colours, 0.0, 1.0), shape, 1)
    return (np.clip(colours, 0.0, 1.0) * 255 + 0.5).astype(np.uint8)


def _relief_ratio(settings: Surface3DSettings) -> float:
    """World height of the full height range at X-Y scale 1 (the slopes depend on Z scale / X-Y scale only)."""
    return AUTO_HEIGHT * settings.z_scale / max(settings.xy_scale, 1e-9)


def model_key(settings: Surface3DSettings) -> tuple:
    """The settings the :class:`SurfaceModel` depends on (others: only the camera, the light's strengths, colours)."""
    lit = settings.display != "textured"
    return (settings.height_range, round(settings.smoothing, 4), settings.interpolation, round(_relief_ratio(settings), 9),
            lit and settings.occlusion, round(settings.occlusion_radius, 4) if lit and settings.occlusion else None,
            (round(settings.light_rotation, 2), round(settings.light_tilt, 2), round(settings.shadow_softness, 3))
            if lit and settings.shadows else None)


def surface_model(z: np.ndarray, x_size: float, y_size: float, texture: np.ndarray | None,
                  settings: Surface3DSettings) -> SurfaceModel | None:
    """What the 3D view draws of the image ``z`` (row 0 at the top) coloured by ``texture`` (rows × cols × 3, 0 … 1;
    None: grey), for ``settings``; None for an image of fewer than 2 × 2 points.  The parts are kept (:data:`_CACHE`):
    turning, zooming or changing the colours does not work out the heights, occlusion or shadows again."""
    z = np.asarray(z, dtype=float)
    if z.ndim != 2 or min(z.shape) < 2:
        return None
    data = _digest(z)
    heights_key = ("heights", data, settings.height_range, round(settings.smoothing, 4), settings.interpolation)
    heights = _cached(heights_key, lambda: relief.prepare_heights(z, settings.height_range, settings.smoothing,
                                                                  settings.interpolation))
    shape = heights.values.shape
    colours = None
    if texture is not None and settings.display != "plain_shaded":
        texture = np.asarray(texture)
        colours = _cached(("colours", _digest(texture), shape), lambda: _colours_on(texture, shape))
    width, length = _proportions(x_size, y_size, z.shape)
    ratio = _relief_ratio(settings)
    dx, dy = width / max(shape[1] - 1, 1), length / max(shape[0] - 1, 1)
    lit = settings.display != "textured"
    occlusion = shadow = None
    if lit and settings.occlusion:
        radius = settings.occlusion_radius / 100.0 * max(width, length)
        occlusion = _cached(("occlusion", heights_key, round(ratio, 9), width, length, round(radius, 6)),
                            lambda: relief.ambient_occlusion(heights.values * ratio, dx, dy, radius))
    if lit and settings.shadows:
        light = (round(settings.light_rotation, 2), round(settings.light_tilt, 2), round(settings.shadow_softness, 3))
        shadow = _cached(("shadow", heights_key, round(ratio, 9), width, length, light),
                         lambda: relief.cast_shadows(heights.values * ratio, dx, dy, *light))
    return SurfaceModel(heights, colours, occlusion, shadow, float(x_size), float(y_size), z.shape)


# ------------------------------------------------------------------- the camera
@dataclasses.dataclass
class _Scene:
    """The surface in world units: width 1 at most (X-Y scale 1), centred on the origin, z up."""

    width: float               # world extent along x (columns)
    length: float              # world extent along y (rows; row 0 is +y)
    floor: float               # world z of the lowest height drawn (heights 0)
    full: float                # world height of the height range (heights 0 … 1)
    lift: float                # the surface lifted above its base (Offsets ▸ Z)
    base: float                # world z of the base

    @property
    def top(self) -> float:
        return self.floor + self.lift + self.full

    def z(self, heights: np.ndarray) -> np.ndarray:
        """World z of heights 0 … 1."""
        return self.floor + self.lift + np.asarray(heights) * self.full


def _scene(shape: tuple[int, int], x_size: float, y_size: float, settings: Surface3DSettings) -> _Scene:
    width, length = _proportions(x_size, y_size, shape)
    floor = -AUTO_HEIGHT / 2  # the lowest point stays here: a larger Z scale raises the features
    return _Scene(width * settings.xy_scale, length * settings.xy_scale, floor, AUTO_HEIGHT * settings.z_scale,
                  settings.offset_z / 100.0, floor - max(settings.base_thickness, 0.0) / 100.0)


def model_scene(model: SurfaceModel, settings: Surface3DSettings) -> _Scene:
    return _scene(model.image_shape, model.x_size, model.y_size, settings)


def camera_distance(settings: Surface3DSettings) -> float | None:
    """Perspective: the eye's distance from the centre, in widths of the surface (from the field of view); None:
    orthogonal."""
    if settings.projection != "perspective":
        return None
    fov = min(max(settings.fov, 5.0), 60.0)
    return 0.5 / math.tan(math.radians(fov) / 2.0) + 0.5


def _rotation(settings: Surface3DSettings):
    phi, theta = math.radians(settings.rotation), math.radians(settings.tilt)
    return math.cos(phi), math.sin(phi), math.cos(theta), math.sin(theta)


def _project(x, y, z, settings: Surface3DSettings):
    """World -> (screen x, screen y up, depth towards the eye), before fitting to the picture."""
    cp, sp, ct, st = _rotation(settings)
    x1 = x * cp - y * sp
    y1 = x * sp + y * cp
    sx = x1
    sy = y1 * ct + z * st
    depth = -y1 * st + z * ct
    distance = camera_distance(settings)
    if distance is not None:
        factor = distance / (distance - depth)
        sx, sy = sx * factor, sy * factor
    return sx, sy, depth


def _eye(settings: Surface3DSettings) -> np.ndarray:
    """Direction from the surface towards the eye, in world units (orthogonal view): the depth axis
    of :func:`_project` (depth = -x sinφ sinθ - y cosφ sinθ + z cosθ)."""
    cp, sp, ct, st = _rotation(settings)
    return np.array([-sp * st, -cp * st, ct])


class Camera:
    """How the scene is seen in a picture of ``width`` × ``height`` pixels: the box of the surface (at scales 1) fills
    90 % of it, the offsets move it.  :meth:`to_pixels` maps world points to pixels (the software renderer, the
    annotations), :meth:`matrix` gives the same mapping to the graphics card (clip coordinates)."""

    def __init__(self, scene: _Scene, settings: Surface3DSettings, width: int, height: int):
        self.scene, self.settings, self.width, self.height = scene, settings, width, height
        unit = dataclasses.replace(settings, xy_scale=1.0, z_scale=1.0, offset_z=0.0)
        w, l = scene.width / settings.xy_scale, scene.length / settings.xy_scale
        corners = np.array([(x, y, z) for x in (-w / 2, w / 2) for y in (-l / 2, l / 2)
                            for z in (-AUTO_HEIGHT / 2 - BASE_THICKNESS, AUTO_HEIGHT / 2)])
        sx, sy, _ = _project(corners[:, 0], corners[:, 1], corners[:, 2], unit)
        span_x, span_y = max(np.ptp(sx), 1e-9), max(np.ptp(sy), 1e-9)
        self.scale = min(width * 0.9 / span_x, height * 0.9 / span_y)
        self.cx, self.cy = (sx.max() + sx.min()) / 2, (sy.max() + sy.min()) / 2
        self.dx, self.dy = settings.offset_x / 100.0 * width, settings.offset_y / 100.0 * height
        self.distance = camera_distance(settings)
        self.eye = _eye(settings)

    def to_pixels(self, x, y, z):
        """World -> (pixel x, pixel y down, depth towards the eye)."""
        px, py, depth = _project(x, y, z, self.settings)
        return (self.width / 2 + (px - self.cx) * self.scale + self.dx,
                self.height / 2 - (py - self.cy) * self.scale - self.dy, depth)

    def eye_position(self) -> np.ndarray:
        """Perspective: where the eye is (world units)."""
        return self.eye * (self.distance or 0.0)

    def depth_range(self) -> tuple[float, float]:
        s = self.scene
        corners = np.array([(x, y, z) for x in (-s.width / 2, s.width / 2) for y in (-s.length / 2, s.length / 2)
                            for z in (s.base, max(s.top, s.base + 1e-6))])
        depth = _project(corners[:, 0], corners[:, 1], corners[:, 2], self.settings)[2]
        margin = 0.02 * (float(np.ptp(depth)) + 1e-6)
        return float(depth.min()) - margin, float(depth.max()) + margin

    def matrix(self) -> np.ndarray:
        """The 4 × 4 matrix world → clip coordinates (rows: x, y, z, w) of the same projection, for the graphics card:
        x_clip = (2·scale/W)·sx + (2/W)(dx − cx·scale)·w, y_clip likewise, w = 1 − depth/distance (perspective) or 1,
        z_clip = a·depth + b chosen so that z_clip / w goes from −0.98 (nearest) to 0.98 over the scene."""
        cp, sp, ct, st = _rotation(self.settings)
        sx_row = np.array([cp, -sp, 0.0, 0.0])
        sy_row = np.array([sp * ct, cp * ct, st, 0.0])
        depth_row = np.array([-sp * st, -cp * st, ct, 0.0])
        one = np.array([0.0, 0.0, 0.0, 1.0])
        near, far = self.depth_range()[1], self.depth_range()[0]
        if self.distance is not None:
            distance = max(self.distance, near + 0.05)
            w_row = one - depth_row / distance

            def w_at(d):
                return 1.0 - d / distance
        else:
            w_row = one

            def w_at(_d):
                return 1.0
        # a·near + b = −0.98·w(near), a·far + b = 0.98·w(far)
        a = (-0.98 * w_at(near) - 0.98 * w_at(far)) / (near - far)
        b = 0.98 * w_at(far) - a * far
        W, H = float(self.width), float(self.height)
        x_row = 2 * self.scale / W * sx_row + 2 / W * (self.dx - self.cx * self.scale) * w_row
        y_row = 2 * self.scale / H * sy_row + 2 / H * (self.dy - self.cy * self.scale) * w_row
        z_row = a * depth_row + b * one
        return np.array([x_row, y_row, z_row, w_row], dtype=np.float64)


def _fit(scene: _Scene, settings: Surface3DSettings, width: int, height: int):
    """(world → pixels, scale): see :class:`Camera`."""
    camera = Camera(scene, settings, width, height)
    return camera.to_pixels, camera.scale


# ------------------------------------------------------------------- light
def _light(settings: Surface3DSettings) -> np.ndarray:
    phi, theta = math.radians(settings.light_rotation), math.radians(settings.light_tilt)
    return np.array([math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)])


def _fill_light(settings: Surface3DSettings) -> np.ndarray:
    """The fill light: from the other side of the image than the light source, at most 60° from the vertical."""
    phi, theta = math.radians(settings.light_rotation + 180.0), math.radians(min(settings.light_tilt, 60.0))
    return np.array([math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)])


def _linear(colour) -> np.ndarray:
    return np.power(np.clip(np.asarray(colour, dtype=float), 0.0, 1.0), GAMMA)


def light_terms(settings: Surface3DSettings) -> dict:
    """The strengths and directions both renderers light with."""
    total = max(settings.ambient + settings.diffuse + settings.fill, 1e-9)
    return dict(light=_light(settings), fill_dir=_fill_light(settings), ambient=settings.ambient, diffuse=settings.diffuse,
                fill=settings.fill, total=total, colour=_linear(np.array(settings.light_colour) / 255.0),
                specular=settings.specular if settings.specular_on else 0.0, shininess=max(settings.shininess, 1.0),
                sky=settings.occlusion_strength if settings.occlusion else 0.0)


def _shade(colours: np.ndarray, normals: np.ndarray, settings: Surface3DSettings, shaded: bool,
           occlusion: np.ndarray | None = None, shadow: np.ndarray | None = None) -> np.ndarray:
    """Colours (0 … 1, sRGB) lit, in linear light: the ambient light × the sky seen (1 − strength × occlusion), the
    light source × max(0, n̂·l̂) × the light reaching the point (shadows), the fill light × max(0, n̂·f̂) × the sky
    seen, divided by the sum of the three strengths (a flat surface under the light keeps about its colour); plus
    the highlight k_s (n̂·ĥ)^s, ĥ halfway between the light and the eye."""
    if not shaded:
        return colours
    terms = light_terms(settings)
    lambert = np.clip(normals @ terms["light"], 0.0, None)
    soft = np.clip(normals @ terms["fill_dir"], 0.0, None)
    sky = 1.0 - terms["sky"] * occlusion if occlusion is not None else 1.0
    sun = shadow if shadow is not None else 1.0
    amount = (terms["ambient"] * sky + terms["diffuse"] * lambert * sun + terms["fill"] * soft * sky) / terms["total"]
    out = _linear(colours) * (np.asarray(amount)[..., None] * terms["colour"])
    if terms["specular"] > 0:
        half = terms["light"] + _eye(settings)
        half /= np.linalg.norm(half) or 1.0
        highlight = np.clip(normals @ half, 0.0, None) ** terms["shininess"] * (lambert > 0) * sun
        out = out + terms["specular"] * np.asarray(highlight)[..., None] * terms["colour"]
    return np.power(np.clip(out, 0.0, 1.0), 1.0 / GAMMA)


# ------------------------------------------------------------------- software renderer
def _zoom(values: np.ndarray, factors: tuple[float, float], order: int) -> np.ndarray:
    if factors == (1.0, 1.0):
        return values
    zoom = factors + (1.0,) * (values.ndim - 2)
    return ndimage.zoom(values, zoom, order=order, mode="nearest", grid_mode=False)


def background_picture(settings: Surface3DSettings, width: int, height: int) -> np.ndarray:
    """The background (height × width × 3, 0 … 1): a plain colour, or a gradient from the top colour to the bottom
    one."""
    top = np.array(settings.background, dtype=np.float32) / 255.0
    if settings.background_mode != "gradient":
        picture = np.empty((height, width, 3), dtype=np.float32)
        picture[...] = top
        return picture
    bottom = np.array(settings.background2, dtype=np.float32) / 255.0
    t = np.linspace(0.0, 1.0, max(height, 1), dtype=np.float32)[:, None, None]
    return np.broadcast_to(top + (bottom - top) * t, (height, width, 3)).copy()


def _line_marks(values: np.ndarray, count: float, axis: int) -> np.ndarray:
    """Lines one sample wide where ``values`` (0 … 1) × ``count`` crosses a whole number between neighbours along
    ``axis`` — the numbers 1 … ⌈count⌉ − 1 only (not the edges 0 and 1)."""
    level = np.floor(values * count)
    marks = np.zeros(values.shape, dtype=bool)
    first = (slice(None, -1), slice(None)) if axis == 0 else (slice(None), slice(None, -1))
    second = (slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))
    top = np.maximum(level[first], level[second])
    marks[first] |= (level[first] != level[second]) & (top >= 1) & (top <= math.ceil(count) - 1)
    return marks


def grid_cells(settings: Surface3DSettings, scene: _Scene) -> tuple[float, float]:
    """Grid lines: the number of (square) cells along X and Y — ``grid_lines`` along the longer side."""
    largest = max(scene.width, scene.length, 1e-12)
    return settings.grid_lines * scene.width / largest, settings.grid_lines * scene.length / largest


def _surface_lines(colours: np.ndarray, heights01: np.ndarray, settings: Surface3DSettings,
                   scene: _Scene) -> np.ndarray:
    """Contour lines (``contours`` levels between the lowest and highest heights) and grid lines (``grid_lines``
    cells along the longer side, square) painted on the colours (software renderer: one sample wide)."""
    if settings.contours <= 0 and settings.grid_lines <= 0:
        return colours
    colours = np.array(colours, dtype=np.float32, copy=True)
    if settings.contours > 0:
        bands = settings.contours + 1
        marks = _line_marks(heights01, bands, 0) | _line_marks(heights01, bands, 1)
        colours[marks] = np.array(settings.contour_colour, dtype=np.float32) / 255.0
    if settings.grid_lines > 0:
        rows, cols = heights01.shape
        cells_x, cells_y = grid_cells(settings, scene)
        u = np.broadcast_to(np.linspace(0.0, 1.0, cols)[None, :], heights01.shape)
        v = np.broadcast_to(np.linspace(0.0, 1.0, rows)[:, None], heights01.shape)
        marks = _line_marks(u, cells_x, 1) | _line_marks(v, cells_y, 0)
        colours[marks] = np.array(settings.grid_colour, dtype=np.float32) / 255.0
    return colours


def render_surface(z: np.ndarray, x_size: float, y_size: float, texture: np.ndarray | None,
                   settings: Surface3DSettings, width: int, height: int,
                   samples: int = QUALITY_SAMPLES[0], smooth: bool = True, alpha: bool = False) -> np.ndarray:
    """The image ``z`` (row 0 at the top) drawn in 3D by the software renderer: a ``height`` × ``width`` × 3 uint8
    picture (× 4 with ``alpha``: transparent where nothing is drawn).

    ``texture``: the colours of the pixels (rows × cols × 3, 0…1; None: grey), e.g. the image in its colour map;
    ``samples``: how many points of the surface are drawn at most (quality).
    """
    model = surface_model(z, x_size, y_size, texture, settings)
    return render_model(model, settings, width, height, samples, smooth, alpha)


def render_model(model: SurfaceModel | None, settings: Surface3DSettings, width: int, height: int,
                 samples: int = QUALITY_SAMPLES[0], smooth: bool = True, alpha: bool = False) -> np.ndarray:
    """:func:`render_surface` of a :class:`SurfaceModel`."""
    picture = background_picture(settings, width, height)
    drawn = np.zeros((height, width), dtype=bool)
    if model is None or width < 4 or height < 4:
        return _finished(picture, drawn, alpha)
    scene = model_scene(model, settings)
    to_pixels = Camera(scene, settings, width, height).to_pixels
    values = model.heights.values.astype(float)
    rows, cols = values.shape
    plain = settings.display == "plain_shaded" or model.colours is None
    shaded = settings.display != "textured"

    # sampling: neighbouring samples about a pixel apart on most of the surface (within the budget);
    # the steep places (walls of steps, spikes) are bridged afterwards (_bridges)
    world = scene.z(values)
    stride = max(1, max(rows, cols) // 160)
    xs = np.linspace(-scene.width / 2, scene.width / 2, cols)[::stride]
    ys = np.linspace(scene.length / 2, -scene.length / 2, rows)[::stride]
    px, py, _ = to_pixels(xs[None, :], ys[:, None], world[::stride, ::stride])
    step_c = np.percentile(np.hypot(np.diff(px, axis=1), np.diff(py, axis=1)), 90) / stride if px.shape[1] > 1 else 1.0
    step_r = np.percentile(np.hypot(np.diff(px, axis=0), np.diff(py, axis=0)), 90) / stride if px.shape[0] > 1 else 1.0
    factor_c, factor_r = max(step_c / SPACING, 2.0 / cols), max(step_r / SPACING, 2.0 / rows)
    over = math.sqrt(rows * factor_r * cols * factor_c / max(samples, 1000))
    if over > 1:
        factor_r, factor_c = factor_r / over, factor_c / over
    factors = (max(factor_r, 2.0 / rows), max(factor_c, 2.0 / cols))

    heights = _zoom(world, factors, 1)
    mask = _zoom(model.heights.mask.astype(np.uint8), factors, 0).astype(bool)
    n_rows, n_cols = heights.shape
    x = np.linspace(-scene.width / 2, scene.width / 2, n_cols, dtype=np.float32)
    y = np.linspace(scene.length / 2, -scene.length / 2, n_rows, dtype=np.float32)
    dx = scene.width / max(n_cols - 1, 1)
    dy = scene.length / max(n_rows - 1, 1)
    slope_x = np.gradient(heights, dx, axis=1)
    slope_y = -np.gradient(heights, dy, axis=0)  # rows go towards -y
    normals = np.stack([-slope_x, -slope_y, np.ones_like(heights)], axis=-1)
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    if plain:
        colours = np.broadcast_to(np.array(PLAIN_COLOUR, dtype=float) / 255.0, heights.shape + (3,))
    else:
        colours = _zoom(model.colours.astype(np.float32) / 255.0, factors, 1 if smooth else 0)
        colours = np.clip(colours, 0.0, 1.0)[:n_rows, :n_cols]
    if settings.contours > 0 or settings.grid_lines > 0:
        heights01 = (heights - scene.floor - scene.lift) / (scene.full or 1.0)
        colours = _surface_lines(colours, heights01, settings, scene)
    occlusion = _zoom(model.occlusion, factors, 1)[:n_rows, :n_cols] if model.occlusion is not None else None
    shadow = _zoom(model.shadow, factors, 1)[:n_rows, :n_cols] if model.shadow is not None else None
    colours = _shade(colours, normals, settings, shaded or plain, occlusion, shadow)

    # every point on the screen: (x, y, depth, colour) layers, joined by the depth buffer below
    gx, gy, gdepth = to_pixels(x[None, :], y[:, None], heights)
    layers = [(gx[mask], gy[mask], gdepth[mask], colours[mask])]
    budget = max(samples, 1000) * 3
    for axis in (0, 1):
        bridge = _bridges(gx, gy, gdepth, colours, mask, axis, budget)
        if bridge is not None:
            layers.append(bridge)

    if settings.draw_base:  # the four walls down to the base, lit as vertical faces
        base_colour = np.array(settings.base, dtype=float) / 255.0
        for edge_x, edge_y, edge_z, normal in (
                (x, np.full(n_cols, y[0]), heights[0], (0.0, 1.0, 0.0)),
                (x, np.full(n_cols, y[-1]), heights[-1], (0.0, -1.0, 0.0)),
                (np.full(n_rows, x[0]), y, heights[:, 0], (-1.0, 0.0, 0.0)),
                (np.full(n_rows, x[-1]), y, heights[:, -1], (1.0, 0.0, 0.0))):
            bottom = to_pixels(edge_x, edge_y, np.full(edge_x.shape, scene.base))
            top = to_pixels(edge_x, edge_y, edge_z)
            reach = float(np.nanmax(np.hypot(top[0] - bottom[0], top[1] - bottom[1]))) if edge_x.size else 0.0
            steps = int(min(max(reach / SPACING, 2), 3000))
            t = np.linspace(0.0, 1.0, steps, dtype=np.float32)[:, None]
            wall_z = scene.base + t * (edge_z[None, :] - scene.base)
            wall_colour = _shade(np.broadcast_to(base_colour, (1, 3)), np.array([normal]), settings, True)[0]
            wx, wy, wdepth = to_pixels(np.broadcast_to(edge_x[None, :], wall_z.shape),
                                       np.broadcast_to(edge_y[None, :], wall_z.shape), wall_z)
            wall_colours = np.broadcast_to(wall_colour, wall_z.shape + (3,))
            everywhere = np.ones(wall_z.shape, dtype=bool)
            layers.append((wx.ravel(), wy.ravel(), wdepth.ravel(), wall_colours.reshape(-1, 3)))
            bridge = _bridges(wx, wy, wdepth, wall_colours, everywhere, 1, budget)  # sparse edge samples
            if bridge is not None:
                layers.append(bridge)

    px = np.concatenate([np.ravel(layer[0]) for layer in layers])
    py = np.concatenate([np.ravel(layer[1]) for layer in layers])
    depth = np.concatenate([np.ravel(layer[2]) for layer in layers])
    all_colours = np.concatenate([np.asarray(layer[3], dtype=np.float32).reshape(-1, 3) for layer in layers])
    finite = np.isfinite(px) & np.isfinite(py) & np.isfinite(depth)
    px, py, depth, all_colours = px[finite], py[finite], depth[finite], all_colours[finite]
    ix, iy = np.floor(px).astype(np.int64), np.floor(py).astype(np.int64)
    inside = (ix >= 0) & (ix < width) & (iy >= 0) & (iy < height)
    pixel = (iy * width + ix)[inside]
    depth = depth[inside]
    if not pixel.size:
        return _finished(picture, drawn, alpha)
    # each pixel: the nearest point first (one sort of pixel and quantized distance: quicker than lexsort)
    near, far = float(depth.max()), float(depth.min())
    distance = ((near - depth) / ((near - far) or 1.0) * (2 ** 20 - 1)).astype(np.int64)
    order = np.argsort((pixel << 20) | distance)
    first = np.ones(order.size, dtype=bool)
    first[1:] = pixel[order][1:] != pixel[order][:-1]
    winners = order[first]
    flat = picture.reshape(-1, 3)
    flat[pixel[winners]] = all_colours[inside][winners]
    drawn.reshape(-1)[pixel[winners]] = True
    _close_gaps(picture, drawn)
    return _finished(picture, drawn, alpha)


def _finished(picture: np.ndarray, drawn: np.ndarray, alpha: bool) -> np.ndarray:
    rgb = (np.clip(picture, 0.0, 1.0) * 255 + 0.5).astype(np.uint8)
    if not alpha:
        return rgb
    rgba = np.zeros(rgb.shape[:2] + (4,), dtype=np.uint8)
    rgba[..., :3] = np.where(drawn[..., None], rgb, 0)
    rgba[..., 3] = np.where(drawn, 255, 0)
    return rgba


def _bridges(px: np.ndarray, py: np.ndarray, depth: np.ndarray, colours: np.ndarray, mask: np.ndarray,
             axis: int, budget: int):
    """Points between neighbouring samples (along ``axis`` of the grid) that lie more than a pixel
    apart on the screen — the walls of steps and the sides of spikes — interpolated in screen
    space, so that the surface has no holes there.  None if there is nothing to bridge."""
    first = (slice(None, -1), slice(None)) if axis == 0 else (slice(None), slice(None, -1))
    second = (slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))
    distance = np.hypot(px[second] - px[first], py[second] - py[first])
    with np.errstate(invalid="ignore"):
        extra = np.where(mask[first] & mask[second] & np.isfinite(distance),
                         np.ceil(np.nan_to_num(distance) / SPACING) - 1, 0)
    extra = np.clip(extra, 0, 4000).astype(np.int64).ravel()
    total = int(extra.sum())
    if total == 0:
        return None
    if total > budget:  # very steep and very many: fewer points per wall
        extra = (extra * (budget / total)).astype(np.int64)
        total = int(extra.sum())
        if total == 0:
            return None
    pair = np.repeat(np.arange(extra.size), extra)
    start = np.repeat(np.cumsum(extra) - extra, extra)
    t = ((np.arange(total) - start + 1) / (extra[pair] + 1)).astype(np.float32)

    def between(values: np.ndarray) -> np.ndarray:
        a = values[first].reshape((-1,) + values.shape[2:])[pair]
        b = values[second].reshape((-1,) + values.shape[2:])[pair]
        weight = t if a.ndim == 1 else t[:, None]
        return a + (b - a) * weight

    return between(px), between(py), between(depth), between(colours)


def _close_gaps(picture: np.ndarray, drawn: np.ndarray, widest: int = 2) -> None:
    """Fill the last tiny gaps (rounding): a pixel not drawn, with drawn pixels at most ``widest``
    pixels away on both sides (vertically, else horizontally), takes the colour of the one above
    (left)."""
    for axis in (0, 1):
        size = drawn.shape[axis]
        index = np.arange(size).reshape((-1, 1) if axis == 0 else (1, -1))
        before = np.maximum.accumulate(np.where(drawn, index, -size - widest), axis=axis)
        after = np.flip(np.minimum.accumulate(np.flip(np.where(drawn, index, 2 * size + widest), axis=axis),
                                              axis=axis), axis=axis)
        gap = ~drawn & (index - before <= widest) & (after - index <= widest)
        if not gap.any():
            continue
        rows, cols = np.nonzero(gap)
        source = before[rows, cols]
        picture[rows, cols] = picture[source, cols] if axis == 0 else picture[rows, source]
        drawn |= gap


# ------------------------------------------------------------------- annotations
def _font(height: int, settings: Surface3DSettings) -> QtGui.QFont:
    font = QtGui.QFont()
    font.setPixelSize(max(9, round(height / 40 * settings.text_size / 100.0)))
    return font


def _text_at(painter: QtGui.QPainter, centre: QtCore.QPointF, text: str) -> None:
    """``text`` centred on ``centre``."""
    box = painter.fontMetrics().boundingRect(text)
    painter.drawText(QtCore.QRectF(centre.x() - box.width() / 2 - 3, centre.y() - box.height() / 2,
                                   box.width() + 6, box.height()), QtCore.Qt.AlignmentFlag.AlignCenter, text)


def paint_overlays(painter: QtGui.QPainter, width: int, height: int, model: SurfaceModel | None,
                   settings: Surface3DSettings, units: tuple[str, str], scale_bar: tuple | None = None,
                   colour_bar: tuple | None = None) -> None:
    """The annotations of a 3D picture of ``width`` × ``height`` pixels: the image's scale bar (``scale_bar`` =
    (ScaleBarSettings, width of the image along X, unit of X)), the axes (with ticks and round values, or three lines
    with the sizes), the amplitude information and the colour scale (``colour_bar`` = (table of colours, low, high,
    unit); None: not drawn).  ``units`` = (X-Y unit, Z unit)."""
    if model is None:
        return
    camera = Camera(model_scene(model, settings), settings, width, height)
    painter.save()
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
    bar = scale_bar[0] if scale_bar is not None else None
    if bar is not None and bar.show and scale_bar[1] > 0:
        _paint_scale_bar(painter, camera, model, *scale_bar)
    painter.setFont(_font(height, settings))
    xy_unit, z_unit = units
    sizes = model.sizes()
    unit = xy_unit if model.x_size > 0 and model.y_size > 0 else "px"
    z_range = model.high - model.low
    if settings.draw_axes:
        painter.setPen(QtGui.QPen(QtGui.QColor(*settings.axes), max(1.0, height / 500)))
        if settings.axes_ticks:
            _paint_ticked_axes(painter, camera, sizes, unit, z_range, z_unit)
        else:
            _paint_axes(painter, camera, sizes, unit, z_range, z_unit)
    if settings.draw_amplitude:
        painter.setPen(QtGui.QColor(*settings.amplitude))
        text = (f"X: {format_quantity(sizes[0], unit, 3)}   Y: {format_quantity(sizes[1], unit, 3)}   "
                f"Z: {format_quantity(z_range, z_unit, 3)}")
        painter.drawText(QtCore.QRectF(8, 4, width - 16, height - 8),
                         QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignBottom, text)
    if settings.draw_colour_bar and colour_bar is not None:
        _paint_colour_bar(painter, width, height, settings, *colour_bar)
    painter.restore()


def draw_overlays(image: QtGui.QImage, model: SurfaceModel | None, settings: Surface3DSettings,
                  units: tuple[str, str], scale_bar: tuple | None = None, colour_bar: tuple | None = None) -> None:
    """:func:`paint_overlays` on a picture."""
    painter = QtGui.QPainter(image)
    paint_overlays(painter, image.width(), image.height(), model, settings, units, scale_bar, colour_bar)
    painter.end()


def _point(camera: Camera, x: float, y: float, z: float) -> tuple[QtCore.QPointF, float]:
    px, py, depth = camera.to_pixels(np.array([x]), np.array([y]), np.array([z]))
    return QtCore.QPointF(float(px[0]), float(py[0])), float(depth[0])


def _paint_axes(painter: QtGui.QPainter, camera: Camera, sizes, unit: str, z_range: float, z_unit: str) -> None:
    """Three lines from a corner of the base along X, Y and Z, each with its whole size."""
    scene = camera.scene
    x0, y0 = -scene.width / 2, -scene.length / 2
    origin = _point(camera, x0, y0, scene.base)[0]
    for (x, y, z), text in (((-x0, y0, scene.base), f"X {format_quantity(sizes[0], unit, 3)}"),
                            ((x0, -y0, scene.base), f"Y {format_quantity(sizes[1], unit, 3)}"),
                            ((x0, y0, scene.top), f"Z {format_quantity(z_range, z_unit, 3)}")):
        end = _point(camera, x, y, z)[0]
        painter.drawLine(origin, end)
        box = painter.fontMetrics().boundingRect(text)
        tx = min(max(end.x() + 4, 2), camera.width - box.width() - 2)  # the label inside the picture
        ty = min(max(end.y() - 4, box.height()), camera.height - 2)
        painter.drawText(QtCore.QPointF(tx, ty), text)


def _paint_ticked_axes(painter: QtGui.QPainter, camera: Camera, sizes, unit: str, z_range: float,
                       z_unit: str) -> None:
    """X and Y along the edges of the base nearer the eye, Z up a back corner on the left; each with ticks and round
    values (Y from the image's bottom edge, Z from its lowest point)."""
    scene = camera.scene
    w2, l2, zb = scene.width / 2, scene.length / 2, scene.base
    y_front = max((-l2, l2), key=lambda y: _point(camera, 0.0, y, zb)[1])
    x_front = max((-w2, w2), key=lambda x: _point(camera, x, 0.0, zb)[1])
    corners = [(x, y) for x in (-w2, w2) for y in (-l2, l2) if (x, y) != (x_front, y_front)]
    zx, zy = min(corners, key=lambda c: _point(camera, c[0], c[1], zb)[0].x())
    out = 0.05
    _ticked_axis(painter, camera, (-w2, y_front, zb), (w2, y_front, zb), sizes[0], unit, "X",
                 (0.0, math.copysign(out, y_front), 0.0))
    _ticked_axis(painter, camera, (x_front, -l2, zb), (x_front, l2, zb), sizes[1], unit, "Y",
                 (math.copysign(out, x_front), 0.0, 0.0))
    bottom = scene.floor + scene.lift
    painter.drawLine(_point(camera, zx, zy, zb)[0], _point(camera, zx, zy, bottom)[0])
    _ticked_axis(painter, camera, (zx, zy, bottom), (zx, zy, scene.top), z_range, z_unit, "Z",
                 (math.copysign(out, zx), math.copysign(out, zy), 0.0))


def _ticked_axis(painter: QtGui.QPainter, camera: Camera, start, end, span: float, unit: str, title: str,
                 outward) -> None:
    """An axis from ``start`` to ``end`` (world points) for the values 0 … ``span``: ticks pointing ``outward`` (a
    world direction, away from the surface), round values beyond them, the title and unit beyond the values; only
    the line when the axis is seen nearly end-on."""
    from .gate_window import nice_ticks  # (here: that module imports this one)

    a, _ = _point(camera, *start)
    b, _ = _point(camera, *end)
    painter.drawLine(a, b)
    length = math.hypot(b.x() - a.x(), b.y() - a.y())
    size = painter.font().pixelSize()
    if length < 2.5 * size or not span > 0:
        return
    tip, _ = _point(camera, *(np.asarray(start) + np.asarray(outward)))
    direction = QtCore.QPointF(tip.x() - a.x(), tip.y() - a.y())
    norm = math.hypot(direction.x(), direction.y())
    if norm < 1e-6:  # (straight towards the eye: across the axis on the screen)
        direction, norm = QtCore.QPointF(-(b.y() - a.y()), b.x() - a.x()), length
    direction = direction / norm
    metrics = painter.fontMetrics()

    def half_extent(text: str) -> float:  # (half the text's size along the direction)
        return 0.5 * (abs(direction.x()) * metrics.horizontalAdvance(text) + abs(direction.y()) * metrics.height())

    factor, prefixed = prefixed_unit(abs(span), unit)
    farthest = 0.0
    for value in nice_ticks(0.0, span, 5):
        p = a + (b - a) * (value / span)
        painter.drawLine(p, p + direction * (size * 0.45))
        text = f"{value / factor:.4g}"
        reach = size * 0.7 + half_extent(text)
        farthest = max(farthest, reach + half_extent(text))
        _text_at(painter, p + direction * reach, text)
    title = f"{title} ({prefixed})" if prefixed else title
    _text_at(painter, (a + b) / 2 + direction * (farthest + size * 0.4 + half_extent(title)), title)


def _paint_colour_bar(painter: QtGui.QPainter, width: int, height: int, settings: Surface3DSettings,
                      table: np.ndarray, low: float, high: float, unit: str) -> None:
    """The colour scale on the right: the palette from ``low`` (bottom) to ``high`` (top), round values beside it,
    the unit above."""
    from .gate_window import nice_ticks

    if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
        return
    size = painter.font().pixelSize()
    factor, prefixed = prefixed_unit(max(abs(low), abs(high)), unit)
    ticks = [value for value in nice_ticks(low, high, 5) if low <= value <= high]
    labels = [f"{value / factor:.4g}" for value in ticks]
    label_width = max((painter.fontMetrics().horizontalAdvance(text) for text in labels), default=0)
    bar_height, bar_width = height * 0.45, max(8.0, width * 0.022)
    left = width - bar_width - label_width - size * 1.4
    top = (height - bar_height) / 2
    colours = np.ascontiguousarray(np.asarray(table, dtype=np.uint8)[::-1, :3].reshape(-1, 1, 3))
    strip = to_qimage(colours)
    painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(QtCore.QRectF(left, top, bar_width, bar_height), strip)
    painter.setPen(QtGui.QPen(QtGui.QColor(*settings.axes), 1.0))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawRect(QtCore.QRectF(left, top, bar_width, bar_height))
    for value, text in zip(ticks, labels):
        y = top + bar_height * (1.0 - (value - low) / (high - low))
        painter.drawLine(QtCore.QPointF(left + bar_width, y), QtCore.QPointF(left + bar_width + size * 0.35, y))
        painter.drawText(QtCore.QPointF(left + bar_width + size * 0.5, y + painter.fontMetrics().ascent() / 2.5), text)
    if prefixed:
        _text_at(painter, QtCore.QPointF(left + bar_width / 2, top - size), prefixed)


def _paint_scale_bar(painter: QtGui.QPainter, camera: Camera, model: SurfaceModel, bar, width: float,
                     unit: str) -> None:
    """The image's scale bar in 3D: where it is on the top view (from the left and bottom edges), on the plane
    of the lowest point of the surface, along X; its ends projected as the surface (it turns and tilts with it)."""
    scene = camera.scene
    length = bar.bar_length(width)
    fraction = min(length / width, 1.0) if length > 0 else 0.0
    plane = scene.floor + scene.lift
    x0 = -scene.width / 2 + bar.x * scene.width
    y0 = -scene.length / 2 + bar.y * scene.length  # (row 0, the top of the image, is +y)
    px, py, _ = camera.to_pixels(np.array([x0, x0 + fraction * scene.width]), np.array([y0, y0]),
                                 np.array([plane, plane]))
    paint_scale_bar_along(painter, QtCore.QPointF(float(px[0]), float(py[0])), QtCore.QPointF(float(px[1]), float(py[1])),
                          length, unit, QtGui.QColor(*bar.drawn_colour()), max(10.0, camera.height * TEXT), bar)


def to_qimage(pixels: np.ndarray) -> QtGui.QImage:
    """An RGB (or RGBA, not premultiplied) uint8 array as a picture."""
    pixels = np.ascontiguousarray(pixels)
    height, width, channels = pixels.shape
    data = pixels.tobytes()  # kept alive until the QImage is copied
    form = QtGui.QImage.Format.Format_RGBA8888 if channels == 4 else QtGui.QImage.Format.Format_RGB888
    return QtGui.QImage(data, width, height, channels * width, form).copy()


def _gpu():
    """The graphics card's renderer (:mod:`.gl_surface`) when it can draw, else None."""
    from . import gl_surface

    return gl_surface if gl_surface.available() else None


def renderer_description(backend: str = "") -> str:
    """Which renderer draws the 3D view here (shown in the settings window): ``backend`` that of a view ("gpu",
    "cpu"; "": the one a new view would use)."""
    gpu = _gpu()
    if gpu is not None and backend != "cpu":
        return f"Drawn on the graphics card ({gpu.renderer_name()})"
    return "Drawn by the processor (no OpenGL 3.3 graphics here): slower, Preview quality sets its detail"


def render_picture(z: np.ndarray | None, x_size: float, y_size: float, texture: np.ndarray | None,
                   settings: Surface3DSettings, width: int, height: int, units: tuple[str, str] = ("", ""),
                   scale_bar: tuple | None = None, colour_bar: tuple | None = None, transparent: bool = False,
                   samples: int = QUALITY_SAMPLES[0] * 4, model: SurfaceModel | None = None) -> QtGui.QImage:
    """The 3D picture with its annotations (:func:`paint_overlays`), ``width`` × ``height`` pixels, on the graphics
    card when it can (else the software renderer, ``samples`` points); ``transparent``: no background (PNG, TIFF)."""
    if model is None:
        model = surface_model(z, x_size, y_size, texture, settings) if z is not None else None
    image = None
    gpu = _gpu()
    if gpu is not None and model is not None:
        image = gpu.render_image(model, settings, width, height, transparent)
    if image is None:
        image = to_qimage(render_model(model, settings, width, height, samples, alpha=transparent))
    draw_overlays(image, model, settings, units, scale_bar, colour_bar)
    return image


# ------------------------------------------------------------------- 3D printing
def write_stl(path: str | Path, z: np.ndarray, x_size: float, y_size: float, settings: Surface3DSettings,
              width_mm: float = 100.0, max_points: int = 300) -> int:
    """The image as a closed solid for 3D printing (binary STL, millimetres): the surface (heights as
    in the 3D view: Z scale, height range, smoothing), its four walls and a flat bottom; ``width_mm`` for its largest
    side.  Returns the number of triangles."""
    z = np.asarray(z, dtype=float)
    step = max(1, math.ceil(max(z.shape) / max_points))
    z = z[::step, ::step]
    values = relief.prepare_heights(z, settings.height_range, settings.smoothing / step).values
    rows, cols = z.shape
    scene = _scene(z.shape, x_size, y_size, dataclasses.replace(settings, xy_scale=1.0, offset_z=0.0))
    scale = width_mm  # world width 1 -> width_mm
    heights = (scene.z(values) - scene.base) * scale
    xs = np.linspace(0.0, scene.width * scale, cols)
    ys = np.linspace(scene.length * scale, 0.0, rows)
    top = np.stack([np.broadcast_to(xs[None, :], z.shape), np.broadcast_to(ys[:, None], z.shape), heights], axis=-1)
    bottom = top.copy()
    bottom[..., 2] = 0.0
    triangles = []

    def grid_triangles(a: np.ndarray, flip: bool) -> None:
        p00, p01, p10, p11 = a[:-1, :-1], a[:-1, 1:], a[1:, :-1], a[1:, 1:]
        first, second = (np.stack([p00, p10, p01], -2), np.stack([p01, p10, p11], -2))
        if flip:
            first, second = first[..., ::-1, :], second[..., ::-1, :]
        triangles.append(first.reshape(-1, 3, 3))
        triangles.append(second.reshape(-1, 3, 3))

    grid_triangles(top, flip=False)
    grid_triangles(bottom, flip=True)
    for edge_top, edge_bottom, flip in ((top[0], bottom[0], True), (top[-1], bottom[-1], False),
                                        (top[:, 0], bottom[:, 0], False), (top[:, -1], bottom[:, -1], True)):
        grid_triangles(np.stack([edge_top, edge_bottom]), flip)
    mesh = np.concatenate(triangles).astype(np.float32)
    normals = np.cross(mesh[:, 1] - mesh[:, 0], mesh[:, 2] - mesh[:, 0])
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.where(lengths > 0, normals / np.where(lengths > 0, lengths, 1.0), 0.0).astype(np.float32)
    records = np.zeros(len(mesh), dtype=[("normal", "<f4", 3), ("vertices", "<f4", (3, 3)), ("attribute", "<u2")])
    records["normal"], records["vertices"] = normals, mesh
    with open(path, "wb") as file:
        file.write(f"{APP_NAME} - surface for 3D printing".encode("ascii", "replace").ljust(80, b" ")[:80])
        file.write(struct.pack("<I", len(mesh)))
        file.write(records.tobytes())
    return len(mesh)


# ------------------------------------------------------------------- 3D view
class _SoftwareCanvas(QtWidgets.QWidget):
    """The view's picture drawn by the software renderer: a quick one (half the pixels, fewer points) while dragging,
    the full one on release."""

    def __init__(self, view: "Surface3DView"):
        super().__init__(view)
        self.view = view
        self.image = QtGui.QImage()
        self.full = False
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def redraw(self, quick: bool = False) -> None:
        view = self.view
        width, height = max(self.width(), 8), max(self.height(), 8)
        if quick:
            pixels = render_model(view.model, view.settings, max(width // 2, 8), max(height // 2, 8),
                                  QUALITY_SAMPLES[3])
            self.image = to_qimage(pixels).scaled(width, height, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                                  QtCore.Qt.TransformationMode.FastTransformation)
        else:
            self.image = to_qimage(render_model(view.model, view.settings, width, height, view.samples))
        self.full = not quick
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor(*self.view.settings.background))
        if not self.image.isNull():
            painter.drawImage(self.rect(), self.image)
        self.view.annotate(painter, self.width(), self.height())
        painter.end()


class Surface3DView(QtWidgets.QWidget):
    """The image in 3D inside its window.  Mouse: drag with the left button to rotate (sideways)
    and tilt (up and down), wheel to zoom, drag with the right button to move the picture.

    Drawn on the graphics card when it can (:class:`.gl_surface.GLCanvas`: at the screen's pace), else by the
    software renderer (a quick picture while dragging, the full one on release); the canvas is made when the view is
    first shown.  Each canvas draws the annotations itself (:meth:`annotate`): no widget may lie over the graphics
    card's canvas — on the screen Qt lays such a widget over its picture with its background, hiding it."""

    settings_changed = QtCore.Signal()  # by the mouse
    renderer_changed = QtCore.Signal()  # the canvas made, or the software renderer taking over
    transparent_pictures = True         # (File ▸ Save As: picture_at(..., transparent=True) without the background)

    def __init__(self, source, settings: Surface3DSettings, parent=None):
        """``source()`` -> (z, x_size, y_size, texture rows × cols × 3, (xy unit, z unit))."""
        super().__init__(parent)
        self.source = source
        self.settings = settings
        self.scale_bar = None   # () -> (ScaleBarSettings, width along X, unit of X): the image's scale bar
        self.colour_bar = None  # () -> (table of colours, low, high, unit) or None: the colour scale
        self.samples = QUALITY_SAMPLES[0]  # software renderer: points drawn (the settings window: its preview quality)
        self.model: SurfaceModel | None = None
        self.units: tuple[str, str] = ("", "")
        self._data: tuple | None = None  # (z, x_size, y_size, texture) read from the source
        self._data_stale = True
        self._model_key = None
        self._canvas = None
        self._making_canvas = False
        self._drag: tuple | None = None
        self._timer = QtCore.QTimer(self, singleShot=True, interval=40)
        self._timer.timeout.connect(self._redraw_full)
        self.setMinimumSize(120, 120)
        self.setToolTip("Left drag: rotate and tilt   ·   wheel: zoom   ·   right drag: move\n"
                        "(Image tool bar ▸ 3D settings for every option)")

    # -- canvas ------------------------------------------------------------------
    def backend(self) -> str:
        """"gpu" (graphics card), "cpu" (software renderer), or "" (not shown yet)."""
        if self._canvas is None:
            return ""
        return "cpu" if isinstance(self._canvas, _SoftwareCanvas) else "gpu"

    def make_canvas(self) -> None:
        """The canvas made now — before the window is shown (the settings window): the window then composed with
        OpenGL from the start (no white flash, see :func:`.gl_surface.prepare_window`)."""
        self._make_canvas()

    def _make_canvas(self) -> None:
        """The canvas, once.  (Making an OpenGL widget in a window already shown makes Qt create the window's native
        window again — hide and show events meanwhile, this view's showEvent among them: without the guard a second
        canvas was made then, the picture drawn in one and the other, empty, on the screen.)"""
        if self._canvas is not None or self._making_canvas:
            return
        self._making_canvas = True
        try:
            gpu = _gpu()
            canvas = gpu.GLCanvas(self) if gpu is not None else _SoftwareCanvas(self)
        finally:
            self._making_canvas = False
        self._canvas = canvas
        self._place()
        self._canvas.show()
        self.renderer_changed.emit()

    def use_software(self) -> None:
        """The graphics card could not draw (e.g. its shaders failed): the software renderer from now on."""
        if isinstance(self._canvas, _SoftwareCanvas):
            return
        if self._canvas is not None:
            self._canvas.hide()
            self._canvas.deleteLater()
        self._canvas = _SoftwareCanvas(self)
        self._place()
        self._canvas.show()
        self._redraw_full()
        self.renderer_changed.emit()

    def _place(self) -> None:
        if self._canvas is not None:
            self._canvas.setGeometry(self.rect())

    def annotate(self, painter: QtGui.QPainter, width: int, height: int) -> None:
        """The annotations (scale bar, axes, amplitude, colour bar) drawn by a canvas over its picture."""
        if self.model is not None:
            paint_overlays(painter, width, height, self.model, self.settings, self.units, self.scale_bar_info(),
                           self.colour_bar_info())

    # -- settings and data ---------------------------------------------------------
    def set_settings(self, settings: Surface3DSettings) -> None:
        self.settings = settings
        self._timer.start()

    def refresh(self) -> None:
        """Draw again soon (after the data, colours or settings changed)."""
        self._data_stale = True
        if self.isVisible():
            self._timer.start()

    def update_model(self) -> None:
        """The data read from the source again if they changed, the model made again if they or its settings did."""
        if self._data_stale or self._data is None:
            z, x_size, y_size, texture, units = self.source()
            self._data, self.units = (z, x_size, y_size, texture), units
            self._data_stale, self._model_key = False, None
        key = model_key(self.settings)
        if key != self._model_key or self.model is None:
            self.model = surface_model(*self._data, self.settings)
            self._model_key = key
        elif self.settings.display != "plain_shaded" and self.model.colours is None and self._data[3] is not None:
            self.model = surface_model(*self._data, self.settings)  # (back to the colours from the grey display)

    def _redraw_full(self) -> None:
        if not self.isVisible():  # (drawn when shown: showEvent)
            return
        self.update_model()
        if self._canvas is not None:
            self._canvas.redraw(quick=False)

    def _redraw_quick(self) -> None:
        if self._canvas is not None:
            self._canvas.redraw(quick=True)

    def scale_bar_info(self) -> tuple | None:
        return self.scale_bar() if self.scale_bar is not None else None

    def colour_bar_info(self) -> tuple | None:
        return self.colour_bar() if self.colour_bar is not None else None

    # -- pictures (Edit ▸ Copy, File ▸ Save As) ---------------------------------------
    def render(self, quick: bool = False) -> QtGui.QImage:
        """Draw the view now; the picture as shown."""
        self.update_model()
        if self._canvas is not None:
            self._canvas.redraw(quick=quick)
        return self.picture()

    def picture(self) -> QtGui.QImage:
        """The 3D picture as shown (for Edit ▸ Copy)."""
        self.update_model()
        width, height = self.width(), self.height()
        canvas = self._canvas
        if isinstance(canvas, _SoftwareCanvas) and canvas.full and canvas.image.size() == self.size():
            image = canvas.image.copy()
            draw_overlays(image, self.model, self.settings, self.units, self.scale_bar_info(), self.colour_bar_info())
            return image
        return render_picture(None, 0, 0, None, self.settings, width, height, self.units, self.scale_bar_info(),
                              self.colour_bar_info(), samples=self.samples, model=self.model)

    def picture_at(self, width: int, height: int, transparent: bool = False) -> QtGui.QImage:
        """The 3D picture drawn at another size (File ▸ Save As: more pixels for printing); ``transparent``: without
        its background (PNG, TIFF)."""
        self.update_model()
        return render_picture(None, 0, 0, None, self.settings, width, height, self.units, self.scale_bar_info(),
                              self.colour_bar_info(), transparent=transparent, samples=QUALITY_SAMPLES[0] * 4,
                              model=self.model)

    # -- events ----------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()
        if self._canvas is not None:
            self._timer.start()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._make_canvas()
        self._timer.start()

    def paintEvent(self, _event) -> None:  # noqa: N802 (before the canvas is made)
        if self._canvas is None:
            painter = QtGui.QPainter(self)
            painter.fillRect(self.rect(), QtGui.QColor(*self.settings.background))
            painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        s = self.settings
        self._drag = (event.button(), event.position(), s.rotation, s.tilt, s.offset_x, s.offset_y)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is None:
            return
        button, start, rotation, tilt, offset_x, offset_y = self._drag
        delta = event.position() - start
        if button == QtCore.Qt.MouseButton.LeftButton:
            self.settings.rotation = (rotation - delta.x() * 0.5) % 360.0
            self.settings.tilt = min(max(tilt - delta.y() * 0.4, 0.0), 90.0)
        elif button == QtCore.Qt.MouseButton.RightButton:
            self.settings.offset_x = offset_x + delta.x() / max(self.width(), 1) * 100.0
            self.settings.offset_y = offset_y - delta.y() / max(self.height(), 1) * 100.0
        self._redraw_quick()
        self.settings_changed.emit()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        if self._drag is not None:
            self._drag = None
            self._redraw_full()

    def wheelEvent(self, event) -> None:  # noqa: N802
        factor = 1.1 ** (event.angleDelta().y() / 120.0)
        self.settings.xy_scale = min(max(self.settings.xy_scale * factor, 0.05), 20.0)
        self.settings.z_scale = min(max(self.settings.z_scale * factor, 0.01), 100.0)
        self._redraw_quick()
        self._timer.start()
        self.settings_changed.emit()


# --------------------------------------------------------------------- dialog
class LightDirection(QtWidgets.QWidget):
    """The light seen from above: a sphere with the X (red) and Y (green) axes of the
    image; the blue dot is where the light comes from.  Click or drag on it to move the light."""

    changed = QtCore.Signal(float, float)  # (rotation, tilt) in degrees

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(130, 120)
        self.rotation, self.tilt = 135.0, 45.0
        self.setToolTip("Where the light comes from (click or drag): centre = from straight above")

    def set_light(self, rotation: float, tilt: float) -> None:
        self.rotation, self.tilt = rotation, tilt
        self.update()

    def _geometry(self) -> tuple[QtCore.QPointF, float]:
        return QtCore.QPointF(self.width() / 2, self.height() / 2 + 6), min(self.width(), self.height()) * 0.24

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QtGui.QColor("black"))
        centre, radius = self._geometry()
        shade = QtGui.QRadialGradient(centre - QtCore.QPointF(radius * 0.35, radius * 0.35), radius * 1.4)
        shade.setColorAt(0.0, QtGui.QColor(235, 235, 235))
        shade.setColorAt(1.0, QtGui.QColor(70, 70, 70))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(shade)
        painter.drawEllipse(centre, radius, radius)
        for colour, end, label in ((QtGui.QColor(230, 30, 30), centre + QtCore.QPointF(radius * 1.9, 0), "X"),
                                   (QtGui.QColor(40, 200, 40), centre - QtCore.QPointF(0, radius * 1.9), "Y")):
            painter.setPen(QtGui.QPen(colour, 4))
            painter.drawLine(centre + (end - centre) * 0.55, end)
            painter.setPen(QtGui.QColor(255, 230, 40))
            painter.drawText(end + QtCore.QPointF(4, -2), label)
        phi, theta = math.radians(self.rotation), math.radians(self.tilt)
        dot = centre + QtCore.QPointF(math.sin(theta) * math.cos(phi), -math.sin(theta) * math.sin(phi)) * radius
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(30, 60, 230))
        painter.drawEllipse(dot, radius * 0.32, radius * 0.32)

    def _move(self, position: QtCore.QPointF) -> None:
        centre, radius = self._geometry()
        dx, dy = (position.x() - centre.x()) / radius, -(position.y() - centre.y()) / radius
        r = min(math.hypot(dx, dy), 1.0)
        self.rotation = math.degrees(math.atan2(dy, dx)) % 360.0 if r > 0 else self.rotation
        self.tilt = math.degrees(math.asin(r))
        self.update()
        self.changed.emit(round(self.rotation, 1), round(self.tilt, 1))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._move(event.position())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & QtCore.Qt.MouseButton.LeftButton:
            self._move(event.position())


def _spin(minimum: float, maximum: float, decimals: int, step: float, tip: str = "",
          suffix: str = "") -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setSingleStep(step)
    spin.setKeyboardTracking(False)
    spin.setToolTip(tip)
    spin.setSuffix(suffix)
    return spin


def _int_spin(minimum: int, maximum: int, tip: str = "", suffix: str = "") -> QtWidgets.QSpinBox:
    spin = QtWidgets.QSpinBox()
    spin.setRange(minimum, maximum)
    spin.setKeyboardTracking(False)
    spin.setToolTip(tip)
    spin.setSuffix(suffix)
    return spin


def _combo(choices: dict, tip: str = "") -> QtWidgets.QComboBox:
    combo = QtWidgets.QComboBox()
    for key, label in choices.items():
        combo.addItem(label, key)
    combo.setToolTip(tip)
    return combo


def _row(*widgets) -> QtWidgets.QHBoxLayout:
    row = QtWidgets.QHBoxLayout()
    for widget in widgets:
        if isinstance(widget, str):
            widget = QtWidgets.QLabel(widget)
        row.addWidget(widget)
    row.addStretch(1)
    return row


class Surface3DDialog(QtWidgets.QDialog):
    """3D Settings and Preview (user's wish: more than the classic 3D window of SPM programs): a live preview, turned,
    zoomed and moved with the mouse, beside the settings in tabs — the camera (Camera), the heights, colours and lines
    on the surface (Surface), the light, shadows and ambient occlusion (Lighting), the background, base and
    annotations (Scene), and the pictures, turntable animation and 3D printing (Output); ready-made looks at the
    top."""

    applied = QtCore.Signal()  # Apply: these settings in the image window now

    def __init__(self, source, settings: Surface3DSettings, images: list[tuple[str, np.ndarray]] | None = None,
                 texture_name: str = "", parent=None, store: QtCore.QSettings | None = None, scale_bar=None,
                 colour_scale=None):
        """``source()`` as for :class:`Surface3DView`; ``images``: (name, texture) of the other open images
        (Texture ▸ Image...); ``scale_bar()``, ``colour_scale()``: the image's scale bar and colour scale (the
        preview shows them as the view does)."""
        super().__init__(parent)
        self.setWindowTitle("3D Settings and Preview")
        self.setSizeGripEnabled(True)
        self.source = source
        self.images = images or []
        self.store = store
        self.colour_scale = colour_scale
        self.texture: np.ndarray | None = None  # chosen with Image... / Bitmap... (None: the image's own colours)
        self.texture_name = texture_name
        self._loading = False
        self._last_z, self._last_xy = settings.z_scale, settings.xy_scale
        self._range_cache: tuple | None = None
        self._timer = QtCore.QTimer(self, singleShot=True, interval=40)
        self._timer.timeout.connect(self.update_preview)

        self.preview = Surface3DView(self._preview_source, settings.copy())
        self.preview.scale_bar = scale_bar
        self.preview.colour_bar = lambda: None if self.texture is not None or self.colour_scale is None \
            else self.colour_scale()
        self.preview.setMinimumSize(460, 380)
        self.preview.settings_changed.connect(self._preview_moved)
        self.preview.renderer_changed.connect(self._changed)
        self.lbl_renderer = QtWidgets.QLabel(renderer_description())
        self.lbl_renderer.setWordWrap(True)
        self.lbl_exaggeration_title = QtWidgets.QLabel("Vertical exaggeration:")
        self.lbl_exaggeration = QtWidgets.QLabel()
        for label in (self.lbl_exaggeration_title, self.lbl_exaggeration):
            label.setToolTip("How much higher the relief is drawn than it is (Z against X-Y, when both are lengths): "
                             "for a figure caption")
        hint = QtWidgets.QLabel("Drag: rotate and tilt · wheel: zoom · right drag: move")
        hint.setEnabled(False)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.preview, 1)
        left.addWidget(hint)
        left.addLayout(_row(self.lbl_exaggeration_title, self.lbl_exaggeration))
        left.addWidget(self.lbl_renderer)

        self.combo_look = QtWidgets.QComboBox()
        self.combo_look.addItem("Choose a look…", None)
        for name in LOOKS:
            self.combo_look.addItem(name, name)
        self.combo_look.setToolTip("Ready-made light and background (the camera, colours and annotations are kept)")
        self.tabs = QtWidgets.QTabWidget()
        # (tab names other windows do not use: "Light" is the light theme's, "View" the menu's in the translations)
        self.tabs.addTab(self._view_tab(), "Camera")
        self.tabs.addTab(self._surface_tab(), "Surface")
        self.tabs.addTab(self._light_tab(), "Lighting")
        self.tabs.addTab(self._scene_tab(), "Scene")
        self.tabs.addTab(self._output_tab(), "Output")
        right = QtWidgets.QVBoxLayout()
        right.addLayout(_row("Look:", self.combo_look))
        right.addWidget(self.tabs, 1)

        columns = QtWidgets.QHBoxLayout()
        columns.addLayout(left, 1)
        columns.addLayout(right)
        self.btn_ok = QtWidgets.QPushButton("OK")
        self.btn_ok.setDefault(True)
        self.btn_ok.setToolTip("Show the image in 3D with these settings")
        self.btn_cancel = QtWidgets.QPushButton("Cancel")
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_apply.setToolTip("Show these settings in the image window now (the window stays open)")
        self.btn_set_default = QtWidgets.QPushButton("Set as default")
        self.btn_set_default.setToolTip("Use these settings for the images opened from now on")
        self.btn_restore = QtWidgets.QPushButton("Restore")
        self.btn_restore.setToolTip("Back to the program's settings")
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        for button in (self.btn_ok, self.btn_cancel, self.btn_apply, self.btn_set_default, self.btn_restore):
            buttons.addWidget(button)
        buttons.addStretch(1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(columns, 1)
        layout.addLayout(buttons)

        self._connect()
        self.set_settings(settings)
        self._show_texture()
        self.preview.make_canvas()  # (before the window is shown: composed with OpenGL from the start, no flash)

    # -- the tabs --------------------------------------------------------------
    @staticmethod
    def _slider(maximum: int) -> QtWidgets.QSlider:
        slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        slider.setRange(0, maximum)
        return slider

    @staticmethod
    def _page(*boxes) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        for box in boxes:
            layout.addWidget(box)
        layout.addStretch(1)
        return page

    def _view_tab(self) -> QtWidgets.QWidget:
        camera_box = QtWidgets.QGroupBox("Viewpoint")
        camera = QtWidgets.QGridLayout(camera_box)
        self.combo_projection = _combo(PROJECTIONS, "Orthogonal: sizes kept (no vanishing point); perspective: as "
                                                    "seen by an eye")
        self.spin_fov = _spin(5, 60, 1, 1, "Perspective: field of view — small: a far eye (nearly orthogonal), "
                                           "large: a near eye (strong perspective)", " °")
        self.spin_rotation = _spin(0, 360, 1, 5, "Rotation about the vertical axis (degrees)")
        self.spin_tilt = _spin(0, 90, 1, 5, "0: seen from above, 90: from the side (degrees)")
        self.slider_rotation, self.slider_tilt = self._slider(360), self._slider(90)
        camera.addWidget(QtWidgets.QLabel("Projection:"), 0, 0)
        camera.addWidget(self.combo_projection, 0, 1)
        camera.addWidget(QtWidgets.QLabel("Field of view:"), 0, 2)
        camera.addWidget(self.spin_fov, 0, 3)
        camera.addWidget(QtWidgets.QLabel("Rotation:"), 1, 0)
        camera.addWidget(self.spin_rotation, 1, 1)
        camera.addWidget(QtWidgets.QLabel("Tilt:"), 1, 2)
        camera.addWidget(self.spin_tilt, 1, 3)
        camera.addWidget(self.slider_rotation, 2, 0, 1, 2)
        camera.addWidget(self.slider_tilt, 2, 2, 1, 2)
        views = QtWidgets.QHBoxLayout()
        self.view_buttons = {}
        for name, (rotation, tilt) in VIEWS.items():
            button = QtWidgets.QPushButton(name)
            button.setToolTip(f"Rotation {rotation:g}°, tilt {tilt:g}°")
            button.clicked.connect(lambda _=False, n=name: self.set_view(n))
            self.view_buttons[name] = button
            views.addWidget(button)
        camera.addLayout(views, 3, 0, 1, 4)

        scales_box = QtWidgets.QGroupBox("Scales")
        scales = QtWidgets.QGridLayout(scales_box)
        self.spin_z_scale = _spin(0.01, 100, 2, 0.1, "Heights (1: the height range is 30 % of the width)")
        self.spin_xy_scale = _spin(0.05, 20, 2, 0.1, "Width and length (1: the picture is filled)")
        self.chk_keep = QtWidgets.QCheckBox("Keep proportions between scales")
        self.chk_keep.setToolTip("Changing one scale changes the other in proportion (a zoom)")
        scales.addWidget(QtWidgets.QLabel("Z scale:"), 0, 0)
        scales.addWidget(self.spin_z_scale, 0, 1)
        scales.addWidget(QtWidgets.QLabel("X-Y scale:"), 0, 2)
        scales.addWidget(self.spin_xy_scale, 0, 3)
        scales.addWidget(self.chk_keep, 1, 0, 1, 4)

        offsets_box = QtWidgets.QGroupBox("Position in the picture")
        offsets = QtWidgets.QGridLayout(offsets_box)
        self.spin_offset_x = _spin(-100, 100, 1, 2, "Moves the picture sideways (% of its width)")
        self.spin_offset_y = _spin(-100, 100, 1, 2, "Moves the picture up or down (% of its height)")
        self.btn_centre = QtWidgets.QPushButton("Centre and fit")
        self.btn_centre.setToolTip("Back to the middle of the picture, filling it (the relief's proportions kept)")
        offsets.addWidget(QtWidgets.QLabel("X:"), 0, 0)
        offsets.addWidget(self.spin_offset_x, 0, 1)
        offsets.addWidget(QtWidgets.QLabel("Y:"), 0, 2)
        offsets.addWidget(self.spin_offset_y, 0, 3)
        offsets.addWidget(self.btn_centre, 1, 0, 1, 4)
        return self._page(camera_box, scales_box, offsets_box)

    def _surface_tab(self) -> QtWidgets.QWidget:
        colours_box = QtWidgets.QGroupBox("Colours")
        colours = QtWidgets.QGridLayout(colours_box)
        self.combo_display = _combo(DISPLAY_TYPES, "What colours the surface: the texture, the light, or both")
        self.texture_thumb = QtWidgets.QLabel()
        self.texture_thumb.setFixedSize(56, 56)
        self.texture_thumb.setStyleSheet("border: 1px solid #888;")
        self.btn_texture_image = QtWidgets.QPushButton("Image...")
        self.btn_texture_image.setToolTip("Colour the surface with another open image (e.g. a current map "
                                          "on the topography)")
        self.btn_texture_image.setEnabled(bool(self.images))
        self.btn_texture_bitmap = QtWidgets.QPushButton("Bitmap...")
        self.btn_texture_bitmap.setToolTip("Colour the surface with a picture file (PNG, JPEG, BMP...)")
        self.chk_texture_default = QtWidgets.QCheckBox("The image's own colours")
        self.chk_texture_default.setToolTip("The image in its palette and contrast")
        colours.addWidget(self.combo_display, 0, 0, 1, 3)
        colours.addWidget(self.texture_thumb, 1, 0, 2, 1)
        colours.addWidget(self.btn_texture_image, 1, 1)
        colours.addWidget(self.btn_texture_bitmap, 2, 1)
        colours.addWidget(self.chk_texture_default, 1, 2)

        heights_box = QtWidgets.QGroupBox("Heights drawn (the data are not changed)")
        heights = QtWidgets.QFormLayout(heights_box)
        self.combo_height_range = _combo(HEIGHT_RANGES, "Without outliers: a spike or a tip change does not flatten "
                                                        "the rest of the surface (heights beyond are clipped)")
        self.spin_smoothing = _spin(0, 20, 1, 0.5, "Gaussian smoothing of the heights drawn (σ in pixels of the "
                                                   "image; 0: none) — for noisy images", " px")
        self.combo_interpolation = _combo(INTERPOLATIONS, "Smooth: an image smaller than 512 points drawn on more "
                                                          "points, between its own by cubic splines (no facets)")
        heights.addRow("Range:", self.combo_height_range)
        heights.addRow("Smoothing:", self.spin_smoothing)
        heights.addRow("Mesh:", self.combo_interpolation)

        lines_box = QtWidgets.QGroupBox("Lines on the surface")
        lines = QtWidgets.QGridLayout(lines_box)
        self.spin_contours = _int_spin(0, 200, "Contour lines: this many heights between the lowest and the highest "
                                               "(0: none) — terraces, steps")
        self.btn_contour_colour = ColourButton((255, 255, 255), "Contour lines colour")
        self.spin_grid = _int_spin(0, 200, "Grid lines: this many square cells along the longer side (0: none)")
        self.btn_grid_colour = ColourButton((255, 255, 255), "Grid lines colour")
        self.spin_line_width = _spin(0.5, 8, 1, 0.1, "Width of the lines (pixels of a picture 600 pixels high)",
                                     " px")
        lines.addWidget(QtWidgets.QLabel("Contours:"), 0, 0)
        lines.addWidget(self.spin_contours, 0, 1)
        lines.addWidget(self.btn_contour_colour, 0, 2)
        lines.addWidget(QtWidgets.QLabel("Grid lines:"), 1, 0)  # (not "Grid": the grid spectroscopy's word)
        lines.addWidget(self.spin_grid, 1, 1)
        lines.addWidget(self.btn_grid_colour, 1, 2)
        lines.addWidget(QtWidgets.QLabel("Width:"), 2, 0)
        lines.addWidget(self.spin_line_width, 2, 1)
        return self._page(colours_box, heights_box, lines_box)

    def _light_tab(self) -> QtWidgets.QWidget:
        self.light = LightDirection()
        light_box = QtWidgets.QGroupBox("Light source")
        light = QtWidgets.QGridLayout(light_box)
        self.spin_light_rotation = _spin(0, 360, 1, 5, "Direction of the light around the image (degrees)")
        self.spin_light_tilt = _spin(0, 90, 1, 5, "0: light from straight above, 90: grazing (degrees)")
        self.slider_light_rotation, self.slider_light_tilt = self._slider(360), self._slider(90)
        self.btn_light_colour = ColourButton((255, 255, 255), "Light colour")
        self.btn_light_colour.setToolTip("The colour of the light (white: the surface's own colours)")
        light.addWidget(self.light, 0, 0, 4, 1)
        light.addWidget(QtWidgets.QLabel("Rotation:"), 0, 1)
        light.addWidget(self.spin_light_rotation, 0, 2)
        light.addWidget(self.slider_light_rotation, 1, 1, 1, 2)
        light.addWidget(QtWidgets.QLabel("Tilt:"), 2, 1)
        light.addWidget(self.spin_light_tilt, 2, 2)
        light.addWidget(self.slider_light_tilt, 3, 1, 1, 2)
        light.addLayout(_row("Colour:", self.btn_light_colour), 4, 0, 1, 3)

        intensity_box = QtWidgets.QGroupBox("Intensities")
        intensity = QtWidgets.QGridLayout(intensity_box)
        self.spin_ambient = _spin(0, 5, 2, 0.05, "Light everywhere (also on the faces turned away)")
        self.spin_diffuse = _spin(0, 5, 2, 0.05, "Light from the light source (faces towards it are brighter)")
        self.spin_fill = _spin(0, 5, 2, 0.05, "A weaker light from the other side (no shadows): the slopes turned "
                                              "away are not black")
        self.chk_specular = QtWidgets.QCheckBox("Highlights")
        self.chk_specular.setToolTip("Shiny highlights where the light is reflected towards the eye")
        self.spin_specular = _spin(0, 5, 2, 0.05, "Strength of the highlights")
        self.spin_shininess = _spin(1, 500, 0, 5, "Shininess: small: broad, satin highlights; large: small, glossy "
                                                  "ones")
        intensity.addWidget(QtWidgets.QLabel("Ambient:"), 0, 0)
        intensity.addWidget(self.spin_ambient, 0, 1)
        intensity.addWidget(QtWidgets.QLabel("Diffuse:"), 0, 2)
        intensity.addWidget(self.spin_diffuse, 0, 3)
        intensity.addWidget(QtWidgets.QLabel("Fill light:"), 1, 0)
        intensity.addWidget(self.spin_fill, 1, 1)
        intensity.addWidget(self.chk_specular, 2, 0)
        intensity.addWidget(self.spin_specular, 2, 1)
        intensity.addWidget(QtWidgets.QLabel("Shininess:"), 2, 2)
        intensity.addWidget(self.spin_shininess, 2, 3)

        depth_box = QtWidgets.QGroupBox("Shadows and depth")
        depth = QtWidgets.QGridLayout(depth_box)
        self.chk_shadows = QtWidgets.QCheckBox("Cast shadows")
        self.chk_shadows.setToolTip("The surface stops the light: hills shade what lies behind them")
        self.spin_softness = _spin(0, 30, 1, 0.5, "Size of the light (degrees): soft shadow edges, wider further "
                                                  "from what casts them (0: sharp)", " °")
        self.chk_occlusion = QtWidgets.QCheckBox("Ambient occlusion")
        self.chk_occlusion.setToolTip("Less ambient light where the surface around hides the sky: hollows, the foot "
                                      "of step edges, between atoms")
        self.spin_occlusion = _spin(0, 1, 2, 0.05, "How dark the hidden places become (1: no ambient light where the "
                                                   "sky is wholly hidden)")
        self.spin_occlusion_radius = _spin(0.2, 30, 1, 0.5, "How far around each point the surface is looked at (% "
                                                            "of the larger side): small: fine details, large: big "
                                                            "hollows", " %")
        depth.addWidget(self.chk_shadows, 0, 0)
        depth.addWidget(QtWidgets.QLabel("Softness:"), 0, 1)
        depth.addWidget(self.spin_softness, 0, 2)
        depth.addWidget(self.chk_occlusion, 1, 0)
        depth.addWidget(QtWidgets.QLabel("Strength:"), 1, 1)
        depth.addWidget(self.spin_occlusion, 1, 2)
        depth.addWidget(QtWidgets.QLabel("Radius:"), 2, 1)
        depth.addWidget(self.spin_occlusion_radius, 2, 2)
        return self._page(light_box, intensity_box, depth_box)

    def _scene_tab(self) -> QtWidgets.QWidget:
        background_box = QtWidgets.QGroupBox("Background")
        background = QtWidgets.QGridLayout(background_box)
        self.combo_background = _combo(BACKGROUNDS, "A plain colour, or a gradient from the top colour to the bottom "
                                                    "one")
        self.btn_background = ColourButton((0, 0, 0), "Background colour")
        self.btn_background2 = ColourButton((0, 0, 0), "Background colour (bottom)")
        background.addWidget(self.combo_background, 0, 0, 1, 4)
        background.addWidget(QtWidgets.QLabel("Colour (top):"), 1, 0)
        background.addWidget(self.btn_background, 1, 1)
        background.addWidget(QtWidgets.QLabel("Bottom:"), 1, 2)
        background.addWidget(self.btn_background2, 1, 3)

        base_box = QtWidgets.QGroupBox("Surface base")  # (not "Base": a colour role of the design window)
        base = QtWidgets.QGridLayout(base_box)
        self.chk_base = QtWidgets.QCheckBox("Draw Surface Base")
        self.chk_base.setToolTip("Walls from the edges of the surface down to a base (a solid block)")
        self.btn_base = ColourButton((192, 192, 192), "Base colour")
        self.spin_base_thickness = _spin(0.5, 50, 1, 0.5, "Thickness of the base under the lowest point (% of the "
                                                          "width)", " %")
        self.spin_offset_z = _spin(-100, 100, 1, 2, "Lifts the surface above its base (% of its width)", " %")
        base.addWidget(self.chk_base, 0, 0, 1, 2)
        base.addWidget(self.btn_base, 0, 2)
        base.addWidget(QtWidgets.QLabel("Thickness:"), 1, 0)
        base.addWidget(self.spin_base_thickness, 1, 1)
        base.addWidget(QtWidgets.QLabel("Lift (Z offset):"), 2, 0)
        base.addWidget(self.spin_offset_z, 2, 1)

        notes_box = QtWidgets.QGroupBox("Annotations")
        notes = QtWidgets.QGridLayout(notes_box)
        self.chk_axes = QtWidgets.QCheckBox("Draw Axes")
        self.chk_ticks = QtWidgets.QCheckBox("with ticks and values")
        self.chk_ticks.setToolTip("X and Y along the front edges of the base, Z up a back corner, with round values "
                                  "(else three lines with the whole sizes)")
        self.btn_axes = ColourButton((200, 200, 200), "Axes colour")
        self.chk_amplitude = QtWidgets.QCheckBox("Draw Amplitude Information")
        self.chk_amplitude.setToolTip("The X, Y and Z ranges written on the picture")
        self.btn_amplitude = ColourButton((255, 255, 80), "Amplitude information colour")
        self.chk_colour_bar = QtWidgets.QCheckBox("Draw colour bar")
        self.chk_colour_bar.setToolTip("The palette and its range on the right (with the image's own colours)")
        self.spin_text_size = _spin(30, 400, 0, 10, "Size of the texts (% of the program's)", " %")
        notes.addWidget(self.chk_axes, 0, 0)
        notes.addWidget(self.chk_ticks, 0, 1)
        notes.addWidget(self.btn_axes, 0, 2)
        notes.addWidget(self.chk_amplitude, 1, 0, 1, 2)
        notes.addWidget(self.btn_amplitude, 1, 2)
        notes.addWidget(self.chk_colour_bar, 2, 0, 1, 2)
        notes.addWidget(QtWidgets.QLabel("Text size:"), 3, 0)
        notes.addWidget(self.spin_text_size, 3, 1)
        return self._page(background_box, base_box, notes_box)

    def _output_tab(self) -> QtWidgets.QWidget:
        quality_box = QtWidgets.QGroupBox("Quality")
        quality = QtWidgets.QGridLayout(quality_box)
        self.combo_antialiasing = _combo(ANTIALIASING, "Graphics card: samples per pixel — smooth edges and lines "
                                                       "(more: smoother)")
        self.slider_quality = self._slider(len(QUALITY_SAMPLES) - 1)
        self.slider_quality.setToolTip("Software renderer: finer (slower) or coarser (quicker) preview; the 3D view "
                                       "and saved pictures are always fine")
        quality.addWidget(QtWidgets.QLabel("Anti-aliasing:"), 0, 0)
        quality.addWidget(self.combo_antialiasing, 0, 1, 1, 3)
        quality.addWidget(QtWidgets.QLabel("Preview:"), 1, 0)
        quality.addWidget(QtWidgets.QLabel("High"), 1, 1)
        quality.addWidget(self.slider_quality, 1, 2)
        quality.addWidget(QtWidgets.QLabel("Low"), 1, 3)

        picture_box = QtWidgets.QGroupBox("Picture")
        picture = QtWidgets.QGridLayout(picture_box)
        self.spin_picture_width = _int_spin(64, 16000, "Width of the saved picture", " px")
        self.spin_picture_height = _int_spin(64, 16000, "Height of the saved picture", " px")
        self.spin_picture_width.setValue(2400)
        self.spin_picture_height.setValue(1800)
        self.chk_transparent = QtWidgets.QCheckBox("Transparent background (PNG, TIFF)")
        self.btn_save_picture = QtWidgets.QPushButton("Save picture...")
        self.btn_save_picture.setToolTip("The 3D picture at this size, with its annotations (PNG, TIFF, JPEG)")
        picture.addWidget(QtWidgets.QLabel("Size:"), 0, 0)
        picture.addWidget(self.spin_picture_width, 0, 1)
        picture.addWidget(QtWidgets.QLabel("×"), 0, 2)
        picture.addWidget(self.spin_picture_height, 0, 3)
        picture.addWidget(self.chk_transparent, 1, 0, 1, 4)
        picture.addWidget(self.btn_save_picture, 2, 0, 1, 4)

        animation_box = QtWidgets.QGroupBox("Turntable animation")
        animation = QtWidgets.QGridLayout(animation_box)
        self.spin_frames = _int_spin(4, 720, "Pictures for a whole turn about the vertical axis")
        self.spin_frames.setValue(72)
        self.spin_fps = _int_spin(1, 60, "Pictures per second", " /s")
        self.spin_fps.setValue(24)
        self.spin_animation_width = _int_spin(64, 4000, "Width of the animation (its height: the preview's "
                                                        "proportions)", " px")
        self.spin_animation_width.setValue(640)
        self.combo_video = _combo(VIDEO_FORMATS)
        self.btn_turntable = QtWidgets.QPushButton("Save animation...")
        self.btn_turntable.setToolTip("The surface turning once about the vertical axis, as an animated GIF or a "
                                      "video (for talks)")
        animation.addWidget(QtWidgets.QLabel("Pictures:"), 0, 0)
        animation.addWidget(self.spin_frames, 0, 1)
        animation.addWidget(QtWidgets.QLabel("Speed:"), 0, 2)
        animation.addWidget(self.spin_fps, 0, 3)
        animation.addWidget(QtWidgets.QLabel("Width:"), 1, 0)
        animation.addWidget(self.spin_animation_width, 1, 1)
        animation.addWidget(self.combo_video, 1, 2, 1, 2)
        animation.addWidget(self.btn_turntable, 2, 0, 1, 4)

        printing_box = QtWidgets.QGroupBox("3D printing")
        printing = QtWidgets.QHBoxLayout(printing_box)
        self.btn_print_preview = QtWidgets.QPushButton("Preview")
        self.btn_print_preview.setCheckable(True)
        self.btn_print_preview.setToolTip("Show the solid as it would be printed (no colours, with its base)")
        self.btn_print_save = QtWidgets.QPushButton("Save STL...")
        self.btn_print_save.setToolTip("Save the solid (surface, walls and bottom) as an STL file for a 3D printer")
        printing.addWidget(self.btn_print_preview)
        printing.addWidget(self.btn_print_save)
        self.lbl_output = QtWidgets.QLabel()
        self.lbl_output.setWordWrap(True)
        page = self._page(quality_box, picture_box, animation_box, printing_box)
        page.layout().insertWidget(4, self.lbl_output)
        return page

    def _connect(self) -> None:
        for spin, slider in ((self.spin_rotation, self.slider_rotation), (self.spin_tilt, self.slider_tilt),
                             (self.spin_light_rotation, self.slider_light_rotation),
                             (self.spin_light_tilt, self.slider_light_tilt)):
            spin.valueChanged.connect(lambda value, s=slider: (s.blockSignals(True), s.setValue(round(value)),
                                                               s.blockSignals(False)))
            slider.valueChanged.connect(lambda value, s=spin: s.setValue(value))
        for spin in (self.spin_rotation, self.spin_tilt, self.spin_offset_x, self.spin_offset_y, self.spin_offset_z,
                     self.spin_ambient, self.spin_diffuse, self.spin_specular, self.spin_fov, self.spin_smoothing,
                     self.spin_contours, self.spin_grid, self.spin_line_width, self.spin_fill, self.spin_shininess,
                     self.spin_softness, self.spin_occlusion, self.spin_occlusion_radius, self.spin_base_thickness,
                     self.spin_text_size):
            spin.valueChanged.connect(self._changed)
        self.spin_light_rotation.valueChanged.connect(self._light_spin_changed)
        self.spin_light_tilt.valueChanged.connect(self._light_spin_changed)
        self.light.changed.connect(self._light_dragged)
        self.spin_z_scale.valueChanged.connect(lambda value: self._scale_changed("z", value))
        self.spin_xy_scale.valueChanged.connect(lambda value: self._scale_changed("xy", value))
        for combo in (self.combo_display, self.combo_projection, self.combo_height_range, self.combo_interpolation,
                      self.combo_background, self.combo_antialiasing):
            combo.currentIndexChanged.connect(self._changed)
        for box in (self.chk_keep, self.chk_base, self.chk_axes, self.chk_ticks, self.chk_amplitude,
                    self.chk_colour_bar, self.chk_specular, self.chk_shadows, self.chk_occlusion,
                    self.btn_print_preview):
            box.toggled.connect(self._changed)
        for button in (self.btn_background, self.btn_background2, self.btn_base, self.btn_amplitude, self.btn_axes,
                       self.btn_light_colour, self.btn_contour_colour, self.btn_grid_colour):
            button.colour_changed.connect(self._changed)
        self.slider_quality.valueChanged.connect(self._changed)
        self.combo_look.activated.connect(lambda index: self.apply_look(self.combo_look.itemData(index)))
        self.btn_centre.clicked.connect(self.centre)
        self.btn_texture_image.clicked.connect(self.choose_image_texture)
        self.btn_texture_bitmap.clicked.connect(self.choose_bitmap_texture)
        self.chk_texture_default.toggled.connect(self._default_texture_toggled)
        self.btn_print_save.clicked.connect(lambda: self.save_stl())
        self.btn_save_picture.clicked.connect(lambda: self.save_picture())
        self.btn_turntable.clicked.connect(lambda: self.save_turntable())
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_apply.clicked.connect(self.applied.emit)
        self.btn_set_default.clicked.connect(self.set_as_default)
        self.btn_restore.clicked.connect(lambda: self.set_settings(Surface3DSettings()))

    # -- settings <-> widgets ---------------------------------------------------
    def _spins(self, s: Surface3DSettings) -> tuple:
        return ((self.spin_rotation, s.rotation), (self.spin_tilt, s.tilt), (self.spin_z_scale, s.z_scale),
                (self.spin_xy_scale, s.xy_scale), (self.spin_offset_x, s.offset_x), (self.spin_offset_y, s.offset_y),
                (self.spin_offset_z, s.offset_z), (self.spin_light_rotation, s.light_rotation),
                (self.spin_light_tilt, s.light_tilt), (self.spin_ambient, s.ambient), (self.spin_diffuse, s.diffuse),
                (self.spin_specular, s.specular), (self.spin_fov, s.fov), (self.spin_smoothing, s.smoothing),
                (self.spin_contours, s.contours), (self.spin_grid, s.grid_lines),
                (self.spin_line_width, s.line_width), (self.spin_fill, s.fill), (self.spin_shininess, s.shininess),
                (self.spin_softness, s.shadow_softness), (self.spin_occlusion, s.occlusion_strength),
                (self.spin_occlusion_radius, s.occlusion_radius), (self.spin_base_thickness, s.base_thickness),
                (self.spin_text_size, s.text_size))

    def set_settings(self, s: Surface3DSettings) -> None:
        self._loading = True
        for combo, value in ((self.combo_display, s.display), (self.combo_projection, s.projection),
                             (self.combo_height_range, s.height_range), (self.combo_interpolation, s.interpolation),
                             (self.combo_background, s.background_mode), (self.combo_antialiasing, s.antialiasing)):
            combo.setCurrentIndex(max(0, combo.findData(value)))
        for spin, value in self._spins(s):
            spin.setValue(value)
        for box, value in ((self.chk_keep, s.keep_proportions), (self.chk_base, s.draw_base),
                           (self.chk_axes, s.draw_axes), (self.chk_ticks, s.axes_ticks),
                           (self.chk_amplitude, s.draw_amplitude), (self.chk_colour_bar, s.draw_colour_bar),
                           (self.chk_specular, s.specular_on), (self.chk_shadows, s.shadows),
                           (self.chk_occlusion, s.occlusion)):
            box.setChecked(value)
        for button, colour in ((self.btn_background, s.background), (self.btn_background2, s.background2),
                               (self.btn_base, s.base), (self.btn_amplitude, s.amplitude), (self.btn_axes, s.axes),
                               (self.btn_light_colour, s.light_colour), (self.btn_contour_colour, s.contour_colour),
                               (self.btn_grid_colour, s.grid_colour)):
            button.set_colour(colour)
        self.slider_quality.setValue(s.quality)
        self.light.set_light(s.light_rotation, s.light_tilt)
        self._last_z, self._last_xy = s.z_scale, s.xy_scale  # for Keep proportions between scales
        self._loading = False
        self._changed()

    def settings(self) -> Surface3DSettings:
        return Surface3DSettings(
            display=self.combo_display.currentData(), projection=self.combo_projection.currentData(),
            fov=self.spin_fov.value(), rotation=self.spin_rotation.value(), tilt=self.spin_tilt.value(),
            z_scale=self.spin_z_scale.value(), xy_scale=self.spin_xy_scale.value(),
            keep_proportions=self.chk_keep.isChecked(), offset_x=self.spin_offset_x.value(),
            offset_y=self.spin_offset_y.value(), offset_z=self.spin_offset_z.value(),
            height_range=self.combo_height_range.currentData(), smoothing=self.spin_smoothing.value(),
            interpolation=self.combo_interpolation.currentData(), contours=self.spin_contours.value(),
            contour_colour=self.btn_contour_colour.colour, grid_lines=self.spin_grid.value(),
            grid_colour=self.btn_grid_colour.colour, line_width=self.spin_line_width.value(),
            light_rotation=self.spin_light_rotation.value(), light_tilt=self.spin_light_tilt.value(),
            light_colour=self.btn_light_colour.colour, ambient=self.spin_ambient.value(),
            diffuse=self.spin_diffuse.value(), fill=self.spin_fill.value(), specular_on=self.chk_specular.isChecked(),
            specular=self.spin_specular.value(), shininess=self.spin_shininess.value(),
            shadows=self.chk_shadows.isChecked(), shadow_softness=self.spin_softness.value(),
            occlusion=self.chk_occlusion.isChecked(), occlusion_strength=self.spin_occlusion.value(),
            occlusion_radius=self.spin_occlusion_radius.value(),
            background_mode=self.combo_background.currentData(), background=self.btn_background.colour,
            background2=self.btn_background2.colour, draw_profiles=False, draw_base=self.chk_base.isChecked(),
            base_thickness=self.spin_base_thickness.value(), base=self.btn_base.colour,
            draw_axes=self.chk_axes.isChecked(), axes_ticks=self.chk_ticks.isChecked(), axes=self.btn_axes.colour,
            draw_amplitude=self.chk_amplitude.isChecked(), amplitude=self.btn_amplitude.colour,
            draw_colour_bar=self.chk_colour_bar.isChecked(), text_size=self.spin_text_size.value(),
            antialiasing=self.combo_antialiasing.currentData(), quality=self.slider_quality.value())

    def _changed(self, *_args) -> None:
        backend = self.preview.backend()
        on_gpu = backend == "gpu" if backend else _gpu() is not None
        self.lbl_renderer.setText(renderer_description(backend))
        for widgets, on in (((self.btn_base, self.spin_base_thickness, self.spin_offset_z), self.chk_base.isChecked()),
                            ((self.btn_axes, self.chk_ticks), self.chk_axes.isChecked()),
                            ((self.btn_amplitude,), self.chk_amplitude.isChecked()),
                            ((self.spin_specular, self.spin_shininess), self.chk_specular.isChecked()),
                            ((self.spin_softness,), self.chk_shadows.isChecked()),
                            ((self.spin_occlusion, self.spin_occlusion_radius), self.chk_occlusion.isChecked()),
                            ((self.spin_fov,), self.combo_projection.currentData() == "perspective"),
                            ((self.btn_background2,), self.combo_background.currentData() == "gradient"),
                            ((self.btn_contour_colour,), self.spin_contours.value() > 0),
                            ((self.btn_grid_colour,), self.spin_grid.value() > 0),
                            ((self.slider_quality,), not on_gpu),
                            ((self.combo_antialiasing,), on_gpu)):
            for widget in widgets:
                widget.setEnabled(on)
        textured = self.combo_display.currentData() != "plain_shaded"
        for widget in (self.btn_texture_image, self.btn_texture_bitmap, self.chk_texture_default):
            widget.setEnabled(textured and (widget is not self.btn_texture_image or bool(self.images)))
        if not self._loading:
            self._show_exaggeration()
            self._timer.start()

    def _scale_changed(self, which: str, value: float) -> None:
        if self._loading:
            return
        if self.chk_keep.isChecked():  # the other scale in proportion
            other, previous = (self.spin_xy_scale, self._last_z) if which == "z" else (self.spin_z_scale, self._last_xy)
            ratio = value / previous if previous else 1.0
            self._loading = True
            other.setValue(other.value() * ratio)
            self._loading = False
        self._last_z, self._last_xy = self.spin_z_scale.value(), self.spin_xy_scale.value()
        self._changed()

    def _light_spin_changed(self, *_args) -> None:
        self.light.set_light(self.spin_light_rotation.value(), self.spin_light_tilt.value())
        self._changed()

    def _light_dragged(self, rotation: float, tilt: float) -> None:
        self._loading = True
        self.spin_light_rotation.setValue(rotation)
        self.spin_light_tilt.setValue(tilt)
        self._loading = False
        self._changed()

    def apply_look(self, name: str | None) -> None:
        """A ready-made look (:data:`LOOKS`): its light and scene."""
        if name in LOOKS:
            self.set_settings(apply_look(self.settings(), name))

    def set_view(self, name: str) -> None:
        """A view from :data:`VIEWS` (top, front, side, isometric)."""
        rotation, tilt = VIEWS[name]
        self._loading = True
        self.spin_rotation.setValue(rotation)
        self.spin_tilt.setValue(tilt)
        self._loading = False
        self._changed()

    def centre(self) -> None:
        """Centre and fit: no offsets, X-Y scale 1 (Z scale in proportion: the relief's proportions kept)."""
        factor = 1.0 / max(self.spin_xy_scale.value(), 1e-9)
        self._loading = True
        self.spin_offset_x.setValue(0.0)
        self.spin_offset_y.setValue(0.0)
        self.spin_z_scale.setValue(self.spin_z_scale.value() * factor)
        self.spin_xy_scale.setValue(1.0)
        self._last_z, self._last_xy = self.spin_z_scale.value(), 1.0
        self._loading = False
        self._changed()

    def _preview_moved(self) -> None:
        """The preview turned, moved or zoomed with the mouse: the boxes follow."""
        s = self.preview.settings
        self._loading = True
        for spin, value in ((self.spin_rotation, s.rotation), (self.spin_tilt, s.tilt), (self.spin_offset_x, s.offset_x),
                            (self.spin_offset_y, s.offset_y), (self.spin_z_scale, s.z_scale),
                            (self.spin_xy_scale, s.xy_scale)):
            spin.setValue(value)
        self._last_z, self._last_xy = s.z_scale, s.xy_scale
        self._loading = False
        self._show_exaggeration()

    def exaggeration(self) -> float | None:
        """How many times higher the relief is drawn than it is (None: heights and sizes in different units)."""
        z, x_size, y_size, _texture, (xy_unit, z_unit) = self.source()
        if not (x_size > 0 and y_size > 0) or xy_unit != z_unit or not xy_unit:
            return None
        key = (id(z), self.combo_height_range.currentData())
        if self._range_cache is None or self._range_cache[0] != key:
            finite = np.asarray(z, dtype=float)
            finite = finite[np.isfinite(finite)]
            if not finite.size:
                return None
            from ..processing.image import robust_levels

            low, high = robust_levels(finite) if key[1] == "robust" else (float(finite.min()), float(finite.max()))
            self._range_cache = (key, high - low)
        height = self._range_cache[1]
        if not height > 0:
            return None
        drawn = AUTO_HEIGHT * self.spin_z_scale.value() / max(self.spin_xy_scale.value(), 1e-9)
        return drawn / (height / max(x_size, y_size))

    def _show_exaggeration(self) -> None:
        factor = self.exaggeration()
        self.lbl_exaggeration.setText("" if factor is None else f"× {factor:.3g}")
        self.lbl_exaggeration_title.setVisible(factor is not None)

    # -- texture ---------------------------------------------------------------
    def _show_texture(self) -> None:
        if self.texture is None:
            z, _x, _y, own, _units = self.source()
            picture, name = own, "the image's own colours"
        else:
            picture, name = self.texture, self.texture_name
        self.chk_texture_default.blockSignals(True)
        self.chk_texture_default.setChecked(self.texture is None)
        self.chk_texture_default.blockSignals(False)
        if picture is not None:
            thumb = to_qimage((np.clip(np.nan_to_num(picture), 0, 1) * 255).astype(np.uint8))
            self.texture_thumb.setPixmap(QtGui.QPixmap.fromImage(thumb).scaled(
                self.texture_thumb.size(), QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation))
        self.texture_thumb.setToolTip(f"Texture: {name}")

    def _resampled(self, picture: np.ndarray) -> np.ndarray:
        z = self.source()[0]
        return relief.resample(picture[..., :3], z.shape, 1)

    def set_texture(self, picture: np.ndarray | None, name: str = "") -> None:
        """Colour the surface with ``picture`` (rows × cols × 3, 0…1; resampled to the image), None: own colours."""
        self.texture = None if picture is None else self._resampled(np.asarray(picture, dtype=float))
        self.texture_name = name
        self._show_texture()
        self.preview.refresh()
        self._changed()

    def choose_image_texture(self) -> None:
        names = [name for name, _ in self.images]
        name, ok = QtWidgets.QInputDialog.getItem(self, "Texture", "Colour the surface with the image:", names, 0,
                                                  False)
        if ok and name:
            self.set_texture(dict(self.images)[name], name)

    def choose_bitmap_texture(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Texture", "",
                                                        "Pictures (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif)")
        if path:
            self.set_texture(load_picture(path), Path(path).name)

    def _default_texture_toggled(self, checked: bool) -> None:
        if checked:
            self.set_texture(None)
        else:
            self.chk_texture_default.blockSignals(True)
            self.chk_texture_default.setChecked(self.texture is None)  # choose a texture to leave "Default"
            self.chk_texture_default.blockSignals(False)

    def current_texture(self) -> np.ndarray | None:
        return self.texture if self.texture is not None else self.source()[3]

    def _preview_source(self):
        z, x_size, y_size, own, units = self.source()
        return z, x_size, y_size, self.texture if self.texture is not None else own, units

    # -- preview ---------------------------------------------------------------
    def shown_settings(self) -> Surface3DSettings:
        """The settings as the preview shows them (3D printing ▸ Preview: no colours, with its base)."""
        settings = self.settings()
        if self.btn_print_preview.isChecked():
            settings = dataclasses.replace(settings, display="plain_shaded", draw_base=True)
        return settings

    def update_preview(self) -> None:
        self.preview.samples = QUALITY_SAMPLES[self.slider_quality.value()]
        self.preview.set_settings(self.shown_settings())

    # -- output ------------------------------------------------------------------
    def picture(self, width: int, height: int, transparent: bool = False) -> QtGui.QImage:
        """The 3D picture of these settings at ``width`` × ``height`` pixels, with its annotations."""
        preview = self.preview
        preview.set_settings(self.shown_settings())
        preview.update_model()
        return render_picture(None, 0, 0, None, preview.settings, width, height, preview.units,
                              preview.scale_bar_info(), preview.colour_bar_info(), transparent=transparent,
                              model=preview.model)

    def save_picture(self, path: str | Path | None = None) -> Path | None:
        """Output ▸ Save picture: the 3D picture at the size chosen (PNG, TIFF or JPEG by the file's extension)."""
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save 3D picture", "surface 3D.png",
                                                            "PNG (*.png);;TIFF (*.tif *.tiff);;JPEG (*.jpg *.jpeg)")
            if not path:
                return None
        path = Path(path)
        transparent = self.chk_transparent.isChecked() and path.suffix.lower() in (".png", ".tif", ".tiff")
        image = self.picture(self.spin_picture_width.value(), self.spin_picture_height.value(), transparent)
        if path.suffix.lower() in (".jpg", ".jpeg"):
            image = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
        if not image.save(str(path), quality=95):
            self.lbl_output.setText(f"{path.name} could not be written")
            return None
        self.lbl_output.setText(f"Saved {path.name} ({image.width()} × {image.height()} pixels)")
        return path

    def turntable_frames(self, count: int, width: int, height: int,
                         progress: QtWidgets.QProgressDialog | None = None) -> list[QtGui.QImage]:
        """The pictures of a whole turn about the vertical axis from the present rotation (``count`` of them)."""
        preview = self.preview
        settings = self.shown_settings()
        preview.set_settings(settings)
        preview.update_model()
        frames = []
        for k in range(count):
            if progress is not None:
                progress.setValue(k)
                QtWidgets.QApplication.processEvents()
                if progress.wasCanceled():
                    return []
            turned = dataclasses.replace(settings, rotation=(settings.rotation + 360.0 * k / count) % 360.0)
            frames.append(render_picture(None, 0, 0, None, turned, width, height, preview.units,
                                         preview.scale_bar_info(), preview.colour_bar_info(), model=preview.model,
                                         samples=QUALITY_SAMPLES[1]))
        return frames

    def save_turntable(self, path: str | Path | None = None) -> Path | None:
        """Output ▸ Save animation: the surface turning once about the vertical axis (GIF, MP4 or AVI)."""
        from . import video

        kind = self.combo_video.currentData()
        if path is None:
            label, pattern = video.FORMATS[kind]
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save turntable animation",
                                                            f"surface 3D{pattern[1:]}", f"{label} ({pattern})")
            if not path:
                return None
        path = Path(path)
        width = self.spin_animation_width.value() // 2 * 2
        ratio = self.preview.height() / max(self.preview.width(), 1)
        height = max(64, round(width * ratio / 2) * 2)
        count = self.spin_frames.value()
        progress = QtWidgets.QProgressDialog("Drawing the turn...", "Stop", 0, count, self)
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)
        try:
            frames = self.turntable_frames(count, width, height, progress)
            if not frames:
                return None
            write = {"gif": video.write_gif, "mp4": video.write_mp4, "avi": video.write_avi}[kind]
            write(path, frames, float(self.spin_fps.value()))
        except (OSError, ValueError) as error:
            self.lbl_output.setText(f"The animation could not be written: {error}")
            return None
        finally:
            progress.close()
            progress.deleteLater()
        self.lbl_output.setText(f"Saved {path.name} ({len(frames)} pictures, {width} × {height} pixels)")
        return path

    def save_stl(self, path: str | Path | None = None) -> Path | None:
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save for 3D printing", "surface.stl",
                                                            "STL files (*.stl)")
            if not path:
                return None
        z, x_size, y_size, _texture, _units = self.source()
        count = write_stl(path, z, x_size, y_size, self.settings())
        self.lbl_output.setText(f"Saved {Path(path).name}: {count:,} triangles (largest side 100 mm).")
        return Path(path)

    def set_as_default(self) -> None:
        """These settings for the images opened from now on (kept after the program closes)."""
        settings = self.settings()
        set_default_settings(settings)
        if self.store is not None:
            settings.save(self.store)
        self.btn_set_default.setText("Set as default ✓")

    def done(self, result: int) -> None:
        self._timer.stop()  # no preview after the window is closed
        super().done(result)


def load_picture(path: str | Path) -> np.ndarray:
    """A picture file as rows × cols × 3 colours (0…1)."""
    image = QtGui.QImage(str(path))
    if image.isNull():
        raise ValueError(f"Cannot read the picture {path}")
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    width, height = image.width(), image.height()
    data = np.frombuffer(image.constBits(), dtype=np.uint8, count=image.bytesPerLine() * height)
    return data.reshape(height, image.bytesPerLine())[:, :3 * width].reshape(height, width, 3) / 255.0
