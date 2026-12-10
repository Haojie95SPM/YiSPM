# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Groups of tools laid out on rows of tool bars (the Image and Curve tool bars).

:class:`ToolRows` puts as many tools on each row as the window's width holds — every row filled, a group going on in the
next row where the row is full (user's wish: whole groups pushed down left a row half empty) — and pushes the others to
the rows below — a new row whenever one more is needed, so that a tool added later never hides another behind the »
button (user's wish).  A separator stands between two groups of a row, never at the start or the end of a row.  Tool
bars standing on the left or the right of the window (View ▸ Tool Bar Position): the same with columns — as many tools
on each as its height holds.
"""

from __future__ import annotations

import bisect
from collections.abc import Callable

from PySide6 import QtCore, QtGui, QtWidgets


class ToolRows(QtCore.QObject):
    """The tools ``groups`` (actions; a button with a drop-down list in a QWidgetAction) on the tool bars ``rows``:
    the first row keeps its title (its first action, e.g. "Image:"); ``new_row()`` makes one more row below the
    others when they are not enough."""

    def __init__(self, rows: list[QtWidgets.QToolBar], groups: list[list[QtGui.QAction]],
                 new_row: Callable[[int], QtWidgets.QToolBar], parent: QtCore.QObject | None = None):
        super().__init__(parent)
        self.rows = list(rows)
        self.groups = groups
        self.tools = [(number, action) for number, group in enumerate(groups) for action in group]
        self.title = self.rows[0].actions()[0] if self.rows[0].actions() else None
        self.separators = []
        for _group in groups:
            separator = QtGui.QAction(self)
            separator.setSeparator(True)
            self.separators.append(separator)
        self._new_row = new_row
        self.breaks: list[int] = []  # the index of the first tool of rows 1, 2, … (empty: every tool on row 0)
        self.shown = False
        self.place([])

    def set_groups(self, groups: list[list[QtGui.QAction]]) -> None:
        """Other groups of tools (View ▸ Customize Tool Bars, user's wish): every tool on the first row until fitted
        again; a tool left out is taken off the tool bars."""
        self.groups = groups
        self.tools = [(number, action) for number, group in enumerate(groups) for action in group]
        while len(self.separators) < len(groups):
            separator = QtGui.QAction(self)
            separator.setSeparator(True)
            self.separators.append(separator)
        self.place([])

    # ------------------------------------------------------------------ placing
    def row_of(self, index: int) -> int:
        """The row of tool ``index``."""
        return bisect.bisect_right(self.breaks, index)

    def place(self, breaks: list[int]) -> None:
        """Tools ``breaks[k]`` … on row k + 1 (row 0 from the first tool), a separator between two groups of a row."""
        while len(self.rows) < len(breaks) + 1:
            self.rows.append(self._new_row(len(self.rows)))
        for toolbar in self.rows:
            for action in toolbar.actions():
                if action is not self.title:
                    toolbar.removeAction(action)
        self.breaks = list(breaks)
        firsts = {0, *breaks}
        previous = None
        for index, (group, action) in enumerate(self.tools):
            toolbar = self.rows[self.row_of(index)]
            if index not in firsts and group != previous:
                toolbar.addAction(self.separators[group])
            previous = group
            toolbar.addAction(action)
            if not isinstance(action, QtWidgets.QWidgetAction) and not action.icon().isNull():
                toolbar.widgetForAction(action).setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.show(self.shown)

    def show(self, shown: bool) -> None:
        """Show the rows in use (or hide them all)."""
        self.shown = shown
        for number, toolbar in enumerate(self.rows):
            toolbar.setVisible(shown and number <= len(self.breaks))

    def used_rows(self) -> list[QtWidgets.QToolBar]:
        """The rows that hold tools."""
        return self.rows[:len(self.breaks) + 1]

    # ------------------------------------------------------------------ fitting
    def _widget(self, action: QtGui.QAction) -> QtWidgets.QWidget | None:
        for toolbar in self.rows:
            widget = toolbar.widgetForAction(action)
            if widget is not None:
                return widget
        return None

    def fitting(self, room: Callable[[int], int]) -> list[int]:
        """The breaks that put as many tools on each row as its ``room(row)`` (pixels) holds, the others on the rows
        below — a row filled, its last group going on in the next row (at least one tool on each row).  Standing tool
        bars (vertical): their heights instead of widths — each row a column."""
        first = self.rows[0]
        style = first.style()
        lying = first.orientation() == QtCore.Qt.Orientation.Horizontal

        def extent(size: QtCore.QSize) -> int:  # (along the tool bar)
            return size.width() if lying else size.height()

        spacing = style.pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ToolBarItemSpacing, None, first)
        separator = style.pixelMetric(QtWidgets.QStyle.PixelMetric.PM_ToolBarSeparatorExtent, None, first) + spacing
        widths = []
        for _group, action in self.tools:
            widget = self._widget(action)
            widths.append((extent(widget.sizeHint()) if widget is not None else 0) + spacing)
        count = len(self.tools)
        starts = [index for index, (group, _action) in enumerate(self.tools)
                  if index and group != self.tools[index - 1][0]]

        def content(start: int, end: int) -> int:  # (tools start … end − 1 on one row, separators included)
            return sum(widths[start:end]) + separator * sum(1 for index in starts if start < index < end)

        # the width of a row without its tools: the title, handle and margins of the first row, and of another
        bounds = [0, *self.breaks, count]
        own_first = extent(first.sizeHint()) - content(bounds[0], bounds[1])
        if len(self.rows) < 2:
            self.rows.append(self._new_row(1))
        second = self.rows[1]
        own_other = extent(second.sizeHint()) - (content(bounds[1], bounds[2]) if len(bounds) > 2 else 0)
        breaks, start, row = [], 0, 0
        while True:
            own = own_first if row == 0 else own_other
            end = start + 1  # (at least one tool on a row)
            while end < count and own + content(start, end + 1) <= room(row):
                end += 1
            if end >= count:
                return breaks
            start = end  # (the row full: the next tool starts the next row, in its group or not)
            breaks.append(start)
            row += 1

    def fit(self, several: bool, room: Callable[[int], int]) -> None:
        """Every tool on the first row (``several`` False: those that do not fit behind its » button), or as many rows
        as the tools need (:meth:`fitting`)."""
        breaks = self.fitting(room) if several else []
        if breaks != self.breaks:
            self.place(breaks)
        else:
            self.show(self.shown)
