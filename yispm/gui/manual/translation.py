# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The User manual in Spanish and Simplified Chinese (user's wish): shown in the language of the program's windows
(File ▸ Settings ▸ General Settings ▸ Language) when it is one of :data:`LANGUAGES`, in English otherwise.

The English pages (``ch_*.py``, ``adv_*.py``) stay the reference: they hold the structure of the manual — its pages,
their order, the menu items they explain, their links, pictures and code.  A translation (``translations/<code>/``)
gives, page by page, the title, the summary and the body in its language:

* ``translations/<code>/<module>.py`` — ``PAGES = {key: (fingerprint, title, summary, body)}`` for the pages of the
  English module of the same name; the body in the same markup (:mod:`.markup`), its menu paths (``<m>…</m>``) named
  as the program's menus show them in that language (:mod:`yispm.gui.translations`);
* ``translations/<code>/__init__.py`` — ``UI`` (the texts of the manual's window and boxes), ``FIGURES`` (the labels
  of the example pictures, :mod:`.figures`) and ``TIPS`` (what each menu item and tool bar button does, for the two pages
  made from the running program: Reference ▸ All menu items and The tool bars), each English -> translation.

**Fingerprints**: each translated page keeps the :func:`fingerprint` of the English page it was translated from.  A page
whose English changed since is shown in English (never an outdated translation), and the tests list it, so that the
translations follow every change of the manual.  The values of the program that a page quotes (its citation, DOI,
addresses, version) are written ``{{NAME}}`` in the translations (:func:`to_tokens`): they stay exact, and changing them
does not make a page outdated.
"""

from __future__ import annotations

import dataclasses
import hashlib
import html
import importlib
import re
from functools import lru_cache

from .. import language
from .markup import Page, walk

LANGUAGES = ("es", "zh_CN")        # the languages the manual is written in, besides English
# The modules of the English pages: each has its translation module of the same name
MODULES = ("ch_welcome", "ch_start", "ch_files", "ch_windows", "ch_display", "ch_process", "ch_analysis", "ch_curves",
           "ch_movies", "ch_advanced", "adv_fitting", "adv_imaging", "ch_programming", "ch_reference")
TOKEN = re.compile(r"\{\{([A-Z_]+)\}\}")
# The texts of the manual's window and boxes (the keys of each translation's UI)
UI_TEXTS = ("User Manual", "User manual", "Manual", "Index", "Search the manual (Ctrl+F)", "Back", "Forward",
            "Contents", "◀ Previous page", "Next page ▶", "No page found", "1 page found", "{count} pages found",
            "Tip", "Note", "Example", "How it works", "Where to find it",
            "Where to find it (the icon: its tool bar button)", "In this chapter", "See also", "In the code:",
            "Open the manual from the program (Help ▸ User manual) to see this list.", "Item", "Button",
            "What it does", "Page", "Group {number}", "Main tool bar", "Image tool bar", "Curve tool bar",
            "Data book tool bar",
            "(a button with ↳ items below it has a drop-down list: the first tool on the button, the others in its "
            "list)")


# --------------------------------------------------------------------------------------- values quoted exactly
@lru_cache(maxsize=1)
def _values() -> dict[str, str]:
    """The values of the program the pages quote, by the name written in the translations: ``{{DOI}}``."""
    from ... import (AUTHOR, AUTHOR_AFFILIATION, AUTHOR_EMAIL, CITATION, COPYRIGHT, DOI, DOI_URL, LICENSE_NAME,
                     REPOSITORY_URL, VERSION, WSXM_CITATION, WSXM_DOI, WSXM_URL)
    from ...processing.image import FLATTEN_PLUS_DOI, FLATTEN_PLUS_REFERENCE

    return {"CITATION": CITATION, "WSXM_CITATION": WSXM_CITATION, "COPYRIGHT": COPYRIGHT, "LICENSE_NAME": LICENSE_NAME,
            "AUTHOR": AUTHOR, "AUTHOR_AFFILIATION": AUTHOR_AFFILIATION, "AUTHOR_EMAIL": AUTHOR_EMAIL,
            "REPOSITORY_URL": REPOSITORY_URL, "DOI_URL": DOI_URL, "DOI": DOI, "WSXM_DOI": WSXM_DOI,
            "WSXM_URL": WSXM_URL, "VERSION": VERSION, "FLATTEN_PLUS_DOI": FLATTEN_PLUS_DOI,
            # (as the page of Flatten writes it: escaped, without its DOI)
            "FLATTEN_PLUS_REFERENCE": html.escape(FLATTEN_PLUS_REFERENCE.replace(f"DOI: {FLATTEN_PLUS_DOI}", ""))}


@lru_cache(maxsize=1)
def _fragments() -> list[tuple[str, str]]:
    """(as an English page writes it, as a translation writes it), the longest first (a DOI inside a citation stays
    the citation's).  The version only where a page states it (after the program's name): a "1.0" elsewhere is a
    number."""
    from ... import APP_NAME

    values = _values()
    pairs = [(value, "{{%s}}" % name) for name, value in values.items() if name != "VERSION"]
    pairs.append((f"{APP_NAME}</b> {values['VERSION']}", f"{APP_NAME}</b> {{{{VERSION}}}}"))
    return sorted(pairs, key=lambda pair: -len(pair[0]))


def to_tokens(text: str) -> str:
    """An English text with the values it quotes written as ``{{NAME}}`` (see the module)."""
    for value, token in _fragments():
        text = text.replace(value, token)
    return text


def from_tokens(text: str) -> str:
    """A translated text with its ``{{NAME}}`` replaced by the values of the program."""
    values = _values()
    return TOKEN.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def fingerprint(page: Page) -> str:
    """The fingerprint of an English page's texts (title, summary, body, the values it quotes left out): a
    translation made from it keeps it (see the module)."""
    text = "\0".join(to_tokens(part) for part in (page.title, page.summary, page.body))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


# ----------------------------------------------------------------------------------------------- translations
@dataclasses.dataclass
class Translation:
    """A language's translation of the manual (see the module)."""
    code: str
    pages: dict[str, tuple[str, str, str, str]]   # key -> (fingerprint, title, summary, body)
    ui: dict[str, str]
    figures: dict[str, str]
    tips: dict[str, str]


def _package(code: str):
    """The package of a language (imported by name: PyInstaller then packs it in the .exe)."""
    if code == "es":
        from .translations import es as package
    elif code == "zh_CN":
        from .translations import zh_CN as package
    else:
        return None
    return package


@lru_cache(maxsize=None)
def load(code: str) -> Translation | None:
    """The translation of the manual into ``code`` (None: English, or a language it is not written in)."""
    package = _package(code)
    if package is None:
        return None
    pages: dict[str, tuple[str, str, str, str]] = {}
    for name in MODULES:
        module = importlib.import_module(f"{package.__name__}.{name}")
        pages.update(getattr(module, "PAGES", {}))
    return Translation(code, pages, dict(getattr(package, "UI", {})), dict(getattr(package, "FIGURES", {})),
                       dict(getattr(package, "TIPS", {})))


def manual_language() -> str:
    """The language the manual is shown in: the program's (File ▸ Settings ▸ Language) if the manual is written in
    it, else English ("en")."""
    code = language.current()
    return code if code in LANGUAGES else language.DEFAULT


def translated_page(page: Page, translation: Translation | None) -> Page:
    """``page`` in the translation's language (its structure kept: key, menu items, links, code, sub-pages); as it is
    when there is no translation, or when its English changed since it was translated (see the module)."""
    entry = translation.pages.get(page.key) if translation is not None else None
    if entry is None or entry[0] != fingerprint(page):
        return page
    _fingerprint, title, summary, body = entry
    return dataclasses.replace(page, title=from_tokens(title), summary=from_tokens(summary), body=from_tokens(body))


def localized(chapters: list[Page], code: str | None = None) -> list[Page]:
    """The chapters (and all their pages) in the language ``code`` (the manual's language by default)."""
    translation = load(code or manual_language())

    def copy(page: Page) -> Page:
        result = translated_page(page, translation)
        return dataclasses.replace(result, children=[copy(child) for child in page.children])

    return [copy(chapter) for chapter in chapters]


def outdated(code: str, chapters: list[Page]) -> list[str]:
    """The pages not translated into ``code``, or translated from an English that has changed since (their keys)."""
    translation = load(code)
    pages = translation.pages if translation is not None else {}
    return [p.key for p in walk(chapters) if p.key not in pages or pages[p.key][0] != fingerprint(p)]


class Texts:
    """The texts of the manual's window, boxes and pictures in a language (English when not translated)."""

    def __init__(self, code: str | None = None):
        self.code = code or manual_language()
        self.translation = load(self.code)

    @property
    def english(self) -> bool:
        return self.translation is None

    def ui(self, text: str, **fields) -> str:
        """A text of the window (``fields``: its placeholders, ``{count}``)."""
        found = self.translation.ui.get(text) if self.translation is not None else None
        return (found or text).format(**fields) if fields else (found or text)

    def figures(self) -> dict[str, str]:
        return self.translation.figures if self.translation is not None else {}

    def tip(self, text: str) -> str:
        """What a menu item or a button does (its status tip), in the language when translated."""
        if not text or self.translation is None:
            return text
        return self.translation.tips.get(text, text)

    def menu_path(self, path: str) -> str:
        """A menu path ("Process ▸ Plane ▸ Global plane") as the program's menus show it in the manual's language:
        each name looked up in the program's own translation (:mod:`yispm.gui.language`), as it is when not found."""
        if self.translation is None:
            return path
        texts = language.table(self.code) if self.code != language.current() else None
        return " ▸ ".join(_menu_name(part, texts, self.code) for part in path.split(" ▸ "))


def _menu_name(name: str, texts: dict | None, code: str) -> str:
    stripped = name.strip()
    found = language.translate(stripped, mnemonics=False, code=code, texts=texts) if stripped else None
    return found or name
