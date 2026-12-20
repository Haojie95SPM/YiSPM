# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Reference — every menu item and tool bar button (made from the running program), shortcuts, units,
the files the program writes, troubleshooting, a glossary, how the program is built, licence, citation and contact,
suggestions, questions and bug reports."""

from ... import (AI_ACKNOWLEDGEMENT, APP_NAME, APP_TAGLINE, AUTHOR, AUTHOR_AFFILIATION, AUTHOR_EMAIL, CITATION,
                  COPYRIGHT, DOI, DOI_URL, INSPIRATION, LICENSE_NAME, REPOSITORY_URL, WSXM_CITATION, WSXM_DOI, WSXM_URL,
                  __version__)
from .markup import page

# The public page of bug reports and suggestions (Help ▸ Feedback and Bug Reports)
ISSUES_URL = REPOSITORY_URL.rstrip("/") + "/issues"
# The address of the source code and the DOI of the release (yispm/__init__.py: REPOSITORY_URL, DOI)
SOURCE = ("<br><b>Source code and updates:</b> <a href='" + REPOSITORY_URL + "'>" + REPOSITORY_URL + "</a>"
          "<br><b>DOI:</b> <a href='" + DOI_URL + "'>" + DOI + "</a>")
# The software that inspired the program, and its article to cite (user's wish)
WSXM_CREDIT = (
    "<p><credit>" + INSPIRATION.replace(WSXM_URL, f"<a href='{WSXM_URL}'>{WSXM_URL}</a>") + "  Please also cite "
    "the WSxM software:</credit></p>"
    "<p style='margin-left:20px'><credit><i>" + WSXM_CITATION + "</i>, DOI: <a href='https://doi.org/" + WSXM_DOI
    + "'>" + WSXM_DOI + "</a>.</credit></p>")

CHAPTER = page(
    "reference", "Reference",
    "Lists and look-ups: every menu item and button, shortcuts, units, file types, troubleshooting, a glossary, how "
    "the program is built, the licence and how to cite the program.",
    """
<p>Pages to look things up rather than to read through.  The first two are made from the running program each time they
are shown, so they always match it exactly.</p>
""",
    children=[
        page("reference.menus", "All menu items",
             "Every item of every menu, with its icon, shortcut, description and the page that explains it.",
             """
<p>Every item of the menus of this program, as it is now: its tool bar icon (if it has one), its keyboard shortcut, what it
does (the program's own description, also shown in the status bar when you point at it), and the page of this manual that
explains it.</p>
""", generated="menus"),
        page("reference.toolbars", "The tool bars",
             "Every button of the main, Image and Curve tool bars, group by group, with its icon and description.",
             """
<p>The buttons of the main tool bar and of the two context tool bars ([[windows.toolbars]]), in the program's order and
groups (View ▸ Customize Tool Bars can change both).  A button with a drop-down list shows its first tool; the others of
its list are marked ↳.</p>
""", generated="toolbars"),
        page("reference.shortcuts", "Keyboard shortcuts",
             "Every key combination of the program and of this manual.",
             """
<h3>Main window</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+O</k></td><td>File ▸ Open</td></tr>
<tr><td><k>Ctrl+Shift+O</k></td><td>File ▸ Heuristic Open</td></tr>
<tr><td><k>Ctrl+Shift+S</k></td><td>File ▸ Save As</td></tr>
<tr><td><k>Ctrl+B</k></td><td>File ▸ Data Browser (one more)</td></tr>
<tr><td><k>Ctrl+C</k></td><td>Edit ▸ Copy</td></tr>
<tr><td><k>Ctrl+V</k></td><td>Edit ▸ Paste (a copied window)</td></tr>
<tr><td><k>Ctrl+Shift+V</k></td><td>Edit ▸ Paste Profile</td></tr>
<tr><td><k>Ctrl+D</k></td><td>Process ▸ Duplicate</td></tr>
<tr><td><k>Ctrl+Z</k></td><td>Process ▸ Undo Last Process</td></tr>
<tr><td><k>F1</k></td><td>Help ▸ User manual</td></tr>
</table>
<h3>While working</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Esc</k></td><td>cancel the mouse tool in progress (zoom, profile, local plane, select points…)</td></tr>
<tr><td><k>Backspace</k></td><td>remove the last area or point drawn (local plane, select points / areas, remove spots, filter
areas of the 2D FFT)</td></tr>
<tr><td><k>Shift</k> + drag</td><td>a square area (zoom) or a horizontal / vertical line (profile)</td></tr>
<tr><td><k>Delete</k></td><td>remove the text, profile or localization mark chosen on a map; a text or arrow on a graph</td></tr>
<tr><td><k>Arrow keys</k></td><td>move the profile line drawn or clicked last on a map (or its point clicked) by a pixel of
the image, ten with <k>Shift</k>; the cursor or chosen cut of a line / gate map; browse the palettes of Palette
settings</td></tr>
<tr><td><k>F2</k></td><td>edit the name chosen in the legend list (Curve drawn settings)</td></tr>
<tr><td><k>F5</k></td><td>data browser: refresh the folders and the file list</td></tr>
<tr><td><k>Enter</k></td><td>data browser: open the files selected</td></tr>
</table>
<h3>This manual</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+F</k></td><td>search</td></tr>
<tr><td><k>Esc</k></td><td>clear the search (in the search field)</td></tr>
<tr><td><k>Alt+Left</k> / <k>Alt+Right</k></td><td>back / forward</td></tr>
<tr><td><k>Ctrl+Page Up</k> / <k>Ctrl+Page Down</k></td><td>previous / next page of the index</td></tr>
<tr><td><k>Ctrl++</k> / <k>Ctrl+−</k>, <k>Ctrl</k> + wheel</td><td>larger / smaller text</td></tr>
</table>
"""),
        page("reference.units", "Units, numbers and typing values",
             "SI units and prefixes, ångström for short lengths, typing values with their units, arbitrary units.",
             """
<ul>
<li>Values are stored in <b>SI units</b> — m, V, A, S (siemens), Hz, N, s — converted by the file readers, and written with the
prefix that suits them: f, p, n, µ, m, k, M, G (e.g. 340 pS, 1.1 mV, 200 nA).</li>
<li><b>Lengths under 1 nm are written in ångström</b> (1 Å = 0.1 nm): 0.2125 nm → 2.125 Å, while 2.2 nm stays in nm; lengths
under 1 µm in nm.</li>
<li>Where you type a value you may add its unit and prefix: <i>500 pS</i>, <i>0.7 mV</i>, <i>700 µV</i>, <i>2 nm</i>; type
<b>u</b> for µ.  A number alone is in the unit shown beside the field (on graphs: the unit the axis shows, e.g. nS).  A
value not understood is shown in red.</li>
<li>A unit the program does not know (e.g. a lock-in output in arbitrary units) is written <b>a.u.</b>; normalised spectra
are in a.u. too.</li>
<li>Energies in QPI windows are in meV; wave vectors in 1/Å (small images) or 1/nm, with the convention chosen (2π/λ, 1/λ
or π/λ).</li>
<li>The conductance quantum G₀ = 2e²/h = 77.48 µS; k<sub>B</sub> = 86.17 µeV/K (thermal broadening FWHM ≈ 3.5 k<sub>B</sub>T,
e.g. 1.2 meV at 4 K).</li>
<li>Heights are shown <b>relative to their minimum</b> by default ([[start.concepts]]).</li>
</ul>
""", code=("yispm/core/units.py",)),
        page("reference.files", "Files the program writes",
             "The program's own file types and what each holds.",
             """
<table cellspacing="0" cellpadding="4">
<tr><th align="left">File</th><th align="left">What it holds</th><th align="left">Made by</th></tr>
<tr><td valign="top"><code>Name.yisession</code> + <code>Name_files/</code></td><td>a session: the list of windows (text) and,
in the folder, one <code>.yidata</code> per window plus its header and settings as readable <code>.json</code></td>
<td valign="top">File ▸ Session ▸ Save</td></tr>
<tr><td valign="top"><code>.yidata</code></td><td>one window: its data (exact), the file's header and every setting</td>
<td valign="top">Save As ▸ SPM processed data; sessions</td></tr>
<tr><td valign="top"><code>.mpp</code></td><td>a movie: its frames and the window's settings</td><td valign="top">Create Movie;
Save As ▸ Movie</td></tr>
<tr><td valign="top"><code>.txt</code> / <code>.dat</code> / <code>.matrix</code></td><td>a data matrix (with or without a
<code>#</code> header) or curve columns</td><td valign="top">Save As; Batch Export</td></tr>
<tr><td valign="top"><code>.png</code> <code>.tif</code> <code>.jpg</code></td><td>pictures, with their resolution in dpi</td>
<td valign="top">Save As; Batch Export</td></tr>
<tr><td valign="top"><code>.svg</code> <code>.pdf</code></td><td>vector graphics</td><td valign="top">Save As; Batch Export</td></tr>
<tr><td valign="top"><code>.lut</code></td><td>a palette (control points of red, green, blue)</td><td valign="top">Palette
settings; Color palette generator</td></tr>
<tr><td valign="top"><code>.pal</code> <code>.cpal</code></td><td>palettes for other programs</td><td valign="top">Palette
generator</td></tr>
<tr><td valign="top"><code>.yistyle</code></td><td>the look of graphs (Curve drawn settings)</td><td valign="top">Curve drawn
settings ▸ Save…</td></tr>
<tr><td valign="top"><code>.yiimagestyle</code></td><td>the look of maps (Image drawn settings)</td><td valign="top">Image drawn
settings ▸ Save…</td></tr>
<tr><td valign="top"><code>.yifit</code></td><td>your custom fit functions</td><td valign="top">Custom defined fit ▸ Export…</td></tr>
<tr><td valign="top"><code>.stl</code></td><td>a solid for 3D printing</td><td valign="top">3D settings ▸ Output ▸ Save STL…</td></tr>
<tr><td valign="top"><code>.csv</code></td><td>a cut of a line spectroscopy</td><td valign="top">right-click a plot ▸ Export</td></tr>
</table>
<p>The program's settings (window places, last choices, the options of <m>File ▸ Settings</m>) are kept in the user's settings store of
the operating system, not in files beside the data.  The Data Browser's previews kept on disk are small <code>.png</code>
files in the cache folder of <m>Settings ▸ Preview Cache</m> (by default the user's local cache folder) —
none of them is needed: deleting them only means drawing the previews again ([[files.representation]]).</p>
<how>
<p><code>.yidata</code> files hold NumPy arrays and JSON text — never executable code — so a file received from someone is
safe to open.  The same format carries windows on the clipboard (Copy / Paste between running copies of the program).</p>
</how>
""", code=("yispm/core/serialize.py", "yispm/core/session.py", "yispm/io/native.py")),
        page("reference.troubleshooting", "Troubleshooting and questions",
             "Common surprises and what to do about them.",
             """
<h3>A tool is greyed out</h3>
<p>It does not apply to the active window or to the plot clicked last: e.g. curve tools while a map is chosen, image tools
on a graph, movie tools outside a movie window, fits without curves.  Click the right plot (the tool bar shown — Image or
Curve — tells which kind is chosen).  The status bar often says what is needed.</p>
<h3>The map is all one colour</h3>
<p>A few extreme pixels stretch the colour scale.  Double-click the colour bar ▸ <i>Saturate each end</i> ([[display.zscale]]),
or remove the spikes ([[process.nonlinear]] ▸ Median, [[process.mask]] ▸ outliers), or [[process.equalize]].</p>
<h3>The image is tilted, bowed or striped</h3>
<p>[[process.plane]] (tilt), Fit 2nd (bow), [[process.flatten]] (stripes along the scan lines), Remove Scars (short
streaks).</p>
<h3>The gap of my spectrum is not centred on 0 V</h3>
<p>Tick <i>Bias auto offset</i> ([[curves.offset]]).  It needs the current recorded with the spectrum.</p>
<h3>The fit does not converge or gives nonsense</h3>
<p><i>Initialize</i> again; narrow the range to the feature; fix parameters you know (temperature, background); add bounds;
check the dependencies (near 1: fix one of the parameters involved).  For gaps and Kondo resonances, try <i>Best fit</i>.  See
[[advanced.fit-results]].</p>
<h3>A vector copy looks wrong in a presentation</h3>
<p>Paste with Copy Enhanced Metafile (With Scale); ungroup it to edit; set the graph's size in cm before copying, rather than
scaling the picture afterwards ([[display.figures]]).</p>
<h3>Paste is greyed out</h3>
<p>The clipboard does not hold a window of the program: copy one first (any Copy command carries its window).</p>
<h3>The previews are slow</h3>
<p>Files kept online by a cloud folder are downloaded when previewed; <i>Stop</i> stops reading; smaller previews read the
same files (the reading is what takes time).  A network drive that cannot be reached only delays its own folder.</p>
<h3>A file does not open</h3>
<p>Check <m>Help ▸ Supported file formats</m>.  If the format is not listed, describe it in [[files.heuristic]].  If it is
listed and still fails, the message after loading says why — please tell the author ([[reference.about]]).</p>
<h3>A session opens without some windows</h3>
<p>The <code>.yisession</code> file and its <code>Name_files</code> folder must stay together (same folder, same name).  The
missing window files are listed when the session opens.</p>
<h3>Zoom or Profile refuse the image</h3>
<p>The image has a log10 axis (Image drawn settings): the mouse tools that draw on the image need linear axes.</p>
"""),
        page("reference.glossary", "Glossary",
             "The physical and technical words used in the program and this manual.",
             """
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>STM</b></td><td>Scanning tunnelling microscopy: a sharp tip scanned over a conducting surface; the tunnelling
current I between them, at a bias V, depends exponentially on their distance.</td></tr>
<tr><td valign="top"><b>Topography</b></td><td>the tip height Z recorded while the feedback keeps the current constant
(constant-current mode): an image of the surface's height convolved with its electronic states.</td></tr>
<tr><td valign="top"><b>Constant height</b></td><td>the feedback off, the current recorded: a current image.</td></tr>
<tr><td valign="top"><b>Bias (sample bias)</b></td><td>the voltage between sample and tip; positive bias on the sample probes
empty states, negative bias filled states.</td></tr>
<tr><td valign="top"><b>Setpoint</b></td><td>the bias and current at which the feedback loop holds the tip before a spectrum (and
during a scan).</td></tr>
<tr><td valign="top"><b>STS</b></td><td>Scanning tunnelling spectroscopy: the current or dI/dV measured while the bias is swept,
the feedback opened — a probe of the local density of states.</td></tr>
<tr><td valign="top"><b>dI/dV</b>, <b>LDOS</b></td><td>the differential conductance, approximately proportional to the local density of
states (LDOS) of the sample at the energy eV.</td></tr>
<tr><td valign="top"><b>Lock-in amplifier</b></td><td>measures dI/dV directly: a small sinusoidal modulation (amplitude V<sub>mod</sub>)
is added to the bias and the current's component at that frequency is detected.  It broadens features by about
V<sub>mod</sub>.</td></tr>
<tr><td valign="top"><b>CITS</b>, <b>grid spectroscopy</b></td><td>a spectrum at every point of a grid: maps of dI/dV at every
bias.</td></tr>
<tr><td valign="top"><b>Line spectroscopy</b></td><td>spectra along a line: a map of the signal against position and bias.</td></tr>
<tr><td valign="top"><b>Forward / backward</b></td><td>the two directions of a scan line or of a sweep.</td></tr>
<tr><td valign="top"><b>Drift, creep</b></td><td>slow motions of the tip relative to the sample (thermal drift, the piezo's delayed
response) that distort images.</td></tr>
<tr><td valign="top"><b>AFM</b>, <b>ncAFM (FM-AFM)</b></td><td>Atomic force microscopy; in its frequency-modulation (non-contact)
mode, the frequency shift Δf of an oscillating cantilever measures the force gradient.</td></tr>
<tr><td valign="top"><b>KPFM</b>, <b>CPD</b></td><td>Kelvin probe force microscopy: the contact potential difference between tip and
sample, the bias at which the electrostatic force is minimal.</td></tr>
<tr><td valign="top"><b>FFT</b></td><td>fast Fourier transform: an image's content as spatial frequencies; periodic patterns give
spots.</td></tr>
<tr><td valign="top"><b>Bragg peak</b></td><td>a spot of the Fourier transform from the atomic lattice (a reciprocal lattice
vector).</td></tr>
<tr><td valign="top"><b>QPI</b></td><td>quasiparticle interference: standing waves of electrons scattered by defects, seen in dI/dV
maps; their Fourier transform reveals the band structure.</td></tr>
<tr><td valign="top"><b>CDW</b>, <b>PDW</b></td><td>charge density wave (a periodic modulation of the electron density, often with a
lattice distortion); pair density wave (a periodic modulation of the superconducting gap).</td></tr>
<tr><td valign="top"><b>Moiré</b></td><td>the long-period pattern of two slightly mismatched or twisted lattices (e.g. twisted
bilayers).</td></tr>
<tr><td valign="top"><b>Commensurate</b></td><td>a modulation whose wave vector is a simple fraction of a lattice vector (Q =
(m/n)·G).</td></tr>
<tr><td valign="top"><b>Superconducting gap Δ</b></td><td>the energy gap around the Fermi level of a superconductor, bordered by
<b>coherence peaks</b> at ±Δ.</td></tr>
<tr><td valign="top"><b>Dynes Γ</b></td><td>a broadening of the BCS density of states for the finite lifetime of
quasiparticles.</td></tr>
<tr><td valign="top"><b>Kondo resonance</b></td><td>a narrow peak or dip at the Fermi level from the screening of a magnetic impurity's
spin by the conduction electrons; its width gives the Kondo temperature T<sub>K</sub>.</td></tr>
<tr><td valign="top"><b>Fano factor q</b></td><td>the ratio of the tunnelling into a discrete state to that into the continuum: it
sets the shape (peak, dip, asymmetric) of a resonance.</td></tr>
<tr><td valign="top"><b>G₀</b></td><td>the conductance quantum 2e²/h = 77.48 µS.</td></tr>
<tr><td valign="top"><b>RMS</b></td><td>root mean square: √(mean of the squares) of deviations from the mean.</td></tr>
<tr><td valign="top"><b>PSD</b></td><td>power spectral density: how the variance of the heights is spread over spatial frequencies.</td></tr>
<tr><td valign="top"><b>Otsu's level</b></td><td>the threshold that best splits values into two groups (maximum variance between
them).</td></tr>
<tr><td valign="top"><b>Watershed</b></td><td>a segmentation that grows regions from seeds (summits) and separates them along the
valleys.</td></tr>
<tr><td valign="top"><b>Levenberg–Marquardt</b></td><td>the standard iterative algorithm for nonlinear least-squares fits.</td></tr>
<tr><td valign="top"><b>Reduced χ²</b></td><td>the weighted sum of squared residuals per degree of freedom (see
[[advanced.fit-results]]).</td></tr>
<tr><td valign="top"><b>a.u.</b></td><td>arbitrary units.</td></tr>
</table>
"""),
        page("reference.code", "How the program is built",
             "For those who work on the program: its parts, its design rules, the data model, where each feature is, "
             "using it from scripts, and keeping this manual up to date.",
             """
<p>The program is written in Python with the Qt toolkit (PySide6), pyqtgraph for plots, NumPy and SciPy for computing,
Matplotlib for typeset formulas and colour maps, and h5py for HDF5 files.  Its code is in four parts:</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><code>yispm/core/</code></td><td>the data model (<code>data.py</code>: ImageData, SpectrumData, GridData, Channel,
Axis), units (<code>units.py</code>), datasets to bytes (<code>serialize.py</code>), sessions (<code>session.py</code>).  No
interface code.</td></tr>
<tr><td valign="top"><code>yispm/io/</code></td><td>the file readers, one folder per file format, registered in
<code>registry.py</code> (format detection, <code>load_file</code>); this program's files (<code>native.py</code>); Heuristic Open
(<code>heuristic.py</code>).</td></tr>
<tr><td valign="top"><code>yispm/processing/</code></td><td>every computation, as plain functions on arrays: levelling and filters
(<code>image.py</code>, <code>filters.py</code>, <code>defects.py</code>, <code>masks.py</code>), spectra (<code>spectra.py</code>,
<code>lockin.py</code>), Fourier (<code>fourier2d.py</code>), geometry, profiles, analysis, grains, terraces, curvature,
graph tools (<code>graphs.py</code>), fits
(<code>fitting.py</code>, <code>nonlinear.py</code>, <code>custom_fit.py</code>), peaks, gap, Kondo, gate, QPI, drift,
Lawler–Fujita, GPA, spectral maps, force deconvolution, KPFM, movies, grids.  No interface code.</td></tr>
<tr><td valign="top"><code>yispm/gui/</code></td><td>the windows: <code>main_window.py</code> (menus, tool bars, workspace),
<code>data_windows.py</code> and <code>line_window.py</code> (the data windows), one module per tool window, the clipboard and
export, palettes, and this manual (<code>manual/</code>).</td></tr>
</table>
<p>Each page of this manual names, under <b>In the code</b>, the modules of its tool.</p>
<h3>Design rules</h3>
<ol>
<li>Readers return the same objects whatever the instrument; the interface and analysis never look at a format's
details.</li>
<li>SI units everywhere, converted by the reader; unknown units are <i>a.u.</i></li>
<li>Images: <code>data[0, 0]</code> is the top-left pixel as displayed; backward scans already mirrored.  Grids are
<code>[y, x, sweep]</code>.</li>
<li>The complete file header is kept with the data.</li>
<li><code>core/</code> and <code>io/</code> do not use Qt, so they work in scripts.</li>
</ol>
<h3>From a script or notebook</h3>
<p><code>from yispm.io import load_file</code><br>
<code>from yispm.processing import subtract_plane, flatten_simple</code><br>
<code>for dataset in load_file("scan.sxm"):</code><br>
<code>&nbsp;&nbsp;&nbsp;&nbsp;print(dataset.summary())</code><br>
<code>&nbsp;&nbsp;&nbsp;&nbsp;z = flatten_simple(subtract_plane(dataset.channels[0].data), "median")</code></p>
<h3>How the processing history works</h3>
<p>An image window keeps <code>history</code>, the list of steps (keys of <code>IMAGE_STEPS</code> in
<code>processing/image.py</code>); <code>apply_history</code> computes what is shown.  A new image process is a function in
<code>processing/</code>, an entry in <code>IMAGE_STEPS</code>, and a menu action in
<code>MainWindow._build_process_menu</code>.  Windows save their display settings in <code>view_state()</code> and restore them
in <code>apply_view_state()</code>, which copies and sessions use.</p>
<h3>Keeping this manual up to date</h3>
<p>The manual is part of the program (<code>yispm/gui/manual/</code>): one module per chapter (<code>ch_*.py</code>), pages
written in HTML with a few additions (<code>markup.py</code>), example pictures made with the program's own functions
(<code>figures.py</code>).  <b>Every change to the program updates its page</b>: a new tool gets its explanation (what it does,
how to use it, how it works, an example), and each new menu item is listed in the <code>where</code> of its page — the tests
fail when a menu item has no page, when a link points nowhere, or when a page names other software.</p>
<p>The manual is also written in Spanish and Simplified Chinese (<code>translations/es/</code>, <code>translations/zh_CN/</code>,
read by <code>translation.py</code>): each page there keeps the fingerprint of the English page it translates.  A page whose
English changed since is shown in English until it is translated again — the tests list such pages, so that every change
reaches the translations too.</p>
""", code=("yispm/", "docs/DEVELOPER_GUIDE.md")),
        page("reference.about", "Licence, citation, version and contact",
             "Who made the program and how, its open-source licence, how to cite it, the third-party software it uses, "
             "and how to reach the author.",
             "<p><b>" + APP_NAME + "</b> " + __version__ + " — " + APP_TAGLINE + ".</p>"
             "<p><credit>" + INSPIRATION.replace(WSXM_URL, f"<a href='{WSXM_URL}'>{WSXM_URL}</a>") + "</credit></p>"
             "<p><b>Author:</b> " + AUTHOR + " (" + AUTHOR_AFFILIATION + ")<br><b>Email:</b> <a href='mailto:"
             + AUTHOR_EMAIL + "'>" + AUTHOR_EMAIL + "</a>" + SOURCE + "<br>" + COPYRIGHT + "</p>"
             "<h3>Licence</h3>"
             "<p>" + APP_NAME + " is <b>open-source software</b>, licensed under the <b>" + LICENSE_NAME + "</b>.  "
             """It is <i>free software</i>: you may use it for any purpose, study how it works, modify it and share it, modified or
not.  If you distribute it, or a modified version of it, to others:</p>
<ul>
<li>it must stay under the same licence (the GNU GPL, version 3 or any later version), and its source code must be made
available with it — a modified version can not be made closed source;</li>
<li>the copyright and licence notices must be kept intact: the file LICENSE, the notice at the top of each source file, and the
notices shown by <m>Help ▸ About</m>;</li>
<li>a modified version must say that it was modified, and when.</li>
</ul>
<p>The author keeps the authorship of the program: the copyright notice naming the author stays in every copy, and every modified
version keeps showing it in its About window.  The author asks that modified versions be distributed under another name, or be
clearly identified as modified versions of the program.</p>
<p>The program is provided <b>"as is", without warranty of any kind</b>; to the extent permitted by law, the author is not liable
for any damages arising from its use.  Check the results before relying on them, in particular in publications.  The data you analyse and the results you obtain are yours and may be published freely.  The full terms:
<m>Help ▸ License and Third-Party Notices</m>.</p>
<h3>Citing the program</h3>
<p>If the program contributes to your published research — an article, a thesis, a report, a presentation — please
acknowledge it by citing the software (with the version you used, shown by <m>Help ▸ About</m>):</p>
"""
             "<p style='margin-left:20px'><i>" + CITATION + "</i></p>"
             + WSXM_CREDIT +
             """
<p>A citation lets other researchers find the program and supports its development.  The same request is shown when the
program starts (<i>I accept</i> opens the program, <i>I decline</i> closes it) and, at all times, at the bottom left of the
workspace.</p>
<h3>How the program was made</h3>
"""
             "<p>" + AI_ACKNOWLEDGEMENT + "</p>"
             """
<h3>Third-party software</h3>
<p>Python, Qt for Python (PySide6) and Qt, pyqtgraph, NumPy, SciPy, Matplotlib, h5py and their dependencies are not part
of the program and stay under their own licences (listed in the same window).  The names of software, instruments and companies in
<m>Help ▸ Supported file formats</m> belong to their owners and only identify the file formats read.</p>
<h3>Version</h3>
<p>The version has two numbers, x.y (e.g. "1.0").  <m>Help ▸ About</m> shows it.</p>
<h3>Suggestions, questions and bug reports</h3>
<p>Very welcome — every message is read by the author: see [[reference.feedback]] (<m>Help ▸ Feedback and Bug Reports</m>).</p>
""",
             where=("Help ▸ About", "Help ▸ License and Third-Party Notices")),
        page("reference.feedback", "Suggestions, questions and bug reports",
             "Your suggestions, questions and bug reports are very welcome: how to send them, and what helps most.",
             "<p>Suggestions, questions and bug reports are <b>very welcome</b> and help to make the program even "
             "better: every message is read by the author.  Write to <a href='mailto:" + AUTHOR_EMAIL + "'>"
             + AUTHOR_EMAIL + "</a>, or use <m>Help ▸ Feedback and Bug Reports</m>: it opens your email program with "
             "a message ready to write — addressed to the author, with an outline to fill in, the program's version "
             "and the details of your computer, and, after files that could not be opened, their error messages.</p>"
             """
<h3>A bug report</h3>
<ul>
<li>what you did (the menu items, the settings), what you expected and what happened instead;</li>
<li>a <b>data file</b> that shows the problem, if you can share it: a file that does not open, or opens with wrong
values, is the most useful report of all — the reader of its format can then be fixed;</li>
<li>a screenshot of the window, and the text of any error message (<k>Ctrl+C</k> copies the text of a message
window);</li>
<li>the version and your system — written for you by <m>Help ▸ Feedback and Bug Reports</m> (the version is also in
<m>Help ▸ About</m>).</li>
</ul>
<h3>A suggestion</h3>
<p>A tool, a file format, an analysis or an improvement you would like: describe it and how it would help your work.  An
example — a figure of an article, a file, the reference of a method — helps to make it right.</p>
<h3>A question</h3>
<p>Anything about using the program, its tools or the methods behind them.  This manual may already answer it: try its
search (<k>Ctrl+F</k>), and [[reference.troubleshooting]].</p>
"""
             "<tip>Bug reports and suggestions can also be posted publicly on the program's GitHub page, where others "
             "can follow them: <a href='" + ISSUES_URL + "'>" + ISSUES_URL + "</a>.</tip>"
             "<note>If no email program opens (e.g. with a web mail), <i>Copy Message</i> copies the address, the "
             "subject and the message: paste them into a new email.</note>",
             where=("Help ▸ Feedback and Bug Reports",),
             see=("reference.about", "reference.troubleshooting"),
             code=("yispm/gui/feedback.py",)),
    ])
