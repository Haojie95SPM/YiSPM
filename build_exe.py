# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the program for the system this script runs on (PyInstaller, recipe: YiSPM.spec — PyInstaller builds for its
own system only):

* **Windows**: a single file, YiSPM.exe, next to this script.
* **macOS** (user's wish: a Mac version too): the application YiSPM.app in the ``dist`` folder, then its disk image
  ``dist/YiSPM-<version>-macOS-<arm64|x86_64>.dmg`` — what users download: the application and a link to the
  Applications folder, to drag the one onto the other.  Built for the processor of the Python running it (arm64:
  Apple silicon; x86_64: Intel).

    python build_exe.py             a small window shows how the build goes (user's wish)
    python build_exe.py --console   no window: PyInstaller's messages in the console only
    python build_exe.py --disk-image   (macOS) only the disk image, of the YiSPM.app already built

Needs the packages of requirements.txt and PyInstaller (``python -m pip install pyinstaller``; on macOS Pillow too, for
the icon).  The work files go to the computer's temporary folder, not to this folder (which may be synchronised); a
YiSPM.exe or YiSPM.app already built is replaced.  YiSPM.exe unpacks itself at each start (a few seconds); the colour
maps it saves go to the "palettes" folder next to it when there is one, else to the user's application data — those of
YiSPM.app always to the user's application data (``yispm.gui.palettes.program_palette_folder``).  On macOS, set
``YISPM_CODESIGN_IDENTITY`` to a "Developer ID Application" identity of the keychain to sign the application and the
disk image with it (else they are signed ad hoc: users then allow the application once, in System Settings ▸ Privacy &
Security); notarizing is done afterwards (``xcrun notarytool``: docs/DEVELOPER_GUIDE.md, and GitHub's workflow
``.github/workflows/build-macos.yml``, which builds both Mac versions for each release).

The window (user's wish: how long the build takes and how long is left): PyInstaller runs as a program of its own,
its messages read as they come (and written to the console too, as without the window).  Some of them mark the steps of
a build (:data:`STEPS`: the analysis of the program's modules, the archives of its code and files, the .exe or the
.app — and on macOS the disk image, made by this script run again with ``--disk-image``); each step is expected to
take the share of the build's time it took the last time (the times of each build kept in :data:`TIMES`; the first
time, those of :data:`STEPS`), and the bar moves through it at that pace.  The time left: the last build's, for what
is left of it, times how much slower (or quicker) this one has gone so far.  *Cancel* stops PyInstaller (and the
programs it started).
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "YiSPM"
WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
WORK = Path(tempfile.gettempdir()) / f"{NAME}-build"
# Each system's timings (outside WORK: --clean empties it)
TIMES = Path(tempfile.gettempdir()) / (f"{NAME}-build-times-macos.json" if MAC else f"{NAME}-build-times.json")
# Where the build goes: Windows' YiSPM.exe next to this script; the Mac's YiSPM.app in "dist" — PyInstaller first
# gathers the application's files in a folder named "YiSPM", which next to the package "yispm" would be the same folder
# on the Mac's file system (it does not tell capitals apart), and be deleted
DIST = ROOT / "dist" if MAC else ROOT
PRODUCT = f"{NAME}.app" if MAC else f"{NAME}.exe"

# The steps of a build: (the words of the PyInstaller message that begins it — all of them in the message —, what
# the window calls it, its share of the build's time when no build was timed yet).  Windows: those of a build of YiSPM
# with PyInstaller 6.22 on a laptop (Ryzen 5 5500U), 161 s in all — the analysis of the program's modules 71 % of it.
WINDOWS_STEPS: tuple[tuple[tuple[str, ...], str, float], ...] = (
    (("INFO: PyInstaller:",), "Starting PyInstaller", 0.018),
    (("INFO: Initializing module dependency graph",), "Preparing the analysis (Python's own modules)", 0.059),
    (("INFO: Analyzing", "main.py"), "Analysing the program's modules (the longest step)", 0.709),
    (("INFO: Processing module hooks (post-graph stage)",), "Collecting the libraries' files (hooks)", 0.061),
    (("INFO: Looking for dynamic libraries",), "Collecting the DLLs", 0.063),
    (("INFO: Building PYZ",), "Packing the program's code (PYZ)", 0.010),
    (("INFO: Building PKG",), "Compressing everything into one file (PKG)", 0.071),
    (("INFO: Building EXE",), "Writing YiSPM.exe", 0.009),
)
# macOS: the same steps up to the program itself, then its folder (each library copied and signed), the application
# and the disk image (shares estimated, until the first build on a Mac is timed)
MAC_STEPS: tuple[tuple[tuple[str, ...], str, float], ...] = (
    (("INFO: PyInstaller:",), "Starting PyInstaller", 0.015),
    (("INFO: Initializing module dependency graph",), "Preparing the analysis (Python's own modules)", 0.050),
    (("INFO: Analyzing", "main.py"), "Analysing the program's modules (the longest step)", 0.550),
    (("INFO: Processing module hooks (post-graph stage)",), "Collecting the libraries' files (hooks)", 0.060),
    (("INFO: Looking for dynamic libraries",), "Collecting the dynamic libraries", 0.080),
    (("INFO: Building PYZ",), "Packing the program's code (PYZ)", 0.010),
    (("INFO: Building PKG",), "Packing the start-up scripts (PKG)", 0.005),
    (("INFO: Building EXE",), "Writing the program", 0.005),
    (("INFO: Building COLLECT",), "Gathering and signing the libraries", 0.120),
    (("INFO: Building BUNDLE",), "Making YiSPM.app", 0.050),
    (("INFO: Making the disk image",), "Making the disk image (.dmg)", 0.055),
)
STEPS = MAC_STEPS if MAC else WINDOWS_STEPS
DONE = "Build complete!"
DEFAULT_TOTAL = 200.0 if MAC else 160.0  # seconds: a build's time when none was timed yet


def command() -> list[str]:
    """PyInstaller with the recipe: the .exe here (the .app in "dist"), the work files in the temporary folder."""
    return [sys.executable, "-m", "PyInstaller", str(ROOT / f"{NAME}.spec"), "--noconfirm", "--clean",
            "--distpath", str(DIST), "--workpath", str(WORK)]


def commands() -> list[list[str]]:
    """What a build runs, one after the other: PyInstaller; on macOS then the disk image (this script again)."""
    steps = [command()]
    if MAC:
        steps.append([sys.executable, str(Path(__file__).resolve()), "--disk-image"])
    return steps


def product_path() -> Path:
    """YiSPM.exe or YiSPM.app, where the build puts it."""
    return DIST / PRODUCT


def program_version() -> str:
    """The program's version (``VERSION`` in yispm/__init__.py), read without starting the program."""
    text = (ROOT / "yispm" / "__init__.py").read_text(encoding="utf-8")
    found = re.search(r'^VERSION = "([^"]+)"', text, re.MULTILINE)
    return found.group(1) if found else "0"


def disk_image_path(version: str | None = None, machine: str | None = None) -> Path:
    """macOS: the disk image of the application, named after the program's version and the processor it runs on."""
    version = version or program_version()
    machine = machine or platform.machine() or "unknown"
    return DIST / f"{NAME}-{version}-macOS-{machine}.dmg"


def size_of(path: Path) -> int:
    """Bytes of a file, or of all the files in a folder (an application: its links not counted twice)."""
    if path.is_dir():
        return sum(p.lstat().st_size for p in path.rglob("*") if not p.is_symlink() and p.is_file())
    return path.stat().st_size


def size_text(path: Path) -> str:
    return f"{size_of(path) / 2**20:.0f} MB" if path.exists() else "?"


def duration(seconds: float) -> str:
    """"1:05", "12:30", "1:02:03"."""
    seconds = max(0, int(round(seconds)))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


# ------------------------------------------------------------------- the estimate
class Progress:
    """Where a build is and how long is left, from the steps reached (:meth:`reached`) and the time.

    ``shares``: each step's share of the build's time, ``total``: the build's time — both of the last build timed
    (else those of ``steps``, :data:`STEPS` by default, and :data:`DEFAULT_TOTAL`).  A step reached at fraction F = the
    shares before it; inside it the bar moves at the pace expected (never past 97 % of it before the next step
    comes).
    ``speed``: this build's time so far over the last one's at the same point (once 5 % of it is done: the steps before
    the long analysis), which scales the time left."""

    def __init__(self, shares: list[float] | None = None, total: float | None = None, steps=None):
        self.steps = STEPS if steps is None else steps
        defaults = [share for _marker, _label, share in self.steps]
        if shares is None or len(shares) != len(self.steps) or not sum(shares) > 0:  # (none kept, or of other steps)
            shares = defaults
        self.shares = [share / sum(shares) for share in shares]
        self.total = total if total and total > 0 else DEFAULT_TOTAL
        self.step = -1           # the last step reached (-1: none yet)
        self.started = [None] * len(self.steps)  # when each step began (seconds from the start)

    def start_of(self, index: int) -> float:
        return sum(self.shares[:index])

    def reached(self, index: int, elapsed: float) -> bool:
        """Step ``index`` began at ``elapsed`` seconds; False if it is not after the step already reached."""
        if index <= self.step:
            return False
        self.step = index
        self.started[index] = elapsed
        return True

    def speed(self, elapsed: float) -> float:
        """This build's pace against the last one's: > 1 slower, < 1 quicker (1 until 5 % is done)."""
        if self.step < 0:
            return 1.0
        done = self.start_of(self.step)
        if done < 0.05:
            return 1.0
        return min(max(self.started[self.step] / (done * self.total), 0.3), 3.0)

    def fraction(self, elapsed: float) -> float:
        if self.step < 0:
            return 0.0
        share = self.shares[self.step]
        expected = share * self.total * self.speed(elapsed)
        inside = min((elapsed - self.started[self.step]) / expected, 0.97) if expected > 0 else 0.97
        return self.start_of(self.step) + share * max(inside, 0.0)

    def remaining(self, elapsed: float) -> float:
        """Seconds left: the rest of this step (at least a little, if it lasts longer than expected) and the steps
        after it, at this build's pace."""
        speed = self.speed(elapsed)
        if self.step < 0:
            return self.total * speed
        expected = self.shares[self.step] * self.total * speed
        in_step = max(expected - (elapsed - self.started[self.step]), 0.03 * expected)
        return in_step + (1.0 - self.start_of(self.step + 1)) * self.total * speed

    def timings(self, total: float) -> dict:
        """This build's times, for the next one's estimate: each step's share of ``total`` seconds — a step whose
        message did not come gets none (its time counted in the step before it), the time before the first step
        seen goes to that one."""
        seen = [i for i, t in enumerate(self.started) if t is not None]
        shares = list(self.shares)
        if seen and total > 0:
            shares = [0.0] * len(self.steps)
            for k, i in enumerate(seen):
                begin = 0.0 if k == 0 else self.started[i]
                end = self.started[seen[k + 1]] if k + 1 < len(seen) else total
                shares[i] = max(end - begin, 0.0) / total
        return {"total": total, "shares": shares, "when": time.strftime("%Y-%m-%d %H:%M")}


def step_of(line: str, steps=None) -> int | None:
    """The step a PyInstaller message begins (its index in ``steps``, :data:`STEPS` by default), or None."""
    for index, (words, _label, _share) in enumerate(STEPS if steps is None else steps):
        if all(word in line for word in words):
            return index
    return None


def load_times() -> tuple[list[float] | None, float | None]:
    try:
        data = json.loads(TIMES.read_text(encoding="utf-8"))
        return list(data["shares"]), float(data["total"])
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def save_times(progress: Progress, total: float) -> None:
    try:
        TIMES.write_text(json.dumps(progress.timings(total), indent=1), encoding="utf-8")
    except OSError:
        pass


# ------------------------------------------------------------------- macOS: the disk image
def _run(arguments: list[str], attempts: int = 1) -> int:
    """A system tool, its messages in the console; its exit code (the last attempt's)."""
    print(" ".join(arguments), flush=True)
    code = 1
    for attempt in range(attempts):
        if attempt:
            time.sleep(3)
            print(f"(again: attempt {attempt + 1} of {attempts})", flush=True)
        code = subprocess.run(arguments, check=False).returncode
        if code == 0:
            break
    return code


def make_disk_image() -> int:
    """macOS: the disk image users download (:func:`disk_image_path`) — YiSPM.app and a link to the Applications
    folder, in a compressed image; signed when ``YISPM_CODESIGN_IDENTITY`` is set.  0 when written."""
    if not MAC:
        print("The disk image is made on macOS only.", flush=True)
        return 1
    app = product_path()
    if not app.is_dir():
        print(f"ERROR: {app} is missing: build it first (python build_exe.py)", flush=True)
        return 1
    image = disk_image_path()
    print(f"INFO: Making the disk image {image.name}", flush=True)
    staging = WORK / "disk-image"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        # (ditto: the application copied whole — its links, attributes and signatures kept)
        code = _run(["ditto", str(app), str(staging / app.name)])
        if code == 0:
            (staging / "Applications").symlink_to("/Applications")  # (the Mac's own Applications folder)
            image.unlink(missing_ok=True)
            # (hdiutil may find the image busy for a moment, mostly on GitHub's machines: tried again)
            code = _run(["hdiutil", "create", "-volname", f"{NAME} {program_version()}", "-srcfolder",
                         str(staging), "-fs", "HFS+", "-format", "UDZO", "-ov", str(image)], attempts=3)
        identity = os.environ.get("YISPM_CODESIGN_IDENTITY", "").strip()
        if code == 0 and identity:
            code = _run(["codesign", "--force", "--timestamp", "--sign", identity, str(image)])
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    if code == 0:
        print(f"INFO: Disk image written: {image} ({size_text(image)})", flush=True)
    else:
        print(f"ERROR: the disk image could not be made (exit code {code})", flush=True)
    return code


# ------------------------------------------------------------------- the console only
def build_in_console() -> int:
    """PyInstaller in this program (as before the window): its messages in the console; then, on macOS, the disk
    image."""
    import PyInstaller.__main__

    PyInstaller.__main__.run(command()[3:])
    product = product_path()
    print(f"\n{product}: {size_text(product)}", flush=True)
    return make_disk_image() if MAC else 0


# ------------------------------------------------------------------- the window
def build_in_window(arguments: list[str] | None = None) -> int:
    """The build with its progress window; the exit code of what it ran (1 if cancelled).  ``arguments``: the one
    command run (default: :func:`commands`, one after the other; the tests give another)."""
    from PySide6 import QtCore, QtGui, QtWidgets

    class BuildWindow(QtWidgets.QWidget):
        """Building YiSPM.exe (YiSPM.app): the step, the bar, the time spent and left, PyInstaller's last message; its
        messages under *Details*; *Cancel* (or closing the window) stops the build."""

        def __init__(self, steps: list[list[str]]):
            super().__init__()
            self.setWindowTitle(f"Building {PRODUCT}")
            shares, total = load_times()
            self.progress = Progress(shares, total)
            self.timed = total is not None
            self.exit_code: int | None = None
            self.cancelled = False
            self._buffer = ""
            self._start = time.perf_counter()
            self._queue = list(steps[1:])  # (what runs after PyInstaller: the disk image)

            self.label_step = QtWidgets.QLabel("Starting PyInstaller...")
            font = self.label_step.font()
            font.setBold(True)
            self.label_step.setFont(font)
            self.bar = QtWidgets.QProgressBar()
            self.bar.setRange(0, 1000)
            self.bar.setFormat("%p %")
            self.label_time = QtWidgets.QLabel()
            self.label_message = QtWidgets.QLabel()
            self.label_message.setEnabled(False)  # (greyed: a detail)
            self.label_message.setMinimumWidth(460)
            self.details = QtWidgets.QPlainTextEdit()
            self.details.setReadOnly(True)
            self.details.setMaximumBlockCount(20000)
            self.details.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.WidgetWidth)  # (long paths)
            self.details.setMinimumHeight(220)
            self.details.hide()
            self.btn_details = QtWidgets.QPushButton("Details")
            self.btn_details.setCheckable(True)
            self.btn_details.setToolTip("PyInstaller's messages")
            self.btn_details.toggled.connect(self._show_details)
            self.btn_folder = QtWidgets.QPushButton("Show in Finder" if MAC else "Show in folder")
            self.btn_folder.setToolTip(f"Open the folder of {PRODUCT}")
            self.btn_folder.clicked.connect(self._show_in_folder)
            self.btn_folder.hide()
            self.btn_cancel = QtWidgets.QPushButton("Cancel")
            self.btn_cancel.setToolTip("Stop the build")
            self.btn_cancel.clicked.connect(self.cancel)
            buttons = QtWidgets.QHBoxLayout()
            buttons.addWidget(self.btn_details)
            buttons.addStretch(1)
            buttons.addWidget(self.btn_folder)
            buttons.addWidget(self.btn_cancel)
            layout = QtWidgets.QVBoxLayout(self)
            for widget in (self.label_step, self.bar, self.label_time, self.label_message):
                layout.addWidget(widget)
            layout.addLayout(buttons)
            layout.addWidget(self.details, 1)

            self.timer = QtCore.QTimer(self, interval=250)
            self.timer.timeout.connect(self._tick)
            self.process = QtCore.QProcess(self)
            self.process.setProcessChannelMode(QtCore.QProcess.ProcessChannelMode.MergedChannels)
            environment = QtCore.QProcessEnvironment.systemEnvironment()
            environment.insert("PYTHONUNBUFFERED", "1")    # (each message as soon as it is written)
            environment.insert("PYTHONIOENCODING", "utf-8")
            self.process.setProcessEnvironment(environment)
            self.process.setWorkingDirectory(str(ROOT))
            self.process.readyReadStandardOutput.connect(self._read)
            self.process.finished.connect(self._finished)
            self.process.errorOccurred.connect(self._error)
            self.process.start(steps[0][0], steps[0][1:])
            self.timer.start()
            self._tick()

        def elapsed(self) -> float:
            return time.perf_counter() - self._start

        # -- PyInstaller's messages ------------------------------------------------------------
        def _read(self) -> None:
            text = bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace").replace("\r\n", "\n")
            lines = (self._buffer + text).split("\n")
            self._buffer = lines.pop()  # (a message not ended yet)
            for line in lines:
                self._message(line)

        def _message(self, line: str) -> None:
            if sys.stdout is not None:  # (the console too, as without the window)
                print(line, flush=True)
            self.details.appendPlainText(line)
            line = line.strip()
            if not line:
                return
            index = step_of(line)
            if index is not None and self.progress.reached(index, self.elapsed()):
                self.label_step.setText(f"Step {index + 1} of {len(STEPS)}: {STEPS[index][1]}")
            metrics = self.label_message.fontMetrics()
            self.label_message.setText(metrics.elidedText(line, QtCore.Qt.TextElideMode.ElideMiddle,
                                                          max(self.label_message.width(), 300)))
            self.label_message.setToolTip(line)

        def _tick(self) -> None:
            elapsed = self.elapsed()
            self.bar.setValue(round(1000 * self.progress.fraction(elapsed)))
            left = self.progress.remaining(elapsed)
            guess = "" if self.timed else " (first estimate)"
            self.label_time.setText(f"Time spent {duration(elapsed)}  ·  about {duration(left)} left{guess}")
            self.setWindowTitle(f"{self.bar.value() // 10} % · Building {PRODUCT}")

        # -- the end ---------------------------------------------------------------------------
        def _finished(self, code: int, _status=None) -> None:
            if self._buffer:
                self._message(self._buffer)
                self._buffer = ""
            if code == 0 and not self.cancelled and self._queue:  # (PyInstaller done: the disk image next)
                following = self._queue.pop(0)
                self.process.start(following[0], following[1:])
                return
            self.timer.stop()
            self.exit_code = 1 if self.cancelled else code
            elapsed = self.elapsed()
            product = product_path()
            self.btn_cancel.setText("Close")
            self.btn_cancel.setToolTip("")
            self.btn_cancel.clicked.disconnect()
            self.btn_cancel.clicked.connect(self.close)
            if self.cancelled:
                self.label_step.setText("Build stopped")
                self.label_time.setText(f"Stopped after {duration(elapsed)}")
            elif code == 0:
                save_times(self.progress, elapsed)
                self.bar.setValue(1000)
                built = f"{PRODUCT} built: {size_text(product)}"
                if MAC and disk_image_path().exists():
                    built += f" · disk image {disk_image_path().name}: {size_text(disk_image_path())}"
                self.label_step.setText(built)
                self.label_time.setText(f"In {duration(elapsed)}")
                self.btn_folder.show()
                if sys.stdout is not None:
                    print(f"\n{product}: {size_text(product)}, built in {duration(elapsed)}", flush=True)
            else:
                self.label_step.setText(f"The build failed (exit code {code}): see the details")
                self.label_step.setStyleSheet("color: #b00000;")
                self.label_time.setText(f"After {duration(elapsed)}")
                self.btn_details.setChecked(True)
            self.setWindowTitle(f"{PRODUCT} — {'stopped' if self.cancelled else 'built' if code == 0 else 'failed'}")
            QtWidgets.QApplication.alert(self)  # (the taskbar button flashes — the Dock's icon jumps — at the end)

        def _error(self, error) -> None:
            if error == QtCore.QProcess.ProcessError.FailedToStart:
                self.details.appendPlainText(f"{self.process.program()} could not be started: "
                                             f"{self.process.errorString()}")
                self._queue.clear()
                self._finished(1)

        # -- buttons ---------------------------------------------------------------------------
        def _show_details(self, shown: bool) -> None:
            self.details.setVisible(shown)
            self.adjustSize()

        def _show_in_folder(self) -> None:
            product = product_path()
            if WINDOWS:
                subprocess.Popen(["explorer", "/select,", str(product)])
            elif MAC:  # (the Finder's window, the disk image selected — else the application)
                image = disk_image_path()
                subprocess.Popen(["open", "-R", str(image if image.exists() else product)])
            else:
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(DIST)))

        def cancel(self) -> None:
            """Stop PyInstaller and the programs it started (the analysis runs in programs of its own)."""
            if self.process.state() == QtCore.QProcess.ProcessState.NotRunning:
                return
            self.cancelled = True
            self._queue.clear()
            self.label_step.setText("Stopping the build...")
            pid = str(self.process.processId())
            if WINDOWS:
                subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True, check=False)
            else:
                subprocess.run(["pkill", "-KILL", "-P", pid], capture_output=True, check=False)  # (its programs)
                self.process.kill()

        def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
            if self.process.state() != QtCore.QProcess.ProcessState.NotRunning:
                answer = QtWidgets.QMessageBox.question(self, f"Building {PRODUCT}", "Stop the build?")
                if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                    event.ignore()
                    return
                self.cancel()
                self.process.waitForFinished(5000)
            event.accept()

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    window = BuildWindow([arguments] if arguments else commands())
    window.show()
    app.exec()
    return window.exit_code if window.exit_code is not None else 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not (WINDOWS or MAC):
        print(f"{NAME} is built on Windows ({NAME}.exe) and on macOS ({NAME}.app); elsewhere it runs from its source "
              "code: python main.py")
        return 1
    if "--disk-image" in argv:
        return make_disk_image()
    if "--console" in argv:
        return build_in_console()
    try:
        import PySide6  # noqa: F401 (the window's)
    except ImportError:
        return build_in_console()
    return build_in_window()


if __name__ == "__main__":
    sys.exit(main())
