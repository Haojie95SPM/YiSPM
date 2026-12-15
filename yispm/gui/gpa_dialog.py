# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Geometric phase analysis: the modulations of an image — its atomic lattice, a charge density
wave (CDW), the gap modulation of a pair density wave (PDW), a moiré pattern — as amplitude, phase and local wave
vector maps (:mod:`yispm.processing.gpa`), in a window of its own beside the window it was opened from (which is not
changed; the window keeps a copy of the maps).

:class:`GPADialog` — of an image window (topography, dI/dV map, current, a gap map...) or of a stack of maps against
the energy (a grid spectroscopy, the dI/dV maps of QPI data analysis: then for the map at the energy chosen, and
against the energy):

* **Wave vectors**: the Bragg peaks of the lattice and the strongest modulations, found in the Fourier transform (two
  or three Bragg peaks: the lattice; a CDW, a PDW: inside the first Bragg ring); a click on the transform adds a peak
  (or moves the one chosen) — the strongest point near the click, set to the modulation's mean wave vector;
  *Commensurate...* adds a reference Q = (m/n)·G exactly (the phase gradient then measures the incommensurability).
  The table gives each its |q|, period, direction and how much it stands out.
* **σ**: the width of the Gaussian of the lock-in — the spatial resolution of the maps (smaller follows finer
  changes, noisier) and, in the transform, the band kept around each peak (the dashed circles: half of it kept
  there); *Adaptive references* follow the local wave vector (amplitudes no longer underestimated where it moves).
* **The maps** (the large picture, the wave and the quantity chosen above it): amplitude, phase (cyclic palette),
  phase relative to the lattice, the modulation alone, the local wave vector |q|, period, direction, Δq, the
  commensurability |q|/|G| and incommensurability; for the lattice: u, strain, rotation; a moiré: twist angle and
  heterostrain; two modulations compared: their phase difference.  Topological defects (+: red, −: blue circles) and
  arrows (Δq, u) on the maps; the dashed frame: within 2σ of the edges the values are less reliable (left out of the
  statistics).  Below: the histogram of the map (inside the frame), the defects (Burgers vectors of the lattice's),
  and for a stack the curves against the energy.
* **Compare**: the phase of a modulation A against that of B at n·Q — in this map or in another window of the same
  size (e.g. a gap map and a dI/dV map of one grid: a PDW at Q against its CDW at Q or 2Q).
* **Summary**: the numbers that matter, in words (*Copy*).
* *Create window* in the corner of each picture, shown while the mouse is over it (user's wish: no button always
  shown): the map analysed (as shown), the transform, every map of the wave (or the lattice...) chosen — the one shown
  first —, the histogram, and for a stack the curves against the energy; for a stack also *Create window: amplitude
  and phase against the energy* (a grid window).

:class:`GapMapDialog` — of a grid spectroscopy: Δ(r) from its coherence peaks (:func:`yispm.processing.gpa.gap_map`),
the range chosen on its spectra, as an image window (then its Geometric phase analysis: a PDW); *Create window* on the
map (the maps, the one shown first) and on the spectrum (a curve window) too, with the mouse over them.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable
from fractions import Fraction

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ..core.units import format_quantity
from . import graph_colours
from ..processing import drift, gpa, robust_levels
from ..processing import lawler_fujita as lf
from ..processing.qpi import topography_channel
from .colormaps import colormap_state
from .colour_bar import set_axis_label
from .data_windows import (GridWindow, ImagePlot, add_create_window_button, add_grid_button,
                           add_map_create_window_button, open_graph_curves, open_plot_map, relative_z_offset,
                           style_plot)
from .fft_window import length_text

PEAK_COLOURS = ((0, 220, 255), (255, 80, 200), (255, 210, 0), (60, 230, 60), (255, 130, 40), (170, 130, 255),
                (0, 190, 160), (210, 170, 110))
OFF_REFERENCE = 0.7          # a wave off its reference by more than this / σ (median): adaptive references advised
POSITIVE, NEGATIVE = (235, 30, 30), (30, 100, 255)    # defects of charge +1, −1
FRAME_PEN = pg.mkPen((255, 255, 255), width=1.5, style=QtCore.Qt.PenStyle.DashLine)
ARROW_PEN = pg.mkPen((255, 255, 255), width=1.5)
CYCLIC_PALETTE, DIVERGING_PALETTE = "twilight", "Blue-White-Red"
SETTINGS_WIDTH = 440
ARROWS = 16                  # arrows across the larger side of a map
HISTOGRAM_BINS = 100
MAX_DENOMINATOR = 12         # Commensurate...: the fraction suggested, n at most this
GOOD, BAD, WEAK = "#1d7a1d", "#c0262d", "#a05a00"
CLICK_MODES = {"modulation": "adds a modulation peak", "lattice": "adds a Bragg peak",
               "move": "moves the peak chosen in the table"}
ITEM_NAMES = {"lattice": "Lattice: u, strain, rotation", "moire": "Moiré: twist angle, heterostrain",
              "compare": "A against B (compared)"}
ENERGY_CURVES = {"amplitude": ("Mean amplitude", "signal"), "relative": ("Amplitude ÷ mean signal (depth)", ""),
                 "phase": ("Phase against the reference map", "rad"), "coherence": ("Coherence of that phase", "")}
RELATIONS = {1: "B at Q: e.g. a CDW ρ_Q against the PDW's gap modulation Δ_Q",
             2: "B at 2Q: e.g. the CDW ρ_2Q a PDW Δ_Q makes (ρ_2Q ∝ Δ_Q·Δ*_−Q)",
             3: "B at 3Q", 4: "B at 4Q"}


def colour_icon(colour: tuple[int, int, int]) -> QtGui.QIcon:
    pixmap = QtGui.QPixmap(12, 12)
    pixmap.fill(QtGui.QColor(*colour))
    return QtGui.QIcon(pixmap)


def nearest_fraction(value: float, largest: int = MAX_DENOMINATOR) -> tuple[int, int]:
    """The fraction m/n (n ≤ ``largest``) nearest to ``value`` (e.g. 0.2854 → 2/7)."""
    fraction = Fraction(value).limit_denominator(largest)
    return fraction.numerator, fraction.denominator


def circle_points(x: float, y: float, radius: float, count: int = 64) -> tuple[np.ndarray, np.ndarray]:
    t = np.linspace(0.0, 2 * math.pi, count)
    return x + radius * np.cos(t), y + radius * np.sin(t)


class _Panel(QtWidgets.QWidget):
    """A picture of the window: its title (and controls beside it), the map — *Create window* (``create()``) in its
    corner beside its "A" button, shown only while the mouse is over it (user's wish) — and a line below it."""

    def __init__(self, title: str, create: Callable[[], object], tooltip: str, robust: bool = True):
        super().__init__()
        self.title = QtWidgets.QLabel(f"<b>{title}</b>")
        self.plot = ImagePlot()
        self.plot.robust = robust
        self.plot.setMinimumSize(240, 220)
        add_map_create_window_button(self.plot, create, tooltip)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        self.header = QtWidgets.QHBoxLayout()
        self.header.addWidget(self.title)
        self.header.addStretch(1)
        layout.addLayout(self.header)
        layout.addWidget(self.plot, 1)
        self.footer = QtWidgets.QHBoxLayout()
        layout.addLayout(self.footer)


class CommensurateDialog(QtWidgets.QDialog):
    """Commensurate...: a reference wave vector Q = (m/n)·G_j, its fraction suggested from a modulation found."""

    def __init__(self, bragg: list[str], suggestion: tuple[int, int, int] | None = None, ratio: str = "",
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Commensurate reference")
        self.spin_m = QtWidgets.QSpinBox()
        self.spin_m.setRange(-48, 48)
        self.spin_n = QtWidgets.QSpinBox()
        self.spin_n.setRange(1, 48)
        self.combo_bragg = QtWidgets.QComboBox()
        self.combo_bragg.addItems(bragg)
        m, n, j = suggestion or (1, 3, 0)
        self.spin_m.setValue(m)
        self.spin_n.setValue(n)
        self.combo_bragg.setCurrentIndex(min(max(j, 0), len(bragg) - 1))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Q ="))
        row.addWidget(self.spin_m)
        row.addWidget(QtWidgets.QLabel("/"))
        row.addWidget(self.spin_n)
        row.addWidget(QtWidgets.QLabel("·"))
        row.addWidget(self.combo_bragg)
        row.addStretch(1)
        text = QtWidgets.QLabel(
            "The reference wave vector exactly commensurate with the lattice, e.g. 2/7·G₁ for 4Ha-NbSe₂'s CDW, 1/3·G "
            "for a 3×3 one.  Where the modulation is commensurate its phase is then flat; where it is not, its phase "
            "gradient is the incommensurability (the maps |q|/|G| − m/n and Δq)."
            + (f"<br><br>{ratio}" if ratio else ""))
        text.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(row)
        layout.addWidget(text)
        layout.addWidget(buttons)
        self.resize(420, 200)

    def fraction(self) -> tuple[int, int, int]:
        return self.spin_m.value(), self.spin_n.value(), self.combo_bragg.currentIndex()


class GPADialog(QtWidgets.QDialog):
    """The geometric phase analysis of an image window or of a stack of maps (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)  # a window to open: (dataset, its display settings)
    status = QtCore.Signal(str)

    def __init__(self, window, others: Callable[[], list] | None = None, parent=None):
        """``window``: an image window, or a grid / QPI window (a stack of maps); ``others()``: the other image windows
        of the workspace (Compare)."""
        super().__init__(parent)
        self.window = window  # (read once here: the window may be closed while this one stays)
        self._others = others or (lambda: [])
        ds = window.dataset
        self.dataset = ds
        self.stack = isinstance(window, GridWindow)
        self.palette, self.reverse = window.colormap_name, bool(window.reversed_colours)
        if self.stack:
            rows, cols, count = ds.shape
            if rows < 8 or cols < 8:
                raise ValueError("The geometric phase analysis needs maps of at least 8 × 8 points (not a line)")
            self.energies = np.asarray(window.v, dtype=float)
            self.cube = np.stack([np.asarray(window.processed_map(k), dtype=float) for k in range(count)], axis=2)
            self.signal = (window.label(), window.unit())
            self.processed: list[np.ndarray] = []
            self.relative: list[bool] = []
        else:
            rows, cols = ds.shape
            if rows < 8 or cols < 8:
                raise ValueError("The geometric phase analysis needs an image of at least 8 × 8 pixels")
            self.energies = None
            self.cube = None
            self.processed = [np.array(window.processed_data(k), dtype=float) for k in range(len(ds.channels))]
            self.relative = [bool(window.relative_z(k)) for k in range(len(ds.channels))]
        self.shape = (rows, cols)
        self.setWindowTitle(f"Geometric phase analysis — {ds.name}")
        physical = ds.x_size > 0 and ds.y_size > 0 and not getattr(ds, "axes", None) and ds.xy_unit == "m"
        self.unit = "nm" if physical else "px"
        self.factor = 1e-9 if physical else 1.0  # metres per unit (nm), for the windows made
        self.step = (ds.y_size / rows / 1e-9, ds.x_size / cols / 1e-9) if physical else (1.0, 1.0)
        self.peaks: list[gpa.Peak] = []
        self.result: gpa.GPAResult | None = None
        self.comparison: gpa.Comparison | None = None
        self.wave_b: np.ndarray | None = None
        self.defects_b: list[gpa.Defect] = []
        self.unit_b = ""
        self.compare_index = 0  # A of the comparison: its wave in the result
        self.b_name = ""
        self._moire: dict | None = None
        self.curves: dict | None = None      # against the energy: {"stacks": [...], "settings": ..., "signal": ...}
        self._transform: tuple | None = None  # (key, picture) of the map's Fourier transform
        self._stack_modulus: np.ndarray | None = None  # (a stack: every map's transform together, when asked)
        self._wanted: str | None = None  # the item to show once analysed (a peak chosen in the table)
        self._busy = False

        self._build_settings()
        self._build_pictures()
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.settings_scroll)
        layout.addWidget(self.pictures, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self.update_analysis)
        self._connect()
        self.refresh_others()
        self.find_peaks()
        self.resize(1560, 940)

    # ================================================================ set-up
    def _build_settings(self) -> None:
        ds = self.dataset
        self.label_title = QtWidgets.QLabel(f"<b>{ds.name}</b>")
        self.label_title.setWordWrap(True)
        self.combo_reference = QtWidgets.QComboBox()
        self.check_processed = QtWidgets.QCheckBox("As shown (with the window's processing)")
        self.slider_energy = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.label_energy = QtWidgets.QLabel()
        self.combo_source = QtWidgets.QComboBox()
        self.combo_source.addItem("All the maps (their transforms together)", "all")
        self.combo_source.addItem("The map shown", "map")
        self.combo_source.setToolTip("Where the peaks are found and clicked, and the transform shown: every map's "
                                     "transform together (a modulation present at some energies stands out; one whose "
                                     "contrast reverses with the energy does not cancel), or the map at the energy "
                                     "chosen")
        if self.stack:
            self.combo_reference.addItem(f"{self.signal[0]} (as shown in its window)")
            self.combo_reference.setEnabled(False)
            self.slider_energy.setRange(0, len(self.energies) - 1)
            self.slider_energy.setValue(int(self.window.slider.value()))
            self.slider_energy.setToolTip("The map analysed (and whose transform shows the peaks)")
            self.label_energy.setText(format_quantity(float(self.energies[self.slider_energy.value()]),
                                                      ds.sweep.unit, 4))
        else:
            self.combo_reference.addItems(ds.channel_labels())
            index = self.window.combo_channel.currentIndex()
            self.combo_reference.setCurrentIndex(index)
            self.combo_reference.setToolTip("The channel analysed (a topography for its lattice and CDW, a dI/dV map, "
                                            "a gap map for a PDW...)")
            self.check_processed.setChecked(True)
            self.check_processed.setToolTip("The map with the processing of its window (plane, flatten...); off: as "
                                            "measured")

        # ---- the wave vectors
        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Name", "Kind", f"|q| (1/{self.unit})", "Period", "Angle", "Contrast"])
        self.table.horizontalHeaderItem(5).setToolTip("How many times the peak stands above its surroundings in the "
                                                      "transform (below 3: weak — is it a peak?); exact: a "
                                                      "commensurate reference")
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setToolTip("The wave vectors analysed: the Bragg peaks of the lattice (two or three) and the "
                              "modulations — the one chosen here is shown on the large picture.  Double-click a name "
                              "to rename it.")
        self.combo_kind = QtWidgets.QComboBox()
        for key, text in gpa.KINDS.items():
            self.combo_kind.addItem({"lattice": "a Bragg peak of the lattice",
                                     "modulation": "a modulation (CDW, PDW, ...)"}.get(key, text), key)
        self.combo_kind.setToolTip("What the peak chosen in the table is: two or three Bragg peaks make the lattice "
                                   "(displacement, strain, phases relative to the atoms, commensurability)")
        self.btn_find = QtWidgets.QPushButton("Find")
        self.btn_find.setToolTip("The Bragg peaks of the lattice and the strongest modulations of the transform, again")
        self.btn_commensurate = QtWidgets.QPushButton("Commensurate...")
        self.btn_commensurate.setToolTip("Add a reference exactly commensurate with the lattice, Q = (m/n)·G (the "
                                         "fraction suggested from the modulation chosen)")
        self.btn_remove = QtWidgets.QPushButton("Remove")
        self.btn_remove.setToolTip("Remove the wave vector chosen in the table")
        self.combo_click = QtWidgets.QComboBox()
        for key, text in CLICK_MODES.items():
            self.combo_click.addItem(text, key)
        self.combo_click.setToolTip("What a click on the Fourier transform does: the strongest point near it, set to "
                                    "the mean wave vector of its modulation")
        self.label_peaks = QtWidgets.QLabel()  # (the lattice check, a weak peak...)
        self.label_peaks.setWordWrap(True)

        # ---- the lock-in
        self.spin_sigma = QtWidgets.QDoubleSpinBox()
        self.spin_sigma.setRange(0.001, 1e5)
        self.spin_sigma.setDecimals(3)
        self.spin_sigma.setSuffix(f" {self.unit}")
        self.spin_sigma.setToolTip("Width of the Gaussian of the lock-in: the spatial resolution of the maps (features "
                                   "smaller than about σ are averaged out) — shorter follows finer changes but is "
                                   "noisier and takes in more of the transform around each peak (the dashed circles)")
        self.label_sigma = QtWidgets.QLabel()
        self.label_sigma.setWordWrap(True)
        self.btn_sigma = QtWidgets.QPushButton("2 periods")
        self.btn_sigma.setToolTip("σ = 2 periods of the longest wave analysed")
        self.check_adaptive = QtWidgets.QCheckBox("Adaptive references (follow the local wave vector)")
        self.check_adaptive.setToolTip(
            "The lock-in made with references on a grid around each Q, keeping at each point the one closest to the "
            "local wave vector (T. A. de Jong et al., Nat. Commun. 13, 70 (2022)): amplitudes and phases stay right "
            "where the wave vector moves away from Q by about 1/σ or more (domains, strong strain, moiré) — slower")
        self.spin_span = QtWidgets.QDoubleSpinBox()
        self.spin_span.setRange(0.5, 6.0)
        self.spin_span.setSingleStep(0.5)
        self.spin_span.setValue(gpa.ADAPTIVE_SPAN)
        self.spin_span.setPrefix("± ")
        self.spin_span.setSuffix(" / σ")
        self.spin_span.setToolTip("How far the references go from Q, along qx and qy (steps of 1/σ)")

        # ---- the lattice
        self.label_lattice = QtWidgets.QLabel()
        self.label_lattice.setWordWrap(True)
        self.check_moire = QtWidgets.QCheckBox("A moiré pattern (twisted bilayer): twist angle, heterostrain")
        self.check_moire.setToolTip("The three Bragg peaks are those of a moiré pattern of two twisted layers: the "
                                    "local twist angle and uniaxial heterostrain from its local wave vectors")
        self.spin_constant = QtWidgets.QDoubleSpinBox()
        self.spin_constant.setRange(0.001, 1e4)
        self.spin_constant.setDecimals(4)
        self.spin_constant.setValue(0.246 if self.unit == "nm" else 1.0)
        self.spin_constant.setSuffix(f" {self.unit}")
        self.spin_constant.setToolTip("The lattice constant of the layers (graphene: 0.246 nm)")
        self.spin_poisson = QtWidgets.QDoubleSpinBox()
        self.spin_poisson.setRange(0.0, 0.5)
        self.spin_poisson.setDecimals(3)
        self.spin_poisson.setValue(0.16)
        self.spin_poisson.setToolTip("Poisson's ratio of the layers (graphene: 0.16)")

        # ---- compare
        self.combo_b = QtWidgets.QComboBox()
        self.combo_b.setToolTip("B: the map whose modulation is compared with A's — this map, or another window of the "
                                "same size (e.g. a gap map and a dI/dV map of the same grid)")
        self.combo_b_channel = QtWidgets.QComboBox()
        self.combo_a = QtWidgets.QComboBox()
        self.combo_a.setToolTip("A: the wave of this analysis compared")
        self.spin_n = QtWidgets.QSpinBox()
        self.spin_n.setRange(1, 4)
        self.spin_n.setPrefix("B at ")
        self.spin_n.setSuffix("·Q")
        self.spin_n.setToolTip("B's lock-in at n·Q_A: the phase difference φ_B − n·φ_A then does not depend on the "
                               "origin — n = 1: ρ_Q against Δ_Q; n = 2: ρ_2Q against Δ_Q")
        self.label_relation = QtWidgets.QLabel()
        self.label_relation.setWordWrap(True)
        self.label_compare = QtWidgets.QLabel()
        self.label_compare.setWordWrap(True)
        self.label_compare.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_refresh = QtWidgets.QToolButton()
        self.btn_refresh.setText("↻")
        self.btn_refresh.setToolTip("The image windows of the workspace again")

        # ---- the summary
        self.label_summary = QtWidgets.QLabel()
        self.label_summary.setWordWrap(True)
        self.label_summary.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_copy = QtWidgets.QPushButton("Copy")
        self.btn_copy.setToolTip("The summary as text on the clipboard")

        settings = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(settings)
        form.setContentsMargins(4, 4, 4, 4)
        form.addRow(self.label_title)
        form.addRow("Map:", self.combo_reference)
        if self.stack:
            row = QtWidgets.QHBoxLayout()
            row.addWidget(self.slider_energy, 1)
            row.addWidget(self.label_energy)
            form.addRow(f"{ds.sweep.name}:", row)
            form.addRow("Peaks of:", self.combo_source)
        else:
            form.addRow(self.check_processed)
        form.addRow(self._section("Wave vectors"))
        buttons = QtWidgets.QHBoxLayout()
        for button in (self.btn_find, self.btn_commensurate, self.btn_remove):
            buttons.addWidget(button)
        form.addRow(buttons)
        form.addRow(self.table)
        form.addRow("The peak chosen is:", self.combo_kind)
        form.addRow("A click on the FFT:", self.combo_click)
        form.addRow(self.label_peaks)
        form.addRow(self._section("Lock-in"))
        sigma_row = QtWidgets.QHBoxLayout()
        sigma_row.addWidget(self.spin_sigma)
        sigma_row.addWidget(self.btn_sigma)
        form.addRow("σ:", sigma_row)
        form.addRow(self.label_sigma)
        adaptive_row = QtWidgets.QHBoxLayout()
        adaptive_row.addWidget(self.check_adaptive, 1)
        adaptive_row.addWidget(self.spin_span)
        form.addRow(adaptive_row)
        form.addRow(self._section("Lattice"))
        form.addRow(self.label_lattice)
        form.addRow(self.check_moire)
        moire_row = QtWidgets.QHBoxLayout()
        moire_row.addWidget(QtWidgets.QLabel("a ="))
        moire_row.addWidget(self.spin_constant)
        moire_row.addWidget(QtWidgets.QLabel("ν ="))
        moire_row.addWidget(self.spin_poisson)
        moire_row.addStretch(1)
        form.addRow(moire_row)
        compare_title = QtWidgets.QHBoxLayout()
        compare_title.addWidget(self._section("Compare two modulations"))
        compare_title.addStretch(1)
        compare_title.addWidget(self.btn_refresh)
        form.addRow(compare_title)
        form.addRow("A:", self.combo_a)
        form.addRow("B:", self.combo_b)
        form.addRow("B's map:", self.combo_b_channel)
        form.addRow(self.spin_n)
        form.addRow(self.label_relation)
        form.addRow(self.label_compare)
        summary_title = QtWidgets.QHBoxLayout()
        summary_title.addWidget(self._section("Summary"))
        summary_title.addStretch(1)
        summary_title.addWidget(self.btn_copy)
        form.addRow(summary_title)
        form.addRow(self.label_summary)
        if self.stack:
            self._build_energy_settings(form)
        scroll = self.settings_scroll = QtWidgets.QScrollArea()
        scroll.setWidget(settings)
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(SETTINGS_WIDTH)

    def _build_energy_settings(self, form: QtWidgets.QFormLayout) -> None:
        """Against the energy (a stack): the reference of the phases, Compute, the stacks and curves made."""
        self.combo_energy_reference = QtWidgets.QComboBox()
        self.combo_energy_reference.addItem("The map chosen above", "map")
        self.combo_energy_reference.addItem("The map at the opposite energy (−E)", "opposite")
        self.combo_energy_reference.setToolTip("The phase of each map against that of this map (how the modulation "
                                               "shifts with the energy), or against the map at −E (a CDW's contrast "
                                               "reversal across the Fermi level: π)")
        self.btn_energy = QtWidgets.QPushButton("Compute against the energy")
        self.btn_energy.setToolTip("The lock-in of every map: the curves below (tab Against the energy)")
        self.btn_stack = QtWidgets.QPushButton("Create window: amplitude and phase against the energy")
        self.btn_stack.setToolTip("The amplitude and phase maps of the wave chosen (the large picture) at every "
                                  "energy, in a grid window (its spectrum: the amplitude against the energy at a point)")
        form.addRow(self._section("Against the energy"))
        form.addRow("Phase against:", self.combo_energy_reference)
        form.addRow(self.btn_energy)
        form.addRow(self.btn_stack)

    @staticmethod
    def _section(title: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(f"<b>{title}</b>")
        label.setContentsMargins(0, 8, 0, 0)
        return label

    def _build_pictures(self) -> None:
        # each picture's Create window: in its corner, with the mouse over it (user's wish: no button always shown)
        self.panel_image = _Panel("Map", self.create_map,
                                  "The map analysed as shown in an image window of its own: its colours, contrast and "
                                  "zoom", robust=False)  # (the colour scale of the window: lowest … highest value)
        self.panel_fft = _Panel("Fourier transform (click: a peak)", self.create_transform,
                                "The Fourier transform of the map in a new window (qx, qy)")
        self.panel_result = _Panel("", self.create_maps,
                                   "Every map of what is chosen above (a wave, the lattice...) in a new window, one "
                                   "channel each — the one shown first")
        self.panel_result.title.setText("")
        self.combo_item = QtWidgets.QComboBox()
        self.combo_item.setToolTip("The wave vector (or the lattice, the moiré, the comparison) whose maps are shown")
        self.combo_quantity = QtWidgets.QComboBox()
        self.combo_quantity.setToolTip("The quantity shown")
        self.check_defects = QtWidgets.QCheckBox("Defects")
        self.check_defects.setChecked(True)
        self.check_defects.setToolTip("The topological defects of the phase: red circles where it turns by +2π "
                                      "counter-clockwise, blue by −2π (squares: B's)")
        self.check_arrows = QtWidgets.QCheckBox("Arrows")
        self.check_arrows.setChecked(True)
        self.check_arrows.setToolTip("Arrows of Δq (the local wave vector against Q) or of u (the atoms' displacement)")
        self.combo_item.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.panel_result.header.insertWidget(0, self.combo_item)
        self.panel_result.header.insertWidget(1, self.combo_quantity, 6)
        self.panel_result.header.addWidget(self.check_defects)
        self.panel_result.header.addWidget(self.check_arrows)
        self.label_hover = QtWidgets.QLabel()
        self.panel_result.footer.insertWidget(0, self.label_hover, 1)
        for panel in (self.panel_image, self.panel_fft, self.panel_result):
            panel.plot.set_colormap(self.palette, self.reverse)
        # marks on the pictures (never in their framing)
        self.frames = []
        self.defect_marks = []
        for panel in (self.panel_image, self.panel_result):
            frame = pg.PlotCurveItem(pen=FRAME_PEN)
            frame.setZValue(9)
            frame.setToolTip("Within 2σ of the edges (outside this frame) the lock-in lacks data on one side: the "
                             "values there are less reliable and left out of the statistics")
            panel.plot.plot.vb.addItem(frame, ignoreBounds=True)
            self.frames.append(frame)
            marks = (pg.ScatterPlotItem(size=13, symbol="o", pen=pg.mkPen(POSITIVE, width=2), brush=None),
                     pg.ScatterPlotItem(size=13, symbol="o", pen=pg.mkPen(NEGATIVE, width=2), brush=None),
                     pg.ScatterPlotItem(size=12, symbol="s", pen=pg.mkPen(POSITIVE, width=1.5), brush=None),
                     pg.ScatterPlotItem(size=12, symbol="s", pen=pg.mkPen(NEGATIVE, width=1.5), brush=None))
            for mark in marks:
                mark.setZValue(11)
                panel.plot.plot.vb.addItem(mark, ignoreBounds=True)
            self.defect_marks.append(marks)
        self.arrows = pg.PlotCurveItem(pen=ARROW_PEN, connect="pairs")
        self.arrows.setZValue(10)
        self.panel_result.plot.plot.vb.addItem(self.arrows, ignoreBounds=True)
        self.peak_items: list = []  # (the marks of the peaks on the transform)

        self.tabs = QtWidgets.QTabWidget()
        self.histogram = pg.PlotWidget(background="w")
        style_plot(self.histogram)
        add_grid_button(self.histogram)
        add_create_window_button(self.histogram, self.create_histogram)
        self.label_statistics = QtWidgets.QLabel()
        self.label_statistics.setWordWrap(True)
        self.label_statistics.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        histogram_page = QtWidgets.QWidget()
        page = QtWidgets.QVBoxLayout(histogram_page)
        page.setContentsMargins(2, 2, 2, 2)
        page.addWidget(self.histogram, 1)
        page.addWidget(self.label_statistics)
        self.tabs.addTab(histogram_page, "Histogram (inside the frame)")
        self.defect_table = QtWidgets.QTableWidget(0, 4)
        self.defect_table.verticalHeader().setVisible(False)
        self.defect_table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.defect_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.label_defects = QtWidgets.QLabel()
        self.label_defects.setWordWrap(True)
        defects_page = QtWidgets.QWidget()
        page = QtWidgets.QVBoxLayout(defects_page)
        page.setContentsMargins(2, 2, 2, 2)
        page.addWidget(self.label_defects)
        page.addWidget(self.defect_table, 1)
        self.tabs.addTab(defects_page, "Defects")
        if self.stack:
            self.energy_plot = pg.PlotWidget(background="w")
            style_plot(self.energy_plot)
            add_grid_button(self.energy_plot)
            add_create_window_button(self.energy_plot, self.create_energy_curves)
            self.energy_plot.addLegend(offset=(-10, 10))
            self.combo_energy_curve = QtWidgets.QComboBox()
            for key, (name, _kind) in ENERGY_CURVES.items():
                self.combo_energy_curve.addItem(name, key)
            self.energy_line = pg.InfiniteLine(angle=90, pen=pg.mkPen((220, 40, 40), width=1.5))
            self.energy_plot.addItem(self.energy_line, ignoreBounds=True)
            energy_page = QtWidgets.QWidget()
            page = QtWidgets.QVBoxLayout(energy_page)
            page.setContentsMargins(2, 2, 2, 2)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(QtWidgets.QLabel("Show:"))
            row.addWidget(self.combo_energy_curve, 1)
            page.addLayout(row)
            page.addWidget(self.energy_plot, 1)
            self.tabs.addTab(energy_page, "Against the energy")

        grid = QtWidgets.QGridLayout()
        grid.setSpacing(4)
        grid.addWidget(self.panel_image, 0, 0)
        grid.addWidget(self.panel_fft, 0, 1)
        grid.addWidget(self.panel_result, 0, 2, 2, 1)
        grid.addWidget(self.tabs, 1, 0, 1, 2)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 3)
        grid.setRowStretch(0, 3)
        grid.setRowStretch(1, 2)
        self.pictures = QtWidgets.QWidget()
        self.pictures.setLayout(grid)

    def _connect(self) -> None:
        later = lambda *_args: self._timer.start()  # noqa: E731
        self.combo_reference.currentIndexChanged.connect(self._map_changed)
        self.check_processed.toggled.connect(self._map_changed)
        self.slider_energy.valueChanged.connect(self._map_changed)
        self.combo_source.currentIndexChanged.connect(self._source_changed)
        self.btn_find.clicked.connect(self.find_peaks)
        self.btn_commensurate.clicked.connect(self.add_commensurate)
        self.btn_remove.clicked.connect(self.remove_peak)
        self.table.itemChanged.connect(self._renamed)
        self.table.itemSelectionChanged.connect(self._peak_chosen)
        self.combo_kind.currentIndexChanged.connect(self._kind_changed)
        self.spin_sigma.valueChanged.connect(later)
        self.spin_sigma.valueChanged.connect(lambda *_args: self._show_sigma())
        self.btn_sigma.clicked.connect(self.default_sigma)
        self.check_adaptive.toggled.connect(later)
        self.check_adaptive.toggled.connect(lambda on: self.spin_span.setEnabled(on))
        self.spin_span.setEnabled(False)
        self.spin_span.valueChanged.connect(lambda *_args: self._timer.start() if self.check_adaptive.isChecked()
                                            else None)
        for widget in (self.check_moire, self.spin_constant, self.spin_poisson):
            signal = widget.toggled if isinstance(widget, QtWidgets.QCheckBox) else widget.valueChanged
            signal.connect(self._moire_changed)
        self.combo_a.currentIndexChanged.connect(self._compare_changed)
        self.combo_b.currentIndexChanged.connect(self._b_changed)
        self.combo_b_channel.currentIndexChanged.connect(self._compare_changed)
        self.spin_n.valueChanged.connect(self._compare_changed)
        self.btn_refresh.clicked.connect(self.refresh_others)
        self.btn_copy.clicked.connect(self.copy_summary)
        self.combo_item.currentIndexChanged.connect(self._item_changed)
        self.combo_quantity.currentIndexChanged.connect(self.show_result)
        self.check_defects.toggled.connect(lambda *_args: self.show_result())
        self.check_arrows.toggled.connect(lambda *_args: self.show_result())
        self.panel_fft.plot.clicked.connect(self._transform_clicked)
        self.panel_result.plot.hovered.connect(self._hovered)
        if self.stack:
            self.btn_energy.clicked.connect(self.compute_energy)
            self.btn_stack.clicked.connect(self.create_stack)
            self.combo_energy_curve.currentIndexChanged.connect(lambda *_args: self.show_energy_curves())
            self.combo_energy_reference.currentIndexChanged.connect(lambda *_args: self.show_energy_curves())

    # ================================================================ the map analysed
    def reference(self) -> np.ndarray:
        """The map analysed: the channel chosen (as shown, or as measured), or the stack's map at the energy chosen."""
        if self.stack:
            return self.cube[:, :, self.slider_energy.value()]
        index = self.combo_reference.currentIndex()
        if self.check_processed.isChecked():
            return self.processed[index]
        return np.asarray(self.dataset.channels[index].data, dtype=float)

    def signal_unit(self) -> str:
        if self.stack:
            return self.signal[1]
        return self.dataset.channels[self.combo_reference.currentIndex()].unit

    def signal_name(self) -> str:
        if self.stack:
            return f"{self.signal[0]} at {self.energy_text()}"
        return self.dataset.channels[self.combo_reference.currentIndex()].label

    def energy_text(self, index: int | None = None) -> str:
        if not self.stack:
            return ""
        sweep = self.dataset.sweep
        value = float(self.energies[self.slider_energy.value() if index is None else index])
        return f"{sweep.name} = {format_quantity(value, sweep.unit, 4)}"

    def as_window_shows(self, values: np.ndarray) -> np.ndarray:
        """The map as its window shows it: relative to its lowest value (or centre, highest) with relative Z."""
        if self.stack:
            return values
        return values - relative_z_offset(values) if self.relative[self.combo_reference.currentIndex()] else values

    def all_maps(self) -> bool:
        """The peaks found in (and the transform shown of) every map of the stack together."""
        return self.stack and self.combo_source.currentData() == "all"

    def find_modulus(self) -> np.ndarray | None:
        """The transform the peaks are found and clicked in: every map's together (cached), or None (the map's)."""
        if not self.all_maps():
            return None
        if self._stack_modulus is None:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                self._stack_modulus = gpa.stack_modulus(self.cube)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        return self._stack_modulus

    def _source_changed(self, *_args) -> None:
        self._transform = None
        self._show_transform()

    def coverage(self) -> float:
        """The share of the map with data."""
        values = self.reference()
        return float(np.isfinite(values).mean()) if values.size else 0.0

    def _map_changed(self, *_args) -> None:
        """Another map (channel, processing, energy): its transform and the analysis again — the peaks kept."""
        self._transform = None
        if self.stack:
            self.label_energy.setText(format_quantity(float(self.energies[self.slider_energy.value()]),
                                                      self.dataset.sweep.unit, 4))
            if self.curves is not None:
                self.energy_line.setValue(float(self.energies[self.slider_energy.value()]))
        self._show_map()
        self._timer.start()

    def _image_rect(self) -> tuple[float, float, float, float]:
        rows, cols = self.shape
        return 0.0, 0.0, cols * self.step[1] * self.factor, rows * self.step[0] * self.factor

    def _length_unit(self) -> str:
        return "m" if self.unit == "nm" else "px"

    def _show_map(self) -> None:
        unit = self._length_unit()
        values = self.reference()
        self.panel_image.plot.set_image(self.as_window_shows(values), self._image_rect())
        self.panel_image.plot.set_labels(("X", unit), ("Y", unit), (self.signal_name(), self.signal_unit()))
        self.panel_image.title.setText(f"<b>Map</b> — {self.signal_name()}")
        self._show_transform()

    # ================================================================ the transform and the peaks
    def _transform_rect(self) -> tuple[float, float, float, float]:
        qx, qy = lf.transform_axes(self.shape, self.step)
        dqx = qx[1] - qx[0] if len(qx) > 1 else 1.0
        dqy = qy[1] - qy[0] if len(qy) > 1 else 1.0
        return qx[0] - dqx / 2, qy[0] - dqy / 2, dqx * len(qx), dqy * len(qy)

    def _show_transform(self) -> None:
        if self.all_maps():
            key = "all"
        else:
            key = (self.combo_reference.currentIndex(), self.check_processed.isChecked(), self.slider_energy.value())
        if self._transform is None or self._transform[0] != key:
            picture = gpa.transform_picture(self.find_modulus()) if key == "all" else \
                lf.transform_picture(self.reference())
            self._transform = (key, picture)
        q_unit = f"1/{self.unit}"
        self.panel_fft.plot.set_image(self._transform[1], self._transform_rect())
        self.panel_fft.plot.set_labels(("qx", q_unit), ("qy", q_unit), ("log₁₀|F|", ""))
        self.panel_fft.title.setText("<b>Fourier transform</b> " + ("of all the maps " if key == "all" else "")
                                     + "(click: a peak)")
        self._show_peak_marks()

    def _zoom_transform(self) -> None:
        """The transform shown around its peaks: ±1.3 × the largest |Q| (its "A" button: the whole of it)."""
        lengths = [float(np.hypot(*q)) for q in self._vectors()]
        if not lengths or not max(lengths) > 0:
            return
        reach = 1.3 * max(lengths)
        _x0, _y0, w, h = self._transform_rect()
        if reach < min(abs(w), abs(h)) / 2:
            self.panel_fft.plot.apply_view_state({"range": [(-reach, reach), (-reach, reach)]})

    def peak_colour(self, index: int) -> tuple[int, int, int]:
        return PEAK_COLOURS[index % len(PEAK_COLOURS)]

    def _vectors(self) -> list[np.ndarray]:
        """The reference wave vectors of the peaks, physical (rad per unit, y upwards)."""
        settings = gpa.GPASettings(peaks=self.peaks, sigma=1.0)
        return [np.array(gpa.physical_vector(q[0], q[1], self.step)) for q in gpa.peak_vectors(settings, self.shape)]

    def _show_peak_marks(self) -> None:
        """Each peak (and −Q) circled in its colour with its name, a commensurate one crossed, and the band the
        lock-in keeps around it (dashed: half kept there)."""
        vb = self.panel_fft.plot.plot.vb
        for item in self.peak_items:
            vb.removeItem(item)
        self.peak_items = []
        sigma = self.spin_sigma.value()
        radius = gpa.HALF_WEIGHT / sigma if sigma > 0 else 0.0
        chosen = self.chosen_peak()
        for k, (peak, q) in enumerate(zip(self.peaks, self._vectors())):
            colour = self.peak_colour(k)
            width = 3 if k == chosen else 2
            symbol = "+" if peak.fraction is not None else "o"
            mark = pg.ScatterPlotItem([float(q[0]), -float(q[0])], [float(q[1]), -float(q[1])], size=16, symbol=symbol,
                                      pen=pg.mkPen(colour, width=width), brush=None)
            text = pg.TextItem(peak.name, color=colour, anchor=(0, 1))
            text.setPos(float(q[0]), float(q[1]))
            items = [mark, text]
            if radius > 0:
                for sign in (1, -1):
                    band = pg.PlotCurveItem(*circle_points(sign * float(q[0]), sign * float(q[1]), radius),
                                            pen=pg.mkPen(colour, width=1, style=QtCore.Qt.PenStyle.DashLine))
                    items.append(band)
            for item in items:
                item.setZValue(10)
                vb.addItem(item, ignoreBounds=True)
            self.peak_items += items

    def find_peaks(self, *_args) -> None:
        """The Bragg peaks of the lattice and the strongest modulations (:func:`.gpa.default_peaks`), σ: 2 periods of
        the longest."""
        modulus = self.find_modulus()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.peaks = gpa.default_peaks(self.reference(), self.step, modulus=modulus)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._fill_table()
        if self.peaks:  # (the first modulation chosen: its maps shown first)
            self.table.selectRow(next((k for k, p in enumerate(self.peaks) if p.kind == "modulation"), 0))
        self.default_sigma()
        self._show_map()
        self._zoom_transform()
        if not self.peaks:
            self.label_peaks.setText(f"<span style='color:{BAD}'>No peak found: click the peaks on the Fourier "
                                     "transform</span>")
        self._timer.start()

    def default_sigma(self, *_args) -> None:
        if self.peaks:
            sigma = gpa.default_sigma(self.peaks, self.shape)
            self.spin_sigma.blockSignals(True)
            self.spin_sigma.setValue(sigma * self.step[1])
            self.spin_sigma.blockSignals(False)
            self._show_sigma()
            self._timer.start()

    def sigma_pixels(self) -> float:
        return self.spin_sigma.value() / self.step[1]

    def _show_sigma(self) -> None:
        """σ in periods of the waves, and the resolution it gives."""
        lengths = [float(np.hypot(*q)) for q in self._vectors()]
        lengths = [k for k in lengths if k > 0]
        sigma = self.spin_sigma.value()
        if lengths:
            longest = 2 * math.pi / min(lengths)
            self.label_sigma.setText(f"= {sigma / longest:.2g} periods of the longest wave "
                                     f"({length_text(longest, self.unit)}); features finer than about "
                                     f"{length_text(2 * sigma, self.unit)} are averaged out")
        self._show_peak_marks()

    def _fill_table(self) -> None:
        """The peaks in the table (the one chosen kept), with |q|, period, direction and contrast."""
        chosen = self.chosen_peak()
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.peaks))
        for k, (peak, q) in enumerate(zip(self.peaks, self._vectors())):
            name = QtWidgets.QTableWidgetItem(colour_icon(self.peak_colour(k)), peak.name)
            name.setToolTip(f"{peak.name}: {gpa.KINDS[peak.kind]}" + (f", commensurate reference {peak.fraction_text()}"
                                                                     if peak.fraction else ""))
            self.table.setItem(k, 0, name)
            length = float(np.hypot(*q))
            angle = math.degrees(math.atan2(float(q[1]), float(q[0])))
            kind = "Bragg" if peak.kind == "lattice" else (peak.fraction_text() or "Modulation")
            values = (kind, f"{length:.4g}", length_text(2 * math.pi / length, self.unit) if length > 0 else "—",
                      f"{angle:.1f}°",
                      "exact" if peak.fraction else (f"{peak.contrast:.0f}×" if math.isfinite(peak.contrast) else "—"))
            for column, text in enumerate(values, start=1):
                item = QtWidgets.QTableWidgetItem(text)
                item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
                if column == 5 and math.isfinite(peak.contrast) and peak.contrast < gpa.WEAK_CONTRAST:
                    item.setForeground(QtGui.QColor(WEAK))
                self.table.setItem(k, column, item)
        self.table.blockSignals(False)
        self.table.resizeRowsToContents()  # (as tall as its rows — 2 to 8 of them — and a scroll bar)
        header = self.table.horizontalHeader().sizeHint().height()
        default = self.table.verticalHeader().defaultSectionSize()
        rows = sum(self.table.rowHeight(k) if k < len(self.peaks) else default
                   for k in range(min(max(len(self.peaks), 2), 8)))
        scroll = self.table.horizontalScrollBar().sizeHint().height()
        self.table.setFixedHeight(header + rows + 2 * self.table.frameWidth() + scroll + 2)
        if self.peaks:
            self.table.selectRow(min(max(chosen, 0), len(self.peaks) - 1))
        self._check_peaks()
        self._fill_compare_a()
        self._show_kind()

    def _show_kind(self) -> None:
        """The kind of the peak chosen, in its list."""
        row = self.chosen_peak()
        self.combo_kind.blockSignals(True)
        self.combo_kind.setEnabled(0 <= row < len(self.peaks) and self.peaks[row].fraction is None)
        if 0 <= row < len(self.peaks):
            self.combo_kind.setCurrentIndex(self.combo_kind.findData(self.peaks[row].kind))
        self.combo_kind.blockSignals(False)

    def chosen_peak(self) -> int:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return rows[0].row() if rows else -1

    def _check_peaks(self) -> None:
        """The lattice of the Bragg peaks (one lattice, two or three of them) and the weak peaks, in words."""
        lattice = [p for p in self.peaks if p.kind == "lattice"]
        notes = []
        if len(lattice) > 3:
            notes.append(f"<span style='color:{BAD}'>⚠ {len(lattice)} Bragg peaks: the lattice takes two or three "
                         "(the first three are used)</span>")
        weak = [p.name for p in self.peaks if math.isfinite(p.contrast) and p.contrast < gpa.WEAK_CONTRAST]
        if weak:
            notes.append(f"<span style='color:{WEAK}'>{', '.join(weak)}: weak (below {gpa.WEAK_CONTRAST:g}× the "
                         "transform around) — its maps may be noise</span>")
        self.label_peaks.setText("<br>".join(notes))
        if len(lattice) < 2:
            self.label_lattice.setText("No lattice: two or three Bragg peaks give the displacement of the atoms, the "
                                       "strain, the phases relative to the lattice and the commensurability.")
        else:
            places = [p.place for p in lattice[:3]]
            kind = drift.lattice_kind(places, self.shape, self.step)
            vectors = [lf.physical_vector(p, self.shape, self.step) for p in places]
            lengths = [float(np.hypot(*v)) for v in vectors]
            spread = (max(lengths) - min(lengths)) / float(np.mean(lengths))
            constant = lf.lattice_constant(places, self.shape, self.step, kind or "square")
            if kind is None:
                self.label_lattice.setText(f"<span style='color:{BAD}'>⚠ The Bragg peaks are not of one lattice "
                                           f"(lengths within {spread:.1%}): choose them again</span>")
            else:
                self.label_lattice.setText(f"<span style='color:{GOOD}'>✓ A {kind} lattice, a = "
                                           f"{length_text(constant, self.unit)} ({len(places)} Bragg peaks, lengths "
                                           f"within {spread:.1%})</span>")
        moire = len(lattice) == 3
        self.check_moire.setEnabled(moire)
        for widget in (self.spin_constant, self.spin_poisson):
            widget.setEnabled(moire and self.check_moire.isChecked())

    def _renamed(self, item: QtWidgets.QTableWidgetItem) -> None:
        if item.column() != 0 or not 0 <= item.row() < len(self.peaks):
            return
        name = item.text().strip() or self.peaks[item.row()].name
        self.peaks[item.row()].name = name
        self._fill_compare_a()
        self._show_peak_marks()
        if self.result is not None:
            self._fill_items()
            self.show_summary()

    def _kind_changed(self, *_args) -> None:
        """The peak chosen made a Bragg peak or a modulation (commensurate references: modulations)."""
        row, kind = self.chosen_peak(), self.combo_kind.currentData()
        if 0 <= row < len(self.peaks) and self.peaks[row].kind != kind:
            self.peaks[row].kind = kind
            self._sync_fractions()
            self._fill_table()
            self._timer.start()

    def _peak_chosen(self) -> None:
        """A peak chosen in the table: its maps on the large picture (a peak not analysed yet: once it is)."""
        row = self.chosen_peak()
        self._show_kind()
        self._show_peak_marks()
        if row < 0:
            return
        self._wanted = f"wave:{row}"
        if self.result is not None and row < len(self.result.waves):
            index = self.combo_item.findData(self._wanted)
            if index >= 0:
                self._wanted = None
                self.combo_item.setCurrentIndex(index)

    def _next_name(self, kind: str) -> str:
        letter = "G" if kind == "lattice" else "Q"
        names = {p.name for p in self.peaks}
        k = 1
        while f"{letter}{gpa.subscript(k)}" in names:
            k += 1
        return f"{letter}{gpa.subscript(k)}"

    def _transform_clicked(self, row: int, col: int) -> None:
        """A click on the transform: the peak there (the strongest point near the click, set to the mean wave vector of
        its modulation) added as a modulation or a Bragg peak, or the peak chosen moved there.  A click on a peak
        already listed chooses it."""
        found = gpa.snap_peak(self.reference(), row, col, modulus=self.find_modulus())
        if found is None:
            self.status.emit("Geometric phase analysis: no peak there (q = 0, or off the transform)")
            return
        place, contrast = found
        rows, cols = self.shape
        for k, peak in enumerate(self.peaks):  # (a peak listed: chosen, ±Q alike)
            for sign in (1, -1):
                if math.hypot(sign * peak.kx - place[0], sign * peak.ky - place[1]) < 1.0 and peak.fraction is None:
                    self.table.selectRow(k)
                    return
        mode = self.combo_click.currentData()
        chosen = self.chosen_peak()
        if mode == "move" and 0 <= chosen < len(self.peaks):
            peak = self.peaks[chosen]
            peak.kx, peak.ky, peak.contrast, peak.fraction = place[0], place[1], contrast, None
        else:
            kind = "lattice" if mode == "lattice" else "modulation"
            self.peaks.append(gpa.Peak(name=self._next_name(kind), kx=place[0], ky=place[1], kind=kind,
                                       contrast=contrast))
            chosen = len(self.peaks) - 1
        self._sync_fractions()
        self._fill_table()
        self.table.selectRow(chosen)
        if contrast < gpa.WEAK_CONTRAST:
            self.status.emit(f"Geometric phase analysis: a weak peak ({contrast:.1f}× the transform around it)")
        self._timer.start()

    def remove_peak(self) -> None:
        row = self.chosen_peak()
        if not 0 <= row < len(self.peaks):
            return
        lattice_before = [k for k, p in enumerate(self.peaks) if p.kind == "lattice"]
        removed = self.peaks.pop(row)
        if removed.kind == "lattice":  # (commensurate references: their Bragg peak by its place among the lattice's)
            j = lattice_before.index(row)
            for peak in self.peaks:
                if peak.fraction is not None:
                    m, n, i = peak.fraction
                    if i == j:
                        peak.fraction = None
                    elif i > j:
                        peak.fraction = (m, n, i - 1)
        self._sync_fractions()
        self._fill_table()
        self._timer.start()

    def _sync_fractions(self) -> None:
        """Commensurate references follow their Bragg peak (their place: (m/n)·G); without it they stay where they
        are, as a peak of their own."""
        lattice = [p for p in self.peaks if p.kind == "lattice"]
        for peak in self.peaks:
            if peak.fraction is None:
                continue
            m, n, j = peak.fraction
            if peak.kind == "lattice" or not 0 <= j < len(lattice) or n == 0:
                peak.fraction = None
                continue
            peak.kx, peak.ky = lattice[j].kx * m / n, lattice[j].ky * m / n

    def add_commensurate(self) -> None:
        """Commensurate...: a reference (m/n)·G_j, suggested from the modulation chosen (its |Q|/|G| nearest
        fraction, G its Bragg peak nearest in direction)."""
        lattice = [p for p in self.peaks if p.kind == "lattice"]
        if not lattice:
            QtWidgets.QMessageBox.information(self, "Commensurate reference", "Choose the Bragg peaks of the lattice "
                                                                              "first (Kind: Bragg peak)")
            return
        suggestion, ratio, base = None, "", None
        row = self.chosen_peak()
        if 0 <= row < len(self.peaks) and self.peaks[row].kind == "modulation":
            base = self.peaks[row]
            q = np.array(base.place)
            j = max(range(len(lattice)), key=lambda i: abs(float(np.dot(q, lattice[i].place)))
                    / (float(np.hypot(*lattice[i].place)) or 1.0))
            g = np.array(lattice[j].place)
            value = float(np.dot(q, g) / np.dot(g, g))  # (its projection on G_j, in units of G_j)
            m, n = nearest_fraction(value)
            suggestion = (m, n, j)
            ratio = (f"{base.name}: Q = {value:.4f}·{lattice[j].name} along it — nearest fraction {m}/{n} "
                     f"({m / n:.4f}), off by {value - m / n:+.4f}")
        dialog = CommensurateDialog([p.name for p in lattice], suggestion, ratio, self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            m, n, j = dialog.fraction()
        finally:
            dialog.deleteLater()
        self.add_commensurate_peak(m, n, j, base.name if base is not None else "Q")

    def add_commensurate_peak(self, m: int, n: int, j: int, stem: str = "Q") -> gpa.Peak | None:
        """A reference Q = (m/n)·G_j added (G_j the j-th Bragg peak), named after ``stem`` and the fraction, and
        chosen."""
        lattice = [p for p in self.peaks if p.kind == "lattice"]
        if m == 0 or n == 0 or not 0 <= j < len(lattice):
            return None
        g = lattice[j]
        peak = gpa.Peak(name=f"{stem} ({m}/{n}·{g.name})" if n != 1 else f"{stem} ({m}·{g.name})",
                        kx=g.kx * m / n, ky=g.ky * m / n, fraction=(m, n, j))
        self.peaks.append(peak)
        self._fill_table()
        self.table.selectRow(len(self.peaks) - 1)
        self._timer.start()
        return peak

    # ================================================================ the analysis
    def settings(self) -> gpa.GPASettings:
        lattice = [p for p in self.peaks if p.kind == "lattice"]
        peaks = list(self.peaks)
        if len(lattice) > 3:  # (the first three Bragg peaks are the lattice)
            extra = {id(p) for p in lattice[3:]}
            peaks = [dataclasses.replace(p, kind="modulation") if id(p) in extra else p for p in peaks]
        return gpa.GPASettings(peaks=peaks, sigma=self.sigma_pixels(), adaptive=self.check_adaptive.isChecked(),
                               span=self.spin_span.value(), moire=self.check_moire.isChecked(),
                               constant=self.spin_constant.value(), poisson=self.spin_poisson.value())

    def _progress(self, text: str, total: int) -> tuple[QtWidgets.QProgressDialog, Callable[[int, int], bool]]:
        dialog = QtWidgets.QProgressDialog(text, "Cancel", 0, max(total, 1), self)
        dialog.setWindowTitle("Geometric phase analysis")
        dialog.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(500)

        def step(done: int, count: int) -> bool:
            dialog.setMaximum(max(count, 1))
            dialog.setValue(done)
            QtWidgets.QApplication.processEvents()
            return not dialog.wasCanceled()

        return dialog, step

    def update_analysis(self) -> None:
        """The analysis again (the settings changed), and everything shown."""
        if self._busy:
            self._timer.start()
            return
        self._show_sigma()
        if not self.peaks:
            self.result = None
            self._clear_outputs("No wave vector: click a peak on the Fourier transform")
            return
        settings = self.settings()
        self._busy = True
        progress, step = self._progress("Lock-in of each wave vector...", len(settings.peaks))
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            result = gpa.analyse(self.reference(), settings, self.step, step)
        except gpa.Cancelled:
            self.status.emit("Geometric phase analysis stopped: the maps are those of the settings before")
            return
        except ValueError as exc:
            self.result = None
            self._clear_outputs(str(exc))
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
            progress.deleteLater()
            self._busy = False
        self.result = result
        self._moire = None
        self._enable_outputs()
        self._draw_frames()
        self._compare()
        self._fill_items()
        self.show_result()
        self.show_summary()
        if self.stack and self.curves is not None:
            self.curves = None  # (made with other settings: Compute again)
            self.energy_plot.clear()
            self.energy_plot.addItem(self.energy_line, ignoreBounds=True)

    def _enable_outputs(self) -> None:
        """What makes windows or curves of the results: only with results (a stack: with waves)."""
        ready = self.result is not None
        self.btn_copy.setEnabled(ready)
        if self.stack:
            self.btn_energy.setEnabled(bool(self.peaks))
            self.btn_stack.setEnabled(ready)

    def _clear_outputs(self, message: str) -> None:
        self._enable_outputs()
        for plot in (self.panel_result.plot,):
            plot.image.clear()
        self.combo_item.clear()
        self.combo_quantity.clear()
        self.label_summary.setText(f"<span style='color:{BAD}'>{message}</span>")
        self.histogram.clear()
        self.defect_table.setRowCount(0)
        for marks in self.defect_marks:
            for mark in marks:
                mark.setData([], [])
        self.arrows.setData([], [])

    def _draw_frames(self) -> None:
        """The dashed frame within 2σ of the edges, on the map and the large picture."""
        rows, cols = self.shape
        inner = gpa.inner_slices(self.shape, self.result.sigma)
        top, bottom = inner[0].start, inner[0].stop
        left, right = inner[1].start, inner[1].stop
        px, py = self.step[1] * self.factor, self.step[0] * self.factor
        xs = [left * px, right * px, right * px, left * px, left * px]
        ys = [(rows - top) * py, (rows - top) * py, (rows - bottom) * py, (rows - bottom) * py, (rows - top) * py]
        for frame in self.frames:
            frame.setData(xs, ys)

    # ================================================================ what is shown
    def _fill_items(self) -> None:
        """The waves, the lattice, the moiré and the comparison in the list above the large picture (the one shown
        kept)."""
        items = [(f"wave:{k}", p.name) for k, p in enumerate(self.result.settings.peaks)]
        if self.result.lattice is not None:
            items.append(("lattice", ITEM_NAMES["lattice"]))
            if self.result.settings.moire and len(self.result.lattice.indices) == 3:
                items.append(("moire", ITEM_NAMES["moire"]))
        if self.comparison is not None:
            items.append(("compare", ITEM_NAMES["compare"]))
        shown = self.combo_item.currentData()
        if self._wanted is not None and any(key == self._wanted for key, _name in items):
            shown, self._wanted = self._wanted, None  # (the peak chosen in the table)
        if shown is None:  # (at first: the first modulation, else the first wave)
            first = next((k for k, p in enumerate(self.result.settings.peaks) if p.kind == "modulation"), 0)
            shown = f"wave:{first}"
        self.combo_item.blockSignals(True)
        self.combo_item.clear()
        for key, name in items:
            self.combo_item.addItem(name, key)
            if key.startswith("wave:"):
                self.combo_item.setItemIcon(self.combo_item.count() - 1, colour_icon(self.peak_colour(int(key[5:]))))
        self.combo_item.setCurrentIndex(max(0, self.combo_item.findData(shown)))
        self.combo_item.blockSignals(False)
        self._fill_quantities()

    def _item_changed(self, *_args) -> None:
        self._fill_quantities()
        self.show_result()

    def item_quantities(self, item: str) -> list[str]:
        if item is None or self.result is None:
            return []
        if item.startswith("wave:"):
            return gpa.available(self.result, int(item[5:]))
        return list({"lattice": gpa.LATTICE_QUANTITIES, "moire": gpa.MOIRE_QUANTITIES,
                     "compare": gpa.COMPARE_QUANTITIES}[item])

    def quantity_name(self, key: str) -> str:
        if key == "difference" and self.comparison is not None:
            return f"Phase difference φ_B − {self.comparison.n}·φ_A" if self.comparison.n != 1 else \
                "Phase difference φ_B − φ_A"
        return gpa.QUANTITIES[key][0]

    def _fill_quantities(self) -> None:
        keys = self.item_quantities(self.combo_item.currentData())
        shown = self.combo_quantity.currentData()
        self.combo_quantity.blockSignals(True)
        self.combo_quantity.clear()
        for key in keys:
            self.combo_quantity.addItem(self.quantity_name(key), key)
            self.combo_quantity.setItemData(self.combo_quantity.count() - 1, gpa.MEANINGS[key],
                                            QtCore.Qt.ItemDataRole.ToolTipRole)  # (what it means, under the mouse)
        index = self.combo_quantity.findData(shown)
        self.combo_quantity.setCurrentIndex(index if index >= 0 else 0)
        self.combo_quantity.blockSignals(False)

    def quantity_unit(self, kind: str) -> tuple[float, str]:
        """(factor, unit) of a unit kind of :data:`.gpa.QUANTITIES` as shown and in the windows made: lengths in m
        (pixels without a size), wave vectors in 1/nm (2π/λ), angles in degrees."""
        if kind == "signal":
            return 1.0, self.signal_unit()
        if kind == "signal_b":
            return 1.0, self.unit_b
        if kind == "length":
            return (self.factor, "m") if self.unit == "nm" else (1.0, "px")
        if kind == "wavenumber":
            return 1.0, f"1/{self.unit}"
        if kind == "deg":
            return 1.0, "°"
        return 1.0, kind

    def moire(self) -> dict:
        if self._moire is None:
            self._moire = gpa.moire_fields(self.result)
        return self._moire

    def values(self, item: str, key: str) -> tuple[np.ndarray, str, str]:
        """A map (as shown: :meth:`quantity_unit`), its unit, and its colours (sequential, cyclic, diverging)."""
        _name, kind, colours = gpa.QUANTITIES[key]
        if item.startswith("wave:"):
            values = gpa.wave_quantity(self.result, int(item[5:]), key)
        elif item == "lattice":
            values = gpa.lattice_quantity(self.result, key)
        elif item == "moire":
            values = self.moire()[key]
        elif item == "compare":
            values = self.comparison.difference if key == "difference" else 2.0 * np.abs(self.wave_b)
        else:
            raise KeyError(item)
        factor, unit = self.quantity_unit(kind)
        return np.asarray(values, dtype=float) * factor, unit, colours

    def item_defects(self, item: str) -> tuple[list[gpa.Defect], list[gpa.Defect]]:
        """The defects drawn for an item: (its own — a wave's; the lattice's, every Bragg phase's —, B's)."""
        if self.result is None or item is None:
            return [], []
        if item.startswith("wave:"):
            return self.result.defects(int(item[5:])), []
        if item in ("lattice", "moire") and self.result.lattice is not None:
            return self.lattice_defects(), []
        if item == "compare" and self.comparison is not None:
            return self.result.defects(self.compare_index), self.defects_b
        return [], []

    def lattice_defects(self) -> list[gpa.Defect]:
        """The dislocations of the lattice: the defects of its Bragg phases, each place once."""
        out: list[gpa.Defect] = []
        for k in self.result.lattice.indices:
            for defect in self.result.defects(k):
                if not any(math.hypot(d.row - defect.row, d.col - defect.col) < self.result.sigma for d in out):
                    out.append(defect)
        return out

    def _point(self, row: float, col: float) -> tuple[float, float]:
        """The place on the pictures of a point (pixels, rows downwards; pixel centres at whole numbers — a defect
        between four pixels at their halves)."""
        rows, _cols = self.shape
        return (col + 0.5) * self.step[1] * self.factor, (rows - row - 0.5) * self.step[0] * self.factor

    def show_result(self, *_args) -> None:
        """The large picture: the quantity chosen, in its colours, with its defects and arrows; the histogram and the
        defects below."""
        item, key = self.combo_item.currentData(), self.combo_quantity.currentData()
        if self.result is None or item is None or key is None:
            return
        try:
            values, unit, colours = self.values(item, key)
        except (ValueError, KeyError) as exc:
            self.status.emit(f"Geometric phase analysis: {exc}")
            return
        plot = self.panel_result.plot
        length = self._length_unit()
        if colours == "cyclic":
            plot.set_colormap(CYCLIC_PALETTE, False)
            levels = (-math.pi, math.pi)
        elif colours == "diverging":
            plot.set_colormap(DIVERGING_PALETTE, False)
            lo, hi = robust_levels(values)
            reach = max(abs(lo), abs(hi)) or 1.0
            levels = (-reach, reach)
        else:
            plot.set_colormap(self.palette, self.reverse)
            levels = robust_levels(values)
        plot.set_image(values, self._image_rect(), levels=levels)
        plot.set_labels(("X", length), ("Y", length), (self.quantity_name(key), unit))
        own, other = self.item_defects(item) if self.check_defects.isChecked() else ([], [])
        for marks in self.defect_marks:
            for mark, defects, sign in zip(marks, (own, own, other, other), (1, -1, 1, -1)):
                points = [self._point(d.row, d.col) for d in defects if d.charge == sign]
                mark.setData([p[0] for p in points], [p[1] for p in points])
        self._show_arrows(item, key)
        self.show_histogram(values, unit, colours, item, key)
        self.show_defects(item)

    def _show_arrows(self, item: str, key: str) -> None:
        """Arrows of Δq (a wave's Δq maps) or of u (the lattice's displacement maps)."""
        vectors = None
        if self.check_arrows.isChecked() and item.startswith("wave:") and key in ("dq", "dqx", "dqy"):
            k = int(item[5:])
            vectors = (gpa.wave_quantity(self.result, k, "dqx"), gpa.wave_quantity(self.result, k, "dqy"))
        elif self.check_arrows.isChecked() and item == "lattice" and key in ("u", "ux", "uy"):
            vectors = (gpa.lattice_quantity(self.result, "ux"), gpa.lattice_quantity(self.result, "uy"))
        if vectors is None:
            self.arrows.setData([], [])
            return
        rows, cols = self.shape
        every = max(1, max(rows, cols) // ARROWS)
        r, c = np.meshgrid(np.arange(every // 2, rows, every), np.arange(every // 2, cols, every), indexing="ij")
        x, y = self._point(r, c)
        dx, dy = vectors[0][r, c], vectors[1][r, c]
        largest = float(np.nanmax(np.hypot(dx, dy))) if np.isfinite(dx).any() else 0.0
        if not largest > 0:
            self.arrows.setData([], [])
            return
        pixel = min(self.step) * self.factor
        scale = 0.8 * every * pixel / largest  # (the longest arrow: 0.8 of the space between two)
        xs = np.column_stack([x.ravel(), (x + dx * scale).ravel()]).ravel()
        ys = np.column_stack([y.ravel(), (y + dy * scale).ravel()]).ravel()
        ok = np.isfinite(xs) & np.isfinite(ys)
        self.arrows.setData(np.where(ok, xs, x.ravel()[0]), np.where(ok, ys, y.ravel()[0]))

    def _hovered(self, hit) -> None:
        if hit is None:
            self.label_hover.setText("")
            return
        x, y, _row, _col, value = hit
        unit = self.panel_result.plot.labels["z"][1]
        length = self._length_unit()
        self.label_hover.setText(f"X {format_quantity(x, length, 4)}, Y {format_quantity(y, length, 4)}: "
                                 f"{self._value(value, unit)}")

    # ---------------------------------------------------------------- the histogram and the defects
    def histogram_data(self, values: np.ndarray, colours: str, item: str) -> tuple[np.ndarray, np.ndarray]:
        """(bin edges, counts) of the map inside the frame; a phase: −π … π, each point weighted by its amplitude
        (where the modulation is), as a share of the whole."""
        inner = self.result.inner()
        part = values[inner]
        if colours == "cyclic":
            weights = self.phase_weights(item)[inner]
            ok = np.isfinite(part) & np.isfinite(weights)
            counts, edges = np.histogram(part[ok], bins=72, range=(-math.pi, math.pi), weights=weights[ok])
            total = counts.sum()
            return edges, counts / total if total > 0 else counts
        part = part[np.isfinite(part)]
        if not part.size:
            return np.array([0.0, 1.0]), np.zeros(1)
        lo, hi = np.percentile(part, [0.5, 99.5])
        if not hi > lo:
            lo, hi = lo - 0.5, hi + 0.5
        counts, edges = np.histogram(part, bins=HISTOGRAM_BINS, range=(lo, hi))
        return edges, counts.astype(float)

    def phase_weights(self, item: str) -> np.ndarray:
        if item == "compare" and self.comparison is not None:
            return self.comparison.weights
        if item.startswith("wave:"):
            return np.abs(self.result.waves[int(item[5:])].wave)
        return np.ones(self.shape)

    def show_histogram(self, values: np.ndarray, unit: str, colours: str, item: str, key: str) -> None:
        edges, counts = self.histogram_data(values, colours, item)
        self.histogram.clear()
        colour = self.peak_colour(int(item[5:])) if item.startswith("wave:") else (90, 90, 90)
        dark = tuple(int(0.6 * v) for v in colour)
        self.histogram.plot(edges, counts, stepMode="center", fillLevel=0, brush=pg.mkBrush(*colour, 150),
                            pen=pg.mkPen(dark, width=1))
        name = self.quantity_name(key)
        set_axis_label(self.histogram.getAxis("bottom"), name, unit)
        set_axis_label(self.histogram.getAxis("left"), "Share (weighted by the amplitude)" if colours == "cyclic"
                       else "Points", "")
        inner = self.result.inner()
        part = values[inner]
        if colours == "cyclic":
            mean, coherence = gpa.circular_mean(part, self.phase_weights(item)[inner])
            text = (f"Circular mean {math.degrees(mean):+.1f}° ({mean:+.3f} rad), coherence {coherence:.3f} — 1: one "
                    "phase everywhere; near 0: no common phase (domains, defects, or a wave vector off the reference)")
        else:
            finite = part[np.isfinite(part)]
            if not finite.size:
                self.label_statistics.setText("No values inside the frame")
                return
            text = (f"Mean {self._value(float(np.mean(finite)), unit)}, median "
                    f"{self._value(float(np.median(finite)), unit)}, standard deviation "
                    f"{self._value(float(np.std(finite)), unit)} ({finite.size} points inside the frame)")
            mark = self.expected_value(item, key)
            if mark is not None:
                dashed = pg.mkPen((0, 0, 0), width=1.5, style=QtCore.Qt.PenStyle.DashLine)
                self.histogram.addItem(graph_colours.ink(pg.InfiniteLine(mark[0], angle=90, pen=dashed), self.histogram))
                text += f"; dashed line: {mark[1]}"
        self.label_statistics.setText(text)

    def _value(self, value: float, unit: str) -> str:
        if unit in ("m", "V", "A", "S", "rad", "eV"):
            return format_quantity(value, unit, 4)
        return f"{value:.4g} {unit}".strip()

    def expected_value(self, item: str, key: str) -> tuple[float, str] | None:
        """A value to mark on the histogram: the commensurate m/n on |q|/|G|, 0 on the incommensurability."""
        if not item.startswith("wave:"):
            return None
        peak = self.result.settings.peaks[int(item[5:])]
        if key == "ratio" and peak.fraction is not None:
            m, n, _j = peak.fraction
            return abs(m / n), f"commensurate {abs(m)}/{n}"
        if key == "incommensurability":
            return 0.0, "commensurate"
        return None

    def show_defects(self, item: str) -> None:
        """The defects of the item shown in the table: places, charges; the lattice's with their Burgers vectors."""
        own, other = self.item_defects(item)
        lattice = item in ("lattice", "moire")
        headers = ["X", "Y", "Charge", "Burgers vector b" if lattice else "Of"]
        self.defect_table.setColumnCount(4)
        self.defect_table.setHorizontalHeaderLabels(headers)
        rows = [(d, "A") for d in own] + [(d, "B") for d in other]
        self.defect_table.setRowCount(len(rows))
        length = self._length_unit()
        constant = 0.0
        if lattice and self.result.lattice is not None:
            places = [self.result.settings.peaks[k].place for k in self.result.lattice.indices]
            kind = drift.lattice_kind(places, self.shape, self.step) or "square"
            constant = lf.lattice_constant(places, self.shape, self.step, kind)
        for r, (defect, which) in enumerate(rows):
            x, y = self._point(defect.row, defect.col)
            cells = [format_quantity(x, length, 4), format_quantity(y, length, 4), f"{defect.charge:+d}"]
            if lattice:
                b, counts = gpa.burgers_vector(self.result, defect)
                size = float(np.hypot(*b))
                cells.append(f"({b[0]:.3g}, {b[1]:.3g}) {self.unit}, |b| = {length_text(size, self.unit)}"
                             + (f" = {size / constant:.2f} a" if constant > 0 else "")
                             + f" (windings {', '.join(f'{c:+d}' for c in counts)})")
            else:
                cells.append(which if item == "compare" else self.combo_item.currentText())
            for c, text in enumerate(cells):
                self.defect_table.setItem(r, c, QtWidgets.QTableWidgetItem(text))
        if item == "compare":
            text = f"A: {len(own)} defects, B: {len(other)}"
        else:
            plus = sum(d.charge > 0 for d in own)
            text = (f"{len(own)} topological defects ({plus} of charge +1, {len(own) - plus} of −1) inside the frame"
                    if own else "No topological defect inside the frame")
            if item.startswith("wave:") and self.result.lattice is not None and own:
                text += self.defect_origin(int(item[5:]))
        self.label_defects.setText(text)

    def defect_origin(self, index: int) -> str:
        """Whether a wave's defects are its own (vortices of a CDW) or the lattice's (dislocations): the Bragg phases
        wound around them or not."""
        if self.result.settings.peaks[index].kind == "lattice":
            return ""
        lattice = self.lattice_defects()
        own = self.result.defects(index)
        shared = gpa.coincident(own, lattice, self.result.sigma)
        if not shared:
            return " — none at a dislocation of the lattice (its Bragg phases do not wind there): defects of the " \
                   "modulation itself"
        return f" — {shared} at a dislocation of the lattice"

    # ---------------------------------------------------------------- the summary
    def summary_lines(self) -> list[str]:
        """The analysis in a few lines (plain text)."""
        result = self.result
        if result is None:
            return []
        inner = result.inner()
        lines = [f"{self.dataset.name}: {self.signal_name()}; σ = {length_text(self.spin_sigma.value(), self.unit)}"
                 + (", adaptive references" if result.settings.adaptive else "")]
        coverage = self.coverage()
        if coverage < 0.9:
            lines.append(f"⚠ Only {coverage:.0%} of the map has data (a scan stopped early?): the rest is filled with "
                         "its mean — no modulation there")
        signal = self.signal_unit()
        for k, peak in enumerate(result.settings.peaks):
            size = gpa.wave_quantity(result, k, "q")[inner]
            amplitude = gpa.wave_quantity(result, k, "amplitude")[inner]
            period = 2 * math.pi / float(np.median(size)) if np.median(size) > 0 else math.nan
            defects = result.defects(k)
            plus = sum(d.charge > 0 for d in defects)
            line = (f"{peak.name}: |q| = {np.median(size):.4g} ± {np.std(size):.2g} 1/{self.unit} (period "
                    f"{length_text(period, self.unit)}), amplitude {self._value(float(np.median(amplitude)), signal)}")
            if "ratio" in gpa.available(result, k):
                ratio = gpa.wave_quantity(result, k, "ratio")[inner]
                line += f", |q|/|G| = {np.nanmedian(ratio):.4f}"
                if peak.fraction is not None:
                    off = ratio - abs(peak.fraction[0] / peak.fraction[1])
                    line += (f" ({100 * np.nanmean(np.abs(off) > 0.005):.0f} % of the area off "
                             f"{abs(peak.fraction[0])}/{peak.fraction[1]} by more than 0.005)")
            line += f"; {len(defects)} defects ({plus} +, {len(defects) - plus} −)" if defects else "; no defect"
            lines.append(line)
            off = float(np.median(np.hypot(result.waves[k].gx, result.waves[k].gy)[inner])) * result.sigma
            if off > OFF_REFERENCE and not result.settings.adaptive:
                lines.append(f"⚠ {peak.name}: its wave vector is off the reference by about {off:.1f}/σ — its "
                             "amplitude is underestimated and its phase gradient pulled toward the reference: turn on "
                             "Adaptive references (or a smaller σ)")
        if result.lattice is not None:
            names = ", ".join(result.settings.peaks[k].name for k in result.lattice.indices)
            strain = {key: float(np.nanmean(gpa.lattice_quantity(result, key)[inner]))
                      for key in ("exx", "eyy", "exy", "rotation")}
            spread = {key: float(np.nanstd(gpa.lattice_quantity(result, key)[inner])) for key in ("exx", "eyy")}
            dislocations = self.lattice_defects()
            lines.append(f"Lattice ({names}): strain against the mean lattice ε_xx {strain['exx']:+.2f} ± "
                         f"{spread['exx']:.2f} %, ε_yy {strain['eyy']:+.2f} ± {spread['eyy']:.2f} %, ε_xy "
                         f"{strain['exy']:+.2f} %, rotation {strain['rotation']:+.2f}°; "
                         + (f"{len(dislocations)} dislocations" if dislocations else "no dislocation"))
            if result.settings.moire and len(result.lattice.indices) == 3:
                try:
                    fields = self.moire()
                    twist = fields["twist"][inner]
                    hetero = fields["heterostrain"][inner]
                    period = float(np.nanmedian(fields["moire_period"][inner]))
                    lines.append(f"Moiré: twist angle {np.nanmedian(twist):.3f} ± {np.nanstd(twist):.3f}°, uniaxial "
                                 f"heterostrain {np.nanmedian(hetero):.3f} ± {np.nanstd(hetero):.3f} %, period "
                                 f"{length_text(period, self.unit)}")
                except ValueError as exc:
                    lines.append(f"Moiré: {exc}")
        if self.comparison is not None:
            lines.append(self.comparison_text())
        return lines

    def show_summary(self) -> None:
        lines = self.summary_lines()
        self.label_summary.setText("<br>".join(lines))

    def copy_summary(self) -> None:
        QtWidgets.QApplication.clipboard().setText("\n".join(self.summary_lines()))
        self.status.emit("Geometric phase analysis: summary copied")

    # ================================================================ compare
    def refresh_others(self) -> None:
        """The windows B can be: this map, or the image windows of the same number of pixels."""
        current = self.combo_b.currentData()
        self.combo_b.blockSignals(True)
        self.combo_b.clear()
        self.combo_b.addItem("None", None)
        self.combo_b.addItem("This map", "self")
        for window in self._others():
            try:
                if window is self.window or window.dataset.shape != self.shape:
                    continue
                self.combo_b.addItem(window.dataset.name, window)
            except RuntimeError:  # (closed)
                continue
        index = self.combo_b.findData(current) if current is not None else 0
        self.combo_b.setCurrentIndex(max(index, 0))
        self.combo_b.blockSignals(False)
        self._b_changed()

    def _fill_compare_a(self) -> None:
        current = self.combo_a.currentData()
        self.combo_a.blockSignals(True)
        self.combo_a.clear()
        for k, peak in enumerate(self.peaks):
            self.combo_a.addItem(colour_icon(self.peak_colour(k)), peak.name, k)
        index = self.combo_a.findData(current)
        if index < 0:
            index = next((k for k, p in enumerate(self.peaks) if p.kind == "modulation"), 0)
        self.combo_a.setCurrentIndex(index)
        self.combo_a.blockSignals(False)

    def _b_changed(self, *_args) -> None:
        """B chosen: its channels (another window: the channel of A's name first, else its topography)."""
        source = self.combo_b.currentData()
        self.combo_b_channel.blockSignals(True)
        self.combo_b_channel.clear()
        if source is not None and source != "self":
            try:
                labels = source.dataset.channel_labels()
            except RuntimeError:
                labels = []
            self.combo_b_channel.addItems(labels)
            topography = topography_channel(source.dataset)
            if topography is not None:
                self.combo_b_channel.setCurrentIndex(source.dataset.channels.index(topography))
        self.combo_b_channel.setEnabled(source is not None and source != "self")
        self.combo_b_channel.blockSignals(False)
        self._compare_changed()

    def _compare_changed(self, *_args) -> None:
        self.label_relation.setText(RELATIONS.get(self.spin_n.value(), ""))
        if self.result is None:
            return
        self._compare()
        self._fill_items()
        self.show_result()
        self.show_summary()

    def b_map(self) -> tuple[np.ndarray, str, str] | None:
        """B's map (as its window shows it), its name and unit; None without B."""
        source = self.combo_b.currentData()
        if source is None:
            return None
        if source == "self":
            return self.reference(), self.signal_name(), self.signal_unit()
        index = self.combo_b_channel.currentIndex()
        channel = source.dataset.channels[index]
        return np.asarray(source.processed_data(index), dtype=float), f"{source.dataset.name}: {channel.label}", \
            channel.unit

    def _compare(self) -> None:
        """A's wave against B's at n·Q (:func:`.gpa.compare`), B's defects."""
        self.comparison, self.wave_b, self.defects_b = None, None, []
        try:
            b = self.b_map()
        except RuntimeError:  # (B's window closed)
            self.label_compare.setText(f"<span style='color:{BAD}'>B's window was closed</span>")
            return
        a_index = self.combo_a.currentData()
        if b is None or self.result is None or a_index is None or not 0 <= a_index < len(self.result.waves):
            self.label_compare.setText("Choose B to compare a modulation of this map with another one (the same "
                                       "wave vector, or n·Q)")
            return
        data, name, unit = b
        if data.shape != self.shape:
            self.label_compare.setText(f"<span style='color:{BAD}'>B has another number of pixels</span>")
            return
        n = self.spin_n.value()
        wave = self.result.waves[a_index]
        sigma = self.result.sigma
        finite = np.isfinite(data)
        if not finite.any():
            self.label_compare.setText(f"<span style='color:{BAD}'>B has no data</span>")
            return
        data = np.where(finite, data, float(np.mean(data[finite])))
        if self.result.settings.adaptive:
            self.wave_b = gpa.adaptive_lockin(data, n * wave.q, sigma, self.result.settings.span).wave
        else:
            self.wave_b = gpa.lockin(data, n * wave.q, sigma)
        self.unit_b = unit
        self.comparison = gpa.compare(wave.wave, self.wave_b, n, sigma)
        self.compare_index = a_index
        self.defects_b = gpa.find_defects(self.wave_b, sigma)
        self.b_name = name
        self.label_compare.setText(self.comparison_text().replace("\n", "<br>"))

    def comparison_text(self) -> str:
        comparison = self.comparison
        a = self.result.settings.peaks[self.compare_index].name
        defects_a = self.result.defects(self.compare_index)
        shared = gpa.coincident(defects_a, self.defects_b, self.result.sigma)
        relation = "φ_B − φ_A" if comparison.n == 1 else f"φ_B − {comparison.n}·φ_A"
        locked = ("locked: one phase difference everywhere" if comparison.coherence > 0.9 else
                  "partly locked" if comparison.coherence > 0.5 else "not locked: no common phase difference")
        return (f"{a} of this map against B = {self.b_name} at {comparison.n}·Q: {relation} = "
                f"{math.degrees(comparison.mean):+.1f}° (circular mean, weighted by the amplitudes), spread "
                f"{math.degrees(comparison.spread):.1f}°, coherence {comparison.coherence:.3f} ({locked}); "
                f"amplitudes correlated by {comparison.correlation:+.2f}; defects: {len(defects_a)} in A, "
                f"{len(self.defects_b)} in B, {shared} of A's at one of B's (within σ)")

    def _moire_changed(self, *_args) -> None:
        for widget in (self.spin_constant, self.spin_poisson):
            widget.setEnabled(self.check_moire.isEnabled() and self.check_moire.isChecked())
        if self.result is None:
            return
        self.result.settings.moire = self.check_moire.isChecked()
        self.result.settings.constant = self.spin_constant.value()
        self.result.settings.poisson = self.spin_poisson.value()
        self._moire = None
        self._fill_items()
        self.show_result()
        self.show_summary()

    # ================================================================ against the energy (a stack)
    def compute_energy(self) -> dict | None:
        """The lock-in of every map of the stack (:func:`.gpa.energy_curves`), the curves shown."""
        if not self.stack or not self.peaks:
            return None
        settings = self.settings()
        qs = gpa.peak_vectors(settings, self.shape)
        count = self.cube.shape[2]
        progress, step = self._progress("Lock-in of every map...", count)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            stacks = gpa.energy_curves(self.cube, qs, settings.sigma, settings.adaptive, settings.span, step)
        except gpa.Cancelled:
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
            progress.deleteLater()
        with np.errstate(all="ignore"):
            means = np.array([np.nanmean(self.cube[:, :, e]) if np.isfinite(self.cube[:, :, e]).any() else np.nan
                              for e in range(count)])
        self.curves = {"stacks": stacks, "names": [p.name for p in settings.peaks], "signal": means}
        self.tabs.setCurrentIndex(self.tabs.count() - 1)
        self.show_energy_curves()
        return self.curves

    def energy_curve_values(self) -> list[tuple[str, np.ndarray]]:
        """(name, values) of each wave's curve chosen (:data:`ENERGY_CURVES`) against the energy."""
        if self.curves is None:
            return []
        key = self.combo_energy_curve.currentData()
        reference = "opposite" if self.combo_energy_reference.currentData() == "opposite" else \
            int(self.slider_energy.value())
        out = []
        for name, stack in zip(self.curves["names"], self.curves["stacks"]):
            curves = gpa.curves_of(stack, reference, self.energies, self.curves["signal"])
            out.append((name, curves[key]))
        return out

    def show_energy_curves(self) -> None:
        if not self.stack:
            return
        self.energy_plot.clear()
        self.energy_plot.addItem(self.energy_line, ignoreBounds=True)
        if self.curves is None:
            return
        legend = self.energy_plot.getPlotItem().legend
        if legend is not None:
            legend.clear()
        key = self.combo_energy_curve.currentData()
        for k, (name, values) in enumerate(self.energy_curve_values()):
            self.energy_plot.plot(self.energies, values, pen=pg.mkPen(self.peak_colour(k), width=2), name=name,
                                  connect="finite", symbol="o", symbolSize=4, symbolBrush=self.peak_colour(k))
        sweep = self.dataset.sweep
        set_axis_label(self.energy_plot.getAxis("bottom"), sweep.name, sweep.unit)
        name, kind = ENERGY_CURVES[key]
        unit = self.signal_unit() if kind == "signal" else kind
        set_axis_label(self.energy_plot.getAxis("left"), name, unit)
        self.energy_line.setValue(float(self.energies[self.slider_energy.value()]))

    def create_energy_curves(self) -> SpectrumData | None:
        """Create window: the curves against the energy shown, one channel per wave."""
        if self.curves is None:
            return None
        key = self.combo_energy_curve.currentData()
        name, kind = ENERGY_CURVES[key]
        unit = self.signal_unit() if kind == "signal" else kind
        sweep = self.dataset.sweep
        channels = [Channel(name=f"{name} of {wave}", unit=unit, data=np.asarray(values, dtype=float))
                    for wave, values in self.energy_curve_values()]
        dataset = SpectrumData(name=f"{self.dataset.name} (GPA: {name.lower()})", source_path=self.dataset.source_path,
                               source_format="Geometric phase analysis", channels=channels,
                               metadata=self.dataset.metadata, info=self.info(),
                               x=Axis(name=sweep.name, unit=sweep.unit, values=np.asarray(self.energies, dtype=float)))
        self.open_dataset.emit(dataset, {})
        return dataset

    def create_stack(self) -> GridData | None:
        """Create window: the amplitude and phase of the wave chosen at every energy (a grid window)."""
        item = self.combo_item.currentData()
        if not self.stack or self.result is None or item is None or not item.startswith("wave:"):
            QtWidgets.QMessageBox.information(self, "Geometric phase analysis", "Choose a wave above the large "
                                                                               "picture first")
            return None
        k = int(item[5:])
        wave = self.result.waves[k]
        settings = self.result.settings
        progress, step = self._progress("Lock-in of every map...", self.cube.shape[2])
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            amplitude, phase = gpa.stack_maps(self.cube, wave.q, settings.sigma, settings.adaptive, settings.span, step)
        except gpa.Cancelled:
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
            progress.deleteLater()
        ds: GridData = self.dataset
        sweep = ds.sweep
        peak = settings.peaks[k].name
        channels = [Channel(name=f"Amplitude of {peak}", unit=self.signal_unit(), data=amplitude),
                    Channel(name=f"Phase of {peak}", unit="rad", data=phase)]
        dataset = GridData(name=f"{ds.name} (GPA of {peak} against {sweep.name.lower()})", source_path=ds.source_path,
                           source_format="Geometric phase analysis", channels=channels, metadata=ds.metadata,
                           info=self.info(), sweep=Axis(name=sweep.name, unit=sweep.unit,
                                                        values=np.asarray(self.energies, dtype=float)),
                           x_size=ds.x_size, y_size=ds.y_size, x_offset=ds.x_offset, y_offset=ds.y_offset,
                           angle=ds.angle, xy_unit=ds.xy_unit)
        state = {"colormap": self.palette, "palette": colormap_state(self.palette),
                 "reverse": self.reverse, "sweep_index": int(self.slider_energy.value())}
        self.open_dataset.emit(dataset, state)
        return dataset

    # ================================================================ new windows
    def settings_text(self) -> str:
        settings = self.result.settings if self.result is not None else self.settings()
        peaks = "; ".join(f"{p.name} ({gpa.KINDS[p.kind].lower()}"
                          + (f", {p.fraction_text()}" if p.fraction else f", ({p.kx:.2f}, {p.ky:.2f}) transform "
                                                                         "pixels") + ")" for p in settings.peaks)
        text = f"σ = {settings.sigma * self.step[1]:.3g} {self.unit}; {peaks}"
        if settings.adaptive:
            text += f"; adaptive references ±{settings.span:g}/σ"
        return text

    def info(self) -> dict:
        info = {"Geometric phase analysis of": f"{self.dataset.name}: {self.signal_name()}",
                "GPA": self.settings_text(),
                "GPA phases": "of cos(Q·r + φ), r from the first pixel (top left); defects: +1 where φ turns by +2π "
                              "counter-clockwise (y upwards)",
                "GPA strain": "Hÿtch's convention: u the atoms' displacement from the mean lattice, ε > 0 expanded"}
        if self.comparison is not None:
            info["GPA comparison"] = self.comparison_text()
        return info

    def _image_dataset(self, name: str, channels: list[Channel]) -> ImageData:
        """An image of this frame (the image's, or the stack's) with ``channels``."""
        ds = self.dataset
        if self.stack:
            return ImageData(name=name, source_path=ds.source_path, source_format="Geometric phase analysis",
                             channels=channels, metadata=ds.metadata, info=self.info(), x_size=ds.x_size,
                             y_size=ds.y_size, x_offset=ds.x_offset, y_offset=ds.y_offset, angle=ds.angle,
                             xy_unit=ds.xy_unit)
        return dataclasses.replace(ds, name=name, channels=channels, info=self.info())

    def create_map(self) -> ImageData | None:
        """Create window (on the map): the map analysed as shown — its values, frame, colours, contrast and zoom."""
        ds = self.dataset
        how = "with its window's processing" if self.stack or self.check_processed.isChecked() else "as measured"
        return open_plot_map(self, self.panel_image.plot, f"{ds.name} (GPA map: {self.signal_name()})",
                             self.open_dataset.emit, source_path=ds.source_path, metadata=ds.metadata,
                             info={"Map of": f"{ds.name}: {self.signal_name()}, {how}"})

    def create_maps(self) -> ImageData | None:
        """Create window: every map of the item chosen (a wave, the lattice, the moiré, the comparison), one channel
        each, the one shown first — in its colours."""
        item = self.combo_item.currentData()
        if self.result is None or item is None:
            return None
        keys = self.item_quantities(item)
        shown = self.combo_quantity.currentData()
        channels = []
        for key in keys:
            try:
                values, unit, _colours = self.values(item, key)
            except ValueError:
                continue
            channels.append(Channel(name=self.quantity_name(key), unit=unit, data=values))
        if not channels:
            return None
        what = self.combo_item.currentText()
        dataset = self._image_dataset(f"{self.dataset.name} (GPA: {what})", channels)
        index = keys.index(shown) if shown in keys else 0
        colours = gpa.QUANTITIES[keys[index]][2]
        palette = {"cyclic": CYCLIC_PALETTE, "diverging": DIVERGING_PALETTE}.get(colours, self.palette)
        state = {"channel": index, "colormap": palette, "palette": colormap_state(palette),
                 "reverse": self.reverse if colours == "sequential" else False}
        if colours == "cyclic":
            state["map"] = {"levels": [-math.pi, math.pi]}
        self.open_dataset.emit(dataset, state)
        return dataset

    def create_transform(self) -> ImageData | None:
        """Create window: the Fourier transform of the map (log₁₀|F| and |F|; qx, qy)."""
        values = self.reference()
        modulus = self.find_modulus()
        if modulus is None:
            modulus = drift.transform_modulus(values)
            name = self.signal_name()
        else:
            name = f"{self.signal[0]} (all the maps)"
        picture = gpa.transform_picture(modulus)
        qx, qy = lf.transform_axes(self.shape, self.step)
        q_unit = f"1/{self.unit}"
        dataset = ImageData(name=f"{self.dataset.name} (FFT for GPA)", source_path=self.dataset.source_path,
                            source_format="Fourier transform",
                            channels=[Channel(name=f"log₁₀|F| of {name}", unit="", data=picture),
                                      Channel(name=f"|F| of {name}", unit=self.signal_unit(), data=modulus)],
                            metadata=self.dataset.metadata,
                            info={"Fourier transform of": f"{self.dataset.name}: {name}",
                                  "q": f"2π/λ in 1/{self.unit} (plane subtracted, Hann window)"},
                            x_size=0.0, y_size=0.0, axes=[Axis(name="qx", unit=q_unit, values=qx),
                                                          Axis(name="qy", unit=q_unit, values=qy)])
        self.open_dataset.emit(dataset, {"channel": 0, "colormap": self.palette,
                                         "palette": colormap_state(self.palette),
                                         "reverse": self.reverse})
        return dataset

    def create_histogram(self) -> SpectrumData | None:
        """Create window (on the histogram): the histogram shown as a curve."""
        item, key = self.combo_item.currentData(), self.combo_quantity.currentData()
        if self.result is None or item is None or key is None:
            return None
        values, unit, colours = self.values(item, key)
        edges, counts = self.histogram_data(values, colours, item)
        centres = 0.5 * (edges[1:] + edges[:-1])
        name = self.quantity_name(key)
        dataset = SpectrumData(name=f"{self.dataset.name} (GPA histogram: {self.combo_item.currentText()}, {name})",
                               source_path=self.dataset.source_path, source_format="Geometric phase analysis",
                               channels=[Channel(name="Share" if colours == "cyclic" else "Points", unit="",
                                                 data=counts)],
                               metadata=self.dataset.metadata,
                               info={**self.info(), "Histogram": "inside the frame (2σ from the edges)"
                                     + ("; weighted by the amplitude" if colours == "cyclic" else "")},
                               x=Axis(name=name, unit=unit, values=centres))
        self.open_dataset.emit(dataset, {})
        return dataset


# ====================================================================== the gap map of a grid
class GapMapDialog(QtWidgets.QDialog):
    """Advanced process ▸ Geometric phase analysis ▸ Gap map of a grid: Δ(r) from the coherence peaks of each
    spectrum (:func:`yispm.processing.gpa.gap_map`) — the range where they are looked for (from … to, from the centre
    of the gap), shaded on the spectrum of the point clicked with the peaks found; *Create window* opens the maps (Δ,
    Δ₊, Δ₋, centre, heights, their ratio, the signal at the centre) as an image window — its Geometric phase analysis
    shows a PDW.  The map's own *Create window* (in its corner, with the mouse over it: user's wish) opens them too,
    the one shown first; the spectrum's, the spectrum of the point as a curve window."""

    open_dataset = QtCore.Signal(object, dict)
    status = QtCore.Signal(str)

    def __init__(self, window: GridWindow, parent=None):
        super().__init__(parent)
        ds: GridData = window.dataset
        if ds.is_line:
            raise ValueError("A gap map needs a grid spectroscopy (not a line)")
        self.window = window  # (read once here: the window may be closed while this one stays)
        self.dataset = ds
        self.palette, self.reverse = window.colormap_name, bool(window.reversed_colours)
        self.energies = np.asarray(window.v, dtype=float)
        self.cube = np.asarray(window.cube(), dtype=float)
        self.signal = (window.label(), window.unit())
        self.sweep = ds.sweep
        self.maps: dict | None = None
        self.point = (ds.shape[0] // 2, ds.shape[1] // 2)
        self.setWindowTitle(f"Gap map — {ds.name}")
        scale, unit = self._unit()
        self.scale, self.shown_unit = scale, unit
        span = float(np.nanmax(np.abs(self.energies))) if self.energies.size else 1.0
        self.spin_low = self._spin(0.0, span / scale, "From the centre of the gap: closer coherence peaks are not "
                                                       "looked for (the gap's inside)")
        self.spin_high = self._spin(0.0, span / scale, "...to this far from the centre (the coherence peaks inside "
                                                        "the range)")
        self.spin_centre = self._spin(-span / scale, span / scale, "The centre of the gap (0, or a bias offset)")
        self.spin_low.setValue(0.1 * span / scale)
        self.spin_high.setValue(0.8 * span / scale)
        self.spin_smooth = QtWidgets.QDoubleSpinBox()
        self.spin_smooth.setRange(0.0, 50.0)
        self.spin_smooth.setDecimals(1)
        self.spin_smooth.setSuffix(" points")
        self.spin_smooth.setToolTip("The spectra smoothed first (Gaussian of this many points) — 0: as they are")
        self.combo_quantity = QtWidgets.QComboBox()
        for key, (name, _kind) in gpa.GAP_QUANTITIES.items():
            self.combo_quantity.addItem(name, key)
            self.combo_quantity.setItemData(self.combo_quantity.count() - 1, gpa.GAP_MEANINGS[key],
                                            QtCore.Qt.ItemDataRole.ToolTipRole)
        self.label_result = QtWidgets.QLabel()
        self.label_result.setWordWrap(True)
        self.map = ImagePlot()
        self.map.robust = True
        self.map.set_colormap(window.colormap_name, window.reversed_colours)
        self.marker = pg.ScatterPlotItem(size=14, symbol="+", pen=pg.mkPen((0, 200, 255), width=2))
        self.map.plot.vb.addItem(self.marker, ignoreBounds=True)
        self.spectrum = pg.PlotWidget(background="w")
        style_plot(self.spectrum)
        add_grid_button(self.spectrum)
        self.curve = self.spectrum.plot(pen=pg.mkPen((30, 90, 200), width=1.5), connect="finite")
        brush = pg.mkBrush(255, 200, 0, 50)
        self.regions = [pg.LinearRegionItem(movable=False, brush=brush) for _ in range(2)]
        for region in self.regions:
            self.spectrum.addItem(region)
        self.peak_lines = [pg.InfiniteLine(angle=90, pen=pg.mkPen((220, 40, 40), width=1.5)) for _ in range(2)]
        for line in self.peak_lines:
            self.spectrum.addItem(line)
        # Create window of each picture: in its corner, with the mouse over it (user's wish)
        add_map_create_window_button(self.map, lambda: self.create_window(self.combo_quantity.currentIndex()),
                                     "The maps in an image window (as Create window), the one shown first")
        add_create_window_button(self.spectrum, self.create_spectrum)
        self.btn_create = QtWidgets.QPushButton("Create window")
        self.btn_create.setToolTip("The maps (Δ first) as an image window: its Geometric phase analysis shows a PDW's "
                                   "modulation of the gap")

        form = QtWidgets.QFormLayout()
        form.addRow(QtWidgets.QLabel(f"<b>{ds.name}</b>: {self.signal[0]}"))
        explanation = QtWidgets.QLabel(
            "Each spectrum's coherence peaks: its highest point between <i>from</i> and <i>to</i> above the centre "
            "(E₊) and below it (E₋), refined by a parabola; Δ = (E₊ − E₋)/2.  No peak inside the range (its highest "
            "point at an end): no value there.")
        explanation.setWordWrap(True)
        form.addRow(explanation)
        form.addRow("From:", self.spin_low)
        form.addRow("To:", self.spin_high)
        form.addRow("Centre:", self.spin_centre)
        form.addRow("Smooth:", self.spin_smooth)
        form.addRow("Show:", self.combo_quantity)
        form.addRow(self.label_result)
        form.addRow(self.btn_create)
        left = QtWidgets.QWidget()
        left.setLayout(form)
        left.setFixedWidth(360)
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        split.addWidget(self.map)
        split.addWidget(self.spectrum)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addWidget(left)
        layout.addWidget(split, 1)

        self._timer = QtCore.QTimer(self, singleShot=True, interval=250)
        self._timer.timeout.connect(self.update_map)
        for spin in (self.spin_low, self.spin_high, self.spin_centre, self.spin_smooth):
            spin.valueChanged.connect(lambda *_args: self._timer.start())
        self.combo_quantity.currentIndexChanged.connect(lambda *_args: self.show_map())
        self.map.clicked.connect(self._clicked)
        self.map.enable_arrow_keys(lambda: self.point)  # (the map clicked: the arrow keys move the point)
        self.btn_create.clicked.connect(lambda: self.create_window())
        self.update_map()
        self.resize(1100, 820)

    def _unit(self) -> tuple[float, str]:
        """The energies shown in mV / meV when the sweep is in V / eV."""
        unit = self.sweep.unit
        if unit in ("V", "eV"):
            return 1e-3, f"m{unit}"
        return 1.0, unit

    def _spin(self, low: float, high: float, tooltip: str) -> QtWidgets.QDoubleSpinBox:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(low, high)
        spin.setDecimals(4)
        spin.setSuffix(f" {self.shown_unit}")
        spin.setToolTip(tooltip)
        return spin

    def update_map(self) -> None:
        low, high = self.spin_low.value() * self.scale, self.spin_high.value() * self.scale
        try:
            self.maps = gpa.gap_map(self.cube, self.energies, low, high, self.spin_centre.value() * self.scale,
                                    self.spin_smooth.value())
        except ValueError as exc:
            self.maps = None
            self.label_result.setText(f"<span style='color:{BAD}'>{exc}</span>")
            self.btn_create.setEnabled(False)
            return
        self.btn_create.setEnabled(True)
        delta = self.maps["delta"]
        found = np.isfinite(delta)
        if found.any():
            self.label_result.setText(f"Δ = {format_quantity(float(np.nanmean(delta)), self.sweep.unit, 4)} ± "
                                      f"{format_quantity(float(np.nanstd(delta)), self.sweep.unit, 3)} (mean ± "
                                      f"standard deviation); peaks found in {found.mean():.0%} of the spectra")
        else:
            self.label_result.setText(f"<span style='color:{BAD}'>No coherence peaks in this range</span>")
        self.show_map()

    def show_map(self) -> None:
        if self.maps is None:
            return
        key = self.combo_quantity.currentData()
        name, kind = gpa.GAP_QUANTITIES[key]
        unit = self.sweep.unit if kind == "energy" else self.signal[1] if kind == "signal" else ""
        ds = self.dataset
        rows, cols, _ = ds.shape
        sized = ds.x_size > 0 and ds.y_size > 0
        rect = (0.0, 0.0, ds.x_size, ds.y_size) if sized else (0.0, 0.0, float(cols), float(rows))
        length = ds.xy_unit if sized else "px"
        self.map.set_image(self.maps[key], rect)
        self.map.set_labels(("X", length), ("Y", length), (name, unit))
        self._show_spectrum()

    def _clicked(self, row: int, col: int) -> None:
        self.point = (int(row), int(col))
        self._show_spectrum()

    def _show_spectrum(self) -> None:
        row, col = self.point
        ds = self.dataset
        rows, cols, _ = ds.shape
        x0, y0, w, h = self.map.extent
        self.marker.setData([x0 + (col + 0.5) * w / cols], [y0 + h - (row + 0.5) * h / rows])
        self.curve.setData(self.energies, self.cube[row, col, :])
        centre = self.spin_centre.value() * self.scale
        low, high = self.spin_low.value() * self.scale, self.spin_high.value() * self.scale
        self.regions[0].setRegion((centre + low, centre + high))
        self.regions[1].setRegion((centre - high, centre - low))
        if self.maps is not None:
            plus = self.maps["plus"][row, col] + centre
            minus = centre - self.maps["minus"][row, col]
            for line, value in zip(self.peak_lines, (plus, minus)):
                line.setVisible(bool(np.isfinite(value)))
                if np.isfinite(value):
                    line.setValue(float(value))
        set_axis_label(self.spectrum.getAxis("bottom"), self.sweep.name, self.sweep.unit)
        set_axis_label(self.spectrum.getAxis("left"), self.signal[0], self.signal[1])

    def peaks_text(self) -> str:
        """Where the coherence peaks are looked for, in words (the windows made)."""
        low, high = self.spin_low.value(), self.spin_high.value()
        return (f"between {low:g} and {high:g} {self.shown_unit} from the centre {self.spin_centre.value():g} "
                f"{self.shown_unit}" + (f", spectra smoothed over {self.spin_smooth.value():g} points"
                                        if self.spin_smooth.value() > 0 else ""))

    def create_window(self, channel: int = 0) -> ImageData | None:
        """Create window: the maps (:data:`.gpa.GAP_QUANTITIES`, one channel each) as an image window, showing
        ``channel`` (Δ; the map's own Create window: the one shown)."""
        if self.maps is None:
            return None
        ds = self.dataset
        channels = []
        for key, (name, kind) in gpa.GAP_QUANTITIES.items():
            unit = self.sweep.unit if kind == "energy" else self.signal[1] if kind == "signal" else ""
            channels.append(Channel(name=name, unit=unit, data=np.asarray(self.maps[key], dtype=float)))
        info = {"Gap map of": f"{ds.name}: {self.signal[0]}", "Coherence peaks": self.peaks_text()}
        image = ImageData(name=f"{ds.name} (gap map)", source_path=ds.source_path, source_format="Gap map",
                          channels=channels, metadata=ds.metadata, info=info, x_size=ds.x_size, y_size=ds.y_size,
                          x_offset=ds.x_offset, y_offset=ds.y_offset, angle=ds.angle,
                          xy_unit=ds.xy_unit if ds.x_size > 0 and ds.y_size > 0 else "px")
        self.open_dataset.emit(image, {"channel": min(max(channel, 0), len(channels) - 1), "colormap": self.palette,
                                       "palette": colormap_state(self.palette),
                                       "reverse": self.reverse})
        self.status.emit(f"Gap map of {ds.name} opened: Advanced process ▸ Geometric phase analysis ▸ Image... on it "
                         "shows a modulation of the gap (a PDW)")
        return image

    def create_spectrum(self) -> SpectrumData | None:
        """Create window (on the spectrum): the spectrum of the point chosen as plotted, a curve window; the coherence
        peaks found there in its information."""
        ds = self.dataset
        row, col = self.point
        info = {"Spectrum of": f"{ds.name}: {self.signal[0]} at row {row}, column {col}",
                "Coherence peaks": self.peaks_text()}
        if self.maps is not None and np.isfinite(self.maps["delta"][row, col]):
            centre, unit = self.spin_centre.value() * self.scale, self.sweep.unit
            plus, minus = centre + self.maps["plus"][row, col], centre - self.maps["minus"][row, col]
            info["Gap"] = (f"Δ = {format_quantity(float(self.maps['delta'][row, col]), unit, 4)} (coherence peaks at "
                           f"{format_quantity(float(plus), unit, 4)} and {format_quantity(float(minus), unit, 4)})")
        return open_graph_curves(self, self.spectrum, f"{ds.name} (gap map: spectrum at row {row}, column {col})",
                                 self.open_dataset.emit, source_path=ds.source_path, info=info)
