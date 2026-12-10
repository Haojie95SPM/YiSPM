# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Magnetic force microscopy: the windows of the MFM tools.

Each window takes a channel of the active image window (as processed), shows it and the result beside it with its
settings; *Create window* opens the result in a new window (the window itself unchanged).

* :class:`ForceGradientDialog` - phase / frequency shift / amplitude → force gradient
* :class:`LiftShiftDialog` - the image at another lift height
* :class:`LiftDifferenceDialog` - the lift height difference between two images
* :class:`TiltDialog` - the cantilever tilt removed (or added)
* :class:`StrayFieldDialog` - stray fields of perpendicular media (domains of the image), longitudinal media, a current
  stripe, and the force / force gradient on a tip
* :class:`TransferFunctionDialog` - the tip transfer function from a reference sample, or the field from an image
* :class:`SeparationDialog` - the magnetic signal and the rest, from two images of opposite magnetisation
* :class:`DomainDialog` - domain statistics: up / down share, walls, width, period, bubbles

The computations are in :mod:`yispm.processing.mfm`.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from ..core.data import Axis, Channel, ImageData, SpectrumData
from ..core.units import format_quantity, parse_unit
from ..processing import mfm
from . import clipboard, colormaps
from .analysis_tools import analysis_levels
from .colour_bar import set_axis_label
from .data_windows import style_plot
from .fit_tools import NumberField
from .image_tools import ImagePreview
from .tool_help import HELP_TIP, show_tool_help

NM = 1e-9


def _spin(low: float, high: float, value: float, decimals: int = 2, suffix: str = "", tip: str = "",
          step: float = 1.0) -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setDecimals(decimals)
    spin.setSingleStep(step)
    spin.setValue(value)
    spin.setSuffix(suffix)
    spin.setToolTip(tip)
    return spin


def _combo(items: dict, current=None, tip: str = "") -> QtWidgets.QComboBox:
    combo = QtWidgets.QComboBox()
    for key, text in items.items():
        combo.addItem(text, key)
    if current is not None:
        combo.setCurrentIndex(max(0, combo.findData(current)))
    combo.setToolTip(tip)
    return combo


def _graph(height: int = 170) -> pg.PlotWidget:
    graph = pg.PlotWidget(background="w")
    style_plot(graph)
    graph.setMinimumHeight(height)
    return graph


# ============================================================================ the base
class MFMDialog(QtWidgets.QDialog):
    """The window of an MFM tool (see the module's description).  Subclasses build their settings in :attr:`form`
    (:meth:`build`), compute the result in :meth:`compute` (a dict name → (2D array, unit), the first shown) and may
    describe it (:meth:`description`); :meth:`results` gives the datasets opened by *Create window*."""

    TITLE = "Magnetic force microscopy"
    HELP = ""
    KEY = "mfm"
    NEEDS_LENGTHS = True   # (an image without a frame in metres: refused)

    def __init__(self, window, parent=None, store: QtCore.QSettings | None = None, others=None):
        ds: ImageData = window.dataset
        rows, cols = ds.shape
        self.physical = ds.x_size > 0 and ds.y_size > 0 and ds.xy_unit == "m" and not ds.axes
        if self.NEEDS_LENGTHS and not self.physical:
            raise ValueError(f"{self.TITLE} needs an image with its size in metres (a scan)")
        super().__init__(parent)
        self.setWindowTitle(f"{self.TITLE} — {ds.name}")
        self.window, self.store, self.dataset = window, store, ds
        self._others = others or (lambda: [])
        self.pixel = (ds.y_size / rows, ds.x_size / cols) if self.physical else (1.0, 1.0)
        self.lut = colormaps.lookup_table(window.colormap_name, reverse=window.reversed_colours)
        self.result: dict[str, tuple[np.ndarray, str]] = {}
        self.combo_channel = QtWidgets.QComboBox()
        self.combo_channel.addItems(ds.channel_labels())
        self.combo_channel.setCurrentIndex(window.combo_channel.currentIndex())
        self.combo_channel.setToolTip("The channel of the image used (as processed)")
        self.picture = ImagePreview(300)
        self.result_picture = ImagePreview(300)
        self.form = QtWidgets.QFormLayout()
        self.form.addRow("Channel:", self.combo_channel)
        self.extra = QtWidgets.QVBoxLayout()
        self.label_note = QtWidgets.QLabel()
        self.label_note.setWordWrap(True)
        self.label_note.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label_note.setMinimumWidth(320)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_ok = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.btn_ok.setText("Create window")
        self.btn_ok.setToolTip("Open the result in a new window (this window and the image are not changed)")
        self.btn_help = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_help.setToolTip(HELP_TIP)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(lambda: show_tool_help(self, self.TITLE, self.HELP))
        self.buttons_row = QtWidgets.QHBoxLayout()
        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.update_result)
        self.build()
        left = QtWidgets.QVBoxLayout()
        left.addLayout(self.form)
        left.addLayout(self.extra)
        left.addWidget(self.label_note)
        left.addStretch(1)
        self.picture_titles = (QtWidgets.QLabel("Image"), QtWidgets.QLabel("Result"))
        pictures = QtWidgets.QGridLayout()
        for column, (label, picture) in enumerate(zip(self.picture_titles, (self.picture, self.result_picture))):
            label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            pictures.addWidget(label, 0, column)
            pictures.addWidget(picture, 1, column)
        right = QtWidgets.QVBoxLayout()
        right.addLayout(pictures)
        right.addStretch(1)
        actions = QtWidgets.QHBoxLayout()
        actions.addLayout(self.buttons_row)
        actions.addStretch(1)
        actions.addWidget(buttons)
        right.addLayout(actions)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left)
        layout.addLayout(right, 1)
        self.combo_channel.currentIndexChanged.connect(self._channel_changed)
        self._channel_changed()

    # -- for subclasses
    def build(self) -> None:
        """The settings, in :attr:`form`."""

    def compute(self) -> dict[str, tuple[np.ndarray, str]]:
        raise NotImplementedError

    def description(self) -> str:
        return ""

    def channel_changed(self) -> None:
        """The channel chosen changed (e.g. the kind of signal it is)."""

    # -- common
    def _stored(self, key: str, default, kind=float):
        return self.store.value(f"{self.KEY}/{key}", default, type=kind) if self.store is not None else default

    def _store(self, key: str, value) -> None:
        if self.store is not None:
            self.store.setValue(f"{self.KEY}/{key}", value)

    def data(self) -> np.ndarray:
        return np.asarray(self.window.processed_data(self.combo_channel.currentIndex()), dtype=float)

    def quantity(self) -> tuple[str, str]:
        return self.window.displayed_quantity(self.combo_channel.currentIndex())

    def other_images(self) -> list:
        """The other image windows of the workspace of the same number of pixels."""
        shape = self.dataset.shape
        return [w for w in self._others() if w is not self.window and getattr(w, "dataset", None) is not None
                and w.dataset.shape == shape]

    def _channel_changed(self, *_args) -> None:
        z = self.data()
        self.picture.set_data(z, self.lut, levels=analysis_levels(z))
        self.channel_changed()
        self.update_result()

    def changed(self, *_args) -> None:
        self._timer.start()

    def watch(self, *widgets) -> None:
        """Each widget's changes recompute the result."""
        for widget in widgets:
            for name in ("valueChanged", "currentIndexChanged", "toggled", "edited"):
                signal = getattr(widget, name, None)
                if signal is not None:
                    signal.connect(self.changed)
                    break

    def show_result(self, values: np.ndarray, title: str = "Result") -> None:
        self.result_picture.set_data(values, self.lut, levels=analysis_levels(values))
        self.picture_titles[1].setText(title)

    def update_result(self) -> dict | None:
        self._timer.stop()
        try:
            self.result = self.compute()
        except ValueError as exc:
            self.result = {}
            self.result_picture.set_data(np.full((2, 2), np.nan), self.lut)
            self.label_note.setText(f"<span style='color:#b00020'>{exc}</span>")
            self.btn_ok.setEnabled(False)
            return None
        if self.result:
            name, (values, _unit) = next(iter(self.result.items()))
            self.show_result(values, name)
        self.label_note.setText(self.description())
        self.btn_ok.setEnabled(bool(self.result))
        return self.result

    def note(self) -> str:
        return self.TITLE.lower()

    def image_dataset(self, channels: dict[str, tuple[np.ndarray, str]], suffix: str) -> ImageData:
        """An image of the same frame as the source with ``channels`` (name → (values, unit))."""
        processed, _state = self.window.processed_dataset()
        source = processed.channels[self.combo_channel.currentIndex()]
        meta = dict(source.meta)
        meta["Processing"] = " → ".join(t for t in (meta.get("Processing", ""), self.note()) if t)
        made = [Channel(name=name, unit=unit, data=np.array(values, dtype=float), meta=dict(meta))
                for name, (values, unit) in channels.items()]
        return dataclasses.replace(processed, name=f"{self.dataset.name} ({suffix})", channels=made)

    def results(self) -> list:
        """The datasets *Create window* opens."""
        return [self.image_dataset(self.result, self.KEY)] if self.result else []


# ===================================================================== force gradient
FORCE_GRADIENT_HELP = """
<h3>Force gradient</h3>
<p><b>What it does</b><br>
Turns the MFM signal of the lift pass — phase, frequency shift or amplitude — into the force gradient F′ = ∂F_z/∂z
acting on the tip (or F′/μ0, the quantity of the tip–sample magnetic interaction), from the cantilever's spring
constant, quality factor, resonance frequency and free amplitude.</p>
<p><b>How to use it</b></p>
<ol>
<li>Choose the channel; its <i>Signal</i> is guessed from its unit (°, rad, Hz, V or m).</li>
<li>Give the cantilever: spring constant k, quality factor Q (phase, amplitude), frequency f0 (frequency shift), free
amplitude A0 (amplitude, in the channel's unit).</li>
<li><i>Reference</i>: the signal without a force (the median of the image, its mean, or 0); <i>Sign</i>: the
convention of your instrument (an attractive gradient lowers the frequency and the phase in the free oscillation's
convention).</li>
</ol>
<p><b>Good for</b><br>
Comparing MFM images taken with different cantilevers or settings, and quantitative MFM (with the tip transfer
function).</p>
"""


class ForceGradientDialog(MFMDialog):
    """Force gradient (:func:`.mfm.force_gradient`) from the phase, frequency shift or amplitude."""

    TITLE = "Force gradient"
    HELP = FORCE_GRADIENT_HELP
    KEY = "mfm_gradient"
    NEEDS_LENGTHS = False

    def build(self) -> None:
        self.combo_signal = _combo(mfm.SIGNALS, tip="What the channel measures (guessed from its unit)")
        self.spin_k = _spin(0.001, 1000.0, self._stored("spring", 2.8), 3, " N/m", "Spring constant k", 0.1)
        self.spin_q = _spin(1.0, 1e6, self._stored("quality", 200.0), 1, "", "Quality factor Q", 10.0)
        self.spin_f0 = _spin(0.1, 1e5, self._stored("frequency", 75.0), 3, " kHz", "Resonance frequency f0", 1.0)
        self.spin_a0 = _spin(1e-6, 1e9, self._stored("amplitude", 10.0), 4, "",
                             "Free oscillation amplitude A0 (nm for an amplitude in metres, else the channel's unit)",
                             1.0)
        self.combo_sign = _combo({-1.0: "F′ = −(k/Q)·Δφ, −2k·Δf/f0 … (attractive: lower)",
                                  1.0: "F′ = +(k/Q)·Δφ, +2k·Δf/f0 … (the opposite)"},
                                 self._stored("sign", -1.0), "The sign convention of the signal")
        self.combo_reference = _combo(mfm.REFERENCES, self._stored("reference", "median", str),
                                      "The signal without a force, subtracted first")
        self.combo_output = _combo(mfm.GRADIENT_OUTPUTS, self._stored("output", "gradient", str), "What is computed")
        for text, widget in (("Signal:", self.combo_signal), ("Spring constant:", self.spin_k),
                             ("Quality factor:", self.spin_q), ("Frequency f0:", self.spin_f0),
                             ("Free amplitude A0:", self.spin_a0), ("Sign:", self.combo_sign),
                             ("Reference:", self.combo_reference), ("Result:", self.combo_output)):
            self.form.addRow(text, widget)
        self.watch(self.combo_signal, self.spin_k, self.spin_q, self.spin_f0, self.spin_a0, self.combo_sign,
                     self.combo_reference, self.combo_output)

    def channel_changed(self) -> None:
        unit = self.quantity()[1]
        self.combo_signal.blockSignals(True)
        self.combo_signal.setCurrentIndex(max(0, self.combo_signal.findData(mfm.signal_kind(unit))))
        self.combo_signal.blockSignals(False)
        self.spin_a0.setSuffix(" nm" if self._lengths() else f" {unit}" if unit else "")

    def _lengths(self) -> bool:
        """The channel's amplitude is a length (A0 then typed in nm)."""
        return parse_unit(self.quantity()[1])[1] == "m"

    def compute(self) -> dict:
        kind = self.combo_signal.currentData()
        for spin, on in ((self.spin_q, kind != "frequency"), (self.spin_f0, kind == "frequency"),
                         (self.spin_a0, kind == "amplitude")):
            spin.setEnabled(on)
        output = self.combo_output.currentData()
        values = self.data()  # (in SI: rad or °, Hz, V or m)
        a0 = self.spin_a0.value() * (NM if self._lengths() else 1.0)
        result = mfm.force_gradient(values, kind, self.spin_k.value(), self.spin_q.value(),
                                    self.spin_f0.value() * 1e3, a0, float(self.combo_sign.currentData()),
                                    self.combo_reference.currentData(), output, self.pixel[0] * self.pixel[1])
        name = {"gradient": "Force gradient", "mfm": "F′/μ0", "mfm_area": "F′/(μ0·pixel area)"}[output]
        return {name: (result, mfm.GRADIENT_UNITS[output])}

    def description(self) -> str:
        name, (values, unit) = next(iter(self.result.items()))
        finite = values[np.isfinite(values)]
        return (f"{name}: {format_quantity(float(finite.min()), unit, 4)} … {format_quantity(float(finite.max()), unit, 4)}"
                if finite.size else "")

    def note(self) -> str:
        return (f"{next(iter(self.result))} from {mfm.SIGNALS[self.combo_signal.currentData()].lower()} "
                f"(k = {self.spin_k.value():g} N/m, Q = {self.spin_q.value():g}, f0 = {self.spin_f0.value():g} kHz)")

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            for key, value in (("spring", self.spin_k.value()), ("quality", self.spin_q.value()),
                               ("frequency", self.spin_f0.value()), ("amplitude", self.spin_a0.value()),
                               ("sign", self.combo_sign.currentData()),
                               ("reference", self.combo_reference.currentData()),
                               ("output", self.combo_output.currentData())):
                self._store(key, value)
        super().done(result)


# ======================================================================= lift shift
LIFT_SHIFT_HELP = """
<h3>Lift height shift</h3>
<p><b>What it does</b><br>
Computes the image as it would be at another lift height: a magnetic stray field (and the force gradient or the phase
it gives) decays above its sources as e^{−k·z} for each spatial frequency k — farther: blurred; closer: sharpened.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Shift</i> &gt; 0 moves the image away from the sample, &lt; 0 towards it.</li>
<li>Towards the sample the fine detail grows exponentially with the noise: <i>Noise limit</i> α caps the gain (at most
1/(2√α)) — raise it when the result is noisy.  <i>Mirror the edges</i> avoids streaks from the image's edges.</li>
</ol>
<p><b>Good for</b><br>
Comparing images taken at different lift heights, removing the short-range blur, or simulating a higher lift.</p>
"""


class LiftShiftDialog(MFMDialog):
    """The image at another lift height (:func:`.mfm.shift_height`)."""

    TITLE = "Lift height shift"
    HELP = LIFT_SHIFT_HELP
    KEY = "mfm_lift"

    def build(self) -> None:
        self.spin_dz = _spin(-1000.0, 5000.0, self._stored("dz", 20.0), 2, " nm",
                             "How much higher (> 0) or lower (< 0) the image is computed", 5.0)
        self.spin_alpha = _spin(-12.0, 0.0, self._stored("alpha", -3.0), 1, "",
                                "log₁₀ of the noise limit α (towards the sample only): the gain is at most 1/(2√α)", 0.5)
        self.spin_alpha.setPrefix("α = 10^")
        self.check_mirror = QtWidgets.QCheckBox("Mirror the edges")
        self.check_mirror.setChecked(True)
        self.check_mirror.setToolTip("The image extended by its mirror images first: no streaks from its edges")
        self.form.addRow("Shift:", self.spin_dz)
        self.form.addRow("Noise limit:", self.spin_alpha)
        self.form.addRow(self.check_mirror)
        self.watch(self.spin_dz, self.spin_alpha, self.check_mirror)

    def compute(self) -> dict:
        self.spin_alpha.setEnabled(self.spin_dz.value() < 0)
        name, unit = self.quantity()
        shifted = mfm.shift_height(self.data(), self.pixel, self.spin_dz.value() * NM, 10 ** self.spin_alpha.value(),
                                   self.check_mirror.isChecked())
        return {name: (shifted, unit)}

    def description(self) -> str:
        dz = self.spin_dz.value()
        if dz < 0:
            return (f"{abs(dz):g} nm closer to the sample; the gain capped at "
                    f"{1 / (2 * math.sqrt(10 ** self.spin_alpha.value())):.3g}")
        return f"{dz:g} nm farther from the sample"

    def note(self) -> str:
        return f"lift height shifted by {self.spin_dz.value():+g} nm"

    def results(self) -> list:
        return [self.image_dataset(self.result, f"lift {self.spin_dz.value():+g} nm")] if self.result else []

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            self._store("dz", self.spin_dz.value())
            self._store("alpha", self.spin_alpha.value())
        super().done(result)


# ================================================================== lift difference
LIFT_DIFFERENCE_HELP = """
<h3>Lift height difference</h3>
<p><b>What it does</b><br>
Estimates how much higher a second image of the same area was measured: the image shifted away by Δz
(e^{−k·Δz}) that matches the second one best.  The graph shows the mismatch against Δz.</p>
<p><b>How to use it</b></p>
<ol>
<li>Choose the second image (measured higher, the same number of pixels) and the range of Δz searched.</li>
<li><i>Fit a scale factor</i> when the two images are not on one scale (another tip, gain, setpoint) — Δz is then less
precise.</li>
<li><i>Create window</i> opens this image moved by Δz and its difference from the second one.</li>
</ol>
<p><b>Good for</b><br>
Checking the lift height actually used, or the effective distance of the tip's magnetic charge from its apex (the
difference between the nominal and the fitted heights).</p>
"""


class LiftDifferenceDialog(MFMDialog):
    """The lift height difference between this image and another (:func:`.mfm.height_difference`)."""

    TITLE = "Lift height difference"
    HELP = LIFT_DIFFERENCE_HELP
    KEY = "mfm_difference"

    def build(self) -> None:
        self.found: mfm.HeightDifference | None = None
        self.images = self.other_images()
        self.combo_other = QtWidgets.QComboBox()
        for other in self.images:
            self.combo_other.addItem(other.dataset.name)
        self.combo_other.setToolTip("The image measured higher (the same number of pixels)")
        self.spin_from = _spin(-1000.0, 5000.0, self._stored("from", 0.0), 1, " nm", "Smallest Δz tried", 5.0)
        self.spin_to = _spin(-1000.0, 5000.0, self._stored("to", 100.0), 1, " nm", "Largest Δz tried", 5.0)
        self.check_scale = QtWidgets.QCheckBox("Fit a scale factor")
        self.check_scale.setToolTip("The second image may be on another scale (another tip, gain)")
        self.form.addRow("Second image:", self.combo_other)
        self.form.addRow("Δz from:", self.spin_from)
        self.form.addRow("Δz to:", self.spin_to)
        self.form.addRow(self.check_scale)
        self.graph = _graph()
        set_axis_label(self.graph.getAxis("bottom"), "Δz", "m")
        set_axis_label(self.graph.getAxis("left"), "Mismatch", "")
        self.curve = self.graph.plot(pen=pg.mkPen((30, 90, 220), width=2))
        self.mark = pg.InfiniteLine(angle=90, pen=pg.mkPen((215, 30, 30), width=1.5))
        self.graph.addItem(self.mark)
        self.extra.addWidget(self.graph)
        self.watch(self.combo_other, self.spin_from, self.spin_to, self.check_scale)

    def compute(self) -> dict:
        if not self.images:
            raise ValueError("Open a second image of the same area and number of pixels (measured higher)")
        other = self.images[max(self.combo_other.currentIndex(), 0)]
        far = np.asarray(other.processed_data(), dtype=float)
        near = self.data()
        low, high = sorted((self.spin_from.value() * NM, self.spin_to.value() * NM))
        if high <= low:
            raise ValueError("Give a range of Δz")
        self.found = mfm.height_difference(near, far, self.pixel, low, high, self.check_scale.isChecked())
        self.curve.setData(self.found.shifts, self.found.residuals)
        self.mark.setValue(self.found.shift)
        moved = self.found.scale * mfm.shift_height(near, self.pixel, self.found.shift)
        name, unit = self.quantity()
        return {"Difference (second − moved)": (far - moved, unit), f"{name} moved by Δz": (moved, unit)}

    def description(self) -> str:
        f = self.found
        scale = f", scale {f.scale:.4g}" if self.check_scale.isChecked() else ""
        edge = " — at the end of the range: widen it" if f.shift in (f.shifts[0], f.shifts[-1]) else ""
        return (f"<b>Δz = {format_quantity(f.shift, 'm', 4)}</b>{scale}; remaining mismatch "
                f"{100 * float(f.residuals.min()):.2f} %{edge}")

    def note(self) -> str:
        return f"lift height difference Δz = {format_quantity(self.found.shift, 'm', 4)}"

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            self._store("from", self.spin_from.value())
            self._store("to", self.spin_to.value())
        super().done(result)


# ============================================================================== tilt
TILT_HELP = """
<h3>Cantilever tilt</h3>
<p><b>What it does</b><br>
The cantilever usually sits tilted by 10–20° from the sample's normal: the tip senses the field's derivatives along
its own axis, not along z, which makes the contrast of a domain asymmetric (one side of it stronger).  The tool
removes that effect from the image (or adds it to a simulated one).</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Angle</i> and <i>Along</i>: the tilt and the image axis the tip leans towards (a negative angle: the other
way).</li>
<li><i>Tip</i>: a point charge (the signal: two derivatives along the axis) or a point dipole (three).</li>
<li><i>Smallest gain</i>: the correction never enhances a wave more than its inverse — raise it against noise.</li>
</ol>
<p><b>Good for</b><br>
Symmetric domain contrast before measuring domain walls or comparing with simulations.</p>
"""


class TiltDialog(MFMDialog):
    """The cantilever tilt removed or added (:func:`.mfm.tilt_correction`)."""

    TITLE = "Cantilever tilt correction"
    HELP = TILT_HELP
    KEY = "mfm_tilt"

    def build(self) -> None:
        self.spin_angle = _spin(-45.0, 45.0, self._stored("angle", 12.0), 1, "°", "The cantilever's tilt from the normal")
        self.combo_along = _combo({"x": "X (the fast scan axis)", "y": "Y"}, self._stored("along", "x", str),
                                  "The image axis the tip leans towards")
        self.combo_power = _combo(mfm.TILT_PROBES, self._stored("power", 2, int), "The tip's model")
        self.combo_mode = _combo({"remove": "Remove the tilt", "add": "Add the tilt (a tilted tip's image)"},
                                 tip="Correct a measured image, or make a simulated one look measured")
        self.spin_floor = _spin(0.01, 1.0, self._stored("floor", 0.05), 2, "",
                                "The correction enhances no wave more than 1/this", 0.01)
        for text, widget in (("Angle:", self.spin_angle), ("Along:", self.combo_along), ("Tip:", self.combo_power),
                             ("Mode:", self.combo_mode), ("Smallest gain:", self.spin_floor)):
            self.form.addRow(text, widget)
        self.watch(self.spin_angle, self.combo_along, self.combo_power, self.combo_mode, self.spin_floor)

    def compute(self) -> dict:
        undo = self.combo_mode.currentData() == "remove"
        self.spin_floor.setEnabled(undo)
        name, unit = self.quantity()
        return {name: (mfm.tilt_correction(self.data(), self.pixel, self.spin_angle.value(),
                                           self.combo_along.currentData(), int(self.combo_power.currentData()), undo,
                                           self.spin_floor.value()), unit)}

    def note(self) -> str:
        what = "removed" if self.combo_mode.currentData() == "remove" else "added"
        return f"cantilever tilt {self.spin_angle.value():g}° along {self.combo_along.currentData().upper()} {what}"

    def description(self) -> str:
        return (f"{self.note().capitalize()} — {self.combo_power.currentText().split(' (')[0].lower()}: each wave × "
                f"(cos θ − i·sin θ·k_a/k)^{int(self.combo_power.currentData())}"
                + (" inverted" if self.combo_mode.currentData() == "remove" else ""))

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            for key, value in (("angle", self.spin_angle.value()), ("along", self.combo_along.currentData()),
                               ("power", int(self.combo_power.currentData())), ("floor", self.spin_floor.value())):
                self._store(key, value)
        super().done(result)


# ======================================================================= stray field
STRAY_FIELD_HELP = """
<h3>Stray field simulation</h3>
<p><b>What it does</b><br>
Computes the magnetic stray field above a sample and the force (or force gradient) it exerts on an MFM tip, on the
image's frame and pixels: perpendicular media (the domains taken from this image), longitudinal media (bits along X),
or a stripe carrying a current.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Sample</i>: for perpendicular media the domains come from the image (up above its median, above 0, inside its
mask, or its values scaled to −1…1); give the film's thickness, M_s and optionally the wall width δ = π√(A/K).
Longitudinal media: the bits' lengths, the transition width, M_r.  A current stripe: its width, position and
current.</li>
<li><i>Height</i>: of the observation plane above the sample's surface (the lift height plus the tip's effective
charge depth).</li>
<li><i>Result</i>: H_z, H_x, ∂H_z/∂z, ∂²H_z/∂z², or the force / force gradient on a point charge, a point dipole or
a magnetised bar tip.</li>
</ol>
<p><b>Good for</b><br>
Comparing an image with what a domain pattern should give, calibrating a tip on a known sample (with the tip transfer
function), and checking the field of a current line.</p>
"""


class StrayFieldDialog(MFMDialog):
    """Stray fields (:func:`.mfm.perpendicular_field`, :func:`.mfm.parallel_field`,
    :func:`.mfm.current_stripe_field`) and the tip's response (:func:`.mfm.probe_response`)."""

    TITLE = "Stray field simulation"
    HELP = STRAY_FIELD_HELP
    KEY = "mfm_field"
    MODELS = {"perpendicular": "Perpendicular media (the domains of this image)",
              "parallel": "Longitudinal media (bits along X)", "current": "Current stripe (along Y)"}
    OUTPUTS = {**mfm.COMPONENTS, "force": "Force on the tip F_z", "gradient": "Force gradient ∂F_z/∂z"}

    def build(self) -> None:
        s = self._stored
        cols = self.dataset.shape[1]
        width = cols * self.pixel[1] / NM
        self.combo_model = _combo(self.MODELS, s("model", "perpendicular", str), "What the sample is")
        self.combo_output = _combo(self.OUTPUTS, s("output", "hz", str), "What is computed")
        self.spin_height = _spin(0.0, 1e5, s("height", 50.0), 1, " nm", "Height of the plane above the sample", 5.0)
        self.spin_thickness = _spin(0.1, 1e6, s("thickness", 20.0), 1, " nm", "Thickness of the magnetic film", 5.0)
        self.spin_ms = _spin(0.001, 1e5, s("ms", 500.0), 2, " kA/m", "Saturation / remanent magnetisation", 50.0)
        self.combo_domains = _combo({"median": "Up above the median", "zero": "Up above 0", "mask": "Up inside the mask",
                                     "values": "The values scaled to −1 … 1"}, s("domains", "median", str),
                                    "How the domains are read from the image")
        self.spin_wall = _spin(0.0, 1e4, s("wall", 0.0), 1, " nm", "Domain wall width δ = π√(A/K) (0: sharp)", 1.0)
        self.spin_a = _spin(1.0, 1e6, s("bit_a", 200.0), 1, " nm", "Length of the bits magnetised along +X", 10.0)
        self.spin_b = _spin(1.0, 1e6, s("bit_b", 200.0), 1, " nm", "Length of the bits magnetised along −X", 10.0)
        self.spin_transition = _spin(0.0, 1e4, s("transition", 10.0), 1, " nm",
                                     "Half-width a of the transitions (arctan profile)", 1.0)
        self.spin_current = _spin(-1e4, 1e4, s("current", 1.0), 3, " mA", "Current along +Y", 0.1)
        self.spin_stripe = _spin(1.0, 1e6, s("stripe", 100.0), 1, " nm", "Width of the stripe", 10.0)
        self.spin_position = _spin(-1e6, 1e6, width / 2, 1, " nm", "Centre of the stripe (X from the left edge)", 10.0)
        self.combo_probe = _combo(mfm.PROBES, s("probe", "dipole", str), "The tip's model")
        self.field_moment = NumberField(1.0, s("moment", 1e-16), 110)
        self.field_moment.setToolTip("q (A·m) of a point charge, or m (A·m²) of a point dipole")
        self.spin_tip_m = _spin(1.0, 1e5, s("tip_m", 1000.0), 1, " kA/m", "Magnetisation of the bar tip", 50.0)
        self.spin_bx = _spin(1.0, 1e5, s("bx", 50.0), 1, " nm", "Bar width along X", 5.0)
        self.spin_by = _spin(1.0, 1e5, s("by", 50.0), 1, " nm", "Bar width along Y", 5.0)
        self.spin_length = _spin(1.0, 1e6, s("length", 500.0), 1, " nm", "Bar length", 50.0)
        self.rows = {}
        for key, text, widget in (("model", "Sample:", self.combo_model), ("output", "Result:", self.combo_output),
                                  ("height", "Height:", self.spin_height),
                                  ("thickness", "Film thickness:", self.spin_thickness),
                                  ("ms", "Magnetisation:", self.spin_ms), ("domains", "Domains:", self.combo_domains),
                                  ("wall", "Wall width:", self.spin_wall), ("a", "Bits +X:", self.spin_a),
                                  ("b", "Bits −X:", self.spin_b), ("transition", "Transition:", self.spin_transition),
                                  ("current", "Current:", self.spin_current), ("stripe", "Stripe width:", self.spin_stripe),
                                  ("position", "Stripe centre:", self.spin_position),
                                  ("probe", "Tip:", self.combo_probe), ("moment", "Tip moment:", self.field_moment),
                                  ("tip_m", "Tip magnetisation:", self.spin_tip_m), ("bx", "Bar X:", self.spin_bx),
                                  ("by", "Bar Y:", self.spin_by), ("length", "Bar length:", self.spin_length)):
            self.form.addRow(text, widget)
            self.rows[key] = widget
        self.watch(*self.rows.values())

    def _show_rows(self) -> None:
        model, output = self.combo_model.currentData(), self.combo_output.currentData()
        probe = output in ("force", "gradient")
        bar = probe and self.combo_probe.currentData() == "bar"
        visible = {"thickness": model != "current", "ms": model != "current",
                   "domains": model == "perpendicular", "wall": model == "perpendicular",
                   "a": model == "parallel", "b": model == "parallel", "transition": model == "parallel",
                   "current": model == "current", "stripe": model == "current", "position": model == "current",
                   "probe": probe, "moment": probe and not bar, "tip_m": bar, "bx": bar, "by": bar, "length": bar}
        for key, on in visible.items():
            self.form.setRowVisible(self.rows[key], on)

    def field(self, component: str, offset: float = 0.0) -> np.ndarray:
        """A component of the field on the image's pixels, at the height + ``offset`` (m)."""
        model = self.combo_model.currentData()
        rows, cols = self.dataset.shape
        height = self.spin_height.value() * NM + offset
        if model == "perpendicular":
            return mfm.perpendicular_field(self._pattern, self.pixel, height, self.spin_thickness.value() * NM,
                                           self.spin_ms.value() * 1e3, component, self.spin_wall.value() * NM)
        x = (np.arange(cols) + 0.5) * self.pixel[1]
        if model == "parallel":
            line = mfm.parallel_field(x, height, self.spin_thickness.value() * NM, self.spin_ms.value() * 1e3,
                                      self.spin_a.value() * NM, self.spin_b.value() * NM,
                                      self.spin_transition.value() * NM, component)
        else:
            if height <= 0:
                raise ValueError("The height above a current stripe must be above 0")
            line = mfm.current_stripe_field(x - self.spin_position.value() * NM, height,
                                            self.spin_stripe.value() * NM, self.spin_current.value() * 1e-3, component)
        return np.tile(line, (rows, 1))

    def compute(self) -> dict:
        self._show_rows()
        model, output = self.combo_model.currentData(), self.combo_output.currentData()
        if model == "perpendicular":
            self._pattern = mfm.magnetisation_pattern(self.data(), self.combo_domains.currentData(),
                                                      getattr(self.window, "mask", None))
        if output in mfm.COMPONENTS:
            name = self.OUTPUTS[output]
            return {name: (self.field(output), mfm.COMPONENT_UNITS[output])}
        probe = self.combo_probe.currentData()
        values = mfm.probe_response(self.field, output, probe, self.field_moment.value(), self.spin_tip_m.value() * 1e3,
                                    (self.spin_bx.value() * NM, self.spin_by.value() * NM,
                                     self.spin_length.value() * NM), self.pixel, periodic=model != "current")
        return {self.OUTPUTS[output]: (values, "N" if output == "force" else "N/m")}

    def description(self) -> str:
        name, (values, unit) = next(iter(self.result.items()))
        return f"{name}: {format_quantity(float(np.min(values)), unit, 4)} … {format_quantity(float(np.max(values)), unit, 4)}"

    def note(self) -> str:
        model = self.combo_model.currentData()
        return (f"stray field simulation ({self.MODELS[model].split(' (')[0].lower()}, "
                f"{self.spin_height.value():g} nm above the sample)")

    def results(self) -> list:
        return [self.image_dataset(self.result, "stray field")] if self.result else []

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            for key, widget in (("model", self.combo_model), ("output", self.combo_output),
                                ("domains", self.combo_domains), ("probe", self.combo_probe)):
                self._store(key, widget.currentData())
            for key, spin in (("height", self.spin_height), ("thickness", self.spin_thickness), ("ms", self.spin_ms),
                              ("wall", self.spin_wall), ("bit_a", self.spin_a), ("bit_b", self.spin_b),
                              ("transition", self.spin_transition), ("current", self.spin_current),
                              ("stripe", self.spin_stripe), ("tip_m", self.spin_tip_m), ("bx", self.spin_bx),
                              ("by", self.spin_by), ("length", self.spin_length)):
                self._store(key, spin.value())
            self._store("moment", self.field_moment.value())
        super().done(result)


# ================================================================ transfer function
TRANSFER_HELP = """
<h3>Tip transfer function</h3>
<p><b>What it does</b><br>
Quantitative MFM: the tip transfer function T(k) links the stray field H of a sample to the measured signal
M = T·H (each spatial frequency).  <i>Estimate</i> finds T from an image of a reference sample and its calculated field
(Wiener-regularised deconvolution); <i>Field from the image</i> then recovers the stray field of any sample measured
with that tip.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Estimate</i>: this image is the MFM image of the reference; choose its calculated field (e.g. Stray field
simulation ▸ H_z of its domains, at the lift height) — the same frame and pixels.  The result is T as an image (the
response to a point of field, centred) and its modulus against k.</li>
<li><i>Field from the image</i>: choose the transfer function's image (from an estimate); the result is the field.</li>
<li><i>Regularisation</i> α: larger is smoother and safer against noise, smaller is sharper.</li>
</ol>
<p><b>Good for</b><br>
Calibrating a tip on a reference sample, then measuring stray fields in A/m.</p>
"""


class TransferFunctionDialog(MFMDialog):
    """The tip transfer function (:func:`.mfm.transfer_function`) and the field from an image with it
    (:func:`.mfm.deconvolve`)."""

    TITLE = "Tip transfer function"
    HELP = TRANSFER_HELP
    KEY = "mfm_transfer"

    def build(self) -> None:
        self.transfer: mfm.TransferFunction | None = None
        self.images = self.other_images()
        self.combo_mode = _combo({"estimate": "Estimate from a reference sample", "field": "Field from the image"},
                                 self._stored("mode", "estimate", str), "What is computed")
        self.combo_other = QtWidgets.QComboBox()
        for other in self.images:
            self.combo_other.addItem(other.dataset.name)
        self.spin_alpha = _spin(-12.0, 0.0, self._stored("alpha", -3.0), 1, "",
                                "log₁₀ of the regularisation α, relative to the largest power", 0.5)
        self.spin_alpha.setPrefix("α = 10^")
        self.check_window = QtWidgets.QCheckBox("Hann window (estimate)")
        self.check_window.setChecked(True)
        self.check_window.setToolTip("Both images weighted towards their centre: no streaks from their edges")
        self.form.addRow("Mode:", self.combo_mode)
        self.form.addRow("Other image:", self.combo_other)
        self.form.addRow("Regularisation:", self.spin_alpha)
        self.form.addRow(self.check_window)
        self.graph = _graph()
        set_axis_label(self.graph.getAxis("bottom"), "k", "rad/nm")
        set_axis_label(self.graph.getAxis("left"), "|T(k)|", "")
        self.curve = self.graph.plot(pen=pg.mkPen((20, 140, 40), width=2))
        self.extra.addWidget(self.graph)
        self.watch(self.combo_mode, self.combo_other, self.spin_alpha, self.check_window)

    def compute(self) -> dict:
        mode = self.combo_mode.currentData()
        self.combo_other.setToolTip("The calculated field of the reference (same pixels)" if mode == "estimate"
                                    else "The image of the transfer function (from an estimate)")
        self.check_window.setEnabled(mode == "estimate")
        if not self.images:
            raise ValueError("Open the other image (the calculated field, or the transfer function) with the same "
                             "number of pixels")
        other = self.images[max(self.combo_other.currentIndex(), 0)]
        values = np.asarray(other.processed_data(), dtype=float)
        unit = self.quantity()[1]
        other_unit = other.displayed_quantity()[1]
        alpha = 10 ** self.spin_alpha.value()
        if mode == "estimate":
            self.transfer = mfm.transfer_function(self.data(), values, self.pixel, alpha, self.check_window.isChecked())
            self.curve.setData(self.transfer.k * NM, self.transfer.modulus)  # (k in rad/nm)
            self.graph.setVisible(True)
            ratio = f"{unit}/({other_unit})" if unit and other_unit else unit or (f"1/({other_unit})" if other_unit
                                                                                   else "")
            return {"Tip transfer function": (self.transfer.image, ratio)}
        self.graph.setVisible(False)
        field = mfm.deconvolve(self.data(), values, alpha)
        field_unit = other_unit.split("/")[-1].strip("()") if "/" in other_unit else ""
        return {"Field from the image": (field, field_unit)}

    def description(self) -> str:
        if self.combo_mode.currentData() == "estimate" and self.transfer is not None:
            image = self.transfer.image
            peak = np.unravel_index(int(np.argmax(np.abs(image))), image.shape)
            rows, cols = image.shape
            return (f"Transfer function: its centre at ({peak[1] - cols // 2}, {peak[0] - rows // 2}) px from the "
                    "image's centre (0, 0 for a tip without lateral offset)")
        return "The field recovered with the transfer function"

    def note(self) -> str:
        return ("tip transfer function estimated" if self.combo_mode.currentData() == "estimate"
                else "field recovered with the tip transfer function")

    def results(self) -> list:
        if not self.result:
            return []
        datasets = [self.image_dataset(self.result, "transfer function" if self.combo_mode.currentData() == "estimate"
                                       else "field")]
        if self.combo_mode.currentData() == "estimate" and self.transfer is not None:
            datasets.append(SpectrumData(name=f"{self.dataset.name} (|T(k)|)", source_path=self.dataset.source_path,
                                         source_format="Tip transfer function",
                                         x=Axis(name="k", unit="rad/nm", values=np.array(self.transfer.k) * NM),
                                         channels=[Channel(name="|T(k)|", unit="", data=np.array(self.transfer.modulus))],
                                         info={"Transfer function of": self.dataset.name}))
        return datasets

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            self._store("mode", self.combo_mode.currentData())
            self._store("alpha", self.spin_alpha.value())
        super().done(result)


# ======================================================================= separation
SEPARATION_HELP = """
<h3>Magnetic and non-magnetic signals</h3>
<p><b>What it does</b><br>
Two images of the same area recorded with opposite tip magnetisation (or after reversing the sample's): the magnetic
interaction changes sign, the others — electrostatic, van der Waals, topographic crosstalk — do not.  Half their
difference is the magnetic signal, half their sum the rest.</p>
<p><b>How to use it</b></p>
<ol>
<li>Choose the second image (the same number of pixels).  <i>Align</i> moves it onto this one first (the drift between
the scans, found by cross-correlation) — best <i>on</i> the topography of the same scans, which does not change sign;
on the MFM images themselves the part that dominates them decides, and a shift may be wrong when neither does.</li>
<li><i>Create window</i> opens both parts as the channels of one image.</li>
</ol>
<p><b>Good for</b><br>
Weak magnetic signals next to strong electrostatic ones (oxides, 2D magnets on substrates), and checking how much of
an MFM contrast is really magnetic.</p>
"""


class SeparationDialog(MFMDialog):
    """Magnetic and non-magnetic parts of two images of opposite magnetisation (:func:`.mfm.separate_signals`)."""

    TITLE = "Magnetic and non-magnetic signals"
    HELP = SEPARATION_HELP
    KEY = "mfm_separation"
    NEEDS_LENGTHS = False

    def build(self) -> None:
        self.found: mfm.Separation | None = None
        self.images = self.other_images()
        self.combo_other = QtWidgets.QComboBox()
        for other in self.images:
            self.combo_other.addItem(other.dataset.name)
        self.combo_other.setToolTip("The image with the opposite magnetisation (the same number of pixels; its channel "
                                    "of the same number as this one's)")
        self.check_align = QtWidgets.QCheckBox("Align the second image onto this one")
        self.check_align.setChecked(True)
        self.combo_align = QtWidgets.QComboBox()
        self.combo_align.addItem("The images themselves", -1)
        topography = -1
        for k, (label, channel) in enumerate(zip(self.dataset.channel_labels(), self.dataset.channels)):
            self.combo_align.addItem(label, k)
            if topography < 0 and parse_unit(channel.unit)[1] == "m":
                topography = k
        self.combo_align.setCurrentIndex(max(0, self.combo_align.findData(topography)))
        self.combo_align.setToolTip("The channel the shift between the two scans is found on: best the topography of "
                                    "the same scans (it does not change sign with the magnetisation)")
        self.form.addRow("Second image:", self.combo_other)
        self.form.addRow(self.check_align)
        self.form.addRow("Align on:", self.combo_align)
        self.other_picture = ImagePreview(200)
        self.extra.addWidget(QtWidgets.QLabel("Non-magnetic part:"))
        self.extra.addWidget(self.other_picture)
        self.watch(self.combo_other, self.check_align, self.combo_align)

    @staticmethod
    def _channel(window, index: int) -> np.ndarray:
        """Channel ``index`` of a window as processed (its own channel shown, if it has fewer)."""
        count = len(window.dataset.channels)
        return np.asarray(window.processed_data(index if 0 <= index < count else None), dtype=float)

    def compute(self) -> dict:
        if not self.images:
            raise ValueError("Open the second image (opposite magnetisation, the same number of pixels)")
        other = self.images[max(self.combo_other.currentIndex(), 0)]
        self.combo_align.setEnabled(self.check_align.isChecked())
        align_on = int(self.combo_align.currentData())
        reference = None
        if align_on >= 0:
            reference = (self._channel(self.window, align_on), self._channel(other, align_on))
        self.found = mfm.separate_signals(self.data(), self._channel(other, self.combo_channel.currentIndex()),
                                          self.check_align.isChecked(), reference)
        self.other_picture.set_data(self.found.other, self.lut, levels=analysis_levels(self.found.other))
        unit = self.quantity()[1]
        return {"Magnetic part": (self.found.magnetic, unit), "Non-magnetic part": (self.found.other, unit)}

    def description(self) -> str:
        dy, dx = self.found.shift
        magnetic, other = (float(np.nanstd(v)) for v in (self.found.magnetic, self.found.other))
        return (f"Second image moved by ({dx:.2f}, {dy:.2f}) px; spread of the magnetic part {magnetic:.4g}, of the "
                f"rest {other:.4g} (ratio {magnetic / other if other else math.inf:.3g})")

    def note(self) -> str:
        return "magnetic / non-magnetic parts of two images of opposite magnetisation"

    def results(self) -> list:
        return [self.image_dataset(self.result, "magnetic separation")] if self.result else []


# =========================================================================== domains
DOMAIN_HELP = """
<h3>Domain analysis</h3>
<p><b>What it does</b><br>
Splits the image into up and down domains and measures them: the share of each, the domain wall length and density,
the mean domain width, the period of the pattern from its Fourier transform, the number and size of the domains, and
the bubbles (or skyrmions) — the small domains of the minority phase — with their diameters.</p>
<p><b>How to use it</b></p>
<ol>
<li><i>Level</i>: where up and down are split (the median gives equal areas; Otsu's level the best split of two
populations; zero for a centred signal).  <i>Smoothing</i> removes noise first; <i>Smallest domain</i> joins specks
to their surroundings.</li>
<li>The picture shows the domains (black and white), the graph the power spectrum against k (the period: its peak).
<i>Copy results</i> copies the numbers; <i>Set as mask</i> marks the up domains on the image; <i>Create window</i>
opens the domains as an image.</li>
</ol>
<p><b>Good for</b><br>
Stripe and maze domains (width, period against field or temperature), bubble and skyrmion lattices (density,
diameter), and the remanent state of a film (up share).</p>
"""


class DomainDialog(MFMDialog):
    """Domain statistics (:func:`.mfm.domain_statistics`)."""

    TITLE = "Domain analysis"
    HELP = DOMAIN_HELP
    KEY = "mfm_domains"

    set_mask = QtCore.Signal(object, object)  # (the image window, the mask)

    def build(self) -> None:
        self.stats: mfm.DomainStatistics | None = None
        self.combo_level = _combo(mfm.DOMAIN_LEVELS, self._stored("level", "median", str), "Where up and down split")
        self.spin_smooth = _spin(0.0, 20.0, self._stored("smooth", 1.0), 1, " px", "Gaussian smoothing first", 0.5)
        self.spin_min = QtWidgets.QSpinBox()
        self.spin_min.setRange(1, 100000)
        self.spin_min.setValue(self._stored("min_area", 4, int))
        self.spin_min.setSuffix(" px")
        self.spin_min.setToolTip("Specks smaller than this join their surroundings")
        self.form.addRow("Level:", self.combo_level)
        self.form.addRow("Smoothing:", self.spin_smooth)
        self.form.addRow("Smallest domain:", self.spin_min)
        self.graph = _graph()
        set_axis_label(self.graph.getAxis("bottom"), "k", "rad/nm" if self.physical else "rad/px")
        set_axis_label(self.graph.getAxis("left"), "Power", "")
        self.graph.getPlotItem().setLogMode(y=True)
        self.curve = self.graph.plot(pen=pg.mkPen((30, 90, 220), width=1.6))
        self.period_mark = pg.InfiniteLine(angle=90, pen=pg.mkPen((215, 30, 30), width=1.5))
        self.graph.addItem(self.period_mark)
        self.extra.addWidget(self.graph)
        self.btn_copy = QtWidgets.QPushButton("Copy results")
        self.btn_mask = QtWidgets.QPushButton("Set as mask")
        self.btn_mask.setToolTip("Mark the up domains as the image's mask")
        self.buttons_row.addWidget(self.btn_copy)
        self.buttons_row.addWidget(self.btn_mask)
        self.btn_copy.clicked.connect(self.copy)
        self.btn_mask.clicked.connect(lambda: self.stats is not None and self.set_mask.emit(self.window,
                                                                                            self.stats.binary.copy()))
        self.watch(self.combo_level, self.spin_smooth, self.spin_min)

    def compute(self) -> dict:
        self.stats = mfm.domain_statistics(self.data(), self.pixel, self.combo_level.currentData(),
                                           self.spin_smooth.value(), self.spin_min.value())
        k, power = self.stats.spectrum
        keep = power > 0
        scale = NM if self.physical else 1.0  # (k in rad/nm, or rad/px)
        self.curve.setData(k[keep] * scale, power[keep])
        if math.isfinite(self.stats.period):
            self.period_mark.setValue(2 * math.pi / self.stats.period * scale)
            self.period_mark.show()
        else:
            self.period_mark.hide()
        return {"Domains": (np.where(self.stats.binary, 1.0, -1.0), "")}

    def show_result(self, values: np.ndarray, title: str = "Result") -> None:
        grey = np.array([[0, 0, 0, 255], [255, 255, 255, 255]], dtype=np.uint8)
        lut = np.vstack([np.repeat(grey[:1], 128, axis=0), np.repeat(grey[1:], 128, axis=0)])
        self.result_picture.set_data(values, lut, levels=(-1.0, 1.0))
        self.picture_titles[1].setText(title)

    def _length(self, value: float) -> str:
        return format_quantity(value, "m", 4) if self.physical else f"{value:.4g} px"

    def lines(self) -> list[tuple[str, str]]:
        """(name, value) of the results."""
        s = self.stats
        area_unit = "m²" if self.physical else "px²"
        bubbles = s.bubbles
        lines = [("Up share", f"{100 * s.up_share:.2f} %"), ("Down share", f"{100 * (1 - s.up_share):.2f} %"),
                 ("Domain wall length", self._length(s.wall_length)),
                 ("Wall density", f"{s.wall_density:.4g} 1/{'m' if self.physical else 'px'}"),
                 ("Domain width (area / wall length)", self._length(s.domain_width)),
                 ("Period from the spectrum", self._length(s.period) if math.isfinite(s.period) else "—"),
                 ("Up domains", f"{s.up_domains} (mean area {s.up_mean_area:.4g} {area_unit})"),
                 ("Down domains", f"{s.down_domains} (mean area {s.down_mean_area:.4g} {area_unit})"),
                 ("Bubbles (minority domains inside)", f"{bubbles.size}")]
        if bubbles.size:
            spread = f" ± {self._length(float(np.std(bubbles)))}" if bubbles.size > 1 else ""
            lines.append(("Bubble diameter", f"{self._length(float(np.mean(bubbles)))}{spread}"))
        return lines

    def description(self) -> str:
        return "<br>".join(f"{name}: <b>{value}</b>" for name, value in self.lines())

    def copy(self) -> str:
        if self.stats is None:
            return ""
        text = f"Domain analysis of\t{self.dataset.name}\n" + "\n".join(f"{n}\t{v}" for n, v in self.lines()) + "\n"
        if self.stats.bubbles.size:
            text += "Bubble diameters (m)\t" + "\t".join(f"{d:.6g}" for d in self.stats.bubbles) + "\n"
        clipboard.copy_text(text)
        return text

    def note(self) -> str:
        return f"domains split at the {self.combo_level.currentText().lower()}"

    def results(self) -> list:
        if not self.result:
            return []
        k, power = self.stats.spectrum
        return [self.image_dataset(self.result, "domains"),
                SpectrumData(name=f"{self.dataset.name} (power spectrum)", source_path=self.dataset.source_path,
                             source_format="Domain analysis",
                             x=Axis(name="k", unit="rad/nm" if self.physical else "rad/px",
                                    values=np.array(k) * (NM if self.physical else 1.0)),
                             channels=[Channel(name="Radial power", unit="", data=np.array(power))],
                             info={"Domains of": self.dataset.name})]

    def done(self, result: int) -> None:
        if result == QtWidgets.QDialog.DialogCode.Accepted:
            self._store("level", self.combo_level.currentData())
            self._store("smooth", self.spin_smooth.value())
            self._store("min_area", self.spin_min.value())
        super().done(result)


MFM_DIALOGS = {"gradient": ForceGradientDialog, "lift_shift": LiftShiftDialog, "lift_difference": LiftDifferenceDialog,
               "tilt": TiltDialog, "stray_field": StrayFieldDialog, "transfer": TransferFunctionDialog,
               "separation": SeparationDialog, "domains": DomainDialog}
