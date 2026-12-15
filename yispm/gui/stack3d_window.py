# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The 3D view of a QPI or gate imaging window in a window of its own (*Create window* under its 3D view): the maps
stacked along the energy or the gate in perspective — a waterfall of maps —, the line cut on each and its dispersion
as a sheet through the stack, as they were shown.

A :class:`Stack3DWindow` keeps the maps as shown (their processing and normalisation), the frame, the cut and how its
dispersion was shown (:meth:`.qpi_window.QPIWindow.stack3d_dataset`), so that it is drawn again from its own data:
turned, tilted, zoomed and moved with the mouse, the number of maps, the height, the opacity, the sheet, the
projection (its own controls), the map outlined (the slider) and the palette (Image tool bar ▸ Palette setting is the
map windows'; here: the source window's palette, kept) — independent of the window it came from.  Edit ▸ Copy and File
▸ Save As take the picture (PNG, TIFF, JPEG) or the window itself (SPM processed data); sessions and Edit ▸ Paste
open it again as it was.
"""

from __future__ import annotations

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..core.data import GridData
from ..core.units import format_quantity
from ..processing import data_levels, robust_levels
from .colormaps import colormap_state, lookup_table, restore_colormap
from .data_windows import DataWindow
from .qpi_window import dispersion_image, spread_indices, stack_scene_of
from .stack3d import STACK3D_FORMAT, Stack3DPanel, Stack3DSettings, StackScene
from . import representation


def is_stack3d(dataset) -> bool:
    """A 3D view kept as a window of its own (:meth:`.qpi_window.QPIWindow.stack3d_dataset`)."""
    return isinstance(dataset, GridData) and (dataset.source_format == STACK3D_FORMAT
                                              or STACK3D_FORMAT in (dataset.metadata or {}))


class Stack3DWindow(DataWindow):
    """A 3D view of maps stacked along an axis, in a window of its own (see the module's description)."""

    preferred_size = (760, 720)
    lockin_offered = False
    x_offset_supported = False

    def __init__(self, dataset: GridData, parent=None):
        super().__init__(dataset, parent)
        self.view_settings = dict((dataset.metadata or {}).get(STACK3D_FORMAT) or {})
        values = np.asarray(dataset.sweep.values, dtype=float)
        order = np.argsort(np.where(np.isfinite(values), values, np.inf), kind="stable")
        self.v = values[order]
        self.cube = np.asarray(dataset.channels[0].data, dtype=float)[:, :, order]
        self.colormap_name = representation.current().palette_name()
        self.reversed_colours = False
        self._dispersion: tuple | None = None  # (places, picture, extent): made once
        count = len(self.v)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, max(count - 1, 0))
        self.slider.setValue(int(np.clip(self.view_settings.get("current", count // 2), 0, max(count - 1, 0))))
        self.slider.setToolTip(f"The map outlined in red: its {dataset.sweep.name.lower()}")
        self.slider_label = QtWidgets.QLabel()
        self.slider_label.setMinimumWidth(80)
        self.panel = Stack3DPanel(self.stack_scene)
        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(QtWidgets.QLabel(f"Outlined map ({dataset.sweep.name}):"))
        bar.addWidget(self.slider, 1)
        bar.addWidget(self.slider_label)
        layout = QtWidgets.QVBoxLayout(self.view)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(bar)
        layout.addWidget(self.panel, 1)
        self.slider.valueChanged.connect(self._on_slider)
        self.panel.changed.connect(self.refresh)
        self._on_slider(self.slider.value())
        self.update_title()
        self.update_processing_label()

    # ------------------------------------------------------------------ the scene
    def title_details(self) -> str:
        sweep = self.dataset.sweep
        if not len(self.v):
            return "3D view"
        return (f"3D view of {len(self.v)} maps, {sweep.name} {format_quantity(float(self.v[0]), sweep.unit, 4)} … "
                f"{format_quantity(float(self.v[-1]), sweep.unit, 4)}")

    def processing_steps(self) -> list[str]:
        text = str(self.dataset.info.get("Processing", ""))
        return [text] if text else []

    def _levels(self, values: np.ndarray) -> tuple[float, float]:
        """The colour range of a map: the source window's for every map (its movie palette), else each map's own
        (without the most extreme values for maps of grids and q-space, as there)."""
        levels = self.view_settings.get("levels")
        if levels:
            return float(levels[0]), float(levels[1])
        return robust_levels(values) if self.view_settings.get("robust") else data_levels(values)

    def _cut(self) -> tuple | None:
        """(start, end) of the line cut and its dispersion as shown: (picture, extent, (first, last place), levels);
        None without a cut."""
        cut = self.view_settings.get("cut") or {}
        rect = self.view_settings.get("rect")
        if not cut or not rect or len(self.v) < 1:
            return None
        start, end = tuple(cut["start"]), tuple(cut["end"])
        if self._dispersion is None:
            places, picture, extent = dispersion_image(
                self.cube, self.v, tuple(rect), start, end, int(cut.get("width", 1)), bool(cut.get("centred", False)),
                bool(cut.get("averaged", False)), str(cut.get("normalisation", "none")))
            self._dispersion = (places, picture, extent)
        places, picture, extent = self._dispersion
        if len(places) < 2:
            return None
        levels = cut.get("levels") or robust_levels(picture)
        return (start, end), (picture, extent, (float(places[0]), float(places[-1])),
                              (float(levels[0]), float(levels[1])))

    def stack_scene(self) -> StackScene:
        """What the 3D view draws: the maps of the window (those its *Maps* spreads, and the one outlined), its cut
        and the sheet of the dispersion."""
        rect = tuple(self.view_settings.get("rect") or (0.0, 0.0, float(self.cube.shape[1]), float(self.cube.shape[0])))
        sweep = self.dataset.sweep
        index = int(self.slider.value())
        cut = self._cut()
        return stack_scene_of(self.cube, self.v, spread_indices(len(self.v), self.panel.settings.slices, index), rect,
                              lookup_table(self.colormap_name, reverse=self.reversed_colours), self._levels,
                              float(self.v[index]) if len(self.v) else None, (sweep.name, sweep.unit),
                              cut[0] if cut else None, cut[1] if cut else None)

    def refresh(self, *_args) -> None:
        self.panel.view.refresh()

    def _on_slider(self, index: int) -> None:
        if len(self.v):
            self.slider_label.setText(format_quantity(float(self.v[int(index)]), self.dataset.sweep.unit))
        self.refresh()

    # ------------------------------------------------------------------ copying, saving
    def picture_view(self) -> QtWidgets.QWidget:
        """The 3D view: what Edit ▸ Copy and File ▸ Save As (pictures) take."""
        return self.panel.view

    def main_plot_widget(self) -> QtWidgets.QWidget:
        """The 3D view alone (View ▸ Grid Workspace ▸ Show only the data plots)."""
        return self.panel.view

    def data_text(self, plot, digits: int = 6, header: bool = True) -> tuple[str, str]:
        raise ValueError("A 3D view has no table of numbers: copy or save it as a picture")

    # ------------------------------------------------------------------ display settings
    def set_colormap(self, name: str) -> None:
        self.colormap_name = name
        self.refresh()

    def set_colours_reversed(self, reverse: bool) -> None:
        self.reversed_colours = bool(reverse)
        self.refresh()

    def view_state(self) -> dict:
        state = super().view_state()
        state.update(colormap=self.colormap_name, palette=colormap_state(self.colormap_name),
                     reverse=self.reversed_colours, stack3d=self.panel.settings.to_dict(),
                     sweep_index=int(self.slider.value()))
        return state

    def apply_view_state(self, state: dict) -> None:
        self.colormap_name = restore_colormap(state.get("colormap", self.colormap_name), state.get("palette"))
        self.reversed_colours = bool(state.get("reverse", False))
        if state.get("stack3d"):
            self.panel.set_settings(Stack3DSettings.from_dict(state["stack3d"]))
        if "sweep_index" in state:
            self.slider.setValue(int(np.clip(state["sweep_index"], 0, self.slider.maximum())))
        super().apply_view_state(state)
        self.refresh()
