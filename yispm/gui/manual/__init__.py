# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Help ▸ User manual: how to use the program — every window, tool and analysis explained, with examples.

* :mod:`.markup` — the pages (:class:`~.markup.Page`) and the short markup they are written in;
* ``ch_*.py`` — the chapters, :mod:`.content` — their order;
* :mod:`.figures` — the example pictures, made with the program's own processing;
* :mod:`.window` — the window: index, search, page.
"""

from .content import CHAPTERS, HOME
from .window import UserManualWindow, menu_actions, menu_text

__all__ = ["CHAPTERS", "HOME", "UserManualWindow", "menu_actions", "menu_text"]
