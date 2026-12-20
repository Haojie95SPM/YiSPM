# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual, Advanced process (part 2): gate dependent STS and imaging, Lawler–Fujita correction, QPI, geometric phase
analysis, spectroscopic maps, ncAFM (force deconvolution, KPFM), the color palette generator and the miscellaneous tools
(vdW heterostructures edges)."""

from .markup import page

PAGES = [
    page("advanced.gate", "Gate dependent STS",
         "Spectra measured at several gate voltages, one file each, as a map of dI/dV against bias and gate — with "
         "cuts, derivatives and the gate voltage recalibrated into a carrier density.",
         """
<p>Select the spectra in the data browser (one file per gate voltage; <k>Ctrl</k> / <k>Shift</k> + click, or right-click ▸
<i>Load as gate dependent STS…</i>), then <m>Advanced process ▸ Gate dependent STS analysis</m>.</p>
<h3>The files and their gate voltages</h3>
<ul>
<li>The window lists the files with the <b>gate voltage</b> of each, from the <b>file names</b> ("Vg=-10V", "gate_2.5mV",
"-3V_gate"…, or the number that changes from name to name; no unit: V) or from a <b>header key</b> (the entries that change
from file to file are offered).  A value can be typed in the table, a file unticked.</li>
<li>The window stays open beside the browser: the files <b>selected in the browser are listed</b> as the selection changes.
<b>Auto-select similar files</b> adds the files of the folder named like the chosen one (e.g. STS_Vg-10V_003.dat …
STS_Vg+20V_017.dat): one file of the series is enough.</li>
<li><b>Plot</b> opens a new <b>gate window</b> (several can be open).  The spectra are put on one bias axis (the range common
to every file), rows in increasing gate, files at the same gate averaged, points not measured left blank; every channel and
sweep direction is kept.  Unevenly spaced gate voltages are drawn where they are.</li>
</ul>
<h3>The gate window</h3>
<p>A line spectroscopy window ([[windows.line]]) with bias along X and gate along Y, titled <i>Bias voltage</i> and <i>Gate
voltage</i>: channel, sweep, normalise, cuts, waterfall, and every tool of line maps (palette, colour bar, equalize, smooth,
flatten, Derivative and Derivative advanced — in the units of the axis, e.g. S/V —, nonlinear filters, 2D FFT, zoom,
profile, Find Maximum and Minimum, redimension, recalibrate, rotate, mirror; Measure, Derivative, Smooth… on the cuts with
the Curve tool bar).  <b>Data readout</b> and <b>Measure data</b> of the Image tool bar ([[analysis.readout]]) give the
bias, the gate voltage of the spectrum (and the second gate axis) and the slope ΔBias/ΔGate, a lever arm.  Mirror opens a
new gate window (vertical, gate along Y: the spectra in the other order, the gate rows' places mirrored; horizontal: each
spectrum's bias points in the other order).  Find Maximum and Minimum gives the gate voltage of the spectrum found — of
unevenly spaced gate voltages, not the place of its row.  Its own tools (on the second row of controls, after the line
cuts'):</p>
<ul>
<li><b>Line cuts</b>: <i>At fixed gate</i> (the signal against bias), <i>At fixed bias</i> (against gate) or both, in two
graphs of one height; <b>Multiple line cuts</b> — several cuts per graph, right-click the map to add one, right-click a cut
to remove it, a cut moves only once chosen.  <i>Create window</i> on each graph.  <i>Off</i>: the map alone, the controls
of the cuts (averaging, Show cursors) hidden.</li>
<li><b>Create window</b> on the map, beside its "A" button (shown with the mouse over the map): the gate map as shown in an
image window of its own — its processing, colours, contrast and zoom —, filling its window as here; on the waterfall too
(as in line windows).</li>
<li>The window can be made as narrow as wanted: its rows of controls wrap onto more lines when it is narrower than
them.</li>
<li><b>X/Y axis swap</b>: bias along Y and gate along X, or back.</li>
<li><b>Recalibrate gate voltage</b> — <i>Formula</i> of the gate voltage x (e.g. <code>(x - 0.8) * 7.2</code>), its name and
unit; or the <b>carrier density</b> n (10¹² cm⁻²) the back gate induces: <i>Graphene / hBN / SiO₂ / Si⁺⁺</i> (thicknesses and
ε of hBN and SiO₂) or a <i>Dielectric stack</i> of your own (layers with thickness and ε), the gate voltage of charge
neutrality, and the sample's <b>quantum capacitance</b> (monolayer graphene, bilayer graphene or none).  For the gate axis
itself or a <b>second gate axis</b> on the opposite side.</li>
</ul>
<how>
<p><b>Data taken</b>: the spectra of the <i>F</i> files ticked, each <i>y</i><sub>f</sub>(<i>V</i>) in every channel and sweep
direction, with its gate voltage <i>V</i><sub>g,f</sub>.</p>
<p><b>The map</b>: the common bias range is [max<sub>f</sub> min <i>V</i>, min<sub>f</sub> max <i>V</i>]; on it, <i>M</i> evenly
spaced biases <i>V</i><sub>k</sub>, <i>M</i> = the median over the files of their number of points in that range.  Each spectrum
is interpolated linearly at the <i>V</i><sub>k</sub> within each run of measured points (no value across a gap):</p>
<formula>G(V<sub>g,f</sub>, V<sub>k</sub>) = y<sub>f</sub>(V<sub>k</sub>), &nbsp;&nbsp; rows sorted by V<sub>g</sub>; files at the same
V<sub>g</sub> (within 10<sup>−12</sup> relative): their mean</formula>
<p>The map tools then work as on a line map; the derivatives use the axis values: ∂<i>G</i>/∂<i>V</i> and, along the gate,
∂<i>G</i>/∂<i>V</i><sub>g</sub> by central differences on the (possibly uneven) gate voltages (formula of
[[curves.processing]]); |∇| = √((∂<i>G</i>/∂<i>V</i>)² + (∂<i>G</i>/∂<i>V</i><sub>g</sub>)²).  <b>Measure data</b> on the map
gives the lever arm ΔBias/ΔGate of two points.</p>
<p><b>Recalibrate gate voltage</b>: <i>Formula</i> — the new axis is <i>f</i>(<i>x</i>) evaluated at each gate voltage
<i>x</i>.  <i>Carrier density</i>: the dielectrics are parallel-plate capacitors in series,</p>
<formula>C = ε<sub>0</sub> / Σ<sub>i</sub> (t<sub>i</sub> / ε<sub>i</sub>), &nbsp;&nbsp; n = C (V<sub>g</sub> − V<sub>0</sub>) / e
&nbsp;&nbsp; (no quantum capacitance)</formula>
<p>(<i>t</i><sub>i</sub>, ε<sub>i</sub>: thickness and relative permittivity of each layer; <i>V</i><sub>0</sub> the gate voltage
of charge neutrality; <i>n</i> &gt; 0: electrons).  With <b>monolayer graphene</b>'s quantum capacitance in series,</p>
<formula>|V<sub>g</sub> − V<sub>0</sub>| = e|n|/C + ħ v<sub>F</sub> √(π|n|) / e &nbsp;⇒&nbsp; √|n| = [ −b + √(b² + 4a|V<sub>g</sub> −
V<sub>0</sub>|) ] / 2a, &nbsp; a = e/C, &nbsp; b = ħ v<sub>F</sub> √π / e</formula>
<p>(<i>n</i> with the sign of <i>V</i><sub>g</sub> − <i>V</i><sub>0</sub>; <i>v</i><sub>F</sub> = 1.0 × 10⁶ m/s at first); <b>bilayer
graphene</b>: a constant quantum capacitance <i>C</i><sub>Q</sub> = 2e²<i>m</i>*/(πħ²) (<i>m</i>* = 0.033 <i>m</i><sub>e</sub>) in
series, 1/<i>C</i><sub>tot</sub> = 1/<i>C</i> + 1/<i>C</i><sub>Q</sub>.  <i>n</i> is shown in 10¹² cm⁻²; the window shows <i>C</i>
(nF/cm²) and <i>n</i> per volt (e.g. 285 nm SiO₂: 12.1 nF/cm², 7.56 × 10¹⁰ cm⁻²/V).  Not included: trapped charges, fringing
fields, top gates.</p>
</how>
""",
         where=("Advanced process ▸ Gate dependent STS analysis",),
         code=("yispm/processing/gate.py", "yispm/gui/gate_dialog.py", "yispm/gui/gate_window.py")),
    page("advanced.gate-imaging", "Gate dependent imaging",
         "Images measured at several gate voltages — topography, current, dI/dV maps — as one stack against x, y and "
         "the gate: 3D view, line cuts along the lattice directions, the Fourier transform of each map.",
         """
<p><m>Advanced process ▸ Gate dependent imaging analysis</m> (any window may be active) makes a <b>stack of images against
the gate voltage</b> — any kind of image measured one after the other at several gate voltages: topography, constant-current
or constant-height current, dI/dV maps… —, shown in a window built as the QPI window ([[advanced.qpi]]), with the gate in place
of the energy.</p>
<h3>Making the stack</h3>
<ul>
<li>The window lists the <b>image windows of the workspace</b> and the <b>files selected in the data browser</b> (not opened
in windows; one map per file).  It stays open beside the browser: the files <b>selected in the browser are listed</b> as the
selection changes (<k>Ctrl</k> / <k>Shift</k> + click to add more; a file staying listed keeps its tick and what was typed for
it).  <b>Auto-select similar files</b> (unticked at each opening) lists the files of the folder named like the chosen one
(the same name with another gate voltage and counter, e.g. Topo_Vg+10V_1.dat … Topo_Vg-40V_12.dat) and selects them in the
browser: one file of the series is enough.  The menu item again brings the window to the front.</li>
<li>The <b>gate voltage</b> of each map comes from the <b>file names</b> ("…_Vg+10V_…", "gate_-2.5V", or the number that
changes from name to name) or from a <b>header key</b>; it can be typed (double-click).</li>
<li>The <b>bias</b> of each map (from its header, else its file name; it can be typed in mV).  A map at a fixed bias shows the
states at one energy from the Fermi level — the level the gate moves through the bands — so the maps of a stack are
measured <b>at one bias</b>: maps at another bias than most are unticked at first (orange when ticked) and refused unless
<i>Allow maps measured at different biases</i> is ticked (e.g. a bias changed with the gate to follow a feature); the bias of
each map is then kept and shown beside its gate voltage.</li>
<li><b>Order</b>: the order of acquisition, from the counter at the end of the file names ("…_16.dat"), else the files'
times.  <b>Sweep</b>: ↑ when the gate was rising, ↓ when falling.  A gate swept up and back down (to see a hysteresis)
measures some gate voltages twice: <i>Tick ↑ sweep</i> / <i>Tick ↓ sweep</i> keep one branch (make one stack of each to
compare them), or <i>Same gate voltage measured again</i>: average them, keep the first or the last measured.</li>
<li><i>Topography of each map</i>: its <b>plane subtracted</b> (at first), line by line, or as measured — heights do not
compare from image to image (drift, creep, tip changes); the current and dI/dV stay as measured, their values compare from
gate to gate.  <i>With the processing of each window</i>; <i>Channel shown first</i> (every channel the maps share is kept,
both scan directions).</li>
<li><b>Make stack</b> opens the stack in a new window (the selection window closes): maps of other pixel numbers resampled,
maps of different areas refused; frames whose centres differ noted in the Info (Drift correction aligns them).</li>
</ul>
<h3>The gate imaging window</h3>
<p>As the QPI window: the map at the gate voltage chosen (slider, or the red line), the signal against the gate at the point
clicked (or at the place chosen on the cut), the <b>expanded mode</b> (Image tool bar ▸ Expanded mode: the maps at several gate
voltages side by side to compare them — the topography, current… in real space, or their Fourier transforms in a stack in
q-space —, each changed with the bar under it, <i>Create window</i> under the map the mouse is over; no cross of a point on
them), <i>Channel</i> and
<i>Scan</i> (forward, backward, average),
<i>Each map</i> normalised, the image tools of every map (Global plane, Flatten, Smooth, Derivative, Nonlinear filters…), the
<b>3D view</b> of the maps stacked along the gate, the <b>line cut</b> — the signal along the line against the gate, with
<i>Width</i>, <i>Angle</i>, <i>Each gate voltage</i> normalised, <i>Open cut</i> —, <b>Drift correction…</b> (maps measured
hours apart drift: align them on the topography) and <b>Fourier transform (each map)…</b> ([[advanced.qpi-fft]]): the maps in
q-space against the gate, in a new gate imaging window.  The normalisations by the bias or the current (I/V…) are greyed
out: the sweep is the gate.  <b>Create window</b> in the corner of the 3D view, the map and the cut (beside their "A"
button), as in the QPI window ([[advanced.qpi]]).  The axes of the gate are titled <i>Gate voltage</i> (and the bias of each
map, when they differ, is written as its <i>bias voltage</i>), as in the gate dependent STS window.</p>
<ul>
<li><b>Direction</b> of the line cut: <i>Free</i> (drag the line), along X or Y, or along a <b>direction of the atomic
lattice</b>.  <b>Find lattice</b> finds the Bragg peaks of the map shown: in real space the <b>atomic rows</b> a₁, a₂ and the
<b>diagonals</b> a₁ ± a₂ (the line turned about its middle); in q-space <b>Γ → Q₁</b>, <b>Γ → Q₂</b> and between them
(<b>Γ → Q₁ ± Q₂</b>: Γ–M of a square lattice, Γ–K of a hexagonal one), the line through q = 0 long enough to reach the
peak.  A stack transformed here keeps the lattice: its directions are offered at once.  Dragging the line or typing
another angle sets <i>Free</i> again.</li>
</ul>
<how>
<p>The gate moves the Fermi level through the bands (or charges the surface): at a fixed bias, a map shows the states at a
fixed energy from the moving Fermi level.  Along a lattice direction, the cut shows how the contrast of the atomic rows,
of defects, domains or a charge order changes with the gate; in q-space, how the intensity at a Bragg peak or a modulation's
wave vector (e.g. a charge density wave or scattering of carriers whose Fermi wave vector changes with the density)
changes with the gate.  The lattice directions are those of the Bragg peaks Q₁, Q₂ of the map's Fourier transform; the
rows of atoms run along a₁, a₂, with aᵢ·Qⱼ = 2π δᵢⱼ (for a square lattice a₁ ∥ Q₁).</p>
<p><b>Data taken</b>: each map ticked, <i>z</i><sup>(g)</sup><sub>i,j</sub> (every channel and scan direction the maps share), as
measured or with its window's processing, and its gate voltage <i>V</i><sub>g</sub>.  <b>Computation</b>: a topography is
levelled per map — its least-squares plane subtracted ([[process.plane]]) or each line's mean (<i>z</i> − ⟨<i>z</i>⟩<sub>line</sub>)
—; currents and dI/dV stay as measured.  Maps with other pixel numbers are resampled to the first's as Redimension does
([[process.geometry]]).  The stack is <i>S</i>(<i>i</i>, <i>j</i>, <i>V</i><sub>g</sub>), the gate voltages sorted; a gate voltage
measured more than once: the mean of its maps, or the first or last measured.  The line cut, 3D view, normalisations and
Fourier transform are those of the QPI window, with <i>V</i><sub>g</sub> in place of <i>E</i> ([[advanced.qpi]],
[[advanced.qpi-fft]]).  <b>Find lattice</b>: the Bragg peaks <b>Q</b><sub>1</sub>, <b>Q</b><sub>2</sub> of the map's transform;
the real-space rows from the reciprocal relation, (<b>a</b><sub>1</sub> <b>a</b><sub>2</sub>) = 2π ((<b>Q</b><sub>1</sub>
<b>Q</b><sub>2</sub>)ᵀ)<sup>−1</sup>.</p>
</how>
""",
         where=("Advanced process ▸ Gate dependent imaging analysis",),
         code=("yispm/processing/gate_imaging.py", "yispm/gui/gate_imaging_dialog.py",
               "yispm/gui/gate_imaging_window.py"),
         see=("advanced.gate", "advanced.qpi", "advanced.qpi-fft")),
    page("advanced.lawler-fujita", "Lawler–Fujita correction",
         "Remove the slow distortions of an atomically resolved scan (creep, drift, calibration) from its lattice, "
         "onto the measured or an ideal lattice; displacement field and strain.",
         """
<p><m>Advanced process ▸ Lawler–Fujita correction</m> (the active image window; M. J. Lawler et al., Nature 466, 347 (2010))
removes the slow distortions of an atomically resolved scan — piezo creep, thermal drift, calibration errors — in a window of
its own (the image window is not changed): e.g. topography and dI/dV maps corrected before [[advanced.qpi]].</p>
<ul>
<li><b>Reference</b>: the channel whose lattice gives the correction (the topography at first).</li>
<li><b>Bragg peaks</b>: the two strongest of different directions, found in the Fourier transform; for a <b>hexagonal
lattice</b> the <b>third</b> too (<i>3 Bragg peaks</i>, on at first: the displacement by least squares from the three).  A click on
<i>FFT before</i> chooses another peak.  A <b>lattice check</b> says (green / red) whether the peaks make one lattice.</li>
<li><b>σ</b>: the width over which the lattice phase is averaged (2 lattice periods at first; shorter follows faster
distortions, longer is less noisy).</li>
<li><b>Lattice after correction</b>: <i>as measured</i> (only the slow distortions removed) or an <b>ideal square / hexagonal
lattice</b> of constant <i>a</i> and orientation — the scanner's length calibration, the angle between its axes and a uniform
drift corrected too.</li>
<li>Pictures: the image and the corrected image, FFT before (measured peaks circled) and after (ideal peaks crossed), the
<b>displacement field</b> |u| with arrows, u<sub>x</sub>, u<sub>y</sub>, the lattice phases, the strains ε<sub>xx</sub>,
ε<sub>yy</sub>, ε<sub>xy</sub> and the rotation ω.</li>
<li><b>Create window</b> in the corner of each picture, shown with the mouse over it: the image, the corrected image
(<b>every channel corrected alike</b>), the transforms, the displacement field.  <b>Other image windows</b> (same pixels) can be corrected too: with this displacement field (other
channels of the same scan), or each with its own onto this lattice (a series of maps brought onto one lattice).</li>
</ul>
<how>
<p><b>Data taken</b>: the reference channel of the image as displayed, <i>T</i>(<b>r</b>), <b>r</b> in pixels; its plane
subtracted, mean 0.</p>
<p><b>Model</b>: the lattice distorted by a slowly varying displacement <b>u</b>(<b>r</b>),</p>
<formula>T(<b>r</b>) = Σ<sub>i</sub> cos( Q̃<sub>i</sub>·(<b>r</b> + <b>u</b>(<b>r</b>)) + … )</formula>
<p>with Q̃<sub>i</sub> the Bragg vectors of the lattice it should be (the measured mean lattice, or the ideal square /
hexagonal one: |Q̃| = 2π/<i>a</i> or 4π/(√3 <i>a</i>), at 90° or 60° from one another).</p>
<p><b>1. Bragg peaks</b> <b>Q</b><sub>i</sub>: the maxima of |FFT| of the image (Hann window), refined to a fraction of a
transform pixel.  <b>2. Lock-in</b> of each peak:</p>
<formula>A<sub>i</sub>(<b>r</b>) = Σ<sub><b>r</b>′</sub> T(<b>r</b>′) e<sup>−i<b>Q</b>i·<b>r</b>′</sup> · exp(−|<b>r</b> − <b>r</b>′|²/2σ²) / (2πσ²),
&nbsp;&nbsp; θ<sub>i</sub>(<b>r</b>) = arg A<sub>i</sub>(<b>r</b>) (unwrapped)</formula>
<p>(computed in Fourier space, the Gaussian's transform being e<sup>−σ²|k|²/2</sup>; edges mirrored).  <b>3. Phases against the
ideal lattice</b>: φ<sub>i</sub>(<b>r</b>) = (<b>Q</b><sub>i</sub> − Q̃<sub>i</sub>)·<b>r</b> + θ<sub>i</sub>(<b>r</b>) = Q̃<sub>i</sub>·<b>u</b>(<b>r</b>),
their mean phases taken off.  <b>4. Displacement</b>: two peaks — the 2 × 2 system Q̃<sub>i</sub>·<b>u</b> = φ<sub>i</sub> solved
exactly; three (hexagonal) — by least squares, <b>u</b> = <i>Q</i><sup>+</sup>φ (<i>Q</i><sup>+</sup> the pseudo-inverse of the
3 × 2 matrix of the Q̃<sub>i</sub>).  <b>5. Correction</b>: the corrected image at <b>s</b> is the measured one at the <b>r</b>
with <b>r</b> + <b>u</b>(<b>r</b>) = <b>s</b>, found by fixed-point steps <b>r</b> ← <b>s</b> − <b>u</b>(<b>r</b>) and interpolated
bilinearly:</p>
<formula>T<sub>corr</sub>(<b>s</b>) = T(<b>r</b>), &nbsp; <b>r</b> + <b>u</b>(<b>r</b>) = <b>s</b> &nbsp;&nbsp; (points from outside the
image: no data)</formula>
<p><b>Strain and rotation</b> (physical axes, <i>y</i> up, derivatives by central differences):</p>
<formula>ε<sub>xx</sub> = ∂u<sub>x</sub>/∂x, &nbsp; ε<sub>yy</sub> = ∂u<sub>y</sub>/∂y, &nbsp; ε<sub>xy</sub> = ½(∂u<sub>x</sub>/∂y +
∂u<sub>y</sub>/∂x), &nbsp; ω = ½(∂u<sub>y</sub>/∂x − ∂u<sub>x</sub>/∂y)</formula>
<p>The other channels (and other images of the same scan) are resampled with the same <b>u</b>.</p>
</how>
""",
         where=("Advanced process ▸ Lawler–Fujita correction",),
         code=("yispm/processing/lawler_fujita.py", "yispm/processing/drift.py",
               "yispm/gui/lawler_fujita_dialog.py")),
    page("advanced.qpi", "QPI data analysis",
         "dI/dV maps measured one bias at a time, or a grid, as one stack against x, y and energy — line cuts give the "
         "dispersion; the QPI window.",
         """
<p><m>Advanced process ▸ QPI data analysis</m> (quasiparticle interference; any window may be active) makes a <b>stack of maps
against the energy</b>, shown with a line cut — the dispersion; its Fourier transform gives the QPI against q<sub>x</sub>,
q<sub>y</sub> and E ([[advanced.qpi-fft]]).</p>
<h3>Making the stack</h3>
<ul>
<li>The window lists the <b>image windows of the workspace</b>, each a dI/dV map at one bias, and the <b>files selected in the
data browser</b> (not opened in windows).  It stays open beside the browser: the files <b>selected in the browser are
listed</b> as the selection changes (<k>Ctrl</k> / <k>Shift</k> + click to add more; a file staying listed keeps its tick,
signal and bias); <b>Auto-select similar files</b> (unticked at each opening) lists the files of the folder named like the
chosen one (the same name with another bias and counter) and selects them in the browser.  The menu item again brings the
window to the front.  For each map: its <b>signal</b> (the dI/dV channel, found by name;
another can be chosen) and its <b>bias</b> (from the header, else from the file name, e.g. "map_-50mV_003.sxm"; it can be
typed).  Maps with a dI/dV channel are ticked at first (a map whose Lawler–Fujita corrected image is open too: only the
corrected one).  <i>Scan direction</i>; <i>With the processing of each window</i>.</li>
<li>Or a <b>grid spectroscopy</b> window: its maps at every sweep value, as shown or as measured.</li>
<li><b>Energy axis</b>: E − E<sub>F</sub> = e·V (bias on the sample), −e·V (bias on the tip) or the bias itself; in meV.</li>
<li><b>Make stack</b> opens a <b>QPI window</b> (the selection window closes): maps of other pixel numbers resampled, maps at
the same bias averaged, maps of different areas refused; the topography kept.</li>
</ul>
<h3>The QPI window</h3>
<p>A grid window ([[windows.grid]]) against the energy: the map at the energy chosen, the spectrum of the point clicked,
the <b>expanded mode</b> (Image tool bar ▸ Expanded mode: the maps at several energies side by side — in real space, or in
q-space for a QPI stack — to compare them, <i>Create window</i> under the map the mouse is over; the maps alone, without the
line cut, 3D view or spectrum), Select points / areas, Zoom, Global plane / Smooth / Flatten / Equalize / Derivative /
Derivative advanced / Nonlinear filters of every map (the line cut, the dispersion, the 3D view and the Fourier transform
take the maps so processed, named after it: "dLI_Demod_1_X/dx (per pixel)"), Find Maximum and Minimum (at its q<sub>x</sub>,
q<sub>y</sub> in q-space), palettes, copies, Save As, sessions.  <b>Mirror</b> opens the stack mirrored in a new QPI window,
its line cut mirrored with it (the same dispersion); in q-space the mirror is about q = 0, exactly (q<sub>x</sub> →
−q<sub>x</sub>).  Maps measured one at a time keep the colour scale of their image windows.</p>
<ul>
<li><b>Each map</b>: normalised so that maps of different energies compare — <i>As is</i>, <i>÷ its mean</i>, <i>0 … 1</i> or
<i>(x − mean) ÷ σ</i>.</li>
<li><b>3D view</b>: the maps at several energies stacked in perspective, the line cut drawn on each and the dispersion as a
sheet through the stack (<i>Maps</i>, <i>Height</i>, <i>Opacity</i>, <i>Cut</i>, <i>Perspective</i>; left drag rotates, wheel
zooms, right drag moves).</li>
<li><b>Line cut</b>: an orange line on the map (drag its ends or the line) and, beside it, the <b>dispersion</b> — the signal
along the line against the energy.  <i>Width</i> (parallel lines averaged), <i>Angle</i>, <i>Symmetric axis</i> (places counted
from the middle), <i>Average ±q</i> (q-space), <i>Each energy</i> normalised.  The red line is the energy of the map, the blue
one a place on the cut whose spectrum (an EDC) is shown below.  <b>Line cut</b> (beside <i>3D view</i>) off: the line, its
controls, the dispersion and its sheet in the 3D view go — the maps alone, the spectrum of the point clicked beside them
(Drift correction and the Fourier transform stay); on again: the cut where it was.  <b>Open cut</b> opens the dispersion as a line spectroscopy
window (EDC and MDC cuts, waterfall, derivatives, 2D FFT…).</li>
<li><b>Create window</b> in the lower left corner of each panel, beside its "A" button (shown, as it, with the mouse over
the panel; never in copies): in the <b>map</b>'s, the map shown in an image window of its own (as shown: its processing,
colours, contrast — as in grid windows); in the <b>dispersion</b>'s, the cut as a line spectroscopy window (as
<i>Open cut</i>); in the <b>3D view</b>'s, the 3D view as it is in a <b>window of its own</b> — the maps stacked like a
waterfall, the cut and its sheet —, drawn again from its own copy of the maps as shown: turned, zoomed, its <i>Maps</i>,
<i>Height</i>, <i>Opacity</i>, <i>Cut</i>, <i>Perspective</i> and the map outlined (its slider) set apart from the window it came
from; Edit ▸ Copy and File ▸ Save As (PNG, TIFF, JPEG) take its picture, sessions keep it.  The spectrum's: beside its
grid lines button.</li>
<li><b>Drift correction…</b> and <b>Fourier transform (QPI)…</b>: [[advanced.qpi-fft]].</li>
</ul>
<how>
<p><b>Data taken</b>: the dI/dV maps ticked, <i>g</i><sup>(V)</sup><sub>i,j</sub> (the signal chosen, as measured or with each
window's processing), each with its bias <i>V</i>; or every map of a grid.  <b>Energy</b>: <i>E</i> = <i>eV</i> (bias on the
sample), −<i>eV</i> (bias on the tip) or <i>V</i> itself, in meV.</p>
<p><b>Stack</b>: <i>S</i>(<i>i</i>, <i>j</i>, <i>E</i>) with the energies sorted; maps at the same bias averaged pixel by pixel;
maps with other pixel numbers resampled to the first's ([[process.geometry]] ▸ Redimension).</p>
<p><b>Each map</b> normalised over its pixels (and <b>Each energy</b> of the cut over its places), with ⟨ ⟩ and σ over them:</p>
<formula>÷ its mean: S/⟨S⟩ &nbsp;&nbsp; 0 … 1: (S − min S)/(max S − min S) &nbsp;&nbsp; (x − mean) ÷ σ: (S − ⟨S⟩)/σ</formula>
<p><b>Line cut</b> from <b>P</b><sub>0</sub> to <b>P</b><sub>1</sub> (pixels): <i>n</i> = ⌈<i>L</i>⌉ + 1 points <b>P</b><sub>k</sub> =
<b>P</b><sub>0</sub> + (<i>k</i>/(<i>n</i> − 1))(<b>P</b><sub>1</sub> − <b>P</b><sub>0</sub>), and for a <i>Width</i> <i>w</i>, <i>w</i>
parallel lines one pixel apart across it (offsets (<i>m</i> − (<i>w</i> − 1)/2) <b>n̂</b>, <b>n̂</b> the unit normal); at each
point and energy the value is interpolated bilinearly ([[process.profile]]) and averaged over the <i>w</i> lines:</p>
<formula>D(s<sub>k</sub>, E) = (1/w) Σ<sub>m</sub> S( <b>P</b><sub>k</sub> + (m − (w − 1)/2) <b>n̂</b>, E ), &nbsp;&nbsp; s<sub>k</sub> = (k/(n −
1)) · L</formula>
<p>(<i>Symmetric axis</i> / through <i>q</i> = 0: <i>s</i><sub>k</sub> − <i>L</i>/2; <i>Average ±q</i>: ½[<i>D</i>(<i>s</i>) +
<i>D</i>(−<i>s</i>)]).  The spectrum below is <i>D</i>(<i>s</i>, <i>E</i>) at the place chosen (an EDC).</p>
</how>
""",
         where=("Advanced process ▸ QPI data analysis",),
         code=("yispm/processing/qpi.py", "yispm/gui/qpi_dialog.py", "yispm/gui/qpi_window.py",
               "yispm/gui/stack3d.py", "yispm/gui/stack3d_window.py", "yispm/gui/browser_follow.py")),
    page("advanced.qpi-fft", "QPI: drift correction and Fourier transform",
         "Register the maps of a stack on one another and remove their distortions; transform them to q-space with "
         "background, window, padding and symmetrization.",
         """
<h3>Drift correction… (real space)</h3>
<p>The maps registered on one another and their distortions removed, in a new QPI window (the stack itself unchanged).</p>
<ul>
<li><i>Reference</i>: the images followed — the topography of each map (best: its contrast does not change with energy),
the dI/dV maps themselves, or the stack's topography (one correction for every map, e.g. a grid).</li>
<li><b>Align the maps</b>: the shift of each map from the map shown, by cross-correlation of the references averaged over the
lattice period, refined by the lattice phases (a fraction of a pixel).</li>
<li><b>Lawler–Fujita correction</b> of each map from its Bragg peaks (σ: 2 lattice periods at first): every map brought to the
same lattice ([[advanced.lawler-fujita]]).  <i>One correction for every map</i>, <i>Cut to the area measured in every
map</i>.  The shifts, peaks, σ and largest displacement are noted in the new window's Info.</li>
</ul>
<h3>Fourier transform (QPI)… (real space)</h3>
<p>Each map as shown is:</p>
<ol>
<li>normalised (none, ÷ its mean, ÷ its standard deviation);</li>
<li>its <b>background</b> subtracted (mean, plane, 2nd-order surface, line by line);</li>
<li><b>windowed</b> (Hann, Hamming, Blackman…: no cross at q = 0 from the edges);</li>
<li><b>zero padded</b> if wanted (×2, ×4: finer q steps) and Fourier transformed — modulus |F| or power |F|²;</li>
<li>then optionally the centre removed (a disc around q = 0), <b>symmetrized</b> (mirror, C2, C3, C4, C6, with mirrors at an
angle, e.g. along a Bragg peak), Gaussian-smoothed, on a square-root or log scale, and kept to |q<sub>x</sub>|,
|q<sub>y</sub>| ≤ q.</li>
</ol>
<p>q = 2π/λ (or 1/λ, π/λ) in 1/Å or 1/nm.  The settings are kept.  The QPI stack opens in a new QPI window in q-space (axes
q<sub>x</sub>, q<sub>y</sub> centred on q = 0; the read-out gives |q| and λ); its line cut goes <b>through q = 0</b> (drag one
end, the other follows; the dispersion from −q to +q); <i>Through q = 0</i> off: anywhere, with <i>Average ±q</i>.</p>
<how>
<p>QPI: elastic scattering of quasiparticles off defects makes standing waves in the local density of states with wave
vectors q = k<sub>f</sub> − k<sub>i</sub> connecting points of equal energy on the band structure; the Fourier transform of a
dI/dV map at energy E shows them as features at those q, and following them in E gives the dispersion.  The window
removes the edges' discontinuity that would add a bright cross at q = 0; symmetrizing averages the transform over the
crystal's symmetry operations to raise weak features above the noise (use only when the physics has that symmetry).</p>
<p><b>Drift correction</b>: the shift <b>d</b><sub>E</sub> of each map's reference image from the reference map, by
cross-correlation as in [[process.average-images]] (the references first smoothed over about a lattice period, so that the
shift is not off by a lattice vector), then refined by the lattice phases: a wave cos(<b>q</b>·<b>r</b> + φ) moved by <b>d</b>
has the phase φ − <b>q</b>·<b>d</b>, so <b>q</b><sub>i</sub>·<b>d</b> = φ<sub>i,ref</sub> − φ<sub>i,map</sub> for two Bragg waves (on
the 2π branch nearest to the correlation's shift).  The Lawler–Fujita correction of each map is that of
[[advanced.lawler-fujita]], every map brought to the reference map's lattice (its phases chosen on the branch of the
reference's).  Both are applied in one bilinear resampling of each map.</p>
<p><b>Fourier transform</b> of each map <i>S</i>(<b>r</b>, <i>E</i>) as shown (lines taken from the bottom up, so that
<i>q</i><sub>y</sub> points up):</p>
<ol>
<li>normalised: <i>S</i>/⟨<i>S</i>⟩ or (<i>S</i> − ⟨<i>S</i>⟩)/σ;</li>
<li>background subtracted: its mean, its least-squares plane or 2nd-order surface ([[process.plane]]), or each line's
mean; then its mean set to 0 and pixels without data to 0;</li>
<li>multiplied by the window <i>w</i>(<b>r</b>) = <i>w</i>(<i>x</i>)·<i>w</i>(<i>y</i>) (formulas of [[process.fft]]: Hann
0.5 − 0.5 cos 2π<i>s</i>, …, <i>s</i> = position / (<i>N</i> − 1));</li>
<li>zero padded to <i>pN</i><sub>x</sub> × <i>pN</i><sub>y</sub> (<i>p</i> = 1, 2, 4) and transformed:</li>
</ol>
<formula>Q(<b>q</b>, E) = | Σ<sub><b>r</b></sub> w(<b>r</b>) S̃(<b>r</b>, E) e<sup>−i<b>q</b>·<b>r</b></sup> | / Σ<sub><b>r</b></sub> w(<b>r</b>) &nbsp;&nbsp;
(or its square), &nbsp; δq<sub>x</sub> = 2π / (pN<sub>x</sub>Δx)</formula>
<ol start="5">
<li>the disc |<b>q</b>| ≤ <i>R</i> (transform pixels) set to 0, if asked;</li>
<li><b>symmetrized</b>: averaged over the operations <i>R</i><sub>m</sub> of the symmetry (rotations by 2π<i>k</i>/<i>n</i>,
<i>n</i> = 2, 3, 4, 6, and with mirrors each after the mirror about the line at angle α), Q<sub>sym</sub>(<b>q</b>) =
(1/<i>M</i>) Σ<sub>m</sub> Q(<i>R</i><sub>m</sub><b>q</b>), interpolated linearly (an operation landing outside the transform is left
out);</li>
<li>smoothed with a Gaussian of σ transform pixels; shown as is, as √Q or log₁₀ Q; kept within |<i>q</i><sub>x</sub>|,
|<i>q</i><sub>y</sub>| ≤ <i>q</i><sub>max</sub>.</li>
</ol>
<p><i>q</i> = 2π/λ (or 1/λ, π/λ, as chosen), in 1/Å or 1/nm.</p>
</how>
""",
         code=("yispm/processing/qpi.py", "yispm/processing/drift.py", "yispm/gui/drift_dialog.py",
               "yispm/gui/qpi_window.py"),
         see=("advanced.qpi", "advanced.maps")),
    page("advanced.gpa", "Geometric phase analysis (GPA)",
         "The modulations of a map — lattice, CDW, PDW, moiré — as maps of their amplitude, phase and local wave "
         "vector; strain, defects, commensurability, comparisons; against the energy; gap maps.",
         """
<p><b>Geometric phase analysis</b> (M. J. Hÿtch et al., Ultramicroscopy 74, 131 (1998); in STM: Lawler et al. 2010, Mesaros et
al., Science 333, 426 (2011)) maps the periodic modulations of a map — its atomic lattice, a charge density wave (CDW), the gap
modulation of a pair density wave (PDW), a moiré pattern — in a window of its own.</p>
<ul>
<li><m>… ▸ Image (topography, dI/dV map, gap map...)</m>: the active image window.</li>
<li><m>… ▸ Maps against the energy (grid, QPI stack)</m>: the active grid or QPI stack in real space (the map at the energy
chosen, and the curves against the energy).</li>
<li><m>… ▸ Gap map of a grid (for a PDW)</m>: Δ(r) of the active grid from its coherence peaks — each spectrum's highest point
between <i>from</i> and <i>to</i> above (E₊) and below (E₋) the centre, refined by a parabola; Δ = (E₊ − E₋)/2, Δ₊, Δ₋, the
peaks' heights and ratio.  <i>Create window</i> opens the maps; their GPA shows a PDW's modulation of the gap.</li>
</ul>
<h3>The window</h3>
<ul>
<li><b>Wave vectors</b> (a table: name, kind, |q|, period, direction, contrast — below 3: weak): the <b>Bragg peaks</b> (two,
three for hexagonal) and the strongest <b>modulations</b> inside the first Bragg ring, found at first.  A stack finds them in
all its maps together.  <b>Click the Fourier transform</b> to add or move a peak.  <b>Commensurate…</b> adds a reference exactly
Q = (m/n)·G (e.g. 2/7·G₁, 1/3·G).</li>
<li><b>σ</b> (2 periods of the longest wave at first): the spatial resolution of the maps.  <b>Adaptive references</b> (de Jong
et al., Nat. Commun. 13, 70 (2022)): where the wave vector moves away from Q (domains, strain, moiré), references on a grid
around Q keep the amplitude and phase right.</li>
<li><b>The maps</b>: <b>amplitude</b>, <b>phase</b> (−π … π, cyclic palette), <b>phase relative to the lattice</b>, the
<b>modulation alone</b> (Fourier filtered), the <b>local wave vector</b> |q|, period, direction, Δq, the
<b>commensurability</b> |q|/|G| and incommensurability.  The <b>lattice</b>: displacement, strains, dilatation, rotation.  A
<b>moiré</b>: the local <b>twist angle</b> and <b>heterostrain</b>.  The dashed frame: within 2σ of the edges, left out of
statistics.</li>
<li><b>Topological defects</b> (red +1, blue −1): points around which φ turns by ±2π — CDW vortices, lattice dislocations
(with their <b>Burgers vector</b>).</li>
<li><b>Histogram</b> of the map shown (a phase weighted by the amplitude, its circular mean and coherence).</li>
<li><b>Compare two modulations</b>: the phase of wave A against wave B (this or another map), B's lock-in made at n·Q<sub>A</sub>
so that φ<sub>B</sub> − n·φ<sub>A</sub> does not depend on the origin; their correlation and shared defects.</li>
<li><b>Against the energy</b> (a stack): the mean amplitude, its depth, the phase against the map chosen or against the map at
the <b>opposite energy</b> (a CDW's contrast reversal across E<sub>F</sub>: π).</li>
<li><b>Summary</b> (<i>Copy</i>) and <b>Create window</b> for every map, transform, histogram and curve — in the corner of
each picture, shown with the mouse over it.</li>
</ul>
<how>
<p><b>Data taken</b>: the map as displayed, <i>T</i>(<b>r</b>) (<b>r</b> in pixels, from the top-left pixel), plane subtracted;
for a stack, every map.  The wave vectors <b>Q</b> (rad/pixel) are the peaks of |FFT| refined to a fraction of a transform
pixel (or the commensurate <b>Q</b> = (<i>m</i>/<i>n</i>)<b>G</b>).</p>
<p><b>Model</b> near a peak <b>Q</b>: <i>T</i>(<b>r</b>) ≈ <i>a</i>(<b>r</b>) cos(<b>Q</b>·<b>r</b> + φ(<b>r</b>)).  <b>Lock-in</b>:</p>
<formula>A(<b>r</b>) = [ T(<b>r</b>) e<sup>−i<b>Q</b>·<b>r</b></sup> ] * g<sub>σ</sub>(<b>r</b>) = ½ a(<b>r</b>) e<sup>iφ(<b>r</b>)</sup>, &nbsp;&nbsp;
g<sub>σ</sub>(<b>r</b>) = exp(−|<b>r</b>|²/2σ²)/(2πσ²)</formula>
<p>— the part of the transform within about 1/σ of <b>Q</b>, brought to <i>q</i> = 0: σ sets the spatial resolution, and
peaks closer than about 1/σ to <b>Q</b> are taken with it.</p>
<formula>amplitude a = 2|A|, &nbsp; phase φ = arg A ∈ (−π, π], &nbsp; local wave vector <b>q</b> = <b>Q</b> + ∇φ, &nbsp; period 2π/|<b>q</b>|</formula>
<p>∇φ from the wrapped phase steps to the neighbours, ∂φ/∂<i>x</i> ≈ ½[arg(<i>A</i><sub>i+1</sub><i>A</i>*<sub>i</sub>) +
arg(<i>A</i><sub>i</sub><i>A</i>*<sub>i−1</sub>)] (no unwrapping).  Commensurability |<b>q</b>|/|<b>G</b>|; Δ<b>q</b> = <b>q</b> − <b>Q</b>.</p>
<p><b>Adaptive references</b>: the lock-in repeated with references <b>Q</b> + δ<b>Q</b> on a grid around <b>Q</b>; at each
pixel the one of largest |<i>A</i>| is kept and its amplitude corrected for the mismatch left (a fixed reference loses the
factor e<sup>−σ²|Δq|²/2</sup>).</p>
<p><b>Lattice</b> (two or three Bragg peaks <b>G</b><sub>i</sub>): φ<sub>i</sub> = −<b>G</b><sub>i</sub>·<b>u</b> gives the
displacement <b>u</b> (exactly, or by least squares from three), and the strain from the phase gradients,
∂<sub>j</sub>φ<sub>i</sub> = −Σ<sub>k</sub> G<sub>ik</sub> ∂<sub>j</sub>u<sub>k</sub>: ε<sub>xx</sub>, ε<sub>yy</sub>, ε<sub>xy</sub>, dilatation
ε<sub>xx</sub> + ε<sub>yy</sub>, rotation ω (as in [[advanced.lawler-fujita]]).  A modulation's phase <b>relative to the lattice</b>:
φ + <b>Q</b>·<b>u</b>.</p>
<p><b>Topological defects</b>: around each plaquette of 2 × 2 pixels the wrapped phase steps add up to 2π<i>w</i>,
<i>w</i> = ±1 (the winding number); kept where the modulation's amplitude around is at least a share of its typical
amplitude, away from the edges (2σ), and without unresolved ± pairs closer than a few σ.  The <b>Burgers vector</b> of a
dislocation from the windings <i>w</i><sub>i</sub> of the Bragg phases: <b>b</b> · <b>G</b><sub>i</sub> = −2π<i>w</i><sub>i</sub>.</p>
<p><b>Moiré</b> (three peaks <b>k</b><sub>i</sub> of a twisted bilayer of lattice constant <i>a</i>): for small angles
<b>k</b><sub>i</sub> = <i>T</i> <b>G</b><sub>i</sub>, <i>T</i> = θ<i>J</i> − <i>E</i> (<i>J</i> a quarter turn, <i>E</i> the heterostrain),
|<b>G</b>| = 4π/(√3 <i>a</i>); with the singular values <i>s</i><sub>1</sub> ≥ <i>s</i><sub>2</sub> of the map taking the ideal
triple onto the local <b>k</b><sub>i</sub>(<b>r</b>):</p>
<formula>d = (s<sub>1</sub> − s<sub>2</sub>)/2 = ε(1 + ν)/2, &nbsp;&nbsp; θ = √( ((s<sub>1</sub> + s<sub>2</sub>)/2)² − ε<sub>iso</sub>² ),
&nbsp; ε<sub>iso</sub> = ε(1 − ν)/2</formula>
<p>(uniaxial heterostrain ε, Poisson's ratio ν).  <b>Compare</b>: Δφ = φ<sub>B</sub> − <i>n</i>φ<sub>A</sub> (B locked in at
<i>n</i><b>Q</b><sub>A</sub>, independent of the origin); with weights <i>w</i> from the amplitudes, the circular mean
arg Σ <i>w</i> e<sup>iΔφ</sup>, the coherence <i>C</i> = |Σ <i>w</i> e<sup>iΔφ</sup>| / Σ <i>w</i> (1: the same difference
everywhere) and the circular spread √(−2 ln <i>C</i>); Pearson's correlation of |<i>A</i>| and |<i>B</i>|.  <b>Against the
energy</b>: the lock-in of every map, its mean
amplitude and phase at each <i>E</i>.</p>
<p><b>Gap map</b>: each spectrum (smoothed with a Gaussian over a few points) has its highest point between <i>from</i> and
<i>to</i> above the centre at <i>E</i><sub>+</sub> and below at <i>E</i><sub>−</sub>, each refined by the vertex of the
parabola through it and its neighbours (no value at an end of the range): Δ = (<i>E</i><sub>+</sub> −
<i>E</i><sub>−</sub>)/2, Δ<sub>+</sub> = <i>E</i><sub>+</sub> − centre, Δ<sub>−</sub> = centre − <i>E</i><sub>−</sub>, the peaks'
heights and ratio.</p>
</how>
""",
         where=("Advanced process ▸ Geometric phase analysis (GPA) ▸ Image (topography, dI/dV map, gap map...)",
                "Advanced process ▸ Geometric phase analysis (GPA) ▸ Maps against the energy (grid, QPI stack)",
                "Advanced process ▸ Geometric phase analysis (GPA) ▸ Gap map of a grid (for a PDW)"),
         code=("yispm/processing/gpa.py", "yispm/gui/gpa_dialog.py")),
    page("advanced.maps", "Spectroscopic maps",
         "Maps made of the spectra of a grid — every spectrum fitted, features and integrals, setpoint-free ratios — "
         "and the radial average of a map about points.",
         """
<p>Each tool opens a window of its own (the grid window is not changed; it keeps a copy of the spectra as shown: channel,
sweep, normalisation, lock-in calibration, processing).  A click on a map shows that point's spectrum below it.</p>
<h3>Fit every spectrum of a grid</h3>
<p><m>Advanced process ▸ Spectroscopic maps ▸ Fit every spectrum of a grid</m>: every spectrum fitted with the settings of an
<b>open fit window</b> — a gap fit or Kondo fit opened on the grid (<i>Open a gap fit / a Kondo fit on this grid</i>), or a
Nonlinear / Custom defined fit on a curve of it.  Set it up and test it there first.  <b>Starting values</b>: the result of
the point fitted just before (row by row, back and forth — always a neighbour), the fit window's, or found from each
spectrum; a fit that does not converge or ends far worse than typical is redone from its own starting values.
<b>Spectra</b>: every point, or averaged 2 × 2 … 5 × 5 first.  Progress with the time left; <i>Stop</i> keeps the fits made.
The maps: each parameter and its error, R², reduced χ², convergence; <i>Hide R² below</i>, <i>Hide fits not converged</i>.</p>
<h3>Feature and integral maps</h3>
<p><m>… ▸ Feature and integral maps of a grid</m>: up to 8 <b>measures</b> on every spectrum — the <b>value at an energy</b> (e.g.
the zero-bias conductance), the <b>mean</b> or <b>integral</b> over a range (spectral weight), a <b>peak</b> or <b>dip</b> in a range
(its energy refined by a parabola, value, prominence, full width at half prominence, area — measured on the spectrum less
the straight line joining the ends of the range; none when the extreme is at an end of the range).  Optional Gaussian
smoothing first.</p>
<h3>Setpoint-free ratio maps (Z, R)</h3>
<p><m>… ▸ Setpoint-free ratio maps (Z, R)</m>: Z(r, E) = g(r, +E) / g(r, −E) or R(r, E) = I(r, +E) / |I(r, −E)| (Kohsaka et
al., Science 315, 1380 (2007)) — a stack against E &gt; 0 that opens in a <b>QPI window</b> (its Fourier transform: the QPI of
the ratio maps).</p>
<h3>Radial average and circle cut around a point</h3>
<p><m>… ▸ Radial average and circle cut around a point</m> (an image or a grid): the mean of the map in rings about one or
several
<b>centres</b> (a click adds one, moved to the nearest maximum or minimum if wanted; several are averaged together), out to a
radius, rings of a width.  The profile ± its standard deviation and the <b>core fit</b>: f<sub>∞</sub> + A·(1 − tanh(r/ξ)),
f<sub>∞</sub> + A·e<sup>−r/ξ</sup> or f<sub>∞</sub> + A·e<sup>−r²/2ξ²</sup> — ξ with its error (about a vortex: the core size, close
to the coherence length).  A grid: also <i>against the distance and the energy</i> (a line spectroscopy window).</p>
<p><b>Circle cut</b> (<i>Profile</i>: Circle cut): the map along a circle of the radius chosen about the centres, against
the angle (0° along +X, counter-clockwise), interpolated linearly, averaged across the <i>Width</i> (radially) and over the
centres, ± the standard deviation of the samples; the strongest angular harmonic (cos nθ: an n-fold pattern) is given.
Of a grid also every map: the signal against the angle and the energy (a line spectroscopy window).</p>
<h3>Iso-surface (3D)</h3>
<p><m>… ▸ Iso-surface (3D)</m> (a grid or a QPI stack): the surface where the signal equals the <i>Level</i>, in the box of
X, Y and the energy — the 3D counterpart of the contour lines of a map, e.g. a constant-conductance surface, or the
dispersion surface of a QPI stack.  Traced by marching tetrahedra (each cell of eight points split into six tetrahedra,
each crossed by a triangle or a quadrilateral where the level separates its corners, the points by linear
interpolation) on the stack as shown, reduced to at most <i>Size</i> points along each side; drawn shaded, the triangles
from the farthest to the nearest.  Drag to turn and tilt, the wheel zooms; <i>Copy picture</i>, <i>Save picture</i>.</p>
<how>
<p><b>Data taken</b>: the spectra of the grid as shown, <i>g</i>(<b>r</b>, <i>E</i><sub>k</sub>) (channel, sweep,
normalisation, calibration and processing included), <b>r</b> the grid points.</p>
<p><b>Fit maps</b>: each spectrum fitted as in the fit window chosen ([[advanced.gap]], [[advanced.kondo]],
[[advanced.nonlinear]], [[advanced.custom]]), the points visited row by row, back and forth, so that each starts from a
neighbour's result.  <i>Average k × k</i>: <i>g</i>′(<b>R</b>, <i>E</i>) = mean of the <i>k</i>² spectra of block <b>R</b>.  A fit
that does not converge, or ends with a reduced χ² far above the typical one, is redone from its own starting values.</p>
<p><b>Feature maps</b>, on each spectrum (optionally smoothed with a Gaussian), over the range [<i>E</i><sub>1</sub>,
<i>E</i><sub>2</sub>]:</p>
<formula>value at E<sub>0</sub>: g(E<sub>0</sub>) (linear interpolation) &nbsp;&nbsp; mean: ⟨g⟩<sub>[E1, E2]</sub> &nbsp;&nbsp; integral:
∫<sub>E1</sub><sup>E2</sup> g dE (trapezoids)</formula>
<p><b>Peak</b> (dip): on <i>g</i> less the straight line <i>L</i>(<i>E</i>) joining its values at <i>E</i><sub>1</sub> and
<i>E</i><sub>2</sub>, the highest (lowest) point, its energy refined by the vertex of the parabola through it and its
neighbours; prominence = <i>g</i> − <i>L</i> there; full width at half prominence (crossings interpolated linearly); area =
∫(<i>g</i> − <i>L</i>) d<i>E</i> over the range; no value when the extreme is at an end of the range.</p>
<p><b>Ratio maps</b>: <i>Z</i>(<b>r</b>, <i>E</i>) = <i>g</i>(<b>r</b>, +<i>E</i>) / <i>g</i>(<b>r</b>, −<i>E</i>), <i>R</i>(<b>r</b>,
<i>E</i>) = <i>I</i>(<b>r</b>, +<i>E</i>) / |<i>I</i>(<b>r</b>, −<i>E</i>)| for <i>E</i> &gt; 0, −<i>E</i> interpolated linearly
between the energies measured.</p>
<p><b>Radial average</b> about the centres <b>c</b><sub>m</sub> (each optionally moved to the nearest maximum or minimum):
each pixel's physical distance <i>d</i> = √((Δ<i>i</i>·Δ<i>x</i>)² + (Δ<i>j</i>·Δ<i>y</i>)²) puts it in ring
<i>b</i> = ⌊<i>d</i>/width⌋ (<i>d</i> ≤ <i>r</i><sub>max</sub>); for each ring, over the pixels of all centres, the mean
distance, the mean value <i>f̄</i><sub>b</sub> and its standard deviation.  The core fits (nonlinear least squares on the
ring means, equal weights, ξ &gt; 0; ξ starting where the profile is halfway between its centre and far values) give ξ
with its error from the covariance: <i>f</i><sub>∞</sub> + <i>A</i>(1 − tanh(<i>r</i>/ξ)), <i>f</i><sub>∞</sub> +
<i>A</i> e<sup>−r/ξ</sup>, <i>f</i><sub>∞</sub> + <i>A</i> e<sup>−r²/2ξ²</sup>.</p>
<p><b>Why ratios are setpoint-free</b>: a dI/dV map taken with the feedback opened at (V<sub>s</sub>, I<sub>s</sub>) is g(r, E) =
e·I<sub>s</sub>·N(r, E) / ∫₀<sup>eVs</sup> N(r, ε) dε — the factor in front changes from point to point with the local
integrated density of states (the "setpoint effect", which can imprint false contrast).  It is the same at +E and −E,
so it cancels in Z and R.</p>
</how>
""",
         where=("Advanced process ▸ Spectroscopic maps ▸ Fit every spectrum of a grid",
                "Advanced process ▸ Spectroscopic maps ▸ Feature and integral maps of a grid",
                "Advanced process ▸ Spectroscopic maps ▸ Setpoint-free ratio maps (Z, R)",
                "Advanced process ▸ Spectroscopic maps ▸ Radial average and circle cut around a point",
                "Advanced process ▸ Spectroscopic maps ▸ Iso-surface (3D)"),
         code=("yispm/processing/spectral_maps.py", "yispm/gui/spectral_maps_dialog.py")),
    page("advanced.force", "Frequency shift deconvolution (ncAFM)",
         "The tip–sample force, energy and force gradient from a frequency shift curve Δf(z): Sader–Jarvis, matrix "
         "method, small and large amplitude.",
         """
<p><m>Advanced process ▸ Frequency shift deconvolution</m> (a window of Δf(Z) curves) finds the tip–sample force of an FM-AFM
frequency shift curve, in a panel beside the window (Δf as measured, as deconvolved and recomputed from the force; the force,
energy or force gradient).  <i>Create window</i>: force, energy, force gradient and both Δf against Z.</p>
<ul>
<li>The <b>cantilever</b> — f₀, k, the amplitude (zero-to-peak or peak-to-peak) — read from the file when written there,
else typed.</li>
<li>The curve: its Z (closest approach, or the oscillation's centre: z = Z − a), which end is far from the surface, the
<b>long-range Δf subtracted</b> — the far end's, a value, an <b>off-site curve</b> (the same Δf(Z) measured over the bare
surface beside the atom or molecule: another curve of the window or of another window of Δf(Z) curves; the most reliable)
or a <b>power law</b> A/(z − z₀)ⁿ fitted to the far part of the curve (the van der Waals background, extrapolated; drawn
dashed on Δf): the force found is then the short-range force —, Δf beyond the curve (0, or an exponential fitted to its
far 20 %), a Savitzky–Golay smoothing.</li>
<li>The <b>check</b>: the Δf of the force recovered against the curve (rms misfit) — a few % or more: the method does not
suit the amplitude.</li>
<li>The <b>inflection point test</b> (Sader et al., Nat. Nanotechnol. 2018), automatic: at each inflection point of the force,
S = (z<sub>inf</sub>²/4)·F‴/F′ (z from the closest approach).  Green — <i>passed</i>: valid at this amplitude; red —
<i>FAILED</i>: the amplitude lies in the forbidden zone √(−F′/F‴) ≲ a ≲ z<sub>inf</sub>/2, the force closer than
z<sub>inf</sub> − 2a may be an artefact, and the amplitudes to measure again with are given.  The inflection points are
circled on the force.  Forces alike at two amplitudes are robust.</li>
<li><b>Fit the force</b>: a <b>Morse</b> or <b>Lennard-Jones</b> force fitted to the force recovered (over the curve, or up
to a Z typed): the well depth (eV), the equilibrium Z, the decay length, the strongest attraction; drawn dashed on the force
(its potential on the energy) and added to <i>Create window</i>.  The same laws are in the Nonlinear curve fit
(category <i>Interatomic forces</i>) for any F(z) or U(z) curve.</li>
</ul>
<h3>Methods</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Sader–Jarvis</b></td><td>any amplitude (Appl. Phys. Lett. 84, 1801 (2004)): F(z) = 2k ∫<sub>z</sub><sup>∞</sup>
[(1 + √a/(8√(π(t − z))))·Ω(t) − a<sup>3/2</sup>/√(2(t − z))·dΩ/dt] dt, Ω = Δf/f₀.</td></tr>
<tr><td valign="top"><b>Matrix method</b></td><td>the forward relation discretised and inverted (Giessibl 2001; exact to first order;
amplifies noise: smooth Δf; at most 4000 points).</td></tr>
<tr><td valign="top"><b>Small amplitude</b></td><td>a ≪ the decay length: k<sub>ts</sub> = 2k·Ω, F = 2k ∫ Ω dt.</td></tr>
<tr><td valign="top"><b>Large amplitude</b></td><td>a ≫ the decay length: F(z) = −√2·k·a<sup>3/2</sup> ∫ (dΩ/dt)/√(t − z) dt.</td></tr>
</table>
<how>
<p>To first order (Giessibl 1997), the force F shifts the frequency by Δf(z)/f₀ = −(1/(π·a·k))·∫₋₁¹ F(z + a(1 + u))·u/√(1 −
u²) du — a weighted average of the force over the oscillation.  Deconvolution inverts this relation.  Some force laws escape
the measurement at some amplitudes (Sader et al., Nat. Nanotechnol. 13, 1088 (2018)): compare two amplitudes when in
doubt.</p>
<p><b>Data taken</b>: the Δf(<i>Z</i>) curve as plotted, sorted from the surface outwards; <i>z</i> = <i>Z</i> (closest
approach) or <i>Z</i> − <i>a</i> (oscillation centre given); <i>a</i> zero-to-peak (half the peak-to-peak value), <i>f</i><sub>0</sub>,
<i>k</i>.  <b>Preparation</b>: the long-range part subtracted — Δf at the far end, a value, an off-site curve interpolated
linearly at the same <i>Z</i>, or the power law <i>A</i>/(<i>z</i> − <i>z</i><sub>0</sub>)<sup>n</sup> fitted to the far part —;
optionally a Savitzky–Golay smoothing; beyond the curve, 0 or an exponential fitted to its far 20 %.  Ω = Δf/<i>f</i><sub>0</sub>.</p>
<p><b>Sader–Jarvis</b>, on an evenly spaced grid of step Δ<i>t</i> (the curve interpolated onto it): the integrals are
trapezoid sums, dΩ/d<i>t</i> central differences, and the singular first interval [<i>z</i>, <i>z</i> + Δ<i>t</i>] done analytically with Ω and
dΩ/d<i>t</i> constant, adding</p>
<formula>2k [ Ω(z) Δt + (√a/4) Ω(z) √(Δt/π) − a<sup>3/2</sup> √(2Δt) · dΩ/dt ]</formula>
<p>The energy <i>U</i>(<i>z</i>) = 2<i>k</i> ∫<sub>z</sub><sup>∞</sup> Ω(<i>t</i>)[(<i>t</i> − <i>z</i>) + (√<i>a</i>/4)√((<i>t</i> − <i>z</i>)/π) +
<i>a</i><sup>3/2</sup>/√(2(<i>t</i> − <i>z</i>))] d<i>t</i>.  <b>Matrix method</b>: the forward relation discretised — the force linear
between the points, the integral over the oscillation done exactly — gives <i>W F</i> = π<i>a k</i> Ω with <i>W</i> upper
triangular (each Δf depends on the forces at and beyond its <i>z</i>), solved directly by back substitution.  Other
methods: <i>U</i>(<i>z</i>) = ∫<sub>z</sub><sup>∞</sup> <i>F</i> d<i>t</i>; the force gradient <i>k</i><sub>ts</sub> =
−d<i>F</i>/d<i>z</i>.</p>
<p><b>Check</b>: Δf<sub>back</sub> = the forward relation applied to the force found; misfit = rms(Δf<sub>back</sub> − Δf) /
(max Δf − min Δf), over the points with <i>z</i> ≤ <i>z</i><sub>end</sub> − 2<i>a</i> (farther, the oscillation leaves the
curve).  <b>Inflection point test</b>: at each inflection point <i>z</i><sub>inf</sub> of <i>F</i>, the
local fit <i>F</i><sub>0</sub> + <i>F</i><sub>1</sub>(<i>z</i> − <i>z</i><sub>inf</sub>) + <i>F</i><sub>3</sub>(<i>z</i> − <i>z</i><sub>inf</sub>)³/6
gives <i>S</i> = (<i>z</i><sub>inf</sub>²/4)·<i>F</i><sub>3</sub>/<i>F</i><sub>1</sub> and <i>L</i><sub>inf</sub> =
√(−<i>F</i><sub>1</sub>/<i>F</i><sub>3</sub>): passed if <i>S</i> ≳ −1 or the jump <i>L</i><sub>inf</sub>|<i>F</i><sub>1</sub>| ≪ max|<i>F</i>|;
else the amplitudes <i>L</i><sub>inf</sub> ≲ <i>a</i> ≲ <i>z</i><sub>inf</sub>/2 are forbidden.  <b>Force laws</b> (fitted by
Levenberg–Marquardt): Morse <i>F</i> = −(2<i>E</i>/λ)(e<sup>−(z − ze)/λ</sup> − e<sup>−2(z − ze)/λ</sup>), Lennard-Jones <i>F</i> =
(12<i>E</i>/<i>d</i>)((<i>d</i><sub>e</sub>/<i>d</i>)<sup>12</sup> − (<i>d</i><sub>e</sub>/<i>d</i>)<sup>6</sup>), <i>d</i> = <i>z</i> − <i>z</i><sub>0</sub>.</p>
</how>
""",
         where=("Advanced process ▸ Frequency shift deconvolution",),
         code=("yispm/processing/force_deconvolution.py", "yispm/gui/force_dialog.py")),
    page("advanced.kpfm", "KPFM analysis",
         "The contact potential difference from Δf(V) parabolas — one curve, several, a line or a grid map.",
         """
<p><m>Advanced process ▸ KPFM analysis</m> (ncAFM): each Δf(V) curve of Kelvin probe force spectroscopy is fitted by a
parabola, in a panel of its own:</p>
<formula>Δf = c₀ + c₁·V + c₂·V² = −(f₀/(4k))·∂²C/∂z²·(V − V*)² + Δf*</formula>
<p>V<sub>CPD</sub> = V* (bias on the sample) or −V* (bias on the tip), with its standard error, Δf*, the curvature, R² and — with f₀
and k — ∂²C/∂z².  Curves that open upwards, have too few points or a vertex outside the range are flagged.  <i>Range</i>: the
biases fitted.</p>
<ul>
<li><b>One curve</b>: the curve, its parabola and V*.</li>
<li><b>Several curves</b> (a window of curves, or the files selected in the data browser): a table of every V<sub>CPD</sub> and a
<b>map</b>, one pixel per curve in their order (<i>Columns</i>: a raster folded into rows).</li>
<li><b>A line spectroscopy</b>: V<sub>CPD</sub> along the line.  <b>A grid</b>: the <b>V<sub>CPD</sub> map</b> with a line cut and its
profile, statistics.</li>
<li><b>Compare forward and backward</b> (curves measured both ways): both sweeps fitted, the <b>hysteresis</b>
V<sub>CPD</sub>(fwd) − V<sub>CPD</sub>(bwd) in the table and the summary, both curves and parabolas drawn.</li>
<li><b>Detect charging steps</b>: the jumps of Δf(V) where an electron hops (larger than a number of times the noise: lower,
more sensitive) marked by dashed lines, each branch — a charge state — fitted by its own parabola (its V<sub>CPD</sub> in the
graph's title); the steps of every curve in the table.</li>
<li><b>Profile against</b> the curve number or the <b>tip height</b> (the first height and the step typed: curves measured
one step apart), the profile showing V<sub>CPD</sub>, Δf*, the curvature or ∂²C/∂z² — e.g. V<sub>CPD</sub>(z) and
∂²C/∂z²(z); the heights in the table and in <i>Create window</i>.</li>
</ul>
<p>A click on the map or a row shows that curve with its parabola.  <i>Create window</i>: the curve with its parabola, the
V<sub>CPD</sub> map as an image window (V<sub>CPD</sub>, σ, Δf*, curvature, R², ∂²C/∂z² as channels), V<sub>CPD</sub> along a
line.</p>
<how>
<p>The electrostatic force between tip and sample is F = ½·∂C/∂z·(V − V<sub>CPD</sub>)², so Δf depends on V as a parabola
whose vertex is at the contact potential difference.</p>
<p><b>Data taken</b>: each Δf(<i>V</i>) curve as plotted, its <i>n</i> points inside the <i>Range</i>.  <b>Fit</b>: Δf =
<i>c</i><sub>0</sub> + <i>c</i><sub>1</sub><i>V</i> + <i>c</i><sub>2</sub><i>V</i>² by linear least squares (the bias centred and scaled
for accuracy), Cov(<b>c</b>) = <i>s</i>²(<i>A</i>ᵀ<i>A</i>)<sup>−1</sup>, <i>s</i>² = RSS/(<i>n</i> − 3); then</p>
<formula>V* = −c<sub>1</sub> / (2c<sub>2</sub>), &nbsp;&nbsp; Δf* = c<sub>0</sub> − c<sub>1</sub>²/(4c<sub>2</sub>), &nbsp;&nbsp; ∂²C/∂z² =
−4k c<sub>2</sub> / f<sub>0</sub></formula>
<formula>σ<sub>V*</sub>² = (∂V*/∂c<sub>1</sub>)² Var c<sub>1</sub> + 2 (∂V*/∂c<sub>1</sub>)(∂V*/∂c<sub>2</sub>) Cov(c<sub>1</sub>, c<sub>2</sub>) +
(∂V*/∂c<sub>2</sub>)² Var c<sub>2</sub>, &nbsp; ∂V*/∂c<sub>1</sub> = −1/(2c<sub>2</sub>), &nbsp; ∂V*/∂c<sub>2</sub> = c<sub>1</sub>/(2c<sub>2</sub>²)</formula>
<p><i>V</i><sub>CPD</sub> = <i>V</i>* (bias on the sample) or −<i>V</i>* (bias on the tip); R² as in [[advanced.fit-results]].
Flagged: <i>c</i><sub>2</sub> &gt; 0 (opening upwards), too few points, <i>V</i>* outside the range.  Hysteresis:
<i>V</i><sub>CPD</sub>(forward) − <i>V</i><sub>CPD</sub>(backward).</p>
<p><b>Charging steps</b>: with <i>d</i><sub>k</sub> = Δf<sub>k+1</sub> − Δf<sub>k</sub> (bias ascending) less their running median over
7 (the parabola's own slope), <i>r</i><sub>k</sub>, and the noise σ̂ = 1.4826 · MAD(<i>r</i>), a step is where |<i>r</i><sub>k</sub>| &gt;
threshold × σ̂ (at most one in 3 points); each branch between steps gets its own parabola.</p>
</how>
""",
         where=("Advanced process ▸ KPFM analysis",),
         code=("yispm/processing/kpfm.py", "yispm/gui/kpfm_dialog.py")),
    page("advanced.mfm", "Magnetic force microscopy (MFM)",
         "The tools of MFM images: force gradient, lift height shift and difference, cantilever tilt, stray field "
         "simulation, tip transfer function, magnetic / non-magnetic separation, domain analysis.",
         """
<p><m>Advanced process ▸ Magnetic force microscopy</m> holds eight tools for the active image window (an MFM image of
the lift pass: phase, frequency shift, amplitude, or a field or force gradient computed from it).  Each window takes a
<i>Channel</i> of the image (as processed), shows it and the result side by side, and <i>Create window</i> opens the
result in a new window; each window's <i>Help</i> summarises its use.  The tools that work with lengths need an image
whose size is in metres.</p>
<ul>
<li><m>Force gradient</m>: the signal — phase (degrees or radians), frequency shift, amplitude; guessed from the channel's
unit — as the force gradient F′ = ∂F<sub>z</sub>/∂z, or F′/μ<sub>0</sub>, from the cantilever (k, Q, f<sub>0</sub>,
A<sub>0</sub>), its <i>Reference</i> (no force) and <i>Sign</i> convention.</li>
<li><m>Lift height shift</m>: the image at a lift height <i>Δz</i> higher (blurred) or lower (sharpened, its gain capped by
the <i>Noise limit</i>).</li>
<li><m>Lift height difference</m>: how much higher a second image of the area was measured (its mismatch against Δz in a
graph; a scale factor fitted if asked); <i>Create window</i>: this image moved by Δz and the difference.</li>
<li><m>Cantilever tilt correction</m>: the asymmetry of a tip tilted by an <i>Angle</i> along X or Y removed (or added to a
simulated image), for a point-charge or point-dipole tip.</li>
<li><m>Stray field simulation</m>: H<sub>z</sub>, H<sub>x</sub>, ∂H<sub>z</sub>/∂z, ∂²H<sub>z</sub>/∂z², or the force / force
gradient on a tip (point charge, point dipole, magnetised bar), at a <i>Height</i> above perpendicular media (the domains
read from the image: above its median or 0, inside its mask, or its values), longitudinal media (bits along X) or a
current stripe — on the image's frame and pixels.</li>
<li><m>Tip transfer function</m>: estimated from this image of a reference sample and its calculated field (another image
window, e.g. from the Stray field simulation), or used to recover the field from this image.</li>
<li><m>Magnetic and non-magnetic signals</m>: with a second image of opposite tip (or sample) magnetisation, aligned onto
this one (<i>Align on</i>: best the topography of the same scans): the magnetic part and the rest (electrostatic,
topographic crosstalk).</li>
<li><m>Domain analysis</m>: the domains split at a <i>Level</i> (median, Otsu, zero, mean) after <i>Smoothing</i>; the up /
down share, wall length and density, domain width, period, domains and bubbles (skyrmions); <i>Copy results</i>,
<i>Set as mask</i>, <i>Create window</i> (the domains and the power spectrum).</li>
</ul>
<how>
<p><b>Data taken</b>: the channel chosen, as processed, z(x, y) in SI units, pixels p<sub>x</sub>, p<sub>y</sub>; wave numbers
<b>k</b> = (k<sub>x</sub>, k<sub>y</sub>) of its discrete Fourier transform (rad/m), k = |<b>k</b>|.  Filters act on the image
extended by its mirror images (no streaks from its edges) unless said otherwise.</p>
<p><b>Force gradient</b> (Δ: the signal less its reference; s = ±1 the sign):</p>
<formula>phase: F′ = s·(k<sub>c</sub>/Q)·Δφ (rad); &nbsp; frequency: F′ = s·2k<sub>c</sub>·Δf/f<sub>0</sub>; &nbsp; amplitude: F′ =
s·3√3·k<sub>c</sub>·ΔA/(2A<sub>0</sub>Q)</formula>
<p>(k<sub>c</sub> the spring constant; the amplitude formula for detection at the steepest point of the resonance); then
F′/μ<sub>0</sub> (A²/m) or F′/(μ<sub>0</sub>p<sub>x</sub>p<sub>y</sub>) if chosen.</p>
<p><b>Lift height</b>: a field above its sources is a sum of waves decaying as e<sup>−k z</sup>, so</p>
<formula>Δz &gt; 0: Z′(<b>k</b>) = Z(<b>k</b>)·e<sup>−kΔz</sup>; &nbsp; Δz &lt; 0: Z′(<b>k</b>) = Z(<b>k</b>)·e<sup>−k|Δz|</sup> /
(e<sup>−2k|Δz|</sup> + α)</formula>
<p>(the regularised inverse of the move away: e<sup>k|Δz|</sup> where the signal is strong, at most 1/(2√α)).  <b>Difference</b>:
with N, F the transforms of this image and the second one (means taken away, Hann window), minimise over Δz</p>
<formula>R(Δz) = Σ<sub>k≠0</sub> |s·e<sup>−kΔz</sup>N − F|² / Σ|F|², &nbsp; s = 1, or s = Re Σ(e<sup>−kΔz</sup>N)*F / Σ|e<sup>−kΔz</sup>N|²</formula>
<p>on 241 values of Δz, refined by a parabola through the best three.</p>
<p><b>Cantilever tilt</b>: a tip whose axis <b>n</b> = (sin θ, cos θ) leans along the axis a senses derivatives along
<b>n</b>; for a wave decaying as e<sup>−kz</sup>, ∂/∂n = −k·(cos θ − i·sin θ·k<sub>a</sub>/k) instead of −k.  With p
derivatives (point charge 2, point dipole 3):</p>
<formula>T(<b>k</b>) = (cos θ − i·sin θ·k<sub>a</sub>/k)<sup>p</sup>; &nbsp; add: Z·T; &nbsp; remove: Z·T* / max(|T|², g²)</formula>
<p>(g = <i>Smallest gain</i>).</p>
<p><b>Stray fields</b>.  Perpendicular media of thickness d, m<sub>z</sub> = ±1 times M<sub>s</sub> (domain walls widened to
tanh(πx/δ) by a convolution with the normalised 1/cosh²(πr/δ)):</p>
<formula>H<sub>z</sub>(<b>k</b>) = (M<sub>s</sub>/2)·m(<b>k</b>)·e<sup>−kh</sup>·(1 − e<sup>−kd</sup>), &nbsp; ∂H<sub>z</sub>/∂z = −k H<sub>z</sub>,
&nbsp; ∂²H<sub>z</sub>/∂z² = k² H<sub>z</sub>, &nbsp; H<sub>x</sub> = −i (k<sub>x</sub>/k) H<sub>z</sub></formula>
<p>(the surface charges ±M<sub>s</sub> of its two faces; periodic over the image).  Longitudinal media: bits of lengths a, b
magnetised along ±x (M<sub>r</sub>), transitions M<sub>x</sub> ∝ arctan(x/a<sub>t</sub>); the volume charges −∂M<sub>x</sub>/∂x
give for each wave k of the period (M(k) the square wave's coefficient × e<sup>−|k|a<sub>t</sub></sup>)</p>
<formula>H<sub>z</sub>(k) = −(i·sgn k/2)·M(k)·e<sup>−|k|h</sup>(1 − e<sup>−|k|d</sup>), &nbsp; H<sub>x</sub>(k) = −½·M(k)·e<sup>−|k|h</sup>(1 −
e<sup>−|k|d</sup>)</formula>
<p>A current stripe of width w carrying I along +y (the sum of the fields of line currents across it):</p>
<formula>H<sub>z</sub> = I/(4πw)·ln[((x − w/2)² + h²)/((x + w/2)² + h²)], &nbsp; H<sub>x</sub> = I/(2πw)·[atan((x + w/2)/h) − atan((x −
w/2)/h)]</formula>
<p>and the derivatives of H<sub>z</sub> in h exactly.  <b>Tip response</b>: point charge q: F = μ<sub>0</sub>q H<sub>z</sub>, F′ =
μ<sub>0</sub>q ∂H<sub>z</sub>/∂z; point dipole m: F = μ<sub>0</sub>m ∂H<sub>z</sub>/∂z, F′ = μ<sub>0</sub>m ∂²H<sub>z</sub>/∂z²; a bar of
cross-section b<sub>x</sub> × b<sub>y</sub> and length L magnetised along z (M) — charges ±M on its two ends —:</p>
<formula>F = μ<sub>0</sub>M b<sub>x</sub>b<sub>y</sub>·⟨H<sub>z</sub>(h) − H<sub>z</sub>(h + L)⟩, &nbsp; F′ the same with ∂H<sub>z</sub>/∂z</formula>
<p>⟨⟩ the average over the end face (a box of b<sub>x</sub> × b<sub>y</sub>).</p>
<p><b>Tip transfer function</b>: M(<b>k</b>) = T(<b>k</b>)·H(<b>k</b>) for the image M of a reference and its field H (means taken
away, Hann window), estimated by Wiener deconvolution, and the field recovered from an image with it:</p>
<formula>T = M·H* / (|H|² + α·max|H|²), &nbsp; H = M·T* / (|T|² + α·max|T|²)</formula>
<p>T is shown as an image (its inverse transform, centred: the response to a point of field) and as |T| averaged in rings of
k; T(0), not measurable (the means were taken away), is the mean of its four nearest values.</p>
<p><b>Separation</b>: B aligned onto A — the peak of the normalised cross-correlation (means taken away, Hann windows,
sub-pixel by a parabola) of the channel chosen to align on (e.g. the topography, which keeps its sign), or of A with B and
with −B, the higher peak (the part that dominates the images decides; with neither dominating, align on the topography)
—, then magnetic = (A − B)/2 and the rest = (A + B)/2.</p>
<p><b>Domains</b>: the image smoothed (Gaussian), split at the level into up / down, specks under the smallest size joined to
their surroundings.  The wall length is the total variation of m = ±1 (smoothed by 1 pixel):</p>
<formula>L = ½ Σ |∇m| p<sub>x</sub>p<sub>y</sub>, &nbsp; wall density L/A, &nbsp; domain width w = A/L (stripe domains: their width; the
period 2w)</formula>
<p>the period also 2π/k<sub>peak</sub> from the radially averaged power spectrum (plane subtracted, Hann window; the peak refined
by a parabola); domains by connected components; bubbles: the domains of the minority phase not touching the edge, their
equivalent diameters 2√(A/π).</p>
</how>
<tip>Convert the phase to a force gradient first, then compare it with a simulation of the same quantity.  The lift height
used in a simulation is the scan's lift plus the depth of the tip's effective magnetic charge — Lift height difference
on two images taken at known lifts measures it.  Remove the cantilever tilt before measuring domain walls.</tip>
""",
         where=("Advanced process ▸ Magnetic force microscopy ▸ Force gradient",
                "Advanced process ▸ Magnetic force microscopy ▸ Lift height shift",
                "Advanced process ▸ Magnetic force microscopy ▸ Lift height difference",
                "Advanced process ▸ Magnetic force microscopy ▸ Cantilever tilt correction",
                "Advanced process ▸ Magnetic force microscopy ▸ Stray field simulation",
                "Advanced process ▸ Magnetic force microscopy ▸ Tip transfer function",
                "Advanced process ▸ Magnetic force microscopy ▸ Magnetic and non-magnetic signals",
                "Advanced process ▸ Magnetic force microscopy ▸ Domain analysis"),
         code=("yispm/processing/mfm.py", "yispm/gui/mfm_tools.py"),
         see=("process.mask", "advanced.kpfm")),
    page("advanced.nanomechanics", "Nanomechanical analysis",
         "Force curves and force maps: conversion, cantilever calibration, Young's modulus (Hertz, cone, pyramid, "
         "punch, thin films, DMT, JKR), Oliver–Pharr, adhesion and unbinding, polymer stretching, dynamic force "
         "spectroscopy, energy dissipation, viscoelasticity (Ting, relaxation, creep, microrheology), force volume maps.",
         """
<p><m>Advanced process ▸ Nanomechanical analysis</m> holds twelve tools for AFM force curves — windows of curves of the
cantilever's deflection (in N, m or V) against the height Z of its base (m), approach (forward) and retract (backward) —,
for curves against the time, and for force maps (grids of such curves).  Each tool is a window of its own beside the data
window (not changed): its settings on the left, the results below them (<i>Copy results</i>), its graphs on the right
(each with <i>Create window</i> in its corner while the mouse is over it), <i>Create window</i> for the main result,
<i>Help</i>.  The menu items are greyed for the windows a tool does not work on.</p>
<h3>The shared settings of force curves</h3>
<p>The force-curve tools share — and keep for the next time — the <b>curve</b> (the deflection or force found by its name
and unit), the <b>spring constant k</b> and the <b>deflection sensitivity</b> S (InvOLS, for a deflection in volts) —
those written in the file first —, the <b>baseline</b> (an offset, or an offset and a tilt, fitted to the far part of each
segment), the <b>contact point</b> method and the <b>tip</b> (radius, half-angle, punch radius, film thickness, Poisson
ratio).  With k unknown, a force in N is used without the bending correction.</p>
<ul>
<li><m>… ▸ Force curve conversion</m>: the force against the tip–sample separation, the indentation or the tip
position (approach and retract).</li>
<li><m>… ▸ Cantilever calibration</m>: the deflection sensitivity from a curve on a hard sample; the spring constant from
the thermal noise spectrum (a window against the frequency: PSD in m²/Hz or ASD in m/√Hz) or by Sader's method (plan
width, length, f₀, Q, the fluid).  <i>Use for the tools</i> makes the value the tools' own.</li>
<li><m>… ▸ Elastic modulus</m>: the Young's modulus of a contact model fitted to the approach (or DMT / JKR to the retract),
the elasticity spectrum E(δ), the contact and sample stiffness, the tip radius from a known modulus, Tabor's parameter;
<i>All curve windows</i>: the moduli of every window with the same curve, in a window (then Statistics for their
distribution).</li>
<li><m>… ▸ Unloading analysis (Oliver–Pharr)</m>: contact stiffness, contact depth and area, reduced and Young's moduli,
hardness, for Berkovich, Vickers, cube-corner, conical, spherical and flat tips.</li>
<li><m>… ▸ Adhesion and unbinding events</m>: pull-off force and distance, work of adhesion, detachment distance, the
unbinding events (rupture force, distance, slope, loading rate), the work of adhesion w of JKR and DMT; <i>Events of all
curve windows</i> opens the rupture forces of every window against their loading rates.</li>
<li><m>… ▸ Polymer stretching (WLC / FJC)</m>: worm-like chain (Marko–Siggia, Bouchiat), extensible WLC, freely jointed
chain (and extensible) fitted to the stretch before an event, and the contour length transform (histogram).</li>
<li><m>… ▸ Dynamic force spectroscopy</m>: Bell–Evans and Dudko–Hummer–Szabo fits of rupture forces against loading
rates (a window of curves: N against N/s).</li>
<li><m>… ▸ Energy dissipation</m>: dissipated energy, work of indentation, elastic work, work of adhesion, plasticity
index (also of every window at once).</li>
<li><m>… ▸ Viscoelastic fit (Ting)</m>: a relaxation modulus fitted to approach and retract (<i>Fit</i>).</li>
<li><m>… ▸ Stress relaxation and creep</m>: the hold segment against the time (a force: relaxation; an indentation:
creep), its moduli and times.</li>
<li><m>… ▸ Microrheology (oscillations)</m>: storage and loss moduli and loss tangent from oscillations at several
frequencies (one window each), the structural damping model.</li>
<li><m>… ▸ Force volume maps</m>: maps of every curve of a force map (<i>Compute</i>); <i>Create window</i> opens them
as the channels of an image.</li>
</ul>
<how>
<p><b>Preparation.</b>  The force F = k·d from the deflection d (d = S·U from volts).  The end of the approach where the
force is highest is the sample's; the push coordinate p = ±(Z − Z₀) grows towards it.  The baseline (polynomial of order
0 or 1 in p over the far fraction of the travel) is subtracted; its residual's standard deviation is the noise σ.  The tip
position is x = p − d, the indentation δ = x − x<sub>c</sub>, the separation s = x<sub>c</sub> − x.</p>
<p><b>Contact point x<sub>c</sub>.</b>  <i>Threshold</i>: the first point (from the far side) above n·σ for good, moved back
to where F crosses zero.  <i>Ratio of variances</i>: the largest var(F after)/var(F before) over windows of N points, searched
before half the largest force.  <i>Fit</i>: the x<sub>c</sub> of the least squares of 0 before contact and
a(x − x<sub>c</sub>)<sup>n</sup> after, over the points and refined between them.</p>
<p><b>Contact models</b> (E* = E/(1 − ν²), the tip rigid; R radius, α half-angle, a punch radius, h film thickness):</p>
<formula>F = 4/3·E*·√R·δ<sup>3/2</sup> &nbsp; F = 2/π·E*·tan α·δ² &nbsp; F = 0.7453·E*·tan α·δ² &nbsp; F = 2a·E*·δ</formula>
<p>The sphere at any depth: δ = (a/2)·ln((R + a)/(R − a)), F = E*·[(a² + R²)/2·ln((R + a)/(R − a)) − aR] in the contact
radius a.  Thin films: Hertz × (1 + c₁χ + c₂χ² + c₃χ³ + c₄χ⁴), χ = √(Rδ)/h (Dimitriadis, bonded or free); the cone
× (1 + ζ·2tanα/π²·δ/h + 16ζ²tan²α·δ²/h²), ζ = 1.7795 bonded, 0.388 free.  For each contact point E solves a linear least
squares; x<sub>c</sub> is searched about the detected one.  DMT: F = 4/3·E*·√R·δ<sup>3/2</sup> − F<sub>ad</sub> on the
retract.  JKR (K = 4E*/3, w the work of adhesion, along its stable branch):</p>
<formula>F = K·a³/R − √(6πwK·a³), &nbsp; δ = a²/R − (2/3)·√(6πw·a/K), &nbsp; F<sub>pull-off</sub> = (3/2)·πwR</formula>
<p>Elasticity spectrum E(δ) = (1 − ν²)·F/g(δ) point by point; Tabor's μ = (R·w²/(E*²·z₀³))<sup>1/3</sup>, z₀ = 0.3 nm.
Sample stiffness k<sub>s</sub> = k<sub>eff</sub>·k/(k − k<sub>eff</sub>), k<sub>eff</sub> the slope dF/dp.</p>
<p><b>Oliver–Pharr.</b>  F = α(h − h<sub>f</sub>)<sup>m</sup> fitted to the unloading between two fractions of
F<sub>max</sub>:</p>
<formula>S = αm(h<sub>max</sub> − h<sub>f</sub>)<sup>m−1</sup>, &nbsp; h<sub>c</sub> = h<sub>max</sub> − ε·F<sub>max</sub>/S, &nbsp;
E<sub>r</sub> = √π·S/(2β√A(h<sub>c</sub>)), &nbsp; 1/E<sub>r</sub> = (1 − ν²)/E + (1 − ν<sub>i</sub>²)/E<sub>i</sub>, &nbsp;
H = F<sub>max</sub>/A</formula>
<p>A = 24.5h² (Berkovich, β = 1.034), 24.504h² (Vickers, 1.012), 2.598h² (cube corner), π(h·tan α)² (cone), π(2Rh − h²)
(sphere), πa² (punch); ε = 0.72, 0.75 (sphere), 1 (punch).</p>
<p><b>Adhesion.</b>  Pull-off = −min F; work ∫(−F)ds over the attractive part; the events are jumps of the (smoothed) force
towards zero above max(n·σ, F<sub>min</sub>); slope = −dF/ds over the points before, loading rate = slope × v.</p>
<p><b>Polymers.</b>  WLC: F·P/k<sub>B</sub>T = 1/(4(1 − x/L)²) − 1/4 + x/L + Σ<sub>i=2…7</sub> α<sub>i</sub>(x/L)<sup>i</sup> (the sum:
Bouchiat's correction); extensible: x = L[1 − ½√(k<sub>B</sub>T/(FP)) + F/K₀]; FJC: x = L[coth(Fb/k<sub>B</sub>T) −
k<sub>B</sub>T/(Fb)](1 + F/S).  The contour length transform solves the WLC for L at each (x, F) by bisection.</p>
<p><b>Dynamic force spectroscopy.</b></p>
<formula>F* = (k<sub>B</sub>T/x<sub>β</sub>)·ln(r·x<sub>β</sub>/(k<sub>off</sub>k<sub>B</sub>T)), &nbsp;
⟨F⟩ = ΔG/(νx)·{1 − [k<sub>B</sub>T/ΔG·ln(k<sub>B</sub>T·k<sub>off</sub>·exp(ΔG/k<sub>B</sub>T + γ)/(x·r))]<sup>ν</sup>}</formula>
<p><b>Energies.</b>  Dissipated = ∫(F<sub>approach</sub> − F<sub>retract</sub>)dp over the common range; work of indentation
∫F dx (approach, F &gt; 0); elastic work ∫F dx (retract, F &gt; 0); plasticity index = (indentation − elastic)/indentation.</p>
<p><b>Ting.</b>  With C·δⁿ the elastic law of the tip (4√R/(3(1 − ν²)) and 3/2 for a paraboloid…):</p>
<formula>F(t) = C·∫₀<sup>t₁(t)</sup> E(t − τ)·d(δⁿ)/dτ dτ, &nbsp; t₁ = t while the contact grows, else ∫<sub>t₁</sub><sup>t</sup> E(t − τ)·dδ/dτ dτ = 0</formula>
<p>computed on uniform times with E averaged exactly over each step; E(t) = E₀(t/1 s)<sup>−α</sup>, E∞ + (E₀ − E∞)e<sup>−t/τ</sup>
or E∞ + E₁e<sup>−t/τ₁</sup> + E₂e<sup>−t/τ₂</sup>, fitted by least squares.  Relaxation: E(t) = F(t)/(C·δ₀ⁿ); creep:
J(t) = C·δ(t)ⁿ/F₀ (power law, SLS, Burgers).</p>
<p><b>Microrheology.</b>  The complex amplitudes at the drive frequency (projected on e<sup>−iωt</sup> over whole periods,
drift removed):</p>
<formula>E*(ω) = (1 − ν²)·(F̃/δ̃ − iω·b(0))/g′(δ₀), &nbsp; E*(f) = E₀·(f/1 Hz)<sup>α</sup>(1 + i·tan(πα/2))·Γ(1 − α)cos(πα/2) + i·2πf·μ</formula>
<p><b>Calibration.</b>  Sensitivity S = 1/slope of the signal against p in contact.  Thermal: the PSD fitted (logarithms) by
A·f₀⁴/((f₀² − f²)² + (f·f₀/Q)²) + white; ⟨z²⟩ = (π/2)·A·f₀·Q, k = χ·k<sub>B</sub>T/⟨z²⟩.  Sader:</p>
<formula>k = 0.1906·ρb²L·Q·Γ<sub>i</sub>(Re)·ω₀², &nbsp; Re = ρω₀b²/(4η), &nbsp; Γ = Ω(Re)·[1 + 4iK₁(−i√(iRe))/(√(iRe)·K₀(−i√(iRe)))]</formula>
<p><b>Force maps.</b>  Each curve: baseline, threshold contact, then F<sup>1/n</sup> against x fitted by a line between two
fractions of the largest force — its slope gives E (slopeⁿ = E*·C), its zero the contact (the contact height); the
deformation is the largest x less the contact, the stiffness the slope of F against p between 30 and 90 % of the largest
force, the adhesion −min F of the retract, the dissipation as above.</p>
</how>
<tip>Calibrate first (the sensitivity on a hard sample, then the spring constant), keep the indentation small against the
sample's thickness (or use a thin-film model), and compare tips by E·√R on a reference.  For cells, the Ting fit with a
power law gives the modulus and the fluidity together.</tip>
""",
         where=("Advanced process ▸ Nanomechanical analysis ▸ Force curve conversion",
                "Advanced process ▸ Nanomechanical analysis ▸ Cantilever calibration",
                "Advanced process ▸ Nanomechanical analysis ▸ Elastic modulus",
                "Advanced process ▸ Nanomechanical analysis ▸ Unloading analysis (Oliver–Pharr)",
                "Advanced process ▸ Nanomechanical analysis ▸ Adhesion and unbinding events",
                "Advanced process ▸ Nanomechanical analysis ▸ Polymer stretching (WLC / FJC)",
                "Advanced process ▸ Nanomechanical analysis ▸ Dynamic force spectroscopy",
                "Advanced process ▸ Nanomechanical analysis ▸ Energy dissipation",
                "Advanced process ▸ Nanomechanical analysis ▸ Viscoelastic fit (Ting)",
                "Advanced process ▸ Nanomechanical analysis ▸ Stress relaxation and creep",
                "Advanced process ▸ Nanomechanical analysis ▸ Microrheology (oscillations)",
                "Advanced process ▸ Nanomechanical analysis ▸ Force volume maps"),
         code=("yispm/processing/nanomechanics.py", "yispm/gui/nanomech_tools.py"),
         see=("advanced.force-distance", "curves.statistics")),
    page("advanced.synthetic", "Synthetic image",
         "Make an image from a model — an atomic lattice (with a domain wall, a periodic modulation, vacancies), plane "
         "waves, steps, islands or bumps — with a tilt and noise: an image whose answer is known, to try the tools on.",
         """
<p><m>Advanced process ▸ Miscellaneous ▸ Synthetic image</m> (no data window needed; one window, kept open) makes an image from a model.
The image and the modulus of its Fourier transform (log scale, q = 0 at the centre) follow every change; <i>Create
window</i> opens the image as an image window, with the settings that made it in its file header, and the window stays
open for the next image.</p>
<h3>The scan area</h3>
<ul>
<li><b>Size</b> (X × Y, nm) and <b>Pixels</b> (X × Y, up to 4096 × 4096).</li>
<li><b>Z</b>: a height (the amplitudes in pm; the image in metres, as a topography) or a signal without unit (a.u., e.g.
a dI/dV map).</li>
</ul>
<h3>The models</h3>
<ul>
<li><b>Atomic lattice</b>: a Gaussian bump (<i>Atom width</i>: its FWHM; <i>Atom height</i>) on each site of a lattice —
a kind of [[analysis.lattice]] (hexagonal, square, rectangular, centred rectangular, oblique, honeycomb, kagome) or a
<i>Material</i> (Au(111), graphene, MoS₂…), with its constants <i>a</i>, <i>b</i>, the angle <i>γ</i> and its
<i>Orientation</i>; <i>Vacancies</i>: a share of the atoms missing at random.  <b>Domain wall</b>: the atoms on the left
of a straight line (its <i>Angle</i>, its <i>Offset</i> from the centre) shifted by fractions of a₁ and a₂ (½, 0: an
antiphase boundary).  <b>Periodic modulation</b>: a wave of <i>Period</i> 1/|q| along a <i>Direction</i> that moves the
atoms (<i>Displacement</i>, along q or across it: a periodic lattice distortion) and changes their heights (<i>Height
change</i>: the contrast of a charge density wave), with its <i>Phase</i>.  The note under the pictures gives the number
of atoms and where the first Bragg peaks are.</li>
<li><b>Plane waves</b>: a table, one row per wave — amplitude, period, direction of the wave vector, phase, each changed
with the image following at once; <i>Add wave</i> (the last one turned by 60°), <i>Remove wave</i>, <i>Preset</i>
(stripes, a square lattice, a hexagonal lattice, a moiré of two hexagonal lattices).  <i>Whole periods across the
image</i>: each wave vector moved to the nearest one with whole numbers of periods across the width and the height —
the image periodic, each wave one sharp point of the Fourier transform (the periods and directions used: in the
note).</li>
<li><b>Steps (terraces)</b>: a <i>Number of steps</i> of a <i>Step height</i>, a <i>Terrace width</i> apart, going up
along a <i>Direction</i>, their edges smooth (<i>Edge width</i>, from 10 % to 90 % of the step) or sharp; <i>Offset</i>:
the steps moved from the centre.</li>
<li><b>Islands and bumps</b>: flat-topped discs (overlapping ones merge) or Gaussian bumps (overlapping ones add up) —
<i>Number of islands</i> (one: at the centre; more: at random places), <i>Size</i> (a disc's diameter, a bump's FWHM), <i>Size
spread</i>, <i>Height</i> (negative: pits), <i>Edge width</i> of the discs.  The note gives the share of the image they
cover.</li>
<li><b>Moiré lattice (twisted layers)</b>: layers of 2D crystals stacked, twisted and strained — two materials or n
layers, the program's or your own —, their moiré as an STM would show it, the commensurate twists and twist series:
[[advanced.moire]].</li>
</ul>
<h3>Imperfections</h3>
<p><b>Tilt</b> (a plane: its slopes along X and Y), <b>Noise</b> (white noise: its standard deviation), <b>Line
noise</b> (an offset of each scan line); <b>Seed</b>: the random parts — the noise, the vacancies, the places and sizes
of the islands — are the same for the same seed.  The settings are kept for the next time.</p>
<how>
<p><b>Coordinates</b>: x, y from the centre of the frame (y upwards), each pixel at its centre.</p>
<p><b>Plane waves</b>: z = Σ A<sub>j</sub> cos(2π <b>k</b><sub>j</sub>·<b>r</b> − φ<sub>j</sub>), |<b>k</b><sub>j</sub>| =
1/λ<sub>j</sub> along the direction θ<sub>j</sub>.  Whole periods across the frame (W × H): k<sub>x</sub> →
round(k<sub>x</sub>W)/W, k<sub>y</sub> → round(k<sub>y</sub>H)/H.</p>
<p><b>Lattice</b>: the sites <b>R</b> = i<b>a</b><sub>1</sub> + j<b>a</b><sub>2</sub> + <b>c</b><sub>s</sub> (<b>c</b><sub>s</sub>:
the sites of a cell of the kind); beyond the wall <b>R</b> + s<sub>1</sub><b>a</b><sub>1</sub> + s<sub>2</sub><b>a</b><sub>2</sub>;
with the modulation the atom at <b>R</b> moves by <b>u</b> = A <b>ê</b> cos(2π <b>q</b>·<b>R</b> − φ) (<b>ê</b> along or across
<b>q</b>) and its height becomes h·(1 + m cos(2π <b>q</b>·<b>R</b> − φ)).  Each atom adds h·exp(−|<b>r</b> − <b>R</b>|²/2σ²),
σ = FWHM/(2√(2 ln 2)), out to 4σ.  The first Bragg peaks are the reciprocal vectors <b>b</b><sub>i</sub>, with
<b>a</b><sub>i</sub>·<b>b</b><sub>j</sub> = δ<sub>ij</sub> (× 2π in the convention q = 2π/λ).</p>
<p><b>Steps and discs</b>: an edge is ½(1 + tanh(2.197·d/w)), rising from 10 % to 90 % over the edge width w (d: the
distance across the edge); a Gaussian bump is h·exp(−ρ²/2σ²).</p>
<p><b>Imperfections</b>: z + s<sub>x</sub>x + s<sub>y</sub>y, plus normal deviates of standard deviation σ (each pixel)
and σ<sub>line</sub> (each row).</p>
</how>
<tip>Try a tool on a synthetic image before trusting it on a measurement: a lattice with a periodic modulation for the
[[process.fft]] and the [[advanced.gpa]]; the same with a distortion added ([[process.distortion]]) for the
[[advanced.lawler-fujita]]; steps for [[analysis.terraces]]; islands for [[analysis.grains]]; line noise for
[[process.remove-lines]].</tip>
""",
         where=("Advanced process ▸ Miscellaneous ▸ Synthetic image",),
         code=("yispm/processing/synthesis.py", "yispm/gui/synthesis_dialog.py"),
         see=("analysis.lattice", "process.fft", "advanced.moire")),
    page("advanced.moire", "Moiré lattices",
         "Stack layers of 2D crystals, twist and strain them, and see their moiré as an STM would show it: the moiré "
         "period against the twist, the commensurate twists and their supercells, your own materials, twist series as "
         "movies.",
         """
<p>In <m>Advanced process ▸ Miscellaneous ▸ Synthetic image</m>, the model <b>Moiré lattice (twisted layers)</b> stacks layers of 2D crystals
— two materials, or up to eight layers — and draws the moiré they make: the long period over which their lattices fall in
and out of step.</p>
<h3>Layers</h3>
<ul>
<li>The table lists the layers, the <b>top one first</b> (the one the tip sees); choose a row to change that layer below it:
its <i>Material</i>, its <i>Twist</i> (counter-clockwise; a₁ of the material along X at 0°), its <i>Height</i> (how high its
atoms show, and its weight in the stacking), its biaxial <i>Strain</i>, a <i>Uniaxial strain</i> along a <i>Strain
direction</i> with the <i>Poisson ratio</i> across it (heterostrain), and its <i>Shift</i> (where the AA regions are).
<i>Add layer</i>, <i>Remove layer</i>.</li>
<li><i>Contrast</i>: <b>Top layer on the moiré (STM-like)</b> — the top layer's atoms plus the moiré (<i>Moiré
corrugation</i>: how high the AA regions stand), as an STM image of a twisted bilayer; <b>Atoms of every layer
(transparent)</b> — each layer's atoms with its height; <b>Moiré only (the stacking)</b> — the smooth registry of the
layers without atoms, free of aliasing on large frames.  <i>Atom width</i>: the FWHM of the atoms.</li>
<li><i>Show</i> above the pictures: <b>Layers in colour</b> draws each layer in its colour (that of its number in the
table), the top one over the others.  The note gives the moiré period of the top layer with each other one and its
direction, and the number of atoms drawn; it says so when the atoms are too narrow for the pixels.</li>
<li><i>Create window</i> opens an image window of the image, each layer apart and the stacking (its channels); its header
holds the layers and the moiré.</li>
</ul>
<h3>Materials</h3>
<p><i>Materials...</i> lists the program's materials — graphene, h-BN (B and N of different weights), graphite,
transition metal dichalcogenides (their top chalcogen layer, or chalcogen and metal), CrI₃, Bi₂Se₃, Bi₂Te₃, the (111)
surfaces of Au, Ag, Cu, Pt, Ir, Ni and Rh, Ru(0001), Cu(100), FeSe, NaCl(100), Si(111) — and your own.  <i>New</i> or
<i>Copy</i> (the program's materials are copied to change them) makes one of your own: its <i>Name</i>, the kind of
<i>Lattice</i> (oblique: two vectors of your own, <i>a</i>, <i>b</i> and <i>γ</i>), a <i>Note</i>, and the sites of its cell
— fractions <i>u</i> of a₁ and <i>v</i> of a₂ and a <i>Weight</i> each (<i>Add atom</i>, <i>Remove atom</i>, <i>Sites of the
kind</i>); the picture shows about four cells.  <i>Save</i> keeps the changes, <i>Delete</i> removes the material;
<i>Export</i> and <i>Import</i> share your materials as a file (<code>*.json</code>).</p>
<h3>Commensurate angles</h3>
<p>For two layers (<i>Layer A</i>, <i>Layer B</i>): the graph of the moiré period against the twist of B on A (log scale;
drag its line to twist layer B), and <i>Find</i>: the twists at which their lattices share a supercell no longer than the
<i>Largest supercell</i>, within a strain <i>Tolerance</i> (0 for identical lattices; two different materials need some).
The table gives each twist, its supercell (nm), the atoms of each layer in it, the moiré period and the strain needed —
the smallest supercells first (a click on a column sorts by it).  A double-click applies a twist (with <i>Frame of 3
supercells</i>, the frame becomes three times the supercell); <b>Layers in colour</b> then outlines the supercell.
<i>Snap the twist to them</i>: a twist typed or dragged for layer B goes to the nearest commensurate one.</p>
<h3>Twist series</h3>
<p><i>Create movie</i>: a movie window of the image at each twist of the <i>Twisted layer</i>, <i>From</i> … <i>To</i>, with
the number of <i>Frames</i> and the <i>Frame delay</i> chosen (the other layers, the contrast and the imperfections as
set).</p>
<example title="Twisted bilayer graphene">Two layers of graphene, the second twisted by 1.1°, the contrast STM-like, a frame
of 40 nm: AA regions 12.8 nm apart, as in STM images of magic-angle graphene.  <i>Find</i> with a largest supercell of 3 nm
and a tolerance of 0.0001 %: 21.79° (a √7 supercell, 14 + 14 atoms), 13.17° (√19), 9.43° (√37)…</example>
<how>
<p><b>Layers</b>: the vectors of a layer are A = (1 + ε)·R(θ)·A₀ — A₀ those of its material, R(θ) its twist and ε =
ε<sub>b</sub>·1 + ε<sub>u</sub>·R(φ) diag(1, −ν) R(−φ) its strain.  Its atoms: Gaussians of the atom width on the sites of its
cells (their weights times its height), moved by its shift.</p>
<p><b>The moiré</b>: the Bragg vectors of each layer, B = (A⁻¹)ᵀ — its shortest along two directions, each with the structure
factor of the cell F(G) = Σ w e<sup>−2πi G·c</sup>/Σ w —; the moiré's wave vectors are the differences q = G − G′ of two
layers' Bragg vectors shorter than half the shorter of them; the two shortest not along one line span the moiré's
reciprocal lattice, its lattice vectors are L = (Q⁻¹)ᵀ and its period |L₁|.  For hexagonal lattices of constants a and
a(1 + δ) twisted by θ:</p>
<formula>L = (1 + δ)·a / √(2(1 + δ)(1 − cos θ) + δ²) &nbsp; (a/(2 sin(θ/2)) for δ = 0)</formula>
<p><b>The stacking</b> of two layers i and j (every pair of layers, each weighted by |h<sub>i</sub>h<sub>j</sub>|):</p>
<formula>s(r) = Σ Re[F<sub>i</sub>(G) F<sub>j</sub>(G′)* e<sup>2πi((G − G′)·r − G·s<sub>i</sub> + G′·s<sub>j</sub>)</sup>] / Σ |F<sub>i</sub>
F<sub>j</sub>|</formula>
<p>over the pairs (G, G′) above (s<sub>i</sub>, s<sub>j</sub>: the shifts) — 1 where the atoms of the layers sit on each other
(AA), down to −½ for two hexagonal lattices.  STM-like: the top layer's atoms + corrugation × s.</p>
<p><b>Commensurate twists</b>: the lattice vectors m of A and n of B no longer than the largest supercell; the pairs of equal
length within the tolerance and the twist of each (reduced by the turns that map both lattices onto themselves: 60° for two
hexagonal ones); at each twist, the vectors of A that land on B within the tolerance — the shortest one and the shortest at
least 53° from it span the supercell (reduced to its shortest vectors); the strain needed is the largest relative misfit
|L − R(θ)·B·n|/|L| of its two vectors.  Twisted bilayer graphene: cos θ = (3m² + 3m + ½)/(3m² + 3m + 1), the supercell
√(3m² + 3m + 1)·a.</p>
</how>
<tip>For small twists, use a frame of several moiré periods and the contrast Moiré only (or enough pixels for the atoms).  To
compare with a measurement, [[analysis.lattice]] draws the lattice of a material over an image, and the [[process.fft]]
shows the moiré's satellites around each Bragg peak, as the Fourier transform of the synthetic image does.</tip>
""",
         code=("yispm/processing/moire.py", "yispm/processing/lattices.py", "yispm/gui/moire_tools.py"),
         see=("advanced.synthetic", "analysis.lattice")),
    page("advanced.palette-gen", "Color palette generator",
         "Make colour palettes from a picture of a colour bar or from Matplotlib's colour maps, and save them in the "
         "program's or other programs' formats.",
         """
<p><m>Advanced process ▸ Miscellaneous ▸ Color palette generator</m> (no data window needed; one window each):</p>
<ul>
<li><m>… ▸ Palette from image</m>: a picture of a colour bar (PNG, TIFF, JPEG — e.g. cut from a figure); its colours are read
along a red line on the picture — across its longer side at first (or horizontal / vertical), at a chosen place, averaged
over a few pixels across, from … to … along it (a frame or labels at the ends left out).</li>
<li><m>… ▸ Palette from Matplotlib</m>: every colour map of Matplotlib, by group (perceptually uniform sequential, sequential,
diverging, cyclic, qualitative…) or by name; <code>…_r</code>: reversed.</li>
</ul>
<p>Both: the <b>number of control points</b> (2–256, 16 at first) — <b>evenly spaced</b>, or <b>where the colours bend most</b>;
<i>Reverse</i>; the name.  The preview shows the source's colours over the palette's, and the largest difference (in levels
of 255).</p>
<p><b>Format</b>: the program's own <code>.lut</code> (with <i>Save in the palettes folder</i>: offered at once in Palette
Settings), or the palette formats of three other SPM programs (a <code>.lut</code>, a <code>.pal</code> colour table, a
<code>.cpal</code> colour ramp — the buttons name the program each is for; a <code>.cpal</code> can be saved straight into
that program's colour palettes folder when it is installed).  The settings are kept.</p>
<how>
<p><b>Data taken</b>: the colours (<i>R</i>, <i>G</i>, <i>B</i>) along the red line (each the mean over the pixels across it),
or the colour map's colours, at positions <i>s</i> from 0 to 1.  <b>Evenly spaced</b>: <i>m</i> control points at <i>s</i> =
<i>k</i>/(<i>m</i> − 1).  <b>Where the colours bend most</b>: starting from the two ends, control points are added one at a
time, each at the <i>s</i> where the palette drawn through the points so far (linear interpolation of <i>R</i>, <i>G</i>,
<i>B</i> between them) differs most from the source, max(|Δ<i>R</i>|, |Δ<i>G</i>|, |Δ<i>B</i>|) — so few points follow the source
closely (e.g. jet within 1.5 levels with 12 points).  The preview's difference is that maximum, in levels of 255.</p>
</how>
""",
         where=("Advanced process ▸ Miscellaneous ▸ Color palette generator ▸ Palette from image",
                "Advanced process ▸ Miscellaneous ▸ Color palette generator ▸ Palette from Matplotlib"),
         code=("yispm/gui/palette_generator.py", "yispm/gui/palettes.py"),
         see=("display.palette",)),
    page("advanced.heterostructure", "vdW heterostructures edges",
         "Draw the edges of the 2D materials of a van der Waals stack on its optical picture, from AFM images of the "
         "stack (which show the stacking) and from the picture (which shows the whole device).",
         """
<p><m>Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges (Beta)</m> (one window, kept open) outlines the materials of a
stack — graphene, hBN, graphite or any other — on its optical picture.  On the optical picture the stacking can hardly be
seen; on the AFM images (topography, phase, amplitude…) it can, but over a smaller field.  The tool puts the AFM images on
the picture at their true size and finds each material on both.</p>
<note><b>Beta</b>: the tool is new and not yet finished nor tested on many devices — check the outlines it draws before
using them.</note>
<h3>1. AFM images</h3>
<p>The channels of the calibrated image windows of the workspace are listed: tick those to use — several channels of a
scan, several scans.  They are taken as processed in their windows (level them there first: [[process.plane]]), or as
recorded.  The one chosen in the list is shown below it.</p>
<h3>2. Optical picture</h3>
<ul>
<li><i>Open picture…</i> (PNG, JPEG, TIFF, BMP…), or a picture already open in the workspace — one that shows the whole
device: it is shown in its natural colours.  Pictures larger than 4 megapixels are reduced first.</li>
<li><b>The AFM frames are found on it at once</b> (<i>Auto align</i>): their edges are matched with the picture's over every
angle (± the angle range; 180°: a whole turn) and every size, and the frames' true sizes give the picture's
<b>calibration</b> (nm per pixel) — nothing to type.  Scans of one session share the angle and the calibration, each at its
own place (the stage moved between them); <i>Move together</i> (on when the scans have their own scanner offsets) keeps
their places relative to each other instead.  The calibration found is remembered for pictures of the same size and tried
first the next time.  <i>Next match</i>: the next guess.  A known calibration — typed, or <i>Measure scale bar</i> (click
both ends of the picture's scale bar, then type its length) — is kept with <i>Fixed</i>.</li>
<li><b>Adjust</b> if needed: drag the round handle (moves the frame) or the square one (turns it, and scales it when the
calibration is not fixed), type the angle, or <i>Point pairs</i> (click a point of an AFM image, then the same point on the
picture: two pairs or more).  The image chosen is shown over the picture (the slider: how much of it shows);
<i>Mirrored</i>: a camera that mirrors the picture.</li>
<li><b>Metal contacts</b>: the gold pads can be left out — found by their colour, or by the colour picked on them — of the
materials found on the picture.</li>
</ul>
<h3>3. Result</h3>
<ul>
<li><b>Materials</b>: choose one in the table (or <i>Add material</i>), then click it on an AFM image — and on the picture
where the AFM images do not reach and it can be seen.  Each point adds the pixels connected to it whose values are within
the tolerance (AFM: % of the range of each ticked channel; picture: colour difference ΔE); a right click removes the
nearest point.  <i>Fill holes</i>, <i>Smoothness</i>, <i>Simplify</i> and <i>Smallest part</i> clean the outline.</li>
<li><b>Lines</b>: the colour, width and style (solid, dash, dot, dash dot…) of each material, drawn or not, in the legend or
not; the legend's corner, text size and box.</li>
<li><b>Adjust by hand</b>: <i>Edit points</i> — drag a point, double-click a side to add one, right-click a point (or
<k>Delete</k>) to remove it; <i>Draw by hand</i> — click the corners of a new outline, double-click (or <k>Enter</k>) to
close it, <k>Esc</k> to give it up.  <i>Undo</i> (<k>Ctrl+Z</k>) takes a change back.  A material changed by hand is no more
redrawn from its points until its points or settings change.</li>
<li><i>Create window</i> opens the picture at its true size (its scale bar measures it) with the outlines and the legend, in
a window of the workspace: <i>Natural colours</i> (off: a channel in the colour map); <i>Outlines…</i> restyles and adjusts
them.  They are kept with the window, follow a zoom and are drawn on its copies and saved pictures
([[files.save-as]]).</li>
</ul>
<how>
<p><b>Placement</b>: a similarity from the scanner's coordinates (metres) to the picture's pixels — the calibration, an
angle, a position, maybe mirrored —; each frame keeps its size, offset and scan angle.  <b>Point pairs</b>: the similarity of
least squares (two pairs fix it; scans placed apart share the angle and the calibration).  <b>Auto align</b>: the edges (the
size of the smoothed gradient) of the AFM topography as recorded — unscanned lines left out; the offsets of the scan lines,
the scanner's bow, particles and line jumps taken away — and of the picture (its colours in CIE L*a*b*), compared by a
normalized cross-correlation with masks at every position at once (Fourier transforms), for each angle and each calibration
that makes the frames 8–100 % of the picture's shorter side (steps of 12 %): on coarse pixels first, then the best matches
of each calibration checked on finer pixels with every scan, and the best of those refined down to the picture's pixels.
The score is that correlation (−1…1; above about 0.4 a good match).</p>
<p><b>Regions</b>: from each point, the pixels connected to it (along X and Y) whose features are within the tolerance of the
point's (the mean of the 3 × 3 pixels around it) — the ticked AFM channels each scaled to its 1–99 % range, or the
picture's colours in L*a*b* (ΔE: their distance) —, smoothed (opened and closed), holes filled, small parts left out.
<b>Outline</b>: inside the footprint of each AFM frame where the material was picked its AFM region counts, elsewhere its
picture region; both put on a grid as fine as the AFM pixels, outlined at half-way (marching squares) and simplified
(Douglas–Peucker).</p>
</how>
<tip>Tick the topography of every scan (it is what is matched with the picture), and channels that differ between the
materials (the phase often shows graphene on hBN better than the topography) — levelled in their windows for the
materials.  Inside an AFM frame the AFM image decides: where a material goes on outside the frame, pick it
on the picture too, or extend its outline by hand.</tip>
""",
         where=("Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges (Beta)",),
         code=("yispm/processing/heterostructure.py", "yispm/gui/heterostructure_dialog.py",
               "yispm/gui/heterostructure_window.py"),
         see=("process.plane", "display.scale-bar")),
]
