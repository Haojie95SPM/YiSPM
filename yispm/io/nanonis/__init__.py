# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Readers of .sxm scans, .dat spectra, .3ds grids and .nsp spectra."""

from . import sxm, spec, grid, nsp  # noqa: F401  (importing registers the readers)
