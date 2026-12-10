# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Batch Export...: every data window of the workspace saved at once, in one format, into one folder.

The formats are those of File ▸ Save As (:func:`.export.formats_for`) that at least one open window can be saved in.
Save As saves the part of a window clicked last — an image's map, a graph of curves, or, in a window with several
(grid, line spectroscopy, gate map, QPI…), its map or one of its graphs —, a map in the formats of maps (data matrix…),
a graph in those of curves (curve data…).  Here each window's **part** is chosen in the list (at first the one clicked
last, as Save As); a format the part chosen is not offered in takes the window's first part that is (curve data of a
grid: its spectrum); the windows with none (e.g. curves as a data matrix) are listed greyed.  Each window's file name —
at first the window's, as Save As offers it — can be changed in the list before exporting; the list says where each
one goes and what stops the export: two windows under one name, a name that is not a file name, a name that would
replace a measured file.  Files already in the folder are replaced or kept (asked).  The picture options are those of
Save As (map alone or as displayed, resolution, JPEG quality).  Each window is saved by :func:`.export.save`, as Save
As would save that part of it — a data matrix or curve data with header: with the header chosen in Header contents
(:mod:`.header_fields`; the same choice as Save As: at first the title and content, the column labels and units, the
source file and the processing).
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import export
from .data_windows import DataWindow, GridWindow, ImagePlot, ImageWindow, SpectrumWindow
from .gate_imaging_window import GateImagingWindow
from .gate_window import GateWindow
from .header_fields import HeaderFields, HeaderFieldsDialog
from .line_window import LineWindow
from .movie import MovieWindow
from .name_fields import NameFields, NameFieldsDialog, compose
from .qpi_window import DispersionWindow, QPIWindow

# The formats in the order of the Save As list (a movie's own file last: only offered with a movie window open)
ORDER = (*export.PICTURES, export.MATRIX, export.MATRIX_PLAIN, export.CURVES_DAT, export.CURVES_TXT,
         export.CURVES_DAT_PLAIN, export.CURVES_TXT_PLAIN, export.PROCESSED, export.NEXUS, export.MOVIE)
WHOLE_WINDOW = ("processed", "movie")  # (format kinds that save the whole window, not one part of it)
INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')  # (not in a file name on Windows)
FOLDER_KEY, FORMAT_KEY = "batch_export/folder", "batch_export/format"
RED, ORANGE, GREY = QtGui.QColor(180, 0, 0), QtGui.QColor(160, 90, 0), QtGui.QColor(140, 140, 140)
# The kinds of windows, the most specific first (the list's "Kind")
KINDS = ((MovieWindow, "Movie"), (ImageWindow, "Image"), (SpectrumWindow, "Curves"),
         (GateImagingWindow, "Gate maps"), (QPIWindow, "QPI"), (GridWindow, "Grid"), (GateWindow, "Gate map"),
         (DispersionWindow, "Dispersion"),
         (LineWindow, "Line spectroscopy"))
# The names of the parts of a window (the attribute holding the plot -> its name); a window's only plot: "plot"
PART_NAMES = (("map", "Map"), ("dispersion", "Dispersion"), ("spectrum", "Spectrum"), ("profile", "Profile"),
              ("waterfall", "Waterfall"))


def window_kind(widget) -> str:
    return next((name for kind, name in KINDS if isinstance(widget, kind)), "Data")


def is_map(plot) -> bool:
    return isinstance(plot, ImagePlot)


def part_name(widget, plot) -> str:
    """What a part of a window is called in the list ("Map", "Spectrum"…; an image's: "Image", curves': "Graph")."""
    named = next((name for attribute, name in PART_NAMES if getattr(widget, attribute, None) is plot), None)
    return named or ("Image" if is_map(plot) else "Graph")


def window_parts(widget) -> list[tuple[str, object]]:
    """The parts of a window that can be saved, (name, plot) each: its maps, then its graphs — those it shows (not a
    graph folded away or on a tab not shown); all of them if it shows none."""
    plots = [*widget.map_plots(), *widget.curve_plots()]
    shown = [plot for plot in plots if plot.isVisibleTo(widget)]
    return [(part_name(widget, plot), plot) for plot in (shown or plots)]


def part_formats(widget, plot) -> list[export.SaveFormat]:
    """The formats Save As offers for that part of the window (a map's or a graph's)."""
    return export.formats_for(is_map(plot), movie=isinstance(widget, MovieWindow))


def exportable(widget) -> bool:
    """A window Batch export saves: a data window with something to save."""
    return isinstance(widget, DataWindow) and bool(window_parts(widget))


def window_formats(widget) -> list[export.SaveFormat]:
    """The formats at least one part of the window can be saved in."""
    return list(dict.fromkeys(fmt for _name, plot in window_parts(widget) for fmt in part_formats(widget, plot)))


def offered_formats(widgets) -> list[export.SaveFormat]:
    """The formats at least one of the windows can be saved in, in the order of the Save As list."""
    usable = {fmt for widget in widgets for fmt in window_formats(widget)}
    return [fmt for fmt in ORDER if fmt in usable]


def file_name(stem: str, fmt: export.SaveFormat) -> str:
    """The file name of ``stem`` in ``fmt``: its extension added, unless typed already (e.g. "scan.png")."""
    stem = stem.strip()
    return stem if Path(stem).suffix.lower() in fmt.extensions else stem + fmt.extensions[0]


def same_file(path: Path) -> str:
    """A path as compared (Windows: any case, either slash)."""
    return os.path.normcase(os.path.abspath(str(path)))


@dataclass
class Row:
    widget: object
    stem: str = ""      # the file name without extension, as shown (typed or the window's)
    edited: bool = False
    status: str = ""    # "" (fine), "replace", "error", "unticked", "other kind"
    note: str = ""      # what the list says of it
    parts: list = field(default_factory=list)  # (name, plot) of each part that can be saved
    choice: int = 0     # the part chosen (at first the one clicked last)
    part: int = 0       # the part saved in the format chosen (the one chosen, or the first offered in it)

    def __post_init__(self):
        self.parts = window_parts(self.widget)
        active = self.widget.active_plot()
        self.choice = self.part = next((k for k, (_name, plot) in enumerate(self.parts) if plot is active), 0)

    def usable(self, fmt: export.SaveFormat, index: int) -> bool:
        """Part ``index`` can be saved in ``fmt``."""
        return fmt in part_formats(self.widget, self.parts[index][1])

    def choose_part(self, fmt: export.SaveFormat) -> bool:
        """:attr:`part` for ``fmt``: the one chosen if it can be saved in it, else the first that can; False if none
        can (the window is left out)."""
        usable = [k for k in range(len(self.parts)) if self.usable(fmt, k)]
        self.part = self.choice if self.choice in usable else usable[0] if usable else self.choice
        return bool(usable)

    def plot(self):
        return self.parts[self.part][1]


# The columns of the list
WINDOW, KIND, PART, NAME, TARGET = range(5)


class BatchExportDialog(QtWidgets.QDialog):
    """The settings of a batch export: the format, the folder, the picture options and the windows with their file
    names (see the module's description).  After OK: :meth:`jobs`, :meth:`format`, :meth:`options`."""

    def __init__(self, widgets: list, settings: QtCore.QSettings, parent: QtWidgets.QWidget | None = None,
                 ask: Callable[[int], QtWidgets.QMessageBox.StandardButton] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Batch Export")
        self.settings = settings
        self.rows = [Row(widget) for widget in widgets]
        self._ask = ask or self._ask_replace  # (tests: the answer about files already in the folder)
        self._jobs: list[tuple[object, object, Path]] = []
        self.formats = offered_formats(widgets)
        self._sources = {same_file(Path(w.dataset.source_path)) for w in widgets
                         if str(getattr(w.dataset, "source_path", "") or "")}  # (measured files: never replaced)

        intro = QtWidgets.QLabel("Every data window of the workspace saved in one format into one folder, each as "
                                 "File ▸ Save As would save it — windows with a map and graphs (grids, line "
                                 "spectroscopies…): the part chosen in the list, at first the one clicked last.  The "
                                 "file names are the windows' at first: double-click one to change it.")
        intro.setWordWrap(True)
        self.combo_format = QtWidgets.QComboBox()
        for fmt in self.formats:
            self.combo_format.addItem(fmt.filter, fmt.key)
        chosen = self.combo_format.findData(settings.value(FORMAT_KEY, export.PNG.key))
        self.combo_format.setCurrentIndex(max(0, chosen))
        self.combo_format.setToolTip("The file type (the formats of File ▸ Save As that the open windows offer)")
        self.edit_folder = QtWidgets.QLineEdit(self._start_folder())
        self.edit_folder.setToolTip("Where the files are saved (a folder that does not exist yet is made)")
        browse = QtWidgets.QPushButton("Browse...")
        browse.clicked.connect(self.choose_folder)
        folder_row = QtWidgets.QHBoxLayout()
        folder_row.addWidget(self.edit_folder, 1)
        folder_row.addWidget(browse)
        # The metadata put in the file names (:mod:`.name_fields`): chosen in a window of their own
        self.name_fields = NameFields.load(settings)
        self.fields_summary = QtWidgets.QLabel()
        self.fields_summary.setWordWrap(True)
        self.btn_fields = QtWidgets.QPushButton("Metadata fields...")
        self.btn_fields.setToolTip("Information of each measurement to put in its file name — the setpoint (bias, "
                                   "current, tunnelling resistance), the lock-in, the temperature, the date, the "
                                   "channel, the scan size…: chosen and ordered in a window of their own")
        self.btn_fields.clicked.connect(self.choose_name_fields)
        names_row = QtWidgets.QHBoxLayout()
        names_row.addWidget(self.fields_summary, 1)
        names_row.addWidget(self.btn_fields)
        # What the header of the data files holds (:mod:`.header_fields`): chosen in a window of their own (data
        # matrices and curve data with header only)
        self.header_fields = HeaderFields.load(settings)
        self.header_summary = QtWidgets.QLabel()
        self.header_summary.setWordWrap(True)
        self.btn_header = QtWidgets.QPushButton("Header contents...")
        self.btn_header.setToolTip("What the header of each data file holds — the title, the column labels and units, "
                                   "the processing step by step, the source file, the setpoint, the lock-in, the "
                                   "temperature, the date, the file's complete header…: chosen in a window of their "
                                   "own, with a preview")
        self.btn_header.clicked.connect(self.choose_header_fields)
        self.header_row = QtWidgets.QWidget()
        header_layout = QtWidgets.QHBoxLayout(self.header_row)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.addWidget(self.header_summary, 1)
        header_layout.addWidget(self.btn_header)

        # The picture options of Save As (the map alone or as displayed: images; resolution; JPEG quality)
        self.pictures = QtWidgets.QGroupBox("Pictures")
        picture_form = QtWidgets.QFormLayout(self.pictures)
        self.radio_map = QtWidgets.QRadioButton("Map only (no axes, no colour bar)")
        self.radio_plot = QtWidgets.QRadioButton("As displayed, with axes and colour bar")
        map_only = settings.value("save_as/map_only", True, type=bool)
        (self.radio_map if map_only else self.radio_plot).setChecked(True)
        content = QtWidgets.QWidget()
        content_layout = QtWidgets.QHBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.addWidget(self.radio_map)
        content_layout.addWidget(self.radio_plot)
        content_layout.addStretch(1)
        picture_form.addRow("Maps:", content)  # (images, and the maps of grids, lines…)
        self.spin_dpi = QtWidgets.QSpinBox()
        self.spin_dpi.setRange(30, 2400)
        self.spin_dpi.setSingleStep(50)
        self.spin_dpi.setSuffix(" dpi")
        self.spin_dpi.setValue(settings.value("save_as/dpi", 300, type=int))
        self.spin_dpi.setToolTip("Pixels per inch: 300 dpi for print, 600 dpi or more for fine details (each picture "
                                 "keeps its window's size in cm)")
        picture_form.addRow("Resolution:", self.spin_dpi)
        self.spin_quality = QtWidgets.QSpinBox()
        self.spin_quality.setRange(10, 100)
        self.spin_quality.setSuffix(" %")
        self.spin_quality.setValue(settings.value("save_as/jpeg_quality", 95, type=int))
        picture_form.addRow("JPEG quality:", self.spin_quality)
        self._picture_rows = {"content": content, "dpi": self.spin_dpi, "quality": self.spin_quality}

        self.table = QtWidgets.QTableWidget(len(self.rows), 5)
        self.table.setHorizontalHeaderLabels(["Window", "Kind", "Part", "File name", "Saved as"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked
                                   | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
                                   | QtWidgets.QAbstractItemView.EditTrigger.AnyKeyPressed)
        header = self.table.horizontalHeader()
        for column, mode in ((WINDOW, "Stretch"), (KIND, "ResizeToContents"), (PART, "ResizeToContents"),
                             (NAME, "Stretch"), (TARGET, "Stretch")):
            header.setSectionResizeMode(column, getattr(QtWidgets.QHeaderView.ResizeMode, mode))
        self.part_boxes: dict[int, QtWidgets.QComboBox] = {}  # row -> its parts (windows with several)
        for k, row in enumerate(self.rows):
            window = QtWidgets.QTableWidgetItem(row.widget.windowTitle())
            window.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable
                            | QtCore.Qt.ItemFlag.ItemIsSelectable)
            window.setCheckState(QtCore.Qt.CheckState.Checked)
            window.setToolTip("Ticked: exported")
            kind = QtWidgets.QTableWidgetItem(window_kind(row.widget))
            kind.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
            part = QtWidgets.QTableWidgetItem(row.parts[row.part][0] if len(row.parts) == 1 else "")
            part.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
            name = QtWidgets.QTableWidgetItem()
            name.setToolTip("The file name (its extension is added): double-click to change it")
            target = QtWidgets.QTableWidgetItem()
            target.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
            for column, item in zip((WINDOW, KIND, PART, NAME, TARGET), (window, kind, part, name, target)):
                self.table.setItem(k, column, item)
            if len(row.parts) > 1:  # (a map and graphs: which one is saved)
                box = QtWidgets.QComboBox()
                box.addItems([name for name, _plot in row.parts])
                box.setCurrentIndex(row.part)
                box.setToolTip("The part of the window saved (at first the one clicked last, as File ▸ Save As)")
                box.currentIndexChanged.connect(lambda index, r=k: self._part_chosen(r, index))
                self.table.setCellWidget(k, PART, box)
                self.part_boxes[k] = box
        self.summary = QtWidgets.QLabel()
        self.summary.setWordWrap(True)

        self.btn_all = QtWidgets.QPushButton("Select all")
        self.btn_none = QtWidgets.QPushButton("Select none")
        self.btn_reset = QtWidgets.QPushButton("Reset names")
        self.btn_reset.setToolTip("The windows' names again (the names typed are dropped)")
        self.buttons = QtWidgets.QDialogButtonBox()
        self.btn_export = self.buttons.addButton("Export", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        bottom = QtWidgets.QHBoxLayout()
        for button in (self.btn_all, self.btn_none, self.btn_reset):
            bottom.addWidget(button)
        bottom.addStretch(1)
        bottom.addWidget(self.buttons)

        self.form = form = QtWidgets.QFormLayout()
        form.addRow("Format:", self.combo_format)
        form.addRow("Folder:", folder_row)
        form.addRow("File names:", names_row)
        form.addRow("File header:", self.header_row)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(form)
        layout.addWidget(self.pictures)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.summary)
        layout.addLayout(bottom)
        self.resize(1040, 580)  # (room for file names with their metadata)

        self.combo_format.currentIndexChanged.connect(self.refresh)
        self.edit_folder.textChanged.connect(self.refresh)
        self.table.itemChanged.connect(self._item_changed)
        self.btn_all.clicked.connect(lambda: self.set_all_ticked(True))
        self.btn_none.clicked.connect(lambda: self.set_all_ticked(False))
        self.btn_reset.clicked.connect(self.reset_names)
        self.refresh()

    # ------------------------------------------------------------------ settings shown
    def _start_folder(self) -> str:
        """The folder of the last batch export (else of the last Save As, else of the first window's file)."""
        first = next((Path(row.widget.dataset.source_path).parent for row in self.rows
                      if str(row.widget.dataset.source_path or "")), Path.home())
        return str(self.settings.value(FOLDER_KEY, self.settings.value("save_as/folder", str(first))))

    def format(self) -> export.SaveFormat:
        return self.formats[max(0, self.combo_format.currentIndex())]

    def folder(self) -> Path:
        return Path(self.edit_folder.text().strip())

    def options(self) -> dict:
        """Keyword arguments of :func:`.export.save` (the picture options; what the header of data files holds)."""
        return {"map_only": self.radio_map.isChecked(), "dpi": self.spin_dpi.value(),
                "quality": self.spin_quality.value(), "header_fields": self.header_fields}

    def choose_folder(self) -> None:
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Batch export to", self.edit_folder.text())
        if folder:
            self.edit_folder.setText(folder)

    def set_all_ticked(self, ticked: bool) -> None:
        self.table.blockSignals(True)
        for k in range(len(self.rows)):
            self.table.item(k, WINDOW).setCheckState(QtCore.Qt.CheckState.Checked if ticked
                                                     else QtCore.Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self.refresh()

    def set_name(self, index: int, stem: str) -> None:
        """A file name typed for row ``index`` (as in the list)."""
        self.table.item(index, NAME).setText(stem)

    def set_part(self, index: int, name: str) -> None:
        """The part of row ``index``'s window chosen by its name ("Map", "Spectrum"…), as in the list."""
        self.part_boxes[index].setCurrentText(name)

    def reset_names(self) -> None:
        for row in self.rows:
            row.edited = False
        self.refresh()

    def choose_name_fields(self) -> bool:
        """Metadata fields...: the fields of the file names in a window of their own; OK: the names not typed follow
        them (kept for the next exports)."""
        dialog = NameFieldsDialog(self.name_fields, [row.widget for row in self.rows], self.format().extensions[0],
                                  self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            self.set_name_fields(dialog.fields())
        finally:
            dialog.deleteLater()
        return True

    def set_name_fields(self, fields: NameFields) -> None:
        """New fields of the file names: the names not typed made again (the choice kept for the next exports)."""
        self.name_fields = fields
        fields.save(self.settings)
        self.refresh()

    def header_files(self) -> list[tuple[str, object, object]]:
        """(file name, window, plot) of each file exported in the format chosen (Header contents: their preview)."""
        fmt = self.format()
        return [(file_name(self.rows[k].stem, fmt) if self.rows[k].stem.strip() else self.rows[k].widget.windowTitle(),
                 self.rows[k].widget, self.rows[k].plot()) for k in self.exported_rows()]

    def choose_header_fields(self) -> bool:
        """Header contents...: what the header of the data files holds, in a window of their own (with a preview of
        each file's); OK: kept for the next exports."""
        dialog = HeaderFieldsDialog(self.header_fields, self.header_files(), self.format(), self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            self.set_header_fields(dialog.fields())
        finally:
            dialog.deleteLater()
        return True

    def set_header_fields(self, fields: HeaderFields) -> None:
        """What the header of the data files holds (the choice kept for the next exports)."""
        self.header_fields = fields
        fields.save(self.settings)
        self.refresh()

    def _item_changed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if item.column() == NAME:  # a name typed
            row = self.rows[item.row()]
            row.stem, row.edited = item.text(), True
        self.refresh()

    def _part_chosen(self, index: int, part: int) -> None:
        """A part picked in the list (kept for the other formats it is offered in)."""
        if part >= 0:
            self.rows[index].choice = part
            self.refresh()

    def ticked(self, index: int) -> bool:
        return self.table.item(index, WINDOW).checkState() == QtCore.Qt.CheckState.Checked

    # ------------------------------------------------------------------ what goes where
    def _default_stems(self, fmt: export.SaveFormat, folder: Path) -> None:
        """The names not typed: the windows' (as Save As offers them) with the metadata fields chosen
        (:func:`.name_fields.compose`), made different from one another and from the names typed ("_2", "_3"…), and
        never the name of a measured file in that folder ("_saved", as Save As)."""
        taken = {file_name(row.stem, fmt).lower() for row in self.rows if row.edited}
        for row in self.rows:
            if row.edited:
                continue
            stem = compose(row.widget, self.name_fields) or export.file_stem(row.widget.dataset.name)
            if same_file(folder / file_name(stem, fmt)) in self._sources:
                stem = f"{stem}_saved"
            candidate, number = stem, 2
            while file_name(candidate, fmt).lower() in taken:
                candidate, number = f"{stem}_{number}", number + 1
            taken.add(file_name(candidate, fmt).lower())
            row.stem = candidate

    def refresh(self, *_args) -> None:
        """The list again for the format and folder chosen: each window's name, where it goes and what stops it."""
        fmt, folder = self.format(), self.folder()
        self._default_stems(fmt, folder)
        offered = [row.choose_part(fmt) for row in self.rows]  # (each window: the part saved in this format)
        names: dict[str, int] = {}
        for k, row in enumerate(self.rows):
            if self.ticked(k) and offered[k] and row.stem.strip():
                key = file_name(row.stem, fmt).lower()
                names[key] = names.get(key, 0) + 1
        self.table.blockSignals(True)
        for k, row in enumerate(self.rows):
            usable = offered[k]
            self._show_part(k, fmt)
            name_item, target = self.table.item(k, NAME), self.table.item(k, TARGET)
            name_item.setText(row.stem)
            editable = QtCore.Qt.ItemFlag.ItemIsEditable if usable else QtCore.Qt.ItemFlag.NoItemFlags
            name_item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable | editable)
            stem = row.stem.strip()
            final = file_name(stem, fmt) if stem else ""
            if not usable:
                row.status, row.note = "other kind", "— not offered for this window"
            elif not self.ticked(k):
                row.status, row.note = "unticked", "— not exported"
            elif not stem:
                row.status, row.note = "error", "no file name: type one"
            elif INVALID.search(stem) or stem.endswith("."):
                row.status, row.note = "error", f'{final} — not a file name (no \\ / : * ? " < > |): rename it'
            elif same_file(folder / final) in self._sources:
                row.status, row.note = "error", f"{final} — a measured file of the workspace: rename it"
            elif names.get(final.lower(), 0) > 1:
                row.status, row.note = "error", f"{final} — another window has this name too: rename one"
            elif (folder / final).exists():
                row.status, row.note = "replace", f"{final} — replaces a file"
            else:
                row.status, row.note = "", final
            target.setText(row.note)
            colour = {"error": RED, "replace": ORANGE, "other kind": GREY, "unticked": GREY}.get(row.status)
            target.setForeground(colour if colour is not None else self.palette().color(QtGui.QPalette.ColorRole.Text))
            name_item.setForeground(GREY if not usable else self.palette().color(QtGui.QPalette.ColorRole.Text))
            target.setToolTip(row.note)
        self.table.blockSignals(False)
        self.fields_summary.setText(f"{self.name_fields.summary()}"
                                    + ("" if self.name_fields.ticked == ["name"] else
                                       f"  <span style='color:#777'>(separator “{self.name_fields.separator}”)</span>"))
        self.header_summary.setText(self.header_fields.summary())
        self._show_options(fmt)
        self._show_summary(fmt, folder)

    def _show_part(self, index: int, fmt: export.SaveFormat) -> None:
        """Row ``index``'s part list: the part saved in ``fmt`` shown, the parts not offered in it greyed; for a
        format of the whole window (SPM processed data, movie), unused."""
        box = self.part_boxes.get(index)
        if box is None:
            return
        row = self.rows[index]
        whole = fmt.kind in WHOLE_WINDOW
        box.blockSignals(True)
        for k in range(box.count()):
            box.model().item(k).setEnabled(whole or row.usable(fmt, k))
        box.setCurrentIndex(row.part)
        box.blockSignals(False)
        box.setEnabled(not whole)
        box.setToolTip("The whole window is saved in this format" if whole else
                       "The part of the window saved (at first the one clicked last, as File ▸ Save As; greyed: not "
                       "offered in this format)")

    def _show_options(self, fmt: export.SaveFormat) -> None:
        self.form.setRowVisible(self.header_row, fmt.data_header)
        picture = fmt.kind in ("raster", "vector")
        images = any(is_map(row.plot()) and self.ticked(k) for k, row in enumerate(self.rows))
        self.pictures.setVisible(picture)
        form: QtWidgets.QFormLayout = self.pictures.layout()
        form.setRowVisible(self._picture_rows["content"], picture and images)
        form.setRowVisible(self._picture_rows["dpi"], fmt.kind == "raster")
        form.setRowVisible(self._picture_rows["quality"], fmt is export.JPEG)

    def exported_rows(self) -> list[int]:
        """The rows exported: ticked, in a window that can be saved in the format."""
        return [k for k, row in enumerate(self.rows) if row.status in ("", "replace", "error")]

    def _show_summary(self, fmt: export.SaveFormat, folder: Path) -> None:
        rows = self.exported_rows()
        errors = sum(1 for k in rows if self.rows[k].status == "error")
        replaced = sum(1 for k in rows if self.rows[k].status == "replace")
        left_out = sum(1 for row in self.rows if row.status == "other kind")
        if not str(folder) or str(folder) == ".":
            text, ok = "<span style='color:#b40000'>Choose the folder.</span>", False
        elif not rows:
            text, ok = "<span style='color:#b40000'>No window to export in this format: tick one.</span>", False
        elif errors:
            text, ok = (f"<span style='color:#b40000'>{errors} file name{'s' if errors > 1 else ''} to change "
                        "(in red) before exporting.</span>"), False
        else:
            text = (f"{len(rows)} window{'s' if len(rows) > 1 else ''} exported as {fmt.label} into the folder "
                    f"“{folder.name or folder}”" + ("" if folder.is_dir() else " (made: it does not exist yet)"))
            if replaced:
                text += (f"; {replaced} file{'s' if replaced > 1 else ''} of the same name already there (asked "
                         "before replacing)")
            ok = True
        if left_out:
            text += (f"<br><span style='color:#777'>{left_out} window{'s' if left_out > 1 else ''} left out: not "
                     f"offered in {fmt.label}.</span>")
        self.summary.setText(text)
        self.btn_export.setEnabled(ok)

    # ------------------------------------------------------------------ export
    def _ask_replace(self, count: int) -> QtWidgets.QMessageBox.StandardButton:
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, "Batch Export",
                                    f"{count} file{'s' if count > 1 else ''} of these names "
                                    f"{'are' if count > 1 else 'is'} already in the folder.", parent=self)
        box.setInformativeText("Replace them, or keep them (those windows are then not exported)?")
        replace = box.addButton("Replace", QtWidgets.QMessageBox.ButtonRole.YesRole)
        keep = box.addButton("Keep them", QtWidgets.QMessageBox.ButtonRole.NoRole)
        box.addButton(QtWidgets.QMessageBox.StandardButton.Cancel)
        box.exec()
        clicked = box.clickedButton()
        return (QtWidgets.QMessageBox.StandardButton.Yes if clicked is replace
                else QtWidgets.QMessageBox.StandardButton.No if clicked is keep
                else QtWidgets.QMessageBox.StandardButton.Cancel)

    def accept(self) -> None:
        """Export: the files already in the folder replaced or kept (asked); the folder made if needed."""
        self.refresh()
        if not self.btn_export.isEnabled():
            return
        fmt, folder = self.format(), self.folder()
        rows = self.exported_rows()
        existing = [k for k in rows if self.rows[k].status == "replace"]
        if existing:
            answer = self._ask(len(existing))
            if answer == QtWidgets.QMessageBox.StandardButton.Cancel:
                return
            if answer == QtWidgets.QMessageBox.StandardButton.No:
                rows = [k for k in rows if k not in existing]
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "Batch Export", f"Could not make the folder {folder}:\n{exc}")
            return
        self._jobs = [(self.rows[k].widget, self.rows[k].plot(),
                       folder / file_name(self.rows[k].stem, fmt)) for k in rows]
        self.settings.setValue(FOLDER_KEY, str(folder))
        self.settings.setValue(FORMAT_KEY, fmt.key)
        if fmt.kind in ("raster", "vector"):  # (as Save As: its next pictures start with them too)
            options = self.options()
            self.settings.setValue("save_as/map_only", options["map_only"])
            self.settings.setValue("save_as/dpi", options["dpi"])
            self.settings.setValue("save_as/jpeg_quality", options["quality"])
        super().accept()

    def jobs(self) -> list[tuple[object, object, Path]]:
        """After Export: (window, plot, file) of each window to save."""
        return list(self._jobs)


def run_batch(jobs: list[tuple[object, object, Path]], fmt: export.SaveFormat, options: dict,
              progress: Callable[[int, Path], bool] | None = None) -> tuple[list[Path], list[str]]:
    """Each window saved by :func:`.export.save`: (the files written, the errors as "file: why").  ``progress(k,
    path)`` before each one; False stops."""
    saved, errors = [], []
    for k, (widget, plot, path) in enumerate(jobs):
        if progress is not None and not progress(k, path):
            break
        try:
            export.save(path, fmt, widget, plot, **options)
            saved.append(path)
        except Exception as exc:  # (one window that cannot be saved: the others still are)
            errors.append(f"{path.name}: {type(exc).__name__}: {exc}")
    return saved, errors
