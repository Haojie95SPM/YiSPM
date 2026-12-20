# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of a data book (Window ▸ Open Data Book, user's wish): numbers in columns on sheets, to type, paste,
compute and plot — the basis of the program's worksheets (the book itself: :mod:`..core.databook`; the formulas:
:mod:`..processing.book_formulas`).

* Each sheet is a table: on top of its columns the rows *Long Name*, *Units*, *Comments* and *F(x)=* (the column's
  formula), then its rows of values.  A cell is typed in (Enter goes to the cell below), pasted (Ctrl+V: a block of
  cells copied from a spreadsheet or a text — a first line of names above numbers becomes the long names and units,
  "Bias (V)"), copied (Ctrl+C), cleared (Delete).  The sheets are the tabs under the table (+: a new one; right click:
  add, duplicate, rename, delete; a double click renames).
* A column's header shows its short name and role in plots, "A(X)", "B(Y)"; a double click on it opens its properties,
  a right click (also on a cell) the menu: Set As X / Y / Z / X error / Y error / Label / Disregard, Set Column Values
  (a formula), Fill Column With (row numbers, random numbers), Add / Insert / Delete Column, Insert / Delete / Add
  Rows, Plot.
* *Plot*: the columns selected — each Y against its X (the X column selected with them, else its own: :func:`.databook
  .plot_pairs`), the rows selected — open as a window of curves (:attr:`DataBookWindow.open_with_state`), where every
  curve tool works: a line, scatter, line + symbol or column plot (:data:`PLOT_KINDS`, the Curve drawn settings' modes),
  a Y error column after its Y column as its error bars (:func:`plot_state`); with no Y column selected, the window
  that chooses the columns opens (:class:`PlotColumnsDialog`).  Also (user's wish, :data:`ALL_PLOTS`): several curves
  in one graph (:data:`MULTI_CURVE_KINDS`: Double-Y, waterfalls — Y or Z colour mapping: a palette along the values or
  one colour per curve —, stacked lines), panels (:data:`PANEL_KINDS`: a window of panels, :mod:`.panels_window`;
  Stack: :class:`StackDialog`) and histograms (:mod:`..processing.book_histograms`) — each a window of curves with
  the look of its kind as drawn settings.
* *Undo* / *Redo* (Ctrl+Z, Ctrl+Y): every change to the book — a copy of its sheets kept before each one
  (:data:`UNDO_LIMIT` of them; cells are numbers or texts: their lists copied are enough).
* *Statistics on Columns* (a new sheet), *Statistics on Rows* (columns of formulas): :mod:`..processing.book_statistics`.
* *Import Text Files* (a sheet each, read as the generic text reader reads them: :func:`..io.general.text_columns
  .read_table`), *Export Sheet as Text* (CSV or tab-separated: :func:`.databook.sheet_text`).
* *Merge Cells* (Ctrl+R), *Borders*, *Fill Colour* (user's wish): the sheet's look (:class:`.databook.SheetLook`) —
  merged cells as the view's spans (:meth:`SheetView.apply_spans`), the lines left out skipped by the view's grid, the
  colours as the cells' background (the model's BackgroundRole).  *Sort* (:data:`.databook.SORTS`): the worksheet's
  rows by a column, each column alone, the rows selected, or Custom Sort (:class:`SortDialog`: up to three keys).
* The table's grid lines are drawn by the view, darker than the style's (:data:`GRID_SHADE` of the text colour on the
  base: in the light and the dark theme); the sheets' tabs without the style's base box beside them.

The main window gives the book its tool bar (Data book tool bar) and keeps the books in its sessions.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.databook import (BORDERS, DESIGNATIONS, ERRORS_META, MAX_PANELS, PLOTTED, ROW_NUMBERS, SORTS, Column,
                             DataBook, Sheet,
                             cell_text, curves, header_parts, panel_layout, panel_of, parse_cell, parse_table,
                             plot_pairs, sheet_from_columns, sheet_text, split_header, table_text, with_panels)
from ..io.general.text_columns import read_table
from ..io.registry import ReaderError
from ..processing import book_formulas, book_statistics
from ..processing.book_histograms import HISTOGRAM_KINDS, ROLE_META, histogram_datasets
from ..processing.custom_fit import FormulaError
from . import colormaps, language
from .curve_style import CurveStyle, LineStyle, saved_default
from .representation import colour_dialog

HEADER_ROWS = ("Long Name", "Units", "Comments", "F(x)=")  # the rows above the values
LONG_NAME, UNITS, COMMENTS, FORMULA = range(len(HEADER_ROWS))
HEADERS = len(HEADER_ROWS)
ATTRIBUTES = ("long_name", "units", "comments")  # (of the first header rows)
COLUMN_WIDTH = 96          # pixels: the width of a column at first
ROW_PADDING = 8            # pixels: a row as high as a line of text and this
HEADER_TINT = QtGui.QColor(255, 226, 110)  # the rows above the values: the background tinted with it (light or dark)
ADD_ROWS = 10              # Add Rows: this many at the end
DIGITS = 10                # significant digits shown in the cells (every digit when edited and copied)
GRID_SHADE = 0.4           # the grid lines: this much of the text colour on the base colour (darker than the style's)
UNDO_LIMIT = 50            # the changes Undo can take back
# The kinds of plots (the modes of the Curve drawn settings): key -> name
PLOT_KINDS = {"lines": "Line", "circles": "Scatter", "lines_circles": "Line + Symbol", "bars": "Columns"}
# ... as the tools that make them are called (Data book tool bar, the Plot menu of a right click)
PLOT_ACTIONS = {"lines": "XY plot", "circles": "Scatter plot", "lines_circles": "Line + Symbol plot",
                "bars": "Column plot"}
# Several curves in one graph (Data book tool bar ▸ Double-Y, Waterfall…): key -> name
MULTI_CURVE_KINDS = {"double_y": "Double-Y", "waterfall": "Waterfall", "waterfall_y": "Waterfall Y: Colour Mapping",
                     "waterfall_z": "Waterfall Z: Colour Mapping", "stacked_lines": "Stacked Lines by Y Offsets"}
WATERFALLS = ("waterfall", "waterfall_y", "waterfall_z", "stacked_lines")
# Curves in panels (Data book tool bar ▸ Multi-panel plots): key -> (name, rows, columns, stacked); Stack: chosen
PANEL_KINDS = {"panels_vertical": ("Vertical 2 Panel", 2, 1, False),
               "panels_horizontal": ("Horizontal 2 Panel", 1, 2, False), "panels_4": ("4 Panel", 2, 2, False),
               "panels_9": ("9 Panel", 3, 3, False), "panels_stack": ("Stack", 0, 1, True)}
# Every plot of a data book: key -> name, in the order of the tool bar (histograms: :mod:`..processing.book_histograms`)
ALL_PLOTS = {**PLOT_KINDS, **MULTI_CURVE_KINDS, **{k: v[0] for k, v in PANEL_KINDS.items()}, **HISTOGRAM_KINDS}
PLOT_GROUPS = ((PLOT_KINDS, "Lines and symbols"), (MULTI_CURVE_KINDS, "Several curves"),
               ({k: v[0] for k, v in PANEL_KINDS.items()}, "Panels"), (HISTOGRAM_KINDS, "Histograms"))
_SELECTED = "the columns selected in the active data book"
# What each of them makes (the status tips of the Data book tool bar)
PLOT_TIPS = {
    "double_y": f"Plot {_SELECTED} with two Y axes: the first Y column against the left axis, the others against a "
                "second axis on the right, with its own scale",
    "waterfall": f"Plot {_SELECTED} as a waterfall: each curve moved to the right and up from the one before",
    "waterfall_y": f"A waterfall of {_SELECTED}, each curve coloured along its values by a palette (low to high)",
    "waterfall_z": f"A waterfall of {_SELECTED}, each curve in its own colour of a palette, from the first curve to "
                   "the last",
    "stacked_lines": f"Plot {_SELECTED} stacked: each curve moved up from the one before, so that they never overlap",
    "panels_vertical": f"Plot {_SELECTED} in two panels one above the other, a curve in each (more curves: shared out "
                       "in order)",
    "panels_horizontal": f"Plot {_SELECTED} in two panels side by side, a curve in each (more curves: shared out in "
                         "order)",
    "panels_4": f"Plot {_SELECTED} in 2 × 2 panels, a curve in each (more curves: shared out in order)",
    "panels_9": f"Plot {_SELECTED} in 3 × 3 panels, a curve in each (more curves: shared out in order)",
    "panels_stack": f"Plot {_SELECTED} in panels: choose their rows and columns — one column of panels can share its X "
                    "axis, without gaps",
    "histogram": f"Histogram of {_SELECTED}: the number of values in bins of a round width, shared by the columns "
                 "(several columns: over one another, half transparent)",
    "histogram_rug": f"Histogram of {_SELECTED} with a rug: a tick at each value under the bars",
    "histogram_probabilities": f"Histogram of {_SELECTED} with their cumulative percentage (0 to 100 %) against a "
                               "second axis",
    "histogram_panels": f"A histogram of each of {_SELECTED} in its own panel, the panels stacked, the bins shared",
    "distribution": f"Histogram of {_SELECTED} with the normal distribution of their mean and standard deviation",
    "distribution_rug": f"The normal distribution of each of {_SELECTED} (its mean and standard deviation) with a rug "
                        "of its values, without bars",
    "histogram_labels": f"Histogram of {_SELECTED} with the number of values written above each bar",
    "histogram_stacked": f"Histograms of {_SELECTED} stacked: each column's bars on top of those of the columns "
                         "before it",
    "pyramid": f"A population pyramid of two of {_SELECTED}: their histograms as bars to the left and to the right of "
               "a vertical axis of their values"}
WATERFALL_X = 0.3      # a waterfall: its curves moved along X by this much of their width, in all
STACK_GAP = 1.1        # stacked lines: each curve moved up by this many times the tallest one's height
OVERLAP_OPACITY = 0.6  # histograms of several columns over one another: their bars this opaque
WATERFALL_PALETTE = "jet"  # the waterfalls coloured by a palette: this one, unless the look saved for graphs has one
SHEET_NAME_LENGTH = 40     # characters: a longer name (a window's) shortened for its tab
FOLDER_KEY = "databook/folder"  # (QSettings: the folder of the last import or export)
FILL_KEY = "databook/fill_colour"  # (QSettings: the colour Fill Colour gives, the one chosen last)
FILL_COLOUR = "#fff2a8"            # Fill Colour at first: a pale yellow
# Data book tool bar ▸ Fill Colour's list: name -> colour (pale ones: the values stay readable)
FILL_COLOURS = {"Yellow": "#fff2a8", "Green": "#c8efc4", "Blue": "#cfe2ff", "Red": "#ffd0cc", "Orange": "#ffe0b8",
                "Purple": "#e6d4f5", "Grey": "#e0e0e0"}


def fill_colour() -> str:
    """The colour Fill Colour gives: the one chosen last (Choose Fill Colour), else :data:`FILL_COLOUR`."""
    colour = str(QtCore.QSettings().value(FILL_KEY, FILL_COLOUR) or FILL_COLOUR)
    return colour if QtGui.QColor(colour).isValid() else FILL_COLOUR


def colour_swatch(colour: str, size: int = 14) -> QtGui.QIcon:
    """A square of ``colour`` (the colours of Fill Colour's list)."""
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtGui.QColor(colour))
    painter = QtGui.QPainter(pixmap)
    painter.setPen(QtGui.QColor(120, 120, 120))
    painter.drawRect(0, 0, size - 1, size - 1)
    painter.end()
    return QtGui.QIcon(pixmap)


def _tint(base: QtGui.QColor, colour: QtGui.QColor, amount: float) -> QtGui.QColor:
    """``base`` mixed with ``amount`` of ``colour`` (a tint that suits the light and the dark theme)."""
    return QtGui.QColor.fromRgbF(*(b + (c - b) * amount for b, c in zip(base.getRgbF()[:3], colour.getRgbF()[:3])))


ERROR_CAP = 0.25  # the caps of the error bars of a plot: this much of the spacing of the points


def stack_steps(dataset, kind: str) -> tuple[float, float]:
    """The steps (along X, along Y; data units) between the curves of a waterfall (``kind`` "waterfall…": in all
    :data:`WATERFALL_X` of their width to the right and about twice the tallest one's height up, whatever their
    number) or of stacked lines ("stacked_lines": up only, each by :data:`STACK_GAP` times the tallest one's height —
    they never overlap)."""
    widths, heights = [0.0], [0.0]
    for channel in dataset.channels:
        x = np.asarray(channel.x if channel.x is not None else dataset.x.values, dtype=float)
        y = np.asarray(channel.data, dtype=float)
        if np.isfinite(x).any():
            widths.append(float(np.nanmax(x) - np.nanmin(x)))
        if np.isfinite(y).any():
            heights.append(float(np.nanmax(y) - np.nanmin(y)))
    width, height = max(widths), max(heights) or 1.0
    if kind == "stacked_lines":
        return 0.0, STACK_GAP * height
    steps = max(len(dataset.channels) - 1, 2)
    return WATERFALL_X * width / steps, height / steps


def plot_state(dataset, kind: str = "lines") -> dict:
    """The window state a plot of a data book opens with (``dataset``: of :func:`.databook.curves` or of
    :func:`.book_histograms.histogram_datasets`; in panels: :func:`.databook.with_panels`): every curve shown (a
    window of curves shows only its dI/dV or first one at first) and, as drawn settings — from the look saved for new
    graphs (*Set as default for new graphs*) if any —:

    * a scatter, line + symbol or column plot (``kind``, :data:`PLOT_KINDS`: the mode of the Curve drawn settings), the
      error bars of the curves with errors (their :data:`.databook.ERRORS_META`: :attr:`.curve_style.LineStyle.errors`
      "data");
    * Double-Y: the curves after the first against the second (right) axis; a waterfall: each curve moved from the one
      before (:func:`stack_steps`), coloured by a palette along its values (Y colour mapping) or one colour per curve
      from the palette (Z colour mapping); stacked lines: moved up without overlapping;
    * histograms: each curve as its role says (:data:`.book_histograms.ROLE_META`: bars touching — several columns'
      over one another half transparent —, bars with their counts written, horizontal bars with the counts' axis
      numbered without sign, a rug, a normal curve, the cumulative percentage against the second axis);
    * in panels: each panel its own settings, its curves numbered in it.

    A line plot without errors keeps the window's own look."""
    channels = dataset.channels
    state: dict = {"shown": [True] * len(channels)}
    errors = [k for k, channel in enumerate(channels) if ERRORS_META in channel.meta]
    roles = [str(channel.meta.get(ROLE_META, "")) for channel in channels]
    if kind == "lines" and not errors and not any(roles):
        return state
    style = saved_default() or CurveStyle()
    style.mode = kind if kind in PLOT_KINDS else "lines"
    layout = panel_layout(dataset)
    panels = layout[0] * layout[1] if layout else 1
    place = [panel_of(channel, panels) if layout else 0 for channel in channels]
    number = [place[:k].count(place[k]) for k in range(len(channels))]  # (its number in its panel's drawing order)
    lines: dict[int, LineStyle] = {}

    def line(k: int) -> LineStyle:
        if k not in lines:
            own = style.lines.get(number[k])
            lines[k] = dataclasses.replace(own) if own is not None else LineStyle()
        return lines[k]

    for k in errors:
        line(k).errors, line(k).error_cap = "data", ERROR_CAP
    if kind == "double_y":
        for k in range(1, len(channels)):
            line(k).axis = "right"
    if kind in WATERFALLS:
        style.stack_x, style.stack_y = stack_steps(dataset, kind)
        style.colour_by = {"waterfall_y": "value", "waterfall_z": "curve"}.get(kind, style.colour_by)
        if kind in ("waterfall_y", "waterfall_z") and not style.colour_map \
                and WATERFALL_PALETTE in colormaps.colormap_names():
            style.colour_map = WATERFALL_PALETTE  # (a rainbow: no curve drawn in the white of the default one's end)
    if any(roles):
        style.bar_width = 1.0
        overlapping = [p for p in set(place)
                       if sum(1 for k, r in enumerate(roles) if r in ("bars", "labelled bars") and place[k] == p) > 1]
        for k, role in enumerate(roles):
            if role in ("bars", "labelled bars"):
                line(k).mode, line(k).labels = "bars", role == "labelled bars"
                if place[k] in overlapping and kind != "histogram_stacked":
                    line(k).opacity = OVERLAP_OPACITY
            elif role == "horizontal bars":
                line(k).mode = "hbars"
                style.axes["bottom"].unsigned = True
            elif role == "rug":
                line(k).mode = "rug"
            elif role in ("line", "cumulative"):
                line(k).mode, line(k).width = "lines", 2.0
                line(k).axis = "right" if role == "cumulative" else line(k).axis
    styles = {}
    for p in sorted(set(place)) if layout else [0]:
        own = style.copy()
        own.lines.update({number[k]: lines[k] for k in lines if place[k] == p})
        styles[str(p)] = own.to_dict()
    state["curve_styles"] = styles
    return state


# ------------------------------------------------------------------------------------------------------ the model
class SheetModel(QtCore.QAbstractTableModel):
    """The cells of one sheet: the rows of :data:`HEADER_ROWS`, then its rows of values.  The window changes the
    sheet; the model tells the view (its counts kept here, so that rows and columns are added and taken away as Qt
    wants them told)."""

    def __init__(self, window: "DataBookWindow", sheet: Sheet):
        super().__init__(window)
        self.book_window = window
        self.sheet = sheet
        self._rows = sheet.rows
        self._columns = len(sheet.columns)

    # -- counts --------------------------------------------------------------------------------------------
    def rowCount(self, parent=QtCore.QModelIndex()) -> int:  # noqa: N802 (Qt name)
        return 0 if parent.isValid() else HEADERS + self._rows

    def columnCount(self, parent=QtCore.QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else self._columns

    # -- cells ---------------------------------------------------------------------------------------------
    def data(self, index: QtCore.QModelIndex, role=QtCore.Qt.ItemDataRole.DisplayRole):
        row, col = index.row(), index.column()
        if not index.isValid() or col >= len(self.sheet.columns):
            return None
        column = self.sheet.columns[col]
        roles = QtCore.Qt.ItemDataRole
        if role == roles.BackgroundRole and (fill := self.sheet.look.fills.get((row - HEADERS, col))):
            return QtGui.QBrush(QtGui.QColor(fill))  # (Fill Colour: over the tint of the rows above the values)
        if row < HEADERS:
            if role in (roles.DisplayRole, roles.EditRole):
                return column.formula if row == FORMULA else getattr(column, ATTRIBUTES[row])
            if role == roles.BackgroundRole:
                base = QtWidgets.QApplication.palette().color(QtGui.QPalette.ColorRole.Base)
                return QtGui.QBrush(_tint(base, HEADER_TINT, 0.28))
            if role == roles.ToolTipRole and row == FORMULA:
                return (language.tr("The formula of the column, of the other columns by their short names (e.g. "
                                    "A*2 + 1): the column is computed again when they change")
                        + (f"\n{column.name} = {column.formula}" if column.formula else ""))
            return None
        value = column.cell(row - HEADERS)
        if role == roles.DisplayRole:
            return cell_text(value, DIGITS)
        if role == roles.EditRole:
            return cell_text(value, 17)
        if role == roles.TextAlignmentRole:
            side = QtCore.Qt.AlignmentFlag.AlignLeft if isinstance(value, str) else QtCore.Qt.AlignmentFlag.AlignRight
            return side | QtCore.Qt.AlignmentFlag.AlignVCenter
        if role == roles.ForegroundRole and column.formula and value is not None:
            return QtGui.QBrush(QtWidgets.QApplication.palette().color(QtGui.QPalette.ColorRole.Link))
        if role == roles.ToolTipRole and column.formula:
            return f"{column.name} = {column.formula}"
        return None

    def headerData(self, section: int, orientation, role=QtCore.Qt.ItemDataRole.DisplayRole):  # noqa: N802
        roles = QtCore.Qt.ItemDataRole
        if orientation == QtCore.Qt.Orientation.Horizontal:
            if section >= len(self.sheet.columns):
                return None
            column = self.sheet.columns[section]
            if role == roles.DisplayRole:
                return column.header
            if role == roles.ToolTipRole:
                parts = [f"{column.name}: {language.tr(DESIGNATIONS[column.designation][1])}"]
                if column.long_name or column.units:
                    parts.append(f"{column.long_name} ({column.units})" if column.units else column.long_name)
                if column.formula:
                    parts.append(f"{column.name} = {column.formula}")
                return "\n".join(parts)
            return None
        if role == roles.DisplayRole:
            return language.tr(HEADER_ROWS[section]) if section < HEADERS else str(section - HEADERS + 1)
        if role == roles.TextAlignmentRole:
            return QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        if role == roles.BackgroundRole and section < HEADERS:  # (the names of those rows tinted as their cells)
            base = QtWidgets.QApplication.palette().color(QtGui.QPalette.ColorRole.Base)
            return QtGui.QBrush(_tint(base, HEADER_TINT, 0.28))
        return None

    def flags(self, index: QtCore.QModelIndex):
        if not index.isValid():
            return QtCore.Qt.ItemFlag.NoItemFlags
        flags = QtCore.Qt.ItemFlag
        return flags.ItemIsSelectable | flags.ItemIsEnabled | flags.ItemIsEditable

    def setData(self, index: QtCore.QModelIndex, value, role=QtCore.Qt.ItemDataRole.EditRole) -> bool:  # noqa: N802
        if not index.isValid() or role != QtCore.Qt.ItemDataRole.EditRole:
            return False
        return self.book_window.edit_cell(self, index.row(), index.column(), "" if value is None else str(value))

    # -- the sheet changed ------------------------------------------------------------------------------------
    def refresh(self) -> None:
        """The sheet changed (values, names, and rows or columns added at the end): the view follows."""
        rows, columns = self.sheet.rows, len(self.sheet.columns)
        if columns > self._columns:
            self.beginInsertColumns(QtCore.QModelIndex(), self._columns, columns - 1)
            self._columns = columns
            self.endInsertColumns()
        elif columns < self._columns:
            self.beginRemoveColumns(QtCore.QModelIndex(), columns, self._columns - 1)
            self._columns = columns
            self.endRemoveColumns()
        if rows > self._rows:
            self.beginInsertRows(QtCore.QModelIndex(), HEADERS + self._rows, HEADERS + rows - 1)
            self._rows = rows
            self.endInsertRows()
        elif rows < self._rows:
            self.beginRemoveRows(QtCore.QModelIndex(), HEADERS + rows, HEADERS + self._rows - 1)
            self._rows = rows
            self.endRemoveRows()
        if self._rows and self._columns:
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, self._columns - 1))
        if self._columns:
            self.headerDataChanged.emit(QtCore.Qt.Orientation.Horizontal, 0, self._columns - 1)

    def insert_columns(self, at: int, count: int, designation: str = "y") -> None:
        """``count`` new columns before column ``at``."""
        self.beginInsertColumns(QtCore.QModelIndex(), at, at + count - 1)
        for k in range(count):
            self.sheet.add_column(designation, at + k)
        self._columns = len(self.sheet.columns)
        self.endInsertColumns()

    def remove_columns(self, indices: list[int]) -> list[Column]:
        """The columns ``indices`` taken away."""
        gone = []
        for index in sorted(set(indices), reverse=True):
            self.beginRemoveColumns(QtCore.QModelIndex(), index, index)
            gone += self.sheet.remove_columns([index])
            self._columns = len(self.sheet.columns)
            self.endRemoveColumns()
        return gone[::-1]

    def insert_rows(self, at: int, count: int) -> None:
        """``count`` empty rows before row ``at`` (of the values, from 0)."""
        self.beginInsertRows(QtCore.QModelIndex(), HEADERS + at, HEADERS + at + count - 1)
        self.sheet.insert_rows(at, count)
        self._rows = self.sheet.rows
        self.endInsertRows()

    def remove_rows(self, rows: list[int]) -> int:
        """The rows ``rows`` (of the values, from 0) taken away; how many went."""
        gone = 0
        for row in sorted({r for r in rows if 0 <= r < self.sheet.rows}, reverse=True):
            if self.sheet.rows <= 1:
                break
            self.beginRemoveRows(QtCore.QModelIndex(), HEADERS + row, HEADERS + row)
            gone += self.sheet.remove_rows([row])
            self._rows = self.sheet.rows
            self.endRemoveRows()
        return gone


# ------------------------------------------------------------------------------------------------------- the view
def grid_colour(widget: QtWidgets.QWidget) -> QtGui.QColor:
    """The colour of every line of a sheet — between its cells, its column and row headers, around its corner:
    :data:`GRID_SHADE` of the text's colour on the base's (light or dark theme)."""
    palette = widget.palette()
    return _tint(palette.color(QtGui.QPalette.ColorRole.Base), palette.color(QtGui.QPalette.ColorRole.Text), GRID_SHADE)


def _grid_pen(widget: QtWidgets.QWidget) -> QtGui.QPen:
    pen = QtGui.QPen(grid_colour(widget), 1)
    pen.setCosmetic(True)
    return pen


class SheetHeader(QtWidgets.QHeaderView):
    """The column headers ("A(X)") or the row numbers of a sheet, drawn by the table itself (user's wish): every line
    as those between the cells — one pixel, :func:`grid_colour` — on the right and below each section, and the outer
    one (above the columns, left of the rows); the background of the base colour (the rows above the values tinted as
    their cells), the name of a column or row with a cell selected in bold, as the style's headers show it."""

    def __init__(self, orientation: QtCore.Qt.Orientation, parent=None):
        super().__init__(orientation, parent)
        self.setSectionsClickable(True)
        self.setHighlightSections(True)

    def paintSection(self, painter: QtGui.QPainter, rect: QtCore.QRect, section: int) -> None:  # noqa: N802 (Qt)
        if not rect.isValid():
            return
        model, roles = self.model(), QtCore.Qt.ItemDataRole
        orientation = self.orientation()
        horizontal = orientation == QtCore.Qt.Orientation.Horizontal
        palette = self.palette()
        painter.save()
        background = model.headerData(section, orientation, roles.BackgroundRole) if model is not None else None
        painter.fillRect(rect, background if isinstance(background, QtGui.QBrush)
                         else palette.brush(QtGui.QPalette.ColorRole.Base))
        text = model.headerData(section, orientation, roles.DisplayRole) if model is not None else None
        if text is not None:
            font = QtGui.QFont(self.font())
            selection = self.selectionModel()
            if selection is not None and (selection.columnIntersectsSelection(section, self.rootIndex()) if horizontal
                                          else selection.rowIntersectsSelection(section, self.rootIndex())):
                font.setBold(True)
            painter.setFont(font)
            painter.setPen(palette.color(QtGui.QPalette.ColorRole.Text))
            alignment = model.headerData(section, orientation, roles.TextAlignmentRole)
            if alignment is None:
                alignment = QtCore.Qt.AlignmentFlag.AlignCenter
            painter.drawText(rect.adjusted(4, 0, -4, 0), QtCore.Qt.AlignmentFlag(alignment), str(text))
        painter.setPen(_grid_pen(self))
        painter.drawLine(rect.topRight(), rect.bottomRight())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        if horizontal:  # (the outer line: above the columns, left of the rows)
            painter.drawLine(rect.topLeft(), rect.topRight())
        else:
            painter.drawLine(rect.topLeft(), rect.bottomLeft())
        painter.restore()


class SheetCorner(QtWidgets.QWidget):
    """The corner above the row numbers, left of the column headers: drawn as the headers are (its four lines)."""

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        rect = self.rect()
        painter.fillRect(rect, self.palette().brush(QtGui.QPalette.ColorRole.Base))
        painter.setPen(_grid_pen(self))
        painter.drawRect(rect.adjusted(0, 0, -1, -1))
        painter.end()


class CellDelegate(QtWidgets.QStyledItemDelegate):
    """The cells drawn edge to edge: their background (the tint of the rows above the values) filling the whole cell —
    the style drew it a little inside, a light seam beside each grid line —, then the style's text and selection."""

    def initStyleOption(self, option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        option.backgroundBrush = QtGui.QBrush()  # (painted by paint, over the whole cell)

    def paint(self, painter: QtGui.QPainter, option: QtWidgets.QStyleOptionViewItem,
              index: QtCore.QModelIndex) -> None:
        background = index.data(QtCore.Qt.ItemDataRole.BackgroundRole)
        if isinstance(background, QtGui.QBrush):
            painter.fillRect(option.rect, background)
        super().paint(painter, option, index)


class SheetView(QtWidgets.QTableView):
    """The table of a sheet: the keys of a spreadsheet — Enter goes down, Delete clears, Ctrl+C / Ctrl+X / Ctrl+V copy,
    cut and paste, F2 edits (these keys are the table's while it has the focus, not the main window's)."""

    # (the main window's own shortcuts — Copy, Paste, Delete, F2 Rename Window — wait while the table has the focus)
    KEYS = (QtGui.QKeySequence.StandardKey.Copy, QtGui.QKeySequence.StandardKey.Cut,
            QtGui.QKeySequence.StandardKey.Paste, QtGui.QKeySequence.StandardKey.SelectAll,
            QtGui.QKeySequence.StandardKey.Undo, QtGui.QKeySequence.StandardKey.Redo)
    PLAIN_KEYS = (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace, QtCore.Qt.Key.Key_F2)
    MERGE_KEY = QtGui.QKeySequence("Ctrl+R")  # Merge Cells (as in spreadsheets of graphs)

    def __init__(self, window: "DataBookWindow", model: SheetModel):
        super().__init__(window)
        self.book_window = window
        # Every line of the table alike (user's wish): the headers, the corner and the cells drawn by the table, the
        # style's frame left out — the lines between the cells close the table
        self.setHorizontalHeader(SheetHeader(QtCore.Qt.Orientation.Horizontal, self))
        self.setVerticalHeader(SheetHeader(QtCore.Qt.Orientation.Vertical, self))
        self.setItemDelegate(CellDelegate(self))
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setCornerButtonEnabled(False)
        self.corner = SheetCorner(self)
        self.setModel(model)
        triggers = QtWidgets.QAbstractItemView.EditTrigger
        self.setEditTriggers(triggers.DoubleClicked | triggers.EditKeyPressed | triggers.AnyKeyPressed)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setWordWrap(False)  # (a long formula or name: one line, cut at the cell's edge)
        self.setShowGrid(False)  # (drawn by paintEvent, darker: the cells told apart, user's wish)
        rows = self.verticalHeader()  # (rows as high as a line of text: many in view, as in a spreadsheet)
        rows.setMinimumSectionSize(0)
        rows.setDefaultSectionSize(self.fontMetrics().height() + ROW_PADDING)
        self.horizontalHeader().setDefaultSectionSize(COLUMN_WIDTH)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda point: window.show_menu(self.viewport().mapToGlobal(point)))
        for header in (self.horizontalHeader(), self.verticalHeader()):
            header.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
            header.customContextMenuRequested.connect(
                lambda point, h=header: self._header_menu(h, point))
        self.horizontalHeader().sectionDoubleClicked.connect(window.column_properties)
        for signal in (model.rowsInserted, model.rowsRemoved, model.columnsInserted, model.columnsRemoved):
            signal.connect(lambda *_args: self.apply_spans())  # (the merged cells move with the rows and columns)
        self.apply_spans()

    def apply_spans(self) -> None:
        """The merged cells of the sheet (:class:`.databook.SheetLook`) shown as one cell each."""
        self.clearSpans()
        model = self.model()
        rows, columns = model.rowCount(), model.columnCount()
        for top, left, bottom, right in model.sheet.look.merges:
            if top + HEADERS >= 0 and bottom + HEADERS < rows and right < columns:
                self.setSpan(top + HEADERS, left, bottom - top + 1, right - left + 1)
        self.viewport().update()
    def _header_menu(self, header: QtWidgets.QHeaderView, point: QtCore.QPoint) -> None:
        """A right click on a column's (or a row's) header: it is chosen (unless it is already), then the menu."""
        section = header.logicalIndexAt(point)
        if section >= 0:
            horizontal = header.orientation() == QtCore.Qt.Orientation.Horizontal
            chosen = (self.selectionModel().isColumnSelected(section) if horizontal
                      else self.selectionModel().isRowSelected(section))
            if not chosen:
                (self.selectColumn if horizontal else self.selectRow)(section)
        self.book_window.show_menu(header.mapToGlobal(point))

    def _merge_key(self, event: QtGui.QKeyEvent) -> bool:
        return QtGui.QKeySequence(event.keyCombination()) == self.MERGE_KEY

    def event(self, event: QtCore.QEvent) -> bool:
        if event.type() == QtCore.QEvent.Type.ShortcutOverride and self.state() != self.State.EditingState and (
                any(event.matches(key) for key in self.KEYS) or self._merge_key(event) or (
                    event.key() in self.PLAIN_KEYS and not (
                        event.modifiers() & ~QtCore.Qt.KeyboardModifier.KeypadModifier))):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:  # noqa: N802 (Qt name)
        window = self.book_window
        if self.state() != self.State.EditingState:
            if event.matches(QtGui.QKeySequence.StandardKey.Copy):
                window.copy()
                return
            if event.matches(QtGui.QKeySequence.StandardKey.Cut):
                window.cut()
                return
            if event.matches(QtGui.QKeySequence.StandardKey.Paste):
                window.paste()
                return
            if event.matches(QtGui.QKeySequence.StandardKey.Undo):
                window.undo()
                return
            if event.matches(QtGui.QKeySequence.StandardKey.Redo):
                window.redo()
                return
            if self._merge_key(event):
                window.merge_cells()
                return
            if event.key() in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace) and not (
                    event.modifiers() & ~QtCore.Qt.KeyboardModifier.KeypadModifier):
                window.clear_cells()
                return
            if event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
                self.move_down()
                return
        super().keyPressEvent(event)

    def grid_colour(self) -> QtGui.QColor:
        """The colour of the grid lines (:func:`grid_colour`)."""
        return grid_colour(self)

    def updateGeometries(self) -> None:  # noqa: N802 (Qt name)
        """The headers placed (Qt), then the corner over the style's: where the row numbers and column headers meet."""
        super().updateGeometries()
        corner = getattr(self, "corner", None)
        if corner is not None:
            frame = self.frameWidth()
            corner.setGeometry(frame, frame, self.verticalHeader().width(), self.horizontalHeader().height())
            corner.raise_()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """The cells, then the grid: a line at the right and bottom edge of every cell in view (user's wish: darker
        than the style's, the cells easily told apart) — but those left out (Clear Borders) and those inside merged
        cells (:class:`.databook.SheetLook`)."""
        super().paintEvent(event)
        model = self.model()
        rows, columns = model.rowCount(), model.columnCount()
        if not rows or not columns:
            return
        across, down = self.horizontalHeader(), self.verticalHeader()
        right = across.sectionViewportPosition(columns - 1) + across.sectionSize(columns - 1) - 1
        bottom = down.sectionViewportPosition(rows - 1) + down.sectionSize(rows - 1) - 1
        height, width = self.viewport().height(), self.viewport().width()
        first_row, last_row = max(0, down.logicalIndexAt(0)), down.logicalIndexAt(height - 1)
        first_column, last_column = max(0, across.logicalIndexAt(0)), across.logicalIndexAt(width - 1)
        last_row = rows - 1 if last_row < 0 else last_row
        last_column = columns - 1 if last_column < 0 else last_column
        painter = QtGui.QPainter(self.viewport())
        painter.setPen(_grid_pen(self))
        look = model.sheet.look
        if look.empty():  # every line whole (the usual case: quick)
            for column in range(first_column, last_column + 1):
                x = across.sectionViewportPosition(column) + across.sectionSize(column) - 1
                painter.drawLine(x, 0, x, min(bottom, height))
            for row in range(first_row, last_row + 1):
                y = down.sectionViewportPosition(row) + down.sectionSize(row) - 1
                painter.drawLine(0, y, min(right, width), y)
            painter.end()
            return

        def end(header: QtWidgets.QHeaderView, section: int) -> int:
            return header.sectionViewportPosition(section) + header.sectionSize(section) - 1

        def runs(first: int, last: int, drawn) -> list[tuple[int, int]]:  # (the sections whose line is drawn, together)
            found, start = [], None
            for k in range(first, last + 2):
                if k <= last and drawn(k):
                    start = k if start is None else start
                elif start is not None:
                    found.append((start, k - 1))
                    start = None
            return found

        for column in range(first_column, last_column + 1):  # the line right of each cell of the column
            x = end(across, column)
            drawn = lambda row, c=column: look.line_shown("v", row - HEADERS, c + 1) and not any(  # noqa: E731
                m[0] <= row - HEADERS <= m[2] and m[1] <= c < m[3] for m in look.merges)
            for start, stop in runs(first_row, last_row, drawn):
                painter.drawLine(x, down.sectionViewportPosition(start) - 1, x, end(down, stop))
        for row in range(first_row, last_row + 1):  # the line below each cell of the row
            y = end(down, row)
            drawn = lambda c, r=row - HEADERS: look.line_shown("h", r + 1, c) and not any(  # noqa: E731
                m[0] <= r < m[2] and m[1] <= c <= m[3] for m in look.merges)
            for start, stop in runs(first_column, last_column, drawn):
                painter.drawLine(across.sectionViewportPosition(start) - 1, y, end(across, stop), y)
        painter.end()

    def move_down(self) -> None:
        """The cell below the current one becomes the current one (Enter, as in a spreadsheet)."""
        current = self.currentIndex()
        if current.isValid() and current.row() + 1 < self.model().rowCount():
            self.setCurrentIndex(self.model().index(current.row() + 1, current.column()))

    def closeEditor(self, editor, hint) -> None:  # noqa: N802 (Qt name)
        super().closeEditor(editor, hint)
        if hint == QtWidgets.QAbstractItemDelegate.EndEditHint.SubmitModelCache:  # (Enter: the next cell below)
            self.move_down()


# ------------------------------------------------------------------------------------------------------ the window
class SheetTabs(QtWidgets.QTabBar):
    """The tabs of the sheets, as wide as they are (user's wish: the + button right after the last one): a tab bar keeps
    the room of its scroll buttons as its smallest width, and a layout never gives a widget less than that — here only
    one tab's width, the scroll buttons shown when the sheets do not fit."""

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 (Qt name)
        hint = self.sizeHint()
        first = self.tabRect(0).width() if self.count() else 0
        return QtCore.QSize(min(hint.width(), max(first, 24)), hint.height())


class DataBookWindow(QtWidgets.QWidget):
    """The window of a data book (see the module's description)."""

    open_with_state = QtCore.Signal(object, object)  # a window of curves to open (Plot): dataset, its window's state
    status = QtCore.Signal(str)           # a message for the status bar
    changed = QtCore.Signal()             # the book or the selection changed (the tool bar follows)

    preferred_size = (600, 560)

    def __init__(self, book: DataBook | None = None, parent=None):
        super().__init__(parent)
        self.book = book if book is not None else DataBook()
        self.models: list[SheetModel] = []
        self.stack = QtWidgets.QStackedWidget()
        self.tabs = SheetTabs()
        self.tabs.setShape(QtWidgets.QTabBar.Shape.RoundedSouth)
        self.tabs.setExpanding(False)
        # (user's wish: no empty white box beside the tabs — the style's base drawn under them)
        self.tabs.setDrawBase(False)
        self.tabs.setMovable(True)
        self.tabs.setProperty(language.KEEP, True)  # (the sheets' names are data, never translated)
        self.tabs.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._tab_menu)
        self.tabs.currentChanged.connect(self._sheet_shown)
        self.tabs.tabMoved.connect(self._sheet_moved)
        self.tabs.tabBarDoubleClicked.connect(lambda index: index >= 0 and self.rename_sheet(index))
        self.add_button = QtWidgets.QToolButton()
        self.add_button.setText("+")
        self.add_button.setAutoRaise(True)
        self.add_button.setToolTip("Add a sheet")
        self.add_button.clicked.connect(lambda: self.add_sheet())
        bottom = QtWidgets.QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(2)
        bottom.addWidget(self.tabs)
        bottom.addWidget(self.add_button)
        bottom.addStretch(1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.stack, 1)
        layout.addLayout(bottom)
        for sheet in self.book.sheets:
            self._add_sheet_view(sheet)
        self.tabs.setCurrentIndex(0)
        self.setWindowTitle(self.book.name)
        self._message_box: QtWidgets.QMessageBox | None = None
        self.formula_error = ""  # (what was wrong with the last formula refused)
        self._undo: list[tuple[list[Sheet], int, str]] = []  # (the sheets before a change, the sheet shown, the change)
        self._redo: list[tuple[list[Sheet], int, str]] = []

    # ------------------------------------------------------------------------------------------- undo
    def checkpoint(self, what: str) -> None:
        """The book as it is, kept before the change ``what`` (Undo takes it back); Redo forgets what was undone."""
        self._undo.append(([sheet.copy() for sheet in self.book.sheets], self.current_index(), what))
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()

    def _drop_checkpoint(self) -> None:
        """The change kept by the last :meth:`checkpoint` did not happen (e.g. a formula that cannot be used)."""
        if self._undo:
            self._undo.pop()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self) -> bool:
        """Undo (Ctrl+Z): the book as it was before the last change.  False if there is none."""
        return self._step(self._undo, self._redo, "Undone")

    def redo(self) -> bool:
        """Redo (Ctrl+Y): the change taken back last, again.  False if there is none."""
        return self._step(self._redo, self._undo, "Redone")

    def _step(self, source: list, target: list, done: str) -> bool:
        if not source:
            self.status.emit(f"{self.book.name}: nothing to {done.lower()[:-1]}")
            return False
        sheets, index, what = source.pop()
        target.append(([sheet.copy() for sheet in self.book.sheets], self.current_index(), what))
        self.book.sheets = sheets
        self._show_sheets(index)
        self.status.emit(f"{done}: {what}")
        return True

    def _show_sheets(self, index: int) -> None:
        """Every sheet shown again (their views made anew: Undo, Redo), the sheet ``index`` in front."""
        self.tabs.blockSignals(True)
        try:
            while self.tabs.count():
                self.tabs.removeTab(0)
            while self.stack.count():
                view = self.stack.widget(0)
                self.stack.removeWidget(view)
                view.deleteLater()
            for model in self.models:
                model.deleteLater()
            self.models = []
            for sheet in self.book.sheets:
                self._add_sheet_view(sheet)
            index = max(0, min(index, len(self.book.sheets) - 1))
            self.tabs.setCurrentIndex(index)
            self.stack.setCurrentIndex(index)
        finally:
            self.tabs.blockSignals(False)
        self.current_view().setFocus()
        self.changed.emit()

    # ------------------------------------------------------------------------------------------- sheets
    def _add_sheet_view(self, sheet: Sheet, at: int | None = None) -> SheetView:
        model = SheetModel(self, sheet)
        view = SheetView(self, model)
        view.selectionModel().selectionChanged.connect(lambda *_args: self.changed.emit())
        at = len(self.models) if at is None else at
        self.models.insert(at, model)
        self.stack.insertWidget(at, view)
        self.tabs.insertTab(at, sheet.name)
        return view

    def current_index(self) -> int:
        return max(0, self.tabs.currentIndex())

    def current_sheet(self) -> Sheet:
        return self.book.sheets[self.current_index()]

    def current_model(self) -> SheetModel:
        return self.models[self.current_index()]

    def current_view(self) -> SheetView:
        return self.stack.widget(self.current_index())

    def _sheet_shown(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self.changed.emit()

    def _sheet_moved(self, before: int, after: int) -> None:
        """A sheet's tab dragged to another place: the sheets in that order."""
        self.checkpoint(f"{self.book.sheets[before].name} moved")
        self.book.sheets.insert(after, self.book.sheets.pop(before))
        self.models.insert(after, self.models.pop(before))
        view = self.stack.widget(before)
        self.stack.removeWidget(view)
        self.stack.insertWidget(after, view)
        self.stack.setCurrentIndex(self.tabs.currentIndex())

    def add_sheet(self, at: int | None = None, sheet: Sheet | None = None, record: bool = True,
                  what: str | None = None) -> Sheet:
        """A new sheet (an X and a Y column; ``sheet``: this one, its name made free) after the others, or at ``at``;
        shown."""
        if sheet is None:
            sheet = Sheet(name=self.book.new_sheet_name())
        else:
            sheet.name = self._free_sheet_name(sheet.name)
        if record:
            self.checkpoint(what or f"{sheet.name} added")
        at = len(self.book.sheets) if at is None else at
        self.book.sheets.insert(at, sheet)
        self._add_sheet_view(sheet, at)
        self.tabs.setCurrentIndex(at)
        self.status.emit(f"{self.book.name}: {sheet.name} added")
        return sheet

    def duplicate_sheet(self, index: int | None = None) -> Sheet:
        """A copy of the sheet ``index`` (the one shown), right after it."""
        index = self.current_index() if index is None else index
        sheet = self.book.sheets[index].copy()
        sheet.name = f"{sheet.name} copy"
        return self.add_sheet(index + 1, sheet)

    def _free_sheet_name(self, name: str) -> str:
        """``name`` (shortened to :data:`SHEET_NAME_LENGTH` characters), with a number after it when a sheet has it."""
        name = name.strip() or "Sheet"
        if len(name) > SHEET_NAME_LENGTH:
            name = name[:SHEET_NAME_LENGTH - 1].rstrip() + "…"
        used = {sheet.name for sheet in self.book.sheets}
        found, number = name, 2
        while found in used:
            found, number = f"{name} {number}", number + 1
        return found

    def rename_sheet(self, index: int | None = None, name: str | None = None) -> bool:
        """Another name for the sheet ``index`` (asked; ``name``: given).  False: not renamed (empty, or the name of
        another sheet)."""
        index = self.current_index() if index is None else index
        sheet = self.book.sheets[index]
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(self, "Rename Sheet", "Name of the sheet:",
                                                      QtWidgets.QLineEdit.EchoMode.Normal, sheet.name)
            if not ok:
                return False
        name = name.strip()
        if not name or name == sheet.name:
            return False
        if any(other.name == name for other in self.book.sheets):
            self.status.emit(f"{self.book.name} already has a sheet {name}")
            return False
        self.checkpoint(f"{sheet.name} renamed {name}")
        sheet.name = name
        self.tabs.setTabText(index, name)
        self.changed.emit()
        return True

    def delete_sheet(self, index: int | None = None) -> bool:
        """The sheet ``index`` (the one shown) taken away — never the last one."""
        index = self.current_index() if index is None else index
        if len(self.book.sheets) <= 1:
            self.status.emit("A data book keeps at least one sheet")
            return False
        self.checkpoint(f"{self.book.sheets[index].name} deleted")
        sheet = self.book.sheets.pop(index)
        self.models.pop(index)
        view = self.stack.widget(index)
        self.stack.removeWidget(view)
        view.deleteLater()
        self.tabs.removeTab(index)
        self.status.emit(f"{self.book.name}: {sheet.name} deleted")
        self.changed.emit()
        return True

    def _tab_menu(self, point: QtCore.QPoint) -> None:
        index = self.tabs.tabAt(point)
        if index >= 0:
            self.tabs.setCurrentIndex(index)
        menu = QtWidgets.QMenu(self)
        menu.addAction("Add Sheet", lambda: self.add_sheet())
        if index >= 0:
            menu.addAction("Duplicate Sheet", lambda: self.duplicate_sheet(index))
            menu.addAction("Rename Sheet...", lambda: self.rename_sheet(index))
            delete = menu.addAction("Delete Sheet", lambda: self.delete_sheet(index))
            delete.setEnabled(len(self.book.sheets) > 1)
        menu.exec(self.tabs.mapToGlobal(point))
        menu.deleteLater()

    # -------------------------------------------------------------------------------------------- the book
    def rename(self, name: str) -> None:
        """Window ▸ Rename Window: the book's new name (its title)."""
        self.book.name = name
        self.setWindowTitle(name)
        self.changed.emit()

    def has_data(self) -> bool:
        return not self.book.is_empty()

    # ---------------------------------------------------------------------------------------- selection
    def selected_indexes(self) -> list[QtCore.QModelIndex]:
        view = self.current_view()
        indexes = view.selectionModel().selectedIndexes()
        if not indexes and view.currentIndex().isValid():
            indexes = [view.currentIndex()]
        return indexes

    def selected_columns(self) -> list[int]:
        """The columns with a cell selected (else the current cell's), left to right."""
        return sorted({index.column() for index in self.selected_indexes()})

    def whole_columns(self) -> bool:
        """Whole columns are selected (their headers clicked)."""
        selection = self.current_view().selectionModel()
        return bool(selection.selectedColumns())

    def selected_rows(self) -> list[int]:
        """The rows of values (from 0) with a cell selected."""
        return sorted({index.row() - HEADERS for index in self.selected_indexes() if index.row() >= HEADERS})

    def selected_row_range(self) -> tuple[int, int] | None:
        """(first, last) row of values selected (from 0) — None: every row (whole columns, or only the rows above the
        values chosen)."""
        if self.whole_columns():
            return None
        rows = self.selected_rows()
        return (rows[0], rows[-1]) if len(rows) > 1 else None

    def _bounds(self) -> tuple[int, int, int, int] | None:
        """(first row, last row, first column, last column) of the cells selected (rows of the model)."""
        indexes = self.selected_indexes()
        if not indexes:
            return None
        rows = [i.row() for i in indexes]
        columns = [i.column() for i in indexes]
        return min(rows), max(rows), min(columns), max(columns)

    def selection_rect(self) -> tuple[int, int, int, int] | None:
        """The cells selected as a rectangle of the sheet's look (:class:`.databook.SheetLook`: top row, left column,
        bottom row, right column — the rows of the values from 0, those above them −4 … −1)."""
        bounds = self._bounds()
        if bounds is None:
            return None
        first, last, left, right = bounds
        return first - HEADERS, left, last - HEADERS, right

    # ---------------------------------------------------------------------------------- the cells' look
    def _confirm(self, text: str) -> bool:
        answer = QtWidgets.QMessageBox.question(self, "Data book", text)
        return answer == QtWidgets.QMessageBox.StandardButton.Yes

    def _value_at(self, row: int, col: int):
        """What the cell (``row`` of the look, ``col``) holds: a value, a name, a formula (None or "": nothing)."""
        column = self.current_sheet().columns[col]
        if row >= 0:
            return column.cell(row)
        return column.formula if row + HEADERS == FORMULA else getattr(column, ATTRIBUTES[row + HEADERS])

    def _clear_at(self, row: int, col: int) -> None:
        column = self.current_sheet().columns[col]
        if row >= 0:
            column.set_cell(row, None)
        elif row + HEADERS == FORMULA:
            column.formula = ""
        else:
            setattr(column, ATTRIBUTES[row + HEADERS], "")

    def merge_cells(self) -> bool | None:
        """Merge Cells (Ctrl+R): the cells selected shown as one cell — the value of the first one kept, those of the
        others given up (asked first) —; cells already merged among them: split again.  True merged, False split,
        None: nothing done."""
        rect, sheet = self.selection_rect(), self.current_sheet()
        if rect is None:
            return None
        if sheet.look.merges_in(rect):
            self.checkpoint("cells split")
            sheet.look.unmerge(rect)
            self.current_view().apply_spans()
            self.status.emit("Merge Cells: the merged cells split again")
            self.changed.emit()
            return False
        top, left, bottom, right = rect
        if top == bottom and left == right:
            self.status.emit("Merge Cells: select two cells or more")
            return None
        others = [(r, c) for r in range(top, bottom + 1) for c in range(left, right + 1)
                  if (r, c) != (top, left) and self._value_at(r, c) not in (None, "")]
        if others and not self._confirm(f"Merging keeps the value of the first cell only: {len(others)} other "
                                        f"cell{'s' if len(others) != 1 else ''} will be emptied.  Merge them?"):
            return None
        self.checkpoint("cells merged")
        for r, c in others:
            self._clear_at(r, c)
        sheet.look.merge(rect)
        self.current_view().apply_spans()
        self._recalculate(self.current_model(), f"Merge Cells: {bottom - top + 1} × {right - left + 1} cells merged")
        return True

    def set_borders(self, kind: str) -> bool:
        """Borders (``kind``: a key of :data:`.databook.BORDERS`) of the cells selected: Clear Borders leaves their
        lines out, the others draw those lines again (every line at first: All Borders)."""
        rect = self.selection_rect()
        if rect is None:
            return False
        self.checkpoint(BORDERS[kind])
        self.current_sheet().look.set_borders(kind, rect)
        self.current_view().viewport().update()
        self.status.emit(f"{BORDERS[kind]}: {rect[2] - rect[0] + 1} × {rect[3] - rect[1] + 1} cells")
        self.changed.emit()
        return True

    def fill_cells(self, colour: str | None) -> bool:
        """Fill Colour: the cells selected filled with ``colour`` ("#rrggbb"; None: No Fill)."""
        rect = self.selection_rect()
        if rect is None:
            return False
        self.checkpoint("No Fill" if colour is None else "Fill Colour")
        self.current_sheet().look.set_fill(rect, colour)
        model = self.current_model()
        top, left, bottom, right = rect
        model.dataChanged.emit(model.index(top + HEADERS, left), model.index(bottom + HEADERS, right))
        self.changed.emit()
        return True

    def sort(self, kind: str) -> bool:
        """Sort (``kind``: a key of :data:`.databook.SORTS`): the worksheet's rows by the column selected (the first
        one), going up or down — every column moved with them —; each column selected alone; the rows selected of the
        columns selected, by the first of them (the current cell's, if it is one); or Custom Sort (:class:`SortDialog`).
        Numbers before texts going up, texts before numbers going down, empty cells last.  The formula columns are
        computed again after; sorted alone, they are left as they are.  False: nothing sorted."""
        if kind == "custom":
            return self.custom_sort()
        sheet, model = self.current_sheet(), self.current_model()
        columns = [c for c in self.selected_columns() if c < len(sheet.columns)]
        descending = kind.endswith("_down")
        if not columns or not sheet.used_rows():
            self.status.emit(f"{SORTS[kind]}: select the column to sort by (a sheet holding values)")
            return False
        if kind.startswith("columns"):
            alone = [c for c in columns if not sheet.columns[c].formula]
            if not alone:
                self.status.emit(f"{SORTS[kind]}: the columns selected are computed by their formulas")
                return False
            self.checkpoint(SORTS[kind])
            for index in alone:
                sheet.sort_column(index, descending, self.selected_row_range())
            skipped = [sheet.columns[c].name for c in columns if c not in alone]
            self._recalculate(model, f"{SORTS[kind]}: " + ", ".join(sheet.columns[c].name for c in alone)
                              + (f" ({', '.join(skipped)}: computed by a formula, left as it is)" if skipped else ""))
            return True
        if kind.startswith("range"):
            rows = self.selected_row_range()
            if rows is None:
                self.status.emit(f"{SORTS[kind]}: select the cells of two rows or more")
                return False
            current = self.current_view().currentIndex().column()
            by = current if current in columns else columns[0]
            self.checkpoint(SORTS[kind])
            sheet.sort_rows([(by, descending)], rows, columns)
            self._recalculate(model, f"{SORTS[kind]}: rows {rows[0] + 1} to {rows[1] + 1} by {sheet.columns[by].name}")
            return True
        by = columns[0]
        self.checkpoint(SORTS[kind])
        sheet.sort_rows([(by, descending)])
        self._recalculate(model, f"{SORTS[kind]}: by {sheet.columns[by].name}")
        return True

    def choose_fill_colour(self) -> bool:
        """Choose Fill Colour: a colour chosen in the colour window fills the cells selected — and is the one Fill
        Colour gives from then on (kept for the next start)."""
        dialog = colour_dialog(QtGui.QColor(fill_colour()), self, "Fill Colour")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            colour = dialog.selectedColor().name()
        finally:
            dialog.deleteLater()
        QtCore.QSettings().setValue(FILL_KEY, colour)
        return self.fill_cells(colour)

    def custom_sort(self) -> bool:
        """Custom Sort: the rows ordered by up to three columns, each going up or down (:class:`SortDialog`)."""
        sheet = self.current_sheet()
        if not sheet.used_rows():
            self.status.emit("Custom Sort: the sheet holds no values yet")
            return False
        dialog = SortDialog(sheet, self.selected_columns(), self.selected_row_range(), self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            keys, rows, columns = dialog.chosen()
        finally:
            dialog.deleteLater()
        self.checkpoint("Custom Sort")
        sheet.sort_rows(keys, rows, columns)
        self._recalculate(self.current_model(), "Custom Sort: by " + ", ".join(
            f"{sheet.columns[c].name} ({'descending' if down else 'ascending'})" for c, down in keys))
        return True

    # ------------------------------------------------------------------------------------------- editing
    def edit_cell(self, model: SheetModel, row: int, col: int, text: str) -> bool:
        """A cell typed in (``row``: of the model; the rows above the values too)."""
        sheet = model.sheet
        if col >= len(sheet.columns):
            return False
        column = sheet.columns[col]
        if row == FORMULA:
            return text.strip() == column.formula or self.set_formula(col, text, model)
        if row < HEADERS:
            if getattr(column, ATTRIBUTES[row]) == text.strip():
                return True
            self.checkpoint(f"{column.name}: {HEADER_ROWS[row]} typed")
            setattr(column, ATTRIBUTES[row], text.strip())
            model.refresh()
            self.changed.emit()
            return True
        value = parse_cell(text)
        if value == column.cell(row - HEADERS) and type(value) is type(column.cell(row - HEADERS)):
            return True  # (nothing changed: nothing to undo)
        self.checkpoint(f"{column.name}{row - HEADERS + 1} typed")
        note = ""
        if column.formula and value != column.cell(row - HEADERS):
            column.formula = ""
            note = f"{column.name}: its formula taken away (a value typed in it)"
        column.set_cell(row - HEADERS, value)
        if row - HEADERS >= sheet.rows - 1 and value is not None:  # (a row free below the last value)
            sheet.ensure_rows(row - HEADERS + 2)
        self._recalculate(model, note)
        return True

    def _recalculate(self, model: SheetModel, note: str = "") -> None:
        """The formula columns of the sheet computed again, the view following; what went wrong in the status bar."""
        errors = book_formulas.recalculate(model.sheet)
        model.refresh()
        messages = [note] if note else []
        messages += [f"{name}: {error}" for name, error in errors.items()]
        if messages:
            self.status.emit("; ".join(messages))
        self.changed.emit()

    def set_formula(self, col: int, text: str, model: SheetModel | None = None, tell: bool = True) -> bool:
        """The formula ``text`` for column ``col`` of the sheet shown (empty: taken away).  False if it cannot be used
        (said in the status bar, and in a message when ``tell``)."""
        model = model or self.current_model()
        self.checkpoint(f"{model.sheet.columns[col].name} = {text.strip()}" if text.strip()
                        else f"{model.sheet.columns[col].name}: formula taken away")
        try:
            done = book_formulas.set_formula(model.sheet, col, text)
        except FormulaError as exc:
            self._drop_checkpoint()
            message = f"{model.sheet.columns[col].name} = {text.strip()}: {exc}"
            self.status.emit(message)
            if tell:
                self._tell(message)
            self.formula_error = str(exc)
            return False
        model.refresh()
        if done:
            self.status.emit(done)
        self.changed.emit()
        return True

    def _tell(self, text: str) -> None:
        """A message that does not stop the program (the formula typed in a cell cannot be used)."""
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Information, "Data book", text,
                                    QtWidgets.QMessageBox.StandardButton.Ok, self)
        box.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setWindowModality(QtCore.Qt.WindowModality.NonModal)
        self._message_box = box
        box.show()

    def clear_cells(self) -> None:
        """Delete: the cells selected emptied (above the values: the names, units, comments, formulas)."""
        model, sheet = self.current_model(), self.current_sheet()
        self.checkpoint("cells cleared")
        notes = []
        for index in self.selected_indexes():
            row, col = index.row(), index.column()
            if col >= len(sheet.columns):
                continue
            column = sheet.columns[col]
            if row == FORMULA:
                column.formula = ""
            elif row < HEADERS:
                setattr(column, ATTRIBUTES[row], "")
            else:
                if column.formula and column.cell(row - HEADERS) is not None:
                    column.formula = ""
                    notes.append(f"{column.name}: its formula taken away (values cleared)")
                column.set_cell(row - HEADERS, None)
        self._recalculate(model, "; ".join(dict.fromkeys(notes)))

    def copy(self) -> str:
        """Ctrl+C: the cells selected as tab-separated text (a spreadsheet pastes them); whole columns: their values
        with a first line of their names ("Bias (V)") when they have some."""
        bounds = self._bounds()
        if bounds is None:
            return ""
        top, bottom, left, right = bounds
        sheet = self.current_sheet()
        chosen = {(i.row(), i.column()) for i in self.selected_indexes()}
        columns = range(left, right + 1)
        lines: list[list] = []
        if self.whole_columns():
            titled = [sheet.columns[c] for c in columns]
            if any(c.long_name or c.units for c in titled):
                lines.append([f"{c.title()} ({c.units})" if c.units else c.title() for c in titled])
            top, bottom = HEADERS, HEADERS + max((c.length() for c in titled), default=0) - 1
        for row in range(top, bottom + 1):
            line = []
            for col in columns:
                column = sheet.columns[col]
                if not self.whole_columns() and (row, col) not in chosen:
                    line.append(None)
                elif row == FORMULA:
                    line.append(column.formula or None)
                elif row < HEADERS:
                    line.append(getattr(column, ATTRIBUTES[row]) or None)
                else:
                    line.append(column.cell(row - HEADERS))
            lines.append(line)
        text = table_text(lines)
        QtWidgets.QApplication.clipboard().setText(text)
        count = sum(1 for line in lines for value in line if value is not None)
        self.status.emit(f"Copied {count} cell{'s' if count != 1 else ''} to the clipboard")
        return text

    def cut(self) -> str:
        """Ctrl+X: the cells selected copied, then emptied."""
        text = self.copy()
        if text:
            self.clear_cells()
        return text

    def paste(self, text: str | None = None) -> bool:
        """Ctrl+V: the cells of the clipboard (``text``: given) from the current cell on — more rows and columns when
        they need them; a first line of names above numbers pasted at the first row: the long names and units of
        the columns ("Bias (V)")."""
        text = QtWidgets.QApplication.clipboard().text() if text is None else text
        rows = parse_table(text)
        if not rows or not any(value is not None for row in rows for value in row):
            self.status.emit("Nothing to paste: copy cells first (from this book, a spreadsheet or a text)")
            return False
        view, model, sheet = self.current_view(), self.current_model(), self.current_sheet()
        self.checkpoint("cells pasted")
        bounds = self._bounds()
        top, left = (bounds[0], bounds[2]) if bounds is not None else (HEADERS, 0)
        if top < HEADERS:  # (pasted on the rows above the values: from the first row of values)
            top = HEADERS
        names, rows = split_header(rows) if top == HEADERS else (None, rows)
        width = max(len(row) for row in rows) if rows else len(names or [])
        needed = left + max(width, len(names or [])) - len(sheet.columns)
        if needed > 0:
            model.insert_columns(len(sheet.columns), needed)
        notes = []
        for k, name in enumerate(names or []):
            if name:
                column = sheet.columns[left + k]
                column.long_name, column.units = header_parts(name)
        for r, row in enumerate(rows):
            for k, value in enumerate(row):
                column = sheet.columns[left + k]
                if column.formula:
                    column.formula = ""
                    notes.append(f"{column.name}: its formula taken away (values pasted)")
                column.set_cell(top - HEADERS + r, value)
        sheet.ensure_rows(top - HEADERS + len(rows) + 1)
        self._recalculate(model, "; ".join(dict.fromkeys(notes)))
        last = top + len(rows) - 1
        selection = QtCore.QItemSelection(model.index(top, left), model.index(max(top, last), left + width - 1))
        view.selectionModel().select(selection, QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        cells = sum(1 for row in rows for value in row if value is not None)
        self.status.emit(f"Pasted {cells} cell{'s' if cells != 1 else ''}"
                         + (" and the names of the columns" if names else "") + (f" — {notes[0]}" if notes else ""))
        return True

    # ------------------------------------------------------------------------------------------- columns
    def set_designation(self, designation: str, columns: list[int] | None = None) -> None:
        """Set As: the role of the columns selected in plots (X, Y, Z, X error, Y error, Label, Disregard)."""
        sheet = self.current_sheet()
        self.checkpoint(f"Set As {DESIGNATIONS[designation][1]}")
        for col in self.selected_columns() if columns is None else columns:
            if 0 <= col < len(sheet.columns):
                sheet.columns[col].designation = designation
        self.current_model().refresh()
        self.changed.emit()

    def add_column(self, designation: str = "y") -> Column:
        """Add Column: a new Y column after the others."""
        model = self.current_model()
        self.checkpoint("column added")
        model.insert_columns(len(model.sheet.columns), 1, designation)
        column = model.sheet.columns[-1]
        self.current_view().selectColumn(len(model.sheet.columns) - 1)
        self.changed.emit()
        return column

    def insert_column(self) -> Column:
        """Insert Column: a new Y column before the first column selected."""
        model = self.current_model()
        self.checkpoint("column inserted")
        at = (self.selected_columns() or [0])[0]
        model.insert_columns(at, 1)
        self.current_view().selectColumn(at)
        self.changed.emit()
        return model.sheet.columns[at]

    def delete_columns(self, columns: list[int] | None = None) -> int:
        """Delete Column: the columns selected taken away (a sheet keeps one at least); formulas that used them say so
        in the status bar."""
        model = self.current_model()
        columns = self.selected_columns() if columns is None else columns
        if len(columns) >= len(model.sheet.columns):
            columns = columns[1:] if len(columns) > 1 else []
        if not columns:
            self.status.emit("A sheet keeps at least one column")
            return 0
        self.checkpoint("columns deleted")
        gone = model.remove_columns(columns)
        self._recalculate(model, f"Deleted column{'s' if len(gone) > 1 else ''} {', '.join(c.name for c in gone)}")
        return len(gone)

    def fill_column(self, kind: str, columns: list[int] | None = None) -> None:
        """Fill Column With: "rows" the row numbers 1, 2, …, "uniform" / "normal" random numbers — as many rows as
        the sheet's values (every row shown when it holds none)."""
        model, sheet = self.current_model(), self.current_sheet()
        self.checkpoint("column filled")
        for col in self.selected_columns() if columns is None else columns:
            column = sheet.columns[col]
            others = [c.length() for c in sheet.columns if c is not column]
            rows = max(others, default=0) or sheet.rows
            rng = np.random.default_rng()
            values = {"rows": np.arange(1, rows + 1, dtype=float), "uniform": rng.random(rows),
                      "normal": rng.standard_normal(rows)}[kind]
            column.formula = ""
            column.set_numbers(values)
            sheet.ensure_rows(rows)
        self._recalculate(model)

    def column_properties(self, col: int | None = None) -> bool:
        """The properties of column ``col`` (the first selected): long name, units, comments, role, formula.  True if
        changed."""
        sheet = self.current_sheet()
        col = (self.selected_columns() or [0])[0] if col is None else col
        if not 0 <= col < len(sheet.columns):
            return False
        dialog = ColumnPropertiesDialog(sheet.columns[col], self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            values = dialog.values()
        finally:
            dialog.deleteLater()
        return self.apply_properties(col, **values)

    def apply_properties(self, col: int, long_name: str, units: str, comments: str, designation: str,
                         formula: str) -> bool:
        """Column ``col`` given these properties (its formula last: False if it cannot be used)."""
        column = self.current_sheet().columns[col]
        self.checkpoint(f"{column.name}: properties")
        column.long_name, column.units, column.comments = long_name.strip(), units.strip(), comments.strip()
        if designation in DESIGNATIONS:
            column.designation = designation
        self.current_model().refresh()
        ok = True
        if formula.strip() != column.formula:
            kept = self._undo.pop()  # (one change for Undo: the properties with their formula)
            ok = self.set_formula(col, formula)
            if ok:
                self._undo[-1] = kept
            else:
                self._undo.append(kept)
        self.changed.emit()
        return ok

    def column_values_dialog(self, col: int | None = None) -> bool:
        """Set Column Values: the formula of column ``col`` (the first selected), with the names and functions it can
        use.  True if set."""
        sheet = self.current_sheet()
        col = (self.selected_columns() or [0])[0] if col is None else col
        if not 0 <= col < len(sheet.columns):
            return False
        dialog = ColumnValuesDialog(sheet, col, self)
        try:
            return dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()

    # ---------------------------------------------------------------------------------------------- rows
    def insert_rows(self) -> int:
        """Insert Rows: as many empty rows as rows are selected, before the first — the new rows selected."""
        rows = self.selected_rows()
        if not rows:
            return 0
        model = self.current_model()
        self.checkpoint("rows inserted")
        model.insert_rows(rows[0], len(rows))
        self._recalculate(model)
        self.current_view().selectionModel().select(
            QtCore.QItemSelection(model.index(HEADERS + rows[0], 0),
                                  model.index(HEADERS + rows[0] + len(rows) - 1, model.columnCount() - 1)),
            QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
        return len(rows)

    def delete_rows(self) -> int:
        """Delete Rows: the rows selected taken away, those below moving up."""
        self.checkpoint("rows deleted")
        gone = self.current_model().remove_rows(self.selected_rows())
        if not gone:
            self._drop_checkpoint()
        self._recalculate(self.current_model(), f"Deleted {gone} row{'s' if gone != 1 else ''}" if gone else "")
        return gone

    def add_rows(self, count: int = ADD_ROWS) -> None:
        """Add Rows: ``count`` empty rows at the end."""
        model = self.current_model()
        self.checkpoint("rows added")
        model.sheet.ensure_rows(model.sheet.rows + count)
        model.refresh()
        self.changed.emit()

    # ---------------------------------------------------------------------------------------------- plots
    def can_plot(self) -> bool:
        return self.current_sheet().used_rows() > 0

    def plot(self, pairs: list[tuple[int, int]] | None = None, rows: tuple[int, int] | None = None,
             ask: bool = True, kind: str = "lines", layout: tuple[int, int, bool] | None = None) -> list:
        """A plot of the sheet shown (``kind``: a key of :data:`ALL_PLOTS` — line, scatter, line + symbol, columns,
        Double-Y, waterfalls, stacked lines, panels, histograms): the curves of ``pairs`` (:func:`.databook.plot_pairs`;
        by default those of the columns and rows selected) opened as windows of curves, every curve shown, a Y error
        column as error bars, the look of the kind of plot (:func:`plot_state`); in panels (``layout``: rows, columns,
        stacked — by default the kind's, Stack: asked, :class:`StackDialog`), a window of panels.  Histograms count
        the Y columns of ``pairs`` (:meth:`plot_histogram`).  With no Y column among them, the window that chooses the
        columns (``ask``).  The datasets opened."""
        if kind in HISTOGRAM_KINDS:
            return self.plot_histogram(kind, None if pairs is None else [y for _x, y in pairs], rows, ask)
        sheet = self.current_sheet()
        name = ALL_PLOTS.get(kind, "Plot")
        if pairs is None:
            pairs = plot_pairs(sheet, self.selected_columns())
            rows = self.selected_row_range()
        if not pairs:
            if ask:
                return self.plot_dialog(kind)
            self.status.emit(f"{name}: select the Y columns to plot (or a Y column and its X)")
            return []
        if kind == "double_y" and len(pairs) < 2:
            self.status.emit("Double-Y: select two Y columns or more (the first against the left axis, the others "
                             "against the right one)")
            return []
        datasets = curves(self.book.name, sheet, pairs, rows)
        if not datasets:
            self.status.emit(f"{name}: the columns chosen hold no numbers (rows with an X value)")
            return []
        if kind in PANEL_KINDS:
            layout = layout or self.panel_layout_for(kind, max(len(d.channels) for d in datasets))
            if layout is None:
                return []
            datasets = [with_panels(dataset, *layout) for dataset in datasets]
        for dataset in datasets:
            self.open_with_state.emit(dataset, plot_state(dataset, kind))
        count = sum(len(d.channels) for d in datasets)
        bars = sum(1 for d in datasets for c in d.channels if ERRORS_META in c.meta)
        what = "Plotted" if kind in PLOT_KINDS else f"{name}:"
        self.status.emit(f"{what} {count} curve{'s' if count != 1 else ''} of {self.book.name} ▸ {sheet.name}"
                         + (f" in {layout[0]} × {layout[1]} panels" if kind in PANEL_KINDS else "")
                         + (f" with error bars ({bars})" if bars else "")
                         + (f" in {len(datasets)} windows (X in different units)" if len(datasets) > 1 else ""))
        return datasets

    def panel_layout_for(self, kind: str, count: int) -> tuple[int, int, bool] | None:
        """(rows, columns, stacked) of the panels of ``kind`` (:data:`PANEL_KINDS`) for ``count`` curves; Stack:
        chosen (:class:`StackDialog`), None if cancelled."""
        _name, rows, columns, stacked = PANEL_KINDS[kind]
        if rows:
            return rows, columns, stacked
        dialog = StackDialog(count, self)
        try:
            return dialog.layout_chosen() if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted else None
        finally:
            dialog.deleteLater()

    def plot_histogram(self, kind: str = "histogram", columns: list[int] | None = None,
                       rows: tuple[int, int] | None = None, ask: bool = True) -> list:
        """A histogram plot ``kind`` (:data:`.book_histograms.HISTOGRAM_KINDS`) of the ``columns`` (default: those
        selected that hold numbers, their rows selected), opened as a window of curves drawn as the kind says
        (:func:`plot_state`); the Multi-Panel Histogram: a panel per column, stacked.  With no column, the window that
        chooses the columns (``ask``).  The datasets opened."""
        sheet = self.current_sheet()
        name = HISTOGRAM_KINDS[kind]
        if columns is None:
            columns = self._numeric_columns(None)
            plotted = [k for k in columns if sheet.columns[k].designation in PLOTTED]
            columns = plotted or columns  # (the Y columns selected — an X column only when no other is)
            rows = self.selected_row_range()
        if not columns:
            if ask:
                return self.plot_dialog(kind)
            self.status.emit(f"{name}: select the columns of values to count")
            return []
        try:
            datasets = histogram_datasets(self.book.name, sheet, columns, kind, rows)
        except ValueError as exc:
            self.status.emit(f"{name}: {exc}")
            return []
        if kind == "histogram_panels":
            datasets = [with_panels(d, min(len(d.channels), MAX_PANELS), 1, stacked=True) for d in datasets]
        for dataset in datasets:
            self.open_with_state.emit(dataset, plot_state(dataset, kind))
        counted = len({c.meta.get("Column") for d in datasets for c in d.channels})
        self.status.emit(f"{name} of {counted} column{'s' if counted != 1 else ''} of {self.book.name} ▸ {sheet.name} "
                         f"({datasets[0].info.get('Bins', '')})"
                         + (f" in {len(datasets)} windows (different units)" if len(datasets) > 1 else ""))
        return datasets

    def plot_dialog(self, kind: str = "lines") -> list:
        """Choose the columns to plot: X (or the row numbers), the Y columns, the rows, the kind of plot
        (:class:`PlotColumnsDialog`)."""
        sheet = self.current_sheet()
        if not sheet.used_rows():
            self.status.emit("Plot: the sheet holds no numbers yet")
            return []
        dialog = PlotColumnsDialog(sheet, self.selected_columns(), self, kind)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            pairs, rows, kind = dialog.chosen()
        finally:
            dialog.deleteLater()
        return self.plot(pairs, rows, ask=False, kind=kind)

    # ---------------------------------------------------------------------------------------- statistics
    def _numeric_columns(self, columns: list[int] | None) -> list[int]:
        sheet = self.current_sheet()
        chosen = self.selected_columns() if columns is None else columns
        return [k for k in chosen if 0 <= k < len(sheet.columns) and sheet.columns[k].designation != "label"
                and np.isfinite(sheet.columns[k].numbers()).any()]

    def statistics_on_columns(self, columns: list[int] | None = None) -> Sheet | None:
        """Statistics on Columns: a new sheet after the one shown, a row of statistics for each column selected (N,
        missing, mean, SD, SE, minimum, median, maximum, range, sum: :func:`.book_statistics.column_statistics`)."""
        sheet = self.current_sheet()
        columns = self._numeric_columns(columns)
        if not columns:
            self.status.emit("Statistics on Columns: select the columns of numbers first")
            return None
        result = book_statistics.column_statistics(sheet, columns, f"Statistics of {sheet.name}")
        added = self.add_sheet(self.current_index() + 1, result, what="Statistics on Columns")
        self.status.emit(f"Statistics of {len(columns)} column{'s' if len(columns) != 1 else ''} of {sheet.name} in "
                         f"{added.name}")
        return added

    def statistics_on_rows(self, columns: list[int] | None = None) -> list[Column]:
        """Statistics on Rows: columns after the others — the mean, SD (a Y error column: the mean plotted with its error
        bars), SE, minimum, maximum and number of values of each row of the columns selected —, as formulas that
        follow their values (:func:`.book_statistics.row_statistics`)."""
        model, sheet = self.current_model(), self.current_sheet()
        columns = self._numeric_columns(columns)
        if len(columns) < 2:
            self.status.emit("Statistics on Rows: select two columns of numbers or more")
            return []
        names = [sheet.columns[k].name for k in columns]
        self.checkpoint("Statistics on Rows")
        added = []
        for long_name, formula, role in book_statistics.row_statistics(names):
            model.insert_columns(len(sheet.columns), 1, role)
            column = sheet.columns[-1]
            column.long_name = long_name
            column.comments = f"rows of {', '.join(names)}"
            book_formulas.set_formula(sheet, len(sheet.columns) - 1, formula)
            added.append(column)
        model.refresh()
        self.current_view().selectColumn(len(sheet.columns) - len(added))
        self.status.emit(f"Statistics on Rows of {', '.join(names)}: columns {', '.join(c.name for c in added)} "
                         "(formulas: they follow the values)")
        self.changed.emit()
        return added

    # ------------------------------------------------------------------------------------------- files
    def _folder(self) -> str:
        return QtCore.QSettings().value(FOLDER_KEY, str(Path.home()))

    def receive_sheets(self, sheets: list[Sheet], what: str) -> list[Sheet]:
        """``sheets`` added to the book after the others (the first one in place of the only sheet when that is empty:
        a new book), the last one shown — one change for Undo."""
        if not sheets:
            return []
        self.checkpoint(what)
        made = []
        if len(self.book.sheets) == 1 and self.book.is_empty():  # (a new book: its empty sheet replaced)
            first = sheets[0]
            if len(first.name) > SHEET_NAME_LENGTH:
                first.name = first.name[:SHEET_NAME_LENGTH - 1].rstrip() + "…"
            self.book.sheets[0] = first
            self._show_sheets(0)
            made.append(first)
            sheets = sheets[1:]
        for sheet in sheets:
            made.append(self.add_sheet(sheet=sheet, record=False))
        self.changed.emit()
        return made

    def import_files(self, paths: list[str | Path] | None = None) -> list[Sheet]:
        """Import Text Files: each file of numbers in columns (CSV, tab- or space-separated, .txt, .dat…) as a sheet named
        after it — the separator, decimal mark, names and units found as the generic text reader finds them, the first
        column X; asked when ``paths`` is None.  The sheets made."""
        if paths is None:
            chosen, _ = QtWidgets.QFileDialog.getOpenFileNames(
                self, "Import Text Files", self._folder(),
                "Text files (*.csv *.txt *.dat *.tsv *.asc *.xy);;All files (*)")
            if not chosen:
                return []
            paths = chosen
        sheets, errors = [], []
        for path in (Path(p) for p in paths):
            try:
                table = read_table(path.read_bytes())
            except (ReaderError, OSError) as exc:
                errors.append(f"{path.name}: {exc}")
                continue
            rows = [[None if np.isnan(v) else float(v) for v in row] for row in table.values]
            width = table.values.shape[1]
            sheet = sheet_from_columns(path.stem, table.names, rows, (0,) if width >= 2 else (), table.units)
            sheet.columns[0].comments = sheet.columns[0].comments or f"from {path.name}"
            sheets.append(sheet)
        if paths:
            QtCore.QSettings().setValue(FOLDER_KEY, str(Path(paths[0]).parent))
        made = self.receive_sheets(sheets, f"{len(sheets)} file{'s' if len(sheets) != 1 else ''} imported")
        message = f"Imported {len(made)} file{'s' if len(made) != 1 else ''} into {self.book.name}" if made else ""
        if errors:
            message = (message + "; " if message else "") + "not imported: " + "; ".join(errors)
            self._tell("Not imported:\n" + "\n".join(errors))
        self.status.emit(message)
        return made

    def export_sheet(self, path: str | Path | None = None) -> Path | None:
        """Export Sheet as Text: the sheet shown as a CSV file (commas) or a text file (.txt, .dat, .tsv: tabs) — a line
        of the columns' names and units, then the values with every digit (UTF-8); asked when ``path`` is None."""
        sheet = self.current_sheet()
        if path is None:
            start = str(Path(self._folder()) / f"{sheet.name}.csv")
            chosen, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Export Sheet as Text", start,
                "CSV, separated by commas (*.csv);;Text, separated by tabs (*.txt *.dat *.tsv)")
            if not chosen:
                return None
            path = chosen
        path = Path(path)
        delimiter = "\t" if path.suffix.lower() in (".txt", ".dat", ".tsv") else ","
        try:
            path.write_text(sheet_text(sheet, delimiter), encoding="utf-8")
        except OSError as exc:
            self.status.emit(f"Export Sheet as Text: {exc}")
            self._tell(f"The sheet could not be written:\n{exc}")
            return None
        QtCore.QSettings().setValue(FOLDER_KEY, str(path.parent))
        self.status.emit(f"{sheet.name} written to {path.name} ({sheet.used_rows()} rows, {len(sheet.columns)} columns)")
        return path

    # ----------------------------------------------------------------------------------------------- menu
    def menu(self) -> QtWidgets.QMenu:
        """The menu of the cells and headers (right click)."""
        menu = QtWidgets.QMenu(self)
        sheet = self.current_sheet()
        columns = [c for c in self.selected_columns() if c < len(sheet.columns)]
        plots = QtWidgets.QMenu("Plot", menu)  # (a parent: PySide's addMenu("title") would be deleted at once)
        for key, text in PLOT_ACTIONS.items():
            plots.addAction(text, lambda *_args, k=key: self.plot(kind=k))
        for kinds, title in PLOT_GROUPS[1:]:
            group = QtWidgets.QMenu(title, plots)
            for key, text in kinds.items():
                group.addAction(text + ("..." if key == "panels_stack" else ""),
                                lambda *_args, k=key: self.plot(kind=k))
            plots.addMenu(group)
        plots.addSeparator()
        plots.addAction("Choose Columns to Plot...", lambda: self.plot_dialog())
        menu.addMenu(plots)
        statistics = [menu.addAction("Statistics on Columns", lambda: self.statistics_on_columns()),
                      menu.addAction("Statistics on Rows", lambda: self.statistics_on_rows())]
        sorting = QtWidgets.QMenu("Sort", menu)
        for key, text in SORTS.items():
            sorting.addAction(text + ("..." if key == "custom" else ""), lambda *_args, k=key: self.sort(k))
        menu.addMenu(sorting)
        menu.addSeparator()
        merge = menu.addAction("Merge Cells", lambda: self.merge_cells())
        merge.setShortcut(SheetView.MERGE_KEY)
        borders = QtWidgets.QMenu("Borders", menu)
        for key, text in BORDERS.items():
            borders.addAction(text, lambda *_args, k=key: self.set_borders(k))
        fill = QtWidgets.QMenu("Fill Colour", menu)
        for name, colour in FILL_COLOURS.items():
            fill.addAction(colour_swatch(colour), name, lambda *_args, c=colour: self.fill_cells(c))
        fill.addSeparator()
        fill.addAction("Choose Fill Colour...", lambda: self.choose_fill_colour())
        fill.addAction("No Fill", lambda: self.fill_cells(None))
        menu.addMenu(borders)
        menu.addMenu(fill)
        menu.addSeparator()
        roles = QtWidgets.QMenu("Set As", menu)
        current = {sheet.columns[c].designation for c in columns}
        for key, (_short, name) in DESIGNATIONS.items():
            action = roles.addAction(name, lambda *_args, k=key: self.set_designation(k))
            action.setCheckable(True)
            action.setChecked(current == {key})
        fill = QtWidgets.QMenu("Fill Column With", menu)
        fill.addAction("Row Numbers", lambda: self.fill_column("rows"))
        fill.addAction("Uniform Random Numbers", lambda: self.fill_column("uniform"))
        fill.addAction("Normal Random Numbers", lambda: self.fill_column("normal"))
        for_columns = [*statistics, menu.addMenu(roles),
                       menu.addAction("Set Column Values...", lambda: self.column_values_dialog()),
                       menu.addMenu(fill), menu.addAction("Column Properties...", lambda: self.column_properties())]
        menu.addSeparator()
        menu.addAction("Add Column", lambda: self.add_column())
        menu.addAction("Insert Column", lambda: self.insert_column())
        for_columns.append(menu.addAction("Delete Column", lambda: self.delete_columns()))
        for action in for_columns:
            action.setEnabled(bool(columns))
        menu.addSeparator()
        rows = bool(self.selected_rows())
        for text, slot, enabled in (("Insert Rows", self.insert_rows, rows), ("Delete Rows", self.delete_rows, rows),
                                    (f"Add {ADD_ROWS} Rows", self.add_rows, True)):
            menu.addAction(text, lambda s=slot: s()).setEnabled(enabled)
        menu.addSeparator()
        for text, slot, key, enabled in (
                ("Undo", self.undo, QtGui.QKeySequence.StandardKey.Undo, self.can_undo()),
                ("Redo", self.redo, QtGui.QKeySequence.StandardKey.Redo, self.can_redo()),
                (None, None, None, True),
                ("Copy", self.copy, QtGui.QKeySequence.StandardKey.Copy, True),
                ("Cut", self.cut, QtGui.QKeySequence.StandardKey.Cut, True),
                ("Paste", self.paste, QtGui.QKeySequence.StandardKey.Paste, True),
                ("Clear", self.clear_cells, None, True),
                (None, None, None, True),
                ("Import Text Files...", self.import_files, None, True),
                ("Export Sheet as Text...", self.export_sheet, None, True)):
            if text is None:
                menu.addSeparator()
                continue
            action = menu.addAction(text, lambda s=slot: s())
            action.setEnabled(enabled)
            if key is not None:
                action.setShortcut(QtGui.QKeySequence(key))
                action.setShortcutVisibleInContextMenu(True)
        return menu

    def show_menu(self, position: QtCore.QPoint) -> None:
        menu = self.menu()
        try:
            menu.exec(position)
        finally:
            menu.deleteLater()

    # --------------------------------------------------------------------------------------------- state
    def view_state(self) -> dict:
        """The sheet shown (sessions)."""
        return {"sheet": self.current_index()}

    def apply_view_state(self, state: dict) -> None:
        index = state.get("sheet", 0) if isinstance(state, dict) else 0
        if isinstance(index, int) and 0 <= index < len(self.book.sheets):
            self.tabs.setCurrentIndex(index)


# ------------------------------------------------------------------------------------------------------ dialogs
class ColumnPropertiesDialog(QtWidgets.QDialog):
    """Column Properties: a column's long name, units, comments, role in plots and formula."""

    def __init__(self, column: Column, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Column Properties — {column.name}")
        self.edit_long_name = QtWidgets.QLineEdit(column.long_name)
        self.edit_units = QtWidgets.QLineEdit(column.units)
        self.edit_units.setToolTip("e.g. V, mV, nm, pA: the curves plotted take the values in SI units (volts, "
                                   "metres, amperes…); other units are kept as they are")
        self.edit_comments = QtWidgets.QLineEdit(column.comments)
        self.combo_role = QtWidgets.QComboBox()
        for key, (_short, name) in DESIGNATIONS.items():
            self.combo_role.addItem(name, key)
        self.combo_role.setCurrentIndex(max(0, self.combo_role.findData(column.designation)))
        self.combo_role.setToolTip("What the column is in plots: X (the values along the axis), Y (a curve), Z, the "
                                   "errors of X or Y, labels, or nothing (Disregard)")
        self.edit_formula = QtWidgets.QLineEdit(column.formula)
        self.edit_formula.setPlaceholderText("e.g. A*2 + 1")
        self.edit_formula.setToolTip("The column computed from the others (by their short names) — again whenever "
                                     "they change; empty: no formula (the values typed or pasted)")
        form = QtWidgets.QFormLayout()
        form.addRow("Short name:", QtWidgets.QLabel(f"<b>{column.name}</b>"))
        form.addRow("Long name:", self.edit_long_name)
        form.addRow("Units:", self.edit_units)
        form.addRow("Comments:", self.edit_comments)
        form.addRow("Plot designation:", self.combo_role)
        form.addRow(f"{column.name} =", self.edit_formula)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setMinimumWidth(380)

    def values(self) -> dict:
        return {"long_name": self.edit_long_name.text(), "units": self.edit_units.text(),
                "comments": self.edit_comments.text(), "designation": self.combo_role.currentData(),
                "formula": self.edit_formula.text()}


class ColumnValuesDialog(QtWidgets.QDialog):
    """Set Column Values: the formula of a column — of the other columns by their short names, the row number i, the
    functions of whole columns and point by point, the constants (a double click puts one in the formula) —, checked as
    it is typed; OK computes the column."""

    def __init__(self, sheet: Sheet, col: int, window: DataBookWindow):
        super().__init__(window)
        self.book_window = window
        self.sheet = sheet
        self.col = col
        column = sheet.columns[col]
        self.setWindowTitle(f"Set Column Values — {column.header}")
        self.edit = QtWidgets.QLineEdit(column.formula)
        self.edit.setPlaceholderText("e.g. A*2 + 1,  sqrt(B^2 + C^2),  deriv(B, A)")
        self.edit.textChanged.connect(self._check)
        self.message = QtWidgets.QLabel()
        self.message.setWordWrap(True)
        self.columns = QtWidgets.QListWidget()
        for other in sheet.columns:
            item = QtWidgets.QListWidgetItem(f"{other.name}   {other.title() if other.long_name else ''}".rstrip())
            item.setData(QtCore.Qt.ItemDataRole.UserRole, other.name)
            item.setToolTip(f"{other.header}" + (f" — {other.long_name}" if other.long_name else ""))
            self.columns.addItem(item)
        self.columns.itemDoubleClicked.connect(self._insert)
        self.functions = QtWidgets.QListWidget()
        for written, text in book_formulas.help_entries():
            item = QtWidgets.QListWidgetItem(written)
            item.setToolTip(text)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, written.split("(")[0] + ("(" if "(" in written else ""))
            self.functions.addItem(item)
        self.functions.itemDoubleClicked.connect(self._insert)
        self.functions.currentItemChanged.connect(
            lambda item, _before: self.help.setText(item.toolTip() if item is not None else ""))
        self.help = QtWidgets.QLabel()
        self.help.setWordWrap(True)
        lists = QtWidgets.QHBoxLayout()
        for title, widget in (("Columns", self.columns), ("Names and functions", self.functions)):
            box = QtWidgets.QVBoxLayout()
            box.addWidget(QtWidgets.QLabel(f"<b>{title}</b> (double click: into the formula)"))
            box.addWidget(widget)
            lists.addLayout(box, 1 if widget is self.columns else 2)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(f"<b>{column.name} =</b>"))
        row.addWidget(self.edit, 1)
        note = QtWidgets.QLabel(f"A formula of other columns stays with the column: it is computed again when they "
                                f"change.  A formula of the column itself (e.g. {column.name}*2) or with random "
                                f"numbers is applied once.  Empty: no formula.")
        note.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(row)
        layout.addWidget(self.message)
        layout.addLayout(lists, 1)
        layout.addWidget(self.help)
        layout.addWidget(note)
        layout.addWidget(buttons)
        self.resize(620, 460)
        self._check()

    def _insert(self, item: QtWidgets.QListWidgetItem) -> None:
        self.edit.insert(item.data(QtCore.Qt.ItemDataRole.UserRole))
        self.edit.setFocus()

    def _check(self) -> bool:
        """The formula checked as it is typed: what is wrong, in red."""
        text = self.edit.text().strip()
        if not text:
            self.message.setText("No formula: the column keeps its values")
            self.message.setStyleSheet("")
            return True
        try:
            book_formulas.compile_formula(text, [c.name for c in self.sheet.columns])
        except FormulaError as exc:
            self.message.setText(str(exc))
            self.message.setStyleSheet("color: #c00000;")
            return False
        self.message.setText("The formula can be used")
        self.message.setStyleSheet("")
        return True

    def accept(self) -> None:
        if not self._check():
            return
        model = next(m for m in self.book_window.models if m.sheet is self.sheet)
        if self.edit.text().strip() != self.sheet.columns[self.col].formula and not self.book_window.set_formula(
                self.col, self.edit.text(), model, tell=False):  # (one change for Undo)
            self.message.setText(self.book_window.formula_error)
            self.message.setStyleSheet("color: #c00000;")
            return
        super().accept()


class PlotColumnsDialog(QtWidgets.QDialog):
    """Choose the columns to plot: the X (a column, or the row numbers), the Y columns (ticked) and the rows."""

    def __init__(self, sheet: Sheet, selected: list[int], parent=None, kind: str = "lines"):
        super().__init__(parent)
        self.sheet = sheet
        self.setWindowTitle(f"Choose Columns to Plot — {sheet.name}")
        self.combo_kind = QtWidgets.QComboBox()
        for group, (kinds, _title) in enumerate(PLOT_GROUPS):
            if group:
                self.combo_kind.insertSeparator(self.combo_kind.count())
            for key, text in kinds.items():
                self.combo_kind.addItem(text, key)
        self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(kind)))
        self.combo_kind.setToolTip("Line, scatter (symbols), line + symbol or column plot, several curves (Double-Y, "
                                   "waterfalls, stacked lines), panels or histograms; a Y error column right of a "
                                   "Y column gives its error bars")
        self.combo_kind.currentIndexChanged.connect(self._kind_changed)
        pairs = plot_pairs(sheet, selected)
        self.combo_x = QtWidgets.QComboBox()
        self.combo_x.addItem("Row numbers", ROW_NUMBERS)
        for k, column in enumerate(sheet.columns):
            self.combo_x.addItem(self._text(column), k)
        x = pairs[0][0] if pairs else next((k for k in selected if sheet.columns[k].designation == "x"),
                                          next((k for k, c in enumerate(sheet.columns) if c.designation == "x"),
                                               ROW_NUMBERS))
        self.combo_x.setCurrentIndex(max(0, self.combo_x.findData(x)))
        self.list_y = QtWidgets.QListWidget()
        ticked = {y for _x, y in pairs} or {k for k, c in enumerate(sheet.columns) if c.designation == "y"}
        for k, column in enumerate(sheet.columns):
            item = QtWidgets.QListWidgetItem(self._text(column))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, k)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Checked if k in ticked else QtCore.Qt.CheckState.Unchecked)
            self.list_y.addItem(item)
        rows = max(1, sheet.used_rows())
        self.spin_first = QtWidgets.QSpinBox()
        self.spin_last = QtWidgets.QSpinBox()
        for spin in (self.spin_first, self.spin_last):
            spin.setRange(1, max(rows, sheet.rows))
        self.spin_first.setValue(1)
        self.spin_last.setValue(rows)
        form = QtWidgets.QFormLayout()
        form.addRow("Plot type:", self.combo_kind)
        form.addRow("X:", self.combo_x)
        form.addRow("Y (ticked):", self.list_y)
        span = QtWidgets.QHBoxLayout()
        span.addWidget(self.spin_first)
        span.addWidget(QtWidgets.QLabel("to"))
        span.addWidget(self.spin_last)
        span.addStretch(1)
        form.addRow("Rows:", span)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setMinimumWidth(380)
        self._kind_changed()

    def _kind_changed(self, *_args) -> None:
        """Histograms count the values of the columns ticked: no X."""
        self.combo_x.setEnabled(self.combo_kind.currentData() not in HISTOGRAM_KINDS)

    @staticmethod
    def _text(column: Column) -> str:
        title = f"{column.long_name} ({column.units})" if column.units else column.long_name
        return f"{column.header}  {title}".rstrip()

    def y_columns(self) -> list[int]:
        return [self.list_y.item(k).data(QtCore.Qt.ItemDataRole.UserRole) for k in range(self.list_y.count())
                if self.list_y.item(k).checkState() == QtCore.Qt.CheckState.Checked]

    def chosen(self) -> tuple[list[tuple[int, int]], tuple[int, int], str]:
        """(the (X, Y) of each curve, the rows (first, last; from 0), the kind of plot)."""
        x = self.combo_x.currentData()
        pairs = [(x, y) for y in self.y_columns() if y != x]
        first, last = sorted((self.spin_first.value() - 1, self.spin_last.value() - 1))
        return pairs, (first, last), self.combo_kind.currentData()


class StackDialog(QtWidgets.QDialog):
    """Stack (Data book tool bar ▸ Multi-panel plots): how many panels, in how many columns — one column of panels
    can share its X axis, without gaps between them."""

    def __init__(self, curves: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Stack")
        self.spin_rows = QtWidgets.QSpinBox()
        self.spin_rows.setRange(1, MAX_PANELS)
        self.spin_columns = QtWidgets.QSpinBox()
        self.spin_columns.setRange(1, 6)
        self.spin_rows.setValue(min(max(curves, 1), MAX_PANELS))
        self.chk_shared = QtWidgets.QCheckBox("Share the X axis (no gaps between the panels)")
        self.chk_shared.setChecked(True)
        self.chk_shared.setToolTip("One column of panels: their X axes move together, the X numbers and title on the "
                                   "lowest panel only")
        note = QtWidgets.QLabel("A curve per panel, in order (more curves than panels: shared out in order)")
        note.setWordWrap(True)
        form = QtWidgets.QFormLayout()
        form.addRow("Rows:", self.spin_rows)
        form.addRow("Columns:", self.spin_columns)
        form.addRow("", self.chk_shared)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addWidget(buttons)
        for spin in (self.spin_rows, self.spin_columns):
            spin.valueChanged.connect(self._limit)
        self._limit()

    def _limit(self, *_args) -> None:
        """At most :data:`MAX_PANELS` panels; the X axis shared by one column only."""
        self.spin_rows.setMaximum(max(1, MAX_PANELS // self.spin_columns.value()))
        self.chk_shared.setEnabled(self.spin_columns.value() == 1)

    def layout_chosen(self) -> tuple[int, int, bool]:
        """(rows, columns, stacked)."""
        columns = self.spin_columns.value()
        return self.spin_rows.value(), columns, columns == 1 and self.chk_shared.isChecked()


class SortDialog(QtWidgets.QDialog):
    """Custom Sort: the rows of the sheet (or those selected) put in the order of up to three columns — the first one,
    then the next ones among equal values —, each going up or down; every column moved with them, or only those
    selected."""

    KEYS = 3

    def __init__(self, sheet: Sheet, selected: list[int], rows: tuple[int, int] | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Custom Sort — {sheet.name}")
        self.sheet, self.selected, self.rows = sheet, [c for c in selected if c < len(sheet.columns)], rows
        form = QtWidgets.QFormLayout()
        self.keys: list[tuple[QtWidgets.QComboBox, QtWidgets.QComboBox]] = []
        for k in range(self.KEYS):
            column, order = QtWidgets.QComboBox(), QtWidgets.QComboBox()
            if k:
                column.addItem("(none)", -1)
            for index, item in enumerate(sheet.columns):
                column.addItem(PlotColumnsDialog._text(item), index)
            order.addItem("Ascending", False)
            order.addItem("Descending", True)
            if not k and self.selected:
                column.setCurrentIndex(max(0, column.findData(self.selected[0])))
            row = QtWidgets.QHBoxLayout()
            row.addWidget(column, 1)
            row.addWidget(order)
            form.addRow("Sort by" if not k else "Then by", row)
            self.keys.append((column, order))
        self.radio_all_rows = QtWidgets.QRadioButton("Every row")
        self.radio_selected_rows = QtWidgets.QRadioButton("The rows selected")
        if rows:
            self.radio_selected_rows.setToolTip(f"Rows {rows[0] + 1} to {rows[1] + 1}")
        self.radio_selected_rows.setEnabled(rows is not None)
        (self.radio_selected_rows if rows else self.radio_all_rows).setChecked(True)
        self.radio_all_columns = QtWidgets.QRadioButton("Every column")
        self.radio_selected_columns = QtWidgets.QRadioButton("The columns selected")
        self.radio_selected_columns.setEnabled(bool(self.selected))
        self.radio_all_columns.setChecked(True)
        self.radio_all_columns.setToolTip("The values of every column moved with the rows (the rows kept whole)")
        for first, second, title in ((self.radio_all_rows, self.radio_selected_rows, "Rows"),
                                     (self.radio_all_columns, self.radio_selected_columns, "Columns moved")):
            group = QtWidgets.QButtonGroup(self)
            group.addButton(first)
            group.addButton(second)
            choice = QtWidgets.QHBoxLayout()
            choice.addWidget(first)
            choice.addWidget(second)
            choice.addStretch(1)
            form.addRow(title, choice)
        note = QtWidgets.QLabel("Numbers before texts going up, texts before numbers going down; empty cells last")
        note.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(buttons)
        self.setMinimumWidth(420)

    def chosen(self) -> tuple[list[tuple[int, bool]], tuple[int, int] | None, list[int] | None]:
        """(the keys: (column, descending), each column once; the rows: first, last — None: every row; the columns
        moved — None: all)."""
        keys, used = [], set()
        for column, order in self.keys:
            index = column.currentData()
            if index is not None and index >= 0 and index not in used:
                keys.append((index, bool(order.currentData())))
                used.add(index)
        rows = self.rows if self.radio_selected_rows.isChecked() else None
        columns = self.selected if self.radio_selected_columns.isChecked() else None
        if columns is not None:
            columns = sorted(set(columns) | used)  # (the columns sorted by move with them)
        return keys, rows, columns

