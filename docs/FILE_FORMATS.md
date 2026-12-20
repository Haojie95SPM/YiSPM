# File formats: notes, conversions and verification status

Status legend:

* **verified**: checked against real files and/or the values shown by the original software;
* **spec**: implemented from documentation or reference implementations, tested only with synthetic files;
* **experimental**: layout partly guessed. The reader validates the file size and refuses files that don't match, rather than returning wrong data.

Real files used for the checks are in `Real file examples/` (Nanonis,
CreaTec, WSxM, and `WSxM data format/` for legacy WSxM; Omicron SCALA and MATRIX, RHK SM4, JPK, Asylum
Research and AFMWorkshop from open-source projects and an open dataset); `tests/test_real_files.py`, `tests/test_readers.py`
and the tests of each newer reader (`tests/test_omicron_scala.py`, `test_omicron_matrix.py`, `test_omicron_flat.py`,
`test_rhk_sm4.py`, `test_jpk.py`, `test_asylum.py`, `test_afmworkshop.py`) repeat the checks.  The tests are in the
repository; the files stay on the authors' computers (the tests that need them skip without them).  If a reader fails or shows wrong values on one of your files, please report it on the
repository's *Issues* page (with the file, if you can share it): it becomes a test case.

### Sweeps that go back and forth (all formats)

`load_file` passes every dataset through
`processing.spectra.split_sweep_directions`: when the sweep axis of a grid or
spectrum is not monotonic (a ramp out and a ramp back, possibly with settling
points at constant bias), the axis becomes the forward ramp and each channel
is split into a forward and a backward channel.  The backward ramp is
interpolated (linearly) on the forward sweep values when it was measured at
other values; the channel's Info then says so, and the dataset's Info lists
both ramps (`Sweep`) and the points left out (`Points not shown`).  Readers
that already give separate directions (Createc `.vert`, Nanonis `[bwd]`
channels, WSxM curves) are left as they are; a channel with a backward
partner is marked "forward".

---

## WSxM

### Legacy binary formats (`STM_IMG`, `MOV_IMG`, CITS): **verified**

These are the DOS-era Nanotec formats of the WSxM example files.  There is no
public documentation; the layout below was reverse-engineered from the
examples and checked against WSxM 5.0 (scan size and bias shown in the Image
Browser) and against the data (min/max fields equal the data extremes).

`STM_IMG` / `MOV_IMG` header (512 bytes, little-endian):

| Offset | Type | Meaning | Confidence |
|---|---|---|---|
| 0 | char[8] | `STM_IMG\0` or `MOV_IMG\0` | certain |
| 8 | uint16 | header size (512) | high |
| 10 | uint16 | number of rows | verified (232×220 image) |
| 12 | uint16 | number of columns | verified |
| 14 | uint16 | flag (0; 2 in the MFM "Hard disk" file) | unknown; ≠0 → unit "a.u." |
| 20 / 22 | int16 | maximum / minimum of the data | verified |
| 146 | char[] | label (`SYM_95`, `1998_SYM`, `CLASSIC`, head type?) | guess |
| 156 | float32 | Z amplitude (Å) | consistent with scaling |
| 160 / 164 | float32 | X / Y size (Å) | verified (WSxM display) |
| 168 | float32 | bias (mV) | verified (WSxM display) |
| 172 | float32 | set point (unit?) | guess |
| 176 | uint16 + text | comment (max. length + text) | verified on CITS |
| 256 / 260 | float32 | X / Z piezo calibration (Å/V)? | guess |
| 324 | int16 | number of frames (movies) | verified (file size) |
| 336 / 348 | text | date / time (movies) | verified |

* Data: int16 at offset 512, `rows × cols` per frame.
* Z (Å) = raw × Z amplitude / (max − min) (16-bit data).
* Orientation: the stored data are rotated by 180° relative to the WSxM
  display (checked by correlating with the WSxM thumbnails).

Legacy CITS `.cit` (512-byte header): `[hsize, rows, cols]` uint16 at 0;
X/Y size (Å) float32 at 22/26; bias (mV) at 30; comment (uint16 length + text)
at 38.  Starting at byte 130 come two int16 reference curves and then the
float32 voltage list, each with *n* points.  *n* follows from the file size.
Data: int16 stored **[row][voltage][column]**.  The current stays in raw ADC
units ("a.u.").  The topography is the `.stm` file with the same name.

### Legacy ASCII curves (`.iv`, `.zv`, `.iz*`, `.fz*`): **verified**

The header lines (`KEY:value` or `KEY::value`) sit between two `=====` lines,
followed by columns of numbers.  The text is in DOS code page 437 (0x8F = Å).
`.iv` and `.zv` hold *V, forward, backward*; `.iz` and `.fz` hold *Zfor, I, Zback, I*.
**Assumed units:** Z in Å (the I(z) example then gives an apparent barrier of about 1 eV,
matching its `BARRIER2=1.0` field), current in nA, the F(z) signal in V.

### Modern WSxM (4.0/5.0) images and curves: **verified**

Sources: UAM file specification; checked on real
files saved by WSxM 5.0 Develop 7.0 and 9.3 (STM and nc-AFM, `.top .stp .ch5…ch8 .cur .curves`).

* The text header ends with `[Header end]`.  The data start after that line;
  the declared "Image header size" is not trusted.
* `Image Data Type`: `short` (int16), `integer` (int16 or int32, chosen by file
  size), `float`/`simple` (float32), `double` (float64).  Little-endian.
* Integer data: Z = raw × Z Amplitude / (Maximum − Minimum), with Maximum and
  Minimum from the header (the scale equals DSP range / 2^16 × conversion
  factor × Z gain in the real files).  Float data are in the unit of
  `Z Amplitude` (their max − min equals it).
* Rotated by 180° (first value = bottom-right pixel), whatever the
  "Y scanning direction".  Verified by locating a zoomed scan in the larger
  scan it was taken in, using the X/Y offsets: correlation 0.8 with the
  rotation, 0.04 without.
* Aborted scans: the lines never scanned are filled with a constant (0 in the
  backward image, another value in the forward one) and sit at the end of the
  file, i.e. at the top of the displayed image.  They are shown as empty (NaN).
* Channel files use the extensions `.ch1`, `.ch2`, … (`.ch5`–`.ch8` in nc-AFM).
* The `Comments` field stores line breaks as the two characters `\n`.
* `.cur`: ASCII after the header; each row holds one (x, y) pair per curve.
  `First Forward: Yes/No` tells which curve is the forward one.  In F(z) and
  I(z) curves the forward and backward sweeps may cover different Z ranges
  (e.g. 0 → 0.6 nm and −4.4 → 0.6 nm); each channel then keeps its own x
  values.  `Bias: -30` without unit is in mV (`Bias initial value (mV)`).
* `.curves` ("WSxM Lithography curves"): a complete image, then for each curve
  a header starting with its type (`FZ curve file`, without the copyright
  line) and ending with `[Header end]`, then the points as float64, curve after
  curve, each point as (x, y).  The program opens the image and the curves.
* ASCII Matrix / XYZ exports are supported (spec only).

### Modern WSxM CITS (`CITS Image file`): **experimental**

No specification was found.  The reader accepts a file only if its size equals
rows × cols × `Number of points per IV` (optionally plus one topography image).
**A sample file is needed.**

### WSxM spectroscopy imaging (`.gsi`, "Spectroscopy Imaging Image file"): **verified** (grids and lines)

WSxM 5 saves Nanonis grid (`GS_…`) and line (`LS_…`) spectroscopies this way (11 files of two
WSxM 5.0 Develop 10.2 sessions in `Real file examples/WSxM session files/Set 1|Set 2`).  Reader:
`WSxMSpectroscopyImagingReader` in `io/wsxm/modern.py`.

* Header as WSxM images (palette sections included), with `Number of rows`, `Number of columns`,
  `Number of points per ramp`, `Output channel: Bias`, `Acquisition channel`, `Spectroscopy Amplitude`
  (e.g. `92.6653 pA`), `Z Amplitude`, and `[Spectroscopy images ramp value list]` (`Image 000: 4 mV` …
  one value per point of the ramp).  A line has `Number of rows: 1`.
* Data (`Image Data Type: double`): the topography (rows × columns, in the unit of `Z Amplitude`), then
  one map per ramp point (rows × columns each, in the unit of `Spectroscopy Amplitude`) — file size =
  header + 8 × rows × columns × (points + 1).
* Checked against WSxM's own outputs of the same data: the 49 curves of "Curve from
  GS_FeSe_240802_340mK_003.cur" equal the stored spectra of the 7 × 7 grid (curve k = stored pixel k,
  to 10⁻¹⁵); the 60 curves of "Curves from profile LS_…_001.cur" equal the stored spectra of the line
  in **reverse** order, and WSxM's distance × bias image of the line ("3dModes from LS_…") matches only
  with the stored maps turned by 180° (correlation 0.84 against ≤ 0.61; the rest is its resampling to
  350 points).  So the maps are stored rotated by 180°.
* A line's `X Amplitude` and `Y Amplitude` are its **extents along X and Y** from its first point to its
  last, and `Angle` its direction, rounded and **clockwise** (the Nanonis value): checked on a line saved both
  ways — `LS_1T-TaSSe_240430_2.1K_005.3ds`, whose recorded tip positions go 25.52 nm at +19.55° from
  (184.28, 18.84) nm to (208.33, 27.38) nm, and its `.gsi`: 24.05 nm × 8.54 nm at −19°, about the same
  centre.  The program places the points evenly between the two ends (they agree with the Nanonis positions
  to 0.004 nm); when the two extents do not give the angle, the line is `X Amplitude` long along `Angle`,
  one point every length / points.  WSxM's own distance axis (its 3dModes image of a 60-point line spans
  17.87 nm = `X Amplitude` × 59/60) takes the X extent only.
* Images and grids: `X Offset`, `Y Offset` are the frame's centre and `Angle` (or `Rotation`) its rotation,
  clockwise as in Nanonis files.  Images WSxM converted from Nanonis have no offset: the program takes the
  `SCAN_OFFSET` of the Nanonis header kept in their `Comments` (equal to the `.sxm`'s).
* Curves (`.cur`): `[Control] Acquisition point: (3.44555 nm, 95.9025 nm)` is where the curve was measured,
  **from the centre of the scan frame** (checked on the curves of `.curves` files, which give it a second
  time from the frame's bottom-left corner: 110.94555, 203.4025 for a 215 nm frame).  A `.cur` file does
  not say where the frame was; in a `.curves` file the curves were measured on its image, whose offsets
  place them on the sample.  Curves converted from Nanonis `.dat` files keep no position.
* WSxM's "3dModes" images (`SxM Image file` made from a line) have `Y Amplitude` in mV and
  `Y starting offset`: read as an image of Distance (m) × Bias (V), bias upwards.

### WSxM sessions (`Name.wsxm` + `Name_files/`): **verified** on three sessions (images; curves and spectroscopy grids / lines)

Checked on `Real file examples/WSxM session files/Raw Data.wsxm` (WSxM 5.0 Develop 10.2)
and on `Set 1` and `Set 2` (below).  Reader:
`yispm/io/wsxm/session.py`; windows: `yispm/gui/wsxm_session.py`.

* The index is Windows-1252 text in WSxM's header layout: `[General]` (`Comments`,
  `Directory for files: Raw Data_files\\` — relative to the index, `\` written doubled,
  `\n` for new lines — `Version: 1.0`), one section per kind of document (`[Images]`; any
  other section with `View N` keys is read the same way) with `View N name` (a file
  of the folder) and `View N placement`, `[Preview]` (`Preview data`: base64 picture of
  WSxM's whole screen, `Preview data format: base64/jpg` or `base64/bmp`) and
  `[Representation Settings]` (interpolation, profile sizes).  The keys are sorted as text
  (View 0, View 1, View 10...).  Views of curves can carry `View N save curves / save image /
  save average / save image with curves`; `[Multiple profiles]` (`Number of groups`) links
  profile windows (not read).
* `View N placement` = Windows WINDOWPLACEMENT: length (44), flags, show command (1 normal,
  2 minimized, 3 maximized), minimized and maximized positions, normal rectangle left, top,
  right, bottom in WSxM's workspace.  Checked against the session's preview picture: the
  windows are where the rectangles say (the workspace starts about 12, 116 px from the
  screen's corner there).  The active window is not saved (in the example it was View 12).
* The documents are ordinary WSxM files, saved processed; copies of one file are numbered
  (`scan.stp`, `scan1.stp`...).  An image header also describes its
  window: palette (`[Red/Green/Blue Info]`, `[Palette Generation Settings]` — as in `.lut`
  files; points after `Number of Control Points` are left-overs and ignored: one file lists
  7 green points for a count of 6), `[Scale Bar Settings]` (`Position` = centre of the bar,
  from the left and from the top; `Size X` = its length, fractions of the image),
  `[Graphic Layers]` (`Layer 1: Name: Scalebar; Active: No;` = scale bar hidden),
  `[3D Representation Params]` and `View type: 2d|3d`, `Document title`, `Image processes`
  (`converted, plane, smooth, zoom` — already applied to the data).  `Minimum` / `Maximum` of
  `[Miscellaneous]` are the data range in the unit of `Z Amplitude` in all 15 files (no
  colour range of its own was saved there).
* `Set 1` (11 views) and `Set 2` (25 views): every kind of document is listed under `[Images]` —
  images, `.gsi` grids and lines, `.cur` curves.  Set 2 has 10 minimized windows (show command 2, the
  minimized position filled in, e.g. `44, 0, 2, 1600, 911, -1, -1, …`).  Set 2's folder holds 39 files
  for 25 views: files of a later save of the same session are left there (only the listed views open).
  A file name may be cut short by WSxM (`… (18.2nm x 19.stp`): it is the real name on disk.
* Curve files keep WSxM's drawing settings in `[Curve Settings]` (88 keys for one curve; per line
  `Line N, Line color / Pen style / Pen width / Show line / Line style`, per side `Bottom|Left|Top|Right
  scale, Show axis / Show values / Show ticks / Show zero marker / Scale type / Text orientation /
  Values presicion (sic) / Scale mode / Notation / Ticks placement …`, colours, `Document title`), the
  processing in `[General Info] Curve processes` and the names of merged curves in `[Names of lines]`.
  Read: the colours, each line's colour / pen style (Windows codes 0–4: solid, dash, dot, dash-dot,
  dash-dot-dot) / width / shown, the axes shown, zero markers, log scales, text orientation and
  precision.  Not read (codes unknown): Scale mode, Notation, Ticks placement, Line style.
* Still to verify (no example): sessions with CITS, 3D views, maximized windows, linked profiles;
  the `Display type` numbers of `[3D Representation Params]` (read as 0: textured, 1: shaded,
  2: textured and shaded).

---

## Nanonis: **verified** (`.sxm`, `.dat`, `.3ds`)

Sources: Nanonis file-format conventions;
checked on real files saved by Nanonis "Generic 5" (UI release 9429).

* `.sxm`: `:TAG:` text header ending with `:SCANIT_END:`, then `0x1A 0x04`,
  then big-endian float32 images.  Channels come in `:DATA_INFO:` order, with
  the forward then the backward image for `both`.  Backward images are mirrored
  left-right; with `SCAN_DIR: up` the image is flipped vertically.  Values are
  already in physical units.  Safety check: some grid-to-`.sxm` converters list
  every channel as `both` but store one image per channel; that exact layout
  (every channel `both`, the file holding exactly one image per channel) is read
  as one forward image per channel, as stored, with a *Note* in the Info — read
  as listed, each channel would take the next one's image.  Header layout and data size checked on real
  files (constant-height scans have no Z channel).  The up/down flip follows
  the published convention; the example files did not allow an independent
  check (no reference image of the same area).
* `.dat`: tab-separated header, `[DATA]`, then column names `Name (unit)` and
  rows.  The first column is the sweep axis; `[bwd]` marks backward sweeps.
  `Date` is empty in real files: the date shown is `Start time` (or `Saved Date`).
* `.3ds`: `key=value` header up to `:HEADER_END:`, then big-endian float32.
  Each point stores its parameters, then `Points` values per channel.  The bias
  axis is the linspace of *Sweep Start* to *Sweep End*.  Points never measured
  become NaN.  A line spectroscopy is a grid with `N x 1` points.
  * Channels such as `Current [bwd] (A)` (backward sweep enabled) become the
    backward channel of `Current`, on the same sweep axis, as in `.dat` files.
    **Spec only**: no example grid with backward sweeps was available.
  * The angle in `Grid settings` is **clockwise**: a line with angle −19.55°
    runs at +19.55° from the x axis (from the recorded X/Y positions).  The
    `.sxm` `SCAN_ANGLE` is taken the same way (Nanonis' convention for its scan
    frames; no turned scan among the examples).  The program keeps angles
    counter-clockwise (`core.data`): Nanonis angles are negated on reading.
  * Grids: orientation (top row first, x to the right) is decided from the
    recorded X/Y tip positions.  Line spectroscopies keep the measured order
    (first spectrum = start of the line).
  * **Open:** multi-segment (MLS) sweeps currently use a linear approximation.
* `.nsp`: **experimental**; layout assumed (`:DATASIZEROWS:` × `:DATASIZECOLS:` big-endian float32).

---

## Createc STMAFM: **verified** (`.dat`, `.vert`, `.specgrid`)

Sources: `stmafm_remote_interface.pdf` (File Formats chapter), STMAFM 3.0
manual; checked on real files
(`[Paramco32]`/`[Paramet32]` images, `[ParVERT33]` spectra, a grid spectroscopy).

All files start with a 16384-byte ASCII parameter header (`key=value`, or
`Display / Internal=value` in newer versions) ending with `DATA`.

* `.dat` images: `[Parameter]` (int16 at +2), `[Paramet32]` (float32 at +4),
  `[Paramco32]` (zlib from byte 16384; skip 4 bytes after decompression).
  Channels are stored one after the other; names come from the
  `Channelselectval` bits.  Some files carry a few unused values after the
  last channel.  Verified on real files:
  * first row = top of the image (our rendering matches the JPEG saved by STMAFM);
  * when `Channels` = 2 × the selected channels, all forward images come
    first, then all backward ones, and the backward images are **not**
    mirrored (line-by-line correlation +0.73 as stored, 0.01 mirrored);
  * rows that are zero in every channel are the unscanned rows of an aborted
    image (`ImageYPosMax`) and become NaN;
  * the scan offset `OffsetX[nm]`, `OffsetY[nm]` (= −`OffsetX` DAC × Xpiezoconst × GainX × 20/2^20: the DAC
    offsets have the other sign) is the **middle of the image's top edge**, and Createc's Y grows **down** the
    image (`Scancentermode` 0 in every example): the spectra taken after three aborted images (only their top
    lines scanned) lie 0.16, 1.83 and 2.0–2.15 nm (a line of 56 spectra) below the offset, X on both sides of
    it.  The program keeps Y up: the image's centre is half its height below the offset, and places are
    turned up (`CreatecHeader.sample_point`, `frame_centre_m`);
  * `Rotation` turns the scan about the offset in Createc's own axes (Y down), taken as clockwise as shown
    (**not checked**: the examples have no turned scan with a spectrum or another scan of the same place; the
    manual gives no direction).
* `.vert`: first line `npoints, x, y, channellist, outchannellist, channelcount,
  outchannelcount, x[nm], y[nm]` (+ a 10th value in `[ParVERT33]`), then rows
  `idx, V[mV], Z[mV], (X), channels…`.  Single files, or a line spectroscopy
  built from `*.L0001.VERT …` files.  Verified on real files:
  * x[nm], y[nm] = `OffsetX[nm]` + DAC position × Xpiezoconst × GainX × 20/2^20 (checked: e.g. 96.655 −
    62 × 0.0010712 = 96.589 nm), the DAC position being "relative to the actual scan offset point" (manual).
    That relative position is in the scan frame, +Y **down** the image (see the images above): placed on the
    image it was taken on, it lands on the lines scanned before it (checked on the aborted image
    `A260823.204712.dat` and its spectrum `A260823.204832.VERT`).  With a scan `Rotation` it turns with the
    scan (spec only: all examples have `Rotation` 0);
  * the Z column is the Z offset applied during the sweep (0 when Z is constant);
  * the bias goes forward and back within one file, following the `Vpoint*`
    table (e.g. 20 points at 2.5 V, ramp to −1 V, ramp back to 2.5 V, 20 points
    at 2.5 V).  The reader splits every signal into forward and backward
    channels on the bias values of the forward ramp and leaves out the points
    at constant bias.  Output columns that stay constant (Z = 0, X) are not shown;
  * a spectrum stopped early (last spectrum of a stopped line) ends with rows
    of zeros: they are treated as not measured.  If the `Vpoint*` table has a
    backward ramp, the file still gets (empty) backward channels.
* Line spectroscopy: one file per point, `<name>.L0001.VERT`, `<name>.L0002.VERT`
  … (checked on a real 56-spectrum line).  Files of the same series loaded
  together are combined: the distance along the line comes from the saved tip
  positions (0.54 nm steps in the example), spectra are placed by bias value,
  and the image named in `LinkFilename` is attached as topography when it is
  in the same folder.
* `.lat`, `.tspec`, `.pllspec`: ASCII tables after `DATA` (spec only; `.lat`/`.tspec` experimental).
* `.specgrid`: binary layout worked out from a real file; see the module
  docstring of `io/createc/specgrid.py`.  `.specgrid.dat` is the image scanned
  during the grid (an ordinary `[Paramet32]` image): it opens as an image and
  is attached to the grid as its topography.  Verified: the current at the
  set-point bias equals the set point (394 vs 397 pA); maps correlate with the
  simultaneous image without any flip; the grid points coincide with the
  spectroscopy marks in that image.  A grid stopped early has fewer spectra;
  the missing points are NaN.
  * The bias table follows `Vpoint*`: in the example 20 points at 1 V, the
    forward ramp to −1 V (493 points, 4.1 mV steps), then a fast return to 1 V
    (89 points, 22.7 mV steps).  Like every back-and-forth sweep it is split
    into forward and backward channels; the backward ramp is interpolated on
    the 493 forward bias values (it is smoother: fewer measured points).  Both
    give the set-point current at 1 V (399 pA) and agree at −1 V.

Unit conversions (documentation; ✔ = checked on real files):

* volts = raw × 10 / 2^19 (20-bit DAC; `DAC-Type`) ✔ lock-in values equal the ones plotted by STMAFM
* topography (Å) = raw × 10 / 2^19 × ZPiezoconst × GainZ
* current (A) = raw × 10 / 2^19 / 10^(preamp gain exponent) ✔ current at the set point = `FBLogIset`
* `FBLogIset` is the current set point in pA ✔
* df: Hz

**Still to verify with real Createc files:**

1. The absolute Z scale (GainZ included or not) — needs a known step height.
2. `.vert` Z column when Z is ramped: converted as Z[mV] × 1e-3 × ZPiezoconst
   (the manual says the value already includes GainZ).
3. `.lat`, `.tspec`, `.pllspec` (no example files).
4. Createc `.h5` (HDF5) export: not supported yet (the original files are always saved alongside).

---

## Park Systems (XEI / SmartScan `.tiff`): **verified** (2D images)

Sources: the example files.  Each file is an
ordinary 8-bit TIFF picture with the measurement in private TIFF tags:

| Tag | Content |
|---|---|
| 50432 | magic number `0x0E031301` (PSIA, the former company name) — used for detection |
| 50433 | version |
| 50434 | data: `xres × yres` values; `data_type` 0 = int16, 1 = int32, 2 = float32 |
| 50435 | binary header (580 bytes, little-endian, packed; see `io/park/tiff.py`) |
| 50441 | XML "extended header" |

* Value = raw × `data_gain` (+ `z_offset`) in `z_unit` (`um`, `nm`, `deg`, ...)
  ✔ the NCM amplitude image equals its 9 nm set point.
* Sizes and offsets (`xreal`, `yreal`, `xoff`, `yoff`) are in µm.
* Orientation: the first stored row is the bottom one; backward images are
  already in display orientation ✔ correlation > 0.9 with the JPEG pictures
  exported by SmartScan, only after the vertical flip.
* Direction: taken from the file name (`_Forward_` / `_Backward_`); the header
  `forward` flag is 1 also in backward files.
* The `.jpg` files next to the data are picture exports / camera images, not data.

**Not supported yet (no example files):** Park line profiles and
spectroscopy files (`image_type` 1 and 2) — they are refused with a clear
message.  Example files are welcome (the repository's *Issues* page).

### Park Systems force curve maps (`.ps-ppt`): **experimental**

YiSPM's own reader (`yispm/io/others/movies_maps_packed.py`, listed in the Park Systems row since 2026-12-11), from the
format's layout: `PS-PPT/v1\n`, the number of frames (24 bits), 12 bytes, a frame table (a big-endian word per frame:
its type in the high byte — 0 scan start, 1 scan stop, 16 parameters, 17 data, 255 unused — and its offset), then JSON
frames: `scan.start` (`pixelWidth`, `pixelHeight`, width and height in µm, direction), `ppt.param`, one `ppt.rtfd` per
point (its channels — id, unit — and index fast / slow; each curve float32 little-endian in Base64), `scan.stop`.  A
grid of the curves against their point number.  No example file.

---

## Bruker NanoScope (`.spm`, `.000`, `.001`…): **verified** (images), force curves **experimental**

Sources: the example files (NanoScope 9.4, `0x09400202`).

* Text header of `\Key: value` lines in sections (`\*File list`,
  `\*Scanner list`, `\*Ciao scan list`, one `\*Ciao image list` per channel)
  ending with `\*File list end`.  Units: `~m` = µm, `º` = degrees.
* Each channel: `Data offset`, `Data length`, `Samps/line`, `Number of lines`,
  `@2:Image Data: S [ZSensor] "Height Sensor"` (name), and
  `@2:Z scale: V [Sens. ZsensSens] (5.72205e-9 V/LSB) …`.
  Value = raw × (V/LSB) × sensitivity (`@Sens. ZsensSens: V 906.6849 nm/V`).
* NanoScope 9.x stores **every channel with 4 bytes** even when `Bytes/pixel`
  says 2 (size from `Data length`); those values are on the 16-bit scale and
  the V/LSB factor applies unchanged ✔ Height and Height Sensor agree
  (~180 nm relief), peak force error ~tens of pN, deflection error ~1 nm.
* Rows are flipped (first stored line = bottom) —
  not yet checked against a NanoScope Analysis picture.
* `Line Direction: Retrace` → backward, `Trace` → forward.
* Incomplete images (scan stopped, `Number of lines` < `Lines` of the scan
  list) keep their real height (12 µm × 255/512 lines); channels of
  different sizes in one file are opened as separate images.

**Experimental / to verify:** force curves (`\*Force file list`): two
segments (extend, retract) against the Z ramp ("Ramp size Zsweep" or
"Z scan size" × Z sensitivity); tested only on a synthetic file.  Force
volume and PeakForce Capture files are not supported yet.  Example files
are welcome (the repository's *Issues* page).

---

## Nanosurf (`.nid`, C3000 / easyScan 2 / FlexAFM control software): **verified** on Nanosurf's example files

Sources: Nanosurf's own readers — NSFopen 2.2.4 and `nanosurf.utils.io.nid_reader`
(nanosurf-utils 2.0.7), both MIT — and the 9 example files shipped with NSFopen
(`Real file examples/Nanosurf AFM data`, see `SOURCE.md` there: easyScan 2 from 2008,
FlexAFM 2016–2020, 16- and 32-bit, images, a 10×10 force map, a thermal tune).  We have
no Nanosurf data of our own yet: example files are welcome (the repository's *Issues* page).

* A UTF-8 text header of INI sections (`[DataSet]`, `[DataSet-Info]`,
  `[DataSet\Calibration\…]`, `[DataSet\Parameters\…]`, one `[DataSet-g:c]` per channel,
  `[SetView…]`), then `#!` and the binary data, which end with the file.  Typed values:
  `D[48]*[N/m]`, `L[2]*[]`, `B[1]*[]`, `V[2.5e-06,2.5e-06,0]*[m,m,m]`, `S[text]*[]`.
* `[DataSet]` lists groups `Gr<g>-Name` (the frame: `Scan forward`, `Scan backward`,
  `2nd scan forward/backward`, `Spec forward/backward`, `Spec fwd/bwd pause`, `Spectrum
  FFT/Fit`, `Frequency sweep (SHO)`, results of Nanosurf's analysis such as `SlopeOut00`)
  and channels `Gr<g>-Ch<c>=DataSet-<g>:<c>` (numbers may be missing: Ch1, Ch2, Ch3, Ch7).
  The data blocks follow in that order ✔ sizes add up exactly in all 9 files.
* Channel section: `Points`, `Lines`, `SaveBits` (16/32), `SaveSign`, `SaveOrder`
  (`Intel` = little-endian), `Dim0`/`Dim1`/`Dim2` `Name`, `Unit`, `Min`, `Range`.
  Value = (raw + 2^(bits−1)) / 2^bits × `Dim2Range` + `Dim2Min` (Nanosurf's formula).
* **Images: line 0 is the bottom line** (Y = `Dim1Min`), whatever the scan direction, as
  in Nanosurf's example scripts (`origin='lower'`) ✔ `CurLine` (last line scanned) is the
  top line after every "Up" scan and line 0 after every "Down" scan (7 files); the image
  of the force map ("Down", `CurLine` 156) has a 36 nm jump exactly between lines 155 and
  156 (median line-to-line step 0.5 nm): the lines a stopped scan did not reach keep the
  previous frame.  They become NaN here, with an "incomplete image" note.
* Backward images are stored left to right like the forward ones ✔ they match the forward
  image (r = 0.92–0.999) after the usual lag of 3–7 pixels, never mirrored.
* Offsets from `[DataSet\Parameters\Imaging] ScanOffset` (else `X-Pos`/`Y-Pos`), rotation
  from `ScanRotation` (else `Rotation`); phase in `°` → deg.  Dates are day-month-year.
* **Spectroscopy**: one curve per line.  Version-3 sections give each curve its own number
  of points and X range (`LineDim<i>Points`, `LineDim<i>Min`, `LineDim<i>Range`); the rest
  of the line is zero padding ✔.  X = `Min` … `Min + Range` with both ends included
  (✔ thermal tune: 319214 Hz / 8368 = the header's "Resolution 38.147 Hz").  Both
  directions are stored with X increasing — the retract curve from its far end ✔ Z sensor
  and force increase along both stored curves.  Each curve stops at the trigger
  (`FwModStopValue` 272.4 nN ✔ median maximum of the 100 curves).
* **Maps** (`[DataSet\SpecInfos\SpecMapTable] Map0=xmin;xmax;ymin;ymax;nx;ny;…`, metres):
  **serpentine order from (xmin, ymin)** — the first row left to right, the next right to
  left ✔ the Z sensor at the trigger of each curve follows the Z-sensor image scanned with
  the map, r = −0.955 (best of all orders tried; row-major 0.80, column orders ≤ 0.71;
  opposite signs because the image stores the height, ≈ −extension: values −1130 nm vs
  +1213 nm).  Nanosurf's own example (`Force_Spectroscopy.py`) also arranges the curves in
  serpentine order.  Read as a grid on a common X axis covering all curves (linear
  interpolation, NaN outside each curve's own range), with the image as its topography.
  Several curves without a map open as a line; a single curve as curves with their own X.
* Thermal tune / frequency sweeps: one curve against frequency ✔ FFT peak at 179.79 kHz,
  777 fm/√Hz for the header's "179.8kHz", "772fm/sqrt(Hz)"; Q factor and spring constant
  in the info.

**To verify (no example files):** pause segments (`Spec fwd/bwd pause`, read as a separate
set of curves "… (pause)"); maps measured in a scan with a non-zero offset (their
coordinates are taken as absolute, like the scan offset; the example's offset is 0);
I(V) spectroscopy (`Mod. output` = tip voltage: read the same way, X in volts).

**Not read:** the results of Nanosurf's own force-curve analysis (`Indentation…`,
`SlopeOut…`, `MaxAdhesionOut…`, `SnapInOut…` groups; listed in the info as "Not shown").

### Nanosurf EZD (`.ezd`) and PLT (`.plt`): **experimental**

* `.ezd` (the older easyScan software): the layout of `.nid` files, as open-source readers describe it (Gwyddion reads
  both in one module) — `[DataSet]`, the channel sections, `#!`, each channel's integers in turn (8, 16 or 32 bits,
  `SaveMode Binary` only: text data refused).  Read by the `.nid` reader's own code (`NanosurfEzdReader`, a subclass),
  so everything checked on `.nid` files holds (line 0 the bottom one; value = Min + Range × (raw + 2^bits/2)/2^bits),
  except that the data are taken right after `#!` (as the open-source readers of `.ezd` take them; the `.nid` files
  end their data with the file — in all nine example `.nid` files the two places agree).  No `.ezd` example file.
* `.plt` (a text export): `#Key: value` lines (`Channel`, `Frame` — Scan forward / backward, the direction —, `Lines`,
  `Points`, `XRange` / `YRange` / `ZRange` with units), then the values as text, the first row written taken as the top
  one (as open-source readers take it; **not checked**).

### Nanosurf Studio (`.nhf`, HDF5): **experimental** (spec only)

No example file was available.  Written from the manufacturer's published readers (MIT: the `nhf_reader` of its
utilities package and NSFopen's `nhf.py`; information only, YiSPM's own code), read with h5py; the layout is in the
docstring of `yispm/io/nanosurf/nhf.py`.

* Versions 1.1 and 2.x (`nsf_file_version_major` / `_minor`); a measurement per group (`measurement_name`): images
  (`image_line_based`), spectroscopy (`spectroscopy`, `spectroscopy_grid` in 1.1), WaveMode NMA (its image channels;
  the curves stored for every pixel not read).
* Values: the integer type's range onto [`signal_calibration_min`, `_max`] in the unit in brackets of
  `signal_calibration_unit`; in 2.x the type's extreme value is "not measured" (left out of the range: int32 from
  −2³¹+1, unsigned up to 2ⁿ−2); in 1.1 the minimum of a signed type is taken as "not measured" (NSFopen's reading; the
  utilities package says 1.1 has no such value).  A channel whose `signal_selected` is not its `signal_id` goes
  through the calibration group's conversions from its stored values (linear, linear non-invertible, exponential,
  logarithmic; `linear_interpolation` refused) — as the manufacturer's readers do: either the linear range or the
  conversions, never both.
* Images: line after line, **the first line at the bottom** (the utilities package turns every image upside down);
  backward lines stored left to right (as `.nid`; **not checked**).  Frame: `rect_axis_range` [height, width],
  `scanner_offset_x` / `_y` (the centre), `scanner_rotation` or `rect_rotation` taken in **degrees (not checked)**.
* Spectroscopy: the curves of a segment one after the other, their lengths from the segment's block-size dataset
  (1.1: `channel_data_offsets`, `number_of_datapoints_acquired`); approach / advance / extend segments forward, retract
  backward, the others (wait, pause) listed and not shown.  A grid in snake order from the bottom-left corner unless
  `signal_data_pattern` says otherwise; the curves against `Position Z` on a common axis; places from
  `coordinates_x` / `_y` when given, else the pixels' centres in the frame.  One point: curves.
* Spring constant and deflection sensitivity (`spm_probe_calibration_…`) in the info, for the nanomechanical tools.
* **Example files are welcome.**

## Omicron SCALA (`.par` + `.tf0`, `.tb0`, `.cs0`…): **verified** (images, point spectra), grid spectra **spec**

Example files: `Real file examples/Omicron SCALA` (an open dataset of VT-STM images, CC BY 4.0; see SOURCE.md).
The `.par` text file lists the channels (Topographic / Spectroscopy Channel blocks of indented lines: direction,
raw and physical ranges, resolution, unit, file name...).  Images: big-endian int16, value = raw × (max − min
physical) / (max − min raw).  **The first stored row is the bottom one**: checked on zooms matched with the larger
scans they were taken in (six of seven pairs fit better flipped; a 20 nm zoom lands within 0.75 nm of its offset);
the backward images overlay the forward ones as stored.  X / Y Offset = the frame's centre (the zooms' offsets
match).  Point spectroscopy (`.cs*`, text): the places in nm from the frame's bottom-left corner, values raw ×
resolution; placed in the scanner's X, Y (inside the image's frame).  **Current ranges:** in two example files the
backward current channel says "0 … 50 nA" while its raw values are those of a 0 … 5 nA range (the median current
is then 10 × the set point); a current image of an STM scan whose median is 7 … 14 times (or a 7th … 14th of) the
set point is scaled by that power of ten, with a note in the Info tab.  Grid spectroscopy (`.sf*`, `.sb*`: one
map per sweep point, bottom row first) follows the format's description — the layout, scaling and orientation that
open-source readers use too (compared 2026-12-11) —, not yet checked on a real file.
The scan angle's sense (assumed counter-clockwise) is not verified.

## Omicron MATRIX (`*_mtrx` + `*_0001.mtrx`): **verified**

Example files: `Real file examples/Omicron MATRIX` (test data of an open-source project, GPL-3; see SOURCE.md).
Data files hold int32 values in the order measured; the parameter file holds the sizes, scales (transfer
functions TFF_Linear1D, TFF_MultiLinear1D) and settings as a time line of changes: an image takes the frame in
force when it started, a curve the settings when it was saved.  Images: each line forward then backward (right
to left), the "up" image from the bottom line, the "down" image from the top: checked — forward / backward
overlay (0.75 / 0.99 against 0.27 / 0.86 mirrored), up / down overlay (0.87 against 0.49 flipped), a 10 nm zoom
found 16 nm below the centre of the 50 nm scan as read (0.32 at a 2 px shift, 0.17 flipped).  A stopped scan's
missing lines are empty (NaN), with a note.  Curves: V or Z from the Spectroscopy device's start to its end
(both included), or a clock's period; there and back as forward / backward; the tip's place from the
`STS_LOCATION` marks.  Opening the parameter file itself explains what to open instead.

* **Current of curves**: some open-source readers multiply the current of curves and grids by `Preamp_Range_1` /
  333 nA.  Not done here: in the examples (`Preamp_Range_1` 3.297 nA) the transfer function already spans that range
  (factor × 2³¹ = 3.3 nA), and the I(t) curves taken at the set point give 17 pA for a 12 pA set point as read, 0.17 pA
  with that factor.
* **Grid spectroscopy** (spectra measured during a scan, a `….I(V)_mtrx` holding many curves): **spec only**, no
  example file.  Read when the channel has three axes (the sweep, X, Y) whose lengths give the file's count, or one
  sweep axis and a count that the scanner's settings explain: `Points` × `Lines`, every `Subgrid_X` × `Subgrid_Y`
  pixels (rounded up) or every pixel — `Enable_Subgrid` says which is tried first (open-source readers note that it
  can be false while subgrids are used) —, the backward lines (`X_Retrace`) and the down frame (`Y_Retrace`)
  included or not; the first layout whose count is the file's wins (half the count with both retraces on: the
  backward lines are dropped first, as open-source readers do).  Order: the lines (up from the bottom, then down from the top), each line's points
  forward then backward, each point's sweep there and back (`yispm/io/omicron/layout.py`).  The sweep as for curves;
  the points placed at their pixels' centres in the scan frame; the `….Z_mtrx` of the same scan as topography.  Checked
  on a real I(V) file rewritten to hold a 30 × 30 grid (300 × 300 scan, subgrid 10, both retraces): every value
  lands where it was measured.  A count no layout explains leaves the file read as one curve.

## Omicron Vernissage flat files (`*_flat`): **experimental** (spec only)

No example file was available (none in the open-source projects and datasets searched).  The layout, from the
descriptions of open-source readers, is in the docstring of `yispm/io/omicron/flat.py`: each file holds one measurement
with everything needed — the axes (fastest first: name, the next axis, unit, clocks, physical start and increment, there
and back, table sets of intervals), the channel (name, transfer function as in the result files, unit), the creation
time, the int32 values in the order measured, the places (x, y pairs), the experiment and its parameters (the result
files' instances: `XYScanner`, `Regulator`…).

* Images (axes X, Y), curves (one axis) and grid spectroscopy (axes sweep, X, Y) are read with the same order as the
  result files (`layout.py`).  The table sets of the fastest axis give the points measured along the other axes (a
  subgrid: start clock, stop clock — from 1, both included — and step; clocks in the second half of an axis measured
  there and back count from its far end).  A file whose axes do not give its count of values is refused.
* Frame: its size from the X and Y axes (points × increment), its centre and angle from the `XYScanner` parameters
  (else from the axes).  A grid's points at their pixels' centres; the `….Z_flat` of the same scan as topography.
* Curves: the sweep from the axis' start and increment; the way back reversed; the place from the first (x, y) pair,
  taken as the scanner's coordinates (**not checked**: whether Vernissage writes it from the scan's centre, as the
  result files' marks, is unknown).
* Checked against the result-file reader: a real `*.Z_mtrx` image written as a flat file (same raw values, transfer
  function and axes) reads identically (`tests/test_omicron_flat.py`).  **Example files are welcome.**

## RHK Technology SM4 (`.sm4`): **verified** (images, curves, grids)

Example files: `Real file examples/RHK SM4` (test data of open-source projects, BSD-3 and MIT; see SOURCE.md).
Objects (type, offset, size) after the UTF-16 signature `STiMage 005.`; pages of images (data type 0) or curves
(1): int32 (float32 for some line types) × z scale + z offset; strings (label, units, date MM/DD/YY...); the
curves' places (x, y in m) in the spectra-drift object.  Image orientation from the signs of the scales (columns
flipped for a negative x scale, rows for a positive y scale): in a grid spectroscopy file the spectra's own
places run from the top-right corner leftwards and down — what the negative x and y scales of its images say;
forward / backward overlay as read (0.98 against 0.16 mirrored).  X / Y offsets = the frame's centre (the grid's
places fill the image's frame).  Grid spectroscopy (grid x / y size, one curve per point) becomes a grid with the
file's image as its topography, oriented by the places.  The angle's sense is not verified.

## JPK Instruments (`.jpk`, `.jpk-qi-image`; `.jpk-force`, `.jpk-force-map`, `.jpk-qi-data`, `.jpk-qi-series`): **verified**

Example files: `Real file examples/JPK` (test data of open-source projects, GPL-3 and MIT; see SOURCE.md).
Images: TIFF, one IFD per channel (int32 raw values), the default calibration slot's multiplier, offset and
unit; the first stored row is the bottom line (unless the frame is reflected); retrace overlays trace as read
(lock-in phase 0.15 against 0.04 mirrored).  Frame: origin x0, y0 + half the lengths (turned by θ).  Force files:
zip archives of properties and big-endian channels; encoder → base slot (volts) → the default conversion chain
(deflection: distance, then force in N); a conversion kept in an external calibration file falls back to the
next defined one (a height's "nominal") or to volts.  Curves against the measured height (strain gauge,
capacitive sensor or measured height, else the piezo); extend / retract = forward / backward.  Maps and QI data:
the curves placed by their positions in the grid (`position-pattern.grid`), on a common height axis (linear
interpolation, empty outside each curve's own range); curves missing from a map (extracted files) stay empty.

## Asylum Research (`.ibw`, Igor binary wave version 5): **verified** (images, force curves)

Example files: `Real file examples/Asylum Research` (test data of open-source projects, GPL-3 and MIT; see
SOURCE.md).  Images: 3D waves X × Y × channels, the channels named by their dimension labels (`HeightTrace`,
`HeightRetrace`...), units from the note (`<Name>Unit`) or the name; a Z sensor whose `ZLVDTSens` is −1 (never
calibrated) in V.  The first Y index is the bottom line (the wave's Y axis goes up); retrace overlays trace as
read (0.64 against 0.04 mirrored).  Force curves: 2D waves (Raw, Defl, ZSnsr...) split at the note's `Indexes`
with its `Direction` (1 approach = forward, −1 retract = backward), against the Z sensor, the force Defl ×
SpringConstant added.  Other Igor versions (2, 3) are refused.

### Asylum Research force maps (`.ardf`): **verified** on one real map

YiSPM's own reader (`yispm/io/asylum/ardf.py`), from the layout described by open-source readers (Gwyddion's `ardf.c`,
a MATLAB reader on GitHub; information only) — the blocks and their fields are in the module's docstring — and checked
on `Real file examples/Asylum Research/ForceMap001.ARDF` (a 4 × 4 map of a Cypher, software 19.11.69; no licence stated
by its source: kept only for the checks).

* Blocks of a 16-byte head (CRC-32, size, type, a number); the tables `FTOC` (images `IMAG`, curves `VOLM`), `TTOC`
  (notes: the binary waves' `Key: value` lines — FastScanSize, SlowScanSize, X/YOffset, ScanAngle, SpringConstant,
  InvOLS…, read by the `.ibw` reader's parser).
* Images (`IDEF` points, lines, title; `IBOX` of `IDAT` lines of float32): units from the title (Height m, Adhesion
  and Force N, Young / Modulus Pa, else as the binary waves' channels).  ✔ Image line k is the curves' line k: the
  height map equals −ZSnsr at each curve's turning point (correlation 1.000 as read; 0.70 columns flipped, −0.83 rows
  flipped, −0.51 transposed).
* Curves (`VDEF` points, lines and the parts' names `Ext;Ret;Away;`; `VCHN` channels; `XDEF` the values kept with each
  curve; `VTOC` a pointer per line, 0 for a line never measured): every curve's `VSET` gives its own line and point
  (✔ the map was measured in snake order: line 1 runs points 3, 2, 1, 0), its `VDAT` blocks the float32 values of each
  channel with the starts of the parts (✔ 0, 1117, 2125: the Z sensor's turning point at 1117), its `XDAT` the values
  of `XDEF` as float64 (XLVDT, YLVDT, Seconds, TriggerTime…).
* ✔ **Line 0 is the bottom one**: XLVDT grows with the point (333 nm steps) and YLVDT with the line; rows turned here.
  ✔ The points span the scan size from the first to the last (XLVDT 4.0024 → 5.0024 µm for FastScanSize 1 µm): the
  frame is FastScanSize × n/(n−1) wide, its pixels centred on the points, around X/YOffset (the sensor's own zero
  differs from the offsets: XLVDT / YLVDT are kept as per-point values, *X sensor*, *Y sensor*, with the time of each
  curve from the first one and the trigger time).
* The grid: the approach (Ext) and retract (Ret) on a common Z sensor axis (linear interpolation, empty outside each
  curve's own range), the other parts (Away) left out; channels by short name (Defl, ZSnsr, Raw m; Cur A; Bias V…), the
  force Defl × SpringConstant added; the images attached as its topography.

## AFMWorkshop (`.csv` force curves: **verified**; `.zip` force maps and `.wsf` images: **experimental**)

YiSPM's own readers (`yispm/io/afmworkshop/`), written from the files and the descriptions of open-source readers
(afmformats, Gwyddion).  Example files: `Real file examples/AFMWorkshop` (afmformats' test data, MIT; see SOURCE.md).

* **Force-distance curves** (`.csv`, text, CRLF): `Force-Distance Curve`, then `File Format:<TAB>3` (2018, 2020) or
  `Software Version:<TAB>4.0.0.62` (2021), `Key:<TAB>value` lines (`Date` — "Wednesday, August 1, 2018" or "15 January
  2021" —, `Time` — "1:06:09 PM" or "13:11:45" —, `Mode` Single / Mapping, `Point`, `X, um`, `Y, um`; version 4 also
  `Light Lever Gain, mV/nm`, `Force Constant, nN/nm`, `Z Rate, nm/s`, `Z Retract, nm`, `Z Extend, nm`, the trigger and
  the hold at the surface), then comma-separated columns `Extend Z-Sense(nm), Extend T-B(V), Retract Z-Sense(nm),
  Retract T-B(V)` (or `… Force(nN)`).  Read as curves against the Z sensor (m; increasing towards the sample: the
  nanomechanical tools find the sample's end themselves); extend = forward, retract = backward.  ✔ In all four real
  files the retract is stored from the turning point back (its Z the extend's in reverse): it is reversed onto the
  extend's Z (a retract with Z values of its own keeps them).  The unit of a `Key, unit` goes into the value in the
  header kept (`Force Constant: 1.000000 nN/nm`).  The calibration — light lever gain *g* (mV/nm) and force constant
  *k* (nN/nm = N/m) — goes to the info as *Deflection sensitivity* 1/*g* (m/V) and *Spring constant* *k*, which the
  nanomechanical tools read, **unless it is 1**: the software writes 1 when it was not calibrated (the version 4
  example), as afmformats also assumes; T-B then stays in volts, with a note.
* **Force maps** (`.zip`): the software saves a map as one curve file per point (`Mode: Mapping`, `Point: n`, names like
  "FD Curve, Mapping, Point 12, 10_31_05, 01.02.2022.csv"); a zip archive of them (afmformats' convention) opens as the
  map.  The members `*.csv` of the archive, in any folder (`__MACOSX/` and hidden files left out); the curves sorted by
  their point numbers, placed on the grid their X and Y make (distinct values: positions closer than a quarter of the
  largest gap are one row or column), the top row the highest Y (**not checked**: the scanner's Y taken as upwards);
  points never measured empty; one row or column, or positions that make no grid: a line in the order of the points.
  All curves on a common Z axis (linear interpolation; empty outside each curve's own range).  The only example map is
  made of one curve repeated with round positions (afmformats' authors): it checks the archive and the placing, not a
  real map.  Detection: the first `.csv` member of the archive starts with `Force-Distance Curve` (read from the
  archive's first bytes); other zip archives are not claimed (one whose first `.csv` lies too far in is tried and
  refused with a message).
* **Text images** (`.wsf`), no example file: the first line the file's name, `Key: value` lines (`Pixels in X`,
  `Lines in Y`, `X Range` and `Y Range` in µm unless a unit is given, `Display Type` — `Z_DRIVE`, `Z_SENSE`, `Z_ERR`,
  `L-R`, `T-B`, `T+B`, `Z_PHASE`, `Z_AMPL`, `Aux ADC 1/2` —, `Units` sometimes), an empty line, then the rows of values.
  Without `Units`: nm for `Z_DRIVE` / `Z_SENSE`, mV for the others (as open-source readers assume).  The first row is
  taken as the top one (**not checked**).  **Example files are welcome.**

## Anfatec SXM software (`.txt` + `.int`, `*_Matrix.dat`, `.dat`): **verified** (scans, grids), single spectra **experimental**

YiSPM's own readers (`yispm/io/anfatec/`), written from the files, Anfatec's documentation
(https://www.anfatec.de/support/02_spm/sxm_softwaresupport.html and its online manual) and example script
(`DisplayIntFile.zip`), with the SXM viewer of Ex-libris on GitHub as a reference.  Example files:
`Real file examples/Anfatec` (Anfatec's examples and the Nanodrill project's test files; see SOURCE.md).

* **Parameter file** (`.txt`, cp1252, starts with `;ANFATEC Parameterfile` after an empty line): `key : value` lines,
  a `; comment` after a value (its unit: `Speed : 1 ; lines/sec`), `;` lines are comments.  Frame: `xPixel`, `yPixel`,
  `XScanRange` / `YScanRange` in `XPhysUnit` / `YPhysUnit` (µm or nm), centre `xCenter` / `yCenter` (same unit),
  `Angle` counter-clockwise (verified: the places of the points of a grid turn so — a −90° frame's lines run along
  the scanner's −Y).  `Date` is month/day/year (e.g. `05/08/2025` with `UTCDateTime : 2025/05/08`), `Time` 12-hour.
  Settings: `Bias` / `BiasPhysUnit` (mV), `SetPoint` / `SetPointPhysUnit`, `FeedBackModus` (`STM2`, `ncAFM R`…),
  `LockInFreq`, `LockInAmpl`, `LockInPhysAmpl` (nm), the dynamic mode's working frequency `dncFreq` and
  `Cantilever Q` (Info: *Resonance frequency (DNC working frequency)*, *Q factor* — the frequency shift
  deconvolution reads the first; within f0/Q of the resonance).
* **Images**: one `FileDescBegin … FileDescEnd` block per file — `FileName`, `Caption` (`TopoFwd`, `AmplitudeBwd`:
  the name and the direction), `Scale`, `PhysUnit`, `Offset`.  `.int`: `xPixel × yPixel` little-endian int32 (the
  vendor's script: "Lazarus Integer = 4 Byte signed"), no header; value = raw × Scale + Offset in PhysUnit.  **First
  row = top**, backward images as displayed: checked against the `.bmp` pictures the software writes next to them
  (topography of a 500 × 500 STM scan, physical values, each line levelled: correlation 0.97 as stored, −0.46 rows
  flipped, −0.41 columns flipped; forward 0.63 against −0.23).  A file shorter than the image: the rows not stored
  without data.
* **Spectrogram** (`FileDesc2Begin … FileDesc2End`, `DataType : Spectrogram`): `BytesPerPixel / BytesPerReading`
  int32 readings per pixel, read pixel after pixel, the sweep from `FileNameWavelengths` (unit
  `PhysUnitWavelengths`): **experimental** (no example file).  `AFMSpectrumDescBegin` blocks (optical spectra) are
  kept in the Info only.
* **Grid spectroscopy** (`<scan><signal>_Matrix.dat`, one file per signal; its block in the parameter file has the
  caption `X(U)-It_to_PC(100/100)` — spectroscopy, signal, size —, `HeaderCols : 3`, `HeaderRows : 2`, delays,
  slew rates): tab-separated text, LF; line 1 `time  dz  Bias` then each point's X, line 2 `s  nm  mV` then each
  point's Y (the scanner's X, Y in the scan's unit: the grid's centre is the frame's), then one line per sweep value:
  time, dz, bias, the signal at each point (in its image's PhysUnit: ~1e-9 for a current in A).  Points along the
  frame's X (fast direction), lines from the frame's top.  The grid's shape is found from the places (the first
  jump between two points ends a line) and checked with the caption; the rows and columns are turned so that the
  first row is the top one and the columns go left to right in the frame (whatever the order of the file).  A line
  of points opens as a line spectroscopy, one point as a curve, places that make no grid as one curve per point.
  Verified on a 100 × 100 X(U) grid (its first 7 sweep values kept in the example folder; the whole file is 51 MB).
* **Single spectra** (`.dat` by default; the extension and the delimiter can be chosen in the software; numbered
  `name0001.dat`): the same first columns `time, dz, Bias` then the signals, with a line of units if there is one —
  **experimental**: the layout is that of the grid files and of the vendor's example script (one header line, tabs,
  the signals from the 4th column); no single-spectrum file was available.  The swept column is the X (Bias in V;
  dz → *Z* in m; else time), the other changing header column a curve (Z(V) with the feedback on); units without a
  line of units: s, nm, mV, and the signals' from their names (Δf / Df / frequency: Hz; I, It…: A; Topo, Z: nm;
  amplitude, excitation, T-B: V; phase: °; else none), said in the Info.

## Less common formats (`yispm/io/others/`): **experimental**

YiSPM's own readers, written from the layouts of the formats (field order, byte positions, magic strings, scale
factors; each module of `yispm/io/others/` describes the layouts it reads) — no code of other programs is
included.  No example files were available: each reader was tested on synthetic files written after those layouts
(`tests/test_other_formats.py`); check on real files before relying on them.  They are not lines of the table of
*Help ▸ Supported File Formats* (user's wish) but listed by their extensions under it (`FileReader.listed`).

| Extensions | Format | Read as | Notes |
|---|---|---|---|
| `.asd` | ASD high-speed AFM | a movie per channel (topography, error, phase) | header versions 0, 1, 2; scaling assumed (converter span × sensitivities) |
| `.afm` | Assing AFM | image | detected by the file size (2·n² + 10) |
| `.asc` | Attocube Systems ASC | image | `# Daisy` text header, text values |
| `.bcr`, `.bcrf` | Image Metrology BCR / BCRF | image | int16 × bit2nm or float32; UTF-16 headers; void pixels without data |
| `.bii` | Burleigh BII | image | a bitmap with int16 heights; the scales after the data |
| `.img` | Burleigh IMG v2.1 | image | version 2.1 only (detected by version and size: WSxM `.img` unaffected) |
| `.txt`, `.bin` | Burleigh exported data | image | text or int16 binary |
| `.spm` | FemtoScan SPM | images | `\*Surface file list` (the Bruker reader no longer claims it) |
| `.txt` | FemtoScan text | image | |
| `.gsf` | Gwyddion Simple Field | image | float32, SI units |
| `.gwy` | Gwyddion native data | images, grids (volume data, curve maps), curves (graphs, spectra), XYZ surfaces as images | `GWYP` only (the old `GWYO` refused) |
| `.gxyzf` | Gwyddion XYZ data | images | on their grid, else interpolated linearly |
| `.hdf` | Psi HDF4 | image | compressed data refused |
| `.afm` | Hitachi AFM, new and old | image | |
| `.txt` + picture | Hitachi S-3700 / S-4800 SEM | image | grey level of the picture (Pillow) |
| `.pxp` | WaveMetrics IGOR packed experiment | images or curves | its version-5 waves, read by the `.ibw` reader |
| `.nao` | Nano-Solution / NanoObserver | images, spectra | archive versions 1.23 and 1.33 |
| `.xml` | Nanoscan XML | images; curves for a sweep of one line, a curve per line for several lines with two axes or more | images from the bottom line, a stopped scan's missing pixels without data; sweeps from the first axis's start in steps of (stop − start) / points, the lines from the second axis's start to its stop; `instrumental_parameters` groups listed as "Group: name", `<name>_unit` after its value |
| `.nstdat` | NanoScanTech | images (3d), curves (2d), spectral maps as grids (4d) | |
| `.001`… | Veeco Nanoscope II | image | `Data_File_Type 7` |
| `.spm` | NanoSystem profilometry | image | flagged pixels without data |
| `.spm` | Nanotop SPM | image | detected by the file size (512 + 2·columns·rows) |
| `.nc` | GSXM NetCDF | images, or a grid for evenly spaced layers or times | classic and 64-bit-offset NetCDF |
| `.sph`, `.spp`, `.001`…, `.txt` | Shimadzu, binary and ASCII | image | |
| `.hdr` + `.dat` | Unisoku | image | opening the `.dat` finds its `.hdr` too |
| `.1fl`, `.tfr` | LF STM maps (a laboratory's format) | a grid against the bias (`.1fl`), an image (`.tfr`) | header fields at fixed offsets, uint16 raw counts from byte 2112; the line order and an evenly spaced bias assumed |
| `.uds`, `.apws`, `.scplot` | UDS data files of an analysis program: data, workspace archives, plots (only their extensions listed in the program) | (layers, rows, columns): an image (one layer) or a grid against the first axis; (curves, points): curves; complex values: real and imaginary parts | the older binary `.uds` (text header up to `:HEADER_END:`, then the raw array) read without anything else; the HDF5 ones (`raw_data`, `axes/<k>` with `values`, `label`, `units`; `.apws`: `items/<n>/payload`; `.scplot`: `arrays/axes_<i>/artist_<j>`) through `h5py` (among the requirements); rows stored from the bottom up, turned top-first |

Formats of that list already read by YiSPM were not added again: Veeco Nanoscope III (the Bruker
NanoScope reader), Nanosurf NID and IGOR binary waves version 5 (`.ibw`).  Three of them are lines of their vendor's
row of *Help ▸ Supported File Formats* instead (user's wish, 2026-12-11): Nanosurf EZD and PLT (see the Nanosurf
section) and Park Systems PS-PPT (the Park Systems section); their readers stay experimental.

## Arrays and pictures (`yispm/io/general/`)

* **NumPy** `.npy` / `.npz`: read with NumPy itself, never unpickling (an array of objects is refused).
* **MATLAB** `.mat`, versions 5 to 7.2: YiSPM's own reader of the published level 5 layout (`yispm/io/general/matlab.py`
  describes it: 128-byte header, tagged data elements, compressed elements, matrices of numbers, texts, structures,
  cells); sparse matrices and objects are left out; version 7.3 files (HDF5) are recognised and refused with a hint.
  Checked against files written by SciPy (`tests/test_general_formats.py`).
* **Pictures**: read by Qt (PNG, JPEG, TIFF, BMP, WebP, GIF; the EXIF orientation applied; 16 bits kept); TIFFs of
  32- or 64-bit numbers, one per pixel, uncompressed, read by YiSPM's own strip reader (exact values).

## This program: sessions (`.yisession`), saved windows (`.yidata`) and movies (`.mpp`)

Written by `File ▸ Session ▸ Save` (`core/session.py`): an index file
and a folder `Name_files` beside it with one data file per window.

* `Name.yisession`: UTF-8 JSON — `program`, `program_version`,
  `format_version` (1), `saved`, `files_folder`, `active_window`, `windows`
  (per window: `title`, `kind`, `file`, `metadata_file`, `source_file`,
  `source_format`, `geometry` [x, y, width, height] in the workspace,
  `minimized`, `maximized`) and `preview` (base64 JPG of the workspace).
* `Name_files/NN name.yidata`: NumPy `.npz` archive (zip, deflate) written
  by `core/serialize.py`: the entry `__json__` (UTF-8 JSON: the dataset with
  every field of the data model, the complete file header, and under
  `extra.state` the window's `view_state()`), the other entries the arrays.
  Never pickle.  Recognised by `io/native.py` (zip whose first entry is
  `__json__`), so it opens alone with File ▸ Open / the browser.
* `Name_files/NN name.json`: the same header, standard values, channels and
  settings as readable text (arrays of more than 64 values summarised); not
  read back.

A newer `format_version` than the program knows is refused with a message;
a damaged window file is reported and skipped.

### Data matrices saved by File ▸ Save As

Plain UTF-8 text.  With header: `# Key: value` lines — the first one is
`# YiSPM data matrix`, then source file, format, processing,
`Channel`, `Width`, `Height`, the X/Y ranges, `Value units`, size — followed
by the tab-separated matrix (first row = top of the picture, first column =
left; 9 significant digits, `nan` for points without data).  Without header:
only the matrix.  `io/native.py` reads the files with a header back
(`Width`/`Height` with the same length unit give the frame size; otherwise,
e.g. line-spectroscopy maps of distance × bias, the image is in pixels).
Gwyddion's "ASCII data matrix" exports, which use the same keys, are read too
(not yet checked on a real Gwyddion file).

`.yidata` files written by *SPM processed data* have the layout above, with
the processed data in the dataset and `extra.processing` / `extra.saved_from`
next to `extra.state`.

### Movies (`.mpp`)

Written by Image tool bar ▸ *Movie* (OK of *Create movie from images*), File ▸
Save As ▸ *Movie* and, for movie windows, by sessions (`Name_files/NN name.mpp`
instead of `.yidata`).  The layout of an `.yidata` file, the dataset being a
`MovieData` (`core/data.py`): an image dataset whose channels are the frames
in the order played (all of one shape; channel `meta`: `Frame` — where it came
from —, `Frame size`, its `Processing`, `Resampled` for a frame of another
number of pixels), the first frame's scan frame (`x_size`, `y_size`, offsets,
`axes`...) and `frame_delay` (seconds between frames); `extra.state` is the
movie window's settings (frame shown, processing applied to every frame,
colours, `frame_delay`, `loop`).  Recognised by `io/native.py` (the `.mpp`
name and the archive above).  WSxM's own `.mpp` movies are another,
undocumented format: they are not read (File ▸ Open says so).

## HDF5 / NeXus (`.nxs`, `.h5`, `.hdf5`, `.nx5`): written by this program, read back (**verified**); other programs' NXdata **experimental**

Written by File ▸ Save As ▸ *HDF5 / NeXus*, File ▸ Batch Export and the routines' *Save data* block (Format) — an
option beside `.yidata`, which stays the program's own format (only it keeps a window's look).  `io/nexus.py`, from the
published NeXus conventions (NXentry, NXdata `signal` / `auxiliary_signals` / `axes` / `<axis>_indices`,
`<signal>_errors`, NXprocess, NXnote, NXcollection).  Strings are variable-length UTF-8; arrays of more than 4096 values
are compressed (gzip 4, shuffle: lossless); values are float64 as the program keeps them.

```
/                        @NX_class=NXroot @default=entry @creator="YiSPM <version>" @file_time @file_name
                         @HDF5_Version @h5py_version
/entry                   NXentry @default=data
  title                  the window's name
  program_name           "YiSPM" @version
  source_file            the file the data were read from
  source_format          what it was (e.g. "Grid spectroscopy")
  data                   NXdata (below)
  data_2, data_3…        NXdata: curves whose sweep differs from the first curve's
  topography             NXdata: a grid's topography (an image, as below)
  parameters             NXdata: a grid's values per point, on its x and y (hard links to /entry/data/x, y)
  positions              a grid's tip positions [rows, columns, 2: x, y] @units=m (rows as the data)
  sample_position        curves: the tip's place (x, y) @units=m
  process                NXprocess: program, version, date, steps (one per step), notes (NXnote: the steps as text)
  info                   NXcollection: the file's summary (bias, setpoint, date…) as attributes
  original_header        NXcollection: the file's header (a group per section, an attribute per value — values longer
                         than 16000 characters shortened there —); header_json: the whole header as JSON
  yispm                  NXcollection: layout_json, info_json — how the program rebuilds the dataset exactly (the
                         class, its frame, each channel's name, unit, direction, notes and array); other programs need
                         not read it
```

The arrays of `/entry/data` (each with `@units` and `@long_name`, the channel's label; `@direction` forward / backward;
names from the labels, letters and digits — Greek letters by their names: `Delta`, `mu` —, made unique):

| Data | Arrays | `@axes` |
|---|---|---|
| image (scan) | one per channel [y, x], **row 0 = the bottom row** (y rising); `@x_offset`, `@y_offset` (the frame's centre on the scanner, m), `@angle` (scan rotation, degrees counter-clockwise) | `y`, `x`: pixel centres from the frame's left / bottom edges (+ the origin of a recalibration), in `xy_unit` |
| image on axes of its own (curves turned into an image) | one per channel [y, x], row 0 = the first value of its y axis | its two axes (their names, units, values) |
| curves | one per channel [points] | the sweep (e.g. `Bias`) |
| grid spectroscopy | one per channel [y, x, sweep], row 0 = the bottom row; `@x_offset`, `@y_offset`, `@angle` | `y`, `x` (pixel centres, m; indices for a frame without size), the sweep with its values as recorded (uneven steps kept) |
| line spectroscopy, gate dependent STS | one per channel [point, sweep] | the line's own axis — its `line_axis` (e.g. `Gate` in V, uneven) or the distance along the tip positions (m), else the point's index — and the sweep |
| movie | `frames` [frame, y, x] (rows as images); `frame_names` (the frames' names); `@frame_delay` (s) | `frame`, `y`, `x` |

A channel σ(X) or "X error" (fit and KPFM maps) next to its channel X is written as `<X>_errors` (NeXus's
uncertainty of X) and left out of `@auxiliary_signals`; read back as the channel it was.

Read (`NexusReader`, the extensions above and the HDF5 signature): a file written by this program from
`/entry/yispm/layout_json` — the dataset as it was saved (classes, frames, channels, axes, header, summary; the window's
look is not in the file: it opens with the program's default look).  Another program's file: each NXentry's NXdata
(its `@default`, else the first), its `@signal` (or the older convention, the array with `@signal=1`), `@axes` (a list
or "a:b"; "." for none; bin edges turned into centres) and its `@auxiliary_signals` of the same shape: 1D → curves,
2D → an image (rows turned top first when y rises; a scan when both axes are lengths: m, mm, µm, nm, pm, Å), 3D → a grid
[y, x, sweep].

