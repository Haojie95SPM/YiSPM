# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The chapters of the User manual, in the order of its index.

**Keep the manual up to date**: a new tool, option or window is explained on the page of its chapter (or a new
page), and every new menu item is listed in the ``where`` of the page that explains it — the tests check that each
menu item of the program has a page, that every link leads to a page, and that no page names other software."""

from __future__ import annotations

from . import (ch_advanced, ch_analysis, ch_curves, ch_display, ch_files, ch_movies, ch_process, ch_programming,
               ch_reference, ch_start, ch_welcome, ch_windows)

HOME = "welcome"
CHAPTERS = [ch_welcome.CHAPTER, ch_start.CHAPTER, ch_files.CHAPTER, ch_windows.CHAPTER, ch_display.CHAPTER,
            ch_process.CHAPTER, ch_analysis.CHAPTER, ch_curves.CHAPTER, ch_movies.CHAPTER, ch_advanced.CHAPTER,
            ch_programming.CHAPTER, ch_reference.CHAPTER]
