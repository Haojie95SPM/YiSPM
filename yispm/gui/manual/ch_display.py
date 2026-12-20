# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Display and figures — palettes, the colour scale, the axes of maps, texts, the scale bar, the 3D
view, the look of graphs, copying a design, and making figures for publications."""

from .markup import page

CHAPTER = page(
    "display", "Display and figures",
    "Colours, colour scales, axes, texts, scale bars, 3D views and the look of graphs — up to journal figures.",
    """
<p>None of these tools change the data: they change how a map or a graph looks on screen, in copies and in saved
pictures.  The look is kept with the window (copies, duplicates, sessions).</p>
""",
    children=[
        page("display.palette", "Palette settings",
             "Choose or edit the colour palette of a map; reverse the colours; where the palettes come from.",
             """
<p><m>Process ▸ Palette Settings</m> (Image tool bar: the red, green and blue bands) opens the <i>Palette settings</i>
window of the active map — an image, a grid or a line map.  <b>It is the only place where the colours of a map are
changed.</b></p>
<h3>The window</h3>
<ul>
<li>The map with the palette, and the palette's <b>red, green and blue curves</b> (entries 0 … 255 from left to right,
intensity upwards).  Choose a colour (<i>Color Selection</i>), <b>drag its control points</b>, click to add a point,
right-click a point to remove it; <i>Invert</i>, <i>Undo</i>, <i>Redo</i>.</li>
<li><i>Brightness</i> and <i>Contrast</i>; <i>Smooth</i> (the selected curve as a spline, its ends with the slope of
their segments — <i>Derivate Automatic</i> — or flat — <i>Zero</i>); <i>Replace a palette position with other
color</i>; <i>Palette Mode</i> Continuous or Discrete (bands of colour).</li>
<li>On the right, the palette as a colour bar with the map's range; <i>Copy to Clipboard</i> copies it as <b>vector
graphics</b> (one rectangle filled with the palette's gradient, the ticks and values as lines and text).</li>
<li>Below, the <b>list of palettes</b>: a click or the arrow keys show one at once.  The window opens on the map's
palette (a palette edited and not saved is listed first, in italics, to come back to it).</li>
<li><i>Save palette</i> (floppy) saves it as a <code>.lut</code> file in the palette folder; <i>Create new merged
palette</i> joins two palettes at a chosen entry.  <i>OK</i> gives the palette to the window (an edited palette not
saved is called "… (edited)").</li>
</ul>
<h3>Where the palettes come from</h3>
<p>All palettes come from <b>one palette folder</b> — <i>Selected Folder</i> here, the same setting as <m>File ▸
Settings</m> ▸ <i>Palette folder</i>.  At first it is the program's <code>palettes</code> folder (Default,
Nanox, Gray, Blue-White-Red, viridis, inferno, plasma, magma and others); the palette folder of another SPM program can
be chosen as well (its <code>.lut</code> files are read as they are; two files of the same name are listed once).
<b>Default</b> is the program's default palette.  New palettes can be made from a picture of a colour bar or from
Matplotlib's colour maps: [[advanced.palette-gen]].</p>
<h3>Reverse</h3>
<p><m>Process ▸ Reverse</m> (the "-Z" button, pressed while on) reverses the colours of the map: high values take the
colours of low ones.  The processing bar says <i>Display: reversed colours</i>.</p>
<how>
<p>A palette is a list of control points (entry, intensity) for each of red, green and blue; the 256 colours are
interpolated between them (straight lines, or a spline after <i>Smooth</i>).  A value <i>z</i> of the map takes the
entry 255 × (<i>z</i> − low) / (high − low), low and high being the ends of the colour scale ([[display.zscale]]).
The program's <code>.lut</code> files start with the header <code>YiSPM palette file</code>, followed by the control
points of each colour (<code>[Red Info]</code>, <code>[Green Info]</code>, <code>[Blue Info]</code>…).</p>
</how>
""",
             where=("Process ▸ Palette Settings", "Process ▸ Reverse"),
             code=("yispm/gui/palette_dialog.py", "yispm/gui/palettes.py", "yispm/gui/colormaps.py")),
        page("display.zscale", "Colour scale and Z scale control",
             "The colour bar of a map, its range (contrast), saturation, symmetry about 0, and the look of the bar.",
             """
<p><m>Process ▸ Colour Scale Bar</m> shows or hides the colour bar of the map.  The colour scale goes from the
<b>lowest to the highest value</b> of the image as shown (after processing), and the bar numbers both ends.  Its two
handles rest at the ends: drag one inwards to spread the colours over part of the range (the other end keeps its
value).  Grid and line maps leave out the 0.5 % most extreme values.</p>
<h3>The Z scale control (double-click the colour bar)</h3>
<ul>
<li><i>Image Z Scale</i>: the map's own range (read only); <i>User Z Scale</i>: the range the colours spread over;
<i>User Z Offset</i>: where it starts above the start of the image's range.  The lowest and highest values of the map
are given, so that a spike outside the colour range is told.</li>
<li><i>Final Z Scale</i>: the same colour bar as next to the map — drag its arrows, or type its two ends.  The numbers
are in the unit of the map's colour bar (e.g. fA).</li>
<li><b>Saturate each end</b> (+ <i>Apply</i>): the colours spread over the values except the given percentage of the
lowest and of the highest ones (0 %: lowest to highest).  <b>Symmetric About 0</b>: −m … +m, m the larger end — zero
in the middle of the bar, for difference or phase maps.</li>
<li><b>Colour Bar</b> group — the look of the bar: <i>Numbered ticks</i> (Auto: round values and the two ends; 2 … 21
evenly spaced), <i>Decimals</i>, <i>Font size</i>, <i>Bar width</i>, the <i>Unit</i> of the numbers (Auto, or one chosen,
e.g. nm for heights of a few hundred pm), the <i>Label</i> (the map's quantity, or your own text, or none);
<i>Default</i>.</li>
<li><i>Restore Image Z scale</i> goes back to the map's own range (the only place for it).  <i>Copy to Clipboard</i>
copies the colour scale with its values as vector graphics.  <i>OK</i> keeps the changes, <i>Cancel</i> puts the colours
and the bar back.  The map follows each change.</li>
</ul>
<how>
<p><b>Data taken</b>: the values of the map as shown (after processing), <i>z</i><sub>i,j</sub>; the data themselves are never
changed by the colour scale.  <b>Mapping</b>: with the ends <i>z</i><sub>lo</sub>, <i>z</i><sub>hi</sub> of the colour range,</p>
<formula>t = min( max( (z − z<sub>lo</sub>) / (z<sub>hi</sub> − z<sub>lo</sub>), 0 ), 1 ), &nbsp;&nbsp; colour = palette(t)</formula>
<p>— values below the low end take the first colour, above the high end the last one; between, the palette's 256 entries
are spread linearly over the range (the palette itself interpolates linearly between its control points:
[[display.palette]]).  <b>Default range</b>: images — <i>z</i><sub>lo</sub> = min <i>z</i>, <i>z</i><sub>hi</sub> = max <i>z</i>;
grid and line maps — the 0.5th and 99.5th percentiles.  <b>User Z Scale / Offset</b>: <i>z</i><sub>lo</sub> = min <i>z</i> +
offset, <i>z</i><sub>hi</sub> = <i>z</i><sub>lo</sub> + scale.  <b>Saturate each end</b> <i>p</i> %: <i>z</i><sub>lo</sub>,
<i>z</i><sub>hi</sub> = the <i>p</i>-th and (100 − <i>p</i>)-th percentiles of the values.  <b>Symmetric About 0</b>: ±<i>m</i>,
<i>m</i> = max(|<i>z</i><sub>lo</sub>|, |<i>z</i><sub>hi</sub>|).  With relative Z ([[start.concepts]]) the values shown are
<i>z</i> − <i>z</i><sub>ref</sub>, <i>z</i><sub>ref</sub> the lowest value (or the centre or highest, as chosen).</p>
</how>
<example title="A spike hides the contrast">
<p>A lock-in map of −10 … 380 fA with one 38 pA spike looks uniform: the colours spread up to 38 pA.  Double-click the
colour bar, <i>Saturate each end</i> 0.5 %, <i>Apply</i>: the colours now spread over the real signal, the spike simply
saturated.  (Or repair the spike first: [[process.nonlinear]], [[process.remove-lines]].)</p>
</example>
""",
             where=("Process ▸ Colour Scale Bar",),
             code=("yispm/gui/colour_bar.py", "yispm/gui/image_tools.py (Z scale control)")),
        page("display.image-style", "Image drawn settings (axes, titles, image size)",
             "The four axes of a map, their numbers, ticks, titles and fonts, log scales, the exact size of the "
             "image, and saved looks.",
             """
<p><m>Process ▸ Image drawn settings</m> (the pencil over an image; also a <b>double-click on an axis</b> of the map)
sets the look of the axes of images and of grid and line maps.</p>
<h3>Axes tab</h3>
<ul>
<li>For <b>each of the four axes</b> (bottom, top, left, right): whether it is shown, its <b>numbers</b>, the numbered
ticks (Auto: round values and the two ends; 2 … 21 evenly spaced) or a <b>tick spacing</b> ("2", "500 pm"), whether the
two ends are numbered, the decimals, the numbers turned (0°, 90°, 180°, 270°), the small ticks between numbered ones
(0 … 9), the ticks Outside / Inside / Both / None.</li>
<li>A <b>log10 scale</b> of X or Y (only for axes whose values are all above 0, e.g. frequency × bias images).</li>
<li><b>Image size</b>: the image alone — without axes, numbers, titles or colour bar — exactly <i>width × height</i>,
in px or <b>cm as copied and saved</b> (96 pixels per inch); the window is resized to it.  An image keeping its true
proportions links height and width.</li>
</ul>
<p>At first the bottom and left axes carry numbers and titles; the top and right are plain lines framing the image.</p>
<h3>Titles, lines, colours and font tab</h3>
<ul>
<li>The <b>titles</b> of the four axes (empty: the window's own), always centred on their side; buttons <b>B</b>,
<b>I</b>, <b>U</b>, <b>X₂</b>, <b>X²</b> make the letters chosen bold, italic, underlined, subscript or superscript
(e.g. <i>V</i><sub>g</sub>), <b>Ω</b> inserts Greek letters and symbols (Δ, µ, °, ±, Å, ħ…); HTML tags work too.</li>
<li>The <b>font</b> (titles, numbers, texts and colour bar), the size of the numbers and of the titles, bold or italic
titles, the <b>unit in titles</b> — X (nm), X [nm] or X / nm.</li>
<li>Axis line width, tick width and length; the colours of lines, numbers and titles, and of the <b>background</b>
around and behind the map (its margins, axes and colour bar; e.g. dark for slides or screens).  On <i>Auto</i> they are the
program's — light or dark with the theme, light in copies (<m>View ▸ Theme ▸ Graph Colours</m>); on a background chosen, the
lines, numbers and titles left on <i>Auto</i> contrast with it (light on a dark one), so they stay readable.  A background
chosen is in copies as pictures; vector copies stay transparent around the map, as for graphs.</li>
</ul>
<h3>Saved settings tab</h3>
<p><b>Journal style</b> (black on white, Arial 9 pt numbers and 10 pt titles, round numbers, ticks outside on the bottom and left
axes); <b>Save… / Load…</b> the look in a file; <b>Set as default for new maps</b> / <b>Program's look for new maps</b>.
<b>OK to all</b> gives the look to every map of the workspace.  Each map keeps its own titles, log scales, texts and
image size.</p>
<p>The map follows each change; <i>Cancel</i> puts it back; <i>Default</i> gives the look at first.</p>
<note>The mouse tools that draw on the image (Zoom, Profile, Local plane, Find Maximum and Minimum, Select points /
areas, Localize acquisition) refuse an image with a log10 axis: switch it off to use them.</note>
""",
             where=("Process ▸ Image drawn settings",),
             code=("yispm/gui/image_style.py", "yispm/gui/text_format.py"),
             see=("display.latex",)),
        page("display.copy-design", "Copy and paste a design",
             "Give one map's or one graph's whole look to another.",
             """
<h3>Maps: Copy / Paste Image Design</h3>
<p><m>Process ▸ Copy Image Design</m> (in the list of the Image drawn settings button) copies the whole design of the
selected map — its Image drawn settings with titles, texts written on it and image size, the look of its colour bar and
whether it is shown, its scale bar (place, length, colour) and its palette, reversed or not.  Select another map and
<m>Process ▸ Paste Image Design</m>: it takes that design; its data, Z scale and zoom stay its own.</p>
<h3>Graphs: Copy / Paste Drawn Settings</h3>
<p><m>Process ▸ Curves ▸ Copy Drawn Settings</m> (in the list of the Curve drawn settings button) takes the whole look of
the graph clicked last — colours, curve by curve the lines, symbols, names and offsets, fonts and sizes, axis titles,
units and scales, grid, legend and its order, panel label, texts and arrows, graph size.  Click another graph and
<m>Process ▸ Curves ▸ Paste Drawn Settings</m>; its curves stay its own.</p>
<note>What is typed in the unit of an axis (its range and tick step, the unit of its numbers, offsets, constant error
bars) is pasted only on an axis of the same unit: dI/dV in S (0 … 6 nS) pasted on normalised curves (a.u.) leaves their
Y range as it was, while the X range (V on both) is pasted.</note>
<tip>The copy stays until the next one: paste it on as many maps or graphs as you like, e.g. every panel of a
figure.</tip>
""",
             where=("Process ▸ Copy Image Design", "Process ▸ Paste Image Design",
                    "Process ▸ Curves ▸ Copy Drawn Settings", "Process ▸ Curves ▸ Paste Drawn Settings"),
             code=("yispm/gui/image_style.py", "yispm/gui/curve_style.py")),
        page("display.texts", "Insert texts",
             "Write labels such as (a) or names on a map, and place them with the mouse.",
             """
<p><m>Process ▸ Insert Texts</m> (any map: image, grid or line map) lists the texts written on the map.</p>
<ul>
<li><i>Add</i> writes a new text (top left of the map: drag it to its place); <i>Remove</i> removes the one chosen.</li>
<li>For each text: the text itself (<b>X₂</b> / <b>X²</b>: the characters chosen as subscript / superscript, e.g.
E<sub>F</sub>), its size, colour, bold, italic, underline.</li>
<li>On the map: <b>drag</b> a text with the mouse, <b>double-click</b> it to change it, click it and press
<k>Delete</k> to remove it.</li>
</ul>
<p>The map follows each change; <i>Cancel</i> puts it back.  The texts are part of the map's design: drawn in copies and
saved pictures, kept in sessions, copied with Copy Image Design.</p>
""",
             where=("Process ▸ Insert Texts",),
             code=("yispm/gui/image_style.py (ImageTextsDialog)",),
             see=("display.latex",)),
        page("display.contours", "Contour lines",
             "Draw the lines of equal value of a map over it — levels evenly spaced, every step, or those typed.",
             """
<p><m>Process ▸ Contour Lines</m> (also the button just left of <i>2D FFT</i> in the Image tool bar; any map: image,
grid or line map) draws the <b>contour lines</b> of the map — where it
equals a level — over it: <i>Levels</i> evenly spaced between its lowest and highest values (their number), every step
from a level, or the levels typed (in the unit shown); their colour, width and style (solid, dashed, dotted); a
<i>Smoothing</i> of the map first (Gaussian, in pixels) for noisy maps.  The window lists each level with the total
length of its lines.  The map follows each change; <i>Cancel</i> puts it back.  The lines are part of the map's design:
drawn in copies and saved pictures, kept in sessions.</p>
<how>
<p><b>Marching squares</b>: in each cell of four neighbouring pixels the level crosses the edges between a pixel above it
and one below, at the place given by linear interpolation; a cell whose diagonal corners are on opposite sides (a
saddle) is decided by the mean of its four corners; cells with a missing value are left out.  A pixel exactly on the
level counts as just above it (the lines never branch).</p>
</how>
""",
             where=("Process ▸ Contour Lines",),
             code=("yispm/processing/contours.py", "yispm/gui/image_style.py (ContourLinesDialog)")),
        page("display.text-generator", "Text generator",
             "Write the metadata of a window — bias, current, size, date, any entry of its file — as a text on its map "
             "or graph, in your order, with your labels.",
             """
<p><m>Process ▸ Text Generator</m> (the button beside Insert texts in the Image tool bar, and in the Curve tool bar)
makes a text of the metadata of the active window — an image, a movie, curves, a grid or line spectroscopy, a gate or
QPI map — and writes it on the plot clicked last: its map or its graph of curves.  E.g.
<i>V<sub>s</sub> = 500 mV, I<sub>t</sub> = 100 pA, T = 4.3 K</i>.</p>
<h3>Making the text</h3>
<ol>
<li><b>Tick</b> the metadata on the left (<i>Search</i> finds a field by its name or its value).  Each field ticked
goes at the end of the text: the text follows the <b>order you tick them in</b>.  On the right, drag a field (or
<i>Up</i> / <i>Down</i>) to put it elsewhere; <i>Remove</i> / <i>Clear</i> leave fields out.</li>
<li><b>Label</b>: the name written before the value of the field chosen — your own if you wish.  <b>X₂</b> lowers the
letters chosen (a subscript, V<sub>s</sub> for the sample bias, I<sub>t</sub> for the tunnelling current), <b>X²</b>
raises them (a superscript); B, I, U: bold, italic, underlined; Ω: Greek letters and symbols.  An empty label writes
the value alone; <i>Default</i> brings back the first label.</li>
<li><b>Separator</b> between two fields (a comma at first; semicolon, space, vertical bar, slash, <i>New line</i> —
one field per line — or your own text), what stands <b>between a label and its value</b> (=, a colon, a space or
nothing), the significant <b>digits</b> of the numbers, the <b>size</b> of the text.  The preview shows the text as
it will be written.</li>
<li><i>Write on the map</i> / <i>Write on the graph</i>: the text at the top left — on a map a text of
[[display.texts]] (white), on a graph a text of its drawn settings (in the colour of the axis titles).  Drag it to its
place, double-click it to change it, click it and press <k>Delete</k> to remove it.  <i>Copy</i> puts the text on the
clipboard instead (with its subscripts and superscripts for the programs that keep them).</li>
</ol>
<p>The metadata, in three groups:</p>
<ul>
<li><b>Measurement</b>: what every window may have, worked out from its data whatever the file format — the setpoint
(bias, current, tunnelling resistance R = |V/I|, conductance, G/G₀), the lock-in (modulation, frequency), the current
amplifier's gain, temperature, magnetic field, gate voltage, date and time, window name, file, folder, format, content,
channel, scan size, pixels, scan angle, frame centre, the sweep (signal, range, points, step), the number of spectra or
curves, a line's length, the tip position, a movie's frames, the processing applied, the comment.</li>
<li><b>General</b>: every entry of the window's Metadata ▸ General.</li>
<li><b>File header</b>: every entry of its file's header — a number whose unit its name gives (<i>Bias (V)</i>) is
written with the prefix of its size (500 mV).</li>
</ul>
<p>A field the window does not have is greyed and left out of its text: one choice serves every kind of window.  The
choice — the fields, their order, your labels, separator, digits, size — is <b>kept</b> for the next start of the
program and saved with the sessions (loading a session brings its choice back).</p>
""",
             where=("Process ▸ Text Generator",),
             code=("yispm/gui/text_generator.py", "yispm/gui/main_window.py (text_generator_dialog)"),
             see=("display.latex",)),
        page("display.latex", "LaTeX math in texts",
             r"Type $V_\mathrm{bias}$, $\Delta E$ or $10^{12}$ in axis titles, legends, texts and labels: drawn as "
             "printed, with subscripts, superscripts, Greek letters and symbols.",
             r"""
<p>Every text drawn on a graph or a map — the axis titles ([[display.image-style]], [[display.curve-style]]), the colour
bar's title, legend names, the texts and the panel label of a graph, the texts on a map ([[display.texts]],
[[display.text-generator]]) — can hold <b>LaTeX math between dollar signs</b>.  It is drawn as printed: letters in
italics (numbers, function names and capital Greek letters upright), subscripts and superscripts, Greek letters and
symbols, spaces around relations and operators.  It stays text in the graph's own font: copies and saved pictures (PNG,
SVG, PDF, Enhanced Metafile) keep it as text.</p>
<p>The <b>$x$</b> button beside a text field (after B, I, U, X₂, X², Ω) puts the letters chosen between dollar signs;
nothing chosen: two dollar signs at the cursor, for what is typed next.  The field keeps what was typed; the graph draws
it as printed.</p>
<table cellpadding="4">
<tr><th>Typed</th><th>Drawn</th></tr>
<tr><td><code>$V_\mathrm{bias}$ (mV)</code></td><td><i>V</i><sub>bias</sub> (mV)</td></tr>
<tr><td><code>$dI/dV$ (a.u.)</code></td><td><i>dI</i>/<i>dV</i> (a.u.)</td></tr>
<tr><td><code>$2\Delta/k_\mathrm{B}T_c$</code></td><td>2Δ/<i>k</i><sub>B</sub><i>T</i><sub><i>c</i></sub></td></tr>
<tr><td><code>$n$ ($10^{12}$ cm$^{-2}$)</code></td><td><i>n</i> (10<sup>12</sup> cm<sup>−2</sup>)</td></tr>
<tr><td><code>$k_x$ ($\mathrm{\AA}^{-1}$)</code></td><td><i>k</i><sub><i>x</i></sub> (Å<sup>−1</sup>)</td></tr>
<tr><td><code>$E - E_\mathrm{F} \approx \pm 5$ meV</code></td><td><i>E</i> − <i>E</i><sub>F</sub> ≈ ±5 meV</td></tr>
<tr><td><code>$\sqrt{T/T_c}$</code></td><td>√(<i>T</i>/<i>T</i><sub><i>c</i></sub>)</td></tr>
</table>
<h3>What is understood</h3>
<ul>
<li><code>^</code>, <code>_</code>: the superscript, subscript of one character or of a <code>{group}</code>.</li>
<li>Greek letters <code>\alpha</code> … <code>\omega</code>, <code>\Gamma</code> … <code>\Omega</code>, <code>\varepsilon</code>,
<code>\varphi</code>.</li>
<li>Fonts: <code>\mathrm{}</code> (upright), <code>\text{}</code> (upright, spaces kept), <code>\mathit{}</code>,
<code>\mathbf{}</code>, <code>\boldsymbol{}</code>.</li>
<li><code>\frac{a}{b}</code>, written a/b (in brackets when a part holds an operator); <code>\sqrt{x}</code>,
<code>\sqrt[n]{x}</code>; accents <code>\hat</code>, <code>\bar</code>, <code>\tilde</code>, <code>\vec</code>, <code>\dot</code>,
<code>\ddot</code>, <code>\overline</code>.</li>
<li>Function names <code>\sin</code>, <code>\cos</code>, <code>\exp</code>, <code>\ln</code>, <code>\log</code>,
<code>\max</code>…; relations and operators <code>\pm</code>, <code>\times</code>, <code>\cdot</code>, <code>\approx</code>,
<code>\sim</code>, <code>\propto</code>, <code>\leq</code>, <code>\geq</code>, <code>\neq</code>, <code>\to</code> and other arrows;
symbols <code>\infty</code>, <code>\partial</code>, <code>\nabla</code>, <code>\hbar</code>, <code>\AA</code>, <code>\circ</code>,
<code>\langle</code>, <code>\rangle</code>, <code>\sum</code>, <code>\int</code>.</li>
<li>Spaces <code>\,</code>, <code>\;</code>, <code>\quad</code>; <code>\left</code> and <code>\right</code> are left out.</li>
</ul>
<note>A fraction is written on one line, and a subscript and a superscript of one letter side by side: the graphs draw
text, not typeset formulas.  A command that is not understood is written as typed, so that it shows.  <code>\$</code>
writes a dollar sign; a dollar sign without its pair stays as typed.</note>
""",
             code=("yispm/gui/math_text.py", "yispm/gui/text_format.py"),
             see=("display.image-style", "display.curve-style", "display.figures")),
        page("display.scale-bar", "Scale bar",
             "The bar with its length on images and maps: show, hide, place, length, colour and design.",
             """
<p>Every image and map shows a white <b>scale bar</b> at the bottom left — a line with its length written above it,
e.g. <i>2.8 nm</i> (20 % of the image width, rounded to two digits), in the unit of the X axis: a length, a reciprocal
length on a 2D FFT (<i>1.3 1/Å</i>), a voltage on an image made of curves, pixels on an image without a size.  It
measures the sample when the image is zoomed.</p>
<ul>
<li><m>Process ▸ Show Scale Bar</m> (blue "S") hides or shows it.</li>
<li><m>Process ▸ Edit Scale Bar</m> (yellow "S", in the same button's list): the outer arrows put the bar in a corner,
the circle in the centre, the inner arrows move it one step; <i>Use default color</i> (white) or <i>Change color</i>;
<i>Scale measures</i>: <i>Percent</i> of the X axis or a <i>Length</i> (e.g. in nm); its <b>design</b> (below).</li>
</ul>
<h3>Designs</h3>
<p>The <i>Design</i> gallery of Edit Scale Bar shows the ways scale bars are drawn in microscopy and SPM figures — click
one; the design chosen is framed in blue, with a ✓:</p>
<table cellspacing="0" cellpadding="3">
<tr><td><b>Line</b> (default)</td><td>a plain bar, its length above it: the most common in STM / AFM papers</td></tr>
<tr><td><b>Label below</b>, <b>Label right</b>, <b>Label left</b></td><td>the length under the bar, or beside it
(compact, for a corner)</td></tr>
<tr><td><b>Thin</b>, <b>Rounded</b></td><td>a thin line and a small label for small panels; a thick bar with round
ends</td></tr>
<tr><td><b>End caps</b>, <b>Arrows</b></td><td>a dimension line |—| or a double arrow ←→: the two ends of the length
marked</td></tr>
<tr><td><b>Ruler</b></td><td>ticks under the bar every quarter of it (YiSPM's former look)</td></tr>
<tr><td><b>Dashed</b>, <b>Dotted</b>, <b>Pieces</b></td><td>a dashed line, a dotted line, a thick bar in three pieces
— the gaps see-through; a dash, dot or piece on each end, so the length is still marked</td></tr>
<tr><td><b>Bold bar</b>, <b>Large label</b></td><td>a thick bar, its length in bold sans-serif — journals ask for
Arial / Helvetica in figures —, or 1.5 × larger for slides and posters</td></tr>
<tr><td><b>On a box</b>, <b>Solid box</b>, <b>Outlined</b></td><td>on a translucent or an opaque box, or edged in the
contrasting colour: readable on bright and dark parts of an image alike</td></tr>
<tr><td><b>Bar only</b></td><td>no label: give its length in the figure caption</td></tr>
</table>
<p>Below the gallery, each part can be changed on its own: <i>Bar</i> (line, round ends, end caps, arrows, ruler,
dashed, dotted, pieces), <i>Label</i> (above, below, right, left, none), <i>Thickness</i> and <i>Text size</i> (× the
program's), <i>Font</i> (any font of the computer, each shown in its own letters), <i>Bold</i>, <i>Italic</i>,
<i>Outline</i>, <i>Background box</i> and its <i>Box opacity</i>.  Every design spans exactly the length written —
round ends, arrow tips, the first and last dash or dot lie on its ends.  A bar in a corner stays in it when its design
changes, and the whole of it — label and box too — always stays inside the image.  <b>Set as default for new
images</b> keeps the design for the scale bar of the images opened from then on; <i>Program default</i> goes back to
the line.  The box and the outline take the colour that contrasts with the bar's (black for a light bar).</p>
<p>It is drawn in copies and saved pictures (as vector shapes and text in vector copies), kept in sessions and
duplicates, and drawn in the 3D view on the plane of the lowest point of the surface, in its design.  <i>Show scalebar
by default</i>: [[files.representation]].</p>
<tip>For a figure: one round length (1, 2, 5, 10 nm…: <i>Scale measures ▸ Length</i>), the same design on every
panel (<i>Set as default for new images</i>), and a colour that stands out on the palette — or a box or outline when
the image is both bright and dark.</tip>
""",
             where=("Process ▸ Show Scale Bar", "Process ▸ Edit Scale Bar"),
             code=("yispm/gui/scale_bar.py",)),
        page("display.3d", "3D view and 3D settings",
             "An image drawn as a lit surface on the graphics card — shadows, ambient occlusion, contour lines, axes, "
             "colour bar — and saved as a picture, a turntable animation or an STL file for 3D printing.",
             """
<p>Images open in the <b>top view</b> (2D).  <m>Process ▸ 3D view</m> (Image tool bar: the <i>2d / 3d</i> button; a click
switches to the other view) draws the image as a <b>lit solid surface</b>, with the window's palette and contrast as
texture.  <m>Process ▸ Top view</m> goes back.</p>
<ul>
<li>Mouse: drag with the left button to <b>rotate</b> (sideways) and <b>tilt</b> (up and down), the wheel
<b>zooms</b>, drag with the right button to <b>move</b> the picture.</li>
<li>It is drawn on the <b>graphics card</b> (OpenGL 3.3), at the screen's pace and with smooth edges; on a computer
without one (a remote desktop, a virtual machine) by the program's own renderer, with the same settings, more slowly.</li>
</ul>
<h3>3D settings</h3>
<p><m>Process ▸ 3D settings</m> shows a <b>live preview</b> — turned, zoomed and moved with the mouse as the view — beside
the settings in five tabs; <i>Look</i> above them gives a ready-made light and background in one click (Default, Soft
studio, Grazing light for fine details, Glossy, Publication on white, Classic without shadows).</p>
<ul>
<li><i>Camera</i>: the projection (orthogonal, or perspective with its <i>field of view</i>), rotation and tilt, the
<i>Top</i>, <i>Front</i>, <i>Side</i> and <i>Isometric</i> views, the Z and X-Y scales (Z scale 1: the height range is
30 % of the width), <i>Centre and fit</i>.  Under the preview, the <b>vertical exaggeration</b>: how many times higher
the relief is drawn than it is (heights and sizes both lengths) — for a figure's caption.</li>
<li><i>Surface</i>: colours and lighting, lighting only (grey) or colours only; the texture — the image's own colours,
<b>another open image</b> (e.g. a current or dI/dV map on the topography) or a picture file; the heights drawn — their
<b>full range</b> or <b>without outliers</b> (0.5 … 99.5 %: a spike or a tip change no longer flattens the rest),
smoothed, or on a finer <b>cubic</b> mesh for small images (the data are not changed); <b>contour lines</b> and a square
<b>grid</b> on the surface, their colours and width.</li>
<li><i>Lighting</i>: where the light comes from (or drag on the sphere) and its colour; ambient, diffuse and <b>fill
light</b> (a weaker light from the other side: the slopes turned away are not black); <b>highlights</b> and their
shininess; <b>cast shadows</b> and their softness (the light's size); <b>ambient occlusion</b> (hollows, the foot of step
edges and the places between atoms get less light), its strength and radius.</li>
<li><i>Scene</i>: a plain or <b>gradient</b> background; the base (walls down to a base), its colour and thickness, the
surface lifted above it; the <b>axes</b> — with ticks and round values, or three lines with the sizes —, the amplitude
information, the <b>colour bar</b> (the palette and its range), the size of the texts.</li>
<li><i>Output</i>: <b>anti-aliasing</b> (smooth edges and lines); <b>Save picture…</b> at any size, on a transparent
background for PNG and TIFF; <b>Save animation…</b>: a <b>turntable</b> — the surface turning once about the vertical
axis — as an animated GIF, MP4 or AVI, for talks; <b>3D printing</b>: <i>Preview</i> shows the solid as printed,
<i>Save STL…</i> writes it (surface, walls and bottom; largest side 100 mm).</li>
<li><i>OK</i> shows the image in 3D; <i>Apply</i> shows the settings in its window and keeps the settings open; <i>Set
as default</i> keeps them for every image opened from now on; <i>Restore</i> goes back to the program's.</li>
</ul>
<p>Edit ▸ Copy and Save As ▸ PNG / TIFF / JPEG take the 3D picture (Save As: on a transparent background if chosen);
vector formats and data matrices stay those of the image.</p>
<how>
<p>The surface is a mesh of triangles through the heights (graphics card) or the heights sampled at least as finely as
the screen's pixels with a <b>depth buffer</b> (the program's renderer); either way every pixel is lit from the slopes
of the heights at the image's full resolution.  With the normal <b>n̂</b> ∝ (−∂<i>z</i>/∂<i>x</i>, −∂<i>z</i>/∂<i>y</i>, 1)
(central differences of the heights as drawn), <b>l̂</b> towards the light, <b>f̂</b> towards the fill light (from the
other side, at most 60° from the vertical) and <b>ĥ</b> halfway between <b>l̂</b> and the eye, each colour is lit in
linear light (<i>c</i><sup>2.2</sup>):</p>
<formula>colour′ = colour · (k<sub>a</sub> V + k<sub>d</sub> S max(0, n̂·l̂) + k<sub>f</sub> V max(0, n̂·f̂)) /
(k<sub>a</sub> + k<sub>d</sub> + k<sub>f</sub>) + k<sub>s</sub> S max(0, n̂·ĥ)<sup>s</sup></formula>
<p>(<i>k</i><sub>a</sub>, <i>k</i><sub>d</sub>, <i>k</i><sub>f</sub>, <i>k</i><sub>s</sub>: Ambient, Diffuse, Fill light,
Highlights; <i>s</i>: Shininess; all times the light's colour).  <b>Ambient occlusion</b>: in 8 directions, the steepest
rise <i>t</i> to a point within the radius hides sin(atan <i>t</i>) of the sky; <i>V</i> = 1 − strength × their mean.
<b>Shadows</b>: along each ray towards the light, a point is shaded when a point nearer the light rises above the ray,
<i>h</i>(<i>u</i>′) + <i>u</i>′ cot θ &gt; <i>h</i>(<i>u</i>) + <i>u</i> cot θ (θ: the light's tilt) — a running maximum;
for a light of some size <i>S</i> goes from 1 to 0 as the horizon's elevation crosses the light's disc, so half-shadows
widen with the distance to what casts them.  Occlusion and shadows are worked out once per image, scale and light.  The
data are not changed.</p>
</how>
""",
             where=("Process ▸ Top view", "Process ▸ 3D view", "Process ▸ 3D settings"),
             code=("yispm/gui/surface3d.py", "yispm/gui/gl_surface.py", "yispm/processing/relief.py")),
        page("display.curve-style", "Curve drawn settings (the look of graphs)",
             "Colours, lines, symbols, error bars, axes, ticks, legend, texts and arrows, fonts and the graph's size "
             "in cm.",
             """
<p><m>Process ▸ Curves ▸ Curve drawn settings</m> (pencil; also a <b>double-click on an axis or the legend</b> — at that
axis, at the legend — or <b>on a curve</b>: on the <i>Curves</i> tab, that curve chosen) sets the look of the graph
clicked last, in six tabs.  The graph shows every change at once; <i>OK</i> keeps it, <i>Cancel</i>
puts the look back, <i>OK to all</i> gives it to every graph, <i>Default</i> shows the program's look.</p>
<h3>Colour &amp; general settings</h3>
<p>Colours of background, frame, titles, grid and numbers — each on <i>Auto</i> at first: the program's, light or dark with
the theme (<i>Default colours</i>: all on Auto again; <i>Print colours</i>: black on white); lines / circles /
lines and circles / bars (their <b>width</b>, in % of the spacing of the points: 100 % for touching bars); the <b>waterfall</b>: each curve moved from the one before by a step along X and / or Y
(typed with its unit, e.g. <i>0.5 nA</i>) — stacked spectra.  <b>Curves coloured by a palette</b> — any palette of the
palette folder (as in <i>Palette setting</i>), reversed or not: <i>one colour per curve</i>, from the palette's low end
to its high end in the curves' order (e.g. spectra along a line, from blue to red), or <i>each point coloured by its
value</i> (Y) between the lowest and the highest value of all the curves together, or of each curve (the legend shows
the palette's middle colour).  <b>Colours used</b>: only a part of the palette, <i>from</i> … <i>to</i> … % of it as its
list shows it — e.g. 20 % to 80 %: a fifth of its colours cut off at each end (too dark or too pale ones left out) —, the
strip beside showing the colours the curves take (reversed after, if chosen).  The legend, the list of channels of the
window and the list of names of
<i>Grid, legend &amp; label</i> show the palette's colours too; the colour of the <i>Curves</i> tab is greyed meanwhile
and comes back with <i>Off</i>.</p>
<h3>Curves</h3>
<p>For each curve (<i>Same for all curves</i> copies the settings but the colour and name): shown, colour, line style,
width, opacity; <i>Straight</i>, <b>Spline</b> or <b>Steps</b>; its <b>Y axis</b> — <i>Left</i> or <i>Right</i> (a second
Y axis with its own scale, e.g. dI/dV next to the current); <b>symbols</b> (circle, square, triangles, diamond…; size;
hollow) on every n-th point; <b>error bars</b> — ± a value, ± a percentage, ± another curve of the graph (e.g. a
standard deviation) or ± its own errors (a data book's Y error column: [[windows.data-book]]) with caps; the <b>area under the curve filled</b>; X and Y offsets; its own <b>plot type</b> (<i>Drawn as</i>: as the graph,
line, symbols, line + symbols, bars, horizontal bars, or a rug — a tick up from each point —, as a data book's
histograms use them: [[windows.data-book]]) and its values written at its points (<i>Write its values</i>).</p>
<h3>Scale &amp; axis settings</h3>
<p>For each axis: shown, numbers, ticks, zero marker; its <b>title</b> (renamed, HTML and the B, I, U, X₂, X², Ω
buttons; <i>Restore original</i>); its <b>unit</b> — the prefix of its numbers, at first the one the axis shows (another
can be chosen: nS instead of pS) and kept whatever range is chosen: a range of 0.8 mV stays in mV, not 800 µV — or,
for arbitrary units — written <i>a. u.</i> —, none or your own text); line and tick widths, tick length, minor ticks, ticks in / out; notation and precision (numbers <i>without their sign</i>, e.g. on both sides of a population
pyramid); the range —
<i>Max-Min</i>, <i>Auto</i> (round values, ending on ticks) or <i>User</i> — linear or <b>Log10</b>, <b>reversed</b>; the
numbered ticks — <i>Automatic</i>, <b>First tick + step</b> (e.g. 50 mV then every 100 mV) or <b>Custom positions</b>
(e.g. <i>-300, -150, 0, 150, 300</i>).  Values are typed in the units the graph shows (e.g. nS, mV), or with a unit
(<i>500 pS</i>).</p>
<p>A graph chooses the prefix of each axis's numbers as it opens (and with the <i>Auto</i> range); zooming in or a
range typed here keeps it — to show the values in another unit, choose it in <i>Unit</i> (or recalibrate the
curves).</p>
<h3>Grid, legend &amp; label</h3>
<p>Grid lines (vertical / horizontal, at minor ticks too, style, width, opacity); the <b>legend</b> — shown, corner,
text size, frame, background, columns — and its <b>names and order</b>: double-click a name (or <k>F2</k>) to edit it
in place (B, I, U, X₂, X², Ω), drag a curve to its place or <i>Up</i>, <i>Down</i>, <i>Reverse</i>, <i>Sort A→Z</i>;
a <b>panel label</b> such as <i>(a)</i>.  The legend can be dragged on the graph, or clicked and moved with the arrow
keys (<k>Shift</k>: ten pixels at a time); it stays there until another corner is chosen here.</p>
<h3>Texts &amp; arrows</h3>
<p>Free <b>texts</b> and <b>arrows</b> placed in the units of the axes (<i>Add text</i>, <i>Add arrow</i>, <i>Remove</i>);
on the graph, drag a text, or an arrow by its head, tail or line; double-click a text to edit it.</p>
<h3>Fonts, size &amp; saved settings</h3>
<p>The <b>font</b> of every text, the sizes of numbers and titles, bold titles, the margin; the <b>size of the graph in
cm</b> — of the whole graph or of the plot box only — so that Copy and Save As give exactly that size with the fonts
at their true point size (e.g. 8.5 cm for one journal column); <b>Journal style</b>; <b>Save… / Load…</b> as a
<code>.yistyle</code> file; <b>Set as default for new graphs</b> / <i>Program's look for new graphs</i>.</p>
""",
             where=("Process ▸ Curves ▸ Curve drawn settings",),
             code=("yispm/gui/curve_style.py", "yispm/gui/text_format.py"),
             see=("display.latex",)),
        page("display.figures", "Making figures for publications",
             "A recipe for consistent, sharp figures: sizes in cm, journal style, vector copies, resolution.",
             """
<p>The tools above are enough to make figures that go straight into a paper.  A recipe:</p>
<example title="A two-panel figure: a topography and its spectra">
<ol>
<li><b>Graph</b>: Curve drawn settings ▸ <i>Fonts, size &amp; saved settings</i> ▸ <i>Journal style</i>, size 8.5 cm ×
6 cm (one column), <i>Size of</i>: whole graph.  Rename the axes (e.g. d<i>I</i>/d<i>V</i> (nS)), the legend names, add
the panel label <i>(b)</i>.  <i>Save…</i> the look as a <code>.yistyle</code> file to reuse it.</li>
<li><b>Map</b>: Image drawn settings ▸ <i>Journal style</i>; <i>Image size</i> 6 cm × 6 cm; Insert Texts ▸ <i>(a)</i>;
Edit Scale Bar to a round length; the colour range set in the Z scale control.</li>
<li><b>Copy</b>: <m>Edit ▸ Copy Enhanced Metafile With Scale</m> for each (vector: the text stays editable and sharp),
and <m>Edit ▸ Copy Scale Bar</m> for the colour bar of the map (as tall as the map's copy: align their tops).  Or
<m>File ▸ Save As</m> ▸ PDF / SVG, or PNG / TIFF at 300–600 dpi.</li>
<li><b>Same look everywhere</b>: Copy Drawn Settings / Copy Image Design, then paste on the other panels; or OK to all.</li>
</ol>
</example>
<tip>Set the size <i>before</i> copying: the copies have exactly the size and the font sizes you chose, so nothing has
to be scaled afterwards (scaling a figure changes its font sizes).</tip>
<note>In a presentation program, an Enhanced Metafile pasted as a picture is ungrouped (once or twice) to edit its
shapes and text.</note>
""",
             see=("files.clipboard", "files.save-as", "display.curve-style", "display.image-style")),
    ])
