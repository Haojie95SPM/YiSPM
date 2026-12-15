# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of movies (Image tool bar ▸ Movie, ``.mpp`` files): the movie, its window and tools, its files."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core import serialize, session  # noqa: E402
from yispm.core.data import Channel, ImageData, MovieData, plain_image  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.gui.fft_window import fft_source  # noqa: E402
from yispm.gui.movie import CreateMovieDialog, MovieWindow, RemoveFramesDialog, frame_from_window  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing.movie import average_frames, frame_image, make_movie, remove_frames  # noqa: E402

OK = QtWidgets.QDialogButtonBox.StandardButton.Ok


def image(name: str, value: float = 0.0, shape: tuple[int, int] = (8, 8), size: float = 10e-9) -> ImageData:
    """A tilted plane (Z, in m) lifted by ``value``."""
    rows, cols = shape
    z = value + 1e-11 * np.add.outer(np.arange(rows), np.arange(cols)) * 8 / rows
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=size, y_size=size,
                     channels=[Channel(name="Z", unit="m", data=z)])


def movie(delay: float = 0.05) -> MovieData:
    return make_movie([image("a.sxm", 0.0), image("b.sxm", 1e-10), image("c.sxm", 2e-10)], "MOVIE_1",
                      Path("MOVIE_1.mpp"), frame_delay=delay)


class MovieDataTests(unittest.TestCase):
    def test_make_remove_and_one_frame(self):
        frames = [image("a.sxm"), image("b.sxm", 1e-10), image("c.sxm", 2e-10, shape=(4, 4))]
        made = make_movie(frames, "MOVIE_1", Path("MOVIE_1.mpp"), frame_delay=0.5)
        self.assertIsInstance(made, MovieData)
        self.assertEqual((len(made.channels), made.shape, made.frame_delay), (3, (8, 8), 0.5))
        self.assertEqual(made.channels[2].data.shape, (8, 8))               # resampled to the first frame's pixels
        self.assertIn("Resampled", made.channels[2].meta)
        self.assertEqual([made.frame_name(k) for k in range(3)], ["a.sxm", "b.sxm", "c.sxm"])
        self.assertEqual((made.x_size, made.info["Frames"]), (10e-9, 3))
        shorter = remove_frames(made, [1])
        self.assertEqual([shorter.frame_name(k) for k in range(2)], ["a.sxm", "c.sxm"])
        self.assertEqual(shorter.info["Frames"], 2)
        self.assertEqual(len(made.channels), 3)                                # (the movie itself unchanged)
        with self.assertRaises(ValueError):
            remove_frames(made, [0, 1, 2])                                   # one frame must stay
        single = frame_image(made, 1)
        self.assertIs(type(single), ImageData)                               # an image, not a movie
        self.assertEqual(single.name, "MOVIE_1 (frame 2)")
        np.testing.assert_allclose(single.channels[0].data, frames[1].channels[0].data)
        self.assertNotIn("Frames", single.info)
        self.assertIs(type(plain_image(made)), ImageData)
        stack = [np.zeros((2, 2)), np.full((2, 2), 2.0), np.array([[np.nan, 4.0], [4.0, 4.0]])]
        np.testing.assert_allclose(average_frames(stack), [[1, 2], [2, 2]])  # missing values left out
        with self.assertRaises(ValueError):
            average_frames([np.zeros((2, 2)), np.zeros((3, 3))])

    def test_files_and_sessions(self):
        made = movie()
        back, _extra = serialize.from_bytes(serialize.to_bytes(made))         # copy / paste
        self.assertIsInstance(back, MovieData)
        self.assertEqual(back.frame_delay, made.frame_delay)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "MOVIE_1.mpp"
            session.write_data_file(path, made, {"channel": 1})
            loaded = load_file(path)[0]                                       # a file type of the program
            self.assertIsInstance(loaded, MovieData)
            self.assertEqual(len(loaded.channels), 3)
            self.assertEqual(session.read_data_file(path)[1], {"channel": 1})
            saved = session.save_session(Path(tmp) / "S", session.Session(
                windows=[session.SessionWindow(dataset=made, state={"channel": 2}),
                         session.SessionWindow(dataset=image("a.sxm"))]))
            names = sorted(p.name for p in session.files_folder(saved).iterdir())
            self.assertIn("01 MOVIE_1.mpp", names)                            # a movie window: as a movie file
            self.assertIn("02 a.sxm.yidata", names)
            loaded_session, errors = session.load_session(saved)
            self.assertEqual(errors, [])
            self.assertIsInstance(loaded_session.windows[0].dataset, MovieData)
            self.assertEqual(loaded_session.windows[0].state, {"channel": 2})


class _Windows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        self.tmp.cleanup()

    def window(self, dataset):
        window = create_data_window(dataset)
        window.resize(640, 600)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class MovieWindowTests(_Windows):
    def test_frames_slider_and_playing(self):
        made = movie()
        w = self.window(made)
        self.assertIsInstance(w, MovieWindow)
        self.assertEqual(w.channel_label.text(), "Frame:")
        self.assertEqual((w.frame_count(), w.frame_index()), (3, 0))
        self.assertEqual(w.combo_channel.itemText(1), "2: b.sxm")
        w.slider.setValue(2)                                                  # the draggable slider
        self.assertEqual(w.frame_index(), 2)
        np.testing.assert_allclose(w.processed_data(), made.channels[2].data)
        self.assertEqual(w.frame_label.text(), "Frame 3 / 3")
        w.btn_next.click()
        self.assertEqual(w.frame_index(), 2)                                        # the last one: stays
        w.btn_first.click()
        self.assertEqual((w.frame_index(), w.slider.value()), (0, 0))
        w.btn_last.click()
        w.btn_previous.click()
        self.assertEqual(w.frame_index(), 1)
        w.set_frame(0)
        w.play()
        self.assertTrue(w.is_playing())
        w._play_next()
        w._play_next()
        w._play_next()
        self.assertEqual(w.frame_index(), 0)                                        # Loop: from the first again
        w.btn_loop.setChecked(False)
        w.set_frame(2)
        w._play_next()
        self.assertFalse(w.is_playing())                                      # without Loop: stops at the last
        w.play()                                                              # (from the first again)
        deadline = time.perf_counter() + 3
        while w.frame_index() < 2 and time.perf_counter() < deadline:                # the timer plays the frames
            APP.processEvents()
            time.sleep(0.01)
        self.assertEqual(w.frame_index(), 2)
        w.pause()
        self.assertFalse(w.is_playing())
        w.spin_delay.setValue(2.5)
        self.assertEqual(w.dataset.frame_delay, 2.5)
        state = w.view_state()
        other = self.window(movie())
        other.apply_view_state(state)
        self.assertEqual((other.frame_index(), other.spin_delay.value(), other.btn_loop.isChecked()), (2, 2.5, False))

    def test_processing_applies_to_every_frame(self):
        w = self.window(movie())
        w.apply_step("plane")                                                 # a tilted plane: flat after it
        for k in range(3):
            w.set_frame(k)
            np.testing.assert_allclose(w.processed_data(), 0.0, atol=1e-20)
        w.undo_step()
        average = w.average_dataset()
        self.assertIs(type(average), ImageData)
        self.assertEqual(average.name, "MOVIE_1 (average of 3 frames)")
        np.testing.assert_allclose(average.channels[0].data, image("x", 1e-10).channels[0].data)  # the mean frame
        frame = frame_from_window(w)                                          # a movie window as a frame source
        self.assertEqual(frame.name, f"MOVIE_1 (frame {w.frame_index() + 1})")

    def test_remove_frames_dialog(self):
        w = self.window(movie())
        w.set_frame(1)
        dialog = RemoveFramesDialog(w)
        self.assertEqual(dialog.spin.value(), 2)
        dialog.set_choice("to_last")
        self.assertEqual(dialog.indices(), [1, 2])
        self.assertTrue(dialog.apply())
        self.assertEqual((w.frame_count(), w.dataset.frame_name(0)), (1, "a.sxm"))
        self.assertIn("1 frames", w.windowTitle())
        dialog.set_choice("current")
        with mock.patch.object(QtWidgets.QMessageBox, "information") as told:
            self.assertFalse(dialog.apply())                                  # the last frame must stay
        told.assert_called_once()
        dialog.reject()                                                       # Cancel: the movie as it was
        self.assertEqual(w.frame_count(), 3)
        dialog.deleteLater()
        dialog = RemoveFramesDialog(w)
        dialog.spin.setValue(1)
        dialog.set_choice("current")
        dialog.accept()                                                       # OK: removes the choice
        self.assertEqual([w.dataset.frame_name(k) for k in range(2)], ["b.sxm", "c.sxm"])
        dialog.deleteLater()


class MainWindowTests(_Windows):
    def setUp(self):
        super().setUp()
        self.main = main_module.MainWindow()
        self.main.resize(1300, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        super().tearDown()

    def test_create_movie_window_layout(self):
        """Create movie from images, redesigned (user's wish): three columns in the order of the work — the current
        frame, the last frame added, the preview —, each text under its picture (wrapped, never over it), the columns'
        buttons level at their foot; the movie file under them, its whole path; Enter: OK."""
        main = self.main
        for name, value in (("a_long_name_of_a_scan_0001.sxm", 0.0), ("b.sxm", 1e-10)):
            main.add_data_window(image(name, value))
        APP.processEvents()
        images = main.image_windows()
        path = self.dir / "MOVIE_1.mpp"
        dialog = CreateMovieDialog(images, images[0], path, main)
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        dialog.add_window(images[0])
        dialog.add_window(images[1])
        for _ in range(5):  # (the layout settles: the wrapped texts' heights)
            APP.processEvents()

        def top(widget) -> int:
            return widget.mapTo(dialog, QtCore.QPoint(0, 0)).y()

        def bottom(widget) -> int:
            return top(widget) + widget.height()

        for picture, caption in ((dialog.picture_current, dialog.label_frame), (dialog.picture_last, dialog.label_last),
                                 (dialog.picture_preview, dialog.label_preview)):
            self.assertGreaterEqual(top(caption), bottom(picture))           # under its picture
        self.assertEqual(len({top(dialog.picture_current), top(dialog.picture_last), top(dialog.picture_preview)}), 1)
        self.assertEqual(bottom(dialog.btn_multiple), bottom(dialog.btn_remove))  # the columns' feet level
        self.assertIn("b.sxm", dialog.label_last.text())                     # the last frame added: which one
        self.assertEqual((dialog.label_count.text(), dialog.label_preview.text()[:5]), ("2", "Frame"))
        self.assertEqual(dialog.label_file.text(), str(path))
        self.assertTrue(dialog.label_file.isReadOnly())
        self.assertFalse(any(b.autoDefault() for b in (dialog.btn_select, dialog.btn_add, dialog.btn_multiple,
                                                       dialog.btn_remove, dialog.btn_file)))
        self.assertTrue(dialog.buttons.button(OK).isEnabled())
        dialog.remove_last()
        dialog.remove_last()
        self.assertEqual(dialog.label_last.text(), "No frame added yet")
        self.assertFalse(dialog.btn_remove.isEnabled())
        dialog.set_current(None)
        self.assertFalse(dialog.btn_add.isEnabled())

    def test_create_the_movie_and_its_tools(self):
        main = self.main
        for name, value in (("a.sxm", 0.0), ("b.sxm", 1e-10), ("c.sxm", 2e-10)):
            main.add_data_window(image(name, value))
        APP.processEvents()
        main._update_process_actions()
        self.assertTrue(main.act_movie.isEnabled())
        self.assertFalse(main.act_average_frames.isEnabled())                 # movie windows only
        self.assertIn(main.act_movie, [a for bar in main.image_rows.rows for a in bar.actions()])

        images = main.image_windows()
        dialog = CreateMovieDialog(images, images[2], self.dir / "MOVIE_1.mpp", main)
        self.assertIs(dialog.current, images[2])                              # the active image at first
        self.assertFalse(dialog.buttons.button(OK).isEnabled())               # at least two frames
        for window in images:
            dialog.add_window(window)
        self.assertEqual(dialog.label_count.text(), "3")
        self.assertTrue(dialog.buttons.button(OK).isEnabled())
        dialog.remove_last()
        self.assertEqual(dialog.label_count.text(), "2")
        dialog.set_current(images[2])
        dialog.add_current()
        self.assertEqual([f.name for f in dialog.frames], ["a.sxm", "b.sxm", "c.sxm"])
        self.assertEqual(dialog.movie().name, "MOVIE_1")
        dialog.deleteLater()

        def made_by_the_user(d):  # instead of the user: every image, then OK
            for window in d.windows:
                d.add_window(window)
            d.set_path(self.dir / "MOVIE_2")
            return QtWidgets.QDialog.DialogCode.Accepted

        original = main_module.CreateMovieDialog.exec
        main_module.CreateMovieDialog.exec = made_by_the_user
        try:
            window = main.movie_dialog()
        finally:
            main_module.CreateMovieDialog.exec = original
        movie_window = window.widget()
        self.assertIsInstance(movie_window, MovieWindow)
        self.assertTrue((self.dir / "MOVIE_2.mpp").exists())                  # the movie file (.mpp)
        main._update_process_actions()
        for action in main.movie_actions:
            self.assertTrue(action.isEnabled(), action.text())
        for key in ("plane", "local_plane", "fit2", "local_fit2", "poly_fit", "local_poly_fit", "flatten", "equalize",
                    "derivative", "smooth", "zoom", "profile", "fft2d", "rotate_angle", "image_recalibrate"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)        # the image tools asked for
        for key in ("merge", "multiple_zoom", "roughness"):
            self.assertFalse(main.process_actions[key].isEnabled(), key)
        self.assertIs(type(fft_source(movie_window).dataset), ImageData)       # 2D FFT: the frame shown

        zoomed = main._zoom_drawn(movie_window, [], [(movie_window.plot, [0, 4, 0, 4])])[0].widget()
        self.assertIsInstance(zoomed, MovieWindow)                            # Zoom: every frame, a new movie
        self.assertEqual((zoomed.frame_count(), zoomed.dataset.shape), (3, (4, 4)))
        main.mdi.setActiveSubWindow(window)
        planed = main.global_plane().widget()                                 # in a new window: a movie too
        self.assertIsInstance(planed, MovieWindow)
        self.assertEqual(planed.history, ["plane"])
        main.mdi.setActiveSubWindow(window)
        original = main_module.PolynomialFitDialog.exec
        main_module.PolynomialFitDialog.exec = lambda d: (d.spin_order.setValue(3), d.accept(), d.result())[-1]
        try:
            fitted = main.global_poly_fit().widget()                          # Polynomial fit: every frame, a movie
        finally:
            main_module.PolynomialFitDialog.exec = original
        self.assertIsInstance(fitted, MovieWindow)
        self.assertEqual(fitted.history, [{"step": "poly_fit", "order": 3}])
        for k in range(fitted.frame_count()):                                 # (each frame a tilted plane: removed)
            fitted.set_frame(k)
            np.testing.assert_allclose(fitted.processed_data(), 0.0, atol=1e-20)
        main.mdi.setActiveSubWindow(window)
        rotated = main.rotate_image(90).widget()
        self.assertIsInstance(rotated, MovieWindow)
        main.mdi.setActiveSubWindow(window)
        average = main.average_frames().widget()
        self.assertIs(type(average), ImageWindow)
        main.mdi.setActiveSubWindow(window)
        movie_window.set_frame(1)
        single = main.frames_to_images()
        self.assertEqual([w.widget().dataset.name for w in single], ["MOVIE_2 (frame 2)"])
        self.assertIs(type(single[0].widget()), ImageWindow)
        main.mdi.setActiveSubWindow(window)
        self.assertEqual(len(main.frames_to_images(all_frames=True)), 3)
        main.mdi.setActiveSubWindow(window)
        self.assertIsInstance(main.duplicate_window().widget(), MovieWindow)

        before = len(main.data_windows())
        main.open_paths([self.dir / "MOVIE_2.mpp"])                           # opened again: a movie window
        self.assertEqual(len(main.data_windows()), before + 1)
        self.assertIsInstance(main.data_windows()[-1].widget(), MovieWindow)
        saved = main.save_session_to(self.dir / "S.yisession")
        self.assertTrue(any(p.suffix == ".mpp" for p in session.files_folder(saved).iterdir()))

    def test_filters_mirror_and_extremes_of_a_movie(self):
        """Image tool bar ▸ Nonlinear filters, Mirror and Find Maximum and Minimum on a movie (user's wish): every
        frame alike, a new movie mirrored; the maximum and minimum found again in the area at each frame shown."""
        main = self.main
        settings = main.settings  # (the filter's window remembers its choice: back as it was for the other tests)
        before = {key: settings.value(key) for key in ("image/rank_filter", "image/rank_size")}
        self.addCleanup(lambda: [settings.remove(k) if v is None else settings.setValue(k, v) for k, v in before.items()])
        source = movie()
        window = main.add_data_window(source)
        w = window.widget()
        APP.processEvents()
        main._update_process_actions()
        for key in ("derivative", "derivative_advanced", "rank_filter", "mirror_horizontal", "mirror_vertical",
                    "extremes"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        self.assertTrue(main.mirror_button.isEnabled())

        mirrored = main.mirror_image("horizontal").widget()                  # a new movie: every frame mirrored
        self.assertIsInstance(mirrored, MovieWindow)
        self.assertEqual(mirrored.dataset.name, "MOVIE_1 (horizontal mirror)")
        self.assertEqual(mirrored.frame_count(), 3)
        for k in range(3):
            np.testing.assert_allclose(mirrored.dataset.channels[k].data, source.channels[k].data[:, ::-1])
        main.mdi.setActiveSubWindow(window)
        mirrored = main.mirror_image("vertical").widget()
        np.testing.assert_allclose(mirrored.dataset.channels[2].data, source.channels[2].data[::-1])

        main.mdi.setActiveSubWindow(window)
        original = main_module.NonlinearFilterDialog.exec
        main_module.NonlinearFilterDialog.exec = lambda d: (
            d.combo_filter.setCurrentIndex(d.combo_filter.findData("maximum")),
            d.combo_size.setCurrentIndex(d.combo_size.findData(3)), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.rank_filter_dialog()                                         # Apply: every frame
        finally:
            main_module.NonlinearFilterDialog.exec = original
        self.assertEqual(w.history, [{"step": "rank_filter", "filter": "maximum", "size": 3}])
        from yispm.processing.filters import rank_filter
        for k in range(3):
            w.set_frame(k)
            np.testing.assert_allclose(w.processed_data(), rank_filter(source.channels[k].data, "maximum", 3))

        main.mdi.setActiveSubWindow(window)                                   # (the map's frame, not the frame
        main.toggle_image_zoom()                                              # number: Zoom and Profile too)
        self.assertIs(main._image_zoom[0], w)
        main._stop_image_zoom()
        profile = w.profile_dataset([QtCore.QPointF(1e-9, 5e-9), QtCore.QPointF(9e-9, 5e-9)])
        self.assertEqual((profile.x.name, profile.x.unit), ("Distance", "m"))
        self.assertAlmostEqual(float(profile.x.values[-1]), 8e-9)

        frames = []                                                           # a spike and a dip, moving
        for k in range(3):
            z = np.zeros((8, 8))
            z[k + 1, 2 * k], z[6 - k, 7 - k] = 1e-10, -1e-10
            frames.append(ImageData(name=f"f{k}.sxm", source_path=Path(f"f{k}.sxm"), source_format="test",
                                    x_size=10e-9, y_size=10e-9, channels=[Channel(name="Z", unit="m", data=z)]))
        spikes = main.add_data_window(make_movie(frames, "SPIKES", self.dir / "SPIKES.mpp")).widget()
        APP.processEvents()
        main.toggle_extremes()
        self.assertIs(main._extremes[0], spikes)
        main._extremes_drawn(spikes, [0, 8, 0, 8])

        def marked() -> list[tuple[float, float]]:
            return [tuple(float(v[0]) for v in main._extremes[2][k].getData()) for k in (2, 4)]  # ▲, ▼

        def at(row: int, col: int) -> tuple[float, float]:
            point = spikes.plot.axis_position(row, col)
            return point.x(), point.y()

        self.assertEqual(marked(), [at(1, 0), at(6, 7)])                      # frame 1
        spikes.set_frame(2)                                                   # another frame: found again there
        self.assertEqual(marked(), [at(3, 4), at(4, 5)])
        self.assertEqual(len(main._extremes[2]), 6)                           # (the marks of the frame shown only)
        spikes.play()
        spikes._play_next()                                                   # (as it plays: frame 1 again)
        spikes.pause()
        self.assertEqual(marked(), [at(1, 0), at(6, 7)])
        main.toggle_extremes()
        self.assertIsNone(main._extremes)
        spikes.set_frame(1)                                                   # ended: nothing drawn any more
        self.assertIsNone(main._extremes)


if __name__ == "__main__":
    unittest.main()
