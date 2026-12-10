# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tree view showing a dataset's summary, channels, per-point parameters (grids) and full file header (grouped as the
reader keeps it, e.g. by module)."""

from __future__ import annotations

from typing import Any

import numpy as np
from PySide6 import QtWidgets

from ..core.data import SPMData
from ..core.units import format_quantity, parse_unit

_MAX_LIST_ITEMS = 20


def format_value(value: Any) -> str:
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], str) \
            and isinstance(value[0], (int, float, np.floating)):
        return format_quantity(float(value[0]), value[1])
    if isinstance(value, (list, np.ndarray)) and len(value) > _MAX_LIST_ITEMS:
        shown = ", ".join(str(v) for v in list(value)[:_MAX_LIST_ITEMS])
        return f"[{shown}, ...] ({len(value)} values)"
    if isinstance(value, list) and all(isinstance(v, (str, int, float)) for v in value):
        return "; ".join(str(v) for v in value)  # (a list of a file's header, e.g. its channels)
    return str(value)


def _value_range(data: np.ndarray, unit: str) -> str:
    """"lowest … highest" of values (one value: it alone), e.g. "−112.8 nm … −110.2 nm"; "no value" without one."""
    values = np.asarray(data, dtype=float)
    values = values[np.isfinite(values)]
    if not values.size:
        return "no value"
    low, high = float(values.min()), float(values.max())
    factor, si = parse_unit(unit)
    if low == high:
        return format_quantity(low * factor, si)
    return f"{format_quantity(low * factor, si)} … {format_quantity(high * factor, si)}"


class MetadataView(QtWidgets.QTreeWidget):
    def __init__(self, dataset: SPMData, parent=None):
        super().__init__(parent)
        self.setColumnCount(2)
        self.setHeaderLabels(["Parameter", "Value"])
        self.setAlternatingRowColors(True)
        # No uniform row heights: comments may span several lines.

        general = self._add_node(self, "General", {
            "File": str(dataset.source_path),
            "Format": dataset.source_format,
            "Content": dataset.summary(),
            **dataset.info,
        })
        channels = QtWidgets.QTreeWidgetItem(self, ["Channels", str(len(dataset.channels))])
        for ch in dataset.channels:
            details = {"Unit": ch.unit, "Shape": "×".join(str(s) for s in ch.data.shape), **ch.meta}
            self._add_node(channels, ch.label, details)
        parameters = getattr(dataset, "parameters", None) or []  # a grid's values recorded at each point (X, Y, Z...)
        if parameters:
            node = QtWidgets.QTreeWidgetItem(self, ["Per-point parameters", str(len(parameters))])
            for parameter in parameters:
                QtWidgets.QTreeWidgetItem(node, [parameter.name, _value_range(parameter.data, parameter.unit)])
        header = self._add_node(self, "File header", dataset.metadata)
        general.setExpanded(True)
        channels.setExpanded(True)
        header.setExpanded(False)
        self.resizeColumnToContents(0)

    def _add_node(self, parent, title: str, values: dict) -> QtWidgets.QTreeWidgetItem:
        node = QtWidgets.QTreeWidgetItem(parent, [title, ""])
        for key, value in values.items():
            if isinstance(value, dict):
                self._add_node(node, str(key), value)
            else:
                item = QtWidgets.QTreeWidgetItem(node, [str(key), format_value(value)])
                item.setToolTip(1, item.text(1))
        return node
