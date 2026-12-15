# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Nanomechanical analysis (user's wish): force-curve preparation and contact point, contact
models (Hertz, sphere, cone, DMT, JKR), Oliver–Pharr, adhesion events, polymer models (checked against the exact
worm-like chain), dynamic force spectroscopy, energies, Ting's solution (against its closed form), relaxation, creep,
oscillations, calibration (thermal noise, Sader), force maps — and the windows of the twelve tools."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy import optimize, special

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.nanomech_tools import NANO_TOOLS  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing import nanomechanics as nm  # noqa: E402

REAL = Path("Real file examples")
E, R, NU, K = 1e6, 5e-6, 0.5, 0.1
PC = 1.2e-6  # the contact of the synthetic curves (push coordinate)


def hertz_curve(count: int = 1200, noise: float = 5e-12, seed: int = 1):
    """(Z, force) of a Hertz approach on a soft sample with a cantilever of K: the force solved with the bending
    (F = E*·4/3·√R·(p − p_c − F/k)^3/2), an offset and a tilt added, Z decreasing towards the sample."""
    rng = np.random.default_rng(seed)
    p = np.linspace(0.0, 2e-6, count)
    reduced = E / (1 - NU * NU)

    def force(pp):
        if pp <= PC:
            return 0.0
        return optimize.brentq(lambda f: f - reduced * 4 / 3 * math.sqrt(R) * max(pp - PC - f / K, 0) ** 1.5, 0,
                               K * (pp - PC) + 1e-15)

    f = np.array([force(v) for v in p]) + rng.normal(0, noise, count) + 2e-10 + 1e-5 * p
    return 3e-6 - p, f  # (Z = 3 µm − p: the sample at the smaller Z)


class PreparationTests(unittest.TestCase):
    def test_force_side_baseline_and_contact(self):
        z, f = hertz_curve()
        seg = nm.prepare(z, f, "N", spring=K)
        self.assertEqual(seg.sign, -1.0)                                   # the sample at the smaller Z
        self.assertLess(abs(np.median(seg.force[seg.p < 0.5e-6])), 1e-11)  # offset and tilt gone
        self.assertLess(seg.noise, 1e-11)
        for method in ("threshold", "rov", "fit"):
            self.assertLess(abs(nm.contact_point(seg, method) - PC), 8e-9, method)
        with self.assertRaises(ValueError):
            nm.to_force(f, "m", None, None)                                  # a deflection in m needs k
        force, deflection = nm.to_force(np.array([1.0]), "V", 0.2, 50e-9)
        self.assertAlmostEqual(deflection[0], 50e-9)
        self.assertAlmostEqual(force[0], 1e-8)

    def test_header_values(self):
        info = {"Spring constant": (1.1841, "N/m"), "Deflection sensitivity": (4.499e-08, "m/V")}
        metadata = {"Note": {"RetractVelocity": "5e-07"}, "Thermal": {"Spring Constant:": "27.13 N/m"}}
        self.assertAlmostEqual(nm.header_value(info, metadata, ("spring", "constant"), ("N/m",)), 1.1841)
        self.assertAlmostEqual(nm.header_value(info, metadata, ("sensitivity",), ("m/V",)), 4.499e-08)
        self.assertAlmostEqual(nm.header_value(info, metadata, ("retractvelocity",)), 5e-07)
        self.assertTrue(math.isnan(nm.header_value({}, {}, ("spring",))))


class ContactTests(unittest.TestCase):
    def setUp(self):
        z, f = hertz_curve()
        self.seg = nm.prepare(z, f, "N", spring=K)
        self.xc = nm.contact_point(self.seg, "fit")

    def test_hertz_sphere_and_spectrum(self):
        fit = nm.fit_modulus(self.seg, "paraboloid", {"R": R}, NU, contact=self.xc)
        self.assertAlmostEqual(fit.modulus / E, 1.0, delta=0.01)
        self.assertGreater(fit.r2, 0.999)
        self.assertAlmostEqual(fit.extra["E·√R"], fit.modulus * math.sqrt(R))
        exact = nm.fit_modulus(self.seg, "sphere", {"R": R}, NU, contact=self.xc)  # (δ ≪ R: as Hertz)
        self.assertAlmostEqual(exact.modulus / E, 1.0, delta=0.02)
        depth, modulus = nm.elasticity_spectrum(self.seg, "paraboloid", {"R": R}, NU, fit.contact, smallest=50e-9)
        self.assertAlmostEqual(float(np.median(modulus)) / E, 1.0, delta=0.01)
        limited = nm.fit_modulus(self.seg, "paraboloid", {"R": R}, NU, contact=self.xc, depth_range=(0, 200e-9))
        self.assertLessEqual(limited.depth, 200e-9 + 1e-12)
        k_eff, k_sample = nm.contact_stiffness(self.seg, fit.contact, spring=K)
        self.assertTrue(0 < k_eff < K and k_sample > k_eff)

    def test_cone_and_films(self):
        p = np.linspace(0, 1e-6, 600)
        delta = np.clip(p - 0.5e-6, 0, None)
        force = E / (1 - NU * NU) * 2 / math.pi * math.tan(math.radians(20)) * delta ** 2
        seg = nm.prepare(p, force, "N")                                       # (k unknown: no bending)
        fit = nm.fit_modulus(seg, "cone", {"angle": 20.0}, NU, contact=0.5e-6)
        self.assertAlmostEqual(fit.modulus / E, 1.0, delta=0.005)
        thin = nm.shape_of("paraboloid_bonded", np.array([100e-9]), {"R": R, "h": 1e-6, "nu": NU})
        thick = nm.shape_of("paraboloid", np.array([100e-9]), {"R": R})
        self.assertGreater(thin[0], thick[0])                                 # a hard substrate below: stiffer

    def test_dmt_and_jkr(self):
        reduced, work = E / (1 - NU * NU), 0.05
        depth, force = nm.jkr_branch(reduced, work, R)
        x = 1e-6 + np.linspace(depth.min(), depth.max() * 0.5, 400)[::-1]
        f = np.interp(x - 1e-6, depth, force)
        seg = nm.Segment(z=x + f / K, p=x + f / K, force=f, deflection=f / K, x=x, noise=1e-12, sign=1.0)
        jkr = nm.fit_jkr(seg, {"R": R}, NU)
        self.assertAlmostEqual(jkr.modulus / E, 1.0, delta=0.01)
        self.assertAlmostEqual(jkr.work / work, 1.0, delta=0.01)
        self.assertAlmostEqual(jkr.adhesion, 1.5 * math.pi * work * R, delta=1e-3 * jkr.adhesion)
        dmt = nm.fit_dmt(seg, {"R": R}, NU)
        self.assertGreater(dmt.adhesion, 0)
        self.assertAlmostEqual(nm.surface_energy(dmt.adhesion, R, "jkr"), work, delta=0.02 * work)
        self.assertGreater(nm.tabor(R, work, reduced), 5)                     # soft and sticky: JKR applies

    def test_oliver_pharr(self):
        h = np.linspace(200e-9, 100e-9, 300)
        force = 5e3 * np.clip(h - 100e-9, 0, None) ** 1.4
        seg = nm.Segment(z=h, p=h, force=force, deflection=np.zeros_like(h), x=h, noise=0.0, sign=1.0)
        result = nm.oliver_pharr(seg, 0.0, "berkovich", {}, 0.3)
        self.assertAlmostEqual(result.exponent, 1.4, places=4)
        self.assertAlmostEqual(result.final_depth, 100e-9, delta=0.1e-9)
        stiffness = 5e3 * 1.4 * (100e-9) ** 0.4
        self.assertAlmostEqual(result.stiffness / stiffness, 1.0, places=4)
        hc = 200e-9 - 0.72 * result.force_max / stiffness
        self.assertAlmostEqual(result.contact_depth / hc, 1.0, places=4)
        reduced = math.sqrt(math.pi) * stiffness / (2 * 1.034 * math.sqrt(24.5 * hc * hc))
        self.assertAlmostEqual(result.reduced_modulus / reduced, 1.0, places=4)
        self.assertAlmostEqual(result.hardness, result.force_max / result.area)


class AdhesionPolymerTests(unittest.TestCase):
    def test_adhesion_and_events(self):
        s = np.linspace(0, 400e-9, 2000)  # (from the contact outwards)
        force = np.zeros_like(s)
        force[s < 20e-9] = -2e-9 * (1 - s[s < 20e-9] / 20e-9) + 0.0  # (a non-specific adhesion at the surface)
        for length, top in ((150e-9, 150e-12), (300e-9, 250e-12)):  # (two tethers pulled, each until its rupture)
            stretch = (s > 30e-9) & (s <= length)
            force[stretch] -= top * (s[stretch] - 30e-9) / (length - 30e-9)
        force += np.random.default_rng(2).normal(0, 3e-12, s.size)
        x = 1e-6 - s
        seg = nm.Segment(z=x, p=x, force=force, deflection=np.zeros_like(x), x=x, noise=3e-12, sign=1.0)
        result = nm.adhesion(seg, 1e-6, velocity=1e-6, factor=6.0, smooth=3)
        self.assertAlmostEqual(result.pull_off, 2e-9, delta=0.05e-9)
        self.assertEqual(len(result.events), 2)
        first, second = result.events
        self.assertAlmostEqual(first.distance, 150e-9, delta=2e-9)
        self.assertAlmostEqual(second.distance, 300e-9, delta=2e-9)
        self.assertAlmostEqual(second.force, 250e-12 + 150e-12 * 0 + 0, delta=40e-12)  # (the second tether alone)
        self.assertGreater(second.loading_rate, 0)
        self.assertAlmostEqual(result.detachment, 300e-9, delta=5e-9)

    def test_worm_like_chain_against_the_exact_solution(self):
        """Bouchiat's interpolation against the exact WLC (the ground state of the chain's transfer operator in
        Legendre polynomials; the extension is ⟨cos θ⟩): within 0.4 %, Marko–Siggia off by up to 16 %."""
        def exact(f, size=200):
            index = np.arange(size)
            coupling = (index[:-1] + 1) / np.sqrt((2 * index[:-1] + 1) * (2 * index[:-1] + 3))
            hamiltonian = np.diag(index * (index + 1) / 2.0) - f * (np.diag(coupling, 1) + np.diag(coupling, -1))
            _values, vectors = np.linalg.eigh(hamiltonian)
            ground = vectors[:, 0]
            return float(ground @ (np.diag(coupling, 1) + np.diag(coupling, -1)) @ ground)

        kt, persistence, contour = nm.KB * nm.ROOM_TEMPERATURE, 0.4e-9, 100e-9
        worst = 0.0
        for f in (0.05, 0.3, 1.0, 5.0, 30.0, 200.0):
            u = exact(f, 400 if f > 50 else 150)
            force = nm.wlc_force(np.array([u * contour]), contour, persistence)[0]
            worst = max(worst, abs(force * persistence / kt / f - 1))
        self.assertLess(worst, 0.004)
        x = np.linspace(20e-9, 95e-9, 200)
        data = nm.wlc_force(x, contour, persistence) * (1 + np.random.default_rng(3).normal(0, 0.01, x.size))
        fit = nm.fit_polymer(x, data, "wlc_bouchiat")
        self.assertAlmostEqual(fit.parameters["L"] / contour, 1.0, delta=0.01)
        self.assertAlmostEqual(fit.parameters["P"] / persistence, 1.0, delta=0.05)
        lengths = nm.contour_lengths(x, nm.wlc_force(x, contour, persistence), persistence)
        self.assertLess(np.ptp(lengths), 1e-12)                              # one L for every point
        forces = np.linspace(1e-12, 200e-12, 100)
        fjc = nm.fit_polymer(nm.fjc_extension(forces, 200e-9, 0.8e-9), forces, "fjc")
        self.assertAlmostEqual(fjc.parameters["b"] / 0.8e-9, 1.0, delta=0.01)

    def test_dynamic_force_spectroscopy(self):
        rates = np.logspace(-10, -6, 30)
        bell = nm.fit_dfs(rates, nm.bell_evans_force(rates, 0.5e-9, 0.1), "bell")
        self.assertAlmostEqual(bell.distance / 0.5e-9, 1.0, places=6)
        self.assertAlmostEqual(bell.off_rate / 0.1, 1.0, places=5)
        kt = nm.KB * nm.ROOM_TEMPERATURE
        dhs = nm.fit_dfs(rates, nm.dhs_force(rates, 0.4e-9, 0.05, 20 * kt, 0.5), "dhs_cusp")
        self.assertAlmostEqual(dhs.distance / 0.4e-9, 1.0, places=4)
        self.assertAlmostEqual(dhs.barrier / (20 * kt), 1.0, places=4)
        r, f, spread = nm.bin_by_rate(rates, nm.bell_evans_force(rates, 0.5e-9, 0.1), 5)
        self.assertEqual(len(r), 5)
        with self.assertRaises(ValueError):
            nm.fit_dfs(np.array([1.0, 1.0, 1.0]), np.array([1e-11, 2e-11, 3e-11]))


class ViscoelasticTests(unittest.TestCase):
    def test_ting_against_its_closed_form(self):
        t = np.linspace(0, 2, 401)
        v = 1e-6
        delta = np.where(t <= 1, v * t, v * (2 - t))
        constant, exponent = nm.indenter("paraboloid", {"R": R}, NU)
        elastic = nm.ting_force(t, delta, lambda s: nm.relaxation_integral(s, "elastic", (E,)), constant, exponent)
        self.assertLess(np.max(np.abs(elastic - constant * E * delta ** 1.5)) / elastic.max(), 0.01)  # (as Hertz)
        alpha = 0.2
        power = nm.ting_force(t, delta, lambda s: nm.relaxation_integral(s, "power", (E, alpha)), constant, exponent)
        closed = constant * 1.5 * E * v ** 1.5 * t ** (1.5 - alpha) * special.beta(1 - alpha, 1.5)
        rising = (t <= 1) & (t > 0.02)
        self.assertLess(np.max(np.abs(power[rising] / closed[rising] - 1)), 0.005)
        self.assertLess(power[-1], power[200] * 0.05)                         # (the contact lost at the end)
        noisy = power + np.random.default_rng(4).normal(0, 1e-3 * power.max(), t.size)
        fit = nm.fit_ting(t, delta, noisy, "power", "paraboloid", {"R": R}, NU)
        self.assertAlmostEqual(fit.parameters[0] / E, 1.0, delta=0.02)
        self.assertAlmostEqual(fit.parameters[1], alpha, delta=0.01)

    def test_relaxation_creep_and_oscillations(self):
        t = np.linspace(0, 5, 500)
        constant, exponent = nm.indenter("paraboloid", {"R": R}, NU)
        depth = 500e-9
        modulus = nm.relaxation_modulus(t, "sls", (3e4, 1e4, 0.8))
        params, _data, _fitted, r2 = nm.fit_relaxation(t, modulus * constant * depth ** exponent, depth, "paraboloid",
                                                       {"R": R}, NU, "sls")
        self.assertTrue(np.allclose(params, (3e4, 1e4, 0.8), rtol=1e-4))
        compliance = nm.creep_compliance(t, "sls", (2e4, 5e3, 0.5))
        load = 1e-9
        indentation = (compliance * load / constant) ** (1 / exponent)
        params, _data, _fitted, r2 = nm.fit_creep(t, indentation, load, "paraboloid", {"R": R}, NU, "sls")
        self.assertTrue(np.allclose(params, (2e4, 5e3, 0.5), rtol=1e-3))
        tt = np.linspace(0, 2, 4000)
        frequency, ratio, f_amp, d_amp = nm.oscillation_ratio(tt, 2e-11 * np.sin(2 * np.pi * 5 * tt + 0.3) + 1e-9,
                                                              1e-8 * np.sin(2 * np.pi * 5 * tt) + 5e-7)
        self.assertAlmostEqual(frequency, 5.0, delta=0.01)
        self.assertAlmostEqual(abs(ratio), 2e-3, delta=2e-5)
        self.assertAlmostEqual(float(np.angle(ratio)), 0.3, delta=0.01)
        star = nm.complex_modulus(ratio, frequency, 500e-9, "paraboloid", {"R": R}, NU, drag=0.0)
        self.assertAlmostEqual(star.real, (1 - NU * NU) * ratio.real / (2 * math.sqrt(R * 500e-9)), delta=1.0)
        f = np.array([0.5, 1.0, 3.0, 10.0, 30.0])
        model = nm.damping_model(f, 1e3, 0.2, 1.0)
        e0, alpha, mu, _fitted = nm.fit_damping(f, model)
        self.assertAlmostEqual(e0 / 1e3, 1.0, delta=0.01)
        self.assertAlmostEqual(alpha, 0.2, delta=0.005)


class CalibrationTests(unittest.TestCase):
    def test_thermal_and_sader(self):
        f = np.linspace(1e3, 100e3, 5000)
        psd = nm.sho_psd(f, 1e-26, 50e3, 100.0, 1e-30)
        fit = nm.fit_thermal(f, psd, 300.0, 1.0, (20e3, 80e3))
        self.assertAlmostEqual(fit.resonance / 50e3, 1.0, places=4)
        self.assertAlmostEqual(fit.quality / 100.0, 1.0, places=3)
        self.assertAlmostEqual(fit.spring, nm.KB * 300.0 / (0.5 * math.pi * 1e-26 * 50e3 * 100), delta=fit.spring * 1e-3)
        # a cantilever of 225 × 38 µm resonating at 75 kHz in air (Q 200): about 3 N/m, the circle's Γ corrected
        # by about 1 at its Reynolds number
        k, reynolds, gamma = nm.sader_spring_constant(38e-6, 225e-6, 75e3, 200)
        self.assertAlmostEqual(k, 3.05, delta=0.1)
        self.assertAlmostEqual(abs(nm._omega_rectangle(1e6)), 1.0, delta=0.02)  # (Ω → 1 at large Re)
        sensitivity, r2 = nm.sensitivity_from_slope(np.linspace(0, 1e-6, 400),
                                                    np.clip(np.linspace(0, 1e-6, 400) - 0.5e-6, 0, None) / 40e-9)
        self.assertAlmostEqual(sensitivity, 40e-9, delta=0.5e-9)

    @unittest.skipUnless((REAL / "Nanosurf AFM data" / "thermal.nid").exists(), "example file not present")
    def test_a_thermal_tune_file(self):
        """The resonance and the quality factor of a measured thermal tune (its file: 179.8 kHz, Q 442)."""
        ds = load_file(REAL / "Nanosurf AFM data" / "thermal.nid")[0]
        fit = nm.fit_thermal(ds.x.values, ds.channels[1].data ** 2, 313.15, 0.817, (114e3, 266e3))  # (its fit)
        self.assertAlmostEqual(fit.resonance, 179.8e3, delta=0.2e3)
        self.assertAlmostEqual(fit.quality, 442, delta=3)


class ForceMapTests(unittest.TestCase):
    def test_map_of_synthetic_curves(self):
        z, _f = hertz_curve(400, noise=2e-12)
        rows, cols = 3, 4
        cube = np.zeros((rows, cols, z.size))
        moduli = np.linspace(0.5e6, 2e6, rows * cols).reshape(rows, cols)
        for r in range(rows):
            for c in range(cols):
                p = 3e-6 - z
                cube[r, c] = moduli[r, c] / (1 - NU * NU) * 4 / 3 * math.sqrt(R) * np.clip(p - PC, 0, None) ** 1.5
        maps = nm.map_analysis(z, cube, cube[..., ::-1][..., ::-1] - 1e-10 * (cube > 0), "N",
                               {"spring": None, "geometry": {"R": R}, "nu": NU, "force_range": (0.05, 0.95)})
        self.assertTrue(np.allclose(maps["modulus"], moduli, rtol=0.02))
        self.assertTrue(np.allclose(maps["height"], 3e-6 - PC, atol=5e-9))
        self.assertTrue(np.all(maps["r2"] > 0.999))
        self.assertTrue(np.allclose(maps["adhesion"], 1e-10, rtol=0.05))


# ============================================================================ the windows
class PanelTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1300, 800)
        self.main.show()
        APP.processEvents()
        self.opened = []
        self.main._open_from_fft = lambda dataset, state: self.opened.append((dataset, state))

    def tearDown(self):
        for widget in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(widget, QtWidgets.QDialog):
                widget.close()
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def add(self, dataset):
        window = self.main.add_data_window(dataset)
        APP.processEvents()
        return window.widget()

    def force_curve(self):
        z, f = hertz_curve(800)
        retract = f.copy()
        retract[(3e-6 - z) < PC] -= 0.0  # (no adhesion)
        source = Path("synthetic.force")
        return SpectrumData(name="synthetic.force", source_path=source, source_format="test",
                            channels=[Channel(name="Vertical deflection", unit="N", data=f, direction="forward"),
                                      Channel(name="Height", unit="m", data=z, direction="forward"),
                                      Channel(name="Vertical deflection", unit="N", data=retract[::-1],
                                              direction="backward", x=z[::-1])],
                            info={"Spring constant": (K, "N/m")}, x=Axis(name="Z", unit="m", values=z))

    def test_menu_and_greying(self):
        main = self.main
        self.assertEqual(main.nanomech_menu.title(), "&Nanomechanical analysis...")
        texts = [a.text().replace("&", "") for a in main.nanomech_menu.actions() if not a.isSeparator()]
        self.assertEqual(texts, ["Force curve conversion...", "Cantilever calibration...", "Elastic modulus...",
                                 "Unloading analysis (Oliver–Pharr)...", "Adhesion and unbinding events...",
                                 "Polymer stretching (WLC / FJC)...", "Dynamic force spectroscopy...",
                                 "Energy dissipation...", "Viscoelastic fit (Ting)...", "Stress relaxation and creep...",
                                 "Microrheology (oscillations)...", "Force volume maps..."])
        self.add(self.force_curve())
        main._update_advanced_actions()
        enabled = {k for k, a in main.nanomech_actions.items() if a.isEnabled()}
        self.assertEqual(enabled, {"conversion", "calibration", "modulus", "unloading", "adhesion", "polymer", "dfs",
                                   "energy", "ting"})
        t = np.linspace(0, 1, 100)
        self.add(SpectrumData(name="hold", source_path=Path("h"), source_format="test",
                              channels=[Channel(name="Force", unit="N", data=1e-9 * np.exp(-t))],
                              x=Axis(name="Time", unit="s", values=t)))
        main._update_advanced_actions()
        enabled = {k for k, a in main.nanomech_actions.items() if a.isEnabled()}
        self.assertEqual(enabled, {"calibration", "dfs", "relaxation", "microrheology"})
        self.assertIsNone(main.nanomech_dialog("modulus"))                    # (not a force curve: refused)

    def test_force_curve_tools(self):
        main = self.main
        widget = self.add(self.force_curve())
        for key in ("conversion", "modulus", "energy", "unloading", "adhesion"):
            panel = main.nanomech_dialog(key, widget)
            self.assertIsNotNone(panel, key)
            APP.processEvents()
            self.assertTrue(panel.result_rows, f"{key}: {panel.label_results.text()}")
            panel.create_window()
            self.assertTrue(self.opened, key)
            panel.close()
        panel = main.nanomech_dialog("modulus", widget)
        rows = dict(panel.result_rows)
        self.assertTrue(rows["Young's modulus E"].endswith("kPa") or rows["Young's modulus E"].endswith("MPa"))
        value = float(rows["Young's modulus E"].split()[0]) * (1e3 if "kPa" in rows["Young's modulus E"] else 1e6)
        self.assertAlmostEqual(value / E, 1.0, delta=0.02)                    # (the spring constant from the file)
        dataset, _state = self.opened[-1] if self.opened else (None, None)
        self.assertIsNotNone(dataset)
        self.opened.clear()
        panel.all_windows()                                                   # every window of curves alike
        dataset, state = self.opened[-1]
        self.assertEqual(dataset.channels[0].name, "Young's modulus")
        self.assertEqual(len(dataset.x.values), 1)
        panel.close()

    def test_time_curves_and_ruptures(self):
        main = self.main
        t = np.linspace(0, 5, 400)
        constant, exponent = nm.indenter("paraboloid", {"R": 20e-9}, 0.5)
        force = nm.relaxation_modulus(t, "sls", (3e4, 1e4, 0.8)) * constant * (500e-9) ** exponent
        hold = self.add(SpectrumData(name="hold", source_path=Path("h"), source_format="test",
                                     channels=[Channel(name="Force", unit="N", data=force)],
                                     x=Axis(name="Time", unit="s", values=t)))
        panel = main.nanomech_dialog("relaxation", hold)
        APP.processEvents()
        panel.combo_model.setCurrentIndex(panel.combo_model.findData("sls"))
        panel.tip.radius.setValue(20.0)
        panel.tip.nu.setValue(0.5)
        panel.spin_depth.setValue(500.0)
        panel.update_result()
        rows = dict(panel.result_rows)
        self.assertEqual(rows["τ"], "800 ms")
        panel.close()
        windows = []
        for frequency in (1.0, 4.0):
            tt = np.linspace(0, 3, 3000)
            windows.append(self.add(SpectrumData(
                name=f"osc {frequency}", source_path=Path("o"), source_format="test",
                channels=[Channel(name="Force", unit="N", data=1e-11 * np.sin(2 * np.pi * frequency * tt + 0.2)),
                          Channel(name="Indentation", unit="m", data=1e-8 * np.sin(2 * np.pi * frequency * tt))],
                x=Axis(name="Time", unit="s", values=tt))))
        panel = main.nanomech_dialog("microrheology", windows[0])
        panel.combo_kind.setCurrentIndex(panel.combo_kind.findData("indentation"))
        panel.update_result()
        self.assertEqual(sum(1 for name, _v in panel.result_rows if "(osc" in name), 2)
        panel.create_window()
        dataset, _state = self.opened[-1]
        self.assertEqual([c.name for c in dataset.channels], ["Storage modulus E′", "Loss modulus E″", "Loss tangent"])
        panel.close()
        rates = np.logspace(-10, -7, 30)
        ruptures = self.add(SpectrumData(name="ruptures", source_path=Path("r"), source_format="test",
                                         channels=[Channel(name="Rupture force", unit="N",
                                                           data=nm.bell_evans_force(rates, 0.5e-9, 0.1))],
                                         x=Axis(name="Loading rate", unit="N/s", values=rates)))
        panel = main.nanomech_dialog("dfs", ruptures)
        self.assertEqual(dict(panel.result_rows)["Distance x_β"], "500 pm")
        panel.close()

    def test_calibration_and_force_map(self):
        main = self.main
        f = np.linspace(1e3, 100e3, 3000)
        spectrum = self.add(SpectrumData(name="thermal", source_path=Path("t"), source_format="test",
                                         channels=[Channel(name="PSD", unit="m²/Hz",
                                                           data=nm.sho_psd(f, 1e-26, 50e3, 100.0, 1e-30))],
                                         x=Axis(name="Frequency", unit="Hz", values=f)))
        panel = main.nanomech_dialog("calibration", spectrum)
        self.assertEqual(panel.tabs.currentIndex(), 1)                        # the thermal noise
        panel.combo_factor.setCurrentIndex(panel.combo_factor.findData("none"))
        panel.spin_temperature.setValue(300.0 - 273.15)
        panel.update_result()
        expected = nm.KB * 300.0 / (0.5 * math.pi * 1e-26 * 50e3 * 100)
        self.assertEqual(dict(panel.result_rows)["Resonance f₀"], "50 kHz")
        panel.use_result()                                                    # the tools' spring constant now
        self.assertAlmostEqual(main.settings.value("nanomech/common/spring", type=float) / expected, 1.0, delta=1e-3)
        panel.tabs.setCurrentIndex(2)
        panel.update_result()
        self.assertIn("Spring constant k", dict(panel.result_rows))
        panel.close()
        z, _f = hertz_curve(300, noise=2e-12)
        p = 3e-6 - z
        cube = np.repeat((E / (1 - NU * NU) * 4 / 3 * math.sqrt(R) * np.clip(p - PC, 0, None) ** 1.5)[None, None],
                         6, axis=0).repeat(5, axis=1)
        grid = self.add(GridData(name="map", source_path=Path("m"), source_format="test",
                                 channels=[Channel(name="Vertical deflection", unit="N", data=cube, direction="forward"),
                                           Channel(name="Vertical deflection", unit="N", data=cube.copy(),
                                                   direction="backward")],
                                 sweep=Axis(name="Z", unit="m", values=z), x_size=1e-6, y_size=1.2e-6))
        main._update_advanced_actions()
        self.assertTrue(main.nanomech_actions["forcemap"].isEnabled())
        panel = main.nanomech_dialog("forcemap", grid)
        panel.spin_k.setValue(0.0)
        panel.tip.radius.setValue(R / 1e-9)
        panel.tip.nu.setValue(NU)
        panel.update_result()
        self.assertTrue(np.allclose(panel.maps["modulus"], E, rtol=0.02))
        panel.create_window()
        image, _state = self.opened[-1]
        self.assertEqual(len(image.channels), len(nm.MAP_QUANTITIES))
        self.assertEqual(image.shape, (6, 5))
        panel.close()

    @unittest.skipUnless((REAL / "Asylum Research" / "fmt-igor-fd_U3_3_p10004.ibw").exists(), "example file absent")
    def test_a_measured_force_curve(self):
        """A force curve of a soft sample: the tools all give their results (the spring constant from the file)."""
        main = self.main
        widget = self.add(load_file(REAL / "Asylum Research" / "fmt-igor-fd_U3_3_p10004.ibw")[0])
        for key in ("conversion", "modulus", "unloading", "adhesion", "polymer", "energy"):
            panel = main.nanomech_dialog(key, widget)
            APP.processEvents()
            self.assertTrue(panel.result_rows, f"{key}: {panel.label_results.text()}")
            if key == "modulus":
                self.assertEqual(panel.spin_k.value(), 0.31451)
                self.assertEqual(panel.combo_curve.currentData(), "Force")
            panel.close()


if __name__ == "__main__":
    unittest.main()
