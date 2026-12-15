# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Localize acquisition (Process ▸ Localize Acquisition, the curve and image tool bars): where the curves of a window,
a line spectroscopy or a grid spectroscopy were measured, drawn on an image of the sample chosen among the open image
windows (topography, current, dI/dV...), from the places their files give (:mod:`yispm.processing.localize`).

* curves: a cross at each place they were measured (several curves, e.g. the points chosen on a grid or merged
  curves: every place, each with its name)
* a line spectroscopy: its line as a dashed profile of the image — edited as any profile (drag its ends or the whole
  line, right click for its menu), with the profile of the image along it in its own window; the spectrum cut of the
  line's window (its cursor across the line, Multiple line cuts: each) is an "x" in the colour of its cursor where that
  spectrum was measured, on the line and on the curve of the profile, following the cursor as it is moved (user's wish)
* a grid spectroscopy: a dashed box around its area — drag its edge to move it, a corner to resize it (the opposite
  corner stays), the round handle at the middle of its top edge to turn it; inside the box the mouse is left to the
  image

A right click on a cross or on a box: remove it (a box: also back to where the grid was measured).  A right click on
a box or a line: Show the measured points — a dot where each spectrum was measured (they follow the box or line as
it is changed).  The **Delete** key on the image removes the localization under the mouse, else the one drawn or
clicked last (a line: its profile, whose window closes).  The marks leave the image when their window closes;
localizing the same window on the same image again puts them back in place.  Edit ▸ Copy... copies them with the
image — the crosses, lines, boxes and dots alone, without the names of the files nor the handles (:meth:`
LocalizationManager.paint` on the map alone, :meth:`LocalizationManager.copy_look` on the plot as shown).

* :class:`LocalizeDialog`      - the image to draw on: the open image windows, whether each shows the acquisition
* :class:`PointMarks`          - the crosses of curves on an image
* :class:`AreaBox`             - the box of a grid on an image
* :class:`LocalizationManager` - every localization drawn (the main window owns it): the mouse over the marks, their
  menu, their removal
"""

from __future__ import annotations

import contextlib
import dataclasses
import html
import math
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from pyqtgraph.graphicsItems.ScatterPlotItem import Symbols
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import GridData
from ..core.units import format_quantity
from ..processing.localize import (INSIDE, OUTSIDE, PARTLY, Acquisition, acquisition, best_image, coverage,  # noqa: F401
                                   linked_image, on_image)
from . import portable, representation
from .image_tools import DASH, GAP, dash_pen
from .profiles import CUT_SIZE, CUT_SYMBOL

MARK_COLOUR = QtGui.QColor(0, 230, 255)  # cyan: seen on the usual palettes (orange-brown, grey)
HALO = QtGui.QColor(0, 0, 0)
CROSS_SIZE = 17    # screen pixels: a cross
DOT_SIZE = 5       # ... a measured point (Show the measured points)
HANDLE_REACH = 7   # screen pixels: a press this near a handle of a box takes it
EDGE_REACH = 5     # ... this near its edge moves the box
CROSS_REACH = 9    # ... this near a cross (right click: its menu)
THUMBNAIL = 72     # pixels of the pictures of the images in the dialog
MARK_Z = 24        # above the image, its profiles (22…) and scale bar
STATE_TEXT = {INSIDE: "shows all of it", PARTLY: "shows part of it", OUTSIDE: "does not show it (elsewhere on the sample)",
              None: "no place on the sample (not a scan)"}


def grid_points(grid: GridData) -> np.ndarray:
    """Where the points of a grid were measured in its box: (u, v) fractions of its sides from its centre (n × 2),
    the points never measured (a grid stopped early) left out."""
    rows, cols = grid.shape[:2]
    measured = np.isfinite(grid.channels[0].data).any(axis=-1) if grid.channels else np.ones((rows, cols), bool)
    r, c = np.nonzero(measured)
    return np.column_stack([(c + 0.5) / cols - 0.5, (rows - r - 0.5) / rows - 0.5])


def line_points(line: GridData) -> list[float]:
    """Where the spectra of a line spectroscopy were measured along it: fractions of its length from its first point
    (:func:`line_fractions`), those never measured left out."""
    fractions = line_fractions(line)
    return [float(f) for f in fractions[np.isfinite(fractions)]]


def line_fractions(line: GridData) -> np.ndarray:
    """Where each spectrum of a line spectroscopy was measured along it: fractions of its length from its first point
    (their tip positions projected on it; without them, evenly spaced) — NaN for those never measured."""
    count = line.shape[1]
    measured = np.isfinite(line.channels[0].data[0]).any(axis=-1) if line.channels else np.ones(count, bool)
    fractions = np.linspace(0.0, 1.0, count) if count > 1 else np.zeros(count)
    if line.positions is not None:
        points = np.asarray(line.positions[0], dtype=float)
        known = np.isfinite(points).all(axis=1)
        if known.sum() >= 2:  # (the line goes from the first to the last known position: Acquisition)
            start, end = points[known][0], points[known][-1]
            step = end - start
            if step @ step > 0:
                fractions = np.where(known, (np.nan_to_num(points) - start) @ step / (step @ step), np.nan)
                measured &= known
    return np.where(measured, fractions, np.nan)


def short_name(name: str) -> str:
    """A file name without its extension ("PS_00006.dat" → "PS_00006"); other names as they are."""
    suffix = Path(name).suffix
    return Path(name).stem if suffix and len(suffix) <= 9 and not suffix[1:].isdigit() else name


# ----------------------------------------------------------------------- dialog
def thumbnail(window, acq: Acquisition, places: list[tuple[float, float]] | None) -> QtGui.QPixmap:
    """A small picture of the image of ``window`` with the acquisition drawn on it (``places``: fractions of the
    image from its left and bottom, :func:`.on_image`)."""
    try:
        picture = QtGui.QPixmap.fromImage(window.plot.map_image(min_size=THUMBNAIL, scale_bar=False))
    except Exception:  # (an image without data)
        picture = QtGui.QPixmap()
    if picture.isNull():
        picture = QtGui.QPixmap(THUMBNAIL, THUMBNAIL)
        picture.fill(QtGui.QColor("white"))
    picture = picture.scaled(THUMBNAIL, THUMBNAIL, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                             QtCore.Qt.TransformationMode.SmoothTransformation)
    if not places:
        return picture
    w, h = picture.width(), picture.height()
    at = [QtCore.QPointF(fx * w, (1 - fy) * h) for fx, fy in places]
    painter = QtGui.QPainter(picture)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    for colour, width in ((HALO, 3.5), (MARK_COLOUR, 1.5)):
        painter.setPen(QtGui.QPen(colour, width))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        if acq.kind == "points":
            for p in at:
                painter.drawLine(p - QtCore.QPointF(5, 0), p + QtCore.QPointF(5, 0))
                painter.drawLine(p - QtCore.QPointF(0, 5), p + QtCore.QPointF(0, 5))
        elif acq.kind == "line":
            painter.drawLine(at[0], at[1])
        else:
            painter.drawPolygon(QtGui.QPolygonF(at))
    painter.end()
    return picture


class LocalizeDialog(QtWidgets.QDialog):
    """Localize acquisition: the image to draw it on — the open image windows, each with a small picture (the
    acquisition drawn on it) and whether it shows all of it, part of it or none of it; the best one is chosen at
    first (:func:`.best_image`: the image it was measured on when its file says, else the smallest that shows all
    of it, from the data's ``folder`` first).  Images that do not show it, or have no place on the sample, cannot
    be chosen."""

    def __init__(self, source_name: str, acq: Acquisition, images: list, prefer: str = "", folder=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Localize acquisition")
        self.images = list(images)
        self.acquisition = acq
        intro = QtWidgets.QLabel(f"<b>{html.escape(source_name)}</b>: {html.escape(acq.describe())}.<br>"
                                 "Draw it on the image:")
        intro.setWordWrap(True)
        self.list = QtWidgets.QListWidget()
        self.list.setIconSize(QtCore.QSize(THUMBNAIL, THUMBNAIL))
        self.list.setSpacing(2)
        self.states: list[str | None] = []
        for window in self.images:
            places = on_image(acq, window.dataset)
            state = coverage(acq, places)
            self.states.append(state)
            item = QtWidgets.QListWidgetItem(QtGui.QIcon(thumbnail(window, acq, places)),
                                             f"{window.dataset.name}\n{window.dataset.summary()}\n{STATE_TEXT[state]}")
            if state not in (INSIDE, PARTLY):
                item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEnabled)
            self.list.addItem(item)
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.list.currentRowChanged.connect(self._update_ok)
        self.list.itemDoubleClicked.connect(lambda *_args: self.chosen() is not None and self.accept())
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.buttons)
        best = best_image(acq, [w.dataset for w in self.images], prefer, folder)
        self.list.setCurrentRow(best if best is not None else -1)
        self._update_ok()
        self.resize(560, 420)

    def chosen(self):
        """The image window chosen (None: one that does not show the acquisition, or none)."""
        row = self.list.currentRow()
        return self.images[row] if 0 <= row < len(self.images) and self.states[row] in (INSIDE, PARTLY) else None

    def _update_ok(self, *_args) -> None:
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(self.chosen() is not None)


# ------------------------------------------------------------------------ marks
def _add(plot, item, z: float) -> None:
    item.setZValue(z)
    plot.plot.vb.addItem(item, ignoreBounds=True)


def _label(text: str, anchor: tuple[float, float] = (-0.12, 1.12)) -> pg.TextItem:
    """A name on the image (``anchor``: at first above right of its place)."""
    label = pg.TextItem(text, color=(255, 255, 255), fill=pg.mkBrush(0, 0, 0, 150), anchor=anchor)
    font = QtGui.QFont()
    font.setPointSizeF(portable.figure_pt(8.0))  # (a text of the figure: as large on macOS, .portable)
    label.setFont(font)
    return label


class PointMarks:
    """Crosses at the places of curves on an image (axis units), each with its name."""

    def __init__(self, plot, points: list[QtCore.QPointF], labels: list[str]):
        self.plot = plot
        self.points = [QtCore.QPointF(p) for p in points]
        self.crosses = pg.ScatterPlotItem(symbol="+", size=CROSS_SIZE, pen=pg.mkPen(HALO, width=1.2),
                                          brush=pg.mkBrush(MARK_COLOUR))
        self.crosses.setData([p.x() for p in self.points], [p.y() for p in self.points])
        self.labels = [_label(short_name(text)) for text in labels]
        for label, point in zip(self.labels, self.points):
            label.setPos(point)
        self.items = [self.crosses, *self.labels]
        for k, item in enumerate(self.items):
            _add(plot, item, MARK_Z + 0.01 * k)

    def decorations(self) -> list:
        """What is left out of the copies (Edit ▸ Copy...): the names."""
        return list(self.labels)

    def remove(self) -> None:
        try:
            for item in self.items:
                self.plot.plot.vb.removeItem(item)
        except RuntimeError:  # the image was closed first
            pass
        self.items = []


@dataclasses.dataclass
class BoxState:
    """A box on an image: its centre, width and height along its own sides, and the angle of its bottom side
    (degrees, counter-clockwise), in axis units."""

    cx: float
    cy: float
    width: float
    height: float
    angle: float

    @classmethod
    def from_corners(cls, corners: list[QtCore.QPointF]) -> "BoxState":
        """From the corners counter-clockwise from the bottom left."""
        c0, c1, _c2, c3 = corners
        centre = sum((QtCore.QPointF(p) for p in corners), QtCore.QPointF()) / 4
        return cls(centre.x(), centre.y(), math.hypot(c1.x() - c0.x(), c1.y() - c0.y()),
                   math.hypot(c3.x() - c0.x(), c3.y() - c0.y()), math.degrees(math.atan2(c1.y() - c0.y(),
                                                                                         c1.x() - c0.x())))

    def at(self, u: float, v: float) -> QtCore.QPointF:
        """The point (``u``, ``v``) of the box (fractions of its sides from its centre: −0.5 … 0.5)."""
        a = math.radians(self.angle)
        du, dv = u * self.width, v * self.height
        return QtCore.QPointF(self.cx + du * math.cos(a) - dv * math.sin(a), self.cy + du * math.sin(a) + dv * math.cos(a))

    def local(self, point: QtCore.QPointF) -> tuple[float, float]:
        """``point`` in the box's own axes, from its centre (axis units)."""
        a = math.radians(self.angle)
        dx, dy = point.x() - self.cx, point.y() - self.cy
        return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)

    def corners(self) -> list[QtCore.QPointF]:
        """Counter-clockwise from the bottom left."""
        return [self.at(-0.5, -0.5), self.at(0.5, -0.5), self.at(0.5, 0.5), self.at(-0.5, 0.5)]

    def rotate_handle(self) -> QtCore.QPointF:
        return self.at(0.0, 0.5)  # the middle of the top side


class AreaBox:
    """The box of a grid's area on an image: a dashed light line on a dark one (seen on any colours), a square at
    each corner (resize), a round handle at the middle of its top side (turn), the grid's name at its top left; with
    Show the measured points a dot at each point measured (``points``: :func:`grid_points`, they follow the box)."""

    def __init__(self, plot, corners: list[QtCore.QPointF], label: str, points: np.ndarray | None = None):
        self.plot = plot
        self.original = BoxState.from_corners(corners)
        self.state = dataclasses.replace(self.original)
        self.points = np.zeros((0, 2)) if points is None else np.asarray(points, dtype=float)
        self.dark = pg.PlotCurveItem(pen=dash_pen(HALO, 3.2))
        self.light = pg.PlotCurveItem(pen=dash_pen(MARK_COLOUR, 1.6))
        self.dots = pg.ScatterPlotItem(size=DOT_SIZE, symbol="o", pen=pg.mkPen(HALO, width=0.8),
                                       brush=pg.mkBrush(MARK_COLOUR))
        self.dots.setVisible(False)
        self.handles = pg.ScatterPlotItem(pen=pg.mkPen(HALO, width=1.0), brush=pg.mkBrush(MARK_COLOUR))
        self.label = _label(short_name(label), anchor=(-0.06, -0.06))  # inside: seen when the box covers the image
        self.items = [self.dark, self.light, self.dots, self.handles, self.label]
        for k, item in enumerate(self.items):
            _add(plot, item, MARK_Z + 0.01 * k)
        self.draw()

    @property
    def points_shown(self) -> bool:
        return bool(self.items) and self.dots.isVisible()

    def show_points(self, shown: bool) -> None:
        """Show the measured points (or not)."""
        try:
            self.dots.setVisible(bool(shown) and len(self.points) > 0)
        except RuntimeError:  # the image was closed
            return
        self.draw()

    def point_places(self) -> tuple[np.ndarray, np.ndarray]:
        """X and Y (axis units) of the measured points in the box as it is now."""
        s = self.state
        a = math.radians(s.angle)
        du, dv = self.points[:, 0] * s.width, self.points[:, 1] * s.height
        return s.cx + du * math.cos(a) - dv * math.sin(a), s.cy + du * math.sin(a) + dv * math.cos(a)

    def decorations(self) -> list:
        """What is left out of the copies (Edit ▸ Copy...): the handles and the name."""
        return [self.handles, self.label]

    def draw(self) -> None:
        corners = self.state.corners()
        outline = corners + corners[:1]
        x, y = [p.x() for p in outline], [p.y() for p in outline]
        try:
            self.dark.setData(x, y)
            self.light.setData(x, y)
            if self.dots.isVisible():
                self.dots.setData(*self.point_places())
            handle = self.state.rotate_handle()
            self.handles.setData([p.x() for p in corners] + [handle.x()], [p.y() for p in corners] + [handle.y()],
                                 symbol=["s"] * 4 + ["o"], size=[8] * 4 + [10])
            self.label.setPos(corners[3])
        except RuntimeError:  # the image was closed
            pass

    def set_state(self, state: BoxState) -> None:
        self.state = state
        self.draw()

    def restore(self) -> None:
        """Back to where the grid was measured."""
        self.set_state(dataclasses.replace(self.original))

    def remove(self) -> None:
        try:
            for item in self.items:
                self.plot.plot.vb.removeItem(item)
        except RuntimeError:
            pass
        self.items = []


@dataclasses.dataclass(eq=False)
class Localization:
    """One window localized on one image: ``kind`` "points" (``marks``: :class:`PointMarks`), "grid" (``marks``:
    :class:`AreaBox`) or "line" (``profile``: the profile drawn along it)."""

    source: object   # the window of curves, line or grid
    image: object    # the ImageWindow
    kind: str
    name: str
    marks: PointMarks | AreaBox | None = None
    profile: object = None


@dataclasses.dataclass
class Hit:
    """What is under the mouse: a cross (``index``: which), a corner of a box (``index``: 0 … 3 counter-clockwise
    from the bottom left), its round handle ("rotate") or its edge."""

    localization: Localization
    part: str          # "cross", "corner", "rotate", "edge"
    index: int = 0


class LocalizeEditor(QtCore.QObject):
    """The mouse over the marks of one image: drag a box (edge: move, corner: resize, round handle: turn) with the
    left button; a right click on a box or a cross opens its menu.  Elsewhere the mouse is left to the image (and
    to the other tools, :meth:`LocalizationManager.busy`)."""

    def __init__(self, manager: "LocalizationManager", plot):
        super().__init__(manager)
        self.manager = manager
        self.plot = plot
        self.viewport = plot.viewport()
        self.viewport.installEventFilter(self)
        self._drag: tuple | None = None   # (hit, start point, box state then)
        self._menu: Hit | None = None
        self._cursor: QtCore.Qt.CursorShape | None = None

    def eventFilter(self, watched, event) -> bool:
        if watched is not self.viewport:
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseMove:
            if self._drag is not None:
                self.manager.drag(self._drag, self.manager.view_point(self.plot, event.position()))
            elif not event.buttons():
                self._hover(event.position())
            return False  # the read-out line still follows the mouse
        if kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonDblClick):
            if self.manager.busy(self.plot):
                return False
            self.manager.touch(self.plot, event.position())  # (the Delete key's choice)
            hit = self.manager.hit(self.plot, event.position())
            if hit is None:
                return False
            if event.button() == QtCore.Qt.MouseButton.LeftButton:
                if hit.part == "cross":
                    return False
                self._drag = (hit, self.manager.view_point(self.plot, event.position()),
                              dataclasses.replace(hit.localization.marks.state))
            elif event.button() == QtCore.Qt.MouseButton.RightButton:
                self._menu = hit
            return True  # the image does not move
        if kind == QtCore.QEvent.Type.MouseButtonRelease:
            if self._drag is not None and event.button() == QtCore.Qt.MouseButton.LeftButton:
                hit, self._drag = self._drag[0], None
                self.manager.status.emit(self.manager.box_text(hit.localization))
                return True
            if self._menu is not None and event.button() == QtCore.Qt.MouseButton.RightButton:
                hit, self._menu = self._menu, None
                self.manager.show_menu(hit, event.globalPosition().toPoint())
                return True
        return False

    def _hover(self, position: QtCore.QPointF) -> None:
        hit = None if self.manager.busy(self.plot) else self.manager.hit(self.plot, position)
        shape = {"corner": QtCore.Qt.CursorShape.SizeFDiagCursor, "rotate": QtCore.Qt.CursorShape.PointingHandCursor,
                 "edge": QtCore.Qt.CursorShape.SizeAllCursor}.get(hit.part) if hit is not None else None
        try:
            if shape is not None:
                if self._cursor is None:
                    self._cursor = self.viewport.cursor().shape()
                self.viewport.setCursor(shape)
            elif self._cursor is not None:
                self.viewport.setCursor(self._cursor)
                self._cursor = None
        except RuntimeError:
            pass

    def stop(self) -> None:
        try:
            self.viewport.removeEventFilter(self)
        except RuntimeError:
            pass


class LocalizationManager(QtCore.QObject):
    """Every localization drawn on the images (see the module's description).

    ``profiles``: the :class:`.profiles.ProfileManager` (a line spectroscopy is drawn as a profile); ``busy(plot)``
    tells when another mouse tool uses the image (zoom, local plane, a profile line begun...).
    """

    status = QtCore.Signal(str)  # a message for the status bar

    def __init__(self, parent, profiles, busy=None):
        super().__init__(parent)
        self.profiles = profiles
        self._busy = busy or (lambda plot: False)
        self.localizations: list[Localization] = []
        self._editors: dict[int, LocalizeEditor] = {}  # id(image window) -> its editor
        self._watched: set[int] = set()                 # windows whose closing is followed
        self._cut_sources: set[int] = set()             # line windows whose cuts are followed
        self._last: dict[int, Localization] = {}        # id(image window) -> its localization drawn or clicked last

    # ------------------------------------------------------------- localize
    @staticmethod
    def acquisition_of(window) -> Acquisition | None:
        """Where the data of ``window`` were measured: all its curves (a window of curves, shown or not), the line,
        the grid."""
        return acquisition(window.dataset)

    def find(self, source, image) -> Localization | None:
        return next((loc for loc in self.localizations if loc.source is source and loc.image is image), None)

    def on(self, image) -> list[Localization]:
        return [loc for loc in self.localizations if loc.image is image]

    def localize(self, source, image) -> Localization | None:
        """Draw where the data of ``source`` were measured on the image window ``image`` (again: back in place);
        None if the file does not say, or the image does not show it."""
        acq = self.acquisition_of(source)
        places = on_image(acq, image.dataset) if acq is not None else None
        if acq is None or places is None:
            return None
        rect = image.frame()[0]
        points = [QtCore.QPointF(rect.x() + fx * rect.width(), rect.y() + fy * rect.height()) for fx, fy in places]
        old = self.find(source, image)
        name = source.dataset.name
        if acq.kind == "line":
            profile = old.profile if old is not None and old.profile in self.profiles.profiles else None
            if profile is None or not self.profiles.set_points(profile, points):
                profile = self.profiles.create(image, points)
            if profile is None:
                return None
            profile.dashed = True
            profile.measured = line_points(source.dataset) if isinstance(source.dataset, GridData) else []
            self.profiles.set_active(profile)  # (drawn: dashed)
            if old is not None:
                self.localizations.remove(old)
            localization = Localization(source, image, "line", name, profile=profile)
        else:
            shown = old is not None and isinstance(old.marks, AreaBox) and old.marks.points_shown
            if old is not None:
                self.remove(old)
            if acq.kind == "points":
                marks = PointMarks(image.plot, points, acq.labels)
            else:
                marks = AreaBox(image.plot, points, acq.labels[0] if acq.labels else name,
                                grid_points(source.dataset) if isinstance(source.dataset, GridData) else None)
                marks.show_points(shown)
            localization = Localization(source, image, acq.kind, name, marks=marks)
        self.localizations.append(localization)
        self._last[id(image)] = localization
        self._follow(source, image)
        if acq.kind == "line":
            self._show_cuts(id(source))
        self.status.emit(f"{name} on {image.dataset.name}: {acq.describe()}"
                         + ("; drag the box's edge, corners or round handle to change it, right click: its menu"
                            if acq.kind == "grid" else ""))
        return localization

    def _follow(self, source, image) -> None:
        """Marks leave the image when their window closes; an image closed: no more marks to edit.  Its copies
        (Edit ▸ Copy, the map alone) draw the marks."""
        if id(image) not in self._editors:
            self._editors[id(image)] = LocalizeEditor(self, image.plot)
            if self.paint not in image.plot.mark_painters:
                image.plot.mark_painters.append(self.paint)
        for window, closed in ((source, self._source_closed), (image, self._image_closed)):
            if id(window) not in self._watched:
                self._watched.add(id(window))
                window.destroyed.connect(lambda *_args, key=id(window), f=closed: f(key))
        moved = getattr(source, "cuts_moved", None)  # (a line window: its spectrum cuts on the line)
        if moved is not None and id(source) not in self._cut_sources:
            self._cut_sources.add(id(source))
            moved.connect(lambda *_args, key=id(source): self._show_cuts(key))

    @staticmethod
    def line_cuts(source) -> list[tuple[float, QtGui.QColor]]:
        """The spectrum cuts a line spectroscopy's window shows (:meth:`.LineWindow.spectrum_cuts`): where each
        spectrum was measured along the line (a fraction of its length, :func:`line_fractions`) and the colour of its
        cursor; none for a spectrum never measured."""
        cuts = getattr(source, "spectrum_cuts", None)
        if cuts is None or not isinstance(source.dataset, GridData) or not source.dataset.channels:
            return []
        fractions = line_fractions(source.dataset)
        return [(float(fractions[index]), QtGui.QColor(colour)) for index, colour in cuts()
                if 0 <= index < len(fractions) and np.isfinite(fractions[index])]

    def _show_cuts(self, key: int) -> None:
        """The spectrum cuts of the line window ``key`` (id) moved, added, shown or hidden: on its line on each image
        it is localized on, and on the curve of the profile along it, a cross where each spectrum was measured."""
        for localization in self.localizations:
            if id(localization.source) == key and localization.kind == "line" and self._alive(localization):
                self.profiles.set_cuts(localization.profile, self.line_cuts(localization.source))

    def _source_closed(self, key: int) -> None:
        self._watched.discard(key)
        self._cut_sources.discard(key)
        for localization in [loc for loc in self.localizations if id(loc.source) == key]:
            self.remove(localization)  # (a line's profile stays: it is a profile of the image)

    def _image_closed(self, key: int) -> None:
        self._watched.discard(key)
        self.localizations = [loc for loc in self.localizations if id(loc.image) != key]
        self._last.pop(key, None)
        editor = self._editors.pop(key, None)
        if editor is not None:
            editor.deleteLater()

    def remove(self, localization: Localization, profile: bool = False) -> None:
        """Its marks leave the image; ``profile``: a line's profile too (its window closes), else it stays (a
        profile of the image, without the crosses of the line's cuts)."""
        if localization.marks is not None:
            localization.marks.remove()
        if localization.profile is not None and self._alive(localization):
            self.profiles.set_cuts(localization.profile, [])
            if profile:
                self.profiles.remove(localization.profile)
        if localization in self.localizations:
            self.localizations.remove(localization)

    def remove_all(self, image) -> None:
        for localization in self.on(image):
            self.remove(localization)

    def _alive(self, localization: Localization) -> bool:
        """Still drawn: its marks, or its line's profile (not removed from the profile's own menu)."""
        return localization.marks is not None or localization.profile in self.profiles.profiles

    def under(self, plot, position: QtCore.QPointF) -> Localization | None:
        """The localization under ``position`` (viewport pixels) of ``plot``: a cross, a box, or a line's profile."""
        hit = self.hit(plot, position)
        if hit is not None:
            return hit.localization
        line = self.profiles.hit(plot, position)
        return next((loc for loc in self.localizations if line is not None and loc.profile is line.profile), None)

    def touch(self, plot, position: QtCore.QPointF) -> None:
        """A click at ``position``: the localization there, if any, becomes the one the Delete key removes."""
        localization = self.under(plot, position)
        if localization is not None:
            self._last[id(localization.image)] = localization

    def delete(self, image, position: QtCore.QPointF | None = None, fallback: bool = True) -> Localization | None:
        """The Delete key on an image: its localization under the mouse (``position``, viewport pixels; default: the
        cursor's), else (``fallback``) the one drawn or clicked last on it, leaves it — a line's profile too (its window
        closes).  None if the image has none (none under the mouse, without ``fallback``)."""
        drawn = [loc for loc in self.on(image) if self._alive(loc)]
        if not drawn:
            return None
        viewport = image.plot.viewport()
        if position is None:
            position = QtCore.QPointF(viewport.mapFromGlobal(QtGui.QCursor.pos()))
        target = self.under(image.plot, position) if viewport.rect().contains(position.toPoint()) else None
        if target not in drawn:
            if not fallback:
                return None
            last = self._last.get(id(image))
            target = last if last in drawn else drawn[-1]
        self.remove(target, profile=True)
        if target.kind == "points":
            what = "crosses" if len(target.marks.points) > 1 else "cross"
        else:
            what = "box" if target.kind == "grid" else "line (its profile)"
        self.status.emit(f"Removed the {what} of {target.name} from {image.dataset.name}")
        return target

    # -------------------------------------------------------------- the mouse
    def busy(self, plot) -> bool:
        return bool(self._busy(plot))

    @staticmethod
    def view_point(plot, position: QtCore.QPointF) -> QtCore.QPointF:
        """Axis units of a position (pixels) of the image's viewport."""
        return plot.plot.vb.mapSceneToView(plot.mapToScene(position.toPoint()))

    @staticmethod
    def screen_point(plot, point: QtCore.QPointF) -> QtCore.QPointF:
        return QtCore.QPointF(plot.mapFromScene(plot.plot.vb.mapViewToScene(point)))

    def hit(self, plot, position: QtCore.QPointF) -> Hit | None:
        """The handle, edge or cross under ``position`` (viewport pixels) of ``plot``: handles first, the marks
        drawn last first."""
        candidates = [loc for loc in reversed(self.localizations) if loc.marks is not None and loc.image.plot is plot]

        def near(point: QtCore.QPointF, reach: float) -> bool:
            at = self.screen_point(plot, point)
            return math.hypot(at.x() - position.x(), at.y() - position.y()) <= reach
        try:
            for loc in candidates:
                if isinstance(loc.marks, AreaBox):
                    if near(loc.marks.state.rotate_handle(), HANDLE_REACH):
                        return Hit(loc, "rotate")
                    for index, corner in enumerate(loc.marks.state.corners()):
                        if near(corner, HANDLE_REACH):
                            return Hit(loc, "corner", index)
            for loc in candidates:
                if isinstance(loc.marks, AreaBox):
                    screen = [self.screen_point(plot, p) for p in loc.marks.state.corners()]
                    for a, b in zip(screen, screen[1:] + screen[:1]):
                        if _distance_to_segment(position, a, b) <= EDGE_REACH:
                            return Hit(loc, "edge")
                else:
                    for index, point in enumerate(loc.marks.points):
                        if near(point, CROSS_REACH):
                            return Hit(loc, "cross", index)
        except RuntimeError:  # the image was closed
            return None
        return None

    def drag(self, drag: tuple, point: QtCore.QPointF) -> None:
        """A box dragged to ``point`` (axis units): moved (edge), resized (corner: the opposite one stays) or turned
        about its centre (round handle)."""
        hit, start, before = drag
        box: AreaBox = hit.localization.marks
        state = dataclasses.replace(before)
        if hit.part == "edge":
            state.cx, state.cy = before.cx + point.x() - start.x(), before.cy + point.y() - start.y()
        elif hit.part == "rotate":
            turn = math.atan2(point.y() - before.cy, point.x() - before.cx) - math.atan2(start.y() - before.cy,
                                                                                       start.x() - before.cx)
            state.angle = (before.angle + math.degrees(turn) + 180.0) % 360.0 - 180.0
        elif hit.part == "corner":
            opposite = before.corners()[(hit.index + 2) % 4]
            du, dv = before.local(point)
            ou, ov = before.local(opposite)
            smallest = 1e-3 * max(before.width, before.height)
            width, height = max(abs(du - ou), smallest), max(abs(dv - ov), smallest)
            su, sv = math.copysign(1.0, du - ou), math.copysign(1.0, dv - ov)
            mid_u, mid_v = ou + su * width / 2, ov + sv * height / 2  # the new centre in the old box's axes
            a = math.radians(before.angle)
            state.cx = before.cx + mid_u * math.cos(a) - mid_v * math.sin(a)
            state.cy = before.cy + mid_u * math.sin(a) + mid_v * math.cos(a)
            state.width, state.height = width, height
        box.set_state(state)
        self.status.emit(self.box_text(hit.localization, short=True))

    def box_text(self, localization: Localization, short: bool = False) -> str:
        """The size and angle of a box (in the unit of the image's axes)."""
        if not isinstance(localization.marks, AreaBox):
            return ""
        state = localization.marks.state
        unit = localization.image.frame()[1]
        text = (f"{localization.name}: box {format_quantity(state.width, unit, 4)} × "
                f"{format_quantity(state.height, unit, 4)}, turned by {state.angle:.1f}°")
        if not short:
            text += "; right click: back to where the grid was measured, or remove it"
        return text

    # --------------------------------------------------------------- the menu
    def menu(self, hit: Hit, parent=None) -> QtWidgets.QMenu:
        localization = hit.localization
        menu = QtWidgets.QMenu(parent)
        if isinstance(localization.marks, AreaBox):
            box = localization.marks
            menu.addAction("Back to where the grid was measured", box.restore)
            if len(box.points):
                shown = menu.addAction(f"Show the measured points ({len(box.points)})",
                                       lambda: self.show_points(localization, not box.points_shown))
                shown.setCheckable(True)
                shown.setChecked(box.points_shown)
            remove = menu.addAction("Remove the box", lambda: self.remove(localization))
        else:
            what = "crosses" if len(localization.marks.points) > 1 else "cross"
            remove = menu.addAction(f"Remove the {what} of {short_name(localization.name)}",
                                    lambda: self.remove(localization))
        remove.setShortcuts(portable.delete_keys())  # (also without the menu: :meth:`delete`; macOS: ⌫ too)
        remove.setShortcutVisibleInContextMenu(True)
        image = localization.image
        if len([loc for loc in self.on(image) if loc.marks is not None]) > 1:
            menu.addAction("Remove all the marks of this image", lambda: self.remove_all(image))
        return menu

    def show_menu(self, hit: Hit, position: QtCore.QPoint) -> None:
        parent = self.parent() if isinstance(self.parent(), QtWidgets.QWidget) else None
        menu = self.menu(hit, parent)
        try:
            menu.exec(position)
        finally:
            menu.deleteLater()

    def show_points(self, localization: Localization, shown: bool) -> None:
        """Show the measured points of a grid's box: a dot where each spectrum was measured."""
        localization.marks.show_points(shown)
        if shown:
            self.status.emit(f"{localization.name}: the {len(localization.marks.points)} points where the spectra were "
                             "measured")

    # --------------------------------------------------------------- copies
    @contextlib.contextmanager
    def copy_look(self, image):
        """Meanwhile (Edit ▸ Copy With Scale, Copy Enhanced Metafile With Scale: the plot as shown) the marks of
        ``image`` are drawn without the names of the files nor the handles of the boxes and lines: the crosses, lines,
        boxes (and measured points) alone."""
        items = []
        for localization in self.on(image):
            if localization.marks is not None:
                items += localization.marks.decorations()
            elif localization.profile in self.profiles.profiles and localization.profile.line is not None:
                items += [localization.profile.line.handles, localization.profile.line.label]
        hidden = []
        for item in items:
            try:
                if item.isVisible():
                    item.setVisible(False)
                    hidden.append(item)
            except RuntimeError:  # (the image was closed)
                pass
        try:
            yield
        finally:
            for item in hidden:
                try:
                    item.setVisible(True)
                except RuntimeError:
                    pass

    def paint(self, plot, painter: QtGui.QPainter, rect: QtCore.QRectF, scale: float = 1.0) -> None:
        """The marks on ``plot`` over its map drawn in ``rect`` (Edit ▸ Copy and Copy Enhanced Metafile: the map alone;
        ``scale``: pixels of the picture per pixel of the screen): the crosses, the dashed lines and boxes, the
        measured points shown, as on the screen — without the names of the files nor the handles."""
        x0, y0, w, h = plot.extent
        if w <= 0 or h <= 0:
            return

        def at(x: float, y: float) -> QtCore.QPointF:  # (the picture's first row on top: Y of the axes points up)
            return QtCore.QPointF(rect.x() + (x - x0) / w * rect.width(), rect.y() + (y0 + h - y) / h * rect.height())

        painter.save()
        painter.setClipRect(rect)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        for localization in [loc for loc in self.localizations if loc.image.plot is plot and self._alive(loc)]:
            marks, profile = localization.marks, localization.profile
            if isinstance(marks, PointMarks):
                _paint_crosses(painter, [at(p.x(), p.y()) for p in marks.points], scale)
            elif isinstance(marks, AreaBox):
                corners = [at(p.x(), p.y()) for p in marks.state.corners()]
                _paint_dashed(painter, corners + corners[:1], MARK_COLOUR, 1.6, 3.2, scale)
                if marks.points_shown:
                    _paint_dots(painter, [at(x, y) for x, y in zip(*marks.point_places())], scale)
            else:
                width = representation.current().profile_line_width
                _paint_dashed(painter, [at(p.x(), p.y()) for p in profile.points], self.profiles.line_colour(profile),
                              width, width + 1.8, scale)
                if profile.show_measured:
                    _paint_dots(painter, [at(p.x(), p.y()) for p in self.profiles.measured_places(profile)], scale)
                cuts = self.profiles.cut_places(profile)  # (the spectrum cuts of the line's window)
                _paint_crosses(painter, [at(p.x(), p.y()) for p, _c in cuts], scale, [c for _p, c in cuts],
                               CUT_SYMBOL, CUT_SIZE)
        painter.restore()


def _paint_dashed(painter: QtGui.QPainter, points: list[QtCore.QPointF], colour: QtGui.QColor, width: float,
                  halo: float, scale: float) -> None:
    """A dashed line through ``points`` as on the screen: ``colour`` on a dark line ``halo`` wide."""
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    for pen_colour, pen_width in ((HALO, halo), (colour, width)):
        painter.setPen(dash_pen(pen_colour, pen_width * scale, DASH * scale, GAP * scale))
        painter.drawPolyline(QtGui.QPolygonF(points))


def _paint_crosses(painter: QtGui.QPainter, points: list[QtCore.QPointF], scale: float,
                   colours: list[QtGui.QColor] | None = None, symbol: str = "+", size: float = CROSS_SIZE) -> None:
    """Crosses as the screen's (pyqtgraph's ``symbol``, ``size`` pixels: default those of a spectrum's place),
    filled with ``colours`` (one for each; default :data:`MARK_COLOUR`)."""
    pen = QtGui.QPen(HALO, 1.2 * scale)  # (the dark edge of the "+" and the "x" alike)
    pen.setCosmetic(True)
    for k, point in enumerate(points):
        painter.save()
        painter.translate(point)
        painter.scale(size * scale, size * scale)
        painter.setPen(pen)
        painter.setBrush(MARK_COLOUR if colours is None else colours[k])
        painter.drawPath(Symbols[symbol])
        painter.restore()


def _paint_dots(painter: QtGui.QPainter, points: list[QtCore.QPointF], scale: float) -> None:
    """The measured points as the screen's (:data:`DOT_SIZE` pixels)."""
    pen = QtGui.QPen(HALO, 0.8 * scale)
    pen.setCosmetic(True)
    painter.setPen(pen)
    painter.setBrush(MARK_COLOUR)
    radius = DOT_SIZE * scale / 2
    for point in points:
        painter.drawEllipse(point, radius, radius)


def _distance_to_segment(p: QtCore.QPointF, a: QtCore.QPointF, b: QtCore.QPointF) -> float:
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else min(max(((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / length2, 0.0), 1.0)
    return math.hypot(a.x() + t * dx - p.x(), a.y() + t * dy - p.y())
