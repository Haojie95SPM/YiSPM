# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the ncAFM tools of Advanced process: Frequency shift deconvolution (the forward relation against its exact
value for an exponential force; Sader–Jarvis, the matrix method and the small- and large-amplitude approximations in
their regimes; the curve prepared — direction, centre, offset, continuation, smoothing —; the cantilever read from a
header; a real curve) and KPFM analysis (the parabolas of curves and of a grid, their errors and flags; the panels on
curves, files, a line and a grid; the menu)."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402
from scipy.special import i1  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.gui.force_dialog import ForceDeconvolutionDialog  # noqa: E402
from yispm.gui.kpfm_dialog import KPFMDialog  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing import force_deconvolution as fd  # noqa: E402
from yispm.processing import kpfm  # noqa: E402

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "WSxM" / "220606 Pb_Gr_SiC(000-1)_PtTip_5K"
F0, K = 25_000.0, 1800.0          # a qPlus sensor
DECAY, STRENGTH = 50e-12, 1e-9    # the force −F0·exp(−z/λ)
Z = np.linspace(0.0, 30 * DECAY, 1501)
BIAS = np.linspace(-1.0, 1.0, 101)


def exact_df(z, a):
    """Δf of the force −F0·exp(−z/λ) for the amplitude a (z: closest approach): −f0·F0/(a·k)·e^(−(z+a)/λ)·I1(a/λ)."""
    return -F0 * STRENGTH / (a * K) * np.exp(-(np.asarray(z) + a) / DECAY) * i1(a / DECAY)


def force(z):
    return -STRENGTH * np.exp(-np.asarray(z) / DECAY)


def recovered(method: str, a: float, z=Z, df=None, **settings) -> fd.ForceResult:
    df = exact_df(z, a) if df is None else df
    return fd.deconvolve(z, df, fd.DeconvolutionSettings(method=method, f0=F0, k=K, amplitude=a, **settings))


def error(result: fd.ForceResult, shift: float = 0.0) -> float:
    """The largest error of the force within 10 λ of the surface, relative to F0."""
    near = result.z - shift < 10 * DECAY
    return float(np.max(np.abs(result.force[near] - force(result.z[near] - shift))) / STRENGTH)


class ForceTests(unittest.TestCase):
    def test_forward_relation(self):
        for a in (0.05 * DECAY, DECAY, 10 * DECAY):
            with self.subTest(a=a):
                df = fd.forward(Z, force(Z), K, a) * F0
                inner = Z < Z[-1] - 2 * a
                self.assertLess(np.max(np.abs(df - exact_df(Z, a))[inner]) / np.max(np.abs(exact_df(Z, a))), 1e-4)
        small = fd.forward(Z, force(Z), K, 0.0) * F0                      # (no amplitude: −F′/(2k))
        np.testing.assert_allclose(small[5:-5], exact_df(Z, 1e-6 * DECAY)[5:-5], rtol=1e-3)

    def test_methods_in_their_regimes(self):
        for a, good in ((0.05 * DECAY, ("sader_jarvis", "matrix", "small")), (DECAY, ("sader_jarvis", "matrix")),
                        (10 * DECAY, ("sader_jarvis", "matrix", "large"))):
            for method in fd.METHODS:
                with self.subTest(a=a / DECAY, method=method):
                    result = recovered(method, a)
                    if method in good:
                        self.assertLess(error(result), 0.05)
                        self.assertLess(result.misfit, 0.01)
                    else:
                        self.assertGreater(error(result), 0.3)                # (out of its regime)
                        self.assertGreater(result.misfit, 0.03)               # ... and the check says so
        result = recovered("sader_jarvis", DECAY)                              # the energy: −F0·λ·exp(−z/λ)
        near = result.z < 10 * DECAY
        np.testing.assert_allclose(result.energy[near], -STRENGTH * DECAY * np.exp(-result.z[near] / DECAY),
                                   atol=0.02 * STRENGTH * DECAY)
        inner = near & (np.arange(result.z.size) > 0)                         # (k_ts = −dF/dz = F/λ < 0)
        np.testing.assert_allclose(result.gradient[inner], force(result.z[inner]) / DECAY,
                                   atol=0.05 * STRENGTH / DECAY)

    def test_the_curve_prepared(self):
        a = DECAY
        flipped = recovered("sader_jarvis", a, z=-Z[::-1], df=exact_df(Z, a)[::-1])   # far end at smaller Z
        self.assertLess(error(flipped.__class__(-flipped.z[::-1], flipped.force[::-1], flipped.energy,
                                                flipped.gradient, flipped.df, flipped.df_check, 0.0, [])), 0.05)
        centre = recovered("sader_jarvis", a, z=Z + a, df=exact_df(Z, a), reference="centre")  # Z of the centre
        np.testing.assert_allclose(centre.z[[0, -1]], Z[[0, -1]], atol=1e-15)
        self.assertLess(error(centre), 0.05)
        offset = recovered("sader_jarvis", a, df=exact_df(Z, a) - 1.5, offset="far")  # a long-range Δf subtracted
        self.assertLess(error(offset), 0.05)
        self.assertIn("far-end Δf", offset.notes[0])
        cut = Z < 6 * DECAY                                                            # a curve stopped early
        tail = recovered("sader_jarvis", a, z=Z[cut], df=exact_df(Z[cut], a), tail="exponential")
        self.assertLess(error(tail), 0.02)
        self.assertIn("exponential", tail.notes[-1])
        settings = fd.DeconvolutionSettings(f0=F0, k=K, amplitude=a, tail="exponential")
        s, _df, _sign, used, _notes = fd.prepare(Z[cut], exact_df(Z[cut], a), settings)
        self.assertLessEqual(s.size, (1 + fd.MAX_TAIL) * used)                         # (the continuation capped)
        flat = recovered("sader_jarvis", a, df=exact_df(Z, a) - 2.0, tail="exponential")  # a long-range offset
        self.assertIn("longer than the curve", flat.notes[-1])                         # ... not continued
        with self.assertRaisesRegex(ValueError, "at most"):
            fd.matrix_method(np.arange(fd.MAX_MATRIX + 1) * 1e-12, np.zeros(fd.MAX_MATRIX + 1), K, a)
        noisy = exact_df(Z, a) + 0.01 * np.ptp(exact_df(Z, a)) * np.random.default_rng(0).standard_normal(Z.size)
        self.assertGreater(error(recovered("matrix", a, df=noisy)), 0.2)              # (the matrix method: noise)
        self.assertLess(error(recovered("matrix", a, df=noisy, smooth=41)), 0.08)
        uneven = np.sort(np.r_[Z[::3], Z[1::7]])                                        # resampled on an even grid
        self.assertIn("resampled", recovered("sader_jarvis", a, z=uneven, df=exact_df(uneven, a)).notes[0])
        with self.assertRaisesRegex(ValueError, "amplitude"):
            recovered("sader_jarvis", 0.0, df=exact_df(Z, a))
        with self.assertRaisesRegex(ValueError, "at least 5"):
            recovered("small", a, z=Z[:3], df=exact_df(Z[:3], a))

    def test_cantilever_from_the_header(self):
        comment = ("Tbase=5.74K nc-AFM\nAoscilacion=2.5 V\nCalAmpl= 8 nm/V\nFresonancia=171426.432Hz\nQ=625212.292\n"
                   "k= 35.26 N/m\nlockrange Easy Pll=18.3 Hz/V")
        dataset = SpectrumData(name="c", source_path=Path("c"), source_format="t",
                               x=Axis(name="Z", unit="m", values=Z[:5]),
                               channels=[Channel(name="Freq. Shift", unit="Hz", data=np.zeros(5))],
                               info={"Comment": comment}, metadata={"Piezo Settings": {"Resonance Frequency": "1000"}})
        self.assertEqual(fd.cantilever_from_header(dataset), {"f0": 171426.432, "k": 35.26, "amplitude": 2e-08})
        nanonis = SpectrumData(name="n", source_path=Path("n"), source_format="t",
                               x=Axis(name="Z", unit="m", values=Z[:5]),
                               channels=[Channel(name="OC M1 Freq. Shift", unit="Hz", data=np.zeros(5))],
                               info={"Oscillation Control>Center Frequency (Hz)": (29_123.5, "Hz"),
                                     "Oscillation Control>Amplitude Setpoint (m)": (5e-11, "m")})
        self.assertEqual(fd.cantilever_from_header(nanonis), {"f0": 29_123.5, "amplitude": 5e-11})
        self.assertEqual(fd.frequency_shift_curves([("Current", None, None, "A"), ("OC M1 Freq. Shift", None, None,
                                                                                    "Hz")]), [1])
        self.assertEqual(fd.frequency_shift_curves([("Signal", None, None, "Hz")]), [0])  # (by its unit)

    @unittest.skipUnless(REAL.exists(), "real files not available")
    def test_real_curve(self):
        dataset = load_file(REAL / "Pb_Gr_SiC(000-1)__9212_Freq. Shift.fz.cur")[0]
        found = fd.cantilever_from_header(dataset)
        self.assertEqual(found, {"f0": 171426.432, "k": 35.26, "amplitude": 2e-08})
        results = {method: fd.deconvolve(dataset.x.values, dataset.channels[0].data,
                                         fd.DeconvolutionSettings(method=method, offset="far", **found))
                   for method in ("sader_jarvis", "large")}
        minima = [float(r.force.min()) for r in results.values()]
        self.assertTrue(-1e-9 < minima[0] < -1e-10)                           # (a fraction of a nN: attractive)
        self.assertAlmostEqual(minima[0] / minima[1], 1.0, delta=0.05)        # a ≫ the decay: both alike


EV = fd.ELECTRON_VOLT
MORSE = (0.5 * EV, 0.25e-9, 0.06e-9)        # well depth, equilibrium distance, decay length
S_NEAR = np.linspace(0.22e-9, 2.5e-9, 913)  # the distance of closest approach: just past the strongest attraction


def morse_force(s):
    from yispm.processing.nonlinear import FUNCTIONS
    return FUNCTIONS["MorseForce"].evaluate(s, MORSE)


def morse_curves(a: float):
    """Δf on the site (a Morse force on a van der Waals background) and off the site (the background), for amplitude a:
    computed with the forward relation, the force known beyond the curve."""
    ext = np.linspace(S_NEAR[0], S_NEAR[-1] + 4 * a + 1e-9, 2000)
    background = -8e-29 / (ext + 0.3e-9) ** 2   # sphere–plane (N)
    on = np.interp(S_NEAR, ext, fd.forward(ext, morse_force(ext) + background, K, a) * F0)
    off = np.interp(S_NEAR, ext, fd.forward(ext, background, K, a) * F0)
    return on, off


class ShortRangeTests(unittest.TestCase):
    """The long-range Δf subtracted (an off-site curve, a power law), the inflection point test, the force laws
    (user's wish, from the literature: Sader et al. 2018; Sweetman & Stannard 2014)."""

    def test_off_site_and_power_law(self):
        a = 20e-12
        on, off = morse_curves(a)
        base = dict(method="sader_jarvis", f0=F0, k=K, amplitude=a)
        scale = MORSE[0] / (2 * MORSE[2])                                       # the strongest attraction
        for settings in (fd.DeconvolutionSettings(offset="curve", offsite=(S_NEAR, off), **base),
                         fd.DeconvolutionSettings(offset="power", power_part=0.5, **base)):
            with self.subTest(offset=settings.offset):
                result = fd.deconvolve(S_NEAR, on, settings)
                near = result.distance() < 1e-9
                error = np.max(np.abs(result.force[near] - morse_force(result.distance()[near]))) / scale
                self.assertLess(error, 0.12)                                     # the short-range force
                self.assertIsNotNone(result.background)
                np.testing.assert_allclose(result.df + result.background, np.interp(result.z, S_NEAR, on), atol=1e-6)
        with self.assertRaises(ValueError):                                      # no off-site curve chosen
            fd.deconvolve(S_NEAR, on, fd.DeconvolutionSettings(offset="curve", **base))
        with self.assertRaises(ValueError):                                      # no Z in common
            fd.deconvolve(S_NEAR, on, fd.DeconvolutionSettings(offset="curve", offsite=(S_NEAR + 1e-8, off), **base))
        uncovered = fd.deconvolve(S_NEAR, on, fd.DeconvolutionSettings(offset="curve", offsite=(S_NEAR[:600],
                                                                                                off[:600]), **base))
        self.assertIn("cut to the Z of the off-site curve", uncovered.notes[0])

    def test_inflection_point_test(self):
        """A Morse force: S = −z_inf²/(2λ²) at its inflection point (z from the closest approach), the forbidden
        amplitudes L_inf = λ/√2 … z_inf/2."""
        force = morse_force(S_NEAR)
        result = fd.ForceResult(S_NEAR, force, force, force, force, force, 0.0, [], 1.0)
        z_inf = MORSE[1] + MORSE[2] * np.log(4) - S_NEAR[0]
        for a, valid in ((20e-12, True), (50e-12, False), (150e-12, True)):
            with self.subTest(amplitude=a):
                test = fd.inflection_test(result, a)
                self.assertEqual(test.valid, valid, test.text)
                point = next(p for p in test.points if p.significant)
                self.assertAlmostEqual(point.s_factor, -z_inf ** 2 / (2 * MORSE[2] ** 2), delta=0.4)
                self.assertAlmostEqual(test.zone[0], MORSE[2] / np.sqrt(2), delta=5e-12)
                self.assertAlmostEqual(test.zone[1], z_inf / 2, delta=5e-12)
                self.assertTrue(test.text.startswith("passed" if valid else "FAILED"))
        smooth = -np.exp(-S_NEAR / 0.1e-9)                                     # no inflection point
        plain = fd.inflection_test(fd.ForceResult(S_NEAR, smooth, smooth, smooth, smooth, smooth, 0.0, []), 50e-12)
        self.assertTrue(plain.valid)
        self.assertIsNone(plain.zone)

    def test_force_laws(self):
        force = morse_force(S_NEAR)
        result = fd.ForceResult(S_NEAR, force, force, force, force, force, 0.0, [], 1.0)
        law = fd.fit_force_law(result, "morse")
        rows = {name: value for name, value, _unit in law.rows}
        self.assertAlmostEqual(rows["Well depth"], 0.5, delta=1e-3)            # eV
        self.assertAlmostEqual(rows["Equilibrium Z"], MORSE[1], delta=1e-13)
        self.assertAlmostEqual(rows["Decay length λ"], MORSE[2], delta=1e-13)
        np.testing.assert_allclose(law.force, force, atol=1e-3 * MORSE[0] / MORSE[2])
        flipped = fd.ForceResult(-S_NEAR, force, force, force, force, force, 0.0, [], -1.0)  # far at smaller Z
        rows = {name: value for name, value, _unit in fd.fit_force_law(flipped, "morse").rows}
        self.assertAlmostEqual(rows["Equilibrium Z"], -MORSE[1], delta=1e-13)
        lj = fd.fit_force_law(result, "lj")
        self.assertGreater(dict((n, v) for n, v, _u in lj.rows)["R²"], 0.9)
        with self.assertRaises(ValueError):
            repulsive = np.abs(force) + 1e-12
            fd.fit_force_law(fd.ForceResult(S_NEAR, repulsive, force, force, force, force, 0.0, []), "morse")  # no attraction


class KPFMStepTests(unittest.TestCase):
    def test_steps_branches_and_sweep_pairs(self):
        v = np.linspace(-1, 1, 201)
        rng = np.random.default_rng(0)
        df = -1.2 * (v - 0.2) ** 2 - 2 + 0.01 * rng.standard_normal(v.size)
        upper = v > 0.5                                                         # another charge state
        df[upper] = -1.2 * (v[upper] - 0.35) ** 2 - 1.7 + 0.01 * rng.standard_normal(upper.sum())
        steps = kpfm.find_steps(v, df)
        self.assertEqual(len(steps), 1)
        self.assertAlmostEqual(steps[0].bias, 0.5, delta=0.01)
        self.assertAlmostEqual(steps[0].jump, 0.38, delta=0.05)
        branches = kpfm.fit_branches(v, df, steps)
        self.assertEqual([round(b.fit.vertex[0], 2) for b in branches], [0.2, 0.34])
        self.assertEqual(kpfm.find_steps(v, -1.2 * (v - 0.2) ** 2 + 0.01 * rng.standard_normal(v.size)), [])
        self.assertEqual(kpfm.direction_pairs(["Δf (forward)", "Δf (backward)", "I (forward)", "Δf 2", "Δf 2 [bwd]"]),
                         [(0, 1), (3, 4)])
        self.assertEqual(kpfm.direction_of("Freq. Shift [bwd]"), "backward")


class KPFMTests(unittest.TestCase):
    def test_parabolas(self):
        rng = np.random.default_rng(1)
        rows, cols = 20, 30
        yy, xx = np.mgrid[0:rows, 0:cols]
        truth = 0.2 + 0.1 * xx / cols - 0.3 * ((xx - 15) ** 2 + (yy - 10) ** 2 < 6 ** 2)
        spectra = -1.5 * (BIAS - truth[..., None]) ** 2 - 3.0 + 0.02 * rng.standard_normal((rows, cols, BIAS.size))
        fits = kpfm.fit_parabolas(BIAS, spectra.reshape(-1, BIAS.size))
        np.testing.assert_allclose(fits.vertex, truth.ravel(), atol=0.01)
        np.testing.assert_allclose(fits.curvature, -1.5, rtol=0.02)
        np.testing.assert_allclose(fits.top, -3.0, atol=0.01)
        self.assertEqual(set(fits.status), {"ok"})
        repeats = [kpfm.fit_parabolas(BIAS, -1.5 * (BIAS - 0.25) ** 2 + 0.05 * rng.standard_normal(BIAS.size))
                   for _ in range(300)]
        scatter = np.std([f.vertex[0] for f in repeats])
        self.assertAlmostEqual(np.mean([f.vertex_error[0] for f in repeats]) / scatter, 1.0, delta=0.2)  # honest σ
        flagged = kpfm.fit_parabolas(BIAS, np.vstack([-(BIAS - 0.3) ** 2, (BIAS - 0.3) ** 2, -(BIAS - 2.0) ** 2,
                                                      np.full(BIAS.size, np.nan)]), -1.0, 1.0)
        self.assertEqual(flagged.status, ["ok", "opens upwards (c2 > 0)", "vertex outside the range",
                                          "too few points"])
        self.assertAlmostEqual(flagged.vcpd("tip")[0], -0.3)
        self.assertAlmostEqual(flagged.capacitance(F0, K)[0], 4 * K / F0)    # ∂²C/∂z² = −4k·c2/f0, c2 = −1
        ranged = kpfm.fit_parabolas(BIAS, -(BIAS - 0.3) ** 2 + 5 * (BIAS > 0.6), -1.0, 0.5)  # (a jump left out)
        self.assertAlmostEqual(ranged.vertex[0], 0.3)
        both = kpfm.fit_curves([(BIAS, -(BIAS - 0.1) ** 2), (BIAS[::2], -(BIAS[::2] + 0.2) ** 2)])
        np.testing.assert_allclose(both.vertex, [0.1, -0.2])
        np.testing.assert_array_equal(kpfm.arrange([1, 2, 3, 4, 5], 2)[[0, 2]], [[1, 2], [5, np.nan]])
        self.assertEqual(kpfm.statistics([1.0, 3.0, np.nan])["mean"], 2.0)


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def show(self, widget):
        widget.show()
        APP.processEvents()
        self.windows.append(widget)
        return widget


def df_curve(a: float = DECAY) -> SpectrumData:
    comment = f"Fresonancia={F0}Hz\nk= {K} N/m"
    return SpectrumData(name="df_z.dat", source_path=Path("df_z.dat"), source_format="test",
                        x=Axis(name="Z", unit="m", values=Z), info={"Comment": comment},
                        channels=[Channel(name="Freq. Shift", unit="Hz", data=exact_df(Z, a) - 2.0)])


def vstar_curves(values) -> SpectrumData:
    return SpectrumData(name="kpfm.dat", source_path=Path("kpfm.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=BIAS),
                        channels=[Channel(name=f"Freq. Shift {n}", unit="Hz", data=-1.2 * (BIAS - v) ** 2 - 2.0)
                                  for n, v in enumerate(values)])


def kpfm_grid(rows: int = 12, cols: int = 16) -> tuple[GridData, np.ndarray]:
    yy, xx = np.mgrid[0:rows, 0:cols]
    truth = 0.1 + 0.2 * (xx >= cols // 2)                                     # two domains
    cube = -1.2 * (BIAS - truth[..., None]) ** 2 - 2.0
    grid = GridData(name="kpfm.3ds", source_path=Path("kpfm.3ds"), source_format="test",
                    channels=[Channel(name="Current", unit="A", data=np.zeros_like(cube)),
                              Channel(name="OC M1 Freq. Shift", unit="Hz", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=BIAS), x_size=8e-9, y_size=6e-9)
    return grid, truth


class ForceDialogTests(_Windows):
    def test_panel(self):
        w = self.show(create_data_window(df_curve()))
        dialog = self.show(ForceDeconvolutionDialog(w))
        self.assertEqual((dialog.field_f0.value(), dialog.field_k.value()), (F0, K))   # from the comment
        self.assertIn("From the file", dialog.label_found.text())
        dialog.field_amplitude.set_value(DECAY)
        dialog.field_amplitude.edited.emit(DECAY)
        dialog.combo_offset.setCurrentIndex(dialog.combo_offset.findData("far"))
        result = dialog.update_result()
        self.assertLess(error(result), 0.05)
        self.assertIn("Strongest attraction", dialog.label_result.text())
        dialog.combo_amplitude.setCurrentIndex(1)                                     # peak-to-peak: a halved
        self.assertAlmostEqual(dialog.settings().amplitude, DECAY / 2)
        dialog.combo_amplitude.setCurrentIndex(0)
        for method in fd.METHODS:                                                     # each with its formula
            dialog.combo_method.setCurrentIndex(dialog.combo_method.findData(method))
            self.assertEqual(dialog.label_formula.text(), fd.METHODS[method][1])
            self.assertTrue(dialog.formula_view.typeset)
        dialog.combo_method.setCurrentIndex(dialog.combo_method.findData("sader_jarvis"))
        dialog.update_result()
        dialog.combo_shown.setCurrentIndex(dialog.combo_shown.findData("energy"))
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        dataset = dialog.create_window()
        self.assertIs(opened[0][0], dataset)
        self.assertEqual([c.name for c in dataset.channels], ["Force", "Energy", "Force gradient k_ts",
                                                              "Δf deconvolved", "Δf of the force"])
        self.assertEqual(opened[0][1]["shown"], [True, False, False, False, False])
        self.assertIn("Sader & Jarvis", dataset.info["Reference"])

    def test_every_combination(self):
        """Each method with each continuation and offset, on the forward and the backward curve (the matrix method
        and the exponential continuation closed the program: a resize loop of the formula, a matrix of ~1 GB)."""
        data = df_curve()
        backward = np.where(Z < 2 * DECAY, exact_df(Z, DECAY), 0.0) - 0.2               # (flat far away: an offset)
        data.channels.append(Channel(name="Freq. Shift", unit="Hz", data=backward, direction="backward"))
        w = self.show(create_data_window(data))
        w.apply_view_state({"shown": [True, True]})
        APP.processEvents()
        dialog = self.show(ForceDeconvolutionDialog(w))
        dialog.field_amplitude.set_value(DECAY)
        for curve in range(len(dialog.curves)):
            for offset in ("far", "none"):
                for tail in fd.TAILS:
                    for method in fd.METHODS:
                        with self.subTest(curve=curve, offset=offset, tail=tail, method=method):
                            dialog.combo_curve.setCurrentIndex(curve)
                            dialog.combo_offset.setCurrentIndex(dialog.combo_offset.findData(offset))
                            dialog.combo_tail.setCurrentIndex(dialog.combo_tail.findData(tail))
                            dialog.combo_method.setCurrentIndex(dialog.combo_method.findData(method))
                            result = dialog.update_result()
                            APP.processEvents()
                            self.assertIsNotNone(result, dialog.label_result.text())
                            self.assertTrue(np.all(np.isfinite(result.force)))

    def test_refused_against_the_bias(self):
        w = self.show(create_data_window(vstar_curves([0.1])))
        with self.assertRaisesRegex(ValueError, "against Z"):
            ForceDeconvolutionDialog(w)


class PictureTests(_Windows):
    def test_create_window_of_each_picture(self):
        """Each graph and map of the frequency shift deconvolution and KPFM windows has its own Create window, shown
        with the mouse over it only (user's wish): a window of what it shows."""
        w = self.show(create_data_window(df_curve()))
        force = self.show(ForceDeconvolutionDialog(w))
        force.update_result()
        grid, _truth = kpfm_grid()
        g = self.show(create_data_window(grid))
        kpfm = self.show(KPFMDialog(g))
        opened = []
        for dialog in (force, kpfm):
            dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        for plot, kind in ((force.plot_df, SpectrumData), (force.plot_force, SpectrumData),
                           (kpfm.plot_fit, SpectrumData), (kpfm.map, ImageData), (kpfm.plot_profile, SpectrumData)):
            with self.subTest(plot=plot):
                item = plot.plot if plot is kpfm.map else plot.getPlotItem()
                button = plot.create_button
                self.assertFalse(button.isVisible())
                item.mouseHovering = True
                item.updateButtons()
                self.assertTrue(button.isVisible())
                item.mouseHovering = False
                item.updateButtons()
                button.clicked.emit(button)
                self.assertIsInstance(opened[-1], kind)
        self.assertIn("Δf", opened[0].name)


class ShortRangeDialogTests(_Windows):
    def test_off_site_curve_test_and_law_in_the_panel(self):
        """Frequency shift deconvolution (user's wish): the off-site curve chosen among the windows open, the long-range
        Δf drawn, the inflection point test and the Morse force fitted, in the window made."""
        a = 20e-12
        on, off = morse_curves(a)

        def curves(name, y):
            return SpectrumData(name=name, source_path=Path(name), source_format="test",
                                x=Axis(name="Z", unit="m", values=S_NEAR), info={"Comment": f"Fresonancia={F0}Hz\nk= {K} N/m"},
                                channels=[Channel(name="Freq. Shift", unit="Hz", data=y)])

        w_on, w_off = self.show(create_data_window(curves("on.dat", on))), self.show(create_data_window(curves("off.dat", off)))
        dialog = self.show(ForceDeconvolutionDialog(w_on, others=lambda: [w_on, w_off]))
        dialog.field_amplitude.set_value(a)
        dialog.combo_offset.setCurrentIndex(dialog.combo_offset.findData("curve"))
        self.assertEqual([dialog.combo_offsite.itemText(k) for k in range(dialog.combo_offsite.count())],
                         ["off.dat: Freq. Shift"])
        self.assertTrue(dialog.combo_offsite.isVisible() and not dialog.spin_power.isVisible())
        dialog.combo_law.setCurrentIndex(dialog.combo_law.findData("morse"))
        dialog.update_result()
        self.assertIsNotNone(dialog.result.background)
        self.assertEqual(len(dialog.curve_background.getData()[0]), len(dialog.result.z))
        self.assertIn("passed", dialog.label_test.text())
        self.assertIn("Morse: Well depth", dialog.label_law.text())
        self.assertEqual(len(dialog.curve_law.getData()[0]), len(dialog.result.z))
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        dialog.create_window()
        dataset, state = opened[-1]
        names = [c.name for c in dataset.channels]
        self.assertIn("Long-range Δf (subtracted)", names)
        self.assertIn("Morse force (fitted)", names)
        self.assertTrue(state["shown"][names.index("Morse force (fitted)")])
        self.assertIn("Inflection point test", dataset.info)
        dialog.combo_offset.setCurrentIndex(dialog.combo_offset.findData("power"))
        self.assertTrue(dialog.spin_power.isVisible() and not dialog.combo_offsite.isVisible())


class KPFMDialogTests(_Windows):
    def test_sweeps_steps_and_heights(self):
        """KPFM analysis (user's wish): forward and backward compared (the hysteresis), the charging steps (each branch
        its parabola), the profile against the tip height."""
        v = np.linspace(-1.0, 1.0, 201)
        rng = np.random.default_rng(1)
        forward = -1.2 * (v - 0.2) ** 2 - 2 + 0.01 * rng.standard_normal(v.size)
        upper = v > 0.5
        forward[upper] = -1.2 * (v[upper] - 0.35) ** 2 - 1.7 + 0.01 * rng.standard_normal(upper.sum())
        backward = -1.2 * (v - 0.15) ** 2 - 2 + 0.01 * rng.standard_normal(v.size)
        dataset = SpectrumData(name="kpfm.dat", source_path=Path("kpfm.dat"), source_format="test",
                               x=Axis(name="Bias", unit="V", values=v),
                               channels=[Channel(name="Freq. Shift", unit="Hz", data=forward, direction="forward"),
                                         Channel(name="Freq. Shift", unit="Hz", data=backward, direction="backward")])
        w = self.show(create_data_window(dataset))
        w.apply_view_state({"shown": [True, True]})
        dialog = self.show(KPFMDialog(w))
        self.assertEqual(len(dialog.fits), 2)                                  # (both sweeps: two curves)
        self.assertTrue(dialog.check_sweeps.isEnabled())
        dialog.check_sweeps.setChecked(True)
        dialog.check_steps.setChecked(True)
        dialog.update_results()
        self.assertEqual(len(dialog.fits), 1)                                  # one pair
        header, rows = dialog.rows()
        self.assertIn("Hysteresis fwd − bwd (V)", header)
        self.assertAlmostEqual(float(rows[0][header.index("V_CPD backward (V)")]), 0.15, delta=0.02)
        self.assertEqual(rows[0][header.index("Charging steps (V)")], "0.505")
        title = dialog.plot_fit.plotItem.titleLabel.text
        self.assertIn("1 charging step", title)
        self.assertIn("branches V_CPD", title)
        self.assertIn("Hysteresis", dialog.label_summary.text())
        series = SpectrumData(name="series.dat", source_path=Path("s.dat"), source_format="test",
                              x=Axis(name="Bias", unit="V", values=v),
                              channels=[Channel(name=f"Freq. Shift {n}", unit="Hz",
                                                data=-1.2 * (v - vstar) ** 2 - 2.0)
                                        for n, vstar in enumerate((0.1, 0.3, 0.5))])
        w3 = self.show(create_data_window(series))
        w3.apply_view_state({"shown": [True] * 3})
        heights = self.show(KPFMDialog(w3))
        self.assertFalse(heights.check_sweeps.isEnabled())                     # (no backward sweep)
        heights.combo_against.setCurrentIndex(heights.combo_against.findData("height"))
        heights.field_z0.set_value(-50e-12)
        heights.field_dz.set_value(25e-12)
        heights.field_dz.edited.emit(25e-12)
        np.testing.assert_allclose(heights.curve_profile.getData()[0], [-50e-12, -25e-12, 0.0])
        np.testing.assert_allclose(heights.curve_profile.getData()[1], [0.1, 0.3, 0.5], atol=1e-9)
        self.assertEqual(heights.rows()[0][2], "Tip height (m)")
        opened = []
        heights.open_dataset.connect(lambda ds, state: opened.append(ds))
        heights.create_window("each")
        self.assertEqual(opened[-1].x.name, "Tip height")


    def test_one_curve_and_several(self):
        w = self.show(create_data_window(vstar_curves([0.21])))
        dialog = self.show(KPFMDialog(w))
        self.assertIn("V_CPD = 210", dialog.label_summary.text())
        self.assertFalse(dialog.map.isVisible())
        dialog.combo_bias.setCurrentIndex(dialog.combo_bias.findData("tip"))
        dialog.update_results()
        self.assertIn("V_CPD = -210", dialog.label_summary.text())
        values = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
        several = self.show(create_data_window(vstar_curves(values)))
        several.apply_view_state({"shown": [True] * len(values)})
        dialog = self.show(KPFMDialog(several))
        np.testing.assert_allclose(dialog.vcpd(), values, atol=1e-9)
        self.assertEqual(dialog.table.rowCount(), 6)
        self.assertEqual(dialog._map_values()[0].shape, (1, 6))                   # one row, in their order
        dialog.spin_columns.setValue(3)
        np.testing.assert_allclose(dialog._map_values()[0], [[0.0, 0.1, 0.2], [0.3, 0.4, 0.5]], atol=1e-9)
        dialog._map_clicked(1, 2)                                                 # the last curve shown
        self.assertEqual(dialog.selected, 5)
        dialog.map._arrow(0, 1)                                                   # the arrow keys: Up...
        self.assertEqual(dialog.selected, 2)
        dialog.map._arrow(1, 0)                                                   # (the right edge: stays)
        dialog.map._arrow(-1, 0)                                                  # ...Left
        self.assertEqual(dialog.selected, 1)
        dialog._map_clicked(1, 2)
        self.assertIsNotNone(dialog.cut_profile())                                # (two rows: a line cut)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        image = dialog.create_window("map")
        self.assertIsInstance(image, ImageData)
        self.assertEqual([c.name for c in image.channels][:2], ["V_CPD", "σ(V_CPD)"])
        each = dialog.create_window("each")
        np.testing.assert_allclose(each.channels[0].data, values, atol=1e-9)
        curve = dialog.create_window("curve")
        self.assertEqual([c.name for c in curve.channels], ["Δf Freq. Shift 5", "Parabola"])
        self.assertEqual(len(opened), 3)
        self.assertEqual(len(dialog.copy_table().splitlines()), 7)

    def test_grid_and_line(self):
        grid, truth = kpfm_grid()
        w = self.show(create_data_window(grid))
        dialog = self.show(KPFMDialog(w))
        self.assertEqual(w.combo_channel.currentText(), "OC M1 Freq. Shift")    # (shown in its window)
        np.testing.assert_allclose(dialog.vcpd(), truth.ravel(), atol=1e-9)
        places, cut = dialog.cut_profile()                                       # across the two domains
        self.assertAlmostEqual(float(cut[0]), 0.1, places=6)
        self.assertAlmostEqual(float(cut[-1]), 0.3, places=6)
        self.assertEqual(dialog.table.item(0, 0).text(), "Points")                # (a grid: its statistics)
        self.assertEqual(len(dialog.copy_table().splitlines()), 1 + truth.size)
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        image = dialog.create_window("map")
        self.assertEqual((image.x_size, image.y_size), (8e-9, 6e-9))
        np.testing.assert_allclose(image.channels[0].data, truth, atol=1e-9)
        self.assertEqual(dialog.create_window("cut").x.unit, "m")
        line = GridData(name="line.3ds", source_path=Path("line.3ds"), source_format="test",
                        channels=[Channel(name="OC M1 Freq. Shift", unit="Hz", data=grid.channels[1].data[:1])],
                        sweep=Axis(name="Bias", unit="V", values=BIAS), x_size=8e-9, y_size=0.0,
                        line_axis=Axis(name="Distance", unit="m", values=np.linspace(0, 8e-9, 16)))
        lw = self.show(create_data_window(line))
        dialog = self.show(KPFMDialog(lw))
        self.assertEqual(dialog.kind, "line")
        each = dialog.create_window("each")
        self.assertEqual((each.x.name, each.x.unit), ("Distance", "m"))
        np.testing.assert_allclose(each.channels[0].data, truth[0], atol=1e-9)

    def test_files(self):
        folder = Path(tempfile.mkdtemp())
        paths = []
        for n, vstar in enumerate((0.05, 0.15, -0.1)):
            path = folder / f"kpfm_{n:03d}.dat"
            rows = "\n".join(f"{v:.8E}\t{-1.2 * (v - vstar) ** 2 - 2:.8E}" for v in BIAS)
            path.write_text("Experiment\tbias spectroscopy\t\n[DATA]\nBias calc (V)\tOC M1 Freq. Shift (Hz)\n" + rows
                            + "\n")
            paths.append(path)
        dialog = self.show(KPFMDialog(paths=paths))
        np.testing.assert_allclose(dialog.vcpd(), [0.05, 0.15, -0.1], atol=1e-6)
        self.assertEqual(dialog.names, ["kpfm_000", "kpfm_001", "kpfm_002"])
        with self.assertRaisesRegex(ValueError, "no frequency shift"):
            bad = folder / "bad.dat"
            bad.write_text("Experiment\tbias spectroscopy\t\n[DATA]\nBias calc (V)\tCurrent (A)\n0\t1\n1\t2\n")
            KPFMDialog(paths=[bad])


class MainWindowTests(unittest.TestCase):
    def test_menu(self):
        main = main_module.MainWindow()
        main.resize(1200, 800)
        main.show()
        APP.processEvents()
        try:
            actions = main.advanced_menu.actions()
            texts = [a.text() for a in actions]
            force, kpfm_action = texts.index("&Frequency shift deconvolution..."), texts.index("&KPFM analysis...")
            self.assertEqual(kpfm_action, force + 1)                             # together, before the palettes
            self.assertEqual(texts[kpfm_action + 1], "&Magnetic force microscopy...")  # (the SPM modes: + MFM)
            self.assertEqual(texts[kpfm_action + 2], "&Nanomechanical analysis...")  # (+ nanomechanics, user's wish)
            self.assertTrue(actions[force - 1].isSeparator() and actions[kpfm_action + 3].isSeparator())
            self.assertEqual(texts[kpfm_action + 4], "&Miscellaneous")  # (no window needed: synthetic images,
            #                                                                  the palettes...)
            self.assertIsNone(main.force_deconvolution_dialog())                 # no window of curves
            main.add_data_window(df_curve())
            APP.processEvents()
            main._update_advanced_actions()
            self.assertTrue(main.act_force.isEnabled())
            dialog = main.force_deconvolution_dialog()
            self.assertIsInstance(dialog, ForceDeconvolutionDialog)
            dialog.close()
            main.add_data_window(kpfm_grid()[0])
            APP.processEvents()
            dialog = main.kpfm_dialog()
            self.assertIsInstance(dialog, KPFMDialog)
            self.assertEqual(dialog.kind, "grid")
            dialog.close()
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
