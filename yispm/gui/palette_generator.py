# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Miscellaneous ▸ Color palette generator: colour palettes made from a picture of a colour bar or
from a colour map of Matplotlib, saved for this program or in other palette formats.

:class:`PaletteGeneratorDialog` — one window per source, not tied to the windows of the workspace:

* *Palette from image...* — a picture (PNG, TIFF, JPEG: e.g. a colour bar cut from a figure); its colours are read
  along a line, drawn on the picture: across its longer side at first (or horizontal, vertical), at a chosen
  place of the other side, averaged over a few pixels across, between two places along it (a frame or labels at
  the ends left out);
* *Palette from Matplotlib...* — every colour map of Matplotlib (by group, as its documentation sorts them, or
  found by name), each shown with its colours.

Then the number of control points (2…256: evenly spaced, or where the colours bend most), Reverse, the name, and
the format — this program's ``*.lut``, the classic ``*.lut``, a ``*.pal`` colour table or a ``*.cpal`` colour ramp
(:mod:`.palettes`).  The preview shows the colours of the source over those of the palette, the control points
between them, and the largest difference between the two.  A ``*.lut`` can be saved straight in the palettes folder
of the program (offered at once when the colour maps come from that folder), a ``*.cpal`` in the colour palettes
folder of the acquisition software that reads them (when installed); else a file is chosen.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .. import APP_NAME
from . import colormaps, palettes
from .palettes import (ADAPTIVE, CREATEC_FORMAT, ENTRIES, EVEN, NANONIS_FORMAT, PROGRAM_FORMAT, WSXM_FORMAT,
                       palette_from_colours)

IMAGE, MATPLOTLIB = "image", "matplotlib"
TITLES = {IMAGE: "Palette from Image", MATPLOTLIB: "Palette from Matplotlib"}
IMAGE_FILTER = "Pictures (*.png *.tif *.tiff *.jpg *.jpeg);;All files (*)"
FORMATS = {PROGRAM_FORMAT: (f"{APP_NAME} (.lut)", ".lut", f"{APP_NAME} palettes"),  # (button, extension, files)
           WSXM_FORMAT: ("WSxM (.lut)", ".lut", "WSxM palettes"),  # (named by the software they are for)
           CREATEC_FORMAT: ("Createc (.pal)", ".pal", "Createc colour tables"),
           NANONIS_FORMAT: ("Nanonis (.cpal)", ".cpal", "Nanonis colour palettes")}
DIRECTIONS = {"auto": "Across the longer side", "horizontal": "Horizontal", "vertical": "Vertical"}
PLACEMENTS = {EVEN: "Evenly spaced", ADAPTIVE: "Where the colours bend most"}
DEFAULT_POINTS = 16
STORE = "palettegen"
ALL_GROUPS, OTHER_GROUP = "All colour maps", "Other"
# the groups of Matplotlib's documentation (Choosing Colormaps); the names ending in _r: reversed, in their group
MATPLOTLIB_GROUPS = {
    "Perceptually uniform sequential": "viridis plasma inferno magma cividis",
    "Sequential": "Greys Purples Blues Greens Oranges Reds YlOrBr YlOrRd OrRd PuRd RdPu BuPu GnBu PuBu YlGnBu PuBuGn "
                  "BuGn YlGn Grays",
    "Sequential (2)": "binary gist_yarg gist_gray gray bone pink spring summer autumn winter cool Wistia hot afmhot "
                      "gist_heat copper grey gist_grey gist_yerg",
    "Diverging": "PiYG PRGn BrBG PuOr RdGy RdBu RdYlBu RdYlGn Spectral coolwarm bwr seismic berlin managua vanimo",
    "Cyclic": "twilight twilight_shifted hsv",
    "Qualitative": "Pastel1 Pastel2 Paired Accent Dark2 Set1 Set2 Set3 tab10 tab20 tab20b tab20c",
    "Miscellaneous": "flag prism ocean gist_earth terrain gist_stern gnuplot gnuplot2 CMRmap cubehelix brg "
                     "gist_rainbow rainbow jet turbo nipy_spectral gist_ncar",
}
_GROUP_OF = {name: group for group, names in MATPLOTLIB_GROUPS.items() for name in names.split()}


# ------------------------------------------------------------------ sources of colours
def read_image(path: str | Path) -> np.ndarray:
    """The (height, width, 3) uint8 RGB pixels of a picture (PNG, TIFF, JPEG...: turned as it says, transparent
    parts on white).  ValueError if it cannot be read."""
    reader = QtGui.QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError(f"{Path(path).name}: {reader.errorString()}")
    canvas = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB888)
    canvas.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(canvas)
    painter.drawImage(0, 0, image)
    painter.end()
    height, width = canvas.height(), canvas.width()
    data = np.frombuffer(canvas.constBits(), np.uint8, count=canvas.sizeInBytes()).reshape(height,
                                                                                            canvas.bytesPerLine())
    return data[:, :3 * width].reshape(height, width, 3).copy()


def sample_line(pixels: np.ndarray, direction: str = "auto", position: float = 0.5, width: int = 1,
                start: float = 0.0, end: float = 1.0) -> tuple[np.ndarray, str]:
    """The colours along a line of the picture ``pixels`` ((height, width, 3)): horizontal or vertical (``auto``:
    across the longer side), at ``position`` (0…1) of the other side, averaged over ``width`` pixels across,
    from ``start`` to ``end`` (0…1) along it: ((n, 3) float, the direction)."""
    height, wide = pixels.shape[:2]
    if direction not in ("horizontal", "vertical"):
        direction = "horizontal" if wide >= height else "vertical"
    along, across = (wide, height) if direction == "horizontal" else (height, wide)
    band = int(np.clip(width, 1, across))
    centre = int(round(np.clip(position, 0.0, 1.0) * (across - 1)))
    low = int(np.clip(centre - (band - 1) // 2, 0, across - band))
    first, last = sorted(int(round(np.clip(v, 0.0, 1.0) * (along - 1))) for v in (start, end))
    if direction == "horizontal":
        colours = pixels[low:low + band, first:last + 1].astype(float).mean(axis=0)
    else:
        colours = pixels[first:last + 1, low:low + band].astype(float).mean(axis=1)
    return colours, direction


def matplotlib_names() -> list[str]:
    """The colour maps of Matplotlib, by name.  RuntimeError if Matplotlib is not installed."""
    try:
        from matplotlib import colormaps as maps
    except ImportError as exc:
        raise RuntimeError("Matplotlib is not installed: py -m pip install matplotlib") from exc
    return sorted(maps, key=str.casefold)


def matplotlib_group(name: str) -> str:
    """The group of a colour map of Matplotlib (its reversed one, ``…_r``: the same)."""
    return _GROUP_OF.get(name[:-2] if name.endswith("_r") else name, OTHER_GROUP)


def matplotlib_colours(name: str, count: int = ENTRIES) -> np.ndarray:
    """(count, 3) colours (0…255) of the colour map ``name`` of Matplotlib, evenly spaced from its low end."""
    from matplotlib import colormaps as maps

    return np.asarray(maps[name](np.linspace(0.0, 1.0, count)), dtype=float)[:, :3] * 255.0


def _strip(colours) -> QtGui.QImage:
    """A one-pixel-high picture of ``colours`` ((n, 3), 0…255)."""
    row = np.ascontiguousarray(np.clip(np.round(colours), 0, 255).astype(np.uint8).reshape(1, -1, 3))
    return QtGui.QImage(row.data, row.shape[1], 1, 3 * row.shape[1], QtGui.QImage.Format.Format_RGB888).copy()


def _file_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "Palette"


def _same_folder(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))
    except OSError:
        return False


# ------------------------------------------------------------------ the window
class PaletteGeneratorDialog(QtWidgets.QDialog):
    """Palette from image / from Matplotlib (see the module's description)."""

    saved = QtCore.Signal(object)  # the path of a palette written

    def __init__(self, source: str = IMAGE, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(parent)
        self.source, self.store = source, store
        self.program_folder = palettes.DEFAULT_FOLDER  # the palettes folder of the program
        self.nanonis_folder = palettes.nanonis_palette_folder()  # where *.cpal palettes are taken from
        self.pixels: np.ndarray | None = None          # the picture (Palette from image)
        self.image_path: Path | None = None
        self.palette: palettes.Palette | None = None   # the palette generated...
        self.ideal: np.ndarray | None = None           # ...and the colours of the source as 256 entries
        self._name_typed = False                       # the name typed: kept when the source changes
        self._matplotlib_error = ""
        self.setWindowTitle(TITLES[source])
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self._image_box() if source == IMAGE else self._matplotlib_box(), 1)
        layout.addWidget(self._palette_box())
        layout.addWidget(self._output_box())
        self.label_status = QtWidgets.QLabel()
        self.label_status.setWordWrap(True)
        self.label_status.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.label_status)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        self.btn_save = QtWidgets.QPushButton("Save palette")
        self.btn_save.setDefault(True)
        self.btn_save.setToolTip("Write the palette in the format chosen")
        close = QtWidgets.QPushButton("Close")
        buttons.addWidget(self.btn_save)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.btn_save.clicked.connect(lambda: self.save())
        close.clicked.connect(self.close)
        self._restore()
        self._connect()
        self.resize(640, 780 if source == IMAGE else 860)
        if source == MATPLOTLIB:
            self._filter_maps()
            if not self.choose_map(self._stored("map", "viridis")) and self.list_maps.count():
                self.list_maps.setCurrentRow(0)
        self._update()

    # ------------------------------------------------------------------ the boxes
    def _image_box(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Picture of the colour bar")
        layout = QtWidgets.QVBoxLayout(box)
        row = QtWidgets.QHBoxLayout()
        self.edit_file = QtWidgets.QLineEdit()
        self.edit_file.setReadOnly(True)
        self.edit_file.setPlaceholderText("A PNG, TIFF or JPEG picture of a colour bar")
        browse = QtWidgets.QPushButton("Browse...")
        browse.clicked.connect(lambda: self.load_image())
        row.addWidget(QtWidgets.QLabel("File:"))
        row.addWidget(self.edit_file, 1)
        row.addWidget(browse)
        layout.addLayout(row)
        self.label_picture = QtWidgets.QLabel("No picture yet: Browse...")
        self.label_picture.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.label_picture.setMinimumHeight(150)
        self.label_picture.setStyleSheet("QLabel { background: #f4f4f4; border: 1px solid #c8c8c8; color: #777; }")
        self.label_picture.setToolTip("The picture and, in red, the line along which its colours are read (from the "
                                      "▸ mark: entry 0, the lowest value)")
        layout.addWidget(self.label_picture, 1)
        form = QtWidgets.QFormLayout()
        self.combo_direction = QtWidgets.QComboBox()
        for key, text in DIRECTIONS.items():
            self.combo_direction.addItem(text, key)
        self.combo_direction.setToolTip("The direction of the line: across the longer side of the picture (a colour "
                                        "bar), or horizontal / vertical")
        form.addRow("Line:", self.combo_direction)
        self.spin_position = self._percent(50.0, "Where the line crosses the picture: a share of its height (a "
                                                 "horizontal line) or of its width (a vertical one)")
        self.spin_width = QtWidgets.QSpinBox()
        self.spin_width.setRange(1, 1000)
        self.spin_width.setSuffix(" px")
        self.spin_width.setToolTip("The pixels across the line averaged (more: the noise of a JPEG picture smoothed)")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.spin_position)
        row.addWidget(QtWidgets.QLabel("averaged over"))
        row.addWidget(self.spin_width)
        row.addStretch(1)
        form.addRow("Line at:", row)
        self.spin_start = self._percent(0.0, "Where along the line the colours start (e.g. after a frame or a label)")
        self.spin_end = self._percent(100.0, "Where along the line the colours end")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("from"))
        row.addWidget(self.spin_start)
        row.addWidget(QtWidgets.QLabel("to"))
        row.addWidget(self.spin_end)
        row.addStretch(1)
        form.addRow("Colours read:", row)
        layout.addLayout(form)
        return box

    @staticmethod
    def _percent(value: float, tip: str) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(0.0, 100.0)
        spin.setDecimals(1)
        spin.setSuffix(" %")
        spin.setValue(value)
        spin.setToolTip(tip)
        return spin

    def _matplotlib_box(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Colour maps of Matplotlib")
        layout = QtWidgets.QVBoxLayout(box)
        row = QtWidgets.QHBoxLayout()
        self.combo_group = QtWidgets.QComboBox()
        self.combo_group.addItems([ALL_GROUPS, *MATPLOTLIB_GROUPS, OTHER_GROUP])
        self.combo_group.setToolTip("The groups of Matplotlib's colour maps")
        self.edit_filter = QtWidgets.QLineEdit()
        self.edit_filter.setPlaceholderText("Find a name")
        self.edit_filter.setClearButtonEnabled(True)
        row.addWidget(QtWidgets.QLabel("Group:"))
        row.addWidget(self.combo_group, 1)
        row.addWidget(self.edit_filter, 1)
        layout.addLayout(row)
        self.list_maps = QtWidgets.QListWidget()
        self.list_maps.setIconSize(QtCore.QSize(140, 14))
        self.list_maps.setUniformItemSizes(True)
        self.list_maps.setToolTip("Every colour map of Matplotlib (…_r: the same, reversed)")
        layout.addWidget(self.list_maps, 1)
        self.label_count = QtWidgets.QLabel()
        self.label_count.setStyleSheet("color: #555;")
        layout.addWidget(self.label_count)
        try:
            names = matplotlib_names()
        except RuntimeError as exc:
            self._matplotlib_error = str(exc)
            names = []
        for name in names:
            item = QtWidgets.QListWidgetItem(name)
            pixmap = QtGui.QPixmap.fromImage(_strip(matplotlib_colours(name, 140)).scaled(140, 14))
            item.setIcon(QtGui.QIcon(pixmap))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, matplotlib_group(name))
            item.setToolTip(matplotlib_group(name))
            self.list_maps.addItem(item)
        return box

    def _palette_box(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Palette")
        form = QtWidgets.QFormLayout(box)
        self.edit_name = QtWidgets.QLineEdit()
        self.edit_name.setToolTip("The name of the palette: its file name")
        form.addRow("Name:", self.edit_name)
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(2, ENTRIES)
        self.spin_points.setValue(DEFAULT_POINTS)
        self.spin_points.setToolTip("The control points of the palette (2…256): its colours there, straight lines "
                                    "between them (256: every entry)")
        self.combo_placement = QtWidgets.QComboBox()
        for key, text in PLACEMENTS.items():
            self.combo_placement.addItem(text, key)
        self.combo_placement.setToolTip("Evenly spaced along the palette, or each one where the palette drawn by "
                                        "the others differs most from the source (bends and steps kept)")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.spin_points)
        row.addWidget(QtWidgets.QLabel("placed:"))
        row.addWidget(self.combo_placement)
        row.addStretch(1)
        form.addRow("Control points:", row)
        self.check_reverse = QtWidgets.QCheckBox("Reverse (the last colour for the lowest value)")
        form.addRow(self.check_reverse)
        self.label_preview = QtWidgets.QLabel()
        self.label_preview.setToolTip("Top: the colours of the source; bottom: the palette; between them: its control "
                                      "points.  Left: entry 0, the lowest value")
        form.addRow("Preview:", self.label_preview)
        self.label_quality = QtWidgets.QLabel()
        self.label_quality.setStyleSheet("color: #555;")
        form.addRow(self.label_quality)
        return box

    def _output_box(self) -> QtWidgets.QGroupBox:
        box = QtWidgets.QGroupBox("Output")
        layout = QtWidgets.QVBoxLayout(box)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Format:"))
        self.format_group = QtWidgets.QButtonGroup(self)
        self.format_buttons: dict[str, QtWidgets.QPushButton] = {}
        tips = {PROGRAM_FORMAT: f"{APP_NAME}'s palette file (*.lut): control points, offered in Palette Settings",
                WSXM_FORMAT: f"WSxM palette file (*.lut): control points (read by {APP_NAME} too)",
                CREATEC_FORMAT: "Createc colour table (*.pal): its 256 colours, loaded in Createc (e.g. by a right "
                                "click on its palette bar)",
                NANONIS_FORMAT: "Nanonis colour palette (*.cpal): the control points on the scale 0…252 (253 at "
                                "most), listed by Nanonis from its Color palettes folder"}
        for key, (text, _extension, _files) in FORMATS.items():
            button = QtWidgets.QPushButton(text)
            button.setCheckable(True)
            button.setToolTip(tips[key])
            self.format_group.addButton(button)
            self.format_buttons[key] = button
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        self.check_folder = QtWidgets.QCheckBox(f"Save in the palettes folder of {APP_NAME}")
        self.check_folder.setToolTip("Straight in the palettes folder (a palette of the same name: asked first); "
                                     "else a file to choose")
        layout.addWidget(self.check_folder)
        self.label_folder = QtWidgets.QLabel()
        self.label_folder.setStyleSheet("color: #555;")
        self.label_folder.setWordWrap(True)
        self.label_folder.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.label_folder)
        return box

    # ------------------------------------------------------------------ settings
    def _stored(self, key: str, default, kind=str):
        return self.store.value(f"{STORE}/{key}", default, type=kind) if self.store is not None else default

    def _restore(self) -> None:
        self.spin_points.setValue(self._stored("points", DEFAULT_POINTS, int))
        self.combo_placement.setCurrentIndex(max(self.combo_placement.findData(self._stored("placement", EVEN)), 0))
        self.format_buttons.get(self._stored("format", PROGRAM_FORMAT),
                                self.format_buttons[PROGRAM_FORMAT]).setChecked(True)
        self.check_folder.setChecked(self._stored("in_folder", True, bool))
        if self.source == IMAGE:
            self.combo_direction.setCurrentIndex(max(self.combo_direction.findData(self._stored("direction", "auto")),
                                                     0))
            self.spin_width.setValue(self._stored("width", 1, int))
        self._format_changed()

    def _keep_settings(self) -> None:
        if self.store is None:
            return
        values = {"points": self.spin_points.value(), "placement": self.combo_placement.currentData(),
                  "format": self.output_format(), "in_folder": self.check_folder.isChecked()}
        if self.source == IMAGE:
            values.update(direction=self.combo_direction.currentData(), width=self.spin_width.value())
        elif self.list_maps.currentItem() is not None:
            values["map"] = self.list_maps.currentItem().text()
        for key, value in values.items():
            self.store.setValue(f"{STORE}/{key}", value)

    def _connect(self) -> None:
        self.spin_points.valueChanged.connect(self._update)
        self.combo_placement.currentIndexChanged.connect(self._update)
        self.check_reverse.toggled.connect(self._update)
        self.edit_name.textEdited.connect(self._name_edited)
        self.format_group.buttonToggled.connect(self._format_changed)
        if self.source == IMAGE:
            for spin in (self.spin_position, self.spin_start, self.spin_end):
                spin.valueChanged.connect(self._update)
            self.spin_width.valueChanged.connect(self._update)
            self.combo_direction.currentIndexChanged.connect(self._update)
        else:
            self.list_maps.currentItemChanged.connect(self._map_chosen)
            self.combo_group.currentIndexChanged.connect(self._filter_maps)
            self.edit_filter.textChanged.connect(self._filter_maps)

    def output_format(self) -> str:
        return next((key for key, button in self.format_buttons.items() if button.isChecked()), PROGRAM_FORMAT)

    def set_output_format(self, kind: str) -> None:
        self.format_buttons[kind].setChecked(True)

    def palette_folder(self, kind: str | None = None) -> Path | None:
        """The folder a palette of format ``kind`` can be saved straight into: the program's palettes folder (a
        *.lut), the acquisition software's (a *.cpal, when installed); None: none (a *.pal)."""
        kind = kind or self.output_format()
        if kind in (PROGRAM_FORMAT, WSXM_FORMAT):
            return Path(self.program_folder)
        if kind == NANONIS_FORMAT and Path(self.nanonis_folder).is_dir():
            return Path(self.nanonis_folder)
        return None

    def _format_changed(self, *_args) -> None:
        """The palettes folder of the format: the program's for a *.lut, the acquisition software's for a *.cpal,
        none for a *.pal."""
        kind = self.output_format()
        folder = self.palette_folder(kind)
        self.check_folder.setEnabled(folder is not None)
        self.check_folder.setText("Save in the Color palettes folder of Nanonis"
                                  if kind == NANONIS_FORMAT else f"Save in the palettes folder of {APP_NAME}")
        if kind == CREATEC_FORMAT:
            text = "A Createc colour table: saved where you choose (load it in Createc)"
        elif kind == NANONIS_FORMAT:
            text = str(folder) if folder is not None else ("No Color palettes folder of Nanonis was found on this "
                                                           "computer: saved where you choose")
        else:
            in_use = _same_folder(self.program_folder, palettes.palette_folder())
            text = f"{self.program_folder}" + ("" if in_use else f"   (the colour maps come now from "
                                                                  f"{palettes.palette_folder()})")
        self.label_folder.setText(text)

    def _name_edited(self, text: str) -> None:
        self._name_typed = bool(text.strip())
        self._update()

    def _set_name(self, name: str) -> None:
        """The name of a new source, unless one was typed."""
        if not self._name_typed:
            self.edit_name.setText(name)

    # ------------------------------------------------------------------ sources
    def load_image(self, path: str | Path | None = None) -> bool:
        """Browse... (or ``path``): the picture whose colours make the palette."""
        if path is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Picture of a colour bar",
                                                            self._stored("image_folder", str(Path.home())),
                                                            IMAGE_FILTER)
            if not path:
                return False
        path = Path(path)
        try:
            pixels = read_image(path)
        except ValueError as exc:
            self._status(str(exc), error=True)
            return False
        self.pixels, self.image_path = pixels, path
        self.edit_file.setText(str(path))
        if self.store is not None:
            self.store.setValue(f"{STORE}/image_folder", str(path.parent))
        self._set_name(path.stem)
        self._update()
        self._status(f"{path.name}: {pixels.shape[1]} × {pixels.shape[0]} pixels")
        return True

    def _filter_maps(self, *_args) -> None:
        group, text = self.combo_group.currentText(), self.edit_filter.text().strip().casefold()
        shown = 0
        for row in range(self.list_maps.count()):
            item = self.list_maps.item(row)
            visible = (group == ALL_GROUPS or item.data(QtCore.Qt.ItemDataRole.UserRole) == group) \
                and text in item.text().casefold()
            item.setHidden(not visible)
            shown += visible
        self.label_count.setText(f"{shown} of {self.list_maps.count()} colour maps (names ending in _r: reversed)")

    def choose_map(self, name: str) -> bool:
        """The colour map ``name`` of Matplotlib chosen."""
        items = self.list_maps.findItems(name, QtCore.Qt.MatchFlag.MatchExactly)
        if items:
            self.list_maps.setCurrentItem(items[0])
        return bool(items)

    def _map_chosen(self, *_args) -> None:
        item = self.list_maps.currentItem()
        if item is not None:
            self._set_name(item.text())
        self._update()

    def source_colours(self) -> np.ndarray | None:
        """The colours of the source, from the lowest value up (None: none chosen)."""
        if self.source == IMAGE:
            if self.pixels is None:
                return None
            colours, direction = sample_line(self.pixels, self.combo_direction.currentData(),
                                             self.spin_position.value() / 100.0, self.spin_width.value(),
                                             self.spin_start.value() / 100.0, self.spin_end.value() / 100.0)
            self._draw_picture(direction)
            return colours
        item = self.list_maps.currentItem()
        return matplotlib_colours(item.text()) if item is not None else None

    # ------------------------------------------------------------------ the palette
    def _update(self, *_args) -> None:
        """The palette made again, its preview drawn."""
        colours = self.source_colours()
        if colours is None or len(colours) == 0:
            self.palette = self.ideal = None
            self.label_preview.setPixmap(QtGui.QPixmap())
            self.label_quality.setText("")
            self.btn_save.setEnabled(False)
            if self._matplotlib_error:
                self._status(self._matplotlib_error, error=True)
            return
        if self.check_reverse.isChecked():
            colours = colours[::-1]
        self.palette, self.ideal = palette_from_colours(_file_name(self.edit_name.text()), colours,
                                                        self.spin_points.value(), self.combo_placement.currentData())
        entries = [x for x, _v in self.palette.points["red"]]
        difference = float(np.max(np.abs(self.palette.table().astype(float) - self.ideal)))
        self._draw_preview(entries)
        self.label_quality.setText(f"{len(entries)} control points; the largest difference from the source: "
                                   f"{difference:.1f} levels (of 255)")
        self.btn_save.setEnabled(True)

    def _draw_preview(self, entries: list[int]) -> None:
        width, strip, gap = 512, 26, 12
        pixmap = QtGui.QPixmap(width, 2 * strip + gap)
        pixmap.fill(QtGui.QColor("white"))
        painter = QtGui.QPainter(pixmap)
        painter.drawImage(QtCore.QRectF(0, 0, width, strip), _strip(self.ideal))
        painter.drawImage(QtCore.QRectF(0, strip + gap, width, strip), _strip(self.palette.table()))
        painter.setPen(QtGui.QPen(QtGui.QColor(60, 60, 60), 1))
        for entry in entries:
            x = (entry + 0.5) / ENTRIES * width
            painter.drawLine(QtCore.QPointF(x, strip + 2), QtCore.QPointF(x, strip + gap - 2))
        painter.end()
        self.label_preview.setPixmap(pixmap)

    def _draw_picture(self, direction: str) -> None:
        """The picture, the line read in red (its band, if wider than a pixel), ▸ at its start."""
        height, width = self.pixels.shape[:2]
        image = QtGui.QImage(np.ascontiguousarray(self.pixels).data, width, height, 3 * width,
                             QtGui.QImage.Format.Format_RGB888).copy()
        pixmap = QtGui.QPixmap.fromImage(image).scaled(
            QtCore.QSize(580, 200), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation)
        sx, sy = pixmap.width() / width, pixmap.height() / height
        horizontal = direction == "horizontal"
        along, across = (width, height) if horizontal else (height, width)
        band = min(self.spin_width.value(), across)
        centre = round(self.spin_position.value() / 100.0 * (across - 1))
        low = int(np.clip(centre - (band - 1) // 2, 0, across - band))
        first, last = sorted(round(v / 100.0 * (along - 1)) for v in (self.spin_start.value(), self.spin_end.value()))
        if horizontal:
            rect = QtCore.QRectF(first * sx, low * sy, (last + 1 - first) * sx, band * sy)
        else:
            rect = QtCore.QRectF(low * sx, first * sy, band * sx, (last + 1 - first) * sy)
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor(230, 0, 0), 1.5))
        painter.setBrush(QtGui.QColor(255, 0, 0, 50) if band > 1 else QtCore.Qt.BrushStyle.NoBrush)
        if band * (sy if horizontal else sx) < 2:  # (a thin band: a line)
            centre_line = rect.center()
            if horizontal:
                painter.drawLine(QtCore.QPointF(rect.left(), centre_line.y()), QtCore.QPointF(rect.right(),
                                                                                             centre_line.y()))
            else:
                painter.drawLine(QtCore.QPointF(centre_line.x(), rect.top()), QtCore.QPointF(centre_line.x(),
                                                                                            rect.bottom()))
        else:
            painter.drawRect(rect)
        reverse = self.check_reverse.isChecked()
        if horizontal:
            start = QtCore.QPointF(rect.right() if reverse else rect.left(), rect.center().y())
        else:
            start = QtCore.QPointF(rect.center().x(), rect.bottom() if reverse else rect.top())
        self._draw_start(painter, start, horizontal, reverse)
        painter.end()
        self.label_picture.setPixmap(pixmap)

    @staticmethod
    def _draw_start(painter: QtGui.QPainter, at: QtCore.QPointF, horizontal: bool, reverse: bool) -> None:
        """▸ where entry 0 is read, pointing along the line (Reverse: from the other end, back)."""
        size = 7.0
        sign = -1.0 if reverse else 1.0
        if horizontal:
            points = [at + QtCore.QPointF(0, -size), at + QtCore.QPointF(sign * size, 0), at + QtCore.QPointF(0, size)]
        else:
            points = [at + QtCore.QPointF(-size, 0), at + QtCore.QPointF(0, sign * size), at + QtCore.QPointF(size, 0)]
        painter.setBrush(QtGui.QColor(230, 0, 0))
        painter.drawPolygon(QtGui.QPolygonF(points))

    # ------------------------------------------------------------------ saving
    def save(self, path: str | Path | None = None, overwrite: bool | None = None) -> Path | None:
        """Save palette: in the palettes folder of the format (:meth:`palette_folder`, when ticked; a file of that
        name: ``overwrite`` — None: asked), else in ``path`` (None: a file chosen)."""
        if self.palette is None:
            QtWidgets.QMessageBox.information(self, self.windowTitle(), "Choose a picture first" if self.source == IMAGE
                                              else "Choose a colour map first")
            return None
        kind = self.output_format()
        extension = FORMATS[kind][1]
        name = _file_name(self.edit_name.text())
        folder = self.palette_folder(kind)
        if path is None and folder is not None and self.check_folder.isChecked():
            path = folder / f"{name}{extension}"
            if path.exists():
                if overwrite is None:
                    overwrite = QtWidgets.QMessageBox.question(
                        self, self.windowTitle(), f"A palette “{path.name}” is in the palettes folder already: "
                                                  f"replace it?") == QtWidgets.QMessageBox.StandardButton.Yes
                if not overwrite:
                    return None
        elif path is None:
            folder = self._stored("folder", str(self.image_path.parent if self.image_path else Path.home()))
            chosen, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save palette",
                                                              str(Path(folder) / f"{name}{extension}"),
                                                              f"{FORMATS[kind][2]} (*{extension})")
            if not chosen:
                return None
            path = Path(chosen if chosen.lower().endswith(extension) else chosen + extension)
            if self.store is not None:
                self.store.setValue(f"{STORE}/folder", str(path.parent))
        path = Path(path)
        palette = self.palette.copy()
        try:
            if kind == PROGRAM_FORMAT:
                palettes.write_palette(path, palette)
            elif kind == WSXM_FORMAT:
                palettes.write_wsxm_palette(path, palette)
            elif kind == NANONIS_FORMAT:
                palettes.write_nanonis_palette(path, palette)
            else:
                palettes.write_createc_palette(path, palette.table())
        except (OSError, UnicodeEncodeError) as exc:
            QtWidgets.QMessageBox.warning(self, self.windowTitle(), f"The palette cannot be written: {exc}")
            return None
        self._keep_settings()
        lut = kind in (PROGRAM_FORMAT, WSXM_FORMAT)
        if lut and _same_folder(path.parent, palettes.palette_folder()):
            colormaps.register_lut(path)
            self._status(f"Saved: {path.name} in the palettes folder — offered in Palette Settings at once")
        elif kind == NANONIS_FORMAT and _same_folder(path.parent, self.nanonis_folder):
            self._status(f"Saved: {path.name} in the Color palettes folder of Nanonis — listed among its palettes")
        elif lut and _same_folder(path.parent, self.program_folder):
            self._status(f"Saved: {path} (the colour maps come now from {palettes.palette_folder()}: File ▸ "
                         f"Settings ▸ Palette folder ▸ Default to use {APP_NAME}'s folder)")
        else:
            self._status(f"Saved: {path}")
        self.saved.emit(path)
        return path

    def _status(self, text: str, error: bool = False) -> None:
        colour = "#b00000" if error else "#006400"
        self.label_status.setText(f"<span style='color:{colour}'>{text.replace('&', '&amp;').replace('<', '&lt;')}"
                                  f"</span>")

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self._keep_settings()
        super().closeEvent(event)
