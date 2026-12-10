# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit ▸ Data Table (user's wish): the numbers of the active window in a table — to read them, copy them, or change
some by hand.

* An image (the channel shown, its processing applied): one cell per pixel, row 0 at the top, the X and Y of each column
  and row in the headers; the values typed are applied to the window as a processing step (:data:`.image.EDIT_VALUES`:
  undone with Ctrl+Z, kept in sessions, written in the processing bar).
* A graph of curves (a window of spectra): X and every curve drawn, one column each; the values typed open a new window
  of curves "… (edited)" (the measured curves stay as they were).
* The map of a grid, line or movie window: its numbers to read and copy (not edited: a typed value would not have one
  meaning for every map or frame).

The values are shown in a readable unit (e.g. nm, pA: the header says which) and typed in it; an empty cell is no data.
*Copy* copies the cells selected (all of them if none) as tab-separated text, for a spreadsheet.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import SpectrumData
from ..core.units import format_quantity, prefixed_unit
from ..processing.image import EDIT_VALUES

DIGITS = 6  # significant digits shown


def _text(value: float) -> str:
    return "" if not math.isfinite(value) else f"{value:.{DIGITS}g}"


def _axis_units(dataset) -> tuple[str, str]:
    """The units of X and Y of an image or map (its own axes', else its frame's; "" without)."""
    axes = getattr(dataset, "axes", None)
    if axes:
        return axes[0].unit, axes[1].unit
    unit = getattr(dataset, "xy_unit", "")
    return (unit, unit) if getattr(dataset, "x_size", 0) > 0 else ("", "")


def _readable(values: np.ndarray, unit: str) -> tuple[float, str]:
    """(factor, unit) in which the values read well (their largest magnitude: 1 … 1000 of the unit)."""
    finite = np.abs(values[np.isfinite(values)])
    return prefixed_unit(float(finite.max()) if finite.size else 0.0, unit)


class _TableModel(QtCore.QAbstractTableModel):
    """Numbers ``values`` (rows × columns, SI) shown divided by ``factor``; ``editable``: typed values kept in
    :attr:`edits` ((row, column) → SI value or NaN)."""

    def __init__(self, values: np.ndarray, factors: list[float], row_labels: list[str], column_labels: list[str],
                 editable: bool, parent=None, editable_columns: set[int] | None = None):
        super().__init__(parent)
        self.values = np.asarray(values, dtype=float)
        self.factors = factors  # one per column
        self.row_labels, self.column_labels = row_labels, column_labels
        self.editable = editable
        self.editable_columns = editable_columns
        self.edits: dict[tuple[int, int], float] = {}

    def rowCount(self, parent=QtCore.QModelIndex()) -> int:  # noqa: N802 (Qt name)
        return 0 if parent.isValid() else self.values.shape[0]

    def columnCount(self, parent=QtCore.QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else self.values.shape[1]

    def value(self, row: int, column: int) -> float:
        return self.edits.get((row, column), float(self.values[row, column]))

    def data(self, index, role=QtCore.Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, column = index.row(), index.column()
        if role in (QtCore.Qt.ItemDataRole.DisplayRole, QtCore.Qt.ItemDataRole.EditRole):
            return _text(self.value(row, column) / self.factors[column])
        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole:
            return QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        if role == QtCore.Qt.ItemDataRole.BackgroundRole and (row, column) in self.edits:
            return QtGui.QColor(255, 236, 160)  # (changed by hand: yellow until applied)
        return None

    def headerData(self, section, orientation, role=QtCore.Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role != QtCore.Qt.ItemDataRole.DisplayRole:
            return None
        labels = self.column_labels if orientation == QtCore.Qt.Orientation.Horizontal else self.row_labels
        return labels[section] if section < len(labels) else str(section)

    def flags(self, index):
        flags = super().flags(index)
        if self.editable and (self.editable_columns is None or index.column() in self.editable_columns):
            flags |= QtCore.Qt.ItemFlag.ItemIsEditable
        return flags

    def setData(self, index, value, role=QtCore.Qt.ItemDataRole.EditRole) -> bool:  # noqa: N802
        if role != QtCore.Qt.ItemDataRole.EditRole or not (self.flags(index) & QtCore.Qt.ItemFlag.ItemIsEditable):
            return False
        text = str(value).strip().replace(",", ".")
        try:
            number = float(text) * self.factors[index.column()] if text else math.nan
        except ValueError:
            return False
        row, column = index.row(), index.column()
        original = float(self.values[row, column])
        same = (math.isnan(number) and math.isnan(original)) or number == original
        if same:
            self.edits.pop((row, column), None)
        else:
            self.edits[(row, column)] = number
        self.dataChanged.emit(index, index)
        return True


class DataTableDialog(QtWidgets.QDialog):
    """Edit ▸ Data Table: the numbers of ``window`` (see the module); :meth:`step` (an image: its values typed as a
    processing step) or :meth:`edited_dataset` (curves: a new window's data)."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        from .data_windows import ImageWindow, SpectrumWindow
        from .movie import MovieWindow

        self.window = window
        self.kind = "map"
        name = window.dataset.name
        plot = window.active_plot() if hasattr(window, "active_plot") else None
        if isinstance(window, SpectrumWindow) and plot is not None and not hasattr(plot, "map_image"):
            self.kind = "curves"
            self._setup_curves(window, plot)
        elif isinstance(window, ImageWindow) and not isinstance(window, MovieWindow):
            self.kind = "image"
            self._setup_matrix(np.asarray(window.processed_data(), dtype=float), window.displayed_quantity(),
                               window.map_plot(), editable=True, units=_axis_units(window.dataset))
        else:
            map_plot = window.map_plot() if hasattr(window, "map_plot") else None
            if map_plot is None or map_plot.data is None:
                raise ValueError("This window has no numbers to show in a table")
            quantity = window.displayed_quantity() if hasattr(window, "displayed_quantity") else ("Value", "")
            self._setup_matrix(np.asarray(map_plot.data, dtype=float), quantity, map_plot, editable=False,
                               units=_axis_units(window.dataset))
        self.setWindowTitle(f"Data table — {name}")
        self.table = QtWidgets.QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setDefaultSectionSize(96)
        self.table.verticalHeader().setDefaultSectionSize(self.table.fontMetrics().height() + 6)
        self.label = QtWidgets.QLabel(self.description)
        self.label.setWordWrap(True)
        self.btn_copy = QtWidgets.QPushButton("Copy")
        self.btn_copy.setToolTip("Copy the cells selected (all of them if none) as tab-separated text")
        self.btn_copy.clicked.connect(lambda: self.copy())
        self.btn_apply = QtWidgets.QPushButton("Apply to the window" if self.kind == "image" else "Create window")
        self.btn_apply.setToolTip("The values typed (yellow) become a processing step of the window (Ctrl+Z undoes it)"
                                  if self.kind == "image" else "A new window of curves with the values typed")
        self.btn_apply.setVisible(self.kind in ("image", "curves"))
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self.accept)
        close = QtWidgets.QPushButton("Close")
        close.clicked.connect(self.reject)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.btn_copy)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_apply)
        buttons.addWidget(close)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons)
        self.model.dataChanged.connect(lambda *_: self.btn_apply.setEnabled(bool(self.model.edits)))
        self.resize(760, 540)

    # ----------------------------------------------------------------- setup
    def _setup_matrix(self, values: np.ndarray, quantity: tuple[str, str], plot, editable: bool,
                      units: tuple[str, str] = ("", "")) -> None:
        name, unit = quantity
        factor, shown = _readable(values, unit)
        rows, cols = values.shape
        column_labels, row_labels = [str(c) for c in range(cols)], [str(r) for r in range(rows)]
        if plot is not None and plot.data is not None and plot.data.shape == values.shape and any(units):
            x0, y0, width, height = plot.extent  # (the X and Y of each column and row, in the headers)
            column_labels = [f"{c}\n{format_quantity(x0 + (c + 0.5) * width / cols, units[0], 4)}"
                             for c in range(cols)]
            row_labels = [f"{r}   {format_quantity(y0 + (rows - r - 0.5) * height / rows, units[1], 4)}"
                          for r in range(rows)]
        self.model = _TableModel(values, [factor] * cols, row_labels, column_labels, editable, self)
        self.unit = shown
        what = "Type new values in the cells to change them" if editable else "To read and copy (not edited here)"
        self.description = (f"<b>{name}</b> in <b>{shown or 'no unit'}</b> — {rows} × {cols} points, row 0 at the top. "
                            f"{what}; an empty cell: no data.")

    def _setup_curves(self, window, plot) -> None:
        curves = window.plotted_curves(plot)
        if not curves:
            raise ValueError("No curve is drawn in this graph")
        x = curves[0][1]
        same_x = all(len(c[1]) == len(x) and np.allclose(c[1], x, equal_nan=True) for c in curves)
        if not same_x:  # (curves of other X: one X column each)
            columns, labels, factors, editable = [], [], [], set()
            for name, xs, ys, unit in curves:
                xf, xu = _readable(xs, window.x_quantity(plot)[1])
                yf, yu = _readable(ys, unit)
                columns += [xs, ys]
                labels += [f"X of {name}\n({xu})", f"{name}\n({yu})"]
                factors += [xf, yf]
                editable.add(len(columns) - 1)
            length = max(len(c) for c in columns)
            values = np.full((length, len(columns)), np.nan)
            for k, column in enumerate(columns):
                values[:len(column), k] = column
        else:
            x_name, x_unit = window.x_quantity(plot)
            xf, xu = _readable(x, x_unit)
            columns, labels, factors = [x], [f"{x_name}\n({xu})"], [xf]
            for name, _xs, ys, unit in curves:
                yf, yu = _readable(ys, unit)
                columns.append(ys)
                labels.append(f"{name}\n({yu})")
                factors.append(yf)
            values = np.stack(columns, axis=1)
            editable = set(range(1, len(columns)))
        self.curves, self.same_x, self.plot = curves, same_x, plot
        self.model = _TableModel(values, factors, [str(k) for k in range(values.shape[0])], labels, True, self,
                                 editable_columns=editable)
        self.unit = ""
        self.description = (f"<b>{len(curves)} curve{'s' if len(curves) != 1 else ''}</b> as drawn, one column each. "
                            "Type new values to change them; <i>Create window</i> opens the curves edited in a new "
                            "window.")

    # -------------------------------------------------------------- results
    def step(self) -> dict | None:
        """An image: the values typed as a processing step (None: nothing typed)."""
        if self.kind != "image" or not self.model.edits:
            return None
        values = [[row, col, None if math.isnan(value) else value]
                  for (row, col), value in sorted(self.model.edits.items())]
        return {"step": EDIT_VALUES, "shape": list(self.model.values.shape), "values": values}

    def edited_dataset(self) -> SpectrumData | None:
        """Curves: the curves drawn, with the values typed, as the data of a new window (None: nothing typed)."""
        if self.kind != "curves" or not self.model.edits:
            return None
        data = self.window.curves_dataset(self.plot)
        values = np.array(self.model.values)
        for (row, col), value in self.model.edits.items():
            values[row, col] = value
        channels = []
        for k, channel in enumerate(data.channels):
            column = 1 + k if self.same_x else 2 * k + 1
            new = values[:len(channel.data), column] if column < values.shape[1] else channel.data
            channels.append(dataclasses.replace(channel, data=np.array(new, dtype=float),
                                                meta={**channel.meta, "Processing": " → ".join(
                                                    t for t in (channel.meta.get("Processing", ""),
                                                                "values edited by hand") if t)}))
        return dataclasses.replace(data, name=f"{self.window.dataset.name} (edited)", channels=channels)

    def copy(self) -> str:
        """The cells selected (all if none) as tab-separated text, on the clipboard."""
        indexes = self.table.selectionModel().selectedIndexes()
        model = self.model
        if indexes:
            rows = sorted({i.row() for i in indexes})
            cols = sorted({i.column() for i in indexes})
        else:
            rows, cols = list(range(model.rowCount())), list(range(model.columnCount()))
        lines = ["\t".join(model.data(model.index(r, c)) or "" for c in cols) for r in rows]
        text = "\n".join(lines)
        QtWidgets.QApplication.clipboard().setText(text)
        return text

