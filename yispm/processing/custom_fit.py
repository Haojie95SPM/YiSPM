# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Functions defined by the user, fitted to curves (Advanced process ▸ Fitting ▸ Custom defined fit), no GUI code.

A :class:`CustomDefinition` — a name, a description, the formula of y in x, its parameters (meaning, unit, starting
value, bounds, fixed at first) and derived parameters — becomes a :class:`.nonlinear.FitFunction` by
:func:`build_function`, fitted by :func:`.nonlinear.nonlinear_fit` as the built-in functions are (the parameters'
errors, the statistics, the bands...).

The formula is written as on paper:

* one expression of x (``y0 + A*exp(-x/t)``, with ``y =`` in front or not), or several lines — intermediate
  quantities, then y (``u = (x - xc)/w`` then ``y = y0 + A*exp(-u^2/2)``); ``#`` starts a comment;
* ``+ - * /`` and ``^`` (or ``**``) for powers; the signs of the formulas the program shows (``·``, ``×``, ``−``,
  ``²``, ``³``, ``√(…)``) are read too; comparisons, ``and`` / ``or`` / ``not``, ``a if condition else b`` and
  ``where(condition, a, b)`` are worked out point by point (a piecewise function);
* the functions of :data:`FUNCTIONS` (exp, ln, sqrt, sin, erf, besselj, fermi, voigt...) — a name followed by
  ``(`` — and the constants of :data:`CONSTANTS` (pi, kB, hbar...).

Every other name is a parameter, in the order of its first appearance.  Only numbers, names, arithmetic and the
functions of the list are accepted: a formula cannot run any other code (a function file received from someone is
safe to load).

The starting value of a parameter is a number, an expression of :data:`DATA_QUANTITIES` (of the points of the range:
``peak_x``, ``peak_fwhm/2.355``, ``ymax - ymin``...) and of the parameters above it, or ``auto``: the parameters that
enter the formula linearly (amplitudes, offsets, slopes) are then solved by least squares, the others searched on a
grid along the scale of their unit (positions and widths along x, ...), the linear ones solved again for each value.

The definitions are kept as JSON (:func:`definitions_to_text`; files ``*.yifit``: :func:`write_definitions`).
"""

from __future__ import annotations

import ast
import dataclasses
import difflib
import functools
import json
import math
import re
import types
from pathlib import Path
from typing import Callable, Iterable

import numpy as np

from ..core.compat import trapezoid
from .nonlinear import (Bound, FitFunction, Parameter, _data_scales, _kind_scale, _limits, _linear, _peak, _smooth,
                        _step)

AUTO = "auto"            # the starting value found by the program
CATEGORY = "User Defined"
FILE_EXTENSION = ".yifit"
SEARCH_POINTS = 400      # points of the curve used to search the automatic starting values (at most)
SEARCH_DRAWS = 200       # values drawn together for the parameters that are not linear (at most)...
SEARCH_SWEEPS = 2        # ...then passes over each of them

# the units a parameter can have (see .nonlinear.Parameter): kind -> as listed
UNIT_KINDS: dict[str, str] = {"": "none", "x": "x", "y": "y", "xy": "y·x", "1/x": "1/x", "y/x": "y/x",
                              "y/x2": "y/x²", "y/x3": "y/x³", "E": "energy", "K": "kelvin"}

# name -> (arguments, description); "..." : any number more
FUNCTIONS: dict[str, tuple[str, str]] = {
    "exp": ("x", "e to the power x"),
    "expm1": ("x", "exp(x) − 1, exact for small x"),
    "ln": ("x", "natural logarithm"),
    "log": ("x", "natural logarithm (as ln)"),
    "log10": ("x", "base-10 logarithm"),
    "log2": ("x", "base-2 logarithm"),
    "log1p": ("x", "ln(1 + x), exact for small x"),
    "sqrt": ("x", "square root"),
    "cbrt": ("x", "cube root (also of negative values)"),
    "abs": ("x", "absolute value"),
    "sign": ("x", "−1, 0 or 1"),
    "step": ("x", "Heaviside step: 0 below 0, 1 above, ½ at 0"),
    "floor": ("x", "the largest integer ≤ x"),
    "ceil": ("x", "the smallest integer ≥ x"),
    "min": ("a, b, ...", "the smallest of the values, point by point"),
    "max": ("a, b, ...", "the largest of the values, point by point"),
    "where": ("condition, a, b", "a where the condition holds, else b (point by point)"),
    "hypot": ("a, b", "√(a² + b²)"),
    "sin": ("x", "sine (x in radians)"),
    "cos": ("x", "cosine"),
    "tan": ("x", "tangent"),
    "sec": ("x", "1/cos(x)"),
    "csc": ("x", "1/sin(x)"),
    "cot": ("x", "1/tan(x)"),
    "asin": ("x", "arc sine"),
    "acos": ("x", "arc cosine"),
    "atan": ("x", "arc tangent"),
    "atan2": ("y, x", "the angle of the point (x, y), −π … π"),
    "sinh": ("x", "hyperbolic sine"),
    "cosh": ("x", "hyperbolic cosine"),
    "tanh": ("x", "hyperbolic tangent"),
    "sech": ("x", "1/cosh(x)"),
    "csch": ("x", "1/sinh(x)"),
    "coth": ("x", "1/tanh(x)"),
    "asinh": ("x", "inverse hyperbolic sine"),
    "acosh": ("x", "inverse hyperbolic cosine"),
    "atanh": ("x", "inverse hyperbolic tangent"),
    "sinc": ("x", "sin(πx)/(πx)"),
    "erf": ("x", "error function"),
    "erfc": ("x", "1 − erf(x)"),
    "gamma": ("x", "gamma function Γ(x)"),
    "lgamma": ("x", "ln|Γ(x)|"),
    "beta": ("a, b", "beta function B(a, b)"),
    "besselj": ("n, x", "Bessel function of the first kind Jn(x)"),
    "bessely": ("n, x", "Bessel function of the second kind Yn(x)"),
    "besseli": ("n, x", "modified Bessel function In(x)"),
    "besselk": ("n, x", "modified Bessel function Kn(x)"),
    "sigmoid": ("x", "logistic function 1/(1 + exp(−x))"),
    "fermi": ("E, kT", "Fermi–Dirac occupation 1/(exp(E/kT) + 1)"),
    "voigt": ("x, sigma, gamma", "Voigt profile of area 1: a Gaussian of standard deviation sigma convolved with a "
                                 "Lorentzian of half width gamma"),
}

# name -> (value, description), SI (CODATA 2018)
CONSTANTS: dict[str, tuple[float, str]] = {
    "pi": (math.pi, "π"),
    "π": (math.pi, "π"),
    "kB": (1.380649e-23, "Boltzmann constant (J/K)"),
    "kB_eV": (8.617333262e-5, "Boltzmann constant (eV/K)"),
    "q_e": (1.602176634e-19, "elementary charge (C)"),
    "m_e": (9.1093837015e-31, "electron mass (kg)"),
    "h_Planck": (6.62607015e-34, "Planck constant (J·s)"),
    "hbar": (1.054571817e-34, "reduced Planck constant ħ (J·s)"),
    "hbar_eV": (6.582119569e-16, "reduced Planck constant ħ (eV·s)"),
    "c_light": (299792458.0, "speed of light (m/s)"),
    "eps0": (8.8541878128e-12, "vacuum permittivity (F/m)"),
    "mu0": (1.25663706212e-6, "vacuum permeability (N/A²)"),
    "mu_B": (9.2740100783e-24, "Bohr magneton (J/T)"),
    "mu_B_eV": (5.7883818060e-5, "Bohr magneton (eV/T)"),
    "G_0": (7.748091729e-5, "conductance quantum 2e²/h (S)"),
    "Phi_0": (2.067833848e-15, "magnetic flux quantum h/2e (Wb)"),
    "N_A": (6.02214076e23, "Avogadro constant (1/mol)"),
}

# the quantities of the points of the range that starting values can use (data_quantities)
DATA_QUANTITIES: dict[str, str] = {
    "xmin": "the smallest x of the points in the range",
    "xmax": "the largest x",
    "xmid": "the middle of the range, (xmin + xmax)/2",
    "xspan": "the width of the range, xmax − xmin",
    "xmean": "the mean of x",
    "ymin": "the smallest y",
    "ymax": "the largest y",
    "ymean": "the mean of y",
    "yspan": "ymax − ymin",
    "y_first": "y at the start of the range (mean of the first points)",
    "y_last": "y at the end of the range (mean of the last points)",
    "x_at_ymax": "x of the largest y (lightly smoothed)",
    "x_at_ymin": "x of the smallest y (lightly smoothed)",
    "slope": "the slope of the straight line fitted to the points",
    "intercept": "that line at x = 0",
    "area": "∫ y dx over the range (trapezoids)",
    "baseline": "the level the largest peak (or dip) stands on",
    "peak_x": "the centre of the largest peak or dip (the one standing out from the ends)",
    "peak_height": "its height above the baseline (negative: a dip)",
    "peak_fwhm": "its full width at half height",
    "step_x": "the middle of a step: where the curve crosses halfway between its ends",
    "period": "the dominant period (Fourier transform of the points)",
}

# the signs of written formulas, as Python reads them
_WRITTEN = (("^", "**"), ("·", "*"), ("⋅", "*"), ("×", "*"), ("−", "-"), ("–", "-"), ("÷", "/"), ("²", "**2"),
            ("³", "**3"), ("√(", "sqrt("))
_OPERATORS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv)
_COMPARISONS = (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)
_REFUSED = {ast.Attribute: "'.' (write exp(x), not np.exp(x))", ast.Subscript: "indexing with [ ]",
            ast.List: "a list [ ]", ast.Tuple: "a comma outside the brackets of a function (decimals take a point: "
                                                "1.5)", ast.Dict: "{ }", ast.Set: "{ }", ast.Lambda: "lambda",
            ast.JoinedStr: "text", ast.NamedExpr: ":=", ast.Starred: "*", ast.Slice: "a slice",
            ast.ListComp: "a comprehension", ast.SetComp: "a comprehension", ast.DictComp: "a comprehension",
            ast.GeneratorExp: "a comprehension"}
_PREFIX = "_f_"          # the functions in the namespace of a formula (a parameter can share a function's name)


class FormulaError(ValueError):
    """A formula, starting value or derived parameter that cannot be used (the message says where and why)."""


# ------------------------------------------------------------------------ definitions
@dataclasses.dataclass
class ParameterDefinition:
    """A parameter of a function defined by the user: its meaning, unit (``kind``, see :class:`.nonlinear.Parameter`),
    starting value (a number, an expression of :data:`DATA_QUANTITIES` and of the parameters above, or
    :data:`AUTO`), bounds (None: none; ``*_strict``: the bound itself excluded) and fixed at first."""

    name: str
    meaning: str = ""
    kind: str = ""
    start: str = AUTO
    lower: float | None = None
    upper: float | None = None
    lower_strict: bool = True
    upper_strict: bool = True
    fixed: bool = False


@dataclasses.dataclass
class DerivedDefinition:
    """A derived parameter: an expression of the parameters (and constants), with its unit."""

    name: str
    expression: str
    kind: str = ""


@dataclasses.dataclass
class CustomDefinition:
    """A function defined by the user (see the module's description).  ``parameters``: the settings of the
    parameters by name (those of the formula without settings take the default ones)."""

    name: str = "MyFunction"
    description: str = ""
    formula: str = "y0 + A*exp(-x/t)"
    parameters: list[ParameterDefinition] = dataclasses.field(default_factory=list)
    derived: list[DerivedDefinition] = dataclasses.field(default_factory=list)

    def settings_for(self, names: Iterable[str]) -> list[ParameterDefinition]:
        """The settings of the parameters ``names`` (the default ones for a name without)."""
        known = {p.name: p for p in self.parameters}
        return [known.get(name) or ParameterDefinition(name) for name in names]

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> CustomDefinition:
        """A definition from :meth:`to_dict` (unknown keys left out).  ValueError if it is not one."""
        if not isinstance(data, dict) or not isinstance(data.get("formula"), str):
            raise ValueError("not the definition of a function (no formula)")
        parameters = [ParameterDefinition(**_known(ParameterDefinition, p)) for p in data.get("parameters", [])]
        derived = [DerivedDefinition(**_known(DerivedDefinition, d)) for d in data.get("derived", [])]
        for p in parameters:
            p.meaning, p.kind, p.start = str(p.meaning), str(p.kind), str(p.start)
            p.lower, p.upper = _number_or_none(p.lower), _number_or_none(p.upper)
            p.lower_strict, p.upper_strict, p.fixed = bool(p.lower_strict), bool(p.upper_strict), bool(p.fixed)
        for d in derived:
            d.expression, d.kind = str(d.expression), str(d.kind)
        return cls(name=str(data.get("name", "")), description=str(data.get("description", "")),
                   formula=data["formula"], parameters=parameters, derived=derived)

    def copy(self) -> CustomDefinition:
        return CustomDefinition.from_dict(self.to_dict())


def _known(kind: type, data: dict) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
        raise ValueError(f"not a {kind.__name__}: {data!r}")
    fields = {f.name for f in dataclasses.fields(kind)}
    return {key: value for key, value in data.items() if key in fields}


def _number_or_none(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    return float(value)


def definitions_to_text(definitions: Iterable[CustomDefinition]) -> str:
    """The definitions as JSON (a file of functions, the settings kept)."""
    return json.dumps({"fit functions": [d.to_dict() for d in definitions]}, indent=1, ensure_ascii=False)


def definitions_from_text(text: str) -> list[CustomDefinition]:
    """The definitions of :func:`definitions_to_text`.  ValueError if the text holds none."""
    try:
        data = json.loads(text)
        return [CustomDefinition.from_dict(d) for d in data["fit functions"]]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Not a file of fit functions: {exc}") from exc


def write_definitions(path: str | Path, definitions: Iterable[CustomDefinition]) -> Path:
    """Save the definitions in a file (``*.yifit``) to use them on another computer, or give them."""
    path = Path(path)
    path.write_text(definitions_to_text(definitions), encoding="utf-8")
    return path


def read_definitions(path: str | Path) -> list[CustomDefinition]:
    """The definitions of a file of :func:`write_definitions`.  ValueError if it holds none."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"Not a file of fit functions: {exc}") from exc
    return definitions_from_text(text)


def examples() -> list[CustomDefinition]:
    """Functions to start from (they show what a formula, a starting value and a derived parameter can be)."""
    p, d = ParameterDefinition, DerivedDefinition
    return [
        CustomDefinition(
            "Gauss + line", "A Gaussian peak on a sloping background",
            "y0 + B*x + A*exp(-(x - xc)^2/(2*w^2))",
            [p("y0", "offset", "y"), p("B", "slope of the background", "y/x"), p("A", "height", "y"),
             p("xc", "centre", "x", "peak_x"), p("w", "standard deviation", "x", "peak_fwhm/2.355", lower=0.0)],
            [d("FWHM", "2*sqrt(2*ln(2))*w", "x"), d("Area", "A*w*sqrt(2*pi)", "xy")]),
        CustomDefinition(
            "Fermi edge", "A step broadened by the Fermi–Dirac distribution at the temperature T, below it a sloping "
            "level (x: energy in eV, or bias in V)",
            "# occupied below EF, empty above\ny = y0 + (A + B*(x - EF))*fermi(x - EF, kB_eV*T)",
            [p("y0", "level above the edge", "y"), p("A", "height of the step", "y"),
             p("B", "slope below the edge", "y/x"), p("EF", "position of the edge", "x", "step_x"),
             p("T", "temperature", "K", lower=0.0)],
            [d("Width 10–90 %", "2*ln(9)*kB_eV*T", "x")]),
        CustomDefinition(
            "Two slopes", "Two straight lines meeting at xb (a kink): 'if … else' gives a piecewise function",
            "yb + (k1 if x < xb else k2)*(x - xb)",
            [p("yb", "y at the kink", "y"), p("k1", "slope before xb", "y/x"), p("xb", "position of the kink", "x"),
             p("k2", "slope after xb", "y/x")],
            [d("Change of slope", "k2 - k1", "y/x")]),
        CustomDefinition(
            "Damped sine", "An oscillation of period P decaying with the time constant t",
            "y0 + A*exp(-x/t)*sin(2*pi*x/P + phi)",
            [p("y0", "offset", "y"), p("A", "amplitude at x = 0", "y"), p("t", "decay time constant", "x", lower=0.0),
             p("P", "period", "x", "period", lower=0.0),
             p("phi", "phase (rad)", lower=-math.pi, upper=math.pi, lower_strict=False, upper_strict=False)],
            [d("Frequency", "1/P", "1/x"), d("Quality factor", "pi*t/P")]),
    ]


# ------------------------------------------------------------------------ the formula
@functools.lru_cache(maxsize=1)
def _namespace() -> dict:
    """The functions (under :data:`_PREFIX`) and constants of the formulas; no built-ins."""
    from scipy import special

    computations = {
        "exp": np.exp, "expm1": np.expm1, "ln": np.log, "log": np.log, "log10": np.log10, "log2": np.log2,
        "log1p": np.log1p, "sqrt": np.sqrt, "cbrt": np.cbrt, "abs": np.abs, "sign": np.sign,
        "step": lambda x: np.heaviside(x, 0.5), "floor": np.floor, "ceil": np.ceil,
        "min": lambda *values: functools.reduce(np.minimum, values),
        "max": lambda *values: functools.reduce(np.maximum, values),
        "where": np.where, "hypot": np.hypot, "sin": np.sin, "cos": np.cos, "tan": np.tan,
        "sec": lambda x: 1 / np.cos(x), "csc": lambda x: 1 / np.sin(x), "cot": lambda x: 1 / np.tan(x),
        "asin": np.arcsin, "acos": np.arccos, "atan": np.arctan, "atan2": np.arctan2, "sinh": np.sinh,
        "cosh": np.cosh, "tanh": np.tanh, "sech": lambda x: 1 / np.cosh(x), "csch": lambda x: 1 / np.sinh(x),
        "coth": lambda x: 1 / np.tanh(x), "asinh": np.arcsinh, "acosh": np.arccosh, "atanh": np.arctanh,
        "sinc": np.sinc, "erf": special.erf, "erfc": special.erfc, "gamma": special.gamma, "lgamma": special.gammaln,
        "beta": special.beta, "besselj": special.jv, "bessely": special.yv, "besseli": special.iv,
        "besselk": special.kv, "sigmoid": special.expit,
        "fermi": lambda energy, kt: special.expit(-np.divide(energy, kt)),
        "voigt": special.voigt_profile,
        # (what conditions are made of)
        "logical_and": np.logical_and, "logical_or": np.logical_or, "logical_not": np.logical_not,
    }
    namespace = {_PREFIX + name: function for name, function in computations.items()}
    namespace.update({name: value for name, (value, _text) in CONSTANTS.items()})
    namespace["__builtins__"] = {}
    return namespace


def _arguments(name: str) -> tuple[int, int | None]:
    """(fewest, most — None: any) arguments of function ``name``."""
    names = [a.strip() for a in FUNCTIONS[name][0].split(",")]
    return (len(names) - 1, None) if names[-1] == "..." else (len(names), len(names))


def _python(text: str) -> str:
    """The formula as Python reads it: the signs of written formulas replaced, the lines' indentation taken away."""
    for written, python in _WRITTEN:
        text = text.replace(written, python)
    return "\n".join(line.strip() for line in text.splitlines())


def _parse(source: str, mode: str, where: str, multiline: bool) -> ast.AST:
    try:
        return ast.parse(source, mode=mode)
    except SyntaxError as exc:
        message = exc.msg or "invalid syntax"
        if "decimal literal" in message:
            message += " (write 2*x, not 2x)"
        line = f"line {exc.lineno}: " if multiline and exc.lineno else ""
        raise FormulaError(f"{where}{line}{message}") from None
    except (ValueError, RecursionError, MemoryError) as exc:
        raise FormulaError(f"{where}{exc}") from None


def _call(name: str, args: list[ast.expr], node: ast.AST) -> ast.Call:
    call = ast.Call(func=ast.Name(id=_PREFIX + name, ctx=ast.Load()), args=args, keywords=[])
    return ast.copy_location(call, node)


class _Checker:
    """Checks and rewrites a formula (``names`` None: x and parameters — every other name) or an expression of
    ``names`` (and the constants): numbers made floats, conditions made point by point, the functions called under
    :data:`_PREFIX`."""

    def __init__(self, names: set[str] | None = None, where: str = "", multiline: bool = False):
        self.names = names
        self.where = where
        self.multiline = multiline
        self.parameters: list[str] = []
        self.variables: set[str] = set()

    def error(self, node: ast.AST, text: str) -> FormulaError:
        line = getattr(node, "lineno", None)
        return FormulaError(f"{self.where}{f'line {line}: ' if self.multiline and line else ''}{text}")

    # -- statements (a formula) -------------------------------------------------------
    def statement(self, node: ast.stmt, last: bool) -> ast.stmt:
        if isinstance(node, ast.Expr):
            if not last:
                raise self.error(node, "an expression alone must be the last line (the value of y)")
            target, value = "y", node.value
        elif isinstance(node, ast.Assign):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                raise self.error(node, "write one name = an expression")
            target, value = node.targets[0].id, node.value
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            target = node.target.id
            if target not in self.variables:
                raise self.error(node, f"{target} has no value yet")
            value = ast.copy_location(ast.BinOp(left=ast.Name(id=target, ctx=ast.Load()), op=node.op,
                                                right=node.value), node)
        else:
            raise self.error(node, "only formulas are accepted: name = an expression, one per line")
        value = self.expression(value)
        self.assigned(target, node)
        return ast.copy_location(ast.Assign(targets=[ast.Name(id=target, ctx=ast.Store())], value=value), node)

    def assigned(self, name: str, node: ast.AST) -> None:
        if name.startswith("_"):
            raise self.error(node, f"a name cannot start with '_' ({name})")
        if name == "x":
            raise self.error(node, "x is the variable of the curve: give the quantity another name")
        if name in CONSTANTS:
            raise self.error(node, f"{name} is a constant ({CONSTANTS[name][1]}): give the quantity another name")
        if name in self.parameters:
            raise self.error(node, f"{name} is used above as a parameter: give the quantity another name, or define "
                                   f"it before it is used")
        self.variables.add(name)

    # -- expressions -----------------------------------------------------------------
    def expression(self, node: ast.expr) -> ast.expr:
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float)):  # (True and False are ints)
                raise self.error(node, "only numbers are accepted (no text, no complex numbers)")
            return ast.copy_location(ast.Constant(float(node.value)), node)  # (floats: no endless integer powers)
        if isinstance(node, ast.Name):
            return self.name(node)
        if isinstance(node, ast.BinOp):
            if not isinstance(node.op, _OPERATORS):
                raise self.error(node, "only + − * / ^ % // are accepted between values")
            left = self.expression(node.left)
            return ast.copy_location(ast.BinOp(left=left, op=node.op, right=self.expression(node.right)), node)
        if isinstance(node, ast.UnaryOp):
            operand = self.expression(node.operand)
            if isinstance(node.op, ast.Not):
                return _call("logical_not", [operand], node)
            if not isinstance(node.op, (ast.UAdd, ast.USub)):
                raise self.error(node, "'~' is not accepted (not: write not)")
            return ast.copy_location(ast.UnaryOp(op=node.op, operand=operand), node)
        if isinstance(node, ast.BoolOp):
            values = [self.expression(v) for v in node.values]
            name = "logical_and" if isinstance(node.op, ast.And) else "logical_or"
            return functools.reduce(lambda a, b: _call(name, [a, b], node), values)
        if isinstance(node, ast.Compare):
            if not all(isinstance(op, _COMPARISONS) for op in node.ops):
                raise self.error(node, "only < <= > >= == != compare values")
            parts = [self.expression(node.left)] + [self.expression(c) for c in node.comparators]
            pairs = [ast.copy_location(ast.Compare(left=parts[k], ops=[op], comparators=[parts[k + 1]]), node)
                     for k, op in enumerate(node.ops)]  # (a < x < b: both, point by point)
            return functools.reduce(lambda a, b: _call("logical_and", [a, b], node), pairs)
        if isinstance(node, ast.IfExp):
            body = self.expression(node.body)  # (in the order written: the parameters' order)
            test = self.expression(node.test)
            return _call("where", [test, body, self.expression(node.orelse)], node)
        if isinstance(node, ast.Call):
            return self.call(node)
        what = next((text for kind, text in _REFUSED.items() if isinstance(node, kind)), type(node).__name__)
        raise self.error(node, f"{what} is not accepted in a formula")

    def call(self, node: ast.Call) -> ast.Call:
        if not isinstance(node.func, ast.Name):
            raise self.error(node, "only the functions of the list can be called (write exp(x), not np.exp(x))")
        name = node.func.id
        if name not in FUNCTIONS:
            close = difflib.get_close_matches(name, FUNCTIONS, n=1)
            raise self.error(node, f"unknown function {name}()" + (f" — {close[0]}()?" if close else ""))
        if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            raise self.error(node, f"{name}(): only values separated by commas")
        fewest, most = _arguments(name)
        if len(node.args) < fewest or (most is not None and len(node.args) > most):
            raise self.error(node, f"{name}({FUNCTIONS[name][0]}) takes {fewest}"
                                   f"{'' if most == fewest else ' or more'} value{'s' if fewest > 1 else ''}, "
                                   f"not {len(node.args)}")
        return _call(name, [self.expression(a) for a in node.args], node)

    def name(self, node: ast.Name) -> ast.Name:
        name = node.id
        if name.startswith("_"):
            raise self.error(node, f"a name cannot start with '_' ({name})")
        if name in self.variables or name in CONSTANTS:
            return node
        if self.names is not None:  # (an expression of given names)
            if name in self.names:
                return node
            close = difflib.get_close_matches(name, list(self.names) + list(CONSTANTS), n=1)
            raise self.error(node, f"unknown name {name}" + (f" — {close[0]}?" if close else ""))
        if name == "x":
            return node
        if name == "y":
            raise self.error(node, "y is used before it is given a value")
        if name not in self.parameters:
            self.parameters.append(name)
        return node


@dataclasses.dataclass(frozen=True)
class CompiledFormula:
    """A formula checked and compiled (:func:`compile_formula`)."""

    parameters: tuple[str, ...]   # in the order of their first appearance
    code: types.CodeType
    python: str                   # the formula as computed (the Code tab)
    shown: str                    # on one line, as written, e.g. "y = y0 + A*exp(-x/t)"


def compile_formula(text: str) -> CompiledFormula:
    """The formula of y (see the module's description) checked and compiled.  FormulaError (what is wrong, where)."""
    source = _python(text)
    multiline = len([line for line in source.splitlines() if line.split("#", 1)[0].strip()]) > 1
    tree = _parse(source, "exec", "", multiline)
    if not tree.body:
        raise FormulaError("Write the formula of y, e.g. y0 + A*exp(-x/t)")
    checker = _Checker(multiline=multiline)
    try:
        body = [checker.statement(s, k == len(tree.body) - 1) for k, s in enumerate(tree.body)]
        module = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
        code = compile(module, "<formula>", "exec")
    except RecursionError:
        raise FormulaError("The formula is nested too deeply") from None
    if "y" not in checker.variables:
        raise FormulaError("The formula gives no y: write y = … (or the expression of y alone)")
    if not checker.parameters:
        raise FormulaError("The formula has no parameter to fit (every name is x, a constant or a quantity "
                           "defined in it)")
    lines = [line.split("#", 1)[0].strip() for line in text.splitlines()]
    shown = "; ".join(line for line in lines if line)
    if len(tree.body) == 1 and isinstance(tree.body[0], ast.Expr):
        shown = f"y = {shown}"
    return CompiledFormula(tuple(checker.parameters), code, _readable(ast.unparse(module)), shown)


def _readable(python: str) -> str:
    """Python code of a formula as written: the functions by their names, whole numbers without '.0'."""
    return re.sub(r"\b(\d+)\.0\b", r"\1", re.sub(rf"\b{_PREFIX}", "", python))


# ------------------------------------------------------------------------ the formula as printed
GREEK = {"alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta", "vartheta", "iota",
         "kappa", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi", "varphi", "chi", "psi", "omega",
         "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon", "Phi", "Psi", "Omega"}
_CONSTANT_LATEX = {"pi": r"\pi", "π": r"\pi", "kB": "k_{B}", "kB_eV": "k_{B}", "q_e": "q_{e}", "m_e": "m_{e}",
                   "h_Planck": "h", "hbar": r"\hbar", "hbar_eV": r"\hbar", "c_light": "c", "eps0": r"\varepsilon_{0}",
                   "mu0": r"\mu_{0}", "mu_B": r"\mu_{B}", "mu_B_eV": r"\mu_{B}", "G_0": "G_{0}", "Phi_0": r"\Phi_{0}",
                   "N_A": "N_{A}"}
_OPERATOR_LATEX = {"sin": r"\sin", "cos": r"\cos", "tan": r"\tan", "sec": r"\sec", "csc": r"\csc", "cot": r"\cot",
                   "sinh": r"\sinh", "cosh": r"\cosh", "tanh": r"\tanh", "coth": r"\coth", "asin": r"\arcsin",
                   "acos": r"\arccos", "atan": r"\arctan", "ln": r"\ln", "log": r"\ln", "log10": r"\log_{10}",
                   "log2": r"\log_{2}", "min": r"\min", "max": r"\max", "sech": r"\mathrm{sech}",
                   "csch": r"\mathrm{csch}", "asinh": r"\mathrm{arsinh}", "acosh": r"\mathrm{arcosh}",
                   "atanh": r"\mathrm{artanh}", "sinc": r"\mathrm{sinc}", "erf": r"\mathrm{erf}",
                   "erfc": r"\mathrm{erfc}", "gamma": r"\Gamma", "sign": r"\mathrm{sgn}", "step": r"\Theta",
                   "atan2": r"\mathrm{atan2}", "beta": r"\mathrm{B}", "voigt": "V"}
_BESSEL = {"besselj": "J", "bessely": "Y", "besseli": "I", "besselk": "K"}
_COMPARISON_LATEX = {ast.Lt: "<", ast.LtE: r"\leq", ast.Gt: ">", ast.GtE: r"\geq", ast.Eq: "=", ast.NotEq: r"\neq"}
LOW, SUM, PRODUCT, UNARY, POWER, CALL, ATOM = range(7)  # how tightly a printed expression holds together


def latex_name(name: str) -> str:
    """A name as printed: a constant's symbol; Greek letters by their names; the digits, the second letter of a
    two-letter name and what follows '_' as a subscript (y0 → y₀, xc → x_c, sigma1 → σ₁, x_peak); a longer
    word upright."""
    if name in _CONSTANT_LATEX:
        return _CONSTANT_LATEX[name]
    head, _underscore, tail = name.partition("_")
    match = re.fullmatch(r"(\D+?)(\d*)", head)
    letters, digits = match.groups() if match else (head, "")
    lower = []
    if letters in GREEK or len(letters) == 1:
        base = f"\\{letters}" if letters in GREEK else letters
    elif len(letters) == 2 and letters.isalpha():
        base = f"\\{letters[0]}" if letters[0] in GREEK else letters[0]
        lower.append(letters[1])
    else:
        base = rf"\mathrm{{{letters}}}"
    sub = "".join(lower) + digits
    parts = [sub] if sub else []
    if tail:
        parts.append(tail if len(tail) == 1 or tail.isdigit() else rf"\mathrm{{{tail}}}")
    return f"{base}_{{{','.join(parts)}}}" if parts else base


def _latex_number(value: float) -> str:
    """A number as printed: 2, 0.25, 1.5 × 10⁻³ (below 0.01 and from a million on: a power of ten)."""
    value = float(value)
    if value.is_integer() and abs(value) < 1e6:
        return str(int(value))
    if 1e-2 <= abs(value) < 1e6:
        return f"{value:.6g}"
    mantissa, exponent = f"{value:.5e}".split("e")
    mantissa = mantissa.rstrip("0").rstrip(".")
    return f"10^{{{int(exponent)}}}" if mantissa == "1" else rf"{mantissa} \times 10^{{{int(exponent)}}}"


class _Latex:
    """A formula's expression as printed (LaTeX math): fractions stacked (in an exponent: a/b), powers raised,
    products side by side, the functions by their symbols; (text, how tightly it holds together)."""

    def __init__(self, script: bool = False):
        self.script = script  # (in an exponent: fractions on one line)

    def __call__(self, node: ast.expr) -> tuple[str, int]:
        if isinstance(node, ast.Constant):
            return _latex_number(node.value), ATOM
        if isinstance(node, ast.Name):
            return latex_name(node.id), ATOM
        if isinstance(node, ast.BinOp):
            return self.binary(node)
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return rf"\neg {self.wrap(node.operand, UNARY)}", UNARY
            sign = "-" if isinstance(node.op, ast.USub) else "+"
            return f"{sign}{self.wrap(node.operand, PRODUCT)}", UNARY
        if isinstance(node, ast.Compare):
            parts = [self.wrap(node.left, SUM)]
            for op, right in zip(node.ops, node.comparators):
                parts += [_COMPARISON_LATEX[type(op)], self.wrap(right, SUM)]
            return " ".join(parts), LOW
        if isinstance(node, ast.BoolOp):
            joint = r" \wedge " if isinstance(node.op, ast.And) else r" \vee "
            return joint.join(self.wrap(v, UNARY) if isinstance(v, ast.BoolOp) else self(v)[0]
                              for v in node.values), LOW
        if isinstance(node, ast.IfExp):
            return self.cases(node.body, node.test, node.orelse)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            return self.call(node.func.id, node.args)
        raise ValueError(f"{type(node).__name__} cannot be printed")

    def wrap(self, node: ast.expr, tightness: int) -> str:
        """The expression, in brackets when it holds together less tightly than ``tightness``."""
        text, holds = self(node)
        return text if holds >= tightness else rf"\left({text}\right)"

    def plain(self, node: ast.expr) -> str:
        return _Latex(self.script)(node)[0]

    def raised(self, node: ast.expr) -> str:
        return _Latex(script=True)(node)[0]

    def fraction(self, numerator: str, denominator: str) -> tuple[str, int]:
        return rf"\dfrac{{{numerator}}}{{{denominator}}}", CALL

    def binary(self, node: ast.BinOp) -> tuple[str, int]:
        op, left, right = node.op, node.left, node.right
        if isinstance(op, (ast.Add, ast.Sub)):
            sign = "+" if isinstance(op, ast.Add) else "-"
            tight = SUM if isinstance(op, ast.Add) else PRODUCT
            second = rf"\left({self.plain(right)}\right)" if isinstance(right, ast.UnaryOp) else self.wrap(right, tight)
            return f"{self.wrap(left, SUM)} {sign} {second}", SUM
        if isinstance(op, ast.Mult):
            first = self.wrap(left, PRODUCT)
            second = rf"\left({self.plain(right)}\right)" if isinstance(right, ast.UnaryOp) else \
                self.wrap(right, PRODUCT)
            if second[0].isdigit() or first.startswith(r"\left\{"):  # (after a brace of cases: not its last row's)
                joint = r" \cdot "
            elif (isinstance(left, ast.Constant) and r"\times" not in first) or second.startswith((r"\left(",
                                                                                                     r"\left[")):
                joint = ""  # (2x, C(x − x_c))
            else:
                joint = r"\,"
            return f"{first}{joint}{second}", PRODUCT
        if isinstance(op, ast.Div):
            if self.script:
                return f"{self.wrap(left, PRODUCT)}/{self.wrap(right, POWER)}", PRODUCT
            if isinstance(left, ast.UnaryOp) and isinstance(left.op, ast.USub):  # (−a/b: the sign before)
                return f"-{self.fraction(self.plain(left.operand), self.plain(right))[0]}", UNARY
            return self.fraction(self.plain(left), self.plain(right))
        if isinstance(op, ast.Pow):
            base = self.wrap(left, ATOM)
            return f"{base}^{{{self.raised(right)}}}", POWER
        if isinstance(op, ast.FloorDiv):
            return rf"\left\lfloor {self.wrap(left, PRODUCT)}/{self.wrap(right, POWER)} \right\rfloor", ATOM
        if isinstance(op, ast.Mod):
            return rf"{self.wrap(left, PRODUCT)}\ \mathrm{{mod}}\ {self.wrap(right, POWER)}", PRODUCT
        raise ValueError("operator cannot be printed")

    def cases(self, body: ast.expr, test: ast.expr, orelse: ast.expr) -> tuple[str, int]:
        """``body`` if ``test``, else ``orelse``: two rows behind a brace (in an exponent: on one line)."""
        if self.script:
            return rf"\left({self.plain(body)}\ \mathrm{{if}}\ {self.plain(test)}\ \mathrm{{else}}\ " \
                   rf"{self.plain(orelse)}\right)", ATOM
        first = rf"{self.plain(body)},\ \ \mathrm{{if}}\ {self.plain(test)}"
        return rf"\left\{{\genfrac{{}}{{}}{{0}}{{0}}{{{first}}}{{{self.plain(orelse)},\ \ \mathrm{{otherwise}}}}" \
               r"\right.", ATOM

    def call(self, name: str, args: list[ast.expr]) -> tuple[str, int]:
        if name == "exp":
            raised = self.raised(args[0])
            if len(raised) <= 30 and r"\left\{" not in raised:
                return f"e^{{{raised}}}", POWER
            return rf"\exp\left({self.plain(args[0])}\right)", CALL
        if name in ("sqrt", "cbrt"):
            return rf"\sqrt{'[3]' if name == 'cbrt' else ''}{{{self.plain(args[0])}}}", ATOM
        if name == "abs":
            return rf"\left|{self.plain(args[0])}\right|", ATOM
        if name in ("floor", "ceil"):
            low, high = (r"\lfloor", r"\rfloor") if name == "floor" else (r"\lceil", r"\rceil")
            return rf"\left{low} {self.plain(args[0])} \right{high}", ATOM
        if name == "where":
            return self.cases(args[1], args[0], args[2])
        if name == "hypot":
            return rf"\sqrt{{{self.wrap(args[0], ATOM)}^{{2}} + {self.wrap(args[1], ATOM)}^{{2}}}}", ATOM
        if name == "expm1":
            return f"e^{{{self.raised(args[0])}}} - 1", SUM
        if name == "log1p":
            return rf"\ln\left(1 + {self.plain(args[0])}\right)", CALL
        if name == "lgamma":
            return rf"\ln\left|\Gamma\left({self.plain(args[0])}\right)\right|", CALL
        if name in _BESSEL:
            return rf"{_BESSEL[name]}_{{{self.raised(args[0])}}}\left({self.plain(args[1])}\right)", CALL
        if name == "sigmoid":
            power = _Latex(script=True).wrap(args[0], POWER)
            return (f"1/(1 + e^{{-{power}}})", PRODUCT) if self.script else self.fraction("1", f"1 + e^{{-{power}}}")
        if name == "fermi":
            raised = _Latex(script=True)
            power = f"{raised.wrap(args[0], PRODUCT)}/{raised.wrap(args[1], POWER)}"
            return (f"1/(e^{{{power}}} + 1)", PRODUCT) if self.script else self.fraction("1", f"e^{{{power}}} + 1")
        operator = _OPERATOR_LATEX.get(name, rf"\mathrm{{{name}}}")
        separator = "; " if name == "voigt" else ", "  # (typeset with their own space after them)
        return rf"{operator}\left({separator.join(self.plain(a) for a in args)}\right)", CALL


def formula_latex(text: str) -> list[str]:
    """A formula (one :func:`compile_formula` accepts) as printed: one line of LaTeX math per statement, e.g.
    ``["y = y_{0} + A\\,e^{-x/t}"]``.  ValueError if a part cannot be printed."""
    tree = ast.parse(_python(text), mode="exec")
    lines = []
    for node in tree.body:
        if isinstance(node, ast.Expr):
            target, value = "y", node.value
        elif isinstance(node, ast.Assign):
            target, value = node.targets[0].id, node.value
        elif isinstance(node, ast.AugAssign):
            target = node.target.id
            value = ast.BinOp(left=ast.Name(id=target, ctx=ast.Load()), op=node.op, right=node.value)
        else:
            raise ValueError("statement cannot be printed")
        lines.append(f"{latex_name(target)} = {_Latex()(value)[0]}")
    return lines


def compile_expression(text: str, names: Iterable[str], where: str = "") -> types.CodeType:
    """An expression of ``names`` (and of the constants) — a starting value, a derived parameter — checked and
    compiled.  FormulaError (``where`` in front of what is wrong)."""
    source = _python(text).strip()
    if not source:
        raise FormulaError(f"{where}write a number or an expression")
    tree = _parse(source.replace("\n", " "), "eval", where, False)
    try:
        expression = ast.Expression(body=_Checker(set(names), where).expression(tree.body))
        return compile(ast.fix_missing_locations(expression), "<expression>", "eval")
    except RecursionError:
        raise FormulaError(f"{where}the expression is nested too deeply") from None


def check_expression(text: str, names: Iterable[str]) -> str:
    """What is wrong with an expression of ``names`` ("" if nothing)."""
    try:
        compile_expression(text, names)
    except FormulaError as exc:
        return str(exc)
    return ""


def _model(compiled: CompiledFormula) -> Callable[[np.ndarray, np.ndarray], np.ndarray]:
    """y(x, parameters) of a compiled formula (NaN where it cannot be computed)."""
    code, names = compiled.code, compiled.parameters

    def model(x, v):
        scope = dict(_namespace())
        scope["x"] = x
        scope.update(zip(names, np.asarray(v, dtype=float)))
        try:
            exec(code, scope)  # (a checked formula: numbers, names, arithmetic and the functions of the list)
            y = np.asarray(scope["y"])
        except (ArithmeticError, ValueError, TypeError):
            return np.full(np.shape(x), np.nan)
        if np.iscomplexobj(y):
            y = np.where(y.imag == 0, y.real, np.nan)
        return y

    return model


def _evaluate(code: types.CodeType, values: dict[str, float]) -> float:
    """A compiled expression for the ``values`` of its names (NaN if it cannot be computed)."""
    scope = dict(_namespace())
    scope.update(values)
    with np.errstate(all="ignore"):
        try:
            value = np.asarray(eval(code, scope))  # (a checked expression, as the formulas)
        except (ArithmeticError, ValueError, TypeError):
            return math.nan
    if value.size != 1:
        return math.nan
    number = complex(value.ravel()[0])
    return number.real if number.imag == 0 else math.nan


# ------------------------------------------------------------------- starting values
def data_quantities(x, y) -> dict[str, float]:
    """The quantities of :data:`DATA_QUANTITIES` of the points (x, y) (NaN those that cannot be found)."""
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
    keep = np.isfinite(x) & np.isfinite(y)
    x, y = x[keep], y[keep]
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    out = dict.fromkeys(DATA_QUANTITIES, math.nan)
    if x.size == 0:
        return out
    with np.errstate(all="ignore"):
        s = _smooth(y)
        ends = max(1, x.size // 20)
        out.update(xmin=x[0], xmax=x[-1], xmid=(x[0] + x[-1]) / 2, xspan=x[-1] - x[0], xmean=np.mean(x),
                   ymin=np.min(y), ymax=np.max(y), ymean=np.mean(y), yspan=np.ptp(y), y_first=np.mean(s[:ends]),
                   y_last=np.mean(s[-ends:]), x_at_ymax=x[np.argmax(s)], x_at_ymin=x[np.argmin(s)])
        if x.size >= 2 and np.ptp(x) > 0:
            out["slope"], out["intercept"] = np.polyfit(x, y, 1)
            out["area"] = trapezoid(y, x)
            out["period"] = _period(x, y)
        if x.size >= 3:
            try:
                out["baseline"], out["peak_x"], out["peak_height"], out["peak_fwhm"] = _peak(x, y)
                out["step_x"] = _step(x, y)[2]
            except (ValueError, IndexError, np.linalg.LinAlgError):
                pass
    return {name: float(value) for name, value in out.items()}


def _period(x: np.ndarray, y: np.ndarray) -> float:
    """The dominant period of the points sorted by x (their span if there is none)."""
    span = float(x[-1] - x[0])
    if x.size < 4:
        return span
    count = max(64, x.size)
    even = np.linspace(x[0], x[-1], count)
    spectrum = np.abs(np.fft.rfft(np.interp(even, x, y) - np.mean(y)))
    k = int(np.argmax(spectrum[1:]) + 1) if spectrum.size > 1 else 1
    return span * count / ((count - 1) * k)


def _scales(q: dict[str, float]) -> tuple[float, float]:
    """The spans of x and y of the data (1 if none)."""
    xs, ys = q.get("xspan", math.nan), q.get("yspan", math.nan)
    return (xs if xs > 0 and math.isfinite(xs) else 1.0), (ys if ys > 0 and math.isfinite(ys) else 1.0)


def _default_value(kind: str, q: dict[str, float]) -> float:
    """A first value of a parameter of unit ``kind`` for the data of quantities ``q``."""
    xs, ys = _scales(q)
    return {"x": xs / 10, "E": xs / 10, "1/x": 10 / xs, "y": ys, "xy": ys * xs / 10, "y/x": ys / xs,
            "y/x2": ys / xs ** 2, "y/x3": ys / xs ** 3, "K": 10.0}.get(kind, 1.0)


def _candidates(kind: str, q: dict[str, float]) -> np.ndarray:
    """The values tried for a parameter of unit ``kind`` (not linear) by the search of its starting value."""
    xs, ys = _scales(q)
    lengths = np.geomspace(xs / 300, xs * 10, 14)
    places = np.linspace(q["xmin"], q["xmax"], 13) if math.isfinite(q.get("xmin", math.nan)) else np.zeros(0)
    along_x = np.concatenate([places, lengths, -lengths])
    if kind in ("x", "E"):
        return along_x
    if kind == "1/x":
        return np.concatenate([1 / lengths, -1 / lengths])
    if kind == "K":
        return np.geomspace(0.05, 1000.0, 16)
    if kind in ("y", "xy", "y/x", "y/x2", "y/x3"):
        size = {"y": ys, "xy": ys * xs, "y/x": ys / xs, "y/x2": ys / xs ** 2, "y/x3": ys / xs ** 3}[kind]
        steps = size * np.geomspace(1e-2, 1e2, 9)
        return np.concatenate([[0.0], steps, -steps])
    numbers = np.geomspace(1e-3, 1e3, 13)  # (no unit: any scale)
    return np.concatenate([[0.0], numbers, -numbers, along_x, 1 / lengths])


def _linear_parameters(f: Callable[[np.ndarray], np.ndarray], values: np.ndarray, candidates: list[int],
                       grids: dict[int, np.ndarray]) -> dict[int, float]:
    """The parameters of ``candidates`` that enter the model ``f`` (of the parameters' values) linearly — f affine
    along values spread over each one's grid (a position tried inside the data and beyond it: a kink is not taken
    for an amplitude), all of them together (not a product of two) — with a step for each (the solving)."""
    f0 = f(values)
    if not np.all(np.isfinite(f0)):
        return {}
    size = float(np.max(np.abs(f0))) if f0.size else 0.0
    linear: dict[int, tuple[float, np.ndarray]] = {}
    for k in candidates:
        grid = np.unique(grids[k])
        spread = grid[np.round(np.linspace(0.15, 0.85, 5) * (grid.size - 1)).astype(int)] if grid.size \
            else np.zeros(0)
        tried = np.unique(np.concatenate([[values[k]], spread]))
        if tried.size < 3:
            tried = values[k] + max(abs(float(values[k])), 1.0) * np.array([0.0, 0.1, 0.2])
        curves = np.empty((tried.size, f0.size))
        for row, value in enumerate(tried):
            v = values.copy()
            v[k] = value
            curves[row] = f(v)
        if not np.all(np.isfinite(curves)):
            continue
        width = float(tried[-1] - tried[0])
        slope = (curves[-1] - curves[0]) / width
        change = float(np.max(np.abs(curves[-1] - curves[0])))
        level = max(size, float(np.max(np.abs(curves))))
        if change <= 1e-12 * level:  # (no effect: searched as the others)
            continue
        deviation = float(np.max(np.abs(curves - curves[0] - np.outer(tried - tried[0], slope))))
        if deviation <= 1e-7 * change + 1e-12 * level:
            linear[k] = (width / 2, slope * width / 2)
    order = list(linear)
    while len(order) > 1:
        together = values.copy()
        for k in order:
            together[k] += linear[k][0]
        joint = f(together)
        expected = f0 + sum(linear[k][1] for k in order)
        spread = float(np.max(sum(np.abs(linear[k][1]) for k in order)))
        if np.all(np.isfinite(joint)) and float(np.max(np.abs(joint - expected))) <= 1e-7 * spread + 1e-12 * size:
            break
        order.pop()
    return {k: linear[k][0] for k in order}


def _automatic(model: Callable, kinds: list[str], low: np.ndarray, high: np.ndarray, x: np.ndarray, y: np.ndarray,
               values: np.ndarray, auto: list[int], q: dict[str, float]) -> np.ndarray:
    """``values`` with those of the parameters ``auto`` found from the points (x, y): the linear ones solved by
    least squares, the others searched on grids (:func:`_candidates`), the linear ones solved for each value."""
    values = values.copy()
    if x.size > SEARCH_POINTS:
        pick = np.linspace(0, x.size - 1, SEARCH_POINTS).round().astype(int)
        xs, ys = x[pick], y[pick]
    else:
        xs, ys = x, y

    def f(v, at=xs):
        return np.broadcast_to(np.asarray(model(at, v), dtype=float), at.shape)

    grids = {}
    for k in auto:
        grid = _candidates(kinds[k], q)
        grids[k] = grid[(grid >= low[k]) & (grid <= high[k])]
    for unknown in ("x", ""):  # (no unit: first a value along x — a position, a width —, else 1)
        first = values.copy()
        for n, k in enumerate(auto):
            # (parameters of one unit: different first values — two equal slopes would hide a kink between them)
            first[k] = _default_value(kinds[k] or unknown, q) * (0.6 + 0.9 * (n * 0.618034 % 1))
        first[auto] = np.clip(first[auto], low[auto], high[auto])
        if np.all(np.isfinite(f(first))):
            break
    values = first
    steps = _linear_parameters(f, values, auto, grids)
    linear = list(steps)
    others = [k for k in auto if k not in steps]

    def solve(v, at=xs, data=ys) -> tuple[float, np.ndarray]:
        """(residual sum of squares, values) with the linear parameters solved."""
        if linear:
            f0 = f(v, at)
            columns = []
            for k in linear:
                up = v.copy()
                up[k] += steps[k]
                columns.append((f(up, at) - f0) / steps[k])
            c, rss = _linear(columns, data - f0)
            if not math.isfinite(rss):
                return math.inf, v
            v = v.copy()
            v[linear] = np.clip(v[linear] + c, low[linear], high[linear])
        rss = float(np.sum((data - f(v, at)) ** 2))
        return (rss if math.isfinite(rss) else math.inf), v

    best, values = solve(values)
    others = [k for k in others if grids[k].size]
    rng = np.random.default_rng(0)  # (the same starting values each time)
    for _draw in range(min(SEARCH_DRAWS, 40 * len(others))):  # (together first: one alone may not matter yet)
        trial = values.copy()
        for k in others:
            trial[k] = rng.choice(grids[k])
        rss, solved = solve(trial)
        if rss < best:
            best, values = rss, solved
    for _sweep in range(SEARCH_SWEEPS):
        improved = False
        for k in others:
            for value in grids[k]:
                trial = values.copy()
                trial[k] = value
                rss, solved = solve(trial)
                if rss < best * (1 - 1e-12):
                    best, values, improved = rss, solved, True
        if not improved or not others:
            break
    if linear:
        rss, solved = solve(values, x, y)  # (on every point)
        if math.isfinite(rss):
            values = solved
    return values


def _guess_of(names: tuple[str, ...], kinds: list[str], starts: list[types.CodeType | None], model: Callable,
              bounds: list[Bound]) -> Callable:
    """The starting values of a function (see :meth:`.nonlinear.FitFunction.initialize`)."""

    def guess(x, y, fixed, bounds=bounds):
        q = data_quantities(x, y)
        values = np.full(len(names), np.nan)
        explicit = [k for k in range(len(names)) if k not in fixed and starts[k] is not None]
        auto = [k for k in range(len(names)) if k not in fixed and starts[k] is None]
        for k, value in fixed.items():
            values[k] = value

        def evaluate_explicit():
            for k in explicit:
                values[k] = _evaluate(starts[k], {**q, **{names[j]: float(values[j]) for j in range(k)}})

        evaluate_explicit()
        for k in explicit:
            if not math.isfinite(values[k]):
                values[k] = _default_value(kinds[k], q)
        if auto:
            low, high = _limits(bounds, _parameter_scales(kinds, *_data_scales(x, y)))
            with np.errstate(all="ignore"):
                values[:] = _automatic(model, kinds, low, high, np.asarray(x, dtype=float),
                                       np.asarray(y, dtype=float), values, auto, q)
            if any(starts[k] is not None and _refers(starts[k], names) for k in explicit):
                evaluate_explicit()  # (those written with the parameters found)
        return list(values)

    return guess


def _refers(code: types.CodeType, names: Iterable[str]) -> bool:
    return bool(set(code.co_names) & set(names))


def _parameter_scales(kinds: list[str], x_scale: float, y_scale: float, values=None) -> np.ndarray:
    """The typical size of each parameter (see :meth:`.nonlinear.FitFunction.scales`); without a unit, the size of
    its value — else of x —, at most 1 (a centre at 1 nm: not 1)."""
    scales = np.array([_kind_scale(kind, x_scale, y_scale) for kind in kinds])
    for k, kind in enumerate(kinds):
        if not kind:
            value = abs(float(values[k])) if values is not None and k < len(values) else math.nan
            scales[k] = min(value if math.isfinite(value) and value > 0 else x_scale, 1.0)
    return scales


# ------------------------------------------------------------------------ the function
@dataclasses.dataclass(frozen=True)
class CustomFunction(FitFunction):
    """A function defined by the user (:func:`build_function`): its bounds as defined (< or ≤ each), the code of
    the Code tab, what could not be used (starting values, derived parameters)."""

    bounds: tuple[Bound, ...] = ()
    code: str = ""
    problems: tuple[str, ...] = ()

    def default_bounds(self) -> list[Bound]:
        return list(self.bounds) if self.bounds else super().default_bounds()

    def scales(self, x_scale: float, y_scale: float, values=None) -> np.ndarray:
        return _parameter_scales([p.kind for p in self.parameters], x_scale, y_scale, values)

    def initialize(self, x, y, fixed: dict[int, float] | None = None, bounds: list[Bound] | None = None
                   ) -> np.ndarray:
        """As :meth:`.nonlinear.FitFunction.initialize`; the search of the automatic values within ``bounds``."""
        guess = functools.partial(self.guess, bounds=bounds or self.default_bounds())
        return FitFunction.initialize(dataclasses.replace(self, guess=guess), x, y, fixed, bounds)

    def source(self) -> str:
        return self.code


def build_function(definition: CustomDefinition, strict: bool = True) -> CustomFunction:
    """The function of ``definition``, to fit with :func:`.nonlinear.nonlinear_fit`.  FormulaError if its formula
    cannot be used, or (``strict``) a starting value or a derived parameter — else the starting value automatic, the
    derived parameter left out, both said in :attr:`CustomFunction.problems` (e.g. a parameter they use taken out of
    the formula)."""
    compiled = compile_formula(definition.formula)
    names = compiled.parameters
    settings = definition.settings_for(names)
    problems = []
    starts: list[types.CodeType | None] = []
    for k, setting in enumerate(settings):
        text = (setting.start or "").strip()
        try:
            starts.append(None if text.lower() in ("", AUTO) else
                          compile_expression(text, set(DATA_QUANTITIES) | set(names[:k]),
                                             f"Starting value of {setting.name}: "))
        except FormulaError as exc:
            if strict:
                raise
            problems.append(f"{exc} (auto instead)")
            starts.append(None)
    derived = []
    for item in definition.derived:
        if not item.expression.strip():
            continue  # (being written)
        name = item.name.strip() or item.expression.strip()
        try:
            code = compile_expression(item.expression, names, f"Derived parameter {name}: ")
        except FormulaError as exc:
            if strict:
                raise
            problems.append(f"{exc} (left out)")
            continue
        derived.append((name, item.kind, functools.partial(_derived_value, code, names)))
    kinds = [s.kind if s.kind in UNIT_KINDS else "" for s in settings]
    bounds = [Bound(s.lower, s.upper, s.lower_strict, s.upper_strict) for s in settings]
    model = _model(compiled)
    name = definition.name.strip() or "Custom function"
    try:
        latex = "\n".join(formula_latex(definition.formula))
    except (ValueError, KeyError, AttributeError, IndexError):
        latex = ""  # (shown as typed)
    return CustomFunction(name=name, category=CATEGORY, description=definition.description.strip(),
                          formula=compiled.shown,
                          parameters=tuple(Parameter(s.name, s.meaning, kind, s.lower, s.upper, True, s.fixed)
                                           for s, kind in zip(settings, kinds)),
                          model=model, guess=_guess_of(names, kinds, starts, model, bounds),
                          sample=(0.0, 1.0, tuple(1.0 for _ in names)), derived=tuple(derived), latex=latex,
                          bounds=tuple(bounds), code=_code_text(name, definition, compiled, settings),
                          problems=tuple(problems))


def _derived_value(code: types.CodeType, names: tuple[str, ...], values) -> float:
    return _evaluate(code, {name: float(v) for name, v in zip(names, values)})


def _code_text(name: str, definition: CustomDefinition, compiled: CompiledFormula,
               settings: list[ParameterDefinition]) -> str:
    """The Code tab: the formula as computed, the starting values and the derived parameters."""
    lines = [f"# {name}" + (f": {definition.description.strip()}" if definition.description.strip() else ""),
             "# x: the points of the curve; the parameters: " + ", ".join(compiled.parameters),
             "# the formula as computed, point by point:", compiled.python, "",
             "# starting values (auto: solved by least squares when the parameter enters linearly, else searched on "
             "a grid along the scale of its unit):"]
    lines += [f"#   {s.name} = {(s.start or AUTO).strip()}" for s in settings]
    derived = [d for d in definition.derived if d.expression.strip()]
    if derived:
        lines += ["", "# derived parameters (their errors from the covariance of the parameters):"]
        lines += [f"#   {d.name.strip() or d.expression.strip()} = {d.expression.strip()}" for d in derived]
    return "\n".join(lines)
