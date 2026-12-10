# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Readers of general data files (user's wish): NumPy arrays (``.npy``, ``.npz``), MATLAB data (``.mat``) and ordinary
pictures as data (PNG, JPEG, TIFF, BMP, WebP, GIF) — arrays without the calibration of an SPM file: their lengths in
pixels (or points), their values as stored — and generic text data (``.dat``, ``.txt``: numbers in columns, with or
without a header, as curves — :mod:`.text_columns`).  YiSPM's own readers (the MAT layout: :mod:`.matlab`)."""

from . import arrays, matlab, pictures, text_columns  # noqa: F401
