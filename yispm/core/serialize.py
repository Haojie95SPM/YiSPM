# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert datasets to bytes and back (used by Edit ▸ Copy / Paste between program windows).

The format is a NumPy ``.npz`` archive: every array of the dataset is stored
as such, and the rest (names, units, header, ...) as JSON in the entry
``"__json__"``.  It never uses pickle, so data pasted from the clipboard
cannot run code, and only the classes of :mod:`.data` are rebuilt.

The conversion is generic over the dataclasses, so new fields added to the
data model are carried along without changing this module.
"""

from __future__ import annotations

import dataclasses
import io
import json
import os
from pathlib import Path, PureWindowsPath
from typing import Any

import numpy as np

from .data import Axis, Channel, GridData, ImageData, MovieData, SPMData, SpectrumData

FORMAT_VERSION = 1
_CLASSES = {cls.__name__: cls for cls in (Axis, Channel, SPMData, ImageData, SpectrumData, GridData, MovieData)}
_JSON_KEY = "__json__"


def _encode(obj: Any, arrays: dict[str, np.ndarray]) -> Any:
    if isinstance(obj, np.ndarray):
        key = f"a{len(arrays)}"
        arrays[key] = obj
        return {"__array__": key}
    if dataclasses.is_dataclass(obj) and type(obj).__name__ in _CLASSES:
        return {"__class__": type(obj).__name__,
                "fields": {f.name: _encode(getattr(obj, f.name), arrays) for f in dataclasses.fields(obj)}}
    if isinstance(obj, dict):
        return {str(key): _encode(value, arrays) for key, value in obj.items()}
    if isinstance(obj, tuple):
        return {"__tuple__": [_encode(v, arrays) for v in obj]}
    if isinstance(obj, list):
        return [_encode(v, arrays) for v in obj]
    if isinstance(obj, Path):
        return {"__path__": str(obj)}
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, bytes):
        return obj.decode("latin-1")
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)  # anything else is only shown as text


def _decode(obj: Any, arrays) -> Any:
    if isinstance(obj, list):
        return [_decode(v, arrays) for v in obj]
    if not isinstance(obj, dict):
        return obj
    if "__array__" in obj:
        return np.array(arrays[obj["__array__"]])
    if "__class__" in obj:
        cls = _CLASSES.get(obj["__class__"])
        if cls is None:
            raise ValueError(f"Unknown data class {obj['__class__']!r}")
        return cls(**{key: _decode(value, arrays) for key, value in obj["fields"].items()})
    if "__tuple__" in obj:
        return tuple(_decode(v, arrays) for v in obj["__tuple__"])
    if "__path__" in obj:
        return portable_path(str(obj["__path__"]))
    return {key: _decode(value, arrays) for key, value in obj.items()}


def portable_path(text: str) -> Path:
    """A path written on any system, as a path of this one.  On Linux and macOS a Windows path (``C:\\...``,
    ``\\\\server\\share\\...``: a session saved on Windows) is read with its backslashes as separators — its file name
    and folders kept apart (the folder itself is not on this computer); otherwise ``Path(text)``."""
    if os.sep == "/" and "\\" in text and PureWindowsPath(text).drive:
        return Path(PureWindowsPath(text).as_posix())
    return Path(text)


def to_bytes(dataset: SPMData, extra: dict | None = None, compress: bool = False) -> bytes:
    """Serialize a dataset (and optional JSON-compatible ``extra`` information).

    ``compress``: smaller but slower (used for files on disk, not for the clipboard).
    """
    arrays: dict[str, np.ndarray] = {}
    document = {"version": FORMAT_VERSION, "dataset": _encode(dataset, arrays),
                "extra": _encode(extra or {}, arrays)}
    text = json.dumps(document).encode("utf-8")
    buffer = io.BytesIO()
    save = np.savez_compressed if compress else np.savez
    save(buffer, **{_JSON_KEY: np.frombuffer(text, dtype=np.uint8)}, **arrays)
    return buffer.getvalue()


def from_bytes(data: bytes) -> tuple[SPMData, dict]:
    """Rebuild ``(dataset, extra)`` from :func:`to_bytes` output."""
    with np.load(io.BytesIO(data), allow_pickle=False) as archive:
        document = json.loads(archive[_JSON_KEY].tobytes().decode("utf-8"))
        if document.get("version", 0) > FORMAT_VERSION:
            raise ValueError("The data were copied from a newer version of the program")
        dataset = _decode(document["dataset"], archive)
        extra = _decode(document.get("extra", {}), archive)
    if not isinstance(dataset, SPMData):
        raise ValueError("No dataset in the copied data")
    return dataset, extra
