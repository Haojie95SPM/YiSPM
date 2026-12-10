# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Readers of text-header formats (.top, .cur, .gsi...) and their legacy binary formats."""

from . import modern, legacy  # noqa: F401  (importing registers the readers)
