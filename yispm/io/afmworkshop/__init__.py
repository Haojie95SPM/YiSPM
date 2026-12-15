# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Readers of text images (``.wsf``), force-distance curves (``.csv``) and force maps (``.zip`` of curves)."""

from . import wsf  # noqa: F401  (importing registers the reader)
from . import force  # noqa: F401  (importing registers the readers)
