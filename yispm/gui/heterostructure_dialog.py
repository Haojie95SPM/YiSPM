# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges (user's wish): the edges of the 2D materials of a van
der Waals stack (graphene, hBN, graphite...) drawn on its optical picture, from AFM images of the stack — which show the
stacking, on a small field — and from the optical picture — which shows the whole device, but hardly the stacking.

The window has three parts:

1. **AFM images**: the channels of the calibrated image windows of the workspace (topography, phase, amplitude...),
   ticked to be used (as processed in their windows, or as recorded); the one chosen is shown.
2. **Optical picture**: a picture file or a picture of the workspace, shown in its natural colours, with its
   calibration (typed, or measured on its scale bar).  The AFM frames are drawn on it at their true size and
   proportions (their scanner offsets kept: frames of one session keep their places relative to each other), the AFM
   image chosen over it; they are placed by dragging (the centre handle moves, the corner handle turns), by *Auto
   align* (their edges matched with the picture's), or by point pairs (a point clicked on an AFM image, then the same
   on the picture).  The metal contacts (gold pads) can be left out of the picture's regions and of the alignment.
3. **Result**: the outlines of the materials on the picture.  A material is found from points clicked on it — on an
   AFM image (its region there: the pixels connected to a point with the ticked channels within a tolerance) and on the
   picture (by colour, where the AFM images do not reach); inside an AFM frame where it was picked its AFM region
   counts, elsewhere its picture region.  The lines are styled (colour, width, solid, dashed, dotted...) and the
   outlines adjusted by hand (:mod:`.heterostructure_window`); *Create window* opens the picture with its outlines in a
   window of the workspace.

The computations are in :mod:`yispm.processing.heterostructure`.
"""

from __future__ import annotations

import dataclasses
import datetime
import json
import math
import re
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import ImageData
from ..processing import heterostructure as hs
from . import colormaps, representation
from .clipboard import HIDDEN_IN_COPIES
from .data_windows import ImagePlot, ImageWindow
from .heterostructure_window import (Material, OutlineLayer, OutlinesEditor, default_materials, install_layer_keys,
                                     picture_colours)
from .tool_help import HELP_TIP, show_tool_help

STATE_KEY = "heterostructure/state"
SAME_SCAN_SECONDS = 30  # (the files of one scan, a channel each, are written within seconds; a scan takes minutes)
CALIBRATIONS_KEY = "heterostructure/calibrations"  # {"width x height" of the picture: metres per pixel found}
NEAR, NEAR_ACCEPT, REMEMBER_SCORE = 1.15, 0.55, 0.5  # (the calibration found before: ±15 %, kept if the match scores)
MAX_PICTURE_PIXELS = 4_000_000  # larger pictures are reduced (the analysis and the result window stay quick)
DEFAULT_CALIBRATION = 100.0     # nm per picture pixel, before it is measured
CONTACTS = {"keep": "Keep them", "auto": "Leave out (found by colour)", "picked": "Leave out (colour picked)"}
CONTACT_RGBA = (255, 0, 255, 80)
PAIR_COLOUR = (255, 140, 0)
FRAME_COLOUR, OTHER_FRAME_COLOUR = (255, 220, 0), (255, 255, 255)
HANDLE_Z = 45
AFM_SMOOTH_MAX = 6.0  # the largest smoothing of an AFM region (its pixels)

DETECTION = {"afm": {}, "optical": [], "afm_tolerance": 8.0, "optical_tolerance": 6.0, "fill": True, "smooth": 1.0,
             "simplify": 0.7, "smallest": 30, "by_hand": False}

HELP = """
<h3>vdW heterostructure edges</h3>
<p><b>What it does</b><br>
Draws the edges of the 2D materials of a van der Waals stack (graphene, hBN, graphite... or any other) on its optical
picture.  On the optical picture the stacking can hardly be seen; on the AFM images it can, but over a smaller field.
The tool puts the AFM images on the picture at their true size and finds each material on both: inside the AFM frames
from the AFM images, elsewhere from the picture's colours.  The result is the picture with the outlines and their
legend, opened in a window of the workspace.</p>
<p><b>How to use it</b></p>
<ol>
<li><b>AFM images</b>: tick the images to use — several channels of a scan (topography, phase, amplitude...) and several
scans.  They are taken as processed in their windows (level them there first), unless <i>As processed in their
windows</i> is off.  Click one to show it.</li>
<li><b>Optical picture</b>: <i>Open picture...</i>, or choose a picture of the workspace — one that shows the whole
device.  The AFM frames ticked are then found on it at once (<i>Auto align</i>): their edges are matched with the
picture's over every angle (± the angle range; 180°: a whole turn) and every size, and the AFM frames' true sizes give
the picture's calibration (nm per pixel) — nothing to type.  The scans share the angle and the calibration, each at its
own place (the stage moved between them); <i>Move together</i> (on when the scans have their own scanner offsets)
keeps their places relative to each other instead.  <i>Next match</i> shows the next guess.  The calibration found is
remembered for pictures of the same size (one camera, one objective) and tried first the next time.  If you know the
calibration (typed, or <i>Measure scale bar</i>: click both ends of the picture's scale bar, then type its length),
<i>Fixed</i> keeps it.</li>
<li><b>Adjust the placement</b> if needed: drag the round handle (moves the frame) and the square one (turns it; also
scales it when the calibration is not fixed), type the angle, or <i>Point pairs</i>: click a point of an AFM image, then
the same point on the picture, two pairs or more.  <i>Mirrored</i>: a camera that mirrors the picture.  The slider sets
how much of the AFM image shows over the picture.</li>
<li><b>Metal contacts</b>: leave the gold pads out (found by their colour, or by the colour you pick on them): they are
then never part of a material found on the picture.</li>
<li><b>Materials</b> (Result): choose one in the table (or add one), then click it on an AFM image — and on the picture
where the AFM images do not reach and it can be seen.  Each point adds the pixels connected to it whose values are
within the tolerance (AFM: % of each ticked channel's range; picture: colour difference ΔE).  A right click removes the
nearest point.  <i>Fill holes</i>, <i>Smoothness</i>, <i>Simplify</i> and <i>Smallest part</i> clean the outline.</li>
<li><b>Lines</b>: colour, width and style (solid, dash, dot...) of each material, shown or not, in the legend or not;
the legend's corner and size.</li>
<li><b>Adjust by hand</b>: <i>Edit points</i> — drag a point, double-click a side to add one, right-click a point (or
Delete) to remove it; <i>Draw by hand</i> — click the corners of a new outline, double-click (or Enter) to close it.  A
material changed by hand is no more redrawn from its points until its points or settings change.  <i>Undo</i>
(Ctrl+Z) takes the last change back.</li>
<li><i>Create window</i> opens the picture (its true size: its scale bar measures it) with the outlines and the legend
in a window of the workspace; there <i>Outlines...</i> restyles and adjusts them, and they are copied and saved with the
picture.</li>
</ol>
<p><b>Good to know</b></p>
<ul>
<li>The AFM frames keep their true size and proportions: matched with the picture, they give its calibration.
Pictures larger than 4 megapixels are reduced first (their pixels then count for the calibration).</li>
<li>The alignment's score is the correlation of the edges (−1…1; each scan's in brackets): above about 0.4 a good match;
when it is low, check it, try <i>Next match</i>, or use point pairs.  Use the topography (it is matched first) and level
it in its window; particles and jumps of scan lines are left out by the match.</li>
<li>Inside an AFM frame where a material was picked, the AFM image decides (where the picture cannot show it); its
outline may then follow the frame's edge where the material goes on outside: extend it by hand, or pick the material on
the picture too.</li>
</ul>
"""


@dataclasses.dataclass
class AfmSource:
    """A channel of an image window of the workspace offered as an AFM image."""

    window: ImageWindow
    channel: int
    key: tuple = ()  # the scan it belongs to (:func:`scan_keys`): one placement, the features of its channels together

    @property
    def row(self) -> tuple[int, int]:
        """The row of the list (the window and its channel)."""
        return id(self.window), self.channel


def scan_time(dataset) -> float | None:
    """When a scan was recorded (seconds), from the date of its file ("14/12/2026 14:54:14", "2026:12:14 14:54:14"…),
    or None."""
    text = str((dataset.info or {}).get("Date") or (dataset.metadata or {}).get("Date") or "")
    numbers = re.findall(r"\d+", text)
    if len(numbers) < 6:
        return None
    a, b, c, hours, minutes, seconds = (int(n) for n in numbers[:6])
    year, month, day = (a, b, c) if len(numbers[0]) == 4 else (c, b, a)
    try:
        return datetime.datetime(year, month, day, hours, minutes, seconds).timestamp()
    except (ValueError, OverflowError):
        return None


def scan_keys(windows) -> dict[int, tuple]:
    """The scan of each window (by ``id``): windows of one frame recorded within :data:`SAME_SCAN_SECONDS` of each
    other are the files of one scan (one per channel, written one after another); without a time, each window its
    own."""
    keys: dict[int, tuple] = {}
    scans: list[tuple[tuple, float, tuple]] = []
    for window in windows:
        ds = window.dataset
        when = scan_time(ds)
        if when is None:
            keys[id(window)] = ("window", id(window))
            continue
        signature = (round(float(ds.x_size), 15), round(float(ds.y_size), 15), round(float(ds.x_offset), 15),
                     round(float(ds.y_offset), 15), round(float(ds.angle or 0.0), 6),
                     tuple(sorted({tuple(c.data.shape) for c in ds.channels})))
        key = next((k for s, t, k in scans if s == signature and abs(t - when) <= SAME_SCAN_SECONDS), None)
        if key is None:
            key = ("scan", id(window))
            scans.append((signature, when, key))
        keys[id(window)] = key
    return keys


def is_topography(name: str) -> bool:
    """A channel of heights (its edges are the picture's best match)."""
    name = name.lower()
    return any(word in name for word in ("height", "topo")) or name.split(" ")[0] in ("z", "z-axis", "zsensor")


@dataclasses.dataclass
class Picture:
    """The optical picture: its colours (rows × cols × 3, 0…255), name, file, channels (for the result window) and its
    colours in L*a*b* (smoothed: for the regions)."""

    rgb: np.ndarray
    name: str
    path: str
    channels: list
    note: str = ""
    lab: np.ndarray | None = None
    smooth_lab: np.ndarray | None = None

    @property
    def shape(self) -> tuple[int, int]:
        return self.rgb.shape[0], self.rgb.shape[1]


def qimage_rgb(image: QtGui.QImage) -> np.ndarray:
    """A QImage's colours as rows × cols × 3 (uint8)."""
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    width, height, line = image.width(), image.height(), image.bytesPerLine()
    data = np.frombuffer(image.constBits(), dtype=np.uint8, count=line * height).reshape(height, line)
    return np.array(data[:, :width * 3].reshape(height, width, 3))


def is_afm_window(window) -> bool:
    """An image window whose image can be put on the picture: a calibrated frame (metres), not a picture."""
    from .heterostructure_window import HeterostructureWindow
    from .movie import MovieWindow

    if not isinstance(window, ImageWindow) or isinstance(window, (MovieWindow, HeterostructureWindow)):
        return False
    ds = window.dataset
    return (not ds.axes and ds.x_size > 0 and ds.y_size > 0 and ds.xy_unit == "m"
            and picture_colours(ds) is None)


def _spin(low: float, high: float, value: float, decimals: int, suffix: str, tip: str,
          step: float = 1.0) -> QtWidgets.QDoubleSpinBox:
    spin = QtWidgets.QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setDecimals(decimals)
    spin.setSingleStep(step)
    spin.setValue(value)
    spin.setSuffix(suffix)
    spin.setToolTip(tip)
    spin.setKeyboardTracking(False)
    return spin


def _header(text: str) -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(f"<b>{text}</b>")
    return label


def _panel_plot() -> ImagePlot:
    """A map of the window: no menu on a right click (it removes a point), no colour bar."""
    plot = ImagePlot()
    plot.plot.setMenuEnabled(False)
    plot.plot.vb.setMenuEnabled(False)
    plot.set_colorbar_visible(False)
    plot.setMinimumSize(260, 240)
    return plot


class HeterostructureDialog(QtWidgets.QDialog):
    """The window of vdW heterostructures edges (see the module's description).  ``image_windows()`` gives the image
    windows of the workspace; ``active``: the active window (its image ticked first)."""

    open_dataset = QtCore.Signal(object, dict)  # the result to open: (dataset, its display settings)
    status = QtCore.Signal(str)

    TITLE = "vdW heterostructure edges"

    def __init__(self, image_windows: Callable[[], list], parent=None, store: QtCore.QSettings | None = None,
                 active=None):
        super().__init__(parent)
        self.setWindowTitle(self.TITLE)
        self.image_windows = image_windows
        self.store = store
        self.sources: list[AfmSource] = []
        self.placements: dict[int, hs.Placement] = {}
        self.picture: Picture | None = None
        self.contacts: np.ndarray | None = None
        self._contact_colour: np.ndarray | None = None
        self.pairs: list[tuple[int, tuple[float, float], tuple[float, float], tuple[float, float]]] = []
        self._pending: tuple[int, float, float, float, float] | None = None  # (key, X, Y, row, col) of an AFM point
        self.alignments: list[hs.Alignment] = []
        self._alignment_index = 0
        self.click_mode: str | None = None
        self._scale_points: list[tuple[float, float]] = []
        self._features: dict = {}
        self._regions: dict[int, tuple] = {}  # material → (optical region, {key: AFM region})
        self._dirty: set[int] | None = None   # materials to find again (None: all)
        self._placing = False
        self._loading = False
        self._last_folder = ""
        self.align_on_open = True  # (Auto align as a picture is opened)
        self._alignment_groups: list[list] = []
        self._alignment_frames: dict = {}
        self._timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.update_outlines)

        # ---- 1. AFM images
        self.list_afm = QtWidgets.QListWidget()
        self.list_afm.setToolTip("The images of the workspace that can be put on the picture (calibrated frames): tick "
                                 "those to use — several channels of a scan, several scans; click one to show it")
        self.btn_refresh = QtWidgets.QPushButton("Refresh")
        self.btn_refresh.setToolTip("List the image windows of the workspace again")
        self.check_processed = QtWidgets.QCheckBox("As processed in their windows")
        self.check_processed.setChecked(True)
        self.check_processed.setToolTip("Use the images with the processing of their windows (plane, flatten...); off: "
                                        "as recorded")
        self.afm_plot = _panel_plot()
        self.label_afm = QtWidgets.QLabel(" ")
        self.label_afm.setWordWrap(True)
        afm = QtWidgets.QVBoxLayout()
        afm.addWidget(_header("1. AFM images"))
        afm.addWidget(self.list_afm)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.btn_refresh)
        row.addWidget(self.check_processed)
        row.addStretch(1)
        afm.addLayout(row)
        afm.addWidget(self.afm_plot, 1)
        afm.addWidget(self.label_afm)

        # ---- 2. the optical picture
        self.btn_open = QtWidgets.QPushButton("Open picture...")
        self.btn_open.setToolTip("Open the optical picture of the device (PNG, JPEG, TIFF, BMP...)")
        self.combo_pictures = QtWidgets.QComboBox()
        self.combo_pictures.setToolTip("Or a picture already open in the workspace")
        self.spin_calibration = _spin(0.001, 1e6, DEFAULT_CALIBRATION, 3, " nm/px",
                                      "The picture's calibration (the length of one of its pixels): found by Auto "
                                      "align from the AFM frames' true sizes — or typed, or measured on a scale bar, "
                                      "and Fixed", 1.0)
        self.check_fixed = QtWidgets.QCheckBox("Fixed")
        self.check_fixed.setToolTip("Keep the calibration typed or measured while the frames are aligned (off: Auto "
                                    "align finds it from the AFM frames' true sizes; point pairs and the corner handle "
                                    "change it)")
        self.btn_measure = QtWidgets.QPushButton("Measure scale bar")
        self.btn_measure.setCheckable(True)
        self.btn_measure.setToolTip("If the picture has a scale bar: click both ends of it, then type its length — the "
                                    "calibration follows and is fixed (not needed: Auto align finds it)")
        self.optical_plot = _panel_plot()
        self.spin_angle = _spin(-180.0, 180.0, 0.0, 2, " °", "The angle of the AFM frame shown on the picture "
                                "(counter-clockwise)", 0.5)
        self.spin_angle.setWrapping(True)
        self.check_mirrored = QtWidgets.QCheckBox("Mirrored")
        self.check_mirrored.setToolTip("The picture is mirrored relative to the AFM images (some cameras)")
        self.check_together = QtWidgets.QCheckBox("Move together")
        self.check_together.setChecked(False)
        self.check_together.setToolTip("The AFM frames keep their places relative to each other by their scanner "
                                       "offsets (scans of one stage position); off: each scan has its own place, the "
                                       "angle and the calibration shared (the stage moved between them).  Chosen from "
                                       "the scans ticked: off when some share their offsets")
        self.slider_opacity = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(0, 100)
        self.slider_opacity.setValue(60)
        self.slider_opacity.setToolTip("How much of the AFM image shows over the picture")
        self.btn_align = QtWidgets.QPushButton("Auto align")
        self.btn_align.setToolTip("Find the AFM frames ticked on the picture: their edges matched with the picture's, "
                                  "over ± the angle range, the calibration found from their true sizes (unless Fixed); "
                                  "done at once when a picture is opened")
        self.spin_range = QtWidgets.QSpinBox()
        self.spin_range.setRange(1, 180)
        self.spin_range.setValue(180)
        self.spin_range.setPrefix("± ")
        self.spin_range.setSuffix(" °")
        self.spin_range.setToolTip("The angles tried by Auto align around the present one (180°: a whole turn)")
        self.btn_next = QtWidgets.QPushButton("Next match")
        self.btn_next.setToolTip("Show the next best match found by Auto align (a nearly symmetric flake)")
        self.btn_next.setEnabled(False)
        self.btn_pairs = QtWidgets.QPushButton("Point pairs")
        self.btn_pairs.setCheckable(True)
        self.btn_pairs.setToolTip("Click a point on the AFM image, then the same point on the picture; two pairs or "
                                  "more place the frames (the more, the better)")
        self.btn_clear_pairs = QtWidgets.QPushButton("Clear pairs")
        self.btn_clear_pairs.setToolTip("Forget the point pairs")
        self.label_place = QtWidgets.QLabel(" ")
        self.label_place.setWordWrap(True)
        self.combo_contacts = QtWidgets.QComboBox()
        for key, text in CONTACTS.items():
            self.combo_contacts.addItem(text, key)
        self.combo_contacts.setToolTip("The metal contacts (gold pads) of the picture: kept, or left out of the "
                                       "materials found on the picture")
        self.btn_contact = QtWidgets.QPushButton("Pick colour")
        self.btn_contact.setCheckable(True)
        self.btn_contact.setToolTip("Click a contact on the picture: the pixels of its colour are left out")
        self.spin_contact = _spin(2.0, 80.0, 15.0, 1, " ΔE", "How far from the contacts' colour a pixel may be (colour "
                                  "difference)", 1.0)
        optical = QtWidgets.QVBoxLayout()
        optical.addWidget(_header("2. Optical picture"))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.btn_open)
        row.addWidget(self.combo_pictures, 1)
        optical.addLayout(row)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Calibration:"))
        row.addWidget(self.spin_calibration)
        row.addWidget(self.check_fixed)
        row.addWidget(self.btn_measure)
        row.addStretch(1)
        optical.addLayout(row)
        optical.addWidget(self.optical_plot, 1)
        grid = QtWidgets.QGridLayout()
        grid.addWidget(QtWidgets.QLabel("Angle:"), 0, 0)
        grid.addWidget(self.spin_angle, 0, 1)
        grid.addWidget(self.check_mirrored, 0, 2)
        grid.addWidget(self.check_together, 0, 3)
        grid.addWidget(QtWidgets.QLabel("AFM over it:"), 1, 0)
        grid.addWidget(self.slider_opacity, 1, 1, 1, 3)
        grid.addWidget(self.btn_align, 2, 0)
        grid.addWidget(self.spin_range, 2, 1)
        grid.addWidget(self.btn_next, 2, 2)
        grid.addWidget(self.btn_pairs, 3, 0)
        grid.addWidget(self.btn_clear_pairs, 3, 1)
        grid.addWidget(QtWidgets.QLabel("Metal contacts:"), 4, 0)
        grid.addWidget(self.combo_contacts, 4, 1, 1, 2)
        grid.addWidget(self.btn_contact, 4, 3)
        grid.addWidget(QtWidgets.QLabel("Colour tolerance:"), 5, 0)
        grid.addWidget(self.spin_contact, 5, 1)
        optical.addLayout(grid)
        optical.addWidget(self.label_place)

        # ---- 3. the result
        self.result_plot = _panel_plot()
        self.layer = OutlineLayer(self.result_plot, self._to_view, self._from_view)
        materials = default_materials()
        for material in materials:
            material.detection = json.loads(json.dumps(DETECTION))
        self.layer.set_materials(materials)
        self.layer.selected = 0
        self.editor = OutlinesEditor(self.layer)
        self.check_frames = QtWidgets.QCheckBox("Show the AFM frames")
        self.check_frames.setChecked(True)
        self.check_frames.setToolTip("Draw the AFM frames on the result (only here: not in the window created)")
        self.label_material = QtWidgets.QLabel(" ")
        self.label_material.setWordWrap(True)
        self.spin_afm_tolerance = _spin(0.1, 100.0, DETECTION["afm_tolerance"], 1, " %",
                                        "AFM: how far the values of a pixel may be from those of a point picked (% of "
                                        "each ticked channel's range)", 0.5)
        self.spin_optical_tolerance = _spin(0.5, 100.0, DETECTION["optical_tolerance"], 1, " ΔE",
                                            "Picture: how far the colour of a pixel may be from that of a point picked "
                                            "(colour difference)", 0.5)
        self.check_fill = QtWidgets.QCheckBox("Fill holes")
        self.check_fill.setChecked(True)
        self.check_fill.setToolTip("The holes inside the material belong to it (dust, bubbles...)")
        self.spin_smooth = _spin(0.0, 50.0, DETECTION["smooth"], 1, " px", "How much the outline is smoothed (picture "
                                 "pixels)", 0.5)
        self.spin_simplify = _spin(0.0, 50.0, DETECTION["simplify"], 2, " px", "Points of the outline left out where "
                                   "it changes by less than this (picture pixels)", 0.1)
        self.spin_smallest = QtWidgets.QSpinBox()
        self.spin_smallest.setRange(0, 10_000_000)
        self.spin_smallest.setValue(DETECTION["smallest"])
        self.spin_smallest.setSuffix(" px²")
        self.spin_smallest.setToolTip("Parts of the material smaller than this are left out (square picture pixels)")
        self.btn_clear_points = QtWidgets.QPushButton("Clear points")
        self.btn_clear_points.setToolTip("Forget the points picked on the chosen material")
        find = QtWidgets.QGroupBox("Find the chosen material")
        form = QtWidgets.QGridLayout(find)
        form.addWidget(self.label_material, 0, 0, 1, 4)
        form.addWidget(QtWidgets.QLabel("Tolerance AFM:"), 1, 0)
        form.addWidget(self.spin_afm_tolerance, 1, 1)
        form.addWidget(QtWidgets.QLabel("picture:"), 1, 2)
        form.addWidget(self.spin_optical_tolerance, 1, 3)
        form.addWidget(self.check_fill, 2, 0)
        form.addWidget(QtWidgets.QLabel("Smoothness:"), 2, 2)
        form.addWidget(self.spin_smooth, 2, 3)
        form.addWidget(QtWidgets.QLabel("Simplify:"), 3, 0)
        form.addWidget(self.spin_simplify, 3, 1)
        form.addWidget(QtWidgets.QLabel("Smallest part:"), 3, 2)
        form.addWidget(self.spin_smallest, 3, 3)
        form.addWidget(self.btn_clear_points, 4, 0)
        result = QtWidgets.QVBoxLayout()
        result.addWidget(_header("3. Result"))
        result.addWidget(self.result_plot, 1)
        result.addWidget(self.check_frames)
        result.addWidget(self.editor)
        result.addWidget(find)

        # ---- the window
        self.label_hint = QtWidgets.QLabel()
        self.label_hint.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close
                                             | QtWidgets.QDialogButtonBox.StandardButton.Help)
        self.btn_create = buttons.addButton("Create window", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_create.setToolTip("Open the picture with the outlines and their legend in a window of the workspace "
                                   "(this window stays open)")
        self.btn_create.setAutoDefault(False)
        for button in buttons.buttons():
            button.setAutoDefault(False)
        self.btn_create.clicked.connect(self.create_window)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Help).setToolTip(HELP_TIP)
        buttons.rejected.connect(self.close)
        buttons.helpRequested.connect(lambda: show_tool_help(self, self.TITLE, HELP))
        splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        for layout in (afm, optical, result):
            panel = QtWidgets.QWidget()
            layout.setContentsMargins(4, 0, 4, 0)
            panel.setLayout(layout)
            splitter.addWidget(panel)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setStretchFactor(2, 3)
        splitter.setChildrenCollapsible(False)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.label_hint)
        layout.addWidget(splitter, 1)
        layout.addWidget(buttons)
        self.resize(1500, 900)

        # ---- the items on the maps
        self.overlay = pg.ImageItem(axisOrder="row-major")
        self.overlay.setZValue(2)  # (over the picture's colours)
        self.optical_plot.plot.vb.addItem(self.overlay, ignoreBounds=True)
        self.contact_item = pg.ImageItem(axisOrder="row-major")
        self.contact_item.setZValue(3)
        self.optical_plot.plot.vb.addItem(self.contact_item, ignoreBounds=True)
        self.afm_tint = pg.ImageItem(axisOrder="row-major")
        self.afm_tint.setZValue(3)
        self.afm_plot.plot.vb.addItem(self.afm_tint, ignoreBounds=True)
        self.optical_tint = pg.ImageItem(axisOrder="row-major")
        self.optical_tint.setZValue(4)
        self.optical_plot.plot.vb.addItem(self.optical_tint, ignoreBounds=True)
        self.frame_items: list[pg.PlotCurveItem] = []
        self.result_frame_items: list[pg.PlotCurveItem] = []
        self.afm_seeds = pg.ScatterPlotItem(size=11, symbol="o", pen=pg.mkPen((0, 0, 0), width=1.5))
        self.optical_seeds = pg.ScatterPlotItem(size=11, symbol="o", pen=pg.mkPen((0, 0, 0), width=1.5))
        self.afm_pairs = pg.ScatterPlotItem(size=12, symbol="x", pen=pg.mkPen(PAIR_COLOUR, width=2.5))
        self.optical_pairs = pg.ScatterPlotItem(size=12, symbol="x", pen=pg.mkPen(PAIR_COLOUR, width=2.5))
        self.scale_marks = pg.PlotDataItem(pen=pg.mkPen((255, 255, 0), width=2), symbol="+", symbolSize=12,
                                           symbolPen=pg.mkPen((255, 255, 0), width=2))
        for plot, items in ((self.afm_plot, (self.afm_seeds, self.afm_pairs)),
                            (self.optical_plot, (self.optical_seeds, self.optical_pairs, self.scale_marks))):
            for item in items:
                item.setZValue(30)
                plot.plot.vb.addItem(item, ignoreBounds=True)
        self.handles = {}
        tips = (("centre", "o", 14, "The centre of the AFM frame: drag it to move the frame"),
                ("corner", "s", 12, "A corner of the AFM frame: drag it to turn the frame (and to scale it when the "
                                    "calibration is not fixed)"))
        for name, symbol, size, tip in tips:
            handle = pg.TargetItem(pos=(0, 0), size=size, symbol=symbol, pen=pg.mkPen((0, 0, 0), width=2),
                                   brush=pg.mkBrush(*FRAME_COLOUR, 220), hoverPen=pg.mkPen((255, 140, 0), width=3))
            handle.setZValue(HANDLE_Z)
            handle.setToolTip(tip)
            handle.setData(HIDDEN_IN_COPIES, True)
            handle.handle_name = name
            handle.sigPositionChanged.connect(self._handle_moved)
            handle.sigPositionChangeFinished.connect(lambda *_args: self.schedule())
            handle.hide()
            self.optical_plot.plot.vb.addItem(handle, ignoreBounds=True)
            self.handles[name] = handle

        # ---- connections
        self._map_clicks(self.afm_plot, self._afm_clicked)
        self._map_clicks(self.optical_plot, self._optical_clicked)
        self.list_afm.currentRowChanged.connect(lambda _row: self._source_shown())
        self.list_afm.itemChanged.connect(self._source_ticked)
        self.btn_refresh.clicked.connect(lambda: self.refresh_sources())
        self.check_processed.toggled.connect(self._processing_changed)
        self.btn_open.clicked.connect(lambda: self.open_picture())
        self.combo_pictures.activated.connect(self._picture_chosen)
        self.spin_calibration.valueChanged.connect(self._calibration_changed)
        self.btn_measure.toggled.connect(lambda on: self._click_mode("scale", on))
        self.btn_pairs.toggled.connect(lambda on: self._click_mode("pairs", on))
        self.btn_contact.toggled.connect(lambda on: self._click_mode("contact", on))
        self.btn_clear_pairs.clicked.connect(self.clear_pairs)
        self.spin_angle.valueChanged.connect(self._angle_typed)
        self.check_mirrored.toggled.connect(self._mirrored_changed)
        self.slider_opacity.valueChanged.connect(lambda value: self.overlay.setOpacity(value / 100.0))
        self.btn_align.clicked.connect(self.auto_align)
        self.btn_next.clicked.connect(self.next_match)
        self.combo_contacts.currentIndexChanged.connect(lambda _i: self.update_contacts())
        self.spin_contact.valueChanged.connect(lambda _v: self.update_contacts())
        self.check_frames.toggled.connect(lambda _on: self.update_frames())
        self.editor.changed.connect(self._outlines_edited)
        self.editor.selection_changed.connect(lambda _index: self._material_chosen())
        self.editor.material_added.connect(self._material_added)
        self.editor.material_removed.connect(lambda _index: self.schedule(None))
        self.editor.install_undo(self)
        install_layer_keys(self.layer, self)
        for spin in (self.spin_afm_tolerance, self.spin_optical_tolerance, self.spin_smooth, self.spin_simplify,
                     self.spin_smallest):
            spin.valueChanged.connect(self._detection_changed)
        self.check_fill.toggled.connect(self._detection_changed)
        self.btn_clear_points.clicked.connect(self.clear_points)

        self._restore()
        self.overlay.setOpacity(self.slider_opacity.value() / 100.0)
        self.editor.fill()
        self.editor.select(0)
        self.refresh_sources(active)
        self._update_hint()

    # ------------------------------------------------------------------------------------------- coordinates
    def _to_view(self, points: np.ndarray) -> np.ndarray:
        """Picture pixels (X right, Y down from its top-left corner) to the maps' view (Y up)."""
        p = np.asarray(points, dtype=float).reshape(-1, 2)
        rows = self.picture.shape[0] if self.picture is not None else 0
        return np.column_stack([p[:, 0], rows - p[:, 1]])

    def _from_view(self, points: np.ndarray) -> np.ndarray:
        return self._to_view(points)  # (its own inverse)

    def _map_clicks(self, plot: ImagePlot, handler) -> None:
        """``handler(button, row, col)`` for the clicks on the map of ``plot`` (fractional pixels, centres at whole
        numbers) that no item on it took."""
        def clicked(event) -> None:
            item = getattr(event, "currentItem", None)
            if event.isAccepted() and (getattr(item, "own_clicks", False) or isinstance(item, pg.TargetItem)):
                return
            if event.double() or plot.data is None or not plot.plot.vb.sceneBoundingRect().contains(event.scenePos()):
                return
            view = plot.plot.vb.mapSceneToView(event.scenePos())
            row, col = plot.pixel_coordinates(view)
            rows, cols = plot.data.shape
            if -0.5 <= row <= rows - 0.5 and -0.5 <= col <= cols - 0.5:
                handler(event.button(), row, col)

        plot.scene().sigMouseClicked.connect(clicked)

    # ----------------------------------------------------------------------------------------------- the AFM images
    def _windows(self) -> list:
        try:
            return list(self.image_windows())
        except RuntimeError:
            return []

    def refresh_sources(self, active=None) -> None:
        """The AFM images and the pictures of the workspace listed again (the ticks kept)."""
        windows = self._windows()
        ticked = {s.row for s in self.ticked_sources()}
        current = self.current_source()
        current_key = current.row if current is not None else None
        first = not self.sources
        afm_windows = [w for w in windows if is_afm_window(w)]
        self.list_afm.blockSignals(True)
        self.list_afm.clear()
        self.sources = []
        if first:
            chosen = active if active in afm_windows else (afm_windows[0] if afm_windows else None)
            if chosen is not None:
                try:
                    ticked = {(id(chosen), chosen.combo_channel.currentIndex())}
                except RuntimeError:
                    ticked = set()
        keys = scan_keys(afm_windows)
        for window in afm_windows:
            for k, channel in enumerate(window.dataset.channels):
                source = AfmSource(window, k, keys[id(window)])
                item = QtWidgets.QListWidgetItem(f"{window.dataset.name} — {channel.label}")
                item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.CheckState.Checked if source.row in ticked
                                   else QtCore.Qt.CheckState.Unchecked)
                self.list_afm.addItem(item)
                self.sources.append(source)
        keys = [s.row for s in self.sources]
        row = keys.index(current_key) if current_key in keys else next(
            (k for k, s in enumerate(self.sources) if s.row in ticked), 0 if self.sources else -1)
        self.list_afm.setCurrentRow(row)
        self.list_afm.blockSignals(False)
        if not self.sources:
            self.label_afm.setText("No calibrated image in the workspace: open the AFM images first, then Refresh.")
        live = {s.key for s in self.sources}
        self.placements = {k: p for k, p in self.placements.items() if k in live}
        self._features.clear()
        self.pairs = [p for p in self.pairs if p[0] in live]
        # the pictures of the workspace
        self.combo_pictures.blockSignals(True)
        self.combo_pictures.clear()
        self.combo_pictures.addItem("Pictures of the workspace…", None)
        for window in windows:
            if isinstance(window, ImageWindow) and picture_colours(window.dataset) is not None:
                self.combo_pictures.addItem(window.dataset.name, window)
        self.combo_pictures.blockSignals(False)
        self._update_together()
        self._place_new_frames()
        self._source_shown()
        self.schedule(None)

    def _update_together(self) -> None:
        """Move together: on when the scans ticked have their own scanner offsets (one stage position), off when some
        share one (the stage moved between them: each its own place, the angle and the calibration shared)."""
        frames = {}
        for source in self.ticked_sources():
            if source.key not in frames:
                frame = self.frame_of(source)
                if frame is not None:
                    frames[source.key] = frame
        values = list(frames.values())
        coincide = any(math.hypot(a.x - b.x, a.y - b.y) < 0.02 * max(abs(a.width), abs(b.width))
                       for k, a in enumerate(values) for b in values[k + 1:])
        self.check_together.blockSignals(True)
        self.check_together.setChecked(len(values) > 1 and not coincide)
        self.check_together.blockSignals(False)

    def ticked_sources(self) -> list[AfmSource]:
        return [s for k, s in enumerate(self.sources)
                if k < self.list_afm.count()
                and self.list_afm.item(k).checkState() == QtCore.Qt.CheckState.Checked]

    def current_source(self) -> AfmSource | None:
        row = self.list_afm.currentRow()
        return self.sources[row] if 0 <= row < len(self.sources) else None

    def afm_data(self, source: AfmSource, raw: bool = False) -> np.ndarray | None:
        """The image of ``source`` (as processed in its window, or as recorded — always with ``raw``); None when its
        window is gone."""
        try:
            if self.check_processed.isChecked() and not raw:
                return np.asarray(source.window.processed_data(source.channel), dtype=float)
            return np.asarray(source.window.dataset.channels[source.channel].data, dtype=float)
        except (RuntimeError, IndexError, ValueError, AttributeError):
            return None

    def frame_of(self, source: AfmSource) -> hs.Frame | None:
        data = self.afm_data(source)
        if data is None:
            return None
        return hs.Frame.of(source.window.dataset, data.shape)

    def _frames(self) -> dict[int, tuple[AfmSource, hs.Frame]]:
        """The frames used (a channel ticked), and that of the image shown: {key: (a source of it, its frame)}."""
        frames = {}
        current = self.current_source()
        for source in self.ticked_sources() + ([current] if current is not None else []):
            if source.key not in frames:
                frame = self.frame_of(source)
                if frame is not None:
                    frames[source.key] = (source, frame)
        return frames

    def _source_ticked(self, _item) -> None:
        self._features.clear()
        self._update_together()
        self._place_new_frames()
        self.update_frames()
        self.schedule(None)

    def _processing_changed(self) -> None:
        self._features.clear()
        self._source_shown()
        self.schedule(None)

    def _source_shown(self) -> None:
        """The AFM image chosen in the list: shown, put over the picture, its frame's handles."""
        source = self.current_source()
        data = self.afm_data(source) if source is not None else None
        if data is None:
            self.afm_plot.set_image(np.zeros((2, 2)), (0.0, 0.0, 1.0, 1.0))
            self.overlay.hide()
            self.label_afm.setText(" " if self.sources else self.label_afm.text())
            self.update_frames()
            return
        ds = source.window.dataset
        frame = hs.Frame.of(ds, data.shape)
        lut = colormaps.lookup_table(representation.current().palette_name())
        self.afm_plot.set_colormap(representation.current().palette_name())
        self.afm_plot.set_image(data, (0.0, 0.0, frame.width, frame.height))
        channel = ds.channels[source.channel]
        self.afm_plot.set_labels(("X", "m"), ("Y", "m"), (channel.name, channel.unit))
        self.label_afm.setText(f"{frame.cols} × {frame.rows} px, {frame.width * 1e6:.4g} × {frame.height * 1e6:.4g} µm "
                               f"(pixel {frame.pixel * 1e9:.4g} nm), centre ({frame.x * 1e6:.4g}, {frame.y * 1e6:.4g}) "
                               f"µm, scan angle {frame.angle:.4g}°")
        finite = data[np.isfinite(data)]
        low, high = (float(v) for v in (np.percentile(finite, [1, 99]) if finite.size else (0.0, 1.0)))
        if not high > low:  # (a flat image)
            high = low + (abs(low) or 1.0)
        self.overlay.setImage(np.nan_to_num(data, nan=low), levels=(low, high), autoLevels=False)
        self.overlay.setLookupTable(lut)
        self._place_new_frames()
        self.update_frames()
        self.update_marks()

    # ------------------------------------------------------------------------------------------- the optical picture
    def open_picture(self, path: str | None = None) -> bool:
        """Open the optical picture (a file chooser without ``path``).  True if read."""
        if path is None:
            formats = sorted({bytes(f).decode().lower() for f in QtGui.QImageReader.supportedImageFormats()})
            wanted = [f for f in ("png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp", "gif", "svg") if f in formats]
            patterns = " ".join(f"*.{f}" for f in wanted)
            path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, "Open the optical picture", self._last_folder,
                                                                  f"Pictures ({patterns});;All files (*)")
            if not path:
                return False
        QtGui.QImageReader.setAllocationLimit(0)  # (large microscope pictures)
        reader = QtGui.QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            QtWidgets.QMessageBox.warning(self, self.TITLE, f"The picture cannot be read: {reader.errorString()}")
            return False
        self._last_folder = str(Path(path).parent)
        note = ""
        pixels = image.width() * image.height()
        if pixels > MAX_PICTURE_PIXELS:
            factor = math.sqrt(MAX_PICTURE_PIXELS / pixels)
            width, height = image.width(), image.height()
            image = image.scaled(max(1, round(width * factor)), max(1, round(height * factor)),
                                 QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                 QtCore.Qt.TransformationMode.SmoothTransformation)
            note = f"reduced from {width} × {height} to {image.width()} × {image.height()} pixels"
        from ..io.general.pictures import picture_channels

        picture = Picture(qimage_rgb(image), Path(path).name, str(path), picture_channels(image), note)
        self.set_picture(picture)
        return True

    def _picture_chosen(self, index: int) -> None:
        window = self.combo_pictures.itemData(index)
        if window is None:
            return
        try:
            ds = window.dataset
        except RuntimeError:
            return
        rgb = picture_colours(ds)
        if rgb is None:
            return
        names = ("Grey", "Red", "Green", "Blue", "Intensity")
        channels = [dataclasses.replace(c, data=np.array(c.data, dtype=float), meta=dict(c.meta))
                    for c in ds.channels if c.name in names]
        calibration = ds.x_size / rgb.shape[1] if ds.xy_unit == "m" and ds.x_size > 0 else None
        self.set_picture(Picture(rgb.astype(np.uint8), ds.name, str(ds.source_path), channels), calibration)
        self.combo_pictures.setCurrentIndex(0)

    def set_picture(self, picture: Picture, calibration: float | None = None) -> None:
        """Use ``picture`` (its calibration, metres per pixel, when known)."""
        self.picture = picture
        picture.lab = hs.lab_colours(picture.rgb)
        picture.smooth_lab = hs.smooth_features(picture.lab, 1.0)
        rows, cols = picture.shape
        grey = picture.rgb.astype(float).mean(axis=2)
        for plot in (self.optical_plot, self.result_plot):
            plot.set_image(grey, (0.0, 0.0, float(cols), float(rows)))
            plot.set_labels(("X", "px"), ("Y", "px"), ("Grey", ""))
            plot.set_true_colours(picture.rgb)
        self.contact_item.setRect(QtCore.QRectF(0.0, 0.0, float(cols), float(rows)))
        self.optical_tint.setRect(QtCore.QRectF(0.0, 0.0, float(cols), float(rows)))
        self.check_fixed.setChecked(False)  # (found by Auto align from the AFM frames' true sizes)
        if calibration is None or not calibration > 0:  # (a first guess: the frames a quarter of the picture across)
            sides = [max(abs(f.width), abs(f.height)) for _s, f in self._frames().values()]
            calibration = max(sides) / (0.25 * min(rows, cols)) if sides else DEFAULT_CALIBRATION * 1e-9
        self.spin_calibration.blockSignals(True)
        self.spin_calibration.setValue(calibration * 1e9)
        self.spin_calibration.blockSignals(False)
        self.placements.clear()
        self.pairs.clear()
        self._pending = None
        self.alignments = []
        self.btn_next.setEnabled(False)
        for material in self.layer.materials:  # (points of another picture: no more)
            if isinstance(material.detection, dict):
                material.detection["optical"] = []
        self._place_new_frames()
        self.update_contacts(schedule=False)
        self.layer.refresh()
        self.update_frames()
        self.update_marks()
        note = f" ({picture.note})" if picture.note else ""
        self.label_place.setText(f"{picture.name}: {cols} × {rows} px{note}")
        self.schedule(None)
        self._update_hint()
        if self.align_on_open and self.ticked_sources():  # (the AFM frames found on it at once)
            self.auto_align(quiet=True)

    def calibration(self) -> float:
        """Metres per picture pixel."""
        return self.spin_calibration.value() * 1e-9

    def _calibration_changed(self) -> None:
        scale = self.calibration()
        source = self.current_source()
        key = source.key if source is not None else None
        if key in self.placements:
            self.set_placement(key, dataclasses.replace(self.placements[key], scale=scale))
        else:
            self.placements = {k: dataclasses.replace(p, scale=scale) for k, p in self.placements.items()}
            self.update_frames()
            self.schedule(None)
        self._save()

    # ----------------------------------------------------------------------------------------------- placements
    def _place_new_frames(self) -> None:
        """A placement for each frame used that has none: as the others (their scanner coordinates), else at the
        centre of the picture."""
        if self.picture is None:
            return
        rows, cols = self.picture.shape
        for key, (_source, frame) in self._frames().items():
            if key in self.placements:
                continue
            reference = next(iter(self.placements.values()), None)
            if reference is not None:
                self.placements[key] = reference.referred_to(frame.x, frame.y)
            else:
                self.placements[key] = hs.Placement(scale=self.calibration(), angle=0.0, x=cols / 2, y=rows / 2,
                                                    x0=frame.x, y0=frame.y, mirrored=self.check_mirrored.isChecked())

    def set_placement(self, key, placement: hs.Placement, follow: bool = True) -> None:
        """The frame ``key`` placed so; the others follow when they move together, else take its angle and
        calibration (turned about their own centres: scans of one session, the stage moved between them)."""
        old = self.placements.get(key)
        self.placements[key] = placement
        if old is not None and follow:
            for other, value in list(self.placements.items()):
                if other == key:
                    continue
                if self.check_together.isChecked():
                    self.placements[other] = value.moved_like(old, placement)
                else:
                    self.placements[other] = dataclasses.replace(value, scale=placement.scale, angle=placement.angle,
                                                                 mirrored=placement.mirrored)
        if not math.isclose(placement.scale, self.calibration(), rel_tol=1e-9):
            self.spin_calibration.blockSignals(True)
            self.spin_calibration.setValue(placement.scale * 1e9)
            self.spin_calibration.blockSignals(False)
        self.update_frames()
        self.schedule(None)

    def _current_placement(self) -> tuple[int, hs.Placement, hs.Frame] | None:
        source = self.current_source()
        if source is None or self.picture is None:
            return None
        frame = self.frame_of(source)
        placement = self.placements.get(source.key)
        if frame is None or placement is None:
            return None
        return source.key, placement, frame

    def _angle_typed(self, value: float) -> None:
        if self._placing:
            return
        found = self._current_placement()
        if found is not None:
            key, placement, _frame = found
            self.set_placement(key, dataclasses.replace(placement, angle=float(value)))

    def _mirrored_changed(self, on: bool) -> None:
        if self._placing:
            return
        found = self._current_placement()
        if found is not None and self.check_together.isChecked():  # (mirrored about the frame shown: all follow it)
            key, placement, _frame = found
            self.set_placement(key, dataclasses.replace(placement, mirrored=bool(on)))
            return
        for key, placement in list(self.placements.items()):
            self.placements[key] = dataclasses.replace(placement, mirrored=bool(on))
        self.update_frames()
        self.schedule(None)

    def _handle_moved(self, handle) -> None:
        if self._placing:
            return
        found = self._current_placement()
        if found is None:
            return
        key, placement, frame = found
        rows = self.picture.shape[0]
        x, y = handle.pos().x(), rows - handle.pos().y()  # (picture pixels)
        if handle.handle_name == "centre":
            self.set_placement(key, dataclasses.replace(placement, x=float(x), y=float(y)))
            return
        corner = hs.frame_footprint(frame, placement)[1]
        before = complex(corner[0] - placement.x, placement.y - corner[1])  # (Y up)
        after = complex(x - placement.x, placement.y - y)
        if abs(before) == 0 or abs(after) == 0:
            return
        turned = math.degrees(math.atan2((after / before).imag, (after / before).real))
        changes = {"angle": hs.normal_angle(placement.angle + turned)}
        if not self.check_fixed.isChecked():
            changes["scale"] = placement.scale * abs(before) / abs(after)
        self.set_placement(key, dataclasses.replace(placement, **changes))

    def update_frames(self) -> None:
        """The frames on the picture and the result, the AFM image over the picture, the handles."""
        for plot, items in ((self.optical_plot, self.frame_items), (self.result_plot, self.result_frame_items)):
            for item in items:
                plot.plot.vb.removeItem(item)
            items.clear()
        if self.picture is None:
            self.overlay.hide()
            for handle in self.handles.values():
                handle.hide()
            return
        current = self.current_source()
        for key, (_source, frame) in self._frames().items():
            placement = self.placements.get(key)
            if placement is None:
                continue
            corners = self._to_view(hs.frame_footprint(frame, placement))
            x, y = np.append(corners[:, 0], corners[0, 0]), np.append(corners[:, 1], corners[0, 1])
            chosen = current is not None and key == current.key
            pen = pg.mkPen(FRAME_COLOUR if chosen else OTHER_FRAME_COLOUR, width=2 if chosen else 1.2,
                           style=QtCore.Qt.PenStyle.SolidLine if chosen else QtCore.Qt.PenStyle.DashLine)
            item = pg.PlotCurveItem(x, y, pen=pen)
            item.setZValue(20)
            self.optical_plot.plot.vb.addItem(item, ignoreBounds=True)
            self.frame_items.append(item)
            if self.check_frames.isChecked():
                item = pg.PlotCurveItem(x, y, pen=pg.mkPen((255, 255, 255, 170), width=1,
                                                           style=QtCore.Qt.PenStyle.DotLine))
                item.setZValue(11)
                self.result_plot.plot.vb.addItem(item, ignoreBounds=True)
                self.result_frame_items.append(item)
        found = self._current_placement()
        if found is None:
            self.overlay.hide()
            for handle in self.handles.values():
                handle.hide()
            return
        key, placement, frame = found
        rows = self.picture.shape[0]
        # the AFM image over the picture: its pixel (col, row) → the picture → the view
        origin = self._to_view(np.column_stack(placement.to_picture(*frame.scanner(0.0, 0.0))))[0]
        along_col = self._to_view(np.column_stack(placement.to_picture(*frame.scanner(0.0, 1.0))))[0] - origin
        along_row = self._to_view(np.column_stack(placement.to_picture(*frame.scanner(1.0, 0.0))))[0] - origin
        start = origin - 0.5 * (along_col + along_row)
        self.overlay.setTransform(QtGui.QTransform(along_col[0], along_col[1], along_row[0], along_row[1],
                                                   start[0], start[1]))
        self.overlay.show()
        corner = hs.frame_footprint(frame, placement)[1]
        self._placing = True
        try:
            self.handles["centre"].setPos(placement.x, rows - placement.y)
            self.handles["corner"].setPos(corner[0], rows - corner[1])
            for handle in self.handles.values():
                handle.show()
            self.spin_angle.setValue(placement.angle)
            self.check_mirrored.setChecked(placement.mirrored)
        finally:
            self._placing = False

    # ------------------------------------------------------------------------------------------------ alignment
    def alignment_image(self, key) -> np.ndarray | None:
        """The image of scan ``key`` matched with the picture: its topography when ticked (else its first channel
        ticked), as recorded (the match takes away the offsets of the scan lines itself: the levelling of a window may
        add steps across a flake)."""
        sources = [s for s in self.ticked_sources() if s.key == key] or [s for s in self.sources if s.key == key]
        sources.sort(key=lambda s: not is_topography(s.window.dataset.channels[s.channel].name))
        for source in sources:
            data = self.afm_data(source, raw=True)
            if data is not None:
                return data
        return None

    def auto_align(self, quiet: bool = False) -> bool:
        """Auto align: the AFM frames ticked found on the picture by their edges — all at once, sharing the angle and
        the calibration (found from their true sizes unless *Fixed*); each scan at its own place, unless they move
        together.  ``quiet``: no message when there is nothing to align.  True if placed."""
        if self.picture is None:
            if not quiet:
                QtWidgets.QMessageBox.information(self, self.TITLE, "Open the optical picture first.")
            return False
        ticked = {s.key for s in self.ticked_sources()}
        frames = {k: f for k, (_s, f) in self._frames().items() if k in ticked} or \
            {k: f for k, (_s, f) in self._frames().items()}
        images = {k: self.alignment_image(k) for k in frames}
        frames = {k: f for k, f in frames.items() if images[k] is not None}
        if not frames:
            if not quiet:
                QtWidgets.QMessageBox.information(self, self.TITLE, "Tick the AFM images to find on the picture first.")
            return False
        keys = list(frames)
        groups = [keys] if self.check_together.isChecked() else [[k] for k in keys]
        current = self._current_placement()
        centre = current[1].angle if current is not None else 0.0
        progress = QtWidgets.QProgressDialog("Looking for the AFM images on the picture…", "Stop", 0, 100, self)
        progress.setWindowTitle(self.TITLE)
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(400)

        def tick(done: float) -> bool:
            progress.setValue(int(done * 100))
            QtWidgets.QApplication.processEvents()
            return not progress.wasCanceled()

        data = [[(images[k], frames[k]) for k in group] for group in groups]
        options = {"angle": centre, "angle_range": self.spin_range.value(), "mirrored": self.check_mirrored.isChecked()}
        known = self.remembered_calibration()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            if self.check_fixed.isChecked():
                results = hs.align_frames(self.picture.lab, data, scale=self.calibration(), progress=tick, **options)
            else:
                results = []
                if known is not None:  # (the objective's calibration found before: tried first, quickly)
                    results = hs.align_frames(self.picture.lab, data, scale_bounds=(known / NEAR, known * NEAR),
                                              progress=tick, **options)
                    if results is None:
                        results = []
                    results = [r for r in results if abs(math.log(r.scale / known)) <= math.log(NEAR * 1.05)]
                    if not results or results[0].score < NEAR_ACCEPT:  # (else every size of the frames)
                        more = hs.align_frames(self.picture.lab, data, progress=tick, **options)
                        results = None if more is None else sorted(results + more, key=lambda r: -r.score)
                else:
                    results = hs.align_frames(self.picture.lab, data, progress=tick, **options)
        except ValueError as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            progress.close()
            QtWidgets.QMessageBox.information(self, self.TITLE, str(exc))
            return False
        QtWidgets.QApplication.restoreOverrideCursor()
        progress.close()
        if not results:
            return False
        self.alignments, self._alignment_index = results, 0
        self._alignment_groups, self._alignment_frames = groups, frames
        self.btn_next.setEnabled(len(results) > 1)
        self._apply_alignment()
        if results[0].score >= REMEMBER_SCORE and not self.check_fixed.isChecked():
            self.remember_calibration(results[0].scale)
        return True

    # -- the calibrations found before, by the size of the picture (one camera, one objective: one calibration)
    def _picture_size_key(self) -> str:
        rows, cols = self.picture.shape
        return f"{cols}x{rows}"

    def remembered_calibration(self) -> float | None:
        """The calibration (metres per pixel) found before for pictures of this size, or None."""
        if self.store is None or self.picture is None:
            return None
        try:
            known = json.loads(self.store.value(CALIBRATIONS_KEY, "", type=str) or "{}")
            value = float(known.get(self._picture_size_key()))
        except (TypeError, ValueError, AttributeError):
            return None
        return value if math.isfinite(value) and value > 0 else None

    def remember_calibration(self, scale: float) -> None:
        if self.store is None or self.picture is None:
            return
        try:
            known = json.loads(self.store.value(CALIBRATIONS_KEY, "", type=str) or "{}")
            known = known if isinstance(known, dict) else {}
        except ValueError:
            known = {}
        known[self._picture_size_key()] = float(scale)
        self.store.setValue(CALIBRATIONS_KEY, json.dumps(known))

    def next_match(self) -> None:
        if not self.alignments:
            return
        self._alignment_index = (self._alignment_index + 1) % len(self.alignments)
        self._apply_alignment()

    def _apply_alignment(self) -> None:
        alignment = self.alignments[self._alignment_index]
        for group, placement in zip(self._alignment_groups, alignment.placements):
            for key in group:
                frame = self._alignment_frames[key]
                self.placements[key] = placement.referred_to(frame.x, frame.y)
        self.spin_calibration.blockSignals(True)
        self.spin_calibration.setValue(alignment.scale * 1e9)
        self.spin_calibration.blockSignals(False)
        self.update_frames()
        self.schedule(None)
        doubt = "" if alignment.score >= 0.3 else " — doubtful: check it, or use point pairs"
        each = ", ".join(f"{v:.2f}" for v in alignment.scores) if len(alignment.scores) > 1 else ""
        self.label_place.setText(f"Auto align: match {self._alignment_index + 1} of {len(self.alignments)} — "
                                 f"calibration {alignment.scale * 1e9:.4g} nm/px, angle {alignment.angle:.2f}°, score "
                                 f"{alignment.score:.2f}{f' ({each})' if each else ''}{doubt}")
        self.status.emit(f"{self.TITLE}: match {self._alignment_index + 1} of {len(self.alignments)}, calibration "
                         f"{alignment.scale * 1e9:.4g} nm/px (score {alignment.score:.2f})")

    # ------------------------------------------------------------------------------------------------ point pairs
    def clear_pairs(self) -> None:
        self.pairs.clear()
        self._pending = None
        self.update_marks()
        self.label_place.setText("Point pairs forgotten")

    def _fit_pairs(self) -> None:
        found = self._current_placement()
        if found is None:
            return
        key, placement, _frame = found
        pairs = self.pairs
        if not pairs:
            return
        try:
            if self.check_together.isChecked():
                fitted, rms = hs.fit_placement([p[1] for p in pairs], [p[2] for p in pairs], placement,
                                               fixed_scale=self.check_fixed.isChecked() or len(pairs) < 2)
                self.set_placement(key, fitted)
            else:  # (each scan its own place, the angle and the calibration shared)
                by_scan: dict = {}
                for scan, scanner, point, _pixel in pairs:
                    by_scan.setdefault(scan, ([], []))
                    by_scan[scan][0].append(scanner)
                    by_scan[scan][1].append(point)
                fitted, rms = hs.fit_shared(by_scan, dict(self.placements), fixed_scale=self.check_fixed.isChecked())
                self.placements.update(fitted)
                self.spin_calibration.blockSignals(True)
                self.spin_calibration.setValue(fitted[key].scale * 1e9)
                self.spin_calibration.blockSignals(False)
                self.update_frames()
                self.schedule(None)
        except ValueError as exc:
            self.label_place.setText(str(exc))
            return
        more = "" if len(pairs) >= 2 else " — one more pair turns it too"
        self.label_place.setText(f"{len(pairs)} point pair{'s' if len(pairs) > 1 else ''}: off by {rms:.2f} px "
                                 f"(root mean square){more}")

    # ------------------------------------------------------------------------------------------------ the clicks
    def _click_mode(self, mode: str, on: bool) -> None:
        buttons = {"scale": self.btn_measure, "pairs": self.btn_pairs, "contact": self.btn_contact}
        if on:
            for other, button in buttons.items():
                if other != mode and button.isChecked():
                    button.blockSignals(True)
                    button.setChecked(False)
                    button.blockSignals(False)
            self.click_mode = mode
        elif self.click_mode == mode:
            self.click_mode = None
        self._scale_points = []
        self._pending = None
        self.update_marks()
        self._update_hint()

    def _end_click_mode(self) -> None:
        if self.click_mode is not None:
            button = {"scale": self.btn_measure, "pairs": self.btn_pairs, "contact": self.btn_contact}[self.click_mode]
            button.setChecked(False)

    def _afm_clicked(self, button, row: float, col: float) -> None:
        source = self.current_source()
        if source is None:
            return
        if self.click_mode == "pairs" and button == QtCore.Qt.MouseButton.LeftButton:
            frame = self.frame_of(source)
            if frame is None:
                return
            x, y = frame.scanner(row, col)
            self._pending = (source.key, float(x), float(y), row, col)
            self.update_marks()
            self._update_hint()
            return
        if self.click_mode is not None:
            return
        material = self.layer.material()
        if material is None:
            return
        detection = self._detection(material)
        seeds = detection["afm"].setdefault(source.key, [])
        if button == QtCore.Qt.MouseButton.LeftButton:
            if not any(s.key == source.key for s in self.ticked_sources()):  # (its frame used from now on)
                self.list_afm.item(self.sources.index(source)).setCheckState(QtCore.Qt.CheckState.Checked)
            self.editor.remember()
            seeds.append([int(round(row)), int(round(col))])
        elif button == QtCore.Qt.MouseButton.RightButton and seeds:
            self.editor.remember()
            distance = [math.hypot(r - row, c - col) for r, c in seeds]
            del seeds[int(np.argmin(distance))]
        else:
            return
        detection["by_hand"] = False
        self.update_marks()
        self.schedule({self.layer.selected})

    def _optical_clicked(self, button, row: float, col: float) -> None:
        if self.picture is None:
            return
        x, y = col + 0.5, row + 0.5  # (picture pixels from its top-left corner)
        left = button == QtCore.Qt.MouseButton.LeftButton
        if self.click_mode == "pairs":
            if not left:
                return
            if self._pending is None:
                self.label_place.setText("Click the point on the AFM image first, then the same point on the picture")
                return
            key, sx, sy, arow, acol = self._pending
            self.pairs.append((key, (sx, sy), (x, y), (arow, acol)))
            self._pending = None
            self._fit_pairs()
            self.update_marks()
            self._update_hint()
            return
        if self.click_mode == "scale":
            if not left:
                return
            self._scale_points.append((x, y))
            self.update_marks()
            if len(self._scale_points) == 2:
                (x1, y1), (x2, y2) = self._scale_points
                distance = math.hypot(x2 - x1, y2 - y1)
                length, ok = QtWidgets.QInputDialog.getDouble(
                    self, self.TITLE, f"The two points are {distance:.1f} pixels apart.\nTheir distance (µm):",
                    10.0, 0.001, 1e6, 3)
                self._end_click_mode()
                if ok and distance > 0:
                    self.check_fixed.setChecked(True)
                    self.spin_calibration.setValue(length * 1e3 / distance)
                    self.remember_calibration(self.calibration())  # (for the next pictures of this size)
            return
        if self.click_mode == "contact":
            if not left:
                return
            r, c = int(round(row)), int(round(col))
            block = self.picture.lab[max(r - 1, 0):r + 2, max(c - 1, 0):c + 2].reshape(-1, 3)
            self._contact_colour = block.mean(axis=0)
            self._end_click_mode()
            self.combo_contacts.setCurrentIndex(self.combo_contacts.findData("picked"))
            self.update_contacts()
            return
        material = self.layer.material()
        if material is None:
            return
        detection = self._detection(material)
        seeds = detection["optical"]
        if left:
            self.editor.remember()
            seeds.append([int(round(row)), int(round(col))])
        elif button == QtCore.Qt.MouseButton.RightButton and seeds:
            self.editor.remember()
            distance = [math.hypot(r - row, c - col) for r, c in seeds]
            del seeds[int(np.argmin(distance))]
        else:
            return
        detection["by_hand"] = False
        self.update_marks()
        self.schedule({self.layer.selected})

    # ------------------------------------------------------------------------------------------------ the contacts
    def contacts_left_out(self) -> bool:
        return self.combo_contacts.currentData() != "keep" and self.contacts is not None and bool(self.contacts.any())

    def update_contacts(self, schedule: bool = True) -> None:
        mode = self.combo_contacts.currentData()
        self.btn_contact.setEnabled(mode != "keep")
        self.spin_contact.setEnabled(mode != "keep")
        self.contacts = None
        if self.picture is not None and mode == "auto":
            self.contacts = hs.contacts_mask(self.picture.lab, None, self.spin_contact.value())
            if not self.contacts.any():
                self.label_place.setText("No gold-like contacts found on the picture: pick their colour instead")
        elif self.picture is not None and mode == "picked":
            if self._contact_colour is None:
                self.label_place.setText("Pick colour, then click a contact on the picture")
            else:
                self.contacts = hs.contacts_mask(self.picture.lab, self._contact_colour, self.spin_contact.value())
        if self.contacts is not None and self.contacts.any() and mode != "keep":
            rgba = np.zeros((*self.contacts.shape, 4), dtype=np.ubyte)
            rgba[self.contacts] = CONTACT_RGBA
            self.contact_item.setImage(np.ascontiguousarray(rgba[::-1]), levels=(0, 255))
            rows, cols = self.contacts.shape
            self.contact_item.setRect(QtCore.QRectF(0.0, 0.0, float(cols), float(rows)))
            self.contact_item.show()
        else:
            self.contact_item.hide()
        self._save()
        if schedule:
            self.schedule(None)

    # ------------------------------------------------------------------------------------------------ the materials
    def _detection(self, material: Material) -> dict:
        if not isinstance(material.detection, dict):
            material.detection = json.loads(json.dumps(DETECTION))
        for name, value in DETECTION.items():
            material.detection.setdefault(name, json.loads(json.dumps(value)))
        return material.detection

    def _material_added(self, index: int) -> None:
        material = self.layer.materials[index]
        self._detection(material)
        self._material_chosen()

    def _material_chosen(self) -> None:
        """The chosen material's settings shown, its points and regions marked."""
        material = self.layer.material()
        widgets = (self.spin_afm_tolerance, self.spin_optical_tolerance, self.check_fill, self.spin_smooth,
                   self.spin_simplify, self.spin_smallest, self.btn_clear_points)
        for widget in widgets:
            widget.setEnabled(material is not None)
        if material is not None:
            detection = self._detection(material)
            self._loading = True
            try:
                self.spin_afm_tolerance.setValue(float(detection["afm_tolerance"]))
                self.spin_optical_tolerance.setValue(float(detection["optical_tolerance"]))
                self.check_fill.setChecked(bool(detection["fill"]))
                self.spin_smooth.setValue(float(detection["smooth"]))
                self.spin_simplify.setValue(float(detection["simplify"]))
                self.spin_smallest.setValue(int(detection["smallest"]))
            finally:
                self._loading = False
        self.update_marks()
        self._update_hint()

    def _detection_changed(self, *_args) -> None:
        material = self.layer.material()
        if self._loading or material is None:
            return
        detection = self._detection(material)
        values = {"afm_tolerance": self.spin_afm_tolerance.value(),
                  "optical_tolerance": self.spin_optical_tolerance.value(), "fill": self.check_fill.isChecked(),
                  "smooth": self.spin_smooth.value(), "simplify": self.spin_simplify.value(),
                  "smallest": self.spin_smallest.value()}
        if all(detection.get(k) == v for k, v in values.items()):
            return
        self.editor.remember()
        detection.update(values)
        detection["by_hand"] = False
        self.schedule({self.layer.selected})

    def clear_points(self) -> None:
        material = self.layer.material()
        if material is None:
            return
        detection = self._detection(material)
        if not detection["optical"] and not any(detection["afm"].values()):
            return
        self.editor.remember()
        detection["optical"], detection["afm"] = [], {}
        detection["by_hand"] = False
        self.update_marks()
        self.schedule({self.layer.selected})

    def _outlines_edited(self) -> None:
        self.update_marks()
        self._update_hint()

    # ------------------------------------------------------------------------------------------------ finding them
    def schedule(self, materials: set | None = None) -> None:
        """Find the materials again soon (``materials``: their indices; None: all)."""
        if materials is None or self._dirty is None:
            self._dirty = None
        else:
            self._dirty |= {m for m in materials if m is not None}
        self._timer.start()

    def frame_features(self, key: int) -> tuple[np.ndarray, hs.Frame] | None:
        """The features of frame ``key`` (its ticked channels, each scaled to its range, smoothed) and the frame."""
        sources = [s for s in self.ticked_sources() if s.key == key]
        if not sources:
            return None
        cache_key = (key, tuple(s.channel for s in sources), self.check_processed.isChecked())
        if cache_key in self._features:
            return self._features[cache_key]
        images = [self.afm_data(s) for s in sources]
        images = [i for i in images if i is not None]
        if not images:
            return None
        images = [i for i in images if i.shape == images[0].shape]
        frame = hs.Frame.of(sources[0].window.dataset, images[0].shape)
        found = (hs.smooth_features(hs.afm_features(images), 1.0), frame)
        self._features[cache_key] = found
        return found

    def update_outlines(self) -> None:
        """The outlines of the materials found again from their points (those not changed by hand since)."""
        if self.picture is None:
            return
        dirty, self._dirty = self._dirty, set()
        shape = self.picture.shape
        exclude = self.contacts if self.contacts_left_out() else None
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            for index, material in enumerate(self.layer.materials):
                if dirty is not None and index not in dirty:
                    continue
                detection = self._detection(material)
                if detection.get("by_hand"):
                    continue
                optical = None
                if detection["optical"]:
                    optical = hs.grow_region(self.picture.smooth_lab, detection["optical"],
                                             float(detection["optical_tolerance"]), exclude)
                    optical = hs.clean_region(optical, bool(detection["fill"]), float(detection["smooth"]),
                                              int(detection["smallest"]))
                afm, afm_regions = [], {}
                for key, seeds in detection["afm"].items():
                    if not seeds or key not in self.placements:
                        continue
                    found = self.frame_features(key)
                    if found is None:
                        continue
                    features, frame = found
                    placement = self.placements[key]
                    ratio = placement.scale / frame.pixel  # (AFM pixels per picture pixel)
                    region = hs.grow_region(features, seeds, float(detection["afm_tolerance"]))
                    # (the smoothing in AFM pixels, at most a few: the outline is smoothed again on the fine grid)
                    region = hs.clean_region(region, bool(detection["fill"]),
                                             min(float(detection["smooth"]) * ratio, AFM_SMOOTH_MAX),
                                             int(detection["smallest"] * ratio * ratio))
                    afm.append((region, frame, placement))
                    afm_regions[key] = region
                self._regions[index] = (optical, afm_regions)
                if optical is None and not afm:
                    if detection["optical"] or any(detection["afm"].values()) or material.polygons:
                        material.polygons = []
                    continue
                material.polygons = hs.material_outlines(shape, optical, afm, smooth=float(detection["smooth"]),
                                                         simplify=float(detection["simplify"]),
                                                         smallest=float(detection["smallest"]))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.layer.refresh()
        self.update_marks()
        self._update_hint()

    # ------------------------------------------------------------------------------------------------ marks
    def update_marks(self) -> None:
        """The points picked on the chosen material, its regions, the point pairs and the scale bar's ends."""
        material = self.layer.material()
        source = self.current_source()
        colour = material.colour if material is not None else (255, 255, 255)
        brush = pg.mkBrush(*colour, 230)
        detection = self._detection(material) if material is not None else None
        # on the AFM image
        afm_points = []
        if detection is not None and source is not None and self.afm_plot.data is not None:
            for r, c in detection["afm"].get(source.key, []):
                point = self.afm_plot.axis_position(r, c)
                afm_points.append((point.x(), point.y()))
        self.afm_seeds.setData(pos=afm_points, brush=brush)
        region = None
        if material is not None and source is not None and self.layer.selected in self._regions:
            region = self._regions[self.layer.selected][1].get(source.key)
        if region is not None and self.afm_plot.data is not None and region.shape == self.afm_plot.data.shape:
            rgba = np.zeros((*region.shape, 4), dtype=np.ubyte)
            rgba[region] = (*colour, 90)
            self.afm_tint.setImage(np.ascontiguousarray(rgba[::-1]), levels=(0, 255))
            x0, y0, w, h = self.afm_plot.extent
            self.afm_tint.setRect(QtCore.QRectF(x0, y0, w, h))
            self.afm_tint.show()
        else:
            self.afm_tint.hide()
        # on the picture
        rows = self.picture.shape[0] if self.picture is not None else 0
        optical_points = []
        if detection is not None and self.picture is not None:
            optical_points = [(c + 0.5, rows - (r + 0.5)) for r, c in detection["optical"]]
        self.optical_seeds.setData(pos=optical_points, brush=brush)
        region = self._regions.get(self.layer.selected, (None, {}))[0] if material is not None else None
        if region is not None and self.picture is not None and region.shape == self.picture.shape:
            rgba = np.zeros((*region.shape, 4), dtype=np.ubyte)
            rgba[region] = (*colour, 70)
            self.optical_tint.setImage(np.ascontiguousarray(rgba[::-1]), levels=(0, 255))
            self.optical_tint.setRect(QtCore.QRectF(0.0, 0.0, float(region.shape[1]), float(region.shape[0])))
            self.optical_tint.show()
        else:
            self.optical_tint.hide()
        # the point pairs
        afm_pairs = []
        if source is not None and self.afm_plot.data is not None:
            marks = [p[3] for p in self.pairs if p[0] == source.key]
            if self._pending is not None and self._pending[0] == source.key:
                marks.append((self._pending[3], self._pending[4]))
            for r, c in marks:
                point = self.afm_plot.axis_position(r, c)
                afm_pairs.append((point.x(), point.y()))
        self.afm_pairs.setData(pos=afm_pairs)
        optical_pairs = [(p[2][0], rows - p[2][1]) for p in self.pairs] if self.picture is not None else []
        self.optical_pairs.setData(pos=optical_pairs)
        if self._scale_points and self.picture is not None:
            self.scale_marks.setData([p[0] for p in self._scale_points], [rows - p[1] for p in self._scale_points])
            self.scale_marks.show()
        else:
            self.scale_marks.hide()

    def _update_hint(self) -> None:
        material = self.layer.material()
        name = material.name if material is not None else "the material chosen"
        if self.picture is None:
            text = ("Tick the AFM images (left), then open the optical picture of the whole device (middle): the AFM "
                    "frames are found on it, their true sizes giving its calibration.")
        elif self.click_mode == "scale":
            text = "Measure scale bar: click both ends of the picture's scale bar."
        elif self.click_mode == "pairs":
            text = ("Point pairs: now click the same point on the picture." if self._pending is not None else
                    "Point pairs: click a point on the AFM image (left), then the same point on the picture.")
        elif self.click_mode == "contact":
            text = "Pick colour: click a metal contact on the picture."
        else:
            text = (f"Check the AFM frames on the picture (else Next match, drag the handles or Point pairs).  Then "
                    f"click {name} on an AFM image — and on the picture where the AFM images do not reach — to outline "
                    f"it; a right click removes the nearest point.")
        self.label_hint.setText(text)
        if material is None:
            self.label_material.setText("Choose a material in the table (or add one).")
            return
        detection = self._detection(material)
        afm_points = sum(len(v) for v in detection["afm"].values())
        outlines = len(material.polygons)
        state = " — changed by hand" if detection.get("by_hand") else ""
        self.label_material.setText(f"{material.name}: {afm_points} point{'s' if afm_points != 1 else ''} on the AFM "
                                    f"images, {len(detection['optical'])} on the picture; {outlines} "
                                    f"outline{'s' if outlines != 1 else ''}{state}")

    # ------------------------------------------------------------------------------------------------ the result
    def result_dataset(self) -> ImageData:
        """The picture with the outlines and their legend, for a window of its own (its true size)."""
        if self.picture is None:
            raise ValueError("No optical picture")
        picture = self.picture
        rows, cols = picture.shape
        scale = self.calibration()

        def convert(points: np.ndarray) -> np.ndarray:
            return hs.picture_to_frame(points, (rows, cols), scale)

        used = sorted({f"{s.window.dataset.name} — {s.window.dataset.channels[s.channel].label}"
                       for s in self.ticked_sources()})
        stored = {"materials": [m.to_dict(convert) for m in self.layer.materials],
                  "legend": self.layer.legend.to_dict(), "natural": True, "afm_images": used}
        info = {"Made by": "Advanced process ▸ Miscellaneous ▸ vdW heterostructures edges",
                "Optical picture": picture.name, "Calibration": f"{scale * 1e9:.6g} nm per pixel",
                "AFM images": "; ".join(used) or "none",
                "Materials": ", ".join(f"{m.name} ({len(m.polygons)} outline{'s' if len(m.polygons) != 1 else ''})"
                                       for m in self.layer.materials) or "none"}
        if picture.note:
            info["Picture"] = picture.note
        channels = [dataclasses.replace(c, data=np.array(c.data, dtype=float), meta=dict(c.meta))
                    for c in picture.channels]
        return ImageData(name=f"{picture.name} (vdW heterostructure edges)", source_path=Path(picture.path),
                         source_format=hs.HETEROSTRUCTURE_FORMAT, channels=channels,
                         metadata={hs.HETEROSTRUCTURE_FORMAT: stored}, info=info, x_size=cols * scale,
                         y_size=rows * scale, xy_unit="m")

    def create_window(self) -> None:
        """Create window: the result in a window of the workspace (this window stays open)."""
        try:
            dataset = self.result_dataset()
        except ValueError:
            QtWidgets.QMessageBox.information(self, self.TITLE, "Open the optical picture first.")
            return
        self.open_dataset.emit(dataset, {})
        count = sum(len(m.polygons) for m in self.layer.materials)
        self.status.emit(f"{self.TITLE}: opened “{dataset.name}” ({count} outline{'s' if count != 1 else ''})")

    # ------------------------------------------------------------------------------------------------ settings
    def state(self) -> dict:
        return {"opacity": self.slider_opacity.value(), "range": self.spin_range.value(),
                "contacts": self.combo_contacts.currentData(),
                "contact_tolerance": self.spin_contact.value(), "processed": self.check_processed.isChecked(),
                "frames": self.check_frames.isChecked(), "folder": self._last_folder,
                "legend": self.layer.legend.to_dict()}

    def _restore(self) -> None:
        text = self.store.value(STATE_KEY, "", type=str) if self.store is not None else ""
        try:
            state = json.loads(text) if text else {}
        except ValueError:
            state = {}
        if not isinstance(state, dict):
            return
        widgets = [self.slider_opacity, self.spin_range, self.combo_contacts, self.spin_contact, self.check_processed,
                   self.check_frames]
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self.slider_opacity.setValue(int(state.get("opacity", 60)))
            self.spin_range.setValue(int(state.get("range", 180)))
            self.combo_contacts.setCurrentIndex(max(0, self.combo_contacts.findData(state.get("contacts", "keep"))))
            self.spin_contact.setValue(float(state.get("contact_tolerance", 15.0)))
            self.check_processed.setChecked(bool(state.get("processed", True)))
            self.check_frames.setChecked(bool(state.get("frames", True)))
            self._last_folder = str(state.get("folder", ""))
            if isinstance(state.get("legend"), dict):
                from .heterostructure_window import Legend
                self.layer.legend = Legend.from_dict(state["legend"])
        except (TypeError, ValueError):
            pass
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        mode = self.combo_contacts.currentData()
        self.btn_contact.setEnabled(mode != "keep")
        self.spin_contact.setEnabled(mode != "keep")

    def _save(self) -> None:
        if self.store is not None:
            self.store.setValue(STATE_KEY, json.dumps(self.state()))

    def done(self, result: int) -> None:  # noqa: D102 (Qt)
        self._save()
        super().done(result)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self._save()
        super().closeEvent(event)
