# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ordinary pictures as data (user's wish): PNG, JPEG, TIFF, BMP, WebP, GIF.

* The values are the pixels' as stored: 8 bits 0 … 255, **16 bits kept** 0 … 65535 (16-bit PNG and TIFF); a TIFF of
  32- or 64-bit numbers (floating point or integers, one value per pixel, not compressed: the pictures of measuring
  programs) read exactly, as stored (YiSPM's own reading of its strips: tags ImageWidth 256, ImageLength 257,
  BitsPerSample 258, Compression 259 = 1, StripOffsets 273, SamplesPerPixel 277 = 1, RowsPerStrip 278,
  StripByteCounts 279, SampleFormat 339 — 1 unsigned, 2 signed, 3 floating point).
* A grey picture: one channel, *Intensity*; a colour picture: *Grey* (0.299 R + 0.587 G + 0.114 B) and the *Red*,
  *Green* and *Blue* channels (transparency left out).
* The **EXIF orientation** of a photograph is applied: the picture as it is shown, its first row on top.
* Lengths in pixels (no calibration in a picture); its texts (PNG text chunks…) are its information.
* An animated GIF, a TIFF of several pages: a movie of its frames (when they are of one size).
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

from ...core.data import Channel, MovieData, SPMData
from .._tiff import is_tiff, read_tags, tag_int
from ..registry import FileReader, ReaderError, register_reader
from ..others import _shared as t

TIFF_SAMPLE_TYPES = {(1, 32): "u4", (2, 32): "i4", (3, 32): "f4", (1, 64): "u8", (2, 64): "i8", (3, 64): "f8"}
GREY_WEIGHTS = (0.299, 0.587, 0.114)


def _magic(head: bytes) -> str:
    """The kind of picture its first bytes say ("" if none)."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"BM") and len(head) > 14:
        return "bmp"
    if is_tiff(head):
        return "tiff"
    return ""


def tiff_numbers(raw: bytes) -> np.ndarray | None:
    """A TIFF of one 32- or 64-bit number per pixel, not compressed, as stored (first row on top); None for any other
    TIFF (left to Qt's reader)."""
    try:
        tags, order = read_tags(raw)
    except ReaderError:
        return None
    width, height = tag_int(tags, 256, order), tag_int(tags, 257, order)
    bits = tag_int(tags, 258, order) or 1
    kind = TIFF_SAMPLE_TYPES.get((tag_int(tags, 339, order) or 1, bits))
    if (not width or not height or kind is None or (tag_int(tags, 259, order) or 1) != 1
            or (tag_int(tags, 277, order) or 1) != 1 or 273 not in tags):
        return None
    per_strip = min(tag_int(tags, 278, order) or height, height)
    strips = -(-height // per_strip)
    offsets = tags[273]
    size = len(offsets) // strips  # (SHORT or LONG offsets: known by the number of strips)
    code = {2: "H", 4: "I", 8: "Q"}.get(size)
    if code is None:
        return None
    starts = struct.unpack_from(f"{order}{strips}{code}", offsets, 0)
    item = bits // 8
    rows = []
    for strip, start in enumerate(starts):
        lines = min(per_strip, height - strip * per_strip)
        count = lines * width
        if start + count * item > len(raw):
            raise ReaderError("The TIFF's data run past the end of the file (truncated file?)")
        rows.append(np.frombuffer(raw, dtype=np.dtype(kind).newbyteorder(order), count=count, offset=start))
    return np.concatenate(rows).reshape(height, width).astype(float)


def _pixels(image, kind, channels: int) -> np.ndarray:
    """The pixels of a QImage as (rows, columns, channels) numbers of ``kind`` (each row without its padding) — a copy:
    the image (often a converted, temporary one) may be gone as soon as this returns."""
    rows, cols = image.height(), image.width()
    line = image.bytesPerLine()
    buffer = np.frombuffer(image.constBits(), dtype=np.uint8, count=line * rows).reshape(rows, line)
    used = cols * channels * np.dtype(kind).itemsize
    return np.array(buffer[:, :used], copy=True).view(kind).reshape(rows, cols, channels)


def picture_channels(image) -> list[Channel]:
    """The channels of a QImage: *Intensity* (grey), or *Grey*, *Red*, *Green*, *Blue* — 16 bits kept."""
    from PySide6 import QtGui

    formats = QtGui.QImage.Format
    deep = image.depth() > 32 or image.format() in (formats.Format_Grayscale16, formats.Format_RGBX64,
                                                    formats.Format_RGBA64, formats.Format_RGBA64_Premultiplied)
    if image.isGrayscale():
        if deep:
            grey = _pixels(image.convertToFormat(formats.Format_Grayscale16), np.uint16, 1)
        else:
            grey = _pixels(image.convertToFormat(formats.Format_Grayscale8), np.uint8, 1)
        return [t.channel("Intensity", grey[:, :, 0])]
    if deep:
        rgb = _pixels(image.convertToFormat(formats.Format_RGBX64), np.uint16, 4)
    else:
        rgb = _pixels(image.convertToFormat(formats.Format_RGBX8888), np.uint8, 4)
    red, green, blue = (rgb[:, :, k].astype(float) for k in range(3))
    grey = GREY_WEIGHTS[0] * red + GREY_WEIGHTS[1] * green + GREY_WEIGHTS[2] * blue
    return [t.channel("Grey", grey), t.channel("Red", red), t.channel("Green", green), t.channel("Blue", blue)]


def read_frames(path: Path) -> tuple[list, float, str]:
    """The frames of a picture (QImages, the EXIF orientation applied), the delay between them (s) and its format."""
    from PySide6 import QtGui

    QtGui.QImageReader.setAllocationLimit(0)  # (large microscope pictures: no limit of Qt's own)
    reader = QtGui.QImageReader(str(path))
    reader.setAutoTransform(True)
    kind = bytes(reader.format()).decode() or path.suffix.lstrip(".")
    frames, delay = [], 0.0
    animated = reader.supportsAnimation()  # (GIF, WebP: each read the next frame; TIFF pages: jumped to)
    while True:
        image = reader.read()
        if image.isNull():
            break
        frames.append(image)
        delay = max(delay, reader.nextImageDelay() / 1000.0)
        if animated:
            if not reader.canRead():
                break
        elif reader.imageCount() <= 1 or not reader.jumpToNextImage():
            break
    if not frames:
        raise ReaderError(f"The picture cannot be read: {reader.errorString()}")
    return frames, delay, kind


@register_reader
class PictureReader(FileReader):
    name = "Picture"
    vendor = "Pictures (any program)"
    patterns = ("*.png", "*.jpg", "*.jpeg", "*.tif", "*.tiff", "*.bmp", "*.webp", "*.gif")
    data_kind = "image"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        kind = _magic(head)
        if not kind or not cls.matches_name(path):
            return 0
        return 40 if kind == "tiff" else 70  # (an SPM TIFF: its own reader first)

    def read(self, path: Path) -> list[SPMData]:
        path = Path(path)
        raw = path.read_bytes()
        if is_tiff(raw):
            numbers = tiff_numbers(raw)
            if numbers is not None:
                rows, cols = numbers.shape
                return [t.image(path, self.name, [t.channel("Intensity", numbers)], cols, rows, "px",
                                metadata={"Picture": "TIFF of numbers, as stored"})]
        frames, delay, kind = read_frames(path)
        first = frames[0]
        metadata = {"Picture": kind.upper(), "Bits per pixel": first.depth(), "Pixels": f"{first.width()} × "
                                                                                       f"{first.height()}"}
        metadata.update({key: first.text(key) for key in first.textKeys() if first.text(key)})
        same = all(f.size() == first.size() for f in frames)
        if len(frames) > 1 and same:
            channels = []
            for k, frame in enumerate(frames):
                main = picture_channels(frame)[0]  # (Intensity, or Grey: a movie of one channel)
                channels.append(Channel(name=main.name, unit=main.unit, data=main.data, meta={"Frame": f"Frame {k + 1}"}))
            cols, rows = first.width(), first.height()
            return [MovieData(name=path.name, source_path=path, source_format=self.name, channels=channels,
                              metadata={**metadata, "Frames": len(frames)}, x_size=float(cols), y_size=float(rows),
                              x_offset=cols / 2, y_offset=rows / 2, xy_unit="px", frame_delay=delay or 1.0)]
        return [t.image(path, self.name, picture_channels(first), first.width(), first.height(), "px",
                        metadata=metadata)]
