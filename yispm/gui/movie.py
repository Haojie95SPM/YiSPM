# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Movies (Image tool bar ▸ Movie, ``.mpp`` files).

* :class:`MovieWindow`        - a movie: one frame at a time, played one after the other or chosen with the
                                slider and the buttons, with the image tools (its processing applies to every frame)
* :class:`CreateMovieDialog`  - "Create movie from images": the frames chosen among the image windows, a preview
* :class:`RemoveFramesDialog` - "Remove Movie Frames": the current frame, from it to the last, or from the first
* :func:`frame_from_window`   - the image shown in an image window, as a frame

The movie itself (:class:`~yispm.core.data.MovieData`: one channel per frame) and what is done with its frames
are in :mod:`yispm.processing.movie`.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.data import Channel, ImageData, MovieData, plain_image
from ..core.session import MOVIE_EXTENSION
from ..processing import history_key, image_step_name
from ..processing.movie import average_frames, frame_image, make_movie, remove_frames
from . import representation
from .colormaps import colormap_state
from .curve_tools import CurveSelectionDialog
from .data_windows import ImageWindow

DEFAULT_DELAY = 1.0      # seconds between two frames when a movie plays
CACHE_BYTES = 400e6      # processed frames kept in memory while a movie plays
PICTURE = 170            # side of the pictures in the movie windows (dialogs), in pixels
MIN_FRAMES = 2           # a movie is made of at least this many frames


def frame_from_window(window: ImageWindow) -> ImageData:
    """The image shown in ``window`` as one frame of a movie: its displayed channel (of a movie: the frame shown)
    with the window's processing applied (the measured values, never relative Z), in its scan frame."""
    ds = window.dataset
    index = window.combo_channel.currentIndex()
    base = ds.channels[index]
    if isinstance(ds, MovieData):
        title = f"{ds.name} (frame {index + 1})"
    elif len(ds.channels) > 1:
        title = f"{ds.name} [{base.label}]"
    else:
        title = ds.name
    name, unit = window.displayed_quantity()
    processing = " → ".join(t for t in (base.meta.get("Processing", ""), window.processing_text()) if t)
    meta = {**base.meta, "Frame": title,
            "Steps": list(base.meta.get("Steps", [])) + [image_step_name(step) for step in window.history]}
    if processing:
        meta["Processing"] = processing
    channel = dataclasses.replace(base, name=name, unit=unit, data=np.array(window.processed_data(), dtype=float),
                                  meta=meta)
    return dataclasses.replace(plain_image(ds), name=title, channels=[channel])


def frame_text(frame: ImageData) -> str:
    """Where a frame comes from, its size and its processing (Create movie ▸ Frame info); "​" after "_":
    long file names wrap there."""
    processing = frame.channels[0].meta.get("Processing", "")
    text = f"{frame.name}\n{frame.summary()}" + (f"\n{processing}" if processing else "")
    return text.replace("_", "_​")


def _picture_label() -> QtWidgets.QLabel:
    """A sunken square for a picture of a frame, in the colour of fields (white, or dark with the dark theme)."""
    label = QtWidgets.QLabel()
    label.setFixedSize(PICTURE, PICTURE)
    label.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
    label.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
    label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
    label.setBackgroundRole(QtGui.QPalette.ColorRole.Base)
    label.setAutoFillBackground(True)
    return label


class _Caption(QtWidgets.QLabel):
    """A wrapped text that asks for the height of its lines: a layout counts no more than one line of a wrapped label
    in its minimum (the column squeezed, the text was drawn over the picture above it)."""

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        super().setText(text)
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt name; its width is fixed: its height asked as above)
        return False


def _caption() -> QtWidgets.QLabel:
    """The text under a picture of Create movie (centred, wrapped within its column)."""
    label = _Caption()
    label.setWordWrap(True)
    label.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignTop)
    label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setFixedWidth(PICTURE + 20)  # (as wide as the picture: its lines wrapped there, its height follows)
    return label


def _column(title: str, picture: QtWidgets.QLabel, parts: list, buttons: list) -> QtWidgets.QGroupBox:
    """A column of Create movie: its ``title``, its ``picture`` on top, the ``parts`` under it (labels, rows), its
    ``buttons`` (or rows) at its foot — level with those of the other columns."""
    box = QtWidgets.QGroupBox(title)
    layout = QtWidgets.QVBoxLayout(box)
    layout.addWidget(picture, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
    for part in parts:
        if isinstance(part, QtWidgets.QLayout):
            layout.addLayout(part)
        else:
            layout.addWidget(part, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
    layout.addStretch(1)
    for button in buttons:
        if isinstance(button, QtWidgets.QLayout):
            layout.addLayout(button)
        else:
            layout.addWidget(button)
    box.setMinimumWidth(PICTURE + 40)
    return box


def _show_picture(label: QtWidgets.QLabel, picture: QtGui.QPixmap | QtGui.QImage | None) -> None:
    if picture is None:
        label.clear()
        return
    if isinstance(picture, QtGui.QImage):
        picture = QtGui.QPixmap.fromImage(picture)
    label.setPixmap(picture.scaled(PICTURE - 8, PICTURE - 8, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                   QtCore.Qt.TransformationMode.SmoothTransformation))


# ----------------------------------------------------------------- the window
class MovieWindow(ImageWindow):
    """A movie (:class:`MovieData`): its frames one at a time, played one after the other (``frame_delay``
    seconds apart, again from the first after the last with Loop) or chosen with the slider, the buttons or
    the frame box.

    The frames are the channels of the dataset, so the image tools work as on an image: the processing (Plane,
    Flatten, Derivative, Nonlinear filters...) is the window's and applies to every frame; the tools that open a new
    window from the image (Zoom, Rotate, Mirror, Recalibrate, a processing in a new window, Duplicate) open a new movie
    with every frame changed alike; 2D FFT, Profile and Find Maximum and Minimum take the frame shown (a profile and
    the extremes follow the frames as they play).  :meth:`frame_index` is the frame shown; ``frame()`` stays the
    image window's (where the map is drawn, the unit of its axes).
    Settings ▸ Palette range: each frame its own colour range, or one range for the whole movie.
    """

    preferred_size = (660, 640)
    lockin_offered = False  # (frames of maps: no lock-in calibration of their own)

    def __init__(self, dataset: MovieData, parent=None, options: dict | None = None):
        super().__init__(dataset, parent, options=options)
        self.channel_label.setText("Frame:")
        self.combo_channel.setToolTip("The frame shown (also chosen with the slider and the buttons below the movie)")
        self.combo_channel.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_channel.setMinimumContentsLength(28)
        self.combo_channel.currentIndexChanged.disconnect(self.update_image)
        self.combo_channel.currentIndexChanged.connect(self._frame_changed)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._play_next)
        style = self.style()

        def button(icon, tip: str, checkable: bool = False) -> QtWidgets.QToolButton:
            tool = QtWidgets.QToolButton()
            tool.setIcon(style.standardIcon(icon))
            tool.setToolTip(tip)
            tool.setAutoRaise(True)
            tool.setCheckable(checkable)
            return tool

        pixmaps = QtWidgets.QStyle.StandardPixmap
        self.btn_first = button(pixmaps.SP_MediaSkipBackward, "First frame")
        self.btn_previous = button(pixmaps.SP_MediaSeekBackward, "Previous frame")
        self.btn_play = button(pixmaps.SP_MediaPlay, "Play the movie", checkable=True)
        self.btn_next = button(pixmaps.SP_MediaSeekForward, "Next frame")
        self.btn_last = button(pixmaps.SP_MediaSkipForward, "Last frame")
        self.btn_loop = button(pixmaps.SP_BrowserReload, "Loop: after the last frame, play again from the first",
                               checkable=True)
        self.btn_loop.setChecked(True)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setToolTip("Drag to go through the frames")
        self.slider.setMinimumWidth(120)
        self.frame_label = QtWidgets.QLabel()
        self.frame_label.setMinimumWidth(70)
        self.spin_delay = QtWidgets.QDoubleSpinBox()
        self.spin_delay.setRange(0.05, 60.0)
        self.spin_delay.setDecimals(2)
        self.spin_delay.setSingleStep(0.1)
        self.spin_delay.setSuffix(" s")
        self.spin_delay.setToolTip("Delay between two frames when the movie plays")
        self.spin_delay.setValue(dataset.frame_delay if dataset.frame_delay > 0 else DEFAULT_DELAY)
        row = QtWidgets.QHBoxLayout()
        for tool in (self.btn_first, self.btn_previous, self.btn_play, self.btn_next, self.btn_last, self.btn_loop):
            row.addWidget(tool)
        row.addWidget(self.slider, 1)
        row.addWidget(self.frame_label)
        row.addWidget(QtWidgets.QLabel("Delay:"))
        row.addWidget(self.spin_delay)
        self.view.layout().addLayout(row)
        self.btn_first.clicked.connect(lambda: self.set_frame(0))
        self.btn_previous.clicked.connect(lambda: self.set_frame(self.frame_index() - 1))
        self.btn_play.clicked.connect(lambda checked: self.play() if checked else self.pause())
        self.btn_next.clicked.connect(lambda: self.set_frame(self.frame_index() + 1))
        self.btn_last.clicked.connect(lambda: self.set_frame(self.frame_count() - 1))
        self.slider.valueChanged.connect(self.set_frame)
        self.spin_delay.valueChanged.connect(self._delay_changed)
        self._fill_frames()
        self._show_position()

    # ------------------------------------------------------------ frames
    def frame_index(self) -> int:
        """The frame shown (0 = the first).  (Not ``frame()``: that is the image window's — where the map is drawn
        and the unit of its axes —, which Zoom, Profile, Find Maximum and Minimum... take on a movie too.)"""
        return self.combo_channel.currentIndex()

    def frame_count(self) -> int:
        return len(self.dataset.channels)

    def set_frame(self, index: int) -> None:
        """Show frame ``index`` (0 = the first; kept within the movie)."""
        index = int(min(max(index, 0), self.frame_count() - 1))
        if index != self.frame_index():
            self.combo_channel.setCurrentIndex(index)  # (the image follows: _frame_changed)
        else:
            self._show_position()

    def _frame_changed(self, _index: int) -> None:
        # one colour range for the whole movie (Settings): the contrast chosen stays from frame
        # to frame; else each frame its own range
        self.update_image(keep_levels=self._one_range())
        self._show_position()

    def _fill_frames(self, frame: int | None = None) -> None:
        """The frame box and the slider for the frames of the movie (``frame``: the one shown)."""
        count = self.frame_count()
        frame = self.frame_index() if frame is None else frame
        frame = int(min(max(frame, 0), count - 1))
        self.combo_channel.blockSignals(True)
        self.combo_channel.clear()
        self.combo_channel.addItems([f"{k + 1}: {self.dataset.frame_name(k)}" for k in range(count)])
        self.combo_channel.setCurrentIndex(frame)
        self.combo_channel.blockSignals(False)
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(count - 1, 0))
        self.slider.blockSignals(False)
        for tool in (self.btn_first, self.btn_previous, self.btn_play, self.btn_next, self.btn_last, self.slider):
            tool.setEnabled(count > 1)

    def _show_position(self) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(self.frame_index())
        self.slider.blockSignals(False)
        self.frame_label.setText(f"Frame {self.frame_index() + 1} / {self.frame_count()}")

    def set_movie(self, movie: MovieData, frame: int | None = None) -> None:
        """Show ``movie`` in this window instead (e.g. with frames removed): the frames, the title and the Info
        tab follow; the processing, colours and zoom stay.  ``frame``: the one shown."""
        self.pause()
        self.dataset = movie
        self._processed.clear()
        self._levels = None
        self._fill_frames(frame)
        self.update_title()
        self.refresh_info()
        self.update_image(keep_levels=False)
        self._show_position()

    # ------------------------------------------------------------ playing
    def is_playing(self) -> bool:
        return self.timer.isActive()

    def play(self) -> None:
        """Play the frames one after the other (from the first again when the last one is shown, without Loop)."""
        if self.frame_count() < 2:
            self.pause()
            return
        if self.frame_index() == self.frame_count() - 1 and not self.btn_loop.isChecked():
            self.set_frame(0)
        self.timer.start(round(self.spin_delay.value() * 1000))
        self.btn_play.setChecked(True)
        self.btn_play.setIcon(self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_MediaPause))
        self.btn_play.setToolTip("Pause")

    def pause(self) -> None:
        self.timer.stop()
        self.btn_play.setChecked(False)
        self.btn_play.setIcon(self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_MediaPlay))
        self.btn_play.setToolTip("Play the movie")

    def _play_next(self) -> None:
        following = self.frame_index() + 1
        if following >= self.frame_count():
            if not self.btn_loop.isChecked():
                self.pause()
                return
            following = 0
        self.set_frame(following)

    def _delay_changed(self, seconds: float) -> None:
        self.dataset.frame_delay = float(seconds)  # (saved with the movie)
        if self.is_playing():
            self.timer.setInterval(round(seconds * 1000))

    # ---------------------------------------------------- display (image window)
    def title_details(self) -> str:
        return f"{self.frame_count()} frames, {super().title_details()}"

    def cache_size(self) -> int:
        """Every frame processed is kept while the movie plays (as long as they take less than ``CACHE_BYTES``)."""
        rows, cols = self.dataset.shape
        return max(32, min(self.frame_count() + 8, int(CACHE_BYTES // max(rows * cols * 8, 1))))

    @staticmethod
    def _one_range() -> bool:
        """Settings ▸ Palette range ▸ Fit to movie: one colour range for every frame."""
        return representation.current().movie_palette == "movie"

    def colour_levels(self) -> tuple[float, float] | None:
        """Fit to movie: from the lowest to the highest value of all the frames as displayed (else None: each
        frame its own range)."""
        if not self._one_range():
            return None
        key = (id(self.dataset), history_key(self.history), id(representation.current()))
        cached = getattr(self, "_levels", None)
        if cached is None or cached[0] != key:
            lows, highs = [], []
            for k in range(self.frame_count()):
                data = self.displayed_data(k)
                finite = data[np.isfinite(data)]
                if finite.size:
                    lows.append(float(finite.min()))
                    highs.append(float(finite.max()))
            self._levels = (key, (min(lows), max(highs)) if lows else None)
        return self._levels[1]

    # ------------------------------------------------- frames to new windows
    def average_dataset(self) -> ImageData:
        """The average of every frame as displayed (the processing applied; measured values, never relative Z),
        as one image "… (average of N frames)".  Raises ValueError for frames of different units."""
        count = self.frame_count()
        quantities = [self.displayed_quantity(k) for k in range(count)]
        units = {unit for _, unit in quantities}
        if len(units) > 1:
            raise ValueError(f"The frames have different units ({', '.join(sorted(u or 'no unit' for u in units))}):"
                             " they cannot be averaged.")
        names = {name for name, _ in quantities}
        name = names.pop() if len(names) == 1 else "Average"
        values = average_frames([self.processed_data(k) for k in range(count)])
        processing = " → ".join(t for t in (self.processing_text(), f"average of {count} frames") if t)
        channel = Channel(name=name, unit=units.pop(), data=values, direction=self.dataset.channels[0].direction,
                          meta={"Processing": processing,
                                "Steps": [image_step_name(step) for step in self.history] + ["average"]})
        image = frame_image(self.dataset, 0)  # (the movie's frame and notes, as an image)
        info = {key: value for key, value in image.info.items() if key not in ("Frame of", "Frame")}
        info["Average of"] = f"{count} frames of {self.dataset.name}"
        return dataclasses.replace(image, name=f"{self.dataset.name} (average of {count} frames)",
                                   channels=[channel], info=info)

    def frame_window_state(self) -> dict:
        """The display of a frame opened alone (Frame to image): the movie's processing (still undoable there)
        and colours."""
        return {"channel": 0, "colormap": self.colormap_name, "palette": colormap_state(self.colormap_name),
                "processing": [dict(step) if isinstance(step, dict) else step for step in self.history],
                "reverse": self.reversed_colours}

    # ---------------------------------------------------- display settings
    def view_state(self) -> dict:
        state = super().view_state()
        state.update(frame_delay=self.spin_delay.value(), loop=self.btn_loop.isChecked())
        return state

    def apply_view_state(self, state: dict) -> None:
        super().apply_view_state(state)
        if "frame_delay" in state:
            self.spin_delay.setValue(float(state["frame_delay"]))
        self.btn_loop.setChecked(bool(state.get("loop", True)))
        self._show_position()

    def hideEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self.pause()  # (a closed or minimised movie stops)
        super().hideEvent(event)


# ---------------------------------------------------------- Create movie
class CreateMovieDialog(QtWidgets.QDialog):
    """Create movie from images: the frames are the images shown in image windows, in the order added.

    Three columns, in the order of the work (user's wish): *Current frame* — its picture and where it comes from;
    *Select...* chooses it among the image windows (SPM IMAGE Selection), *Add to movie* adds it, *Multiple add...*
    adds several images at once, in the order clicked —; *Last frame added* — its picture, where it comes from, the
    number of frames, *Remove* (takes it out again) —; *Movie preview* — the frames played one after the other, the
    *Delay between frames* (1 s at first).  Under them the *Movie file* (``.mpp``; *Change file...*), then OK (it makes
    the movie: at least two frames) and Cancel.
    """

    def __init__(self, windows: list[ImageWindow], current: ImageWindow | None, path: str | Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create movie from images")
        self.windows = list(windows)
        self.path = Path(path)
        self.current: ImageWindow | None = None
        self.frames: list[ImageData] = []
        self._pictures: list[QtGui.QImage] = []
        self._looks: list[tuple[str, bool]] = []  # (palette, reversed) of the window of each frame
        self._shown = 0  # the frame of the preview

        # Three columns, in the order of the work (user's wish: tidy, the steps from left to right): the image of the
        # current frame and the buttons that add it — the frames added (the last one, how many, Remove) — the preview
        # of the movie (its delay); under them the movie file, then OK and Cancel.  Each column: its picture on top,
        # what it shows under it, its buttons at its foot, level with the others'.
        self.picture_current = _picture_label()
        self.label_frame = _caption()
        self.btn_select = QtWidgets.QPushButton("Select...")
        self.btn_select.setToolTip("Choose the image of the current frame among the image windows")
        self.btn_add = QtWidgets.QPushButton("Add to movie")
        self.btn_add.setToolTip("Add the current frame at the end of the movie")
        self.btn_multiple = QtWidgets.QPushButton("Multiple add...")
        self.btn_multiple.setToolTip("Choose several image windows: each one is added, in the order clicked")
        current_box = _column("Current frame", self.picture_current, [self.label_frame],
                              [self.btn_select, self.btn_add, self.btn_multiple])

        self.picture_last = _picture_label()
        self.label_last = _caption()
        self.label_count = QtWidgets.QLabel()
        self.label_count.setToolTip("Frames in the movie (at least two)")
        count_row = QtWidgets.QHBoxLayout()
        count_row.addWidget(QtWidgets.QLabel("Number of frames added:"))
        count_row.addWidget(self.label_count)
        count_row.addStretch(1)
        self.btn_remove = QtWidgets.QPushButton("Remove")
        self.btn_remove.setToolTip("Take the last frame added out of the movie")
        last_box = _column("Last frame added", self.picture_last, [self.label_last, count_row], [self.btn_remove])

        self.picture_preview = _picture_label()
        self.label_preview = _caption()
        self.spin_delay = QtWidgets.QDoubleSpinBox()
        self.spin_delay.setRange(0.05, 60.0)
        self.spin_delay.setDecimals(2)
        self.spin_delay.setSingleStep(0.1)
        self.spin_delay.setSuffix(" s")
        self.spin_delay.setValue(DEFAULT_DELAY)
        self.spin_delay.setToolTip("Delay between two frames (the preview, and the movie when it plays)")
        # (the label above its box, both as wide as the column: the whole label shown, in any language — side by side
        # it was cut in a column as narrow as the picture)
        delay_label = QtWidgets.QLabel("Delay between frames:")
        delay_label.setWordWrap(True)
        delay_label.setBuddy(self.spin_delay)
        preview_box = _column("Movie preview", self.picture_preview, [self.label_preview], [delay_label, self.spin_delay])

        self.label_file = QtWidgets.QLineEdit()  # (the whole path, read only: scrolled, in its tool tip too)
        self.label_file.setReadOnly(True)
        self.label_file.setMinimumWidth(280)
        self.btn_file = QtWidgets.QPushButton("Change file...")
        self.btn_file.setToolTip(f"The movie file ({MOVIE_EXTENSION}) written by OK")
        file_row = QtWidgets.QHBoxLayout()
        file_row.addWidget(QtWidgets.QLabel("Movie file:"))
        file_row.addWidget(self.label_file, 1)
        file_row.addWidget(self.btn_file)

        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        for button in (self.btn_select, self.btn_add, self.btn_multiple, self.btn_remove, self.btn_file):
            button.setAutoDefault(False)  # (Enter: OK, not the button that had the focus)
        columns = QtWidgets.QHBoxLayout()
        for box in (current_box, last_box, preview_box):
            columns.addWidget(box, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(columns, 1)
        layout.addLayout(file_row)
        layout.addWidget(self.buttons)
        # (never smaller than its contents: the captions' wrapped lines — longer as frames are added — keep their room)
        layout.setSizeConstraint(QtWidgets.QLayout.SizeConstraint.SetMinimumSize)

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._next_preview)
        self.btn_file.clicked.connect(self.change_file)
        self.btn_select.clicked.connect(self.select)
        self.btn_add.clicked.connect(self.add_current)
        self.btn_multiple.clicked.connect(self.multiple_add)
        self.btn_remove.clicked.connect(self.remove_last)
        self.spin_delay.valueChanged.connect(lambda _value: self._restart_preview())
        self.set_path(self.path)
        self.set_current(current if current in self.windows else None)
        self._update()

    # ------------------------------------------------------------ choices
    def set_path(self, path: str | Path) -> None:
        path = Path(path)
        self.path = path if path.suffix.lower() == MOVIE_EXTENSION else path.with_name(path.name + MOVIE_EXTENSION)
        self.label_file.setText(str(self.path))
        self.label_file.setCursorPosition(0)  # (a long path: its beginning shown, the rest scrolled)
        self.label_file.setToolTip(str(self.path))

    def change_file(self) -> None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Movie file", str(self.path),
                                                        f"Movies (*{MOVIE_EXTENSION})")
        if path:
            self.set_path(path)

    def set_current(self, window: ImageWindow | None) -> None:
        """The image of the current frame (None: none chosen)."""
        self.current = window
        if window is None:
            self.label_frame.setText("No image chosen: Select... one")
            _show_picture(self.picture_current, None)
        else:
            self.label_frame.setText(frame_text(frame_from_window(window)))
            _show_picture(self.picture_current, window.plot.map_image())
        self._update()

    def _choose(self, single: bool) -> list[ImageWindow]:
        dialog = CurveSelectionDialog(
            self.windows, self, minimum=1, title="SPM IMAGE Selection", noun="images", single=single,
            action="add to the movie", selected=[self.current] if single and self.current is not None else [],
            hint="Click the image of the current frame." if single else
            "Click the images to add to the movie, in the order wanted (numbered on the tiles); click again to "
            "leave one out.")
        try:
            if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return []
            return dialog.selected_windows()
        finally:
            dialog.deleteLater()

    def select(self) -> None:
        """Select...: the image of the current frame, among the image windows."""
        chosen = self._choose(single=True)
        if chosen:
            self.set_current(chosen[0])

    def add_window(self, window: ImageWindow) -> None:
        """The image shown in ``window`` (as it is now: processing, colours) as the next frame."""
        self.frames.append(frame_from_window(window))
        self._pictures.append(window.plot.map_image())
        self._looks.append((window.colormap_name, window.reversed_colours))
        self._update()

    def add_current(self) -> None:
        """Add to movie: the current frame at the end of the movie."""
        if self.current is not None:
            self.add_window(self.current)

    def multiple_add(self) -> None:
        """Multiple add...: several image windows, each one added, in the order clicked."""
        chosen = self._choose(single=False)
        for window in chosen:
            self.add_window(window)
        if chosen:
            self.set_current(chosen[-1])

    def remove_last(self) -> None:
        """Remove: the last frame added out of the movie."""
        if self.frames:
            for frames in (self.frames, self._pictures, self._looks):
                frames.pop()
            self._update()

    # ------------------------------------------------------------ display
    def _update(self) -> None:
        count = len(self.frames)
        self.label_count.setText(str(count))
        self.label_last.setText(frame_text(self.frames[-1]) if count else "No frame added yet")
        self.btn_add.setEnabled(self.current is not None)
        self.btn_select.setEnabled(bool(self.windows))
        self.btn_multiple.setEnabled(bool(self.windows))
        self.btn_remove.setEnabled(count > 0)
        _show_picture(self.picture_last, self._pictures[-1] if count else None)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(count >= MIN_FRAMES)
        self._restart_preview()

    def _restart_preview(self) -> None:
        self._shown = max(len(self.frames) - 1, 0) if self._shown >= len(self.frames) else self._shown
        self._show_preview()
        if len(self.frames) > 1:
            self.timer.start(round(self.spin_delay.value() * 1000))
        else:
            self.timer.stop()

    def _next_preview(self) -> None:
        if self.frames:
            self._shown = (self._shown + 1) % len(self.frames)
        self._show_preview()

    def _show_preview(self) -> None:
        if not self.frames:
            _show_picture(self.picture_preview, None)
            self.label_preview.setText(f"Add at least {MIN_FRAMES} frames")
            return
        _show_picture(self.picture_preview, self._pictures[self._shown])
        self.label_preview.setText(f"Frame {self._shown + 1} / {len(self.frames)}")

    # ------------------------------------------------------------- result
    def movie(self) -> MovieData:
        """The movie of the frames added, named after its file."""
        return make_movie(self.frames, self.path.stem, self.path, self.spin_delay.value())

    def state(self) -> dict:
        """The display of the movie window: the colours of the first frame's image."""
        colormap, reverse = self._looks[0] if self._looks else ("", False)
        state = {"channel": 0, "processing": [], "reverse": reverse, "frame_delay": self.spin_delay.value()}
        if colormap:
            state.update(colormap=colormap, palette=colormap_state(colormap))
        return state

    def done(self, result: int) -> None:
        self.timer.stop()
        super().done(result)


# ---------------------------------------------------------- Remove frames
class RemoveFramesDialog(QtWidgets.QDialog):
    """Remove Movie Frames: the current frame (chosen here, its picture shown), from it to the last
    frame, or from the first frame to it.  *Apply* removes them (again and again if wanted), OK removes the
    chosen ones if they were not applied yet and closes, Cancel puts the movie back as it was."""

    CHOICES = {"current": "Remove current frame", "to_last": "Remove from current frame to last frame",
               "from_first": "Remove from first frame to current frame"}

    def __init__(self, window: MovieWindow, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Remove Movie Frames")
        self.movie_window = window
        self.original, self.original_frame = window.dataset, window.frame_index()
        self._applied = False  # the choice shown was applied (OK closes without removing more)
        self.radios: dict[str, QtWidgets.QRadioButton] = {}
        choices = QtWidgets.QGroupBox()
        choices_layout = QtWidgets.QVBoxLayout(choices)
        for key, text in self.CHOICES.items():
            self.radios[key] = QtWidgets.QRadioButton(text)
            self.radios[key].toggled.connect(self._changed)
            choices_layout.addWidget(self.radios[key])
        self.radios["current"].setChecked(True)
        self.btn_apply = QtWidgets.QPushButton("Apply")
        self.btn_apply.setToolTip("Remove the chosen frames now (the window stays open)")
        choices_layout.addWidget(self.btn_apply, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        current_box = QtWidgets.QGroupBox("CURRENT FRAME:")
        current_box.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        self.picture = _picture_label()
        self.spin = QtWidgets.QSpinBox()
        self.spin.setToolTip("The current frame (1 = the first)")
        current_layout = QtWidgets.QVBoxLayout(current_box)
        current_layout.addWidget(self.picture, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        current_layout.addWidget(self.spin, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        self.label_count = QtWidgets.QLabel()
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(choices)
        left.addWidget(self.label_count)
        left.addStretch(1)
        left.addWidget(buttons)
        layout = QtWidgets.QHBoxLayout(self)
        layout.addLayout(left, 1)
        layout.addWidget(current_box)
        self.btn_apply.clicked.connect(self.apply)
        self.spin.valueChanged.connect(self._frame_chosen)
        self._refresh()

    def choice(self) -> str:
        return next(key for key, radio in self.radios.items() if radio.isChecked())

    def set_choice(self, key: str) -> None:
        self.radios[key].setChecked(True)

    def indices(self) -> list[int]:
        """The frames to remove (0 = the first)."""
        current, count = self.spin.value() - 1, self.movie_window.frame_count()
        return {"current": [current], "to_last": list(range(current, count)),
                "from_first": list(range(0, current + 1))}[self.choice()]

    def apply(self) -> bool:
        """Remove the chosen frames from the movie (refused if none would stay)."""
        try:
            movie = remove_frames(self.movie_window.dataset, self.indices())
        except ValueError as exc:
            QtWidgets.QMessageBox.information(self, "Remove Movie Frames", f"{exc}.")
            return False
        removed = self.indices()
        self.movie_window.set_movie(movie, frame=min(removed[0], len(movie.channels) - 1))
        self._refresh()
        self._applied = True
        return True

    def accept(self) -> None:
        if not self._applied and not self.apply():
            return
        super().accept()

    def reject(self) -> None:
        if self.movie_window.dataset is not self.original:
            self.movie_window.set_movie(self.original, frame=self.original_frame)
        super().reject()

    def _changed(self, *_args) -> None:
        self._applied = False

    def _frame_chosen(self, number: int) -> None:
        self.movie_window.set_frame(number - 1)
        _show_picture(self.picture, self.movie_window.plot.map_image())
        self._applied = False

    def _refresh(self) -> None:
        """The frame spin box and the picture for the movie as it is now."""
        count = self.movie_window.frame_count()
        self.spin.blockSignals(True)
        self.spin.setRange(1, count)
        self.spin.setValue(self.movie_window.frame_index() + 1)
        self.spin.blockSignals(False)
        self.spin.setSuffix(f" / {count}")
        _show_picture(self.picture, self.movie_window.plot.map_image())
        self.label_count.setText(f"The movie has {count} frame{'s' if count > 1 else ''}.")
