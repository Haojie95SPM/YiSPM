# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Miscellaneous ▸ Synthetic image ▸ Moiré lattice (user's wish): the panel of the model and its
materials.

* :class:`MaterialLibrary` - the materials: the program's (:data:`.lattices.PRESETS`) and the user's own (kept in the
  settings, saved to and read from ``*.json`` files to share them)
* :class:`MaterialsDialog` - Materials...: the list of materials, the editor of the user's own (name, the kind of lattice
  or two vectors of one's own, the sites of the cell with their weights, a picture of it), New, Copy, Delete, Import,
  Export
* :class:`MoirePanel` - the page of the model: the layers (top first: material, twist, strains, shift, height), the
  contrast; the commensurate angles of two layers (the search, the moiré period against the twist with the twist
  dragged on it, the supercells found — a double click applies one); the twist series (a movie)
* :func:`layer_colours` - the layers drawn in colours, the top one over the others (the supercell applied outlined)

The computations are in :mod:`yispm.processing.moire`.
"""

from __future__ import annotations

import dataclasses
import json
import math
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..processing import moire, synthesis
from ..processing.lattices import BASES, EQUAL_SIDES, FIXED_ANGLE, KINDS, PRESETS, Material, material_of_kind
from . import colormaps, language
from . import graph_colours
from .image_tools import ImagePreview

NM = 1e-9
MATERIALS_KEY = "synthetic/materials"
FILE_VERSION = 1
LAYER_COLOURS = ((235, 75, 55), (45, 125, 235), (40, 175, 85), (240, 175, 25), (155, 75, 205), (25, 175, 175),
                 (205, 95, 145), (135, 135, 135))
LAYER_COLUMNS = ("#", "Material", "Twist (°)", "Strain (%)", "Height")
RESULT_COLUMNS = ("Twist (°)", "Supercell (nm)", "Atoms", "Moiré (nm)", "Strain (%)")
DEFAULT_LAYERS = ({"material": "Graphene", "twist": 0.0, "height": 50.0},
                  {"material": "Graphene", "twist": 5.0, "height": 20.0})
LAYER_DEFAULTS = {"material": "Graphene", "twist": 0.0, "strain": 0.0, "uniaxial": 0.0, "direction": 0.0,
                  "poisson": moire.POISSON, "shift_x": 0.0, "shift_y": 0.0, "height": 20.0}
CURVE_POINTS = 721


def _spin(low: float, high: float, value: float, decimals: int = 3, suffix: str = "", tip: str = "",
          step: float = 1.0) -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setDecimals(decimals)
    spin.setSingleStep(step)
    spin.setValue(value)
    spin.setSuffix(suffix)
    spin.setToolTip(tip)
    spin.setKeyboardTracking(False)
    return spin


def _int_spin(low: int, high: int, value: int, tip: str = "") -> QtWidgets.QSpinBox:
    spin = QtWidgets.QSpinBox()
    spin.setRange(low, high)
    spin.setValue(value)
    spin.setToolTip(tip)
    spin.setKeyboardTracking(False)
    return spin


def _grid(rows: list[tuple]) -> QtWidgets.QGridLayout:
    """A form of two columns: each row (label, widget[, label, widget]); a widget may be a layout."""
    grid = QtWidgets.QGridLayout()
    grid.setHorizontalSpacing(6)
    for row, cells in enumerate(rows):
        for k in range(0, len(cells), 2):
            label, widget = cells[k], cells[k + 1]
            column = 3 * (k // 2)
            span = 4 if len(cells) == 2 else 1
            if label:
                grid.addWidget(QtWidgets.QLabel(label), row, column)
            if isinstance(widget, QtWidgets.QLayout):
                grid.addLayout(widget, row, column + 1, 1, span)
            else:
                grid.addWidget(widget, row, column + 1, 1, span)
    grid.setColumnMinimumWidth(2, 10)
    grid.setColumnStretch(1, 1)
    grid.setColumnStretch(4, 1)
    return grid


class _NumberItem(QtWidgets.QTableWidgetItem):
    """A cell of the results: its text, sorted by its number."""

    def __init__(self, text: str, number: float, row: int):
        super().__init__(text)
        self.number = number if math.isfinite(number) else math.inf
        self.setData(QtCore.Qt.ItemDataRole.UserRole, row)

    def __lt__(self, other) -> bool:  # (sorting by a column)
        return self.number < getattr(other, "number", math.inf)


def _table(columns: tuple[str, ...]) -> QtWidgets.QTableWidget:
    table = QtWidgets.QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(list(columns))
    table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(24)
    table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
    return table


# ------------------------------------------------------------------------------------------------ the library
class MaterialLibrary(QtCore.QObject):
    """The materials: the program's (fixed) and the user's own (kept in ``store``)."""

    changed = QtCore.Signal()

    def __init__(self, store: QtCore.QSettings | None = None, parent=None):
        super().__init__(parent)
        self.store = store
        self.custom: list[Material] = []
        text = store.value(MATERIALS_KEY, "", type=str) if store is not None else ""
        if text:
            try:
                self.custom = read_materials(text)
            except ValueError:
                self.custom = []

    def all(self) -> list[Material]:
        return list(PRESETS) + list(self.custom)

    def names(self) -> list[str]:
        return [m.name for m in self.all()]

    def get(self, name: str) -> Material | None:
        return next((m for m in self.all() if m.name == name), None)

    def is_custom(self, name: str) -> bool:
        return any(m.name == name for m in self.custom)

    def free_name(self, name: str) -> str:
        """``name``, or with a number after it if a material has it already."""
        taken = set(self.names())
        if name not in taken:
            return name
        k = 2
        while f"{name} ({k})" in taken:
            k += 1
        return f"{name} ({k})"

    def save(self, material: Material, replacing: str | None = None) -> Material:
        """Keep ``material`` among the user's own (in place of ``replacing``); ValueError if it is not one or its name
        is a material of the program's."""
        material = Material.from_dict(material.to_dict())
        if any(m.name == material.name for m in PRESETS):
            raise ValueError(f"“{material.name}” is a material of the program: choose another name")
        place = next((k for k, m in enumerate(self.custom) if m.name in (replacing, material.name)), None)
        others = [m for m in self.custom if m.name not in (replacing, material.name)]
        others.insert(len(others) if place is None else min(place, len(others)), material)
        self.custom = others
        self._store()
        return material

    def delete(self, name: str) -> None:
        self.custom = [m for m in self.custom if m.name != name]
        self._store()

    def import_text(self, text: str) -> list[Material]:
        """The materials of a file's text added to the user's own (names already taken: numbered)."""
        added = []
        for material in read_materials(text):
            material.name = self.free_name(material.name)
            self.custom.append(material)
            added.append(material)
        self._store()
        return added

    def _store(self) -> None:
        if self.store is not None:
            self.store.setValue(MATERIALS_KEY, materials_text(self.custom))
        self.changed.emit()


def materials_text(materials: list[Material]) -> str:
    """Materials as the text of a ``*.json`` file."""
    return json.dumps({"program": "YiSPM", "kind": "materials", "version": FILE_VERSION,
                       "materials": [m.to_dict() for m in materials]}, ensure_ascii=False, indent=1)


def read_materials(text: str) -> list[Material]:
    """The materials of a ``*.json`` file's text (ValueError: not such a file, or a material that is not one)."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"Not a file of materials: {exc}") from None
    items = data.get("materials") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("Not a file of materials")
    return [Material.from_dict(item) for item in items]


def material_picture(material: Material, pixels: int = 160) -> np.ndarray:
    """A small image of a material: its atoms (Gaussians as high as their weights) over about four cells."""
    size = 4.0 * max(material.a, material.b)
    frame = synthesis.Frame(size, size, pixels, pixels)
    fwhm = max(0.3 * material.nearest(), 1.5 * size / pixels)
    layer = moire.Layer(material, height=1.0)
    places, heights = synthesis.lattice_sites(layer.model(fwhm), frame)
    return synthesis.gaussian_atoms(frame, places, heights, fwhm)


# ------------------------------------------------------------------------------------------------ materials
class MaterialsDialog(QtWidgets.QDialog):
    """Materials...: the program's materials (to look at, or copy) and the user's own (to edit)."""

    def __init__(self, library: MaterialLibrary, chosen: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Materials")
        self.library = library
        self._loading = False
        self.list = QtWidgets.QListWidget()
        self.list.setMinimumWidth(210)
        self.list.setToolTip("The program's materials (to copy) and your own (to edit)")
        self.edit_name = QtWidgets.QLineEdit()
        self.combo_kind = QtWidgets.QComboBox()
        for key, text in KINDS.items():
            self.combo_kind.addItem(text, key)
        self.combo_kind.setToolTip("The kind of lattice (its angle and the sites of its cell); oblique: two vectors "
                                   "of one's own")
        self.spin_a = _spin(0.001, 1e4, 0.25, 4, " nm", "|a₁| (along X)", 0.01)
        self.spin_b = _spin(0.001, 1e4, 0.25, 4, " nm", "|a₂|", 0.01)
        self.spin_gamma = _spin(-179.0, 179.0, 60.0, 3, "°", "The angle from a₁ to a₂", 1.0)
        self.edit_note = QtWidgets.QLineEdit()
        self.edit_note.setToolTip("What the sites are, where the values come from")
        self.sites = QtWidgets.QTableWidget(0, 3)
        self.sites.setHorizontalHeaderLabels(["u (of a₁)", "v (of a₂)", "Weight"])
        self.sites.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.sites.verticalHeader().setDefaultSectionSize(24)
        self.sites.setMinimumHeight(120)
        self.sites.setToolTip("The sites of the cell: fractions u of a₁ and v of a₂, and how bright each shows "
                              "(e.g. N 1, B 0.6)")
        self.btn_add_site = QtWidgets.QPushButton("Add atom")
        self.btn_remove_site = QtWidgets.QPushButton("Remove atom")
        self.btn_kind_sites = QtWidgets.QPushButton("Sites of the kind")
        self.btn_kind_sites.setToolTip("The sites of the kind of lattice chosen (weights 1)")
        self.picture = ImagePreview(170)
        self.picture.setToolTip("The material: about four cells, each atom as high as its weight")
        self.lut = colormaps.lookup_table("Gray")
        self.label_status = QtWidgets.QLabel()
        self.label_status.setWordWrap(True)
        site_buttons = QtWidgets.QHBoxLayout()
        for button in (self.btn_add_site, self.btn_remove_site, self.btn_kind_sites):
            site_buttons.addWidget(button)
        site_buttons.addStretch(1)
        editor = QtWidgets.QVBoxLayout()
        editor.addLayout(_grid([("Name:", self.edit_name), ("Lattice:", self.combo_kind),
                                ("a:", self.spin_a, "b:", self.spin_b), ("γ:", self.spin_gamma),
                                ("Note:", self.edit_note)]))
        editor.addWidget(self.sites)
        editor.addLayout(site_buttons)
        picture_row = QtWidgets.QHBoxLayout()
        picture_row.addWidget(self.picture)
        picture_row.addWidget(self.label_status, 1)
        editor.addLayout(picture_row)
        self.btn_new = QtWidgets.QPushButton("New")
        self.btn_new.setToolTip("A material of your own")
        self.btn_copy = QtWidgets.QPushButton("Copy")
        self.btn_copy.setToolTip("A material of your own made from the one chosen (the program's are copied to edit them)")
        self.btn_delete = QtWidgets.QPushButton("Delete")
        self.btn_save = QtWidgets.QPushButton("Save")
        self.btn_save.setToolTip("Keep the changes of the material of your own chosen")
        self.btn_import = QtWidgets.QPushButton("Import")
        self.btn_import.setToolTip("Add the materials of a file (*.json), e.g. from a colleague")
        self.btn_export = QtWidgets.QPushButton("Export")
        self.btn_export.setToolTip("Save your materials to a file (*.json), to share them")
        buttons = QtWidgets.QHBoxLayout()
        for button in (self.btn_new, self.btn_copy, self.btn_delete, self.btn_save, self.btn_import, self.btn_export):
            buttons.addWidget(button)
        buttons.addStretch(1)
        close = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        buttons.addWidget(close)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(self.list)
        top.addLayout(editor, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(top, 1)
        layout.addLayout(buttons)
        self.list.currentRowChanged.connect(self._chosen)
        self.combo_kind.currentIndexChanged.connect(self._kind_changed)
        self.btn_add_site.clicked.connect(lambda: self._add_site((0.5, 0.5, 1.0)))
        self.btn_remove_site.clicked.connect(self._remove_site)
        self.btn_kind_sites.clicked.connect(self._kind_sites)
        self.btn_new.clicked.connect(self.new_material)
        self.btn_copy.clicked.connect(self.copy_material)
        self.btn_delete.clicked.connect(self.delete_material)
        self.btn_save.clicked.connect(self.save_material)
        self.btn_import.clicked.connect(lambda: self.import_file())
        self.btn_export.clicked.connect(lambda: self.export_file())
        for spin in (self.spin_a, self.spin_b, self.spin_gamma):
            spin.valueChanged.connect(self._draw)
        self._fill(chosen)

    # -- the list
    def _fill(self, chosen: str = "") -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for material in self.library.all():
            custom = self.library.is_custom(material.name)
            item = QtWidgets.QListWidgetItem(material.name if custom else f"{material.name}  (built-in)")
            item.setData(QtCore.Qt.ItemDataRole.UserRole, material.name)
            if not custom:
                font = item.font()
                font.setItalic(True)
                item.setFont(font)
            item.setToolTip(material.note or material.name)
            self.list.addItem(item)
        self.list.blockSignals(False)
        names = self.library.names()
        self.list.setCurrentRow(names.index(chosen) if chosen in names else 0)
        self._chosen()

    def current_name(self) -> str:
        item = self.list.currentItem()
        return item.data(QtCore.Qt.ItemDataRole.UserRole) if item is not None else ""

    def _chosen(self, *_args) -> None:
        material = self.library.get(self.current_name())
        if material is None:
            return
        custom = self.library.is_custom(material.name)
        self._loading = True
        try:
            self.edit_name.setText(material.name)
            self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(material.kind)))
            self.spin_a.setValue(material.a / NM)
            self.spin_b.setValue(material.b / NM)
            self.spin_gamma.setValue(material.gamma)
            self.edit_note.setText(material.note)
            self.sites.setRowCount(0)
            for site in material.basis:
                self._add_site(site)
        finally:
            self._loading = False
        for widget in (self.edit_name, self.combo_kind, self.spin_a, self.spin_b, self.spin_gamma, self.edit_note,
                       self.sites, self.btn_add_site, self.btn_remove_site, self.btn_kind_sites, self.btn_save):
            widget.setEnabled(custom)
        self.btn_delete.setEnabled(custom)
        if custom:
            self._kind_changed(keep_sites=True)
        self.label_status.setText("" if custom else "A material of the program: Copy it to change it.")
        self._draw()

    # -- the editor
    def _add_site(self, site: tuple[float, float, float]) -> None:
        row = self.sites.rowCount()
        self.sites.insertRow(row)
        for column, value in enumerate(site):
            spin = _spin(-1.0, 2.0, float(value), 4, "", "", 0.05) if column < 2 else \
                _spin(-100.0, 100.0, float(value), 3, "", "", 0.1)
            spin.setFrame(False)
            spin.valueChanged.connect(self._draw)
            self.sites.setCellWidget(row, column, spin)
        self._draw()

    def _remove_site(self) -> None:
        rows = self.sites.rowCount()
        if rows <= 1:
            return
        chosen = sorted({index.row() for index in self.sites.selectionModel().selectedRows()}) or [rows - 1]
        for row in reversed(chosen):
            if self.sites.rowCount() > 1:
                self.sites.removeRow(row)
        self._draw()

    def _kind_sites(self) -> None:
        self.sites.setRowCount(0)
        for u, v in BASES.get(self.combo_kind.currentData(), ((0.0, 0.0),)):
            self._add_site((u, v, 1.0))

    def _kind_changed(self, *_args, keep_sites: bool = False) -> None:
        kind = self.combo_kind.currentData()
        custom = self.library.is_custom(self.current_name())
        self.spin_b.setEnabled(custom and kind not in EQUAL_SIDES)
        self.spin_gamma.setEnabled(custom and kind not in FIXED_ANGLE)
        if kind in FIXED_ANGLE:
            self.spin_gamma.setValue(FIXED_ANGLE[kind])
        if kind in EQUAL_SIDES:
            self.spin_b.setValue(self.spin_a.value())
        if not keep_sites and not self._loading:
            self._kind_sites()
        self._draw()

    def edited(self) -> Material:
        """The material as the editor shows it (ValueError: why it is not one)."""
        kind = self.combo_kind.currentData()
        a = self.spin_a.value() * NM
        sites = tuple(tuple(self.sites.cellWidget(row, column).value() for column in range(3))
                      for row in range(self.sites.rowCount()))
        return Material(self.edit_name.text().strip(), a, a if kind in EQUAL_SIDES else self.spin_b.value() * NM,
                        FIXED_ANGLE.get(kind, self.spin_gamma.value()), sites, kind,
                        self.edit_note.text().strip()).checked()

    def _draw(self, *_args) -> None:
        if self._loading:
            return
        try:
            material = self.edited() if self.library.is_custom(self.current_name()) else \
                self.library.get(self.current_name())
            if material is None:
                return
            picture = material_picture(material)
        except ValueError as exc:
            self.picture.set_data(np.full((2, 2), np.nan), self.lut)
            self.label_status.setText(f"<span style='color:#b00020'>{exc}</span>")
            return
        self.picture.set_data(picture, self.lut)
        if self.library.is_custom(self.current_name()):
            self.label_status.setText(f"{len(material.basis)} site(s) a cell; nearest neighbours "
                                      f"{material.nearest() / NM:.4g} nm; {material.note}")

    # -- the buttons
    def new_material(self) -> Material:
        material = material_of_kind(self.library.free_name("My material"), "hexagonal", 0.25 * NM)
        material = self.library.save(material)
        self._fill(material.name)
        return material

    def copy_material(self) -> Material | None:
        source = self.library.get(self.current_name())
        if source is None:
            return None
        copy = Material.from_dict({**source.to_dict(), "name": self.library.free_name(f"{source.name} (copy)")})
        copy = self.library.save(copy)
        self._fill(copy.name)
        return copy

    def delete_material(self) -> None:
        name = self.current_name()
        if self.library.is_custom(name):
            self.library.delete(name)
            self._fill()

    def save_material(self) -> Material | None:
        name = self.current_name()
        if not self.library.is_custom(name):
            return None
        try:
            material = self.edited()
            if material.name != name and material.name in self.library.names():
                raise ValueError(f"A material is called “{material.name}” already")
            material = self.library.save(material, replacing=name)
        except ValueError as exc:
            self.label_status.setText(f"<span style='color:#b00020'>{exc}</span>")
            return None
        self._fill(material.name)
        self.label_status.setText(f"“{material.name}” saved.")
        return material

    def import_file(self, path: str | None = None) -> list[Material]:
        if path is None:
            path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, "Import materials", str(Path.home()),
                                                                  "Materials (*.json)")
            if not path:
                return []
        try:
            added = self.library.import_text(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self.label_status.setText(f"<span style='color:#b00020'>{exc}</span>")
            return []
        self._fill(added[0].name if added else "")
        self.label_status.setText(f"{len(added)} material(s) added.")
        return added

    def export_file(self, path: str | None = None) -> bool:
        if not self.library.custom:
            self.label_status.setText("No material of your own to export yet: New or Copy one first.")
            return False
        if path is None:
            path, _filter = QtWidgets.QFileDialog.getSaveFileName(self, "Export materials",
                                                                  str(Path.home() / "materials.json"),
                                                                  "Materials (*.json)")
            if not path:
                return False
        Path(path).write_text(materials_text(self.library.custom), encoding="utf-8")
        self.label_status.setText(f"{len(self.library.custom)} material(s) saved in {Path(path).name}.")
        return True


# ------------------------------------------------------------------------------------------------ the colours
def layer_colours(layers: list[np.ndarray], outline: np.ndarray | None = None) -> np.ndarray:
    """The layers' images (top first) in colours (:data:`LAYER_COLOURS`), each over the ones under it as bright as
    its atoms; ``outline``: corners (k × 2, fractional rows and columns) of a polygon drawn in white."""
    shape = layers[0].shape
    rgb = np.full((*shape, 3), 18.0)
    for k in range(len(layers) - 1, -1, -1):
        values = np.asarray(layers[k], dtype=float)
        top = float(np.nanmax(np.abs(values))) if values.size else 0.0
        alpha = np.clip(np.abs(values) / top, 0.0, 1.0)[..., None] if top > 0 else np.zeros((*shape, 1))
        colour = np.array(LAYER_COLOURS[k % len(LAYER_COLOURS)], dtype=float)
        rgb = rgb * (1.0 - alpha) + colour * alpha
    if outline is not None and len(outline) > 1:
        for (r0, c0), (r1, c1) in zip(outline, np.roll(outline, -1, axis=0)):
            steps = int(max(abs(r1 - r0), abs(c1 - c0)) * 2) + 2
            rows = np.rint(np.linspace(r0, r1, steps)).astype(int)
            cols = np.rint(np.linspace(c0, c1, steps)).astype(int)
            inside = (rows >= 0) & (rows < shape[0]) & (cols >= 0) & (cols < shape[1])
            rgb[rows[inside], cols[inside]] = 255.0
    return np.clip(rgb, 0, 255).astype(np.uint8)


def _period(layer_a: moire.Layer, layer_b: moire.Layer) -> float:
    """The twists of B on A repeat every this many degrees (their lattices without uniaxial strain)."""
    return moire.symmetry_period(layer_a.unstrained_uniaxially().matrix(), layer_b.unstrained_uniaxially().matrix())


# ------------------------------------------------------------------------------------------------ the panel
class MoirePanel(QtWidgets.QWidget):
    """The page of the moiré lattice (see the module's description)."""

    changed = QtCore.Signal()                  # the image changes
    movie_requested = QtCore.Signal(int, float, float, int, float)   # layer, from, to, frames, delay
    frame_requested = QtCore.Signal(float)     # a frame size (m) asked for (a supercell applied)

    def __init__(self, store: QtCore.QSettings | None = None, parent=None):
        super().__init__(parent)
        self.store = store
        self.library = MaterialLibrary(store, self)
        self.library.changed.connect(self._materials_changed)
        self.entries: list[dict] = [dict(LAYER_DEFAULTS, **layer) for layer in DEFAULT_LAYERS]
        self.results: list[moire.Supercell] = []
        self.applied: tuple[int, int, moire.Supercell] | None = None   # (layer A, layer B, the supercell)
        self.height_unit = " pm"
        self._loading = False
        self._curve_timer = QtCore.QTimer(self, singleShot=True, interval=250)
        self._curve_timer.timeout.connect(self.update_curve)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._layers_tab(), "Layers")
        self.tabs.addTab(self._commensurate_tab(), "Commensurate angles")
        self.tabs.addTab(self._series_tab(), "Twist series")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)
        self._fill_layers(0)
        self.tabs.currentChanged.connect(lambda index: self.update_curve() if index == 1 else None)

    # ------------------------------------------------------------------------------------------- the tabs
    def _layers_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        self.table = _table(LAYER_COLUMNS)
        self.table.setMinimumHeight(96)
        self.table.setMaximumHeight(150)
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.table.setToolTip("The layers, the top one (seen by the tip) first; choose one to change it below")
        self.btn_add = QtWidgets.QPushButton("Add layer")
        self.btn_add.setToolTip("A layer more, under the others (the bottom one copied, twisted by 1° more)")
        self.btn_remove = QtWidgets.QPushButton("Remove layer")
        self.btn_materials = QtWidgets.QPushButton("Materials...")
        self.btn_materials.setToolTip("The materials: the program's, and your own — any lattice, any sites of the cell "
                                      "with their weights; shared as files")
        buttons = QtWidgets.QHBoxLayout()
        for button in (self.btn_add, self.btn_remove):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_materials)
        self.combo_material = QtWidgets.QComboBox()
        self.combo_material.setToolTip("The material of the layer chosen")
        self.spin_twist = _spin(-360.0, 360.0, 0.0, 3, "°", "Its twist (counter-clockwise; a₁ of the material along X "
                                                           "at 0°)", 0.1)
        self.spin_height = _spin(-1e6, 1e6, 20.0, 3, " pm", "How high its atoms show in the image (Atoms of every "
                                                            "layer) and its weight in the stacking", 5.0)
        self.spin_strain = _spin(-20.0, 20.0, 0.0, 3, " %", "Biaxial strain (+: stretched)", 0.1)
        self.spin_uniaxial = _spin(-20.0, 20.0, 0.0, 3, " %", "Uniaxial strain along the direction below (heterostrain)",
                                   0.1)
        self.spin_direction = _spin(-360.0, 360.0, 0.0, 2, "°", "The direction of the uniaxial strain", 5.0)
        self.spin_poisson = _spin(-1.0, 0.5, moire.POISSON, 3, "", "Poisson ratio: the contraction across the uniaxial "
                                                                   "strain (graphene: 0.16)", 0.01)
        self.spin_shift_x = _spin(-1e4, 1e4, 0.0, 4, " nm", "The layer moved along X (where the AA regions are)", 0.05)
        self.spin_shift_y = _spin(-1e4, 1e4, 0.0, 4, " nm", "The layer moved along Y", 0.05)
        self.spin_shift_x.setPrefix("X ")
        self.spin_shift_y.setPrefix("Y ")
        material_row = QtWidgets.QHBoxLayout()
        material_row.setSpacing(4)
        material_row.addWidget(self.combo_material, 1)
        shift = QtWidgets.QHBoxLayout()
        shift.setSpacing(4)
        shift.addWidget(self.spin_shift_x, 1)
        shift.addWidget(self.spin_shift_y, 1)
        self.layer_box = QtWidgets.QGroupBox("Layer")
        self.layer_box.setLayout(_grid([("Material:", material_row),
                                        ("Twist:", self.spin_twist, "Height:", self.spin_height),
                                        ("Strain:", self.spin_strain, "Uniaxial strain:", self.spin_uniaxial),
                                        ("Strain direction:", self.spin_direction, "Poisson ratio:", self.spin_poisson),
                                        ("Shift:", shift)]))
        self.combo_contrast = QtWidgets.QComboBox()
        for key, text in moire.CONTRASTS.items():
            self.combo_contrast.addItem(text, key)
        self.combo_contrast.setToolTip("What the image shows: the top layer's atoms on the moiré (as an STM image of a "
                                       "twisted bilayer), every layer's atoms (transparent layers), or the moiré alone "
                                       "(the stacking: no atoms, no aliasing on large frames)")
        self.spin_corrugation = _spin(-1e6, 1e6, 30.0, 3, " pm", "How high the moiré shows: the stacking term at AA "
                                                                 "stacking (the atoms of the layers on each other)", 5.0)
        self.spin_fwhm = _spin(0.001, 1e3, 0.1, 4, " nm", "Full width at half maximum of the atoms", 0.01)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.table)
        layout.addLayout(buttons)
        layout.addWidget(self.layer_box)
        layout.addLayout(_grid([("Contrast:", self.combo_contrast),
                                ("Moiré corrugation:", self.spin_corrugation, "Atom width:", self.spin_fwhm)]))
        layout.addStretch(1)
        self.table.itemSelectionChanged.connect(self._layer_chosen)
        self.btn_add.clicked.connect(self.add_layer)
        self.btn_remove.clicked.connect(self.remove_layer)
        self.btn_materials.clicked.connect(lambda: self.materials_dialog())
        self.combo_material.currentIndexChanged.connect(self._form_changed)
        for spin in (self.spin_twist, self.spin_height, self.spin_strain, self.spin_uniaxial, self.spin_direction,
                     self.spin_poisson, self.spin_shift_x, self.spin_shift_y):
            spin.valueChanged.connect(self._form_changed)
        self.combo_contrast.currentIndexChanged.connect(lambda *_args: self.changed.emit())
        for spin in (self.spin_corrugation, self.spin_fwhm):
            spin.valueChanged.connect(lambda *_args: self.changed.emit())
        self._fill_materials()
        return page

    def _commensurate_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        self.spin_a = _int_spin(1, moire.MAX_LAYERS, 1, "Layer A: the one the other is twisted on")
        self.spin_b = _int_spin(1, moire.MAX_LAYERS, 2, "Layer B: the one twisted")
        self.spin_largest = _spin(0.1, 200.0, 5.0, 2, " nm", "The longest supercell vector looked for (longer: more "
                                                             "supercells, slower)", 1.0)
        self.spin_tolerance = _spin(0.0, 5.0, 0.01, 4, " %", "The strain allowed to make the lattices commensurate "
                                                            "(0: exact; two different materials need some)", 0.01)
        self.btn_find = QtWidgets.QPushButton("Find")
        self.btn_find.setToolTip("Find the twists of layer B on layer A at which they share a supercell")
        self.check_snap = QtWidgets.QCheckBox("Snap the twist to them")
        self.check_snap.setToolTip("A twist typed or dragged for layer B goes to the nearest commensurate one found")
        self.check_frame = QtWidgets.QCheckBox("Frame of 3 supercells")
        self.check_frame.setToolTip("Applying a supercell also sets the frame to three times its longer vector")
        self.check_frame.setChecked(True)
        self.plot = pg.PlotWidget(background="w")
        self.plot.setMinimumHeight(150)
        self.plot.setMaximumHeight(200)
        self.plot.setLabel("bottom", "Twist of B on A (°)")
        self.plot.setLabel("left", "Moiré period (nm)")
        self.plot.setLogMode(False, True)
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.hideButtons()
        self.curve = self.plot.plot([], [], pen=pg.mkPen((40, 90, 200), width=1.5))
        self.found_points = pg.ScatterPlotItem(size=6, pen=pg.mkPen((200, 60, 30)), brush=pg.mkBrush(235, 90, 50, 180))
        self.plot.addItem(self.found_points)
        self.twist_line = pg.InfiniteLine(0.0, angle=90, movable=True, pen=pg.mkPen((20, 20, 20), width=1.5),
                                          hoverPen=pg.mkPen((230, 40, 40), width=2))
        graph_colours.ink(self.twist_line, self.plot)  # (dark on light graphs, light on dark ones)
        self.twist_line.setToolTip("The twist of B on A: drag it")
        self.plot.addItem(self.twist_line)
        self.plot.setToolTip("The moiré period against the twist of B on A (the dots: commensurate twists found); drag "
                             "the line to twist layer B")
        self.results_table = _table(RESULT_COLUMNS)
        self.results_table.setMinimumHeight(100)
        self.results_table.horizontalHeader().setSortIndicator(-1, QtCore.Qt.SortOrder.AscendingOrder)
        self.results_table.setSortingEnabled(True)  # (a click on a column: sorted by it; at first, the smallest first)
        self.results_table.setToolTip("The commensurate twists found (smallest supercells first); double-click one to "
                                      "apply it")
        self.label_found = QtWidgets.QLabel()
        self.label_found.setWordWrap(True)
        pair = QtWidgets.QHBoxLayout()
        pair.setSpacing(4)
        pair.addWidget(self.spin_a)
        pair.addWidget(QtWidgets.QLabel("Layer B:"))
        pair.addWidget(self.spin_b)
        pair.addStretch(1)
        checks = QtWidgets.QHBoxLayout()
        checks.addWidget(self.btn_find)
        checks.addWidget(self.check_snap)
        checks.addWidget(self.check_frame)
        checks.addStretch(1)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addLayout(_grid([("Layer A:", pair),
                                ("Largest supercell:", self.spin_largest, "Tolerance:", self.spin_tolerance)]))
        layout.addLayout(checks)
        layout.addWidget(self.plot)
        layout.addWidget(self.results_table, 1)
        layout.addWidget(self.label_found)
        self.btn_find.clicked.connect(self.find_commensurate)
        self.results_table.cellDoubleClicked.connect(lambda row, _column: self.apply_result(self._result_of_row(row)))
        self.twist_line.sigPositionChangeFinished.connect(self._line_moved)
        for spin in (self.spin_a, self.spin_b):
            spin.valueChanged.connect(self._pair_changed)
        return page

    def _series_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        self.spin_series_layer = _int_spin(1, moire.MAX_LAYERS, 2, "The layer twisted from frame to frame")
        self.spin_from = _spin(-360.0, 360.0, 0.0, 3, "°", "Its twist in the first frame", 0.5)
        self.spin_to = _spin(-360.0, 360.0, 10.0, 3, "°", "Its twist in the last frame", 0.5)
        self.spin_frames = _int_spin(2, 1000, 41, "How many frames")
        self.spin_delay = _spin(0.01, 10.0, 0.15, 2, " s", "The time between two frames when the movie plays", 0.05)
        self.btn_movie = QtWidgets.QPushButton("Create movie")
        self.btn_movie.setToolTip("A movie window: the image (with the contrast and imperfections chosen) at each twist")
        hint = QtWidgets.QLabel("Each frame: the image at one twist of the layer chosen, the others as set.")
        hint.setWordWrap(True)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addLayout(_grid([("Twisted layer:", self.spin_series_layer),
                                ("From:", self.spin_from, "To:", self.spin_to),
                                ("Frames:", self.spin_frames, "Frame delay:", self.spin_delay)]))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.btn_movie)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(hint)
        layout.addStretch(1)
        self.btn_movie.clicked.connect(lambda: self.movie_requested.emit(
            self.spin_series_layer.value() - 1, self.spin_from.value(), self.spin_to.value(), self.spin_frames.value(),
            self.spin_delay.value()))
        return page

    # ------------------------------------------------------------------------------------------- the layers
    def _fill_materials(self) -> None:
        current = self.combo_material.currentText()
        self.combo_material.blockSignals(True)
        self.combo_material.clear()
        for material in self.library.all():
            self.combo_material.addItem(material.name, material.name)
            if material.note:
                self.combo_material.setItemData(self.combo_material.count() - 1, material.note,
                                                QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_material.setCurrentIndex(max(0, self.combo_material.findData(current)))
        self.combo_material.blockSignals(False)

    def _materials_changed(self) -> None:
        names = self.library.names()
        for entry in self.entries:  # (a material deleted: graphene instead)
            if entry["material"] not in names:
                entry["material"] = PRESETS[0].name
        self._fill_materials()
        self._fill_layers(self.chosen_layer())
        self._curve_timer.start()
        self.changed.emit()

    def chosen_layer(self) -> int:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return rows[0].row() if rows else 0

    def _row_texts(self, entry: dict, k: int) -> list[str]:
        return [str(k + 1), entry["material"], f"{entry['twist']:g}",
                f"{entry['strain']:g}" + (f", {entry['uniaxial']:g} uni." if entry["uniaxial"] else ""),
                f"{entry['height']:g}{self.height_unit}"]

    def _fill_layers(self, chosen: int = 0) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.entries))
        for k, entry in enumerate(self.entries):
            for column, text in enumerate(self._row_texts(entry, k)):
                item = QtWidgets.QTableWidgetItem(text)
                if column == 0:
                    item.setForeground(QtGui.QBrush(QtGui.QColor(*LAYER_COLOURS[k % len(LAYER_COLOURS)])))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(k, column, item)
        self.table.blockSignals(False)
        self.table.selectRow(min(max(chosen, 0), len(self.entries) - 1))
        self._layer_chosen()
        self.btn_remove.setEnabled(len(self.entries) > 1)
        self.btn_add.setEnabled(len(self.entries) < moire.MAX_LAYERS)
        for spin in (self.spin_a, self.spin_b, self.spin_series_layer):
            spin.setMaximum(len(self.entries))

    def _layer_chosen(self) -> None:
        entry = self.entries[self.chosen_layer()]
        self._loading = True
        try:
            self.combo_material.setCurrentIndex(max(0, self.combo_material.findData(entry["material"])))
            for name in ("twist", "height", "strain", "uniaxial", "direction", "poisson", "shift_x", "shift_y"):
                getattr(self, f"spin_{name}").setValue(entry[name])
        finally:
            self._loading = False
        self.layer_box.setTitle(f"{language.tr('Layer')} {self.chosen_layer() + 1}")  # (in the windows' language)

    def _form_changed(self, *_args) -> None:
        if self._loading:
            return
        k = self.chosen_layer()
        entry = self.entries[k]
        twist = self.spin_twist.value()
        a, b = self.spin_a.value() - 1, self.spin_b.value() - 1
        if self.check_snap.isChecked() and self.results and k == b and a < len(self.entries) and a != b \
                and twist != entry["twist"]:
            twist = self._snapped(twist - self.entries[a]["twist"]) + self.entries[a]["twist"]
            self._loading = True
            self.spin_twist.setValue(twist)
            self._loading = False
        material_changed = entry["material"] != self.combo_material.currentData()
        lattice_changed = material_changed or any(entry[name] != getattr(self, f"spin_{name}").value()
                                                  for name in ("strain", "uniaxial", "direction", "poisson"))
        entry.update(material=self.combo_material.currentData() or entry["material"], twist=twist,
                     **{name: getattr(self, f"spin_{name}").value()
                        for name in ("height", "strain", "uniaxial", "direction", "poisson", "shift_x", "shift_y")})
        for column, text in enumerate(self._row_texts(entry, k)):
            self.table.item(k, column).setText(text)
        if lattice_changed:
            self.results = []
            self._show_results()
            self._curve_timer.start()
        self._move_line()
        self.changed.emit()

    def add_layer(self) -> None:
        if len(self.entries) >= moire.MAX_LAYERS:
            return
        last = dict(self.entries[-1])
        last["twist"] = last["twist"] + 1.0
        last["height"] = last["height"] / 2.0 if last["height"] else 10.0
        self.entries.append(last)
        self._fill_layers(len(self.entries) - 1)
        self._curve_timer.start()
        self.changed.emit()

    def remove_layer(self) -> None:
        if len(self.entries) <= 1:
            return
        k = self.chosen_layer()
        del self.entries[k]
        self.applied = None
        self._fill_layers(min(k, len(self.entries) - 1))
        self._curve_timer.start()
        self.changed.emit()

    def materials_dialog(self) -> MaterialsDialog:
        dialog = MaterialsDialog(self.library, self.entries[self.chosen_layer()]["material"], self)
        dialog.finished.connect(lambda *_args: dialog.deleteLater())
        dialog.open()
        return dialog

    def set_height_unit(self, unit: str) -> None:
        """The unit of the heights: " pm" (topography) or "" (a signal without unit)."""
        self.height_unit = unit
        self.spin_height.setSuffix(unit)
        self.spin_corrugation.setSuffix(unit)
        self._fill_layers(self.chosen_layer())

    # ------------------------------------------------------------------------------------------- the stack
    def layers(self, scale: float = 1.0) -> list[moire.Layer]:
        """The layers (top first), their heights times ``scale`` (pm → m)."""
        out = []
        for entry in self.entries:
            material = self.library.get(entry["material"]) or PRESETS[0]
            out.append(moire.Layer(material, entry["twist"], entry["strain"] / 100.0, entry["uniaxial"] / 100.0,
                                   entry["direction"], entry["poisson"], (entry["shift_x"] * NM, entry["shift_y"] * NM),
                                   entry["height"] * scale))
        return out

    def contrast(self) -> str:
        return self.combo_contrast.currentData()

    def corrugation(self) -> float:
        return self.spin_corrugation.value()

    def fwhm(self) -> float:
        return self.spin_fwhm.value() * NM

    def pair(self) -> tuple[int, int]:
        return self.spin_a.value() - 1, self.spin_b.value() - 1

    def description(self) -> list[str]:
        """The moiré of the top layer with each other one (and of the pair chosen), as lines of text."""
        layers = self.layers()
        lines = []
        pairs = [(0, k) for k in range(1, len(layers))]
        a, b = self.pair()
        if (a, b) not in pairs and a != b and max(a, b) < len(layers):
            pairs.append((min(a, b), max(a, b)))
        for i, j in pairs:
            twist = layers[j].twist - layers[i].twist
            lattice = moire.moire_lattice(layers[i], layers[j])
            head = (f"Layers {i + 1}–{j + 1} ({layers[i].material.name} / {layers[j].material.name}, twist "
                    f"{twist:.3f}°): ")
            if lattice.exists and lattice.vectors is not None:
                text = f"moiré period {lattice.period / NM:.4g} nm"
                if abs(lattice.period2 - lattice.period) > 1e-3 * lattice.period:
                    text += f" × {lattice.period2 / NM:.4g} nm"
                text += f", its lattice at {lattice.angle % 360:.2f}°"
            elif lattice.exists:
                text = f"moiré stripes, period {lattice.period / NM:.4g} nm"
            elif math.isinf(lattice.period):
                text = "one lattice (aligned and alike): no moiré"
            else:
                text = "no long moiré (their Bragg peaks are far apart)"
            lines.append(head + text)
        if self.applied is not None:
            i, j, cell = self.applied
            if max(i, j) < len(layers):
                twist = (layers[j].twist - layers[i].twist) % _period(layers[i], layers[j])
                if abs(twist - cell.angle) < 1e-6 or abs(abs(twist - cell.angle) - 360) < 1e-6:
                    l1, l2 = cell.lengths
                    lines.append(f"Commensurate supercell of layers {i + 1}–{j + 1} (outlined in Layers in colour): "
                                 f"{l1 / NM:.4g} × {l2 / NM:.4g} nm, {cell.atoms[0]} + {cell.atoms[1]} atoms, strain "
                                 f"{100 * cell.strain:.3g} %")
        return lines

    # ------------------------------------------------------------------------------------------- commensurate
    def _pair_changed(self, *_args) -> None:
        self.results = []
        self._show_results()
        self._curve_timer.start()

    def _pair_layers(self) -> tuple[moire.Layer, moire.Layer] | None:
        a, b = self.pair()
        layers = self.layers()
        if a == b or max(a, b) >= len(layers):
            return None
        return layers[a], layers[b]

    def relative_twist(self) -> float | None:
        pair = self._pair_layers()
        if pair is None:
            return None
        return (pair[1].twist - pair[0].twist) % _period(*pair)

    def update_curve(self) -> None:
        """The moiré period against the twist of B on A over one period of the angles."""
        pair = self._pair_layers()
        if pair is None:
            self.curve.setData([], [])
            self.found_points.setData([], [])
            return
        layer_a, layer_b = pair
        period = _period(layer_a, layer_b)
        angles = np.linspace(0.0, period, CURVE_POINTS)
        values = moire.period_curve(layer_a, layer_b, angles) / NM
        largest = 2000.0 * max(layer_a.material.a, layer_b.material.a) / NM  # (one lattice: drawn this long)
        values = np.where(np.isfinite(values), values, np.where(np.isinf(values), largest, np.nan))
        values = np.clip(values, 1e-6, largest)
        self.curve.setData(angles, values)  # (log mode: pyqtgraph takes the log)
        self.plot.setXRange(0.0, period, padding=0.01)
        self._show_results()
        self._move_line()

    def _move_line(self) -> None:
        twist = self.relative_twist()
        if twist is not None:
            self.twist_line.blockSignals(True)
            self.twist_line.setValue(twist)
            self.twist_line.blockSignals(False)

    def _line_moved(self) -> None:
        a, b = self.pair()
        if a == b or max(a, b) >= len(self.entries):
            return
        twist = float(self.twist_line.value())
        if self.check_snap.isChecked() and self.results:
            twist = self._snapped(twist)
        self.entries[b]["twist"] = round(self.entries[a]["twist"] + twist, 6)
        self._fill_layers(b)
        self._move_line()
        self.changed.emit()

    def _snapped(self, twist: float) -> float:
        if not self.results:
            return twist
        layers = self._pair_layers()
        period = _period(*layers) if layers else 360.0
        return min((cell.angle for cell in self.results),
                   key=lambda angle: abs((angle - twist + period / 2) % period - period / 2))

    def find_commensurate(self) -> list[moire.Supercell]:
        """Find: the commensurate twists of layer B on layer A."""
        pair = self._pair_layers()
        if pair is None:
            self.label_found.setText("<span style='color:#b00020'>Choose two different layers.</span>")
            return []
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.results = moire.commensurate(pair[0], pair[1], self.spin_largest.value() * NM,
                                              self.spin_tolerance.value() / 100.0, max_results=500)
            message = ""
        except ValueError as exc:
            self.results, message = [], f"<span style='color:#b00020'>{exc}</span>"
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._show_results(message)
        return self.results

    def _show_results(self, message: str = "") -> None:
        self.results_table.setSortingEnabled(False)
        self.results_table.horizontalHeader().setSortIndicator(-1, QtCore.Qt.SortOrder.AscendingOrder)
        self.results_table.setRowCount(len(self.results))
        pair = self._pair_layers()
        points = []
        for row, cell in enumerate(self.results):
            moire_period = math.nan
            if pair is not None:
                turned = dataclasses.replace(pair[1], twist=pair[0].twist + cell.angle, uniaxial=0.0)
                moire_period = moire.moire_lattice(dataclasses.replace(pair[0], uniaxial=0.0), turned).period
            l1, l2 = cell.lengths
            values = (cell.angle, l1 / NM, sum(cell.atoms), moire_period / NM, 100 * cell.strain)
            texts = (f"{cell.angle:.4f}", f"{l1 / NM:.4g}" + (f" × {l2 / NM:.4g}" if abs(l2 - l1) > 1e-6 * l1 else ""),
                     f"{cell.atoms[0]} + {cell.atoms[1]}",
                     f"{moire_period / NM:.4g}" if math.isfinite(moire_period) else "—", f"{100 * cell.strain:.3g}")
            for column, (value, text) in enumerate(zip(values, texts)):
                item = _NumberItem(text, float(value), row)
                item.setToolTip(f"L₁ = {cell.index_a[0]} of A, L₂ = {cell.index_a[1]} of A; = {cell.index_b[0]}, "
                                f"{cell.index_b[1]} of B turned by {cell.angle:.6f}°")
                self.results_table.setItem(row, column, item)
            if math.isfinite(moire_period):
                points.append((cell.angle, moire_period))
        self.results_table.setSortingEnabled(True)
        self.found_points.setData([p[0] for p in points], [math.log10(p[1] / NM) for p in points])
        if message:
            self.label_found.setText(message)
        elif self.results:
            self.label_found.setText(f"{len(self.results)} commensurate twist(s) found (the smallest supercells "
                                     "first); double-click one to apply it.")
        else:
            self.label_found.setText("")

    def _result_of_row(self, row: int) -> moire.Supercell | None:
        item = self.results_table.item(row, 0)
        if item is None:
            return None
        index = item.data(QtCore.Qt.ItemDataRole.UserRole)
        return self.results[index] if index is not None and 0 <= index < len(self.results) else None

    def apply_result(self, cell: moire.Supercell | None) -> None:
        """A commensurate twist applied: layer B twisted by its angle on layer A (the frame: three supercells)."""
        if cell is None:
            return
        a, b = self.pair()
        self.entries[b]["twist"] = round(self.entries[a]["twist"] + cell.angle, 8)
        self.applied = (a, b, cell)
        self._fill_layers(b)
        self._move_line()
        if self.check_frame.isChecked():
            self.frame_requested.emit(3.0 * max(cell.lengths))
        self.changed.emit()

    def outline(self, frame: synthesis.Frame) -> np.ndarray | None:
        """The applied supercell's corners in fractional (row, column) of ``frame`` (centred, turned with layer A), if
        the twists still are its own."""
        if self.applied is None:
            return None
        a, b, cell = self.applied
        layers = self.layers()
        if max(a, b) >= len(layers):
            return None
        period = _period(layers[a], layers[b])
        twist = (layers[b].twist - layers[a].twist) % period
        if min(abs(twist - cell.angle), period - abs(twist - cell.angle)) > 1e-6:
            return None
        vectors = moire.rotation(layers[a].twist) @ cell.vectors
        corners = np.array([[0.0, 0.0], vectors[:, 0], vectors[:, 0] + vectors[:, 1], vectors[:, 1]])
        corners = corners + np.array(frame.centre) + np.asarray(layers[a].shift)  # (from a site of both lattices)
        py, px = frame.pixel
        return np.column_stack([frame.rows - corners[:, 1] / py - 0.5, corners[:, 0] / px - 0.5])

    # ------------------------------------------------------------------------------------------- remembered
    def state(self) -> dict:
        return {"layers": [dict(entry) for entry in self.entries], "contrast": self.contrast(),
                "corrugation": self.spin_corrugation.value(), "fwhm": self.spin_fwhm.value(),
                "pair": list(self.pair()), "largest": self.spin_largest.value(),
                "tolerance": self.spin_tolerance.value(), "snap": self.check_snap.isChecked(),
                "frame": self.check_frame.isChecked(),
                "series": [self.spin_series_layer.value(), self.spin_from.value(), self.spin_to.value(),
                           self.spin_frames.value(), self.spin_delay.value()]}

    def set_state(self, state: dict) -> None:
        if not isinstance(state, dict):
            return
        entries = []
        for item in state.get("layers") or []:
            if not isinstance(item, dict):
                continue
            entry = dict(LAYER_DEFAULTS)
            for key, default in LAYER_DEFAULTS.items():
                value = item.get(key, default)
                try:
                    entry[key] = str(value) if key == "material" else float(value)
                except (TypeError, ValueError):
                    pass
            if entry["material"] not in self.library.names():
                entry["material"] = PRESETS[0].name
            entries.append(entry)
        if entries:
            self.entries = entries[:moire.MAX_LAYERS]
        self._loading = True
        try:
            self.combo_contrast.setCurrentIndex(max(0, self.combo_contrast.findData(state.get("contrast", "stm"))))
            for spin, key in ((self.spin_corrugation, "corrugation"), (self.spin_fwhm, "fwhm"),
                              (self.spin_largest, "largest"), (self.spin_tolerance, "tolerance")):
                try:
                    spin.setValue(float(state.get(key, spin.value())))
                except (TypeError, ValueError):
                    pass
            self.check_snap.setChecked(bool(state.get("snap", False)))
            self.check_frame.setChecked(bool(state.get("frame", True)))
        finally:
            self._loading = False
        self._fill_layers(0)
        try:
            a, b = (int(v) for v in state.get("pair", (0, 1)))
            self.spin_a.setValue(a + 1)
            self.spin_b.setValue(b + 1)
            layer, start, end, frames, delay = state.get("series", [2, 0.0, 10.0, 41, 0.15])
            self.spin_series_layer.setValue(int(layer))
            self.spin_from.setValue(float(start))
            self.spin_to.setValue(float(end))
            self.spin_frames.setValue(int(frames))
            self.spin_delay.setValue(float(delay))
        except (TypeError, ValueError):
            pass
