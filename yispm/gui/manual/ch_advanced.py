# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""User manual: Advanced process — fitting and spectroscopy models (:mod:`.adv_fitting`), spectroscopic imaging,
ncAFM and palettes (:mod:`.adv_imaging`)."""

from . import adv_fitting, adv_imaging
from .markup import page

CHAPTER = page(
    "advanced", "Advanced process",
    "Fitting, peaks and baselines, superconducting gaps, Kondo resonances, gate dependent STS and imaging, QPI, drift "
    "correction, geometric phase analysis, spectroscopic maps, ncAFM and palettes.",
    """
<p>The tools of the <m>Advanced process</m> menu.  Most open a <b>window of their own</b> beside the data — the data window is
not changed — and their results open as new windows with <i>Create window</i>.  Every picture of these windows (GPA,
Lawler–Fujita, the fits' residuals and sample curves, the Peak Analyzer's preview, the spectroscopic maps, frequency shift
deconvolution, KPFM) has its own <i>Create window</i> in its lower left corner, shown only while the mouse is over it: what
the picture shows, in a window of its own.  Fit windows draw their range (a blue band) and
their fit on the graph of the curve window they belong to; one such tool at a time per window of curves.</p>
<p>The fitting windows share one design: the range fitted on the graph, starting values found from the data, fixed
parameters and bounds, iterations, parameters with their errors, statistics, residuals, <i>Copy report</i> and <i>Create
window</i>.  [[advanced.fit-results]] explains how to read their results.</p>
""",
    children=adv_fitting.PAGES + adv_imaging.PAGES)
