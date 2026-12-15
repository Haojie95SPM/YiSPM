# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of build_exe.py: the estimate of its progress window (steps, time left, timings kept), the window with a
stand-in for PyInstaller (a small program writing its step messages), and what each system builds (Windows: YiSPM.exe;
macOS: YiSPM.app and its disk image)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtWidgets  # noqa: E402

import build_exe  # noqa: E402
import yispm  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def fake_pyinstaller(code: int = 0, pause: float = 0.05, steps: int | None = None) -> list[str]:
    """A program writing PyInstaller's step messages (the first ``steps`` of them), ``pause`` seconds apart, then
    "Build complete!" (exit code 0) or nothing more (another code)."""
    lines = [" ".join(words) + " something" for words, _label, _share in build_exe.STEPS][:steps]
    script = "\n".join(["import sys, time"]
                       + [f"print({line!r}, flush=True); time.sleep({pause})" for line in lines]
                       + ([f"print({build_exe.DONE + ' The results are available'!r})"] if code == 0 else [])
                       + [f"sys.exit({code})"])
    return [sys.executable, "-c", script]


def run_window(arguments: list[str] | None, during=None, timeout: float = 30.0):
    """build_in_window with ``arguments`` (None: build_exe.commands()): its window closed once the build ended; (exit
    code, the window).
    ``during(window)``: called once while it runs."""
    seen = {}

    def watch():
        windows = [w for w in QtWidgets.QApplication.topLevelWidgets() if hasattr(w, "progress") and w.isVisible()]
        if windows:
            window = windows[0]
            seen["window"] = window
            if during is not None and "during" not in seen:
                seen["during"] = True
                during(window)
            if window.exit_code is not None:
                seen["text"] = (window.label_step.text(), window.label_time.text(), window.bar.value())
                window.close()
                return
        if time.perf_counter() - started < timeout:
            QtCore.QTimer.singleShot(50, watch)

    started = time.perf_counter()
    QtCore.QTimer.singleShot(50, watch)
    code = build_exe.build_in_window(arguments)
    return code, seen


class EstimateTests(unittest.TestCase):
    def test_steps_found_in_the_messages(self):
        # (messages of PyInstaller 6.22, as a build of YiSPM writes them on Windows)
        windows = build_exe.WINDOWS_STEPS
        steps = [build_exe.step_of(line, windows) for line in (
            "393 INFO: PyInstaller: 6.22.3, contrib hooks: 2026.9",
            "2584 INFO: Initializing module dependency graph...",
            "2857 INFO: Analyzing modules for base_library.zip ...",
            r"12066 INFO: Analyzing C:\Users\me\YiSPM\main.py",
            "126319 INFO: Analyzing hidden import 'yispm.gui.manual.translations.es.adv_fitting'",
            "126397 INFO: Processing module hooks (post-graph stage)...",
            "136307 INFO: Looking for dynamic libraries",
            r"146527 INFO: Building PYZ (ZlibArchive) C:\Temp\YiSPM-build\YiSPM\PYZ-00.pyz",
            "148052 INFO: Building PKG because PKG-00.toc is non existent",
            "159514 INFO: Building EXE from EXE-00.toc",
            "160941 INFO: Build complete! The results are available in: C:\\YiSPM")]
        self.assertEqual(steps, [0, 1, None, 2, None, 3, 4, 5, 6, 7, None])
        self.assertIsNone(build_exe.step_of("INFO: Processing standard module hook 'hook-numpy.py'", windows))
        for steps in (build_exe.WINDOWS_STEPS, build_exe.MAC_STEPS):
            self.assertAlmostEqual(sum(share for _words, _label, share in steps), 1.0)
        self.assertIs(build_exe.STEPS, build_exe.MAC_STEPS if sys.platform == "darwin" else build_exe.WINDOWS_STEPS)
        self.assertEqual(build_exe.duration(65), "1:05")
        self.assertEqual(build_exe.duration(3723), "1:02:03")

    def test_steps_of_a_mac_build(self):
        # (PyInstaller's messages on macOS: the program's folder and the application after the EXE; then the disk
        # image, made by build_exe.py itself)
        mac = build_exe.MAC_STEPS
        steps = [build_exe.step_of(line, mac) for line in (
            "390 INFO: PyInstaller: 6.22.3, contrib hooks: 2026.9",
            "2500 INFO: Initializing module dependency graph...",
            "12000 INFO: Analyzing /Users/me/YiSPM/main.py",
            "126000 INFO: Processing module hooks (post-graph stage)...",
            "136000 INFO: Looking for dynamic libraries",
            "146000 INFO: Building PYZ (ZlibArchive) /private/var/folders/x/YiSPM-build/YiSPM/PYZ-00.pyz",
            "148000 INFO: Building PKG (CArchive) YiSPM.pkg",
            "149000 INFO: Building EXE from EXE-00.toc",
            "150000 INFO: Building COLLECT COLLECT-00.toc",
            "170000 INFO: Building BUNDLE BUNDLE-00.toc",
            "180000 INFO: Build complete! The results are available in: /Users/me/YiSPM/dist",
            "INFO: Making the disk image YiSPM-1.1-macOS-arm64.dmg")]
        self.assertEqual(steps, list(range(10)) + [None, 10])
        progress = build_exe.Progress(None, None, steps=mac)
        self.assertEqual(len(progress.shares), len(mac))
        self.assertAlmostEqual(sum(progress.timings(10.0)["shares"]), 1.0)

    def test_bar_and_time_left(self):
        progress = build_exe.Progress([1, 1, 2, 2, 1, 1, 1, 1], 100.0,  # (shares normalised: 1/10 ... 2/10)
                                      steps=build_exe.WINDOWS_STEPS)
        self.assertEqual(progress.fraction(0.0), 0.0)
        self.assertAlmostEqual(progress.remaining(0.0), 100.0)
        self.assertTrue(progress.reached(0, 0.0))
        self.assertAlmostEqual(progress.fraction(5.0), 0.05)                 # halfway through the first step
        self.assertAlmostEqual(progress.fraction(50.0), 0.1 * 0.97)          # never past a step before its end
        self.assertTrue(progress.reached(2, 40.0))                           # (step 1 not seen: skipped)
        self.assertFalse(progress.reached(1, 41.0))                          # (an earlier step: ignored)
        self.assertEqual(progress.step, 2)
        # 20 % done after 40 s instead of 20 s: twice as slow, so the time left doubles
        self.assertAlmostEqual(progress.speed(40.0), 2.0)
        self.assertAlmostEqual(progress.fraction(60.0), 0.2 + 0.2 * 20 / 40)
        self.assertAlmostEqual(progress.remaining(60.0), (40 - 20) + 0.6 * 100 * 2)
        fractions = [progress.fraction(t) for t in range(40, 200, 5)]
        self.assertEqual(fractions, sorted(fractions))                       # the bar never goes back

    def test_timings_kept_for_the_next_build(self):
        progress = build_exe.Progress(None, None, steps=build_exe.WINDOWS_STEPS)
        for index, when in ((0, 1.0), (2, 11.0), (5, 51.0), (7, 91.0)):
            progress.reached(index, when)
        timings = progress.timings(101.0)
        shares = timings["shares"]
        self.assertAlmostEqual(sum(shares), 1.0)
        self.assertAlmostEqual(shares[0], 11.0 / 101)                        # with the second before it
        self.assertEqual((shares[1], shares[3], shares[4], shares[6]), (0.0, 0.0, 0.0, 0.0))
        self.assertAlmostEqual(shares[7], 10.0 / 101)
        again = build_exe.Progress(shares, timings["total"], steps=build_exe.WINDOWS_STEPS)
        self.assertAlmostEqual(again.total, 101.0)
        self.assertAlmostEqual(again.start_of(5), 51.0 / 101)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.times = build_exe.TIMES
        build_exe.TIMES = Path(self.folder.name) / "times.json"                # (not the user's timings)

    def tearDown(self):
        build_exe.TIMES = self.times
        self.folder.cleanup()

    def test_a_build_followed_to_its_end(self):
        code, seen = run_window(fake_pyinstaller())
        self.assertEqual(code, 0)
        step, spent, bar = seen["text"]
        self.assertIn(f"{build_exe.PRODUCT} built", step)
        self.assertTrue(spent.startswith("In "))
        self.assertEqual(bar, 1000)
        window = seen["window"]
        self.assertIn("INFO: Building EXE something", window.details.toPlainText())
        self.assertTrue(window.btn_folder.isVisibleTo(window))
        kept = json.loads(build_exe.TIMES.read_text(encoding="utf-8"))         # for the next build's estimate
        self.assertAlmostEqual(sum(kept["shares"]), 1.0)
        self.assertGreater(kept["total"], 0.2)
        window.deleteLater()

    def test_a_failed_build(self):
        code, seen = run_window(fake_pyinstaller(code=3, steps=3))
        self.assertEqual(code, 3)
        self.assertIn("failed", seen["text"][0])
        self.assertTrue(seen["window"].details.isVisibleTo(seen["window"]))   # the messages shown
        self.assertFalse(build_exe.TIMES.exists())                            # no timings kept from a failure
        seen["window"].deleteLater()

    def test_the_next_command_after_pyinstaller(self):
        # (macOS: the disk image is made once PyInstaller is done — not after a failure)
        image = [sys.executable, "-c", "print('INFO: Making the disk image YiSPM-0-macOS-test.dmg', flush=True)"]
        with mock.patch.object(build_exe, "commands", lambda: [fake_pyinstaller(), image]):
            code, seen = run_window(None)
        self.assertEqual(code, 0)
        self.assertIn("INFO: Making the disk image", seen["window"].details.toPlainText())
        self.assertEqual(seen["text"][2], 1000)
        seen["window"].deleteLater()
        with mock.patch.object(build_exe, "commands", lambda: [fake_pyinstaller(code=2, steps=2), image]):
            code, seen = run_window(None)
        self.assertEqual(code, 2)
        self.assertNotIn("Making the disk image", seen["window"].details.toPlainText())
        seen["window"].deleteLater()

    def test_cancel(self):
        steps_seen = []

        def cancel_soon(window):
            def go():
                steps_seen.append(window.label_step.text())
                window.cancel()
            QtCore.QTimer.singleShot(600, go)

        started = time.perf_counter()
        code, seen = run_window(fake_pyinstaller(pause=5.0), during=cancel_soon)
        self.assertLess(time.perf_counter() - started, 4.0)                  # stopped, not waited for
        self.assertEqual(code, 1)
        self.assertIn("Step 1 of", steps_seen[0])
        self.assertEqual(seen["text"][0], "Build stopped")
        seen["window"].deleteLater()


class SystemTests(unittest.TestCase):
    """What the build makes on each system, and where."""

    def test_product_and_folder(self):
        command = build_exe.command()
        distpath = Path(command[command.index("--distpath") + 1])
        workpath = Path(command[command.index("--workpath") + 1])
        self.assertEqual(Path(command[3]), build_exe.ROOT / "YiSPM.spec")
        self.assertFalse(workpath.is_relative_to(build_exe.ROOT))           # (the work files outside the project)
        if sys.platform == "darwin":
            # (the .app in "dist": PyInstaller's folder "YiSPM" next to the package "yispm" would be the same folder)
            self.assertEqual(distpath, build_exe.ROOT / "dist")
            self.assertEqual(build_exe.product_path(), build_exe.ROOT / "dist" / "YiSPM.app")
            self.assertEqual(len(build_exe.commands()), 2)                   # (then the disk image)
            self.assertEqual(build_exe.commands()[1][-1], "--disk-image")
            self.assertNotEqual(str(distpath / "YiSPM").lower(), str(build_exe.ROOT / "yispm").lower())
        else:  # (one file: no folder "YiSPM" made next to the package)
            self.assertEqual(distpath, build_exe.ROOT)
            self.assertEqual(build_exe.product_path(), build_exe.ROOT / "YiSPM.exe")
            self.assertEqual(build_exe.commands(), [command])

    def test_disk_image_name(self):
        self.assertEqual(build_exe.program_version(), yispm.VERSION)
        self.assertEqual(build_exe.disk_image_path("1.1", "arm64").name, "YiSPM-1.1-macOS-arm64.dmg")
        self.assertEqual(build_exe.disk_image_path("2.0", "x86_64").name, "YiSPM-2.0-macOS-x86_64.dmg")
        self.assertIn(yispm.VERSION, build_exe.disk_image_path().name)
        self.assertEqual(build_exe.disk_image_path().parent, build_exe.DIST)
        if sys.platform != "darwin":
            self.assertEqual(build_exe.make_disk_image(), 1)                 # (macOS only)

    def test_size_of_a_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder) / "Program.app" / "Contents"
            app.mkdir(parents=True)
            (app / "program").write_bytes(b"x" * 3000)
            (app / "Info.plist").write_bytes(b"y" * 1000)
            try:  # (a link is counted once: an application's frameworks are full of them)
                (app / "link").symlink_to(app / "program")
            except OSError:  # (Windows without the right to make links)
                pass
            self.assertEqual(build_exe.size_of(app.parent), 4000)
            self.assertEqual(build_exe.size_of(app / "program"), 3000)

    def test_other_systems_told_to_run_from_source(self):
        with mock.patch.object(build_exe, "WINDOWS", False), mock.patch.object(build_exe, "MAC", False):
            with mock.patch("builtins.print") as printed:
                self.assertEqual(build_exe.main(["--console"]), 1)
        self.assertIn("python main.py", printed.call_args[0][0])

    def test_recipe(self):
        recipe = (build_exe.ROOT / "YiSPM.spec").read_text(encoding="utf-8")
        for needed in ("BUNDLE(", "COLLECT(", "YISPM_CODESIGN_IDENTITY", "entitlements.plist", "YiSPM.icns",
                       "YiSPM-Logo.ico", "version_info()"):
            self.assertIn(needed, recipe)
        packaging = build_exe.ROOT / "packaging" / "macos"
        self.assertTrue((packaging / "YiSPM.icns").is_file())
        import plistlib
        entitlements = plistlib.loads((packaging / "entitlements.plist").read_bytes())
        self.assertTrue(entitlements["com.apple.security.cs.disable-library-validation"])


if __name__ == "__main__":
    unittest.main()
