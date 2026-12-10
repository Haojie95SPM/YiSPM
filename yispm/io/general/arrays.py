# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Arrays as datasets (NumPy ``.npy`` / ``.npz``; also the arrays of MATLAB files, :mod:`.matlab`).

An array knows its shape, not what its axes are; the choice (user's wish: open them as the program's data):

=================================  =====================================================================================
Array                              Dataset
=================================  =====================================================================================
1D (n points)                      curves against the point number — or against an array of the same length named as an
                                   X (``x``, ``bias``, ``v``, ``energy``, ``z``, ``distance``, ``time``, ``frequency``…)
                                   when it is monotonic; the 1D arrays of one length together
2D, few columns (≤ 8, rows ≥ 16)   curves: the columns (or the rows, of a short and wide array), the first one their X
                                   when it is monotonic
2D                                 an image, its first row on top, one pixel per element (lengths in pixels); the images
                                   of one shape together
3D                                 a stack of maps (spectroscopy grid): the shortest axis, first or last, the layers
complex                            its real and imaginary parts
more axes, 1 element, text         left out (numbers and texts of one element: the dataset's information)
=================================  =====================================================================================

``.npy``: one array (``numpy.load`` without pickles: an array of Python objects is refused); ``.npz``: a zip of them,
each named by its member.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np

from ...core.data import Axis, GridData, SpectrumData, SPMData
from ..registry import FileReader, ReaderError, register_reader
from ..others import _shared as t

X_NAMES = {"x", "bias", "v", "voltage", "u", "energy", "e", "z", "distance", "d", "time", "t", "frequency", "f",
           "k", "position"}
FEW_COLUMNS, MANY_ROWS = 8, 16


def _plain(name: str) -> str:
    """The last part of a name ("data.bias" -> "bias", "s(2).x" -> "x"), lower case."""
    return name.replace("(", ".").replace("{", ".").split(".")[-1].strip(")} ").lower()


def _monotonic(values: np.ndarray) -> bool:
    steps = np.diff(np.asarray(values, dtype=float))
    return values.size >= 2 and bool(np.all(np.isfinite(steps))) and (bool(np.all(steps > 0)) or
                                                                       bool(np.all(steps < 0)))


def numeric_parts(name: str, value) -> list[tuple[str, np.ndarray]]:
    """``value`` as real arrays: (name, array) — a complex one as its real and imaginary parts; [] for what is not a
    numeric array."""
    if not isinstance(value, np.ndarray) or value.dtype.kind not in "biufc" or value.dtype.names:
        return []
    array = np.squeeze(value)
    if array.dtype.kind == "c":
        return [(f"{name} (real part)", array.real.astype(float)), (f"{name} (imaginary part)", array.imag.astype(float))]
    return [(name, array.astype(float))]


def information(values: dict[str, object]) -> dict[str, object]:
    """The numbers and texts of one element among ``values`` (the information of the datasets)."""
    info = {}
    for name, value in values.items():
        if isinstance(value, str):
            info[name] = value
        elif isinstance(value, np.ndarray) and value.size == 1 and value.dtype.kind in "biuf":
            info[name] = float(value.ravel()[0])
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            info[name] = value
    return info


def datasets_from_arrays(path: Path, format_name: str, arrays: dict[str, object]) -> list[SPMData]:
    """The datasets of named arrays (see the module's table)."""
    path = Path(path)
    info = information(arrays)
    vectors: dict[int, list[tuple[str, np.ndarray]]] = {}
    images: list[t.Frame] = []
    out: list[SPMData] = []
    for name, value in arrays.items():
        for label, array in numeric_parts(name, value):
            if array.size < 2:
                continue
            if array.ndim == 1:
                vectors.setdefault(array.size, []).append((label, array))
            elif array.ndim == 2:
                rows, cols = array.shape
                if min(rows, cols) <= FEW_COLUMNS and max(rows, cols) >= MANY_ROWS:
                    out.append(_columns(path, format_name, label, array if rows >= cols else array.T, info))
                else:
                    images.append(t.Frame(channel=t.channel(label, array), width=cols, height=rows, xy_unit="px"))
            elif array.ndim == 3:
                out.append(_stack(path, format_name, label, array, info))
    spectra = [_vectors(path, format_name, group, info) for group in vectors.values()]
    out = spectra + (t.images(path, format_name, images, metadata=info) if images else []) + out
    if not out:
        raise ReaderError("The file holds no array of numbers to show (1, 2 or 3 axes)")
    if len(out) > 1:
        for number, dataset in enumerate(out, start=1):
            dataset.name = f"{path.name} [{number}]"
    return out


def _vectors(path: Path, format_name: str, group: list[tuple[str, np.ndarray]], info: dict) -> SpectrumData:
    x_index = next((k for k, (name, values) in enumerate(group) if _plain(name) in X_NAMES and _monotonic(values)
                    and len(group) > 1), None)
    if x_index is None:
        x = Axis(name="Point", unit="", values=np.arange(group[0][1].size, dtype=float))
    else:
        name, values = group[x_index]
        x = Axis(name=name, unit="", values=values)
    channels = [t.channel(name, values) for k, (name, values) in enumerate(group) if k != x_index]
    return t.curves(path, format_name, x, channels, metadata=info)


def _columns(path: Path, format_name: str, name: str, columns: np.ndarray, info: dict) -> SpectrumData:
    first = columns[:, 0]
    if columns.shape[1] > 1 and _monotonic(first):
        x = Axis(name=f"{name} column 1", unit="", values=first.copy())
        rest = range(1, columns.shape[1])
    else:
        x = Axis(name="Point", unit="", values=np.arange(columns.shape[0], dtype=float))
        rest = range(columns.shape[1])
    channels = [t.channel(f"{name} column {j + 1}", columns[:, j]) for j in rest]
    return t.curves(path, format_name, x, channels, metadata=info, name=f"{path.name} ({name})")


def _stack(path: Path, format_name: str, name: str, array: np.ndarray, info: dict) -> GridData:
    """A stack of maps: the layers along the shortest axis when it is the first or the last (else the first)."""
    shape = array.shape
    layers_last = shape[2] < shape[0] and shape[2] <= shape[1]
    cube = array if layers_last else np.moveaxis(array, 0, 2)
    rows, cols, layers = cube.shape
    sweep = Axis(name="Layer", unit="", values=np.arange(layers, dtype=float))
    return t.grid(path, format_name, [t.channel(name, cube)], sweep, cols, rows, "px", metadata=info,
                  name=f"{path.name} ({name})")


@register_reader
class NumpyReader(FileReader):
    name = "NumPy array"
    vendor = "NumPy"
    patterns = ("*.npy", "*.npz")
    data_kind = "mixed"

    @classmethod
    def sniff(cls, path: Path, head: bytes) -> int:
        if head.startswith(b"\x93NUMPY"):
            return 95
        if head.startswith(b"PK") and path.suffix.lower() == ".npz":
            return 85
        return 0

    def read(self, path: Path) -> list[SPMData]:
        path = Path(path)
        try:
            if path.suffix.lower() == ".npz" or zipfile.is_zipfile(path):
                with np.load(path, allow_pickle=False) as archive:
                    arrays = {key: archive[key] for key in archive.files}
            else:
                arrays = {path.stem: np.load(path, allow_pickle=False)}
        except ValueError as exc:  # (an array of objects: pickles are never loaded)
            raise ReaderError(f"Not an array of numbers: {exc}") from exc
        except (OSError, zipfile.BadZipFile) as exc:
            raise ReaderError(f"Not a NumPy file: {exc}") from exc
        return datasets_from_arrays(path, self.name, arrays)

