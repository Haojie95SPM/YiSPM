# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Files and data — formats, the data browser, opening, Heuristic Open, Save As, Batch Export,
sessions, the clipboard and File ▸ Settings."""

from .markup import page

CHAPTER = page(
    "files", "Files and data",
    "Reading data, browsing folders, saving, exporting, sessions, copy and paste, and the program's settings.",
    """
<p>How data come in (the browser, File ▸ Open, Heuristic Open), how results go out (Save As, Batch Export, the
clipboard) and how a whole piece of work is kept (sessions).  The last page covers the settings that decide how
data are shown when they open.</p>
""",
    children=[
        page("files.formats", "Supported data",
             "The kinds of data the program reads, and where to find the list of file formats.",
             """
<p>The program reads the files of the acquisition and analysis programs of many scanning probe microscopes; the
complete list — the software, the kind of data and the file extensions — is in <m>Help ▸ Supported file
formats</m>, one row per software with each of its formats on a line.  Formats marked <i>experimental</i> were written
from their documentation without enough example files to check every case.  Less common formats are given there only by
their file extensions, under the table (<code>.asd</code>, <code>.bcr</code>, <code>.gsf</code>, <code>.gwy</code>,
<code>.nc</code>, <code>.pxp</code>, <code>.1fl</code> / <code>.tfr</code>…): their readers are experimental too — open
such files as any other, and check the result (sizes, units) against the software that wrote them.</p>
<h3>Force maps saved point by point</h3>
<p>Some AFM programs save a force map as one text file per point (comma-separated force–distance curves, each with its
point number and its X, Y).  Each such file opens as a force curve; to see the <b>map</b>, put the files of the map in
one <code>.zip</code> archive (any names, folders allowed) and open the archive: it opens as a grid window — the curves
placed by their positions (the top row at the highest Y), on a common Z axis, the points never measured left empty.
The calibration written in the files (spring constant, deflection sensitivity) is passed to
[[advanced.nanomechanics|Nanomechanical analysis]], unless it is the acquisition program's default of 1 (not
calibrated): then set yours there.</p>
<h3>Arrays and pictures</h3>
<p>Also read as data: <b>arrays</b> saved by numerical programs — <code>.npy</code> (one array), <code>.npz</code> (several,
each named) and <code>.mat</code> files (versions 5 to 7.2; version 7.3 files are told apart: save them as version 7) —
and <b>ordinary pictures</b>: <code>.png</code>, <code>.jpg</code>, <code>.tif</code>, <code>.bmp</code>,
<code>.webp</code>, <code>.gif</code>.  They carry no calibration: lengths in pixels (or points), values as stored.  An
array of one axis gives curves (against an array of the same length named as an X — <i>x</i>, <i>bias</i>,
<i>v</i>, <i>energy</i>, <i>z</i>… — when there is one), of two axes an image (or curves, when it has a few columns
only: the first one their X), of three a stack of maps (the shortest axis, first or last, the layers); a complex array
its real and imaginary parts; a structure's fields are named <i>s.field</i>, numbers and texts alone go to the Info
tab.  A picture keeps its <b>16-bit</b> values (0 … 65535), a grey one gives <i>Intensity</i>, a colour one
<i>Grey</i>, <i>Red</i>, <i>Green</i> and <i>Blue</i>; a photograph's <b>orientation</b> (EXIF) is applied; a TIFF of
32- or 64-bit numbers (a measuring program's) is read exactly; an animated GIF or a TIFF of several pages opens as a
movie.  <code>.1fl</code> / <code>.tfr</code>: a laboratory's dI/dV maps (a layer per bias) and topographies, in raw
counts.  <code>.uds</code>, <code>.apws</code>, <code>.scplot</code>: the data, workspaces and plots of another analysis
program — a stack of maps opens as a grid (its layers along the bias), one layer as an image, curves in a window of
curves, every item of a workspace in a window of its own.  The older binary <code>.uds</code> files open as they are;
the newer ones are HDF5 files, read with the <i>h5py</i> package of Python (installed with the program; when it is
missing the program says so).</p>
<h3>Generic text data</h3>
<p><code>.dat</code> and <code>.txt</code> files of <b>numbers in columns</b>, written by any program — a measurement
program, a spreadsheet, a script — open as <b>curves</b>, with or without a header (in <m>Help ▸ Supported file
formats</m> by their extensions, under the table).  The files of the microscopes' programs with these extensions are
recognised first, by what they begin with; this reader takes the others.</p>
<ul>
<li><b>The numbers</b>: the longest run of lines of numbers, as many on each line.  Tabs, semicolons, commas or spaces
between them are found by themselves, and a <b>decimal comma</b> too (<code>0,25;1,5</code>).  An empty field is a
missing value; a column without any number is left out.</li>
<li><b>The header</b>: the lines before the numbers (<code>#</code>, <code>%</code>, <code>!</code>, <code>;</code>,
<code>//</code> comment marks dropped).  The last one names the columns when it has one name per column, their
<b>units in brackets</b> — <code>Bias (V)</code>, <code>Current [nA]</code> — or on a line of their own under the names
(<code>V  A</code>).  The <code>key: value</code> and <code>key = value</code> lines, the other lines and those after
the numbers go to the Info tab.</li>
<li><b>The curves</b>: the first column is their X when it goes one way, or there and back (the forward and the
backward sweep, split as for any spectrum), or is named as an X (<i>Bias</i>, <i>Voltage</i>, <i>Energy</i>,
<i>Z</i>, <i>Distance</i>, <i>Time</i>…); else every column is a curve against the point number.  Values with a
prefixed unit are kept in the unit itself (nA → A), so the axes write them with the prefix that suits them.
Columns without names are called <i>Column 1</i>, <i>Column 2</i>…</li>
<li>A few long <b>rows</b> of numbers without names (<code>x1 x2 x3…</code> then <code>y1 y2 y3…</code>): each row is a
curve.  A wide table of numbers alone (more than 64 columns and 8 rows, no names) is a <b>data matrix</b>: it opens as
an image, its first row on top, lengths in pixels.</li>
<li>The program's own curve data (<m>File ▸ Save As</m> ▸ data with a header) open again this way, with their names
and units.</li>
</ul>
<tip>A text file the program does not understand by itself (numbers mixed with words, several tables…): <m>File ▸
Heuristic Open</m> reads it from the layout you describe.</tip>
<h3>Kinds of data</h3>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Kind</th><th align="left">Examples</th><th align="left">Opens in</th></tr>
<tr><td valign="top">Images</td><td>topography (Z), current, dI/dV maps, AFM height, amplitude, phase, error, lateral
force, frequency shift…; forward and backward; a stopped scan shows the lines scanned</td><td valign="top">[[windows.image]]</td></tr>
<tr><td valign="top">Spectra</td><td>I(V), dI/dV(V), Z(V), I(z), the frequency shift of non-contact AFM against the bias
(Δf(V), for KPFM) and the distance (Δf(z), for the force), force curves, sweeps of other quantities, time
traces</td><td valign="top">[[windows.curves]]</td></tr>
<tr><td valign="top">Grid spectroscopy</td><td>a spectrum at every point of a grid (CITS), force maps</td>
<td valign="top">[[windows.grid]]</td></tr>
<tr><td valign="top">Line spectroscopy</td><td>spectra along a line (one file, or one file per spectrum combined)</td>
<td valign="top">[[windows.line]]</td></tr>
<tr><td valign="top">Movies</td><td>series of images</td><td valign="top">[[movies.window]]</td></tr>
<tr><td valign="top">Sessions</td><td>this program's, and those saved by another SPM program</td>
<td valign="top">[[files.sessions]]</td></tr>
<tr><td valign="top">Anything else</td><td>raw binary data, text matrices, XYZ tables, columns of curves</td>
<td valign="top">[[files.heuristic]]</td></tr>
</table>
<h3>What a reader does</h3>
<p>Each format has its own reader, which turns the file into the same kind of object whatever the instrument: the
channels with their names and units, the axes (scan size, sweep values), and the <b>whole header</b> of the file
(shown in the Info tab of the window).  Values are converted to SI units by the reader; a unit it does not know is
written <i>a.u.</i>.  Images are stored with their first row at the top as displayed and backward scans mirrored to
match the forward ones.</p>
<h3>The program's own files</h3>
<p><code>.yidata</code> (a window with its data and settings), <code>.yisession</code> (a session),
<code>.mpp</code> (a movie), <code>.lut</code> (a palette), data matrices with a header — see
[[reference.files]].</p>
""",
             where=("Help ▸ Supported file formats",),
             code=("yispm/io/registry.py", "yispm/io/ (one folder per file format)", "yispm/core/data.py")),
        page("files.browser", "The Data Browser",
             "Folders, the file list, previews (levelled if wanted), marks of where spectra were measured, and "
             "loading.",
             """
<p>The data browser opens when the program starts.  <m>File ▸ Data Browser</m> (<k>Ctrl+B</k>) opens <b>one more</b>
each time, in the folder browsed last, so that data of several folders can be loaded without going back and forth.
Its title starts with the folder's name.</p>
<h3>The folder tree and the file list</h3>
<ul>
<li>Choose a folder in the tree (left).  Folders are read in the background, each on its own, so a network drive
that cannot be reached only delays itself.  <k>F5</k> shows new or removed folders and files.</li>
<li>The list shows the files of the <i>File Type</i> chosen, filtered by the <i>File Mask</i> (e.g.
<code>*0012*</code>; press <k>Enter</k> to apply it — while the field is <b>yellow</b>, the mask typed is not applied
yet) — without the file types ignored (at first the JPEG pictures:
[[files.representation|Settings ▸ File Types]]; <i>All Files (*.*)</i> lists them too).  It opens <b>sorted by date, the oldest first</b> — the order of the measurements — and sorts by
any column when you click its header.  Very large folders (100 000 files) list in about a second.</li>
<li><b>Include subfolders</b>: the files of the folder <b>and of all its subfolders</b> (hidden ones left out), each
named by its path below the folder (<i>2026-11\\scan001.sxm</i>) — every measurement of a project at once, to preview,
sort by date or load.  A huge tree stops listing after 200 000 files or 20 s (the status line says so).</li>
<li><b>Favourites</b>: your root folders (the folder of each instrument, of each project…), kept between sessions —
choose one in the list to go there; <b>+</b> adds the folder shown, <b>−</b> removes the favourite chosen.</li>
<li>Right-click ▸ <i>Refresh File List</i> (or <k>F5</k>) lists the folder again, keeping the selection.</li>
</ul>
<h3>Previews</h3>
<ul>
<li><b>Show</b> fills the preview area: nothing selected — all the files listed; one file — that file and those after
it; several — only those.  Previews are read as you scroll (the tiles on screen first) and kept in memory, so
scrolling back is instant.  <b>Stop</b> stops reading.</li>
<li>Previews are also <b>kept on disk</b>: a folder seen before shows at once, also after the program was closed — and
a <b>background scanner</b> can draw the previews of chosen folders before you open them.  A file changed since, other
preview options, another palette or other curve colours: its preview is drawn again.  Both are set in
[[files.representation|Settings ▸ Preview Cache]].</li>
<li>Images show their first channel, grids their topography (or a map), spectra their curve — <b>the dI/dV curve when
one was measured</b>, else the current.  The caption says which (e.g. <i>Lock-in X vs Bias</i>).  Curves, line
spectroscopies and grids are drawn <b>inside their axes</b>: the name and unit of each axis (the vertical one turned along
it, e.g. <i>LI Demod 1 X [pA]</i>) and the numbers at their ends (the lowest and highest values, with the prefix that
suits them) — a line spectroscopy the distance along the line against the sweep, a grid X and Y over its frame — so the
curves to open are told apart at a glance; the smallest previews show the curve or the map alone.  The colours of
the maps are those of the windows the files open in; a spectrum's curve is blue and its backward sweep orange, unless
other colours are chosen in [[files.representation|Settings ▸ General ▸ Curves of the
previews]].</li>
<li>Under each image: the file name, its size and the sample bias.  The tool tip gives the format, size, bias,
setpoint and date.</li>
<li><b>Plane</b>, <b>Flatten</b>, <b>Equalize</b>, <b>Derivative</b>, <b>Reverse</b> apply to the image previews
(Flatten: a parabola subtracted from each line; Equalize: the default equalize of [[process.equalize]]).  The
same options ticked are applied to the images you open (in the order Plane, Flatten, Derivative, Equalize).</li>
<li><b>Preview size</b>: the four grid buttons of the main tool bar, or <m>View ▸ Preview Size</m>.</li>
<li><b>Find</b> marks on the image previews <b>where the spectroscopy data were measured</b>: a cyan cross for a
spectrum, the line of a line spectroscopy, the box of a grid — each drawn once, on the image the file names, else on
the image measured just before it.  The marks of the files selected in the list are <b>magenta</b>, so you see
where the spectrum you chose was measured.  Every file shown is read for this in the background.</li>
</ul>
<h3>Loading</h3>
<ul>
<li><b>Load</b>, a double-click or <k>Enter</k> opens the selected files, each in its window.</li>
<li>Line spectroscopy saved as one file per spectrum (<code>…L0001.VERT</code>, <code>…L0002.VERT</code>…) and
selected together opens as <b>one line spectroscopy</b>; right-click ▸ <i>Load as separate spectra</i> opens them
one by one.</li>
<li>Right-click ▸ <i>Load as line spectroscopy</i> combines other single spectra into a line spectroscopy;
<i>Load as gate dependent STS…</i> opens them in [[advanced.gate]]; <i>Heuristic Open…</i> opens a file by
describing its layout ([[files.heuristic]]).</li>
</ul>
<note>Previewing files that a cloud folder keeps only online downloads them.</note>
""",
             where=("File ▸ Data Browser",),
             code=("yispm/gui/image_browser.py", "yispm/gui/folder_model.py", "yispm/gui/preview.py",
                   "yispm/gui/thumbnails.py"),
             see=("files.open", "curves.localize")),
        page("files.open", "Opening files",
             "File ▸ Open, files dragged onto the window or opened with the program, files with several images, and "
             "closing the program.",
             """
<p><m>File ▸ Open</m> (<k>Ctrl+O</k>) opens one or several files; the file filter lists every supported type but those ignored
(at first the JPEG pictures: [[files.representation|Settings ▸ File Types]]) — <i>All files</i> shows
them too, and a file of an ignored type chosen opens.  The
file's kind decides the window ([[files.formats]]).  It also opens the program's own files: a window saved as SPM
processed data (<code>.yidata</code>), a session (<code>.yisession</code>), a movie (<code>.mpp</code>) and data
matrices saved with their header.</p>
<ul>
<li><b>Files with several images</b> (e.g. several channels or a series): <m>File ▸ Settings</m> ▸
<i>Action when opening Multiple Image files</i> chooses one window with a channel box (default), one window per
image, or to be asked.</li>
<li>A file that <b>no reader recognises</b>: the program offers to open it with [[files.heuristic]].</li>
<li>Errors are listed in a message after loading (the other files still open).</li>
<li><b>From outside the program</b>: files <b>dragged onto the program's window</b> open the same way (several at once; a
folder dragged there is shown in the [[files.browser|Data Browser]]), and so do files opened with the program from the
system's file manager (<i>Open with</i>, or a double click on a file of a type associated with the program) or named
on the command line.  A file opened with the program while it runs opens in the program already running — one program
for all, without a second welcome window.</li>
</ul>
<p><m>File ▸ Exit</m> closes the program.  With <i>Ask before discarding modified files</i> ticked
([[files.representation]]), it first asks whether to close windows whose data were processed.</p>
""",
             where=("File ▸ Open", "File ▸ Exit"),
             code=("yispm/io/registry.py", "yispm/io/native.py", "yispm/gui/main_window.py", "yispm/gui/launch.py")),
        page("files.heuristic", "Heuristic Open (any file)",
             "Open raw binary data, text matrices, XYZ tables or columns of curves by describing how they are "
             "stored — with automatic suggestions.",
             """
<p><m>File ▸ Heuristic Open</m> (<k>Ctrl+Shift+O</k>, the folder-with-bulb button) opens <b>any file</b> whose numbers
you can describe.  The data then open in an ordinary window, with every tool.</p>
<h3>Describing the file</h3>
<ul>
<li><b>File structure</b>: the header size (bytes, or lines for text files), the numbers of columns, rows and images,
<i>Image</i> or <i>Curve</i>.</li>
<li><b>Data type</b>: 8 / 16 / 32-bit integers, 32 / 64-bit floats or ASCII; <i>Unsigned</i>, <i>Big endian</i>;
<i>Invert X / Y</i> (the first row of the file is the top of the image; tick Invert Y when it is the bottom).</li>
<li><b>ASCII</b>: <i>Matrix</i> (one row per line), <i>XYZ</i> (x, y, z columns on a grid) or <i>Raw</i> (all numbers in
reading order).</li>
<li><b>Real amplitudes</b>: the X / Y sizes and units; the Z amplitude (unticked: the raw values).</li>
<li><b>Advanced</b>: bytes between images, the Z conversion (<i>0 to Z amplitude</i>, or <i>value × Z amplitude</i>,
e.g. 1 nm for a file written in nm), the signal's name, decimal comma, first column = X for ASCII curves.</li>
</ul>
<h3>Suggestions</h3>
<p>The <b>light bulbs</b> suggest the header, the size or the number of images; <b>Suggest all</b> guesses
everything.  This is done automatically when a file is chosen.  The <b>preview</b> follows every change,
<code>&lt;&lt; 0 &gt;&gt;</code> browses the images, and the line below says how many bytes are used and what is
left.</p>
<how>
<p><b>Text or binary</b>: from the bytes of the file.  <b>Data type and byte order</b>: each candidate is read and the
one whose values change most smoothly from one to the next wins (real images are smooth; a wrong byte order gives
noise); among equally smooth candidates the smallest type is taken.  <b>Image width</b>: the rows of an image
resemble each other, so the steps between neighbouring values correlate with themselves one row later — the
correlation peaks at the image's width.  <b>Header</b>: text files — the lines before the numbers; binary files — the
data are assumed to end the file, so the header is the file size minus the data size (<i>Fixed</i> keeps the size
you typed).  Guesses can be wrong — always check the preview.</p>
</how>
<p><b>Configurations</b>: save the layout of a format you open often under a name (disk button), use it again (folder
button) or delete it (✕).  Heuristic Open is also in the browser's right-click menu, and File ▸ Open offers it for
files no reader recognises.</p>
""",
             where=("File ▸ Heuristic Open",),
             code=("yispm/io/heuristic.py", "yispm/gui/heuristic_dialog.py")),
        page("files.save-as", "Save As",
             "Save the plot clicked last as a picture (with its resolution), vector graphics, numbers, or the whole "
             "processed window.",
             """
<p><m>File ▸ Save As</m> (<k>Ctrl+Shift+S</k>) saves the <b>plot clicked last</b> in the active window (the map or a
graph).  Choose the type in the dialog, or type the extension.</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Type</th><th align="left">What is saved</th></tr>
<tr><td valign="top"><b>PNG, TIFF, JPEG</b></td><td>A picture.  A second window sets the <b>resolution (dpi)</b> and shows
the size in cm and pixels; for maps, the content: <i>Map only</i> (every data point a sharp block of pixels) or <i>As
displayed, with axes and colour bar</i>.  The picture keeps its size on screen in cm (96 pixels per inch): at 300
dpi it has 300/96 times more pixels, with fonts and lines enlarged alike; the dpi is stored in the file.  JPEG:
quality setting.  PNG and TIFF: <b>Transparent background</b> — the plot as displayed without the white around and
behind it (axes, texts, curves and map on a transparent page: on a coloured slide); a map alone has no background
(its points without data are transparent anyway).  The choice is kept for next time.</td></tr>
<tr><td valign="top"><b>SVG, PDF, EMF</b></td><td>Vector graphics at the size on screen: axes, ticks and labels are vector
objects, a map an embedded picture.  The same content choice for maps.  <b>EMF</b> (Enhanced Metafile, on Windows):
the picture <m>Edit ▸ Copy Enhanced Metafile</m> copies, as a file — office and drawing programs insert it as shapes
and texts to edit.</td></tr>
<tr><td valign="top"><b>Data matrix</b> with / without header</td><td>The map as displayed, as a tab-separated matrix
(<code>.txt</code>, <code>.dat</code>, <code>.matrix</code>): the first row is the top of the picture, 9 significant
digits in the unit of the colour bar (e.g. pm).  The header lines start with <code>#</code> and give the source file,
channel, processing, size and unit; such files open again with File ▸ Open.</td></tr>
<tr><td valign="top"><b>Curve data</b> with / without header</td><td>The curves of a graph as columns (<code>.dat</code>,
<code>.txt</code>): with header, <code>#</code> lines and a line of column names with units; without, the numbers
alone (the status bar says the columns and units).</td></tr>
<tr><td valign="top"><b>SPM processed data</b> (<code>.yidata</code>)</td><td>The whole window in this program's format
<b>with its processing applied to the data</b> (images: every channel; line spectroscopy: the signal shown added as
the first channel), its colours and settings, and the file's header.  It opens as the window you saved.</td></tr>
<tr><td valign="top"><b>HDF5 / NeXus</b> (<code>.nxs</code>, <code>.h5</code>)</td><td>The data of the window, its processing
applied, for other programs (MATLAB, Python, Origin…): every channel on its axes with their units, the file's header and the
processing steps — not its colours and settings (only SPM processed data keeps those).  See [[files.hdf5]].</td></tr>
<tr><td valign="top"><b>Movie</b> (<code>.mpp</code>)</td><td>A movie window: its frames and settings.</td></tr>
</table>
<tip>For a figure, set the size of the graph in cm first (Curve drawn settings ▸ <i>Fonts, size &amp; saved
settings</i>, or Image drawn settings ▸ <i>Image size</i>): the saved picture then has exactly that size and the
fonts their true point size — see [[display.figures]].</tip>
""",
             where=("File ▸ Save As",),
             code=("yispm/gui/export.py", "yispm/core/serialize.py"),
             see=("files.hdf5",)),
        page("files.hdf5", "HDF5 / NeXus files",
             "Save the processed data for other programs — MATLAB, Python, Origin… — as HDF5 / NeXus files, besides the "
             "program's own format.",
             """
<p>Besides the program's own format (SPM processed data, <code>.yidata</code>: the window as you saved it), [[files.save-as]],
[[files.batch]] and the routines' <i>Save data</i> block write <b>HDF5 / NeXus</b> files (<code>.nxs</code>, <code>.h5</code>):
the data for other programs.  HDF5 is a standard container that MATLAB, Python, Origin, Fiji and HDFView read; NeXus is a
convention for laying out scientific data in it — each array with its axes and units —, used by large facilities and by
the NOMAD repository.</p>
<p>The file holds the window's data with its processing applied: every channel, the axes with their values (uneven steps
kept, e.g. the gate voltages of a gate map), the units, the uncertainty maps of fits (σ(X) written as X_errors, as NeXus
names them), the topography and tip positions of a grid, the file's header and the processing steps.  It does not hold the
window's colours, contrast or settings: only SPM processed data keeps those.  File ▸ Open reads these files back, and the
NXdata of HDF5 / NeXus files of other programs.</p>
<h3>What is where</h3>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Data</th><th align="left">In the file</th></tr>
<tr><td valign="top">Image</td><td><code>/entry/data</code>: one array per channel [y, x], the first row at the bottom (y
rising), on the axes <code>x</code> and <code>y</code> (pixel centres, in m)</td></tr>
<tr><td valign="top">Curves</td><td><code>/entry/data</code>: one array per channel on the sweep axis (e.g. <code>Bias</code>)</td></tr>
<tr><td valign="top">Grid spectroscopy</td><td><code>/entry/data</code>: [y, x, sweep] per channel; <code>/entry/topography</code>,
<code>/entry/parameters</code>, <code>/entry/positions</code></td></tr>
<tr><td valign="top">Line spectroscopy, gate dependent STS</td><td><code>/entry/data</code>: [point, sweep] on the line's own axis
(the distance, the gate voltage)</td></tr>
<tr><td valign="top">Movie</td><td><code>/entry/data/frames</code>: [frame, y, x]</td></tr>
<tr><td valign="top">Header, processing</td><td><code>/entry/original_header</code>, <code>/entry/process</code></td></tr>
</table>
<example title="Reading a file in other programs">MATLAB: <code>z = h5read('scan.nxs', '/entry/data/Z_forward');</code> (MATLAB
lists the dimensions in reverse order: an image comes transposed).  Python: <code>h5py.File('scan.nxs')['entry/data/Z_forward'][()]</code>.
Origin: its HDF5 connector.</example>
<tip>Keep saving SPM processed data for your own work — it reopens exactly as you left it — and save HDF5 / NeXus to share
data or to analyse them in other programs.</tip>
""",
             code=("yispm/io/nexus.py", "yispm/gui/export.py"),
             see=("files.save-as", "files.batch")),
        page("files.batch", "Batch Export",
             "Save every data window at once, in one format, into one folder — with file names made of the "
             "measurement's information if wanted.",
             """
<p><m>File ▸ Batch Export</m> saves <b>every data window</b> of the workspace — images, curves, grids, line
spectroscopies, gate maps, QPI windows, movies — in one go, instead of one Save As per window.</p>
<ol>
<li>Choose the <b>format</b> (the Save As types that at least one window offers) and the <b>folder</b> (one that does
not exist yet is made).  For pictures, the same options as Save As (map only or as displayed, resolution, JPEG
quality).</li>
<li>The list shows each window with its kind, its <b>part</b> (what Save As would save: the map, a graph; windows with
several plots — grid: Map / Spectrum; line and gate: Map / Spectrum / Profile; QPI: Map / Dispersion / Spectrum —
have a list), its <b>file name</b> and where it goes.  Tick the windows to export (<i>Select all</i> / <i>Select
none</i>).</li>
<li>Double-click a name to change it; <i>Reset names</i> goes back to the windows' names.  Two windows of the same
name get "_2", "_3"…; a name that clashes, is not a valid file name or would replace a measured file is shown in red
and must be changed.  Files already in the folder are shown in orange: Export asks whether to replace them.</li>
<li><i>Export</i>: a progress window (it can stop the export); the files that could not be saved are listed at the
end.</li>
</ol>
<h3>File names with metadata</h3>
<p><b>Metadata fields…</b> opens a window where you tick the information of each measurement to put in its file name,
and drag them into their order: <i>Window name</i>, the setpoint's <i>Bias</i> and <i>Current</i>, <i>Tunnelling
resistance</i>, <i>Conductance</i> (S and G₀), <i>Lock-in modulation</i> and <i>frequency</i>, <i>Current amplifier
gain</i>, <i>Temperature</i>, <i>Magnetic field</i>, <i>Date</i>, <i>Time</i>, <i>Channel</i>, <i>Scan size</i>,
<i>Pixels</i>, <i>Sweep range</i>, <i>Sweep points</i>, <i>Tip position</i>, <i>Comment</i>.  Each field shows an example
from the first window and in how many windows it exists.  Options: the separator, labels before the values (V1.1mV,
I200nA…), plain characters only (u for µ, Ohm for Ω).</p>
<example title="A name made of metadata">
<p>Window name + Bias + Current + Tunnelling resistance, underscore, with labels:<br>
<code>PS_Al(111)_241111_340mK_00049_V1.1mV_I200nA_R5.5kOhm.png</code></p>
</example>
""",
             where=("File ▸ Batch Export",),
             code=("yispm/gui/batch_export.py", "yispm/gui/name_fields.py", "yispm/gui/header_fields.py")),
        page("files.video", "Export Video",
             "A movie, or the maps of a grid or QPI stack through its sweep, as an MP4, animated GIF or AVI video.",
             """
<p><m>File ▸ Export Video</m> (a movie window, a grid spectroscopy or a QPI stack) writes the frames of the movie — or
the maps of the grid at every sweep value, e.g. the dI/dV maps through the bias — as a video:</p>
<ul>
<li><b>Format</b>: MP4 (H.264), animated GIF (looping forever if wanted), AVI (Motion JPEG).</li>
<li><b>From frame … To frame</b> (the value of each beside it; the last before the first: backwards), the <b>frame
rate</b>.</li>
<li><b>Each frame</b>: the map as shown — palette, contrast, scale bar, texts and contour lines, as Copy gives it — or
the plot with its axes and colour bar; its <b>width</b> (the height in the map's proportions).</li>
<li>The <b>bias</b> (a movie: the frame's name) written in the top left corner of each frame; the <b>quality</b> (MP4,
AVI).</li>
</ul>
<p>The window shows each frame in turn while the video is drawn, then its own frame again.  The GIF has one palette for
all the frames (by median cut); the AVI a JPEG picture per frame; the MP4 is encoded by Qt Multimedia (its size made
even).  The settings are kept.</p>
""",
             where=("File ▸ Export Video",),
             code=("yispm/gui/video.py",)),
        page("files.sessions", "Sessions",
             "Save every window with its data and settings, and open them again exactly as they were.",
             """
<p><m>File ▸ Session ▸ Save</m> asks for a name and saves <b>all data windows</b>: the data, the complete file
header, every display and processing setting (channel, palette, contrast, processing, zoom, sweep value, cuts…), the
place and size of each window, and which one was active.</p>
<p><code>Name.yisession</code> — the session (a text file listing the windows, with a preview picture)<br>
<code>Name_files/</code> — one <code>.yidata</code> file per window (data + header + settings) and the same header
and settings as readable <code>.json</code> text.</p>
<p>The original files are not needed to open the session again.  <b>Move or copy the <code>.yisession</code> file and
its <code>_files</code> folder together.</b>  Saving again under the same name replaces the files of the previous
save; other files you put in the folder are left alone.</p>
<p><m>File ▸ Session ▸ Load</m> opens a session; if data windows are open, it asks whether to close them first.  A
damaged or missing window file is reported and the other windows still open.  File ▸ Open and the data browser
open sessions too.  <i>Load session</i> and <i>Save session</i> are also buttons of the main tool bar.</p>
<h3>Sessions of another program</h3>
<p>Sessions saved by another SPM program (<code>Name.wsxm</code> with its folder <code>Name_files</code>) open the same
way: each document opens where its window was, with the palette, scale bar, top or 3D view, title and processing
saved for it; curves with their drawing settings.  Missing files are listed.  Saved again, the session becomes this
program's.</p>
""",
             where=("File ▸ Session ▸ Save", "File ▸ Session ▸ Load"),
             code=("yispm/core/session.py", "yispm/core/serialize.py")),
        page("files.clipboard", "Copy and Paste (Edit menu)",
             "Copy a plot as a picture, as vector graphics or as numbers; paste whole windows, also between two "
             "running copies of the program.",
             """
<p>The Edit menu acts on the <b>plot clicked last</b> in the active window (e.g. the map or the spectrum of a grid
window).</p>
<table cellspacing="0" cellpadding="4">
<tr><th align="left">Command</th><th align="left">What it copies</th><th align="left">Paste it into</th></tr>
<tr><td valign="top"><b>Copy</b> <k>Ctrl+C</k></td><td>Maps: the 2D map alone, with its colours, contrast and
interpolation (≥ 1024 px).  Graphs: the graph as a picture <b>and its numbers</b> (as a workbook).</td>
<td valign="top">Spreadsheets get the X-Y columns of a graph; presentations and texts the picture.</td></tr>
<tr><td valign="top"><b>Copy With Scale</b></td><td>The plot as displayed, with axes and colour bar, as a picture
(twice the screen's resolution).</td><td valign="top">Any program.</td></tr>
<tr><td valign="top"><b>Copy Enhanced Metafile</b></td><td><b>Vector graphics</b>.  Maps: the map alone (a picture
inside) with its scale bar as vector lines and text.  Graphs: axes, numbers, labels, curves and legend, all
vector.</td><td valign="top">Presentation, text and drawing programs (ungroup to edit the shapes and text).</td></tr>
<tr><td valign="top"><b>Copy Enhanced Metafile With Scale</b></td><td>The plot as displayed — axes, numbers, labels,
scale bar — as vector graphics without background; a map stays a picture inside (without its colour bar: use Copy
Scale Bar).</td><td valign="top">Presentations, drawings.</td></tr>
<tr><td valign="top"><b>Copy Data Matrix</b></td><td>The numbers as tab-separated text: the map as a matrix, or x + y
columns of curves, in a readable unit (given in the status bar).</td><td valign="top">Spreadsheets, text
editors.</td></tr>
<tr><td valign="top"><b>Copy Scale Bar</b></td><td>The colour bar of a map alone, as vector graphics (ticks, numbers
and label editable), as tall as Copy Enhanced Metafile With Scale: align their tops to put it beside the map.</td>
<td valign="top">Drawings, presentations.</td></tr>
<tr><td valign="top"><b>Paste</b> <k>Ctrl+V</k></td><td colspan="2">Every copy also carries the whole window (its data
and display settings).  Paste opens an identical window — also in <b>another running copy of the program</b>.  It is
enabled when the clipboard holds such a window.</td></tr>
</table>
<p><b>Paste Profile</b> (<k>Ctrl+Shift+V</k>) is explained in [[process.profile]].</p>
<how>
<p>Vector copies are written as Enhanced Metafiles on Windows (as PDF on macOS, as SVG on Linux): the program draws
the plot as SVG and converts it into GDI drawing commands itself, each element once, without background, so that it pastes
cleanly and can be ungrouped.  The numbers of a graph travel as a small spreadsheet workbook rather than as text,
because presentation programs paste text instead of a picture whenever the clipboard holds text — so plain-text
editors get nothing from Copy: use Copy Data Matrix for them.</p>
</how>
<tip>Copies of maps include the localization marks drawn on them — crosses, lines, boxes, measured points — without
their handles or file names ([[curves.localize]]), and the colour bar exactly as on screen (the look set in the Z scale
control).</tip>
""",
             where=("Edit ▸ Copy", "Edit ▸ Copy With Scale", "Edit ▸ Copy Enhanced Metafile",
                    "Edit ▸ Copy Enhanced Metafile With Scale", "Edit ▸ Copy Data Matrix", "Edit ▸ Copy Scale Bar",
                    "Edit ▸ Paste"),
             code=("yispm/gui/clipboard.py", "yispm/gui/emf.py", "yispm/gui/macos.py", "yispm/gui/biff.py",
                   "yispm/core/serialize.py"),
             see=("display.figures",)),
        page("files.representation", "Settings",
             "How data are shown when they open: the language of the windows, interpolation, palette folder and "
             "default palette, relative Z, colour ranges, browser filters, the file types ignored, the program's font, "
             "profiles, and the browser's previews kept on disk.",
             """
<p><m>File ▸ Settings</m> holds the settings that every new window reads when it opens.  They are kept
between sessions.</p>
<h3>General</h3>
<ul>
<li><b>Ask before discarding modified files</b>: closing a window whose data were processed (or quitting) asks
first.</li>
<li><b>Language</b>: the language of the program's windows — <i>English</i> (at first), <i>Español</i>, <i>简体中文</i>
(Simplified Chinese), <i>Français</i>, <i>Deutsch</i>, <i>Suomi</i> (Finnish), <i>हिन्दी</i> (Hindi), <i>Português
(Brasil)</i>, <i>日本語</i> (Japanese), <i>한국어</i> (Korean), <i>Čeština</i> (Czech), <i>Italiano</i>, <i>Русский</i>
(Russian), <i>Polski</i> (Polish), <i>العربية</i> (Arabic), <i>Қазақша</i> (Kazakh), <i>తెలుగు</i> (Telugu),
<i>Tiếng Việt</i> (Vietnamese), <i>Nederlands</i> (Dutch), <i>Українська</i> (Ukrainian), <i>Ελληνικά</i> (Greek),
<i>ไทย</i> (Thai), <i>Română</i> (Romanian), <i>Svenska</i> (Swedish) or <i>Magyar</i> (Hungarian).  The menus, buttons,
labels, window titles, tabs and the hints of empty fields change at once, in the windows already open too, and so do the
welcome window, the workspace's watermark and the standard buttons and dialogs (OK, Cancel, opening a file… — in English in
Hindi, Kazakh, Telugu, Vietnamese, Greek, Thai and Romanian).  In Arabic the windows are laid out from right to left, while
the images and graphs keep their x axis growing to the right.  <b>This manual</b> is written in English, Spanish and
Simplified Chinese: with <i>Español</i> or <i>简体中文</i> chosen it is shown in that language — its pages, its index, its
search and its pictures, with the menu items named as the menus show them — and in English with the other languages.  What
stays as it is: the tooltips and the descriptions in the status bar, the lists of choices, and the data — the names of
files, windows and channels, units and values — as well as the names and symbols of science (BCS, dI/dV, FFT, QPI,
KPFM…).  A text written by a tool while it
runs (a result, a message) may stay in English; open the window again to see it in the language chosen.  The menu
search finds the tools by their English names too, so the names used in this manual always work.</li>
<li><b>Default extension for browser</b>: the File Type the data browser starts with.</li>
<li><b>Filters for thumbnails</b>: which of Plane, Flatten, Equalize, Derivative, Reverse are ticked in the
browser.</li>
<li><b>Curves of the previews</b>: the colours of the spectra drawn in the data browser's previews — <i>Curve</i>: a
spectrum's curve (its forward sweep; blue at first) and <i>Second curve (backward)</i>: its backward sweep, when it has
one (orange at first).  Click a swatch to choose a colour; <i>Default colors</i> goes back to blue and orange.  The
previews shown are drawn again in the new colours at once.</li>
<li><b>Program font</b>: the <i>Family</i> and the <i>Size</i> (7–24 pt) of the texts of every window of the program —
menus, tool bars, panels, dialogs, this manual's lists — each <i>The system's</i> unless unticked; the sample line shows
it.  It changes at once, for the open windows too.  The axes, numbers and titles of plots keep their own fonts, set in
<i>Image drawn settings</i> and <i>Curve drawn settings</i> ([[display.image-style]], [[display.curve-style]]).</li>
</ul>
<h3>File Types</h3>
<p>The supported file types the program <b>ignores</b> — at first only the JPEG pictures (<code>*.jpg</code>,
<code>*.jpeg</code>), often saved next to the data.  Tick a type to ignore it:</p>
<ul>
<li>the [[files.browser|Data Browser]] does not list it (only its File Type <i>All Files (*.*)</i> does), and its
format leaves the File Type list when none of its types is left;</li>
<li><m>File ▸ Open</m> leaves it out of the supported files (choose <i>All files</i> to see it);</li>
<li>the background scanner (Preview Cache, below) draws no preview of it;</li>
<li>a routine reading <i>every file of a folder</i> skips it, unless its mask names the type (e.g. <code>*.jpg</code>)
— the Files block says how many files it left out ([[programming.run]]).</li>
</ul>
<p>A file of an ignored type still <b>opens when chosen on its own</b>.  <i>Read as</i> gives the formats of each type:
ignoring <code>*.dat</code> leaves out all of them (spectra, images, text data…).  <i>Search</i> finds a type or a
format; <i>JPEG only (default)</i>, <i>Pictures</i> (<code>*.bmp</code>, <code>*.gif</code>, <code>*.jpeg</code>,
<code>*.jpg</code>, <code>*.png</code>, <code>*.webp</code> — the pictures read only as pictures; TIFF files may be
data) and <i>None</i> tick those at once.</p>
<h3>Image &amp; Movie</h3>
<ul>
<li><b>Interpolation</b> of maps on screen and in copies: <i>None</i> (sharp data points), <i>Linear</i> (default),
<i>Spline</i> (cubic).  A map drawn smaller than its data is always averaged down to the screen's pixels, so a fine
atomic lattice shows no false stripes (moiré).</li>
<li><b>Show scalebar by default</b>.</li>
<li><b>Palette folder</b>: the one folder all the colour maps come from (<i>Default</i>: the program's own
<code>palettes</code> folder; another program's palette folder works too) and <b>Default palette</b>: the colour map
of new windows.</li>
<li><b>Relative Z value</b> with <b>Auto Z-Scale</b>: images shown relative to their minimum (default), centre or
maximum — <i>Auto</i>: topography only, <i>Always</i>, <i>Never</i>.  The processing bar says "relative Z (minimum =
0)"; copies and data files are as shown, while SPM processed data keep the measured values.</li>
<li><b>Palette range</b> of grid maps and movies: <i>Fit to frame</i> — each bias (frame) its own range (default);
<i>Fit to movie</i> — one range for all, so the contrast stays when the bias changes.</li>
<li><b>Action when opening Multiple Image files</b>: one window with a channel box (default), one window per image, or
ask.</li>
</ul>
<h3>Profile Settings</h3>
<p>The width and colours of profile lines (active and default), the <b>influence radius</b> (each point of a profile
takes the maximum, minimum or average of the pixels within the radius) and <i>Show selected points</i>, <i>Autotile
for multiple profiles</i> — see [[process.profile]].</p>
<h3>Preview Cache</h3>
<p>The previews of the [[files.browser|Data Browser]], kept on disk and drawn in the background.</p>
<ul>
<li><b>Keep the Data Browser's previews on disk</b> (off at first: tick it to use it): each preview drawn is saved in
the <b>Cache
folder</b>, so a folder seen before shows at once, also after a restart.  A preview is used again only for the same
file as it was (a file changed since: drawn again), the same preview options (Plane, Flatten…), size, palette and curve colours.  The
folder is by default the user's local cache folder — on the computer, not synchronised; <i>Browse</i> chooses another,
<i>Default</i> goes back, <i>Open</i> shows it.  Nothing in it is needed: deleting it only means drawing the previews
again.</li>
<li><b>Largest size</b>: beyond it, the previews used longest ago are removed.  The line below counts the previews
kept; <b>Refresh</b> counts again, <b>Clean</b> removes the previews of files that are gone or changed since, <b>Re-render
all</b> removes every preview (asked first) — they are drawn again when shown.</li>
<li><b>Background scanner</b>: <i>Draw the previews of the watched folders in the background</i> — add the folders with
<b>Add…</b> (with their subfolders if <i>Include subfolders</i>).  The program goes through them at the lowest priority,
one file at a time with a <b>pause between two files</b>, in the <b>order</b> chosen (newest files first, oldest first, by
name), with the browser's preview options and size and the default palette; then it <b>looks again</b> for new or changed
files after the time chosen.  Files that OneDrive (or another cloud folder) keeps only online are left out — reading one
would download it — unless <i>Leave out files kept only online</i> is unticked.  The line at the bottom says what it is
doing.</li>
</ul>
<tip>Point the scanner at the folder where the microscope saves its files: by the time you open the Data Browser, the
day's previews are ready.</tip>
""",
             where=("File ▸ Settings",),
             code=("yispm/gui/representation.py", "yispm/gui/preview_cache.py")),
    ])
