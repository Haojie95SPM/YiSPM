# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The 2D FFT filter window (Image tool bar ▸ 2D FFT).

Four pictures: the image (top left), its Fourier transform (top right), the image after the filter
(bottom left) and, bottom right, a copy of the transform to measure on or to choose the frequencies on
(*Measure*, *Filter*; the same zoom), later the transform of the filtered image.  Every picture keeps its true
proportions, never stretched to its panel nor squared by force: an image those of its frame (also with points that
are not square, e.g. 512 × 256 over a square frame), a transform those of its k ranges; only a picture whose X and
Y are different quantities (the map of a line spectroscopy, a 1D FFT) shows each data point as a square, as the
map's own window does.  A transform (millions of points for a large image: padded to 4096 × 4096) is drawn in the
part in view, one value per screen pixel — the brightest of the points under it, so that no spot is lost at any
zoom —, its values computed once for the options chosen (Measure, Filter on or off: shown again at once).  The
status bar is one line (user's wish), k and the real-space period only — of the point measured, or (not measuring)
of the point under the mouse —, whatever is written in it the pictures never change size; a length under 1 nm is
written in Å (0.2125 nm: 2.125 Å; 2.2 nm stays), under 1 µm in nm (user's wish); the hints and the filters applied go
to the main window's status bar.  Over the transforms the mouse is the arrow, its tip on the point measured or
filtered (user's wish: not a cross).

* *Measure*: the k and the real-space period λ of the point under the mouse follow it in the status bar,
  white lines through the point and its mirror image, no other mark (*Calculate maximum when measuring*: a
  box of *Window size* pixels of the screen at ×1 — growing with the zoom, the same frequencies searched at any
  zoom; seen whatever the number of points of the transform (user's wish) — follows the mouse, the highest point of
  the modulus inside it — to a fraction of a pixel, not marked (user's wish) — is measured; the lines stay on the
  mouse); a click fixes the point, another click follows the mouse again.
* *Filter*: horizontal and vertical guide lines follow the mouse through the point and its mirror image — no box
  follows it (user's wish): an area appears once it is dragged, and stays as drawn, its outline only (nothing
  drawn inside, its mirror image dashed); a drag from the centre of a spot outwards (the first click is the centre)
  draws an area shaped by the *Window* (Rectangle: the box; every other window the ellipse in it — Ellipse
  fully, the others with their weight, 1 in the centre falling to the edge alike in every direction: a soft
  filter; 1D-FFT: bands; Shift: a square box, i.e. a circle), a click
  a small one; right-click (or *Filter* again) applies the areas: kept (*Pass*) or removed (*Cut*), each
  with its mirror image so that the filtered image stays real, and the filtered image appears bottom left.
  Filters can follow one another; *Undo Last Filter* removes the last one (with the last, the bottom
  pictures go).  The transforms themselves are of the image as it is (no window).
* *Dynamic pass* / *Dynamic cut* (user's wish: see how each feature of the transform looks in real space, without
  making windows): chosen, Filter is on at once; the filtered image (bottom left) follows the areas — while one is
  dragged (a few times a second: the filter computed again once the mouse pauses), when one is added or removed
  (Backspace) — after the filters applied before; the copy of the transform (bottom right) stays as it was, the areas
  being chosen on it.  The *Create Window* under the filtered image opens it as shown (its processing: the filters
  and these areas), the one under the transform its transform.  A right-click (user's wish) removes the areas — the
  one being dragged too — and the drawing starts again (Filter stays on; the filtered image: the filters applied
  before alone); *Filter* again keeps the filter (a pass or cut filter applied, as Pass / Cut).
* *Snap lattice* (user's wish: the FFT and Process ▸ Lattice together): the areas are drawn around Bragg peaks as
  for a filter, the peak in each one circled on the transforms (and its mirror image) **in a colour of its own**
  (:data:`PEAK_COLOURS`; a peak and its mirror image in two areas: one colour) with its **period in real space**
  (λ = 1/|k|); a right-click makes the **lattice of these peaks** (:mod:`yispm.processing.fft_lattice`: the
  peaks refined to the lattice's mean wave vector, the reciprocal basis fitted to all of them, the real-space vectors;
  an ideal kind — hexagonal, square, rectangular, centred rectangular — when it fits the measured lattice over the
  whole image, else oblique as measured; a site on the bright places of the lattice nearest the image's centre) and
  draws it, as Process ▸ Lattice does, over the image as it is (bottom left: the image before the FFT, not filtered),
  with the **rows of atoms of each peak in its colour** (user's wish: which peak is which rows; its *Bragg rows*,
  :meth:`bragg_peaks`); the *Create Window* under it opens that image with the lattice kept in its window
  (:meth:`lattice_window`: its units and frame, its Bragg rows), where Process ▸ Lattice moves it onto the atoms with
  its constants and rotation kept.  *Undo Last Filter* removes the lattice first; a filter applied after it removes
  it; *Follow*: made again from its areas on the new image.

*Window on the image* (user's wish): a window centred on a point of the image — Disc, or a weight falling from 1 at the
point to 0 at its *Radius* (Hann, Blackman…) — multiplies the image before the transform: the Fourier transform of a
part of it (a domain, the surroundings of a defect).  A click on the image (top left) places the point, its circle
drawn there; the transforms shown, measured, the PSD and the windows created are of the image so windowed, while a
filter (areas chosen on that transform) is applied to the whole image.  (Images whose X and Y are one unit.)

*Power Spectral Density* opens the PSD window (:mod:`.psd_window`); *Create Window* opens a picture as
an image window.

*Follow the image window* (user's wish; on when the window opens, beside its image window — right of it, else left):
the window keeps in step with the image window it was opened from —

* the transform made again whenever what that window shows changes: a processing step applied or undone, another
  channel, the next frame of a movie, the next map of a grid or QPI stack (the slider: the 2D FFT of the map at each
  sweep value), the processing of a line map; the options, the areas, the filters (applied again to the new image) and
  the point measured stay — they are frequencies — and so does the centre of the Window on the image; other units (k
  no longer the same frequencies): the areas, filters and measurement go;
* the cursor: the mouse over the image window's map marks the same point on the image and the filtered image here,
  and the mouse over either of them marks it on the other and on the map;
* the zoom: the image and the filtered image show the part of the image that its window shows (the transforms are
  still of the whole image — or of the Window on the image).

Unticked, the window keeps the image as it was; closed, its image window leaves it as it is (the box greyed).

The window opens with the same options every time (:data:`DEFAULT_OPTIONS`: Square root, Pass, Rectangle,
Modulus, 2D-FFT, k = 1/wavelength; zoom ×1, the centre cross shown, no maximum search): the choices made
in an earlier one are not kept.

The window keeps a copy of the image: it stays usable when the image window is closed.  The
computations are in :mod:`yispm.processing.fourier2d`.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData, plain_image
from ..core.units import prefixed_unit
from ..processing import data_levels, fft_lattice, fourier2d
from ..processing.fourier2d import (FFT_DISPLAYS, FFT_NORMALIZATIONS, FFT_TYPES, FFT_WINDOWS, K_CONVENTIONS,
                                     POINT_WINDOWS)
from ..processing.lattices import KINDS
from . import colormaps
from .data_windows import image_extent
from .lattice import COLOURS, LatticeSettings, lattice_geometry, paint_lattice
from .psd_window import PSDWindow

PANEL_SIZE = 210                                   # pixels of each picture at first
ZOOM_MAX = 16.0
ZOOM_STEPS = 200                                   # positions of the zoom slider (×1 … ×16, logarithmic)
REGION_COLOUR = QtGui.QColor(0, 235, 0)            # the areas of the filter
POINT_COLOUR = QtGui.QColor(255, 255, 255)         # the circle of the window on the image, and its centre
POINT_DELAY_MS = 250                               # the transform again a moment after the radius / window changed
POINT_UNITS_TIP = "Only for images whose X and Y are in one unit"
MARK_COLOUR = QtGui.QColor(255, 255, 255)          # Measure's lines and search window
CLICK_RADIUS = 2.5                                 # a click without dragging: an area of this many pixels
FILTER_MODES = {"pass": "Pass", "cut": "Cut", "dynamic_pass": "Dynamic pass", "dynamic_cut": "Dynamic cut",
                "snap": "Snap lattice"}
FILTER_TIPS = {"pass": "Keep only the areas drawn, applied with a right-click",
               "cut": "Remove the areas drawn, applied with a right-click",
               "dynamic_pass": "Keep only the areas drawn — the filtered image (bottom left) follows at once while an "
                               "area is dragged, added or removed; a right-click removes the areas to draw again",
               "dynamic_cut": "Remove the areas drawn — the filtered image (bottom left) follows at once while an "
                              "area is dragged, added or removed; a right-click removes the areas to draw again",
               "snap": "The lattice of the Bragg peaks chosen: drag around two or three peaks of the lattice (of "
                       "different directions), each marked in a colour of its own with its period in real space; a "
                       "right-click draws the lattice over the image (bottom left), with the rows of atoms of each "
                       "peak in its colour — its Create Window opens the image with it, to move in Process ▸ Lattice"}
SNAP_UNAVAILABLE = "Snap lattice: only on a 2D-FFT of an image whose X and Y are in one unit"
# Snap lattice: each peak (a wave: a peak and its mirror image) in a colour of its own, its rows of atoms on the lattice
# in the same (user's wish) — seen on the transform's colours and on an image's (green: the lattice; red: left out)
PEAK_COLOURS = ((0, 220, 255), (255, 70, 255), (255, 210, 0), (255, 140, 0), (160, 130, 255), (255, 255, 255))
LEFT_OUT_COLOUR = QtGui.QColor(255, 60, 60)  # a peak not of the lattice
PEAK_MARK_SIZE = 15        # Snap lattice: the circle around a peak (screen pixels)
SNAP_WHOLE_SITES = 3000    # Snap lattice: drawn over the whole image when it has at most this many sites there, else …
SNAP_CELLS = 5             # … this many sites from its centre along each vector
SNAP_CIRCLES = 0.6         # Snap lattice: its circles' diameter / the nearest-neighbour distance (its rows seen between)
FILTERED_CREATE_TIP = "Open the filtered image in a new image window"
LATTICE_CREATE_TIP = ("Open the image with its lattice (Snap lattice) in a new image window — Process ▸ Lattice there "
                      "moves it onto the atoms, its constants and rotation kept")
DYNAMIC_DELAY_MS = 25  # Dynamic pass / cut: the filtered image again this long after the last move (a drag stays smooth)
SETTINGS_KEYS = ("normalization", "filter", "window", "display", "type", "k")
# The options every time the window opens (the choices of an earlier time are not kept)
DEFAULT_OPTIONS = {"normalization": "sqrt", "filter": "pass", "window": "rectangle", "display": "modulus",
                   "type": "2d", "k": "inverse"}
DEFAULT_WINDOW_SIZE = 10                           # screen pixels at ×1: the box of Calculate maximum when measuring
SMALLER_UNITS = {"µm": (1e3, "nm"), "nm": (10.0, "Å")}  # a length under 1 of these: in the next smaller unit
FOLLOW_DELAY_MS = 120      # Follow the image window: the transform again this long after the image changed (a slider
#                            dragged through the maps of a grid: once it pauses, not at every map flown past)
CURSOR_SIZE = 15           # the cross marking the point under the mouse (screen pixels)
CURSOR_COLOUR, CURSOR_HALO = QtGui.QColor(255, 255, 255), QtGui.QColor(0, 0, 0)
WINDOW_GAP = 8             # between the image window and this window, opened beside it


def beside(frame: QtCore.QRect, size: QtCore.QSize, screen: QtCore.QRect, gap: int = WINDOW_GAP) -> QtCore.QPoint:
    """Where a window of ``size`` opens beside the window ``frame`` (screen coordinates; user's wish: the image and
    its 2D FFT side by side): right of it, else left of it, level with its top — kept on ``screen``; no room on
    either side: against the right edge of the screen."""
    top = min(max(frame.top(), screen.top()), max(screen.top(), screen.bottom() + 1 - size.height()))
    if frame.right() + gap + size.width() <= screen.right() + 1:
        return QtCore.QPoint(frame.right() + 1 + gap, top)
    if frame.left() - gap - size.width() >= screen.left():
        return QtCore.QPoint(frame.left() - gap - size.width(), top)
    return QtCore.QPoint(max(screen.left(), screen.right() + 1 - size.width()), top)


def length_unit(width: float, unit: str) -> tuple[float, str]:
    """(factor, name) of the length unit the window works in: Å for images under 20 nm wide, nm under
    20 µm, else µm; other units (px, V...) as they are."""
    if unit != "m":
        return 1.0, unit
    if width < 20e-9:
        return 1e-10, "Å"
    if width < 20e-6:
        return 1e-9, "nm"
    return 1e-6, "µm"


def length_text(value: float, unit: str) -> str:
    """A length measured, e.g. "2.125 Å" for 0.2125 nm: under 1 nm in Å, under 1 µm in nm (user's wish: no
    "0.2 nm"); 2.2 nm stays in nm; other units (px, V...) as they are."""
    while unit in SMALLER_UNITS and abs(value) < 1.0:
        factor, unit = SMALLER_UNITS[unit]
        value *= factor
    return f"{value:.4g} {unit}"


def _axis_step(values: np.ndarray) -> float:
    values = np.asarray(values, dtype=float)
    return float(abs(values[-1] - values[0]) / (len(values) - 1)) if len(values) > 1 else 1.0


@dataclasses.dataclass
class FFTSource:
    """What the window takes from an image window (copied: that window may be closed meanwhile)."""

    name: str
    data: np.ndarray                  # the processed image, first row on top
    step: tuple[float, float]         # pixel size (along Y, along X) in ``units``
    units: tuple[str, str]            # units of X and Y the window works in (e.g. "nm"; "px")
    length_factor: float              # metres per unit of ``units`` (1 when they are not lengths)
    quantity: tuple[str, str]         # (name, unit) of the values
    dataset: ImageData                # the processed image alone: the base of the filtered image's window
    colormap: str
    reverse: bool
    levels: tuple[float, float]


def fft_source(window) -> FFTSource:
    """The displayed channel of an :class:`~.data_windows.ImageWindow` with its processing (measured values,
    never relative Z), its pixel size and its colours; of a :class:`~.line_window.LineWindow`, its map as shown; of a
    :class:`~.data_windows.GridWindow` (grid, QPI stack), the map at the sweep value shown, processed."""
    if isinstance(window.dataset, GridData) and not window.dataset.is_line and hasattr(window, "map_dataset"):
        return _grid_source(window)
    if not isinstance(window.dataset, ImageData):
        return _map_source(window)
    ds: ImageData = window.dataset
    index = window.combo_channel.currentIndex()
    data = np.array(window.processed_data(), dtype=float)
    rows, cols = data.shape
    factor = 1.0
    if ds.axes:
        x_axis, y_axis = ds.axes
        step = (_axis_step(y_axis.values), _axis_step(x_axis.values))
        units = (x_axis.unit, y_axis.unit)
    elif ds.x_size > 0 and ds.y_size > 0:
        factor, name = length_unit(ds.x_size, ds.xy_unit)
        step = (ds.y_size / rows / factor, ds.x_size / cols / factor)
        units = (name, name)
    else:
        step, units = (1.0, 1.0), ("px", "px")
    processed, _state = window.processed_dataset()
    channel = processed.channels[index]
    offset = window.z_offset()  # the window's contrast is for the values shown (relative Z: minus this)
    return FFTSource(name=ds.name, data=data, step=step, units=units, length_factor=factor,
                     quantity=window.displayed_quantity(),  # (a movie: the frame shown, as an image)
                     dataset=plain_image(dataclasses.replace(processed, channels=[channel])),
                     colormap=window.colormap_name, reverse=window.reversed_colours,
                     levels=tuple(float(v) + offset for v in window.plot.colorbar.levels()))


def _map_source(window) -> FFTSource:
    """The map of a line spectroscopy window as shown (its processing applied): an image with its own axes, e.g.
    Distance (in Å, nm or µm, as the lengths of images) against Bias."""
    image, _state = window.map_dataset()
    x_axis, y_axis = image.axes
    steps, units = [], []
    for axis in (y_axis, x_axis):
        factor, unit = length_unit(abs(float(axis.values[-1] - axis.values[0])), axis.unit)
        steps.append(_axis_step(axis.values) / factor)
        units.append(unit)
    return FFTSource(name=window.dataset.name, data=np.array(image.channels[0].data, dtype=float),
                     step=(steps[0], steps[1]), units=(units[1], units[0]), length_factor=1.0,
                     quantity=window.displayed_quantity(), dataset=image, colormap=window.colormap_name,
                     reverse=window.reversed_colours,
                     levels=tuple(float(v) for v in window.map_plot().colorbar.levels()))


def _grid_source(window) -> FFTSource:
    """The map of a grid (or QPI stack) window at the sweep value shown, with the processing of its maps (user's wish:
    the 2D FFT of a dI/dV map, following the slider), its pixel size and its colours."""
    ds: GridData = window.dataset
    image, _state = window.map_dataset()
    data = np.array(window.processed_data(), dtype=float)
    rows, cols = data.shape
    factor = 1.0
    if ds.x_size > 0 and ds.y_size > 0:
        factor, name = length_unit(ds.x_size, ds.xy_unit)
        step, units = (ds.y_size / rows / factor, ds.x_size / cols / factor), (name, name)
    else:
        step, units = (1.0, 1.0), ("px", "px")
    channel = dataclasses.replace(image.channels[0], data=data)
    plot = window.map_plot()
    levels = tuple(float(v) for v in plot.colorbar.levels()) if plot is not None else data_levels(data)
    return FFTSource(name=image.name, data=data, step=step, units=units, length_factor=factor,
                     quantity=window.displayed_quantity(),
                     dataset=plain_image(dataclasses.replace(image, channels=[channel])),
                     colormap=window.colormap_name, reverse=window.reversed_colours, levels=levels)


def _cross(colour: QtGui.QColor, width: float) -> pg.ScatterPlotItem:
    """A cross of :data:`CURSOR_SIZE` screen pixels (whatever the zoom), hidden until placed."""
    item = pg.ScatterPlotItem(size=CURSOR_SIZE, symbol="+", pen=pg.mkPen(colour, width=width), brush=None,
                              pxMode=True)
    item.setZValue(30)
    item.hide()
    return item


class _Cursor:
    """The point under the mouse marked on one picture (a white cross with a dark halo: seen on any colours)."""

    def __init__(self, box: pg.ViewBox, view=None):
        self.box = box
        self.view = view  # (x, y) -> the box's coordinates (a map on log10 axes); None: as they are
        self.items = [_cross(CURSOR_HALO, 3.0), _cross(CURSOR_COLOUR, 1.2)]
        for item in self.items:
            box.addItem(item, ignoreBounds=True)

    def place(self, x: float | None, y: float | None = None) -> None:
        """At (x, y); None: hidden."""
        for item in self.items:
            if x is None:
                item.hide()
            else:
                vx, vy = self.view(x, y) if self.view is not None else (x, y)
                item.setData([vx], [vy])
                item.show()

    def shown(self) -> tuple[float, float] | None:
        """Where it is, in the box's coordinates (None: hidden)."""
        item = self.items[1]
        if not item.isVisible():
            return None
        x, y = item.getData()
        return float(x[0]), float(y[0])

    def remove(self) -> None:
        for item in self.items:
            try:
                self.box.removeItem(item)
            except (RuntimeError, ValueError):  # (the map is gone already)
                pass


class FFTPanel(pg.GraphicsView):
    """One picture of the window, without axes: an image in its own coordinates (k, or positions), the
    centre cross and the overlays.  The mouse never moves the picture: it is passed on as signals, in
    the picture's coordinates."""

    pressed = QtCore.Signal(object, object, object)   # (point, button, keyboard modifiers)
    moved = QtCore.Signal(object, object)             # (point or None when the mouse left, modifiers)
    released = QtCore.Signal(object, object, object)  # (point, button, modifiers)

    EMPTY = (240, 240, 240)  # the background, also around a picture (its edges seen: a square transform square)

    def __init__(self, parent=None):
        super().__init__(parent, background=self.EMPTY)
        self.box = pg.ViewBox(lockAspect=True, enableMouse=False, enableMenu=False, defaultPadding=0.0)
        self.box.disableAutoRange()  # (the view: set by the window's zoom — not by the part of a transform drawn)
        self.setCentralItem(self.box)
        self.image = pg.ImageItem(axisOrder="row-major")
        self.box.addItem(self.image)
        self.cross = []
        for angle in (90, 0):  # (both white, user's wish)
            pen = QtGui.QPen(QtGui.QColor(230, 230, 230), 1, QtCore.Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            line = pg.InfiniteLine(0.0, angle=angle, movable=False, pen=pen)
            line.setZValue(10)
            line.hide()
            self.box.addItem(line, ignoreBounds=True)
            self.cross.append(line)
        self.extent: QtCore.QRectF | None = None  # the whole picture
        self.values_shape: tuple[int, int] = (0, 0)  # of the values shown (the picture drawn: maybe fewer points)
        self._shown: tuple | None = None          # (values, lut, levels, rect, proportions) shown: not drawn again
        self._pooling: str | None = None          # a transform: drawn in the part in view, pooled (_draw_part)
        self.setFrameShape(QtWidgets.QFrame.Shape.Panel)
        self.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        self.setMinimumSize(PANEL_SIZE, PANEL_SIZE)
        self.viewport().setMouseTracking(True)
        self.viewport().setCursor(QtCore.Qt.CursorShape.ArrowCursor)  # (its tip on the point: user's wish, no cross)
        self._part_timer = QtCore.QTimer(self, singleShot=True, interval=0)  # (zoomed, resized: drawn once after)
        self._part_timer.timeout.connect(self._draw_part)
        self.box.sigRangeChanged.connect(lambda *_: self._pooling and self._part_timer.start())
        self.box.sigResized.connect(lambda *_: self._pooling and self._part_timer.start())

    def show_values(self, values: np.ndarray, lut: np.ndarray, levels: tuple[float, float],
                    rect: QtCore.QRectF, true_proportions: bool, pooling: str | None = None) -> None:
        """``values`` with their first row at the **bottom**, over ``rect`` — in the true proportions of ``rect``
        (user's wish: an image never squared by force — e.g. 512 points × 256 lines over a square frame: square;
        a transform: its k ranges); ``true_proportions`` False, X and Y different quantities (distance × bias of a
        line spectroscopy, k × position of a 1D FFT): every data point a square, as the map's own window shows it.
        ``pooling`` (a transform): only the part in view is drawn, one value per screen pixel at most — "max" the
        largest of the points it covers, "extreme" the one of largest magnitude (its sign kept), "sample" one of
        them (:meth:`_draw_part`).  The same picture again (Measure, Filter on or off...): nothing is drawn again."""
        shown = (values, lut, tuple(levels), QtCore.QRectF(rect), bool(true_proportions), pooling)
        if self._shown is not None and all(a is b for a, b in zip(shown[:2], self._shown[:2])) \
                and shown[2:] == self._shown[2:]:
            return
        self._shown = shown
        rows, cols = np.shape(values)
        self.values_shape = (rows, cols)
        width, height = rect.width() / max(cols, 1), rect.height() / max(rows, 1)  # (one data point, axis units)
        square = height / width if width > 0 and height > 0 else 1.0
        self.box.setAspectLocked(True, 1.0 if true_proportions else square)
        self.extent = QtCore.QRectF(rect)
        self._pooling = pooling
        if pooling:
            self._draw_part()
        else:
            self.image.setImage(np.ascontiguousarray(values, dtype=float), autoLevels=False, levels=levels, lut=lut)
            self.image.setRect(rect)

    def _draw_part(self) -> None:
        """A transform's part in view, one value per screen pixel at most, each pooled from the points it covers:
        a spot of a single point stays seen at any zoom (drawn whole, a picture of millions of points scaled down
        by Qt would skip most of them — the transform looked black), and only a picture of the panel's size is
        drawn.  The places are those of the points (blocks from the first point in view)."""
        if not self._pooling or self._shown is None:
            return
        values, lut, levels, rect = self._shown[:4]
        rows, cols = values.shape
        dx, dy = rect.width() / cols, rect.height() / rows
        (x0, x1), (y0, y1) = self.box.viewRange()
        c0 = int(np.clip(np.floor((x0 - rect.left()) / dx), 0, cols))
        c1 = int(np.clip(np.ceil((x1 - rect.left()) / dx), 0, cols))
        r0 = int(np.clip(np.floor((y0 - rect.top()) / dy), 0, rows))
        r1 = int(np.clip(np.ceil((y1 - rect.top()) / dy), 0, rows))
        if c1 <= c0 or r1 <= r0:
            return
        ratio = self.devicePixelRatioF()  # (points per screen pixel, rounded up: never two points on one pixel)
        bx = max(1, math.ceil((c1 - c0) / max(1.0, self.box.width() * ratio) - 1e-9))
        by = max(1, math.ceil((r1 - r0) / max(1.0, self.box.height() * ratio) - 1e-9))
        part = _pooled(values[r0:r1, c0:c1], by, bx, self._pooling)
        self.image.setImage(np.ascontiguousarray(part, dtype=float), autoLevels=False, levels=levels, lut=lut)
        self.image.setRect(QtCore.QRectF(rect.left() + c0 * dx, rect.top() + r0 * dy, part.shape[1] * bx * dx,
                                         part.shape[0] * by * dy))

    def clear_picture(self) -> None:
        self.image.clear()
        self.extent = self._shown = self._pooling = None
        self.values_shape = (0, 0)

    def show_part(self, rect: QtCore.QRectF) -> None:
        self.box.setRange(rect, padding=0.0)

    def show_cross(self, shown: bool) -> None:
        for line in self.cross:
            line.setVisible(shown and self.extent is not None)

    def has_picture(self) -> bool:
        return self.extent is not None

    def point(self, position: QtCore.QPointF) -> QtCore.QPointF | None:
        """The picture's coordinates at a position of the widget (None without a picture)."""
        if self.extent is None:
            return None
        return self.box.mapSceneToView(self.mapToScene(position.toPoint()))

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        point = self.point(event.position())
        if point is not None:
            self.pressed.emit(point, event.button(), event.modifiers())
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.moved.emit(self.point(event.position()), event.modifiers())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        point = self.point(event.position())
        if point is not None:
            self.released.emit(point, event.button(), event.modifiers())
        event.accept()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.moved.emit(None, QtCore.Qt.KeyboardModifier.NoModifier)
        super().leaveEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802  (the Zoom slider zooms)
        event.ignore()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        event.accept()


def _pooled(values: np.ndarray, by: int, bx: int, pooling: str) -> np.ndarray:
    """``values`` in blocks of ``by`` × ``bx`` points (the last ones: the points left), one value per block: "max"
    the largest, "extreme" the one of largest magnitude (sign kept), "sample" its first point — without copying
    ``values`` (millions of points)."""
    if by == 1 and bx == 1:
        return values
    if pooling == "sample":
        return values[::by, ::bx]
    cols, rows = np.arange(0, values.shape[1], bx), np.arange(0, values.shape[0], by)
    high = np.maximum.reduceat(np.maximum.reduceat(values, cols, axis=1), rows, axis=0)
    if pooling == "max":
        return high
    low = np.minimum.reduceat(np.minimum.reduceat(values, cols, axis=1), rows, axis=0)
    return np.where(high >= -low, high, low)


def _curve(points: list[tuple[float, float]], colour: QtGui.QColor, dashed: bool = False,
           width: float = 1.6) -> pg.PlotCurveItem:
    pen = QtGui.QPen(colour, width, QtCore.Qt.PenStyle.DashLine if dashed else QtCore.Qt.PenStyle.SolidLine)
    pen.setCosmetic(True)
    item = pg.PlotCurveItem([p[0] for p in points], [p[1] for p in points], pen=pen)
    item.setZValue(20)
    return item


def _ellipse(region: dict) -> tuple[float, float, float, float]:
    """(centre u, centre v, half width, half height) of a circle or of the ellipse inscribed in a box."""
    if region["shape"] == "circle":
        (cu, cv), r = region["centre"], float(region["radius"])
        return cu, cv, r, r
    u0, v0, u1, v1 = region["corners"]
    return (u0 + u1) / 2, (v0 + v1) / 2, abs(u1 - u0) / 2, abs(v1 - v0) / 2


def _outline(region: dict) -> list[tuple[float, float]]:
    """Points around a region (display coordinates)."""
    if region["shape"] in ("circle", "ellipse"):
        cu, cv, a, b = _ellipse(region)
        return [(cu + a * math.cos(t), cv + b * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 65)]
    u0, v0, u1, v1 = region["corners"]
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1), (u0, v0)]


class _LatticeOverlay(pg.GraphicsObject):
    """Snap lattice: the lattice drawn over the image of a picture (in its coordinates: from the image's bottom-left
    corner), as Process ▸ Lattice draws it on an image window (:func:`.lattice.paint_lattice`)."""

    def __init__(self):
        super().__init__()
        self.settings: LatticeSettings | None = None
        self.rect = QtCore.QRectF()
        self._geometry = None
        self.setZValue(15)
        self.hide()

    def set_lattice(self, settings: LatticeSettings | None, rect: QtCore.QRectF) -> None:
        """``settings`` over the image drawn in ``rect`` (None: none)."""
        self.prepareGeometryChange()
        self.settings, self.rect = settings, QtCore.QRectF(rect)
        self._geometry = None if settings is None else lattice_geometry(
            settings, (rect.x(), rect.y(), rect.width(), rect.height()))
        self.setVisible(settings is not None)
        self.update()

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        return QtCore.QRectF(self.rect)

    def paint(self, painter, *_args) -> None:
        if self.settings is None or self._geometry is None:
            return
        transform = painter.transform()  # (the picture's coordinates to pixels)
        frame = transform.mapRect(self.rect).normalized()
        painter.save()
        painter.resetTransform()
        paint_lattice(painter, self.settings, self._geometry, transform, frame)
        painter.restore()


def lattice_in_frame(settings: LatticeSettings, rect: QtCore.QRectF,
                     frame: tuple[float, float, float, float]) -> LatticeSettings:
    """A lattice on an image drawn over ``rect`` (the pictures' coordinates: from the image's bottom-left corner) as
    on the same image in an image window, its map over ``frame`` = (x0, y0, width, height) (axis units, the first row
    on top): the same sites on the same pixels.  The same scale along X and Y (lengths, pixels): its constants scaled,
    its angles kept; else (stretched or mirrored) an oblique lattice of its vectors so mapped.  Its Bragg peaks (their
    indices on V1, V2: the same rows of atoms) follow."""
    x0, y0, width, height = frame
    sx, sy = width / rect.width(), height / rect.height()
    out = settings.copy()
    out.x, out.y = x0 + (settings.x - rect.left()) * sx, y0 + (settings.y - rect.top()) * sy
    if sx > 0 and abs(sx - sy) <= 1e-9 * sx:
        out.a, out.b = settings.a * sx, settings.b * sx
        return out.checked()
    v1, v2 = settings.vectors_xy()
    if settings.kind == "centred_rectangular":  # (its primitive vectors: the site in the middle of its cell kept)
        v1, v2 = (v1 - v2) / 2, (v1 + v2) / 2
        # (a peak h V1* + k V2* on the new ones: h + k even for every peak of the lattice)
        out.bragg = [((h - k) // 2, (h + k) // 2, colour) for h, k, colour in settings.bragg if (h + k) % 2 == 0]
    m1, m2 = v1 * (sx, sy), v2 * (sx, sy)
    out.kind, out.material = "oblique", ""
    out.a, out.b = float(np.hypot(*m1)), float(np.hypot(*m2))
    out.rotation = math.degrees(math.atan2(m1[1], m1[0]))
    out.gamma = math.degrees(math.atan2(m1[0] * m2[1] - m1[1] * m2[0], float(m1 @ m2)))
    return out.checked()



class _PictureGrid(QtWidgets.QWidget):
    """The four pictures as square boxes, two by two (user's wish) — a square image or transform fills its box edge to
    edge —, the Create Window buttons right under them (under the top transform; under both bottom pictures); the
    boxes as large as the room allows (at least :data:`PANEL_SIZE`), at the top, centred across."""

    SPACING = 8

    def __init__(self, panels: list[list[FFTPanel]], top_button: QtWidgets.QPushButton,
                 bottom_buttons: list[QtWidgets.QPushButton]):
        super().__init__()
        self.panels, self.top_button, self.bottom_buttons = panels, top_button, bottom_buttons
        self.preferred_side = PANEL_SIZE + 40  # (the window opens with boxes of this side: sizeHint)
        for widget in (*panels[0], *panels[1], top_button, *bottom_buttons):
            widget.setParent(self)
        self.setMinimumSize(self._size(PANEL_SIZE))
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

    def _button_height(self) -> int:
        return self.top_button.sizeHint().height()

    def _size(self, side: int) -> QtCore.QSize:
        """The room taken by boxes of ``side`` pixels and their buttons."""
        return QtCore.QSize(2 * side + self.SPACING, 2 * side + 2 * self._button_height() + 3 * self.SPACING)

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 (Qt name)
        return self._size(self.preferred_side)

    def side_for_height(self, height: int) -> int:
        """The side of boxes that, with their buttons, are ``height`` pixels high (at least :data:`PANEL_SIZE`)."""
        return max(PANEL_SIZE, (height - 2 * self._button_height() - 3 * self.SPACING) // 2)

    def side(self) -> int:
        """The side of the boxes: the largest that fits."""
        room = self.size()
        rows = room.height() - 2 * self._button_height() - 3 * self.SPACING
        return max(PANEL_SIZE, int(min((room.width() - self.SPACING) / 2, rows / 2)))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        side, gap, height = self.side(), self.SPACING, self._button_height()
        left = max(0, (self.width() - (2 * side + gap)) // 2)
        columns = (left, left + side + gap)
        y = 0
        for row, buttons in ((0, [None, self.top_button]), (1, self.bottom_buttons)):
            for column, panel in enumerate(self.panels[row]):
                panel.setGeometry(columns[column], y, side, side)
            y += side + gap // 2
            for column, button in enumerate(buttons):
                if button is not None:
                    button.setGeometry(columns[column], y, side, height)
            y += height + gap


class _StatusField(QtWidgets.QLabel):
    """A field of the status bar: one line, never widening the window — the pictures keep their size whatever is
    written —, a text too long for it cut short ("…"), the whole text in its tool tip (and :meth:`text`)."""

    def __init__(self):
        super().__init__()
        self._text = ""
        self.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        self.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Ignored)
        self.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)

    def text(self) -> str:
        return self._text

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        self._text = text
        self.setToolTip(text.strip())
        self._show()

    def clear(self) -> None:
        self.setText("")

    def _show(self) -> None:
        super().setText(self.fontMetrics().elidedText(self._text, QtCore.Qt.TextElideMode.ElideRight,
                                                      max(0, self.width() - 4)))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._show()


class FFTFilterDialog(QtWidgets.QDialog):
    """The 2D FFT filter window for the image of an image window (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)   # a window to open: (dataset, its display settings)
    status = QtCore.Signal(str)                  # for the main window's status bar

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.source = fft_source(window)
        if min(self.source.data.shape) < 2:
            raise ValueError("The 2D FFT needs an image of at least 2 × 2 pixels")
        self.setWindowTitle(f"2D FFT filter — {self.source.name}")
        self._window = window                             # the image window followed (None once it is closed)
        self._plot = None                                 # its map: the cursor and the zoom followed
        self._map_cursor: _Cursor | None = None           # the point under the mouse here, marked on that map
        self.regions: list[dict] = []                     # areas drawn, not applied yet (transform coordinates)
        self.filters: list[tuple[str, list[dict]]] = []   # filters applied, in order
        self.measured: tuple[FFTPanel, tuple[float, float]] | None = None  # (panel measured on, point)
        self.measure_fixed = False                        # Measure: a click fixed the point (the mouse not followed)
        self._measure_cursor: tuple[float, float] | None = None  # the mouse when measured: the lines go through it
        self._measure_peak: tuple[float, float] | None = None    # Calculate maximum: the highest point in its box
        self._measure_box: tuple[float, float, float, float] | None = None  # ...and that box (drawn as searched)
        self._drawing: tuple[QtCore.QPointF, bool] | None = None  # (its centre, square) while an area is dragged
        self._overlays: list = []                         # the areas drawn, on the copy of the transform
        self._modulus_of: tuple[object, np.ndarray] | None = None  # (transform, |coefficients|): the peak search
        self.transform: fourier2d.Transform | None = None   # of the image (windowed: Window on the image): shown,
        #                                                     measured, PSD
        self._whole: fourier2d.Transform | None = None      # of the whole image when it is windowed: filtered
        rows, cols = self.source.data.shape
        dy, dx = self.source.step
        self.point_centre: tuple[float, float] = (cols * dx / 2, rows * dy / 2)  # (x from the left, y from the bottom)
        self._point_marks: list = []                        # its circle and centre on the image
        self.filtered_image: np.ndarray | None = None
        self.filtered_transform: fourier2d.Transform | None = None
        # Dynamic pass / cut (user's wish): the image filtered by the filters applied and the areas being drawn — shown
        # bottom left while drawing, taken by its Create Window
        self.dynamic_image: np.ndarray | None = None
        self._dynamic_shown: tuple[np.ndarray, tuple[float, float]] | None = None  # (rows from the bottom, range)
        self._dynamic_preview: dict | None = None         # the area being dragged
        # computed once (millions of points: Measure, Filter on or off, zoom... show them again without computing):
        self._display_cache: dict[tuple, tuple] = {}  # (transform's id, display, normalization) -> (transform,
        #                                               values shown, their colour range)
        self._filtered_shown: tuple[np.ndarray, tuple[float, float]] | None = None  # (rows from the bottom, range)
        self._flipped: tuple[np.ndarray, np.ndarray] | None = None  # (the image, its rows from the bottom): made once
        self._lut_table = colormaps.lookup_table(self.source.colormap, reverse=self.source.reverse)
        # Snap lattice (user's wish): the lattice of the Bragg peaks chosen, over the image (bottom left)
        self.lattice: LatticeSettings | None = None               # in the pictures' coordinates (from the bottom left)
        self.lattice_result: fft_lattice.SnappedLattice | None = None
        self.lattice_regions: list[dict] = []                     # the areas it was made from (again: a new image)
        self._lattice_of: fourier2d.Transform | None = None       # the transform it was made on
        self._peak_items: list = []                               # (box, item): its peaks marked on the transforms

        # -- options -----------------------------------------------------------
        self.combo_norm = self._combo({k: (v, "") for k, v in FFT_NORMALIZATIONS.items()},
                                      "How the values spread over the colours of the transforms")
        self.combo_filter = self._combo({k: (v, FILTER_TIPS[k]) for k, v in FILTER_MODES.items()},
                                        "Filter: keep only the areas drawn (Pass) or remove them (Cut), applied with a "
                                        "right-click; Dynamic pass / Dynamic cut: the filtered image (bottom left) "
                                        "follows the areas at once, while they are drawn, and a right-click removes "
                                        "them to draw again; Snap lattice: the lattice of the Bragg peaks in the areas, "
                                        "drawn over the image")
        self.combo_window = self._combo(FFT_WINDOWS, "The areas of the filter drawn next: the box dragged "
                                                     "(Rectangle), the ellipse in it, or the box with a weight "
                                                     "falling smoothly to its edges (a soft filter)")
        self.combo_display = self._combo(FFT_DISPLAYS, "What is shown of the transform")
        self.combo_type = self._combo({k: (v[0], "") for k, v in FFT_TYPES.items()},
                                      "2D-FFT, or a 1D transform of each row / column (FFT: padded with zeros "
                                      "to a power of 2 points; No Pad: the points as they are)")
        self.combo_k = self._combo({k: (v[0], "") for k, v in K_CONVENTIONS.items()},
                                   "Units of k: 1/wavelength, 2π/wavelength or π/wavelength")
        # Window on the image (user's wish): the transform of a part of the image, around a point clicked on it
        self.combo_point = self._combo(POINT_WINDOWS, "A window centred on a point of the image multiplies it before "
                                                      "the transform: the Fourier transform of a part of the image. "
                                                      "Click the image (top left) to place its centre")
        self.spin_radius = QtWidgets.QDoubleSpinBox()
        self.spin_radius.setDecimals(3)
        self.spin_radius.setRange(dx * 0.5, math.hypot(cols * dx, rows * dy))
        self.spin_radius.setValue(min(cols * dx, rows * dy) / 4)
        self.spin_radius.setSuffix(f" {self.source.units[0]}")
        self.spin_radius.setToolTip("The radius of the window on the image (its weight 0 there)")
        self._point_tip = self.combo_point.toolTip()
        if not self._same_units():  # (a circle needs X and Y in one unit)
            self.combo_point.setEnabled(False)
            self.combo_point.setToolTip(POINT_UNITS_TIP)
        form = QtWidgets.QFormLayout()
        for label, combo in (("Normalization:", self.combo_norm), ("Filter:", self.combo_filter),
                             ("Window:", self.combo_window), ("FFT Display:", self.combo_display),
                             ("FFT Type:", self.combo_type), ("k convention:", self.combo_k),
                             ("Window on image:", self.combo_point), ("Radius:", self.spin_radius)):
            form.addRow(label, combo)
        self.slider_zoom = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider_zoom.setRange(0, ZOOM_STEPS)
        self.spin_zoom = QtWidgets.QDoubleSpinBox()
        self.spin_zoom.setRange(1.0, ZOOM_MAX)
        self.spin_zoom.setDecimals(2)
        self.spin_zoom.setSingleStep(0.25)
        self.spin_zoom.setToolTip("Zoom of the transforms: their centre (small k) enlarged")
        self.slider_zoom.setToolTip(self.spin_zoom.toolTip())
        zoom = QtWidgets.QGridLayout()
        for column, (text, align) in enumerate((("x1", QtCore.Qt.AlignmentFlag.AlignLeft),
                                                ("Zoom", QtCore.Qt.AlignmentFlag.AlignHCenter),
                                                (f"x{ZOOM_MAX:g}", QtCore.Qt.AlignmentFlag.AlignRight))):
            zoom.addWidget(QtWidgets.QLabel(text), 0, column, align)
        zoom.addWidget(self.slider_zoom, 1, 0, 1, 3)
        zoom.addWidget(self.spin_zoom, 1, 3)
        self.chk_cross = QtWidgets.QCheckBox("Show center cross")
        self.chk_cross.setChecked(True)
        # Follow the image window (user's wish): see the module's description
        self.chk_follow = QtWidgets.QCheckBox("Follow the image window")
        self.chk_follow.setChecked(True)
        self.chk_follow.setToolTip("Keep in step with the image window: the transform made again when its picture "
                                   "changes (processing, channel, the frame of a movie, the map of a grid at each sweep "
                                   "value), the point under the mouse marked on both, the image shown at its zoom")
        self.btn_reset = QtWidgets.QPushButton("Reset")
        self.btn_reset.setToolTip("Remove the areas drawn, the filters and the measurement")
        self.btn_measure = QtWidgets.QPushButton("Measure")
        self.btn_measure.setCheckable(True)
        self.btn_measure.setToolTip("Measure on the copy of the transform (bottom right): the k and real-space period "
                                    "of the point under the mouse in the status bar; a click fixes the point")
        self.btn_filter = QtWidgets.QPushButton("Filter")
        self.btn_filter.setCheckable(True)
        self.btn_filter.setToolTip("Choose the frequencies on the copy of the transform (bottom right): press on the "
                                   "centre of a spot and drag outwards: a box around it (Shift: a square) shaped by "
                                   "the Window; click for a small area; right-click (or Filter again) applies them "
                                   "(Pass: keeps them, Cut: removes them); Dynamic pass / cut: right-click removes "
                                   "them to draw again, Filter again applies them; Snap lattice: right-click makes the "
                                   "lattice of the Bragg peaks in them")
        self.btn_undo = QtWidgets.QPushButton("Undo Last Filter")
        self.btn_undo.setToolTip("Remove the last filter applied (or the lattice of Snap lattice)")
        self.btn_psd = QtWidgets.QPushButton("Power Spectral Density")
        self.btn_psd.setToolTip("The power spectral density against |k| (2D-FFT: averaged over rings), on "
                                "logarithmic scales with a linear fit, in its own window")
        self.btn_exit = QtWidgets.QPushButton("Exit")
        self.chk_maximum = QtWidgets.QCheckBox("Calculate maximum when measuring")
        self.chk_maximum.setToolTip("Off: the point measured is the one under the mouse (the centre of the lines).\n"
                                    "On: a box of Window size pixels follows the mouse and the highest point of the "
                                    "modulus inside it is measured (to a fraction of a pixel); the lines stay on the "
                                    "mouse")
        self.spin_window = QtWidgets.QSpinBox()
        self.spin_window.setRange(3, 99)
        self.spin_window.setValue(DEFAULT_WINDOW_SIZE)
        self.spin_window.setToolTip("Size of the box searched for the maximum, in pixels of the screen at ×1: zoomed "
                                    "in, the box grows with the transform (the same frequencies searched)")
        left = QtWidgets.QVBoxLayout()
        left.addLayout(form)
        left.addSpacing(6)
        left.addLayout(zoom)
        left.addWidget(self.chk_cross)
        left.addWidget(self.chk_follow)
        left.addSpacing(6)
        for button in (self.btn_reset, self.btn_measure, self.btn_filter, self.btn_undo, self.btn_psd, self.btn_exit):
            left.addWidget(button)
        left.addStretch(1)
        left.addWidget(self.chk_maximum)
        size_row = QtWidgets.QHBoxLayout()
        size_row.addWidget(QtWidgets.QLabel("Window size:"))
        size_row.addWidget(self.spin_window)
        size_row.addStretch(1)
        left.addLayout(size_row)

        # -- pictures ---------------------------------------------------------------------
        self.panel_image, self.panel_fft = FFTPanel(), FFTPanel()
        self.panel_filtered, self.panel_filtered_fft = FFTPanel(), FFTPanel()
        # (no tool tips on the pictures: they would cover the transform while measuring or filtering)
        self.btn_create_fft, self.btn_create_filtered, self.btn_create_filtered_fft = (
            QtWidgets.QPushButton("Create Window") for _ in range(3))
        self.btn_create_fft.setToolTip("Open the transform shown as an image window")
        self.btn_create_filtered.setToolTip(FILTERED_CREATE_TIP)
        self.btn_create_filtered_fft.setToolTip("Open the transform of the filtered image as an image window")
        self.pictures = _PictureGrid([[self.panel_image, self.panel_fft],
                                      [self.panel_filtered, self.panel_filtered_fft]],
                                     self.btn_create_fft, [self.btn_create_filtered, self.btn_create_filtered_fft])

        # -- status bar, one line (user's wish): k | real-space period — of the point measured, or (not measuring)
        # of the point under the mouse; the hints and the filters applied: in the main window's status bar (_tell).
        # (One line whatever is written: a text never resizes the window, nor its pictures.)
        self.status_bar = QtWidgets.QStatusBar()
        self.status_bar.setSizeGripEnabled(False)
        self.status_bar.setFixedHeight(self.fontMetrics().lineSpacing() + 8)
        self.label_k, self.label_real = _StatusField(), _StatusField()
        for label in (self.label_k, self.label_real):
            self.status_bar.addWidget(label, 1)
        top = QtWidgets.QHBoxLayout()
        top.addLayout(left)
        top.addWidget(self.pictures, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top, 1)
        layout.addWidget(self.status_bar)

        for name, key in DEFAULT_OPTIONS.items():
            self.set_option(name, key)
        self.combo_type.currentIndexChanged.connect(self._transform_changed)  # (Window: read when drawing)
        self._point_timer = QtCore.QTimer(self, singleShot=True, interval=POINT_DELAY_MS)
        self._point_timer.timeout.connect(self._point_window_changed)
        self.combo_point.currentIndexChanged.connect(lambda *_: self._point_timer.start())
        self.spin_radius.valueChanged.connect(lambda *_: self._point_timer.start())
        self.panel_image.pressed.connect(self._image_pressed)
        for combo in (self.combo_norm, self.combo_display):
            combo.currentIndexChanged.connect(lambda *_: self._show_transforms())
        self.combo_k.currentIndexChanged.connect(lambda *_: self._show_transforms())
        self.slider_zoom.valueChanged.connect(self._zoom_from_slider)
        self.spin_zoom.valueChanged.connect(self._zoom_from_spin)
        self.chk_cross.toggled.connect(self._show_cross)
        self.chk_maximum.toggled.connect(self.spin_window.setEnabled)
        self.chk_maximum.toggled.connect(lambda *_: self._remeasure())  # (the box shown or hidden at once)
        self.spin_window.valueChanged.connect(lambda *_: self._remeasure())
        self.btn_reset.clicked.connect(self.reset)
        self.btn_measure.toggled.connect(self._measure_toggled)
        self.btn_filter.toggled.connect(self._filter_toggled)
        self.btn_undo.clicked.connect(self.undo_filter)
        self.btn_psd.clicked.connect(self.open_psd)
        self.btn_exit.clicked.connect(self.close)
        self.btn_create_fft.clicked.connect(lambda: self._create("fft"))
        self.btn_create_filtered.clicked.connect(lambda: self._create("filtered"))
        self.btn_create_filtered_fft.clicked.connect(lambda: self._create("filtered_fft"))
        for panel in (self.panel_fft, self.panel_filtered_fft):
            panel.pressed.connect(lambda point, button, modifiers, p=panel: self._pressed(p, point, button, modifiers))
            panel.moved.connect(lambda point, modifiers, p=panel: self._moved(p, point, modifiers))
            panel.released.connect(lambda point, button, modifiers, p=panel: self._released(p, point, button))
        undo_area = QtGui.QShortcut(QtGui.QKeySequence("Backspace"), self)
        undo_area.activated.connect(self.remove_last_region)
        self.spin_window.setEnabled(self.chk_maximum.isChecked())
        self.spin_radius.setEnabled(False)
        self.spin_zoom.setValue(1.0)
        self._make_marks()
        self._lattice_overlay = _LatticeOverlay()  # (Snap lattice: over the image, bottom left)
        self.panel_filtered.box.addItem(self._lattice_overlay, ignoreBounds=True)
        self._update_snap_item()
        # the point under the mouse: on the image and the filtered image (and the image window's map)
        self._cursors = {panel: _Cursor(panel.box) for panel in (self.panel_image, self.panel_filtered)}
        for panel in (self.panel_image, self.panel_filtered):
            panel.moved.connect(lambda point, _modifiers, p=panel: self._image_hovered(p, point))
        self._follow_timer = QtCore.QTimer(self, singleShot=True, interval=FOLLOW_DELAY_MS)
        self._follow_timer.timeout.connect(self.follow_now)
        self._zoom_timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._zoom_timer.timeout.connect(self._apply_zoom)
        self._dynamic_timer = QtCore.QTimer(self, singleShot=True, interval=DYNAMIC_DELAY_MS)
        self._dynamic_timer.timeout.connect(self.update_dynamic)
        self.combo_filter.currentIndexChanged.connect(self._filter_mode_changed)
        self.chk_follow.toggled.connect(self._follow_toggled)
        if hasattr(window, "displayed_changed"):
            window.displayed_changed.connect(self._source_changed)
        window.destroyed.connect(self._source_closed)
        self._connect_plot()

        self.panel_image.show_values(self._image_values(), self._lut(), self.source.levels, self._image_rect(),
                                     self._true_proportions())
        self._transform_changed()
        # opened just large enough: the boxes as high as the controls beside them — no empty band below them
        self.pictures.preferred_side = self.pictures.side_for_height(left.sizeHint().height())
        self.resize(self.sizeHint())

    # -------------------------------------------------------------------- helpers
    @staticmethod
    def _combo(items: dict[str, tuple[str, str]], tip: str) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        for key, (text, item_tip) in items.items():
            combo.addItem(text, key)
            if item_tip:
                combo.setItemData(combo.count() - 1, item_tip, QtCore.Qt.ItemDataRole.ToolTipRole)
        combo.setToolTip(tip)
        return combo

    def option(self, name: str) -> str:
        """The key chosen in a box: "normalization", "filter", "window", "display", "type" or "k"."""
        return self._combos()[name].currentData()

    def set_option(self, name: str, key: str) -> None:
        combo = self._combos()[name]
        combo.setCurrentIndex(max(0, combo.findData(key)))

    def point_weights(self) -> np.ndarray | None:
        """Window on the image: its weights over the image (first row on top); None: the whole image as it is."""
        kind = self.combo_point.currentData()
        if kind in (None, "none") or not self.combo_point.isEnabled():
            return None
        return fourier2d.point_window(self.source.data.shape, self.source.step, self.point_centre,
                                      self.spin_radius.value(), kind)

    def set_point_centre(self, x: float, y: float) -> None:
        """The centre of the window on the image: (x from the image's left edge, y from its bottom edge), kept on the
        image; the transform again."""
        rect = self._image_rect()
        self.point_centre = (min(max(x, rect.left()), rect.right()), min(max(y, rect.top()), rect.bottom()))
        self._point_window_changed()

    def _image_pressed(self, point: QtCore.QPointF, button, _modifiers) -> None:
        """A click on the image (top left), with a Window on the image: its centre there."""
        if button == QtCore.Qt.MouseButton.LeftButton and self.point_weights() is not None:
            self.set_point_centre(point.x(), point.y())

    def _point_window_changed(self) -> None:
        """The window on the image chosen, resized or moved: the transforms again (the same k: the areas, filters and
        measurement stay), its circle on the image."""
        self._point_timer.stop()
        self.spin_radius.setEnabled(self.combo_point.currentData() not in (None, "none"))
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self._compute_transform()
            self._update_filtered()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._show_point_marks()
        self._remeasure()
        weights = self.point_weights()
        if weights is not None:
            unit = self.source.units[0]
            x, y = self.point_centre
            self._tell(f"2D FFT of the image in a {POINT_WINDOWS[self.combo_point.currentData()][0]} window of radius "
                       f"{self.spin_radius.value():.4g} {unit} centred at ({x:.4g}, {y:.4g}) {unit} — click the image "
                       "to move it")

    def _compute_transform(self) -> None:
        """The transform of the image (windowed: Window on the image) for the FFT type chosen."""
        self.transform = fourier2d.forward(self.source.data, self.source.step, "rectangle", self.option("type"),
                                           weights=self.point_weights())
        self._whole = None

    def _whole_transform(self) -> fourier2d.Transform:
        """The transform of the whole image as it is (the filters apply to it): computed when first needed."""
        if self.point_weights() is None:
            return self.transform
        if self._whole is None or self._whole.fft_type != self.transform.fft_type:
            self._whole = fourier2d.forward(self.source.data, self.source.step, "rectangle", self.option("type"))
        return self._whole

    def _show_point_marks(self) -> None:
        """The circle of the window on the image and a cross on its centre (none without a window)."""
        box = self.panel_image.box
        for item in self._point_marks:
            box.removeItem(item)
        self._point_marks = []
        if self.point_weights() is None:
            return
        x, y = self.point_centre
        radius = self.spin_radius.value()
        angles = np.linspace(0.0, 2 * math.pi, 181)
        circle = _curve(list(zip(x + radius * np.cos(angles), y + radius * np.sin(angles))), POINT_COLOUR,
                        dashed=True)
        arm = radius / 8
        cross = [_curve([(x - arm, y), (x + arm, y)], POINT_COLOUR), _curve([(x, y - arm), (x, y + arm)], POINT_COLOUR)]
        for item in (circle, *cross):
            item.setZValue(20)
            box.addItem(item, ignoreBounds=True)
            self._point_marks.append(item)

    def _combos(self) -> dict[str, QtWidgets.QComboBox]:
        return dict(zip(SETTINGS_KEYS, (self.combo_norm, self.combo_filter, self.combo_window, self.combo_display,
                                        self.combo_type, self.combo_k)))

    def _lut(self) -> np.ndarray:
        return self._lut_table

    def _same_units(self) -> bool:
        return self.source.units[0] == self.source.units[1]

    def _true_proportions(self, k_space: bool = False) -> bool:
        """The pictures in their true proportions when X and Y are in one unit (lengths, or pixels) — a transform
        when both its axes are k (2D-FFT); else every data point a square (:meth:`FFTPanel.show_values`)."""
        return self._same_units() and (not k_space or len(FFT_TYPES[self.option("type")][1]) == 2)

    def _image_rect(self) -> QtCore.QRectF:
        rows, cols = self.source.data.shape
        dy, dx = self.source.step
        return QtCore.QRectF(0.0, 0.0, cols * dx, rows * dy)

    def _image_values(self) -> np.ndarray:
        """The image as the pictures take it (rows from the bottom), made once for each image."""
        if self._flipped is None or self._flipped[0] is not self.source.data:
            self._flipped = (self.source.data, self.source.data[::-1])
        return self._flipped[1]

    def snap_mode(self) -> bool:
        """Snap lattice chosen in the Filter list: the areas drawn make a lattice, not a filter."""
        return self.option("filter") == "snap"

    def snap_possible(self) -> bool:
        """Snap lattice needs a 2D-FFT of an image whose X and Y are in one unit (a lattice of lengths, or pixels)."""
        return self.option("type") == "2d" and self._same_units()

    def _update_snap_item(self) -> None:
        """Snap lattice in the Filter list: greyed when it is not possible (chosen then: Pass instead)."""
        model = self.combo_filter.model()
        item = model.item(self.combo_filter.findData("snap")) if hasattr(model, "item") else None
        possible = self.snap_possible()
        if item is not None:
            item.setEnabled(possible)
            item.setToolTip(FILTER_TIPS["snap"] if possible else SNAP_UNAVAILABLE)
        if not possible and self.snap_mode():
            self.set_option("filter", "pass")

    def k_factor(self) -> float:
        return K_CONVENTIONS[self.option("k")][1]

    def k_unit(self) -> str:
        return f"1/{self.source.units[0]}"

    def _scales(self) -> tuple[float, float]:
        """Factors from the transform's coordinates (k = 1/wavelength) to the displayed ones (along X, along Y)."""
        axes = FFT_TYPES[self.option("type")][1]
        c = self.k_factor()
        return (c if 1 in axes else 1.0, c if 0 in axes else 1.0)

    def to_display(self, point: tuple[float, float]) -> tuple[float, float]:
        sx, sy = self._scales()
        return point[0] * sx, point[1] * sy

    def from_display(self, point: QtCore.QPointF) -> tuple[float, float]:
        sx, sy = self._scales()
        return point.x() / sx, point.y() / sy

    def _region_display(self, region: dict) -> dict:
        sx, sy = self._scales()
        if region["shape"] == "circle":
            return {"shape": "circle", "centre": self.to_display(region["centre"]), "radius": region["radius"] * sx}
        u0, v0, u1, v1 = region["corners"]
        return {**region, "corners": (u0 * sx, v0 * sy, u1 * sx, v1 * sy)}

    def _transform_rect(self, transform: fourier2d.Transform) -> QtCore.QRectF:
        sx, sy = self._scales()
        u, v = transform.axis_values(1) * sx, transform.axis_values(0) * sy
        du = (u[1] - u[0]) if len(u) > 1 else 1.0
        dv = (v[1] - v[0]) if len(v) > 1 else 1.0
        return QtCore.QRectF(u[0] - du / 2, v[0] - dv / 2, len(u) * du, len(v) * dv)

    def displayed(self, transform: fourier2d.Transform) -> np.ndarray:
        """The values shown of ``transform`` (rows from the bottom), after the normalization."""
        return fourier2d.normalized(transform.display(self.option("display")), self.option("normalization"))

    def _display_values(self, transform: fourier2d.Transform) -> tuple[np.ndarray, tuple[float, float]]:
        """:meth:`displayed` and its colour range, computed once for the options chosen; only those of the transforms
        shown, in these options, are kept (a 4096 × 4096 transform: ~130 MB each)."""
        key = (id(transform), self.option("display"), self.option("normalization"))
        entry = self._display_cache.get(key)
        if entry is None or entry[0] is not transform:
            values = self.displayed(transform)
            entry = (transform, values, data_levels(values))
            current = (self.transform, self.filtered_transform)
            self._display_cache = {k: e for k, e in self._display_cache.items()
                                   if k[1:] == key[1:] and any(e[0] is t for t in current)}
            self._display_cache[key] = entry
        return entry[1], entry[2]

    # ------------------------------------------------------------------- transforms
    def _transform_changed(self, *_args) -> None:
        """A new FFT type: transform again (the image as it is: the Window shapes the areas of the filter, it is
        not applied to the image); the areas, filters and measurement go (other k)."""
        fft_type = self.option("type")
        if self.transform is not None and self.transform.fft_type == fft_type:
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self._compute_transform()
            if self.filters or self.regions or self.measured or self.lattice is not None:
                self._tell("New FFT type: the areas, filters, lattice and measurement were removed")
            self.filters, self.regions = [], []
            self._drop_lattice()
            self._clear_measurement()
            self._update_snap_item()
            self._update_filtered()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _update_filtered(self) -> None:
        if self.filters:  # (on the whole image; its transform shown as the image's: windowed or not)
            whole = self._whole_transform()
            coefficients = fourier2d.filtered_coefficients(whole, self.filters)
            self.filtered_image = fourier2d.inverse(whole, coefficients)
            self.filtered_transform = fourier2d.forward(self.filtered_image, self.source.step, "rectangle",
                                                        self.option("type"), weights=self.point_weights())
            self._filtered_shown = (self.filtered_image[::-1], data_levels(self.filtered_image))
        else:
            self.filtered_image = self.filtered_transform = self._filtered_shown = None
        if self.dynamic_active():  # (the areas being drawn, after the filters as they are now)
            self.update_dynamic()
        else:
            self.dynamic_image = self._dynamic_shown = None
        self._update_lattice()
        self._show_transforms()

    def mode(self) -> str | None:
        """"measure", "filter" or None."""
        return "measure" if self.btn_measure.isChecked() else "filter" if self.btn_filter.isChecked() else None

    def canvas_transform(self) -> fourier2d.Transform | None:
        """The transform of the bottom-right picture: the filtered image's, else (Measure, Filter) a copy of the
        transform; None: the picture is empty."""
        if self.filtered_transform is not None:
            return self.filtered_transform
        return self.transform if self.mode() else None

    def _panel_transform(self, panel: FFTPanel) -> fourier2d.Transform | None:
        return self.transform if panel is self.panel_fft else self.canvas_transform()

    def _show_transforms(self) -> None:
        lut = self._lut()
        for panel, transform in ((self.panel_fft, self.transform), (self.panel_filtered_fft, self.canvas_transform())):
            if transform is None:
                panel.clear_picture()
                continue
            values, levels = self._display_values(transform)
            # (each screen pixel: the brightest point under it, so that no spot is lost; a phase: one of them)
            pooling = "sample" if self.option("display") == "phase" else "max" if levels[0] >= 0 else "extreme"
            panel.show_values(values, lut, levels, self._transform_rect(transform),
                              self._true_proportions(k_space=True), pooling)
        self._show_filtered_picture(lut)
        self._apply_zoom()
        self._show_cross(self.chk_cross.isChecked())
        self._draw_overlays()
        self._update_buttons()
        if self.measured is not None:  # (another k convention: other numbers, and the marks elsewhere)
            self._show_measurement(self.measured[1])
        self._show_measure_marks(self._measure_cursor if self.measured and self.mode() == "measure" else None,
                                 self._measure_box)
        self._show_filter_marker(None)
        self._show_peak_marks()

    def _show_filtered_picture(self, lut: np.ndarray | None = None) -> None:
        """The bottom-left picture: the image filtered by the areas being drawn (Dynamic pass / cut), else the image
        as it is under its lattice (Snap lattice), else the image filtered by the filters applied, else none."""
        lattice = self.lattice_shown()
        shown = self._dynamic_shown if self.dynamic_active() else None
        if lattice:  # (the image before the FFT, user's wish: the lattice of its peaks over it)
            shown = (self._image_values(), self.source.levels)
        shown = shown if shown is not None else self._filtered_shown
        if shown is None:
            self.panel_filtered.clear_picture()
        else:
            had_picture = self.panel_filtered.has_picture()
            values, levels = shown
            self.panel_filtered.show_values(values, self._lut() if lut is None else lut, levels, self._image_rect(),
                                            self._true_proportions())
            if not had_picture:
                self._apply_zoom()
        self._lattice_overlay.set_lattice(self.lattice if lattice and self.panel_filtered.has_picture() else None,
                                          self._image_rect())
        self._update_buttons()

    def _update_buttons(self) -> None:
        filtered = self.filtered_image is not None or (self.dynamic_active() and self.dynamic_image is not None)
        lattice = self.lattice_shown()
        self.btn_undo.setEnabled(bool(self.filters) or self.lattice is not None)
        self.btn_create_filtered.setEnabled(filtered or lattice)
        self.btn_create_filtered.setToolTip(LATTICE_CREATE_TIP if lattice else FILTERED_CREATE_TIP)
        self.btn_create_filtered_fft.setEnabled(filtered)

    # ----------------------------------------------------- Dynamic pass / cut (user's wish)
    def dynamic(self) -> bool:
        """Dynamic pass or Dynamic cut chosen: the filtered image follows the areas while they are drawn."""
        return str(self.option("filter")).startswith("dynamic_")

    def filter_mode(self) -> str:
        """"pass" or "cut": what the areas do (Dynamic pass: pass)."""
        return str(self.option("filter")).replace("dynamic_", "")

    def dynamic_active(self) -> bool:
        """Drawing areas with Dynamic pass / cut: the bottom-left picture shows their filter at once."""
        return self.dynamic() and self.mode() == "filter"

    def _dynamic_regions(self) -> list[dict]:
        return self.regions + ([self._dynamic_preview] if self._dynamic_preview else [])

    def _schedule_dynamic(self, preview: dict | None = None) -> None:
        """The filtered image again a moment later (during a drag: once the mouse pauses, a few times a second)."""
        self._dynamic_preview = preview
        if self.dynamic_active():
            self._dynamic_timer.start()

    def update_dynamic(self) -> None:
        """Dynamic pass / cut: the image filtered by the filters applied and, after them, by the areas drawn (and the
        one being dragged) — kept (pass) or removed (cut) —, shown bottom left; no area: the filters applied alone."""
        self._dynamic_timer.stop()
        regions = self._dynamic_regions() if self.dynamic_active() and self.transform is not None else []
        if regions:
            whole = self._whole_transform()
            coefficients = fourier2d.filtered_coefficients(whole, self.filters + [(self.filter_mode(), regions)])
            self.dynamic_image = fourier2d.inverse(whole, coefficients)
            self._dynamic_shown = (self.dynamic_image[::-1], data_levels(self.dynamic_image))
        else:
            self.dynamic_image = self._dynamic_shown = None
        self._show_filtered_picture()

    def _dynamic_filters(self) -> list[tuple[str, list[dict]]]:
        """The filters of the picture shown bottom left: those applied, and the areas drawn (Dynamic pass / cut)."""
        regions = self._dynamic_regions()
        if self.dynamic_active() and self.dynamic_image is not None and regions:
            return self.filters + [(self.filter_mode(), [dict(r) for r in regions])]
        return list(self.filters)

    def _filter_mode_changed(self, *_args) -> None:
        """Dynamic pass / cut chosen: the areas are drawn at once (Filter on) and their filter shown as they are; Pass /
        Cut: the areas drawn wait for the right-click again."""
        if self.dynamic():
            if self.btn_filter.isChecked():
                self.update_dynamic()
            else:
                self.btn_filter.setChecked(True)  # (Filter on: the copy of the transform to draw on)
        else:
            self._dynamic_preview = None
            self.dynamic_image = self._dynamic_shown = None
            self._show_filtered_picture()
        self._show_peak_marks()  # (Snap lattice: the peaks of its areas marked; other filters: not)

    # ------------------------------------------------ Follow the image window (user's wish)
    def following(self) -> bool:
        """The window keeps in step with its image window: its box ticked, that window still open."""
        return self._window is not None and self.chk_follow.isChecked()

    def _follow_toggled(self, on: bool) -> None:
        if on:
            self.follow_now()  # (the image as its window shows it now)
        else:
            self._place_cursors(None)
        self._apply_zoom()

    def _source_changed(self, *_args) -> None:
        """What the image window shows changed (a step, another channel, frame or map): the transform again, a moment
        later (a slider dragged: once it pauses)."""
        if self.following():
            self._follow_timer.start()

    def follow_now(self) -> None:
        """The image window's picture as it is now: its transforms (see the module's description)."""
        self._follow_timer.stop()
        if not self.following():
            return
        try:
            source = fft_source(self._window)
        except (ValueError, RuntimeError, AttributeError, IndexError) as exc:
            self._tell(f"2D FFT: the image could not be followed ({exc})")
            return
        if min(source.data.shape) < 2:
            return
        self._connect_plot()  # (a window may show its map in another plot now)
        self.set_source(source)

    def set_source(self, source: FFTSource) -> None:
        """Another image (Follow the image window): its transforms, with the options, the areas, the filters (applied
        again), the point measured and the centre of the Window on the image kept — frequencies and places — unless
        the image is in other units."""
        old = self.source
        self.source = source
        self.setWindowTitle(f"2D FFT filter — {source.name}")
        self._lut_table = colormaps.lookup_table(source.colormap, reverse=source.reverse)
        if source.units != old.units:  # (k no longer the same frequencies)
            if self.filters or self.regions or self.measured or self.lattice is not None:
                self._tell("2D FFT: the image is in other units — the areas, filters, lattice and measurement were "
                           "removed")
            self.filters, self.regions = [], []
            self._drop_lattice()
            self._clear_measurement()
        rows, cols = source.data.shape
        dy, dx = source.step
        self.spin_radius.blockSignals(True)
        self.spin_radius.setRange(dx * 0.5, math.hypot(cols * dx, rows * dy))
        self.spin_radius.setSuffix(f" {source.units[0]}")
        self.spin_radius.blockSignals(False)
        same = self._same_units()
        self.combo_point.setEnabled(same)
        self.combo_point.setToolTip(self._point_tip if same else POINT_UNITS_TIP)
        self._update_snap_item()
        rect = self._image_rect()
        x, y = self.point_centre
        self.point_centre = (min(max(x, rect.left()), rect.right()), min(max(y, rect.top()), rect.bottom()))
        self._display_cache = {}
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self._compute_transform()
            self.panel_image.show_values(self._image_values(), self._lut(), source.levels, rect,
                                         self._true_proportions())
            self._update_filtered()  # (the filters applied again, the lattice made again from its areas)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._show_point_marks()
        self._remeasure()

    def _connect_plot(self) -> None:
        """The image window's map: its cursor and its zoom followed (connected once; again for another map)."""
        try:
            plot = self._window.map_plot() if self._window is not None else None
        except RuntimeError:  # (the window is gone)
            plot = None
        if plot is self._plot:
            return
        self._disconnect_plot()
        if plot is not None:
            self._plot = plot
            plot.hovered.connect(self._map_hovered)
            plot.plot.vb.sigRangeChanged.connect(self._map_zoomed)
            self._map_cursor = _Cursor(plot.plot.vb, plot.to_view)

    def _disconnect_plot(self) -> None:
        plot, self._plot = self._plot, None
        if plot is None:
            return
        for signal, slot in ((plot.hovered, self._map_hovered), (plot.plot.vb.sigRangeChanged, self._map_zoomed)):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):  # (the map is gone already)
                pass
        if self._map_cursor is not None:
            self._map_cursor.remove()
            self._map_cursor = None

    def _source_closed(self, *_args) -> None:
        """The image window was closed: the window keeps the image as it is (its Follow box greyed)."""
        self._follow_timer.stop()
        self._window = self._plot = self._map_cursor = None  # (its map went with it: nothing to remove)
        self.chk_follow.setEnabled(False)
        self.chk_follow.setToolTip("The image window was closed: this window keeps the image as it was")
        self._place_cursors(None)
        self._apply_zoom()

    def _release_source(self) -> None:
        """This window closes: let go of the image window (its signals, the cross on its map)."""
        self._follow_timer.stop()
        self._disconnect_plot()
        window, self._window = self._window, None
        if window is None:
            return
        for name, slot in (("displayed_changed", self._source_changed), ("destroyed", self._source_closed)):
            try:
                getattr(window, name).disconnect(slot)
            except (RuntimeError, TypeError, AttributeError):
                pass

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self._release_source()
        super().closeEvent(event)

    def done(self, result: int) -> None:  # (Esc closes a dialog without closeEvent)
        self._release_source()
        super().done(result)

    def _map_fraction(self, x: float, y: float) -> tuple[float, float] | None:
        """The point (x, y) of the image window's map (axis units) as (from the left, from the top) fractions of its
        frame."""
        data = self._plot.data if self._plot is not None else None
        if data is None or min(data.shape) < 1:
            return None
        row, col = self._plot.pixel_coordinates(QtCore.QPointF(x, y))
        rows, cols = data.shape
        return (col + 0.5) / cols, (row + 0.5) / rows

    def _image_point(self, fx: float, fy: float) -> tuple[float, float]:
        """(from the left, from the top) fractions as a point of the image here (y from the bottom)."""
        rect = self._image_rect()
        return rect.left() + fx * rect.width(), rect.top() + (1.0 - fy) * rect.height()

    def _map_hovered(self, hit) -> None:
        """The mouse over the image window's map (Follow): the same point on the image and the filtered image."""
        fraction = self._map_fraction(hit[0], hit[1]) if hit is not None and self.following() else None
        self._place_cursors(fraction, skip="map")

    def _image_hovered(self, panel: FFTPanel, point: QtCore.QPointF | None) -> None:
        """The mouse over the image or the filtered image: the same point on the other one and (Follow) on the map."""
        rect = self._image_rect()
        fraction = None
        if point is not None and rect.width() > 0 and rect.height() > 0:
            fx, fy = (point.x() - rect.left()) / rect.width(), 1.0 - (point.y() - rect.top()) / rect.height()
            fraction = (fx, fy) if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0 else None
        self._place_cursors(fraction, skip=panel)

    def _place_cursors(self, fraction: tuple[float, float] | None, skip=None) -> None:
        """The crosses at ``fraction`` (from the left, from the top) of the image: on the image, the filtered image
        (when there is one) and — following — the image window's map, but not on ``skip`` (the picture under the
        mouse, or "map"); None: hidden."""
        for panel, cursor in getattr(self, "_cursors", {}).items():
            if fraction is not None and panel is not skip and panel.has_picture():
                cursor.place(*self._image_point(*fraction))
            else:
                cursor.place(None)
        if self._map_cursor is not None:
            if fraction is None or skip == "map" or not self.following() or self._plot is None:
                self._map_cursor.place(None)
            else:
                x0, y0, width, height = self._plot.extent
                self._map_cursor.place(x0 + fraction[0] * width, y0 + (1.0 - fraction[1]) * height)

    def _map_zoomed(self, *_args) -> None:
        if self.following():
            self._zoom_timer.start()

    def map_part(self) -> tuple[float, float, float, float] | None:
        """The part of the image its window shows (Follow): (left, right, top, bottom) fractions of its frame; None:
        not followed."""
        if not self.following() or self._plot is None:
            return None
        return self._plot.view_fractions()

    def _image_part(self, whole: QtCore.QRectF) -> QtCore.QRectF:
        """The part of the image (or filtered image) ``whole`` shown: its window's zoom (Follow), else the whole."""
        part = self.map_part()
        if part is None:
            return whole
        left, right, top, bottom = part
        return QtCore.QRectF(whole.left() + left * whole.width(), whole.top() + (1.0 - bottom) * whole.height(),
                             (right - left) * whole.width(), (bottom - top) * whole.height())

    # ------------------------------------------------------------------------- zoom
    def zoom(self) -> float:
        return self.spin_zoom.value()

    def set_zoom(self, factor: float) -> None:
        self.spin_zoom.setValue(factor)

    def _zoom_from_slider(self, position: int) -> None:
        factor = ZOOM_MAX ** (position / ZOOM_STEPS)
        if abs(factor - self.spin_zoom.value()) > 0.005:
            self.spin_zoom.setValue(factor)

    def _zoom_from_spin(self, factor: float) -> None:
        self.slider_zoom.blockSignals(True)
        self.slider_zoom.setValue(round(math.log(max(factor, 1.0)) / math.log(ZOOM_MAX) * ZOOM_STEPS))
        self.slider_zoom.blockSignals(False)
        self._apply_zoom()

    def _zoomed_part(self, whole: QtCore.QRectF, factor: float) -> QtCore.QRectF:
        """The part of a transform's picture ``whole`` shown at zoom ``factor``: its centre (k = 0) enlarged (1D
        types: along k only)."""
        axes = FFT_TYPES[self.option("type")][1]
        part = QtCore.QRectF(whole)
        if 1 in axes:
            half = max(abs(whole.left()), abs(whole.right())) / factor
            part.setLeft(-half)
            part.setRight(half)
        if 0 in axes:
            half = max(abs(whole.top()), abs(whole.bottom())) / factor
            part.setTop(-half)
            part.setBottom(half)
        return part

    def _apply_zoom(self) -> None:
        """The transforms' centre (k = 0) enlarged ``zoom`` times (1D types: along k only)."""
        factor = self.zoom()
        for panel in (self.panel_fft, self.panel_filtered_fft):
            if panel.extent is not None:
                panel.show_part(self._zoomed_part(panel.extent, factor))
        for panel in (self.panel_image, self.panel_filtered):
            if panel.extent is not None:
                panel.show_part(self._image_part(panel.extent))

    def _show_cross(self, shown: bool) -> None:
        """The dashed lines through k = 0 (2D: both; 1D: across the k axis)."""
        axes = FFT_TYPES[self.option("type")][1]
        for panel in (self.panel_fft, self.panel_filtered_fft):
            vertical, horizontal = panel.cross
            vertical.setVisible(shown and panel.has_picture() and 1 in axes)
            horizontal.setVisible(shown and panel.has_picture() and 0 in axes)

    # ------------------------------------------------------------ Measure, Filter: modes
    @staticmethod
    def _set_checked(button: QtWidgets.QPushButton, checked: bool) -> None:
        button.blockSignals(True)
        button.setChecked(checked)
        button.blockSignals(False)

    def _measure_toggled(self, on: bool) -> None:
        """Measure on: the copy of the transform appears bottom right, the marks follow the mouse (Filter goes off;
        its areas not applied yet wait for the next Filter)."""
        self._drawing = None
        self.measure_fixed = False
        if on and self.btn_filter.isChecked():
            self._set_checked(self.btn_filter, False)
        if not on:
            self._clear_measurement()
        self._show_transforms()
        if on:
            self._tell("2D FFT Measure: move the mouse over the transform (k and λ at the bottom of its window); "
                       "a click fixes the point")

    def _filter_toggled(self, on: bool) -> None:
        """Filter on: the copy of the transform appears bottom right to choose the frequencies on; off (the button
        again, or a right-click — Pass / Cut only): the areas drawn are applied."""
        self._drawing = None
        self._dynamic_preview = None
        if on:
            if self.btn_measure.isChecked():
                self._set_checked(self.btn_measure, False)
                self.measure_fixed = False
                self._clear_measurement()
            if self.dynamic():
                self.update_dynamic()  # (the areas already drawn: their filter at once)
            self._show_transforms()
            if self.dynamic():
                self._tell(f"2D FFT {FILTER_MODES[self.option('filter')]} ({FFT_WINDOWS[self.option('window')][0]}): "
                           "drag from the centre of a spot — the filtered image (bottom left) follows the area as it "
                           "is drawn; Backspace removes the last area, right-click all of them (draw again); Filter "
                           "again keeps the filter")
            elif self.snap_mode():
                self._tell("2D FFT Snap lattice: drag around a Bragg peak (two or three peaks of the lattice, of "
                           "different directions), click for a small area — each peak is marked with its period; "
                           "right-click makes the lattice")
            else:
                self._tell(f"2D FFT Filter ({FILTER_MODES[self.option('filter')]}, "
                           f"{FFT_WINDOWS[self.option('window')][0]}): drag from the centre of a spot, click for a "
                           "small area; right-click applies")
        elif self.regions:
            self.apply_filter()
        else:
            self.dynamic_image = self._dynamic_shown = None
            self._show_transforms()

    # --------------------------------------------------------------- the mouse
    def _pressed(self, panel: FFTPanel, point: QtCore.QPointF, button, modifiers) -> None:
        mode = self.mode()
        if mode == "measure":
            if button in (QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.RightButton):
                self.measure_fixed = not self.measure_fixed  # a click fixes the point, another one frees it
                self.measure(panel, self.from_display(point), announce=self.measure_fixed)  # (fixed: its values)
                if not self.measure_fixed:
                    self._tell("2D FFT Measure: move the mouse over the transform")
        elif mode == "filter":
            if button == QtCore.Qt.MouseButton.RightButton and self.dynamic():
                self.restart_areas()  # (Dynamic pass / cut, user's wish: the drawing starts again)
                self._show_filter_marker(self.from_display(point))
            elif button == QtCore.Qt.MouseButton.RightButton:
                self.btn_filter.setChecked(False)  # finished: the areas are applied
            elif button == QtCore.Qt.MouseButton.LeftButton:  # the centre of the area
                self._drawing = (point, bool(modifiers & QtCore.Qt.KeyboardModifier.ShiftModifier))
                self._show_filter_marker(self.from_display(point), drawing=True)

    def _moved(self, panel: FFTPanel, point: QtCore.QPointF | None, modifiers) -> None:
        mode = self.mode()
        if point is None:  # the mouse left the picture (Measure: the last point stays)
            if mode != "measure":
                self.label_k.clear()
                self.label_real.clear()
            self._show_filter_marker(None)
            return
        at = self.from_display(point)
        if mode != "measure":  # not measuring: k and λ of the point under the mouse, in the same fields
            self.label_k.setText(self.measurement_texts(at)[0])
            self.label_real.setText(self.measurement_texts(at)[1])
        if mode == "measure" and not self.measure_fixed:
            self.measure(panel, at, announce=False)
        elif mode == "filter":
            if self._drawing is not None:
                centre, _square = self._drawing
                square = bool(modifiers & QtCore.Qt.KeyboardModifier.ShiftModifier)
                self._drawing = (centre, square)
                preview = self._region(centre, point, square)
                self._draw_overlays(preview=preview)
                self._show_filter_marker(self.from_display(centre), drawing=True)
                self._schedule_dynamic(preview)  # (Dynamic pass / cut: the filtered image follows the drag)
            else:
                self._show_filter_marker(at)

    def _released(self, panel: FFTPanel, point: QtCore.QPointF, button) -> None:
        if self._drawing is None or button != QtCore.Qt.MouseButton.LeftButton:
            return
        start, square = self._drawing
        self._drawing = None
        self.add_region(self._region(start, point, square))
        self._show_filter_marker(self.from_display(point))

    # --------------------------------------------------------------- areas, filter
    def _pixel(self) -> tuple[float, float]:
        """One pixel of the transform in its coordinates (along X, along Y)."""
        u, v = self.transform.axis_values(1), self.transform.axis_values(0)
        return (abs(u[1] - u[0]) if len(u) > 1 else 1.0, abs(v[1] - v[0]) if len(v) > 1 else 1.0)

    def _area(self, corners: tuple[float, float, float, float]) -> dict:
        """The area of the Window chosen in a box (the transform's coordinates): Rectangle the box; every other window
        the ellipse inscribed in it (2D-FFT), with the window's weight from its centre to its edge (Ellipse: none).
        1D-FFT: bands, the box with the window's weight along k."""
        window = self.option("window")
        if self.option("type") != "2d":  # (1D: bands across the lines, the window along k only)
            return {"shape": "rect", "corners": tuple(float(c) for c in corners),
                    "window": "rectangle" if window == "ellipse" else window}
        return {"shape": "rect" if window == "rectangle" else "ellipse", "corners": tuple(float(c) for c in corners),
                "window": window}

    def _click_region(self, a: tuple[float, float]) -> dict:
        """The area of a click at ``a`` (the transform's coordinates): a small one of the Window chosen, or (1D) a
        band of a few pixels across the lines."""
        pu, pv = self._pixel()
        if self.option("type") == "2d":
            r = CLICK_RADIUS * max(pu, pv)
            return self._area((a[0] - r, a[1] - r, a[0] + r, a[1] + r))
        axes = FFT_TYPES[self.option("type")][1]
        extent = self.transform.axis_values(1 - axes[0])  # positions across the lines: all of them
        low, high = float(extent.min()), float(extent.max())
        if axes == (1,):
            return self._area((a[0] - CLICK_RADIUS * pu, low, a[0] + CLICK_RADIUS * pu, high))
        return self._area((low, a[1] - CLICK_RADIUS * pv, high, a[1] + CLICK_RADIUS * pv))

    def _region(self, centre: QtCore.QPointF, end: QtCore.QPointF, square: bool = False) -> dict:
        """The area dragged from its ``centre`` (the first click) out to ``end``, a corner of its box (display
        coordinates; ``square``: Shift, a box with equal sides), in the transform's coordinates; a click (no drag):
        :meth:`_click_region`."""
        a, b = self.from_display(centre), self.from_display(end)
        pu, pv = self._pixel()
        half_u, half_v = abs(b[0] - a[0]), abs(b[1] - a[1])
        if half_u < pu and half_v < pv:  # a click
            return self._click_region(a)
        if square:
            half_u = half_v = max(half_u, half_v)
        return self._area((a[0] - half_u, a[1] - half_v, a[0] + half_u, a[1] + half_v))

    def add_region(self, region: dict) -> None:
        """One more area for the next Filter (the transform's coordinates, see :func:`fourier2d.region_weights`)."""
        self.regions.append(region)
        self._draw_overlays()
        self._show_peak_marks()
        if self.dynamic_active():
            self._schedule_dynamic()
            self._tell(f"2D FFT: {len(self.regions)} area(s) drawn ({FILTER_MODES[self.option('filter')]}): the "
                       "filtered image follows them; Backspace removes the last one, right-click all of them (draw "
                       "again), Filter again keeps the filter")
        elif self.snap_mode():
            self._tell(f"2D FFT Snap lattice: {len(self.regions)} peak(s) chosen — right-click makes their lattice; "
                       "Backspace removes the last one")
        else:
            self._tell(f"2D FFT: {len(self.regions)} area(s) drawn: right-click applies them "
                       f"({FILTER_MODES[self.option('filter')]}); Backspace removes the last one")

    def remove_last_region(self) -> None:
        if self.regions:
            self.regions.pop()
            self._draw_overlays()
            self._show_peak_marks()
            self._schedule_dynamic()

    def restart_areas(self) -> None:
        """Dynamic pass / cut, right-click (user's wish): the areas drawn (and the one being dragged) go and the drawing
        starts again — Filter stays on, nothing is applied —; the filtered image (bottom left): the filters applied
        before alone, else none."""
        self.regions = []
        self._drawing = None
        self._dynamic_preview = None
        self._draw_overlays()
        self._show_peak_marks()
        self.update_dynamic()
        self._tell(f"2D FFT {FILTER_MODES[self.option('filter')]}: the areas removed — drag from the centre of a spot "
                   "to draw again; Filter again keeps the filter")

    def apply_filter(self) -> bool:
        """Filter: the areas drawn are kept (Pass) or removed (Cut), with their mirror images and the weight of
        their Window; the filtered image appears bottom left, the transform of it bottom right, Filter goes off (a
        lattice of Snap lattice goes: the filtered image is shown).  Snap lattice: :meth:`snap_lattice`."""
        if not self.regions:
            self._tell("2D FFT Snap lattice: first choose the Bragg peaks — Filter, then drag around two or three "
                       "spots of the lattice" if self.snap_mode() else
                       "2D FFT: first choose the frequencies — Filter, then drag over a spot of the transform")
            return False
        if self.snap_mode():
            return self.snap_lattice()
        self.filters.append((self.filter_mode(), [dict(r) for r in self.regions]))  # (Dynamic pass: a pass filter)
        self.regions = []
        self._drawing = None
        self._dynamic_preview = None
        self._set_checked(self.btn_filter, False)
        dropped = self._drop_lattice()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self._update_filtered()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._tell(fourier2d.filter_text(self.filters) + (" — the lattice (Snap lattice) removed" if dropped else ""))
        return True

    def undo_filter(self) -> None:
        """Undo Last Filter: the lattice of Snap lattice goes first (the filtered image, if any, shown again), else
        the last filter — the one before it is shown again; after the last one the bottom pictures go."""
        if self._drop_lattice():
            self._show_transforms()
            self._tell("2D FFT: the lattice (Snap lattice) removed")
        elif self.filters:
            self.filters.pop()
            self._update_filtered()
            self._tell(fourier2d.filter_text(self.filters) or "2D FFT: no filter")

    def reset(self) -> None:
        """Reset: no area, no filter, no lattice, no measurement, Measure and Filter off."""
        self.regions, self.filters = [], []
        self._drop_lattice()
        self._drawing = None
        self._dynamic_preview = None
        for button in (self.btn_measure, self.btn_filter):
            self._set_checked(button, False)
        self.measure_fixed = False
        self._clear_measurement()
        self._update_filtered()
        self._tell("2D FFT reset: no filter")

    # ------------------------------------------------------------------- Snap lattice (user's wish)
    def lattice_shown(self) -> bool:
        """A lattice of Snap lattice is shown over the image, bottom left (not while Dynamic pass / cut draws)."""
        return self.lattice is not None and not self.dynamic_active()

    def snap_lattice(self) -> bool:
        """Snap lattice: the lattice of the Bragg peaks in the areas drawn (:func:`.fft_lattice.snap_lattice`) drawn
        over the image bottom left, its peaks marked with their periods; Filter goes off.  Not possible (the peaks
        along one direction, none in the areas...): said so, and the areas stay to add to (Filter stays on)."""
        regions = [dict(r) for r in self.regions]
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            result = self._snap(regions)
        except ValueError as exc:
            self._set_checked(self.btn_filter, True)  # (the areas kept: a peak more, or one less)
            self._show_transforms()
            self._tell(f"2D FFT Snap lattice: {exc}")
            return False
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._set_lattice(result, regions)
        self.regions = []
        self._drawing = None
        self._set_checked(self.btn_filter, False)
        self._show_transforms()
        self._tell(f"2D FFT Snap lattice: {self.lattice_text()} — Create Window (bottom left) opens the image with "
                   "it; Process ▸ Lattice there moves it")
        return True

    def _snap(self, regions: list[dict]) -> fft_lattice.SnappedLattice:
        """The lattice of the peaks in ``regions``: on the transform shown (windowed: the window's centre the place its
        centre is looked for near, the peaks as found), else the peaks refined on the whole image, its centre near the
        image's centre.  ValueError: none."""
        if not self.snap_possible():
            raise ValueError(SNAP_UNAVAILABLE.split(": ", 1)[1])
        rows, cols = self.source.data.shape
        dy, dx = self.source.step
        weights = self.point_weights()
        near = self.point_centre if weights is not None else (cols * dx / 2, rows * dy / 2)
        return fft_lattice.snap_lattice(self.transform, self.source.data, self.source.step, regions, near,
                                        weights=weights, refine=weights is None)

    def _set_lattice(self, result: fft_lattice.SnappedLattice, regions: list[dict]) -> None:
        """The lattice made: drawn over the whole image when it has a few thousand sites there at most, else the sites
        around its centre; its Bragg peaks kept with it, each with its colour (:meth:`bragg_peaks`: its rows)."""
        rect = self._image_rect()
        settings = LatticeSettings(kind=result.kind, a=result.a, b=result.b, gamma=result.gamma,
                                   rotation=result.rotation, x=result.centre[0], y=result.centre[1], whole=True,
                                   circle_size=SNAP_CIRCLES, colour=COLOURS[0]).checked()
        settings.bragg = self.bragg_peaks(result, settings)
        geometry = lattice_geometry(settings, (rect.x(), rect.y(), rect.width(), rect.height()))
        if geometry.too_dense or len(geometry.sites) > SNAP_WHOLE_SITES:
            settings.whole, settings.cells = False, SNAP_CELLS
        self.lattice, self.lattice_result = settings, result
        self.lattice_regions = [dict(r) for r in regions]
        self._lattice_of = self.transform

    def bragg_peaks(self, result: fft_lattice.SnappedLattice,
                    settings: LatticeSettings) -> list[tuple[int, int, tuple[int, int, int]]]:
        """The peaks of the lattice (not those left out), each wave once with its colour (as marked on the transforms),
        as :attr:`.lattice.LatticeSettings.bragg` keeps them: (h, k) on the reciprocal vectors of ``settings``' V1, V2
        — the fitted wave n G₁ + m G₂, so the rows go through the lattice's sites."""
        v1, v2 = settings.vectors_xy()
        g1, g2 = result.reciprocal
        peaks, seen = [], set()
        for index, colour in zip(result.indices, self.peak_colours(result.peaks)):
            if index is None or colour is None:
                continue
            k = index[0] * np.asarray(g1) + index[1] * np.asarray(g2)
            h = (int(round(float(k @ v1))), int(round(float(k @ v2))))
            if h == (0, 0) or h in seen or (-h[0], -h[1]) in seen:
                continue
            seen.add(h)
            peaks.append((h[0], h[1], tuple(colour)))
        return peaks

    def _drop_lattice(self) -> bool:
        """No lattice any more (whether there was one)."""
        had = self.lattice is not None
        self.lattice = self.lattice_result = self._lattice_of = None
        self.lattice_regions = []
        return had

    def _update_lattice(self) -> None:
        """The lattice made on another transform (a new image followed, the Window on image moved): made again from its
        areas — the same frequencies —; no lattice there: removed, said so."""
        if not self.lattice_regions or self._lattice_of is self.transform:
            return
        try:
            result = self._snap(self.lattice_regions)
        except ValueError as exc:
            self._drop_lattice()
            self._tell(f"2D FFT Snap lattice: no lattice in this image ({exc}) — removed")
            return
        self._set_lattice(result, self.lattice_regions)

    def period_text(self, peak: tuple[float, float]) -> str:
        """The period in real space of a peak of the transform (user's wish: its size in real space), e.g.
        "λ = 7.19 Å"."""
        k = math.hypot(*self._k_components(peak))
        return f"λ = {length_text(1.0 / k, self.source.units[0])}" if k > 0 else "λ = ∞"

    def peak_colours(self, peaks: list[tuple[float, float] | None]) -> list[tuple[int, int, int] | None]:
        """The colour of each peak (None: no peak): one of :data:`PEAK_COLOURS` for each wave, in the order of the
        areas — a peak and its mirror image (two areas) one colour (:func:`.fft_lattice.same_waves`)."""
        return [None if wave is None else PEAK_COLOURS[wave % len(PEAK_COLOURS)]
                for wave in fft_lattice.same_waves(self.transform, peaks)]

    def peak_marks(self) -> list[tuple[tuple[float, float], str, QtGui.QColor]]:
        """(peak, its text, its colour) of the Bragg peaks marked on the transforms: Snap lattice being drawn, the
        peak in each area; else those of the lattice made — each wave once (circled with its mirror image), in its
        colour (the same as its rows of atoms on the lattice), a peak left out (not of the lattice) in red."""
        if self.transform is None or self.option("type") != "2d":
            return []
        if self.snap_mode() and self.mode() == "filter" and self.regions:
            peaks = [fft_lattice.peak_in_region(self.transform, region) for region in self.regions]
            indices = [()] * len(peaks)  # (not made yet: none left out)
        elif self.lattice_result is not None:
            peaks, indices = self.lattice_result.peaks, self.lattice_result.indices
        else:
            return []
        marks, shown = [], set()
        for peak, index, wave in zip(peaks, indices, fft_lattice.same_waves(self.transform, peaks)):
            if wave is None or wave in shown:  # (a second area on a wave — its mirror image —: marked already)
                continue
            shown.add(wave)
            text = self.period_text(peak)
            marks.append((peak, text, QtGui.QColor(*PEAK_COLOURS[wave % len(PEAK_COLOURS)])) if index is not None
                         else (peak, f"{text} — left out", LEFT_OUT_COLOUR))
        return marks

    def _show_peak_marks(self) -> None:
        """Snap lattice: the Bragg peaks (:meth:`peak_marks`) circled on the transforms shown, with their mirror images,
        each with its period λ in real space (user's wish)."""
        for box, item in self._peak_items:
            try:
                box.removeItem(item)
            except (RuntimeError, ValueError):
                pass
        self._peak_items = []
        marks = self.peak_marks()
        for panel in (self.panel_fft, self.panel_filtered_fft):
            if not panel.has_picture():
                continue
            for peak, text, colour in marks:
                spots = [self.to_display(peak), self.to_display(self.transform.mirror(peak))]
                for pen, width in ((QtGui.QColor(0, 0, 0), 3.5), (colour, 1.6)):  # (a dark halo: seen on any colour)
                    circles = pg.ScatterPlotItem([s[0] for s in spots], [s[1] for s in spots], size=PEAK_MARK_SIZE,
                                                symbol="o", pen=pg.mkPen(pen, width=width), brush=None, pxMode=True)
                    circles.setZValue(26)
                    panel.box.addItem(circles, ignoreBounds=True)
                    self._peak_items.append((panel.box, circles))
                label = pg.TextItem(text, color=colour, fill=pg.mkBrush(0, 0, 0, 170), anchor=(-0.12, 1.15))
                label.setPos(*spots[0])
                label.setZValue(27)
                panel.box.addItem(label, ignoreBounds=True)
                self._peak_items.append((panel.box, label))

    def lattice_text(self) -> str:
        """The lattice of Snap lattice in words: its kind and constants (as measured too), what it is close to without
        being it over the image, the peaks it is made of."""
        settings, result = self.lattice, self.lattice_result
        if settings is None or result is None:
            return ""
        unit = self.source.units[0]

        def length(value: float) -> str:
            return length_text(value, unit)

        kind = settings.kind
        if kind in ("hexagonal", "square"):
            values = f"a = {length(settings.a)}"
        elif kind == "oblique":
            values = f"|V1| = {length(settings.a)}, |V2| = {length(settings.b)}, angle {settings.gamma:.2f}°"
        else:
            values = f"a = {length(settings.a)}, b = {length(settings.b)}"
        text = f"{KINDS[kind]}, {values}, rotation {settings.rotation:.2f}°"
        if kind != "oblique":
            v1, v2 = result.vectors
            angle = math.degrees(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], float(v1 @ v2)))
            text += (f" (as measured: |V1| = {length(float(np.hypot(*v1)))}, |V2| = {length(float(np.hypot(*v2)))}, "
                     f"angle {angle:.2f}°)")
        closer = result.more_symmetric()
        if closer is not None:
            text += (f"; not {KINDS[closer[0]].split(' (')[0].lower()} over this image (its sites up to "
                     f"{closer[1]:.2g} nearest-neighbour distances off)")
        text += f"; from {result.waves} Bragg peak{'s' if result.waves != 1 else ''}"
        left = sum(1 for p, i in zip(result.peaks, result.indices) if p is not None and i is None)
        empty = sum(1 for p in result.peaks if p is None)
        if left:
            text += f", {left} left out (not of the lattice)"
        if empty:
            text += f", {empty} area{'s' if empty != 1 else ''} without a peak"
        return text

    def lattice_window(self) -> tuple[ImageData, dict]:
        """Snap lattice's Create Window: the image as it is (the one transformed) with its lattice, as a new image
        window keeps it — in its map's units and frame, the same sites on the same pixels — to move in Process ▸
        Lattice there (its constants and rotation kept)."""
        if not self.lattice_shown():
            raise ValueError("No lattice yet: choose Snap lattice, draw areas around Bragg peaks, then Filter")
        base = self.source.dataset
        x, y = self.lattice.x, self.lattice.y
        unit = self.source.units[0]
        info = {**(base.info or {}), "Lattice (2D FFT, Snap lattice)":
                f"{self.lattice_text()}; a site at ({x:.4g}, {y:.4g}) {unit} from the bottom-left corner"}
        dataset = dataclasses.replace(base, name=f"{self.source.name} (FFT lattice)", info=info)
        frame = image_extent(dataset, np.shape(base.channels[0].data))
        settings = lattice_in_frame(self.lattice, self._image_rect(), frame)
        state = {**self._state(), "map": {"lattices": {"frame": [float(v) for v in frame],
                                                       "lattices": [settings.to_dict()]}}}
        return dataset, state

    def _tell(self, text: str) -> None:
        """A message — a hint, the filters applied — in the main window's status bar (this window's own status bar:
        one line for k and λ, user's wish)."""
        self.status.emit(text)

    def _draw_overlays(self, preview: dict | None = None) -> None:
        """Filter: the outlines of the areas drawn (their mirror images dashed) on the copy of the transform —
        nothing inside them (user's wish: the transform seen through)."""
        canvas = self.panel_filtered_fft
        for item in self._overlays:
            canvas.box.removeItem(item)
        self._overlays = []
        if self.transform is None or self.mode() != "filter" or not canvas.has_picture():
            return
        for region in self.regions + ([preview] if preview else []):
            for flip in (False, True):
                shown = self._region_display(fourier2d.mirrored_region(self.transform, region) if flip else region)
                item = _curve(_outline(shown), REGION_COLOUR, dashed=flip)
                canvas.box.addItem(item, ignoreBounds=True)
                self._overlays.append(item)

    # --------------------------------------------------- marks that follow the mouse
    def _make_marks(self) -> None:
        """The marks on the copy of the transform (bottom right): Measure's lines through the point and its mirror
        image and its search window; Filter's guide lines (horizontal and vertical through the point and its mirror
        image, or the centre of the area being drawn).  No mark on a point itself, nor a box following the mouse
        (user's wish: neither the maximum found nor the point under the mouse — the lines cross there)."""
        box = self.panel_filtered_fft.box

        def added(item, z: float):
            item.setZValue(z)
            item.hide()
            box.addItem(item, ignoreBounds=True)
            return item

        pen = QtGui.QPen(MARK_COLOUR, 1)
        pen.setCosmetic(True)
        self._measure_lines = [added(pg.InfiniteLine(0.0, angle=angle, movable=False, pen=pen), 15)
                               for angle in (90, 90, 0, 0)]
        self._search_box = added(_curve([], MARK_COLOUR, width=1.0), 22)
        self._filter_lines = [added(pg.InfiniteLine(0.0, angle=angle, movable=False, pen=pen), 15)
                              for angle in (90, 90, 0, 0)]

    def _show_measure_marks(self, cursor: tuple[float, float] | None,
                            box: tuple[float, float, float, float] | None = None) -> None:
        """Measure: lines through ``cursor`` (the mouse: the point measured) and its mirror image (the transform's
        coordinates); with Calculate maximum, ``box`` (the corners searched around the mouse) — no mark on the
        maximum (user's wish); None: hidden."""
        shown = cursor is not None and self.transform is not None and self.panel_filtered_fft.has_picture()
        for item in self._measure_lines:
            item.setVisible(shown)
        self._search_box.setVisible(shown and box is not None)
        if not shown:
            return
        spots = [self.to_display(cursor), self.to_display(self.transform.mirror(cursor))]
        for line, value in zip(self._measure_lines, (spots[0][0], spots[1][0], spots[0][1], spots[1][1])):
            line.setValue(value)
        if box is None:
            return
        outline = _outline(self._region_display({"shape": "rect", "corners": box}))
        self._search_box.setData([p[0] for p in outline], [p[1] for p in outline])

    def search_size(self) -> tuple[int, int]:
        """The box searched for the maximum, in points of the transform (along X, along Y; odd, at least 3): Window
        size pixels of the screen at ×1 — enlarged with the zoom as the transform is, the same frequencies searched
        at any zoom — whatever the number of points (user's wish: 20 points of a 1024-point transform were a dot)."""
        rows, cols = self.transform.coefficients.shape
        rect = self._transform_rect(self.transform)
        point = (rect.width() / cols, rect.height() / rows)  # (one point, display coordinates)
        shown = self._zoomed_part(rect, 1.0)                  # (in view at ×1)
        box = self.panel_filtered_fft.box
        width, height = (box.width(), box.height()) if min(box.width(), box.height()) > 0 else (PANEL_SIZE,) * 2
        if self._true_proportions(k_space=True):  # (one scale along both axes)
            scale = min(width / shown.width(), height / shown.height())
            pixels = (point[0] * scale, point[1] * scale)
        else:  # (every point a square)
            pixels = (min(width * point[0] / shown.width(), height * point[1] / shown.height()),) * 2
        size = self.spin_window.value()
        return tuple(2 * max(1, round((size / p - 1) / 2)) + 1 for p in pixels)

    def search_box(self, cursor: tuple[float, float]) -> tuple[float, float, float, float]:
        """The corners (the transform's coordinates) of the points searched for the maximum around ``cursor``: those
        of :func:`fourier2d.peak_near`, :meth:`search_size` of them around the point under it."""
        u, v = self.transform.axis_values(1), self.transform.axis_values(0)
        pu, pv = self._pixel()
        cols, rows = self.search_size()
        cu = u[0] + round((cursor[0] - u[0]) / pu) * pu
        cv = v[0] + round((cursor[1] - v[0]) / pv) * pv
        return cu - cols / 2 * pu, cv - rows / 2 * pv, cu + cols / 2 * pu, cv + rows / 2 * pv

    def _show_filter_marker(self, point: tuple[float, float] | None, drawing: bool = False) -> None:
        """Filter: horizontal and vertical guide lines through ``point`` and its mirror image — no box nor ellipse
        follows the mouse (user's wish: an area appears once it is being dragged, then as drawn); ``drawing``:
        ``point`` is the centre of the area being dragged; None: hidden."""
        shown = (point is not None and self.transform is not None and self.mode() == "filter"
                 and self.panel_filtered_fft.has_picture())
        for item in self._filter_lines:
            item.setVisible(shown)
        if not shown:
            return
        spots = [self.to_display(point), self.to_display(self.transform.mirror(point))]
        for line, value in zip(self._filter_lines, (spots[0][0], spots[1][0], spots[0][1], spots[1][1])):
            line.setValue(value)

    # --------------------------------------------------------------------- measure
    def _clear_measurement(self) -> None:
        self.measured = None
        self._measure_cursor = self._measure_peak = self._measure_box = None
        self.label_k.clear()
        self.label_real.clear()
        self._show_measure_marks(None)

    def _modulus(self, transform: fourier2d.Transform) -> np.ndarray:
        """|coefficients| of ``transform`` (kept: the maximum is searched at each move of the mouse)."""
        if self._modulus_of is None or self._modulus_of[0] is not transform:
            self._modulus_of = (transform, np.abs(transform.coefficients))
        return self._modulus_of[1]

    def measure(self, panel: FFTPanel, point: tuple[float, float], announce: bool = True) -> tuple[str, str]:
        """Measure the point under the mouse (the transform's coordinates) of ``panel``'s transform: k and the
        real-space period in the status bar, the lines through it on the copy of the transform.  With Calculate
        maximum: the highest point of the modulus in the box of Window size pixels around it (the box shown, the
        point not marked; the lines stay on the mouse).  ``announce``: also in the main window's status bar (a
        click; not while following the mouse)."""
        transform = self._panel_transform(panel)
        if transform is None:
            return "", ""
        cursor, peak, box = point, None, None
        if self.chk_maximum.isChecked():
            cols, rows = self.search_size()
            peak = point = self.peak_near(transform, cursor, (rows, cols), self._modulus(transform))
            box = self.search_box(cursor)
        self.measured = (panel, point)
        self._measure_cursor, self._measure_peak, self._measure_box = cursor, peak, box
        k_text, real_text = self._show_measurement(point)
        self._show_measure_marks(cursor, box)
        if announce:
            self.status.emit(f"2D FFT: {k_text}    {real_text}")
        return k_text, real_text

    def _show_measurement(self, point: tuple[float, float]) -> tuple[str, str]:
        """k and the real-space period of the point measured in their fields (the maximum in the box: said so)."""
        k_text, real_text = self.measurement_texts(point)
        if self._measure_peak is not None:
            k_text = f"Maximum in the box: {k_text}"
        self.label_k.setText(k_text)
        self.label_real.setText(real_text)
        return k_text, real_text

    def _remeasure(self) -> None:
        """Calculate maximum or the Window size changed: the point under the mouse measured again (box shown or
        hidden at once)."""
        if self.mode() == "measure" and self.measured is not None and self._measure_cursor is not None:
            self.measure(self.measured[0], self._measure_cursor, announce=False)

    @staticmethod
    def peak_near(transform: fourier2d.Transform, point: tuple[float, float], size: int | tuple[int, int],
                  modulus: np.ndarray | None = None) -> tuple[float, float]:
        """The highest point of the modulus within ``size`` pixels — or a box of (rows, columns) — of ``point`` (the
        transform's coordinates)."""
        u, v = transform.axis_values(1), transform.axis_values(0)
        du = (u[1] - u[0]) if len(u) > 1 else 1.0
        dv = (v[1] - v[0]) if len(v) > 1 else 1.0
        col, row = (point[0] - u[0]) / du, (point[1] - v[0]) / dv
        values = np.abs(transform.coefficients) if modulus is None else modulus
        row, col = fourier2d.peak_near(values, row, col, size)
        return float(u[0] + col * du), float(v[0] + row * dv)

    def _k_components(self, point: tuple[float, float]) -> tuple[float, float]:
        """(kx, ky) as 1/wavelength of a point (1D types: the other component 0)."""
        axes = FFT_TYPES[self.option("type")][1]
        return (point[0] if 1 in axes else 0.0, point[1] if 0 in axes else 0.0)

    def measurement_texts(self, point: tuple[float, float]) -> tuple[str, str]:
        """("k = 0.465 1/Å (kx …, ky …, angle …)", "Real space: λ = 2.15 Å …") for a point of a transform (the
        lengths by :func:`length_text`: 0.2125 nm as 2.125 Å)."""
        kx, ky = self._k_components(point)
        c, unit, length = self.k_factor(), self.k_unit(), self.source.units[0]
        k = math.hypot(kx, ky)
        k_text = f"k = {c * k:.4g} {unit}"
        if self.option("type") == "2d":
            k_text += f"   (kx = {c * kx:.4g}, ky = {c * ky:.4g}; {math.degrees(math.atan2(ky, kx)):.1f}°)"
        if k <= 0:
            return k_text, "Real space: λ = ∞ (k = 0: the average)"
        period = 1.0 / k
        real_text = f"Real space: λ = {length_text(period, length)}"
        if c != 1.0:
            real_text = f"1/k = {length_text(1.0 / (c * k), length)}   " + real_text
        if self.option("type") == "2d" and self._same_units():
            real_text += f"   (hexagonal lattice: a = {length_text(2 * period / math.sqrt(3), length)})"
        return k_text, real_text

    # ----------------------------------------------------------------- new windows
    def _state(self) -> dict:
        return {"colormap": self.source.colormap, "palette": colormaps.colormap_state(self.source.colormap),
                "reverse": self.source.reverse}

    def transform_dataset(self, filtered: bool = False) -> ImageData:
        """The transform shown (or the filtered image's — with Dynamic pass / cut, of the filtered image shown), as an
        image with its own axes (kx, ky...)."""
        transform = self.filtered_transform if filtered else self.transform
        image = self.shown_filtered_image() if filtered else None
        if filtered and image is not None and image is not self.filtered_image:  # (Dynamic pass / cut)
            transform = fourier2d.forward(image, self.source.step, "rectangle", self.option("type"),
                                          weights=self.point_weights())
        if transform is None:
            raise ValueError("No filtered image yet: draw areas on the transform, then Filter")
        sx, sy = self._scales()
        axes = transform.axes
        x_unit, y_unit = self.source.units
        x_axis = Axis(name="kx" if 1 in axes else "X", unit=self.k_unit() if 1 in axes else x_unit,
                      values=transform.axis_values(1) * sx)
        y_axis = Axis(name="ky" if 0 in axes else "Y", unit=f"1/{y_unit}" if 0 in axes else y_unit,
                      values=transform.axis_values(0) * sy)
        display, norm = self.option("display"), self.option("normalization")
        name, unit = self.source.quantity
        label = FFT_DISPLAYS[display][0]
        cell = "·".join(x_unit if a == 1 else y_unit for a in axes)  # (density: per unit of k along each axis)
        value_unit = {"power": f"{unit}²", "modulus_power": f"{unit}²·{cell}", "phase": "rad"}.get(display, unit)
        if norm != "linear":
            label, value_unit = f"{'log' if norm == 'log' else '√'} {label}", ""
        values = self.displayed(transform)[::-1]  # first row on top
        what = "filtered image" if filtered else "image"
        details = {"Fourier transform of": f"{self.source.name} ({what})", "FFT type": FFT_TYPES[transform.fft_type][0],
                   "Display": f"{FFT_DISPLAYS[display][0]}, {FFT_NORMALIZATIONS[norm]}",
                   "k convention": K_CONVENTIONS[self.option('k')][0]}
        if filtered:
            details["Filter"] = fourier2d.filter_text(self._dynamic_filters())
        details.update(self._point_details())
        return ImageData(name=f"{self.source.name} ({'filtered ' if filtered else ''}FFT)",
                         source_path=self.source.dataset.source_path, source_format="2D FFT",
                         channels=[Channel(name=f"{label} of {name}", unit=value_unit, data=np.array(values),
                                           meta={"Processing": f"2D FFT ({FFT_DISPLAYS[display][0].lower()})"})],
                         x_size=0.0, y_size=0.0, axes=[x_axis, y_axis], info=details)

    def shown_filtered_image(self) -> np.ndarray | None:
        """The filtered image shown bottom left: with Dynamic pass / cut, filtered by the areas drawn now (user's
        wish: Create Window takes it as it is shown), else by the filters applied."""
        if self._dynamic_timer.isActive():  # (a change not shown yet: shown now)
            self.update_dynamic()
        if self.dynamic_active() and self.dynamic_image is not None:
            return self.dynamic_image
        return self.filtered_image

    def filtered_dataset(self) -> ImageData:
        """The filtered image shown, in the image's frame (as the image window: a new window "… (FFT filtered)")."""
        image = self.shown_filtered_image()
        if image is None:
            raise ValueError("No filtered image yet: draw areas on the transform, then Filter")
        base = self.source.dataset
        channel = base.channels[0]
        filters = self._dynamic_filters()
        processing = " → ".join(t for t in (channel.meta.get("Processing", ""), fourier2d.filter_text(filters)) if t)
        channel = dataclasses.replace(channel, data=np.array(image), meta={**channel.meta, "Processing": processing})
        return dataclasses.replace(base, name=f"{self.source.name} (FFT filtered)", channels=[channel])

    def psd_dataset(self) -> SpectrumData:
        """Power Spectral Density: the PSD of the transform against |k| (k = 0 left out: the mean was subtracted,
        and the PSD is shown on logarithmic scales)."""
        transform = self.transform
        k, density = fourier2d.radial_density(transform)
        k, density = k[1:], density[1:]
        c = self.k_factor()
        dimensions = len(transform.axes)
        name, unit = self.source.quantity
        length = self.source.units[0]
        if unit == "m" and self.source.length_factor != 1.0:  # heights in the unit of the lengths (e.g. Å)
            factor, shown = self.source.length_factor, length
        else:
            finite = self.source.data[np.isfinite(self.source.data)]
            factor, shown = prefixed_unit(float(np.std(finite)) if finite.size else 0.0, unit)
        lengths = f"{length}²" if dimensions == 2 else length
        if shown == length:  # heights and lengths in one unit: e.g. Å⁴
            psd_unit = f"{length}{'⁴' if dimensions == 2 else '³'}"
        else:
            psd_unit = f"{shown}²·{lengths}" if shown else lengths
        values = density / factor ** 2 / c ** dimensions  # per unit of k in the convention chosen
        kind = "averaged over rings of |k|" if dimensions == 2 else "averaged over the lines, one-sided"
        return SpectrumData(name=f"{self.source.name} (PSD)", source_path=self.source.dataset.source_path,
                            source_format="Power spectral density",
                            channels=[Channel(name=f"PSD of {name}", unit=psd_unit, data=values)],
                            x=Axis(name="k", unit=self.k_unit(), values=k * c),
                            info={"Power spectral density of": self.source.name, "PSD": kind,
                                  "FFT type": FFT_TYPES[transform.fft_type][0],
                                  "k convention": K_CONVENTIONS[self.option('k')][0], **self._point_details()})

    def _point_details(self) -> dict:
        """The window on the image, for the information of the windows created (none: {})."""
        if self.point_weights() is None:
            return {}
        unit = self.source.units[0]
        x, y = self.point_centre
        return {"Window on the image": f"{POINT_WINDOWS[self.combo_point.currentData()][0]}, radius "
                                       f"{self.spin_radius.value():.4g} {unit}, centred at ({x:.4g}, {y:.4g}) {unit} "
                                       "(from the bottom-left corner)"}

    def open_psd(self) -> PSDWindow:
        """Power Spectral Density: its window (log-log graph, numbers, linear fit; Create PSD window opens it as a
        curve window)."""
        window = PSDWindow(self.psd_dataset(), self.source.dataset.info, self)
        window.open_dataset.connect(self.open_dataset.emit)
        window.show()
        return window

    def _create(self, which: str) -> None:
        if which == "filtered" and self.lattice_shown():  # (Snap lattice: the image with its lattice)
            self.open_dataset.emit(*self.lattice_window())
        elif which == "filtered":
            self.open_dataset.emit(self.filtered_dataset(), self._state())
        else:
            self.open_dataset.emit(self.transform_dataset(filtered=which == "filtered_fft"), self._state())
