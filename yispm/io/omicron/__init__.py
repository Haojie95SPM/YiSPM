# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Readers of ``.par`` parameter files with their data files, of ``*_mtrx`` result files and of ``*_flat`` files."""

from . import scala  # noqa: F401  (importing registers the reader)
from . import matrix  # noqa: F401  (importing registers the reader)
from . import flat  # noqa: F401  (importing registers the reader)
