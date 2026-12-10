# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""What differs between the library versions the program supports (``requirements.txt``): one name for each."""

from __future__ import annotations

import numpy as np

#: The trapezoidal rule: ``numpy.trapezoid`` from NumPy 2.0 (which renamed it), ``numpy.trapz`` before.
trapezoid = getattr(np, "trapezoid", None) or np.trapz
