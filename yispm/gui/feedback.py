# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Help ▸ Feedback and Bug Reports (user's wish): suggestions, questions and bug reports to the author, made easy.

The window says that every message is welcome and read, asks what kind of message it is (a bug report, a suggestion,
a question) and what helps most for each, and prepares the email: **Write Email** opens the user's email program with
a message addressed to the author — its subject, a short outline to fill in, the program's version and the details of
the computer (:func:`system_details`), and the error messages of the files opened last when there were some
(:meth:`.MainWindow._report`).  Where no email program opens (web mail), **Copy Message** puts the same message on the
clipboard.  Bug reports and suggestions can also go to the repository's public Issues page.

The same invitation is in Help ▸ About, the welcome window, the message of files that could not be opened and the user
manual (Reference ▸ Suggestions, questions and bug reports).
"""

from __future__ import annotations

import html
import platform
import sys
from importlib import metadata
from urllib.parse import quote

from PySide6 import QtCore, QtGui, QtWidgets

from .. import APP_NAME, AUTHOR_EMAIL, REPOSITORY_URL, __version__
from . import language, portable

TITLE = "Feedback and Bug Reports"
ISSUES_URL = REPOSITORY_URL.rstrip("/") + "/issues"
BUG, SUGGESTION, QUESTION = "bug", "suggestion", "question"
# kind -> (its choice in the window, what helps most, the subject's word, the outline of the email)
KINDS: dict[str, tuple[str, str, str, str]] = {
    BUG: ("A bug report",
          "Please describe what you did, what you expected and what happened instead. A data file that shows the "
          "problem, or a screenshot, helps most.",
          "bug report",
          "What I did:\n\n\nWhat I expected:\n\n\nWhat happened instead:\n\n\n"
          "(If you can, please attach a data file that shows the problem, or a screenshot.)\n"),
    SUGGESTION: ("A suggestion",
                 "Describe the feature or improvement you would like and how it would help your work. An example (a "
                 "figure, a file or an article) helps.",
                 "suggestion",
                 "My suggestion:\n\n\nHow it would help my work:\n\n\n"),
    QUESTION: ("A question",
               "Ask anything about using the program, its tools or the methods behind them.",
               "question",
               "My question:\n\n\n"),
}
INTRO = ("Suggestions, questions and bug reports are very welcome. Every message is read by the author, and each one "
         "helps to make the software better for everyone.")
HEADING = "Help make {app} better"
NOTE = ("Your email program opens with the message ready: add your text, attach a file or a screenshot if you can, "
        "and send it.")
PUBLIC = "Bug reports and suggestions can also be posted publicly on GitHub: {link}"
NO_EMAIL = "No email program opened. The message has been copied: paste it into a new email to {email}."
WELCOME = "Suggestions, questions and bug reports are very welcome: write to {email}, or use {menu}."
LOAD_ERRORS = "A file that should open, or a result that looks wrong? Please tell the author: {menu}."
# Characters of error messages in the email: a mail link stays under the ~2000 characters some email programs take
# (Write Email); Copy Message has no such limit
MAX_ERRORS = 400
COPY_ERRORS = 20000
LIBRARIES = ("PySide6", "numpy", "scipy", "pyqtgraph", "matplotlib", "h5py")


def menu_path() -> str:
    """Help ▸ Feedback and Bug Reports, as the menus show it in the language in use."""
    return f"{language.tr('Help')} ▸ {language.tr(TITLE)}"


def system_details() -> str:
    """The program's version and the computer's details that help to reproduce a problem (nothing personal: no
    names, no folders, no files)."""
    versions = []
    for name in LIBRARIES:
        try:
            versions.append(f"{name} {metadata.version(name)}")
        except metadata.PackageNotFoundError:
            continue
    if not getattr(sys, "frozen", False):
        build = "from its source code"
    elif portable.MAC:
        build = f"as the macOS application ({APP_NAME}.app)"
    else:
        build = "as the Windows program (.exe)"
    return "\n".join([
        f"{APP_NAME} {__version__}, run {build}",
        f"System: {platform.platform()} ({platform.machine() or '?'})",
        f"Python {platform.python_version()}, Qt {QtCore.qVersion()}",
        "Libraries: " + ", ".join(versions),
        f"Language of the windows: {language.language_name(language.current())}",
    ])


def compose(kind: str, details: bool = True, errors: str = "", limit: int = MAX_ERRORS) -> tuple[str, str]:
    """(subject, body) of the email of ``kind`` (:data:`KINDS`), with the system details and ``errors`` (the error
    messages of the files opened last, at most ``limit`` characters) when given."""
    _choice, _hint, word, outline = KINDS[kind]
    parts = ["Hello,\n", outline]
    if errors:
        cut = errors if len(errors) <= limit else errors[:limit] + "\n[…]"
        parts.append(f"Error messages of the files opened last:\n{cut}\n")
    if details:
        parts.append(f"About my computer:\n{system_details()}\n")
    return f"{APP_NAME} {__version__}: {word}", "\n".join(parts)


def mail_url(subject: str, body: str, address: str = AUTHOR_EMAIL) -> QtCore.QUrl:
    """The ``mailto:`` address of an email to ``address`` with ``subject`` and ``body`` (line breaks as email
    programs expect them)."""
    body = body.replace("\r\n", "\n").replace("\n", "\r\n")
    return QtCore.QUrl(f"mailto:{address}?subject={quote(subject, safe='')}&body={quote(body, safe='')}")


def about_html() -> str:
    """The paragraph of Help ▸ About (English, as the rest of that window)."""
    subject = quote(f"{APP_NAME} {__version__}", safe="")
    return (f"<b>Suggestions and bug reports.</b> Suggestions, questions and bug reports are very welcome and help to "
            f"make the software even better: please send them to "
            f"<a href='mailto:{AUTHOR_EMAIL}?subject={subject}'>{AUTHOR_EMAIL}</a> — every message is read. "
            f"Help ▸ {TITLE} prepares the email for you, with the version and the details of your computer.")


class FeedbackDialog(QtWidgets.QDialog):
    """Help ▸ Feedback and Bug Reports (see the module).  ``errors``: the error messages of the files opened last
    (offered in the email of a bug report)."""

    def __init__(self, parent=None, errors: str = ""):
        super().__init__(parent)
        self.setWindowTitle(language.tr(TITLE))
        self.errors = errors

        heading = QtWidgets.QLabel(language.tr(HEADING).format(app=APP_NAME))
        font = QtGui.QFont(heading.font())
        base = font.pointSizeF() if font.pointSizeF() > 0 else 9.0
        font.setPointSizeF(base * 1.5)
        font.setBold(True)
        heading.setFont(font)
        intro = QtWidgets.QLabel(language.tr(INTRO))
        intro.setWordWrap(True)

        kinds = QtWidgets.QGroupBox("What would you like to send?")
        row = QtWidgets.QHBoxLayout(kinds)
        self.kind_buttons: dict[str, QtWidgets.QRadioButton] = {}
        for kind, (choice, _hint, _word, _outline) in KINDS.items():
            button = QtWidgets.QRadioButton(choice)
            button.toggled.connect(lambda on, k=kind: on and self._kind_chosen(k))
            row.addWidget(button)
            self.kind_buttons[kind] = button
        row.addStretch(1)
        self.hint = QtWidgets.QLabel()
        self.hint.setWordWrap(True)

        self.chk_errors = QtWidgets.QCheckBox("Include the error messages of the files opened last")
        self.chk_errors.setChecked(bool(errors))
        self.chk_errors.setVisible(bool(errors))
        self.chk_errors.setToolTip(errors[:MAX_ERRORS])
        self.chk_details = QtWidgets.QCheckBox("Include the version and system details")
        self.chk_details.setChecked(True)
        self.chk_details.toggled.connect(lambda on: self.details.setEnabled(on))
        self.details = QtWidgets.QPlainTextEdit(system_details())
        self.details.setReadOnly(True)
        self.details.setFixedHeight(self.details.fontMetrics().lineSpacing() * 6 + 12)

        label = language.translate("Email:", mnemonics=False) or "Email:"  # (each language's colon: "：", " :")
        address = QtWidgets.QLabel(f"<b>{html.escape(label)}</b> <a href='mailto:{AUTHOR_EMAIL}'>{AUTHOR_EMAIL}</a>")
        address.setOpenExternalLinks(True)
        address.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextBrowserInteraction)
        public = QtWidgets.QLabel(html.escape(language.tr(PUBLIC)).replace(
            "{link}", f"<a href='{ISSUES_URL}'>{ISSUES_URL}</a>"))
        public.setWordWrap(True)
        public.setOpenExternalLinks(True)
        public.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextBrowserInteraction)
        note = QtWidgets.QLabel(language.tr(NOTE))
        note.setWordWrap(True)
        self.status = QtWidgets.QLabel()

        self.buttons = QtWidgets.QDialogButtonBox()
        self.btn_write = self.buttons.addButton("Write Email", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_write.setToolTip("Open your email program with the message ready, addressed to the author")
        self.btn_copy = self.buttons.addButton("Copy Message", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_copy.setToolTip("Copy the address, the subject and the message, to paste them into any email (e.g. "
                                 "a web mail)")
        self.buttons.addButton(QtWidgets.QDialogButtonBox.StandardButton.Close)
        self.btn_write.setDefault(True)
        self.btn_write.clicked.connect(self.write_email)
        self.btn_copy.clicked.connect(self.copy_message)
        self.buttons.rejected.connect(self.reject)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 14)
        layout.setSpacing(10)
        for widget in (heading, intro, kinds, self.hint, self.chk_errors, self.chk_details, self.details, address,
                       public, note, self.status, self.buttons):
            layout.addWidget(widget)
        self.kind_buttons[BUG if errors else SUGGESTION].setChecked(True)
        self.resize(640, self.sizeHint().height())

    # ------------------------------------------------------------------ the message
    def kind(self) -> str:
        return next(kind for kind, button in self.kind_buttons.items() if button.isChecked())

    def _kind_chosen(self, kind: str) -> None:
        self.hint.setText(language.tr(KINDS[kind][1]))
        self.chk_errors.setEnabled(kind == BUG)

    def message(self, limit: int = MAX_ERRORS) -> tuple[str, str]:
        """(subject, body) of the email as chosen in the window (``limit``: characters of the error messages)."""
        errors = self.errors if self.chk_errors.isChecked() and self.chk_errors.isEnabled() else ""
        return compose(self.kind(), self.chk_details.isChecked(), errors, limit)

    def write_email(self) -> bool:
        """Write Email: the user's email program opened with the message; where none opens, the message copied (and
        said so)."""
        subject, body = self.message()
        if QtGui.QDesktopServices.openUrl(mail_url(subject, body)):
            self.status.setText("")
            return True
        self.copy_message()
        QtWidgets.QMessageBox.information(self, language.tr(TITLE),
                                          language.tr(NO_EMAIL).format(email=AUTHOR_EMAIL))
        return False

    def copy_message(self) -> None:
        """Copy Message: the address, the subject and the message on the clipboard (as text; the error messages
        whole)."""
        subject, body = self.message(COPY_ERRORS)
        QtGui.QGuiApplication.clipboard().setText(f"To: {AUTHOR_EMAIL}\nSubject: {subject}\n\n{body}")
        self.status.setText(language.tr("Copied to the clipboard"))


def show_feedback(parent=None, errors: str = "") -> FeedbackDialog:
    """Help ▸ Feedback and Bug Reports: the window (non-blocking: it closes itself)."""
    dialog = FeedbackDialog(parent, errors)
    dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.show()
    return dialog
