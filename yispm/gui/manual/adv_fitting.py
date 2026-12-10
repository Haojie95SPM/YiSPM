# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual, Advanced process (part 1): fitting — linear, polynomial, nonlinear and custom fits, reading their
results, peaks and baselines, superconducting gaps (one curve, many curves) and Kondo resonances."""

from .markup import page

PAGES = [
    page("advanced.linear", "Linear and polynomial fit",
         "A straight line or a polynomial fitted to a range of a curve, with weights, fixed coefficients, errors, "
         "statistics, ANOVA, residuals and bands.",
         """
<p><m>Advanced process ▸ Fitting ▸ Linear fit</m> / <m>Polynomial fit</m> (windows of curves) opens a window beside the
curve window; it stays open, and every change is fitted again at once (<i>Auto update</i>; off: the <i>Fit</i>
button).</p>
<h3>Input</h3>
<ul>
<li>The curve, as plotted (with the window's processing and normalisation).  The <b>range fitted</b> is a <b>blue band</b>
on the graph — drag it or its edges, type <i>From</i> / <i>To</i>, or <i>Whole curve</i> / <i>Zoomed view</i>.</li>
<li><i>Leave a range out of the fit</i> adds a <b>red band</b> whose points are not fitted (e.g. the gap and coherence
peaks of a superconductor, to fit the background around them; <i>Symmetric about 0</i>).</li>
</ul>
<h3>Fit Control</h3>
<ul>
<li>The polynomial <b>order</b> (1–9); <i>Find best order</i> fits them all to the same points and takes the lowest BIC
(the comparison — RSS, reduced χ², adjusted R², AIC, BIC, F test of each order against the one before — in <i>Compare
orders</i>).</li>
<li>Any coefficient <b>fixed</b> at a value (e.g. Intercept = 0: a line through the origin).</li>
<li><i>Errors as weight</i>: none, statistical (w = 1/|y|), instrumental (w = 1/σ², σ another curve of the graph) or a
direct weight; <i>Scale errors with √(reduced χ²)</i>; the confidence level (95 %); <i>Apparent fit</i> on the log10 axes
shown (a straight line on log–log axes: a power law).</li>
</ul>
<h3>Results</h3>
<p>The formula, typeset as in a paper; the equation; the <i>Parameters</i> (value, standard error, t-value, Prob&gt;|t|,
LCL, UCL, unit — and the X-intercept of a line, the vertex of a parabola); <i>Statistics</i>; <i>ANOVA</i>; the
<i>Covariance</i> / correlation matrix; <i>Residuals</i> (regular, standardized, studentized, studentized deleted — against
X, the fitted value, the order, or as a histogram); <i>Find X/Y</i> (the X where the fit reaches a Y; the Y at an X with its
confidence limits).  On the graph: the fitted curve, the <b>confidence band</b> and the <b>prediction band</b>.  How to
read them: [[advanced.fit-results]].</p>
<p><i>Copy report</i> (a table for a spreadsheet); <i>Create window</i>: the points with the fit and bands, or (arrow) the
residuals, <b>data − fit</b> or <b>data ÷ fit</b> over the whole curve (a background taken away or divided out), or
<i>Fit every curve plotted</i> (a table of every curve's parameters).</p>
<how>
<p><b>Data taken</b>: the <i>n</i> points (<i>x</i><sub>i</sub>, <i>y</i><sub>i</sub>) of the curve as plotted (processing and
normalisation included) inside the blue band and outside the red one, with data; with <i>Apparent fit</i>, (log₁₀ <i>x</i>,
log₁₀ <i>y</i>) of the axes shown.  <b>Weights</b> <i>w</i><sub>i</sub>: 1 (none), 1/|<i>y</i><sub>i</sub>| (statistical),
1/σ<sub>i</sub>² (instrumental, σ another curve) or the values of another curve (direct); points with a weight that is not
positive are left out.</p>
<p><b>Model</b>: the polynomial of order <i>m</i></p>
<formula>f(x) = a<sub>0</sub> + a<sub>1</sub>x + a<sub>2</sub>x² + … + a<sub>m</sub>x<sup>m</sup> &nbsp;&nbsp; (m = 1: the
straight line)</formula>
<p>(computed internally in the centred and scaled variable <i>t</i> = (<i>x</i> − <i>x</i><sub>c</sub>)/<i>s</i> for accuracy,
and converted back to the coefficients of <i>x</i>).  With the design matrix <i>A</i><sub>ik</sub> = <i>x</i><sub>i</sub><sup>k</sup>
(the free coefficients only; fixed ones moved to the left side) and <i>W</i> = diag(<i>w</i><sub>i</sub>), the
<b>weighted linear least squares</b> solution — direct, no iterations, no starting values — is</p>
<formula>â = (AᵀWA)<sup>−1</sup> AᵀW y, &nbsp;&nbsp; minimising χ² = RSS = Σ w<sub>i</sub> (y<sub>i</sub> − f(x<sub>i</sub>))²</formula>
<p><b>Errors</b>: Cov(â) = <i>s</i>² (<i>A</i>ᵀ<i>WA</i>)<sup>−1</sup>, <i>s</i>² = RSS/(<i>n</i> − <i>p</i>) (the reduced χ²) when
<i>Scale errors with √(reduced χ²)</i> is ticked, else 1; σ<sub>k</sub> = √Cov<sub>kk</sub>.  With ν = <i>n</i> − <i>p</i>
degrees of freedom (<i>p</i> free coefficients) and <i>T</i><sub>ν</sub> Student's distribution:</p>
<formula>t<sub>k</sub> = â<sub>k</sub> / σ<sub>k</sub>, &nbsp;&nbsp; Prob&gt;|t| = 2 [1 − T<sub>ν</sub>(|t<sub>k</sub>|)], &nbsp;&nbsp;
LCL, UCL = â<sub>k</sub> ∓ t<sub>crit</sub> σ<sub>k</sub>, &nbsp; t<sub>crit</sub> = T<sub>ν</sub><sup>−1</sup>(½ + level/2)</formula>
<p><b>Bands</b> at <i>x</i>, with <b>r</b>(<i>x</i>) = (1, <i>x</i>, …, <i>x</i><sup>m</sup>) of the free terms:</p>
<formula>confidence: f(x) ± t<sub>crit</sub> · se(x), &nbsp;&nbsp; se(x)² = <b>r</b>ᵀ Cov <b>r</b> &nbsp;&nbsp;&nbsp; prediction:
f(x) ± t<sub>crit</sub> · √( se(x)² + s² ⟨1/w⟩ )</formula>
<p><b>X-intercept</b> of a line: −<i>a</i><sub>0</sub>/<i>a</i><sub>1</sub>; <b>vertex</b> of a parabola:
−<i>a</i><sub>1</sub>/(2<i>a</i><sub>2</sub>); their errors by error propagation with the covariance.  <b>Find best order</b>:
orders 1 … 9 fitted to the same points, the lowest BIC kept (see [[advanced.fit-results]]).  <b>data − fit</b>, <b>data ÷
fit</b>: <i>y</i> − <i>f</i>(<i>x</i>), <i>y</i> / <i>f</i>(<i>x</i>) at every point of the curve.</p>
</how>
<example title="A background without the gap">
<p>Polynomial fit, order 3, range ±10 mV, <i>Leave a range out</i> ±2 mV (Symmetric about 0): the normal-state background
under a gap.  <i>Create window ▸ data ÷ fit</i>: the gap normalised to a flat background of 1.</p>
</example>
""",
         where=("Advanced process ▸ Fitting ▸ Linear fit", "Advanced process ▸ Fitting ▸ Polynomial fit"),
         code=("yispm/processing/fitting.py", "yispm/gui/fit_tools.py", "yispm/gui/formula_view.py")),
    page("advanced.nonlinear", "Nonlinear curve fit",
         "A function — exponentials, peaks, sigmoids, power laws, sine… — fitted by the Levenberg–Marquardt algorithm, "
         "with starting values found from the data.",
         """
<p><m>Advanced process ▸ Fitting ▸ Nonlinear curve fit</m> (windows of curves): a window beside the curve window with the
range bands, weighting, fitted curve and bands, residuals, <i>Find X/Y</i>, <i>Copy report</i> and <i>Create window</i> of
the linear fit.</p>
<h3>Choosing the function</h3>
<p><i>Settings ▸ Function Selection</i>: the category (<i>Basic Functions</i>: all 25 — Allometric1, Beta, Boltzmann, dHyperbl,
ExpAssoc, ExpDec1–3, ExpGrow1–2, Gauss, GaussAmp, Hyperbl, LJForce, LJPotential, Logistic, LogNormal, Lorentz, MorseForce,
MorsePotential, Poisson, Pulse, Rational0, Sine, Voigt; or one group: exponential, peak functions, growth / sigmoidal,
interatomic forces…) and the function, with its description, formula (as written and as printed) and a sample curve.  Choosing it finds <b>starting values</b> from the points of the range;
their curve is drawn <b>dashed</b> on the graph.</p>
<h3>Fitting</h3>
<ul>
<li><i>Parameters</i>: each value (the starting value — found by <i>Initialize</i> or typed — then the fitted one),
<b>Fixed</b>, the error and the dependency.  <i>Bounds</i>: lower and upper bounds (&lt; or ≤; empty: none).  <i>Code</i>:
how the function and its starting values are computed.</li>
<li><i>Fit Control</i>: weights, errors scaled with √(reduced χ²), the confidence level, the most iterations (400) and the
<b>tolerance</b> (1e-9).</li>
<li><i>Initialize</i>, <i>1 Iteration</i>, <i>Fit until converged</i>; the message line says whether the fit converged.</li>
</ul>
<p>Results: the parameters with errors, t, Prob&gt;|t|, limits and dependency; <b>derived parameters</b> with their errors
(FWHM and height of Gauss / Lorentz / Voigt, sigma, area, rates and half-lives of decays, period of the sine…); the
statistics, ANOVA, covariance and messages.  <i>Fit every curve plotted</i> finds starting values for each curve.</p>
<h3>The functions</h3>
<table cellspacing="0" cellpadding="3">
<tr><th align="left">Function</th><th align="left">Formula</th></tr>
<tr><td>Allometric1</td><td><i>y</i> = <i>a</i>·<i>x</i><sup>b</sup></td></tr>
<tr><td>Beta</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>·[1 + (<i>w</i><sub>2</sub> + <i>w</i><sub>3</sub> − 2)/(<i>w</i><sub>2</sub> −
1)·(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>1</sub>]<sup>w2 − 1</sup>·[1 − (<i>w</i><sub>2</sub> + <i>w</i><sub>3</sub> −
2)/(<i>w</i><sub>3</sub> − 1)·(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>1</sub>]<sup>w3 − 1</sup></td></tr>
<tr><td>Boltzmann</td><td><i>y</i> = <i>A</i><sub>2</sub> + (<i>A</i><sub>1</sub> − <i>A</i><sub>2</sub>) / (1 + exp((<i>x</i> −
<i>x</i><sub>0</sub>)/<i>dx</i>))</td></tr>
<tr><td>dHyperbl</td><td><i>y</i> = <i>P</i><sub>1</sub><i>x</i>/(<i>P</i><sub>2</sub> + <i>x</i>) + <i>P</i><sub>3</sub><i>x</i>/(<i>P</i><sub>4</sub>
+ <i>x</i>) + <i>P</i><sub>5</sub><i>x</i></td></tr>
<tr><td>ExpAssoc</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i><sub>1</sub>(1 − e<sup>−x/t1</sup>) + <i>A</i><sub>2</sub>(1 −
e<sup>−x/t2</sup>)</td></tr>
<tr><td>ExpDec1, 2, 3</td><td><i>y</i> = <i>y</i><sub>0</sub> + Σ<sub>k</sub> <i>A</i><sub>k</sub> e<sup>−x/tk</sup> (1, 2 or 3 terms);
derived: rate <i>k</i><sub>k</sub> = 1/<i>t</i><sub>k</sub>, half-life <i>t</i><sub>k</sub> ln 2</td></tr>
<tr><td>ExpGrow1, 2</td><td><i>y</i> = <i>y</i><sub>0</sub> + Σ<sub>k</sub> <i>A</i><sub>k</sub> e<sup>(x − x0)/tk</sup>; doubling
time <i>t</i><sub>k</sub> ln 2</td></tr>
<tr><td>Gauss</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>/(<i>w</i>√(π/2)) · exp(−2(<i>x</i> − <i>x</i><sub>c</sub>)²/<i>w</i>²) —
area <i>A</i>, σ = <i>w</i>/2, FWHM = <i>w</i>√(2 ln 2)</td></tr>
<tr><td>GaussAmp</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> exp(−(<i>x</i> − <i>x</i><sub>c</sub>)²/(2<i>w</i>²)) — FWHM =
2<i>w</i>√(2 ln 2), area = <i>A w</i>√(2π)</td></tr>
<tr><td>Hyperbl</td><td><i>y</i> = <i>P</i><sub>1</sub><i>x</i>/(<i>P</i><sub>2</sub> + <i>x</i>)</td></tr>
<tr><td>LJForce</td><td><i>y</i> = (12<i>E</i>/<i>d</i>)·[(<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − (<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>],
<i>d</i> = <i>x</i> − <i>z</i><sub>0</sub></td></tr>
<tr><td>LJPotential</td><td><i>y</i> = <i>E</i>·[(<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − 2(<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>],
<i>d</i> = <i>x</i> − <i>z</i><sub>0</sub></td></tr>
<tr><td>Logistic</td><td><i>y</i> = <i>A</i><sub>2</sub> + (<i>A</i><sub>1</sub> − <i>A</i><sub>2</sub>) / (1 + (<i>x</i>/<i>x</i><sub>0</sub>)<sup>p</sup>)</td></tr>
<tr><td>LogNormal</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>/(√(2π) <i>w x</i>) · exp(−[ln(<i>x</i>/<i>x</i><sub>c</sub>)]²/(2<i>w</i>²))</td></tr>
<tr><td>Lorentz</td><td><i>y</i> = <i>y</i><sub>0</sub> + (2<i>A</i>/π) · <i>w</i> / (4(<i>x</i> − <i>x</i><sub>c</sub>)² + <i>w</i>²) — area
<i>A</i>, FWHM <i>w</i>, height 2<i>A</i>/(π<i>w</i>)</td></tr>
<tr><td>MorseForce</td><td><i>y</i> = −(2<i>E</i>/λ)·[e<sup>−(x − ze)/λ</sup> − e<sup>−2(x − ze)/λ</sup>]</td></tr>
<tr><td>MorsePotential</td><td><i>y</i> = <i>E</i>·[(1 − e<sup>−(x − ze)/λ</sup>)² − 1]</td></tr>
<tr><td>Poisson</td><td><i>y</i> = <i>y</i><sub>0</sub> + e<sup>−r</sup> <i>r</i><sup>x</sup> / <i>x</i>!</td></tr>
<tr><td>Pulse</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i>(1 − e<sup>−(x − x0)/t1</sup>)<sup>P</sup> e<sup>−(x − x0)/t2</sup>
(<i>y</i> = <i>y</i><sub>0</sub> for <i>x</i> &lt; <i>x</i><sub>0</sub>)</td></tr>
<tr><td>Rational0</td><td><i>y</i> = (<i>b</i> + <i>c x</i>) / (1 + <i>a x</i>)</td></tr>
<tr><td>Sine</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> sin(π(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i>) — period 2<i>w</i></td></tr>
<tr><td>Voigt</td><td><i>y</i> = <i>y</i><sub>0</sub> + <i>A</i> (2 ln 2/π<sup>3/2</sup>)(<i>w</i><sub>L</sub>/<i>w</i><sub>G</sub>²) ∫ e<sup>−t²</sup> /
[(√ln 2 · <i>w</i><sub>L</sub>/<i>w</i><sub>G</sub>)² + (√(4 ln 2)(<i>x</i> − <i>x</i><sub>c</sub>)/<i>w</i><sub>G</sub> − <i>t</i>)²] d<i>t</i> — a
Gaussian (FWHM <i>w</i><sub>G</sub>) convolved with a Lorentzian (FWHM <i>w</i><sub>L</sub>); FWHM ≈ 0.5346 <i>w</i><sub>L</sub> +
√(0.2166 <i>w</i><sub>L</sub>² + <i>w</i><sub>G</sub>²)</td></tr>
</table>
<how>
<p><b>Data taken</b>: the points of the range as for the linear fit ([[advanced.linear]]), with their weights
<i>w</i><sub>i</sub>.</p>
<p><b>Levenberg–Marquardt</b>: the parameters <b>p</b> minimise χ² = Σ <i>w</i><sub>i</sub> (<i>y</i><sub>i</sub> −
<i>f</i>(<i>x</i><sub>i</sub>; <b>p</b>))².  At each iteration, with the weighted residuals <i>r</i><sub>i</sub> =
√<i>w</i><sub>i</sub> (<i>y</i><sub>i</sub> − <i>f</i>(<i>x</i><sub>i</sub>)) and the weighted Jacobian <i>J</i><sub>ij</sub> =
√<i>w</i><sub>i</sub> ∂<i>f</i>(<i>x</i><sub>i</sub>)/∂<i>p</i><sub>j</sub> (central differences, one-sided at a bound), its columns
scaled to unit length (<i>J̃</i> = <i>J</i> <i>D</i><sup>−1</sup>, <i>D</i> = diag(|<i>J</i><sub>·j</sub>|)), the step δ solves</p>
<formula>( J̃ᵀJ̃ + λ I ) D δ = J̃ᵀ r</formula>
<p>λ starts at 10<sup>−3</sup>.  The trial <b>p</b> + δ (kept within the bounds) is accepted if it does not raise χ², and
λ is divided by 10; otherwise λ is multiplied by 10 and the step solved again (small λ: a Gauss–Newton step, fast near the
minimum; large λ: a short gradient-descent step, safe far from it).  <b>Converged</b>: (χ²<sub>old</sub> −
χ²<sub>new</sub>)/χ²<sub>new</sub> &lt; <i>tolerance</i> (10<sup>−9</sup>), or no step lowers χ² any more; else it stops after the
most iterations (400).</p>
<p><b>Errors</b>: from the Jacobian at the minimum, Cov = <i>s</i>² (<i>J</i>ᵀ<i>J</i>)<sup>−1</sup> (computed by a singular value
decomposition of <i>J̃</i>; <i>s</i>² = reduced χ² when scaled); directions the data do not determine (singular values ≈ 0)
leave those parameters' errors unknown.  <b>Dependency</b> of <i>p</i><sub>j</sub>: 1 − 1/[(<i>J̃</i>ᵀ<i>J̃</i>)<sup>−1</sup>]<sub>jj</sub>
(= 1 − 1/VIF).  <b>Derived parameters</b> <i>g</i>(<b>p</b>): σ<sub>g</sub>² = ∇<i>g</i>ᵀ Cov ∇<i>g</i>.  t, Prob&gt;|t|, limits
and bands as for the linear fit, with <b>r</b>(<i>x</i>) = ∂<i>f</i>(<i>x</i>)/∂<b>p</b>.</p>
<p>A nonlinear fit finds the minimum <b>nearest its starting values</b>: good starting values matter, hence the estimates
from the data (a peak's top and its width at half height, the time constants of exponentials from a search on a grid,
the frequency of a sine…).</p>
</how>
<tip>If the fit does not converge: fix a parameter you know, narrow the range, add bounds, or Initialize again.  A
dependency near 1 means the data cannot tell that parameter from the others: fix one of them.</tip>
""",
         where=("Advanced process ▸ Fitting ▸ Nonlinear curve fit",),
         code=("yispm/processing/nonlinear.py", "yispm/gui/nlfit_dialog.py")),
    page("advanced.force-distance", "Force-distance curve fitting",
         "Fit a model of the tip–sample force to a force–distance curve: van der Waals and electrostatic attraction, or "
         "contact mechanics (Hertz, Sneddon, DMT, films) — Hamaker constant, Young's modulus, contact point.",
         """
<p><m>Advanced process ▸ Fitting ▸ Force-distance curve fitting</m> opens the window of the [[advanced.nonlinear]] with the
models of force–distance curves instead of the basic functions: the same range band on the graph, Parameters (fixed or
free), Bounds, iterations, errors, derived parameters, residuals and <i>Create window</i>.  Its settings are kept apart.</p>
<ul>
<li><b>Non-contact</b> (the attraction across a gap <i>D</i> = <i>x</i> − <i>x</i><sub>0</sub>; <i>x</i><sub>0</sub>: where
the surfaces would touch; the points with <i>D</i> ≤ 0 have no value): van der Waals of a sphere (near, and at any distance),
a cone, a four-sided pyramid, a flat-ended cylinder (Hamaker constant <i>H</i>), and the electrostatic attraction of a
sphere at a voltage <i>V</i>.  Each with a baseline <i>y</i><sub>0</sub>.</li>
<li><b>Contact</b> (an indentation δ = <i>x</i><sub>0</sub> − <i>x</i> &gt; 0; <i>x</i><sub>0</sub>: the contact point,
contact towards <b>smaller</b> <i>x</i>; before it <i>y</i> = <i>y</i><sub>0</sub>): Hertz (sphere), Sneddon (cone), a
four-sided pyramid, a flat punch, DMT (Hertz with adhesion), and Hertz / Sneddon on a film of thickness <i>h</i> bonded to,
or lying free on, a hard substrate (Young's modulus <i>E</i>, Poisson ratio ν, rigid tip).</li>
</ul>
<p>A curve recorded with its contact towards larger <i>x</i> is first mirrored: Curve tool bar ▸ Invert the curve (X-axis)
([[curves.processing]]).  Quantities that appear only as a product cannot all be fitted — <i>H</i> and <i>R</i>; <i>V</i>²
and <i>R</i>; <i>E</i> and √<i>R</i> —: the tip's radius and angles, ν and <i>h</i> are <b>fixed</b> at first (give their
values in the Parameters tab); untick <i>Fixed</i> to fit one.</p>
<how>
<p><b>Data taken</b>: the points of the curve in the range (as displayed), <i>x</i> the distance (m) and <i>y</i> the
force (N); E* = <i>E</i>/(1 − ν²).  The tip's angles are in degrees (half-angle α).</p>
<p><b>Non-contact</b> (<i>D</i> = <i>x</i> − <i>x</i><sub>0</sub>):</p>
<formula>sphere: y = y<sub>0</sub> − H R / (6 D²); &nbsp; sphere, any distance: y = y<sub>0</sub> − 2 H R³ / (3 D² (D + 2R)²)</formula>
<formula>cone: y = y<sub>0</sub> − H tan²α / (6 D); &nbsp; pyramid: y = y<sub>0</sub> − 2 H tan²α / (3π D); &nbsp; flat
cylinder: y = y<sub>0</sub> − H R² / (6 D³)</formula>
<formula>electrostatic sphere: y = y<sub>0</sub> − π ε<sub>0</sub> R V² / D</formula>
<p>(the sphere at any distance is the exact sum of the pair attractions of a sphere and a half-space; for <i>D</i> ≪
<i>R</i> it becomes the first formula).</p>
<p><b>Contact</b> (δ = max(<i>x</i><sub>0</sub> − <i>x</i>, 0)):</p>
<formula>Hertz: y = y<sub>0</sub> + 4/3 E* √R δ<sup>3/2</sup>; &nbsp; DMT: y = −F<sub>ad</sub> + 4/3 E* √R δ<sup>3/2</sup></formula>
<formula>Sneddon: y = y<sub>0</sub> + 2/π E* tanα δ²; &nbsp; pyramid: y = y<sub>0</sub> + 0.7453 E* tanα δ²; &nbsp; flat punch:
y = y<sub>0</sub> + 2 E* a δ</formula>
<p><b>Films</b>: the Hertz force × <i>f</i>(χ), χ = √(<i>R</i>δ)/<i>h</i> (Dimitriadis et al., 2002):</p>
<formula>f = 1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴, &nbsp; c₁ = −2α/π, c₂ = 4α²/π², c₃ = −8(α³ + 4π²β/15)/π³, c₄ = −16α(α³ +
3π²β/5)/π⁴</formula>
<p>with, for a bonded film, α = −(1.2876 − 1.4678ν + 1.3442ν²)/(1 − ν), β = (0.6387 − 1.0277ν + 1.5164ν²)/(1 − ν); for a
free film, α = −0.347(3 − 2ν)/(1 − ν), β = 0.056(5 − 2ν)/(1 − ν).  The Sneddon force × (1 + ζ·2tanα/π²·δ/<i>h</i> +
16ζ²tan²α·δ²/<i>h</i>²), ζ = 1.7795 (bonded) or 0.388 (free) (Gavara and Chadwick, 2012).</p>
<p><b>Starting values</b>: <i>x</i><sub>0</sub> from a search — gaps <i>x</i><sub>min</sub> − <i>s</i>·span below the data
(<i>s</i> on a log grid from 10<sup>−3</sup> to 2), or contact points on a grid over the data —, and for each candidate the
amplitude (<i>H</i>, <i>V</i>², <i>E</i>, <i>F</i><sub>ad</sub>) and the baseline by linear least squares (the model is
linear in them); the best candidate is kept.  Then the fit of the [[advanced.nonlinear]] (Levenberg–Marquardt).</p>
<p><b>Derived parameters</b>: E* (contact), <i>H</i>·<i>R</i> (vdW sphere), the work of adhesion <i>F</i><sub>ad</sub>/(2π<i>R</i>)
(DMT), the contact stiffness 2E*<i>a</i> (flat punch).</p>
</how>
<tip>Fit the approach curve for the elastic models and the retract curve for adhesion (DMT); keep the range within small
indentations (δ ≪ <i>R</i> for a sphere).  For the attractive part, start the range a little away from the jump to
contact.</tip>
""",
         where=("Advanced process ▸ Fitting ▸ Force-distance curve fitting",),
         code=("yispm/processing/force_curves.py", "yispm/gui/nlfit_dialog.py (ForceDistanceFitDialog)"),
         see=("advanced.nonlinear", "advanced.fit-results")),
    page("advanced.custom", "Custom defined fit",
         "Fit any function you write as a formula of x — several lines, conditions, special functions, physical "
         "constants — with automatic starting values.",
         """
<p><m>Advanced process ▸ Fitting ▸ Custom defined fit</m> (windows of curves) fits <b>any function you write</b>, as the
Nonlinear curve fit does (the same parameters, Fixed, Bounds, iterations, results, residuals, Copy report, Create
window).</p>
<h3>Function Definition</h3>
<p>The name, a description and the <b>formula of y</b>: one expression (<code>y0 + A*exp(-x/t)</code>, with <code>y =</code> or
not) or several lines — intermediate quantities, then y:</p>
<p><code>u = (x - xc)/w</code><br><code>y = y0 + A*exp(-u^2/2)</code></p>
<ul>
<li><code>^</code> or <code>**</code> for powers; also the signs the program writes (<code>·</code>, <code>×</code>,
<code>−</code>, <code>²</code>, <code>√(…)</code>); <code>#</code> starts a comment.</li>
<li>Comparisons, <code>and</code> / <code>or</code> / <code>not</code>, <code>a if condition else b</code> and
<code>where(condition, a, b)</code> work point by point — piecewise functions.</li>
<li>Functions (<i>Function ▾</i>): exp, ln / log, log10, sqrt, abs, sign, step, min, max, trigonometric and hyperbolic
functions and their inverses, erf, erfc, gamma, beta, Bessel functions besselj / bessely / besseli / besselk, sigmoid,
<b>fermi(E, kT)</b>, <b>voigt(x, sigma, gamma)</b>…</li>
<li>Constants (<i>Constant ▾</i>, SI): pi, kB, kB_eV, q_e, m_e, h_Planck, hbar, hbar_eV, c_light, eps0, mu0, mu_B, mu_B_eV,
G_0, Phi_0, N_A.</li>
<li><b>Every other name is a parameter</b>, in the order it first appears.</li>
</ul>
<p>A moment after typing, the formula is shown <b>as printed</b> below the box (subscripts, Greek letters, stacked
fractions, braces for conditions) — check that it reads as you meant — then its parameters, or what is wrong and on which
line.</p>
<h3>Parameters</h3>
<p><i>Parameter Definition</i>: each parameter's meaning, <b>unit</b> (none, x, y, y·x, 1/x, y/x, y/x², y/x³, energy, kelvin —
the units of the results, and the scale its starting value is searched on) and <b>starting value</b>: <i>auto</i>, a number,
or an expression of the parameters above and of the data of the range — xmin, xmax, xmid, xspan, ymin, ymax, ymean,
yspan, y_first, y_last, x_at_ymax, x_at_ymin, slope, intercept, area, baseline, peak_x, peak_height, peak_fwhm, step_x,
period (e.g. <code>peak_fwhm/2.355</code>).  <i>Derived Parameters</i>: quantities of the fitted ones, e.g. <code>FWHM =
2*sqrt(2*ln(2))*w</code>, with their errors.</p>
<h3>Your functions</h3>
<p>Kept <b>without saving</b>: a function changed is kept in the <i>Functions</i> list as soon as it can be used, and the one
used last comes back next time.  <i>New</i>, <i>Delete</i>, <b>Import… / Export…</b> (<code>.yifit</code> files, to use them
on another computer or share them).  Examples to start from: Gauss + line, Fermi edge, Two slopes (a kink), Damped
sine.</p>
<how>
<p>The formula is checked and compiled by the program itself: only numbers, names, arithmetic and the listed functions are
accepted — a function file received from someone cannot run any other code.  <b>Auto</b> starting values: a parameter that
enters the formula linearly (an amplitude, an offset, a slope) is solved by linear least squares for the others' values —
writing <i>y</i> = Σ<sub>l</sub> <i>a</i><sub>l</sub> <i>g</i><sub>l</sub>(<i>x</i>; θ) + <i>h</i>(<i>x</i>; θ), for given θ the
<i>a</i><sub>l</sub> = argmin Σ (<i>y</i><sub>i</sub> − <i>h</i> − Σ <i>a</i><sub>l</sub><i>g</i><sub>l</sub>)² are found directly —;
the other parameters θ are searched along the scale of their unit (positions and widths along x…) for the lowest χ².  The
fit itself is the Levenberg–Marquardt fit of [[advanced.nonlinear]], with the same errors and statistics.</p>
</how>
<example title="A Fermi edge">
<p><code>y = y0 + A*fermi(x - E0, kB_eV*T)</code> with E0 unit <i>energy</i>, T unit <i>kelvin</i> (starting value 5), y0 and
A auto: fits the edge position and an effective temperature.</p>
</example>
""",
         where=("Advanced process ▸ Fitting ▸ Custom defined fit",),
         code=("yispm/processing/custom_fit.py", "yispm/gui/custom_fit_dialog.py", "yispm/gui/formula_view.py")),
    page("advanced.fit-results", "Reading fit results",
         "What the parameters' errors, R², reduced χ², AIC / BIC, dependency, ANOVA, bands and residuals tell you.",
         """
<p>Every fit window (linear, polynomial, nonlinear, custom, gap, Kondo) gives the same kinds of results.  With n points,
p free parameters, residuals r<sub>i</sub> = y<sub>i</sub> − f(x<sub>i</sub>) and weights w<sub>i</sub>:</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Result</th><th align="left">Meaning</th></tr>
<tr><td valign="top"><b>Standard error</b></td><td>the uncertainty of a parameter, from the covariance matrix (scaled by
√(reduced χ²) when ticked: the scatter of the points sets the error).</td></tr>
<tr><td valign="top"><b>t-value</b>, <b>Prob&gt;|t|</b></td><td>value / error, and the probability of so large a value if the
parameter were really 0 — small (&lt; 0.05): the parameter is needed.</td></tr>
<tr><td valign="top"><b>LCL</b>, <b>UCL</b></td><td>the lower and upper confidence limits at the chosen level (95 %).</td></tr>
<tr><td valign="top"><b>Dependency</b></td><td>how much of a parameter's effect the others can reproduce (0 … 1; 1 − 1/VIF).
Near 1: the parameter is not determined by the data — fix it or another one.</td></tr>
<tr><td valign="top"><b>RSS</b></td><td>residual sum of squares Σ w<sub>i</sub> r<sub>i</sub>².</td></tr>
<tr><td valign="top"><b>Reduced χ²</b></td><td>RSS / (n − p): the variance of the points about the fit.  With true
weights 1/σ², about 1 for a good fit; much larger: the model misses something.</td></tr>
<tr><td valign="top"><b>R²</b> (COD), <b>adjusted R²</b></td><td>1 − RSS / TSS: the share of the data's variance the fit explains;
adjusted R² penalises extra parameters: 1 − (RSS/(n − p)) / (TSS/(n − 1)).</td></tr>
<tr><td valign="top"><b>Root-MSE</b></td><td>√(reduced χ²): the typical deviation of a point from the fit.</td></tr>
<tr><td valign="top"><b>AIC</b>, <b>BIC</b></td><td>n·ln(RSS/n) + 2(p + 1) and n·ln(RSS/n) + ln(n)·(p + 1): compare models fitted to
the <i>same</i> points — the lower, the better (BIC punishes extra parameters more).</td></tr>
<tr><td valign="top"><b>F</b>, <b>Prob&gt;F</b></td><td>whether the model explains significantly more than nothing (ANOVA).  In
<i>Compare orders</i>: whether each extra order is worth it.</td></tr>
<tr><td valign="top"><b>Durbin–Watson</b></td><td>about 2 when successive residuals are independent; much less than 2: the
residuals come in runs — the model misses a shape.</td></tr>
<tr><td valign="top"><b>Confidence band</b></td><td>where the true curve lies (at the confidence level).</td></tr>
<tr><td valign="top"><b>Prediction band</b></td><td>where a new measured point would lie — wider, it includes the scatter of the
points.</td></tr>
<tr><td valign="top"><b>Residuals</b></td><td>regular r<sub>i</sub>; standardized (÷ root-MSE); studentized (÷ their own
standard deviation, which depends on the point's leverage); studentized deleted (the point left out of the fit) — beyond
±3: possible outliers.</td></tr>
</table>
<how>
<p>The formulas, with <i>n</i> points, <i>p</i> free parameters, ν = <i>n</i> − <i>p</i>, weights <i>w</i><sub>i</sub> (1
without weighting), fitted values <i>ŷ</i><sub>i</sub> and residuals <i>r</i><sub>i</sub> = <i>y</i><sub>i</sub> −
<i>ŷ</i><sub>i</sub>:</p>
<formula>RSS = Σ w<sub>i</sub> r<sub>i</sub>², &nbsp;&nbsp; TSS = Σ w<sub>i</sub> (y<sub>i</sub> − ȳ<sub>w</sub>)², &nbsp; ȳ<sub>w</sub> = Σ
w<sub>i</sub>y<sub>i</sub> / Σ w<sub>i</sub></formula>
<p>(TSS about the fixed intercept instead of ȳ<sub>w</sub> when the intercept is fixed: then ν<sub>total</sub> = <i>n</i>,
else <i>n</i> − 1; ν<sub>model</sub> = <i>p</i> − 1 with a free intercept, else <i>p</i>).</p>
<formula>reduced χ² = s² = RSS/ν, &nbsp; Root-MSE = s, &nbsp; R² = 1 − RSS/TSS, &nbsp; adj. R² = 1 − (RSS/ν) /
(TSS/ν<sub>total</sub>)</formula>
<formula>AIC = n ln(RSS/n) + 2(p + 1), &nbsp;&nbsp; BIC = n ln(RSS/n) + (p + 1) ln n</formula>
<formula>F = [ (TSS − RSS)/ν<sub>model</sub> ] / (RSS/ν), &nbsp;&nbsp; Prob&gt;F = 1 − F<sub>νmodel, ν</sub>(F)</formula>
<formula>Durbin–Watson = Σ<sub>i≥2</sub> (e<sub>i</sub> − e<sub>i−1</sub>)² / Σ e<sub>i</sub>², &nbsp; e<sub>i</sub> = √w<sub>i</sub>
r<sub>i</sub> in the order of x</formula>
<p><b>ANOVA</b>: Model (ν<sub>model</sub>, TSS − RSS), Error (ν, RSS), Total (ν<sub>total</sub>, TSS), each sum of squares
also divided by its degrees of freedom (mean square), with F and Prob&gt;F.  <b>Residuals</b>, with the leverage
<i>h</i><sub>i</sub> (the diagonal of the hat matrix <i>H</i> = <i>J</i>(<i>J</i>ᵀ<i>J</i>)<sup>−1</sup><i>J</i>ᵀ of the weighted design
matrix or Jacobian <i>J</i>):</p>
<formula>standardized: √w<sub>i</sub> r<sub>i</sub>/s, &nbsp;&nbsp; studentized: √w<sub>i</sub> r<sub>i</sub> / (s√(1 −
h<sub>i</sub>)) = ρ<sub>i</sub>, &nbsp;&nbsp; studentized deleted: ρ<sub>i</sub> √( (ν − 1)/(ν − ρ<sub>i</sub>²) )</formula>
<p><b>Pearson's r</b> (linear fits): the weighted correlation of <i>x</i> and <i>y</i>.  t-values, limits and bands: see
[[advanced.linear]].</p>
</how>
<tip>Always look at the <b>residual plot</b>: a good fit leaves residuals scattered randomly about zero.  A wave, a
slope or a peak in them shows what the model is missing, whatever R² says (R² is often 0.99 for a poor fit of a smooth
curve).</tip>
<note>The errors assume independent points and a correct model.  Points measured with a lock-in time constant longer
than the point spacing are correlated: the true errors are larger than shown.</note>
""",
         see=("advanced.linear", "advanced.nonlinear"),
         code=("yispm/processing/fitting.py", "yispm/processing/nonlinear.py")),
    page("advanced.peaks", "Peaks/dips and baseline",
         "A wizard: a baseline subtracted or divided, then the peaks and dips found, measured and integrated — and "
         "the gap of a superconductor from its coherence peaks.",
         """
<p><m>Advanced process ▸ Peaks/dips and baseline</m> (windows of curves) opens the <b>Peak Analyzer</b> beside the curve window:
the map of its pages on top (click one to go there), <i>Prev</i> / <i>Next</i> / <i>Finish</i>, and on the right a
<b>preview</b> of the curve with its baseline taken away, the peaks (▼ red) and dips (▲ blue) numbered, their FWHM and
areas.</p>
<ol>
<li><b>Goal</b>: <i>Integrate Peaks</i>, <i>Create Baseline</i>, <i>Subtract Baseline</i> or <i>Find Peaks</i> (the pages follow);
the curve; the range (blue band); <i>Apply to</i> this curve or every curve plotted; <i>Recalculate</i> Auto or Manual.</li>
<li><b>Baseline Mode</b> (dashed on the graph): <i>Constant</i> (minimum, maximum, mean, median of the range, or a value),
<i>User Defined</i> (anchor points — <i>Find</i> places them, add / remove / drag them, <i>Snap to spectrum</i>; joined by
a line, a spline, PCHIP, Akima or a polynomial), <i>Use Existing Dataset</i> (a curve of any window, e.g. a spectrum above
T<sub>c</sub>), <i>XPS (Shirley)</i>, <i>End Points Weighted</i>, <i>Straight Line</i>, <i>Asymmetric Least Squares
Smoothing</i> (λ, asymmetry p, iterations), <i>Polynomial (exclude a range)</i> (fitted outside a red band), <i>None</i>.</li>
<li><b>Baseline Treatment</b>: <i>Subtract</i> (y − baseline) or <i>Divide</i> (y ÷ baseline: the background becomes 1); the
baseline smoothed or shifted.</li>
<li><b>Find Peaks</b>: peaks, dips or both; <i>Local Maximum</i>, <i>Window Search</i>, <i>1st Derivative</i> or <i>2nd
Derivative</i> (also shoulders); Savitzky–Golay smoothing first; minimum height, <b>prominence</b> (raise it to leave out
the noise), distance, number of peaks; <i>Add</i> / <i>Remove</i> peaks by clicking.  The table: centre, height, FWHM,
prominence; with peaks either side of 0 V, <b>Δ = (V₊ − V₋)/2</b> of the coherence peaks, their centre, the ratio of their
heights and the normalised zero-bias value.</li>
<li><b>Integrate Peaks</b>: limits where the peak meets the baseline (or the valley to the next one) or centre ± half
widths; area, share of the total, centroid.</li>
<li><b>Finish</b>: windows of the treated curve(s) (peaks labelled), of the curve with its baseline, of the baseline alone;
the table of peaks.</li>
</ol>
<how>
<p><b>Data taken</b>: the points of the curve as plotted inside the range, sorted by <i>x</i> (points without data left
out).</p>
<p><b>Baselines</b> <i>b</i>(<i>x</i>):</p>
<ul>
<li><i>Constant</i>: min, max, mean or median of <i>y</i> over the range, or the value typed.  <i>Straight Line</i>: through
the curve at two X (each value the mean of a few points).  <i>End Points Weighted</i>: a polynomial fitted by least squares
to the points of both ends (a % of the points each).  <i>Polynomial (exclude a range)</i>: a polynomial of the order chosen
fitted by least squares to the points outside the red band.  <i>Use Existing Dataset</i>: another curve, interpolated
linearly.  <i>User Defined</i>: the anchors joined by straight lines, a cubic spline, PCHIP, Akima or a least-squares
polynomial (constant beyond the end anchors).</li>
<li><i>Asymmetric Least Squares</i> (Eilers &amp; Boelens): the smooth curve <i>z</i> minimising</li>
</ul>
<formula>Σ<sub>i</sub> w<sub>i</sub> (y<sub>i</sub> − z<sub>i</sub>)² + λ Σ<sub>i</sub> (z<sub>i+1</sub> − 2z<sub>i</sub> + z<sub>i−1</sub>)²,
&nbsp;&nbsp; λ = 10<sup>smoothness</sup></formula>
<p>solved as the sparse linear system (<i>W</i> + λ<i>D</i>ᵀ<i>D</i>) <i>z</i> = <i>W y</i>; then <i>w</i><sub>i</sub> = <i>p</i>
(asymmetry) where <i>y</i><sub>i</sub> &gt; <i>z</i><sub>i</sub> and 1 − <i>p</i> where below, and again, until the weights stop
changing (the iterations given at most) — the curve hugs the bottom of the data, under the peaks (the top, for
dips).</p>
<ul>
<li><i>XPS (Shirley)</i>: from <i>y</i><sub>a</sub> (left end) to <i>y</i><sub>b</sub> (right end), iterated until it stops
changing:</li>
</ul>
<formula>b(x) = y<sub>b</sub> + (y<sub>a</sub> − y<sub>b</sub>) · S(x) / S(x<sub>a</sub>), &nbsp;&nbsp; S(x) = ∫ (y − b) dx′ from x to the
right end</formula>
<p><b>Treatment</b>: <i>y</i>′ = <i>y</i> − <i>b</i> (Subtract; reference level 0) or <i>y</i>′ = <i>y</i> / <i>b</i> (Divide;
reference level 1).</p>
<p><b>Finding peaks</b> (on <i>s</i> = ±<i>y</i>′, + for peaks, − for dips; optionally smoothed first by a 2nd-order
Savitzky–Golay filter): <i>Local Maximum</i> — the points higher than both neighbours; <i>Window Search</i> — the points
equal to the maximum of the 2<i>w</i> + 1 points around them; <i>1st Derivative</i> — where d<i>s</i>/d<i>x</i> changes from
&gt; 0 to ≤ 0; <i>2nd Derivative</i> — the maxima of −d²<i>s</i>/d<i>x</i>² (shoulders too).  Candidates below the minimum
height or prominence, or closer than the distance to a higher one, are dropped.</p>
<p><b>Each peak</b> at point <i>i</i>: the <b>centre</b> is the vertex of the parabola <i>a</i>(<i>x</i> − <i>x</i><sub>i</sub>)² +
<i>b</i>(<i>x</i> − <i>x</i><sub>i</sub>) + <i>c</i> through points <i>i</i> − 1, <i>i</i>, <i>i</i> + 1: <i>x</i><sub>c</sub> =
<i>x</i><sub>i</sub> − <i>b</i>/2<i>a</i>, value <i>c</i> − <i>b</i>²/4<i>a</i>; the <b>height</b> <i>H</i> = value − reference;
the <b>prominence</b> is how far it rises above the higher of the two lowest points separating it from higher peaks on
either side; the <b>FWHM</b> = <i>x</i><sub>R</sub> − <i>x</i><sub>L</sub>, where the curve crosses reference + <i>H</i>/2 on
each side (interpolated linearly).</p>
<p><b>Integrate</b>: between the limits <i>x</i><sub>1</sub>, <i>x</i><sub>2</sub>, by trapezoids,</p>
<formula>area = ∫<sub>x1</sub><sup>x2</sup> (y′ − ref) dx, &nbsp;&nbsp; centroid = ∫ x (y′ − ref) dx / ∫ (y′ − ref) dx, &nbsp;&nbsp;
share = area / Σ areas</formula>
<p><b>Gap from the coherence peaks</b>: the highest peak each side of 0 V, at <i>V</i><sub>+</sub> and <i>V</i><sub>−</sub>:
Δ = (<i>V</i><sub>+</sub> − <i>V</i><sub>−</sub>)/2, centre (<i>V</i><sub>+</sub> + <i>V</i><sub>−</sub>)/2, height ratio
<i>H</i><sub>+</sub>/<i>H</i><sub>−</sub>, and the curve's value at the centre.</p>
</how>
<example title="A superconducting gap made symmetric">
<p>A sloping background makes the gap look different at +V and −V.  Choose <i>Polynomial (exclude a range)</i>, put the
red band over the gap and its coherence peaks (<i>Symmetric about 0</i>), order 2–3, then <i>Divide</i>: the normal-state
conductance becomes 1 on both sides, and Δ is read from the coherence peaks.</p>
</example>
""",
         where=("Advanced process ▸ Peaks/dips and baseline",),
         code=("yispm/processing/peaks.py", "yispm/gui/peak_analyzer.py")),
    page("advanced.gap", "Superconducting gap fit",
         "Fit the gap of a superconductor: BCS, Dynes, distributions, anisotropic and nodal gaps, two or three gaps, "
         "McMillan, pair breaking — with thermal and lock-in broadening, and a best fit.",
         """
<p><m>Advanced process ▸ Superconducting gap ▸ SC gap fit</m> — on a window of curves, the spectrum cut of a line or gate map
(the fit follows its cursor) or the spectrum of a grid.  The window has the parameters, Fixed, Bounds, Initialize, 1
Iteration, Fit until converged, residuals, Find X/Y, Copy report and Create window of the nonlinear fit.</p>
<h3>Gap Model — the density of states N</h3>
<p><b>BCS</b>; <b>Dynes</b> (Γ: the quasiparticle lifetime broadening); Dynes with a <b>Gaussian distribution of gaps</b>;
gaps averaged over a cylindrical Fermi surface — <b>anisotropic s-wave</b> Δ₀(1 + a·cos 4θ) or Δ₀(1 + a·cos 2θ),
<b>d-wave</b> Δ₀·cos 2θ (line nodes), <b>d + s</b>, <b>d + is</b> (chiral, nodeless); on a spherical one, <b>p-wave polar</b> and
<b>axial / chiral</b>; <b>two gaps</b> (weight w), <b>three gaps</b>, <b>s-wave + d-wave</b>; the <b>McMillan two-band</b> model
(interband scattering Γ₁₂, Γ₂₁; Δ₂ = 0: a gap induced by proximity); pair breaking — <b>Abrikosov–Gor'kov</b> (ζ; gapless for
ζ ≥ 1) and <b>Maki</b> (ζ, Zeeman energy, spin–orbit scattering).  Each with its formula as written and printed, a
reference and its shape.</p>
<fig name="gap">The density of states of BCS, of Dynes (Γ = 0.1 Δ) and of BCS broadened at k·T = 0.15 Δ, computed by the
program's gap models.</fig>
<h3>Temperature &amp; Broadening</h3>
<ul>
<li><b>Thermal broadening</b> −∂f/∂E (FWHM 3.5 k·T) at the temperature typed, <b>fixed or fitted</b> (an effective
temperature, which also absorbs other broadenings).</li>
<li>A <b>superconducting tip</b> (Δ<sub>tip</sub>, Γ<sub>tip</sub>): the current between two superconductors computed and
differentiated — peaks at Δ + Δ<sub>tip</sub>.</li>
<li>The <b>lock-in modulation broadening</b>, only when its box is ticked (off in every new window): the true dI/dV convolved
with the semicircle (2/πa²)·√(a² − V²) of a modulation of peak amplitude a (= √2 × rms), fixed or fitted.</li>
<li>A bias offset V₀; an ungapped fraction p; T<sub>c</sub> (for 2Δ/k·T<sub>c</sub>); a finer energy grid.</li>
</ul>
<h3>Background and range</h3>
<p><i>Background</i> B(V): none (normalised data), constant, linear, quadratic, cubic (fitted with the gap), a smoothing
<b>spline</b> through the points outside the gap, or <b>another curve</b> (the normal state) × a factor.  <i>Data Selection</i>:
the range fitted (<i>Set range</i>: centre ± k·Δ) and a range left out.</p>
<h3>Best fit</h3>
<p><b>Best fit</b> tries ranges of ±k·Δ (2, 3, 4, 6, 8) and the whole curve, each from several starting values; keeps the range
of lowest reduced χ² relative to the noise of the points (the widest within 5 %), then the background (constant, linear,
quadratic) of lowest BIC; every candidate is listed.</p>
<p>Results: the parameters with errors; derived parameters (Δmax, Δmin, Γ/Δ, k·T, the energy resolution, 2Δ/k·T<sub>c</sub>,
the spectral gap of pair breaking, the McMillan gaps…); statistics with the noise σ of the points and χ²/σ².  <i>Create
window</i> also gives the data and fit <b>divided by the background</b>, the <b>density of states without broadening</b>,
and — line and gate maps — <b>every spectrum of the map fitted</b> (each parameter against position or gate).</p>
<how>
<p><b>Data taken</b>: the curve as plotted (<i>V</i><sub>i</sub>, <i>G</i><sub>i</sub>) inside the range, with the weights
chosen; energies <i>E</i> in the unit of the bias (eV for V).</p>
<p><b>Model</b> (normal-metal tip):</p>
<formula>G(V) = B(V) · [ N<sub>p</sub> ⊗ (−∂f/∂E) ⊗ K<sub>lock-in</sub> ](V − V<sub>0</sub>), &nbsp;&nbsp; N<sub>p</sub> = (1 − p) N + p</formula>
<p>with <i>p</i> the ungapped fraction.  The densities of states <i>N</i>(<i>E</i>), built on the Dynes form</p>
<formula>N<sub>Dynes</sub>(E; Δ, Γ) = Re[ (E + iΓ) / √((E + iΓ)² − Δ²) ] &nbsp;&nbsp; (BCS: Γ = 0, Re[|E|/√(E² − Δ²)])</formula>
<table cellspacing="0" cellpadding="3">
<tr><td>Gaussian distribution</td><td>∫ <i>P</i>(Δ′) <i>N</i><sub>Dynes</sub>(<i>E</i>; Δ′, Γ) dΔ′, <i>P</i> ∝ exp(−(Δ′ − Δ)²/2σ<sub>Δ</sub>²)
(Δ′ = Δ ± 4σ<sub>Δ</sub>, negative gaps left out)</td></tr>
<tr><td>Anisotropic s (4-fold, 2-fold)</td><td>⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>0</sub>(1 + <i>a</i> cos 4θ), Γ)⟩<sub>θ</sub>, or cos 2θ</td></tr>
<tr><td>d-wave</td><td>⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>0</sub> cos 2θ, Γ)⟩<sub>θ</sub></td></tr>
<tr><td>d + s / d + is</td><td>Δ(θ) = Δ<sub>d</sub> cos 2θ + Δ<sub>s</sub> / |Δ(θ)|² = Δ<sub>d</sub>² cos² 2θ + Δ<sub>s</sub>²</td></tr>
<tr><td>p-wave polar / axial</td><td>Δ = Δ<sub>0</sub> cos θ / |Δ| = Δ<sub>0</sub> sin θ, averaged over the sphere (uniformly in cos θ)</td></tr>
<tr><td>Two gaps</td><td><i>w N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>1</sub>, Γ<sub>1</sub>) + (1 − <i>w</i>) <i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>2</sub>, Γ<sub>2</sub>)</td></tr>
<tr><td>Three gaps</td><td>(<i>N</i><sub>1</sub> + <i>r</i><sub>2</sub><i>N</i><sub>2</sub> + <i>r</i><sub>3</sub><i>N</i><sub>3</sub>)/(1 + <i>r</i><sub>2</sub> +
<i>r</i><sub>3</sub>)</td></tr>
<tr><td>s + d</td><td><i>w N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>s</sub>, Γ<sub>s</sub>) + (1 − <i>w</i>)⟨<i>N</i><sub>Dynes</sub>(<i>E</i>; Δ<sub>d</sub> cos 2θ,
Γ<sub>d</sub>)⟩<sub>θ</sub></td></tr>
<tr><td>McMillan</td><td>Δ<sub>1</sub>(<i>E</i>) = [Δ<sub>1</sub> + Γ<sub>12</sub>Δ<sub>2</sub>(<i>E</i>)/√(Δ<sub>2</sub>(<i>E</i>)² − <i>E</i>²)] / [1 +
Γ<sub>12</sub>/√(Δ<sub>2</sub>(<i>E</i>)² − <i>E</i>²)] (and 1 ↔ 2), <i>N</i> = <i>w</i> Re[<i>E</i>/√(<i>E</i>² − Δ<sub>1</sub>(<i>E</i>)²)] +
(1 − <i>w</i>) Re[<i>E</i>/√(<i>E</i>² − Δ<sub>2</sub>(<i>E</i>)²)], solved self-consistently at each energy</td></tr>
<tr><td>Abrikosov–Gor'kov</td><td><i>u</i> = (<i>E</i> + iΓ)/Δ + ζ <i>u</i>/√(1 − <i>u</i>²), <i>N</i> = Re[<i>u</i>/√(<i>u</i>² − 1)]</td></tr>
<tr><td>Maki</td><td><i>u</i><sub>±</sub> = (<i>E</i> ∓ <i>h</i> + iΓ)/Δ + ζ <i>u</i><sub>±</sub>/√(1 − <i>u</i><sub>±</sub>²) + <i>b</i>(<i>u</i><sub>∓</sub> −
<i>u</i><sub>±</sub>)/√(1 − <i>u</i><sub>∓</sub>²), <i>N</i> = ½ Σ<sub>±</sub> Re[<i>u</i><sub>±</sub>/√(<i>u</i><sub>±</sub>² − 1)]</td></tr>
</table>
<p>(⟨ ⟩<sub>θ</sub>: the mean over angles at the midpoints of the interval the gap's symmetry repeats).</p>
<p><b>Energy grid</b>: step <i>h</i> = half (<i>Finer energy grid</i>: a quarter) of the median spacing of the points, at most
Δ/25.  Each density is <b>averaged exactly over each cell</b> [<i>E</i> − <i>h</i>/2, <i>E</i> + <i>h</i>/2] from its
antiderivative,</p>
<formula>N̄(E) = [ P(E + h/2) − P(E − h/2) ] / h, &nbsp;&nbsp; P(E) = Re[ √(z − Δ) · √(z + Δ) ], &nbsp; z = E + iΓ</formula>
<p>so the BCS singularities are handled at any temperature, also when a peak is narrower than the grid.</p>
<p><b>Broadenings</b> (discrete convolutions on the grid, the kernels also averaged over each cell and normalised to a sum
of 1): thermal, −∂<i>f</i>/∂<i>E</i> = 1/(4<i>kT</i> cosh²(<i>E</i>/2<i>kT</i>)) (FWHM 3.5255 <i>kT</i>), as differences of
½ tanh(<i>E</i>/2<i>kT</i>) over ±20 <i>kT</i>; lock-in, the semicircle</p>
<formula>K<sub>lock-in</sub>(V) = (2/πa²) √(a² − V²) &nbsp; for |V| ≤ a, &nbsp;&nbsp; a = √2 × V<sub>mod, rms</sub></formula>
<p><b>Superconducting tip</b>: the current between the two densities,</p>
<formula>I(V) ∝ ∫ N<sub>tip</sub>(E − eV) · N<sub>s</sub>(E) · [ f(E − eV) − f(E) ] dE, &nbsp;&nbsp; G = dI/dV</formula>
<p>(computed by FFT correlations of <i>N</i> − 1 and <i>f</i>, differentiated numerically), then the lock-in kernel.  The result
on the grid is interpolated linearly at <i>V</i><sub>i</sub> − <i>V</i><sub>0</sub>.</p>
<p><b>Background</b> <i>B</i>(<i>V</i>): 1 (none); <i>G</i><sub>0</sub> + <i>G</i><sub>1</sub><i>V</i> + <i>G</i><sub>2</sub><i>V</i>² +
<i>G</i><sub>3</sub><i>V</i>³ (up to the order chosen, fitted with the gap); <i>s</i> × a smoothing spline (smoothness by
generalised cross-validation) through the points farther than 2Δ from the gap's centre, divided by the estimated
density of states; or <i>s</i> × another curve.  The parameters are fitted by Levenberg–Marquardt ([[advanced.nonlinear]]).</p>
<p><b>Noise and best fit</b>: the scatter of the points about a smooth curve, from their second differences,
σ = 1.4826 · med |Δ²<i>y</i>| / √6 (for white noise the second difference has variance 6σ²).  The best fit keeps the range
of lowest reduced χ²/σ² (the widest within 5 % of the best), then the polynomial background of lowest BIC.</p>
<p><b>Derived</b>: <i>kT</i> = <i>k</i><sub>B</sub><i>T</i>; 2Δ/<i>k</i><sub>B</sub><i>T</i><sub>c</sub>; Γ/Δ; the energy resolution
(the thermal and lock-in widths combined); for anisotropic gaps Δ<sub>max</sub>, Δ<sub>min</sub> over θ.</p>
</how>
<tip>Fit the temperature only if you must: Δ, Γ and T trade against each other (watch the dependencies).  Type the real
temperature and fix it first; free it to see whether an effective temperature is needed.</tip>
""",
         where=("Advanced process ▸ Superconducting gap ▸ SC gap fit",),
         code=("yispm/processing/gap.py", "yispm/gui/gap_dialog.py", "yispm/gui/spectroscopy_fit.py")),
    page("advanced.gap-batch", "Multiple curve fit (gap and Kondo series)",
         "Many curves — a temperature or field series — fitted one after the other with the settings of a gap fit or "
         "Kondo fit window; the parameters against the curve or the number in the names.",
         """
<p><m>Advanced process ▸ Superconducting gap ▸ Multiple curve fit</m>: several curves fitted by the same sequence as a
Superconducting gap fit window.  <m>Advanced process ▸ Kondo resonance ▸ Multiple curve fit</m>: the same with the
settings of a Kondo fit window (its line shape, temperature, lock-in, background...) — a window of its own, beside the
gap's; its ranges are ±k·HWHM about each curve's resonance.</p>
<ol>
<li><b>Curves of the windows open and of the data browser</b>: every curve of the workspace — curves of windows of
curves, spectrum cuts of line and gate maps, spectra of grids — by window, each to tick (<i>All</i>, <i>None</i>,
<i>Refresh</i>); and, under <i>Files selected in the data browser</i>, the spectra selected in the data browsers that are
not open in a window — one <b>channel</b> of each (chosen below the list; at first the dI/dV signal plotted in the
windows), as read from the file.  The list <b>follows the browser</b>: select more files there (Ctrl / Shift + click) and
they are added, ticked; the curves left out stay left out.  Untick <i>Also the files selected in the data browser</i> to
list the windows' curves only.  A fit window needs a window: with only browser files ticked, <i>Set up a fit window</i>
opens the first of them in one.</li>
<li><b>Fit</b>: the settings of an open gap fit (or Kondo fit) window, chosen in the list and summarised (model,
temperature, tip, lock-in, background, ranges, fixed parameters, bounds, weighting, best-fit settings).  <i>Set up a fit window on the first curve
ticked</i> opens one: set it up and test it there, then come back.</li>
<li><b>For each curve</b>: the starting values (found from each curve, the fit window's, or the <b>previous curve's
result</b> — for a slowly changing series), the range (the fit window's, or ±k·Δ about each curve's gap — ±k·HWHM
about its resonance for a Kondo fit), then <i>Fit until converged</i> or the <b>best fit</b>.</li>
<li><b>Results</b>: a table (each parameter with its error, then the derived ones — FWHM, the Kondo temperatures, Γ/Δ… —
with theirs, range, background, R², χ²/σ², status; <i>Copy table</i>), the fits
drawn dashed on each graph, and <i>Create window</i>: every parameter against the curve number or — the arrow — against the
<b>number in the names</b> (the first number that differs from one name to the next: e.g. Δ against the temperature of
"gap_1.5K_001.dat", "gap_3K_002.dat"…).</li>
</ol>
<how>
<p><b>Data taken</b>: each curve ticked, as plotted in its window (or, for a browser file, the channel chosen as read from
the file).  <b>Computation</b>: for each curve <i>c</i> = 1, 2, … in turn, exactly the fit of the window chosen
([[advanced.gap]] or [[advanced.kondo]]: same model, broadenings, background, fixed parameters, bounds, weights), from the
starting values <b>p</b><sub>c</sub><sup>(0)</sup> = estimated from curve <i>c</i>, or the window's values, or the result
<b>p̂</b><sub>c−1</sub> of the previous curve; on the window's range or on ±<i>k</i>·Δ (±<i>k</i>·HWHM) about the gap (the
resonance) estimated for curve <i>c</i>.  <b>Result</b>: each parameter and derived quantity with its standard error
(as in [[advanced.fit-results]]).  The <b>number in the names</b>: the names are compared, and the first number that differs
between them is read from each (e.g. 1.5 and 3 in "gap_1.5K_001", "gap_3K_002").</p>
</how>
<example title="Δ(T)">
<p>Open the spectra of a temperature series, set up a gap fit on the lowest temperature (temperature fitted or typed per
file), Multiple curve fit with <i>previous curve's result</i>, best fit: Create window ▸ against the number in the names
gives Δ against T, ready for a BCS Δ(T) comparison.</p>
</example>
<example title="The Kondo resonance against temperature or field">
<p>Open the spectra of a temperature (or magnetic field) series of one adatom, set up a Kondo fit on one of them (Fano or
Frota, the temperature typed), Kondo resonance ▸ Multiple curve fit: Create window ▸ against the number in the names
gives the width Γ (and T_K, E_K, q…) against T or B — e.g. the Fermi-liquid broadening of the width, or the Zeeman
splitting ΔZ of the split line shapes against the field.</p>
</example>
""",
         where=("Advanced process ▸ Superconducting gap ▸ Multiple curve fit",
                "Advanced process ▸ Kondo resonance ▸ Multiple curve fit"),
         code=("yispm/gui/gap_batch.py", "yispm/processing/gap.py (fit_curves, FitKind)",
               "yispm/processing/kondo.py (KondoRecipe)")),
    page("advanced.kondo", "Kondo fit",
         "Fit the Kondo resonance of a magnetic impurity: Lorentzian, Fano and Frota line shapes, split by a field, "
         "with broadenings, and the Kondo temperature.",
         """
<p><m>Advanced process ▸ Kondo resonance ▸ Kondo fit</m> — on a window of curves, the spectrum cut of a line or gate map or the
spectrum of a grid — fits the Kondo resonance of a magnetic impurity (adatom, molecule), as the gap fit does (parameters,
Fixed, Bounds, Initialize, Fit until converged, <b>Best fit</b>, residuals, Copy report, Create window).</p>
<h3>Kondo Model — the line shape R, ε = (E − E<sub>K</sub>)/Γ</h3>
<ul>
<li><b>Lorentzian</b> 1/(1 + ε²): a symmetric peak or dip.</li>
<li><b>Fano</b> (q + ε)²/(1 + ε²) − 1: tunnelling into the resonance interfering with tunnelling into the substrate — a peak
for |q| ≫ 1, a dip for q = 0, asymmetric for q ≈ ±1; Γ the half width.</li>
<li><b>Frota</b> Re[e<sup>iφ</sup>·√(iΓ<sub>F</sub>/(E − E<sub>K</sub> + iΓ<sub>F</sub>))]: the shape of the Kondo resonance from the
numerical renormalisation group, with slower tails than a Lorentzian; φ the Fano phase; half width 2.542·Γ<sub>F</sub>.</li>
<li>For a <b>magnetic field</b>: Fano and Frota resonances <b>split</b> in two, Δ<sub>Z</sub> apart (Zeeman energy).</li>
</ul>
<fig name="kondo">Fano line shapes for q = 0, 1, 3 (scaled) and the Frota shape, from the program's Kondo models.</fig>
<p><i>Temperature &amp; Broadening</i>: thermal broadening (fixed or fitted), lock-in broadening (only when ticked), a finer
grid — the width fitted is the <b>intrinsic</b> one.  <i>Background</i>: none, constant, linear, quadratic, cubic, or another
curve × a factor.  <i>Best fit</i>: ranges ±k·HWHM (3, 5, 8, 12, 20) and the whole curve, several starts, then the background
of lowest BIC.</p>
<h3>The Kondo temperature</h3>
<p>Three conventions are given: k<sub>B</sub>T<sub>K</sub> = HWHM (the width at T = 0, for T ≪ T<sub>K</sub>); the
<b>Fermi-liquid</b> width at the temperature T, FWHM = √((2π·k<sub>B</sub>T)² + (2·k<sub>B</sub>T<sub>K</sub>)²) (empty when
the resonance is narrower than π·k<sub>B</sub>T); for Frota, the width of <b>Jacob</b> (Phys. Rev. B 108, L161109 (2023)),
with Wilson's T<sub>K</sub>.  Compare T<sub>K</sub> values of the same convention only.</p>
<how>
<p><b>Data taken</b>: the curve as plotted inside the range, with its weights.</p>
<p><b>Model</b>:</p>
<formula>G(V) = B(V) + A · [ R ⊗ (−∂f/∂E) ⊗ K<sub>lock-in</sub> ](V)</formula>
<p>with the line shapes, ε = (<i>E</i> − <i>E</i><sub>K</sub>)/Γ:</p>
<formula>Lorentzian: R = 1/(1 + ε²) &nbsp;&nbsp; Fano: R = (q + ε)²/(1 + ε²) − 1 &nbsp;&nbsp; Frota: R = Re[ e<sup>iφ</sup> √( iΓ<sub>F</sub> / (E −
E<sub>K</sub> + iΓ<sub>F</sub>) ) ]</formula>
<formula>split by a field: R(E) = ½ [ F(E − Δ<sub>Z</sub>/2) + F(E + Δ<sub>Z</sub>/2) ]</formula>
<p>(<i>F</i> the Fano or Frota shape).  The line shapes are averaged exactly over each cell of the energy grid (step: half —
finer: a quarter — of the points' spacing, at most a tenth of the half width) from their antiderivatives, so a resonance
narrower than the grid step is still right; then convolved with the thermal and lock-in kernels of [[advanced.gap]];
<i>B</i>(<i>V</i>) a polynomial (fitted with it) or <i>s</i> × another curve.  The fit is Levenberg–Marquardt
([[advanced.nonlinear]]); best fit as for the gap, with ranges ±<i>k</i>·HWHM.</p>
<p><b>Widths and Kondo temperatures</b> (HWHM = Γ for Lorentzian and Fano, √(3 + √12) Γ<sub>F</sub> = 2.542 Γ<sub>F</sub> for
Frota):</p>
<formula>k<sub>B</sub>T<sub>K</sub> = HWHM &nbsp;&nbsp;&nbsp; Fermi liquid: T<sub>K</sub> = √( HWHM² − (π k<sub>B</sub>T)² ) / k<sub>B</sub> &nbsp;
(from FWHM = √((2πk<sub>B</sub>T)² + (2k<sub>B</sub>T<sub>K</sub>)²))</formula>
<formula>Jacob (Frota): HWHM(T) = √( a Δ<sub>K</sub>² + b Δ<sub>K</sub> √(Δ<sub>K</sub>² + τ²) + c τ² ), &nbsp; τ = π k<sub>B</sub>T, &nbsp;
T<sub>K</sub> = Δ<sub>K</sub> / (1.542 k<sub>B</sub>)</formula>
<p>with <i>a</i> = 1 + √3, <i>b</i> = 2 + √3, <i>c</i> = √3/2; Δ<sub>K</sub> is found by solving this equation for the HWHM
measured at <i>T</i> (no value when the resonance is narrower than its thermal width).  <i>Create window</i> gives the data
and the fit <b>minus the background</b> (the resonance alone) and the line shape without broadening beside the broadened
one.</p>
</how>
""",
         where=("Advanced process ▸ Kondo resonance ▸ Kondo fit",),
         code=("yispm/processing/kondo.py", "yispm/gui/kondo_dialog.py", "yispm/gui/spectroscopy_fit.py")),
]
