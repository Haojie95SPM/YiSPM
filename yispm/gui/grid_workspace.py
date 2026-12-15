# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""View ▸ Grid Workspace (user's wish): the workspace divided into a grid of panels, each window of it — data windows
and data browsers — fixed in one panel, so that several windows are seen and compared side by side without moving
them about or bringing them to the front one after the other.

* **On** puts the windows open in the panels of the grid — the grid of the last time, kept for the next start; the
  first time, one made for them as Window ▸ Tile Vertically would arrange them (2 side by side, 4 in 2 × 2, 5 in
  columns of 1, 2 and 2; :data:`AUTO_PANELS` at most) —, one window per panel while there are panels left, the others
  stacked.  From then on the windows stay in their panels: their edges no longer resize them, the grid follows the
  workspace's size, and a window dragged by its title bar goes to the panel it is dropped on (lit up meanwhile; the
  window shown there takes its former place when that would be left empty), else back to its own.  A window opened
  later goes to the first empty panel, else beside the data window used last, not over it — into the panel of the
  window used before it —, so that the window it was made from (or the file looked at last) stays in view.  Several
  windows in one panel are stacked, with a tab for each above them (:class:`PanelTabs` — click: to the front; ×:
  closed).  A window maximized fills the workspace until restored; one minimized leaves its panel to the
  others of it.
* **Off** sets the windows free, each back where it was before On (a window opened since stays where it is).
  Window ▸ Cascade and the tilings turn the grid off too.
* **Edit...** (:class:`GridEditDialog`, :class:`EditOverlay`): the grid drawn over the workspace — the panels with
  their numbers and the names of their windows on cards — and a small window of tools.  Drag a line between panels to
  resize them (the windows follow at once), a window's card onto another panel to move it there; click a panel to
  choose it (Ctrl: several; right click: the tools' menu), then split it (side by side, or top and bottom: one window
  of a stack goes to the new panel), merge the panels chosen, remove it (the panel beside it along a whole side takes
  its place and its windows; also the Delete key — on a Mac the key marked delete —: :func:`.portable.delete_keys`),
  make every size even; or the number of rows and columns (added at the end, or the last ones removed), or a
  ready-made layout (:data:`PRESETS`).  OK keeps the grid, Cancel puts back the grid and the windows as they were (the
  grid off again if it was off).
* **Show only the data plots** (user's wish; a tick in the menu — ticked with the grid off, it turns it on — and in
  Edit's window): each data window shows its data plot alone, filling its panel — an image window its image (or its
  3D view), a window of curves its graph, a grid, line, QPI or gate window its map (not its spectrum, cuts or 3D view:
  the window's own ``main_plot_widget``) —, its controls, side panels, processing bar, tabs and read-out out of sight,
  to compare the data themselves; kept for the next start.

How it works: the grid (:class:`GridLayout`, no Qt) is the widths of its columns and the heights of its rows
(fractions of the workspace) and its panels, rectangles of whole cells — a panel may span several rows and columns —
which together cover every cell once.  A window keeps the id of its panel in a property (:data:`PANEL`): Off then On
puts it back in it, and nothing is left behind when it closes.  :class:`GridWorkspace` places the windows in their
panels (:meth:`GridWorkspace.sync`, run after every change of the workspace — a window opened, closed, moved,
resized, activated, renamed, the workspace resized —; idempotent: a window already in place is not touched).  Their
edges are fixed by Qt's flag for it (``MSWindowsFixedSizeDialogHint``, which a window of the workspace reads as "not
resizable"), while their title bars still move them.  The grid is kept in the settings (:data:`LAYOUT_KEY`, and
whether it is on: :data:`ON_KEY`) and in the sessions saved while it is on (:data:`SESSION_KEY`: with each window's
panel).

A data plot alone is shown without changing anything inside the window (:meth:`GridWorkspace._plot_only`): its frame
stops laying the window out, which is made just large enough for its plot to have the size of the frame's inside —
the other parts keep the sizes they had, the window's own logic untouched (what it shows and hides, its splitters, its
saved settings) —, moved so that the plot lies there, and masked to it.
"""

from __future__ import annotations

import bisect
import dataclasses
import json
import math
from collections.abc import Callable, Iterable

from PySide6 import QtCore, QtGui, QtWidgets

from . import language, portable
from .icons import grid_layout_icon
from .spin_field import spin_field

ON_KEY = "view/grid_workspace"     # on when the program closed: on again at the next start
LAYOUT_KEY = "view/grid_layout"    # the grid (JSON: GridLayout.to_dict)
PLOTS_ONLY_KEY = "view/grid_plots_only"  # View ▸ Grid Workspace ▸ Show only the data plots (and Edit's tick box)
PLOT_ONLY = "_grid_plot_only"      # attribute of a data window showing its plot alone: (that plot, its tab before)
SESSION_KEY = "grid_workspace"     # a session saved while it is on: the grid and the panel of each window
PANEL = "yispm_grid_panel"         # property of a window: the id of its panel
BEFORE = "yispm_grid_before"       # property of a window: where it was before On (put back by Off)
FIXED = "yispm_grid_fixed"         # property of a window: taken in (watched, its edges fixed)
GAP = 1                            # px left free around each panel (2 between two panels)
MIN_PANEL = 80                     # px: the smallest panel a dragged line leaves
MAX_LINES = 12                     # rows or columns at most (the fields of Edit)
AUTO_PANELS = 12                   # On without a grid yet: at most this many panels (more windows: stacked)


def tile_counts(count: int) -> list[int]:
    """How many windows each strip of a tiling holds (Window ▸ Tile...; the first grid of View ▸ Grid Workspace):
    2 or 3 windows side by side (or one above the other), 4 in a 2 × 2 grid, 6 in 3 strips of 2, and with an uneven
    number the last strips take one window more (5 → 1, 2, 2)."""
    if count <= 0:
        return []
    strips = math.ceil(count / math.isqrt(count))
    base, extra = divmod(count, strips)
    return [base + (k >= strips - extra) for k in range(strips)]


def _fractions(values: Iterable[float]) -> list[float]:
    """``values`` (sizes, any scale) as fractions summing to 1 (equal if they are not positive)."""
    values = [max(float(v), 0.0) for v in values]
    total = sum(values)
    if not values:
        return [1.0]
    if total <= 0.0:
        return [1.0 / len(values)] * len(values)
    return [v / total for v in values]


# ------------------------------------------------------------------------------------------------------ the grid
@dataclasses.dataclass
class Panel:
    """A panel of the grid: the cells from row ``row`` and column ``column`` over ``rows`` rows and ``columns``
    columns; ``id`` names it while the grid changes (the windows in it keep it)."""
    id: int
    row: int
    column: int
    rows: int = 1
    columns: int = 1

    @property
    def bottom(self) -> int:
        """The first row below it."""
        return self.row + self.rows

    @property
    def right(self) -> int:
        """The first column right of it."""
        return self.column + self.columns

    def covers(self, row: int, column: int) -> bool:
        return self.row <= row < self.bottom and self.column <= column < self.right


class GridLayout:
    """The grid of the workspace (see the module): ``columns`` and ``rows``, their sizes as fractions of the
    workspace's width and height; ``panels``, rectangles of cells covering every cell once, kept in reading order
    (row by row, left to right — the order of their numbers)."""

    def __init__(self, columns: Iterable[float], rows: Iterable[float], panels: Iterable[Panel]):
        self.columns = _fractions(columns)
        self.rows = _fractions(rows)
        self.panels = [dataclasses.replace(panel) for panel in panels]
        self._order()

    def _order(self) -> None:
        self.panels.sort(key=lambda panel: (panel.row, panel.column))

    # ------------------------------------------------------------------ made
    @classmethod
    def regular(cls, rows: int, columns: int) -> GridLayout:
        """``rows`` × ``columns`` panels of one cell each, all the same size."""
        rows, columns = max(1, int(rows)), max(1, int(columns))
        panels = [Panel(r * columns + c + 1, r, c) for r in range(rows) for c in range(columns)]
        return cls([1.0] * columns, [1.0] * rows, panels)

    @classmethod
    def strips(cls, counts: list[int], vertical: bool = True, sizes: list[float] | None = None) -> GridLayout:
        """Strips side by side (``vertical``: columns; else rows one above the other), strip k divided evenly into
        ``counts[k]`` panels — the arrangement of Window ▸ Tile; ``sizes``: the strips' relative sizes (even)."""
        counts = [max(1, int(count)) for count in counts] or [1]
        across = math.lcm(*counts)  # (the lines of every strip's panels are lines of the grid)
        panels, number = [], 1
        for k, count in enumerate(counts):
            span = across // count
            for j in range(count):
                panels.append(Panel(number, j * span, k, span, 1) if vertical else Panel(number, k, j * span, 1, span))
                number += 1
        strip_sizes = sizes if sizes is not None and len(sizes) == len(counts) else [1.0] * len(counts)
        layout = (cls(strip_sizes, [1.0] * across, panels) if vertical
                  else cls([1.0] * across, strip_sizes, panels))
        layout.simplify()
        for number, panel in enumerate(layout.panels, start=1):  # (numbered in reading order, as a regular grid)
            panel.id = number
        return layout

    @classmethod
    def for_windows(cls, count: int) -> GridLayout:
        """The grid On makes when there is none yet: a panel for each of ``count`` windows (2 at least,
        :data:`AUTO_PANELS` at most), arranged as Window ▸ Tile Vertically would arrange them."""
        return cls.strips(tile_counts(min(max(int(count), 2), AUTO_PANELS)))

    def copy(self) -> GridLayout:
        return GridLayout(self.columns, self.rows, self.panels)

    # ------------------------------------------------------------------ kept (settings, sessions)
    def to_dict(self) -> dict:
        return {"columns": [round(f, 6) for f in self.columns], "rows": [round(f, 6) for f in self.rows],
                "panels": [[p.id, p.row, p.column, p.rows, p.columns] for p in self.panels]}

    @classmethod
    def from_dict(cls, data) -> GridLayout | None:
        """The grid of :meth:`to_dict`; None if ``data`` is not one (a grid of a broken or foreign file)."""
        try:
            columns = [float(v) for v in data["columns"]]
            rows = [float(v) for v in data["rows"]]
            panels = [Panel(*(int(v) for v in item)) for item in data["panels"]]
        except (KeyError, TypeError, ValueError):
            return None
        if not (0 < len(columns) <= 4 * MAX_LINES and 0 < len(rows) <= 4 * MAX_LINES) \
                or not all(math.isfinite(v) and v > 0 for v in columns + rows):
            return None
        layout = cls(columns, rows, panels)
        return layout if layout.is_valid() else None

    def is_valid(self) -> bool:
        """Whether the panels cover every cell once (and their ids are their own)."""
        ids = [p.id for p in self.panels]
        if not self.panels or len(set(ids)) != len(ids):
            return False
        seen = set()
        for p in self.panels:
            if p.row < 0 or p.column < 0 or p.rows < 1 or p.columns < 1 or p.bottom > len(self.rows) \
                    or p.right > len(self.columns):
                return False
            for cell in ((r, c) for r in range(p.row, p.bottom) for c in range(p.column, p.right)):
                if cell in seen:
                    return False
                seen.add(cell)
        return len(seen) == len(self.rows) * len(self.columns)

    # ------------------------------------------------------------------ finding
    def ids(self) -> list[int]:
        """The ids of the panels in reading order."""
        return [p.id for p in self.panels]

    def panel(self, panel_id: int | None) -> Panel | None:
        return next((p for p in self.panels if p.id == panel_id), None)

    def number(self, panel_id: int) -> int:
        """The panel's number, as Edit shows it (1, 2… in reading order; 0 if there is no such panel)."""
        return next((k for k, p in enumerate(self.panels, start=1) if p.id == panel_id), 0)

    def at_cell(self, row: int, column: int) -> Panel:
        return next(p for p in self.panels if p.covers(row, column))

    def _new_id(self) -> int:
        return max(self.ids(), default=0) + 1

    # ------------------------------------------------------------------ in pixels
    @staticmethod
    def edges(fractions: list[float], length: int) -> list[int]:
        """The lines of the grid along a length of ``length`` pixels: 0, …, ``length``."""
        result, total = [0], 0.0
        for fraction in fractions:
            total += fraction
            result.append(round(total * length))
        result[-1] = length
        return result

    def boxes(self, width: int, height: int) -> dict[int, tuple[int, int, int, int]]:
        """Each panel's rectangle (x, y, width, height) in a workspace of ``width`` × ``height`` pixels."""
        xs, ys = self.edges(self.columns, width), self.edges(self.rows, height)
        return {p.id: (xs[p.column], ys[p.row], xs[p.right] - xs[p.column], ys[p.bottom] - ys[p.row])
                for p in self.panels}

    def fraction_boxes(self) -> list[tuple[float, float, float, float]]:
        """Each panel's rectangle (x, y, width, height) as fractions of the workspace, in reading order (its
        picture: :func:`.icons.grid_layout_icon`)."""
        xs = [sum(self.columns[:k]) for k in range(len(self.columns) + 1)]
        ys = [sum(self.rows[:k]) for k in range(len(self.rows) + 1)]
        return [(xs[p.column], ys[p.row], xs[p.right] - xs[p.column], ys[p.bottom] - ys[p.row]) for p in self.panels]

    def panel_at(self, x: float, y: float, width: int, height: int) -> Panel | None:
        """The panel at the pixel (x, y) of a workspace of ``width`` × ``height`` pixels (None outside it)."""
        if not (0 <= x < width and 0 <= y < height):
            return None
        xs, ys = self.edges(self.columns, width), self.edges(self.rows, height)
        column = min(max(bisect.bisect_right(xs, x) - 1, 0), len(self.columns) - 1)
        row = min(max(bisect.bisect_right(ys, y) - 1, 0), len(self.rows) - 1)
        return self.at_cell(row, column)

    def dividers(self) -> list[tuple[bool, int, int, int]]:
        """The lines between panels as they are drawn: (vertical — between two columns —, the line — the index of the
        column or row after it —, the first and the last + 1 row — or column — along which it separates panels)."""
        cells = {(r, c): p for p in self.panels for r in range(p.row, p.bottom) for c in range(p.column, p.right)}
        found = []
        for vertical in (True, False):
            lines, along = (len(self.columns), len(self.rows)) if vertical else (len(self.rows), len(self.columns))
            for line in range(1, lines):
                start = None
                for k in range(along + 1):
                    boundary = k < along and (cells[(k, line)].column == line if vertical
                                              else cells[(line, k)].row == line)
                    if boundary and start is None:
                        start = k
                    elif not boundary and start is not None:
                        found.append((vertical, line, start, k))
                        start = None
        return found

    # ------------------------------------------------------------------ editing
    def move_line(self, vertical: bool, line: int, position: float, minimum: float = 0.0) -> None:
        """Move the line ``line`` of the grid — between columns (``vertical``) or rows line − 1 and line — to
        ``position`` (a fraction of the width or height): those two change size, each kept at least ``minimum`` (a
        fraction), the others keep theirs."""
        fractions = self.columns if vertical else self.rows
        if not 0 < line < len(fractions):
            return
        start = sum(fractions[:line - 1])
        end = start + fractions[line - 1] + fractions[line]
        minimum = min(max(minimum, 0.0), (end - start) / 2)
        position = min(max(float(position), start + minimum), end - minimum)
        fractions[line - 1], fractions[line] = position - start, end - position

    def even(self) -> None:
        """Every column the same width and every row the same height."""
        self.columns = [1.0 / len(self.columns)] * len(self.columns)
        self.rows = [1.0 / len(self.rows)] * len(self.rows)

    def _insert_line(self, vertical: bool, index: int) -> None:
        """Column (``vertical``) or row ``index`` divided into two halves: the panels crossing it then span both."""
        fractions = self.columns if vertical else self.rows
        half = fractions[index] / 2
        fractions[index:index + 1] = [half, half]
        for p in self.panels:
            start, span = (p.column, p.columns) if vertical else (p.row, p.rows)
            if start > index:
                start += 1
            elif start + span > index:
                span += 1
            if vertical:
                p.column, p.columns = start, span
            else:
                p.row, p.rows = start, span

    def split(self, panel_id: int, side_by_side: bool) -> int:
        """Split the panel ``panel_id`` in two — side by side (``side_by_side``), else top and bottom; returns the id
        of the new panel (the right or the lower part).  A panel spanning several columns (rows) is split on the line
        of the grid nearest its middle; one column (row) wide, a line is added through its middle, which the other
        panels it crosses then span."""
        panel = self.panel(panel_id)
        if panel is None:
            raise KeyError(panel_id)
        start, span = (panel.column, panel.columns) if side_by_side else (panel.row, panel.rows)
        if span < 2:
            self._insert_line(side_by_side, start)
            start, span = (panel.column, panel.columns) if side_by_side else (panel.row, panel.rows)
        fractions = self.columns if side_by_side else self.rows
        middle = sum(fractions[:start]) + sum(fractions[start:start + span]) / 2
        line = min(range(start + 1, start + span), key=lambda k: abs(sum(fractions[:k]) - middle))
        new = Panel(self._new_id(), panel.row, panel.column, panel.rows, panel.columns)
        if side_by_side:
            panel.columns = line - start
            new.column, new.columns = line, start + span - line
        else:
            panel.rows = line - start
            new.row, new.rows = line, start + span - line
        self.panels.append(new)
        self._order()
        return new.id

    def merge(self, ids: Iterable[int]) -> tuple[int, dict[int, int]]:
        """Merge the panels ``ids`` into one: the rectangle around them (grown until no panel lies partly in it), every
        panel in it becoming part of it.  Returns (the merged panel's id — the first of ``ids`` —, {id of each panel
        merged into it: that id})."""
        chosen = [p for p in (self.panel(i) for i in ids) if p is not None]
        if not chosen:
            raise KeyError("no panel to merge")
        top, left = min(p.row for p in chosen), min(p.column for p in chosen)
        bottom, right = max(p.bottom for p in chosen), max(p.right for p in chosen)
        grown = True
        while grown:
            grown = False
            for p in self.panels:
                overlaps = p.row < bottom and p.bottom > top and p.column < right and p.right > left
                inside = p.row >= top and p.bottom <= bottom and p.column >= left and p.right <= right
                if overlaps and not inside:
                    top, left = min(top, p.row), min(left, p.column)
                    bottom, right = max(bottom, p.bottom), max(right, p.right)
                    grown = True
        keep = chosen[0]
        mapping = {p.id: keep.id for p in self.panels if p is not keep and p.row >= top and p.bottom <= bottom
                   and p.column >= left and p.right <= right}
        self.panels = [p for p in self.panels if p.id not in mapping]
        keep.row, keep.column, keep.rows, keep.columns = top, left, bottom - top, right - left
        self.simplify()
        return keep.id, mapping

    def removal_target(self, panel_id: int) -> int | None:
        """The panel that takes the place of panel ``panel_id`` when it is removed: the one beside it along a whole
        side — on its left, above it, on its right or below it, the first found —; None if there is none (or it is
        the only panel)."""
        p = self.panel(panel_id)
        if p is None or len(self.panels) < 2:
            return None
        tests = (lambda q: q.right == p.column and q.row == p.row and q.rows == p.rows,
                 lambda q: q.bottom == p.row and q.column == p.column and q.columns == p.columns,
                 lambda q: q.column == p.right and q.row == p.row and q.rows == p.rows,
                 lambda q: q.row == p.bottom and q.column == p.column and q.columns == p.columns)
        for test in tests:
            found = next((q for q in self.panels if q is not p and test(q)), None)
            if found is not None:
                return found.id
        return None

    def remove(self, panel_id: int) -> int | None:
        """Remove the panel ``panel_id``: the panel beside it along a whole side (:meth:`removal_target`) grows over
        its place.  Returns that panel's id, None if it can not be removed."""
        target_id = self.removal_target(panel_id)
        if target_id is None:
            return None
        p, q = self.panel(panel_id), self.panel(target_id)
        top, left = min(p.row, q.row), min(p.column, q.column)
        bottom, right = max(p.bottom, q.bottom), max(p.right, q.right)
        q.row, q.column, q.rows, q.columns = top, left, bottom - top, right - left
        self.panels.remove(p)
        self.simplify()
        return target_id

    def set_counts(self, rows: int | None = None, columns: int | None = None) -> dict[int, int]:
        """``rows`` rows and ``columns`` columns (None: as they are): rows (columns) added at the bottom (on the
        right), a new panel in each new cell, the size of the others; or the last ones removed — a panel inside them
        removed, its windows to go to the panel beside it (returned: {id removed: id of that panel}), a panel
        reaching into them made smaller.  The other panels are kept."""
        moved: dict[int, int] = {}
        for vertical, wanted in ((True, columns), (False, rows)):
            if wanted is None:
                continue
            wanted = max(1, min(int(wanted), MAX_LINES))
            while len(self.columns if vertical else self.rows) < wanted:
                fractions = self.columns if vertical else self.rows
                index = len(fractions)
                fractions.append(1.0 / index)  # (a new column or row: the mean size, the others shrinking)
                normal = _fractions(fractions)
                fractions[:] = normal
                across = len(self.rows) if vertical else len(self.columns)
                for k in range(across):
                    self.panels.append(Panel(self._new_id(), k, index) if vertical else Panel(self._new_id(), index, k))
            while len(self.columns if vertical else self.rows) > wanted:
                fractions = self.columns if vertical else self.rows
                last = len(fractions) - 1
                for p in list(self.panels):
                    start, end = (p.column, p.right) if vertical else (p.row, p.bottom)
                    if start == last:  # (inside the last column or row: its windows to the panel before it)
                        beside = self.at_cell(p.row, last - 1) if vertical else self.at_cell(last - 1, p.column)
                        moved[p.id] = beside.id
                        self.panels.remove(p)
                    elif end > last:
                        if vertical:
                            p.columns -= 1
                        else:
                            p.rows -= 1
                del fractions[last]
                fractions[:] = _fractions(fractions)
        self._order()
        self.simplify()

        def final(panel_id: int) -> int:
            while panel_id in moved:
                panel_id = moved[panel_id]
            return panel_id
        return {old: final(old) for old in moved}

    def simplify(self) -> None:
        """Remove the lines of the grid that no longer separate two panels (no panel starts at them), joining the
        columns (rows) on either side."""
        for vertical in (True, False):
            line = len(self.columns if vertical else self.rows) - 1
            while line >= 1:
                fractions = self.columns if vertical else self.rows
                if line not in {p.column if vertical else p.row for p in self.panels}:
                    fractions[line - 1] += fractions[line]
                    del fractions[line]
                    for p in self.panels:
                        if vertical:
                            if p.column > line:
                                p.column -= 1
                            elif p.right > line:
                                p.columns -= 1
                        elif p.row > line:
                            p.row -= 1
                        elif p.bottom > line:
                            p.rows -= 1
                line -= 1
        self._order()


# Edit ▸ the ready-made layouts: (what it is — the tooltip of its button —, the grid)
PRESETS: tuple[tuple[str, Callable[[], GridLayout]], ...] = (
    ("Two side by side (1 × 2)", lambda: GridLayout.regular(1, 2)),
    ("Two one above the other (2 × 1)", lambda: GridLayout.regular(2, 1)),
    ("Three side by side (1 × 3)", lambda: GridLayout.regular(1, 3)),
    ("Four (2 × 2)", lambda: GridLayout.regular(2, 2)),
    ("Six (2 × 3)", lambda: GridLayout.regular(2, 3)),
    ("Nine (3 × 3)", lambda: GridLayout.regular(3, 3)),
    ("One large on the left, two on the right", lambda: GridLayout.strips([1, 2], sizes=[3, 2])),
    ("Two on the left, one large on the right", lambda: GridLayout.strips([2, 1], sizes=[2, 3])),
    ("One wide on top, two below", lambda: GridLayout.strips([1, 2], vertical=False)),
    ("One large on the left, three on the right", lambda: GridLayout.strips([1, 3], sizes=[3, 2])),
)


# ------------------------------------------------------------------------------------------------ on the workspace
class PanelTabs(QtWidgets.QTabBar):
    """The tabs above the windows stacked in one panel — their titles: a click brings the window to the front, its ×
    closes it."""

    def __init__(self, mdi: QtWidgets.QMdiArea):
        super().__init__(mdi.viewport())
        self.mdi = mdi
        self.windows: list[QtWidgets.QMdiSubWindow] = []
        self.setProperty(language.KEEP, True)  # (the titles of windows: data, never translated)
        self.setDocumentMode(True)
        self.setExpanding(False)
        self.setTabsClosable(True)
        self.setUsesScrollButtons(True)
        self.setElideMode(QtCore.Qt.TextElideMode.ElideRight)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.tabBarClicked.connect(self._clicked)
        self.tabCloseRequested.connect(self._close)

    def set_windows(self, windows: list[QtWidgets.QMdiSubWindow], current: QtWidgets.QMdiSubWindow) -> None:
        """A tab for each of ``windows`` (in their order), ``current``'s chosen."""
        titles = [window.windowTitle() for window in windows]
        if ([id(w) for w in windows] != [id(w) for w in self.windows]
                or titles != [self.tabText(k) for k in range(self.count())]):
            self.blockSignals(True)
            while self.count():
                self.removeTab(0)
            for title in titles:
                self.setTabToolTip(self.addTab(title), title)
            self.blockSignals(False)
            self.windows = list(windows)
        index = next((k for k, window in enumerate(self.windows) if window is current), 0)
        if self.currentIndex() != index:
            self.blockSignals(True)
            self.setCurrentIndex(index)
            self.blockSignals(False)

    def _clicked(self, index: int) -> None:
        if 0 <= index < len(self.windows):
            self.mdi.setActiveSubWindow(self.windows[index])

    def _close(self, index: int) -> None:
        if 0 <= index < len(self.windows):
            self.windows[index].close()


class DropHighlight(QtWidgets.QWidget):
    """The panel a window dragged by its title bar would go to, lit up while the mouse is over it."""

    def __init__(self, parent: QtWidgets.QWidget):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colour = self.palette().color(QtGui.QPalette.ColorRole.Highlight)
        fill = QtGui.QColor(colour)
        fill.setAlpha(60)
        painter.setPen(QtGui.QPen(colour, 3))
        painter.setBrush(fill)
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), 6, 6)
        painter.end()


class GridWorkspace(QtCore.QObject):
    """View ▸ Grid Workspace on the workspace ``mdi`` (a :class:`QtWidgets.QMdiArea`) of the main window (see the
    module); ``settings``: where the grid and whether it is on are kept."""

    changed = QtCore.Signal()      # turned on or off
    message = QtCore.Signal(str)   # a message for the status bar

    def __init__(self, mdi: QtWidgets.QMdiArea, settings: QtCore.QSettings | None = None, parent=None):
        super().__init__(parent)
        self.mdi = mdi
        self.settings = settings
        self.grid: GridLayout | None = self._saved_grid()
        self.active = False
        # Show only the data plots (user's wish; the menu, Edit): each data window its plot alone, while the grid is on
        self.plots_only = settings is not None and settings.value(PLOTS_ONLY_KEY, False, type=bool)
        self.editor: GridEditDialog | None = None
        self._tabs: dict[int, PanelTabs] = {}
        self._targets: set[int] = set()  # (the plots shown alone — id(plot) —: watched, their window fitted again)
        self._highlight: DropHighlight | None = None
        # (a window's title bar pressed — a drag may follow —, and where the window was then)
        self._press: tuple[QtWidgets.QMdiSubWindow, QtCore.QRect] | None = None
        self._policies: tuple | None = None  # (the scroll bars' policies before On)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.sync)
        self._viewport = mdi.viewport()
        self._viewport.installEventFilter(self)
        mdi.subWindowActivated.connect(self._activated)

    # ------------------------------------------------------------------ settings
    def _saved_grid(self) -> GridLayout | None:
        if self.settings is None:
            return None
        text = self.settings.value(LAYOUT_KEY, "", type=str)
        try:
            return GridLayout.from_dict(json.loads(text)) if text else None
        except (ValueError, TypeError):
            return None

    def saved_on(self) -> bool:
        """Whether the grid was on when the program closed (on again at its start)."""
        return self.settings is not None and self.settings.value(ON_KEY, False, type=bool)

    def save(self) -> None:
        if self.settings is None:
            return
        if self.grid is not None:
            self.settings.setValue(LAYOUT_KEY, json.dumps(self.grid.to_dict()))
        self.settings.setValue(ON_KEY, self.active)
        self.settings.setValue(PLOTS_ONLY_KEY, self.plots_only)

    # ------------------------------------------------------------------ the windows
    def windows(self) -> list[QtWidgets.QMdiSubWindow]:
        """The windows of the workspace (data windows, data browsers) in the order they were opened (a window being
        closed — hidden — left out)."""
        return [w for w in self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder) if not w.isHidden()]

    @staticmethod
    def panel_of(window: QtWidgets.QMdiSubWindow) -> int | None:
        value = window.property(PANEL)
        return value if isinstance(value, int) else None

    def windows_in(self, panel_id: int) -> list[QtWidgets.QMdiSubWindow]:
        """The windows of a panel, in the order they were opened (the order of its tabs)."""
        return [w for w in self.windows() if self.panel_of(w) == panel_id]

    def _rank(self) -> dict[int, int]:
        """How recently each window was used: id(window) -> rank (higher: later)."""
        history = self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.ActivationHistoryOrder)
        return {id(window): k for k, window in enumerate(history)}

    def current(self, panel_id: int) -> QtWidgets.QMdiSubWindow | None:
        """The window a panel shows: of its windows not minimized, the one used last."""
        rank = self._rank()
        shown = [w for w in self.windows_in(panel_id) if not w.isMinimized()]
        return max(shown, key=lambda w: rank.get(id(w), -1)) if shown else None

    def panel_rects(self) -> dict[int, QtCore.QRect]:
        """Each panel's rectangle in the workspace (the viewport's pixels), the gap around it left out."""
        area = self.mdi.viewport().rect()
        return {panel_id: QtCore.QRect(x, y, w, h).adjusted(GAP, GAP, -GAP, -GAP)
                for panel_id, (x, y, w, h) in self.grid.boxes(area.width(), area.height()).items()}

    def panel_under(self, global_point: QtCore.QPoint) -> int | None:
        """The id of the panel under a point of the screen (None if none)."""
        viewport = self.mdi.viewport()
        point = viewport.mapFromGlobal(global_point)
        panel = self.grid.panel_at(point.x(), point.y(), viewport.width(), viewport.height())
        return panel.id if panel is not None else None

    # ------------------------------------------------------------------ on, off
    def turn_on(self, grid: GridLayout | None = None) -> None:
        """View ▸ Grid Workspace ▸ On: the windows in the panels of ``grid`` (else the grid of the last time, else one
        made for them), fixed there (see the module)."""
        windows = self.windows()
        if grid is not None:
            self.grid = grid.copy()
        elif self.grid is None:
            self.grid = GridLayout.for_windows(len(windows))
        if not self.active:
            self.active = True
            self._policies = (self.mdi.horizontalScrollBarPolicy(), self.mdi.verticalScrollBarPolicy())
            off = QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff  # (the windows always fit in the workspace)
            self.mdi.setHorizontalScrollBarPolicy(off)
            self.mdi.setVerticalScrollBarPolicy(off)
            maximized = [w for w in windows if w.isMaximized()]
            for window in maximized:
                window.showNormal()
            if maximized:  # (its buttons leave the menu bar: let the workspace take its new size first)
                for _ in range(3):
                    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
            for window in windows:
                window.setProperty(BEFORE, None if window.isMinimized() else window.geometry())
        self._assign(windows, spread=True)
        self.sync()
        self.save()
        self.changed.emit()
        self.message.emit(f"Grid workspace: {len(self.grid.panels)} panels, each window fixed in its panel — "
                          "View ▸ Grid Workspace ▸ Edit changes the grid")

    def turn_off(self, restore: bool = True) -> None:
        """View ▸ Grid Workspace ▸ Off: the windows free again, back where they were before On (``restore``; else
        left where they are — Window ▸ Cascade, Tile)."""
        if not self.active:
            return
        if self.editor is not None:
            self.editor.accept()
        self.active = False
        self._timer.stop()
        self._press = None
        self._show_highlight(None)
        for tabs in self._tabs.values():
            tabs.hide()
            tabs.deleteLater()
        self._tabs = {}
        for window in self.mdi.subWindowList():
            self._plot_only(window)  # (the windows whole again)
        self._targets = set()
        for window in self.mdi.subWindowList():
            if window.property(FIXED):
                self._release(window)
            before = window.property(BEFORE)
            if restore and isinstance(before, QtCore.QRect) and before.isValid() and not window.isHidden() \
                    and not (window.isMinimized() or window.isMaximized()):
                window.setGeometry(before)
            window.setProperty(BEFORE, None)
        if self._policies is not None:
            self.mdi.setHorizontalScrollBarPolicy(self._policies[0])
            self.mdi.setVerticalScrollBarPolicy(self._policies[1])
            self._policies = None
        self.save()
        self.changed.emit()
        self.message.emit("Grid workspace off: the windows are free again")

    def _adopt(self, window: QtWidgets.QMdiSubWindow) -> None:
        """A window taken in: watched, its edges fixed (its title bar still moves it)."""
        if window.property(FIXED):
            return
        window.setProperty(FIXED, True)
        window.installEventFilter(self)
        window.setWindowFlag(QtCore.Qt.WindowType.MSWindowsFixedSizeDialogHint, True)
        QtWidgets.QApplication.sendEvent(window, QtCore.QEvent(QtCore.QEvent.Type.LayoutRequest))  # (Qt reads it)

    def _release(self, window: QtWidgets.QMdiSubWindow) -> None:
        window.removeEventFilter(self)
        window.setWindowFlag(QtCore.Qt.WindowType.MSWindowsFixedSizeDialogHint, False)
        QtWidgets.QApplication.sendEvent(window, QtCore.QEvent(QtCore.QEvent.Type.LayoutRequest))
        window.setProperty(FIXED, None)

    # ------------------------------------------------------------------ the windows in their panels
    def schedule(self) -> None:
        """:meth:`sync` once the events being handled are done (many changes: one sync)."""
        if self.active:
            self._timer.start()

    def sync(self) -> None:
        """Every window in its panel: the windows new to the workspace taken in and given a panel, the windows of
        each panel placed (the one it shows in front), the tabs of the panels holding several."""
        self._timer.stop()
        if not self.active or self.grid is None:
            return
        windows = self.windows()
        for window in windows:
            self._adopt(window)
        self._assign(windows)
        self._place(windows)

    def _assign(self, windows: list[QtWidgets.QMdiSubWindow], spread: bool = False) -> None:
        """A panel for each window without one (of this grid): the first empty panel, in reading order; when none is
        left, the next panel in turn (``spread``: On, a layout chosen), else beside the window used last
        (:meth:`_target_panel`)."""
        ids = self.grid.ids()
        known = set(ids)
        unplaced = [w for w in windows if self.panel_of(w) not in known]
        if not unplaced:
            return
        occupied = {self.panel_of(w) for w in windows} & known
        empty = [panel_id for panel_id in ids if panel_id not in occupied]
        extra = 0
        for window in unplaced:
            if empty:
                panel_id = empty.pop(0)
            elif spread:
                panel_id = ids[extra % len(ids)]
                extra += 1
            else:
                panel_id = self._target_panel(window)
            window.setProperty(PANEL, panel_id)

    def _target_panel(self, window: QtWidgets.QMdiSubWindow) -> int:
        """Where a new window goes when no panel is empty: beside the data window used last, not over it — into the
        panel of the data window used before it in another panel (the window a profile, a zoom or a transform was made
        from stays in view; a file opened is seen beside the one looked at last); when the data windows are all in one
        panel, into that panel; a data browser's panel only when there is no other."""
        from .image_browser import ImageBrowser

        known = set(self.grid.ids())
        history = [w for w in reversed(self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.ActivationHistoryOrder))
                   if w is not window and not w.isHidden() and self.panel_of(w) in known]
        data = [w for w in history if not isinstance(w.widget(), ImageBrowser)]
        if data:
            last = self.panel_of(data[0])
            return next((self.panel_of(w) for w in data[1:] if self.panel_of(w) != last), last)
        return self.panel_of(history[0]) if history else self.grid.ids()[0]

    def _place(self, windows: list[QtWidgets.QMdiSubWindow]) -> None:
        rects = self.panel_rects()
        rank = self._rank()
        dragged = self._press[0] if self._press is not None else None
        maximized = any(w.isMaximized() for w in windows)
        kept: dict[int, PanelTabs] = {}
        for panel in self.grid.panels:
            shown = [w for w in windows if self.panel_of(w) == panel.id and not w.isMinimized()]
            if not shown:
                continue
            current = max(shown, key=lambda w: rank.get(id(w), -1))
            box = QtCore.QRect(rects[panel.id])
            if len(shown) > 1:  # (stacked: a tab for each, above them)
                tabs = self._tabs.pop(panel.id, None)
                if tabs is None:
                    tabs = PanelTabs(self.mdi)
                tabs.set_windows(shown, current)
                height = tabs.sizeHint().height()
                tabs.setGeometry(box.left(), box.top(), box.width(), height)
                tabs.show()
                tabs.lower()  # (under every window: a window maximized covers it)
                kept[panel.id] = tabs
                box.setTop(box.top() + height)
            for window in shown:
                if window is not dragged and not window.isMaximized() and window.geometry() != box:
                    window.setGeometry(box)
            if len(shown) > 1 and not maximized:
                self._raise_in_panel(current, shown)
        for tabs in self._tabs.values():
            tabs.hide()
            tabs.deleteLater()
        self._tabs = kept
        for window in windows:  # (Show only the data plots: each data plot fitted to its window's inside)
            self._plot_only(window)
        self._targets = {id(state[0]) for state in (getattr(w.widget(), PLOT_ONLY, None) for w in windows) if state}
        if self.editor is not None:
            self.editor.overlay_follow()

    def _raise_in_panel(self, current: QtWidgets.QMdiSubWindow, shown: list[QtWidgets.QMdiSubWindow]) -> None:
        """``current`` in front of the other windows of its panel (``shown``)."""
        order = {id(w): k for k, w in enumerate(self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.StackingOrder))}
        if max(shown, key=lambda w: order.get(id(w), -1)) is not current:
            current.raise_()

    def tabs(self, panel_id: int) -> PanelTabs | None:
        """The tabs of a panel (None: a panel showing one window or none)."""
        return self._tabs.get(panel_id)

    def move_window(self, window: QtWidgets.QMdiSubWindow, target: int) -> None:
        """``window`` to the panel ``target``, shown there; the window it showed takes ``window``'s former panel when
        that would be left empty (two windows swapped)."""
        source = self.panel_of(window)
        if target == source or self.grid.panel(target) is None:
            return
        others = [w for w in self.windows() if w is not window and self.panel_of(w) == source]
        shown_there = self.current(target)
        window.setProperty(PANEL, target)
        if not others and shown_there is not None and self.grid.panel(source) is not None:
            shown_there.setProperty(PANEL, source)
        self.mdi.setActiveSubWindow(window)
        self.sync()

    # ------------------------------------------------------------------ Show only the data plots
    def set_plots_only(self, on: bool) -> None:
        """View ▸ Grid Workspace ▸ Show only the data plots (also a tick box of Edit): each data window its data plot
        alone (``on``), or whole again."""
        self.plots_only = bool(on)
        self.sync()
        self.save()
        self.changed.emit()  # (the menu's tick, Edit's tick box follow)

    @staticmethod
    def plot_shown_alone(window: QtWidgets.QMdiSubWindow) -> QtWidgets.QWidget | None:
        """The plot ``window`` shows alone (None: the window shown whole)."""
        state = getattr(window.widget(), PLOT_ONLY, None)
        return state[0] if state else None

    def _plot_only(self, window: QtWidgets.QMdiSubWindow) -> None:
        """One window as Show only the data plots asks: a data window's plot alone, filling the window's inside, while
        the grid is on and the option ticked (a data browser, which has none, as it is); else the window whole."""
        widget = window.widget()
        state = getattr(widget, PLOT_ONLY, None)
        main_plot = getattr(widget, "main_plot_widget", None)
        target = main_plot() if self.active and self.plots_only and callable(main_plot) else None
        if state is not None and state[0] is not target:  # (none now, or another plot: e.g. the expanded mode)
            self._plot_whole(window, widget, state)
            state = None
        if target is None:
            return
        if state is None:
            tabs = getattr(widget, "tabs", None)
            setattr(widget, PLOT_ONLY, (target, tabs.currentIndex() if tabs is not None else -1))
            if tabs is not None and getattr(widget, "view", None) is not None:
                tabs.setCurrentWidget(widget.view)  # (the plot's tab)
            target.installEventFilter(self)
            self._targets.add(id(target))
            if window.layout() is not None:
                window.layout().setEnabled(False)  # (the window placed here: fit_plot)
            focus = QtWidgets.QApplication.focusWidget()
            if focus is not None and widget.isAncestorOf(focus) and focus is not target \
                    and not target.isAncestorOf(focus):
                target.setFocus()  # (no key reaching a control out of sight)
        if not window.isMinimized():
            self.fit_plot(window, widget, target)

    @staticmethod
    def fit_plot(window: QtWidgets.QMdiSubWindow, widget: QtWidgets.QWidget, target: QtWidgets.QWidget) -> None:
        """``widget`` (the data window in ``window``) made just as large as needed for its plot ``target`` to have the
        size of ``window``'s inside, moved so that the plot lies exactly there, and masked to it.  The plot's size
        follows the window's through its layouts (the parts around it, a splitter's other panes, take their share):
        a few rounds of corrections, each from how much the plot changed with the window last."""
        inside = window.contentsRect()
        if inside.width() < 2 or inside.height() < 2:
            return
        previous = None
        for _ in range(6):
            rect = QtCore.QRect(target.mapTo(widget, QtCore.QPoint(0, 0)), target.size())
            short_w, short_h = inside.width() - rect.width(), inside.height() - rect.height()
            if short_w == 0 and short_h == 0:
                break
            slopes = [1.0, 1.0]  # (how much the plot grows with the window: 1 when the parts around it keep theirs)
            if previous is not None:
                width0, height0, plot_w0, plot_h0 = previous
                if widget.width() != width0:
                    slopes[0] = (rect.width() - plot_w0) / (widget.width() - width0)
                if widget.height() != height0:
                    slopes[1] = (rect.height() - plot_h0) / (widget.height() - height0)
                slopes = [min(max(s, 0.05), 1.0) if s > 0 else 1.0 for s in slopes]
            previous = (widget.width(), widget.height(), rect.width(), rect.height())
            widget.resize(max(1, widget.width() + round(short_w / slopes[0])),
                          max(1, widget.height() + round(short_h / slopes[1])))
        rect = QtCore.QRect(target.mapTo(widget, QtCore.QPoint(0, 0)), target.size())
        place = QtCore.QPoint(inside.x() - rect.x(), inside.y() - rect.y())
        if widget.pos() != place:
            widget.move(place)
        region = QtGui.QRegion(rect)
        # (Qt's mask, called through QWidget: an image window's own "mask" is its Process ▸ Mask)
        if QtWidgets.QWidget.mask(widget) != region:
            QtWidgets.QWidget.setMask(widget, region)

    def _plot_whole(self, window: QtWidgets.QMdiSubWindow, widget: QtWidgets.QWidget, state: tuple) -> None:
        """A window shown whole again: laid out by its frame, unmasked, on the tab it showed."""
        target, tab = state
        setattr(widget, PLOT_ONLY, None)
        self._targets.discard(id(target))
        try:
            target.removeEventFilter(self)
        except RuntimeError:  # (deleted)
            pass
        QtWidgets.QWidget.clearMask(widget)  # (through QWidget: see fit_plot)
        layout = window.layout()
        if layout is not None:
            layout.setEnabled(True)
            layout.invalidate()
            layout.activate()
        tabs = getattr(widget, "tabs", None)
        if tabs is not None and 0 <= tab < tabs.count():
            tabs.setCurrentIndex(tab)

    # ------------------------------------------------------------------ events
    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        if not self.active:
            return False
        try:
            self._event(watched, event)
        except RuntimeError:  # (the workspace being deleted with the main window)
            pass
        return False  # (the events only watched)

    def _event(self, watched, event) -> None:
        kind = event.type()
        types = QtCore.QEvent.Type
        if watched is self._viewport:
            if kind in (types.ChildAdded, types.ChildRemoved, types.Resize):
                self.schedule()
            return
        if id(watched) in self._targets:  # (a plot shown alone, moved or resized by its window: fitted again)
            if kind in (types.Resize, types.Move):
                self.schedule()
            return
        if not isinstance(watched, QtWidgets.QMdiSubWindow):
            return
        pressed = self._press is not None and self._press[0] is watched
        if kind == types.MouseButtonPress:
            if event.button() == QtCore.Qt.MouseButton.LeftButton and self._on_frame(watched, event.position()):
                self._press = (watched, watched.geometry())
        elif kind == types.MouseMove and pressed:
            moved = watched.pos() != self._press[1].topLeft()
            target = self.panel_under(event.globalPosition().toPoint()) if moved else None
            self._show_highlight(target if target != self.panel_of(watched) else None)
        elif kind == types.MouseButtonRelease and pressed:
            self._dropped(watched, event.globalPosition().toPoint())
        elif kind in (types.Move, types.Resize, types.Show, types.Hide, types.WindowStateChange,
                      types.WindowTitleChange) and not pressed:
            self.schedule()

    @staticmethod
    def _on_frame(window: QtWidgets.QMdiSubWindow, point: QtCore.QPointF) -> bool:
        """Whether ``point`` (the window's coordinates) is on its title bar or frame, not on its contents."""
        widget = window.widget()
        return widget is None or not widget.geometry().contains(point.toPoint())

    def _dropped(self, window: QtWidgets.QMdiSubWindow, global_point: QtCore.QPoint) -> None:
        """A window's title bar let go: dragged onto another panel, it goes there; else back to its own."""
        before = self._press[1]
        self._press = None
        self._show_highlight(None)
        if window.pos() != before.topLeft() and not window.isMaximized():
            target = self.panel_under(global_point)
            if target is not None and target != self.panel_of(window):
                self.move_window(window, target)
        self.schedule()

    def _show_highlight(self, panel_id: int | None) -> None:
        if panel_id is None or self.grid is None or self.grid.panel(panel_id) is None:
            if self._highlight is not None:
                self._highlight.hide()
            return
        if self._highlight is None:
            self._highlight = DropHighlight(self.mdi.viewport())
        self._highlight.setGeometry(self.panel_rects()[panel_id])
        self._highlight.show()
        self._highlight.raise_()

    def _activated(self, _window) -> None:
        self.schedule()  # (the panel of the window activated shows it; its tab chosen)

    # ------------------------------------------------------------------ editing (GridEditDialog)
    def edit(self, parent: QtWidgets.QWidget | None = None) -> GridEditDialog:
        """View ▸ Grid Workspace ▸ Edit...: the grid edited on the workspace (turned on first if it was off); one
        editing at a time."""
        if self.editor is not None:
            self.editor.raise_()
            self.editor.activateWindow()
            return self.editor
        was_on = self.active
        if not was_on:
            self.turn_on()
        dialog = GridEditDialog(self, was_on, parent)
        self.editor = dialog
        dialog.destroyed.connect(self._editor_gone)
        dialog.show()
        dialog.place()
        return dialog

    def _editor_gone(self, *_args) -> None:
        self.editor = None

    def snapshot(self, on: bool = True) -> dict:
        """The grid and each window's panel (Cancel of Edit puts them back: :meth:`restore`); ``on``: whether the grid
        was on."""
        return {"on": on, "grid": self.grid.copy() if self.grid is not None else None, "plots_only": self.plots_only,
                "panels": [(window, self.panel_of(window)) for window in self.mdi.subWindowList()]}

    def restore(self, snapshot: dict) -> None:
        if snapshot["grid"] is not None:
            self.grid = snapshot["grid"].copy()
        self.plots_only = bool(snapshot.get("plots_only", self.plots_only))
        for window, panel_id in snapshot["panels"]:
            try:
                window.setProperty(PANEL, panel_id)
            except RuntimeError:  # (closed meanwhile)
                pass
        if snapshot["on"]:
            self.sync()
            self.save()
            self.changed.emit()  # (Show only the data plots put back: the menu's tick follows)
        else:
            self.turn_off()

    def _changed_panels(self, moved: dict[int, int]) -> None:
        """The windows of panels gone to the panels that took their places, then every window placed."""
        if moved:
            for window in self.windows():
                if self.panel_of(window) in moved:
                    window.setProperty(PANEL, moved[self.panel_of(window)])
        self.sync()
        self.save()

    def apply_layout(self, grid: GridLayout) -> None:
        """Another grid (a ready-made layout): the windows spread over its panels in the order of their panels in the
        grid before (the window each showed first), one per panel while there are panels left."""
        order = {panel_id: k for k, panel_id in enumerate(self.grid.ids())} if self.grid is not None else {}
        rank = self._rank()
        windows = sorted(self.windows(), key=lambda w: (order.get(self.panel_of(w), len(order)),
                                                        -rank.get(id(w), -1)))
        for window in windows:
            window.setProperty(PANEL, None)
        self.grid = grid.copy()
        self._assign(windows, spread=True)
        self.sync()
        self.save()

    def split(self, panel_id: int, side_by_side: bool) -> int:
        """Split a panel (:meth:`GridLayout.split`); a panel holding several windows gives the new one the window used
        last after the one it shows."""
        new = self.grid.split(panel_id, side_by_side)
        rank = self._rank()
        stacked = sorted((w for w in self.windows_in(panel_id) if not w.isMinimized()),
                         key=lambda w: -rank.get(id(w), -1))
        if len(stacked) > 1:
            stacked[1].setProperty(PANEL, new)
        self._changed_panels({})
        return new

    def merge(self, ids: list[int]) -> int:
        merged, moved = self.grid.merge(ids)
        self._changed_panels(moved)
        return merged

    def remove(self, panel_id: int) -> int | None:
        target = self.grid.remove(panel_id)
        if target is None:
            self.message.emit("This panel has no panel beside it along a whole side to take its place: choose it "
                              "with its neighbours and merge them instead")
            return None
        self._changed_panels({panel_id: target})
        return target

    def set_counts(self, rows: int | None = None, columns: int | None = None) -> None:
        self._changed_panels(self.grid.set_counts(rows, columns))

    def even(self) -> None:
        self.grid.even()
        self.sync()
        self.save()

    def move_line(self, vertical: bool, line: int, position: float, minimum: float = 0.0) -> None:
        self.grid.move_line(vertical, line, position, minimum)
        self.sync()

    # ------------------------------------------------------------------ sessions
    def session_state(self, windows: list[QtWidgets.QMdiSubWindow]) -> dict | None:
        """What a session saved now keeps (:data:`SESSION_KEY`): the grid and the panel of each of ``windows`` (the
        windows saved, in their order); None while the grid is off."""
        if not self.active or self.grid is None:
            return None
        return {"grid": self.grid.to_dict(), "panels": [self.panel_of(window) for window in windows],
                "plots_only": self.plots_only}

    def restore_session(self, state, placed: list[tuple[QtWidgets.QMdiSubWindow, object]]) -> bool:
        """The grid of a session saved while it was on (``state``: :meth:`session_state`), each window of ``placed``
        — (window, its panel in the session) — back in its panel, the grid on.  False if ``state`` holds no grid."""
        grid = GridLayout.from_dict(state.get("grid")) if isinstance(state, dict) else None
        if grid is None:
            return False
        known = set(grid.ids())
        for window, panel_id in placed:
            window.setProperty(PANEL, panel_id if isinstance(panel_id, int) and panel_id in known else None)
        if isinstance(state.get("plots_only"), bool):
            self.plots_only = state["plots_only"]
        self.turn_on(grid)
        return True


# ------------------------------------------------------------------------------------------------- Edit
class EditOverlay(QtWidgets.QWidget):
    """The grid drawn over the workspace while it is edited (:class:`GridEditDialog`): the panels — their numbers, the
    names of their windows on cards, the panels chosen filled —, the lines between them with a grip.  The mouse drags
    a line (the windows follow at once) or a window's card onto another panel, chooses a panel by a click (Ctrl:
    several) and opens the tools' menu by a right click; the windows below are not reached meanwhile."""

    selection_changed = QtCore.Signal()
    edited = QtCore.Signal()                     # a line moved, a window moved to another panel
    menu_requested = QtCore.Signal(QtCore.QPoint)  # a right click (the point on the screen)
    delete_requested = QtCore.Signal()           # the Delete key (a Mac's delete key too): the panels chosen removed

    NEAR = 6  # px: a press this near a line takes it

    def __init__(self, workspace: GridWorkspace):
        super().__init__(workspace.mdi.viewport())
        self.workspace = workspace
        self.selected: list[int] = []
        self._line: tuple[bool, int] | None = None   # (vertical, line) while a line is dragged
        self._hover: tuple[bool, int] | None = None  # the line under the mouse
        self._card: tuple[QtWidgets.QMdiSubWindow, QtCore.QPoint] | None = None  # (window, grip) while dragged
        self._mouse = QtCore.QPoint()
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)  # (a click on it: its keys — Delete)
        self.setGeometry(workspace.mdi.viewport().rect())
        self.show()
        self.raise_()

    # ------------------------------------------------------------------ choosing
    def select(self, ids: Iterable[int]) -> None:
        known = set(self.workspace.grid.ids())
        self.selected = [panel_id for panel_id in dict.fromkeys(ids) if panel_id in known]
        self.selection_changed.emit()
        self.update()

    def forget_missing(self) -> None:
        """The panels chosen that no longer exist left out."""
        self.select(self.selected)

    # ------------------------------------------------------------------ geometry
    def _edges(self) -> tuple[list[int], list[int]]:
        grid = self.workspace.grid
        return GridLayout.edges(grid.columns, self.width()), GridLayout.edges(grid.rows, self.height())

    def _segment(self, divider: tuple[bool, int, int, int], xs: list[int], ys: list[int]) -> QtCore.QLine:
        vertical, line, first, last = divider
        if vertical:
            return QtCore.QLine(xs[line], ys[first], xs[line], ys[last])
        return QtCore.QLine(xs[first], ys[line], xs[last], ys[line])

    def _line_at(self, point: QtCore.QPoint) -> tuple[bool, int] | None:
        xs, ys = self._edges()
        for divider in self.workspace.grid.dividers():
            segment = self._segment(divider, xs, ys)
            if divider[0]:
                near = abs(point.x() - segment.x1()) <= self.NEAR and segment.y1() <= point.y() <= segment.y2()
            else:
                near = abs(point.y() - segment.y1()) <= self.NEAR and segment.x1() <= point.x() <= segment.x2()
            if near:
                return divider[0], divider[1]
        return None

    def _panel_at(self, point: QtCore.QPoint) -> int | None:
        panel = self.workspace.grid.panel_at(point.x(), point.y(), self.width(), self.height())
        return panel.id if panel is not None else None

    def _number_font(self) -> QtGui.QFont:
        font = QtGui.QFont(self.font())
        font.setBold(True)
        size = font.pointSizeF() if font.pointSizeF() > 0 else 9.0
        font.setPointSizeF(size * 1.6)
        return font

    def _cards(self, panel_id: int, box: QtCore.QRect) -> tuple[list[tuple[QtCore.QRect, QtWidgets.QMdiSubWindow]],
                                                                 int]:
        """The cards of a panel's windows (their names) — (rectangle, window) for those with room — and how many have
        none."""
        windows = self.workspace.windows_in(panel_id)
        height = self.fontMetrics().height() + 10
        top = box.top() + QtGui.QFontMetrics(self._number_font()).height() + 12
        cards = []
        for window in windows:
            if top + height > box.bottom() - 6 or box.width() < 40:
                break
            cards.append((QtCore.QRect(box.left() + 10, top, box.width() - 20, height), window))
            top += height + 4
        return cards, len(windows) - len(cards)

    def _card_at(self, point: QtCore.QPoint) -> tuple[QtCore.QRect, QtWidgets.QMdiSubWindow] | None:
        for panel_id, box in self.workspace.panel_rects().items():
            if box.contains(point):
                return next(((rect, window) for rect, window in self._cards(panel_id, box)[0]
                             if rect.contains(point)), None)
        return None

    def _drop_target(self) -> int | None:
        if self._card is None:
            return None
        target = self._panel_at(self._mouse)
        return target if target != self.workspace.panel_of(self._card[0]) else None

    # ------------------------------------------------------------------ drawing
    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        grid = self.workspace.grid
        if grid is None:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        highlight = palette.color(QtGui.QPalette.ColorRole.Highlight)
        veil = QtGui.QColor(palette.color(QtGui.QPalette.ColorRole.Window))
        veil.setAlpha(165)  # (the windows seen through it, faded)
        painter.fillRect(self.rect(), veil)
        target = self._drop_target()
        rects = self.workspace.panel_rects()
        for number, panel in enumerate(grid.panels, start=1):
            box = rects[panel.id]
            chosen, aimed = panel.id in self.selected, panel.id == target
            fill = QtGui.QColor(highlight)
            fill.setAlpha(85 if aimed else 50 if chosen else 14)
            painter.setPen(QtGui.QPen(highlight, 3 if chosen or aimed else 1.5))
            painter.setBrush(fill)
            painter.drawRoundedRect(QtCore.QRectF(box).adjusted(2, 2, -2, -2), 8, 8)
            painter.setFont(self._number_font())
            painter.setPen(palette.color(QtGui.QPalette.ColorRole.WindowText))
            painter.drawText(box.adjusted(12, 6, -12, -6), int(QtCore.Qt.AlignmentFlag.AlignLeft
                                                               | QtCore.Qt.AlignmentFlag.AlignTop), str(number))
            painter.setFont(self.font())
            cards, more = self._cards(panel.id, box)
            current = self.workspace.current(panel.id)
            for rect, window in cards:
                faded = self._card is not None and self._card[0] is window
                self._draw_card(painter, rect, window.windowTitle(), window is current, faded)
            if more:
                below = cards[-1][0].bottom() + 4 if cards else box.top() + 40
                painter.setPen(palette.color(QtGui.QPalette.ColorRole.PlaceholderText))
                painter.drawText(QtCore.QRect(box.left() + 10, below, box.width() - 20, self.fontMetrics().height()),
                                 int(QtCore.Qt.AlignmentFlag.AlignLeft), f"+{more}")
            if not cards and not more:
                painter.setPen(palette.color(QtGui.QPalette.ColorRole.PlaceholderText))
                painter.drawText(box, int(QtCore.Qt.AlignmentFlag.AlignCenter), language.tr("Empty"))
        xs, ys = self._edges()
        dividers = grid.dividers()
        for divider in dividers:
            grips = self._grips(divider, dividers, xs, ys)
            self._draw_divider(painter, self._segment(divider, xs, ys), divider[0], grips,
                               (divider[0], divider[1]) in (self._hover, self._line), highlight)
        if self._card is not None:  # (the card dragged, under the mouse)
            window, grip = self._card
            rect = QtCore.QRect(self._mouse - grip, QtCore.QSize(min(260, max(120, self.width() // 4)),
                                                                 self.fontMetrics().height() + 10))
            self._draw_card(painter, rect, window.windowTitle(), True, False)
        painter.end()

    def _draw_card(self, painter: QtGui.QPainter, rect: QtCore.QRect, text: str, current: bool, faded: bool) -> None:
        palette = self.palette()
        base = QtGui.QColor(palette.color(QtGui.QPalette.ColorRole.Base))
        if faded:
            base.setAlpha(90)
        painter.setPen(QtGui.QPen(palette.color(QtGui.QPalette.ColorRole.Mid), 1))
        painter.setBrush(base)
        painter.drawRoundedRect(QtCore.QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        font = QtGui.QFont(self.font())
        font.setBold(current)
        painter.setFont(font)
        painter.setPen(palette.color(QtGui.QPalette.ColorRole.Text))
        shown = QtGui.QFontMetrics(font).elidedText(text, QtCore.Qt.TextElideMode.ElideRight,
                                                    max(rect.width() - 16, 10))
        painter.drawText(rect.adjusted(8, 0, -8, 0), int(QtCore.Qt.AlignmentFlag.AlignVCenter
                                                         | QtCore.Qt.AlignmentFlag.AlignLeft), shown)
        painter.setFont(self.font())

    @staticmethod
    def _grips(divider: tuple[bool, int, int, int], dividers: list[tuple[bool, int, int, int]], xs: list[int],
               ys: list[int]) -> list[tuple[QtCore.QPointF, float]]:
        """Where a line between panels shows its grips — (centre, length of its part) —: one in the middle of each part
        of it between the lines crossing it (never on a crossing, where two grips would meet)."""
        vertical, line, first, last = divider
        cuts = {first, last}
        for other_vertical, other_line, other_first, other_last in dividers:
            if other_vertical != vertical and first < other_line < last and other_first <= line <= other_last:
                cuts.add(other_line)
        cuts = sorted(cuts)
        if vertical:
            return [(QtCore.QPointF(xs[line], (ys[a] + ys[b]) / 2), ys[b] - ys[a]) for a, b in zip(cuts, cuts[1:])]
        return [(QtCore.QPointF((xs[a] + xs[b]) / 2, ys[line]), xs[b] - xs[a]) for a, b in zip(cuts, cuts[1:])]

    @staticmethod
    def _draw_divider(painter: QtGui.QPainter, segment: QtCore.QLine, vertical: bool,
                      grips: list[tuple[QtCore.QPointF, float]], hot: bool, colour: QtGui.QColor) -> None:
        painter.setPen(QtGui.QPen(colour, 3 if hot else 2))
        painter.drawLine(segment)
        painter.setPen(QtGui.QPen(colour.darker(130), 1))
        painter.setBrush(colour.lighter(115) if hot else colour)
        for middle, part in grips:
            length = min(36.0, max(12.0, part / 3))
            grip = QtCore.QRectF(-4, -length / 2, 8, length) if vertical else QtCore.QRectF(-length / 2, -4, length, 8)
            painter.drawRoundedRect(grip.translated(middle), 4, 4)

    # ------------------------------------------------------------------ the keys
    @staticmethod
    def _is_delete(event) -> bool:
        """Whether ``event`` is the key that removes what is chosen: Delete — on a Mac the key marked delete too
        (:func:`.portable.delete_keys`)."""
        return QtGui.QKeySequence(event.keyCombination()) in portable.delete_keys()

    def event(self, event) -> bool:  # noqa: D102 (Qt name)
        if event.type() == QtCore.QEvent.Type.ShortcutOverride and self._is_delete(event):
            event.accept()  # (the key is the grid's while it is edited: not the main window's Delete — texts...)
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self._is_delete(event):
            self.delete_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ the mouse
    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        point = event.position().toPoint()
        self._mouse = point
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            line = self._line_at(point)
            if line is not None:
                self._line = line
                return
            card = self._card_at(point)
            if card is not None:
                rect, window = card
                self._card = (window, point - rect.topLeft())
                self.select([self.workspace.panel_of(window)])
                return
            panel_id = self._panel_at(point)
            if panel_id is not None:
                if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
                    chosen = [i for i in self.selected if i != panel_id]
                    self.select(chosen if panel_id in self.selected else self.selected + [panel_id])
                else:
                    self.select([panel_id])
        elif event.button() == QtCore.Qt.MouseButton.RightButton:
            panel_id = self._panel_at(point)
            if panel_id is not None and panel_id not in self.selected:
                self.select([panel_id])
            self.menu_requested.emit(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt name)
        point = event.position().toPoint()
        self._mouse = point
        if self._line is not None:
            vertical, line = self._line
            length = max(self.width() if vertical else self.height(), 1)
            self.workspace.move_line(vertical, line, (point.x() if vertical else point.y()) / length,
                                     MIN_PANEL / length)
            self.update()
            return
        if self._card is not None:
            self.update()
            return
        line = self._line_at(point)
        shapes = QtCore.Qt.CursorShape
        if line is not None:
            self.setCursor(shapes.SplitHCursor if line[0] else shapes.SplitVCursor)
        elif self._card_at(point) is not None:
            self.setCursor(shapes.OpenHandCursor)
        else:
            self.unsetCursor()
        if line != self._hover:
            self._hover = line
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt name)
        point = event.position().toPoint()
        if self._line is not None:
            self._line = None
            self.workspace.save()
            self.edited.emit()
        elif self._card is not None:
            window = self._card[0]
            self._card = None
            target = self._panel_at(point)
            if target is not None and target != self.workspace.panel_of(window):
                self.workspace.move_window(window, target)
                self.workspace.save()
                self.select([target])
            self.edited.emit()
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self._hover is not None and self._line is None:
            self._hover = None
            self.update()
        super().leaveEvent(event)


class GridEditDialog(QtWidgets.QDialog):
    """View ▸ Grid Workspace ▸ Edit...: the tools of the editing — ready-made layouts, the numbers of rows and
    columns, the panels chosen split, merged or removed, even sizes; OK (the grid kept) or Cancel (put back as it was:
    ``was_on`` — the grid off again if it was off) — beside the grid drawn over the workspace (:class:`EditOverlay`),
    where lines and windows are dragged and panels chosen."""

    def __init__(self, workspace: GridWorkspace, was_on: bool = True, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Grid Workspace")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.workspace = workspace
        self._before = workspace.snapshot(was_on)
        self._finished = False
        self.overlay = EditOverlay(workspace)
        self.overlay.selection_changed.connect(self._update_buttons)
        self.overlay.edited.connect(self._edited)
        self.overlay.menu_requested.connect(self._menu)
        self.overlay.delete_requested.connect(self.remove)  # (Delete on the workspace)
        # Delete in this window too (user's wish; not while a number is typed: its field takes the key)
        self._delete_key = QtGui.QShortcut(self)
        self._delete_key.setKeys(portable.delete_keys())
        self._delete_key.activated.connect(self.remove)
        workspace.changed.connect(self._edited)  # (View ▸ Grid Workspace ▸ Show only the data plots: the tick box)

        layouts = QtWidgets.QGroupBox("Layouts")
        presets = QtWidgets.QGridLayout(layouts)
        presets.setSpacing(2)
        self.preset_buttons: list[QtWidgets.QToolButton] = []
        for k, (tip, make) in enumerate(PRESETS):
            button = QtWidgets.QToolButton()
            button.setIcon(grid_layout_icon(make().fraction_boxes()))
            button.setIconSize(QtCore.QSize(32, 32))
            button.setAutoRaise(True)
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False, m=make: self.apply_preset(m()))
            presets.addWidget(button, k // 5, k % 5)
            self.preset_buttons.append(button)
        self.spin_rows, self.spin_columns = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        counts = QtWidgets.QHBoxLayout()
        for spin, text, tip in ((self.spin_rows, "Rows:", "Rows of the grid: one more added at the bottom, or the "
                                                          "last one removed (its panels' windows go to the panels "
                                                          "above them)"),
                                (self.spin_columns, "Columns:", "Columns of the grid: one more added on the right, or "
                                                                "the last one removed (its panels' windows go to the "
                                                                "panels on their left)")):
            spin.setRange(1, MAX_LINES)
            spin.setKeyboardTracking(False)
            spin.setToolTip(tip)
            spin.valueChanged.connect(self._counts_changed)
            label = QtWidgets.QLabel(text)
            label.setBuddy(spin)
            counts.addWidget(label)
            counts.addWidget(spin_field(spin, "12"))
            counts.addSpacing(12)
        counts.addStretch(1)
        presets.addLayout(counts, 2, 0, 1, 5)

        panels = QtWidgets.QGroupBox("Panels")
        tools = QtWidgets.QGridLayout(panels)
        self.btn_split_side = QtWidgets.QPushButton("Split Side by Side")
        self.btn_split_side.setToolTip("Each panel chosen in two, side by side: the new panel (on the right) takes one "
                                       "of its windows if it holds several")
        self.btn_split_top = QtWidgets.QPushButton("Split Top and Bottom")
        self.btn_split_top.setToolTip("Each panel chosen in two, one above the other: the new panel (below) takes one "
                                      "of its windows if it holds several")
        self.btn_merge = QtWidgets.QPushButton("Merge Panels")
        self.btn_merge.setToolTip("The panels chosen (Ctrl+click on the workspace: several) become one panel — with "
                                  "every panel inside the rectangle around them —, holding all their windows")
        self.btn_remove = QtWidgets.QPushButton("Remove Panel")
        self.btn_even = QtWidgets.QPushButton("Even Sizes")
        self.btn_even.setToolTip("Every column the same width and every row the same height")
        self.btn_split_side.clicked.connect(lambda: self.split(True))
        self.btn_split_top.clicked.connect(lambda: self.split(False))
        self.btn_merge.clicked.connect(self.merge)
        self.btn_remove.clicked.connect(self.remove)
        self.btn_even.clicked.connect(self.even)
        for k, button in enumerate((self.btn_split_side, self.btn_split_top, self.btn_merge, self.btn_remove,
                                    self.btn_even)):
            tools.addWidget(button, k // 2, k % 2)
        hint = QtWidgets.QLabel("Drag a line between panels to resize them, and a window's name onto another panel to "
                                "move it there; click a panel to choose it (Ctrl+click: several, right-click: its "
                                "menu).")
        hint.setWordWrap(True)
        tools.addWidget(hint, 3, 0, 1, 2)

        # (user's wish) each data window its data plot alone: the image, the graph, the map — to compare the data
        self.check_plots_only = QtWidgets.QCheckBox("Show only the data plots")
        self.check_plots_only.setToolTip(
            "Each window shows its data plot alone, filling its panel: an image window its image (or its 3D view), a "
            "window of curves its graph, a grid, line, QPI or gate window its map (not its spectrum, cuts or 3D view) "
            "— its controls, side panels, processing bar and tabs out of sight; untick to see them again")
        self.check_plots_only.toggled.connect(self._plots_only_toggled)

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(layouts)
        layout.addWidget(panels)
        layout.addWidget(self.check_plots_only)
        layout.addWidget(buttons)

        active = workspace.mdi.currentSubWindow()
        start = workspace.panel_of(active) if active is not None else None
        self.overlay.select([start if start is not None else workspace.grid.ids()[0]])
        self._edited()

    def place(self) -> None:
        """At the top right of the workspace, inside it."""
        viewport = self.workspace.mdi.viewport()
        corner = viewport.mapToGlobal(viewport.rect().topRight())
        self.adjustSize()
        frame = self.frameGeometry()
        self.move(max(0, corner.x() - frame.width() - 16), corner.y() + 16)

    def overlay_follow(self) -> None:
        """The drawing over the whole workspace, in front of its windows."""
        self.overlay.setGeometry(self.workspace.mdi.viewport().rect())
        self.overlay.raise_()
        self.overlay.update()

    # ------------------------------------------------------------------ the tools
    def apply_preset(self, grid: GridLayout) -> None:
        self.workspace.apply_layout(grid)
        active = self.workspace.mdi.currentSubWindow()
        start = self.workspace.panel_of(active) if active is not None else None
        self.overlay.select([start if start is not None else self.workspace.grid.ids()[0]])
        self._edited()

    def _counts_changed(self, *_args) -> None:
        self.workspace.set_counts(self.spin_rows.value(), self.spin_columns.value())
        self.overlay.forget_missing()
        if not self.overlay.selected:
            self.overlay.select(self.workspace.grid.ids()[:1])
        self._edited()

    def split(self, side_by_side: bool) -> list[int]:
        new = [self.workspace.split(panel_id, side_by_side) for panel_id in self.overlay.selected]
        self.overlay.select(new)
        self._edited()
        return new

    def merge(self) -> int | None:
        if len(self.overlay.selected) < 2:
            return None
        merged = self.workspace.merge(self.overlay.selected)
        self.overlay.select([merged])
        self._edited()
        return merged

    def remove(self) -> list[int]:
        kept = []
        for panel_id in list(self.overlay.selected):
            if self.workspace.grid.panel(panel_id) is not None:
                target = self.workspace.remove(panel_id)
                if target is not None:
                    kept.append(target)
        self.overlay.select([panel_id for panel_id in kept if self.workspace.grid.panel(panel_id) is not None]
                            or self.workspace.grid.ids()[:1])
        self._edited()
        return kept

    def even(self) -> None:
        self.workspace.even()
        self._edited()

    def _plots_only_toggled(self, on: bool) -> None:
        self.workspace.set_plots_only(on)
        self.overlay.update()

    def _edited(self) -> None:
        grid = self.workspace.grid
        for spin, value in ((self.spin_rows, len(grid.rows)), (self.spin_columns, len(grid.columns))):
            spin.blockSignals(True)
            spin.setMaximum(max(MAX_LINES, value))
            spin.setValue(value)
            spin.blockSignals(False)
        self.check_plots_only.blockSignals(True)
        self.check_plots_only.setChecked(self.workspace.plots_only)
        self.check_plots_only.blockSignals(False)
        self._update_buttons()
        self.overlay.update()

    def _update_buttons(self) -> None:
        selected = self.overlay.selected
        grid = self.workspace.grid
        self.btn_split_side.setEnabled(bool(selected))
        self.btn_split_top.setEnabled(bool(selected))
        self.btn_merge.setEnabled(len(selected) >= 2)
        removable = [panel_id for panel_id in selected if grid.removal_target(panel_id) is not None]
        self.btn_remove.setEnabled(bool(removable))
        key = portable.delete_keys()[0].toString(QtGui.QKeySequence.SequenceFormat.NativeText)
        self.btn_remove.setToolTip(
            f"Each panel chosen removed: the panel beside it along a whole side takes its place and its windows "
            f"(key: {key})" if removable or not selected else
            "No panel lies beside the one chosen along a whole side to take its place: choose it with its "
            "neighbours and merge them instead")

    def _menu(self, global_point: QtCore.QPoint) -> None:
        menu = QtWidgets.QMenu(self)
        for button in (self.btn_split_side, self.btn_split_top, self.btn_merge, self.btn_remove, None, self.btn_even):
            if button is None:
                menu.addSeparator()
                continue
            action = menu.addAction(language.source_text(button))  # (translated as it is added, as every menu item)
            action.setEnabled(button.isEnabled())
            action.triggered.connect(button.click)
            if button is self.btn_remove:  # (its key shown beside it)
                action.setShortcuts(portable.delete_keys())
                action.setShortcutVisibleInContextMenu(True)
        menu.exec(global_point)
        menu.deleteLater()

    # ------------------------------------------------------------------ OK, Cancel
    def accept(self) -> None:
        self._finish(True)
        super().accept()

    def reject(self) -> None:
        self._finish(False)
        super().reject()

    def _finish(self, keep: bool) -> None:
        if self._finished:
            return
        self._finished = True
        self.workspace.editor = None
        self.overlay.hide()
        self.overlay.deleteLater()
        if keep:
            self.workspace.save()
            self.workspace.message.emit(f"Grid workspace: {len(self.workspace.grid.panels)} panels kept")
        else:
            self.workspace.restore(self._before)
