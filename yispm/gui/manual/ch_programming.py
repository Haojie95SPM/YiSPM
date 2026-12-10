# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Programming interface — routines drawn as diagrams of the program's tools, run on many files."""

from __future__ import annotations

import html

from ..routine_blocks import BLOCKS, CATEGORIES, TYPES
from ..routine_engine import EXAMPLES
from .markup import page


def _blocks_table() -> str:
    """Every block, by category, with what goes in and out (made from the blocks themselves)."""
    rows = ['<table cellspacing="0" cellpadding="4">',
            '<tr><th align="left">Block</th><th align="left">In → out</th><th align="left">What it does</th></tr>']
    for category in CATEGORIES:
        rows.append(f'<tr><td colspan="3"><b>{html.escape(category)}</b></td></tr>')
        for block in (b for b in BLOCKS.values() if b.category == category):
            ins = ", ".join(" or ".join(TYPES[t] for t in p.types) for p in block.inputs) or "—"
            outs = ", ".join(TYPES[p.types[0]] for p in block.outputs) or "—"
            rows.append(f'<tr><td valign="top">{html.escape(block.title)}</td><td valign="top">{ins} → {outs}</td>'
                        f'<td>{html.escape(block.description)}</td></tr>')
    rows.append("</table>")
    return "\n".join(rows)


EXAMPLE_ITEMS = tuple(f"Programming interface ▸ Example routines ▸ {name}" for name in EXAMPLES)

CHAPTER = page(
    "programming", "Programming interface",
    "Routines drawn as diagrams of the program's own tools — no code written — and run on one file or many.",
    """
<p>A <b>routine</b> is a series of the program's tools to run on many files: read a topography, subtract its plane,
flatten it, save a picture and measure its roughness — for every file of a folder, or every file selected in the data
browser.  It is <b>drawn, not written</b>: each tool is a <b>block</b>, and <b>wires</b> carry the data from one block
to the next.  The blocks are the program's own tools (the same processing as the menus and tool bars), so a routine
gives exactly what the windows give.</p>
<ul>
<li><m>Programming interface ▸ Routine editor</m> draws, checks, saves and runs routines ([[programming.editor]]).</li>
<li><m>Programming interface ▸ Open routine</m> opens a routine saved before in the editor.</li>
<li><m>Programming interface ▸ Run a routine</m> runs a saved routine on its files without opening the editor
([[programming.run]]).</li>
<li><m>Programming interface ▸ Example routines</m> opens a ready routine to start from.</li>
</ul>
<p>Beyond the tools, a routine can decide (<i>If</i>, comparisons), repeat (<i>For loop</i>, <i>While loop</i>,
<i>For each</i>), reuse a part of itself (<i>Subroutine</i>), ask values when it runs (the front panel), compute with
formulas, gather values across files and tell what it does (probes): [[programming.decisions]], [[programming.loops]],
[[programming.panel]], [[programming.lists]].</p>
<tip>A routine only reads the files it runs on: what it makes is written in new files (by default in a folder
<code>YiSPM results</code> next to each file), never over the files read.</tip>
""",
    children=[
        page("programming.editor", "The routine editor",
             "Drag blocks onto the diagram, wire their outputs to inputs, set each block, save the routine.",
             """
<p><m>Programming interface ▸ Routine editor</m> opens the editor: the blocks on the left, the diagram in the middle,
the settings of the block selected on the right with the messages below them.</p>
<ol>
<li><b>Add blocks</b>: drag a block from the list on the left onto the diagram (or double-click it).  <i>Find a
block</i> filters the list by name or by what the blocks do.</li>
<li><b>Wire them</b>: press on an <b>output</b> (the round port on a block's right side) and drag to an <b>input</b>
(on another block's left side).  The wire takes the colour of what flows along it — <b>File</b>, <b>Image</b>,
<b>Curves</b>, <b>Grid</b>, <b>Values</b> (the legend under the list) — and an input that cannot take it refuses it,
the reason written in the messages.  An input takes one wire: a new one replaces it.  To <b>unwire</b>, drag the wire's
input end away and drop it anywhere.  A wire never makes a loop.</li>
<li><b>Set each block</b>: click it; its settings show on the right (each change at once).  The line at the bottom of
a block shows its main settings.</li>
<li><b>Check</b> tells what is missing before the routine can run: one <b>Files</b> block, every input wired (some
inputs are optional), an output block.  The line at the bottom of the editor says it too.</li>
<li><b>Run</b> (<k>F5</k>) runs it ([[programming.run]]).</li>
</ol>
<p>Move a block by dragging its title; select several with a rubber band (drag on the empty diagram); <k>Delete</k>
removes the blocks and wires selected (a block's wires go with it); <k>Ctrl+D</k> duplicates blocks with their settings.
The <b>wheel</b> zooms about the mouse, the <b>middle button</b> pans; on a touchpad (macOS, Linux) two fingers pan,
a pinch or <k>Ctrl</k> with two fingers zooms; <i>Fit</i> (<k>Ctrl+0</k>) shows the whole diagram.  A <b>Note</b>
block writes a comment on the diagram (it does not run).</p>
<p><i>New</i>, <i>Open...</i>, <i>Save</i>, <i>Save As...</i> (<k>Ctrl+N</k>, <k>Ctrl+O</k>, <k>Ctrl+S</k>,
<k>Ctrl+Shift+S</k>): routines are saved as <code>.yiroutine</code> files (text: the blocks, their settings, their
places and the wires).  <i>Examples</i> gives the example routines.  Closing the editor (or the program) asks to save a
changed routine.</p>
<how>
<p><b>Data</b>: a <b>File</b> is a path; an <b>Image</b> is one channel of an image file (its frame: size, offsets,
angle), processed by the blocks it went through — each one writes its processing in the image's notes; <b>Curves</b>
are the curves of a file (the channels chosen); a <b>Grid</b> is one channel of a grid or line spectroscopy;
<b>Values</b> are named numbers with their units (what an analysis block measures).  <b>Order</b>: every block runs
after the blocks wired into it (a topological order of the diagram); only the blocks leading to an output block run.</p>
</how>
""",
             where=("Programming interface ▸ Routine editor", "Programming interface ▸ Open routine"),
             code=("yispm/gui/routine_editor.py", "yispm/gui/routine_engine.py")),
        page("programming.run", "Running a routine",
             "The files it runs on, what it writes, the report — and the example routines.",
             """
<p><b>The files</b>: the <b>Files</b> block chooses them — <i>Selected in the data browser</i> (when Run is pressed),
<i>These files</i> (listed in the block: <i>Add files...</i>), or <i>Every file of a folder</i> (its <i>File mask</i>,
e.g. <code>*.sxm</code> or <code>*.sxm; *.dat</code>, with or without its subfolders).  The routine runs on them one
after the other.  Its settings show only what its choice needs and, under <i>Runs on</i>, the files it would run on
now: those selected in the data browser — the list follows as you select others there — or the folder's files its
mask takes (the files listed by hand: in their own list).  A folder's files of an ignored type (at first the JPEG
pictures: [[files.representation|Settings ▸ File Types]]) are left out — the block says how many —
unless the mask names the type (e.g. <code>*.jpg</code>).</p>
<p><b>Reading</b>: <i>Read image</i>, <i>Read curves</i> and <i>Read grid</i> take the channel named (e.g. Z, Current,
dI/dV, or part of the name; empty: the first one) — an image also in the scan direction chosen.  A file without it is
reported and the next one goes on.</p>
<p><b>Outputs</b>: <i>Save picture</i> (PNG, TIFF, JPEG in a palette; its colour range robust or full), <i>Save data</i>
(the program's own <code>.yidata</code>: it opens again, with the processing in its notes), <i>Save as text</i> (an
image as a matrix, curves in columns, a grid a spectrum per row), <i>Table of values</i> (a row per file, written as
CSV when every file is done), <i>Write text file</i> (texts, a line per file — e.g. values read in the file's name and
header, made into a line by Format text —, written when every file is done; a first line of your own, e.g. the names
of the columns; added to the end of the file if chosen) and <i>Show in a window</i> (at most the number chosen).  Each
saving block has a
<i>Folder</i> (empty: <code>YiSPM results</code> next to each file) and a <i>File name</i> made of {file} (the file
read), {name}, {channel} and {n} (the file's number in the run); a file of the same name is replaced.</p>
<p><b>Run</b> shows a progress bar (<i>Stop</i> ends the run after the block running), then the report: the files
done, those that failed and why (the block and its message), the files written — <i>Show the folder</i> opens the
folder of the first one.  The messages keep the report.  <m>Programming interface ▸ Run a routine</m> runs a saved
routine the same way without opening the editor.</p>
<p><b>Example routines</b> (<m>Programming interface ▸ Example routines</m>, or <i>Examples</i> in the editor):
<i>Level and save pictures</i> (plane, flatten, a picture of each image), <i>Roughness table of every image</i> (a
table of Sq, Sa, … per file), <i>2D FFT of every image</i> (the image and its transform saved), <i>Average spectrum of
every grid</i> (smoothed, saved as text), <i>Smooth and differentiate spectra</i> (the derivative saved, and a table of
the curves' maxima, minima and integrals), <i>Save only the flat images (If)</i> (a decision: the rough ones told in the
messages), <i>Average of all the images (across files)</i>, <i>Smooth three times (For loop)</i> (a loop, a probe in
it), <i>Roughness against the file's number</i> (a value of every file as a curve) and <i>Maps of a grid as an
animated GIF</i>, <i>Superconducting gap fit of every spectrum</i> (a batch of gap fits — see below) and <i>File names
and headers to a text file</i> (the temperature written in each file's name, its bias read in its header, a line per
file of a text file; its Bias and Set point metadata in a table — see [[programming.panel]]), and four more with the
names and headers of the files: <i>Pictures named after the file name and its header</i> (the sample — the name's
first part at “_” —, the temperature written in the name and the bias of the header name each picture:
<code>TaSSe_340mK_900 mV.png</code>), <i>Only the files below 1 K (temperature in the name)</i> (Number in text in K,
Compare, Not, <i>Skip file if</i>: the others — 4.2K, or no temperature in the name — skipped, the report telling
why; the test comes first, so a file skipped is not even read), <i>Header values of every file in a table</i> (Header
value Bias and Setpoint, the temperature of the name: Make values → Table of values) and <i>Find a line in the
headers</i> (Header lines → Find in list: the files whose header has a word — Lock-in at first — written in a text
file with the line found; the others told in the messages).  Each one runs on the files selected in the data browser
at first: change its blocks as needed — e.g. the word searched, the unit, the limit.</p>
<example title="A batch of superconducting gap fits">Programming interface ▸ Example routines ▸ Superconducting gap
fit of every spectrum: <b>Files</b> (the spectra selected in the data browser) → <b>Read curves</b> →
<b>Superconducting gap fit</b> (Dynes, 4.2 K, starting values Δ = 1 meV; Γ = 0.05 meV: click it to choose the model,
the temperature, the tip, the background, the range, other starting values or fixed parameters) — then three ways out:
<b>Table of values</b> (Δ, Γ, G0… with their errors, R², of every file: one CSV), <b>Save as text</b> (each file's
fitted curve) and <b>Get a value</b> (Δ) → <b>Probe</b> (each Δ written in the messages as the run goes) →
<b>Collect across files</b> → <b>List to curve</b> → <b>Save as text</b> and <b>Show in a window</b> (Δ against the
file's number, once every file is done).  Select the spectra, set the fit, Run (or Test on the first file first).
</example>
<p><i>Test on the first file</i> (<k>Shift+F5</k>) runs the routine on its first file only: with probes, the way to
see what each block makes before running on hundreds of files.</p>
""",
             where=("Programming interface ▸ Run a routine", *EXAMPLE_ITEMS),
             code=("yispm/gui/routine_engine.py",)),
        page("programming.decisions", "Decisions and errors",
             "If, Select, Merge branches, comparisons, Default on error, Skip file if, Stop run if.",
             """
<p>A routine can decide, for each file, what to do:</p>
<ul>
<li><b>If</b>: its <i>Condition</i> (a Boolean: a red port) sends its <i>Data</i> down the <i>True</i> or the
<i>False</i> output; the blocks wired after the other output <b>do not run</b> for this file (nothing saved, nothing
counted).  <b>Merge branches</b> joins the two branches again: it passes on whichever ran.  <b>Select</b> gives A or B
by a condition (both made).</li>
<li>Conditions are made by <b>Compare</b> (A &gt; B, ≥, &lt;, ≤, =, ≠ — B typed when not wired, also texts), <b>In
range</b>, <b>Text matches</b> (contains, starts with, wildcards, regular expressions: e.g. the file's name), and
combined by <b>And / Or</b> and <b>Not</b>; <b>Yes / no</b> is a constant.</li>
<li><b>Skip file if</b>: the file left out (reported as skipped, not as failed) when its condition is true;
<b>Stop run if</b>: the run ends after this file.</li>
<li><b>Errors</b>: a block that cannot run on a file (a file without a grid, a fit that fails…) sends its error on along
its wires instead of a result; an output block reached by it reports the file failed with that message, and the next
file goes on.  <b>Default on error</b> catches it: it passes on its <i>Data</i> when they could be made, else its
<i>Fallback</i> (the error written in the messages if chosen) — the file goes on.</li>
</ul>
<example title="Save only the flat images">Read image → Plane → Roughness → Get a value (RMS) → Compare (&lt; 0.2 nm) → the
condition of an If whose Data is the levelled image; its True output into Save picture.  The rough images are not saved
(Format text and a Message, on the False branch, tell which).</example>
""",
             code=("yispm/gui/routine_logic.py", "yispm/gui/routine_engine.py")),
        page("programming.loops", "Loops and subroutines",
             "For loop, While loop, For each, Subroutine: diagrams of their own, the value carried from one iteration "
             "to the next.",
             """
<p>A <b>For loop</b>, a <b>While loop</b>, a <b>For each</b> and a <b>Subroutine</b> are blocks with a diagram of
their own (a dashed frame around them): <b>double-click</b> one (or <i>Edit its diagram…</i> in its settings) and draw
what it does in the window that opens, with the same blocks; <i>OK</i> keeps it.  Loops may hold loops.</p>
<ul>
<li>In a loop's diagram, <b>Loop iteration</b> gives the <i>Value</i> carried from the iteration before — what was
wired into the loop's <i>Start</i> the first time —, the <i>Item</i> (For each), <i>Extra</i> (wired into the loop,
the same each time) and the <i>Index</i> (0 the first).  <b>Loop next</b> takes the <i>Value</i> for the next
iteration, a result to <i>Collect</i> and <i>Continue</i> (false: the loop stops).</li>
<li>Out of the loop come <i>Last</i> (the value after the last iteration), <i>All</i> (what was collected, one item
per iteration: a list) and <i>Iterations</i>.</li>
<li><b>For loop</b>: <i>Count</i> times (wired or typed); <i>Continue</i> false stops it early.  <b>While loop</b>:
again and again while <i>Continue</i> is true (wire a condition into it; <i>At most</i> stops a loop that never ends,
reported as an error).  <b>For each</b>: once for each item of its <i>List</i>.</li>
<li><b>Subroutine</b>: <i>In 1–3</i> go into its diagram (its <b>Subroutine inputs</b> block), <i>Out 1–2</i> come
out (its <b>Subroutine outputs</b> block) — a part of a routine used as one block.  <i>Save diagram…</i> keeps it in a
file; <i>Load diagram…</i> puts it in another routine.</li>
<li>A saving block in a loop writes once per iteration: {i} in its file name is the iteration (1, 2, 3…).</li>
</ul>
<example title="Smooth until flat enough">A While loop: Loop iteration's Value → Gaussian smooth → Loop next's Value;
the smoothed image → Roughness → Get a value (RMS) → Compare (&gt; 0.1 nm) → Continue.  Its Last: the image smoothed
just enough.</example>
<how>
<p>A loop runs its diagram once per iteration, its blocks in the order of their wires; the value of <i>Loop next</i>
becomes that of <i>Loop iteration</i> at the next one (a shift register).  Errors in it make the loop fail (its error
flows on).</p>
</how>
""",
             code=("yispm/gui/routine_logic.py", "yispm/gui/routine_editor.py")),
        page("programming.panel", "The front panel, numbers, texts and probes",
             "Values asked at Run, constants, arithmetic, formulas, texts, information of the data, probes.",
             """
<ul>
<li><b>Front panel</b>: a <b>Number</b>, <b>Text</b>, <b>Yes / no</b>, <b>Choice</b> or <b>Folder control</b> is a
value asked when Run is pressed (a window lists them with their labels): e.g. a threshold, the folder of the results
(wire it into the <i>Folder</i> input of the saving blocks; a text wired into <i>Name</i> names the file).</li>
<li><b>Numbers</b>: <b>Number</b> (a constant), <b>Arithmetic</b> (+ − × ÷ ^, smaller, larger, remainder…; B typed
when not wired), <b>Function</b> (|A|, √, exp, ln, sin…, rounded), <b>Formula</b> of a, b, c, d (e.g.
<code>sqrt(a^2 + b^2) / c</code>), <b>Get a value</b> (one of the values of an analysis, e.g. RMS), <b>Make values</b>
and <b>Merge values</b> (for a table).</li>
<li><b>Image formula</b>: a new image pixel by pixel from A (and B, c, d, and x, y the pixel's place), e.g.
<code>log10(abs(A))</code>, <code>A - 0.5*B</code>, <code>where(A &gt; c, A, c)</code>; <b>Curve formula</b>: every
curve's y from x and y, e.g. <code>y / max(y)</code>.  Formulas know + − * / ^, comparisons, and, or, not,
<code>x if c else y</code>, the functions sqrt, exp, ln, log10, log2, sin, cos, tan, asin, acos, atan, atan2, sinh,
cosh, tanh, abs, sign, floor, ceil, round, hypot, clip, where, isnan, pow, min, max, mean, median, std, sum, and pi, e;
they are read by the program itself, never run as code.</li>
<li><b>Text</b>: a constant, <b>Join texts</b>, <b>Format text</b> (fields {a} {b} {c}, {file}, {n}, {i}; numbers
formatted as asked: {a:.3g}), <b>Text matches</b>, <b>Number to text</b> (with its unit: 5.16 nm), <b>Text to
number</b>; and to take texts apart — e.g. the parts of a file's name: <b>Split text</b> (at a separator such as
“_”, into lines, into words, or at a regular expression: a list), <b>Part of a text</b> (part 2 of
“TaSSe_240206_340mK_127” at “_” is “340mK”; 0 the first, −1 the last), <b>Scan text</b> (a template read back, the
opposite of Format text: <code>{a}_{b}_{c}mK_{d}</code> gives a = TaSSe, b = 240206, c = 340, d = 127; * leaves a part
out), <b>Match pattern</b> (a regular expression: the match, its groups, what is before and after — e.g.
<code>(\\d+)mK</code>), <b>Number in text</b> (the numbers written in a text with their units: the first, the second…
the last, or the one in a unit — “K” finds 340mK = 0.34 K whatever its place, “V” finds 500mV; a number inside a
word, Au111, is not one; 1T-TaSSe holds “1T”, one tesla, so ask for the unit you want), <b>Text subset</b> (from a
character, so many), <b>Replace text</b>, <b>Change text</b> (upper or lower case, capitalised, spaces removed) and
<b>Text length</b>.  What is not found (a pattern, a number) is no error: their <i>Found</i> output says so, for an
<i>If</i>.</li>
<li><b>Information</b>: of a file (its name without and with its extension, folder, the name of its folder alone,
whole path, extension, size, when it was last changed, its number in the run), an image (pixels, size, channel, unit),
curves, a grid; <b>Metadata value</b> (e.g. Bias, Setpoint, Temperature from the header: a number and a text — of the
data read, or of the file itself, wired from Files); <b>All metadata</b> (every entry of the header and information,
or those whose name has one of the words typed, e.g. <code>Bias; Set point</code>: their names and values as lists,
the numbers among them as values for a <i>Table of values</i>, all as a text); <b>Header lines</b> (the text at the
start of a file, its header, line by line: up to where its data begin, or a text of your own) and <b>Header value</b>
(the line of the header with a name in it, e.g. <code>Bias</code> or <code>Scan&gt;pixels</code>, and the value after
it — on its line, or on the next one when the name is alone, as <code>:BIAS:</code> — as a text and as a number).
Header lines and Header value read headers written as text; a header the program reads but that is not text (e.g.
a binary header) is in Metadata value and All metadata — to decide by them, or write them in a table.</li>
<li><b>Probes</b>: a <b>Probe</b> writes what flows along its wire in the messages, for each file and each iteration
(a number, a text, an image's pixels and range, an error, a branch not taken), and passes it on; a <b>Message</b>
writes a text.</li>
</ul>
""",
             code=("yispm/gui/routine_logic.py", "yispm/gui/routine_text.py")),
        page("programming.lists", "Lists, and values across files",
             "Ranges, the channels of a file, the maps of a grid, list tools, Collect across files.",
             """
<p>A <b>list</b> (a double wire) holds several items: numbers, images, anything.  <b>Range</b> (from, to, by),
<b>List of numbers</b> (typed), <b>Channels of a file</b> (its image channels: e.g. the frames of a movie, forward and
backward) and <b>Maps of a grid</b> make lists; <b>Count</b>, <b>Item of a list</b> (0 the first, −1 the last),
<b>Append</b>, <b>Join lists</b>, <b>Reverse list</b>, <b>Find in list</b> (the first item that contains, starts
with… a pattern — e.g. a header's line with “Bias” — and its index), <b>Average images</b> (mean or median, aligned
if chosen),
<b>Statistics of a list</b> and <b>List to curve</b> use them; <b>For each</b> runs a diagram for each item; <b>Save
animated GIF</b> and <b>Save movie</b> write a list of images.</p>
<p><b>Collect across files</b> gathers what it receives from every file into one list: the blocks after it run
<b>once, when every file is done</b> — e.g. the average of all the images, the roughness of every file against its
number (List to curve, then Save as text or Show in a window).  Those blocks can take only what comes after the
collect (or constants): Check says so otherwise.</p>
""",
             code=("yispm/gui/routine_logic.py", "yispm/gui/routine_engine.py")),
        page("programming.fits", "Fits with starting values",
             "The nonlinear, force-distance, custom defined, superconducting gap and Kondo fits as blocks.",
             """
<p>The fits of <m>Advanced process ▸ Fitting</m>, <m>Superconducting gap</m> and <m>Kondo resonance</m> are blocks
too (Fitting &amp; peaks): <b>Nonlinear curve fit</b> (a function of its library: Gauss, Lorentz, Voigt, exponentials,
Boltzmann, Lennard-Jones, Morse…), <b>Force-distance fit</b> (van der Waals, electrostatic, Hertz, DMT, Sneddon,
films…), <b>Custom defined fit</b> (a formula of x typed: every other name in it is a parameter), <b>Superconducting
gap fit</b> (BCS, Dynes, anisotropic, d-wave, two gaps, McMillan, pair breaking…, with the temperature, lock-in
broadening, tip and background) and <b>Kondo resonance fit</b> (Fano, Frota, Lorentzian, split).</p>
<ul>
<li><b>Starting values</b>: <code>name = value</code> pairs, separated by <code>;</code> (or on lines of their own),
a value with its unit if wished — e.g. <code>Δ = 1.2 meV; Γ = 0.05 meV</code>, <code>xc = 20 mV; w = 5 mV</code>.
The parameters not given are found from the curve, as <i>Initialize</i> finds them in the fit windows.  The line
under the block (and the list of functions) shows each function's parameters; Greek names may be typed in letters
(Delta, Gamma, nu, alpha…).</li>
<li><b>Fixed</b>: the same pairs, those parameters kept at their value (e.g. <code>ν = 0.3; R = 20 nm</code> for a
Hertz fit).  The parameters a fit window keeps fixed at first stay so (e.g. a gap's T at the temperature set, V0 at 0)
unless named in <b>Free</b>.</li>
<li><b>From</b> / <b>To</b>: the range fitted (with its unit; empty: the whole curve); <b>Curves fitted</b>: the first
curve or every curve; <b>Iterations at most</b>.  The gap and Kondo fits: <i>Fit until converged</i> or the <i>Best
fit</i> (ranges, starting values and backgrounds tried, the best kept), as their windows.</li>
<li>Out: <b>Values</b> — every parameter with its error (in its unit: an energy in eV for a bias in V), R², the reduced
χ² and the points fitted (every curve: each name preceded by the curve's) — for a table, a decision (Compare) or a
plot across files; <b>Curves</b> — the fitted curves over the range, to save or show.</li>
</ul>
<example title="A gap map of many spectra">Files (every spectrum of a folder) → Read curves → Superconducting gap fit
(Dynes, 1.3 K, starting values Δ = 1 meV) → Table of values: Δ, Γ and their errors of every file in one CSV; with Get a
value (Δ), Collect across files and List to curve, Δ against the file's number.</example>
<p>A fit that cannot be made on a file (a curve unlike the model) is that file's error: <i>Default on error</i>
catches it, else the file is reported failed and the next one goes on.</p>
""",
             code=("yispm/gui/routine_fits.py",)),
        page("programming.blocks", "The blocks",
             "Every block of the routine editor: what goes in, what comes out, what it does.",
             "<p>The blocks by category (in the editor: hold the mouse over a block, or click it, for its settings)."
             "</p>\n" + _blocks_table(),
             code=("yispm/gui/routine_blocks.py",)),
    ])
