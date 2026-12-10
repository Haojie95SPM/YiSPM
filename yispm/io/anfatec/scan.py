# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""A scan of the Anfatec SXM software: its parameter file (``.txt``, :mod:`.header`) and the images it lists
(``.int``): topography, current, lock-in, amplitude, phase, frequency shift (ncAFM)… forward and backward, opened as one
image window with a channel box.  A spectrum per pixel (``FileDesc2`` blocks, e.g. PiFM sweeps) opens as a grid with
the image as its topography.  The grid spectroscopy files listed (``…_Matrix.dat``) are files of their own
(:mod:`.spectra`): the image's Info names them.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from ...core.data import Axis, Channel, GridData, ImageData
from ...core.units import parse_unit
from .._common import floats, to_float, to_int
from ..registry import FileReader, ReaderError, register_reader
from .header import (VENDOR, Header, caption_parts, data_file, in_si, is_parameter_file, read_header, scan_info)

FORMAT_NAME = "Scan parameter file with images"
DEFAULT_LENGTH_UNIT = "µm"  # (the program's scan sizes when a file does not give their unit)
# The caption of a grid spectroscopy file: "<spectroscopy>-<signal>(<a>/<b>)", e.g. "X(U)-It_to_PC(100/100)",
# "X(U) CL-It(10/10)", "X(t) z-Step-T-B(5/5)" (the spectroscopy ends with ")", "CL", "Step"…; the signal may hold "-")
_SPECTROSCOPY = (re.compile(r"^\s*(.*?(?:\)|CL|Step|noise|Spec))\s*-\s*(.+?)\s*\((\d+)\s*/\s*(\d+)\)\s*$", re.I),
                 re.compile(r"^\s*(.+?)\s*-\s*(.+?)\s*\((\d+)\s*/\s*(\d+)\)\s*$"))


class Frame:
    """The scan frame of a parameter file: pixels, size, centre (m) and angle (degrees, counter-clockwise)."""

    def __init__(self, header: Header):
        fields = header.fields
        self.xres, self.yres = to_int(fields.get("xPixel")), to_int(fields.get("yPixel"))
        if self.xres <= 0 or self.yres <= 0:
            raise ReaderError("No image size (xPixel, yPixel) in the parameter file")
        self.x_factor = parse_unit(fields.get("XPhysUnit") or DEFAULT_LENGTH_UNIT)[0]
        self.y_factor = parse_unit(fields.get("YPhysUnit") or fields.get("XPhysUnit") or DEFAULT_LENGTH_UNIT)[0]
        self.width = abs(header.value("XScanRange", 1.0)) * self.x_factor
        self.height = abs(header.value("YScanRange", header.value("XScanRange", 1.0))) * self.y_factor
        self.centre = (header.value("xCenter", 0.0) * self.x_factor, header.value("yCenter", 0.0) * self.y_factor)
        self.angle = header.value("Angle", 0.0)


def spectroscopy_caption(caption: str) -> tuple[str, str, int, int] | None:
    """(spectroscopy, signal, a, b) of a grid file's caption: "X(U)-It_to_PC(100/100)" -> ("X(U)", "It_to_PC", 100,
    100); None for another caption."""
    match = next((m for m in (p.match(caption or "") for p in _SPECTROSCOPY) if m), None)
    if not match:
        return None
    kind, signal, a, b = match.groups()
    return kind.strip(), signal.strip(), int(a), int(b)


def read_int_image(path: Path, xres: int, yres: int) -> tuple[np.ndarray, str]:
    """The raw values of an ``.int`` image (little-endian int32, the top row first) as floats, and a note when the file
    is shorter (a scan stopped early: the lines not scanned without data) or longer than the image."""
    raw = path.read_bytes()
    count = xres * yres
    values = np.frombuffer(raw, "<i4", count=min(len(raw) // 4, count)).astype(float)
    note = ""
    if values.size < count:
        note = f"{path.name}: incomplete image ({values.size // xres} of {yres} lines)"
        values = np.concatenate([values, np.full(count - values.size, np.nan)])
    elif len(raw) > 4 * count:
        note = f"{path.name}: {len(raw) - 4 * count} bytes more than the image (left out)"
    return values.reshape(yres, xres), note


@register_reader
class AnfatecScanReader(FileReader):
    """The parameter file of a scan and its ``.int`` images (see the module)."""

    name = FORMAT_NAME
    vendor = VENDOR
    patterns = ("*.txt",)
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        return 100 if is_parameter_file(head) else 0

    def read(self, path: Path) -> list:
        path = Path(path)
        header = read_header(path)
        frame = Frame(header)
        notes: list[str] = []
        image = self.image(path, header, frame, notes)
        datasets: list = [image] if image is not None else []
        for block in header.spectrograms:
            try:
                grid = self._spectrogram(path, header, frame, block, image)
            except (OSError, ValueError, ReaderError) as exc:
                notes.append(f"{block.get('Caption') or block.get('FileName', '?')} not read: {exc}")
                continue
            if grid is not None:
                datasets.append(grid)
        if notes:
            for dataset in datasets:
                dataset.info["Note"] = "; ".join(notes)
        if not datasets:
            raise ReaderError("No image of this parameter file was found" + (f" ({'; '.join(notes)})" if notes else ""))
        return datasets

    # ------------------------------------------------------------------ the image
    @staticmethod
    def image(path: Path, header: Header, frame: Frame | None = None, notes: list[str] | None = None) -> ImageData | None:
        """The image of every ``.int`` file of the parameter file ``path`` (None if none is found)."""
        frame = frame or Frame(header)
        notes = notes if notes is not None else []
        channels = []
        grids = []
        missing = []
        for block in header.files:
            name = block.get("FileName", "")
            if name.lower().endswith(".dat") or spectroscopy_caption(block.get("Caption", "")):
                grids.append(block)
                continue
            file = data_file(path, name)
            if file is None:
                missing.append(block.get("Caption") or name or "?")
                continue
            raw, note = read_int_image(file, frame.xres, frame.yres)
            if note:
                notes.append(note)
            scale, offset = to_float(block.get("Scale"), 1.0), to_float(block.get("Offset"), 0.0)
            data, unit = in_si(raw * scale + offset, block.get("PhysUnit", ""))
            channel_name, direction = caption_parts(block.get("Caption") or Path(name).stem)
            channels.append(Channel(name=channel_name, unit=unit, data=data, direction=direction,
                                    meta={"File": file.name, "conversion": f"raw × {scale:g} + {offset:g} "
                                                                          f"{block.get('PhysUnit', '')}".rstrip()}))
        if missing:
            notes.insert(0, f"{len(missing)} image file{'s' if len(missing) > 1 else ''} not found next to the "
                            f"parameter file: {', '.join(missing)}")
        if not channels:
            return None
        info = scan_info(header)
        if grids:
            info["Grid spectroscopy"] = _grid_files(grids)
        return ImageData(name=path.name, source_path=path, source_format=FORMAT_NAME, channels=channels,
                         metadata=header.metadata(), info=info, x_size=frame.width, y_size=frame.height,
                         x_offset=frame.centre[0], y_offset=frame.centre[1], angle=frame.angle)

    # -------------------------------------------------------- spectrum per pixel
    @staticmethod
    def _spectrogram(path: Path, header: Header, frame: Frame, block: dict, image: ImageData | None) -> GridData | None:
        """A ``FileDesc2`` block (``DataType : Spectrogram``): ``BytesPerPixel / BytesPerReading`` int32 readings per
        pixel, pixel after pixel (top row first), raw × Scale + Offset; the sweep values (one per reading) in the
        text file ``FileNameWavelengths`` (else the reading's number)."""
        file = data_file(path, block.get("FileName", ""))
        if file is None:
            raise ReaderError("file missing")
        per_pixel = to_int(block.get("BytesPerPixel"))
        per_reading = to_int(block.get("BytesPerReading"), 4) or 4
        if per_reading != 4 or per_pixel <= 0 or per_pixel % per_reading:
            raise ReaderError(f"{per_pixel} bytes per pixel of {per_reading} bytes: not read")
        readings = per_pixel // per_reading
        raw = file.read_bytes()
        count = frame.xres * frame.yres * readings
        if len(raw) < 4 * count:
            raise ReaderError(f"{file.name} is shorter than {frame.xres} × {frame.yres} pixels of {readings} readings")
        cube = np.frombuffer(raw, "<i4", count=count).astype(float).reshape(frame.yres, frame.xres, readings)
        scale, offset = to_float(block.get("Scale"), 1.0), to_float(block.get("Offset"), 0.0)
        data, unit = in_si(cube * scale + offset, block.get("PhysUnit", ""))
        sweep_values = None
        sweep_file = data_file(path, block.get("FileNameWavelengths", ""))
        if sweep_file is not None:
            numbers = floats(sweep_file.read_bytes().decode("latin-1"))
            if len(numbers) >= readings:
                sweep_values = np.asarray(numbers[-readings:], dtype=float)  # (the last numbers: after any header)
        if sweep_values is not None:
            sweep_values, sweep_unit = in_si(sweep_values, block.get("PhysUnitWavelengths", ""))
            sweep = Axis(name="Wavelength" if sweep_unit == "m" else "Sweep", unit=sweep_unit, values=sweep_values)
        else:
            sweep = Axis(name="Reading", unit="", values=np.arange(readings, dtype=float))
        name, direction = caption_parts(block.get("Caption") or file.stem)
        info = scan_info(header)
        info["Data type"] = (f"{block.get('DataType', 'Spectrogram')}: {readings} readings per pixel (read as "
                             "stored, pixel after pixel — not yet checked on real files)")
        return GridData(name=f"{path.stem} {block.get('Caption') or name}", source_path=path,
                        source_format=FORMAT_NAME,
                        channels=[Channel(name=name, unit=unit, data=data, direction=direction,
                                          meta={"File": file.name})],
                        metadata=header.metadata(), info=info, sweep=sweep, x_size=frame.width, y_size=frame.height,
                        x_offset=frame.centre[0], y_offset=frame.centre[1], angle=frame.angle, topography=image)


def _grid_files(blocks: list[dict]) -> str:
    """The grid spectroscopy files listed: "X(U), 100 × 100 points: It_to_PC, Lia1R (open their _Matrix.dat
    files)"."""
    groups: dict[str, list[str]] = {}
    for block in blocks:
        parsed = spectroscopy_caption(block.get("Caption", ""))
        key = f"{parsed[0]}, {parsed[2]} × {parsed[3]} points" if parsed else "spectroscopy"
        groups.setdefault(key, []).append(parsed[1] if parsed else Path(block.get("FileName", "?")).name)
    text = "; ".join(f"{key}: {', '.join(names)}" for key, names in groups.items())
    return f"{text} (open their _Matrix.dat files)"
