# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Data books (Window ▸ Open Data Book, user's wish): numbers typed, pasted or computed in columns, on sheets — the
basis of the program's worksheets.  No Qt: usable from scripts.

* :class:`DataBook` — a name ("Data book 1") and its sheets;
* :class:`Sheet` — a name ("Sheet1"), its columns and how many rows it shows (:data:`DEFAULT_ROWS` at first; more as
  values are typed or pasted below);
* :class:`Column` — a short name (A, B, … Z, AA, AB…: unique in its sheet, the name formulas use), its role in plots
  (:data:`DESIGNATIONS`: X, Y, Z, X error, Y error, label, disregarded), a long name, units, comments, a formula (the
  column computed from the others: :mod:`..processing.book_formulas`) and its cells — each a number (float), a text or
  empty (None).

Plots (:func:`plot_pairs`, :func:`curves`): each Y column against an X column — the one chosen, else the nearest X
column on its left, else the first X column of the sheet, else the row numbers — as curves of the program
(:class:`.data.SpectrumData`), their values in SI units (a column in "mV" plotted in volts: :func:`.units.parse_unit`;
units the program does not know are kept as they are).

The look of a sheet's cells (:class:`SheetLook`: merged cells, lines left out, fill colours) is kept with it; its rows
are sorted by :meth:`Sheet.sort_rows` / :meth:`Sheet.sort_column` (:func:`sorted_order`: numbers, then texts, empty cells
last).

A book is kept as JSON text (:meth:`DataBook.to_text`; sessions write one ``.yibook`` file per book).
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .data import Axis, Channel, SpectrumData
from .units import parse_unit

DEFAULT_ROWS = 32          # the rows a new sheet shows
BOOK_EXTENSION = ".yibook"
FORMAT = "YiSPM data book"
FORMAT_VERSION = 1
# The roles of a column: key -> (shown in the column's header, "A(X)"; its name)
DESIGNATIONS: dict[str, tuple[str, str]] = {
    "x": ("X", "X"), "y": ("Y", "Y"), "z": ("Z", "Z"), "xerr": ("xEr", "X error"), "yerr": ("yEr", "Y error"),
    "label": ("L", "Label"), "none": ("N", "Disregard")}
PLOTTED = ("y", "z", "none")   # the roles a column can be plotted with as a curve (chosen, not as an X)
ROW_NUMBERS = -1               # plot_pairs: "against the row numbers" (no X column)
_HEADER = re.compile(r"^\s*(.*?)\s*[(\[]\s*([^()\[\]]*?)\s*[)\]]\s*$")  # "Bias (V)", "Bias [mV]"


# ------------------------------------------------------------------------------------------------------- cells
def column_name(index: int) -> str:
    """The short name of the column ``index`` (from 0): A … Z, AA … AZ, BA …"""
    name = ""
    index += 1
    while index > 0:
        index, rest = divmod(index - 1, 26)
        name = chr(ord("A") + rest) + name
    return name


def column_number(name: str) -> int:
    """The index of the short name ``name`` (A → 0, AA → 26); −1 if it is not one."""
    if not name or not name.isascii() or not name.isalpha() or not name.isupper():
        return -1
    index = 0
    for letter in name:
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def parse_cell(text: str | None) -> float | str | None:
    """A value as typed or pasted: a number (also with a decimal comma, "1,5": as spreadsheets in many languages copy
    them), a text, or None (empty; also "nan")."""
    text = (text or "").strip()
    if not text:
        return None
    for candidate in (text, text.replace(",", ".") if "," in text and "." not in text and text.count(",") == 1
                      else None):
        if candidate is None:
            continue
        try:
            value = float(candidate)
        except ValueError:
            continue
        return None if math.isnan(value) else value
    return text


def number_text(value: float, digits: int = 10) -> str:
    """A number as a cell shows it: whole numbers without a decimal point, the others with ``digits`` significant
    digits (17: every digit, as copied and edited)."""
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return repr(value) if digits >= 17 else f"{value:.{digits}g}"


def cell_text(value: float | str | None, digits: int = 10) -> str:
    """A cell as shown (``digits`` 17: as edited and copied, every digit)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return number_text(float(value), digits)


def header_parts(text: str) -> tuple[str, str]:
    """(long name, units) of a column's title as spreadsheets write it: "Bias (V)" or "Bias [mV]" → ("Bias", "mV");
    else (the text, "")."""
    match = _HEADER.match(text or "")
    if match and match.group(1):
        return match.group(1), match.group(2)
    return (text or "").strip(), ""


def table_text(rows: list[list[float | str | None]]) -> str:
    """Cells as tab-separated text, one line per row (for a spreadsheet; every digit of the numbers)."""
    return "\n".join("\t".join(cell_text(value, 17) for value in row) for row in rows)


def parse_table(text: str) -> list[list[float | str | None]]:
    """The cells of tab-separated text (as spreadsheets copy them; a line ending dropped at the end), each parsed by
    :func:`parse_cell`."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    return [[parse_cell(cell) for cell in line.split("\t")] for line in lines]


def split_header(rows: list[list[float | str | None]]) -> tuple[list[str] | None, list[list[float | str | None]]]:
    """A table whose first row names its columns (texts) above numbers: (those names, the other rows); else (None,
    the rows)."""
    if len(rows) < 2:
        return None, rows
    first, rest = rows[0], rows[1:]
    texts = [value for value in first if value is not None]
    if not texts or not all(isinstance(value, str) for value in texts):
        return None, rows
    numbers = [value for row in rest for value in row if value is not None]
    if not numbers or not all(isinstance(value, float) for value in numbers):
        return None, rows
    return ["" if value is None else str(value) for value in first], rest


# ------------------------------------------------------------------------------------------------------ columns
@dataclass
class Column:
    """One column of a sheet (see the module's description)."""

    name: str
    designation: str = "y"
    long_name: str = ""
    units: str = ""
    comments: str = ""
    formula: str = ""
    cells: list = field(default_factory=list)  # float, str or None (empty); none after the last value

    @property
    def header(self) -> str:
        """The name in the column's header, with its role: "A(X)"."""
        return f"{self.name}({DESIGNATIONS.get(self.designation, DESIGNATIONS['y'])[0]})"

    def title(self) -> str:
        """Its long name, else its short name (the name of its curve, of its axis)."""
        return self.long_name.strip() or self.name

    def length(self) -> int:
        """The rows up to its last value."""
        return len(self.cells)

    def cell(self, row: int) -> float | str | None:
        return self.cells[row] if 0 <= row < len(self.cells) else None

    def set_cell(self, row: int, value: float | str | None) -> None:
        if isinstance(value, float) and math.isnan(value):
            value = None
        if row >= len(self.cells):
            if value is None:
                return
            self.cells.extend([None] * (row + 1 - len(self.cells)))
        self.cells[row] = value
        self._trim()

    def _trim(self) -> None:
        while self.cells and self.cells[-1] is None:
            self.cells.pop()

    def numbers(self, rows: int | None = None) -> np.ndarray:
        """Its values as numbers (NaN: empty or a text), ``rows`` long (its length by default)."""
        rows = len(self.cells) if rows is None else rows
        values = np.full(rows, np.nan)
        for row, value in enumerate(self.cells[:rows]):
            if isinstance(value, float):
                values[row] = value
        return values

    def set_numbers(self, values: Iterable[float]) -> None:
        """Its cells replaced by ``values`` (NaN: empty)."""
        self.cells = [None if math.isnan(v) else float(v) for v in (float(v) for v in values)]
        self._trim()

    def has_text(self) -> bool:
        return any(isinstance(value, str) for value in self.cells)

    def to_dict(self) -> dict:
        return {"name": self.name, "designation": self.designation, "long_name": self.long_name,
                "units": self.units, "comments": self.comments, "formula": self.formula,
                "cells": [None if v is None else v if isinstance(v, str) else _json_number(v) for v in self.cells]}

    @classmethod
    def from_dict(cls, data: dict) -> Column:
        if not isinstance(data, dict) or column_number(str(data.get("name", ""))) < 0:
            raise ValueError(f"not a column of a data book: {data!r:.80}")
        designation = data.get("designation", "y")
        column = cls(name=data["name"], designation=designation if designation in DESIGNATIONS else "y",
                     long_name=str(data.get("long_name", "")), units=str(data.get("units", "")),
                     comments=str(data.get("comments", "")), formula=str(data.get("formula", "")))
        cells = data.get("cells", [])
        column.cells = [_cell_from_json(v) for v in (cells if isinstance(cells, list) else [])]
        column._trim()
        return column


def _json_number(value: float) -> float | str:
    """A number as JSON keeps it (infinities as text, which JSON has no number for)."""
    return value if math.isfinite(value) else ("inf" if value > 0 else "-inf")


def _cell_from_json(value: Any) -> float | str | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return None if math.isnan(value) else float(value)
    if value in ("inf", "-inf"):
        return float(value)
    return str(value)


# ------------------------------------------------------------------------------------------------------- sheets
@dataclass
class Sheet:
    """One sheet of a book: its columns side by side (see the module's description), and the look of its cells
    (:class:`SheetLook`)."""

    name: str = "Sheet1"
    columns: list[Column] = field(default_factory=lambda: [Column("A", "x"), Column("B", "y")])
    rows: int = DEFAULT_ROWS
    look: SheetLook = field(default_factory=lambda: SheetLook())

    def used_rows(self) -> int:
        """The rows up to the last value of any column."""
        return max((column.length() for column in self.columns), default=0)

    def ensure_rows(self, count: int) -> None:
        """At least ``count`` rows shown."""
        self.rows = max(self.rows, int(count))

    def index_of(self, name: str) -> int:
        """The index of the column of short name ``name`` (−1: none)."""
        return next((k for k, column in enumerate(self.columns) if column.name == name), -1)

    def new_column_name(self) -> str:
        """The first short name in A, B, … that no column has."""
        used = {column.name for column in self.columns}
        index = 0
        while column_name(index) in used:
            index += 1
        return column_name(index)

    def add_column(self, designation: str = "y", at: int | None = None) -> Column:
        """A new empty column (at the end, or at index ``at``)."""
        column = Column(self.new_column_name(), designation if designation in DESIGNATIONS else "y")
        place = len(self.columns) if at is None else max(0, min(at, len(self.columns)))
        self.columns.insert(place, column)
        self.look.insert("columns", place, 1)
        return column

    def remove_columns(self, indices: Iterable[int]) -> list[Column]:
        """The columns ``indices`` taken out (the others keep their names: formulas that use them follow)."""
        gone = sorted({k for k in indices if 0 <= k < len(self.columns)}, reverse=True)
        self.look.remove("columns", gone)
        return [self.columns.pop(k) for k in gone][::-1]

    def insert_rows(self, at: int, count: int = 1) -> None:
        """``count`` empty rows before row ``at`` (from 0) in every column."""
        if count <= 0:
            return
        for column in self.columns:
            if at < len(column.cells):
                column.cells[at:at] = [None] * count
        self.rows += count
        self.look.insert("rows", at, count)

    def remove_rows(self, rows: Iterable[int]) -> int:
        """The rows ``rows`` (from 0) taken out of every column, the rows below moving up; how many went."""
        gone = sorted({r for r in rows if 0 <= r < self.rows}, reverse=True)
        for column in self.columns:
            for row in gone:
                if row < len(column.cells):
                    del column.cells[row]
            column._trim()
        self.rows = max(1, self.rows - len(gone))
        self.look.remove("rows", gone)
        return len(gone)

    def sort_rows(self, keys: list[tuple[int, bool]], rows: tuple[int, int] | None = None,
                  columns: Iterable[int] | None = None) -> list[int]:
        """The rows ``rows`` (first, last; from 0 — default: every row up to the last value) of the columns
        ``columns`` (default: all) put in the order of the columns ``keys`` — (column, descending), the first one
        first, the next ones among equal values (:func:`sorted_order`).  The order (rows from ``first``)."""
        first, last = (0, self.used_rows() - 1) if rows is None else rows
        if last <= first or not keys:
            return list(range(max(0, last - first + 1)))
        order = list(range(last - first + 1))
        for index, descending in reversed(keys):  # (the last key first: each sort keeps the order of equal values)
            values = [self.columns[index].cell(first + k) for k in order]
            order = [order[k] for k in sorted_order(values, descending)]
        for index in (range(len(self.columns)) if columns is None else columns):
            self._reorder(self.columns[index], first, order)
        return order

    def sort_column(self, index: int, descending: bool = False, rows: tuple[int, int] | None = None) -> None:
        """The column ``index`` sorted alone, its rows ``rows`` (default: up to its last value)."""
        column = self.columns[index]
        first, last = (0, column.length() - 1) if rows is None else rows
        if last > first:
            self._reorder(column, first, sorted_order([column.cell(r) for r in range(first, last + 1)], descending))

    @staticmethod
    def _reorder(column: Column, first: int, order: list[int]) -> None:
        values = [column.cell(first + k) for k in order]
        for k, value in enumerate(values):
            column.set_cell(first + k, value)

    def x_column(self, index: int) -> int | None:
        """The X column of the column ``index`` in plots: the nearest X column on its left, else the first X column
        of the sheet (None: none — the row numbers)."""
        for k in range(index - 1, -1, -1):
            if self.columns[k].designation == "x":
                return k
        return next((k for k, column in enumerate(self.columns) if column.designation == "x" and k != index), None)

    def error_column(self, index: int) -> int | None:
        """The Y error column of the Y column ``index`` in plots: the first Y error column on its right, before the
        next X or Y column (None: none)."""
        for k in range(index + 1, len(self.columns)):
            designation = self.columns[k].designation
            if designation == "yerr":
                return k
            if designation in ("x", "y"):
                return None
        return None

    def copy(self) -> Sheet:
        """A copy of the sheet whose columns and cells can change without changing it (cells are numbers or texts:
        their lists copied are enough)."""
        return Sheet(name=self.name, columns=[replace(c, cells=list(c.cells)) for c in self.columns], rows=self.rows,
                     look=self.look.copy())

    def to_dict(self) -> dict:
        data = {"name": self.name, "rows": self.rows, "columns": [column.to_dict() for column in self.columns]}
        if not self.look.empty():  # (a sheet without formatting: written as before)
            data["look"] = self.look.to_dict()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Sheet:
        if not isinstance(data, dict) or not isinstance(data.get("columns"), list):
            raise ValueError("not a sheet of a data book")
        columns = [Column.from_dict(c) for c in data["columns"]]
        names = [c.name for c in columns]
        if len(set(names)) != len(names):
            raise ValueError("two columns of one sheet have the same name")
        sheet = cls(name=str(data.get("name", "Sheet1")) or "Sheet1", columns=columns)
        rows = data.get("rows", DEFAULT_ROWS)
        sheet.rows = max(1, int(rows) if isinstance(rows, (int, float)) and not isinstance(rows, bool) else
                         DEFAULT_ROWS)
        sheet.ensure_rows(sheet.used_rows())
        sheet.look = SheetLook.from_dict(data.get("look"))
        return sheet


# ------------------------------------------------------------------------------------------------ the cells' look
HEADER_LINES = 4  # the rows above the values (Long Name, Units, Comments, F(x)=): rows −4 … −1 of a sheet's look
# Data book tool bar ▸ Borders: key -> name (the lines between the cells: all of them at first)
BORDERS = {"none": "Clear Borders", "left": "Left Border", "top": "Top Border", "right": "Right Border",
           "bottom": "Bottom Border", "frame": "Frame Borders", "inside_h": "Inside Horizontal Borders",
           "inside_v": "Inside Vertical Borders", "inside": "Inside Horizontal and Vertical Borders",
           "all_h": "All Horizontal Borders", "all_v": "All Vertical Borders", "all": "All Borders"}
Rect = tuple[int, int, int, int]  # (top row, left column, bottom row, right column), all included


def _moved(index: int, at: int, count: int) -> int:
    """``index`` after ``count`` rows (or columns) put before ``at``."""
    return index + count if index >= at else index


def _kept(index: int, gone: list[int]) -> int | None:
    """``index`` after the rows (or columns) ``gone`` were taken out (None: it went)."""
    return None if index in gone else index - sum(1 for g in gone if g < index)


@dataclass
class SheetLook:
    """How the cells of a sheet look (Data book tool bar ▸ Merge Cells, Borders, Fill Colour; user's wish): cells
    merged into one, the lines between cells left out, the colours of cells.  Rows: those of the values from 0, the rows
    above them (Long Name … F(x)=) −4 … −1; columns by their place.  The formatting stays with the places of the table
    (sorting moves the values, not their look); rows and columns put in or taken out move it."""

    merges: list[Rect] = field(default_factory=list)          # cells merged: each rectangle shown as one cell
    fills: dict[tuple[int, int], str] = field(default_factory=dict)  # (row, column) -> colour "#rrggbb"
    # the lines left out: ("h", row, column) the line above the cell, ("v", row, column) the line left of it
    hidden: set[tuple[str, int, int]] = field(default_factory=set)

    def empty(self) -> bool:
        return not (self.merges or self.fills or self.hidden)

    def copy(self) -> SheetLook:
        return SheetLook(merges=list(self.merges), fills=dict(self.fills), hidden=set(self.hidden))

    # -- borders ---------------------------------------------------------------------------------------------
    @staticmethod
    def edges(kind: str, rect: Rect) -> set[tuple[str, int, int]]:
        """The lines of the rectangle ``rect`` that the border ``kind`` (:data:`BORDERS`) is made of."""
        top, left, bottom, right = rect
        columns, rows = range(left, right + 1), range(top, bottom + 1)
        lines_above = {"top": [top], "bottom": [bottom + 1], "frame": [top, bottom + 1],
                       "inside_h": range(top + 1, bottom + 1), "inside": range(top + 1, bottom + 1),
                       "all_h": range(top, bottom + 2), "all": range(top, bottom + 2), "none": range(top, bottom + 2)}
        lines_left = {"left": [left], "right": [right + 1], "frame": [left, right + 1],
                      "inside_v": range(left + 1, right + 1), "inside": range(left + 1, right + 1),
                      "all_v": range(left, right + 2), "all": range(left, right + 2), "none": range(left, right + 2)}
        return ({("h", r, c) for r in lines_above.get(kind, ()) for c in columns}
                | {("v", r, c) for c in lines_left.get(kind, ()) for r in rows})

    def set_borders(self, kind: str, rect: Rect) -> None:
        """Clear Borders (``kind`` "none"): every line of the cells of ``rect`` left out; the others: those lines
        drawn again (Left Border: the line left of the rectangle…; All Borders: every line of its cells)."""
        if kind not in BORDERS:
            raise ValueError(f"unknown border {kind!r}")
        lines = self.edges(kind, rect)
        if kind == "none":
            self.hidden |= lines
        else:
            self.hidden -= lines

    def line_shown(self, kind: str, row: int, column: int) -> bool:
        """The line above (``kind`` "h") or left of ("v") the cell (``row``, ``column``) is drawn."""
        return (kind, row, column) not in self.hidden

    # -- merged cells --------------------------------------------------------------------------------------
    def merge_at(self, row: int, column: int) -> Rect | None:
        """The merged cells (cell) holds, if any."""
        return next((m for m in self.merges if m[0] <= row <= m[2] and m[1] <= column <= m[3]), None)

    def merges_in(self, rect: Rect) -> list[Rect]:
        """The merged cells that meet ``rect``."""
        top, left, bottom, right = rect
        return [m for m in self.merges if m[0] <= bottom and m[2] >= top and m[1] <= right and m[3] >= left]

    def merge(self, rect: Rect) -> bool:
        """The cells of ``rect`` merged into one (the merges it meets given up); False for a single cell."""
        top, left, bottom, right = rect
        if bottom < top or right < left or (top == bottom and left == right):
            return False
        self.unmerge(rect)
        self.merges.append((top, left, bottom, right))
        return True

    def unmerge(self, rect: Rect) -> int:
        """The merged cells meeting ``rect`` split again; how many."""
        gone = self.merges_in(rect)
        self.merges = [m for m in self.merges if m not in gone]
        return len(gone)

    # -- colours ---------------------------------------------------------------------------------------------
    def set_fill(self, rect: Rect, colour: str | None) -> None:
        """The cells of ``rect`` filled with ``colour`` ("#rrggbb"; None: no colour)."""
        top, left, bottom, right = rect
        for row in range(top, bottom + 1):
            for column in range(left, right + 1):
                if colour:
                    self.fills[(row, column)] = colour
                else:
                    self.fills.pop((row, column), None)

    # -- rows and columns put in or taken out ------------------------------------------------------------------
    def insert(self, axis: str, at: int, count: int) -> None:
        """``count`` rows (``axis`` "rows": of the values) or columns put before ``at``: the look below (right) moves
        with its cells; merged cells around ``at`` grow."""
        if count <= 0:
            return
        row = axis == "rows"

        def moved(r: int, c: int) -> tuple[int, int]:
            return (_moved(r, at, count), c) if row else (r, _moved(c, at, count))

        self.fills = {moved(r, c): colour for (r, c), colour in self.fills.items()}
        self.hidden = {(kind, *moved(r, c)) for kind, r, c in self.hidden}
        merges = []
        for top, left, bottom, right in self.merges:
            if row:
                merges.append((_moved(top, at, count), left, bottom + count if bottom >= at else bottom, right))
            else:
                merges.append((top, _moved(left, at, count), bottom, right + count if right >= at else right))
        self.merges = merges

    def remove(self, axis: str, indices: Iterable[int]) -> None:
        """The rows (``axis`` "rows") or columns ``indices`` taken out: their look goes, the rest moves up (left);
        merged cells shrink (a single cell left: no merge)."""
        gone = sorted(set(indices))
        if not gone:
            return
        row = axis == "rows"

        def kept(r: int, c: int) -> tuple[int, int] | None:
            if row:
                new = _kept(r, gone) if r >= 0 else r
                return None if new is None else (new, c)
            new = _kept(c, gone)
            return None if new is None else (r, new)

        self.fills = {place: colour for (r, c), colour in self.fills.items() if (place := kept(r, c)) is not None}
        self.hidden = {(kind, *place) for kind, r, c in self.hidden if (place := kept(r, c)) is not None}
        merges = []
        for top, left, bottom, right in self.merges:
            first, last = (top, bottom) if row else (left, right)
            if row and first < 0:
                merges.append((top, left, bottom, right))
                continue
            left_over = [_kept(k, gone) for k in range(first, last + 1) if k not in gone]
            if not left_over:
                continue
            new = (left_over[0], left, left_over[-1], right) if row else (top, left_over[0], bottom, left_over[-1])
            if new[0] != new[2] or new[1] != new[3]:
                merges.append(new)
        self.merges = merges

    # -- files ---------------------------------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {"merges": [list(m) for m in self.merges],
                "fills": [[r, c, colour] for (r, c), colour in sorted(self.fills.items())],
                "hidden": [list(line) for line in sorted(self.hidden)]}

    @classmethod
    def from_dict(cls, data: Any) -> SheetLook:
        look = cls()
        if not isinstance(data, dict):
            return look
        colour = re.compile(r"^#[0-9a-fA-F]{6}$")
        for item in data.get("merges", []):
            if isinstance(item, list) and len(item) == 4 and all(isinstance(v, int) for v in item):
                look.merges.append(tuple(item))
        for item in data.get("fills", []):
            if (isinstance(item, list) and len(item) == 3 and all(isinstance(v, int) for v in item[:2])
                    and isinstance(item[2], str) and colour.match(item[2])):
                look.fills[(item[0], item[1])] = item[2]
        for item in data.get("hidden", []):
            if isinstance(item, list) and len(item) == 3 and item[0] in ("h", "v") and all(
                    isinstance(v, int) for v in item[1:]):
                look.hidden.add((item[0], item[1], item[2]))
        return look


# -------------------------------------------------------------------------------------------------------- sorting
# Data book tool bar ▸ Sort: key -> name
SORTS = {"sheet_up": "Sort Worksheet Ascending", "sheet_down": "Sort Worksheet Descending",
         "columns_up": "Sort Columns Ascending", "columns_down": "Sort Columns Descending",
         "range_up": "Sort Selected Rows Ascending", "range_down": "Sort Selected Rows Descending",
         "custom": "Custom Sort"}


def sorted_order(values: list, descending: bool = False) -> list[int]:
    """The order (indices) of the cells ``values`` sorted: numbers by value, texts alphabetically (any case) — numbers
    before texts going up, texts before numbers going down, as spreadsheets do —, empty cells last; equal values keep
    their order."""
    numbers = [k for k, v in enumerate(values) if isinstance(v, float) and not math.isnan(v)]
    texts = [k for k, v in enumerate(values) if isinstance(v, str)]
    known = set(numbers) | set(texts)
    empty = [k for k in range(len(values)) if k not in known]
    numbers.sort(key=lambda k: values[k], reverse=descending)
    texts.sort(key=lambda k: values[k].casefold(), reverse=descending)
    return (texts + numbers if descending else numbers + texts) + empty



# -------------------------------------------------------------------------------------------------------- books
@dataclass
class DataBook:
    """A data book: its name and its sheets (at least one)."""

    name: str = "Data book 1"
    sheets: list[Sheet] = field(default_factory=lambda: [Sheet()])

    def new_sheet_name(self) -> str:
        used = {sheet.name for sheet in self.sheets}
        number = 1
        while f"Sheet{number}" in used:
            number += 1
        return f"Sheet{number}"

    def add_sheet(self, name: str | None = None, at: int | None = None) -> Sheet:
        """A new sheet with an X and a Y column (at the end, or at index ``at``)."""
        sheet = Sheet(name=name or self.new_sheet_name())
        self.sheets.insert(len(self.sheets) if at is None else max(0, min(at, len(self.sheets))), sheet)
        return sheet

    def is_empty(self) -> bool:
        """No value, long name, unit, comment nor formula in any sheet."""
        return not any(column.cells or column.long_name or column.units or column.comments or column.formula
                       for sheet in self.sheets for column in sheet.columns)

    def to_dict(self) -> dict:
        return {"format": FORMAT, "format_version": FORMAT_VERSION, "name": self.name,
                "sheets": [sheet.to_dict() for sheet in self.sheets]}

    @classmethod
    def from_dict(cls, data: dict) -> DataBook:
        """A book from :meth:`to_dict`.  ValueError if ``data`` is not one (or from a newer version)."""
        if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("sheets"), list):
            raise ValueError("not a data book of this program")
        if not isinstance(data.get("format_version", 0), int) or data.get("format_version", 0) > FORMAT_VERSION:
            raise ValueError("the data book was saved by a newer version of the program")
        sheets = [Sheet.from_dict(s) for s in data["sheets"]]
        if not sheets:
            raise ValueError("a data book without a sheet")
        return cls(name=str(data.get("name", "Data book")) or "Data book", sheets=sheets)

    def to_text(self) -> str:
        return json.dumps(self.to_dict(), indent=1, ensure_ascii=False)

    @classmethod
    def from_text(cls, text: str) -> DataBook:
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise ValueError(f"not a data book of this program: {exc}") from None
        return cls.from_dict(data)

    def write(self, path: str | Path) -> Path:
        path = Path(path)
        path.write_text(self.to_text(), encoding="utf-8")
        return path

    @classmethod
    def read(cls, path: str | Path) -> DataBook:
        return cls.from_text(Path(path).read_text(encoding="utf-8"))


# -------------------------------------------------------------------------------------------------------- plots
def plot_pairs(sheet: Sheet, columns: Iterable[int], x: int | None = None) -> list[tuple[int, int]]:
    """(X column, Y column) of each curve of a plot of the columns ``columns`` (indices): the plotted ones among them
    (:data:`PLOTTED`: not X, label or errors; their order kept), each against ``x`` — a column, or
    :data:`ROW_NUMBERS` — when given, else against an X column chosen with them (the only one), else its own
    (:meth:`Sheet.x_column`; :data:`ROW_NUMBERS` without)."""
    chosen = [k for k in dict.fromkeys(columns) if 0 <= k < len(sheet.columns)]
    if x is None:
        xs = [k for k in chosen if sheet.columns[k].designation == "x"]
        x = xs[0] if len(xs) == 1 else None
    pairs = []
    for k in chosen:
        if sheet.columns[k].designation not in PLOTTED or k == x:
            continue
        own = x if x is not None else sheet.x_column(k)
        pairs.append((ROW_NUMBERS if own is None else own, k))
    return pairs


def _quantity(column: Column | None) -> tuple[str, str, float]:
    """(name, SI unit, factor to SI) of a column in a plot (None: the row numbers)."""
    if column is None:
        return "Row", "", 1.0
    factor, unit = parse_unit(column.units)
    return column.title(), unit, factor


# A curve's ± errors (a Y error column's values, as a numpy array on the curve's points, in its unit) in its channel's
# meta: the window of curves draws them as error bars while it shows the curve unprocessed (``Channel.meta``, so that
# the data model and its files stay as they are)
ERRORS_META = "Errors (±)"


def curves(book_name: str, sheet: Sheet, pairs: list[tuple[int, int]],
           rows: tuple[int, int] | None = None, errors: bool = True) -> list[SpectrumData]:
    """The curves of ``pairs`` (:func:`plot_pairs`) as windows of curves of the program: one for each unit of X (the
    curves against X in volts together, those against a length in another), each curve with its own X values when
    they differ from the first's.  ``rows``: the rows taken (first, last; from 0), else every row.  Rows without an X
    value are left out, and the empty rows before the first value of a curve and after its last; an empty cell between
    them is a gap in the curve.  Curves without any value are left out (none: an empty list).

    ``errors``: a Y column's error column (:meth:`Sheet.error_column`) gives the ± errors of its curve, on the same points,
    in the curve's unit (the error column's own units if it has some, else those of the Y column): the channel's meta
    :data:`ERRORS_META`, drawn as error bars."""
    first, last = (0, sheet.used_rows() - 1) if rows is None else rows
    first, last = max(0, first), min(last, sheet.used_rows() - 1)
    groups: dict[str, list[tuple[Column | None, Column, np.ndarray, np.ndarray, Column | None, np.ndarray | None]]] = {}
    for x_index, y_index in pairs:
        x_column = None if x_index == ROW_NUMBERS else sheet.columns[x_index]
        y_column = sheet.columns[y_index]
        if last < first:
            continue
        span = np.arange(first, last + 1)
        x_values = span + 1.0 if x_column is None else x_column.numbers(last + 1)[first:]
        y_values = y_column.numbers(last + 1)[first:]
        error_index = sheet.error_column(y_index) if errors else None
        error_column = sheet.columns[error_index] if error_index is not None else None
        e_values = error_column.numbers(last + 1)[first:] if error_column is not None else None
        keep = np.isfinite(x_values)
        x_values, y_values = x_values[keep], y_values[keep]
        known = np.flatnonzero(np.isfinite(y_values))
        if not len(known):
            continue
        span = slice(known[0], known[-1] + 1)
        x_values, y_values = x_values[span], y_values[span]
        _name, x_unit, x_factor = _quantity(x_column)
        _y_name, _y_unit, y_factor = _quantity(y_column)
        if e_values is not None:
            e_factor = parse_unit(error_column.units)[0] if error_column.units.strip() else y_factor
            e_values = e_values[keep][span] * e_factor
        groups.setdefault(x_unit, []).append((x_column, y_column, x_values * x_factor, y_values * y_factor,
                                              error_column, e_values))
    datasets = []
    for x_unit, members in groups.items():
        x_column, _y_column, shared, *_rest = members[0]
        x_name = _quantity(x_column)[0]
        channels = []
        for own_x, y_column, x_values, y_values, error_column, e_values in members:
            same = len(x_values) == len(shared) and np.array_equal(x_values, shared)
            meta = {"Data book": book_name, "Sheet": sheet.name, "Column": y_column.header,
                    "X column": own_x.header if own_x is not None else "row numbers"}
            if y_column.comments:
                meta["Comments"] = y_column.comments
            if y_column.formula:
                meta["Formula"] = f"{y_column.name} = {y_column.formula}"
            if error_column is not None:
                meta["Error bars"] = error_column.header
                meta[ERRORS_META] = np.abs(e_values)
            channels.append(Channel(name=y_column.title(), unit=_quantity(y_column)[1], data=y_values,
                                    x=None if same else x_values, meta=meta))
        names = ", ".join(y.name for _x, y, *_rest in members)
        against = sorted({x.header if x is not None else "row numbers" for x, *_rest in members})
        datasets.append(SpectrumData(
            name=f"{book_name} ({sheet.name}: {names})", source_path=Path(book_file_name(book_name)),
            source_format="Data book", x=Axis(name=x_name, unit=x_unit, values=shared), channels=channels,
            info={"From": f"{book_name} ▸ {sheet.name}", "Columns": f"{names} against {', '.join(against)}"}))
    return datasets


# A plot in several panels (Data book tool bar ▸ Multi-panel plots): the dataset's info gives their layout, each curve's
# meta its panel — a window of panels draws them so (:mod:`..gui.panels_window`); kept in the dataset, its files and
# sessions open it in panels again
PANELS_INFO = "Panels"               # "rows × columns"
PANEL_LAYOUT_INFO = "Panel layout"   # "stacked": one column sharing its X axis, without gaps; "grid": apart
PANEL_META = "Panel"                 # the curve's panel, from 1 (row by row)
MAX_PANELS = 36                      # rows × columns at most
_PANELS = re.compile(r"^\s*(\d+)\s*[×x]\s*(\d+)\s*$")


def share_out(curves: int, panels: int) -> list[int]:
    """The panel (from 0) of each of ``curves`` curves in ``panels`` panels, in order: one curve each (the panels
    after the last curve empty), or more curves than panels shared out in order (the first panels one more)."""
    panels = max(1, panels)
    if curves <= panels:
        return list(range(curves))
    each, extra = divmod(curves, panels)
    return [p for p in range(panels) for _ in range(each + (1 if p < extra else 0))]


def with_panels(dataset: SpectrumData, rows: int, columns: int, stacked: bool = False,
                panels: list[int] | None = None) -> SpectrumData:
    """``dataset`` drawn in ``rows`` × ``columns`` panels (``stacked``: one column sharing its X axis), curve k in
    panel ``panels[k]`` (from 0; default: :func:`share_out`).  A copy; the curves themselves unchanged."""
    rows, columns = max(1, int(rows)), max(1, int(columns))
    if rows * columns > MAX_PANELS:
        raise ValueError(f"at most {MAX_PANELS} panels")
    places = share_out(len(dataset.channels), rows * columns) if panels is None else list(panels)
    channels = [replace(channel, meta={**channel.meta, PANEL_META: min(max(int(place), 0), rows * columns - 1) + 1})
                for channel, place in zip(dataset.channels, places)]
    info = {**dataset.info, PANELS_INFO: f"{rows} × {columns}", PANEL_LAYOUT_INFO: "stacked" if stacked else "grid"}
    return replace(dataset, channels=channels, info=info)


def panel_layout(dataset) -> tuple[int, int, bool] | None:
    """(rows, columns, stacked) of a dataset to draw in panels (:func:`with_panels`), else None."""
    match = _PANELS.match(str(getattr(dataset, "info", {}).get(PANELS_INFO, "")))
    if not isinstance(dataset, SpectrumData) or match is None:
        return None
    rows, columns = max(1, int(match.group(1))), max(1, int(match.group(2)))
    if rows * columns > MAX_PANELS:
        return None
    return rows, columns, str(dataset.info.get(PANEL_LAYOUT_INFO, "")) == "stacked"


def panel_of(channel: Channel, panels: int) -> int:
    """The panel (from 0) a curve is drawn in, among ``panels`` (the first one when it has none)."""
    try:
        return min(max(int(channel.meta.get(PANEL_META, 1)) - 1, 0), max(panels, 1) - 1)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------------------------- tables and files
def sheet_from_columns(name: str, titles: list[str] | None, rows: list[list[float | str | None]],
                       x_columns: Iterable[int] = (0,), units: list[str] | None = None) -> Sheet:
    """A sheet ``name`` of the table ``rows`` (rows of cells), its columns named by ``titles`` ("Bias (mV)": the long
    name Bias, the units mV — :func:`header_parts`; ``units``: given apart instead), the columns ``x_columns`` X
    columns, the others Y."""
    width = max([len(row) for row in rows] + [len(titles or []), len(units or []), 1])
    sheet = Sheet(name=name, columns=[])
    x_columns = set(x_columns)
    for k in range(width):
        column = sheet.add_column("x" if k in x_columns else "y")
        title = titles[k] if titles and k < len(titles) else ""
        written = (units[k] if units and k < len(units) else "").strip()
        if len(written) >= 2 and written[0] + written[-1] in ("()", "[]"):  # ("(V)" on a line of units)
            written = written[1:-1].strip()
        column.long_name, column.units = (title.strip(), written) if written else header_parts(title)
        for row, cells in enumerate(rows):
            if k < len(cells):
                column.set_cell(row, cells[k])
    sheet.ensure_rows(sheet.used_rows() + 1)
    return sheet


def sheet_text(sheet: Sheet, delimiter: str = ",") -> str:
    """The sheet as text (File: Export): a first line of the columns' titles with their units ("Bias (mV)"; the
    short name when a column has none), then its rows — every digit of the numbers, empty cells empty.  ``delimiter``
    "," (CSV: fields holding a comma or quotes are quoted) or a tab."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
    writer.writerow([f"{c.title()} ({c.units})" if c.units.strip() else c.title() for c in sheet.columns])
    for row in range(sheet.used_rows()):
        writer.writerow([cell_text(column.cell(row), 17) for column in sheet.columns])
    return buffer.getvalue()


def book_file_name(text: str) -> str:
    """``text`` as a file name (a curve window's "file": the book's name)."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .") or "Data book"
