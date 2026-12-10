# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Least-squares fits of curves (Advanced process ▸ Fitting ▸ Linear fit / Polynomial fit), no GUI code.

A polynomial y = B0 + B1·x + … + Bn·xⁿ (the straight line:
Intercept + Slope·x) fitted by weighted least squares to the points of a range of a curve, any coefficient fixed at
a value.  :class:`PolynomialFit` gives

* the parameters with their standard errors, t-values, Prob>|t| and confidence limits (LCL, UCL), the covariance and
  correlation matrices (errors scaled with √(reduced χ²) or not: *Scale Error with sqrt(Reduced
  Chi-Sqr)*);
* the statistics: number of points, degrees of freedom, residual sum of squares, reduced χ², R² (COD), adjusted
  R², Pearson's r (the straight line) / multiple R, root-MSE (SD), norm of residuals, Durbin–Watson, AIC, BIC;
* the ANOVA table (model, error, total: DF, sums of squares, mean squares, F value, Prob>F);
* the residuals (regular, standardized, studentized, studentized deleted), the confidence and prediction bands, X
  found from Y and Y from X, the X-intercept of a straight line and the vertex of a parabola (with errors).

The fit is solved on t = (x − centre) / scale (centred when no coefficient is fixed) so that high orders stay
accurate whatever the units (e.g. x in V spanning a few mV); the coefficients are given back for x itself.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

MAX_ORDER = 9
# Errors as weight; the curves have no error column: σ or w from another curve.
WEIGHTS = {"none": "No weighting", "statistical": "Statistical (w = 1/|y|)",
           "instrumental": "Instrumental (w = 1/σ², σ: another curve)", "direct": "Direct weight (w: another curve)"}
RESIDUALS = {"regular": "Regular", "standardized": "Standardized", "studentized": "Studentized",
             "deleted": "Studentized deleted"}


def fit_mask(x: np.ndarray, y: np.ndarray, low: float | None = None, high: float | None = None,
             exclude: tuple[float, float] | None = None, weights: np.ndarray | None = None) -> np.ndarray:
    """The points a fit uses: finite, x from ``low`` to ``high`` (None: no limit), not inside ``exclude`` = (from,
    to), and a finite positive weight."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    keep = np.isfinite(x) & np.isfinite(y)
    with np.errstate(invalid="ignore"):
        if low is not None and high is not None:
            low, high = sorted((float(low), float(high)))
        if low is not None:
            keep &= x >= low
        if high is not None:
            keep &= x <= high
        if exclude is not None:
            a, b = sorted(float(v) for v in exclude)
            keep &= ~((x > a) & (x < b))
        if weights is not None:
            w = np.asarray(weights, dtype=float)
            keep &= np.isfinite(w) & (w > 0)
    return keep


def fit_weights(kind: str, y: np.ndarray, other: np.ndarray | None = None) -> np.ndarray | None:
    """The weights of :data:`WEIGHTS` ``kind`` for the values ``y``; ``other``: the curve giving σ (instrumental)
    or w (direct), on the same points.  None without weighting.  Points that cannot be weighted (y = 0, σ = 0...)
    get NaN (left out)."""
    if kind == "none":
        return None
    y = np.asarray(y, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        if kind == "statistical":
            w = 1.0 / np.abs(y)
        elif kind in ("instrumental", "direct"):
            if other is None or np.shape(other) != y.shape:
                raise ValueError("Choose the curve giving the weights (same points as the fitted curve)")
            other = np.asarray(other, dtype=float)
            w = 1.0 / other ** 2 if kind == "instrumental" else other.copy()
        else:
            raise ValueError(f"Unknown weighting {kind!r}")
    w[~np.isfinite(w) | (w <= 0)] = np.nan
    return w


# The t and F distributions by the special functions that scipy.stats computes them with (the same values): here,
# not scipy.stats, which takes seconds to import the first time a fit is shown.
def _t_quantile(confidence: float, dof: int) -> float:
    from scipy import special  # here: keeps start-up quick

    return float(special.stdtrit(dof, 0.5 + confidence / 2)) if dof > 0 else math.nan  # (stats.t.ppf)


def _t_probability(t: np.ndarray, dof: int) -> np.ndarray:
    from scipy import special

    with np.errstate(invalid="ignore"):  # (2 × stats.t.sf of |t|)
        return 2 * special.stdtr(dof, -np.abs(t)) if dof > 0 else np.full(np.shape(t), np.nan)


def _f_probability(f: float, df_model: int, dof: int) -> float:
    from scipy import special

    if not (df_model > 0 and dof > 0 and math.isfinite(f)):
        return math.nan
    return 1.0 if f <= 0 else float(special.fdtrc(df_model, dof, f))  # (stats.f.sf: 1 at and below 0)


def _basis_to_x(order: int, centre: float, scale: float) -> np.ndarray:
    """T with a = T @ c: the coefficients of x^k of Σ c_j ((x − centre) / scale)^j."""
    matrix = np.zeros((order + 1, order + 1))
    for j in range(order + 1):
        for k in range(j + 1):
            matrix[k, j] = math.comb(j, k) * (-centre) ** (j - k) / scale ** j
    return matrix


@dataclasses.dataclass
class PolynomialFit:
    """A fitted polynomial (see the module's description).  Build it with :func:`polynomial_fit` or
    :func:`linear_fit`."""

    order: int
    names: list[str]                 # of the parameters: "Intercept", "Slope" / "B0", "B1"...
    x: np.ndarray                    # the points fitted
    y: np.ndarray
    w: np.ndarray                    # their weights (1 without weighting)
    weighted: bool
    fixed: dict[int, float]          # power -> fixed value
    centre: float                    # t = (x − centre) / scale
    scale: float
    basis: np.ndarray                # c: p(x) = Σ c_k t^k
    free: list[int]                  # the powers fitted
    basis_covariance: np.ndarray     # (Aᵀ W A)⁻¹ of the free powers (t basis), not scaled
    leverage: np.ndarray             # diagonal of the hat matrix
    confidence: float = 0.95
    scale_error: bool = True

    # -- the polynomial ------------------------------------------------------------------
    def _t(self, x) -> np.ndarray:
        return (np.asarray(x, dtype=float) - self.centre) / self.scale

    def evaluate(self, x) -> np.ndarray:
        """p(x)."""
        return np.polynomial.polynomial.polyval(self._t(x), self.basis)

    @property
    def coefficients(self) -> np.ndarray:
        """B0 … Bn for x itself (in the data's units)."""
        return _basis_to_x(self.order, self.centre, self.scale) @ self.basis

    @property
    def fitted(self) -> np.ndarray:
        return self.evaluate(self.x)

    @property
    def residuals(self) -> np.ndarray:
        """y − p(x) of the points fitted."""
        return self.y - self.fitted

    # -- sums of squares -----------------------------------------------------------------
    @property
    def n(self) -> int:
        return int(self.x.size)

    @property
    def parameters(self) -> int:
        """The number of parameters fitted (fixed ones left out)."""
        return len(self.free)

    @property
    def dof(self) -> int:
        return self.n - self.parameters

    @property
    def intercept_free(self) -> bool:
        return 0 in self.free

    @property
    def rss(self) -> float:
        """Residual sum of squares, Σ w (y − ŷ)²."""
        return float(np.sum(self.w * self.residuals ** 2))

    @property
    def tss(self) -> float:
        """Total sum of squares: about the weighted mean (corrected) when the intercept is fitted, about the fixed
        intercept otherwise (uncorrected)."""
        if self.intercept_free:
            mean = float(np.sum(self.w * self.y) / np.sum(self.w))
            return float(np.sum(self.w * (self.y - mean) ** 2))
        return float(np.sum(self.w * (self.y - self.fixed.get(0, 0.0)) ** 2))

    @property
    def df_total(self) -> int:
        return self.n - 1 if self.intercept_free else self.n

    @property
    def df_model(self) -> int:
        return self.parameters - 1 if self.intercept_free else self.parameters

    @property
    def reduced_chi2(self) -> float:
        return self.rss / self.dof if self.dof > 0 else math.nan

    @property
    def r2(self) -> float:
        tss = self.tss
        return 1.0 - self.rss / tss if tss > 0 else math.nan

    @property
    def adj_r2(self) -> float:
        tss = self.tss
        if self.dof <= 0 or tss <= 0 or self.df_total <= 0:
            return math.nan
        return 1.0 - (self.rss / self.dof) / (tss / self.df_total)

    @property
    def pearson_r(self) -> float:
        """The (weighted) correlation coefficient of x and y."""
        w = self.w / np.sum(self.w)
        dx, dy = self.x - np.sum(w * self.x), self.y - np.sum(w * self.y)
        sxx, syy = np.sum(w * dx * dx), np.sum(w * dy * dy)
        return float(np.sum(w * dx * dy) / math.sqrt(sxx * syy)) if sxx > 0 and syy > 0 else math.nan

    @property
    def multiple_r(self) -> float:
        return math.sqrt(self.r2) if math.isfinite(self.r2) and self.r2 >= 0 else math.nan

    @property
    def rmse(self) -> float:
        """Root-MSE (SD): √(reduced χ²)."""
        return math.sqrt(self.reduced_chi2) if math.isfinite(self.reduced_chi2) else math.nan

    @property
    def durbin_watson(self) -> float:
        """Σ (eᵢ − eᵢ₋₁)² / Σ eᵢ² of the weighted residuals in the order of x: about 2 for independent residuals,
        towards 0 when neighbours follow each other (the model misses a trend)."""
        order = np.argsort(self.x, kind="stable")
        e = (np.sqrt(self.w) * self.residuals)[order]
        total = float(np.sum(e ** 2))
        return float(np.sum(np.diff(e) ** 2) / total) if total > 0 and e.size > 1 else math.nan

    def _information(self, penalty: float) -> float:
        rss = self.rss
        if self.n == 0 or rss <= 0:
            return math.nan
        return self.n * math.log(rss / self.n) + penalty * (self.parameters + 1)

    @property
    def aic(self) -> float:
        """Akaike information criterion, N ln(RSS/N) + 2K (K: the parameters fitted + 1)."""
        return self._information(2.0)

    @property
    def bic(self) -> float:
        """Bayesian information criterion, N ln(RSS/N) + K ln N."""
        return self._information(math.log(self.n) if self.n > 0 else math.nan)

    @property
    def f_value(self) -> float:
        if self.df_model <= 0 or not self.dof > 0:
            return math.nan
        ms_error = self.rss / self.dof
        return ((self.tss - self.rss) / self.df_model) / ms_error if ms_error > 0 else math.inf

    @property
    def f_probability(self) -> float:
        return _f_probability(self.f_value, self.df_model, self.dof)

    # -- parameters and their errors ---------------------------------------------------
    @property
    def error_factor(self) -> float:
        """What the covariance (Aᵀ W A)⁻¹ is multiplied with: the reduced χ² (Scale Error with sqrt(Reduced
        Chi-Sqr)), else 1."""
        return self.reduced_chi2 if self.scale_error else 1.0

    def _basis_covariance_full(self) -> np.ndarray:
        full = np.zeros((self.order + 1, self.order + 1))
        if self.free:
            full[np.ix_(self.free, self.free)] = self.basis_covariance * self.error_factor
        return full

    @property
    def covariance(self) -> np.ndarray:
        """Covariance of B0 … Bn (zero rows and columns for the fixed ones)."""
        matrix = _basis_to_x(self.order, self.centre, self.scale)
        return matrix @ self._basis_covariance_full() @ matrix.T

    @property
    def errors(self) -> np.ndarray:
        """Standard errors of B0 … Bn (0 for the fixed ones)."""
        return np.sqrt(np.clip(np.diag(self.covariance), 0.0, None))

    @property
    def correlation(self) -> np.ndarray:
        cov = self.covariance
        sd = np.sqrt(np.clip(np.diag(cov), 0.0, None))
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = cov / np.outer(sd, sd)
        corr[np.outer(sd, sd) == 0] = np.nan
        return corr

    @property
    def t_values(self) -> np.ndarray:
        with np.errstate(invalid="ignore", divide="ignore"):
            values = self.coefficients / self.errors
        values[[k for k in range(self.order + 1) if k in self.fixed]] = np.nan
        return values

    @property
    def probabilities(self) -> np.ndarray:
        """Prob>|t|: the probability that the parameter is 0 (two-sided t test)."""
        return _t_probability(self.t_values, self.dof)

    @property
    def t_critical(self) -> float:
        return _t_quantile(self.confidence, self.dof)

    def confidence_limits(self) -> tuple[np.ndarray, np.ndarray]:
        """(LCL, UCL) of B0 … Bn at the confidence level (fixed ones: their value)."""
        half = self.t_critical * self.errors
        return self.coefficients - half, self.coefficients + half

    def parameter_rows(self) -> list[dict]:
        """One row per parameter: name, value, error, t, prob, lcl, ucl, fixed."""
        values, errors, t, prob = self.coefficients, self.errors, self.t_values, self.probabilities
        lcl, ucl = self.confidence_limits()
        return [{"name": self.names[k], "value": float(values[k]), "error": float(errors[k]), "t": float(t[k]),
                 "prob": float(prob[k]), "lcl": float(lcl[k]), "ucl": float(ucl[k]), "fixed": k in self.fixed}
                for k in range(self.order + 1)]

    # -- quantities of the fit ---------------------------------------------------------
    def statistics(self) -> dict[str, float]:
        """The statistics of the fit, under their usual names (in the order shown)."""
        r_name, r_value = (("Pearson's r", self.pearson_r) if self.order == 1 and not self.fixed
                           else ("Multiple R", self.multiple_r))
        return {"Number of Points": self.n, "Degrees of Freedom": self.dof, "Reduced Chi-Sqr": self.reduced_chi2,
                "Residual Sum of Squares": self.rss, "R-Square (COD)": self.r2, "Adj. R-Square": self.adj_r2,
                r_name: r_value, "Root-MSE (SD)": self.rmse, "Norm of Residuals": math.sqrt(self.rss),
                "Durbin-Watson": self.durbin_watson, "AIC": self.aic, "BIC": self.bic, "F Value": self.f_value,
                "Prob>F": self.f_probability}

    def anova(self) -> list[tuple[str, int, float, float, float, float]]:
        """(source, DF, sum of squares, mean square, F value, Prob>F) of Model, Error and Total."""
        tss, rss = self.tss, self.rss
        ms_model = (tss - rss) / self.df_model if self.df_model > 0 else math.nan
        ms_error = rss / self.dof if self.dof > 0 else math.nan
        total = "Corrected Total" if self.intercept_free else "Uncorrected Total"
        return [("Model", self.df_model, tss - rss, ms_model, self.f_value, self.f_probability),
                ("Error", self.dof, rss, ms_error, math.nan, math.nan),
                (total, self.df_total, tss, math.nan, math.nan, math.nan)]

    def residuals_of(self, kind: str = "regular") -> np.ndarray:
        """The residuals of :data:`RESIDUALS` ``kind`` of the points fitted: regular y − ŷ; standardized
        √w (y − ŷ) / s; studentized: also divided by √(1 − h) (h: the leverage); studentized deleted: as if the
        point were left out of the fit."""
        e = self.residuals
        if kind == "regular":
            return e
        s = self.rmse
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.sqrt(self.w) * e / s
            if kind == "standardized":
                return r
            r = r / np.sqrt(np.clip(1.0 - self.leverage, 0.0, None))
            if kind == "studentized":
                return r
            if kind == "deleted":
                rest = self.dof - r ** 2
                return np.where(rest > 0, r * np.sqrt((self.dof - 1) / rest), np.nan)
        raise ValueError(f"Unknown residuals {kind!r}")

    def _rows(self, x) -> np.ndarray:
        t = self._t(x)
        return np.stack([t ** k for k in self.free], axis=-1) if self.free else np.zeros((*np.shape(t), 0))

    def fit_error(self, x) -> np.ndarray:
        """Standard error of p(x) (of the fitted curve) at ``x``."""
        rows = self._rows(x)
        cov = self.basis_covariance * self.error_factor
        return np.sqrt(np.clip(np.einsum("...i,ij,...j->...", rows, cov, rows), 0.0, None))

    def bands(self, x) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(confidence low, high, prediction low, high) at ``x``: where the fitted curve, and a new point
        measured at ``x``, lie at the confidence level.  The spread of a new point: the reduced χ² × the mean
        1/w of the points."""
        y, se = self.evaluate(x), self.fit_error(x)
        t = self.t_critical
        noise = self.reduced_chi2 * float(np.mean(1.0 / self.w)) if self.n else math.nan
        spread = np.sqrt(se ** 2 + noise)
        return y - t * se, y + t * se, y - t * spread, y + t * spread

    def find_x(self, y0: float, low: float | None = None, high: float | None = None) -> list[float]:
        """The x where p(x) = ``y0``, from ``low`` to ``high`` (None: the points fitted), rising."""
        if self.order == 0 or not math.isfinite(y0):
            return []
        c = self.basis.copy()
        c[0] -= y0
        while c.size > 1 and c[-1] == 0:
            c = c[:-1]
        if c.size < 2:
            return []
        roots = np.polynomial.polynomial.polyroots(c)
        real = roots[np.abs(roots.imag) <= 1e-7 * np.maximum(1.0, np.abs(roots.real))].real
        x = self.centre + self.scale * real
        low = float(self.x.min()) if low is None else low
        high = float(self.x.max()) if high is None else high
        low, high = sorted((low, high))
        margin = 1e-9 * max(abs(low), abs(high), high - low, 1e-300)
        return sorted(float(v) for v in x if low - margin <= v <= high + margin)

    def find_y(self, x0: float) -> tuple[float, float, float]:
        """(p(x0), its confidence limits)."""
        low, high, _p_low, _p_high = self.bands(np.array([x0]))
        return float(self.evaluate(np.array([x0]))[0]), float(low[0]), float(high[0])

    def _delta_error(self, gradient: np.ndarray) -> float:
        """Standard error of a function of B0 … Bn with this gradient (delta method)."""
        return float(math.sqrt(max(float(gradient @ self.covariance @ gradient), 0.0)))

    def x_intercept(self) -> tuple[float, float]:
        """A straight line: (x where it crosses y = 0, its standard error)."""
        a, b = self.coefficients[:2]
        if self.order != 1 or b == 0:
            return math.nan, math.nan
        x0 = -a / b
        return float(x0), self._delta_error(np.array([-1.0 / b, a / b ** 2]))

    def vertex(self) -> tuple[float, float, float, float]:
        """A parabola: (x, its error, y, its error) of its top or bottom (e.g. the centre of a peak)."""
        if self.order != 2 or self.coefficients[2] == 0:
            return math.nan, math.nan, math.nan, math.nan
        a, b, c = self.coefficients
        x0 = -b / (2 * c)
        y0 = a - b * b / (4 * c)
        x_error = self._delta_error(np.array([0.0, -1 / (2 * c), b / (2 * c * c)]))
        y_error = self._delta_error(np.array([1.0, -b / (2 * c), b * b / (4 * c * c)]))
        return float(x0), x_error, float(y0), y_error

    def equation(self, digits: int = 6, x_name: str = "x", y_name: str = "y") -> str:
        """E.g. "y = 1.2e-09 + 3.4e-08·x − 5e-07·x²"."""
        powers = "⁰¹²³⁴⁵⁶⁷⁸⁹"
        terms = []
        for k, value in enumerate(self.coefficients):
            if value == 0 and k in self.fixed:
                continue
            number = f"{abs(value):.{digits}g}"
            term = number if k == 0 else f"{number}·{x_name}" + (powers[k] if k > 1 else "")
            sign = "−" if value < 0 else "+"
            terms.append((sign, term))
        if not terms:
            return f"{y_name} = 0"
        first_sign, first = terms[0]
        text = ("−" if first_sign == "−" else "") + first
        for sign, term in terms[1:]:
            text += f" {sign} {term}"
        return f"{y_name} = {text}"


def polynomial_fit(x, y, order: int, weights=None, fixed: dict[int, float] | None = None, confidence: float = 0.95,
                   scale_error: bool = True, names: list[str] | None = None) -> PolynomialFit:
    """The polynomial of ``order`` fitted to the points (x, y) by least squares, each point weighted by
    ``weights`` (None: equal weights); ``fixed``: power -> value of coefficients kept at a value.  Points with
    NaN (or a weight that is not positive) are left out.  ValueError if the points cannot determine the
    polynomial."""
    order = int(order)
    if not 0 <= order <= MAX_ORDER:
        raise ValueError(f"The order of the polynomial must be from 0 to {MAX_ORDER}")
    x, y = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
    weighted = weights is not None
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float).ravel()
    if not (x.shape == y.shape == w.shape):
        raise ValueError("x, y and the weights must have the same number of points")
    keep = fit_mask(x, y, weights=w)
    x, y, w = x[keep], y[keep], w[keep]
    fixed = {int(k): float(v) for k, v in (fixed or {}).items() if 0 <= int(k) <= order and v is not None}
    free = [k for k in range(order + 1) if k not in fixed]
    if x.size < max(1, len(free)):
        raise ValueError(f"The fit needs at least {max(1, len(free))} points in the range (it has {x.size})")
    if free and np.unique(x).size < len(free):
        raise ValueError(f"The fit needs at least {len(free)} different x values (it has {np.unique(x).size})")
    if fixed:  # the fixed coefficients are those of x itself: t = x / scale, not shifted
        centre = 0.0
        scale = float(np.max(np.abs(x))) or 1.0
    else:
        centre = float((x.max() + x.min()) / 2)
        scale = float((x.max() - x.min()) / 2) or (abs(centre) or 1.0)
    t = (x - centre) / scale
    basis = np.zeros(order + 1)
    for k, value in fixed.items():
        basis[k] = value * scale ** k
    known = np.polynomial.polynomial.polyval(t, basis)
    sw = np.sqrt(w)
    if free:
        design = np.stack([t ** k for k in free], axis=1) * sw[:, None]
        u, s, vt = np.linalg.svd(design, full_matrices=False)
        if s[-1] <= s[0] * max(design.shape) * np.finfo(float).eps:
            raise ValueError("The points do not determine the polynomial (too few different x values for its order)")
        basis[free] = vt.T @ ((u.T @ ((y - known) * sw)) / s)
        covariance = (vt.T / s ** 2) @ vt
        leverage = np.sum(u ** 2, axis=1)
    else:
        covariance, leverage = np.zeros((0, 0)), np.zeros(x.size)
    if names is None:
        names = [f"B{k}" for k in range(order + 1)]
    return PolynomialFit(order=order, names=list(names), x=x, y=y, w=w, weighted=weighted, fixed=fixed,
                         centre=centre, scale=scale, basis=basis, free=free, basis_covariance=covariance,
                         leverage=leverage, confidence=float(confidence), scale_error=bool(scale_error))


def linear_fit(x, y, weights=None, intercept: float | None = None, slope: float | None = None,
               confidence: float = 0.95, scale_error: bool = True) -> PolynomialFit:
    """The straight line y = Intercept + Slope·x fitted to the points (see :func:`polynomial_fit`);
    ``intercept`` / ``slope``: a value to keep it at (None: fitted)."""
    fixed = {k: v for k, v in ((0, intercept), (1, slope)) if v is not None}
    return polynomial_fit(x, y, 1, weights=weights, fixed=fixed, confidence=confidence, scale_error=scale_error,
                          names=["Intercept", "Slope"])


def compare_orders(x, y, weights=None, highest: int = MAX_ORDER) -> list[dict]:
    """Polynomials of order 1 to ``highest`` fitted to the same points (as many as they determine): order,
    degrees of freedom, residual sum of squares, reduced χ², adjusted R², AIC, BIC and the F test of each order
    against the one before (Prob>F: the probability that the extra term is not needed)."""
    rows, previous = [], None
    for order in range(1, int(highest) + 1):
        try:
            fit = polynomial_fit(x, y, order, weights=weights)
        except ValueError:
            break
        if fit.dof <= 0:
            break
        f_value = probability = math.nan
        if previous is not None and fit.rss > 0:
            f_value = (previous.rss - fit.rss) / (fit.rss / fit.dof)
            probability = _f_probability(f_value, 1, fit.dof)
        rows.append({"order": order, "dof": fit.dof, "rss": fit.rss, "reduced_chi2": fit.reduced_chi2,
                     "adj_r2": fit.adj_r2, "aic": fit.aic, "bic": fit.bic, "f": f_value, "prob": probability})
        previous = fit
    return rows


def best_order(rows: list[dict]) -> int | None:
    """The order of :func:`compare_orders` with the lowest BIC (the best compromise between closeness and
    number of terms)."""
    finite = [row for row in rows if math.isfinite(row["bic"])]
    return min(finite, key=lambda row: row["bic"])["order"] if finite else None
