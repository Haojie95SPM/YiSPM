# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Getting started — the main window, three worked examples, the key ideas, mouse and keyboard."""

from .markup import page

CHAPTER = page(
    "start", "Getting started",
    "The main window, three worked examples from file to result, and the ideas behind every tool.",
    """
<p>This chapter is the quickest way into the program.  [[start.window]] names the parts of the screen; the three
examples show a complete piece of work each — they use the tools you will need most, and link to their pages for the
details.  [[start.concepts]] explains the few ideas that every tool follows (the processing history, "as displayed",
new windows, units): read it once, and the rest of the program behaves as you expect.</p>
""",
    children=[
        page("start.window", "The main window",
             "Menus, tool bars, the workspace with its windows, and the status bar.",
             """
<p>The main window holds everything; the windows of data live inside it, in the grey <b>workspace</b>.</p>
<h3>From top to bottom</h3>
<ol>
<li><b>The menu bar</b>:
<ul>
<li><m>File</m> — open files ([[files.open]], [[files.heuristic]]), the [[files.browser]], [[files.save-as]],
[[files.batch]], [[files.sessions]], [[files.representation]];</li>
<li><m>Edit</m> — copy the plot clicked last as a picture, vector graphics or numbers, and paste windows
([[files.clipboard]]);</li>
<li><m>View</m> — the size of the browser's previews, which tool bars and the status bar are shown;</li>
<li><m>Process</m> — every tool of images and curves ([[process]], [[analysis]], [[curves]], [[display]]);</li>
<li><m>Advanced process</m> — fitting, peaks, superconducting gaps, Kondo resonances, gate dependent STS and imaging,
QPI, geometric phase analysis, spectroscopic maps, ncAFM, palettes ([[advanced]]);</li>
<li><m>Window</m> — arrange the windows ([[windows.arrange]]);</li>
<li><m>Help</m> — this manual, the supported file formats, the licence, About (with how to cite the program).</li>
<li>Right after the <m>Help</m> menu, the <b>search box</b> (<k>Ctrl+F</k>): type a few letters of a tool's name, or of what it
does — "gauss", "drift", "step height" — and the matching menu items and pages of this manual drop down at once (the
names that start with what you typed first; a tool not available for the active window greyed).  <k>Enter</k> or a
click runs the tool, or opens the page; <k>Esc</k> clears the box.</li>
</ul></li>
<li><b>The main tool bar</b>: Open, Heuristic Open, Save As, Load session, Save session, Data Browser, and the four
preview sizes of the browser.</li>
<li><b>The context tool bars</b>: the <b>Image:</b> tool bar appears when the plot clicked last is an image or a map,
the <b>Curve:</b> tool bar when it is a graph of curves.  They hold the tools of the Process menu as icon buttons,
grouped by purpose ([[windows.toolbars]]).</li>
<li><b>The workspace</b>: the data browsers and one window per dataset.  Windows can be moved, resized, minimised,
maximised, tiled and cascaded.</li>
<li><b>The status bar</b> (bottom): messages — what a tool expects you to do next ("drag the area…"), what was
done, values measured, errors.</li>
</ol>
<tip>Point at any button or menu item: its tool tip, and the status bar, say what it does.  Greyed items do not
apply to the active window (e.g. a curve tool while an image is active).</tip>
<h3>The View menu</h3>
<ul>
<li><m>View ▸ Preview Size</m>: Small (64 px), Medium (128 px), Large (256 px, at start) or Extra large (512 px)
previews in every open data browser — also the four grid buttons of the main tool bar.</li>
<li><m>View ▸ Icon Size</m>: Extra small (16 px), Small (20 px), Medium (24 px, at first), Large (32 px) or Extra large
(40 px) icons in the Image and Curve tool bars (kept for the next start).  The tools are laid out again in the window's
width: smaller icons may put them all on one row, larger ones on more rows (the image tools with <m>View ▸ Full image
toolbar</m>; see [[windows.toolbars]]).</li>
<li><m>View ▸ Theme</m>: <b>Auto</b> (light or dark as the system is set, following it when it changes), <b>Light</b>
(at first), <b>Dark</b>, <b>Light / Dark Schedule</b> or <b>Custom design</b>: the colours of the windows, menus,
tool bars and dialogs (kept for the next start).  <b>Light / Dark Schedule</b> asks a schedule — the time the light
theme starts and the time the dark one starts (e.g. 07:00 and 19:00; each until the other starts, over midnight too) —
and follows it while the program runs; chosen again, it asks the schedule again.  The graphs and maps follow with colours
of their own — dark with the dark theme, light in their copies (<m>View ▸ Theme ▸ Graph Colours</m>) —, the manual keeps
its white page; the grey hints and coloured notes are lightened on a dark background.</li>
<li><m>View ▸ Theme ▸ Custom design</m>: the colour of every part of the program, chosen one by one — the program keeps
its look and layout (its style, spacing, sizes and fonts, as with Light and Dark): only its colours change.  Start from a
design — the classic ones (Light, Dark, Midnight, Graphite, Ocean, Forest, Sand, Rose, Lavender, High contrast), soft and
pastel ones (Blossom, Candy, Peach, Mint, Baby blue), bold and dark ones (Steel, Carbon, Navy, Olive, Leather) or one in
the colours of a country's flag (China, India, Spain, Japan, France, USA, United Kingdom, Germany, Italy, Finland,
Brazil, South Korea) — then click any colour to change it:
<ul>
<li><i>Windows and controls</i>: the windows' and dialogs' background and text, the fields, lists and tables (and their
text, their alternate rows, the hints of empty fields), the buttons and their text, the unavailable text; the selection
and the selected text, the accent (ticked boxes, sliders, progress bars), the links; the light and dark edges, frames
and shadows.</li>
<li><i>Menus and bars</i>: the menu bar (background, text), the menus (background, text, unavailable items), the tool
bars (background, text, the pointed and the chosen button), the status bar (background, text).</li>
<li><i>Headers and tips</i>: the table headers and the tooltips (background, text).</li>
<li><i>Workspace</i>: the workspace's colour behind the data windows, or a <b>picture</b> of your own (PNG, JPEG, BMP,
GIF, TIFF, WebP) — filling the workspace, fitting in it, stretched, centred or tiled, as faint as wished (its opacity
over the colour), with a small preview.  Ticked, <i>Keep this workspace background with the other themes too</i> keeps
the colour and picture with Auto, Light, Dark and the schedule.</li>
</ul>
<b>Apply</b> shows the design in the whole program at once; <b>OK</b> keeps it, <b>Cancel</b> goes back to the theme as
it was.  <b>Save design...</b> and <b>Load design...</b> take a design to another computer (a .json file).  The parts
the system draws in shades of its own — the tabs, the scroll bars, the item pointed in a menu, the title bars of the
windows — keep them, over the windows' colours.  Chosen again, it opens the design to change it.</li>
<li><m>View ▸ Theme ▸ Graph Colours</m>: the program's colours of graphs and maps — background, axis lines and ticks,
numbers, titles, grid lines — for the light theme and for the dark one, each chosen with a click (<i>Default colours</i>:
white and black, dark and light grey).  <i>Dark graphs and maps with the dark theme</i> (on at first; off: the light
colours with every theme); <i>Copies and saved pictures in the light colours</i> (on at first: Edit ▸ Copy, Save As and
Batch export give white figures for papers whatever the theme; off: as shown).  Only the colours nobody chose follow:
those set in Curve drawn settings or Image drawn settings stay as set.  The open graphs and maps follow each change.</li>
<li><m>View ▸ Main</m>: show or hide the main tool bar; <m>View ▸ Status bar</m>: show or hide the status bar.</li>
<li><m>View ▸ Tool Bar Position</m>: every tool bar at the <i>Top</i> (at first) or <i>Bottom</i> of the workspace,
horizontal, or on its <i>Left</i> or <i>Right</i>, vertical (see [[windows.toolbars]]).</li>
<li><m>View ▸ Full image toolbar</m>: when the Image tool bar is wider than the window, its last tools go to the rows
below — as many as needed — instead of hiding behind the » button (ticked at first; see [[windows.toolbars]]).</li>
</ul>
""",
             where=("View ▸ Preview Size ▸ Small previews", "View ▸ Preview Size ▸ Medium previews",
                    "View ▸ Preview Size ▸ Large previews", "View ▸ Preview Size ▸ Extra large previews",
                    "View ▸ Icon Size ▸ Extra small", "View ▸ Icon Size ▸ Small", "View ▸ Icon Size ▸ Medium",
                    "View ▸ Icon Size ▸ Large", "View ▸ Icon Size ▸ Extra large",
                    "View ▸ Tool Bar Position ▸ Top", "View ▸ Tool Bar Position ▸ Bottom",
                    "View ▸ Tool Bar Position ▸ Left", "View ▸ Tool Bar Position ▸ Right",
                    "View ▸ Theme ▸ Auto", "View ▸ Theme ▸ Light", "View ▸ Theme ▸ Dark",
                    "View ▸ Theme ▸ Light / Dark Schedule", "View ▸ Theme ▸ Custom design",
                    "View ▸ Theme ▸ Graph Colours",
                    "View ▸ Main", "View ▸ Status bar"),
             code=("yispm/gui/main_window.py", "yispm/gui/app.py", "yispm/gui/theme.py",
                   "yispm/gui/custom_design.py", "yispm/gui/graph_colours.py")),
        page("start.first-image", "Example 1: from a raw image to a figure",
             "Open a topography, level it, measure a step with a profile and copy it into a presentation.",
             """
<p>A typical first use: a topography image of a stepped surface, tilted as measured.</p>
<example title="A step height, step by step">
<ol>
<li><b>Find the file.</b>  The [[files.browser]] opens when the program starts (or <m>File ▸ Data Browser</m>,
<k>Ctrl+B</k>).  Choose the folder in the tree on its left: the files appear in the list and their previews on
the right.  Tick <i>Plane</i> under the previews to see them levelled.</li>
<li><b>Open it.</b>  Double-click the file (or select it and press <k>Enter</k> / <i>Load</i>).  An image window
opens, on the first channel (usually Z, the topography) — the channel box on top changes it.</li>
<li><b>Level it.</b>  <m>Process ▸ Plane ▸ Global plane</m> (Image tool bar: the first button): the best plane
through the image is subtracted and the result opens in a <b>new window</b> "… (global plane)".  The processing bar
on top of the window now says <i>global plane subtracted</i>.  If the terraces are still not flat because of the
steps, use <i>Local plane</i> on one terrace instead, see [[process.plane]].</li>
<li><b>Remove line jumps</b> (if the scan lines are offset from one another): <m>Process ▸ Flatten</m> — choose
<i>Median</i>, look at the preview, <i>OK</i> ([[process.flatten]]).</li>
<li><b>Draw a profile across the step.</b>  <m>Process ▸ Profile</m> (Image tool bar ▸ Profile), click the start of
a line on the image, then its end (hold <k>Shift</k> for a horizontal or vertical line).  The profile opens in a
window of curves beside the image ([[process.profile]]).</li>
<li><b>Measure the step.</b>  In the profile's window, Curve tool bar ▸ <i>Measure two points</i>: drag line 1 to
the lower terrace and line 2 to the upper one; the window's bottom line gives ΔY, the step height
([[curves.measure]]).</li>
<li><b>Make it look right.</b>  <m>Process ▸ Palette Settings</m> chooses the colours ([[display.palette]]);
double-click the colour bar for the colour range ([[display.zscale]]); the scale bar is already there
([[display.scale-bar]]).</li>
<li><b>Copy it.</b>  Click the image, then <m>Edit ▸ Copy Enhanced Metafile With Scale</m> and paste into a
presentation: axes, numbers and scale bar stay sharp vector graphics ([[files.clipboard]]).  Or <m>File ▸ Save
As</m> ▸ PNG at 300 dpi ([[files.save-as]]).</li>
<li><b>Keep the work.</b>  <m>File ▸ Session ▸ Save</m> saves every window with its processing; <i>Load</i> brings it
back exactly ([[files.sessions]]).</li>
</ol>
</example>
<tip>Nothing you do changes the file on the disk.  Every processing step can be undone (<k>Ctrl+Z</k>), and
<m>Process ▸ Restore Original Data</m> removes them all.</tip>
""", see=("process.plane", "process.profile", "files.clipboard")),
        page("start.first-spectrum", "Example 2: analysing a spectrum",
             "Open a dI/dV spectrum, correct the bias offset, calibrate it in siemens, normalise it and fit a "
             "superconducting gap.",
             """
<example title="A superconducting gap from a dI/dV spectrum">
<ol>
<li><b>Open the spectrum</b> from the browser (a double-click).  A <b>window of curves</b> opens on the dI/dV signal
when the file has one (a lock-in output such as "Lock-in X" or "LI Demod 1 X"), forward and backward sweeps (the
backward dashed); otherwise on its first channel.  Tick other channels on the left to add them
([[windows.curves]]).</li>
<li><b>Correct the bias offset</b>: tick <i>Bias auto offset</i>.  The bias where the recorded current crosses zero
is subtracted from the bias axis, so that the gap is centred on 0 V ([[curves.offset]]).</li>
<li><b>Calibrate dI/dV in siemens</b>: tick <i>Lock-in calibration (S)</i>; in the window that opens choose
<i>Integral fitted to the current</i> and <i>OK</i> ([[curves.lockin]]).</li>
<li><b>Normalise</b> (optional): in the <i>Normalise</i> box choose "÷ its value at the sweep ends" — the
conductance far from the gap becomes 1 ([[curves.normalise]]).</li>
<li><b>Fit the gap</b>: <m>Advanced process ▸ Superconducting gap ▸ SC gap fit</m>.  Choose the model (e.g.
<i>Dynes</i>), type the temperature of the measurement, then <i>Best fit</i>.  Read Δ, Γ and their errors in the
results; <i>Create window</i> opens the data with the fit ([[advanced.gap]]).</li>
<li><b>Share the numbers</b>: click the graph, <m>Edit ▸ Copy</m> and paste into a spreadsheet — the X-Y columns are
pasted; in a presentation, the picture ([[files.clipboard]]).</li>
</ol>
</example>
<note>The order in which you tick the options does not matter: they are applied every time the curve is drawn,
always in the same order — the bias offset (a shift of the bias axis) first, the lock-in calibration, then the curve
processing (derivative, smoothing…) and last the normalisation.  The processing bar lists what is applied.</note>
""", see=("windows.curves", "advanced.gap", "curves.normalise")),
        page("start.first-grid", "Example 3: exploring a grid spectroscopy",
             "Maps at every bias, the spectrum of any point, curves of chosen points, and a QPI stack.",
             """
<example title="A grid spectroscopy (CITS)">
<ol>
<li><b>Open the grid</b> file.  The grid window shows the <b>map</b> of the signal at one bias and, beside it, the
<b>spectrum</b> of the point clicked ([[windows.grid]]).</li>
<li><b>Change the bias</b> with the slider, or drag the red line on the spectrum: the map follows.</li>
<li><b>Look at a point</b>: click the map — its spectrum is drawn.  <i>Create window</i> (bottom left of the graph,
when the mouse is over it) opens that spectrum in a window of curves.</li>
<li><b>Curves of several points</b>: <m>Process ▸ Grid Spectroscopy ▸ Select Points</m>, click points of the map,
then right-click: their spectra open together; <i>Show average</i> adds their mean.  <i>Select Areas</i> takes every
spectrum inside rectangles.</li>
<li><b>Many maps at once</b>: <m>Process ▸ Grid Spectroscopy ▸ Expanded Mode</m> shows 9 maps (up to 64) at
different biases side by side, the topography in the middle and the spectrum of the point clicked on the right;
<i>Create window</i> under a map (mouse over it) opens that map as an image window.</li>
<li><b>Process the maps</b>: <m>Process ▸ Plane ▸ Global plane</m>, Smooth, Flatten, Equalize, Derivative and the
Nonlinear filters act on every map (the spectra are not changed).  <i>Create window</i> at the bottom left of the map
opens the map shown as an ordinary image window.</li>
<li><b>Go further</b>: the total average spectrum (<m>Process ▸ Curves ▸ Average spectrum</m>), gap maps and fits of
every spectrum ([[advanced.maps]]), or a QPI analysis — <m>Advanced process ▸ QPI data analysis</m>, <i>Make
stack</i>, then <i>Fourier transform (QPI)</i> ([[advanced.qpi]]).</li>
</ol>
</example>
<tip>In grid windows the colour scale leaves out the 0.5 % most extreme values, so that one spike does not turn the
map into one colour.  Double-click the colour bar to set the range yourself.</tip>
""", see=("windows.grid", "advanced.qpi", "advanced.maps")),
        page("start.concepts", "Key ideas: processing, “as displayed”, units",
             "The rules every tool follows: files never change, steps form a history, tools take the data as "
             "displayed, values are kept in SI units.",
             """
<h3>1. Files are never changed</h3>
<p>The program reads a file once into a <b>dataset</b> (its channels, axes and the complete header).  Everything
you do works on copies; the file on the disk stays as measured.  To keep processed data, save them
([[files.save-as]] ▸ SPM processed data, or [[files.sessions]]).</p>
<h3>2. Processing is a history of steps</h3>
<p>Each data window keeps the list of the steps applied to it — e.g. <i>global plane subtracted → lines flattened →
smoothed (3 × 3)</i> — and computes what it shows from the original data and that list.  Hence:</p>
<ul>
<li>the <b>processing bar</b> on top of the window always says what was done, in order (repeats included);</li>
<li><m>Process ▸ Undo Last Process</m> (<k>Ctrl+Z</k>) removes the last step, <m>Process ▸ Restore Original
Data</m> all of them;</li>
<li>copies, duplicates, sessions and saved files carry the history with them.</li>
</ul>
<h3>3. New window or in place</h3>
<p>Tools that make a different picture of the data open their result in a <b>new window</b> and leave the first one
as it was: Global / Local plane, Fit 2nd, Smooth, Zoom, Redimension, Mirror, Rotate, Recalibrate, Merge,
Correlation, Image to curve, the profiles, Duplicate, and the curve tools Zoom, Recalibrate, Merge curves, Average
line / spectrum, Extract line, Curve to image.  Tools with a window of settings usually offer both: <i>OK</i> (or
<i>Apply</i>) changes the window itself, <i>Create window</i> opens the result in a new one (Flatten, Equalize,
Gaussian smooth, Nonlinear filters, Remove lines, Remove scars, Terraces…).  Derivative, Derivative advanced and
the curve processing (Derivative, Smooth, Invert, Redimension) act in place.</p>
<h3>4. “As displayed”</h3>
<p>Tools take the data <b>as the window shows them</b>: the channel and scan direction chosen, with the processing
applied (and, for spectra, the bias offset, lock-in calibration, curve processing and normalisation).  A profile
drawn after a plane is a profile of the levelled image; a zoom of a smoothed image is smoothed.</p>
<h3>5. Units</h3>
<p>Values are kept in <b>SI units</b> (m, V, A, S, Hz, N…) and written with the prefix that suits them (pm, nm, mV,
pA, nS…).  Lengths under 1 nm are written in ångström (2.125 Å), as is usual for atomic distances.  Where you type a
value, you may type its unit too: <i>500 pS</i>, <i>0.7 mV</i>, <i>2 nm</i> (u for µ) — see
[[reference.units]].</p>
<h3>6. Relative Z</h3>
<p>Topography is shown <b>relative to its lowest point</b> by default (the minimum is 0): the absolute height of a
piezo is rarely meaningful.  <m>File ▸ Settings</m> ▸ <i>Relative Z value</i> sets minimum, centre,
maximum or none, and for which channels ([[files.representation]]).</p>
<h3>7. Directions and sweeps</h3>
<p>Scans usually hold a forward and a backward image of each channel (the backward already mirrored to match).
Spectra swept back and forth are split into a forward and a backward channel on one increasing sweep axis
([[curves.sweeps]]).</p>
<h3>8. The active window and the plot clicked last</h3>
<p>Menus and tool bars act on the <b>active window</b>; inside it, on the <b>plot clicked last</b> (the map or the
spectrum of a grid, one of the cuts of a line spectroscopy…).  The tool bar shown (Image or Curve) tells you which
kind of plot that is.</p>
<h3>9. Settings are remembered</h3>
<p>Most windows remember their last settings (filters, fits, export options) for the next time, also after the
program is closed.  The default look of new maps and graphs can be set in [[display.image-style]] and
[[display.curve-style]].</p>
""", see=("process.history", "reference.units", "files.representation")),
        page("start.mouse-keys", "Mouse and keyboard",
             "What the mouse does on maps and graphs, and the keys worth knowing.",
             """
<h3>On maps and graphs</h3>
<table cellspacing="0" cellpadding="4">
<tr><td valign="top"><b>Mouse wheel</b></td><td>zoom in and out (images, maps, graphs).</td></tr>
<tr><td valign="top"><b>Drag</b></td><td>move the view (when no mouse tool is on).</td></tr>
<tr><td valign="top"><b>"A" button</b></td><td>(bottom left, shown while the mouse is over the plot) — the whole image
or all the curves again after zooming.</td></tr>
<tr><td valign="top"><b>Grid button</b></td><td>(beside "A" on graphs) — grid lines on and off.</td></tr>
<tr><td valign="top"><b>Create window</b></td><td>(beside them on the graphs of grids, lines, gate maps) — the curve(s)
of that graph in a window of curves.</td></tr>
<tr><td valign="top"><b>Double-click the colour bar</b></td><td>the Z scale control: the colour range, the look of the
bar ([[display.zscale]]).</td></tr>
<tr><td valign="top"><b>Double-click an axis</b></td><td>Image drawn settings (maps) or Curve drawn settings (graphs) at
that axis ([[display.image-style]], [[display.curve-style]]).</td></tr>
<tr><td valign="top"><b>Double-click the legend</b></td><td>edit the name of a curve.</td></tr>
<tr><td valign="top"><b>Click a legend entry</b></td><td>hide or show that curve.</td></tr>
<tr><td valign="top"><b>Click the legend, then Delete</b></td><td>take the legend off the graph (hidden, not deleted);
<b>Show legend</b> (beside the grid button) brings it back, listing the curves drawn by then.</td></tr>
<tr><td valign="top"><b>Click the legend, then the arrow keys</b></td><td>move the legend a pixel at a time (ten with
<k>Shift</k>); dragging it moves it too.  Sessions keep it where it was put.</td></tr>
<tr><td valign="top"><b>Right-click</b></td><td>on a profile line: its menu ([[process.profile]]); on a line or gate map:
add a cut (multiple cuts); while drawing areas or points: finish.</td></tr>
<tr><td valign="top"><b>Shift</b> while drawing</td><td>a square (zoom areas) or a horizontal / vertical line
(profiles).</td></tr>
</table>
<h3>Keys</h3>
<table cellspacing="0" cellpadding="4">
<tr><td><k>Ctrl+O</k></td><td>open files</td><td><k>Ctrl+B</k></td><td>one more data browser</td></tr>
<tr><td><k>Ctrl+Shift+O</k></td><td>Heuristic Open</td><td><k>Ctrl+Shift+S</k></td><td>Save As</td></tr>
<tr><td><k>Ctrl+C</k></td><td>copy the plot clicked last</td><td><k>Ctrl+V</k></td><td>paste a copied window</td></tr>
<tr><td><k>Ctrl+Shift+V</k></td><td>paste a copied profile</td><td><k>Ctrl+D</k></td><td>duplicate the window</td></tr>
<tr><td><k>Ctrl+Z</k></td><td>undo the last processing step</td><td><k>F1</k></td><td>this manual</td></tr>
<tr><td><k>F5</k></td><td>refresh the browser's folders and files</td><td><k>Delete</k></td><td>remove the text, profile
or mark chosen on a map</td></tr>
<tr><td><k>Esc</k></td><td>cancel the mouse tool in progress</td><td><k>Backspace</k></td><td>remove the last area or point
drawn</td></tr>
<tr><td><k>Arrow keys</k></td><td colspan="3">move the profile line drawn or clicked last (or its point clicked) by a
pixel of the image; move the chosen cursor or cut of a line or gate map; browse palettes in Palette settings</td></tr>
</table>
<p>The complete list is in [[reference.shortcuts]].</p>
""", see=("reference.shortcuts",)),
    ])
