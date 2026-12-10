# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Export Video (user's wish): the frames of a movie, or the maps of a grid spectroscopy or QPI stack through
its sweep (e.g. the dI/dV maps at every bias), as a video — **MP4** (H.264, by Qt Multimedia), **animated GIF** or
**AVI** (Motion JPEG).

Each frame is the window's map as shown (palette, contrast, scale bar, texts, contour lines), or the whole plot with
its axes and colour bar, at the width chosen, optionally with the frame's bias (or its name for a movie) written on it.
The GIF and AVI files are written here (:func:`write_gif`: one palette for all the frames by median cut, LZW
compression as the GIF89a format defines it; :func:`write_avi`: the RIFF structure of AVI files with a JPEG picture per
frame); MP4 goes through Qt Multimedia's encoder (:func:`write_mp4`).
"""

from __future__ import annotations

import contextlib
import math
import os
import secrets
import struct
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.session import write_atomically
from .portable import named_font

FORMATS = {"mp4": ("MP4 (H.264)", "*.mp4"), "gif": ("Animated GIF", "*.gif"), "avi": ("AVI (Motion JPEG)", "*.avi")}
CONTENTS = {"map": "The map (with its scale bar, texts and contour lines)",
            "plot": "The plot with its axes and colour bar"}
SETTINGS = "video"


# ======================================================================================== pictures as arrays
def _rgb(image: QtGui.QImage) -> np.ndarray:
    """The pixels of a picture as an array (rows × columns × 3, uint8)."""
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    width, height, line = image.width(), image.height(), image.bytesPerLine()
    data = np.frombuffer(image.constBits(), np.uint8, count=line * height).reshape(height, line)
    return data[:, :width * 3].reshape(height, width, 3).copy()


def _even(image: QtGui.QImage) -> QtGui.QImage:
    """The picture with an even width and height (white added: H.264 needs them)."""
    width, height = image.width() + image.width() % 2, image.height() + image.height() % 2
    if (width, height) == (image.width(), image.height()):
        return image
    out = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    out.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(out)
    painter.drawImage(0, 0, image)
    painter.end()
    return out


# ======================================================================================== GIF
def median_cut(pixels: np.ndarray, colours: int = 256) -> np.ndarray:
    """A palette of up to ``colours`` colours for ``pixels`` (n × 3): the box of the colours split at the median of its
    widest channel, again and again (the box of the widest spread times its pixels first), each colour the mean of
    its box."""
    def score(box: np.ndarray) -> float:
        return float((box.max(axis=0) - box.min(axis=0)).max() * len(box)) if len(box) > 1 else -1.0

    first = pixels.astype(np.int32)
    boxes, scores = [first], [score(first)]
    while len(boxes) < colours:
        k = int(np.argmax(scores))
        if scores[k] <= 0:
            break
        box = boxes.pop(k)
        scores.pop(k)
        channel = int(np.argmax(box.max(axis=0) - box.min(axis=0)))
        order = np.argsort(box[:, channel], kind="stable")
        half = len(box) // 2
        for part in (box[order[:half]], box[order[half:]]):
            boxes.append(part)
            scores.append(score(part))
    palette = np.array([b.mean(axis=0) for b in boxes if len(b)], dtype=float)
    return np.clip(np.round(palette), 0, 255).astype(np.uint8)


def palette_lookup(palette: np.ndarray) -> np.ndarray:
    """The palette's nearest colour of every colour of 5 bits per channel (32 × 32 × 32 → index)."""
    levels = (np.arange(32) * 8 + 4).astype(float)
    grid = np.stack(np.meshgrid(levels, levels, levels, indexing="ij"), axis=-1).reshape(-1, 3)
    p = palette.astype(float)
    nearest = np.empty(len(grid), dtype=np.uint8)
    for start in range(0, len(grid), 4096):
        chunk = grid[start:start + 4096]
        distance = ((chunk[:, None, :] - p[None, :, :]) ** 2).sum(axis=2)
        nearest[start:start + 4096] = np.argmin(distance, axis=1)
    return nearest.reshape(32, 32, 32)


def lzw_compress(indices: bytes, minimum: int = 8) -> bytes:
    """The LZW codes of the GIF format for the colour indices of a picture (``minimum`` bits per index): codes of
    growing width (up to 12 bits), packed from the lowest bit, a clear code when the table of 4096 is full."""
    clear, end = 1 << minimum, (1 << minimum) + 1
    table: dict[int, int] = {}
    next_code, width = end + 1, minimum + 1
    out = bytearray()
    buffer, bits = 0, 0

    def emit(code: int) -> None:
        nonlocal buffer, bits
        buffer |= code << bits
        bits += width
        while bits >= 8:
            out.append(buffer & 0xFF)
            buffer >>= 8
            bits -= 8

    emit(clear)
    if not indices:
        emit(end)
        if bits:
            out.append(buffer & 0xFF)
        return bytes(out)
    prefix = indices[0]
    for byte in indices[1:]:
        key = (prefix << 8) | byte
        code = table.get(key)
        if code is not None:
            prefix = code
            continue
        emit(prefix)
        if next_code < 4096:
            table[key] = next_code
            next_code += 1
            if next_code > (1 << width) and width < 12:
                width += 1
        else:
            emit(clear)
            table.clear()
            next_code, width = end + 1, minimum + 1
        prefix = byte
    emit(prefix)
    emit(end)
    if bits:
        out.append(buffer & 0xFF)
    return bytes(out)


def write_gif(path: str | Path, frames: Sequence[QtGui.QImage], fps: float, loop: bool = True,
              progress: Callable[[int, int], bool] | None = None) -> Path:
    """An animated GIF of ``frames`` (one palette for all, from a sample of their pixels), ``fps`` frames per second
    (the delays rounded to hundredths of a second), looping forever when ``loop``."""
    arrays = [_rgb(frame) for frame in frames]
    if not arrays:
        raise ValueError("No frame to write")
    height, width = arrays[0].shape[:2]
    rng = np.random.default_rng(0)
    each = max(2000, 120000 // len(arrays))  # (at most about 120000 pixels for the palette)
    sample = np.concatenate([a.reshape(-1, 3)[rng.integers(0, a.shape[0] * a.shape[1], min(each, a.size // 3))]
                             for a in arrays])
    palette = median_cut(sample, 256)
    full = np.zeros((256, 3), dtype=np.uint8)
    full[:len(palette)] = palette
    lookup = palette_lookup(palette)
    delay = max(2, int(round(100.0 / max(fps, 0.01))))
    data = bytearray(b"GIF89a")
    data += struct.pack("<HHBBB", width, height, 0xF7, 0, 0)  # (a global table of 256 colours)
    data += full.tobytes()
    if loop:
        data += b"\x21\xFF\x0BNETSCAPE2.0\x03\x01" + struct.pack("<H", 0) + b"\x00"
    for number, array in enumerate(arrays):
        if array.shape[:2] != (height, width):
            raise ValueError("The frames must all have the same size")
        indices = lookup[array[:, :, 0] >> 3, array[:, :, 1] >> 3, array[:, :, 2] >> 3]
        data += b"\x21\xF9\x04\x04" + struct.pack("<H", delay) + b"\x00\x00"  # (graphic control: kept, delay)
        data += b"\x2C" + struct.pack("<HHHHB", 0, 0, width, height, 0) + b"\x08"
        compressed = lzw_compress(indices.tobytes(), 8)
        for start in range(0, len(compressed), 255):
            block = compressed[start:start + 255]
            data += bytes([len(block)]) + block
        data += b"\x00"
        if progress is not None and progress(number + 1, len(arrays)) is False:
            raise InterruptedError("Stopped")
    data += b"\x3B"
    path = Path(path)
    write_atomically(path, bytes(data))  # (whole or not at all: a video saved before stays if it fails)
    return path


# ======================================================================================== AVI (Motion JPEG)
def _jpeg(image: QtGui.QImage, quality: int) -> bytes:
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.convertToFormat(QtGui.QImage.Format.Format_RGB32).save(buffer, "JPG", int(quality))
    return bytes(buffer.data())


def _chunk(fourcc: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if len(payload) % 2 else b""
    return fourcc + struct.pack("<I", len(payload)) + payload + pad


def write_avi(path: str | Path, frames: Sequence[QtGui.QImage], fps: float, quality: int = 90,
              progress: Callable[[int, int], bool] | None = None) -> Path:
    """An AVI of ``frames`` as Motion JPEG (a JPEG picture per frame), ``fps`` frames per second: the RIFF list of
    headers (main header, stream header, bitmap format 'MJPG'), the list of the frames and their index."""
    if not frames:
        raise ValueError("No frame to write")
    width, height = frames[0].width(), frames[0].height()
    pictures = []
    for number, frame in enumerate(frames):
        if (frame.width(), frame.height()) != (width, height):
            raise ValueError("The frames must all have the same size")
        pictures.append(_jpeg(frame, quality))
        if progress is not None and progress(number + 1, len(frames)) is False:
            raise InterruptedError("Stopped")
    count, largest = len(pictures), max(len(p) for p in pictures)
    rate, scale = int(round(fps * 1000)), 1000
    main = struct.pack("<IIIIIIIIII4I", int(round(1e6 / fps)), int(largest * fps), 0, 0x10, count, 0, 1, largest,
                       width, height, 0, 0, 0, 0)
    stream = (b"vids" + b"MJPG" + struct.pack("<IHHIIIIIIIIhhhh", 0, 0, 0, 0, scale, rate, 0, count, largest,
                                              0xFFFFFFFF, 0, 0, 0, width, height))
    bitmap = struct.pack("<IiiHH4sIiiII", 40, width, height, 1, 24, b"MJPG", width * height * 3, 0, 0, 0, 0)
    header_list = b"hdrl" + _chunk(b"avih", main) + _chunk(b"LIST", b"strl" + _chunk(b"strh", stream)
                                                            + _chunk(b"strf", bitmap))
    movie = bytearray(b"movi")
    index = bytearray()
    for picture in pictures:
        offset = len(movie)  # (from the "movi" of the list)
        movie += _chunk(b"00dc", picture)
        index += b"00dc" + struct.pack("<III", 0x10, offset, len(picture))
    body = b"AVI " + _chunk(b"LIST", header_list) + _chunk(b"LIST", bytes(movie)) + _chunk(b"idx1", bytes(index))
    path = Path(path)
    write_atomically(path, b"RIFF" + struct.pack("<I", len(body)) + body)
    return path


# ======================================================================================== MP4 (Qt Multimedia)
def mp4_available(platform: str | None = None) -> bool:
    """Whether MP4 (H.264) can be written here: on Windows always (its own encoder); elsewhere when Qt Multimedia
    has an H.264 encoder (on Linux it may have none: the dialog then offers GIF and AVI only)."""
    if (sys.platform if platform is None else platform) == "win32":
        return True
    try:
        from PySide6 import QtMultimedia as qm

        media = qm.QMediaFormat(qm.QMediaFormat.FileFormat.MPEG4)
        return qm.QMediaFormat.VideoCodec.H264 in media.supportedVideoCodecs(qm.QMediaFormat.ConversionMode.Encode)
    except (ImportError, AttributeError, RuntimeError):
        return False


def write_mp4(path: str | Path, frames: Sequence[QtGui.QImage], fps: float, quality: int = 90,
              progress: Callable[[int, int], bool] | None = None, timeout: float = 120.0) -> Path:
    """An MP4 (H.264) of ``frames`` by Qt Multimedia's encoder (the frames given an even size), ``fps`` frames per
    second; ValueError when the encoder is not available or fails."""
    try:
        from PySide6 import QtMultimedia  # noqa: F401 (whether Qt has its Multimedia module)
    except ImportError as exc:  # (a Qt without its Multimedia module)
        raise ValueError(f"MP4 needs Qt Multimedia: {exc}") from None
    if not frames:
        raise ValueError("No frame to write")
    path = Path(path)
    # (written beside it under another name, put in its place once complete: a video saved before stays if it fails)
    temporary = path.with_name(f".{path.stem}.{os.getpid()}.{secrets.token_hex(4)}{path.suffix or '.mp4'}")
    try:
        _record_mp4(temporary, frames, fps, quality, progress, timeout)
        os.replace(temporary, path)
    finally:
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)
    return path


def _record_mp4(path: Path, frames: Sequence[QtGui.QImage], fps: float, quality: int,
                progress: Callable[[int, int], bool] | None, timeout: float) -> None:
    """The MP4 of :func:`write_mp4`, written to ``path`` (a new file)."""
    from PySide6 import QtMultimedia as qm

    pictures = [_even(frame).convertToFormat(QtGui.QImage.Format.Format_ARGB32) for frame in frames]
    frame_input = qm.QVideoFrameInput()
    session = qm.QMediaCaptureSession()
    recorder = qm.QMediaRecorder()
    session.setVideoFrameInput(frame_input)
    session.setRecorder(recorder)
    media = qm.QMediaFormat(qm.QMediaFormat.FileFormat.MPEG4)
    media.setVideoCodec(qm.QMediaFormat.VideoCodec.H264)
    recorder.setMediaFormat(media)
    recorder.setVideoFrameRate(float(fps))
    recorder.setVideoResolution(pictures[0].size())
    recorder.setQuality(qm.QMediaRecorder.Quality.VeryHighQuality if quality >= 90 else
                        qm.QMediaRecorder.Quality.HighQuality if quality >= 70 else
                        qm.QMediaRecorder.Quality.NormalQuality if quality >= 45 else qm.QMediaRecorder.Quality.LowQuality)
    recorder.setOutputLocation(QtCore.QUrl.fromLocalFile(str(path)))
    errors: list[str] = []
    recorder.errorOccurred.connect(lambda _error, text: errors.append(text))
    sent = [0]
    stopped = [False]
    step = int(round(1e6 / fps))

    def send() -> None:
        while sent[0] < len(pictures):
            frame = qm.QVideoFrame(pictures[sent[0]])
            frame.setStartTime(sent[0] * step)
            frame.setEndTime((sent[0] + 1) * step)
            if not frame_input.sendVideoFrame(frame):
                return  # (readyToSendVideoFrame: the next ones)
            sent[0] += 1
            if progress is not None and progress(sent[0], len(pictures)) is False:
                errors.append("Stopped")
                break
        if not stopped[0]:
            stopped[0] = True
            recorder.stop()

    loop = QtCore.QEventLoop()
    frame_input.readyToSendVideoFrame.connect(send)
    recorder.recorderStateChanged.connect(
        lambda state: loop.quit() if state == qm.QMediaRecorder.RecorderState.StoppedState else None)
    recorder.record()
    send()
    QtCore.QTimer.singleShot(int(timeout * 1000), loop.quit)
    if recorder.recorderState() != qm.QMediaRecorder.RecorderState.StoppedState:
        loop.exec()
    if errors or not path.exists() or path.stat().st_size < 100 or sent[0] < len(pictures):
        raise ValueError("The MP4 could not be written" + (f": {errors[0]}" if errors else "") +
                         " — try GIF or AVI")


WRITERS = {"mp4": write_mp4, "gif": write_gif, "avi": write_avi}


# ======================================================================================== the frames of a window
def frame_source(window) -> tuple[int, Callable[[int], str], Callable[[int], None], Callable[[], int]] | None:
    """(the frames, the label of frame k, show frame k, the frame shown) of a movie or of a grid's maps; None when the
    window has no frames."""
    from .data_windows import GridWindow
    from .movie import MovieWindow

    if isinstance(window, MovieWindow):
        return (window.frame_count(), lambda k: window.dataset.frame_name(k), window.set_frame, window.frame_index)
    if isinstance(window, GridWindow) and hasattr(window, "slider") and len(getattr(window, "v", [])) > 1:
        sweep = window.dataset.sweep
        return (len(window.v), lambda k: f"{sweep.name} = {window.sweep_value_text(k)}", window.slider.setValue,
                window.slider.value)
    return None


def render_frame(window, content: str, width: int, label: str = "") -> QtGui.QImage:
    """The picture of the frame shown: the map as copied (Copy, with its scale bar, texts, contour lines) or the plot
    with its axes and colour bar, ``width`` pixels wide, with ``label`` written in its top left corner."""
    plot = window.map_plot()
    if plot is None:
        raise ValueError("The window has no map")
    if content == "plot":
        image = plot.grab().toImage()
    else:
        image = plot.map_image(min_size=max(width, 64), scale_bar=True)
    if image.width() != width:
        height = max(2, int(round(image.height() * width / image.width())))
        image = image.scaled(width, height, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                             QtCore.Qt.TransformationMode.SmoothTransformation)
    image = image.convertToFormat(QtGui.QImage.Format.Format_RGB32)
    if label:
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        font = named_font("Arial")  # (on Linux, a sans serif in its place)
        font.setPixelSize(max(10, int(image.height() * 0.045)))
        font.setBold(True)
        path = QtGui.QPainterPath()
        path.addText(QtCore.QPointF(image.width() * 0.03, image.height() * 0.03 + font.pixelSize()), font, label)
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 200), max(2.0, font.pixelSize() / 7)))
        painter.drawPath(path)
        painter.fillPath(path, QtGui.QColor("white"))
        painter.end()
    return image


class ExportVideoDialog(QtWidgets.QDialog):
    """File ▸ Export Video: the format, the frames (from … to), the frame rate, what each frame shows, its width, the
    label written on it, the quality — kept for the next time (``store``)."""

    def __init__(self, window, parent=None, store: QtCore.QSettings | None = None):
        source = frame_source(window)
        if source is None:
            raise ValueError("Export Video needs a movie, or a grid spectroscopy or QPI stack (its maps through the "
                             "sweep)")
        super().__init__(parent)
        self.window, self.store = window, store
        self.count, self.label_of, self.show, self.shown = source
        self.setWindowTitle(f"Export Video — {window.dataset.name}")

        def value(key, default, kind=str):
            return store.value(f"{SETTINGS}/{key}", default, type=kind) if store is not None else default

        self.combo_format = QtWidgets.QComboBox()
        for key, (text, _pattern) in FORMATS.items():
            if key != "mp4" or mp4_available():  # (no H.264 encoder: GIF and AVI only)
                self.combo_format.addItem(text, key)
        self.combo_format.setCurrentIndex(max(0, self.combo_format.findData(value("format", "mp4"))))
        self.spin_first, self.spin_last = QtWidgets.QSpinBox(), QtWidgets.QSpinBox()
        for spin in (self.spin_first, self.spin_last):
            spin.setRange(1, self.count)
        self.spin_first.setValue(1)
        self.spin_last.setValue(self.count)
        self.label_first, self.label_last = QtWidgets.QLabel(), QtWidgets.QLabel()
        self.spin_fps = QtWidgets.QDoubleSpinBox()
        self.spin_fps.setRange(0.2, 60.0)
        self.spin_fps.setDecimals(1)
        self.spin_fps.setValue(float(value("fps", 5.0, float)))
        self.spin_fps.setSuffix(" frames/s")
        self.combo_content = QtWidgets.QComboBox()
        for key, text in CONTENTS.items():
            self.combo_content.addItem(text, key)
        self.combo_content.setCurrentIndex(max(0, self.combo_content.findData(value("content", "map"))))
        self.spin_width = QtWidgets.QSpinBox()
        self.spin_width.setRange(64, 3840)
        self.spin_width.setSingleStep(32)
        self.spin_width.setValue(int(value("width", 720, int)))
        self.spin_width.setSuffix(" px")
        self.spin_width.setToolTip("The width of the video (the height in the map's proportions); GIF: smaller files "
                                   "below 600 px")
        self.check_label = QtWidgets.QCheckBox("Write the bias (a movie: the frame's name) on each frame")
        self.check_label.setChecked(bool(value("label", True, bool)))
        self.spin_quality = QtWidgets.QSpinBox()
        self.spin_quality.setRange(10, 100)
        self.spin_quality.setValue(int(value("quality", 90, int)))
        self.spin_quality.setToolTip("MP4 and AVI: the picture quality (higher: larger files)")
        self.check_loop = QtWidgets.QCheckBox("Loop forever (GIF)")
        self.check_loop.setChecked(bool(value("loop", True, bool)))
        form = QtWidgets.QFormLayout()
        form.addRow("Format:", self.combo_format)
        first = QtWidgets.QHBoxLayout()
        first.addWidget(self.spin_first)
        first.addWidget(self.label_first, 1)
        last = QtWidgets.QHBoxLayout()
        last.addWidget(self.spin_last)
        last.addWidget(self.label_last, 1)
        form.addRow("From frame:", first)
        form.addRow("To frame:", last)
        form.addRow("Frame rate:", self.spin_fps)
        form.addRow("Each frame:", self.combo_content)
        form.addRow("Width:", self.spin_width)
        form.addRow("", self.check_label)
        form.addRow("Quality:", self.spin_quality)
        form.addRow("", self.check_loop)
        self.form = form
        self.label_info = QtWidgets.QLabel()
        self.label_info.setWordWrap(True)
        self.label_info.setStyleSheet("color:#555;")
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.btn_export = buttons.addButton("Export...", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.export)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.label_info)
        layout.addWidget(buttons)
        for widget in (self.spin_first, self.spin_last, self.spin_fps):
            widget.valueChanged.connect(self._update)
        self.combo_format.currentIndexChanged.connect(self._update)
        self.path: Path | None = None
        self._update()

    def _update(self, *_args) -> None:
        self.label_first.setText(self.label_of(self.spin_first.value() - 1))
        self.label_last.setText(self.label_of(self.spin_last.value() - 1))
        kind = self.combo_format.currentData()
        self.form.setRowVisible(self.spin_quality, kind in ("mp4", "avi"))
        self.form.setRowVisible(self.check_loop, kind == "gif")
        frames = abs(self.spin_last.value() - self.spin_first.value()) + 1
        self.label_info.setText(f"{frames} frames, {frames / self.spin_fps.value():.1f} s; the frames go from the first "
                                "to the last (the last before the first: backwards)")

    def settings(self) -> dict:
        return {"format": self.combo_format.currentData(), "fps": self.spin_fps.value(),
                "content": self.combo_content.currentData(), "width": self.spin_width.value(),
                "label": self.check_label.isChecked(), "quality": self.spin_quality.value(),
                "loop": self.check_loop.isChecked()}

    def frames(self) -> list[int]:
        first, last = self.spin_first.value() - 1, self.spin_last.value() - 1
        return list(range(first, last + 1)) if last >= first else list(range(first, last - 1, -1))

    def export(self, path: str | Path | None = None) -> Path | None:
        """The video written to ``path`` (else a file chosen); its path, None if cancelled."""
        settings = self.settings()
        kind = settings["format"]
        if path is None:
            start = str(Path(self.window.dataset.source_path).with_suffix(FORMATS[kind][1][1:]))
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export video", start,
                                                            f"{FORMATS[kind][0]} ({FORMATS[kind][1]})")
            if not path:
                return None
        if self.store is not None:
            for key, value in settings.items():
                self.store.setValue(f"{SETTINGS}/{key}", value)
        frames = self.frames()
        progress = QtWidgets.QProgressDialog("Drawing the frames…", "Stop", 0, 2 * len(frames), self)
        progress.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)
        before = self.shown()
        pictures = []
        try:
            for number, index in enumerate(frames):
                self.show(index)
                QtWidgets.QApplication.processEvents()
                label = self.label_of(index) if settings["label"] else ""
                pictures.append(render_frame(self.window, settings["content"], settings["width"], label))
                progress.setValue(number + 1)
                if progress.wasCanceled():
                    return None
            sizes = {(p.width(), p.height()) for p in pictures}
            if len(sizes) > 1:  # (the plot's frames may differ by a pixel: all as the first)
                width, height = pictures[0].width(), pictures[0].height()
                pictures = [p.scaled(width, height) for p in pictures]
            progress.setLabelText(f"Writing the {FORMATS[kind][0]}…")

            def step(done: int, total: int) -> bool:
                progress.setValue(len(frames) + done)
                QtWidgets.QApplication.processEvents()
                return not progress.wasCanceled()

            options = {"loop": settings["loop"]} if kind == "gif" else {"quality": settings["quality"]}
            written = WRITERS[kind](path, pictures, settings["fps"], progress=step, **options)
        except (ValueError, InterruptedError, OSError) as exc:
            QtWidgets.QMessageBox.warning(self, "Export video", str(exc))
            return None
        finally:
            self.show(before)
            progress.close()
        self.path = Path(written)
        self.accept()
        return self.path
