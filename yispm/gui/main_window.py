# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Main program window: menus, tool bar and the MDI workspace.

The workspace (a QMdiArea) holds the data browser and one sub-window per
loaded dataset.  New tools are best added as:

* a menu action in :meth:`MainWindow._build_menus`, and
* a function/class working on the active dataset (:meth:`MainWindow.active_dataset`).
"""

from __future__ import annotations

import copy
import dataclasses
import html
import json
import math
import re
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from .. import (AI_ACKNOWLEDGEMENT, APP_NAME, APP_TAGLINE, AUTHOR, AUTHOR_AFFILIATION, AUTHOR_EMAIL, CITATION_REQUEST,
                COPYRIGHT, DOI, DOI_URL, INSPIRATION, LICENSE_FILES, LICENSE_NAME, LICENSE_NOTICE, LICENSE_TERMS,
                LICENSE_URL, REPOSITORY_URL, TRADEMARK_NOTICE, WSXM_URL, __version__)
from ..core import session
from ..io.wsxm.session import SESSION_EXTENSION as WSXM_SESSION_EXTENSION
from ..core.data import GridData, ImageData, MovieData, SpectrumData, plain_image, spectra_to_line
from ..processing.movie import frame_image
from ..core.units import format_quantity, parse_unit, prefixed_unit
from ..io import (ReaderError, UnsupportedFileError, dialog_patterns, file_patterns, format_patterns, load_file,
                  registered_readers)
from ..io.createc import line_index, line_series, read_vert_line
from . import batch_export, clipboard, colormaps, export, header_fields, preview_cache, representation, surface3d
from .curve_tools import (CurveDerivativeDialog, CurveMeasurement, CurvePointer, CurveSelectionDialog,
                          CurveSmoothDialog, ExtractLineDialog, FindPeaksDialog, FourierDialog, GraphAlignDialog,
                          RecalibrateDialog, StatisticsDialog,
                          RedimensionDialog, SubtractCurveDialog,
                          average_line,
                          average_spectrum,
                          curves_range,
                          curves_to_image, extracted_line, merge_curves, recalibrated_curves, units_differ,
                          zoomed_curves)
from .custom_fit_dialog import CustomFitDialog
from ..core.databook import DataBook, header_parts, parse_table, sheet_from_columns, split_header
from .data_book import (ALL_PLOTS, FILL_COLOURS, PANEL_KINDS, PLOT_KINDS, PLOT_TIPS, DataBookWindow, colour_swatch,
                        fill_colour)
from ..core.databook import BORDERS, SORTS
from ..processing.book_histograms import HISTOGRAM_KINDS
from .data_windows import DataWindow, GridWindow, ImagePlot, ImageWindow, SpectrumWindow, create_data_window
from .fit_tools import CurveFitDialog
from .gate_dialog import GateMapDialog
from .gate_window import GateWindow
from .gap_batch import MultipleCurveFitDialog
from .force_dialog import ForceDeconvolutionDialog
from .gap_dialog import GapFitDialog
from .kondo_dialog import KondoFitDialog
from .kpfm_dialog import KPFMDialog
from .line_window import LineWindow
from .map_tools import MapMeasurement
from .nlfit_dialog import ForceDistanceFitDialog, NonlinearFitDialog
from .palette_generator import PaletteGeneratorDialog
from .peak_analyzer import PeakAnalyzer
from .lawler_fujita_dialog import LawlerFujitaDialog
from .gpa_dialog import GapMapDialog, GPADialog
from .spectral_maps_dialog import FeatureMapDialog, GridFitDialog, RadialAverageDialog, RatioMapDialog
from .synthesis_dialog import SyntheticImageDialog
from .qpi_dialog import QPIStackDialog
from .qpi_window import QPIWindow
from .movie import CreateMovieDialog, MovieWindow, RemoveFramesDialog
from .data_table import DataTableDialog
from .toolbar_editor import VIEW_BUTTON, ToolBarsDialog, layout_text, ordered_groups
from .menu_search import MenuBarPlacer, MenuSearch
from .fft_window import FFTFilterDialog, beside
from .heuristic_dialog import HeuristicOpenDialog
from .image_tools import (AreaSelection, DerivativeAdvancedDialog, EqualizeDialog, FlattenDialog, GaussianSmoothDialog,
                          MatrixConvolutionDialog, PointSelection, PolynomialFitDialog, ProfileSelection, ZoomSelection,
                          set_pixel_aspect, zoom_mapping)
from .analysis_tools import (AutoRemoveLinesDialog, CorrelationDialog, FloodingDialog, IntensityHistogramDialog,
                             RemoveLinesDialog, RoughnessDialog, correlation_dataset, image_to_curves)
from .average_images import AverageImagesDialog, averaged_image
from ..processing.line_jumps import AUTO_LINE_DEFAULTS, auto_lines_step, find_line_jumps
from .correction_tools import MaskEditorDialog, NonlinearFilterDialog, RemoveScarsDialog
from .surface_analysis import CurvatureDialog, GrainDialog, TerraceDialog
from ..processing.defects import REMOVE_SPOTS
from ..processing.masks import FILL_MASK, MASK_LEVEL, pack_mask
from ..processing import analysis
from ..processing.geometry import quarter_turns
from .image_transforms import (MERGE_DEFAULT, ROTATIONS, ImageRecalibrateDialog, MergeDialog, RedimensionImageDialog,
                               RotateDialog, SymmetrizeDialog, mirrored_image, origin_pixel, pixel_of,
                               recalibrated_image, redimensioned_image, rotated_image, symmetrized_image)
from .profiles import ProfileManager
from .centred_zoom import CentredZoomDialog
from .shape_zoom import ShapeZoomDialog, same_units, shape_note
from ..processing.shapes import fill_outside
from .localize import LocalizationManager, LocalizeDialog, linked_image
from .image_style import ContourLinesDialog, ImageDrawSettingsDialog, ImageText, ImageTextsDialog
from .text_generator import SESSION_KEY as TEXT_GENERATOR_KEY, TextChoice, TextGeneratorDialog, html_text, marked_text
from ..processing import (FLATTEN_TRIM, LOCAL_FIT2, LOCAL_FIT_ORDER, LOCAL_PLANE, LOCAL_POLY_FIT, POLY_FIT,
                          POLY_FIT_ORDER, apply_history, image_step_text, local_fit, ordinal)
from .curve_style import (Annotation, CopiedLook, CurveDrawSettingsDialog, CurveStyle, LineStyle, apply_style, axis_base_units,
                          axis_shown_units, axis_titles, axis_units, box_size_cm, copied_look, curve_names,
                          curve_units, default_style, graph_size_cm, grid_state, line_style_from_pen, pasted_style,
                          remove_chosen_annotation, remove_chosen_legend, view_ranges)
from .icons import (grains_icon, mask_icon, rank_filter_icon, remove_scars_icon, remove_spots_icon, terraces_icon,
                    user_manual_icon)
from .icons import (curvature_icon, distortion_icon, find_peaks_icon, graph_align_icon, graph_level_icon,
                    statistics_icon, text_generator_icon, contour_lines_icon)
from .icons import (curves_to_book_icon, data_book_icon, export_text_icon, import_text_icon, plot_columns_icon,
                    statistics_columns_icon, statistics_rows_icon, undo_icon, xy_plot_icon, book_plot_icon,
                    border_icon, fill_icon, merge_cells_icon, sort_icon)
from .distortion_tools import DISTORTION_DIALOGS
from .mfm_tools import MFM_DIALOGS
from .nanomech_tools import NANO_TOOLS
from .isosurface_dialog import IsosurfaceDialog
from .video import ExportVideoDialog, frame_source
from . import custom_design, feedback, graph_colours, grid_workspace, language, launch, portable, theme, watermark, \
    window_icon
from .tool_rows import ToolRows
from .icons import data_readout_icon, intensity_histogram_icon, lattice_icon, measure_data_icon, symmetrize_icon
from .lattice import LatticeDialog
from .icons import (average_frames_icon, average_images_icon, frame_to_image_icon, movie_icon, remove_frames_icon, select_points_icon,
                    select_areas_icon, expanded_mode_icon, localize_icon, image_drawing_icon,
                    insert_texts_icon,
                    average_line_icon, average_spectrum_icon, colour_bar_icon, curve_drawing_icon, curve_to_image_icon,
                    duplicate_icon, equalize_icon, extract_line_icon, fft2d_icon,
                    fourier_icon, heuristic_open_icon, multiple_profile_icon, profile_icon,
                    batch_export_icon, export_video_icon, load_session_icon, save_session_icon,
                    image_recalibrate_icon, image_redimension_icon, merge_icon, mirror_icon, rotate_icon,
                    correlation_icon, extremes_icon, flooding_icon, image_to_curve_icon, remove_lines_icon,
                    roughness_icon,
                    flatten_icon, gaussian_smooth_icon, global_fit2_icon, global_plane_icon, global_poly_fit_icon,
                    local_poly_fit_icon,
                    image_derivative_advanced_icon, image_derivative_icon, image_smooth_icon, image_zoom_icon, centred_zoom_icon,
                    polygon_zoom_icon,
                    invert_x_icon, local_fit2_icon, local_plane_icon, matrix_convolution_icon, multiple_zoom_icon,
                    invert_y_icon, measure_icon, merge_curves_icon, palette_settings_icon, subtract_curve_icon,
                    point_measure_icon, preview_size_icon, reverse_icon, settings_3d_icon, show_average_icon,
                    show_scale_bar_icon, theme_icon, view_2d_icon, view_3d_icon, window_layout_icon,
                    edit_scale_bar_icon, lockin_icon, x_offset_icon)
from .scale_bar import ScaleBarDialog
from .palette_dialog import PaletteDialog
from .image_browser import ImageBrowser, file_type_choices, file_type_index, name_matcher
from .wsxm_session import load_wsxm_session
from .representation import RepresentationDialog, RepresentationSettings
from .thumbnails import DEFAULT_PREVIEW_SIZE, PREVIEW_SIZES

SETTINGS_ORG = "YiSPM"
SETTINGS_APP = "YiSPM"
FULL_IMAGE_TOOLBAR_KEY = "view/image_tools_two_rows"  # View ▸ Full image toolbar (its former name's key: kept)
# View ▸ Icon Size (user's wish): the icons of the Image and Curve tool bars, in pixels (Medium: the size they always had)
TOOL_ICON_SIZES = {"Extra small": 16, "Small": 20, "Medium": 24, "Large": 32, "Extra large": 40}
DEFAULT_TOOL_ICON_SIZE = "Medium"
TOOL_ICON_SIZE_KEY = "view/tool_icon_size"
# View ▸ Tool Bar Position (user's wish): where every tool bar stands — horizontal at the top (as always) or at the
# bottom, vertical on the left or on the right of the workspace —, kept for the next start
TOOL_BAR_AREAS = {"Top": QtCore.Qt.ToolBarArea.TopToolBarArea, "Bottom": QtCore.Qt.ToolBarArea.BottomToolBarArea,
                  "Left": QtCore.Qt.ToolBarArea.LeftToolBarArea, "Right": QtCore.Qt.ToolBarArea.RightToolBarArea}
DEFAULT_TOOL_BAR_AREA = "Top"
TOOL_BAR_AREA_KEY = "view/tool_bar_area"
# The image tools of a movie window (user's wish; keys of MainWindow.process_actions): its processing applies to
# every frame, Zoom / Rotate / Recalibrate open a new movie, 2D FFT and Profile take the frame shown.
MOVIE_TOOLS = frozenset({"plane", "local_plane", "fit2", "local_fit2", POLY_FIT, LOCAL_POLY_FIT, "flatten", "equalize",
                         "derivative",
                         "derivative_advanced", "smooth", "zoom", "centred_zoom", "polygon_zoom", "profile", "fft2d",
                         "rotate_90",
                         "rotate_-90",
                         "rotate_180", "rotate_angle", "image_recalibrate",
                         # (user's wish) Nonlinear filters on every frame, Mirror: a new movie of every frame mirrored,
                         # Find Maximum and Minimum on the frame shown (found again in its area at each frame)
                         "rank_filter", "mirror_horizontal", "mirror_vertical", "extremes",
                         "data_readout", "measure_data", "lattice"})  # (Lattice: over every frame)
# Image tools that process the maps of grid and line spectroscopies as an image (user's wish): Derivative, Derivative
# advanced and Nonlinear filters; and Mirror (horizontal, vertical), which opens a new grid / line mirrored.
MAP_FILTERS = frozenset({"derivative", "derivative_advanced", "rank_filter"})
MIRRORS = frozenset({"mirror_horizontal", "mirror_vertical"})
# Data readout and Measure data: on any map (user's wish) — images and movies, grid, line, gate and QPI maps
MAP_READING = frozenset({"data_readout", "measure_data"})
# The image tools of a grid spectroscopy map (user's wish): Global plane, Smooth, Flatten, Equalize, Derivative (a
# change per pixel, as an image's), Derivative advanced and Nonlinear filters process every map (not the spectra), Zoom
# opens the spectra of the area as a new grid, Redimension, Recalibrate and Mirror a new grid of the signal as displayed
# (e.g. calibrated in siemens: user's wish; Redimension and Recalibrate not for a QPI stack), Profile and Find Maximum
# and Minimum take the map shown (its profiles follow the sweep value), and so does 2D FFT (user's wish: the transform
# of the map follows the slider); Gaussian smooth and Matrix convolution process every map too, and Rotate (+90°, −90°,
# 180°, by an angle) opens a new grid of every map turned (user's wish).  A QPI stack takes the others (user's wish):
# its line cut, dispersion, 3D view and Fourier transform take the maps as processed; Mirror keeps its cut mirrored.
GRID_ROTATIONS = frozenset({"rotate_90", "rotate_-90", "rotate_180", "rotate_angle"})
GRID_TOOLS = frozenset({"plane", "zoom", "centred_zoom", "polygon_zoom", "smooth", "flatten", "equalize",
                        "image_redimension",
                        "image_recalibrate",
                        "profile", "extremes", "fft2d", "gaussian_smooth", "matrix_convolution"}) | MAP_FILTERS \
    | MIRRORS | MAP_READING | GRID_ROTATIONS
QPI_LEFT_OUT = frozenset({"image_redimension", "image_recalibrate"}) | GRID_ROTATIONS  # (a QPI window: a stack of its
#                                                                                        own kind)
MASK_USES = ("mask_fill", "mask_plane", "mask_fit2", "mask_remove")  # Process ▸ Mask: the tools that need a mask
# The image tools of a line spectroscopy map (user's wish): Global plane, Smooth, Flatten, Equalize, Derivative and
# Derivative advanced (in the units of the axis they are taken along: d(dI/dV)/d(Bias) in S/V...) and Nonlinear filters
# process the map (the cuts follow it); Zoom, Redimension, Recalibrate, Mirror and Rotate open a new line window — a
# quarter turn only: the axes swap; 2D FFT, Profile and Find Maximum and Minimum take the map as shown (a profile:
# against its X or Y quantity when horizontal or vertical, else against the distance in pixels).  A gate dependent STS
# map takes them all too (user's wish): the gate voltage is its place along the line.
LINE_TOOLS = frozenset({"plane", "zoom", "centred_zoom", "smooth", "flatten", "equalize", "fft2d", "rotate_90",
                        "rotate_-90",
                        "image_redimension", "image_recalibrate", "profile", "extremes"}) | MAP_FILTERS | MIRRORS \
    | MAP_READING


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, open_browser: bool = True):
        """``open_browser``: a data browser opened at once (False: the program opens it when the welcome window is
        accepted — :func:`.welcome.start_program`)."""
        super().__init__()
        if portable.MAC:  # (its messages name the keys as a Mac keyboard does: ⌘, ⌥)
            self.setStatusBar(portable.MacStatusBar())
        self.setWindowTitle(f"{APP_NAME} {__version__} — {APP_TAGLINE}")
        # The program's logo on this window only (user's wish): the dialogs and other windows show none
        self.setWindowIcon(window_icon.program_logo())
        window_icon.install()
        # The default format is the native one (Windows registry); tests switch to INI files in a
        # temporary folder (QSettings.setDefaultFormat + setPath) so they never touch the user's settings.
        self.settings = QtCore.QSettings(QtCore.QSettings.defaultFormat(), QtCore.QSettings.Scope.UserScope,
                                         SETTINGS_ORG, SETTINGS_APP)
        # File ▸ Settings: read by every data window when it is created.
        representation.set_current(RepresentationSettings.load(self.settings))
        representation.apply_program_font(representation.current())  # (Program font, user's wish: before the windows)
        language.set_language(representation.current().language)  # (Language, user's wish: before the windows)
        surface3d.set_default_settings(surface3d.Surface3DSettings.load(self.settings))  # "Set as default"
        # The 3D views on the graphics card: the window composed with OpenGL from the start, not switched (and flashing
        # white) when the first one is shown (user's report)
        from . import gl_surface
        gl_surface.prepare_window(self)
        self._quitting = False
        # Settings ▸ Preview Cache (user's wish): the browser's previews kept on disk, drawn in the
        # background — begun by start_background_work() when the program runs (app.run), not by windows made in tests
        self.preview_scanner = preview_cache.PreviewScanner(self)
        self._background = False
        # Files from outside (user's wish, :mod:`.launch`): dropped on the window, opened with the program (Open with,
        # a double click on a file, the command line; handed over by a new copy of the program: file_server) — kept
        # until the program has started (start_background_work), then opened
        self.incoming = launch.IncomingFiles(self.open_from_outside, self, ready=open_browser)
        self.file_server: launch.FileServer | None = None  # (set by app.run: closed when the program closes)
        self.setAcceptDrops(True)
        # Text generator: the metadata fields chosen, their order and labels... (kept for the next start, and in the
        # sessions saved)
        self.text_choice = TextChoice.load(self.settings)
        # View ▸ Theme (user's wish): Auto (the system's), Light, Dark, Light / Dark Schedule, Custom design — before
        # the windows are made
        self._theme = theme.saved_theme(self.settings)
        if not self.settings.contains(theme.SETTINGS_KEY):  # (the first start: Light, user's wish — kept from now on)
            self.settings.setValue(theme.SETTINGS_KEY, self._theme)
        self._scheduled_theme = ""  # (the schedule: the theme it gives now, "light" or "dark")
        self._theme_timer = QtCore.QTimer(self)  # (the schedule followed while the program runs)
        self._theme_timer.setInterval(20_000)
        self._theme_timer.timeout.connect(self._follow_theme_schedule)
        # View ▸ Theme ▸ Graph Colours (user's wish): the graphs and maps follow the program's colours — dark with the
        # dark theme (the theme's every change gives them its colours: .theme.ThemeAdapter), their copies light
        graph_colours.install(self.settings, theme.is_dark())
        self._apply_theme()
        # (window, graph, its mouse mode, the other windows of Multiple zoom — None for Zoom) while Curves ▸ Zoom or
        # Multiple zoom waits for a rectangle
        self._zoom = None
        self._local_plane = None  # (image window, AreaSelection) while Local plane / Fit 2nd (local) waits for areas
        self._image_zoom = None   # (image window, ZoomSelection, "zoom" / "multiple_zoom") while a zoom is drawn
        self._centred_zoom: CentredZoomDialog | None = None  # the window of Centred zoom, while it is open
        self._shape_zoom: ShapeZoomDialog | None = None  # the window of Polygon zoom, while it is open
        self._profile = None      # (image window, ProfileSelection, "profile" / "multiple_profile") while lines are drawn
        self._placing_profiles = False  # profile windows being opened: the image keeps its Profile tool
        self._extremes = None     # [window, ZoomSelection, marks, last area] while Find Maximum and Minimum is on
        self._local_kind = LOCAL_PLANE  # which of them
        self._grid_selection = None  # (grid window, PointSelection / AreaSelection, "points" / "areas") while chosen
        self._dropdown_buttons: list[QtWidgets.QToolButton] = []  # tool bar buttons with a list (_dropdown_button)

        # (with the citation watermark at its bottom left, user's wish: :mod:`.watermark`)
        self.mdi = watermark.Workspace()
        # Closing a window activates the window used before it (e.g. the curve window a zoom / FFT window
        # came from); with Qt's default (creation order) the data browser came to the front and hid it.
        self.mdi.setActivationOrder(QtWidgets.QMdiArea.WindowOrder.ActivationHistoryOrder)
        # The workspace's background (user's wish): grey, or the colour / picture of the custom design
        self.workspace_background = custom_design.WorkspaceBackground(self.mdi)
        self._apply_workspace()
        self.mdi.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.mdi.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setCentralWidget(self.mdi)
        # Data browsers: several may be open (one per folder); the one used last is at the end.
        self.browser_windows: list[QtWidgets.QMdiSubWindow] = []
        self.mdi.subWindowActivated.connect(self._on_window_activated)
        # Gate dependent STS: one window at a time, following the files selected in the data browsers
        self.gate_dialog: GateMapDialog | None = None
        # Gate dependent imaging analysis, QPI data analysis: the same (one each)
        self.gate_imaging: QtWidgets.QDialog | None = None
        self.qpi_stack_dialog: QPIStackDialog | None = None
        # The profiles drawn on images: their lines are edited on the image, their windows follow.
        self.profile_manager = ProfileManager(self, self._open_profile_window, busy=self._mouse_tool_on,
                                              store=self.settings)
        self.profile_manager.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        self.mdi.subWindowActivated.connect(self.profile_manager.window_activated)
        self.mdi.subWindowActivated.connect(self._selection_activated)  # (Select points / areas: drawn green)
        # Localize acquisition: crosses, lines (profiles) and boxes of grids on the images
        self.localizations = LocalizationManager(self, self.profile_manager, busy=self._mouse_tool_on)
        self.localizations.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        # Delete: a text (on a graph of curves: or an arrow), a localization or the profile chosen leaves the active
        # window (text boxes keep the key)
        # (macOS: also the key marked "delete", Qt's Backspace — :func:`.portable.delete_keys`)
        self._delete_key = QtGui.QShortcut(self)
        self._delete_key.setKeys(portable.delete_keys())
        self._delete_key.activated.connect(self.delete_on_map)

        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        if language.needs_translator():  # (the menus not opened yet too: the menu search lists them)
            language.translate_all([self, *self.findChildren(QtWidgets.QWidget)])
        self.statusBar().showMessage(language.tr("Ready"))

        geometry = self.settings.value("main/geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)
        else:
            self.resize(1280, 800)
        if self.grid_workspace.saved_on():  # (View ▸ Grid Workspace on when the program closed: on again)
            self.grid_workspace.turn_on()
        if open_browser:
            QtCore.QTimer.singleShot(0, self, self.open_browser)  # (self as context: cancelled if it is deleted)

    # ------------------------------------------------------------ actions
    def _build_actions(self) -> None:
        style = self.style()
        icon = style.standardIcon
        sp = QtWidgets.QStyle.StandardPixmap
        self.act_open = QtGui.QAction(icon(sp.SP_DialogOpenButton), "&Open...", self,
                                      shortcut=QtGui.QKeySequence.StandardKey.Open,
                                      statusTip="Open data files", triggered=self.open_dialog)
        self.act_browser = QtGui.QAction(icon(sp.SP_DirIcon), "Data &Browser", self, shortcut="Ctrl+B",
                                         triggered=lambda: self.open_browser())
        self.act_browser.setStatusTip("Open a data browser — one more each time, so that several folders "
                                      "can be browsed and loaded from at the same time")
        self.act_heuristic = QtGui.QAction(heuristic_open_icon(), "&Heuristic Open...", self,
                                           shortcut="Ctrl+Shift+O", triggered=lambda: self.heuristic_open_dialog())
        self.act_heuristic.setStatusTip("Open any file (binary, ASCII matrix, XYZ...) by describing its layout")
        self.act_save_as = QtGui.QAction(theme_icon("DocumentSaveAs"), "Save &As...", self,
                                         shortcut=QtGui.QKeySequence.StandardKey.SaveAs, enabled=False,
                                         triggered=self.save_as_dialog)
        self.act_save_as.setStatusTip("Save the active window: picture (PNG, TIFF, JPEG, SVG, PDF, EMF), "
                                      "data matrix / curves, or SPM processed data")
        self.act_batch_export = QtGui.QAction(batch_export_icon(), "&Batch Export...", self, enabled=False,
                                              triggered=self.batch_export_dialog)
        self.act_batch_export.setStatusTip("Save every data window of the workspace at once (images, curves, grids, "
                                           "line spectroscopies…), in one of the Save As formats, into one folder — "
                                           "each file named as its window (the names can be changed before exporting)")
        # File ▸ Export Video (user's wish): a movie, or the maps of a grid / QPI stack through its sweep, as a video
        self.act_export_video = QtGui.QAction(export_video_icon(), "Export &Video...", self, enabled=False,
                                              triggered=self.export_video_dialog)
        self.act_export_video.setStatusTip("The frames of the active movie, or the maps of the active grid or QPI stack "
                                           "through its sweep (e.g. dI/dV at every bias), as an MP4, animated GIF or "
                                           "AVI video — the map as shown, or the plot with its axes, with the bias on "
                                           "each frame")
        # File ▸ Session ▸ Load / Save, also on the main tool bar (user's wish)
        self.act_load_session = QtGui.QAction(load_session_icon(), "Load...", self,
                                              triggered=lambda: self.load_session_dialog())
        self.act_load_session.setToolTip(f"Load session: open the windows of a saved session — this program's "
                                         f"(*{session.SESSION_EXTENSION}) or another program's (*.wsxm, with its "
                                         "folder Name_files)")
        self.act_save_session = QtGui.QAction(save_session_icon(), "Save...", self,
                                              triggered=lambda: self.save_session_dialog())
        self.act_save_session.setToolTip(f"Save session: all data windows with their settings — "
                                         f"Name{session.SESSION_EXTENSION} + folder Name_files")
        for action, name in ((self.act_load_session, "Load session"), (self.act_save_session, "Save session")):
            action.setStatusTip(action.toolTip())
            action.setIconText(name)  # (its name on the tool bar and in Customize Tool Bars: "Load..." says too little)
        self.act_close_all = QtGui.QAction("Close all data windows", self,
                                           triggered=self.close_data_windows)
        self.act_representation = QtGui.QAction(theme_icon("DocumentProperties"), "&Settings...",
                                                self, triggered=self.representation_dialog)
        self.act_representation.setStatusTip("How data are shown by default: interpolation, palette, relative Z, "
                                             "colour scale, browser filters...")
        if portable.MAC:  # (⌘, opens the settings of a Mac program; the item stays in File: .portable.MacAdapter)
            self.act_representation.setShortcut(QtGui.QKeySequence.StandardKey.Preferences)
        # no shortcut: StandardKey.Quit has no real key on Windows, and Qt printed it as a second "Exit" in the menu
        self.act_exit = QtGui.QAction("E&xit", self, triggered=self.close)
        # Edit ▸ Data Table (user's wish): the numbers of the active window, to read, copy or change by hand
        self.act_data_table = QtGui.QAction("Data &Table...", self, triggered=lambda: self.data_table_dialog())
        self.act_data_table.setStatusTip("The numbers of the active window in a table: read them, copy them, or type "
                                         "new values (an image: a processing step; curves: a new window)")
        # Window ▸ Rename Window (user's wish): another name for the active window and its data
        self.act_rename_window = QtGui.QAction("&Rename Window...", self, shortcut=QtGui.QKeySequence("F2"),
                                               triggered=lambda: self.rename_window())
        self.act_rename_window.setStatusTip("Give the active window (and its data) another name: shown in its title "
                                            "bar, in the windows made from it, in sessions and saved files")
        self.addAction(self.act_rename_window)  # (F2 works before the Window menu was ever opened)
        # Window ▸ Open Data Book (user's wish): a new data book — numbers in columns on sheets, typed, pasted, computed
        # by formulas and plotted (:mod:`.data_book`), named Data book 1, 2…
        self.act_open_book = QtGui.QAction(data_book_icon(), "Open Data Book...", self,
                                           triggered=lambda: self.open_data_book())
        self.act_open_book.setStatusTip("A new data book (Data book 1, 2…): columns of numbers on sheets — typed, "
                                        "pasted from a spreadsheet or computed by formulas — plotted as windows of "
                                        "curves (Data book tool bar ▸ XY plot)")
        self._book_count = 0  # (the number of the last book opened: the next one is called Data book n + 1)
        # The Data book tool bar (user's wish): Undo / Redo, the plots (XY = a line, scatter, line + symbol, columns;
        # Choose Columns to Plot), Statistics on Columns / Rows, Import / Export of text files
        self.act_book_plot = QtGui.QAction(xy_plot_icon("lines"), "XY plot", self,
                                           triggered=lambda: self.plot_book("lines"))
        self.act_book_plot.setStatusTip("Plot the columns selected in the active data book as lines in a window of "
                                        "curves: each Y column against its X column (the X selected with them, else "
                                        "its own), a Y error column after it as its error bars, the rows selected — "
                                        "with no Y column selected, choose the columns")
        self.act_book_scatter = QtGui.QAction(xy_plot_icon("circles"), "Scatter plot", self,
                                              triggered=lambda: self.plot_book("circles"))
        self.act_book_scatter.setStatusTip("Plot the columns selected in the active data book as points (symbols, no "
                                           "line), each Y column against its X column, with its error bars")
        self.act_book_line_symbol = QtGui.QAction(xy_plot_icon("lines_circles"), "Line + Symbol plot", self,
                                                  triggered=lambda: self.plot_book("lines_circles"))
        self.act_book_line_symbol.setStatusTip("Plot the columns selected in the active data book as lines through "
                                               "their points (symbols), each Y column against its X column, with its "
                                               "error bars")
        self.act_book_columns = QtGui.QAction(xy_plot_icon("bars"), "Column plot", self,
                                              triggered=lambda: self.plot_book("bars"))
        self.act_book_columns.setStatusTip("Plot the columns selected in the active data book as columns (bars from "
                                           "zero), each Y column against its X column")
        self.act_book_plot_setup = QtGui.QAction(plot_columns_icon(), "Choose Columns to Plot...", self,
                                                 triggered=lambda: self.plot_book(choose=True))
        self.act_book_plot_setup.setStatusTip("Choose the kind of plot, the X column (or the row numbers), the Y columns "
                                              "and the rows of the active data book to plot as a window of curves")
        self.act_book_column_stats = QtGui.QAction(statistics_columns_icon(), "Statistics on Columns", self,
                                                   triggered=lambda: self.book_statistics(rows=False))
        self.act_book_column_stats.setStatusTip("A new sheet with the statistics of each column selected in the active "
                                                "data book: N, missing values, mean, standard deviation, standard error, "
                                                "minimum, median, maximum, range, sum")
        self.act_book_row_stats = QtGui.QAction(statistics_rows_icon(), "Statistics on Rows", self,
                                                triggered=lambda: self.book_statistics(rows=True))
        self.act_book_row_stats.setStatusTip("Columns added to the active data book with the mean, standard deviation "
                                             "(as a Y error column), standard error, minimum, maximum and number of "
                                             "values of each row of the columns selected — formulas that follow the "
                                             "values")
        self.act_book_import = QtGui.QAction(import_text_icon(), "Import Text Files...", self,
                                             triggered=lambda: self.book_files(export=False))
        self.act_book_import.setStatusTip("Files of numbers in columns (CSV, tab- or space-separated, .txt, .dat…) "
                                          "into the active data book, a sheet each — the names and units of the "
                                          "columns read from the file")
        self.act_book_export = QtGui.QAction(export_text_icon(), "Export Sheet as Text...", self,
                                             triggered=lambda: self.book_files(export=True))
        self.act_book_export.setStatusTip("The sheet shown in the active data book as a CSV file (commas) or a text "
                                          "file (tabs): a line of the columns' names and units, then every value")
        self.act_book_undo = QtGui.QAction(undo_icon(), "Undo", self, triggered=lambda: self.book_undo(redo=False))
        self.act_book_undo.setStatusTip("Take back the last change to the active data book (Ctrl+Z)")
        self.act_book_redo = QtGui.QAction(undo_icon(redo=True), "Redo", self,
                                           triggered=lambda: self.book_undo(redo=True))
        self.act_book_redo.setStatusTip("Make again the change of the active data book taken back last (Ctrl+Y)")
        # Several curves in one graph, panels and histograms (user's wish): Double-Y, Stacked Lines by Y Offsets, and
        # buttons with a list (the waterfalls, the panels, the histograms) — :data:`.data_book.ALL_PLOTS`
        self.book_plot_actions = {
            key: QtGui.QAction(book_plot_icon(key), name + ("..." if key == "panels_stack" else ""), self,
                               triggered=lambda *_args, k=key: self.plot_book(k))
            for key, name in ALL_PLOTS.items() if key not in PLOT_KINDS}
        for key, action in self.book_plot_actions.items():
            action.setStatusTip(PLOT_TIPS[key])
        # The look of the cells and sorting (user's wish): Merge Cells, Borders (All Borders on the button), Fill Colour
        # (the colour chosen last on the button), Sort (Sort Worksheet Ascending on the button)
        self.act_book_merge = QtGui.QAction(merge_cells_icon(), "Merge Cells", self,
                                            triggered=lambda: self._with_book(lambda book: book.merge_cells()))
        self.act_book_merge.setStatusTip("Merge the cells selected in the active data book into one cell, or split merged "
                                         "cells again (Ctrl+R)")
        border_tips = {"none": "Leave out every line of the cells selected in the active data book",
                       "all": "Draw every line of the cells selected in the active data book (as at first)"}
        self.book_border_actions = {}
        for key in ("all", *[k for k in BORDERS if k != "all"]):  # (All Borders on the button, user's wish)
            action = QtGui.QAction(border_icon(key), BORDERS[key], self,
                                   triggered=lambda *_args, k=key: self._with_book(lambda book: book.set_borders(k)))
            action.setStatusTip(border_tips.get(key, f"{BORDERS[key]} of the cells selected in the active data book: "
                                                     "those lines drawn (Clear Borders leaves lines out)"))
            self.book_border_actions[key] = action
        self.act_book_fill = QtGui.QAction(fill_icon(fill_colour()), "Fill Colour", self,
                                           triggered=lambda: self._with_book(lambda book: book.fill_cells(fill_colour())))
        self.act_book_fill.setStatusTip("Fill the cells selected in the active data book with the colour chosen last")
        self.book_fill_actions = [self.act_book_fill]
        for name, colour in FILL_COLOURS.items():
            action = QtGui.QAction(colour_swatch(colour), name, self,
                                   triggered=lambda *_args, c=colour: self._with_book(lambda book: book.fill_cells(c)))
            action.setStatusTip(f"Fill the cells selected in the active data book with a pale {name.lower()}")
            self.book_fill_actions.append(action)
        choose = QtGui.QAction("Choose Fill Colour...", self, triggered=self.choose_book_fill)
        choose.setStatusTip("Choose the colour of the cells selected in the active data book (Fill Colour gives it "
                            "from then on)")
        no_fill = QtGui.QAction(fill_icon(None), "No Fill", self,
                                triggered=lambda: self._with_book(lambda book: book.fill_cells(None)))
        no_fill.setStatusTip("Take the colour of the cells selected in the active data book away")
        self.book_fill_actions += [choose, no_fill]
        sort_tips = {
            "sheet_up": "Sort the rows of the active data book's sheet by the column selected, from the lowest value "
                        "(numbers, then texts; empty cells last) — every column moved with them",
            "sheet_down": "Sort the rows of the active data book's sheet by the column selected, from the highest value "
                          "— every column moved with them",
            "columns_up": "Sort each column selected in the active data book alone, from the lowest value",
            "columns_down": "Sort each column selected in the active data book alone, from the highest value",
            "range_up": "Sort the rows of the cells selected in the active data book by their first column (the "
                        "current cell's), from the lowest value — the other columns left as they are",
            "range_down": "Sort the rows of the cells selected in the active data book by their first column (the "
                          "current cell's), from the highest value — the other columns left as they are",
            "custom": "Sort the rows of the active data book's sheet by up to three columns, each ascending or "
                      "descending, every row or those selected"}
        self.book_sort_actions = {
            key: QtGui.QAction(sort_icon(key), text + ("..." if key == "custom" else ""), self,
                               triggered=lambda *_args, k=key: self._with_book(lambda book: book.sort(k)))
            for key, text in SORTS.items()}
        for key, action in self.book_sort_actions.items():
            action.setStatusTip(sort_tips[key])
        self.book_format_actions = [self.act_book_merge, *self.book_border_actions.values(), *self.book_fill_actions]
        # (in the tool bar's order: Undo and Redo first, user's wish)
        # (in the tool bar's order, user's wish: Undo, Redo, the text files, Sort, the statistics, the look of the cells,
        # then the plots — always last: new tools of the columns, rows or cells go before them)
        self.book_actions = [self.act_book_undo, self.act_book_redo, self.act_book_import, self.act_book_export,
                             *self.book_sort_actions.values(), self.act_book_column_stats, self.act_book_row_stats,
                             *self.book_format_actions, self.act_book_plot, self.act_book_scatter,
                             self.act_book_line_symbol, self.act_book_columns, self.act_book_plot_setup,
                             *self.book_plot_actions.values()]
        for action in self.book_actions:
            action.setToolTip(f"<b>{action.iconText()}</b><br>{action.statusTip()}")
            action.setEnabled(False)
        # Curve tool bar ▸ Send to Data Book (user's wish): the curves of a graph into a data book
        self.act_curves_to_book = QtGui.QAction(curves_to_book_icon(), "Send to Data Book", self,
                                                triggered=lambda: self.send_curves_to_book())
        self.act_curves_to_book.setStatusTip("The curves of the graph clicked last, as plotted, into a data book — a new "
                                             "sheet of the data book used last, or a new book: an X column and a Y "
                                             "column for each curve, with their names and units")
        self.act_curves_to_book.setToolTip(f"<b>{self.act_curves_to_book.iconText()}</b><br>"
                                           f"{self.act_curves_to_book.statusTip()}")
        # Window menu: arrange the windows of the workspace
        self.act_cascade = QtGui.QAction(window_layout_icon("cascade"), "&Cascade", self,
                                         triggered=lambda: self.cascade_windows())
        self.act_cascade.setStatusTip("Arrange the windows overlapping, each one's title bar visible")
        self.act_tile_horizontal = QtGui.QAction(window_layout_icon("horizontal"), "Tile &Horizontally", self,
                                                 triggered=lambda: self.tile_windows(vertical=False))
        self.act_tile_horizontal.setStatusTip("Arrange the windows one above the other, each the full width "
                                              "(many windows: a grid with more rows than columns)")
        self.act_tile_vertical = QtGui.QAction(window_layout_icon("vertical"), "Tile &Vertically", self,
                                               triggered=lambda: self.tile_windows(vertical=True))
        self.act_tile_vertical.setStatusTip("Arrange the windows side by side, each the full height "
                                            "(many windows: a grid with more columns than rows)")
        # View ▸ Grid Workspace (user's wish): the windows fixed in a grid of panels, side by side, the grid edited on
        # the workspace (:mod:`.grid_workspace`)
        self.grid_workspace = grid_workspace.GridWorkspace(self.mdi, self.settings, self)
        self.grid_workspace.message.connect(lambda text: self.statusBar().showMessage(text, 8000))
        self.grid_workspace.changed.connect(self._grid_workspace_changed)
        self.grid_group = QtGui.QActionGroup(self)
        self.act_grid_on = QtGui.QAction("On", self, checkable=True, triggered=lambda: self.set_grid_workspace(True))
        self.act_grid_on.setStatusTip("Arrange the windows of the workspace in a grid of panels, each window fixed in "
                                      "its panel, all side by side in view (the grid of the last time; kept for the "
                                      "next start)")
        self.act_grid_off = QtGui.QAction("Off", self, checkable=True, checked=True,
                                          triggered=lambda: self.set_grid_workspace(False))
        self.act_grid_off.setStatusTip("The windows free again, each back where it was before the grid was turned on")
        for action in (self.act_grid_on, self.act_grid_off):
            self.grid_group.addAction(action)
        # (user's wish) each window of the grid its data plot alone — also a tick box of Edit
        self.act_grid_plots_only = QtGui.QAction("Show only the data plots", self, checkable=True,
                                                 checked=self.grid_workspace.plots_only,
                                                 triggered=lambda on: self.set_grid_plots_only(on))
        self.act_grid_plots_only.setStatusTip("Each window of the grid shows its data plot alone, filling its panel: "
                                              "an image window its image, a window of curves its graph, a grid, line "
                                              "or QPI window its map — its controls, side panels and tabs out of sight "
                                              "(the grid turned on if it was off)")
        self.act_grid_edit = QtGui.QAction("Edit...", self, triggered=lambda: self.grid_workspace_editor())
        self.act_grid_edit.setStatusTip("Edit the grid of panels on the workspace: drag the lines between panels to "
                                        "resize them and windows from panel to panel; split, merge or remove panels; "
                                        "choose rows and columns or a ready-made layout")
        self.act_manual = QtGui.QAction(user_manual_icon(), "&User manual...", self,
                                        shortcut=QtGui.QKeySequence.StandardKey.HelpContents,
                                        triggered=lambda: self.show_manual())
        self.act_manual.setStatusTip("How to use the program: every window, tool and analysis explained step by step, "
                                     "with how it works and examples — an index and a search on the left, the page on "
                                     "the right (F1)")
        self._manual = None  # (Help ▸ User manual: one window, shown again when open)
        self._routine_editor = None  # (Programming interface ▸ Routine editor: one window, made when first opened)
        self.act_formats = QtGui.QAction("Supported file formats...", self, triggered=self.show_formats)
        self.act_license = QtGui.QAction("&License and Third-Party Notices...", self, triggered=self.show_license)
        self.act_license.setStatusTip("The program's licence (open source: GNU GPL v3) and the notices and licences "
                                      "of the open-source software it uses")
        self.act_about = QtGui.QAction("&About", self, triggered=self.show_about)
        # Help ▸ Feedback and Bug Reports (user's wish: suggestions, questions and bug reports to the author made easy)
        self.act_feedback = QtGui.QAction("&Feedback and Bug Reports...", self, triggered=self.show_feedback)
        self.act_feedback.setStatusTip("Send the author a suggestion, a question or a bug report: an email ready to "
                                       "write, with the program's version and the details of your computer")
        self._last_errors = ""  # (the error messages of the files opened last: offered in a bug report)

        # Edit menu.  They act on the plot clicked last in the active data window.
        self.act_copy = QtGui.QAction(theme_icon("EditCopy"), "&Copy", self,
                                      shortcut=QtGui.QKeySequence.StandardKey.Copy,
                                      triggered=lambda: self.copy_active("map"))
        self.act_copy.setStatusTip("Copy the 2D map alone (images), or the graph (curves) as a picture together "
                                   "with its numbers: spreadsheets paste the X-Y columns, presentations and texts the picture")
        self.act_copy_scale = QtGui.QAction("Copy With &Scale", self, triggered=lambda: self.copy_active("scale"))
        self.act_copy_scale.setStatusTip("Copy the plot as displayed, with axes and colour bar, as a picture only")
        # (outside Windows the vector pictures are PDF on macOS and SVG elsewhere, the items shown as "Copy Vector
        # Graphics": .portable, .clipboard.copy_on_mac)
        vector = "Enhanced Metafile" if portable.WINDOWS else "PDF" if portable.MAC else "SVG"
        self.act_copy_vector = QtGui.QAction("Copy Enhanced &Metafile", self,
                                             triggered=lambda: self.copy_active("vector"))
        self.act_copy_vector.setStatusTip(f"Copy as vector graphics ({vector}) for presentation, text "
                                          "and drawing programs: the 2D map alone (a picture, its scale bar vector "
                                          "graphics) or the graph")
        self.act_copy_vector_scale = QtGui.QAction("Copy Enhanced Metafile &With Scale", self,
                                                   triggered=lambda: self.copy_active("vector_scale"))
        self.act_copy_vector_scale.setStatusTip("Copy the plot as displayed — axes, numbers, labels, scale bar — as "
                                                f"vector graphics ({vector}) with no background; a map stays a "
                                                "picture inside, without its colour bar (Copy Scale Bar)")
        self.act_copy_data = QtGui.QAction("Copy &Data Matrix", self, triggered=lambda: self.copy_active("data"))
        self.act_copy_data.setStatusTip("Copy the numbers of the plot as a tab-separated table (for a spreadsheet...)")
        self.act_copy_scale_bar = QtGui.QAction("Copy Scale &Bar", self, triggered=self.copy_scale_bar)
        self.act_copy_scale_bar.setStatusTip(
            "Copy the colour scale bar of the map as an Enhanced Metafile with no background (editable, e.g. in a "
            "drawing or presentation program), as tall as Copy Enhanced Metafile With Scale: align their tops to put "
            "it beside the map" if portable.WINDOWS else
            "Copy the colour scale bar of the map as PDF vector graphics with no background (for presentation, text "
            "and drawing programs), as tall as Copy Vector Graphics With Scale: align their tops to put it beside the "
            "map" if portable.MAC else
            "Copy the colour scale bar of the map as SVG vector graphics with no background (editable, e.g. in a "
            "drawing or presentation program), as tall as Copy Vector Graphics With Scale: align their tops to put "
            "it beside the map")
        self.act_paste = QtGui.QAction(theme_icon("EditPaste"), "&Paste", self,
                                       shortcut=QtGui.QKeySequence.StandardKey.Paste, enabled=False,
                                       triggered=self.paste_window)
        self.act_paste.setStatusTip("Open the window copied in this or another running copy of the program, "
                                    "with the same channel, colours, contrast and settings")
        self.act_paste_profile = QtGui.QAction("Paste Profile", self, shortcut="Ctrl+Shift+V", enabled=False,
                                               triggered=self.paste_profile)
        self.act_paste_profile.setStatusTip("Draw the line of the profile copied (right click on a profile's line ▸ "
                                            "Copy profile) on the active image, with its profile")
        self.profile_manager.copied_changed.connect(self._update_edit_actions)
        self.copy_actions = [self.act_copy, self.act_copy_scale, self.act_copy_vector, self.act_copy_vector_scale,
                             self.act_copy_data, self.act_copy_scale_bar]
        QtGui.QGuiApplication.clipboard().dataChanged.connect(self._update_paste_action)
        QtCore.QCoreApplication.instance().aboutToQuit.connect(
            lambda: clipboard.release_clipboard(int(self.winId())))
        self._update_paste_action()

        # Preview size of the data browser (tool bar buttons); Large at start.
        self.preview_size_group = QtGui.QActionGroup(self)
        self.preview_size_actions: dict[str, QtGui.QAction] = {}
        for tiles, name in zip((4, 3, 2, 1), PREVIEW_SIZES):
            action = QtGui.QAction(preview_size_icon(tiles), f"{name} previews", self, checkable=True)
            action.setToolTip(f"{name} previews")
            action.setStatusTip(f"Show the previews of the data browser {name.lower()}")
            action.triggered.connect(lambda _=False, n=name: self.set_preview_size(n))
            self.preview_size_group.addAction(action)
            self.preview_size_actions[name] = action
        self.preview_size_actions[DEFAULT_PREVIEW_SIZE].setChecked(True)

        # Icon size of the Image and Curve tool bars (View ▸ Icon Size, user's wish): Medium at start, kept for the next
        # start; the tools are laid out again on as many rows as they then need
        self.icon_size_group = QtGui.QActionGroup(self)
        self.icon_size_actions: dict[str, QtGui.QAction] = {}
        for name, pixels in TOOL_ICON_SIZES.items():
            action = QtGui.QAction(name, self, checkable=True)
            action.setStatusTip(f"Icons of {pixels} × {pixels} pixels in the Image and Curve tool bars (the tools on "
                                "as many rows as they then need)")
            action.triggered.connect(lambda _=False, n=name: self.set_icon_size(n))
            self.icon_size_group.addAction(action)
            self.icon_size_actions[name] = action
        chosen = self.settings.value(TOOL_ICON_SIZE_KEY, DEFAULT_TOOL_ICON_SIZE, type=str)
        self.icon_size_actions.get(chosen, self.icon_size_actions[DEFAULT_TOOL_ICON_SIZE]).setChecked(True)

        # Where the tool bars stand (View ▸ Tool Bar Position, user's wish): Top at first, kept for the next start
        self.tool_bar_area_group = QtGui.QActionGroup(self)
        self.tool_bar_area_actions: dict[str, QtGui.QAction] = {}
        for name in TOOL_BAR_AREAS:
            action = QtGui.QAction(name, self, checkable=True)
            lying = "horizontal" if name in ("Top", "Bottom") else "vertical"
            action.setStatusTip(f"Every tool bar {lying}, at the {name.lower()} of the workspace (the Image and Curve "
                                f"tools on as many {'rows' if lying == 'horizontal' else 'columns'} as they need)")
            action.triggered.connect(lambda _=False, n=name: self.set_tool_bar_area(n))
            self.tool_bar_area_group.addAction(action)
            self.tool_bar_area_actions[name] = action
        chosen = self.settings.value(TOOL_BAR_AREA_KEY, DEFAULT_TOOL_BAR_AREA, type=str)
        self.tool_bar_area_actions.get(chosen, self.tool_bar_area_actions[DEFAULT_TOOL_BAR_AREA]).setChecked(True)

        # Colour theme (View ▸ Theme, user's wish): Auto, Light, Dark, Light / Dark Schedule, Custom design (the colour
        # of every part, the workspace's picture) — kept for the next start
        self.theme_group = QtGui.QActionGroup(self)
        self.theme_actions: dict[str, QtGui.QAction] = {}
        for key, (text, tip) in theme.THEMES.items():
            action = QtGui.QAction(text, self, checkable=True)
            action.setStatusTip(tip)
            action.setToolTip(tip)
            action.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            self.theme_group.addAction(action)
            self.theme_actions[key] = action
        self.theme_actions[self._theme].setChecked(True)
        # The colours of graphs and maps for the light and the dark theme (user's wish)
        self.act_graph_colours = QtGui.QAction("Graph Colours...", self)
        tip = ("Graph colours: the program's colours of graphs and maps — background, axis lines and ticks, numbers, "
               "titles, grid lines — for the light and for the dark theme; whether they turn dark with the dark theme, "
               "and whether their copies and saved pictures keep the light colours")
        self.act_graph_colours.setStatusTip(tip)
        self.act_graph_colours.setToolTip(tip)
        self.act_graph_colours.triggered.connect(self.graph_colours_dialog)

    def _build_menus(self) -> None:
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        file_menu.addActions([self.act_open, self.act_heuristic, self.act_save_as, self.act_batch_export,
                              self.act_export_video, self.act_browser])
        file_menu.addSeparator()
        session_menu = file_menu.addMenu("Session")
        session_menu.setToolTipsVisible(True)
        session_menu.addActions([self.act_load_session, self.act_save_session])  # (also on the main tool bar)
        self.session_menu = session_menu
        file_menu.addSeparator()
        file_menu.addAction(self.act_representation)
        file_menu.addSeparator()
        file_menu.addAction(self.act_exit)
        file_menu.aboutToShow.connect(self._update_edit_actions)  # (Batch Export: the windows open now)
        self.file_menu = file_menu

        self.edit_menu = bar.addMenu("&Edit")
        self.edit_menu.addActions(self.copy_actions)
        self.edit_menu.addSeparator()
        self.edit_menu.addActions([self.act_paste, self.act_paste_profile])
        self.edit_menu.addSeparator()
        self.edit_menu.addAction(self.act_data_table)
        self.mdi.subWindowActivated.connect(self._update_edit_actions)
        self._update_edit_actions()

        view_menu = bar.addMenu("&View")
        size_menu = view_menu.addMenu("Preview Size")
        size_menu.addActions(list(self.preview_size_actions.values()))
        icon_menu = view_menu.addMenu("Icon Size")
        icon_menu.addActions(list(self.icon_size_actions.values()))
        area_menu = view_menu.addMenu("Tool Bar Position")
        area_menu.addActions(list(self.tool_bar_area_actions.values()))
        self.tool_bar_area_menu = area_menu
        workspace_menu = view_menu.addMenu("Grid Workspace")  # (user's wish: On, Off, data plots only, Edit...)
        workspace_menu.addActions([self.act_grid_on, self.act_grid_off])
        workspace_menu.addSeparator()
        workspace_menu.addActions([self.act_grid_plots_only, self.act_grid_edit])
        self.grid_workspace_menu = workspace_menu  # (self.grid_menu: Process ▸ Grid Spectroscopy)
        theme_menu = view_menu.addMenu("Theme")
        theme_menu.setToolTipsVisible(True)
        theme_menu.addActions([self.theme_actions[key] for key in theme.THEMES if key != "design"])
        theme_menu.addSeparator()
        theme_menu.addAction(self.theme_actions["design"])
        theme_menu.addSeparator()
        theme_menu.addAction(self.act_graph_colours)
        self._build_process_menu(bar.addMenu("&Process"))  # more tools (filters, FFT...) to come
        # Advanced process: the advanced tools (user's wish) — fitting, peaks and baselines of curve windows
        self.advanced_menu = bar.addMenu("&Advanced process")
        self._build_advanced_menu(self.advanced_menu)
        # Programming interface (user's wish): routines drawn as diagrams of the program's own tools — no code —,
        # run on one file or many (:mod:`.routine_editor`)
        self.programming_menu = bar.addMenu("Pro&gramming interface")
        self._build_programming_menu(self.programming_menu)

        self.window_menu = bar.addMenu("&Window")
        self.window_menu.aboutToShow.connect(self._update_window_menu)

        help_menu = bar.addMenu("&Help")
        help_menu.addAction(self.act_manual)
        help_menu.addAction(self.act_feedback)
        help_menu.addSeparator()
        help_menu.addActions([self.act_formats, self.act_license, self.act_about])
        self._view_menu = view_menu
        self._update_window_menu()  # (its fixed items there from the start: the search finds them)

        # The search box of the menu bar, right after Help (user's wish): the menu items and manual pages matching what
        # is typed drop down at once; Ctrl+F goes to it (:mod:`.menu_search`)
        natural = bar.sizeHint().height()  # (the box fits in the menu bar's own height)
        self._search_holder = corner = QtWidgets.QWidget(bar)  # (a parent: Python never deletes it)
        self.menu_search = MenuSearch(bar, open_page=lambda key: self.show_manual(key),
                                      tell=lambda text: self.statusBar().showMessage(text, 6000),
                                      skip=self._search_skips, parent=corner)
        corner_layout = QtWidgets.QHBoxLayout(corner)
        corner_layout.setContentsMargins(0, 0, 0, 0)
        corner_layout.addWidget(self.menu_search)
        self.menu_search.setFixedHeight(max(16, natural - 2))
        self._search_placer = MenuBarPlacer(bar, corner, help_menu.menuAction(), self)  # (after Help, kept there)
        find = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+F"), self)
        find.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        find.activated.connect(lambda: (self.menu_search.setFocus(), self.menu_search.selectAll()))

    def _search_skips(self, action: QtGui.QAction) -> bool:
        """The menu items the search leaves out: the list of open windows in the Window menu (it changes)."""
        return action.parent() is self.window_menu and re.match(r"&\d+ ", action.text()) is not None

    def _build_advanced_menu(self, menu: QtWidgets.QMenu) -> None:
        """Advanced process: Fitting ▸ Linear fit / Polynomial fit / Nonlinear curve fit / Custom defined fit,
        Peaks/dips and baseline — windows of curves only."""
        menu.setToolTipsVisible(True)
        self._advanced_tools: dict[int, QtWidgets.QDialog] = {}  # id(curve window) -> its fitting / peak tool
        # (submenus with a parent: PySide's addMenu("title") gives a menu that Python may delete)
        self.fitting_menu = QtWidgets.QMenu("&Fitting", menu)
        self.fitting_menu.setToolTipsVisible(True)
        menu.addMenu(self.fitting_menu)
        self.act_linear_fit = self.fitting_menu.addAction("&Linear fit...", lambda: self.curve_fit_dialog("linear"))
        self.act_linear_fit.setStatusTip(
            "Linear fit: a straight line fitted to a range of a curve chosen on the graph (a band to drag), with "
            "weights, fixed intercept / slope, the parameters with their errors, R², ANOVA, residuals, confidence and "
            "prediction bands — on the active window of curves")
        self.act_polynomial_fit = self.fitting_menu.addAction("&Polynomial fit...",
                                                              lambda: self.curve_fit_dialog("polynomial"))
        self.act_polynomial_fit.setStatusTip(
            "Polynomial fit: a polynomial of order 1 to 9 fitted to a range of a curve (a range can be left out, any "
            "coefficient fixed), the parameters with their errors, R², ANOVA, the best order, residuals and bands — "
            "on the active window of curves")
        self.act_nonlinear_fit = self.fitting_menu.addAction("&Nonlinear curve fit...", self.nonlinear_fit_dialog)
        self.act_nonlinear_fit.setStatusTip(
            "Nonlinear curve fit: a function (exponential decay or growth, Gauss, Lorentz, Voigt, Boltzmann, power "
            "law, sine...) fitted to a range of a curve by the Levenberg–Marquardt algorithm — starting values from "
            "the data, fixed parameters and bounds, iterations step by step, the parameters with their errors, derived "
            "parameters (FWHM, height...), R², ANOVA, residuals and bands — on the active window of curves")
        self.act_fd_fit = self.fitting_menu.addAction("&Force-distance curve fitting...", self.force_distance_dialog)
        self.act_fd_fit.setStatusTip(
            "Force-distance curve fitting: a model of the tip–sample force fitted to a range of a curve — non-contact "
            "(van der Waals of a sphere, cone, pyramid, flat cylinder; electrostatic) or contact (Hertz, Sneddon, "
            "pyramid, flat punch, DMT, a film on a substrate): Hamaker constant, Young's modulus, contact point, "
            "adhesion — with the Nonlinear curve fit's errors, bounds and bands — on the active window of curves")
        self.act_custom_fit = self.fitting_menu.addAction("&Custom defined fit...", self.custom_fit_dialog)
        self.act_custom_fit.setStatusTip(
            "Custom defined fit: any function written as a formula of x (several lines, conditions, exp, erf, Bessel, "
            "Fermi, Voigt..., physical constants) fitted to a range of a curve by the Levenberg–Marquardt algorithm — "
            "its parameters found in the formula, starting values automatic or from the data (peak position, "
            "width...), bounds, derived parameters with their errors; your functions kept for the next time and "
            "shared as files — on the active window of curves")
        self.act_peaks = menu.addAction("Peaks/dips and &baseline...", self.peak_analyzer_dialog)
        self.act_peaks.setStatusTip(
            "Peak Analyzer: a baseline (constant, anchor points, another curve, polynomial without the gap, "
            "asymmetric least squares...) subtracted or divided, then the peaks and dips found and integrated "
            "(centre, height, FWHM, area; Δ of a superconducting gap) — on the active window of curves")
        self.advanced_actions = [self.act_linear_fit, self.act_polynomial_fit, self.act_nonlinear_fit,
                                 self.act_fd_fit, self.act_custom_fit, self.act_peaks]
        self.gap_menu = QtWidgets.QMenu("&Superconducting gap", menu)
        self.gap_menu.setToolTipsVisible(True)
        menu.addMenu(self.gap_menu)
        self.act_gap_fit = self.gap_menu.addAction("SC &gap fit...", lambda: self.gap_fit_dialog())
        self.act_gap_fit.setStatusTip(
            "Superconducting gap fit of a spectrum (a curve, or the spectrum cut of a line or gate map): BCS, Dynes, "
            "gap distributions, anisotropic and nodal gaps (d-wave, d + s, d + is, p-wave), two and three gaps, "
            "McMillan two-band, Abrikosov–Gor'kov and Maki pair breaking — with thermal broadening (temperature fixed "
            "or fitted), a normal or superconducting tip, lock-in broadening, the background, the best fit, and every "
            "spectrum of a map")
        self.act_gap_batch = self.gap_menu.addAction("&Multiple curve fit...", self.gap_batch_dialog)
        self.act_gap_batch.setStatusTip(
            "Multiple curve fit: the curves ticked among those of the windows open (curves, spectrum cuts of line and "
            "gate maps, grid spectra) fitted one after the other by the same sequence as a Superconducting gap fit "
            "window (its model, temperature, background, range, fixed parameters...) — the parameters of every curve "
            "in a table and a window (e.g. Δ against temperature)")
        self._batches: dict[str, MultipleCurveFitDialog] = {}  # (the Multiple curve fit windows: one of each kind)
        self.kondo_menu = QtWidgets.QMenu("&Kondo resonance", menu)
        self.kondo_menu.setToolTipsVisible(True)
        menu.addMenu(self.kondo_menu)
        self.act_kondo_fit = self.kondo_menu.addAction("&Kondo fit...", lambda: self.kondo_fit_dialog())
        self.act_kondo_fit.setStatusTip(
            "Kondo resonance fit of a spectrum (a curve, or the spectrum cut of a line or gate map): Lorentzian, Fano "
            "and Frota line shapes, single or split by a magnetic field — with thermal broadening (temperature fixed "
            "or fitted), lock-in broadening, the background, the best fit, and the Kondo temperature from the width "
            "(at T = 0, Fermi liquid, Frota after Jacob)")
        self.act_kondo_batch = self.kondo_menu.addAction("&Multiple curve fit...", self.kondo_batch_dialog)
        self.act_kondo_batch.setStatusTip(
            "Multiple curve fit: the curves ticked among those of the windows open (curves, spectrum cuts of line and "
            "gate maps, grid spectra) fitted one after the other by the same sequence as a Kondo fit window (its line "
            "shape, temperature, background, range, fixed parameters...) — the parameters of every curve in a table "
            "and a window (e.g. the width or T_K against the temperature or the magnetic field)")
        menu.addSeparator()
        # Gate dependent STS: from the files chosen in the data browser (any window may be active)
        self.act_gate_sts = menu.addAction("&Gate dependent STS analysis...", lambda: self.gate_sts_dialog())
        self.act_gate_sts.setStatusTip(
            "Gate dependent STS: the spectra selected in the data browser (one file per gate voltage) as a map of "
            "dI/dV against bias and gate, with its cuts — gate voltages from the file names or the headers; each "
            "Plot opens a new gate window")
        # Gate dependent imaging: images (windows, files) measured at several gate voltages as one stack against the
        # gate, shown as a QPI stack (any window may be active)
        self.act_gate_imaging = menu.addAction("Gate dependent &imaging analysis...",
                                               lambda: self.gate_imaging_dialog())
        self.act_gate_imaging.setStatusTip(
            "Gate dependent imaging: images measured one after the other at several gate voltages and one bias "
            "(topography, constant-current or constant-height current, dI/dV maps...: image windows of the workspace "
            "or files; the gate voltage from the file names or the headers) as one stack against x, y and the gate — "
            "the maps in 3D, line cuts along the lattice directions (the signal along a line against the gate), the "
            "Fourier transform of each map against the gate, a gate swept up and down taken apart")
        # Lawler–Fujita: the distortions of an atomically resolved image (the active image window), e.g. before QPI
        self.act_lawler_fujita = menu.addAction("&Lawler–Fujita correction...", lambda: self.lawler_fujita_dialog())
        self.act_lawler_fujita.setStatusTip(
            "Lawler–Fujita correction of the active image window (topography, dI/dV, current...): the slow distortions "
            "of the scan removed from its atomic lattice (Bragg peaks found or chosen, onto the measured or an ideal "
            "square / hexagonal lattice), with the Fourier transforms before and after, the displacement field, the "
            "lattice phases and the strain — every channel corrected alike in a new window, other windows too (e.g. "
            "the maps of a QPI series)")
        # QPI: dI/dV maps (image windows, files) or a grid as one stack against the energy (any window may be active)
        self.act_qpi = menu.addAction("&QPI data analysis...", lambda: self.qpi_dialog())
        self.act_qpi.setStatusTip(
            "QPI data analysis: dI/dV maps measured one bias at a time (image windows of the workspace or files; the "
            "dI/dV channel and the bias read from each file) or the maps of a grid spectroscopy, as one stack against "
            "x, y and the energy — line cuts give the dispersion; its Fourier transform gives the QPI against qx, qy "
            "and the energy, with cuts E against q as in ARPES")
        # Geometric phase analysis: the modulations of an image (lattice, CDW, PDW, moiré) — an image window, or a
        # stack of maps against the energy; the gap map of a grid (its modulation: a PDW)
        self.gpa_menu = QtWidgets.QMenu("&Geometric phase analysis (GPA)", menu)
        self.gpa_menu.setToolTipsVisible(True)
        menu.addMenu(self.gpa_menu)
        self.act_gpa_image = self.gpa_menu.addAction("&Image (topography, dI/dV map, gap map...)...",
                                                     lambda: self.gpa_dialog(stack=False))
        self.act_gpa_image.setStatusTip(
            "Geometric phase analysis of the active image window: the lattice and the modulations (CDW, PDW, moiré) "
            "found or clicked on its Fourier transform, as maps of their amplitude, phase and local wave vector — the "
            "commensurability, the topological defects (vortices, dislocations), the phase relative to the lattice, "
            "the strain, a moiré's twist angle and heterostrain, and two modulations compared (e.g. a CDW against a "
            "PDW)")
        self.act_gpa_stack = self.gpa_menu.addAction("&Maps against the energy (grid, QPI stack)...",
                                                     lambda: self.gpa_dialog(stack=True))
        self.act_gpa_stack.setStatusTip(
            "Geometric phase analysis of the maps of the active grid spectroscopy or QPI stack (real space): each "
            "map's as for an image, and the amplitude and phase of each modulation against the energy (e.g. a CDW's "
            "contrast reversal across the Fermi level)")
        self.gpa_menu.addSeparator()
        self.act_gap_map = self.gpa_menu.addAction("&Gap map of a grid (for a PDW)...", lambda: self.gap_map_dialog())
        self.act_gap_map.setStatusTip(
            "Gap map of the active grid spectroscopy: Δ(r) from the coherence peaks of each spectrum, as an image "
            "window — its geometric phase analysis shows a modulation of the gap (a pair density wave)")
        # Spectroscopic maps: maps made of the spectra of a grid (a fit of each, what is measured on each, the
        # setpoint-free ratios) and the radial average of a map about points
        self.maps_menu = QtWidgets.QMenu("&Spectroscopic maps", menu)
        self.maps_menu.setToolTipsVisible(True)
        menu.addMenu(self.maps_menu)
        self.act_fit_map = self.maps_menu.addAction("&Fit every spectrum of a grid...", lambda: self.fit_map_dialog())
        self.act_fit_map.setStatusTip(
            "Fit every spectrum of the active grid with the settings of an open fit window (superconducting gap, Kondo "
            "resonance, nonlinear or custom defined function): maps of each parameter with its error, R² and the "
            "reduced χ² — starting values from the neighbouring point, the spectra averaged k × k if wanted; a click "
            "on the map shows that point's spectrum with its fit")
        self.act_feature_map = self.maps_menu.addAction("Feature and &integral maps of a grid...",
                                                        lambda: self.feature_map_dialog())
        self.act_feature_map.setStatusTip(
            "Feature and integral maps of the active grid: the value at an energy (e.g. the zero-bias conductance), "
            "the mean or integral over a range (spectral weight), a peak or a dip in a range — its energy, value, "
            "prominence, FWHM and area — measured on every spectrum")
        self.act_ratio_map = self.maps_menu.addAction("Setpoint-free &ratio maps (Z, R)...",
                                                      lambda: self.ratio_map_dialog())
        self.act_ratio_map.setStatusTip(
            "Setpoint-free ratio maps of the active grid or QPI stack: Z(r, E) = g(r, +E)/g(r, −E) or R(r, E) = "
            "I(r, +E)/|I(r, −E)| — the setpoint effect cancels —, as a QPI stack against E > 0 (its Fourier "
            "transform: the QPI of the ratio maps)")
        self.act_radial = self.maps_menu.addAction("&Radial average and circle cut around a point...",
                                                   lambda: self.radial_average_dialog())
        self.act_radial.setStatusTip(
            "Radial average of the active image or grid about one or several centres clicked (vortices, impurities): "
            "the profile with its spread, a vortex core fitted (ξ); or a circle cut: the map along a circle against "
            "the angle (its strongest n-fold harmonic); of a grid also every map: the signal against the distance "
            "(or the angle) and the energy")
        self.act_isosurface = self.maps_menu.addAction("&Iso-surface (3D)...", lambda: self.isosurface_dialog())
        self.act_isosurface.setStatusTip(
            "Iso-surface of the active grid or QPI stack: the surface where its signal equals a level, in the box of "
            "X, Y and the energy, turned and tilted with the mouse (marching tetrahedra; user's wish)")
        # ncAFM: the force of a frequency shift curve Δf(z); the contact potential difference of Δf(V) curves
        menu.addSeparator()
        self.act_force = menu.addAction("&Frequency shift deconvolution...",
                                        lambda: self.force_deconvolution_dialog())
        self.act_force.setStatusTip(
            "Frequency shift deconvolution of the active window of Δf(Z) curves (FM-AFM): the tip–sample force, the "
            "energy and the force gradient by Sader–Jarvis, the matrix method, or the small- and large-amplitude "
            "approximations — with the formulas, the cantilever (f0, k, amplitude) from the file when written there, "
            "the long-range Δf subtracted, and the Δf of the force as a check; Create window opens the force")
        self.act_kpfm = menu.addAction("&KPFM analysis...", lambda: self.kpfm_dialog())
        self.act_kpfm.setStatusTip(
            "KPFM analysis: Δf(V) curves fitted by a parabola, its vertex the contact potential difference V_CPD — "
            "one curve, several (a window of curves, or the files selected in the data browser: a table and a map in "
            "their order), a line spectroscopy (V_CPD along the line) or a grid (the V_CPD map, with line cuts)")
        # Magnetic force microscopy: the tools of MFM images (the active image window)
        self.mfm_menu = QtWidgets.QMenu("&Magnetic force microscopy...", menu)
        self.mfm_menu.setToolTipsVisible(True)
        menu.addMenu(self.mfm_menu)
        self.mfm_actions = {}
        for key, text, tip in (
                ("gradient", "&Force gradient...", "Force gradient: the MFM phase, frequency shift or amplitude as the "
                 "force gradient on the tip (or F′/μ0), from the cantilever's spring constant, quality factor, "
                 "frequency and amplitude"),
                ("lift_shift", "&Lift height shift...", "Lift height shift: the image as it would be higher (blurred) "
                 "or lower (sharpened, the noise limited), each spatial frequency decaying as e^(−kz)"),
                ("lift_difference", "Lift height &difference...", "Lift height difference: how much higher a second "
                 "image of the area was measured — this one moved away until it matches best, with the mismatch "
                 "against the height"),
                ("tilt", "Cantilever &tilt correction...", "Cantilever tilt correction: the asymmetry from a tip "
                 "tilted from the normal removed (or added to a simulated image)"),
                ("stray_field", "&Stray field simulation...", "Stray field simulation: the field H_z, H_x, its "
                 "derivatives, or the force / force gradient on a tip, above perpendicular media (the domains of the "
                 "image), longitudinal media or a current stripe"),
                ("transfer", "Tip transfer f&unction...", "Tip transfer function: estimated from an image of a "
                 "reference sample and its calculated field, or used to recover the stray field from an image "
                 "(quantitative MFM, Wiener-regularised)"),
                ("separation", "&Magnetic and non-magnetic signals...", "Magnetic and non-magnetic signals: two images "
                 "of opposite tip magnetisation — half their difference the magnetic part, half their sum the "
                 "electrostatic and topographic rest"),
                ("domains", "Domain &analysis...", "Domain analysis: up / down share, domain wall length and density, "
                 "domain width, period from the spectrum, domains and bubbles (skyrmions) with their sizes")):
            action = self.mfm_menu.addAction(text, lambda *_args, k=key: self.mfm_dialog(k))
            action.setStatusTip(f"{tip} — on the active image window")
            action.setToolTip(action.statusTip())
            self.mfm_actions[key] = action
        # Nanomechanical analysis (user's wish): force curves (indentation, adhesion, stretching, viscoelasticity),
        # cantilever calibration, force volume maps — each tool a window of its own (:mod:`.nanomech_tools`)
        self.nanomech_menu = QtWidgets.QMenu("&Nanomechanical analysis...", menu)
        self.nanomech_menu.setToolTipsVisible(True)
        menu.addMenu(self.nanomech_menu)
        self.nanomech_actions = {}
        for key, (cls, text, tip) in NANO_TOOLS.items():
            if key in ("energy", "dfs", "forcemap"):
                self.nanomech_menu.addSeparator()  # (indentation | adhesion and molecules | energy and time | maps)
            action = self.nanomech_menu.addAction(text, lambda *_args, k=key: self.nanomech_dialog(k))
            action.setStatusTip(tip)
            action.setToolTip(tip)
            self.nanomech_actions[key] = action
        menu.addSeparator()
        # Miscellaneous (user's wish): the tools that are not SPM processing — synthetic images, colour palettes, the
        # outlines of vdW heterostructures on their optical picture
        self.misc_menu = QtWidgets.QMenu("&Miscellaneous", menu)
        self.misc_menu.setToolTipsVisible(True)
        menu.addMenu(self.misc_menu)
        # Synthetic image (user's wish): an image made from a model — a lattice, plane waves, steps, islands — to try
        # the tools on (no window of the workspace needed; one window, kept open)
        self.act_synthetic = self.misc_menu.addAction("Synthetic &image...", lambda: self.synthetic_image_dialog())
        self.act_synthetic.setStatusTip(
            "Synthetic image: an image made from a model — an atomic lattice (any kind or a material, with a domain "
            "wall, a periodic distortion or modulation, vacancies), plane waves (amplitude, period, direction and "
            "phase of each), steps, islands and bumps, or a moiré lattice of twisted layers (two materials or n "
            "layers, the program's or your own, strains, commensurate twists, twist series) — with a tilt, noise and "
            "line noise if wanted; the image and its Fourier transform follow the settings, Create window opens it (an "
            "image whose answer is known, to try the tools on)")
        self._synthetic_dialog: SyntheticImageDialog | None = None
        # Color palette generator: colour palettes of their own (no window of the workspace needed)
        self.palette_menu = QtWidgets.QMenu("Color &palette generator", self.misc_menu)
        self.palette_menu.setToolTipsVisible(True)
        self.misc_menu.addMenu(self.palette_menu)
        self.act_palette_image = self.palette_menu.addAction("Palette from &image...",
                                                             lambda: self.palette_generator_dialog("image"))
        self.act_palette_image.setStatusTip(
            "Palette from image: a colour palette read along a picture of a colour bar (PNG, TIFF, JPEG), with the "
            "number of control points chosen — saved as a *.lut palette (straight in the palettes folder if "
            "wanted), a *.pal colour table or a *.cpal colour ramp")
        self.act_palette_matplotlib = self.palette_menu.addAction("Palette from &Matplotlib...",
                                                                  lambda: self.palette_generator_dialog("matplotlib"))
        self.act_palette_matplotlib.setStatusTip(
            "Palette from Matplotlib: any colour map of Matplotlib as a colour palette, with the number of control "
            "points chosen — saved as a *.lut palette (straight in the palettes folder if wanted), a *.pal colour "
            "table or a *.cpal colour ramp")
        self._palette_generators: dict[str, PaletteGeneratorDialog] = {}  # source -> its window (one each)
        self.misc_menu.addSeparator()
        # vdW heterostructures edges (user's wish): the edges of the 2D materials of a stack drawn on its optical
        # picture, from AFM images of it and from the picture (one window, kept open) — marked Beta (user's wish: not
        # yet finished nor fully tested)
        self.act_vdw_edges = self.misc_menu.addAction("&vdW heterostructures edges (Beta)...",
                                                      lambda: self.heterostructure_dialog())
        self.act_vdw_edges.setStatusTip(
            "vdW heterostructures edges: the edges of the 2D materials of a van der Waals stack (graphene, hBN, "
            "graphite...) drawn on its optical picture — the AFM images of the workspace (topography, phase, "
            "amplitude...) put on the picture at their true size (dragged, aligned automatically or by point pairs), "
            "each material found from points picked on them and on the picture (the metal contacts left out if "
            "wanted); the lines styled (colour, width, solid, dashed...) and adjusted by hand; Create window opens the "
            "picture with the outlines and their legend")
        self._heterostructure_dialog = None
        for action in (*self.advanced_actions, self.act_gap_fit, self.act_gap_batch, self.act_kondo_fit,
                       self.act_kondo_batch,
                       self.act_gate_sts, self.act_gate_imaging, self.act_lawler_fujita, self.act_qpi,
                       self.act_gpa_image, self.act_gpa_stack,
                       self.act_gap_map, self.act_fit_map, self.act_feature_map, self.act_ratio_map, self.act_radial, self.act_isosurface,
                       self.act_force, self.act_kpfm, self.act_synthetic, self.act_palette_image,
                       self.act_palette_matplotlib, self.act_vdw_edges):
            action.setToolTip(action.statusTip())
        menu.aboutToShow.connect(self._update_advanced_actions)
        self.mdi.subWindowActivated.connect(self._update_advanced_actions)
        self._update_advanced_actions()

    def _update_advanced_actions(self, *_args) -> None:
        """The fitting and peak tools work on windows of curves only; the gap and Kondo fits also on line, gate and
        grid maps (their spectrum)."""
        widget = self.active_data_window()
        curves = isinstance(widget, SpectrumWindow) and bool(widget.plotted_curves(widget.plot))
        for action in self.advanced_actions:
            action.setEnabled(curves)
        self.act_gap_fit.setEnabled(curves or isinstance(widget, (LineWindow, GridWindow)))
        self.act_kondo_fit.setEnabled(curves or isinstance(widget, (LineWindow, GridWindow)))
        self.act_force.setEnabled(curves)  # (KPFM analysis: any window — the data browser's files too)
        for action in (self.act_gap_batch, self.act_kondo_batch):  # (any window of the workspace, or the browser's)
            action.setEnabled(bool(self._spectrum_sources()) or bool(self.browser_windows))
        self.act_lawler_fujita.setEnabled(isinstance(widget, ImageWindow) and not isinstance(widget, MovieWindow))
        self.act_gpa_image.setEnabled(isinstance(widget, ImageWindow) and not isinstance(widget, MovieWindow))
        self.act_gpa_stack.setEnabled(self._real_space_grid(widget))
        self.act_gap_map.setEnabled(self._energy_grid(widget))
        for action in (self.act_fit_map, self.act_feature_map):
            action.setEnabled(self._real_space_grid(widget))
        self.act_ratio_map.setEnabled(self._energy_grid(widget))
        self.act_isosurface.setEnabled(isinstance(widget, GridWindow) and not widget.dataset.is_line)
        self.act_radial.setEnabled(self._real_space_grid(widget)
                                   or (isinstance(widget, ImageWindow) and not isinstance(widget, MovieWindow)))
        image = isinstance(widget, ImageWindow) and not isinstance(widget, MovieWindow)
        for action in self.mfm_actions.values():  # (MFM: images)
            action.setEnabled(image)
        for key, action in self.nanomech_actions.items():  # (each tool: the windows it works on)
            action.setEnabled(NANO_TOOLS[key][0].accepts(widget))

    @staticmethod
    def _real_space_grid(widget) -> bool:
        """A grid spectroscopy or a stack of maps in real space (not a QPI stack's Fourier transform)."""
        from ..processing.qpi import is_qpi_transform

        return isinstance(widget, GridWindow) and not is_qpi_transform(widget.dataset)

    @classmethod
    def _energy_grid(cls, widget) -> bool:
        """A grid or a stack of maps in real space against the energy (the gap map, the ratio maps of ±E): not a stack
        against the gate voltage."""
        from ..processing.gate_imaging import is_gate_stack

        return cls._real_space_grid(widget) and not is_gate_stack(widget.dataset)

    def _spectrum_sources(self) -> list[tuple[str, DataWindow, QtWidgets.QWidget]]:
        """(name, window, graph) of the data windows of the workspace with spectra: windows of curves (with curves
        plotted), line, gate and grid maps (their spectrum graph)."""
        out = []
        for sub in self.data_windows():
            widget = sub.widget()
            if isinstance(widget, SpectrumWindow):
                if widget.plotted_curves(widget.plot):
                    out.append((widget.dataset.name, widget, widget.plot))
            elif isinstance(widget, (LineWindow, GridWindow)):
                out.append((widget.dataset.name, widget, widget.spectrum))
        return out

    def _gap_fit_windows(self) -> list[GapFitDialog]:
        """The Superconducting gap fit windows open."""
        return [d for d in list(self._advanced_tools.values()) if isinstance(d, GapFitDialog)]

    def _kondo_fit_windows(self) -> list[KondoFitDialog]:
        """The Kondo fit windows open."""
        return [d for d in list(self._advanced_tools.values()) if isinstance(d, KondoFitDialog)]

    def _open_advanced_tool(self, widget: SpectrumWindow, dialog: QtWidgets.QDialog) -> QtWidgets.QDialog:
        """Show a fitting / peak tool of a window of curves beside it (one at a time per window: they draw their
        ranges on its graph)."""
        previous = self._advanced_tools.pop(id(widget), None)
        if previous is not None:
            try:
                previous.close()
            except RuntimeError:  # (already gone)
                pass
        key = id(widget)
        self._advanced_tools[key] = dialog
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        dialog.destroyed.connect(lambda *_args, k=key, d=dialog: self._advanced_tools.pop(k, None)
                                 if self._advanced_tools.get(k) is d else None)
        frame = self.geometry()
        dialog.move(max(frame.left(), frame.right() - dialog.width() - 30), frame.top() + 90)  # (the graph free)
        dialog.show()
        dialog.raise_()
        return dialog

    def curve_fit_dialog(self, kind: str = "linear") -> CurveFitDialog | None:
        """Advanced process ▸ Fitting ▸ Linear fit / Polynomial fit of the active window of curves: the range on its
        graph, the fitted curve drawn on it (:class:`.fit_tools.CurveFitDialog`)."""
        title = "Linear fit" if kind == "linear" else "Polynomial fit"
        widget = self._active_spectrum_window(title)
        if widget is None:
            return None
        try:
            dialog = CurveFitDialog(widget, widget.plot, kind, parent=self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        self._open_advanced_tool(widget, dialog)
        self.statusBar().showMessage(f"{title}: drag the blue band on the graph (or its edges) to choose the range "
                                     "fitted", 10000)
        return dialog

    def nonlinear_fit_dialog(self) -> NonlinearFitDialog | None:
        """Advanced process ▸ Fitting ▸ Nonlinear curve fit of the active window of curves
        (:class:`.nlfit_dialog.NonlinearFitDialog`)."""
        title = "Nonlinear curve fit"
        widget = self._active_spectrum_window(title)
        if widget is None:
            return None
        try:
            dialog = NonlinearFitDialog(widget, widget.plot, parent=self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        self._open_advanced_tool(widget, dialog)
        self.statusBar().showMessage(f"{title}: choose the function; the range fitted is the blue band on the graph; "
                                     "then Fit until converged", 10000)
        return dialog

    def force_distance_dialog(self) -> ForceDistanceFitDialog | None:
        """Advanced process ▸ Fitting ▸ Force-distance curve fitting of the active window of curves
        (:class:`.nlfit_dialog.ForceDistanceFitDialog`)."""
        title = "Force-distance curve fitting"
        widget = self._active_spectrum_window(title)
        if widget is None:
            return None
        try:
            dialog = ForceDistanceFitDialog(widget, widget.plot, parent=self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        self._open_advanced_tool(widget, dialog)
        self.statusBar().showMessage(f"{title}: choose the model (non-contact or contact; contact towards smaller X); "
                                     "the range fitted is the blue band on the graph; then Fit until converged", 10000)
        return dialog

    def mfm_dialog(self, kind: str) -> list[QtWidgets.QMdiSubWindow]:
        """Advanced process ▸ Magnetic force microscopy ▸ … (:mod:`.mfm_tools`): the tool's window on the active image
        window; Create window opens its results (images, and curves: a transfer function's or a spectrum's)."""
        widget = self.active_data_window()
        cls = MFM_DIALOGS[kind]
        if not isinstance(widget, ImageWindow) or isinstance(widget, MovieWindow):
            self.statusBar().showMessage(f"{cls.TITLE}: select an image window first", 5000)
            return []
        try:
            dialog = cls(widget, self, store=self.settings,
                         others=lambda: [w for w in self.image_windows() if not isinstance(w, MovieWindow)])
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, cls.TITLE, str(exc))
            return []
        if hasattr(dialog, "set_mask"):
            dialog.set_mask.connect(self._grains_as_mask)
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            datasets = dialog.results()
        finally:
            dialog.deleteLater()
        opened = []
        for dataset in datasets:
            if isinstance(dataset, ImageData):
                opened.append(self._open_derived(widget, dataset, keep_channel=False))
            else:
                opened.append(self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)}))
        if opened:
            self.statusBar().showMessage(f"{cls.TITLE}: opened “{datasets[0].name}”", 6000)
        return opened

    def isosurface_dialog(self, widget: DataWindow | None = None) -> IsosurfaceDialog | None:
        """Advanced process ▸ Spectroscopic maps ▸ Iso-surface (3D) of the active grid or QPI stack (or ``widget``)
        (:class:`.isosurface_dialog.IsosurfaceDialog`), a window of its own."""
        widget = widget if widget is not None else self.active_data_window()
        if not isinstance(widget, GridWindow):
            self.statusBar().showMessage("Iso-surface (3D): select a grid spectroscopy or a QPI stack first", 5000)
            return None
        try:
            dialog = IsosurfaceDialog(widget, parent=self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Iso-surface (3D)", str(exc))
            return None
        return self._show_panel(dialog, "Iso-surface (3D): choose the level; drag the view to turn it")

    def nanomech_dialog(self, kind: str, widget: DataWindow | None = None) -> QtWidgets.QDialog | None:
        """Advanced process ▸ Nanomechanical analysis ▸ … (:mod:`.nanomech_tools`): the tool's window on the active data
        window (or ``widget``) — a window of its own; its Create window buttons open their results."""
        cls = NANO_TOOLS[kind][0]
        widget = widget if widget is not None else self.active_data_window()
        if not cls.accepts(widget):
            self.statusBar().showMessage(cls.refusal(), 6000)
            return None
        try:
            dialog = cls(widget, parent=self, store=self.settings,
                         others=lambda: [w.widget() for w in self.data_windows()])
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, cls.TITLE, str(exc))
            return None
        return self._show_panel(dialog, f"{cls.TITLE}: check the settings; Create window opens the result")

    def palette_generator_dialog(self, source: str = "image") -> PaletteGeneratorDialog:
        """Advanced process ▸ Miscellaneous ▸ Color palette generator ▸ Palette from image / from Matplotlib
        (:class:`.palette_generator.PaletteGeneratorDialog`): one window each, not tied to the windows of the
        workspace (shown again when open)."""
        dialog = self._palette_generators.get(source)
        if dialog is not None:
            try:
                dialog.show()
                dialog.raise_()
                dialog.activateWindow()
                return dialog
            except RuntimeError:  # (already gone)
                pass
        dialog = PaletteGeneratorDialog(source, parent=self, store=self.settings)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.saved.connect(lambda path: self.statusBar().showMessage(f"Palette saved: {path}", 10000))
        dialog.destroyed.connect(lambda *_args, s=source, d=dialog: self._palette_generators.pop(s, None)
                                 if self._palette_generators.get(s) is d else None)
        self._palette_generators[source] = dialog
        dialog.show()
        return dialog

    def synthetic_image_dialog(self) -> SyntheticImageDialog:
        """Advanced process ▸ Miscellaneous ▸ Synthetic image (:class:`.synthesis_dialog.SyntheticImageDialog`): one
        window, not tied to the windows of the workspace (shown again when open); Create window opens its image."""
        dialog = self._synthetic_dialog
        if dialog is not None:
            try:
                dialog.show()
                dialog.raise_()
                dialog.activateWindow()
                return dialog
            except RuntimeError:  # (already gone)
                pass
        dialog = SyntheticImageDialog(parent=self, store=self.settings)
        dialog.destroyed.connect(lambda *_args, d=dialog: self._forget_synthetic(d))
        self._synthetic_dialog = dialog
        return self._show_panel(dialog, "Synthetic image: choose the model and its settings; Create window opens the "
                                        "image")

    def _forget_synthetic(self, dialog) -> None:
        if self._synthetic_dialog is dialog:
            self._synthetic_dialog = None

    def heterostructure_dialog(self):
        """Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges
        (:class:`.heterostructure_dialog.HeterostructureDialog`): one window, not tied to a window of the workspace
        (shown again when open, its AFM images listed again); Create window opens the picture with the outlines."""
        dialog = self._heterostructure_dialog
        if dialog is not None:
            try:
                dialog.show()
                dialog.raise_()
                dialog.activateWindow()
                dialog.refresh_sources()
                return dialog
            except RuntimeError:  # (already gone)
                pass
        from .heterostructure_dialog import HeterostructureDialog  # (here: the start-up stays quick)

        dialog = HeterostructureDialog(lambda: [w for w in self.image_windows() if not isinstance(w, MovieWindow)],
                                       parent=self, store=self.settings, active=self.active_data_window())
        dialog.destroyed.connect(lambda *_args, d=dialog: self._forget_heterostructure(d))
        self._heterostructure_dialog = dialog
        return self._show_panel(dialog, "vdW heterostructures edges: tick the AFM images, open the optical picture, "
                                        "place the AFM frames on it and click each material")

    def _forget_heterostructure(self, dialog) -> None:
        if self._heterostructure_dialog is dialog:
            self._heterostructure_dialog = None

    def custom_fit_dialog(self) -> CustomFitDialog | None:
        """Advanced process ▸ Fitting ▸ Custom defined fit of the active window of curves: a function written by the
        user (:class:`.custom_fit_dialog.CustomFitDialog`)."""
        title = "Custom defined fit"
        widget = self._active_spectrum_window(title)
        if widget is None:
            return None
        try:
            dialog = CustomFitDialog(widget, widget.plot, parent=self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        self._open_advanced_tool(widget, dialog)
        self.statusBar().showMessage(f"{title}: write the formula of y (Function Definition); the range fitted is the "
                                     "blue band on the graph; then Fit until converged", 10000)
        return dialog

    def gap_fit_dialog(self, widget: DataWindow | None = None) -> GapFitDialog | None:
        """Advanced process ▸ Superconducting gap ▸ SC gap fit: of the active window of curves (or of
        ``widget``), or of the spectrum (cut) of the active line, gate or grid map (:class:`.gap_dialog.GapFitDialog`)."""
        title = "Superconducting gap fit"
        widget = widget if widget is not None else self.active_data_window()
        if isinstance(widget, SpectrumWindow):
            plot = widget.plot
        elif isinstance(widget, (LineWindow, GridWindow)):
            plot = widget.spectrum
        else:
            self.statusBar().showMessage(f"{title}: select a window of curves, or a line, gate or grid map", 5000)
            return None
        try:
            dialog = GapFitDialog(widget, plot, parent=self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        self._open_advanced_tool(widget, dialog)
        self.statusBar().showMessage(f"{title}: choose the model and the temperature; the range fitted is the blue "
                                     "band on the spectrum; then Fit until converged or Best fit", 10000)
        return dialog

    def kondo_fit_dialog(self, widget: DataWindow | None = None) -> KondoFitDialog | None:
        """Advanced process ▸ Kondo resonance ▸ Kondo fit: of the active window of curves (or of ``widget``), or of the
        spectrum (cut) of the active line, gate or grid map (:class:`.kondo_dialog.KondoFitDialog`)."""
        title = "Kondo fit"
        widget = widget if widget is not None else self.active_data_window()
        if isinstance(widget, SpectrumWindow):
            plot = widget.plot
        elif isinstance(widget, (LineWindow, GridWindow)):
            plot = widget.spectrum
        else:
            self.statusBar().showMessage(f"{title}: select a window of curves, or a line, gate or grid map", 5000)
            return None
        try:
            dialog = KondoFitDialog(widget, plot, parent=self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        self._open_advanced_tool(widget, dialog)
        self.statusBar().showMessage(f"{title}: choose the line shape and the temperature; the range fitted is the "
                                     "blue band on the spectrum; then Fit until converged or Best fit", 10000)
        return dialog

    def gap_batch_dialog(self) -> MultipleCurveFitDialog:
        """Advanced process ▸ Superconducting gap ▸ Multiple curve fit: the curves of the windows open fitted by the
        same sequence as a Superconducting gap fit window (:class:`.gap_batch.MultipleCurveFitDialog`; one at a time:
        shown again, its lists brought up to date)."""
        return self._batch_dialog("gap")

    def kondo_batch_dialog(self) -> MultipleCurveFitDialog:
        """Advanced process ▸ Kondo resonance ▸ Multiple curve fit (user's wish, as the Superconducting gap's): the
        curves of the windows open fitted by the same sequence as a Kondo fit window."""
        return self._batch_dialog("kondo")

    def _browser_selection(self) -> list[Path]:
        """The files selected in the data browsers open (in each one's order), for Multiple curve fit."""
        paths: list[Path] = []
        for window in list(self.browser_windows):
            try:
                paths += window.widget().selected_paths()
            except (RuntimeError, AttributeError):  # (closed)
                continue
        return list(dict.fromkeys(paths))

    def _open_file_window(self, path: Path, channel: str = "") -> DataWindow | None:
        """A file opened in a new window (Multiple curve fit: a fit window needs one), its ``channel`` plotted; its
        window, None if none was opened."""
        before = {id(w) for w in self.data_windows()}
        self.open_paths([Path(path)])
        new = [w.widget() for w in self.data_windows() if id(w) not in before]
        widget = new[-1] if new else None
        if isinstance(widget, SpectrumWindow) and channel:
            labels = [c.label for c in widget.dataset.channels]
            if channel in labels:
                widget.channel_list.item(labels.index(channel)).setCheckState(QtCore.Qt.CheckState.Checked)
                QtWidgets.QApplication.processEvents()
        return widget

    def _batch_dialog(self, kind: str) -> MultipleCurveFitDialog:
        """The Multiple curve fit window of ``kind`` ("gap", "kondo"): one of each at a time."""
        dialog = self._batches.get(kind)
        if dialog is not None:
            try:
                dialog.refresh()
                dialog.show()
                dialog.raise_()
                return dialog
            except RuntimeError:  # (closed)
                self._batches.pop(kind, None)
        templates, open_fit = ((self._gap_fit_windows, self.gap_fit_dialog) if kind == "gap"
                               else (self._kondo_fit_windows, self.kondo_fit_dialog))
        dialog = MultipleCurveFitDialog(self._spectrum_sources, templates, lambda widget, _plot: open_fit(widget),
                                        parent=self, store=self.settings, kind=kind,
                                        browser_files=self._browser_selection, open_file=self._open_file_window)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        dialog.destroyed.connect(lambda *_args, k=kind: self._batches.pop(k, None))
        self._batches[kind] = dialog
        dialog.show()
        dialog.raise_()
        self.statusBar().showMessage(f"Multiple curve fit: tick the curves; the fit is that of a "
                                     f"{dialog.kind.fit_window} window (set one up on a curve); then Fit the curves "
                                     "ticked", 10000)
        return dialog

    def peak_analyzer_dialog(self) -> PeakAnalyzer | None:
        """Advanced process ▸ Peaks/dips and baseline: the Peak Analyzer of the active window of curves
        (:class:`.peak_analyzer.PeakAnalyzer`)."""
        widget = self._active_spectrum_window("Peaks/dips and baseline")
        if widget is None:
            return None
        try:
            dialog = PeakAnalyzer(widget, widget.plot, sources=lambda w=widget: self.curve_sources(w), parent=self,
                                  store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Peaks/dips and baseline", str(exc))
            return None
        self._open_advanced_tool(widget, dialog)
        self.statusBar().showMessage("Peak Analyzer: choose the goal, then Next; the range is the blue band on the "
                                     "graph", 10000)
        return dialog

    def gate_sts_dialog(self, paths: list[Path] | None = None, browser: ImageBrowser | None = None
                        ) -> GateMapDialog | None:
        """Advanced process ▸ Gate dependent STS analysis: the spectra selected in the data browser (the active one,
        else the one used last; or ``paths`` of ``browser``) and their gate voltages (:class:`.gate_dialog.GateMapDialog`,
        a window of its own: the browsers stay usable, the files selected in them are followed; already open: brought
        to the front); Plot opens their map in a new gate window (:class:`.gate_window.GateWindow`)."""
        if browser is None:
            active = self.mdi.activeSubWindow()
            window = active if active in self.browser_windows else self.browser_window
            browser = window.widget() if window is not None else None
        if paths is None:
            paths = browser.selected_paths() if browser is not None else []
        dialog = self.gate_dialog
        if dialog is not None:
            if browser is not None:
                self._gate_follow(browser, paths)
        elif not paths:
            QtWidgets.QMessageBox.information(
                self, "Gate dependent STS analysis",
                "Select the spectra in the data browser first: one file per gate voltage (Ctrl+click or Shift+click "
                "several files; with Auto-select similar files, one file of the series is enough).")
            return None
        else:
            dialog = GateMapDialog(paths, listed=browser.listed_paths() if browser is not None else [],
                                   select=browser.select_paths if browser is not None else None, parent=self,
                                   store=self.settings)
            dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.plotted.connect(self._open_gate_map)
            dialog.finished.connect(lambda _result: setattr(self, "gate_dialog", None))
            self.gate_dialog = dialog
            dialog.show()
            self.statusBar().showMessage("Gate dependent STS: the files selected in the data browser are listed "
                                         "(Ctrl / Shift + click to add more)", 10000)
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def _gate_follow(self, browser: ImageBrowser, paths: list[Path] | None = None) -> None:
        """The files selected in ``browser`` (or ``paths``) in the windows that follow the data browser, those open:
        Gate dependent STS analysis, Gate dependent imaging analysis, QPI data analysis, Multiple curve fit."""
        for dialog in (self.gate_dialog, self.gate_imaging, self.qpi_stack_dialog):
            if dialog is not None:
                dialog.follow(browser.selected_paths() if paths is None else paths, browser.listed_paths(),
                              browser.select_paths)
        for dialog in list(self._batches.values()):  # Multiple curve fit: the files selected added (user's wish)
            try:
                dialog.follow_browser()
            except RuntimeError:  # (closed)
                continue

    def _open_gate_map(self, dataset: GridData) -> QtWidgets.QMdiSubWindow:
        """The gate map of the gate dependent STS window (Plot) in a new gate window."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            window = self.add_data_window(dataset)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Gate map of {dataset.info.get('Gate dependent STS of', 'the files')} opened in "
                                     f"“{dataset.name}”", 8000)
        return window

    def lawler_fujita_dialog(self) -> LawlerFujitaDialog | None:
        """Advanced process ▸ Lawler–Fujita correction of the active image window
        (:class:`.lawler_fujita_dialog.LawlerFujitaDialog`): a window of its own, the image window unchanged; its
        corrected images, transforms and displacement field open as new windows."""
        widget = self.active_data_window()
        if not isinstance(widget, ImageWindow) or isinstance(widget, MovieWindow):
            self.statusBar().showMessage("Lawler–Fujita correction: select an image window first (topography, dI/dV, "
                                         "current...)", 5000)
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dialog = LawlerFujitaDialog(
                widget, others=lambda: [w for w in self.image_windows() if not isinstance(w, MovieWindow)], parent=self)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, "Lawler–Fujita correction", str(exc))
            return None
        QtWidgets.QApplication.restoreOverrideCursor()
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        dialog.show()
        dialog.raise_()
        self.statusBar().showMessage("Lawler–Fujita correction: check the Bragg peaks (click FFT before to choose "
                                     "another), σ and the lattice; Create window opens each result", 10000)
        return dialog

    def gpa_dialog(self, stack: bool = False) -> GPADialog | None:
        """Advanced process ▸ Geometric phase analysis ▸ Image... (the active image window) or Maps against the
        energy... (the active grid or QPI stack, real space): :class:`.gpa_dialog.GPADialog`, a window of its own, the
        data window unchanged; its maps, transform, histogram, stacks and curves open as new windows."""
        title = "Geometric phase analysis"
        widget = self.active_data_window()
        if stack:
            usable = self._real_space_grid(widget)
            hint = "select a grid spectroscopy or a QPI stack of maps (real space) first"
        else:
            usable = isinstance(widget, ImageWindow) and not isinstance(widget, MovieWindow)
            hint = "select an image window first (topography, dI/dV map, gap map...)"
        if not usable:
            self.statusBar().showMessage(f"{title}: {hint}", 6000)
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dialog = GPADialog(widget, parent=self,
                               others=lambda: [w for w in self.image_windows() if not isinstance(w, MovieWindow)])
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        QtWidgets.QApplication.restoreOverrideCursor()
        return self._show_panel(dialog, f"{title}: check the wave vectors (click the Fourier transform to add one) "
                                        "and σ; choose the map shown above the large picture; Create window opens it")

    def gap_map_dialog(self) -> GapMapDialog | None:
        """Advanced process ▸ Geometric phase analysis ▸ Gap map of a grid: Δ(r) of the active grid spectroscopy from
        its coherence peaks (:class:`.gpa_dialog.GapMapDialog`); Create window opens it as an image window."""
        title = "Gap map"
        widget = self.active_data_window()
        if not self._energy_grid(widget):
            self.statusBar().showMessage(f"{title}: select a grid spectroscopy first", 6000)
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dialog = GapMapDialog(widget, parent=self)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        QtWidgets.QApplication.restoreOverrideCursor()
        return self._show_panel(dialog, f"{title}: the range of the coherence peaks (shaded on the spectrum of the "
                                        "point clicked); Create window opens the maps")

    def _grid_panel(self, title: str, make, message: str, images: bool = False, energy: bool = False):
        """A Spectroscopic maps window of the active grid (``images``: or image window; ``energy``: maps against the
        energy only, not against the gate) — ``make(widget)`` — a window of its own; ValueError from it told in a
        message box."""
        widget = self.active_data_window()
        grid = self._energy_grid(widget) if energy else self._real_space_grid(widget)
        usable = grid or (images and isinstance(widget, ImageWindow) and not isinstance(widget, MovieWindow))
        if not usable:
            what = "a grid spectroscopy or an image" if images else "a grid spectroscopy (or a QPI stack, real space)"
            self.statusBar().showMessage(f"{title}: select {what} first", 6000)
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dialog = make(widget)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        QtWidgets.QApplication.restoreOverrideCursor()
        return self._show_panel(dialog, f"{title}: {message}")

    def fit_windows(self) -> list:
        """The fit windows open (Nonlinear curve fit and those built on it: Custom defined, Superconducting gap,
        Kondo fit)."""
        return [d for d in list(self._advanced_tools.values()) if isinstance(d, NonlinearFitDialog)]

    def fit_map_dialog(self) -> GridFitDialog | None:
        """Advanced process ▸ Spectroscopic maps ▸ Fit every spectrum of a grid (:class:`.spectral_maps_dialog.
        GridFitDialog`): with the settings of an open fit window."""
        def make(widget):
            def open_fit(kind: str):
                return self.gap_fit_dialog(widget) if kind == "gap" else self.kondo_fit_dialog(widget)
            return GridFitDialog(widget, self.fit_windows, open_fit, parent=self)
        return self._grid_panel("Fit every spectrum", make, "choose the fit window (set it up and test it on a "
                                                            "spectrum of the grid), then Fit every spectrum")

    def feature_map_dialog(self) -> FeatureMapDialog | None:
        """Advanced process ▸ Spectroscopic maps ▸ Feature and integral maps of a grid."""
        return self._grid_panel("Feature and integral maps", lambda widget: FeatureMapDialog(widget, parent=self),
                                "set the measures (value, mean, integral, peak, dip) and their ranges; Create window "
                                "opens the maps")

    def ratio_map_dialog(self) -> RatioMapDialog | None:
        """Advanced process ▸ Spectroscopic maps ▸ Setpoint-free ratio maps (Z, R)."""
        return self._grid_panel("Setpoint-free ratio maps", lambda widget: RatioMapDialog(widget, parent=self),
                                "Z or R and the energies; Create window opens the stack in a QPI window", energy=True)

    def radial_average_dialog(self) -> RadialAverageDialog | None:
        """Advanced process ▸ Spectroscopic maps ▸ Radial average around a point (an image or a grid)."""
        return self._grid_panel("Radial average", lambda widget: RadialAverageDialog(widget, parent=self),
                                "click the map to add centres; the profile, the core fit, Create window",
                                images=True)

    def _show_panel(self, dialog: QtWidgets.QDialog, message: str) -> QtWidgets.QDialog:
        """A panel of its own (the data windows unchanged): its new windows and messages through the main window."""
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        dialog.show()
        dialog.raise_()
        self.statusBar().showMessage(message, 10000)
        return dialog

    # ------------------------------------------------------------ Programming interface (user's wish)
    def _build_programming_menu(self, menu: QtWidgets.QMenu) -> None:
        from .routine_engine import EXAMPLES

        menu.setToolTipsVisible(True)
        items = (("&Routine editor...", self.routine_editor,
                  "Draw a routine: the program's tools as blocks wired one into the next — no code — to run on one "
                  "file or many (the files selected in the data browser, a list, a folder)"),
                 ("&Open routine...", self.open_routine_dialog, "Open a routine saved before in the routine editor"),
                 ("R&un a routine...", self.run_routine_dialog,
                  "Run a routine saved before on its files, without opening the editor"))
        for text, slot, tip in items:
            action = menu.addAction(text, slot)
            action.setStatusTip(tip)
            action.setToolTip(tip)
        self.act_routine_editor = menu.actions()[0]
        menu.addSeparator()
        examples = menu.addMenu("&Example routines")
        examples.setToolTipsVisible(True)
        for name in EXAMPLES:
            action = examples.addAction(name, lambda _=False, n=name: self.routine_editor(example=n))
            tip = f"Open the example routine “{name}” in the routine editor (set its blocks, then Run)"
            action.setStatusTip(tip)
            action.setToolTip(tip)

    def routine_editor(self, path: str | Path | None = None, example: str = ""):
        """Programming interface ▸ Routine editor: its window (one, kept), with the routine of ``path`` or the example
        ``example`` if given."""
        from .routine_editor import RoutineEditor

        if self._routine_editor is None:
            self._routine_editor = RoutineEditor(self, selected=self._selected_browser_paths,
                                                 open_window=self.add_data_window, open_3d=self._routine_3d_view)
        editor = self._routine_editor
        if example:
            editor.load_example(example)
        elif path:
            if editor.ask_to_save():
                editor.open_routine(path)
        editor.show()
        editor.raise_()
        editor.activateWindow()
        return editor

    def _routine_3d_view(self, window) -> None:
        """A routine's Show in a window ▸ its 3D view: the window shown made active, its 3D view opened."""
        if isinstance(window, QtWidgets.QMdiSubWindow):
            self.mdi.setActiveSubWindow(window)
            self.surface3d_dialog()

    def open_routine_dialog(self) -> None:
        from .routine_engine import FILE_FILTER

        path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, "Open routine", "", FILE_FILTER)
        if path:
            self.routine_editor(path=path)

    def run_routine_dialog(self, path: str | Path | None = None):
        """Programming interface ▸ Run a routine: a routine file run on its files (no editor); the report shown."""
        from .routine_editor import FrontPanelDialog, controls_of, run_with_progress
        from .routine_engine import FILE_FILTER, Routine, RoutineError

        if path is None:
            path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, "Run a routine", "", FILE_FILTER)
            if not path:
                return None
        try:
            routine = Routine.load(path, kind="top")
            routine.name = Path(path).stem
            controls = {}
            if controls_of(routine):  # (its front panel: asked first)
                panel = FrontPanelDialog(routine, self)
                accepted = panel.exec() == QtWidgets.QDialog.DialogCode.Accepted
                controls = panel.values()
                panel.deleteLater()
                if not accepted:
                    return None
            report = run_with_progress(self, routine, self._selected_browser_paths, self.add_data_window, controls,
                                       None, self._routine_3d_view)
        except RoutineError as error:
            QtWidgets.QMessageBox.warning(self, "Run a routine", f"{Path(path).name}:\n\n{error}")
            return None
        self.statusBar().showMessage(f"Routine “{routine.name}”: {report.text().splitlines()[0]}", 10000)
        QtWidgets.QMessageBox.information(self, "Run a routine", f"{routine.name}\n\n{report.text()}")
        return report

    def _selected_browser_paths(self) -> list[Path]:
        """The files selected in the data browser (the active one, else the one used last)."""
        active = self.mdi.activeSubWindow()
        window = active if active in self.browser_windows else self.browser_window
        return window.widget().selected_paths() if window is not None else []

    def force_deconvolution_dialog(self, widget: DataWindow | None = None) -> ForceDeconvolutionDialog | None:
        """Advanced process ▸ Frequency shift deconvolution of the active window of curves (or ``widget``): the force
        of its Δf(Z) curve (:class:`.force_dialog.ForceDeconvolutionDialog`), a window of its own."""
        title = "Frequency shift deconvolution"
        widget = widget if widget is not None else self.active_data_window()
        if not (isinstance(widget, SpectrumWindow) and widget.plotted_curves(widget.plot)):
            self.statusBar().showMessage(f"{title}: select a window of Δf(Z) curves first", 5000)
            return None
        try:
            dialog = ForceDeconvolutionDialog(widget, parent=self, store=self.settings, others=self.spectrum_windows)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        return self._show_panel(dialog, f"{title}: check the cantilever (f0, k, amplitude) and the method; Create "
                                        "window opens the force")

    def kpfm_dialog(self, widget: DataWindow | None = None, paths: list[Path] | None = None) -> KPFMDialog | None:
        """Advanced process ▸ KPFM analysis (:class:`.kpfm_dialog.KPFMDialog`): of the active window of curves, line
        (gate) or grid map (or ``widget``), else of the files selected in the data browser (or ``paths``)."""
        title = "KPFM analysis"
        widget = widget if widget is not None else self.active_data_window()
        usable = (isinstance(widget, SpectrumWindow) and bool(widget.plotted_curves(widget.plot))) or \
            isinstance(widget, (LineWindow, GridWindow))
        if not usable and paths is None:
            paths = self._selected_browser_paths()
            if not paths:
                QtWidgets.QMessageBox.information(
                    self, title, "Select a window of Δf(V) curves, a line or a grid spectroscopy, or the Δf(V) spectra "
                                 "in the data browser (Ctrl+click or Shift+click)")
                return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dialog = KPFMDialog(widget if usable else None, paths=paths, parent=self, store=self.settings,
                                browser_paths=self._selected_browser_paths)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        QtWidgets.QApplication.restoreOverrideCursor()
        return self._show_panel(dialog, f"{title}: the range fitted and the electrode biased; a click on the map or "
                                        "the table shows that curve; Create window opens the results")

    def _active_browser(self) -> ImageBrowser | None:
        """The data browser in use: the active one, else the one used last (None without one)."""
        active = self.mdi.activeSubWindow()
        window = active if active in self.browser_windows else self.browser_window
        return window.widget() if window is not None else None

    @staticmethod
    def _browser_files(browser: ImageBrowser | None) -> dict:
        """What a window following the data browser starts from: its selected files, its files, its selection."""
        if browser is None:
            return {"paths": [], "listed": [], "select": None}
        return {"paths": browser.selected_paths(), "listed": browser.listed_paths(), "select": browser.select_paths}

    def _show_follower(self, attribute: str, dialog: QtWidgets.QDialog, opened, message: str) -> QtWidgets.QDialog:
        """A window of its own following the data browser (QPI data analysis, Gate dependent imaging analysis): one
        at a time (``attribute``: where it is kept), its stack opened by ``opened`` (Make stack)."""
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.made.connect(opened)
        dialog.finished.connect(lambda _result, a=attribute: setattr(self, a, None))
        setattr(self, attribute, dialog)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        self.statusBar().showMessage(message, 10000)
        return dialog

    def _front(self, dialog: QtWidgets.QDialog, browser: ImageBrowser | None) -> QtWidgets.QDialog:
        """A window following the data browser, already open: the browser's selection again, brought to the front."""
        if browser is not None:
            dialog.follow(browser.selected_paths(), browser.listed_paths(), browser.select_paths)
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def qpi_dialog(self, browser: ImageBrowser | None = None) -> QPIStackDialog:
        """Advanced process ▸ QPI data analysis: the dI/dV maps — image windows of the workspace, the files selected in
        the data browser, or the maps of a grid window — and their biases (:class:`.qpi_dialog.QPIStackDialog`, a
        window of its own: the browsers stay usable, the files selected in them are followed; already open: brought
        to the front); Make stack opens the stack in a QPI window (:class:`.qpi_window.QPIWindow`)."""
        browser = browser or self._active_browser()
        if self.qpi_stack_dialog is not None:
            return self._front(self.qpi_stack_dialog, browser)
        images = [w for w in self.image_windows() if not isinstance(w, MovieWindow)]
        grids = [sub.widget() for sub in self.data_windows()
                 if isinstance(sub.widget(), GridWindow) and not isinstance(sub.widget(), QPIWindow)]
        dialog = QPIStackDialog(images, grids, active=self.active_data_window(), **self._browser_files(browser),
                                parent=self, store=self.settings)
        return self._show_follower("qpi_stack_dialog", dialog, self._open_qpi_stack,
                                   "QPI data analysis: the dI/dV maps selected in the data browser are listed (Ctrl / "
                                   "Shift + click to add more; Auto-select similar files for the whole series)")

    def _open_qpi_stack(self, dataset: GridData) -> QtWidgets.QMdiSubWindow:
        """The stack of QPI data analysis (Make stack) in a new QPI window."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            window = self.add_data_window(dataset)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"QPI stack “{dataset.name}”: drag the line on the map for the dispersion; "
                                     "Fourier transform (QPI)... for the QPI against qx, qy and the energy", 10000)
        return window

    def gate_imaging_dialog(self, browser: ImageBrowser | None = None) -> QtWidgets.QDialog:
        """Advanced process ▸ Gate dependent imaging analysis: images measured at several gate voltages — the image
        windows of the workspace, the files selected in the data browser — and their gate voltages and biases
        (:class:`.gate_imaging_dialog.GateImagingDialog`, a window of its own: the browsers stay usable, the files
        selected in them are followed; already open: brought to the front); Make stack opens the stack against the
        gate in a gate imaging window (:class:`.gate_imaging_window.GateImagingWindow`)."""
        from .gate_imaging_dialog import GateImagingDialog  # here: needed only when used

        browser = browser or self._active_browser()
        if self.gate_imaging is not None:
            return self._front(self.gate_imaging, browser)
        images = [w for w in self.image_windows() if not isinstance(w, MovieWindow)]
        dialog = GateImagingDialog(images, **self._browser_files(browser), parent=self, store=self.settings)
        return self._show_follower("gate_imaging", dialog, self._open_gate_stack,
                                   "Gate dependent imaging: the images selected in the data browser are listed (Ctrl / "
                                   "Shift + click to add more; Auto-select similar files for the whole series)")

    def _open_gate_stack(self, dataset: GridData) -> QtWidgets.QMdiSubWindow:
        """The stack of Gate dependent imaging analysis (Make stack) in a new gate imaging window."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            window = self.add_data_window(dataset)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Gate maps “{dataset.name}”: drag the line on the map (or choose its Direction) "
                                     "for the signal along it against the gate; Fourier transform (each map)... for "
                                     "the maps in q-space", 10000)
        return window

    def curve_sources(self, widget: SpectrumWindow | None = None) -> list[tuple]:
        """[(“window: curve”, x, y, unit)] of the curves plotted in the windows of curves — those of the other windows
        first, then the others of ``widget`` (a baseline for Use Existing Dataset)."""
        windows = self.spectrum_windows()
        ordered = [w for w in windows if w is not widget] + ([widget] if widget in windows else [])
        sources = []
        for window in ordered:
            for name, x, y, unit in window.plotted_curves(window.plot):
                sources.append((f"{window.dataset.name}: {name}", x, y, unit))
        return sources

    def _build_process_menu(self, menu: QtWidgets.QMenu) -> None:
        """Image processing of the active window; each use adds a step (the same step may repeat)."""
        self.process_menu = menu
        self.process_actions: dict[str, QtGui.QAction] = {}
        # Duplicate, for every data window: images, curves, grids...
        self.act_duplicate = menu.addAction(duplicate_icon(), "D&uplicate", self.duplicate_window)
        self.act_duplicate.setShortcut(QtGui.QKeySequence("Ctrl+D"))
        self.act_duplicate.setIconText("Duplicate")
        self.act_duplicate.setStatusTip("A copy of the active window in a new window, as it is now (processing, "
                                        "colours, zoom...); the two windows are independent")
        self.act_duplicate.setToolTip(f"<b>Duplicate</b> (Ctrl+D)<br>{self.act_duplicate.statusTip()}")
        menu.addSeparator()
        plane_menu = menu.addMenu("P&lane")  # Process / Plane / Global, Local
        self.process_actions["plane"] = plane_menu.addAction("&Global plane", self.global_plane)
        self.process_actions["plane"].setStatusTip("Subtract the best plane through the whole image (removes the "
                                                   "sample tilt), in a new window — from the image of the active "
                                                   "window (a grid spectroscopy: from every map; a line "
                                                   "spectroscopy: from its map)")
        self.process_actions["local_plane"] = plane_menu.addAction("&Local plane", self.toggle_local_plane)
        self.process_actions["local_plane"].setCheckable(True)
        self.process_actions["local_plane"].setStatusTip(
            "Draw one or more areas on the image with the left mouse button, then right-click: the best plane "
            "through these areas is subtracted from the whole image, in a new window (e.g. to level one "
            "terrace; Esc cancels) — on the image of the active window")
        self.process_actions["fit2"] = plane_menu.addAction("Fit 2nd (&global)", self.global_fit2)
        self.process_actions["fit2"].setStatusTip(
            "Subtract the best 2nd-order surface through the whole image (removes a bow, e.g. from the "
            "pendulum-like motion of the scanner in large scans), in a new window — from the image of the "
            "active window")
        self.process_actions["local_fit2"] = plane_menu.addAction("Fit 2nd (l&ocal)", self.toggle_local_fit2)
        self.process_actions["local_fit2"].setCheckable(True)
        self.process_actions["local_fit2"].setStatusTip(
            "Draw one or more areas on the image with the left mouse button, then right-click: the best "
            "2nd-order surface through these areas is subtracted from the whole image, in a new window "
            "(Esc cancels) — on the image of the active window")
        # Polynomial fit (user's wish): a surface of any order n, chosen in a window with previews
        self.process_actions[POLY_FIT] = plane_menu.addAction("&Polynomial fit (global)...", self.global_poly_fit)
        self.process_actions[POLY_FIT].setStatusTip(
            "Subtract the best polynomial surface of order n (chosen, with previews: every x^i·y^j with i + j ≤ n) "
            "through the whole image, in a new window — from the image of the active window")
        self.process_actions[LOCAL_POLY_FIT] = plane_menu.addAction("Pol&ynomial fit (local)...",
                                                                    self.toggle_local_poly_fit)
        self.process_actions[LOCAL_POLY_FIT].setCheckable(True)
        self.process_actions[LOCAL_POLY_FIT].setStatusTip(
            "Draw one or more areas on the image with the left mouse button, then right-click and choose the order "
            "n (with previews): the best polynomial surface of order n through these areas is subtracted from the "
            "whole image, in a new window (Esc cancels) — on the image of the active window")
        dialogs = {"flatten": self.flatten_dialog, "derivative_advanced": self.derivative_advanced_dialog,
                   "equalize": self.equalize_dialog}
        for step, text, tip in (("flatten", "&Flatten...",
                                 "Flatten filter: Simple Flatten (subtract from each line its average, "
                                 "straight line or parabola) or Flatten plus (fitted to the substrate only)"),
                                ("derivative", "&Derivative", "Conventional derivative along the scan lines "
                                                              "(neighbouring pixels)"),
                                ("derivative_advanced", "Derivative &advanced...",
                                 "Derivative over a chosen interval of pixels, with a chosen model (linear fit, "
                                 "central difference, cubic fit, Gaussian smoothed) and direction (X / Y)"),
                                ("equalize", "&Equalize...",
                                 "Equalize: the default equalize (histogram equalization), or a range of "
                                 "heights chosen on the height distribution chart (left click: start, right "
                                 "click: end)")):
            slot = dialogs.get(step) or (lambda s=step: self.apply_process(s))
            action = menu.addAction(text, slot)
            action.setStatusTip(tip + " — applied to the image of the active window")
            self.process_actions[step] = action
        self.process_actions["smooth"] = menu.addAction("&Smooth", self.smooth_image)
        self.process_actions["smooth"].setStatusTip("Smooth: each pixel replaced by the average of the 3 × 3 pixels "
                                                    "around it (itself and its 8 neighbours), in a new window; "
                                                    "repeat to smooth more — from the image of the active window")
        self.process_actions["smooth"].setIconText("Smooth")
        self.process_actions["gaussian_smooth"] = menu.addAction("&Gaussian Smooth...", self.gaussian_smooth_dialog)
        self.process_actions["gaussian_smooth"].setStatusTip(
            "Gaussian smooth: each pixel replaced by the average of the pixels around it weighted by a Gaussian, "
            "with its X and Y decay distances (in pixels); Apply or Create Window — on the image of the "
            "active window")
        self.process_actions["gaussian_smooth"].setIconText("Gaussian smooth")
        self.process_actions["matrix_convolution"] = menu.addAction("&Matrix Convolution...",
                                                                    self.matrix_convolution_dialog)
        self.process_actions["matrix_convolution"].setStatusTip(
            "Matrix convolution: a matrix of up to 5 × 5 coefficients convolved with the image — Laplacian, "
            "derivatives, smooth, identity or your own matrix; the result in a new window — from the image of "
            "the active window")
        self.process_actions["matrix_convolution"].setIconText("Matrix convolution")
        self.process_actions["rank_filter"] = menu.addAction("&Nonlinear Filters...", self.rank_filter_dialog)
        self.process_actions["rank_filter"].setStatusTip(
            "Nonlinear filters: median (spikes and noise gone, edges kept), conservative denoise, minimum, maximum or "
            "Kuwahara over a window of 3 … 21 pixels, with previews; Apply or Create Window — on the image of the "
            "active window")
        self.process_actions["rank_filter"].setIconText("Nonlinear filters")
        menu.addSeparator()
        # Zoom and Multiple zoom: an area drawn with the mouse opens in a new window
        self.process_actions["zoom"] = menu.addAction("&Zoom", self.toggle_image_zoom)
        self.process_actions["zoom"].setStatusTip(
            "Zoom: drag over the image with the left mouse button (Shift: a square); the area opens in a new "
            "window, its colours rescaled (Esc cancels) — on the image of the active window")
        self.process_actions["zoom"].setIconText("Zoom")
        self.process_actions["multiple_zoom"] = menu.addAction("Multiple Z&oom...", self.multiple_zoom)
        self.process_actions["multiple_zoom"].setStatusTip(
            "Multiple zoom: choose the images, then drag the area on the active one: the same area is shown on "
            "the others, and each image opens zoomed in a new window (Esc cancels)")
        self.process_actions["multiple_zoom"].setIconText("Multiple zoom")
        # Centred zoom (user's wish): an area of the size typed about a centre (the image's, or clicked on it)
        self.process_actions["centred_zoom"] = menu.addAction("Centre&d Zoom...", self.centred_zoom)
        self.process_actions["centred_zoom"].setStatusTip(
            "Centred zoom: the area of the size typed along X and Y, about the centre of the image or a point clicked "
            "on it, symmetric or reaching its own distance on each side (−X, +X, −Y, +Y), opens in a new window — on "
            "the image of the active window")
        self.process_actions["centred_zoom"].setIconText("Centred zoom")
        # Polygon zoom (user's wish): a part of the image in a shape — circle, ellipse, rectangle, polygon, star
        self.process_actions["polygon_zoom"] = menu.addAction("Pol&ygon Zoom...", self.polygon_zoom)
        self.process_actions["polygon_zoom"].setStatusTip(
            "Polygon zoom: the part of the image inside a circle, an ellipse, a rectangle, a regular polygon or a star "
            "(its centre, size, sides and angle typed, or the shape dragged on the image) opens in a new window, the "
            "pixels outside without data — on the image of the active window")
        self.process_actions["polygon_zoom"].setIconText("Polygon zoom")
        # Profile and Multiple profile: lines clicked on the image, each one's profile in a new window
        self.process_actions["profile"] = menu.addAction("&Profile", self.toggle_profile)
        self.process_actions["profile"].setStatusTip(
            "Profile: click the start of a line on the image, then its end (Shift: horizontal or vertical); its "
            "profile opens in a new window next to the image — draw as many lines as wanted; Esc, a right click or "
            "Profile again ends — on the image of the active window")
        self.process_actions["profile"].setIconText("Profile")
        self.process_actions["multiple_profile"] = menu.addAction("Multiple p&rofile...", self.multiple_profile)
        self.process_actions["multiple_profile"].setStatusTip(
            "Multiple profile: choose the images, then click the line on the active one: the same line is shown on "
            "the others, and each image's profile opens in a new window (Esc or a right click ends)")
        self.process_actions["multiple_profile"].setIconText("Multiple profile")
        for key in ("zoom", "multiple_zoom", "profile", "multiple_profile"):
            self.process_actions[key].setCheckable(True)
        self.process_actions["fft2d"] = menu.addAction("2D &FFT...", self.fft_dialog)
        self.process_actions["fft2d"].setStatusTip(
            "2D FFT filter: the Fourier transform of the image (windows, modulus / power / phase..., 1D or 2D), "
            "filters keeping or removing areas of it, k and the real-space period of a spot (Measure), power "
            "spectral density — of the image of the active window")
        self.process_actions["fft2d"].setIconText("2D FFT")
        menu.addSeparator()
        # Redimension, Merge, Mirror, Rotate, Recalibrate: the result in a new window
        self.process_actions["image_redimension"] = menu.addAction("Redime&nsion...", self.redimension_image_dialog)
        self.process_actions["image_redimension"].setStatusTip(
            "Redimension: the image on another number of rows and columns over the same frame (interpolated when "
            "enlarged, averaged when reduced), in a new window — from the image of the active window")
        self.process_actions["image_redimension"].setIconText("Redimension")
        self.process_actions["merge"] = menu.addAction("Mer&ge...", self.merge_dialog)
        self.process_actions["merge"].setStatusTip(
            "Merge: images added, multiplied or divided pixel by pixel, each with its factor (3 images at first, "
            "or the number chosen), in a new window")
        self.process_actions["merge"].setIconText("Merge")
        self.process_actions["average_images"] = menu.addAction("&Average Image...", self.average_images_dialog)
        self.process_actions["average_images"].setStatusTip(
            "Average image: images of the same pixels and frame size averaged pixel by pixel (mean or median; aligned "
            "on the first one against drift, offsets matched), to lower the noise — in a new window")
        self.process_actions["average_images"].setIconText("Average image")
        # (submenus with a parent: PySide's addMenu("title") gives a menu that Python may delete)
        self.mirror_menu = QtWidgets.QMenu("M&irror", menu)
        menu.addMenu(self.mirror_menu)
        for kind, text, tip in (("horizontal", "&Horizontal mirror", "left ↔ right"),
                                ("vertical", "&Vertical mirror", "top ↔ bottom")):
            action = self.mirror_menu.addAction(text, lambda *_args, k=kind: self.mirror_image(k))
            action.setStatusTip(f"{text.replace('&', '')}: the image mirrored {tip}, in a new window — from the "
                                "image of the active window")
            action.setIconText(text.replace("&", ""))
            self.process_actions[f"mirror_{kind}"] = action
        self.rotate_menu = QtWidgets.QMenu("Ro&tate", menu)
        menu.addMenu(self.rotate_menu)
        for key, (degrees, text) in ROTATIONS.items():
            action = self.rotate_menu.addAction(text, lambda *_args, d=degrees: self.rotate_image(d))
            action.setStatusTip(f"{text}: the image turned about its centre, in a new window — from the image of "
                                "the active window")
            action.setIconText(text.split(" (")[0])
            self.process_actions[key] = action
        action = self.rotate_menu.addAction("Rotate by an &angle...", self.rotate_image_dialog)
        action.setStatusTip("Rotate by an angle: choose the direction (counter-clockwise / clockwise) and the angle; "
                            "the image turned about its centre (interpolated; the whole turned image or the "
                            "image's size), in a new window — from the image of the active window")
        action.setIconText("Rotate by an angle")
        self.process_actions["rotate_angle"] = action
        # Symmetrize (user's wish): any image averaged over the rotations (and mirrors) of a symmetry
        action = self.rotate_menu.addAction("&Symmetrize...", self.symmetrize_dialog)
        action.setStatusTip("Symmetrize: the image averaged over the rotations (C2, C3, C4, C6) — and mirrors — of a "
                            "symmetry about its middle, or about k = 0 of a transform made into an image, in a new "
                            "window — from the image of the active window")
        action.setIconText("Symmetrize")
        self.process_actions["symmetrize"] = action
        # Distortion: the corrections of global distortions, each in a new window (every channel)
        self.distortion_menu = QtWidgets.QMenu("&Distortion", menu)
        menu.addMenu(self.distortion_menu)
        for key, text, tip in (
                ("drift", "&Drift Compensation...", "Drift compensation: the drift along the fast scan axis found from "
                 "the scan lines (correlated with the lines after them), smoothed, each line moved back"),
                ("affine", "&Affine Correction...", "Affine correction: the lattice measured on the image (two vectors "
                 "from its Bragg peaks, or typed) brought onto a square, hexagonal or given lattice — stretch, shear, "
                 "angle corrected"),
                ("perspective", "&Perspective Correction...", "Perspective correction: four corners dragged on the "
                 "image brought onto a rectangle (a projective map)"),
                ("polynomial", "P&olynomial Distortion...", "Polynomial distortion: the image read at places given by "
                 "two polynomials of the coordinates, up to the third degree (a scanner's non-linearity, a bow)"),
                ("straighten", "&Straighten Path...", "Straighten path: the band along a smooth path through points "
                 "clicked on the image, straightened (a curved step edge, wire, ring)"),
                ("unrotate", "&Unrotate...", "Unrotate: the rotation that brings the image's main directions (for a "
                 "symmetry of 2, 3, 4 or 6, or the one it shows most) onto the axes"),
                ("displacement", "Displacement &Field...", "Displacement field: the image's content moved by a random "
                 "field, torn scan lines, or the X / Y displacement of two images (× a factor: −1 undoes it)")):
            action = self.distortion_menu.addAction(text, lambda *_args, k=key: self.distortion_dialog(k))
            action.setStatusTip(f"{tip} — in a new window, every channel — from the image of the active window")
            action.setIconText(text.replace("&", "").rstrip("."))
            self.process_actions[f"distortion_{key}"] = action
        self.recalibrate_menu = QtWidgets.QMenu("Re&calibrate", menu)
        menu.addMenu(self.recalibrate_menu)
        self.process_actions["image_recalibrate"] = self.recalibrate_menu.addAction(
            "Recalibrate an &Image...", self.recalibrate_image_dialog)
        self.process_actions["image_recalibrate"].setStatusTip(
            "Recalibrate an image: new X, Y and Z values (× factor + offset, other units; Square Pixels; Z relative "
            "or absolute), in a new window — from the image of the active window")
        self.process_actions["image_recalibrate"].setIconText("Recalibrate an Image")
        self.process_actions["multiple_image_recalibrate"] = self.recalibrate_menu.addAction(
            "Recalibrate &Multiple Images...", self.recalibrate_images_dialog)
        self.process_actions["multiple_image_recalibrate"].setStatusTip(
            "Recalibrate multiple images: choose the images, then recalibrate them all the same way: one new "
            "window each")
        self.process_actions["multiple_image_recalibrate"].setIconText("Recalibrate Multiple Images")
        # The lock-in calibration of dI/dV (maps, curves, grids, lines): its settings in a window of their own (also
        # opened by the tick box of the data windows, which turns it on and off)
        self.act_lockin = menu.addAction(lockin_icon(), "Loc&k-in Calibration...", self.lockin_calibration_dialog)
        # (pressed while the active window's calibration is on — its tick box ticked —, as Bias auto offset's button)
        self.act_lockin.setCheckable(True)
        self.act_lockin.setIconText("Lock-in calibration")
        self.act_lockin.setStatusTip("The lock-in's dI/dV signal re-gauged as a conductance in siemens: the method "
                                     "(fitted to the current, setpoint conductance, lock-in settings, a factor) and "
                                     "its values — of the active window (its tick box turns it on and off)")
        self.act_lockin.setToolTip(f"<b>Lock-in calibration</b><br>{self.act_lockin.statusTip()}")
        menu.addSeparator()
        # Remove Lines, Correlation, Roughness Analysis, Flooding, Image to curve, Find Maximum and Minimum
        self.remove_lines_menu = QtWidgets.QMenu("Remove &Lines", menu)
        menu.addMenu(self.remove_lines_menu)
        self.process_actions["remove_lines"] = self.remove_lines_menu.addAction(
            "Remove &Lines...", lambda *_args: self.remove_lines_dialog())
        self.process_actions["remove_lines"].setStatusTip(
            "Remove lines: choose lines (vertical slider) and columns (the bar on top), previewed as they are "
            "chosen, Set Zero or Average (from the lines above and below); Apply keeps them, OK puts them on the "
            "image, Create window opens a new one — on the image of the active window")
        self.process_actions["remove_lines"].setIconText("Remove Lines")
        self.process_actions["multiple_remove_lines"] = self.remove_lines_menu.addAction(
            "&Multiple Remove Lines...", lambda *_args: self.remove_lines_dialog(multiple=True))
        self.process_actions["multiple_remove_lines"].setStatusTip(
            "Multiple remove lines: choose the images, then the lines to remove: removed from each image the same way")
        self.process_actions["multiple_remove_lines"].setIconText("Multiple Remove Lines")
        self.process_actions["auto_remove_lines"] = self.remove_lines_menu.addAction(
            "&Auto Remove Lines...", lambda *_args: self.auto_remove_lines_dialog())
        self.process_actions["auto_remove_lines"].setStatusTip(
            "Auto remove lines: the line jumps (bands of up to the width chosen that jump up or down from the lines "
            "around them) found automatically and removed, Set Zero or Average, as Remove Lines does; OK applies it to "
            "the image, Create window opens a new one — on the image of the active window")
        self.process_actions["auto_remove_lines"].setIconText("Auto Remove Lines")
        self.process_actions["multiple_auto_remove_lines"] = self.remove_lines_menu.addAction(
            "M&ultiple Auto Remove Lines...", lambda *_args: self.auto_remove_lines_dialog(multiple=True))
        self.process_actions["multiple_auto_remove_lines"].setStatusTip(
            "Multiple auto remove lines: choose the images, then the settings: each image's own line jumps found and "
            "removed the same way")
        self.process_actions["multiple_auto_remove_lines"].setIconText("Multiple Auto Remove Lines")
        self.process_actions["remove_scars"] = self.remove_lines_menu.addAction("Remove &Scars...",
                                                                                self.remove_scars_dialog)
        self.process_actions["remove_scars"].setStatusTip(
            "Remove scars: short streaks of one to a few scan lines that stand out from the lines above and below "
            "them (tip changes, noise bursts), found automatically and replaced by the values across them; OK "
            "applies it to the image, Create window opens a new one — on the image of the active window")
        self.process_actions["remove_scars"].setIconText("Remove Scars")
        self.process_actions[REMOVE_SPOTS] = self.remove_lines_menu.addAction("Remove S&pots", self.toggle_remove_spots)
        self.process_actions[REMOVE_SPOTS].setCheckable(True)
        self.process_actions[REMOVE_SPOTS].setStatusTip(
            "Remove spots: drag a rectangle around each spot, dust or defect on the image (the ellipse inside it is "
            "filled in smoothly from the pixels around it), then right-click: applied to the image (Undo: Ctrl+Z; "
            "Esc cancels) — on the image of the active window")
        self.process_actions[REMOVE_SPOTS].setIconText("Remove Spots")
        # Masks: pixels marked to treat apart (particles, defects...), shown in red on the image
        self.mask_menu = QtWidgets.QMenu("Mas&k", menu)
        menu.addMenu(self.mask_menu)
        for key, text, slot, tip in (
                ("mask_editor", "Mask &Editor...", self.mask_editor_dialog,
                 "Mask editor: mark pixels of the image (red) by their values (above / below / between levels, "
                 "Otsu's level), as outliers or with rectangles and ellipses drawn with the mouse; grow, shrink, fill "
                 "holes, remove small parts, invert — on the image of the active window"),
                ("mask_fill", "&Interpolate Masked Data", self.interpolate_masked_data,
                 "Interpolate masked data: the masked pixels filled in smoothly from the pixels around them (e.g. "
                 "defects, dust), applied to the image (Undo: Ctrl+Z)"),
                ("mask_plane", "&Plane Outside the Mask", lambda: self.level_outside_mask(1),
                 "Plane outside the mask: the best plane through the pixels outside the mask (e.g. the substrate "
                 "between particles) subtracted from the whole image (Undo: Ctrl+Z)"),
                ("mask_fit2", "Fit 2nd &Outside the Mask", lambda: self.level_outside_mask(2),
                 "Fit 2nd outside the mask: the best 2nd-order surface through the pixels outside the mask subtracted "
                 "from the whole image (Undo: Ctrl+Z)"),
                ("mask_remove", "&Remove Mask", self.remove_mask, "Remove mask: the image without its mask")):
            action = self.mask_menu.addAction(text, slot)
            action.setStatusTip(tip)
            action.setIconText(text.replace("&", "").rstrip("."))
            self.process_actions[key] = action
        self.act_show_mask = self.mask_menu.addAction("S&how Mask", self.toggle_show_mask)
        self.act_show_mask.setCheckable(True)
        self.act_show_mask.setChecked(True)
        self.act_show_mask.setStatusTip("Show or hide the mask (red) on the image; it is kept either way")
        self.correlation_menu = QtWidgets.QMenu("Co&rrelation", menu)
        menu.addMenu(self.correlation_menu)
        self.process_actions["autocorrelation"] = self.correlation_menu.addAction(
            "&Autocorrelation...", lambda *_args: self.correlation_dialog())
        self.process_actions["autocorrelation"].setStatusTip(
            "Autocorrelation: the image correlated with itself against the shift (Correlation settings: size × 2 "
            "with zeros, padding of non-square images, normalize), in a new window — of the image of the active "
            "window")
        self.process_actions["autocorrelation"].setIconText("Autocorrelation")
        self.process_actions["cross_correlation"] = self.correlation_menu.addAction(
            "&Cross Correlation...", lambda *_args: self.correlation_dialog(cross=True))
        self.process_actions["cross_correlation"].setStatusTip(
            "Cross correlation: the image correlated with another image against the shift (e.g. the drift between "
            "two scans: its peak), in a new window")
        self.process_actions["cross_correlation"].setIconText("Cross Correlation")
        # Intensity histogram (user's wish): the values of two images of one area, pixel by pixel
        self.process_actions["intensity_histogram"] = self.correlation_menu.addAction(
            "&Intensity Histogram...", self.intensity_histogram_dialog)
        self.process_actions["intensity_histogram"].setStatusTip(
            "Intensity histogram: the values of the image against those of another image of the same area, pixel by "
            "pixel, as a 2-D histogram — with the correlation coefficient r and the least-squares line — in a new "
            "window")
        self.process_actions["intensity_histogram"].setIconText("Intensity Histogram")
        for key, text, slot, tip in (
                ("roughness", "Roughness &Analysis...", self.roughness_dialog,
                 "Roughness analysis: RMS roughness, minimum, maximum, peak to peak, roughness average, average height, "
                 "skewness, kurtosis, plane offset, ironed surface and the height histogram — of the image of the "
                 "active window"),
                ("flooding", "Floo&ding...", self.flooding_dialog,
                 "Flooding: the holes (or hills, or intervals of heights) of the image: their number, areas, volumes, "
                 "perimeters, histograms, fractal analysis — of the image of the active window"),
                ("grains", "&Grain Analysis...", self.grain_dialog,
                 "Grain analysis: particles, islands (or holes) marked by a level (Otsu's level), touching ones split, "
                 "filtered by size or any quantity; their number, coverage, size and height statistics, the table of "
                 "every grain, histograms, the grains as the mask — of the image of the active window"),
                ("terraces", "&Terraces && Step Height...", self.terraces_dialog,
                 "Terraces & step height: the terraces between the step edges, one background common to them and "
                 "their heights as whole numbers of a step height (with its uncertainty) — the image levelled: OK or "
                 "Create window — of the image of the active window"),
                ("curvature", "Cur&vature...", self.curvature_dialog,
                 "Curvature: the quadric surface fitted to the image (every pixel, or inside / outside its mask) — its "
                 "centre, the two principal curvatures and radii of curvature, their directions drawn on the picture "
                 "and the profiles along them (Create window) — of the image of the active window"),
                ("image_to_curve", "Image to C&urve", self.image_to_curve,
                 "Image to curve: every line of the image as a curve, in a new window of curves (the first: the bottom "
                 "line) — of the image of the active window"),
                ("data_readout", "Data Readou&t", self.toggle_data_readout,
                 "Data readout: move the mouse over a map — a cross on the data point under it, with its X, Y and "
                 "value beside it (click again or Esc to stop) — on every map of the active window: an image, a line or grid "
                 "spectroscopy, a gate map..."),
                ("measure_data", "Measure Dat&a", self.toggle_measure_data,
                 "Measure data: two points to drag on the map, each held on a data point: their values, the "
                 "differences ΔX, ΔY and Δvalue, and the distance between them (X and Y in one unit) or the slope "
                 "ΔY/ΔX (a gate map: ΔBias/ΔGate), in the window's bottom line (click again to stop) — on the map of "
                 "the active window"),
                ("lattice", "Latt&ice...", lambda: self.lattice_dialog(),
                 "Lattice: an artificial lattice over the image — hexagonal, square, rectangular, centred rectangular, "
                 "oblique, honeycomb, kagome or a material's —, dragged, resized and turned on the image with its "
                 "handles; several lattices, kept with the window and drawn in its copies — on the image of the "
                 "active window"),
                ("extremes", "Find Ma&ximum and Minimum", self.toggle_extremes,
                 "Find maximum and minimum: drag an area over the image: its highest and lowest values and where they "
                 "are (marked); drag another area, Esc or a right click ends — on the image of the active window")):
            action = menu.addAction(text, slot)
            action.setStatusTip(tip)
            action.setIconText(re.sub(r"&(&?)", r"\1", text).rstrip("."))  # ("&&": a "&" shown)
            self.process_actions[key] = action
        self.process_actions["extremes"].setCheckable(True)
        self.process_actions["data_readout"].setCheckable(True)
        self.process_actions["measure_data"].setCheckable(True)
        self.process_actions["flatten"].setIconText("Flatten")
        self.process_actions["equalize"].setIconText("Equalize")
        self.process_actions["derivative_advanced"].setIconText("Derivative advanced")
        self.process_actions["plane"].setIconText("Global plane")
        self.process_actions["local_plane"].setIconText("Local plane")
        self.process_actions["fit2"].setIconText("Fit 2nd (global)")
        self.process_actions["local_fit2"].setIconText("Fit 2nd (local)")
        self.process_actions[POLY_FIT].setIconText("Polynomial fit (global)")
        self.process_actions[LOCAL_POLY_FIT].setIconText("Polynomial fit (local)")
        # Movies: made of image windows (Movie), and the tools of a movie window
        self.movie_menu = QtWidgets.QMenu("Mo&vie", menu)
        menu.addMenu(self.movie_menu)
        self.act_movie = self.movie_menu.addAction(movie_icon(), "Create &Movie...", self.movie_dialog)
        self.act_movie.setIconText("Movie")
        self.act_movie.setStatusTip("Movie: make a movie of image windows — choose the images (Select..., Multiple "
                                    f"add...), add them in order, see the preview; OK writes the movie "
                                    f"({session.MOVIE_EXTENSION}) and opens it")
        self.act_average_frames = self.movie_menu.addAction(average_frames_icon(), "&Average Frames",
                                                            self.average_frames)
        self.act_average_frames.setIconText("Average frames")
        self.act_average_frames.setStatusTip("Average frames: the average of every frame of the movie (as displayed, "
                                             "its processing applied), as one image in a new window")
        self.act_remove_frames = self.movie_menu.addAction(remove_frames_icon(), "&Remove Frames...",
                                                           self.remove_frames_dialog)
        self.act_remove_frames.setIconText("Remove frames")
        self.act_remove_frames.setStatusTip("Remove frames: the current frame, from it to the last, or from the first "
                                            "to it, out of the movie (Cancel puts them back)")
        self.act_frame_to_image = self.movie_menu.addAction(frame_to_image_icon(), "&Frame to Image",
                                                            lambda: self.frames_to_images(all_frames=False))
        self.act_frame_to_image.setIconText("Frame to image")
        self.act_frame_to_image.setStatusTip("Frame to image: the frame shown (chosen with the slider) alone, in a new "
                                             "image window (with the movie's processing)")
        self.act_frames_to_images = self.movie_menu.addAction(frame_to_image_icon(all_frames=True),
                                                              "All Frames to &Images",
                                                              lambda: self.frames_to_images(all_frames=True))
        self.act_frames_to_images.setIconText("All frames to images")
        self.act_frames_to_images.setStatusTip("All frames to images: every frame of the movie alone, each in its own "
                                               "image window (with the movie's processing)")
        self.movie_actions = [self.act_average_frames, self.act_remove_frames, self.act_frame_to_image,
                              self.act_frames_to_images]  # (movie windows only)
        for action in (self.act_movie, *self.movie_actions):
            action.setToolTip(f"<b>{action.iconText()}</b><br>{action.statusTip().split(': ', 1)[1]}")
        # Grid spectroscopy: the curves of chosen points / areas, the expanded mode (a map as an image: the Create window
        # button of the map and of each map of the expanded mode — no Extract image any more, user's wish)
        self.grid_menu = QtWidgets.QMenu("&Grid Spectroscopy", menu)
        menu.addMenu(self.grid_menu)
        self.act_select_points = self.grid_menu.addAction(select_points_icon(), "Select &Points",
                                                          self.toggle_select_points)
        self.act_select_points.setIconText("Select points")
        self.act_select_points.setStatusTip("Select points: click points of the grid map (a click on a chosen one takes "
                                            "it out), then right-click: their curves together in a new window "
                                            "(Backspace removes the last point, Esc cancels)")
        self.act_select_areas = self.grid_menu.addAction(select_areas_icon(), "Select &Areas",
                                                         self.toggle_select_areas)
        self.act_select_areas.setIconText("Select areas")
        self.act_select_areas.setStatusTip("Select areas: drag areas on the grid map, then right-click: every curve "
                                           "inside them together in a new window (Backspace removes the last area, "
                                           "Esc cancels)")
        self.act_expanded = self.grid_menu.addAction(expanded_mode_icon(), "E&xpanded Mode", self.toggle_expanded)
        self.act_expanded.setIconText("Expanded mode")
        self.act_expanded.setStatusTip("Expanded mode: the maps at several sweep values side by side in a larger "
                                       "window — biases of a grid, energies of a QPI stack, gate voltages of a gate "
                                       "imaging stack, in real space or q-space — (9 at first, Maps: how many; ◀ ▶ "
                                       "under each: its value; Create window under the map the mouse is over), the "
                                       "topography in the middle, a grid's spectrum at the point marked on the right; "
                                       "again: back to the map and its spectrum")
        for action in (self.act_select_points, self.act_select_areas, self.act_expanded):
            action.setCheckable(True)
        self.grid_actions = [self.act_select_points, self.act_select_areas, self.act_expanded]
        # Localize acquisition (windows of curves, grids and lines): where they were measured, on an image
        self.act_localize = menu.addAction(localize_icon(), "&Localize Acquisition...", self.localize_acquisition)
        self.act_localize.setIconText("Localize acquisition")
        self.act_localize.setStatusTip("Localize acquisition: where the curves, the line or the grid spectroscopy of "
                                       "the active window were measured, drawn on an image of the sample chosen among "
                                       "the open image windows — crosses, the line (as a profile) or a box to edit")
        for action in (*self.grid_actions, self.act_localize):
            action.setToolTip(f"<b>{action.iconText()}</b><br>{action.statusTip().split(': ', 1)[1]}")
        menu.addSeparator()
        self.act_reverse = menu.addAction("&Reverse", self.toggle_reversed_colours)
        self.act_reverse.setCheckable(True)
        self.act_reverse.setStatusTip("Reverse the colours of the map of the active window")
        self.act_colorbar = menu.addAction(colour_bar_icon(), "Colour Scale &Bar", self.toggle_colorbar)
        self.act_colorbar.setCheckable(True)
        self.act_colorbar.setStatusTip("Show or hide the colour scale bar of the map")
        self.act_palette = menu.addAction(palette_settings_icon(), "&Palette Settings...", self.palette_settings_dialog)
        self.act_palette.setIconText("Palette setting")
        self.act_palette.setStatusTip("Change the colour palette of the map: drag the control points of its red, green "
                                      "and blue curves, or choose a palette (*.lut palette files)")
        self.act_image_drawing = menu.addAction(image_drawing_icon(), "Image dra&wn settings...",
                                                self.image_drawing_dialog)
        self.act_image_drawing.setIconText("Image drawn settings")
        self.act_image_drawing.setStatusTip("The axes of the map: their titles, numbered and small ticks, log10 "
                                            "scales, which are shown, the widths of their lines and ticks")
        self.act_image_drawing.setToolTip(f"<b>Image drawn settings</b><br>{self.act_image_drawing.statusTip()}")
        # The design of a map copied, to paste on another (the Image drawn settings button's list)
        self.act_copy_image_design = menu.addAction("&Copy Image Design", self.copy_image_design)
        self.act_copy_image_design.setStatusTip("Copy the design of the map: its Image drawn settings (axes, titles, "
                                                "fonts, colours, texts written on it, image size), its colour bar, "
                                                "scale bar and palette — to paste on another map")
        self.act_paste_image_design = menu.addAction("&Paste Image Design", self.paste_image_design)
        self.act_paste_image_design.setStatusTip("Give the map the design copied from another one (Copy Image "
                                                 "Design); its data, contrast and zoom stay its own")
        for action in (self.act_copy_image_design, self.act_paste_image_design):
            action.setToolTip(f"<b>{action.text().replace('&', '')}</b><br>{action.statusTip()}")
        self._copied_image_design: dict | None = None
        self.act_insert_texts = menu.addAction(insert_texts_icon(), "&Insert Texts...", self.insert_texts_dialog)
        self.act_insert_texts.setIconText("Insert texts")
        self.act_insert_texts.setStatusTip("Write texts on the map (labels such as (a), names...): their size, colour, "
                                           "boldness; drag them on the map, click one and press Delete to remove it")
        self.act_insert_texts.setToolTip(f"<b>Insert texts</b><br>{self.act_insert_texts.statusTip()}")
        # Text generator (user's wish): a text made of the metadata of the window, on its map or graph (both tool bars)
        self.act_text_generator = menu.addAction(text_generator_icon(), "Te&xt Generator...", self.text_generator_dialog)
        self.act_text_generator.setIconText("Text generator")
        self.act_text_generator.setStatusTip("Write a text made of the metadata of the window (bias, current, size, "
                                             "date, any entry of its file's header...) on its map or graph: the "
                                             "fields in the order chosen, your own labels (Vs, It...), the separator")
        self.act_text_generator.setToolTip(f"<b>Text generator</b><br>{self.act_text_generator.statusTip()}")
        # Contour lines (user's wish): the lines of equal value of the map, drawn on it (part of its design)
        self.act_contours = menu.addAction(contour_lines_icon(), "C&ontour Lines...", self.contour_lines_dialog)
        self.act_contours.setIconText("Contour lines")
        self.act_contours.setStatusTip("Draw the contour lines of the map — levels evenly spaced, every step, or "
                                       "those typed — with their colour, width and style; the length of each "
                                       "level's lines (drawn in copies, kept in sessions)")
        self.act_contours.setToolTip(f"<b>Contour lines</b><br>{self.act_contours.statusTip()}")
        # The full colour range again: Restore Image Z scale in the Z scale control (a double click on the colour bar)
        # The scale bar on images
        self.act_show_scale_bar = menu.addAction(show_scale_bar_icon(), "Show Scale B&ar", self.toggle_scale_bar)
        self.act_show_scale_bar.setCheckable(True)
        self.act_show_scale_bar.setStatusTip("Show or hide the scale bar on the image (its length written above it; "
                                             "bottom left at first)")
        self.act_edit_scale_bar = menu.addAction(edit_scale_bar_icon(), "&Edit Scale Bar...", self.scale_bar_dialog)
        self.act_edit_scale_bar.setStatusTip("Place, length and colour of the scale bar on the image")
        self.act_show_scale_bar.setIconText("Show scale bar")
        self.act_edit_scale_bar.setIconText("Edit scale bar")
        for action in (self.act_show_scale_bar, self.act_edit_scale_bar):
            action.setToolTip(f"<b>{action.iconText()}</b><br>{action.statusTip()}")
        menu.addSeparator()
        # Top view (2D) / 3D view of images, and the 3D settings
        self.view_group = QtGui.QActionGroup(self)
        self.act_view_2d = menu.addAction(view_2d_icon(), "&Top view", lambda: self.set_view_mode("2d"))
        self.act_view_2d.setStatusTip("The image seen from above, with its axes and colour scale (the default)")
        self.act_view_3d = menu.addAction(view_3d_icon(), "&3D view", lambda: self.set_view_mode("3d"))
        self.act_view_3d.setStatusTip("The image drawn as a lit surface in 3D (drag: rotate and tilt, wheel: zoom, "
                                      "right drag: move; 3D settings for every option)")
        for action in (self.act_view_2d, self.act_view_3d):
            action.setCheckable(True)
            self.view_group.addAction(action)
        self.act_view_2d.setChecked(True)
        self.act_3d_settings = menu.addAction(settings_3d_icon(), "3D &settings...", self.surface3d_dialog)
        self.act_3d_settings.setStatusTip("How the image is drawn in 3D: display type, projection, angles, scales, "
                                          "light, texture, colours")
        self.act_view_2d.setIconText("Top view")
        self.act_view_3d.setIconText("3D")
        self.act_3d_settings.setIconText("3D settings")
        for action in (self.act_view_2d, self.act_view_3d, self.act_3d_settings):
            action.setToolTip(f"<b>{action.text().replace('&', '').rstrip('.')}</b><br>{action.statusTip()}")
        menu.addSeparator()
        # Curves (spectrum, grid and line windows)
        curves = menu.addMenu("C&urves")
        self.act_curve_drawing = curves.addAction("Curve dra&wn settings...", self.curve_drawing_dialog)
        self.act_curve_drawing.setStatusTip("The look of the graph: colours, lines / circles / bars, axes, "
                                            "scales, ticks, numbers")
        # The drawn settings of a graph copied, to paste on another (the Curve drawn settings button's list)
        self.act_copy_curve_style = curves.addAction("&Copy Drawn Settings", self.copy_curve_style)
        self.act_copy_curve_style.setStatusTip("Copy the drawn settings of the graph — colours and lines, fonts and "
                                               "sizes, axis titles, units and scales, legend (names, order), grid, "
                                               "panel label, texts and arrows, graph size — to paste on another graph")
        self.act_paste_curve_style = curves.addAction("&Paste Drawn Settings", self.paste_curve_style)
        self.act_paste_curve_style.setStatusTip("Give the graph the drawn settings copied from another one (Copy "
                                                "Drawn Settings); its curves stay its own")
        for action in (self.act_copy_curve_style, self.act_paste_curve_style):
            action.setToolTip(f"<b>{action.text().replace('&', '')}</b><br>{action.statusTip()}")
        self._copied_curve_style: CopiedLook | None = None
        curves.addSeparator()
        self.act_zoom = curves.addAction("&Zoom", self.toggle_zoom)
        self.act_zoom.setCheckable(True)
        self.act_zoom.setStatusTip("Drag a rectangle over the graph with the mouse: the area opens in a new window "
                                   "(click Zoom again to cancel)")
        self.act_multiple_zoom = curves.addAction("Multiple &zoom...", self.multiple_curve_zoom)
        self.act_multiple_zoom.setCheckable(True)
        self.act_multiple_zoom.setStatusTip("Choose windows of curves, then drag a rectangle over the active graph: "
                                            "the same area of each window opens in a new window (click again to "
                                            "cancel)")
        self.act_point_measure = curves.addAction("M&easure", self.toggle_point_measure)
        self.act_point_measure.setCheckable(True)
        self.act_point_measure.setStatusTip("Move the mouse over a graph: the data point nearest to it is marked, with "
                                            "its X and Y values (also in the window's bottom line); a click fixes the "
                                            "point (click Measure again to stop)")
        self.act_measure = curves.addAction("Measure &two points", self.toggle_measure)
        self.act_measure.setCheckable(True)
        self.act_measure.setStatusTip("Two lines to drag along the graph: distances in X and Y and the area "
                                      "between them, in the window's bottom line (click again to stop)")
        self.act_fourier = curves.addAction("1D &Fourier transform...", self.fourier_dialog)
        self.act_fourier.setStatusTip("Fourier transform of the curve: profile info, amplitude against k, "
                                      "highest peak; Create Window opens it as curves")
        self.act_find_peaks = curves.addAction("Find &peaks...", self.find_peaks_dialog)
        self.act_find_peaks.setStatusTip("The most prominent peaks (or dips) of a curve of the graph: position, "
                                         "height, area, width (FWHM) and prominence, over zero or the line between "
                                         "their feet; marked on the graph, Copy table")
        self.act_statistics = curves.addAction("S&tatistics...", self.statistics_dialog)
        self.act_statistics.setStatusTip("Statistics of a curve of the graph: its values (min, max, mean, median, Ra, "
                                         "Rq, skewness, kurtosis) and integrals (lengths, areas, mean, RMS) over a "
                                         "range of X; its distributions, ACF, HHCF and PSDF (Create window)")
        curves.addSeparator()
        self.act_curve_derivative = curves.addAction("&Derivative", self.curve_derivative)
        self.act_curve_derivative.setStatusTip("Numerical derivative of the curves of the active window "
                                               "(neighbouring points); repeat for the second derivative")
        self.act_derivative_settings = curves.addAction("Curve derivative &settings...", self.curve_derivative_settings)
        self.act_derivative_settings.setStatusTip("Derivative over an interval of points (Auto, % of the points, "
                                                  "number of points): a wider interval smooths the noise")
        curves.addSeparator()
        self.act_invert_y = curves.addAction("Invert the curve (&Y-axis)",
                                             lambda: self.apply_curve_step({"step": "invert_y"}))
        self.act_invert_y.setStatusTip("Turn the curves upside down: y → −y (Undo: Ctrl+Z)")
        self.act_invert_x = curves.addAction("Invert the curve (&X-axis)",
                                             lambda: self.apply_curve_step({"step": "invert_x"}))
        self.act_invert_x.setStatusTip("Mirror the curves about x = 0: x → −x, e.g. the other bias sign "
                                       "convention (windows of curves)")
        self.act_smooth = curves.addAction(
            "Sm&ooth", lambda: self.apply_curve_step({"step": "smooth", "points": 3, "kernel": "average"}))
        self.act_smooth.setStatusTip("Smooth the curves: each point replaced by the average of itself and its two "
                                     "neighbours (3 points); apply again to smooth more")
        # Curve smooth settings (user's wish): a moving average of N points, a Gaussian of σ points, Savitzky–Golay
        self.act_smooth_settings = curves.addAction("Curve smooth s&ettings...", self.curve_smooth_settings)
        self.act_smooth_settings.setStatusTip("Smooth the curves the way you choose: a moving average of N points, a "
                                              "Gaussian of width σ, or Savitzky–Golay (peaks kept sharper), with a "
                                              "preview")
        self.act_redimension = curves.addAction("Re&dimension...", self.redimension_dialog)
        self.act_redimension.setStatusTip("New number of points of the curves: evenly spaced over the same range, "
                                          "values interpolated (windows of curves; Undo: Ctrl+Z)")
        self.act_graph_level = curves.addAction("Graph &level", lambda: self.apply_curve_step({"step": "level"}))
        self.act_graph_level.setStatusTip("Each curve minus its own least-squares straight line: a tilt or a linear "
                                          "background taken away (Undo: Ctrl+Z)")
        curves.addSeparator()
        self.act_recalibrate = curves.addAction("&Recalibrate a curve...", self.recalibrate_dialog)
        self.act_recalibrate.setStatusTip("New X and Y values (value × factor + offset, other unit) of the curves: "
                                          "a new window")
        self.act_multi_recalibrate = curves.addAction("Multiple re&calibrate...", self.multiple_recalibrate_dialog)
        self.act_multi_recalibrate.setStatusTip("Choose windows of curves, then recalibrate them all the same way: "
                                                "one new window each")
        # Bias auto offset correction: on / off for the active window of curves, line, gate map or grid (its tick
        # box too)
        self.act_x_offset = curves.addAction("Bias auto &offset correction", self.toggle_x_offset)
        self.act_x_offset.setCheckable(True)
        self.act_x_offset.setStatusTip("The bias axis shifted so that the current goes through zero at 0 V: the bias "
                                       "where the recorded current crosses zero is subtracted from the bias of every "
                                       "channel (windows of curves, line, gate and grid spectroscopies, against a "
                                       "voltage with their current; their tick box turns it on and off)")
        curves.addSeparator()
        self.act_merge_curves = curves.addAction("&Merge curves...", self.merge_curves_dialog)
        self.act_merge_curves.setStatusTip("Plot the curves of several windows in one new window")
        self.act_subtract_curve = curves.addAction("Su&btract curve...", self.subtract_curve_dialog)
        self.act_subtract_curve.setStatusTip("A curve minus a reference curve (of this window or another) in a new "
                                             "window: on-site − off-site Δf(Z) (the short-range part), forward − "
                                             "backward sweep (the hysteresis), a spectrum − the substrate's...")
        self.act_graph_align = curves.addAction("Graph &align...", self.graph_align_dialog)
        self.act_graph_align.setStatusTip("The curves of the graph shifted along X onto a reference curve (the "
                                          "widest), each by the shift that matches them best, in a new window")
        self.act_show_average = curves.addAction("Show &average", self.toggle_show_average)
        self.act_show_average.setCheckable(True)
        self.act_show_average.setStatusTip("Show the average of the curves plotted in the active window")
        curves.addSeparator()
        self.act_average_line = curves.addAction("Average &line", self.open_average_line)
        self.act_average_line.setStatusTip("The average of the curves plotted in the active window, alone in a "
                                           "new window")
        self.act_average_spectrum = curves.addAction("Average s&pectrum", self.open_average_spectrum)
        self.act_average_spectrum.setStatusTip("The average of all the spectra of the grid or line spectroscopy "
                                               "(the signal as displayed: channel, sweep, processing, "
                                               "normalisation), alone in a new window")
        self.act_extract_line = curves.addAction("E&xtract line...", self.extract_line_dialog)
        self.act_extract_line.setStatusTip("Choose one line of the graph (or all of them): each opens alone in a "
                                           "new window")
        self.act_curve_to_image = curves.addAction("Curve to &image", self.open_curve_to_image)
        self.act_curve_to_image.setStatusTip("The curves plotted together as the rows of one image, in the order "
                                             "plotted (merged curves: the order of the merge; first curve at the "
                                             "bottom)")
        curves.aboutToShow.connect(self._update_curve_actions)
        menu.addSeparator()
        self.act_undo_process = menu.addAction("&Undo Last Process", self.undo_process)
        self.act_undo_process.setShortcut(QtGui.QKeySequence.StandardKey.Undo)
        self.act_undo_process.setStatusTip("Undo the last processing step of the active window "
                                           "(image: Plane...; curves: Derivative...)")
        self.act_restore = menu.addAction("Restore &Original Data", self.restore_original_data)
        self.act_restore.setStatusTip("Remove all the processing steps of the active window")
        for action in self.process_actions.values():
            action.setToolTip(action.statusTip().split(" — ")[0])
        for action, short in ((self.act_undo_process, "Undo"), (self.act_restore, "Original"),
                              (self.act_reverse, "Reverse"), (self.act_colorbar, "Colour Bar"),
                              (self.act_curve_drawing, "Curve drawn settings"),
                              (self.act_zoom, "Zoom"), (self.act_multiple_zoom, "Multiple zoom"),
                              (self.act_point_measure, "Measure"),
                              (self.act_measure, "Measure two points"),
                              (self.act_fourier, "1D Fourier transform"), (self.act_find_peaks, "Find peaks"),
                              (self.act_statistics, "Statistics"),
                              (self.act_graph_level, "Graph level"), (self.act_graph_align, "Graph align"),
                              (self.act_curve_derivative, "Derivative"),
                              (self.act_derivative_settings, "Curve derivative settings"),
                              (self.act_invert_y, "Invert the curve (Y-axis)"),
                              (self.act_invert_x, "Invert the curve (X-axis)"), (self.act_smooth, "Smooth"),
                              (self.act_smooth_settings, "Curve smooth settings"),
                              (self.act_redimension, "Redimension"),
                              (self.act_recalibrate, "Recalibrate a curve"),
                              (self.act_multi_recalibrate, "Multiple recalibrate"),
                              (self.act_x_offset, "Bias auto offset correction"),
                              (self.act_merge_curves, "Merge curves"), (self.act_show_average, "Show average"),
                              (self.act_subtract_curve, "Subtract curve"),
                              (self.act_average_line, "Average line"),
                              (self.act_average_spectrum, "Average spectrum"), (self.act_extract_line, "Extract line"),
                              (self.act_curve_to_image, "Curve to image")):
            action.setIconText(short)  # text of the tool bar buttons
            action.setToolTip(action.statusTip() or action.text().replace("&", ""))
        # The curve tool bar shows icons: the tool tip starts with the name.  The tools that do for curves what an image
        # tool does for images (Zoom, Derivative and its settings, Smooth, Redimension, Recalibrate) have the image
        # tool's icon (user's wish: one look for one tool).
        for action, icon in ((self.act_curve_drawing, curve_drawing_icon()), (self.act_zoom, image_zoom_icon()),
                             (self.act_multiple_zoom, multiple_zoom_icon()),
                             (self.act_point_measure, point_measure_icon()), (self.act_measure, measure_icon()),
                             (self.act_fourier, fourier_icon()), (self.act_find_peaks, find_peaks_icon()),
                             (self.act_statistics, statistics_icon()),
                             (self.act_graph_level, graph_level_icon()), (self.act_graph_align, graph_align_icon()),
                             (self.act_curve_derivative, image_derivative_icon()),
                             (self.act_derivative_settings, image_derivative_advanced_icon()),
                             (self.act_invert_y, invert_y_icon()), (self.act_invert_x, invert_x_icon()),
                             (self.act_smooth, image_smooth_icon()), (self.act_smooth_settings, gaussian_smooth_icon()),
                             (self.act_redimension, image_redimension_icon()),
                             (self.act_recalibrate, image_recalibrate_icon()),
                             (self.act_multi_recalibrate, image_recalibrate_icon(multiple=True)),
                             (self.act_x_offset, x_offset_icon()),
                             (self.act_merge_curves, merge_curves_icon()), (self.act_show_average, show_average_icon()),
                             (self.act_subtract_curve, subtract_curve_icon()),
                             (self.act_average_line, average_line_icon()),
                             (self.act_average_spectrum, average_spectrum_icon()),
                             (self.act_extract_line, extract_line_icon()),
                             (self.act_curve_to_image, curve_to_image_icon())):
            action.setIcon(icon)
            action.setToolTip(f"<b>{action.iconText()}</b><br>{action.statusTip()}")
        menu.aboutToShow.connect(self._update_process_actions)
        self.mdi.subWindowActivated.connect(self._update_process_actions)
        self._update_process_actions()

    def active_map(self) -> ImagePlot | None:
        """The map the image tools act on: the clicked one, else the window's map."""
        widget = self.active_data_window()
        if widget is None:
            return None
        plot = widget.active_plot()
        return plot if isinstance(plot, ImagePlot) else widget.map_plot()

    def _update_process_actions(self, *_args) -> None:
        widget = self.active_data_window()
        image = isinstance(widget, ImageWindow)
        if self._local_plane is not None and self._local_plane[0] is not widget:  # another window: no areas pending
            self._stop_local_plane()
        if self._image_zoom is not None and self._image_zoom[0] is not widget:  # another window: no zoom pending
            self._stop_image_zoom()
        if self._profile is not None and self._profile[0] is not widget and not self._placing_profiles:
            self._stop_profile()  # another window: no more lines
        if self._extremes is not None and self._extremes[0] is not widget:
            self._stop_extremes()
        if self._grid_selection is not None and self._grid_selection[0] is not widget:
            self._stop_grid_selection()
        movie = isinstance(widget, MovieWindow)
        grid = isinstance(widget, GridWindow)
        line = isinstance(widget, LineWindow)
        qpi = isinstance(widget, QPIWindow)
        for key, action in self.process_actions.items():  # a movie, a grid, a line: the image tools that work on them
            action.setEnabled((image and (not movie or key in MOVIE_TOOLS))
                              or (grid and key in GRID_TOOLS and not (qpi and key in QPI_LEFT_OUT))
                              or (line and key in LINE_TOOLS))  # (a gate map too)
        self._update_lockin_action()
        masked = image and not movie and getattr(widget, "mask", None) is not None
        for key in MASK_USES:  # (the tools that use a mask: the image must have one)
            self.process_actions[key].setEnabled(masked)
        self.act_show_mask.setEnabled(masked)
        self.act_show_mask.setChecked(not masked or widget.mask_shown)
        self.act_movie.setEnabled(image)
        for action in self.movie_actions:
            action.setEnabled(movie)
        for action in self.grid_actions:
            action.setEnabled(grid)
        # (a gate dependent STS map: spectra at one place against gate voltage, no line on the sample)
        self.act_localize.setEnabled((grid or line or isinstance(widget, SpectrumWindow))
                                     and not isinstance(widget, GateWindow))
        self.act_select_points.setChecked(self._grid_selection is not None and self._grid_selection[2] == "points")
        self.act_select_areas.setChecked(self._grid_selection is not None and self._grid_selection[2] == "areas")
        self.act_expanded.setChecked(grid and widget.is_expanded())
        for key in ("zoom", "multiple_zoom"):
            self.process_actions[key].setChecked(self._image_zoom is not None and self._image_zoom[2] == key)
        for key in ("profile", "multiple_profile"):
            self.process_actions[key].setChecked(self._profile is not None and self._profile[2] == key)
        self.process_actions["extremes"].setChecked(self._extremes is not None)
        self._update_map_reading()
        self.act_duplicate.setEnabled(widget is not None)
        plot = self.active_map()
        has_map = plot is not None
        self.act_reverse.setEnabled(has_map)
        self.act_reverse.setChecked(has_map and widget.reversed_colours)
        self.act_colorbar.setEnabled(has_map)
        self.act_colorbar.setChecked(has_map and plot.colorbar_visible())
        self.act_palette.setEnabled(has_map)
        self.act_image_drawing.setEnabled(has_map)
        self.act_copy_image_design.setEnabled(has_map)
        self.act_paste_image_design.setEnabled(has_map and self._copied_image_design is not None)
        self.act_insert_texts.setEnabled(has_map)
        self.act_contours.setEnabled(has_map)
        self.act_text_generator.setEnabled(widget is not None and widget.active_plot() is not None)
        steps =widget.history if image else (widget.curve_steps if widget is not None else [])
        if grid or line:
            steps = [*widget.history, *widget.curve_steps]  # (the maps' processing and the spectra's)
        for action in (self.act_undo_process, self.act_restore):
            action.setEnabled(bool(steps))
        mode = widget.view_mode if image else "2d"
        bar = plot.scale_bar if has_map else None  # (also drawn in the 3D view, user's wish)
        self.act_show_scale_bar.setEnabled(bar is not None)
        self.act_edit_scale_bar.setEnabled(bar is not None)
        self.act_show_scale_bar.setChecked(bar is not None and bar.show)
        for action in (self.act_view_2d, self.act_view_3d, self.act_3d_settings):
            action.setEnabled(image)
        (self.act_view_3d if mode == "3d" else self.act_view_2d).setChecked(True)
        if hasattr(self, "view_button"):
            self.view_button.setEnabled(image)
            self._show_view_button(mode)

    def toggle_colorbar(self) -> None:
        plot = self.active_map()
        if plot is not None:
            plot.set_colorbar_visible(not plot.colorbar_visible())
            self._update_process_actions()

    def _axis_double_clicked(self, widget: DataWindow, plot, side: str) -> None:
        """A double click on an axis (or its title) of a plot: Image drawn settings for a map, Curve drawn settings
        on the Scale & axis tab for a graph of curves — at that axis."""
        window = next((w for w in self.data_windows() if w.widget() is widget), None)
        if window is None:
            return
        self.mdi.setActiveSubWindow(window)
        if isinstance(plot, ImagePlot):
            self.image_drawing_dialog(side)
        else:
            self.curve_drawing_dialog(side)

    def _legend_double_clicked(self, widget: DataWindow, curve: int) -> None:
        """A double click on the legend of a graph of curves: Curve drawn settings at the legend, the name of the
        curve double-clicked (``curve`` ≥ 0) edited in place."""
        window = next((w for w in self.data_windows() if w.widget() is widget), None)
        if window is None:
            return
        self.mdi.setActiveSubWindow(window)
        self.curve_drawing_dialog(legend_curve=curve)

    def _curve_double_clicked(self, widget: DataWindow, curve: int) -> None:
        """A double click on a curve of a graph (user's wish): Curve drawn settings on the Curves tab, at that
        curve."""
        window = next((w for w in self.data_windows() if w.widget() is widget), None)
        if window is None:
            return
        self.mdi.setActiveSubWindow(window)
        self.curve_drawing_dialog(curve=curve)

    def image_drawing_dialog(self, side: str = "") -> bool:
        """Process ▸ Image drawn settings: the axes of the active map (:mod:`.image_style`) — titles, ticks, numbers,
        log10 scales, axes shown, lines, colours and font; the map follows each change, Cancel puts it back, OK to
        all gives the settings to every map in the workspace (the texts written on each one kept).  True if
        accepted.  ``side``: the axis to show first ("bottom", "left"... — double-clicked on the map)."""
        widget, plot = self.active_data_window(), self.active_map()
        if widget is None or plot is None or plot.data is None:
            self.statusBar().showMessage("Select an image or a map first", 4000)
            return False
        if isinstance(widget, ImageWindow) and widget.view_mode == "3d":
            widget.set_view_mode("2d")
        note = self._log_blocked(widget, plot)
        possible = {d: plot.log_possible(d) and (not note or plot.log_axes()[d == "y"]) for d in ("x", "y")}
        titles = {d: plot.labels[d][0] for d in ("x", "y")}
        _x0, _y0, w, h = plot.extent
        units = {d: prefixed_unit(abs(size), plot.labels[d][1]) for d, size in (("x", w), ("y", h))}
        dialog = ImageDrawSettingsDialog(plot.draw_style(), titles, possible, log_note=note,
                                         apply=plot.set_draw_style, parent=self, units=units,
                                         image_area=plot.image_area(), aspect=plot.fixed_aspect(),
                                         palette=graph_colours.of(plot))
        dialog.show_axis(side)
        source = next((sub for sub in self.data_windows() if sub.widget() is widget), None)
        size_before = source.size() if source is not None else None  # (Cancel: the window's size again)
        try:
            accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            if not accepted and size_before is not None and plot.image_size_px() is None:
                source.resize(size_before)
            if accepted and dialog.to_all:
                style = dialog.draw_style()
                maps = [p for w in self.data_windows() for p in w.widget().map_plots()]
                for target in maps:
                    if target is not plot:  # (the titles, log10 scales and texts of each map: its own)
                        target.set_draw_style(style.given_to(target.draw_style()))
                self.statusBar().showMessage(f"Image drawn settings given to {len(maps)} map(s)", 5000)
        finally:
            dialog.deleteLater()
        self._update_process_actions()
        return accepted

    def insert_texts_dialog(self) -> bool:
        """Image tool bar ▸ Insert texts: the texts written on the active map — an image, the map of a grid or of a
        line spectroscopy (:class:`.image_style.ImageTextsDialog`); the map follows each change, Cancel puts it back.
        True if accepted."""
        widget, plot = self.active_data_window(), self.active_map()
        if widget is None or plot is None or plot.data is None:
            self.statusBar().showMessage("Select an image or a map first", 4000)
            return False
        if isinstance(widget, ImageWindow) and widget.view_mode == "3d":
            widget.set_view_mode("2d")
        dialog = ImageTextsDialog(plot.draw_style(), apply=plot.set_draw_style, parent=self)
        try:
            accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()
        self._update_process_actions()
        return accepted

    def contour_lines_dialog(self) -> bool:
        """Image tool bar ▸ Contour lines: the contour lines of the active map — an image, the map of a grid or of a
        line spectroscopy (:class:`.image_style.ContourLinesDialog`); the map follows each change, Cancel puts it
        back.  True if accepted."""
        widget, plot = self.active_data_window(), self.active_map()
        if widget is None or plot is None or plot.data is None:
            self.statusBar().showMessage("Select an image or a map first", 4000)
            return False
        if isinstance(widget, ImageWindow) and widget.view_mode == "3d":
            widget.set_view_mode("2d")
        data = plot.data  # (an array: the map as shown)
        rows, cols = data.shape
        x0, y0, w, h = getattr(plot, "_rect", (0.0, 0.0, float(cols), float(rows)))
        labels = plot.labels
        length_unit = labels["x"][1] if labels["x"][1] == labels["y"][1] else ""
        dialog = ContourLinesDialog(plot.draw_style(), data, labels["z"], (abs(h) / rows, abs(w) / cols), length_unit,
                                    apply=plot.set_draw_style, parent=self)
        try:
            accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()
        self._update_process_actions()
        return accepted

    def text_generator_dialog(self) -> bool:
        """Image / Curve tool bar ▸ Text generator (user's wish): a text made of the metadata of the active window — the
        fields ticked, in the order ticked, with their labels, joined by the separator chosen
        (:class:`.text_generator.TextGeneratorDialog`) — written on the plot clicked last, its map or its graph of
        curves (:meth:`write_generated_text`).  The choice is kept whatever the button (also for the next start, and
        in the sessions saved).  True if a text was written."""
        widget = self.active_data_window()
        plot = widget.active_plot() if widget is not None else None
        if widget is None or plot is None:
            self.statusBar().showMessage("Click an image, a map or a graph of curves first", 4000)
            return False
        on_map = isinstance(plot, ImagePlot)
        if on_map and plot.data is None:
            self.statusBar().showMessage("The map has no data to write on", 4000)
            return False
        dialog = TextGeneratorDialog(widget, self.text_choice, target="map" if on_map else "graph", parent=self)
        try:
            accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            self.set_text_choice(dialog.choice())
        finally:
            dialog.deleteLater()
        return accepted and self.write_generated_text(widget, plot)

    def set_text_choice(self, choice: TextChoice) -> None:
        """The Text generator's choice (kept for the next start)."""
        self.text_choice = TextChoice.from_dict(choice.to_dict())
        self.text_choice.save(self.settings)

    def write_generated_text(self, widget, plot) -> bool:
        """The text of the Text generator's choice for ``widget`` written on ``plot``: on a map, a text of Insert texts
        (white, under the texts already at the top left); on a graph of curves, a text of its drawn settings (at the
        top left of the range shown, in the colour of the axis titles).  Either is then dragged, changed (double
        click) or removed (Delete) as any text there.  False if the window has none of the fields."""
        choice = self.text_choice
        if isinstance(plot, ImagePlot):
            text = marked_text(widget, choice)
            if not text:
                self.statusBar().showMessage("Text generator: the window has none of the fields chosen", 5000)
                return False
            if isinstance(widget, ImageWindow) and widget.view_mode == "3d":
                widget.set_view_mode("2d")  # (the texts: on the top view)
            style = plot.draw_style()
            style.texts.append(ImageText(text=text, x=0.03, y=0.03 + 0.1 * (len(style.texts) % 8), size=choice.size))
            plot.set_draw_style(style)
        else:
            text = html_text(widget, choice)
            if not text:
                self.statusBar().showMessage("Text generator: the window has none of the fields chosen", 5000)
                return False
            style = (getattr(plot, "curve_style", None) or default_style(plot)).copy()
            (x0, x1), (y0, y1) = plot.getPlotItem().getViewBox().viewRange()  # (view coordinates, as its texts')
            style.annotations.append(Annotation("text", text=text, x=x0 + 0.03 * (x1 - x0), y=y1 - 0.03 * (y1 - y0),
                                                colour=style.titles, size=choice.size))
            apply_style(plot, style, resize=False)
        self._update_process_actions()
        self.statusBar().showMessage("Text generator: the text is written — drag it to its place, double-click it to "
                                     "change it", 6000)
        return True

    def _log_blocked(self, widget, plot) -> str:
        """Why the map cannot take a log10 axis now ("" if it can): marks drawn on it in its linear coordinates."""
        if self._mouse_tool_on(plot):
            return "Finish the mouse tool working on the image first"
        if self.profile_manager.profiles_on(widget) or (isinstance(widget, ImageWindow)
                                                        and self.localizations.on(widget)):
            return "Remove the profiles and the Localize acquisition marks drawn on the image first"
        if isinstance(widget, GridWindow) and widget.selections:
            return "Close the windows of the points / areas chosen on the map first"
        return ""

    def _linear_map(self, plot, tool: str) -> bool:
        """False (with a message) for a map with a log10 axis: the mouse tools draw in its linear coordinates."""
        if plot is not None and any(plot.log_axes()):
            self.statusBar().showMessage(f"{tool}: the image has a log10 axis — switch it off (Image drawn settings) "
                                         "to draw on the image", 8000)
            return False
        return True

    def palette_settings_dialog(self) -> bool:
        """Image tool bar ▸ Palette setting: the only way to change the palette of
        the active map; on OK the window shows it.  True if accepted."""
        widget, plot = self.active_data_window(), self.active_map()
        if widget is None or plot is None or plot.data is None:
            self.statusBar().showMessage("Select an image or a map first", 4000)
            return False
        dialog = PaletteDialog(colormaps.palette_for(widget.colormap_name), plot.data, plot.colorbar.levels(),
                               plot.labels["z"], reverse=plot._reverse, parent=self, store=self.settings)
        set_pixel_aspect(dialog, plot.pixel_aspect())
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            chosen = dialog.chosen_colormap()
        finally:
            dialog.deleteLater()
        widget.set_colormap(chosen)
        self.statusBar().showMessage(f"Palette: {chosen}", 4000)
        return True

    def apply_process(self, step: str) -> None:
        """Process ▸ Plane / Flatten / ...: one more step on the active image (Derivative: also on the maps of a grid,
        a QPI stack, a line or a gate map)."""
        widget = self._map_window()
        if widget is None:
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            widget.apply_step(step)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._update_process_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)

    # --------------------------------------------------------------- scale bar
    def toggle_scale_bar(self) -> None:
        """Image tool bar ▸ Show scale bar: show or hide the scale bar on the active image."""
        plot = self.active_map()
        if plot is None or plot.scale_bar is None:
            self.statusBar().showMessage("No scale bar on this window (only on images and maps)", 5000)
            self._update_process_actions()
            return
        settings = plot.scale_bar.copy()
        settings.show = not settings.show
        self._set_scale_bar(plot, settings)
        self._update_process_actions()

    def _set_scale_bar(self, plot: ImagePlot, settings) -> None:
        """The scale bar of ``plot``, shown on the top view and in the 3D view of its image."""
        plot.set_scale_bar(settings)
        widget = self.active_data_window()
        if isinstance(widget, ImageWindow) and widget.plot is plot:
            widget._refresh_3d()

    def scale_bar_dialog(self) -> None:
        """Image tool bar ▸ Edit scale bar: place, length and colour of the active image's scale bar."""
        plot = self.active_map()
        if plot is None or plot.scale_bar is None:
            self.statusBar().showMessage("No scale bar on this window (only on images and maps)", 5000)
            return
        width = plot.framed_extent[2]  # (as the bar on the map: the width the axes frame)
        dialog = ScaleBarDialog(plot.scale_bar, width, plot.labels["x"][1],
                                preview=lambda settings: self._scale_bar_preview(plot),
                                apply=lambda settings: self._set_scale_bar(plot, settings), parent=self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
        self._update_process_actions()

    @staticmethod
    def _scale_bar_preview(plot: ImagePlot) -> QtGui.QImage:
        return plot.map_image(min_size=240)

    # ----------------------------------------------------------------- 3D view
    def _show_view_button(self, mode: str) -> None:
        """The Top view / 3D button shows the view of the active image."""
        current = self.act_view_3d if mode == "3d" else self.act_view_2d
        self.view_button.setIcon(current.icon())
        other = "top view" if mode == "3d" else "3D view"
        self.view_button.setToolTip(f"<b>{current.iconText()}</b><br>Click: switch to the {other}; arrow: choose "
                                    "the view (Top view, 3D)")

    def set_view_mode(self, mode: str) -> None:
        """Image tool bar ▸ Top view / 3D: how the active image is shown."""
        widget = self.active_data_window()
        if not isinstance(widget, ImageWindow):
            self.statusBar().showMessage("Select an image window first", 4000)
            self._update_process_actions()
            return
        if mode == "3d":
            self._stop_local_plane()  # areas and lines are drawn on the top view
            self._stop_image_zoom()
            self._stop_profile()
            self._stop_extremes()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            widget.set_view_mode(mode)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._update_process_actions()
        self.statusBar().showMessage("3D view: drag to rotate and tilt, wheel to zoom, right drag to move "
                                     "(Image tool bar ▸ 3D settings)" if mode == "3d" else "Top view", 6000)

    def toggle_view_mode(self) -> None:
        """A click on the Top view / 3D button: the other view."""
        widget = self.active_data_window()
        self.set_view_mode("2d" if isinstance(widget, ImageWindow) and widget.view_mode == "3d" else "3d")

    def surface3d_dialog(self) -> None:
        """Image tool bar ▸ 3D settings: how the active image is drawn in 3D; OK shows it in 3D."""
        widget = self.active_data_window()
        if not isinstance(widget, ImageWindow):
            self.statusBar().showMessage("Select an image window first", 4000)
            return
        images = [(w.windowTitle(), w.widget().map_colours()) for w in self.data_windows()
                  if isinstance(w.widget(), ImageWindow) and w.widget() is not widget]
        dialog = surface3d.Surface3DDialog(widget.surface_source, widget.surface_settings.copy(), images,
                                           parent=self, store=self.settings, scale_bar=widget.surface_view.scale_bar,
                                           colour_scale=widget.colour_scale)
        if widget.surface_texture is not None:
            dialog.set_texture(widget.surface_texture[1], widget.surface_texture[0])

        def apply() -> None:  # OK, and Apply (user's wish: the window shows the settings while the dialog stays open)
            texture = None if dialog.texture is None else (dialog.texture_name, dialog.texture)
            widget.set_surface_settings(dialog.settings(), texture)
            if self.active_data_window() is widget:
                self.set_view_mode("3d")
            else:
                widget.set_view_mode("3d")

        dialog.applied.connect(apply)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            apply()
        finally:
            dialog.deleteLater()

    def global_plane(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Global plane: the best plane through the whole image subtracted, in a new window
        (the active window is not changed).  A grid: from every map; a line: from its map."""
        widget = self._map_window()
        if widget is None:
            return None
        window = self.open_with_step(widget, "plane", "global plane")
        self.statusBar().showMessage(f"Global plane subtracted in the new window “{window.widget().dataset.name}”",
                                     6000)
        return window

    def global_fit2(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Fit 2nd (global): the best 2nd-order surface through the whole image subtracted, in a
        new window (the active window is not changed)."""
        widget = self.active_data_window()
        if not isinstance(widget, ImageWindow):
            self.statusBar().showMessage("Select an image window first", 4000)
            return None
        window = self.open_with_step(widget, "fit2", "fit 2nd global")
        self.statusBar().showMessage(f"Global 2nd-order fit subtracted in the new window "
                                     f"“{window.widget().dataset.name}”", 6000)
        return window

    def global_poly_fit(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Polynomial fit (global) (user's wish): the Polynomial Fit window (the order n, with
        previews); OK subtracts the best surface of order n through the whole image, in a new window "… (fit 3rd
        global)" (the active window is not changed).  A movie: from every frame."""
        widget = self.active_data_window()
        if not isinstance(widget, ImageWindow):
            self.statusBar().showMessage("Select an image window first", 4000)
            return None
        order = self._poly_fit_order(widget)
        if order is None:
            return None
        window = self.open_with_step(widget, {"step": POLY_FIT, "order": order}, f"fit {ordinal(order)} global")
        self.statusBar().showMessage(f"Global {ordinal(order)}-order polynomial fit subtracted in the new window "
                                     f"“{window.widget().dataset.name}”", 6000)
        return window

    def _poly_fit_order(self, widget: ImageWindow, regions: list | None = None) -> int | None:
        """The Polynomial Fit window on the image of ``widget`` (local: with the ``regions`` drawn on it): the order
        chosen — remembered, offered the next time —, None if cancelled."""
        settings = self.settings
        dialog = PolynomialFitDialog(widget.processed_data(), widget.colormap_name, widget.reversed_colours,
                                     order=settings.value("image/poly_fit_order", POLY_FIT_ORDER, type=int),
                                     regions=regions, robust=widget.map_plot().robust, parent=self)
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            order = dialog.order()
        finally:
            dialog.deleteLater()
        settings.setValue("image/poly_fit_order", order)
        return order

    def _map_window(self) -> "ImageWindow | GridWindow | LineWindow | None":
        """The active image window, or grid / line window (its maps: Global plane, Smooth, Flatten, Equalize)."""
        widget = self.active_data_window()
        if not isinstance(widget, (ImageWindow, GridWindow, LineWindow)):
            self.statusBar().showMessage("Select an image window first", 4000)
            return None
        return widget

    def smooth_image(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Smooth: the standard 3 × 3 smooth at once, in a new window (the active window is
        not changed; Smooth on the new window smooths more).  A grid: every map smoothed; a line: its map."""
        widget = self._map_window()
        if widget is None:
            return None
        window = self.open_with_step(widget, "smooth", "smoothed")
        self.statusBar().showMessage(f"Smoothed (3 × 3) in the new window “{window.widget().dataset.name}”", 6000)
        return window

    def gaussian_smooth_dialog(self) -> None:
        """Image tool bar ▸ Gaussian smooth: the Gaussian Smooth window (X and Y decay distances); Apply smooths
        the window's image, Create Window opens the result in a new window.  The distances are remembered."""
        widget = self.active_data_window()
        if not isinstance(widget, (ImageWindow, GridWindow)):  # (a grid: every map, user's wish)
            self.statusBar().showMessage("Select an image window first", 4000)
            return
        settings = self.settings
        dialog = GaussianSmoothDialog(widget.processed_data(), widget.colormap_name, widget.reversed_colours,
                                      x=settings.value("image/gaussian_x", 1.0, type=float),
                                      y=settings.value("image/gaussian_y", 1.0, type=float), parent=self)
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            step, new_window = dialog.step(), dialog.create_window
            settings.setValue("image/gaussian_x", step["x"])
            settings.setValue("image/gaussian_y", step["y"])
        finally:
            dialog.deleteLater()
        if new_window:
            window = self.open_with_step(widget, step, "Gaussian smooth")
            self.statusBar().showMessage(f"Gaussian smooth opened in “{window.widget().dataset.name}”", 6000)
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            widget.apply_step(step)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._update_process_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)

    def matrix_convolution_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Matrix convolution: the Matrix Convolution window (the Laplacian at first); OK opens
        the filtered image in a new window "… (<matrix>)"."""
        widget = self.active_data_window()
        if not isinstance(widget, (ImageWindow, GridWindow)):  # (a grid: every map, user's wish)
            self.statusBar().showMessage("Select an image window first", 4000)
            return None
        dialog = MatrixConvolutionDialog(widget.processed_data(), widget.colormap_name, widget.reversed_colours,
                                         parent=self, store=self.settings)
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            step = dialog.step()
        finally:
            dialog.deleteLater()
        window = self.open_with_step(widget, step, step["name"])
        self.statusBar().showMessage(f"Matrix convolution ({step['name']}) opened in "
                                     f"“{window.widget().dataset.name}”", 6000)
        return window

    # Local plane, Fit 2nd (local), Polynomial fit (local) and Remove Spots — areas drawn with the mouse: (menu text,
    # window suffix) of each (Polynomial fit: the suffix names the order chosen, "fit 3rd local")
    LOCAL_FITS = {LOCAL_PLANE: ("Local plane", "local plane"), LOCAL_FIT2: ("Fit 2nd (local)", "fit 2nd local"),
                  LOCAL_POLY_FIT: ("Polynomial fit (local)", "fit {} local"),
                  REMOVE_SPOTS: ("Remove Spots", "spots removed")}

    def toggle_local_plane(self) -> None:
        """Image tool bar ▸ Local plane: draw areas on the active image (left mouse button), right-click
        applies (a new window), Esc or Local plane again cancels."""
        self._toggle_local_fit(LOCAL_PLANE)

    def toggle_local_fit2(self) -> None:
        """Image tool bar ▸ Fit 2nd (local): as Local plane, with a 2nd-order surface."""
        self._toggle_local_fit(LOCAL_FIT2)

    def toggle_local_poly_fit(self) -> None:
        """Image tool bar ▸ Polynomial fit (local) (user's wish): as Local plane; the right click opens the
        Polynomial Fit window (the order n, previews with the areas), whose OK subtracts the surface of order n
        through the areas in a new window."""
        self._toggle_local_fit(LOCAL_POLY_FIT)

    def _toggle_local_fit(self, kind: str) -> None:
        title = self.LOCAL_FITS[kind][0]
        if self._local_plane is not None:
            same = self._local_kind == kind
            self._stop_local_plane()
            if same:  # the same tool again: cancelled
                self.statusBar().showMessage(f"{title} cancelled", 4000)
                return
        widget = self.active_data_window()
        if not isinstance(widget, ImageWindow):
            self.process_actions[kind].setChecked(False)
            self.statusBar().showMessage("Select an image window first", 4000)
            return
        if widget.view_mode == "3d":  # the areas are drawn on the top view
            widget.set_view_mode("2d")
            self._update_process_actions()
        if not self._linear_map(widget.plot, title):
            self.process_actions[kind].setChecked(False)
            return
        self._stop_image_zoom()  # (one mouse tool at a time)
        self._stop_profile()
        self._stop_extremes()
        then = "choose the order" if kind == LOCAL_POLY_FIT else "apply"  # (what the right click does)
        selection = AreaSelection(widget.plot, self, name=title, action=then)
        selection.finished.connect(lambda regions, w=widget, k=kind: self._local_plane_drawn(w, regions, k))
        selection.cancelled.connect(self._local_plane_cancelled)
        selection.hint.connect(lambda text: self.statusBar().showMessage(text, 20000))
        self._local_plane, self._local_kind = (widget, selection), kind
        self.process_actions[kind].setChecked(True)
        self._mouse_onto_image(widget, widget.plot)  # (user's wish: ready to draw, as Zoom and Profile)
        if kind == REMOVE_SPOTS:
            self.statusBar().showMessage("Remove Spots: drag a rectangle around each spot with the left mouse button "
                                         "(the ellipse inside it is filled in), then right-click to apply (Backspace "
                                         "removes the last one, Esc cancels)", 20000)
            return
        self.statusBar().showMessage(f"{title}: drag one or more areas with the left mouse button, then "
                                     f"right-click to {then} (Backspace removes the last area, Esc cancels)", 20000)

    def toggle_remove_spots(self) -> None:
        """Image tool bar ▸ Remove Lines ▸ Remove Spots: rectangles drawn around spots on the active image; a
        right-click fills the ellipses inside them in from around them, on the image (Undo: Ctrl+Z)."""
        self._toggle_local_fit(REMOVE_SPOTS)

    def _stop_local_plane(self) -> None:
        if self._local_plane is not None:
            _widget, selection = self._local_plane
            self._local_plane = None
            selection.stop()
            selection.deleteLater()
        for kind in self.LOCAL_FITS:
            self.process_actions[kind].setChecked(False)

    def _local_plane_cancelled(self) -> None:
        title = self.LOCAL_FITS[self._local_kind][0]
        self._stop_local_plane()
        self.statusBar().showMessage(f"{title} cancelled", 4000)

    def _local_plane_drawn(self, widget: ImageWindow, regions: list,
                           kind: str = LOCAL_PLANE) -> QtWidgets.QMdiSubWindow | None:
        """Right-click after drawing the areas: the image with the local plane (or 2nd-order surface; Polynomial fit:
        the surface of the order then chosen in the Polynomial Fit window) subtracted, in a new window."""
        title, suffix = self.LOCAL_FITS[kind]
        self._stop_local_plane()
        if kind == REMOVE_SPOTS:  # on the image itself
            step = {"step": REMOVE_SPOTS, "regions": [[*list(r)[:4], "ellipse"] for r in regions]}
            try:
                QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
                try:
                    widget.apply_step(step)
                finally:
                    QtWidgets.QApplication.restoreOverrideCursor()
            except ValueError as exc:
                QtWidgets.QMessageBox.information(self, title, str(exc))
                return None
            self._update_process_actions()
            self.statusBar().showMessage(f"Remove Spots: {len(regions)} spot(s) filled in (Undo: Ctrl+Z)", 8000)
            return None
        if kind == LOCAL_POLY_FIT:  # the order chosen in the Polynomial Fit window, which shows the areas
            order = self._poly_fit_order(widget, regions)  # (areas too small for an order: said there, OK waits)
            if order is None:
                self.statusBar().showMessage(f"{title} cancelled", 4000)
                return None
            step = {"step": kind, "order": order, "regions": [list(r) for r in regions]}
            window = self.open_with_step(widget, step, suffix.format(ordinal(order)))
            self.statusBar().showMessage(f"Local {ordinal(order)}-order polynomial fit ({len(regions)} area(s)) "
                                         f"subtracted in the new window “{window.widget().dataset.name}”", 8000)
            return window
        try:
            local_fit(widget.processed_data(), regions, LOCAL_FIT_ORDER[kind])  # e.g. areas without data only
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, title, str(exc))
            return None
        window = self.open_with_step(widget, {"step": kind, "regions": [list(r) for r in regions]}, suffix)
        self.statusBar().showMessage(f"{title} ({len(regions)} area(s)) subtracted in the new window "
                                     f"“{window.widget().dataset.name}”", 8000)
        return window

    def open_with_step(self, widget: ImageWindow, step, suffix: str) -> QtWidgets.QMdiSubWindow:
        """A new window: ``widget``'s image with its processing and ``step`` after it, the same channel
        and colours, named "… (``suffix``)" (Local plane, Flatten ▸ Create window).  Raises ValueError,
        before opening anything, for an impossible step."""
        apply_history(widget.processed_data(), [step])
        history = [dict(s) if isinstance(s, dict) else s for s in widget.history]
        dataset = dataclasses.replace(widget.dataset, name=f"{widget.dataset.name} ({suffix})")
        processing = [*history, dict(step) if isinstance(step, dict) else step]
        if isinstance(widget, GridWindow):  # a grid: the same display, the step on every map (their own contrast)
            state = copy.deepcopy(widget.view_state())
            state.pop("expanded", None)
            state["map"].pop("levels", None)
            state["map_processing"] = processing
        elif isinstance(widget, LineWindow):  # a line: the same display, the step on its map (its own colour range)
            state = copy.deepcopy(widget.view_state())
            state["map"].pop("levels", None)
            state["map_processing"] = processing
        else:
            state = {"channel": widget.combo_channel.currentIndex(), "colormap": widget.colormap_name,
                     "palette": colormaps.colormap_state(widget.colormap_name), "processing": processing,
                     "reverse": widget.reversed_colours}
            if widget.lockin is not None:  # (the same dataset: its lock-in calibration too)
                state["lockin"] = widget.lockin.state()
        source = next((w for w in self.data_windows() if w.widget() is widget), None)
        size = (source.width(), source.height()) if source is not None else None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            return self.open_window_with_state(dataset, state, size=size)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def flatten_dialog(self) -> None:
        """Image tool bar ▸ Flatten: the Flatten filter window (Simple Flatten, Flatten plus); OK applies it to
        the window, Create window opens the result in a new one.  (The data browser's Flatten option
        applies Simple Flatten with a parabola per scan line at once.)  A grid: every map flattened."""
        widget = self._map_window()
        if widget is None:
            return
        settings = self.settings
        dialog = FlattenDialog(widget.processed_data(), widget.colormap_name, widget.reversed_colours, self,
                               tab=settings.value("image/flatten_tab", 0, type=int),
                               subtract=settings.value("image/flatten_subtract", "offset"),
                               direction=settings.value("image/flatten_direction", "rows"),
                               plus_subtract=settings.value("image/flatten_plus_subtract", "offset"),
                               robust=widget.map_plot().robust,  # (a grid's map: without its spikes; Flatten plus: 60 %)
                               trim=settings.value("image/flatten_trim", FLATTEN_TRIM, type=float))
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            step, new_window = dialog.step(), dialog.create_window
            for key, value in dialog.choices().items():
                settings.setValue(f"image/flatten_{key}", value)
        finally:
            dialog.deleteLater()
        try:
            if new_window:
                window = self.open_with_step(widget, step, "flattened")
                self.statusBar().showMessage(f"Flattened image opened in “{window.widget().dataset.name}”", 6000)
                return
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                widget.apply_step(step)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, "Flatten", str(exc))
            return
        self._update_process_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)

    def equalize_dialog(self) -> None:
        """Image tool bar ▸ Equalize: the Equalize window (default equalize, or a range of heights chosen on
        the height distribution chart); OK applies it to the window, Create window opens a new one.
        (The data browser's Equalize option applies the default equalize at once.)  A grid: every map."""
        widget = self._map_window()
        if widget is None:
            return
        dialog = EqualizeDialog(widget.processed_data(), widget.colormap_name, widget.reversed_colours,
                                widget.displayed_quantity()[1], widget.z_offset(), self,
                                robust=widget.map_plot().robust)  # (a grid's map: without its spikes)
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            step, new_window = dialog.step(), dialog.create_window
        finally:
            dialog.deleteLater()
        if new_window:
            window = self.open_with_step(widget, step, "equalized")
            self.statusBar().showMessage(f"Equalized image opened in “{window.widget().dataset.name}”", 6000)
            return
        widget.apply_step(step)
        self._update_process_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)

    def derivative_advanced_dialog(self) -> None:
        """Image tool bar ▸ Derivative advanced: the derivative with a chosen interval, model and direction (a line or
        gate map: along its axis as shown — the place along the line or the gate, or the bias; a grid or a QPI stack:
        every map)."""
        widget = self._map_window()
        if widget is None:
            return
        directions = None
        if isinstance(widget, LineWindow):  # (the quantities along X and Y of the map; a gate map too)
            (_, x_name, _), (_, y_name, _) = widget.map_axes()
            directions = {"x": f"X: {x_name}", "y": f"Y: {y_name}"}
        settings = self.settings
        dialog = DerivativeAdvancedDialog(settings.value("image/derivative_interval", "auto"),
                                          settings.value("image/derivative_percent", 7.0, type=float),
                                          settings.value("image/derivative_points", 36, type=int),
                                          settings.value("image/derivative_model", "linear"),
                                          settings.value("image/derivative_direction", "x"), self,
                                          directions=directions)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            step = dialog.step()
            for key, value in (("interval", dialog.interval()), ("percent", dialog.spin_percent.value()),
                               ("points", dialog.spin_points.value()), ("model", dialog.model()),
                               ("direction", dialog.direction())):
                settings.setValue(f"image/derivative_{key}", value)
        finally:
            dialog.deleteLater()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            widget.apply_step(step)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self, "Derivative advanced", str(exc))
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        self._update_process_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)

    def undo_process(self) -> None:
        """Undo the last step: image processing of an image, curve processing of spectra (a grid: of its maps or
        of its spectra, the last one applied); a data book: its last change."""
        book = self.active_book()
        if book is not None:
            book.undo()
            return
        widget = self.active_data_window()
        if isinstance(widget, (GridWindow, LineWindow)):
            if not widget.undo_last():
                return
        elif isinstance(widget, ImageWindow) and widget.history:
            widget.undo_step()
        elif widget is not None and widget.curve_steps:
            widget.undo_curve_step()
        else:
            return
        self._update_process_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text() or 'none'}", 6000)

    def restore_original_data(self) -> None:
        widget = self.active_data_window()
        if isinstance(widget, ImageWindow):
            widget.set_history([])
        elif widget is not None and widget.supports_curve_steps:
            widget.set_curve_steps([])
            if isinstance(widget, (GridWindow, LineWindow)):  # (and the processing of its maps)
                widget.set_history([])
        else:
            return
        self._update_process_actions()
        self.statusBar().showMessage("Original data restored", 6000)

    # ----------------------------------------------------------------- curves
    def active_curve_graph(self):
        """The graph of curves clicked last in the active window (None if it is a map)."""
        widget = self.active_data_window()
        plot = widget.active_plot() if widget is not None else None
        return None if plot is None or isinstance(plot, ImagePlot) else plot

    def curve_drawing_dialog(self, side: str = "", legend_curve: int | None = None, curve: int | None = None) -> None:
        """Curve tool bar ▸ Curve drawn settings: the look of the active graph of curves, which shows each change at
        once (Cancel: the look before).  ``side``: open on the Scale & axis tab at that axis ("bottom", "left"... —
        double-clicked on the graph); ``legend_curve``: at the legend (double-clicked), the name of that curve edited
        (-1: none); ``curve``: on the Curves tab at that curve (double-clicked on the graph)."""
        plot = self.active_curve_graph()
        if plot is None:
            self.statusBar().showMessage("Click a graph of curves first", 4000)
            return
        before = getattr(plot, "curve_style", None)
        applied = []
        default = default_style(plot)
        shown = (before or default).copy()
        shown.grid_lines.x, shown.grid_lines.y = grid_state(plot)  # (also turned on / off by the graph's button)
        dialog = CurveDrawSettingsDialog(shown, curve_names(plot), view_ranges(plot),
                                         apply=lambda style: (apply_style(plot, style), applied.append(True)),
                                         parent=self, default=default, units=axis_units(plot),
                                         graph_size=graph_size_cm(plot), titles=axis_titles(plot),
                                         curve_units=curve_units(plot), shown_units=axis_shown_units(plot),
                                         box_size=box_size_cm(plot), palette=graph_colours.of(plot))
        dialog.show_axis(side)
        if legend_curve is not None:
            dialog.show_legend(legend_curve)
        if curve is not None:
            dialog.show_curve(curve)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            style = dialog.settings()
            targets = [p for w in self.data_windows() for p in w.widget().curve_plots()] if dialog.to_all else [plot]
            for target in targets:
                own = getattr(target, "curve_style", None)
                given = style if target is plot else dataclasses.replace(  # (texts and arrows: their graph's own)
                    style, annotations=list(own.annotations) if own else [])
                apply_style(target, given)
            self.statusBar().showMessage(f"Curve drawn settings given to {len(targets)} graph(s)", 5000)
        elif applied:  # Cancel after changes shown: back to the look before (its grid lines too, the button's)
            restored = (before or default).copy()
            restored.grid_lines.x, restored.grid_lines.y = shown.grid_lines.x, shown.grid_lines.y
            apply_style(plot, restored)
            if before is None:
                plot.curve_style = None
        dialog.deleteLater()

    def copy_curve_style(self) -> CopiedLook | None:
        """Curve drawn settings ▸ Copy Drawn Settings: the whole look of the active graph of curves (as its settings
        show it: also the window's own look and its grid lines), to paste on another graph."""
        plot = self.active_curve_graph()
        if plot is None:
            self.statusBar().showMessage("Click a graph of curves first", 4000)
            return None
        self._copied_curve_style = copied_look(plot)
        self._update_curve_actions()
        self.statusBar().showMessage("Drawn settings copied: click another graph, then Paste Drawn Settings", 6000)
        return self._copied_curve_style

    def paste_curve_style(self) -> bool:
        """Curve drawn settings ▸ Paste Drawn Settings: the active graph of curves drawn with the settings copied —
        colours and lines (curve by curve, in drawing order), fonts and sizes, axis titles, legend, grid, panel label,
        texts and arrows, graph size; the range, unit and offsets along an axis only if its unit is the same
        (:func:`pasted_style`); its curves stay its own.  False: nothing pasted."""
        plot = self.active_curve_graph()
        if plot is None or self._copied_curve_style is None:
            self.statusBar().showMessage("Copy the drawn settings of a graph, then click another graph", 5000)
            return False
        look = self._copied_curve_style
        apply_style(plot, pasted_style(look, plot))
        units = axis_base_units(plot)
        kept = [name for name, d in (("X", "x"), ("Y", "y")) if look.units.get(d, "") != units[d]]
        self.statusBar().showMessage(
            f"Drawn settings pasted ({' and '.join(kept)}: another unit, the graph's own range and offsets kept)"
            if kept else "Drawn settings pasted", 6000)
        return True

    def copy_image_design(self) -> dict | None:
        """Image drawn settings ▸ Copy Image Design: the design of the active map — its Image drawn settings (axes,
        titles, fonts, colours, texts written on it, image size), its colour bar (look, shown or not), its scale bar's
        look and its palette —, to paste on another map."""
        widget, plot = self.active_data_window(), self.active_map()
        if widget is None or plot is None or plot.data is None:
            self.statusBar().showMessage("Select an image or a map first", 4000)
            return None
        self._copied_image_design = {
            "draw_style": plot.draw_style(), "colorbar_style": plot.colorbar_style(),
            "colorbar": plot.colorbar_visible(), "scale_bar": plot.scale_bar.copy() if plot.scale_bar else None,
            "colormap": widget.colormap_name, "palette": colormaps.colormap_state(widget.colormap_name),
            "reverse": widget.reversed_colours}
        self._update_process_actions()
        self.statusBar().showMessage("Image design copied: select another map, then Paste Image Design", 6000)
        return self._copied_image_design

    def paste_image_design(self) -> bool:
        """Image drawn settings ▸ Paste Image Design: the active map with the design copied (its log10 scales only
        where its values allow them, its scale bar if it has one); its data, contrast and zoom stay its own.  False:
        nothing pasted."""
        widget, plot = self.active_data_window(), self.active_map()
        design = self._copied_image_design
        if widget is None or plot is None or plot.data is None or design is None:
            self.statusBar().showMessage("Copy the design of a map, then select another map", 5000)
            return False
        if isinstance(widget, ImageWindow) and widget.view_mode == "3d":
            widget.set_view_mode("2d")
        plot.set_draw_style(design["draw_style"].copy())
        plot.set_colorbar_style(dataclasses.replace(design["colorbar_style"]))
        plot.set_colorbar_visible(design["colorbar"])
        if design["scale_bar"] is not None and plot.scale_bar is not None:
            self._set_scale_bar(plot, design["scale_bar"].copy())
        widget.set_colormap(colormaps.restore_colormap(design["colormap"], design["palette"]))
        widget.set_colours_reversed(design["reverse"])
        self._update_process_actions()
        self.statusBar().showMessage("Image design pasted", 4000)
        return True

    def toggle_zoom(self) -> None:
        """Curve tool bar ▸ Zoom: the next rectangle drawn on the graph opens in a new window."""
        if self._zoom is not None:
            self._stop_zoom()
            self.statusBar().showMessage("Zoom cancelled", 3000)
            return
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if graph is None:
            self.act_zoom.setChecked(False)
            self.statusBar().showMessage("Click a graph of curves first", 4000)
            return
        self._start_curve_zoom(widget, graph, None)
        self.statusBar().showMessage("Zoom: drag a rectangle over the graph with the mouse "
                                     "(click Zoom again to cancel)", 10000)

    def multiple_curve_zoom(self) -> None:
        """Curve tool bar ▸ Zoom ▸ Multiple zoom: choose windows of curves (the active one chosen, against the same X
        unit), then drag a rectangle over the active graph: the same area of every chosen window opens in a new
        window, as Multiple zoom of the image tool bar does for images."""
        if self._zoom is not None:
            multiple = self._zoom[3] is not None
            self._stop_zoom()
            if multiple:
                self.statusBar().showMessage("Multiple zoom cancelled", 3000)
                return
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if graph is None:
            self.act_multiple_zoom.setChecked(False)
            self.statusBar().showMessage("Multiple zoom: click a graph of curves first", 4000)
            return
        x_unit = widget.x_quantity(graph)[1]
        windows = [w for w in self.spectrum_windows() if w is widget or w.x_quantity(w.plot)[1] == x_unit]
        if not any(w is not widget for w in windows):
            self.act_multiple_zoom.setChecked(False)
            QtWidgets.QMessageBox.information(self, "Multiple zoom", "Open another window of curves against the same "
                                                                     "X to zoom together (Zoom: this graph alone).")
            return
        own = widget in windows
        dialog = CurveSelectionDialog(windows, self, minimum=1, title="Curve Selection", action="zoom together",
                                      selected=[widget] if own else [],
                                      hint="Click the windows of curves to zoom together (the active one, chosen, is "
                                           "where the area is drawn); click again to leave one out.")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                self.act_multiple_zoom.setChecked(False)
                return
            chosen = dialog.selected_windows()
        finally:
            dialog.deleteLater()
        others = [w for w in chosen if w is not widget]
        frame = widget.parentWidget()
        if isinstance(frame, QtWidgets.QMdiSubWindow):
            self.mdi.setActiveSubWindow(frame)
        self._start_curve_zoom(widget, graph, others)
        together = f" (and the same area of {len(others)} other window{'s' if len(others) > 1 else ''})" if others \
            else ""
        self.statusBar().showMessage(f"Multiple zoom: drag a rectangle over the graph with the mouse{together} "
                                     "(click Multiple zoom again to cancel)", 15000)

    def _start_curve_zoom(self, widget, graph, others: list | None) -> None:
        """Zoom (``others`` None) or Multiple zoom: the next rectangle drawn on ``graph`` opens in a new window (and
        the same area of each of ``others``)."""
        box = graph.getPlotItem().vb
        multiple = others is not None
        self._zoom = (widget, graph, box.state["mouseMode"], list(others) if multiple else None)
        box.setMouseMode(pg.ViewBox.RectMode)
        box.showAxRect = lambda rect, **_kwargs: self._zoom_selected(rect)  # instead of zooming this graph
        graph.viewport().setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self.act_zoom.setChecked(not multiple)
        self.act_multiple_zoom.setChecked(multiple)

    def _stop_zoom(self) -> None:
        if self._zoom is None:
            return
        _widget, graph, mode, _others = self._zoom
        self._zoom = None
        try:
            box = graph.getPlotItem().vb
            box.__dict__.pop("showAxRect", None)
            box.setMouseMode(mode)
            graph.viewport().unsetCursor()
        except RuntimeError:  # the window was closed
            pass
        self.act_zoom.setChecked(False)
        self.act_multiple_zoom.setChecked(False)

    def _zoom_selected(self, rect: QtCore.QRectF) -> QtWidgets.QMdiSubWindow | None:
        """The rectangle drawn in zoom mode: its curves open in a new window, framed like the rectangle — with
        Multiple zoom, also the same area of each other window chosen (its Y range the same when its values are in
        the same unit, else fitted to its curves).  Returns the window of the graph drawn on."""
        if self._zoom is None:
            return None
        widget, graph, _mode, others = self._zoom
        self._stop_zoom()
        rect = rect.normalized()
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        ctrl = graph.getPlotItem().ctrl
        log_x, log_y = ctrl.logXCheck.isChecked(), ctrl.logYCheck.isChecked()
        x_data = tuple(10 ** v for v in (rect.left(), rect.right())) if log_x else (rect.left(), rect.right())
        y_data = tuple(10 ** v for v in (rect.top(), rect.bottom())) if log_y else (rect.top(), rect.bottom())
        y_unit = graph.getPlotItem().getAxis("left").labelUnits or ""
        try:
            window = self._open_zoomed(widget, graph, x_data, y_data)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Zoom", str(exc))
            return None
        opened, skipped = [window], []
        for other in others or []:
            try:
                same = (other.plot.getPlotItem().getAxis("left").labelUnits or "") == y_unit
                opened.append(self._open_zoomed(other, other.plot, x_data, y_data if same else None))
            except (ValueError, RuntimeError):  # (no point in the area; the window was closed)
                skipped.append(other)
        names = ", ".join(f"“{w.widget().dataset.name}”" for w in opened)
        text = f"Zoomed area opened in {names}"
        if skipped:
            text += f" ({len(skipped)} window{'s' if len(skipped) > 1 else ''} without a point in the area)"
        self.statusBar().showMessage(text, 8000)
        return window

    def _open_zoomed(self, widget, graph, x_data: tuple[float, float],
                     y_data: tuple[float, float] | None) -> QtWidgets.QMdiSubWindow:
        """The curves of ``graph`` between the X values ``x_data`` in a new window, in the graph's look and axes, framed
        on ``x_data`` and ``y_data`` (None: Y fitted to the curves).  ValueError when no point lies in the area."""
        dataset = zoomed_curves(widget, graph, x_data)
        window = self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)})
        new_graph = window.widget().plot
        style = getattr(graph, "curve_style", None)
        if style is not None:  # the same look, with the zoomed range
            style = style.copy()
            for scale in style.scale.values():
                scale.mode = "auto"
            apply_style(new_graph, style)
        ctrl = graph.getPlotItem().ctrl
        log_x, log_y = ctrl.logXCheck.isChecked(), ctrl.logYCheck.isChecked()
        if log_x or log_y:
            new_graph.getPlotItem().setLogMode(x=log_x, y=log_y)

        def on_axis(values: tuple[float, float], log: bool) -> tuple[float, float]:
            return tuple(math.log10(v) for v in values) if log and min(values) > 0 else values

        box = new_graph.getPlotItem().vb
        if y_data is None:
            box.setXRange(*on_axis(x_data, log_x), padding=0)
        else:
            box.setRange(xRange=on_axis(x_data, log_x), yRange=on_axis(y_data, log_y), padding=0)
        return window

    def toggle_measure(self) -> None:
        """Curve tool bar ▸ Measure two points (on / off for the active window; instead of Measure)."""
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if widget is not None and isinstance(widget.measurement, CurveMeasurement):
            widget.measurement.remove()
        elif graph is not None:
            if widget.measurement is not None:
                widget.measurement.remove()
            CurveMeasurement(widget, graph)
        else:
            self.statusBar().showMessage("Click a graph of curves first", 4000)
        self._update_curve_actions()

    def toggle_point_measure(self) -> None:
        """Curve tool bar ▸ Measure (on / off for the active window; instead of Measure two points): the data point
        under the mouse, in every graph of curves of the window."""
        widget = self.active_data_window()
        if widget is not None and isinstance(widget.measurement, CurvePointer):
            widget.measurement.remove()
        elif widget is not None and widget.curve_plots():
            if widget.measurement is not None:
                widget.measurement.remove()
            CurvePointer(widget)
            self.statusBar().showMessage("Measure: move the mouse over a graph — its nearest data point is shown; a "
                                         "click fixes it (Measure again to stop)", 8000)
        else:
            self.statusBar().showMessage("Select a window with a graph of curves first", 4000)
        self._update_curve_actions()

    def fourier_dialog(self) -> None:
        """Curve tool bar ▸ 1D Fourier transform of the active graph's curve."""
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if graph is None:
            self.statusBar().showMessage("Click a graph of curves first", 4000)
            return
        try:
            dialog = FourierDialog(widget, graph, self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "1D Fourier transform", str(exc))
            return
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted and dialog.create_window:
            dataset = dialog.dataset()
            self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)})
            self.statusBar().showMessage(f"Opened the Fourier transform “{dataset.name}”", 6000)
        dialog.deleteLater()

    def find_peaks_dialog(self) -> None:
        """Curve tool bar ▸ Find peaks: the most prominent peaks (or dips) of a curve of the active graph
        (:class:`.curve_tools.FindPeaksDialog`; its settings remembered)."""
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if graph is None:
            self.statusBar().showMessage("Find peaks: click a graph of curves first", 4000)
            return
        try:
            dialog = FindPeaksDialog(widget, graph, self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Find peaks", str(exc))
            return
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def statistics_dialog(self) -> None:
        """Curve tool bar ▸ Statistics of a curve of the active graph (:class:`.curve_tools.StatisticsDialog`; its
        settings remembered)."""
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if graph is None:
            self.statusBar().showMessage("Statistics: click a graph of curves first", 4000)
            return
        try:
            dialog = StatisticsDialog(widget, graph, self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Statistics", str(exc))
            return
        dialog.open_dataset.connect(self._open_from_fft)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def graph_align_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Curve tool bar ▸ Graph align: the curves of the active graph shifted along X onto a reference curve, in a new
        window (:class:`.curve_tools.GraphAlignDialog`)."""
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if graph is None:
            self.statusBar().showMessage("Graph align: click a graph of curves first", 4000)
            return None
        try:
            dialog = GraphAlignDialog(widget, graph, self, store=self.settings)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Graph align", str(exc))
            return None
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            dataset = dialog.dataset()
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Graph align", str(exc))
            return None
        finally:
            dialog.deleteLater()
        window = self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)})
        self.statusBar().showMessage(f"Graph align: {len(dataset.channels)} curves aligned in “{dataset.name}”", 6000)
        return window

    def _recalibration(self, curves: list, x_quantity: tuple[str, str], title: str):
        """Show the Recalibrate window for these curves; (x, y) recalibrations, or None if cancelled."""
        if units_differ(curve[3] for curve in curves):
            # one Destination unit for all: curves of different quantities would be mislabelled
            QtWidgets.QMessageBox.information(
                self, title, "The curves have different units ("
                + ", ".join(sorted({curve[3] or "no unit" for curve in curves}))
                + ").\nShow only curves of one unit (tick the channels), then recalibrate.")
            return None
        x_low, x_high = curves_range(curves, 1)
        y_low, y_high = curves_range(curves, 2)
        y_name = curves[0][0] if len({c[0] for c in curves}) == 1 else "values"
        dialog = RecalibrateDialog((x_quantity[0], x_quantity[1], x_low, x_high),
                                   (y_name, curves[0][3], y_low, y_high), self, title)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            return dialog.recalibrations()
        finally:
            dialog.deleteLater()

    def recalibrate_dialog(self) -> None:
        """Curve tool bar ▸ Recalibrate a curve: new X / Y values of the active graph's curves, in a new window."""
        widget, graph = self.active_data_window(), self.active_curve_graph()
        curves = widget.plotted_curves(graph) if graph is not None else []
        if not curves:
            self.statusBar().showMessage("Click a graph of curves first", 4000)
            return
        x_quantity = widget.x_quantity(graph)
        result = self._recalibration(curves, x_quantity, "Recalibrate")
        if result is None:
            return
        dataset = recalibrated_curves(widget.dataset.name, widget.dataset.source_path, curves, x_quantity, *result)
        self._curve_axis_units(self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)}),
                               *result)
        self.statusBar().showMessage(f"Recalibrated curves opened in “{dataset.name}”", 6000)

    @staticmethod
    def _curve_axis_units(window: QtWidgets.QMdiSubWindow | None, x_cal, y_cal) -> QtWidgets.QMdiSubWindow | None:
        """Curves recalibrated into another unit (e.g. pS → nS): the axes of the new window write their numbers in it
        (the values are kept in SI; else each axis would choose its prefix again — pS), as the colour bar of images
        (:meth:`_colour_bar_unit`)."""
        widget = window.widget() if window is not None else None
        plot = getattr(widget, "plot", None)
        for side, cal in (("bottom", x_cal), ("left", y_cal)):
            if plot is not None and cal.display_unit():
                MainWindow._axis_unit(plot, side, cal.display_unit())
        return window

    def multiple_recalibrate_dialog(self) -> None:
        """Curve tool bar ▸ Multiple recalibrate: choose windows of curves, recalibrate them all the same way."""
        windows = self.spectrum_windows()
        if not windows:
            QtWidgets.QMessageBox.information(self, "Multiple recalibrate", "Open a window of curves first.")
            return
        selection = CurveSelectionDialog(windows, self, minimum=1, title="Multiple recalibrate",
                                         action="recalibrate together")
        try:
            if selection.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            chosen = selection.selected_windows()
        finally:
            selection.deleteLater()
        curves = [curve for window in chosen for curve in window.plotted_curves(window.plot)]
        if not curves:
            QtWidgets.QMessageBox.information(self, "Multiple recalibrate", "The chosen windows show no curve.")
            return
        x_units = {window.x_quantity(window.plot)[1] for window in chosen}
        if units_differ(x_units):
            QtWidgets.QMessageBox.information(
                self, "Multiple recalibrate", "The chosen windows have different X units ("
                + ", ".join(sorted(unit or "no unit" for unit in x_units)) + ").\nChoose windows of one X unit.")
            return
        result = self._recalibration(curves, chosen[0].x_quantity(chosen[0].plot),
                                     f"Recalibrate {len(chosen)} window(s)")
        if result is None:
            return
        for window in chosen:
            window_curves = window.plotted_curves(window.plot)
            if window_curves:
                dataset = recalibrated_curves(window.dataset.name, window.dataset.source_path, window_curves,
                                              window.x_quantity(window.plot), *result)
                self._curve_axis_units(self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)}),
                                       *result)
        self.statusBar().showMessage(f"Recalibrated {len(chosen)} window(s): one new window each", 6000)

    def spectrum_windows(self) -> list[SpectrumWindow]:
        """The windows of curves (spectra) in the workspace, in the order they were opened."""
        return [w.widget() for w in self.data_windows() if isinstance(w.widget(), SpectrumWindow)]

    def curve_derivative(self) -> None:
        """Curve tool bar ▸ Derivative: the conventional numerical derivative of the active window's curves."""
        self.apply_curve_step({"step": "derivative", "interval": "auto"})

    def curve_derivative_settings(self) -> None:
        """Curve tool bar ▸ Curve derivative settings: the derivative over a chosen interval."""
        widget = self.active_data_window()
        if widget is None or not widget.supports_curve_steps:
            self.statusBar().showMessage("Select a window with curves first", 4000)
            return
        settings = self.settings
        dialog = CurveDerivativeDialog(settings.value("curves/derivative_interval", "auto"),
                                       settings.value("curves/derivative_percent", 7.0, type=float),
                                       settings.value("curves/derivative_points", 50, type=int), self)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        settings.setValue("curves/derivative_interval", dialog.interval())
        settings.setValue("curves/derivative_percent", dialog.spin_percent.value())
        settings.setValue("curves/derivative_points", dialog.spin_points.value())
        self.apply_curve_step(dialog.step())

    def curve_smooth_settings(self) -> QtWidgets.QDialog | None:
        """Curve tool bar ▸ Curve smooth settings (user's wish): smooth the curves by a moving average, a Gaussian of σ
        points or Savitzky–Golay, chosen with a preview on a curve of the window (the last choice kept)."""
        widget = self.active_data_window()
        if widget is None or not widget.supports_curve_steps:
            self.statusBar().showMessage("Select a window with curves first", 4000)
            return None
        curve = None
        plot = widget.active_plot() if hasattr(widget, "active_plot") else None
        if isinstance(plot, pg.PlotWidget) and hasattr(widget, "plotted_curves"):
            drawn = [c for c in widget.plotted_curves(plot) if np.isfinite(c[2]).sum() > 1]
            curve = (drawn[0][1], drawn[0][2]) if drawn else None
        try:
            last = json.loads(self.settings.value("curves/smooth", "{}", type=str))
        except ValueError:
            last = {}
        dialog = CurveSmoothDialog(last if isinstance(last, dict) else {}, curve, self)
        self._last_smooth_dialog = dialog  # (for the tests)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            step = dialog.step()
        finally:
            dialog.deleteLater()
        self.settings.setValue("curves/smooth", json.dumps(step))
        self.apply_curve_step(step)
        return dialog

    def apply_curve_step(self, step: dict) -> bool:
        """Apply a curve processing step to the active window (spectrum, grid or line)."""
        widget = self.active_data_window()
        if widget is None or not widget.supports_curve_steps:
            self.statusBar().showMessage("Select a window with curves first", 4000)
            return False
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            widget.apply_curve_step(step)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self, "Curve processing", str(exc))
            return False
        QtWidgets.QApplication.restoreOverrideCursor()
        self._update_process_actions()
        self._update_curve_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)
        return True

    def merge_curves_dialog(self) -> None:
        """Curve tool bar ▸ Merge curves: choose curve windows, then plot their curves in a new window."""
        windows = self.spectrum_windows()
        if len(windows) < 2:
            QtWidgets.QMessageBox.information(self, "Merge curves", "Open at least two windows of curves first.")
            return
        dialog = CurveSelectionDialog(windows, self)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        self.open_merged_curves(dialog.selected_windows())

    def open_merged_curves(self, windows: list[SpectrumWindow]) -> QtWidgets.QMdiSubWindow | None:
        try:
            merged = merge_curves(windows)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, "Merge curves", str(exc))
            return None
        window = self.open_window_with_state(merged, {"shown": [True] * len(merged.channels)})
        self.statusBar().showMessage(f"Merged {len(merged.channels)} curves of {len(windows)} windows", 6000)
        return window

    def subtract_curve_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Curve tool bar ▸ Subtract curve: a curve of the active window minus a reference curve (of it or of another
        window of curves) in a new window (:class:`.curve_tools.SubtractCurveDialog`)."""
        widget = self._active_spectrum_window("Subtract curve")
        if widget is None:
            return None
        dialog = SubtractCurveDialog(widget, self.spectrum_windows(), self)
        try:
            if len(dialog.references) < 2:
                QtWidgets.QMessageBox.information(self, "Subtract curve", "Plot a second curve (in this window or in "
                                                                          "another window of curves) to subtract")
                return None
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            try:
                dataset = dialog.result()
            except ValueError as exc:
                QtWidgets.QMessageBox.information(self, "Subtract curve", str(exc))
                return None
        finally:
            dialog.deleteLater()
        window = self.open_window_with_state(dataset, {"shown": [True, False, False]})
        self.statusBar().showMessage(f"Subtract curve: “{dataset.channels[0].name}” in “{dataset.name}”", 6000)
        return window

    def toggle_show_average(self) -> None:
        """Curve tool bar ▸ Show average: the mean of the curves plotted in the active window."""
        widget = self.active_data_window()
        if isinstance(widget, SpectrumWindow):
            if widget.show_average:
                widget.set_show_average(False)
            elif widget.can_average():
                widget.set_show_average(True)
            else:
                self.statusBar().showMessage("Show average needs at least two curves in the same unit", 5000)
        self._update_curve_actions()

    def _active_spectrum_window(self, tool: str) -> SpectrumWindow | None:
        """The active window if it is a window of curves (else a message in the status bar)."""
        widget = self.active_data_window()
        if isinstance(widget, SpectrumWindow):
            return widget
        self.statusBar().showMessage(f"{tool}: select a window of curves first", 5000)
        return None

    def redimension_dialog(self) -> None:
        """Curve tool bar ▸ Redimension: a new number of points for the curves of the active window."""
        widget = self._active_spectrum_window("Redimension")
        curves = widget.plotted_curves(widget.plot, with_average=False) if widget is not None else []
        if widget is None or not curves:
            return
        counts = [len(x) for _, x, _, _ in curves]
        dialog = RedimensionDialog(counts, self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            if set(counts) == {dialog.points()}:
                self.statusBar().showMessage(f"The curves already have {dialog.points()} points", 5000)
                return
            self.apply_curve_step(dialog.step())
        finally:
            dialog.deleteLater()

    def open_average_line(self) -> QtWidgets.QMdiSubWindow | None:
        """Curve tool bar ▸ Average line: the average of the plotted curves in a new window (thick, black)."""
        widget = self._active_spectrum_window("Average line")
        if widget is None:
            return None
        try:
            dataset = average_line(widget)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Average line", str(exc))
            return None
        window = self._open_average(dataset)
        self.statusBar().showMessage(f"Average of {dataset.info['Curves averaged']} curves opened in "
                                     f"“{dataset.name}”", 6000)
        return window

    def open_average_spectrum(self) -> QtWidgets.QMdiSubWindow | None:
        """Image / Curve tool bar ▸ Average spectrum: the average of every spectrum of the active grid or line
        spectroscopy (the signal as displayed) in a new window (thick, black)."""
        widget = self.active_data_window()
        if not isinstance(widget, (GridWindow, LineWindow)):
            self.statusBar().showMessage("Select a grid or line spectroscopy window first", 4000)
            return None
        try:
            dataset = average_spectrum(widget)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Average spectrum", str(exc))
            return None
        window = self._open_average(dataset)
        self.statusBar().showMessage(f"Average of {dataset.info['Spectra averaged']} spectra opened in "
                                     f"“{dataset.name}”", 6000)
        return window

    def _open_average(self, dataset) -> QtWidgets.QMdiSubWindow:
        """An averaged curve (Average line, Average spectrum) in a new window, drawn thick and black — with error bars
        of ± its standard deviation (user's wish: the spread of the curves averaged).  The standard deviation and the
        standard error are curves of the window too, hidden (a click on their name in the legend shows them; Curve
        drawn settings ▸ error bars from the standard error instead)."""
        window = self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)})
        plot = window.widget().plot
        style = default_style(plot)
        style.lines = {0: LineStyle(colour=(0, 0, 0), width=SpectrumWindow.AVERAGE_PEN.widthF())}
        if len(dataset.channels) >= 3:
            style.lines[0] = LineStyle(colour=(0, 0, 0), width=SpectrumWindow.AVERAGE_PEN.widthF(), errors="curve",
                                       error_curve=1)
            style.lines[1] = LineStyle(colour=(90, 90, 90), show=False)
            style.lines[2] = LineStyle(colour=(150, 150, 150), show=False)
        apply_style(plot, style)
        return window

    def extract_line_dialog(self) -> None:
        """Curve tool bar ▸ Extract line: choose one line (or all lines) of the graph; each opens alone."""
        widget = self._active_spectrum_window("Extract line")
        if widget is None:
            return
        try:
            dialog = ExtractLineDialog(widget, lambda lines: self.open_extracted_lines(widget, lines), self)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Extract line", str(exc))
            return
        dialog.exec()
        dialog.deleteLater()

    def open_extracted_lines(self, widget: SpectrumWindow, lines: list) -> list[QtWidgets.QMdiSubWindow]:
        """New windows with one line each of ``widget``'s graph; ``lines``: [(curve index, its pen)].
        Each line keeps its look (pen; the graph's drawn settings)."""
        source_style = getattr(widget.plot, "curve_style", None)
        windows = []
        for index, pen in lines:
            window = self.open_window_with_state(extracted_line(widget, index), {"shown": [True]})
            plot = window.widget().plot
            style = source_style.copy() if source_style is not None else default_style(plot)
            style.lines = {0: line_style_from_pen(pen)}
            apply_style(plot, style)
            windows.append(window)
        self.statusBar().showMessage(f"Extracted {len(windows)} line(s) of “{widget.dataset.name}”", 6000)
        return windows

    def open_curve_to_image(self) -> QtWidgets.QMdiSubWindow | None:
        """Curve tool bar ▸ Curve to image: the plotted curves as the rows of a new image window."""
        widget = self._active_spectrum_window("Curve to image")
        if widget is None:
            return None
        try:
            dataset = curves_to_image(widget)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Curve to image", str(exc))
            return None
        window = self.add_data_window(dataset)
        rows, cols = dataset.shape
        self.statusBar().showMessage(f"{rows} curves of {cols} points opened as the image “{dataset.name}”", 6000)
        return window

    def toggle_reversed_colours(self) -> None:
        widget = self.active_data_window()
        if widget is not None and widget.map_plot() is not None:
            widget.set_colours_reversed(not widget.reversed_colours)
            self._update_process_actions()

    def _build_toolbar(self) -> None:
        toolbar = QtWidgets.QToolBar("Main", self)
        self.addToolBar(self._qt_tool_bar_area(), toolbar)  # (View ▸ Tool Bar Position: the top at first)
        toolbar.setObjectName("main_toolbar")
        toolbar.setIconSize(QtCore.QSize(18, 18))
        self.main_toolbar = toolbar
        # Its tools in groups, as the Image and Curve tool bars (arranged in View ▸ Customize Tool Bars, user's wish):
        # the files ‖ the preview sizes of the data browser.  (Cascade / Tile: in the Window menu.)
        self._main_tool_groups = [[self.act_open, self.act_heuristic, self.act_save_as, self.act_load_session,
                                   self.act_save_session, self.act_browser],
                                  list(self.preview_size_actions.values())]
        self._fill_main_toolbar(self._main_tool_groups)
        self._view_menu.addSeparator()
        self._view_menu.addAction(toolbar.toggleViewAction())
        status_toggle = QtGui.QAction("Status bar", self, checkable=True, checked=True)
        status_toggle.toggled.connect(self.statusBar().setVisible)
        # (the tools on the left or the right: as many columns as the workspace's height, which they change, needs)
        status_toggle.toggled.connect(self._refit_tool_rows_later)
        toolbar.visibilityChanged.connect(self._refit_tool_rows_later)
        self._view_menu.addAction(status_toggle)
        self._build_tool_context_bars()

    # ------------------------------------------------------- context tool bars
    def _build_tool_context_bars(self) -> None:
        """Tool bars that follow the active data window: image tools for an image or the map of a
        grid / line spectroscopy (the part clicked last), curve tools for graphs of curves.

        New processing tools go into the group of their purpose in :attr:`image_toolbar` or
        :attr:`curve_toolbar` (the lists given to :meth:`_fill_toolbar`); enable them in
        :meth:`_update_process_actions` / :meth:`_update_curve_actions`.  The curve tool bar has icon
        buttons (icons drawn in :mod:`.icons`), with the name as tool tip.  What the
        window already offers (Normalise box, the graph's "A" and grid buttons) and Undo /
        Original (Process menu, Ctrl+Z) are not repeated in either tool bar.  The tools are laid out on rows
        (:class:`.tool_rows.ToolRows`, :meth:`_fit_tool_rows`): each row filled, the tools that do not fit in the
        window's width going on in the rows below — the curve tools always, the image tools with View ▸ Full image
        toolbar (else behind the » button) —, as many rows as needed: a tool added later pushes the others down (user's
        wish).
        """
        bar = self._new_tool_bar
        self.image_toolbar = bar("Image tools", "Image:", "Tools for the image or map clicked last")
        # Icon buttons, the tool tip starting with the name
        icons = {"plane": global_plane_icon(), "local_plane": local_plane_icon(), "fit2": global_fit2_icon(),
                 "local_fit2": local_fit2_icon(), POLY_FIT: global_poly_fit_icon(),
                 LOCAL_POLY_FIT: local_poly_fit_icon(), "flatten": flatten_icon(), "remove_lines": remove_lines_icon(),
                 "multiple_remove_lines": remove_lines_icon(multiple=True),
                 "auto_remove_lines": remove_lines_icon(auto=True),
                 "multiple_auto_remove_lines": remove_lines_icon(multiple=True, auto=True), "smooth": image_smooth_icon(),
                 "gaussian_smooth": gaussian_smooth_icon(), "derivative": image_derivative_icon(),
                 "derivative_advanced": image_derivative_advanced_icon(),
                 "matrix_convolution": matrix_convolution_icon(), "equalize": equalize_icon(),
                 "zoom": image_zoom_icon(), "multiple_zoom": multiple_zoom_icon(), "centred_zoom": centred_zoom_icon(),
                 "polygon_zoom": polygon_zoom_icon(),
                 "image_redimension": image_redimension_icon(),
                 "mirror_horizontal": mirror_icon("horizontal"), "mirror_vertical": mirror_icon("vertical"),
                 "rotate_90": rotate_icon("90"), "rotate_-90": rotate_icon("-90"), "rotate_180": rotate_icon("180"),
                 "rotate_angle": rotate_icon("angle"), "image_recalibrate": image_recalibrate_icon(),
                 "multiple_image_recalibrate": image_recalibrate_icon(multiple=True), "profile": profile_icon(),
                 "multiple_profile": multiple_profile_icon(), "extremes": extremes_icon(),
                 "data_readout": data_readout_icon(), "measure_data": measure_data_icon(), "lattice": lattice_icon(),
                 "roughness": roughness_icon(), "flooding": flooding_icon(), "autocorrelation": correlation_icon(),
                 "cross_correlation": correlation_icon(cross=True), "fft2d": fft2d_icon(), "merge": merge_icon(),
                 "intensity_histogram": intensity_histogram_icon(), "symmetrize": symmetrize_icon(),
                 "average_images": average_images_icon(),
                 "image_to_curve": image_to_curve_icon(), "rank_filter": rank_filter_icon(),
                 "remove_scars": remove_scars_icon(), REMOVE_SPOTS: remove_spots_icon(),
                 "mask_editor": mask_icon("editor"), "mask_fill": mask_icon("fill"), "mask_plane": mask_icon("plane"),
                 "mask_fit2": mask_icon("fit2"), "mask_remove": mask_icon("remove"), "grains": grains_icon(),
                 "terraces": terraces_icon(), "curvature": curvature_icon(),
                 **{f"distortion_{kind}": distortion_icon(kind) for kind in DISTORTION_DIALOGS}}
        for key, icon in icons.items():
            self.process_actions[key].setIcon(icon)
        self.act_reverse.setIcon(reverse_icon())  # "-Z"
        for action in [*(self.process_actions[key] for key in icons), self.act_duplicate, self.act_reverse,
                       self.act_palette, self.act_colorbar]:
            action.setToolTip(f"<b>{action.iconText()}</b><br>{action.statusTip().split(' — ')[0]}")
        # Buttons with a drop-down list: the first tool always on the button (user's wish), the others in the list
        p = self.process_actions
        self.plane_button = self._dropdown_button([p[k] for k in ("plane", "local_plane", "fit2", "local_fit2",
                                                                  POLY_FIT, LOCAL_POLY_FIT)])
        self.derivative_button = self._dropdown_button([p["derivative"], p["derivative_advanced"]])
        self.remove_lines_button = self._dropdown_button(self.remove_lines_menu.actions())
        self.zoom_button = self._dropdown_button([p["zoom"], p["multiple_zoom"]])
        # Centred zoom and Polygon zoom (user's wish): a button of their own, right of Zoom, Centred zoom on it
        self.centred_zoom_button = self._dropdown_button([p["centred_zoom"], p["polygon_zoom"]])
        self.mirror_button = self._dropdown_button(self.mirror_menu.actions())
        self.rotate_button = self._dropdown_button(self.rotate_menu.actions())
        self.distortion_button = self._dropdown_button(self.distortion_menu.actions())  # (Drift compensation on it)
        self.recalibrate_button = self._dropdown_button(self.recalibrate_menu.actions())
        self.profile_button = self._dropdown_button([p["profile"], p["multiple_profile"]])
        self.correlation_button = self._dropdown_button(self.correlation_menu.actions())
        self.mask_button = self._dropdown_button([p[k] for k in ("mask_editor", *MASK_USES)])
        self.frame_to_image_button = self._dropdown_button([self.act_frame_to_image, self.act_frames_to_images])
        self.scale_bar_button = self._dropdown_button([self.act_show_scale_bar, self.act_edit_scale_bar])  # (one
        # button, user's wish: Show scale bar at start)
        # Top view / 3D: one button with a drop-down list; it shows the view of the active
        # image, and a click on it switches to the other view.
        self.view_button = QtWidgets.QToolButton()
        self.view_button.setObjectName(VIEW_BUTTON)  # (its name in a tool bar layout: Customize Tool Bars)
        self.view_button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.view_button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.view_button.setIconSize(self._tool_icon_size())
        view_list = QtWidgets.QMenu(self.view_button)
        view_list.addActions([self.act_view_2d, self.act_view_3d])
        self.view_button.setMenu(view_list)
        self.view_button.clicked.connect(self.toggle_view_mode)
        # The tools grouped by purpose (user's wish), as the curve tool bar: display (palette and colour bar |
        # scale bar | 2D / 3D view) ‖ levelling (Equalize beside Flatten) ‖ filters ‖ geometry (Profile beside
        # Zoom, Reverse "-Z" beside Rotate) ‖ measurements and analysis (Remove Lines, then Contour lines, just
        # before 2D FFT) ‖ new
        # windows from the image (Average spectrum: of a grid or line map, also in the curve tool bar) ‖ grid
        # spectroscopy (Select points, Select areas, Expanded mode: grid windows — a map as an image: the Create window
        # button of the map and of each map of the expanded mode, user's wish) ‖ movies
        # (Movie; then for a movie window: Average frames, Remove frames, Frame to image).  Undo / Original:
        # Process menu (Ctrl+Z); the full colour range: Restore Image Z scale in the Z scale control (a click on
        # the colour bar).
        # Image drawn settings: on the button; Copy / Paste Image Design in its list
        self.image_drawing_button = self._dropdown_button([self.act_image_drawing, self.act_copy_image_design,
                                                           self.act_paste_image_design])
        image_groups = [
            [self.act_palette, self.act_colorbar, self.image_drawing_button, self.act_insert_texts,
             self.act_text_generator],
            [self.scale_bar_button],
            [self.view_button, self.act_3d_settings],
            [self.plane_button, p["flatten"], p["equalize"]],
            [p["smooth"], p["gaussian_smooth"], self.derivative_button, p["matrix_convolution"], p["rank_filter"]],
            # (Bias auto offset correction: the curve tool bar's button, for the bias of a line, gate or grid
            # window whose map is active; before Lock-in calibration, as there)
            [self.zoom_button, self.centred_zoom_button, self.profile_button, p["image_redimension"],
             self.mirror_button, self.rotate_button, self.distortion_button, self.act_reverse, self.recalibrate_button,
             self.act_x_offset, self.act_lockin],
            [p["data_readout"], p["measure_data"], p["lattice"], p["extremes"], p["roughness"], p["flooding"],
             p["grains"],
             p["terraces"], p["curvature"], self.correlation_button, self.mask_button, self.remove_lines_button,
             self.act_contours, p["fft2d"]],  # (Contour lines just left of 2D FFT, user's wish)
            [p["merge"], p["average_images"], p["image_to_curve"], self.act_average_spectrum, self.act_duplicate],
            [*self.grid_actions, self.act_localize],
            [self.act_movie, self.act_average_frames, self.act_remove_frames, self.frame_to_image_button]]
        # The tools as actions of their own (a button with a drop-down list: in a QWidgetAction): they can go from one
        # row of the image tools to another (Full image toolbar).
        self._image_tool_groups = [[self._tool_action(item) for item in group] for group in image_groups]
        self._show_view_button("2d")

        self.curve_toolbar = bar("Curve tools", "Curve:", "Tools for the graph of curves clicked last", icons=True)
        # Recalibrate: one button with a drop-down list (as the image's): Recalibrate a curve always on the button
        # (user's wish), Multiple recalibrate in its list.
        self.curve_recalibrate_button = self._dropdown_button([self.act_recalibrate, self.act_multi_recalibrate])
        # Derivative: the same (as the image's): the simple derivative on the button, Curve derivative settings
        self.curve_derivative_button = self._dropdown_button([self.act_curve_derivative, self.act_derivative_settings])
        # Smooth: the same — the 3-point Smooth on the button, Curve smooth settings in its list (user's wish)
        self.curve_smooth_button = self._dropdown_button([self.act_smooth, self.act_smooth_settings])
        # Curve drawn settings: on the button; Copy / Paste Drawn Settings in its list
        self.curve_drawing_button = self._dropdown_button([self.act_curve_drawing, self.act_copy_curve_style,
                                                           self.act_paste_curve_style])
        # Zoom: the same (as the image's): Zoom on the button, Multiple zoom in its list
        self.curve_zoom_button = self._dropdown_button([self.act_zoom, self.act_multiple_zoom])
        # Grouped by purpose, in the order of the image tool bar: display ‖ processing of the curves ‖ axes ‖
        # measurements ‖ new windows from the curves (Duplicate: also in the image tool bar, any data window).
        curve_groups = [
            [self.curve_drawing_button, self.act_show_average, self.act_text_generator],
            [self.curve_smooth_button, self.curve_derivative_button, self.act_invert_y, self.act_invert_x,
             self.act_graph_level],
            [self.curve_zoom_button, self.act_redimension, self.curve_recalibrate_button, self.act_x_offset,
             self.act_lockin],
            [self.act_point_measure, self.act_measure, self.act_fourier, self.act_find_peaks, self.act_statistics,
             self.act_localize],
            [self.act_merge_curves, self.act_subtract_curve, self.act_graph_align, self.act_average_line,
             self.act_average_spectrum, self.act_extract_line, self.act_curve_to_image, self.act_curves_to_book,
             self.act_duplicate]]
        self._curve_tool_groups = [[self._tool_action(item) for item in group] for group in curve_groups]

        # The Data book tool bar (user's wish): the tools of the active data book — XY plot (Choose Columns to Plot in
        # its list), more to come; shown, as the others, while a data book is the active window
        self.book_toolbar = bar("Data book tools", "Data book:", "Tools for the active data book", icons=True)
        # (user's wish: Undo and Redo first, the text files right after them, then Sort, the statistics and the look of
        # the cells; the plots always last — lines and symbols, several curves, panels, histograms. A new tool of the
        # columns, rows or cells goes before the plots)
        plots = self.book_plot_actions
        self.book_waterfall_button = self._dropdown_button([plots[k] for k in ("waterfall", "waterfall_y",
                                                                               "waterfall_z")])
        self.book_panels_button = self._dropdown_button([plots[k] for k in PANEL_KINDS])
        self.book_histogram_button = self._dropdown_button([plots[k] for k in HISTOGRAM_KINDS])
        book_groups = [[self.act_book_undo, self.act_book_redo],
                       [self.act_book_import, self.act_book_export],
                       [self._dropdown_button(list(self.book_sort_actions.values()))],
                       [self.act_book_column_stats, self.act_book_row_stats],
                       [self.act_book_merge, self._dropdown_button(list(self.book_border_actions.values())),
                        self._dropdown_button(self.book_fill_actions)],
                       [self.act_book_plot, self.act_book_scatter, self.act_book_line_symbol, self.act_book_columns,
                        self.act_book_plot_setup],
                       [plots["double_y"], self.book_waterfall_button, plots["stacked_lines"],
                        self.book_panels_button, self.book_histogram_button]]
        self._book_tool_groups = [[self._tool_action(item) for item in group] for group in book_groups]

        # The second rows of the image tools (View ▸ Full image toolbar), of the curve tools and of the data book tools,
        # below the tool bars (one line: only one of them shows at a time); more rows below them when needed
        # (_extra_tool_row) — columns beside them with the tool bars on the left or the right (View ▸ Tool Bar Position)
        self.addToolBarBreak(self._qt_tool_bar_area())
        self.image_toolbar_2 = bar("Image tools 2", None, "The image tools that do not fit on the row above "
                                   "(View ▸ Full image toolbar)")
        self.curve_toolbar_2 = bar("Curve tools 2", None, "The curve tools that do not fit on the row above",
                                   icons=True)
        self.book_toolbar_2 = bar("Data book tools 2", None, "The data book tools that do not fit on the row above",
                                  icons=True)
        self.image_rows = ToolRows([self.image_toolbar, self.image_toolbar_2], self._image_tool_groups,
                                   lambda number: self._extra_tool_row("Image tools", number), self)
        self.curve_rows = ToolRows([self.curve_toolbar, self.curve_toolbar_2], self._curve_tool_groups,
                                   lambda number: self._extra_tool_row("Curve tools", number, icons=True), self)
        self.book_rows = ToolRows([self.book_toolbar, self.book_toolbar_2], self._book_tool_groups,
                                  lambda number: self._extra_tool_row("Data book tools", number, icons=True), self)
        self.act_full_image_toolbar = QtGui.QAction("Full image toolbar", self, checkable=True)
        self.act_full_image_toolbar.setStatusTip("Every image tool shown: when the Image tool bar is wider than the "
                                                 "window, the tools that do not fit go to the rows below it (instead "
                                                 "of behind the » button)")
        if not self.settings.contains(FULL_IMAGE_TOOLBAR_KEY):  # (the first start: on, user's wish — kept from now on)
            self.settings.setValue(FULL_IMAGE_TOOLBAR_KEY, True)
        self.act_full_image_toolbar.setChecked(self.settings.value(FULL_IMAGE_TOOLBAR_KEY, True, type=bool))
        self.act_full_image_toolbar.toggled.connect(self._set_full_image_toolbar)
        self._view_menu.addAction(self.act_full_image_toolbar)
        # View ▸ Customize Tool Bars (user's wish): the tools of the Image and Curve tool bars in your order
        self.act_customize_toolbars = QtGui.QAction("Customize &Tool Bars...", self,
                                                    triggered=lambda: self.customize_toolbars_dialog())
        self.act_customize_toolbars.setStatusTip("Arrange the tools of the main, Image and Curve tool bars as you like: "
                                                 "their order, their groups, which are shown (kept for the next start)")
        self._view_menu.addAction(self.act_customize_toolbars)
        self._show_tool_bar_titles()
        self._apply_tool_layouts()
        self._tool_rows_timer = QtCore.QTimer(self, singleShot=True, interval=0)  # (one fit per burst of resizes)
        self._tool_rows_timer.timeout.connect(self._fit_tool_rows)
        self.mdi.subWindowActivated.connect(self._update_tool_context)
        self._update_tool_context()

    def _new_tool_bar(self, name: str, title: str | None, tip: str, icons: bool = False) -> QtWidgets.QToolBar:
        """A tool bar of the context tools (hidden: the active window shows it), with its ``title`` in bold on the
        left (none for the rows below a tool bar), where the tool bars stand (View ▸ Tool Bar Position)."""
        toolbar = QtWidgets.QToolBar(name, self)
        self.addToolBar(self._qt_tool_bar_area(), toolbar)
        toolbar.setObjectName(name.lower().replace(" ", "_"))
        toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly if icons
                                   else QtCore.Qt.ToolButtonStyle.ToolButtonTextOnly)
        toolbar.setIconSize(self._tool_icon_size())  # (View ▸ Icon Size: also the rows made later)
        if title is not None:
            label = QtWidgets.QLabel(f"<b>{title}</b>")
            label.setToolTip(tip)
            label.setContentsMargins(6, 0, 6, 0)
            toolbar.addWidget(label)
        else:
            toolbar.setToolTip(tip)
        toolbar.setVisible(False)
        toolbar.toggleViewAction().setVisible(False)  # shown by the active window, not by the user
        return toolbar

    def _extra_tool_row(self, name: str, number: int, icons: bool = False) -> QtWidgets.QToolBar:
        """Row ``number`` (from 0) of the tools ``name``, on a line of its own below the tool bars (a column beside
        them on the left or the right)."""
        self.addToolBarBreak(self._qt_tool_bar_area())
        return self._new_tool_bar(f"{name} {number + 1}", None, "The tools that do not fit on the rows above",
                                  icons=icons)

    def _tool_action(self, item: QtGui.QAction | QtWidgets.QWidget) -> QtGui.QAction:
        """A tool of a tool bar as an action: a button with a drop-down list in a QWidgetAction (it can then go
        from one tool bar to another)."""
        if isinstance(item, QtGui.QAction):
            return item
        action = QtWidgets.QWidgetAction(self)
        action.setDefaultWidget(item)
        return action

    # ---------------------------------------------- View ▸ Customize Tool Bars (user's wish)
    TOOL_LAYOUT_KEYS = {"Image tool bar": "toolbars/image_layout", "Curve tool bar": "toolbars/curve_layout",
                        "Data book tool bar": "toolbars/book_layout", "Main tool bar": "toolbars/main_layout"}

    def _tool_bars(self) -> dict[str, tuple[Callable[[list[list[QtGui.QAction]]], None], list[list[QtGui.QAction]]]]:
        """{name: (what lays its groups of tools out on it, the program's groups of tools)} — the tabs of Customize
        Tool Bars in this order (it opens on the Image tools, as before the main tool bar was in it)."""
        return {"Image tool bar": (self.image_rows.set_groups, self._image_tool_groups),
                "Curve tool bar": (self.curve_rows.set_groups, self._curve_tool_groups),
                "Data book tool bar": (self.book_rows.set_groups, self._book_tool_groups),
                "Main tool bar": (self._fill_main_toolbar, self._main_tool_groups)}

    def _fill_main_toolbar(self, groups: list[list[QtGui.QAction]]) -> None:
        """The main tool bar: the tools of ``groups``, a separator between two groups (one row: it is short)."""
        self.main_toolbar.clear()  # (the actions stay: in the menus, and the window's)
        for index, group in enumerate(groups):
            if index:
                self.main_toolbar.addSeparator()
            self.main_toolbar.addActions(group)

    def _apply_tool_layouts(self) -> None:
        """The tool bars in the layouts saved (Customize Tool Bars), else in the program's order."""
        for name, (lay_out, default) in self._tool_bars().items():
            groups, _hidden = ordered_groups(default, self.settings.value(self.TOOL_LAYOUT_KEYS[name], "", type=str))
            lay_out(groups)
        self._fit_tool_rows()

    def customize_toolbars_dialog(self) -> QtWidgets.QDialog | None:
        """View ▸ Customize Tool Bars: the order, groups and shown tools of the main, Image and Curve tool bars
        (:class:`.toolbar_editor.ToolBarsDialog`), kept for the next start."""
        bars = {}
        for name, (_lay_out, default) in self._tool_bars().items():
            groups, hidden = ordered_groups(default, self.settings.value(self.TOOL_LAYOUT_KEYS[name], "", type=str))
            bars[name] = (default, groups, hidden)
        dialog = ToolBarsDialog(bars, self)
        self._last_toolbars_dialog = dialog  # (for the tests)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return dialog
            layouts = dialog.layouts()
        finally:
            dialog.deleteLater()
        for name, (groups, hidden) in layouts.items():
            default = self._tool_bars()[name][1]
            if groups == default and not hidden:
                self.settings.remove(self.TOOL_LAYOUT_KEYS[name])  # (the program's order: nothing kept)
            else:
                self.settings.setValue(self.TOOL_LAYOUT_KEYS[name], layout_text(groups, hidden))
        self._apply_tool_layouts()
        self._update_tool_context()
        self.statusBar().showMessage("Tool bars arranged (kept for the next start)", 5000)
        return dialog

    def _set_full_image_toolbar(self, on: bool) -> None:
        """View ▸ Full image toolbar (kept for the next start)."""
        self.settings.setValue(FULL_IMAGE_TOOLBAR_KEY, bool(on))
        self._fit_tool_rows()

    def _image_tools(self) -> list[tuple[int, QtGui.QAction]]:
        """The image tools in their order, each with the number of its group."""
        return list(self.image_rows.tools)

    def _fit_tool_rows(self) -> None:
        """The tools on as many rows as they need in the window's width (:class:`.tool_rows.ToolRows`): the curve
        tools always; the image tools with View ▸ Full image toolbar, else on one row (the others behind its »
        button) — again when the window is resized.  The tool bars on the left or the right (View ▸ Tool Bar
        Position): on as many columns as they need in the workspace's height."""
        if self._tool_bars_vertical():
            workspace = self.centralWidget().geometry()  # (the tool bars beside it: as high as it is)

            def room(rows: ToolRows):
                return lambda row: workspace.bottom() + 1 - (rows.rows[0].y() if row == 0 else workspace.top()) - 4
        else:
            def room(rows: ToolRows):
                return lambda row: self.width() - (rows.rows[0].x() if row == 0 else 0) - 4

        full = self.act_full_image_toolbar.isChecked()
        if not full or self.image_rows.shown:
            self.image_rows.fit(full, room(self.image_rows))
        for rows in (self.curve_rows, self.book_rows):
            if rows.shown:
                rows.fit(True, room(rows))

    def resizeEvent(self, event):  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        timer = getattr(self, "_tool_rows_timer", None)
        if timer is not None:
            timer.start()

    def _dropdown_button(self, actions: list[QtGui.QAction]) -> QtWidgets.QToolButton:
        """A tool bar button with a drop-down list of ``actions`` (Plane, Zoom...): the first one always on the
        button, whatever is chosen or available (user's wish: the order never changes), the others in its list."""
        button = QtWidgets.QToolButton()
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setIconSize(self._tool_icon_size())
        listed = QtWidgets.QMenu(button)
        listed.addActions(actions)
        button.setMenu(listed)
        button.setDefaultAction(actions[0])
        self._dropdown_buttons.append(button)
        return button

    def theme(self) -> str:
        """The colour theme chosen ("auto", "light", "dark", "scheduled", "design")."""
        return self._theme

    def set_theme(self, name: str, ask: bool = True) -> None:
        """View ▸ Theme (user's wish): the colours of the whole program — Auto (as the system, following its changes),
        Light, Dark, Light / Dark Schedule (light and dark by a schedule, asked when ``ask``:
        :class:`.theme.ScheduleDialog`) or Custom design (every part's colour and the workspace's background, asked
        when ``ask``: :class:`.custom_design.DesignDialog`) — kept for the next start.  The graphs and maps follow with
        their own colours (dark with the dark theme: View ▸ Theme ▸ Graph Colours, :mod:`.graph_colours`)."""
        name = theme.LEGACY_THEMES.get(name, name)
        name = name if name in theme.THEMES else theme.DEFAULT_THEME
        if name == "scheduled" and ask:
            dialog = theme.ScheduleDialog(*theme.schedule(self.settings), self)
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                self.theme_actions[self._theme].setChecked(True)  # (cancelled: the theme as it was)
                return
            theme.save_schedule(self.settings, *dialog.times())
        if name == "design" and ask:
            dialog = custom_design.DesignDialog(custom_design.load(self.settings), self.preview_design, self)
            accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            design, previewed = dialog.design(), dialog.previewed
            dialog.deleteLater()
            if not accepted:
                self.theme_actions[self._theme].setChecked(True)  # (cancelled: the theme as it was)
                if previewed:
                    self._apply_theme()
                return
            custom_design.save(self.settings, design)
        self._theme = name
        self.theme_actions[self._theme].setChecked(True)
        self.settings.setValue(theme.SETTINGS_KEY, self._theme)
        dark = self._apply_theme()
        text = theme.THEMES[self._theme][0].rstrip(".")
        now = f"{'dark' if dark else 'light'} now"
        if self._theme == "scheduled":
            light_from, dark_from = (t.toString(theme.TIME_FORMAT) for t in theme.schedule(self.settings))
            text += f" (light from {light_from}, dark from {dark_from}; {now})"
        elif self._theme == "auto":
            text += f" ({now})"
        elif self._theme == "design":
            text += f" (from {custom_design.load(self.settings).preset}, changed as chosen)"
            background = self.workspace_background
            if background.path and background.image.isNull():
                text += f" — the workspace's picture cannot be read: {background.path}"
        self.statusBar().showMessage(f"Theme: {text}", 8000)

    def graph_colours_dialog(self) -> bool:
        """View ▸ Theme ▸ Graph Colours (user's wish, :mod:`.graph_colours`): the program's colours of graphs and maps
        for the light and for the dark theme, whether they turn dark with the dark theme and whether their copies keep
        the light colours — the open graphs and maps follow each change, Cancel puts them back, OK keeps them for the
        next start.  True if accepted."""
        before = graph_colours.settings()
        dialog = graph_colours.GraphColoursDialog(before, self)
        dialog.changed.connect(graph_colours.set_settings)
        try:
            accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
            chosen = dialog.chosen()
        finally:
            dialog.deleteLater()
        if accepted:
            graph_colours.set_settings(chosen, self.settings)
            now = "dark" if graph_colours.current().is_dark() else "light"
            self.statusBar().showMessage(f"Graph colours: the {now} ones now"
                                         + ("; copies in the light ones" if chosen.light_copies else ""), 6000)
        else:
            graph_colours.set_settings(before)
        return accepted

    def preview_design(self, design: custom_design.Design) -> None:
        """Custom design ▸ Apply: ``design`` shown in the whole program (kept only with OK)."""
        self._theme_timer.stop()
        theme.apply_theme("design", design)
        self._apply_workspace(design, "design")

    def _apply_theme(self) -> bool:
        """The theme chosen in use — the schedule as it gives now (and followed: a timer), the custom design as kept;
        True if dark."""
        if self._theme == "scheduled":
            self._scheduled_theme = theme.scheduled(*theme.schedule(self.settings))
            self._theme_timer.start()
            dark = theme.apply_theme(self._scheduled_theme)
        else:
            self._theme_timer.stop()
            self._scheduled_theme = ""
            dark = theme.apply_theme(self._theme, custom_design.load(self.settings) if self._theme == "design" else None)
        self._apply_workspace()
        return dark

    def _apply_workspace(self, design: custom_design.Design | None = None, name: str | None = None) -> bool:
        """The workspace's background: the custom design's colour and picture with the Custom design theme (or with
        every theme, if so chosen in it), grey otherwise.  False if its picture cannot be read."""
        background = getattr(self, "workspace_background", None)
        if background is None:  # (the theme applied before the workspace is made)
            return True
        design = custom_design.load(self.settings) if design is None else design
        if (name or self._theme) == "design" or design.everywhere:
            return background.set(design.colour("workspace_bg"), design.image, design.image_mode,
                                  design.image_opacity)
        return background.set()

    def _follow_theme_schedule(self) -> None:
        """Light / Dark Schedule: the light or the dark theme as its schedule gives now (when it changes)."""
        if self._theme != "scheduled" or self._quitting:  # (also a window closed meanwhile)
            self._theme_timer.stop()
            return
        wanted = theme.scheduled(*theme.schedule(self.settings))
        if wanted != self._scheduled_theme:
            self._scheduled_theme = wanted
            theme.apply_theme(wanted)
            self.statusBar().showMessage(f"Theme: Light / Dark Schedule — the {wanted} theme now (as scheduled)",
                                         6000)

    def icon_size(self) -> str:
        """Name of the selected icon size of the Image and Curve tool bars ("Small", "Medium", ...)."""
        checked = self.icon_size_group.checkedAction()
        return next((n for n, a in self.icon_size_actions.items() if a is checked), DEFAULT_TOOL_ICON_SIZE)

    def _tool_icon_size(self) -> QtCore.QSize:
        pixels = TOOL_ICON_SIZES[self.icon_size()]
        return QtCore.QSize(pixels, pixels)

    def set_icon_size(self, name: str) -> None:
        """View ▸ Icon Size (user's wish): the icons of every row of the Image and Curve tool bars and of their buttons
        with a list at this size (kept for the next start); the tools are then laid out again in the window's width —
        on one row when they fit, on more when they do not (the image tools: with View ▸ Full image toolbar)."""
        self.icon_size_actions[name].setChecked(True)
        self.settings.setValue(TOOL_ICON_SIZE_KEY, name)
        size = self._tool_icon_size()
        for toolbar in (*self.image_rows.rows, *self.curve_rows.rows, *self.book_rows.rows):
            toolbar.setIconSize(size)
        for button in (*self._dropdown_buttons, self.view_button):
            button.setIconSize(size)
        self._fit_tool_rows()
        self._tool_rows_timer.start()  # (again once the tool bars have taken their new size)
        self.statusBar().showMessage(f"{name} icons ({size.width()} px) in the Image and Curve tool bars", 3000)

    # ---------------------------------------------- View ▸ Tool Bar Position (user's wish)
    def tool_bar_area(self) -> str:
        """Where the tool bars stand: "Top" (at first), "Bottom", "Left" or "Right"."""
        checked = self.tool_bar_area_group.checkedAction()
        return next((n for n, a in self.tool_bar_area_actions.items() if a is checked), DEFAULT_TOOL_BAR_AREA)

    def _qt_tool_bar_area(self) -> QtCore.Qt.ToolBarArea:
        return TOOL_BAR_AREAS[self.tool_bar_area()]

    def _tool_bars_vertical(self) -> bool:
        return self.tool_bar_area() in ("Left", "Right")

    def _tool_bar_lines(self) -> list[list[QtWidgets.QToolBar]]:
        """Every tool bar on its line — a row at the top or the bottom, a column on the left or the right —, from the
        window's edge: the main tool bar with the first row of the Image, Curve and Data book tools (only one of them
        shows at a time), then their other rows, those of one number on one line."""
        image, curve, book = self.image_rows.rows, self.curve_rows.rows, self.book_rows.rows
        lines = [[self.main_toolbar, image[0], curve[0], book[0]]]
        for number in range(1, max(len(image), len(curve), len(book))):
            lines.append([rows[number] for rows in (image, curve, book) if number < len(rows)])
        return lines

    def _show_tool_bar_titles(self) -> None:
        """The titles "Image:", "Curve:" and "Data book:" on the tool bars lying at the top or the bottom; standing on
        the left or the right, none (the columns as narrow as their buttons)."""
        for rows in (self.image_rows, self.curve_rows, self.book_rows):
            if rows.title is not None:
                rows.title.setVisible(not self._tool_bars_vertical())

    def set_tool_bar_area(self, name: str) -> None:
        """View ▸ Tool Bar Position (user's wish): every tool bar at the top or the bottom of the workspace (lying:
        horizontal, its tools on rows) or on its left or right (standing: vertical, its tools on columns), in the
        same order of lines from the window's edge; kept for the next start."""
        self.tool_bar_area_actions[name].setChecked(True)
        self.settings.setValue(TOOL_BAR_AREA_KEY, name)
        area = TOOL_BAR_AREAS[name]
        lines = self._tool_bar_lines()
        shown = {toolbar: not toolbar.isHidden() for line in lines for toolbar in line}
        self.setUpdatesEnabled(False)
        try:
            for line in lines:  # (all out first: the lines of the area made again, in order)
                for toolbar in line:
                    self.removeToolBar(toolbar)
            for number, line in enumerate(lines):
                if number:
                    self.addToolBarBreak(area)
                for toolbar in line:
                    self.addToolBar(area, toolbar)
                    toolbar.setVisible(shown[toolbar])
            self._show_tool_bar_titles()
        finally:
            self.setUpdatesEnabled(True)
        self._fit_tool_rows()
        self._tool_rows_timer.start()  # (again once the tool bars have taken their place)
        lying = "horizontal" if name in ("Top", "Bottom") else "vertical"
        self.statusBar().showMessage(f"Tool bars {lying}, at the {name.lower()} of the workspace", 3000)

    def _refit_tool_rows_later(self, *_args) -> None:
        """The tools laid out again once the window has settled (the status bar or the main tool bar shown or hidden:
        another room for the columns of tools on the left or the right)."""
        timer = getattr(self, "_tool_rows_timer", None)
        if timer is not None:
            timer.start()

    def _update_tool_context(self, *_args) -> None:
        """Show the tool bar matching the active window and the plot clicked last in it (a data book: its own)."""
        widget = self.active_data_window()
        kind = widget.plot_kind() if widget is not None and widget.active_plot() is not None else None
        book = self.active_book() is not None
        self.image_rows.show(kind == "image")
        self.curve_rows.show(kind == "curve")
        self.book_rows.show(book)
        if kind in ("image", "curve") or book:
            self._tool_rows_timer.start()  # (the rows as the window's width wants them)
        self._update_process_actions()
        self._update_curve_actions()
        self._update_book_actions()

    def _update_curve_actions(self) -> None:
        widget = self.active_data_window()
        graph = self.active_curve_graph()
        if self._zoom is not None and self._zoom[0] is not widget:  # another window: no zoom pending
            self._stop_zoom()
        measurement = widget.measurement if widget is not None else None
        for action in (self.act_curve_drawing, self.act_zoom, self.act_multiple_zoom, self.act_measure,
                       self.act_fourier, self.act_find_peaks, self.act_statistics, self.act_recalibrate):
            action.setEnabled(graph is not None or (action is self.act_measure
                                                    and isinstance(measurement, CurveMeasurement)))
        self.act_point_measure.setEnabled(widget is not None and bool(widget.curve_plots()))
        self.act_copy_curve_style.setEnabled(graph is not None)
        self.act_paste_curve_style.setEnabled(graph is not None and self._copied_curve_style is not None)
        self.act_multi_recalibrate.setEnabled(bool(self.spectrum_windows()))
        self.act_measure.setChecked(isinstance(measurement, CurveMeasurement))
        self.act_point_measure.setChecked(isinstance(measurement, CurvePointer))
        self.act_zoom.setChecked(self._zoom is not None and self._zoom[3] is None)
        self.act_multiple_zoom.setChecked(self._zoom is not None and self._zoom[3] is not None)
        curves = widget is not None and widget.supports_curve_steps
        self.act_curve_derivative.setEnabled(curves)
        self.act_derivative_settings.setEnabled(curves)
        self.act_invert_y.setEnabled(curves)
        self.act_smooth.setEnabled(curves)
        self.act_smooth_settings.setEnabled(curves)
        self.act_graph_level.setEnabled(curves)
        spectrum = isinstance(widget, SpectrumWindow)
        shown = len(widget.shown_channels()) if spectrum else 0
        # (a graph of two curves or more: a window of curves with two ticked, any other graph — its curves counted
        # when the tool opens)
        self.act_graph_align.setEnabled(graph is not None and (shown >= 2 or not spectrum))
        self.act_invert_x.setEnabled(spectrum)  # grids/lines: the bias axis stays
        # (curves, a line, gate map or grid against a voltage, with the current)
        offset = widget is not None and widget.x_offset_check is not None and widget.x_offset_offered()
        self.act_x_offset.setEnabled(offset and widget.x_offset_check.isEnabled())  # (the current crosses zero)
        self.act_x_offset.setChecked(offset and widget.x_offset_check.isChecked())
        self.act_redimension.setEnabled(shown > 0)  # windows of curves only (as Invert X)
        self.act_merge_curves.setEnabled(len(self.spectrum_windows()) >= 2)  # only with 2+ windows of curves
        self.act_subtract_curve.setEnabled(shown > 0)  # (a window of curves; the reference: any curve plotted)
        self.act_show_average.setEnabled(spectrum and (widget.show_average or widget.can_average()))
        self.act_show_average.setChecked(spectrum and widget.show_average)
        # Windows of curves only: grid and line windows already have their maps, and the
        # waterfall's curves carry offsets.
        self.act_average_line.setEnabled(spectrum and widget.can_average())
        self.act_average_spectrum.setEnabled(isinstance(widget, (GridWindow, LineWindow)))
        self.act_extract_line.setEnabled(shown > 0)
        self.act_curve_to_image.setEnabled(shown >= 2)
        self.act_curves_to_book.setEnabled(graph is not None)
        self._update_map_reading()  # (a curve tool may have stopped Measure data: they share the read-out line)

    def _update_map_reading(self) -> None:
        """Data readout and Measure data pressed while on in the active window."""
        widget = self.active_data_window()
        self.process_actions["data_readout"].setChecked(getattr(widget, "map_readout", None) is not None)
        self.process_actions["measure_data"].setChecked(isinstance(getattr(widget, "measurement", None),
                                                                   MapMeasurement))

    def toggle_data_readout(self) -> None:
        """Image tool bar ▸ Data readout (on / off for the active window): on every map of the window, a cross on the
        data point under the mouse with its values (:class:`.map_tools.MapReadout`).  Turned on, the mouse pointer
        goes onto the map (as for Zoom and Profile); Esc in the window turns it off, as it ends them."""
        widget = self.active_data_window()
        if widget is None or not widget.map_plots():
            self.statusBar().showMessage("Data readout: select a window with a map first (an image, a line or grid "
                                         "spectroscopy, a gate map...)", 5000)
        else:
            on = widget.map_readout is None
            if on and getattr(widget, "view_mode", "2d") == "3d":  # (an image's 3D view: the cross on its top view)
                widget.set_view_mode("2d")
            widget.set_data_readout(on)
            if on:
                self.statusBar().showMessage("Data readout: move the mouse over the map — a cross on the data point "
                                             "under it, with its values (Data readout again or Esc to stop)", 8000)
                plot = self.active_map()  # (the map clicked last, else the window's map; one shown)
                if plot is None or not plot.isVisible():
                    plot = next((p for p in widget.map_plots() if p.isVisible()), plot)
                if plot is not None and plot.image is not None:
                    self._mouse_onto_image(widget, plot)
        self._update_map_reading()

    def _data_readout_ended(self) -> None:
        """Esc in a window: its Data readout off (as Zoom and Profile end), the button unpressed."""
        self._update_map_reading()
        self.statusBar().showMessage("Data readout off", 3000)

    def toggle_measure_data(self) -> None:
        """Image tool bar ▸ Measure data (on / off for the active window): two points to drag on its map — the one
        clicked last (:class:`.map_tools.MapMeasurement`); instead of a curve tool's measurement (they share the
        read-out line)."""
        widget, plot = self.active_data_window(), self.active_map()
        if widget is not None and isinstance(widget.measurement, MapMeasurement):
            widget.measurement.remove()
        elif plot is not None and plot.data is not None:
            if getattr(widget, "view_mode", "2d") == "3d":  # (an image's 3D view: the points on its top view)
                widget.set_view_mode("2d")
            if widget.measurement is not None:
                widget.measurement.remove()
            MapMeasurement(widget, plot)
            self.statusBar().showMessage("Measure data: drag the points 1 and 2 on the map — their values, the "
                                         "differences, the distance or the slope in the window's bottom line (Measure "
                                         "data again to stop)", 8000)
        else:
            self.statusBar().showMessage("Measure data: select a window with a map first (an image, a line or grid "
                                         "spectroscopy, a gate map...)", 5000)
        self._update_curve_actions()

    def lattice_dialog(self) -> LatticeDialog | None:
        """Process ▸ Lattice (user's wish, as WSxM's): the lattices of the active image's map — a hexagonal one at its
        centre the first time — to change, drag, resize and turn on the image (:class:`.lattice.LatticeDialog`, not
        modal: one at a time, closed with its image).  Kept with the window and drawn in its copies."""
        widget = self.active_data_window()
        plot = getattr(widget, "plot", None) if isinstance(widget, ImageWindow) else None
        if plot is None or plot.data is None:
            self.statusBar().showMessage("Lattice: select an image window first", 5000)
            return None
        if getattr(widget, "view_mode", "2d") == "3d":  # (an image's 3D view: the lattice on its top view)
            widget.set_view_mode("2d")
        previous = getattr(self, "_lattice_window", None)
        if previous is not None:
            try:
                if previous.plot is plot and previous.isVisible():
                    previous.raise_()
                    previous.activateWindow()
                    return previous
                previous.close()
            except RuntimeError:  # (closed with its image)
                pass
        dialog = LatticeDialog(plot, self, title=widget.windowTitle() or widget.dataset.name)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        widget.destroyed.connect(dialog.close)  # (its image closed: no lattice to change)
        self._lattice_window = dialog
        dialog.show()
        self.statusBar().showMessage("Lattice: drag it on the image by a circle, dot or line; the red handle sets the "
                                     "lattice constant and turns it, the blue one the second vector", 8000)
        return dialog

    def _update_window_menu(self) -> None:
        menu = self.window_menu
        menu.clear()
        menu.addAction(self.act_open_book)  # (user's wish: first)
        menu.addSeparator()
        menu.addActions([self.act_cascade, self.act_tile_horizontal, self.act_tile_vertical])
        menu.addSeparator()
        menu.addAction("Close active window", self.mdi.closeActiveSubWindow)
        menu.addAction(self.act_close_all)
        menu.addAction(self.act_rename_window)
        menu.addSeparator()
        for k, window in enumerate(self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder), start=1):
            action = menu.addAction(f"&{k} {window.windowTitle()}")
            action.setCheckable(True)
            action.setChecked(window is self.mdi.activeSubWindow())
            action.triggered.connect(lambda _=False, w=window: self.mdi.setActiveSubWindow(w))

    # (how many windows each strip of a tiling holds — also the first grid of View ▸ Grid Workspace)
    tile_counts = staticmethod(grid_workspace.tile_counts)

    def cascade_windows(self) -> None:
        """Window ▸ Cascade: the windows overlapping, every title bar visible (Qt's cascade); the grid workspace
        turned off first (its panels would hold the windows)."""
        self._grid_off_for("Cascade")
        self.mdi.cascadeSubWindows()

    def _grid_off_for(self, tool: str) -> None:
        if self.grid_workspace.active:
            self.grid_workspace.turn_off(restore=False)
            self.statusBar().showMessage(f"{tool}: View ▸ Grid Workspace turned off", 6000)

    def set_grid_workspace(self, on: bool) -> None:
        """View ▸ Grid Workspace ▸ On / Off (user's wish): the windows fixed in a grid of panels, or free again, back
        where they were (:mod:`.grid_workspace`)."""
        if on:
            self.grid_workspace.turn_on()
        else:
            self.grid_workspace.turn_off()

    def set_grid_plots_only(self, on: bool) -> None:
        """View ▸ Grid Workspace ▸ Show only the data plots (user's wish): each window of the grid its data plot alone
        (:meth:`.GridWorkspace.set_plots_only`) — the grid turned on when it is ticked with the grid off."""
        self.grid_workspace.set_plots_only(on)
        if on and not self.grid_workspace.active:
            self.grid_workspace.turn_on()

    def grid_workspace_editor(self) -> grid_workspace.GridEditDialog:
        """View ▸ Grid Workspace ▸ Edit... (user's wish): the grid edited on the workspace — its lines dragged, windows
        moved from panel to panel, panels split, merged or removed, rows and columns, ready-made layouts —, turned on
        first if it was off."""
        return self.grid_workspace.edit(self)

    def _grid_workspace_changed(self) -> None:
        on = self.grid_workspace.active
        self.act_grid_on.setChecked(on)
        self.act_grid_off.setChecked(not on)
        self.act_grid_plots_only.setChecked(self.grid_workspace.plots_only)

    def tile_windows(self, vertical: bool) -> None:
        """Window ▸ Tile Vertically (side by side, each the full height) / Tile Horizontally (one
        above the other, each the full width).  Many windows make a grid of columns (vertically)
        or of rows (horizontally), see :meth:`tile_counts`.  Minimized windows stay minimized.  The grid workspace is
        turned off first."""
        self._grid_off_for("Tile Vertically" if vertical else "Tile Horizontally")
        windows = [w for w in self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder)
                   if w.isVisible() and not w.isMinimized()]
        if not windows:
            return
        maximized = [window for window in windows if window.isMaximized()]
        for window in maximized:
            window.showNormal()
        if maximized:  # its buttons leave the menu bar: let the workspace take its new size first
            for _ in range(3):
                QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
        bars = (self.mdi.horizontalScrollBar(), self.mdi.verticalScrollBar())
        for bar in bars:
            bar.setValue(0)
        policies = (self.mdi.horizontalScrollBarPolicy(), self.mdi.verticalScrollBarPolicy())
        off = QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff  # the whole area (the windows will fit in it)
        self.mdi.setHorizontalScrollBarPolicy(off)
        self.mdi.setVerticalScrollBarPolicy(off)
        area = self.mdi.viewport().rect()
        counts = self.tile_counts(len(windows))
        # strips: columns (vertically) or rows (horizontally), each divided into its windows
        length, across = (area.width(), area.height()) if vertical else (area.height(), area.width())
        windows_left = iter(windows)
        for k, count in enumerate(counts):
            start, end = round(k * length / len(counts)), round((k + 1) * length / len(counts))
            for j in range(count):
                top, bottom = round(j * across / count), round((j + 1) * across / count)
                rect = QtCore.QRect(start, top, end - start, bottom - top) if vertical \
                    else QtCore.QRect(top, start, bottom - top, end - start)
                next(windows_left).setGeometry(rect)
        self.mdi.setHorizontalScrollBarPolicy(policies[0])
        self.mdi.setVerticalScrollBarPolicy(policies[1])

    # ------------------------------------------------------------- browser
    @property
    def browser_window(self) -> QtWidgets.QMdiSubWindow | None:
        """The data browser used last (None if none is open)."""
        return self.browser_windows[-1] if self.browser_windows else None

    def open_browser(self, folder: str | None = None) -> QtWidgets.QMdiSubWindow:
        """File ▸ Data Browser: one more data browser (several can be open, e.g. one per folder),
        in ``folder`` or the folder browsed last."""
        browser = ImageBrowser(folder or self.settings.value("browser/folder", str(Path.home())),
                               settings=self.settings)  # (its favourite folders kept there, user's wish)
        settings = representation.current()
        browser.apply_settings(settings.browser_file_type, settings.thumbnail_filters)
        browser.set_preview_size(PREVIEW_SIZES[self.preview_size()])
        # Images loaded from the browser get its processing options (Plane...), as their previews.
        browser.load_requested.connect(lambda paths: self.open_paths(paths, options=browser.preview_options()))
        browser.load_separately_requested.connect(
            lambda paths: self.open_paths(paths, combine_lines=False, options=browser.preview_options()))
        browser.load_line_requested.connect(self.open_line_spectroscopy)
        browser.load_gate_requested.connect(lambda paths, b=browser: self.gate_sts_dialog(paths, b))
        browser.selection_changed.connect(lambda b=browser: self._gate_follow(b))
        browser.selection_changed.connect(self._routine_files_changed)  # (a routine's Files block: the files shown)
        browser.heuristic_requested.connect(self.heuristic_open_dialog)
        window = self.mdi.addSubWindow(browser)
        browser.folder_changed.connect(lambda path, w=window: self._on_browser_folder(w, path))
        window.setWindowIcon(self.act_browser.icon())
        window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        window.destroyed.connect(lambda _=None, w=window: self._on_browser_closed(w))
        area = self.mdi.viewport().size()
        # The next browsers a little lower and to the right (the last one's title bar still seen): a little smaller in a
        # workspace too small for their size there — not exactly on the last one, as they were then — and back at the
        # corner only when no room is left for another step
        step = 28 * len(self.browser_windows)
        if step and (area.width() - 20 - step < 480 or area.height() - 20 - step < 320):
            step = 0
        width, height = min(1100, area.width() - 20 - step), min(700, area.height() - 20 - step)
        window.resize(width, height)
        window.move(step, step)
        self.browser_windows.append(window)
        window.show()
        self.mdi.setActiveSubWindow(window)
        self._on_browser_folder(window, str(browser.folder))
        return window

    def _on_browser_folder(self, window: QtWidgets.QMdiSubWindow, folder: str) -> None:
        self.settings.setValue("browser/folder", folder)  # where the next browser starts
        window.setWindowTitle(self.browser_title(folder))

    @staticmethod
    def browser_title(folder: str) -> str:
        """"Data Browser - Data (C:\\...\\Data)": the folder's name first, so that several
        browsers can be told apart even when the title bar cuts the path."""
        name = Path(folder).name
        return f"Data Browser - {name} ({folder})" if name else f"Data Browser - {folder}"

    def _on_browser_closed(self, window: QtWidgets.QMdiSubWindow) -> None:
        self.browser_windows = [w for w in self.browser_windows if w is not window]

    def _on_window_activated(self, window: QtWidgets.QMdiSubWindow | None) -> None:
        if window is not None and any(w is window for w in self.browser_windows):
            self.browser_windows = [w for w in self.browser_windows if w is not window] + [window]
            self._routine_files_changed()  # (another browser: its files selected are those a routine runs on)

    def _routine_files_changed(self, *_args) -> None:
        """Other files selected in a data browser (or another browser used): the routine editor's Files block shows
        the files the routine would run on now (user's wish)."""
        editor = getattr(self, "_routine_editor", None)
        if editor is not None:
            try:
                editor.browser_selection_changed()
            except RuntimeError:  # (closed)
                pass

    def preview_size(self) -> str:
        """Name of the selected preview size ("Small", "Medium", ...)."""
        checked = self.preview_size_group.checkedAction()
        return next((n for n, a in self.preview_size_actions.items() if a is checked), DEFAULT_PREVIEW_SIZE)

    def set_preview_size(self, name: str) -> None:
        """Tool bar buttons: change the size of the previews of the data browsers."""
        self.preview_size_actions[name].setChecked(True)
        for window in self.browser_windows:
            window.widget().set_preview_size(PREVIEW_SIZES[name])
        if self.preview_scanner.running():  # (the background scanner draws them at this size from now on)
            self._apply_preview_cache(representation.current())
        self.statusBar().showMessage(f"{name} previews", 3000)

    # ------------------------------------------------------------ data books (user's wish)
    def data_books(self) -> list[QtWidgets.QMdiSubWindow]:
        """The windows of the data books, in the order they were opened."""
        return [w for w in self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder)
                if isinstance(w.widget(), DataBookWindow) and not w.isHidden()]

    def active_book(self) -> DataBookWindow | None:
        """The data book of the active window (None: the active window is not one)."""
        window = self.mdi.currentSubWindow()
        widget = window.widget() if window else None
        return widget if isinstance(widget, DataBookWindow) else None

    def _new_book_name(self) -> str:
        """Data book 1, 2…: one more than the last book opened, never the name of an open one."""
        used = {window.widget().book.name for window in self.data_books()}
        number = self._book_count + 1
        while f"Data book {number}" in used:
            number += 1
        self._book_count = number
        return f"Data book {number}"

    def open_data_book(self, book: DataBook | None = None, geometry: tuple[int, int, int, int] | None = None,
                       state: dict | None = None, minimized: bool = False,
                       maximized: bool = False) -> QtWidgets.QMdiSubWindow:
        """Window ▸ Open Data Book (user's wish): a new data book, "Data book n" — or ``book`` (a session's, with its
        window's place and sheet shown) — in its window (:class:`.data_book.DataBookWindow`): its tool bar shows while
        it is the active window, its plots open as windows of curves."""
        if book is None:
            book = DataBook(name=self._new_book_name())
        widget = DataBookWindow(book)
        widget.open_with_state.connect(lambda dataset, state: self.open_window_with_state(dataset, state))
        widget.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        widget.changed.connect(self._update_book_actions)
        window = self.mdi.addSubWindow(widget)
        window.setWindowIcon(data_book_icon())
        window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        window.installEventFilter(self)  # (Settings ▸ Ask before discarding: a book holding values)
        if geometry is not None:
            window.setGeometry(*geometry)
        else:
            window.resize(self._opening_size(window, widget))
        if state:
            widget.apply_view_state(state)
        if maximized:
            window.showMaximized()
        elif minimized:
            window.showMinimized()
        else:
            window.show()
        self.mdi.setActiveSubWindow(window)
        widget.current_view().setFocus()
        self._update_edit_actions()
        self._update_tool_context()
        self.statusBar().showMessage(f"{book.name}: type or paste numbers in its columns, A(X), B(Y)…; select the Y "
                                     "columns, then Data book tool bar ▸ XY plot", 10000)
        return window

    def _book_or_tell(self) -> DataBookWindow | None:
        book = self.active_book()
        if book is None:
            self.statusBar().showMessage("Select a data book first (Window ▸ Open Data Book)", 5000)
        return book

    def plot_book(self, kind: str = "lines", choose: bool = False) -> list:
        """Data book tool bar ▸ XY plot, Scatter, Line + Symbol, Column plot, Double-Y, the waterfalls, Stacked Lines by
        Y Offsets, the panels, the histograms (``kind``: a key of :data:`.data_book.ALL_PLOTS`) or Choose Columns to
        Plot (``choose``): the columns of the active data book as windows of curves (:meth:`.DataBookWindow.plot`).
        The datasets opened."""
        book = self._book_or_tell()
        if book is None:
            return []
        return book.plot_dialog(kind) if choose else book.plot(kind=kind)

    def _with_book(self, act) -> object:
        """``act`` on the active data book (else a word in the status bar); what it gives."""
        book = self._book_or_tell()
        return None if book is None else act(book)

    def choose_book_fill(self) -> bool:
        """Data book tool bar ▸ Fill Colour ▸ Choose Fill Colour: the colour chosen fills the cells selected, and is
        the one on the button from then on."""
        done = bool(self._with_book(lambda book: book.choose_fill_colour()))
        self.act_book_fill.setIcon(fill_icon(fill_colour()))
        return done

    def book_statistics(self, rows: bool) -> object:
        """Data book tool bar ▸ Statistics on Columns / on Rows (``rows``) of the active data book."""
        book = self._book_or_tell()
        if book is None:
            return None
        return book.statistics_on_rows() if rows else book.statistics_on_columns()

    def book_files(self, export: bool) -> object:
        """Data book tool bar ▸ Import Text Files / Export Sheet as Text (``export``) of the active data book."""
        book = self._book_or_tell()
        if book is None:
            return None
        return book.export_sheet() if export else book.import_files()

    def book_undo(self, redo: bool = False) -> bool:
        """Data book tool bar ▸ Undo / Redo (``redo``) of the active data book."""
        book = self._book_or_tell()
        if book is None:
            return False
        return book.redo() if redo else book.undo()

    def _update_book_actions(self, *_args) -> None:
        """The Data book tool bar: its tools usable while the active data book holds numbers (Import: always; Undo,
        Redo: when there is something to take back, to make again)."""
        book = self.active_book()
        values = book is not None and book.can_plot()
        for action in self.book_actions:
            action.setEnabled(values)
        for action in (self.act_book_import, *self.book_format_actions):  # (also in an empty book: e.g. its names)
            action.setEnabled(book is not None)
        if getattr(self, "_fill_shown", None) != fill_colour():  # (a colour chosen in a book's menu: on the button)
            self._fill_shown = fill_colour()
            self.act_book_fill.setIcon(fill_icon(self._fill_shown))
        self.act_book_undo.setEnabled(book is not None and book.can_undo())
        self.act_book_redo.setEnabled(book is not None and book.can_redo())

    def send_curves_to_book(self) -> DataBookWindow | None:
        """Curve tool bar ▸ Send to Data Book (user's wish): the curves of the graph clicked last, as plotted (their
        processing applied), into a data book — a new sheet of the data book used last, else of a new one —: an X
        column, and a Y column for each curve (a curve with its own X values: its X column before it), with their
        names and units (as Edit ▸ Copy gives the numbers).  The book."""
        widget, graph = self.active_data_window(), self.active_curve_graph()
        if widget is None or graph is None:
            self.statusBar().showMessage("Send to Data Book: click a graph of curves first", 5000)
            return None
        text, _description = widget.data_text(graph, digits=17, header=True)
        titles, rows = split_header(parse_table(text))
        if not rows or not titles:
            self.statusBar().showMessage("Send to Data Book: the graph shows no curve", 5000)
            return None
        x_name = header_parts(titles[0])[0]
        x_columns = [k for k, title in enumerate(titles) if k == 0 or header_parts(title)[0].startswith(f"{x_name} [")]
        sheet = sheet_from_columns(widget.dataset.name, titles, rows, x_columns)
        windows = [w for w in self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.ActivationHistoryOrder)
                   if isinstance(w.widget(), DataBookWindow) and not w.isHidden()]
        window = windows[-1] if windows else self.open_data_book()
        book = window.widget()
        [made] = book.receive_sheets([sheet], f"{sheet.name} sent from a window of curves")
        self.mdi.setActiveSubWindow(window)
        self.statusBar().showMessage(f"{len(titles) - len(x_columns)} curve(s) of {widget.dataset.name} sent to "
                                     f"{book.book.name} ▸ {made.name}", 8000)
        return book

    # ------------------------------------------------------------------ edit
    def active_data_window(self) -> DataWindow | None:
        # currentSubWindow, unlike activeSubWindow, stays set while the program is not in focus.
        window = self.mdi.currentSubWindow()
        widget = window.widget() if window else None
        return widget if isinstance(widget, DataWindow) else None

    def _update_edit_actions(self, *_args) -> None:
        window = self.active_data_window()
        for action in [*self.copy_actions, self.act_save_as, self.act_data_table, self.act_rename_window]:
            action.setEnabled(window is not None)
        if self.active_book() is not None:  # (a data book: its cells copied, its name changed)
            for action in (self.act_copy, self.act_copy_data, self.act_rename_window):
                action.setEnabled(True)
        self.act_batch_export.setEnabled(bool(self.batch_export_windows()))
        self.act_export_video.setEnabled(window is not None and frame_source(window) is not None)
        # Only windows with a map (image, grid, line spectroscopy) have a colour scale bar.
        self.act_copy_scale_bar.setEnabled(window is not None and window.map_plot() is not None)
        self.act_paste_profile.setEnabled(isinstance(window, (ImageWindow, GridWindow, LineWindow))
                                          and self.profile_manager.copied is not None)

    def data_table_dialog(self) -> QtWidgets.QDialog | None:
        """Edit ▸ Data Table (user's wish): the numbers of the active window (:class:`.data_table.DataTableDialog`); the
        values typed on an image become a processing step of it, those of curves a new window."""
        widget = self.active_data_window()
        if widget is None:
            self.statusBar().showMessage("Select a data window first", 4000)
            return None
        try:
            dialog = DataTableDialog(widget, self)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Data Table", str(exc))
            return None
        self._last_data_table = dialog  # (for the tests)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return dialog
            step, dataset = dialog.step(), dialog.edited_dataset()
        finally:
            dialog.deleteLater()
        if step is not None:
            widget.apply_step(step)
            self._update_process_actions()
            self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)
        elif dataset is not None:
            self.add_data_window(dataset)
        return dialog

    def rename_window(self, name: str | None = None) -> bool:
        """Window ▸ Rename Window (user's wish): another name for the active window and its data (asked; ``name``: given
        instead).  False: nothing renamed.  A data book: the book's name."""
        book = self.active_book()
        if book is not None:
            if name is None:
                name, ok = QtWidgets.QInputDialog.getText(self, "Rename Window", "New name of the data book:",
                                                          QtWidgets.QLineEdit.EchoMode.Normal, book.book.name)
                if not ok:
                    return False
            name, old = name.strip(), book.book.name
            if not name or name == old:
                return False
            book.rename(name)
            self.statusBar().showMessage(f"“{old}” renamed “{name}”", 5000)
            return True
        widget = self.active_data_window()
        if widget is None:
            self.statusBar().showMessage("Select a data window first", 4000)
            return False
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(self, "Rename Window", "New name of the window and of its data:",
                                                      QtWidgets.QLineEdit.EchoMode.Normal, widget.dataset.name)
            if not ok:
                return False
        name = name.strip()
        if not name or name == widget.dataset.name:
            return False
        old = widget.dataset.name
        widget.rename(name)
        self.statusBar().showMessage(f"“{old}” renamed “{name}”", 5000)
        return True

    def export_video_dialog(self) -> Path | None:
        """File ▸ Export Video (user's wish): the frames of the active movie, or the maps of the active grid or QPI stack
        through its sweep, as an MP4, animated GIF or AVI (:class:`.video.ExportVideoDialog`).  The file, or None."""
        widget = self.active_data_window()
        if widget is None or frame_source(widget) is None:
            self.statusBar().showMessage("Export Video: select a movie, a grid spectroscopy or a QPI stack first", 5000)
            return None
        dialog = ExportVideoDialog(widget, self, store=self.settings)
        try:
            dialog.exec()
            path = dialog.path
        finally:
            dialog.deleteLater()
        if path is not None:
            self.statusBar().showMessage(f"Video written: {path}", 8000)
        return path

    def copy_scale_bar(self) -> None:
        """Edit ▸ Copy Scale Bar: the colour bar of the active window's map, as a vector picture."""
        widget = self.active_data_window()
        plot = widget.map_plot() if widget is not None else None
        if plot is None:
            self.statusBar().showMessage("Select a window with an image or a map first", 4000)
            return
        if not plot.colorbar_visible():
            self.statusBar().showMessage("Show the colour scale bar first (Image tool bar ▸ Colour Bar)", 5000)
            return
        dataset, state = widget.dataset, widget.view_state()
        try:
            kind = clipboard.copy_scale_bar(plot, plot.copy_areas()[1], self, plot.colorbar,
                                            lambda: clipboard.window_payload(dataset, state))
        except Exception as exc:  # shown to the user instead of only printed to the console
            QtWidgets.QMessageBox.warning(self, "Copy", f"Could not copy:\n{type(exc).__name__}: {exc}")
            return
        self.statusBar().showMessage(f"Copied the colour scale bar as {kind} to the clipboard (as tall as Copy Enhanced "
                                     f"Metafile With Scale: align their tops)", 6000)

    def copy_active(self, mode: str) -> None:
        """Edit ▸ Copy commands on the active data window.

        ``mode``: "map" (Copy), "scale" (Copy With Scale), "vector" (Copy
        Enhanced Metafile), "vector_scale" (Copy Enhanced Metafile With Scale) or
        "data" (Copy Data Matrix).  For STM/AFM maps, Copy and Copy Enhanced
        Metafile give the map alone (no axes, no colour bar; the metafile's scale
        bar vector graphics); Copy With Scale gives the plot as displayed (a
        picture), Copy Enhanced Metafile With Scale the map with its axes as vector
        graphics, without its colour bar (Copy Scale Bar).  Copy of a graph of
        curves also carries its numbers (:func:`.clipboard.copy_plot`).  Every
        copy also carries the window itself, for Edit ▸ Paste.  The marks of
        Localize acquisition (crosses, lines, boxes) are copied with an image,
        without the names of the files nor their handles.  A data book: its cells selected (Copy, Copy Data Matrix).
        """
        book = self.active_book()
        if book is not None:
            book.copy()
            return
        widget = self.active_data_window()
        plot = widget.active_plot() if widget is not None else None
        view = widget.picture_view() if widget is not None else None
        if plot is None and (view is None or mode == "data"):  # (a window of a 3D view alone: its picture)
            self.statusBar().showMessage("Select a data window first" if widget is None else
                                        "A 3D view has no numbers: Copy gives its picture", 4000)
            return
        dataset, state = widget.dataset, widget.view_state()
        frame = widget.parentWidget()  # the QMdiSubWindow around the data window
        if isinstance(frame, QtWidgets.QMdiSubWindow):
            state["window_size"] = [frame.width(), frame.height()]
        payload = lambda: clipboard.window_payload(dataset, state)  # noqa: E731  (built on demand)
        is_map = isinstance(plot, ImagePlot)
        view = widget.picture_view()
        shown = getattr(view, "picture_name", "3D view")  # (a 3D view, or the panels of a window of panels)
        if mode in ("vector", "vector_scale") and hasattr(view, "vector_parts"):  # the panels as vector graphics
            try:
                parts, size = view.vector_parts()
                kind = clipboard.copy_vector(plot, self, payload, parts, size, view.picture_at(*size))
            except Exception as exc:  # shown to the user instead of only printed to the console
                QtWidgets.QMessageBox.warning(self, "Copy", f"Could not copy:\n{type(exc).__name__}: {exc}")
                return
            self.statusBar().showMessage(f"Copied the {shown} as vector graphics ({kind}) to the clipboard", 6000)
            return
        if mode != "data" and view is not None:  # the 3D view (the panels), as shown
            image = view.picture()
            clipboard.copy_image(image, payload)
            self.statusBar().showMessage(f"Copied the {shown} ({image.width()}×{image.height()})", 6000)
            return
        try:
            if mode == "map" and is_map:
                image = plot.map_image(marks=True)
                clipboard.copy_image(image, payload)
                message = f"Copied the map ({image.width()}×{image.height()})"
            elif mode == "map":  # a graph: the picture, and the numbers
                image = clipboard.render_view(plot)
                text, description = widget.data_text(plot, digits=17, header=False)
                table = clipboard.text_table(text)
                if clipboard.copy_plot(image, table, payload):
                    message = (f"Copied the plot ({image.width()}×{image.height()}) and its numbers ({description}; "
                               f"spreadsheets paste the numbers, presentations and texts the picture)")
                else:
                    message = f"Copied the plot ({image.width()}×{image.height()}) as a picture"
                    if sys.platform == "win32":
                        message += " (too many numbers for a spreadsheet: use Copy Data Matrix)"
            elif mode == "scale":
                with self.localizations.copy_look(widget):
                    image = clipboard.render_view(plot)
                clipboard.copy_image(image, payload)
                message = f"Copied the plot ({image.width()}×{image.height()})"
            elif mode == "vector":  # the map alone (its scale bar vector graphics), or the graph
                kind = clipboard.copy_vector(plot, self, payload, *(plot.vector_map(marks=True) if is_map else ()))
                message = f"Copied the {'map' if is_map else 'plot'} as vector graphics ({kind})"
            elif mode == "vector_scale":  # the plot as displayed, with its axes (a map: without its colour bar)
                with self.localizations.copy_look(widget):
                    kind = clipboard.copy_vector(plot, self, payload, *(plot.vector_plot() if is_map else ()))
                message = f"Copied the {'map with its axes' if is_map else 'plot'} as vector graphics ({kind})"
            else:
                # Only the numbers (curves: no line with names/units, which the status bar shows)
                text, description = widget.data_text(plot, header=False)
                clipboard.copy_text(text, payload)
                message = f"Copied the {description}"
        except Exception as exc:  # shown to the user instead of only printed to the console
            QtWidgets.QMessageBox.warning(self, "Copy", f"Could not copy:\n{type(exc).__name__}: {exc}")
            return
        self.statusBar().showMessage(message + " to the clipboard", 6000)

    def _update_paste_action(self) -> None:
        self.act_paste.setEnabled(clipboard.window_on_clipboard())  # (without reading the clipboard)

    def paste_window(self) -> None:
        """Edit ▸ Paste: open the window copied here or in another running copy of the program."""
        data = clipboard.clipboard_window()
        if data is None:
            self.statusBar().showMessage("The clipboard holds no window of this program", 4000)
            return
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dataset, state = clipboard.read_window_payload(data)
            size = state.get("window_size")
            self.open_window_with_state(dataset, state, size=tuple(size) if size else None)
        except Exception as exc:  # shown to the user instead of only printed to the console
            QtWidgets.QMessageBox.warning(self, "Paste", f"Could not paste:\n{type(exc).__name__}: {exc}")
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Pasted {dataset.name}", 5000)

    def duplicate_window(self) -> QtWidgets.QMdiSubWindow | None:
        """Process ▸ Duplicate (Ctrl+D): the active data window again, in a new window "… (duplicate)": the same
        data, processing, colours, zoom, channel...  The new window has its own copy of the data and its own
        settings: changing or closing one window does not touch the other."""
        widget = self.active_data_window()
        if widget is None:
            self.statusBar().showMessage("Select a data window first", 4000)
            return None
        source = widget.parentWidget()  # the QMdiSubWindow around the data window
        dataset = copy.deepcopy(widget.dataset)  # (its arrays too: nothing shared with the original)
        dataset = dataclasses.replace(dataset, name=f"{widget.dataset.name} (duplicate)")
        state = copy.deepcopy(widget.view_state())
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            if isinstance(source, QtWidgets.QMdiSubWindow) and not (source.isMaximized() or source.isMinimized()):
                geometry = source.geometry().translated(28, 28)  # a little lower and to the right
                window = self.open_window_with_state(dataset, state, geometry=(geometry.x(), geometry.y(),
                                                                               geometry.width(), geometry.height()))
            else:
                window = self.open_window_with_state(dataset, state)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Duplicated in the new window “{dataset.name}”", 5000)
        return window

    # ------------------------------------------------------ zoom, multiple zoom
    def toggle_image_zoom(self) -> None:
        """Image tool bar ▸ Zoom: drag the area on the active image (Shift: a square); it opens in a new window.
        Zoom again, Esc, a right click or another window cancels."""
        if self._image_zoom is not None:
            kind = self._image_zoom[2]
            self._stop_image_zoom()
            if kind == "zoom":
                self.statusBar().showMessage("Zoom cancelled", 4000)
                return
        widget = self._image_for_zoom()
        if widget is not None:
            self._start_image_zoom(widget, [], "zoom")

    def multiple_zoom(self) -> None:
        """Image tool bar ▸ Multiple zoom: choose the images (SPM IMAGE Selection), then drag the area on the
        active one; the same area is shown on the others and each image opens zoomed in a new window."""
        if self._image_zoom is not None:
            kind = self._image_zoom[2]
            self._stop_image_zoom()
            if kind == "multiple_zoom":
                self.statusBar().showMessage("Multiple zoom cancelled", 4000)
                return
        widget = self._image_for_zoom()
        if widget is None:
            return
        images = [w.widget() for w in self.data_windows() if isinstance(w.widget(), ImageWindow)]
        dialog = CurveSelectionDialog(images, self, minimum=1, title="SPM IMAGE Selection", action="zoom together",
                                      noun="images", selected=[widget],
                                      hint="Click the images to zoom together (the active one, chosen, is where the "
                                           "area is drawn); click again to leave one out.")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                self._update_process_actions()
                return
            chosen = dialog.selected_windows()
        finally:
            dialog.deleteLater()
        others = [w for w in chosen if w is not widget and not any(w.plot.log_axes())]  # (drawn on in linear axes)
        for other in others:
            if other.view_mode == "3d":
                other.set_view_mode("2d")
        self.mdi.setActiveSubWindow(widget.parentWidget())
        self._start_image_zoom(widget, others, "multiple_zoom")

    def _image_for_zoom(self) -> "ImageWindow | GridWindow | LineWindow | None":
        widget = self.active_data_window()
        if not isinstance(widget, (ImageWindow, GridWindow, LineWindow)):
            self.statusBar().showMessage("Select an image window first", 4000)
            self._update_process_actions()
            return None
        if getattr(widget, "view_mode", "2d") == "3d":  # the area is drawn on the top view
            widget.set_view_mode("2d")
        if isinstance(widget, GridWindow) and widget.is_expanded():  # (a grid: on its map)
            self.toggle_expanded()
        if not self._linear_map(widget.map_plot(), "Zoom / Profile"):
            self._update_process_actions()
            return None
        return widget

    def _start_image_zoom(self, widget: "ImageWindow | GridWindow", others: list, kind: str) -> None:
        self._stop_local_plane()
        self._stop_profile()
        self._stop_extremes()
        self._stop_grid_selection()
        rect, unit = widget.frame()
        followers = [(other.plot, zoom_mapping(rect, unit, *other.frame())) for other in others]
        selection = ZoomSelection(widget.map_plot(), followers, self)
        selection.finished.connect(lambda regions, w=widget, o=list(others): self._zoom_drawn(w, o, regions))
        selection.cancelled.connect(self._zoom_cancelled)
        selection.hint.connect(lambda text: self.statusBar().showMessage(text, 20000))
        self._image_zoom = (widget, selection, kind)
        self._update_process_actions()
        together = f" (and the same area on {len(others)} other image{'s' if len(others) > 1 else ''})" if others else ""
        self.statusBar().showMessage(f"Zoom: drag the area over the image with the left mouse button{together} (its "
                                     "size is shown as you drag); Shift: a square; Esc or a right click cancels", 20000)
        self._mouse_onto_image(widget, widget.map_plot())

    def _mouse_onto_image(self, widget, plot: ImagePlot) -> None:
        """A mouse tool begins on an image (Zoom, Multiple zoom, Profile, Multiple profile, Find Maximum and Minimum,
        Data readout, Local plane, Fit 2nd (local), Polynomial fit (local), Remove Spots):
        its window comes forward, active, and the mouse pointer goes onto the middle of the image as shown, ready to
        draw."""
        frame = widget.parentWidget()
        if isinstance(frame, QtWidgets.QMdiSubWindow):
            if frame.isMinimized():
                frame.showNormal()
                QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
            self.mdi.setActiveSubWindow(frame)
        plot.setFocus(QtCore.Qt.FocusReason.OtherFocusReason)  # (Esc ends the tool at once)
        shown = plot.image.sceneBoundingRect().intersected(plot.plot.vb.sceneBoundingRect())
        if shown.isEmpty():
            return
        QtGui.QCursor.setPos(plot.viewport().mapToGlobal(plot.mapFromScene(shown.center())))

    def _stop_image_zoom(self) -> None:
        if self._image_zoom is not None:
            _widget, selection, _kind = self._image_zoom
            self._image_zoom = None
            selection.stop()
            selection.deleteLater()
        for key in ("zoom", "multiple_zoom"):
            self.process_actions[key].setChecked(False)

    def _zoom_cancelled(self) -> None:
        self._stop_image_zoom()
        self.statusBar().showMessage("Zoom cancelled", 4000)

    def _zoom_drawn(self, widget: ImageWindow, others: list, regions: list) -> list:
        """The area drawn: each image's part in a new window "… (zoom)", the same channel and colours (the
        colours spread over the zoomed values), a little lower and to the right of its image."""
        self._stop_image_zoom()
        windows = []
        by_plot = {id(plot): region for plot, region in regions}
        for source in [widget, *others]:
            region = by_plot.get(id(source.map_plot()))
            if region is None:  # (Multiple zoom: an image the area does not reach)
                continue
            windows.append(self._zoomed_window(source, region))
        skipped = len(others) + 1 - len(windows)
        message = f"Zoom: {len(windows)} new window{'s' if len(windows) > 1 else ''}"
        if skipped:
            message += f" ({skipped} image{'s' if skipped > 1 else ''} outside the area left out)"
        self.statusBar().showMessage(message, 6000)
        return windows

    def _zoomed_window(self, source, region: list, adjust=None) -> QtWidgets.QMdiSubWindow:
        """The part ``region`` ([row0, row1, col0, col1]) of the image, grid or line of ``source`` in a new window "…
        (zoom)" — Zoom, Multiple zoom, Centred zoom, Polygon zoom —, a little lower and to the right of its window;
        ``adjust(dataset) -> dataset``: what is changed before it opens (Polygon zoom: the pixels outside the shape)."""
        frame = source.parentWidget()
        if isinstance(source, LineWindow):  # its spectra and sweep points in the area, as displayed
            dataset, state = source.zoomed(region)
        elif isinstance(source, GridWindow):  # the spectra of the area as a new grid, shown as this one
            dataset, state = source.zoom_dataset(region), copy.deepcopy(source.view_state())
            for key in ("map", "expanded"):
                state.pop(key, None)
        else:
            dataset = source.zoom_dataset(region)
            state = {"channel": source.combo_channel.currentIndex(), "colormap": source.colormap_name,
                     "palette": colormaps.colormap_state(source.colormap_name), "processing": [],
                     "reverse": source.reversed_colours}
        if adjust is not None:
            dataset = adjust(dataset)
        geometry = None
        if isinstance(frame, QtWidgets.QMdiSubWindow) and not (frame.isMaximized() or frame.isMinimized()):
            moved = frame.geometry().translated(28, 28)
            geometry = (moved.x(), moved.y(), moved.width(), moved.height())
        return self.open_window_with_state(dataset, state, geometry=geometry)

    def centred_zoom(self) -> CentredZoomDialog | None:
        """Image tool bar ▸ Zoom ▸ Centred Zoom (user's wish, :mod:`.centred_zoom`): a window to type the size of the
        area (X and Y) and its centre — the image's at first, or clicked on the image —, symmetric or each side its
        own; OK or Apply opens it in a new window as Zoom does (:meth:`_zoom_drawn`) — on images and movies, grid, QPI
        and gate imaging maps, line, gate dependent STS and dispersion maps.  The window stays beside its image (not
        modal: the centre can be clicked) until closed; the tool again on that image brings it forward."""
        self._stop_image_zoom()
        widget = self._image_for_zoom()
        if widget is None:
            return None
        if widget.map_plot().data is None:
            self.statusBar().showMessage("Centred zoom: the window shows no image", 4000)
            return None
        old = self._centred_zoom
        if old is not None:
            try:
                if old.window is widget and old.isVisible():
                    old.raise_()
                    old.activateWindow()
                    return old
                old.close()
            except RuntimeError:  # (closed meanwhile)
                pass
            self._centred_zoom = None
        self._stop_local_plane()
        self._stop_profile()
        self._stop_extremes()
        self._stop_grid_selection()
        dialog = CentredZoomDialog(widget, self, busy=lambda plot: self._mouse_tool_on(plot, centred=False))
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.zoom.connect(lambda region, w=widget: self._centred_zoom_taken(w, region))
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 15000))
        dialog.finished.connect(lambda *_args, d=dialog: self._centred_zoom_closed(d))
        self._centred_zoom = dialog
        dialog.show()
        self._place_beside(dialog, widget)
        self.statusBar().showMessage("Centred zoom: type the size and the centre of the area — or drag the dashed area "
                                     "on the image, or click its centre there —, then OK or Apply", 10000)
        return dialog

    def polygon_zoom(self) -> ShapeZoomDialog | None:
        """Image tool bar ▸ Zoom ▸ Polygon Zoom (user's wish, :mod:`.shape_zoom`): a window to choose a shape — circle,
        ellipse, rectangle, regular polygon, star — its centre, size, sides and angle (or drag it on the image);
        OK or Apply opens the part of the image inside it in a new window, the pixels outside without data (or zero,
        or the mean inside).  On images and movies and on the maps of grids (QPI, gate imaging: the spectra inside);
        not on line maps nor on maps whose X and Y are not in one unit.  One window at a time, beside its image."""
        self._stop_image_zoom()
        widget = self._image_for_zoom()
        if widget is None:
            return None
        if isinstance(widget, LineWindow):
            self.statusBar().showMessage("Polygon zoom: on images and on the maps of grids — a line spectroscopy's map "
                                         "(distance × sweep) has Zoom and Centred zoom", 8000)
            return None
        plot = widget.map_plot()
        if plot.data is None:
            self.statusBar().showMessage("Polygon zoom: the window shows no image", 4000)
            return None
        if not same_units(plot):
            (_, x_unit), (_, y_unit) = plot.labels["x"], plot.labels["y"]
            self.statusBar().showMessage(f"Polygon zoom: the image's X and Y are not in one unit ({x_unit or 'none'}, "
                                         f"{y_unit or 'none'}): a shape would not keep its proportions — use Zoom or "
                                         "Centred zoom", 8000)
            return None
        old = self._shape_zoom
        if old is not None:
            try:
                if old.window is widget and old.isVisible():
                    old.raise_()
                    old.activateWindow()
                    return old
                old.close()
            except RuntimeError:  # (closed meanwhile)
                pass
            self._shape_zoom = None
        self._stop_local_plane()
        self._stop_profile()
        self._stop_extremes()
        self._stop_grid_selection()
        dialog = ShapeZoomDialog(widget, self, busy=lambda p: self._mouse_tool_on(p, centred=False),
                                 spectra=isinstance(widget, GridWindow))
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.zoom.connect(lambda region, mask, fill, text, w=widget: self._shape_zoom_taken(w, region, mask, fill,
                                                                                              text))
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 15000))
        dialog.finished.connect(lambda *_args, d=dialog: self._shape_zoom_closed(d))
        self._shape_zoom = dialog
        dialog.show()
        self._place_beside(dialog, widget)
        self.statusBar().showMessage("Polygon zoom: choose the shape and its numbers — drag it on the image (its edge: "
                                     "larger or smaller) —, then OK or Apply", 10000)
        return dialog

    def _shape_zoom_taken(self, widget, region: list, mask, fill: str, text: str) -> QtWidgets.QMdiSubWindow | None:
        """Polygon zoom: OK or Apply — the bounding box ``region`` of the shape in a new window, as Zoom opens it, the
        pixels outside the shape (``mask``: inside) without data, zero or the mean inside (``fill``; a grid: its spectra
        there without data); the shape written in its processing notes and its name ("… (circle zoom)")."""
        note = shape_note(text, fill)
        kind = text.split(",")[0]

        def adjust(dataset):
            channels = []
            for channel in dataset.channels:
                meta = dict(channel.meta)
                meta["Processing"] = " → ".join(part for part in (meta.get("Processing", ""), note) if part)
                channels.append(dataclasses.replace(channel, data=fill_outside(channel.data, mask, fill), meta=meta))
            name = dataset.name[:-len(" (zoom)")] if dataset.name.endswith(" (zoom)") else dataset.name
            return dataclasses.replace(dataset, name=f"{name} ({kind} zoom)", channels=channels)
        try:
            window = self._zoomed_window(widget, region, adjust)
        except RuntimeError:  # (its image was closed)
            return None
        self.statusBar().showMessage(f"Polygon zoom: {note} — a new window", 6000)
        return window

    def _shape_zoom_closed(self, dialog) -> None:
        if self._shape_zoom is dialog:
            self._shape_zoom = None

    def _centred_zoom_taken(self, widget, region: list) -> list:
        """Centred zoom: OK or Apply — the area opens in a new window, as with Zoom."""
        try:
            plot = widget.map_plot()
        except RuntimeError:  # (its image was closed)
            return []
        return self._zoom_drawn(widget, [], [(plot, region)])

    def _centred_zoom_closed(self, dialog) -> None:
        if self._centred_zoom is dialog:
            self._centred_zoom = None

    # --------------------------------------------------- profile, multiple profile
    def toggle_profile(self) -> None:
        """Image tool bar ▸ Profile: click lines on the active image (start, then end; Shift: horizontal or
        vertical); each line's profile opens in a new window next to the image, and its line stays on the image
        while that window is open.  Profile again, Esc, a right click or another window ends."""
        if self._profile is not None:
            kind = self._profile[2]
            self._stop_profile()
            if kind == "profile":
                self.statusBar().showMessage("Profile ended", 4000)
                return
        widget = self._image_for_zoom()
        if widget is not None:
            self._start_profile(widget, [], "profile")

    def multiple_profile(self) -> None:
        """Image tool bar ▸ Multiple profile: choose the images (SPM IMAGE Selection), then click lines on the
        active one; each line is shown on the others too, and each image's profile opens in its own window."""
        if self._profile is not None:
            kind = self._profile[2]
            self._stop_profile()
            if kind == "multiple_profile":
                self.statusBar().showMessage("Multiple profile ended", 4000)
                return
        widget = self._image_for_zoom()
        if widget is None:
            return
        images = [w.widget() for w in self.data_windows() if isinstance(w.widget(), ImageWindow)]
        dialog = CurveSelectionDialog(images, self, minimum=1, title="SPM IMAGE Selection",
                                      action="profile together", noun="images", selected=[widget],
                                      hint="Click the images to take the same profiles from (the active one, chosen, "
                                           "is where the lines are drawn); click again to leave one out.")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                self._update_process_actions()
                return
            chosen = dialog.selected_windows()
        finally:
            dialog.deleteLater()
        others = [w for w in chosen if w is not widget and not any(w.plot.log_axes())]  # (drawn on in linear axes)
        for other in others:
            if other.view_mode == "3d":
                other.set_view_mode("2d")
        self.mdi.setActiveSubWindow(widget.parentWidget())
        self._start_profile(widget, others, "multiple_profile")

    def _start_profile(self, widget: "ImageWindow | GridWindow | LineWindow", others: list, kind: str) -> None:
        self._stop_local_plane()
        self._stop_image_zoom()
        self._stop_extremes()
        self._stop_grid_selection()
        rect, unit = widget.frame()
        plot = widget.map_plot()
        followers = [(other.map_plot(), zoom_mapping(rect, unit, *other.frame())) for other in others]
        selection = ProfileSelection(plot, followers, self,
                                     colour=representation.current().active_profile_colour,
                                     defer=lambda position, p=plot: self.profile_manager.hit(p, position)
                                     is not None)  # (the lines drawn: dragged, right-clicked)
        selection.drawn.connect(lambda lines, w=widget, o=list(others): self._profile_drawn(w, o, lines))
        selection.ended.connect(self._profile_ended)
        selection.hint.connect(lambda text: self.statusBar().showMessage(text, 20000))
        self._profile = (widget, selection, kind)
        self._update_process_actions()
        together = f" (and the same line on {len(others)} other image{'s' if len(others) > 1 else ''})" if others else ""
        self.statusBar().showMessage(f"Profile: click the start of the line on the image, then its end{together}; "
                                     "Shift: horizontal or vertical; Esc or a right click ends", 20000)
        self._mouse_onto_image(widget, plot)

    def _stop_profile(self) -> None:
        if self._profile is not None:
            _widget, selection, _kind = self._profile
            self._profile = None
            selection.stop()
            selection.deleteLater()
        for key in ("profile", "multiple_profile"):
            if key in self.process_actions:
                self.process_actions[key].setChecked(False)

    def _profile_ended(self) -> None:
        self._stop_profile()
        self.statusBar().showMessage("Profile ended", 4000)

    def _profile_drawn(self, widget: "ImageWindow | GridWindow | LineWindow", others: list, lines: list) -> list:
        """A line drawn: each image's profile along it in a new window "Profile n from …" next to the image (a grid's
        or a line spectroscopy's map too).  The line stays on the image (numbered) until that window is closed, and
        can be edited there (drag its points, right click: :mod:`.profiles`); the lines of one Multiple profile are
        edited together.  The image stays active, ready for the next line; the arrow keys move the line drawn on it
        (user's wish; the others of a Multiple profile with it).  Settings ▸ Profile: autotile after Multiple
        profile."""
        windows = []
        by_plot = {id(plot): (start, end) for plot, start, end in lines}
        group: list = []  # (the profiles of one line of Multiple profile: edited together)
        drawn = None  # (the profile on the image the line was drawn on)
        for source in [widget, *others]:
            line = by_plot.get(id(source.map_plot()))
            if line is None:
                continue
            try:
                profile = self.profile_manager.create(source, list(line), group)
            except RuntimeError:  # (an image closed meanwhile)
                continue
            if profile is not None:  # (Multiple profile: None for an image the line misses)
                windows.append(profile.window)
                drawn = drawn or (profile if source is widget else None)
        if drawn is not None:
            self.profile_manager.choose(drawn)  # (not the last image's line: the arrow keys on this image move it)
        if representation.current().autotile_profiles and self._profile is not None \
                and self._profile[2] == "multiple_profile":
            self.tile_windows(vertical=True)  # (Window ▸ Tile Vertically: the images and their profiles side by side)
        frame = widget.parentWidget()
        if isinstance(frame, QtWidgets.QMdiSubWindow) and self._profile is not None:
            self.mdi.setActiveSubWindow(frame)  # ready for the next line
            try:
                widget.map_plot().setFocus(QtCore.Qt.FocusReason.OtherFocusReason)  # (the arrow keys at once)
            except RuntimeError:
                pass
        skipped = len(others) + 1 - len(windows)
        message = (f"Profile: {len(windows)} new window{'s' if len(windows) > 1 else ''} — the arrow keys move "
                   "the line (Shift: ten pixels); click the next line, or Esc / a right click to end")
        if skipped:
            message += f" ({skipped} image{'s' if skipped > 1 else ''} the line misses left out)"
        self.statusBar().showMessage(message, 10000)
        return windows

    def _open_profile_window(self, image: ImageWindow, dataset) -> QtWidgets.QMdiSubWindow:
        """A profile's window (for the profile manager): next to its image, the graph alone (the side panel can be
        dragged out); opening it does not end the Profile tool on the image."""
        self._placing_profiles = True
        try:
            window = self.add_data_window(dataset)
            geometry = self._beside(image, window)
            if geometry is not None:
                window.setGeometry(*geometry)
            window.widget().set_side_panel(False)
        finally:
            self._placing_profiles = False
        return window

    def _mouse_tool_on(self, plot, centred: bool = True) -> bool:
        """Another mouse tool uses ``plot`` (zoom, local plane, a profile line begun; ``centred``: also the centre of
        Centred zoom clicked on it): the profile lines already drawn are then left alone."""
        if self._image_zoom is not None and (self._image_zoom[0].map_plot() is plot
                                             or any(p is plot for p, _ in self._image_zoom[1].followers)):
            return True
        if self._local_plane is not None and self._local_plane[0].plot is plot:
            return True
        if self._extremes is not None and self._extremes[0].map_plot() is plot:
            return True
        if self._grid_selection is not None and self._grid_selection[0].map is plot:
            return True
        if centred and self._centred_zoom is not None and self._centred_zoom.picking(plot):  # (its centre clicked)
            return True
        return self._profile is not None and self._profile[1].pending()

    def paste_profile(self) -> None:
        """Edit ▸ Paste Profile (Ctrl+Shift+V): the line copied (right click on a profile ▸ Copy profile) on the
        active image (or the map of a grid or a line spectroscopy), with its profile in a new window."""
        widget = self.active_data_window()
        if not isinstance(widget, (ImageWindow, GridWindow, LineWindow)):
            self.statusBar().showMessage("Select an image window first", 4000)
            return
        if getattr(widget, "view_mode", "2d") == "3d":
            widget.set_view_mode("2d")
        if isinstance(widget, GridWindow) and widget.is_expanded():  # (a grid: on its map)
            self.toggle_expanded()
        if not self._linear_map(widget.map_plot(), "Paste profile"):
            return
        self.profile_manager.paste(widget)
        frame = widget.parentWidget()
        if isinstance(frame, QtWidgets.QMdiSubWindow):
            self.mdi.setActiveSubWindow(frame)

    def localize_acquisition(self) -> bool:
        """Process ▸ Localize Acquisition: where the curves, the line or the grid spectroscopy of the active window
        were measured, drawn on an image of the sample chosen among the open image windows (:mod:`.localize`):
        crosses, the line as a profile, or a box to edit.  True if drawn."""
        widget = self.active_data_window()
        if not isinstance(widget, (SpectrumWindow, GridWindow, LineWindow)):
            self.statusBar().showMessage("Select a window of curves, a grid or a line spectroscopy first", 4000)
            return False
        title = "Localize acquisition"
        acquisition = self.localizations.acquisition_of(widget)
        if acquisition is None:
            QtWidgets.QMessageBox.information(
                self, title, f"{widget.dataset.name} does not say where it was measured: its file keeps no tip "
                "position (e.g. curves converted from another file format, or curves made from others: open the "
                "original files instead).")
            return False
        images = [w for w in self.image_windows() if not any(w.plot.log_axes())]  # (marks in linear axes)
        if not images:
            QtWidgets.QMessageBox.information(self, title, "Open an image of the sample first (topography, current, "
                                                           "dI/dV...; not on a log10 scale): the acquisition is "
                                                           "drawn on it.")
            return False
        dialog = LocalizeDialog(widget.dataset.name, acquisition, images, prefer=linked_image(widget.dataset),
                                folder=Path(widget.dataset.source_path).parent, parent=self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            image = dialog.chosen()
        finally:
            dialog.deleteLater()
        if image is None:
            return False
        if image.view_mode == "3d":
            image.set_view_mode("2d")
        if self.localizations.localize(widget, image) is None:
            self.statusBar().showMessage(f"{image.dataset.name} does not show where {widget.dataset.name} was "
                                         "measured", 6000)
            return False
        frame = image.parentWidget()
        if isinstance(frame, QtWidgets.QMdiSubWindow):
            self.mdi.setActiveSubWindow(frame)
        return True

    def delete_on_map(self) -> bool:
        """The Delete key on the active window's map: a text chosen on it (Image drawn settings ▸ Texts) goes — on a
        graph of curves, the text or arrow chosen on it (clicked), or its legend chosen leaves the graph until its Show
        legend button brings it back; else, on an image, its localization under the mouse
        leaves it (:meth:`.LocalizationManager.delete`); else the profile chosen on the map — the active one, drawn in
        the active profile colour: drawn, clicked or dragged last — goes with its window (as Remove profile); else the
        image's localization drawn or clicked last.  True if something went."""
        plot = self.active_map()
        if plot is not None and plot.remove_chosen_text():
            return True
        widget = self.active_data_window()
        if widget is not None and any(remove_chosen_annotation(graph) or remove_chosen_legend(graph)
                                      for graph in widget.curve_plots()):
            return True
        if widget is None or (isinstance(widget, ImageWindow) and widget.view_mode == "3d"):
            return False
        image = isinstance(widget, ImageWindow)
        if image and self.localizations.delete(widget, fallback=False) is not None:
            return True
        if self.delete_chosen_profile(widget):
            return True
        return image and self.localizations.delete(widget) is not None

    def delete_chosen_profile(self, widget) -> bool:
        """The profile chosen on the map of ``widget`` (the active one) removed with its window — the line of a
        localized line spectroscopy through its localization.  False if the map has none chosen."""
        manager = self.profile_manager
        profile = manager.active
        if profile is None or profile not in manager.profiles or profile.image is not widget:
            return False
        localization = next((loc for loc in self.localizations.on(widget) if loc.profile is profile), None)
        if localization is not None:
            self.localizations.remove(localization, profile=True)
        else:
            manager.remove(profile)
        self.statusBar().showMessage(f"Removed Profile {profile.number} from {widget.dataset.name} (its window "
                                     "closed)", 6000)
        return True

    def _beside(self, image: ImageWindow, window: QtWidgets.QMdiSubWindow) -> tuple[int, int, int, int] | None:
        """Where a profile window opens: right of its image (left if there is no room), level with its top, at the
        size of every window of curves (user's wish); each further profile of the image a little lower and to the
        right."""
        frame = image.parentWidget()
        if not isinstance(frame, QtWidgets.QMdiSubWindow) or frame.isMaximized() or frame.isMinimized() \
                or window.isMaximized():
            return None
        box = frame.geometry()
        area = self.mdi.viewport().size()
        width, height = self._opening_size(window, window.widget()).toTuple()
        shift = 24 * ((image.profile_count - 1) % 6)
        x = box.right() + 4
        if x + width > area.width() and box.left() - width - 4 >= 0:
            x = box.left() - width - 4 - shift
        else:
            x = min(x + shift, max(0, area.width() - width))
        y = min(box.top() + shift, max(0, area.height() - height))
        return x, y, width, height

    # ------------------------------------------------------------------- 2D FFT
    def fft_dialog(self) -> FFTFilterDialog | None:
        """Image tool bar ▸ 2D FFT: the 2D FFT filter window of the active image, line spectroscopy map as shown, or
        map of a grid at the sweep value shown (user's wish) — opened beside its window (side by side, user's wish),
        following it (its picture, cursor and zoom); its Create Window buttons open the transforms and the filtered
        image as windows."""
        widget = self.active_data_window()
        if not isinstance(widget, (ImageWindow, LineWindow, GridWindow)):
            self.statusBar().showMessage("Select an image window first", 4000)
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dialog = FFTFilterDialog(widget, self)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "2D FFT", str(exc))
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text))
        dialog.show()
        self._place_beside(dialog, widget)
        self.statusBar().showMessage("2D FFT: Measure — k and λ under the mouse; Filter — drag around the spots to "
                                     "keep or remove (Ctrl: a rectangle), right-click applies", 10000)
        return dialog

    @staticmethod
    def _place_beside(dialog: QtWidgets.QWidget, widget: QtWidgets.QWidget) -> None:
        """A tool's window opened beside the data window ``widget`` (user's wish: the image and its 2D FFT side by
        side): right of it, else left of it, level with its top, on its screen."""
        frame = widget.parentWidget() if isinstance(widget.parentWidget(), QtWidgets.QMdiSubWindow) else widget
        screen = frame.screen() or QtGui.QGuiApplication.primaryScreen()
        if screen is None:
            return
        box = QtCore.QRect(frame.mapToGlobal(QtCore.QPoint(0, 0)), frame.size())
        dialog.move(beside(box, dialog.frameGeometry().size(), screen.availableGeometry()))

    # ------------------------------------- redimension, merge, mirror, rotate, recalibrate
    def _active_image(self) -> ImageWindow | None:
        widget = self.active_data_window()
        if not isinstance(widget, ImageWindow):
            self.statusBar().showMessage("Select an image window first", 4000)
            return None
        return widget

    @staticmethod
    def _image_proportions(dialog: QtWidgets.QWidget, widget) -> QtWidgets.QWidget:
        """The pictures of a tool's window ``dialog`` in the proportions of the map of ``widget`` (its data points as
        that window shows them: not squashed when they are not square); ``dialog`` itself is returned."""
        plot = widget.map_plot() if hasattr(widget, "map_plot") else None
        set_pixel_aspect(dialog, plot.pixel_aspect() if plot is not None else 1.0)
        return dialog

    def image_windows(self) -> list[ImageWindow]:
        """The image windows of the workspace, in the order they were opened."""
        return [w.widget() for w in self.data_windows() if isinstance(w.widget(), ImageWindow)]

    def _open_derived(self, source: ImageWindow | LineWindow, dataset, keep_channel: bool = True,
                      state: dict | None = None) -> QtWidgets.QMdiSubWindow:
        """A new window for ``dataset`` made from ``source``'s image (Redimension, Merge, Mirror...): the same
        channel and colours (spread over the new values), a little lower and to the right of ``source``.
        ``state``: the new window's display instead (a line spectroscopy's)."""
        if state is None:
            state = {"channel": source.combo_channel.currentIndex() if keep_channel else 0,
                     "colormap": source.colormap_name, "palette": colormaps.colormap_state(source.colormap_name),
                     "processing": [], "reverse": source.reversed_colours}
        frame = source.parentWidget()
        geometry = None
        if isinstance(frame, QtWidgets.QMdiSubWindow) and not (frame.isMaximized() or frame.isMinimized()):
            moved = frame.geometry().translated(28, 28)
            geometry = (moved.x(), moved.y(), moved.width(), moved.height())
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            window = self.open_window_with_state(dataset, state, geometry=geometry)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Opened “{dataset.name}”", 6000)
        return window

    def redimension_image_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Redimension: a new number of rows and columns (Keep aspect ratio), in a new window.  A
        line spectroscopy: its map's, i.e. other numbers of spectra and sweep points; a grid: other numbers of
        points (its spectra interpolated or averaged)."""
        if isinstance(self.active_data_window(), LineWindow):
            return self._redimension_line(self.active_data_window())
        if isinstance(self.active_data_window(), GridWindow):
            return self._redimension_grid(self.active_data_window())
        widget = self._active_image()
        if widget is None:
            return None
        ds: ImageData = widget.dataset
        rows, cols = ds.shape
        sizes = (ds.x_size, ds.y_size) if not ds.axes else (0.0, 0.0)
        dialog = RedimensionImageDialog(rows, cols, *sizes, parent=self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            new_rows, new_cols = dialog.new_size()
        finally:
            dialog.deleteLater()
        if (new_rows, new_cols) == (rows, cols):
            self.statusBar().showMessage("Redimension: the same number of rows and columns, nothing to do", 5000)
            return None
        return self._open_derived(widget, redimensioned_image(widget, new_rows, new_cols))

    def _redimension_line(self, widget: LineWindow) -> QtWidgets.QMdiSubWindow | None:
        rows, cols = widget.map_plot().data.shape
        dialog = RedimensionImageDialog(rows, cols, parent=self)  # (no "By image amplitude": X and Y differ)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            new_rows, new_cols = dialog.new_size()
        finally:
            dialog.deleteLater()
        if (new_rows, new_cols) == (rows, cols):
            self.statusBar().showMessage("Redimension: the same number of rows and columns, nothing to do", 5000)
            return None
        dataset, state = widget.redimensioned(new_rows, new_cols)
        return self._open_derived(widget, dataset, state=state)

    def _redimension_grid(self, widget: GridWindow) -> QtWidgets.QMdiSubWindow | None:
        """Redimension of a grid: other numbers of rows and columns of points over the same frame, as displayed (e.g.
        calibrated in siemens), in a new grid window shown as this one."""
        ds: GridData = widget.dataset
        rows, cols, _n = ds.shape
        sizes = (ds.x_size, ds.y_size) if ds.x_size > 0 and ds.y_size > 0 else (0.0, 0.0)
        dialog = RedimensionImageDialog(rows, cols, *sizes, parent=self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            new_rows, new_cols = dialog.new_size()
        finally:
            dialog.deleteLater()
        if (new_rows, new_cols) == (rows, cols):
            self.statusBar().showMessage("Redimension: the same number of rows and columns, nothing to do", 5000)
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)  # (every spectrum resampled)
        try:
            dataset, state = widget.redimensioned(new_rows, new_cols)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        return self._open_derived(widget, dataset, state=state)  # (its graph's look, units too, in the state)

    def mirror_image(self, kind: str) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Horizontal mirror (left ↔ right) / Vertical mirror (top ↔ bottom), in a new window.  A grid:
        a new grid mirrored (its spectra, tip positions and topography); a QPI stack: a new stack, its line cut mirrored
        too (in q-space about q = 0); a line or a gate map: a new line or gate window, its spectra (or the points of
        each) in the other order — as displayed, shown as the window is."""
        active = self.active_data_window()
        if isinstance(active, (GridWindow, LineWindow)):
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)  # (every spectrum copied)
            try:
                dataset, state = active.mirrored(kind)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            return self._open_derived(active, dataset, state=state)
        widget = self._active_image()
        return self._open_derived(widget, mirrored_image(widget, kind)) if widget is not None else None

    def rotate_image(self, degrees: float, expand: bool = True, fill: str = "none") -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Rotate +90° / −90° / 180°: the image turned (counter-clockwise for positive angles)
        about its centre, in a new window.  A line spectroscopy turns by a quarter turn only: its axes swap (the
        cuts too), in a new window."""
        if isinstance(self.active_data_window(), LineWindow):
            widget = self.active_data_window()
            if quarter_turns(degrees) not in (1, 3):
                QtWidgets.QMessageBox.information(self, "Rotate", "A line spectroscopy map turns by +90° or −90° "
                                                                  "only: its axes swap")
                return None
            dataset, state = widget.turned(degrees)
            return self._open_derived(widget, dataset, state=state)
        if isinstance(self.active_data_window(), GridWindow):  # a grid: every map turned (user's wish), a new grid
            widget = self.active_data_window()
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)  # (every map turned)
            try:
                dataset, state = widget.rotated(degrees, expand, fill)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            return self._open_derived(widget, dataset, state=state)
        widget = self._active_image()
        if widget is None:
            return None
        try:
            dataset = rotated_image(widget, degrees, expand, fill)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Rotate", str(exc))
            return None
        return self._open_derived(widget, dataset)

    def rotate_image_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Rotate by an angle: the direction and the angle (and what is kept), with a preview — of an
        image, or of a grid (its map shown: every map turned, user's wish)."""
        active = self.active_data_window()
        widget = active if isinstance(active, GridWindow) else self._active_image()
        if widget is None:
            return None
        ds = widget.dataset
        rows, cols = ds.shape[:2]
        pixel = (ds.y_size / rows, ds.x_size / cols) if not getattr(ds, "axes", None) and ds.x_size > 0 \
            and ds.y_size > 0 else (1.0, 1.0)
        data = widget.processed_data() if isinstance(widget, GridWindow) else widget.displayed_data()
        dialog = RotateDialog(data, pixel, widget.colormap_name, widget.reversed_colours, self,
                              degrees=self.settings.value("rotate/degrees", 45.0, type=float),
                              expand=str(self.settings.value("rotate/expand", "true")).lower() == "true",
                              fill=self.settings.value("rotate/fill", "none", type=str))
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            degrees, expand, fill = dialog.degrees(), dialog.expand(), dialog.fill()
        finally:
            dialog.deleteLater()
        self.settings.setValue("rotate/degrees", degrees)
        self.settings.setValue("rotate/expand", expand)
        self.settings.setValue("rotate/fill", fill)  # (the empty corners: filled or not, the user's choice)
        if degrees % 360 == 0:
            self.statusBar().showMessage("Rotate: an angle of 0°, nothing to do", 5000)
            return None
        return self.rotate_image(degrees, expand, fill)

    def symmetrize_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Rotate ▸ Symmetrize (user's wish): the symmetry, its mirror line and centre, with a preview;
        the symmetrized image in a new window."""
        widget = self._active_image()
        if widget is None:
            return None
        ds: ImageData = widget.dataset
        dialog = SymmetrizeDialog(widget.displayed_data(), pixel_of(ds), widget.colormap_name,
                                  widget.reversed_colours, origin_pixel(ds), self, kind=self.settings.value("symmetrize/kind", "c6", type=str),
                                  mirror_angle=self.settings.value("symmetrize/mirror", 0.0, type=float))
        self._last_symmetrize_dialog = dialog  # (for the tests)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            kind, mirror, about_origin = dialog.kind(), dialog.mirror_angle(), dialog.about_origin()
        finally:
            dialog.deleteLater()
        self.settings.setValue("symmetrize/kind", kind)
        self.settings.setValue("symmetrize/mirror", mirror)
        try:
            dataset = symmetrized_image(widget, kind, mirror, about_origin)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Symmetrize", str(exc))
            return None
        return self._open_derived(widget, dataset)

    def distortion_dialog(self, kind: str) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Distortion ▸ Drift compensation / Affine / Perspective / Polynomial / Straighten path /
        Unrotate / Displacement field (:mod:`.distortion_tools`): the correction's window on the active image; Create
        window opens the corrected image (every channel) in a new window."""
        widget = self._active_image()
        if widget is None:
            return None
        cls = DISTORTION_DIALOGS[kind]
        if widget.dataset.axes:
            QtWidgets.QMessageBox.information(self, cls.TITLE, "This image has its own axes (e.g. Bias against Line): "
                                                               "X and Y are different quantities, no distortion of the "
                                                               "plane to correct")
            return None
        try:
            dialog = cls(widget, self, store=self.settings,
                         others=lambda: [w for w in self.image_windows() if not isinstance(w, MovieWindow)])
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, cls.TITLE, str(exc))
            return None
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                dataset = dialog.result_dataset()
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, cls.TITLE, str(exc))
            return None
        finally:
            dialog.deleteLater()
        window = self._open_derived(widget, dataset)
        self.statusBar().showMessage(f"{cls.TITLE}: opened in “{dataset.name}”", 6000)
        return window

    def merge_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Merge: images added / multiplied / divided pixel by pixel with their factors (3 images at
        first; Number of images: up to 12), in a new window — OK, or Create window (the Merge window stays open;
        the new image can be chosen in it in turn)."""
        images = self.image_windows()
        if not images:
            self.statusBar().showMessage("Open an image first", 4000)
            return None
        active = self.active_data_window()
        count = self.settings.value("merge/images", MERGE_DEFAULT, type=int)
        dialog = MergeDialog(images, active if isinstance(active, ImageWindow) else images[0], self, count=count)
        created: list[QtWidgets.QMdiSubWindow] = []

        def create(dataset, source) -> None:
            created.append(self._open_derived(source, dataset, keep_channel=False))
            self.settings.setValue("merge/images", dialog.count())
            if isinstance(created[-1].widget(), ImageWindow):
                dialog.windows.append(created[-1].widget())

        dialog.open_dataset.connect(create)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return created[-1] if created else None
            self.settings.setValue("merge/images", dialog.count())
            if created and dialog.already_created():  # (that merge is open already)
                return created[-1]
            windows, _factors = dialog.selection()
            dataset = dialog.dataset()
        except (RuntimeError, ValueError) as exc:
            QtWidgets.QMessageBox.information(self, "Merge", str(exc))
            return None
        finally:
            dialog.deleteLater()
        return self._open_derived(windows[0], dataset, keep_channel=False)

    def average_images_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Average Image (user's wish): choose images of the workspace (only those with the same pixels,
        frame size and unit as the first one chosen can be chosen), Mean / Median, aligned against drift, offsets
        matched; their average pixel by pixel opens in a new window.  The options are remembered."""
        images = self.image_windows()
        if len(images) < 2:
            QtWidgets.QMessageBox.information(self, "Average Image", "Open at least two images of the same pixels and "
                                                                     "frame size to average them.")
            return None
        active = self.active_data_window()
        stored = self.settings

        def flag(key: str) -> bool:
            return str(stored.value(f"average_images/{key}", "false")).lower() == "true"

        dialog = AverageImagesDialog(images, self, selected=[active] if isinstance(active, ImageWindow) else [],
                                     method=str(stored.value("average_images/method", "mean")), align=flag("align"),
                                     match_offsets=flag("match_offsets"), common_only=flag("common_only"))
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            windows, options = dialog.selected_windows(), dialog.options()
            shifts = dialog.shifts(windows) if options["align"] else None  # (found already for the preview)
        finally:
            dialog.deleteLater()
        for key, value in options.items():
            stored.setValue(f"average_images/{key}", value)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dataset = averaged_image(windows, shifts=shifts, **options)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, "Average Image", str(exc))
            return None
        QtWidgets.QApplication.restoreOverrideCursor()
        window = self._open_derived(windows[0], dataset, keep_channel=False)
        self.statusBar().showMessage(f"Average Image: {len(windows)} images averaged in “{dataset.name}” (noise ≈ "
                                     f"{dataset.info.get('Noise of the average', '?')})", 8000)
        return window

    def lockin_calibration_dialog(self, *_args) -> None:
        """Process ▸ Lock-in Calibration (image and curve tool bars): the settings of the active window's lock-in
        calibration (:meth:`.DataWindow.edit_lockin`), in a window of their own.  Its button stays pressed while the
        calibration is on (clicked again: the settings, not off — the window's tick box turns it off)."""
        widget = self.active_data_window()
        if widget is None or widget.edit_lockin() is None:
            self.statusBar().showMessage("Lock-in calibration: select a window with a lock-in (dI/dV) signal — a "
                                         "dI/dV map, spectra, a grid or a line", 5000)
        self._update_lockin_action()  # (the click toggled the button: back to what the window has)

    def _update_lockin_action(self, *_args) -> None:
        """Process ▸ Lock-in Calibration: enabled for a window with a dI/dV signal, pressed while its calibration is
        on (its tick box ticked), as the button of Bias auto offset correction follows its tick box."""
        widget = self.active_data_window()
        option = widget.lockin if widget is not None else None
        self.act_lockin.setEnabled(option is not None and option.has_signals())
        self.act_lockin.setChecked(option is not None and option.active())

    def toggle_x_offset(self, *_args) -> None:
        """Process ▸ Curves ▸ Bias auto offset correction (curve tool bar, beside Lock-in calibration): the active
        window of curves, line, gate or grid spectroscopy against the bias corrected — the bias where its current goes
        through zero subtracted from the bias of every channel — or as recorded again (the window's tick box does the
        same)."""
        widget = self.active_data_window()
        on = self.act_x_offset.isChecked()
        if widget is None or widget.x_offset_check is None or not widget.x_offset_offered():
            self.act_x_offset.setChecked(False)
            self.statusBar().showMessage("Bias auto offset correction: select a window of curves, or a line, gate or "
                                         "grid spectroscopy, against a voltage with its current", 5000)
            return
        why = widget.found_x_offset()[1]
        if why:
            self.act_x_offset.setChecked(False)
            self.statusBar().showMessage(f"Bias auto offset correction: not possible — {why}", 6000)
            return
        widget.x_offset_check.setChecked(on)
        self.statusBar().showMessage(widget.x_offset_text() if on else "Bias auto offset off: the bias as recorded",
                                     6000)

    def recalibrate_image_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Recalibrate an Image: new X, Y and Z values (× factor + offset), in a new window.  A line
        spectroscopy: of its map's axes (the place along the line, the sweep) and of the signal shown; a grid: of
        its frame and of the signal shown (as displayed: e.g. calibrated in siemens, to nS)."""
        widget = self.active_data_window()
        if not isinstance(widget, (LineWindow, GridWindow)) or isinstance(widget, QPIWindow):
            widget = self._active_image()
        if widget is None:
            return None
        dialog = ImageRecalibrateDialog(widget, self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            x_cal, y_cal, z_cal, relative = dialog.recalibrations()
        finally:
            dialog.deleteLater()
        if isinstance(widget, (LineWindow, GridWindow)):
            try:
                dataset, state = widget.recalibrated(x_cal, y_cal, z_cal)
            except ValueError as exc:
                QtWidgets.QMessageBox.information(self, "Recalibrate", str(exc))
                return None
            return self._colour_bar_unit(self._open_derived(widget, dataset, state=state), z_cal)
        return self._colour_bar_unit(self._open_derived(widget, recalibrated_image(widget, x_cal, y_cal, z_cal,
                                                                                    relative)), z_cal)

    @staticmethod
    def _colour_bar_unit(window: QtWidgets.QMdiSubWindow | None, z_cal) -> QtWidgets.QMdiSubWindow | None:
        """A Z recalibrated into another unit (e.g. pm → nm, pS → nS): the colour bar of the new window writes its
        numbers in it (the values are kept in SI; else the bar would choose its prefix again — pm), and so do the Y
        axes of its graphs of that signal (a grid's spectrum, a line's cuts)."""
        unit = z_cal.display_unit()
        widget = window.widget() if window is not None else None
        plot = widget.map_plot() if widget is not None else None
        if unit and plot is not None:
            plot.set_colorbar_style(dataclasses.replace(plot.colorbar_style(), unit=unit))
        if unit and widget is not None:
            base = parse_unit(unit)[1]
            for graph in widget.curve_plots():
                if graph.getPlotItem().getAxis("left").labelUnits == base:
                    MainWindow._axis_unit(graph, "left", unit)
        return window

    @staticmethod
    def _axis_unit(plot, side: str, unit: str) -> None:
        """The numbers of the axis ``side`` of the graph ``plot`` in ``unit`` (e.g. nS: Curve drawn settings ▸ Unit)."""
        style = (getattr(plot, "curve_style", None) or CurveStyle()).copy()
        style.axes[side] = dataclasses.replace(style.axes[side], unit=unit)
        apply_style(plot, style, resize=False)

    def recalibrate_images_dialog(self) -> list:
        """Image tool bar ▸ Recalibrate Multiple Images: choose the images (SPM IMAGE Selection), then recalibrate
        them all the same way (the window shows the first one's values): one new window each."""
        images = self.image_windows()
        if not images:
            self.statusBar().showMessage("Open an image first", 4000)
            return []
        active = self.active_data_window()
        selection = CurveSelectionDialog(images, self, minimum=1, title="SPM IMAGE Selection",
                                         action="recalibrate together", noun="images",
                                         selected=[active] if isinstance(active, ImageWindow) else [],
                                         hint="Click the images to recalibrate the same way (the first one's values "
                                              "are shown); click again to leave one out.")
        try:
            if selection.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            chosen = selection.selected_windows()
        finally:
            selection.deleteLater()
        units = {w.frame()[1] for w in chosen}
        if len(units) > 1:
            QtWidgets.QMessageBox.information(
                self, "Recalibrate multiple images", "The chosen images have X and Y in different units ("
                + ", ".join(sorted(units)) + ").\nChoose images of one unit.")
            return []
        dialog = ImageRecalibrateDialog(chosen[0], self, title=f"Recalibrate {len(chosen)} image(s)")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            x_cal, y_cal, z_cal, relative = dialog.recalibrations()
        finally:
            dialog.deleteLater()
        z_base = parse_unit(chosen[0].displayed_quantity()[1])[1]
        windows = [self._colour_bar_unit(self._open_derived(w, recalibrated_image(w, x_cal, y_cal, z_cal, relative,
                                                                                    z_base)), z_cal) for w in chosen]
        self.statusBar().showMessage(f"Recalibrated {len(windows)} image(s): one new window each", 6000)
        return windows

    # --------------------- remove lines, correlation, roughness, flooding, image to curve
    def _choose_images(self, title: str, action: str, hint: str) -> list[ImageWindow]:
        """SPM IMAGE Selection: the images chosen (the active one at first), in the order clicked."""
        images = self.image_windows()
        if not images:
            self.statusBar().showMessage("Open an image first", 4000)
            return []
        active = self.active_data_window()
        selection = CurveSelectionDialog(images, self, minimum=1, title=title, action=action, noun="images",
                                         selected=[active] if isinstance(active, ImageWindow) else [], hint=hint)
        try:
            if selection.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            return selection.selected_windows()
        finally:
            selection.deleteLater()

    def remove_lines_dialog(self, multiple: bool = False) -> list:
        """Image tool bar ▸ Remove Lines: the Remove Lines window; OK removes the lines applied (Apply) from the
        image (Undo: Ctrl+Z), Create window opens the result in a new one — the lines only previewed are left out.
        Multiple Remove Lines: choose the images first; the same lines are removed from each one."""
        if multiple:
            chosen = self._choose_images("SPM IMAGE Selection", "remove lines from",
                                         "Click the images to remove the same lines from (the first one is shown); "
                                         "click again to leave one out.")
        else:
            widget = self._active_image()
            chosen = [widget] if widget is not None else []
        if not chosen:
            return []
        first = chosen[0]
        title = "Remove Lines" if not multiple else f"Multiple Remove Lines ({len(chosen)} image(s))"
        dialog = RemoveLinesDialog(first.processed_data(), first.colormap_name, first.reversed_colours,
                                   first.z_offset(), self, title=title)
        self._image_proportions(dialog, first)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            step, new_window = dialog.step(), dialog.create_window
        finally:
            dialog.deleteLater()
        if not step["removals"]:  # (only previewed: Apply keeps a removal)
            self.statusBar().showMessage("Remove Lines: nothing applied — the lines previewed are kept only with "
                                         "Apply", 6000)
            return []
        results = []
        for window in chosen:
            own = {"step": step["step"], "removals": [list(r) for r in step["removals"]]}
            for removal in own["removals"]:  # Set Zero: the zero of this image as shown
                removal[5] = window.z_offset()
            if new_window:
                results.append(self.open_with_step(window, own, "lines removed"))
            else:
                window.apply_step(own)
                results.append(window)
        self._update_process_actions()
        what = "new window" if new_window else "image"
        self.statusBar().showMessage(f"Remove Lines: {image_step_text(step)} — {len(results)} {what}"
                                     f"{'s' if len(results) > 1 else ''}", 6000)
        return results

    def _auto_lines_settings(self) -> dict:
        """Auto Remove Lines: the settings used last (else the defaults)."""
        stored, default = self.settings, AUTO_LINE_DEFAULTS
        return {"max_width": stored.value("auto_lines/max_width", default["max_width"], type=int),
                "threshold": stored.value("auto_lines/threshold", default["threshold"], type=float),
                "mode": str(stored.value("auto_lines/mode", default["mode"])),
                "min_length": stored.value("auto_lines/min_length", default["min_length"], type=int),
                "kind": str(stored.value("auto_lines/kind", default["kind"])),
                "edges": str(stored.value("auto_lines/edges", default["edges"])).lower() == "true",
                "style": str(stored.value("auto_lines/style", "average"))}

    def auto_remove_lines_dialog(self, multiple: bool = False) -> list:
        """Image tool bar ▸ Remove Lines ▸ Auto Remove Lines (user's wish): the line jumps of the active image found
        automatically (AutoRemoveLinesDialog: the width of the jumps, Set Zero / Average, the threshold...); OK removes
        them from the image (Undo: Ctrl+Z), Create window opens the result in a new one.  Multiple Auto Remove Lines:
        choose the images first; each one's own jumps are found with the same settings and removed.  The settings are
        remembered."""
        if multiple:
            chosen = self._choose_images("SPM IMAGE Selection", "remove line jumps from",
                                         "Click the images to remove the line jumps from — each one's own, found with "
                                         "the same settings (the first one is shown); click again to leave one out.")
        else:
            widget = self._active_image()
            chosen = [widget] if widget is not None else []
        if not chosen:
            return []
        first = chosen[0]
        title = "Auto Remove Lines" if not multiple else f"Multiple Auto Remove Lines ({len(chosen)} image(s))"
        dialog = AutoRemoveLinesDialog(first.processed_data(), first.colormap_name, first.reversed_colours,
                                       first.z_offset(), first.displayed_quantity()[1], self, title=title,
                                       multiple=multiple, **self._auto_lines_settings())
        self._image_proportions(dialog, first)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            settings, style, new_window, first_step = (dialog.settings(), dialog.style(), dialog.create_window,
                                                       dialog.step())
        finally:
            dialog.deleteLater()
        for key, value in {**settings, "style": style}.items():
            self.settings.setValue(f"auto_lines/{key}", value)
        results, clean = [], []
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            for window in chosen:
                if window is first:
                    step = first_step
                else:  # (each image: its own jumps)
                    found = find_line_jumps(window.processed_data(), settings["max_width"], settings["threshold"],
                                            settings["mode"], settings["min_length"], settings["kind"],
                                            settings["edges"])
                    step = auto_lines_step(found.jumps, style, window.z_offset(), **settings)
                if not step["removals"]:
                    clean.append(window)
                elif new_window:
                    results.append(self.open_with_step(window, step, "line jumps removed"))
                else:
                    window.apply_step(step)
                    results.append(window)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self, "Auto Remove Lines", str(exc))
            return results
        QtWidgets.QApplication.restoreOverrideCursor()
        self._update_process_actions()
        if not results:
            self.statusBar().showMessage("Auto Remove Lines: no line jump found (or every jump unticked) — nothing "
                                         "removed", 6000)
        elif len(chosen) == 1:
            where = (f"opened in “{results[0].widget().dataset.name}”" if new_window
                     else "on the image (Undo: Ctrl+Z)")
            self.statusBar().showMessage(f"Auto Remove Lines: {image_step_text(first_step)} — {where}", 8000)
        else:
            what = "new window" if new_window else "image"
            self.statusBar().showMessage(f"Auto Remove Lines: line jumps removed — {len(results)} {what}"
                                         f"{'s' if len(results) > 1 else ''}"
                                         + (f"; none found in {len(clean)}" if clean else ""), 8000)
        return results

    def correlation_dialog(self, cross: bool = False) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Autocorrelation / Cross Correlation: the Correlation settings, then the correlation of
        the active image (with itself, or with another image) in a new window."""
        widget = self._active_image()
        if widget is None:
            return None
        others = [w for w in self.image_windows() if w is not widget] if cross else None
        if cross and not others:
            QtWidgets.QMessageBox.information(self, "Cross Correlation", "Open a second image to correlate with.")
            return None
        stored = self.settings
        dialog = CorrelationDialog(others, self, title="Correlation settings",
                                   duplicate=str(stored.value("correlation/duplicate", "true")).lower() == "true",
                                   periodic=str(stored.value("correlation/periodic", "false")).lower() == "true",
                                   normalize=str(stored.value("correlation/normalize", "false")).lower() == "true")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            options, other = dialog.options(), dialog.other()
        finally:
            dialog.deleteLater()
        for key, value in options.items():
            stored.setValue(f"correlation/{key}", value)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dataset = correlation_dataset(widget, other if cross else None, **options)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        return self._open_derived(widget, dataset, keep_channel=False)

    def intensity_histogram_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Correlation ▸ Intensity Histogram (user's wish): the active image's values against those of
        another image of the same area, as a 2-D histogram (with r and the least-squares line), in a new window."""
        widget = self._active_image()
        if widget is None:
            return None
        others = [w for w in self.image_windows() if w is not widget]
        if not others:
            QtWidgets.QMessageBox.information(self, "Intensity Histogram", "Open a second image of the same area.")
            return None
        stored = self.settings
        dialog = IntensityHistogramDialog(widget, others, self, bins=stored.value("histogram2d/bins", 100, type=int),
                                          sigma=stored.value("histogram2d/sigma", 3.0, type=float),
                                          use_sigma=str(stored.value("histogram2d/use_sigma", "true")).lower() == "true")
        self._last_histogram_dialog = dialog  # (for the tests)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted or dialog.result is None:
                return None
            dataset = dialog.result
            for key, value in dialog.options().items():
                stored.setValue(f"histogram2d/{key}", value)
        finally:
            dialog.deleteLater()
        return self._open_derived(widget, dataset, keep_channel=False)

    def roughness_dialog(self) -> None:
        """Image tool bar ▸ Roughness Analysis: the roughness numbers and the height histogram of the active image."""
        widget = self._active_image()
        if widget is None:
            return
        dialog = RoughnessDialog(widget, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()

    def flooding_dialog(self) -> FloodingDialog | None:
        """Image tool bar ▸ Flooding: the Flooding window of the active image (it stays open beside the others)."""
        widget = self._active_image()
        if widget is None:
            return None
        dialog = self._image_proportions(FloodingDialog(widget, self), widget)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        dialog.show()
        return dialog

    def grain_dialog(self) -> GrainDialog | None:
        """Image tool bar ▸ Grain Analysis: the Grain Analysis window of the active image (it stays open beside the
        others)."""
        widget = self._active_image()
        if widget is None:
            return None
        dialog = self._image_proportions(GrainDialog(widget, self), widget)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 10000))
        dialog.set_mask.connect(self._grains_as_mask)
        dialog.show()
        return dialog

    def curvature_dialog(self) -> CurvatureDialog | None:
        """Image tool bar ▸ Curvature: the Curvature window of the active image (it stays open beside the others)."""
        widget = self._active_image()
        if widget is None:
            return None
        dialog = self._image_proportions(CurvatureDialog(widget, self), widget)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open_dataset.connect(self._open_from_fft)
        dialog.status.connect(lambda text: self.statusBar().showMessage(text, 6000))
        dialog.show()
        return dialog

    def _grains_as_mask(self, widget: ImageWindow, mask: np.ndarray) -> None:
        if widget not in [w.widget() for w in self.data_windows()]:
            return  # (the image was closed)
        widget.set_mask(mask)
        self._update_process_actions()
        self.statusBar().showMessage(f"The grains are the mask of “{widget.dataset.name}” "
                                     f"({int(mask.sum())} pixels)", 8000)

    def terraces_dialog(self) -> None:
        """Image tool bar ▸ Terraces & Step Height: the terraces of the active image, their background and step
        height; OK levels the image (Undo: Ctrl+Z), Create window opens the levelled image in a new window."""
        widget = self._active_image()
        if widget is None:
            return
        dialog = self._image_proportions(TerraceDialog(widget, self, store=self.settings), widget)
        dialog.open_dataset.connect(self._open_from_fft)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            step, new_window = dialog.step(), dialog.create_window
        finally:
            dialog.deleteLater()
        self._apply_or_open(widget, step, new_window, "terraces levelled", "Terraces & Step Height")

    def _apply_or_open(self, widget: ImageWindow, step: dict, new_window: bool, suffix: str, title: str) -> None:
        """A step of a window with OK / Create window: on the image (Undo: Ctrl+Z) or in a new window."""
        try:
            if new_window:
                window = self.open_with_step(widget, step, suffix)
                self.statusBar().showMessage(f"{title}: opened in “{window.widget().dataset.name}”", 6000)
                return
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                widget.apply_step(step)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, title, str(exc))
            return
        self._update_process_actions()
        self.statusBar().showMessage(f"Processing: {widget.processing_text()}", 6000)

    def remove_scars_dialog(self) -> None:
        """Image tool bar ▸ Remove Lines ▸ Remove Scars: the scars found on the active image and the image without
        them; OK removes them (Undo: Ctrl+Z), Create window opens the result in a new window.  The settings are
        remembered."""
        widget = self._active_image()
        if widget is None:
            return
        stored = self.settings
        dialog = RemoveScarsDialog(widget.processed_data(), widget.colormap_name, widget.reversed_colours, self,
                                   threshold=stored.value("scars/threshold", 3.0, type=float),
                                   min_length=stored.value("scars/min_length", 16, type=int),
                                   max_width=stored.value("scars/max_width", 4, type=int),
                                   kind=stored.value("scars/kind", "both"))
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            step, new_window = dialog.step(), dialog.create_window
        finally:
            dialog.deleteLater()
        for key in ("threshold", "min_length", "max_width", "kind"):
            stored.setValue(f"scars/{key}", step[key])
        self._apply_or_open(widget, step, new_window, "scars removed", "Remove Scars")

    def rank_filter_dialog(self) -> None:
        """Image tool bar ▸ Nonlinear Filters: median, conservative denoise, minimum, maximum or Kuwahara filter of
        the active image, with previews; Apply filters it (Undo: Ctrl+Z), Create Window opens a new window.  A grid or
        a QPI stack: every map filtered (the spectra as they are); a line: its map (the cuts follow)."""
        widget = self._map_window()
        if widget is None:
            return
        stored = self.settings
        dialog = NonlinearFilterDialog(widget.processed_data(), widget.colormap_name, widget.reversed_colours, self,
                                       kind=stored.value("image/rank_filter", "median"),
                                       size=stored.value("image/rank_size", 3, type=int))
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            step, new_window = dialog.step(), dialog.create_window
        finally:
            dialog.deleteLater()
        stored.setValue("image/rank_filter", step["filter"])
        stored.setValue("image/rank_size", step["size"])
        self._apply_or_open(widget, step, new_window, f"{step['filter']} filter", "Nonlinear Filters")

    # ------------------------------------------------------------------------- masks
    def mask_editor_dialog(self) -> bool:
        """Image tool bar ▸ Mask ▸ Mask Editor: the mask of the active image (red); OK gives it to the image."""
        widget = self._active_image()
        if widget is None:
            return False
        if widget.view_mode == "3d":
            widget.set_view_mode("2d")
        dialog = MaskEditorDialog(widget.displayed_data(), widget.colormap_name, widget.reversed_colours,
                                  widget.displayed_quantity()[1], widget.mask, self)
        self._image_proportions(dialog, widget)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            mask = dialog.mask
        finally:
            dialog.deleteLater()
        widget.set_mask(mask)
        self._update_process_actions()
        count = 0 if widget.mask is None else int(widget.mask.sum())
        self.statusBar().showMessage(f"Mask of “{widget.dataset.name}”: {count} pixels" if count else
                                     f"“{widget.dataset.name}” has no mask", 6000)
        return True

    def _masked_image(self, title: str) -> ImageWindow | None:
        widget = self._active_image()
        if widget is not None and widget.mask is None:
            self.statusBar().showMessage(f"{title}: make a mask first (Mask ▸ Mask Editor)", 5000)
            return None
        return widget

    def interpolate_masked_data(self) -> None:
        """Mask ▸ Interpolate Masked Data: the masked pixels filled in from around them, on the image."""
        widget = self._masked_image("Interpolate Masked Data")
        if widget is not None:
            step = {"step": FILL_MASK, "mask": pack_mask(widget.mask), "shape": list(widget.mask.shape)}
            self._apply_or_open(widget, step, False, "masked data interpolated", "Interpolate Masked Data")

    def level_outside_mask(self, order: int = 1) -> None:
        """Mask ▸ Plane / Fit 2nd Outside the Mask: the surface fitted to the pixels outside the mask, subtracted."""
        title = "Plane Outside the Mask" if order == 1 else "Fit 2nd Outside the Mask"
        widget = self._masked_image(title)
        if widget is not None:
            step = {"step": MASK_LEVEL, "mask": pack_mask(widget.mask), "shape": list(widget.mask.shape),
                    "order": int(order)}
            self._apply_or_open(widget, step, False, "levelled outside the mask", title)

    def remove_mask(self) -> None:
        widget = self._active_image()
        if widget is not None:
            widget.set_mask(None)
            self._update_process_actions()
            self.statusBar().showMessage(f"“{widget.dataset.name}” has no mask", 4000)

    def toggle_show_mask(self) -> None:
        widget = self._active_image()
        if widget is not None and widget.mask is not None:
            widget.set_mask(widget.mask, self.act_show_mask.isChecked())

    def image_to_curve(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Image to curve: the lines of the active image as curves in a new window."""
        widget = self._active_image()
        if widget is None:
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dataset = image_to_curves(widget)
            window = self.open_window_with_state(dataset, {"shown": [True] * len(dataset.channels)})
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Image to curve: {len(dataset.channels)} lines in “{dataset.name}”", 6000)
        return window

    # ---------------------------------------------------------- find maximum and minimum
    def toggle_extremes(self) -> None:
        """Image tool bar ▸ Find Maximum and Minimum: drag an area over the active image — its highest and lowest
        values are marked (▲ ▼) and given in the status bar; drag another area, or Esc / a right click / the button
        again ends.  A grid, a QPI stack, a line spectroscopy or a gate map: on its map as shown (a grid's: at the
        sweep value shown)."""
        if self._extremes is not None:
            self._stop_extremes()
            self.statusBar().showMessage("Find Maximum and Minimum ended", 4000)
            return
        widget = self._image_for_zoom()
        if widget is None:
            self.process_actions["extremes"].setChecked(False)
            return
        self._stop_local_plane()
        self._stop_image_zoom()
        self._stop_profile()
        self._stop_grid_selection()  # (one mouse tool at a time: a grid's Select points / areas too)
        self._extremes = [widget, None, [], None]
        # (another frame of a movie, another sweep value of a grid, other processing: found again in the same area)
        widget.displayed_changed.connect(self._extremes_followed)
        self._arm_extremes()
        self._update_process_actions()
        self.statusBar().showMessage("Find Maximum and Minimum: drag an area over the image with the left mouse "
                                     "button (Shift: a square); Esc or a right click ends", 20000)
        self._mouse_onto_image(widget, widget.map_plot())  # (once, when it begins: not after each area)

    def _arm_extremes(self) -> None:
        widget = self._extremes[0]
        selection = ZoomSelection(widget.map_plot(), parent=self, name="Find Maximum and Minimum", minimum=1)
        selection.finished.connect(lambda regions, w=widget: self._extremes_drawn(w, regions[0][1]))
        selection.cancelled.connect(self._extremes_cancelled)
        selection.hint.connect(lambda text: self.statusBar().showMessage(text, 20000))
        self._extremes[1] = selection

    def _remove_extremes_marks(self) -> None:
        if self._extremes is None:
            return
        widget, marks = self._extremes[0], self._extremes[2]
        for item in marks:
            try:
                widget.map_plot().plot.vb.removeItem(item)
            except (RuntimeError, AttributeError):  # (the image was closed)
                pass
        self._extremes[2] = []

    def _extremes_drawn(self, widget: "ImageWindow | GridWindow | LineWindow", region: list
                        ) -> tuple[float, float] | None:
        """The area drawn: its maximum and minimum marked and given in the status bar (found again there while the
        map changes: :meth:`_extremes_followed`); ready for the next area."""
        if self._extremes is None:
            return None
        old = self._extremes[1]
        if old is not None:
            old.stop()  # (done already when it finished; not when the area is given otherwise)
            old.deleteLater()
        self._extremes[3] = [int(v) for v in region]
        try:
            return self._mark_extremes(widget, region)
        finally:
            self._arm_extremes()  # (ready for the next area, whatever happened)

    def _extremes_followed(self, *_args) -> None:
        """The map under the marks changed — another frame of a movie (also as it plays), another sweep value of a
        grid, other processing —: its maximum and minimum found again in the same area."""
        if self._extremes is not None and self._extremes[3] is not None:
            self._mark_extremes(self._extremes[0], self._extremes[3])

    def _mark_extremes(self, widget: "ImageWindow | GridWindow | LineWindow", region: list
                       ) -> tuple[float, float] | None:
        """The maximum and minimum of the map shown in ``region`` ([row0, row1, col0, col1]) marked (▲ ▼ and their
        values) and given in the status bar and the window's read-out line; (maximum, minimum), or None (no data)."""
        self._remove_extremes_marks()
        # (the values shown: an image's relative to its Z offset — a movie's: the frame shown —; a grid's or a line's
        # map as processed)
        data = widget.displayed_data() if isinstance(widget, ImageWindow) else widget.processed_data()
        try:
            (high, high_row, high_col), (low, low_row, low_col) = analysis.extremes(data, region)
        except ValueError as exc:
            self.statusBar().showMessage(f"Find Maximum and Minimum: {exc}", 8000)
            return None
        plot = widget.map_plot()
        name, unit = widget.displayed_quantity()
        # (the units of the map's axes, as it shows them: X and Y in nm, an image of its own axes, a line's Distance
        # and Bias, qx and qy...)
        (_, x_unit), (_, y_unit) = plot.labels["x"], plot.labels["y"]
        rect = plot.region_rect(region)
        corners = [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft(), rect.topLeft()]
        marks = []
        for colour, width, style in ((QtGui.QColor(0, 0, 0), 2.6, QtCore.Qt.PenStyle.SolidLine),
                                     (QtGui.QColor(255, 255, 255), 1.2, QtCore.Qt.PenStyle.DashLine)):
            pen = QtGui.QPen(colour, width, style)
            pen.setCosmetic(True)
            marks.append(pg.PlotCurveItem([p.x() for p in corners], [p.y() for p in corners], pen=pen))
        texts = []
        for value, row, col, symbol, colour, label in ((high, high_row, high_col, "t1", (30, 200, 50), "max"),
                                                       (low, low_row, low_col, "t", (230, 40, 40), "min")):
            at = plot.axis_position(row, col)
            if isinstance(widget, LineWindow):  # (the data point's own values: of uneven gate voltages, its gate's)
                at = QtCore.QPointF(*widget.data_point(row, col))
            marks.append(pg.ScatterPlotItem([at.x()], [at.y()], size=12, symbol=symbol, brush=pg.mkBrush(*colour),
                                            pen=pg.mkPen(0, 0, 0)))
            tag = pg.TextItem(f"{label} {format_quantity(value, unit, 4)}", color=(255, 255, 255),
                              fill=pg.mkBrush(0, 0, 0, 160), anchor=(0, 1.2 if label == "max" else -0.2))
            tag.setPos(at)
            marks.append(tag)
            texts.append(f"{'Maximum' if label == 'max' else 'Minimum'} {format_quantity(value, unit, 5)} at "
                         f"({format_quantity(at.x(), x_unit, 4)}, {format_quantity(at.y(), y_unit, 4)})")
        for item in marks:
            item.setZValue(26)
            plot.plot.vb.addItem(item, ignoreBounds=True)
        self._extremes[2] = marks
        rows, cols = region[1] - region[0], region[3] - region[2]
        message = (f"{name}: {texts[0]};  {texts[1]};  difference {format_quantity(high - low, unit, 5)}  "
                   f"(area of {cols}×{rows} px; drag another area, Esc ends)")
        self.statusBar().showMessage(message)
        widget.readout.setText(message)
        return high, low

    def _extremes_cancelled(self) -> None:
        self._stop_extremes()
        self.statusBar().showMessage("Find Maximum and Minimum ended", 4000)

    def _stop_extremes(self) -> None:
        if self._extremes is not None:
            self._remove_extremes_marks()
            widget, selection = self._extremes[0], self._extremes[1]
            self._extremes = None
            try:
                widget.displayed_changed.disconnect(self._extremes_followed)
            except (RuntimeError, TypeError):  # (the window was closed)
                pass
            if selection is not None:
                selection.stop()
                selection.deleteLater()
        if hasattr(self, "process_actions") and "extremes" in self.process_actions:
            self.process_actions["extremes"].setChecked(False)

    # ------------------------------------------------------------------ movies
    def _new_movie_path(self) -> Path:
        """The file offered for a new movie: MOVIE_1.mpp (the first number not used) in the folder used last for
        movies, else in the temporary folder."""
        folder = Path(self.settings.value("movie/folder", QtCore.QStandardPaths.writableLocation(
            QtCore.QStandardPaths.StandardLocation.TempLocation)))
        number = 1
        while (folder / f"MOVIE_{number}{session.MOVIE_EXTENSION}").exists():
            number += 1
        return folder / f"MOVIE_{number}{session.MOVIE_EXTENSION}"

    def movie_dialog(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Movie: Create movie from images (the images of the image windows, the active one as
        the current frame); OK writes the movie file (.mpp) and opens it in a movie window."""
        images = self.image_windows()
        if not images:
            self.statusBar().showMessage("Open an image first", 4000)
            return None
        active = self.active_data_window()
        dialog = CreateMovieDialog(images, active if isinstance(active, ImageWindow) else None,
                                   self._new_movie_path(), self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return None
            movie, state = dialog.movie(), dialog.state()
        finally:
            dialog.deleteLater()
        path = Path(movie.source_path)
        self.settings.setValue("movie/folder", str(path.parent))
        try:
            session.write_data_file(path, movie, state)
            saved = f" (saved as {path.name})"
        except OSError as exc:
            saved = " (not saved)"
            QtWidgets.QMessageBox.warning(self, "Movie", f"Could not write {path}:\n{exc}\n\nThe movie opens anyway: "
                                          "File ▸ Save As ▸ Movie saves it elsewhere.")
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            window = self.open_window_with_state(movie, state)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Movie of {len(movie.channels)} frames opened{saved}: play it with the buttons "
                                     "below the image, or drag the slider", 8000)
        return window

    def _active_movie(self) -> MovieWindow | None:
        widget = self.active_data_window()
        if not isinstance(widget, MovieWindow):
            self.statusBar().showMessage("Select a movie window first", 4000)
            return None
        return widget

    def average_frames(self) -> QtWidgets.QMdiSubWindow | None:
        """Image tool bar ▸ Average frames: the average of every frame of the active movie, as one image."""
        widget = self._active_movie()
        if widget is None:
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            dataset = widget.average_dataset()
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.information(self, "Average frames", str(exc))
            return None
        QtWidgets.QApplication.restoreOverrideCursor()
        return self._open_derived(widget, dataset, keep_channel=False)

    def remove_frames_dialog(self) -> None:
        """Image tool bar ▸ Remove frames: Remove Movie Frames on the active movie."""
        widget = self._active_movie()
        if widget is None:
            return
        if widget.frame_count() < 2:
            QtWidgets.QMessageBox.information(self, "Remove frames", "The movie has only one frame: it must keep it.")
            return
        dialog = RemoveFramesDialog(widget, self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
        self.statusBar().showMessage(f"The movie has {widget.frame_count()} frames", 6000)

    def frames_to_images(self, all_frames: bool = False) -> list[QtWidgets.QMdiSubWindow]:
        """Image tool bar ▸ Frame to image: the frame shown (``all_frames``: every frame) of the active movie
        alone, each in a new image window, with the movie's processing and colours."""
        widget = self._active_movie()
        if widget is None:
            return []
        indices = list(range(widget.frame_count())) if all_frames else [widget.frame_index()]
        if len(indices) > 20:
            answer = QtWidgets.QMessageBox.question(self, "All frames to images",
                                                    f"Open {len(indices)} image windows, one per frame?")
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return []
        state = widget.frame_window_state()
        windows = []
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            for index in indices:
                windows.append(self.open_window_with_state(frame_image(widget.dataset, index), dict(state)))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"{len(windows)} frame{'s' if len(windows) > 1 else ''} opened as image"
                                     f"{'s' if len(windows) > 1 else ''}", 6000)
        return windows

    # ------------------------------------------------------- grid spectroscopy
    def _active_grid(self) -> GridWindow | None:
        widget = self.active_data_window()
        if not isinstance(widget, GridWindow):
            self.statusBar().showMessage("Select a grid spectroscopy window first", 4000)
            return None
        return widget

    def toggle_select_points(self) -> None:
        """Image tool bar ▸ Select points: click points of the grid map, right-click: their curves together in a
        new window ("Curve from …"); the points stay marked on the map while that window is open."""
        self._toggle_grid_selection("points")

    def toggle_select_areas(self) -> None:
        """Image tool bar ▸ Select areas: drag areas on the grid map, right-click: every curve inside them together
        in a new window ("All curves from …"); the areas stay drawn while that window is open."""
        self._toggle_grid_selection("areas")

    def _toggle_grid_selection(self, kind: str) -> None:
        title = "Select points" if kind == "points" else "Select areas"
        if self._grid_selection is not None:
            same = self._grid_selection[2] == kind
            self._stop_grid_selection()
            if same:  # the same tool again: cancelled
                self.statusBar().showMessage(f"{title} cancelled", 4000)
                return
        widget = self._active_grid()
        if widget is None:
            self._update_process_actions()
            return
        if widget.is_expanded():  # (chosen on the map)
            self.toggle_expanded()
        if not self._linear_map(widget.map, title):
            self._update_process_actions()
            return
        self._stop_image_zoom()  # (one mouse tool at a time)
        self._stop_profile()
        if kind == "points":
            selection = PointSelection(widget.map, self)
        else:
            selection = AreaSelection(widget.map, self, name=title, action="show their curves",
                                      colour=GridWindow.SELECTION_AREA_COLOUR)
        selection.finished.connect(lambda chosen, w=widget, k=kind: self._grid_chosen(w, chosen, k))
        selection.cancelled.connect(lambda t=title: (self._stop_grid_selection(),
                                                     self.statusBar().showMessage(f"{t} cancelled", 4000)))
        selection.hint.connect(lambda text: self.statusBar().showMessage(text, 20000))
        self._grid_selection = (widget, selection, kind)
        self._update_process_actions()
        what = "click points (a chosen one again: out)" if kind == "points" else "drag areas"
        self.statusBar().showMessage(f"{title}: {what} on the map with the left mouse button, then right-click for "
                                     "their curves (Backspace removes the last one, Esc cancels)", 20000)

    def _stop_grid_selection(self) -> None:
        if self._grid_selection is not None:
            _widget, selection, _kind = self._grid_selection
            self._grid_selection = None
            selection.stop()
            selection.deleteLater()
        self.act_select_points.setChecked(False)
        self.act_select_areas.setChecked(False)

    def _grid_chosen(self, widget: GridWindow, chosen: list, kind: str) -> QtWidgets.QMdiSubWindow | None:
        """The points (or areas) chosen on a grid map: their curves together in a new window, the points (areas)
        marked on the map while it is open."""
        self._stop_grid_selection()
        try:
            dataset = widget.points_dataset(chosen) if kind == "points" else widget.areas_dataset(chosen)
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Select points" if kind == "points" else "Select areas", str(exc))
            self._update_process_actions()
            return None
        count = len(dataset.channels)
        if count > 2000 and QtWidgets.QMessageBox.question(
                self, "Select areas", f"The areas hold {count} curves: draw them all?") \
                != QtWidgets.QMessageBox.StandardButton.Yes:
            self._update_process_actions()
            return None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            window = self.open_window_with_state(dataset, {"shown": [True] * count})
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        key = id(window)
        widget.add_selection(key, points=chosen if kind == "points" else (), regions=chosen if kind == "areas" else ())
        window.destroyed.connect(lambda *_args, w=widget, k=key: self._selection_closed(w, k))
        self.statusBar().showMessage(f"{count} curve{'s' if count > 1 else ''} opened in “{dataset.name}”", 6000)
        self._update_process_actions()
        return window

    @staticmethod
    def _selection_closed(widget: GridWindow, key: int) -> None:
        """The curves window of a selection closed: its points / areas leave the maps."""
        try:
            widget.remove_selection(key)
        except RuntimeError:  # (the grid was closed first)
            pass

    def _selection_activated(self, window: QtWidgets.QMdiSubWindow | None) -> None:
        """A curves window of Select points / Select areas activated: where its curves come from is drawn green on
        its grid (the map, the expanded maps, the topography window)."""
        if window is None:
            return
        for frame in self.data_windows():
            grid = frame.widget()
            if isinstance(grid, GridWindow):
                grid.set_active_selection(id(window))

    EXPANDED_SIZE = (1060, 790)  # the window of a grid in expanded mode (user's wish: 3 × 3 maps, not the workspace)

    def expanded_size(self, widget: GridWindow) -> tuple[int, int]:
        """The size of a grid window in expanded mode: :attr:`EXPANDED_SIZE` (a grid's spectrum is one of the pictures
        there when asked for, no longer beside them)."""
        return self.EXPANDED_SIZE

    def toggle_expanded(self) -> None:
        """Image tool bar ▸ Expanded mode: the maps of the active grid (a QPI or gate imaging window too: the maps at
        several energies / gate voltages, real space or q-space) at several sweep values side by side, the window
        enlarged to :meth:`expanded_size` (within the workspace; never smaller than it was); again: back to the map
        and its spectrum, at the size before."""
        widget = self._active_grid()
        if widget is None:
            self._update_process_actions()
            return
        on = not widget.is_expanded()
        if on:
            self._stop_grid_selection()
            self._stop_image_zoom()
        frame = widget.parentWidget()
        widget.set_expanded(on)
        if isinstance(frame, QtWidgets.QMdiSubWindow) and not (frame.isMaximized() or frame.isMinimized()):
            if on:  # larger, within the workspace (never smaller than it was), moved in if needed
                widget.normal_geometry = frame.geometry()
                area = self.mdi.viewport().rect()
                wanted = self.expanded_size(widget)
                width = max(min(wanted[0], area.width()), frame.width())
                height = max(min(wanted[1], area.height()), frame.height())
                frame.setGeometry(max(0, min(frame.x(), area.width() - width)),
                                  max(0, min(frame.y(), area.height() - height)), width, height)
            elif widget.normal_geometry is not None:
                frame.setGeometry(widget.normal_geometry)
        self._update_process_actions()

    def open_grid_topography(self, grid: GridWindow) -> QtWidgets.QMdiSubWindow | None:
        """A grid's Topography button: its topography in an image window (once; again: to the front) with the point
        of the spectrum marked, following the clicks on the map, and a Replace image button."""
        if grid.topography_window is not None:
            try:
                frame = grid.topography_window.parentWidget()
                self.mdi.setActiveSubWindow(frame)
                return frame
            except RuntimeError:  # (closed meanwhile)
                grid._topography_closed()
        if grid.dataset.topography is None:
            return None
        frame = self.add_data_window(grid.dataset.topography)
        image = frame.widget()
        grid.link_topography(image)
        image.replace_requested.connect(lambda g=grid, i=image: self.replace_topography(g, i))
        return frame

    def replace_topography(self, grid: GridWindow, window: ImageWindow) -> bool:
        """Replace image (the topography window of a grid): another image of the workspace, as shown (processing
        applied, its channel and colours), becomes the grid's topography in that window; the point of the spectrum
        is marked on it."""
        candidates = [w for w in self.image_windows() if w is not window and not isinstance(w, MovieWindow)]
        if not candidates:
            QtWidgets.QMessageBox.information(self, "Replace image", "Open the image to show here first.")
            return False
        dialog = CurveSelectionDialog(candidates, self, minimum=1, title="Replace image", noun="images", single=True,
                                      hint="Click the image to show as the topography of the grid (the point of its "
                                           "spectrum is marked on it).")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            chosen = dialog.selected_windows()[0]
        finally:
            dialog.deleteLater()
        processed, _state = chosen.processed_dataset()
        image = plain_image(processed)
        window.set_dataset(image, chosen.combo_channel.currentIndex())
        window.set_colormap(chosen.colormap_name)
        window.set_colours_reversed(chosen.reversed_colours)
        grid.set_topography(image)
        self.statusBar().showMessage(f"The topography of “{grid.dataset.name}” is now “{image.name}”", 6000)
        return True

    def _open_from_fft(self, dataset, state: dict) -> QtWidgets.QMdiSubWindow:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            window = self.open_window_with_state(dataset, state)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Opened “{dataset.name}”", 6000)
        return window

    def open_window_with_state(self, dataset, state: dict, geometry=None, size=None,
                               minimized: bool = False, maximized: bool = False) -> QtWidgets.QMdiSubWindow:
        """Open a data window and restore its display settings (paste, sessions, .yidata files).  A window of curves
        always opens at its own size (user's wish: every curve window the same size): of ``geometry`` only its place
        is taken, ``size`` not at all."""
        window = self.add_data_window(dataset)
        curves = isinstance(window.widget(), SpectrumWindow)
        if geometry and curves:
            window.move(int(geometry[0]), int(geometry[1]))
        elif geometry:
            window.setGeometry(*geometry)
        elif size and not curves:
            window.resize(*size)
        QtWidgets.QApplication.processEvents()  # lay the plots out before restoring the zoom
        window.widget().apply_view_state(state)
        self._update_lockin_action()  # (a calibration restored on: without a signal of its tick box)
        if maximized:
            window.showMaximized()
        elif minimized:
            window.showMinimized()
        return window

    # --------------------------------------------------------------- save as
    def save_as_dialog(self) -> None:
        """File ▸ Save As...: choose a file name and type, then the picture options — a data matrix or curve data with
        header: what the header holds (Header contents, the choice of Batch Export too)."""
        widget = self.active_data_window()
        plot = widget.active_plot() if widget is not None else None
        picture_only = plot is None and widget is not None and widget.picture_view() is not None  # (a 3D view alone)
        if plot is None and not picture_only:
            self.statusBar().showMessage("Select a data window first", 4000)
            return
        kind = "map" if isinstance(plot, ImagePlot) else ("3d" if picture_only else "curves")
        formats = ([f for f in export.PICTURES if f.kind == "raster"] + [export.PROCESSED, export.NEXUS] if picture_only else
                   export.formats_for(kind == "map", movie=isinstance(widget, MovieWindow)))
        kind = "movie" if isinstance(widget, MovieWindow) else kind  # (the file type chosen last: kept apart)
        filters = [f.filter for f in formats]
        selected = export.find_filter(self.settings.value(f"save_as/type_{kind}", filters[0]), formats)  # (also
        # a type chosen under a former label: "Curve data (*.dat)" is "Curve data with header (*.dat)")
        fmt = formats[filters.index(selected)]
        source = Path(widget.dataset.source_path)
        folder = Path(self.settings.value("save_as/folder", str(source.parent)))
        start = folder / (export.file_stem(widget.dataset.name) + fmt.extensions[0])
        if start == source:  # never offer to overwrite the measured file
            start = start.with_name(f"{start.stem}_saved{start.suffix}")
        path, selected = QtWidgets.QFileDialog.getSaveFileName(self, "Save As", str(start),
                                                               ";;".join(filters), selected)
        if not path:
            return
        path, fmt = export.choose_format(Path(path), selected, formats)
        self.settings.setValue(f"save_as/type_{kind}", fmt.filter)
        self.settings.setValue("save_as/folder", str(path.parent))
        options = {}
        if picture_only:  # (the 3D view: as many pixels as the resolution chosen last asks)
            options = {"dpi": self.settings.value("save_as/dpi", 300, type=int),
                       "quality": self.settings.value("save_as/jpeg_quality", 95, type=int)} if fmt.kind == "raster" \
                else {}
        elif fmt.kind == "raster" or (fmt.kind == "vector" and isinstance(plot, ImagePlot)):
            dialog = export.PictureOptionsDialog(
                fmt, plot, map_only=self.settings.value("save_as/map_only", True, type=bool),
                dpi=self.settings.value("save_as/dpi", 300, type=int),
                quality=self.settings.value("save_as/jpeg_quality", 95, type=int), parent=self,
                transparent=self.settings.value("save_as/transparent", False, type=bool))
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return
            options = dialog.options()
            self.settings.setValue("save_as/map_only", options["map_only"])
            self.settings.setValue("save_as/dpi", options["dpi"])
            self.settings.setValue("save_as/jpeg_quality", options["quality"])
            if "transparent" in options:  # (PNG, TIFF: the background chosen, kept for next time)
                self.settings.setValue("save_as/transparent", options["transparent"])
        elif fmt.data_header:
            dialog = header_fields.HeaderFieldsDialog(header_fields.HeaderFields.load(self.settings),
                                                      [(path.name, widget, plot)], fmt, self, ok_text="Save")
            try:
                if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                    return
                fields = dialog.fields()
            finally:
                dialog.deleteLater()
            fields.save(self.settings)  # (the next Save As and Batch Export start with it)
            options = {"header_fields": fields}
        self.save_active_as(path, fmt, **options)

    def save_active_as(self, path: Path, fmt: "export.SaveFormat", **options) -> bool:
        """Save the active plot of the active data window (``options``: see :func:`export.save`; a data file with
        header: the header chosen last in Header contents, unless ``header_fields`` are given)."""
        widget = self.active_data_window()
        plot = widget.active_plot() if widget is not None else None
        if plot is None and (widget is None or widget.picture_view() is None):
            return False
        if fmt.data_header:
            options.setdefault("header_fields", header_fields.HeaderFields.load(self.settings))
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            message = export.save(Path(path), fmt, widget, plot, **options)
        except Exception as exc:  # shown to the user instead of only printed to the console
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self, "Save As", f"Could not save {Path(path).name}:\n"
                                                           f"{type(exc).__name__}: {exc}")
            return False
        QtWidgets.QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(message, 8000)
        return True

    # ---------------------------------------------------------- batch export
    def batch_export_windows(self) -> list[DataWindow]:
        """The windows File ▸ Batch Export saves: every data window (images, curves, grids, line spectroscopies…),
        in the order they were opened."""
        return [w.widget() for w in self.data_windows() if batch_export.exportable(w.widget())]

    def batch_export_dialog(self) -> list[Path]:
        """File ▸ Batch Export...: choose the format (of the Save As list), the folder, the part of the windows with
        several (map, spectrum…) and the file names (the windows' at first), then every data window that can be saved
        in that format is, as Save As would save that part of it; returns the files written."""
        widgets = self.batch_export_windows()
        if not widgets:
            QtWidgets.QMessageBox.information(self, "Batch Export", "There is no data window to export.")
            return []
        dialog = batch_export.BatchExportDialog(widgets, self.settings, self)
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            jobs, fmt, options = dialog.jobs(), dialog.format(), dialog.options()
        finally:
            dialog.deleteLater()
        return self.run_batch_export(jobs, fmt, options)

    def run_batch_export(self, jobs: list, fmt: "export.SaveFormat", options: dict) -> list[Path]:
        """The windows of ``jobs`` ((window, plot, file) each) saved, with a progress window (Stop ends it); the
        files that could not be saved are listed at the end."""
        if not jobs:
            self.statusBar().showMessage("Batch export: nothing to export", 5000)
            return []
        progress = QtWidgets.QProgressDialog("Exporting...", "Stop", 0, len(jobs), self)
        progress.setWindowTitle("Batch Export")
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)

        def step(k: int, path: Path) -> bool:
            progress.setValue(k)
            progress.setLabelText(f"Exporting {path.name}  ({k + 1} of {len(jobs)})")
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            saved, errors = batch_export.run_batch(jobs, fmt, options, step)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.setValue(len(jobs))
            progress.deleteLater()
        folder = jobs[0][2].parent
        stopped = len(saved) + len(errors) < len(jobs)
        message = (f"Batch export: {len(saved)} file{'s' if len(saved) != 1 else ''} saved as {fmt.label} in "
                   f"{folder}" + (" (stopped)" if stopped else ""))
        if errors:
            message += f"; {len(errors)} could not be saved"
            QtWidgets.QMessageBox.warning(self, "Batch Export", f"{message}:\n\n" + "\n".join(errors[:20])
                                          + (f"\n... and {len(errors) - 20} more" if len(errors) > 20 else ""))
        self.statusBar().showMessage(message, 10000)
        return saved

    # -------------------------------------------------------------- sessions
    def data_windows(self) -> list[QtWidgets.QMdiSubWindow]:
        """The data windows of the workspace, in the order they were opened."""
        # (a closed window is hidden at once, but leaves the list only when it is deleted)
        return [w for w in self.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder)
                if isinstance(w.widget(), DataWindow) and not w.isHidden()]

    def _session_folder(self) -> str:
        return self.settings.value("session/folder", self.settings.value("browser/folder", str(Path.home())))

    def save_session_dialog(self) -> None:
        """File ▸ Session ▸ Save...: choose a name, then save all data windows (and data books)."""
        if not self.data_windows() and not self.data_books():
            QtWidgets.QMessageBox.information(self, "Save session", "There is no data window to save.")
            return
        start = str(Path(self._session_folder()) / f"Session{session.SESSION_EXTENSION}")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save session", start, f"{APP_NAME} sessions (*{session.SESSION_EXTENSION})")
        if path:
            self.save_session_to(Path(path))

    def save_session_to(self, path: Path) -> Path | None:
        """Save every data window (data, header, display/processing settings, placement) and data book."""
        windows = self.data_windows()
        active = self.mdi.currentSubWindow()
        entries = []
        for window in windows:
            widget = window.widget()
            maximized, minimized = window.isMaximized(), window.isMinimized()
            geometry = window.geometry()
            entries.append(session.SessionWindow(
                dataset=widget.dataset, state=widget.view_state(), minimized=minimized, maximized=maximized,
                geometry=(geometry.x(), geometry.y(), geometry.width(), geometry.height())))
        books = []
        for window in self.data_books():
            geometry = window.geometry()
            books.append(session.SessionBook(
                book=window.widget().book, state=window.widget().view_state(), minimized=window.isMinimized(),
                maximized=window.isMaximized(), active=window is active,
                geometry=(geometry.x(), geometry.y(), geometry.width(), geometry.height())))
        preview = self.mdi.viewport().grab().toImage()
        preview = preview.scaledToWidth(min(640, preview.width()), QtCore.Qt.TransformationMode.SmoothTransformation)
        buffer = QtCore.QBuffer()
        buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
        preview.save(buffer, "JPG", 85)
        kept = {TEXT_GENERATOR_KEY: self.text_choice.to_dict()}  # (restored with the session)
        grid = self.grid_workspace.session_state(windows)  # (View ▸ Grid Workspace on: the grid, each window's panel)
        if grid is not None:
            kept[grid_workspace.SESSION_KEY] = grid
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            saved = session.save_session(path, session.Session(
                windows=entries, active=windows.index(active) if active in windows else None,
                preview_jpeg=bytes(buffer.data()), settings=kept, books=books))
        except Exception as exc:  # shown to the user instead of only printed to the console
            QtWidgets.QMessageBox.warning(self, "Save session", f"Could not save the session:\n"
                                                                f"{type(exc).__name__}: {exc}")
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.settings.setValue("session/folder", str(saved.parent))
        self.statusBar().showMessage(f"Saved {len(entries) + len(books)} window(s) to {saved.name} "
                                     f"(data in {session.files_folder(saved).name})", 8000)
        return saved

    _OWN_SESSIONS = f"*{session.SESSION_EXTENSION}"
    SESSION_FILTERS = (f"Sessions ({_OWN_SESSIONS} *{WSXM_SESSION_EXTENSION})",
                       f"{APP_NAME} sessions ({_OWN_SESSIONS})",
                       f"Other sessions (*{WSXM_SESSION_EXTENSION})")

    def load_session_dialog(self) -> None:
        """File ▸ Session ▸ Load...: choose a session file (this program's or a .wsxm one) and open its windows."""
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Load session", self._session_folder(),
                                                        ";;".join(self.SESSION_FILTERS))
        if path:
            self.load_session_from(Path(path))

    @staticmethod
    def is_session_file(path: Path) -> bool:
        return Path(path).suffix.lower() in (session.SESSION_EXTENSION, WSXM_SESSION_EXTENSION)

    def _fit_session(self, windows: list) -> None:
        """The windows of a .wsxm session, placed for another program's screen: moved and scaled together to fit
        in the workspace (the layout kept) when they do not."""
        boxes = [w.geometry for w in windows if w.geometry]
        if not boxes:
            return
        area = self.mdi.viewport().size()
        right, bottom = max(x + w for x, _, w, _ in boxes), max(y + h for _, y, _, h in boxes)
        factor = min(1.0, area.width() / max(right, 1), area.height() / max(bottom, 1))
        if factor >= 1.0:
            return
        for window in windows:
            if window.geometry:
                x, y, w, h = window.geometry
                window.geometry = (round(x * factor), round(y * factor), max(220, round(w * factor)),
                                   max(220, round(h * factor)))

    def load_session_from(self, path: Path, close_open: bool | None = None) -> int:
        """Open the windows of a session — this program's (``.yisession``) or a ``.wsxm`` one;
        returns
        how many were opened.

        ``close_open``: close the data windows already open first; ``None`` asks.
        """
        other = Path(path).suffix.lower() == WSXM_SESSION_EXTENSION  # a .wsxm session
        open_now = len(self.data_windows()) + len(self.data_books())
        if close_open is None and open_now:
            answer = QtWidgets.QMessageBox.question(
                self, "Load session",
                f"Close the {open_now} data window(s) open now before loading the session?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
                | QtWidgets.QMessageBox.StandardButton.Cancel)
            if answer == QtWidgets.QMessageBox.StandardButton.Cancel:
                return 0
            close_open = answer == QtWidgets.QMessageBox.StandardButton.Yes
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        opened = []
        try:
            try:
                loaded, errors = load_wsxm_session(path) if other else session.load_session(path)
            except Exception as exc:  # not a session file, unreadable...
                QtWidgets.QMessageBox.warning(self, "Load session", f"Could not load the session:\n{exc}")
                return 0
            if close_open:
                self.close_data_windows()
            if other:
                self._fit_session(loaded.windows)
            indices = []  # (the session's index of each window opened)
            for index, entry in enumerate(loaded.windows):
                try:
                    opened.append(self.open_window_with_state(entry.dataset, entry.state, entry.geometry,
                                                              minimized=entry.minimized, maximized=entry.maximized))
                    indices.append(index)
                except Exception as exc:  # e.g. settings of a newer version
                    errors.append(f"{entry.dataset.name}: {type(exc).__name__}: {exc}")
            windows_opened = list(opened)
            active_book = None
            for entry in getattr(loaded, "books", []):  # (the data books: a .wsxm session has none)
                try:
                    used = {w.widget().book.name for w in self.data_books()}
                    if entry.book.name in used:  # (a book of that name open already: this one takes a free name)
                        entry.book.name = self._new_book_name()
                    window = self.open_data_book(entry.book, entry.geometry, entry.state, minimized=entry.minimized,
                                                 maximized=entry.maximized)
                    opened.append(window)
                    if entry.active:
                        active_book = window
                except Exception as exc:  # (e.g. a book of a newer version)
                    errors.append(f"{entry.book.name}: {type(exc).__name__}: {exc}")
            if loaded.active is not None and 0 <= loaded.active < len(windows_opened):
                self.mdi.setActiveSubWindow(windows_opened[loaded.active])
            elif active_book is not None:
                self.mdi.setActiveSubWindow(active_book)
            if isinstance(loaded.settings.get(TEXT_GENERATOR_KEY), dict):  # the Text generator's choice saved with it
                self.set_text_choice(TextChoice.from_dict(loaded.settings[TEXT_GENERATOR_KEY]))
            grid = loaded.settings.get(grid_workspace.SESSION_KEY)  # (saved with View ▸ Grid Workspace on: back on)
            panels = grid.get("panels") if isinstance(grid, dict) else None
            if isinstance(panels, list) and opened:
                self.grid_workspace.restore_session(
                    grid, [(window, panels[index] if index < len(panels) else None)
                           for window, index in zip(opened, indices)])
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.settings.setValue("session/folder", str(Path(path).parent))
        if errors:
            self._last_errors = "\n".join(errors)  # (Help ▸ Feedback and Bug Reports offers them in a bug report)
            QtWidgets.QMessageBox.warning(self, "Load session", "Some windows could not be restored:\n"
                                          + "\n".join(errors[:20]))
        kind = f" ({WSXM_SESSION_EXTENSION} session)" if other else ""
        self.statusBar().showMessage(f"Loaded {len(opened)} window(s) from {Path(path).name}{kind}", 8000)
        return len(opened)

    # -------------------------------------------------------------- loading
    def open_dialog(self) -> None:
        # (dialog_patterns: on Linux each pattern also in capitals — its dialogs match the case of the letters)
        sessions = [self._OWN_SESSIONS, f"*{WSXM_SESSION_EXTENSION}"]
        filters = [f"All supported files ({' '.join(dialog_patterns(file_patterns() + sessions))})"]
        filters += [f"{name} ({' '.join(dialog_patterns(patterns))})" for name, patterns in format_patterns()]
        filters += [*self.SESSION_FILTERS, "All files (*)"]
        start = self.settings.value("browser/folder", str(Path.home()))
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Open data files", start, ";;".join(filters))
        if paths:
            self.open_paths([Path(p) for p in paths])

    def heuristic_open_dialog(self, path: Path | None = None) -> None:
        """File ▸ Heuristic Open...: open any file by describing its layout."""
        dialog = HeuristicOpenDialog(self.settings, path, self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted and dialog.dataset is not None:
            self.add_data_window(dialog.dataset)
            self.statusBar().showMessage(f"Opened {dialog.dataset.name} with Heuristic Open "
                                         f"({dialog.dataset.info.get('Read as', '')})", 8000)

    def open_paths(self, paths: list[Path], combine_lines: bool = True,
                   options: dict[str, bool] | None = None) -> None:
        """Load files and open one window per dataset.

        With ``combine_lines``, .vert line-spectroscopy files of the same
        series (``*.L0001.VERT``, ``*.L0002.VERT`` ...) loaded together become
        one line spectroscopy window.  ``options``: processing selected in the
        data browser (e.g. Plane), applied to the images.
        """
        errors, unsupported = [], []
        series, others = line_series(paths) if combine_lines else ({}, list(paths))
        for files in list(series.values()):
            if len(files) == 1:  # a single spectrum of a line: open it as a spectrum
                others += files
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            for name, files in series.items():
                if len(files) < 2:
                    continue
                self.statusBar().showMessage(f"Combining {len(files)} spectra of {Path(name).name} ...")
                QtWidgets.QApplication.processEvents()
                try:
                    self.add_data_window(read_vert_line(files))
                except Exception as exc:  # shown to the user instead of only printed to the console
                    errors.append(f"{Path(name).name}: {type(exc).__name__}: {exc}")
            for path in others:
                self.statusBar().showMessage(f"Loading {path.name} ...")
                QtWidgets.QApplication.processEvents()
                suffix = Path(path).suffix.lower()
                try:
                    if self.is_session_file(path):  # a saved session (this program's or a .wsxm one): its windows
                        self.load_session_from(Path(path))
                    elif suffix == session.MOVIE_EXTENSION:  # a movie: with its settings
                        self.open_window_with_state(*self._read_movie_file(path))
                    elif suffix == session.DATA_EXTENSION:  # a saved window: with its settings
                        self.open_window_with_state(*session.read_data_file(path))
                    else:
                        for dataset in self._images_to_open(load_file(path)):
                            self.add_data_window(dataset, options)
                except UnsupportedFileError as exc:
                    unsupported.append(Path(path))
                    errors.append(f"{path.name}: {exc} (try File ▸ Heuristic Open)")
                except (ReaderError, OSError) as exc:
                    errors.append(f"{path.name}: {exc}")
                except Exception as exc:  # reader bug or unexpected file variant
                    errors.append(f"{path.name}: unexpected {type(exc).__name__}: {exc}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if len(paths) == 1 and unsupported:  # one unknown file: offer to describe its layout
            answer = QtWidgets.QMessageBox.question(
                self, "Unknown file format",
                f"No reader recognises “{unsupported[0].name}”.\n\nOpen it with Heuristic Open "
                "(describe the layout of the data: header, size, data type...)?")
            if answer == QtWidgets.QMessageBox.StandardButton.Yes:
                self.heuristic_open_dialog(unsupported[0])
            return
        self._report(len(paths), errors)

    # ---------------------------------------------- files from outside (user's wish, :mod:`.launch`)
    def open_from_outside(self, paths: list[Path]) -> None:
        """Files and folders dropped on the window or given to the program (Open with, a double click on a file, the
        command line — :class:`.launch.IncomingFiles`): the window brought to the front, the files opened as
        File ▸ Open opens them (sessions too), a folder shown in the data browser."""
        self._bring_to_front()
        folders = [Path(p) for p in paths if Path(p).is_dir()]
        files = [Path(p) for p in paths if not Path(p).is_dir()]
        if folders:  # (several: the last one — a browser shows one folder)
            self.show_folder(folders[-1])
        if files:
            self.open_paths(files)

    def show_folder(self, folder: Path) -> None:
        """``folder`` in the data browser used last (a new one when none is open)."""
        window = self.browser_window
        if window is None:
            self.open_browser(str(folder))
            return
        window.widget().set_folder(str(folder))
        if window.isMinimized():
            window.showNormal()
        self.mdi.setActiveSubWindow(window)

    def _bring_to_front(self) -> None:
        if self.isMinimized():
            self.setWindowState((self.windowState() & ~QtCore.Qt.WindowState.WindowMinimized)
                                | QtCore.Qt.WindowState.WindowActive)
        self.raise_()
        self.activateWindow()

    def dragEnterEvent(self, event) -> None:  # noqa: N802 (Qt's name)
        if not launch.accept_file_drag(event):  # (files of the computer only, taken as a copy)
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if not launch.accept_file_drag(event):
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = launch.dropped_paths(event.mimeData())
        if not paths or not launch.accept_file_drag(event):
            super().dropEvent(event)
            return
        self.incoming.add(paths)  # (opened once the drop is over: the program they come from is not kept waiting)

    @staticmethod
    def _read_movie_file(path: Path) -> tuple[MovieData, dict]:
        """(movie, its window's settings) of a movie file of this program (other programs' .mpp movies: refused)."""
        try:
            dataset, state = session.read_data_file(path)
        except Exception:  # (not an archive of this program: e.g. another program's movie)
            dataset = None
        if not isinstance(dataset, MovieData):
            raise ReaderError(f"not a movie saved by {APP_NAME} (other programs' {session.MOVIE_EXTENSION} movies "
                              "cannot be read)")
        return dataset, state

    def open_line_spectroscopy(self, paths: list[Path]) -> None:
        """Combine single-spectrum files into one line spectroscopy window."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            if all(line_index(Path(p)) is not None for p in paths):
                line = read_vert_line(paths)  # *.L0001.VERT series
            else:
                spectra = []
                for path in sorted(paths, key=lambda p: Path(p).name):
                    spectra += [d for d in load_file(path) if isinstance(d, SpectrumData)]
                if len(spectra) < 2:
                    raise ReaderError("Select at least two spectrum files")
                line = spectra_to_line(spectra, name=f"Line ({len(spectra)} spectra)")
            self.add_data_window(line)
        except Exception as exc:  # shown to the user instead of only printed to the console
            QtWidgets.QMessageBox.warning(self, "Line spectroscopy", f"Could not combine the spectra:\n{exc}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def add_data_window(self, dataset, options: dict[str, bool] | None = None) -> QtWidgets.QMdiSubWindow:
        widget = create_data_window(dataset, options)
        widget.open_dataset.connect(lambda other: self.add_data_window(other))
        # (a window with its display settings: Create window of a cut, a QPI stack's cuts and transforms)
        widget.open_with_state.connect(self._open_from_fft)
        widget.active_plot_changed.connect(self._update_tool_context)
        widget.data_readout_ended.connect(self._data_readout_ended)  # (Esc in the window)
        widget.axis_double_clicked.connect(lambda plot, side, w=widget: self._axis_double_clicked(w, plot, side))
        widget.legend_double_clicked.connect(lambda plot, curve, w=widget: self._legend_double_clicked(w, curve))
        widget.curve_double_clicked.connect(lambda plot, curve, w=widget: self._curve_double_clicked(w, curve))
        if isinstance(widget, GridWindow):  # its topography: linked to it (marker, Replace image)
            widget.topography_requested.connect(lambda w=widget: self.open_grid_topography(w))
        if isinstance(widget, QPIWindow):  # (the Fourier transform's choices kept)
            widget.store = self.settings
        if isinstance(widget, SpectrumWindow):  # ticking curves changes what Show average can do
            widget.channel_list.itemChanged.connect(lambda *_: self._update_curve_actions())
        if widget.x_offset_check is not None:  # Bias auto offset correction: its button follows the tick box
            widget.x_offset_check.toggled.connect(lambda *_: self._update_curve_actions())
        if widget.lockin is not None:  # Lock-in calibration: its button follows the tick box (and its settings window)
            widget.lockin.changed.connect(self._update_lockin_action)
        window = self.mdi.addSubWindow(widget)
        window.setWindowIcon(window_icon.blank_icon())  # (the program's logo only on the main window, user's wish)
        window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        window.installEventFilter(self)  # Settings ▸ Ask before discarding modified files
        window.resize(self._opening_size(window, widget))
        window.show()
        self.mdi.setActiveSubWindow(window)
        self._update_edit_actions()
        self._update_tool_context()
        return window

    def _images_to_open(self, datasets: list) -> list:
        """Files holding several images: one window, one window per image, or ask
        (Settings ▸ Action when opening Multiple Image files)."""
        mode = representation.current().multiple_images
        result = []
        for dataset in datasets:
            several = isinstance(dataset, ImageData) and not isinstance(dataset, MovieData) and len(dataset.channels) > 1
            if not several or mode == "one_window" or (mode == "ask" and not self.ask_extract_images(dataset)):
                result.append(dataset)
                continue
            result += [dataclasses.replace(dataset, name=f"{dataset.name} [{channel.label}]", channels=[channel])
                       for channel in dataset.channels]
        return result

    def ask_extract_images(self, dataset) -> bool:
        """Open each image of ``dataset`` in its own window?"""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.ArrowCursor)
        try:
            answer = QtWidgets.QMessageBox.question(
                self, "Multiple image file",
                f"“{dataset.name}” holds {len(dataset.channels)} images.\n\n"
                "Open each image in its own window?  (No: one window with a channel box)")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        return answer == QtWidgets.QMessageBox.StandardButton.Yes

    # ----------------------------------------------------- representation
    def representation_dialog(self) -> None:
        """File ▸ Settings..."""
        dialog = RepresentationDialog(representation.current(), [label for label, _ in file_type_choices()], self,
                                      scanner=self.preview_scanner)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.apply_representation(dialog.settings())

    def apply_representation(self, settings: RepresentationSettings) -> None:
        """Use and save new representation settings; open windows and the browser follow them."""
        settings = settings.checked()
        representation.set_current(settings)  # (the file types ignored too: the File Type entries change)
        labels = [label for label, _ in file_type_choices()]
        index = file_type_index(labels, settings.browser_file_type)
        if index >= 0:
            settings.browser_file_type = labels[index]
        settings.save(self.settings)
        representation.apply_program_font(settings)
        if language.set_language(settings.language):  # (Language: every open window at once, the watermark too)
            self.mdi.set_watermark(watermark.watermark_text())
            self.menu_search.retranslate()  # (the manual: in Spanish and Chinese too, else in English)
            if self._manual is not None:
                try:
                    self._manual.retranslate()
                except RuntimeError:  # (closed)
                    pass
        for window in self.browser_windows:
            window.widget().apply_settings(settings.browser_file_type, settings.thumbnail_filters,
                                           settings.preview_curves())
        for window in self.data_windows():
            window.widget().apply_representation(settings)
        self._update_tool_context()
        self._apply_preview_cache(settings)
        self.statusBar().showMessage("Settings saved (palette and colour bar: for new windows)"
                                     if language.current() == language.DEFAULT else language.tr("Settings saved"), 6000)

    # ------------------------------------------- Preview Cache (Settings, user's wish)
    def start_background_work(self) -> None:
        """The program runs (app.run): the browser's previews kept on disk and the background scanner of the
        watched folders, as Settings ▸ Preview Cache says."""
        self._background = True
        self._apply_preview_cache(representation.current())
        self.incoming.set_ready()  # (the files the program was started for, or given to it meanwhile: opened now)

    def _apply_preview_cache(self, settings: RepresentationSettings) -> None:
        """The cache folder the browsers use, and the scanner started again (a new pass) or stopped."""
        if not self._background:
            return
        preview_cache.configure(settings.preview_disk_cache, settings.preview_cache_folder, settings.preview_cache_mb)
        if settings.preview_disk_cache and settings.scan_enabled and settings.scan_folders:
            scan = preview_cache.ScanSettings(
                folders=tuple(settings.scan_folders), subfolders=settings.scan_subfolders, order=settings.scan_order,
                delay_ms=settings.scan_delay_ms, pause_min=settings.scan_pause_min,
                skip_online=settings.scan_skip_online, options=dict(settings.thumbnail_filters),
                size=PREVIEW_SIZES[self.preview_size()], lut=colormaps.lookup_table(settings.palette_name()),
                curves=settings.preview_curves())
            self.preview_scanner.start(scan, name_matcher(file_type_choices()[0][1]))  # (All Supported Files)
        else:
            self.preview_scanner.stop()

    # ------------------------------------------------- unsaved processing
    def ask_discard(self, widgets: list[DataWindow | DataBookWindow]) -> bool:
        """Close windows whose data were processed, or data books holding values?  (Settings ▸ Ask before
        discarding.)"""
        lines = [f"• {w.book.name}: its values (File ▸ Session ▸ Save keeps them)" if isinstance(w, DataBookWindow)
                 else f"• {w.dataset.name}: {w.processing_text()}" for w in widgets[:10]]
        if len(widgets) > 10:
            lines.append(f"• ... and {len(widgets) - 10} more")
        books = any(isinstance(w, DataBookWindow) for w in widgets)
        answer = QtWidgets.QMessageBox.question(
            self, "Discard processing",
            ("These windows hold work that is not saved:\n\n" if books else
             "The processing of these windows is not saved:\n\n") + "\n".join(lines)
            + ("\n\nDiscard it?" if books else "\n\nDiscard it?  (File ▸ Save As ▸ SPM processed data keeps it)"))
        return answer == QtWidgets.QMessageBox.StandardButton.Yes

    def _modified(self, widgets) -> list[DataWindow | DataBookWindow]:
        if not representation.current().ask_discard:
            return []
        return [w for w in widgets if (isinstance(w, DataWindow) and w.processing_steps())
                or (isinstance(w, DataBookWindow) and w.has_data())]

    def eventFilter(self, watched, event) -> bool:
        if (event.type() == QtCore.QEvent.Type.Close and not self._quitting
                and isinstance(watched, QtWidgets.QMdiSubWindow)):
            modified = self._modified([watched.widget()])
            if modified and not self.ask_discard(modified):
                event.ignore()
                return True
        return super().eventFilter(watched, event)

    def _opening_size(self, window: QtWidgets.QMdiSubWindow, widget: QtWidgets.QWidget) -> QtCore.QSize:
        """The window's preferred size, kept inside the workspace (with its aspect when the window
        asks for it), but never so small that a control (e.g. the bias slider of a grid) is squeezed or hidden."""
        size = QtCore.QSize(*getattr(widget, "preferred_size", (640, 520)))
        area = self.mdi.viewport().size()
        if area.width() > 200 and area.height() > 200:
            bounded = size.boundedTo(area)
            keep = getattr(widget, "keep_aspect", False)
            size = size.scaled(bounded, QtCore.Qt.AspectRatioMode.KeepAspectRatio) if keep else bounded
        return size.expandedTo(window.minimumSizeHint())

    def _report(self, n_files: int, errors: list[str]) -> None:
        if errors:
            self._last_errors = "\n".join(errors)  # (Help ▸ Feedback and Bug Reports offers them in a bug report)
            self.statusBar().showMessage(f"{len(errors)} of {n_files} file(s) could not be loaded", 8000)
            invitation = language.tr(feedback.LOAD_ERRORS).format(menu=feedback.menu_path())
            QtWidgets.QMessageBox.warning(self, "Load errors", "\n".join(errors[:20]) + "\n\n" + invitation)
        else:
            self.statusBar().showMessage(f"Loaded {n_files} file(s)", 5000)

    def active_dataset(self):
        """Dataset of the active data window (for future processing tools)."""
        window = self.mdi.activeSubWindow()
        widget = window.widget() if window else None
        return widget.dataset if isinstance(widget, DataWindow) else None

    def close_data_windows(self) -> None:
        for window in self.mdi.subWindowList():
            if not isinstance(window.widget(), ImageBrowser):  # the data browsers stay
                window.close()

    # ---------------------------------------------------------------- help
    def show_manual(self, key: str | None = None) -> QtWidgets.QWidget:
        """Help ▸ User manual (F1): the manual's window (:class:`.manual.UserManualWindow`) — a window of its own,
        beside or behind the program, one at a time (shown again when open), on the page read last or ``key``."""
        from .manual import UserManualWindow  # (here: the manual's pages are read only when it is opened)

        window = self._manual
        if window is not None:
            try:
                window.isVisible()
            except RuntimeError:  # (deleted)
                window = None
        if window is None:
            window = UserManualWindow(self, store=self.settings)
            window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
            window.destroyed.connect(lambda *_args: setattr(self, "_manual", None))
            self._manual = window
        if key is not None:
            window.show_page(key)
        window.show()
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()
        return window

    def tool_bar_groups(self) -> dict[str, list[list[list[QtGui.QAction]]]]:
        """The tools of the main, Image and Curve tool bars (Help ▸ User manual ▸ The tool bars): for each tool bar,
        its groups in the program's order; a tool is its actions — one, or the actions of a button with a drop-down
        list (the first on the button)."""
        def actions_of(item: QtGui.QAction) -> list[QtGui.QAction]:
            widget = item.defaultWidget() if isinstance(item, QtWidgets.QWidgetAction) else None
            if isinstance(widget, QtWidgets.QToolButton) and widget.menu() is not None:
                return list(widget.menu().actions())
            return [] if isinstance(item, QtWidgets.QWidgetAction) else [item]

        def listed(groups: list[list[QtGui.QAction]]) -> list[list[list[QtGui.QAction]]]:
            found = [[tools for tools in (actions_of(item) for item in group) if tools] for group in groups]
            return [group for group in found if group]

        return {"Main tool bar": listed(self._main_tool_groups), "Image tool bar": listed(self._image_tool_groups),
                "Curve tool bar": listed(self._curve_tool_groups),
                "Data book tool bar": listed(self._book_tool_groups)}

    def show_formats(self) -> QtWidgets.QDialog:
        """Help ▸ Supported file formats: one row per software (user's wish: e.g. every Nanosurf format in the
        Nanosurf row), its formats and their files one per line in it — the window as wide as the lines (not taller),
        scrolling only on a screen too small for it."""
        vendors: dict[str, list] = {}
        others: list[str] = []
        for reader in registered_readers():
            if not reader.listed:  # (user's wish: the less common formats only by their extensions, under the table)
                plain = (p.replace("*.[0-9][0-9][0-9]", ".001…").replace("*", "") for p in reader.patterns)
                others.extend(p for p in plain if p not in others)
                continue
            vendors.setdefault(reader.vendor, []).append(reader)  # (the software's rows: where it first comes)
        rows = []
        for vendor, readers in vendors.items():
            for k, reader in enumerate(readers):  # (a line per format, the software's cell spanning its lines)
                note = " <i>(experimental)</i>" if reader.experimental and "experimental" not in reader.name else ""
                software = f"<td nowrap valign='top' rowspan='{len(readers)}'>{vendor}</td>" if k == 0 else ""
                rows.append(f"<tr>{software}<td nowrap>{reader.name}{note}</td>"
                            f"<td nowrap>{', '.join(reader.patterns)}</td></tr>")
        table = QtWidgets.QLabel("<style>td, th { padding-right: 16px; }</style>"
                                 "<table cellspacing='0' cellpadding='3'><tr><th align='left'>Software</th>"
                                 "<th align='left'>Format</th><th align='left'>Files</th></tr>"
                                 + "".join(rows) + "</table>")
        table.setTextFormat(QtCore.Qt.TextFormat.RichText)
        table.setWordWrap(False)
        table.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        table.setContentsMargins(4, 4, 4, 4)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(table)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        icon = QtWidgets.QLabel()
        icon.setPixmap(self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_MessageBoxInformation)
                       .pixmap(32, 32))
        icon.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        also = QtWidgets.QLabel(f"Also read: {', '.join(others)}" if others else "")
        also.setWordWrap(True)
        also.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        also.setVisible(bool(others))
        trademarks = QtWidgets.QLabel(f"<small>{TRADEMARK_NOTICE}</small>")
        trademarks.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Supported file formats")
        buttons.accepted.connect(dialog.accept)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(icon)
        top.addWidget(scroll, 1)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addLayout(top, 1)
        layout.addWidget(also)
        layout.addWidget(trademarks)
        layout.addWidget(buttons)
        # as large as the table (wide lines, no wrapping), within most of the screen
        needed = table.sizeHint()
        screen = (self.screen() or QtGui.QGuiApplication.primaryScreen()).availableGeometry()
        width = min(needed.width() + 32 + 60, int(screen.width() * 0.9))
        height = min(needed.height() + 120, int(screen.height() * 0.9))
        dialog.resize(width, height)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()
        return dialog

    def show_feedback(self) -> QtWidgets.QDialog:
        """Help ▸ Feedback and Bug Reports (:mod:`.feedback`): the error messages of the files opened last offered in
        a bug report."""
        return feedback.show_feedback(self, self._last_errors)

    def show_about(self) -> None:
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle(f"About {APP_NAME}")
        box.setIconPixmap(self.windowIcon().pixmap(96, 96))  # the program's logo
        box.setTextFormat(QtCore.Qt.TextFormat.RichText)
        box.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextBrowserInteraction)
        source = (f"<b>Source code and updates:</b> <a href='{REPOSITORY_URL}'>{REPOSITORY_URL}</a><br>"
                  f"<b>DOI:</b> <a href='{DOI_URL}'>{DOI}</a><br>")
        inspiration = html.escape(INSPIRATION).replace(WSXM_URL, f"<a href='{WSXM_URL}'>{WSXM_URL}</a>")
        box.setText(
            f"<b>{APP_NAME}</b> {__version__} — {APP_TAGLINE}<br><br>Reads, displays and analyses scanning probe microscopy "
            "(STM, STS, AFM) data. The supported file formats are listed in Help ▸ Supported File Formats. "
            f"{inspiration}<br><br>"
            f"<b>Author:</b> {AUTHOR} ({AUTHOR_AFFILIATION})<br>"
            f"<b>Email:</b> <a href='mailto:{AUTHOR_EMAIL}'>{AUTHOR_EMAIL}</a><br>{source}<br>"
            f"{COPYRIGHT}<br>"
            f"Open-source software, licensed under the <a href='{LICENSE_URL}'>{LICENSE_NAME}</a>.<br><br>"
            f"{feedback.about_html()}<br><br>"
            f"<b>Citing {APP_NAME}.</b> {html.escape(CITATION_REQUEST)}<br><br>"
            f"<b>How it was made.</b> {html.escape(AI_ACKNOWLEDGEMENT)}<br><br>"
            f"<small>{html.escape(LICENSE_TERMS)} Third-party software used by the program — Python (PSF License), Qt for "
            "Python / PySide6 (LGPL v3), pyqtgraph (MIT), NumPy, SciPy and h5py (BSD 3-Clause), Matplotlib (Matplotlib "
            "License, BSD-style) and their dependencies — is not part of the program and remains under its own "
            "licences and copyright. Full terms: Help ▸ License and Third-Party Notices.</small>")
        box.exec()

    def show_license(self) -> QtWidgets.QDialog:
        """Help ▸ License and Third-Party Notices: the program's LICENSE (GNU GPL v3) and the notices of the
        third-party software it uses, as written in the files next to the program (or next to its executable) or in
        its "docs" folder."""
        roots = [Path(__file__).resolve().parents[2]]
        if getattr(sys, "frozen", False):
            roots.insert(0, Path(sys.executable).resolve().parent)
        tabs = QtWidgets.QTabWidget()
        for name in LICENSE_FILES:
            places = [folder / name for root in roots for folder in (root, root / "docs")]
            path = next((place for place in places if place.is_file()), places[-1])
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                text = (f"The file {name} is missing from this copy of the program.\n\n{COPYRIGHT}\n{LICENSE_NOTICE}"
                        f"\n\nThe full text of the {LICENSE_NAME}: {LICENSE_URL}\n\n{CITATION_REQUEST}"
                        f"\n\nA complete copy of the program: {REPOSITORY_URL}")
            view = QtWidgets.QTextBrowser()
            view.setOpenExternalLinks(True)
            if name.endswith(".md"):
                view.setMarkdown(text)
            else:
                view.setPlainText(text)
                view.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
            tabs.addTab(view, "License" if name == "LICENSE" else "Third-party notices")
        note = QtWidgets.QLabel(f"{COPYRIGHT} — open-source software under the {LICENSE_NAME}.")
        note.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle(f"{APP_NAME}: License and Third-Party Notices")
        buttons.rejected.connect(dialog.reject)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(tabs, 1)
        layout.addWidget(note)
        layout.addWidget(buttons)
        dialog.resize(860, 640)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()
        return dialog

    def closeEvent(self, event) -> None:
        modified = self._modified([w.widget() for w in (*self.data_windows(), *self.data_books())])
        if modified and not self.ask_discard(modified):
            event.ignore()
            return
        editor = self._routine_editor  # (a routine changed and not saved: asked first)
        if editor is not None and not self._quitting and not editor.ask_to_save():
            event.ignore()
            return
        self._quitting = True  # no second question for each window
        self._theme_timer.stop()  # (a closed window no longer changes the program's theme by its schedule)
        for stop in (self._stop_profile, self._stop_image_zoom, self._stop_local_plane,  # the mouse tools let go
                     self._stop_extremes):
            try:
                stop()
            except RuntimeError:  # (never keep the program from closing)
                pass
        self.settings.setValue("main/geometry", self.saveGeometry())
        if self.file_server is not None:  # (a file opened from now on starts a new copy of the program)
            self.file_server.close()
        if self._manual is not None:  # (a window of its own: it closes with the program)
            try:
                self._manual.close()
            except RuntimeError:
                pass
        if self.preview_scanner.running():  # (gone at once, not frozen while the scanner finishes the file it draws)
            self.hide()
        self.preview_scanner.stop(wait_ms=60000)  # (the file being drawn finishes: its thread never left running)
        super().closeEvent(event)
