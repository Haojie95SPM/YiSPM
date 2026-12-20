# YiSPM — developer guide

How YiSPM works, window by window and tool by tool, how its code is organised, and the rules to keep when changing
it: for everyone who changes the program, and read by Claude Code before each change.  The program itself is
presented in the [README](../README.md) (overview, citation, how it was made), and every tool is explained for
its users in the built-in user manual (*Help ▸ User manual*, F1).

## Running

From the project folder (the one holding `main.py`):

```
pip install -r requirements.txt
python main.py
```

(`h5py`, among the requirements, opens HDF5 files: the UDS data files `.uds`, `.apws`, `.scplot`.)

**Windows, macOS and Linux.** The program runs from its source code on the three systems (**Python 3.10 or
newer**; it is tested with Python 3.14 — `main.py` says so and stops on an older Python):

* **Windows**: as above (`py main.py` with the Python launcher).
* **macOS** (Python from python.org or Homebrew), in a virtual environment:

  ```
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  python main.py
  ```

* **Linux**: the same as on macOS.  Qt needs a few system libraries that minimal installations may lack — on
  Debian and Ubuntu: `sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1` (other distributions:
  the same libraries under their own names; Qt's message "Could not load the Qt platform plugin" names the one
  missing).  On a Wayland desktop the desktop places the windows itself (a dialog opens where it chooses, not next
  to the graph); `QT_QPA_PLATFORM=xcb python main.py` runs the program through X11 instead.

What differs between the systems (`yispm/gui/portable.py`):

* *Copy Enhanced Metafile* is *Copy Vector Graphics* outside Windows: the vector copies are PDF on macOS (Keynote,
  Pages, PowerPoint, Word and drawing programs paste them as vector graphics) and SVG on Linux (Enhanced Metafiles
  exist only on Windows), and *Copy* puts the plot's numbers on the clipboard as a spreadsheet only on Windows
  (elsewhere: *Copy Data Matrix*).  Saving as EMF is offered on Windows only.
* macOS: the menu bar names the program *YiSPM* (not *Python*, the Python it runs with).  The keys are named as a
  Mac keyboard shows them (⌘ for Ctrl, ⌥ for Alt); the key marked *delete* (⌫)
  removes a profile, a mark or a text; ⌘, opens *File ▸ Settings*; ⌘R refreshes the data browser's file list;
  every menu item stays in its menu (*File ▸ Settings*, *File ▸ Exit* and *Help ▸ About* too, where the manual says
  they are; ⌘Q quits).  The texts of graphs and maps have the same size as on Windows (9 pt numbers are 9 pt in the
  pictures copied and saved).
* The data browser lists, besides `/`, the home folder and the drives mounted (`/Volumes` on macOS; `/media`,
  `/run/media`, `/mnt` and the desktop's network places on Linux).
* *View ▸ Theme* Light and Dark: where a Linux desktop does not let the program choose, the windows get the colours
  of the Light or Dark preset of *Custom design*.  On macOS a custom design colours the windows, but Apple's own
  buttons and lists keep their look.
* Arial and Times New Roman are not on every Linux computer: a font of the same kind is drawn in their place
  (Liberation Sans and Liberation Serif, when installed, have the same letter widths), and the drawn settings of
  graphs and maps say which one.
* The 3D view draws on the graphics card with OpenGL 3.3 (macOS: its core profile); without it, the processor draws.
* *Export Video* offers MP4 only where Qt has an H.264 encoder (some Linux installations have none: GIF and AVI are
  always there).

**Without Python (Windows).** Download `YiSPM.exe` from Zenodo
([https://doi.org/10.5281/zenodo.24692245](https://doi.org/10.5281/zenodo.24692245)) and double-click it: Python, the
libraries, the program, its logo, its colour maps and its licence texts are in that one file (it unpacks itself at
each start, which takes a few seconds).  The colour maps it saves go to the `palettes` folder next to it when there is
one, else to `%APPDATA%\YiSPM\palettes` (filled with the program's own colour maps at the first start;
`yispm.gui.palettes.program_palette_folder`).  Run from its source code, the program keeps its own `palettes` folder
(in a copy of the repository, the palettes you save there appear as new files); when that folder cannot be written,
it uses the `palettes` folder in the user's application data, as the `.exe` does.

**Without Python (macOS).** Each release on GitHub ([Releases](https://github.com/Haojie95SPM/YiSPM/releases)) has
the application `YiSPM.app` in a disk image: `YiSPM-x.y-macOS-arm64.dmg` for Macs with Apple silicon (M1 and later),
`YiSPM-x.y-macOS-x86_64.dmg` for Intel Macs.  Open the disk image and drag YiSPM onto the Applications folder next to
it.  Unless the release was signed with an Apple Developer ID and notarized, macOS refuses it the first time ("Apple
could not verify…"): open *System Settings ▸ Privacy & Security* and click *Open Anyway* under the message about
YiSPM (once; or in the Terminal: `xattr -dr com.apple.quarantine /Applications/YiSPM.app`).  The application starts
at once (nothing to unpack); its colour maps go to `~/Library/Application Support/YiSPM/palettes`, never into the
application (which is signed: changing it would break its signature).  *Open With ▸ YiSPM* in the Finder opens files
in it.

**Opening files.** Besides *File ▸ Open* and the data browser, files can be **dragged onto the program's window**
(several at once; a folder dragged there is shown in the data browser), **opened with the program** from the file
manager (*Open with ▸ YiSPM*, or a double click on a file of a type associated with `YiSPM.exe`), or named on the
command line: `python main.py file1.sxm file2.dat` (also sessions, `.yidata` files and folders).  They open once the
welcome window is accepted.  **One program for all**: a file opened with the program while it runs opens in the
program already running — the new copy started for it hands the file over and closes at once — so several files
opened together open in one window (`yispm/gui/launch.py`); a copy started without files is a program of its own.
On macOS the files a packaged program receives from the Finder open the same way.

Reading data without the GUI (e.g. in a notebook or script):

```python
from yispm.io import load_file

for dataset in load_file("path/to/SI1CIT01.CIT"):
    print(dataset.summary())
    for channel in dataset.channels:
        print(channel.label, channel.unit, channel.data.shape)
```

## Using the program

* **Help ▸ User manual** (F1): the manual inside the program — a window of its own (beside or behind the main
  window; one at a time, closed with the program) with an **index** of chapters and pages on the left, a **search**
  (Ctrl+F: the pages holding every word typed, the words highlighted on the page), and the page on the right; Back /
  Forward, Previous / Next page (read it as a book), A− / A+ (text size); its place, text size and the page read last
  are remembered.  Chapters: Welcome, Getting started (the main window, three worked examples — an image, a
  spectrum, a grid — the key ideas, mouse and keyboard), Files and data, Data windows, Display and figures, Image
  processing, Image analysis, Curves and spectroscopy, Movies, Advanced process, Reference.  Each tool's page says
  where to find it (its menu items with the **icons of the tool bar buttons and the shortcuts** of the running
  program), what it does and how to use it, **how it works** (the method, the formulas), examples (some with
  pictures made by the program's own processing functions on synthetic data: plane, fit 2nd, flatten, equalize,
  derivative, smooth, median, 2D FFT, gap and Kondo models), tips, notes and where it is in the code.  *Reference ▸
  All menu items* and *Reference ▸ The tool bars* are made from the running program (every item / button with its
  icon, shortcut, description and page).
* **Help ▸ Feedback and Bug Reports**: suggestions, questions and bug reports to the author, made easy — a window that
  asks what kind of message it is and what helps most, then opens the user's email program with the message ready
  (addressed to the author, an outline to fill in, the program's version and system details, and the error messages
  of files that could not be opened); *Copy Message* for web mail; the public GitHub Issues page as an alternative.
  The same invitation is in *Help ▸ About*, the welcome window, the message of files that could not be opened and
  the manual (*Reference ▸ Suggestions, questions and bug reports*).
* **Welcome window** (each start): the main window opens with its workspace empty and, in its middle, a large window
  welcoming the user — the program, the WSxM software that inspired it, how to cite both (with the DOIs), the
  GitHub repository and the invitation to send suggestions and bug reports.  **I accept** opens the program as usual (a data browser, the background work of the Preview
  Cache); **I decline** (or closing the window; Esc does nothing) closes the program.  The citation request then stays
  as a **watermark** at the bottom left of the workspace (under the windows), black or white — whichever contrasts
  more with the workspace's colour, or with the mean colour of its picture there (then on a faint plate of that
  colour).
* **Data Browser** (opens at start, once the welcome window is accepted, or `File ▸ Data Browser`, Ctrl+B):
  choose a folder in the tree; the files of the selected type appear in the
  list (`File Type`, `File Mask` filter them; the mask applies on Enter —
  user's wish: the field turns yellow as soon as its text differs from the
  mask in use, `ImageBrowser.apply_mask`).  **Several browsers** can be
  open at once: each click on Data Browser opens one more (starting in the
  folder browsed last), so that data of different folders can be loaded
  without changing folder back and forth.  The title bar starts with the
  folder's name (*Data Browser - Nanonis (C:\…\Nanonis)*), and the tree shows
  the chosen folder (it follows it while the folder tree is still being read,
  until you scroll or click it).  The folders are read in the background, each
  folder on its own, and the drives are listed without being read: a mapped
  network drive that cannot be reached (e.g. the university's share, from home)
  only delays itself when it is opened (it used to keep the whole tree empty for
  minutes).  New or removed folders appear with **F5** (which also refreshes the
  file list; the open folders stay open).  Selected files and folders are
  highlighted in blue.  The file list opens **sorted by date, the oldest first**
  (the order of the measurements; files saved at the same time by name), and
  sorts by any column (click its header, *Format* too).  It copes with very large
  folders: 100 000 files list in about a second and sort in half a second.  Long folder names and the list columns can be reached
  with the horizontal scroll bars; they move only when you drag them (clicking
  an item never shifts the view sideways).
  * **Show** fills the preview area:
    * nothing selected: all listed files;
    * one file selected: that file and all the files after it in the list order;
    * several files selected: only those files.

    Previews are **read as you move through the list**, in the background (up to 3
    files at a time): the tiles on screen first, then the next two screens in the
    direction you scroll and the screen behind.  Scrolling elsewhere (wheel, scroll
    bar) reads the files there once you stop; the files flown past are not read.
    The previews already drawn are kept (up to 256 MB), so scrolling back shows them
    at once.  Only the tiles on screen are drawn, so a folder of 100 000 files (or
    a million) opens and scrolls as quickly as one of ten.  The status line says
    which files are in view and how many of their previews are ready.  **Stop**
    stops reading files (until *Show*, or a change of the options or of the size).
    **Include subfolders** lists the files of the folder and of all its subfolders (each
    named by its path below the folder); **Favourites** keeps your root folders (+ adds the
    folder shown, − removes one; choose one to go there).
    The previews can also be **kept on disk** (`File ▸ Settings ▸
    Preview Cache`, unticked at first): a folder seen before shows at once, also after a restart (a
    file changed since, other options, another palette or other curve colours: drawn again); a largest
    size (the previews used longest ago removed beyond it), *Clean* (previews of
    files gone or changed) and *Re-render all*.  A **background scanner** can draw
    the previews of chosen folders (and subfolders) before they are opened — at the
    lowest priority, one file at a time with a pause between two, newest files
    first (or oldest, or by name), looking again for new files after a while;
    files a cloud folder keeps only online are left out (OneDrive and other cloud folders on Windows, iCloud Drive
    and the other cloud folders of macOS; Linux has no such mark).
    Curves, line spectroscopies and grids are drawn **inside their axes** (user's
    wish, as another SPM program's browser): each axis' name and unit (the Y one
    turned), the numbers at its ends with a fitting prefix; a line: distance against
    the sweep, a grid: X and Y over its frame; previews under 100 px without axes
    (`thumbnails.Axes`, `preview_cache.CACHE_FORMAT` 2: previews kept on disk drawn
    again).  Images show the first channel
    with contrast, grids their topography (or a map), spectra their curve:
    **the dI/dV curve when it was measured** (a lock-in output: Createc *Lock-in X*,
    Nanonis *LI Demod 1 X*..., forward and backward), not the first column of the
    file; without one (or a lock-in left flat) the current, else the first channel
    with contrast.  Line spectroscopies show their dI/dV map the same way (as their
    window opens).  The caption says which, e.g. *Lock-in X vs Bias*.
    The previews have the **colours of the windows the files open in**: the default
    palette (Default unless another is chosen) over the lowest to the highest value of
    an image; grid and line maps leave out
    their most extreme values, as their windows do.
    *Plane*, *Flatten*, *Equalize*, *Derivative* and *Reverse* apply to the
    image previews and redraw them when changed:
    *Flatten* subtracts the parabola fitted to each scan line, *Equalize* is the
    **default equalize** of the Equalize window — the heights clipped to their mean
    ± 2.25 standard deviations (within the lowest and highest height), still in
    their unit — and the colours then span the processed image from its lowest to
    its highest value.  Under each image preview: the file
    name, its size and the **sample bias** it was recorded at, written briefly
    ("1 V", "0.8 V", "0.01 V").  The tooltip of a preview gives the format, size,
    bias, set point and date.  Note: previewing files that OneDrive keeps only
    online downloads them.
  * **Preview size**: the four grid buttons of the tool bar (or `View ▸
    Preview Size`) show the previews Small (64 px), Medium (128 px), Large
    (256 px, at start) or Extra large (512 px), in every open browser.
    The previews are rescaled at once and then redrawn sharply in the background.
  * **Load** (or double-click / Enter) opens the selected files in the workspace.
    Createc line-spectroscopy files of the same line (`A….L0001.VERT`,
    `A….L0002.VERT`, ...) selected together are combined into **one line
    spectroscopy** (one file alone opens as a spectrum; right-click ▸ *Load as
    separate spectra* opens them one by one).
  * **Stop** stops reading previews.
  * **Find** (below *Reverse*) marks on the image previews **where the spectroscopy
    data shown were measured**: a cyan cross for a curve, the line of a line
    spectroscopy, the box of a grid spectroscopy (as *Localize acquisition* draws
    them; Find is only for the previews: it does not change Localize acquisition).
    Each is drawn **once, on the nearest image that shows all of it**: the image its
    file names (Createc `LinkFilename`, the topography of a `.specgrid`), else the
    image measured last before it (the scan the tip was placed on), else the first
    one after it; of the files of one scan (WSxM: a file per channel) the
    topography, else the current.  Times come from the files (Nanonis, WSxM...
    dates, Createc file names), else from when the files were saved.  Data that no
    image shows (their image was not saved, or is not among the files shown) are
    left out, as are WSxM curves (their place is given only from the centre of a
    scan frame the file does not give) and movies.  Several data measured at the
    same place of an image are one mark; all the files are listed in the tooltip
    of the image.  The marks of the **files selected** in the list (or by clicking
    their previews) are drawn in **magenta**, over the cyan ones (a mark of several
    files: when one of them is selected; `preview.MARK_SELECTED`, `Mark.sources`).
    Every file shown is read for it, in the background (2 at a time,
    beside the previews; OneDrive downloads the files kept online only); the status
    line counts the files read and the data found, and the marks appear as the
    files are read.  *Stop* also stops it.
  * Right-click ▸ *Load as line spectroscopy* combines other single spectra
    (e.g. Nanonis `.dat` files) into one line spectroscopy.
  * Right-click ▸ *Refresh File List* (or F5) lists the folder again, e.g. to
    see data saved since the folder was opened; the selection and scroll
    position are kept and the status line counts the new files.
* **Window menu**: *Open Data Book...* first (see **Data books** below), then *Cascade* (overlapping, every title bar
  visible), *Tile Horizontally* (one above the other, each the full width)
  and *Tile Vertically* (side by side, each the full height).  With many
  windows the tiles make a grid, as in Windows: 4 windows 2 × 2, 6 in 3 strips
  of 2, an uneven number with one window more in the last strips (5 → 1, 2, 2
  — rows for Horizontally, columns for Vertically).  Minimized windows stay
  minimized, a maximized one is tiled too.  Then *Close active window*,
  *Close all data windows* (the data browsers stay; the data books close too) and the list of windows.
* **Data books** (user's wish: the basis of worksheets, to grow over time; `core/databook.py`,
  `processing/book_formulas.py`, `processing/book_statistics.py`, `gui/data_book.py`): `Window ▸ Open Data Book...` opens a
  new book, "Data book 1", 2… (`MainWindow._new_book_name`: one more than the last opened, never an open book's name).
  *The book* (`DataBook`, no Qt): sheets (`Sheet`: columns and the rows shown, `DEFAULT_ROWS` at first), each column
  (`Column`) a short name (A … Z, AA…: unique in its sheet, the names formulas use; a new column takes the first free
  one), a role in plots (`DESIGNATIONS`: X, Y, Z, X error, Y error, Label, Disregard — "A(X)" in its header), long
  name, units, comments, formula and cells — each a float, a text or None (empty), none kept after the last value.
  Cells typed or pasted are read by `parse_cell` (also a decimal comma, "1,5"; "nan" is empty), shown with 10
  significant digits, edited and copied with every digit (`cell_text`).  Kept as JSON text (`to_text`, `FORMAT`,
  `FORMAT_VERSION`: a book of a newer version refused).  *The window* (`DataBookWindow`, not a `DataWindow`: the SPM
  tools, Save As, Batch Export leave it alone): a `SheetView` (QTableView) per sheet in a stack, the sheets as tabs
  below it (`language.KEEP`: their names are data; + adds one; right click: add, duplicate, rename, delete — never the
  last; tabs movable).  The model (`SheetModel`) shows the rows *Long Name*, *Units*, *Comments*, *F(x)=* (`HEADERS`,
  tinted from the palette's base, so in both themes) above the values.  Every line of the table is alike (user's
  wish: one pixel of one colour, `grid_colour` — `GRID_SHADE` of the text colour on the base, darker than the style's,
  in both themes): the lines between the cells drawn by the view itself (`SheetView.paintEvent`, Qt's grid off), the
  column headers and row numbers by `SheetHeader.paintSection` (the base colour, the names of the rows above the values
  tinted as their cells, bold where a cell is selected, a line right of and below each section and the outer one),
  the corner by `SheetCorner` (placed over Qt's in `updateGeometries`), the style's frame off; the cells' background
  fills the whole cell (`CellDelegate`: the style drew it a little inside, a light seam beside each line).  The tab bar
  of the sheets (`SheetTabs`) draws no base (`setDrawBase(False)`: the Windows 11 style drew an empty white box beside a
  single tab, user's report) and is as wide as its tabs, + right after them (its `minimumSizeHint` one tab wide: a
  layout never gives a widget less than its minimum hint, which kept the room of the scroll buttons; they show only
  when the sheets do not fit).  It keeps its own counts of rows and columns and
  tells the view of rows and columns added or taken away (`begin…`/`end…`: never a reset during an edit, which would
  delete the open editor).  A value typed in the last row adds a row below it; a value typed in a computed column takes
  its formula away.  Keys (the view accepts their `ShortcutOverride` while not editing, so that the main window's Copy,
  Paste, Delete and F2 Rename Window wait): Ctrl+C copies the cells selected as tab-separated text (whole columns: a
  first line of their names, "Bias (mV)"), Ctrl+X cuts, Ctrl+V pastes from the current cell (more rows and columns as
  needed; at the first row, a line of names above numbers — `split_header` — fills the long names and units,
  `header_parts`), Delete / Backspace clear, Enter goes down (also after an edit: `closeEditor`), F2 edits.  Rows as
  high as a line of text (`ROW_PADDING`), no word wrap.  **Undo / Redo** (Ctrl+Z / Ctrl+Y in the table, the tool
  bar, `Process ▸ Undo Last Process` while a book is active): `checkpoint(what)` keeps a copy of the sheets (`Sheet.copy`:
  the cells' lists copied — numbers and texts need no deeper copy) before every change — a cell typed (not when its
  value stays the same), a paste, clear, formula, column, row, sheet, import, statistics —, `UNDO_LIMIT` of them; a
  change that fails takes its checkpoint back (`_drop_checkpoint`); undoing makes the views of the sheets anew
  (`_show_sheets`).  Right click: Plot (a submenu of the kinds of plots), Statistics on Columns / Rows, Set As, Set
  Column Values (`ColumnValuesDialog`: the formula checked as typed, the columns and the names and functions listed —
  a double click puts one in), Fill Column With (row numbers, uniform or normal random numbers), Column Properties
  (also a double click on a header: `ColumnPropertiesDialog`), Add / Insert / Delete Column (one kept), Insert Rows
  (the new rows selected) / Delete Rows / Add 10 Rows, Undo, Redo, Copy, Cut, Paste, Clear, Import Text Files, Export
  Sheet as Text.  *Formulas* (`book_formulas`): an
  expression of the columns by their short names, checked by the custom fit's checker (`custom_fit._Checker`: numbers,
  names, arithmetic and the listed functions only — no other code can run) with the row number `i` and the functions of
  whole columns `COLUMN_FUNCTIONS` (diff, shift, cumsum, deriv, integ, mean, sum, std — of a sample, n − 1 —, median,
  colmin, colmax, count, rand, randn; and across columns, row by row, the empty cells left out: rowmean, rowsum, rowstd,
  rowmin, rowmax, rowcount — any number of columns); a name that looks like a column but is not one: "no column D in
  the sheet".  `set_formula`: a formula of
  other columns is kept and computed again after every change (`recalculate`: the formula columns in the order they use
  each other — `_order`, a circle refused before anything changes); a formula of the column itself or with random
  numbers is applied once.  The rows computed: as many as the longest column used, else the sheet's values, else every
  row shown (`formula_rows`).  *Plots*: `plot_pairs` takes the plotted columns of the selection (Y, Z, Disregard), each
  against the X column selected with them, else its own (`Sheet.x_column`: the nearest X on its left, else the first
  X, else the row numbers); `curves` makes windows of curves (`SpectrumData`, `source_format` "Data book"): the values
  in SI (`units.parse_unit`: mV → V…; unknown units kept), the rows without X left out, a curve from its first to its
  last value (empty cells between: gaps), each with its own X when it differs from the first's (`Channel.x`), one
  window per unit of X; the rows selected only, when cells (not whole columns) are selected.  A Y error column
  (`Sheet.error_column`: the first one right of a Y column, before the next X or Y) gives the ± errors of its curve: in
  the channel's meta (`ERRORS_META`, an array on the curve's points in its unit — not a field of `Channel`: the data
  model and its files stay readable by earlier versions); the window of curves gives them to the curve drawn
  (`SpectrumWindow.curve_errors` → `data_errors` of its item) only while it shows the curve unprocessed (no curve step,
  no normalisation, its own unit; `processed_dataset` drops them), and the Curve drawn settings draw them with the error
  bars "± its own errors" (`LineStyle.errors` "data", `error_values(own=…)`).  A plot opens with a window state
  (`plot_state`, signal `open_with_state`): every curve shown (a window of curves shows only its dI/dV or first curve
  at first), and — for a scatter, line + symbol or column plot (`PLOT_KINDS`: the Curve drawn settings' modes) or
  error bars — drawn settings, from the look saved for new graphs if any (a line plot without errors keeps the window's
  own look).  *More plots* (user's wish; `ALL_PLOTS`, the order of the tool bar): several curves in one graph
  (`MULTI_CURVE_KINDS`: Double-Y — the curves after the first on the second axis, `LineStyle.axis` "right" —; the
  waterfalls — `CurveStyle.stack_x` / `stack_y` from `stack_steps`, about `WATERFALL_X` of the curves' width and twice
  the tallest one's height in all; Y colour mapping: `colour_by` "value", Z: "curve", both with `WATERFALL_PALETTE`
  unless the saved look has a palette —; stacked lines: up by `STACK_GAP` × the tallest one's height), panels
  (`PANEL_KINDS`: 2 × 1, 1 × 2, 2 × 2, 3 × 3 or Stack — `StackDialog`: rows, columns, stacked; `databook.with_panels`
  marks the dataset — info "Panels" "rows × columns" and "Panel layout", each channel's meta "Panel", curves shared out
  by `share_out` —, and `create_data_window` opens it as a `PanelsWindow`, also from its files and sessions) and
  histograms (`processing/book_histograms.py`, no Qt: `bin_edges` — a round width, `nice_width`, near the
  Freedman–Diaconis one, Sturges' when the quartiles meet, edges on its multiples, at most `MAX_BINS` —, `counts`,
  `normal_curve`; `histogram_datasets` makes, per unit of the columns, a dataset whose channels say how they are drawn,
  meta `ROLE_META`: bars, labelled bars, horizontal bars (the pyramid: its counts as the curves' own X, negative to the
  left), rug, line (a normal curve), cumulative; the stacked histograms: the running sums, the highest first).
  `plot_state` turns the kind and the roles into drawn settings (each panel its own, its curves numbered in it): the
  curves' own plot types (`LineStyle.mode`), `bar_width` 1, overlapping bars `OVERLAP_OPACITY`, labels, the counts'
  axis without sign (`AxisStyle.unsigned`), the cumulative curve on the second axis.  *Choose Columns to Plot* offers
  every kind (`PLOT_GROUPS`; histograms: no X); the right-click *Plot* menu lists them in sub-menus.  A histogram counts
  the Y (Z, Disregard) columns selected — an X column only when it is the only one.  *The cells' look* (user's wish;
  `Sheet.look`, a `SheetLook`: rows of the values from 0, the four rows above them −4 … −1, columns by place): merged
  cells (`merges`, rectangles; *Merge Cells*, Ctrl+R — `SheetView.MERGE_KEY` taken from the main window like Copy —, the
  first cell's value kept, the others' emptied after a question; on merged cells it splits them), the lines left out
  (`hidden`: ("h", row, column) the line above a cell, ("v", …) left of it; *Borders*: `BORDERS`, `set_borders` — Clear
  Borders hides the lines of the selection, the others show theirs again; every line drawn at first), fill colours
  (`fills`; *Fill Colour*: the colour chosen last, `databook/fill_colour`, pale presets `FILL_COLOURS`, *Choose Fill
  Colour*, *No Fill*).  The view shows merges as spans (`apply_spans`, again after rows or columns are put in or taken
  out — `SheetLook.insert` / `remove` move the look, merges grow or shrink) and draws its grid line by line when the
  look holds something (`paintEvent`: no line left out nor inside a merge); the model gives the colours
  (BackgroundRole).  The look stays with the places of the table: sorting moves values only; it is saved in the book's
  JSON (`look`, only when not empty: older versions read the book without it) and copied with the sheets (Undo).
  *Sort* (`SORTS`; `Sheet.sort_rows` / `sort_column`, `sorted_order`: numbers before texts going up, texts before
  numbers going down, empty cells last, stable): the worksheet by the first column selected, each column selected alone
  (not formula columns), the rows selected by the current cell's column, Custom Sort (`SortDialog`: three keys, every
  row or those selected, every column or those selected); the formulas computed again after.  *Statistics* (`book_statistics`): Statistics on Columns makes a sheet of values (`column_statistics`: N,
  missing, mean, SD (n − 1), SE, minimum, median, maximum, range, sum; three label columns), Statistics on Rows adds
  formula columns (`row_statistics`: `rowmean(B, C)`…; SD a Y error column right after Mean).  *Text files*: Import
  Text Files reads each file with the generic text reader's rules (`io.general.text_columns.read_table`: separator,
  decimal comma, names, a line of units) into a sheet (`sheet_from_columns`; `receive_sheets`: the empty sheet of a new
  book replaced, one change for Undo); Export Sheet as Text writes CSV (commas, quoted when needed) or tabs for .txt /
  .dat / .tsv (`sheet_text`: a line of titles with units, every digit).  The folder of the last one is kept
  (`databook/folder`).  The **Data book tool
  bar** ("Data book:"; `book_rows`, a `ToolRows` as the Curve tool bar's — View ▸ Icon Size, Tool Bar Position and
  Customize Tool Bars act on it, its layout kept under `toolbars/book_layout`) shows while a book is the active
  window, its tools in this order (user's wish) — **the plots always last; a new tool of the columns, rows or cells
  goes before them**: *Undo*, *Redo* ‖ *Import Text Files*, *Export Sheet as Text* ‖ *Sort* (a list:
  `book_sort_actions`) ‖ *Statistics on Columns*, *Statistics on Rows* ‖ *Merge Cells*, *Borders* (a list, *All
  Borders* on the button: `book_border_actions`), *Fill Colour* (a list: `book_fill_actions`) — enabled in an empty
  book too ‖ *XY plot*, *Scatter plot*, *Line + Symbol plot*, *Column plot* (no Y column selected: the columns asked),
  *Choose Columns to Plot* (`PlotColumnsDialog`: the kind of plot, X or the row numbers, the Y columns ticked, the
  rows) ‖ *Double-Y*, *Waterfall* (a button with a list: the Y and Z colour mappings), *Stacked Lines by Y Offsets*,
  *Vertical 2 Panel* (a list: the other panels, Stack), *Histogram* (a list: the eight others) — `book_plot_actions`,
  icons `icons.book_plot_icon`, tips `data_book.PLOT_TIPS` (`book_actions`, in that order: the tests check it) —
  enabled while the sheet shown holds values (Import: always; Undo, Redo: when there is something to undo or
  redo).  **Curve tool bar ▸ Send to Data Book** (`send_curves_to_book`): the curves of the graph clicked
  last as plotted (its `data_text`: names and units in the header, the values in those units) into a new sheet of the
  data book used last (else a new book) — the first column and those named "X [curve]" as X columns.  Edit ▸ Copy / Copy Data Matrix copy a book's cells, Window ▸ Rename Window renames it; sessions
  keep the books (one `.yibook` file each, see *Sessions*); Settings ▸ Ask before discarding asks before a book holding
  values is closed (also when the program closes).
* **Windows of panels** (`gui/panels_window.py`; a data book's multi-panel plots and Multi-Panel Histogram): a
  `PanelsWindow` is a window of curves (`SpectrumWindow`: its list of curves, curve tools and normalisation act on
  every curve) whose graph is a `PanelFigure` — rows × columns of graphs (`self.plot` the first; the others registered:
  a click chooses one, Curve drawn settings, Measure, Create window act on it, each keeps its look in the state by its
  number; `panel_ranges` keeps their zoom).  `update_plot` draws each curve in its panel (`databook.panel_of`), the
  titles of each panel from its curves; Show average is not offered.  *Stacked* (one column): `setXLink` to the first
  panel, no gap, the X numbers and title on the lowest only (`_shared_axis`, after every drawing: `after_restyle`),
  the left axes as wide as the widest (`share_width`: pyqtgraph links views by their place on the screen) and their X
  prefix following the data (`CurveAxis.shared`: linked views have no automatic range).  Edit ▸ Copy and File ▸
  Save As take the figure (`picture_view`; `picture_name` "panels" in the messages): pictures (`picture_at`: each
  panel's `render_view` at its place), SVG / Enhanced Metafile (`vector_parts`: each panel's `clipboard.vector_parts`
  moved to its place by `moved_svg`), PDF (`export.write_figure_pdf`: each panel rendered at its place); Copy as
  vector graphics the same (`MainWindow.copy_active`).
* **View ▸ Grid Workspace** (user's wish; `grid_workspace.py`): the workspace divided into a **grid of panels**, each
  window (data windows and data browsers) fixed in one, to compare windows side by side.  *On*: the windows open put
  in the panels — the grid of the last time, else one made for them as *Tile Vertically* would (`tile_counts`, shared
  with the Window menu; 2 panels at least, `AUTO_PANELS` at most) —, one per panel while there are panels left, the
  others stacked; then fixed: their edges no longer resize them (Qt's `MSWindowsFixedSizeDialogHint`, which a
  `QMdiSubWindow` reads as "not resizable"; their title bars still move them), the scroll bars off, the panels
  following the workspace's size.  A window dragged by its **title bar** onto another panel goes there (the panel lit
  up meanwhile; the window shown there takes its place when that would be left empty), else back.  A window opened
  later goes to the first empty panel, else **beside** the data window used last, not over it: into the panel of the
  window used before it (`_target_panel` — a profile's or a zoom's image stays in view).  Several windows in a panel are
  stacked with a **tab** for each above them (`PanelTabs`: click — to the front —, × — closed; their texts, window
  titles, never translated: `language.KEEP`); a panel shows the window of it used last (the workspace's activation
  history).  Maximized: the whole workspace until restored; minimized: its panel left to the others.  *Off*: free
  again, each window back where it was before *On* (`BEFORE` property; one opened since stays).  *Cascade* and the
  tilings turn the grid off.  *Edit...* (`GridEditDialog`, turning the grid on if it was off): the grid drawn over the
  workspace (`EditOverlay`: the panels numbered, their windows' names on cards, the lines between them with grips —
  one per part between crossings) — drag a line (the windows follow at once; `MIN_PANEL` px kept), drag a card onto
  another panel, click a panel to choose it (Ctrl: several; right click: the tools' menu); its window: ready-made
  layouts (`PRESETS`, pictures from `icons.grid_layout_icon`), *Rows* / *Columns* (added at the end or the last
  removed, the other panels kept), *Split Side by Side* / *Split Top and Bottom* (one window of a stack goes to the new
  panel), *Merge Panels* (the rectangle around them, grown until no panel lies partly in it), *Remove Panel* (the panel
  beside it along a whole side takes its place and its windows; none — a pinwheel —: disabled; also the **Delete** key —
  `portable.delete_keys`: on a Mac the key marked delete — on the workspace, where the overlay takes the key by
  accepting its ShortcutOverride, so that the main window's Delete — texts, profiles — does not fire, and in the window,
  a `QShortcut`), *Even Sizes*; OK keeps the grid, Cancel puts the grid and the windows back (off again if it was off).
  **Show only the data plots** (user's wish: a tick of the menu — ticked with the grid off, it turns the grid on — and
  of Edit's window, kept together through `GridWorkspace.changed`; `PLOTS_ONLY_KEY`): each data window its data plot
  alone, filling its panel — `DataWindow.main_plot_widget`: the
  map (a grid's, line's, QPI's, gate window's: not their spectra, cuts or 3D views), else the first graph; an image's
  `view_stack` (2D or 3D), a grid's maps side by side in its expanded mode, the 3D window's view —, shown without
  changing anything inside the window (its splitters, side panels, what it shows and hides, its saved settings): the
  frame's own layout disabled, the window made just large enough for its plot to have the size of the frame's inside
  (`fit_plot`: a few rounds, each from how much the plot changed with the window — a splitter's other panes take their
  share), moved so that the plot lies there and masked to it (Qt's mask called through `QWidget`: an image window's
  `mask` is its Process ▸ Mask); the plot watched (moved or resized by its window: fitted again).  Unticked, Off or
  Cancel: the window laid out by its frame again, unmasked, on the tab it showed.  How: `GridLayout` (no Qt) holds the
  columns' widths and the rows' heights (fractions) and the panels, rectangles of whole cells covering every cell once
  (`is_valid`), each with an id; a line that no longer separates two panels is removed (`simplify`); splitting a panel
  one cell wide adds a line through its middle, which the panels it crosses then span.  A window keeps its panel's id
  in a property (`PANEL`): nothing to clean when it closes, and *Off* then *On* puts it back.  `GridWorkspace.sync`
  (deferred, after every window opened, closed, moved, resized, activated or renamed and every resize of the
  workspace) gives each new window a panel and places every window — idempotent: a window in place is not touched.
  Kept in the settings (`view/grid_layout` as JSON, `view/grid_workspace`: on again at the next start) and in sessions
  saved while it is on (`grid_workspace`: the grid, each window's panel, Show only the data plots).
* **Data windows**
  * Closing a window brings back the window used before it (e.g. closing a
    zoom, FFT or merged window shows again the curve window it came from).
  * A bar on top of every window lists the **processing applied** to the
    displayed data, in the order applied and with repeats (e.g. *global plane
    subtracted → global plane subtracted → lines flattened · Display: reversed
    colours*), or says that the data are shown as read from the file.
  * **Tool bars that follow the active window**, their icon buttons grouped by
    purpose, with separators between the groups (point at a button for its name;
    a button with a drop-down list always shows its first tool — Plane, Zoom,
    Profile, Recalibrate… —, the others in its list: the order never changes).  The
    tools that do not fit in the window's width go to the **rows below** — whole
    groups on each row, as many rows as needed (a tool added later pushes the
    others down), fewer again when the window is widened: always for the *Curve*
    tool bar, and for the *Image* tool bar with `View ▸ Full image toolbar` (ticked
    at the first start on a computer — written to the settings then, user's wish —,
    kept for the next start; without it, its last tools hide behind a » button).
    `View ▸ Icon Size` sets the icons of both tool bars Extra small (16 px), Small
    (20 px), Medium (24 px, at first), Large (32 px) or Extra large (40 px), kept
    for the next start; the rows are laid out again at once (fewer with small
    icons, more with large ones).  The tool icons are drawn at 32, 48 and 64 px,
    so they stay sharp at the large sizes and on high-resolution screens.
    **Search box** right after the Help menu (`Ctrl+F`): the menu items and manual pages
    matching what is typed drop down at once; Enter runs the tool or opens the page.
    `View ▸ Customize Tool Bars`: the order, groups and shown tools of the Image, Curve, Data book
    and main tool bars, kept for the next start.  `Edit ▸ Data Table`: the numbers of the active
    window in a table (an image's values typed by hand: an undoable processing step; curves:
    a new window); `Window ▸ Rename Window` (F2).
    **Programming interface** (menu between Advanced process and Window): routines
    *drawn* as diagrams — no code — of the program's own tools, run on one file or many.
    `Programming interface ▸ Routine editor`: drag blocks (46: reading images, curves and
    grids; plane, flatten, derivative, Gaussian smooth, filters, scars, terraces; rotate,
    crop, redimension, symmetrize; 2D FFT; combining images; statistics, roughness, grains;
    curve smoothing, derivatives, FFT, integrals; grid maps, integral maps, average
    spectra; saving pictures, data, text, a table of values, windows) onto the diagram and
    wire each output to the next input (the wires coloured by what they carry: file,
    image, curves, grid, values; a wrong one refused, with the reason).  The Files block
    takes the files selected in the data browser, a list, or a folder (mask,
    subfolders); Run (F5) processes them one after the other with a progress bar and
    Stop, a file that fails reported while the others go on.  Routines are saved as
    `.yiroutine` files; `Run a routine` runs one without the editor; eleven example
    routines to start from (among them a batch of superconducting gap fits: every spectrum
    fitted, a table of Δ, Γ… of every file, the fitted curves, Δ against the file).  Beyond the program's tools (161 blocks, also local fits,
    Unrotate, line drift, Lawler–Fujita and GPA with their Bragg peaks found by
    themselves, masks, correlations, step heights, curvature, profiles, radial averages,
    fits (nonlinear, force-distance, custom defined, superconducting gap and Kondo fits with their
    starting values typed: name = value, the others found from the curve), baselines, peaks,
    gap / Kondo estimates, KPFM, force deconvolution, feature and
    ratio maps, MFM tools, 3D pictures, STL models, animated GIFs, movies) a routine is a
    small language: decisions (If — the branch not taken does not run —, Select, Merge
    branches, comparisons, And / Or / Not, Skip file if, Stop run if), errors flowing
    along the wires (Default on error), loops with diagrams of their own (For loop, While
    loop, For each: the value carried from one iteration to the next, results collected),
    subroutines, a front panel (values asked at Run), numbers, texts, formulas (also on
    whole images and curves, read by the program — never run as code), lists, values
    collected across files (the blocks after them run once at the end), the information
    and metadata of the data, and probes writing what flows in the messages; Test on the
    first file runs it on one file.
    The **program font** — its family and size, or the system's — is chosen in
    `File ▸ Settings ▸ General Settings` (every window at once; plots keep
    their own fonts).
    `View ▸ Theme`: Auto (as the system, following it), Light (at the first start
    on a computer — `theme.DEFAULT_THEME`, written to the settings then, user's wish),
    Dark, Light / Dark Schedule (asks a schedule: the time the light theme
    starts and the time the dark one starts, e.g. 07:00 and 19:00, each until
    the other — over midnight too —, followed while the program runs; chosen
    again, it asks again) or Custom design, kept for the next start: the windows,
    menus, tool bars and dialogs (Qt's own colour scheme); the manual keeps its white
    page; texts coloured for a light page (grey hints, dark red warnings…) are
    lightened on a dark one.  The **graphs and maps follow** with colours of their own
    (user's wish; `graph_colours.py`): **`View ▸ Theme ▸ Graph Colours`** — the
    program's colours of graphs and maps (background, axis lines and ticks, numbers,
    titles, grid lines), one set for the light theme (white, black: as always) and one
    for the dark theme (dark grey 32, 33, 36; light greys), each chosen with a click
    (*Default colours*); *Dark graphs and maps with the dark theme* (on at first; off:
    the light set with every theme — the dark theme is the scheme's: Auto with a dark
    system, the schedule's dark hours, a dark custom design); *Copies and saved
    pictures in the light colours* (on at first: Edit ▸ Copy…, Save As, Batch export
    give white figures whatever the theme; off: as shown).  The open graphs follow each
    change (Cancel puts them back; OK keeps the choice for the next start).  What
    follows is what the program colours itself (Auto): the colours chosen in Curve
    drawn settings and Image drawn settings stay as chosen; the data's curves keep
    their colours.  How: every pyqtgraph view is taken in as it is shown the first time
    (an application event filter on Polish, `Watcher`: none of the places that make
    graphs changed); `theme.ThemeAdapter.refresh` (every change of the scheme)
    calls `graph_colours.refresh`, which gives every view the colours in use
    (`apply`) and makes them pyqtgraph's defaults (for axes, labels, legends made
    later).  A map dresses itself (`ImagePlot.apply_graph_colours`: background, axes,
    colour bar, Auto resolved by `ImageDrawStyle.shown_colours(palette)`); a graph with
    Curve drawn settings too (`curve_style.refresh_colours`, through
    `set_curve_styler`; its colours resolved by `shown_colour(plot, style, name)`);
    another view gets them where it has one of the program's colours of either set —
    its background, its axes' lines, ticks, numbers and titles, its titles, its
    legends' names (a colour given on purpose, e.g. an axis in a curve's colour or a
    purple hint, stays).  The program's own black marks on graphs — the mean curve,
    the waterfall's selected spectrum, the lines of Measure two points, the zero
    lines of fit residuals and the GPA histogram, the peak analyser's preview, the
    line-jumps deviation curve, the moiré twist line — are marked with
    `graph_colours.ink` and take the lines' colour.  Copies: `clipboard.export_look`
    (every copy and save) gives the view the copies' colours meanwhile
    (`graph_colours.copy_colours`; nested: the outer call only) and back after.  The
    colours a view shows: `graph_colours.of(view)` (what the dressing resolves Auto
    with).
    **Custom design** chooses the colour of every part (35 of them) while the
    program keeps its look and layout (its style, spacing, sizes and fonts, as with
    Light and Dark): start from a design (classic: Light, Dark, Midnight, Graphite,
    Ocean, Forest, Sand, Rose, Lavender, High contrast; soft and pastel: Blossom,
    Candy, Peach, Mint, Baby blue; bold and dark: Steel, Carbon, Navy, Olive,
    Leather; countries' colours: China, India, Spain, Japan, France, USA, United
    Kingdom, Germany, Italy, Finland, Brazil, South Korea — listed by group, in
    `custom_design.PRESET_GROUPS`), then change the windows, fields,
    buttons, edges, selection, links, menu bar, menus, tool bars (their pointed and
    chosen buttons too), status bar, table headers and tooltips one by one; the
    workspace gets a colour or a picture of your own (fill, fit, stretch, centre or
    tile; its opacity), with every theme if wished.  Apply shows it at once; designs
    are saved to / loaded from .json files.  The
    window of a long processing grows with its processing bar (and shrinks on
    Undo), so that its graphs keep their size.  The *Image* tool bar, when the active window is an image:
    **display** — Palette setting (red, green and blue bands), Colour Bar (a
    colour scale band with ticks, pressed while it is shown), Image drawn settings,
    Insert texts, Text generator | Show / Edit scale bar | 2d / 3d, 3D settings
    (its icon with the letters "3D") —; **levelling** — Plane
    (drop-down list: Global plane, Local plane, Fit 2nd (global),
    Fit 2nd (local), Polynomial fit (global) or Polynomial fit (local)), Flatten (scan lines made even), Equalize (a peaked height
    distribution made flat) —; **filters** — Smooth (a jagged red line made a
    smooth arch over 3 × 3 pixels), Gaussian smooth (three Gaussians, wide to
    narrow), Derivative and Derivative advanced (d/dx on an image, and with a
    gear), Matrix convolution (a 3 × 3 matrix of signs), Nonlinear filters (a 3 × 3 window with "M") —;
    **geometry** — Zoom (drop-down list: Zoom — a magnifying glass — or Multiple
    zoom — the glass in yellow frames), Centred zoom right of it (drop-down list:
    Centred zoom or Polygon zoom; user's wish), Profile (drop-down list: Profile — a small
    graph with a green profile — or Multiple profile — two of them), Redimension (a small square with an arrow
    to a larger one), Mirror (drop-down list: Horizontal mirror — ▶|◀ — or
    Vertical mirror), Rotate (drop-down list: +90°, −90°, 180° or by an angle),
    Reverse (the "-Z" button, pressed while the colours are
    reversed), Recalibrate (drop-down list: Recalibrate an Image — an X in a white square — or
    Recalibrate Multiple Images — in a yellow one), Bias auto offset
    correction (the curve tool bar's button: the bias of a line, gate or grid
    window whose map is active), Lock-in calibration —; **measurements and
    analysis** — Data readout (a map with a cross and a box of values), Measure data (a map with two numbered
    points), Find Maximum and Minimum (a
    green ▲ and a red ▼), Roughness Analysis (a green mountain), Flooding (black
    dots), Grain Analysis (coloured grains), Terraces & Step Height (a staircase), Correlation (drop-down list:
    Autocorrelation or Cross Correlation), Mask (drop-down list: Mask Editor, Interpolate Masked Data, Plane / Fit 2nd
    Outside the Mask, Remove Mask — a red blob), Remove Lines (drop-down list: Remove Lines — a scan line crossed
    out —, Multiple Remove Lines, Remove Scars, Remove Spots), 2D FFT (red "FFT" over a wave) —; **new windows** — Merge (a bold "+"), Image to
    curve, Average spectrum (grid and line spectroscopy: a map whose points give one
    thick black curve), Duplicate (a blue "=") —; **movies** — Movie (a film
    strip), and for a movie window Average frames (stacked frames give one image),
    Remove frames (a frame crossed out in red), Frame to image (drop-down list: a blue
    "F" — the frame shown — or All frames to images).  The *Curve* tool bar, for spectra,
    in the same order: **display** — Curve drawn settings, Show average —;
    **processing** — Smooth, Derivative, Curve derivative settings, Invert the
    curve (Y-axis), Invert the curve (X-axis) —; **axes** — Zoom, Redimension,
    Recalibrate (drop-down list: Recalibrate a curve or Multiple recalibrate), X-axis
    auto offset correction (a dashed I(V) curve moved by a blue arrow to cross zero
    at V = 0), Lock-in calibration —;
    **measurements** — Measure (a blue cross on a curve's point, with the mouse
    pointer), Measure two points, 1D Fourier transform —; **new
    windows** — Merge curves, Average line, Average spectrum, Extract line, Curve
    to image, Duplicate.  The tools that do the same for curves as for images have
    the same button in both tool bars: Smooth (and in its list *Curve smooth settings*:
    a moving average of N points, a Gaussian of width σ or Savitzky–Golay — a polynomial
    fitted over a window, peaks kept sharper —, with a preview), Derivative, Curve
    derivative settings (Derivative advanced's), Zoom, Redimension and Recalibrate.  **Duplicate** (`Process ▸
    Duplicate`, **Ctrl+D**, in both tool bars; for any data window: image,
    curves, grid, line spectroscopy) opens the active window again, as it is now —
    processing, colours, zoom, channel — in a new window "… (duplicate)", a little lower
    and to the right; the two windows are independent (each has its own copy of the
    data): changing or closing one does not touch the other.
    **Zoom** (Image tool bar, `Process ▸ Zoom`): a blue cross follows the
    mouse over the image; drag the area with the left button (a dashed rectangle;
    **Shift**: a square) and release — the area opens in a new window "… (zoom)": the
    image **as displayed** (its processing applied, every channel) cut to the pixels the
    area covers, its frame that part of the image (size and centre), the same palette,
    its colours spread over the zoomed values (they are reassigned).  Its
    processing bar says *Processed before: global plane subtracted → zoom 133×126 px at
    column 119, row 124*.  Esc, a right click or Zoom again cancels; the image itself is
    not changed.  **Multiple zoom** first opens *SPM IMAGE Selection* (tiles of the open
    images, the active one chosen): click the images to zoom together; then drag the
    area on the active image — the cross and the area are shown on the chosen images
    too, and on release each image opens zoomed in its own new window.  The area is the
    same place on every image: the same coordinates (nm) for images with lengths in the
    same unit, otherwise the same place in the frame; an image the area does not reach
    is left out.
    **Centred zoom** (`Process ▸ Centred Zoom`, its own button right of Zoom;
    `centred_zoom.py`): a window (not modal) beside the image to type the area — its
    **size along X and along Y**, each its own (a rectangle; at first half the image),
    in the units of the map's axes (nm; a line's map: distance and bias, its own
    prefixes), one pixel per arrow step — and its **centre**: the image's at first,
    typed, *Centre of the image* to go back, or **Click on the image** (checkable): a
    click or a drag on the map puts the centre there, a right click ends (meanwhile
    profile lines and Localize marks leave the clicks to it: `_mouse_tool_on`) —, or
    the dashed area **dragged on the image** while the window is open (user's wish: a
    left press over it takes it, the pointer showing the four arrows over it; its centre
    and the window's numbers follow as it goes, kept on the image; elsewhere the mouse
    is the image's).  Its **sides** are dragged too (user's wish; `CentredZoomDialog.hit`:
    a press within 6 screen pixels of a side takes it — the pointer ↔ or ↕ —, at a corner
    both sides — a diagonal pointer): the side reaches as far from the centre as the
    mouse, on the nearest edge between pixels (`_on_pixel_edges`: what the zoom takes),
    never across the centre — that side alone (*Set each side* chosen if it was
    *Symmetric*, from the halves), or with **Shift** both sides of its axis, symmetric
    about the centre (in *Symmetric*: the size).
    *Symmetric about the centre* (at first: half the size on each side) or **Set each
    side**: how far the area reaches towards −X, +X, −Y, +Y (rows − and + under the
    columns X and Y; from the halves when chosen, the size then their sum; back to
    symmetric: that size, centred).  **Keep square** (user's wish; a check box under
    the sizes, off at first; only on a frame — X and Y in one unit and no axes of the
    map's own, `_one_frame`: not on line, gate dependent STS or dispersion maps): the
    size along Y follows the size along X and back, in SI (`_make_square`: the other
    axis follows the one typed in or dragged — `_last_axis` when none, X at first; Set
    each side: its sides in proportion, `fit_sides`; a corner dragged: the axis reaching
    farther leads, the other axis' dragged side follows alone, so the opposite corner
    stays); both size boxes then take what a square can (a pixel of the coarser axis …
    twice the shorter side of the image), and the area takes as many pixels along each
    (`snapped_region(whole=True)`: n = ⌊s/Δx + ½⌋ about its middle, where rounding each
    edge alone could give n along one axis and n + 1 along the other).  The area is
    shown on the map as it is set — the blue cross at its centre and the dashed
    rectangle around the pixels it takes, as Zoom draws them
    (`image_tools.zoom_area_items`) — and its size is written (nm and pixels).  Its edges go to the **nearest pixel edges** (`snapped_region`: ⌊x/Δx + ½⌋,
    so a size of n pixels takes n pixels, not n + 1 for a rounding); an area reaching
    beyond the image is cut at its edges (*Beyond the image: cut at its edges*); fewer
    than 2 × 2 pixels: OK and Apply disabled.  **OK** opens it as Zoom does
    (`MainWindow._zoom_drawn`: the same new window "… (zoom)", processing note,
    colours) and closes the window; **Apply** opens it and keeps the window for another
    area.  On every window Zoom works on — images and movies, grid, QPI and gate imaging
    maps, line, gate dependent STS and dispersion maps (the area's spectra as a new grid /
    line) —; one window at a time (the tool again on the same image brings it forward,
    on another image replaces it); it closes with its image.
    **Polygon zoom** (`Process ▸ Polygon Zoom`, in the Centred zoom button's list;
    `shape_zoom.py`, the geometry in `processing/shapes.py`): the part of the image in
    a **shape** — circle (radius), ellipse (semi-axes *a*, *b*), rectangle (width,
    height), regular polygon (3 … 24 sides, its radius the circle through its
    corners; standing on a side: a square's sides along X and Y, a triangle's tip
    up), star (3 … 24 tips, a tip up, inner radius 5 … 95 % of its radius) — about a
    centre (the image's at first, typed, *Centre of the image*), turned by an angle
    (counter-clockwise; not a circle); at first a circle half as wide as the
    image's smaller side.  A window (not modal) beside the image shows the numbers of
    the shape chosen only (its rows hidden otherwise; *Number of sides* and *Number of
    tips* separate rows, their labels translated as shown), *Outside the shape* (*No
    data (blank)* — NaN: transparent on the map, left out of the processing —, *Zero*,
    *Mean inside the shape*, e.g. before a 2D FFT; a grid: no data only), the result
    (its box in pixels, how many inside) and *Beyond the image: cut at its edges*.  The
    shape is drawn on the map as it is set (dark line under light dashes, the blue
    cross at its centre): a press inside it moves it (four arrows), a press within 6
    screen pixels of its edge makes it larger or smaller about its centre (the
    distance from the centre: every length scaled).  A pixel belongs to the shape when
    its centre lies inside (`inside`: circles and ellipses in the shape's own axes;
    polygons and stars by the even-odd rule over their corners); `pixel_mask` gives the
    box of those pixels and which are inside; OK or Apply opens the box as Zoom does
    (`MainWindow._zoomed_window`, shared with Zoom, Multiple zoom and Centred zoom) with
    the outside set (`fill_outside`; a grid: its spectra there NaN), named "… (circle
    zoom)", its processing notes ending with the shape (`describe`: "regular polygon, 6
    sides, radius 5 nm, turned by 15°, about (10 nm, 20 nm) (outside: no data)").  On
    images and movies (every frame) and on the maps of grid, QPI and gate imaging
    windows; not on line maps (a shape in distance × sweep means nothing: the action
    greyed out) nor on maps whose X and Y are not in one unit (refused, said in the
    status bar).  One window at a time, closed with its image.
    **Profile** (Image tool bar, `Process ▸ Profile`): click the start of a
    line on the image, then its end (left or right button; **Shift**: the line is made
    horizontal or vertical, whichever is nearer) — the profile opens at once in a curve
    window "Profile 1 from …" next to the image (right of it, or left when there is no
    room; at the size of every window of curves), showing the graph alone (the Normalise box and channel list are folded
    away at its left edge; drag them out).  Draw as many lines as wanted: each one gets
    its own window, numbered, and its line stays on the image, with its number, until
    that window is closed.  The profile takes the values **as displayed** (processing
    and relative Z included), interpolated between pixels, one point per pixel crossed,
    against the distance from the start (nm...); on an image with its own axes (e.g.
    Bias against Line) a horizontal / vertical line gives the curve against that axis.
    Its *Info* tab lists the line (from, to, length, angle) and the processing.  Esc
    drops the line begun; Esc again, a right click or Profile again ends.  Profile
    also works on the maps of grid and line spectroscopies (see there; Multiple
    profile: images only).
    **The lines stay editable** (with or without the Profile tool on): drag one of
    their points — the yellow square is the start — (**Shift**: horizontal or vertical
    from the next point) or the whole line, and the profile window follows at once (the
    graph rescaled); the profiles also follow the image's processing (e.g. a plane
    applied afterwards).  **The arrow keys** place a line precisely (user's wish): the
    line drawn last — or clicked, dragged — moves by a pixel of the image (**Shift**:
    ten), not past the edges; a point of it clicked: that point alone (its square drawn
    larger); the lines of a Multiple profile move together.  A click elsewhere on the map
    gives the keys back to the map (a grid's point, a line's cursors: the profile takes
    them first through a ShortcutOverride, `ProfileManager.arrow_key`); a text chosen
    on the map keeps them; Alt + arrows stay a lattice's.  The active profile (the one
    used last, or whose window is
    active) is drawn in the *active profile colour* (green), the others in the
    *default* one.  **A right click on a line** opens a menu: *Add point* (where
    clicked: the line gets one more segment) / *Remove point* (the point clicked; at least
    two stay), *Change active / default profile color*, *Copy profile* / *Paste profile*
    (the same line on another image, also `Edit ▸ Paste Profile`, Ctrl+Shift+V),
    *Remove profile* (closes its window; also the **Delete key** on the image, for the
    profile chosen — the active one: drawn, clicked or dragged last —, on images and
    the maps of grids and lines; a Localize mark under the mouse or a text chosen
    on the map goes first), *Measure distance* (length — of each segment
    too —, angle, ΔX, ΔY and ΔZ between the ends, in the status bar and a tool tip),
    *Rotate profile* (an angle about its centre), *Flip horizontally / vertically*,
    *Enable / Disable influence radius* with *Influence radius looks for* Maximum /
    Minimum / Average (and its radius in pixels; the band it covers is drawn dashed
    around the line), *Show selected points* (the pixels taken, or the points along the
    line) and *Copy XYZ to clipboard* (X, Y and Z of every point, with a header line).
    The lines of one Multiple profile move together.  While a profile's window measures
    two points (Curve tool bar ▸ *Measure two points*), its line shows where the two
    lines of the graph are (white crosses 1 and 2).
    *Settings ▸ Profile Settings* act on it: width and colours of the
    lines, the **influence radius** (each point takes the maximum, minimum or average
    of the pixels within the radius — e.g. the tops of the atoms along a row — and
    *Show selected points* marks the pixels taken).  **Multiple profile** first opens
    *SPM IMAGE Selection* (as Multiple zoom): the lines drawn on the active image are
    shown on the chosen images too, and each image gets its own profile window
    (*Autotile for multiple profiles* then tiles the windows); an image the line misses
    is left out.  Profiles of several images can be put in one graph with *Merge curves*.
    **2D FFT** (Image tool bar, `Process ▸ 2D FFT...`; also the map of a grid at the
    bias shown): the "2D FFT filter" window, opened beside its image window and
    **following it** (*Follow the image window*: the transform made again after each
    processing step, channel, movie frame or grid map — the slider of a grid gives
    the transform of the map at each bias, filters applied again; the point under
    the mouse marked on both; the image shown at the window's zoom),
    with the image (top left), its Fourier transform (top right), the filtered image
    (bottom left) and, bottom right, a copy of the transform to measure on or to choose
    the frequencies on (*Measure*, *Filter*; with the same zoom), then the transform of
    the filtered image — every picture in its proportions of pixels (each data point
    a square: a square image and its transform square, a rectangular one, or the map
    of a line spectroscopy, in its own proportions; never stretched to the panel) —, and the
    options: *Normalization* (Linear, Logarithmic, Square root), *Filter* (Pass, Cut),
    *Window* (Rectangle, Ellipse, Blackman, Blackman-Harris, Hann 1/2/3, Hamming — the
    shape of the areas of the filter, see Filter; the transforms are always of the image
    as it is), *FFT Display*
    (Modulus, Power Spectrum, Real Part, Imaginary Part, Modulus (Power) — the power
    spectral density —, RMS, Phase), *FFT Type* (2D-FFT; 1D-FFT of each row or column,
    padded with zeros to a power of 2 points; 1D-No Pad FT without padding), *k
    convention* (1/wavelength, 2π/wavelength, π/wavelength), *Zoom* ×1 … ×16 of the
    transforms' centre and *Show center cross*.  The k axes are in 1/Å for images under
    20 nm wide, 1/nm up to 20 µm.  **Filter**: the copy of the transform
    appears bottom right and green markers follow the mouse at the point and at its
    mirror image, with the area a click there adds and white **horizontal and vertical
    guide lines** through both; press on the **centre** of a spot and drag outwards (the
    first click is the centre of the area, the guide lines stay on it while
    dragging) to draw an area shaped by the **Window**, hatched: only
    *Rectangle* gives the box; **every other window gives the ellipse inscribed in it** —
    *Ellipse* every frequency in it fully, Blackman, Blackman-Harris, Hann 1/2/3 and Hamming
    with their weight, 1 in its centre falling to its edge (0; Hamming 0.08) alike in every
    direction — for a soft filter without the ringing of sharp edges (1D-FFT types: bands
    across the lines, the weight along k; Shift: a square box, i.e. a circle; a click:
    a small area; Backspace removes the last one; each area keeps the Window it was drawn
    with).  Each area has its mirror image (dashed outline: the filtered image stays
    real); the mouse works on the top transform too.  **Right-click** (or *Filter* again)
    applies them: kept (Pass: times their weight) or removed (Cut: times 1 − the weight),
    the **filtered image appears bottom left** and the transform
    of it bottom right.  Filters can follow one another (the next one is chosen on the
    filtered transform); *Undo Last Filter* removes the last one — with the last, the
    bottom pictures go —, *Reset* all of them.  **Dynamic pass / Dynamic cut** (user's
    wish; in the Filter list): Filter on at once, and the filtered image bottom left
    follows the areas while they are drawn — recomputed during a drag once the mouse
    pauses (25 ms timer, `FFTFilterDialog.update_dynamic`), and when an area is added
    or removed —, after the filters applied before; the transform bottom right stays
    as it was; *Create Window* under the filtered image opens it as shown (processing:
    the filters and these areas; under the transform: its transform); a right-click
    removes the areas and the drawing starts again (`FFTFilterDialog.restart_areas`;
    Filter stays on), *Filter* again keeps the filter (applied as pass / cut).
    **Snap lattice** (user's wish, in the Filter list; 2D-FFT of an image whose X and Y
    are one unit, else greyed): the FFT and *Process ▸ Lattice* together.  The areas are
    drawn around Bragg peaks as for a filter; the peak in each one is **circled** on the
    transforms (its mirror image too) **in a colour of its own** (`PEAK_COLOURS`: cyan,
    magenta, yellow, orange, violet, white; two areas on a peak and its mirror image are
    one wave — `fft_lattice.same_waves`: within 1.5 pixels — one colour, marked once)
    with its **period in real space**, "λ = 7.188 Å" (λ = 1/|k|: the distance between
    the rows of atoms).  A right-click (or
    *Filter* again) makes the **lattice of these peaks** (`processing/fft_lattice.py`):
    each peak — the highest point of the modulus in its area, refined by a parabola —
    moved to the lattice's **mean wave vector** in the image (`drift.refined_peak`; not
    with a Window on image: its transform's peaks as found); of every two peaks of
    different directions, reduced, the basis G₁, G₂ indexing the most peaks (k = n G₁ +
    m G₂, whole numbers within 0.2: a stray spot is left out — marked red "left out" —,
    a peak and its mirror image are one wave), fitted by least squares to all of them;
    the lattice a₁, a₂ with aᵢ·Gⱼ = δᵢⱼ, reduced.  Its **kind**: the most symmetric of
    hexagonal, square, rectangular and centred rectangular whose ideal lattice (lengths
    and directions averaged) keeps its sites within **0.1 nearest-neighbour distance**
    of the measured ones over the whole image (at its farthest corner: 1 % off is a
    whole period after 100) — else **oblique, as measured** (its two vectors exactly; the
    message says which ideal kind it is close to and how far off).  Its **centre**: the
    highest point nearest the image's centre (the Window on image's) of the lattice's
    waves Σ|cₖ| cos(2π Gₖ·s + φₖ), cₖ the image projected on each wave (under a Hann
    window): a site on the bright atoms.  It is drawn bottom left, as Process ▸ Lattice
    draws it, over the **image as it is** (not filtered) — over the whole image (a few
    thousand sites at most, else 5 sites from its centre; circles of 60 % of the
    nearest-neighbour distance) — with the **rows of atoms of each peak in its colour**
    (user's wish: which peak is which rows; the lattice's *Bragg rows*, below:
    `FFTFilterDialog.bragg_peaks` — each wave n G₁ + m G₂ of the lattice once, as (h, k)
    on the reciprocal vectors of its V1, V2); the main status bar gives its
    kind, constants, rotation (and as measured), the peaks used.  The *Create Window*
    under it opens that image ("… (FFT lattice)", the lattice in its Info) **with the
    lattice kept in its window** (`FFTFilterDialog.lattice_window`: mapped to its map's
    units and frame by `lattice_in_frame` — its Bragg rows too —, the frame by
    `data_windows.image_extent`, as the window computes it — Recalibrate ▸ Offset kept),
    where *Process ▸ Lattice* moves it onto the atoms with its constants and rotation
    kept.  *Undo Last Filter* removes
    the lattice first; a filter applied after it removes it (the filtered image shown);
    *Reset* too; another FFT type or other units remove it; *Follow*: made again from its
    areas on the new image (as the filters).
    **Measure**: the copy of the transform
    appears bottom right with white lines through the point under the mouse and its
    mirror image (the point measured is their crossing — no other mark);
    **without clicking**, its k (kx, ky, angle) and the **real-space
    period λ** (and the lattice constant a = 2λ/√3 of a hexagonal lattice, e.g.
    graphene's 2.46 Å) follow the mouse in the window's status bar (the cursor's field
    then gives only its k, λ once); a click fixes the point (also written in the main
    status bar), another click follows the mouse again.  Lengths under 1 nm are written
    in Å (0.2125 nm → 2.125 Å; 2.2 nm stays in nm), under 1 µm in nm.  Over the
    transforms the mouse stays the arrow: its tip is the point measured (Measure) or the
    centre of the area (Filter).  The pictures have no tool tips,
    so nothing covers the transform while measuring or filtering.
    **Window on image** (user's wish): the Fourier transform of a part of the image (a
    domain, a defect's surroundings) — a window centred on a point (Disc, or Hann,
    Blackman…: 1 at the point, 0 at its *Radius*) multiplies the image before the
    transform; a click on the image (top left) places its centre, its circle drawn
    there; the transforms shown and measured, the PSD and the windows created are of
    the image so windowed (their Info says so), a filter is applied to the whole
    image; the mean subtracted is the mean the window weighs and the values are
    divided by the window's sum (a wave inside it still gives spots of a/2).  Only for
    images whose X and Y are one unit.
    *Calculate maximum when measuring* (off at first): a white box of *Window size*
    pixels of the screen at ×1 (a number you choose; zoomed in, the box grows with the
    transform — the same frequencies are searched at any zoom) follows the mouse, and the
    highest point of the modulus **inside that box** is measured, to a fraction of a
    pixel, not marked — the lines stay on the mouse, nothing jumps elsewhere; the
    k field then says *Maximum in the box*.  Ticking it or changing the size updates the
    box at once.  **Power Spectral Density** opens the PSD window: the PSD against |k| on
    logarithmic scales (log10 of both, k = 0 left out; 2D: averaged over rings of |k|
    out to the corners — e.g. 362 points for a 416 × 416 image padded to
    512; units e.g. Å⁴ — heights² × area — for 2D, Å³ for the 1D types), *Points*,
    *X-Max/X-Min*, *Y-Max/Y-Min*, a **linear fit** (the slope of log PSD against log k,
    i.e. the exponent of PSD ∝ k^slope; −2 − 2H for a self-affine surface of Hurst
    exponent H) over the whole range at first, *Linear fit between limits* (Min, Max
    in log k), *Linear scales* / *Logarithmic scales*, *Comments* and *Full Info* (the
    image's comments and information), *Create PSD window* (the PSD as a curve window,
    on the scales shown, the fit in its information) and *Close window*.
    *Create Window* opens the transform, the filtered
    image (in the image's frame, its processing bar ending with *2D FFT filter: pass 3
    areas*) or its transform as windows.  The window stays open beside the others and
    keeps its options for the next time.  (*Hann 1/2/3*,
    *Modulus (Power)* and *RMS*: Hann 1 is the Hann window, Hann 2 and 3 its square
    and cube; Modulus (Power) is the power spectral density and RMS each point's share
    of the image's RMS roughness.)
    **Redimension, Merge, Mirror, Rotate, Recalibrate** (Image tool bar, `Process`)
    take the image **as displayed** (its processing applied, every channel) and open
    the result in a **new window** ("… (redimension)", "… (horizontal mirror)", "… (rotated
    +90°)", "… (merged)", "… (recalibrated)"), with the same channel and palette; its
    processing bar continues the image's (*Processed before: global plane subtracted →
    rotated by 90° (counter-clockwise)*), and the image itself is not changed.
    *Redimension*: *New rows / columns number*, *Keep aspect ratio* by number of points
    (the same ratio), by image amplitude (square pixels) or disabled; the frame stays,
    pixels are interpolated when enlarged and averaged when reduced.  *Mirror*: horizontal
    (left ↔ right) or vertical (top ↔ bottom).  *Rotate*: +90° (counter-clockwise), −90°
    (clockwise) and 180° are exact (a quarter turn turns the frame too); *Rotate by an
    angle* asks the direction and the angle (with a preview) and whether to keep the whole
    turned image (more pixels, empty corners) or the image's size (corners cut), and whether
    to fill the empty corners (no data unless asked: the nearest edge value, the image
    mirrored, repeated, or its mean); the pixels keep their size.  Images with their own
    axes (e.g. Bias against Line) turn by 180° only.  *Symmetrize* (Rotate's list): the image
    averaged over the rotations of a symmetry — C2, C3, C4, C6, with or without mirrors, or a
    mirror alone — about its middle or about (0, 0) of its axes (k = 0 of a transform made
    into an image), with a preview, in a new window.  *Merge*: *Image k Factor* for each image, *Operation* Addition, Multiplication
    or Division (from left to right; a division by 0 gives no data), *Choose image* for
    each place, *Apply* shows the MERGED image, *Create window* under it opens it in a new
    window (the Merge window stays open for another merge, and the new image can be chosen
    in it); OK opens the merged image and closes (no second window of a merge just created);
    **Number of images** sets how many (3 at first, up to 12; remembered): the pictures fill
    two rows column by column (#1 over #2), so more images add columns on the right and the
    window widens — every picture seen (a third row only beside a long list of factors or on
    a narrow screen).  Images of other sizes are
    redimensioned to #1's pixels; the unit follows (m·A, m², A/V, none for A/A).
    *Recalibrate an Image*: X Axis / Y Axis / Z Axis tabs — Source × Factor + Offset
    = Destination (type the factor and offset, or the new amplitude and its unit, or the new
    ends: Left / Right, Bottom / Top, Minimum / Maximum); an X or Y offset moves the image's
    edges (its axes then start there), a negative factor mirrors it, X and Y in different
    units make an image with its own axes; *Square Pixels* keeps the Y amplitude in step
    with X; *Z value*: Relative (the values as shown with relative Z) or Absolute; Z changes
    the channels in the unit of the one shown.  A Z Destination in another unit (e.g. nm for
    heights shown in pm, × 0.001: the same heights) gives the new window's colour bar that
    unit (Z scale control ▸ Unit; the values are kept in SI) and the note "Z in nm" — the bar
    used to choose pm again ("recalibrated (no change)").  *Recalibrate Multiple Images*: choose the
    images (SPM IMAGE Selection), then recalibrate them all the same way: one new window
    each.
    **Remove Lines**: the vertical slider left of the picture (or a click on it)
    chooses the first line, *Number of Lines* how many, the bar on top (two handles; `|<` /
    `>|`: to the left / right edge) the columns — the lines chosen are tinted but stay
    visible underneath (no misclick onto the next line), arrows beside the picture point at
    them and short ticks mark their ends when they do not span the whole width; their colour
    is the one that stands out most on the image's palette (e.g. magenta or blue on the
    browns of Default, red on viridis, yellow on Blue);
    *Removing style* Set Zero (the zero of the values shown) or Average (the lines above and
    below, interpolated).  The picture is a **live preview**: the tinted lines are shown
    already repaired as they are moved (a spike line disappears once they sit on it), and
    it averages the lines that share a screen pixel, as the image window does, so a single
    bad line is never skipped.  Only *Apply* keeps a removal (then others can be chosen),
    *Undo last* / *Redo next*.  **OK applies the removals applied to the image** (a
    processing step: Ctrl+Z undoes it), *Create window* opens the result in a new window;
    lines only previewed, never applied, are left out.  *Multiple Remove Lines*: choose the images first, the same lines
    are removed from each.  In the same drop-down list (Process ▸ Remove Lines):
    **Remove Scars**: the scars — stretches of one to *Maximum width* scan lines that stand out
    from the lines above and below them (a tip change for a moment, a noise burst) by more than
    *Threshold* × the typical difference between neighbouring lines, over at least *Minimum
    length* pixels; *Bright and dark*, *Bright* or *Dark* — found automatically (white on the left
    picture, with their number of pixels) and replaced by the values interpolated across them
    (right picture); OK on the image (Ctrl+Z), *Create window*; the settings are remembered.
    **Remove Spots** (a mouse tool): drag a rectangle around each spot, dust grain or defect; a
    right-click fills the ellipses inside the rectangles in smoothly from the pixels around them
    (Laplace's equation), on the image (Ctrl+Z); Backspace removes the last rectangle, Esc cancels.
    **Correlation**: *Autocorrelation* (the image with itself) or *Cross Correlation* (with
    another image, e.g. the drift between two scans: the position of the peak), with the
    *Correlation settings*: *Duplicate size with zeros* (Yes: every shift once, the result
    twice as large; No: the shifts wrap around), *Padding for non-square images* (Zeros /
    Image (Periodic)) and *Normalize* (1 at no shift); the result opens as an image of the
    shifts ΔX, ΔY, 0 at its centre (the mean of each image is subtracted first).  Or
    *Intensity Histogram*: the values of the image against those of another image of the
    same area, pixel by pixel, as a 2-D histogram (bins; only the values within ± σ of
    their means, or all), with the correlation coefficient r and the least-squares line —
    a preview, then *Create window*.
    **Roughness Analysis**, of the heights as shown (relative Z): RMS roughness,
    minimum, maximum, peak to peak, roughness average (Ra), average height, skewness,
    kurtosis (3 for a normal distribution), plane offset (the measured value of the zero of
    the heights shown) and the *ironed surface* (the surface's own area, from triangles
    between the pixels; heights and lengths in metres), and the histogram in *Number of
    intervals*; *Height units*; *Limits* Auto or Customize (only the heights between Min and
    Max); *Copy to clipboard* (the numbers and the histogram), *Apply*.
    **Flooding** (the window stays open): the heights as shown flooded to *Max.
    Height* — *Find Holes* (the regions below it), *Find Hills* (above), *Find Intervals*
    (between *Min. Height* and *Max. Height*); *Min. Size* (one pixel at first), *Ignore
    borders*, *Include hills in holes* (what a region encloses belongs to it), *View
    centers*, *View perimeters*; *Apply* fills the Flooded picture and the *Info*: the number
    of regions, the first neighbours distance (between centres), their area, volume and
    perimeter length, the area / perimeter ratio and the bearing ratio (the share of the
    image covered).  *Volume / Perimeter / Maximum Height / Average Height / Area Histogram*
    and *Fractal Analysis* (perimeter–area dimension) open as curves, *Copy Data to
    Clipboard* / *Show All Holes* give the table of the regions, *Create Center Map* an image
    of their centres, *Create Window* the flooded image (and the regions' numbers).
    **Grain Analysis** (Image tool bar, coloured grains; the window stays open): the grains —
    *Hills* above the *Level* (particles, islands) or *Holes* below it — marked (*Otsu*: the level
    that best splits the heights in two), touching grains cut along the valleys between their
    summits (*Split touching grains*, summits at least *Summit distance* pixels apart: watershed),
    holes in grains filled, grains under *Minimum area* left out, those touching the image's edge
    too if asked, and those outside a range of any quantity (*Keep* … *from* … *to*); *Use the
    image's mask*: the parts of the window's mask as the grains.  The summary: their number,
    coverage, density and the mean ± standard deviation of their area, equivalent diameter,
    height and volume; **a click on a grain** (highlighted) gives its values; *Show table* /
    *Copy table*: every grain — area, equivalent disc diameter, boundary length, height above the
    level, mean / highest / lowest value, volume above the level, the major and minor axes and
    orientation of the ellipse with the same second moments, the centre, touches the edge;
    *Histogram* of the quantity chosen as curves; *Set as mask* gives the grains to the image as
    its mask; *Create window*: the values inside the grains and the grains' numbers as an image.
    **Terraces & Step Height** (Image tool bar, a staircase): the image cut into terraces along its
    step edges (pixels steeper than the median slope + *Edge threshold* × its spread, widened by
    *Edge width*; pieces under *Minimum area* left out), then **one polynomial background** of
    *Background degree* 0 … 3 (tilt, the scanner's bow) fitted with a height for each terrace —
    *Common step height*: the heights whole numbers of one step **h** (found from the terraces, or
    from a *Step height to start from*, e.g. the crystal's monatomic step), or *Independent heights*.
    The result: **h ± its standard error** (how consistently the terraces are whole steps apart),
    the levels, the residual RMS and a table of the terraces (area, level, height); the pictures
    show the terraces found (coloured) and the image without the background (the terraces flat).
    OK levels the image (Undo: Ctrl+Z), *Create window* opens it in a new window; *Copy results*,
    *Height histogram* (a peak at each terrace, as curves).
    **Curvature** (Image tool bar, the contours of a dome crossed by a red and a blue line): the
    quadric z = a0 + a1·x + a2·y + a3·x² + a4·x·y + a5·y² fitted by least squares to every pixel, or
    to those inside / outside the image's mask; the eigenvalues of its second derivatives are the
    **principal curvatures** κ1 ≤ κ2 (radii R = 1/κ; κ > 0 bends up, κ < 0 a dome), along their
    **directions** φ1, φ2, at the **centre** (x0, y0) where the surface is level (z0 there).  The
    picture shows the two directions through the centre, the graph the image's profiles along them
    with the fitted surface; *Create window* opens the profiles as curves, *Copy results* the numbers.
    **Distortion** (Image tool bar, one button with a list; Process ▸ Distortion), each opening the
    corrected image (every channel) in a new window: *Drift Compensation* (the drift along the fast
    scan axis from the correlation of the scan lines, solved for all lines at once by least squares,
    smoothed, the steady part kept if asked), *Affine Correction* (the lattice vectors from the Bragg
    peaks, or typed, brought onto a square, hexagonal or given lattice), *Perspective Correction*
    (four dragged corners onto a rectangle), *Polynomial Distortion* (two polynomials of the
    coordinates up to the third degree), *Straighten Path* (the band along a spline through clicked
    points), *Unrotate* (the main directions — 2-, 3-, 4- or 6-fold, from the slopes' spectrum —
    turned onto the axes) and *Displacement Field* (random, torn scan lines, or from two images ×
    a factor).
    **Mask** (Image tool bar, a red blob; Process ▸ Mask): a mask marks pixels of an image to treat
    apart — drawn in red over the map (*Show Mask* hides it, it is kept), saved with the window and
    its duplicates.  **Mask Editor**: mark the pixels *above*, *below* or *between* levels (*Otsu*:
    the level that best splits the values in two), the **outliers** (farther than *k* × the typical
    deviation from the median of the 5 × 5 pixels around them: spikes, bad pixels), or draw
    **rectangles** / **ellipses** with the mouse (as many as wanted) — each *Combine*d with the mask:
    replace it, add to it, remove from it, keep the common part; then *Grow* / *Shrink* by pixels,
    *Fill holes*, *Remove smaller than* n pixels, *Invert*, *Clear*, *Undo*.  The mask's uses (on
    the image, Undo: Ctrl+Z): **Interpolate Masked Data** (the masked pixels filled in smoothly
    from the pixels around them: Laplace's equation), **Plane Outside the Mask** / **Fit 2nd Outside
    the Mask** (the surface fitted to the pixels outside the mask — e.g. the substrate between
    particles — subtracted from the whole image), the grains of the Grain Analysis; *Remove Mask*.
    **Image to curve**: every line of the image as shown as a curve against X, in
    a new window of curves (the first curve the bottom line; no legend for many curves).
    **Data readout** (any map: an image, a line or grid spectroscopy, a gate map, a QPI or gate imaging
    stack): move the mouse over the map — a cross on the data point under it with its X, Y and value
    beside it (a gate map: the bias, the gate voltage of the spectrum and the second gate axis), on every
    map of the window; turned on, the mouse pointer goes onto the middle of the map, as for Zoom and
    Profile (an image shown in 3D returns to its top view); kept with the window; the button again ends.
    **Measure data** (any map): two points 1 and 2 to drag on the map clicked last, each held on a data
    point when let go; the window's bottom line gives, most wanted first and closely spaced: — X and Y in
    one unit (a frame, q-space) — their distance and its direction, else the slope ΔY/ΔX (a gate map:
    ΔBias/ΔGate, a lever arm); then ΔX, ΔY, Δvalue; then the values of P1 and P2; it shares the bottom line with the curve tools' Measure and Measure two
    points (one at a time); the button again ends.
    **Find Maximum and Minimum**: drag an area over the image: its highest (green ▲) and
    lowest (red ▼) values are marked and given, with where they are and their difference,
    in the status bar; drag another area, or Esc / a right click / the button again ends.
    **Lattice** (Image tool bar; Process ▸ Lattice, as WSxM's; `gui/lattice.py`): artificial 2D
    lattices drawn over the image — hexagonal, square, rectangular, centred rectangular, oblique,
    honeycomb, kagome, or a material's — with circles, dots, lines (the net, the bonds), the unit
    cell, the vectors, in a colour; several on one image (*Add*), each shown or hidden.  While its
    window is open the lattice is dragged by its circles, dots or lines, and its handles move it
    (white), set V1 (red) and V2 (blue); Alt + arrow keys move it by a pixel; *Find* holds a handle
    let go on the highest / lowest point near it.  The lattices are kept with the window
    (`LatticeLayers.to_state`: only on the same frame of the image) and drawn in its copies.  A
    lattice made by the 2D FFT's **Snap lattice** keeps its **Bragg peaks**
    (`LatticeSettings.bragg`: (h, k) on V1*, V2* — Vᵢ*·Vⱼ = δᵢⱼ — and a colour; user's wish):
    *Bragg rows* draws the **rows of atoms** of each in its colour (`lattice_geometry`: the
    lines k·(r − centre) = n across the image or the patch of sites, 1/|k| apart, under the
    sites with a dark edge), and the window lists each colour's λ; they follow the lattice
    moved, resized or turned.
    **Movie** (Image tool bar ▸ film strip, Process ▸ Movie ▸ Create Movie;
    *Create movie from images*): the images of image windows shown one after the other.
    Its window (redesigned, user's wish) has three columns in the order of the work,
    each with its picture on top (the fields' colour: white, or dark with the dark
    theme), its text under it (wrapped to the picture's width; `_Caption` asks the
    height of its lines, so a column is never squeezed under its picture) and its
    buttons level at the foot of the columns: **Current frame** — the image and where
    it comes from; *Select...* chooses it among the image windows (SPM IMAGE Selection;
    the active image at first), *Add to movie* adds it at the end, *Multiple add...*
    adds several images at once in the order clicked; each frame is the image as shown
    (its channel, with its processing) —; **Last frame added** — the frame added last,
    where it comes from, the number of frames; *Remove* takes it out —; **Movie
    preview** — the frames played (*Delay between frames*, 1 s at first: its label above
    its box, both the column's width, never cut in any language).  Under them
    the **Movie file** (its whole path, read only; *Change file...*; `MOVIE_1.mpp` at
    first, in the folder used last for movies, else the temporary folder), then OK and
    Cancel (Enter: OK — the buttons of the columns are not default buttons).  OK (at
    least two frames) writes the movie file and opens it in a **movie window**: the
    frames one at a time — ⏮ first, ⏪ previous, ▶/⏸ play / pause, ⏩ next, ⏭ last,
    *Loop* (again from the first after the last), the draggable slider, *Frame k / N*,
    the *Delay* — and the *Frame* box above the image.  Frames of another number of
    pixels than the first are resampled to its pixels; the movie has the first frame's
    scan size.  The image tools of a movie window: 2D / 3D view, palette, colour and
    scale bars, Derivative, Derivative advanced, Equalize, Flatten, Smooth, Global /
    Local plane, Fit 2nd and Polynomial fit (global / local) — the processing applies to **every
    frame** —, Rotate (every frame, a new movie), Duplicate, Recalibrate an image,
    Zoom (every frame, a new movie), 2D FFT and Profile (the frame shown; a profile
    follows the frames as they play); the other image tools are greyed out.
    Settings ▸ Palette range: each frame its own colour range (*Fit to
    frame*), or one range for the whole movie (*Fit to movie*, the contrast chosen
    then stays from frame to frame).  For movie windows only: **Average frames** (the
    mean of every frame as displayed, one image in a new window; frames of one unit),
    **Remove frames** (the current frame, from it to
    the last, or from the first to it — choose the current frame there, *Apply* removes
    them, OK applies the choice and closes, Cancel puts the movie back), **Frame to
    image** (drop-down list: the frame shown, or *All frames to images*: each frame in
    its own image window, with the movie's processing still undoable there).  Movie
    files (`.mpp`, this program's: the frames and the window's settings — processing,
    colours, delay) open with File ▸ Open and the data browser, File ▸ Save As ▸
    *Movie* saves a movie window again, and sessions keep movie windows as `.mpp`
    files.  (WSxM's own `.mpp` movies are another, undocumented format and are not
    read; legacy WSxM `.mot` movies open as a grid of frames.)
    What a curve window already has
    is not repeated there: the *Normalise* box, and inside each graph the "A"
    button (whole curves / whole image again, shown after zooming; point at it
    for its description) with the **grid** button next to it (both appear while
    the mouse is over the graph); Undo / Original are in the Process menu
    (Ctrl+Z).  Graphs of curves open **without grid** and with a **dashed line
    at x = 0** (zero marker; not on the profile of a line, whose x is the distance).  In grid and line-spectroscopy windows the tool
    bar follows the part clicked last (map → Image, spectrum/profile/waterfall
    → Curve).  New image or curve tools are added to these tool bars
    (`MainWindow._build_tool_context_bars`).  Image processing works on STM/AFM
    images for now (greyed out on grid/line maps).
  * Images: channel / direction selector, colour bar (colours: Palette setting), cursor
    read-out.  The **colour scale goes from the lowest to the highest value**
    of the image as shown (after any processing) and numbers both ends; its
    two handles rest at the ends of the bar — drag one inwards to stretch the
    colours over part of the range (the other end keeps its value exactly); each
    handle is drawn in a colour that stands out on the palette's colour at its end
    (the opposite hue; orange-red on black, white or grey), thicker under the mouse;
    *Restore Image Z scale* in the Z scale control goes back.  Grid and line
    maps leave out the 0.5 % most extreme values, so that one spike does not
    turn the map black (not the QPI stacks of maps measured one at a time: they
    keep the scale of their image windows).  **A double click on the colour bar** (of an image, a grid or
    a line map) opens the **Z scale control** (a single click does nothing, so the bar's arrows can be dragged
    freely).  Its numbers are in **the
    unit of the map's colour bar** (e.g. fA for a lock-in map of −10 … 380 fA, even
    with a 38 pA spike in it), which changes with the range as the bar's does:
    *Image Z Scale* (the map's own colour range: lowest to highest value; read only), *User Z Scale* (the range the colours spread over) and *User Z
    Offset* (where it starts above the start of the image's range: 0 when the dialog
    opens on the default colours), the lowest and highest value of the map (so that a
    spike outside the colour range is told), the image as it will look, and the
    *Final Z Scale* — **the same colour bar as next to the map** (colours, numbers,
    unit and arrows: drag an arrow inwards, let go and the bar shows the new range
    end to end), its two ends also typed in; the arrows of the boxes step by ~1 % of
    the range.  *Saturate each end* (+ *Apply*) spreads the colours over the values but
    the given percentage of the lowest and of the highest ones (0 %: lowest to highest
    value), *Symmetric About 0* sets −m … +m (m the larger end: zero in the middle of the
    bar, for difference or phase maps).  The **Colour Bar** group sets the look of the
    map's colour bar: **Numbered ticks** (Auto: round values and the two ends, as
    before; 2 … 21: that many numbers evenly spaced from end to end, both ends
    included), **Decimals** (Auto, or 0 … 8 digits after the decimal point for every
    number), **Font size** of the numbers and the label (Auto: the program's font),
    **Bar width** (px), the **Unit** of the numbers (Auto: the prefix follows the range,
    e.g. pm; or one chosen: fm … km, e.g. nm for heights of a few hundred pm), the
    **Label** (the map's quantity at first, its unit added and
    following the numbers; type another name, or untick it for no label — the numbers
    keep their prefixed unit) and *Default* (the bar as at first).  The bar makes room
    for wider numbers, the map's copies (Copy With Scale, Copy Enhanced Metafile With
    Scale, Copy Scale Bar) show it as on screen, and the look is kept with the window
    (duplicates, saved sessions).  The map follows each change; *OK* keeps it, *Cancel*
    puts the colours and the bar back, *Restore Image Z scale* goes back to the map's own range (the only place
    for it: no Full Colour Range in the Process menu or the Image tool bar), *Copy to
    Clipboard* copies the colour scale with its values (the numbered ticks, decimals and
    font size chosen) as **vector graphics** (as in Palette setting, below).  With
    relative Z, values relative to the lowest value as the colour bar.
    **Image drawn settings** (Process menu; the pencil over an image, beside Palette
    setting and Colour Bar in the Image tool bar; images and the maps of grids and
    lines), as the Curve drawn settings of graphs: for **each of the four axes** —
    bottom and top (X), left and right (Y), each on its own — whether it is **shown**
    (its title: the *Titles, lines, colours and font* tab, below),
    whether the **numbers** are, the **numbered ticks** (Auto:
    round values and the two ends; 2 … 21: that many, evenly spaced from end to end),
    a **tick spacing** instead (a numbered tick at every multiple of e.g. "2" — in the
    unit of the numbers — or "500 pm"), whether the **two ends are numbered** (unticked:
    round values only, not e.g. 25.52 nm), the **decimals** (Auto, 0 … 8), the numbers
    **turned** (0°, 90°, 180°, 270°), the **small ticks** between two numbered ones (0 …
    9) and the side of the **ticks** (Outside, Inside, Both sides, None); a **log10
    scale** of X and of Y (both axes of it).  Below them the **Image size**: the image
    alone — without axes, numbers, titles or colour bar — exactly *width × height*, in
    **px** or in **cm** as copied and saved (96 pixels per inch; switching the unit keeps
    the size); the **window is resized** to it (a window that cannot get smaller, e.g.
    for its controls, keeps the image at its size, centred in more room; a pane beside
    the map, such as the cuts of a line or gate window, keeps its own size).  An image
    that keeps its true proportions links the height to the width (and back); the maps
    that fill their room (gate maps...) take any width and height.  At first the bottom and left axes carry
    the numbers and titles and the top and right ones are plain lines framing the
    image; tick Numbers on the top or right axis to number it too (in the unit of the
    bottom / left one).  The *Titles, lines, colours and font* tab — *Titles and
    font*: the **titles** of the four axes, each ticked to be written along its axis (empty: the window's own;
    its unit is added and follows the numbers; it always stays centred on its side of
    the image, also renamed, larger or bold — as the colour bar's title), with the
    buttons **B**, **I**, **U**, **X₂**, **X²** beside it for the letters chosen —
    bold, italic, underlined, subscript, superscript, e.g. *V*<sub>g</sub>,
    10<sup>12</sup> — or, nothing chosen, what is typed next, **Ω** for Greek
    letters and symbols (Δ, μ, °, ±, Å, ħ…; HTML allowed: `<b>`, `<i>`, `<u>`,
    `<sub>`, `<sup>`; on the map and in its copies) and **$x$** for LaTeX math between dollar signs
    (`$V_\mathrm{bias}$`, `$\Delta E$`, `$10^{12}$`, `$\sqrt{T/T_c}$`: drawn as printed — italic letters, subscripts,
    superscripts, Greek letters, symbols — in every title, legend name, text and label of graphs and maps, kept as
    text in vector copies; `\$` writes a dollar sign; Help ▸ User manual ▸ LaTeX math in texts lists what is
    understood), the **font** (of the titles,
    numbers, texts and colour bar), the **size of the numbers** and **of the
    titles**, **bold** or **italic** titles and the **unit in titles** — X (nm),
    X [nm] or X / nm (the colour bar's label too); *Lines and ticks*: the **axis line
    width**, **tick width** and **tick length**; *Colours*: the **background** around
    and behind the map — its margins, axes and colour bar (user's wish; e.g. dark;
    Auto: the program's, light or dark with the theme — View ▸ Theme ▸ Graph Colours;
    `ImagePlot.setBackground`, so a background chosen is in the copies as pictures, while
    vector copies stay transparent around the map as graphs' do) —, of the axis lines and
    ticks, of the numbers and of the titles (Auto: the program's, light or dark with the
    theme — or, on a background chosen, contrasting with it: black on a light one, light
    grey on a dark one, `ImageDrawStyle.shown_colours`, so the numbers stay readable
    when only the background is changed; the colour bar's too; the Auto swatches show the
    colour drawn).  The *Saved settings* tab: **Journal style** (black on white, Arial 9 pt numbers
    and 10 pt titles, round numbers, a small tick between numbered ones, ticks outside
    on the bottom and left axes), **Save…** / **Load…** the look in a file, **Set as
    default for new maps** / **Program's look for new maps**.  **OK to all** gives the
    look to every map in the workspace.  What is saved, loaded or given to other maps is
    the look only: each map keeps its own titles, log10 scales, texts and image size.
    **Copy / Paste Image Design** (the list of the Image drawn settings button; Image
    menu) copies the whole design of the selected map — its Image drawn settings with
    its titles, texts written on it and image size, the look of its colour bar and
    whether it is shown, the look of its scale bar (place, length, colour; pasted on a
    map that has one) and its palette, reversed or not — and gives it to the map
    selected next (an image in its 3D view is shown in 2D); its data, Z scale and zoom
    stay its own (a log10 scale only where its values allow it).
    **Double-click an axis** of a map (its line, numbers or title; not the colour bar,
    whose click opens the Z scale control) to open Image drawn settings at the title of
    that axis.  The map follows each change, *Cancel* puts it
    back, *Default* gives its look at first; the settings are kept with the window
    (duplicates, sessions) and drawn in its copies.  A **log10 scale** is possible for an
    axis whose values are all above 0 (not a scan starting at 0, e.g. a recalibrated
    image with an offset, or an image with its own axes such as frequency × bias): the
    image is drawn with its pixels spread over the logarithm of the axis (also in its
    copies), the decades numbered (within one decade 1, 2, 5 × it) with 2 … 9 × them as
    small ticks, the proportions free and the scale bar hidden; the read-out gives the
    values under the mouse.  The mouse tools that draw on the image (Zoom, Profile, Local
    plane, Find Maximum and Minimum, Select points / areas, Paste Profile, Localize
    acquisition) refuse an image with a log10 axis (switch it off to use them), and a
    log10 scale waits until the profiles and Localize acquisition marks drawn on the
    image are removed.  Processing comes
    from the **Process menu** / Image tool bar — *Process ▸ Plane ▸* **Global plane**
    (the best plane through the whole image subtracted, at once, in a **new window**
    "… (global plane)"; the window it comes from is not changed; also on grid
    spectroscopy windows — every map — and line spectroscopy windows — the map) or **Local plane**
    (the image's window comes forward and the mouse pointer goes onto the image when the
    tool starts, as for Zoom and Profile — also Fit 2nd and Polynomial fit (local) —; drag one or
    more areas on the image with the left mouse button — a
    dashed green rectangle follows the mouse while it is drawn, then stays as a green
    rectangle snapped to the pixels it covers; Backspace removes the last one —
    then right-click: the single best plane through all the areas is subtracted from
    the whole image, e.g. to level one terrace of a stepped surface, and the result
    opens in a **new window** "… (local plane)" with the same channel and colours;
    while drawing, the mouse does not move the image and the bottom line shows the
    pixel and value under it; Esc, Local plane again or another window cancels),
    **Fit 2nd (global)** and **Fit 2nd (local)** (the same as Global plane and Local
    plane, with a **2nd-order polynomial surface** a + b·x + c·y + d·x² + e·x·y + f·y²
    instead of a plane: removes a bow, e.g. from the pendulum-like motion of the
    piezo scanner in very large scans; new windows "… (fit 2nd global)" and "… (fit 2nd
    local)"; the areas need 6 pixels with data at least; written in the processing bar
    as *global 2nd-order fit subtracted* / *local 2nd-order fit subtracted (2 areas)*),
    **Polynomial fit (global)** and **Polynomial fit (local)** (the same with a
    polynomial surface of **any order n** chosen by the user, 1 to 20: every
    x^i·y^j with i + j ≤ n, (n + 1)(n + 2)/2 coefficients; the *Polynomial Fit* window
    shows the image before — *Actual* — and with the surface subtracted — *Fit
    subtracted* —, following each change of the *Order (n)*, and OK opens the result
    in a **new window** "… (fit 3rd global)" / "… (fit 3rd local)"; the order is
    remembered.  Global: the window opens at once.  Local: draw the areas as for
    Local plane, then right-click: the window opens with the areas in green; areas
    with fewer pixels than coefficients are reported there and OK waits for a lower
    order.  Written as *global 3rd-order polynomial fit subtracted* / *local 5th-order
    polynomial fit subtracted (2 areas)*; history steps {"step": "poly_fit", "order": n}
    and {"step": "local_poly_fit", "order": n, "regions": [...]}.  Every surface fit
    — plane, Fit 2nd, polynomial — is written in Chebyshev polynomials of x and y
    (−1 to 1 over the image) and solved from the moments of the fitted pixels with
    two refinements on the residuals, an exact QR least squares of the pixels when
    that is badly conditioned (a high order through small areas far apart)),
    **Flatten** (icon button; the "Flatten filter" window, with the image before
    — *Actual* — and after — *Filtered*: *Simple Flatten* subtracts from each scan
    line (*Rows*) or column the function fitted to it: its average (*Offset*), a
    straight *Line* or a *Parabola* — or a **robust line correction** that adsorbates, islands
    and spikes do not throw off: the line's **Median** (anything covering less than half of a
    line is ignored), the **Median of differences** (each line matched to the one before by the
    median of their pixel-by-pixel differences, the first line kept: steps and features that go
    on from line to line do not move the lines) or the **Trimmed mean** (the mean without the
    *Trim* % highest and lowest values of the line); **Flatten plus** fits that function to the
    *substrate* only — the lowest pixels of the image, *Substrate area (%)* of it
    (60 % each time the window opens),
    found iteratively, outside the regions drawn on the left picture (*New region*,
    *Remove region* — the one clicked, else the last —, *Remove all regions*, *Mark
    regions in filtered image*) — so that islands cast no shadow along their lines;
    *Left pane image* ▸ *Calculated substrate* shows it in white; the preview follows
    each change, *Apply Flatten Plus* recomputes at once.  *OK* applies the flatten to
    the window, *Create window* opens the result in a new window "… (flattened)"; the
    last settings are offered again (only these two flattens are offered).  The data browser's *Flatten* option applies
    Simple Flatten — Parabola, Rows — at once, without the window), *Derivative* (the conventional one, along the
    scan lines, per pixel, from the neighbouring pixels), **Derivative advanced**
    (*Interval Width* Auto = the neighbouring pixels,
    *%* of the image's width / height or a number of *Points*; a *Model*: *Linear
    fit* (slope of the straight line fitted to the interval), *Central
    difference* (over the interval: sharpest, noisiest), *Cubic fit* (Savitzky–Golay:
    smooths like the linear fit but keeps atoms and step edges sharper) or
    *Gaussian smoothed* (smoothest, for noisy images); and the *Direction*: X along
    the scan lines or Y across them, bottom to top; pixels without data stay without
    data; the settings are remembered and listed in the processing bar, e.g.
    *derivative advanced along x (linear fit, interval 36 points)*), **Equalize**
    (the "Equalize" window: the image as it is — *Actual image* — and equalized,
    and its *Height distribution chart* — green bars, lowest heights on the left.
    It opens with the **default equalize**: the heights clipped to their
    mean ± 2.25 standard deviations (within the lowest and highest height), the two
    lines of the chart (grey) there and the clipped parts shaded — the same as the
    data browser's *Equalize* option, which applies it at once; *equalized
    (default: mean ± 2.25 σ)* in the processing bar, the range found again from the
    image it is applied to.  Then **left click** on the chart moves the start of the
    range — the left line — and **right click** its end — the right line; click or
    drag, the other line stays —: the heights below the range take its start value,
    those above its end value, so that the contrast spreads over the range, e.g. one
    terrace; the heights stay in their unit, and the range is written under the
    chart and in the processing bar, e.g. *equalized (range 34.12 pm … 74.45 pm)*.
    *Default equalize* goes back; *OK* applies it to the window, *Create window*
    opens the result in a new window "… (equalized)".  Sessions saved before keep
    their histogram equalization, values 0…1: *histogram equalized*), **Smooth** (icon
    button; the standard 3 × 3 smooth: each
    pixel replaced by the average of itself and its 8 neighbours — at the edges the
    pixels there, pixels without data left out and kept without data; at once, no
    window to fill in, in a **new window** "… (smoothed)"; Smooth again on that window
    smooths more; *smoothed (3 × 3)* in the processing bar), **Gaussian smooth** (icon
    button; the *Gaussian Smooth* window: *Raw data* and *Filtered data* pictures,
    *X* and *Y Decay Distance (matrix points)*: each pixel becomes the average of the
    pixels around it weighted by exp(−(dx/X)² − (dy/Y)²), so the weight falls to 1/e at
    the decay distance, kept up
    to 3 decay distances; 0 = no smoothing in that direction; edges and pixels without
    data as for Smooth.  The filtered picture follows each change; *Apply* smooths the
    window's image, *Create Window* opens a new window "… (Gaussian smooth)", *Exit*
    closes; the distances are remembered), **Matrix convolution** (icon button; the
    *Matrix Convolution* window: *Matrix coefficients* (5 × 5, the centre is the pixel
    itself), *Matrix selection* with the predefined matrices — **Laplacian** (at first, every
    time), Derivative_x (dZ/dX), Derivative_xy (dZ/dX+dZ/dY), Derivative_y (dZ/dY),
    Identity, Smooth_3x3 / _normalized, Smooth_5x5 / _normalized — and your own: typing
    a coefficient makes a *User defined* matrix, *Save* keeps it under a name for the
    next times, *Remove* forgets a saved one; *FILTER* shows the result of typed
    coefficients (a matrix chosen in the list is shown at once); *OK* opens the result
    in a new window "… (Laplacian)".  The matrix is convolved with
    the image rows going upwards: the top row weighs the pixels above, the left column
    the pixels to the right — so Derivative_x really gives dZ/dX, Derivative_y dZ/dY
    upwards and Derivative_xy their sum; coefficients 0 are left out, the edge pixels
    are repeated beyond the edges; the values keep their unit, named e.g. "Z
    (Laplacian)", without relative Z), **Nonlinear Filters** (icon button, a 3 × 3 window with "M";
    each pixel from the values of an n × n window, 3 … 21 pixels: **Median** — spikes and
    salt-and-pepper noise gone, edges kept sharp —, **Conservative denoise** — the pixel clipped to
    the lowest … highest value of its neighbours: only pixels standing out alone change —,
    **Minimum** / **Maximum** — the heights eroded / dilated —, **Kuwahara** — the mean of the least
    varying of the four corner squares of the window: noise smoothed, edges kept; *Raw data* and
    *Filtered data* pictures; *Apply* on the image, *Create Window*; the choice is remembered);
    each use adds a
    step, so the same step can be applied several times; *Undo Last Process*
    (Ctrl+Z), *Restore Original Data*, *Reverse* (the colours), *Colour Scale Bar*
    (show/hide) — and from
    the options ticked in the Data Browser when it loads an image (applied in
    the order Plane, Flatten (parabola), Derivative, Equalize (default), as in the previews).  The
    file data are never changed.
    **Palette setting** (Image tool bar, *Process ▸ Palette Settings...*; any map —
    image, grid or line map): the *Palette settings* window.  The map with the
    palette; its **red, green and blue curves** in a black frame (entries 0 … 255
    from left to right, intensity upwards) — choose the colour (*Color Selection*),
    **drag its control points** with the mouse, click to add a point, right-click a
    point to remove it; *Invert*, *Undo*, *Redo*; *Brightness* and *Contrast* (a
    field with small up / down arrows beside it, outside the field so that the value
    is never hidden — hold an arrow to repeat; the keyboard arrows and the wheel work
    in the field too — and a slider right under it, in one narrow column);
    *Smooth* (the selected curve as a spline, reaching its ends with the slope of its
    end segments — *Derivate Automatic* — or flat — *Zero*; small signs beside them
    show the spline and the two curve ends); *Replace a palette
    position with other color* (one entry in a colour of its own, *Active*);
    *Palette Mode* Continuous or Discrete (bands of colour); on the right the palette
    as a colour bar with the map's range over the whole height of the window (laid out
    compactly), and below it *Copy to Clipboard*, which copies the colour
    scale as **vector graphics** — on Windows an Enhanced Metafile and an SVG: the bar
    is **one rectangle filled with a gradient** of the palette's colours (its stops at the
    palette's own points, within 1 intensity level; discrete palettes and a colour of
    its own keep sharp edges), the ticks and values lines and text, all editable.
    Presentation and drawing programs paste the SVG, other programs the metafile (where the
    bar is one gradient fill).  Below, the **list of
    palettes** — the palette is shown as soon as it is the current one, by a click or
    with the **arrow keys** (↑ ↓, Page Up/Down, Home/End).  The window **opens on the
    map's palette**: its file chosen in the list, or — a palette of no file of the folder
    (edited and not saved, brought by a copied window or a session, or of another
    folder) — an entry of its own, in italics, first in the list, to come back to it
    (the list taking the keyboard focus never changes the palette).  Listed: the palettes of the **palette folder** — the **one folder all the
    colour maps come from**, chosen by the user: *Selected Folder* here (*...*), the
    same setting as *File ▸ Settings ▸ Palette folder*.  At first it is
    the program's folder `palettes/`, which holds the program's own maps as `.lut`
    files in this program's format (Default, Nanox, Gray, Blue-White-Red, viridis,
    inferno, plasma, magma and others).  **Default** is the **default palette of the
    program**.  The program also keeps the definitions of Default and Nanox, for a
    palette folder without them.  The folder may be any folder of `.lut` palettes,
    e.g. WSxM's `lut` folder (`C:\ProgramData\WSxM\WSxM 5.0 Develop 11.0\lut`).  **Two
    files with the same name are listed once** — the one in this program's format.
    *Save palette* (floppy) saves it as a `.lut` file in **this program's format** in
    the palette folder; *Create new merged palette* joins two palettes (one over the
    lower entries, one over the upper ones, at a chosen entry).  *OK* gives the
    palette to the window (a changed palette not saved is called "… (edited)"); it is
    copied, pasted and saved in sessions with the window.  **Palette setting is the
    only way to change the colours of a map**: the image, grid and line windows have
    no colour box of their own.
    **Palette files (`.lut`)**: this program's palettes start with the header
    `YiSPM palette file` / `Format version: 1` / `Palette mode:
    Continuous|Discrete`, then the control points of each colour in `[Blue Info]`,
    `[Green Info]`, `[Palette Generation Settings]`, `[Red Info]`, `[Header end]`
    ("(entry , 255 − intensity)"; details in `gui/palettes.py`).  WSxM's palette
    files (header "WSxM file copyright …" / "New Format Palette. 2001" / "Image
    header size") are read as they are.
    **Scale bar**: every image and map (grid and line maps too) shows a
    white **scale bar** at the bottom left — a bar with ticks and its length written
    above it, e.g. *2.8 nm* (20 % of the image width, rounded to two digits), in the
    unit of the X axis: a length, a reciprocal length on a 2D FFT (*1.3 1/Å*), a
    voltage on an image made of curves (*500 mV*), pixels on an image without a
    size — also in
    Edit ▸ Copy and the saved pictures; it measures the sample when the image is
    zoomed.  Image tool bar, one button with a drop-down list: **Show scale bar** (blue
    "S", the button at start) hides / shows it, **Edit scale bar** (yellow "S", in the
    list) opens the *Edit Scale Bar* window with a preview: the
    outer arrows put the bar in a corner, the circle in the centre, the inner arrows
    move it one step; *Show scale bar*, *Use default color* (white) or *Change
    color*; *Scale measures*: *Percent* (X axis %) or *Length* (e.g. in nm).  The
    image follows each change, Cancel puts the bar back; it is copied, pasted and
    saved with the window.  Also in the **3D view**: at the same place (from the left
    and bottom edges), on the plane of the lowest point of the surface, along X — it
    turns and tilts with the surface (and is in its copies and saved pictures); Show /
    Edit scale bar work there too.  The axis lines always frame the
    image exactly (no white gap between them and the image), also when the numbers
    of an axis or of the colour bar take more or less room.
    **3D view** (Image tool bar ▸ the *2d / 3d* button with its drop-down list,
    or Process ▸ *Top view* / *3D view*): images open in the top view (2D); the
    3D view draws the image as a lit solid surface, with the window's colour map
    and contrast as texture.  A click on the button switches to the other view.  In
    3D: drag with the left mouse button to rotate (sideways) and tilt (up and down),
    the wheel zooms, drag with the right button to move the picture (a quick picture
    while dragging, the full one on release).  **3D settings** (the button next to
    it; "3D Settings and Preview", with a preview and *Preview quality*
    High…Low): *Display type* (Textured shaded solid, Non textured shaded solid,
    Textured non shaded solid), *Projection* (Orthogonal, Perspective), *Angles*
    (rotation, tilt: 0 = seen from above), *Scales* (Z scale — 1: the height range
    is 30 % of the width, the lowest point stays in place —, X-Y scale, *Keep
    proportions between scales*), *Offsets* (X, Y: move the picture; Z: lift the
    surface above its base), *Draw Surface Base* (walls down to a base, in the
    *Base* colour), *Draw Axes* (X, Y, Z with their lengths), *Draw Amplitude
    Information* (the X, Y, Z ranges, in the *Amplitude* colour), the light (*Light
    source angles* — or click / drag on the sphere —, *Ambient*, *Diffuse*,
    *Specular reflection*), the *Texture* (the image's own colours, another open
    *Image...* — e.g. a current map on the topography — or a *Bitmap...* file) and
    the *Background* colour.  *3d Printing*: *Preview* shows the solid as printed,
    *Save...* writes it as an STL file (surface, walls and bottom; largest side
    100 mm).  *OK* shows the image in 3D with the settings, *Set as default* keeps
    them for the images opened from now on (also after closing the program),
    *Restore* goes back to the program's.  The 3D view and its settings are copied,
    pasted and saved with the window; Edit ▸ Copy copies the 3D picture and File ▸
    Save As ▸ PNG / TIFF / JPEG saves it (vector formats and the data matrix stay
    those of the image).  The image is drawn by the program itself (no graphics
    card needed), about a second for a full picture.  ("Draw Profiles" waits for
    profiles on images.)
    The axes frame the image exactly (axis lines on all four sides; ticks and
    numbers on the bottom and left ones only, which always number their
    minimum and maximum, e.g. 0 and 9.872 nm) at any window size; zoom with
    the mouse wheel, the small "A" button shows the whole image again.  The
    title bar of image and grid windows shows the image size next to the file
    name (e.g. "A260813.171838.dat — 9.87 nm × 9.87 nm"); the windows of the
    workspace show no icon in their title bar (user's wish: the program's logo on
    the main window only).  An image window
    opens at 605 × 632 pixels (a square image and its colour bar fill it; smaller
    if the workspace is).
  * **Contour lines** (`Process ▸ Contour Lines`; the button just left of 2D FFT
    in the Image tool bar): the lines of equal value of any map drawn over it —
    levels evenly spaced, every step from a level, or those typed —, their
    colour, width and style, a Gaussian smoothing first; the length of each
    level's lines.  Marching squares (saddles decided by the cell's mean),
    part of the map's design (copies, saved pictures, sessions).
  * **Export Video** (`File ▸ Export Video`): a movie, or the maps of a grid or
    QPI stack through its sweep, as MP4 (H.264, Qt Multimedia), animated GIF
    (written here: median-cut palette, LZW) or AVI (Motion JPEG, written here):
    frames from … to (backwards too), frame rate, the map as shown or the plot
    with its axes, width, the bias written on each frame, quality.
  * **Text generator** (`Process ▸ Text Generator`; the button beside Insert texts
    in the Image tool bar, and in the Curve tool bar): a text made of the metadata
    of the active window (image, movie, curves, grid or line spectroscopy, gate or
    QPI map), written on the plot clicked last — its map (a text of Insert texts)
    or its graph of curves (a text of its drawn settings) —, or copied.  Tick the
    fields on the left (*Search* by name or value): the text follows the **order
    they are ticked in** (drag one, or Up / Down, to move it).  Three groups:
    **Measurement** — worked out from the data whatever the format: setpoint bias
    and current, tunnelling resistance, conductance, G/G₀, lock-in modulation and
    frequency, amplifier gain, temperature, magnetic field, gate voltage, date,
    time, window name, file, folder, format, content, channel, scan size, pixels,
    scan angle, frame centre, sweep (signal, range, points, step), spectra /
    curves, line length, tip position, frames, processing, comment —; **General**
    (every entry of Metadata ▸ General) and **File header** (every entry of the
    file's header; a number whose unit its name gives written with its prefix).
    Each field has a **label** of your own if you wish (X₂ / X²: letters lowered
    or raised, e.g. V<sub>s</sub>, I<sub>t</sub> — the labels at first; B, I, U,
    Ω), a **separator** (a comma at first; semicolon, space, bar, slash, new line
    or your own), what stands between a label and its value (=, colon, space,
    nothing), the significant digits and the size; a preview shows the text.  E.g.
    *V<sub>s</sub> = 500 mV, I<sub>t</sub> = 100 pA, T = 4.3 K*.  A field a window
    does not have is left out of its text.  The choice is kept for the next start
    and saved with the sessions (restored when one is loaded).
  * Spectra: tick the channels to plot (backward sweeps dashed).  A window of curves
    opens on the **dI/dV** signal when the file has one with data (a lock-in output:
    Createc "Lock-in X", Nanonis "LI Demod 1 X"..., or a channel called dI/dV), its
    forward and backward sweeps; else on its first channel with data.  Every window
    of curves opens at 850 × 540 pixels (smaller if the workspace is): opened from a
    file, a profile, Paste, Duplicate, and from a session too — there in its saved
    place, not at its saved size.
  * **Curve processing** (Curve tool bar icons, or Process ▸ Curves; spectrum, grid
    and line windows — on grids and lines every spectrum is processed):
    * *Derivative*: the conventional numerical derivative (neighbouring
      points); apply it again for the second derivative.  Unit and name follow
      (A/V → S, "d(Current)/d(Bias)").
    * *Curve derivative settings*: **Interval
      Width** *Auto* (neighbouring points), *%* of the curve's points or a
      number of *Points*: at each point the slope of the straight line fitted to
      the points of that interval centred on it (fewer at the curve ends) — a
      wider interval smooths the noise.  An interval longer than the curve is
      refused.
    * *Invert the curve (Y-axis)*: y → −y.  *Invert the curve (X-axis)*: the
      curve mirrored about x = 0 (x → −x, e.g. the other bias sign convention;
      windows of curves only — grids and lines keep their bias axis).
    * *Smooth*: each point replaced by the average of itself and its two
      neighbours (3 points of equal weight, as the image's 3 × 3 Smooth; at the
      ends the 2 points there; missing points left out); apply it again to smooth
      more.  (Windows saved before keep their Gaussian 1-2-1 smoothing.)
    * *Redimension* (*Current number of points*, *New number of
      points*): the curves on that many evenly spaced points over the same x
      range (and sweep direction), values interpolated linearly; windows of
      curves only, like Invert X.
    * *Zoom*: then drag a rectangle over the graph with the mouse; when the
      mouse is released, the curves between its left and right sides open in a
      new window ("… (zoom)") framed like the rectangle (click Zoom again to cancel).
    * *Multiple zoom* (in the Zoom button's list, as for images): choose windows
      of curves against the same X unit, then drag the rectangle over the active
      graph: the same area of every chosen window opens in a new window (the same
      Y range where the values have the same unit).
    * *Measure*: move the mouse over any graph of curves of the window (e.g. both
      cuts of a line spectroscopy): the data point nearest to the mouse (on the
      screen, of any curve shown) is marked with a blue cross, its X and Y values
      beside it and dashed lines to the axes, and the window's bottom line gives
      them (with the point's number, e.g. *point 37 of 201*).  A click on the graph
      fixes the point — it stays on that point when the curves are drawn again,
      e.g. when a cursor of a line spectroscopy moves —, another click follows the
      mouse again.  Click Measure again to stop (Measure and Measure two points
      replace each other).
    * *Measure two points*: two numbered lines to drag along the graph; the
      points where they cut the (first) curve are marked (blue crosses), and the
      window's bottom line gives ΔX and ΔY (from point 1 to point 2) and the
      *Area* under the curve between them (∫ y dx).  In the window of a profile, the
      profile's line on its image shows where the two lines are (white crosses,
      numbered 1 and 2 as in the graph), following them as they are dragged and the
      line as it is edited.  Click again to stop.
    * *1D Fourier transform*: a window with the curve's *Profile info*
      (average, max height = highest − lowest value, roughness = RMS about the
      average, average slope of the fitted straight line), the amplitude of its
      Fourier transform against k = 2π/period (rad per x unit, up to π/Δx; k = 0
      is the average; unevenly spaced points are resampled), *Find maximum* (the
      highest peak with its k, period, amplitude and phase), and *Create Window*
      (the components ticked — amplitude, phase, real / imaginary part, power,
      power spectral density —, of the curve or of every curve of the graph, as
      a new window of curves).  Options (kept): a window (none, Hann, Hamming,
      Tukey α, Blackman, Blackman–Harris, flat top; amplitudes corrected for it),
      the trend removed (mean or straight line), zero padding (× 2 … × 16), the
      component shown, a logarithmic scale.
    * *Find peaks*: the most prominent peaks (or dips) of a curve — the local
      maxima ranked by their prominence — marked and numbered, with a table of
      their position (the vertex of a parabola through the top three points),
      height, area (from foot to foot) and width (FWHM) over a background of zero
      or the straight line between their feet; in the order of prominence or
      along X; *Copy table*.  *Look for: Level crossings*: where the curve crosses
      a level (the iso-points), rising or falling, with the slope there.
    * *Statistics*: the quantities of a curve over a range of X (a band on the
      graph) — minimum, maximum, mean, median, Ra, Rq, skewness, excess
      kurtosis; projected and developed length, variation, areas (positive,
      negative), mean and RMS of the curve as a function — and its functions:
      height and slope distributions (and cumulative), ACF, HHCF, PSDF (Create
      window).
    * *Graph level*: each curve minus its least-squares straight line (a
      processing step, Undo: Ctrl+Z).
    * *Graph align*: the curves of the graph shifted along X onto a reference
      curve (the widest proposed), each by the shift that makes the mean squared
      difference over their overlap smallest (a minimum overlap; offsets in Y
      ignored if asked), refined between points; in a new window.
    * The steps are listed in the processing bar, come before the
      normalisation, and Process ▸ *Undo Last Process* (Ctrl+Z) / *Restore
      Original Data* remove them; they are
      copied, saved and pasted with the window.
    * *Curve drawn settings* (pencil; with what
      journal figures need) — the look of the graph
      clicked last, in six tabs:
      * *Colour & general settings*: colours of background, frame, axis titles,
        grid & ticks and scale numbers — each on **Auto** at first (None: the
        program's, light or dark with the theme, View ▸ Theme ▸ Graph Colours; its
        *Auto* button beside each swatch, the swatch showing the colour drawn; settings
        saved before Auto with the old program colours — black on white — are read as
        Auto, `LEGACY_COLOURS`) — (*Print colours*: black on white, chosen; *Default
        colours*: all on Auto); the texts and arrows on Auto take the titles' colour; lines / circles / lines and circles / bars; the **waterfall**:
        each curve moved from the one before by a step along X and / or Y (typed
        with its unit, e.g. *0.5 nA*) — stacked spectra; **curves coloured by a
        palette** (any palette of the palette folder, reversed or not): one
        colour per curve from the palette's low end to its high end in the
        curves' order, or each point coloured by its value (Y), between the
        lowest and highest of all the curves or of each curve (the legend shows
        the palette's middle colour); the legend, the window's list of channels
        and the list of names of *Grid, legend & label* show the palette's
        colours too (the *Curves* tab's colour greyed meanwhile).
      * *Curves*, for each curve (Line 0, Line 1, ...; *Same for all curves* gives
        the settings but the colour and name to every curve): shown, colour, line
        style, width, **opacity**; the line *Straight*, **Spline** (a smooth
        cubic spline through the points; along the points when X goes back and
        forth) or **Steps** (centred on the points); its **Y axis**: *Left* or
        *Right* — a **second Y axis** with its own scale (e.g. dI/dV next to the
        current: its range in *Scale & axis settings ▸ Right*, numbered whatever
        the style, its title the curve's quantity; it follows the zoom);
        **symbols** (circle, square, triangles, diamond, pentagon, hexagon, star,
        plus, cross; size; hollow) **on every n-th point** only if wanted (dense
        curves stay readable); **error bars**: ± a value (typed with its unit,
        e.g. *2 pA*), ± a percentage of the value, ± another curve of the graph
        (e.g. a standard deviation, point by point) or ± its own errors (those that
        come with the curve: a data book's Y error column, while the curve is shown
        unprocessed — see **Data books**), the width of their caps (in %
        of the spacing of the points; on the points with symbols); the **area
        under the curve filled** down to 0 (opacity); **X and Y offsets** (the
        names in the legend: *Grid, legend & label*); its own **plot type**
        (*Drawn as*, `LineStyle.mode`, `CURVE_MODES`: as the graph, line, symbols,
        line + symbols, bars, horizontal bars — from X = 0 at each Y —, a rug —
        `RUG_SYMBOL`, a tick up from each point); its values written at its points
        (*Write its values*, `labels`: TextItems above them, beside horizontal
        bars; not over `MAX_LABELS` points).  Bars (`_bar_item`, in the
        view under the curves: not among the graph's curves) are `bar_width` of
        the spacing of the points wide (General settings ▸ *Bar width*; touching:
        a darker edge), their curve's legend sample a square of their colour
        (its own line and symbols hidden, `_drawn_apart`); the automatic range
        takes them whole, from 0 (`_bar_rect`, `curves_extent`); bars and rugs
        stay on the left axis.  An axis can be numbered without sign
        (*Notation ▸ Without their sign*, `AxisStyle.unsigned`).  The second axis
        of curves of several names in one unit is numbered in that unit.  The
        legend shows each curve as it is drawn, and a click on it hides the curve
        with its symbols and error bars.
      * *Scale & axis settings*, for each axis (Bottom, Left, Top, Right): show the
        axis (top/right: a frame), its numbers and ticks, its zero marker
        (Bottom/Top: dashed line at x = 0, on by default; Left/Right: at y = 0);
        its **title**, to rename the axis (it shows the window's own title, the
        data's name; *Restore original* gives it back, and the window's title then
        follows the data shown again; its unit is added; HTML allowed, e.g.
        `d<i>I</i>/d<i>V</i>` — the buttons **B**, **I**, **U**, **X₂**, **X²**
        under it make the letters chosen in the title bold, italic, underlined,
        subscript or superscript, or, nothing chosen, what is typed next, and **Ω**
        puts a Greek letter or a symbol at the cursor, **$x$** LaTeX math between dollar signs (as in Image drawn settings: `$V_\mathrm{g}$`, `$dI/dV$`); vector copies keep them; the titles
        always stay centred on their axes, also renamed, larger or bold), its **unit** (*Automatic*: the prefix that suits
        the values — 340 pS —, or one chosen of the axis's unit — nS: 0.34 nS; the
        values are not changed; a unit that is not SI, such as *a.u.* of normalised
        curves, has no prefixes: the box then gives the unit written after the
        title — *Automatic (a.u.)*, the window's, kept also when the title is
        renamed (*dI/dV (a.u.)*), *No unit*, or another typed, e.g. *arb.
        units*), **axis line and tick widths**, **tick
        length**, **minor ticks** (between two numbered ones), ticks **in, out or
        in & out**, notation (scientific, decimal, automatic), precision (1–5
        digits), text orientation (0°, 90°, 180°, 270°); the scale of its
        direction: *Max-Min* (exactly the data), *Auto* (the default: see below)
        or *User* (range, tick increment), linear or Log10 (log step),
        **reversed** (high to low); the numbered **Ticks**, whatever the range:
        *Automatic* (round values; *User*: every Increment, the two ends numbered
        too), **First tick + step** (the first numbered tick fixed, e.g. 50 mV,
        then one every step, e.g. 100 mV: 50, 150, 250…; none before it) or
        **Custom positions** (only the values listed, e.g. *-300, -150, 0, 150,
        300*; with decimal commas, separated by *;*) — written as typed, the ends
        not numbered, the minor ticks and grid lines between and on them (a
        linear scale).  The range, the increment, the offsets of the
        curves and of the waterfall, the error values and the places of texts and
        arrows are written and typed in the **units the graph shows** (e.g. nS, mV:
        a number alone is in them; another unit can be typed, e.g. *500 pS*).
        **Double-click an axis** of a graph of curves (its line, numbers or
        title) to open Curve drawn settings on this tab, at that axis; **double-click
        a curve** (its line or symbols, within a few pixels) to open it on the *Curves*
        tab, that curve chosen.
      * *Grid, legend & label*: **grid lines** vertical and / or horizontal, also
        at the minor ticks, their style (solid, dashed, dotted…), width and
        opacity (the graph's grid button turns them on and off; the ticks stay);
        the **legend**: as the window, shown or hidden, its corner, text size,
        frame, background, columns, and its **names and order** — the curves listed
        from its top: **double-click a name** (or F2) to edit it in place (HTML
        allowed: `<i>`, `<u>`, `<sub>`, `<sup>`; the buttons **B**, **I**, **U**,
        **X₂**, **X²** beside it make the letters chosen bold, italic, underlined,
        subscript or superscript — e.g. *V*<sub>g</sub> — or, nothing chosen, what
        is typed next, and **Ω** puts a Greek letter or a symbol at the cursor: Δ,
        μ, °, ±, ≈, Å, ħ…; the graph follows what is typed, Enter or a click
        elsewhere keeps the name, Esc puts it back, emptied: the window's name);
        drag a curve to its place, or *Up*, *Down*, *Reverse*, *Sort A→Z*, *As
        drawn*; the curves themselves are drawn in the same order as before; the
        order is kept with the window and sessions (not in the default look of new
        graphs).  **Double-click the legend** on the graph to open Curve drawn
        settings here, the name double-clicked being edited (a double click on
        an entry's line leaves the curve shown).  Its text size and colour change
        at once.  The legend is as
        wide as its names (also renamed shorter) and stays in its corner when the
        graph's size changes; dragged with the mouse, it stays where it was put
        (also as the settings change) until another corner is chosen.  A
        **panel label** such as *(a)* in a corner of
        the graph or above its top left corner (size, bold).
      * *Texts & arrows*: **free texts** (HTML allowed, with the same B, I, U,
        X₂, X² and Ω buttons under the text; colour, size, bold) and
        **arrows** (colour, line width, head length) anywhere on the graph, placed
        in the units of the axes (*Add text*, *Add arrow*, *Remove*).  On the
        graph, drag a text, or an arrow by its head, its tail or its line, with
        the mouse; double-click a text to edit it; right click: edit or remove.
        They belong to their graph: *OK to all*, *Default*, *Load…* and the saved
        settings files keep each graph's own.
      * *Fonts, size & saved settings*: the **font** of every text (e.g. Arial),
        the size of the numbers and of the axis titles, bold titles, the margin;
        the **size of the graph in cm** (the window is resized so that Edit ▸ Copy
        and File ▸ Save As give exactly that size, e.g. 8.5 cm for one journal
        column, the fonts in their true points), *Size of*: the **whole graph**
        (with its axes, numbers, titles and margin) or the **plot box only** (the
        frame inside the axes, where the curves are drawn: the axes, numbers and
        titles are added around it and the window follows them — larger fonts
        give a larger window around the same box; *now* shows the present size
        of the part chosen); **Journal style** (black on
        white, Arial 9 pt, a frame of four axes with the ticks inside and the
        numbers on the bottom and left ones, a minor tick between numbered ones,
        no grid, no zero markers, a legend without frame); **Save… / Load…** the
        settings as a file (`*.yistyle`) to give them to other graphs; **Set as
        default for new graphs** (every new window of curves gets them, without
        the graph size; *Program's look for new graphs* goes back).
      The graph **shows every change at once** (a moment after the last one, so
      typing or holding a spin box redraws it once; no Apply button): *OK* keeps
      the settings, *Cancel* (or Esc) puts the look before back — also the grid
      turned on with the graph's button —, *OK to all* gives the settings to
      every graph of curves, *Default* shows the program's look.  The settings stay when the curves are drawn again and go
      with the window (copy / paste, sessions, Save As ▸ SPM data).
    * **Copy / Paste Drawn Settings** (the list of the Curve drawn settings
      button; Curves menu): *Copy Drawn Settings* takes the whole look of the
      graph clicked last — colours, curve by curve the lines, symbols, names in
      the legend and offsets (in drawing order), fonts and sizes, axis titles,
      units and scales, grid lines (also turned on by the graph's button),
      legend and its order, panel label, texts and arrows, graph size —; click
      another graph (e.g. a window made with *Create window*) and *Paste Drawn
      Settings* gives it that look; its curves stay its own.  What is typed in
      the unit of an axis — its range and tick increment, the unit of its
      numbers, the offsets of the curves and the waterfall step along it,
      constant error bars — is pasted only on an axis of the same unit: dI/dV
      in S (0 … 6 nS) pasted on normalised curves (a.u.) leaves their Y range,
      unit and offsets as they were, while the X range (V on both) is pasted;
      along such an axis the texts and arrows keep their place in the graph
      (e.g. near its top).  A title pasted keeps the graph's unit, e.g.
      *dI/dV (a.u.)*.  The copy stays until the next one, to paste on several
      graphs (*Default* in Curve drawn settings gives a graph the program's
      look back).
    * **Axes end on ticks**: the axis lines of graphs and images are drawn on the
      edges of the plot (pyqtgraph drew them one pixel outside, so the ticks at
      their ends were inside the frame).  Graphs of curves always have a tick at
      each end of each axis: with the automatic range X goes from the first to
      the last point and Y from the round value below the curves to the one
      above (0 … 1.0 for curves from 0.03 to 0.97), so
      both axes end on numbered ticks; zoomed in (or *Max-Min*, *User*), the
      ends are numbered with their values.  Room is kept around the graph for
      the half of the end numbers that sticks out of the axes.  The colour bar
      ends on its end ticks too, and the map of a line spectroscopy (and an
      image with axes of its own, e.g. curves to image) is shown from its first
      to its last position and bias, the values at the ends of its axes, so that
      its axes also end on their end ticks (the outer halves of its first and
      last pixels are left out; Edit ▸ Copy of the map alone keeps them).
    * *Recalibrate* (one tool bar button with a drop-down list: *Recalibrate a
      curve* always on the button, *Multiple recalibrate* in its list).
    * *Recalibrate a curve*: new values = value ×
      *Factor* + *Offset*, in an *X Axis* and a *Y Axis* tab.  Each tab shows the
      *Source* (amplitude and ends of the curves shown: Right / Left, Top /
      Bottom) and the *Destination*; type the factor and offset, or the new
      amplitude or the new ends, and the other numbers follow.  The destination
      unit can be another prefix of the same unit (mV for V: the numbers are
      converted, the values stay the same — the new window's axis then writes them
      in that unit, e.g. calibrated dI/dV of 342 pS as 0.342 nS: *Unit* of its
      axis in the Curve drawn settings) or any unit typed in (e.g. "a.u.").
      OK opens the recalibrated curves in a new window ("… (recalibrated)");
      the window they came from is not changed.  The curves must have one unit
      (tick only those channels).
    * *Multiple recalibrate*: choose the windows of curves in the selection
      window, then one Recalibrate window (Source = all their curves together)
      is applied to each of them — one new "… (recalibrated)" window per chosen
      window.  The chosen windows must share their X unit.
    * *Merge curves* (with at least two windows of curves open): choose the
      windows in a selection window (thumbnails in tiles separated by black
      lines, *Select all*); they are taken **in the order clicked** (numbered on
      the tiles).  A new window "Merged Curves" plots their curves as displayed
      (with their processing), in that order, each with its own x values.
    * *Subtract curve*: a curve of the active window minus a reference curve,
      interpolated at its X (on-site − off-site Δf(Z), forward − backward…).
      The reference is chosen **on the graphs** (user's wish): the windows of
      curves against the same X as tiles with a picture of each graph, as in
      Merge curves (this window first), then its curve below them when it has
      several; a **preview** beside them shows the curve (blue), the reference
      (grey, dashed) and their difference (red), or why they cannot be
      subtracted.  The difference opens in a new window with the curve and the
      reference (not shown).
    * *Show average* (two or more curves of the same unit plotted): adds the
      mean of the plotted curves (thick black curve; curves on other points are
      interpolated, and left out where they were not measured); it is copied
      and saved with the curves.
    * *Average line* (two or more curves of one unit): that mean alone in a new
      window ("… (average line)", thick black curve), with error bars of ± the
      standard deviation of the curves; the standard deviation and the standard
      error are hidden curves of the window (shown from the legend).
    * *Average spectrum* (grid and line spectroscopy windows; in the Curve and the
      Image tool bar, whichever part of the window was clicked last): the average
      of every spectrum of the grid or line — e.g. the total average dI/dV — as
      displayed (the channel, sweep direction, curve processing and normalisation
      chosen in the window), alone in a new window of curves ("… (average
      spectrum)", thick black curve).  Points without data (a grid stopped early)
      are left out; the Info tab gives how many spectra were averaged; its spread
      as Average line's (± standard deviation error bars, the standard error).
    * *Extract line* ("Extract Line From Curve"): a preview of the graph,
      *One Line* (Line 0, Line 1, ... in drawing order, the shown average last;
      its colour swatch can be changed) or *All Lines*; *Extract* opens each line
      alone in a new window ("… (line k)", same look), and the window stays open
      for more; *Exit* closes it.
    * *Curve to image* ("Transform a Curve to an Image"): the curves
      plotted together become the rows of one image window, in the order plotted
      (merged curves: the order of the merge), the first curve at the bottom
      (Line 0).  X axis: the curves' x values (Bias...), at the pixel centres;
      curves on different x values are interpolated on evenly spaced points and
      left blank where they were not measured (e.g. an interrupted spectrum).
      The curves must have one unit; the average is left out.  The image takes
      the image tools (Plane, Flatten, ..., colour bar, copy, Save As).
    * Redimension, Average line, Extract line and Curve to image work in
      windows of curves (grid and line windows already have their maps, and the
      waterfall's curves carry offsets).
  * **Advanced process ▸ Nanomechanical analysis** (user's wish): twelve tools for
    AFM force curves (the deflection in N, m or V against Z, approach = forward,
    retract = backward), curves against the time and force maps — each a window
    of its own (settings, results with *Copy results*, graphs with *Create
    window*), greyed for the windows it does not work on.  The force-curve tools
    share and keep the curve, the **spring constant** and **deflection
    sensitivity** (from the file first), the **baseline** (offset or offset and
    tilt over the far part of each segment), the **contact point** (force above
    n × the noise, ratio of variances, or the fit of a baseline and a power law)
    and the **tip**; the sample end of the approach is found from the force, the
    tip position corrected by the cantilever's bending.  *Force curve
    conversion* (force against separation, indentation or tip position);
    *Cantilever calibration* (deflection sensitivity on a hard sample, spring
    constant from the thermal noise — SHO + white floor, χ 0.817 / 0.764 / 0.971
    / 1 — or Sader's method for a rectangular cantilever in air, water or another
    fluid; *Use for the tools*); *Elastic modulus* (Hertz, sphere at any depth,
    Sneddon cone, four-sided pyramid, flat punch, thin films bonded or free —
    Dimitriadis, Gavara–Chadwick —, DMT and JKR on the retract; elasticity
    spectrum E(δ), contact and sample stiffness, tip radius from a known E,
    Tabor's parameter; *All curve windows*); *Unloading analysis
    (Oliver–Pharr)* (S, h_c, A, E_r, E, H for Berkovich, Vickers, cube corner,
    cone, sphere, punch); *Adhesion and unbinding events* (pull-off force and
    distance, work, detachment, events with rupture force, distance, slope and
    loading rate, w of JKR / DMT; *Events of all curve windows*: rupture force
    against loading rate); *Polymer stretching (WLC / FJC)* (Marko–Siggia,
    Bouchiat, extensible WLC, FJC and extensible FJC; contour length transform
    with its peaks and ΔL); *Dynamic force spectroscopy* (Bell–Evans,
    Dudko–Hummer–Szabo cusp and linear-cubic; bins of log r); *Energy
    dissipation* (dissipated energy, work of indentation, elastic work, work of
    adhesion, plasticity index); *Viscoelastic fit (Ting)* (power law, standard
    linear solid, two-arm Maxwell; Ting's solution with exact step means);
    *Stress relaxation and creep* (E(t) at a constant indentation, J(t) at a
    constant force); *Microrheology (oscillations)* (E′, E″, loss tangent from
    the drive frequency's complex amplitudes, the drag iωb(0) removed; the
    structural damping model); *Force volume maps* (contact height, Young's
    modulus by the linearised contact law, adhesion, deformation, stiffness,
    largest force, dissipation, R²: an image of eight channels).
  * **Advanced process ▸ Fitting ▸ Linear fit... / Polynomial fit...** (windows
    of curves): a window opens
    beside the curve window and stays open; every change is fitted again at once
    (*Auto update*; off: the *Fit* button).
    * *Input*: the curve (as plotted: with the window's processing and
      normalisation); the **range fitted** is a blue band on the window's graph —
      drag it or its edges, type *From* / *To*, or *Whole curve* / *Zoomed view*;
      *Leave a range out of the fit* adds a red band whose points are not fitted
      (e.g. the gap and coherence peaks of a superconductor, to fit the
      normal-state background around them; *Symmetric about 0*).
    * **The formula as printed**: every fitting window shows the formula it fits
      typeset as in a paper (fractions stacked, powers raised, Greek letters,
      subscripts: y₀, x_c — LaTeX math drawn by Matplotlib in STIX fonts, no TeX
      needed; a wide formula is drawn smaller to fit): here in *Fit Control*
      (it follows the order and the apparent fit), in the Nonlinear curve fit
      under the formula of the function, in the Custom defined fit under the
      formula typed, in the Superconducting gap fit under the density of
      states of the model.
    * *Fit Control*: the polynomial order (1–9; *Find best order* fits them all
      to the same points and takes the lowest BIC, the comparison — RSS, reduced
      χ², adjusted R², AIC, BIC, F test of each order against the one before — in
      the *Compare orders* tab); any parameter **fixed** at a value (e.g.
      Intercept = 0: a line through the origin; Slope fixed); *Errors as weight*:
      none, statistical (w = 1/|y|), instrumental (w = 1/σ², σ: another curve of
      the graph) or a direct weight; *Scale errors with √(reduced χ²)*; the
      confidence level (95 %); *Apparent fit* on the log10 axes shown (a straight
      line on log–log axes: a power law).
    * *Fitted Curve*: evenly spaced points (1000) or the X of the data, over the
      range fitted, the whole curve or the range ± a margin; shown on the graph:
      the fitted curve, the **confidence band** (where the fitted curve lies) and
      the **prediction band** (where a new point would lie), the points fitted;
      the colour (at first one standing out on the curve).
    * Results: the equation; *Parameters* (value, standard error, t-value,
      Prob>|t|, LCL, UCL, unit — e.g. S/V² — and for a straight line its
      X-intercept, for a parabola its vertex, with errors); *Statistics* (number of
      points, degrees of freedom, reduced χ², residual sum of squares, R² (COD),
      adjusted R², Pearson's r / multiple R, root-MSE, norm of residuals,
      Durbin–Watson, AIC, BIC, F, Prob>F); *ANOVA* (model, error, corrected
      total — uncorrected with a fixed intercept); *Covariance* / correlation
      matrix; the **residual plot** (*Residuals* tab: regular, standardized,
      studentized or studentized deleted — beyond ±3: possible outliers —,
      against X, the fitted value, the order or as a histogram); *Find X/Y*: the X
      where the fit reaches a Y, the Y at an X with its confidence limits.
    * *Copy report* (all of it as a table for a spreadsheet); *Create window*:
      the points fitted with the fitted curve and the bands shown ("… (linear
      fit)"; the fit in its Info tab), or (arrow) the residuals, **data − fit** or
      **data ÷ fit** over the whole curve (a background taken away or divided
      out), or *Fit every curve plotted* — a table of the parameters, errors and
      R² of each curve with the same settings (*Copy table*).
  * **Advanced process ▸ Fitting ▸ Nonlinear curve fit...** (windows of curves):
    a function fitted by the Levenberg–Marquardt algorithm, in a window beside
    the curve window with the range bands, weighting, fitted curve and bands,
    residuals, *Find X/Y*, *Copy report* and *Create window* of the linear fit.
    * *Settings ▸ Function Selection*: the category (*Basic Functions*: all 21 —
      Allometric1, Beta, Boltzmann, dHyperbl, ExpAssoc, ExpDec1–3, ExpGrow1–2,
      Gauss, GaussAmp, Hyperbl, Logistic, LogNormal, Lorentz, Poisson, Pulse,
      Rational0, Sine, Voigt; or one group: exponential, peak functions,
      growth/sigmoidal...) and the function, with its description, formula (as
      written, and **as printed** below it) and sample curve.  Choosing it finds **starting values** from the points of the
      range (a peak's top or bottom and its width at half height, the time
      constants of exponentials from a search on a grid, the frequency of a
      sine...): their curve is drawn **dashed** on the graph.
    * *Fit Control*: errors as weight, errors scaled with √(reduced χ²), the
      confidence level, the most iterations (400) and the **tolerance** (1e-9: the
      fit has converged when the reduced χ² changes by less between two
      iterations); with *Auto update*, new starting values when the data change.
    * *Parameters*: each value (the starting value — found by *Initialize* or
      typed —, then the fitted one, from which the next iterations start),
      **Fixed**, the error and the dependency (near 1: a parameter the others can
      replace).  *Bounds*: lower and upper bounds (< or ≤, empty: none; at first
      those of the function, e.g. the widths of the peaks > 0).  *Code*: the
      computation of the function and of its starting values.
    * *Initialize*, *1 Iteration*, *Fit until converged*; the message line says
      whether the fit converged.  Results: the parameters (value, standard error,
      t-value, Prob>|t|, LCL, UCL, dependency, unit), the **derived parameters**
      with their errors (FWHM and height of Gauss / Lorentz / Voigt, sigma, area,
      rates and half-lives of the decays, period of the sine...), the statistics
      (fit status, reduced χ², R², adjusted R², root-MSE, Durbin–Watson, AIC,
      BIC, iterations), the ANOVA (regression, residual, uncorrected and
      corrected totals), the covariance / correlation matrix and the messages.
      *Fit every curve plotted* finds starting values for each curve.
  * **Advanced process ▸ Fitting ▸ Force-distance curve fitting...** (windows of
    curves): the window of the Nonlinear curve fit with the models of
    force–distance curves — non-contact (van der Waals of a sphere, near and at
    any distance, a cone, a pyramid, a flat cylinder; the electrostatic force of
    a sphere: gap x − x0) and contact (Hertz, Sneddon, a pyramid, a flat punch,
    DMT, Hertz and Sneddon on a bonded or free film: indentation x0 − x, contact
    towards smaller x) —, starting values from a search of x0 with the amplitude
    and baseline solved linearly; the tip's radius and angles, ν and the film's
    thickness fixed at first.
  * **Advanced process ▸ Fitting ▸ Custom defined fit...** (windows of curves):
    **any function you write**, fitted as the Nonlinear curve fit does (the
    same window, parameters, *Fixed*, *Bounds*, iterations, results, residuals,
    *Find X/Y*, *Copy report*, *Create window*).
    * *Settings ▸ Function Definition*: the name, a description and the
      **formula of y** — one expression (`y0 + A*exp(-x/t)`, with `y =` or
      not) or several lines, intermediate quantities then y
      (`u = (x - xc)/w` then `y = y0 + A*exp(-u^2/2)`); `^` or `**` for powers,
      and the signs of the formulas the program shows (`·`, `×`, `−`, `²`,
      `√(…)`); comparisons, `and` / `or` / `not`, `a if condition else b` and
      `where(condition, a, b)` work point by point (piecewise functions);
      `#` starts a comment.  Functions (*Function ▾*): exp, ln / log, log10,
      sqrt, abs, sign, step, min, max, the trigonometric and hyperbolic ones
      and their inverses, erf, erfc, gamma, beta, the Bessel functions
      besselj / bessely / besseli / besselk, sigmoid, **fermi(E, kT)**,
      **voigt(x, sigma, gamma)**...  Constants (*Constant ▾*, SI): pi, kB,
      kB_eV, q_e, m_e, h_Planck, hbar, hbar_eV, c_light, eps0, mu0, mu_B,
      mu_B_eV, G_0, Phi_0, N_A.  **Every other name is a parameter**, in the
      order it first appears.  The formula is checked a moment after it is
      typed: below the box it is shown **as printed** (to see at once whether
      it reads as meant — `y0 + C*(coth(x - xc) - 1/(x - xc))` as
      y = y₀ + C(coth(x − x_c) − 1/(x − x_c)) with a stacked fraction; digits,
      the second letter of a two-letter name and what follows `_` as
      subscripts; Greek names as Greek letters; `if … else` as a brace of
      cases), then its parameters, or what is wrong and on which line.  Only
      numbers, names, arithmetic and these functions are accepted, so a
      function file received from someone cannot run any other code.
    * *Parameter Definition*: each parameter's meaning, **unit** (none, x, y,
      y·x, 1/x, y/x, y/x², y/x³, energy, kelvin — the units of the results,
      e.g. S/V, and the scale over which its starting value is searched) and
      **starting value**: *auto* (a parameter entering the formula linearly — an
      amplitude, an offset, a slope — is solved by least squares; the others
      are searched along the scale of their unit, positions and widths along
      x...), a number, or an expression of the parameters above and of the
      points of the range: xmin, xmax, xmid, xspan, ymin, ymax, ymean, yspan,
      y_first, y_last, x_at_ymax, x_at_ymin, slope, intercept, area,
      baseline, peak_x, peak_height, peak_fwhm, step_x, period (e.g.
      `peak_fwhm/2.355`).  Bounds and Fixed: the *Bounds* and *Parameters*
      tabs, saved with the function.
    * *Derived Parameters*: quantities of the fitted parameters, e.g. `FWHM =
      2*sqrt(2*ln(2))*w`, with their standard errors among the results (a
      derived parameter added or changed: shown without fitting again).
    * A formula changed with the same parameters keeps their values; with
      other parameters, new starting values are found (a parameter taken out
      and put back gets its settings back).  A starting value or derived
      parameter that no longer fits the formula is set aside (auto / left
      out, in orange) instead of stopping the fit.
    * **Your functions are kept without saving**: a function changed is kept in
      the *Functions* list as soon as it can be used — one of yours changed
      in place, one of yours renamed kept as another (the first stays), an
      example changed added to yours — and the function used last comes back
      when the window is opened again, after the program was closed too.  A
      name already taken by another of your functions is not overwritten (the
      message line says so; *Save* replaces it on purpose).  *New*, *Delete*,
      **Import... / Export...** (`*.yifit` files: your functions on another
      computer, or given to someone).  Examples to start from: Gauss + line,
      Fermi edge (kB·T broadening), Two slopes (a kink, `if … else`), Damped
      sine.  *Code*: the formula as computed, the starting values and derived
      parameters.
  * **Advanced process ▸ Peaks/dips and baseline** (windows of curves):
    a wizard beside the curve window — the map of
    its pages on top (click one to go there), *Prev* / *Next* / *Finish* /
    *Cancel*, and on the right a **preview** of the curve with its baseline
    taken away, the peaks (▼ red) and dips (▲ blue) numbered, their FWHM and
    integrated areas.
    * *Goal*: **Integrate Peaks**, **Create Baseline**, **Subtract Baseline** or
      **Find Peaks** (the pages follow the goal); the curve; the range (blue band
      on the graph, as in Fitting); *Apply to* this curve or every curve plotted;
      *Recalculate* Auto (each change at once) or Manual (*Recalculate now*).
    * *Baseline Mode* (drawn dashed on the window's graph): **Constant** (the
      minimum, maximum, mean or median of the range, or a value), **User
      Defined** (anchor points — *Find* places them, *Add* / *Remove* then click
      the graph, drag them; *Snap to spectrum*; connected by a line, a spline,
      PCHIP, Akima or a polynomial fit), **Use Existing Dataset** (a curve of any
      curve window, e.g. a spectrum measured above Tc or Bc2), **XPS (Shirley)**,
      **End Points Weighted** (a polynomial fitted to a share of the points at
      both ends), **Straight Line** (through the ends, or the curve at two X),
      **Asymmetric Least Squares Smoothing** (λ, asymmetry p, iterations; under
      the curve, or over it for dips), **Polynomial (exclude a range)** (fitted
      outside a red band) and **None**.
    * *Baseline Treatment*: **Subtract** (y − baseline) or **Divide** (y ÷
      baseline: the background becomes 1); the baseline smoothed (adjacent
      averaging) or shifted.
    * *Find Peaks*: positive (peaks), negative (dips) or both; Local Maximum,
      Window Search, 1st Derivative or 2nd Derivative (also shoulders: hidden
      peaks); Savitzky–Golay smoothing before searching; minimum height,
      prominence (raise it to leave out the noise) and distance, the number of
      peaks; the centre from a parabola through the top points (finer than the
      bias step); *Add* / *Remove* peaks by a click on either graph.  The table
      gives the centre, height, FWHM and prominence; with peaks either side of
      0 V, **Δ = (V₊ − V₋)/2** of the coherence peaks, their centre (a bias
      offset), the ratio of their heights and the normalised zero-bias value.
    * *Integrate Peaks*: limits where the peak meets the baseline (or the valley
      to the next one) or the centre ± a number of half widths; area, share of the
      total, centroid.
    * *Finish*: windows of the treated curve(s) ("… (baseline subtracted)" /
      "(baseline divided)", the peaks labelled with numbers that can be dragged
      or edited), of the curve with its baseline, of the baseline alone; the table
      of peaks copied or shown; everything also in the new windows' Info tab.
    * **A superconducting gap made symmetric**: when a sloping or curved
      background makes the gap look different at +V and −V, choose *Polynomial
      (exclude a range)*, put the red band over the gap and its coherence peaks
      (*Symmetric about 0*), order 2–3, then *Divide*: the normal-state
      conductance becomes 1 on both sides and Δ is read from the coherence peaks
      (or divide by a spectrum measured in the normal state: *Use Existing
      Dataset*).
  * **Advanced process ▸ Superconducting gap ▸ SC gap fit...** (a window of curves, or
    the spectrum cut of a line or gate map — the fit follows its cursor —, or
    the spectrum of a grid): the measured conductance fitted as
    G(V) = B(V)·[N ⊗ thermal ⊗ lock-in](V − V0), in a window beside the data
    with the parameters, *Fixed*, *Bounds*, *Initialize*, *1 Iteration*, *Fit
    until converged*, the residuals, *Find X/Y*, *Copy report* and *Create
    window* of the Nonlinear curve fit.
    * *Gap Model* — the density of states N: **BCS**; **Dynes** (Γ: the
      quasiparticle lifetime); Dynes with a **Gaussian distribution of gaps**;
      anisotropic and nodal gaps averaged over a cylindrical Fermi surface —
      **anisotropic s-wave** Δ0(1 + a·cos 4θ) or Δ0(1 + a·cos 2θ), **d-wave**
      Δ0·cos 2θ (four line nodes), **d + s** (real: nodes moved or lifted),
      **d + is** (chiral, nodeless); on a spherical one, **p-wave polar** (a
      line node) and **axial / chiral** (point nodes); **two gaps** (weight
      w), **three gaps**, **s-wave + d-wave**; the **McMillan two-band** model
      (interband scattering Γ12, Γ21; Δ2 = 0: a gap induced by proximity);
      pair breaking — **Abrikosov–Gor'kov** (ζ: the gap shrinks, gapless for
      ζ ≥ 1) and **Maki** (ζ, Zeeman energy h = μB·B, spin-orbit scattering
      b).  Each with its formula — the density of states as written and
      **as printed** below it (one line per equation: the gap's angular form,
      then the average over the Fermi surface; the McMillan gaps; u of the
      pair-breaking models...) —, reference and shape.
    * *Temperature & Broadening* — the thermal broadening −∂f/∂E (FWHM
      3.5 kT) at the temperature typed, **fixed or fitted** (an effective
      temperature); a **superconducting tip** (its gap Δtip and Γtip: the
      current between two superconductors computed and differentiated, peaks at
      Δ + Δtip); the **lock-in modulation broadening**, only when its box is
      ticked (off in every new window, whatever the last one used; unticked,
      no lock-in broadening anywhere in the fit — Best fit, every spectrum of
      a map, Multiple curve fit included): the
      true dI/dV convolved with the semicircle (2/πa²)·√(a² − V²) of a
      modulation of peak amplitude a (= √2·rms), the amplitude fixed or
      fitted; a bias offset V0; an ungapped fraction p (a normal channel); Tc
      (for 2Δ/kB·Tc); a finer energy grid.  The densities of states are
      integrated exactly over each cell of the energy grid where possible, so
      the BCS singularities are handled at any temperature.
    * *Background* B(V) — none (normalised data), constant, linear, quadratic,
      cubic (fitted with the gap), a smoothing **spline** through the points
      outside the gap (divided by the estimated density of states), or
      **another curve** (the normal state, measured above Tc or Hc2) times a
      factor.
    * *Data Selection* — the range fitted (blue band; *Set range*: the gap's
      centre ± k·Δ) and a range left out.
    * **Best fit** (button, settings in *Best Fit*) — ranges of ±k·Δ (2, 3,
      4, 6, 8) and the whole curve, each fitted from several starting values
      (found from the points, the current ones, variations of the gaps and
      broadenings); the range of lowest reduced χ² relative to the noise of
      the points (or highest adjusted R²) kept — the widest of those within
      5 % —, then the background (constant, linear, quadratic) of lowest BIC;
      every candidate listed.
    * Results: the parameters with their errors, confidence limits and
      dependency; derived parameters (Δmax, Δmin, Γ/Δ, kB·T, the energy
      resolution, 2Δ/kB·Tc, the spectral gap of pair breaking, the gaps at
      E = 0 of the McMillan bands, weights...); the statistics with the noise σ
      of the points and χ²/σ².  *Create window* also gives the data and the fit
      **divided by the background**, the **density of states without
      broadening**, and — line and gate maps — **every spectrum of the map
      fitted** (from the previous one's values): each parameter (e.g. Δ against
      the gate voltage) with its error, R² and reduced χ².
  * **Advanced process ▸ Superconducting gap ▸ Multiple curve fit...**: several
    curves fitted one after the other by the same sequence as a Superconducting
    gap fit window (e.g. a temperature or field series, one file each).
    * *Curves of the windows open*: every curve of the data windows of the
      workspace — the curves plotted in windows of curves, the spectrum cut of
      line and gate maps (at their cursor), the spectrum of grids —, by window,
      each to tick (*All*, *None*, *Refresh* after opening windows).  A window
      closed meanwhile is skipped.
    * *Fit*: the settings of an open Superconducting gap fit window, chosen in
      the list and summarised — model, temperature (fixed or fitted), tip,
      lock-in, ungapped fraction, bias offset, background, the range fitted and
      the one left out, the parameters' values, those fixed, the bounds, the
      weighting (none or statistical), the fit control and the Best Fit
      settings.  *Set up a fit window on the first curve ticked* opens one;
      change its settings there (a fit made there is a good test), then come
      back.
    * *For each curve*: the starting values (found from each curve as
      *Initialize*, the fit window's values, or the previous curve's result —
      a slowly changing series), the range (the fit window's, or ±k·Δ about
      each curve's gap, refined on the gap fitted), then *Fit until converged*
      or the **best fit** (ranges, starting values, background by BIC).
    * Results: a table (each parameter with its standard error, the range, the
      background, R², adjusted R², χ²/σ², iterations, status; *Copy table*),
      the fits drawn dashed on each window's graph, and *Create window*: every
      parameter fitted with its error, R² and χ²/σ² against the curve number or
      — the arrow — against the **number in the names** (the first number that
      differs from one name to the next: e.g. Δ against the temperature of
      "gap_1.5K_001.dat", "gap_3K_002.dat"...).
  * **Advanced process ▸ Kondo resonance ▸ Kondo fit...** (a window of curves,
    or the spectrum cut of a line or gate map — the fit follows its cursor —,
    or the spectrum of a grid): the Kondo resonance of a magnetic impurity
    (adatom, molecule) fitted as G(V) = B(V) + A·\[R ⊗ thermal ⊗ lock-in\](V) —
    the line shape R (0 far from the resonance), its amplitude A, on the
    background B (the conductance without the resonance) — in a window beside
    the data, as the Superconducting gap fit (parameters, *Fixed*, *Bounds*,
    *Initialize*, *Fit until converged*, **Best fit**, residuals, *Copy
    report*, *Create window*).
    * *Kondo Model* — the line shape R, ε = (E − E_K)/Γ: **Lorentzian**
      1/(1 + ε²) (a symmetric peak or dip); **Fano** (q + ε)²/(1 + ε²) − 1
      (the tunnelling into the resonance interfering with the tunnelling into
      the substrate: a peak for |q| ≫ 1, a dip for q = 0, asymmetric for
      q ≈ ±1; Γ the half width); **Frota** Re[e^(iφ)·√(iΓ_F/(E − E_K + iΓ_F))]
      (the shape of the Kondo resonance of the numerical renormalisation group,
      slower tails than a Lorentzian's, φ the Fano phase; half width
      2.542·Γ_F — the line shape of choice for a Kondo resonance measured with a
      small modulation); and, for a **magnetic field**, the Fano and Frota
      resonances **split** in two ΔZ apart (Zeeman energy).  Each with its
      formula as written and as printed, references (Fano; Madhavan et al.;
      Li et al.; Újsághy et al.; Frota; Prüser et al.; Gruber, Weismann &
      Berndt; Costi; Otte et al.; Jacob) and its shape at 1 K.  The line shapes
      are integrated exactly over each cell of the energy grid (their
      antiderivatives are known): a resonance narrower than the grid step is
      still right.
    * *Temperature & Broadening* — the thermal broadening −∂f/∂E (FWHM 3.5 kT)
      of the tip at the temperature typed, **fixed or fitted** (an effective
      temperature); the **lock-in modulation broadening**, only when its box is
      ticked (off in every new window; unticked, no lock-in broadening in the
      fit, Best fit included; the amplitude as rms or peak, fixed or fitted);
      a finer energy grid.  The
      width fitted is the intrinsic one (the broadenings deconvolved).
    * *Background* B(V), added to the resonance — none (already subtracted),
      constant, linear, quadratic, cubic, or **another curve** of the window
      (e.g. measured on the bare substrate) times a factor.
    * *Data Selection* — the range fitted (*Set range*: E_K ± k·HWHM) and a
      range left out; **Best fit**: the ranges ± k·HWHM (3, 5, 8, 12, 20) and
      the whole curve, from several starting values (position, width, q or φ,
      amplitude varied), then the background of lowest BIC.
    * Results: the parameters with their errors; derived parameters — the
      HWHM (Frota: 2.542·Γ_F) and FWHM, and the **Kondo temperature** in three
      conventions: kB·T_K = HWHM (the width at T = 0, for T ≪ T_K); the
      **Fermi-liquid** width at the temperature T, FWHM = √((2π·kB·T)² +
      (2·kB·T_K)²) (Nagaoka et al. 2002, Otte et al. 2008; empty when the
      resonance is narrower than π·kB·T); for the Frota line shape, the width
      of **Jacob** (Phys. Rev. B 108, L161109 (2023)), HWHM(T) =
      Δ_K·√(a + b·√(1 + (π·kB·T/Δ_K)²) + c·(π·kB·T/Δ_K)²), Δ_K = 1.542·kB·T_K
      (Wilson's T_K: HWHM = 3.92·kB·T_K at T = 0, about four times below
      kB·T_K = HWHM — compare T_K of the same convention only) —, φ within
      −π … π, kB·T and the energy resolution.  *Create window* also gives the
      data and the fit **minus the background** (the resonance alone) and the
      **line shape without broadening** with the broadened one.
  * **Advanced process ▸ Gate dependent STS analysis**:
    spectra measured at several gate voltages,
    one file each, as one map of the signal (dI/dV...) against bias and gate.
    Select the files in the data browser (Ctrl / Shift + click; or right-click ▸
    *Load as gate dependent STS...*), then the menu item:
    * The window lists the files with the **gate voltage** of each: from the
      **file names** ("Vg=-10V", "gate_2.5mV", "-3V_gate"..., or the number that
      changes from name to name; a unit after it: V, mV..., none: V) or from a
      **header key** (the entries that change from file to file are offered,
      e.g. Nanonis "Gate>Voltage (V)"; text files: a line "key = value").  A
      value can be typed in the table, a file unticked.
    * The window stays open beside the data browser, which can still be used:
      the files **selected in the browser are listed** as the selection changes
      (Ctrl / Shift + click to add more; the files staying in the list keep
      their tick and typed gate voltage).  The menu item again brings the
      window to the front.
    * **Auto-select similar files** (unticked at each opening) adds the files
      of the browser's folder named like the chosen one (the same name with
      another gate voltage and counter, e.g. STS_Vg-10V_003.dat ...
      STS_Vg+20V_017.dat) and selects them in the browser: one file of the
      series is enough.
    * **Plot** opens a new **gate window**; several can be open at once.  The
      spectra are put on one bias axis — the range common to every file, as many
      points as the files have there (their median) —, rows in increasing gate,
      files at the same gate voltage averaged, points not measured left blank;
      every channel and sweep direction is kept.  Gate voltages that are not
      evenly spaced are drawn where they are (each row from halfway to the gate
      before to halfway to the next).
    * A gate window is a line spectroscopy window (bias along X, gate along Y
      at first, titled *Bias voltage* and *Gate voltage*; the map fills its
      room): *Channel*, *Sweep* (forward, backward, average), *Normalise* (also
      log₁₀|value|), the cuts (averaging, cursors, arrow keys), the *Waterfall*
      tab and every tool of line maps (Image tool bar: palette, colour bar,
      Equalize, Smooth, Flatten, **Derivative** (along X) and **Derivative
      advanced** (interval, model, X or Y) — on the map as shown, in the units
      of the axis they are taken along (e.g. d(dI/dV)/d(Bias) in S/V, not per
      pixel), the cuts follow, Undo removes them, *X/Y axis swap* keeps them
      along the same quantity —, 2D FFT, Zoom, Profile, Redimension, Recalibrate,
      Rotate, **Data readout** and **Measure data** (the bias, the gate voltage
      of the spectrum and the second gate axis; the slope ΔBias/ΔGate, a lever
      arm); Curve tool bar on the cuts: Measure, Derivative, Smooth...; Edit ▸
      Copy, File ▸ Save As, sessions) work as there.  Two rows of controls: the
      gate window's own buttons after the line cuts' on the second.
    * Its own tools: **Line cuts** — off, *At fixed gate* (the signal against
      bias), *At fixed bias* (against gate) or both, in two graphs of one
      height; the Y axis of each cut fits the curve shown whenever it is drawn
      again (a cursor dragged, another channel...), unless Graph settings give
      it a range of its own;
      **Multiple line cuts** (*Multiple at fixed gate*, *Multiple at fixed
      bias*, *Multiple (both)*): several cuts drawn together in each graph, each
      in its own colour — its line and averaging band on the map, its curve,
      named after its place in the graph's legend (e.g. "Gate = 2 V") —, two of
      each kind at first; **right-click the map** to add one there (of each kind
      shown; one per gate voltage or bias point at most — up to every one; a
      single cut added is chosen at once), **right-click a cut** to remove it
      (the last one stays).  **A cut moves only once chosen**: a click on its
      line chooses it (drawn solid and thicker), then drag it with the left or
      right mouse button or move it with the arrow keys; the other lines stay
      where they are (a drag on them moves nothing), a click on the map beside
      them — or on the chosen line again — chooses none, and a click on the map
      never moves a cut in these modes (no cut moved by mistake).  Averaging
      acts on every cut; Edit ▸ Copy gives a column each; the cuts added stay
      (hidden) in the other modes and are kept with the window and sessions.
      **Both graphs stay in every mode** (the same layout, the same sizes): the
      graph of a kind not chosen (e.g. *At fixed gate*, *Multiple at fixed
      gate*: the one at a fixed bias) is empty, its title saying so.
      **Create window** (in each graph's lower left corner, beside the grid
      lines button, with the mouse over the graph): a curve window with the
      curve(s) of the graph as plotted, every one shown, in the same colours;
      **X/Y axis swap** in the same window; **Recalibrate gate voltage** —
      **Model**: *Formula*, a formula of the gate voltage x (e.g. `(x - 0.8) * 7.2`
      for a carrier density in 10¹² cm⁻²; numbers, x, pi, e, + − * / ** %, abs,
      sqrt, log, log10, exp, sin...), its name and unit; or the **carrier
      density** n (10¹² cm⁻², electrons > 0) the back gate puts in the sample:
      *Graphene / hBN / SiO₂ / Si⁺⁺* (the hBN and SiO₂ thicknesses, their ε:
      3.76 and 3.9 at first) or a *Dielectric stack* of your own (layers from the
      sample down to the gate — hBN, SiO₂, Al₂O₃, HfO₂, Si₃N₄, PMMA, vacuum or
      any material typed, each with its thickness and ε; *Add layer*, *Remove*,
      *Up*, *Down*): the dielectrics are parallel-plate capacitors in series,
      C = ε₀ / Σ tᵢ/εᵢ, n = C (Vg − V₀)/e with V₀ the gate voltage of charge
      neutrality (*Neutrality at*), and the **sample**'s quantum capacitance in
      series — *monolayer graphene* (Vg − V₀ = e n/C + ħv_F√(π|n|)/e, solved
      exactly; v_F 1.0×10⁶ m/s at first), *bilayer graphene* (a constant one,
      m* = 0.033 mₑ) or none (geometric only); the window shows C (nF/cm²) and n
      per volt (e.g. 285 nm SiO₂: 12.1 nF/cm², 7.56×10¹⁰ cm⁻²/V) and writes the
      model's formula (read only); no trapped charges, fringing fields or top
      gate.  For the gate axis itself (a falling formula turns the rows round)
      or for a **second gate axis** on the opposite side, the gate axis kept or
      its numbers hidden; the model is kept with the window (the processing
      line says it in words) and shown again.  The gate axis recalibrated into
      another quantity (its name or unit changed) is titled with its own name:
      a title typed for it in Image drawn settings (e.g. "Gate voltage") was
      the old quantity's and gives way; *X/Y axis swap* carries the typed
      titles with their quantities.  (The signal in siemens: the
      *Lock-in calibration (S)* tick box.)  Everything is kept by copies,
      sessions and windows made of the map (Zoom, Redimension...); a window
      saved with the former Derivative box along the gate opens with the map's
      Derivative advanced along the gate instead.
  * **Advanced process ▸ Gate dependent imaging analysis** (any window may be
    active): images measured one after the other at several gate voltages —
    topography, constant-current or constant-height current, dI/dV maps... —
    as one stack against x, y and the gate, shown as a QPI stack is (below),
    with the gate in place of the energy.
    * The window lists the **image windows of the workspace** and the files
      **selected in the data browser** (not opened in windows; one map per
      file).  It is a window of its own, beside the browser, which can still be
      used: the files selected in it are listed as the selection changes
      (Ctrl / Shift + click to add more; a file staying listed keeps its tick
      and what was typed for it); **Auto-select similar files** (unticked at
      each opening) lists the files of the folder named like the chosen one
      (the same name with another gate voltage and counter) and selects them
      in the browser: one file of the series is enough.  The menu item again
      brings the window to the front; *Make stack* opens the stack and closes
      it.  For each map: its
      **gate voltage** — from the **file names** ("..._Vg+10V_...",
      "gate_-2.5V", or the number that changes from name to name) or from a
      **header key**, or typed —; its **bias** (from its header, else its file
      name, or typed in mV); its **order** of acquisition (the counter at the
      end of the file names, e.g. "..._16.dat", else the files' times) and the
      **sweep** of the gate it belongs to (↑ rising, ↓ falling); its channels
      and size.
    * **One bias**: a map at a fixed bias shows the states at one energy from
      the Fermi level, which the gate moves through the bands — the maps of a
      stack are measured at one bias.  Maps at another bias than most are
      unticked at first (orange when ticked) and refused unless *Allow maps
      measured at different biases* is ticked (e.g. a bias changed with the
      gate to follow a feature): the bias of each map is then kept and shown
      beside its gate voltage in the window.
    * A gate swept up and back down (a hysteresis) measures gate voltages
      twice: *Tick ↑ sweep* / *Tick ↓ sweep* keep one branch (one stack of
      each to compare them), or *Same gate voltage measured again*: average
      them (at first), keep the first or the last measured.
    * *Topography of each map*: its plane subtracted (at first), line by line
      or as measured — heights do not compare from image to image (drift,
      creep, tip changes); the current and dI/dV stay as measured (their values
      compare from gate to gate).  *With the processing of each window*;
      *Channel shown first* (every channel the maps share is kept, in both scan
      directions).  **Make stack**: maps of other pixel numbers resampled, of
      different areas refused, frames whose centres differ noted in the Info.
    * The **gate imaging window** is a QPI window against the gate: the map at
      the gate voltage chosen, the signal against the gate at the point clicked
      (or the place chosen on the cut), *Channel* and *Scan* (forward,
      backward, average), *Each map* normalised, the image tools of every map,
      the **expanded mode** (Image tool bar ▸ Expanded mode: the maps at several
      gate voltages side by side, of the stack or of its Fourier transform in
      q-space, *Create window* under each), the **3D view** of the maps stacked
      along the gate, the **line cut** (the signal along the line against the
      gate; *Width*, *Angle*, *Each gate voltage*, *Open cut*), **Drift
      correction...** and **Fourier transform (each map)...** — the maps in
      q-space against the gate, in a new gate imaging window.  The
      normalisations by the bias or the current (I/V...) are greyed out: the
      sweep is the gate.  Its axes of the gate are titled *Gate voltage* (also
      for a stack made before), and the bias of each map, when they differ, is
      written as its *bias voltage* (as in the gate dependent STS window); the
      columns of the window making the stack: *Gate voltage (V)*, *Bias voltage
      (mV)*.
    * **Direction** of the line cut: *Free* (drag the line), along X or Y, or
      along a **direction of the atomic lattice**: **Find lattice** finds the
      Bragg peaks of the map shown — in real space the **atomic rows** a₁, a₂
      (aᵢ·Qⱼ = 2π δᵢⱼ) and the **diagonals** a₁ ± a₂, the line turned about its
      middle; in q-space **Γ → Q₁**, **Γ → Q₂** and **Γ → Q₁ ± Q₂** (Γ–M of a
      square lattice, Γ–K of a hexagonal one), the line through q = 0 long
      enough to reach the peak.  A stack transformed in the window keeps its
      lattice: the directions are offered at once in q-space.  Dragging the
      line or another angle sets *Free* again.
  * **Advanced process ▸ Lawler–Fujita correction** (the active image window:
    topography, dI/dV, current...; M. J. Lawler et al., Nature 466, 347 (2010)):
    the slow distortions of an atomically resolved scan (piezo creep, thermal
    drift, calibration) removed from its lattice, in a window of its own (the image
    window is not changed) — e.g. the topography and dI/dV maps corrected before
    *QPI data analysis*.
    * **Reference**: the channel whose lattice gives the correction (the
      topography at first), as shown in its window or as measured.  **Bragg
      peaks**: the two strongest of different directions (of about one length),
      found in the Fourier transform and set to the lattice's mean wave vector
      (q, |q|, period and direction listed); for a **hexagonal lattice** (e.g.
      graphene) the **third** too, at Q₁ ∓ Q₂ — *3 Bragg peaks (hexagonal
      lattice)*, on at first: its three directions used together, the
      displacement by least squares (the symmetry of the lattice whole).  A click
      on *FFT before* chooses another peak (*1*, *2*, *3* beside it): the
      strongest spot within a few pixels of the click — a click off the spots is
      refused; with three peaks the third follows the first two.  A **lattice
      check** under the peaks: green when they are of one lattice (the angles
      between them, how much their lengths differ), red when not — or not of
      the lattice chosen for after the correction.  **σ**: the width over which
      the lattice phase is averaged (2 lattice periods at first).  An image whose
      scan was stopped: the part scanned is corrected (at least 64 rows).
    * **Lattice after correction**: *as measured* (the image's mean lattice: only
      the slow distortions removed) or an **ideal square / hexagonal lattice** of
      the constant *a* and the *orientation* chosen (*From the image*: the measured
      ones) — the length calibration of the scanner, the angle between its axes and
      a uniform drift corrected as well; each measured peak paired with the ideal
      one nearest in direction; physical lengths and angles (non-square pixels
      allowed).
    * The pictures, each with its axes and colour bar: the **image** and the
      **corrected image** (the colour scale of the image window: from the lowest
      to the highest value, heights in relative Z — the same numbers as the
      window), **FFT before** (the measured peaks circled) and **FFT
      after** (the ideal peaks crossed), and the **displacement field** — |u|
      with arrows (×scale shown), ux, uy, the lattice phases φ₁, φ₂ (φ₃), the strains
      ε_xx, ε_yy, ε_xy and the rotation ω of the distortion (y upwards; T(r) =
      T_ideal(r + u(r))).  The largest and rms |u|, the mean strains and rotation
      and the lattice after correction are listed.
    * **Create window** under each result: the corrected image (**every channel
      of the file corrected alike**, the window's processing kept on top —
      *Cut to the area with data* if wanted, off for maps of a QPI series to keep
      their frames), the transforms before / after (qx, qy in 1/nm, 2π/λ;
      log₁₀|F| and |F|), the displacement field (one channel per quantity).
    * **Other image windows** (of the same number of pixels; ticked): corrected
      too, each in a new window — with **this displacement field** (the same
      scan, e.g. its other channels saved in other files), or **each its own onto
      this lattice** (maps measured one after the other: from its own reference —
      the channel of the same name, else its topography —, with these Bragg peaks
      and lattice, *aligned on this image first*): a whole series of dI/dV maps
      brought onto one lattice before *QPI data analysis*.
  * **Advanced process ▸ QPI data analysis** (quasiparticle interference; any
    window may be active): dI/dV maps measured one bias at a time become one
    stack against x, y and the energy, shown with a line cut — the
    dispersion —; its Fourier transform gives the QPI against qx, qy and the
    energy, with cuts E against q as in ARPES.
    * The window lists the **image windows of the workspace**, each a single
      dI/dV map at a fixed bias, and the files **selected in the image
      browser** (not opened in windows).  It is a window of its own, beside the
      browser, which can still be used: the files selected in it are listed as
      the selection changes (Ctrl / Shift + click to add more; a file staying
      listed keeps its tick, signal and bias); **Auto-select similar files**
      (unticked at each opening) lists the files of the folder named like the
      chosen one (the same name with another bias and counter) and selects them
      in the browser.  The menu item again brings the window to the front;
      *Make stack* opens the stack and closes it.  For each
      map: its **signal** — the dI/dV channel, found by its name (Nanonis
      "LI_Demod_1_X" / "LI Demod 1 X", Createc "Lock-in X" before
      "Lock-in X(2f)", WSxM "dI/dV"...), another channel can be chosen — and its
      **bias**, read from the header (Nanonis BIAS, Createc BiasVolt, WSxM
      Bias), else from the file name ("map_-50mV_003.sxm"); it can be typed in
      the table (mV).  The maps with a dI/dV channel are ticked at first (a
      topography left out; a map whose *Lawler–Fujita* corrected image is open
      too: only the corrected one).  *Scan direction*: forward, backward or their
      average; *With the processing of each window*: the maps as shown (plane,
      flatten, filters...).
    * Or **a grid spectroscopy** window (CITS, e.g. Nanonis .3ds, Createc
      .specgrid) when one is open: its maps at every sweep value — the signal as
      shown in it (channel, normalisation, derivative, the processing of its
      maps) or one of its channels as measured.
    * **Energy axis**: E − E_F = e·V (bias applied to the sample, the usual
      case), −e·V (bias applied to the tip) or the bias itself; energies are
      shown in meV.  **Make stack** opens a **QPI window**: maps of another
      number of pixels than most are resampled to it, maps at the same bias
      averaged, maps of different areas refused; the first map's topography is
      kept (*Topography* button), and the topography recorded with each map (Z,
      Topography...) as a channel of the stack, when every map has one (the
      reference of the drift correction).
    * A QPI window is a grid window: the map at the energy chosen (slider, or
      the red line of the spectrum), the spectrum at the point clicked, the
      **expanded mode** (maps at several energies side by side), Select points
      / areas, the map's Create window, Zoom, Global plane / Smooth / Flatten / Equalize
      of every map, palettes, copies, Save As and sessions work as there.  The
      stack holds the values of the maps unchanged, and maps measured one at a
      time keep the **colour scale of their image windows** — each map from its
      lowest to its highest value — in the map, the 3D view, the expanded mode
      and the dispersion (File ▸ Settings ▸ Palette range: one
      range for every energy); the maps of a grid and the Fourier transforms
      leave out the 0.5 % most extreme values (spikes, the peak at q = 0), as
      grid windows.
    * **Each map**: every map normalised so that the maps of different
      energies compare — *As is* (measured values), *÷ its mean* (not for maps
      whose mean was subtracted, e.g. a plane: their mean is 0), *0 … 1*, or
      *(x − mean) ÷ σ* (the same contrast at every energy, in units of σ).  The
      spectra, the cut, the 3D view, the Fourier transform, the map's Create
      window and Save As take the maps normalised; the processing bar says so.
    * **3D view** (on the left, shown at first; *3D view* hides it): the maps
      at several energies stacked along the energy axis in perspective, each
      with its energy, the map shown outlined in red, the line cut drawn on
      each and its **dispersion as a sheet through the stack**.  *Maps*: how
      many (spread over the energies, the map shown added); *Height* of the
      energy axis; *Opacity* (below 100 %: the sheet and the maps below show
      through); *Cut*: the sheet; *Perspective* or orthogonal projection;
      *Reset*.  Mouse: left drag rotates and tilts, the wheel zooms, right drag
      moves.  After a click on it, Edit ▸ Copy and File ▸ Save As (pictures)
      take the 3D view.  Saved with the window.
    * **Line cut**: an orange line on the map — drag its ends or the line —
      and, beside the map, the **dispersion**: the signal along the line
      against the energy (energies not evenly spaced are drawn where they
      are).  *Width*: parallel lines one pixel apart averaged across it;
      *Angle*: its direction (it turns about its middle); *Symmetric axis*:
      the places counted from the middle of the line (−length/2 … +length/2,
      0 at its middle) wherever it is drawn — always through q = 0; *Average
      ±q* (q-space, with *Symmetric axis* on a line not through q = 0, e.g.
      through a Bragg peak): the cut averaged with its mirror image about its
      middle — through q = 0 the cut is symmetric already (|F(q)| = |F(−q)|);
      *Each energy*: as is, ÷ its mean, 0 … 1 (every energy fully contrasted)
      or (x − mean) ÷ σ — each choice explained under the mouse.  On the
      dispersion the red line is the energy of the map and the blue one a
      place on the cut, whose spectrum (an EDC) the graph below shows — drag
      them, or click the dispersion.  **Line cut** (the tick box beside *3D
      view*) off: the line, its controls, the dispersion and its sheet in the
      3D view go — the maps alone, the spectrum of the point clicked beside
      them (Drift correction and the Fourier transform stay); on again, the cut
      where it was; kept with the window.  **Open cut** opens the dispersion as
      shown in a line spectroscopy window: its cuts at a fixed place
      (spectrum, EDC) and at a fixed energy (profile, MDC) with averaging,
      the waterfall, Measure, derivatives, 2D FFT...; a real-space cut keeps
      its place on the sample (Localize acquisition draws it on images).
    * **Create window** in the lower left corner of each panel, beside its
      "A" button (shown, as it, while the mouse is over the panel; never in
      copies) — the QPI and gate imaging windows, real and q-space, and the
      map of grid windows: in the **map**'s, the map shown in an image window
      of its own, as shown (its processing, colours and contrast: Extract
      image); in the **dispersion**'s, the cut as a line spectroscopy window
      (as *Open cut*); in the **3D view**'s, the 3D view as it is in a window
      of its own — the maps stacked like a waterfall, the cut and its sheet —,
      drawn again from its own copy of the maps as shown: turned, tilted,
      zoomed, its *Maps*, *Height*, *Opacity*, *Cut*, *Perspective* and the
      map outlined (its slider) set apart from the window it came from; Edit ▸
      Copy and File ▸ Save As (PNG, TIFF, JPEG, or SPM processed data) take
      it, sessions and Edit ▸ Paste open it again.  The spectrum's Create
      window: in its corner, beside its grid lines button.
    * **Drift correction...** (real space; chosen by the user, the stack itself
      unchanged): the maps registered on one another and their distortions
      removed, in a new QPI window shown as this one.  *Reference*: the images
      followed — the topography of each map (best: its contrast does not change
      with the energy), the dI/dV maps themselves, or the stack's topography
      (one image: one correction for every map, e.g. a grid spectroscopy).
      **Align the maps**: the shift of each map from the map shown, by
      cross-correlation of the references averaged over the lattice period (so
      that the larger features — defects, steps — decide the lattice vector),
      then refined by the phases of the lattice (a fraction of a pixel).
      **Lawler–Fujita correction** (M. J. Lawler et al., Nature 466, 347
      (2010)): the slow distortions within each map (piezo creep, thermal
      drift) from its atomic lattice — the two **Bragg peaks** found in the
      Fourier transform of the reference (marked 1 and 2; a click on the
      transform chooses another, set to the lattice's mean wave vector), the
      lattice phase averaged over **σ** (2 lattice periods at first; shorter
      follows faster distortions, longer is less noisy) gives the displacement
      u(r), and each map is taken at r − u(r) — every map brought to the same
      lattice.  *One correction for every map* (from the map shown: maps
      measured together), *Cut to the area measured in every map*.  The
      previews show the reference of the map shown, its transform with the
      peaks and the reference corrected; the shifts, peaks, σ and the largest
      displacement are noted in the new window's Info.
    * **Fourier transform (QPI)...** (real space): each map as shown is
      normalised (none, ÷ its mean, ÷ its standard deviation), its background
      subtracted (mean, plane, 2nd-order surface, line by line), windowed
      (Hann, Hamming, Blackman...: no cross at q = 0 from the edges), zero
      padded if wanted (×2, ×4: finer q steps) and Fourier transformed —
      modulus |F| or power |F|²; then optionally the centre removed (a disc
      around q = 0), **symmetrized** (mirror, C2, C3, C4, C6, with mirrors:
      the mirror line at an angle from qx, e.g. along a Bragg peak),
      Gaussian-smoothed, on a square-root or logarithmic scale, and **kept to
      |qx|, |qy| ≤ q** (the whole transform's range, the Nyquist limit, is
      shown).  q = 2π/λ (or 1/λ, π/λ) in 1/Å or 1/nm.  The settings are kept
      for the next time.  The QPI stack opens in a new QPI window in q-space
      (axes qx, qy centred on q = 0; the read-out gives |q| and the wavelength
      λ): its line cut goes **through q = 0** (drag one end, the other
      follows; the dispersion from −q to +q); *Through q = 0* off, the line
      goes anywhere, its axis from its middle with *Symmetric axis*, and the
      cut can then be **averaged with its mirror image** about its middle (±q).
  * **Advanced process ▸ Geometric phase analysis (GPA)** (M. J. Hÿtch et al.,
    Ultramicroscopy 74, 131 (1998); in STM: M. J. Lawler et al., Nature 466, 347
    (2010), A. Mesaros et al., Science 333, 426 (2011)): the periodic modulations
    of a map — its atomic lattice, a charge density wave (CDW), the gap
    modulation of a pair density wave (PDW), a moiré pattern — as maps of their
    amplitude, phase and local wave vector, in a window of its own (the data
    window is not changed).  Near a peak Q of the Fourier transform a modulation
    is a(r)·cos(Q·r + φ(r)); the map multiplied by e^{−iQ·r} and averaged over a
    Gaussian of width **σ** (a lock-in) gives A(r) = ½·a·e^{iφ}.  σ is the
    spatial resolution of the maps and sets the band of the transform kept around
    each peak (about 1/σ).
    * **Image (topography, dI/dV map, gap map...)...** — the active image
      window; **Maps against the energy (grid, QPI stack)...** — the active grid
      spectroscopy or QPI stack in real space (the map at the energy chosen, and
      the curves against the energy); **Gap map of a grid (for a PDW)...** — Δ(r)
      of the active grid from its coherence peaks.
    * **Wave vectors** (a table: name, kind, |q|, period, direction, contrast —
      how many times the peak stands above the transform around it; below 3 it
      is marked weak): the **Bragg peaks** of the lattice (two, three for a
      hexagonal one — only when they make one lattice) and the strongest
      **modulations** inside the first Bragg ring (one per direction, each set
      to its mean wave vector, pointing right: −90° < angle ≤ 90°), found at
      first (*Find* again).  A stack finds them in the transforms of **all its
      maps together** (√⟨|F|²⟩: a CDW present at some energies stands out, one
      whose contrast reverses does not cancel) or in the map shown (*Peaks of*).
      A **click on the Fourier transform** adds a modulation peak, a Bragg peak,
      or moves the peak chosen in the table (the strongest point within a few
      pixels, set to its mean wave vector; a click on a peak listed chooses it);
      *The peak chosen is*: a Bragg peak or a modulation; double-click a name to
      rename it; *Remove*.  **Commensurate...** adds a reference exactly
      Q = (m/n)·G (e.g. 2/7·G₁ for 4Ha-NbSe₂, 1/3·G for a 3×3 CDW), the fraction
      suggested from the modulation chosen: its phase is then flat where the
      modulation is commensurate and its gradient is the incommensurability
      elsewhere.  The transform (zoomed on the peaks; its "A" button: all of it)
      shows each peak and −Q circled in its colour with its name, a commensurate
      reference crossed, and dashed circles where the lock-in keeps half of the
      transform (|k − Q| = 1.18/σ: peaks inside are taken with it).
    * **σ** (2 periods of the longest wave at first, *2 periods* again; its
      periods and the resolution shown).  **Adaptive references** (T. A. de
      Jong et al., Nat. Commun. 13, 70 (2022)): the lock-in made with references
      on a grid around each Q (± span/σ, steps of 1/σ), keeping at each point
      the one of largest amplitude and correcting what is left of the mismatch —
      where the wave vector moves away from Q by about 1/σ or more (domains of
      another period, strong strain, a moiré), a fixed reference underestimates
      the amplitude (by e^{−σ²|Δq|²/2}) and pulls the phase gradient toward Q;
      the summary warns when a wave is more than 0.7/σ off its reference.
    * **The maps** (the large picture; the wave — or the lattice, the moiré, the
      comparison — and the quantity chosen above it; a peak chosen in the table
      is shown): **amplitude** a = 2|A| in the map's unit (half the peak-to-peak
      height), **phase** φ (−π … π in a cyclic palette), **phase relative to the
      lattice** φ + Q·u (the drifts and distortions of the scan taken off, as by a
      Lawler–Fujita correction, the registration on the atoms kept: one value
      where the modulation is locked to the lattice), the **modulation alone**
      (a·cos(Q·r + φ): the map Fourier filtered around ±Q), the **local wave
      vector** |q| = |Q + ∇φ| (from A's phase steps between neighbouring pixels:
      no unwrapping), its **period** and **direction**, **Δq** = q − Q (with
      arrows), the **commensurability** |q(r)|/|G(r)| (G: the Bragg peak of a
      commensurate reference, else the one nearest in direction) and the
      **incommensurability** |q|/|G| − m/n.  The **lattice** (two or three Bragg
      peaks): the displacement u of the atoms from the mean lattice (φ_i =
      −G_i·u, least squares with three; arrows), the strains ε_xx, ε_yy, ε_xy, the
      dilatation and the rotation ω — from the phase gradients, physical axes,
      non-square pixels allowed; ε > 0 where the lattice is expanded.  A **moiré
      pattern** of a twisted bilayer (its three peaks as the lattice, *a* and
      Poisson's ratio ν of the layers): the local **twist angle** and **uniaxial
      heterostrain** (the singular values of the map taking an ideal hexagonal
      triple of |G| = 4π/(√3·a) onto the local moiré wave vectors, T = θ·J − E)
      and the moiré period.  Phases in the cyclic palette from −π to π,
      differences (Δq, strain...) in a palette centred on 0, the rest in the
      window's palette.  The **dashed frame**: within 2σ of the edges the lock-in
      lacks data on one side (the phase gradient off by about 30 % at 1σ, 2 % at
      2σ) — those values are left out of the statistics and the defects.
    * **Topological defects** (red circles +1, blue −1): the points around which
      φ turns by ±2π counter-clockwise (y upwards) — vortices of a CDW,
      dislocations of a lattice — counted only inside the modulation (on a
      circle of 1.5σ around them its amplitude, lowest quarter, at least a
      quarter of its typical amplitude) and not as pairs closer than σ
      (unresolved).  The *Defects* tab lists them; a modulation's are checked
      against the lattice's (a vortex where the Bragg phases do not wind is the
      modulation's own); the lattice's with their **Burgers vector** (G_i·b =
      −2π·n_i from the windings n_i of the Bragg phases; |b| in lattice
      constants).
    * **Histogram** (inside the frame) of the map shown — a phase weighted by the
      amplitude, with its circular mean and coherence (1: one phase everywhere);
      the commensurate m/n marked on |q|/|G|; *Create window* on the graph.
    * **Compare two modulations**: the phase of wave A of this map against B's
      — this map, or another image window of the same number of pixels (e.g. a
      gap map and a dI/dV map, or the topography, of one grid) — B's lock-in made
      at **n·Q_A** so that φ_B − n·φ_A does not depend on the origin (n = 1: ρ_Q
      against Δ_Q; n = 2: the CDW ρ_2Q a PDW Δ_Q makes, ρ_2Q ∝ Δ_Q·Δ*_−Q): its
      map, its circular mean (weighted by the amplitudes), spread and
      coherence, the correlation of the amplitudes and how many of A's defects
      have one of B's within σ.
    * **Summary** (*Copy*): each wave's |q|, period, amplitude, commensurability,
      defects; the lattice's mean strain and rotation and its dislocations; the
      moiré's twist angle and heterostrain; the comparison — and warnings (a
      map partly without data, a wave off its reference).
    * **Against the energy** (a stack): *Compute against the energy* makes the
      lock-in of every map: the **mean amplitude**, the amplitude ÷ the mean
      signal (the depth of the modulation), the **phase** against the map chosen
      or against the map at the **opposite energy** (a CDW's contrast reversal
      across the Fermi level: π) and its coherence, for each wave (the red line:
      the energy of the map shown; *Create window* on the graph).  *Create
      window: amplitude and phase against the energy*: the wave chosen at every
      energy in a grid window (its spectrum: the amplitude at a point).
    * **Create window**: every map of the wave (lattice, moiré, comparison)
      chosen, one channel each, the one shown first in its palette; the Fourier
      transform (qx, qy).  The settings are noted in each window's Info.
    * **Gap map of a grid**: each spectrum's coherence peaks — its highest point
      between *from* and *to* above the *centre* (E₊) and below it (E₋), refined
      by a parabola (no peak inside the range: no value) — Δ = (E₊ − E₋)/2, Δ₊,
      Δ₋, the centre, the peaks' heights and their ratio and the signal at the
      centre; the spectra optionally smoothed first; the spectrum of the point
      clicked with the range shaded and the peaks found.  *Create window* opens
      the maps as an image window — its geometric phase analysis shows a PDW's
      modulation of the gap.
  * **Advanced process ▸ Spectroscopic maps**: maps made of the spectra of a
    grid spectroscopy, and the radial average of a map — each in a window of its
    own (the data window is not changed; the window keeps a copy of the spectra
    as shown in it: channel, sweep direction, normalisation, lock-in
    calibration, curve processing).  A click on a map shows that point's
    spectrum below it.
    * **Fit every spectrum of a grid...**: every spectrum fitted with the
      settings of an **open fit window** — Superconducting gap fit or Kondo fit
      opened on the grid (they fit the spectrum of the point clicked in the grid
      window; *Open a gap fit / a Kondo fit on this grid*), or Nonlinear curve
      fit / Custom defined fit on a curve of it (e.g. made by Select points):
      its function, range, range left out, fixed parameters, bounds, weighting
      (statistical; not one that needs another curve) and fit control — set it
      up and test it there first.  **Starting values**: the result of the point
      fitted just before (the points taken row by row, back and forth — always a
      neighbour: fast and steady), the fit window's values, or found from each
      spectrum; a fit from other values that does not converge, or ends with an
      R² below 90 % of the typical one (a wrong minimum), is made again from its
      own starting values and the better kept.  **Spectra**: every point, or
      averaged over 2 × 2 … 5 × 5 points first (less noise, fewer fits).
      Progress with the time left; *Stop* keeps the fits made; the maps fill in
      while it fits.  The maps: each parameter fitted and its error, R², the
      reduced χ² and whether each fit converged, with their statistics; *Hide R²
      below* and *Hide fits not converged* leave those points blank (in the maps
      made too); a click shows the point's spectrum with its fit and the range
      fitted, and every value.  *Create window*: every map in an image window
      (the settings in its Info).
    * **Feature and integral maps of a grid...**: up to 8 **measures** made on
      every spectrum — the **value at an energy** (e.g. the zero-bias
      conductance), the **mean** or the **integral** over a range (spectral
      weight), a **peak** or a **dip** in a range: its energy (refined by a
      parabola), the signal there, its prominence, full width at half
      prominence and area — measured on the spectrum less the straight line
      joining the ends of the range (a sloping background does not move it);
      none where the highest / lowest point is at an end of the range (no peak
      inside).  The spectra may be smoothed first (Gaussian of a number of
      points).  The ranges are shaded on the spectrum of the point clicked, each
      in its colour, with what was found and its values.  *Create window*: every
      map of every measure.
    * **Setpoint-free ratio maps (Z, R)...**: a dI/dV map measured with the
      feedback loop opened at a setpoint is g(r, E) = e·I_s·N(r, E) / ∫ N(r, ε)
      dε (0 … e·V_s): the factor in front changes from point to point (the
      setpoint effect) and cancels in **Z(r, E) = g(r, +E) / g(r, −E)** or
      **R(r, E) = I(r, +E) / |I(r, −E)|** (the current recorded with the
      spectra) — Y. Kohsaka et al., Science 315, 1380 (2007).  A stack against
      E > 0 between the energies chosen (−E interpolated between the energies
      measured when they are not symmetric, the largest distance noted), the map
      at the energy chosen and the ratio against E of the point clicked;
      *Create window* opens it in a **QPI window** (its Fourier transform: the
      QPI of the ratio maps).
    * **Iso-surface (3D)...** (a grid or QPI stack): the surface where the signal
      equals a level in the box of X, Y and the energy — marching tetrahedra on
      the stack (reduced to a size), drawn shaded by its own renderer (the
      triangles far to near), turned and tilted with the mouse; Copy / Save
      picture.
    * **Radial average and circle cut around a point...** (an image, or a grid):
      *Profile: Circle cut* — the map along a circle about the centres against the
      angle (0° along +X, counter-clockwise), averaged across a width and over the
      centres, its strongest n-fold harmonic; of a grid also angle × energy.
      *Radial*: the mean of
      the map in rings about one or several **centres** — a click adds one, moved
      to the nearest maximum (e.g. a vortex in a zero-bias map) or minimum within
      a reach if wanted; several centres (vortices) averaged together; *Remove*,
      *Clear* —, out to a radius, rings of a width (a pixel at first; each ring
      at the mean distance of its pixels).  The profile with ± its standard
      deviation, and the **core fit**: f∞ + A·(1 − tanh(r/ξ)), f∞ + A·e^{−r/ξ}
      or f∞ + A·e^{−r²/2ξ²} over a range of r — ξ with its error (for the
      zero-bias conductance about a vortex: the core size, close to the
      coherence length).  A grid: the map at the energy chosen; *Create window:
      against the distance and the energy* — the radial average of every map,
      a line spectroscopy window (its spectrum at a distance, its profile at an
      energy).  *Create window: the profile* — the mean, its standard
      deviation, the pixels of each ring and the fit in a window of curves.
  * **Advanced process ▸ Frequency shift deconvolution** (ncAFM; a window of
    Δf(Z) curves): the tip–sample force of an FM-AFM frequency shift curve, in a
    panel of its own beside the window (Δf as measured, as deconvolved and
    recomputed from the force; the force, the energy or the force gradient) —
    a window of curves only when asked (*Create window*: force, energy, force
    gradient and both Δf against Z).  To first order (Giessibl 1997) the
    force F shifts the frequency by Δf(z)/f0 = −(1/(π·a·k))·∫₋₁¹ F(z +
    a(1 + u))·u/√(1 − u²) du, z the distance of closest approach, a the
    amplitude (zero-to-peak), k the spring constant; Ω = Δf/f0.  The methods,
    each with its formula (as written and printed) and reference:
    * **Sader–Jarvis** (any amplitude; Appl. Phys. Lett. 84, 1801 (2004)):
      F(z) = 2k ∫_z^∞ [(1 + √a/(8√(π(t − z))))·Ω(t) − a^(3/2)/√(2(t − z))·
      dΩ/dt] dt and U(z) = 2k ∫_z^∞ Ω(t)·[(t − z) + (√a/4)·√((t − z)/π) +
      a^(3/2)/√(2(t − z))] dt (the singularity at t = z integrated over the
      first interval);
    * **matrix method** (Giessibl, Appl. Phys. Lett. 78, 123 (2001); Welker,
      Illek & Giessibl, Beilstein J. Nanotechnol. 3, 238 (2012)): the forward
      relation discretised — the force linear between the points, the
      integrals over the oscillation exact — and inverted (exact to first
      order; it amplifies the noise: smooth Δf; at most 4000 points);
    * **small amplitude** (a ≪ the decay length; Albrecht et al. 1991):
      k_ts = 2k·Ω, F(z) = 2k ∫_z^∞ Ω dt;
    * **large amplitude** (a ≫ the decay length; Giessibl 1997, Dürig 1999):
      F(z) = −√2·k·a^(3/2) ∫_z^∞ (dΩ/dt)/√(t − z) dt.

    The cantilever — f0, k, the amplitude (zero-to-peak or peak-to-peak) —
    is read from the file's header or comment when written there (e.g.
    "Fresonancia=…Hz", "k= … N/m", the oscillation's volts times their
    nm/V calibration, Nanonis "Center Frequency", "Amplitude Setpoint"),
    else typed.  The curve: its Z (closest approach, or the oscillation's
    centre: z = Z − a), which end is far from the surface (auto: where |Δf| is
    smaller), the long-range Δf subtracted (the far end's, or a value typed:
    the force found is then the short-range force), Δf beyond the curve (0,
    or an exponential fitted to its far 20 %, over 12 decay lengths and at most
    3 times the curve — none when the far end decays over more than the
    curve's length: a long-range Δf, to subtract), a Savitzky–Golay smoothing.
    The check: the Δf of the force recovered against the curve (rms misfit) —
    a few % or more: the method does not suit the amplitude; some force laws
    evade the measurement at some amplitudes (Sader et al., Nat.
    Nanotechnol. 13, 1088 (2018)): compare two amplitudes when in doubt.
  * **Advanced process ▸ KPFM analysis** (ncAFM): the contact potential
    difference of Kelvin probe force spectroscopy, each Δf(V) curve fitted by
    the parabola Δf = c0 + c1·V + c2·V² = −(f0/(4k))·∂²C/∂z²·(V − V*)² + Δf*,
    in a panel of its own: V_CPD = V* (bias on the sample) or −V* (bias on
    the tip), with its standard error, Δf*, the curvature, R² and — with f0
    and k — ∂²C/∂z²; curves that open upwards, have too few points or a vertex
    outside the range are flagged.  *Range*: the biases fitted.
    * **One curve** (a window of curves): the curve, its parabola and V*.
    * **Several curves** (the Δf curves plotted in a window of curves, or the
      files selected in the data browser — *Use the files selected in the
      data browser*, also when no window is active): a table of every V_CPD
      and a **map** of them, one pixel per curve in their order from left to
      right (*Columns*: a raster of point spectra folded into rows, top to
      bottom), with V_CPD of each curve and the line cut.
    * **A line spectroscopy** (line or gate map): V_CPD along the line.
    * **A grid spectroscopy**: the **V_CPD map** with a **line cut** (drag its
      ends; *Width*: parallel lines averaged) and its profile, the statistics
      (every point with *Copy table*).  Line and grid maps: the signal shown
      in their window (the frequency shift is shown when the panel opens).

    A click on the map or a row of the table shows that curve with its
    parabola.  *Create window*: the curve shown with its parabola, the
    **V_CPD map as an image window** (V_CPD, σ, Δf*, the curvature, R² and
    ∂²C/∂z² as channels: its profiles, palettes and image tools), V_CPD of each
    curve or along the line, V_CPD along the line cut.
  * **Advanced process ▸ Magnetic force microscopy...** (image windows): eight
    tools for MFM images — *Force gradient* (phase, frequency shift or amplitude
    → F′ or F′/μ0 from k, Q, f0, A0), *Lift height shift* (each spatial
    frequency × e^(−kΔz); towards the sample regularised), *Lift height
    difference* (the Δz laying one image onto a second one, its mismatch curve),
    *Cantilever tilt correction* (the tip's derivatives along its tilted axis
    undone or added), *Stray field simulation* (H_z, H_x, ∂H_z/∂z, ∂²H_z/∂z² or
    the force / force gradient on a point charge, point dipole or bar tip, above
    perpendicular media — the domains of the image —, longitudinal bits or a
    current stripe), *Tip transfer function* (Wiener-regularised, from a
    reference sample and its calculated field; the field recovered with it),
    *Magnetic and non-magnetic signals* (two scans of opposite magnetisation,
    aligned on the topography: half their difference and half their sum) and
    *Domain analysis* (up / down share, wall length and density, domain width,
    period from the spectrum, domains and bubbles, Set as mask).
  * **Advanced process ▸ Miscellaneous ▸ Synthetic image...** (no window of data needed; one window, kept open;
    user's wish; Miscellaneous: the tools that are not SPM processing): an image made from a model — an **atomic
    lattice** (the kinds of Process ▸ Lattice or a material, its constants and orientation, Gaussian atoms of a
    width and height, vacancies at random, a **domain wall** — the atoms beyond a line shifted by fractions of a₁
    and a₂ — and a **periodic modulation** — the atoms moved along or across q and their heights changed, a periodic
    lattice distortion or a CDW's contrast), **plane waves** (a table: amplitude,
    period, direction and phase of each, Add / Remove wave, presets; *Whole periods across the image* makes each
    wave periodic in the frame), **steps** (number, height, terrace width, direction, edge width) or **islands and
    bumps** (discs or Gaussian bumps, one at the centre or many at random, size spread, pits), or a **moiré lattice**
    (user's wish): up to eight layers, the top one first — each a material of the program's (graphene, h-BN with B
    and N weighted apart, TMDs, metal surfaces…) or the user's own (Materials...: any lattice and sites of the cell
    with their weights, shared as *.json files), twisted, strained biaxially or uniaxially (Poisson ratio), shifted,
    of a height —, drawn as the top layer on the moiré (STM-like), every layer's atoms or the moiré alone (the
    stacking of the layers' Bragg waves: no aliasing); the moiré period and direction of each pair in the note
    (exact against a/(2 sin(θ/2)) and the lattice-mismatch formula); Commensurate angles: the moiré period against
    the twist (a line to drag), the twists at which two layers share a supercell within a strain tolerance (twisted
    bilayer graphene's √(3m² + 3m + 1) cells, square lattices' Pythagorean ones, near-commensurate cells of
    mismatched lattices), applied with a double click and outlined in Layers in colour, Snap; Twist series: a movie
    of the image against the twist; Create window: the image, each layer and the stacking as channels — with a tilt,
    white noise and line noise (a seed makes the random parts repeatable).  The image and its Fourier transform (Hann
    window, log scale) follow every change; the note gives the number of atoms and the first Bragg peaks, the waves
    used, the coverage; *Create window* opens the image (its settings in its header), the window stays open.
  * **Advanced process ▸ Miscellaneous ▸ Color palette generator** (no window of data needed; one
    window each):
    * **Palette from image...**: a picture of a colour bar (PNG, TIFF, JPEG —
      e.g. cut from a figure); its colours are read along a line drawn in red on
      the picture: across its **longer side** at first (or horizontal /
      vertical), at a chosen place of the other side (50 %), **averaged over** a
      few pixels across (the noise of a JPEG smoothed), **from … to …** along it
      (a frame or labels at the ends left out); ▸ marks where the lowest value
      starts.
    * **Palette from Matplotlib...**: **every colour map of Matplotlib**, each
      with its colours, by group (perceptually uniform sequential, sequential,
      diverging, cyclic, qualitative, miscellaneous, other) or found by name;
      `…_r`: reversed.  Needs Matplotlib (`requirements.txt`).
    * Both: the **number of control points** (2–256, 16 at first) — **evenly
      spaced**, or **where the colours bend most** (each point where the
      palette drawn by the others differs most from the source: e.g. jet within
      1.5 levels with 12 points); *Reverse*; the name (the file's or map's at
      first).  The preview shows the colours of the source over those of the
      palette, the control points between them, and the largest difference
      between the two (levels of 255).
    * **Format** (toggle buttons): **YiSPM** (`.lut`, this program's format),
      **WSxM** (`.lut`, as WSxM writes it: its header, "Image header size" the
      size of the file, CR LF lines — for WSxM's `lut` folder) or **Createc
      STMAFM** (`.pal`: "STMAFM-Palette", two lines that STMAFM skips, then the
      256 colours, red green blue, eight characters each; in STMAFM: right click
      on the palette bar ▸ *Load STMPalette*) or **Nanonis** (`.cpal`, as
      Nanonis writes its palettes in `C:\ProgramData\Nanonis\Color palettes`:
      `[ramp]` — `indexes=` the control points on Nanonis's scale 0…252 (253 at
      most), `colors=` 41DC, FF0000 as in every palette of Nanonis, then the
      colour of each point in hexadecimal — and `[colors]`, the colours of the
      scan window, Nanonis's own).  For a `.lut`, **Save in the palettes folder
      of YiSPM** (the program's `palettes/`; a palette of the same name:
      asked first) — offered at once in Palette Settings when the colour maps
      come from that folder; for a `.cpal`, **Save in Nanonis's colour palettes
      folder** (when Nanonis is installed); else (and for a `.pal`) a file is
      chosen.  The settings are kept for the next time.
  * **Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges (Beta)...** (marked Beta in the menu, user's
    wish: not yet finished nor fully tested — the manual's page says so too; no window of data needed; one window, kept
    open; user's wish; `gui/heterostructure_dialog.py`, `gui/heterostructure_window.py`,
    `processing/heterostructure.py`): the edges of the 2D materials of a van der Waals stack (graphene, hBN,
    graphite…) drawn on its optical picture, from AFM images — which show the stacking, on a small field — and from the
    picture — which shows the whole device.  Three panels:
    * **AFM images**: the channels of the calibrated image windows (frames in metres; not pictures, movies or results)
      ticked to be used, as processed in their windows or as recorded; the one chosen is shown.  Each window is a
      `Frame`: its size, offset and scan angle in the scanner's coordinates.
    * **Optical picture**: a picture file (`QImageReader`; reduced above 4 Mpx) or a picture window of the workspace —
      one that shows the whole device —, in its natural colours (`ImagePlot.set_true_colours`), its pixels as units.
      Each scan (`scan_key`: its frame and time; the channels of one scan in several windows are one frame) has a
      `Placement`: a similarity from the scanner's metres to the picture's pixels (calibration, angle, position,
      mirrored).  Opening a picture runs **Auto align** (`align_frames`): the calibration is not asked — the frames'
      true sizes give it.  The AFM topography as recorded (`_afm_for_edges`: unscanned lines — exactly flat — left out,
      plane, medians against line jumps and particles, clipped to 1–99 %; `_afm_edges`: the smoothed gradient, the part
      of ∂Y common to a scan line and of ∂X common to a column — line offsets, the scanner's bow — taken away) and the
      picture's L*a*b* edges are compared by a masked normalized cross-correlation (`_Correlator`: every position at
      once by FFT; the correlations of a footprint shared by the scans of one size; a score weighed by the square root
      of the share of the frame on the picture), for every angle of ± the range (180°: a whole turn) and every
      calibration that makes the frames 8–100 % of the picture's shorter side (steps of 12 %).  The scans share the
      angle and the calibration, each at its own place (the stage moved between them); with *Move together* (on when
      they have their own scanner offsets) they are one rigid group (`Placement.moved_like`).  Coarse pass: the two
      scans of most structure, each about 56 px across (the picture at most 200 px; angles in parallel threads);
      the best 4 distinct matches of each calibration checked with every scan about 96 px across (scores of one
      size: small footprints match anywhere by chance); the best 6 refined (5 angles × 5 calibrations, the first step a
      whole coarse step either way), the best 2 down to the picture's pixels; ranked: *Next match*; the calibration,
      angle and scores shown.  The calibration found (score ≥ 0.5) or measured is remembered per picture size
      (`heterostructure/calibrations`) and searched first (±15 %) the next time.  *Fixed* keeps a known calibration
      (typed, or measured on the scale bar: two clicks, the length typed).  By hand: the handles (centre: moves;
      corner: turns, and scales when the calibration is free; the other scans take the angle and calibration unless
      they move together), the angle typed, or point pairs (`fit_placement`; scans placed apart: `fit_shared`, one
      angle and calibration, a position each).  The AFM image chosen is drawn over the picture (an image item with the
      placement as its transform; an opacity slider).  Metal contacts: kept, or left out of the picture's regions
      (`contacts_mask`: the gold-like colours — L* > 50, b* > 18, b* > 1.5 |a*| — or a colour picked, within ΔE; specks
      left out, grown by 2 pixels).
    * **Result**: an `OutlineLayer` over the picture and an `OutlinesEditor` — the materials (name, colour, width,
      line style of `curve_style.LINE_STYLES`, shown, in the legend; Add, Remove, Clear outlines, Draw by hand, Edit
      points, Undo) and the legend (corner, text size, box, text colour).  A material is found from points clicked on
      an AFM image and on the picture (a right click removes the nearest): `grow_region` (the connected pixels within
      a tolerance of the point's 3 × 3 mean — AFM: the ticked channels each scaled to its 1–99 % range, in %; picture:
      the smoothed L*a*b* colours, ΔE), `clean_region` (opened and closed, holes filled, small parts left out), then
      `material_outlines` puts the AFM regions (inside the footprints of the frames where it was picked) and the
      picture's region (elsewhere) on a grid as fine as the AFM pixels (at most 8 per picture pixel and 3 million
      cells), smooths it, outlines it at 0.5 (marching squares, `processing/contours.py`) and simplifies it
      (Douglas–Peucker).  Found again (after a short pause) when a point, a setting, a placement or the contacts
      change — not a material changed by hand (`detection["by_hand"]`) until its own points or settings change.
      *Create window*: an `ImageData` of the picture's channels (Grey, Red, Green, Blue) at its true size,
      `source_format` `HETEROSTRUCTURE_FORMAT`, its materials (the outlines in the frame's metres:
      `picture_to_frame`) and legend in its metadata.  The window's settings (calibration, Fixed, contacts, opacity,
      angle range…) are kept.

    The result opens as a **`HeterostructureWindow`** (chosen by `create_data_window` from its `source_format`): an
    image window with *Natural colours* (its processed Red, Green, Blue channels through `set_true_colours`, the
    colour bar hidden meanwhile; off: the channel chosen in the colour map) and *Outlines...* (the editor in a window
    of its own, Ctrl+Z there; on the map Delete, Enter and Esc work only while editing or drawing — the main window's
    Ctrl+Z stays *Undo Last Process*).  The outlines are kept in the frame's metres (`processed_dataset` writes them
    into the metadata: a zoom or a duplicate keeps them), in the view state (`"outlines"`), and drawn on the copies
    and saved pictures through `ImagePlot.overlay_painters` (copies with axes: the layer itself; its edit marks are
    `HIDDEN_IN_COPIES`).
  * **Normalise** (spectrum, grid and line windows; point at an item for
    details): each spectrum ÷ its mean, ÷ its maximum, ÷ its value at the
    sweep ends (background / normal state); **(dI/dV) ÷ (I/V)** with the
    current of the same spectrum and sweep direction, plain or with Feenstra's
    broadened I/V (ΔV = 10 % of the sweep range, no divergence at 0 V; on the
    current itself dI/dV is numerical, i.e. d ln I / d ln V); for I(V) curves
    **I ÷ V** (conductance) and **log₁₀|I|**.  With a lock-in channel the
    normalised conductance is in arbitrary units (× the modulation amplitude).
    Each spectrum ÷ its value at the **left end** or the **right end** of the
    x axis (lowest / highest sweep value; a spectrum that misses its last
    points uses its first measured one from that end), or ÷ its value at a
    **chosen point**: after choosing this item, click the graph (the pointer
    becomes a cross and the graph title says what to do; Esc cancels); the
    nearest measured sweep value is used and marked with a dashed "norm." line.
    Choose the item again to pick another point.
    The normalisation is shown in the processing bar (e.g. "each spectrum ÷
    its value at Bias = 500 mV") and copied/saved with the data.
  * **Bias auto offset correction** (windows of curves against a voltage,
    with their current recorded — and line, gate and grid spectroscopies, see
    below; off at first): the bias axis shifted so that
    the current goes through zero at 0 V.  The bias where the recorded current
    crosses zero is found (each crossing interpolated between the points either
    side; the current first smoothed over about 1 % of its points, so that noise
    about zero does not count; several crossings — noise, or I ≈ 0 across a
    gap — give their median, the middle of the gap); with forward and backward
    currents, the mean of the two, which also cancels the opposite shifts the
    sweep's capacitive current gives them.  **An offset of the current
    amplifier** moves that zero: near zero bias the conductance is at its
    lowest (a gap, a dip), so 1 nA off at 150 µS puts it 7 µV away from the
    middle of the dip.  When the file gives the amplifier's offset (Nanonis:
    *Current>Offset (A)* — e.g. 1.179 nA after a change of the gain range,
    still in the recorded current), the zero of the current less that offset
    is taken — if the dI/dV agrees: of the two zeros (as recorded, less the
    offset) the one nearer the bias the dI/dV is mirror-symmetric about, an
    offset already taken out of the current not being taken out twice (a
    dI/dV too irregular to tell: the file's offset).  That bias is subtracted
    from the x
    values of **every channel** of the window (dI/dV, current, all the
    others), before any other processing; the dataset itself is not changed.
    Turned on and off by the window's tick box **Bias auto offset** (above
    Lock-in calibration) or
    by **Process ▸ Curves ▸ Bias auto offset correction** (its button in the
    curve tool bar, left of Lock-in calibration).  Shown only for curves
    against a voltage with a current; greyed when the current never crosses
    zero (the tool tip says so).  The other tools use the corrected bias (the
    graph, I/V normalisations, Measure, fits, Copy Data, Merge curves…); the
    processing bar writes just the shift of the x values, e.g. "Bias auto
    offsetted by +9.136 µV" (the current through zero at −9.136 µV).  Kept by Copy /
    Paste, Duplicate and sessions; File ▸ Save As ▸
    processed data saves the curves shown against the corrected bias (opened
    again, they are not shifted twice).
    **Line, gate and grid spectroscopies** have it too (their tick box
    **Bias auto offset**, before Lock-in calibration in the top row of
    controls; the same menu item and button act on the active one — the
    button is in both tool bars, just before Lock-in calibration: the image
    tool bar's while the map is active, the curve tool bar's when a cut or
    the spectrum is clicked).  Their spectra share one
    sweep, and a bias offset of the instrument is the same for all of them:
    **one offset for every spectrum** — the zero of each spectrum's current
    is found as above (each smoothed, interpolated, the median of several
    crossings), and the **median of those zeros** is taken for each sweep
    direction (a few spectra far off — a tip change, a saturated current, a
    spectrum of noise — do not move it, as they would a mean; spectra that
    never cross zero are left out), forward and backward: their mean.  Not
    the zero of the average or median current: spectra of other amplitudes
    (other conductances along the line, at other gates) swap places at their
    zero, which moves that crossing by part of a bias step.  A grid of more
    than 2048 spectra: 2048 of them, evenly spread over it (a 128 × 128 grid
    of 1000 points takes about a quarter of a second).  The amplifier's
    current offset given by the file is taken off each current, when the
    median dI/dV agrees (as above).  The sweep of the window is then the
    recorded one less the offset: the map's bias axis (along X or Y — a gate
    map's bias axis, not its gate axis), the spectrum cut(s) and the
    waterfall, a grid's spectrum, slider value and expanded maps, the cursors
    and Multiple line cuts (each stays on its data point), the I/V and I ÷ V
    normalisations and a chosen normalisation point, Measure, the fits, Axis
    origin of gate maps and the curves made of the window (Create window of a
    cut, Average spectrum, Select points / areas, a QPI stack) all use the
    corrected bias; Lock-in calibration stays on the bias as recorded (as for
    curves).  The processing bar writes "Bias auto offsetted by +9.136 µV";
    the tick box's tool tip says why it is greyed (no current, not against a
    voltage, no current crosses zero, or the bias already corrected).  Kept
    by Copy / Paste, Duplicate and sessions, and by Zoom of a grid (the
    offset then found again from the spectra of the area).  File ▸ Save As
    ▸ processed data and the new windows made of a line (Zoom, Redimension,
    Recalibrate, Rotate) or a grid (Redimension, Recalibrate) are against the
    corrected bias — every channel: their sweep less the offset, noted in
    their Info ("X-axis offset corrected") —, and are not corrected again:
    their tick box is greyed ("the bias is corrected already").  Curves made
    of the window carry the same note, so a window of curves does not shift
    them again either.  Not in QPI windows and their cuts (their energies
    come from the grid's window, corrected there if need be).
  * **Tunnelling resistance** (windows of curves against a voltage whose
    setpoint is known; off at first): ticked, the tunnel junction at the
    **setpoint** — the bias and current the feedback loop held before it was
    opened for the spectrum — is shown below the tick box: **R = |V / I|**,
    the conductance **G = 1 / R** and G in units of the conductance quantum
    G₀ = 2e²/h = 77.48 µS (e.g. "R = 5.5 kΩ, G = 181.8 µS (2.347 G₀),
    Setpoint: 1.1 mV, 200 nA"); unticked, hidden.  The setpoint comes from the
    file (e.g. the Z controller's setpoint and the bias); a file without one:
    the first point of the sweep, where the feedback left the tip (the
    read-out says so).  With Bias auto offset on, of the junction's bias
    and current — the setpoint's less the bias offset (and the amplifier's
    current offset taken off by it): "(offsets taken off)".  A read-out
    only: the data, copies and saved files are not changed; kept by Copy /
    Paste, Duplicate and sessions.
  * **Lock-in calibration (S)** (spectrum, image, grid and line windows that
    have a lock-in / dI/dV channel — "Lock-in X", "LI Demod 1 X",
    "LI_Demod_1_X", "dI/dV"…; off at first): the lock-in signal re-gauged as a
    conductance in siemens, G = factor × signal + offset.  The tick box turns
    it on and off; ticking it opens its settings in a window of their own —
    also **Process ▸ Lock-in Calibration** (a button with its icon, a sine wave
    turned into "S", in the image and curve tool bars, after Recalibrate and
    Bias auto offset correction (the windows: their tick box after Bias auto offset);
    enabled for a window with a dI/dV signal).  There: the **signal** (second
    harmonics are left out), the **method**, what the method needs — the
    setpoint, the modulation and the amplifier gain are filled in from the
    file when it gives them — and the calibration found (its formula, the R²
    of a fit, and as a check |I/V| of the setpoint beside the calibrated dI/dV
    there); red when none could be found (the data then stay as recorded).
    The data follow every change; **OK** keeps the calibration, **Cancel**
    goes back to what the window had (opened by the tick box: off again).
    The settings window does not block the others (it can go behind them);
    it closes with its data window, and when the tick box is unticked.
    Only the fields of the chosen method are shown (the setpoint: only for
    *Setpoint conductance*), each with its unit: a number in that unit (V, A,
    S) or with its unit and prefix (700 µV, 0.7 mV, 100 pA; u for µ), shown
    again as understood ("1" in A: "1 A"; in red when not understood).  The
    setpoint comes from the file (grids too: *Bias* and the Z controller's
    *Setpoint* in the header; the modulation: the lock-in's *Amplitude*); a
    file without one (older grids): from the
    spectra — the bias of their first point, where the feedback left the
    tip, and the current measured there; the window says which.  A bias at
    an end of the sweep (typed as shown, e.g. −700 µV) is within it.
    On a map the fits are not offered — it is measured at one bias, one
    signal and one current per pixel, no I(V) to fit — and the window says
    so: calibrate spectra or a grid taken with the same lock-in settings by a
    fit, then on the map use *Factor and offset ▸ Use the last calibration*.
    Methods:
    * **Integral fitted to the current** (recommended; spectra with their
      current): I(V) = c + m·∫signal dV (+ y0·V), one constant per spectrum —
      integrating averages the lock-in's noise out, where a derivative of the
      current amplifies the current's.
    * **Fitted to the current's derivative**: the current's slope over a few
      points (11 at first: fewer, its noise dominates) = m·signal (+ y0).
      Both fits: *Fit range* (empty: every point) and *Fit the lock-in's
      offset too* (off at first: where the conductance changes little the
      offset trades against the factor).  A grid's or a line's average
      spectrum is fitted (the model is linear).
    * **Setpoint conductance**: the signal at the setpoint bias taken as
      |I_set/V_set| (ohmic at the setpoint), every bias scaled alike; a map:
      its mean (at constant current I/V = I_set/V_set everywhere).
    * **Lock-in settings**: G = I₁ / V_mod with both as amplitudes — I₁ the
      signal in A (a demodulated current), or the output in V × sensitivity /
      full-scale output ÷ 10^gain V/A; the modulation given as RMS,
      amplitude or peak-to-peak and the output as RMS or amplitude (RMS: × √2,
      peak-to-peak: ÷ 2).
    * **Factor and offset** typed; *Use the last calibration* takes the one
      found last in the session (e.g. on spectra, for a map measured with the
      same lock-in settings).
    The other tools then work on the signal in S (Normalise, Derivative — S/V
    —, fits, Average spectrum, the map as an image, profiles, 2D FFT, zoom, copies,
    Save As); the calibration is the first step of the processing bar, and is
    kept with the window (Paste, Duplicate, sessions).
  * Grids (CITS, grid spectroscopy, movies): map at the selected
    sweep value (slider, or drag the red line in the spectrum plot); click on
    the map to show the spectrum at that point (**Create window** in the lower
    left corner of its graph, beside the grid lines button, with the mouse over
    the graph: a curve window with the spectrum as plotted).  The slider goes from the
    lowest (left) to the highest (right) sweep value, and the red line cannot
    leave the measured range.  Grid and line windows open large enough to
    show every control (within the workspace when it is big enough).
    Grid spectroscopy tools (Image tool bar, grid group; Process ▸ Grid
    Spectroscopy):
    * **Select points** (red crosses): click points of the map (green crosses; a
      click on a chosen one takes it out, Backspace the last one, Esc cancels),
      right-click: their curves together in a new window "Curve from …" — the
      signal as displayed (channel, sweep, curve processing, normalisation), one
      curve per point ("[row, column]"), *Show average* for their mean.
    * **Select areas** (blue rectangles): drag areas on the map, right-click: every
      curve inside them (each point once) in a new window "All curves from …".
      **Every selection stays drawn** — on the map, the expanded maps and the
      grid's topography window (opened with the Topography button: where the
      points / areas are on it, turned with its frame) — while its curves window is
      open: **those of the curves window used last in green**, the others in blue.
      A click on a curves window (activating it) turns its points / areas green, so
      that each window shows where its curves come from.
    * **The map as an image** (no Extract image tool any more: the *Create window*
      button in the lower left corner of the map, beside its "A" button, with the
      mouse over the map — and under each map of the expanded mode): the map shown
      (e.g. dI/dV at the bias chosen) as an image
      window, with the processing of the maps (undoable there), the colours, the
      contrast and the zoom — the same picture.  It keeps the colour scale of the
      grid's maps (without their 0.5 % most extreme values; a few spikes of a dI/dV
      map would otherwise leave the rest of it in one colour), also after more
      processing (its Info: *Colour scale*); a map of a QPI stack of maps measured
      one at a time: from its lowest to its highest value, as images.
    * **Expanded mode** (blue panes; again: back to its size before): the window
      grows to about 1460 × 790 pixels (within the workspace, never smaller than
      it was) and shows the maps at several bias values side by side — *Maps* (9
      at first, fewer when the grid has fewer biases; up to 64), their bias values
      spread over the whole sweep at first, each one changed alone with **its bar
      under it (drag it)**, ◀ ▶ beside the bar or the wheel over the map;
      *Topography* (when the grid has one): in the middle — and, **on the right,
      the spectrum (e.g. dI/dV) of the point marked**, with its own tools
      (Create window, curve tools, copies).  The points / areas chosen and the
      point of the spectrum (cyan +) are drawn on every map; a click on a map
      (then the arrow keys) chooses the point of the spectrum.  **Create window**
      under each map, shown while the mouse is over it: that map in an image
      window, as drawn there (its bias, processing, colours, colour range); under
      the topography: its window.  QPI and gate imaging windows have the expanded
      mode too (the maps at several energies / gate voltages, in real space or
      q-space; about 1060 × 790 pixels, the maps alone).  Saved with the window.
    * **Gaussian smooth** and **Matrix convolution** process every map too, and
      **Rotate** (+90°, −90°, 180°, by an angle, empty corners filled or not) opens a new
      grid of every map turned — spectra interpolated, tip positions and topography
      turned with them.
    * **Global plane, Smooth, Flatten, Equalize** process every map (the processing
      bar says "maps …"; the spectra are not changed); Global plane and Smooth (and
      Create window) open a new grid window with it — the best plane of each map
      subtracted, each map smoothed — (its maps with their own contrast).  The Flatten and
      Equalize windows show the map shown — their pictures and the height chart
      without the most extreme values, as the grid's maps.  **Zoom**: drag an area on the map: its spectra as a new
      grid window (its topography too, when it covers the grid's area); **Palette
      setting** as on images.  Undo (Ctrl+Z) takes back the last step, of the maps
      or of the spectra.
    * **Redimension** and **Recalibrate** (Image tool bar, as on images) open a new
      grid window of the signal as displayed — the lock-in calibration in siemens,
      the curve processing, a normalisation applied (that signal first, "…
      (processed)" when only calibrated; the file's channels after it), the
      colours, sweep value and processing of the maps kept.  Redimension: other
      numbers of rows and columns of points over the same frame (each spectrum
      interpolated between the points around it, or the average of the points it
      covers; tip positions and per-point parameters follow).  Recalibrate: the
      frame's width and height × their factor (X and Y keep one unit; a negative
      factor mirrors the grid; the map starts at 0) and the signal shown × factor
      + offset, e.g. from pS to nS — the new window's colour bar and spectrum then
      write their numbers in nS (the values stay in SI).
    * **Profile** (Image tool bar, as on images): lines clicked on the map, each
      one's profile in a new window — the map shown along the line; **it follows the
      sweep value** (the slider, the red line of the spectrum: its window's bar says
      "map at Bias = …") and the signal, normalisation and processing of the maps.
      The lines are edited as on images (drag, right-click menu, Paste Profile);
      the clicks that draw them do not choose the point of the spectrum.
    * The **Topography** button opens the grid's topography with the point of the
      spectrum marked on it (a cyan +, following the clicks on the map).  Its
      window has **Replace image...**: another image of the workspace (as shown:
      its processing and colours) becomes the grid's topography there — the point
      is placed by the frames on the sample (sizes, centres, scan angle) when both
      have one and they overlap, else as on the grid's own area.
  * **Localize acquisition** (Process ▸ Localize Acquisition; a button in the Curve
    tool bar and in the grid group of the Image tool bar; windows of curves, grid and
    line spectroscopies): where the data were measured, drawn on an image of the sample.
    A window lists the open image windows, each with a small picture (the acquisition
    drawn on it) and whether it shows all of it, part of it or none of it (those
    cannot be chosen; nor images without a place on the sample, e.g. distance × bias);
    the best one is chosen at first — the image the data were measured on when the
    file says (Createc `LinkFilename`, a grid's topography), else the smallest image
    showing all of it, from the data's folder first.  Then:
    * **curves**: a **cyan cross** at each place they were measured, with its name —
      several places for a window of several curves (the points chosen on a grid:
      each "[row, column]"; merged curves: each file), all its curves whether shown
      or not;
    * a **line spectroscopy**: its line from the first to the last spectrum, drawn
      as a **dashed profile** of the image — edited as any profile (drag its ends or
      the whole line, right click for its menu) — with the profile of the image along
      it in its own window.  The **spectrum cut** of the line's window is marked on
      both by an **"x" in the colour of its cursor** (blue; *Multiple spectrum cuts*:
      one per cut, each in its cut's colour) where that spectrum was measured (its tip
      position projected on the line, as *Show the measured points*), on the curve of
      the profile at that distance: it follows the cursor as it is dragged, clicked
      or moved with the arrow keys, and the line as it is edited; none when the line
      cuts are off or without a spectrum cut, nor with *Show cursors* off (the line
      window's `cuts_moved` signal, `spectrum_cuts()`; `ProfileManager.set_cuts`).
      Edit ▸ Copy copies the crosses with the image; the line's window closed (the
      profile stays) or the image closed, they go;
    * a **grid spectroscopy**: a **dashed box** around its area (a square or a
      rectangle as the grid was set up, turned with the grid's frame), with the
      grid's name: drag its **edge** to move it, a **corner** to resize it (the
      opposite corner stays), the **round handle** at the middle of its top side to
      turn it (the status bar gives its size and angle); inside the box the mouse is
      the image's (zoom, profiles...).
    A right click on a cross or a box: remove it (a box: also *Back to where the grid
    was measured*; with several marks: remove all those of the image).  A right click
    on a box or on a line: **Show the measured points** — a cyan dot where each
    spectrum was measured (a grid: each point of its frame, those never measured —
    a grid stopped early — left out; a line: its tip positions along it, or evenly
    spaced); the dots follow the box or the line when it is moved, resized or
    turned.  The **Delete**
    key on the image window removes the localization under the mouse, else the one
    drawn or clicked last (a line: its profile, whose window closes).  Crosses and
    boxes leave the image when their window closes (a line's profile stays: it is a
    profile of the image); localizing the same window on the same image again puts
    them back in place.  **Edit ▸ Copy** (and Copy With Scale, Copy Enhanced
    Metafile, Copy Enhanced Metafile With Scale) copies the marks with the image —
    the crosses, lines and boxes (and the measured points shown) alone: not the
    names of the files, nor the handles of the boxes and lines.
    Places come from the files: Nanonis `.dat` (`X (m)`, `Y (m)`), `.3ds` (the tip
    positions of every point, the grid frame), `.sxm` (`SCAN_OFFSET`,
    `SCAN_RANGE`, `SCAN_ANGLE`); WSxM images and `.gsi` grids / lines (`X / Y
    Offset`, `Angle`; images converted from Nanonis: the `SCAN_OFFSET` of the
    Nanonis header kept in their comments), `.curves` (curves measured on their
    image), `.cur` curves with an `Acquisition point` (from the centre of the scan
    frame they were measured in — the file does not say where that frame was, so the
    cross is placed from the centre of the image chosen: choose the image of that
    scan); Createc `.dat` (`OffsetX[nm]`, `OffsetY[nm]`, `Rotation`), `.VERT` (the
    tip position) and `.specgrid` (its grid in the scan image).  Createc's scan offset
    is the middle of the image's **top** edge and its Y grows **down** the image (from
    the spectra taken on aborted images: on their scanned top lines); spectra and
    lines (`*.L####.VERT`) land on the image they were measured on.  Scan angles are
    compared counter-clockwise: Nanonis and WSxM angles are clockwise (checked on a
    line spectroscopy), Createc's `Rotation` turns its own axes (Y down), i.e.
    clockwise as shown (not checked: no example had a turned scan and a spectrum of
    another frame — the marks of spectra and grids on the scan they were taken in do
    not depend on it).
    WSxM curves converted from Nanonis keep no position: open the Nanonis files.
  * **Forward and backward sweeps** (all formats): when a sweep goes back and
    forth (e.g. Createc grids and spectra, 1 V → −1 V → 1 V) the program
    splits it into forward and backward channels on one monotonic sweep axis;
    Nanonis `[bwd]` channels are paired with their forward channel.  Grid and
    line windows then have a *Sweep* box: forward, backward or the average of
    both (shown in the processing bar).  A backward sweep measured with other
    points (Createc fast return: 89 instead of 493 points) is interpolated on
    the forward values; the Info tab says so.
  * Line spectroscopy (Createc `*.L####.VERT` series, Nanonis line `.3ds`):
    map of the signal against the distance along the line and the bias, e.g.
    dI/dV(r, V) (the lock-in channel is shown first).  **Every data point is a square
    on screen**: the map's proportions are its numbers of points (80 spectra of 400
    bias points: 1 wide, 5 high), at any window size; Image tool bar ▸
    *Redimension* gives it other proportions (e.g. 400 × 400: a square; *Keep
    aspect ratio: Disabled* to choose both numbers).  Linecuts: the spectrum
    at the selected position and the profile along the line at the selected
    bias; move them by dragging the blue/red cursors, clicking the map or with
    the arrow keys, and average neighbouring spectra / bias points; *Show
    cursors* hides or shows the draggable lines.  With the line drawn on an image
    (*Localize acquisition*), the spectrum cut is crossed on it and on the profile
    along it, following the cursor (see *Localize acquisition*).  **Line cuts** (as in gate
    windows): *Off*, *Spectrum cut*, *Profile cut*, *Both*, *Multiple spectrum
    cuts*, *Multiple profile cuts* or *Multiple (both)* — several cuts drawn
    together in a graph, each in its own colour (its line and averaging band on
    the map, its curve), named in the graph's legend (e.g. "Distance = 2 nm"), two
    at first: **right-click the map** to add one there (one per spectrum or bias
    point at most), **right-click a cut** to remove it; a cut moves only once
    chosen — click its line (drawn solid and thicker), then drag it or use the
    arrow keys; the others stay put (as in gate windows); Edit ▸ Copy gives a
    column each.  **Both graphs stay in
    every mode** (the same layout): a kind of cut not chosen leaves its graph
    empty.  The mode and the cuts are kept with the window and sessions (also in
    QPI cut windows).  **Create window** in the lower
    left corner of each cut's graph, beside the grid lines button (as it, shown
    while the mouse is over the graph and left out of copies): a curve window
    with that curve as plotted (its averaging, curve processing, normalisation)
    — the same in gate windows, QPI cut windows and in the spectrum of grid and
    QPI windows.  Options:
    forward / backward / average sweep, normalisation of each spectrum,
    numerical dI/dV from the current.  The *Waterfall* tab shows all spectra
    shifted vertically.  Right-click a plot ▸ *Export* saves a cut as CSV.
    **Image tools on the map** (Image tool bar, after a click on the map):
    * **Global plane, Smooth, Flatten, Equalize** process the map as shown (the
      processing bar says "map …"); **the cuts and the waterfall show the processed
      map** (they are its rows and columns).  Global plane and Smooth (and Create
      window) open a new line window with it; Undo (Ctrl+Z) takes back the last
      step, of the map or of the spectra.
    * **Zoom**: drag an area on the map: its spectra and sweep points, as
      displayed (processing applied), in a new line window "… (zoom)" — the
      distances along the line and the bias keep their values.
    * **Rotate +90° / −90°** (a quarter turn only; 180° and *by an angle* are off
      for lines): a new window "… (rotated +90°)" with the **axes swapped** — the
      bias along X and the distance along Y, both increasing to the right and
      upwards —; the cursors turn with them, the **cuts swap places** (the profile
      on top), and the arrow keys move along the map's X and Y.  Rotating that
      window again swaps them back.
    * **Redimension**: the map on other numbers of rows and columns, i.e. other
      numbers of spectra and bias points over the same ranges (interpolated when
      more, averaged when fewer), in a new line window.
    * **Recalibrate**: new values (× factor + offset, other units) of the map's X
      and Y axes (the distance along the line and the bias, or the other way round
      when swapped) and of the signal shown (Z), in a new line window "…
      (recalibrated)"; a negative factor of the distance takes the spectra in the
      other order.
    * **2D FFT**: the 2D FFT filter window of the map as shown (k along the line in
      1/Å or 1/nm, along the bias in 1/V); its filtered image opens as an image
      with the map's axes.
    * **Profile**: lines clicked on the map as shown, each one's profile in a new
      window, following the map (signal, normalisation, processing).  A
      horizontal line (Shift) gives the signal along the line at that bias, a
      vertical one the spectrum at that place — each against its own quantity
      (distance, bias) —; an oblique line is against the distance in pixels (the
      axes are in other units).  The lines are edited as on images.
    * **Palette setting**, Colour Bar, Reverse and the scale bar as on images.
  * The **Info** tab shows the main parameters, the channels and the full file header.
* **File ▸ Settings...** (saved between sessions) —
  three tabs:
  * *General*: **Ask before discarding modified files** (closing a window whose
    data were processed — plane, normalisation, average of sweeps... — or
    quitting asks first); **Language** (user's wish: English — the default —,
    Español, 简体中文, Français, Deutsch, Suomi, हिन्दी, Português (Brasil), 日本語,
    한국어, Čeština, Italiano, Русский, Polski, العربية, Қазақша, తెలుగు, Tiếng
    Việt, Nederlands, Українська, Ελληνικά, ไทย, Română, Svenska, Magyar;
    `yispm/gui/language.py`; Chinese, Japanese, Korean, Hindi, Arabic, Telugu and
    Thai write the accelerator after the name, "ファイル(&F)"; Hindi, Kazakh,
    Telugu, Vietnamese, Greek, Thai and Romanian have no Qt translation of their
    own, so Qt's standard buttons stay in English there; Arabic lays the windows out from right to left
    — `QApplication.setLayoutDirection` — but keeps pyqtgraph's views and graph
    items left to right, `language._plots_left_to_right`, so that x grows to the
    right and the y axis stays left of its graph): the GUI only —
    menus, buttons, labels, window titles (a tool's name before " — "), tabs, group
    boxes, the hints of empty fields, the welcome window and the watermark, and Qt's
    standard buttons and dialogs (its `qtbase_*.qm` translations) — at once, in the
    open windows too.  The texts are translated as the windows show them (a filter
    on the application, installed only for another language than English: widgets
    as they are polished or shown, actions as they are added or changed), looked up
    in `yispm/gui/translations/<code>.py` (`TEXTS`: English without its "&" and a
    trailing "..."/":" -> translation; ~1400 texts each); each object keeps its
    English (`language.source_text`), read by the code that needs it — the tool bar
    layouts saved (`toolbar_editor.tool_key`), the manual's menu paths
    (`manual.window.menu_actions`), the menu search (English names found too).  The
    user manual follows in Spanish and Simplified Chinese
    (`yispm/gui/manual/translation.py`, the pages in
    `yispm/gui/manual/translations/<code>/`: each page translated with the
    fingerprint of the English it was translated from — a page whose English
    changed since is shown in English, and the tests list it to translate again;
    the menu items it names follow the GUI's tables).  Not translated: tooltips and
    status-bar descriptions (in the manual's reference pages they are), drop-down
    lists and tables (the program reads their texts), the data (file, window and
    channel names, units, values), the names and symbols of science (BCS, dI/dV,
    FFT, QPI…) and the About box's licence text.  A new text of the GUI: add it to
    every table (else it stays in English); **Default extension for browser** (its File Type);
    **Filters for thumbnails** (Plane, Flatten, Equalize, Derivative, Reverse
    ticked in the browser); **Curves of the previews** (the colours of the spectra
    in the browser's previews: the curve — forward sweep — blue and the second curve —
    backward sweep — orange at first; *Default colors* goes back to them).
  * *Image & Movie*: **Interpolation** of maps on screen and in copies/pictures
    (*None*: sharp data points; *Linear* (default); *Spline*: cubic).  A map drawn
    smaller than its data (e.g. 2048 points in 460 screen pixels) is averaged down to
    the screen's pixels whatever the interpolation — each pixel the mean colour of the
    points it covers —, so a fine atomic lattice shows no false stripes (moiré);
    **Show scalebar by default**; **Palette folder** (the one folder all the colour
    maps come from — `.lut` palettes of WSxM or of this program; *Browse...*, *Default*:
    the program's `palettes/` folder; the same as Palette Settings ▸ Selected Folder)
    and **Default palette** (the colour map of new windows: a palette of that folder;
    Default unless another one is chosen);
    **Relative Z value** with **Auto Z-Scale**: images shown
    relative to their minimum (default), centre or maximum — *Auto*: topography
    only, *Always*, *Never* (the processing bar says "relative Z (minimum = 0)";
    copies and data files are as shown, with a "Z values: relative" header line,
    while SPM processed data keep the measured values); **Palette range** of grid
    maps (*Fit to frame*: each bias its own range (default); *Fit to movie*: one
    range for every bias, the contrast then stays when the bias changes);
    **Action when opening Multiple Image files** (one window with a channel box
    (default), one window per image, or ask).
  * The *Profile Settings* tab acts on Profile and Multiple profile (see above),
    except the measuring cross; flooding, extracting frames and rotation are kept for
    those tools, which do not exist yet.
* **Edit menu** — acts on the plot clicked last in the active
  window (e.g. the map or the spectrum of a grid window):
  * *Copy* (Ctrl+C): images/maps → only the 2D map, with the current colours,
    contrast and interpolation (≥ 1024 px; with *Interpolation: None* every
    data point is a sharp block of pixels);
    graphs → the graph as a picture **and its plotted numbers**:
    Ctrl+V in a **spreadsheet** gives the X-Y
    columns, Ctrl+V in a **presentation, a text** and other programs without tables
    gives the picture.  The numbers travel as a BIFF8 workbook ("Biff8"
    clipboard format), not as text — a presentation program pastes text rather than a
    picture whenever the clipboard holds text — so plain-text editors get
    nothing: use *Copy Data Matrix* for them.  Up to 65536 rows × 256
    columns (Windows only).
  * *Copy With Scale*: the plot as displayed, with axes and colour bar (2× screen
    resolution; lines, fonts and legend enlarged alike), as a picture only.
  * *Copy Enhanced Metafile*: **vector graphics** — a Windows metafile (EMF) for
    presentation, text and drawing programs (Ungroup: shapes and text to edit);
    on other systems SVG.  (On Windows the EMF alone: given an SVG too, a presentation
    program pastes that and draws the plot area black.)  Images/maps → only the 2D map (no axes, no colour bar)
    at its on-screen size: the map itself a picture inside (its data pixels,
    interpolated as shown), **its scale bar vector graphics** (a line, five ticks,
    its length as text); graphs → the graph: axes, numbers, labels, curves,
    legend all vector graphics, each drawn once.
  * *Copy Enhanced Metafile With Scale*: the plot as displayed — axes, numbers,
    labels, colour bar, scale bar — as vector graphics (EMF; elsewhere SVG); a map stays
    a picture inside (as shown: colours, contrast, interpolation).  For a graph,
    the same as Copy Enhanced Metafile.
  * *Copy Data Matrix*: the numbers as tab-separated text (pastes into
    spreadsheets and text editors): the displayed map as a matrix, or x + y
    columns for curves.  Values are in a readable unit (nm, pA...) given in the status bar.
  * *Copy Scale Bar* (images, grid and line-spectroscopy maps): the colour
    bar alone as an Enhanced Metafile — ticks, numbers and label are vector
    objects that can be edited, e.g. in a drawing or presentation program.
  * *Paste* (Ctrl+V): every copy also carries the whole window — the data
    and its display settings (channel, colour map, contrast, zoom, sweep
    value, line-spectroscopy options...).  *Paste* opens an identical window,
    also in **another running copy of the program**.  It is enabled when the
    clipboard holds such a window.
  * *Paste Profile* (Ctrl+Shift+V): the line of the profile copied (right click on a
    profile's line ▸ *Copy profile*) drawn on the active image, with its profile.
* **File ▸ Heuristic Open...** (Ctrl+Shift+O, the folder-with-bulb button
  next to Open) opens **any file** — raw binary data, ASCII
  matrices, XYZ tables, columns of curves — by describing how the data are
  stored.  The data then open in an ordinary window, with all the tools.
  * *File structure*: header size (bytes, or lines for text files), numbers
    of columns, rows and images, Image or Curve.  *Data type*: 8/16/32-bit
    integers, 32/64-bit floats or ASCII, Unsigned, Big endian, Invert X/Y (the
    first row of the file is the top of the image; Invert Y when it is the
    bottom).  *ASCII*: Matrix (one row per line), XYZ (x, y, z columns on a
    grid) or Raw (all numbers in reading order).  *Real amplitudes*: X/Y sizes
    and units; Z amplitude (unticked: raw values).  *Advanced*: bytes between
    images, Z conversion (*0 to Z amplitude*, or *value × Z
    amplitude*, e.g. 1 nm for a file in nm), signal name, decimal comma,
    first column = X for ASCII curves.
  * The **light bulbs** suggest the header, the size or the number of
    images from the file content; **Suggest all** guesses everything (text or
    binary, data type and byte order from the smoothness of the values,
    image width from the repetition of the rows, header = what precedes the
    data at the end of the file; *Fixed* keeps the header size).  This is done
    automatically when a file is chosen (box under the file name).  Guesses
    can be wrong: the **preview** follows every change, `<< 0 >>` browses the
    images, and the line below it shows the bytes used and what is left.
  * **Configurations**: save the layout of a format you open often under a
    name (disk button), use it again (folder button) or delete it (✕).
  * Also: right-click a file in the Data Browser ▸ *Heuristic Open...*; and
    File ▸ Open offers it when no reader recognises a file.
* **File ▸ Save As...** (Ctrl+Shift+S) saves the plot clicked last in the
  active window (like the Edit menu); the file type is chosen in the dialog
  (or by typing its extension):
  * **Pictures**: PNG, TIFF, JPEG — a second dialog sets the **resolution
    (dpi)**, shows the size in cm and pixels and, for maps, the content:
    *Map only* (no axes, no colour bar) or *As displayed, with axes and colour
    bar*.  The picture keeps its on-screen size in cm (96 pixels per inch on
    screen); at 300 dpi it has 300/96 times more pixels, with fonts and line
    widths enlarged alike, and the dpi is stored in the file.  Map only: every
    data point a sharp block of pixels.  JPEG: quality setting, empty points white.
    PNG and TIFF: *Transparent background* — the plot as displayed without the
    white around and behind it (on a coloured slide); kept for next time.
  * **Vector graphics**: SVG, PDF and (Windows) **EMF** — an Enhanced
    Metafile, the picture of Copy Enhanced Metafile as a file (user's wish) —
    (the same content choice for maps) at the on-screen size, e.g. for
    drawing and office programs.  Axes, ticks and labels are vector objects,
    the map an embedded picture.
  * **Data matrix with / without header** (maps; `.txt`, `.dat` or
    `.matrix`): the displayed map as a tab-separated matrix, first row = top
    of the picture, values with 9 significant digits in the unit of the colour
    bar (e.g. pm).  The header lines start with `#` (skipped by
    `numpy.loadtxt`...) and give the source file, channel, processing, size
    and value unit (the usual keys of ASCII data matrices).  Matrices with a header open again with
    File ▸ Open.
  * **Curve data with header** (graphs; `.dat` or `.txt`): `#` header lines, a
    line of column names with units, then the columns (as *Copy Data
    Matrix*).  **Curve data without header** (`.dat` or `.txt`): the same
    columns, the numbers alone — no `#` lines, no names (e.g. for other
    programs and scripts); the status bar says the columns and their units
    (e.g. "Bias calc (mV), LI Demod 1 X (pA)").  A name typed with the other
    extension keeps the choice of a header (without header, typed `.txt`:
    the text one).  Both also in File ▸ Batch Export.
  * **SPM processed data** (`.yidata`): the whole window in this program's
    format with **its processing applied to the data** (images: the whole
    processing history applied to every channel; line spectroscopy: the displayed signal — averaged
    directions, numerical dI/dV, normalisation — added as the first channel)
    plus its colours, contrast and settings.  The file header is kept and the
    processing is listed in the Info tab.  It opens with File ▸ Open, as the
    window you saved.  The program's own format, and the one to keep for your work.
  * **HDF5 / NeXus** (`.nxs`, `.h5`; user's wish): an option beside it, to share the processed data with other
    programs — MATLAB (`h5read`), Python (h5py, xarray), Origin (its HDF5 connector), Fiji, HDFView, NOMAD.  The window's
    data with its processing applied, in the NeXus layout (an `NXentry`, an `NXdata` group with `signal` / `axes`): every
    channel with its units on axes with their values — images [y, x] (the first row at the bottom), curves on their sweep,
    grids [y, x, sweep] with their topography, values per point and tip positions, lines and gate dependent STS maps
    [point, sweep] on their own axis (uneven gate voltages kept), movies [frame, y, x] —, fit uncertainties (σ(X)) as
    NeXus's `X_errors`, the file's header and the processing steps (`NXprocess`); not the window's look (colours,
    contrast, settings: SPM processed data only).  File ▸ Open reads them back exactly, and the NXdata of other programs'
    HDF5 / NeXus files; also in File ▸ Batch Export and the routines' *Save data* block (Format).  Layout:
    `docs/FILE_FORMATS.md`.
* **File ▸ Batch Export...** saves **every data window** of the workspace —
  images, curves, grids, line spectroscopies, gate maps, QPI windows, movies —
  at once, in one format, into one folder, instead of one Save As per window.
  Choose the **format** (the Save As types that at least one open window
  offers; the one chosen last at first) and the **folder** (*Browse...*; one
  that does not exist yet is made); for pictures the same options as Save As
  (maps: map only or as displayed; resolution; JPEG quality).  The list shows
  each window with its kind, its **part**, its **file name** — at first the
  window's, as Save As offers it — and where it will be saved.  The part:
  what Save As would save of the window — an image's map, a graph of curves;
  a window with a map and graphs (grid: Map / Spectrum; line spectroscopy and
  gate map: Map / Spectrum / Profile, the graphs it shows; QPI: Map /
  Dispersion / Spectrum) has a list to choose from, at first the part clicked
  last.  A format the part chosen is not offered in takes the window's first
  part that is (curve data of a grid: its spectrum; a data matrix: its map),
  the other parts greyed in its list; SPM processed data, HDF5 / NeXus and Movie save the
  whole window.  Double-click a name to change it
  before exporting (its extension is added), *Reset names* goes back to the
  windows' names, and the tick boxes (*Select all* / *Select none*) choose the
  windows exported.  Windows with no part offered in the format (a data matrix
  of curves, curve data of an image) are greyed and left out.  Two windows of the
  same name get "_2", "_3"…; a name typed that clashes with another window's,
  is no file name or would replace one of the measured files is shown in red
  and must be changed first (a default name that would: "_saved", as Save As).
  Files already in the folder are shown in orange; *Export* asks whether to
  replace them or keep them (those windows are then not exported).  Each
  window is saved as Save As would save that part of it (with its
  processing); a progress window can stop the export, and the files that
  could not be saved are listed at the end.
  * **File names with metadata** (*File names:* row, **Metadata fields...**,
    a window of its own): tick the information of each measurement to put in
    its file name — *Window name* (ticked at first), the setpoint's *Bias*,
    *Current*, *Tunnelling resistance*, *Conductance* (S and in G₀), the
    *Lock-in modulation* and *frequency*, the *Current amplifier gain*, the
    *Temperature* and *Magnetic field* (where the file records them), the
    *Date* and *Time*, the *Channel* shown, the *Scan size* and *Pixels*
    (images, grids), the *Sweep range* and *Sweep points* (curves, grids,
    lines), the *Tip position* (spectra), the *Comment* — and drag them (or
    *Up* / *Down*) into their order.  Each field shows an example from the
    first window and, when not all of them have it, in how many; a window
    without a field leaves it out of its name.  Options: the *separator*
    (underscore, hyphen, space), *labels before the values* (V1.1mV, I200nA,
    R5.5kOhm…, or just the values) and *plain characters only* (u for µ, Ohm
    for Ω).  A preview shows a whole name, e.g.
    `PS_Al(111)_241111_340mK_00049_V1.1mV_I200nA_R5.5kOhm.png`.  OK: the names
    of the list follow (the names typed stay as typed; *Reset names* makes
    them again); the choice is kept for the next exports.
* **Sessions** (`File ▸ Session`):
  * *Save...* asks for a name and saves **all data windows** — data, complete
    file header, display/processing settings (channel, colour map, contrast,
    Plane, zoom, sweep value, line-spectroscopy options...), position and size
    in the workspace and which window was active:

    ```
    Name.yisession            the session (JSON text: list of windows + preview picture)
    Name_files/
      01 scan.sxm.yidata      one per window: data + header + settings (exact)
      01 scan.sxm.json         the same header and settings, readable as text
      02 ...
      01 Data book 1.yibook    one per data book: its sheets, columns, values and formulas (JSON text)
    ```

    The data books are listed under `books` in the session's index (with their place, the sheet shown and whether one
    was the active window); a session without them (older versions) still opens, and an older version opens the
    windows of a session without its books.  A book loaded while one of its name is open takes a free name.

    The original files are not needed any more to reopen the session (the
    folder is about as large as the original files).  Saving again under the
    same name replaces the files of the previous save; other files placed in
    the folder are left alone.  Move/copy the `.yisession` file and its
    `_files` folder together.
  * *Load...* opens a `.yisession` file; if data windows are open it asks
    whether to close them first.  A damaged or missing window file is reported
    and the other windows are still opened.
  * `File ▸ Open` (and the Data Browser) also open a `.yisession` file, or a
    single `.yidata` file, which opens as one window with its settings.
  * **WSxM sessions** (`Name.wsxm` + folder `Name_files`, saved by WSxM's File ▸
    Session ▸ Save) open the same way — *Session ▸ Load*, `File ▸ Open`, or the
    Data Browser, which lists them (File Type *All Supported Files* or *Sessions*)
    with WSxM's own picture of its screen as their preview ("WSxM session: 15
    windows").  So WSxM users can bring their sessions over.  Every document of the
    session (images, curves... any file this program reads) opens where its window
    was in WSxM — normal, minimized or maximized; the windows are moved and scaled
    together into the workspace when WSxM's screen was larger — and each image gets
    what WSxM saved in its file about its window: its **palette** (a palette of the
    palette folder when the colours are the same, else one of its own, "Raw Data
    palette 1"...), its **scale bar** (shown or not, length, place, colour), the top
    view or **3D** with WSxM's 3D settings, its WSxM **title**, and the **processing**
    WSxM applied (the files are saved processed: shown as *Processed before: WSxM:
    converted → plane → smooth → zoom*).  Grid and line spectroscopies (WSxM's `.gsi`
    files) open in grid / line windows in their palette; curve windows show the curves
    WSxM showed (e.g. all 49 of "Curve from GS…") with WSxM's drawing settings — colours,
    each line's colour, style and width, the axes shown, zero markers, log scales — and
    WSxM's title and processing.  Missing files are listed ("Couldn't find
    the following files"), the other windows still open.  Not restored: which window
    was active (WSxM does not save it), WSxM's options saved with the session
    (interpolation, profile sizes) and linked profiles; a `.gsi` opens as this program's
    grid window (map, bias slider, spectrum).  *Session ▸
    Save* then saves it as this program's session, palettes included.  Checked on three
    sessions of WSxM 5.0 Develop 10.2 (`Real file examples/WSxM session files`: 15 images;
    Set 1 and Set 2: images, curves, grids and lines, minimized windows); see
    docs/FILE_FORMATS.md.

## Supported files

| Software | Data | Files |
|---|---|---|
| WSxM 4/5 | images, curves, lithography curves (image + curves), grid and line spectroscopy (spectroscopy imaging), ASCII matrix/XYZ exports, CITS *(experimental)*, **sessions** (all their windows) | `.top .stp .ch1… .cur .curves .gsi .txt .xyz .cits .wsxm` |
| WSxM legacy (Nanotec) | images, movies, CITS, I(V)/Z(V)/I(z)/F(z) curves | `.top .stp .stm .mot .cit .iv .zv .iz* .fz*` |
| Nanonis | scans, spectra (bias/Z spectroscopy, sweeper, history…), grid and line spectroscopy, spectrum files *(experimental)* | `.sxm .dat .3ds .nsp` |
| Createc STMAFM | images, vertical spectroscopy (single, along a line), grid spectroscopy, lateral manipulation, time spectroscopy, PLL sweeps | `.dat .vert .specgrid .lat .tspec .pllspec` |
| Park Systems (XEI / SmartScan) | AFM images (topography, amplitude, phase, error, lateral...), force curve maps *(experimental)* | `.tiff .tif .ps-ppt` |
| Bruker NanoScope | AFM images, all channels (Height, PeakForce QNM maps...), force curves *(experimental)* | `.spm .000 .001… .pfc` |
| Nanosurf (C3000 / easyScan 2 / FlexAFM control software; easyScan; Studio) | AFM images (all channels, forward/backward, 2nd scan), force spectroscopy (single curves, force maps with the image scanned with them), thermal tune; the older EZD files (the `.nid` layout, *experimental*), PLT text images *(experimental)*, Studio's HDF5 files — images, force curves and maps *(experimental)* | `.nid .ezd .plt .nhf` |
| Omicron SCALA | STM / AFM images (every channel, forward/backward), single point spectroscopy (curves at their places), grid spectroscopy (`.sf*` / `.sb*`, *experimental*) | `.par` (with its `.tf0`, `.tb0`, `.cs0`… files) |
| Omicron MATRIX | images (up and down, forward and backward; a stopped scan with its missing lines empty), curves (I(V), Z(V), Aux(V), I(t)…, there and back, at their places), grid spectroscopy measured during a scan (every pixel or every n-th, with the scan's image as topography; *spec only*) | `*.Z_mtrx`, `*.I_mtrx`, `*.I(V)_mtrx`… (with the experiment's `*_0001.mtrx`) |
| Omicron (Vernissage flat files) *(experimental)* | the same as MATRIX, exported one measurement per file: images, curves at their places, grid spectroscopy (with the image of the same scan) | `*.Z_flat`, `*.I(V)_flat`… |
| RHK Technology (R9 / XPMPro) | images (every channel, forward/backward), spectroscopy curves at their places, grid spectroscopy (CITS) with its image | `.sm4` |
| JPK Instruments (Bruker) | AFM and QI images (every channel, trace/retrace, calibrated units), force curves, force maps and QI data (on a common height axis) | `.jpk`, `.jpk-qi-image`, `.jpk-force`, `.jpk-force-map`, `.jpk-qi-data`, `.jpk-qi-series` |
| Asylum Research (Oxford Instruments) | AFM images (every channel, trace/retrace), force curves (approach / retract, force from the spring constant), force maps (every curve on a common Z axis, the maps made of them, the sensors' X, Y per point) | `.ibw` (Igor binary wave, version 5), `.ardf` |
| AFMWorkshop | force-distance curves (extend / retract, deflection T-B in V or force, at their places; the calibration in the info), force maps (a `.zip` archive of a map's curve files, placed by their positions on a common Z axis; *experimental*), images saved as text (*experimental*) | `.csv`, `.zip`, `.wsf` |
| Anfatec (SXM software) | STM / AFM / ncAFM / KPFM scans (every channel — topography, current, lock-in, amplitude, phase, frequency shift… —, forward/backward, from the parameter file), a spectrum per pixel (spectrograms, *experimental*), grid and line spectroscopy (one `_Matrix.dat` file per signal, with the scan's image as topography), single spectra — Δf(V), Δf(z), I(V), I(z), force curves… *(experimental)* | `.txt` (with its `.int` images), `*_Matrix.dat`, `.dat` |
| NumPy, MATLAB | arrays as data (user's wish): curves (1 axis, or a few columns), images (2 axes), stacks of maps (3 axes); complex: real and imaginary parts; MATLAB structures and cells opened (`s.field`, `c{1}`), numbers and texts alone as information | `.npy .npz .mat` (MATLAB 5 to 7.2: YiSPM's own reader of the level 5 layout) |
| Generic text data (any program) | numbers in columns, with or without a header (user's wish): curves — the first column their X when it goes one way (or there and back) or is named as one, names and units from the header (`Bias (mV)`, `Current [nA]`, or a line of units), tabs / semicolons / commas / spaces and a decimal comma found by themselves; a few long rows: a curve per row; a wide matrix of numbers alone: an image — listed in the program only by extension | `.dat .txt` (the files other readers recognise first) |
| HDF5 / NeXus (this program and others) | the files this program writes (File ▸ Save As ▸ HDF5 / NeXus: images, curves, grids, lines, gate maps, movies — read back as they were); the NXdata group of other programs' NeXus files: curves (1D), images (2D; a scan when both axes are lengths), grids (3D) | `.nxs .h5 .hdf5 .nx5` |
| Pictures (any program) | pictures as data (user's wish): grey → *Intensity*, colour → *Grey*, *Red*, *Green*, *Blue*; 16 bits kept; EXIF orientation applied; TIFFs of 32/64-bit numbers read exactly; animated GIF, multi-page TIFF → movie | `.png .jpg .jpeg .tif .tiff .bmp .webp .gif` |
| Less common formats *(experimental, listed only by extension in the program)* | images, high-speed AFM movies, XYZ points, volume data, force-curve maps, spectra | `.asd .afm .asc .bcr .bcrf .bii .img .txt .bin .spm .gsf .gwy .gxyzf .hdf .pxp .nao .xml .nstdat .001… .nc .sph .spp .hdr`(+`.dat`) `.1fl .tfr` |

Nanosurf files were checked on Nanosurf's own example files (in `Real file
examples/Nanosurf AFM data`): images open as in Nanosurf's scripts; a scan
stopped early shows only the lines it scanned; a force map opens as a grid
window (the map at a Z position, the force curve of the clicked point, the
image scanned with it under *Topography*), its curves placed in the
serpentine order Nanosurf measures them; a thermal tune opens as a curve
window with its resonance, Q factor and spring constant in the info.

Nanonis grid and line spectroscopy (`.3ds`): the whole header is kept with the data (saved with them, in sessions and
copies too) and shown in the Info tab: *General* gives the bias, setpoint, feedback, sweep start / end, settling and
integration times, Z-controller hold, backward sweep, lock-in (modulation, frequency, harmonic, phase) and current
amplifier gain; *File header* every entry — the general ones, then one group per module (Bias, Bias Spectroscopy,
Current, Lock-in, Z-Controller, Piezo Configuration, Scan, NanonisMain), numbers as numbers; *Per-point parameters*
the values recorded at each point (X, Y, Z, Z offset, settling time, final Z…) with their range.  Checked on 72 real
grids and lines; 3 older ones write no module settings (their setpoint: from the spectra, see Lock-in calibration).

The Omicron, RHK, JPK and Asylum Research readers were checked on example files from open-source projects and an
open dataset (in `Real file examples/Omicron SCALA`, `Omicron MATRIX`, `RHK SM4`, `JPK`, `Asylum Research`; their
sources and licences in each folder's `SOURCE.md`): forward and backward images overlay, zooms match their place
in the larger scans (SCALA, MATRIX), current images agree with the set point, spectra and grids sit inside their
image's frame.  Details in [FILE_FORMATS.md](FILE_FORMATS.md).

No example of a MATRIX grid spectroscopy or of a flat file was available: both follow the layout described by
open-source readers (`yispm/io/omicron/layout.py`: the values in the order measured — lines up from the bottom then down
from the top, each line forward then backward, each point's sweep there and back), checked on synthetic files, on a
real `*.I(V)_mtrx` file rewritten to hold a whole grid, and — flat files — on a real MATRIX image written again as a
flat file, which reads exactly as the MATRIX reader reads it.  The MATRIX reader takes a grid only when the scanner's
settings (points, lines, subgrid, retrace) give the file's count of values; a flat file whose axes do not give its count
is refused rather than guessed.

The AFMWorkshop readers (`yispm/io/afmworkshop/`) were checked on the four real force-distance curves and the example
map of the afmformats project (`Real file examples/AFMWorkshop`, see its `SOURCE.md`): the curve files of three software
versions (T-B deflection in V or force in nN; the retract stored from the turning point back is put on the extend's Z),
a map archive placed by the curves' positions (rows from the highest Y).  The light lever gain and force constant of
newer files go to the info as *Deflection sensitivity* and *Spring constant* for the nanomechanical tools, unless they
are the software's default 1 (not calibrated).  No `.wsf` image was available: that reader follows the format's
description and is marked experimental.

Asylum Research force maps (`.ardf`, `yispm/io/asylum/ardf.py`, reusing the `.ibw` reader's note parser and units) were
checked on a real 4 × 4 map (`Real file examples/Asylum Research/ForceMap001.ARDF`): every curve placed by the line and
point it states (the map was measured in snake order), the stored sensor positions showing line 0 at the bottom and the
points spanning the scan size from first to last, the height map equal to −ZSnsr at each curve's turning point.  The
Nanosurf Studio files (`.nhf`, `yispm/io/nanosurf/nhf.py`, h5py) follow the manufacturer's published readers and are
tested on synthetic files only (experimental); the older `.ezd` files go through the `.nid` reader's code
(`NanosurfEzdReader`).

The Anfatec readers (`yispm/io/anfatec/`, the program's own code) were written from the files themselves, Anfatec's
documentation and its example script (`DisplayIntFile.zip`), with the SXM viewer of Ex-libris (GitHub) as a reference,
and checked on Anfatec's example scans and on the test files of the Nanodrill project (`Real file examples/Anfatec`,
sources in its `SOURCE.md`).  The parameter file (`;ANFATEC Parameterfile`, cp1252) gives the frame (`xPixel`,
`yPixel`, `XScanRange` in `XPhysUnit`, `xCenter`, `Angle` counter-clockwise), the scan's settings (date
month/day/year, bias, set point, mode, lock-in, the dynamic mode's working frequency `dncFreq` — read as the resonance
frequency by the frequency shift deconvolution — and `Cantilever Q`) and one block per data file (`FileName`,
`Caption` with Fwd/Bwd, `Scale`, `PhysUnit`, `Offset`).  `.int` images are little-endian int32, value = raw × Scale +
Offset, **the first row the top one** and backward images stored as displayed (checked against the `.bmp` pictures the
program saves next to them: correlation 0.97 as stored, below 0.3 flipped).  A `_Matrix.dat` grid: line 1 `time dz
Bias` then each point's X, line 2 their units (`s nm mV`) then each point's Y (the scanner's, in the scan's unit), then
one line per sweep value; the points along the frame's X, the lines from the frame's top (checked: the grid's centre
is the frame's, its lines turn with the frame's angle); the grid's size in the caption (`X(U)-It_to_PC(100/100)`) and
from the points' places; the signal's unit is its image's.  Single spectra are read with the same columns (the swept
one — Bias, dz or time — as X; a line of units under the names if there is one; else s, nm, mV and units guessed from
the signals' names, said in the Info): marked *experimental* until checked on real files.

`Help ▸ Supported file formats` lists them in the program — one row per software (the readers' `vendor`), each
of its formats on a line of that row; the less common formats (`listed` False) only by their extensions under the
table.  Details,
unit conversions, what was checked on real files and **what still has to be
verified** are in [FILE_FORMATS.md](FILE_FORMATS.md).

## Project structure

```
README.md                   the program's description (GitHub's front page), citation, What's new
CHANGELOG.md                every change to the program, by version (Unreleased: those since the last release)
main.py                     start the GUI (python main.py [files to open ...]; Python 3.10 or newer)
requirements.txt            the libraries needed (pip install -r requirements.txt)
LICENSE                     the program's licence: GNU GPL v3 (Help ▸ License and Third-Party Notices)
CITATION.cff                citation metadata (GitHub's "Cite this repository")
build_exe.py, YiSPM.spec    build the program for the system it runs on (PyInstaller): YiSPM.exe on Windows;
                            YiSPM.app and its disk image (.dmg) in dist/ on macOS
packaging/macos/            the Mac application's icon (YiSPM.icns) and entitlements (entitlements.plist)
.gitignore                  what stays on each computer (caches, builds, example files of other programs, own settings)
.gitattributes              line endings: LF in the repository, the system's own when checked out; CHANGELOG.md merged
                            line by line
.editorconfig               the same text settings in every editor (UTF-8, 4 spaces, 120 characters)
.github/workflows/tests.yml the tests on Windows and macOS at every push (GitHub Actions)
.github/workflows/build-macos.yml   YiSPM.app for Apple silicon and Intel, attached to each release (GitHub Actions)
.claude/                    Claude Code: CLAUDE.md (its instructions), settings.json and hooks/changelog_check.py (the
                            changelog check); settings.local.json and changelog/ stay on each computer
tests/                      the tests (pytest; conftest.py: Qt off screen; test_repository.py: names, encodings, line
                            endings and settings that work on every system)
yispm/
  core/                     no GUI code: usable from scripts
    compat.py               what differs between the supported library versions (numpy.trapezoid / trapz)
    data.py                 data model: ImageData, SpectrumData, GridData, Channel, Axis
    databook.py             data books (Window ▸ Open Data Book): sheets, columns (roles, names, units, cells), cells
                            typed / pasted / copied, JSON text (.yibook), the columns plotted as curves (SI units),
                            curves marked to draw in panels (with_panels, panel_layout), the cells' look (merged cells,
                            borders, fill colours: SheetLook), sorting
    serialize.py            datasets <-> bytes (copy/paste between program windows, .yidata files)
    session.py              File ▸ Session: Name.yisession + Name_files/
    units.py                SI unit parsing/formatting ("500 nm" -> 5e-7 m)
  io/                       file readers
    registry.py             FileReader base class, format detection, load_file()
    wsxm/  nanonis/  createc/  park/  bruker/  nanosurf/   one module per file format (nanosurf: nid.py — .nid and
                                                          .ezd —, nhf.py — Studio HDF5 files)
    omicron/  rhk/  jpk/  asylum/                         (SCALA, MATRIX and flat files — scala.py, matrix.py, flat.py,
                                                          layout.py: the order measured, shared by MATRIX and flat;
                                                          SM4; JPK TIFF / force zips; Igor waves ibw.py and force
                                                          maps ardf.py)
    afmworkshop/                                          (force curves .csv and maps .zip — force.py; text images .wsf
                                                          — wsf.py)
    anfatec/                                              (SXM software: parameter file + .int images, _Matrix.dat
                                                          grids, single spectra — header.py, scan.py, spectra.py)
    general/                                              (arrays: .npy/.npz, .mat; pictures as data; generic
                                                          text data: numbers in columns in .dat / .txt files — also
                                                          read_table, a data book's Import)
    others/                                               (less common formats, experimental: see FILE_FORMATS.md)
    native.py               this program's files: .yidata, data matrices saved with a header
    nexus.py                HDF5 / NeXus files: written (File ▸ Save As ▸ HDF5 / NeXus, Batch Export, routines) and read
    heuristic.py            File ▸ Heuristic Open: any file from a described layout + the suggestions
    _tiff.py                minimal TIFF tag reader (Park files)
  processing/               no GUI code: plane, line flattening, derivative, equalize...
    profile.py              profiles along a line of an image (interpolated; influence radius)
    fourier2d.py            2D / 1D Fourier transform of images: windows, displays, filters, PSD, peaks
    fft_lattice.py          2D FFT ▸ Snap lattice: the lattice of the Bragg peaks chosen (peaks refined, reciprocal
                            basis fitted, real-space vectors, ideal kind or oblique, a site on the atoms)
    geometry.py             redimension, mirror, rotation and merge of images (+ bilinear sampling)
    shapes.py               Polygon zoom's shapes: circle, ellipse, rectangle, regular polygon, star — outline,
                            inside, the pixels taken, the values outside
    analysis.py             correlation, roughness, flooding (regions of an image), extremes of an area
    fitting.py              linear / polynomial least-squares fits: errors, statistics, ANOVA, bands, residuals
    nonlinear.py            nonlinear fits: the 21 basic functions, starting values, Levenberg–Marquardt, statistics
    custom_fit.py           functions written by the user: formulas checked and compiled (safe), automatic starting
                            values, data quantities, derived parameters, *.yifit files
    book_formulas.py        the formulas of a data book's columns (F(x)=, Set Column Values): checked as custom_fit's,
                            functions of whole columns (diff, shift, deriv, integ, mean…) and of rows (rowmean…),
                            computed again in the order they use each other, circles refused
    book_statistics.py      Statistics on Columns (a sheet of values) and on Rows (columns of formulas) of a data book
    book_histograms.py      a data book's histograms: round bins shared by the columns, counts, cumulative percentage,
                            normal curve, rug, stacked counts, population pyramid — curves saying how they are drawn
    gap.py                  superconducting gap models (BCS ... Maki), thermal / SIS / lock-in broadening, best fit
    kondo.py                Kondo resonance line shapes (Lorentzian, Fano, Frota, Zeeman split), Kondo temperatures
    peaks.py                baselines (constant, anchors, ALS, Shirley, polynomial without a range...), peaks and
                            dips found, integrated; the gap of a superconductor from its coherence peaks
    gate.py                 gate dependent STS: gate voltages from file names / headers, similar files, the map
                            of the spectra against bias and gate, formulas, derivatives along the gate
    qpi.py                  QPI: the dI/dV channel and bias of maps, stacks of maps / grids against the energy,
                            their Fourier transform (background, window, symmetrization...), line cuts
    gate_imaging.py         gate dependent imaging: images against the gate (one bias, every channel shared), the
                            order of acquisition and the sweeps of the gate, repeats, levelling, lattice directions
    force_deconvolution.py  ncAFM force from Δf(z): Sader–Jarvis, matrix method, small / large amplitude, forward model
    kpfm.py                 KPFM: the parabolas of Δf(V) curves (vectorised for grids), V_CPD with its error, flags
    drift.py                drift correction of stacks: alignment (cross-correlation + lattice phases), Bragg peaks,
                            Lawler–Fujita correction of the distortions
    lawler_fujita.py        Lawler–Fujita correction of an image: measured or ideal lattice, displacement field,
                            strain, transforms, the same correction for other channels / images
    gpa.py                  geometric phase analysis: lock-in (fixed or adaptive references), amplitude, phase, local
                            wave vector, commensurability, topological defects and Burgers vectors, the lattice's
                            displacement and strain, a moiré's twist angle and heterostrain, two modulations
                            compared, curves against the energy, the gap map of a grid
    spectral_maps.py        maps of the spectra of a grid: every spectrum fitted (continuation, binning), feature and
                            integral maps (peak, dip, value, mean, integral), setpoint-free ratio maps (Z, R), radial
                            average about centres and the vortex-core fit
    movie.py                movies: made of frames, frames removed, a frame alone, the average of frames
    grid.py                 grid spectroscopy: points of areas, zoom of a grid, a grid point on another image
    defects.py              scars along the scan lines (found, interpolated across), spots, Laplace filling of areas
    filters.py              nonlinear filters: median, conservative denoise, minimum, maximum, Kuwahara
    masks.py                masks: levels, Otsu's level, outliers, shapes, grow / shrink / fill / remove small, packed
    terraces.py             terraces between step edges, common polynomial background, step height (whole levels)
    grains.py               grains: marked by a level (Otsu), split by watershed, measured, filtered
    curvature.py            curvature of an image: quadric fit, principal curvatures, directions, centre, profiles
    graphs.py               graph tools: graph level, graph align (shift along X), find peaks (height, area, FWHM),
                            statistics of a curve (quantities, distributions, ACF, HHCF, PSDF)
    force_curves.py         force-distance models (van der Waals, electrostatic, Hertz, Sneddon, DMT, films)
    distortion.py           global distortions: drift, affine, perspective, polynomial, straighten, unrotate, displace
    mfm.py                  magnetic force microscopy: force gradient, lift height, tilt, stray fields, tip transfer
                            function, magnetic / non-magnetic separation, domain statistics
    contours.py             iso-contours: contour lines (marching squares), level crossings, iso-surfaces
    heterostructure.py      vdW heterostructures edges: AFM frames and their placement on an optical picture (point
                            pairs, automatic alignment and calibration by masked cross-correlation of edges), regions of materials
                            (AFM channels, L*a*b* colours), metal contacts, outlines (marching squares,
                            Douglas–Peucker)
    synthesis.py            synthetic images: plane waves (periodic if wanted), lattices of Gaussian atoms (domain
                            wall, periodic modulation, vacancies, site weights, shift), steps, islands and bumps, tilt
                            and noise
    lattices.py             the kinds of 2D lattices and materials (a lattice and its weighted sites): the program's
                            presets, the user's own as dicts / JSON
    moire.py                moiré lattices: layers (twist, strains, shift), Bragg shells with structure factors, the
                            moiré lattice and period, the stacking (registry), images, commensurate supercells
    nanomechanics.py        force curves: conversion, contact point, contact models (Hertz… DMT, JKR), Oliver–Pharr,
                            adhesion and unbinding, WLC / FJC, dynamic force spectroscopy, energies, Ting, relaxation,
                            creep, microrheology, thermal / Sader calibration, force volume maps
  gui/
    app.py                  QApplication start-up: the main window, then the welcome window
    launch.py               files from outside: the command line (Open with), dropped on the window, the Finder's
                            (macOS); one program for all (a new copy hands its files to the one running)
    feedback.py             Help ▸ Feedback and Bug Reports: suggestions, questions and bug reports to the author (an
                            email ready to write, with the version and system details); the invitation shown in
                            Help ▸ About, the welcome window and the message of files that could not be opened
    welcome.py              the welcome window (citation request; I accept opens the program, I decline closes it)
    language.py             File ▸ Settings ▸ Language: the GUI in English, Spanish, Simplified Chinese, French,
                            German — texts translated as shown, the English kept (source_text)
    translations/           the tables of the languages: es, zh_CN, fr, de, fi, hi, pt_BR, ja, ko (.py; English ->
                            translation)
    watermark.py            the workspace (QMdiArea) with the citation watermark at its bottom left, black or white
                            as the background's colour (or picture) asks
    grid_workspace.py       View ▸ Grid Workspace: the grid of panels (GridLayout: sizes, panels spanning cells, split,
                            merge, remove, rows and columns, JSON), the windows fixed in their panels (title bars dragged
                            to another, stacks with tabs), Edit (the grid drawn over the workspace, its tools), each
                            window's data plot alone (Show only the data plots: fitted, moved, masked)
    window_icon.py          the program's logo on the main window only: the dialogs without an icon (Windows)
    routine_blocks.py       Programming interface: the blocks (the program's tools with typed inputs, outputs, settings)
    routine_engine.py       Programming interface: routines (blocks, wires, checks, .yiroutine files), runs on files
    routine_editor.py       Programming interface ▸ Routine editor: the diagram (drag, wire, settings), the
                            diagrams of loops and subroutines, the front panel, Run
    routine_logic.py        Programming interface: decisions, numbers, texts, formulas (read, never run), lists,
                            loops, subroutines, front panel, information, probes
    routine_tools.py        Programming interface: further tools of the Process and Advanced process menus
    routine_fits.py         Programming interface: the fits (nonlinear, force-distance, custom, gap, Kondo) with
                            starting values and fixed parameters typed
    main_window.py          menus, tool bar, MDI workspace, loading
    image_browser.py        Data Browser
    folder_model.py         the browser's folder tree (drives, folders read in background threads)
    spin_field.py           compact number fields with small arrows outside the field (Windows 11 style)
    wsxm_session.py         WSxM sessions (*.wsxm) opened as windows: placement, palette, scale bar, 3D
    preview.py              preview tiles + background thumbnail jobs
    thumbnails.py           draws one thumbnail (image, map or curve)
    line_window.py          line spectroscopy: map + linecuts + waterfall; image tools on the map (processing, axes
                            swapped, new lines made of it: zoom, redimension, recalibrate)
    data_windows.py         image / spectrum / grid viewers (+ what Edit ▸ Copy takes from them)
    data_book.py            Window ▸ Open Data Book: the window of a data book (sheets as tabs, the table with Long
                            Name / Units / Comments / F(x)=, keys, menus, Set Column Values, Column Properties, Choose
                            Columns to Plot, Stack); the looks of its plots (plot_state: Double-Y, waterfalls, panels,
                            histograms)
    panels_window.py        a window of curves in panels (rows × columns, stacked with a shared X axis), copied and
                            saved as one figure (pictures, SVG, PDF, EMF)
    clipboard.py            Edit ▸ Copy...: pictures, SVG, data tables (+ rendering at high resolution)
    export.py               File ▸ Save As...: PNG/TIFF/JPEG (dpi), SVG, PDF, EMF, data files, SPM processed data,
                            HDF5 / NeXus
    batch_export.py         File ▸ Batch Export...: every data window in one format (its part), names editable
    name_fields.py          the metadata fields of exported file names (setpoint, lock-in, date...) + their window
    text_generator.py       Text generator: a text of a window's metadata (fields in order, labels) + its window
    nanomech_tools.py       Advanced process ▸ Nanomechanical analysis: the windows of its twelve tools
    isosurface_dialog.py    Spectroscopic maps ▸ Iso-surface (3D): marching tetrahedra, own shaded renderer
    video.py                File ▸ Export Video: GIF and AVI writers, MP4 by Qt Multimedia
    theme.py                View ▸ Theme: Auto / Light / Dark / Light / Dark Schedule / Custom design, the style sheets
                            adapted to the scheme
    graph_colours.py        View ▸ Theme ▸ Graph Colours: the program's colours of graphs and maps (light / dark
                            sets), dark with the dark theme, copies light; every view taken in as shown, the
                            program's black marks (ink), the window
    custom_design.py        View ▸ Theme ▸ Custom design: every part's colour (palettes; the tool bars a style sheet
                            of colours only — the program's own style and sizes kept), designs to start
                            from (PRESET_GROUPS: classic, soft and pastel, bold and dark, countries), the
                            workspace's colour or picture (and the colour behind its watermark), its dialog
    heuristic_dialog.py     File ▸ Heuristic Open... window
    emf.py                  Windows: vector copy as Enhanced Metafile (Qt SVG -> GDI)
    biff.py                 Copy of a graph: its numbers as a BIFF8 workbook (pasted by spreadsheets)
    representation.py       File ▸ Settings (options + dialog)
    image_tools.py          windows / mouse tools of the image tools (Derivative advanced, Local plane areas,
                            Zoom areas, Profile lines, Flatten filter, Equalize with its height distribution
                            chart, Polynomial Fit (order and previews), Z scale control)
    fft_window.py           Image tool bar ▸ 2D FFT: the 2D FFT filter window (filter, measure, PSD, Snap lattice)
    lattice.py              Process ▸ Lattice: lattices over an image (geometry, drawing, handles, Bragg rows) + its
                            window
    psd_window.py           its Power Spectral Density window (log-log graph, numbers, linear fit)
    profiles.py             profile lines once drawn: dragged, right-click menu (points, influence radius, copy /
                            paste, rotate, flip, XYZ); their windows follow
    image_transforms.py     Redimension, Merge, Mirror, Rotate, Recalibrate of images (windows + new datasets)
    centred_zoom.py         Process ▸ Centred Zoom: the area typed (size, centre, sides), its pixels, its window
    shape_zoom.py           Process ▸ Polygon Zoom: the shape's window (numbers, drawing, drag and resize)
    movie.py                movie window (play, slider, frames), Create movie from images, Remove Movie Frames
    grid_tools.py           expanded mode of a grid window (maps at several sweep values, the topography, the spectrum)
    analysis_tools.py       Remove Lines, Correlation, Roughness Analysis, Flooding windows; Image to curve
    colour_bar.py           the colour bar of maps (numbered ends, contrast arrows; also in the Z scale
                            control) + the look and labels of every axis
    curve_tools.py          curve derivative settings, curve selection window, Merge curves, Zoom,
                            Measure, Measure two points, 1D Fourier transform, Recalibrate, Redimension,
                            Average line, Extract line, Curve to image
    fit_tools.py            Advanced process ▸ Fitting: Linear / Polynomial fit window (range bands on the graph)
    nlfit_dialog.py         Advanced process ▸ Fitting ▸ Nonlinear curve fit window (functions, parameters, bounds)
    custom_fit_dialog.py    Advanced process ▸ Fitting ▸ Custom defined fit window (formula, parameter definition,
                            derived parameters, your functions kept)
    formula_view.py         the formula of a fit as printed (LaTeX math typeset by Matplotlib's mathtext)
    math_text.py            LaTeX math between $ signs in the texts of graphs and maps, drawn as rich text (axis
                            titles, legends, plot titles through pyqtgraph; texts, labels, lists)
    synthesis_dialog.py     Advanced process ▸ Miscellaneous ▸ Synthetic image: the models, the image and its Fourier
                            transform
    moire_tools.py          Synthetic image ▸ Moiré lattice: the layers panel, Commensurate angles (graph, table),
                            Twist series, the materials library and its window, the layers in colour
    gap_dialog.py           Advanced process ▸ Superconducting gap fit window (models, broadenings, best fit, maps)
    gap_batch.py            Advanced process ▸ Superconducting gap ▸ Multiple curve fit (several curves, one sequence)
    kondo_dialog.py         Advanced process ▸ Kondo resonance ▸ Kondo fit window (line shapes, broadenings, best fit)
    spectroscopy_fit.py     what the gap and Kondo fit windows share (best fit, the cursor followed, physics page)
    peak_analyzer.py        Advanced process ▸ Peaks/dips and baseline: the Peak Analyzer wizard
    gate_dialog.py          Advanced process ▸ Gate dependent STS analysis: the files and their gate voltages
    gate_window.py          the gate window (a line window against gate): cuts, gate recalibration (formula,
                            carrier density), second gate axis, X/Y axis swap
    map_tools.py            Image tool bar ▸ Data readout and Measure data, on any map
    gate_imaging_dialog.py  Advanced process ▸ Gate dependent imaging analysis: the maps, their gate voltages,
                            biases, order and sweeps of the gate
    gate_imaging_window.py  the gate imaging window (a QPI window against the gate): the lattice directions of its cut
    qpi_dialog.py           Advanced process ▸ QPI data analysis: the maps (windows, files) or a grid and their
                            biases; the settings of the Fourier transform
    force_dialog.py         Advanced process ▸ Frequency shift deconvolution panel (methods, cantilever, check)
    kpfm_dialog.py          Advanced process ▸ KPFM analysis panel (curves, files, line, grid: V_CPD map, line cut)
    qpi_window.py           the QPI window (a grid window against the energy, real or q-space): line cut,
                            dispersion, 3D view, Open cut (a dispersion window), drift correction, Fourier transform
    stack3d.py              the 3D view of a QPI window: the maps stacked in perspective, the cut as a sheet
    stack3d_window.py       the 3D view of a QPI / gate imaging window in a window of its own (Create window)
    browser_follow.py       the data browser's selection followed by QPI data analysis / Gate dependent imaging
    drift_dialog.py         QPI window ▸ Drift correction: reference, alignment, Bragg peaks, σ, previews
    lawler_fujita_dialog.py Advanced process ▸ Lawler–Fujita correction window: peaks, σ, lattice, pictures,
                            displacement field, Create window, other windows
    gpa_dialog.py           Advanced process ▸ Geometric phase analysis: the window of an image or a stack (peaks,
                            σ, maps, defects, histogram, comparison, against the energy) and the gap map window
    spectral_maps_dialog.py Advanced process ▸ Spectroscopic maps: Fit every spectrum of a grid, Feature and integral
                            maps, Setpoint-free ratio maps (Z, R), Radial average and circle cut
    curve_style.py          Curve drawn settings (look of graphs of curves)
    image_style.py          Image drawn settings (the axes of maps: titles, ticks, log10 scales, widths)
    correction_tools.py     Remove Scars, Nonlinear Filters, Mask Editor windows; pictures with masks / regions
    surface_analysis.py     Terraces & Step Height and Grain Analysis windows
    localize.py             Localize acquisition: the image chosen, crosses, the box of a grid, Delete
    surface3d.py            3D view of images: settings, software renderer, 3D settings window, STL export
    scale_bar.py            the scale bar on images (Show / Edit Scale Bar)
    icons.py                icons drawn in code (preview-size buttons)
    metadata_view.py        "Info" tab
    colormaps.py            colour maps: the palettes of the palette folder (+ edited ones)
    palettes.py             palettes of control points; *.lut files of WSxM and of this program, Createc *.pal,
                            Nanonis *.cpal;
                            palettes made of colours (control points evenly spaced or where the colours bend)
    palette_dialog.py       Process ▸ Palette Settings (curve editor, palette list, merge)
    palette_generator.py    Advanced process ▸ Miscellaneous ▸ Color palette generator: palettes from a picture or from
                            Matplotlib
    heterostructure_dialog.py  Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges: the AFM images, the
                            optical picture (calibration, placement of the frames, contacts), the materials found
    heterostructure_window.py  its outlines (materials, line styles, legend, the layer drawn and edited on a map, the
                            editor) and the window of its result (the picture in natural colours with the outlines)
    manual/                 Help ▸ User manual: window.py (index, search, page; the menu and tool bar lists made from
                            the running program), markup.py (pages and their markup), content.py (the chapters'
                            order), ch_*.py / adv_*.py (the chapters), figures.py (example pictures made with
                            processing/)
palettes/                   the default palette folder: the program's colour maps as *.lut files (this program's format)
docs/                       the documentation
  DEVELOPER_GUIDE.md        this file
  images/                   the screenshots of the README
  FILE_FORMATS.md           format notes, assumptions, open questions
  THIRD_PARTY_NOTICES.md    the open-source software used and its licences (Help ▸ License and Third-Party Notices)
  licenses/                 their full licence texts
```

The measurement files that some tests read (`Real file examples/`) stay on each author's computer, not in the
repository: those tests skip without them (see *Working together on Windows and macOS*).

### Design rules (please keep them)

1. **Readers return vendor-independent objects** (`core/data.py`).  The GUI
   and analysis code never look at vendor-specific details.
2. **SI units everywhere** (m, V, A, Hz…), converted by the reader.
   Unknown units are marked `a.u.`; conversions are recorded in `Channel.meta`.
3. **Image orientation**: `data[0, 0]` is the top-left pixel as displayed;
   backward scans are already mirrored.  Grids are `[y, x, sweep]`.
4. **Raw header kept**: `dataset.metadata` holds the complete file header,
   `dataset.info` a few standard values (bias, set point, date…).
5. `core/` and `io/` must not import Qt, so they stay usable in scripts.

## Licence, authorship and third-party software

* **YiSPM** is the work of Haojie Guo (Copyright © 2026 Haojie Guo), released as free and open-source software
  under the [GNU General Public License](../LICENSE) as published by the Free Software Foundation, either version 3
  of the License, or (at your option) any later version (SPDX: `GPL-3.0-or-later`).  Anyone may run it for any
  purpose (commercial or not), study it, modify it, and share copies of it, modified or not.  Whoever distributes
  it, or a work based on it:
  * must distribute it under the same licence, with its complete source code (or a written offer of it) — modified
    versions can not be made closed source (GPL §4–§6);
  * must keep the copyright and licence notices intact: the [LICENSE](../LICENSE) file, the notice at the top of
    each source file, and the notices of *Help ▸ About* (GPL §4, §5 d);
  * must mark modified versions as changed, with the date (GPL §5 a).
* **Authorship.** The copyright notice naming the author stays in every copy, and every modified version keeps
  showing it in its About window.  The author asks that modified versions be distributed under another name, or be
  clearly identified as modified versions of YiSPM.  The code was written with an AI coding assistant under the
  author's direction; the ideas, design and logic are the author's (see
  [How YiSPM was made](../README.md#how-yispm-was-made)).
* **No warranty, no liability.** YiSPM is provided "as is", without warranty of any kind; to the extent permitted
  by law, the author is not liable for any damages arising from its use (GPL §15, §16).  Users are responsible for checking the data read, processed, fitted and saved by the program before
  relying on them, in particular in publications.  The data analysed and the results obtained belong to the user
  and may be published freely.
* **Citation.** If YiSPM contributes to published work, please cite it: see [Citing YiSPM](../README.md#citing-yispm).
* **Contributions.** Contributions (for example pull requests) are welcome; unless stated otherwise they are
  accepted under the same licence (GNU GPL v3 or later).
* **Third-party software** — Python, Qt for Python / PySide6 and Qt (LGPL v3), pyqtgraph, NumPy, SciPy, Matplotlib
  and their dependencies — is not part of YiSPM and stays under its own licences: see
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the texts in [licenses/](licenses).  The Qt libraries are
  used unmodified and loaded at run time; users may replace them, as the LGPL provides.
* **Trademarks.** Names of other programs, instruments and companies (WSxM, Nanonis, Createc, Park Systems, Bruker,
  Nanosurf, Omicron, RHK, JPK, Asylum Research, AFMWorkshop…) belong to their owners and only identify the file formats read;
  their formats are read by the author's own code.
* **Not in the public repository** (kept out by [`.gitignore`](../.gitignore)): `Real file examples/` (the
  measurement files some tests read: files of the authors and of open-source projects and datasets, under their own
  licences) and documents of third parties kept in the project folder.  The program does not need any of them to run.

## Working together on Windows and macOS

YiSPM is developed by its authors on their own computers — on Windows and on macOS — who share their changes through
the GitHub repository.  Everything shared is in the repository; each computer keeps only what is its own.

**Setting up a computer.**  Clone the repository, then install the libraries and pytest — Windows:
`py -m pip install -r requirements.txt pytest`; macOS: in a virtual environment, as in *Running*, then
`pip install -r requirements.txt pytest`.  Git needs no setting of its own: `.gitattributes` decides the line endings.
The editor reads `.editorconfig` (UTF-8, 4 spaces, lines of 120 characters; VS Code: the *EditorConfig* extension).

**What is shared, what is not.**

* Shared: the program, `tests/`, `CHANGELOG.md`, the documentation, `build_exe.py`, `YiSPM.spec` and `packaging/`,
  `.github/` (the automatic tests and the Mac build), `.claude/CLAUDE.md`, `.claude/settings.json` and
  `.claude/hooks/` (Claude Code's instructions and the changelog check).
* Each computer's own (`.gitignore`): `Real file examples/` (the measurement files of other programs some tests read:
  too large, and not ours to publish — the tests that need them skip when they are missing),
  `.claude/settings.local.json` (one's own Claude Code settings), `.claude/changelog/` (the changelog check's copy of
  the program), virtual environments, caches, `.vscode/`, what the builds make (`YiSPM.exe`, `dist/` with `YiSPM.app`
  and its `.dmg`).

**Each change.**  Pull first.  Make the change with its tests, its line in `CHANGELOG.md` (under *Unreleased*: what
users will notice) and this guide's update; run the tests of what changed, then all of them; commit and push.  GitHub
then runs every test on Windows and on macOS (`.github/workflows/tests.yml`: the results in the repository's
*Actions* tab, a red cross next to a commit that broke something on one system).  Each failed test is shown on the
run's page as an annotation (where it failed and why: `tests/conftest.py`), for anyone to read without the run's log,
which only the repository's administrators can download.

**Keeping both systems working.**

* Paths with `pathlib`: never a `\` or `/` typed into a path, a drive letter or a folder of one computer — in the
  code, the tests or the settings.
* What differs between the systems goes through `yispm/gui/portable.py` (keys and their names, menus, fonts,
  dialogs, vector copies, folders).
* Text files are read and written with their encoding named (`encoding="utf-8"` for the program's own files; a
  format's own for instrument files): the systems' defaults differ (Windows: the local code page; macOS: UTF-8).
* Line endings: git stores text with LF and gives each system its own when checking out (`.gitattributes`); the
  palettes `*.lut` keep their CRLF byte for byte, as WSxM writes them; shell scripts (`.sh`) keep LF, batch files
  (`.bat`) CRLF.
* File names that both systems accept: macOS allows names that Windows refuses (`< > : " | ? *`, a final dot or
  space, CON, NUL…), and neither tells apart names that differ only by case.  `tests/test_repository.py` checks the
  names of every file shared, that Python files are UTF-8, that text is stored with LF, and that the shared Claude Code
  settings name no folder of one computer.
* Tests: `py -m pytest tests` on Windows, `python3 -m pytest tests` on macOS (half an hour for all of them: run the
  files of what changed first).  Qt draws off screen and the run ends with pytest's own exit status
  (`tests/conftest.py`).  A test's mouse moves all reach the plots: pyqtgraph's limit of 100 moves a second
  (`mouseRateLimit`) is off in the tests — its synthetic moves come microseconds apart, and on a quick computer (such
  as GitHub's) a whole drag was dropped and counted as a click.  A feature of one system is tested on it alone
  (`@unittest.skipUnless(sys.platform == "win32", ...)`); a test that needs `Real file examples/` skips without it.
* A test that passes on both systems (what the first run on a Mac taught):
  * the system's own behaviour, from the program rather than written out: `portable.delete_keys()` (⌫ on macOS),
    `portable.key_names("Ctrl+D")` (⌘+D), `portable.ADAPTED_TEXTS` (Copy Vector Graphics...), `user_data_folder()`;
  * files compared as files: `samefile()` or `resolve()` — macOS' temporary folder `/var/...` is a link to
    `/private/var/...`, and neither Windows nor macOS tells capitals apart in file names (Linux does);
  * the mouse aimed inside a pixel, never on its edge (the screen's whole pixels fall on either side of it), at the
    window as laid out (the events handled first: `settle()`) — the Mac's fonts give axes and panels other sizes,
    some of a fraction of a pixel; what follows from where the mouse was compared within a screen pixel
    (`plot.vb.viewPixelSize()`: up to half of one beside the place aimed at), sizes within a pixel, pictures by the
    pixels clearly drawn;
  * a local server's name short: on macOS and Linux it is a socket file in the temporary folder, its whole path at most
    104 bytes;
  * a copy to the clipboard caught before it gets there (`tests/capture.py`: Windows' metafile, macOS' PDF on the
    pasteboard).

**Building the program without Python.**  PyInstaller builds for the system it runs on only, from the same recipe
(`YiSPM.spec`) and the same script (`build_exe.py`, with its progress window; `--console` without it):

* Windows: `py -m pip install pyinstaller`, then `py build_exe.py` — `YiSPM.exe` in the project folder.
* macOS: `pip install pyinstaller pillow` (in the virtual environment), then `python3 build_exe.py` — `YiSPM.app` in
  `dist/` (not in the project folder: PyInstaller's work folder "YiSPM" would be the package folder "yispm" there, the
  Mac's file system not telling capitals apart) and its disk image `dist/YiSPM-x.y-macOS-<arm64|x86_64>.dmg`, for the
  processor of the Python that runs it (`python3 build_exe.py --disk-image` makes the image again).  The application
  is signed ad hoc (Apple silicon runs signed code only); with `YISPM_CODESIGN_IDENTITY` set to a *Developer ID
  Application* identity of the keychain, with it and the hardened runtime (`packaging/macos/entitlements.plist`), ready
  to be notarized: `xcrun notarytool submit dist/YiSPM-….dmg --apple-id … --team-id … --password … --wait`, then
  `xcrun stapler staple dist/YiSPM-….dmg`.
* GitHub builds both Mac versions on its own Macs (`.github/workflows/build-macos.yml`): for each release published,
  the two disk images are attached to it; by hand (*Actions ▸ Build macOS app ▸ Run workflow*) they are kept with the
  run (*Artifacts*) — a way to try the Mac application of a change from Windows.  Each build is checked to start.
  Signed and notarized when the repository has the secrets the workflow names (an Apple Developer account), else
  signed ad hoc.
* Only the Windows program is built by hand for a release (on Windows); the Mac application comes from GitHub.
  `YiSPM.icns` is the logo (`yispm/gui/resources/YiSPM-Logo.svg`) drawn at 1024 pixels and saved with Pillow: made
  again only if the logo changes.

**The changelog.**  Both authors write in `CHANGELOG.md`; when their changes meet in a merge, both authors' lines are
kept (`.gitattributes`: `merge=union`) — check the *Unreleased* section after a pull.  With Claude Code, the Stop hook
`.claude/hooks/changelog_check.py` asks for the line of every program change before a session ends (started with `py`
on Windows, `python3` on macOS; only uncommitted changes count: what was pulled is the other author's, logged by them).

**A release** (by the author): its steps are in `.claude/CLAUDE.md` — the version in `yispm/__init__.py`,
`CITATION.cff` and the README, *What's new*, the release notes and the tag `vx.y`; `YiSPM.exe` built on Windows and
attached to the release; publishing the release makes GitHub build and attach the Mac disk images.

## Extending the program

### Add a file format

Create `yispm/io/<vendor>/<format>.py`:

```python
from pathlib import Path
from ...core.data import Channel, ImageData
from ..registry import FileReader, register_reader

@register_reader
class MyFormatReader(FileReader):
    name = "My format"            # the kind of data (file filters: readers of one name share a line)
    vendor = "Nanonis"            # its row of Help ▸ Supported File Formats (one row per vendor)
    patterns = ("*.xyz",)
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if head.startswith(b"MAGIC") else 0   # 0 = not mine

    def read(self, path: Path) -> list[ImageData]:
        ...
        return [ImageData(name=path.name, source_path=path, source_format=self.name,
                          channels=[Channel(name="Z", unit="m", data=z)],
                          x_size=width_m, y_size=height_m)]
```

and import the module in `yispm/io/<vendor>/__init__.py`.  The new
format then appears in the browser, the Open dialog and the help list.  Check it
on real files of the format (and, in a pull request, say which ones).

### Add an analysis tool

Write the computation as a plain function in `yispm/processing/`
(array functions such as `subtract_plane(z)` already exist and are used by the
previews), then add a menu action in `MainWindow._build_menus` that applies it
to `self.active_dataset()` and opens the result with `self.add_data_window(...)`.

### Keep the User manual up to date

**Every change to the program updates Help ▸ User manual** (`yispm/gui/manual/`): a new tool, option or window is
explained on the page of its chapter (`ch_*.py`, `adv_*.py`; a new page with `page(key, title, summary, body,
where=..., code=..., see=...)` when it needs one) — what it does, how to use it, how it works, an example — and
every new menu item is listed in the `where` of the page that explains it (its path as the menus show it, e.g.
`"Process ▸ Plane ▸ Global plane"`, without "&" and "...").  The body is HTML with `[[key]]` / `[[key|text]]` links,
`<tip>`, `<note>`, `<example title="…">`, `<how>` boxes, `<m>` menu paths, `<k>` keys, `<fig name="…">` pictures
(made in `figures.py` with the program's own functions) and `<formula>` (see `markup.py`).  The manual follows the
same rule as the rest of the interface: no names of other software or companies.  The author's tests check that
every menu item has a page (and that no page lists one that no longer exists), that every link leads somewhere,
that every picture can be made and that no page names other software.

Do not call `QAction.menu()` to walk the menus (the manual's `menu_actions` finds submenus by their
`menuAction()`): in PySide it hands the menu to Python, which deletes it — and the actions in it — afterwards.

### Look of the plots

All axes share one style (`style_axis` in `gui/colour_bar.py`, `style_plot` in `gui/data_windows.py`):
ticks pointing outward, numbered major ticks only, and fewer of them than
pyqtgraph's default (`TICK_LENGTH`, `TICK_DENSITY`: lower = fewer ticks).
Call `style_plot(plot)` on any new plot so that it looks the same.

### Copying from a new kind of window

A data window takes part in Edit ▸ Copy by calling
`self.register_plots(main_plot, other_plots...)` and implementing
`data_text(plot)` (the numbers of a plot as tab-separated text, see
`clipboard.matrix_text` / `columns_text`).  Image plots (`ImagePlot`) also
give the bare map for *Copy*.  Drawings over a map that belong to its window (e.g. the outlines of vdW
heterostructures edges) go in `ImagePlot.overlay_painters` — `paint(plot, painter, rect, scale)` — so that they are
drawn on its copies and saved pictures as the lattices are; a colour picture is shown in its own colours by
`ImagePlot.set_true_colours(rgb)` (its copies and saved pictures too).

For Edit ▸ Paste and File ▸ Session, a window saves its display settings in
`view_state()` (JSON-compatible values) and restores them in
`apply_view_state(state)`.  **When you add an option to a window (e.g. a
processing step), add it to these two methods** so that copied windows and
saved sessions keep it (`apply_view_state` should use defaults for missing
keys, so that sessions saved by older versions still open).  The dataset itself is
converted by `core/serialize.py` (NumPy arrays + JSON, never pickle), which
follows the data model automatically.

Image processing is a history: `ImageWindow.history` lists the steps applied
(keys of `IMAGE_STEPS` in `processing/image.py`, repeats allowed),
`apply_step(step)` / `undo_step()` change it, and `apply_history` computes
the displayed data.  **To add an image process**: write the function in
`processing/`, add it to `IMAGE_STEPS` and `_STEP_FUNCTIONS` there, and add
an entry to `MainWindow._build_process_menu`.  Other windows list their
processing in `processing_steps()` (display-only options such as reversed
colours in `display_notes()`), call `update_processing_label()` when it
changes (the bar on top of the window), and apply it to a copy of the data in
`processed_dataset()` for File ▸ Save As ▸ SPM processed data.
`export_details(plot)` adds lines to the header of saved data files.

### Preview thumbnails

`thumbnails.render_thumbnail(path, options, lut, size)` reads a file and returns a
`QImage` (it runs in worker threads, so it must not create `QPixmap`s or
widgets).  The preview sizes are defined in `thumbnails.PREVIEW_SIZES`.  To change what a format's preview shows, edit `_map_of` (images and
grids) or `_draw_spectrum` there.  `PreviewPanel` in `preview.py` schedules
the jobs (`MAX_JOBS` at a time, visible tiles first).  The colour scale of a preview
follows the window the file opens in (`thumbnails.LEVEL_PERCENTILES`: images from
their lowest to their highest value, grid and line maps without their extremes).
