# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The fitting tools of Advanced process ▸ Fitting as blocks of the Programming interface (user's wish): the nonlinear
curve fit (its library of functions), the force-distance fit, a custom defined fit (a formula typed), the
superconducting gap fit and the Kondo resonance fit — each with its starting values and fixed parameters typed, the
others found from the curve as the fit windows' *Initialize* finds them.

* **Starting values** — ``name = value`` pairs, one per line or separated by ``;``, a value with its unit if wished
  (``Δ = 1.2 meV; Γ = 0.1 meV``); a parameter not given: found from the curve.  **Fixed** — the same, those parameters
  kept at their value.  Greek names may be typed in letters (Delta, Gamma, nu, alpha, lambda…).
* The fit range (*From*, *To*, typed with their unit; empty: the whole curve), the first curve or every curve.
* Out: **Values** — every parameter with its error, R², reduced χ², points fitted (with *every curve*: prefixed by the
  curve) — and **Curves** — the fitted curves, over the range fitted.

Each block calls the program's own fit (:func:`~yispm.processing.nonlinear.nonlinear_fit`,
:func:`~yispm.processing.gap.fit_curves`), as the windows do.
"""

from __future__ import annotations

import math
import re

import numpy as np

from ..core.data import Axis, Channel, SpectrumData
from ..core.units import parse_quantity
from .routine_blocks import CURVES, VALUES, Block, Param, Port, _curves_xy, _range

CURVES_IN = (Port("Curves", (CURVES,)),)
FIT_OUT = (Port("Values", VALUES), Port("Curves", CURVES))
GREEK = {"delta": "Δ", "gamma": "Γ", "nu": "ν", "alpha": "α", "lambda": "λ", "mu": "μ", "sigma": "σ", "tau": "τ",
         "omega": "ω", "phi": "φ", "theta": "θ", "beta": "β", "eta": "η", "kappa": "κ", "epsilon": "ε"}


# ---------------------------------------------------------------- starting values typed
def parse_assignments(text: str, names: list[str], what: str = "Starting values") -> dict[str, float]:
    """``name = value`` pairs (``;`` or new lines between them; values with their unit if wished) → {parameter: value}.
    Raises ValueError for an unknown parameter or a value that is not one."""
    found: dict[str, float] = {}
    for part in re.split(r"[;\n]+", str(text or "")):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"{what}: “{part}” — write name = value (the parameters: {', '.join(names)})")
        name, value_text = (s.strip() for s in part.split("=", 1))
        key = _parameter(name, names)
        if key is None:
            raise ValueError(f"{what}: no parameter “{name}” (the parameters: {', '.join(names)})")
        value, _unit = parse_quantity(value_text)
        if not math.isfinite(value):
            raise ValueError(f"{what}: “{value_text}” is not a value (e.g. 1.2, 1.2 meV, 5e-9)")
        found[key] = float(value)
    return found


def _parameter(name: str, names: list[str]) -> str | None:
    if name in names:
        return name
    lowered = name.lower()
    for candidate in names:
        if candidate.lower() == lowered:
            return candidate
    greek = GREEK.get(lowered.split("_")[0])
    if greek is not None:
        wanted = greek + name[len(lowered.split("_")[0]):]
        if wanted in names:
            return wanted
    return None


def unit_of(kind: str, x_unit: str, y_unit: str) -> str:
    """The unit of a parameter of ``kind`` (see :class:`~yispm.processing.nonlinear.Parameter`)."""
    if kind == "E":
        return "eV" if x_unit == "V" else x_unit
    return {"x": x_unit, "y": y_unit, "xy": f"{y_unit}·{x_unit}" if x_unit and y_unit else y_unit or x_unit,
            "1/x": f"1/{x_unit}" if x_unit else "", "y/x": f"{y_unit}/{x_unit}" if x_unit else y_unit,
            "y/x2": f"{y_unit}/{x_unit}²" if x_unit else y_unit, "y/x3": f"{y_unit}/{x_unit}³" if x_unit else y_unit,
            "K": "K"}.get(kind, "")


def _get(result, name: str):
    value = getattr(result, name)
    return value() if callable(value) else value


def _curves(curves: SpectrumData, p: dict) -> list[tuple[Channel, np.ndarray, np.ndarray]]:
    """The curves fitted (the first or every one), each within the fit range, its points sorted by X."""
    found = _curves_xy(curves)
    if not found:
        raise ValueError("No curve")
    if p.get("which", "first") == "first":
        found = found[:1]
    chosen = []
    for channel, x, y in found:
        ok = np.isfinite(x) & np.isfinite(y)
        x, y = x[ok], y[ok]
        inside = _range(x, p.get("start", ""), p.get("end", ""))
        order = np.argsort(x[inside])
        chosen.append((channel, x[inside][order], y[inside][order]))
    return chosen


def _results(curves: SpectrumData, fits: list, p: dict) -> dict:
    """The Values and the fitted Curves of ``fits`` [(channel, x, fit, parameters)]."""
    values: dict[str, tuple[float, str]] = {}
    channels, x_axis = [], None
    many = len(fits) > 1
    for channel, x, fit, parameters in fits:
        tag = f"{channel.label}: " if many else ""
        numbers, errors = list(_get(fit, "values")), list(_get(fit, "errors"))
        for k, parameter in enumerate(parameters):
            unit = unit_of(parameter.kind, curves.x.unit, channel.unit)
            values[f"{tag}{parameter.name}"] = (float(numbers[k]), unit)
            error = float(errors[k]) if k < len(errors) else math.nan
            values[f"{tag}{parameter.name} error"] = (error, unit)
        values[f"{tag}R²"] = (float(_get(fit, "r2")), "")
        values[f"{tag}Reduced χ²"] = (float(_get(fit, "reduced_chi2")), "")
        values[f"{tag}Points"] = (float(len(x)), "")
        fitted = np.asarray(fit.evaluate(x), dtype=float)
        if x_axis is None:
            x_axis = x
        channels.append(Channel(name=f"{channel.name} (fit)", unit=channel.unit, data=fitted,
                                x=None if len(x) == len(x_axis) and np.allclose(x, x_axis) else x,
                                meta={"Processing": [f"fit: {p.get('_title', 'fit')}"]}))
    out = SpectrumData(name=f"{curves.name} (fit)", source_path=curves.source_path, source_format=curves.source_format,
                       x=Axis(name=curves.x.name, unit=curves.x.unit, values=np.asarray(x_axis, float)),
                       channels=channels, info=dict(curves.info))
    return {"Values": values, "Curves": out}


def _free(text: str, names: list[str]) -> set[str]:
    found = set()
    for part in re.split(r"[;,\n]+", str(text or "")):
        if part.strip():
            key = _parameter(part.strip(), names)
            if key is None:
                raise ValueError(f"Free: no parameter “{part.strip()}” (the parameters: {', '.join(names)})")
            found.add(key)
    return found


def _start(function, x: np.ndarray, y: np.ndarray, p: dict) -> tuple[np.ndarray, dict[int, float]]:
    """The starting values (typed, the others found from the curve) and the fixed parameters of ``function``: those
    typed in Fixed, and those the function keeps fixed at first (as its fit window: e.g. a gap's T at the temperature
    set) unless typed in Free."""
    names = list(function.names)
    fixed_named = parse_assignments(p.get("fixed", ""), names, "Fixed")
    typed = parse_assignments(p.get("starting", ""), names)
    free = _free(p.get("free", ""), names)
    fixed = {names.index(name): value for name, value in fixed_named.items()}
    start = np.asarray(function.initialize(x, y, fixed or None), dtype=float)
    for name, value in typed.items():
        start[names.index(name)] = value
    for index, parameter in enumerate(function.parameters):
        if parameter.fixed and index not in fixed and parameter.name not in free:
            fixed[index] = float(start[index])  # (fixed at first, as in its window)
    for index, value in fixed.items():
        start[index] = value
    return start, fixed


# ---------------------------------------------------------------- the library fits (nonlinear, force-distance)
def _library_fit(library: str):
    def run(inputs, p, state):
        from ..processing.nonlinear import nonlinear_fit

        functions = _library(library)
        if p["function"] not in functions:
            raise ValueError(f"Unknown function “{p['function']}”")
        function = functions[p["function"]]
        curves = inputs["Curves"]
        fits = []
        for channel, x, y in _curves(curves, p):
            start, fixed = _start(function, x, y, p)
            fit = nonlinear_fit(function, x, y, start, fixed=fixed or None, iterations=int(p["iterations"]))
            fits.append((channel, x, fit, function.parameters))
        return _results(curves, fits, {**p, "_title": function.name})
    return run


def _library(library: str) -> dict:
    if library == "force":
        from ..processing.force_curves import FD_FUNCTIONS

        return FD_FUNCTIONS
    from ..processing.nonlinear import FUNCTIONS

    return FUNCTIONS


def _function_choices(library: str) -> dict[str, str]:
    return {name: f"{f.category}: {name} ({', '.join(f.names)})" for name, f in
            sorted(_library(library).items(), key=lambda item: (item[1].category, item[0]))}


def _summary(library: str):
    def summary(p: dict) -> str:
        function = _library(library).get(p.get("function"))
        return f"{p.get('function')}: {', '.join(function.names)}" if function is not None else str(p.get("function"))
    return summary


# ---------------------------------------------------------------- custom defined fit
def _custom_fit(inputs, p, state):
    from ..processing import custom_fit
    from ..processing.nonlinear import nonlinear_fit

    try:
        compiled = custom_fit.compile_formula(p["formula"])
    except Exception as error:  # (its own error: what is wrong in the formula)
        raise ValueError(f"The formula “{p['formula']}”: {error}") from error
    names = list(compiled.parameters)
    if not names:
        raise ValueError("The formula has no parameter to fit (e.g. y0 + A*exp(-x/t))")
    definition = custom_fit.CustomDefinition(
        name="Custom", formula=p["formula"],
        parameters=[custom_fit.ParameterDefinition(name=name) for name in names])
    function = custom_fit.build_function(definition)
    curves = inputs["Curves"]
    fits = []
    for channel, x, y in _curves(curves, p):
        start, fixed = _start(function, x, y, p)
        fit = nonlinear_fit(function, x, y, start, fixed=fixed or None, iterations=int(p["iterations"]))
        fits.append((channel, x, fit, function.parameters))
    return _results(curves, fits, {**p, "_title": p["formula"]})


# ---------------------------------------------------------------- the gap and Kondo fits
def _spectroscopy_fit(kind: str):
    def run(inputs, p, state):
        from ..processing import gap, kondo

        if kind == "gap":
            setup = gap.GapSetup(model=p["model"], tip=p["tip"], temperature=float(p["temperature"]),
                                 fit_temperature=bool(p["fit_temperature"]), lockin=bool(p["lockin"]),
                                 modulation=float(p["modulation"]), background=p["background"])
            make, recipe_class = gap.gap_function, gap.GapRecipe
        else:
            setup = kondo.KondoSetup(model=p["model"], temperature=float(p["temperature"]),
                                     fit_temperature=bool(p["fit_temperature"]), lockin=bool(p["lockin"]),
                                     modulation=float(p["modulation"]), background=p["background"])
            make, recipe_class = kondo.kondo_function, kondo.KondoRecipe
        curves = inputs["Curves"]
        fits = []
        for channel, x, y in _curves(curves, p):
            function = make(setup, x, y)
            start, fixed = _start(function, x, y, p)
            names = list(function.names)
            recipe = recipe_class(setup=setup, low=float(x[0]), high=float(x[-1]),
                                  values={name: float(start[k]) for k, name in enumerate(names)},
                                  fixed={names[k]: value for k, value in fixed.items()},
                                  iterations=int(p["iterations"]), choose_background=False)
            try:
                result = gap.fit_curves(recipe, [(channel.label, x, y)], start="recipe", sequence=p["sequence"])[0]
            except MemoryError as error:  # (a curve unlike the model: a fine grid of energies too large)
                raise ValueError("The curve does not look like the model (too fine a grid of energies needed): narrow "
                                 "the fit range, or give starting values (e.g. Δ, Γ)") from error
            if result.fit is None:
                raise ValueError(result.message or "The fit could not be made")
            fits.append((channel, x, result.fit, result.fit.function.parameters))
        return _results(curves, fits, {**p, "_title": f"{kind} fit ({p['model']})"})
    return run


def _gap_summary(p: dict) -> str:
    from ..processing.gap import GAP_MODELS

    spec = GAP_MODELS.get(p.get("model"))
    return f"{spec.name if spec else p.get('model')}, {float(p.get('temperature', 0)):g} K"


def _kondo_summary(p: dict) -> str:
    from ..processing.kondo import KONDO_MODELS

    spec = KONDO_MODELS.get(p.get("model"))
    return f"{spec.name if spec else p.get('model')}, {float(p.get('temperature', 0)):g} K"


# ---------------------------------------------------------------- the catalogue
def _common(starting_tip: str) -> tuple[Param, ...]:
    return (Param("starting", "Starting values", "text", "",
                  tip=f"name = value; name = value… (with units if wished). {starting_tip} The others: found from the "
                      "curve (as Initialize)"),
            Param("fixed", "Fixed", "text", "", tip="name = value; … — those parameters kept at that value"),
            Param("free", "Free", "text", "", tip="name, name… — parameters fitted although the function keeps them "
                                                  "fixed at first (e.g. a gap's V0)"),
            Param("start", "From", "quantity", "", tip="The fit range's start (with its unit); empty: the first point"),
            Param("end", "To", "quantity", "", tip="The fit range's end; empty: the last point"),
            Param("which", "Curves fitted", "choice", "first", {"first": "The first curve", "each": "Every curve"}),
            Param("iterations", "Iterations at most", "int", 400, minimum=10, maximum=100000))


def catalogue() -> list[Block]:
    from ..processing.force_curves import DEFAULT_FD_FUNCTION
    from ..processing.gap import BACKGROUNDS as GAP_BACKGROUNDS
    from ..processing.gap import GAP_MODELS, SEQUENCES, TIPS
    from ..processing.kondo import BACKGROUNDS as KONDO_BACKGROUNDS
    from ..processing.kondo import KONDO_MODELS

    sequences = {"converge": SEQUENCES["converge"], "best": SEQUENCES["best"]}
    return [
        Block("nonlinear_fit", "Nonlinear curve fit", "Fitting & peaks",
              "A function of the library (Gauss, Lorentz, Voigt, exponentials, Boltzmann, Lennard-Jones, Morse…) fitted "
              "to the curve: its parameters with their errors, R², and the fitted curve (Advanced process ▸ Fitting ▸ "
              "Nonlinear curve fit).",
              CURVES_IN, FIT_OUT,
              (Param("function", "Function", "choice", "Gauss", _function_choices("nonlinear")),
               *_common("e.g. Gauss: xc = 20 mV; w = 5 mV.")),
              _library_fit("nonlinear"), summary=_summary("nonlinear")),
        Block("force_fit", "Force-distance fit", "Fitting & peaks",
              "A model of the tip–sample force (van der Waals, electrostatic, Hertz, DMT, Sneddon, films…) fitted to a "
              "force curve (Advanced process ▸ Fitting ▸ Force-distance curve fitting).",
              CURVES_IN, FIT_OUT,
              (Param("function", "Model", "choice", DEFAULT_FD_FUNCTION, _function_choices("force")),
               *_common("e.g. Hertz: R = 20 nm; ν = 0.3 (fix ν and R in Fixed).")),
              _library_fit("force"), summary=_summary("force")),
        Block("custom_fit", "Custom defined fit", "Fitting & peaks",
              "A formula of x and parameters typed (e.g. y0 + A*exp(-x/t), a*x^2 + b*x + c) fitted to the curve "
              "(Advanced process ▸ Fitting ▸ Custom defined fit).",
              CURVES_IN, FIT_OUT,
              (Param("formula", "Formula", "text", "y0 + A*exp(-x/t)",
                     tip="y as a formula of x and the parameters (every other name is a parameter)"),
               *_common("e.g. t = 2 ms.")),
              _custom_fit, summary=lambda p: p.get("formula", "")),
        Block("gap_fit", "Superconducting gap fit", "Fitting & peaks",
              "A superconducting gap fitted to a dI/dV spectrum — BCS, Dynes, anisotropic, d-wave, two gaps, "
              "McMillan, pair breaking… with the temperature and lock-in broadening, a normal or superconducting tip "
              "(Advanced process ▸ Superconducting gap ▸ SC gap fit).",
              CURVES_IN, FIT_OUT,
              (Param("model", "Model", "choice", "dynes", {k: v.name for k, v in GAP_MODELS.items()}),
               Param("tip", "Tip", "choice", "normal", dict(TIPS)),
               Param("temperature", "Temperature", "float", 4.2, decimals=3, minimum=0.001, maximum=1000, suffix=" K"),
               Param("fit_temperature", "Fit the temperature", "bool", False),
               Param("lockin", "Lock-in broadening", "bool", False),
               Param("modulation", "Modulation", "float", 1e-4, decimals=7, minimum=0, maximum=1, suffix=" V"),
               Param("background", "Background", "choice", "linear",
                     {k: v for k, v in GAP_BACKGROUNDS.items() if k != "curve"}),
               Param("sequence", "Fit", "choice", "converge", sequences),
               *_common("e.g. Δ = 1.2 meV; Γ = 0.05 meV (Dynes: Δ, Γ, T, V0, G0, G1).")),
              _spectroscopy_fit("gap"), summary=_gap_summary),
        Block("kondo_fit", "Kondo resonance fit", "Fitting & peaks",
              "A Kondo (Fano, Frota, Lorentzian, split) resonance fitted to a spectrum, with the temperature and lock-in "
              "broadening (Advanced process ▸ Kondo resonance ▸ Kondo fit).",
              CURVES_IN, FIT_OUT,
              (Param("model", "Model", "choice", "fano", {k: v.name for k, v in KONDO_MODELS.items()}),
               Param("temperature", "Temperature", "float", 4.2, decimals=3, minimum=0.001, maximum=1000, suffix=" K"),
               Param("fit_temperature", "Fit the temperature", "bool", False),
               Param("lockin", "Lock-in broadening", "bool", False),
               Param("modulation", "Modulation", "float", 1e-4, decimals=7, minimum=0, maximum=1, suffix=" V"),
               Param("background", "Background", "choice", "linear",
                     {k: v for k, v in KONDO_BACKGROUNDS.items() if k != "curve"}),
               Param("sequence", "Fit", "choice", "converge", sequences),
               *_common("e.g. E_K = 2 mV; Γ = 5 mV; q = 1 (Fano: E_K, Γ, q, A, T, G0, G1).")),
              _spectroscopy_fit("kondo"), summary=_kondo_summary),
    ]
