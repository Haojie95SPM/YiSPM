# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Settings...: how data are shown by default.

:class:`RepresentationSettings` holds the options (saved in the program's
settings); :func:`current` gives the ones in use, which the data windows
read when they are created.  :class:`RepresentationDialog` is the window
with three tabs.

Options that act now: ask before discarding processed windows, the language of the windows (:mod:`.language`), browser
file
type and preview filters, the colours of the spectra's curves in the browser's previews (user's wish), interpolation, colour scale bar shown, the palette
folder (the one source of the colour maps, also Palette Settings ▸ Selected
Folder) and the default palette, relative Z of topography images with its
auto Z-scale, palette range of grid "movies", opening files that hold
several images, and the profiles on images (width and colours of the lines,
influence radius, autotile of Multiple profile) and the two-colour flooding, and the Preview Cache (user's wish: the
Data Browser's previews kept on disk, the background scanner of watched folders — :mod:`.preview_cache`; the main
window applies them).  The others (
extracting frames, rotation, the measuring cross of profiles) are kept for the
tools that will use them.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..io import registry
from . import colormaps, language, preview_cache
from .colormaps import DEFAULT_COLORMAP, colormap_names, lookup_table
from .palettes import DEFAULT_FOLDER, palette_files, read_palette
from .preview_cache import DEFAULT_MAX_MB, SCAN_ORDERS
from .thumbnails import DEFAULT_CURVE_COLOURS

INTERPOLATIONS = {"none": "None", "linear": "Linear", "spline": "Spline"}
RELATIVE_Z = {"auto": "Auto", "always": "Always", "never": "Never"}
Z_FITS = {"maximum": "Fit to maximum", "center": "Fit to center", "minimum": "Fit to minimum"}
MOVIE_PALETTES = {"frame": "Fit to frame Max/Min values", "movie": "Fit to movie Max/Min values"}
MULTIPLE_IMAGES = {"one_window": "Load in one window",
                   "extract": "Extract and load (one window per image)",
                   "ask": "Ask"}
LOOK_FOR = {"maximum": "Maximum", "minimum": "Minimum", "average": "Average"}
THUMBNAIL_FILTERS = ("plane", "flatten", "equalize", "derivative", "reverse")
FONT_SIZES = (7, 24)  # Program font: its sizes (points)
FONT_SAMPLE = "Bias 0.85 V, set point 120 pA — 6.4 nm × 6.4 nm"
# Preview Cache: the ranges of its numbers (MB, ms, min)
CACHE_LIMITS = {"preview_cache_mb": (16, 1_000_000), "scan_delay_ms": (0, 60_000), "scan_pause_min": (1, 1440)}
ACTIVE_PROFILE_COLOUR = (40, 252, 80)
DEFAULT_PROFILE_COLOUR = (150, 190, 255)
# File Types (user's wish): the file types the program ignores — at first the JPEG pictures (photos, pictures saved
# next to the data); "Pictures": those the Picture reader alone reads (*.tif / *.tiff are also TIFF data: not among
# them)
DEFAULT_IGNORED = ("*.jpeg", "*.jpg")
PICTURE_TYPES = ("*.bmp", "*.gif", "*.jpeg", "*.jpg", "*.png", "*.webp")
_GROUP = "representation"


def file_type_key(pattern: str) -> str:
    """The order of the file types (the File Types tab's, the settings'): by their extension."""
    return pattern.lstrip("*.").lower()


@dataclasses.dataclass
class RepresentationSettings:
    # General
    ask_discard: bool = False
    language: str = "en"        # the language of the program's windows (user's wish: :mod:`.language`)
    program_font: str = ""      # the font family of the whole program ("": the system's; user's wish)
    program_font_size: int = 0  # its size in points (0: the system's)
    browser_file_type: str = "All Supported Files"  # a "File Type" entry of the data browser
    thumbnail_filters: dict[str, bool] = dataclasses.field(
        default_factory=lambda: {"plane": True, "flatten": False, "equalize": False,
                                 "derivative": False, "reverse": False})
    # The curves of the spectra's previews in the data browser (user's wish): the curve (forward sweep) and the second
    # curve (backward sweep) — blue and orange at first
    preview_curve_colour: tuple[int, int, int] = DEFAULT_CURVE_COLOURS[0]
    preview_second_colour: tuple[int, int, int] = DEFAULT_CURVE_COLOURS[1]
    # File Types (user's wish): the file types ignored — not listed by the data browser, left out of File ▸ Open's
    # filters and of the folders routines read (a file of one opened on its own still opens)
    ignored_file_types: list[str] = dataclasses.field(default_factory=lambda: list(DEFAULT_IGNORED))
    # Image & Movie
    interpolation: str = "linear"
    show_scale_bar: bool = True
    default_palette: str = DEFAULT_COLORMAP  # a palette of the palette folder (its name)
    palette_folder: str = ""  # the one folder of colour maps ("": the program's palettes folder)
    two_colour_flooding: bool = False
    relative_z: str = "auto"
    movie_palette: str = "frame"  # each map its own range ("movie": one range for every bias)
    add_parameter_layers: bool = True
    reduce_corners: bool = False
    multiple_images: str = "one_window"
    z_fit: str = "minimum"
    # Profile
    profile_line_width: int = 3
    cross_width: int = 3
    cross_size: int = 7
    last_point_button: str = "right"
    influence_radius: bool = False
    show_selected_points: bool = False
    look_for: str = "maximum"
    radius: int = 4
    active_profile_colour: tuple[int, int, int] = ACTIVE_PROFILE_COLOUR
    default_profile_colour: tuple[int, int, int] = DEFAULT_PROFILE_COLOUR
    autotile_profiles: bool = False
    # Preview Cache (user's wish): the Data Browser's previews kept on disk, drawn in the background (.preview_cache)
    preview_disk_cache: bool = False  # (unticked at first, user's wish)
    preview_cache_folder: str = ""  # "": the user's local cache folder (preview_cache.default_folder)
    preview_cache_mb: int = DEFAULT_MAX_MB
    scan_enabled: bool = False
    scan_folders: list[str] = dataclasses.field(default_factory=list)  # the watched folders
    scan_subfolders: bool = True
    scan_order: str = "newest"
    scan_delay_ms: int = 200      # pause between two files drawn
    scan_pause_min: int = 30      # the watched folders looked at again after this long
    scan_skip_online: bool = True  # files kept only online (OneDrive...): left out

    # -- saving ----------------------------------------------------------------
    @classmethod
    def load(cls, settings: QtCore.QSettings) -> "RepresentationSettings":
        """The settings saved in ``settings`` (defaults for the missing ones)."""
        result = cls()
        for field in dataclasses.fields(cls):
            key = f"{_GROUP}/{field.name}"
            if not settings.contains(key):
                continue
            default = getattr(result, field.name)
            value = settings.value(key)
            try:
                if isinstance(default, bool):
                    value = value if isinstance(value, bool) else str(value).lower() in ("true", "1", "yes")
                elif isinstance(default, int):
                    value = int(value)
                elif isinstance(default, tuple):
                    value = tuple(int(v) for v in (value if isinstance(value, (list, tuple)) else str(value).split(",")))
                    if len(value) != 3:
                        continue
                elif isinstance(default, dict):
                    names = value if isinstance(value, (list, tuple)) else [v for v in str(value).split(",") if v]
                    value = {name: name in names for name in THUMBNAIL_FILTERS}
                elif isinstance(default, list):  # (folders: one per line)
                    items = value if isinstance(value, (list, tuple)) else str(value or "").split("\n")
                    value = [str(v) for v in items if str(v)]
                else:
                    value = str(value)
            except (TypeError, ValueError):
                continue
            setattr(result, field.name, value)
        return result.checked()

    def save(self, settings: QtCore.QSettings) -> None:
        for field in dataclasses.fields(self):
            value = getattr(self, field.name)
            if isinstance(value, tuple):
                value = ",".join(str(v) for v in value)
            elif isinstance(value, dict):
                value = ",".join(name for name, on in value.items() if on)
            elif isinstance(value, list):
                value = "\n".join(str(v) for v in value)
            settings.setValue(f"{_GROUP}/{field.name}", value)

    def checked(self) -> "RepresentationSettings":
        """The same settings with unknown choices replaced by the defaults."""
        default = RepresentationSettings()
        for name, choices in (("interpolation", INTERPOLATIONS), ("relative_z", RELATIVE_Z), ("z_fit", Z_FITS),
                              ("movie_palette", MOVIE_PALETTES), ("multiple_images", MULTIPLE_IMAGES),
                              ("look_for", LOOK_FOR), ("scan_order", SCAN_ORDERS)):
            if getattr(self, name) not in choices:
                setattr(self, name, getattr(default, name))
        if self.last_point_button not in ("right", "left"):
            self.last_point_button = "right"
        if self.language not in language.CODES:
            self.language = language.DEFAULT
        for name, (low, high) in CACHE_LIMITS.items():
            setattr(self, name, min(max(int(getattr(self, name)), low), high))
        if self.program_font_size:
            self.program_font_size = min(max(int(self.program_font_size), FONT_SIZES[0]), FONT_SIZES[1])
        self.ignored_file_types = sorted({str(p).strip().lower() for p in self.ignored_file_types if str(p).strip()},
                                         key=file_type_key)
        return self

    # -- what the options mean for the windows --------------------------------
    def preview_curves(self) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
        """The colours of a spectrum's curves in the data browser's previews: (the curve — forward —, the backward
        sweep)."""
        return tuple(self.preview_curve_colour), tuple(self.preview_second_colour)

    def palette_name(self) -> str:
        """The colour map of new windows: a palette of the palette folder (for a *.lut file saved as the
        default palette by an older version: the palette of that name), else the default map."""
        palette = self.default_palette
        if palette.lower().endswith(".lut"):
            palette = Path(palette).stem
        return palette if palette in colormap_names() else DEFAULT_COLORMAP

    def relative_z_for(self, unit: str, history: list[str]) -> bool:
        """Whether an image with values in ``unit``, after ``history`` (names of the steps), is shown
        with relative Z.

        "Auto": topography (heights in metres), unless derived (Derivative, Derivative advanced,
        Matrix convolution: derivatives, Laplacian...) or equalized.
        """
        if self.relative_z == "never" or "equalize" in history:
            return False
        if self.relative_z == "always":
            return True
        return unit == "m" and not {"derivative", "derivative_advanced", "convolution"} & set(history)


_CURRENT = RepresentationSettings()


def current() -> RepresentationSettings:
    """The settings in use (set by the main window from the saved ones)."""
    return _CURRENT


def set_current(settings: RepresentationSettings) -> None:
    """Use ``settings`` (the colour maps then come from its palette folder, the file types it ignores are left out of
    the lists of supported files)."""
    global _CURRENT
    _CURRENT = settings
    colormaps.use_palette_folder(settings.palette_folder)
    registry.set_ignored_patterns(settings.ignored_file_types)


_SYSTEM_FONT: QtGui.QFont | None = None  # the program's font before any was chosen (the system's)


def program_font(settings: RepresentationSettings) -> QtGui.QFont:
    """The font of the whole program (Settings ▸ Program font, user's wish): the system's, with the
    family and the size chosen."""
    global _SYSTEM_FONT
    if _SYSTEM_FONT is None:
        _SYSTEM_FONT = QtGui.QFont(QtWidgets.QApplication.font())
    font = QtGui.QFont(_SYSTEM_FONT)
    if settings.program_font:
        font.setFamily(settings.program_font)
    if settings.program_font_size > 0:
        font.setPointSize(int(settings.program_font_size))
    return font


def apply_program_font(settings: RepresentationSettings) -> None:
    """Every window of the program in :func:`program_font` from now on (the open ones too: menus, tool bars, panels,
    dialogs — the axes and texts of the plots keep their own fonts, set in their drawn settings)."""
    if QtWidgets.QApplication.instance() is None:
        return
    font = program_font(settings)
    if font != QtWidgets.QApplication.font():
        QtWidgets.QApplication.setFont(font)


def set_palette_folder(folder: str, store: QtCore.QSettings | None = None) -> None:
    """The palette folder chosen in Palette Settings (Selected Folder): the same setting as here; saved."""
    settings = dataclasses.replace(current(), palette_folder="" if Path(folder) == DEFAULT_FOLDER else str(folder))
    set_current(settings)
    settings.save(store if store is not None else QtCore.QSettings())


# ------------------------------------------------------------------------ dialog
def _radio_group(box: QtWidgets.QGroupBox, choices: dict[str, str]) -> dict[str, QtWidgets.QRadioButton]:
    """Radio buttons with the text on the left."""
    grid = QtWidgets.QGridLayout(box)
    grid.setColumnStretch(0, 1)
    buttons = {}
    group = QtWidgets.QButtonGroup(box)
    for row, (key, text) in enumerate(choices.items()):
        button = QtWidgets.QRadioButton()
        label = QtWidgets.QLabel(text)
        label.setBuddy(button)
        grid.addWidget(label, row, 0)
        grid.addWidget(button, row, 1, QtCore.Qt.AlignmentFlag.AlignRight)
        group.addButton(button)
        buttons[key] = button
    return buttons


def _checked(buttons: dict[str, QtWidgets.QRadioButton], default: str) -> str:
    return next((key for key, button in buttons.items() if button.isChecked()), default)


def _right_check(text: str) -> tuple[QtWidgets.QWidget, QtWidgets.QCheckBox]:
    """A check box with its text on the left."""
    row = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    box = QtWidgets.QCheckBox()
    label = QtWidgets.QLabel(text)
    label.setBuddy(box)
    layout.addWidget(label, 1)
    layout.addWidget(box)
    return row, box


def colour_dialog(initial: QtGui.QColor, parent: QtWidgets.QWidget | None, title: str) -> QtWidgets.QColorDialog:
    """Qt's colour window with the program's look: white background, standard controls."""
    dialog = QtWidgets.QColorDialog(initial, parent)
    dialog.setWindowTitle(title)
    palette = dialog.palette()
    palette.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("white"))
    dialog.setPalette(palette)
    dialog.setAutoFillBackground(True)
    return dialog


class ColourButton(QtWidgets.QPushButton):
    """A colour swatch; click it to choose another colour (in a window titled ``title``)."""

    colour_changed = QtCore.Signal(tuple)  # (r, g, b) chosen by the user

    def __init__(self, colour: tuple[int, int, int], title: str = "Profile colour"):
        super().__init__()
        self.setObjectName("colourSwatch")
        self.setFixedSize(46, 20)
        self.setToolTip("Click to choose the colour")
        self.title = title
        self.clicked.connect(self._choose)
        self.set_colour(colour)

    def set_colour(self, colour) -> None:
        self.colour = tuple(int(v) for v in colour)
        # Scoped to this button: a style sheet without a selector would also apply to the
        # colour window opened from it (it painted the whole window in the swatch colour).
        self.setStyleSheet(f"QPushButton#colourSwatch {{ background-color: rgb{self.colour}; "
                           "border: 1px solid #8a8a8a; border-radius: 3px; }")

    def _choose(self) -> None:
        dialog = colour_dialog(QtGui.QColor(*self.colour), self.window(), self.title)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            chosen = dialog.selectedColor()
            self.set_colour((chosen.red(), chosen.green(), chosen.blue()))
            self.colour_changed.emit(self.colour)
        dialog.deleteLater()


def palette_preview(table, width: int = 120, height: int = 14) -> QtGui.QPixmap:
    """A horizontal strip of a colour table (256 × 3) or of the colour map of that name."""
    table = lookup_table(table) if isinstance(table, str) else table
    picked = table[(np.arange(width) * (len(table) - 1) // max(width - 1, 1))]
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    for x, (r, g, b) in enumerate(picked[:, :3]):
        for y in range(height):
            image.setPixelColor(x, y, QtGui.QColor(int(r), int(g), int(b)))
    return QtGui.QPixmap.fromImage(image)


NOT_YET = " (kept for a tool that is not available yet)"

HELP_TEXT = """
<h3>Settings</h3>
<p><b>General Settings</b></p>
<ul>
<li><b>Ask before discarding modified files</b>: closing a window whose data were processed
(plane, flatten, normalisation, average of sweeps...) or quitting the program asks first.</li>
<li><b>Language</b>: the language of the program's windows — English (default), Español, 简体中文 (Simplified
Chinese), Français, Deutsch, Suomi, हिन्दी (Hindi), Português (Brasil), 日本語 (Japanese), 한국어 (Korean), Čeština
(Czech), Italiano, Русский (Russian), Polski (Polish), العربية (Arabic), Қазақша (Kazakh), తెలుగు (Telugu), Tiếng
Việt (Vietnamese), Nederlands (Dutch), Українська (Ukrainian), Ελληνικά (Greek), ไทย (Thai), Română (Romanian),
Svenska (Swedish) or Magyar (Hungarian): menus, buttons, labels, titles and tabs change at once, in the open windows
too.  The user manual follows in Spanish and Simplified Chinese (in English with the other languages).  The tooltips,
the lists of choices and the data (names, units, values) stay as they are, and so do the names and symbols of science
(BCS, dI/dV, FFT…).</li>
<li><b>Program font</b>: the family and the size of the texts of every window — menus, tool bars, panels, dialogs —
or the system's (the axes and texts of plots keep their own, set in their drawn settings).</li>
<li><b>Default extension for browser</b>: the File Type shown by the data browser when it opens.</li>
<li><b>Filters for thumbnails</b>: processing ticked in the browser when it opens (previews, and
images loaded from the browser).</li>
<li><b>Curves of the previews</b>: the colours of the spectra drawn in the browser's previews — <i>Curve</i>: a
spectrum's curve (its forward sweep), blue at first; <i>Second curve</i>: its backward sweep when it has one, orange at
first.  <i>Default colors</i> goes back to these.</li>
</ul>
<p><b>File Types</b>: the supported file types the program ignores (ticked) — at first the JPEG pictures
(*.jpg, *.jpeg), often saved next to the data.  The data browser does not list them (only its File Type <i>All
Files</i> does), File ▸ Open leaves them out of its supported files, the background scanner draws no preview of them and
a routine reading every file of a folder skips them (unless its mask names the type, e.g. *.jpg).  A file of an ignored
type still opens when chosen on its own.  <i>Read as</i>: the formats of the files of a type (ignoring *.dat leaves out
all of them); <i>Search</i> finds a type or a format; <i>JPEG only (default)</i>, <i>Pictures</i> (the pictures read
only as pictures: *.bmp, *.gif, *.jpeg, *.jpg, *.png, *.webp) and <i>None</i> tick those at once.</p>
<p><b>Image &amp; Movie Settings</b></p>
<ul>
<li><b>Interpolation method</b> of maps on screen and in copies/pictures: <i>None</i> shows every data
point as a sharp block; <i>Linear</i> joins neighbouring points with straight lines; <i>Spline</i>
with cubic curves.</li>
<li><b>Show scalebar by default</b>: the colour scale bar next to new maps (each window: Image tool
bar ▸ Colour bar).</li>
<li><b>Palette folder</b>: the one folder all the colour maps come from (*.lut palettes, of this program or
classic ones), the same as the <i>Selected Folder</i> of Palette Settings; <i>Default</i>: the program's palettes
folder, which holds its own colour maps.  A map's colours are changed with Palette Settings (Image tool bar).</li>
<li><b>Default palette</b>: colour map of new windows (a palette of the palette folder).</li>
<li><b>Relative Z value</b>: show image values relative to their minimum, centre or maximum
(<b>Auto Z-Scale</b>). <i>Auto</i>: topography (heights) only; <i>Always</i>: every image;
<i>Never</i>: values as measured.  The processing bar says so; data saved as SPM files keep the
measured values.</li>
<li><b>Palette range</b> (grid spectroscopy maps): colour scale from the minimum and
maximum of the shown map (<i>frame</i>) or of all sweep values (<i>movie</i>, the same scale for
every bias).  Grid and line maps leave out the 0.5 % most extreme values, so that a single spike
does not turn the map black; STM/AFM images use their exact minimum and maximum.</li>
<li><b>Action when opening multiple image files</b> (files with several channels): one window with a
channel box, one window per image (without writing files), or ask.</li>
<li><b>Flooding ▸ Use two colors palette</b>: the Flooded picture shows the regions in blue on white instead
of blue over the image.  Extracting frames and rotation settings are kept for those tools (not available yet).</li>
</ul>
<p><b>Profile Settings</b> (Image tool bar ▸ Profile, Multiple profile): <i>Width lines on image</i> and
the colours of the lines (<i>active</i>: the line being drawn; <i>default</i>: the lines of the profiles
open); <i>Influence radius</i>: each point of a profile takes the maximum, minimum or average of the pixels
within the radius (in pixels) — e.g. the tops of the atoms along a row — and <i>Show selected points</i>
marks the pixels taken; <i>Autotile for multiple profiles</i>: the windows tiled side by side after each
line of Multiple profile.  The end of a line is clicked with either button.  The measuring cross settings
wait for measurements on profiles (not available yet).</p>
<p><b>Preview Cache</b> (the Data Browser): <i>Keep the previews on disk</i> (unticked at first) — each preview drawn
is saved in the
<i>cache folder</i> (by default the user's local cache folder, not synchronised), so a folder seen before shows at once,
also after a restart; a file changed, other preview options, another palette or other curve colours: drawn again.  <i>Largest size</i>:
beyond it the previews used longest ago are removed.  <i>Clean</i> removes the previews of files gone or changed;
<i>Re-render all</i> removes every preview (drawn again when shown).  <i>Background scanner</i>: draws the previews of
the <i>watched folders</i> (and their subfolders) in the background, at the lowest priority, one file at a time with
the pause chosen between two, then looks again for new files after the time chosen — with the browser's preview
options and size and the default palette; files kept only online (OneDrive...) are left out unless unticked (reading
one downloads it).  Nothing in the cache is needed: deleting it only means drawing the previews again.</p>
"""


class RepresentationDialog(QtWidgets.QDialog):
    """The Settings window: General / File Types / Image & Movie / Profile / Preview Cache;
    ``scanner``: the background scanner whose state the Preview Cache tab shows
    (:class:`.preview_cache.PreviewScanner`)."""

    def __init__(self, settings: RepresentationSettings, file_types: list[str], parent=None, scanner=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self._initial = settings
        self._scanner = scanner
        self.tabs = tabs = QtWidgets.QTabWidget()
        tabs.addTab(self._general_tab(file_types), "General Settings")
        tabs.addTab(self._file_types_tab(), "File Types")
        tabs.addTab(self._image_tab(), "Image && Movie Settings")
        tabs.addTab(self._profile_tab(), "Profile Settings")
        self.cache_tab = self._cache_tab()
        tabs.addTab(self.cache_tab, "Preview Cache")
        tabs.currentChanged.connect(self._tab_shown)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.helpRequested.connect(self.show_help)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)
        self.set_settings(settings)

    # -- tabs ------------------------------------------------------------------
    def _general_tab(self, file_types: list[str]) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        self.chk_ask = QtWidgets.QCheckBox("Ask before discarding modified files.")
        self.chk_ask.setToolTip("Ask before closing a window with processed data, or quitting with such windows")
        layout.addWidget(self.chk_ask)
        layout.addSpacing(16)
        # Language (user's wish): the program's windows in English, Spanish, Simplified Chinese, French or German
        language_row = QtWidgets.QHBoxLayout()
        language_row.addWidget(QtWidgets.QLabel("Language :"))
        self.combo_language = QtWidgets.QComboBox()
        for code, name in language.LANGUAGES:  # (each language in itself)
            self.combo_language.addItem(name, code)
        self.combo_language.setToolTip(
            "The language of the program's windows (menus, buttons, labels, titles); the user manual too in Spanish and "
            "Simplified Chinese. Tooltips and the data stay as they are.")
        language_row.addWidget(self.combo_language)
        language_row.addStretch(1)
        layout.addLayout(language_row)
        layout.addSpacing(16)
        # Program font (user's wish): the family and the size of every window's texts
        font_box = QtWidgets.QGroupBox("Program font :")
        font_grid = QtWidgets.QGridLayout(font_box)
        self.combo_font = QtWidgets.QFontComboBox()
        self.combo_font.setToolTip("The font of the menus, tool bars, panels and dialogs of the program (the axes and "
                                   "texts of the plots keep their own: Image / Curve drawn settings)")
        self.chk_font_default = QtWidgets.QCheckBox("The system's")
        self.spin_font_size = QtWidgets.QSpinBox()
        self.spin_font_size.setRange(*FONT_SIZES)
        self.spin_font_size.setSuffix(" pt")
        self.spin_font_size.setToolTip("The size of the program's texts, in points")
        self.chk_font_size_default = QtWidgets.QCheckBox("The system's")
        font_grid.addWidget(QtWidgets.QLabel("Family :"), 0, 0)
        font_grid.addWidget(self.combo_font, 0, 1)
        font_grid.addWidget(self.chk_font_default, 0, 2)
        font_grid.addWidget(QtWidgets.QLabel("Size :"), 1, 0)
        font_grid.addWidget(self.spin_font_size, 1, 1, QtCore.Qt.AlignmentFlag.AlignLeft)
        font_grid.addWidget(self.chk_font_size_default, 1, 2)
        self.label_font_sample = QtWidgets.QLabel(FONT_SAMPLE)
        self.label_font_sample.setToolTip("How the program's texts will look")
        font_grid.addWidget(self.label_font_sample, 2, 0, 1, 3)
        font_grid.setColumnStretch(1, 1)
        layout.addWidget(font_box)
        for widget in (self.chk_font_default, self.chk_font_size_default):
            widget.toggled.connect(self._update_font_sample)
        self.combo_font.currentFontChanged.connect(self._update_font_sample)
        self.spin_font_size.valueChanged.connect(self._update_font_sample)
        layout.addSpacing(16)
        layout.addWidget(QtWidgets.QLabel("Default extension for browser :"))
        self.combo_file_type = QtWidgets.QComboBox()
        self.combo_file_type.addItems(file_types)
        layout.addWidget(self.combo_file_type)
        layout.addSpacing(16)
        box = QtWidgets.QGroupBox("Filters for thumbnails :")
        box_layout = QtWidgets.QVBoxLayout(box)
        box_layout.setContentsMargins(40, 6, 6, 6)
        self.chk_filters = {}
        for key in THUMBNAIL_FILTERS:
            self.chk_filters[key] = QtWidgets.QCheckBox(key.capitalize())
            box_layout.addWidget(self.chk_filters[key])
        layout.addWidget(box)
        layout.addSpacing(16)
        # The curves of the spectra's previews in the data browser (user's wish)
        curves = QtWidgets.QGroupBox("Curves of the previews :")
        curves.setToolTip("The colours of the spectra drawn in the data browser's previews")
        curves_grid = QtWidgets.QGridLayout(curves)
        curves_grid.setContentsMargins(40, 6, 6, 6)
        self.btn_curve_colour = ColourButton(DEFAULT_CURVE_COLOURS[0], "Curve colour of the previews")
        self.btn_curve_colour.setToolTip("A spectrum's curve (its forward sweep) — click to choose the colour")
        self.btn_second_colour = ColourButton(DEFAULT_CURVE_COLOURS[1], "Second curve colour of the previews")
        self.btn_second_colour.setToolTip("A spectrum's second curve: its backward sweep, when it has one — click to "
                                          "choose the colour")
        curves_grid.addWidget(QtWidgets.QLabel("Curve :"), 0, 0)
        curves_grid.addWidget(self.btn_curve_colour, 0, 1)
        curves_grid.addWidget(QtWidgets.QLabel("Second curve (backward) :"), 1, 0)
        curves_grid.addWidget(self.btn_second_colour, 1, 1)
        reset = QtWidgets.QPushButton("Default colors")
        reset.setToolTip("Blue, the backward sweep orange")
        reset.clicked.connect(self._default_curve_colours)
        curves_grid.addWidget(reset, 1, 2)
        curves_grid.setColumnStretch(3, 1)
        layout.addWidget(curves)
        layout.addStretch(1)
        return page

    def _file_types_tab(self) -> QtWidgets.QWidget:
        """File Types (user's wish): the supported file types the program ignores, ticked — the JPEG pictures at
        first."""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        note = QtWidgets.QLabel(
            "Tick the file types the program ignores: the data browser does not list them, File ▸ Open leaves them out "
            "of its supported files, the background scanner draws no preview of them and routines reading every file "
            "of a folder skip them.  A file of an ignored type still opens when chosen on its own (All Files).")
        note.setWordWrap(True)
        layout.addWidget(note)
        search = QtWidgets.QHBoxLayout()
        search.addWidget(QtWidgets.QLabel("Search :"))
        self.edit_type_search = QtWidgets.QLineEdit()
        self.edit_type_search.setPlaceholderText("A file type or a format (e.g. jpg, picture, spectrum)")
        self.edit_type_search.setClearButtonEnabled(True)
        self.edit_type_search.textChanged.connect(self._filter_file_types)
        search.addWidget(self.edit_type_search, 1)
        layout.addLayout(search)
        self.tree_file_types = tree = QtWidgets.QTreeWidget()
        tree.setHeaderLabels(["Ignored file type", "Read as"])
        tree.setRootIsDecorated(False)
        tree.setUniformRowHeights(True)
        tree.setMinimumHeight(220)
        tree.setToolTip("Ticked: the files of this type are ignored")
        unchecked = QtCore.Qt.CheckState.Unchecked
        for pattern, formats in sorted(registry.pattern_formats(), key=lambda item: file_type_key(item[0])):
            item = QtWidgets.QTreeWidgetItem([pattern, ", ".join(formats)])
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, unchecked)
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, pattern)
            item.setToolTip(0, f"The files {pattern}" + ("  (?: any character; [0-9]: a digit)"
                                                          if any(c in pattern for c in "?[") else ""))
            item.setToolTip(1, f"The formats of the files {pattern}: ignoring the type leaves out all of them")
            tree.addTopLevelItem(item)
        header = tree.header()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        tree.itemChanged.connect(self._count_ignored)
        layout.addWidget(tree, 1)
        row = QtWidgets.QHBoxLayout()
        for text, tip, patterns in (
                ("JPEG only (default)", "Ignore the JPEG pictures only: " + ", ".join(DEFAULT_IGNORED), DEFAULT_IGNORED),
                ("Pictures", "Ignore the pictures read only as pictures: " + ", ".join(PICTURE_TYPES), PICTURE_TYPES),
                ("None", "Ignore no file type: every supported file listed", ())):
            button = QtWidgets.QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False, p=patterns: self.set_ignored_types(p))
            row.addWidget(button)
        row.addStretch(1)
        self.label_ignored = QtWidgets.QLabel()
        row.addWidget(self.label_ignored)
        layout.addLayout(row)
        return page

    def _type_items(self) -> list[QtWidgets.QTreeWidgetItem]:
        return [self.tree_file_types.topLevelItem(k) for k in range(self.tree_file_types.topLevelItemCount())]

    def set_ignored_types(self, patterns) -> None:
        """Tick the file types ``patterns`` (the others unticked)."""
        wanted = {str(p).lower() for p in patterns}
        checked, unchecked = QtCore.Qt.CheckState.Checked, QtCore.Qt.CheckState.Unchecked
        self.tree_file_types.blockSignals(True)
        for item in self._type_items():
            item.setCheckState(0, checked if item.data(0, QtCore.Qt.ItemDataRole.UserRole) in wanted else unchecked)
        self.tree_file_types.blockSignals(False)
        self._count_ignored()

    def ignored_types(self) -> list[str]:
        """The file types ticked, in the list's order."""
        return [item.data(0, QtCore.Qt.ItemDataRole.UserRole) for item in self._type_items()
                if item.checkState(0) == QtCore.Qt.CheckState.Checked]

    def _count_ignored(self, *_args) -> None:
        count, total = len(self.ignored_types()), self.tree_file_types.topLevelItemCount()
        self.label_ignored.setText(f"{count} of {total} file types ignored")

    def _filter_file_types(self, text: str) -> None:
        """Only the file types whose pattern or formats hold ``text`` shown."""
        text = text.strip().lower()
        for item in self._type_items():
            item.setHidden(bool(text) and text not in f"{item.text(0)} {item.text(1)}".lower())

    def _image_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        image = QtWidgets.QGroupBox("Image Settings")
        image_layout = QtWidgets.QVBoxLayout(image)
        interpolation = QtWidgets.QGroupBox("Interpolation method")
        self.radio_interpolation = _radio_group(interpolation, INTERPOLATIONS)
        image_layout.addWidget(interpolation)
        row, self.chk_scale_bar = _right_check("Show scalebar by default")
        image_layout.addWidget(row)
        folder = QtWidgets.QHBoxLayout()
        folder.addWidget(QtWidgets.QLabel("Palette folder :"))
        self.edit_palette_folder = QtWidgets.QLineEdit()
        self.edit_palette_folder.setReadOnly(True)
        self.edit_palette_folder.setToolTip("The folder all the colour maps come from (*.lut palettes, of this program "
                                            "or classic ones); the same folder as Palette Settings ▸ Selected Folder")
        folder.addWidget(self.edit_palette_folder, 1)
        browse = QtWidgets.QPushButton("Browse...")
        browse.setToolTip("Choose the palette folder (any folder of *.lut palettes)")
        browse.clicked.connect(self.browse_palette_folder)
        folder.addWidget(browse)
        default_folder = QtWidgets.QPushButton("Default")
        default_folder.setToolTip(f"The program's palettes folder ({DEFAULT_FOLDER})")
        default_folder.clicked.connect(lambda: self._set_palette_folder(""))
        folder.addWidget(default_folder)
        image_layout.addLayout(folder)
        palette = QtWidgets.QHBoxLayout()
        palette.addWidget(QtWidgets.QLabel("Default palette :"))
        self.combo_palette = QtWidgets.QComboBox()
        self.combo_palette.setEditable(False)
        self.combo_palette.setMaxVisibleItems(20)
        self.combo_palette.setToolTip("Colour map of new windows (a palette of the palette folder)")
        palette.addWidget(self.combo_palette, 1)
        image_layout.addLayout(palette)
        self._palette_folder = ""
        self._palette_paths: dict[str, Path] = {}
        self.palette_strip = QtWidgets.QLabel()
        self.palette_strip.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        image_layout.addWidget(self.palette_strip)
        self.combo_palette.currentIndexChanged.connect(self._update_palette_strip)
        flooding = QtWidgets.QGroupBox("Flooding")
        flooding_layout = QtWidgets.QVBoxLayout(flooding)
        row, self.chk_two_colours = _right_check("Use two colors palette")
        row.setToolTip("Flooding: the regions found in blue on white (two colours) instead of blue over the image")
        flooding_layout.addWidget(row)
        image_layout.addWidget(flooding)
        relative = QtWidgets.QGroupBox("Relative Z Value")
        relative.setToolTip("Auto: topography images (heights) relative; Always: every image; Never: as measured")
        self.radio_relative = _radio_group(relative, RELATIVE_Z)
        image_layout.addWidget(relative)
        layout.addWidget(image)

        movie = QtWidgets.QGroupBox("Movie Settings")
        movie_layout = QtWidgets.QVBoxLayout(movie)
        palette_range = QtWidgets.QGroupBox("Palette range")
        palette_range.setToolTip("Colour scale of grid spectroscopy maps: the shown map (frame) "
                                 "or all its sweep values (movie)")
        self.radio_movie = _radio_group(palette_range, MOVIE_PALETTES)
        movie_layout.addWidget(palette_range)
        self.chk_layers = QtWidgets.QCheckBox("Add existing parameter layers when extracting frames")
        self.chk_layers.setToolTip("Extracting frames of a movie" + NOT_YET)
        movie_layout.addWidget(self.chk_layers)
        layout.addWidget(movie)

        common = QtWidgets.QGroupBox("Common Settings")
        common_layout = QtWidgets.QVBoxLayout(common)
        row, self.chk_corners = _right_check("Reduce corners at rotation")
        row.setToolTip("Image rotation" + NOT_YET)
        common_layout.addWidget(row)
        multiple = QtWidgets.QHBoxLayout()
        multiple.addWidget(QtWidgets.QLabel("Action when opening Multiple Image files"))
        self.combo_multiple = QtWidgets.QComboBox()
        for key, text in MULTIPLE_IMAGES.items():
            self.combo_multiple.addItem(text, key)
        self.combo_multiple.setToolTip("Files holding several images (channels): one window with a channel box, "
                                       "one window per image, or ask")
        multiple.addWidget(self.combo_multiple)
        common_layout.addLayout(multiple)
        auto = QtWidgets.QGroupBox("Auto Z-Scale")
        auto_layout = QtWidgets.QVBoxLayout(auto)
        relative_images = QtWidgets.QGroupBox("Z-Relative Images")
        relative_images.setToolTip("Which value of a relative-Z image is shown as 0")
        self.radio_fit = _radio_group(relative_images, Z_FITS)
        auto_layout.addWidget(relative_images)
        common_layout.addWidget(auto)
        layout.addWidget(common)
        layout.addStretch(1)
        return page

    def _profile_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        page.setToolTip("Profiles drawn on images (Image tool bar ▸ Profile, Multiple profile)")
        layout = QtWidgets.QVBoxLayout(page)
        symbols = QtWidgets.QGroupBox("Measurement symbols width and size")
        grid = QtWidgets.QGridLayout(symbols)
        grid.setColumnStretch(0, 1)
        self.spin_line_width, self.spin_cross_width, self.spin_cross_size = (QtWidgets.QSpinBox() for _ in range(3))
        for row, (text, spin) in enumerate((("Width lines on image", self.spin_line_width),
                                            ("Measuring width cross on image", self.spin_cross_width),
                                            ("Measuring size cross on image", self.spin_cross_size))):
            spin.setRange(1, 50)
            grid.addWidget(QtWidgets.QLabel(text), row, 0)
            grid.addWidget(spin, row, 1)
        layout.addWidget(symbols)
        last = QtWidgets.QGroupBox("Last point with button")
        self.radio_last = _radio_group(last, {"right": "Right", "left": "Left"})
        layout.addWidget(last)
        influence = QtWidgets.QGroupBox("Influence radius")
        influence_layout = QtWidgets.QVBoxLayout(influence)
        self.chk_influence = QtWidgets.QCheckBox("Perform profile using influence radius")
        self.chk_selected_points = QtWidgets.QCheckBox("Show selected points")
        influence_layout.addWidget(self.chk_influence)
        influence_layout.addWidget(self.chk_selected_points)
        self.box_look_for = QtWidgets.QGroupBox("Look for")
        self.radio_look_for = _radio_group(self.box_look_for, LOOK_FOR)
        influence_layout.addWidget(self.box_look_for)
        radius = QtWidgets.QHBoxLayout()
        self.label_radius = QtWidgets.QLabel("Influence radius (matrix units) :")
        self.spin_radius = QtWidgets.QSpinBox()
        self.spin_radius.setRange(1, 100)
        radius.addWidget(self.label_radius, 1)
        radius.addWidget(self.spin_radius)
        influence_layout.addLayout(radius)
        self.chk_influence.toggled.connect(self._update_influence)
        layout.addWidget(influence)
        colours = QtWidgets.QGridLayout()
        self.btn_active_colour = ColourButton(ACTIVE_PROFILE_COLOUR)
        self.btn_default_colour = ColourButton(DEFAULT_PROFILE_COLOUR)
        colours.addWidget(QtWidgets.QLabel("Active profile color:"), 0, 0)
        colours.addWidget(self.btn_active_colour, 0, 1)
        colours.addWidget(QtWidgets.QLabel("Default profile color:"), 1, 0)
        colours.addWidget(self.btn_default_colour, 1, 1)
        reset = QtWidgets.QPushButton("Default colors")
        reset.clicked.connect(self._default_colours)
        colours.addWidget(reset, 1, 2)
        colours.setColumnStretch(3, 1)
        layout.addLayout(colours)
        self.chk_autotile = QtWidgets.QCheckBox("Autotile for multiple profiles")
        layout.addWidget(self.chk_autotile)
        note = QtWidgets.QLabel("Used by Profile and Multiple profile (influence radius: for the lines drawn from now "
                                "on; a right click on a line changes its own).  The end of a line can be clicked with "
                                "either button; the measuring cross settings wait for measurements on profiles (not "
                                "available yet).")
        note.setWordWrap(True)
        note.setStyleSheet("color: #777;")
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _cache_tab(self) -> QtWidgets.QWidget:
        """Preview Cache (user's wish): the browser's previews kept on disk, the background scanner."""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        disk = QtWidgets.QGroupBox("Previews kept on disk")
        grid = QtWidgets.QGridLayout(disk)
        self.chk_disk_cache = QtWidgets.QCheckBox("Keep the Data Browser's previews on disk")
        self.chk_disk_cache.setToolTip("Each preview drawn is saved: a folder seen before shows at once, also after a "
                                       "restart (a file changed, other options or another palette: drawn again)")
        grid.addWidget(self.chk_disk_cache, 0, 0, 1, 5)
        grid.addWidget(QtWidgets.QLabel("Cache folder :"), 1, 0)
        self.edit_cache_folder = QtWidgets.QLineEdit()
        self.edit_cache_folder.setReadOnly(True)
        self.edit_cache_folder.setToolTip("Where the previews are kept (nothing there is needed: deleting it only means "
                                          "drawing the previews again)")
        grid.addWidget(self.edit_cache_folder, 1, 1, 1, 4)
        self.btn_cache_browse, self.btn_cache_default, self.btn_cache_open = (
            QtWidgets.QPushButton(text) for text in ("Browse...", "Default", "Open"))
        self.btn_cache_browse.setToolTip("Choose the folder the previews are kept in")
        self.btn_cache_default.setToolTip(f"The user's local cache folder ({preview_cache.default_folder()})")
        self.btn_cache_open.setToolTip("Show the cache folder in the file explorer")
        self.btn_cache_browse.clicked.connect(lambda: self.browse_cache_folder())
        self.btn_cache_default.clicked.connect(lambda: self._set_cache_folder(""))
        self.btn_cache_open.clicked.connect(lambda: self.open_cache_folder())
        folder_buttons = QtWidgets.QHBoxLayout()
        folder_buttons.addStretch(1)
        for button in (self.btn_cache_browse, self.btn_cache_default, self.btn_cache_open):
            folder_buttons.addWidget(button)
        grid.addLayout(folder_buttons, 2, 0, 1, 5)
        grid.addWidget(QtWidgets.QLabel("Largest size :"), 3, 0)
        self.spin_cache_mb = QtWidgets.QSpinBox()
        self.spin_cache_mb.setRange(*CACHE_LIMITS["preview_cache_mb"])
        self.spin_cache_mb.setSingleStep(256)
        self.spin_cache_mb.setSuffix(" MB")
        self.spin_cache_mb.setToolTip("Beyond this size the previews used longest ago are removed")
        grid.addWidget(self.spin_cache_mb, 3, 1)
        self.label_cache_stats = QtWidgets.QLabel("")
        self.label_cache_stats.setStyleSheet("color: #777;")
        grid.addWidget(self.label_cache_stats, 4, 0, 1, 5)
        self.btn_cache_refresh, self.btn_cache_clean, self.btn_cache_clear = (
            QtWidgets.QPushButton(text) for text in ("Refresh", "Clean", "Re-render all..."))
        self.btn_cache_refresh.setToolTip("Count the previews kept")
        self.btn_cache_clean.setToolTip("Remove the previews of files that are gone or changed since")
        self.btn_cache_clear.setToolTip("Remove every preview kept: they are drawn again when the browser shows their "
                                        "files (and by the background scanner)")
        self.btn_cache_refresh.clicked.connect(lambda: self.show_cache_stats())  # (not given the button's "checked")
        self.btn_cache_clean.clicked.connect(lambda: self.clean_cache())
        self.btn_cache_clear.clicked.connect(lambda: self.clear_cache())
        tools = QtWidgets.QHBoxLayout()
        tools.addStretch(1)
        for button in (self.btn_cache_refresh, self.btn_cache_clean, self.btn_cache_clear):
            tools.addWidget(button)
        grid.addLayout(tools, 5, 0, 1, 5)
        grid.setColumnStretch(4, 1)
        layout.addWidget(disk)

        scan = QtWidgets.QGroupBox("Background scanner")
        scan_layout = QtWidgets.QVBoxLayout(scan)
        self.chk_scan = QtWidgets.QCheckBox("Draw the previews of the watched folders in the background")
        self.chk_scan.setToolTip("At the lowest priority, one file at a time: the previews are ready when the browser "
                                 "opens these folders (with its preview options and size, the default palette)")
        scan_layout.addWidget(self.chk_scan)
        scan_layout.addWidget(QtWidgets.QLabel("Watched folders :"))
        folders = QtWidgets.QHBoxLayout()
        self.list_scan_folders = QtWidgets.QListWidget()
        self.list_scan_folders.setMinimumHeight(72)
        self.list_scan_folders.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        folders.addWidget(self.list_scan_folders, 1)
        folder_column = QtWidgets.QVBoxLayout()
        self.btn_scan_add, self.btn_scan_remove = QtWidgets.QPushButton("Add..."), QtWidgets.QPushButton("Remove")
        self.btn_scan_add.setToolTip("Add a folder to draw the previews of")
        self.btn_scan_remove.setToolTip("Remove the selected folders from the list (their previews stay kept)")
        self.btn_scan_add.clicked.connect(lambda: self.add_scan_folder())
        self.btn_scan_remove.clicked.connect(lambda: self.remove_scan_folders())
        folder_column.addWidget(self.btn_scan_add)
        folder_column.addWidget(self.btn_scan_remove)
        folder_column.addStretch(1)
        folders.addLayout(folder_column)
        scan_layout.addLayout(folders)
        self.chk_scan_subfolders = QtWidgets.QCheckBox("Include subfolders")
        scan_layout.addWidget(self.chk_scan_subfolders)
        form = QtWidgets.QFormLayout()
        self.combo_scan_order = QtWidgets.QComboBox()
        for key, text in SCAN_ORDERS.items():
            self.combo_scan_order.addItem(text, key)
        self.combo_scan_order.setToolTip("Which files are drawn first")
        self.spin_scan_delay = QtWidgets.QSpinBox()
        self.spin_scan_delay.setRange(*CACHE_LIMITS["scan_delay_ms"])
        self.spin_scan_delay.setSingleStep(100)
        self.spin_scan_delay.setSuffix(" ms")
        self.spin_scan_delay.setToolTip("Rest between two files drawn (longer: the computer freer for other work)")
        self.spin_scan_pause = QtWidgets.QSpinBox()
        self.spin_scan_pause.setRange(*CACHE_LIMITS["scan_pause_min"])
        self.spin_scan_pause.setSuffix(" min")
        self.spin_scan_pause.setToolTip("After a pass through the folders, look again for new or changed files after "
                                        "this long")
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        form.addRow("Order :", self.combo_scan_order)
        form.addRow("Pause between two files :", self.spin_scan_delay)
        form.addRow("Look again every :", self.spin_scan_pause)
        scan_layout.addLayout(form)
        self.chk_scan_online = QtWidgets.QCheckBox("Leave out files kept only online (OneDrive...)")
        self.chk_scan_online.setToolTip("Reading a file that a cloud folder keeps only online downloads it")
        scan_layout.addWidget(self.chk_scan_online)
        self.label_scan_status = QtWidgets.QLabel("")
        self.label_scan_status.setWordWrap(True)
        self.label_scan_status.setStyleSheet("color: #777;")
        scan_layout.addWidget(self.label_scan_status)
        layout.addWidget(scan)
        layout.addStretch(1)
        self._cache_folder = ""
        self._cache_counted = False
        self.chk_disk_cache.toggled.connect(self._update_cache_controls)
        self.chk_scan.toggled.connect(self._update_cache_controls)
        self._status_timer = QtCore.QTimer(self, interval=1000)
        self._status_timer.timeout.connect(self._show_scan_status)
        self._status_timer.start()
        return page

    # -- Preview Cache ---------------------------------------------------------
    def _tab_shown(self, index: int) -> None:
        if self.tabs.widget(index) is self.cache_tab and not self._cache_counted:
            self.show_cache_stats()  # (counted when first seen: a large cache takes a moment)

    def _update_cache_controls(self, *_args) -> None:
        disk = self.chk_disk_cache.isChecked()
        self.chk_scan.setEnabled(disk)  # (the scanner keeps its previews there)
        scanning = disk and self.chk_scan.isChecked()
        for widget in (self.list_scan_folders, self.btn_scan_add, self.btn_scan_remove, self.chk_scan_subfolders,
                       self.combo_scan_order, self.spin_scan_delay, self.spin_scan_pause, self.chk_scan_online):
            widget.setEnabled(scanning)

    def _set_cache_folder(self, folder: str) -> None:
        self._cache_folder = folder if folder and Path(folder) != preview_cache.default_folder() else ""
        self.edit_cache_folder.setText(str(self.cache_folder()))
        self._cache_counted = False
        if self.tabs.currentWidget() is self.cache_tab:
            self.show_cache_stats()

    def cache_folder(self) -> Path:
        """The cache folder shown (the default one if none is chosen)."""
        return Path(self._cache_folder) if self._cache_folder else preview_cache.default_folder()

    def _cache(self) -> preview_cache.PreviewCache:
        return preview_cache.PreviewCache(self.cache_folder(), self.spin_cache_mb.value())

    def browse_cache_folder(self) -> None:
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Folder of the previews kept", str(self.cache_folder()))
        if folder:
            self._set_cache_folder(folder)

    def open_cache_folder(self) -> None:
        folder = self.cache_folder()
        folder.mkdir(parents=True, exist_ok=True)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(folder)))

    def show_cache_stats(self, note: str = "") -> None:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            stats = self._cache().stats()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._cache_counted = True
        self.label_cache_stats.setText(f"{note}{stats.text()} kept" if note or stats.previews else "No preview kept yet")

    def clean_cache(self) -> int:
        """Remove the previews of files gone or changed; how many."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            removed = self._cache().clean()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.show_cache_stats(f"{removed:,} preview{'s' if removed != 1 else ''} of files gone or changed removed; ")
        return removed

    def clear_cache(self, ask: bool = True) -> int:
        """Re-render all: remove every preview kept (asked first); how many."""
        if ask and QtWidgets.QMessageBox.question(
                self, "Re-render all previews",
                "Remove every preview kept on disk?\n\nThey are drawn again when the Data Browser shows their files "
                "(and by the background scanner).") != QtWidgets.QMessageBox.StandardButton.Yes:
            return 0
        removed = self._cache().clear()
        self.show_cache_stats(f"{removed:,} preview{'s' if removed != 1 else ''} removed; ")
        return removed

    def add_scan_folder(self, folder: str | None = None) -> None:
        if not folder:
            start = self.list_scan_folders.item(0).text() if self.list_scan_folders.count() else str(Path.home())
            folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Folder to draw the previews of", start)
        if folder and folder not in self.scan_folders():
            self.list_scan_folders.addItem(str(Path(folder)))

    def remove_scan_folders(self) -> None:
        for item in self.list_scan_folders.selectedItems():
            self.list_scan_folders.takeItem(self.list_scan_folders.row(item))

    def scan_folders(self) -> list[str]:
        return [self.list_scan_folders.item(k).text() for k in range(self.list_scan_folders.count())]

    def _show_scan_status(self) -> None:
        text = self._scanner.status_text() if self._scanner is not None else "Off"
        self.label_scan_status.setText(f"Now: {text}")

    # -- Program font ----------------------------------------------------------
    def font_choice(self) -> tuple[str, int]:
        """(family, size) chosen ("" / 0: the system's)."""
        family = "" if self.chk_font_default.isChecked() else self.combo_font.currentFont().family()
        size = 0 if self.chk_font_size_default.isChecked() else self.spin_font_size.value()
        return family, size

    def _update_font_sample(self, *_args) -> None:
        self.combo_font.setEnabled(not self.chk_font_default.isChecked())
        self.spin_font_size.setEnabled(not self.chk_font_size_default.isChecked())
        family, size = self.font_choice()
        self.label_font_sample.setFont(program_font(dataclasses.replace(self._initial, program_font=family,
                                                                        program_font_size=size)))

    # -- helpers ---------------------------------------------------------------
    def _update_influence(self, on: bool) -> None:
        for widget in (self.chk_selected_points, self.box_look_for, self.label_radius, self.spin_radius):
            widget.setEnabled(on)

    def _default_colours(self) -> None:
        self.btn_active_colour.set_colour(ACTIVE_PROFILE_COLOUR)
        self.btn_default_colour.set_colour(DEFAULT_PROFILE_COLOUR)

    def _default_curve_colours(self) -> None:
        self.btn_curve_colour.set_colour(DEFAULT_CURVE_COLOURS[0])
        self.btn_second_colour.set_colour(DEFAULT_CURVE_COLOURS[1])

    def _update_palette_strip(self) -> None:
        name = self.combo_palette.currentText()
        try:
            table = read_palette(self._palette_paths[name]).table() if name in self._palette_paths else lookup_table(name)
        except (OSError, ValueError):
            self.palette_strip.clear()
            return
        self.palette_strip.setPixmap(palette_preview(table))

    def _set_palette_folder(self, folder: str) -> None:
        """Show ``folder`` ("": the program's) and list its palettes in the Default palette box."""
        self._palette_folder = "" if not folder or Path(folder) == DEFAULT_FOLDER else str(folder)
        shown = Path(self._palette_folder) if self._palette_folder else DEFAULT_FOLDER
        self.edit_palette_folder.setText(str(shown))
        self._palette_paths = {entry.name: entry.path for entry in palette_files(shown)}
        selected = self.combo_palette.currentText()
        names = list(self._palette_paths)
        if DEFAULT_COLORMAP not in names:  # the default map: defined in the program too
            names.insert(0, DEFAULT_COLORMAP)
        self.combo_palette.blockSignals(True)
        self.combo_palette.clear()
        self.combo_palette.addItems(names)
        self.combo_palette.blockSignals(False)
        self._select_palette(selected or DEFAULT_COLORMAP)

    def _select_palette(self, palette: str) -> None:
        """Show ``palette`` (a name; a *.lut path saved by an older version: its name) in the palette box."""
        name = Path(palette).stem if palette.lower().endswith(".lut") else palette
        index = self.combo_palette.findText(name)
        if index < 0:
            index = self.combo_palette.findText(DEFAULT_COLORMAP)
        self.combo_palette.setCurrentIndex(max(index, 0))
        self._update_palette_strip()

    def browse_palette_folder(self) -> None:
        start = self.edit_palette_folder.text()
        if not Path(start).is_dir():
            start = str(DEFAULT_FOLDER)
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Palette folder (*.lut)", start)
        if folder:
            self._set_palette_folder(folder)

    def show_help(self) -> None:
        QtWidgets.QMessageBox.information(self, "Settings", HELP_TEXT)

    # -- values ----------------------------------------------------------------
    def set_settings(self, s: RepresentationSettings) -> None:
        self.chk_ask.setChecked(s.ask_discard)
        self.combo_language.setCurrentIndex(max(self.combo_language.findData(s.language), 0))
        current = program_font(s)
        self.combo_font.setCurrentFont(QtGui.QFont(s.program_font) if s.program_font else current)
        self.chk_font_default.setChecked(not s.program_font)
        self.spin_font_size.setValue(s.program_font_size or max(FONT_SIZES[0], min(FONT_SIZES[1],
                                                                                    current.pointSize())))
        self.chk_font_size_default.setChecked(not s.program_font_size)
        self._update_font_sample()
        from .image_browser import file_type_index  # (its patterns may have changed: other types ignored)

        labels = [self.combo_file_type.itemText(k) for k in range(self.combo_file_type.count())]
        self.combo_file_type.setCurrentIndex(max(file_type_index(labels, s.browser_file_type), 0))
        for key, box in self.chk_filters.items():
            box.setChecked(bool(s.thumbnail_filters.get(key)))
        self.set_ignored_types(s.ignored_file_types)
        self.btn_curve_colour.set_colour(s.preview_curve_colour)
        self.btn_second_colour.set_colour(s.preview_second_colour)
        self.radio_interpolation[s.interpolation].setChecked(True)
        self.chk_scale_bar.setChecked(s.show_scale_bar)
        self._set_palette_folder(s.palette_folder)
        self._select_palette(s.default_palette)
        self.chk_two_colours.setChecked(s.two_colour_flooding)
        self.radio_relative[s.relative_z].setChecked(True)
        self.radio_movie[s.movie_palette].setChecked(True)
        self.chk_layers.setChecked(s.add_parameter_layers)
        self.chk_corners.setChecked(s.reduce_corners)
        self.combo_multiple.setCurrentIndex(max(self.combo_multiple.findData(s.multiple_images), 0))
        self.radio_fit[s.z_fit].setChecked(True)
        self.spin_line_width.setValue(s.profile_line_width)
        self.spin_cross_width.setValue(s.cross_width)
        self.spin_cross_size.setValue(s.cross_size)
        self.radio_last[s.last_point_button].setChecked(True)
        self.chk_influence.setChecked(s.influence_radius)
        self.chk_selected_points.setChecked(s.show_selected_points)
        self.radio_look_for[s.look_for].setChecked(True)
        self.spin_radius.setValue(s.radius)
        self.btn_active_colour.set_colour(s.active_profile_colour)
        self.btn_default_colour.set_colour(s.default_profile_colour)
        self.chk_autotile.setChecked(s.autotile_profiles)
        self._update_influence(s.influence_radius)
        self.chk_disk_cache.setChecked(s.preview_disk_cache)
        self.spin_cache_mb.setValue(s.preview_cache_mb)
        self._set_cache_folder(s.preview_cache_folder)
        self.chk_scan.setChecked(s.scan_enabled)
        self.list_scan_folders.clear()
        self.list_scan_folders.addItems(list(s.scan_folders))
        self.chk_scan_subfolders.setChecked(s.scan_subfolders)
        self.combo_scan_order.setCurrentIndex(max(self.combo_scan_order.findData(s.scan_order), 0))
        self.spin_scan_delay.setValue(s.scan_delay_ms)
        self.spin_scan_pause.setValue(s.scan_pause_min)
        self.chk_scan_online.setChecked(s.scan_skip_online)
        self._update_cache_controls()
        self._show_scan_status()

    def settings(self) -> RepresentationSettings:
        """The settings shown in the window."""
        d = self._initial
        palette = self.combo_palette.currentText() or DEFAULT_COLORMAP
        family, size = self.font_choice()
        return RepresentationSettings(
            ask_discard=self.chk_ask.isChecked(),
            language=self.combo_language.currentData() or language.DEFAULT,
            program_font=family,
            program_font_size=size,
            browser_file_type=self.combo_file_type.currentText() or d.browser_file_type,
            thumbnail_filters={key: box.isChecked() for key, box in self.chk_filters.items()},
            ignored_file_types=self.ignored_types(),
            preview_curve_colour=self.btn_curve_colour.colour,
            preview_second_colour=self.btn_second_colour.colour,
            interpolation=_checked(self.radio_interpolation, d.interpolation),
            show_scale_bar=self.chk_scale_bar.isChecked(),
            default_palette=palette,
            palette_folder=self._palette_folder,
            two_colour_flooding=self.chk_two_colours.isChecked(),
            relative_z=_checked(self.radio_relative, d.relative_z),
            movie_palette=_checked(self.radio_movie, d.movie_palette),
            add_parameter_layers=self.chk_layers.isChecked(),
            reduce_corners=self.chk_corners.isChecked(),
            multiple_images=self.combo_multiple.currentData(),
            z_fit=_checked(self.radio_fit, d.z_fit),
            profile_line_width=self.spin_line_width.value(),
            cross_width=self.spin_cross_width.value(),
            cross_size=self.spin_cross_size.value(),
            last_point_button=_checked(self.radio_last, d.last_point_button),
            influence_radius=self.chk_influence.isChecked(),
            show_selected_points=self.chk_selected_points.isChecked(),
            look_for=_checked(self.radio_look_for, d.look_for),
            radius=self.spin_radius.value(),
            active_profile_colour=self.btn_active_colour.colour,
            default_profile_colour=self.btn_default_colour.colour,
            autotile_profiles=self.chk_autotile.isChecked(),
            preview_disk_cache=self.chk_disk_cache.isChecked(),
            preview_cache_folder=self._cache_folder,
            preview_cache_mb=self.spin_cache_mb.value(),
            scan_enabled=self.chk_scan.isChecked(),
            scan_folders=self.scan_folders(),
            scan_subfolders=self.chk_scan_subfolders.isChecked(),
            scan_order=self.combo_scan_order.currentData() or d.scan_order,
            scan_delay_ms=self.spin_scan_delay.value(),
            scan_pause_min=self.spin_scan_pause.value(),
            scan_skip_online=self.chk_scan_online.isChecked(),
        )
