# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Data windows — what every window has, the tool bars, image, curve, grid and line spectroscopy
windows, and arranging them."""

from .markup import page

CHAPTER = page(
    "windows", "Data windows",
    "The kinds of windows data open in, their controls, the tool bars that follow them, and arranging them.",
    """
<p>Every dataset opens in a window of its kind: an <b>image window</b> (a map), a <b>window of curves</b> (spectra,
profiles), a <b>grid spectroscopy window</b> (a map at each sweep value and the spectrum of each point), a <b>line
spectroscopy window</b> (a map of spectra along a line, with cuts) — and, made by the program, gate windows
([[advanced.gate]]), QPI windows ([[advanced.qpi]]) and movie windows ([[movies.window]]).</p>
""",
    children=[
        page("windows.common", "What every data window has",
             "The processing bar, the Info tab, closing and duplicating windows.",
             """
<h3>The processing bar</h3>
<p>A line on top of every data window lists the <b>processing applied</b> to the data shown, in order and with
repeats — e.g. <i>global plane subtracted → global plane subtracted → lines flattened · Display: reversed
colours</i> — or says that the data are shown as read from the file.  Windows made from another one say what was done
before: <i>Processed before: global plane subtracted → zoom 133×126 px at column 119, row 124</i>.  When the list
takes more lines (many steps), the <b>window grows</b> by as much — and shrinks again on Undo — so that its graphs and
maps keep their size and proportions instead of being squeezed (not while the window is maximized; a window reaching
the bottom of the workspace moves up).</p>
<h3>The Data and Info tabs</h3>
<p>The <b>Info</b> tab shows the main parameters of the measurement (size, bias, setpoint, date, lock-in settings…),
the list of channels with their units, and the <b>complete header of the file</b>, every entry as written there.
Windows made by a tool add what was done (e.g. the settings of a fit, the number of spectra averaged).</p>
<h3>Title and size</h3>
<p>The title bar of image and grid windows gives the file name and the scan size (e.g. <i>scan.dat — 9.87 nm × 9.87
nm</i>); the windows of the workspace have no icon in it, nor have the dialogs in theirs (the program's logo is on the main window only).  An image window opens at 605 × 632 pixels, a window of curves at 850 × 540, grid and line windows large
enough to show all their controls (all smaller if the workspace is).</p>
<h3>Data Table</h3>
<p><m>Edit ▸ Data Table</m> shows the <b>numbers</b> of the active window in a table, in a readable unit (nm, pA… —
written above), to read, copy (<i>Copy</i>: the cells selected, or all, as tab-separated text for a spreadsheet) or
change by hand:</p>
<ul>
<li>an <b>image</b> (the channel shown, its processing applied): one cell per pixel, row 0 at the top, the X and Y of
each column and row in the headers.  Type new values (an empty cell: no data), then <i>Apply to the window</i>: they
become a <b>processing step</b> — <i>values edited by hand (3 points)</i> in the processing bar — undone with
<k>Ctrl+Z</k>, kept in sessions;</li>
<li>a <b>graph of curves</b>: X and every curve drawn, a column each; <i>Create window</i> opens the curves with the
values typed in a new window "… (edited)" (the measured ones stay);</li>
<li>the map of a <b>grid, line or movie</b>: to read and copy only (a typed value would not mean one thing for every map
or frame).</li>
</ul>
<h3>Closing</h3>
<p>Closing a window brings back the window used before it (closing a zoom or a fit window shows the window it came
from again).  With <i>Ask before discarding modified files</i> ([[files.representation]]), closing a window whose
data were processed asks first.</p>
<h3>Duplicate</h3>
<p><m>Process ▸ Duplicate</m> (<k>Ctrl+D</k>, in both tool bars) opens the active window again, <b>as it is now</b> —
processing, colours, zoom, channel — in a new window "… (duplicate)", a little lower and to the right.  The two
windows are independent: changing or closing one does not touch the other.  Useful to try a processing while
keeping the original in view.</p>
""",
             where=("Process ▸ Duplicate", "Edit ▸ Data Table"),
             code=("yispm/gui/data_windows.py", "yispm/gui/metadata_view.py", "yispm/gui/data_table.py")),
        page("windows.toolbars", "The tool bars",
             "The Image and Curve tool bars follow the active window; their buttons are grouped by purpose.",
             """
<p>Two tool bars appear and disappear with the active window: <b>Image:</b> when the plot clicked last is an image or
a map, <b>Curve:</b> when it is a graph of curves (in a grid or line window, the one of the part you clicked).  They
hold the tools of the Process menu as icon buttons; point at a button for its name and description.</p>
<ul>
<li>Buttons are <b>grouped by purpose</b>, separated by lines.  Image tool bar: display (palette, colour bar, drawn
settings, texts | scale bar | 2D / 3D) · levelling (plane, flatten, equalize) · filters (smooth, Gaussian, derivative,
convolution, nonlinear) · geometry (zoom, profile, redimension, mirror, rotate, reverse, recalibrate, bias offset,
lock-in) · measurements and analysis (data readout, measure data, lattice, extremes, roughness, flooding, grains,
terraces, correlation, mask, remove
lines, 2D FFT) · new windows (merge, image to curve, average spectrum, duplicate) · grid spectroscopy (select points,
select areas, expanded mode, localize) · movies.  Curve tool bar, in the same order: display ·
processing · axes · measurements · new windows.</li>
<li>A button with a small arrow has a <b>drop-down list</b> of related tools (e.g. Plane: Global plane, Local plane,
Fit 2nd (global), Fit 2nd (local), Polynomial fit (global), Polynomial fit (local)).  The button always shows the first tool of its list — the order never
changes.</li>
<li>Tools that do for curves what an image tool does for images have the same icon in both tool bars (Smooth,
Derivative, Zoom, Redimension, Recalibrate).</li>
<li>The tools that do not fit in the window's width go to the <b>rows below</b> — each row filled to its end (a group
that reaches the end of a row goes on at the start of the next one; the separators still mark the groups), as many
rows as needed, and back to fewer rows when the window is widened: a tool added in a later version pushes the others
down instead of hiding them.  The Curve tool bar always
does so; the Image tool bar with <m>View ▸ Full image toolbar</m> (ticked at first, kept for the next start) — without
it, the image tools that do not fit hide behind a <b>»</b> button at the end of the one row.</li>
<li><m>View ▸ Icon Size</m> (Extra small to Extra large; Medium at first) sets the size of the icons of both tool bars;
the rows are laid out again at once — fewer rows with small icons, more with large ones.</li>
<li><m>View ▸ Tool Bar Position</m> places <b>every tool bar</b> (the main one, Image and Curve): <i>Top</i> (at first)
or <i>Bottom</i> of the workspace, lying horizontally, or <i>Left</i> or <i>Right</i> of it, standing vertically.  On
the left or the right the tools go on <b>columns</b> instead of rows — as many as the workspace's height needs — and
the titles "Image:" and "Curve:" are left out, so that the columns stay as narrow as the buttons.  The rows (or
columns) after the first grow towards the workspace.  Kept for the next start.</li>
<li><m>View ▸ Customize Tool Bars</m>: arrange the main tool bar (Open, Save As, sessions, Data Browser, preview
sizes…) and the Image and Curve tool bars <b>as you like</b> (a tab each).  The tools
are listed in their groups — a separator stands between two groups on the tool bar.  Choose a tool and <i>Move Up</i> /
<i>Move Down</i> (past the end of its group it goes into the next one), or choose a group to move it whole; <i>New
Group</i> starts a group at the tool chosen; untick a tool to <b>hide</b> it from the tool bar (it stays in the menus);
<i>Default</i> gives the program's order back.  Kept for the next start.</li>
</ul>
<p>The complete list of the buttons, with their icons as in your program, is in [[reference.toolbars]].</p>
""",
             where=("View ▸ Full image toolbar", "View ▸ Customize Tool Bars"),
             code=("yispm/gui/main_window.py (_build_tool_context_bars)", "yispm/gui/icons.py",
                   "yispm/gui/toolbar_editor.py")),
        page("windows.image", "Image windows",
             "A map with its channel, colour bar and scale bar; zoom, read-out, top and 3D views.",
             """
<ul>
<li><b>Channel and direction</b>: the boxes on top choose the channel (Z, current, dI/dV…) and the scan direction
(forward / backward) shown.</li>
<li><b>The map</b> keeps the image's true proportions (non-square pixels are drawn as such).  The <b>mouse wheel</b>
zooms, a drag moves the view, the <b>"A" button</b> (bottom left, while the mouse is over the map) shows the whole
image again.  The axes frame the image exactly and number their two ends.</li>
<li><b>Read-out</b>: the bottom line gives the position and value under the mouse.</li>
<li><b>The colour bar</b> goes from the lowest to the highest value of the image as shown (after any processing).
Drag one of its two handles inwards to spread the colours over part of the range; <b>double-click</b> it for the
Z scale control ([[display.zscale]]).</li>
<li><b>The scale bar</b> (bottom left; [[display.scale-bar]]) and the <b>2D / 3D</b> view ([[display.3d]]).</li>
<li>Masks are drawn in red over the map ([[process.mask]]); profiles, localization marks and texts drawn on it stay
editable.</li>
</ul>
<p>The tools of images are in the Image tool bar and the Process menu: [[process]], [[analysis]], [[display]].</p>
<note>Interpolation (smooth or sharp pixels on screen) is set in [[files.representation]].  A map shown smaller than
its data is averaged down to the screen's pixels, so that a fine lattice shows no false stripes.</note>
""",
             code=("yispm/gui/data_windows.py (ImageWindow, ImagePlot)", "yispm/gui/colour_bar.py")),
        page("windows.curves", "Windows of curves (spectra)",
             "Channels to plot, normalisation, bias offset, lock-in calibration, tunnelling resistance and the "
             "graph.",
             """
<p>Spectra, profiles and every curve made by a tool open in a window of curves: a panel on the left and the graph.</p>
<h3>The panel</h3>
<ul>
<li><b>Channels</b>: tick the channels to plot (backward sweeps dashed).  The window opens on the <b>dI/dV</b>
signal when the file has one with data (a lock-in output, or a channel called dI/dV), forward and backward; else
on its first channel.  Each ticked channel is marked in its curve's colour.</li>
<li><b>Normalise</b>: each spectrum divided by its mean, maximum, end values, a chosen point, I/V… —
[[curves.normalise]].</li>
<li><b>Bias auto offset</b>: the bias axis shifted so that the current crosses zero at 0 V —
[[curves.offset]].</li>
<li><b>Lock-in calibration (S)</b>: dI/dV re-gauged as a conductance in siemens — [[curves.lockin]].</li>
<li><b>Tunnelling resistance</b>: the junction's resistance and conductance at the setpoint — [[curves.resistance]].
</li>
</ul>
<p>The options are shown only when they apply (e.g. Bias auto offset needs curves against a voltage with their
current).  A profile's window opens with the panel folded away at its left edge: drag it out.</p>
<h3>The graph</h3>
<ul>
<li>The wheel zooms, "A" shows all the curves again, the grid button turns grid lines on and off.  Graphs open
without grid and with a dashed line at x = 0 (not on profiles, whose x is a distance).</li>
<li>The axes always end on numbered ticks, their end numbers drawn whole with or without grid lines.
<b>Double-click an axis</b> or the legend to change the look
([[display.curve-style]]); <b>click a legend entry</b> to hide or show its curve.</li>
<li><b>Click the legend</b> (a dashed frame shows it is chosen) and press <k>Delete</k> to take it off the graph — e.g. for
a copy without it.  It is only hidden: <b>Show legend</b>, beside the grid button while the mouse is over the graph,
brings it back with the curves plotted by then.</li>
<li><b>Drag the legend</b> to move it, or click it and move it with the <b>arrow keys</b> — a pixel at a time,
ten with <k>Shift</k>.  It stays where it was put (in sessions and copies of the window too) until another
<i>Place</i> is chosen in the Curve drawn settings.</li>
<li>The bottom line gives the position under the mouse (and the values measured by Measure).</li>
</ul>
<p>The curve tools are in the Curve tool bar and <m>Process ▸ Curves</m>: [[curves]]; fits and peaks in
[[advanced]].</p>
""",
             code=("yispm/gui/data_windows.py (SpectrumWindow)", "yispm/processing/spectra.py")),
        page("windows.grid", "Grid spectroscopy windows",
             "The map at each sweep value, the spectrum of each point, selected points and areas, expanded mode, "
             "and the image tools on grids.",
             """
<p>A grid spectroscopy (CITS: a spectrum measured at every point of a grid; also force maps) opens with the
<b>map</b> of the signal at one sweep value and the <b>spectrum</b> of the point clicked.</p>
<h3>Controls</h3>
<ul>
<li><b>Channel</b>, <b>Sweep</b> (forward, backward or their average) and <b>Normalise</b>; <b>Bias auto offset</b> and
<b>Lock-in calibration (S)</b> as in windows of curves.</li>
<li><b>The sweep value</b>: the slider (lowest value on the left), or drag the red line on the spectrum.</li>
<li><b>Click the map</b>: the spectrum of that point (a cyan + marks it).  <i>Create window</i> (bottom left of the
graph, while the mouse is over it) opens the spectrum as plotted in a window of curves; the map's own (bottom left of
the map) opens the map shown as an image window, with the processing of the maps (undoable there), the colours,
contrast and zoom.</li>
<li><b>Topography</b>: the image recorded with the grid, the point of the spectrum marked on it.  Its window has
<i>Replace image…</i>: another image of the workspace becomes the grid's topography there (placed by the frames on the
sample when both have one).</li>
</ul>
<p>The colour scale of grid maps leaves out the 0.5 % most extreme values (one spike does not turn the map into one
colour); <i>Palette range</i> in [[files.representation]] chooses one range per bias or for the whole grid.</p>
<h3>Grid spectroscopy tools</h3>
<ul>
<li><b>Select Points</b>: click points of the map (green crosses; a click on a chosen one takes it out,
<k>Backspace</k> the last, <k>Esc</k> cancels), then right-click: their spectra together in a new window "Curve
from …", one curve per point named [row, column], as displayed (channel, sweep, processing, normalisation).</li>
<li><b>Select Areas</b>: drag rectangles on the map, then right-click: every spectrum inside them in a new window "All
curves from …".  Each selection stays drawn while its window of curves is open — the one used last in green, the
others in blue — on the map, the expanded maps and the topography.</li>
<li><b>Expanded Mode</b>: the window grows and shows the maps at several sweep values side by side (<i>Maps</i>: 9 at
first, up to 64), each changed with the bar under it (drag it, ◀ ▶, or the wheel over the map); <i>Topography</i>: the
topography in the middle; <i>dI/dV curve</i> (unticked at first): the spectrum (e.g. dI/dV) of the point marked as the
last picture, with its tools (Create window, the curve tool bar); <i>Curve selector</i> (ticked at first): the cross of
that point on every map — click any map to move it there, then the arrow keys; unticked, no cross and a click chooses
nothing.  The topography and the curve count among the <i>Maps</i> pictures.  With the mouse over a map, <i>Create
window</i> under it opens that map as an image window, as drawn there (its bias, processing, colours and colour range).
Again: back to the map and its spectrum.  QPI and gate imaging windows have the expanded mode too, their maps alone
([[advanced.qpi]]).</li>
</ul>
<h3>Image tools on grid maps</h3>
<ul>
<li><b>Global plane, Smooth, Gaussian smooth, Matrix convolution, Flatten, Equalize, Derivative, Derivative advanced,
Nonlinear filters</b> process <b>every map</b> (the spectra are not changed); Global plane and Smooth open a new grid
window.  A derivative is a change per pixel, as on an image ("dLI Demod 1 X/dx (per pixel)").</li>
<li><b>Rotate</b> (+90°, −90°, 180°, by an angle — with the empty corners filled or not): a new grid of every map turned,
each new point's spectrum interpolated between the measured ones; the tip positions and the topography turn with them,
the frame the other way, so that every spectrum stays where it was measured.  (Not for a QPI stack.)</li>
<li><b>Zoom</b>: drag an area — its spectra open as a new grid window (with its topography when it covers the
area).</li>
<li><b>Redimension</b> and <b>Recalibrate</b>: a new grid window of the signal as displayed, on other numbers of points
or with new frame sizes and values (e.g. from pS to nS).</li>
<li><b>Mirror</b> (horizontal, vertical): a new grid window mirrored — its spectra, tip positions and topography in the
mirrored places (each spectrum keeps where it was measured), the maps processed as before.</li>
<li><b>Profile</b>: lines on the map; each profile follows the sweep value and the processing.  <b>Find Maximum and
Minimum</b>: drag an area over the map shown.</li>
<li><b>2D FFT</b>: the Fourier transform of the map shown, opened beside the grid window; move the slider and it
follows — the transform of the map at each bias, with its filters applied to each ([[process.fft]]).</li>
<li><b>Average spectrum</b> (<m>Process ▸ Curves ▸ Average spectrum</m>): the mean of every spectrum
([[curves.combine]]).  Undo (<k>Ctrl+Z</k>) takes back the last step, of the maps or of the spectra.</li>
</ul>
<how>
<p><b>Data</b>: a grid is a cube <i>g</i>(<i>i</i>, <i>j</i>, <i>V</i><sub>k</sub>) — the spectrum measured at each map point
(<i>i</i>, <i>j</i>), in the channel and sweep direction chosen (average: ½[<i>g</i><sub>fwd</sub> + <i>g</i><sub>bwd</sub>], the one
with data where the other has none), with the curve processing, normalisation, offset and lock-in calibration of
[[curves]] applied to each spectrum alike.  <b>The map</b> at the sweep value <i>V</i><sub>k</sub> is the slice
<i>z</i><sub>i,j</sub> = <i>g</i>(<i>i</i>, <i>j</i>, <i>V</i><sub>k</sub>) — no interpolation between sweep values; <b>the
spectrum</b> of a point is <i>g</i>(<i>i</i>, <i>j</i>, ·).  The map tools apply their formulas to each slice on its own (the
spectra themselves are not changed).  <b>Colour scale</b>: from the 0.5th to the 99.5th percentile of the values of the map
(or of the whole grid with <i>Palette range</i>).  <b>Select Points / Areas</b> copy the spectra of the pixels chosen, as
displayed; <b>Average spectrum</b>: ḡ(<i>V</i><sub>k</sub>) = mean over the points with data.</p>
</how>
<example title="Where does the zero-bias peak live?">
<p>Move the slider to 0 mV; Equalize if a few points dominate the contrast; Select Areas around the bright regions
and around the dark ones; compare their averages (Show average in each window, or Merge curves).</p>
</example>
""",
             where=("Process ▸ Grid Spectroscopy ▸ Select Points", "Process ▸ Grid Spectroscopy ▸ Select Areas",
                    "Process ▸ Grid Spectroscopy ▸ Expanded Mode"),
             code=("yispm/gui/data_windows.py (GridWindow)", "yispm/gui/grid_tools.py", "yispm/processing/grid.py"),
             see=("advanced.maps", "advanced.qpi", "curves.localize")),
        page("windows.line", "Line spectroscopy windows",
             "The map of the spectra along a line, its spectrum and profile cuts, multiple cuts, the waterfall and "
             "the image tools on the map.",
             """
<p>A line spectroscopy (spectra measured along a line) opens as a <b>map</b> of the signal against the distance along
the line and the bias — e.g. dI/dV(r, V), the lock-in channel first (or a numerical dI/dV from the current) — with two
<b>cuts</b>: the <b>spectrum</b> at a position and the <b>profile</b> along the line at a bias.</p>
<h3>Controls</h3>
<ul>
<li><b>Channel</b>, <b>Sweep</b> (forward / backward / average), <b>Normalise</b>, <b>Bias auto offset</b>, <b>Lock-in
calibration (S)</b>, <b>Topography</b> (the image the line was measured on, when known).</li>
<li><b>Every data point is a square</b> on screen: the map's proportions are its numbers of points (80 spectra of
400 points: 1 wide, 5 high).  Redimension gives other proportions.</li>
<li><b>Cursors</b>: drag the blue / red lines, click the map, or use the arrow keys.  <i>Spectrum cut: average ±</i>
neighbouring spectra, <i>Profile cut: average ±</i> neighbouring bias points.  <i>Show cursors</i> hides the lines
(they still work).</li>
<li><b>Line cuts</b>: <i>Off</i>, <i>Spectrum cut</i>, <i>Profile cut</i>, <i>Both</i>, or <b>multiple cuts</b>
(<i>Multiple spectrum cuts</i>, <i>Multiple profile cuts</i>, <i>Multiple (both)</i>): several cuts in one graph, each
in its own colour, named in the legend (e.g. "Distance = 2 nm").  <b>Right-click the map</b> to add one, <b>right-click
a cut</b> to remove it; a cut moves only once chosen (click its line: it becomes thicker), then drag it or use the
arrow keys.  Both graphs stay in every mode.  <i>Off</i>: the map alone, the cuts' own controls (averaging, Show
cursors) hidden.</li>
<li><b>Create window</b> (bottom left of each plot, shown with the mouse over it): a cut's curve(s) as plotted in a
window of curves; the map (beside its "A" button) as an image window, as shown (processing, colours, contrast, zoom);
the waterfall's spectra, unshifted, in a window of curves that draws them as the same waterfall.</li>
<li>The <b>Waterfall</b> tab: every spectrum shifted vertically (<i>Offset</i> in % of the signal range, <i>Plot every</i>
n spectra; the selected one in black).</li>
<li>The window can be made as narrow as wanted: its rows of controls wrap onto more lines when it is narrower than
them.</li>
<li>Right-click a plot ▸ <i>Export</i> saves a cut as CSV.</li>
</ul>
<h3>Image tools on the map</h3>
<ul>
<li><b>Global plane, Smooth, Flatten, Equalize, Derivative, Derivative advanced, Nonlinear filters</b> process the map
as shown; the cuts and the waterfall follow (they are its rows and columns).  A derivative is in the units of the axis
it is taken along: d(dI/dV)/d(Bias) in S/V, d(dI/dV)/d(Distance) in S/m — not per pixel.</li>
<li><b>Zoom</b>: an area of the map as a new line window (distances and biases keep their values).</li>
<li><b>Rotate +90° / −90°</b>: a new window with the <b>axes swapped</b> (bias along X); the cuts swap places.</li>
<li><b>Mirror</b> (horizontal, vertical): a new line window of the map as displayed, mirrored — along the line, the
spectra in the other order (each keeps where it was measured); along the bias, each spectrum's points in the other
order — the axes keeping their values.</li>
<li><b>Find Maximum and Minimum</b>: drag an area over the map; its highest and lowest values are marked, with their
distance and bias.</li>
<li><b>Redimension</b> (other numbers of spectra and bias points), <b>Recalibrate</b> (new axis and signal values),
<b>2D FFT</b> (k along the line, 1/V along the bias), <b>Profile</b> (horizontal: the signal along the line at a bias;
vertical: a spectrum; oblique: against the distance in pixels), palette, colour bar, reverse, scale bar.</li>
</ul>
<how>
<p><b>Data</b>: the map <i>M</i>(<i>s</i><sub>p</sub>, <i>V</i><sub>k</sub>) — spectrum <i>p</i> = 0 … <i>P</i> − 1 at the distance
<i>s</i><sub>p</sub> along the line, bias <i>V</i><sub>k</sub> — in the channel, sweep direction and with the curve processing and
normalisation chosen ([[curves]]); <i>numerical dI/dV</i> is d<i>I</i>/d<i>V</i> of each current spectrum by central
differences ([[curves.processing]]).  <b>Cuts</b>, with the averaging ±<i>m</i>:</p>
<formula>spectrum cut at p: (1/(2m + 1)) Σ<sub>p′ = p−m … p+m</sub> M(s<sub>p′</sub>, V) &nbsp;&nbsp;&nbsp; profile cut at k: (1/(2m +
1)) Σ<sub>k′ = k−m … k+m</sub> M(s, V<sub>k′</sub>)</formula>
<p>(the indices cut at the ends of the map; values without data left out of the mean).  <b>Waterfall</b>: spectrum
<i>p</i> drawn as <i>M</i>(<i>s</i><sub>p</sub>, <i>V</i>) + <i>p</i> · δ, δ = <i>Offset</i> % × (<i>P</i><sub>99</sub> −
<i>P</i><sub>1</sub>), <i>P</i><sub>1</sub> and <i>P</i><sub>99</sub> the 1st and 99th percentiles of the map's values (the data are not
changed: Create window gives them unshifted).
The map tools apply their formulas to <i>M</i> as an image whose X and Y are the bias and the distance (derivatives in the
units of those axes).</p>
</how>
""",
             code=("yispm/gui/line_window.py",),
             see=("advanced.gate", "curves.normalise")),
        page("windows.data-book", "Data books",
             "Numbers in columns on sheets — typed, pasted, imported, computed by formulas — plotted with error bars, "
             "with their statistics.",
             """
<p><m>Window ▸ Open Data Book</m> opens a new <b>data book</b>, "Data book 1", "Data book 2"…: a table of columns on
one or more <b>sheets</b>, for numbers typed by hand, pasted from a spreadsheet, imported from text files or computed
from other columns — and plotted as windows of curves, where every curve tool works.  While a data book is the active
window, the <b>Data book tool bar</b> shows its tools: Undo and Redo, the text files, sorting, the statistics, the look
of the cells, then the plots.</p>
<h3>Columns</h3>
<ul>
<li>Each column has a <b>short name</b> — A, B, … Z, AA… — and a <b>role in plots</b>, written in its header: A(X),
B(Y).  A new book has an X and a Y column.  Right-click ▸ <i>Set As</i>: X, Y, Z, X error, Y error, Label or
Disregard.</li>
<li>Above the values, the rows <b>Long Name</b>, <b>Units</b>, <b>Comments</b> and <b>F(x)=</b> (the column's
formula).  The long name names the curve and its axis; the units are those of the values (V, mV, nm, pA…).</li>
<li>Double-click a column's header for its properties; right-click a cell or a header for the menu: <i>Plot</i>,
<i>Statistics on Columns</i> / <i>Rows</i>, <i>Set Column Values</i>, <i>Fill Column With</i> (row numbers, random
numbers), <i>Add</i> / <i>Insert</i> / <i>Delete Column</i>, <i>Insert</i> / <i>Delete Rows</i>, <i>Add 10 Rows</i>,
<i>Undo</i>, <i>Redo</i>, <i>Copy</i>, <i>Paste</i>, <i>Clear</i>, <i>Import Text Files</i>, <i>Export Sheet as
Text</i>.</li>
</ul>
<h3>Typing, pasting, undoing</h3>
<ul>
<li>Type in a cell (a number, or a text); <k>Enter</k> goes to the cell below, <k>Tab</k> to the right; <k>F2</k>
edits the cell.  A row more is added below the last as you type there.</li>
<li><k>Ctrl+V</k> pastes cells copied from a spreadsheet or a text (columns separated by tabs) from the current cell on,
with more rows and columns as needed.  Pasted at the first row, a first line of names above the numbers fills
<i>Long Name</i> and <i>Units</i>: "Bias (mV)" gives the long name Bias and the units mV.  Numbers with a decimal comma
(1,5) are read too.</li>
<li><k>Ctrl+C</k> copies the cells selected (whole columns: with a first line of their names), <k>Ctrl+X</k> cuts,
<k>Delete</k> clears.</li>
<li><b>Undo</b> (<k>Ctrl+Z</k>, also <m>Process ▸ Undo Last Process</m> while the book is the active window) takes back
the last change to the book — a value typed, a paste, a formula, a column, a row, a sheet, an import —; <b>Redo</b>
(<k>Ctrl+Y</k>) makes it again.  The last 50 changes are kept.</li>
</ul>
<h3>Formulas</h3>
<p>Type a formula in the <b>F(x)=</b> row of a column, or use <i>Set Column Values</i> (a double click puts a column or a
function in the formula): an expression of the other columns by their short names, worked out row by row —
<code>A*2 + 1</code>, <code>sqrt(B^2 + C^2)</code>, <code>where(A &gt; 0, B, 0)</code>.  It can use the row number
<code>i</code>, the functions and constants of the fits (<code>exp</code>, <code>ln</code>, <code>sin</code>,
<code>erf</code>, <code>fermi</code>, <code>pi</code>, <code>kB</code>…) and functions of whole columns, which also work
between rows:</p>
<ul>
<li><code>diff(A)</code> each row less the row above; <code>shift(A, 1)</code> the row above (−1: the row below);
<code>cumsum(A)</code> the running sum;</li>
<li><code>deriv(B, A)</code> the derivative dB/dA (e.g. dI/dV from I and V); <code>integ(B, A)</code> the running
integral;</li>
<li><code>mean(A)</code>, <code>sum(A)</code>, <code>std(A)</code> (of a sample: n − 1), <code>median(A)</code>,
<code>colmin(A)</code>, <code>colmax(A)</code>, <code>count(A)</code> on every row; <code>rand()</code>,
<code>randn()</code> random numbers;</li>
<li><code>rowmean(B, C)</code>, <code>rowsum</code>, <code>rowstd</code>, <code>rowmin</code>, <code>rowmax</code>,
<code>rowcount</code>: across the columns given, on each row (empty cells left out).</li>
</ul>
<p>A formula of other columns stays with the column (its values in blue): the column is computed again whenever they
change.  A formula of the column itself (<code>B*2</code> in B) or with random numbers is applied once.  Formulas that
use each other in a circle are refused; a value typed in a computed column takes its formula away.</p>
<h3>Statistics</h3>
<ul>
<li><b>Statistics on Columns</b>: a new sheet "Statistics of Sheet1", a row for each column selected — its name, long
name and units, then N (its numbers), the missing values, mean, SD, SE of the mean (SD/√N), minimum, median, maximum,
range and sum.  A table of values: computed again by doing it again.</li>
<li><b>Statistics on Rows</b> (two columns selected or more): columns added at the end — Mean, SD, SE of mean, Minimum,
Maximum and N of each row of the columns selected — as formulas (<code>rowmean(B, C)</code>…), which follow the values.
SD is a Y error column right after Mean: plot Mean and its error bars come with it.</li>
</ul>
<h3>Sheets and text files</h3>
<p>The sheets are the tabs below the table: <b>+</b> adds one; right-click a tab to add, duplicate, rename (also a
double click) or delete it; drag a tab to move it.  <b>Import Text Files</b> reads files of numbers in columns — CSV,
separated by tabs, semicolons or spaces, with a decimal point or comma, a header of comments, a line of names and one
of units — a sheet each, named after the file (the empty sheet of a new book is replaced).  <b>Export Sheet as
Text</b> writes the sheet shown: a CSV file (commas), or a .txt / .dat file (tabs); a first line of the columns' names
and units, then every value with all its digits.</p>
<h3>Merging, borders, colours, sorting</h3>
<ul>
<li><b>Merge Cells</b> (<k>Ctrl+R</k>, also right-click): the cells selected shown as one — e.g. a long name over two
columns; the value of the first cell is kept, the others are emptied (asked first).  On merged cells, it splits them
again.</li>
<li><b>Borders</b> (a button with a list, <i>All Borders</i> on it): every line between the cells is drawn at first;
<i>Clear Borders</i> leaves out the lines of the cells selected, and <i>Left</i>, <i>Top</i>, <i>Right</i>, <i>Bottom
Border</i>, <i>Frame Borders</i>, the inside ones and the horizontal or vertical ones draw those lines again — e.g. Clear
Borders then Frame Borders: one box around a block of cells.</li>
<li><b>Fill Colour</b>: the cells selected filled with the colour on the button (the one chosen last), a pale colour of
its list, or one chosen (<i>Choose Fill Colour</i>); <i>No Fill</i> takes it away.</li>
<li><b>Sort</b> (a list): <i>Sort Worksheet Ascending</i> / <i>Descending</i> puts the rows in the order of the column
selected, every column moved with them; <i>Sort Columns</i> sorts each column selected alone; <i>Sort Selected Rows</i>
sorts the rows of the cells selected by their first column (the current cell's), the other columns left as they are;
<i>Custom Sort</i> orders the rows by up to three columns, each ascending or descending.  Numbers come before texts going
up, texts before numbers going down, empty cells last; equal values keep their order.  The formula columns are computed
again after a sort (sorted alone, they stay as they are).</li>
</ul>
<p>The merged cells, lines and colours belong to the places of the table: sorting moves the values, not their look;
rows and columns put in or taken out move it.  They are kept with the book (sessions), and Undo takes them back.</p>
<h3>Plotting</h3>
<ul>
<li>Select the Y columns (click their headers; <k>Ctrl</k> or <k>Shift</k> for more), then a plot of the <b>Data book
tool bar</b>: <b>XY plot</b> (lines), <b>Scatter plot</b> (symbols), <b>Line + Symbol plot</b> or <b>Column plot</b>
(also right-click ▸ <i>Plot</i>).  A window of curves opens, each Y column against its X column, every curve shown.
Cells of some rows selected: those rows only.</li>
<li>A <b>Y error column</b> right after a Y column (Set As ▸ Y error) gives its <b>error bars</b> (± its values, in the
units of the Y column unless it has its own).  They are drawn while the curve is shown as it was measured (no curve
processing nor normalisation), and set like every look of the graph in Curve drawn settings ("± its own errors").</li>
<li>With no Y column selected, or with <i>Choose Columns to Plot</i>, a window asks for the kind of plot, the X column
(or the row numbers), the Y columns and the rows.</li>
<li>The other way round: <b>Send to Data Book</b> (Curve tool bar) puts the curves of the graph clicked last, as
plotted, into a data book — a new sheet of the book used last, or a new book: an X column and a Y column for each
curve, with their names and units.</li>
</ul>
<h3>Several curves, panels, histograms</h3>
<p>The other plots of the tool bar take the columns selected in the same way.  Each opens a window of curves (or of
panels) with the look of its kind in its Curve drawn settings, to change as in any graph.</p>
<ul>
<li><b>Double-Y</b>: the first Y column against the left axis, the others against a second axis on the right, with its
own scale (two Y columns or more).</li>
<li><b>Waterfall</b> (and its list): each curve moved to the right and up from the one before.  <b>Waterfall Y: Colour
Mapping</b> colours each curve along its values by a palette; <b>Waterfall Z: Colour Mapping</b> gives each curve its own
colour of the palette, from the first curve to the last.  <b>Stacked Lines by Y Offsets</b>: each curve moved up by the
height of the tallest one, so that they never overlap.  (Curve drawn settings ▸ Colour &amp; general settings:
<i>Waterfall</i> and <i>Curves coloured by a palette</i>.)</li>
<li><b>Vertical 2 Panel</b>, <b>Horizontal 2 Panel</b>, <b>4 Panel</b>, <b>9 Panel</b>: a window of panels, a curve in
each, in order (more curves than panels: shared out in order).  <b>Stack</b> asks for the rows and columns of panels;
one column of panels can share its X axis — no gaps between them, the X numbers and title on the lowest one, the
panels moving together.  A click chooses a panel: Curve drawn settings, Measure… act on it.  <m>Edit ▸ Copy</m> and
<m>File ▸ Save As</m> take the panels together, as pictures or vector graphics.</li>
<li><b>Histogram</b> (and its list) counts the values of each column selected, in bins shared by the columns:
<b>Histogram + Rug</b> adds a tick under the bars at each value; <b>Histogram + Probabilities</b> the cumulative
percentage against a second axis; <b>Multi-Panel Histogram</b> gives each column its panel; <b>Distribution</b> draws the
normal curve of the column's mean and standard deviation over its bars; <b>Distribution + Rug</b> the curves and the
rugs without bars; <b>Histogram with Labels</b> writes each count above its bar; <b>Stacked Histograms</b> puts each
column's bars on top of those of the columns before it; <b>Population Pyramid</b> draws two columns' histograms to the
left and to the right of a vertical axis of their values.  The bars of several columns are drawn over one another, half
transparent.</li>
</ul>
<how>
<p><b>Histograms</b>: the width of the bins is a round number (1, 2, 2.5 or 5 times a power of ten) near
2 × IQR / N<sup>1/3</sup> — the interquartile range of all the values; when the quartiles meet, their range /
(log<sub>2</sub> N + 1) —, the edges on its multiples (200 bins at most); a value on an edge counts in the bin above
it.  The normal curve is N × bin width × the density of their mean and standard deviation (of a sample).  The bars,
rugs and labels are curves of the window drawn so: Curve drawn settings ▸ Curves ▸ <i>Drawn as</i> and <i>Write its
values</i>, the width of the bars in General settings; the counts' axis of a pyramid is numbered without sign
(Scale &amp; axis settings ▸ Notation ▸ <i>Without their sign</i>).</p>
<p><b>Waterfalls</b>: the curves are moved in all by about 30 % of their width to the right and twice the tallest one's
height up; stacked lines by 1.1 times that height each.</p>
<p><b>The X of a curve</b>: the X column selected with the Y columns, else the nearest X column on the Y's left, else
the first X column of the sheet, else the row numbers.  Rows without an X value are left out, and the empty cells before
the first value of a curve and after its last; an empty cell between them is a gap in the curve.</p>
<p><b>Units</b>: the curves take the values in SI units, as every window of the program — a column in mV is plotted
in volts, nm in metres, pA in amperes, the axes then numbered in the unit that suits them.  Units the program does not
know are kept as they are.  Curves against X columns in different units open in separate windows.</p>
</how>
<example title="dI/dV from a sweep typed in">
<p>Paste the bias (mV) and the current (pA) into A and B, with their names above; add a column and type
<code>deriv(B, A)</code> in its F(x)= row: C is dI/dV in pA/mV (nS: type it in its Units).  Select B and C, then XY plot:
both curves against the bias, in one window.</p>
</example>
<note>The data books are kept with the sessions (<m>File ▸ Session ▸ Save</m>), each in a file of its own in the
session's folder.  With <i>Ask before discarding</i> (Settings), closing a book that holds values asks first.</note>
""",
             where=("Window ▸ Open Data Book",),
             code=("yispm/gui/data_book.py", "yispm/core/databook.py", "yispm/processing/book_formulas.py",
                   "yispm/processing/book_statistics.py", "yispm/processing/book_histograms.py",
                   "yispm/gui/panels_window.py"),
             see=("windows.curves", "curves", "display.curve-style")),
        page("windows.arrange", "Arranging windows",
             "Cascade, tile, close, and switch between the windows of the workspace.",
             """
<ul>
<li><m>Window ▸ Cascade</m>: the windows overlapping, every title bar visible.</li>
<li><m>Window ▸ Tile Horizontally</m>: one above the other, each the full width; <m>Window ▸ Tile Vertically</m>: side
by side, each the full height.  With many windows the tiles make a grid: 4 windows 2 × 2, 6 in 3 strips of 2, an
uneven number with one window more in the last strips (5 → 1, 2, 2).  Minimised windows stay minimised.</li>
<li><m>Window ▸ Close active window</m>; <m>Window ▸ Close all data windows</m> (the data browsers stay).</li>
<li><m>Window ▸ Rename Window</m> (<k>F2</k>): another name for the active window and its data — its title bar, the
windows made from it ("new name (zoom)"…), sessions and saved files take it; the file it was read from is not
touched.</li>
<li>Below them, the list of the open windows: choose one to bring it to the front.</li>
</ul>
<tip>Windows of curves always open at the same size (850 × 540), so that graphs copied one after the other match in
a presentation.</tip>
""",
             where=("Window ▸ Cascade", "Window ▸ Tile Horizontally", "Window ▸ Tile Vertically",
                    "Window ▸ Close active window", "Window ▸ Close all data windows", "Window ▸ Rename Window"),
             code=("yispm/gui/main_window.py (tile_windows)",),
             see=("windows.grid_workspace",)),
        page("windows.grid_workspace", "Grid workspace",
             "The windows fixed side by side in a grid of panels: on, off, and the grid edited on the workspace.",
             """
<p><m>View ▸ Grid Workspace</m> divides the workspace into a <b>grid of panels</b> and puts each window — data
windows and data browsers — in one of them, so that several windows are seen and compared side by side, without
moving them about or bringing them to the front one after the other.</p>
<ul>
<li><m>View ▸ Grid Workspace ▸ On</m>: the windows open are arranged in the panels, one per panel while there are
panels left — in the grid of the last time; the first time, in a grid made for them (2 side by side, 4 in 2 × 2, 5 in
columns of 1, 2 and 2…).  From then on they stay <b>fixed</b> in their panels: their edges no longer resize them, and
the panels follow the size of the workspace.  Kept for the next start.</li>
<li>Drag a window by its <b>title bar</b> onto another panel to put it there (the panel lights up while the mouse is
over it): the window that panel showed takes its place.  Dropped anywhere else, the window goes back.</li>
<li>A window opened later goes to the first empty panel — when none is left, <b>beside</b> the window used last, not
over it: into the panel of the window used before it, so that the window it was made from (a profile's image, a
zoom's…) or the file looked at last stays in view.  <b>Several windows in one panel</b> are stacked, with a <b>tab</b> for
each above them: click a tab to bring its window to the front, its × to close it.</li>
<li>A window maximized fills the workspace until it is restored; a window minimized leaves its panel to the other
windows of it.</li>
<li><m>View ▸ Grid Workspace ▸ Off</m>: the windows are free again, each back where it was before On (a window opened
since stays where it is).  <m>Window ▸ Cascade</m>, <m>Window ▸ Tile Horizontally</m> and
<m>Window ▸ Tile Vertically</m> turn the grid off too.</li>
<li><m>View ▸ Grid Workspace ▸ Show only the data plots</m> (a tick, also in the window of Edit): each window shows its
data alone, filling its panel — an image window its image (or its 3D view), a window of curves its graph, a grid, line,
QPI or gate window its map (not its spectrum, its cuts or its 3D view) —, its controls, side panels, processing bar and
tabs out of sight, so that the panels hold only what is compared.  The windows' settings are not changed: untick it (or
turn the grid off) to see them whole again.  Ticked while the grid is off, it turns the grid on.  Kept for the next
start.</li>
</ul>
<h3>Editing the grid</h3>
<p><m>View ▸ Grid Workspace ▸ Edit</m> (which turns the grid on if it was off) draws the panels over the workspace,
with their numbers and the names of their windows, and opens a small window of tools:</p>
<ul>
<li><b>Sizes</b>: drag a line between two panels — the windows follow at once.  <i>Even Sizes</i> makes every column
the same width and every row the same height again.</li>
<li><b>Windows</b>: drag a window's name onto another panel to move it there (the window shown there takes its place
when its own panel would be left empty).</li>
<li><b>Panels</b>: click a panel to choose it (<k>Ctrl</k>+click: several; a right click: the tools' menu), then
<i>Split Side by Side</i> or <i>Split Top and Bottom</i> — a new panel beside it, which takes one of its windows when
it holds several —, <i>Merge Panels</i> — the panels chosen become one, with all their windows — or <i>Remove
Panel</i> (or press <k>Delete</k>; on a Mac keyboard, the delete key) — the panel beside it along a whole side takes its
place and its windows.</li>
<li><b>Layouts</b>: a ready-made layout (two side by side, 2 × 2, 3 × 3, one large panel with two or three small
ones…), or the number of <i>Rows</i> and <i>Columns</i> — a row or a column added at the end, or the last one removed,
the other panels kept.</li>
<li><b>Show only the data plots</b>: the same tick as in the menu (above).</li>
<li><i>OK</i> keeps the grid (for the next start too); <i>Cancel</i> puts back the grid and the windows as they were
before Edit.</li>
</ul>
<tip>A session saved while the grid is on (<m>File ▸ Session ▸ Save</m>) keeps the grid and the panel of each window:
loading it brings the workspace back as it was.</tip>
<how>
<p>The grid is made of columns and rows, each a fraction of the workspace's width or height.  A panel covers a
rectangle of whole cells — it may span several rows and columns — and together the panels cover every cell once.
Dragging a line moves the line of the grid between two columns (or rows): the two beside it change size, the others
keep theirs.  Splitting a panel one cell wide adds a column (or row) through its middle, which the other panels it
crosses then span; a line that no longer separates two panels is removed.</p>
</how>
""",
             where=("View ▸ Grid Workspace ▸ On", "View ▸ Grid Workspace ▸ Off",
                    "View ▸ Grid Workspace ▸ Show only the data plots", "View ▸ Grid Workspace ▸ Edit"),
             code=("yispm/gui/grid_workspace.py",),
             see=("windows.arrange",)),
    ])
