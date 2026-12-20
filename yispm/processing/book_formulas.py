# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The formulas of the columns of a data book (the F(x)= row of a column, Set Column Values), no GUI code.

A column's formula is an expression of the other columns, by their short names, worked out row by row: ``A*2 + 1``,
``sqrt(B^2 + C^2)``, ``where(A > 0, B, 0)`` — with the functions (point by point) and constants of
:mod:`.custom_fit` (exp, ln, sin, erf, fermi…; pi, kB…), the row number ``i`` (1, 2, …) and the functions of whole
columns of :data:`COLUMN_FUNCTIONS`, which also work between rows: ``diff(A)`` (each row less the row above),
``shift(A, 1)`` (the row above), ``cumsum(A)``, ``deriv(B, A)`` (dB/dA), ``integ(B, A)``, ``mean(A)``, ``std(A)``…

* A formula of other columns stays with its column: the column is computed again whenever they change
  (:func:`recalculate`, in the order the formulas depend on each other; a circle of formulas is refused).
* A formula of the column itself (``B*2`` in B) or with random numbers (``rand()``) is applied once: the values change,
  the column keeps no formula.

The rows computed: as many as the longest column the formula uses (without one: as the sheet's values, or every row
it shows when it holds none).  Only numbers, names, arithmetic and the functions of the lists are accepted: a formula
cannot run any other code (the checks of :mod:`.custom_fit`).
"""

from __future__ import annotations

import ast
import dataclasses
import difflib
import functools
import math
import types
import warnings
from typing import Iterable

import numpy as np

from ..core.databook import Sheet, column_number
from .custom_fit import (CONSTANTS, FUNCTIONS, FormulaError, _call, _Checker, _namespace, _parse, _PREFIX,
                         _python)

ROW = "i"  # the row number in a formula (1, 2, …)
# name -> (arguments, description): functions of whole columns (the result: a value on each row)
COLUMN_FUNCTIONS: dict[str, tuple[str, str]] = {
    "diff": ("A", "each row less the row above (the first row empty)"),
    "shift": ("A, k", "the column moved down by k rows (up for a negative k): shift(A, 1) is the row above"),
    "cumsum": ("A", "the running sum from the first row (empty cells count as 0)"),
    "deriv": ("Y, X", "the derivative dY/dX, by central differences (the rows with both values)"),
    "integ": ("Y, X", "the running integral of Y over X from the first row (trapezoids)"),
    "mean": ("A", "the mean of the column, on every row"),
    "sum": ("A", "the sum of the column, on every row"),
    "std": ("A", "the standard deviation of the column (of a sample: n − 1), on every row"),
    "median": ("A", "the median of the column, on every row"),
    "colmin": ("A", "the smallest value of the column, on every row"),
    "colmax": ("A", "the largest value of the column, on every row"),
    "count": ("A", "how many numbers the column holds, on every row"),
    "rand": ("", "a random number between 0 and 1 on each row (applied once)"),
    "randn": ("", "a random number of the normal distribution (mean 0, standard deviation 1) on each row (applied "
                  "once)"),
    # (rows: of the columns given, the empty cells left out — Statistics on Rows)
    "rowmean": ("A, B, ...", "the mean of each row of the columns given"),
    "rowsum": ("A, B, ...", "the sum of each row of the columns given"),
    "rowstd": ("A, B, ...", "the standard deviation (n − 1) of each row of the columns given"),
    "rowmin": ("A, B, ...", "the smallest value of each row of the columns given"),
    "rowmax": ("A, B, ...", "the largest value of each row of the columns given"),
    "rowcount": ("A, B, ...", "how many numbers each row of the columns given holds"),
}
RANDOM = ("rand", "randn")  # (a formula with them: applied once)


def _count(name: str) -> int | None:
    """How many values the function ``name`` takes (None: one or more)."""
    arguments = [a.strip() for a in COLUMN_FUNCTIONS[name][0].split(",") if a.strip()]
    return None if arguments and arguments[-1] == "..." else len(arguments)


class _ColumnChecker(_Checker):
    """The checks of :mod:`.custom_fit` for an expression of the columns, with the functions of whole columns."""

    def __init__(self, names: set[str]):
        super().__init__(names=names)
        self.used: set[str] = set()
        self.random = False

    def call(self, node: ast.Call) -> ast.Call:
        name = node.func.id if isinstance(node.func, ast.Name) else None
        if name in COLUMN_FUNCTIONS:
            if node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
                raise self.error(node, f"{name}(): only values separated by commas")
            count = _count(name)
            arguments = COLUMN_FUNCTIONS[name][0]
            if count is None and not node.args:
                raise self.error(node, f"{name}({arguments}) takes one value or more")
            if count is not None and len(node.args) != count:
                raise self.error(node, f"{name}({arguments}) takes {count or 'no'} value{'s' if count != 1 else ''}"
                                       f", not {len(node.args)}")
            self.random = self.random or name in RANDOM
            return _call(name, [self.expression(a) for a in node.args], node)
        if name is not None and name not in FUNCTIONS:
            close = difflib.get_close_matches(name, [*FUNCTIONS, *COLUMN_FUNCTIONS], n=1)
            raise self.error(node, f"unknown function {name}()" + (f" — {close[0]}()?" if close else ""))
        return super().call(node)

    def name(self, node: ast.Name) -> ast.Name:
        if column_number(node.id) >= 0 and node.id not in (self.names or ()):  # (a column's name: not in the sheet)
            raise self.error(node, f"no column {node.id} in the sheet")
        found = super().name(node)
        if node.id in (self.names or ()) and node.id != ROW:
            self.used.add(node.id)
        return found


@dataclasses.dataclass(frozen=True)
class ColumnFormula:
    """A column's formula checked and compiled (:func:`compile_formula`)."""

    text: str
    code: types.CodeType
    uses: frozenset[str]   # the columns it takes (short names)
    random: bool = False   # it draws random numbers


def compile_formula(text: str, names: Iterable[str]) -> ColumnFormula:
    """The formula ``text`` of a column of a sheet whose columns are ``names`` (short names), checked and compiled.
    FormulaError: what is wrong."""
    source = _python(text or "").strip()
    if not source:
        raise FormulaError("Write the formula of the column, e.g. A*2 + 1")
    if "\n" in source:
        raise FormulaError("A column's formula is one expression, on one line")
    tree = _parse(source, "eval", "", False)
    checker = _ColumnChecker(set(names) | {ROW})
    try:
        body = checker.expression(tree.body)
        code = compile(ast.fix_missing_locations(ast.Expression(body=body)), "<column formula>", "eval")
    except RecursionError:
        raise FormulaError("The formula is nested too deeply") from None
    return ColumnFormula(text.strip(), code, frozenset(checker.used), checker.random)


# ---------------------------------------------------------------------------------------------------- evaluation
def _column(value, rows: int) -> np.ndarray:
    """``value`` (a column, or one number) as a column of ``rows`` numbers."""
    array = np.asarray(value, dtype=float)
    return np.full(rows, float(array)) if array.ndim == 0 else array


def _scalar(value, what: str) -> float:
    array = np.asarray(value, dtype=float)
    if array.ndim and not (array.size and np.all(array == array.flat[0])):
        raise FormulaError(f"{what} must be one number")
    return float(array.flat[0]) if array.ndim else float(array)


def _whole(function, rows: int):
    """``function`` of a column's numbers (empty cells left out) on every row."""
    def apply(values) -> np.ndarray:
        values = _column(values, rows)
        known = values[np.isfinite(values)]
        return np.full(rows, float(function(known)) if known.size else np.nan)
    return apply


def _functions(rows: int, rng: np.random.Generator) -> dict:
    """The functions of whole columns for a sheet of ``rows`` rows (under :data:`.custom_fit._PREFIX`)."""
    def diff(a):
        a = _column(a, rows)
        return np.concatenate([[np.nan], np.diff(a)]) if rows else a

    def shift(a, k):
        a, k = _column(a, rows), int(round(_scalar(k, "k of shift(A, k)")))
        out = np.full(rows, np.nan)
        if 0 <= k < rows:
            out[k:] = a[:rows - k]
        elif -rows < k < 0:
            out[:k] = a[-k:]
        return out

    def cumsum(a):
        return np.cumsum(np.nan_to_num(_column(a, rows), nan=0.0, posinf=np.inf, neginf=-np.inf))

    def deriv(y, x):
        y, x = _column(y, rows), _column(x, rows)
        out = np.full(rows, np.nan)
        known = np.isfinite(x) & np.isfinite(y)
        if known.sum() >= 2:
            out[known] = np.gradient(y[known], x[known])
        return out

    def integ(y, x):
        y, x = _column(y, rows), _column(x, rows)
        out = np.full(rows, np.nan)
        known = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
        if known.size:
            yk, xk = y[known], x[known]
            out[known] = np.concatenate([[0.0], np.cumsum((yk[1:] + yk[:-1]) / 2 * np.diff(xk))])
        return out

    def by_rows(function):
        """``function`` of each row of the columns given (the empty cells left out; a row without a number: NaN)."""
        def apply(*columns) -> np.ndarray:
            table = np.vstack([_column(c, rows) for c in columns]) if rows else np.empty((len(columns), 0))
            return function(table)
        return apply

    computations = {
        "diff": diff, "shift": shift, "cumsum": cumsum, "deriv": deriv, "integ": integ,
        "mean": _whole(np.mean, rows), "sum": _whole(np.sum, rows), "std": _whole(sample_std, rows),
        "median": _whole(np.median, rows), "colmin": _whole(np.min, rows), "colmax": _whole(np.max, rows),
        "count": lambda a: np.full(rows, float(np.isfinite(_column(a, rows)).sum())),
        "rand": lambda: rng.random(rows), "randn": lambda: rng.standard_normal(rows),
        "rowmean": by_rows(lambda t: np.nanmean(t, axis=0)),
        "rowsum": by_rows(lambda t: np.where(np.isfinite(t).any(axis=0), np.nansum(t, axis=0), np.nan)),
        "rowstd": by_rows(lambda t: np.where(np.isfinite(t).sum(axis=0) >= 2, np.nanstd(t, axis=0, ddof=1), np.nan)),
        "rowmin": by_rows(lambda t: np.nanmin(t, axis=0)), "rowmax": by_rows(lambda t: np.nanmax(t, axis=0)),
        "rowcount": by_rows(lambda t: np.isfinite(t).sum(axis=0).astype(float))}
    return {_PREFIX + name: function for name, function in computations.items()}


def sample_std(values: np.ndarray) -> float:
    """The standard deviation of a sample (n − 1); NaN for fewer than 2 values."""
    return float(np.std(values, ddof=1)) if np.size(values) >= 2 else math.nan


def formula_rows(sheet: Sheet, formula: ColumnFormula, own: str | None = None) -> int:
    """The rows a formula computes: as many as the longest column it uses; without one, as the longest of the other
    columns (``own``: the column of the formula, not counted), or every row the sheet shows when they are empty."""
    lengths = [column.length() for column in sheet.columns if column.name in formula.uses]
    if lengths:
        return max(lengths)
    others = [column.length() for column in sheet.columns if column.name != own]
    return max(others, default=0) or sheet.rows


def evaluate(sheet: Sheet, formula: ColumnFormula, rows: int, seed: int | None = None) -> np.ndarray:
    """The ``rows`` values of ``formula`` on ``sheet`` (NaN: no value).  FormulaError: a name it uses is no longer a
    column, or the formula cannot be worked out."""
    known = {column.name: column for column in sheet.columns}
    missing = sorted(formula.uses - set(known))
    if missing:
        raise FormulaError(f"no column {', '.join(missing)} in {sheet.name} any more")
    scope = dict(_namespace())
    scope.update(_functions(rows, np.random.default_rng(seed)))
    scope.update({name: known[name].numbers(rows) for name in formula.uses})
    scope[ROW] = np.arange(1, rows + 1, dtype=float)
    try:
        with np.errstate(all="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # (a row or column without numbers: NaN, as meant)
            value = eval(formula.code, scope)  # noqa: S307 (checked: numbers, names, arithmetic, the functions)
        values = np.asarray(value, dtype=float)
    except FormulaError:
        raise
    except (ArithmeticError, ValueError, TypeError) as exc:
        raise FormulaError(f"{formula.text}: {exc}") from None
    if values.ndim == 0:
        return np.full(rows, float(values))
    if values.shape != (rows,):
        raise FormulaError(f"{formula.text}: {values.size} values for {rows} rows")
    return values


# ------------------------------------------------------------------------------------------------ the columns
def _order(sheet: Sheet, formulas: dict[str, ColumnFormula]) -> list[str]:
    """The columns of ``formulas`` in an order where each comes after the formula columns it uses.  FormulaError: a
    circle of formulas."""
    done: list[str] = []
    state: dict[str, int] = {}  # 1: being ordered, 2: ordered

    def visit(name: str, path: list[str]) -> None:
        if state.get(name) == 2:
            return
        if state.get(name) == 1:
            circle = path[path.index(name):] + [name]
            raise FormulaError("the formulas use each other in a circle: " + " → ".join(circle))
        state[name] = 1
        for used in sorted(formulas[name].uses):
            if used in formulas and used != name:
                visit(used, path + [name])
        state[name] = 2
        done.append(name)

    for column in sheet.columns:
        if column.name in formulas:
            visit(column.name, [])
    return done


def _formulas(sheet: Sheet, errors: dict[str, str] | None = None) -> dict[str, ColumnFormula]:
    """The formulas kept by the columns of ``sheet``, compiled (those that cannot be: in ``errors``)."""
    names = [column.name for column in sheet.columns]
    found = {}
    for column in sheet.columns:
        if column.formula:
            try:
                found[column.name] = compile_formula(column.formula, names)
            except FormulaError as exc:
                if errors is not None:
                    errors[column.name] = str(exc)
    return found


def set_formula(sheet: Sheet, index: int, text: str, seed: int | None = None) -> str:
    """The formula ``text`` given to column ``index`` (Set Column Values, its F(x)= cell): the column computed, and the
    formula columns that use it again.  Empty: the formula taken away (the values stay).  What was done, for the
    status bar.  FormulaError: the formula cannot be used (nothing changed)."""
    column = sheet.columns[index]
    text = (text or "").strip()
    if not text:
        had = bool(column.formula)
        column.formula = ""
        return f"{column.name}: formula taken away (its values stay)" if had else ""
    formula = compile_formula(text, [c.name for c in sheet.columns])
    once = column.name in formula.uses or formula.random
    if not once:
        kept = _formulas(sheet)
        kept[column.name] = formula
        _order(sheet, kept)  # (a circle: refused before anything changes)
    rows = formula_rows(sheet, formula, column.name)
    values = evaluate(sheet, formula, rows, seed)
    column.set_numbers(values)
    column.formula = "" if once else formula.text
    sheet.ensure_rows(rows)
    errors = recalculate(sheet)
    if once:
        why = "a formula of the column itself" if column.name in formula.uses else "random numbers"
        done = f"{column.name} = {formula.text} applied once ({why}: no formula kept)"
    else:
        done = f"{column.name} = {formula.text} (computed again when the columns it uses change)"
    note = "; ".join(f"{name}: {error}" for name, error in errors.items())
    return done + (f" — {note}" if note else "")


def recalculate(sheet: Sheet) -> dict[str, str]:
    """Every column of ``sheet`` that keeps a formula computed again, each after the formula columns it uses;
    {column: what is wrong} for those that could not be (their values stay as they were)."""
    errors: dict[str, str] = {}
    formulas = _formulas(sheet, errors)
    try:
        order = _order(sheet, formulas)
    except FormulaError as exc:  # (a circle, e.g. a book of another version: nothing computed)
        return {name: str(exc) for name in formulas}
    for name in order:
        column = sheet.columns[sheet.index_of(name)]
        formula = formulas[name]
        try:
            rows = formula_rows(sheet, formula, name)
            column.set_numbers(evaluate(sheet, formula, rows))
            sheet.ensure_rows(rows)
        except FormulaError as exc:
            errors[name] = str(exc)
    return errors


def dependents(sheet: Sheet, name: str) -> list[str]:
    """The formula columns that use column ``name``, directly or through others."""
    formulas = _formulas(sheet)
    found: list[str] = []
    todo = [name]
    while todo:
        current = todo.pop()
        for other, formula in formulas.items():
            if current in formula.uses and other not in found and other != name:
                found.append(other)
                todo.append(other)
    return found


@functools.lru_cache(maxsize=1)
def help_entries() -> tuple[tuple[str, str], ...]:
    """(as written, what it does) of the names a formula can use besides the columns: the row number, the functions
    of whole columns, the functions point by point and the constants — for the window of Set Column Values."""
    entries = [(ROW, "the row number (1, 2, …)")]
    entries += [(f"{name}({arguments})", text) for name, (arguments, text) in COLUMN_FUNCTIONS.items()]
    entries += [(f"{name}({arguments})", text) for name, (arguments, text) in FUNCTIONS.items()]
    entries += [(name, text) for name, (_value, text) in CONSTANTS.items() if name != "π"]
    return tuple(entries)
