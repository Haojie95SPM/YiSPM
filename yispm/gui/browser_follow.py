# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The files selected in the data browser, followed by a window of its own that lists images (Advanced process ▸
Gate dependent imaging analysis, QPI data analysis), as Gate dependent STS analysis does.

:class:`BrowserFollower` (a mixin of those windows): the window stays open beside the data browser, which can still
be used — the files selected in it are listed as the selection changes (Ctrl / Shift + click to add more; the files
staying in the list keep what was chosen for them) —; **Auto-select similar files** (unticked at each opening) lists
the files of the browser's folder named like the chosen ones (the same name with another gate voltage, bias... and
counter: :func:`~yispm.processing.gate.similar_files`) and selects them in the browser.  Each file is read once
(:meth:`BrowserFollower.images_of`); a file that holds no image is left out, and said so.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from ..core.data import ImageData, MovieData
from ..io import load_file
from ..processing.gate import similar_files


class BrowserFollower:
    """Follows the data browser's selection (see the module's description); the window calls
    :meth:`_init_follow` once, and gives :meth:`show_files` (the files to list now)."""

    def _init_follow(self, paths: list[Path] | None, listed: list[Path] | None,
                     select: Callable[[list[Path]], None] | None, what: str) -> QtWidgets.QCheckBox:
        """``paths``: the files selected in the browser, ``listed``: its files (Auto-select similar files),
        ``select(paths)``: selects files in it; ``what``: the files, in words (the tick box's tip).  Returns the tick
        box *Auto-select similar files*, to place."""
        self.chosen: list[Path] = [Path(p) for p in paths or []]
        self.listed: list[Path] = [Path(p) for p in listed or []]
        self._select = select
        self._selecting = False  # selecting files in the browser: its selection change is not followed back
        self.loaded: dict[Path, list[ImageData] | str] = {}  # each file's images, or why it has none
        self.check_similar = QtWidgets.QCheckBox("Auto-select similar files")  # (unticked at each opening)
        self.check_similar.setToolTip(f"Add the files of the data browser's folder named like the chosen ones (the "
                                      f"same name with another {what} and counter), and select them in the browser")
        self.check_similar.toggled.connect(self._similar_toggled)
        return self.check_similar

    # ------------------------------------------------------------------ the files
    def wanted_paths(self) -> list[Path]:
        """The files to list: those chosen in the browser — with Auto-select similar files, every file named like
        them."""
        if self.check_similar.isChecked():
            return similar_files(self.chosen or self.file_paths(), self.listed)
        return list(self.chosen)

    def file_paths(self) -> list[Path]:
        """The files listed now (subclasses)."""
        return []

    def show_files(self, paths: list[Path]) -> None:
        """List these files (the windows of the workspace stay listed; subclasses)."""

    def images_of(self, paths: list[Path]) -> dict[Path, list[ImageData] | str]:
        """The images of each file (read once: kept for later), or why it has none."""
        new = [Path(p) for p in paths if Path(p) not in self.loaded]
        if new:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                for path in new:
                    try:
                        images = [d for d in load_file(path) if isinstance(d, ImageData)
                                  and not isinstance(d, MovieData)]
                    except Exception as exc:  # noqa: BLE001 (said in the window instead)
                        self.loaded[path] = f"cannot read: {exc}"
                        continue
                    self.loaded[path] = images or "no image"
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        return {Path(p): self.loaded[Path(p)] for p in paths}

    def skipped_text(self, paths: list[Path]) -> str:
        """The files of ``paths`` without an image, in words ("" when none)."""
        bad = [p.name for p in paths if isinstance(self.loaded.get(Path(p)), str)]
        if not bad:
            return ""
        return f"{len(bad)} selected file(s) without an image left out ({', '.join(bad[:3])}{' …' if len(bad) > 3 else ''})"

    # ------------------------------------------------------------------ the browser
    def follow(self, paths: list[Path], listed: list[Path] | None = None,
               select: Callable[[list[Path]], None] | None = None) -> None:
        """The files selected in the data browser changed (``listed``: its files now, ``select``: selects files in
        it): the window lists them — with Auto-select similar files, every file named like them, selected in the
        browser too.  Nothing selected (another folder...): the list unchanged."""
        paths = [Path(p) for p in paths]
        listed = self.listed if listed is None else [Path(p) for p in listed]
        if self._selecting or not paths or (paths == self.chosen and listed == self.listed):
            return
        self.chosen, self.listed = paths, listed
        if select is not None:
            self._select = select
        wanted = self.wanted_paths()
        self.show_files(wanted)
        if self.check_similar.isChecked():
            self._select_in_browser(wanted)

    def _similar_toggled(self, on: bool) -> None:
        wanted = self.wanted_paths()
        self.show_files(wanted)
        self._select_in_browser(wanted if on else self.chosen)

    def _select_in_browser(self, paths: list[Path]) -> None:
        if self._select is None:
            return
        self._selecting = True
        try:
            self._select(paths)
        except RuntimeError:  # (the data browser was closed)
            self._select = None
        finally:
            self._selecting = False
