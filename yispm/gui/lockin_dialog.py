# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The lock-in calibration of the data windows: dI/dV re-gauged in siemens (:mod:`yispm.processing.lockin`).

Every window with a dI/dV signal has a "Lock-in calibration (S)" tick box, off at first (:class:`LockinOption`: the
calibration on or off, and its settings).  Ticking it — or Process ▸ Lock-in Calibration, the button of the image and
curve tool bars — opens the settings in a window of their own (:class:`LockinDialog`; user's wish: not inside the data
window): the signal, the method and what it needs — pre-filled from the file (setpoint, modulation, amplifier gain) —,
and the calibration found or why none was, with an order-of-magnitude check at the setpoint.  The data follow every
change; OK keeps the calibration, Cancel goes back to what the window had.  The methods that need spectra with their
current are offered only where there are some.  The last calibration found in the session can be taken again by
"Factor and offset" (e.g. for a map measured with the same lock-in settings as spectra).
"""

from __future__ import annotations

import copy
import math
from collections.abc import Callable

from PySide6 import QtCore, QtWidgets

from ..core.units import format_quantity, parse_quantity
from ..processing.lockin import (AMPLITUDES, METHODS, OUTPUTS, SPECTRA_METHODS, Calibration, LockinSettings,
                                 lockin_channel_names)

# Header keys of the modulation amplitude (value, its unit in V) and of the current amplifier's gain exponent, as files
# give them (the first one found is used)
MODULATION_KEYS = (("LockinAmpl", 1e-3), ("Lock-in>Amplitude", 1.0), ("Lock-in>Amplitude (V)", 1.0))
GAIN_KEYS = ("VertPreampGainExponent", "Vertmangain", "VertManGain", "GainPre 10^", "Gainpreamp", "GainPre")
# The last calibration found in the session (any window): {"calibration": Calibration, "source": the file's name}
LAST: dict = {}


def remember(calibration: Calibration, source: str) -> None:
    LAST.update(calibration=calibration, source=source)


def header_number(metadata: dict, *keys: str) -> float:
    """The first of ``keys`` in a file's header (also as one of the names of "Name / Other name" keys; "Module>Name"
    also in a header grouped by module) as a number; NaN if none is."""
    lookup: dict[str, object] = {}

    def add(entries: dict, prefix: str = "") -> None:
        for key, value in entries.items():
            if isinstance(value, dict):
                add(value, f"{prefix}{key}>")
            elif isinstance(value, (str, int, float)):
                for alias in (key, *str(key).split(" / ")):
                    lookup.setdefault(f"{prefix}{alias.strip()}".lower(), value)

    add(metadata or {})
    for key in keys:
        value = lookup.get(key.lower())
        try:
            return float(str(value).replace(",", ".").split()[0])
        except (TypeError, ValueError, IndexError):
            continue
    return math.nan


def info_value(info: dict, key: str, unit: str) -> float:
    """``info[key]`` in SI when it is a (value, ``unit``) quantity; NaN otherwise."""
    value = (info or {}).get(key)
    if isinstance(value, (tuple, list)) and len(value) == 2 and value[1] == unit:
        try:
            return float(value[0])
        except (TypeError, ValueError):
            return math.nan
    return math.nan


class LockinOption(QtCore.QObject):
    """A window's lock-in calibration: :attr:`check` (in the window's controls), on or off, and its settings.
    ``kind``: "curves" (spectra) or "map" (images); ``bias``: the spectra are against the bias (V); ``current``:
    their current was recorded (the fits)."""

    changed = QtCore.Signal()         # on / off, or other settings: calibrate again
    edit_requested = QtCore.Signal()  # the tick box ticked: open the settings
    result_changed = QtCore.Signal()  # a calibration found (or not): :attr:`result`

    def __init__(self, parent: QtWidgets.QWidget, kind: str = "curves", bias: bool = True, current: bool = False):
        super().__init__(parent)
        self.kind, self.bias, self.current = kind, bias, current
        self.units: dict[str, str] = {}  # the signals that can be calibrated -> their unit
        # where the setpoint comes from: "file", "spectra" (their first point: the file gives none), "none" (to be
        # typed); "": not looked for in the spectra yet (the window does: DataWindow._complete_lockin_setpoint)
        self.setpoint_source = ""
        self._settings = LockinSettings()
        self.result: tuple[Calibration | None, str, str] = (None, "", "")  # (calibration, why none, check)
        self.check = QtWidgets.QCheckBox("Lock-in calibration (S)")
        self.check.setToolTip("The dI/dV signal of the lock-in re-gauged as a conductance in siemens (nS, µS…); the "
                              "other tools then use it in S.\nTicked, its settings open in their own window (also "
                              "Process ▸ Lock-in Calibration); unticked, the data as recorded")
        self.check.toggled.connect(self._toggled)

    # ------------------------------------------------------------------ the data
    def set_source(self, channels, info: dict | None = None, metadata: dict | None = None) -> None:
        """The channels that can be calibrated (:func:`.lockin_channel_names`) and the values the file gives
        (setpoint, modulation, amplifier gain): the settings at first.  The tick box shows only when there is a
        signal to calibrate."""
        names = lockin_channel_names(channels)
        self.units = {name: next(c.unit for c in channels if c.name == name) for name in names}
        settings = LockinSettings(method=self.default_method(), signal=names[0] if names else "",
                                  setpoint_bias=info_value(info, "Bias", "V"),
                                  setpoint_current=info_value(info, "Set point", "A"))
        settings.modulation = info_value(info, "Lock-in modulation", "V")
        if not math.isfinite(settings.modulation):
            settings.modulation = next((value * factor for key, factor in MODULATION_KEYS
                                        if math.isfinite(value := header_number(metadata, key))), math.nan)
        gain = next((value for key in GAIN_KEYS if 3 <= (value := header_number(metadata, key)) <= 13), math.nan)
        if math.isfinite(gain):
            settings.gain = gain
        self._settings = settings
        given = math.isfinite(settings.setpoint_bias) and math.isfinite(settings.setpoint_current)
        self.setpoint_source = "file" if given else "none" if self.kind == "map" or not self.current else ""
        self.check.setVisible(bool(names))
        if not names and self.check.isChecked():
            self.check.setChecked(False)

    def available(self, method: str) -> bool:
        """Whether ``method`` can calibrate this window's data (the fits: spectra against the bias with their
        current; the setpoint: spectra against the bias, or a map)."""
        if method in SPECTRA_METHODS:
            return self.kind == "curves" and self.bias and self.current
        if method == "setpoint":
            return self.kind == "map" or self.bias
        return True

    def default_method(self) -> str:
        return next(key for key in ("integral", "setpoint", "settings") if self.available(key))

    def unavailable_reason(self) -> str:
        """Why the fits to the current are not offered here, and what to do instead ("" where they are)."""
        if self.available("integral"):
            return ""
        if self.kind == "map":
            return ("a map is measured at one bias — one signal and one current per pixel, no I(V) to integrate the "
                    "signal against nor to take the slope of.  Calibrate spectra (or a grid) measured with the same "
                    "lock-in settings by a fit, then here: Factor and offset ▸ Use the last calibration.")
        if not self.bias:
            return "the spectra are not against the bias."
        return "the current was not recorded with the spectra."

    def has_signals(self) -> bool:
        return bool(self.units)

    def active(self) -> bool:
        """The calibration is on (ticked, with a signal to calibrate)."""
        return self.check.isChecked() and bool(self.units)

    def settings(self) -> LockinSettings:
        return self._settings

    def set_settings(self, settings: LockinSettings) -> None:
        """New settings (the settings window): calibrate again."""
        self._settings = copy.copy(settings)
        self.changed.emit()

    def set_on(self, on: bool) -> None:
        """On or off without opening the settings."""
        self.check.blockSignals(True)
        self.check.setChecked(bool(on) and self.has_signals())
        self.check.blockSignals(False)
        self.changed.emit()

    def show_result(self, calibration: Calibration | None, error: str = "", check: str = "") -> None:
        self.result = (calibration, error, check)
        self.result_changed.emit()

    # ------------------------------------------------------------------ display settings
    def state(self) -> dict:
        return {"on": self.check.isChecked(), **self._settings.to_dict()}

    def apply_state(self, state: dict | None) -> None:
        """The calibration of a saved window (none: off, the file's values kept), without calibrating yet (the window
        draws again after)."""
        if state:
            settings = LockinSettings.from_dict(state)
            if settings.signal not in self.units:
                settings.signal = self._settings.signal
            if not self.available(settings.method):
                settings.method = self.default_method()
            self._settings = settings
        self.check.blockSignals(True)
        self.check.setChecked(bool((state or {}).get("on")) and self.has_signals())
        self.check.blockSignals(False)

    def _toggled(self, on: bool) -> None:
        self.changed.emit()
        if on:
            self.edit_requested.emit()  # (Cancel there unticks it again)


class QuantityEdit(QtWidgets.QLineEdit):
    """A value in ``unit`` (V, A, S): a number alone is in that unit, or a number with the unit and an SI prefix
    ("700 µV", "0.7 mV", "100 pA"; "u" for µ); shown again as understood ("1" in A: "1 A"), in red when not understood
    (another unit, no number); empty: NaN."""

    edited = QtCore.Signal()

    def __init__(self, unit: str, tip: str = "", placeholder: str = ""):
        super().__init__()
        self.unit = unit
        self._tip = tip
        self.setToolTip(tip)
        self.setPlaceholderText(placeholder)
        self._last = math.nan  # the value last given (edited: when another one is)
        self.editingFinished.connect(self._finished)

    def value(self) -> float:
        text = self.text().strip()
        if not text:
            return math.nan
        value, unit = parse_quantity(text.replace("−", "-"), self.unit)
        return value if unit in (self.unit, "") else math.nan

    def set_value(self, value: float) -> None:
        self.setText(format_quantity(value, self.unit, 6) if value is not None and math.isfinite(value) else "")
        self._last = value if value is not None else math.nan
        self._understood(True)

    def _understood(self, understood: bool) -> None:
        self.setStyleSheet("" if understood else "QLineEdit { color: #b00000; }")
        self.setToolTip(self._tip if understood else f"Not understood: a number in {self.unit}, or with its unit "
                                                     f"and prefix (e.g. 700 µ{self.unit}, 0.7 m{self.unit})")

    def _finished(self) -> None:
        value = self.value()
        understood = math.isfinite(value) or not self.text().strip()
        if understood:
            previous = self._last
            self.set_value(value)  # (as understood: "1" in A shows "1 A", "-0.0007" in V "-700 µV")
            if not (value == previous or (math.isnan(value) and math.isnan(previous))):
                self.edited.emit()
        else:
            self._understood(False)
            self._last = math.nan
            self.edited.emit()


class LockinDialog(QtWidgets.QDialog):
    """The settings of a window's lock-in calibration (see the module's description).  ``option``: the window's
    :class:`LockinOption`; ``calibrate``: finds the calibration of its settings (the window's, which shows it);
    ``before``: what Cancel goes back to (default: the option as it is — opened by its tick box: off).

    A window of its own, without a parent (user's wish): the other windows stay usable meanwhile, and it can go behind
    them; it closes with its data window (nothing to go back to) and when the tick box is unticked (the settings
    kept)."""

    def __init__(self, option: LockinOption, name: str, calibrate: Callable[[], object],
                 parent: QtWidgets.QWidget | None = None, before: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"Lock-in Calibration — {name}")
        self.option, self._calibrate = option, calibrate
        self._before = option.state() if before is None else before
        self._form = QtWidgets.QFormLayout()
        self._form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self._rows: dict[str, list[QtWidgets.QWidget]] = {}
        self._build()
        self._fill(option.settings())
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel("The lock-in's dI/dV signal re-gauged as a conductance: G = factor × signal + offset, "
                                 "in siemens.  The data follow every change.<br><span style='color:#555'>Values: a "
                                 "number in the unit shown (V, A, S), or with its unit and prefix — 700 µV, 0.7 mV, "
                                 "100 pA (u for µ).</span>")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        layout.addLayout(self._form)
        box = QtWidgets.QGroupBox("Calibration")
        inner = QtWidgets.QVBoxLayout(box)
        inner.addWidget(self.result)
        layout.addWidget(box)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setMinimumWidth(440)
        option.result_changed.connect(self._show_result)
        option.check.toggled.connect(self._ticked)
        option.destroyed.connect(self._window_closed)
        self._show_rows()
        if not option.active():
            option.set_on(True)  # (opened from the menu: shown calibrated while the settings are chosen)
        self._apply()

    # ------------------------------------------------------------------ widgets
    def _add(self, key: str, label: str, *widgets: QtWidgets.QWidget) -> None:
        """A row of the form (``label`` "": the widgets across both columns)."""
        if len(widgets) == 1:
            field = widgets[0]
        else:
            field = QtWidgets.QWidget()
            line = QtWidgets.QHBoxLayout(field)
            line.setContentsMargins(0, 0, 0, 0)
            for widget in widgets:
                line.addWidget(widget, 1)
        if label:
            self._form.addRow(label, field)
        else:
            self._form.addRow(field)
        self._rows.setdefault(key, []).append(field)

    def _build(self) -> None:
        self.combo_signal = QtWidgets.QComboBox()
        self.combo_signal.addItems(list(self.option.units))
        self.combo_signal.setToolTip("The lock-in signal re-gauged (the other channels stay as they are)")
        self._add("signal", "Signal:", self.combo_signal)
        self.combo_method = QtWidgets.QComboBox()
        why = self.option.unavailable_reason()
        for key, (name, tip) in METHODS.items():
            self.combo_method.addItem(name, key)
            usable = self.option.available(key)
            self.combo_method.setItemData(self.combo_method.count() - 1, tip if usable else f"Not here: {why}",
                                          QtCore.Qt.ItemDataRole.ToolTipRole)
            self.combo_method.model().item(self.combo_method.count() - 1).setEnabled(usable)
        self.combo_method.setToolTip("How the factor (and offset) are found")
        self._add("method", "Method:", self.combo_method)
        self.method_text = QtWidgets.QLabel()
        self.method_text.setWordWrap(True)
        self.method_text.setStyleSheet("color: #555;")
        self._add("method", "", self.method_text)
        # Why the fits are not offered (a map: one bias), and what to do instead
        self.note = QtWidgets.QLabel(f"The fits to the current are not offered: {why}" if why else "")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #7a5200;")
        self._add("note", "", self.note)

        # fits
        self.edit_from = QuantityEdit("V", "The fit from this bias (empty: the first point)", "from: first point")
        self.edit_to = QuantityEdit("V", "The fit up to this bias (empty: the last point)", "to: last point")
        self._add("range", "Fit range, bias (V):", self.edit_from, self.edit_to)
        self.check_offset = QtWidgets.QCheckBox("Fit the lock-in's offset too")
        self.check_offset.setToolTip("Also an offset y0: G = m·signal + y0.  Off: y0 = 0 — steadier where the "
                                     "conductance changes little (the offset then trades against the factor)")
        self._add("offset", "", self.check_offset)
        self.spin_points = QtWidgets.QSpinBox()
        self.spin_points.setRange(3, 999)
        self.spin_points.setSingleStep(2)
        self.spin_points.setSuffix(" points")
        self.spin_points.setToolTip("The derivative of the current: its slope over this many points (more: smoother, "
                                    "less of the current's noise)")
        self._add("points", "Derivative over:", self.spin_points)

        # setpoint (the setpoint method; the other methods check their calibration there when it is known)
        self.edit_bias = QuantityEdit("V", "The setpoint bias", "e.g. 300 mV or 0.3")
        self.edit_current = QuantityEdit("A", "The setpoint current", "e.g. 100 pA or 1e-10")
        self._add("setpoint", "Setpoint bias (V):", self.edit_bias)
        self._add("setpoint", "Setpoint current (A):", self.edit_current)
        source = {"file": "From the file.",
                  "spectra": "Not in the file: from the spectra — the bias of their first point (where the feedback "
                             "left the tip) and the current measured there.",
                  }.get(self.option.setpoint_source, "Not in the file: type them.")
        self.setpoint_note = QtWidgets.QLabel(source)
        self.setpoint_note.setWordWrap(True)
        self.setpoint_note.setStyleSheet("color: #555;")
        self._add("setpoint", "", self.setpoint_note)

        # lock-in settings
        self.edit_modulation = QuantityEdit("V", "The bias modulation of the lock-in (from the file when it gives it)",
                                            "e.g. 10 mV")
        self.combo_modulation = QtWidgets.QComboBox()
        self.combo_output = QtWidgets.QComboBox()
        for key, (name, _factor) in AMPLITUDES.items():
            self.combo_modulation.addItem(name, key)
            if key in OUTPUTS:
                self.combo_output.addItem(name, key)
        self.combo_modulation.setToolTip("How the modulation is given: RMS, amplitude (0-to-peak) or peak-to-peak")
        self.combo_output.setToolTip("What the lock-in's output gives: the RMS or the amplitude of the current's first "
                                     "harmonic")
        self._add("modulation", "Modulation (V):", self.edit_modulation, self.combo_modulation)
        self._add("output", "Lock-in output:", self.combo_output)
        self.spin_gain = QtWidgets.QDoubleSpinBox()
        self.spin_gain.setRange(0.0, 15.0)
        self.spin_gain.setDecimals(1)
        self.spin_gain.setPrefix("10^")
        self.spin_gain.setSuffix(" V/A")
        self.spin_gain.setToolTip("The gain of the current amplifier (from the file when it gives it)")
        self._add("gain", "Current amplifier gain:", self.spin_gain)
        self.edit_sensitivity = QuantityEdit("V", "The lock-in's sensitivity (full-scale input)")
        self.edit_full_scale = QuantityEdit("V", "The lock-in's full-scale output (a digital lock-in giving its input "
                                                 "as is: the same as the sensitivity)")
        self._add("scale", "Sensitivity (V):", self.edit_sensitivity)
        self._add("scale", "Full-scale output (V):", self.edit_full_scale)

        # factor and offset
        self.edit_factor = QuantityEdit("S", "Siemens per unit of the signal (e.g. 230 nS for 230 nS/V)",
                                        "e.g. 230 nS")
        self.edit_offset = QuantityEdit("S", "Added after the factor (empty: none)", "none")
        self._add("factor", "Factor (S per unit of the signal):", self.edit_factor)
        self._add("factor", "Offset (S):", self.edit_offset)
        self.btn_last = QtWidgets.QPushButton("Use the last calibration")
        self._add("factor", "", self.btn_last)

        self.result = QtWidgets.QLabel()
        self.result.setWordWrap(True)
        self.result.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)

        for edit in (self.edit_from, self.edit_to, self.edit_bias, self.edit_current, self.edit_modulation,
                     self.edit_sensitivity, self.edit_full_scale, self.edit_factor, self.edit_offset):
            edit.edited.connect(self._apply)
        for combo in (self.combo_signal, self.combo_method, self.combo_modulation, self.combo_output):
            combo.currentIndexChanged.connect(self._apply)
        self.check_offset.toggled.connect(self._apply)
        self.spin_points.valueChanged.connect(self._apply)
        self.spin_gain.valueChanged.connect(self._apply)
        self.btn_last.clicked.connect(self.use_last)

    def _fill(self, settings: LockinSettings) -> None:
        """The widgets showing ``settings`` (without calibrating)."""
        widgets = (self.combo_signal, self.combo_method, self.check_offset, self.spin_points, self.combo_modulation,
                   self.combo_output, self.spin_gain)
        for widget in widgets:
            widget.blockSignals(True)
        self.combo_signal.setCurrentIndex(max(0, self.combo_signal.findText(settings.signal)))
        self.combo_method.setCurrentIndex(max(0, self.combo_method.findData(settings.method)))
        low, high = settings.fit_range if settings.fit_range is not None else (math.nan, math.nan)
        self.edit_from.set_value(low)
        self.edit_to.set_value(high)
        self.check_offset.setChecked(settings.offset)
        self.spin_points.setValue(settings.points)
        self.edit_bias.set_value(settings.setpoint_bias)
        self.edit_current.set_value(settings.setpoint_current)
        self.edit_modulation.set_value(settings.modulation)
        self.combo_modulation.setCurrentIndex(max(0, self.combo_modulation.findData(settings.modulation_kind)))
        self.combo_output.setCurrentIndex(max(0, self.combo_output.findData(settings.output_kind)))
        self.spin_gain.setValue(settings.gain)
        self.edit_sensitivity.set_value(settings.sensitivity)
        self.edit_full_scale.set_value(settings.full_scale)
        self.edit_factor.set_value(settings.factor)
        self.edit_offset.set_value(settings.offset_value if settings.offset_value else math.nan)
        for widget in widgets:
            widget.blockSignals(False)

    def settings(self) -> LockinSettings:
        """The settings the widgets show."""
        low, high = self.edit_from.value(), self.edit_to.value()
        fit_range = (low, high) if math.isfinite(low) or math.isfinite(high) else None
        return LockinSettings(method=self.combo_method.currentData(), signal=self.combo_signal.currentText(),
                              fit_range=fit_range, offset=self.check_offset.isChecked(),
                              points=self.spin_points.value(), setpoint_bias=self.edit_bias.value(),
                              setpoint_current=self.edit_current.value(), modulation=self.edit_modulation.value(),
                              modulation_kind=self.combo_modulation.currentData(),
                              output_kind=self.combo_output.currentData(), gain=self.spin_gain.value(),
                              sensitivity=self.edit_sensitivity.value(), full_scale=self.edit_full_scale.value(),
                              factor=self.edit_factor.value(), offset_value=self.edit_offset.value())

    def _show_rows(self) -> None:
        method = self.combo_method.currentData()
        voltage = self.option.units.get(self.combo_signal.currentText(), "") != "A"  # (an output: through the gain)
        shown = {"signal": True, "method": True, "note": bool(self.note.text()), "range": method in SPECTRA_METHODS,
                 "offset": method in SPECTRA_METHODS, "points": method == "derivative",
                 "setpoint": method == "setpoint",  # (only the method that uses it, user's wish)
                 "modulation": method == "settings", "output": method == "settings",
                 "gain": method == "settings" and voltage, "scale": method == "settings" and voltage,
                 "factor": method == "factor"}
        for key, fields in self._rows.items():
            for field in fields:
                self._form.setRowVisible(field, shown.get(key, False))
        self.method_text.setText(METHODS[method][1] + ("." if not METHODS[method][1].endswith(".") else ""))
        last: Calibration | None = LAST.get("calibration")
        self.btn_last.setEnabled(last is not None)
        self.btn_last.setToolTip(f"{last.formula()} — {LAST.get('source', '')}" if last is not None
                                 else "No calibration found yet in this session")
        self.adjustSize()

    # ------------------------------------------------------------------ changes
    def _apply(self, *_args) -> None:
        """The settings shown to the window: its data calibrated again at once."""
        self._show_rows()
        self.option.set_settings(self.settings())
        self._calibrate()  # (also when nothing calibrated is shown)
        self._show_result()

    def _show_result(self) -> None:
        """The calibration found (its formula, the quality of the fit, the check at the setpoint), or why none was
        (the data then stay as recorded)."""
        calibration, error, check = self.option.result
        if calibration is None:
            self.result.setText(f"<span style='color:#a00000'>Not calibrated: {error or 'no calibration'}</span>")
            return
        lines = [f"<b>{calibration.formula()}</b>"]
        if calibration.quality:
            lines.append(calibration.quality)
        if check:
            lines.append(check)
        self.result.setText("<br>".join(lines))

    def use_last(self) -> None:
        """"Use the last calibration": its factor and offset, by "Factor and offset"."""
        last: Calibration | None = LAST.get("calibration")
        if last is None:
            return
        self.combo_method.blockSignals(True)
        self.combo_method.setCurrentIndex(self.combo_method.findData("factor"))
        self.combo_method.blockSignals(False)
        self.edit_factor.set_value(last.factor)
        self.edit_offset.set_value(last.offset if last.offset else math.nan)
        self._apply()

    def reject(self) -> None:
        """Cancel (also the window's close button): the window's calibration as it was before (on or off, its
        settings)."""
        if self.option is not None:
            self.option.apply_state(self._before)
            self.option.changed.emit()
        super().reject()

    def done(self, result: int) -> None:
        if self.option is not None:
            self.option.result_changed.disconnect(self._show_result)
            self.option.check.toggled.disconnect(self._ticked)
            self.option.destroyed.disconnect(self._window_closed)
        super().done(result)

    def _ticked(self, on: bool) -> None:
        """The data window's tick box unticked meanwhile: off, this window closes (its settings kept)."""
        if not on:
            self.accept()

    def _window_closed(self, *_args) -> None:
        """The data window closed: this window too (nothing to go back to)."""
        self.option = None
        QtWidgets.QDialog.done(self, QtWidgets.QDialog.DialogCode.Rejected)
