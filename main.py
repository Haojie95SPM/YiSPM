# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Start YiSPM: python main.py [files to open ...]

YiSPM — a software for SPM data analysis and processing.
The source code was written with Claude Code, the AI coding assistant of Anthropic (model Claude Opus 5.5), under the
direction of the author; the ideas, the design and the logic of the software are the author's own (see Help ▸ About
and docs/README.md).
"""

import sys

MINIMUM_PYTHON = (3, 10)

if __name__ == "__main__":
    if sys.version_info < MINIMUM_PYTHON:  # (checked before the program's modules: they need it to be read at all)
        sys.exit(f"YiSPM needs Python {'.'.join(map(str, MINIMUM_PYTHON))} or newer; this is Python "
                 f"{sys.version.split()[0]}.")
    from yispm.gui.app import run

    sys.exit(run())
