# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Image analysis — data readout and measure data, extremes, roughness, flooding, grains, terraces,
curvature, correlation, image to curve."""

from .markup import page

CHAPTER = page(
    "analysis", "Image analysis",
    "Numbers from images: values under the mouse and between two points, extremes, roughness, holes and hills, "
    "grains, terraces and step heights, curvature, correlations.",
    """
<p>These tools measure an image rather than change it (Terraces &amp; Step Height can also level it).  They take the
image <b>as displayed</b>: level it first (a tilt makes every statistic wrong), and remember that relative Z
([[start.concepts]]) only moves the zero of the heights.</p>
""",
    children=[
        page("analysis.readout", "Data readout and measure data",
             "The values of the data point under the mouse, and of two points dragged on a map with their differences, "
             "distance or slope — on any map.",
             """
<p>Two tools of the Image tool bar that work on <b>any map</b>: an image (topography, current, dI/dV…), the map of a line or
grid spectroscopy, a gate map ([[advanced.gate]]), a QPI or gate imaging stack and its dispersion.</p>
<ul>
<li><m>Process ▸ Data Readout</m> (a map with a cross and a box of values): move the mouse over a map — a <b>cross</b> on the
data point under it and, beside it, its <b>X, Y and value</b> (a gate map: the bias, the gate voltage of the spectrum — not
the place of its row when the gate voltages are unevenly spaced — and the second gate axis).  On every map of the window;
when it is turned on, the mouse pointer goes onto the middle of the map (as for Zoom and Profile; an image shown in 3D
returns to its top view); the button again or <k>Esc</k> ends (as for Zoom and Profile; with Zoom on too, <k>Esc</k> ends the
zoom first).  It is kept with the window (copies, sessions, windows made of it).</li>
<li><m>Process ▸ Measure Data</m> (two numbered points): two points <b>1</b> and <b>2</b> to drag on the map clicked last, each
held on a data point when let go.  The window's bottom line gives their values, the differences <b>ΔX, ΔY and Δvalue</b>
and — X and Y in one unit (an image's frame, q-space) — the <b>distance</b> between them and its direction; else the
<b>slope ΔY/ΔX</b> (a gate map: <b>ΔBias/ΔGate</b>, a lever arm, whichever axis each is along).  It shares the bottom line
with the curve tools' Measure and Measure two points: one at a time; the button again ends.</li>
</ul>
<how>
<p><b>Data taken</b>: the map as displayed (processing, channel and relative Z included).  The mouse position is
snapped to the data point (pixel) under it — no interpolation: the value read is the stored value
<i>z</i><sub>i,j</sub> of that pixel, and X, Y are the axis values of the pixel's <b>centre</b>.</p>
<p><b>Measure data</b>, with points 1 = (<i>x</i><sub>1</sub>, <i>y</i><sub>1</sub>, <i>z</i><sub>1</sub>) and 2 =
(<i>x</i><sub>2</sub>, <i>y</i><sub>2</sub>, <i>z</i><sub>2</sub>):</p>
<formula>ΔX = x<sub>2</sub> − x<sub>1</sub>, &nbsp; ΔY = y<sub>2</sub> − y<sub>1</sub>, &nbsp; Δvalue = z<sub>2</sub> −
z<sub>1</sub></formula>
<formula>X, Y in one unit: d = √(ΔX² + ΔY²), &nbsp; angle = atan2(ΔY, ΔX) &nbsp;&nbsp;&nbsp; otherwise: slope = ΔY / ΔX</formula>
<p>(the angle in degrees, counter-clockwise from +X; on a gate map the slope is ΔBias/ΔGate).</p>
</how>
""",
             where=("Process ▸ Data Readout", "Process ▸ Measure Data"),
             code=("yispm/gui/map_tools.py", "yispm/gui/data_windows.py (map_sample)")),
        page("analysis.lattice", "Lattice",
             "An artificial lattice over the image — hexagonal, square, rectangular, honeycomb… — dragged, resized and "
             "turned on it, to compare its atoms with a lattice.",
             """
<p><m>Process ▸ Lattice</m> (a hexagon of green circles) draws an artificial 2D lattice over the
image of the active window (an image or a movie) and opens the <b>Lattice</b> window to set it.  The first time, a
hexagonal lattice appears at the centre of the image.</p>
<ul>
<li><b>Type</b>: <i>Hexagonal</i> (triangular), <i>Square</i>, <i>Rectangular</i>, <i>Centred rectangular</i>,
<i>Oblique</i> (two vectors of your own: any 2D lattice), <i>Honeycomb</i> (graphene, h-BN: two sites per cell) or
<i>Kagome</i> (three).  <b>Material</b> sets the type and the lattice constant of a surface at once — Au(111), Ag(111),
Cu(111), Pt(111), Si(111)-(1×1) and (7×7), graphite (its β sites), graphene, h-BN, MoS₂, WSe₂, NbSe₂, Bi₂Se₃,
Bi₂Te₃, Cu(100), NaCl(100), Si(100)-(2×1) — on an image whose X and Y are lengths.</li>
<li><b>a</b> (|V1|, the lattice constant), <b>b</b> (|V2|: rectangular, centred rectangular, oblique), the <b>angle
V1–V2</b> (oblique), the <b>rotation</b> (the direction of V1, counter-clockwise from +X) and the <b>centre</b> (a
site).  <i>Centre on image</i> puts it back in the middle.</li>
<li><b>On the image</b>, while the Lattice window is open: drag the lattice by any of its circles, dots or lines (a
drag elsewhere moves the view as usual); the <b>white</b> handle moves it, the <b>red</b> one (the tip of V1) sets
the lattice constant and turns the lattice, the <b>blue</b> one (the tip of V2) sets the second vector — its length
(rectangular), its length and direction (oblique), or, for the lattices of equal sides, the lattice as the red one
does.  <k>Alt</k> + arrow keys move the lattice by a pixel of the image (<k>Alt</k>+<k>Shift</k>: ten).</li>
<li><b>Find</b>: <i>Maximum</i> or <i>Minimum</i> — a handle let go, or the lattice dropped, is held
on the highest or lowest point of the image within the distance chosen (e.g. on an atom), to a fraction of a pixel.
Put the centre on one atom and the red and blue handles on two others: the lattice then follows the image's
atoms.</li>
<li><b>Draw</b>: the sites from the centre along each vector or the <i>whole image</i>; circles
(their diameter in % of the nearest-neighbour distance: 100 % touching), dots, lines (the net of V1 and V2, a
hexagonal lattice's triangles; honeycomb and kagome: the bonds), the unit cell, the vectors, the <i>Bragg rows</i> (a
lattice made by Snap lattice: see the tip below); the colour and the width of the lines; <i>Show</i> hides a lattice
without removing it.</li>
<li><b>Several lattices</b> on one image (<i>Add</i>; e.g. a substrate and its overlayer, a moiré), each in its
colour; <i>Remove</i> takes the one chosen off.</li>
</ul>
<p>The bottom of the window gives the nearest-neighbour distance, the area of the unit cell and the density of sites.
Closing the window keeps the lattices on the image, without their handles; Lattice again opens them.  They are kept
with the window (sessions, copies of the window — on the same frame: not on a zoom or another calibration of the
image) and drawn in its copies and saved pictures (Edit ▸ Copy, Copy Enhanced Metafile, Save As), as its scale bar
and texts; their handles are not.  Correcting the image's distortion with the lattice is not done (yet).</p>
<tip>A lattice measured on the image itself: in the [[process.fft|2D FFT]] window choose <i>Snap lattice</i> and draw
around two or three Bragg peaks — the window it opens has the lattice of those peaks, its constant and rotation
measured, ready to be moved here onto the atoms.  Such a lattice keeps its Bragg peaks: <b>Bragg rows</b> draws the
rows of atoms of each in the colour of its circle on the FFT (perpendicular to the peak, its period λ apart), and the
window lists each colour with its λ; the rows follow the lattice when it is moved, resized or turned.</tip>
<how>
<p>With V1 = a (cos θ, sin θ) and V2 = b (cos(θ + γ), sin(θ + γ)) — b = a and γ = 60° (hexagonal, honeycomb, kagome)
or 90° (square), γ = 90° (rectangular, centred rectangular) —, the sites are</p>
<formula>r = C + (i + u) V1 + (j + v) V2</formula>
<p>for the cells i, j and the sites (u, v) of a cell: (0, 0); centred rectangular also (½, ½); honeycomb (0, 0) and
(⅓, ⅓); kagome (0, 0), (½, 0) and (0, ½).  The nearest-neighbour distance is a (hexagonal, square), a/√3
(honeycomb), a/2 (kagome); the density is the sites of a cell over |V1 × V2|.  <b>Bragg rows</b>: a peak kept as
(h, k) is the wave vector <b>k</b> = h V1* + k V2* (V<sub>i</sub>* · V<sub>j</sub> = 1 if i = j, else 0), its rows the
lines <b>k</b> · (r − C) = n for every whole n, 1/|<b>k</b>| apart.  <b>Find</b>: the highest (lowest) data
point within the distance chosen, then a parabola through it and its two neighbours along the rows and along the
columns gives the place of the top to a fraction of a pixel.</p>
</how>
""",
             where=("Process ▸ Lattice",),
             code=("yispm/gui/lattice.py",)),
        page("analysis.extremes", "Find maximum and minimum",
             "The highest and lowest value inside an area you drag, and where they are.",
             """
<p><m>Process ▸ Find Maximum and Minimum</m> (a green ▲ and a red ▼): drag an area over the image — its <b>highest</b>
(green ▲) and <b>lowest</b> (red ▼) values are marked, and given in the status bar with where they are and their
difference.  Drag another area to measure again; <k>Esc</k>, a right click or the button again ends.</p>
<how>
<p><b>Data taken</b>: the image as displayed, the pixels <i>A</i> whose centres lie inside the area dragged (pixels
without data left out).</p>
<p><b>Computation</b>: an exact search, no interpolation or fit:</p>
<formula>z<sub>max</sub> = max<sub>(i,j) ∈ A</sub> z<sub>i,j</sub>, &nbsp;&nbsp; z<sub>min</sub> = min<sub>(i,j) ∈ A</sub>
z<sub>i,j</sub>, &nbsp;&nbsp; difference = z<sub>max</sub> − z<sub>min</sub></formula>
<p><b>Result</b>: the two values, the X, Y of the centres of their pixels and the difference, in the image's unit.</p>
</how>
<example title="The height of an adatom">
<p>Drag an area around the adatom and a bit of the flat surface: the difference between the maximum and the minimum is
its apparent height (on a levelled image).</p>
</example>
""",
             where=("Process ▸ Find Maximum and Minimum",),
             code=("yispm/processing/analysis.py (extremes)", "yispm/gui/main_window.py (toggle_extremes)")),
        page("analysis.roughness", "Roughness analysis",
             "RMS roughness, average roughness, skewness, kurtosis, the surface area and the height histogram.",
             """
<p><m>Process ▸ Roughness Analysis</m> (a green mountain) gives the statistics of the heights as shown: RMS roughness,
minimum, maximum, peak to peak, roughness average (Ra), average height, skewness, kurtosis, plane offset, the
<i>ironed surface</i> (the surface's own area), and the <b>histogram</b> in <i>Number of intervals</i>.  <i>Height
units</i>; <i>Limits</i>: Auto or Customize (only the heights between Min and Max); <i>Copy to clipboard</i> (the numbers
and the histogram); <i>Apply</i>.</p>
<how>
<p><b>Data taken</b>: the heights <i>z</i><sub>i,j</sub> of the image as displayed, the <i>N</i> pixels with data (with
<i>Limits ▸ Customize</i>: only those with Min ≤ <i>z</i> ≤ Max).  With <i>z̄</i> = (1/<i>N</i>) Σ <i>z</i> their mean
(<i>Average height</i>):</p>
<table cellspacing="0" cellpadding="3">
<tr><td><b>RMS roughness</b> (Rq)</td><td>√( (1/N) Σ (z − z̄)² ) — the standard deviation of the heights</td></tr>
<tr><td><b>Roughness average</b> (Ra)</td><td>(1/N) Σ |z − z̄|</td></tr>
<tr><td><b>Skewness</b></td><td>(1/N) Σ (z − z̄)³ / Rq³ — &gt; 0: a few high peaks; &lt; 0: a few deep holes</td></tr>
<tr><td><b>Kurtosis</b></td><td>(1/N) Σ (z − z̄)⁴ / Rq⁴ — 3 for a normal (Gaussian) distribution; larger: sharp peaks or
holes</td></tr>
<tr><td><b>Minimum, maximum, peak to peak</b></td><td>min <i>z</i>, max <i>z</i>, max − min</td></tr>
<tr><td><b>Histogram</b></td><td>the number of heights in each of the <i>Number of intervals</i> equal bins between the
limits (lowest and highest height for Auto)</td></tr>
</table>
<p><b>Ironed surface</b> (heights in a length unit only): each cell of four neighbouring pixel centres is cut into two
triangles whose areas are half the cross products of their edges,</p>
<formula>A<sub>△</sub> = ½ √( (Δz<sub>x</sub>·Δy)² + (Δz<sub>y</sub>·Δx)² + (Δx·Δy)² )</formula>
<p>with Δ<i>z</i><sub>x</sub>, Δ<i>z</i><sub>y</sub> the height differences along the triangle's X and Y edges (first
triangle: <i>z</i><sub>i+1,j</sub> − <i>z</i><sub>i,j</sub> and <i>z</i><sub>i,j+1</sub> − <i>z</i><sub>i,j</sub>; second:
from the opposite corner).  The sum over the cells (cells with a pixel without data replaced by the mean cell) is scaled
from the (<i>N</i><sub>x</sub> − 1)(<i>N</i><sub>y</sub> − 1) cells to the whole frame, × <i>N</i><sub>x</sub><i>N</i><sub>y</sub>
/ ((<i>N</i><sub>x</sub> − 1)(<i>N</i><sub>y</sub> − 1)), and compared with the projected area
<i>N</i><sub>x</sub><i>N</i><sub>y</sub>Δ<i>x</i>Δ<i>y</i>.</p>
</how>
<note>Roughness depends on the scan size and the number of pixels (a surface is rougher at large scales and the
resolution limits what is seen).  Compare images of the same size and pixels; for the scale dependence, use the power
spectral density ([[process.fft]]).</note>
""",
             where=("Process ▸ Roughness Analysis",),
             code=("yispm/processing/analysis.py (roughness, surface_area)",
                   "yispm/gui/analysis_tools.py (RoughnessDialog)")),
        page("analysis.flooding", "Flooding",
             "The holes, hills or height intervals of an image: their number, areas, volumes, perimeters, histograms "
             "and fractal dimension.",
             """
<p><m>Process ▸ Flooding</m> (black dots; the window stays open) floods the heights as shown up to <i>Max. Height</i>:</p>
<ul>
<li><i>Find Holes</i>: the regions below it; <i>Find Hills</i>: above it; <i>Find Intervals</i>: between <i>Min. Height</i>
and <i>Max. Height</i>.</li>
<li><i>Min. Size</i> (one pixel at first), <i>Ignore borders</i> (regions touching the edge left out), <i>Include hills in
holes</i> (what a region encloses belongs to it), <i>View centers</i>, <i>View perimeters</i>.</li>
<li><i>Apply</i> fills the <i>Flooded</i> picture and the <i>Info</i>: the number of regions, the first-neighbours distance
(between centres), their area, volume and perimeter, the area / perimeter ratio and the bearing ratio (the share of the
image covered).</li>
<li><i>Volume / Perimeter / Maximum Height / Average Height / Area Histogram</i> and <i>Fractal Analysis</i> open as
curves; <i>Copy Data to Clipboard</i> / <i>Show All Holes</i> give the table; <i>Create Center Map</i> an image of their
centres; <i>Create Window</i> the flooded image.</li>
</ul>
<how>
<p><b>Data taken</b>: the heights <i>z</i><sub>i,j</sub> of the image as displayed and the level <i>L</i> = <i>Max.
Height</i> (and <i>L</i><sub>0</sub> = <i>Min. Height</i> for intervals).</p>
<p><b>Marking</b> and the <b>depth</b> <i>d</i> of each pixel marked:</p>
<formula>holes: z &lt; L, d = L − z; &nbsp;&nbsp; hills: z &gt; L, d = z − L; &nbsp;&nbsp; intervals: L<sub>0</sub> ≤ z ≤ L,
d = z − L<sub>0</sub></formula>
<p>The marked pixels are grouped into <b>connected regions</b> (neighbours along X and Y).  <i>Include hills in holes</i>
adds the unmarked parts a region encloses (not touching the image's edge).  Regions with area &lt; <i>Min. Size</i> are
left out, and with <i>Ignore borders</i> those touching the edge.</p>
<p><b>Each region R</b> (<i>n</i><sub>R</sub> pixels, pixel area <i>a</i> = Δ<i>x</i>Δ<i>y</i>):</p>
<formula>area A = n<sub>R</sub> · a, &nbsp;&nbsp; volume V = a · Σ<sub>R</sub> d, &nbsp;&nbsp; maximum height = max<sub>R</sub>
d, &nbsp;&nbsp; average height = V / A</formula>
<formula>centre = ( (1/n<sub>R</sub>) Σ<sub>R</sub> x<sub>i</sub>, &nbsp; (1/n<sub>R</sub>) Σ<sub>R</sub> y<sub>j</sub> )</formula>
<p><b>Perimeter</b> P: the number of pixel edges between the region and the rest, those across X counted Δ<i>y</i> long
and those across Y Δ<i>x</i> long.  <b>First-neighbours distance</b>: the mean over the regions of the distance from its
centre to the nearest other centre.  <b>Bearing ratio</b>: Σ <i>A</i> / (image area).</p>
<p><b>Fractal analysis</b>: the straight line log₁₀ <i>P</i> = <i>c</i> + <i>s</i> log₁₀ <i>A</i> fitted by least squares
to the regions of more than 2 pixels; from <i>P</i> ∝ <i>A</i><sup>D/2</sup>, the fractal dimension is <i>D</i> = 2<i>s</i>
(1 for smooth outlines, towards 2 for very ragged ones).</p>
</how>
""",
             where=("Process ▸ Flooding",),
             code=("yispm/processing/analysis.py (flood, label_regions)", "yispm/gui/analysis_tools.py (FloodingDialog)")),
        page("analysis.grains", "Grain analysis",
             "Particles, islands or holes marked by a level, touching ones split, each measured; coverage, density "
             "and statistics.",
             """
<p><m>Process ▸ Grain Analysis</m> (coloured grains; the window stays open) marks the <b>grains</b> — <i>Hills</i> above the
<i>Level</i> (particles, islands, clusters) or <i>Holes</i> below it (pits, vacancy islands) — counts them and measures
each one.  The window's <i>Help</i> button summarises the steps.</p>
<ol>
<li><b>Level the image first</b>, so that the background between the grains is flat.</li>
<li>Choose Hills or Holes and the <i>Level</i> (<i>Otsu</i> proposes one), <i>Apply</i>: the grains are tinted.</li>
<li><i>Split touching grains</i> cuts grains that touch along the valleys between their summits (summits at least
<i>Summit distance</i> pixels apart).  Holes inside grains are filled.</li>
<li>Clean up: <i>Minimum area</i> (specks of noise), grains touching the image's edge (their size is wrong), <i>Keep</i>
only a range of any quantity.  <i>Use the image's mask</i> takes the parts of a mask as the grains ([[process.mask]]).</li>
<li>Read the <b>summary</b>: number, coverage, density, mean ± standard deviation of area, equivalent diameter, height and
volume.  <b>Click a grain</b> for its values; <i>Show table</i> / <i>Copy table</i> lists every grain; <i>Histogram</i>
of the quantity chosen; <i>Set as mask</i> gives the grains to the image as its mask; <i>Create window</i> opens the
values inside the grains and their numbers as an image.</li>
</ol>
<how>
<p><b>Data taken</b>: the heights <i>z</i><sub>i,j</sub> of the image as displayed and the level <i>L</i> (typed, or
Otsu's level — the split of the histogram that maximises the variance between the two groups, see
[[process.mask]]).</p>
<p><b>Marking</b>: hills are the pixels with <i>z</i> &gt; <i>L</i>, holes those with <i>z</i> &lt; <i>L</i>; the holes
inside a grain are filled; connected parts (neighbours along X and Y) are the grains; those under <i>Minimum area</i>
pixels are dropped.</p>
<p><b>Splitting</b> (a <b>watershed</b>): the heights are smoothed with a Gaussian of σ = 1 pixel; the <b>summits</b> are
the marked pixels equal to the maximum of the (2<i>D</i> + 1) × (2<i>D</i> + 1) pixels around them (<i>D</i> = <i>Summit
distance</i>); from these seeds the grains grow downhill, the lowest levels last, so that touching grains meet — and are
cut — along the valleys between their summits.</p>
<p><b>Each grain G</b> (<i>n</i><sub>G</sub> pixels, pixel area <i>a</i> = Δ<i>x</i>Δ<i>y</i>; for holes read <i>L</i> −
<i>z</i> for <i>z</i> − <i>L</i>):</p>
<formula>A = n<sub>G</sub> a, &nbsp;&nbsp; D<sub>eq</sub> = 2√(A/π), &nbsp;&nbsp; height = max<sub>G</sub> z − L, &nbsp;&nbsp; V = a ·
Σ<sub>G</sub> max(z − L, 0)</formula>
<p>with the mean, highest and lowest value, the centre (<i>x̄</i>, <i>ȳ</i>) (mean of the pixel centres) and the boundary
length (pixel edges to the outside, as for [[analysis.flooding]]).  The <b>shape</b> is the ellipse with the same second
moments:</p>
<formula>s<sub>xx</sub> = ⟨(x − x̄)²⟩ + Δx²/12, &nbsp; s<sub>yy</sub> = ⟨(y − ȳ)²⟩ + Δy²/12, &nbsp; s<sub>xy</sub> = ⟨(x −
x̄)(y − ȳ)⟩</formula>
<formula>λ<sub>±</sub> = (s<sub>xx</sub> + s<sub>yy</sub>)/2 ± √( ((s<sub>xx</sub> − s<sub>yy</sub>)/2)² + s<sub>xy</sub>² ), &nbsp;&nbsp;
major = 4√λ<sub>+</sub>, &nbsp; minor = 4√λ<sub>−</sub>, &nbsp; θ = ½ atan2(2s<sub>xy</sub>, s<sub>xx</sub> − s<sub>yy</sub>)</formula>
<p>(the full axes; Δ²/12 is a pixel's own spread; θ is the major axis's angle from X, counter-clockwise).  A uniform
disc of diameter <i>D</i> gives major = minor = <i>D</i>.</p>
<p><b>Summary</b>: coverage = Σ<i>A</i> / image area; density = number / image area; for each quantity the mean and the
standard deviation over the grains (with <i>n</i> − 1), lowest and highest.</p>
</how>
<tip>A grain should span several pixels to be measured well; small grains are dominated by the pixel size.</tip>
""",
             where=("Process ▸ Grain Analysis",),
             code=("yispm/processing/grains.py", "yispm/gui/surface_analysis.py (GrainDialog)")),
        page("analysis.terraces", "Terraces & step height",
             "Cut a stepped surface into terraces, fit one background common to all, measure the step height with "
             "its uncertainty, and level the image.",
             """
<p><m>Process ▸ Terraces &amp; Step Height</m> (a staircase) cuts the image into its flat <b>terraces</b> along the step
edges, fits <b>one background</b> common to all of them (the tilt, the scanner's bow) with a height for each terrace,
and measures the <b>step height</b>.  The window's <i>Help</i> button summarises the steps.</p>
<ul>
<li><i>Terraces found</i>: each terrace tinted in its colour; edges and small pieces untinted.  <i>Edge threshold</i>: how
steep a pixel must be to count as an edge (lower: more edges); <i>Edge width</i> widens the edges so that the slope of a
step stays out of the terraces; <i>Minimum area</i> leaves out small pieces.</li>
<li><i>Background degree</i> 0 … 3: 1 for a tilted plane, 2 or 3 when the scanner's bow curves the image.</li>
<li><i>Heights</i>: <b>Common step height</b> — every terrace a whole number of one step height <b>h</b> (found from the
terraces, or from a <i>Step height to start from</i>, e.g. the crystal's monatomic step); or <b>Independent heights</b>.</li>
<li>The result: <b>h ± its standard error</b>, the levels, the residual RMS and a table of the terraces (area, level,
height); the pictures show the terraces and the image without the background.</li>
<li><i>OK</i> levels the image (every terrace flat at its own height; Undo: <k>Ctrl+Z</k>), <i>Create window</i> opens it in
a new window; <i>Copy results</i>, <i>Height histogram</i> (a peak at each terrace).</li>
</ul>
<how>
<p><b>Data taken</b>: the heights <i>z</i><sub>i,j</sub> of the image as displayed.</p>
<p><b>1. Edges.</b>  The image minus its best plane is smoothed with a Gaussian of σ = 0.7 pixel, and its local slope
is <i>s</i> = √((∂<i>z</i>/∂<i>x</i>)² + (∂<i>z</i>/∂<i>y</i>)²) per pixel (central differences).  A pixel is an edge when</p>
<formula>s &gt; med s + T · 1.4826 · med | s − med s | &nbsp;&nbsp; (T = Edge threshold)</formula>
<p>The edges are widened by <i>Edge width</i> pixels (binary dilation); the connected regions left that have at least
<i>Minimum area</i> pixels are the terraces <i>t</i> = 1 … <i>K</i> (largest first).</p>
<p><b>2. Fit</b>, by linear least squares over the terrace pixels (every <i>m</i>-th pixel when there are more than
250 000), with <i>x</i>, <i>y</i> scaled from −1 to 1 as in [[process.plane]]:</p>
<formula>Independent heights: z = Σ<sub>1 ≤ p+q ≤ d</sub> b<sub>pq</sub> x<sup>p</sup> y<sup>q</sup> + H<sub>t</sub></formula>
<formula>Common step height: z = Σ<sub>1 ≤ p+q ≤ d</sub> b<sub>pq</sub> x<sup>p</sup> y<sup>q</sup> + c<sub>0</sub> + n<sub>t</sub>
· h</formula>
<p>(<i>d</i> = <i>Background degree</i>; <i>H</i><sub>t</sub> a free constant per terrace; <i>n</i><sub>t</sub> a whole
number of steps, the lowest terrace at 0).  For the common step height, the free heights <i>H</i><sub>t</sub> (from the
first fit, relative to the lowest) give a first <i>h</i>: the smallest gap between sorted heights larger than ¼ of the
largest gap, refined over 0.5 … 1.5 × that value to the <i>h</i> minimising Σ<sub>t</sub> <i>A</i><sub>t</sub>
(<i>H</i><sub>t</sub> − <i>h</i>·round(<i>H</i><sub>t</sub>/<i>h</i>))² (<i>A</i><sub>t</sub>: terrace areas); 2<i>h</i> or 3<i>h</i> is
kept instead if it fits within 1.5 × as well (a half or third of the true step fits too).  Or <i>h</i> starts from the
<i>Step height to start from</i>.  Then, repeatedly: <i>n</i><sub>t</sub> = round(<i>H</i><sub>t</sub>/<i>h</i>), and the
background, <i>c</i><sub>0</sub> and <i>h</i> are fitted together, until the <i>n</i><sub>t</sub> no longer change (20 times
at most).</p>
<p><b>3. Uncertainty</b>: the straight line <i>H</i><sub>t</sub> = α + <i>h</i>′ <i>n</i><sub>t</sub> through the free
heights (one point per terrace) gives</p>
<formula>σ<sub>h</sub> = √( Σ<sub>t</sub> r<sub>t</sub>² / (K − 2) / Σ<sub>t</sub> (n<sub>t</sub> − n̄)² ), &nbsp;&nbsp;
r<sub>t</sub> = H<sub>t</sub> − α − h′ n<sub>t</sub></formula>
<p>(at least three terraces on two levels).  Residual RMS = √⟨(<i>z</i> − model)²⟩ over the pixels fitted.</p>
<p><b>Result</b>: <i>h</i> ± σ<sub>h</sub>, each terrace's level and height; OK subtracts the background
Σ <i>b</i><sub>pq</sub><i>x</i><sup>p</sup><i>y</i><sup>q</sup> + <i>c</i><sub>0</sub> from every pixel, so each terrace lies
flat at its height <i>n</i><sub>t</sub><i>h</i>.</p>
</how>
<note>Correct scan-line jumps first (Remove Scars, Flatten): they look like step edges.  An image without steps gives one
terrace and no step height.</note>
""",
             where=("Process ▸ Terraces & Step Height",),
             code=("yispm/processing/terraces.py", "yispm/gui/surface_analysis.py (TerraceDialog)"),
             see=("process.plane",)),
        page("analysis.curvature", "Curvature",
             "Fit the image with a dome, a hollow, a saddle or a cylinder: its centre, its two principal curvatures and "
             "radii of curvature, their directions and the profiles along them.",
             """
<p><m>Process ▸ Curvature</m> (contour lines of a dome crossed by a red and a blue line) fits the image with a
<b>quadric surface</b> and gives its two <b>principal curvatures</b> with their <b>radii of curvature</b>, their
<b>directions</b> and its <b>centre</b>, the point where the surface is level.  The window stays open beside the others;
its <i>Help</i> button summarises the steps.</p>
<ul>
<li><i>Pixels fitted</i>: every pixel, or only those <b>inside</b> or <b>outside</b> the image's mask
([[process.mask]]): e.g. the top of a particle, or the substrate around it.</li>
<li>The results: the centre <b>x0, y0</b> (in the image's axes) and the surface's value <b>z0</b> there; the curvatures
<b>κ1 ≤ κ2</b>, their radii <b>R = 1/κ</b> and their directions <b>φ1, φ2</b> (angle to the X axis, counter-clockwise,
from −90° to 90°).  κ &gt; 0: the surface bends up along that direction (a hollow); κ &lt; 0: it bends down (a dome); a
saddle has one of each, a cylinder one κ = 0 (R = ∞).</li>
<li>The picture shows the two directions through the centre (red: κ1, blue: κ2) and the centre (a cross, when it is on the
image); the graph the image's <b>profiles</b> along them (solid) and the fitted surface (dashed).</li>
<li><i>Create window</i> opens the two profiles (and, not shown, the fitted surface along them) as curves against the
distance from the centre; <i>Copy results</i> copies the numbers and the coefficients of the surface.</li>
</ul>
<how>
<p><b>Data taken</b>: the values <i>z</i><sub>i,j</sub> of the image as processed (in SI units), at the centres of its pixels
(<i>x</i><sub>j</sub>, <i>y</i><sub>i</sub>) in the image's axes (row 0 at the top) — the pixels with a value, inside or
outside the mask if asked; at least six.</p>
<p><b>Fit</b>: with <i>x</i>, <i>y</i> measured from the centre of the frame, the linear least-squares fit of</p>
<formula>z = a<sub>0</sub> + a<sub>1</sub> x + a<sub>2</sub> y + a<sub>3</sub> x² + a<sub>4</sub> x y + a<sub>5</sub> y²</formula>
<p>(computed with <i>x</i>, <i>y</i> divided by half the larger side of the frame and <i>z</i> centred on its mean and
divided by its standard deviation, then scaled back).  Its second derivatives make the constant matrix</p>
<formula>H = ( 2a<sub>3</sub> &nbsp; a<sub>4</sub> ; a<sub>4</sub> &nbsp; 2a<sub>5</sub> )</formula>
<p><b>Curvatures</b>: the eigenvalues of <i>H</i>, κ<sub>1</sub> ≤ κ<sub>2</sub>, with their unit eigenvectors
<b>e</b><sub>1</sub>, <b>e</b><sub>2</sub> (perpendicular); φ<sub>k</sub> = atan2(e<sub>k,y</sub>, e<sub>k,x</sub>), brought
into (−90°, 90°]; R<sub>k</sub> = 1/κ<sub>k</sub>.  A κ whose size is below 10<sup>−9</sup> of the spread of the values
over half the frame counts as 0 (no bending: R = ∞).</p>
<p><b>Centre</b>: where the gradient (a<sub>1</sub> + 2a<sub>3</sub>x + a<sub>4</sub>y, a<sub>2</sub> + a<sub>4</sub>x +
2a<sub>5</sub>y) is zero, i.e. <b>p</b> = −H<sup>−1</sup>(a<sub>1</sub>, a<sub>2</sub>), solved along each eigenvector:</p>
<formula>p = Σ<sub>k</sub> t<sub>k</sub> e<sub>k</sub>, &nbsp;&nbsp; t<sub>k</sub> = −(e<sub>k</sub> · (a<sub>1</sub>, a<sub>2</sub>)) / κ<sub>k</sub> &nbsp; (t<sub>k</sub> = 0 when κ<sub>k</sub> = 0)</formula>
<p>so that along a direction without bending the centre is the point closest to the frame's centre.  (x0, y0) = frame
centre + <b>p</b>; z0 = the fitted surface there.  At the centre the gradient is zero, so κ<sub>1</sub>, κ<sub>2</sub> are
exactly the principal curvatures of the fitted surface there (in general κ = H/(1 + |∇z|²)<sup>3/2</sup>).</p>
<p><b>Profiles</b>: along the straight line (x0, y0) + t <b>e</b><sub>k</sub>, cut at the outermost pixel centres, with points
about one pixel apart (the smaller of the two pixel sizes); the image's value at each point by bilinear interpolation
between the four pixels around it (none next to a pixel without a value), and the fitted surface's value; abscissa
<i>t</i>, the signed distance from the centre.  A line that misses the image (centre far outside it) gives no
profile.</p>
<p><b>Units</b>: the curvatures are in 1/length (shown with a prefix that suits the radius) and the radii are lengths when
the image's values are heights in the unit of its axes (topography); otherwise κ is in value unit per length² and no radius
is given.  A map against two different quantities (e.g. bias and gate) has no geometric curvature.</p>
</how>
<tip>A tilt does not change the curvatures (a plane has none) but moves the centre: along a direction in which the surface
hardly bends, the centre can go far outside the image.  Use the mask to fit only the feature (or only its
surroundings).</tip>
""",
             where=("Process ▸ Curvature",),
             code=("yispm/processing/curvature.py", "yispm/gui/surface_analysis.py (CurvatureDialog)"),
             see=("process.mask", "process.plane")),
        page("analysis.correlation", "Correlation",
             "The autocorrelation of an image (its periodicities, its correlation length), the cross correlation of "
             "two images (their shift) and the intensity histogram of two images (do their values go together?).",
             """
<ul>
<li><m>Process ▸ Correlation ▸ Autocorrelation</m>: the image correlated with itself against the shift (ΔX, ΔY), as an
image with 0 at its centre — a lattice gives a lattice of peaks; a disordered surface a single peak whose width is the
correlation length.</li>
<li><m>Process ▸ Correlation ▸ Cross Correlation</m>: the image correlated with another image; the position of its peak
is the <b>shift between them</b> (e.g. the drift between two scans of the same area).</li>
<li><m>Process ▸ Correlation ▸ Intensity Histogram</m>: the values of the image (X) against those of another image of the
<b>same area</b> (Y), pixel by pixel, as a 2-D histogram — does a bright place of one map go with a bright (or a dark)
place of the other?  E.g. a dI/dV map against the topography, or two energies of a grid.  Choose the second image, the
number of <i>Bins</i> and the range: <i>only the values within ± σ</i> of each image's mean (spikes left out) or all.  The
preview shows the logarithm of the counts, with the <b>correlation coefficient r</b> (+1: together, −1: opposite, 0: no
relation) and the least-squares line Y = a·X + b; <i>Create window</i> opens the histogram as an image of the counts
against the two values (r and the line in its Info).  A second image of another number of pixels is redimensioned to the
first one's.</li>
</ul>
<p><i>Correlation settings</i>: <i>Duplicate size with zeros</i> (Yes: every shift once, the result twice as large; No: the
shifts wrap around), <i>Padding for non-square images</i> (Zeros / Image (Periodic)), <i>Normalize</i> (1 at no shift).  The
result opens in a new window.</p>
<how>
<p><b>Data taken</b>: image <i>a</i> as displayed (and image <i>b</i>, with the same pixels, for the cross correlation;
<i>b</i> = <i>a</i> for the autocorrelation).  Their means are subtracted and pixels without data count as the mean
(0 after subtraction).</p>
<p><b>Computation</b>:</p>
<formula>C(Δx, Δy) = Σ<sub>x,y</sub> (a − ā)(x, y) · (b − b̄)(x + Δx, y + Δy)</formula>
<p>computed with Fourier transforms by the correlation theorem, <i>C</i> = FFT<sup>−1</sup>[ FFT(<i>a</i> − <i>ā</i>)* ·
FFT(<i>b</i> − <i>b̄</i>) ].  A non-square image is first made square, <i>S</i> = max(<i>N</i><sub>x</sub>,
<i>N</i><sub>y</sub>), with zeros or by repeating it (<i>Image (Periodic)</i>).  <i>Duplicate size with zeros</i> = Yes pads
to 2<i>S</i> × 2<i>S</i> with zeros: every shift is counted once (a linear correlation); No: the shifts wrap around the
image (a periodic correlation).  <i>Normalize</i>:</p>
<formula>C<sub>n</sub> = C / √( Σ (a − ā)² · Σ (b − b̄)² ) &nbsp;&nbsp; (the autocorrelation is 1 at Δ = 0)</formula>
<p><b>Result</b>: an image of <i>C</i> against the shift, Δ = 0 at its centre (the shift in pixels × Δ<i>x</i>,
Δ<i>y</i>); for a cross correlation the position of the peak is the shift of <i>b</i> relative to <i>a</i>.</p>
<p><b>Intensity histogram</b>: the pixels where both images have a value (and, with the range, |<i>a</i> − <i>ā</i>| ≤
<i>k</i>σ<sub>a</sub> and |<i>b</i> − <i>b̄</i>| ≤ <i>k</i>σ<sub>b</sub>) counted in <i>B</i> × <i>B</i> cells from the
lowest to the highest value of each; the correlation coefficient of those pixels</p>
<formula>r = Σ (a − ā)(b − b̄) / √( Σ (a − ā)² · Σ (b − b̄)² )</formula>
<p>and the straight line fitted to them by least squares.</p>
</how>
""",
             where=("Process ▸ Correlation ▸ Autocorrelation", "Process ▸ Correlation ▸ Cross Correlation",
                    "Process ▸ Correlation ▸ Intensity Histogram"),
             code=("yispm/processing/analysis.py (correlation, intensity_histogram)",
                   "yispm/gui/analysis_tools.py (CorrelationDialog, IntensityHistogramDialog)")),
        page("analysis.image-to-curve", "Image to curve",
             "Every line of an image as a curve, in a window of curves.",
             """
<p><m>Process ▸ Image to Curve</m>: every line of the image as shown becomes a curve against X, in a new window of curves
(the first curve is the bottom line; no legend for many curves).  The curve tools then apply: average them (Show
average), take the derivative, fit them, copy the columns to a spreadsheet.</p>
<p>The reverse — curves made into the rows of an image — is [[curves.combine]] ▸ Curve to image.</p>
<how>
<p><b>Data taken</b>: the image as displayed, <i>z</i><sub>i,j</sub>.  <b>Computation</b>: none — a change of
representation: curve <i>j</i> (lines counted from the bottom) is the set of points (<i>x</i><sub>i</sub>,
<i>z</i><sub>i,j</sub>), <i>i</i> = 0 … <i>N</i><sub>x</sub> − 1, with <i>x</i><sub>i</sub> the X of the pixel centres (or
the image's own X axis).  <b>Result</b>: <i>N</i><sub>y</sub> curves in the image's unit.</p>
</how>
<example title="An image made of spectra">
<p>An image whose lines are spectra (e.g. bias against line number) becomes a window of spectra again; Curve drawn
settings ▸ waterfall stacks them.</p>
</example>
""",
             where=("Process ▸ Image to Curve",),
             code=("yispm/gui/analysis_tools.py (image_to_curves)",)),
    ])
