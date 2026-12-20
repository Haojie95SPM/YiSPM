# YiSPM changelog

Every change to the program is written here as it is made — by each author, on their own computer (with Claude Code,
by its rules in `.claude/CLAUDE.md`): one short line per change under "Unreleased", in its group, saying what users
will notice.  At a release the "Unreleased" lines go into the README's "What's new" section and the GitHub release
notes, then under the new version's heading.

## Unreleased

### Added

- *Window ▸ Open Data Book*: **data books** ("Data book 1", 2…) — columns of numbers on sheets, typed, pasted from a
  spreadsheet (a first line "Bias (mV)" fills the long name and units) or computed by formulas of the other columns
  (F(x)= row or *Set Column Values*: `A*2 + 1`, `deriv(B, A)`, `diff(A)`, `mean(A)`…, computed again when they change);
  each column an X, Y, error or label column with its long name, units and comments; sheets added, renamed, duplicated
  as tabs (+ right after the last one); the lines between the cells, the column headers and the row numbers all alike,
  dark and one pixel wide.  The new *Data book* tool bar's **XY plot** opens the Y columns selected (each against its X
  column, the values in SI units, every curve shown) as a window of curves where every curve tool works; *Choose Columns
  to Plot* picks the kind of plot, X, Y and rows.  Data books are saved with the sessions, and *Settings ▸ Ask before
  discarding* asks before closing one that holds values.
- *Data book* tool bar: **Scatter**, **Line + Symbol** and **Column** plots, and **error bars** — a Y error column
  right of a Y column gives its ± errors (also *Curve drawn settings ▸ Error bars ▸ ± its own errors*).
- *Data book* tool bar: **Undo** / **Redo** (its first buttons; Ctrl+Z / Ctrl+Y) of every change to a book — values
  typed or pasted, formulas, columns, rows, sheets, imports.
- *Data book* tool bar: **Statistics on Columns** (a new sheet: N, missing, mean, SD, SE, minimum, median, maximum,
  range, sum of each column selected) and **Statistics on Rows** (columns of mean, SD as error bars, SE, minimum,
  maximum and N of each row, as formulas that follow the values: `rowmean(B, C)`…).
- *Data book* tool bar: **Import Text Files** (CSV, tab-, semicolon- or space-separated files, a sheet each, with the
  names and units of their columns) and **Export Sheet as Text** (CSV or tab-separated), right after Undo and Redo —
  then Sort, the statistics and the look of the cells; the plots are the tool bar's last tools.
- *Curve* tool bar: **Send to Data Book** — the curves of a graph, as plotted, into a new sheet of a data book (X and
  Y columns with their names and units).
- *Data book* tool bar: **Double-Y** (the first Y column on the left axis, the others on a second axis), **Waterfall**
  (each curve moved right and up from the one before; with **Y** or **Z colour mapping**: coloured along its values,
  or one palette colour per curve) and **Stacked Lines by Y Offsets** (moved up without overlapping) — also in
  right-click ▸ *Plot* and *Choose Columns to Plot*.
- *Data book* tool bar: plots in **panels** — **Vertical 2 Panel**, **Horizontal 2 Panel**, **4 Panel**, **9 Panel** and
  **Stack** (rows and columns chosen; one column of panels can share its X axis, without gaps).  A click chooses a
  panel for the curve tools; *Edit ▸ Copy* and *File ▸ Save As* take the panels together (pictures, SVG, PDF, EMF).
- *Data book* tool bar: **histograms** of the columns selected — Histogram, Histogram + Rug, Histogram + Probabilities
  (cumulative %), Multi-Panel Histogram, Distribution (with the normal curve), Distribution + Rug, Histogram with Labels,
  Stacked Histograms and Population Pyramid; round bins shared by the columns.
- *Data book* tool bar: **Merge Cells** (Ctrl+R; again on merged cells: split), **Borders** (every line at first; Clear
  Borders, left, top, right, bottom, frame, inside, all horizontal or vertical lines — All Borders on the button),
  **Fill Colour** (the colour chosen last, pale presets, any colour, No Fill) and **Sort** (the worksheet by the column
  selected, each column alone, the rows selected, or Custom Sort by up to three columns; ascending or descending) — also
  in the right-click menu; kept with the book and undone with Ctrl+Z.
- *Curve drawn settings*: each curve's own plot type (*Curves ▸ Drawn as*: line, symbols, bars, horizontal bars or a
  rug of ticks), its values written at its points (*Write its values*), the **width of the bars** (*General settings*)
  and an axis numbered **without sign** (*Notation*).
- *Process ▸ Profile*: the arrow keys move the line just drawn (or clicked, dragged) by one pixel of the image, ten
  with Shift, to place it precisely — or only one of its points, after clicking that point (its square grows); a click
  elsewhere on the map gives the arrow keys back to the map (e.g. a grid's spectrum point).

### Changed

- *Image tool bar*: the Top view / 3D view button reads **2D** and **3D** (capitals).
- *Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges (Beta)*: marked Beta in the menu (and in the manual):
  the tool is not yet finished nor fully tested — check the outlines it draws.

### Fixed

- *Curve drawn settings ▸ Show bars* (and a data book's *Column plot*): the graph shows the bars whole and from zero
  (the first and last bars were cut in half, and bars of values far from zero cut at the bottom); the legend shows
  their colour, and a click on it hides them.
- *Curve drawn settings*: a second Y axis whose curves have different names but one unit is numbered in that unit
  (e.g. nS), no longer in plain numbers.
- *Process ▸ Profile*: a click on a profile line after a text on the image was chosen chooses the line — Delete then
  removes the profile, no longer the text.
- Nanoscan XML files (`.xml`): files holding a series of sweeps (several lines measured against two axes) open as
  curves, one per line named after its value (they opened as an image); a sweep whose start equals its stop is drawn
  against the point number; the instrument settings are listed one by one with their units (each group showed one
  meaningless value).

### Removed

## 1.1 — 2026-12-15

### Added

- **YiSPM for macOS**: the application YiSPM.app, ready to run on Macs with Apple silicon or Intel without installing
  Python — a disk image for each, attached to every release on GitHub (open it, drag YiSPM into Applications); files
  open with it from the Finder (*Open With ▸ YiSPM*), and *Help ▸ Feedback and Bug Reports* says which version you run.
- *Data browser ▸ Find*: the marks (crosses, lines, boxes) of the files selected in the list or by clicking their
  previews turn magenta, so you see at once where the chosen spectrum, line or grid was measured.
- *Process ▸ 2D FFT*: **Snap lattice** in the *Filter* list — draw around two or three Bragg peaks: each is circled
  in a colour of its own with its period in real space (λ), and a right-click makes the lattice of these peaks (type,
  constants and rotation measured, placed on the atoms) over the image, with the rows of atoms of each peak drawn in
  that peak's colour; its *Create Window* opens the image with this lattice and its rows, to move in
  *Process ▸ Lattice*, where *Bragg rows* shows or hides them and lists each colour's λ (explained in the manual's
  2D FFT and Lattice pages). **Thanks to Ulysse Chazarin for the Suggestion**
- *Process ▸ Localize Acquisition* of a line spectroscopy: an "x" in the colour of the spectrum cut's cursor marks
  where that spectrum was measured, on the line drawn on the image and on the profile along it, and follows the
  cursor as you drag it in the line window (*Multiple spectrum cuts*: one per cut, each in its colour).
- *Process ▸ Centred Zoom* (its own button, right of Zoom): type the size of the area along X and Y (a rectangle) and
  its centre — the image's, typed, clicked on the image, or drag the dashed area on the image while the window is
  open —, symmetric or with its own reach on each side (−X, +X, −Y, +Y; drag a side or a corner of the area on the
  image, Shift: both sides of that axis); the area is shown on the image as you set it and opens in a new window (OK,
  or Apply to make several).  On images, movies, grid, QPI and gate imaging maps, line, gate dependent STS and
  dispersion maps.
- *Process ▸ Polygon Zoom* (in the list of the Centred Zoom button): the part of an image inside a circle, an ellipse, a rectangle,
  a regular polygon (3–24 sides) or a star, with its centre, size, sides and rotation typed or the shape dragged and
  resized on the image; it opens in a new window with the pixels outside left blank (or zero, or the mean inside).
  On images, movies, grid, QPI and gate imaging maps.
- *Process ▸ Centred Zoom*: **Keep square** (a check box under the sizes, off at first) — the size along Y follows the
  size along X and back, whether typed or dragged on the image (a corner: the opposite corner stays), and the new image
  has as many pixels along each (e.g. 126 × 126 px); untick it to set X and Y freely.  On images, movies, grid, QPI
  and gate imaging maps.
- *Image drawn settings* ▸ *Colours*: **Background** — the colour around and behind a map (its margins, axes and
  colour bar), e.g. dark for slides or a dark screen; the lines, numbers and titles left on *Auto* turn light on a dark
  background.  Kept with the map, in *Set as default for new maps*, saved looks and picture copies; *Journal style*
  sets it white.
- **Dark graphs and maps with the dark theme**: graphs, maps and their colour bars turn dark grey with light axes,
  numbers and titles when the theme is dark, and back with the light one — while their copies and saved pictures stay
  white for papers.  *View ▸ Theme ▸ Graph Colours* chooses the background, axis lines and ticks, numbers, titles and
  grid colours for the light and for the dark theme, and whether graphs follow the dark theme and copies stay light.
- *File ▸ Open* and the data browser read **AFMWorkshop** files: force-distance curves (`.csv`: extend and retract,
  deflection or force, where each was measured; the spring constant and deflection sensitivity written in the file go
  to *Advanced process ▸ Nanomechanical analysis*), force maps (a `.zip` archive of the map's curve files opens as a
  grid window, the curves placed by their positions) and images saved as text (`.wsf`, experimental).
- *File ▸ Open* and the data browser read **Omicron flat files** exported by Vernissage (`*_flat`, experimental):
  images (up and down, forward and backward), curves at their places and grid spectroscopy, with the image of the same
  scan as its topography.
- *File ▸ Open*: **Omicron MATRIX grid spectroscopy** — spectra measured during a scan (a `….I(V)_mtrx` file holding
  many curves) open as a grid window, at every pixel or every n-th, with the scan's image as topography, instead of as
  one long curve.
- *File ▸ Open* and the data browser read **Nanosurf Studio** files (`.nhf`, experimental): images (forward and
  backward; a stopped scan's missing lines left empty), force curves and force maps, with the probe's spring constant
  and deflection sensitivity passed to *Advanced process ▸ Nanomechanical analysis*.
- *File ▸ Open* and the data browser read **Asylum Research force maps** (`.ardf`): every curve of the map — approach
  and retract on a common Z axis, the force from the spring constant — in a grid window, each curve at the place it was
  measured; the maps made of them (height, adhesion…) as an image window and as the grid's topography; each point's
  measured X, Y and time.
- *View ▸ Grid Workspace*: **On** arranges the open windows in a grid of panels, side by side, each fixed in its
  panel (drag a window's title bar onto another panel to swap them; a window opened later fills an empty panel or is
  stacked with tabs, beside the window used last); **Off** puts every window back where it was.  **Edit...** draws the
  grid over the workspace: drag the lines between panels to resize them and windows' names from panel to panel;
  split, merge or remove panels (also with the Delete key — on a Mac, delete), choose the rows and columns or a
  ready-made layout (OK / Cancel).  **Show only the data plots** (a tick in the menu and in Edit) makes each window show
  its data alone, filling its panel — the image, the graph of curves, the map of a grid, line or QPI window, without
  controls, side panels, spectra or cuts — to compare the data themselves.  The grid is kept for the next start and in
  saved sessions.
- *Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges* (new): outline the 2D materials of a van der Waals
  stack (graphene, hBN, graphite…) on its optical picture.  Tick AFM images of the workspace (topography, phase,
  amplitude…) and open the optical picture of the whole device: the AFM frames are found on it at once by their edges
  — every angle and size, the scans of one session sharing the angle, each at its own place — and their true sizes
  give the picture's calibration (nothing to type; remembered for the next pictures of that camera).  *Next match*,
  dragging or point pairs correct the placement if needed; the gold contacts can be left out.  Click each material on
  an AFM image (and on the picture where the AFM images do not reach) to outline it;
  style each line (colour, width, solid, dashed, dotted…), show a legend, adjust the points by hand (Undo), and
  *Create window* opens the picture with its outlines — kept with the window, copied and saved with it, edited there
  with *Outlines...*.

### Changed

- *Advanced process*: *Synthetic image* and *Color palette generator* are now in *Advanced process ▸
  Miscellaneous* (with *vdW heterostructures edges*): the tools that are not SPM processing, apart from it.
- *Help ▸ Supported File Formats*: one row per software, each of its formats on a line of that row; the Park Systems
  force curve maps (`.ps-ppt`) and the Nanosurf EZD and PLT files are now lines of their software's row instead of
  extensions listed under the table.
- *File ▸ Open*: Nanosurf EZD files (`.ezd`) are read like the `.nid` files (the same image orientation and scaling,
  spectroscopy too); Nanosurf PLT text images (`.plt`) take their scan direction (forward / backward) from the file.
- *Curve drawn settings*: the colours of background, frame, titles, grid and numbers (and of texts and arrows) are on
  *Auto* at first — the program's, light or dark with the theme — each with an *Auto* button; *Default colours* puts
  them all on Auto again.  Looks saved before with the program's black on white are read as Auto.
- *Create movie from images*: a tidier window — three columns from left to right (the current frame with Select, Add
  to movie and Multiple add; the last frame added with the number of frames and Remove; the movie preview with its
  delay — its label never cut), the movie file and its full path under them, OK and Cancel at the bottom.
- *Process ▸ Plane ▸ Local plane*, *Fit 2nd (local)* and *Polynomial fit (local)*: the image comes forward and the
  mouse pointer goes onto it when the tool starts, ready to draw the areas, as with Zoom and Profile.
- The first time the program starts on a computer, *View ▸ Full image toolbar* is ticked and *View ▸ Theme* is
  *Light*; both are then kept as you choose them.
- *Process ▸ Measure Data*: the bottom line gives the most wanted values first — distance, angle (or the slope),
  ΔX, ΔY, ΔZ, then P1 and P2 — more closely spaced and without the "Measure:" prefix.

### Fixed

- *Image drawn settings ▸ Image size*: the image gets exactly the size typed — on macOS it could be drawn up to a
  pixel smaller.
- *Help ▸ User manual* (macOS): the pages listing every menu item and tool show their ⌘ keyboard shortcuts (they were
  left out).
- *File ▸ Data Browser*: in a small main window too, a new browser opens a little lower and to the right of the last
  one (it covered it exactly).

## 1.0 — 2026-12-10

First public release.

<!-- Last checked by Claude Code: 2026-12-16 (version 1.1: every program change since 1.0 has its line above — the
     three fixes of the first test runs on macOS put in 1.1 at the author's wish, Unreleased empty again; since then
     the tests only, made to pass on Windows and macOS alike: nothing users see) -->
