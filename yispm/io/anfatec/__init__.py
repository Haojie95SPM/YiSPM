# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Readers of the files of the Anfatec SXM software (STM, AFM, ncAFM, KPFM): a scan's parameter file (``.txt``) with
its ``.int`` images (:mod:`.scan`), grid spectroscopy files (``…_Matrix.dat``) and single spectra (``.dat``)
(:mod:`.spectra`).  The formats are described in :mod:`.header` and :mod:`.spectra`; this program's own code reads
them (written from the files themselves and the vendor's documentation and example script)."""

from . import scan  # noqa: F401  (importing registers the reader)
from . import spectra  # noqa: F401  (importing registers the readers)
