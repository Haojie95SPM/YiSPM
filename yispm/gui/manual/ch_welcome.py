# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: the first page (Welcome) and how to read the manual."""

from ... import INSPIRATION, WSXM_URL
from .markup import page

# The software that inspired the program (user's wish: said on the first page)
INSPIRATION_CREDIT = ("<p><credit>" + INSPIRATION.replace(WSXM_URL, f"<a href='{WSXM_URL}'>{WSXM_URL}</a>")
                      + "</credit></p>\n")

CHAPTER = page(
    "welcome", "Welcome to YiSPM",
    "Software for reading, displaying, processing and analysing scanning probe microscopy data.",
    """
<p><b>YiSPM</b> reads the data of scanning probe microscopes — <b>scanning tunnelling microscopy</b> (STM),
<b>scanning tunnelling spectroscopy</b> (STS) and <b>atomic force microscopy</b> (AFM) — from the file formats of
many instruments, shows them in windows you can arrange freely, and offers the tools to level, filter, measure,
fit and present them.  The list of the file formats it reads is in <m>Help ▸ Supported file formats</m>.</p>
""" + INSPIRATION_CREDIT + """

<h3>What you can do with it</h3>
<ul>
<li><b>Browse and open data</b>: the [[files.browser]] shows previews of every file of a folder, already levelled
if you wish, and marks where spectra were measured on the images.</li>
<li><b>Look at images</b> (topography, current, dI/dV maps, AFM channels) in 2D or 3D, with palettes, colour scales,
scale bars and axes ready for a publication — see [[windows.image]] and [[display]].</li>
<li><b>Process images</b>: planes, flattening of scan lines, filters, Fourier filtering, zooms, profiles, rotations,
masks and repairs — see [[process]].</li>
<li><b>Analyse images</b>: roughness, grains and islands, terraces and step heights, correlations — see
[[analysis]].</li>
<li><b>Work with spectra</b> (I(V), dI/dV, Z(V), force and frequency shift curves): derivatives, normalisations,
bias offset and lock-in calibrations, averages — see [[curves]].</li>
<li><b>Explore grid and line spectroscopy</b>: maps at every bias, the spectrum of any point, cuts, waterfalls —
see [[windows.grid]] and [[windows.line]].</li>
<li><b>Fit and model</b>: linear, polynomial, nonlinear and your own functions; superconducting gaps; Kondo
resonances; peaks and baselines — see [[advanced]].</li>
<li><b>Advanced spectroscopic imaging</b>: gate dependent STS and imaging, quasiparticle interference (QPI),
Lawler–Fujita drift correction, geometric phase analysis, spectroscopic maps, ncAFM force deconvolution and KPFM.</li>
<li><b>Share the results</b>: copy pictures and vector graphics into presentations, numbers into spreadsheets,
save pictures, data files and whole sessions — see [[files.clipboard]], [[files.save-as]] and [[files.sessions]].</li>
</ul>

<tip>New to the program?  Read [[start]] first: it shows the main window and walks through three short examples
— an image, a spectrum and a grid spectroscopy — from opening the file to the finished result.</tip>

<p><b>YiSPM is open-source software</b> (GNU General Public License v3): free to use, study, modify and share, for
any purpose; copies and modified versions that are shared must stay under the same licence, with their source code
and the author's copyright notices.  If it contributes to your published research, please cite it, together with
the software that inspired it — see [[reference.about]].</p>

<p><b>Your feedback is welcome.</b>  Suggestions, questions and bug reports help to make the program even better, and
every message is read by the author: <m>Help ▸ Feedback and Bug Reports</m>, or see [[reference.feedback]].</p>

<h3>Contents</h3>
<contents/>
""",
    code=("main.py", "yispm/gui/main_window.py"),
    children=[
        page("welcome.manual", "How to use this manual",
             "The index, the search, links, and how to read a page.",
             """
<p>This window is the manual.  It stays open beside the program (or behind it) while you try what you read; open it
again with <m>Help ▸ User manual</m> or <k>F1</k>.</p>
<h3>Finding a page</h3>
<ul>
<li><b>Index</b> (left): the chapters in bold, each with its pages.  Click a page to read it; point at it for a
one-line summary.</li>
<li><b>Search</b> (above the index, <k>Ctrl+F</k>): type one or several words — the index keeps only the pages that
hold <i>every</i> word, and the words are highlighted in yellow on the page.  <k>Enter</k> opens the first page found,
<k>Esc</k> clears the search.  Search for a tool's name ("flatten"), a quantity ("step height"), a menu name
("Settings"), a word of a window ("Saturate")…</li>
<li><b>Links</b> (blue) go to other pages; <b>Back</b> / <b>Forward</b> (<k>Alt+Left</k> / <k>Alt+Right</k>) return
along the pages you read; <b>Contents</b> goes to the first page.</li>
<li><b>Previous page</b> / <b>Next page</b> (<k>Ctrl+Page Up</k> / <k>Ctrl+Page Down</k>) follow the index, so the
manual can be read from start to end like a book.</li>
<li><b>A−</b> / <b>A+</b> (or <k>Ctrl</k> + mouse wheel) change the size of the text.  The window remembers its
place, the text size and the page you read last.</li>
</ul>
<h3>How a page is organised</h3>
<p>Each page about a tool follows the same plan:</p>
<ol>
<li>a one-line <b>summary</b> under the title;</li>
<li><b>Where to find it</b>: the menu items, with the icon of the tool bar button and the keyboard shortcut — the
icons are those of your program;</li>
<li>what the tool does and <b>how to use it</b>, step by step, with its options;</li>
<li><b>How it works</b> (grey box): the method inside, written out so that you know exactly what was done to your
data — <b>the data taken</b> (which values, which pixels or points, which channel), <b>the computation</b> with its
formulas written explicitly (the symbols are those of [[welcome.conventions]]) and <b>the result</b> (what is shown or
written, in which unit);</li>
<li><b>Examples</b> (green boxes; some with pictures made by the program's own functions on synthetic data),
<b>tips</b> (blue) and <b>notes</b> (orange: limits and pitfalls);</li>
<li><b>See also</b>, and <b>In the code</b>: the files of the program where the tool is written (for those who work
on the program itself; see [[reference.code]]).</li>
</ol>
<note>The two pages [[reference.menus]] and [[reference.toolbars]] are made from the running program each time
they are shown: they list every menu item and every tool bar button with its icon, shortcut and description, and
link each one to the page that explains it.</note>
""",
             where=("Help ▸ User manual",), code=("yispm/gui/manual/",)),
        page("welcome.conventions", "Conventions and words used",
             "How menus, keys and buttons are written, and the words the manual uses for windows and data.",
             """
<h3>Writing conventions</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><m>Process ▸ Plane ▸ Global plane</m></td><td>a menu item: the menu, then the submenus, then the item</td></tr>
<tr><td><k>Ctrl+D</k></td><td>a key or a combination of keys</td></tr>
<tr><td><i>Create window</i></td><td>a button, a box or an option of a window</td></tr>
<tr><td>Image tool bar ▸ Plane</td><td>a button of a tool bar</td></tr>
</table>
<h3>Words used</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Workspace</b></td><td>the grey area of the main window that holds the windows of data and the
data browsers.</td></tr>
<tr><td valign="top"><b>Data window</b></td><td>a window showing one dataset: an image, curves, a grid or a line
spectroscopy, a movie… (see [[windows]]).</td></tr>
<tr><td valign="top"><b>Active window</b></td><td>the data window clicked last (its title bar is highlighted).  The
menus and tool bars act on it.</td></tr>
<tr><td valign="top"><b>Plot clicked last</b></td><td>a window can hold several plots (e.g. the map and the spectrum of
a grid): the copy, save and tool bar commands act on the one you clicked last.</td></tr>
<tr><td valign="top"><b>Map</b></td><td>an image of values: a scan image, or the map of a grid or line spectroscopy.
</td></tr>
<tr><td valign="top"><b>Channel</b></td><td>one measured signal of a file (Z, current, dI/dV, amplitude, phase…), often
in a forward and a backward direction.</td></tr>
<tr><td valign="top"><b>Sweep</b></td><td>the quantity varied during a spectrum (bias, Z, time…), and its values.</td></tr>
<tr><td valign="top"><b>As displayed</b></td><td>the data with the window's processing applied (plane, filters…), in the
channel and direction shown — what most tools take, see [[start.concepts]].</td></tr>
<tr><td valign="top"><b>Processing bar</b></td><td>the line on top of each data window that lists, in order, what has
been done to the data shown.</td></tr>
<tr><td valign="top"><b>New window</b> / <b>in place</b></td><td>some tools open their result in a new window (the
first one unchanged), others change the window itself (Undo goes back).</td></tr>
</table>
<p>Physical words (dI/dV, setpoint, lock-in, Bragg peak, CDW…) are explained in the [[reference.glossary]].</p>
<h3>Symbols used in the formulas</h3>
<p>The <i>How it works</i> boxes write the computations with these symbols:</p>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><i>z</i><sub>i,j</sub></td><td>the value of the pixel in column <i>i</i> (along X, the fast scan
direction, 0 … <i>N</i><sub>x</sub> − 1 from the left) of scan line <i>j</i> (0 … <i>N</i><sub>y</sub> − 1) of an image
as displayed; <i>z</i>′ is the value after the tool.  Lines are counted from the top of the picture unless a formula says
otherwise.</td></tr>
<tr><td valign="top"><i>N</i><sub>x</sub>, <i>N</i><sub>y</sub>, <i>N</i></td><td>the number of columns, of lines, and
of pixels (or points) <b>with data</b> taken by the computation.</td></tr>
<tr><td valign="top">Δ<i>x</i>, Δ<i>y</i></td><td>the size of a pixel along X and Y (frame width / <i>N</i><sub>x</sub>,
height / <i>N</i><sub>y</sub>); <b>r</b> = (<i>x</i>, <i>y</i>) a position on the sample.</td></tr>
<tr><td valign="top"><i>x</i><sub>k</sub>, <i>y</i><sub>k</sub></td><td>the points of a curve, <i>k</i> = 0 … <i>n</i> − 1
(<i>x</i>: the sweep — bias <i>V</i>, Z, time, distance —; <i>y</i>: the value — current <i>I</i>, <i>g</i> =
d<i>I</i>/d<i>V</i>…).</td></tr>
<tr><td valign="top">Σ, ⟨ ⟩</td><td>a sum, and a mean ⟨<i>z</i>⟩ = (1/<i>N</i>) Σ <i>z</i>, over the pixels or points
taken (those with data).</td></tr>
<tr><td valign="top">σ</td><td>the standard deviation σ = √(⟨<i>z</i>²⟩ − ⟨<i>z</i>⟩²) (divided by <i>N</i>, not
<i>N</i> − 1, unless said otherwise).</td></tr>
<tr><td valign="top">med, MAD, σ̂</td><td>the median; the median absolute deviation MAD = med |<i>z</i> − med <i>z</i>|;
and the <b>robust standard deviation</b> σ̂ = 1.4826 × MAD, equal to σ for Gaussian noise but not inflated by spikes,
steps or adsorbates.</td></tr>
<tr><td valign="top">least squares</td><td>the parameters <i>p</i> of a model <i>f</i> that minimise χ² = Σ
[<i>y</i><sub>k</sub> − <i>f</i>(<i>x</i><sub>k</sub>; <i>p</i>)]² (with weights <i>w</i><sub>k</sub> when said:
Σ <i>w</i><sub>k</sub> [ … ]²).</td></tr>
<tr><td valign="top"><i>F</i>(<b>k</b>), FFT</td><td>the discrete Fourier transform computed by the fast Fourier
transform: <i>F</i>(<i>k</i><sub>u</sub>, <i>k</i><sub>v</sub>) = Σ<sub>i,j</sub> <i>z</i><sub>i,j</sub>
exp[−2πi (<i>u i</i>/<i>N</i><sub>x</sub> + <i>v j</i>/<i>N</i><sub>y</sub>)], with <i>k</i><sub>u</sub> = <i>u</i>/(<i>N</i><sub>x</sub>Δ<i>x</i>) (in
1/wavelength; × 2π in the 2π/wavelength convention).</td></tr>
<tr><td valign="top">*, ⊗</td><td>a convolution: (<i>f</i> * <i>g</i>)(<i>x</i>) = ∫ <i>f</i>(<i>x</i>′) <i>g</i>(<i>x</i> −
<i>x</i>′) d<i>x</i>′ (a sum for sampled data).</td></tr>
<tr><td valign="top">no data</td><td>a pixel or point without a value (a scan stopped early, a masked or cut corner):
left out of every sum, mean, median and fit, and left without data in the result.</td></tr>
</table>
""", see=("reference.glossary", "start.concepts")),
    ])
