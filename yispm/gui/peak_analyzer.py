# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Peaks/dips and baseline: the Peak Analyzer of a curve window.

A wizard beside the curve window.  On top, the map of its pages (*Goal*, *Baseline Mode*, *Baseline
Treatment*, *Find Peaks*, *Integrate Peaks*, *Finish*, those of the goal chosen; a click opens a page), *Prev*,
*Next*, *Finish*, *Cancel*, the page, and on the right a preview of the curve with its baseline taken away and the
peaks found — its *Create window* (in its corner, shown while the mouse is over it: user's wish) opens that curve as
treated, the peaks numbered.

* **Goal** — *Integrate Peaks*, *Create Baseline*, *Subtract Baseline* or *Find Peaks*; the curve, the range (a
  band on the window's graph: drag it or its edges, or type its ends), this curve or every curve plotted;
  *Recalculate* Auto (each change shown at once) or Manual.
* **Baseline Mode** (:data:`~yispm.processing.peaks.BASELINE_MODES`) — Constant (minimum, maximum, mean,
  median or a value), User Defined (anchor points found or clicked on the graph, dragged, snapped to the curve,
  connected by lines, a spline, PCHIP, Akima or a polynomial fit), Use Existing Dataset (a curve of any curve
  window, e.g. a spectrum measured above Tc or Bc2), XPS (Shirley), End Points Weighted, Straight Line,
  Asymmetric Least Squares Smoothing, Polynomial (exclude a range: a red band, e.g. the superconducting gap — the
  normal-state background fitted around it), None.
* **Baseline Treatment** — subtract the baseline or divide by it (the background normalised to 1), the baseline
  smoothed, shifted.
* **Find Peaks** — positive (peaks), negative (dips) or both; local maximum, window search, 1st or 2nd derivative
  (hidden peaks, shoulders); smoothing, minimum height, prominence and distance, the number of peaks; peaks added
  or removed by a click; the table (centre, height, FWHM, prominence) and, for a gap, Δ from the coherence peaks.
* **Integrate Peaks** — limits where the peak meets the baseline or the centre ± a number of half widths: area,
  share of the total, centroid.
* **Finish** — windows of the treated curve(s) (the peaks labelled), of the curve and its baseline, of the
  baseline; the table of peaks copied or shown.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, SpectrumData
from ..core.units import format_quantity, prefixed_unit
from . import graph_colours
from ..processing.peaks import (BASELINE_MODES, CONNECTIONS, CONSTANTS, INTEGRATION_LIMITS, PEAK_DIRECTIONS,
                                PEAK_METHODS, TREATMENTS, BaselineSettings, Peak, PeakSettings, baseline,
                                constant_baseline, find_anchors, find_peaks, gap_estimate, integrate_peaks, peak_at,
                                reference_level, snapped_anchors, sorted_range, treat)
from .colour_bar import set_axis_label
from .curve_style import Annotation, CurveStyle, LineStyle
from .data_windows import add_create_window_button
from .fit_tools import (EXCLUDE_BRUSH, EXCLUDE_PEN, GraphRange, NumberField, fill_table, from_view, log_axes,
                        number, preview_plot, results_table, standing_out, table_text, to_view)

# page key: (name shown, title, description, kind of the page: its colour on the map)
PAGES = {"goal": ("pa_goal", "Goal", "Select spectrum data and Goal", "goal"),
         "baseline_mode": ("pa_baseline_mode", "Baseline Mode", "Define how the baseline is found", "baseline"),
         "baseline_treatment": ("pa_baseline_treatment", "Baseline Treatment",
                                "Subtract the baseline, or divide the curve by it", "baseline"),
         "find_peaks": ("pa_find_peaks", "Find Peaks", "Find the peaks and / or dips of the treated curve", "peaks"),
         "integrate": ("pa_integrate", "Integrate Peaks", "Integrate the peaks found", "peaks"),
         "finish": ("pa_finish", "Finish", "Choose what to create, then click Finish", "finish")}
# goal: (text, subtitle, its pages)
GOALS = {"integrate": ("Integrate Peaks", "Define a baseline, find and integrate peaks",
                       ["goal", "baseline_mode", "baseline_treatment", "find_peaks", "integrate", "finish"]),
         "baseline": ("Create Baseline", "Define a baseline and create it",
                      ["goal", "baseline_mode", "baseline_treatment", "finish"]),
         "subtract": ("Subtract Baseline", "Define a baseline and take it away from the curve",
                      ["goal", "baseline_mode", "baseline_treatment", "finish"]),
         "find": ("Find Peaks", "Define a baseline and find the peaks and dips",
                  ["goal", "baseline_mode", "baseline_treatment", "find_peaks", "finish"])}
PEAK_COLOUR, DIP_COLOUR = (220, 0, 0), (0, 90, 220)
BASELINE_COLOUR = (230, 0, 120)
ANCHOR_COLOUR = (0, 150, 0)
CLICK_DISTANCE = 14  # pixels: a click this near a mark takes it


class PageMap(QtWidgets.QWidget):
    """The map of the wizard's pages: black, a square per page in the colour of its kind (goal green,
    baseline orange, peaks yellow, finish red) on a yellow line, the current page bright; a click opens a page."""

    page_clicked = QtCore.Signal(int)
    COLOURS = {"goal": (0, 200, 0), "baseline": (235, 120, 0), "peaks": (240, 215, 0), "finish": (225, 0, 0)}
    ROW = 26
    TOP = 8

    def __init__(self):
        super().__init__()
        self.pages: list[tuple[str, str]] = []  # (title, kind)
        self.current = 0
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click a page to open it")

    def set_pages(self, pages: list[tuple[str, str]], current: int) -> None:
        self.pages, self.current = list(pages), int(current)
        self.setFixedHeight(self.TOP * 2 + self.ROW * max(1, len(self.pages)))
        self.update()

    def _square(self, k: int) -> QtCore.QRect:
        indent = 10 if k in (0, len(self.pages) - 1) else 34
        return QtCore.QRect(indent, self.TOP + k * self.ROW + (self.ROW - 14) // 2, 14, 14)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt name)
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0))
        if not self.pages:
            return
        yellow = QtGui.QColor(240, 220, 40)
        painter.setPen(QtGui.QPen(yellow, 2))
        first, last = self._square(0).center(), self._square(len(self.pages) - 1).center()
        painter.drawLine(17, first.y(), 17, last.y())
        for k in range(1, len(self.pages) - 1):
            centre = self._square(k).center()
            painter.drawLine(17, centre.y(), self._square(k).left(), centre.y())
        font = QtGui.QFont(self.font())
        font.setBold(True)
        painter.setFont(font)
        for k, (title, kind) in enumerate(self.pages):
            square = self._square(k)
            current = k == self.current
            painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255) if current else QtGui.QColor(150, 150, 150),
                                      2 if current else 1))
            colour = QtGui.QColor(*self.COLOURS.get(kind, (200, 200, 200)))
            painter.setBrush(colour if current or k < self.current else colour.darker(160))
            painter.drawRect(square)
            text = QtCore.QRect(square.right() + 10, self.TOP + k * self.ROW, self.width() - square.right() - 14,
                                self.ROW)
            if current:
                painter.fillRect(text.adjusted(-4, 3, 0, -3), QtGui.QColor(60, 60, 90))
            painter.setPen(QtGui.QColor(255, 255, 255) if current else yellow)
            painter.drawText(text, QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft, title)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        k = int((event.position().y() - self.TOP) // self.ROW)
        if 0 <= k < len(self.pages):
            self.page_clicked.emit(k)


@dataclasses.dataclass
class Analysis:
    """A curve analysed: its range, baseline, treated curve (finite points) and peaks."""

    name: str
    unit: str
    x: np.ndarray               # the curve in the range (rising x)
    y: np.ndarray
    baseline: np.ndarray
    treated: np.ndarray         # on x (NaN where the baseline has no value)
    reference: float            # the baseline's level in the treated curve (0 or 1)
    peaks: list[Peak]
    settings: BaselineSettings

    @property
    def finite(self) -> tuple[np.ndarray, np.ndarray]:
        keep = np.isfinite(self.treated)
        return self.x[keep], self.treated[keep]


def _spin(low: float, high: float, value: float, decimals: int = 0, step: float = 1.0, suffix: str = "",
          tip: str = "") -> QtWidgets.QAbstractSpinBox:
    if decimals == 0:
        spin = QtWidgets.QSpinBox()
        spin.setRange(int(low), int(high))
        spin.setValue(int(value))
    else:
        spin = QtWidgets.QDoubleSpinBox()
        spin.setRange(low, high)
        spin.setDecimals(decimals)
        spin.setValue(value)
    spin.setSingleStep(step)
    if suffix:
        spin.setSuffix(suffix)
    if tip:
        spin.setToolTip(tip)
    return spin


class PeakAnalyzer(QtWidgets.QDialog):
    """The Peak Analyzer of a curve window (see the module's description)."""

    open_dataset = QtCore.Signal(object, dict)  # Finish: (dataset, its display settings)
    status = QtCore.Signal(str)                 # for the main window's status bar

    def __init__(self, window, plot: pg.PlotWidget, sources: Callable[[], list] | None = None, parent=None,
                 store: QtCore.QSettings | None = None):
        """``sources()``: [(label, x, y, unit)] of the curves of every curve window (Use Existing Dataset)."""
        super().__init__(parent)
        self.window, self.plot = window, plot
        self.sources = sources or (lambda: [])
        self.store = store
        self.curves = window.plotted_curves(plot)
        if not self.curves:
            raise ValueError("The graph shows no curve (tick the channels)")
        self.setWindowTitle(f"Peak Analyzer — {window.dataset.name}")
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
        self.x_name, self.x_unit = window.x_quantity(plot)
        x_all = np.concatenate([np.asarray(c[1], dtype=float) for c in self.curves])
        x_all = x_all[np.isfinite(x_all)]
        self.x_extent = (float(x_all.min()), float(x_all.max())) if x_all.size else (0.0, 1.0)
        self.x_factor, self.x_shown = prefixed_unit(max(abs(v) for v in self.x_extent), self.x_unit)
        y_first = np.asarray(self.curves[0][2], dtype=float)
        y_first = y_first[np.isfinite(y_first)]
        self.y_factor, self.y_shown = prefixed_unit(float(np.max(np.abs(y_first))) if y_first.size else 0.0,
                                                    self.curves[0][3])
        self.result: Analysis | None = None
        self.anchors: list[tuple[float, float]] = []         # User Defined: (x, y) in data units
        self.anchor_items: dict[int, pg.TargetItem] = {}     # anchor index -> its mark on the graph
        self._dragging: int | None = None                    # the anchor being dragged
        self.added: list[tuple[float, int]] = []             # peaks added by a click: (x, sign)
        self.removed: list[float] = []                       # x of peaks removed by a click
        self.click_mode: str | None = None                   # "add_anchor", "remove_anchor", "add_peak", ...
        self._source_list: list = []
        self._overlay: list = []
        self._preview_items: list = []
        self._timer = QtCore.QTimer(self, singleShot=True, interval=30)
        self._timer.timeout.connect(self.compute)
        value = (lambda key, default, kind=str: store.value(f"peaks/{key}", default, type=kind)) if store \
            else (lambda key, default, kind=str: default)

        self.range = GraphRange(plot, *self.x_extent, self.x_factor,
                                tip="The range analysed: drag it or its edges (or type From and To)")
        self.exclude = GraphRange(plot, *self._middle(), self.x_factor, brush=EXCLUDE_BRUSH, pen=EXCLUDE_PEN,
                                  tip="Left out of the polynomial baseline (e.g. the gap): drag it or its edges")
        self.baseline_item = pg.PlotCurveItem(pen=pg.mkPen(BASELINE_COLOUR, width=2,
                                                           style=QtCore.Qt.PenStyle.DashLine), connect="finite")
        self.peak_marks = pg.ScatterPlotItem(size=11)
        for item in (self.baseline_item, self.peak_marks):
            item.setZValue(28)
            plot.getPlotItem().vb.addItem(item, ignoreBounds=True)

        # -- the wizard --------------------------------------------------------------------
        self.page_map = PageMap()
        self.page_map.page_clicked.connect(lambda k: self.go_to(k))
        self.btn_prev, self.btn_next = QtWidgets.QPushButton("Prev"), QtWidgets.QPushButton("Next")
        self.btn_finish, self.btn_cancel = QtWidgets.QPushButton("Finish"), QtWidgets.QPushButton("Cancel")
        self.btn_finish.setToolTip("Create what the Finish page asks for (with the settings of every page) and close")
        self.btn_cancel.setToolTip("Close without creating anything")
        navigation = QtWidgets.QHBoxLayout()
        navigation.addStretch(1)
        for button in (self.btn_prev, self.btn_next, self.btn_finish, self.btn_cancel):
            button.setAutoDefault(False)
            navigation.addWidget(button)
        self.edit_page = QtWidgets.QLineEdit()
        self.edit_page.setReadOnly(True)
        self.edit_page.setStyleSheet("QLineEdit { background: palette(window); }")
        self.label_page = QtWidgets.QLabel()
        self.stack = QtWidgets.QStackedWidget()
        self.page_widgets = {"goal": self._goal_page(value), "baseline_mode": self._mode_page(value),
                             "baseline_treatment": self._treatment_page(value), "find_peaks": self._find_page(value),
                             "integrate": self._integrate_page(value), "finish": self._finish_page()}
        for widget in self.page_widgets.values():
            self.stack.addWidget(widget)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # (the pages fit the width)
        scroll.setWidget(self.stack)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.label_message = QtWidgets.QLabel()
        self.label_message.setWordWrap(True)
        wizard = QtWidgets.QWidget()
        wizard_layout = QtWidgets.QVBoxLayout(wizard)
        wizard_layout.setContentsMargins(0, 0, 0, 0)
        wizard_layout.addWidget(self.page_map)
        wizard_layout.addLayout(navigation)
        wizard_layout.addWidget(self.edit_page)
        wizard_layout.addWidget(self.label_page)
        wizard_layout.addWidget(scroll, 1)
        wizard_layout.addWidget(self.label_message)
        wizard.setMinimumWidth(400)

        # -- the preview -------------------------------------------------------------------
        self.preview = preview_plot()
        self.preview.setMinimumWidth(380)
        self.preview_curve = graph_colours.ink(self.preview.plot(pen=pg.mkPen((0, 0, 0), width=1.3), connect="finite"),
                                               self.preview)
        self.reference_line = pg.InfiniteLine(0.0, angle=0, pen=pg.mkPen((120, 120, 120), width=1,
                                                                          style=QtCore.Qt.PenStyle.DashLine))
        self.preview.addItem(self.reference_line, ignoreBounds=True)
        # Create window in its corner, shown while the mouse is over it (user's wish): the curve shown, as treated
        add_create_window_button(self.preview, self.create_preview_window)
        self.label_preview = QtWidgets.QLabel()
        self.label_preview.setWordWrap(True)
        self.label_preview.setStyleSheet("color: #444;")
        right = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.label_preview)
        right_layout.addWidget(self.preview, 1)
        split = QtWidgets.QSplitter()
        split.addWidget(wizard)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(split)

        # -- connections -------------------------------------------------------------------
        self.btn_prev.clicked.connect(lambda: self.go_to(self.page_index - 1))
        self.btn_next.clicked.connect(lambda: self.go_to(self.page_index + 1))
        self.btn_finish.clicked.connect(self.finish)
        self.btn_cancel.clicked.connect(self.close)
        self.range.changed.connect(self._changed)
        self.exclude.changed.connect(self._changed)
        self._scene_slots = []
        for graph in (plot, self.preview):
            slot = (lambda event, g=graph: self._graph_clicked(g, event))
            graph.scene().sigMouseClicked.connect(slot)
            self._scene_slots.append((graph, slot))
        ctrl = plot.getPlotItem().ctrl
        for check in (ctrl.logXCheck, ctrl.logYCheck):
            check.toggled.connect(self._scale_changed)
        window.destroyed.connect(self.close)
        self.page_index = 0
        self._goal_changed()
        self._mode_changed()
        self.resize(960, 760)
        self.compute()

    # ===================================================================== pages
    def _middle(self) -> tuple[float, float]:
        low, high = self.x_extent
        if low < 0 < high:  # (around zero bias: e.g. a superconducting gap)
            return -0.3 * min(-low, high), 0.3 * min(-low, high)
        return low + 0.4 * (high - low), low + 0.6 * (high - low)

    def _x_label(self, text: str) -> str:
        return f"{text} ({self.x_shown}):" if self.x_shown else f"{text}:"

    def _goal_page(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Recalculate"))
        self.combo_recalculate = QtWidgets.QComboBox()
        self.combo_recalculate.addItems(["Auto", "Manual"])
        self.combo_recalculate.setToolTip("Auto: the baseline, the preview and the peaks follow each change at once; "
                                          "Manual: only when Recalculate now (or Find) is clicked (long curves)")
        self.btn_recalculate = QtWidgets.QPushButton("Recalculate now")
        row.addWidget(self.combo_recalculate)
        row.addWidget(self.btn_recalculate)
        row.addStretch(1)
        layout.addLayout(row)
        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.Shape.HLine)
        line.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        layout.addWidget(line)
        self.label_subtitle = QtWidgets.QLabel()
        self.label_subtitle.setStyleSheet("color: #1030c0; font-weight: bold; font-size: 11pt;")
        layout.addWidget(self.label_subtitle)
        goals = QtWidgets.QGroupBox("Goal")
        goals_layout = QtWidgets.QVBoxLayout(goals)
        self.goal_buttons: dict[str, QtWidgets.QRadioButton] = {}
        tips = {"integrate": "Find the peaks of the curve after its baseline, and their areas",
                "baseline": "Find the baseline of the curve and create it as a curve",
                "subtract": "Take the baseline away from the curve (subtract, or divide: normalise)",
                "find": "Find the peaks and / or dips of the curve after its baseline"}
        for key, (text, _subtitle, _pages) in GOALS.items():
            button = QtWidgets.QRadioButton(text)
            button.setToolTip(tips[key])
            goals_layout.addWidget(button)
            self.goal_buttons[key] = button
        self.goal_buttons.get(value("goal", "find"), self.goal_buttons["find"]).setChecked(True)
        for button in self.goal_buttons.values():  # (connected once every page is there)
            button.toggled.connect(lambda on: on and self._goal_changed())
        layout.addWidget(goals)
        source = QtWidgets.QGroupBox("Input")
        form = QtWidgets.QFormLayout(source)
        self.combo_curve = QtWidgets.QComboBox()
        self.combo_curve.addItems([c[0] for c in self.curves])
        self.combo_curve.setToolTip("The curve of the graph to analyse (as plotted: with the window's processing)")
        form.addRow("Curve:", self.combo_curve)
        ends = QtWidgets.QGridLayout()
        ends.addWidget(QtWidgets.QLabel(self._x_label("From")), 0, 0)
        ends.addWidget(self.range.field_from, 0, 1)
        ends.addWidget(QtWidgets.QLabel(self._x_label("To")), 1, 0)
        ends.addWidget(self.range.field_to, 1, 1)
        whole, view = QtWidgets.QPushButton("Whole curve"), QtWidgets.QPushButton("Zoomed view")
        whole.setToolTip("The whole curve")
        view.setToolTip("The part of the curve shown in the graph (zoom in the window first)")
        whole.clicked.connect(self._whole_curve)
        view.clicked.connect(self._zoomed_view)
        ends.addWidget(whole, 0, 2)
        ends.addWidget(view, 1, 2)
        form.addRow("Range:", ends)
        self.radio_one = QtWidgets.QRadioButton("This curve")
        self.radio_every = QtWidgets.QRadioButton("Every curve plotted")
        self.radio_every.setToolTip("Finish applies the same settings to every curve of the graph (the peaks added "
                                    "or removed by hand: this curve only)")
        self.radio_one.setChecked(True)
        apply = QtWidgets.QHBoxLayout()
        apply.addWidget(self.radio_one)
        apply.addWidget(self.radio_every)
        apply.addStretch(1)
        form.addRow("Apply to:", apply)
        layout.addWidget(source)
        layout.addStretch(1)
        self.combo_recalculate.currentIndexChanged.connect(
            lambda index: (self.btn_recalculate.setEnabled(index == 1), index == 0 and self._changed()))
        self.btn_recalculate.setEnabled(False)
        self.btn_recalculate.clicked.connect(self.compute)
        self.combo_curve.currentIndexChanged.connect(self._changed)
        return page

    def _mode_page(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Baseline Mode"))
        self.combo_mode = QtWidgets.QComboBox()
        for key, text in BASELINE_MODES.items():
            self.combo_mode.addItem(text, key)
        self.combo_mode.setCurrentIndex(max(self.combo_mode.findData(value("mode", "constant")), 0))
        row.addWidget(self.combo_mode, 1)
        layout.addLayout(row)
        self.mode_stack = QtWidgets.QStackedWidget()
        self.mode_pages: dict[str, int] = {}
        builders = {"constant": self._constant_options, "user": self._user_options,
                    "dataset": self._dataset_options, "shirley": self._shirley_options,
                    "end_points": self._end_points_options, "straight": self._straight_options,
                    "als": self._als_options, "polynomial": lambda: self._polynomial_options(value),
                    "none": self._none_options}
        for key in BASELINE_MODES:
            box = QtWidgets.QGroupBox(BASELINE_MODES[key])
            inner = QtWidgets.QVBoxLayout(box)
            inner.addWidget(builders[key]())
            self.mode_pages[key] = self.mode_stack.addWidget(box)
        layout.addWidget(self.mode_stack)
        layout.addStretch(1)
        self.combo_mode.currentIndexChanged.connect(self._mode_changed)
        return page

    def _constant_options(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(widget)
        self.constant_buttons: dict[str, QtWidgets.QRadioButton] = {}
        for k, (key, text) in enumerate(CONSTANTS.items()):
            button = QtWidgets.QRadioButton(text)
            button.setToolTip(f"Y = the {text.lower()} of the curve in the range" if key != "value"
                              else "Y = the value typed")
            grid.addWidget(button, k // 3, k % 3)
            button.toggled.connect(self._changed)
            self.constant_buttons[key] = button
        self.constant_buttons["minimum"].setChecked(True)
        self.field_constant = NumberField(self.y_factor, 0.0)
        self.field_constant.edited.connect(lambda _v: (self.constant_buttons["value"].setChecked(True),
                                                       self._changed()))
        grid.addWidget(QtWidgets.QLabel(f"Y{f' ({self.y_shown})' if self.y_shown else ''} ="), 2, 0)
        grid.addWidget(self.field_constant, 2, 1)
        self.label_constant = QtWidgets.QLabel()
        self.label_constant.setStyleSheet("color: #555;")
        grid.addWidget(self.label_constant, 3, 0, 1, 3)
        return widget

    def _user_options(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(widget)
        hint = QtWidgets.QLabel("Anchor points on the window's graph (green): drag them; Add / Remove, then click "
                                "the graph.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #555;")
        layout.addWidget(hint)
        row = QtWidgets.QHBoxLayout()
        self.spin_anchors = _spin(2, 500, 8, tip="Number of anchor points Find places: the ends of the range and the "
                                                 "lowest point (over the curve: the highest) of each part between")
        self.btn_find_anchors = QtWidgets.QPushButton("Find")
        self.btn_find_anchors.setToolTip("Place the anchor points automatically")
        self.btn_add_anchor = QtWidgets.QPushButton("Add")
        self.btn_remove_anchor = QtWidgets.QPushButton("Remove")
        self.btn_add_anchor.setToolTip("Then click the window's graph: an anchor point there (Esc: stop)")
        self.btn_remove_anchor.setToolTip("Then click an anchor point to remove it (Esc: stop)")
        for button in (self.btn_add_anchor, self.btn_remove_anchor):
            button.setCheckable(True)
        self.btn_clear_anchors = QtWidgets.QPushButton("Clear")
        row.addWidget(QtWidgets.QLabel("Points:"))
        row.addWidget(self.spin_anchors)
        for button in (self.btn_find_anchors, self.btn_add_anchor, self.btn_remove_anchor, self.btn_clear_anchors):
            row.addWidget(button)
        layout.addLayout(row)
        form = QtWidgets.QFormLayout()
        self.check_snap = QtWidgets.QCheckBox("Snap to spectrum")
        self.check_snap.setChecked(True)
        self.check_snap.setToolTip("The anchor points on the curve (their Y: the curve's at their X)")
        self.check_anchors_above = QtWidgets.QCheckBox("Over the curve (for dips)")
        self.check_anchors_above.setToolTip("Find places the anchors at the highest points instead of the lowest")
        checks = QtWidgets.QHBoxLayout()
        checks.addWidget(self.check_snap)
        checks.addWidget(self.check_anchors_above)
        form.addRow(checks)
        self.combo_connect = QtWidgets.QComboBox()
        for key, text in CONNECTIONS.items():
            self.combo_connect.addItem(text, key)
        self.combo_connect.setCurrentIndex(self.combo_connect.findData("spline"))
        self.combo_connect.setToolTip("How the baseline goes through the anchor points (Polynomial fit: of the order "
                                      "beside, passing near them)")
        self.spin_anchor_order = _spin(1, 9, 3, tip="Order of the polynomial fitted to the anchor points")
        connect = QtWidgets.QHBoxLayout()
        connect.addWidget(self.combo_connect, 1)
        connect.addWidget(QtWidgets.QLabel("order"))
        connect.addWidget(self.spin_anchor_order)
        form.addRow("Connect by:", connect)
        layout.addLayout(form)
        self.table_anchors = results_table(0, 2)
        self.table_anchors.setMaximumHeight(140)
        layout.addWidget(self.table_anchors)
        self.btn_find_anchors.clicked.connect(self.find_anchor_points)
        self.btn_add_anchor.toggled.connect(lambda on: self.set_click_mode("add_anchor" if on else None))
        self.btn_remove_anchor.toggled.connect(lambda on: self.set_click_mode("remove_anchor" if on else None))
        self.btn_clear_anchors.clicked.connect(lambda: self.set_anchors([]))
        self.check_snap.toggled.connect(self._snap_changed)
        self.combo_connect.currentIndexChanged.connect(self._changed)
        self.spin_anchor_order.valueChanged.connect(self._changed)
        return widget

    def _dataset_options(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(widget)
        self.combo_source = QtWidgets.QComboBox()
        self.combo_source.setToolTip("A curve of any curve window as the baseline (interpolated on the X of the "
                                     "curve; no baseline outside its range), e.g. a spectrum measured above Tc or "
                                     "Bc2 (the normal state): Divide gives the normalised conductance")
        self.combo_source.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_source.setMinimumContentsLength(20)
        refresh = QtWidgets.QPushButton("Refresh")
        refresh.setToolTip("List the curves of the windows open now")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.combo_source, 1)
        row.addWidget(refresh)
        form.addRow("Curve:", row)
        refresh.clicked.connect(self._fill_sources)
        self.combo_source.currentIndexChanged.connect(self._changed)
        self._fill_sources()
        return widget

    def _shirley_options(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(widget)
        self.spin_shirley_points = _spin(1, 1000, 3, tip="Points averaged at each end of the range for the levels "
                                                         "the background goes between")
        form.addRow("Points at each end:", self.spin_shirley_points)
        note = QtWidgets.QLabel("The background rises from one end to the other in proportion to the area of the peak "
                                "above it (XPS).")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555;")
        form.addRow(note)
        self.spin_shirley_points.valueChanged.connect(self._changed)
        return widget

    def _end_points_options(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(widget)
        self.spin_percent = _spin(0.5, 50.0, 10.0, decimals=1, step=1.0, suffix=" %",
                                  tip="Share of the points at each end of the range the baseline is fitted to")
        self.spin_end_order = _spin(0, 9, 1, tip="Order of the polynomial fitted to the end points (1: a straight "
                                                 "line, 0: their mean)")
        form.addRow("Points at each end:", self.spin_percent)
        form.addRow("Polynomial order:", self.spin_end_order)
        self.spin_percent.valueChanged.connect(self._changed)
        self.spin_end_order.valueChanged.connect(self._changed)
        return widget

    def _straight_options(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(widget)
        self.radio_straight_ends = QtWidgets.QRadioButton("Through the ends of the range")
        self.radio_straight_points = QtWidgets.QRadioButton("Through the curve at two X values")
        self.radio_straight_ends.setChecked(True)
        form.addRow(self.radio_straight_ends)
        form.addRow(self.radio_straight_points)
        low, high = self.x_extent
        self.field_x1 = NumberField(self.x_factor, low + 0.1 * (high - low))
        self.field_x2 = NumberField(self.x_factor, high - 0.1 * (high - low))
        form.addRow(self._x_label("X1"), self.field_x1)
        form.addRow(self._x_label("X2"), self.field_x2)
        self.spin_straight_points = _spin(1, 1000, 1, tip="The curve's value at each end: the mean of this many points")
        form.addRow("Points averaged:", self.spin_straight_points)
        for widget_ in (self.radio_straight_ends, self.radio_straight_points):
            widget_.toggled.connect(self._changed)
        for field in (self.field_x1, self.field_x2):
            field.edited.connect(lambda _v: (self.radio_straight_points.setChecked(True), self._changed()))
        self.spin_straight_points.valueChanged.connect(self._changed)
        return widget

    def _als_options(self) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(widget)
        self.spin_smoothness = _spin(0.0, 14.0, 5.0, decimals=1, step=0.5,
                                     tip="log10 λ: how stiff the baseline is (higher: smoother; more points need more)")
        self.spin_asymmetry = _spin(0.0001, 0.5, 0.01, decimals=4, step=0.005,
                                    tip="Weight p of the points on the peak side (small: the baseline keeps to the "
                                        "other side of the curve)")
        self.spin_iterations = _spin(1, 100, 10, tip="Times the weights are found again")
        self.check_als_above = QtWidgets.QCheckBox("Over the curve (for dips)")
        self.check_als_above.setToolTip("The baseline along the top of the curve instead of its bottom")
        form.addRow("Smoothness (log10 λ):", self.spin_smoothness)
        form.addRow("Asymmetry factor (p):", self.spin_asymmetry)
        form.addRow("Iterations:", self.spin_iterations)
        form.addRow(self.check_als_above)
        for spin in (self.spin_smoothness, self.spin_asymmetry, self.spin_iterations):
            spin.valueChanged.connect(self._changed)
        self.check_als_above.toggled.connect(self._changed)
        return widget

    def _polynomial_options(self, value) -> QtWidgets.QWidget:
        widget = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(widget)
        self.spin_order = _spin(0, 9, value("order", 3, int), tip="Order of the polynomial fitted to the curve "
                                                                    "outside the excluded range")
        form.addRow("Polynomial order:", self.spin_order)
        self.check_exclude = QtWidgets.QCheckBox("Leave out a range (red band on the graph)")
        self.check_exclude.setChecked(True)
        self.check_exclude.setToolTip("The points inside it are not fitted: e.g. the gap and coherence peaks of a "
                                      "superconductor, so that the polynomial follows the normal-state background")
        form.addRow(self.check_exclude)
        ends = QtWidgets.QGridLayout()
        ends.addWidget(QtWidgets.QLabel(self._x_label("From")), 0, 0)
        ends.addWidget(self.exclude.field_from, 0, 1)
        ends.addWidget(QtWidgets.QLabel(self._x_label("To")), 1, 0)
        ends.addWidget(self.exclude.field_to, 1, 1)
        symmetric = QtWidgets.QPushButton("Symmetric about 0")
        symmetric.setToolTip("From −a to +a (a: the larger of its ends)")
        symmetric.clicked.connect(lambda: self.exclude.set_values(-max(abs(v) for v in self.exclude.values()),
                                                                  max(abs(v) for v in self.exclude.values())))
        ends.addWidget(symmetric, 0, 2)
        form.addRow(ends)
        note = QtWidgets.QLabel("Superconducting gap: leave out the gap with its coherence peaks, then Divide "
                                "(Baseline Treatment): the background becomes 1 on both sides of zero bias.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #555;")
        form.addRow(note)
        self.spin_order.valueChanged.connect(self._changed)
        self.check_exclude.toggled.connect(self._mode_changed)
        return widget

    def _none_options(self) -> QtWidgets.QWidget:
        label = QtWidgets.QLabel("No baseline: the curve as it is (the peaks measured from Y = 0).")
        label.setWordWrap(True)
        return label

    def _treatment_page(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        box = QtWidgets.QGroupBox("Baseline Treatment")
        form = QtWidgets.QVBoxLayout(box)
        self.treatment_buttons: dict[str, QtWidgets.QRadioButton] = {}
        for key, text in TREATMENTS.items():
            button = QtWidgets.QRadioButton(text)
            form.addWidget(button)
            button.toggled.connect(self._changed)
            self.treatment_buttons[key] = button
        self.treatment_buttons["divide"].setToolTip("The curve divided by its baseline: the background becomes 1 (e.g. "
                                                    "dI/dV normalised by the normal-state conductance)")
        self.treatment_buttons.get(value("treatment", "subtract"), self.treatment_buttons["subtract"]).setChecked(True)
        layout.addWidget(box)
        adjust = QtWidgets.QGroupBox("Adjust the baseline")
        grid = QtWidgets.QGridLayout(adjust)
        self.check_smooth_baseline = QtWidgets.QCheckBox("Smooth it: adjacent averaging of")
        self.spin_smooth_baseline = _spin(3, 10001, 5, step=2, suffix=" points")
        grid.addWidget(self.check_smooth_baseline, 0, 0)
        grid.addWidget(self.spin_smooth_baseline, 0, 1)
        grid.addWidget(QtWidgets.QLabel(f"Shift it by{f' ({self.y_shown})' if self.y_shown else ''}:"), 1, 0)
        self.field_offset = NumberField(self.y_factor, 0.0)
        self.field_offset.setToolTip("Added to the baseline (e.g. to put it under the noise)")
        grid.addWidget(self.field_offset, 1, 1)
        self.check_show_baseline = QtWidgets.QCheckBox("Show the baseline on the window's graph")
        self.check_show_baseline.setChecked(True)
        grid.addWidget(self.check_show_baseline, 2, 0, 1, 2)
        layout.addWidget(adjust)
        layout.addStretch(1)
        self.check_smooth_baseline.toggled.connect(self._changed)
        self.spin_smooth_baseline.valueChanged.connect(self._changed)
        self.field_offset.edited.connect(lambda _v: self._changed())
        self.check_show_baseline.toggled.connect(self._draw_source)
        return page

    def _find_page(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QFormLayout()
        self.combo_direction = QtWidgets.QComboBox()
        for key, text in PEAK_DIRECTIONS.items():
            self.combo_direction.addItem(text, key)
        self.combo_direction.setCurrentIndex(max(self.combo_direction.findData(value("direction", "both")), 0))
        self.combo_method = QtWidgets.QComboBox()
        for key, text in PEAK_METHODS.items():
            self.combo_method.addItem(text, key)
        self.combo_method.setCurrentIndex(max(self.combo_method.findData(value("method", "local")), 0))
        self.combo_method.setToolTip("Local Maximum: higher than its neighbours; Window Search: the highest of the "
                                     "points around; 1st Derivative: where the slope turns; 2nd Derivative: where the "
                                     "curve bends most (also shoulders: hidden peaks)")
        self.spin_window = _spin(1, 1000, 5, tip="Window Search: the points each side a peak must be the highest of")
        method = QtWidgets.QHBoxLayout()
        method.addWidget(self.combo_method, 1)
        method.addWidget(QtWidgets.QLabel("± points"))
        method.addWidget(self.spin_window)
        form.addRow("Direction:", self.combo_direction)
        form.addRow("Method:", method)
        self.spin_smooth = _spin(0, 1001, value("smooth", 0, int), step=2,
                                 tip="Savitzky–Golay smoothing of this many points before searching (0: none); the "
                                     "peaks are then placed on the curve itself")
        form.addRow("Smoothing (points):", self.spin_smooth)
        filters = QtWidgets.QGroupBox("Filtering")
        grid = QtWidgets.QFormLayout(filters)
        self.spin_height = _spin(0.0, 100.0, value("min_height", 0.0, float), decimals=1, suffix=" %",
                                 tip="Minimum height above the baseline: a share of the highest (0: no limit)")
        self.spin_prominence = _spin(0.0, 100.0, value("min_prominence", 5.0, float), decimals=2, step=0.5,
                                     suffix=" %", tip="Minimum prominence (how far it stands out of the curve around "
                                                      "it): a share of the range of the curve — raise it to leave "
                                                      "out the noise")
        self.field_distance = NumberField(self.x_factor, 0.0)
        self.field_distance.setToolTip("Minimum distance between two peaks (the less prominent one left out; 0: no "
                                       "limit)")
        self.spin_count = _spin(0, 1000, value("max_peaks", 0, int),
                                tip="Keep the most prominent peaks only (0: all)")
        self.check_refine = QtWidgets.QCheckBox("Centre from a parabola through the top 3 points")
        self.check_refine.setChecked(True)
        self.check_refine.setToolTip("The centre and height between the measured points (finer than the step)")
        grid.addRow("Min. height:", self.spin_height)
        grid.addRow("Min. prominence:", self.spin_prominence)
        grid.addRow(self._x_label("Min. distance"), self.field_distance)
        grid.addRow("Number of peaks:", self.spin_count)
        grid.addRow(self.check_refine)
        layout.addLayout(form)
        layout.addWidget(filters)
        modify = QtWidgets.QHBoxLayout()
        self.btn_find = QtWidgets.QPushButton("Find")
        self.btn_find.setToolTip("Find the peaks now (Recalculate: Manual)")
        self.btn_add_peak = QtWidgets.QPushButton("Add")
        self.btn_add_peak.setToolTip("Then click a graph (the window's or the preview): a peak or dip at the "
                                     "extremum next to the click (Esc: stop)")
        self.btn_remove_peak = QtWidgets.QPushButton("Remove")
        self.btn_remove_peak.setToolTip("Then click a peak or dip to leave it out (Esc: stop)")
        for button in (self.btn_add_peak, self.btn_remove_peak):
            button.setCheckable(True)
        self.btn_reset_peaks = QtWidgets.QPushButton("Undo changes")
        self.btn_reset_peaks.setToolTip("Forget the peaks added and removed by hand")
        for button in (self.btn_find, self.btn_add_peak, self.btn_remove_peak, self.btn_reset_peaks):
            modify.addWidget(button)
        layout.addLayout(modify)
        self.table_peaks = results_table()
        self.table_peaks.setMinimumHeight(130)
        layout.addWidget(self.table_peaks, 1)
        self.label_gap = QtWidgets.QLabel()
        self.label_gap.setWordWrap(True)
        self.label_gap.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_gap.setStyleSheet("QLabel { background: #eef4ff; border: 1px solid #b8c8e8; padding: 3px; }")
        layout.addWidget(self.label_gap)
        copy = QtWidgets.QPushButton("Copy table")
        copy.clicked.connect(self.copy_table)
        layout.addWidget(copy, 0, QtCore.Qt.AlignmentFlag.AlignRight)
        for widget in (self.combo_direction, self.combo_method):
            widget.currentIndexChanged.connect(self._changed)
        self.combo_method.currentIndexChanged.connect(self._update_enabled)
        for spin in (self.spin_window, self.spin_smooth, self.spin_height, self.spin_prominence, self.spin_count):
            spin.valueChanged.connect(self._changed)
        self.field_distance.edited.connect(lambda _v: self._changed())
        self.check_refine.toggled.connect(self._changed)
        self.btn_find.clicked.connect(self.compute)
        self.btn_add_peak.toggled.connect(lambda on: self.set_click_mode("add_peak" if on else None))
        self.btn_remove_peak.toggled.connect(lambda on: self.set_click_mode("remove_peak" if on else None))
        self.btn_reset_peaks.clicked.connect(self._reset_peaks)
        return page

    def _integrate_page(self, value) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        form = QtWidgets.QFormLayout()
        self.combo_limits = QtWidgets.QComboBox()
        for key, text in INTEGRATION_LIMITS.items():
            self.combo_limits.addItem(text, key)
        self.combo_limits.setCurrentIndex(max(self.combo_limits.findData(value("limits", "baseline")), 0))
        self.spin_factor = _spin(0.1, 20.0, 1.0, decimals=2, step=0.25, tip="Half widths each side of the centre")
        form.addRow("Limits:", self.combo_limits)
        form.addRow("Half widths:", self.spin_factor)
        layout.addLayout(form)
        self.table_areas = results_table()
        layout.addWidget(self.table_areas, 1)
        self.label_total = QtWidgets.QLabel()
        layout.addWidget(self.label_total)
        copy = QtWidgets.QPushButton("Copy table")
        copy.clicked.connect(self.copy_table)
        layout.addWidget(copy, 0, QtCore.Qt.AlignmentFlag.AlignRight)
        self.combo_limits.currentIndexChanged.connect(self._update_enabled)
        self.combo_limits.currentIndexChanged.connect(self._changed)
        self.spin_factor.valueChanged.connect(self._changed)
        return page

    def _finish_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        box = QtWidgets.QGroupBox("Create")
        inner = QtWidgets.QVBoxLayout(box)
        self.check_out_treated = QtWidgets.QCheckBox("A window of the treated curve (baseline subtracted / divided)")
        self.check_out_both = QtWidgets.QCheckBox("A window of the curve with its baseline")
        self.check_out_baseline = QtWidgets.QCheckBox("A window of the baseline alone")
        self.check_labels = QtWidgets.QCheckBox("Label the peaks (numbers) in the treated curve's window")
        self.check_labels.setToolTip("Texts on the graph (Curve drawn settings: drag them, double-click: edit)")
        self.check_copy = QtWidgets.QCheckBox("Copy the table of peaks to the clipboard")
        self.check_table = QtWidgets.QCheckBox("Show the table of peaks")
        for check in (self.check_out_treated, self.check_out_both, self.check_out_baseline, self.check_labels,
                      self.check_copy, self.check_table):
            inner.addWidget(check)
        layout.addWidget(box)
        self.label_finish = QtWidgets.QLabel()
        self.label_finish.setWordWrap(True)
        self.label_finish.setStyleSheet("color: #444;")
        layout.addWidget(self.label_finish)
        layout.addStretch(1)
        return page

    # ================================================================ navigation
    def goal(self) -> str:
        return next((key for key, button in self.goal_buttons.items() if button.isChecked()), "find")

    def page_keys(self) -> list[str]:
        return GOALS[self.goal()][2]

    def go_to(self, index: int) -> None:
        keys = self.page_keys()
        self.page_index = max(0, min(int(index), len(keys) - 1))
        key = keys[self.page_index]
        name, title, description, _kind = PAGES[key]
        self.stack.setCurrentWidget(self.page_widgets[key])
        self.edit_page.setText(name)
        self.label_page.setText(description)
        self.page_map.set_pages([(f"Goal - {GOALS[self.goal()][0]}" if k == "goal" else PAGES[k][1], PAGES[k][3])
                                 for k in keys], self.page_index)
        self.btn_prev.setEnabled(self.page_index > 0)
        self.btn_next.setEnabled(self.page_index < len(keys) - 1)
        if key not in ("find_peaks",) and self.click_mode in ("add_peak", "remove_peak"):
            self.set_click_mode(None)
        if key != "baseline_mode" and self.click_mode in ("add_anchor", "remove_anchor"):
            self.set_click_mode(None)
        if key == "finish":
            self._describe_finish()

    def _goal_changed(self) -> None:
        goal = self.goal()
        self.label_subtitle.setText(GOALS[goal][1])
        peaks = goal in ("find", "integrate")
        self.check_out_treated.setChecked(goal != "baseline")
        self.check_out_both.setChecked(goal == "baseline")
        self.check_out_baseline.setChecked(False)
        self.check_labels.setChecked(peaks)
        self.check_copy.setChecked(False)
        self.check_table.setChecked(peaks)
        for check in (self.check_labels, self.check_copy, self.check_table):
            check.setEnabled(peaks)
        self.go_to(0)
        self._changed()

    def _mode_changed(self, *_args) -> None:
        mode = self.mode()
        self.mode_stack.setCurrentIndex(self.mode_pages[mode])
        self.exclude.set_visible(mode == "polynomial" and self.check_exclude.isChecked())
        if mode == "user" and not self.anchors:
            self.find_anchor_points()
        self._show_anchors()
        if mode != "user" and self.click_mode in ("add_anchor", "remove_anchor"):
            self.set_click_mode(None)
        self.treatment_buttons["divide"].setEnabled(mode != "none")
        if mode == "none" and self.treatment_buttons["divide"].isChecked():  # (nothing to divide by)
            self._divide_before = True
            self.treatment_buttons["subtract"].setChecked(True)
        elif mode != "none" and getattr(self, "_divide_before", False):
            self._divide_before = False
            self.treatment_buttons["divide"].setChecked(True)
        if mode == "dataset":
            self._fill_sources()
        self._update_enabled()
        self._changed()

    def _update_enabled(self, *_args) -> None:
        self.spin_window.setEnabled(self.combo_method.currentData() == "window")
        self.spin_factor.setEnabled(self.combo_limits.currentData() == "width")
        self.spin_anchor_order.setEnabled(self.combo_connect.currentData() == "fit")

    def _describe_finish(self) -> None:
        curves = len(self.curves) if self.radio_every.isChecked() else 1
        self.label_finish.setText(f"Goal: {GOALS[self.goal()][0]} — {self.describe_baseline()}.  Applied to "
                                  f"{'every curve plotted (' + str(curves) + ')' if curves > 1 else 'this curve'}.")

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if event.key() == QtCore.Qt.Key.Key_Escape and self.click_mode is not None:
            self.set_click_mode(None)
            return
        super().keyPressEvent(event)

    # ================================================================== settings
    def mode(self) -> str:
        return self.combo_mode.currentData() or "constant"

    def treatment(self) -> str:
        return next((key for key, button in self.treatment_buttons.items() if button.isChecked()), "subtract")

    def baseline_settings(self) -> BaselineSettings:
        """The baseline as the pages say."""
        mode = self.mode()
        settings = BaselineSettings(mode=mode, treatment=self.treatment() if mode != "none" else "subtract")
        settings.constant = next((k for k, b in self.constant_buttons.items() if b.isChecked()), "minimum")
        settings.value = self.field_constant.value()
        if self.radio_straight_points.isChecked():
            settings.x1, settings.x2 = self.field_x1.value(), self.field_x2.value()
        settings.end_points = self.spin_straight_points.value()
        settings.percent, settings.end_order = self.spin_percent.value(), self.spin_end_order.value()
        settings.order = self.spin_order.value()
        settings.exclude = self.exclude.values() if self.check_exclude.isChecked() else None
        settings.anchors = list(self.anchors)
        settings.connect, settings.anchor_order = self.combo_connect.currentData(), self.spin_anchor_order.value()
        settings.snap = self.check_snap.isChecked()
        if mode == "dataset":
            index = self.combo_source.currentIndex()
            if not 0 <= index < len(self._source_list):
                raise ValueError("Use Existing Dataset: open a window with the curve to use as the baseline, then "
                                 "Refresh")
            _label, x, y, _unit = self._source_list[index]
            settings.reference = (np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        settings.smoothness, settings.asymmetry = self.spin_smoothness.value(), self.spin_asymmetry.value()
        settings.iterations, settings.above = self.spin_iterations.value(), self.check_als_above.isChecked()
        settings.shirley_points = self.spin_shirley_points.value()
        settings.smooth = self.spin_smooth_baseline.value() if self.check_smooth_baseline.isChecked() else 0
        settings.offset = self.field_offset.value()
        return settings

    def peak_settings(self) -> PeakSettings:
        return PeakSettings(direction=self.combo_direction.currentData(), method=self.combo_method.currentData(),
                            smooth=self.spin_smooth.value(), window=self.spin_window.value(),
                            min_height=self.spin_height.value(), min_prominence=self.spin_prominence.value(),
                            min_distance=self.field_distance.value(), max_peaks=self.spin_count.value(),
                            refine=self.check_refine.isChecked())

    def describe_baseline(self) -> str:
        """E.g. "Baseline: Polynomial (exclude a range), order 3, without −1.5 mV … 1.5 mV; divided"."""
        try:
            s = self.baseline_settings()
        except ValueError:
            return f"Baseline: {BASELINE_MODES[self.mode()]}"
        unit = self.x_unit
        details = {"constant": lambda: (f"Y = {CONSTANTS[s.constant].lower()}" if s.constant != "value"
                                        else f"Y = {number(s.value)}"),
                   "user": lambda: f"{len(s.anchors)} anchor points, {CONNECTIONS[s.connect]}"
                                   + (", snapped" if s.snap else ""),
                   "dataset": lambda: f"the curve {self.combo_source.currentText()}",
                   "shirley": lambda: f"{s.shirley_points} points at each end",
                   "end_points": lambda: f"{s.percent:g} % of the points at each end, order {s.end_order}",
                   "straight": lambda: ("through the ends" if s.x1 is None else
                                        f"through {format_quantity(s.x1, unit, 5)} and "
                                        f"{format_quantity(s.x2, unit, 5)}"),
                   "als": lambda: f"log10 λ = {s.smoothness:g}, p = {s.asymmetry:g}, {s.iterations} iterations"
                                  + (", over the curve" if s.above else ""),
                   "polynomial": lambda: f"order {s.order}" + (
                       f", without {format_quantity(s.exclude[0], unit, 5)} … {format_quantity(s.exclude[1], unit, 5)}"
                       if s.exclude else ""),
                   "none": lambda: ""}[s.mode]()
        text = f"Baseline: {BASELINE_MODES[s.mode]}" + (f", {details}" if details else "")
        if s.mode != "none":
            text += "; " + ("divided by it" if s.treatment == "divide" else "subtracted")
            if s.smooth:
                text += f"; smoothed ({s.smooth} points)"
            if s.offset:
                text += f"; shifted by {format_quantity(s.offset, self._curve()[3], 5)}"
        return text

    # =================================================================== reactions
    def _changed(self, *_args) -> None:
        if self.combo_recalculate.currentIndex() == 0:
            self._timer.start()

    def _scale_changed(self, *_args) -> None:
        self.range.place()
        self.exclude.place()
        self._show_anchors()
        self.compute()

    def _whole_curve(self) -> None:
        _name, x, y, _unit = self._curve()
        x, y = sorted_range(x, y)
        if x.size:
            self.range.set_values(float(x[0]), float(x[-1]))

    def _zoomed_view(self) -> None:
        log_x, _ = log_axes(self.plot)
        (x0, x1), _ = self.plot.getPlotItem().vb.viewRange()
        self.range.set_values(from_view(x0, log_x), from_view(x1, log_x))

    def _fill_sources(self) -> None:
        current = self.combo_source.currentText()
        self._source_list = [s for s in self.sources()]
        self.combo_source.blockSignals(True)
        self.combo_source.clear()
        self.combo_source.addItems([s[0] for s in self._source_list])
        index = self.combo_source.findText(current)
        self.combo_source.setCurrentIndex(index if index >= 0 else 0)  # (the other windows' curves come first)
        self.combo_source.blockSignals(False)

    def _reset_peaks(self) -> None:
        self.added, self.removed = [], []
        self._changed()

    # ===================================================================== anchors
    def find_anchor_points(self) -> None:
        _name, x, y, _unit = self._curve()
        x, y = sorted_range(x, y, *self.range.values())
        self.set_anchors(find_anchors(x, y, self.spin_anchors.value(), self.check_anchors_above.isChecked()))

    def set_anchors(self, anchors: list[tuple[float, float]]) -> None:
        self.anchors = sorted((float(a), float(b)) for a, b in anchors)
        self._show_anchors()
        self._changed()

    def _show_anchors(self) -> None:
        """The anchor points as draggable marks on the window's graph (User Defined only) and in the table."""
        try:
            box = self.plot.getPlotItem().vb
            for item in self.anchor_items.values():
                if item.scene() is not None:
                    box.removeItem(item)
        except RuntimeError:  # (the window was closed)
            return
        self.anchor_items = {}
        if self.mode() == "user":
            log_x, log_y = log_axes(self.plot)
            for k, (a, b) in enumerate(self.anchors):
                vx, vy = to_view([a], log_x)[0], to_view([b], log_y)[0]
                if not (math.isfinite(vx) and math.isfinite(vy)):
                    continue
                target = pg.TargetItem(pos=(vx, vy), size=11, symbol="o", pen=pg.mkPen(ANCHOR_COLOUR, width=2),
                                       brush=pg.mkBrush(*ANCHOR_COLOUR, 90), hoverPen=pg.mkPen((0, 0, 0), width=2))
                target.setZValue(32)
                target.setToolTip("Anchor point: drag it")
                target.sigPositionChanged.connect(lambda item, i=k: self._anchor_moved(i, item, final=False))
                target.sigPositionChangeFinished.connect(lambda item, i=k: self._anchor_moved(i, item, final=True))
                box.addItem(target, ignoreBounds=True)
                self.anchor_items[k] = target
        self._fill_anchor_table()

    def _fill_anchor_table(self) -> None:
        rows = [[number(a / self.x_factor, 6), number(b / self.y_factor, 6)] for a, b in self.anchors] \
            if self.mode() == "user" else []
        fill_table(self.table_anchors, [self._x_label("X").rstrip(":"),
                                        f"Y ({self.y_shown})" if self.y_shown else "Y"], rows)

    def _anchor_moved(self, index: int, item, final: bool) -> None:
        if index >= len(self.anchors):
            return
        log_x, log_y = log_axes(self.plot)
        position = item.pos()
        a, b = from_view(position.x(), log_x), from_view(position.y(), log_y)
        if final and self.check_snap.isChecked():
            _name, x, y, _unit = self._curve()
            snapped = snapped_anchors(*sorted_range(x, y), [(a, b)])
            if snapped:
                a, b = snapped[0]
        self.anchors[index] = (a, b)
        self._dragging = None if final else index
        if final:  # (the marks drawn again once the drag has ended: not inside its own handler)
            self.anchors.sort()
            QtCore.QTimer.singleShot(0, self._show_anchors)
        self._changed()

    def _resnap_anchors(self) -> None:
        """Snap to spectrum: the anchors follow the curve (another curve chosen, the window's curves drawn again)."""
        if self.mode() != "user" or not self.check_snap.isChecked() or self._dragging is not None:
            return
        _name, x, y, _unit = self._curve()
        x, y = sorted_range(x, y)
        if not x.size:
            return
        log_x, log_y = log_axes(self.plot)
        moved = False
        for k, (a, b) in enumerate(self.anchors):
            if x[0] <= a <= x[-1]:
                value = float(np.interp(a, x, y))
                if value != b:
                    self.anchors[k], moved = (a, value), True
                    item = self.anchor_items.get(k)
                    if item is not None:
                        item.blockSignals(True)
                        item.setPos(float(to_view([a], log_x)[0]), float(to_view([value], log_y)[0]))
                        item.blockSignals(False)
        if moved:
            self._fill_anchor_table()

    def _snap_changed(self, on: bool) -> None:
        if on:
            _name, x, y, _unit = self._curve()
            x, y = sorted_range(x, y)
            self.anchors = [p if not (x.size and x[0] <= p[0] <= x[-1]) else snapped_anchors(x, y, [p])[0]
                            for p in self.anchors]
            self._show_anchors()
        self._changed()

    # =============================================================== mouse clicks
    def set_click_mode(self, mode: str | None) -> None:
        """What a click on the graphs does: add / remove an anchor point or a peak (None: nothing)."""
        self.click_mode = mode
        for button, key in ((self.btn_add_anchor, "add_anchor"), (self.btn_remove_anchor, "remove_anchor"),
                            (self.btn_add_peak, "add_peak"), (self.btn_remove_peak, "remove_peak")):
            button.blockSignals(True)
            button.setChecked(mode == key)
            button.blockSignals(False)
        for graph in (self.plot, self.preview):
            try:
                if mode is None:
                    graph.viewport().unsetCursor()
                else:
                    graph.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
            except RuntimeError:
                pass
        if mode is not None:
            self.status.emit({"add_anchor": "Click the window's graph: an anchor point there (Esc: stop)",
                              "remove_anchor": "Click an anchor point to remove it (Esc: stop)",
                              "add_peak": "Click a graph next to a peak or dip to add it (Esc: stop)",
                              "remove_peak": "Click a peak or dip to leave it out (Esc: stop)"}[mode])

    def _graph_clicked(self, graph, event) -> None:
        if self.click_mode is None or event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        box = graph.getPlotItem().vb
        if not box.sceneBoundingRect().contains(event.scenePos()):
            return
        point = box.mapSceneToView(event.scenePos())
        log_x, log_y = log_axes(graph) if graph is self.plot else (False, False)
        x, y = from_view(point.x(), log_x), from_view(point.y(), log_y)
        if self.click_mode in ("add_anchor", "remove_anchor"):
            if graph is not self.plot:
                return
            if self.click_mode == "add_anchor":
                if self.check_snap.isChecked():
                    _name, cx, cy, _unit = self._curve()
                    snapped = snapped_anchors(*sorted_range(cx, cy), [(x, y)])
                    if snapped:
                        x, y = snapped[0]
                self.set_anchors([*self.anchors, (x, y)])
            else:
                index = self._nearest_mark(graph, event.scenePos(), [(a, b) for a, b in self.anchors], log_x, log_y)
                if index is not None:
                    self.set_anchors([p for k, p in enumerate(self.anchors) if k != index])
            event.accept()
            return
        if self.result is None:
            return
        if self.click_mode == "add_peak":
            self._add_peak(x, y if graph is self.preview else None)
        else:
            marks = [(p.x, p.value if graph is self.preview else self._source_value(p.x)) for p in self.result.peaks]
            index = self._nearest_mark(graph, event.scenePos(), marks, log_x, log_y)
            if index is not None:
                peak = self.result.peaks[index]
                self.added = [(a, s) for a, s in self.added if abs(a - peak.x) > self._tolerance()]
                if not peak.manual:
                    self.removed.append(peak.x)
                self.compute()
        event.accept()

    @staticmethod
    def _nearest_mark(graph, scene_position, marks: list[tuple[float, float]], log_x: bool, log_y: bool) -> int | None:
        """The mark (x, y in data units) nearest on the screen to the click, if within :data:`CLICK_DISTANCE`."""
        box = graph.getPlotItem().vb
        best, distance = None, CLICK_DISTANCE
        for k, (a, b) in enumerate(marks):
            vx, vy = to_view([a], log_x)[0], to_view([b], log_y)[0]
            if not (math.isfinite(vx) and math.isfinite(vy)):
                continue
            at = box.mapViewToScene(QtCore.QPointF(vx, vy))
            d = math.hypot(at.x() - scene_position.x(), at.y() - scene_position.y())
            if d < distance:
                best, distance = k, d
        return best

    def _tolerance(self) -> float:
        """x distance under which two peaks are the same one."""
        xs = self.result.finite[0] if self.result is not None else np.array([])
        return 2.0 * float(np.median(np.diff(xs))) if xs.size > 1 else 0.0

    def _source_value(self, x0: float) -> float:
        """The original curve at x0 (the marks on the window's graph)."""
        if self.result is None or self.result.x.size < 2:
            return math.nan
        return float(np.interp(x0, self.result.x, self.result.y))

    def _add_peak(self, x0: float, y0: float | None) -> None:
        xs, ts = self.result.finite
        if xs.size < 3:
            return
        reference = self.result.reference
        direction = self.combo_direction.currentData()
        i = int(np.argmin(np.abs(xs - x0)))
        if direction == "positive":
            sign = 1
        elif direction == "negative":
            sign = -1
        else:  # both: a click above the curve's level → a peak, below → a dip
            level = ts[i] if y0 is None else y0
            sign = 1 if level >= reference else -1
        self.added.append((float(xs[i]), sign))
        self.removed = [r for r in self.removed if abs(r - xs[i]) > self._tolerance()]
        self.compute()

    # ===================================================================== compute
    def _curve(self) -> tuple[str, np.ndarray, np.ndarray, str]:
        return self.curves[max(self.combo_curve.currentIndex(), 0)]

    def _refresh_curves(self) -> None:
        try:
            curves = self.window.plotted_curves(self.plot)
        except RuntimeError:  # (the window was closed)
            return
        if not curves:
            return
        names = [c[0] for c in curves]
        if names != [c[0] for c in self.curves]:
            current = self.combo_curve.currentText()
            self.combo_curve.blockSignals(True)
            self.combo_curve.clear()
            self.combo_curve.addItems(names)
            self.combo_curve.setCurrentIndex(names.index(current) if current in names else 0)
            self.combo_curve.blockSignals(False)
        self.curves = curves

    def analyse(self, name: str, x, y, unit: str, manual: bool = True) -> Analysis:
        """A curve analysed with the settings of the pages (``manual``: with the peaks added / removed by hand)."""
        x, y = sorted_range(x, y, *self.range.values())
        if x.size < 3:
            raise ValueError("Too few points in the range (at least 3)")
        settings = self.baseline_settings()
        line = baseline(x, y, settings)
        treated = treat(y, line, settings.treatment)
        reference = reference_level(settings.treatment, settings.mode)
        result = Analysis(name=name, unit=unit, x=x, y=y, baseline=line, treated=treated, reference=reference,
                          peaks=[], settings=settings)
        if self.goal() in ("find", "integrate"):
            xs, ts = result.finite
            peaks = find_peaks(xs, ts, self.peak_settings(), reference)
            if manual and xs.size > 2:
                tolerance = 2.0 * float(np.median(np.diff(xs)))
                peaks = [p for p in peaks if not any(abs(p.x - r) <= tolerance for r in self.removed)]
                for a, sign in self.added:
                    if not xs[0] <= a <= xs[-1] or any(abs(p.x - a) <= tolerance and p.sign == sign for p in peaks):
                        continue
                    i = int(np.argmin(np.abs(xs - a)))
                    lo, hi = max(0, i - 3), min(xs.size, i + 4)  # (the extremum next to the click)
                    i = lo + int(np.argmax(sign * ts[lo:hi]))
                    peaks.append(peak_at(xs, ts, i, sign, reference, self.check_refine.isChecked(), manual=True))
                peaks.sort(key=lambda p: p.x)
            if self.goal() == "integrate":
                peaks = integrate_peaks(xs, ts, peaks, reference, self.combo_limits.currentData(),
                                        self.spin_factor.value())
            result.peaks = peaks
        return result

    def compute(self) -> None:
        """Find the baseline (and the peaks) of the curve, draw them and fill the tables."""
        self._timer.stop()
        self._refresh_curves()
        self._resnap_anchors()
        name, x, y, unit = self._curve()
        try:
            self.result = self.analyse(name, x, y, unit)
        except ValueError as exc:
            self.result = None
            self.label_message.setText(f"<span style='color:#b00000'>{exc}</span>")
            self.label_constant.clear()
            self._draw_source()
            self._draw_preview()
            return
        settings = self.result.settings
        self.label_constant.setText(f"Y = {format_quantity(constant_baseline(self.result.y, settings.constant, settings.value), unit, 6)}"
                                    if settings.mode == "constant" else "")
        peaks = self.result.peaks
        dips = sum(1 for p in peaks if p.sign < 0)
        message = f"{self.result.x.size} points in the range"
        if self.goal() in ("find", "integrate"):
            message += f"; {len(peaks) - dips} peak(s), {dips} dip(s) found"
        self.label_message.setText(message)
        self._draw_source()
        self._draw_preview()
        self._fill_tables()
        if self.page_keys()[self.page_index] == "finish":
            self._describe_finish()

    # ===================================================================== drawing
    def _draw_source(self, *_args) -> None:
        """The baseline and the peaks on the window's graph."""
        result = self.result
        log_x, log_y = log_axes(self.plot)
        if result is None or not self.check_show_baseline.isChecked() or result.settings.mode == "none":
            self.baseline_item.setData([], [])
        else:
            colour = standing_out(self.plot, max(self.combo_curve.currentIndex(), 0))
            self.baseline_item.setPen(pg.mkPen(colour, width=2, style=QtCore.Qt.PenStyle.DashLine))
            self.baseline_item.setData(to_view(result.x, log_x), to_view(result.baseline, log_y))
        spots = []
        for peak in (result.peaks if result is not None else []):
            vx, vy = to_view([peak.x], log_x)[0], to_view([self._source_value(peak.x)], log_y)[0]
            if math.isfinite(vx) and math.isfinite(vy):
                colour = PEAK_COLOUR if peak.sign > 0 else DIP_COLOUR
                spots.append({"pos": (vx, vy), "symbol": "t" if peak.sign > 0 else "t1",
                              "pen": pg.mkPen((0, 0, 0), width=1), "brush": pg.mkBrush(*colour)})
        self.peak_marks.setData(spots)

    def _draw_preview(self) -> None:
        plot = self.preview
        for item in self._preview_items:
            plot.removeItem(item)
        self._preview_items = []
        result = self.result
        if result is None:
            self.preview_curve.setData([], [])
            self.label_preview.setText("")
            return
        xs, ts = result.finite
        self.preview_curve.setData(xs, ts)
        self.reference_line.setValue(result.reference)
        self.reference_line.setVisible(result.settings.mode != "none" or result.reference != 0)
        divided = result.settings.treatment == "divide" and result.settings.mode != "none"
        set_axis_label(plot.getAxis("bottom"), self.x_name, self.x_unit)
        set_axis_label(plot.getAxis("left"), f"{result.name} ÷ baseline" if divided else
                       (f"{result.name} − baseline" if result.settings.mode != "none" else result.name),
                       "" if divided else result.unit)
        self.label_preview.setText(f"<b>Preview:</b> {result.name} "
                                   + ("divided by its baseline (the baseline: 1)" if divided else
                                      "with its baseline subtracted (the baseline: 0)" if result.settings.mode != "none"
                                      else "(no baseline)"))
        integrate = self.goal() == "integrate"
        for k, peak in enumerate(result.peaks, start=1):
            colour = PEAK_COLOUR if peak.sign > 0 else DIP_COLOUR
            if integrate and math.isfinite(peak.start) and math.isfinite(peak.end) and peak.end > peak.start:
                inside = (xs >= peak.start) & (xs <= peak.end)
                segment_x = np.concatenate([[peak.start], xs[inside], [peak.end]])
                segment_y = np.interp(segment_x, xs, ts)
                area = pg.PlotCurveItem(segment_x, segment_y, pen=None, fillLevel=result.reference,
                                        brush=pg.mkBrush(*colour, 60))
                self._preview_add(area)
            if math.isfinite(peak.fwhm):
                half = result.reference + peak.height / 2
                self._preview_add(pg.PlotCurveItem([peak.half_left, peak.half_right], [half, half],
                                                   pen=pg.mkPen(*colour, width=1.2)))
            mark = pg.ScatterPlotItem([peak.x], [peak.value], size=11, symbol="t" if peak.sign > 0 else "t1",
                                      pen=pg.mkPen((0, 0, 0)), brush=pg.mkBrush(*colour))
            self._preview_add(mark)
            label = pg.TextItem(str(k), color=colour, anchor=(0.5, 1.2) if peak.sign > 0 else (-0.6, 0.9))
            label.setPos(peak.x, peak.value)
            self._preview_add(label)
        plot.getPlotItem().vb.enableAutoRange()

    def _preview_add(self, item) -> None:
        self.preview.addItem(item, ignoreBounds=isinstance(item, pg.TextItem))
        self._preview_items.append(item)

    # ====================================================================== tables
    def _units(self, result: Analysis) -> tuple[float, str]:
        """(factor, unit) the treated values are shown in."""
        if result.settings.treatment == "divide" and result.settings.mode != "none":
            return 1.0, ""
        values = np.abs(result.finite[1])
        return prefixed_unit(float(values.max()) if values.size else 0.0, result.unit)

    def peak_rows(self, results: list[Analysis], full: bool = True) -> tuple[list[str], list[list[str]]]:
        """(header, rows) of the table of peaks of ``results`` (``full``: every column, with the curve)."""
        xu = f" ({self.x_shown})" if self.x_shown else ""
        factor, shown = self._units(results[0]) if results else (1.0, "")
        yu = f" ({shown})" if shown else ""
        area_unit = "·".join(u for u in (self.x_shown, shown) if u)
        au = f" ({area_unit})" if area_unit else ""
        header = (["Curve"] if full else []) + ["#", "Type", f"Centre{xu}", f"Height{yu}", f"FWHM{xu}",
                                                f"Prominence{yu}"]
        if full:
            header += [f"Value{yu}", f"Half left{xu}", f"Half right{xu}"]
        if self.goal() == "integrate":
            header += [f"Start{xu}", f"End{xu}", f"Area{au}", "Area %", f"Centroid{xu}"]
        rows = []
        fx = self.x_factor
        for result in results:
            total = sum(abs(p.area) for p in result.peaks if math.isfinite(p.area))
            for k, peak in enumerate(result.peaks, start=1):
                row = ([result.name] if full else []) + [str(k), peak.kind + (" (added)" if peak.manual else ""),
                                                          number(peak.x / fx), number(peak.height / factor),
                                                          number(peak.fwhm / fx), number(peak.prominence / factor)]
                if full:
                    row += [number(peak.value / factor), number(peak.half_left / fx), number(peak.half_right / fx)]
                if self.goal() == "integrate":
                    share = 100.0 * abs(peak.area) / total if total else math.nan
                    row += [number(peak.start / fx), number(peak.end / fx), number(peak.area / (fx * factor)),
                            number(share, 4), number(peak.centroid / fx)]
                rows.append(row)
        return header, rows

    def gap_text(self, result: Analysis) -> str:
        """Δ from the coherence peaks either side of zero bias, "" without them."""
        xs, ts = result.finite
        gap = gap_estimate(result.peaks, xs, ts)
        if gap is None:
            return ""
        unit = self.x_unit
        text = (f"Peaks either side of 0 (e.g. coherence peaks) at {format_quantity(gap['minus'].x, unit, 5)} and "
                f"{format_quantity(gap['plus'].x, unit, 5)}:  Δ = {format_quantity(gap['delta'], unit, 5)}, "
                f"centre {format_quantity(gap['centre'], unit, 3)}, heights +/− = {number(gap['ratio'], 4)}")
        if "at_centre" in gap and result.settings.treatment == "divide" and result.settings.mode != "none":
            text += f", value at the centre {number(gap['at_centre'], 4)} (of the normal state: 1)"
        return text

    def _fill_tables(self) -> None:
        result = self.result
        results = [result] if result is not None else []
        header, rows = self.peak_rows(results, full=False)
        if self.goal() in ("find", "integrate"):
            fill_table(self.table_peaks, header[:6], [row[:6] for row in rows])
            gap = self.gap_text(result) if result is not None else ""
            self.label_gap.setText(gap)
            self.label_gap.setVisible(bool(gap))
        if self.goal() == "integrate":
            keep = [1, 2, 6, 7, 8, 9, 10, 4]  # type, centre, start, end, area, %, centroid, FWHM
            fill_table(self.table_areas, ["#"] + [header[k] for k in keep], [[row[0]] + [row[k] for k in keep]
                                                                             for row in rows])
            areas = [p.area for p in result.peaks if math.isfinite(p.area)] if result else []
            factor, shown = self._units(result) if result else (1.0, "")
            unit = "·".join(u for u in (self.x_shown, shown) if u)
            self.label_total.setText(f"Total area of the peaks: {number(sum(abs(a) for a in areas) / (self.x_factor * factor))}"
                                     f" {unit}  (peaks {number(sum(a for a in areas if a > 0) / (self.x_factor * factor))},"
                                     f" dips {number(sum(a for a in areas if a < 0) / (self.x_factor * factor))})")

    def table_text(self, results: list[Analysis] | None = None) -> str:
        results = results if results is not None else ([self.result] if self.result is not None else [])
        header, rows = self.peak_rows(results)
        lines = ["\t".join(header)] + ["\t".join(row) for row in rows]
        gaps = [f"{r.name}\t{self.gap_text(r)}" for r in results if self.gap_text(r)]
        return "\n".join(lines + ([""] + gaps if gaps else []))

    def copy_table(self) -> None:
        QtWidgets.QApplication.clipboard().setText(self.table_text())
        self.status.emit("Peak Analyzer: table of peaks copied")

    # ====================================================================== finish
    def finish(self) -> list[SpectrumData]:
        """Create what the Finish page asks for (with the settings of every page), then close."""
        self._refresh_curves()
        chosen = max(self.combo_curve.currentIndex(), 0)
        targets = list(enumerate(self.curves)) if self.radio_every.isChecked() else [(chosen, self.curves[chosen])]
        results, failed = [], []
        for k, (name, x, y, unit) in targets:
            try:
                results.append(self.analyse(name, x, y, unit, manual=k == chosen))
            except ValueError as exc:
                failed.append(f"{name}: {exc}")
        if not results:
            QtWidgets.QMessageBox.warning(self, "Peak Analyzer", "\n".join(failed) or "Nothing to create")
            return []
        datasets = []
        source = self.window.dataset
        info = {"Peak Analyzer of": source.name, "Goal": GOALS[self.goal()][0], "Baseline": self.describe_baseline(),
                "Range": f"{format_quantity(self.range.values()[0], self.x_unit, 6)} … "
                         f"{format_quantity(self.range.values()[1], self.x_unit, 6)}"}
        peaks_wanted = self.goal() in ("find", "integrate")
        if peaks_wanted:
            info.update(self._peak_info(results))
        divided = results[0].settings.treatment == "divide" and results[0].settings.mode != "none"
        if self.check_out_treated.isChecked():
            suffix = "baseline divided" if divided else "baseline subtracted"
            channels = []
            for r in results:
                xs, ts = r.finite
                channels.append(Channel(name=f"{r.name} ({'÷' if divided else '−'} baseline)",
                                        unit="" if divided else r.unit, data=ts, x=xs,
                                        meta={"Signal": r.name, "Baseline": self.describe_baseline()}))
            state = {"shown": [True] * len(channels)}
            if peaks_wanted and self.check_labels.isChecked():
                style = CurveStyle()
                style.annotations = self._labels(results)
                state["curve_styles"] = {"0": style.to_dict()}
            datasets.append((self._dataset(f"{source.name} ({suffix})", channels, info), state))
        if self.check_out_both.isChecked():
            channels, lines = [], {}
            for r in results:
                channels.append(Channel(name=r.name, unit=r.unit, data=r.y, x=r.x, meta={"Signal": r.name}))
                lines[len(channels)] = LineStyle(colour=BASELINE_COLOUR, width=1.5, style="dash")
                channels.append(Channel(name=f"Baseline of {r.name}", unit=r.unit, data=r.baseline, x=r.x,
                                        meta={"Signal": r.name}))
            style = CurveStyle()
            style.lines = lines
            datasets.append((self._dataset(f"{source.name} (with baseline)", channels, info),
                             {"shown": [True] * len(channels), "curve_styles": {"0": style.to_dict()}}))
        if self.check_out_baseline.isChecked():
            channels = [Channel(name=f"Baseline of {r.name}", unit=r.unit, data=r.baseline, x=r.x,
                                meta={"Signal": r.name}) for r in results]
            datasets.append((self._dataset(f"{source.name} (baseline)", channels, info),
                             {"shown": [True] * len(channels)}))
        for dataset, state in datasets:
            self.open_dataset.emit(dataset, state)
        if peaks_wanted and self.check_copy.isChecked():
            QtWidgets.QApplication.clipboard().setText(self.table_text(results))
        if peaks_wanted and self.check_table.isChecked():
            self._show_table(results)
        if failed:
            QtWidgets.QMessageBox.information(self, "Peak Analyzer", "Left out:\n" + "\n".join(failed))
        self.status.emit(f"Peak Analyzer: {len(datasets)} window(s) created")
        self.close()
        return [d for d, _s in datasets]

    def create_preview_window(self) -> SpectrumData | None:
        """*Create window* of the preview (in its corner, shown while the mouse is over it — user's wish): the curve shown
        there, treated by its baseline (subtracted, or divided), its peaks numbered as there, in a window of curves —
        as Finish ▸ the treated curve, for this curve only, the Peak Analyzer staying open."""
        result = self.result
        if result is None:
            QtWidgets.QMessageBox.information(self, "Peak Analyzer", "No curve to put in a window yet")
            return None
        xs, ts = result.finite
        treated = result.settings.mode != "none"
        divided = treated and result.settings.treatment == "divide"
        source = self.window.dataset
        channel = Channel(name=f"{result.name} ({'÷' if divided else '−'} baseline)" if treated else result.name,
                          unit="" if divided else result.unit, data=np.array(ts, dtype=float),
                          x=np.array(xs, dtype=float), meta={"Signal": result.name, "Baseline": self.describe_baseline()})
        info = {"Peak Analyzer of": source.name, "Goal": GOALS[self.goal()][0], "Baseline": self.describe_baseline()}
        state = {"shown": [True]}
        if result.peaks:  # (numbered as in the preview)
            style = CurveStyle()
            style.annotations = self._labels([result])
            state["curve_styles"] = {"0": style.to_dict()}
        suffix = ("baseline divided" if divided else "baseline subtracted") if treated else "Peak Analyzer"
        dataset = self._dataset(f"{source.name} ({suffix})", [channel], info)
        self.open_dataset.emit(dataset, state)
        return dataset

    def _dataset(self, name: str, channels: list[Channel], info: dict) -> SpectrumData:
        source = self.window.dataset
        return SpectrumData(name=name, source_path=source.source_path, source_format="Peak Analyzer",
                            channels=channels, x=Axis(name=self.x_name, unit=self.x_unit,
                                                      values=channels[0].x.copy()),
                            info=dict(info), position=getattr(source, "position", None),
                            frame_position=getattr(source, "frame_position", None))

    def _peak_info(self, results: list[Analysis]) -> dict:
        info = {}
        many = len(results) > 1
        for r in results:
            factor, shown = self._units(r)
            for k, p in enumerate(r.peaks, start=1):
                fwhm = format_quantity(p.fwhm, self.x_unit, 5) if math.isfinite(p.fwhm) else "—"
                text = (f"{p.kind} at {format_quantity(p.x, self.x_unit, 6)}, height {number(p.height / factor, 5)}"
                        f"{(' ' + shown) if shown else ''}, FWHM {fwhm}")
                if math.isfinite(p.area):
                    text += f", area {p.area:.5g}"
                info[f"{r.name}: peak {k}" if many else f"Peak {k}"] = text
            gap = self.gap_text(r)
            if gap:
                info[f"{r.name}: gap" if many else "Gap"] = gap
        return info

    def _labels(self, results: list[Analysis]) -> list[Annotation]:
        """Numbers above the peaks (below the dips) of the treated curves."""
        labels = []
        for r in results:
            xs, ts = r.finite
            if not ts.size:
                continue
            span = float(np.ptp(ts)) or 1.0
            width = float(np.ptp(xs)) or 1.0
            for k, p in enumerate(r.peaks, start=1):
                y = p.value + 0.09 * span if p.sign > 0 else p.value - 0.02 * span
                labels.append(Annotation(kind="text", text=str(k), x=p.x - 0.008 * width, y=y,
                                         colour=PEAK_COLOUR if p.sign > 0 else DIP_COLOUR, size=9.0, bold=True))
        return labels

    def _show_table(self, results: list[Analysis]) -> None:
        dialog = QtWidgets.QDialog(self.parentWidget())
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.setWindowTitle(f"Peaks — {self.window.dataset.name}")
        table = results_table()
        header, rows = self.peak_rows(results)
        fill_table(table, header, rows)
        gaps = [self.gap_text(r) for r in results]
        copy, close = QtWidgets.QPushButton("Copy table"), QtWidgets.QPushButton("Close")
        copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(table_text(table)))
        close.clicked.connect(dialog.close)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(copy)
        buttons.addWidget(close)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(QtWidgets.QLabel(self.describe_baseline()))
        layout.addWidget(table, 1)
        for name, gap in zip((r.name for r in results), gaps):
            if gap:
                label = QtWidgets.QLabel(f"{name}: {gap}" if len(results) > 1 else gap)
                label.setWordWrap(True)
                label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
                layout.addWidget(label)
        layout.addLayout(buttons)
        dialog.resize(980, 380)
        dialog.show()
        self.table_dialog = dialog

    # ===================================================================== closing
    def save_settings(self) -> None:
        if self.store is None:
            return
        for key, value in (("goal", self.goal()), ("mode", self.mode()), ("treatment", self.treatment()),
                           ("direction", self.combo_direction.currentData()),
                           ("method", self.combo_method.currentData()), ("smooth", self.spin_smooth.value()),
                           ("min_height", self.spin_height.value()), ("min_prominence", self.spin_prominence.value()),
                           ("max_peaks", self.spin_count.value()), ("order", self.spin_order.value()),
                           ("limits", self.combo_limits.currentData())):
            self.store.setValue(f"peaks/{key}", value)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if getattr(self, "_closed", False):  # (Cancel / Esc and the close that follows: once)
            super().closeEvent(event)
            return
        self._closed = True
        self.save_settings()
        self._timer.stop()
        self.set_click_mode(None)
        for graph, slot in self._scene_slots:
            try:
                graph.scene().sigMouseClicked.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self._scene_slots = []
        try:
            box = self.plot.getPlotItem().vb
            for item in [*self.anchor_items.values(), self.baseline_item, self.peak_marks]:
                if item.scene() is not None:
                    box.removeItem(item)
            ctrl = self.plot.getPlotItem().ctrl
            for check in (ctrl.logXCheck, ctrl.logYCheck):
                check.toggled.disconnect(self._scale_changed)
        except (RuntimeError, TypeError):  # (the window was closed)
            pass
        self.anchor_items = {}
        self.range.remove()
        self.exclude.remove()
        super().closeEvent(event)
