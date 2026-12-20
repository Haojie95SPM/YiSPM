# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Statistics of the columns and rows of a data book (Data book tool bar ▸ Statistics on Columns / on Rows), no GUI
code.

* :func:`column_statistics`: a new sheet with one row per column chosen — its name, long name and units, then the
  number of values (N), the missing ones (empty cells and texts up to its last value), mean, standard deviation (of a
  sample, n − 1), standard error of the mean (SD/√N), minimum, median, maximum, range and sum.  A table of values,
  computed once (it does not follow later changes; Statistics on Columns again makes another).
* :func:`row_statistics`: the columns that Statistics on Rows adds to the sheet — the mean, SD (an error column: a plot
  of the mean has its error bars), SE, minimum, maximum and number of values of each row of the columns chosen, as
  formulas (:mod:`.book_formulas`: ``rowmean(B, C)``…), so that they follow the values as they change.
"""

from __future__ import annotations

import math

import numpy as np

from ..core.databook import Sheet
from .book_formulas import sample_std

# (long name, its role) of the columns of a sheet of column statistics after the three columns of labels
COLUMN_STATISTICS: tuple[tuple[str, str], ...] = (
    ("N", "y"), ("Missing", "y"), ("Mean", "y"), ("SD", "y"), ("SE of mean", "y"), ("Minimum", "y"), ("Median", "y"),
    ("Maximum", "y"), ("Range", "y"), ("Sum", "y"))
# (long name, formula with {columns}, its role) of the columns Statistics on Rows adds
ROW_STATISTICS: tuple[tuple[str, str, str], ...] = (
    ("Mean", "rowmean({columns})", "y"), ("SD", "rowstd({columns})", "yerr"),
    ("SE of mean", "rowstd({columns})/sqrt(rowcount({columns}))", "none"), ("Minimum", "rowmin({columns})", "none"),
    ("Maximum", "rowmax({columns})", "none"), ("N", "rowcount({columns})", "none"))


def statistics_of(values: np.ndarray, length: int) -> list[float]:
    """The values of :data:`COLUMN_STATISTICS` of a column's numbers ``values`` (NaN: none), ``length`` rows long."""
    known = np.asarray(values, dtype=float)
    known = known[np.isfinite(known)]
    n = known.size
    if not n:
        return [0.0, float(length)] + [math.nan] * (len(COLUMN_STATISTICS) - 2)
    sd = sample_std(known)
    se = sd / math.sqrt(n) if math.isfinite(sd) else math.nan
    low, high = float(known.min()), float(known.max())
    return [float(n), float(length - n), float(known.mean()), sd, se, low, float(np.median(known)), high, high - low,
            float(known.sum())]


def column_statistics(sheet: Sheet, columns: list[int], name: str) -> Sheet:
    """A new sheet ``name``: the statistics of the columns ``columns`` of ``sheet`` (see the module), one row each."""
    result = Sheet(name=name, columns=[])
    for long_name in ("Column", "Long Name", "Units"):
        result.add_column("label").long_name = long_name
    for long_name, role in COLUMN_STATISTICS:
        result.add_column(role).long_name = long_name
    for row, index in enumerate(columns):
        column = sheet.columns[index]
        result.columns[0].set_cell(row, column.header)
        result.columns[1].set_cell(row, column.long_name or None)
        result.columns[2].set_cell(row, column.units or None)
        for k, value in enumerate(statistics_of(column.numbers(), column.length())):
            result.columns[3 + k].set_cell(row, value if math.isfinite(value) else None)
    result.ensure_rows(len(columns) + 1)
    return result


def row_statistics(names: list[str]) -> list[tuple[str, str, str]]:
    """(long name, formula, role) of each column Statistics on Rows adds for the columns ``names`` (short names)."""
    joined = ", ".join(names)
    return [(long_name, formula.format(columns=joined), role) for long_name, formula, role in ROW_STATISTICS]
