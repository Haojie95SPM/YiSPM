# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Nanomechanical analysis (user's wish): the windows of the nanomechanical tools.

Each tool is a window of its own beside the data window it was opened on (which is not changed): its settings on the
left, its graphs on the right (each with *Create window* in its corner, shown while the mouse is over it), the results
below the settings (*Copy results*), *Create window* for its main result.  The force-curve tools share their settings
— the curve, the cantilever (spring constant, deflection sensitivity), the baseline, the contact point, the tip — and
keep them for the next time (the values written in the file first).

* :class:`ConversionPanel` - force against tip–sample separation or indentation (baseline, contact point)
* :class:`CalibrationPanel` - deflection sensitivity, spring constant from the thermal noise and Sader's method
* :class:`ModulusPanel` - Young's modulus (Hertz, sphere, cone, pyramid, punch, thin films, DMT, JKR), elasticity
  spectrum, stiffness; every window of curves at once
* :class:`UnloadingPanel` - Oliver–Pharr analysis of the unloading: stiffness, contact area, modulus, hardness
* :class:`AdhesionPanel` - pull-off force, work of adhesion, unbinding events, surface energy; every window at once
* :class:`PolymerPanel` - worm-like / freely jointed chain fits, contour length transform
* :class:`DFSPanel` - dynamic force spectroscopy: Bell–Evans, Dudko–Hummer–Szabo
* :class:`EnergyPanel` - dissipated energy, indentation and elastic work, plasticity index
* :class:`TingPanel` - viscoelastic fit of approach and retract (Ting's solution: power law, SLS, Maxwell)
* :class:`RelaxationPanel` - stress relaxation and creep at a constant indentation or force
* :class:`MicrorheologyPanel` - complex modulus from small oscillations, structural damping model
* :class:`ForceMapPanel` - maps of a force volume: height, modulus, adhesion, deformation, stiffness, dissipation

The computations are in :mod:`yispm.processing.nanomechanics`.
"""

from __future__ import annotations

import html
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Axis, Channel, GridData, ImageData, SpectrumData
from ..core.units import format_quantity
from ..processing import nanomechanics as nm
from . import colormaps
from .analysis_tools import analysis_levels
from .data_windows import (GridWindow, SpectrumWindow, add_create_window_button, add_grid_button,
                           open_graph_curves, style_plot)
from .image_tools import ImagePreview
from .tool_help import HELP_TIP, show_tool_help

NM = 1e-9
FORCE_UNITS = ("N", "m", "V")
COMMON = "nanomech/common"  # (the settings every force-curve tool shares)
BLUE, RED, GREEN, GREY = (30, 90, 200), (210, 40, 40), (20, 150, 60), (150, 150, 150)


def q(value: float, unit: str, digits: int = 4) -> str:
    """A value with the prefix of its size ("1.25 MPa"); "—" for no value."""
    if value is None or not math.isfinite(value):
        return "—"
    return format_quantity(float(value), unit, digits).replace("-", "−")


def _spin(low: float, high: float, value: float, decimals: int = 2, suffix: str = "", tip: str = "",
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


def _combo(items: dict, current=None, tip: str = "") -> QtWidgets.QComboBox:
    combo = QtWidgets.QComboBox()
    for key, text in items.items():
        combo.addItem(text, key)
    if current is not None:
        combo.setCurrentIndex(max(0, combo.findData(current)))
    combo.setToolTip(tip)
    return combo


def _score(name: str, unit: str) -> int:
    """How likely a channel is the deflection (or force) of a force curve."""
    lower = name.lower()
    score = {"N": 3, "V": 1, "m": 0}.get(unit, -9)
    if "force" in lower:
        score += 4
    if "defl" in lower and "lateral" not in lower:
        score += 3
    if any(word in lower for word in ("height", "piezo", "raw", "sensor", "lateral", "amplitude", "phase", "z-axis")):
        score -= 6
    return score


def force_channels(window) -> dict[str, dict[str, tuple[np.ndarray, np.ndarray, str]]]:
    """The deflection / force curves of a window of curves (N, m or V; as processed), by name and direction
    ("forward": approach, "backward": retract), the most likely first."""
    groups: dict[str, dict] = {}
    scores: dict[str, int] = {}
    for channel in window.dataset.channels:
        if channel.unit not in FORCE_UNITS:
            continue
        x, y, _name, unit = window.curve(channel)
        if unit not in FORCE_UNITS:
            continue
        groups.setdefault(channel.name, {})[channel.direction or "forward"] = (np.asarray(x, dtype=float),
                                                                              np.asarray(y, dtype=float), unit)
        scores[channel.name] = _score(channel.name, unit)
    return dict(sorted(groups.items(), key=lambda item: -scores[item[0]]))


def _graph(x_title: str, x_unit: str, y_title: str, y_unit: str, create, legend: bool = True) -> pg.PlotWidget:
    plot = pg.PlotWidget(background="w")
    style_plot(plot)
    add_grid_button(plot)
    # Create window in the graph's corner, shown while the mouse is over it (user's wish): its curves as plotted
    add_create_window_button(plot, lambda plot=plot: create(plot))
    plot.setLabel("bottom", x_title, units=x_unit)
    plot.setLabel("left", y_title, units=y_unit)
    if legend:
        plot.addLegend(offset=(-10, 10))
    plot.setMinimumSize(380, 220)
    return plot


def _table(rows: list[tuple[str, str]]) -> str:
    cells = "".join(f"<tr><td style='padding-right:12px'>{html.escape(name, False)}</td><td><b>"
                    f"{html.escape(value, False)}</b>"
                    f"</td></tr>" for name, value in rows)
    return f"<table>{cells}</table>"


def curves_dataset(name: str, x_name: str, x_unit: str, curves: list[tuple[str, np.ndarray, np.ndarray, str]],
                   source, info: dict | None = None) -> SpectrumData:
    """A window of curves (each with its own X values when they differ from the first's)."""
    first = np.asarray(curves[0][1], dtype=float)
    channels = []
    for label, x, y, unit in curves:
        x = np.asarray(x, dtype=float)
        own = None if (len(x) == len(first) and np.allclose(x, first, equal_nan=True)) else x
        channels.append(Channel(name=label, unit=unit, data=np.asarray(y, dtype=float), x=own))
    return SpectrumData(name=name, source_path=source.source_path, source_format=source.source_format,
                        channels=channels, metadata=dict(source.metadata), info=dict(info or {}),
                        x=Axis(name=x_name, unit=x_unit, values=first))


# ============================================================================ the base
class TipFields:
    """The tip of the contact models: radius R, half-angle α, punch radius a, film thickness h and the sample's Poisson
    ratio ν, in a form; :meth:`show_for` shows those of a model."""

    def __init__(self, panel: "NanoPanel", form: QtWidgets.QFormLayout, poisson: float = 0.5):
        self.form = form
        self.radius = _spin(0.1, 1e7, panel.common("radius", 20.0), 1, " nm", "Radius of the tip (a sphere: of the bead)")
        self.angle = _spin(1.0, 89.0, panel.common("angle", 18.0), 1, "°", "Half-angle of the cone / pyramid (face to "
                                                                          "axis)")
        self.punch = _spin(0.1, 1e7, panel.common("punch", 100.0), 1, " nm", "Radius of the flat punch")
        self.film = _spin(0.1, 1e8, panel.common("film", 1000.0), 1, " nm", "Thickness of the film (the sample) on its "
                                                                            "hard substrate")
        self.nu = _spin(-0.99, 0.5, panel.common("nu", poisson), 3, "", "Poisson ratio of the sample (0.5: "
                                                                        "incompressible, cells and gels)", 0.01)
        self.rows = {"R": self.radius, "angle": self.angle, "a": self.punch, "h": self.film}
        for key, (label, widget) in {"R": ("Tip radius R:", self.radius), "angle": ("Half-angle α:", self.angle),
                                     "a": ("Punch radius a:", self.punch), "h": ("Film thickness h:", self.film)}.items():
            form.addRow(label, widget)
        form.addRow("Poisson ratio ν:", self.nu)
        for key, widget in (("radius", self.radius), ("angle", self.angle), ("punch", self.punch),
                            ("film", self.film), ("nu", self.nu)):
            widget.valueChanged.connect(lambda value, key=key: panel.set_common(key, value))
            panel.watch(widget)

    def geometry(self) -> dict:
        return {"R": self.radius.value() * NM, "angle": self.angle.value(), "a": self.punch.value() * NM,
                "h": self.film.value() * NM}

    def show_for(self, needed: tuple[str, ...]) -> None:
        for key, widget in self.rows.items():
            self.form.setRowVisible(widget, key in needed)


class NanoPanel(QtWidgets.QDialog):
    """The window of a nanomechanical tool (see the module's description).  Subclasses build their settings in
    :attr:`form` (:meth:`build`), compute in :meth:`compute` (the graphs drawn, the results' rows returned) and give
    the main result to *Create window* (:meth:`create`)."""

    open_dataset = QtCore.Signal(object, dict)  # a window to open: (dataset, its display settings)
    status = QtCore.Signal(str)

    TITLE = "Nanomechanical analysis"
    HELP = ""
    KEY = "nanomech"
    INPUT = "force"         # "force" (deflection against Z), "time", "curves", "map", "any"
    SEGMENTS = ("forward",)  # the segments of a force curve needed ("forward": approach, "backward": retract)
    GRAPHS: tuple[tuple[str, str, str, str], ...] = (("Indentation δ", "m", "Force", "N"),)
    AUTO = True              # computed again at each change (else with the Compute button)
    COMPUTE = "Compute"

    @classmethod
    def accepts(cls, widget) -> bool:
        """Whether the tool works on ``widget`` (the menu item greyed otherwise)."""
        if cls.INPUT == "any":
            return True
        if cls.INPUT == "map":
            return (isinstance(widget, GridWindow) and isinstance(widget.dataset, GridData)
                    and widget.dataset.sweep.unit == "m" and any(c.unit in FORCE_UNITS for c in widget.dataset.channels))
        if not isinstance(widget, SpectrumWindow):
            return False
        unit = widget.dataset.x.unit
        if cls.INPUT == "force":
            return unit == "m" and any(c.unit in FORCE_UNITS for c in widget.dataset.channels)
        if cls.INPUT == "time":
            return unit == "s"
        return True

    def __init__(self, window, parent=None, store: QtCore.QSettings | None = None, others=None):
        if window is not None and not self.accepts(window):
            raise ValueError(self.refusal())
        super().__init__(parent)
        self.window, self.store = window, store
        self.dataset = getattr(window, "dataset", None)
        self._others = others or (lambda: [])
        self.setWindowTitle(f"{self.TITLE} — {self.dataset.name}" if self.dataset is not None else self.TITLE)
        self.result_rows: list[tuple[str, str]] = []
        self._timer = QtCore.QTimer(self, singleShot=True, interval=200)
        self._timer.timeout.connect(self.update_result)
        self.form = QtWidgets.QFormLayout()
        self.form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.groups = force_channels(window) if self.INPUT == "force" else {}
        if self.INPUT == "force":
            self._build_force_inputs()
        self.build()
        settings = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(settings)
        column.addLayout(self.form)
        column.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(settings)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(360)
        self.label_results = QtWidgets.QLabel()
        self.label_results.setWordWrap(True)
        self.label_results.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_results.setMinimumWidth(340)
        self.label_results.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        results = QtWidgets.QGroupBox("Results")
        QtWidgets.QVBoxLayout(results).addWidget(self.label_results)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(scroll, 1)
        left.addWidget(results)
        self.graphs = [_graph(*spec, create=self.create_graph_window) for spec in self.GRAPHS]
        right = QtWidgets.QVBoxLayout()
        for graph in self.graphs:
            right.addWidget(graph, 1)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        self.btn_create = buttons.addButton("Create window", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_create.setToolTip("Open the result in a new window (the data window is not changed)")
        self.btn_copy = buttons.addButton("Copy results", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_copy.setToolTip("Copy the results as text (tab-separated)")
        self.btn_compute = None
        if not self.AUTO:
            self.btn_compute = buttons.addButton(self.COMPUTE, QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
            self.btn_compute.clicked.connect(self.update_result)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(lambda: show_tool_help(self, self.TITLE, self.HELP))
        self.btn_create.clicked.connect(self.create_window)
        self.btn_copy.clicked.connect(self.copy_results)
        self.extra_buttons = QtWidgets.QHBoxLayout()
        actions = QtWidgets.QHBoxLayout()
        actions.addLayout(self.extra_buttons)
        actions.addStretch(1)
        actions.addWidget(buttons)
        right.addLayout(actions)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self.resize(1080, 720)
        self.after_build()
        if self.AUTO:
            self.update_result()
        else:
            self.preview()

    # -- for subclasses
    def build(self) -> None:
        """The tool's settings, in :attr:`form`."""

    def after_build(self) -> None:
        """Once the window is made (e.g. rows shown for the model chosen)."""

    def compute(self) -> list[tuple[str, str]]:
        raise NotImplementedError

    def preview(self) -> None:
        """Without automatic computing: the data drawn before *Compute*."""

    def create(self) -> SpectrumData | ImageData | None:
        """The dataset of *Create window* (None: the first graph's curves)."""
        return None

    @classmethod
    def refusal(cls) -> str:
        """Why the tool does not work on a window."""
        return {"force": f"{cls.TITLE} needs a window of force curves: the deflection (N, m or V) against Z (m)",
                "time": f"{cls.TITLE} needs a window of curves against the time (s)",
                "map": f"{cls.TITLE} needs a force map: a grid of deflection curves (N, m or V) against Z (m)",
                }.get(cls.INPUT, f"{cls.TITLE} needs a window of curves")

    # -- settings
    def _value(self, key: str, default, kind=float):
        if self.store is None:
            return default
        try:
            return self.store.value(key, default, type=kind)
        except (TypeError, ValueError):
            return default

    def common(self, key: str, default, kind=float):
        return self._value(f"{COMMON}/{key}", default, kind)

    def set_common(self, key: str, value) -> None:
        if self.store is not None:
            self.store.setValue(f"{COMMON}/{key}", value)

    def own(self, key: str, default, kind=float):
        return self._value(f"nanomech/{self.KEY}/{key}", default, kind)

    def set_own(self, key: str, value) -> None:
        if self.store is not None:
            self.store.setValue(f"nanomech/{self.KEY}/{key}", value)

    def keep(self, widget, key: str) -> None:
        """``widget``'s value kept for the next time (its tool's own setting)."""
        if isinstance(widget, QtWidgets.QComboBox):
            widget.currentIndexChanged.connect(lambda *_: self.set_own(key, widget.currentData()))
        elif isinstance(widget, QtWidgets.QCheckBox):
            widget.toggled.connect(lambda value: self.set_own(key, bool(value)))
        else:
            widget.valueChanged.connect(lambda value: self.set_own(key, value))
        self.watch(widget)

    def watch(self, *widgets) -> None:
        """Each widget's changes compute the result again (or wait for Compute)."""
        for widget in widgets:
            for name in ("valueChanged", "currentIndexChanged", "toggled", "textChanged"):
                signal = getattr(widget, name, None)
                if signal is not None:
                    signal.connect(self.changed)
                    break

    def changed(self, *_args) -> None:
        if self.AUTO:
            self._timer.start()
        else:
            self.preview()

    def header(self, words: tuple[str, ...], units: tuple[str, ...] = ()) -> float:
        if self.dataset is None:
            return math.nan
        return nm.header_value(self.dataset.info, self.dataset.metadata, words, units)

    # -- the force curve
    def _build_force_inputs(self) -> None:
        if not self.groups:
            raise ValueError(self.refusal())
        self.combo_curve = QtWidgets.QComboBox()
        for name, parts in self.groups.items():
            unit = next(iter(parts.values()))[2]
            which = " + ".join({"forward": "approach", "backward": "retract"}[d] for d in parts if d in
                               ("forward", "backward"))
            self.combo_curve.addItem(f"{name} ({unit}; {which})", name)
        self.combo_curve.setToolTip("The deflection (or force) curve: its approach (extend, forward) and retract "
                                    "(retract, backward)")
        spring = self.header(("spring", "constant"), ("N/m",))
        if not math.isfinite(spring):
            spring = self.header(("force", "constant"), ("N/m",))
        self.spin_k = _spin(0.0, 1e4, spring if math.isfinite(spring) else self.common("spring", 0.0), 5, " N/m",
                            "Spring constant of the cantilever (from the file, else the last one; 0: unknown — a force "
                            "in N then without the bending correction of the tip position)", 0.01)
        self.spin_k.setSpecialValueText("unknown")
        sensitivity = self.header(("sensitivity",), ("m/V",))
        self.spin_s = _spin(0.001, 1e6, sensitivity / NM if math.isfinite(sensitivity)
                            else self.common("sensitivity", 50.0), 3, " nm/V", "Deflection sensitivity (InvOLS) of a "
                            "deflection in volts")
        self.spin_fraction = _spin(2.0, 90.0, self.common("fraction", 30.0), 0, " %", "The far part of each segment "
                                   "(of its travel) taken as the baseline", 5.0)
        self.combo_order = _combo({0: "Offset", 1: "Offset and tilt"}, int(self.common("order", 1, int)),
                                  "The baseline subtracted: a constant, or a line (a tilt: drag, interference)")
        self.combo_contact = _combo({k: v for k, v in nm.CONTACT_METHODS.items() if k != "manual"},
                                    self.common("contact", "threshold", str),
                                    "How the contact point is found on the approach")
        self.spin_factor = _spin(1.0, 100.0, self.common("factor", 5.0), 1, " × noise", "The force above the baseline "
                                 "noise (its standard deviation) taken as the contact", 1.0)
        box = QtWidgets.QGroupBox("Force curve")
        form = QtWidgets.QFormLayout(box)
        form.addRow("Curve:", self.combo_curve)
        form.addRow("Spring constant k:", self.spin_k)
        form.addRow("Deflection sensitivity:", self.spin_s)
        form.addRow("Baseline:", self.combo_order)
        form.addRow("Baseline part:", self.spin_fraction)
        form.addRow("Contact point:", self.combo_contact)
        form.addRow("Threshold:", self.spin_factor)
        self.force_form = form
        self.form.addRow(box)
        for widget, key in ((self.spin_k, "spring"), (self.spin_s, "sensitivity"), (self.spin_fraction, "fraction")):
            widget.valueChanged.connect(lambda value, key=key: self.set_common(key, value))
        self.combo_order.currentIndexChanged.connect(lambda *_: self.set_common("order", self.combo_order.currentData()))
        self.combo_contact.currentIndexChanged.connect(
            lambda *_: self.set_common("contact", self.combo_contact.currentData()))
        self.spin_factor.valueChanged.connect(lambda value: self.set_common("factor", value))
        self.watch(self.combo_curve, self.spin_k, self.spin_s, self.spin_fraction, self.combo_order, self.combo_contact,
                   self.spin_factor)
        self.combo_curve.currentIndexChanged.connect(self._curve_changed)
        self.combo_contact.currentIndexChanged.connect(self._curve_changed)
        self._curve_changed()

    def _curve_changed(self, *_args) -> None:
        unit = self.curve_unit()
        self.force_form.setRowVisible(self.spin_s, unit == "V")
        self.force_form.setRowVisible(self.spin_factor, self.combo_contact.currentData() == "threshold")

    def curve_parts(self) -> dict:
        return self.groups[self.combo_curve.currentData()]

    def curve_unit(self) -> str:
        return next(iter(self.curve_parts().values()))[2]

    def spring(self) -> float | None:
        return self.spin_k.value() or None

    def segments(self) -> tuple[nm.Segment | None, nm.Segment | None]:
        """(approach, retract) prepared (force, push coordinate, baseline, tip position)."""
        parts, unit = self.curve_parts(), self.curve_unit()
        k, s = self.spring(), self.spin_s.value() * NM
        fraction, order = self.spin_fraction.value() / 100.0, int(self.combo_order.currentData())
        approach = retract = None
        if "forward" in parts:
            x, y, _ = parts["forward"]
            approach = nm.prepare(x, y, unit, k, s, fraction=fraction, order=order)
        if "backward" in parts:
            x, y, _ = parts["backward"]
            retract = nm.prepare(x, y, unit, k, s, sign=approach.sign if approach else None, fraction=fraction,
                                 order=order)
        for needed, segment, name in (("forward", approach, "approach"), ("backward", retract, "retract")):
            if needed in self.SEGMENTS and segment is None:
                raise ValueError(f"The curve has no {name} ({'forward' if needed == 'forward' else 'backward'}) part")
        return approach, retract

    @staticmethod
    def z_of(segment: nm.Segment, x: float) -> float:
        """The Z of a tip position (the bending neglected: at the contact point it is zero)."""
        return segment.sign * x + (np.nanmin(segment.z) if segment.sign > 0 else np.nanmax(segment.z))

    def contact(self, approach: nm.Segment) -> float:
        return nm.contact_point(approach, self.combo_contact.currentData(), self.spin_factor.value())

    def velocities(self) -> tuple[float, float]:
        """(approach, retract) velocities of the base (m/s): written in the file, else the last ones."""
        both = self.header(("velocity",))
        approach = self.header(("approachvelocity",))
        retract = self.header(("retractvelocity",))
        approach = approach if math.isfinite(approach) else both
        retract = retract if math.isfinite(retract) else both
        return approach, retract

    # -- results
    def update_result(self) -> None:
        self._timer.stop()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            rows = self.compute()
        except (ValueError, ZeroDivisionError, FloatingPointError, np.linalg.LinAlgError, RuntimeError,
                IndexError) as exc:  # (a curve too short, a fit that cannot start…: said in the results)
            self.result_rows = []
            self.label_results.setText(f"<span style='color:#b00020'>{html.escape(str(exc))}</span>")
            self.btn_create.setEnabled(False)
            self.btn_copy.setEnabled(False)
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.result_rows = rows
        self.label_results.setText(_table(rows) + self.note())
        self.btn_create.setEnabled(True)
        self.btn_copy.setEnabled(bool(rows))

    def note(self) -> str:
        return ""

    def copy_results(self) -> None:
        text = "\n".join(f"{name}\t{value}" for name, value in self.result_rows)
        QtGui.QGuiApplication.clipboard().setText(text)
        self.status.emit(f"{self.TITLE}: results copied")

    def create_graph_window(self, plot: pg.PlotWidget):
        index = self.graphs.index(plot) if plot in self.graphs else 0
        x_title, _xu, y_title, _yu = self.GRAPHS[index]
        name = f"{self.dataset.name if self.dataset is not None else self.TITLE} ({y_title} against {x_title})"
        return open_graph_curves(self, plot, name, self.open_dataset.emit)

    def create_window(self) -> None:
        dataset = self.create()
        if dataset is None:
            self.create_graph_window(self.graphs[0])
            return
        state = {"shown": [True] * len(dataset.channels)} if isinstance(dataset, SpectrumData) else {}
        self.open_dataset.emit(dataset, state)

    def plot_curve(self, graph: pg.PlotWidget, x, y, colour, name: str, width: float = 1.4, dashed: bool = False,
                   symbol: str | None = None):
        pen = pg.mkPen(colour, width=width, style=QtCore.Qt.PenStyle.DashLine if dashed else QtCore.Qt.PenStyle.SolidLine)
        if symbol:
            return graph.plot(np.asarray(x, dtype=float), np.asarray(y, dtype=float), pen=None, symbol=symbol,
                              symbolSize=7, symbolBrush=pg.mkBrush(colour), symbolPen=pg.mkPen(colour), name=name)
        return graph.plot(np.asarray(x, dtype=float), np.asarray(y, dtype=float), pen=pen, name=name)

    def clear_graphs(self) -> None:
        for graph in self.graphs:
            graph.clear()
            legend = graph.getPlotItem().legend
            if legend is not None:
                legend.clear()

    def windows_alike(self) -> list:
        """The windows of curves of the workspace with the same curve (this window first)."""
        name = self.combo_curve.currentData()
        windows = [self.window] + [w for w in self._others() if w is not self.window]
        return [w for w in windows if isinstance(w, SpectrumWindow) and w.dataset.x.unit == "m"
                and name in force_channels(w)]


# ============================================================================ force curve conversion
CONVERSION_HELP = """
<h3>Force curve conversion</h3>
<p><b>What it does</b><br>
Turns a force curve as measured — the cantilever's deflection (N, m or V) against the height Z of its base — into the
force against the <b>tip–sample separation</b> (or the indentation): the force F = k·d from the deflection d (d = S·U
from volts, S the deflection sensitivity), the baseline (the far part of each segment: an offset, or an offset and a
tilt) subtracted, the base's travel corrected by the cantilever's bending (the tip moves by Z − d), the contact point
found on the approach (where the force rises above the noise, the largest ratio of variances, or the best fit of a
baseline and a power law) as the zero of the distance.</p>
<p><b>How to use it</b></p>
<ol>
<li>Choose the curve; check the spring constant k (and the sensitivity of a deflection in volts) — those written in the
file are taken first.</li>
<li>Choose the baseline and the contact point method; the graph shows approach and retract against the separation
(the contact at 0), or the indentation.</li>
<li><i>Create window</i>: the force curve converted, in a window of curves.</li>
</ol>
<p><b>Good for</b><br>
Every analysis of force curves: indentation, adhesion, stretching of molecules — and comparing curves of different
cantilevers.</p>
"""


class ConversionPanel(NanoPanel):
    TITLE = "Force curve conversion"
    HELP = CONVERSION_HELP
    KEY = "conversion"
    GRAPHS = (("Separation", "m", "Force", "N"),)

    def build(self) -> None:
        self.combo_axis = _combo({"separation": "Tip–sample separation", "indentation": "Indentation",
                                  "tip": "Tip position (not zeroed)"}, self.own("axis", "separation", str),
                                 "The distance the force is drawn against")
        self.form.addRow("Against:", self.combo_axis)
        self.keep(self.combo_axis, "axis")

    def distances(self, segment: nm.Segment, xc: float) -> np.ndarray:
        axis = self.combo_axis.currentData()
        return {"separation": xc - segment.x, "indentation": segment.x - xc, "tip": segment.x}[axis]

    def compute(self) -> list[tuple[str, str]]:
        approach, retract = self.segments()
        xc = self.contact(approach) if approach is not None else float(np.nanmax(retract.x))
        self.clear_graphs()
        graph = self.graphs[0]
        title = self.combo_axis.currentText()
        graph.setLabel("bottom", title, units="m")
        self._curves = []
        for segment, colour, name in ((approach, BLUE, "approach"), (retract, RED, "retract")):
            if segment is None:
                continue
            d = self.distances(segment, xc)
            self.plot_curve(graph, d, segment.force, colour, name)
            self._curves.append((f"Force ({name})", d, segment.force, "N"))
        rows = [("Contact point (Z)", q(self.z_of(approach, xc), "m") if approach is not None else "—"),
                ("Spring constant", q(self.spring() or math.nan, "N/m")),
                ("Baseline noise", q((approach or retract).noise, "N")),
                ("Largest force", q(float(np.nanmax((approach or retract).force)), "N"))]
        if approach is not None and len(approach.baseline) == 2:
            rows.append(("Baseline tilt", q(approach.baseline[0], "N/m")))
        return rows

    def create(self) -> SpectrumData | None:
        if not getattr(self, "_curves", None):
            return None
        return curves_dataset(f"{self.dataset.name} (force against {self.combo_axis.currentText().lower()})",
                              self.combo_axis.currentText(), "m", self._curves, self.dataset,
                              {"Spring constant": (self.spring() or math.nan, "N/m")})


# ============================================================================ calibration
CALIBRATION_HELP = """
<h3>Cantilever calibration</h3>
<p><b>What it does</b><br>
Three ways to calibrate the cantilever, whose results the other tools then use (<i>Use for the tools</i>):</p>
<ul>
<li><b>Deflection sensitivity</b> (InvOLS, nm/V): from a force curve on a hard sample — the deflection signal (V)
against Z in contact rises by as much as the base moves, S = 1/slope (between the fractions of the rise chosen).</li>
<li><b>Thermal noise</b>: the power spectral density of the cantilever's thermal motion (a window of curves against
the frequency, in m²/Hz, or an amplitude spectral density in m/√Hz) fitted by a damped harmonic oscillator with a white
floor; its resonance f₀, quality factor Q and power ⟨z²⟩ = (π/2)·A·f₀·Q give the spring constant
k = χ·k<sub>B</sub>T/⟨z²⟩ — χ 0.817 for the optical lever and a rectangular cantilever (0.764 V-shaped, 0.971 the end's
displacement, 1 the equipartition alone).</li>
<li><b>Sader's method</b>: a rectangular cantilever of plan width b and length L with its resonance f₀ and quality
factor Q in a fluid of density ρ and viscosity η: k = 0.1906·ρ·b²·L·Q·Γ<sub>i</sub>(Re)·ω₀², Re = ρω₀b²/(4η), Γ the
hydrodynamic function of a thin rectangular beam.</li>
</ul>
<p><b>Good for</b><br>
Quantitative forces: every force, modulus and energy scales with k (and with S for a deflection in volts).</p>
"""


class CalibrationPanel(NanoPanel):
    TITLE = "Cantilever calibration"
    HELP = CALIBRATION_HELP
    KEY = "calibration"
    INPUT = "any"
    GRAPHS = (("X", "", "Y", ""),)

    def build(self) -> None:
        self.tabs = QtWidgets.QTabWidget()
        self.curves = []
        if isinstance(self.window, SpectrumWindow):
            for channel in self.window.dataset.channels:
                x, y, name, unit = self.window.curve(channel)
                self.curves.append((name, np.asarray(x, dtype=float), np.asarray(y, dtype=float), unit))
        x_unit = self.window.dataset.x.unit if isinstance(self.window, SpectrumWindow) else ""
        # deflection sensitivity
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.combo_volts = QtWidgets.QComboBox()
        for k, (name, _x, _y, unit) in enumerate(self.curves):
            if unit == "V" and x_unit == "m":
                self.combo_volts.addItem(name, k)
        self.combo_volts.setToolTip("A deflection curve in volts against Z (m), taken on a hard sample")
        self.spin_low = _spin(0.0, 95.0, self.own("low", 20.0), 0, " %", "From this fraction of the rise of the contact", 5)
        self.spin_high = _spin(5.0, 100.0, self.own("high", 80.0), 0, " %", "To this fraction of the rise", 5)
        form.addRow("Curve:", self.combo_volts)
        form.addRow("Fit from:", self.spin_low)
        form.addRow("Fit to:", self.spin_high)
        self.tabs.addTab(page, "Deflection sensitivity")
        # thermal noise
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.combo_psd = QtWidgets.QComboBox()
        for k, (name, _x, _y, unit) in enumerate(self.curves):
            if x_unit == "Hz":
                self.combo_psd.addItem(f"{name} ({unit})", k)
        self.combo_psd.setToolTip("The thermal noise spectrum: a power spectral density (m²/Hz, V²/Hz) or an amplitude "
                                  "spectral density (m/√Hz, V/√Hz)")
        self.combo_kind = _combo({"auto": "From its unit", "psd": "Power spectral density", "asd": "Amplitude spectral "
                                  "density"}, "auto", "Whether the curve is the power or the amplitude spectral density")
        self.spin_from = _spin(0.0, 1e5, self.own("band_from", 0.0), 2, " kHz", "Fit from this frequency (0: about the "
                               "peak, automatically)")
        self.spin_to = _spin(0.0, 1e5, self.own("band_to", 0.0), 2, " kHz", "Fit to this frequency (0: automatically)")
        self.spin_temperature = _spin(-273.0, 500.0, self.own("temperature", 25.0), 1, " °C", "Temperature of the "
                                      "cantilever")
        temperature = self.header(("temperature",), ("K",))
        if math.isfinite(temperature) and temperature > 0:
            self.spin_temperature.setValue(temperature - 273.15)
        self.combo_factor = _combo({k: text for k, (_v, text) in nm.THERMAL_FACTORS.items()},
                                   self.own("factor", "lever", str), "The correction of the equipartition")
        self.spin_volts = _spin(0.001, 1e6, self.common("sensitivity", 50.0), 3, " nm/V", "Deflection sensitivity of "
                                "a spectrum in volts")
        for label, widget in (("Spectrum:", self.combo_psd), ("Kind:", self.combo_kind), ("Fit from:", self.spin_from),
                              ("Fit to:", self.spin_to), ("Temperature:", self.spin_temperature),
                              ("Correction:", self.combo_factor), ("Sensitivity:", self.spin_volts)):
            form.addRow(label, widget)
        self.tabs.addTab(page, "Thermal noise")
        # Sader
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        self.spin_width = _spin(1.0, 1e4, self.own("width", 30.0), 2, " µm", "Plan width b of the cantilever")
        self.spin_length = _spin(1.0, 1e5, self.own("length", 125.0), 2, " µm", "Length L of the cantilever")
        resonance = self.header(("resonance",), ("Hz",))
        quality = self.header(("q", "factor"))
        self.spin_f0 = _spin(0.001, 1e5, resonance / 1e3 if math.isfinite(resonance) else self.own("f0", 300.0), 3,
                             " kHz", "Resonance frequency f₀ in the fluid")
        self.spin_q = _spin(0.1, 1e6, quality if math.isfinite(quality) else self.own("q", 400.0), 1, "",
                            "Quality factor Q in the fluid")
        self.combo_fluid = _combo({"air": "Air (1.18 kg/m³, 18.6 µPa·s)", "water": "Water (997 kg/m³, 0.89 mPa·s)",
                                   "other": "Other"}, self.own("fluid", "air", str), "The fluid around the cantilever")
        self.spin_density = _spin(0.01, 1e5, self.own("density", 1.18), 3, " kg/m³", "Density of the fluid")
        self.spin_viscosity = _spin(0.0001, 1e6, self.own("viscosity", 0.0186), 4, " mPa·s", "Viscosity of the fluid")
        for label, widget in (("Width b:", self.spin_width), ("Length L:", self.spin_length),
                              ("Resonance f₀:", self.spin_f0), ("Quality factor Q:", self.spin_q),
                              ("Fluid:", self.combo_fluid), ("Density ρ:", self.spin_density),
                              ("Viscosity η:", self.spin_viscosity)):
            form.addRow(label, widget)
        self.sader_form = form
        self.tabs.addTab(page, "Sader's method")
        self.form.addRow(self.tabs)
        self.btn_use = QtWidgets.QPushButton("Use for the tools")
        self.btn_use.setToolTip("The spring constant (or the sensitivity) found here becomes the one of the "
                                "nanomechanical tools")
        self.btn_use.clicked.connect(self.use_result)
        self.form.addRow(self.btn_use)
        for widget, key in ((self.spin_low, "low"), (self.spin_high, "high"), (self.spin_from, "band_from"),
                            (self.spin_to, "band_to"), (self.spin_temperature, "temperature"),
                            (self.combo_factor, "factor"), (self.spin_width, "width"), (self.spin_length, "length"),
                            (self.spin_f0, "f0"), (self.spin_q, "q"), (self.combo_fluid, "fluid"),
                            (self.spin_density, "density"), (self.spin_viscosity, "viscosity")):
            self.keep(widget, key)
        self.watch(self.combo_volts, self.combo_psd, self.combo_kind, self.spin_volts)
        self.tabs.currentChanged.connect(self.changed)
        self.combo_fluid.currentIndexChanged.connect(self._fluid)
        self._found: tuple[str, float] | None = None
        if self.combo_psd.count():
            self.tabs.setCurrentIndex(1)
        elif not self.combo_volts.count():
            self.tabs.setCurrentIndex(2)

    def after_build(self) -> None:
        self._fluid()

    def _fluid(self, *_args) -> None:
        fluid = self.combo_fluid.currentData()
        values = {"air": (1.18, 0.0186), "water": (997.0, 0.89)}.get(fluid)
        if values:
            self.spin_density.setValue(values[0])
            self.spin_viscosity.setValue(values[1])
        for widget in (self.spin_density, self.spin_viscosity):
            self.sader_form.setRowVisible(widget, fluid == "other")

    def compute(self) -> list[tuple[str, str]]:
        self.clear_graphs()
        graph = self.graphs[0]
        graph.setLogMode(False, False)
        tab = self.tabs.currentIndex()
        self._found = None
        self._data = None
        if tab == 0:
            if not self.combo_volts.count():
                raise ValueError("No deflection curve in volts against Z (m) in this window")
            name, z, v, _unit = self.curves[self.combo_volts.currentData()]
            sensitivity, r2 = nm.sensitivity_from_slope(z, v, self.spin_low.value() / 100, self.spin_high.value() / 100)
            graph.setLabel("bottom", "Z", units="m")
            graph.setLabel("left", name, units="V")
            self.plot_curve(graph, z, v, GREY, "signal")
            self._found = ("sensitivity", sensitivity)
            self._data = (name, "Z", "m", [(name, z, v, "V")])
            return [("Deflection sensitivity", q(sensitivity, "m/V")), ("Slope", q(1 / sensitivity, "V/m")),
                    ("R² of the line", f"{r2:.5f}")]
        if tab == 1:
            if not self.combo_psd.count():
                raise ValueError("No spectrum against the frequency (Hz) in this window")
            name, f, y, unit = self.curves[self.combo_psd.currentData()]
            kind = self.combo_kind.currentData()
            if kind == "auto":
                kind = "asd" if "√" in unit or "sqrt" in unit.lower() else "psd"
            psd = y ** 2 if kind == "asd" else y
            if unit.startswith("V"):
                psd = psd * (self.spin_volts.value() * NM) ** 2
            low, high = self.spin_from.value() * 1e3, self.spin_to.value() * 1e3
            if high > low:
                band = (low, high)
            else:  # (about the peak; the drift and 1/f noise of the lowest frequencies left out)
                ok = np.isfinite(psd) & (f > 0.01 * np.nanmax(f))
                if not ok.any():
                    raise ValueError("No spectrum to fit")
                peak = float(f[ok][int(np.nanargmax(psd[ok]))])
                band = (0.5 * peak, 1.5 * peak)
            factor = nm.THERMAL_FACTORS[self.combo_factor.currentData()][0]
            fit = nm.fit_thermal(f, psd, self.spin_temperature.value() + 273.15, factor, band)
            graph.setLogMode(False, True)
            graph.setLabel("bottom", "Frequency", units="Hz")
            graph.setLabel("left", "PSD", units="m²/Hz")
            self.plot_curve(graph, fit.frequency, fit.psd, GREY, "spectrum")
            self.plot_curve(graph, fit.frequency, fit.fitted, RED, "fit", 1.8)
            self._found = ("spring", fit.spring)
            self._fit = fit
            self.spin_f0.setValue(fit.resonance / 1e3)
            self.spin_q.setValue(fit.quality)
            self._data = ("PSD", "Frequency", "Hz", [("PSD", fit.frequency, fit.psd, "m²/Hz"),
                                                     ("PSD fit", fit.frequency, fit.fitted, "m²/Hz")])
            return [("Spring constant k", q(fit.spring, "N/m")), ("Resonance f₀", q(fit.resonance, "Hz", 6)),
                    ("Quality factor Q", f"{fit.quality:.4g}"), ("⟨z²⟩", q(fit.mean_square, "m²")),
                    ("RMS amplitude", q(math.sqrt(fit.mean_square), "m")), ("White floor", q(fit.white, "m²/Hz")),
                    ("Correction χ", f"{factor:g}"), ("R² (logarithms)", f"{fit.r2:.4f}")]
        k, reynolds, gamma = nm.sader_spring_constant(self.spin_width.value() * 1e-6, self.spin_length.value() * 1e-6,
                                                      self.spin_f0.value() * 1e3, self.spin_q.value(),
                                                      self.spin_density.value(), self.spin_viscosity.value() * 1e-3)
        self._found = ("spring", k)
        return [("Spring constant k", q(k, "N/m")), ("Reynolds number Re", f"{reynolds:.4g}"),
                ("Hydrodynamic function Γ", f"{gamma.real:.4f} + {gamma.imag:.4f} i")]

    def use_result(self) -> None:
        if self._found is None:
            return
        key, value = self._found
        if key == "spring":
            self.set_common("spring", value)
            self.status.emit(f"Spring constant {q(value, 'N/m')} for the nanomechanical tools")
        else:
            self.set_common("sensitivity", value / NM)
            self.status.emit(f"Deflection sensitivity {q(value, 'm/V')} for the nanomechanical tools")

    def create(self):
        if self._data is None:
            return None
        name, x_name, x_unit, curves = self._data
        source = self.dataset if self.dataset is not None else None
        if source is None:
            return None
        return curves_dataset(f"{source.name} ({name})", x_name, x_unit, curves, source)

    def create_window(self) -> None:
        if self._data is None:
            QtWidgets.QMessageBox.information(self, self.TITLE, "Sader's method has no curve to open")
            return
        super().create_window()


# ============================================================================ Young's modulus
MODULUS_HELP = """
<h3>Elastic modulus</h3>
<p><b>What it does</b><br>
Fits a contact model to the force against the indentation δ = x − x<sub>c</sub> (the tip position less the contact
point): the Young's modulus E of the sample (the tip rigid; E* = E/(1 − ν²)), the contact point refined with it.</p>
<ul>
<li><b>Hertz</b> (paraboloid, a sphere at small δ): F = 4/3·E*·√R·δ<sup>3/2</sup>; the <b>sphere at any depth</b>
(Sneddon); Sneddon's <b>cone</b> F = 2/π·E*·tan α·δ²; the <b>four-sided pyramid</b> F = 0.7453·E*·tan α·δ²; the
<b>flat punch</b> F = 2a·E*·δ.</li>
<li><b>Thin samples</b> on a hard substrate (cells, films; thickness h): Hertz corrected by Dimitriadis' series (film
bonded or free), the cone by Gavara and Chadwick's.</li>
<li><b>Adhesive contacts</b> on the retract: <b>DMT</b> F = 4/3·E*·√R·δ<sup>3/2</sup> − F<sub>ad</sub>, and <b>JKR</b>
(E*, the work of adhesion w and the contact point fitted along the stable branch); Tabor's parameter μ tells which
applies (JKR above 5, DMT below 0.1).</li>
</ul>
<p>The <b>elasticity spectrum</b> (lower graph) is E at each indentation, the model solved point by point: constant for
a homogeneous sample, rising for a stiffer substrate below. The <b>stiffness</b> is the slope of the approach in
contact (and the sample's, the cantilever in series removed). With a known modulus, the tip radius follows from E·√R.
<i>All curve windows</i> fits every window of curves with the same curve: their moduli in a window (Statistics then
gives their distribution).</p>
<p><b>How to use it</b><br>
Choose the model and its tip; limit the fit to small indentations (<i>Largest indentation</i>, about 10 % of a film's
thickness) or to a part of the force.</p>
"""


class ModulusPanel(NanoPanel):
    TITLE = "Elastic modulus"
    HELP = MODULUS_HELP
    KEY = "modulus"
    GRAPHS = (("Indentation δ", "m", "Force", "N"), ("Indentation δ", "m", "Young's modulus", "Pa"))

    def build(self) -> None:
        models = {key: model.name for key, model in nm.MODELS.items()} | nm.ADHESIVE_MODELS
        self.combo_model = _combo(models, self.own("model", "paraboloid", str), "The contact model")
        self.form.addRow("Model:", self.combo_model)
        self.tip = TipFields(self, self.form)
        self.spin_depth = _spin(0.0, 1e7, self.own("depth", 0.0), 1, " nm", "Fit up to this indentation (0: all)")
        self.spin_depth.setSpecialValueText("all")
        self.spin_low = _spin(0.0, 99.0, self.own("low", 0.0), 0, " %", "Fit from this fraction of the largest force", 5)
        self.spin_high = _spin(1.0, 100.0, self.own("high", 100.0), 0, " %", "Fit to this fraction of the largest "
                                                                              "force", 5)
        self.check_contact = QtWidgets.QCheckBox("Refine the contact point with the fit")
        self.check_contact.setChecked(bool(self.own("refine", True, bool)))
        self.spin_known = _spin(0.0, 1e12, self.own("known", 0.0), 3, " kPa", "A known modulus of the sample "
                                "(a reference): the tip radius then follows from E·√R (0: none)")
        self.spin_known.setSpecialValueText("none")
        self.form.addRow("Largest indentation:", self.spin_depth)
        self.form.addRow("Force from:", self.spin_low)
        self.form.addRow("Force to:", self.spin_high)
        self.form.addRow("", self.check_contact)
        self.form.addRow("Known modulus:", self.spin_known)
        for widget, key in ((self.combo_model, "model"), (self.spin_depth, "depth"), (self.spin_low, "low"),
                            (self.spin_high, "high"), (self.check_contact, "refine"), (self.spin_known, "known")):
            self.keep(widget, key)
        self.combo_model.currentIndexChanged.connect(self._model_changed)
        self.btn_all = QtWidgets.QPushButton("All curve windows")
        self.btn_all.setToolTip("Fit every window of curves with the same curve, with these settings: their results in "
                                "a window (against the window's number)")
        self.btn_all.clicked.connect(self.all_windows)
        self.form.addRow(self.btn_all)

    def after_build(self) -> None:
        self._model_changed()

    def _model_changed(self, *_args) -> None:
        model = self.combo_model.currentData()
        needed = nm.MODELS[model].geometry if model in nm.MODELS else ("R",)
        self.tip.show_for(needed)

    def fit(self, approach: nm.Segment, retract: nm.Segment | None) -> nm.ModulusFit:
        model = self.combo_model.currentData()
        geometry, nu = self.tip.geometry(), self.tip.nu.value()
        if model in ("dmt", "jkr"):
            if retract is None:
                raise ValueError("DMT and JKR need the retract")
            dmt = nm.fit_dmt(retract, geometry, nu)
            return dmt if model == "dmt" else nm.fit_jkr(retract, geometry, nu, dmt)
        depth = self.spin_depth.value() * NM
        return nm.fit_modulus(approach, model, geometry, nu, contact=self.contact(approach),
                              fit_contact=self.check_contact.isChecked(),
                              depth_range=(0.0, depth) if depth > 0 else None,
                              force_range=(self.spin_low.value() / 100, self.spin_high.value() / 100))

    def compute(self) -> list[tuple[str, str]]:
        approach, retract = self.segments()
        fit = self.fit(approach, retract)
        model = self.combo_model.currentData()
        self.clear_graphs()
        force, spectrum = self.graphs
        source = retract if model in ("dmt", "jkr") else approach
        x_all = source.x - fit.contact
        self.plot_curve(force, x_all, source.force, GREY, "retract" if source is retract else "approach")
        if retract is not None and source is approach:
            self.plot_curve(force, retract.x - fit.contact, retract.force, (240, 170, 170), "retract", 1.0)
        order = np.argsort(fit.indentation)
        self.plot_curve(force, fit.indentation[order], fit.fitted[order], RED, f"fit ({model})", 2.0)
        self._fit = fit
        rows = [("Young's modulus E", q(fit.modulus, "Pa")), ("Reduced modulus E*", q(fit.modulus / (1 - self.tip.nu.value() ** 2), "Pa")),
                ("R² of the fit", f"{fit.r2:.5f}"), ("RMS misfit", q(fit.rmse, "N")),
                ("Largest indentation fitted", q(fit.depth, "m"))]
        rows.append(("Contact point (Z)", q(self.z_of(source, fit.contact), "m")))
        geometry = self.tip.geometry()
        if model in ("dmt", "jkr"):
            reduced = fit.modulus / (1 - self.tip.nu.value() ** 2)
            work = fit.work if model == "jkr" else nm.surface_energy(fit.adhesion, geometry["R"], "dmt")
            rows += [("Adhesion force", q(fit.adhesion, "N")), ("Work of adhesion w", q(work, "J/m²")),
                     ("Tabor parameter μ", f"{nm.tabor(geometry['R'], work, reduced):.3g}")]
            self._spectrum = None
        else:
            depth, modulus = nm.elasticity_spectrum(approach, model, geometry, self.tip.nu.value(), fit.contact,
                                                    smallest=0.05 * fit.depth if math.isfinite(fit.depth) else 0.0)
            self.plot_curve(spectrum, depth, modulus, BLUE, "E(δ)")
            spectrum.addLine(y=fit.modulus, pen=pg.mkPen(RED, width=1.2, style=QtCore.Qt.PenStyle.DashLine))
            self._spectrum = (depth, modulus)
            try:
                k_eff, k_sample = nm.contact_stiffness(approach, fit.contact, spring=self.spring())
                rows += [("Contact stiffness dF/dZ", q(k_eff, "N/m")), ("Sample stiffness", q(k_sample, "N/m"))]
            except ValueError:
                pass
        known = self.spin_known.value() * 1e3
        if known > 0 and "E·√R" in fit.extra:
            rows.append(("Tip radius from the known E", q((fit.extra["E·√R"] / known) ** 2, "m")))
        return rows

    def create(self) -> SpectrumData | None:
        fit = getattr(self, "_fit", None)
        if fit is None:
            return None
        order = np.argsort(fit.indentation)
        curves = [("Force", fit.indentation[order], fit.force[order], "N"),
                  (f"Fit ({fit.model})", fit.indentation[order], fit.fitted[order], "N")]
        return curves_dataset(f"{self.dataset.name} (force against indentation)", "Indentation", "m", curves,
                              self.dataset, {"Young's modulus": (fit.modulus, "Pa"), "Model": fit.model})

    def all_windows(self) -> None:
        rows = []
        for window in self.windows_alike():
            try:
                parts = force_channels(window)[self.combo_curve.currentData()]
                unit = next(iter(parts.values()))[2]
                k, s = self.spring(), self.spin_s.value() * NM
                fraction, order = self.spin_fraction.value() / 100, int(self.combo_order.currentData())
                approach = nm.prepare(*parts["forward"][:2], unit, k, s, fraction=fraction, order=order) \
                    if "forward" in parts else None
                retract = nm.prepare(*parts["backward"][:2], unit, k, s, sign=approach.sign if approach else None,
                                     fraction=fraction, order=order) if "backward" in parts else None
                fit = self.fit(approach, retract)
                rows.append((window.dataset.name, fit.modulus, fit.r2, fit.depth, fit.adhesion))
            except (ValueError, KeyError, ZeroDivisionError, RuntimeError):
                rows.append((window.dataset.name, math.nan, math.nan, math.nan, math.nan))
        if not rows:
            return
        number = np.arange(1, len(rows) + 1, dtype=float)
        channels = [Channel(name="Young's modulus", unit="Pa", data=np.array([r[1] for r in rows])),
                    Channel(name="R² of the fit", unit="", data=np.array([r[2] for r in rows])),
                    Channel(name="Largest indentation", unit="m", data=np.array([r[3] for r in rows]))]
        if self.combo_model.currentData() in ("dmt", "jkr"):
            channels.append(Channel(name="Adhesion force", unit="N", data=np.array([r[4] for r in rows])))
        dataset = SpectrumData(name=f"Young's modulus of {len(rows)} curves", source_path=self.dataset.source_path,
                               source_format="Nanomechanical analysis", channels=channels, metadata={},
                               info={"Curves": "; ".join(f"{k}: {r[0]}" for k, r in enumerate(rows, start=1)),
                                     "Model": self.combo_model.currentText()},
                               x=Axis(name="Curve", unit="", values=number))
        self.open_dataset.emit(dataset, {"shown": [True] + [False] * (len(channels) - 1)})
        finite = np.array([r[1] for r in rows])
        finite = finite[np.isfinite(finite)]
        if finite.size:
            self.status.emit(f"Young's modulus of {len(rows)} curves: mean {q(float(np.mean(finite)), 'Pa')}, "
                             f"median {q(float(np.median(finite)), 'Pa')}")


# ============================================================================ Oliver–Pharr
UNLOADING_HELP = """
<h3>Unloading analysis (Oliver–Pharr)</h3>
<p><b>What it does</b><br>
The nanoindentation analysis of the unloading (the retract): its upper part fitted by F = α·(h − h<sub>f</sub>)<sup>m</sup>
(h the depth below the approach's contact point, h<sub>f</sub> the final depth), the contact stiffness
S = dF/dh at the largest load, the contact depth h<sub>c</sub> = h<sub>max</sub> − ε·F<sub>max</sub>/S (ε 0.72 for a
cone or a Berkovich tip, 0.75 a paraboloid, 1 a flat punch), the contact area A(h<sub>c</sub>) of the tip, the reduced
modulus E<sub>r</sub> = √π·S/(2β√A) (β 1.034 Berkovich), the sample's modulus from
1/E<sub>r</sub> = (1 − ν²)/E + (1 − ν<sub>i</sub>²)/E<sub>i</sub> and the hardness H = F<sub>max</sub>/A.</p>
<p><b>Good for</b><br>
Plastic samples (metals, polymers, thin coatings), where the approach mixes elastic and plastic deformation but the
unloading is elastic.</p>
"""


class UnloadingPanel(NanoPanel):
    TITLE = "Unloading analysis (Oliver–Pharr)"
    HELP = UNLOADING_HELP
    KEY = "unloading"
    SEGMENTS = ("forward", "backward")
    GRAPHS = (("Depth h", "m", "Force", "N"),)

    def build(self) -> None:
        self.combo_tip = _combo({k: v[0] for k, v in nm.TIPS.items()}, self.own("tip", "berkovich", str),
                                "The shape of the tip (its contact area against the contact depth)")
        self.form.addRow("Tip:", self.combo_tip)
        self.tip = TipFields(self, self.form, poisson=0.3)
        self.spin_tip_modulus = _spin(0.0, 1e4, self.own("tip_modulus", 0.0), 1, " GPa", "Young's modulus of the tip "
                                      "(0: rigid; diamond 1141 GPa, silicon 169 GPa)")
        self.spin_tip_modulus.setSpecialValueText("rigid")
        self.spin_tip_nu = _spin(-0.99, 0.5, self.own("tip_nu", 0.07), 3, "", "Poisson ratio of the tip", 0.01)
        self.spin_low = _spin(0.0, 99.0, self.own("low", 25.0), 0, " %", "Fit from this fraction of the largest force", 5)
        self.spin_high = _spin(1.0, 100.0, self.own("high", 95.0), 0, " %", "Fit to this fraction of the largest force",
                               5)
        self.form.addRow("Tip modulus:", self.spin_tip_modulus)
        self.form.addRow("Tip Poisson ratio:", self.spin_tip_nu)
        self.form.addRow("Fit from:", self.spin_low)
        self.form.addRow("Fit to:", self.spin_high)
        for widget, key in ((self.combo_tip, "tip"), (self.spin_tip_modulus, "tip_modulus"),
                            (self.spin_tip_nu, "tip_nu"), (self.spin_low, "low"), (self.spin_high, "high")):
            self.keep(widget, key)
        self.combo_tip.currentIndexChanged.connect(self._tip_changed)

    def after_build(self) -> None:
        self._tip_changed()

    def _tip_changed(self, *_args) -> None:
        tip = self.combo_tip.currentData()
        self.tip.show_for({"cone": ("angle",), "sphere": ("R",), "punch": ("a",)}.get(tip, ()))

    def compute(self) -> list[tuple[str, str]]:
        approach, retract = self.segments()
        xc = self.contact(approach)
        tip_modulus = self.spin_tip_modulus.value() * 1e9 or math.inf
        result = nm.oliver_pharr(retract, xc, self.combo_tip.currentData(), self.tip.geometry(), self.tip.nu.value(),
                                 tip_modulus, self.spin_tip_nu.value(),
                                 (self.spin_low.value() / 100, self.spin_high.value() / 100))
        self.clear_graphs()
        graph = self.graphs[0]
        self.plot_curve(graph, approach.x - xc, approach.force, (150, 170, 220), "loading")
        self.plot_curve(graph, retract.x - xc, retract.force, GREY, "unloading")
        self.plot_curve(graph, result.depth, result.fitted, RED, "power law", 2.0)
        h = np.array([result.depth_max - result.force_max / result.stiffness, result.depth_max])
        self.plot_curve(graph, h, result.force_max + result.stiffness * (h - result.depth_max), GREEN, "stiffness S",
                        1.2, dashed=True)
        self._result = result
        return [("Largest force", q(result.force_max, "N")), ("Largest depth", q(result.depth_max, "m")),
                ("Final depth h_f", q(result.final_depth, "m")), ("Exponent m", f"{result.exponent:.4g}"),
                ("Contact stiffness S", q(result.stiffness, "N/m")), ("Contact depth h_c", q(result.contact_depth, "m")),
                ("Contact area A", q(result.area, "m²")), ("Reduced modulus E_r", q(result.reduced_modulus, "Pa")),
                ("Young's modulus E", q(result.modulus, "Pa")), ("Hardness H", q(result.hardness, "Pa")),
                ("R² of the fit", f"{result.r2:.5f}")]


# ============================================================================ adhesion
ADHESION_HELP = """
<h3>Adhesion and unbinding events</h3>
<p><b>What it does</b><br>
Measures the adhesion on the retract against the separation from the contact point: the <b>pull-off force</b> (the
lowest force) and its distance, the <b>work of adhesion</b> ∫(−F)ds (the shaded area), the <b>detachment
distance</b> (where the force is back on the baseline for good), and the <b>unbinding events</b> — the jumps of the
force back towards zero larger than the threshold (× the baseline noise), each with its rupture force, distance, the
slope before it (the stiffness of the linker) and its loading rate (the slope × the retract velocity).  From the
pull-off force of a sphere: the work of adhesion w of the JKR (F = 3/2·πwR) and DMT (F = 2πwR) models, and Tabor's
parameter with a modulus.</p>
<p><i>Events of all curve windows</i> opens the rupture forces of every window with the same curve against their
loading rates — the input of Dynamic force spectroscopy; <i>All curve windows</i> their pull-off forces and works.</p>
<p><b>Good for</b><br>
Adhesion maps of surfaces, single-molecule and cell adhesion, functionalised tips (specific bonds).</p>
"""


class AdhesionPanel(NanoPanel):
    TITLE = "Adhesion and unbinding events"
    HELP = ADHESION_HELP
    KEY = "adhesion"
    SEGMENTS = ("forward", "backward")
    GRAPHS = (("Separation s", "m", "Force", "N"),)

    def build(self) -> None:
        velocity = self.velocities()[1]
        self.spin_velocity = _spin(0.0, 1e6, velocity * 1e6 if math.isfinite(velocity) else self.common("velocity", 1.0),
                                   4, " µm/s", "Retract velocity of the base (for the loading rates)")
        self.spin_threshold = _spin(1.0, 100.0, self.own("threshold", 5.0), 1, " × noise", "An event: a jump of the "
                                    "force larger than this", 0.5)
        self.spin_smallest = _spin(0.0, 1e6, self.own("smallest", 0.0), 1, " pN", "And larger than this force")
        self.spin_smooth = QtWidgets.QSpinBox()
        self.spin_smooth.setRange(1, 51)
        self.spin_smooth.setValue(int(self.own("smooth", 3, int)))
        self.spin_smooth.setToolTip("Points averaged before the jumps are looked for")
        self.spin_radius = _spin(0.1, 1e7, self.common("radius", 20.0), 1, " nm", "Radius of the tip (surface energy)")
        self.spin_modulus = _spin(0.0, 1e12, self.own("modulus", 0.0), 3, " kPa", "Young's modulus of the sample "
                                  "(Tabor's parameter; 0: none)")
        self.spin_modulus.setSpecialValueText("none")
        for label, widget in (("Retract velocity:", self.spin_velocity), ("Event threshold:", self.spin_threshold),
                              ("Smallest rupture:", self.spin_smallest), ("Smoothing:", self.spin_smooth),
                              ("Tip radius R:", self.spin_radius), ("Sample modulus:", self.spin_modulus)):
            self.form.addRow(label, widget)
        for widget, key in ((self.spin_threshold, "threshold"), (self.spin_smallest, "smallest"),
                            (self.spin_smooth, "smooth"), (self.spin_modulus, "modulus")):
            self.keep(widget, key)
        self.spin_velocity.valueChanged.connect(lambda value: self.set_common("velocity", value))
        self.spin_radius.valueChanged.connect(lambda value: self.set_common("radius", value))
        self.watch(self.spin_velocity, self.spin_radius)
        self.btn_events = QtWidgets.QPushButton("Events of all curve windows")
        self.btn_events.setToolTip("The rupture forces of every window with the same curve against their loading "
                                   "rates, in a window (for Dynamic force spectroscopy)")
        self.btn_events.clicked.connect(self.all_events)
        self.btn_all = QtWidgets.QPushButton("All curve windows")
        self.btn_all.setToolTip("The pull-off force, work and detachment of every window with the same curve")
        self.btn_all.clicked.connect(self.all_windows)
        self.form.addRow(self.btn_events)
        self.form.addRow(self.btn_all)

    def analyse(self, approach, retract) -> nm.AdhesionResult:
        xc = self.contact(approach) if approach is not None else float(np.nanmax(retract.x))
        return nm.adhesion(retract, xc, self.spin_velocity.value() * 1e-6 or None, self.spin_threshold.value(),
                           self.spin_smooth.value(), self.spin_smallest.value() * 1e-12)

    def compute(self) -> list[tuple[str, str]]:
        approach, retract = self.segments()
        result = self.analyse(approach, retract)
        self.clear_graphs()
        graph = self.graphs[0]
        # the work of adhesion: the attractive part shaded (its own curve, filled down to zero)
        graph.plot(result.separation, np.minimum(result.force, 0.0), pen=pg.mkPen(0, 0, 0, 0), fillLevel=0.0,
                   brush=pg.mkBrush(230, 120, 120, 90))
        self.plot_curve(graph, result.separation, result.force, GREY, "retract")
        lowest = int(np.nanargmin(result.force))
        self.plot_curve(graph, [result.separation[lowest]], [result.force[lowest]], BLUE, "pull-off", symbol="o")
        if result.events:
            self.plot_curve(graph, [e.distance for e in result.events], [-e.force for e in result.events], RED,
                            "events", symbol="t")
        self._result = result
        radius = self.spin_radius.value() * NM
        rows = [("Pull-off force", q(result.pull_off, "N")), ("Pull-off distance", q(result.pull_off_distance, "m")),
                ("Work of adhesion", q(result.work, "J")), ("Detachment distance", q(result.detachment, "m")),
                ("w (JKR)", q(nm.surface_energy(result.pull_off, radius, "jkr"), "J/m²")),
                ("w (DMT)", q(nm.surface_energy(result.pull_off, radius, "dmt"), "J/m²"))]
        modulus = self.spin_modulus.value() * 1e3
        if modulus > 0:
            nu = self.common("nu", 0.5)
            w = nm.surface_energy(result.pull_off, radius, "jkr")
            rows.append(("Tabor parameter μ", f"{nm.tabor(radius, w, modulus / (1 - nu * nu)):.3g}"))
        rows.append(("Unbinding events", str(len(result.events))))
        for k, event in enumerate(result.events, start=1):
            rate = f", {q(event.loading_rate, 'N/s')}" if math.isfinite(event.loading_rate) else ""
            rows.append((f"Event {k}", f"{q(event.force, 'N')} at {q(event.distance, 'm')}{rate}"))
        return rows

    def create(self) -> SpectrumData | None:
        result = getattr(self, "_result", None)
        if result is None:
            return None
        return curves_dataset(f"{self.dataset.name} (retract against separation)", "Separation", "m",
                              [("Force (retract)", result.separation, result.force, "N")], self.dataset,
                              {"Pull-off force": (result.pull_off, "N"), "Work of adhesion": (result.work, "J")})

    def _each(self):
        for window in self.windows_alike():
            parts = force_channels(window).get(self.combo_curve.currentData(), {})
            if "backward" not in parts:
                continue
            unit = next(iter(parts.values()))[2]
            k, s = self.spring(), self.spin_s.value() * NM
            fraction, order = self.spin_fraction.value() / 100, int(self.combo_order.currentData())
            try:
                approach = nm.prepare(*parts["forward"][:2], unit, k, s, fraction=fraction, order=order) \
                    if "forward" in parts else None
                retract = nm.prepare(*parts["backward"][:2], unit, k, s, sign=approach.sign if approach else None,
                                     fraction=fraction, order=order)
                yield window, self.analyse(approach, retract)
            except (ValueError, ZeroDivisionError):
                yield window, None

    def all_events(self) -> None:
        rates, forces, names = [], [], []
        for window, result in self._each():
            for event in (result.events if result else []):
                if math.isfinite(event.loading_rate) and event.loading_rate > 0:
                    rates.append(event.loading_rate)
                    forces.append(event.force)
                    names.append(window.dataset.name)
        if not rates:
            QtWidgets.QMessageBox.information(self, self.TITLE, "No unbinding event with a loading rate (give the "
                                                                "retract velocity)")
            return
        order = np.argsort(rates)
        dataset = SpectrumData(name=f"Rupture forces of {len(rates)} events", source_path=self.dataset.source_path,
                               source_format="Nanomechanical analysis",
                               channels=[Channel(name="Rupture force", unit="N", data=np.array(forces)[order])],
                               metadata={}, info={"Events from": "; ".join(dict.fromkeys(names))},
                               x=Axis(name="Loading rate", unit="N/s", values=np.array(rates)[order]))
        self.open_dataset.emit(dataset, {"shown": [True]})

    def all_windows(self) -> None:
        rows = [(w.dataset.name, r) for w, r in self._each()]
        if not rows:
            return
        values = {name: np.array([getattr(r, attr) if r else math.nan for _n, r in rows])
                  for name, attr in (("Pull-off force", "pull_off"), ("Work of adhesion", "work"),
                                     ("Detachment distance", "detachment"))}
        units = {"Pull-off force": "N", "Work of adhesion": "J", "Detachment distance": "m"}
        channels = [Channel(name=name, unit=units[name], data=data) for name, data in values.items()]
        channels.append(Channel(name="Unbinding events", unit="", data=np.array([len(r.events) if r else math.nan
                                                                                 for _n, r in rows], dtype=float)))
        dataset = SpectrumData(name=f"Adhesion of {len(rows)} curves", source_path=self.dataset.source_path,
                               source_format="Nanomechanical analysis", channels=channels, metadata={},
                               info={"Curves": "; ".join(f"{k}: {n}" for k, (n, _r) in enumerate(rows, start=1))},
                               x=Axis(name="Curve", unit="", values=np.arange(1, len(rows) + 1, dtype=float)))
        self.open_dataset.emit(dataset, {"shown": [True] + [False] * (len(channels) - 1)})


# ============================================================================ polymers
POLYMER_HELP = """
<h3>Polymer stretching (WLC / FJC)</h3>
<p><b>What it does</b><br>
Fits a model of an entropic polymer to a stretch of the retract — the pulling force (−F) against the extension (the
separation from the contact point) before an unbinding event: the <b>worm-like chain</b> F·P/k<sub>B</sub>T =
1/(4(1 − x/L)²) − 1/4 + x/L (Marko–Siggia; with Bouchiat's correction, exact to 0.3 %), its <b>extensible</b> form
at high force x = L·[1 − ½√(k<sub>B</sub>T/(FP)) + F/K₀] (Odijk), the <b>freely jointed chain</b>
x = L·[coth(Fb/k<sub>B</sub>T) − k<sub>B</sub>T/(Fb)] (and extensible, × (1 + F/S)): the contour length L, the
persistence length P (or the Kuhn length b) and the stretch modulus.</p>
<p>The <b>contour length transform</b> (lower graph) solves the WLC for L at each point with the persistence length
given: the points of one unfolding share an L, so the histogram's peaks are the contour lengths of the successive
unfoldings, their differences ΔL the lengths released (e.g. ≈ 28 nm for an Ig domain).</p>
<p><b>How to use it</b><br>
Choose the stretch: before an event found on the retract, or a range of separations.</p>
"""


class PolymerPanel(NanoPanel):
    TITLE = "Polymer stretching (WLC / FJC)"
    HELP = POLYMER_HELP
    KEY = "polymer"
    SEGMENTS = ("backward",)
    GRAPHS = (("Extension x", "m", "Pulling force", "N"), ("Contour length L", "m", "Counts", ""))

    def build(self) -> None:
        self.combo_model = _combo(nm.POLYMER_MODELS, self.own("model", "wlc_bouchiat", str), "The polymer model")
        self.combo_stretch = QtWidgets.QComboBox()
        self.combo_stretch.setToolTip("The stretch fitted: before an unbinding event, or a range of separations")
        self.spin_from = _spin(0.0, 1e7, self.own("from", 0.0), 1, " nm", "Range: from this separation")
        self.spin_to = _spin(0.0, 1e7, self.own("to", 0.0), 1, " nm", "Range: to this separation (0: the largest "
                                                                     "rupture)")
        self.spin_temperature = _spin(-273.0, 500.0, self.own("temperature", 25.0), 1, " °C", "Temperature")
        self.check_fixed = QtWidgets.QCheckBox("Persistence length fixed")
        self.check_fixed.setChecked(bool(self.own("fixed", False, bool)))
        self.spin_persistence = _spin(0.01, 1e5, self.own("persistence", 0.4), 3, " nm", "Persistence length P (proteins "
                                      "≈ 0.4 nm, dsDNA ≈ 50 nm): fixed in the fit when ticked, and of the contour length "
                                      "transform")
        self.spin_smallest = _spin(0.0, 1e6, self.own("smallest", 20.0), 1, " pN", "Contour length transform: the "
                                   "points pulled harder than this")
        self.spin_bin = _spin(0.01, 1e5, self.own("bin", 2.0), 2, " nm", "Width of the bins of the histogram")
        for label, widget in (("Model:", self.combo_model), ("Stretch:", self.combo_stretch),
                              ("From:", self.spin_from), ("To:", self.spin_to),
                              ("Temperature:", self.spin_temperature), ("", self.check_fixed),
                              ("Persistence length P:", self.spin_persistence),
                              ("Transform from:", self.spin_smallest), ("Bin width:", self.spin_bin)):
            self.form.addRow(label, widget)
        for widget, key in ((self.combo_model, "model"), (self.spin_from, "from"), (self.spin_to, "to"),
                            (self.spin_temperature, "temperature"), (self.check_fixed, "fixed"),
                            (self.spin_persistence, "persistence"), (self.spin_smallest, "smallest"),
                            (self.spin_bin, "bin")):
            self.keep(widget, key)
        self.watch(self.combo_stretch)
        self._events: list = []

    def after_build(self) -> None:
        self._fill_stretches()
        for widget in (self.combo_curve, self.combo_contact, self.spin_fraction, self.combo_order, self.spin_k):
            for name in ("currentIndexChanged", "valueChanged"):
                signal = getattr(widget, name, None)
                if signal is not None:
                    signal.connect(lambda *_: self._fill_stretches())
                    break

    def _fill_stretches(self) -> None:
        try:
            approach, retract = self.segments()
            xc = self.contact(approach) if approach is not None else float(np.nanmax(retract.x))
            result = nm.adhesion(retract, xc, None, 5.0, 3)
            self._events = result.events
        except ValueError:
            self._events = []
        self.combo_stretch.blockSignals(True)
        self.combo_stretch.clear()
        for k, event in enumerate(self._events):
            self.combo_stretch.addItem(f"Before event {k + 1} ({q(event.force, 'N', 3)} at {q(event.distance, 'm', 3)})",
                                       k)
        self.combo_stretch.addItem("Range of separations", -1)
        largest = max(range(len(self._events)), key=lambda k: self._events[k].force) if self._events else -1
        self.combo_stretch.setCurrentIndex(max(0, self.combo_stretch.findData(largest)))
        self.combo_stretch.blockSignals(False)
        self.update_result()

    def compute(self) -> list[tuple[str, str]]:
        approach, retract = self.segments()
        xc = self.contact(approach) if approach is not None else float(np.nanmax(retract.x))
        order = np.argsort(-retract.p)
        s, f = xc - retract.x[order], -retract.force[order]
        choice = self.combo_stretch.currentData()
        if choice is not None and 0 <= choice < len(self._events):
            event = self._events[choice]
            before = self._events[choice - 1].distance if choice > 0 else 0.0
            span = (s > before) & (s <= event.distance)
            slack = np.nonzero(span & (f <= 0))[0]  # (the tether pulls from where the force last leaves zero)
            if slack.size:
                span &= s >= s[slack[-1]]
            use = span
        else:
            high = self.spin_to.value() * NM or (max((e.distance for e in self._events), default=float(np.nanmax(s))))
            use = (s >= self.spin_from.value() * NM) & (s <= high)
        temperature = self.spin_temperature.value() + 273.15
        persistence = self.spin_persistence.value() * NM
        model = self.combo_model.currentData()
        fit = nm.fit_polymer(s[use], f[use], model, temperature,
                             persistence if self.check_fixed.isChecked() and model != "fjc" and model != "efjc" else None)
        self.clear_graphs()
        graph, hist = self.graphs
        self.plot_curve(graph, s, f, GREY, "retract")
        if model.startswith("wlc"):
            xs = np.linspace(fit.extension.min(), fit.extension.max(), 300)
            self.plot_curve(graph, xs, nm.wlc_force(xs, fit.parameters["L"], fit.parameters["P"], temperature, model),
                            RED, "fit", 2.0)
        else:
            self.plot_curve(graph, fit.fitted, fit.force, RED, "fit", 2.0)
        lengths = nm.contour_lengths(s, f, persistence, temperature, self.spin_smallest.value() * 1e-12)
        centres, counts = nm.histogram(lengths, self.spin_bin.value() * NM, lowest=0.0)
        if centres.size:
            hist.plot(centres, counts, stepMode=None, pen=pg.mkPen(BLUE, width=1.4), name="contour lengths",
                      fillLevel=0, brush=pg.mkBrush(30, 90, 200, 60))
        self._fit, self._hist = fit, (centres, counts)
        units = {"L": "m", "P": "m", "b": "m", "K₀": "N", "S": "N"}
        names = {"L": "Contour length L", "P": "Persistence length P", "b": "Kuhn length b", "K₀": "Stretch modulus K₀",
                 "S": "Segment elasticity S"}
        rows = [(names[k], q(v, units[k])) for k, v in fit.parameters.items()]
        rows.append(("R² of the fit", f"{fit.r2:.5f}"))
        peaks = self._peaks(centres, counts)
        if peaks:
            rows.append(("Histogram peaks L", ", ".join(q(p, "m", 3) for p in peaks)))
            if len(peaks) > 1:
                rows.append(("ΔL between peaks", ", ".join(q(b - a, "m", 3) for a, b in zip(peaks, peaks[1:]))))
        return rows

    @staticmethod
    def _peaks(centres: np.ndarray, counts: np.ndarray) -> list[float]:
        """The peaks of the histogram: local maxima above twice its mean and a quarter of its highest, at least 3 bins
        apart (the ten highest, in order)."""
        if counts.size < 3:
            return []
        level = max(2.0 * float(np.mean(counts)), 0.25 * float(np.max(counts)))
        found = []
        for k in range(1, len(counts) - 1):
            if counts[k] >= level and counts[k] >= counts[k - 1] and counts[k] > counts[k + 1]:
                if not found or k - found[-1] >= 3:
                    found.append(k)
                elif counts[k] > counts[found[-1]]:
                    found[-1] = k
        found = sorted(sorted(found, key=lambda k: -counts[k])[:10])
        return [float(centres[k]) for k in found]

    def create(self) -> SpectrumData | None:
        fit = getattr(self, "_fit", None)
        if fit is None:
            return None
        if fit.model.startswith("wlc"):
            curves = [("Pulling force", fit.extension, fit.force, "N"), ("Fit", fit.extension, fit.fitted, "N")]
        else:
            curves = [("Pulling force", fit.extension, fit.force, "N"), ("Fit", fit.fitted, fit.force, "N")]
        return curves_dataset(f"{self.dataset.name} (polymer stretch, {fit.model})", "Extension", "m", curves,
                              self.dataset, {k: (v, "m") for k, v in fit.parameters.items() if k in ("L", "P", "b")})


# ============================================================================ dynamic force spectroscopy
DFS_HELP = """
<h3>Dynamic force spectroscopy</h3>
<p><b>What it does</b><br>
Fits the rupture force of bonds against the loading rate r (a window of curves: the rupture forces in N against the
loading rates in N/s — e.g. from <i>Events of all curve windows</i> of Adhesion and unbinding events): the
<b>Bell–Evans</b> model of the most probable force F* = (k<sub>B</sub>T/x<sub>β</sub>)·ln(r·x<sub>β</sub>/(k<sub>off</sub>
k<sub>B</sub>T)) — a line against ln r — or <b>Dudko–Hummer–Szabo</b>'s mean force for a cusp (ν = 1/2) or a
linear-cubic (ν = 2/3) free energy, which also gives the height ΔG of the barrier: the distance x<sub>β</sub> to the
transition state, the off rate k<sub>off</sub> at zero force (the bond's lifetime 1/k<sub>off</sub>).  The ruptures can
be grouped in bins of log r (their mean force each).</p>
"""


class DFSPanel(NanoPanel):
    TITLE = "Dynamic force spectroscopy"
    HELP = DFS_HELP
    KEY = "dfs"
    INPUT = "curves"
    GRAPHS = (("Loading rate r", "N/s", "Rupture force", "N"),)

    def build(self) -> None:
        self.curves = []
        for channel in self.window.dataset.channels:
            x, y, name, unit = self.window.curve(channel)
            self.curves.append((name, np.asarray(x, dtype=float), np.asarray(y, dtype=float), unit))
        self.combo_curve2 = QtWidgets.QComboBox()
        for k, (name, _x, _y, unit) in enumerate(self.curves):
            self.combo_curve2.addItem(f"{name} ({unit})", k)
        self.combo_curve2.setToolTip("The rupture forces (N) against the loading rates (the window's X, N/s)")
        self.combo_model = _combo(nm.DFS_MODELS, self.own("model", "bell", str), "The model")
        self.spin_temperature = _spin(-273.0, 500.0, self.own("temperature", 25.0), 1, " °C", "Temperature")
        self.spin_bins = QtWidgets.QSpinBox()
        self.spin_bins.setRange(0, 100)
        self.spin_bins.setValue(int(self.own("bins", 0, int)))
        self.spin_bins.setSpecialValueText("none")
        self.spin_bins.setToolTip("Bins of log(loading rate): the mean force of each fitted (none: every rupture)")
        for label, widget in (("Ruptures:", self.combo_curve2), ("Model:", self.combo_model),
                              ("Temperature:", self.spin_temperature), ("Bins:", self.spin_bins)):
            self.form.addRow(label, widget)
        for widget, key in ((self.combo_model, "model"), (self.spin_temperature, "temperature"),
                            (self.spin_bins, "bins")):
            self.keep(widget, key)
        self.watch(self.combo_curve2)

    def compute(self) -> list[tuple[str, str]]:
        name, rate, force, unit = self.curves[self.combo_curve2.currentData()]
        if unit != "N":
            raise ValueError("The ruptures must be forces (N)")
        bins = self.spin_bins.value()
        temperature = self.spin_temperature.value() + 273.15
        r, f = rate, force
        if bins:
            r, f, _spread = nm.bin_by_rate(rate, force, bins)
        fit = nm.fit_dfs(r, f, self.combo_model.currentData(), temperature)
        self.clear_graphs()
        graph = self.graphs[0]
        graph.setLogMode(True, False)
        ok = (rate > 0) & np.isfinite(force)
        self.plot_curve(graph, rate[ok], force[ok], GREY, "ruptures", symbol="o")
        if bins:
            self.plot_curve(graph, r, f, BLUE, "binned", symbol="s")
        grid = np.logspace(np.log10(np.min(fit.rate)), np.log10(np.max(fit.rate)), 200)
        model = self.combo_model.currentData()
        curve = (nm.bell_evans_force(grid, fit.distance, fit.off_rate, temperature) if model == "bell" else
                 nm.dhs_force(grid, fit.distance, fit.off_rate, fit.barrier, 0.5 if model == "dhs_cusp" else 2 / 3,
                              temperature))
        self.plot_curve(graph, grid, curve, RED, "fit", 2.0)
        self._fit = (grid, curve)
        rows = [("Distance x_β", q(fit.distance, "m")), ("Off rate k_off", f"{fit.off_rate:.4g} 1/s"),
                ("Lifetime 1/k_off", q(1.0 / fit.off_rate, "s"))]
        if math.isfinite(fit.barrier):
            rows.append(("Barrier ΔG", f"{fit.barrier / (nm.KB * temperature):.4g} kBT "
                                       f"({fit.barrier / 4184 * 6.02214076e23:.4g} kcal/mol)"))
        rows.append(("R² of the fit", f"{fit.r2:.5f}"))
        return rows

    def create(self) -> SpectrumData | None:
        grid, curve = getattr(self, "_fit", (None, None))
        if grid is None:
            return None
        return curves_dataset(f"{self.dataset.name} ({self.combo_model.currentText()} fit)", "Loading rate", "N/s",
                              [("Rupture force (fit)", grid, curve, "N")], self.dataset)


# ============================================================================ energy
ENERGY_HELP = """
<h3>Energy dissipation</h3>
<p><b>What it does</b><br>
The energies of a force curve: the <b>dissipated energy</b> (the area between approach and retract against the base's
travel — the cantilever's elastic energy, recovered, cancels), the <b>work of indentation</b> ∫F dx of the approach in
contact, the <b>elastic work</b> given back by the sample on the retract while it pushes, the <b>work of adhesion</b>,
and the <b>plasticity index</b> (indentation − elastic)/indentation: 0 for an elastic sample, 1 for a plastic one
(for viscoelastic samples the share of the energy lost).  <i>All curve windows</i>: every window with the same
curve.</p>
"""


class EnergyPanel(NanoPanel):
    TITLE = "Energy dissipation"
    HELP = ENERGY_HELP
    KEY = "energy"
    SEGMENTS = ("forward", "backward")
    GRAPHS = (("Tip position (from the contact)", "m", "Force", "N"),)

    def build(self) -> None:
        self.btn_all = QtWidgets.QPushButton("All curve windows")
        self.btn_all.setToolTip("The energies of every window with the same curve, in a window")
        self.btn_all.clicked.connect(self.all_windows)
        self.form.addRow(self.btn_all)

    def compute(self) -> list[tuple[str, str]]:
        approach, retract = self.segments()
        xc = self.contact(approach)
        result = nm.energies(approach, retract)
        self.clear_graphs()
        graph = self.graphs[0]
        a = self.plot_curve(graph, approach.x - xc, approach.force, BLUE, "approach")
        r = self.plot_curve(graph, retract.x - xc, retract.force, RED, "retract")
        graph.addItem(pg.FillBetweenItem(a, r, brush=pg.mkBrush(250, 200, 60, 60)))
        self._result = result
        joule_ev = 1.0 / 1.602176634e-19
        return [("Dissipated energy", f"{q(result.dissipated, 'J')} ({result.dissipated * joule_ev:.4g} eV)"),
                ("Work of indentation", q(result.indentation_work, "J")),
                ("Elastic work", q(result.elastic_work, "J")), ("Work of adhesion", q(result.adhesion_work, "J")),
                ("Plasticity index", f"{result.plasticity:.4g}")]

    def all_windows(self) -> None:
        rows = []
        for window in self.windows_alike():
            parts = force_channels(window)[self.combo_curve.currentData()]
            if not {"forward", "backward"} <= set(parts):
                continue
            unit = next(iter(parts.values()))[2]
            k, s = self.spring(), self.spin_s.value() * NM
            fraction, order = self.spin_fraction.value() / 100, int(self.combo_order.currentData())
            try:
                approach = nm.prepare(*parts["forward"][:2], unit, k, s, fraction=fraction, order=order)
                retract = nm.prepare(*parts["backward"][:2], unit, k, s, sign=approach.sign, fraction=fraction,
                                     order=order)
                rows.append((window.dataset.name, nm.energies(approach, retract)))
            except ValueError:
                continue
        if not rows:
            return
        fields = (("Dissipated energy", "dissipated", "J"), ("Work of indentation", "indentation_work", "J"),
                  ("Elastic work", "elastic_work", "J"), ("Plasticity index", "plasticity", ""))
        channels = [Channel(name=name, unit=unit, data=np.array([getattr(r, attr) for _n, r in rows]))
                    for name, attr, unit in fields]
        dataset = SpectrumData(name=f"Energies of {len(rows)} curves", source_path=self.dataset.source_path,
                               source_format="Nanomechanical analysis", channels=channels, metadata={},
                               info={"Curves": "; ".join(f"{k}: {n}" for k, (n, _r) in enumerate(rows, start=1))},
                               x=Axis(name="Curve", unit="", values=np.arange(1, len(rows) + 1, dtype=float)))
        self.open_dataset.emit(dataset, {"shown": [True] + [False] * (len(channels) - 1)})


# ============================================================================ Ting
TING_HELP = """
<h3>Viscoelastic fit (Ting)</h3>
<p><b>What it does</b><br>
Fits a relaxation modulus E(t) to the whole indentation — approach and retract — with Ting's solution for a
viscoelastic sample: while the contact grows F(t) = C·∫₀ᵗ E(t − τ)·d(δⁿ)/dτ dτ (C·δⁿ Hertz's law of the tip: 4√R/3 and
3/2 for a paraboloid, 2tanα/π and 2 for a cone…), while it shrinks the same integral up to the time t₁ of the approach
where ∫<sub>t₁</sub>ᵗ E(t − τ)·dδ/dτ dτ = 0.  The times come from the base's travel and its velocities (from the file
when written there).  The relaxation moduli: the <b>power law</b> E₀·(t/1 s)<sup>−α</sup> (cells: α the fluidity, 0
elastic, 1 fluid), the <b>standard linear solid</b> E∞ + (E₀ − E∞)·e<sup>−t/τ</sup>, the <b>two-arm Maxwell</b>
model, or an elastic E for comparison.</p>
<p><b>How to use it</b><br>
Check the velocities and the tip, choose the model and press <i>Fit</i> (the fit solves the integrals many times: a few
seconds).</p>
"""


class TingPanel(NanoPanel):
    TITLE = "Viscoelastic fit (Ting)"
    HELP = TING_HELP
    KEY = "ting"
    SEGMENTS = ("forward", "backward")
    GRAPHS = (("Time t", "s", "Force", "N"), ("Indentation δ", "m", "Force", "N"))
    AUTO = False
    COMPUTE = "Fit"

    def build(self) -> None:
        approach, retract = self.velocities()
        self.spin_v_in = _spin(0.0001, 1e6, approach * 1e6 if math.isfinite(approach) else self.common("velocity", 1.0),
                               4, " µm/s", "Velocity of the base on the approach")
        self.spin_v_out = _spin(0.0001, 1e6, retract * 1e6 if math.isfinite(retract) else self.common("velocity", 1.0),
                                4, " µm/s", "Velocity of the base on the retract")
        self.combo_model = _combo(nm.RELAXATION_MODELS, self.own("model", "power", str), "The relaxation modulus")
        self.combo_tip = _combo({"paraboloid": "Paraboloid (sphere)", "cone": "Cone", "pyramid": "Four-sided pyramid",
                                 "punch": "Flat punch"}, self.own("tip", "paraboloid", str), "The shape of the tip")
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(100, 2000)
        self.spin_points.setValue(int(self.own("points", 300, int)))
        self.spin_points.setToolTip("The indentation resampled on this many times (more: slower, more exact)")
        for label, widget in (("Approach velocity:", self.spin_v_in), ("Retract velocity:", self.spin_v_out),
                              ("Model:", self.combo_model), ("Tip:", self.combo_tip), ("Points:", self.spin_points)):
            self.form.addRow(label, widget)
        self.tip = TipFields(self, self.form)
        for widget, key in ((self.combo_model, "model"), (self.combo_tip, "tip"), (self.spin_points, "points")):
            self.keep(widget, key)
        self.watch(self.spin_v_in, self.spin_v_out)
        self.combo_tip.currentIndexChanged.connect(self._tip_changed)

    def after_build(self) -> None:
        self._tip_changed()

    def _tip_changed(self, *_args) -> None:
        tip = self.combo_tip.currentData()
        self.tip.show_for({"paraboloid": ("R",), "cone": ("angle",), "pyramid": ("angle",), "punch": ("a",)}[tip])

    def indentation(self):
        """(times, indentation, force) of the contact, uniform times."""
        approach, retract = self.segments()
        xc = self.contact(approach)
        v_in, v_out = self.spin_v_in.value() * 1e-6, self.spin_v_out.value() * 1e-6
        oa = np.argsort(approach.p)
        pa, xa, fa = approach.p[oa], approach.x[oa], approach.force[oa]
        orr = np.argsort(-retract.p)
        pr, xr, fr = retract.p[orr], retract.x[orr], retract.force[orr]
        ta = (pa - pa[0]) / v_in
        tr = ta[-1] + (pr[0] - pr) / v_out
        times = np.concatenate([ta, tr])
        x = np.concatenate([xa, xr])
        f = np.concatenate([fa, fr])
        delta = x - xc
        inside = np.nonzero(delta > 0)[0]
        if inside.size < 10:
            raise ValueError("Too few points in contact")
        first, last = int(inside[0]), int(inside[-1])
        keep = slice(max(first - 1, 0), last + 1)
        t, d, f = times[keep], np.clip(delta[keep], 0, None), f[keep]
        order = np.argsort(t, kind="stable")
        grid, (d, f) = nm.uniform_time(t[order], [d[order], f[order]], self.spin_points.value())
        return grid, d, f

    def preview(self) -> None:
        try:
            t, d, f = self.indentation()
        except (ValueError, KeyError) as exc:
            self.label_results.setText(f"<span style='color:#b00020'>{html.escape(str(exc))}</span>")
            return
        self.clear_graphs()
        self.plot_curve(self.graphs[0], t, f, GREY, "force")
        self.plot_curve(self.graphs[1], d, f, GREY, "force")
        self.label_results.setText("Press <b>Fit</b> to fit the relaxation modulus.")
        self.btn_create.setEnabled(False)

    def compute(self) -> list[tuple[str, str]]:
        t, d, f = self.indentation()
        model = self.combo_model.currentData()
        fit = nm.fit_ting(t, d, f, model, self.combo_tip.currentData(), self.tip.geometry(), self.tip.nu.value())
        self.clear_graphs()
        self.plot_curve(self.graphs[0], t, f, GREY, "force")
        self.plot_curve(self.graphs[0], t, fit.fitted, RED, "Ting fit", 2.0)
        self.plot_curve(self.graphs[1], d, f, GREY, "force")
        self.plot_curve(self.graphs[1], d, fit.fitted, RED, "Ting fit", 2.0)
        self._fit = fit
        units = {"E₀": "Pa", "E∞": "Pa", "E₁": "Pa", "E₂": "Pa", "E": "Pa", "τ": "s", "τ₁": "s", "τ₂": "s"}
        rows = [(name, q(value, units[name]) if name in units else f"{value:.4g}")
                for name, value in zip(nm.RELAXATION_PARAMETERS[model], fit.parameters)]
        if model == "sls":
            e0, einf, tau = fit.parameters
            rows.append(("Viscosity η = (E₀ − E∞)·τ", q((e0 - einf) * tau, "Pa·s")))
        rows.append(("R² of the fit", f"{fit.r2:.5f}"))
        return rows

    def create(self) -> SpectrumData | None:
        fit = getattr(self, "_fit", None)
        if fit is None:
            return None
        return curves_dataset(f"{self.dataset.name} (Ting fit, {fit.model})", "Time", "s",
                              [("Force", fit.time, fit.force, "N"), ("Ting fit", fit.time, fit.fitted, "N"),
                               ("Indentation", fit.time, fit.indentation, "m")], self.dataset)


# ============================================================================ relaxation and creep
RELAXATION_HELP = """
<h3>Stress relaxation and creep</h3>
<p><b>What it does</b><br>
The hold segment of an indentation, a window of curves against the time: a <b>force</b> at a constant indentation δ₀
(stress relaxation) becomes the relaxation modulus E(t) = F(t)/(C·δ₀ⁿ), an <b>indentation</b> under a constant force
F₀ (creep) the creep compliance J(t) = C·δ(t)ⁿ/F₀ (C·δⁿ: Hertz's law of the tip, ν included).  Fitted: a power law, the
standard linear solid or a two-arm Maxwell model (relaxation); a power law, the standard linear solid (Kelvin–Voigt
with a spring) or Burgers' model (creep) — their moduli, viscosities and times.</p>
"""


class RelaxationPanel(NanoPanel):
    TITLE = "Stress relaxation and creep"
    HELP = RELAXATION_HELP
    KEY = "relaxation"
    INPUT = "time"
    GRAPHS = (("Time t", "s", "E(t)", "Pa"),)

    def build(self) -> None:
        self.curves = []
        for channel in self.window.dataset.channels:
            x, y, name, unit = self.window.curve(channel)
            if unit in ("N", "m"):
                self.curves.append((name, np.asarray(x, dtype=float), np.asarray(y, dtype=float), unit))
        if not self.curves:
            raise ValueError("Stress relaxation and creep need a force (N) or an indentation (m) against the time")
        self.combo_signal = QtWidgets.QComboBox()
        for k, (name, _x, _y, unit) in enumerate(self.curves):
            self.combo_signal.addItem(f"{name} ({'relaxation' if unit == 'N' else 'creep'})", k)
        self.combo_signal.setToolTip("A force (N): stress relaxation; an indentation (m): creep")
        self.combo_model = QtWidgets.QComboBox()
        self.spin_depth = _spin(0.001, 1e7, self.own("depth", 500.0), 2, " nm", "The constant indentation δ₀ of the "
                                                                              "relaxation")
        self.spin_load = _spin(0.0001, 1e9, self.own("load", 1.0), 4, " nN", "The constant force F₀ of the creep")
        self.combo_tip = _combo({"paraboloid": "Paraboloid (sphere)", "cone": "Cone", "pyramid": "Four-sided pyramid",
                                 "punch": "Flat punch"}, self.own("tip", "paraboloid", str), "The shape of the tip")
        self.spin_start = _spin(0.0, 1e6, self.own("start", 0.0), 4, " s", "Fit from this time (after the ramp)")
        self.spin_end = _spin(0.0, 1e6, self.own("end", 0.0), 4, " s", "Fit to this time (0: the end)")
        for label, widget in (("Signal:", self.combo_signal), ("Model:", self.combo_model),
                              ("Indentation δ₀:", self.spin_depth), ("Force F₀:", self.spin_load),
                              ("Tip:", self.combo_tip), ("From:", self.spin_start), ("To:", self.spin_end)):
            self.form.addRow(label, widget)
        self.tip = TipFields(self, self.form)
        for widget, key in ((self.spin_depth, "depth"), (self.spin_load, "load"), (self.combo_tip, "tip"),
                            (self.spin_start, "start"), (self.spin_end, "end")):
            self.keep(widget, key)
        self.watch(self.combo_model)
        self.combo_signal.currentIndexChanged.connect(self._signal_changed)
        self.combo_tip.currentIndexChanged.connect(self._tip_changed)

    def after_build(self) -> None:
        self._signal_changed()
        self._tip_changed()

    def _tip_changed(self, *_args) -> None:
        tip = self.combo_tip.currentData()
        self.tip.show_for({"paraboloid": ("R",), "cone": ("angle",), "pyramid": ("angle",), "punch": ("a",)}[tip])

    def _signal_changed(self, *_args) -> None:
        relaxation = self.curves[self.combo_signal.currentData()][3] == "N"
        models = nm.RELAXATION_MODELS if relaxation else nm.CREEP_MODELS
        self.combo_model.blockSignals(True)
        self.combo_model.clear()
        for key, text in models.items():
            if key != "elastic":
                self.combo_model.addItem(text, key)
        self.combo_model.setCurrentIndex(max(0, self.combo_model.findData(self.own("model", "sls", str))))
        self.combo_model.blockSignals(False)
        self.form.setRowVisible(self.spin_depth, relaxation)
        self.form.setRowVisible(self.spin_load, not relaxation)
        self.graphs[0].setLabel("left", "E(t)" if relaxation else "J(t)", units="Pa" if relaxation else "1/Pa")
        self.changed()

    def compute(self) -> list[tuple[str, str]]:
        name, t, y, unit = self.curves[self.combo_signal.currentData()]
        model = self.combo_model.currentData()
        self.set_own("model", model)
        use = np.isfinite(t) & np.isfinite(y) & (t >= self.spin_start.value())
        if self.spin_end.value() > 0:
            use &= t <= self.spin_end.value()
        if use.sum() < 5:
            raise ValueError("Too few points in the time range")
        tip, geometry, nu = self.combo_tip.currentData(), self.tip.geometry(), self.tip.nu.value()
        if unit == "N":
            params, data, fitted, r2 = nm.fit_relaxation(t[use], y[use], self.spin_depth.value() * NM, tip, geometry,
                                                         nu, model)
            names = nm.RELAXATION_PARAMETERS[model]
        else:
            params, data, fitted, r2 = nm.fit_creep(t[use], y[use], self.spin_load.value() * 1e-9, tip, geometry, nu,
                                                    model)
            names = nm.CREEP_PARAMETERS[model]
        self.clear_graphs()
        tt = t[use] - t[use][0]
        self.plot_curve(self.graphs[0], tt, data, GREY, "E(t)" if unit == "N" else "J(t)")
        self.plot_curve(self.graphs[0], tt, fitted, RED, "fit", 2.0)
        self._data = (tt, data, fitted, unit)
        units = {"E₀": "Pa", "E∞": "Pa", "E₁": "Pa", "E₂": "Pa", "τ": "s", "τ₁": "s", "τ₂": "s", "η₁": "Pa·s",
                 "J₀": "1/Pa"}
        rows = [(n, q(v, units[n]) if n in units else f"{v:.4g}") for n, v in zip(names, params)]
        if unit == "N" and model == "sls":
            rows.append(("Viscosity η = (E₀ − E∞)·τ", q((params[0] - params[1]) * params[2], "Pa·s")))
        if unit == "m" and model in ("sls", "burgers"):
            e2, tau = (params[1], params[2]) if model == "sls" else (params[2], params[3])
            rows.append(("Viscosity η₂ = E₂·τ", q(e2 * tau, "Pa·s")))
        rows.append(("R² of the fit", f"{r2:.5f}"))
        return rows

    def create(self) -> SpectrumData | None:
        data = getattr(self, "_data", None)
        if data is None:
            return None
        t, values, fitted, unit = data
        quantity, si = ("Relaxation modulus", "Pa") if unit == "N" else ("Creep compliance", "1/Pa")
        return curves_dataset(f"{self.dataset.name} ({quantity.lower()})", "Time", "s",
                              [(quantity, t, values, si), (f"{quantity} (fit)", t, fitted, si)], self.dataset)


# ============================================================================ microrheology
MICRORHEOLOGY_HELP = """
<h3>Microrheology (oscillations)</h3>
<p><b>What it does</b><br>
Small oscillations of the indentation about δ₀ at several frequencies — windows of curves against the time with the
force (N) and the displacement (m): the complex amplitudes of both at the drive frequency (the strongest of the
displacement's spectrum) give F̃/δ̃; the hydrodynamic drag of the cantilever iω·b(0) subtracted, divided by the slope of
Hertz's law at δ₀, the complex modulus E*(ω) = (1 − ν²)·(F̃/δ̃ − iωb(0))/g′(δ₀): the storage modulus E′, the loss
modulus E″ and the loss tangent E″/E′ against the frequency.  A displacement of the base (piezo) is corrected by the
cantilever's bending (δ = Z − F/k).  The <b>structural damping model</b> E₀·(f/1 Hz)<sup>α</sup>·(1 + i·tan(πα/2))·
Γ(1 − α)·cos(πα/2) + i·2πf·μ can be fitted (cells: α ≈ 0.1–0.3).</p>
<p><b>How to use it</b><br>
Tick the windows of the oscillations (one per frequency), choose the force and displacement curves, the operating
indentation and the drag.</p>
"""


class MicrorheologyPanel(NanoPanel):
    TITLE = "Microrheology (oscillations)"
    HELP = MICRORHEOLOGY_HELP
    KEY = "microrheology"
    INPUT = "time"
    GRAPHS = (("Frequency f", "Hz", "Modulus", "Pa"), ("Frequency f", "Hz", "Loss tangent", ""))

    def build(self) -> None:
        names = [c.name for c in self.window.dataset.channels]
        units = {c.name: c.unit for c in self.window.dataset.channels}
        self.combo_force = QtWidgets.QComboBox()
        self.combo_move = QtWidgets.QComboBox()
        for name in dict.fromkeys(names):
            if units[name] == "N":
                self.combo_force.addItem(name, name)
            if units[name] == "m":
                self.combo_move.addItem(name, name)
        if not self.combo_force.count() or not self.combo_move.count():
            raise ValueError("Microrheology needs a force (N) and a displacement (m) against the time")
        self.combo_kind = _combo({"piezo": "Base (piezo): corrected by F/k", "indentation": "Indentation"},
                                 self.own("kind", "piezo", str), "What the displacement is")
        self.spin_k = _spin(0.0001, 1e4, self.common("spring", 0.1), 5, " N/m", "Spring constant (the bending "
                                                                                "correction of a piezo displacement)")
        self.spin_depth = _spin(0.001, 1e7, self.own("depth", 500.0), 2, " nm", "Operating indentation δ₀ (the centre "
                                                                              "of the oscillations)")
        self.spin_drag = _spin(0.0, 1e6, self.own("drag", 0.0), 4, " µN·s/m", "Hydrodynamic drag b(0) of the "
                               "cantilever at the surface (from b(h) extrapolated; 0: none)")
        self.combo_tip = _combo({"paraboloid": "Paraboloid (sphere)", "cone": "Cone", "pyramid": "Four-sided pyramid",
                                 "punch": "Flat punch"}, self.own("tip", "paraboloid", str), "The shape of the tip")
        self.check_damping = QtWidgets.QCheckBox("Fit the structural damping model")
        self.check_damping.setChecked(bool(self.own("damping", True, bool)))
        self.list_windows = QtWidgets.QListWidget()
        self.list_windows.setToolTip("The windows of the oscillations (one per frequency)")
        self.list_windows.setMaximumHeight(120)
        for window in [self.window] + [w for w in self._others() if w is not self.window]:
            if isinstance(window, SpectrumWindow) and window.dataset.x.unit == "s":
                item = QtWidgets.QListWidgetItem(window.dataset.name)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, window)
                item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.CheckState.Checked)
                self.list_windows.addItem(item)
        for label, widget in (("Windows:", self.list_windows), ("Force:", self.combo_force),
                              ("Displacement:", self.combo_move), ("It is the:", self.combo_kind),
                              ("Spring constant k:", self.spin_k), ("Indentation δ₀:", self.spin_depth),
                              ("Drag b(0):", self.spin_drag), ("Tip:", self.combo_tip), ("", self.check_damping)):
            self.form.addRow(label, widget)
        self.tip = TipFields(self, self.form)
        for widget, key in ((self.combo_kind, "kind"), (self.spin_depth, "depth"), (self.spin_drag, "drag"),
                            (self.combo_tip, "tip"), (self.check_damping, "damping")):
            self.keep(widget, key)
        self.spin_k.valueChanged.connect(lambda value: self.set_common("spring", value))
        self.watch(self.combo_force, self.combo_move, self.spin_k)
        self.list_windows.itemChanged.connect(self.changed)
        self.combo_tip.currentIndexChanged.connect(self._tip_changed)

    def after_build(self) -> None:
        self._tip_changed()

    def _tip_changed(self, *_args) -> None:
        tip = self.combo_tip.currentData()
        self.tip.show_for({"paraboloid": ("R",), "cone": ("angle",), "pyramid": ("angle",), "punch": ("a",)}[tip])

    def compute(self) -> list[tuple[str, str]]:
        points = []
        for k in range(self.list_windows.count()):
            item = self.list_windows.item(k)
            if item.checkState() != QtCore.Qt.CheckState.Checked:
                continue
            window = item.data(QtCore.Qt.ItemDataRole.UserRole)
            channels = {c.name: c for c in window.dataset.channels}
            if self.combo_force.currentData() not in channels or self.combo_move.currentData() not in channels:
                continue
            t, force, _n, _u = window.curve(channels[self.combo_force.currentData()])
            t2, move, _n, _u = window.curve(channels[self.combo_move.currentData()])
            move = np.interp(t, t2, move)
            if self.combo_kind.currentData() == "piezo":
                move = move - force / self.spin_k.value()
            frequency, ratio, f_amp, d_amp = nm.oscillation_ratio(t, force, move)
            modulus = nm.complex_modulus(ratio, frequency, self.spin_depth.value() * NM, self.combo_tip.currentData(),
                                         self.tip.geometry(), self.tip.nu.value(), self.spin_drag.value() * 1e-6)
            points.append((frequency, modulus, f_amp, d_amp, window.dataset.name))
        if not points:
            raise ValueError("No window of oscillations with these curves")
        points.sort(key=lambda p: p[0])
        f = np.array([p[0] for p in points])
        e = np.array([p[1] for p in points])
        self.clear_graphs()
        modulus, loss = self.graphs
        modulus.setLogMode(True, True)
        loss.setLogMode(True, False)
        self.plot_curve(modulus, f, np.abs(e.real), BLUE, "E′ (storage)", symbol="o")
        self.plot_curve(modulus, f, np.abs(e.imag), RED, "E″ (loss)", symbol="s")
        self.plot_curve(loss, f, e.imag / e.real, GREEN, "E″/E′", symbol="o")
        rows = []
        self._points = (f, e)
        if self.check_damping.isChecked() and len(f) >= 3:
            try:
                e0, alpha, mu, fitted = nm.fit_damping(f, e)
                grid = np.logspace(np.log10(f.min()), np.log10(f.max()), 100)
                model = nm.damping_model(grid, e0, alpha, mu)
                self.plot_curve(modulus, grid, np.abs(model.real), BLUE, "E′ model", 1.2, dashed=True)
                self.plot_curve(modulus, grid, np.abs(model.imag), RED, "E″ model", 1.2, dashed=True)
                rows += [("E₀ (at 1 Hz)", q(e0, "Pa")), ("Exponent α", f"{alpha:.4g}"), ("Viscous term μ", q(mu, "Pa·s"))]
            except (ValueError, RuntimeError):
                pass
        for frequency, value, f_amp, d_amp, name in points:
            rows.append((f"{q(frequency, 'Hz')} ({name})", f"E′ {q(value.real, 'Pa')}, E″ {q(value.imag, 'Pa')}, "
                                                          f"tan φ {value.imag / value.real:.3g}"))
        return rows

    def create(self) -> SpectrumData | None:
        points = getattr(self, "_points", None)
        if points is None:
            return None
        f, e = points
        return curves_dataset(f"{self.dataset.name} (complex modulus)", "Frequency", "Hz",
                              [("Storage modulus E′", f, e.real, "Pa"), ("Loss modulus E″", f, e.imag, "Pa"),
                               ("Loss tangent", f, e.imag / e.real, "")], self.dataset)


# ============================================================================ force maps
FORCE_MAP_HELP = """
<h3>Force volume maps</h3>
<p><b>What it does</b><br>
Analyses every curve of a force map (a grid of deflection curves against Z) and makes maps of: the <b>contact height</b>
(the topography at zero force), the <b>Young's modulus</b> (the contact model linearised: F<sup>1/n</sup> against the
tip position is a line, its slope the modulus and its zero the contact point), the <b>adhesion</b> (the pull-off force
of the retract), the <b>deformation</b> (the indentation at the largest force), the <b>stiffness</b> (the slope of the
approach in contact), the <b>largest force</b>, the <b>dissipation</b> (the area between approach and retract) and the
R² of the fit.</p>
<p><b>How to use it</b><br>
Choose the curve, the cantilever, the model and its tip and the part of the force fitted; press <i>Compute</i>.
<i>Create window</i> opens the maps as the channels of an image (its frame: the map's).</p>
"""


class ForceMapPanel(NanoPanel):
    TITLE = "Force volume maps"
    HELP = FORCE_MAP_HELP
    KEY = "forcemap"
    INPUT = "map"
    GRAPHS = (("Indentation δ", "m", "Force", "N"),)
    AUTO = False

    def build(self) -> None:
        ds: GridData = self.dataset
        self.channels = [c for c in ds.channels if c.unit in FORCE_UNITS]
        names = list(dict.fromkeys(c.name for c in self.channels))
        names.sort(key=lambda n: -_score(n, next(c.unit for c in self.channels if c.name == n)))
        self.combo_curve = QtWidgets.QComboBox()
        for name in names:
            unit = next(c.unit for c in self.channels if c.name == name)
            self.combo_curve.addItem(f"{name} ({unit})", name)
        spring = self.header(("spring", "constant"), ("N/m",))
        self.spin_k = _spin(0.0, 1e4, spring if math.isfinite(spring) else self.common("spring", 0.0), 5, " N/m",
                            "Spring constant (from the file, else the last one; 0: unknown — no bending correction)",
                            0.01)
        self.spin_k.setSpecialValueText("unknown")
        sensitivity = self.header(("sensitivity",), ("m/V",))
        self.spin_s = _spin(0.001, 1e6, sensitivity / NM if math.isfinite(sensitivity)
                            else self.common("sensitivity", 50.0), 3, " nm/V", "Deflection sensitivity")
        self.spin_fraction = _spin(2.0, 90.0, self.common("fraction", 30.0), 0, " %", "Baseline part of the travel", 5.0)
        self.spin_factor = _spin(1.0, 100.0, self.common("factor", 5.0), 1, " × noise", "Contact: the force above the "
                                 "baseline noise")
        models = {k: m.name for k, m in nm.MODELS.items()}
        self.combo_model = _combo(models, self.own("model", "paraboloid", str), "The contact model")
        self.spin_low = _spin(0.0, 99.0, self.own("low", 5.0), 0, " %", "Fit from this fraction of the largest force", 5)
        self.spin_high = _spin(1.0, 100.0, self.own("high", 95.0), 0, " %", "Fit to this fraction of the largest force",
                               5)
        self.combo_show = _combo({k: v[0] for k, v in nm.MAP_QUANTITIES.items()}, self.own("show", "modulus", str),
                                 "The map shown")
        for label, widget in (("Curve:", self.combo_curve), ("Spring constant k:", self.spin_k),
                              ("Deflection sensitivity:", self.spin_s), ("Baseline part:", self.spin_fraction),
                              ("Contact threshold:", self.spin_factor), ("Model:", self.combo_model)):
            self.form.addRow(label, widget)
        self.tip = TipFields(self, self.form)
        self.form.addRow("Force from:", self.spin_low)
        self.form.addRow("Force to:", self.spin_high)
        self.form.addRow("Map shown:", self.combo_show)
        self.picture = ImagePreview(300)
        self.lut = colormaps.lookup_table(getattr(self.window, "colormap_name", colormaps.DEFAULT_COLORMAP))
        self.form.addRow(self.picture)
        for widget, key in ((self.spin_k, "spring"), (self.spin_s, "sensitivity"), (self.spin_fraction, "fraction"),
                            (self.spin_factor, "factor")):
            widget.valueChanged.connect(lambda value, key=key: self.set_common(key, value))
        for widget, key in ((self.combo_model, "model"), (self.spin_low, "low"), (self.spin_high, "high")):
            self.keep(widget, key)
        self.combo_show.currentIndexChanged.connect(self.show_map)
        self.combo_show.currentIndexChanged.connect(lambda *_: self.set_own("show", self.combo_show.currentData()))
        self.combo_model.currentIndexChanged.connect(self._model_changed)
        self.maps: dict[str, np.ndarray] = {}

    def after_build(self) -> None:
        self._model_changed()

    def _model_changed(self, *_args) -> None:
        self.tip.show_for(nm.MODELS[self.combo_model.currentData()].geometry)

    def _cubes(self):
        name = self.combo_curve.currentData()
        forward = next((c for c in self.channels if c.name == name and c.direction != "backward"), None)
        backward = next((c for c in self.channels if c.name == name and c.direction == "backward"), None)
        return forward, backward

    def settings(self) -> dict:
        return {"spring": self.spin_k.value() or None, "sensitivity": self.spin_s.value() * NM,
                "fraction": self.spin_fraction.value() / 100, "order": int(self.common("order", 1, int)),
                "factor": self.spin_factor.value(), "model": self.combo_model.currentData(),
                "geometry": self.tip.geometry(), "nu": self.tip.nu.value(),
                "force_range": (self.spin_low.value() / 100, self.spin_high.value() / 100)}

    def preview(self) -> None:
        forward, _backward = self._cubes()
        self.clear_graphs()
        if forward is None:
            return
        rows, cols = forward.data.shape[:2]
        z = self.dataset.sweep.values
        curve = forward.data[rows // 2, cols // 2]
        try:
            seg = nm.prepare(z, curve, forward.unit, self.spin_k.value() or None, self.spin_s.value() * NM,
                             fraction=self.spin_fraction.value() / 100)
            x, f = nm.approach_order(seg)
            xc = nm.contact_threshold(x, f, seg.noise, self.spin_factor.value())
            self.plot_curve(self.graphs[0], x - xc, f, GREY, f"curve [{rows // 2}, {cols // 2}]")
        except ValueError as exc:
            self.label_results.setText(f"<span style='color:#b00020'>{html.escape(str(exc))}</span>")
            return
        if not self.maps:
            self.label_results.setText("Press <b>Compute</b> to analyse every curve of the map.")
            self.btn_create.setEnabled(False)

    def compute(self) -> list[tuple[str, str]]:
        forward, backward = self._cubes()
        if forward is None:
            raise ValueError("No approach curves")
        z = self.dataset.sweep.values
        rows, cols = forward.data.shape[:2]
        progress = QtWidgets.QProgressDialog("Analysing the curves…", "Stop", 0, rows * cols, self)
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(400)

        def step(done: int, total: int) -> bool:
            progress.setValue(done)
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        try:
            self.maps = nm.map_analysis(z, forward.data, backward.data if backward is not None else None, forward.unit,
                                        self.settings(), step)
        finally:
            progress.close()
        self.show_map()
        self.preview()
        rows_out = []
        for key, (name, unit) in nm.MAP_QUANTITIES.items():
            values = self.maps[key]
            finite = values[np.isfinite(values)]
            if finite.size:
                text = (f"{finite.mean():.4g} ± {finite.std():.3g}" if not unit else
                        f"{q(float(np.mean(finite)), unit)} ± {q(float(np.std(finite)), unit, 3)}")
                rows_out.append((f"{name} (mean ± sd)", text))
        rows_out.append(("Curves analysed", f"{int(np.isfinite(self.maps['force']).sum())} of {rows * cols}"))
        return rows_out

    def show_map(self, *_args) -> None:
        values = self.maps.get(self.combo_show.currentData())
        if values is None:
            return
        self.picture.set_data(values, self.lut, levels=analysis_levels(values))

    def create(self) -> ImageData | None:
        if not self.maps:
            return None
        ds: GridData = self.dataset
        channels = [Channel(name=name, unit=unit, data=self.maps[key].copy(),
                            meta={"Processing": f"force volume analysis ({self.combo_model.currentText()})"})
                    for key, (name, unit) in nm.MAP_QUANTITIES.items()]
        return ImageData(name=f"{ds.name} (nanomechanical maps)", source_path=ds.source_path,
                         source_format=ds.source_format, channels=channels, metadata=dict(ds.metadata),
                         info=dict(ds.info), x_size=ds.x_size or float(ds.shape[1]),
                         y_size=ds.y_size or float(ds.shape[0]), x_offset=ds.x_offset, y_offset=ds.y_offset,
                         angle=ds.angle, xy_unit=ds.xy_unit if ds.x_size else "")


# ============================================================================ the list
NANO_TOOLS: dict[str, tuple[type[NanoPanel], str, str]] = {
    "conversion": (ConversionPanel, "Force curve &conversion...",
                   "Force against the tip–sample separation or the indentation: the deflection as a force, the baseline "
                   "subtracted, the cantilever's bending corrected, the contact point found"),
    "calibration": (CalibrationPanel, "Cantilever c&alibration...",
                    "The deflection sensitivity from a curve on a hard sample, the spring constant from the thermal "
                    "noise or by Sader's method — then used by the other tools"),
    "modulus": (ModulusPanel, "&Elastic modulus...",
                "Young's modulus: Hertz, sphere, cone, pyramid, flat punch, thin films, DMT, JKR — the elasticity "
                "spectrum, the stiffness, every window of curves at once"),
    "unloading": (UnloadingPanel, "&Unloading analysis (Oliver–Pharr)...",
                  "Oliver–Pharr: contact stiffness, contact depth and area, reduced and Young's moduli, hardness from "
                  "the unloading"),
    "adhesion": (AdhesionPanel, "&Adhesion and unbinding events...",
                 "Pull-off force, work of adhesion, detachment, unbinding events with their loading rates, surface "
                 "energy and Tabor's parameter"),
    "polymer": (PolymerPanel, "&Polymer stretching (WLC / FJC)...",
                "Worm-like and freely jointed chain fits of a stretch of the retract, the contour length transform"),
    "dfs": (DFSPanel, "&Dynamic force spectroscopy...",
            "Rupture forces against loading rates: Bell–Evans and Dudko–Hummer–Szabo — distance to the transition "
            "state, off rate, barrier"),
    "energy": (EnergyPanel, "Energy &dissipation...",
               "Dissipated energy, work of indentation, elastic work, work of adhesion and plasticity index"),
    "ting": (TingPanel, "&Viscoelastic fit (Ting)...",
             "A relaxation modulus (power law, standard linear solid, Maxwell) fitted to approach and retract with "
             "Ting's solution"),
    "relaxation": (RelaxationPanel, "Stress &relaxation and creep...",
                   "The hold of an indentation against the time: relaxation modulus or creep compliance, with their "
                   "models fitted"),
    "microrheology": (MicrorheologyPanel, "&Microrheology (oscillations)...",
                      "Storage and loss moduli and loss tangent from small oscillations at several frequencies, the "
                      "structural damping model"),
    "forcemap": (ForceMapPanel, "&Force volume maps...",
                 "Maps of a force volume: contact height, Young's modulus, adhesion, deformation, stiffness, largest "
                 "force, dissipation"),
}
