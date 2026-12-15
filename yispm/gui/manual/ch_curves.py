# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Curves and spectroscopy — curve processing, measuring, the 1D Fourier transform, zoom and
recalibration, combining curves, normalisation, sweeps, the bias offset, the tunnelling resistance, the lock-in
calibration and Localize acquisition."""

from .markup import page

CHAPTER = page(
    "curves", "Curves and spectroscopy",
    "Processing and measuring spectra and profiles: derivatives, smoothing, normalisations, bias offset, lock-in "
    "calibration, averages, and where the spectra were measured.",
    """
<p>The tools of the Curve tool bar and <m>Process ▸ Curves</m>, and the options of windows of curves, grids and line
spectroscopies.  In grid and line windows every spectrum is processed alike.  The steps are listed in the processing bar,
come <b>before</b> the normalisation, and are removed by <m>Process ▸ Undo Last Process</m> (<k>Ctrl+Z</k>) / <m>Restore
Original Data</m>.</p>
""",
    children=[
        page("curves.processing", "Curve processing: derivative, smooth, invert, redimension",
             "Numerical derivatives (also over an interval), smoothing (3 points, or a moving average, a Gaussian or "
             "Savitzky–Golay), inverting X or Y, and a new number of points.",
             """
<ul>
<li><m>Process ▸ Curves ▸ Derivative</m>: the numerical derivative from the neighbouring points; again for the second
derivative.  Unit and name follow: A/V → S, "d(Current)/d(Bias)".</li>
<li><m>Process ▸ Curves ▸ Curve derivative settings</m>: <b>Interval Width</b> — <i>Auto</i> (neighbouring points), <i>%</i>
of the curve's points or a number of <i>Points</i>: at each point, the slope of the straight line fitted to the points of
that interval centred on it (fewer at the ends).  A wider interval smooths the noise.</li>
<li><m>Process ▸ Curves ▸ Invert the curve (Y-axis)</m>: y → −y.  <m>Invert the curve (X-axis)</m>: x → −x (mirrored
about x = 0, e.g. the other bias sign convention; windows of curves only).</li>
<li><m>Process ▸ Curves ▸ Smooth</m>: each point replaced by the average of itself and its two neighbours (3 points of
equal weight; at the ends the 2 points there); again to smooth more.</li>
<li><m>Process ▸ Curves ▸ Curve smooth settings</m> (the list of the Smooth button): smooth the way you choose, with a
preview on a curve of the window (grey as it is, blue smoothed) — a <b>Moving average</b> of a number of points, a
<b>Gaussian</b> of width σ (in points), or <b>Savitzky–Golay</b>: at each point the polynomial of the <i>Order</i> chosen
fitted to a <i>Window</i> of points — the noise smoothed while the <b>heights and widths of peaks are kept</b> much better
than by an average (coherence peaks, Kondo resonances).  The choice is kept for next time.</li>
<li><m>Process ▸ Curves ▸ Redimension</m>: the curves on a new number of evenly spaced points over the same range, values
interpolated linearly (windows of curves).</li>
<li>Graph level — each curve minus its straight line — is a processing step too: [[curves.graph-tools]].</li>
</ul>
<how>
<p><b>Data taken</b>: each curve as displayed, its points (<i>x</i><sub>k</sub>, <i>y</i><sub>k</sub>), <i>k</i> = 0 …
<i>n</i> − 1, in the order measured; in grid and line windows every spectrum alike.  The steps come before the
normalisation ([[curves.normalise]]).</p>
<p><b>Derivative</b> (Auto interval): central differences, with <i>h</i><sub>k</sub> = <i>x</i><sub>k+1</sub> −
<i>x</i><sub>k</sub>,</p>
<formula>y′<sub>k</sub> = [ h<sub>k−1</sub>² y<sub>k+1</sub> − h<sub>k</sub>² y<sub>k−1</sub> + (h<sub>k</sub>² −
h<sub>k−1</sub>²) y<sub>k</sub> ] / [ h<sub>k</sub> h<sub>k−1</sub> (h<sub>k</sub> + h<sub>k−1</sub>) ]</formula>
<p>— (<i>y</i><sub>k+1</sub> − <i>y</i><sub>k−1</sub>) / 2Δ<i>x</i> for evenly spaced points, second-order accurate for
uneven ones —, and one-sided at the ends: <i>y</i>′<sub>0</sub> = (<i>y</i><sub>1</sub> − <i>y</i><sub>0</sub>) /
(<i>x</i><sub>1</sub> − <i>x</i><sub>0</sub>), alike at the last point.</p>
<p><b>Interval derivative</b>: an interval of <i>w</i> points (odd, ≥ 3: Auto 3; % → round(<i>n</i> × % / 100); Points as
typed; an even number + 1), <i>h</i> = (<i>w</i> − 1)/2.  At each point, the slope of the straight line fitted by least
squares to the <i>m</i> points with data among <i>k</i> − <i>h</i> … <i>k</i> + <i>h</i> (fewer at the ends):</p>
<formula>y′<sub>k</sub> = ( m Σ x y − Σ x Σ y ) / ( m Σ x² − (Σ x)² ) = Σ (x − x̄)(y − ȳ) / Σ (x − x̄)²</formula>
<p><b>Smooth</b>: the mean of each point and its two neighbours, <i>y</i>′<sub>k</sub> = (<i>y</i><sub>k−1</sub> +
<i>y</i><sub>k</sub> + <i>y</i><sub>k+1</sub>) / 3; at the ends (<i>y</i><sub>0</sub> + <i>y</i><sub>1</sub>) / 2; points
without data left out.  <b>Moving average</b> of <i>w</i> points: the same over <i>w</i> points.  <b>Gaussian</b>: the
points weighted by exp(−(<i>j</i>/σ)²/2) out to 3σ, <i>y</i>′<sub>k</sub> = Σ<sub>j</sub> <i>g</i><sub>j</sub>
<i>y</i><sub>k+j</sub> / Σ<sub>j</sub> <i>g</i><sub>j</sub> (the points with data).  <b>Savitzky–Golay</b> over <i>w</i> =
2<i>h</i> + 1 points of order <i>p</i>: the polynomial of degree <i>p</i> fitted by least squares to
<i>y</i><sub>k−h</sub> … <i>y</i><sub>k+h</sub>, evaluated at <i>k</i> — a fixed weighted sum
<i>y</i>′<sub>k</sub> = Σ<sub>j</sub> <i>c</i><sub>j</sub> <i>y</i><sub>k+j</sub> (for 5 points and order 2:
(−3, 12, 17, 12, −3)/35); the first and last <i>h</i> points take the polynomial of the first (last) window; a window
holding a point without data gives no data.  <b>Invert</b>: <i>y</i>′ = −<i>y</i>, or <i>x</i>′ = −<i>x</i>.  <b>Redimension</b> to
<i>M</i> points: <i>x</i>′<sub>m</sub> = <i>x</i><sub>0</sub> + <i>m</i> (<i>x</i><sub>n−1</sub> − <i>x</i><sub>0</sub>) /
(<i>M</i> − 1), and <i>y</i>′<sub>m</sub> interpolated linearly between the two measured points around
<i>x</i>′<sub>m</sub>.</p>
<p><b>Result</b>: the unit of a derivative is (unit of <i>y</i>)/(unit of <i>x</i>), A/V → S.  Differentiation amplifies
noise (the higher the frequency, the more: a component of wavenumber <i>q</i> is multiplied by <i>q</i>): smooth first, or
widen the interval, rather than smoothing the derivative many times.</p>
</how>
<example title="dI/dV from an I(V) curve">
<p>Without a lock-in channel, tick the current, Curve derivative settings ▸ <i>Points</i> 7: a smooth numerical dI/dV in
siemens.  In line spectroscopy windows, the channel <i>numerical dI/dV</i> does this for every spectrum.</p>
</example>
""",
             where=("Process ▸ Curves ▸ Derivative", "Process ▸ Curves ▸ Curve derivative settings",
                    "Process ▸ Curves ▸ Invert the curve (Y-axis)", "Process ▸ Curves ▸ Invert the curve (X-axis)",
                    "Process ▸ Curves ▸ Smooth", "Process ▸ Curves ▸ Curve smooth settings",
                    "Process ▸ Curves ▸ Redimension"),
             code=("yispm/processing/spectra.py (derivative, interval_derivative, smooth_average, smooth_savgol, "
                   "smooth_gaussian_sigma, redimension)",
                   "yispm/gui/curve_tools.py")),
        page("curves.measure", "Measure and Measure two points",
             "Read the values of a point of a curve; distances and the area between two points.",
             """
<ul>
<li><m>Process ▸ Curves ▸ Measure</m>: move the mouse over any graph of the window — the data point nearest to it (on the
screen, of any curve shown) is marked with a blue cross, its X and Y beside it and dashed lines to the axes; the
window's bottom line gives them (with the point's number, e.g. <i>point 37 of 201</i>).  A click fixes the point (it
stays on it when the curves are drawn again, e.g. when a cursor of a line spectroscopy moves); another click follows the
mouse again.</li>
<li><m>Process ▸ Curves ▸ Measure two points</m>: two numbered lines to drag along the graph; the points where they cut the
(first) curve are marked, and the bottom line gives ΔX and ΔY (from point 1 to point 2) and the <i>Area</i>
under the curve between them (∫ y dx).  In a profile's window, the profile's line on its image shows where the two lines
are.</li>
</ul>
<p>Click the button again to stop (the two tools replace each other).</p>
<how>
<p><b>Data taken</b>: the curves as displayed (processing and normalisation included).  <b>Measure</b> reads the stored
values of the data point nearest to the mouse on the screen — no interpolation.</p>
<p><b>Measure two points</b>: at the X positions <i>a</i> (line 1) and <i>b</i> (line 2), the values of the (first) curve
interpolated linearly between its two points around them, <i>y</i>(<i>a</i>), <i>y</i>(<i>b</i>); then</p>
<formula>ΔX = b − a, &nbsp;&nbsp; ΔY = y(b) − y(a), &nbsp;&nbsp; Area = ∫<sub>a</sub><sup>b</sup> y dx ≈ Σ ½ (y<sub>k</sub> +
y<sub>k+1</sub>)(x<sub>k+1</sub> − x<sub>k</sub>)</formula>
<p>the trapezoid sum running over <i>a</i>, the measured points between <i>a</i> and <i>b</i>, and <i>b</i> (negative
when <i>b</i> &lt; <i>a</i>).  The area is in (unit of <i>y</i>) × (unit of <i>x</i>), e.g. A·V for an I(V) curve.</p>
</how>
""",
             where=("Process ▸ Curves ▸ Measure", "Process ▸ Curves ▸ Measure two points"),
             code=("yispm/gui/curve_tools.py (CurvePointer, CurveMeasurement)", "yispm/processing/spectra.py")),
        page("curves.fourier", "1D Fourier transform",
             "The amplitude spectrum of a curve (e.g. a profile), its highest peak and period, and profile statistics.",
             """
<p><m>Process ▸ Curves ▸ 1D Fourier transform</m> opens a window with the curve's <i>Profile info</i> — average, max height
(highest − lowest value), roughness (RMS about the average), average slope (of the fitted straight line) — and the
<b>amplitude of its Fourier transform</b> against k.  <i>Transform</i>: the <b>window</b> weighting the curve first
(None, Hann, Hamming, Tukey with its tapered fraction α, Blackman, Blackman–Harris, Flat top — less leakage of a peak into
its neighbours, or exact amplitudes; the amplitudes corrected for it), the <b>trend removed</b> (the mean, or the straight
line fitted), <b>zero padding</b> (× 2 … × 16: a finer k grid between the same peaks), what is <b>shown</b> — amplitude,
phase (at the first point), real or imaginary part, power, power spectral density — on a linear or <b>logarithmic</b>
scale.  <i>Find maximum</i>: the highest peak with its k, period, amplitude and phase.  <i>Create Window</i>: the
components ticked, of the curve or of <b>every curve of the graph</b>, as a new window of curves.  The settings are
kept.</p>
<how>
<p><b>Data taken</b>: the curve as displayed, its <i>n</i> points with data sorted by <i>x</i>.  Unevenly spaced points
(or gaps) are first resampled linearly on <i>n</i> evenly spaced points from <i>x</i><sub>0</sub> to
<i>x</i><sub>n−1</sub>, spacing Δ<i>x</i> = (<i>x</i><sub>n−1</sub> − <i>x</i><sub>0</sub>) / (<i>n</i> − 1).</p>
<p><b>Transform</b> (fast Fourier transform of the values less the trend, weighted by the window w<sub>k</sub> — 1 for
None —, padded with zeros to N = p·n points):</p>
<formula>Y<sub>m</sub> = Σ<sub>k=0…n−1</sub> w<sub>k</sub> y<sub>k</sub> e<sup>−2πi mk/N</sup>, &nbsp;&nbsp; k<sub>m</sub> = 2π m / (N Δx),
&nbsp;&nbsp; m = 0 … ⌊N/2⌋</formula>
<formula>A<sub>0</sub> = |Y<sub>0</sub>| / Σw (the average), &nbsp;&nbsp; A<sub>m</sub> = 2 |Y<sub>m</sub>| / Σw (m ≥ 1; the last
term ÷ 2 for even N), &nbsp;&nbsp; φ<sub>m</sub> = arg Y<sub>m</sub></formula>
<formula>PSD<sub>m</sub> = 2 Δx |Y<sub>m</sub>|² / (2π Σw²) &nbsp;(per unit of k; Σ PSD<sub>m</sub> Δk = the mean square of the
weighted curve)</formula>
<p>Hann: w = ½(1 − cos 2πk/(n−1)); Hamming 0.54 − 0.46 cos; Blackman and Blackman–Harris: 3 and 4 cosine terms; Flat top:
5 terms (its peak flat over a k step: exact amplitudes between two steps); Tukey: cosine tapers over the fraction α
(half at each end), 1 between.  Power = A<sub>m</sub>².</p>
<p><i>k</i> is in radians per unit of <i>x</i>, from 0 up to π/Δ<i>x</i> (the Nyquist limit).  The amplitude is
single-sided: a sine of amplitude <i>a</i> gives a peak of height <i>a</i>.  <b>Find maximum</b>: the largest
<i>A</i><sub>m</sub> with <i>m</i> ≥ 1, its <i>k</i><sub>m</sub> and period 2π/<i>k</i><sub>m</sub> (the resolution in
<i>k</i> is one step 2π/(<i>n</i>Δ<i>x</i>)).</p>
<p><b>Profile info</b>: average ȳ = ⟨<i>y</i>⟩; max height = max <i>y</i> − min <i>y</i>; roughness =
√⟨(<i>y</i> − ȳ)²⟩; average slope = the slope of the straight line fitted to (<i>x</i>, <i>y</i>) by least squares.</p>
</how>
<example title="The period along a profile">
<p>A profile across a stripe pattern: Find maximum gives the period of the stripes directly, more precisely than counting
maxima by hand.</p>
</example>
""",
             where=("Process ▸ Curves ▸ 1D Fourier transform",),
             code=("yispm/processing/spectra.py (fourier_amplitude, fourier_peak, profile_info)",
                   "yispm/gui/curve_tools.py (FourierDialog)")),
        page("curves.graph-tools", "Graph level, graph align and find peaks",
             "Take each curve's straight line away, shift the curves of a graph along X onto one another, and find "
             "and measure the peaks or dips of a curve.",
             """
<ul>
<li><m>Process ▸ Curves ▸ Graph level</m> (a tilted dashed curve made level): each curve minus its own least-squares
<b>straight line</b> — a tilt or a linear background taken away.  A processing step like Smooth: in the processing bar,
undone by <k>Ctrl+Z</k>; in grid and line windows every spectrum is levelled alike.</li>
<li><m>Process ▸ Curves ▸ Graph align</m> (two curves of one shape and an arrow): the curves of the graph <b>shifted along
X</b> onto a <i>Reference</i> curve (the one with the widest X range is proposed), each by the shift that matches it best.
<i>Minimum overlap</i>: the part of the shorter curve that must overlap the reference at every shift tried; <i>Ignore
offsets in Y</i>: only the shapes are matched.  The preview shows the curves aligned, the table their shifts; <i>Create
window</i> opens them in a new window (each curve with its own X), <i>Copy shifts</i> copies the table.  The graph itself
is not changed.</li>
<li><m>Process ▸ Curves ▸ Find peaks</m> (a curve with two red marks): the <i>Number of peaks</i> most prominent
<b>peaks</b> — or <b>dips</b> — of a curve of the graph, marked and numbered on the preview, with a table of their
<b>position, height</b> (depth for dips)<b>, area, width</b> (FWHM) and <b>prominence</b>.  <i>Background</i>: zero, or the
straight line between the feet of each peak (drawn dashed); <i>Order</i>: by prominence or along X.  <i>Look for</i>
also offers <b>Level crossings</b> (the iso-points of the curve): where it crosses the <i>Level</i> typed (empty: the
middle of its range), each rising or falling with the slope there, linear between the points — marked on the preview,
the level dashed.  <i>Copy table</i> copies it; the settings are remembered.</li>
</ul>
<how>
<p><b>Data taken</b>: the curves as displayed (processing and normalisation included), their points with a value sorted
by <i>x</i>; a window of curves without its average.</p>
<p><b>Graph level</b>: for each curve, the straight line fitted by least squares to its <i>m</i> points with a value,</p>
<formula>b = Σ (x − x̄)(y − ȳ) / Σ (x − x̄)², &nbsp;&nbsp; y′<sub>k</sub> = y<sub>k</sub> − ȳ − b (x<sub>k</sub> − x̄)</formula>
<p>(x̄, ȳ the means of those points; a single point: <i>b</i> = 0, so the curve becomes 0).  The levelled curve has mean 0
and no linear trend.</p>
<p><b>Graph align</b>: the reference <i>r</i>(<i>x</i>) and each other curve <i>c</i>(<i>x</i>) are interpolated linearly on
points one common step <i>h</i> apart — the finer of their median steps, coarser if the two would need more than 8192
points together: <i>r</i><sub>k</sub> = <i>r</i>(<i>r</i><sub>0</sub> + <i>kh</i>), <i>c</i><sub>j</sub> =
<i>c</i>(<i>c</i><sub>0</sub> + <i>jh</i>).  A shift by <i>m</i> whole steps pairs <i>r</i><sub>k</sub> with
<i>c</i><sub>k−m</sub>; over the <i>N</i>(<i>m</i>) pairs of their overlap</p>
<formula>D(m) = (1/N) Σ (r<sub>k</sub> − c<sub>k−m</sub>)² &nbsp;&nbsp; (Ignore offsets in Y: D(m) − [ (1/N) Σ (r<sub>k</sub> −
c<sub>k−m</sub>) ]², the variance of the difference)</formula>
<p>computed for every <i>m</i> at once from sums of products (Σ<i>r</i>², Σ<i>c</i>², Σ<i>rc</i>, Σ<i>r</i>, Σ<i>c</i>,
<i>N</i> over each overlap, by FFT convolution).  Only shifts with <i>N</i>(<i>m</i>) ≥ <i>Minimum overlap</i> × the
shorter curve's points (and ≥ 3) count.  The best <i>m</i>* is refined between steps by the parabola through
<i>D</i>(<i>m</i>* − 1), <i>D</i>(<i>m</i>*), <i>D</i>(<i>m</i>* + 1):</p>
<formula>δ = ½ (D<sub>−</sub> − D<sub>+</sub>) / (D<sub>−</sub> − 2D<sub>0</sub> + D<sub>+</sub>) &nbsp;(|δ| ≤ ½), &nbsp;&nbsp;
shift s = r<sub>0</sub> − c<sub>0</sub> + (m* + δ) h</formula>
<p>and the aligned curve is <i>c</i>(<i>x</i> − <i>s</i>): its X values plus <i>s</i>.  Overlap (in the table) =
<i>N</i>(<i>m</i>*) / the shorter curve's points.</p>
<p><b>Find peaks</b> (dips: the same on −<i>y</i>, depths and areas then positive):</p>
<ol>
<li><b>Candidates</b>: the local maxima, points higher than both neighbours (a flat top: its middle point).</li>
<li><b>Prominence</b> of a maximum at <i>p</i>: on each side, go out to the first point higher than <i>y</i><sub>p</sub>
(or the end) and take the lowest value on the way, <i>L</i> (left) and <i>R</i> (right); prominence = <i>y</i><sub>p</sub>
− max(<i>L</i>, <i>R</i>).  The <i>Number of peaks</i> with the largest prominences are kept.</li>
<li><b>Feet</b>: on each side, the lowest point between the peak and the next peak kept (but not beyond that lowest
point <i>L</i> or <i>R</i>), at <i>x</i><sub>a</sub> and <i>x</i><sub>b</sub>.</li>
<li><b>Top</b>: the vertex of the parabola through the maximum and its two neighbours (if it lies between them):
(<i>x</i><sub>0</sub>, <i>y</i><sub>0</sub>) = the <b>position</b> and the curve's value there.</li>
<li><b>Background</b> <i>B</i>(<i>x</i>): 0, or the straight line through (<i>x</i><sub>a</sub>, <i>y</i><sub>a</sub>) and
(<i>x</i><sub>b</sub>, <i>y</i><sub>b</sub>).</li>
</ol>
<formula>height H = y<sub>0</sub> − B(x<sub>0</sub>), &nbsp;&nbsp; area = ∫ (y − B) dx from x<sub>a</sub> to x<sub>b</sub> ≈ Σ ½ (d<sub>k</sub> + d<sub>k+1</sub>)(x<sub>k+1</sub> − x<sub>k</sub>), &nbsp; d = y − B</formula>
<p><b>Width</b> (FWHM): from the peak outwards, where <i>d</i> first falls below <i>H</i>/2 on each side (linear between the
two points around it), <i>x</i><sub>+</sub> − <i>x</i><sub>−</sub>; if one side does not fall below <i>H</i>/2 before its
foot, twice the other side's half width; neither: none (—).  A Gaussian peak gives FWHM = 2√(2 ln 2) σ ≈ 2.355 σ.
Units: position and width in the unit of <i>x</i>, height and prominence in that of <i>y</i>, area in their
product.</p>
</how>
<tip>Graph align before averaging repeated sweeps or profiles that slipped along X (drift, a moved Z origin, a changed bias
offset); Find peaks for quick positions — for fitted peak shapes, baselines and integrals use [[advanced.peaks]].</tip>
""",
             where=("Process ▸ Curves ▸ Graph level", "Process ▸ Curves ▸ Graph align", "Process ▸ Curves ▸ Find peaks"),
             code=("yispm/processing/graphs.py (level_curves, align_shift, graph_peaks)",
                   "yispm/gui/curve_tools.py (GraphAlignDialog, FindPeaksDialog)"),
             see=("curves.processing", "curves.combine")),
        page("curves.statistics", "Statistics of a curve",
             "The statistical quantities of a curve over a range of X — values and integrals — and its statistical "
             "functions: distributions, ACF, HHCF, PSDF.",
             """
<p><m>Process ▸ Curves ▸ Statistics</m> (bars under a bell curve) opens a window with two tabs, for a curve of the graph
(<i>Curve</i>):</p>
<ul>
<li><b>Quantities</b>: drag the shaded band on the graph (or type <i>From</i> / <i>To</i>; <i>Whole curve</i>) to take a
range of X.  <i>Values</i>: number of points, minimum, maximum, mean, median, Ra, Rq, skewness, excess kurtosis.
<i>Integrals</i>: projected and developed length, variation, area under the curve, positive and negative areas, mean and
RMS value of the curve as a function.  <i>Copy</i> copies them (SI units).</li>
<li><b>Functions</b>: the height distribution, the slope distribution (each also cumulative), the autocorrelation (ACF),
the height–height correlation (HHCF) and the power spectral density (PSDF) of the curve; <i>Oversampling</i>,
<i>Intervals</i> (distributions), <i>Window</i> (PSDF); <i>Create window</i> opens the function as a curve.</li>
</ul>
<how>
<p><b>Data taken</b>: the points (<i>x</i><sub>k</sub>, <i>y</i><sub>k</sub>) of the curve as displayed, with a value, sorted
by <i>x</i>; for the quantities, those within the range (<i>n</i> points), ȳ their mean.</p>
<p><b>Values</b> (each point counts once):</p>
<formula>Ra = (1/n) Σ |y<sub>k</sub> − ȳ|, &nbsp; Rq = √[(1/n) Σ (y<sub>k</sub> − ȳ)²], &nbsp; skewness = (1/n) Σ (y<sub>k</sub> −
ȳ)³ / Rq³, &nbsp; kurtosis = (1/n) Σ (y<sub>k</sub> − ȳ)⁴ / Rq⁴ − 3</formula>
<p><b>Integrals</b> — the curve as straight segments between its points (unevenly spaced points weigh by their spacing),
Δx<sub>k</sub> = x<sub>k+1</sub> − x<sub>k</sub>:</p>
<formula>projected = x<sub>n−1</sub> − x<sub>0</sub>, &nbsp; developed = Σ √(Δx<sub>k</sub>² + Δy<sub>k</sub>²) (X and Y in one
unit), &nbsp; variation = Σ |Δy<sub>k</sub>|</formula>
<formula>area = Σ ½ (y<sub>k</sub> + y<sub>k+1</sub>) Δx<sub>k</sub>; &nbsp; mean = area / projected; &nbsp; RMS = √[Σ (y<sub>k</sub>²
+ y<sub>k</sub>y<sub>k+1</sub> + y<sub>k+1</sub>²) Δx<sub>k</sub>/3 / projected]</formula>
<p>(the RMS integrates the square of each straight segment exactly).  The positive and negative areas cut a segment that
crosses 0 at <i>t</i> = y<sub>k</sub>/(y<sub>k</sub> − y<sub>k+1</sub>) of its length: ½ y<sub>k</sub> t Δx<sub>k</sub> on one
side, ½ y<sub>k+1</sub> (1 − t) Δx<sub>k</sub> on the other.</p>
<p><b>Functions</b>: the curve first resampled on <i>N</i> = round(<i>n</i> × <i>Oversampling</i>) evenly spaced points over
its range (linear interpolation), step Δx, mean ȳ:</p>
<formula>ρ(z): histogram of the values in M intervals (M = √N + 1, at least 10, or as given), ∫ρ dz = 1; &nbsp; D(z) = the
share of values ≤ z</formula>
<formula>slopes: the same of (y<sub>k+1</sub> − y<sub>k</sub>)/Δx</formula>
<formula>G(τ<sub>m</sub>) = 1/(N − m) Σ (y<sub>k</sub> − ȳ)(y<sub>k+m</sub> − ȳ), &nbsp; H(τ<sub>m</sub>) = 1/(N − m) Σ
(y<sub>k+m</sub> − y<sub>k</sub>)², &nbsp; τ<sub>m</sub> = mΔx, m &lt; N/2</formula>
<formula>W(k<sub>j</sub>) = Δx / (π N ⟨w²⟩) · |Σ w<sub>k</sub> (y<sub>k</sub> − ȳ) e<sup>−i k<sub>j</sub> x<sub>k</sub></sup>|², &nbsp;
k<sub>j</sub> = 2πj/(NΔx) ≥ 0</formula>
<p>(one-sided, the window <i>w</i> — none, Hann or Blackman —, so that Σ W Δk = ⟨(y − ȳ)²⟩: its integral over k ≥ 0 is the
variance; the k = 0 and last terms counted half).  G and H are computed from FFT products of the zero-padded curve.</p>
</how>
""",
             where=("Process ▸ Curves ▸ Statistics",),
             code=("yispm/processing/graphs.py (curve_statistics, statistical_function)",
                   "yispm/gui/curve_tools.py (StatisticsDialog)"),
             see=("curves.graph-tools", "analysis.roughness")),
        page("curves.zoom-recal", "Zoom and recalibrate curves",
             "A part of the graph in a new window; new X and Y values (× factor + offset, another unit), for one "
             "window or several.",
             """
<ul>
<li><m>Process ▸ Curves ▸ Zoom</m>: drag a rectangle over the graph — the curves between its left and right sides open in a
new window "… (zoom)" framed like the rectangle (click Zoom again to cancel).</li>
<li><m>Process ▸ Curves ▸ Multiple zoom</m> (in the list of the Zoom button, as for images): choose windows of curves
against the same X unit (the active one is chosen), then drag the rectangle over the active graph — the <b>same area</b>
of every chosen window opens in a new window, each "… (zoom)": the same X range, and the same Y range for the windows
whose values are in the same unit (the others fitted to their curves).  Click it again to cancel; a window without a
point in the area is left out.</li>
<li><m>Process ▸ Curves ▸ Recalibrate a curve</m>: new values = value × <i>Factor</i> + <i>Offset</i>, in an <i>X Axis</i> and
a <i>Y Axis</i> tab, each showing the <i>Source</i> (amplitude and ends of the curves shown) and the <i>Destination</i>; type
the factor and offset, or the new amplitude or ends.  The destination unit can be another prefix of the same unit (the
values stay the same, written in that unit, e.g. 342 pS as 0.342 nS) or any unit typed (e.g. "a.u.").  OK opens a new
window "… (recalibrated)".  The curves must have one unit (tick only those channels).</li>
<li><m>Process ▸ Curves ▸ Multiple recalibrate</m>: choose windows of curves (sharing their X unit), then one Recalibrate
window applies to each — one new window per window chosen.</li>
</ul>
<example title="Bias in meV">
<p>X Axis: factor 1000, destination unit <i>meV</i> — energies for a figure.  (For an offset of the bias, prefer
[[curves.offset]], found from the current itself.)</p>
</example>
<how>
<p><b>Data taken</b>: the curves as displayed.  <b>Zoom</b>: the points with <i>x</i><sub>left</sub> ≤ <i>x</i><sub>k</sub> ≤
<i>x</i><sub>right</sub> are copied as they are (no interpolation); the rectangle's bottom and top only frame the new
graph.  <b>Multiple zoom</b>: the same for the curves of each chosen window, with the rectangle's <i>x</i><sub>left</sub>,
<i>x</i><sub>right</sub> (and its bottom and top as the frame when the window's values have the unit of the active
graph's).  <b>Recalibrate</b>: each axis mapped linearly,</p>
<formula>x′ = f<sub>x</sub> x + o<sub>x</sub>, &nbsp;&nbsp; y′ = f<sub>y</sub> y + o<sub>y</sub></formula>
<p>with the new amplitude <i>A</i>′ typed: <i>f</i> = <i>A</i>′/<i>A</i>; with the new ends <i>a</i>′, <i>b</i>′ for the old
<i>a</i>, <i>b</i>: <i>f</i> = (<i>b</i>′ − <i>a</i>′)/(<i>b</i> − <i>a</i>), <i>o</i> = <i>a</i>′ − <i>f a</i>.  A destination in
another prefix of the same unit keeps the values (written in that unit).</p>
</how>
""",
             where=("Process ▸ Curves ▸ Zoom", "Process ▸ Curves ▸ Multiple zoom",
                    "Process ▸ Curves ▸ Recalibrate a curve", "Process ▸ Curves ▸ Multiple recalibrate"),
             code=("yispm/gui/curve_tools.py (zoomed_curves, RecalibrateDialog, recalibrated_curves)",)),
        page("curves.combine", "Merge, average, extract and curves to image",
             "Curves of several windows in one graph, their average, one line alone, all spectra of a grid averaged, "
             "and curves made into an image.",
             """
<ul>
<li><m>Process ▸ Curves ▸ Merge curves</m> (two windows of curves at least): choose the windows in a selection window
(thumbnails; <i>Select all</i>); they are taken <b>in the order clicked</b>.  A new window "Merged Curves" plots their
curves as displayed (with their processing), each with its own x values.</li>
<li><m>Process ▸ Curves ▸ Subtract curve</m> (also on the Curve tool bar): a curve of the active window minus a
<b>reference curve</b> — another curve of the window, or a curve of another window of curves against the same X —, the
reference interpolated at the curve's X: on-site − off-site Δf(Z) (the short-range part), forward − backward (the
hysteresis: proposed by itself when the curve has its other sweep), a spectrum − the substrate's.  The reference is
chosen <b>on the graphs</b>: the windows of curves against the same X are tiles with a picture of each graph, as in
Merge curves — this window first —; click the reference's graph, then its curve below the tiles when it has several.
A <b>preview</b> beside them shows the curve (blue), the reference (grey, dashed) and their difference (red) as they are
chosen (or why they cannot be subtracted).  The difference opens in a new window, with the curve and the reference (not
shown).</li>
<li><m>Process ▸ Curves ▸ Show average</m> (two curves of one unit at least): adds the <b>mean</b> of the plotted curves
(thick black curve); copied and saved with the curves.</li>
<li><m>Process ▸ Curves ▸ Average line</m>: that mean alone in a new window "… (average line)" — with its
<b>spread</b>: error bars of ± the standard deviation of the curves at each point, and the standard deviation and the
standard error s/√n as (hidden) curves of the window (a click on their name in the legend shows them; Curve drawn
settings ▸ error bars from the standard error instead).</li>
<li><m>Process ▸ Curves ▸ Average spectrum</m> (grid and line windows; in both tool bars): the average of <b>every
spectrum</b> of the grid or line — e.g. the total average dI/dV — as displayed (channel, sweep direction, processing,
normalisation), in a new window "… (average spectrum)", with its spread as Average line's.  Points without data (a grid
stopped early) are left out; the Info tab says how many spectra were averaged.</li>
<li><m>Process ▸ Curves ▸ Extract line</m>: a preview of the graph; <i>One Line</i> (Line 0, Line 1… in drawing order, the
average last) or <i>All Lines</i>; <i>Extract</i> opens each alone in a new window "… (line k)"; the window stays open.</li>
<li><m>Process ▸ Curves ▸ Curve to image</m>: the curves plotted become the <b>rows of one image</b>, in the order plotted
(the first at the bottom), X the curves' x values; curves on other x values are interpolated, blank where not measured.
The image takes every image tool.</li>
</ul>
<how>
<p><b>Data taken</b>: the curves as displayed (processing and normalisation included).</p>
<p><b>Show average / Average line</b>: the curves <i>c</i> = 1 … <i>C</i> are put on the points <i>x</i><sub>k</sub> of the
first one — a curve measured on other points is interpolated linearly, <i>y</i><sub>c</sub>(<i>x</i>) =
<i>y</i><sub>c,l</sub> + (<i>x</i> − <i>x</i><sub>l</sub>)(<i>y</i><sub>c,l+1</sub> − <i>y</i><sub>c,l</sub>)/(<i>x</i><sub>l+1</sub> −
<i>x</i><sub>l</sub>) between its points around <i>x</i>, and has no value outside its range — and</p>
<formula>ȳ(x<sub>k</sub>) = (1/C<sub>k</sub>) Σ<sub>c</sub> y<sub>c</sub>(x<sub>k</sub>)</formula>
<p>with <i>C</i><sub>k</sub> the number of curves with a value at <i>x</i><sub>k</sub>.  <b>Average spectrum</b>: the same over
every spectrum <i>s</i> of the grid or line, on their common sweep: ȳ(<i>x</i><sub>k</sub>) = (1/<i>S</i><sub>k</sub>)
Σ<sub>s</sub> <i>y</i><sub>s</sub>(<i>x</i><sub>k</sub>).  <b>Subtract curve</b>: <i>y</i>(<i>x</i><sub>k</sub>) −
<i>y</i><sub>ref</sub>(<i>x</i><sub>k</sub>), the reference interpolated linearly at the curve's points (no value outside its
range).  <b>Curve to image</b>: row <i>j</i> of the image is curve <i>j</i> (the first at the bottom), interpolated
linearly onto the common X values, without data where it was not measured.  <b>Merge</b> and <b>Extract line</b> copy the
curves unchanged.</p>
</how>
<p>Redimension, Average line, Extract line and Curve to image work in windows of curves (grid and line windows already
have their maps).</p>
""",
             where=("Process ▸ Curves ▸ Merge curves", "Process ▸ Curves ▸ Subtract curve",
                    "Process ▸ Curves ▸ Show average", "Process ▸ Curves ▸ Average line",
                    "Process ▸ Curves ▸ Average spectrum", "Process ▸ Curves ▸ Extract line",
                    "Process ▸ Curves ▸ Curve to image"),
             code=("yispm/gui/curve_tools.py (merge_curves, average_line, average_spectrum, ExtractLineDialog, "
                   "curves_to_image)", "yispm/processing/spectra.py (average_curves)")),
        page("curves.normalise", "Normalise",
             "Divide each spectrum by its mean, maximum, end values, a clicked or typed X value, or by I/V — to compare "
             "spectra measured with different setpoints.",
             """
<p>The <b>Normalise</b> box of windows of curves, grids and line spectroscopies divides each spectrum (point at an item
for its explanation):</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>÷ its mean</b>, <b>÷ its maximum</b></td><td>the spectra brought to one scale.</td></tr>
<tr><td valign="top"><b>÷ its value at the sweep ends</b></td><td>the background / normal state far from the features
becomes 1 (e.g. a superconducting gap).</td></tr>
<tr><td valign="top"><b>÷ its value at the left end</b> / <b>right end</b></td><td>at the lowest / highest sweep value.</td></tr>
<tr><td valign="top"><b>÷ its value at a chosen point</b></td><td>choose the item, then click the graph (the pointer becomes a
cross; <k>Esc</k> cancels): the nearest measured sweep value is used.  Choose it again for another point.</td></tr>
<tr><td valign="top"><b>÷ its value at a typed X value</b></td><td>choose the item, then type the sweep value — a number in
the unit of the axis (400 on an axis in mV), or with its unit (0.4 V): exactly that value is used, between two measured
points the spectra interpolated linearly.  Choose it again for another value.</td></tr>
<tr><td valign="top"><b>(dI/dV) ÷ (I/V)</b></td><td>with the current of the same spectrum and sweep — plain, or with
<b>Feenstra's broadened I/V</b> (ΔV = 10 % of the sweep range: no divergence at 0 V).  On the current itself, dI/dV is
numerical, i.e. d ln I / d ln V.</td></tr>
<tr><td valign="top"><b>I ÷ V</b>, <b>log₁₀|I|</b></td><td>for I(V) curves: the conductance; the current on a log scale.</td></tr>
</table>
<p>The normalisation is shown in the processing bar (e.g. "each spectrum ÷ its value at Bias = 500 mV") and copied and
saved with the data.  With a lock-in channel the normalised conductance is in arbitrary units.</p>
<how>
<p><b>Data taken</b>: each spectrum <i>y</i>(<i>x</i><sub>k</sub>) after the processing steps (and, for the I/V items, the
current <i>I</i>(<i>V</i><sub>k</sub>) of the same spectrum and sweep direction).  Each spectrum is divided by its
<b>own</b> reference:</p>
<table cellspacing="0" cellpadding="3">
<tr><td>÷ its mean</td><td><i>y</i> / ⟨<i>y</i>⟩, the mean over its points with data</td></tr>
<tr><td>÷ its maximum</td><td><i>y</i> / max<sub>k</sub> |<i>y</i><sub>k</sub>|</td></tr>
<tr><td>÷ its value at the sweep ends</td><td><i>y</i> / (mean of <i>y</i> over the <i>q</i> lowest and the <i>q</i> highest
sweep values), <i>q</i> = max(1, round(0.05 <i>n</i>))</td></tr>
<tr><td>÷ left end / right end</td><td><i>y</i> / <i>y</i>(<i>x</i><sub>min</sub>) or <i>y</i> / <i>y</i>(<i>x</i><sub>max</sub>) —
the first point with data from that end</td></tr>
<tr><td>÷ at a chosen point</td><td><i>y</i> / <i>y</i>(<i>x</i>*), <i>x</i>* the measured sweep value nearest to the
click</td></tr>
<tr><td>÷ at a typed X value</td><td><i>y</i> / <i>y</i>(<i>x</i>*), <i>x</i>* as typed; between measured values
<i>x</i><sub>k</sub> &lt; <i>x</i>* &lt; <i>x</i><sub>k+1</sub>: <i>y</i>(<i>x</i>*) = <i>y</i><sub>k</sub> +
(<i>y</i><sub>k+1</sub> − <i>y</i><sub>k</sub>)(<i>x</i>* − <i>x</i><sub>k</sub>)/(<i>x</i><sub>k+1</sub> − <i>x</i><sub>k</sub>)</td></tr>
<tr><td>(dI/dV) ÷ (I/V)</td><td>(d<i>I</i>/d<i>V</i>)(<i>V</i>) · <i>V</i> / <i>I</i>(<i>V</i>) (no value at <i>V</i> = 0)</td></tr>
<tr><td>(dI/dV) ÷ broadened (I/V)</td><td>(d<i>I</i>/d<i>V</i>) / ⟨<i>I</i>/<i>V</i>⟩<sub>ΔV</sub> with
⟨<i>f</i>⟩<sub>ΔV</sub>(<i>V</i>) = Σ<sub>k</sub> <i>f</i>(<i>V</i><sub>k</sub>) exp(−|<i>V</i><sub>k</sub> − <i>V</i>|/Δ<i>V</i>) /
Σ<sub>k</sub> exp(−|<i>V</i><sub>k</sub> − <i>V</i>|/Δ<i>V</i>), Δ<i>V</i> = 0.1 (<i>V</i><sub>max</sub> − <i>V</i><sub>min</sub>)</td></tr>
<tr><td>I ÷ V</td><td><i>y</i><sub>k</sub> / <i>x</i><sub>k</sub> (S for A/V)</td></tr>
<tr><td>log₁₀|value|</td><td>log₁₀ |<i>y</i><sub>k</sub>| (no value where <i>y</i> = 0)</td></tr>
</table>
<p>On the current itself, d<i>I</i>/d<i>V</i> is its numerical derivative ([[curves.processing]]), so the I/V items give
(d<i>I</i>/d<i>V</i>)/(<i>I</i>/<i>V</i>) = d ln <i>I</i> / d ln <i>V</i>.  The result is dimensionless (a.u.).</p>
<p><b>Why normalise?</b>  A spectrum is measured after the feedback loop is opened at a setpoint (V<sub>s</sub>, I<sub>s</sub>):
dI/dV(V) ∝ ρ<sub>s</sub>(eV)·T(V) / ∫₀<sup>eVs</sup> ρ<sub>s</sub> T dE — the factor in front changes with the setpoint and
from point to point.  Dividing by a value of the same spectrum removes it.  <b>(dI/dV)/(I/V)</b> also removes most of the
exponential bias dependence of the transmission T, approximating the density of states; Feenstra's broadening replaces
I/V by its average over ±ΔV so that the ratio does not diverge where I and V go to zero together (in a gap).</p>
</how>
""",
             code=("yispm/processing/spectra.py (normalise, NORMALISATIONS)", "yispm/gui/data_windows.py (Normalisation)"),
             see=("advanced.maps",)),
        page("curves.sweeps", "Forward and backward sweeps",
             "Spectra swept back and forth are split into forward and backward channels; choose one or their average.",
             """
<p>When a sweep goes back and forth (e.g. 1 V → −1 V → 1 V), the program splits it into <b>forward</b> and
<b>backward</b> channels on one increasing sweep axis; backward channels written separately in the file are paired with
their forward channel.  Windows of curves plot the backward sweep dashed.  Grid and line windows have a <i>Sweep</i> box:
forward, backward or the <b>average</b> of both (shown in the processing bar).</p>
<p>A backward sweep measured with other points (e.g. a fast return of 89 instead of 493 points) is interpolated onto the
forward values; the Info tab says so.</p>
<how>
<p><b>Data taken</b>: the sweep values <i>V</i><sub>k</sub> in the order measured.  <b>Ramps</b>: the runs of points where
<i>V</i> keeps increasing (or decreasing) by more than 10<sup>−9</sup> × the sweep range from point to point; points where
the sweep stands still (settling) belong to no ramp, a turning point to both.  The first ramp is the <b>forward</b> sweep,
the next ramp going the other way the <b>backward</b> one (further repetitions are ignored).</p>
<p><b>Computation</b>: the sweep axis becomes the forward ramp's values.  The backward data are put on them by linear
interpolation, <i>y</i><sub>b</sub>(<i>V</i>) = <i>y</i><sub>b,l</sub> + (<i>V</i> − <i>V</i><sub>l</sub>)(<i>y</i><sub>b,l+1</sub> −
<i>y</i><sub>b,l</sub>)/(<i>V</i><sub>l+1</sub> − <i>V</i><sub>l</sub>) (exactly the measured values when the backward ramp
went through the same values; no value outside its range).  <b>Average</b>: ȳ(<i>V</i><sub>k</sub>) =
½ [<i>y</i><sub>f</sub>(<i>V</i><sub>k</sub>) + <i>y</i><sub>b</sub>(<i>V</i><sub>k</sub>)] (the one with a value where the other has
none).</p>
</how>
<tip>A difference between forward and backward sweeps (hysteresis) means the junction changed during the spectrum
(tip, adsorbate, charging) or a capacitive current from a fast sweep — compare them before averaging.</tip>
""",
             code=("yispm/processing/spectra.py (split_sweep_directions, forward_backward)",)),
        page("curves.offset", "Bias auto offset correction",
             "Shift the bias axis so that the recorded current crosses zero at 0 V — found from the current itself, "
             "also for whole grids and lines.",
             """
<p>An offset of the bias (or of the current amplifier) moves the spectra sideways: a gap is no longer centred on 0 V.
<b>Bias auto offset</b> (the window's tick box; <m>Process ▸ Curves ▸ Bias auto offset correction</m>; the button left
of Lock-in calibration in both tool bars) shifts the bias axis so that the current goes through zero at 0 V.  Off at
first; shown for curves against a voltage with their current (greyed, with the reason in its tool tip, when the current
never crosses zero).</p>
<ul>
<li>The shift is subtracted from the bias of <b>every channel</b> (dI/dV, current, all others), before any other
processing; the dataset itself is not changed.  The processing bar writes e.g. "Bias auto offsetted by +9.136 µV".</li>
<li>The other tools use the corrected bias (graph, I/V normalisations, Measure, fits, Copy Data, Merge curves…); Save As ▸
SPM processed data saves the curves against the corrected bias (not shifted twice when opened again).</li>
<li><b>Line, gate and grid spectroscopies</b> have it too: <b>one offset for every spectrum</b> (the instrument's offset is
the same for all).</li>
</ul>
<how>
<p><b>Data taken</b>: the current <i>I</i>(<i>V</i><sub>k</sub>) recorded with the spectra (forward and backward), its
points sorted by <i>V</i>.</p>
<p><b>A curve</b>: the current is smoothed by a running mean over <i>w</i> = 2⌊<i>n</i>/200⌋ + 1 points (about 1 % of
them; as measured below 200 points), so that noise about zero does not count.  Each sign change between points
<i>k</i> and <i>k</i> + 1 gives a crossing interpolated linearly,</p>
<formula>V<sub>0</sub> = V<sub>k</sub> − I<sub>k</sub> (V<sub>k+1</sub> − V<sub>k</sub>) / (I<sub>k+1</sub> − I<sub>k</sub>)</formula>
<p>(a point at exactly 0 counts as a crossing); several crossings (noise, or <i>I</i> ≈ 0 across a gap) give their
<b>median</b> — the middle of the gap.  Forward and backward: <i>V</i><sub>off</sub> = ½ (<i>V</i><sub>0,f</sub> +
<i>V</i><sub>0,b</sub>), which also cancels the opposite shifts of a capacitive current.  The correction is
<i>V</i>′ = <i>V</i> − <i>V</i><sub>off</sub> on the sweep axis.</p>
<p><b>The current amplifier's offset</b>: when the file records it (a header entry such as "Current&gt;Offset (A)"), the
zero of the current <i>less</i> that offset is considered too, and of the two zeros the one nearer the bias about which
the dI/dV is mirror-symmetric is taken (an offset already taken out of the current is not taken out twice).  1 nA off at
150 µS conductance moves the zero by 7 µV (δ<i>V</i> = δ<i>I</i> / <i>G</i>).  The symmetry centre is the <i>c</i> that
minimises</p>
<formula>Q(c) = ⟨ [ g(c + u) − g(c − u) ]² ⟩<sub>0 &lt; u ≤ U</sub></formula>
<p>(<i>g</i> = dI/dV interpolated linearly, 200 values of <i>u</i>, 401 trial centres around the two zeros, refined by a
parabola through the best three); the zero nearer to <i>c</i> is kept, the file's offset when <i>g</i> is not symmetric
enough to tell.</p>
<p><b>Grids and lines</b>: the zero of each spectrum's current as above, then the <b>median of those zeros</b> for each sweep
direction (a few spectra far off — a tip change, a saturated current — do not move it as they would a mean), forward and
backward averaged.  A grid of more than 2048 spectra uses 2048 of them spread evenly.</p>
</how>
""",
             where=("Process ▸ Curves ▸ Bias auto offset correction",),
             code=("yispm/processing/spectra.py (current_zero, median_zero, bias_offset, choose_current_offset, "
                   "symmetry_centre)",)),
        page("curves.resistance", "Tunnelling resistance",
             "The junction's resistance and conductance at the setpoint, in ohms, siemens and conductance quanta.",
             """
<p>Tick <b>Tunnelling resistance</b> in a window of curves against a voltage whose setpoint is known: below the tick box,
the tunnel junction at the <b>setpoint</b> — the bias and current the feedback loop held before it was opened for the
spectrum:</p>
<formula>R = |V / I| &nbsp;&nbsp;&nbsp; G = 1 / R &nbsp;&nbsp;&nbsp; G / G₀ with G₀ = 2e²/h = 77.48 µS</formula>
<p>e.g. "R = 5.5 kΩ, G = 181.8 µS (2.347 G₀), Setpoint: 1.1 mV, 200 nA".  The setpoint comes from the file; without one,
the first point of the sweep (where the feedback left the tip; the read-out says so).  With Bias auto offset on, the
setpoint's bias and current less the offsets: "(offsets taken off)".</p>
<p>A read-out only: the data, copies and saved files are not changed.  Kept by Copy / Paste, Duplicate and sessions.</p>
<how>
<p><b>Data taken</b>: the setpoint bias <i>V</i><sub>s</sub> and current <i>I</i><sub>s</sub> (from the file, or the first
point of the sweep), and with Bias auto offset the offsets <i>V</i><sub>0</sub>, <i>I</i><sub>0</sub> of
[[curves.offset]].  <b>Computation</b>:</p>
<formula>R = | (V<sub>s</sub> − V<sub>0</sub>) / (I<sub>s</sub> − I<sub>0</sub>) |, &nbsp;&nbsp; G = 1/R, &nbsp;&nbsp; G/G<sub>0</sub>
with G<sub>0</sub> = 2e²/h = 7.748091729 × 10<sup>−5</sup> S</formula>
<p>(with a current offset, a setpoint current given as a magnitude takes the sign of the bias, as it is measured).</p>
</how>
<tip>G close to G₀ means the tip is near contact (a single-atom contact conducts about one G₀); spectra far from
contact are usually taken at G ≪ G₀.</tip>
""",
             code=("yispm/processing/spectra.py (tunnelling_resistance, CONDUCTANCE_QUANTUM)",)),
        page("curves.lockin", "Lock-in calibration (siemens)",
             "Re-gauge the lock-in's dI/dV signal as a conductance in siemens: fitted to the current, from the setpoint, "
             "from the lock-in settings, or a factor.",
             """
<p>A lock-in amplifier gives dI/dV in volts or in arbitrary units.  <b>Lock-in calibration (S)</b> turns it into a
conductance in <b>siemens</b>, G = factor × signal + offset.  The tick box of the window turns it on and off; ticking it
opens its settings in a window of their own — also <m>Process ▸ Lock-in Calibration</m> (a sine wave turned into "S", in
both tool bars, pressed while the calibration is on).  It applies to windows of curves, images, grids and lines with a lock-in / dI/dV channel ("Lock-in X",
"LI Demod 1 X", "dI/dV"…; second harmonics are left out).</p>
<h3>Methods</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Integral fitted to the current</b> (recommended)</td><td>I(V) = c + m·∫signal dV (+ y₀·V), one constant
per spectrum.  Integrating averages the lock-in's noise out, where differentiating the current would amplify the
current's noise.</td></tr>
<tr><td valign="top"><b>Fitted to the current's derivative</b></td><td>the current's slope over a few points (11 at first) =
m·signal (+ y₀).</td></tr>
<tr><td valign="top"><b>Setpoint conductance</b></td><td>the signal at the setpoint bias taken as |I<sub>set</sub>/V<sub>set</sub>|
(ohmic at the setpoint), every bias scaled alike; on a map, its mean.</td></tr>
<tr><td valign="top"><b>Lock-in settings</b></td><td>G = I₁ / V<sub>mod</sub> with both as amplitudes — I₁ the signal in A, or
the output in V × sensitivity / full-scale output ÷ 10<sup>gain</sup> V/A; the modulation as RMS, amplitude or
peak-to-peak.</td></tr>
<tr><td valign="top"><b>Factor and offset</b></td><td>typed; <i>Use the last calibration</i> takes the one found last (e.g. on
spectra, for a map measured with the same lock-in settings).</td></tr>
</table>
<p>Both fits: <i>Fit range</i> (empty: every point) and <i>Fit the lock-in's offset too</i>.  A grid's or line's average
spectrum is fitted.  Only the fields of the chosen method are shown; values are typed with their units (700 µV, 100 pA;
u for µ).  The setpoint, modulation and gain are filled in from the file when it gives them.  The window shows the
calibration found (its formula, R², and as a check |I/V| at the setpoint beside the calibrated dI/dV there), in red when
none could be found.  The data follow every change; <i>OK</i> keeps it, <i>Cancel</i> goes back.  The window does not
block the others.</p>
<note>On a map (one bias, one value per pixel) no fit is possible: calibrate spectra or a grid measured with the same
lock-in settings, then on the map use <i>Factor and offset ▸ Use the last calibration</i>.</note>
<p>The other tools then work on the signal in S (normalise, derivative in S/V, fits, averages, profiles, FFT, copies, Save
As).  The calibration is the first step of the processing bar and is kept with the window.</p>
<how>
<p><b>Data taken</b>: the lock-in signal <i>L</i>(<i>V</i><sub>k</sub>) as recorded and, for the fits, the current
<i>I</i>(<i>V</i><sub>k</sub>) recorded with it, the points sorted by <i>V</i> and inside the <i>Fit range</i>; for a grid or
line, its average spectrum.  The calibration is <i>G</i> = <i>m</i>·<i>L</i> + <i>y</i><sub>0</sub> (S); <i>y</i><sub>0</sub> = 0
unless <i>Fit the lock-in's offset too</i>.</p>
<p><b>Integral fitted to the current</b>.  The signal is integrated by trapezoids, <i>J</i><sub>k</sub> = Σ<sub>l&lt;k</sub>
½(<i>L</i><sub>l</sub> + <i>L</i><sub>l+1</sub>)(<i>V</i><sub>l+1</sub> − <i>V</i><sub>l</sub>), and the model</p>
<formula>I(V) = c<sub>s</sub> + y<sub>0</sub> V + m J(V)</formula>
<p>(one constant <i>c</i><sub>s</sub> per spectrum) is fitted by linear least squares.  Taking each spectrum's
<i>V</i>, <i>J</i>, <i>I</i> about their means (written ′) removes the <i>c</i><sub>s</sub>, and with the sums
<i>S</i><sub>JJ</sub> = Σ<i>J</i>′², <i>S</i><sub>JV</sub> = Σ<i>J</i>′<i>V</i>′, <i>S</i><sub>VV</sub> = Σ<i>V</i>′²,
<i>S</i><sub>IJ</sub> = Σ<i>I</i>′<i>J</i>′, <i>S</i><sub>IV</sub> = Σ<i>I</i>′<i>V</i>′ over all spectra:</p>
<formula>m = (S<sub>IJ</sub> S<sub>VV</sub> − S<sub>IV</sub> S<sub>JV</sub>) / (S<sub>JJ</sub> S<sub>VV</sub> − S<sub>JV</sub>²),
&nbsp;&nbsp; y<sub>0</sub> = (S<sub>IV</sub> S<sub>JJ</sub> − S<sub>IJ</sub> S<sub>JV</sub>) / (S<sub>JJ</sub> S<sub>VV</sub> −
S<sub>JV</sub>²)</formula>
<p>or, without the offset, <i>m</i> = <i>S</i><sub>IJ</sub> / <i>S</i><sub>JJ</sub>.  R² = 1 − Σ(residual²) / Σ<i>I</i>′².</p>
<p><b>Fitted to the current's derivative</b>: <i>D</i><sub>k</sub> = d<i>I</i>/d<i>V</i> by the interval derivative over
<i>p</i> points ([[curves.processing]]), then the straight line <i>D</i> = <i>m L</i> + <i>y</i><sub>0</sub> by least squares
over the <i>N</i> points: <i>m</i> = (<i>N</i>Σ<i>DL</i> − Σ<i>L</i>Σ<i>D</i>)/(<i>N</i>Σ<i>L</i>² − (Σ<i>L</i>)²),
<i>y</i><sub>0</sub> = (Σ<i>D</i> − <i>m</i>Σ<i>L</i>)/<i>N</i> (without offset <i>m</i> = Σ<i>DL</i>/Σ<i>L</i>²).</p>
<p><b>Setpoint conductance</b>: <i>m</i> = |<i>I</i><sub>s</sub>/<i>V</i><sub>s</sub>| / <i>L</i>(<i>V</i><sub>s</sub>), the signal
at the setpoint bias interpolated linearly (averaged over the spectra; on a map its mean), <i>y</i><sub>0</sub> = 0.</p>
<p><b>Lock-in settings</b>: <i>G</i> = <i>I</i><sub>1</sub> / <i>V</i><sub>mod</sub>, both as amplitudes (0 to peak: an RMS value
× √2, a peak-to-peak one ÷ 2).  A signal in volts gives <i>I</i><sub>1</sub> = <i>L</i> × sensitivity / full-scale output ÷
10<sup>gain</sup> (V/A of the current amplifier), so <i>m</i> = sensitivity / (full scale · 10<sup>gain</sup> · <i>V</i><sub>mod</sub>).</p>
</how>
""",
             where=("Process ▸ Lock-in Calibration",),
             code=("yispm/processing/lockin.py", "yispm/gui/lockin_dialog.py")),
        page("curves.localize", "Localize acquisition",
             "Where spectra, a line or a grid were measured, drawn on an image of the sample.",
             """
<p><m>Process ▸ Localize Acquisition</m> (in the Curve tool bar and the grid group of the Image tool bar; windows of
curves, grids and lines) draws where the data were measured on an image.  A window lists the open image windows, each
with a small picture and whether it shows all, part or none of the acquisition; the best one is chosen at first (the image
the file names, else the smallest image showing all of it).</p>
<ul>
<li><b>Curves</b>: a <b>cyan cross</b> at each place, with its name (several for merged curves or points of a grid).</li>
<li><b>A line spectroscopy</b>: its line drawn as a <b>dashed profile</b> of the image — editable as any profile — with the
profile of the image along it.  A <b>cross</b> (×, in the colour of the cursor) on the line and on the profile shows where
the spectrum cut of the line's window was measured, and follows the cursor as you drag it (with <i>Multiple spectrum
cuts</i>, one for each cut; hidden with the cursors).</li>
<li><b>A grid</b>: a <b>dashed box</b> around its area, turned with its frame: drag its edge to move it, a corner to resize
it, the round handle to turn it.</li>
<li>Right-click a cross or box: remove it (a box: also <i>Back to where the grid was measured</i>).  Right-click a box or line:
<i>Show the measured points</i> (a cyan dot at each spectrum).  <k>Delete</k> removes the mark under the mouse or chosen
last.</li>
<li>Marks leave the image when their window closes.  Edit ▸ Copy copies them with the image (without names and
handles).</li>
</ul>
<how>
<p>The places come from the files: the tip position recorded with each spectrum, the frame (offset, size, angle) of each
scan and grid.  Positions are compared on the sample in physical units, scan angles counter-clockwise.  A point
(<i>x</i>, <i>y</i>) of the sample lies on an image of size <i>W</i> × <i>H</i>, centre (<i>x</i><sub>c</sub>,
<i>y</i><sub>c</sub>) and scan angle θ at the fractions of its frame (from its left and bottom edges)</p>
<formula>f<sub>x</sub> = [ (x − x<sub>c</sub>) cos θ + (y − y<sub>c</sub>) sin θ ] / W + ½, &nbsp;&nbsp; f<sub>y</sub> = [ −(x −
x<sub>c</sub>) sin θ + (y − y<sub>c</sub>) cos θ ] / H + ½</formula>
<p>(inside the image when both are between 0 and 1).  For curves that</p>
store only their place relative to the centre of the scan they were taken in, the cross is placed from the centre of the
image chosen — choose the image of that scan.</p>
</how>
<p>The data browser's <i>Find</i> draws the same marks on the previews ([[files.browser]]).</p>
""",
             where=("Process ▸ Localize Acquisition",),
             code=("yispm/gui/localize.py", "yispm/processing/localize.py")),
    ])
