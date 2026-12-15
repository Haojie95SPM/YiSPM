# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Help ▸ Feedback and Bug Reports (:mod:`yispm.gui.feedback`) and of its invitations in the program: the
email prepared (address, subject, outline, version and system details, the error messages of the files opened last),
the window, and the invitation in Help ▸ About, the welcome window and the message of files that could not be opened."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, unquote

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm import APP_NAME, AUTHOR_EMAIL, __version__  # noqa: E402
from yispm.gui import feedback, language, welcome  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.manual.window import menu_actions  # noqa: E402


def fields(url: QtCore.QUrl) -> tuple[str, dict[str, str]]:
    """(the address, {subject, body}) of a mailto: address."""
    text = url.toString(QtCore.QUrl.ComponentFormattingOption.FullyEncoded)
    address, _, query = text.removeprefix("mailto:").partition("?")
    return unquote(address), {key: values[0] for key, values in parse_qs(query).items()}


class MessageTests(unittest.TestCase):
    def test_bug_report(self):
        subject, body = feedback.compose(feedback.BUG, details=True, errors="scan.sxm: damaged")
        self.assertEqual(subject, f"{APP_NAME} {__version__}: bug report")
        for part in ("What I did:", "What happened instead:", "scan.sxm: damaged", f"{APP_NAME} {__version__}",
                     "Python", "numpy"):
            self.assertIn(part, body)

    def test_nothing_personal_and_errors_cut(self):
        _subject, body = feedback.compose(feedback.QUESTION, details=False, errors="x" * 10_000)
        self.assertNotIn("About my computer", body)
        self.assertLess(len(body), feedback.MAX_ERRORS + 200)  # (a mail link stays short enough for every system)
        self.assertNotIn(os.path.expanduser("~"), feedback.system_details())  # (no folders, no user name)

    def test_mail_link_short_enough(self):
        """Some email programs take mail links of about 2000 characters at most: the errors are cut for it (Copy
        Message keeps them whole)."""
        errors = "scan_0042.sxm: The file seems damaged or incomplete (error: unpack_from requires…)\n" * 100
        subject, body = feedback.compose(feedback.BUG, details=True, errors=errors)
        link = feedback.mail_url(subject, body).toString(QtCore.QUrl.ComponentFormattingOption.FullyEncoded)
        self.assertLess(len(link), 2000)
        self.assertIn(errors, feedback.compose(feedback.BUG, errors=errors, limit=feedback.COPY_ERRORS)[1])

    def test_mail_address(self):
        subject, body = feedback.compose(feedback.SUGGESTION)
        address, query = fields(feedback.mail_url(subject, body))
        self.assertEqual(address, AUTHOR_EMAIL)
        self.assertEqual(query["subject"], subject)
        self.assertEqual(query["body"], body.replace("\n", "\r\n"))  # (line breaks as email programs expect)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow(open_browser=False)
        self.addCleanup(self.main.deleteLater)
        self.addCleanup(self.main.close)

    def test_in_the_help_menu(self):
        paths = dict(menu_actions(self.main.menuBar()))
        self.assertIs(paths["Help ▸ Feedback and Bug Reports"], self.main.act_feedback)

    def test_window_and_email(self):
        dialog = self.main.show_feedback()
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.kind(), feedback.SUGGESTION)  # (no files failed: a suggestion first)
        self.assertFalse(dialog.chk_errors.isVisible())
        dialog.kind_buttons[feedback.BUG].setChecked(True)
        with mock.patch.object(QtGui.QDesktopServices, "openUrl", return_value=True) as open_url:
            self.assertTrue(dialog.write_email())
        address, query = fields(open_url.call_args.args[0])
        self.assertEqual(address, AUTHOR_EMAIL)
        self.assertTrue(query["subject"].endswith("bug report"))
        self.assertIn("What I did:", query["body"])

    def test_no_email_program_copies_the_message(self):
        dialog = feedback.FeedbackDialog(self.main)
        self.addCleanup(dialog.close)
        clipboard = mock.Mock()
        with mock.patch.object(QtGui.QDesktopServices, "openUrl", return_value=False), \
                mock.patch.object(QtGui.QGuiApplication, "clipboard", return_value=clipboard), \
                mock.patch.object(QtWidgets.QMessageBox, "information") as told:
            self.assertFalse(dialog.write_email())
        self.assertTrue(clipboard.setText.call_args.args[0].startswith(f"To: {AUTHOR_EMAIL}\nSubject: "))
        self.assertIn(AUTHOR_EMAIL, told.call_args.args[2])

    def test_files_that_failed_offered_in_a_bug_report(self):
        with mock.patch.object(QtWidgets.QMessageBox, "warning") as warning:
            self.main._report(2, ["scan.sxm: The file seems damaged"])
        self.assertIn("Feedback and Bug Reports", warning.call_args.args[2])  # (the invitation in the message)
        dialog = self.main.show_feedback()
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.kind(), feedback.BUG)
        self.assertTrue(dialog.chk_errors.isChecked())
        self.assertIn("scan.sxm: The file seems damaged", dialog.message()[1])

    def test_about_invites_feedback(self):
        shown = []

        def show(box):
            shown.append(box.text())
            return 0
        with mock.patch.object(QtWidgets.QMessageBox, "exec", show):
            self.main.show_about()
        self.assertIn(f"mailto:{AUTHOR_EMAIL}", shown[0])
        self.assertIn("Suggestions and bug reports", shown[0])

    def test_welcome_window_invites_feedback(self):
        text = welcome.welcome_html()
        self.assertIn(f"mailto:{AUTHOR_EMAIL}", text)
        self.assertIn("Help ▸ Feedback and Bug Reports", text)
        language.set_language("es")
        try:
            self.assertIn("Ayuda ▸ Comentarios e informes de errores", welcome.welcome_html())
        finally:
            language.set_language("en")


class TranslationTests(unittest.TestCase):
    def test_every_language_has_the_texts(self):
        keys = [feedback.TITLE, feedback.HEADING, feedback.INTRO, feedback.PUBLIC, feedback.NOTE, feedback.NO_EMAIL,
                feedback.WELCOME, feedback.LOAD_ERRORS, "Write Email", "Copy Message", "Feedback",
                *(choice for choice, _hint, _word, _outline in feedback.KINDS.values()),
                *(hint for _choice, hint, _word, _outline in feedback.KINDS.values())]
        for code, _name in language.LANGUAGES[1:]:
            table = language.table(code)
            with self.subTest(language=code):
                self.assertEqual([key for key in keys if key not in table], [])


if __name__ == "__main__":
    unittest.main()
