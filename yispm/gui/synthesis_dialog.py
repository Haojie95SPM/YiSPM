# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Miscellaneous ▸ Synthetic image (user's wish): images made from a model — an atomic lattice (with
a domain wall, a periodic modulation, vacancies), plane waves (a table of waves, each changed with the image following
at once), steps, islands and bumps, a moiré lattice of twisted layers (:mod:`.moire_tools`) —, with a tilt and noise if
wanted; the image and its Fourier transform shown as the settings change; *Create window* opens it as an image window
(the window stays open: another image can be made).  No data window is needed.  The computations are in
:mod:`yispm.processing.synthesis`; the lattices are those of Process ▸ Lattice (:mod:`.lattice`): the kinds, their cells
and the materials.
"""

from __future__ import annotations

import dataclasses
import html
import json
import math
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Channel, MovieData
from ..processing import moire, synthesis
from . import colormaps, representation
from .image_tools import ImagePreview
from .lattice import EQUAL_SIDES, FIXED_ANGLE, KINDS, MATERIALS, LatticeSettings
from .moire_tools import MoirePanel, layer_colours
from .tool_help import HELP_TIP, show_tool_help

NM, PM = 1e-9, 1e-12
MODELS = {"lattice": "Atomic lattice", "waves": "Plane waves", "steps": "Steps (terraces)",
          "islands": "Islands and bumps", "moire": "Moiré lattice (twisted layers)"}
SHOWN = {"image": "Image", "colours": "Layers in colour"}
SIGNALS = {"height": "Height (topography, pm)", "signal": "Signal (a.u.)"}
PRESETS = {"": "Presets…", "stripes": "One wave (stripes)", "square": "Square lattice (2 waves)",
           "hexagonal": "Hexagonal lattice (3 waves)", "moire": "Moiré of two hexagonal lattices (6 waves)"}
MOVES = {"along": "Along q (longitudinal)", "across": "Across q (transverse)"}
OWN_MATERIAL = "(your own)"
WAVE_COLUMNS = ("Amplitude", "Period (nm)", "Direction (°)", "Phase (°)")
STATE_KEY = "synthetic/state"
PREVIEW = 300

HELP = """
<h3>Synthetic image</h3>
<p><b>What it does</b><br>
Makes an image from a model — an atomic lattice, plane waves, steps, islands or bumps —, with a tilt and noise if
wanted: an image whose answer is known, to try the program's tools on it (2D FFT and its filters, Lawler–Fujita,
GPA, QPI, Plane, Remove Lines, grains, terraces…) or to compare a measurement with a model.</p>
<p><b>How to use it</b></p>
<ol>
<li>Choose the <i>Model</i>, the scan area (<i>Size</i>, <i>Pixels</i>) and what the values are (<i>Z</i>: a height in pm,
or a signal without unit).</li>
<li>Set the model: the lattice (its kind or a material, the lattice constants, the atoms, a domain wall, a periodic
modulation, vacancies), the waves (a row each: amplitude, period, direction of the wave vector, phase — <i>Add wave</i>,
<i>Remove wave</i>, <i>Presets</i>), the steps, the islands, or the moiré lattice: the layers (top first: material,
twist, strains, shift, height; <i>Materials...</i> for your own), the contrast, the commensurate twists of two layers
(<i>Find</i>; double-click one to apply it) and a twist series (<i>Create movie</i>).</li>
<li>Add imperfections if wanted: a tilt, white noise, line noise (an offset of each scan line); <i>Seed</i>: the same
number gives the same random parts (noise, vacancies, places of the islands).</li>
<li>The image and its Fourier transform follow every change; <i>Create window</i> opens the image (this window stays
open).</li>
</ol>
<p><b>Good for</b><br>
Checking a tool on an image whose lattice, modulation, step height or noise is known; seeing how a modulation, a
domain wall or a vacancy shows in the Fourier transform; <i>Whole periods across the image</i> makes the waves
periodic in the frame (sharp Fourier peaks).</p>
"""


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


def _combo(items: dict, current=None, tip: str = "") -> QtWidgets.QComboBox:
    combo = QtWidgets.QComboBox()
    for key, text in items.items():
        combo.addItem(text, key)
    if current is not None:
        combo.setCurrentIndex(max(0, combo.findData(current)))
    combo.setToolTip(tip)
    return combo


def _grid(rows: list[tuple]) -> QtWidgets.QGridLayout:
    """A form of two columns: each row (label, widget[, label, widget]); a widget may be a layout."""
    grid = QtWidgets.QGridLayout()
    grid.setHorizontalSpacing(6)
    for row, cells in enumerate(rows):
        for k in range(0, len(cells), 2):
            label, widget = cells[k], cells[k + 1]
            column = 3 * (k // 2)
            if label:
                grid.addWidget(QtWidgets.QLabel(label), row, column)
            if isinstance(widget, QtWidgets.QLayout):
                grid.addLayout(widget, row, column + 1)
            else:
                grid.addWidget(widget, row, column + 1)
    grid.setColumnMinimumWidth(2, 10)
    grid.setColumnStretch(1, 1)
    grid.setColumnStretch(4, 1)
    return grid


def _pair(first: QtWidgets.QWidget, second: QtWidgets.QWidget, between: str = "×") -> QtWidgets.QHBoxLayout:
    row = QtWidgets.QHBoxLayout()
    row.setSpacing(4)
    row.addWidget(first, 1)
    if between:
        row.addWidget(QtWidgets.QLabel(between))
    row.addWidget(second, 1)
    return row


class _Picture(ImagePreview):
    """The preview of the image, which can also show a picture in colours (the layers of a moiré)."""

    def set_rgb(self, rgb: np.ndarray) -> None:
        rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
        rows, cols = rgb.shape[:2]
        self._shape = (rows, cols)
        self._image = QtGui.QImage(rgb.tobytes(), cols, rows, 3 * cols, QtGui.QImage.Format.Format_RGB888).copy()
        self.update()


def fourier_picture(z: np.ndarray) -> np.ndarray:
    """The modulus of the Fourier transform of ``z`` (its mean taken away, a Hann window: no streaks from the edges of
    an image that is not periodic), on a log scale, qₓ to the right and q_y up (row 0 on top: the highest q_y), q = 0
    at index n // 2 — as the 2D FFT window draws it."""
    z = np.asarray(z, dtype=float)
    finite = np.isfinite(z)
    values = np.where(finite, z - (z[finite].mean() if finite.any() else 0.0), 0.0)
    window = np.outer(np.hanning(z.shape[0]), np.hanning(z.shape[1]))
    modulus = np.abs(np.fft.fftshift(np.fft.fft2((values * window)[::-1])))[::-1]
    top = float(modulus.max())
    return np.log10(modulus + (top * 1e-6 if top > 0 else 1.0))


class SyntheticImageDialog(QtWidgets.QDialog):
    """The window of Synthetic image (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)  # an image to open: (dataset, its display settings)
    status = QtCore.Signal(str)

    TITLE = "Synthetic image"

    def __init__(self, parent=None, store: QtCore.QSettings | None = None):
        super().__init__(parent)
        self.setWindowTitle(self.TITLE)
        self.store = store
        self.result: tuple | None = None   # (image, unit, channel, name, settings, note) of the settings shown
        self.lut = colormaps.lookup_table(representation.current().palette_name())
        self._loading = False
        self._timer = QtCore.QTimer(self, singleShot=True, interval=200)
        self._timer.timeout.connect(self.update_result)

        # -- the model and the frame
        self.combo_model = _combo(MODELS, "lattice", "What the image shows")
        self.spin_width = _spin(0.01, 1e5, 10.0, 3, " nm", "Width of the frame (X)", 1.0)
        self.spin_height = _spin(0.01, 1e5, 10.0, 3, " nm", "Height of the frame (Y)", 1.0)
        self.spin_cols = _int_spin(2, 4096, 256, "Pixels along X (columns)")
        self.spin_rows = _int_spin(2, 4096, 256, "Pixels along Y (rows)")
        self.combo_signal = _combo(SIGNALS, "height", "What the values are: a height (in pm; the image in metres) "
                                                       "or a signal without unit (a.u.)")
        frame = QtWidgets.QGroupBox("Scan area")
        frame.setLayout(_grid([("Size:", _pair(self.spin_width, self.spin_height)),
                               ("Pixels:", _pair(self.spin_cols, self.spin_rows)),
                               ("Z:", self.combo_signal)]))

        # -- the models' settings
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self._lattice_page())
        self.pages.addWidget(self._waves_page())
        self.pages.addWidget(self._steps_page())
        self.pages.addWidget(self._islands_page())
        self.moire = MoirePanel(store)
        self.pages.addWidget(self.moire)
        self._rendered: moire.Rendered | None = None   # (the moiré's layers and stacking, of the image shown)
        self._extra: list[tuple[str, np.ndarray, str]] = []  # (channels besides the image: the moiré's)
        self.model_box = QtWidgets.QGroupBox()  # (no title: the model chosen above says what it holds)
        model_layout = QtWidgets.QVBoxLayout(self.model_box)
        model_layout.addWidget(self.pages)

        # -- imperfections
        self.spin_tilt_x = _spin(-1e6, 1e6, 0.0, 3, " pm/nm", "Slope of a plane added along X", 1.0)
        self.spin_tilt_y = _spin(-1e6, 1e6, 0.0, 3, " pm/nm", "Slope of a plane added along Y", 1.0)
        self.spin_tilt_x.setPrefix("X ")
        self.spin_tilt_y.setPrefix("Y ")
        self.spin_noise = _spin(0.0, 1e6, 0.0, 3, " pm", "White noise: its standard deviation (0: none)", 1.0)
        self.spin_line_noise = _spin(0.0, 1e6, 0.0, 3, " pm",
                                     "An offset of each scan line (row): its standard deviation (0: none)", 1.0)
        self.spin_seed = _int_spin(0, 999999, 1, "The random parts (noise, vacancies, places and sizes of the "
                                                 "islands): the same seed gives the same image")
        extra = QtWidgets.QGroupBox("Imperfections")
        extra.setLayout(_grid([("Tilt:", _pair(self.spin_tilt_x, self.spin_tilt_y, "")),
                               ("Noise:", self.spin_noise, "Line noise:", self.spin_line_noise),
                               ("Seed:", self.spin_seed)]))

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("Model:"))
        top.addWidget(self.combo_model, 1)
        left = QtWidgets.QVBoxLayout()
        left.addLayout(top)
        left.addWidget(frame)
        left.addWidget(self.model_box)
        left.addWidget(extra)
        left.addStretch(1)

        # -- the pictures
        self.picture = _Picture(PREVIEW)
        self.fourier = ImagePreview(PREVIEW)
        self.combo_show = QtWidgets.QComboBox()
        for key, text in SHOWN.items():
            self.combo_show.addItem(text, key)
        self.combo_show.setToolTip("The image, or the layers of a moiré each in its colour, the top one over the others "
                                   "(a commensurate supercell applied: outlined)")
        self.picture.setToolTip("The image as it will open")
        self.fourier.setToolTip("The modulus of its Fourier transform (Hann window, log scale; q = 0 at the centre, "
                                "qₓ to the right, q_y up)")
        pictures = QtWidgets.QGridLayout()
        for column, (text, widget) in enumerate((("Image", self.picture), ("Fourier transform", self.fourier))):
            label = QtWidgets.QLabel(text)
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            pictures.addWidget(label, 0, column)
            pictures.addWidget(widget, 1, column)
        self.label_note = QtWidgets.QLabel()
        self.label_note.setWordWrap(True)
        self.label_note.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_create = buttons.addButton("Create window", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_create.setToolTip("Open the image in a new window (this window stays open)")
        self.btn_create.setDefault(True)
        self.btn_create.clicked.connect(self.create_window)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help).setToolTip(HELP_TIP)
        buttons.rejected.connect(self.close)
        buttons.helpRequested.connect(lambda: show_tool_help(self, self.TITLE, HELP))
        show = QtWidgets.QHBoxLayout()
        show.addWidget(QtWidgets.QLabel("Show:"))
        show.addWidget(self.combo_show)
        show.addStretch(1)
        right = QtWidgets.QVBoxLayout()
        right.addLayout(show)
        right.addLayout(pictures)
        right.addWidget(self.label_note)
        right.addStretch(1)
        right.addWidget(buttons)

        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)

        self._restore()
        self.combo_model.currentIndexChanged.connect(self._model_changed)
        self.combo_signal.currentIndexChanged.connect(self._signal_changed)
        self.combo_kind.currentIndexChanged.connect(self._kind_changed)
        self.combo_kind.currentIndexChanged.connect(self._own_material)
        self.combo_material.activated.connect(self._material_chosen)
        self.combo_preset.activated.connect(self._preset_chosen)
        self.combo_shape.currentIndexChanged.connect(self._shape_changed)
        for widget in self.findChildren(QtWidgets.QAbstractSpinBox) + self.findChildren(QtWidgets.QComboBox) \
                + self.findChildren(QtWidgets.QCheckBox) + self.findChildren(QtWidgets.QGroupBox):
            if (widget in (self.combo_material, self.combo_preset) or self.table.isAncestorOf(widget)
                    or self.moire.isAncestorOf(widget)):
                continue  # (the waves' cells: connected as they are made; the moiré's panel: its own signal)
            for name in ("valueChanged", "currentIndexChanged", "toggled"):
                signal = getattr(widget, name, None)
                if signal is not None:
                    signal.connect(self.changed)
                    break
        for spin in (self.spin_a, self.spin_b, self.spin_gamma):  # (a value typed: no material any more)
            spin.valueChanged.connect(self._own_material)
        self.moire.changed.connect(self.changed)
        self.moire.frame_requested.connect(self._frame_asked)
        self.moire.movie_requested.connect(self.create_movie)
        self._model_changed()
        self._signal_changed()
        self._kind_changed()
        self._shape_changed()
        self.update_result()

    # ------------------------------------------------------------------------------------------------ the pages
    def _lattice_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        self.combo_kind = _combo(KINDS, "hexagonal", "The kind of lattice (as Process ▸ Lattice's)")
        self.combo_material = QtWidgets.QComboBox()
        self.combo_material.addItem(OWN_MATERIAL, "")
        for name, *_rest in MATERIALS:
            self.combo_material.addItem(name, name)
        self.combo_material.setToolTip("The lattice of a surface (kind and lattice constants)")
        self.spin_a = _spin(0.001, 1e4, 0.2461, 4, " nm", "|a₁|: the lattice constant", 0.01)
        self.spin_b = _spin(0.001, 1e4, 0.2461, 4, " nm", "|a₂| (rectangular, centred rectangular, oblique lattices)",
                            0.01)
        self.spin_gamma = _spin(-179.0, 179.0, 75.0, 2, "°", "The angle from a₁ to a₂ (oblique lattices)", 1.0)
        self.spin_rotation = _spin(-360.0, 360.0, 0.0, 2, "°", "The direction of a₁ (counter-clockwise from X)", 1.0)
        self.spin_fwhm = _spin(0.001, 1e4, 0.1, 4, " nm", "Full width at half maximum of each atom (a Gaussian)", 0.01)
        self.spin_atom = _spin(-1e6, 1e6, 50.0, 3, " pm", "Height of each atom", 5.0)
        self.spin_vacancies = _spin(0.0, 100.0, 0.0, 2, " %", "The share of atoms missing, at random", 0.5)
        basics = _grid([("Lattice:", self.combo_kind), ("Material:", self.combo_material),
                        ("a:", self.spin_a, "b:", self.spin_b),
                        ("γ:", self.spin_gamma, "Orientation:", self.spin_rotation),
                        ("Atom width:", self.spin_fwhm, "Atom height:", self.spin_atom),
                        ("Vacancies:", self.spin_vacancies)])
        self.group_wall = QtWidgets.QGroupBox("Domain wall")
        self.group_wall.setCheckable(True)
        self.group_wall.setChecked(False)
        self.group_wall.setToolTip("A straight wall through the frame: the atoms on its left (looking along its angle) "
                                   "shifted by a fraction of a₁ and a₂ (½, 0: an antiphase boundary)")
        self.spin_wall_angle = _spin(-360.0, 360.0, 90.0, 2, "°", "The direction of the wall (counter-clockwise from X)",
                                     5.0)
        self.spin_wall_offset = _spin(-1e5, 1e5, 0.0, 3, " nm", "The wall's distance from the centre (to its left)", 0.5)
        self.spin_shift_1 = _spin(-1.0, 1.0, 0.5, 3, "", "The shift of the atoms beyond the wall: this fraction of a₁",
                                  0.05)
        self.spin_shift_2 = _spin(-1.0, 1.0, 0.0, 3, "", "… and this fraction of a₂", 0.05)
        self.group_wall.setLayout(_grid([("Angle:", self.spin_wall_angle, "Offset:", self.spin_wall_offset),
                                         ("Shift along a₁:", self.spin_shift_1,
                                          "Shift along a₂:", self.spin_shift_2)]))
        self.group_modulation = QtWidgets.QGroupBox("Periodic modulation")
        self.group_modulation.setCheckable(True)
        self.group_modulation.setChecked(False)
        self.group_modulation.setToolTip("A modulation of wave vector q: the atoms moved by A·cos(2π q·r − φ) (a "
                                         "periodic lattice distortion) and their heights changed by the same wave "
                                         "(the contrast of a charge density wave)")
        self.spin_mod_period = _spin(0.001, 1e5, 1.0, 4, " nm", "The period of the modulation: 1/|q|", 0.1)
        self.spin_mod_angle = _spin(-360.0, 360.0, 0.0, 2, "°", "The direction of q (counter-clockwise from X)", 5.0)
        self.spin_displacement = _spin(-1e5, 1e5, 10.0, 3, " pm", "A: how far the atoms are moved at most", 1.0)
        self.combo_move = _combo(MOVES, "along", "The atoms moved along q or across it")
        self.spin_mod_height = _spin(-100.0, 100.0, 0.0, 1, " %", "The atoms' heights changed by this much at most", 5.0)
        self.spin_mod_phase = _spin(-360.0, 360.0, 0.0, 1, "°", "φ: the phase of the modulation at the centre", 15.0)
        move = QtWidgets.QHBoxLayout()
        move.setSpacing(4)
        move.addWidget(self.spin_displacement, 1)
        move.addWidget(self.combo_move, 1)
        self.group_modulation.setLayout(_grid([("Period:", self.spin_mod_period, "Direction:", self.spin_mod_angle),
                                               ("Displacement:", move),
                                               ("Height change:", self.spin_mod_height,
                                                "Phase:", self.spin_mod_phase)]))
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(basics)
        layout.addWidget(self.group_wall)
        layout.addWidget(self.group_modulation)
        layout.addStretch(1)
        return page

    def _waves_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        self.table = QtWidgets.QTableWidget(0, len(WAVE_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(WAVE_COLUMNS))
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(26)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setMinimumHeight(170)
        self.table.setToolTip("The waves added: A·cos(2π k·r − φ), |k| = 1/period, k along the direction")
        self.btn_add = QtWidgets.QPushButton("Add wave")
        self.btn_add.setToolTip("A wave more (the last one turned by 60°)")
        self.btn_add.clicked.connect(lambda: self.add_wave())
        self.btn_remove = QtWidgets.QPushButton("Remove wave")
        self.btn_remove.setToolTip("Remove the wave chosen (else the last one)")
        self.btn_remove.clicked.connect(self.remove_wave)
        self.combo_preset = _combo(PRESETS, "", "Put these waves in the table (their period: that of the first wave)")
        self.check_periodic = QtWidgets.QCheckBox("Whole periods across the image")
        self.check_periodic.setToolTip("Each wave vector moved to the nearest one with whole numbers of periods across "
                                       "the width and the height: the image periodic, each wave a sharp point of the "
                                       "Fourier transform (the periods and directions used: below the pictures)")
        buttons = QtWidgets.QHBoxLayout()
        buttons.addWidget(self.btn_add)
        buttons.addWidget(self.btn_remove)
        buttons.addStretch(1)
        buttons.addWidget(QtWidgets.QLabel("Preset:"))
        buttons.addWidget(self.combo_preset)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons)
        layout.addWidget(self.check_periodic)
        return page

    def _steps_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        self.spin_step = _spin(-1e6, 1e6, 235.0, 3, " pm", "The height of each step (Au(111): 235 pm, graphite: 335 pm)",
                               10.0)
        self.spin_count = _int_spin(1, 1000, 3, "How many steps (1: a single step edge)")
        self.spin_terrace = _spin(0.0, 1e5, 2.5, 3, " nm", "The width of a terrace (several steps)", 0.5)
        self.spin_step_angle = _spin(-360.0, 360.0, 0.0, 2, "°", "The way up the steps (counter-clockwise from X); the "
                                                                "edges across it", 5.0)
        self.spin_step_edge = _spin(0.0, 1e5, 0.3, 3, " nm", "How wide an edge is: from 10 % to 90 % of the step (0: "
                                                             "sharp)", 0.1)
        self.spin_step_offset = _spin(-1e5, 1e5, 0.0, 3, " nm", "The steps moved from the centre along the way up", 0.5)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(_grid([("Step height:", self.spin_step), ("Number of steps:", self.spin_count),
                                ("Terrace width:", self.spin_terrace), ("Direction:", self.spin_step_angle),
                                ("Edge width:", self.spin_step_edge), ("Offset:", self.spin_step_offset)]))
        layout.addStretch(1)
        return page

    def _islands_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        self.combo_shape = _combo(synthesis.SHAPES, "disc", "Flat-topped discs with a smooth edge, or Gaussian bumps")
        self.spin_number = _int_spin(1, synthesis.MAX_ISLANDS, 20, "How many (1: one at the centre; more: at random "
                                                                   "places)")
        self.spin_size = _spin(0.001, 1e5, 1.5, 3, " nm", "The diameter of a disc, the FWHM of a bump", 0.1)
        self.spin_spread = _spin(0.0, 100.0, 20.0, 1, " %", "The sizes spread at random: their standard deviation", 5.0)
        self.spin_island_height = _spin(-1e6, 1e6, 235.0, 3, " pm", "Their height (negative: pits, holes)", 10.0)
        self.spin_island_edge = _spin(0.0, 1e5, 0.2, 3, " nm", "How wide the edge of a disc is: from 90 % to 10 % of its "
                                                               "height (0: sharp)", 0.05)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(_grid([("Shape:", self.combo_shape), ("Number of islands:", self.spin_number),
                                ("Size:", self.spin_size), ("Size spread:", self.spin_spread),
                                ("Height:", self.spin_island_height), ("Edge width:", self.spin_island_edge)]))
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------------------------------------- the waves
    def _wave_spins(self) -> tuple:
        unit = self._height_suffix()
        return (_spin(-1e6, 1e6, 20.0, 3, unit, "The amplitude A", 5.0),
                _spin(0.001, 1e5, 1.0, 4, "", "The period λ = 1/|k| (nm)", 0.05),
                _spin(-360.0, 360.0, 0.0, 2, "", "The direction of k (degrees counter-clockwise from X)", 5.0),
                _spin(-360.0, 360.0, 0.0, 1, "", "The phase φ at the centre (degrees)", 15.0))

    def add_wave(self, values: tuple[float, float, float, float] | None = None) -> None:
        """A row more: ``values`` = (amplitude in the unit shown, period in nm, direction, phase in degrees), else
        the last wave turned by 60°."""
        if values is None:
            waves = self.wave_rows()
            values = (waves[-1][0], waves[-1][1], waves[-1][2] + 60.0, 0.0) if waves else (20.0, 1.0, 0.0, 0.0)
        row = self.table.rowCount()
        self.table.insertRow(row)
        for column, (spin, value) in enumerate(zip(self._wave_spins(), values)):
            spin.setValue(value)
            spin.setFrame(False)
            spin.valueChanged.connect(self.changed)
            self.table.setCellWidget(row, column, spin)
        self.btn_remove.setEnabled(True)
        self.changed()

    def remove_wave(self) -> None:
        rows = self.table.rowCount()
        if not rows:
            return
        chosen = sorted({index.row() for index in self.table.selectionModel().selectedRows()}) or [rows - 1]
        for row in reversed(chosen):
            self.table.removeRow(row)
        self.btn_remove.setEnabled(self.table.rowCount() > 0)
        self.changed()

    def wave_rows(self) -> list[tuple[float, float, float, float]]:
        """The rows of the table: (amplitude as shown, period in nm, direction, phase)."""
        return [tuple(self.table.cellWidget(row, column).value() for column in range(len(WAVE_COLUMNS)))
                for row in range(self.table.rowCount())]

    def set_waves(self, rows: list) -> None:
        self.table.setRowCount(0)
        for values in rows:
            self.add_wave(tuple(float(v) for v in values))
        self.btn_remove.setEnabled(self.table.rowCount() > 0)

    def _preset_chosen(self, index: int) -> None:
        key = self.combo_preset.itemData(index)
        self.combo_preset.setCurrentIndex(0)
        if not key:
            return
        current = self.wave_rows()
        amplitude, period = (current[0][0], current[0][1]) if current else (20.0, 1.0)
        start = current[0][2] if current else 0.0
        angles = {"stripes": (0.0,), "square": (0.0, 90.0), "hexagonal": (0.0, 60.0, 120.0)}.get(key)
        if angles is not None:
            self.set_waves([(amplitude, period, start + angle, 0.0) for angle in angles])
            return
        # A moiré: two hexagonal lattices 5 % apart in period and 3° apart in direction (an example to change)
        rows = [(amplitude, period, start + angle, 0.0) for angle in (0.0, 60.0, 120.0)]
        rows += [(amplitude, period * 1.05, start + 3.0 + angle, 0.0) for angle in (0.0, 60.0, 120.0)]
        self.set_waves(rows)

    # ------------------------------------------------------------------------------------------------ reactions
    def changed(self, *_args) -> None:
        if not self._loading:
            self._timer.start()

    def _model_changed(self, *_args) -> None:
        model = self.combo_model.currentData()
        self.pages.setCurrentIndex(list(MODELS).index(model))
        self.combo_show.setEnabled(model == "moire")
        if model != "moire":
            self.combo_show.setCurrentIndex(0)
        self.changed()

    def _height_suffix(self) -> str:
        return " pm" if self.combo_signal.currentData() == "height" else ""

    def _signal_changed(self, *_args) -> None:
        """The heights in pm, or a signal without unit (the slopes: per nm)."""
        unit = self._height_suffix()
        for spin in (self.spin_atom, self.spin_step, self.spin_island_height, self.spin_noise,
                     self.spin_line_noise):
            spin.setSuffix(unit)
        for spin in (self.spin_tilt_x, self.spin_tilt_y):
            spin.setSuffix(f"{unit or ' a.u.'}/nm")
        for row in range(self.table.rowCount()):
            self.table.cellWidget(row, 0).setSuffix(unit)
        self.moire.set_height_unit(unit)

    def _kind_changed(self, *_args) -> None:
        kind = self.combo_kind.currentData()
        self.spin_b.setEnabled(kind not in EQUAL_SIDES)
        self.spin_gamma.setEnabled(kind not in FIXED_ANGLE)

    def _material_chosen(self, index: int) -> None:
        name = self.combo_material.itemData(index)
        found = next((m for m in MATERIALS if m[0] == name), None)
        if found is None:
            return
        _name, kind, a, b = found
        self._loading = True
        try:
            self.combo_kind.setCurrentIndex(max(0, self.combo_kind.findData(kind)))
            self.spin_a.setValue(a / NM)
            self.spin_b.setValue((b if b is not None else a) / NM)
        finally:
            self._loading = False
        self.combo_material.setCurrentIndex(index)
        self.changed()

    def _own_material(self, *_args) -> None:
        if not self._loading:
            self.combo_material.setCurrentIndex(0)

    def _shape_changed(self, *_args) -> None:
        self.spin_island_edge.setEnabled(self.combo_shape.currentData() == "disc")

    # ----------------------------------------------------------------------------------------------- the image
    def frame(self) -> synthesis.Frame:
        return synthesis.Frame(self.spin_width.value() * NM, self.spin_height.value() * NM, self.spin_cols.value(),
                               self.spin_rows.value())

    def lattice_settings(self) -> LatticeSettings:
        """The lattice chosen, as Process ▸ Lattice holds one (its vectors and cell)."""
        return LatticeSettings(kind=self.combo_kind.currentData(), a=self.spin_a.value() * NM,
                               b=self.spin_b.value() * NM, gamma=self.spin_gamma.value(),
                               rotation=self.spin_rotation.value()).checked()

    def compute(self) -> tuple:
        """(the image, the values' unit, the channel's name, the window's name, the settings, a note)."""
        frame = self.frame().checked()
        height = self.combo_signal.currentData() == "height"
        scale, unit, channel = (PM, "m", "Topography") if height else (1.0, "a.u.", "Signal")
        model = self.combo_model.currentData()
        self._rendered, self._extra = None, []
        settings: dict = {"Model": MODELS[model],
                          "Frame": f"{self.spin_width.value():g} × {self.spin_height.value():g} nm",
                          "Pixels": f"{frame.columns} × {frame.rows}"}
        amount = (lambda value: f"{value:g} pm") if height else (lambda value: f"{value:g}")
        note = ""
        if model == "lattice":
            lattice = self.lattice_settings()
            v1, v2 = lattice.vectors_xy()
            wall = modulation = None
            if self.group_wall.isChecked():
                wall = synthesis.DomainWall(self.spin_wall_angle.value(), self.spin_wall_offset.value() * NM,
                                            (self.spin_shift_1.value(), self.spin_shift_2.value()))
            if self.group_modulation.isChecked():
                modulation = synthesis.Modulation(self.spin_mod_period.value() * NM, self.spin_mod_angle.value(),
                                                  self.spin_displacement.value() * PM,
                                                  self.combo_move.currentData() == "across",
                                                  self.spin_mod_height.value() / 100.0, self.spin_mod_phase.value())
            spec = synthesis.LatticeModel(tuple(v1), tuple(v2), lattice.basis(), self.spin_fwhm.value() * NM,
                                          self.spin_atom.value() * scale, wall, modulation,
                                          self.spin_vacancies.value() / 100.0, self.spin_seed.value())
            places, heights = synthesis.lattice_sites(spec, frame)
            z = synthesis.gaussian_atoms(frame, places, heights, spec.fwhm)
            material = self.combo_material.currentData()
            settings.update({"Lattice": KINDS[lattice.kind], "Material": material or OWN_MATERIAL,
                             "a": f"{self.spin_a.value():g} nm", "Orientation": f"{lattice.rotation:g}°",
                             "Atom width (FWHM)": f"{self.spin_fwhm.value():g} nm",
                             "Atom height": amount(self.spin_atom.value()),
                             "Vacancies": f"{self.spin_vacancies.value():g} %"})
            if lattice.kind not in EQUAL_SIDES:
                settings["b"] = f"{self.spin_b.value():g} nm"
            if lattice.kind not in FIXED_ANGLE:
                settings["γ"] = f"{lattice.gamma:g}°"
            if wall is not None:
                settings["Domain wall"] = (f"angle {wall.angle:g}°, offset {self.spin_wall_offset.value():g} nm, shift "
                                           f"{wall.shift[0]:g}·a₁ + {wall.shift[1]:g}·a₂")
            if modulation is not None:
                settings["Periodic modulation"] = (
                    f"period {self.spin_mod_period.value():g} nm, direction {modulation.angle:g}°, displacement "
                    f"{self.spin_displacement.value():g} pm {self.combo_move.currentData()} q, height change "
                    f"{self.spin_mod_height.value():g} %, phase {modulation.phase:g}°")
            reciprocal = np.linalg.inv(np.column_stack([v1, v2])).T  # (columns: b₁, b₂ with aᵢ·bⱼ = δᵢⱼ)
            q1, q2 = (float(np.hypot(*reciprocal[:, k])) * NM for k in (0, 1))
            note = (f"{len(places):,} atoms drawn; the first Bragg peaks at |b₁| = {q1:.4g} nm⁻¹, |b₂| = {q2:.4g} nm⁻¹ "
                    f"(× 2π: {2 * math.pi * q1:.4g}, {2 * math.pi * q2:.4g} nm⁻¹).")
            name = f"Synthetic {material or KINDS[lattice.kind].split(' (')[0].lower()} lattice"
        elif model == "waves":
            rows = self.wave_rows()
            if not rows:
                raise ValueError("Add a wave")
            periodic = self.check_periodic.isChecked()
            waves = [synthesis.Wave(a * scale, p * NM, angle, phase) for a, p, angle, phase in rows]
            z = synthesis.plane_waves(frame, waves, periodic)
            settings["Waves"] = "; ".join(f"A = {amount(a)}, λ = {p:g} nm, θ = {angle:g}°, φ = {phase:g}°"
                                          for a, p, angle, phase in rows)
            if periodic:
                used = [synthesis.periodic_wave(w, frame) for w in waves]
                settings["Whole periods across the image"] = "; ".join(
                    "constant" if math.isinf(w.period) else f"λ = {w.period / NM:.5g} nm, θ = {w.angle:.4g}°"
                    for w in used)
                note = "Waves used: " + settings["Whole periods across the image"] + "."
            else:
                note = f"{len(waves)} wave{'s' if len(waves) != 1 else ''}."
            name = "Synthetic plane waves"
        elif model == "steps":
            count = self.spin_count.value()
            z = synthesis.steps(frame, self.spin_step.value() * scale, count, self.spin_terrace.value() * NM,
                                self.spin_step_angle.value(), self.spin_step_edge.value() * NM,
                                self.spin_step_offset.value() * NM)
            settings.update({"Step height": amount(self.spin_step.value()), "Number of steps": str(count),
                             "Terrace width": f"{self.spin_terrace.value():g} nm",
                             "Direction": f"{self.spin_step_angle.value():g}°",
                             "Edge width": f"{self.spin_step_edge.value():g} nm",
                             "Offset": f"{self.spin_step_offset.value():g} nm"})
            top = amount(count * self.spin_step.value())
            note = f"{count} step{'s' if count != 1 else ''}: terraces from 0 to {top}."
            name = "Synthetic steps"
        elif model == "moire":
            z, name, note = self._moire(frame, scale, unit, amount, settings)
        else:
            shape = self.combo_shape.currentData()
            z = synthesis.islands(frame, shape, self.spin_number.value(), self.spin_size.value() * NM,
                                  self.spin_island_height.value() * scale, self.spin_spread.value() / 100.0,
                                  self.spin_island_edge.value() * NM, self.spin_seed.value())
            settings.update({"Shape": synthesis.SHAPES[shape], "Number": str(self.spin_number.value()),
                             "Size (diameter / FWHM)": f"{self.spin_size.value():g} nm", "Size spread": f"{self.spin_spread.value():g} %",
                             "Height": amount(self.spin_island_height.value())})
            if shape == "disc":
                settings["Edge width"] = f"{self.spin_island_edge.value():g} nm"
                level = 0.5 * self.spin_island_height.value() * scale
                covered = float(np.mean(np.abs(z) >= abs(level))) if level else 0.0
                note = f"Covered by the islands (above half their height): {100 * covered:.1f} %."
            name = "Synthetic islands" if shape == "disc" else "Synthetic bumps"
        tilt = (self.spin_tilt_x.value() * scale / NM, self.spin_tilt_y.value() * scale / NM)
        noise, line_noise = self.spin_noise.value() * scale, self.spin_line_noise.value() * scale
        z = synthesis.imperfections(z, frame, tilt, noise, line_noise, self.spin_seed.value())
        if any(tilt) or noise or line_noise:
            settings["Imperfections"] = (f"tilt {self.spin_tilt_x.value():g}, {self.spin_tilt_y.value():g} per nm, "
                                         f"noise {amount(self.spin_noise.value())}, line noise "
                                         f"{amount(self.spin_line_noise.value())}")
        if any(tilt) or noise or line_noise or (model == "lattice" and self.spin_vacancies.value() > 0) \
                or model == "islands":
            settings["Seed"] = str(self.spin_seed.value())
        return z, unit, channel, name, settings, note

    def _moire(self, frame: synthesis.Frame, scale: float, unit: str, amount, settings: dict) -> tuple:
        """The moiré model: (its image, the window's name, the note); its layers and stacking kept as channels."""
        panel = self.moire
        layers = panel.layers(scale)
        contrast = panel.contrast()
        rendered = moire.render(frame, layers, contrast, panel.corrugation() * scale, panel.fwhm())
        self._rendered = rendered
        self._extra = [(f"Layer {k + 1}: {layer.material.name}", image.copy(), unit)
                       for k, (layer, image) in enumerate(zip(layers, rendered.layers))]
        if rendered.stacking is not None:
            self._extra.append(("Stacking (moiré)", rendered.stacking.copy(), "a.u."))
        described = []
        for k, layer in enumerate(layers, start=1):
            text = f"{k}: {layer.material.name}, twist {layer.twist:g}°"
            if layer.strain:
                text += f", strain {100 * layer.strain:g} %"
            if layer.uniaxial:
                text += f", uniaxial strain {100 * layer.uniaxial:g} % along {layer.direction:g}° (ν = {layer.poisson:g})"
            if any(layer.shift):
                text += f", shift {layer.shift[0] / NM:g}, {layer.shift[1] / NM:g} nm"
            described.append(text + f", height {amount(layer.height / scale)}")
        lines = panel.description()
        settings.update({"Layers (top first)": "; ".join(described), "Contrast": moire.CONTRASTS[contrast],
                         "Moiré corrugation": amount(panel.corrugation()),
                         "Atom width (FWHM)": f"{panel.fwhm() / NM:g} nm", "Moiré": " | ".join(lines)})
        note = "\n".join(lines + [f"{sum(rendered.atoms):,} atoms drawn."])
        if contrast != "moire" and panel.fwhm() < 2.0 * min(frame.pixel):
            note += ("\nThe atoms are narrower than 2 pixels: the image aliases (more pixels, a smaller frame, or the "
                     "contrast Moiré only).")
        names = " / ".join(dict.fromkeys(layer.material.name for layer in layers))
        if len(layers) == 2:
            name = f"Synthetic moiré ({names}, {layers[1].twist - layers[0].twist:.2f}°)"
        else:
            name = f"Synthetic moiré ({len(layers)} layers: {names})"
        return rendered.image, name, note

    def update_result(self) -> tuple | None:
        """The image of the settings shown, with its Fourier transform (an error: said instead)."""
        self._timer.stop()
        big = self.spin_cols.value() * self.spin_rows.value() > 1024 * 1024
        if big:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            try:
                self.result = self.compute()
            except (ValueError, np.linalg.LinAlgError, MemoryError) as exc:
                self.result = None
                self.picture.set_data(np.full((2, 2), np.nan), self.lut)
                self.fourier.set_data(np.full((2, 2), np.nan), self.lut)
                self.label_note.setText(f"<span style='color:#b00020'>{html.escape(str(exc))}</span>")
                self.btn_create.setEnabled(False)
                return None
            z, note = self.result[0], self.result[-1]
            frame = self.frame()
            py, px = frame.pixel
            self.picture.set_pixel_aspect(px / py)
            self.fourier.set_pixel_aspect(frame.height / frame.width)
            if self.combo_show.currentData() == "colours" and self._rendered is not None:
                self.picture.set_rgb(layer_colours(self._rendered.layers, self.moire.outline(frame)))
            else:
                self.picture.set_data(z, self.lut)
            spectrum = fourier_picture(z)
            self.fourier.set_data(spectrum, self.lut, levels=(float(np.median(spectrum)), float(spectrum.max())))
        finally:
            if big:
                QtWidgets.QApplication.restoreOverrideCursor()
        self.label_note.setText(html.escape(note))
        self.btn_create.setEnabled(True)
        self._save()
        return self.result

    def dataset(self):
        """The image of the settings shown as a dataset of its own (None if they make no image)."""
        if self._timer.isActive() or self.result is None:
            self.update_result()
        if self.result is None:
            return None
        z, unit, channel, name, settings, _note = self.result
        return synthesis.synthetic_dataset(name, self.frame(), z.copy(), channel, unit, settings,
                                           [(n, v.copy(), u) for n, v, u in self._extra])

    def _frame_asked(self, size: float) -> None:
        """A frame size asked for (a commensurate supercell applied: three of it)."""
        self.spin_width.setValue(size / NM)
        self.spin_height.setValue(size / NM)

    def create_movie(self, layer: int, start: float, end: float, frames: int, delay: float) -> MovieData | None:
        """Twist series ▸ Create movie: the image at each twist of a layer from ``start`` to ``end`` (degrees) as the
        frames of a movie window."""
        self.update_result()
        if self.result is None:
            return None
        _z, unit, channel, name, settings, _note = self.result
        frame = self.frame()
        height = self.combo_signal.currentData() == "height"
        scale = PM if height else 1.0
        layers = self.moire.layers(scale)
        if not 0 <= layer < len(layers):
            self.label_note.setText(f"<span style='color:#b00020'>There is no layer {layer + 1}.</span>")
            return None
        tilt = (self.spin_tilt_x.value() * scale / NM, self.spin_tilt_y.value() * scale / NM)
        noise, line_noise = self.spin_noise.value() * scale, self.spin_line_noise.value() * scale
        progress = QtWidgets.QProgressDialog("Making the frames…", "Stop", 0, frames, self)
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(400)
        channels = []
        try:
            for k, twist in enumerate(np.linspace(start, end, frames)):
                progress.setValue(k)
                QtWidgets.QApplication.processEvents()
                if progress.wasCanceled():
                    break
                stack = [dataclasses.replace(item, twist=float(twist)) if i == layer else item
                         for i, item in enumerate(layers)]
                z = moire.render(frame, stack, self.moire.contrast(), self.moire.corrugation() * scale,
                                 self.moire.fwhm()).image
                z = synthesis.imperfections(z, frame, tilt, noise, line_noise, self.spin_seed.value())
                channels.append(Channel(name=channel, unit=unit, data=z,
                                        meta={"Frame": f"layer {layer + 1} twist {twist:.4g}°",
                                              "Processing": "synthetic image"}))
        finally:
            progress.close()
        if len(channels) < 2:
            return None
        settings = dict(settings, **{"Twist series": f"layer {layer + 1} from {start:g}° to {end:g}°, "
                                                     f"{len(channels)} frames"})
        title = f"Synthetic moiré movie (layer {layer + 1}, {start:g}° … {end:g}°)"
        movie = MovieData(name=title, source_path=Path(title), source_format="Synthetic image", channels=channels,
                          metadata={"Synthetic image": settings}, info={}, x_size=frame.width, y_size=frame.height,
                          xy_unit="m", frame_delay=float(delay))
        self.open_dataset.emit(movie, {})
        self.status.emit(f"Synthetic image: opened the movie “{title}” ({len(channels)} frames)")
        return movie

    def create_window(self) -> None:
        """Create window: the image in a new window (this window stays open)."""
        dataset = self.dataset()
        if dataset is None:
            return
        self.open_dataset.emit(dataset, {})
        self.status.emit(f"Synthetic image: opened “{dataset.name}”")

    # ---------------------------------------------------------------------------------------------- remembered
    def state(self) -> dict:
        """The settings, as kept for the next time."""
        spins = {name: widget.value() for name, widget in vars(self).items()
                 if name.startswith("spin_") and isinstance(widget, QtWidgets.QAbstractSpinBox)}
        combos = {name: widget.currentData() for name, widget in vars(self).items()
                  if name.startswith("combo_") and isinstance(widget, QtWidgets.QComboBox)
                  and widget is not self.combo_preset}
        return {"spins": spins, "combos": combos, "wall": self.group_wall.isChecked(),
                "modulation": self.group_modulation.isChecked(), "periodic": self.check_periodic.isChecked(),
                "waves": self.wave_rows(), "moire": self.moire.state(), "show": self.combo_show.currentData()}

    def set_state(self, state: dict) -> None:
        self._loading = True
        try:
            for name, value in dict(state.get("spins", {})).items():
                widget = getattr(self, name, None)
                if isinstance(widget, QtWidgets.QAbstractSpinBox):
                    try:
                        widget.setValue(type(widget.value())(value))
                    except (TypeError, ValueError):
                        pass
            for name, value in dict(state.get("combos", {})).items():
                widget = getattr(self, name, None)
                if isinstance(widget, QtWidgets.QComboBox) and widget.findData(value) >= 0:
                    widget.setCurrentIndex(widget.findData(value))
            self.group_wall.setChecked(bool(state.get("wall", False)))
            self.group_modulation.setChecked(bool(state.get("modulation", False)))
            self.check_periodic.setChecked(bool(state.get("periodic", False)))
            waves = state.get("waves")
            rows = []
            if isinstance(waves, list):
                for values in waves:
                    try:
                        rows.append(tuple(float(v) for v in values)[:4])
                    except (TypeError, ValueError):
                        continue
            self.set_waves([r for r in rows if len(r) == 4] or [(20.0, 1.0, angle, 0.0) for angle in (0, 60, 120)])
            self.moire.set_state(state.get("moire") or {})
            self.combo_show.setCurrentIndex(max(0, self.combo_show.findData(state.get("show", "image"))))
        finally:
            self._loading = False

    def _restore(self) -> None:
        text = self.store.value(STATE_KEY, "", type=str) if self.store is not None else ""
        try:
            state = json.loads(text) if text else {}
        except ValueError:
            state = {}
        self.set_state(state if isinstance(state, dict) else {})

    def _save(self) -> None:
        if self.store is not None:
            self.store.setValue(STATE_KEY, json.dumps(self.state()))
