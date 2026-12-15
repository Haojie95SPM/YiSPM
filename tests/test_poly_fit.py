# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Polynomial fit (global / local): a surface of any order n chosen by the user (user's wish), and of the
surface fit shared with Global / Local plane and Fit 2nd."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.image_tools import PolynomialFitDialog  # noqa: E402
from yispm.processing import image as image_module  # noqa: E402
from yispm.processing import (LOCAL_POLY_FIT, POLY_FIT, POLY_FIT_MAX_ORDER, POLY_FIT_ORDER, apply_history,  # noqa: E402
                              fit_surface, history_key, image_step_text, is_image_step, local_fit, ordinal,
                              subtract_fit2, subtract_plane, subtract_surface, surface_terms)

ACCEPTED = QtWidgets.QDialog.DialogCode.Accepted
REJECTED = QtWidgets.QDialog.DialogCode.Rejected
ROWS, COLS = 40, 60


def axes(rows: int = ROWS, cols: int = COLS) -> tuple[np.ndarray, np.ndarray]:
    """x, y of every pixel, from about -1 to 1 over the image (as the fit takes them)."""
    x = (np.arange(cols) - (cols - 1) / 2) / (cols / 2)
    y = (np.arange(rows) - (rows - 1) / 2) / (rows / 2)
    return np.meshgrid(x, y)


def polynomial(order: int, seed: int = 0, rows: int = ROWS, cols: int = COLS) -> np.ndarray:
    """A random polynomial surface of ``order`` (every x^i·y^j with i + j ≤ order, coefficients of order 1)."""
    rng = np.random.default_rng(seed)
    x, y = axes(rows, cols)
    return sum(rng.normal() * x ** i * y ** j for i in range(order + 1) for j in range(order + 1 - i))


def monomial_lstsq(z: np.ndarray, mask: np.ndarray | None, order: int) -> np.ndarray:
    """An independent reference: z minus the least squares of the powers x^i·y^j themselves (SVD)."""
    ok = np.isfinite(z) if mask is None else np.isfinite(z) & mask
    x, y = axes(*z.shape)
    powers = [(i, j) for i in range(order + 1) for j in range(order + 1 - i)]
    design = np.stack([x[ok] ** i * y[ok] ** j for i, j in powers], axis=1)
    coefficients, *_ = np.linalg.lstsq(design, z[ok], rcond=None)
    return z - sum(c * x ** i * y ** j for c, (i, j) in zip(coefficients, powers))


def cubic_terraces() -> np.ndarray:
    """Two terraces (a step of 5 at column 30) on a 3rd-order background (creep, scanner bow)."""
    return polynomial(3, seed=7) + np.where(np.arange(COLS)[None, :] >= 30, 5.0, 0.0) * np.ones((ROWS, 1))


def image(z: np.ndarray, name: str = "cubic") -> ImageData:
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=COLS * 1e-10,
                     y_size=ROWS * 1e-10, channels=[Channel(name="Z", unit="m", data=z)])


class FunctionTests(unittest.TestCase):
    def test_order_n_removes_a_surface_of_order_n_and_not_more(self):
        for order in (3, 4, 6, 9):
            z = polynomial(order, seed=order)
            np.testing.assert_allclose(subtract_surface(z, None, order), 0.0, atol=1e-9, err_msg=str(order))
            self.assertGreater(np.ptp(subtract_surface(z, None, order - 1)), 1e-3, order)  # one order less: left

    def test_the_same_least_squares_as_the_powers_themselves(self):
        """Noise, missing data and masks: the fit is the least squares of x^i·y^j (an independent SVD)."""
        rng = np.random.default_rng(3)
        for order in (1, 2, 3, 5, 7):
            z = polynomial(min(order, 4), seed=order) + 0.05 * rng.normal(size=(ROWS, COLS))
            z[rng.random(z.shape) < 0.15] = np.nan
            mask = rng.random(z.shape) < 0.6
            for chosen in (None, mask):
                expected = monomial_lstsq(z, chosen, order)
                np.testing.assert_allclose(subtract_surface(z, chosen, order), expected, atol=1e-9,
                                           err_msg=f"order {order}")
            self.assertTrue(np.isnan(subtract_surface(z, None, order)[np.isnan(z)]).all())  # no data stays so

    def test_plane_and_fit_2nd_unchanged(self):
        """Order 1 and 2 are Global plane and Fit 2nd: the same results as before (the powers' least squares)."""
        z = polynomial(4, seed=11)
        np.testing.assert_allclose(subtract_plane(z), monomial_lstsq(z, None, 1), atol=1e-12)
        np.testing.assert_allclose(subtract_fit2(z), monomial_lstsq(z, None, 2), atol=1e-12)
        np.testing.assert_allclose(apply_history(z, [{"step": POLY_FIT, "order": 2}]), subtract_fit2(z), atol=1e-12)
        np.testing.assert_allclose(apply_history(z, [{"step": POLY_FIT, "order": 1}]), subtract_plane(z), atol=1e-12)

    def test_few_rows_or_columns_give_no_higher_powers_along_them(self):
        z = polynomial(5, seed=2)
        np.testing.assert_allclose(subtract_surface(z[17:18], None, 5), 0.0, atol=1e-9)   # one line: x only
        np.testing.assert_allclose(subtract_surface(z[:, 4:6], None, 5), 0.0, atol=1e-9)  # two columns: y and x·y^j
        self.assertIsNone(fit_surface(np.full((3, 3), np.nan), None, 3))                  # no data: no surface
        tiny = np.arange(4.0).reshape(2, 2)
        np.testing.assert_allclose(subtract_surface(tiny, None, 7), 0.0, atol=1e-12)      # 4 pixels: 4 terms at most

    def test_both_solvers_agree_and_an_ill_conditioned_fit_is_still_exact(self):
        """The normal equations (well conditioned) and the exact least squares of the pixels (badly conditioned)
        give the same surface; a high order through two small areas far apart takes the exact one."""
        z = polynomial(5, seed=4) + 0.01 * np.random.default_rng(5).normal(size=(ROWS, COLS))
        original = image_module._SURFACE_WELL_CONDITIONED
        try:
            results = []
            for limit in (0.0, 2.0):  # always the normal equations / always the exact least squares
                image_module._SURFACE_WELL_CONDITIONED = limit
                results.append(subtract_surface(z, None, 5))
        finally:
            image_module._SURFACE_WELL_CONDITIONED = original
        np.testing.assert_allclose(results[0], results[1], atol=1e-11)
        np.testing.assert_allclose(results[0], monomial_lstsq(z, None, 5), atol=1e-10)
        exact = polynomial(9, seed=9)                                      # a true 9th-order surface
        regions = [[0, 10, 0, 14], [30, 40, 46, 60]]                       # two corners only
        leveled = local_fit(exact, regions, 9)
        inside = image_module.regions_mask(exact.shape, regions)
        np.testing.assert_allclose(leveled[inside], 0.0, atol=1e-7)
        np.testing.assert_allclose(leveled, 0.0, atol=1e-3 * np.ptp(exact))  # (far from the areas too)

    def test_blocks_of_the_exact_least_squares(self):
        """The exact least squares reads the pixels block by block: as many blocks as wanted, the same result."""
        z = polynomial(4, seed=8) + 0.02 * np.random.default_rng(1).normal(size=(ROWS, COLS))
        original = (image_module._SURFACE_WELL_CONDITIONED, image_module._SURFACE_BLOCK)
        try:
            image_module._SURFACE_WELL_CONDITIONED = 2.0
            image_module._SURFACE_BLOCK = 1 << 22
            whole = subtract_surface(z, None, 4)
            image_module._SURFACE_BLOCK = 16 * 7                            # 7 pixels a block (15 terms + 1)
            np.testing.assert_allclose(subtract_surface(z, None, 4), whole, atol=1e-11)
        finally:
            image_module._SURFACE_WELL_CONDITIONED, image_module._SURFACE_BLOCK = original

    def test_local_fit_levels_one_terrace_of_a_cubic_background(self):
        z = cubic_terraces()
        self.assertGreater(np.std(subtract_surface(z, None, 3)[:, :30]), 0.1)  # the step spoils a global fit
        self.assertGreater(np.std(local_fit(z, [[0, 40, 0, 28]], 2)[:, :30]), 1e-3)  # 2nd order: not enough
        leveled = local_fit(z, [[0, 40, 0, 28]], 3)
        np.testing.assert_allclose(leveled[:, :30], 0.0, atol=1e-8)
        np.testing.assert_allclose(leveled[:, 30:], 5.0, atol=1e-8)
        with self.assertRaisesRegex(ValueError, "fewer than 10 pixels.*lower order"):
            local_fit(z, [[0, 3, 0, 3]], 3)                                # 9 pixels: no 3rd-order surface
        with self.assertRaisesRegex(ValueError, r"fewer than 6 pixels with data: draw larger areas$"):
            local_fit(z, [[0, 1, 0, 5]], 2)                                # (Fit 2nd's message unchanged)

    def test_history_steps(self):
        z = cubic_terraces()
        global_step = {"step": POLY_FIT, "order": 3}
        local_step = {"step": LOCAL_POLY_FIT, "order": 5, "regions": [[0, 40, 0, 28], [0, 10, 31, 60]]}
        self.assertTrue(is_image_step(global_step) and is_image_step(local_step))
        for bad in ({"step": POLY_FIT}, {"step": POLY_FIT, "order": 0}, {"step": POLY_FIT, "order": 2.5},
                    {"step": POLY_FIT, "order": POLY_FIT_MAX_ORDER + 1}, {"step": POLY_FIT, "order": "x"},
                    {"step": POLY_FIT, "order": None}, {"step": LOCAL_POLY_FIT, "order": 3, "regions": []},
                    {"step": LOCAL_POLY_FIT, "order": 3}, {"step": LOCAL_POLY_FIT, "order": 3, "regions": [[1, 2]]}):
            self.assertFalse(is_image_step(bad), bad)
        self.assertTrue(is_image_step({"step": POLY_FIT, "order": 4.0}))  # (a whole number read from a file)
        self.assertEqual(image_step_text(global_step), "global 3rd-order polynomial fit subtracted")
        self.assertEqual(image_step_text(local_step), "local 5th-order polynomial fit subtracted (2 areas)")
        self.assertEqual(image_step_text({**local_step, "regions": [[0, 40, 0, 28]]}),
                         "local 5th-order polynomial fit subtracted (1 area)")
        hash(history_key([global_step, local_step]))                       # usable as a cache key
        np.testing.assert_allclose(apply_history(z, [global_step]), subtract_surface(z, None, 3))
        np.testing.assert_allclose(apply_history(z, [local_step]), local_fit(z, local_step["regions"], 5))
        self.assertEqual(json.loads(json.dumps([global_step, local_step])), [global_step, local_step])  # saved

    def test_names(self):
        self.assertEqual([ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 20, 21, 22, 23, 101, 111)],
                         ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "20th", "21st", "22nd", "23rd", "101st",
                          "111th"])
        self.assertEqual([surface_terms(n) for n in (1, 2, 3, 5, 20)], [3, 6, 10, 21, 231])


class DialogTests(unittest.TestCase):
    def test_previews_follow_the_order(self):
        z = cubic_terraces()
        dialog = PolynomialFitDialog(z, "gray", order=5)
        self.assertEqual(dialog.windowTitle(), "Polynomial Fit (global)")
        self.assertEqual((dialog.spin_order.minimum(), dialog.spin_order.maximum()), (1, POLY_FIT_MAX_ORDER))
        self.assertEqual(dialog.step(), {"step": POLY_FIT, "order": 5})
        self.assertIn("21 coefficients", dialog.label_terms.text())
        dialog.spin_order.setValue(3)
        self.assertIn("10 coefficients", dialog.label_terms.text())
        self.assertTrue(dialog._timer.isActive())                         # (one fit per burst of changes)
        dialog.accept()                                                    # OK at once: the order 3 checked first
        self.assertEqual(dialog.result(), ACCEPTED)
        self.assertEqual(dialog.step(), {"step": POLY_FIT, "order": 3})
        for wrong in (0, 99, None, "x"):                                   # a remembered order out of range
            self.assertEqual(PolynomialFitDialog(z, "gray", order=wrong).order(), POLY_FIT_ORDER)

    def test_local_areas_too_small_for_the_order(self):
        z = cubic_terraces()
        dialog = PolynomialFitDialog(z, "gray", order=3, regions=[[0, 3, 0, 4]])  # 12 pixels
        self.assertEqual(dialog.windowTitle(), "Polynomial Fit (local)")
        self.assertEqual(dialog.actual.regions, [[0, 3, 0, 4]])            # shown on the Actual picture
        self.assertTrue(dialog.btn_ok.isEnabled())
        dialog.spin_order.setValue(4)                                      # 15 coefficients: too many
        dialog.update_subtracted()
        self.assertFalse(dialog.btn_ok.isEnabled())
        self.assertFalse(dialog.label_problem.isHidden())
        self.assertIn("fewer than 15 pixels", dialog.label_problem.text())
        dialog.accept()                                                    # refused while too few pixels
        self.assertNotEqual(dialog.result(), ACCEPTED)
        dialog.spin_order.setValue(2)
        dialog.update_subtracted()
        self.assertTrue(dialog.btn_ok.isEnabled())
        self.assertTrue(dialog.label_problem.isHidden())
        self.assertEqual(dialog.step(), {"step": LOCAL_POLY_FIT, "order": 2, "regions": [[0, 3, 0, 4]]})


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.settings.remove("image/poly_fit_order")  # (the order offered the first time)
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()
        self._exec = main_module.PolynomialFitDialog.exec
        self.seen = []  # (window title, order offered, areas shown) of each Polynomial Fit window opened

    def tearDown(self):
        main_module.PolynomialFitDialog.exec = self._exec
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    def answer(self, order: int | None):
        """The Polynomial Fit window: ``order`` chosen and OK (None: Cancel)."""
        def exec_(dialog):
            self.seen.append((dialog.windowTitle(), dialog.order(), dialog.actual.regions))
            if order is None:
                return REJECTED
            dialog.spin_order.setValue(order)
            dialog.accept()
            return dialog.result()
        main_module.PolynomialFitDialog.exec = exec_

    def test_in_the_plane_list_and_the_movie_tools(self):
        main = self.main
        main.add_data_window(image(cubic_terraces()))
        APP.processEvents()
        choices = main.plane_button.menu().actions()
        self.assertEqual([a.iconText() for a in choices[4:]], ["Polynomial fit (global)", "Polynomial fit (local)"])
        self.assertTrue(all(not a.icon().isNull() and a.isEnabled() for a in choices))
        self.assertIs(main.plane_button.defaultAction(), main.process_actions["plane"])  # Global plane on the button
        self.assertTrue({POLY_FIT, LOCAL_POLY_FIT} <= main_module.MOVIE_TOOLS)       # every frame of a movie
        self.assertFalse({POLY_FIT, LOCAL_POLY_FIT} & (main_module.GRID_TOOLS | main_module.LINE_TOOLS))  # (as Fit 2nd)
        self.assertTrue(main.process_actions[POLY_FIT].statusTip())
        self.assertIn("Polynomial fit (global)", main.process_actions[POLY_FIT].toolTip())

    def test_global_polynomial_fit_in_a_new_window(self):
        main = self.main
        first = main.add_data_window(image(polynomial(4, seed=3)))
        APP.processEvents()
        self.answer(None)                                                  # Cancel: nothing
        before = len(main.data_windows())
        self.assertIsNone(main.global_poly_fit())
        self.assertEqual(len(main.data_windows()), before)
        self.answer(4)
        main.plane_button.menu().actions()[4].trigger()                    # Polynomial fit (global) from the list
        self.assertEqual(len(main.data_windows()), before + 1)
        self.assertEqual(first.widget().history, [])                       # the first window is not changed
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "cubic (fit 4th global)")
        self.assertEqual(new.history, [{"step": POLY_FIT, "order": 4}])
        np.testing.assert_allclose(new.processed_data(), 0.0, atol=1e-9)   # the 4th-order surface removed
        self.assertIn("global 4th-order polynomial fit subtracted", new.processing_text())
        self.assertEqual(self.seen[0][:2], ("Polynomial Fit (global)", POLY_FIT_ORDER))  # 3 the first time
        self.answer(None)
        main.global_poly_fit()
        self.assertEqual(self.seen[-1][1], 4)                              # the order chosen last: remembered
        state = json.loads(json.dumps(new.view_state()))                   # copied / saved with the window
        self.assertEqual(state["processing"], [{"step": POLY_FIT, "order": 4}])
        new.undo_step()
        self.assertEqual(new.history, [])

    def test_local_polynomial_fit_in_a_new_window(self):
        main = self.main
        source = main.add_data_window(image(cubic_terraces(), "steps"))
        APP.processEvents()
        main.plane_button.menu().actions()[5].trigger()                    # Polynomial fit (local) from the list
        self.assertTrue(main.process_actions[LOCAL_POLY_FIT].isChecked())
        widget, selection = main._local_plane
        self.assertIs(widget, source.widget())
        self.assertEqual((selection.name, selection.action), ("Polynomial fit (local)", "choose the order"))
        self.assertIn("right-click to choose the order", main.statusBar().currentMessage())
        selection.regions = [[0, 40, 0, 28]]                               # (drawn: see test_local_plane)
        self.answer(3)
        before = len(main.data_windows())
        selection.finish()                                                 # right-click: the window, then OK
        APP.processEvents()
        self.assertEqual(self.seen[-1], ("Polynomial Fit (local)", POLY_FIT_ORDER, [[0, 40, 0, 28]]))
        self.assertIsNone(main._local_plane)
        self.assertFalse(main.process_actions[LOCAL_POLY_FIT].isChecked())
        self.assertEqual(len(main.data_windows()), before + 1)
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "steps (fit 3rd local)")
        self.assertEqual(new.history, [{"step": LOCAL_POLY_FIT, "order": 3, "regions": [[0, 40, 0, 28]]}])
        np.testing.assert_allclose(new.processed_data()[:, :30], 0.0, atol=1e-8)  # the left terrace flat at 0
        np.testing.assert_allclose(new.processed_data()[:, 30:], 5.0, atol=1e-8)  # the right one 5 above
        self.assertIn("local 3rd-order polynomial fit subtracted (1 area)", new.processing_text())
        self.assertEqual(source.widget().history, [])                      # the source is not changed

        main.mdi.setActiveSubWindow(source)                                # Cancel in the window: nothing
        main.process_actions[LOCAL_POLY_FIT].trigger()
        main._local_plane[1].regions = [[0, 40, 0, 28]]
        self.answer(None)
        before = len(main.data_windows())
        main._local_plane[1].finish()
        self.assertEqual(len(main.data_windows()), before)
        self.assertIsNone(main._local_plane)
        self.assertIn("Polynomial fit (local) cancelled", main.statusBar().currentMessage())

    def test_local_tools_take_over_from_each_other(self):
        main = self.main
        main.add_data_window(image(cubic_terraces()))
        APP.processEvents()
        main.process_actions["local_plane"].trigger()                      # drawing areas for Local plane...
        main.process_actions[LOCAL_POLY_FIT].trigger()                     # ...Polynomial fit (local) takes over
        self.assertTrue(main.process_actions[LOCAL_POLY_FIT].isChecked())
        self.assertFalse(main.process_actions["local_plane"].isChecked())
        main.process_actions[LOCAL_POLY_FIT].trigger()                     # again: cancelled
        self.assertIsNone(main._local_plane)
        self.assertFalse(main.process_actions[LOCAL_POLY_FIT].isChecked())
        main.process_actions["local_fit2"].trigger()                       # (Fit 2nd (local)'s hints: its own name)
        self.assertEqual(main._local_plane[1].name, "Fit 2nd (local)")
        main.process_actions["local_fit2"].trigger()


if __name__ == "__main__":
    unittest.main()
