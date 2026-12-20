# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Profiles on images — and on the maps of grid and line spectroscopies — once they are drawn: each line stays on
its image and can be edited — drag one of its points (Shift: horizontal or vertical from the next point) or the
whole line — and its profile window follows at once; a click on a line brings its window to the front and makes it
the profile chosen (drawn in the active profile colour, as the one drawn last): the Delete key removes it with its
window (the main window's key, :meth:`.MainWindow.delete_on_map`), and the arrow keys move it by a pixel of the image
(Shift: ten) to place it precisely (user's wish) — the whole line, or the point of it clicked (its square drawn
larger), until the map is clicked elsewhere (the map's own arrow keys again: a grid's point, a line's cursors...;
:meth:`ProfileManager.arrow_key`).  A right click on a line opens a menu: Add point /
Remove point, the active and default profile colours, Copy / Paste profile, Remove profile, Measure distance, Rotate
profile, Flip horizontally /
vertically, the influence radius (Maximum / Minimum / Average, its radius), Show selected points and Copy XYZ
to clipboard.  The profiles of one Multiple profile line stay together: editing one edits them all.  The line of a
line spectroscopy (Localize acquisition) is a dashed profile, whose menu can also show where its spectra were
measured (``measured``: fractions of the line's length, following the line as it is edited), and where the spectrum
cut of the line's window is (``cuts``, :meth:`ProfileManager.set_cuts`): a cross in the colour of its cursor, on the line
and on the curve of the profile's window.  While its window measures two points (Curve tool bar), the line shows where
the two numbered lines of the graph are (crosses 1, 2).

* :class:`ProfileLine`    - the drawing of a profile's line on its image
* :class:`Profile`        - one profile: its image, the points of its line, its window, its options
* :class:`ProfileEditor`  - the mouse over the profile lines of one image (drag, right click)
* :class:`ProfileManager` - every profile (the main window owns it): editing, the menu, copy / paste, colours

The profile itself is computed by :meth:`.data_windows.DataWindow.profile_dataset` (on the window's map: a grid's at
the sweep value shown, its profiles following the slider).
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.units import format_quantity
from ..processing import X_STEPS, process_curves
from ..processing.profile import LOOK_FOR, ProfileOptions
from . import clipboard, portable, representation
from .curve_tools import CurveMeasurement
from .data_windows import profile_options
from .image_tools import _pen, dash_pen, zoom_mapping

HANDLE_REACH = 6   # screen pixels: a press this near a point of a line takes that point
LINE_REACH = 4     # ... this near the line takes the whole line
START_COLOUR = QtGui.QColor(255, 230, 0)  # the square at the first point (yellow)
MEASURED_COLOUR = QtGui.QColor(0, 230, 255)  # the measured points of a line spectroscopy (as Localize acquisition's)
# The spectrum cuts of a line spectroscopy: a filled "x" with a dark edge, in the colour of the cut's cursor (an "x", not
# the "+" of a spectrum's place: told apart from it, and seen across a horizontal or vertical line)
CUT_SYMBOL = "x"
CUT_SIZE = 17         # screen pixels: on the image (as Localize acquisition's crosses)
CUT_GRAPH_SIZE = 14   # ... on the curve of the profile's window
CUT_EDGE = QtGui.QColor(0, 0, 0)
LOOK_FOR_TEXT = {"maximum": "Maximum", "minimum": "Minimum", "average": "Average"}
HANDLE_SIZE = 7       # screen pixels: the squares at the points of a line
CHOSEN_HANDLE_SIZE = 11  # ... the square of the point the arrow keys move
#: The arrow keys moving the profile chosen: (dx, dy) in pixels of the image, dx = 1 to the right, dy = 1 upwards as
#: shown (with Shift: ARROW_BIG_STEP pixels)
ARROW_KEYS = {QtCore.Qt.Key.Key_Left: (-1, 0), QtCore.Qt.Key.Key_Right: (1, 0),
              QtCore.Qt.Key.Key_Down: (0, -1), QtCore.Qt.Key.Key_Up: (0, 1)}
ARROW_BIG_STEP = 10


def _colour(value) -> QtGui.QColor:
    return QtGui.QColor(*value) if isinstance(value, (tuple, list)) else QtGui.QColor(value)


def _cross() -> QtGui.QPainterPath:
    """A thin "+" (the symbol of the points of Measure two points on the image)."""
    path = QtGui.QPainterPath()
    path.moveTo(-0.5, 0.0)
    path.lineTo(0.5, 0.0)
    path.moveTo(0.0, -0.5)
    path.lineTo(0.0, 0.5)
    return path


def along(points: list[QtCore.QPointF], fractions: list[float]) -> list[QtCore.QPointF]:
    """The places at ``fractions`` of the length of the line through ``points`` (from its first point)."""
    lengths = np.hypot(np.diff([p.x() for p in points]), np.diff([p.y() for p in points]))
    total = float(lengths.sum())
    if not fractions or total <= 0:
        return [QtCore.QPointF(points[0]) for _ in fractions]
    ends = np.concatenate([[0.0], np.cumsum(lengths)])
    places = []
    for distance in np.clip(np.asarray(fractions, dtype=float), 0.0, 1.0) * total:
        k = min(int(np.searchsorted(ends, distance, side="right")) - 1, len(lengths) - 1)
        t = (distance - ends[k]) / lengths[k] if lengths[k] > 0 else 0.0
        places.append(points[k] + (points[k + 1] - points[k]) * float(t))
    return places


def band_outline(plot, points: list[QtCore.QPointF], radius: float) -> tuple[list[float], list[float]]:
    """The edge of the band an influence radius covers around a line (axis units, pieces separated by NaN):
    lines at ``radius`` pixels on both sides of each segment and circles of that radius around its points."""
    pixels = [plot.pixel_coordinates(p) for p in points]
    xs: list[float] = []
    ys: list[float] = []

    def add(path) -> None:
        for r, c in path:
            at = plot.axis_position(r, c)
            xs.append(at.x())
            ys.append(at.y())
        xs.append(math.nan)
        ys.append(math.nan)

    for a, b in zip(pixels, pixels[1:]):
        dr, dc = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dr, dc) or 1.0
        nr, nc = -dc / length * radius, dr / length * radius
        add([(a[0] + nr, a[1] + nc), (b[0] + nr, b[1] + nc)])
        add([(a[0] - nr, a[1] - nc), (b[0] - nr, b[1] - nc)])
    circle = np.linspace(0.0, 2 * math.pi, 49)
    for r, c in pixels:
        add(zip(r + radius * np.sin(circle), c + radius * np.cos(circle)))
    return xs, ys


class ProfileLine:
    """The line of a profile on its image: a light line on a dark one (seen on any colours; both dashed for a line
    spectroscopy), a small square at each of its points (the first one yellow; the one the arrow keys move larger),
    its number at the start;
    with an influence radius the band it covers (dashed); with Show selected points the points the profile took;
    with Show the measured points those of a line spectroscopy; its spectrum cuts, each an "x" in its colour; while
    its window measures two points, a white cross on a dark one at each, numbered as the lines of the graph."""

    def __init__(self, plot, number: int):
        self.plot = plot
        self.band = pg.PlotCurveItem()
        self.dark = pg.PlotCurveItem()
        self.light = pg.PlotCurveItem()
        self.selected = pg.ScatterPlotItem(size=5, symbol="o", pen=pg.mkPen(0, 0, 0))
        self.measured = pg.ScatterPlotItem(size=5, symbol="o", pen=pg.mkPen(0, 0, 0, width=0.8),
                                           brush=pg.mkBrush(MEASURED_COLOUR))
        self.handles = pg.ScatterPlotItem(size=HANDLE_SIZE, symbol="s", pen=pg.mkPen(0, 0, 0))
        self.cuts = pg.ScatterPlotItem(size=CUT_SIZE, symbol=CUT_SYMBOL, pen=pg.mkPen(CUT_EDGE, width=1.2))
        self.cuts.setVisible(False)
        self.label = pg.TextItem(str(number), color=(255, 255, 255), fill=pg.mkBrush(0, 0, 0, 160), anchor=(1.1, 1.1))
        self.marks_dark = pg.ScatterPlotItem(size=19, symbol=_cross(), pen=pg.mkPen(0, 0, 0, width=4), brush=None)
        self.marks = pg.ScatterPlotItem(size=19, symbol=_cross(), pen=pg.mkPen(255, 255, 255, width=2), brush=None)
        # (as the labels of the lines in the graph)
        self.mark_labels = [pg.TextItem(str(k), color=(0, 0, 0), fill=pg.mkBrush(255, 255, 255, 230),
                                        border=pg.mkPen(0, 0, 0), anchor=(-0.25, 1.25)) for k in (1, 2)]
        self.items = [self.band, self.dark, self.light, self.selected, self.measured, self.handles, self.cuts,
                      self.label, self.marks_dark, self.marks, *self.mark_labels]
        for k, item in enumerate(self.items):
            item.setZValue(22 + 0.1 * k)
            plot.plot.vb.addItem(item, ignoreBounds=True)

    def update(self, points: list[QtCore.QPointF], colour, width: float, band=None,
               selected: list[QtCore.QPointF] = (), dashed: bool = False,
               measured: list[QtCore.QPointF] = (), marks: list[QtCore.QPointF] = (),
               cuts: list[tuple[QtCore.QPointF, QtGui.QColor]] = (), chosen: int | None = None) -> None:
        """``chosen``: the point the arrow keys move (its square larger)."""
        colour = _colour(colour)
        x, y = [p.x() for p in points], [p.y() for p in points]
        pen = dash_pen if dashed else _pen
        self.dark.setData(x, y, pen=pen(QtGui.QColor(0, 0, 0), width + 1.8))
        self.light.setData(x, y, pen=pen(colour, width))
        self.measured.setVisible(bool(measured))
        self.measured.setData([p.x() for p in measured], [p.y() for p in measured])
        self.handles.setData(x, y, brush=[pg.mkBrush(START_COLOUR)] + [pg.mkBrush(255, 255, 255)] * (len(points) - 1),
                             size=[CHOSEN_HANDLE_SIZE if k == chosen else HANDLE_SIZE for k in range(len(points))])
        self.cuts.setVisible(bool(cuts))
        if cuts:
            self.cuts.setData([p.x() for p, _c in cuts], [p.y() for p, _c in cuts],
                              brush=[pg.mkBrush(c) for _p, c in cuts])
        else:
            self.cuts.setData([], [])
        self.band.setVisible(band is not None)
        if band is not None:
            self.band.setData(*band, connect="finite", pen=_pen(colour, 1.0, dashed=True))
        self.selected.setVisible(bool(selected))
        self.selected.setData([p.x() for p in selected], [p.y() for p in selected], brush=pg.mkBrush(colour))
        self.label.setPos(points[0])
        for item in (self.marks_dark, self.marks):
            item.setVisible(bool(marks))
            item.setData([p.x() for p in marks], [p.y() for p in marks])
        for k, label in enumerate(self.mark_labels):
            label.setVisible(k < len(marks))
            if k < len(marks):
                label.setPos(marks[k])

    def remove(self) -> None:
        try:
            for item in self.items:
                self.plot.plot.vb.removeItem(item)
        except RuntimeError:  # the image was closed first
            pass
        self.items = []


@dataclasses.dataclass(eq=False)
class Profile:
    """One profile: the points of its line on its image (axis units), its window and how it takes its values."""

    image: object                    # the window of the map: an ImageWindow, a GridWindow or a LineWindow
    points: list[QtCore.QPointF]
    number: int
    window: QtWidgets.QMdiSubWindow  # its curve window
    options: ProfileOptions
    show_selected: bool = False
    group: list = dataclasses.field(default_factory=list)  # the profiles drawn together (itself included)
    line: ProfileLine | None = None
    selected: list[QtCore.QPointF] = dataclasses.field(default_factory=list)  # the points it took (axis units)
    dashed: bool = False  # a line spectroscopy's (Localize acquisition)
    measured: list[float] = dataclasses.field(default_factory=list)  # ... where its spectra were: fractions of its length
    show_measured: bool = False
    #: ... where the spectrum cuts of its window are (fractions of its length) and the colours of their cursors
    cuts: list[tuple[float, QtGui.QColor]] = dataclasses.field(default_factory=list)
    cut_marks: object = None  # their crosses on the curve of its window (made with the first cut)

    @property
    def plot(self):
        return self.image.map_plot()

    def dataset(self):
        return self.window.widget().dataset


@dataclasses.dataclass
class Hit:
    """What is under the mouse: a point of a profile's line (``index``: which) or the line (``index``: the segment,
    ``point``: the nearest position on it)."""

    profile: Profile
    kind: str           # "point" or "line"
    index: int
    point: QtCore.QPointF


class ProfileEditor(QtCore.QObject):
    """The mouse over the profile lines of one image: drag a point (Shift: horizontal or vertical from the next
    point) or the whole line with the left button; a right click on a line opens its menu.  A press on a line or a
    point chooses it for the arrow keys, a press elsewhere on the map gives them back to the map.  Elsewhere the mouse
    is left to the image (and to the other tools, :meth:`ProfileManager.busy`)."""

    def __init__(self, manager: "ProfileManager", plot):
        super().__init__(manager)
        self.manager = manager
        self.plot = plot
        # (both kept: compared without asking the plot, which may be deleted first)
        self.viewport = plot.viewport()
        self.widget = plot  # (the keys: the map has the focus, not its viewport)
        self.viewport.installEventFilter(self)
        self.widget.installEventFilter(self)
        self._drag: tuple | None = None   # (profile, point index or None for the whole line, start, points then)
        self._menu: Hit | None = None     # between a right press on a line and its release
        self._cursor: QtCore.Qt.CursorShape | None = None  # the cursor before it showed a line under the mouse

    def eventFilter(self, watched, event) -> bool:
        if watched is self.widget:
            if event.type() in (QtCore.QEvent.Type.ShortcutOverride, QtCore.QEvent.Type.KeyPress):
                return self.manager.arrow_key(self.plot, event)
            return False
        if watched is not self.viewport:
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.MouseMove:
            if self._drag is not None:
                self._dragged(event)
            elif not event.buttons():
                self._hover(event.position())
            return False  # the read-out line still follows the mouse
        if kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonDblClick):
            if self.manager.busy(self.plot):
                return False
            hit = self.manager.hit(self.plot, event.position())
            if hit is None:
                self.manager.choose(None)  # (the map's own arrow keys again: a grid's point...)
                return False
            self.manager.choose(hit.profile, hit.index if hit.kind == "point" else None)
            try:  # (a text chosen on the map no longer: Delete and the arrow keys are the line's)
                if self.plot.scene() is not None:
                    self.plot.scene().setFocusItem(None)
            except RuntimeError:
                pass
            if event.button() == QtCore.Qt.MouseButton.LeftButton:
                self._drag = (hit.profile, hit.index if hit.kind == "point" else None,
                              self.manager.view_point(self.plot, event.position()), list(hit.profile.points))
                self.manager.set_active(hit.profile)
                self.manager.bring_forward(hit.profile)
            elif event.button() == QtCore.Qt.MouseButton.RightButton:
                self._menu = hit
            return True  # the image does not move
        if kind == QtCore.QEvent.Type.MouseButtonRelease:
            if self._drag is not None and event.button() == QtCore.Qt.MouseButton.LeftButton:
                profile = self._drag[0]
                self._drag = None
                self.manager.status.emit(self.manager.measure_text(profile))
                return True
            if self._menu is not None and event.button() == QtCore.Qt.MouseButton.RightButton:
                hit, self._menu = self._menu, None
                self.manager.show_menu(hit, event.globalPosition().toPoint())
                return True
        return False

    def _hover(self, position: QtCore.QPointF) -> None:
        over = not self.manager.busy(self.plot) and self.manager.hit(self.plot, position) is not None
        try:
            if over and self._cursor is None:
                self._cursor = self.viewport.cursor().shape()
                self.viewport.setCursor(QtCore.Qt.CursorShape.SizeAllCursor)
            elif not over and self._cursor is not None:
                self.viewport.setCursor(self._cursor)
                self._cursor = None
        except RuntimeError:
            pass

    def _dragged(self, event) -> None:
        profile, index, start, before = self._drag
        point = self.manager.view_point(self.plot, event.position())
        if index is None:  # the whole line
            delta = point - start
            points = [p + delta for p in before]
        else:
            if event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier:
                point = self.manager.constrained(self.plot, before[index - 1] if index > 0 else before[1], point)
            points = list(before)
            points[index] = self.manager.inside(self.plot, point)
        self.manager.set_points(profile, points)

    def stop(self) -> None:
        for watched in (self.viewport, self.widget):
            try:
                watched.removeEventFilter(self)
            except RuntimeError:
                pass


class ProfileManager(QtCore.QObject):
    """Every profile drawn on the images (see the module's description).

    ``opener(image window, dataset)`` opens a profile's window (the main window places it next to the image);
    ``busy(plot)`` tells when another mouse tool uses the image (zoom, local plane, a profile line begun);
    ``store``: where the colours chosen are saved (Settings).
    """

    status = QtCore.Signal(str)       # a message for the status bar
    copied_changed = QtCore.Signal()  # Copy profile: Paste profile can be used

    def __init__(self, parent, opener, busy=None, store: QtCore.QSettings | None = None):
        super().__init__(parent)
        self.opener = opener
        self._busy = busy or (lambda plot: False)
        self.store = store
        self.profiles: list[Profile] = []
        self.active: Profile | None = None
        # The arrow keys move the active profile on its map (drawn, clicked or dragged last; not once its map was
        # clicked elsewhere): its point chosen_point, or the whole line (None)
        self.keys = False
        self.chosen_point: int | None = None
        self.copied: dict | None = None
        self._editors: dict[int, ProfileEditor] = {}  # id(image window) -> its editor
        self._menu_position = QtCore.QPoint()

    # ------------------------------------------------------------------ profiles
    def create(self, image, points, group: list | None = None, options: ProfileOptions | None = None,
               show_selected: bool | None = None) -> Profile | None:
        """A new profile of ``image`` along ``points`` (axis units) in a new window, "Profile n from …"; ``group``:
        the profiles drawn together with it (Multiple profile).  None if the line misses the image."""
        settings = representation.current()
        options = dataclasses.replace(options) if options is not None else profile_options()
        number = image.profile_count + 1
        dataset = image.profile_dataset(points, number, options)
        if dataset is None:
            return None
        image.profile_count = number
        window = self.opener(image, dataset)
        profile = Profile(image=image, points=[QtCore.QPointF(p) for p in points], number=number, window=window,
                          options=options, group=group if group is not None else [],
                          show_selected=settings.show_selected_points if show_selected is None else show_selected)
        profile.group.append(profile)
        profile.line = ProfileLine(image.map_plot(), number)
        self.profiles.append(profile)
        if id(image) not in self._editors:
            self._editors[id(image)] = ProfileEditor(self, image.map_plot())
            image.displayed_changed.connect(lambda *_args, im=image: self._image_changed(im))
            image.destroyed.connect(lambda *_args, key=id(image): self._image_closed(key))
        window.destroyed.connect(lambda *_args, p=profile: self._window_closed(p))
        window.widget().measurement_moved.connect(lambda *_args, p=profile: self._measurement_moved(p))
        self._take(profile, dataset)
        self.choose(profile)  # (the arrow keys move the line drawn)
        return profile

    def profiles_on(self, image) -> list[Profile]:
        return [p for p in self.profiles if p.image is image]

    def busy(self, plot) -> bool:
        return bool(self._busy(plot))

    def _window_closed(self, profile: Profile) -> None:
        """A profile's window closed: its line leaves the image."""
        if profile in self.profiles:
            self.profiles.remove(profile)
        if profile in profile.group:
            profile.group.remove(profile)
        if profile.line is not None:
            profile.line.remove()
        if self.active is profile:
            self.active = None

    def _image_closed(self, key: int) -> None:
        """An image closed: its profiles keep their windows (as they are, without the crosses of a line spectroscopy's
        cuts), no more lines to edit."""
        for profile in [p for p in self.profiles if id(p.image) == key]:
            self.profiles.remove(profile)
            if profile in profile.group:
                profile.group.remove(profile)
            profile.cuts = []
            self._graph_cuts(profile)
        editor = self._editors.pop(key, None)
        if editor is not None:
            editor.deleteLater()
        if self.active is not None and id(self.active.image) == key:
            self.active = None

    def _measurement_moved(self, profile: Profile) -> None:
        """Measure two points in the profile's window began, moved or stopped: its crosses on the image follow."""
        if profile in self.profiles:
            self.draw(profile)

    def _image_changed(self, image) -> None:
        """The image shows other values (processing, channel...): its profiles take them."""
        for profile in self.profiles_on(image):
            self.refresh(profile)

    # ----------------------------------------------------------------- geometry
    @staticmethod
    def view_point(plot, position: QtCore.QPointF) -> QtCore.QPointF:
        """Axis units of a position (pixels) of the image's viewport."""
        return plot.plot.vb.mapSceneToView(plot.mapToScene(position.toPoint()))

    @staticmethod
    def screen_point(plot, point: QtCore.QPointF) -> QtCore.QPointF:
        """The viewport position (pixels) of a point in axis units."""
        return QtCore.QPointF(plot.mapFromScene(plot.plot.vb.mapViewToScene(point)))

    @staticmethod
    def inside(plot, point: QtCore.QPointF) -> QtCore.QPointF:
        """``point`` kept on the image."""
        x0, y0, w, h = plot.extent
        return QtCore.QPointF(min(max(point.x(), x0), x0 + w), min(max(point.y(), y0), y0 + h))

    @staticmethod
    def constrained(plot, anchor: QtCore.QPointF, point: QtCore.QPointF) -> QtCore.QPointF:
        """``point`` moved so that the line from ``anchor`` is horizontal or vertical (the nearer, on the screen)."""
        width, height = plot.plot.vb.viewPixelSize()
        dx, dy = (point.x() - anchor.x()) / (width or 1.0), (point.y() - anchor.y()) / (height or 1.0)
        return QtCore.QPointF(point.x(), anchor.y()) if abs(dx) >= abs(dy) else QtCore.QPointF(anchor.x(), point.y())

    def hit(self, plot, position: QtCore.QPointF) -> Hit | None:
        """The point or line of a profile under ``position`` (viewport pixels) of ``plot``: points first, the active
        profile first."""
        candidates = [p for p in reversed(self.profiles) if p.plot is plot]
        if self.active in candidates:
            candidates.remove(self.active)
            candidates.insert(0, self.active)
        try:
            screens = {id(p): [self.screen_point(plot, q) for q in p.points] for p in candidates}
        except RuntimeError:  # the image was closed
            return None
        for profile in candidates:
            for index, at in enumerate(screens[id(profile)]):
                if math.hypot(at.x() - position.x(), at.y() - position.y()) <= HANDLE_REACH:
                    return Hit(profile, "point", index, QtCore.QPointF(profile.points[index]))
        for profile in candidates:
            screen = screens[id(profile)]
            for index, (a, b) in enumerate(zip(screen, screen[1:])):
                dx, dy = b.x() - a.x(), b.y() - a.y()
                length2 = dx * dx + dy * dy
                t = 0.0 if length2 == 0 else ((position.x() - a.x()) * dx + (position.y() - a.y()) * dy) / length2
                t = min(max(t, 0.0), 1.0)
                if math.hypot(a.x() + t * dx - position.x(), a.y() + t * dy - position.y()) <= LINE_REACH:
                    p, q = profile.points[index], profile.points[index + 1]
                    return Hit(profile, "line", index, p + (q - p) * t)
        return None

    # ------------------------------------------------------------------ updates
    def set_points(self, profile: Profile, points, together: bool = True) -> bool:
        """New points for a profile's line — and for the profiles drawn with it, carried to their images as
        Multiple profile does: lines and windows follow at once.  False (nothing changed) if the line would miss
        the image."""
        points = [QtCore.QPointF(p) for p in points]
        if profile is self.active and len(points) != len(profile.points):  # (a point added or removed)
            self.chosen_point = None
        targets = {profile: points}
        if together:
            rect, unit = profile.image.frame()
            for other in profile.group:
                if other is not profile and other in self.profiles:
                    mapping = zoom_mapping(rect, unit, *other.image.frame())
                    targets[other] = [mapping(QtCore.QRectF(p, p)).topLeft() for p in points]
        datasets = {p: p.image.profile_dataset(pts, p.number, p.options) for p, pts in targets.items()}
        if datasets[profile] is None:
            self.status.emit(f"Profile {profile.number}: the line would leave the image")
            return False
        for p, pts in targets.items():
            p.points = pts
            if datasets[p] is not None:
                self._take(p, datasets[p])
            else:  # (Multiple profile: the line misses this image now; its window keeps the last profile)
                self.draw(p)
        if together:
            self.status.emit(self.measure_text(profile, short=True))
        return True

    def refresh(self, profile: Profile) -> None:
        """The profile again (its options or its image changed)."""
        dataset = profile.image.profile_dataset(profile.points, profile.number, profile.options)
        if dataset is not None:
            self._take(profile, dataset)

    def _take(self, profile: Profile, dataset) -> None:
        """Show a new profile in its window, and its line."""
        widget = profile.window.widget()
        if widget.dataset is not dataset:
            widget.replace_dataset(dataset)
        line = dataset.metadata["Profile line"]
        plot = profile.plot
        if profile.options.influence and profile.options.look_for != "average" and line.get("selected"):
            profile.selected = [plot.axis_position(r, c) for r, c in line["selected"]]
        else:  # the points the profile took along its line
            xs, ys = profile.image.profile_positions(profile.points)
            profile.selected = [QtCore.QPointF(x, y) for x, y in zip(xs, ys)]
        self.draw(profile)

    def draw(self, profile: Profile) -> None:
        """The line of ``profile`` with the colours of Settings ▸ Profile (active / default)."""
        try:
            band = band_outline(profile.plot, profile.points, profile.options.radius) if profile.options.influence \
                else None
            chosen = self.chosen_point if self.keys and profile is self.active else None
            profile.line.update(profile.points, self.line_colour(profile), representation.current().profile_line_width,
                                band, profile.selected if profile.show_selected else [], profile.dashed,
                                self.measured_places(profile) if profile.show_measured else [],
                                self.measure_marks(profile), self.cut_places(profile), chosen)
        except RuntimeError:  # the image was closed
            pass

    def line_colour(self, profile: Profile) -> QtGui.QColor:
        """The colour of the line of ``profile``: the active or the default profile colour."""
        settings = representation.current()
        return _colour(settings.active_profile_colour if profile is self.active else settings.default_profile_colour)

    @staticmethod
    def measured_places(profile: Profile) -> list[QtCore.QPointF]:
        """Where the spectra of a line spectroscopy were measured, on its line as it is now (axis units)."""
        return along(profile.points, profile.measured)

    # ------------------------------------------------- the cuts of a line spectroscopy
    def set_cuts(self, profile: Profile, cuts: list[tuple[float, QtGui.QColor]]) -> None:
        """Where the spectrum cuts of a line spectroscopy are along its line (Localize acquisition, the line window's
        cursors moved): ``cuts`` (fraction of the line's length, colour of the cut's cursor) — a cross at each on the
        line and on the curve of the profile's window; none: no crosses."""
        profile.cuts = [(float(f), QtGui.QColor(c)) for f, c in cuts]
        if profile in self.profiles:
            self.draw(profile)
        self._graph_cuts(profile)

    @staticmethod
    def cut_places(profile: Profile) -> list[tuple[QtCore.QPointF, QtGui.QColor]]:
        """The spectrum cuts of a line spectroscopy on its line as it is now (axis units), with their colours."""
        if not profile.cuts:
            return []
        places = along(profile.points, [f for f, _c in profile.cuts])
        return [(place, colour) for place, (_f, colour) in zip(places, profile.cuts)]

    @staticmethod
    def graph_cut_places(profile: Profile) -> list[tuple[float, float, QtGui.QColor]]:
        """The spectrum cuts of a line spectroscopy on the curve of the profile's window: (x, y) where each is on its
        first curve as plotted (logarithmic axes: their logarithms), with their colours; none without a curve."""
        widget = profile.window.widget()
        curves = widget.plotted_curves(widget.plot) if profile.cuts else []
        if not curves:
            return []
        xs, ys = profile.image.profile_positions(profile.points)
        x = np.asarray(widget.dataset.x.values, dtype=float)
        n = min(len(x), len(xs))
        if n < 2:
            return []
        # the fraction of the line's length at each point of the profile (the cuts are given so, :func:`along`)
        lengths = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(xs[:n]), np.diff(ys[:n])))])
        if not lengths[-1] > 0:
            return []
        x, fractions = x[:n], lengths / lengths[-1]
        x_steps = [step for step in widget.curve_steps if step.get("step") in X_STEPS]
        if x_steps:  # x as plotted (Invert X, Redimension): the fractions on the same points
            x, fractions, _unit = process_curves(x, fractions, x_steps)
        known = np.isfinite(x) & np.isfinite(fractions)
        order = np.argsort(fractions[known])
        x_along, f_along = x[known][order], fractions[known][order]
        _name, cx, cy, _unit = curves[0]
        cx, cy = np.asarray(cx, dtype=float), np.asarray(cy, dtype=float)
        ok = np.isfinite(cx) & np.isfinite(cy)
        if len(f_along) < 2 or ok.sum() < 2:
            return []
        order = np.argsort(cx[ok])
        cx, cy = cx[ok][order], cy[ok][order]
        ctrl = widget.plot.getPlotItem().ctrl
        log_x, log_y = ctrl.logXCheck.isChecked(), ctrl.logYCheck.isChecked()
        places = []
        for fraction, colour in profile.cuts:
            at = float(np.interp(fraction, f_along, x_along))
            value = float(np.interp(at, cx, cy))
            if log_x:
                at = math.log10(at) if at > 0 else math.nan
            if log_y:
                value = math.log10(value) if value > 0 else math.nan
            if math.isfinite(at) and math.isfinite(value):
                places.append((at, value, colour))
        return places

    def _graph_cuts(self, profile: Profile) -> None:
        """The crosses of a line spectroscopy's cuts on the curve of the profile's window, drawn again — also each
        time its curve is (``after_restyle``: its line edited, its curve processing...); none once the profile is no
        longer edited (its image closed)."""
        try:
            widget = profile.window.widget()
            plot = getattr(widget, "plot", None)
        except RuntimeError:  # (its window was closed)
            return
        if not isinstance(plot, pg.PlotWidget):
            return
        item = profile.cut_marks
        if item is None:
            if not profile.cuts:
                return
            item = pg.ScatterPlotItem(size=CUT_GRAPH_SIZE, symbol=CUT_SYMBOL, pen=pg.mkPen(CUT_EDGE, width=1.0))
            item.setZValue(20)  # (over the curves)
            plot.getPlotItem().vb.addItem(item, ignoreBounds=True)  # (not a curve of the graph: stays when drawn again)
            profile.cut_marks = item
            plot.after_restyle = [*getattr(plot, "after_restyle", ()), lambda p=profile: self._graph_cuts(p)]
        try:
            places = self.graph_cut_places(profile) if profile in self.profiles else []
        except RuntimeError:  # (its image was closed)
            places = []
        item.setVisible(bool(places))
        if places:
            item.setData([x for x, _y, _c in places], [y for _x, y, _c in places],
                         brush=[pg.mkBrush(c) for _x, _y, c in places])
        else:
            item.setData([], [])

    @staticmethod
    def measure_marks(profile: Profile) -> list[QtCore.QPointF]:
        """Where the two lines of Measure two points in the profile's window are on its line on the image (axis
        units), 1 then 2; none when that window does not measure two points."""
        widget = profile.window.widget()
        measurement = getattr(widget, "measurement", None)
        if not isinstance(measurement, CurveMeasurement):
            return []
        xs, ys = profile.image.profile_positions(profile.points)
        x = np.asarray(widget.dataset.x.values, dtype=float)
        n = min(len(x), len(xs))
        x, places = x[:n], np.stack([xs[:n], ys[:n]])
        x_steps = [step for step in widget.curve_steps if step.get("step") in X_STEPS]
        if x_steps:  # x as plotted (Invert X, Redimension): the places on the same points
            x, places, _unit = process_curves(x, places, x_steps)
        if len(x) < 2:
            return []
        if x[0] > x[-1]:  # (np.interp: rising x)
            x, places = x[::-1], places[:, ::-1]
        return [QtCore.QPointF(float(np.interp(at, x, places[0])), float(np.interp(at, x, places[1])))
                for at in measurement.positions()]

    def set_active(self, profile: Profile | None) -> None:
        """The active profile (drawn in the active profile colour): the one used or whose window is active."""
        before, self.active = self.active, profile
        if profile is not before:  # (the point chosen was the other line's: the arrow keys move this whole line)
            self.chosen_point = None
        for p in {before, profile} - {None}:
            if p in self.profiles:
                self.draw(p)

    # ---------------------------------------------------------------- arrow keys
    def choose(self, profile: Profile | None, point: int | None = None) -> None:
        """The arrow keys for ``profile`` (made the active one): its point ``point`` (its square larger), or the whole
        line (None) — the line drawn, clicked or dragged last.  ``profile`` None (its map clicked elsewhere): for none,
        the map's own arrow keys again (a grid's point, a line's cursors...)."""
        if profile is None:
            if self.keys:
                self.keys = False
                if self.active in self.profiles:
                    self.draw(self.active)
            return
        self.keys = True
        self.set_active(profile)  # (drawn)
        point = point if point is not None and 0 <= point < len(profile.points) else None
        if point != self.chosen_point:
            self.chosen_point = point
            self.draw(profile)

    def arrow_key(self, plot, event) -> bool:
        """An arrow key on the map ``plot`` (it has the focus): the profile chosen on it (:meth:`choose`) moved by a
        pixel of the image — ten with Shift (:meth:`nudge`).  True if the key is the profile's: a ShortcutOverride
        accepted, so that the map's own arrow keys (a grid's point...) wait; False if it is not (no profile chosen on
        this map, another mouse tool on it, a line begun, a text chosen on it)."""
        move = ARROW_KEYS.get(event.key())
        modifiers = event.modifiers() & ~QtCore.Qt.KeyboardModifier.KeypadModifier  # (macOS: the arrows' own)
        shift = modifiers == QtCore.Qt.KeyboardModifier.ShiftModifier
        if move is None or not (shift or modifiers == QtCore.Qt.KeyboardModifier.NoModifier):
            return False  # (Alt + arrow keys: a lattice's)
        profile = self.active
        if not self.keys or profile not in self.profiles or self.busy(plot):
            return False
        try:
            focus = plot.scene().focusItem() if plot.scene() is not None else None
            if profile.plot is not plot or not (focus is None or isinstance(focus, pg.ViewBox)):
                return False  # (a text chosen on the map keeps the keys; the view, clicked, has none of its own)
        except RuntimeError:  # (its image was closed)
            return False
        event.accept()
        if event.type() == QtCore.QEvent.Type.KeyPress:
            step = ARROW_BIG_STEP if shift else 1
            self.nudge(profile, move[0] * step, move[1] * step, self.chosen_point)
        return True

    def nudge(self, profile: Profile, dx: int, dy: int, point: int | None = None) -> bool:
        """``profile`` moved by (``dx``, ``dy``) pixels of its image (``dx`` to the right, ``dy`` upwards, as shown) —
        its point ``point``, or the whole line (None); not past the edges of the image (a line already over one goes
        no further, the last step to the edge shorter).  False if it did not move."""
        plot = profile.plot
        if plot.data is None:
            return False
        x0, y0, w, h = plot.extent
        rows, cols = plot.data.shape
        left, right = sorted((x0, x0 + w))
        bottom, top = sorted((y0, y0 + h))
        size_x, size_y = abs(w) / cols, abs(h) / rows

        def kept(step: float, low: float, high: float, lowest: float, highest: float, size: float) -> float:
            """``step`` not taking points between ``low`` and ``high`` past ``lowest`` / ``highest``."""
            room = highest - high if step > 0 else lowest - low
            step = min(step, max(0.0, room)) if step > 0 else max(step, min(0.0, room))
            return step if abs(step) > 1e-6 * size else 0.0  # (at the edge: rounding left aside)

        points = list(profile.points)
        moving = points if point is None else [points[point]]
        xs, ys = [p.x() for p in moving], [p.y() for p in moving]
        step = QtCore.QPointF(kept(dx * size_x, min(xs), max(xs), left, right, size_x),
                              kept(dy * size_y, min(ys), max(ys), bottom, top, size_y))
        if step.isNull():
            return False
        if point is None:
            points = [p + step for p in points]
        else:
            points[point] = points[point] + step
        return self.set_points(profile, points)

    def window_activated(self, window) -> None:
        profile = next((p for p in self.profiles if p.window is window), None)
        if profile is not None:
            self.set_active(profile)

    @staticmethod
    def bring_forward(profile: Profile) -> None:
        """A click on a profile's line on the image: its window comes to the front (which window is which, among many
        lines), shown again if it was minimized; the image stays the active window (a Profile tool on goes on)."""
        window = profile.window
        try:
            if window.isMinimized():
                window.showNormal()
            window.raise_()
        except RuntimeError:  # (its window was closed meanwhile)
            pass

    # --------------------------------------------------------------------- menu
    def menu(self, hit: Hit, parent=None) -> QtWidgets.QMenu:
        """The right-click menu of a profile's line."""
        profile = hit.profile
        menu = QtWidgets.QMenu(parent)
        add = menu.addAction("Add point", lambda: self.add_point(hit))
        add.setEnabled(hit.kind == "line")
        remove = menu.addAction("Remove point", lambda: self.remove_point(profile, hit.index))
        remove.setEnabled(hit.kind == "point" and len(profile.points) > 2)
        menu.addSeparator()
        menu.addAction("Change active profile color", lambda: self.choose_colour("active"))
        menu.addAction("Change default profile color", lambda: self.choose_colour("default"))
        menu.addSeparator()
        menu.addAction("Copy profile", lambda: self.copy(profile))
        paste = menu.addAction("Paste profile", lambda: self.paste(profile.image))
        paste.setShortcut(QtGui.QKeySequence("Ctrl+Shift+V"))
        paste.setEnabled(self.copied is not None)
        remove_profile = menu.addAction("Remove profile", lambda: self.remove(profile))
        remove_profile.setShortcuts(portable.delete_keys())  # (also without the menu: the profile chosen on the
        remove_profile.setShortcutVisibleInContextMenu(True)  # map; macOS: ⌫ too)
        menu.addAction("Measure distance", lambda: self.measure(profile))
        menu.addSeparator()
        menu.addAction("Rotate profile", lambda: self.rotate_dialog(profile))
        menu.addAction("Flip horizontally", lambda: self.flip(profile, horizontal=True))
        menu.addAction("Flip vertically", lambda: self.flip(profile, horizontal=False))
        menu.addSeparator()
        if profile.options.influence:
            menu.addAction("Disable influence radius", lambda: self.set_options(profile, influence=False))
            # (a parent: PySide's addMenu("title") gives a submenu that Python deletes when this function returns)
            looks = QtWidgets.QMenu("Influence radius looks for", menu)
            menu.addMenu(looks)
            choices = QtGui.QActionGroup(looks)
            for key in LOOK_FOR:  # (*_args: Qt passes "checked", which must not become k)
                action = looks.addAction(LOOK_FOR_TEXT[key],
                                         lambda *_args, k=key: self.set_options(profile, look_for=k))
                action.setCheckable(True)
                action.setChecked(profile.options.look_for == key)
                choices.addAction(action)
            looks.addSeparator()
            looks.addAction(f"Radius: {profile.options.radius:g} px...", lambda: self.radius_dialog(profile))
        else:
            menu.addAction("Enable influence radius", lambda: self.set_options(profile, influence=True))
        shown = menu.addAction("Show selected points", lambda: self.set_show_selected(profile, not profile.show_selected))
        shown.setCheckable(True)
        shown.setChecked(profile.show_selected)
        if profile.measured:  # a line spectroscopy (Localize acquisition)
            measured = menu.addAction(f"Show the measured points ({len(profile.measured)})",
                                      lambda: self.set_show_measured(profile, not profile.show_measured))
            measured.setCheckable(True)
            measured.setChecked(profile.show_measured)
        menu.addAction("Copy XYZ to clipboard", lambda: self.copy_xyz(profile))
        return menu

    def show_menu(self, hit: Hit, position: QtCore.QPoint) -> None:
        self.set_active(hit.profile)
        self._menu_position = QtCore.QPoint(position)
        menu = self.menu(hit, self.parent() if isinstance(self.parent(), QtWidgets.QWidget) else None)
        try:
            menu.exec(position)
        finally:
            menu.deleteLater()

    def _dialog_parent(self):
        parent = self.parent()
        return parent if isinstance(parent, QtWidgets.QWidget) else None

    # -------------------------------------------------------------------- points
    def add_point(self, hit: Hit) -> bool:
        """Add point: a new point of the line where it was clicked (the line then has one segment more)."""
        points = list(hit.profile.points)
        points.insert(hit.index + 1, QtCore.QPointF(hit.point))
        return self.set_points(hit.profile, points)

    def remove_point(self, profile: Profile, index: int) -> bool:
        """Remove point: the line goes straight from the point before to the point after (at least 2 points stay)."""
        if len(profile.points) <= 2:
            return False
        return self.set_points(profile, [p for k, p in enumerate(profile.points) if k != index])

    def _centre(self, points) -> tuple[float, float]:
        xs, ys = [p.x() for p in points], [p.y() for p in points]
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    def rotate(self, profile: Profile, degrees: float) -> bool:
        """Rotate profile: the line turned by ``degrees`` (counter-clockwise) about its centre — as seen on the
        image (images with X and Y in other units, line spectroscopy maps: in pixels)."""
        plot = profile.plot
        angle = math.radians(degrees)
        cos, sin = math.cos(angle), math.sin(angle)
        ratio = plot.plot.vb.state["aspectLocked"]
        lengths = bool(ratio) and math.isclose(float(ratio), 1.0)  # true X/Y proportions: X and Y in one unit
        if lengths:
            coords = [(p.x(), p.y()) for p in profile.points]
        else:
            coords = [(c, -r) for r, c in (plot.pixel_coordinates(p) for p in profile.points)]  # (Y upwards)
        cx, cy = self._centre([QtCore.QPointF(*c) for c in coords])
        turned = [(cx + (x - cx) * cos - (y - cy) * sin, cy + (x - cx) * sin + (y - cy) * cos) for x, y in coords]
        if lengths:
            points = [QtCore.QPointF(x, y) for x, y in turned]
        else:
            points = [plot.axis_position(-y, x) for x, y in turned]
        return self.set_points(profile, points)

    def rotate_dialog(self, profile: Profile) -> bool:
        degrees, ok = QtWidgets.QInputDialog.getDouble(self._dialog_parent(), "Rotate profile",
                                                       "Angle (degrees, counter-clockwise):", 90.0, -360.0, 360.0, 2)
        return ok and self.rotate(profile, degrees)

    def flip(self, profile: Profile, horizontal: bool = True) -> bool:
        """Flip horizontally (left ↔ right) / vertically (top ↔ bottom) about the line's centre."""
        cx, cy = self._centre(profile.points)
        points = [QtCore.QPointF(2 * cx - p.x(), p.y()) if horizontal else QtCore.QPointF(p.x(), 2 * cy - p.y())
                  for p in profile.points]
        return self.set_points(profile, points)

    # -------------------------------------------------------------- the profiles
    def copy(self, profile: Profile) -> None:
        """Copy profile: its line (points and options), to paste on an image (Paste profile, Ctrl+Shift+V)."""
        rect, unit = profile.image.frame()
        self.copied = {"points": [QtCore.QPointF(p) for p in profile.points], "frame": (QtCore.QRectF(rect), unit),
                       "options": dataclasses.replace(profile.options), "show_selected": profile.show_selected,
                       "from": f"Profile {profile.number} from {profile.image.dataset.name}"}
        self.copied_changed.emit()
        self.status.emit(f"Copied the line of {self.copied['from']}: Paste profile (Ctrl+Shift+V) draws it on an image")

    def paste(self, image) -> Profile | None:
        """Paste profile: the copied line on ``image`` (the same place: as Multiple profile), with its profile."""
        if self.copied is None:
            self.status.emit("Copy a profile first (right click on its line ▸ Copy profile)")
            return None
        mapping = zoom_mapping(*self.copied["frame"], *image.frame())
        points = [mapping(QtCore.QRectF(p, p)).topLeft() for p in self.copied["points"]]
        profile = self.create(image, points, options=self.copied["options"], show_selected=self.copied["show_selected"])
        if profile is None:
            self.status.emit("Paste profile: the copied line misses this image")
        else:
            self.status.emit(f"Pasted the line of {self.copied['from']} as Profile {profile.number}")
        return profile

    def remove(self, profile: Profile) -> None:
        """Remove profile: its window closes and its line leaves the image."""
        try:
            profile.window.close()
        except RuntimeError:  # (already closed)
            self._window_closed(profile)

    # ------------------------------------------------------------------ options
    def set_options(self, profile: Profile, **changes) -> None:
        """New options (influence radius, looks for, radius) for the profile — and the profiles drawn with it."""
        for p in [x for x in profile.group if x in self.profiles] or [profile]:
            p.options = dataclasses.replace(p.options, **changes)
            self.refresh(p)

    def radius_dialog(self, profile: Profile) -> bool:
        radius, ok = QtWidgets.QInputDialog.getDouble(self._dialog_parent(), "Influence radius",
                                                      "Influence radius (pixels):", profile.options.radius, 0.5, 100.0, 1)
        if ok:
            self.set_options(profile, radius=radius)
        return ok

    def set_show_selected(self, profile: Profile, shown: bool) -> None:
        """Show selected points: the points the profile took (with an influence radius maximum / minimum: the
        pixels taken; otherwise the points along the line)."""
        for p in [x for x in profile.group if x in self.profiles] or [profile]:
            p.show_selected = bool(shown)
            self.draw(p)

    def set_show_measured(self, profile: Profile, shown: bool) -> None:
        """Show the measured points: where the spectra of a line spectroscopy were measured, on its line."""
        profile.show_measured = bool(shown)
        self.draw(profile)
        if shown:
            self.status.emit(f"Profile {profile.number}: the {len(profile.measured)} points where the spectra were "
                             "measured")

    def choose_colour(self, which: str) -> bool:
        """Change active / default profile color (a colour window); saved in Settings."""
        settings = representation.current()
        current = settings.active_profile_colour if which == "active" else settings.default_profile_colour
        colour = QtWidgets.QColorDialog.getColor(_colour(current), self._dialog_parent(),
                                                 f"{'Active' if which == 'active' else 'Default'} profile colour")
        if not colour.isValid():
            return False
        self.set_colours(**{which: (colour.red(), colour.green(), colour.blue())})
        return True

    def set_colours(self, active=None, default=None) -> None:
        """The active and default profile colours (Settings ▸ Profile); every line follows."""
        changes = {}
        if active is not None:
            changes["active_profile_colour"] = tuple(int(v) for v in active)
        if default is not None:
            changes["default_profile_colour"] = tuple(int(v) for v in default)
        settings = dataclasses.replace(representation.current(), **changes)
        representation.set_current(settings)
        if self.store is not None:
            settings.save(self.store)
        for profile in self.profiles:
            self.draw(profile)

    # ------------------------------------------------------------- measure, XYZ
    def _units(self, profile: Profile) -> tuple[str, str]:
        axes = profile.image.own_axes()
        if axes:
            return axes[0].unit, axes[1].unit
        unit = profile.image.frame()[1]
        return unit, unit

    def measure_text(self, profile: Profile, short: bool = False) -> str:
        """Measure distance: the length of the line (each segment), from its first to its last point ΔX, ΔY and the
        angle, and ΔZ of the profile between them."""
        dataset = profile.dataset()
        x_unit, y_unit = self._units(profile)
        points = profile.points
        length = format_quantity(abs(float(dataset.x.values[-1] - dataset.x.values[0])), dataset.x.unit, 4)
        text = f"Profile {profile.number}: length {length}"
        if len(points) > 2 and not short and dataset.x.name == "Distance":
            same = x_unit == y_unit
            segments = [math.hypot(b.x() - a.x(), b.y() - a.y()) for a, b in zip(points, points[1:])] if same else []
            if segments:
                text += f" ({len(segments)} segments: " + ", ".join(format_quantity(s, x_unit, 4) for s in segments) + ")"
        dx, dy = points[-1].x() - points[0].x(), points[-1].y() - points[0].y()
        if x_unit == y_unit:
            text += f",  angle {math.degrees(math.atan2(dy, dx)):.1f}°"
        if short:
            return text
        text += f";  ΔX = {format_quantity(dx, x_unit, 4)},  ΔY = {format_quantity(dy, y_unit, 4)}"
        values = dataset.channels[0].data
        finite = np.flatnonzero(np.isfinite(values))
        if len(finite) >= 2:
            text += f";  ΔZ = {format_quantity(float(values[finite[-1]] - values[finite[0]]), dataset.channels[0].unit, 4)}"
        return text

    def measure(self, profile: Profile) -> str:
        text = self.measure_text(profile)
        self.status.emit(text)
        if not self._menu_position.isNull():
            QtWidgets.QToolTip.showText(self._menu_position, text.replace(";  ", "\n"))
        return text

    def xyz_text(self, profile: Profile) -> str:
        """The points of the profile as columns X, Y (where they are on the image) and Z (the profile's values),
        tab-separated with a header line."""
        dataset = profile.dataset()
        xs, ys = profile.image.profile_positions(profile.points)
        values = dataset.channels[0].data
        axes = profile.image.own_axes()
        (x_name, y_name) = (axes[0].name, axes[1].name) if axes else ("X", "Y")
        x_unit, y_unit = self._units(profile)
        n = min(len(xs), len(values))
        return clipboard.columns_text([(x_name, x_unit, xs[:n]), (y_name, y_unit, ys[:n]),
                                       (dataset.channels[0].name, dataset.channels[0].unit, values[:n])])

    def copy_xyz(self, profile: Profile) -> str:
        text = self.xyz_text(profile)
        clipboard.copy_text(text)
        self.status.emit(f"Copied the {text.count(chr(10))} points of Profile {profile.number} (X, Y, Z) to the "
                         "clipboard")
        return text
