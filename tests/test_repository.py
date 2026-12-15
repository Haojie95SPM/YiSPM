# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the repository itself: what the authors share must work on Windows and on macOS (and Linux) alike.

* File names that every system accepts: none of the characters Windows refuses (``< > : " | ? *``), no name ending in a
  dot or a space, none of Windows' reserved device names (CON, NUL, COM1…), no two names that differ only by case (the
  file systems of Windows and macOS do not tell them apart), no path too long for Windows.
* Python files written in UTF-8 without a byte-order mark (an editor's other encoding would break the other system).
* Line endings stored as LF (.gitattributes), except the palettes kept byte for byte.
* The shared Claude Code settings: no path of one computer; the changelog hook started on either system.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f\\]')
RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?$", re.IGNORECASE)
LONGEST = 150  # characters of a path in the repository (Windows: 260 in all, with the folder it is cloned into)
LEFT_OUT = {".git", "__pycache__", ".pytest_cache", "Real file examples", ".venv", "venv", "env", "build", "dist",
            ".idea", ".vscode"}


def git(*arguments: str) -> str | None:
    """The output of a git command in the project, or None (no git, not a git working copy)."""
    if shutil.which("git") is None:
        return None
    try:
        result = subprocess.run(["git", "-c", "core.quotepath=off", *arguments], cwd=ROOT, capture_output=True,
                                timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.decode("utf-8", "replace") if result.returncode == 0 else None


def shared_files() -> list[str]:
    """The project's files the authors share (relative paths with /): git's (committed and new, not ignored), else
    the files of the folder but those left out."""
    listed = git("ls-files", "--cached", "--others", "--exclude-standard", "-z")
    if listed is not None:
        return sorted({name for name in listed.split("\0") if name and (ROOT / name).is_file()})
    found = []
    for path in ROOT.rglob("*"):
        parts = path.relative_to(ROOT).parts
        if path.is_file() and not any(part in LEFT_OUT for part in parts):
            found.append(path.relative_to(ROOT).as_posix())
    return sorted(found)


class FileNameTests(unittest.TestCase):
    def test_every_system_accepts_the_names(self):
        names = shared_files()
        self.assertGreater(len(names), 100)
        for name in names:
            with self.subTest(path=name):
                self.assertLessEqual(len(name), LONGEST, "too long for Windows")
                for part in name.split("/"):
                    self.assertIsNone(FORBIDDEN.search(part), "a character that Windows refuses")
                    self.assertFalse(part.endswith((".", " ")), "Windows drops a final dot or space")
                    self.assertIsNone(RESERVED.match(part), "a name that Windows keeps for a device")

    def test_no_names_differing_only_by_case(self):
        seen: dict[str, str] = {}
        for name in shared_files():
            with self.subTest(path=name):
                self.assertNotIn(name.lower(), seen, f"the same name as {seen.get(name.lower())} on Windows and macOS")
                seen[name.lower()] = name


class TextFileTests(unittest.TestCase):
    def test_python_files_in_utf8(self):
        for name in shared_files():
            if not name.endswith(".py"):
                continue
            with self.subTest(path=name):
                data = (ROOT / name).read_bytes()
                self.assertFalse(data.startswith(b"\xef\xbb\xbf"), "a byte-order mark")
                data.decode("utf-8")  # (raises for another encoding)

    def test_line_endings_stored_as_lf(self):
        listed = git("ls-files", "--eol")
        if listed is None:
            self.skipTest("not a git working copy")
        for line in listed.splitlines():
            fields = line.split(None, 3)
            if len(fields) == 4 and fields[0] == "i/crlf":
                with self.subTest(path=fields[3]):
                    self.assertIn("-text", fields[2], "stored with CRLF: commit it again (git add --renormalize)")


class ClaudeSettingsTests(unittest.TestCase):
    def test_shared_settings_work_on_every_computer(self):
        settings = ROOT / ".claude" / "settings.json"
        if not settings.is_file():
            self.skipTest("no shared Claude Code settings")
        text = settings.read_text(encoding="utf-8")
        values = json.loads(text)
        self.assertNotRegex(text, r"[A-Za-z]:\\\\|[A-Za-z]:/|/Users/|/home/", "a path of one computer")
        commands = [hook["command"] for group in values.get("hooks", {}).get("Stop", [])
                    for hook in group.get("hooks", [])]
        self.assertTrue(commands)
        for command in commands:
            with self.subTest(command=command):
                self.assertIn("$CLAUDE_PROJECT_DIR/.claude/hooks/changelog_check.py", command)
                self.assertIn("py -3", command)    # (Windows: the Python launcher)
                self.assertIn("python3", command)  # (macOS, Linux)
        self.assertTrue((ROOT / ".claude" / "hooks" / "changelog_check.py").is_file())

    def test_changelog_has_its_unreleased_section(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("\n## Unreleased\n", text.replace("\r\n", "\n"))


class TestRunTests(unittest.TestCase):
    """What conftest.py gives every run: the drags of the tests delivered whole, and on GitHub the failures as
    annotations of the run."""

    def test_every_mouse_move_delivered(self):
        import pyqtgraph

        self.assertLessEqual(pyqtgraph.getConfigOption("mouseRateLimit"), 0)

    def test_failure_as_a_github_annotation(self):
        from types import SimpleNamespace

        from tests.conftest import MAX_ANNOTATION, annotation

        report = SimpleNamespace(location=(str(Path("tests") / "test_x.py"), 41, "Case.test_y"), when="call",
                                 nodeid="tests/test_x.py::Case::test_y",
                                 longreprtext="x" * MAX_ANNOTATION + "\n> assert a == b, 'one, two: 50%'\r\nE  failed")
        command = annotation(report)
        self.assertNotIn("\n", command)                                   # one line
        head, message = command.split("::", 2)[1:]
        self.assertEqual(head, "error file=tests/test_x.py,line=42,"
                               "title=tests/test_x.py%3A%3ACase%3A%3Atest_y (call)")
        self.assertTrue(message.endswith("one, two: 50%25'%0D%0AE  failed"))  # (the end of the traceback kept)
        self.assertNotIn("xxxxx" * (MAX_ANNOTATION // 5), message)


if __name__ == "__main__":
    unittest.main()
