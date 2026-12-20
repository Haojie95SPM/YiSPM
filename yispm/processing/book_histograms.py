# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Histograms of the columns of a data book (Data book tool bar ▸ Histogram plots), no GUI code: the bins, the counts
and what is drawn with them, as datasets of curves (:class:`.data.SpectrumData`) whose channels say how they are
drawn (:data:`ROLE_META`: the window of curves then draws them so, with its Curve drawn settings).

* Bins (:func:`bin_edges`) shared by the columns plotted together: their width a round number (1, 2, 2.5 or 5 times a
  power of ten) near the Freedman–Diaconis width 2·IQR / n^(1/3) — Sturges' (max − min) / (log2 n + 1) when the
  quartiles meet —, the edges on multiples of it, at most :data:`MAX_BINS` bins.  A value on an edge counts in the bin
  above it (the last edge: in the last bin).
* The kinds (:data:`HISTOGRAM_KINDS`): bars of the counts of each column (several columns: over one another), with a
  rug (a tick at each value), with the cumulative percentage (against a second axis, from 0 % at the first edge to
  100 % at the last), one column per panel, with the normal distribution of the column's mean and standard deviation
  (scaled to the counts: N × bin width × density), the normal curves and rugs alone, the counts written above the
  bars, the columns stacked (each column's bars on top of those before it), and a population pyramid (two columns:
  bars to the left and to the right of a vertical axis of their values).
* The values in SI units (a column in nm counted in metres: the bins of a plot in nm), each column's rows chosen.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ..core.data import Axis, Channel, SpectrumData
from ..core.databook import Sheet, book_file_name
from ..core.units import format_quantity, parse_unit

# How a channel of a histogram plot is drawn (its meta): one of ROLES
ROLE_META = "Drawn as"
ROLES = ("bars", "labelled bars", "horizontal bars", "rug", "line", "cumulative")
MAX_BINS = 200
CURVE_POINTS = 241           # points of a normal distribution curve
COUNT = "Count"              # the quantity of the counts (their axis's title)
CUMULATIVE = "Cumulative percentage"
# key -> name (Data book tool bar ▸ Histogram plots, in this order)
HISTOGRAM_KINDS = {
    "histogram": "Histogram", "histogram_rug": "Histogram + Rug",
    "histogram_probabilities": "Histogram + Probabilities", "histogram_panels": "Multi-Panel Histogram",
    "distribution": "Distribution", "distribution_rug": "Distribution + Rug",
    "histogram_labels": "Histogram with Labels", "histogram_stacked": "Stacked Histograms",
    "pyramid": "Population Pyramid"}


def nice_width(width: float) -> float:
    """The round width (1, 2, 2.5 or 5 × 10^n) at least ``width``."""
    if not math.isfinite(width) or width <= 0:
        return 1.0
    base = 10.0 ** math.floor(math.log10(width))
    for factor in (1.0, 2.0, 2.5, 5.0, 10.0):
        if width <= factor * base * (1 + 1e-9):
            return factor * base
    return 10.0 * base


def bin_edges(samples: list[np.ndarray]) -> np.ndarray:
    """The edges of the bins of ``samples`` together (see the module).  Raises ValueError without any number."""
    values = np.concatenate([np.asarray(s, dtype=float).ravel() for s in samples] or [np.empty(0)])
    values = values[np.isfinite(values)]
    if not values.size:
        raise ValueError("the columns chosen hold no numbers")
    low, high = float(values.min()), float(values.max())
    if high <= low:  # one value: one bin around it
        width = nice_width(abs(low) / 10) if low else 1.0
        return np.array([low - width / 2, low + width / 2])
    n = values.size
    q1, q3 = np.percentile(values, [25, 75])
    width = 2 * (q3 - q1) / n ** (1 / 3) if q3 > q1 else (high - low) / (math.log2(n) + 1)
    width = nice_width(max(width, (high - low) / MAX_BINS))
    while True:
        start, stop = math.floor(low / width) * width, math.ceil(high / width) * width
        count = max(1, int(round((stop - start) / width)))
        if count <= MAX_BINS:
            break
        width = nice_width(width * 1.01)
    edges = start + np.arange(count + 1) * width
    if edges[-1] < high:  # (rounding)
        edges = np.append(edges, edges[-1] + width)
    return edges


def counts(values: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """The number of finite ``values`` in each bin."""
    values = np.asarray(values, dtype=float)
    return np.histogram(values[np.isfinite(values)], bins=edges)[0].astype(float)


def normal_curve(values: np.ndarray, edges: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """The normal distribution of the values' mean and standard deviation (of a sample) scaled to their counts
    (N × bin width × density), over the bins and 3.5 SD around the mean; None for fewer than 2 values or SD 0."""
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values)]
    if values.size < 2:
        return None
    mean, sd = float(values.mean()), float(values.std(ddof=1))
    if not sd > 0:
        return None
    width = float(np.median(np.diff(edges)))
    x = np.linspace(min(edges[0], mean - 3.5 * sd), max(edges[-1], mean + 3.5 * sd), CURVE_POINTS)
    return x, values.size * width * np.exp(-0.5 * ((x - mean) / sd) ** 2) / (sd * math.sqrt(2 * math.pi))


def column_values(sheet: Sheet, index: int, rows: tuple[int, int] | None = None) -> tuple[np.ndarray, str, float]:
    """(the numbers of column ``index`` in SI units over ``rows`` (first, last; from 0, default all), its SI unit, the
    factor to SI)."""
    column = sheet.columns[index]
    factor, unit = parse_unit(column.units)
    values = column.numbers()
    if rows is not None:
        values = values[max(0, rows[0]):rows[1] + 1]
    return values * factor, unit, factor


def _channel(name: str, unit: str, data: np.ndarray, role: str, signal: str, x: np.ndarray | None = None,
             **meta) -> Channel:
    return Channel(name=name, unit=unit, data=np.asarray(data, dtype=float), x=None if x is None else np.asarray(x),
                   meta={ROLE_META: role, "Signal": signal, **meta})


def histogram_datasets(book_name: str, sheet: Sheet, columns: list[int], kind: str,
                       rows: tuple[int, int] | None = None) -> list[SpectrumData]:
    """The histogram plot ``kind`` (:data:`HISTOGRAM_KINDS`) of the ``columns`` of ``sheet`` (their rows ``rows``): a
    dataset of curves for each unit of the columns (columns in one unit share their bins); a population pyramid takes
    the first two columns of one unit.  Columns without numbers are left out.  Raises ValueError when nothing can be
    drawn (no numbers; a pyramid without two columns of one unit)."""
    if kind not in HISTOGRAM_KINDS:
        raise ValueError(f"unknown histogram {kind!r}")
    groups: dict[str, list[tuple[int, np.ndarray]]] = {}
    for index in columns:
        values, unit, _factor = column_values(sheet, index, rows)
        if np.isfinite(values).any():
            groups.setdefault(unit, []).append((index, values[np.isfinite(values)]))
    if kind == "pyramid":
        pairs = [members[:2] for members in groups.values() if len(members) >= 2]
        if not pairs:
            raise ValueError("a population pyramid takes two columns of numbers (in the same units)")
        groups = {next(u for u, m in groups.items() if m[:2] == pairs[0]): pairs[0]}
    if not groups:
        raise ValueError("the columns chosen hold no numbers")
    datasets = []
    for unit, members in groups.items():
        edges = bin_edges([values for _index, values in members])
        datasets.append(_dataset(book_name, sheet, members, unit, edges, kind))
    return datasets


def _dataset(book_name: str, sheet: Sheet, members: list[tuple[int, np.ndarray]], unit: str, edges: np.ndarray,
             kind: str) -> SpectrumData:
    centres = (edges[:-1] + edges[1:]) / 2
    width = float(edges[1] - edges[0])
    titles = {sheet.columns[index].title() for index, _values in members}
    quantity = titles.pop() if len(titles) == 1 else "Value"  # (the quantity counted: the columns' common name)
    bins = f"{len(centres)} bins of {format_quantity(width, unit)} from {format_quantity(edges[0], unit)}"
    channels: list[Channel] = []
    stacked = np.zeros(len(centres))
    for index, values in members:
        column = sheet.columns[index]
        title = column.title()
        meta = {"Data book": book_name, "Sheet": sheet.name, "Column": column.header, "Values": str(values.size),
                "Bins": bins}
        number = counts(values, edges)
        if kind == "pyramid":
            side = -1.0 if not channels else 1.0  # (the first column to the left)
            channels.append(_channel(title, unit, centres, "horizontal bars", quantity, x=side * number, **meta))
            continue
        if kind == "histogram_stacked":
            stacked = stacked + number
            channels.append(_channel(title, "", stacked.copy(), "bars", COUNT,
                                     **meta, Stacked="its counts on top of those of the columns before it"))
            continue
        if kind != "distribution_rug":
            channels.append(_channel(title, "", number, "labelled bars" if kind == "histogram_labels" else "bars",
                                     COUNT, **meta))
        if kind == "histogram_probabilities":
            percent = np.concatenate([[0.0], np.cumsum(number)]) / max(number.sum(), 1) * 100
            channels.append(_channel(f"{title} (cumulative)", "%", percent, "cumulative", CUMULATIVE, x=edges, **meta))
        if kind in ("distribution", "distribution_rug"):
            curve = normal_curve(values, edges)
            if curve is not None:
                mean, sd = float(values.mean()), float(values.std(ddof=1))
                channels.append(_channel(f"{title} (normal)", "", curve[1], "line", COUNT, x=curve[0], **meta,
                                         Mean=format_quantity(mean, unit, 6), SD=format_quantity(sd, unit, 6)))
        if kind in ("histogram_rug", "distribution_rug"):
            channels.append(_channel(f"{title} (rug)", "", np.zeros(values.size), "rug", COUNT, x=np.sort(values),
                                     **meta))
    if kind == "histogram_stacked":
        channels.reverse()  # (the highest stack first: the bars of each column then show above those before it)
    names = ", ".join(sheet.columns[index].name for index, _values in members)
    x_axis = Axis(name=COUNT, unit="", values=channels[0].x) if kind == "pyramid" else \
        Axis(name=quantity, unit=unit, values=centres)
    return SpectrumData(
        name=f"{book_name} ({sheet.name}: {HISTOGRAM_KINDS[kind]} of {names})",
        source_path=Path(book_file_name(book_name)), source_format="Data book", x=x_axis, channels=channels,
        info={"From": f"{book_name} ▸ {sheet.name}", "Plot": HISTOGRAM_KINDS[kind], "Columns": names, "Bins": bins})
