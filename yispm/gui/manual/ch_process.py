# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Image processing — the history of steps, levelling, filters, repairs, masks, zooms, profiles, the
2D FFT filter, geometry, merge and recalibration."""

import html

from ...processing.image import FLATTEN_PLUS_DOI, FLATTEN_PLUS_REFERENCE
from .markup import page

# The article Flatten plus is adapted from (user's wish: credited on its page)
FLATTEN_PLUS_CREDIT = (
    "<p class='small'><credit><i>Flatten plus is adapted from:</i> "
    + html.escape(FLATTEN_PLUS_REFERENCE.replace(f"DOI: {FLATTEN_PLUS_DOI}", ""))
    + f"DOI: <a href='https://doi.org/{FLATTEN_PLUS_DOI}'>{FLATTEN_PLUS_DOI}</a>.</credit></p>\n")

CHAPTER = page(
    "process", "Image processing",
    "Levelling, filtering, repairing, zooming, profiles, Fourier filtering and geometric changes of images.",
    """
<p>The tools of the <m>Process</m> menu and the Image tool bar that change the values of an image.  They work on the
image of the active window <b>as displayed</b>; most also work on the maps of grid and line spectroscopies (see
[[windows.grid]] and [[windows.line]]) and on every frame of a movie ([[movies.window]]).  Read
[[process.history]] first: it explains what happens to the window when a tool is applied.</p>
""",
    children=[
        page("process.history", "How processing works",
             "Every tool adds a step to the window's history: undo, restore, new windows, and the steps applied when a "
             "file opens.",
             """
<p>An image window keeps the <b>original data</b> read from the file and the <b>list of steps</b> applied to them.  What
you see is computed from the two each time the list changes.  This is why:</p>
<ul>
<li>the <b>processing bar</b> on top of the window lists every step, in order, repeats included (a plane applied twice
is written twice);</li>
<li><m>Process ▸ Undo Last Process</m> (<k>Ctrl+Z</k>) removes the last step — any step, also one applied long
ago — and <m>Process ▸ Restore Original Data</m> removes them all;</li>
<li>a step is applied to <b>every channel</b> of the image (e.g. Z and current), so that switching the channel shows
it processed alike;</li>
<li>copies, duplicates, sessions and SPM processed data carry the steps (Save As ▸ SPM processed data writes the data
with the steps applied).</li>
</ul>
<h3>In place or in a new window</h3>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Result</th><th align="left">Tools</th></tr>
<tr><td valign="top">A <b>new window</b>, the first unchanged</td><td>Global plane, Local plane, Fit 2nd (global /
local), Polynomial fit (global / local), Smooth, Zoom, Multiple zoom, Redimension, Merge, Average image, Mirror, Rotate, Recalibrate, Correlation,
Image to curve, Profile, Duplicate, Matrix convolution</td></tr>
<tr><td valign="top"><b>OK</b>: in place; <b>Create window</b>: a new window</td><td>Flatten, Equalize, Gaussian smooth
(<i>Apply</i>), Nonlinear filters (<i>Apply</i>), Remove lines, Auto remove lines, Remove scars, Terraces &amp; step
height</td></tr>
<tr><td valign="top"><b>In place</b> (Undo goes back)</td><td>Derivative, Derivative advanced, Remove spots, Interpolate
masked data, Plane / Fit 2nd outside the mask</td></tr>
</table>
<p>A new window's processing bar continues the first one's: <i>Processed before: global plane subtracted → rotated by
90° (counter-clockwise)</i>.</p>
<h3>Steps applied when a file opens</h3>
<p>The options ticked under the previews of the data browser (<i>Plane</i>, <i>Flatten</i>, <i>Derivative</i>,
<i>Equalize</i>) are applied to the images you open from it, as ordinary steps (in the order Plane, Flatten (parabola),
Derivative, Equalize (default)) — undoable like any other.</p>
<how>
<p><b>Data taken</b>: the original values <i>z</i><sup>(0)</sup> of each channel, as read from the file (in SI units), and the
list of steps <i>S</i><sub>1</sub>, …, <i>S</i><sub>n</sub> with their settings.  <b>Computation</b>: what is shown is the
composition of the steps, in order,</p>
<formula>z<sub>shown</sub> = S<sub>n</sub>( … S<sub>2</sub>( S<sub>1</sub>( z<sup>(0)</sup> ) ) … )</formula>
<p>computed again from <i>z</i><sup>(0)</sup> whenever the list changes — so Undo is exact (no rounding builds up), and a
step whose result depends on the data (a fitted plane, the default equalize range, line jumps found automatically) is
recomputed on the data it receives.  Each step is the formula of its tool's page.  Neither relative Z
([[start.concepts]]: a constant subtracted, which moves only the zero of the values shown) nor the colour scale
([[display.zscale]]: the colours only) is a step of the list.</p>
</how>
<note>Pixels without data (a scan stopped early, a masked or cut corner) stay without data through every tool; fits and
averages leave them out.</note>
""",
             where=("Process ▸ Undo Last Process", "Process ▸ Restore Original Data"),
             code=("yispm/processing/image.py (IMAGE_STEPS, apply_history)", "yispm/gui/data_windows.py"),
             see=("start.concepts",)),
        page("process.plane", "Plane: global, local, 2nd order and polynomial",
             "Remove the tilt (and the bow, or any smooth background) of an image by subtracting the best plane, "
             "2nd-order or polynomial surface of the order you choose, fitted to the whole image or to areas you draw.",
             """
<p>A sample is never mounted exactly perpendicular to the tip: the image is tilted, and the tilt hides the small
features.  The plane tools fit a surface to the heights and subtract it.</p>
<ul>
<li><b>Global plane</b>: the best plane through the <b>whole image</b>, subtracted, in a new window "… (global plane)".
On a grid window: from every map; on a line window: from its map.</li>
<li><b>Local plane</b>: drag one or more <b>areas</b> on the image with the left mouse button (a dashed green rectangle,
then a green one snapped to the pixels; <k>Backspace</k> removes the last one), then <b>right-click</b>: the single best
plane through all the areas is subtracted from the whole image, in a new window "… (local plane)".  Use it on a stepped
surface: draw the areas on <b>one terrace</b>, so that the steps do not tilt the fit.  When it starts, its image comes
forward and the mouse pointer goes onto it, ready to draw (as for Zoom and Profile; so do Fit 2nd (local) and
Polynomial fit (local)).  <k>Esc</k>, Local plane again or another window cancels.</li>
<li><b>Fit 2nd (global)</b> and <b>Fit 2nd (local)</b>: the same with a <b>2nd-order surface</b>, which also removes a
<b>bow</b> — e.g. from the pendulum-like motion of the scanner in large scans.  The areas need 6 pixels with data at
least.</li>
<li><b>Polynomial fit (global)</b> and <b>Polynomial fit (local)</b>: the same with a surface of <b>any order n</b> you
choose (1 to 20), for a background that a plane or a bow does not follow — e.g. the creep and thermal drift of a slow
scan, or the curvature of a wide piezo range.  The <i>Polynomial Fit</i> window shows the image as it is
(<i>Actual</i>) and with the surface subtracted (<i>Fit subtracted</i>), which follows each change of the
<i>Order (n)</i>; beside it, the number of coefficients.  <b>OK</b> opens the result in a new window "… (fit 3rd
global)" or "… (fit 3rd local)"; the order is offered again the next time.  Global: the window opens at once.  Local:
draw the areas as for Local plane, then <b>right-click</b>: the window opens with the areas in green on the
<i>Actual</i> picture.  The areas need as many pixels with data as the surface has coefficients (10 for order 3, 21
for order 5): if they hold fewer, the window says so and OK waits for a lower order.  Order 1 and 2 give the same
results as the plane and Fit 2nd.</li>
</ul>
<fig name="plane">A tilted surface and the same after Global plane (synthetic data processed by the program).</fig>
<fig name="fit2">A bowed scan: a plane leaves the bow, a 2nd-order surface removes it.</fig>
<how>
<p><b>Data taken</b>: the image as displayed, <i>z</i><sub>i,j</sub>, and the set Ω of pixels the surface is fitted to —
every pixel with data (global), the pixels with data inside the areas drawn (local), or those outside the mask
([[process.mask]]).</p>
<p><b>Coordinates</b>: the column and line numbers are scaled to run from about −1 to 1 over the image,</p>
<formula>x<sub>i</sub> = (i − (N<sub>x</sub> − 1)/2) / (N<sub>x</sub>/2), &nbsp;&nbsp; y<sub>j</sub> = (j − (N<sub>y</sub> −
1)/2) / (N<sub>y</sub>/2)</formula>
<p><b>Model</b>: a polynomial surface of order <i>n</i> (1: plane, 2: Fit 2nd, any <i>n</i>: Polynomial fit),</p>
<formula>plane: S = a + b·x + c·y &nbsp;&nbsp;&nbsp; 2nd order: S = a + b·x + c·y + d·x² + e·x·y + f·y²</formula>
<formula>order n: S(x, y) = Σ<sub>p+q ≤ n</sub> c<sub>pq</sub> · T<sub>p</sub>(x) · T<sub>q</sub>(y) &nbsp;&nbsp;&nbsp;
((n + 1)(n + 2)/2 coefficients)</formula>
<p>written in Chebyshev polynomials, <i>T</i><sub>0</sub> = 1, <i>T</i><sub>1</sub>(<i>x</i>) = <i>x</i>,
<i>T</i><sub>p+1</sub>(<i>x</i>) = 2<i>x</i>·<i>T</i><sub>p</sub>(<i>x</i>) − <i>T</i><sub>p−1</sub>(<i>x</i>) (e.g.
<i>T</i><sub>2</sub> = 2<i>x</i>² − 1): they span exactly the same surfaces as the powers <i>x</i><sup>p</sup><i>y</i><sup>q</sup>,
but their terms stay of comparable size whatever the order, which keeps the fit well conditioned.</p>
<p><b>Least squares</b>: the coefficients minimise</p>
<formula>χ² = Σ<sub>(i,j) ∈ Ω</sub> [ z<sub>i,j</sub> − S(x<sub>i</sub>, y<sub>j</sub>) ]²</formula>
<p>i.e. solve the normal equations Σ<sub>β</sub> <i>A</i><sub>αβ</sub> <i>c</i><sub>β</sub> = <i>b</i><sub>α</sub> with
<i>A</i><sub>αβ</sub> = Σ<sub>Ω</sub> φ<sub>α</sub>φ<sub>β</sub>, <i>b</i><sub>α</sub> = Σ<sub>Ω</sub> φ<sub>α</sub><i>z</i>,
φ<sub>α</sub> = <i>T</i><sub>p</sub>(<i>x</i>)<i>T</i><sub>q</sub>(<i>y</i>).  <i>A</i> is built from the 2D moments
<i>M</i><sub>ab</sub> = Σ<sub>Ω</sub> <i>T</i><sub>a</sub>(<i>y</i>)<i>T</i><sub>b</sub>(<i>x</i>) with
<i>T</i><sub>a</sub><i>T</i><sub>b</sub> = (<i>T</i><sub>a+b</sub> + <i>T</i><sub>|a−b|</sub>)/2 — fast and light even for a
high order on a large image —, scaled to a unit diagonal, solved, and refined twice on the residuals
(<i>c</i> ← <i>c</i> + <i>A</i><sup>−1</sup><i>b</i>(<i>z</i> − <i>S</i>)).  If the scaled matrix is badly conditioned
(smallest / largest eigenvalue below 10<sup>−12</sup>: a high order through small areas far apart), the least squares
are solved exactly from the pixels instead (QR decomposition of the design matrix).  A power along a direction is fitted
only if the pixels of Ω take more positions along it than the power (pixels on a single line: no slope across it); at
least 3 pixels, and at least as many as the coefficients, are needed.</p>
<p><b>Result</b>: the surface is subtracted from <b>every</b> pixel, also outside Ω: <i>z</i>′<sub>i,j</sub> =
<i>z</i><sub>i,j</sub> − <i>S</i>(<i>x</i><sub>i</sub>, <i>y</i><sub>j</sub>), in the unit of the image.  The processing bar
writes <i>global plane subtracted</i>, <i>local plane subtracted (2 areas)</i>, <i>global 2nd-order fit subtracted</i>,
<i>global 3rd-order polynomial fit subtracted</i>, <i>local 5th-order polynomial fit subtracted (2 areas)</i>…</p>
</how>
<tip>Choose the <b>lowest order</b> that flattens the background.  A high order follows more than the background: on a
global fit it starts to remove large features of the surface itself (a high island, a wide depression); on a local
fit it is free to bend wildly outside the areas drawn, where it has no pixels to follow — spread the areas over the
image.</tip>
<tip>A plane cannot level an image with high islands or adsorbates: they pull the fit.  Use Local plane on the
substrate, or a mask: [[process.mask]] ▸ Plane Outside the Mask.  For stepped surfaces, [[analysis.terraces]] levels
every terrace at once.</tip>
""",
             where=("Process ▸ Plane ▸ Global plane", "Process ▸ Plane ▸ Local plane",
                    "Process ▸ Plane ▸ Fit 2nd (global)", "Process ▸ Plane ▸ Fit 2nd (local)",
                    "Process ▸ Plane ▸ Polynomial fit (global)", "Process ▸ Plane ▸ Polynomial fit (local)"),
             code=("yispm/processing/image.py (fit_surface, subtract_surface, local_fit, POLY_FIT, LOCAL_POLY_FIT)",
                   "yispm/gui/image_tools.py (AreaSelection, PolynomialFitDialog)")),
        page("process.flatten", "Flatten",
             "Make the scan lines even: subtract from each line its offset, a line or a parabola — robustly, or "
             "fitted to the substrate only.",
             """
<p>Each scan line is measured at a slightly different moment: drift, tip changes and the feedback make whole lines jump
up or down.  <m>Process ▸ Flatten</m> opens the <i>Flatten filter</i> window with the image before (<i>Actual</i>) and
after (<i>Filtered</i>).</p>
<h3>Simple Flatten</h3>
<p>From each scan line (<i>Rows</i>) or column, subtract the function fitted to it:</p>
<ul>
<li><i>Offset</i> (its average), a straight <i>Line</i> or a <i>Parabola</i>; or</li>
<li>a <b>robust line correction</b>, which adsorbates, islands and spikes do not throw off: the line's <b>Median</b>
(anything covering less than half of a line is ignored), the <b>Median of differences</b> (each line matched to the
one before by the median of their pixel-by-pixel differences; steps and features that continue from line to line do
not move the lines) or the <b>Trimmed mean</b> (the mean without the <i>Trim</i> % highest and lowest values).</li>
</ul>
<h3>Flatten plus</h3>
<p>The function is fitted to the <b>substrate</b> only — the lowest pixels of the image, <i>Substrate area (%)</i> of it
(60 % at first), outside the regions you draw on the left picture (<i>New region</i>, <i>Remove region</i>, <i>Remove all
regions</i>).  Islands then cast no shadow along their lines.  <i>Left pane image ▸ Calculated substrate</i> shows the
substrate in white.</p>
<p><i>OK</i> applies the flatten to the window, <i>Create window</i> opens the result in a new window "… (flattened)".
The last settings are offered again.</p>
""" + FLATTEN_PLUS_CREDIT + """<fig name="flatten">Scan lines with random jumps and an island: the mean (Offset) is pulled by the island and leaves
dark bands beside it; the median ignores it.</fig>
<how>
<p><b>Data taken</b>: the image as displayed, line by line — scan line <i>j</i> is <i>z</i><sub>0,j</sub> …
<i>z</i><sub>Nx−1,j</sub> (<i>Columns</i>: the same along each column).  Each line is corrected on its own
pixels with data.</p>
<p><b>Offset, Line, Parabola</b>: with <i>x</i><sub>i</sub> = −1 + 2<i>i</i>/(<i>N</i><sub>x</sub> − 1) along the line,
the polynomial of degree <i>d</i> = 0, 1 or 2</p>
<formula>p<sub>j</sub>(x) = a<sub>j0</sub> + a<sub>j1</sub>·x + a<sub>j2</sub>·x² &nbsp;&nbsp; (terms up to x<sup>d</sup>)</formula>
<p>is fitted by least squares to the line — min Σ<sub>i</sub> [<i>z</i><sub>i,j</sub> − <i>p</i><sub>j</sub>(<i>x</i><sub>i</sub>)]²,
i.e. the normal equations Σ<sub>l</sub> (Σ<sub>i</sub> <i>x</i><sub>i</sub><sup>k+l</sup>) <i>a</i><sub>jl</sub> =
Σ<sub>i</sub> <i>z</i><sub>i,j</sub> <i>x</i><sub>i</sub><sup>k</sup>, <i>k</i> = 0 … <i>d</i> — and subtracted:
<i>z</i>′<sub>i,j</sub> = <i>z</i><sub>i,j</sub> − <i>p</i><sub>j</sub>(<i>x</i><sub>i</sub>).  <i>d</i> = 0 subtracts the
line's mean.  A line with fewer than <i>d</i> + 1 pixels with data is left as it is.</p>
<p><b>Robust corrections</b> subtract one value per line, <i>z</i>′<sub>i,j</sub> = <i>z</i><sub>i,j</sub> −
<i>o</i><sub>j</sub>:</p>
<formula>Median: o<sub>j</sub> = med<sub>i</sub> z<sub>i,j</sub></formula>
<formula>Median of differences: o<sub>0</sub> = 0, &nbsp; o<sub>j</sub> = o<sub>j−1</sub> + med<sub>i</sub> (z<sub>i,j</sub> −
z<sub>i,j−1</sub>)</formula>
<formula>Trimmed mean: o<sub>j</sub> = (1/(n − 2c)) Σ<sub>m = c+1 … n−c</sub> z<sub>(m),j</sub>, &nbsp; c = ⌊n·Trim/100⌋</formula>
<p>where <i>z</i><sub>(1),j</sub> ≤ … ≤ <i>z</i><sub>(n),j</sub> are the <i>n</i> values of the line sorted (<i>Trim</i> at most
49 %).  The median of differences matches each line to the one before it (pixel by pixel) and adds up those steps from
the first line on.</p>
<p><b>Flatten plus</b> (the fit made on the substrate only), with <i>P</i> = <i>Substrate area</i> (%) and <i>A</i> the
pixels with data outside the regions drawn:</p>
<ol>
<li>fit <i>p</i><sub>j</sub> to the pixels of <i>A</i> of each line; <i>f</i> = <i>z</i> − <i>p</i>;</li>
<li>τ = the <i>P</i>-th percentile of <i>f</i> over <i>A</i>; the substrate is <i>S</i> = {pixels of <i>A</i> with
<i>f</i> ≤ τ};</li>
<li>fit <i>p</i><sub>j</sub> again to the pixels of <i>S</i> of each line (a line with fewer than <i>d</i> + 1 substrate
pixels keeps its previous fit); <i>f</i> = <i>z</i> − <i>p</i>;</li>
<li>repeat 2–3 until <i>S</i> no longer changes (10 times at most).</li>
</ol>
<p><b>Result</b>: <i>z</i>′ = <i>z</i> − <i>p</i> (or <i>z</i> − <i>o</i>) on every pixel, in the unit of the image;
<i>Calculated substrate</i> shows <i>S</i>.</p>
</how>
<note>Flatten removes everything that is constant along a line — also a real feature that runs exactly along the scan
direction.  Compare before and after.  The data browser's <i>Flatten</i> option applies Simple Flatten — Parabola,
Rows — at once.</note>
""",
             where=("Process ▸ Flatten",),
             code=("yispm/processing/image.py (flatten_simple, robust_line_offsets, flatten_plus_substrate)",
                   "yispm/gui/image_tools.py (FlattenDialog)")),
        page("process.equalize", "Equalize",
             "Spread the colours over the heights that matter: the default equalize (mean ± 2.25 σ) or a range chosen "
             "on the height histogram.",
             """
<p>A few very high or very low pixels (spikes, adsorbates, holes) squeeze the rest of the image into a few colours.
<m>Process ▸ Equalize</m> clips the heights to a range so that the colours spread over it.  The window shows the image
as it is and equalized, and its <i>Height distribution chart</i> (green bars, lowest heights on the left).</p>
<ul>
<li>It opens with the <b>default equalize</b>: the heights clipped to their <b>mean ± 2.25 standard deviations</b>
(within the lowest and highest height); the two grey lines of the chart are there, the clipped parts shaded.</li>
<li><b>Left click</b> on the chart moves the start of the range, <b>right click</b> its end (click or drag): e.g. to
spread the colours over one terrace.  The range is written under the chart.</li>
<li><i>Default equalize</i> goes back; <i>OK</i> applies it to the window, <i>Create window</i> opens a new window "…
(equalized)".</li>
</ul>
<fig name="equalize">Two spikes keep every other pixel in one colour; the default equalize brings the terraces back.</fig>
<how>
<p><b>Data taken</b>: the values with data of the image as displayed, <i>z</i><sub>i,j</sub>.</p>
<p><b>Computation</b>: every value is clipped to the range [low, high]:</p>
<formula>z′<sub>i,j</sub> = min( max(z<sub>i,j</sub>, low), high )</formula>
<p>The <b>default range</b> is computed from the image it is applied to (again each time, e.g. after an earlier step
changed it):</p>
<formula>low = max(⟨z⟩ − 2.25 σ, z<sub>min</sub>), &nbsp;&nbsp; high = min(⟨z⟩ + 2.25 σ, z<sub>max</sub>)</formula>
<p>with ⟨<i>z</i>⟩ = (1/<i>N</i>) Σ <i>z</i><sub>i,j</sub> and σ = √((1/<i>N</i>) Σ (<i>z</i><sub>i,j</sub> − ⟨<i>z</i>⟩)²)
over the <i>N</i> pixels with data.  A range chosen on the chart is used as it is.  The chart is the histogram of the
values (the number of pixels in each of its bins).</p>
<p><b>Result</b>: the heights stay in their unit (the colour bar still reads nm or pA); pixels inside the range are
unchanged.  The processing bar says <i>equalized (default: mean ± 2.25 σ)</i> or <i>equalized (range 34.12 pm …
74.45 pm)</i>.</p>
</how>
<tip>To change only the colours without changing the values, use the colour scale instead ([[display.zscale]]):
Equalize changes the data (profiles, roughness… then see the clipped heights).</tip>
""",
             where=("Process ▸ Equalize",),
             code=("yispm/processing/image.py (default_equalize, equalize_range)",
                   "yispm/gui/image_tools.py (EqualizeDialog)")),
        page("process.derivative", "Derivative and Derivative advanced",
             "The slope of an image along the scan lines — edges and atoms stand out; advanced: over a chosen interval, "
             "model and direction.",
             """
<ul>
<li><m>Process ▸ Derivative</m>: the conventional derivative along the scan lines, per pixel, from the neighbouring
pixels.  It makes step edges, atoms and small corrugations stand out (a "shaded" look), whatever the height of the
terrace they sit on.</li>
<li><m>Process ▸ Derivative advanced</m>: choose the <b>Interval Width</b> (Auto = the neighbouring pixels, % of the
image's width / height, or a number of <i>Points</i>), the <b>Model</b> and the <b>Direction</b> (X along the scan
lines, Y across them, bottom to top).  The settings are remembered and written in the processing bar, e.g.
<i>derivative advanced along x (linear fit, interval 36 points)</i>.</li>
</ul>
<fig name="derivative">Terraces and atoms: the derivative shows the step edges and the lattice on every terrace.</fig>
<how>
<p><b>Data taken</b>: the image as displayed, line by line along the direction chosen — X: each scan line from left
to right, <i>z</i><sub>i</sub> = <i>z</i><sub>i,j</sub>; Y: each column from bottom to top.  The position is the pixel
number <i>i</i> (0 … <i>N</i> − 1 along the line), so the derivative is in units of the image <b>per pixel</b>.</p>
<p><b>Interval</b>: <i>w</i> points, odd, at least 3 — Auto: <i>w</i> = 3; %: <i>w</i> = round(<i>N</i> × % / 100);
Points: <i>w</i> as typed (an even number is made odd by adding 1) — and <i>h</i> = (<i>w</i> − 1)/2.</p>
<table cellspacing="0" cellpadding="3">
<tr><td valign="top"><b>Derivative</b></td><td><i>z</i>′<sub>i</sub> = (<i>z</i><sub>i+1</sub> − <i>z</i><sub>i−1</sub>) / 2
inside the line; <i>z</i>′<sub>0</sub> = <i>z</i><sub>1</sub> − <i>z</i><sub>0</sub> and
<i>z</i>′<sub>N−1</sub> = <i>z</i><sub>N−1</sub> − <i>z</i><sub>N−2</sub> at the ends.</td></tr>
<tr><td valign="top"><b>Linear fit</b></td><td>the slope of the straight line fitted by least squares to the <i>n</i>
pixels with data of the interval [<i>i</i> − <i>h</i>, <i>i</i> + <i>h</i>] (cut at the ends of the line):
<i>z</i>′<sub>i</sub> = (<i>n</i> Σ<i>xz</i> − Σ<i>x</i> Σ<i>z</i>) / (<i>n</i> Σ<i>x</i>² − (Σ<i>x</i>)²), the sums over
those pixels (<i>x</i> = their pixel numbers).</td></tr>
<tr><td valign="top"><b>Central difference</b></td><td><i>z</i>′<sub>i</sub> = (<i>z</i><sub>b</sub> −
<i>z</i><sub>a</sub>) / (<i>b</i> − <i>a</i>), <i>a</i> = max(<i>i</i> − <i>h</i>, 0), <i>b</i> = min(<i>i</i> + <i>h</i>,
<i>N</i> − 1): (<i>z</i><sub>i+h</sub> − <i>z</i><sub>i−h</sub>) / 2<i>h</i> inside the line.</td></tr>
<tr><td valign="top"><b>Cubic fit (Savitzky–Golay)</b></td><td><i>w</i> ≥ 5.  The cubic <i>c</i><sub>0</sub> +
<i>c</i><sub>1</sub><i>t</i> + <i>c</i><sub>2</sub><i>t</i>² + <i>c</i><sub>3</sub><i>t</i>³ fitted by least squares to
the <i>w</i> pixels <i>t</i> = −<i>h</i> … <i>h</i> around <i>i</i>; its slope at <i>t</i> = 0 is <i>c</i><sub>1</sub>, a
fixed weighted sum <i>z</i>′<sub>i</sub> = Σ<sub>t</sub> <i>s</i><sub>t</sub> <i>z</i><sub>i+t</sub> (<i>s</i><sub>t</sub>: the
second row of the pseudo-inverse of the matrix <i>t</i><sup>m</sup>, <i>m</i> = 0 … 3).  Within <i>h</i> of the ends: the
cubic fitted to the first (last) <i>w</i> pixels, its slope taken at the pixel.</td></tr>
<tr><td valign="top"><b>Gaussian smoothed</b></td><td>the line smoothed with a Gaussian of σ<sub>g</sub> = max(<i>w</i>/6,
0.5) pixels, <i>z̃</i><sub>i</sub> = Σ<sub>t</sub> <i>g</i><sub>t</sub><i>z</i><sub>i+t</sub> / Σ<sub>t</sub>
<i>g</i><sub>t</sub>, <i>g</i><sub>t</sub> = exp(−<i>t</i>²/2σ<sub>g</sub>²), |<i>t</i>| ≤ ⌈3σ<sub>g</sub>⌉ (sums over the
pixels with data), then differentiated as <b>Derivative</b> above.</td></tr>
</table>
<p><b>Result</b>: a new image of slopes in (unit of the image)/pixel — divide by Δ<i>x</i> for a slope per length.
Pixels without data stay without data.  On a gate map, the derivatives are taken in the units of the axis (e.g.
d(dI/dV)/d(Bias) in S/V, not per pixel).</p>
</how>
""",
             where=("Process ▸ Derivative", "Process ▸ Derivative advanced"),
             code=("yispm/processing/image.py (derivative_x, derivative_advanced)",
                   "yispm/gui/image_tools.py (DerivativeAdvancedDialog)")),
        page("process.smooth", "Smooth and Gaussian smooth",
             "Reduce noise: the 3 × 3 average, or a Gaussian average with its own width along X and Y.",
             """
<ul>
<li><m>Process ▸ Smooth</m>: the standard <b>3 × 3 smooth</b> — each pixel replaced by the average of itself and its 8
neighbours — at once, in a new window "… (smoothed)".  Smooth again on that window smooths more.  On grid windows: every
map; on line windows: the map.</li>
<li><m>Process ▸ Gaussian Smooth</m>: the <i>Gaussian Smooth</i> window with the <i>Raw data</i> and <i>Filtered data</i>
pictures and the <i>X</i> and <i>Y Decay Distance</i> (in pixels; 0 = no smoothing in that direction — e.g. only across
the scan lines).  <i>Apply</i> smooths the window's image, <i>Create Window</i> opens a new window "… (Gaussian smooth)";
the distances are remembered.</li>
</ul>
<fig name="smooth">A noisy lattice, smoothed 3 × 3 and with a Gaussian of 1.5 pixels.</fig>
<how>
<p><b>Data taken</b>: the image as displayed, <i>z</i><sub>i,j</sub>; distances in pixels.</p>
<p><b>Smooth</b>: the mean over the 3 × 3 pixels around (<i>i</i>, <i>j</i>),</p>
<formula>z′<sub>i,j</sub> = (1/n) Σ<sub>k = −1…1</sub> Σ<sub>l = −1…1</sub> z<sub>i+k, j+l</sub></formula>
<p>where the sum runs over the <i>n</i> ≤ 9 of those pixels that exist and have data (fewer at the edges and next to
pixels without data).</p>
<p><b>Gaussian smooth</b>: the weighted mean</p>
<formula>z′<sub>i,j</sub> = Σ<sub>k,l</sub> w<sub>k,l</sub> z<sub>i+k, j+l</sub> / Σ<sub>k,l</sub> w<sub>k,l</sub>, &nbsp;&nbsp;
w<sub>k,l</sub> = exp(−(k/X)² − (l/Y)²)</formula>
<p>with <i>X</i>, <i>Y</i> the decay distances in pixels: the weight falls to 1/e at <i>k</i> = <i>X</i>.  The sums run
over |<i>k</i>| ≤ ⌈3<i>X</i>⌉, |<i>l</i>| ≤ ⌈3<i>Y</i>⌉ (the weight is e<sup>−9</sup> there) and over the pixels that exist
and have data.  The weight factorises, <i>w</i><sub>k,l</sub> = <i>w</i><sub>k</sub><i>w</i><sub>l</sub>, so it is applied
along the lines and then along the columns (to the sums and to the weights alike, which gives exactly the formula).
<i>X</i> = 0 (or <i>Y</i> = 0): no smoothing along that direction.  For comparison with a Gaussian written
exp(−<i>d</i>²/2σ²): σ = <i>X</i>/√2.</p>
<p><b>Result</b>: an image in the same unit; pixels without data stay without data.</p>
</how>
<tip>Smoothing blurs atoms and edges.  Against isolated spikes, a median filter is better ([[process.nonlinear]]);
against periodic noise, a Fourier filter ([[process.fft]]).</tip>
""",
             where=("Process ▸ Smooth", "Process ▸ Gaussian Smooth"),
             code=("yispm/processing/image.py (smooth_3x3, gaussian_smooth)",
                   "yispm/gui/image_tools.py (GaussianSmoothDialog)")),
        page("process.convolution", "Matrix convolution",
             "Convolve the image with a matrix of up to 5 × 5 coefficients: Laplacian, derivatives, smooths, or your "
             "own.",
             """
<p><m>Process ▸ Matrix Convolution</m> opens the <i>Matrix Convolution</i> window: the <i>Matrix coefficients</i> (5 × 5,
the centre is the pixel itself) and <i>Matrix selection</i> with the predefined matrices — <b>Laplacian</b> (at first),
Derivative_x (dZ/dX), Derivative_xy (dZ/dX + dZ/dY), Derivative_y (dZ/dY), Identity, Smooth_3x3 / _normalized,
Smooth_5x5 / _normalized — and your own.</p>
<ul>
<li>Typing a coefficient makes a <i>User defined</i> matrix; <i>Save</i> keeps it under a name for next time,
<i>Remove</i> forgets a saved one.</li>
<li><i>FILTER</i> shows the result of the coefficients typed (a matrix chosen in the list is shown at once).</li>
<li><i>OK</i> opens the result in a new window named after the matrix, e.g. "… (Laplacian)".</li>
</ul>
<how>
<p><b>Data taken</b>: the image as displayed, <i>z</i>(<i>x</i>, <i>y</i>) with <i>x</i> the column (to the right) and
<i>y</i> the line counted <b>upwards</b>, in pixels; the 5 × 5 matrix <i>M</i><sub>a,b</sub> as written, <i>a</i> = −2 …
2 its row from the top, <i>b</i> = −2 … 2 its column from the left (a 3 × 3 matrix is the middle of the 5 × 5).</p>
<p><b>Computation</b>: a two-dimensional convolution,</p>
<formula>z′(x, y) = Σ<sub>a = −2…2</sub> Σ<sub>b = −2…2</sub> M<sub>a,b</sub> · z(x − b, y − a)</formula>
<p>so the matrix's <b>top row</b> (<i>a</i> = −2) weighs the pixels <b>above</b> and its <b>left column</b> (<i>b</i> = −2)
the pixels to the <b>right</b>: Derivative_x (columns 1, 0, −1) gives <i>z</i>(<i>x</i> + 1) − <i>z</i>(<i>x</i> − 1) summed
over three lines, i.e. +dZ/dX; Derivative_y (rows 1 / 0 / −1) gives <i>z</i>(<i>y</i> + 1) − <i>z</i>(<i>y</i> − 1), dZ/dY
upwards.  The predefined matrices are <b>not normalised</b> unless their name says so (Smooth_3x3 is the sum of 9 pixels,
Smooth_3x3_normalized their mean).  Coefficients 0 are skipped (a pixel without data there does not matter); beyond the
edges the edge pixels are repeated; a pixel without data under a non-zero coefficient gives no data.</p>
<p><b>Result</b>: the values keep the image's unit (the channel is named e.g. "Z (Laplacian)"), multiplied by the
coefficients as they are.</p>
</how>
<example title="Edges with a Laplacian">
<p>The predefined Laplacian is the 5 × 5 matrix (2 2 1 2 2 / 2 0 −4 0 2 / 1 −4 −12 −4 1 / 2 0 −4 0 2 / 2 2 1 2 2):
its coefficients add up to 0 and it gives 36 ∇²<i>z</i> (in pixel units) on a smooth surface — zero on flat and
uniformly sloped areas, large where the curvature changes: step edges, atom positions and defects stand out on an
otherwise grey image.  For the classic 3 × 3 Laplacian, type (0 1 0 / 1 −4 1 / 0 1 0) in the middle of the matrix.</p>
</example>
""",
             where=("Process ▸ Matrix Convolution",),
             code=("yispm/processing/image.py (convolve_matrix, CONVOLUTION_MATRICES)",
                   "yispm/gui/image_tools.py (MatrixConvolutionDialog)")),
        page("process.nonlinear", "Nonlinear filters",
             "Median, conservative denoise, minimum, maximum and Kuwahara filters: noise and spikes removed with the "
             "edges kept.",
             """
<p><m>Process ▸ Nonlinear Filters</m> (a 3 × 3 window with "M") computes each pixel from the values of an <i>n</i> × <i>n</i>
window around it (3 … 21 pixels), with <i>Raw data</i> and <i>Filtered data</i> previews.  <i>Apply</i> filters the image,
<i>Create Window</i> opens a new one; the choice is remembered.</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Median</b></td><td>the median of the window: spikes and salt-and-pepper noise disappear, edges
stay sharp.</td></tr>
<tr><td valign="top"><b>Conservative denoise</b></td><td>the pixel clipped to the lowest … highest value of its
neighbours: only pixels standing out alone change, everything else is untouched.</td></tr>
<tr><td valign="top"><b>Minimum</b> / <b>Maximum</b></td><td>the lowest / highest value of the window: the heights eroded /
dilated (small bright / dark features shrink).</td></tr>
<tr><td valign="top"><b>Kuwahara</b></td><td>the mean of the least varying of the four corner squares of the window:
noise smoothed, edges kept (a "painted" look).</td></tr>
</table>
<fig name="median">Spikes and bad pixels removed by a 3 × 3 median.</fig>
<how>
<p><b>Data taken</b>: the image as displayed; for each pixel, the window <i>W</i> of <i>n</i> × <i>n</i> pixels centred on
it (<i>h</i> = (<i>n</i> − 1)/2 on each side).  Beyond the edges the edge pixels are repeated; a pixel without data inside
a window counts as the median of the whole image.</p>
<p><b>Computation</b>: these filters sort or compare the values instead of adding them up, so one wild value cannot pull
the result as it pulls an average (the median of 9 values ignores up to 4 outliers).</p>
<formula>Median: z′<sub>i,j</sub> = med { z<sub>i+k, j+l</sub> : |k|, |l| ≤ h }</formula>
<formula>Minimum / Maximum: z′<sub>i,j</sub> = min (max) { z<sub>i+k, j+l</sub> : |k|, |l| ≤ h }</formula>
<formula>Conservative denoise: z′<sub>i,j</sub> = min( max(z<sub>i,j</sub>, m<sub>−</sub>), m<sub>+</sub> )</formula>
<p>with <i>m</i><sub>−</sub>, <i>m</i><sub>+</sub> the lowest and highest value of the window <b>without</b> the pixel
itself: a pixel is changed only if it lies outside the range of all its neighbours.</p>
<p><b>Kuwahara</b>: the four squares <i>Q</i><sub>1</sub> … <i>Q</i><sub>4</sub> of <i>s</i> × <i>s</i> pixels,
<i>s</i> = <i>h</i> + 1, that have the pixel as a corner (up-left, up-right, down-left, down-right), each with its mean and
variance</p>
<formula>μ<sub>q</sub> = (1/s²) Σ<sub>Qq</sub> z, &nbsp;&nbsp; v<sub>q</sub> = (1/s²) Σ<sub>Qq</sub> z² −
μ<sub>q</sub>², &nbsp;&nbsp; z′<sub>i,j</sub> = μ<sub>q*</sub> with q* = argmin<sub>q</sub> v<sub>q</sub></formula>
<p>— the mean of the square that does not cross an edge (beyond the image's edges, the pixels are mirrored).</p>
<p><b>Result</b>: an image in the same unit; pixels without data stay without data.</p>
</how>
""",
             where=("Process ▸ Nonlinear Filters",),
             code=("yispm/processing/filters.py", "yispm/gui/correction_tools.py (NonlinearFilterDialog)")),
        page("process.remove-lines", "Remove lines, scars and spots",
             "Repair bad scan lines chosen by hand, streaks found automatically, and spots or dust drawn around with "
             "the mouse.",
             """
<h3>Remove Lines</h3>
<p><m>Process ▸ Remove Lines ▸ Remove Lines</m>: the vertical slider left of the picture (or a click on it) chooses the
first line, <i>Number of Lines</i> how many, the bar on top (two handles; <code>|&lt;</code> / <code>&gt;|</code>: to the
edges) the columns.  The lines chosen are tinted but stay visible, arrows point at them; their colour is the one that
stands out most on the image's palette.  <i>Removing style</i>: <b>Set Zero</b> (the zero of the values shown) or
<b>Average</b> (the lines above and below, interpolated across).  The picture is a <b>live preview</b>: the tinted lines
are shown already repaired as you move them, so a spike line disappears once they sit on it — but nothing is kept until
<i>Apply</i>; then others can be chosen; <i>Undo last</i> / <i>Redo next</i>.  <i>OK</i> puts the removals applied on
the image (one step: <k>Ctrl+Z</k> undoes it), <i>Create window</i> opens the result in a new window; lines only
previewed, never applied, are left out.  The picture averages the lines that share a screen pixel, as the image window
does, so a single bad line is never skipped.</p>
<p><m>Process ▸ Remove Lines ▸ Multiple Remove Lines</m>: choose the images first; the same lines are removed from
each.</p>
<h3>Auto Remove Lines</h3>
<p><m>Process ▸ Remove Lines ▸ Auto Remove Lines</m> finds the <b>line jumps</b> by itself — bands of one to a few scan
lines that sit higher or lower than <i>both</i> the line above and the line below them (a tip change for a few lines) —
and removes them as Remove Lines does.  <i>Width of the jumps</i>: the widest band corrected, in lines; <i>Removing
style</i>: <b>Set Zero</b> or <b>Average</b>.  <i>Look at</i>: <b>Whole lines</b> (each line compared with its
neighbours by the median over the line, so atoms, adsorbates and steps on it do not count) or <b>Parts of lines</b>
(the running median over <i>Minimum length</i> pixels along each line: a jump that starts or ends inside a line, only
that part removed).  <i>Threshold</i>: how far the lines must be off, in units of the <b>line noise</b> shown below the
settings; <i>Jumps</i>: up and down, up only, down only; <i>First and last lines too</i>.  The left picture tints the
jumps found, the right one shows the image without them; the graph gives each line's deviation with the threshold
dashed (the jumps in red); the list gives each jump — untick one to keep it, click one to outline it (a click on the
picture chooses the jump there).  OK removes them from the image (one step, <k>Ctrl+Z</k>), <i>Create window</i> opens
the result in a new window; the settings are remembered.  <m>Process ▸ Remove Lines ▸ Multiple Auto Remove Lines</m>:
choose the images first; each one's own jumps are found with the same settings and removed.</p>
<h3>Remove Scars</h3>
<p><m>Process ▸ Remove Lines ▸ Remove Scars</m>: <b>scars</b> — stretches of one to <i>Maximum width</i> scan lines that
stand out from the lines above and below them (a tip change for a moment, a noise burst) by more than <i>Threshold</i> ×
the typical difference between neighbouring lines, over at least <i>Minimum length</i> pixels; <i>Bright and dark</i>,
<i>Bright</i> or <i>Dark</i>.  They are found automatically (white on the left picture) and replaced by the values
interpolated across them (right picture).  OK on the image, <i>Create window</i>; the settings are remembered.  The
window's <i>Help</i> button explains it too.</p>
<h3>Remove Spots</h3>
<p><m>Process ▸ Remove Lines ▸ Remove Spots</m> (a mouse tool): drag a rectangle around each spot, dust grain or defect;
a <b>right-click</b> fills the ellipses inside the rectangles in smoothly from the pixels around them, on the image
(<k>Ctrl+Z</k>).  <k>Backspace</k> removes the last rectangle, <k>Esc</k> cancels.</p>
<how>
<p><b>Data taken</b>: the image as displayed, <i>z</i><sub>i,j</sub>, lines <i>j</i> counted from the top.</p>
<p><b>Remove Lines</b>, a block of <i>m</i> lines <i>j</i><sub>0</sub> … <i>j</i><sub>0</sub> + <i>m</i> − 1 between the
columns chosen.  <i>Average</i>: with <i>A</i> = line <i>j</i><sub>0</sub> − 1 (just above) and <i>B</i> = line
<i>j</i><sub>0</sub> + <i>m</i> (just below),</p>
<formula>z′<sub>i, j0+k</sub> = (1 − t<sub>k</sub>) · z<sub>i,A</sub> + t<sub>k</sub> · z<sub>i,B</sub>, &nbsp;&nbsp;
t<sub>k</sub> = (k + 1)/(m + 1), &nbsp; k = 0 … m − 1</formula>
<p>(at an edge of the image the one neighbour line is copied).  <i>Set Zero</i>: <i>z</i>′ = the value shown as zero.</p>
<p><b>Remove Scars</b>.  The <b>line-to-line noise</b> is the robust standard deviation of the differences down the
columns,</p>
<formula>σ<sub>L</sub> = 1.4826 · med | d − med d |, &nbsp;&nbsp; d = z<sub>i,j+1</sub> − z<sub>i,j</sub> (all pixels)</formula>
<p>which the scars themselves do not inflate.  For each band width <i>w</i> = 1 … <i>Maximum width</i> and each column
<i>i</i>, the band of lines <i>j</i> … <i>j</i> + <i>w</i> − 1 is a <b>bright</b> scar where
min<sub>band</sub> <i>z</i> − max(<i>z</i><sub>above</sub>, <i>z</i><sub>below</sub>) &gt; <i>T</i> σ<sub>L</sub>, and a
<b>dark</b> one where min(<i>z</i><sub>above</sub>, <i>z</i><sub>below</sub>) − max<sub>band</sub> <i>z</i> &gt; <i>T</i>
σ<sub>L</sub> (<i>T</i> = <i>Threshold</i>; above = line <i>j</i> − 1, below = line <i>j</i> + <i>w</i>).  Only runs of at
least <i>Minimum length</i> such pixels along a line are kept; the first and last lines are never scars.  Each scar
pixel is then replaced, column by column, by the linear interpolation between the nearest pixels above and below it
that are not scars.</p>
<p><b>Auto Remove Lines</b> (line jumps).  The difference between lines <i>j</i> + <i>g</i> and <i>j</i> is taken as</p>
<formula>D<sub>g</sub>(j) = med<sub>i</sub> (z<sub>i,j+g</sub> − z<sub>i,j</sub>) &nbsp;&nbsp; (Whole lines)</formula>
<p>or, for <i>Parts of lines</i>, as the running median of <i>z</i><sub>i,j+g</sub> − <i>z</i><sub>i,j</sub> over
<i>L</i> = <i>Minimum length</i> pixels along the line (one value per pixel).  A tilt along Y, <i>s</i> =
med<sub>j</sub> <i>D</i><sub>1</sub>(<i>j</i>), is subtracted from every difference (<i>g</i>·<i>s</i>).  For a band of
<i>w</i> lines starting at <i>j</i>, each of its lines <i>j</i> + <i>k</i> is compared with the line above the band and
the line below it:</p>
<formula>a<sub>k</sub> = D<sub>k+1</sub>(j − 1) − (k + 1)s, &nbsp;&nbsp; b<sub>k</sub> = −D<sub>w−k</sub>(j + k) + (w −
k)s</formula>
<formula>up: U = min<sub>k</sub> min(a<sub>k</sub>, b<sub>k</sub>) &gt; 0, &nbsp;&nbsp; down: V = max<sub>k</sub>
max(a<sub>k</sub>, b<sub>k</sub>) &lt; 0</formula>
<p>The band is a jump when |<i>U</i>| (or |<i>V</i>|) &gt; <i>T</i> σ<sub>J</sub> — every line of the band off from
<b>both</b> neighbours, with one sign, so a lasting step (off from one neighbour only) is never a jump.  The
<b>line noise</b> is</p>
<formula>σ<sub>J</sub> = max( 1.4826 · MAD of (D<sub>1</sub> − s), &nbsp; 1.2533 · σ<sub>L</sub> / √n )</formula>
<p>with <i>n</i> = <i>N</i><sub>x</sub> (whole lines) or <i>L</i> (parts): never below the scatter that the median of
<i>n</i> pixels of noise alone has.  The graph shows each line's largest |<i>U</i>| or |<i>V</i>| / σ<sub>J</sub>; the
list gives each jump's offset, the median of <i>z</i> minus the lines interpolated across it.  The jumps found are then
removed as Remove Lines does (Average or Set Zero).</p>
<p><b>Remove Spots</b> and <b>Interpolate Masked Data</b>: the pixels inside the ellipses (or the mask) are found by
solving the discrete <b>Laplace equation</b> ∇²<i>z</i> = 0 with the pixels around them as the boundary: each filled
pixel equals the mean of its 4 neighbours (left, right, above, below; those with data or filled themselves),</p>
<formula>n<sub>p</sub> · z<sub>p</sub> − Σ<sub>q ∈ neighbours(p)</sub> z<sub>q</sub> = 0 &nbsp;&nbsp; for every filled pixel p</formula>
<p>one linear equation per pixel, the known neighbours moved to the right-hand side, solved directly (sparse matrix).  It
is the smoothest surface that joins its surroundings, with no bump or dip of its own; an area with no known pixel next
to it stays without data.</p>
<p><b>Result</b>: the image with the pixels replaced, in the same unit (one step in the processing bar).</p>
</how>
<note>Removed data are invented from their surroundings: say so when you publish an image repaired this way.</note>
""",
             where=("Process ▸ Remove Lines ▸ Remove Lines", "Process ▸ Remove Lines ▸ Multiple Remove Lines",
                    "Process ▸ Remove Lines ▸ Auto Remove Lines",
                    "Process ▸ Remove Lines ▸ Multiple Auto Remove Lines",
                    "Process ▸ Remove Lines ▸ Remove Scars", "Process ▸ Remove Lines ▸ Remove Spots"),
             code=("yispm/processing/image.py (remove_lines)", "yispm/processing/line_jumps.py",
                   "yispm/processing/defects.py", "yispm/gui/analysis_tools.py (RemoveLinesDialog, "
                   "AutoRemoveLinesDialog)", "yispm/gui/correction_tools.py")),
        page("process.mask", "Masks",
             "Mark pixels to treat apart — by value, as outliers or drawn — then fill them in, level outside them, or "
             "use them as grains.",
             """
<p>A <b>mask</b> marks pixels of an image: they are drawn in red over the map (<m>Process ▸ Mask ▸ Show Mask</m> hides
the red, the mask is kept), saved with the window and its duplicates.</p>
<h3>Mask Editor</h3>
<p><m>Process ▸ Mask ▸ Mask Editor</m> (a red blob) — mark the pixels:</p>
<ul>
<li><b>above</b>, <b>below</b> or <b>between</b> levels (<i>Otsu</i> proposes the level that best splits the values in
two);</li>
<li>the <b>outliers</b>: pixels farther than <i>k</i> × the typical deviation from the median of the 5 × 5 pixels around
them (spikes, bad pixels);</li>
<li><b>rectangles</b> or <b>ellipses</b> drawn with the mouse, as many as you like.</li>
</ul>
<p>Each new marking is <i>Combine</i>d with the mask: replace it, add to it, remove from it, keep the common part.  Then
<i>Grow</i> / <i>Shrink</i> by pixels, <i>Fill holes</i>, <i>Remove smaller than</i> n pixels, <i>Invert</i>, <i>Clear</i>,
<i>Undo</i>.  OK gives the mask to the image.  The window's <i>Help</i> button summarises it.</p>
<h3>Using the mask</h3>
<ul>
<li><m>Process ▸ Mask ▸ Interpolate Masked Data</m>: the masked pixels filled in smoothly from the pixels around them
(Laplace's equation, as Remove Spots) — e.g. defects, dust.</li>
<li><m>Process ▸ Mask ▸ Plane Outside the Mask</m> / <m>Fit 2nd Outside the Mask</m>: the plane or 2nd-order surface
fitted to the pixels <i>outside</i> the mask — e.g. the substrate between particles — subtracted from the whole
image.</li>
<li>[[analysis.grains]] can take the parts of the mask as its grains (and give its grains back as the mask).</li>
<li><m>Process ▸ Mask ▸ Remove Mask</m>: the image without its mask.</li>
</ul>
<p>The first three act on the image (Undo: <k>Ctrl+Z</k>).</p>
<how>
<p><b>Data taken</b>: the image as displayed, <i>z</i><sub>i,j</sub>; the mask is a true / false value per pixel.</p>
<p><b>Levels</b>: <i>above</i> marks <i>z</i> ≥ low, <i>below</i> <i>z</i> ≤ high, <i>between</i> low ≤ <i>z</i> ≤
high.</p>
<p><b>Otsu's level</b>: the values are put in a histogram of 256 bins between their minimum and maximum (bin <i>b</i>:
<i>n</i><sub>b</sub> pixels, centre <i>c</i><sub>b</sub>).  For a split after bin <i>t</i>, with
ω(<i>t</i>) = Σ<sub>b≤t</sub> <i>n</i><sub>b</sub>, μ(<i>t</i>) = Σ<sub>b≤t</sub> <i>n</i><sub>b</sub><i>c</i><sub>b</sub> and
the totals <i>N</i>, μ<sub>T</sub>, the variance <b>between</b> the two groups is</p>
<formula>σ<sub>B</sub>²(t) ∝ [ μ<sub>T</sub> ω(t) − μ(t) N ]² / [ ω(t) (N − ω(t)) ] &nbsp;&nbsp; (= ω<sub>0</sub>ω<sub>1</sub>(μ<sub>0</sub> −
μ<sub>1</sub>)², the group weights and means)</formula>
<p>and the level is the upper edge of the bin <i>t</i> that maximises it (the middle of the bins when several are equal,
as between two well separated groups) — equivalently, the split that minimises the spread within each group.</p>
<p><b>Outliers</b>: with <i>d</i><sub>i,j</sub> = <i>z</i><sub>i,j</sub> − med<sub>5×5</sub>(<i>z</i>)<sub>i,j</sub> (the
median of the 5 × 5 pixels around) and σ̂ = 1.4826 · med |<i>d</i>| over the image, the pixels with |<i>d</i>| &gt; <i>k</i>
σ̂ are marked.</p>
<p><b>Grow</b> / <b>Shrink</b> by <i>p</i> pixels: a binary dilation / erosion with a disc of the pixels (<i>u</i>,
<i>v</i>) with <i>u</i>² + <i>v</i>² ≤ <i>p</i>² + <i>p</i> (the image's edge does not shrink the mask).  <b>Fill holes</b>
marks the unmarked regions enclosed by the mask; <b>Remove smaller than</b> drops the parts (pixels connected along X or
Y) with fewer pixels.  <b>Combine</b>: replace, add = union (old ∨ new), remove = difference (old ∧ ¬new), keep the
common part = intersection (old ∧ new).</p>
<p><b>Interpolate Masked Data</b>: Laplace's equation, as Remove Spots ([[process.remove-lines]]).  <b>Plane / Fit 2nd
Outside the Mask</b>: the least-squares surface of [[process.plane]] with Ω = the pixels outside the mask, subtracted from
every pixel.</p>
</how>
<example title="Levelling between nanoparticles">
<p>Particles make a global plane tilt.  Mask Editor ▸ <i>above</i> the Otsu level ▸ Mark, <i>Grow</i> 2 pixels (their
rims), OK; then Mask ▸ Plane Outside the Mask: the substrate is flat, the particles' heights are measured from it.</p>
</example>
""",
             where=("Process ▸ Mask ▸ Mask Editor", "Process ▸ Mask ▸ Interpolate Masked Data",
                    "Process ▸ Mask ▸ Plane Outside the Mask", "Process ▸ Mask ▸ Fit 2nd Outside the Mask",
                    "Process ▸ Mask ▸ Remove Mask", "Process ▸ Mask ▸ Show Mask"),
             code=("yispm/processing/masks.py", "yispm/processing/defects.py",
                   "yispm/gui/correction_tools.py (MaskEditorDialog)")),
        page("process.zoom", "Zoom, Multiple, Centred and Polygon zoom",
             "Cut an area out of an image into a new window; the same area out of several images at once; an area of "
             "a size typed about a centre; an area in a shape (circle, ellipse, polygon, star).",
             """
<p><m>Process ▸ Zoom</m>: a blue cross follows the mouse over the image; <b>drag the area</b> with the left button (a
dashed rectangle; <k>Shift</k>: a square) and release — the area opens in a new window "… (zoom)": the image <b>as
displayed</b> (its processing applied, every channel) cut to the pixels the area covers, its frame that part of the
image, the same palette, its colours spread over the zoomed values.  <k>Esc</k>, a right click or Zoom again cancels.
On a grid window, the area's spectra open as a new grid; on a line window, as a new line.</p>
<p><m>Process ▸ Multiple Zoom</m>: first choose the images to zoom together (<i>SPM IMAGE Selection</i>: tiles of the open
images); then drag the area on the active image — it is shown on the chosen images too, and each opens zoomed in its own
window.  The area is the same place on every image: the same coordinates (nm) for images with lengths, otherwise the
same place in the frame; an image the area does not reach is left out.</p>
<p><m>Process ▸ Centred Zoom</m> (its own button, right of Zoom): an area of the <b>size typed</b> along X and along Y (a
rectangle; at first half the image) about a <b>centre</b> — the centre of the image at first, typed, or <i>Click on the
image</i>: a click (or a drag) on the image puts it there, a right click ends —, or the dashed area <b>dragged on the
image</b> while the window is open (over it, the pointer shows four arrows): its centre and the window's numbers follow
it.  A <b>side</b> of the area dragged (the pointer ↔ or ↕ over it; a corner: both its sides) reaches as far from the
centre as the mouse, pixel by pixel — that side alone (<i>Set each side</i> chosen), or with <k>Shift</k> both sides of
its axis, symmetric about the centre.  <i>Symmetric about the centre</i>: half
the size on each side; <i>Set each side</i>: how far the area reaches from the centre towards −X and +X (column X, rows −
and +), −Y and +Y.  <i>Keep square</i> (under the sizes; off at first): the size along Y follows the size along X and
back — typed, or a side or a corner of the area dragged on the image (the opposite corner stays) — and the area takes as
many pixels along each; off, each its own.  Only where X and Y are in one unit (images and movies, grid, QPI and gate
imaging maps).  The area is shown on the image as it is set (the blue cross at its centre, a dashed rectangle around
the pixels it takes), with its size in nm and in pixels; an area reaching beyond the image is cut at its edges.
<b>OK</b> opens it as Zoom does and closes the window; <b>Apply</b> opens it and keeps the window for another area.  It
works on the same windows as Zoom — images and movies, grid, QPI and gate imaging maps, line, gate dependent STS and
dispersion maps —, in the units of their axes (e.g. distance and bias).</p>
<p><m>Process ▸ Polygon Zoom</m> (in the list of the Centred zoom button): the part of the image inside a <b>shape</b> — a
circle (radius), an ellipse (semi-axes <i>a</i>, <i>b</i>), a rectangle (width, height), a regular polygon (3 … 24
sides: a triangle, a square, a hexagon…) or a star (3 … 24 tips, an inner radius) — about a centre (the image's at
first, or typed), turned by an angle.  The shape is drawn on the image as it is set; <b>drag it</b> inside to move it,
drag its <b>edge</b> to make it larger or smaller about its centre.  OK or Apply opens its bounding box in a new window
"… (circle zoom)", the pixels outside the shape left <i>No data (blank)</i> — or made <i>Zero</i>, or the <i>Mean
inside the shape</i> (e.g. before a 2D FFT).  On images and movies (every frame) and on the maps of grid, QPI and gate
imaging windows (the spectra inside the shape; the others without data); not on line maps, nor on maps whose X and Y
are not in one unit.</p>
<how>
<p><b>Data taken</b>: the image as displayed (every channel) and the rectangle dragged, snapped to the pixels it covers:
columns <i>i</i><sub>0</sub> … <i>i</i><sub>0</sub> + <i>n</i><sub>x</sub> − 1, lines <i>j</i><sub>0</sub> …
<i>j</i><sub>0</sub> + <i>n</i><sub>y</sub> − 1.</p>
<p><b>Computation</b>: a plain copy, no interpolation:</p>
<formula>z′<sub>i,j</sub> = z<sub>i0+i, j0+j</sub>, &nbsp;&nbsp; i = 0 … n<sub>x</sub> − 1, &nbsp; j = 0 … n<sub>y</sub> − 1</formula>
<p>The new frame is <i>n</i><sub>x</sub>Δ<i>x</i> × <i>n</i><sub>y</sub>Δ<i>y</i>, placed where the area lies on the sample,
so that scale bars, profiles and localization marks stay true.  Multiple zoom carries the area to another image by the
same coordinates (images with lengths in one unit), else by the same fractions of the frame:
<i>x</i>′ = <i>x</i>′<sub>0</sub> + (<i>x</i> − <i>x</i><sub>0</sub>) · <i>W</i>′/<i>W</i> (and alike for <i>y</i>).</p>
<p><b>Centred zoom</b>: the area from <i>x</i><sub>c</sub> − <i>a</i><sub>−</sub> to <i>x</i><sub>c</sub> +
<i>a</i><sub>+</sub> (symmetric: <i>a</i><sub>−</sub> = <i>a</i><sub>+</sub> = half the size) and alike along <i>y</i>;
each edge goes to the nearest pixel edge, <i>i</i><sub>0</sub> = ⌊(<i>x</i><sub>c</sub> − <i>a</i><sub>−</sub> −
<i>x</i><sub>0</sub>)/Δ<i>x</i> + ½⌋, so that a size of <i>n</i> pixels takes <i>n</i> pixels; then it is cut to the
image.  With <i>Keep square</i>, each axis takes the whole number of pixels nearest to the size <i>s</i>, <i>n</i> =
⌊<i>s</i>/Δ<i>x</i> + ½⌋, about the middle of the area — as many along X and Y wherever the square lies.</p>
<p><b>Polygon zoom</b>: a pixel belongs to the shape when its centre lies inside it (a circle, an ellipse: (<i>u</i>/<i>a</i>)²
+ (<i>v</i>/<i>b</i>)² ≤ 1 in the shape's own axes; a polygon, a star: inside its outline); the new image is the box of
those pixels, the others set as chosen (no data: left out of the processing).</p>
<p><b>Result</b>: the processing bar says e.g. <i>Processed before: global plane subtracted → zoom 133×126 px at column
119, row 124</i>.  To change the number of pixels, use [[process.geometry]] ▸ Redimension.</p>
</how>
<tip>The mouse wheel also zooms the view of a window — without making a new image.  Zoom (the tool) is for a new image
of a part, e.g. to process or analyse it alone.</tip>
""",
             where=("Process ▸ Zoom", "Process ▸ Multiple Zoom", "Process ▸ Centred Zoom", "Process ▸ Polygon Zoom"),
             code=("yispm/gui/image_tools.py (ZoomSelection, zoom_mapping)", "yispm/gui/centred_zoom.py",
                   "yispm/gui/shape_zoom.py", "yispm/processing/shapes.py", "yispm/processing/grid.py")),
        page("process.profile", "Profiles",
             "Draw lines on an image to get the values along them; edit, copy, rotate them; influence radius; several "
             "images at once.",
             """
<p><m>Process ▸ Profile</m>: click the <b>start</b> of a line on the image, then its <b>end</b> (<k>Shift</k>: horizontal or
vertical).  The profile opens at once in a window of curves "Profile 1 from …" beside the image.  Draw as many lines as
you like: each gets its numbered window, and its line stays on the image until that window is closed.  <k>Esc</k> drops
the line begun; <k>Esc</k> again, a right click or Profile again ends.</p>
<h3>The lines stay editable</h3>
<ul>
<li>Drag one of their points (the yellow square is the start; <k>Shift</k>: horizontal or vertical) or the whole line:
the profile follows at once.  Profiles also follow the image's processing (e.g. a plane applied afterwards).</li>
<li><b>Arrow keys</b>, to place a line precisely: the line drawn last — or clicked, dragged — moves by a pixel of the
image (<k>Shift</k>: ten), up to the edges; when one of its points was clicked, that point alone (its square drawn
larger).  A click elsewhere on the map gives the arrow keys back to the map (e.g. the point of a grid's spectrum).</li>
<li>The active profile (used last) is drawn green, the others in the default colour.</li>
<li><b>Right-click a line</b> for its menu: <i>Add point</i> (one more segment) / <i>Remove point</i>; <i>Change active /
default profile color</i>; <i>Copy profile</i> / <i>Paste profile</i> (the same line on another image — also <m>Edit ▸
Paste Profile</m>, <k>Ctrl+Shift+V</k>); <i>Remove profile</i> (also <k>Delete</k>); <i>Measure distance</i> (length,
angle, ΔX, ΔY, ΔZ); <i>Rotate profile</i> (about its centre); <i>Flip horizontally / vertically</i>; <i>Enable / Disable
influence radius</i> with <i>Maximum / Minimum / Average</i>; <i>Show selected points</i>; <i>Copy XYZ to
clipboard</i>.</li>
<li>While the profile's window measures two points (Curve tool bar ▸ Measure two points), the line shows where they are
(white crosses 1 and 2).</li>
</ul>
<p><m>Process ▸ Multiple profile</m>: choose the images first; the lines drawn on the active image are shown on the
others, and each image gets its own profile window (<i>Autotile for multiple profiles</i> tiles them).  Profiles of
several images can be put in one graph with [[curves.combine]] ▸ Merge curves.</p>
<how>
<p><b>Data taken</b>: the image <b>as displayed</b> (processing and relative Z included), and the line from
<b>P</b><sub>0</sub> = (<i>c</i><sub>0</sub>, <i>r</i><sub>0</sub>) to <b>P</b><sub>1</sub> = (<i>c</i><sub>1</sub>,
<i>r</i><sub>1</sub>) in pixels (fractional; pixel (<i>i</i>, <i>j</i>) has its centre at (<i>i</i>, <i>j</i>)).</p>
<p><b>Points</b>: one per pixel crossed,</p>
<formula>n = round( √((c<sub>1</sub> − c<sub>0</sub>)² + (r<sub>1</sub> − r<sub>0</sub>)²) ) + 1 &nbsp;(at least 2), &nbsp;&nbsp;
<b>P</b><sub>k</sub> = <b>P</b><sub>0</sub> + (k/(n − 1)) (<b>P</b><sub>1</sub> − <b>P</b><sub>0</sub>)</formula>
<p><b>Values</b>, interpolated <b>bilinearly</b> between the four nearest pixel centres: with <i>i</i> = ⌊<i>c</i>⌋,
<i>j</i> = ⌊<i>r</i>⌋, <i>u</i> = <i>c</i> − <i>i</i>, <i>v</i> = <i>r</i> − <i>j</i>,</p>
<formula>z(c, r) = (1−u)(1−v) z<sub>i,j</sub> + u(1−v) z<sub>i+1,j</sub> + (1−u)v z<sub>i,j+1</sub> + uv z<sub>i+1,j+1</sub></formula>
<p>(the half pixel between the outer centres and the edge takes the edge pixels' values; points outside the image have
no data).  With an <b>influence radius</b> <i>R</i> (pixels), each point takes instead the maximum, minimum or mean of
the pixels whose centres lie within <i>R</i> of <b>P</b><sub>k</sub>: {<i>z</i><sub>i,j</sub> : (<i>i</i> −
<i>c</i><sub>k</sub>)² + (<i>j</i> − <i>r</i><sub>k</sub>)² ≤ <i>R</i>²} — e.g. the tops of the atoms along a row
(<m>File ▸ Settings</m> ▸ <i>Profile Settings</i> sets the radius).  A line of several segments is sampled segment by segment,
the shared points once.</p>
<p><b>Result</b>: the values against the distance from the start,</p>
<formula>s<sub>k</sub> = (k/(n − 1)) · L, &nbsp;&nbsp; L = √( ((c<sub>1</sub> − c<sub>0</sub>)Δx)² + ((r<sub>1</sub> −
r<sub>0</sub>)Δy)² )</formula>
<p>in the image's length unit.  On an image with axes of its own (e.g. bias against line), a horizontal or vertical line
is plotted against that axis.  Its <i>Info</i> tab lists the line (from, to, length, angle) and the processing.</p>
</how>
<example title="The period of a lattice">
<p>Draw a profile along a row of atoms over ten periods; Curve tool bar ▸ Measure two points on the first and the
eleventh maximum: ΔX / 10 is the period.  For the most precise value, measure the Bragg peak in the 2D FFT instead
([[process.fft]]).</p>
</example>
""",
             where=("Process ▸ Profile", "Process ▸ Multiple profile", "Edit ▸ Paste Profile"),
             code=("yispm/processing/profile.py", "yispm/gui/profiles.py", "yispm/gui/image_tools.py (ProfileSelection)"),
             see=("curves.measure", "files.representation")),
        page("process.fft", "2D FFT filter and power spectral density",
             "The Fourier transform of an image: see and measure periodicities, filter frequencies out or in, and the "
             "power spectral density.",
             """
<p><m>Process ▸ 2D FFT</m> opens the <i>2D FFT filter</i> window of the active image, of the map of a line spectroscopy
as shown, or of the map of a <b>grid</b> (or QPI stack) at the sweep value shown: the image (top left), its Fourier
transform (top right), the filtered image (bottom left) and, bottom right, a copy of the transform to measure on or to
choose frequencies on, then the transform of the filtered image.  Every picture keeps its proportions.  The window opens
<b>beside</b> its image window (right of it, else left of it) and stays open beside the others; it opens with the same
options every time.</p>
<h3>Following the image window</h3>
<p>With <b>Follow the image window</b> ticked (as it opens), the 2D FFT keeps in step with the window it came from:</p>
<ul>
<li><b>The picture</b>: the transform is made again whenever that window shows something else — a processing step
applied or undone, another channel, the next frame of a movie, the <b>next map of a grid</b> (move its slider: the 2D FFT
of the map at each bias), the processing of a line map.  The options, the areas, the <b>filters</b> (applied again to the
new image), the point measured and the centre of the Window on image stay: they are frequencies and places.  An image in
other units: the areas, filters and measurement go.</li>
<li><b>The cursor</b>: the mouse over the map of the image window marks the same point (a white cross) on the image and
the filtered image here; the mouse over either of them marks it on the other and on the map.</li>
<li><b>The zoom</b>: zoom into the map, and the image and the filtered image here show the same part (the transforms
stay those of the whole image — or of the Window on image).</li>
</ul>
<p>Untick it to keep the image as it was (ticked again: the image as its window shows it now).  Once the image window is
closed the 2D FFT keeps its copy of the image, and the box is greyed.</p>
<h3>Options</h3>
<ul>
<li><i>Normalization</i> of the colours: Linear, Logarithmic, Square root.  <i>FFT Display</i>: Modulus, Power Spectrum,
Real Part, Imaginary Part, Modulus (Power) (the power spectral density), RMS, Phase.</li>
<li><i>FFT Type</i>: 2D-FFT (padded with zeros to a power of 2 points along X and Y); 1D-FFT of each row or column
(padded likewise); 1D-No Pad FT of each row or column (not padded).</li>
<li><i>k convention</i>: 1/wavelength, 2π/wavelength or π/wavelength.  The k axes are in 1/Å for images under 20 nm wide,
1/nm above.  <i>Zoom</i> ×1 … ×16 of the centre; <i>Show center cross</i>.</li>
<li><i>Window</i>: the shape of the filter areas (Rectangle, Ellipse, Blackman, Blackman-Harris, Hann 1/2/3,
Hamming).</li>
<li><b>Window on image</b>: the Fourier transform of a <b>part</b> of the image — a domain, the surroundings of a defect.
A window centred on a point (<i>Disc</i>, or a weight falling from 1 at the point to 0 at its <i>Radius</i>: Hann,
Blackman…) multiplies the image before the transform; <b>click the image</b> (top left) to place its centre, its
circle drawn there.  The transforms shown and measured, the PSD and the windows created are of the image so windowed
(their Info gives the window); a filter, its areas chosen on that transform, is applied to the whole image.  <i>None</i>:
the whole image.  For images whose X and Y are one unit.</li>
</ul>
<h3>Measure</h3>
<p>Click <b>Measure</b>: white lines cross at the point under the mouse and its mirror image; <b>without clicking</b>, its
k (kx, ky, angle) and the <b>real-space period λ</b> (and the lattice constant a = 2λ/√3 of a hexagonal lattice) follow
the mouse in the status bar.  A click fixes the point.  <i>Calculate maximum when measuring</i>: the highest point of the
modulus inside a box of <i>Window size</i> pixels around the mouse is measured, to a fraction of a pixel.</p>
<h3>Filter</h3>
<p>Click <b>Filter</b>: press on the <b>centre</b> of a spot and drag outwards to draw an area (its mirror image is added:
the filtered image stays real); a click alone makes a small area, <k>Shift</k> a circle, <k>Backspace</k> removes the last.
<b>Right-click</b> (or Filter again) applies them — <i>Pass</i>: only the areas kept; <i>Cut</i>: the areas removed — and the
filtered image appears bottom left.  Filters can follow one another; <i>Undo Last Filter</i>, <i>Reset</i>.  <i>Create
Window</i> opens the transform, the filtered image (its processing bar ending with e.g. <i>2D FFT filter: pass 3 areas</i>)
or its transform.</p>
<p><b>Dynamic pass</b> and <b>Dynamic cut</b> (in the <i>Filter</i> list) show how each feature of the transform looks in
real space, without making windows: chosen, Filter is on at once, and the filtered image (bottom left) <b>follows the
areas as they are drawn</b> — while one is dragged (it is filtered again as soon as the mouse pauses), and each time one
is added or removed (<k>Backspace</k>).  Drag over one Bragg spot after the other and watch its own wave appear; widen an
area to take in its satellites.  The transform (bottom right) stays as it was meanwhile.  The <i>Create Window</i> under
the filtered image opens it <b>as shown</b> — its processing bar lists the filters and these areas —, the one under the
transform its transform.  A <b>right-click removes the areas</b> and the drawing starts again (Filter stays on; the
filtered image goes back to the filters applied before, if any).  <i>Filter</i> again keeps the filter, as with Pass and
Cut, and a next filter can follow it.</p>
<tip>Dynamic pass over a single spot (and its mirror image, always added) shows one plane wave of the lattice; Dynamic
cut over the same spot shows the image without it — e.g. a moiré or a charge density wave removed while the atomic
lattice stays.</tip>
<fig name="fft">A noisy hexagonal lattice and the centre of its 2D FFT (modulus, logarithmic): the six Bragg spots.</fig>
<h3>Snap lattice</h3>
<p><b>Snap lattice</b> (in the <i>Filter</i> list) makes a [[analysis.lattice|lattice]] of the Bragg peaks you choose.
Click <b>Filter</b> and draw an area around two or three peaks of the lattice, of different directions, as for a filter
(a click alone makes a small area): the peak in each area is <b>circled in a colour of its own</b>, its mirror image too,
and marked with its <b>period in real space</b>, e.g. <i>λ = 7.188 Å</i> — the distance between the rows of atoms.  A
<b>right-click</b> (or Filter again) makes the lattice of these peaks and draws it bottom left over the <b>image as it
is</b> (not filtered), with the <b>rows of atoms of each peak in its colour</b> — which peak is which rows; the status
bar gives its type, constants and rotation.  The <i>Create Window</i> under it opens the image with its lattice and
rows: there <m>Process ▸ Lattice</m> moves it onto the atoms, its constants and rotation kept (<i>Bragg rows</i> shows
or hides the rows).  <i>Undo Last Filter</i> removes the lattice, and a filter applied after it removes it too.  On a
2D-FFT of an image whose X and Y are one unit.</p>
<p>The lattice is <i>Hexagonal</i>, <i>Square</i>, <i>Rectangular</i> or <i>Centred rectangular</i> when that ideal
lattice stays on the measured one over the <b>whole image</b> — within a tenth of the distance between neighbours at its
corners: a lattice 1 % off is a whole period off after 100 periods; otherwise it is kept <b>as measured</b>
(<i>Oblique</i>, its two vectors exactly) and the status bar says which type it is close to — choose that type in the
Lattice window for the ideal lattice.  It is placed on a <b>bright site</b> (an atom) near the centre of the image.  A
peak not of the lattice of the others (a stray spot) is left out, circled in red; an area around the mirror image of a
peak already chosen is the same peak (its colour).</p>
<tip>Two first-order Bragg peaks are enough; a third one (of a hexagonal lattice) or higher orders make the lattice more
precise.  With a <i>Window on image</i>, the lattice is that of the part of the image in the window, placed near its
centre.</tip>
<h3>Power Spectral Density</h3>
<p><b>Power Spectral Density</b> opens the PSD against |k| on logarithmic scales (2D: averaged over rings of |k|), with a
<b>linear fit</b> of log PSD against log k over a range you choose — its slope is the exponent of PSD ∝ k<sup>slope</sup>
(−2 − 2H for a self-affine surface of Hurst exponent H).  <i>Create PSD window</i> opens it as curves.</p>
<how>
<p><b>Data taken</b>: the image as displayed, <i>z</i><sub>i,j</sub>, its lines taken from the <b>bottom</b> up (so that
<i>k</i><sub>y</sub> points up, as <i>k</i><sub>x</sub> points right); its mean is subtracted and the pixels without data are
set to 0:</p>
<formula>z̃<sub>i,j</sub> = z<sub>i,j</sub> − ⟨z⟩ &nbsp;(0 where there is no data)</formula>
<p>The image is transformed <b>as it is</b> (no window over it: the <i>Window</i> option shapes only the filter areas)
— unless a <b>Window on image</b> is chosen: at a distance <i>r</i> from its centre the image is multiplied by
<i>w</i>(<i>r</i>) = <i>W</i>(½ − ½ <i>r</i>/<i>R</i>) inside the radius <i>R</i>, 0 beyond (<i>W</i> the window's
function, 1 at its middle; Disc: 1 inside), the mean subtracted first being the mean it weighs,
Σ<i>w z</i> / Σ<i>w</i>, and the values shown divided by Σ<i>w</i> instead of <i>M</i> — a wave inside the window still
gives spots of <i>a</i>/2.
<b>2D-FFT</b> and <b>1D-FFT</b> pad it with zeros to the next power of 2 along each transformed axis
(<i>N</i>′ = 2<sup>⌈log₂ N⌉</sup>: 300 → 512); <b>1D-No Pad</b> does not.</p>
<p><b>Transform</b> (fast Fourier transform, centred so that <i>k</i> = 0 is in the middle):</p>
<formula>F(u, v) = Σ<sub>i,j</sub> z̃<sub>i,j</sub> · exp[ −2πi (u·i/N′<sub>x</sub> + v·j/N′<sub>y</sub>) ], &nbsp;&nbsp;
k<sub>x</sub> = u / (N′<sub>x</sub>Δx), &nbsp; k<sub>y</sub> = v / (N′<sub>y</sub>Δy)</formula>
<p>with <i>u</i>, <i>v</i> from −<i>N</i>′/2 to <i>N</i>′/2 − 1; <i>k</i> is in 1/wavelength, multiplied by 2π or π for the
other <i>k conventions</i>.  The 1D types transform each line (or column) alone, with the sum over <i>i</i> (or <i>j</i>)
only.  A spot at <b>k</b> is a modulation of period λ = 1/|<b>k</b>| (= 2π/|<b>k</b>| in the 2π convention) along the
direction of <b>k</b>; the mirror spot at −<b>k</b> is the same wave.</p>
<p><b>What is shown</b> (<i>M</i> = the number of pixels transformed: <i>N</i><sub>x</sub><i>N</i><sub>y</sub>, or
<i>N</i><sub>x</sub> for 1D rows):</p>
<table cellspacing="0" cellpadding="3">
<tr><td>Modulus</td><td>|<i>F</i>| / <i>M</i> — a wave <i>a</i> cos(<b>k</b>·<b>r</b>) gives two spots of height
<i>a</i>/2</td></tr>
<tr><td>Power Spectrum</td><td>(|<i>F</i>| / <i>M</i>)²</td></tr>
<tr><td>Real / Imaginary Part</td><td>Re <i>F</i> / <i>M</i>, Im <i>F</i> / <i>M</i></td></tr>
<tr><td>Phase</td><td>arg <i>F</i>, in radians (−π … π)</td></tr>
<tr><td>RMS</td><td>|<i>F</i>| / <i>M</i>: by Parseval's theorem, √(Σ RMS²) is the RMS roughness of the image</td></tr>
<tr><td>Modulus (Power)</td><td>the PSD, |<i>F</i>|² Δ<i>x</i> Δ<i>y</i> / <i>M</i> (Δ<i>x</i> only for 1D), in value² ×
length² per unit area of <i>k</i></td></tr>
</table>
<p><i>Normalization</i> only changes the colours: Linear shows the value, Logarithmic log₁₀ of it (values below
10<sup>−4</sup> × the largest are shown as the lowest colour), Square root its root.</p>
<p><b>Measure</b> with <i>Calculate maximum</i>: the highest point of the modulus in the box, refined along each axis by
the vertex of the parabola through it and its two neighbours (values <i>a</i>, <i>b</i>, <i>c</i>):
δ = (<i>a</i> − <i>c</i>) / (2(<i>a</i> − 2<i>b</i> + <i>c</i>)) pixel.  The status bar gives
|<b>k</b>| = √(<i>k</i><sub>x</sub>² + <i>k</i><sub>y</sub>²), the angle atan2(<i>k</i><sub>y</sub>, <i>k</i><sub>x</sub>), the
period λ = 1/|<b>k</b>| (in real space, whatever the convention) and, for a hexagonal lattice, <i>a</i> = 2λ/√3.</p>
<p><b>Filter</b>: each area (and its mirror image about <i>k</i> = 0) has a weight <i>W</i>(<b>k</b>) between 0 and 1;
overlapping areas take the largest.  Rectangle and Ellipse: 1 inside, 0 outside.  The other windows: an ellipse of
semi-axes <i>A</i>, <i>B</i> about its centre (<i>k</i><sub>x0</sub>, <i>k</i><sub>y0</sub>), with</p>
<formula>ρ = √( ((k<sub>x</sub> − k<sub>x0</sub>)/A)² + ((k<sub>y</sub> − k<sub>y0</sub>)/B)² ), &nbsp;&nbsp; s = (1 − ρ)/2,
&nbsp;&nbsp; W = w(s) inside (ρ ≤ 1)</formula>
<p>where, with τ = 2π<i>s</i>: Hann <i>m</i>: <i>w</i> = (0.5 − 0.5 cos τ)<sup>m</sup>; Hamming: 0.54 − 0.46 cos τ; Blackman:
0.42 − 0.5 cos τ + 0.08 cos 2τ; Blackman-Harris: 0.35875 − 0.48829 cos τ + 0.14128 cos 2τ − 0.01168 cos 3τ — 1 at the
centre (ρ = 0), 0 at the edge (Hamming: 0.08), soft edges, so the filtered image shows no ringing.  <i>Pass</i>:
<i>F</i>′ = <i>F</i>·<i>W</i>; <i>Cut</i>: <i>F</i>′ = <i>F</i>·(1 − <i>W</i>); successive filters multiply.  The filtered
image is</p>
<formula>z′ = Re[ FFT<sup>−1</sup>(F′) ] (cut back to N<sub>x</sub> × N<sub>y</sub>) + ⟨z⟩</formula>
<p>with the pixels without data left without data.</p>
<p><b>Power Spectral Density</b>: 2D — the PSD averaged over rings of |<b>k</b>| one transform pixel wide
(δ<i>k</i> = min(δ<i>k</i><sub>x</sub>, δ<i>k</i><sub>y</sub>); ring <i>b</i> = round(|<b>k</b>|/δ<i>k</i>)), out to the
corners; 1D — averaged over the lines and folded onto <i>k</i> ≥ 0 (the values at ±<i>k</i> added).  The fit is the
straight line log₁₀ PSD = <i>c</i> + slope · log₁₀ <i>k</i> fitted by least squares over the range chosen.</p>
<p><b>Snap lattice</b>: in each area, the highest point of the modulus, refined by the same parabola, then moved to the
lattice's <b>mean wave vector</b> in the image — the <b>q</b> for which the phase of the image's wave
<i>z</i>·e<sup>−2πi <b>q</b>·<b>r</b></sup>, averaged over two periods, no longer changes across the image (not with a
Window on image).  Of every two peaks of different directions, the shortest basis <b>G</b><sub>1</sub>,
<b>G</b><sub>2</sub> of their lattice that indexes the most peaks (<b>k</b> = <i>n</i><b>G</b><sub>1</sub> +
<i>m</i><b>G</b><sub>2</sub>, <i>n</i> and <i>m</i> whole numbers within 0.2) is fitted to all of them by least squares;
the lattice vectors follow from</p>
<formula>a<sub>i</sub> · G<sub>j</sub> = δ<sub>ij</sub></formula>
<p>reduced to the two shortest.  Its centre is the highest point, nearest the centre of the image, of
Σ<sub>k</sub> |<i>c</i><sub>k</sub>| cos(2π <b>G</b><sub>k</sub>·<b>s</b> + φ<sub>k</sub>), <i>c</i><sub>k</sub> the image
(under a Hann window) projected on each wave of the lattice.  An ideal type is taken when its sites stay within 0.1 × the
nearest-neighbour distance of the measured ones at the corners of the image.  The rows of atoms of a peak <b>k</b> are the
lines <b>k</b>·(<b>r</b> − <b>r</b><sub>0</sub>) = <i>n</i>, <i>n</i> a whole number and <b>r</b><sub>0</sub> a site:
perpendicular to <b>k</b>, 1/|<b>k</b>| apart, through the sites.</p>
</how>
""",
             where=("Process ▸ 2D FFT",),
             code=("yispm/processing/fourier2d.py", "yispm/processing/fft_lattice.py", "yispm/gui/fft_window.py",
                   "yispm/gui/psd_window.py"),
             see=("analysis.lattice", "advanced.lawler-fujita", "advanced.gpa", "advanced.qpi")),
        page("process.geometry", "Redimension, Mirror and Rotate",
             "Other numbers of pixels over the same frame, mirror images, and rotations by quarter turns or any "
             "angle.",
             """
<p>These tools take the image <b>as displayed</b> (processing applied, every channel) and open the result in a <b>new
window</b> with the same channel and palette.</p>
<ul>
<li><m>Process ▸ Redimension</m>: <i>New rows / columns number</i>; <i>Keep aspect ratio</i> by number of points, by image
amplitude (square pixels) or disabled.  The frame stays; pixels are <b>interpolated</b> when enlarged and
<b>averaged</b> when reduced.  On a line map: other numbers of spectra and bias points; on a grid: other numbers of
points (each spectrum interpolated).</li>
<li><m>Process ▸ Mirror ▸ Horizontal mirror</m> (left ↔ right) and <m>Vertical mirror</m> (top ↔ bottom).</li>
<li><m>Process ▸ Rotate</m>: <b>+90°</b> (counter-clockwise), <b>−90°</b> (clockwise) and <b>180°</b> are exact (a quarter
turn turns the frame too); <b>Rotate by an angle</b> asks the direction and the angle (with a preview) and whether to keep
the <b>whole turned image</b> (more pixels, empty corners) or the <b>image's size</b> (corners cut) — and whether to
<b>fill the empty corners</b>: unticked (as at first), they have no data; ticked, with the <i>nearest edge value</i>, the
image <i>mirrored</i> at its edges, the image repeated (<i>periodic</i>) or its <i>mean value</i> — e.g. before a 2D FFT,
whose transform would show the sharp edges of empty corners.  Images with their own axes (e.g. bias against line) turn by
180° only; a line map turns by ±90° (its axes swap).</li>
<li><m>Process ▸ Rotate ▸ Symmetrize</m>: the image averaged over the operations of a <b>symmetry</b> — C2, C3, C4 or C6
rotations (by 180°, 120°, 90°, 60°), with or without mirrors (whose line is at the angle chosen from X), or a mirror alone
— about the <b>middle</b> of the image, or about the point <b>(0, 0)</b> of its axes when it is inside (a Fourier transform
made into an image: about k = 0).  A lattice, or its transform, made perfectly symmetric: noise and distortion averaged
out.  With a preview; the result in a new window.</li>
</ul>
<how>
<p><b>Data taken</b>: the image as displayed (every channel), <i>z</i><sub>i,j</sub>, <i>N</i> pixels along the axis
being changed.</p>
<p><b>Redimension</b>, along each axis in turn (X, then Y), from <i>N</i> to <i>N</i>′ pixels over the same frame:</p>
<ul>
<li><b>more pixels</b> (<i>N</i>′ &gt; <i>N</i>): the centre of new pixel <i>m</i> lies at <i>u</i> = (<i>m</i> + ½)·<i>N</i>/<i>N</i>′
− ½ in old pixels (kept between 0 and <i>N</i> − 1), and</li>
</ul>
<formula>z′<sub>m</sub> = (1 − t) z<sub>⌊u⌋</sub> + t z<sub>⌊u⌋+1</sub>, &nbsp;&nbsp; t = u − ⌊u⌋</formula>
<ul>
<li><b>fewer pixels</b>: new pixel <i>m</i> covers the old interval [<i>m</i>·<i>N</i>/<i>N</i>′, (<i>m</i> + 1)·<i>N</i>/<i>N</i>′],
and is the mean of the old pixels weighted by how much of each it covers (the old image taken as constant over each
pixel), so that no data are skipped:</li>
</ul>
<formula>z′<sub>m</sub> = ∫ z(u) du / ∫ 1 du &nbsp;&nbsp; over that interval and the pixels with data</formula>
<p><b>Mirror</b>: <i>z</i>′<sub>i,j</sub> = <i>z</i><sub>Nx−1−i, j</sub> (horizontal) or <i>z</i><sub>i, Ny−1−j</sub>
(vertical).  <b>±90°, 180°</b>: the pixels moved as whole pixels (e.g. +90°: <i>z</i>′ is <i>z</i> with its columns read as
lines), no interpolation.</p>
<p><b>Rotate by an angle</b> θ (counter-clockwise): the positions (<i>x</i>, <i>y</i>) of the new pixel centres, measured
from the centre of the frame (Y upwards, in lengths), are turned back by θ,</p>
<formula>x<sub>s</sub> = x cos θ + y sin θ, &nbsp;&nbsp; y<sub>s</sub> = −x sin θ + y cos θ</formula>
<p>and the new pixel takes the old image's value at (<i>x</i><sub>s</sub>, <i>y</i><sub>s</sub>), interpolated bilinearly (as
a profile: [[process.profile]]); outside the old image: no data — or, the corners filled, the value at the nearest point
of the edge (<i>nearest</i>), at the point mirrored back across the edge (<i>mirrored</i>), at the point a whole image
width or height away (<i>periodic</i>), or the image's mean.  The pixels keep their size Δ<i>x</i>, Δ<i>y</i>; <i>whole
turned image</i> takes the bounding box of the turned frame, <i>image's size</i> keeps <i>N</i><sub>x</sub> ×
<i>N</i><sub>y</sub>.</p>
<p><b>Symmetrize</b>: for each operation <i>R</i> of the symmetry (the rotations by 360°/<i>n</i>, and with mirrors each
rotation after the mirror about the chosen line), the image read at <i>R</i>(<i>x</i>, <i>y</i>) — positions from the
centre, in lengths, so that the angles are true on non-square pixels — bilinearly, and the values averaged:</p>
<formula>z′(x, y) = (1/m) Σ<sub>R</sub> z(R·(x, y)) &nbsp;&nbsp; over the m operations that land on the image</formula>
<p>(where an operation lands outside the image or on no data, the others only).</p>
<p><b>Result</b>: a new image in the same unit and channel.</p>
</how>
<tip>Rotate a lattice so that a row of atoms is horizontal before drawing profiles along it; measure the angle first in
the 2D FFT ([[process.fft]] ▸ Measure).</tip>
""",
             where=("Process ▸ Redimension", "Process ▸ Mirror ▸ Horizontal mirror", "Process ▸ Mirror ▸ Vertical mirror",
                    "Process ▸ Rotate ▸ Rotate +90° (counter-clockwise)", "Process ▸ Rotate ▸ Rotate −90° (clockwise)",
                    "Process ▸ Rotate ▸ Rotate 180°", "Process ▸ Rotate ▸ Rotate by an angle",
                    "Process ▸ Rotate ▸ Symmetrize"),
             code=("yispm/processing/geometry.py", "yispm/gui/image_transforms.py")),
        page("process.distortion", "Distortion corrections",
             "Correct the global distortions of an image: drift along the scan, an affine or perspective distortion, a "
             "polynomial one, a curved feature straightened, a rotation, a displacement field.",
             """
<p><m>Process ▸ Distortion</m> (on the Image tool bar: one button with a list, Drift compensation on it) holds seven
corrections.  Each window shows the image (the channel shown, as processed) with what the correction uses drawn on it, the
corrected image beside it and the settings; <i>Create window</i> opens the corrected image in a new window — <b>every
channel</b> corrected the same way, the window itself unchanged (as [[process.geometry]]).  Common settings: <i>Outside the
image</i> — places outside the measured image get no data, the nearest edge value, or the image mirrored at its edges —
and <i>Interpolation</i> (linear or cubic).  Each window's <i>Help</i> summarises its use.  Images with their own axes (X and
Y different quantities, e.g. Bias against Line) have no plane to correct.</p>
<ul>
<li><m>Drift Compensation</m>: the drift along the fast scan axis found from the scan lines, shown as a graph (as measured
and smoothed); <i>Search range</i>, <i>Largest shift</i>, <i>Match needed</i>, <i>Smoothing</i> (polynomial degree),
<i>Keep a steady drift</i> (its straight-line part, the image's skew, not corrected).</li>
<li><m>Affine Correction</m>: the lattice vectors a₁, a₂ measured on the image (red and blue arrows; from its two strongest
Bragg peaks — <i>Find from the FFT</i> — or typed) brought onto the lattice wanted: square, hexagonal or typed (lengths
and angle), its constant and direction; <i>Keep the area</i> corrects the shape only.</li>
<li><m>Perspective Correction</m>: drag four corners (the orange one becomes the top left) onto what should be a
rectangle; the size of the result from the corners or typed.</li>
<li><m>Polynomial Distortion</m>: the coefficients of two polynomials (terms up to the third degree) giving where each
pixel is read; <i>Reset</i> for none.</li>
<li><m>Straighten Path</m>: click points along a curved feature (drag to move, right-click to remove; <i>Closed path</i>,
<i>Reverse</i>, <i>Clear</i>), its band of <i>Thickness</i> straightened.</li>
<li><m>Unrotate</m>: the rotation that brings the image's main directions onto the axes, for a symmetry of 2, 3, 4 or 6,
or the one the image shows most (<i>Automatic</i>); the whole turned image or its size.</li>
<li><m>Displacement Field</m>: the content moved by a random field (along the scan lines or two-dimensional;
<i>Amplitude</i>, <i>Lateral scale</i>, <i>Seed</i>), torn scan lines (<i>Density</i>), or the X and Y displacement of two
other images of the same size (in pixels, or lengths) × a <i>Factor</i> (−1 undoes a displacement measured).</li>
</ul>
<how>
<p><b>Data taken</b>: the image of each channel as processed, <i>z</i>(row, col); every correction is a map from each
pixel of the result to a place (fractional pixels) of the measured image, read by linear or cubic interpolation (a place next
to a pixel without data has none; outside the image: as chosen).  Below, <i>x</i>, <i>y</i> are physical coordinates
from the image's centre (y upwards) and p<sub>x</sub>, p<sub>y</sub> the pixel sizes.</p>
<p><b>Drift</b>: each line normalised (mean 0, RMS 1).  For every line <i>i</i> and <i>k</i> = 1 … <i>Search range</i>, the
correlation of line <i>i</i> with line <i>i</i> + <i>k</i> shifted by <i>s</i> (FFT, |<i>s</i>| ≤ <i>Largest shift</i>) gives the
shift s<sub>ik</sub> of its peak — of the peaks within 5 % of the best, the one nearest 0 (a lattice matches one period away
too), refined by a parabola — and its correlation c<sub>ik</sub>.  The drift t<sub>i</sub> of every line is the weighted
least-squares solution of all the pairs at once:</p>
<formula>minimise Σ w<sub>ik</sub> (t<sub>i+k</sub> − t<sub>i</sub> − s<sub>ik</sub>)², &nbsp; w<sub>ik</sub> = max(c<sub>ik</sub> − m, 0)
(m = Match needed), &nbsp; Σ t<sub>i</sub> = 0</formula>
<p>then smoothed by a least-squares polynomial of the chosen degree in the line number (its straight-line part removed
when the steady drift is kept).  The result: line <i>i</i> read at col + t<sub>i</sub>.</p>
<p><b>Affine</b>: two Bragg peaks give the wave vectors b₁, b₂; the lattice vectors a<sub>i</sub> solve a<sub>i</sub>·b<sub>j</sub>
= 2π δ<sub>ij</sub> (the one nearest the X axis first, the second counter-clockwise from it).  The lattice wanted: a₁′ = a
(cos φ, sin φ), a₂′ = b (cos(φ + γ), sin(φ + γ)) — square b = a, γ = 90°; hexagonal b = a, γ = 60° or 120° as measured; φ the
measured direction of a₁ unless given.</p>
<formula>M = [a₁′ a₂′] · [a₁ a₂]<sup>−1</sup> &nbsp; (Keep the area: M / √|det M|); &nbsp; result(<b>p</b>) = image(M<sup>−1</sup>
<b>p</b>)</formula>
<p><b>Perspective</b>: the projective map H (3 × 3, H₃₃ = 1) taking the corners of the result's rectangle to the four corners
dragged, from the 8 linear equations u = (h₁₁x + h₁₂y + h₁₃)/(h₃₁x + h₃₂y + 1), v = (h₂₁x + h₂₂y + h₂₃)/(h₃₁x + h₃₂y + 1) of the
four pairs; each pixel of the result read at H(col, row).  The size from the corners: the mean lengths of opposite
sides.</p>
<p><b>Polynomial</b>: with u, v ∈ [−1, 1] across the image (u to the right, v upwards), each pixel of the result read at</p>
<formula>u′ = Σ a<sub>ij</sub> u<sup>i</sup> v<sup>j</sup>, &nbsp; v′ = Σ b<sub>ij</sub> u<sup>i</sup> v<sup>j</sup>, &nbsp; i + j ≤ 3
&nbsp; (no distortion: a₁₀ = b₀₁ = 1, the others 0)</formula>
<p><b>Straighten path</b>: a cubic spline <b>r</b>(s) through the points in the distance along their polygon (periodic for a
closed path), resampled one pixel apart along its own length; at each place the unit tangent <b>t</b> and the normal
<b>n</b> (to its left); the result's column <i>j</i>, row <i>i</i> is read at <b>r</b>(s<sub>j</sub>) + (½(T − 1) − i) <b>n</b>,
T the thickness.</p>
<p><b>Unrotate</b>: from the Fourier transform F(<b>k</b>) of the image (its plane subtracted, Hann window), each wave vector
at the angle θ weighs w = |<b>k</b>|²|F(<b>k</b>)|² — the energy of the slopes along it (exact derivatives).  For an m-fold
symmetry</p>
<formula>c<sub>m</sub> = Σ w e<sup>i m θ</sup> / Σ w, &nbsp; φ = arg(c<sub>m</sub>)/m, &nbsp; rotation = −φ reduced to (−P/2, P/2],
&nbsp; P = 90° (m = 2, 4) or 60° (m = 3, 6)</formula>
<p>and the symmetry shown most is the largest |c<sub>m</sub>| (the strength, 0 … 1).  The image is then turned as by
[[process.geometry]] ▸ Rotate by an angle.</p>
<p><b>Displacement field</b>: result(<b>r</b>) = image(<b>r</b> − <b>u</b>(<b>r</b>)).  Random: white noise smoothed by a
Gaussian of σ = <i>Lateral scale</i> (along the lines only, or in both directions, periodic), scaled to RMS
<i>Amplitude</i>; torn lines: along each line, jumps at random pixels (probability <i>Density</i>) of a Gaussian random size
(RMS <i>Amplitude</i>), summed to the end of the line; images: their values × <i>Factor</i> (lengths divided by the pixel
size).</p>
</how>
<note>The drift is found by comparing neighbouring lines: structure tilted by itself (a lattice at an angle, diagonal
features) looks like drift too.  Keep the smoothing strong or keep the steady drift, and check the corrected image.</note>
""",
             where=("Process ▸ Distortion ▸ Drift Compensation", "Process ▸ Distortion ▸ Affine Correction",
                    "Process ▸ Distortion ▸ Perspective Correction", "Process ▸ Distortion ▸ Polynomial Distortion",
                    "Process ▸ Distortion ▸ Straighten Path", "Process ▸ Distortion ▸ Unrotate",
                    "Process ▸ Distortion ▸ Displacement Field"),
             code=("yispm/processing/distortion.py", "yispm/gui/distortion_tools.py"),
             see=("process.geometry", "advanced.lawler-fujita")),
        page("process.merge", "Merge images",
             "Add, multiply or divide images pixel by pixel, each with its factor.",
             """
<p><m>Process ▸ Merge</m> combines images: <i>Image k Factor</i> for each, the <i>Operation</i> — Addition, Multiplication
or Division (from left to right) — and <i>Choose image</i> for each place.  <i>Apply</i> shows the MERGED image,
<i>Create window</i> under it opens it in a new window (the Merge window stays open for another merge); <i>OK</i> opens
the merged image and closes.  <b>Number of images</b> sets how many (3 at first, up to 12).</p>
<how>
<p><b>Data taken</b>: images 1 … <i>K</i> as displayed, <i>z</i><sup>(1)</sup> … <i>z</i><sup>(K)</sup>, in the channel
shown; images with other numbers of pixels are first redimensioned to those of image 1 ([[process.geometry]]).</p>
<p><b>Computation</b>, pixel by pixel, from left to right with the one operation ∘ (+, × or ÷) chosen:</p>
<formula>R<sub>1</sub> = f<sub>1</sub> z<sup>(1)</sup>, &nbsp;&nbsp; R<sub>m</sub> = R<sub>m−1</sub> ∘ (f<sub>m</sub>
z<sup>(m)</sup>), &nbsp; m = 2 … K</formula>
<p>e.g. for Addition <i>R</i> = Σ<sub>m</sub> <i>f</i><sub>m</sub><i>z</i><sup>(m)</sup>, for Division <i>R</i> =
<i>f</i><sub>1</sub><i>z</i><sup>(1)</sup> / (<i>f</i><sub>2</sub><i>z</i><sup>(2)</sup>) / (<i>f</i><sub>3</sub><i>z</i><sup>(3)</sup>)
…; a division by 0 gives no data.</p>
<p><b>Result</b>: the unit is the first image's for an addition, the products and ratios of the units otherwise (m·A,
m², A/V, none for A/A).</p>
</how>
<example title="The difference of two scans">
<p>Image 1 factor 1, image 2 factor −1, Addition: the forward minus the backward scan shows where the tip changed, or
two scans of the same area show what moved.  Align them first if they drifted ([[analysis.correlation]] ▸ Cross
Correlation gives the shift).</p>
</example>
""",
             where=("Process ▸ Merge",),
             code=("yispm/processing/geometry.py (merge, merged_unit)", "yispm/gui/image_transforms.py (MergeDialog)")),
        page("process.average-images", "Average images",
             "Average several images of the same area pixel by pixel to lower the noise — aligned against drift.",
             """
<p><m>Process ▸ Average Image</m> shows the image windows as tiles: click the images to average (at least two).  The
first one chosen is the reference — the frame of the result, and what the others are aligned on —: once it is chosen,
only the images with the <b>same number of pixels, the same frame size and the same unit</b> can be chosen; the others
are greyed, and their tool tip says why.  <i>Select all</i> chooses every image that can be.  <i>Method</i>:
<b>Mean</b> or <b>Median</b>; <b>Align on the first image (drift)</b>; <b>Match the offsets</b>; <b>Only the area common
to all images</b>.  The picture previews the average; beside it, the noise of one image and the noise the average should
have, the drift found and how much of the image is not covered by every image.  OK opens the average in a new window
"… (average of N images)", its processing bar and notes telling how it was made.  Each image is taken as shown (its
processing applied): level them first (Plane, Flatten), and remove their line jumps ([[process.remove-lines]] ▸ Auto
Remove Lines, also on several images at once).</p>
<how>
<p><b>Data taken</b>: the <i>K</i> images chosen, as displayed, <i>z</i><sup>(1)</sup> … <i>z</i><sup>(K)</sup> (image 1 the
reference), all with the same pixels.</p>
<p><b>1. Align</b> (optional).  Each image is plane-subtracted, its mean set to 0 and multiplied by a Hann window
<i>w</i>(<i>s</i>) = sin²(π<i>s</i>) along X and Y; the shift <b>d</b> of image <i>m</i> from image 1 is the position of
the maximum of their cross-correlation,</p>
<formula>C(<b>d</b>) = FFT<sup>−1</sup>[ F<sub>m</sub> · F<sub>1</sub>* ](<b>d</b>)</formula>
<p>refined to a fraction of a pixel by a parabola through the maximum and its neighbours along each axis.  Image
<i>m</i>'s window is then moved by the shift found and the shift found again, until it changes by less than 0.005 pixel
(8 times at most), so that both windows cover the same part of the surface.  The image is moved back by it,
<i>z</i><sup>(m)</sup>′(<b>r</b>) = <i>z</i><sup>(m)</sup>(<b>r</b> + <b>d</b>), interpolated bilinearly; pixels moved in from
outside the frame have no data.</p>
<p><b>2. Match the offsets</b> (optional): <i>o</i><sub>m</sub> = med<sub>i,j</sub> (<i>z</i><sup>(m)</sup> −
<i>z</i><sup>(1)</sup>) is subtracted from image <i>m</i>.</p>
<p><b>3. Average</b>, pixel by pixel over the <i>n</i><sub>i,j</sub> images with data there:</p>
<formula>Mean: z̄<sub>i,j</sub> = (1/n<sub>i,j</sub>) Σ<sub>m</sub> z<sup>(m)</sup><sub>i,j</sub> &nbsp;&nbsp;&nbsp; Median:
z̄<sub>i,j</sub> = med<sub>m</sub> z<sup>(m)</sup><sub>i,j</sub></formula>
<p><i>Only the area common to all images</i>: pixels with <i>n</i><sub>i,j</sub> &lt; <i>K</i> are left without data.</p>
<p><b>Noise</b>: from the <i>M</i> independent images (copies, with identical values, count once), the residuals
<i>e</i> = <i>z</i><sup>(m)</sup><sub>i,j</sub> − (mean of the <i>M</i> images)<sub>i,j</sub> over all pixels give</p>
<formula>σ<sub>1</sub> = 1.4826 · med |e − med e| · √(M/(M − 1)), &nbsp;&nbsp; σ<sub>avg</sub> = σ<sub>1</sub> · √(Σ
c<sub>m</sub>²) / Σ c<sub>m</sub></formula>
<p>with <i>c</i><sub>m</sub> the number of copies of independent image <i>m</i> (all 1: σ<sub>avg</sub> =
σ<sub>1</sub>/√<i>M</i> — 4 images, half the noise); × 1.2533 for the median, a little noisier but immune to a spike, a
scar or a tip change in one image.  A σ<sub>1</sub> much larger than the noise you expect says the images do not match:
align them, or match their offsets.</p>
<p><b>Result</b>: the average in the unit of the images, in the reference's frame.</p>
</how>
<note>Averaging lowers the noise only for <b>independent</b> measurements: the noise must differ from image to image.
Copies of one scan — duplicated windows showing the same data — hold the same noise in every pixel, so their average is
that same image, whatever their number.  The window finds such copies (the same values): their tiles' tool tips say so,
the text beside the picture warns, and copies only are not averaged.  Copies among independent images add nothing (only
the independent ones count for the noise; a copied scan just weighs more).</note>
<tip>Consecutive scans of the same area at the same settings are the images to average; forward and backward scans
too (a duplicated window switched to the other channel).</tip>
""",
             where=("Process ▸ Average Image",),
             code=("yispm/processing/averaging.py", "yispm/gui/average_images.py (AverageImagesDialog, "
                   "averaged_image)")),
        page("process.recalibrate", "Recalibrate images",
             "New X, Y and Z values (× factor + offset, another unit), for one image or several at once.",
             """
<p><m>Process ▸ Recalibrate ▸ Recalibrate an Image</m> — X Axis / Y Axis / Z Axis tabs, each <b>Source × Factor + Offset =
Destination</b>: type the factor and offset, or the new amplitude and its unit, or the new ends (Left / Right, Bottom /
Top, Minimum / Maximum); the other numbers follow.</p>
<ul>
<li>An X or Y offset moves the image's edges (its axes then start there); a negative factor mirrors it; X and Y in
different units make an image with its own axes.  <i>Square Pixels</i> keeps the Y amplitude in step with X.</li>
<li><i>Z value</i>: Relative (the values as shown with relative Z) or Absolute.  Z changes the channels in the unit of
the one shown.  A destination in another prefix (e.g. nm for heights shown in pm, × 0.001) gives the new window's colour
bar that unit (the values are kept in SI).</li>
<li>The result opens in a new window "… (recalibrated)".</li>
</ul>
<p><m>Process ▸ Recalibrate ▸ Recalibrate Multiple Images</m>: choose the images, then recalibrate them all the same way —
one new window each.</p>
<how>
<p><b>Data taken</b>: the image as displayed (every channel) and its frame — left and right edges
<i>x</i><sub>L</sub>, <i>x</i><sub>R</sub>, bottom and top <i>y</i><sub>B</sub>, <i>y</i><sub>T</sub>.</p>
<p><b>Computation</b>: each axis is mapped linearly, destination = source × factor + offset:</p>
<formula>x′ = f<sub>x</sub> x + o<sub>x</sub>, &nbsp;&nbsp; y′ = f<sub>y</sub> y + o<sub>y</sub>, &nbsp;&nbsp; z′ = f<sub>z</sub> (z −
z<sub>rel</sub>) + o<sub>z</sub></formula>
<p>X and Y are applied to the edges of the frame (the new pixel size is |<i>f</i><sub>x</sub>|Δ<i>x</i>, |<i>f</i><sub>y</sub>|Δ<i>y</i>);
a negative factor mirrors the image.  Typing the new amplitude <i>A</i>′ gives <i>f</i> = <i>A</i>′/<i>A</i>; typing the new
ends gives <i>f</i> = (<i>b</i>′ − <i>a</i>′)/(<i>b</i> − <i>a</i>) and <i>o</i> = <i>a</i>′ − <i>f a</i>.  <i>Square Pixels</i>
sets <i>f</i><sub>y</sub> = <i>f</i><sub>x</sub>.  Z applies to the channels in the unit of the one shown;
<i>z</i><sub>rel</sub> is the offset of relative Z (the minimum, centre or maximum shown as 0) with <i>Z value</i> =
Relative, and 0 with Absolute.</p>
<p><b>Result</b>: a new image with the new frame and values (stored in SI units; another prefix chosen only changes the
unit the colour bar uses).</p>
</how>
<example title="A scanner calibrated 4 % too small">
<p>X Axis factor 1.04, <i>Square Pixels</i> on (Y follows): every length of the new image is 4 % larger.  For a
calibration from the atomic lattice itself, see [[advanced.lawler-fujita]] (ideal lattice).</p>
</example>
""",
             where=("Process ▸ Recalibrate ▸ Recalibrate an Image", "Process ▸ Recalibrate ▸ Recalibrate Multiple Images"),
             code=("yispm/gui/image_transforms.py (ImageRecalibrateDialog, recalibrated_image)",)),
    ])
