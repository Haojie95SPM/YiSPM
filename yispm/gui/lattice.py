# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Process ▸ Lattice (the Image tool bar's Lattice; user's wish, as WSxM's Process ▸ Lattice): artificial 2D lattices
drawn over an image, to compare its atoms (or a superstructure, a moiré…) with a lattice.

* The kinds (:data:`KINDS`): hexagonal (triangular — WSxM's Hexagon, the first), square, rectangular, centred
  rectangular, oblique (two vectors of one's own: WSxM's user-defined lattice), honeycomb (graphene, h-BN) and kagome —
  of the size and orientation chosen, or of a material (:data:`MATERIALS`: Au(111), graphene, Si(111)-(7×7)…).
* While the window of the lattices (:class:`LatticeDialog`) is open, a lattice is **dragged** on the image by any of its
  circles, dots or lines, and **resized and turned** with its handles: the centre (moves it), the tip of the first
  vector V1 (red: the lattice constant and the direction) and of the second, V2 (blue: its length for a rectangular
  lattice, its length and direction for an oblique one; for the others, as V1).  A handle let go can be held on the
  highest or lowest point of the image near it (Find: WSxM's Look for maximum / minimum), to a fraction of a pixel.
  Alt + the arrow keys move the lattice by a pixel of the image (with Shift: ten), as WSxM's.
* Several lattices on one image (WSxM's layers), each in its colour; each shown or hidden.
* The lattices are kept with the window (sessions, copies of the window) and drawn in its copies and saved pictures,
  as its scale bar and texts; their handles are not.  Restored only on the same frame of the image (a zoom or another
  calibration of it: not).
* A lattice made by the 2D FFT's Snap lattice keeps its **Bragg peaks** (:attr:`LatticeSettings.bragg`: their indices
  on the reciprocal vectors of V1, V2 and their colours, user's wish): the **rows of atoms** of each — the lines
  perpendicular to it through the sites, its period λ = 1/|k| apart — are drawn in its colour (Bragg rows), and follow
  the lattice when it is moved, resized or turned.

Correcting the image's distortion with a lattice (WSxM's Correct) is not done here (yet).

The geometry (:class:`LatticeSettings`, :func:`lattice_geometry`) is apart from the drawing (:func:`paint_lattice`),
which draws on the screen (:class:`LatticeItem`) and on the pictures of the map (:meth:`LatticeLayers.paint`).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import parse_unit, prefixed_unit
from ..processing.lattices import BASES, EQUAL_SIDES, FIXED_ANGLE, KINDS  # noqa: F401 (also read here)
from .clipboard import HIDDEN_IN_COPIES

# The kinds, their angles and cells: shared with Synthetic image (:mod:`yispm.processing.lattices`)
# The lines: (site k of cell (i, j), site k' of cell (i + di, j + dj)) — the net of V1 and V2 (a hexagonal lattice: its
# triangles), the bonds between nearest neighbours (honeycomb, kagome)
NET = ((0, 0, 1, 0), (0, 0, 0, 1))
BONDS = {"hexagonal": NET + ((0, 0, -1, 1),),
         "honeycomb": ((0, 1, 0, 0), (0, 1, -1, 0), (0, 1, 0, -1)),
         "kagome": ((0, 1, 0, 0), (1, 0, 1, 0), (0, 2, 0, 0), (2, 0, 0, 1), (1, 2, 0, 0), (2, 1, -1, 1))}
# Materials (WSxM's Si111 and 7×7 presets, and others): (name, kind, |V1| in metres, |V2| or None) — surface lattice
# constants at room temperature (the (111) surfaces of fcc metals: a / √2; a hexagonal crystal's top layer: its a)
MATERIALS = (
    ("Au(111)", "hexagonal", 2.884e-10, None),
    ("Ag(111)", "hexagonal", 2.889e-10, None),
    ("Cu(111)", "hexagonal", 2.556e-10, None),
    ("Pt(111)", "hexagonal", 2.775e-10, None),
    ("Si(111)-(1×1)", "hexagonal", 3.840e-10, None),
    ("Si(111)-(7×7)", "hexagonal", 26.88e-10, None),
    ("Graphite (HOPG), β sites", "hexagonal", 2.461e-10, None),
    ("Graphene", "honeycomb", 2.461e-10, None),
    ("h-BN", "honeycomb", 2.504e-10, None),
    ("MoS₂", "hexagonal", 3.160e-10, None),
    ("WSe₂", "hexagonal", 3.282e-10, None),
    ("NbSe₂", "hexagonal", 3.445e-10, None),
    ("Bi₂Se₃(111)", "hexagonal", 4.143e-10, None),
    ("Bi₂Te₃(111)", "hexagonal", 4.386e-10, None),
    ("Cu(100)", "square", 2.556e-10, None),
    ("NaCl(100), one kind of ion", "square", 3.988e-10, None),
    ("Si(100)-(2×1)", "rectangular", 7.68e-10, 3.84e-10),
)
# The colours to choose at once (WSxM's drawing colours, and yellow); a new lattice takes the next one
COLOURS = ((0, 230, 0), (0, 0, 0), (255, 255, 255), (230, 30, 30), (20, 110, 255), (255, 210, 0))
LOOKS = {"none": "None", "maximum": "Maximum", "minimum": "Minimum"}  # Find: where a handle let go is held
V1_COLOUR, V2_COLOUR = (230, 30, 30), (20, 110, 255)
MAX_SITES = 40000  # sites drawn at most (more: "too dense" — a lattice constant much smaller than the image)
MAX_ROWS = 4000    # Bragg rows: the rows of one peak drawn at most (more: none of them)
Z_VALUE = 12       # over the map, under its scale bar and texts
HANDLE_Z = 45      # the handles over everything (Measure data's points: 42)
GRAB_PIXELS = 6    # a drag this near a line or a dot (in pixels) takes the lattice


# ---------------------------------------------------------------------------------------------------------- geometry
@dataclasses.dataclass
class LatticeSettings:
    """A lattice: its kind, vectors, centre (in the image's axis units) and how it is drawn."""

    kind: str = "hexagonal"
    a: float = 1.0           # |V1|
    b: float = 1.0           # |V2| (rectangular, centred rectangular, oblique; the others: = a)
    gamma: float = 60.0      # the angle from V1 to V2, degrees (oblique; the others: their own)
    rotation: float = 0.0    # the direction of V1, degrees counter-clockwise from +X
    x: float = 0.0           # the centre: a site of the lattice
    y: float = 0.0
    cells: int = 3           # the sites drawn from the centre along each vector (WSxM's Element #)
    whole: bool = False      # over the whole image instead
    circles: bool = True     # a circle around each site
    circle_size: float = 1.0  # their diameter / the nearest-neighbour distance (1: touching, as WSxM's)
    dots: bool = True        # a dot on each site
    lines: bool = False      # the net of V1 and V2 (a hexagonal lattice: its triangles), the bonds (honeycomb, kagome)
    cell: bool = False       # the unit cell at the centre
    vectors: bool = False    # V1 and V2 from the centre (red, blue)
    colour: tuple[int, int, int] = COLOURS[0]
    width: float = 1.5       # of the lines, in pixels of the screen
    shown: bool = True
    look: str = "none"       # Find: a handle let go held on the "maximum" / "minimum" near it
    look_radius: int = 5     # … within this many pixels of the image
    material: str = ""       # the material the values come from ("": one's own)
    # the Bragg peaks it was made from (2D FFT ▸ Snap lattice): (h, k, colour) — the peak h V1* + k V2* (V1*, V2*: the
    # reciprocal vectors of V1, V2; h, k whole numbers) and its colour; ``rows``: their rows of atoms drawn
    bragg: list[tuple[int, int, tuple[int, int, int]]] = dataclasses.field(default_factory=list)
    rows: bool = True

    # -- the lattice
    def angle(self) -> float:
        """The angle from V1 to V2 (degrees)."""
        return FIXED_ANGLE.get(self.kind, self.gamma)

    def second(self) -> float:
        """|V2|."""
        return self.a if self.kind in EQUAL_SIDES else self.b

    def vectors_xy(self) -> tuple[np.ndarray, np.ndarray]:
        """V1 and V2 (axis units)."""
        turn, angle = math.radians(self.rotation), math.radians(self.rotation + self.angle())
        return (self.a * np.array([math.cos(turn), math.sin(turn)]),
                self.second() * np.array([math.cos(angle), math.sin(angle)]))

    def basis(self) -> tuple[tuple[float, float], ...]:
        return BASES.get(self.kind, ((0.0, 0.0),))

    def bonds(self) -> tuple[tuple[int, int, int, int], ...]:
        return BONDS.get(self.kind, NET)

    def nearest(self) -> float:
        """The distance between nearest-neighbour sites."""
        v1, v2 = self.vectors_xy()
        basis = self.basis()
        best = math.inf
        for fa, fb in basis:
            for ga, gb in basis:
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        offset = (di + ga - fa) * v1 + (dj + gb - fb) * v2
                        distance = float(np.hypot(*offset))
                        if distance > 1e-12 * max(self.a, 1e-300):
                            best = min(best, distance)
        return best

    def cell_area(self) -> float:
        v1, v2 = self.vectors_xy()
        return abs(float(v1[0] * v2[1] - v1[1] * v2[0]))

    def density(self) -> float:
        """Sites per unit area (axis units²)."""
        area = self.cell_area()
        return len(self.basis()) / area if area > 0 else math.nan

    def reciprocal_xy(self) -> tuple[np.ndarray, np.ndarray] | None:
        """V1*, V2*: Vi* · Vj = 1 if i = j, else 0 (1/axis units; None: V1 and V2 along one line)."""
        v1, v2 = self.vectors_xy()
        try:
            inverse = np.linalg.inv(np.column_stack([v1, v2]))
        except np.linalg.LinAlgError:
            return None
        return (inverse[0], inverse[1]) if np.all(np.isfinite(inverse)) else None

    def bragg_vectors(self) -> list[tuple[np.ndarray, tuple[int, int, int]]]:
        """The Bragg peaks of :attr:`bragg` as wave vectors k = h V1* + k V2* (1/axis units), with their colours."""
        star = self.reciprocal_xy()
        if star is None:
            return []
        return [(h * star[0] + k * star[1], colour) for h, k, colour in self.bragg]

    # -- saved
    def to_dict(self) -> dict:
        data = dataclasses.asdict(self)
        data["colour"] = list(self.colour)
        data["bragg"] = [[int(h), int(k), [int(v) for v in colour]] for h, k, colour in self.bragg]
        return data

    @staticmethod
    def _colour(value) -> tuple[int, int, int] | None:
        colour = tuple(int(min(255, max(0, int(v)))) for v in value)[:3]
        return colour if len(colour) == 3 else None

    @classmethod
    def _bragg(cls, value) -> list[tuple[int, int, tuple[int, int, int]]]:
        """:attr:`bragg` as saved: the peaks that make sense kept (whole indices, not both 0; a colour)."""
        peaks = []
        for entry in value:
            try:
                h, k, colour = int(entry[0]), int(entry[1]), cls._colour(entry[2])
            except (TypeError, ValueError, IndexError):
                continue
            if colour is not None and (h, k) != (0, 0):
                peaks.append((h, k, colour))
        return peaks

    @classmethod
    def from_dict(cls, data: dict | None) -> "LatticeSettings":
        """A lattice as saved (another version's: what it knows; values out of range brought back)."""
        names = {field.name: field for field in dataclasses.fields(cls)}
        settings = cls()
        for key, value in dict(data or {}).items():
            if key not in names:
                continue
            default = getattr(settings, key)
            try:
                if key == "colour":
                    value = cls._colour(value)
                    if value is None:
                        continue
                elif key == "bragg":
                    value = cls._bragg(value)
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
            setattr(settings, key, value)
        return settings.checked()

    def checked(self) -> "LatticeSettings":
        """The values brought into their ranges (a lattice that can be drawn)."""
        if self.kind not in KINDS:
            self.kind = "hexagonal"
        for name in ("a", "b"):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                setattr(self, name, 1.0)
        for name in ("gamma", "rotation", "x", "y", "circle_size", "width"):
            if not math.isfinite(getattr(self, name)):
                setattr(self, name, getattr(LatticeSettings, name))
        self.gamma = ((self.gamma + 180.0) % 360.0) - 180.0
        if abs(math.sin(math.radians(self.gamma))) < 0.02:  # (V1 and V2 along one line: no lattice)
            self.gamma = 60.0
        self.rotation = ((self.rotation + 180.0) % 360.0) - 180.0
        self.cells = min(200, max(0, self.cells))
        self.circle_size = min(3.0, max(0.05, self.circle_size))
        self.width = min(10.0, max(0.3, self.width))
        self.look = self.look if self.look in LOOKS else "none"
        self.look_radius = min(50, max(1, self.look_radius))
        return self

    def copy(self) -> "LatticeSettings":
        return LatticeSettings.from_dict(self.to_dict())


@dataclasses.dataclass
class LatticeGeometry:
    """The sites (N × 2, axis units), the sublattice of each (its site in the cell) and the lines (M × 2 × 2) of a
    lattice; ``too_dense``: more than :data:`MAX_SITES` sites (none drawn); ``rows``: the rows of atoms of each of its
    Bragg peaks (:attr:`LatticeSettings.bragg`) — (their colour, their segments M × 2 × 2)."""

    sites: np.ndarray
    sublattice: np.ndarray
    segments: np.ndarray
    too_dense: bool = False
    rows: list[tuple[tuple[int, int, int], np.ndarray]] = dataclasses.field(default_factory=list)


def _empty(too_dense: bool = False) -> LatticeGeometry:
    return LatticeGeometry(np.zeros((0, 2)), np.zeros(0, dtype=int), np.zeros((0, 2, 2)), too_dense)


def lines_across(polygon: np.ndarray, normal: np.ndarray, offset: float) -> np.ndarray:
    """The segments (M × 2 × 2) of the lines normal · r = offset + n, n every whole number, across the convex
    ``polygon`` (its corners in order, P × 2) — none when more than :data:`MAX_ROWS` would cross it."""
    values = polygon @ normal - offset
    if not np.all(np.isfinite(values)) or not np.any(normal):
        return np.zeros((0, 2, 2))
    low, high = math.ceil(values.min() - 1e-9), math.floor(values.max() + 1e-9)
    if high < low or high - low >= MAX_ROWS:
        return np.zeros((0, 2, 2))
    n = np.arange(low, high + 1, dtype=float)
    start, end = polygon, np.roll(polygon, -1, axis=0)
    first, last = values, np.roll(values, -1)
    with np.errstate(divide="ignore", invalid="ignore"):  # (an edge along the lines: crossed by none)
        t = (n[None, :] - first[:, None]) / (last - first)[:, None]  # (edges × lines: where each line crosses each edge)
    crossed = np.isfinite(t) & (t >= -1e-12) & (t <= 1 + 1e-12)
    points = start[:, None, :] + np.clip(np.nan_to_num(t), 0, 1)[..., None] * (end - start)[:, None, :]
    along = points @ np.array([-normal[1], normal[0]])
    lines = np.arange(n.size)
    ends = np.stack([points[np.argmin(np.where(crossed, along, np.inf), axis=0), lines],
                     points[np.argmax(np.where(crossed, along, -np.inf), axis=0), lines]], axis=1)
    return ends[crossed.any(axis=0)]


def lattice_geometry(settings: LatticeSettings, extent: tuple[float, float, float, float]) -> LatticeGeometry:
    """The sites and lines of ``settings`` — the cells from −cells to +cells along V1 and V2 around the centre (a
    rhombus of a hexagonal lattice, as WSxM's), or every site over the image ``extent`` = (x0, y0, width, height) and
    a little beyond (its circles cut by the frame)."""
    v1, v2 = settings.vectors_xy()
    matrix = np.column_stack([v1, v2])
    centre = np.array([settings.x, settings.y], dtype=float)
    basis = np.asarray(settings.basis(), dtype=float)
    nearest = settings.nearest()
    if settings.whole:
        x0, y0, w, h = extent
        margin = nearest
        corners = np.array([[x0 - margin, y0 - margin], [x0 + w + margin, y0 - margin],
                            [x0 - margin, y0 + h + margin], [x0 + w + margin, y0 + h + margin]]) - centre
        try:
            fractions = np.linalg.solve(matrix, corners.T)
        except np.linalg.LinAlgError:
            return _empty()
        if not np.all(np.isfinite(fractions)):
            return _empty()
        i0, i1 = int(math.floor(fractions[0].min())) - 1, int(math.ceil(fractions[0].max())) + 1
        j0, j1 = int(math.floor(fractions[1].min())) - 1, int(math.ceil(fractions[1].max())) + 1
    else:
        i0, i1, j0, j1 = -settings.cells, settings.cells, -settings.cells, settings.cells
    if (i1 - i0 + 1) * (j1 - j0 + 1) * len(basis) > MAX_SITES:
        return _empty(too_dense=True)
    ii, jj = np.meshgrid(np.arange(i0, i1 + 1, dtype=float), np.arange(j0, j1 + 1, dtype=float), indexing="ij")
    ii, jj = ii.ravel(), jj.ravel()

    def places(fa: float, fb: float, di: float = 0.0, dj: float = 0.0) -> np.ndarray:
        return (matrix @ np.stack([ii + di + fa, jj + dj + fb])).T + centre

    sites = np.concatenate([places(fa, fb) for fa, fb in basis])
    sublattice = np.repeat(np.arange(len(basis)), ii.size)
    segments = []
    for k0, k1, di, dj in settings.bonds():
        inside = (ii + di >= i0) & (ii + di <= i1) & (jj + dj >= j0) & (jj + dj <= j1)  # (no line out of the patch)
        start, end = places(*basis[k0]), places(*basis[k1], di, dj)
        segments.append(np.stack([start[inside], end[inside]], axis=1))
    segments = np.concatenate(segments) if segments else np.zeros((0, 2, 2))
    if settings.whole:  # (only what reaches the image)
        x0, y0, w, h = extent
        low, high = np.array([x0 - nearest, y0 - nearest]), np.array([x0 + w + nearest, y0 + h + nearest])
        keep = np.all((sites >= low) & (sites <= high), axis=1)
        sites, sublattice = sites[keep], sublattice[keep]
        if len(segments):
            ends_in = np.all((segments >= low) & (segments <= high), axis=2)
            segments = segments[ends_in.any(axis=1)]
        area = np.array([low, (high[0], low[1]), high, (low[0], high[1])])
    else:  # (the patch of the sites drawn)
        area = centre + np.array([(i0, j0), (i1, j0), (i1, j1), (i0, j1)], dtype=float) @ matrix.T
    # the rows of atoms of each Bragg peak k: the lines k · (r − centre) = n through the sites, 1/|k| apart
    rows = [(colour, lines_across(area, k, float(k @ centre))) for k, colour in settings.bragg_vectors()]
    return LatticeGeometry(sites, sublattice, segments, rows=rows)


def find_extremum(data: np.ndarray, row: float, col: float, look: str, radius: int) -> tuple[float, float] | None:
    """Find (WSxM's Look for): the highest (``look`` "maximum") or lowest ("minimum") data point within ``radius``
    pixels of (``row``, ``col``) in ``data`` (row 0 at the top), refined to a fraction of a pixel — a parabola through
    it and its neighbours along the rows and along the columns; None: nothing to find (no data there)."""
    if look not in ("maximum", "minimum") or data is None or data.ndim != 2:
        return None
    rows, cols = data.shape
    r, c = int(round(row)), int(round(col))
    r0, r1, c0, c1 = max(0, r - radius), min(rows - 1, r + radius), max(0, c - radius), min(cols - 1, c + radius)
    if r0 > r1 or c0 > c1:
        return None
    window = np.array(data[r0:r1 + 1, c0:c1 + 1], dtype=float)
    yy, xx = np.mgrid[r0:r1 + 1, c0:c1 + 1]
    window[(yy - row) ** 2 + (xx - col) ** 2 > (radius + 0.5) ** 2] = np.nan  # (a disc around the point)
    if not np.isfinite(window).any():
        return None
    sign = 1.0 if look == "maximum" else -1.0
    k = int(np.nanargmax(sign * window))
    best_r, best_c = r0 + k // window.shape[1], c0 + k % window.shape[1]

    def refined(values: tuple[float, float, float]) -> float:
        low, mid, high = values
        curvature = low - 2 * mid + high
        if not all(math.isfinite(v) for v in values) or curvature == 0:
            return 0.0
        return float(min(0.5, max(-0.5, 0.5 * (low - high) / curvature)))

    shift_r = refined(tuple(data[best_r + d, best_c] for d in (-1, 0, 1))) if 0 < best_r < rows - 1 else 0.0
    shift_c = refined(tuple(data[best_r, best_c + d] for d in (-1, 0, 1))) if 0 < best_c < cols - 1 else 0.0
    return best_r + shift_r, best_c + shift_c


# ----------------------------------------------------------------------------------------------------------- drawing
def _mapped(transform: QtGui.QTransform, points: np.ndarray) -> np.ndarray:
    """Points (… × 2, axis units) through ``transform`` (to pixels)."""
    x, y = points[..., 0], points[..., 1]
    return np.stack([transform.m11() * x + transform.m21() * y + transform.dx(),
                     transform.m12() * x + transform.m22() * y + transform.dy()], axis=-1)


def _paint_arrow(painter: QtGui.QPainter, start: np.ndarray, end: np.ndarray, colour, width: float) -> None:
    length = float(np.hypot(*(end - start)))
    if length < 1:
        return
    unit = (end - start) / length
    head = min(length * 0.45, 5.0 + 2.5 * width)
    side = np.array([-unit[1], unit[0]]) * head * 0.45
    base = end - unit * head
    pen = QtGui.QPen(QtGui.QColor(*colour), width)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawLine(QtCore.QPointF(*start), QtCore.QPointF(*(base + unit * 0.5)))
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QColor(*colour))
    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*end), QtCore.QPointF(*(base + side)),
                                         QtCore.QPointF(*(base - side))]))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)


def paint_vectors(painter: QtGui.QPainter, settings: LatticeSettings, transform: QtGui.QTransform,
                  scale: float = 1.0) -> None:
    """V1 (red) and V2 (blue) from the centre, as arrows."""
    centre = np.array([settings.x, settings.y])
    v1, v2 = settings.vectors_xy()
    start = _mapped(transform, centre)
    for vector, colour in ((v1, V1_COLOUR), (v2, V2_COLOUR)):
        _paint_arrow(painter, start, _mapped(transform, centre + vector), colour, 2.0 * scale)


def paint_lattice(painter: QtGui.QPainter, settings: LatticeSettings, geometry: LatticeGeometry,
                  transform: QtGui.QTransform, frame: QtCore.QRectF, scale: float = 1.0) -> None:
    """Draw a lattice in pixels (``painter`` without transform): its points mapped by ``transform`` (axis units →
    pixels), cut at ``frame`` (the image); ``scale``: pixels of the picture per pixel of the screen (line widths)."""
    if not settings.shown:
        return
    painter.save()
    painter.setClipRect(frame)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    colour = QtGui.QColor(*settings.colour)
    width = settings.width * scale
    pen = QtGui.QPen(colour, width)
    pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    if settings.rows:  # (under the sites; each peak's rows in its colour, a dark edge seen on any image)
        for row_colour, segments in geometry.rows:
            if not len(segments):
                continue
            points = _mapped(transform, segments.reshape(-1, 2))
            path = pg.arrayToQPath(points[:, 0], points[:, 1], connect="pairs")
            for row_pen in (QtGui.QPen(QtGui.QColor(0, 0, 0, 150), width + 1.5 * scale),
                            QtGui.QPen(QtGui.QColor(*row_colour), width)):
                row_pen.setCapStyle(QtCore.Qt.PenCapStyle.FlatCap)
                painter.setPen(row_pen)
                painter.drawPath(path)
    if settings.lines and len(geometry.segments):
        points = _mapped(transform, geometry.segments.reshape(-1, 2))
        painter.setPen(pen)
        painter.drawPath(pg.arrayToQPath(points[:, 0], points[:, 1], connect="pairs"))
    sites = _mapped(transform, geometry.sites) if len(geometry.sites) else np.zeros((0, 2))
    if len(sites):
        reach = frame.adjusted(-60, -60, 60, 60)
        inside = ((sites[:, 0] >= reach.left()) & (sites[:, 0] <= reach.right())
                  & (sites[:, 1] >= reach.top()) & (sites[:, 1] <= reach.bottom()))
        sites = sites[inside]
    if settings.circles and len(sites):
        radius = settings.circle_size * settings.nearest() / 2
        rx = math.hypot(transform.m11(), transform.m12()) * radius  # (axes in one unit: a circle; else an ellipse)
        ry = math.hypot(transform.m21(), transform.m22()) * radius
        if max(rx, ry) >= 1.5:
            painter.setPen(pen)
            for x, y in sites:
                painter.drawEllipse(QtCore.QPointF(x, y), rx, ry)
    if settings.dots and len(sites):
        dot = QtGui.QPen(colour, max(2.5, 1.6 * width))
        dot.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        painter.setPen(dot)
        painter.drawPoints(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in sites]))
    if settings.cell:
        v1, v2 = settings.vectors_xy()
        centre = np.array([settings.x, settings.y])
        corners = _mapped(transform, np.array([centre, centre + v1, centre + v1 + v2, centre + v2]))
        cell_pen = QtGui.QPen(colour, 1.5 * width, QtCore.Qt.PenStyle.DashLine)
        painter.setPen(cell_pen)
        painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in corners]))
    if settings.vectors:
        paint_vectors(painter, settings, transform, scale)
    painter.restore()


def picture_transform(extent: tuple[float, float, float, float], rect: QtCore.QRectF) -> QtGui.QTransform:
    """Axis units → the pixels of a picture of the map drawn in ``rect`` (its first row on top: Y points up)."""
    x0, y0, w, h = extent
    sx, sy = rect.width() / (w or 1.0), rect.height() / (h or 1.0)
    return QtGui.QTransform(sx, 0.0, 0.0, -sy, rect.x() - x0 * sx, rect.y() + (y0 + h) * sy)


# ------------------------------------------------------------------------------------------------- on the screen
class LatticeItem(pg.GraphicsObject):
    """One lattice on a map (an item of its view, in the map's units).  While edited (its window open) it can be
    dragged by any of its circles, dots or lines (:attr:`dragged`)."""

    dragged = QtCore.Signal(object)          # the item: its centre moved by a drag
    drag_finished = QtCore.Signal(object)

    def __init__(self, plot, settings: LatticeSettings):
        super().__init__()
        self.plot = plot
        self.settings = settings
        self.editing = False
        self._geometry: LatticeGeometry | None = None
        self._key = None
        self._drag_from: tuple[float, float] | None = None
        self.setZValue(Z_VALUE)
        self.setAcceptHoverEvents(True)

    def geometry(self) -> LatticeGeometry:
        key = (dataclasses.astuple(self.settings), tuple(self.plot.extent))
        if key != self._key:
            self._geometry, self._key = lattice_geometry(self.settings, self.plot.extent), key
        return self._geometry

    def set_settings(self, settings: LatticeSettings) -> None:
        self.settings = settings
        self.update()

    def _drawable(self) -> bool:
        return self.plot.data is not None and not any(getattr(self.plot, "_log", (False, False)))

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        if self.plot.data is None:  # (no image yet: its frame is not known)
            return QtCore.QRectF()
        x0, y0, w, h = self.plot.extent
        return QtCore.QRectF(x0, y0, w, h)

    def paint(self, painter, *_args) -> None:
        if not self._drawable():
            return
        transform = painter.transform()  # (the map's units to pixels, as the scale bar's)
        x0, y0, w, h = self.plot.extent
        frame = transform.mapRect(QtCore.QRectF(x0, y0, w, h)).normalized()
        painter.save()
        painter.resetTransform()
        paint_lattice(painter, self.settings, self.geometry(), transform, frame)
        painter.restore()

    # -- dragged
    def near(self, pos: QtCore.QPointF) -> bool:
        """A point of the view (axis units) on the lattice: in a circle, on a dot or a line, or at the centre."""
        if not self.settings.shown or not self._drawable():
            return False
        try:
            sx, sy = self.plot.plot.vb.viewPixelSize()  # (axis units per pixel)
        except Exception:  # noqa: BLE001 (not laid out yet)
            return False
        if not sx or not sy:
            return False
        point = np.array([pos.x(), pos.y()])
        geometry = self.geometry()
        if math.hypot((point[0] - self.settings.x) / sx, (point[1] - self.settings.y) / sy) <= GRAB_PIXELS + 4:
            return True
        if len(geometry.sites):
            dx, dy = (geometry.sites[:, 0] - point[0]) / sx, (geometry.sites[:, 1] - point[1]) / sy
            distance = float(np.min(np.hypot(dx, dy)))
            radius = self.settings.circle_size * self.settings.nearest() / 2 / min(sx, sy) if self.settings.circles \
                else 0.0
            if distance <= max(GRAB_PIXELS, radius):
                return True
        if self.settings.lines and len(geometry.segments):
            start, end = geometry.segments[:, 0] / (sx, sy), geometry.segments[:, 1] / (sx, sy)
            p = point / (sx, sy)
            along = end - start
            length = np.einsum("ij,ij->i", along, along)
            with np.errstate(invalid="ignore", divide="ignore"):
                t = np.clip(np.einsum("ij,ij->i", p - start, along) / np.where(length > 0, length, 1), 0, 1)
            closest = start + along * t[:, None]
            if float(np.min(np.hypot(*(closest - p).T))) <= GRAB_PIXELS:
                return True
        return False

    def hoverEvent(self, event) -> None:  # noqa: N802 (pyqtgraph's name)
        if self.editing and not event.isExit() and self.near(event.pos()):
            event.acceptDrags(QtCore.Qt.MouseButton.LeftButton)
            self.setCursor(QtCore.Qt.CursorShape.SizeAllCursor)
        else:
            self.unsetCursor()

    def mouseDragEvent(self, event) -> None:  # noqa: N802 (pyqtgraph's name)
        if not self.editing or event.button() != QtCore.Qt.MouseButton.LeftButton:
            event.ignore()
            return
        if event.isStart():
            if not self.near(event.buttonDownPos()):
                event.ignore()  # (the view pans)
                return
            self._drag_from = (self.settings.x, self.settings.y)
        if self._drag_from is None:
            event.ignore()
            return
        event.accept()
        delta = event.pos() - event.buttonDownPos()
        self.settings.x, self.settings.y = self._drag_from[0] + delta.x(), self._drag_from[1] + delta.y()
        self.update()
        self.dragged.emit(self)
        if event.isFinish():
            self._drag_from = None
            self.drag_finished.emit(self)


class _EditVectors(pg.GraphicsObject):
    """V1 and V2 of the lattice edited, from its centre to its handles (left out of copies)."""

    def __init__(self, item: LatticeItem):
        super().__init__()
        self.item = item
        self.setZValue(HANDLE_Z - 1)
        self.setData(HIDDEN_IN_COPIES, True)

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        return self.item.boundingRect()

    def paint(self, painter, *_args) -> None:
        if not self.item._drawable() or self.item.settings.vectors:  # (drawn by the lattice itself)
            return
        transform = painter.transform()
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        paint_vectors(painter, self.item.settings, transform)
        painter.restore()


# ---------------------------------------------------------------------------------------------- the lattices of a map
class LatticeLayers(QtCore.QObject):
    """The lattices of a map (``plot.lattices``): drawn on it, kept with its window (:meth:`to_state`), drawn on its
    pictures (:meth:`paint`); the one edited has its handles (:meth:`edit`)."""

    changed = QtCore.Signal()  # a lattice changed by hand (dragged, a handle moved)

    def __init__(self, plot):
        super().__init__()
        self.plot = plot
        self.items: list[LatticeItem] = []
        self.edited: LatticeItem | None = None
        self._handles: list[pg.TargetItem] = []
        self._vectors: _EditVectors | None = None
        self._busy = False

    # -- the lattices
    def new_settings(self) -> LatticeSettings:
        """A new lattice for this map: hexagonal, at its centre, about twelve sites across it, in the next colour."""
        x0, y0, w, h = self.plot.extent
        size = abs(w) / 12 if w else 1.0
        exponent = math.floor(math.log10(size)) if size > 0 else 0
        size = round(size / 10 ** exponent, 1) * 10 ** exponent  # (two significant digits)
        colour = COLOURS[len(self.items) % len(COLOURS)]
        return LatticeSettings(a=size, b=size, x=x0 + w / 2, y=y0 + h / 2, colour=colour)

    def add(self, settings: LatticeSettings | None = None) -> LatticeItem:
        item = LatticeItem(self.plot, (settings or self.new_settings()).checked())
        item.dragged.connect(self._dragged)
        item.drag_finished.connect(self._drag_finished)
        self.plot.plot.vb.addItem(item, ignoreBounds=True)
        self.items.append(item)
        return item

    def remove(self, item: LatticeItem) -> None:
        if item is self.edited:
            self.edit(None)
        if item in self.items:
            self.items.remove(item)
            try:
                if item.scene() is not None:
                    self.plot.plot.vb.removeItem(item)
            except RuntimeError:  # (the map was closed)
                pass

    def clear(self) -> None:
        for item in list(self.items):
            self.remove(item)

    def drawn(self) -> bool:
        """A lattice shows on the map (to draw on its pictures)."""
        return any(item.settings.shown for item in self.items)

    def changed_by_hand(self, item: LatticeItem) -> None:
        """``item`` changed (a value in the window, a drag): drawn again, its handles there."""
        item.update()
        if item is self.edited:
            self._place_handles()

    # -- kept with the window
    def to_state(self) -> dict | None:
        """The lattices as JSON-compatible values, with the frame of the image they were put on (None: none)."""
        if not self.items:
            return None
        return {"frame": [float(v) for v in self.plot.extent], "lattices": [i.settings.to_dict() for i in self.items]}

    def set_state(self, state) -> None:
        """The lattices of a saved window — only on the same frame (a zoom or another calibration of the image: the
        lattice would no more be where it was on its atoms)."""
        self.clear()
        if not isinstance(state, dict) or not isinstance(state.get("lattices"), list):
            return
        frame = state.get("frame")
        extent = tuple(float(v) for v in self.plot.extent)
        try:
            same = len(frame) == 4 and np.allclose([float(v) for v in frame], extent, rtol=0,
                                                   atol=1e-6 * max(abs(extent[2]), abs(extent[3]), 1e-300))
        except (TypeError, ValueError):
            same = False
        if not same:
            return
        for data in state["lattices"]:
            if isinstance(data, dict):
                self.add(LatticeSettings.from_dict(data))

    # -- on the pictures of the map
    def paint(self, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The lattices shown over the map drawn in ``rect`` (painter units; Edit ▸ Copy, Save As, Copy Enhanced
        Metafile: the map alone); ``scale``: pixels of the picture per pixel of the screen."""
        extent = tuple(self.plot.extent)
        if extent[2] == 0 or extent[3] == 0:
            return
        transform = picture_transform(extent, rect)
        for item in self.items:
            if item.settings.shown:
                paint_lattice(painter, item.settings, item.geometry(), transform, rect, scale)

    # -- edited: its handles
    def edit(self, item: LatticeItem | None) -> None:
        """``item`` edited (its handles, dragged by its lines) — None: none (the window closed)."""
        box = self.plot.plot.vb
        for handle in [*self._handles, self._vectors]:
            if handle is not None:
                try:
                    if handle.scene() is not None:
                        box.removeItem(handle)
                except RuntimeError:
                    pass
        self._handles, self._vectors = [], None
        for other in self.items:
            other.editing = False
            other.unsetCursor()
        self.edited = item
        if item is None:
            return
        item.editing = True
        tips = (("centre", (255, 255, 255), "o", "The centre of the lattice: drag it to move the lattice"),
                ("v1", V1_COLOUR, "s", "V1: drag it to set the lattice constant and turn the lattice"),
                ("v2", V2_COLOUR, "s", "V2: drag it to set the second vector (its length, its direction)"))
        for name, colour, symbol, tip in tips:
            handle = pg.TargetItem(pos=(0, 0), size=13 if name == "centre" else 11, symbol=symbol,
                                   pen=pg.mkPen((0, 0, 0), width=2), brush=pg.mkBrush(*colour, 210),
                                   hoverPen=pg.mkPen((255, 140, 0), width=3))
            handle.setZValue(HANDLE_Z)
            handle.setToolTip(tip)
            handle.setData(HIDDEN_IN_COPIES, True)
            handle.handle_name = name
            handle.sigPositionChanged.connect(self._handle_moved)
            handle.sigPositionChangeFinished.connect(self._handle_let_go)
            box.addItem(handle, ignoreBounds=True)
            self._handles.append(handle)
        self._vectors = _EditVectors(item)
        box.addItem(self._vectors, ignoreBounds=True)
        self._place_handles()

    def handle(self, name: str) -> pg.TargetItem | None:
        return next((h for h in self._handles if h.handle_name == name), None)

    def _place_handles(self) -> None:
        item = self.edited
        if item is None or not self._handles:
            return
        s = item.settings
        v1, v2 = s.vectors_xy()
        centre = np.array([s.x, s.y])
        self._busy = True
        try:
            for handle, point in zip(self._handles, (centre, centre + v1, centre + v2)):
                handle.setPos(*self.plot.to_view(float(point[0]), float(point[1])))
                handle.setVisible(s.shown)
        finally:
            self._busy = False
        if self._vectors is not None:
            self._vectors.update()

    def _handle_moved(self, handle) -> None:
        if self._busy or self.edited is None:
            return
        x, y = self.plot._from_view(handle.pos().x(), handle.pos().y())
        self.set_point(handle.handle_name, x, y)

    def _handle_let_go(self, handle) -> None:
        if self.edited is None:
            return
        s = self.edited.settings
        if s.look != "none":
            x, y = self.plot._from_view(handle.pos().x(), handle.pos().y())
            found = self.find(x, y, s.look, s.look_radius)
            if found is not None:
                self.set_point(handle.handle_name, *found)
        self._place_handles()  # (on the lattice: a rectangular lattice's V2 along its own direction)

    def set_point(self, name: str, x: float, y: float) -> None:
        """The point ``name`` of the lattice edited — "centre", "v1" (the tip of V1), "v2" — at (``x``, ``y``):
        the lattice follows (V1: its constant and direction; V2: its second vector, as its kind allows)."""
        item = self.edited
        if item is None:
            return
        s = item.settings
        if name == "centre":
            s.x, s.y = x, y
        else:
            vector = np.array([x - s.x, y - s.y])
            length = float(np.hypot(*vector))
            if length <= 0:
                return
            direction = math.degrees(math.atan2(vector[1], vector[0]))
            if name == "v1":
                old_v2 = s.rotation + s.gamma  # (oblique: V2 stays where it is)
                s.a, s.rotation = length, direction
                if s.kind == "oblique":
                    s.gamma = old_v2 - direction
            elif s.kind in EQUAL_SIDES:  # (V2 as V1: the lattice turned and resized)
                s.a, s.rotation = length, direction - s.angle()
            elif s.kind == "oblique":
                s.b, s.gamma = length, direction - s.rotation
            else:  # rectangular, centred rectangular: |V2| along its direction (perpendicular to V1)
                turn = math.radians(s.rotation + s.angle())
                along = float(vector[0] * math.cos(turn) + vector[1] * math.sin(turn))
                if along > 0:
                    s.b = along
            s.material = ""
            s.checked()
        item.update()
        self._place_handles()
        self.changed.emit()

    def find(self, x: float, y: float, look: str, radius: int) -> tuple[float, float] | None:
        """The highest or lowest point of the map near (``x``, ``y``) (axis units), as :func:`find_extremum`."""
        data = self.plot.data
        if data is None:
            return None
        row, col = self.plot.pixel_coordinates(QtCore.QPointF(x, y))
        found = find_extremum(np.asarray(data), row, col, look, radius)
        if found is None:
            return None
        point = self.plot.axis_position(*found)
        return point.x(), point.y()

    def _dragged(self, item: LatticeItem) -> None:
        if item is self.edited:
            self._place_handles()
        self.changed.emit()

    def _drag_finished(self, item: LatticeItem) -> None:
        s = item.settings
        if s.look != "none" and item is self.edited:
            found = self.find(s.x, s.y, s.look, s.look_radius)
            if found is not None:
                self.set_point("centre", *found)
                return
        self.changed.emit()


# --------------------------------------------------------------------------------------------------------- the window
def _colour_icon(colour, size: int = 16) -> QtGui.QIcon:
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtGui.QColor(*colour))
    painter = QtGui.QPainter(pixmap)
    painter.setPen(QtGui.QColor(90, 90, 90))
    painter.drawRect(0, 0, size - 1, size - 1)
    painter.end()
    return QtGui.QIcon(pixmap)


class LatticeDialog(QtWidgets.QDialog):
    """Process ▸ Lattice: the lattices of an image (``plot``: its map) — the one chosen edited: its kind (or a
    material), vectors, rotation, centre, how many sites and how it is drawn, Find; it is dragged and resized on the
    image meanwhile (:class:`LatticeLayers`).  Not modal; closing it keeps the lattices on the image."""

    def __init__(self, plot, parent: QtWidgets.QWidget | None = None, title: str = ""):
        super().__init__(parent)
        self.plot = plot
        self.layers: LatticeLayers = plot.lattices
        self._busy = False
        self.setWindowTitle(f"Lattice — {title}" if title else "Lattice")
        unit = plot.labels["x"][1] or ""
        x0, y0, w, h = plot.extent
        self.factor, self.unit = prefixed_unit(abs(w), unit) if unit else (1.0, "")
        si_factor, si = parse_unit(unit) if unit else (1.0, "")
        self.metres = si_factor if si == "m" else None  # (axis units in metres; None: not lengths, no materials)
        shown = abs(w) / self.factor if self.factor else abs(w)
        # (lattice constants far smaller than the image too: Au(111) on a 150 nm image is 0.2884 nm)
        decimals = max(4, min(6, 4 - int(math.floor(math.log10(shown))) if shown > 0 else 4))
        step = 10.0 ** (math.floor(math.log10(shown)) - 3) if shown > 0 else 0.01
        self._decimals = decimals

        def length_spin(tip: str) -> QtWidgets.QDoubleSpinBox:
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(-1e9, 1e9)
            spin.setSingleStep(step)
            spin.setSuffix(f" {self.unit}" if self.unit else "")
            spin.setToolTip(tip)
            spin.setKeyboardTracking(False)
            return spin

        def angle_spin(tip: str, low: float = -180.0, high: float = 180.0) -> QtWidgets.QDoubleSpinBox:
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(2)
            spin.setRange(low, high)
            spin.setSingleStep(0.5)
            spin.setSuffix(" °")
            spin.setWrapping(True)
            spin.setToolTip(tip)
            spin.setKeyboardTracking(False)
            return spin

        # ---- the lattices of the image
        self.combo_layer = QtWidgets.QComboBox()
        self.combo_layer.setToolTip("The lattice to change (an image can have several: Add)")
        self.btn_add = QtWidgets.QPushButton("Add")
        self.btn_add.setToolTip("One more lattice on the image (e.g. a substrate and its overlayer), in another colour")
        self.btn_remove = QtWidgets.QPushButton("Remove")
        self.btn_remove.setToolTip("Take the lattice chosen off the image")
        layer_row = QtWidgets.QHBoxLayout()
        layer_row.addWidget(QtWidgets.QLabel("Lattice:"))
        layer_row.addWidget(self.combo_layer, 1)
        layer_row.addWidget(self.btn_add)
        layer_row.addWidget(self.btn_remove)

        # ---- the lattice
        self.combo_material = QtWidgets.QComboBox()
        self.combo_material.addItem("— (your own values)", "")
        for name, kind, a, b in MATERIALS:
            self.combo_material.addItem(name, name)
            index = self.combo_material.count() - 1
            text = f"{KINDS[kind].split(' (')[0]}, a = {a * 1e10:.3g} Å" + (f", b = {b * 1e10:.3g} Å" if b else "")
            self.combo_material.setItemData(index, text, QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_material.setToolTip("The kind and the lattice constant of a material (its surface lattice); the "
                                       "rotation and the centre stay" if self.metres is not None else
                                       "Materials: only on an image whose X and Y are lengths")
        self.combo_material.setEnabled(self.metres is not None)
        self.combo_kind = QtWidgets.QComboBox()
        for key, name in KINDS.items():
            self.combo_kind.addItem(name, key)
        self.combo_kind.setToolTip("Hexagonal (triangular); Oblique: two vectors of your own (any 2D lattice); "
                                   "Honeycomb: graphene, h-BN; Kagome")
        self.spin_a = length_spin("|V1|: the lattice constant (drag the red handle on the image)")
        self.spin_b = length_spin("|V2| (drag the blue handle): a rectangular or oblique lattice's second constant")
        self.spin_gamma = angle_spin("The angle from V1 to V2 (an oblique lattice; the others: their own)")
        self.spin_rotation = angle_spin("The direction of V1, counter-clockwise from +X (drag the red handle)")
        self.spin_x = length_spin("X of the centre (a site of the lattice; drag the lattice or its centre)")
        self.spin_y = length_spin("Y of the centre")
        self.btn_centre = QtWidgets.QPushButton("Centre on image")
        self.btn_centre.setToolTip("The centre of the lattice on the centre of the image")
        form = QtWidgets.QGridLayout()
        rows = (("Material:", self.combo_material, None, None),
                ("Type:", self.combo_kind, None, None),
                ("a (V1):", self.spin_a, "Rotation:", self.spin_rotation),
                ("b (V2):", self.spin_b, "Angle V1–V2:", self.spin_gamma),
                ("Centre X:", self.spin_x, "Centre Y:", self.spin_y))
        for row, (text, widget, text2, widget2) in enumerate(rows):
            form.addWidget(QtWidgets.QLabel(text), row, 0)
            if widget2 is None:
                form.addWidget(widget, row, 1, 1, 3)
            else:
                form.addWidget(widget, row, 1)
                form.addWidget(QtWidgets.QLabel(text2), row, 2)
                form.addWidget(widget2, row, 3)
        form.addWidget(self.btn_centre, len(rows), 3)
        lattice_box = QtWidgets.QGroupBox("Lattice")
        lattice_box.setLayout(form)

        # ---- how it is drawn
        self.radio_cells = QtWidgets.QRadioButton("Sites from the centre:")
        self.radio_cells.setToolTip("The sites along each vector on both sides of the centre")
        self.spin_cells = QtWidgets.QSpinBox()
        self.spin_cells.setRange(0, 200)
        self.spin_cells.setKeyboardTracking(False)
        self.radio_whole = QtWidgets.QRadioButton("Whole image")
        self.radio_whole.setToolTip("The lattice over the whole image")
        self.check_circles = QtWidgets.QCheckBox("Circles,")
        self.check_circles.setToolTip("A circle around each site")
        self.spin_circle = QtWidgets.QSpinBox()
        self.spin_circle.setRange(5, 300)
        self.spin_circle.setSuffix(" %")
        self.spin_circle.setToolTip("The diameter of the circles, in % of the nearest-neighbour distance (100 %: "
                                    "touching)")
        self.spin_circle.setKeyboardTracking(False)
        self.check_dots = QtWidgets.QCheckBox("Dots")
        self.check_dots.setToolTip("A dot on each site")
        self.check_lines = QtWidgets.QCheckBox("Lines")
        self.check_lines.setToolTip("The net of V1 and V2 (a hexagonal lattice: its triangles); honeycomb and kagome: "
                                    "the bonds between nearest neighbours")
        self.check_cell = QtWidgets.QCheckBox("Unit cell")
        self.check_cell.setToolTip("The cell of V1 and V2 at the centre (dashed)")
        self.check_vectors = QtWidgets.QCheckBox("Vectors")
        self.check_vectors.setToolTip("V1 (red) and V2 (blue) from the centre, also in copies (while this window is "
                                      "open they show anyway)")
        self.check_rows = QtWidgets.QCheckBox("Bragg rows")
        self.check_rows.setToolTip("The rows of atoms of each Bragg peak the lattice was made from (2D FFT ▸ Snap "
                                   "lattice), in the colour of its circle there: perpendicular to the peak, its period "
                                   "λ apart")
        self.rows_info = QtWidgets.QLabel()  # (the periods of the Bragg rows, in their colours)
        self.rows_info.setWordWrap(True)
        self.rows_info.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.check_shown = QtWidgets.QCheckBox("Show")
        self.check_shown.setToolTip("The lattice on the image (unticked: hidden, not removed)")
        self.btn_colour = QtWidgets.QToolButton()
        self.btn_colour.setToolTip("The colour of the lattice: choose any")
        self.colour_buttons = []
        for colour in COLOURS:
            button = QtWidgets.QToolButton()
            button.setIcon(_colour_icon(colour, 12))
            button.setAutoRaise(True)
            button.setToolTip("This colour")
            button.clicked.connect(lambda _=False, c=colour: self._set_colour(c))
            self.colour_buttons.append(button)
        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(0.3, 10.0)
        self.spin_width.setSingleStep(0.5)
        self.spin_width.setDecimals(1)
        self.spin_width.setSuffix(" px")
        self.spin_width.setToolTip("The width of the lines and circles")
        self.spin_width.setKeyboardTracking(False)
        draw = QtWidgets.QGridLayout()
        size_row = QtWidgets.QHBoxLayout()
        for widget in (self.radio_cells, self.spin_cells, self.radio_whole):
            size_row.addWidget(widget)
        size_row.addStretch(1)
        draw.addLayout(size_row, 0, 0, 1, 2)
        shapes = QtWidgets.QHBoxLayout()
        for widget in (self.check_circles, self.spin_circle, self.check_dots, self.check_lines, self.check_cell,
                       self.check_vectors, self.check_rows):
            shapes.addWidget(widget)
        shapes.addStretch(1)
        draw.addLayout(shapes, 1, 0, 1, 2)
        draw.addWidget(self.rows_info, 3, 0, 1, 2)
        colours = QtWidgets.QHBoxLayout()
        colours.addWidget(QtWidgets.QLabel("Colour:"))
        colours.addWidget(self.btn_colour)
        for button in self.colour_buttons:
            colours.addWidget(button)
        colours.addSpacing(8)
        colours.addWidget(QtWidgets.QLabel("Width:"))
        colours.addWidget(self.spin_width)
        colours.addStretch(1)
        colours.addWidget(self.check_shown)
        draw.addLayout(colours, 2, 0, 1, 2)
        draw_box = QtWidgets.QGroupBox("Draw")
        draw_box.setLayout(draw)

        # ---- by hand
        self.combo_look = QtWidgets.QComboBox()
        for key, name in LOOKS.items():
            self.combo_look.addItem(name, key)
        self.combo_look.setToolTip("Find: a handle let go (or the lattice dropped) is held on the "
                                   "highest (Maximum) or lowest (Minimum) point of the image near it — e.g. on an atom")
        self.spin_look = QtWidgets.QSpinBox()
        self.spin_look.setRange(1, 50)
        self.spin_look.setSuffix(" px")
        self.spin_look.setToolTip("How far from where it is let go (pixels of the image)")
        find_row = QtWidgets.QHBoxLayout()
        find_row.addWidget(QtWidgets.QLabel("Find:"))
        find_row.addWidget(self.combo_look)
        find_row.addWidget(QtWidgets.QLabel("within"))
        find_row.addWidget(self.spin_look)
        find_row.addStretch(1)
        hint = QtWidgets.QLabel("On the image: drag the lattice by a circle, dot or line; the white handle moves it, "
                                "the red one (V1) sets the lattice constant and turns it, the blue one (V2) the "
                                "second vector.  Alt + arrow keys: move it by a pixel (with Shift: ten).")
        hint.setWordWrap(True)
        hand_box = QtWidgets.QGroupBox("By hand")
        hand = QtWidgets.QVBoxLayout(hand_box)
        hand.addLayout(find_row)
        hand.addWidget(hint)

        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(layer_row)
        layout.addWidget(lattice_box)
        layout.addWidget(draw_box)
        layout.addWidget(hand_box)
        layout.addWidget(self.info)
        layout.addWidget(buttons)

        # Alt + arrow keys: the lattice moved by a pixel of the image (with Shift: ten), as WSxM's
        for key, (dx, dy) in (("Left", (-1, 0)), ("Right", (1, 0)), ("Up", (0, 1)), ("Down", (0, -1))):
            for modifiers, steps in (("Alt+", 1), ("Alt+Shift+", 10)):
                shortcut = QtGui.QShortcut(QtGui.QKeySequence(modifiers + key), self)
                shortcut.activated.connect(lambda dx=dx, dy=dy, n=steps: self.nudge(dx * n, dy * n))

        if not self.layers.items:  # (the first lattice of the image: hexagonal, at its centre)
            self.layers.add()
        self._fill_layers(len(self.layers.items) - 1)
        self.combo_layer.currentIndexChanged.connect(self._layer_chosen)
        self.btn_add.clicked.connect(self.add_lattice)
        self.btn_remove.clicked.connect(self.remove_lattice)
        self.combo_material.activated.connect(self._material_chosen)
        self.btn_centre.clicked.connect(self.centre_on_image)
        self.btn_colour.clicked.connect(self._choose_colour)
        for widget in (self.combo_kind, self.combo_look):
            widget.currentIndexChanged.connect(self._changed)
        for widget in (self.spin_a, self.spin_b, self.spin_gamma, self.spin_rotation, self.spin_x, self.spin_y,
                       self.spin_cells, self.spin_circle, self.spin_width, self.spin_look):
            widget.valueChanged.connect(self._changed)
        for widget in (self.radio_cells, self.radio_whole, self.check_circles, self.check_dots, self.check_lines,
                       self.check_cell, self.check_vectors, self.check_rows, self.check_shown):
            widget.toggled.connect(self._changed)
        self.layers.changed.connect(self._show)
        self._chosen_item()

    # ---------------------------------------------------------------------------------------------- the lattices
    def item(self) -> LatticeItem | None:
        index = self.combo_layer.currentIndex()
        return self.layers.items[index] if 0 <= index < len(self.layers.items) else None

    def _fill_layers(self, current: int) -> None:
        busy, self._busy = self._busy, True
        self.combo_layer.clear()
        for k, item in enumerate(self.layers.items, start=1):
            self.combo_layer.addItem(_colour_icon(item.settings.colour), f"{k}: {KINDS[item.settings.kind]}")
        self.combo_layer.setCurrentIndex(min(max(current, 0), self.combo_layer.count() - 1))
        self._busy = busy
        self.btn_remove.setEnabled(bool(self.layers.items))

    def _layer_chosen(self, _index: int) -> None:
        if not self._busy:
            self._chosen_item()

    def _chosen_item(self) -> None:
        """The lattice chosen edited (its handles on the image), its values shown."""
        item = self.item()
        self.layers.edit(item)
        for box in self.findChildren(QtWidgets.QGroupBox):
            box.setEnabled(item is not None)
        self._show()

    def add_lattice(self) -> LatticeItem:
        """One more lattice on the image (Add), chosen."""
        item = self.layers.add()
        self._fill_layers(len(self.layers.items) - 1)
        self._chosen_item()
        return item

    def remove_lattice(self) -> None:
        """The lattice chosen off the image (Remove)."""
        item = self.item()
        if item is None:
            return
        index = self.layers.items.index(item)
        self.layers.remove(item)
        self._fill_layers(index - 1 if index > 0 else 0)
        self._chosen_item()

    # ---------------------------------------------------------------------------------------------- its values
    def _show(self) -> None:
        """The values of the lattice chosen in the window (after a change by hand on the image too)."""
        item = self.item()
        if item is None:
            self.info.setText("No lattice on this image: Add one.")
            return
        s = item.settings
        busy, self._busy = self._busy, True
        try:
            index = self.combo_material.findData(s.material)
            self.combo_material.setCurrentIndex(max(0, index))
            self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(s.kind)))
            self.spin_a.setValue(s.a / self.factor)
            self.spin_b.setValue(s.second() / self.factor)
            self.spin_b.setEnabled(s.kind not in EQUAL_SIDES)
            self.spin_gamma.setValue(((s.angle() + 180.0) % 360.0) - 180.0)
            self.spin_gamma.setEnabled(s.kind == "oblique")
            self.spin_rotation.setValue(s.rotation)
            self.spin_x.setValue(s.x / self.factor)
            self.spin_y.setValue(s.y / self.factor)
            self.radio_whole.setChecked(s.whole)
            self.radio_cells.setChecked(not s.whole)
            self.spin_cells.setValue(s.cells)
            self.spin_cells.setEnabled(not s.whole)
            self.check_circles.setChecked(s.circles)
            self.spin_circle.setValue(round(s.circle_size * 100))
            self.spin_circle.setEnabled(s.circles)
            self.check_dots.setChecked(s.dots)
            self.check_lines.setChecked(s.lines)
            self.check_cell.setChecked(s.cell)
            self.check_vectors.setChecked(s.vectors)
            self.check_rows.setChecked(s.rows)
            self.check_rows.setVisible(bool(s.bragg))
            self.check_shown.setChecked(s.shown)
            self.btn_colour.setIcon(_colour_icon(s.colour))
            self.spin_width.setValue(s.width)
            self.combo_look.setCurrentIndex(max(0, self.combo_look.findData(s.look)))
            self.spin_look.setValue(s.look_radius)
            self.spin_look.setEnabled(s.look != "none")
            index = self.layers.items.index(item)
            self.combo_layer.setItemText(index, f"{index + 1}: {KINDS[s.kind]}")
            self.combo_layer.setItemIcon(index, _colour_icon(s.colour))
        finally:
            self._busy = busy
        self.info.setText(self.info_text(s))
        self.rows_info.setText(self.rows_text(s))
        self.rows_info.setVisible(bool(s.bragg))

    def rows_text(self, s: LatticeSettings) -> str:
        """The Bragg rows of the lattice (rich text): each peak's colour and the distance between its rows, λ = 1/|k|
        — as the lattice is now (resized: they follow)."""
        parts = []
        for k, colour in s.bragg_vectors():
            size = float(np.hypot(*k))
            if size <= 0:
                continue
            swatch = f'<span style="background-color: rgb{tuple(colour)};">&nbsp;&nbsp;&nbsp;&nbsp;</span>'
            parts.append(f"{swatch}&nbsp;λ = {1.0 / size / self.factor:.4g} {self.unit}")
        return "Bragg rows: " + "&nbsp;&nbsp;&nbsp;".join(parts) if parts else ""

    def info_text(self, s: LatticeSettings) -> str:
        """The lattice in numbers: its nearest-neighbour distance, cell, density of sites."""
        unit = self.unit
        nearest = s.nearest() / self.factor
        area = s.cell_area() / self.factor ** 2
        text = f"Nearest neighbours: {nearest:.4g} {unit}   ·   unit cell: {area:.4g} {unit}²"
        if area > 0:
            text += f"   ·   {len(s.basis()) / area:.4g} sites per {unit}²"
        if s.kind not in EQUAL_SIDES:
            text += f"   ·   |V2| / |V1| = {s.second() / s.a:.4g}"
        geometry = self.item().geometry() if self.item() is not None else None
        if geometry is not None and geometry.too_dense:
            text += f"\nToo many sites to draw over the image (more than {MAX_SITES}): fewer sites or a larger a."
        return text

    def _changed(self, *_args) -> None:
        """A value changed in the window: the lattice chosen follows."""
        item = self.item()
        if self._busy or item is None:
            return
        s = item.settings
        before = (s.kind, s.a, s.b)

        def length(spin: QtWidgets.QDoubleSpinBox, value: float) -> float:
            """``value`` (axis units) as typed in ``spin`` — unchanged unless it was changed there (its few decimals
            would round a material's exact constant)."""
            typed = spin.value()
            return typed * self.factor if abs(typed - value / self.factor) > 0.5 * 10 ** -self._decimals else value

        def angle(spin: QtWidgets.QDoubleSpinBox, value: float) -> float:
            return spin.value() if abs(spin.value() - value) > 0.005 else value

        s.kind = self.combo_kind.currentData()
        s.a = length(self.spin_a, s.a)
        if s.kind not in EQUAL_SIDES:
            if before[0] in EQUAL_SIDES and s.kind != before[0]:
                s.b = s.a  # (from a lattice of equal sides: V2 as V1 at first)
            else:
                s.b = length(self.spin_b, s.b)
        if s.kind == "oblique":
            s.gamma = angle(self.spin_gamma, s.gamma) if before[0] == "oblique" else FIXED_ANGLE.get(before[0],
                                                                                                   s.gamma)
        s.rotation = angle(self.spin_rotation, s.rotation)
        s.x, s.y = length(self.spin_x, s.x), length(self.spin_y, s.y)
        s.whole = self.radio_whole.isChecked()
        s.cells = self.spin_cells.value()
        s.circles = self.check_circles.isChecked()
        s.circle_size = self.spin_circle.value() / 100
        s.dots = self.check_dots.isChecked()
        s.lines = self.check_lines.isChecked()
        s.cell = self.check_cell.isChecked()
        s.vectors = self.check_vectors.isChecked()
        s.rows = self.check_rows.isChecked()
        s.shown = self.check_shown.isChecked()
        s.width = self.spin_width.value()
        s.look = self.combo_look.currentData()
        s.look_radius = self.spin_look.value()
        if (s.kind, s.a, s.b) != before:
            s.material = ""
        s.checked()
        self.layers.changed_by_hand(item)
        self._show()

    def _material_chosen(self, _index: int) -> None:
        item, name = self.item(), self.combo_material.currentData()
        material = next((m for m in MATERIALS if m[0] == name), None)
        if item is None or material is None or self.metres is None:
            return
        s = item.settings
        _name, kind, a, b = material
        s.kind, s.a = kind, a / self.metres
        s.b = (b if b is not None else a) / self.metres
        s.material = name
        s.checked()
        self.layers.changed_by_hand(item)
        self._show()

    def set_material(self, name: str) -> None:
        """A material of :data:`MATERIALS` for the lattice chosen (as chosen in its list)."""
        self.combo_material.setCurrentIndex(self.combo_material.findData(name))
        self._material_chosen(self.combo_material.currentIndex())

    def _set_colour(self, colour) -> None:
        item = self.item()
        if item is None:
            return
        item.settings.colour = tuple(int(v) for v in colour)
        self.layers.changed_by_hand(item)
        self._show()

    def _choose_colour(self) -> None:
        item = self.item()
        if item is None:
            return
        chosen = QtWidgets.QColorDialog.getColor(QtGui.QColor(*item.settings.colour), self, "Colour of the lattice")
        if chosen.isValid():
            self._set_colour((chosen.red(), chosen.green(), chosen.blue()))

    def centre_on_image(self) -> None:
        item = self.item()
        if item is None:
            return
        x0, y0, w, h = self.plot.extent
        item.settings.x, item.settings.y = x0 + w / 2, y0 + h / 2
        self.layers.changed_by_hand(item)
        self._show()

    def nudge(self, dx: int, dy: int) -> None:
        """The lattice chosen moved by (``dx``, ``dy``) pixels of the image (Alt + arrow keys; +Y: up)."""
        item, data = self.item(), self.plot.data
        if item is None or data is None:
            return
        rows, cols = np.shape(data)[:2]
        x0, y0, w, h = self.plot.extent
        item.settings.x += dx * w / max(cols, 1)
        item.settings.y += dy * h / max(rows, 1)
        self.layers.changed_by_hand(item)
        self._show()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        """Closed: the lattices stay on the image, without their handles."""
        if not getattr(self, "_ended", False):  # (once: Close, then the window deleted, may both come here)
            self._ended = True
            try:
                self.layers.changed.disconnect(self._show)
            except (RuntimeError, TypeError):
                pass
            try:
                self.layers.edit(None)
            except RuntimeError:  # (the image was closed)
                pass
        super().closeEvent(event)

    def reject(self) -> None:  # (Esc: as Close)
        self.close()
