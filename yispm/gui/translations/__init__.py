# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The texts of the program's windows in other languages (File ▸ Settings ▸ General Settings ▸ Language): one module
per language (``es``, ``zh_CN``, ``fr``, ``de``), each a dictionary ``TEXTS`` from the English text — as the program
writes it, without its accelerator "&" and a trailing "...", "…" or ":" — to its translation (:mod:`..language`).

To translate a new text: add it to every module (a text a module does not hold stays in English).  Texts the program
builds itself may hold placeholders in braces ({app}, {link}…), kept as they are.
"""
