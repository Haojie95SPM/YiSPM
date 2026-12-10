# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The welcome window (user's wish): each time the program starts, the main window opens with its workspace empty and
this window in its middle — the program, the software that inspired it, how to cite both, where the source code
and updates are, and that suggestions, questions and bug reports are welcome (:mod:`.feedback`).  **I accept** opens the program as usual (a data browser, the background work of the Preview Cache);
**I decline** (or closing the window) closes the program.

The citation is a request, not a condition of the licence: the GNU GPL lets anyone run the program, so the window asks
the user to acknowledge it rather than to accept terms.
"""

from __future__ import annotations

import html

from PySide6 import QtCore, QtGui, QtWidgets

from .. import (APP_NAME, APP_TAGLINE, AUTHOR, AUTHOR_EMAIL, CITATION, DOI, DOI_URL, LICENSE_NAME, REPOSITORY_URL,
                WSXM_CITATION, WSXM_DOI, WSXM_URL, YEAR, __version__)
from . import feedback, language, window_icon

ACCEPT_TEXT = "I accept"
DECLINE_TEXT = "I decline"
LOGO_SIZE = 96


def _link(url: str, text: str | None = None) -> str:
    return f"<a href='{html.escape(url, quote=True)}'>{html.escape(text or url)}</a>"


def _sentence(text: str, **fields) -> str:
    """``text`` in the language in use (File ▸ Settings ▸ Language), HTML-escaped, its placeholders filled with
    ``fields`` (rich text, as given)."""
    escaped = {key: f"\0{key}\0" for key in fields}
    text = html.escape(language.tr(text).format(**escaped))
    for key, value in fields.items():
        text = text.replace(f"\0{key}\0", value)
    return text


def welcome_html() -> str:
    """The text of the window (rich text), in the language in use — the citations, the DOIs and the links as they
    are."""
    citation = html.escape(CITATION).replace(html.escape(DOI), _link(DOI_URL, DOI))
    code = language.current()
    full_width = code.startswith(language.FULL_WIDTH_COLON)
    stop = "。" if full_width else "।" if code == "hi" else "."
    colon = "：" if full_width else ":"
    accept, decline = language.tr(ACCEPT_TEXT), language.tr(DECLINE_TEXT)
    return (
        "<p>" + _sentence("Welcome to {app}, a software package for the analysis and processing of scanning probe "
                          "microscopy (SPM) data, inspired by the world-renowned WSxM software ({link}).",
                          app=f"<b>{APP_NAME}</b>", link=_link(WSXM_URL)) + "</p>"
        f"<p><b>{html.escape(language.tr('Citation'))}{stop}</b> "
        + _sentence("If {app} contributes to your published research, please cite the software", app=APP_NAME)
        + f"{colon}</p>"
        # (the citations in English, left to right in every language — Arabic too)
        f"<p dir='ltr' style='margin-left:24px'><i>{citation}</i></p>"
        f"<p>{_sentence('Please also cite the WSxM software')}{colon}</p>"
        f"<p dir='ltr' style='margin-left:24px'><i>{html.escape(WSXM_CITATION)}</i>, DOI: "
        f"{_link('https://doi.org/' + WSXM_DOI, WSXM_DOI)}.</p>"
        f"<p><b>{html.escape(language.tr('Source code and updates'))}{stop}</b> "
        + _sentence("The active GitHub repository of {app}", app=APP_NAME) + f"{colon} {_link(REPOSITORY_URL)}</p>"
        # (user's wish: suggestions, questions and bug reports invited — Help ▸ Feedback and Bug Reports)
        f"<p><b>{html.escape(language.tr('Feedback'))}{stop}</b> "
        + _sentence(feedback.WELCOME, email=_link(f"mailto:{AUTHOR_EMAIL}", AUTHOR_EMAIL),
                    menu=html.escape(feedback.menu_path())) + "</p>"
        "<p><small>"
        + _sentence("{app} is free and open-source software by {author} ({year}), licensed under the {licence} and "
                    "provided without any warranty.", app=APP_NAME, author=html.escape(AUTHOR), year=YEAR,
                    licence=html.escape(LICENSE_NAME)) + "  "
        + _sentence("Click {accept} to acknowledge this citation request and start {app}, or {decline} to close it.",
                    accept=f"<b>{html.escape(accept)}</b>", app=APP_NAME, decline=f"<b>{html.escape(decline)}</b>")
        + "</small></p>")


class WelcomeDialog(QtWidgets.QDialog):
    """The welcome window (see the module): large, in the middle of the main window; accepted only by its *I accept*
    button."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(language.tr(f"Welcome to {APP_NAME}"))
        self.setModal(True)

        logo = QtWidgets.QLabel()
        logo.setPixmap(window_icon.program_logo().pixmap(LOGO_SIZE, LOGO_SIZE))
        logo.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        title = QtWidgets.QLabel(language.tr(f"Welcome to {APP_NAME}"))
        font = QtGui.QFont(title.font())
        base = font.pointSizeF() if font.pointSizeF() > 0 else 9.0
        font.setPointSizeF(base * 2.0)
        font.setBold(True)
        title.setFont(font)
        subtitle = QtWidgets.QLabel(f"{language.tr('Version')} {__version__} — {APP_TAGLINE}")
        font = QtGui.QFont(subtitle.font())
        font.setPointSizeF(base * 1.2)
        subtitle.setFont(font)
        heading = QtWidgets.QVBoxLayout()
        heading.addWidget(title)
        heading.addWidget(subtitle)
        heading.addStretch(1)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(logo)
        top.addSpacing(12)
        top.addLayout(heading, 1)

        self.text = QtWidgets.QLabel(welcome_html())
        self.text.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        self.text.setOpenExternalLinks(True)
        self.text.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextBrowserInteraction)
        self.text.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop)
        font = QtGui.QFont(self.text.font())
        font.setPointSizeF(base * 1.15)
        self.text.setFont(font)

        self.buttons = QtWidgets.QDialogButtonBox()
        # (the buttons' texts translated as every button is: File ▸ Settings ▸ Language)
        self.btn_accept = self.buttons.addButton(ACCEPT_TEXT, QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_accept.setToolTip(f"Acknowledge the citation request and start {APP_NAME}")
        self.btn_decline = self.buttons.addButton(DECLINE_TEXT, QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        self.btn_decline.setToolTip(f"Close {APP_NAME}")
        for button in (self.btn_accept, self.btn_decline):
            button.setMinimumWidth(120)
            button.setMinimumHeight(32)
        self.btn_accept.setDefault(True)
        self.btn_accept.setFocus()
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        line = QtWidgets.QFrame()
        line.setFrameShape(QtWidgets.QFrame.Shape.HLine)
        line.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(14)
        layout.addLayout(top)
        layout.addWidget(line)
        layout.addWidget(self.text, 1)
        layout.addWidget(self.buttons)
        self._size_to_screen(parent)

    def _size_to_screen(self, parent) -> None:
        """Large (user's wish): about 60 % of the screen's width, at most 900 pixels, as tall as its text."""
        screen = (parent.screen() if parent is not None else None) or QtGui.QGuiApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else QtCore.QRect(0, 0, 1280, 800)
        width = max(min(900, int(available.width() * 0.6)), min(640, available.width() - 40))
        self.resize(width, 10)
        height = self.layout().totalHeightForWidth(width) if self.layout().hasHeightForWidth() else 0
        self.resize(width, min(max(height, self.sizeHint().height(), 480), int(available.height() * 0.9)))

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        """Escape does nothing: only the two buttons (or closing the window) decide."""
        if event.key() == QtCore.Qt.Key.Key_Escape:
            event.accept()
            return
        super().keyPressEvent(event)


def start_program(window) -> bool:
    """The program starting (:func:`.app.run`): ``window`` (the main window, shown with its workspace empty) with the
    welcome window in its middle.  *I accept*: a data browser opens and the background work starts (True); *I decline*
    or closing it: the program closes (False)."""
    dialog = WelcomeDialog(window)
    try:
        accepted = dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted
    finally:
        dialog.deleteLater()
    if accepted:
        window.open_browser()
        window.start_background_work()
        return True
    window.close()
    QtWidgets.QApplication.quit()
    return False
