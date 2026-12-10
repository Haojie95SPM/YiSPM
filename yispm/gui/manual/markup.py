# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The pages of the User manual (Help ▸ User manual) and the short markup they are written in.

A page is a :class:`Page`: its key (``"process.plane"``), title, one-line summary (shown in the index's tool tips
and the table of contents of its chapter), the menu items it explains (``where``: "Process ▸ Plane ▸ Global plane"
— shown at its top with their tool bar icons and shortcuts, and checked by the tests: every menu item of the
program must be explained by a page), its body and its sub-pages.  The body is HTML with a few additions,
turned into the HTML that Qt's text browser shows by :func:`render_body`:

* ``[[key]]`` / ``[[key|text]]`` — a link to another page (its title, or ``text``);
* ``<tip>…</tip>``, ``<note>…</note>``, ``<example title="…">…</example>``, ``<how>…</how>`` — boxes: a tip, a
  caution, a worked example, how the tool works inside (the method, the formulas);
* ``<m>File ▸ Open</m>`` — a menu path; ``<k>Ctrl+Z</k>`` — a key;
* ``<fig name="plane">caption</fig>`` — a picture made by :mod:`.figures` (with the program's own processing);
* ``<formula>…</formula>`` — a formula on a line of its own;
* ``<credit>…</credit>`` — a credit to other work (the software that inspired the program, the article a method is
  adapted from): the only text of the manual allowed to name other software (the tests check every other word).
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import dataclass, field

# The colours of the boxes: (stripe, background, title)
BOXES = {"tip": ("#2f7fd0", "#eef5fd", "Tip"),
         "note": ("#d08a1a", "#fdf6ea", "Note"),
         "example": ("#3a9a4b", "#eff8f0", "Example"),
         "how": ("#7a7f87", "#f3f4f6", "How it works")}

STYLE_SHEET = """
h1 { color: #17375e; margin-top: 2px; margin-bottom: 2px; }
h2 { color: #17375e; margin-top: 14px; margin-bottom: 4px; }
h3 { color: #17375e; margin-top: 14px; margin-bottom: 3px; }
p { margin-top: 3px; margin-bottom: 7px; }
li { margin-bottom: 3px; }
a { color: #1a5fb4; text-decoration: none; }
code { font-family: Consolas, 'Courier New', monospace; color: #6a2c00; }
.lead { color: #3c4650; font-size: large; }
.crumb { color: #6b7480; font-size: small; }
.menu { font-weight: bold; color: #2a2f36; }
.key { font-family: Consolas, 'Courier New', monospace; background-color: #e9ecef; color: #222222; }
.caption { color: #555555; font-size: small; }
.small { color: #5c6670; font-size: small; }
.formula { font-family: 'Cambria Math', 'Cambria', 'Times New Roman', serif; font-size: large; }
.credit { color: #3c4650; }
th { background-color: #e8edf3; color: #17375e; }
"""
CREDIT = re.compile(r"<credit>(.*?)</credit>", re.S)


@dataclass
class Page:
    key: str
    title: str
    summary: str
    body: str
    where: tuple[str, ...] = ()   # the menu items it explains: "Process ▸ Plane ▸ Global plane"
    code: tuple[str, ...] = ()    # where it is in the code: "processing/image.py"
    see: tuple[str, ...] = ()     # related pages (keys)
    children: list["Page"] = field(default_factory=list)
    generated: str = ""           # a page made when shown, from the running program ("menus", "toolbars")


def page(key: str, title: str, summary: str, body: str, *, where=(), code=(), see=(), children=(),
         generated: str = "") -> Page:
    return Page(key, title, summary, body, tuple(where), tuple(code), tuple(see), list(children), generated)


def walk(pages: list[Page]):
    """Every page, in reading order (a chapter, then its pages)."""
    for item in pages:
        yield item
        yield from walk(item.children)


LINK = re.compile(r"\[\[([\w.\-]+)(?:\|([^\]]+))?\]\]")
BOX = re.compile(r"<(tip|note|how)>(.*?)</\1>", re.S)
EXAMPLE = re.compile(r'<example(?: title="([^"]*)")?>(.*?)</example>', re.S)
FIG = re.compile(r'<fig name="([\w\-]+)"(?: width="(\d+)")?>(.*?)</fig>', re.S)


def _same(text: str) -> str:
    return text


def box(kind: str, content: str, title: str | None = None, ui: Callable[[str], str] = _same) -> str:
    """A box: a coloured stripe on the left, a light background, its title in bold.  ``ui``: the texts of the manual
    in its language (:class:`.translation.Texts`: "Tip", "Note"…)."""
    stripe, background, default = BOXES[kind]
    default = ui(default)
    heading = default if title is None else f"{default} — {title}" if kind == "example" else title
    content = content.strip()
    joint = "" if content.startswith("<") and not content.startswith(("<b>", "<i>", "<a ", "<k>", "<m>")) else "<br>"
    return (f'<table width="100%" cellspacing="0" cellpadding="0" style="margin-top: 6px; margin-bottom: 10px;">'
            f'<tr><td width="5" bgcolor="{stripe}"></td>'
            f'<td bgcolor="{background}" style="padding: 7px 10px 7px 10px;">'
            f'<b style="color: {stripe};">{heading}</b>{joint}{content}</td></tr></table>')


def render_body(body: str, titles: dict[str, str], ui: Callable[[str], str] = _same) -> str:
    """The page's markup (see the module's description) as Qt rich text (``ui``: see :func:`box`)."""
    def link(match: re.Match) -> str:
        key, text = match.group(1), match.group(2)
        return f'<a href="page:{key}">{text or titles.get(key, key)}</a>'

    text = LINK.sub(link, body)
    text = EXAMPLE.sub(lambda m: box("example", m.group(2), m.group(1) or None, ui), text)
    text = BOX.sub(lambda m: box(m.group(1), m.group(2), ui=ui), text)
    text = FIG.sub(lambda m: (f'<p align="center"><img src="fig:{m.group(1)}"'
                              + (f' width="{m.group(2)}"' if m.group(2) else "")
                              + f'><br><span class="caption">{m.group(3).strip()}</span></p>'), text)
    text = re.sub(r"<formula>(.*?)</formula>", r'<p align="center" class="formula">\1</p>', text, flags=re.S)
    text = re.sub(r"<m>(.*?)</m>", r'<span class="menu">\1</span>', text, flags=re.S)
    text = re.sub(r"<k>(.*?)</k>", r'<span class="key">&nbsp;\1&nbsp;</span>', text, flags=re.S)
    text = CREDIT.sub(r'<span class="credit">\1</span>', text)
    return text


TAG = re.compile(r"<[^>]+>")


def plain_text(page_: Page) -> str:
    """The words of a page (title, summary, menu items, body), for the search."""
    body = LINK.sub(lambda m: m.group(2) or m.group(1), page_.body)
    text = " ".join((page_.title, page_.summary, " ".join(page_.where), body))
    return html.unescape(TAG.sub(" ", text))


def links_of(page_: Page) -> list[str]:
    """The keys of the pages that ``page_`` links to (its body and See also)."""
    return [m.group(1) for m in LINK.finditer(page_.body)] + list(page_.see)


def figures_of(page_: Page) -> list[str]:
    return [m.group(1) for m in FIG.finditer(page_.body)]
