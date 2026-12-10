# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Heuristic Open...: open any file by describing how its data are stored.

Left: the layout — file structure, data type, ASCII format, real amplitudes and
advanced options.  The light bulbs suggest one value from the file content,
"Suggest all" the whole layout.  Right: saved configurations (for formats
opened often) and a preview that follows every change; "Load" opens the data
in an ordinary window, where all the tools of the program apply.

The reading and the suggestions are in :mod:`yispm.io.heuristic` (no Qt).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import ImageData
from ..io import heuristic
from ..io.heuristic import RawLayout
from .data_windows import ImagePlot, set_axis_label, style_plot
from .icons import lightbulb_icon

XY_UNITS = ["pm", "Å", "nm", "µm", "mm", "m", "px"]
Z_UNITS = ["pm", "Å", "nm", "µm", "mm", "m", "fA", "pA", "nA", "µA", "mA", "A", "µV", "mV", "V",
           "Hz", "kHz", "MHz", "pN", "nN", "µN", "N", "deg", "a.u."]
# (data type, label), in two columns
DATA_TYPE_LABELS = [("int8", "Integer (8 bits)"), ("float32", "Float (32 bits)"),
                    ("int16", "Integer (16 bits)"), ("float64", "Float (64 bits)"),
                    ("int32", "Integer (32 bits)"), ("ascii", "ASCII")]
Z_MODES = [("range", "Data range: 0 to Z amplitude"), ("factor", "Value × Z amplitude")]
PREVIEW_DELAY_MS = 250


class HeuristicOpenDialog(QtWidgets.QDialog):
    """The Heuristic Open window; after ``exec()``, ``dataset`` holds the data loaded."""

    def __init__(self, settings: QtCore.QSettings, path: str | Path | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Heuristic open")
        self.settings = settings
        self.dataset = None
        self._updating = False
        self._preview_timer = QtCore.QTimer(self, singleShot=True, interval=PREVIEW_DELAY_MS)
        self._preview_timer.timeout.connect(self.update_preview)
        self._build_ui()
        self._refresh_configurations()
        saved = self.settings.value("heuristic/layout", "")
        try:
            self.set_layout(RawLayout.from_dict(json.loads(saved)) if saved else RawLayout())
        except (AttributeError, KeyError, TypeError, ValueError):  # (not a layout saved by the program)
            self.set_layout(RawLayout())
        self.resize(940, 680)
        if path:
            self.set_file(Path(path))
        else:
            self.update_preview()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self._file_group())
        left.addWidget(self._structure_group())
        left.addWidget(self._type_group())
        left.addWidget(self._ascii_group())
        left.addWidget(self._amplitude_group())
        left.addWidget(self._advanced_section())
        left.addStretch(1)

        right = QtWidgets.QVBoxLayout()
        right.addWidget(self._configuration_group())
        self.preview_map = ImagePlot()
        self.preview_curve = pg.PlotWidget(background="w")
        self.preview_curve.showGrid(x=True, y=True, alpha=0.2)
        style_plot(self.preview_curve)
        self.preview_message = QtWidgets.QLabel()
        self.preview_message.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.preview_message.setWordWrap(True)
        self.preview_message.setStyleSheet("QLabel { background: white; color: #555; border: 1px solid #ccc; }")
        self.preview = QtWidgets.QStackedWidget()
        for widget in (self.preview_message, self.preview_map, self.preview_curve):
            self.preview.addWidget(widget)
        right.addWidget(self.preview, 1)
        navigator = QtWidgets.QHBoxLayout()
        self.btn_previous = QtWidgets.QToolButton(text="<<")
        self.btn_next = QtWidgets.QToolButton(text=">>")
        self.spin_index = QtWidgets.QSpinBox()
        self.spin_index.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin_index.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.spin_index.setFixedWidth(50)
        self.spin_index.setToolTip("Image (or curve) shown in the preview, from 0")
        self.btn_previous.clicked.connect(lambda: self.spin_index.setValue(self.spin_index.value() - 1))
        self.btn_next.clicked.connect(lambda: self.spin_index.setValue(self.spin_index.value() + 1))
        self.spin_index.valueChanged.connect(self._show_preview_item)
        navigator.addStretch(1)
        for widget in (self.btn_previous, self.spin_index, self.btn_next):
            navigator.addWidget(widget)
        navigator.addStretch(1)
        right.addLayout(navigator)
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        right.addWidget(self.status)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_load = QtWidgets.QPushButton("Load")
        self.btn_load.setDefault(True)
        self.btn_preview = QtWidgets.QPushButton("Preview")
        self.btn_cancel = QtWidgets.QPushButton("Cancel")
        self.btn_load.clicked.connect(self.load)
        self.btn_preview.clicked.connect(self.update_preview)
        self.btn_cancel.clicked.connect(self.reject)
        buttons.addStretch(1)
        for button in (self.btn_load, self.btn_preview, self.btn_cancel):
            buttons.addWidget(button)
        buttons.addStretch(1)
        right.addLayout(buttons)

        main = QtWidgets.QHBoxLayout(self)
        left_widget = QtWidgets.QWidget()
        left_widget.setLayout(left)
        left_widget.setMaximumWidth(330)
        main.addWidget(left_widget)
        main.addLayout(right, 1)
        self._update_enabled()

    def _file_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("File name")
        layout = QtWidgets.QGridLayout(group)
        self.edit_file = QtWidgets.QLineEdit()
        self.edit_file.editingFinished.connect(lambda: self.set_file(Path(self.edit_file.text()))
                                               if self.edit_file.text().strip() else None)
        browse = QtWidgets.QToolButton(text="...")
        browse.setToolTip("Choose the file")
        browse.clicked.connect(self.browse)
        self.chk_auto = QtWidgets.QCheckBox("Suggest the layout when a file is chosen")
        self.chk_auto.setChecked(self.settings.value("heuristic/auto_suggest", True, type=bool))
        self.chk_auto.toggled.connect(lambda on: self.settings.setValue("heuristic/auto_suggest", on))
        layout.addWidget(self.edit_file, 0, 0)
        layout.addWidget(browse, 0, 1)
        layout.addWidget(self.chk_auto, 1, 0, 1, 2)
        return group

    def _bulb(self, tip: str, slot) -> QtWidgets.QToolButton:
        button = QtWidgets.QToolButton()
        button.setIcon(lightbulb_icon())
        button.setAutoRaise(True)
        button.setToolTip(tip)
        button.clicked.connect(slot)
        return button

    @staticmethod
    def _spin(minimum: int = 1) -> QtWidgets.QSpinBox:
        spin = QtWidgets.QSpinBox()
        spin.setRange(minimum, 2_000_000_000)
        spin.setGroupSeparatorShown(True)
        return spin

    def _structure_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("File structure")
        grid = QtWidgets.QGridLayout(group)
        self.spin_header = self._spin(0)
        self.spin_columns = self._spin()
        self.spin_rows = self._spin()
        self.spin_images = self._spin()
        self.chk_fixed = QtWidgets.QCheckBox("Fixed")
        self.chk_fixed.setToolTip("Keep this header size when suggesting the other values")
        grid.addWidget(QtWidgets.QLabel("Header size:"), 0, 0)
        grid.addWidget(self.spin_header, 0, 1)
        grid.addWidget(self._bulb("Suggest the header size (binary: the data end the file)",
                                  lambda: self._suggest(heuristic.suggest_header)), 0, 2)
        grid.addWidget(self.chk_fixed, 0, 3)
        grid.addWidget(QtWidgets.QLabel("Number of columns:"), 1, 0)
        grid.addWidget(self.spin_columns, 1, 1)
        grid.addWidget(self._bulb("Suggest the numbers of columns and rows",
                                  lambda: self._suggest(heuristic.suggest_size)), 1, 2, 2, 1)
        grid.addWidget(QtWidgets.QLabel("Number of rows:"), 2, 0)
        grid.addWidget(self.spin_rows, 2, 1)
        grid.addWidget(QtWidgets.QLabel("Number of images:"), 3, 0)
        grid.addWidget(self.spin_images, 3, 1)
        grid.addWidget(self._bulb("Suggest the number of images", lambda: self._suggest(heuristic.suggest_images)),
                       3, 2)
        self.radio_image = QtWidgets.QRadioButton("Image")
        self.radio_curve = QtWidgets.QRadioButton("Curve")
        self.radio_image.setToolTip("Images: rows × columns values each")
        self.radio_curve.setToolTip("Curves: binary/raw data = rows curves of columns points; "
                                    "ASCII matrix = one curve per column")
        kind = QtWidgets.QHBoxLayout()
        kind.addWidget(self.radio_image)
        kind.addWidget(self.radio_curve)
        grid.addLayout(kind, 4, 0, 1, 4)
        suggest_all = QtWidgets.QPushButton("Suggest all")
        suggest_all.setToolTip("Guess the whole layout from the file content")
        suggest_all.clicked.connect(self.suggest_all)
        grid.addWidget(suggest_all, 5, 0, 1, 4, QtCore.Qt.AlignmentFlag.AlignHCenter)
        for spin in (self.spin_header, self.spin_columns, self.spin_rows, self.spin_images):
            spin.valueChanged.connect(self._changed)
        for button in (self.radio_image, self.radio_curve):
            button.toggled.connect(self._changed)
        return group

    def _type_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("Data type")
        grid = QtWidgets.QGridLayout(group)
        self.type_buttons: dict[str, QtWidgets.QRadioButton] = {}
        for k, (key, label) in enumerate(DATA_TYPE_LABELS):
            button = QtWidgets.QRadioButton(label)
            button.toggled.connect(self._changed)
            grid.addWidget(button, k // 2, k % 2)
            self.type_buttons[key] = button
        self.chk_unsigned = QtWidgets.QCheckBox("Unsigned")
        self.chk_big_endian = QtWidgets.QCheckBox("Big endian")
        self.chk_big_endian.setToolTip("Most significant byte first (e.g. .sxm data, Macintosh/Motorola files)")
        self.chk_invert_x = QtWidgets.QCheckBox("Invert X")
        self.chk_invert_y = QtWidgets.QCheckBox("Invert Y")
        self.chk_invert_y.setToolTip("Tick when the file starts with the bottom row of the image")
        grid.addWidget(self.chk_unsigned, 3, 0)
        grid.addWidget(self.chk_invert_x, 3, 1)
        grid.addWidget(self.chk_big_endian, 4, 0)
        grid.addWidget(self.chk_invert_y, 4, 1)
        for box in (self.chk_unsigned, self.chk_big_endian, self.chk_invert_x, self.chk_invert_y):
            box.toggled.connect(self._changed)
        return group

    def _ascii_group(self) -> QtWidgets.QGroupBox:
        self.ascii_box = QtWidgets.QGroupBox("ASCII")
        layout = QtWidgets.QHBoxLayout(self.ascii_box)
        self.ascii_buttons: dict[str, QtWidgets.QRadioButton] = {}
        for key, label, tip in (("matrix", "Matrix", "One image row (or one point of each curve) per line"),
                                ("xyz", "XYZ", "Three columns x, y, z on a regular grid"),
                                ("raw", "Raw", "All numbers in reading order, like binary data")):
            button = QtWidgets.QRadioButton(label)
            button.setToolTip(tip)
            button.toggled.connect(self._changed)
            layout.addWidget(button)
            self.ascii_buttons[key] = button
        return self.ascii_box

    @staticmethod
    def _number_edit() -> QtWidgets.QLineEdit:
        edit = QtWidgets.QLineEdit()
        validator = QtGui.QDoubleValidator(0.0, 1e300, 12)
        validator.setLocale(QtCore.QLocale.c())  # "." as decimal separator
        edit.setValidator(validator)
        edit.setMaximumWidth(90)
        return edit

    def _unit_combo(self, units: list[str]) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox()
        combo.addItems(units)
        combo.setEditable(True)  # other units can be typed
        combo.currentTextChanged.connect(self._changed)
        return combo

    def _amplitude_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("Real amplitudes")
        grid = QtWidgets.QGridLayout(group)
        self.combo_x_unit, self.combo_y_unit = self._unit_combo(XY_UNITS), self._unit_combo(XY_UNITS)
        self.combo_z_unit = self._unit_combo(Z_UNITS)
        self.edit_x, self.edit_y, self.edit_z = self._number_edit(), self._number_edit(), self._number_edit()
        self.chk_z = QtWidgets.QCheckBox("Z Amplitude:")
        self.chk_z.setToolTip("Convert the values to a physical quantity (unticked: raw values, a.u.)")
        grid.addWidget(QtWidgets.QLabel("X Amplitude:"), 0, 0)
        grid.addWidget(self.combo_x_unit, 0, 1)
        grid.addWidget(self.edit_x, 0, 2)
        grid.addWidget(QtWidgets.QLabel("Y Amplitude:"), 1, 0)
        grid.addWidget(self.combo_y_unit, 1, 1)
        grid.addWidget(self.edit_y, 1, 2)
        grid.addWidget(self.chk_z, 2, 0)
        grid.addWidget(self.combo_z_unit, 2, 1)
        grid.addWidget(self.edit_z, 2, 2)
        for edit in (self.edit_x, self.edit_y, self.edit_z):
            edit.textChanged.connect(self._changed)
        self.chk_z.toggled.connect(self._changed)
        return group

    def _advanced_section(self) -> QtWidgets.QWidget:
        section = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(section)
        layout.setContentsMargins(0, 0, 0, 0)
        self.btn_advanced = QtWidgets.QToolButton(text="Advanced")
        self.btn_advanced.setCheckable(True)
        self.btn_advanced.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_advanced.setArrowType(QtCore.Qt.ArrowType.RightArrow)
        self.btn_advanced.setAutoRaise(True)
        self.advanced = QtWidgets.QGroupBox()
        form = QtWidgets.QFormLayout(self.advanced)
        self.spin_gap = self._spin(0)
        self.spin_gap.setToolTip("Bytes to skip between two images (binary files)")
        self.combo_z_mode = QtWidgets.QComboBox()
        for _, label in Z_MODES:
            self.combo_z_mode.addItem(label)
        self.combo_z_mode.setToolTip("How the Z amplitude converts the values: as the total range of each "
                                     "image, or as the size of one unit of the file")
        self.edit_signal = QtWidgets.QLineEdit()
        self.edit_signal.setToolTip("Name of the data (e.g. Z, Current, Phase)")
        self.chk_decimal_comma = QtWidgets.QCheckBox("Decimal comma (1,5)")
        self.chk_first_x = QtWidgets.QCheckBox("First column is X (ASCII curves)")
        form.addRow("Bytes between images:", self.spin_gap)
        form.addRow("Z conversion:", self.combo_z_mode)
        form.addRow("Signal name:", self.edit_signal)
        form.addRow(self.chk_decimal_comma)
        form.addRow(self.chk_first_x)
        self.advanced.setVisible(False)
        self.btn_advanced.toggled.connect(self._toggle_advanced)
        self.spin_gap.valueChanged.connect(self._changed)
        self.combo_z_mode.currentIndexChanged.connect(self._changed)
        self.edit_signal.textChanged.connect(self._changed)
        self.chk_decimal_comma.toggled.connect(self._changed)
        self.chk_first_x.toggled.connect(self._changed)
        layout.addWidget(self.btn_advanced)
        layout.addWidget(self.advanced)
        return section

    def _toggle_advanced(self, shown: bool) -> None:
        self.advanced.setVisible(shown)
        self.btn_advanced.setArrowType(QtCore.Qt.ArrowType.DownArrow if shown else QtCore.Qt.ArrowType.RightArrow)

    def _configuration_group(self) -> QtWidgets.QGroupBox:
        group = QtWidgets.QGroupBox("Heuristic Configuration Options")
        layout = QtWidgets.QHBoxLayout(group)
        self.combo_config = QtWidgets.QComboBox()
        self.combo_config.setToolTip("Layouts saved for formats opened often")
        style = self.style()
        buttons = []
        for icon, tip, slot in ((QtWidgets.QStyle.StandardPixmap.SP_DirOpenIcon,
                                 "Use the selected configuration", self.load_configuration),
                                (QtWidgets.QStyle.StandardPixmap.SP_DialogSaveButton,
                                 "Save the current layout as a configuration", self.save_configuration),
                                (QtWidgets.QStyle.StandardPixmap.SP_DialogDiscardButton,
                                 "Delete the selected configuration", self.delete_configuration)):
            button = QtWidgets.QToolButton()
            button.setIcon(style.standardIcon(icon))
            button.setToolTip(tip)
            button.clicked.connect(slot)
            buttons.append(button)
        self.btn_config_load, self.btn_config_save, self.btn_config_delete = buttons
        layout.addWidget(self.combo_config, 1)
        for button in buttons:
            layout.addWidget(button)
        return group

    # -------------------------------------------------------------- layout
    def path(self) -> Path | None:
        text = self.edit_file.text().strip()
        return Path(text) if text else None

    def layout_from_controls(self) -> RawLayout:
        """The layout described by the window."""
        data_type = next((k for k, b in self.type_buttons.items() if b.isChecked()), "int16")
        ascii_mode = next((k for k, b in self.ascii_buttons.items() if b.isChecked()), "matrix")

        def number(edit: QtWidgets.QLineEdit, default: float) -> float:
            try:
                return float(edit.text())
            except ValueError:
                return default

        return RawLayout(
            kind="curve" if self.radio_curve.isChecked() else "image", data_type=data_type,
            ascii_mode=ascii_mode, header_size=self.spin_header.value(), columns=self.spin_columns.value(),
            rows=self.spin_rows.value(), images=self.spin_images.value(), unsigned=self.chk_unsigned.isChecked(),
            big_endian=self.chk_big_endian.isChecked(), invert_x=self.chk_invert_x.isChecked(),
            invert_y=self.chk_invert_y.isChecked(), x_amplitude=number(self.edit_x, 1.0),
            x_unit=self.combo_x_unit.currentText().strip(), y_amplitude=number(self.edit_y, 1.0),
            y_unit=self.combo_y_unit.currentText().strip(), use_z=self.chk_z.isChecked(),
            z_amplitude=number(self.edit_z, 1.0), z_unit=self.combo_z_unit.currentText().strip(),
            z_mode=Z_MODES[max(self.combo_z_mode.currentIndex(), 0)][0], image_gap=self.spin_gap.value(),
            decimal_comma=self.chk_decimal_comma.isChecked(), first_column_x=self.chk_first_x.isChecked(),
            signal_name=self.edit_signal.text().strip() or "Z")

    def set_layout(self, layout: RawLayout) -> None:
        """Show ``layout`` in the window (and preview it)."""
        self._updating = True
        try:
            self.spin_header.setValue(layout.header_size)
            self.spin_columns.setValue(layout.columns)
            self.spin_rows.setValue(layout.rows)
            self.spin_images.setValue(layout.images)
            (self.radio_curve if layout.kind == "curve" else self.radio_image).setChecked(True)
            self.type_buttons.get(layout.data_type, self.type_buttons["int16"]).setChecked(True)
            self.ascii_buttons.get(layout.ascii_mode, self.ascii_buttons["matrix"]).setChecked(True)
            self.chk_unsigned.setChecked(layout.unsigned)
            self.chk_big_endian.setChecked(layout.big_endian)
            self.chk_invert_x.setChecked(layout.invert_x)
            self.chk_invert_y.setChecked(layout.invert_y)
            for edit, value in ((self.edit_x, layout.x_amplitude), (self.edit_y, layout.y_amplitude),
                                (self.edit_z, layout.z_amplitude)):
                edit.setText(f"{value:g}")
            self.combo_x_unit.setCurrentText(layout.x_unit)
            self.combo_y_unit.setCurrentText(layout.y_unit)
            self.combo_z_unit.setCurrentText(layout.z_unit)
            self.chk_z.setChecked(layout.use_z)
            self.combo_z_mode.setCurrentIndex(next((k for k, (key, _) in enumerate(Z_MODES)
                                                    if key == layout.z_mode), 0))
            self.spin_gap.setValue(layout.image_gap)
            self.chk_decimal_comma.setChecked(layout.decimal_comma)
            self.chk_first_x.setChecked(layout.first_column_x)
            self.edit_signal.setText(layout.signal_name)
        finally:
            self._updating = False
        self._changed()

    def _changed(self, *_args) -> None:
        if self._updating:
            return
        self._update_enabled()
        self._preview_timer.start()

    def _update_enabled(self) -> None:
        layout = self.layout_from_controls()
        binary = not layout.is_ascii
        self.spin_header.setSuffix(" bytes" if binary else " lines")
        self.ascii_box.setEnabled(not binary)
        self.chk_unsigned.setEnabled(binary and not layout.data_type.startswith("float"))
        self.chk_big_endian.setEnabled(binary and layout.item_size > 1)
        image = layout.kind == "image"
        for box in (self.chk_invert_x, self.chk_invert_y):
            box.setEnabled(image)
        xyz = layout.is_ascii and layout.ascii_mode == "xyz"
        self.edit_x.setEnabled(not xyz)  # XYZ files give the sizes themselves
        self.edit_y.setEnabled(image and not xyz)
        self.combo_y_unit.setEnabled(image and not xyz)
        self.combo_z_unit.setEnabled(layout.use_z)
        self.edit_z.setEnabled(layout.use_z)
        self.spin_gap.setEnabled(binary)
        self.chk_decimal_comma.setEnabled(not binary)
        self.chk_first_x.setEnabled(not binary and not image and layout.ascii_mode == "matrix")

    # --------------------------------------------------------------- file
    def browse(self) -> None:
        start = str(self.path().parent) if self.path() else self.settings.value("heuristic/folder", "")
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Heuristic open", start, "All files (*)")
        if path:
            self.set_file(Path(path))

    def set_file(self, path: Path) -> None:
        """Choose the file (and suggest its layout if the box is ticked)."""
        self.edit_file.setText(str(path))
        if not path.is_file():
            self._show_message(f"File not found:\n{path}")
            return
        self.settings.setValue("heuristic/folder", str(path.parent))
        if self.chk_auto.isChecked():
            self.suggest_all()
        else:
            self.update_preview()

    # ----------------------------------------------------------- suggestions
    def suggest_all(self) -> None:
        self._suggest(lambda path, layout: heuristic.suggest_all(path, layout,
                                                                 keep_header=self.chk_fixed.isChecked()))

    def _suggest(self, function) -> None:
        path = self.path()
        if path is None or not path.is_file():
            self._show_message("Choose a file first")
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            layout = function(path, self.layout_from_controls())
        except Exception as exc:  # shown in the window instead of only printed to the console
            self.status.setText(f"<span style='color:#b00000'>Could not suggest: {exc}</span>")
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.set_layout(layout)
        self.update_preview()

    # --------------------------------------------------------------- preview
    def _show_message(self, text: str) -> None:
        self.preview_message.setText(text)
        self.preview.setCurrentWidget(self.preview_message)
        self.btn_load.setEnabled(False)

    def update_preview(self) -> None:
        """Read the file with the current layout and show it (errors are shown instead)."""
        self._preview_timer.stop()
        self._preview_dataset = None
        path = self.path()
        if path is None:
            self.status.setText("")
            self._show_message("Choose a file (\"...\")")
            return
        if not path.is_file():
            self._show_message(f"File not found:\n{path}")
            return
        layout = self.layout_from_controls()
        self.status.setText(self._status_text(path, layout))
        try:
            dataset = heuristic.read_raw(path, layout)
        except Exception as exc:  # e.g. the file is too short for this layout
            self._show_message(f"Cannot read the file with these settings:\n{exc}")
            return
        self._preview_dataset = dataset
        self.btn_load.setEnabled(True)
        count = len(dataset.channels)
        self.spin_index.blockSignals(True)
        self.spin_index.setRange(0, count - 1)
        self.spin_index.blockSignals(False)
        self.btn_previous.setEnabled(count > 1)
        self.btn_next.setEnabled(count > 1)
        self._show_preview_item(self.spin_index.value())

    def _show_preview_item(self, index: int) -> None:
        dataset = getattr(self, "_preview_dataset", None)
        if dataset is None or not dataset.channels:
            return
        channel = dataset.channels[min(index, len(dataset.channels) - 1)]
        if isinstance(dataset, ImageData):
            rows, cols = channel.data.shape
            has_size = dataset.x_size > 0 and dataset.y_size > 0
            width, height = (dataset.x_size, dataset.y_size) if has_size else (float(cols), float(rows))
            unit = dataset.xy_unit if has_size else "px"
            self.preview_map.set_image(channel.data, (0.0, 0.0, width, height))
            self.preview_map.set_labels(("X", unit), ("Y", unit), (channel.name, channel.unit))
            self.preview.setCurrentWidget(self.preview_map)
        else:
            self.preview_curve.clear()
            self.preview_curve.plot(dataset.x.values, channel.data, pen=pg.mkPen((0, 110, 200), width=1.5),
                                    connect="finite")
            set_axis_label(self.preview_curve.getAxis("bottom"), dataset.x.name, dataset.x.unit)
            set_axis_label(self.preview_curve.getAxis("left"), channel.name, channel.unit)
            self.preview.setCurrentWidget(self.preview_curve)

    @staticmethod
    def _status_text(path: Path, layout: RawLayout) -> str:
        size = heuristic.file_size(path)
        if layout.is_ascii:
            lines = heuristic.text_lines(path)
            rows = heuristic.ascii_rows(path, layout)
            counts = np.bincount([len(r) for r in rows]) if rows else np.zeros(1, int)
            return (f"File: {size:,} bytes, {len(lines):,} lines; {len(rows):,} lines of numbers after the "
                    f"header ({int(counts.argmax())} numbers per line)")
        data = layout.bytes_needed() - layout.header_size
        end = layout.header_size + data
        text = (f"File: {size:,} bytes.  Data: {layout.images} × {layout.rows} × {layout.columns} values × "
                f"{layout.item_size} bytes = {data:,} bytes, bytes {layout.header_size:,} to {end:,}")
        if end > size:
            return text + f"<br><span style='color:#b00000'>The file is {end - size:,} bytes too short.</span>"
        if end < size:
            text += f"; {size - end:,} bytes after the data"
        return text

    # ------------------------------------------------------- configurations
    def _configurations(self) -> dict[str, dict]:
        try:
            saved = json.loads(self.settings.value("heuristic/configurations", "") or "{}")
        except ValueError:
            return {}
        return saved if isinstance(saved, dict) else {}

    def _refresh_configurations(self, select: str | None = None) -> None:
        names = sorted(self._configurations(), key=str.lower)
        self.combo_config.clear()
        self.combo_config.addItems(names)
        if select in names:
            self.combo_config.setCurrentText(select)
        for button in (self.btn_config_load, self.btn_config_delete):
            button.setEnabled(bool(names))

    def load_configuration(self) -> None:
        values = self._configurations().get(self.combo_config.currentText())
        if values is not None:
            self.set_layout(RawLayout.from_dict(values))
            self.update_preview()

    def save_configuration(self, name: str | None = None) -> None:
        if not name:
            name, ok = QtWidgets.QInputDialog.getText(self, "Save configuration", "Name of the configuration:",
                                                      text=self.combo_config.currentText() or "My format")
            if not ok or not name.strip():
                return
        configurations = self._configurations()
        configurations[name.strip()] = self.layout_from_controls().to_dict()
        self.settings.setValue("heuristic/configurations", json.dumps(configurations))
        self._refresh_configurations(name.strip())

    def delete_configuration(self, confirm: bool = True) -> None:
        name = self.combo_config.currentText()
        if not name:
            return
        if confirm and QtWidgets.QMessageBox.question(self, "Delete configuration", f"Delete “{name}”?") \
                != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        configurations = self._configurations()
        configurations.pop(name, None)
        self.settings.setValue("heuristic/configurations", json.dumps(configurations))
        self._refresh_configurations()

    # ------------------------------------------------------------------ load
    def load(self) -> None:
        path = self.path()
        if path is None:
            return
        layout = self.layout_from_controls()
        try:
            self.dataset = heuristic.read_raw(path, layout)
        except Exception as exc:  # shown to the user instead of only printed to the console
            QtWidgets.QMessageBox.warning(self, "Heuristic open", f"Could not read the file:\n{exc}")
            return
        self.settings.setValue("heuristic/layout", json.dumps(layout.to_dict()))
        self.accept()
