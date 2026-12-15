# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File input: ``load_file(path)`` reads any supported file (Help ▸ Supported File Formats).

Importing the format sub-packages registers their readers.
"""

from .registry import (
    FileReader,
    ReaderError,
    UnsupportedFileError,
    detect_reader,
    dialog_patterns,
    file_patterns,
    format_patterns,
    load_file,
    register_reader,
    registered_readers,
)

# Register all readers (import order = order in the GUI filter list).
from . import wsxm, nanonis, createc, park, bruker, nanosurf, omicron, rhk, jpk, asylum, anfatec, afmworkshop, native, general, others, nexus  # noqa: E402,F401,E501

__all__ = [
    "FileReader",
    "ReaderError",
    "UnsupportedFileError",
    "detect_reader",
    "dialog_patterns",
    "file_patterns",
    "format_patterns",
    "load_file",
    "register_reader",
    "registered_readers",
]
