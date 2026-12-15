# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Programming interface (user's wish): the blocks (the program's tools, numbers, texts, lists,
decisions, loops, subroutines, the front panel), routines (wires, checks, files), runs on many files (branches not
taken, errors caught, files skipped, values collected across files), the editor (blocks dragged, wires drawn with the
mouse, the diagrams of loops) and its menu."""

from __future__ import annotations

import csv
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.core.session import write_data_file  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui import routine_blocks as blocks  # noqa: E402
from yispm.gui import routine_editor as editor_module  # noqa: E402
from yispm.gui import routine_logic as logic  # noqa: E402
from yispm.gui.routine_engine import EXAMPLES, Routine, RoutineError, files_of, run  # noqa: E402
from yispm.io.registry import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


def setUpModule():
    """No dialog may wait for an answer in these tests (a question asked: the test fails instead of hanging)."""
    def refuse(*_args, **_kwargs):
        raise AssertionError("a dialog asked a question")

    for name in ("question", "warning", "information"):
        patcher = mock.patch.object(QtWidgets.QMessageBox, name, side_effect=refuse)
        patcher.start()
        unittest.addModuleCleanup(patcher.stop)


def tilted_image(name: str = "scan", tilt: float = 0.02) -> ImageData:
    yy, xx = np.mgrid[0:48, 0:64]
    z = 1e-10 * (tilt * xx + 0.01 * yy + 0.3 * np.sin(xx / 3) * np.cos(yy / 4))
    return ImageData(name=name, source_path=Path(f"{name}.sxm"), source_format="test", x_size=64e-9, y_size=48e-9,
                     channels=[Channel(name="Z", unit="m", data=z, direction="forward"),
                               Channel(name="Current", unit="A", data=z * 1e3, direction="forward")],
                     info={"Bias": (0.5, "V")})


def lattice_image() -> ImageData:
    n, a = 96, 6.0
    yy, xx = np.mgrid[0:n, 0:n] * 1.0
    z = (np.cos(2 * np.pi * xx / a) + np.cos(2 * np.pi * (0.5 * xx + 0.866 * yy) / a)
         + np.cos(2 * np.pi * (-0.5 * xx + 0.866 * yy) / a)) * 1e-11 + 1e-12 * xx
    return ImageData(name="lattice", source_path=Path("l.sxm"), source_format="test", x_size=24e-9, y_size=24e-9,
                     channels=[Channel(name="Z", unit="m", data=z, direction="forward")])


def spectra() -> SpectrumData:
    v = np.linspace(-0.1, 0.1, 201)
    y = 1e-9 * (1 + 0.2 * v + 3 * np.exp(-((v - 0.02) / 0.01) ** 2))
    return SpectrumData(name="sts", source_path=Path("sts.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=v),
                        channels=[Channel(name="dI/dV", unit="S", data=y), Channel(name="dI/dV", unit="S", data=1.1 * y)])


def gap_curve() -> SpectrumData:
    """A Dynes gap spectrum (Δ = 1.2 meV)."""
    from yispm.processing import gap

    x = np.linspace(-0.006, 0.006, 241)
    function = gap.gap_function(gap.GapSetup(), x, np.ones_like(x))
    values = dict(zip(function.names, function.initialize(x, np.ones_like(x))))
    values.update({"Δ": 1.2e-3, "Γ": 5e-5, "G0": 1e-9, "G1": 0.0})
    y = np.asarray(function.evaluate(x, [values[n] for n in function.names]), dtype=float)
    return SpectrumData(name="gap", source_path=Path("g.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=x), channels=[Channel(name="dI/dV", unit="S", data=y)])


def grid() -> GridData:
    v = np.linspace(-0.1, 0.1, 41)
    data = (1 + 20 * v ** 2)[None, None, :] * np.ones((12, 14, 1)) + 0.01 * np.random.default_rng(1).random((12, 14,
                                                                                                             41))
    return GridData(name="cits", source_path=Path("cits.3ds"), source_format="test",
                    sweep=Axis(name="Bias", unit="V", values=v), x_size=14e-9, y_size=12e-9,
                    channels=[Channel(name="dI/dV", unit="S", data=data)])


def write_images(folder: Path, count: int = 3) -> list[Path]:
    paths = []
    for index in range(count):
        path = folder / f"scan{index + 1}.yidata"
        write_data_file(path, tilted_image(f"scan{index + 1}", 0.02 * (index + 1)))
        paths.append(path)
    return paths


def wire(routine: Routine, *links) -> None:
    for source, output, target, input_name in links:
        routine.connect(source.id, output, target.id, input_name)


def body(kind: str, build) -> dict:
    """A loop's (or subroutine's) diagram: its default ends, unwired, then ``build(diagram, start, end)``."""
    diagram = Routine.from_dict(logic.default_body(kind), kind="sub" if kind == "sub" else "loop")
    for w in list(diagram.wires):
        diagram.disconnect(w)
    for node in [n for n in diagram.nodes.values() if n.block not in ("loop_iteration", "loop_next", "sub_input",
                                                                      "sub_output")]:
        diagram.remove(node.id)
    build(diagram, diagram.nodes[1], diagram.nodes[2])
    return diagram.to_dict()


# ---------------------------------------------------------------- blocks
class BlockTests(unittest.TestCase):
    def test_catalogue(self):
        self.assertGreaterEqual(len(blocks.BLOCKS), 150)
        for key, block in blocks.BLOCKS.items():
            with self.subTest(block=key):
                self.assertIn(block.category, blocks.CATEGORIES)
                self.assertEqual(block.checked(block.defaults()), block.defaults())     # (defaults valid)
                for port in (*block.inputs, *block.outputs):
                    self.assertTrue(all(t in blocks.TYPES for t in port.types))
                self.assertEqual(len({p.name for p in block.inputs}), len(block.inputs))
        for category in ("Inputs", "Front panel", "Structures", "Decisions", "Numbers", "Text", "Lists", "Image "
                         "processing", "Corrections", "Masks", "Geometry", "Fourier", "Analysis", "Curves",
                         "Fitting & peaks", "Grids", "Advanced", "Outputs", "Probes"):
            self.assertTrue(any(b.category == category for b in blocks.BLOCKS.values()), category)
        loop = blocks.BLOCKS["for_loop"]
        a, b = loop.defaults(), loop.defaults()
        self.assertIsNot(a["body"], b["body"])                                               # (each loop its own)
        self.assertEqual(blocks.BLOCKS["gaussian"].checked({"x": 1e9})["x"], 500.0)

    def test_every_block_runs_on_its_data(self):
        out = Path(tempfile.mkdtemp())
        image, curve, cits = tilted_image(), spectra(), grid()
        mask = blocks.with_values(image, (image.channels[0].data > 0).astype(float), "mask", unit="", name="Mask")
        zz = np.linspace(0.3e-9, 2e-9, 150)
        df = SpectrumData(name="df", source_path=Path("d.dat"), source_format="test",
                          x=Axis(name="Z", unit="m", values=zz),
                          channels=[Channel(name="Frequency shift", unit="Hz", data=-2.0 * (0.3e-9 / zz) ** 2)])
        vb = np.linspace(-1, 1, 41)
        kpfm = SpectrumData(name="kp", source_path=Path("k.dat"), source_format="test",
                            x=Axis(name="Bias", unit="V", values=vb),
                            channels=[Channel(name="Frequency shift", unit="Hz", data=-3 * (vb - 0.2) ** 2 - 1)])
        samples = {blocks.IMAGE: image, blocks.CURVES: curve, blocks.GRID: cits, blocks.NUMBER: 2.0,
                   blocks.VALUES: {"Mean": (1.0, "m"), "RMS": (2.0, "m")}, blocks.BOOL: True, blocks.TEXT: "abc",
                   blocks.LIST: [image, image], blocks.ANY: 3.0}
        special = {"force_deconvolution": {"Curves": df}, "kpfm": {"Curves": kpfm},
                   "list_statistics": {"List": [1.0, 2.0, 4.0]}, "list_to_curve": {"Y": [1.0, 2.0, 3.0]},
                   "fill_mask": {"Image": image, "Mask": mask}, "level_outside_mask": {"Image": image, "Mask": mask},
                   "apply_mask": {"Image": image, "Mask": mask}, "mask_coverage": {"Mask": mask},
                   "mask_combine": {"A": mask, "B": mask}, "item": {"List": [1.0, 2.0]},
                   "default_on_error": {"Data": blocks.Failure("boom"), "Fallback": 5.0},
                   "skip_if": {"Condition": False}, "stop_if": {"Condition": False}, "text_to_number": {"Text": "5 nm"},
                   "gpa": {"Image": lattice_image()}, "lawler_fujita": {"Image": lattice_image()},
                   "unrotate": {"Image": lattice_image()}, "formula": {"A": 2.0}, "format_text": {"A": 1.5},
                   "gap_fit": {"Curves": gap_curve()}, "kondo_fit": {"Curves": gap_curve()}}
        header_file = sf.write_nanonis_dat(out / "spectrum.dat")  # (the blocks reading a file's header lines)
        special.update({"header_lines": {"File": header_file}, "header_value": {"File": header_file}})
        state = blocks.RunState(path=out / "source.sxm", count=1, open_window=lambda d: None, log=lambda t: None)
        skipped = {"files", "read_image", "read_curves", "read_grid", "channels", "file_info"}
        for key, block in blocks.BLOCKS.items():
            if block.run is None or block.structure or key in skipped:
                continue
            params = block.defaults()
            params.update({k: str(out) for k in ("folder",) if k in params})
            params.update({k: str(out / f"{key}.csv") for k in ("path",) if k in params})
            inputs = special.get(key) or {p.name: samples[p.types[0]] for p in block.inputs if not p.optional}
            with self.subTest(block=key):
                state.node_id = 1
                result = block.run(inputs, params, state) or {}
                for port in block.outputs:
                    value = result.get(port.name, blocks.INACTIVE)
                    if value is not blocks.INACTIVE and port.types[0] != blocks.ANY:
                        self.assertTrue(blocks.accepts(port.types, value), (key, port.name))
                if block.finish is not None:
                    block.finish(params, state, 1)
        self.assertTrue(all(Path(p).exists() for p in state.written))
        self.assertGreaterEqual(len(state.written), 8)
        self.assertTrue(any(p.suffix == ".stl" for p in state.written))
        self.assertTrue(any(p.suffix == ".gif" for p in state.written))

    def test_the_tools_are_the_programs(self):
        from yispm.processing.image import apply_history

        image = tilted_image()
        out = blocks.BLOCKS["plane"].run({"Image": image}, {}, blocks.RunState())["Image"]
        np.testing.assert_allclose(out.channels[0].data, apply_history(image.channels[0].data, ["plane"]))
        self.assertEqual(out.channels[0].meta["Steps"], ["plane"])
        cropped = blocks.BLOCKS["crop"].run({"Image": image}, {"left": 0.0, "top": 0.0, "width": 50.0,
                                                               "height": 50.0}, blocks.RunState())["Image"]
        self.assertEqual(cropped.channels[0].data.shape, (24, 32))
        self.assertAlmostEqual(cropped.x_offset, -16e-9)
        values = blocks.BLOCKS["statistics"].run({"Image": out}, {}, blocks.RunState())["Values"]
        self.assertAlmostEqual(values["Mean"][0] / 1e-10, 0.0, places=6)
        local = blocks.BLOCKS["local_fit"]
        params = local.checked({"kind": "plane", "left": 0.0, "top": 0.0, "width": 100.0, "height": 100.0})
        whole = local.run({"Image": image}, params, blocks.RunState())["Image"]
        np.testing.assert_allclose(whole.channels[0].data, out.channels[0].data, atol=1e-20)  # (the whole: a plane)

    def test_formulas_are_read_never_run(self):
        tree = logic.formula("sqrt(a^2 + b^2) if a > 0 else -1", ("a", "b"))
        self.assertAlmostEqual(logic.evaluate(tree, {"a": 3.0, "b": 4.0}), 5.0)
        self.assertEqual(float(logic.evaluate(tree, {"a": -3.0, "b": 4.0})), -1.0)
        for bad in ("__import__('os')", "a.__class__", "open('x')", "[1, 2]", "a; b", "lambda: 1", "'text'", "c"):
            with self.subTest(formula=bad), self.assertRaises(ValueError):
                logic.formula(bad, ("a", "b"))
        image = tilted_image()
        out = blocks.BLOCKS["formula_image"].run({"A": image, "C": 2.0}, {"expression": "A * c - 1e-10", "unit": "",
                                                                          "name": "twice"}, blocks.RunState())["Image"]
        np.testing.assert_allclose(out.channels[0].data, image.channels[0].data * 2 - 1e-10)
        self.assertEqual(logic.format_text("{file}: {a:.3g} nm", {"file": "x", "a": 1.23456}), "x: 1.23 nm")
        with self.assertRaises(ValueError):
            logic.format_text("{nope}", {"a": 1})
        self.assertTrue(logic.text_matches("A26_dIdV.sxm", "*didv*", "wildcard"))
        self.assertFalse(logic.text_matches("Topo", "dI", "contains"))
        self.assertEqual(logic._range({}, {"start": 0.0, "stop": 1.0, "step": 0.25}, None)["List"],
                         [0.0, 0.25, 0.5, 0.75, 1.0])


# ---------------------------------------------------------------- fits with starting values
def model_curve(function, x, given: dict, name="dI/dV", unit="S") -> SpectrumData:
    """Curves made by ``function`` with the parameters ``given`` (the others: as Initialize finds them on a flat curve)."""
    names = list(function.names)
    values = dict(zip(names, function.initialize(x, np.ones_like(x))))
    values.update(given)
    y = np.asarray(function.evaluate(x, [values[n] for n in names]), dtype=float)
    return SpectrumData(name="model", source_path=Path("m.dat"), source_format="test",
                        x=Axis(name="Bias", unit="V", values=x), channels=[Channel(name=name, unit=unit, data=y)])


class FitTests(unittest.TestCase):
    def fit(self, key: str, curves, **params) -> dict:
        block = blocks.BLOCKS[key]
        return block.run({"Curves": curves}, block.checked({**block.defaults(), **params}), blocks.RunState())

    def test_starting_values_typed(self):
        from yispm.gui.routine_fits import parse_assignments

        names = ["Δ", "Γ", "T", "G0"]
        self.assertEqual(parse_assignments("Δ = 1.2 meV; Gamma = 0.1 meV\n t = 4.2", names),
                         {"Δ": 1.2e-3, "Γ": 1e-4, "T": 4.2})
        with self.assertRaises(ValueError) as caught:
            parse_assignments("nope = 1", names)
        self.assertIn("Δ, Γ, T, G0", str(caught.exception))
        with self.assertRaises(ValueError):
            parse_assignments("Δ = lots", names)
        with self.assertRaises(ValueError):
            parse_assignments("Δ 1", names)

    def test_library_and_custom_fits(self):
        from yispm.processing.nonlinear import FUNCTIONS

        x = np.linspace(-0.05, 0.05, 301)
        curves = model_curve(FUNCTIONS["Gauss"], x, {"y0": 5e-10, "xc": 0.01, "w": 0.008, "A": 2e-11})
        out = self.fit("nonlinear_fit", curves, function="Gauss", starting="xc = 7 mV")
        values = out["Values"]
        self.assertAlmostEqual(values["xc"][0], 0.01, places=6)
        self.assertEqual(values["xc"][1], "V")
        self.assertAlmostEqual(values["w"][0], 0.008, places=6)
        self.assertGreater(values["R²"][0], 0.999999)
        np.testing.assert_allclose(out["Curves"].channels[0].data, curves.channels[0].data, rtol=1e-6)
        fixed = self.fit("nonlinear_fit", curves, function="Gauss", fixed="y0 = 4e-10")["Values"]
        self.assertEqual(fixed["y0"][0], 4e-10)                                             # (kept at its value)
        part = self.fit("nonlinear_fit", curves, function="Gauss", start="0 V", end="50 mV")
        self.assertEqual(len(part["Curves"].x.values), int(np.sum((x >= 0) & (x <= 0.05))))  # (the range fitted)
        two = SpectrumData(name="two", source_path=Path("t.dat"), source_format="test", x=curves.x,
                           channels=[curves.channels[0], Channel(name="other", unit="S", data=curves.channels[0].data * 2)])
        both = self.fit("nonlinear_fit", two, function="Gauss", which="each")
        self.assertIn("other: xc", both["Values"])
        self.assertEqual(len(both["Curves"].channels), 2)
        custom = self.fit("custom_fit", curves, formula="y0 + A*exp(-((x - c)/w)^2)",
                          starting="c = 9 mV; w = 6 mV")["Values"]
        self.assertAlmostEqual(custom["c"][0], 0.01, places=6)
        with self.assertRaises(ValueError):
            self.fit("custom_fit", curves, formula="2*x")                                    # (no parameter)
        with self.assertRaises(ValueError) as caught:
            self.fit("nonlinear_fit", curves, function="Gauss", starting="bogus = 1")
        self.assertIn("y0, xc, w, A", str(caught.exception))

    def test_force_gap_and_kondo_fits(self):
        from yispm.processing import gap, kondo
        from yispm.processing.force_curves import FD_FUNCTIONS

        hertz = FD_FUNCTIONS["Hertz: sphere"]
        z = np.linspace(-20e-9, 5e-9, 200)
        force = model_curve(hertz, z, {"x0": 0.0, "y0": 0.0, "E": 1e9, "ν": 0.3, "R": 20e-9}, "Force", "N")
        values = self.fit("force_fit", force, function="Hertz: sphere", fixed="nu = 0.3; R = 20 nm; x0 = 0",
                          starting="E = 0.5e9")["Values"]
        self.assertAlmostEqual(values["E"][0] / 1e9, 1.0, places=3)
        x = np.linspace(-0.006, 0.006, 241)
        dynes = gap.gap_function(gap.GapSetup(), x, np.ones_like(x))
        spectrum = model_curve(dynes, x, {"Δ": 1.2e-3, "Γ": 5e-5, "G0": 1e-9, "G1": 0.0})
        values = self.fit("gap_fit", spectrum, starting="Delta = 1 meV")["Values"]
        self.assertAlmostEqual(values["Δ"][0], 1.2e-3, places=7)
        self.assertEqual(values["Δ"][1], "eV")
        self.assertEqual(values["T"][0], 4.2)                                                # (fixed at first: as set)
        freed = self.fit("gap_fit", spectrum, starting="Delta = 1 meV", free="V0")["Values"]
        self.assertNotEqual(freed["V0 error"][0], 0.0)                                      # (fitted, not fixed)
        fano = kondo.kondo_function(kondo.KondoSetup(), x * 5, np.ones_like(x))
        resonance = model_curve(fano, x * 5, {"E_K": 2e-3, "Γ": 4e-3, "q": 1.0, "A": 1e-10, "G0": 1e-9, "G1": 0.0})
        values = self.fit("kondo_fit", resonance, starting="E_K = 1.5 mV; Gamma = 5 mV")["Values"]
        self.assertAlmostEqual(values["E_K"][0], 2e-3, places=6)
        self.assertGreater(values["R²"][0], 0.9999)

    def test_the_gap_fit_example(self):
        """Programming interface ▸ Example routines ▸ Superconducting gap fit of every spectrum: three spectra of
        different gaps fitted, a table of their parameters, their fitted curves, Δ against the file."""
        from yispm.processing import gap

        folder = Path(tempfile.mkdtemp())
        x = np.linspace(-0.006, 0.006, 241)
        dynes = gap.gap_function(gap.GapSetup(), x, np.ones_like(x))
        paths = []
        for k, delta in enumerate((0.8e-3, 1.2e-3, 1.6e-3)):
            path = folder / f"sts{k + 1}.yidata"
            write_data_file(path, model_curve(dynes, x, {"Δ": delta, "Γ": 5e-5, "G0": 1e-9, "G1": 0.0}))
            paths.append(path)
        routine = EXAMPLES["Superconducting gap fit of every spectrum"]()
        self.assertTrue(any(n.block == "note" for n in routine.nodes.values()))
        shown, told = [], []
        report = run(routine, selected=lambda: paths, open_window=shown.append, log=told.append)
        self.assertEqual((report.done, report.failed), (3, []))
        table = next(n.id for n in routine.nodes.values() if n.block == "table")
        np.testing.assert_allclose([row["Δ"][0] for row in report.tables[table]], [0.8e-3, 1.2e-3, 1.6e-3], rtol=1e-3)
        results = folder / "YiSPM results"
        self.assertTrue((results / "routine table.csv").exists())
        self.assertEqual(sorted(p.name for p in results.glob("sts*_gap fit.txt")),
                         ["sts1_gap fit.txt", "sts2_gap fit.txt", "sts3_gap fit.txt"])
        self.assertTrue((results / "gap against the file.txt").exists())
        self.assertEqual(len(shown), 1)                                                      # (once, at the end)
        np.testing.assert_allclose(shown[0].channels[0].data, [0.8e-3, 1.2e-3, 1.6e-3], rtol=1e-3)
        self.assertEqual(len([m for m in told if m.startswith("[Δ]")]), 3)                   # (the probe, each file)

    def test_a_fit_in_a_routine(self):
        from yispm.processing.nonlinear import FUNCTIONS

        folder = Path(tempfile.mkdtemp())
        x = np.linspace(-0.05, 0.05, 201)
        paths = []
        for k, centre in enumerate((0.0, 0.01, 0.02)):
            path = folder / f"peak{k}.yidata"
            write_data_file(path, model_curve(FUNCTIONS["Lorentz"], x, {"y0": 1e-10, "xc": centre, "w": 0.01,
                                                                         "A": 1e-11}))
            paths.append(path)
        routine = Routine()
        files = routine.add("files", params={"source": "list", "files": [str(p) for p in paths]})
        read = routine.add("read_curves")
        fit = routine.add("nonlinear_fit", params={"function": "Lorentz", "starting": "w = 8 mV"})
        table = routine.add("table", params={"path": str(folder / "fits.csv")})
        wire(routine, (files, "File", read, "File"), (read, "Curves", fit, "Curves"), (fit, "Values", table,
                                                                                         "Values A"))
        report = run(routine)
        self.assertEqual(report.done, 3)
        centres = [row["xc"][0] for row in report.tables[table.id]]
        np.testing.assert_allclose(centres, [0.0, 0.01, 0.02], atol=1e-7)


# ---------------------------------------------------------------- routines
class RoutineTests(unittest.TestCase):
    def test_wires(self):
        routine = Routine()
        files, read, plane, stats = (routine.add(k) for k in ("files", "read_image", "plane", "statistics"))
        routine.connect(files.id, "File", read.id, "File")
        with self.assertRaises(RoutineError) as caught:
            routine.connect(files.id, "File", plane.id, "Image")                            # (a file: not an image)
        self.assertIn("cannot go into", str(caught.exception))
        routine.connect(read.id, "Image", plane.id, "Image")
        routine.connect(plane.id, "Image", stats.id, "Image")
        second = routine.add("plane")
        routine.connect(second.id, "Image", stats.id, "Image")                               # replaces the wire
        self.assertEqual(routine.wire_into(stats.id, "Image").source, second.id)
        loop = routine.add("plane")
        routine.connect(plane.id, "Image", loop.id, "Image")
        with self.assertRaises(RoutineError) as caught:
            routine.connect(loop.id, "Image", plane.id, "Image")                            # (a loop of wires)
        self.assertIn("For loop", str(caught.exception))
        probe = routine.add("probe")
        routine.connect(plane.id, "Image", probe.id, "Value")                                # Anything takes it
        routine.connect(probe.id, "Value", second.id, "Image")                               # ... and gives it
        with self.assertRaises(RoutineError):
            routine.add("loop_next")                                                         # (a loop's block)
        body_routine = Routine(kind="loop")
        with self.assertRaises(RoutineError):
            body_routine.add("files")

    def test_checks(self):
        routine = Routine()
        self.assertTrue(any("Files block" in p for p in routine.problems()))
        files, read = routine.add("files"), routine.add("read_image")
        table = routine.add("table")
        problems = routine.problems()
        self.assertTrue(any("“Values A” is not wired" in p for p in problems))
        self.assertFalse(any("Values B" in p for p in problems))                            # (optional)
        stats = routine.add("statistics")
        wire(routine, (files, "File", read, "File"), (read, "Image", stats, "Image"), (stats, "Values", table,
                                                                                         "Values A"))
        self.assertEqual(routine.problems(), [])
        loop = routine.add("for_loop", params={"body": {"yispm_routine": 1, "nodes": [], "wires": []}})
        wire(routine, (read, "Image", loop, "Start"))
        self.assertTrue(any("For loop" in p and "Loop iteration" in p for p in routine.problems()))
        routine.remove(loop.id)
        collect = routine.add("collect")
        average = routine.add("average_images")
        combined = routine.add("combine")
        saved = routine.add("save_picture")
        wire(routine, (read, "Image", collect, "Item"), (collect, "List", average, "List"),
             (average, "Image", combined, "Image A"), (read, "Image", combined, "Image B"),
             (combined, "Image", saved, "Image"))
        self.assertTrue(any("runs once after every file" in p for p in routine.problems()))
        constant = routine.add("number", params={"value": 2.0})
        scale = routine.add("math")
        wire(routine, (constant, "Result", scale, "A"))                                     # (no file: allowed)
        self.assertEqual(routine.final(), {average.id, combined.id, saved.id})

    def test_saved_and_read(self):
        folder = Path(tempfile.mkdtemp())
        for name, make in EXAMPLES.items():
            with self.subTest(example=name):
                routine = make()
                self.assertEqual(routine.problems(), [])
                path = folder / "r.yiroutine"
                routine.save(path)
                self.assertEqual(Routine.load(path).to_dict(), routine.to_dict())
        data = json.loads((folder / "r.yiroutine").read_text(encoding="utf-8"))
        data["nodes"][0]["block"] = "no_such_block"
        (folder / "bad.yiroutine").write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(RoutineError):
            Routine.load(folder / "bad.yiroutine")


# ---------------------------------------------------------------- runs
class RunTests(unittest.TestCase):
    def setUp(self):
        self.data, self.out = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        self.paths = write_images(self.data)

    def files(self, routine: Routine, **params):
        return routine.add("files", params={"source": "list", "files": [str(p) for p in self.paths], **params})

    def test_run_on_a_folder_with_a_broken_file(self):
        (self.data / "broken.yidata").write_bytes(b"not a data file")
        routine = Routine()
        files = routine.add("files", params={"source": "folder", "folder": str(self.data), "mask": "*.yidata"})
        read, plane = routine.add("read_image", params={"channel": "Z"}), routine.add("plane")
        picture = routine.add("save_picture", params={"folder": str(self.out), "pattern": "{file}_{n}",
                                                      "scale_bar": True})
        rough, table = routine.add("roughness"), routine.add("table", params={"path": str(self.out / "t.csv")})
        wire(routine, (files, "File", read, "File"), (read, "Image", plane, "Image"), (plane, "Image", picture,
                                                                                         "Image"),
             (plane, "Image", rough, "Image"), (rough, "Values", table, "Values A"))
        report = run(routine)
        self.assertEqual((report.done, len(report.failed)), (3, 1))
        self.assertIn("Read image", report.failed[0][1])
        self.assertEqual(sorted(p.name for p in self.out.glob("*.png")), ["scan1_2.png", "scan2_3.png", "scan3_4.png"])
        with (self.out / "t.csv").open(encoding="utf-8-sig") as handle:
            self.assertEqual(len(list(csv.reader(handle))), 4)

    def test_if_merge_skip_and_errors(self):
        routine = Routine()
        files = self.files(routine)
        info, read = routine.add("file_info"), routine.add("read_image")
        second = routine.add("compare", params={"op": ">", "b": 1.0})                       # files 2 and 3
        choice = routine.add("if")
        saved = routine.add("save_picture", params={"folder": str(self.out), "pattern": "{file}_kept"})
        probe = routine.add("probe", params={"label": "left out"})
        wire(routine, (files, "File", info, "File"), (files, "File", read, "File"), (info, "Number", second, "A"),
             (second, "Result", choice, "Condition"), (read, "Image", choice, "Data"), (choice, "True", saved,
                                                                                          "Image"),
             (choice, "False", probe, "Value"))
        told = []
        report = run(routine, log=told.append)
        self.assertEqual(report.done, 3)
        self.assertEqual(sorted(p.name for p in self.out.glob("*.png")), ["scan2_kept.png", "scan3_kept.png"])
        self.assertTrue(any("left out" in m and "scan1" in m and "image" in m for m in told))
        self.assertTrue(any("not run" in m for m in report.messages))                       # (the branch not taken)
        # an error: the file fails...; Default on error: it goes on with the fallback
        grid_read = routine.add("read_grid")                                                 # (an image file: fails)
        info2 = routine.add("grid_info")
        number = routine.add("number_to_text")
        message = routine.add("message")
        wire(routine, (files, "File", grid_read, "File"), (grid_read, "Grid", info2, "Grid"),
             (info2, "Points", number, "Number"), (number, "Text", message, "Text"))
        report = run(routine)
        self.assertEqual(len(report.failed), 3)
        self.assertIn("Read grid", report.failed[0][1])
        fallback = routine.add("number", params={"value": 0.0})
        catch = routine.add("default_on_error", params={"tell": True})
        routine.connect(info2.id, "Points", catch.id, "Data")
        routine.connect(fallback.id, "Result", catch.id, "Fallback")
        routine.connect(catch.id, "Result", number.id, "Number")
        report = run(routine)
        self.assertEqual((report.done, report.failed), (3, []))
        self.assertTrue(any(m.startswith("Caught: Read grid") for m in report.messages))
        self.assertIn("0", report.messages[-1])
        # skip / stop
        skip = routine.add("skip_if", params={"reason": "the first"})
        first = routine.add("compare", params={"op": "=", "b": 1.0})
        wire(routine, (info, "Number", first, "A"), (first, "Result", skip, "Condition"))
        report = run(routine)
        self.assertEqual((report.done, len(report.skipped)), (2, 1))
        self.assertEqual(report.skipped[0][1], "the first")
        stop = routine.add("stop_if", params={"reason": "enough"})
        routine.remove(skip.id)
        wire(routine, (first, "Result", stop, "Condition"))
        report = run(routine)
        self.assertEqual((report.done, report.stopped), (1, "enough"))

    def test_loops_and_subroutines(self):
        from yispm.processing.image import apply_history

        def smoothing(diagram, start, end):
            smooth = diagram.add("gaussian", params={"x": 1.0, "y": 1.0})
            index = diagram.add("probe", params={"label": "i"})
            wire(diagram, (start, "Value", smooth, "Image"), (smooth, "Image", end, "Value"),
                 (start, "Index", index, "Value"), (start, "Index", end, "Collect"))

        routine = Routine()
        files, read = self.files(routine), routine.add("read_image")
        loop = routine.add("for_loop", params={"count": 3, "body": body("for", smoothing)})
        saved = routine.add("save_data", params={"folder": str(self.out), "pattern": "{file}_loop"})
        count = routine.add("count")
        message = routine.add("number_to_text")
        tell = routine.add("message")
        wire(routine, (files, "File", read, "File"), (read, "Image", loop, "Start"), (loop, "Last", saved, "Data"),
             (loop, "All", count, "List"), (count, "Result", message, "Number"), (message, "Text", tell, "Text"))
        report = run(routine, limit=1)
        self.assertEqual(report.done, 1)
        smoothed = load_file(self.out / "scan1_loop.yidata")[0].channels[0].data
        step = {"step": "gaussian_smooth", "x": 1.0, "y": 1.0}
        expected = apply_history(tilted_image("scan1", 0.02).channels[0].data, [step, step, step])
        np.testing.assert_allclose(smoothed, expected, rtol=1e-9, atol=1e-25)
        self.assertEqual(report.messages[-1], "3")                                           # (All: one per iteration)
        self.assertEqual([m.split(": ")[-1] for m in report.messages[:3]], ["0", "1", "2"])

        # While: a number doubled while it is below 100 (Start 1 → 128, 7 iterations)
        def doubling(diagram, start, end):
            twice = diagram.add("math", params={"op": "*", "b": 2.0})
            below = diagram.add("compare", params={"op": "<", "b": 100.0})
            wire(diagram, (start, "Value", twice, "A"), (twice, "Result", end, "Value"), (twice, "Result", below, "A"),
                 (below, "Result", end, "Continue"))

        routine = Routine()
        files = self.files(routine)
        one = routine.add("number", params={"value": 1.0})
        loop = routine.add("while_loop", params={"body": body("while", doubling)})
        values = routine.add("make_values", params={"name_a": "last", "name_b": "iterations"})
        table = routine.add("table", params={"path": str(self.out / "while.csv")})
        wire(routine, (one, "Result", loop, "Start"), (loop, "Last", values, "A"), (loop, "Iterations", values, "B"),
             (values, "Values", table, "Values A"))
        self.assertTrue(files.id)
        report = run(routine, limit=1)
        self.assertEqual(report.failed, [])
        self.assertEqual(report.tables[table.id][0]["last"][0], 128.0)
        self.assertEqual(report.tables[table.id][0]["iterations"][0], 7.0)
        never = Routine.from_dict(routine.to_dict())                                         # (no Continue wired)
        loop_node = next(n for n in never.nodes.values() if n.block == "while_loop")
        diagram = Routine.from_dict(loop_node.params["body"], kind="loop")
        diagram.disconnect(next(w for w in diagram.wires if w.input == "Continue"))
        loop_node.params["body"] = diagram.to_dict()
        loop_node.params["most"] = 50
        report = run(never, limit=1)
        self.assertIn("Continue", report.failed[0][1])

        # For each over a range, and a subroutine
        def squares(diagram, start, end):
            square = diagram.add("function", params={"op": "square"})
            wire(diagram, (start, "Item", square, "A"), (square, "Result", end, "Collect"))

        def levelling(diagram, start, end):
            plane = diagram.add("plane")
            wire(diagram, (start, "In 1", plane, "Image"), (plane, "Image", end, "Out 1"))

        routine = Routine()
        files, read = self.files(routine), routine.add("read_image")
        numbers = routine.add("range", params={"start": 1.0, "stop": 4.0, "step": 1.0})
        each = routine.add("for_each", params={"body": body("foreach", squares)})
        stats = routine.add("list_statistics")
        sub = routine.add("subroutine", params={"title": "Level", "body": body("sub", levelling)})
        flat = routine.add("statistics")
        table = routine.add("table", params={"path": str(self.out / "each.csv")})
        wire(routine, (numbers, "List", each, "List"), (each, "All", stats, "List"), (stats, "Values", table,
                                                                                         "Values A"),
             (files, "File", read, "File"), (read, "Image", sub, "In 1"), (sub, "Out 1", flat, "Image"),
             (flat, "Values", table, "Values B"))
        report = run(routine, limit=1)
        row = report.tables[table.id][0]
        self.assertEqual((row["Sum"][0], row["Count"][0]), (30.0, 4.0))                    # 1 + 4 + 9 + 16
        self.assertAlmostEqual(row["Mean (B)"][0] / 1e-10, 0.0, places=6)                   # (levelled inside)

    def test_collect_controls_and_types(self):
        routine = Routine()
        files, read = self.files(routine), routine.add("read_image")
        collect, average = routine.add("collect"), routine.add("average_images")
        saved = routine.add("save_picture", params={"pattern": "average"})
        folder = routine.add("folder_control", params={"value": str(self.out / "nowhere")})
        wire(routine, (files, "File", read, "File"), (read, "Image", collect, "Item"), (collect, "List", average,
                                                                                          "List"),
             (average, "Image", saved, "Image"), (folder, "Text", saved, "Folder"))
        self.assertEqual(routine.problems(), [])
        report = run(routine, controls={folder.id: str(self.out)})                          # (the front panel's)
        self.assertEqual(report.done, 3)
        self.assertTrue((self.out / "average.png").exists())
        # a value of the wrong type along an Anything wire: the block's error says so
        routine = Routine()
        files = self.files(routine)
        text = routine.add("text", params={"value": "not an image"})
        probe = routine.add("probe")
        plane = routine.add("plane")
        saved = routine.add("save_picture", params={"folder": str(self.out)})
        wire(routine, (text, "Text", probe, "Value"), (probe, "Value", plane, "Image"), (plane, "Image", saved,
                                                                                           "Image"))
        report = run(routine, limit=1)
        self.assertIn("received Text", report.failed[0][1])


# ---------------------------------------------------------------- the editor
class EditorTests(unittest.TestCase):
    def setUp(self):
        self.editor = editor_module.RoutineEditor(selected=lambda: [], open_window=lambda d: None)
        self.editor.resize(1200, 760)
        self.editor.show()
        APP.processEvents()

    def tearDown(self):
        self.editor.modified = False
        self.editor.close()
        self.editor.deleteLater()
        APP.processEvents()

    def test_blocks_wires_and_settings(self):
        editor, scene = self.editor, self.editor.scene
        files = scene.add_block("files", QtCore.QPointF(0, 0))
        read = editor.add_block("read_image")
        plane = scene.add_block("plane", QtCore.QPointF(500, 0))
        messages = []
        scene.message.connect(messages.append)
        self.assertIsNone(scene.connect_ports(files.outputs["File"], plane.inputs["Image"]))   # refused, and why
        self.assertIn("cannot go into", messages[-1])
        self.assertIsNone(scene.add_block("loop_next", QtCore.QPointF(0, 0)))                # (a loop's block)
        self.assertIn("diagram of a loop", messages[-1])
        self.assertIsNotNone(scene.connect_ports(read.inputs["File"], files.outputs["File"]))
        view = editor.view
        view.fit()
        APP.processEvents()

        def at(port):
            return view.mapFromScene(port.scenePos())

        QTest.mousePress(view.viewport(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier,
                         at(read.outputs["Image"]))
        QTest.mouseMove(view.viewport(), at(plane.inputs["Image"]))
        QTest.mouseRelease(view.viewport(), QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier,
                           at(plane.inputs["Image"]))
        self.assertIsNotNone(editor.routine.wire_into(plane.node.id, "Image"))               # drawn with the mouse
        scene.clearSelection()
        read.setSelected(True)
        editor.params.widgets["channel"].setText("Current")
        editor.params.widgets["channel"].editingFinished.emit()
        self.assertEqual(read.node.params["channel"], "Current")
        scene.clearSelection()
        files.setSelected(True)
        scene.delete_selected()
        self.assertNotIn(files.node.id, editor.routine.nodes)

    def test_every_block_has_its_settings_and_the_palette_its_kind(self):
        tree = self.editor.palette_panel.tree

        def shown(key):
            for top in tree.categories.values():
                for i in range(top.childCount()):
                    if top.child(i).data(0, QtCore.Qt.ItemDataRole.UserRole) == key:
                        return not top.child(i).isHidden()
            return False

        self.assertTrue(shown("files") and shown("for_loop") and shown("collect"))
        self.assertFalse(shown("loop_iteration") or shown("sub_output"))                     # (only in their diagram)
        for key, block in blocks.BLOCKS.items():
            if block.context in ("loop", "sub"):
                continue
            with self.subTest(block=key):
                node = self.editor.scene.add_block(key, QtCore.QPointF(0, 0)).node
                self.editor.params.show_node(node)
                self.assertEqual(set(self.editor.params.widgets), {p.key for p in block.params})
        tree.set_kind("loop")
        self.assertTrue(shown("loop_iteration") and not shown("files") and not shown("collect"))

    def test_the_diagram_of_a_loop(self):
        scene = self.editor.scene
        loop = scene.add_block("for_loop", QtCore.QPointF(0, 0))

        def draw(dialog):
            panel = dialog.panel
            self.assertEqual(panel.kind, "loop")
            self.assertTrue(any(n.block == "loop_iteration" for n in panel.routine.nodes.values()))
            smooth = panel.scene.add_block("gaussian", QtCore.QPointF(200, 0))
            start, end = (next(i for i in panel.scene.node_items.values() if i.node.block == b)
                          for b in ("loop_iteration", "loop_next"))
            panel.scene.connect_ports(start.outputs["Value"], smooth.inputs["Image"])
            panel.scene.connect_ports(smooth.outputs["Image"], end.inputs["Value"])
            self.assertIn("ready", dialog.status.text())
            return QtWidgets.QDialog.DialogCode.Accepted

        with mock.patch.object(editor_module.BodyEditor, "exec", draw):
            QTest.mouseDClick(self.editor.view.viewport(), QtCore.Qt.MouseButton.LeftButton,
                              QtCore.Qt.KeyboardModifier.NoModifier,
                              self.editor.view.mapFromScene(loop.mapToScene(QtCore.QPointF(60, 10))))
        blocks_inside = [n["block"] for n in loop.node.params["body"]["nodes"]]
        self.assertIn("gaussian", blocks_inside)
        self.assertIn("1 block(s) inside", loop.summary())
        self.assertTrue(self.editor.modified)
        with mock.patch.object(editor_module.BodyEditor, "exec", lambda dialog: 0):          # cancelled: kept as was
            self.editor.panel.edit_structure(loop.node)
        self.assertIn("gaussian", [n["block"] for n in loop.node.params["body"]["nodes"]])

    def test_front_panel_examples_and_test_run(self):
        data, out = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        paths = write_images(data, 3)
        self.editor.selected = lambda: paths
        self.editor.load_example("Level and save pictures")
        picture = next(n for n in self.editor.routine.nodes.values() if n.block == "save_picture")
        control = self.editor.scene.add_block("folder_control", QtCore.QPointF(0, 300)).node
        self.editor.routine.connect(control.id, "Text", picture.id, "Folder")
        panel = editor_module.FrontPanelDialog(self.editor.routine)
        self.assertIn(control.id, panel.values())
        panel.deleteLater()

        def answer(dialog):
            dialog.widgets[control.id].findChild(QtWidgets.QLineEdit).setText(str(out))
            return QtWidgets.QDialog.DialogCode.Accepted

        with mock.patch.object(editor_module.FrontPanelDialog, "exec", answer):
            report = self.editor.run_routine(show_report=False, limit=1)                    # (the first file: a test)
        self.assertEqual(report.done, 1)
        self.assertEqual(len(list(out.glob("*.png"))), 1)
        with mock.patch.object(editor_module.FrontPanelDialog, "exec", lambda dialog: 0):   # cancelled: no run
            self.assertIsNone(self.editor.run_routine(show_report=False))
        report = self.editor.run_routine(show_report=False, controls={control.id: str(out)})
        self.assertEqual(report.done, 3)
        self.assertIn("3 of 3 file(s) done", self.editor.log.toPlainText())
        self.editor.modified = False
        self.editor.load_example("Smooth three times (For loop)")
        self.editor.selected = lambda: paths[:1]
        save = next(n for n in self.editor.routine.nodes.values() if n.block == "save_picture")
        save.params["folder"] = str(out)
        self.editor.run_routine(show_report=False)
        self.assertEqual(self.editor.log.toPlainText().count("[smoothed]"), 3)               # (the probe, live)


class PaletteTests(unittest.TestCase):
    def test_double_click_or_enter_adds_one_block(self):
        """The user's case: a double-click on a block of the palette added it twice (a double-click also activates the
        item, and both were taken); now one block per double-click, one per Enter."""
        editor = editor_module.RoutineEditor(selected=lambda: [], open_window=lambda d: None)
        editor.show()
        APP.processEvents()
        try:
            tree = editor.palette_panel.tree
            item = next(tree.categories["Inputs"].child(k) for k in range(tree.categories["Inputs"].childCount())
                        if tree.categories["Inputs"].child(k).data(0, QtCore.Qt.ItemDataRole.UserRole) == "read_image")
            tree.scrollToItem(item)
            APP.processEvents()
            point = QtCore.QPointF(tree.visualItemRect(item).center())
            left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
            # (as Windows sends a double-click: press, release, double-click, release)
            for kind, buttons in ((QtCore.QEvent.Type.MouseButtonPress, left),
                                  (QtCore.QEvent.Type.MouseButtonRelease, none),
                                  (QtCore.QEvent.Type.MouseButtonDblClick, left),
                                  (QtCore.QEvent.Type.MouseButtonRelease, none)):
                QtWidgets.QApplication.sendEvent(tree.viewport(), QtGui.QMouseEvent(
                    kind, point, tree.viewport().mapToGlobal(point), left, buttons,
                    QtCore.Qt.KeyboardModifier.NoModifier))
            APP.processEvents()
            self.assertEqual([n.block for n in editor.routine.nodes.values()], ["read_image"])
            tree.setCurrentItem(item)
            QTest.keyClick(tree, QtCore.Qt.Key.Key_Return)                      # Enter: one more
            APP.processEvents()
            self.assertEqual([n.block for n in editor.routine.nodes.values()], ["read_image", "read_image"])
        finally:
            editor.modified = False
            editor.close()
            editor.deleteLater()
            APP.processEvents()


class FilesPanelTests(unittest.TestCase):
    """The Files block's settings show the files the routine runs on (user's wish: the files selected in the data
    browser did not show — "Files listed" is for the files listed by hand)."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.paths = write_images(self.folder, 4)
        self.chosen = self.paths[1:3]
        self.editor = editor_module.RoutineEditor(selected=lambda: list(self.chosen), open_window=lambda d: None)
        self.editor.show()
        APP.processEvents()

    def tearDown(self):
        self.editor.modified = False
        self.editor.close()
        self.editor.deleteLater()
        APP.processEvents()

    def shown(self) -> list[str]:
        preview = self.editor.params._preview
        return [preview.item(k).text() for k in range(preview.count())]

    def test_each_source(self):
        params = self.editor.params
        files = self.editor.scene.add_block("files", QtCore.QPointF(0, 0)).node
        params.show_node(files)
        form = params._form
        self.assertEqual(files.params["source"], "browser")
        self.assertEqual(self.shown(), [p.name for p in self.chosen])                # (the browser's selection)
        self.assertIn("2 file(s)", params._preview_note.text())
        self.assertFalse(form.isRowVisible(params.widgets["files"]))                 # (not the list by hand…)
        self.assertFalse(form.isRowVisible(params.widgets["folder"]))                # (…nor a folder)
        self.chosen = self.paths[:1]                                                  # other files selected
        self.editor.browser_selection_changed()
        self.assertEqual(self.shown(), [self.paths[0].name])
        self.chosen = []
        self.editor.browser_selection_changed()
        self.assertIn("No file selected", params._preview_note.text())
        source = params.widgets["source"]
        source.setCurrentIndex(source.findData("list"))                               # listed by hand: the list
        self.assertTrue(form.isRowVisible(params.widgets["files"]))
        self.assertFalse(form.isRowVisible(params._preview.parentWidget()))
        source.setCurrentIndex(source.findData("folder"))                             # a folder: its files
        params._set("folder", str(self.folder))
        params._set("mask", "*1.yidata; *2.yidata")
        self.assertTrue(form.isRowVisible(params.widgets["folder"]))
        self.assertEqual(self.shown(), [self.paths[0].name, self.paths[1].name])
        self.assertIn("2 file(s)", params._preview_note.text())
        params._set("folder", str(self.folder / "nowhere"))
        self.assertIn("does not exist", params._preview_note.text())

    def test_from_the_data_browser(self):
        """In the program: files selected in the data browser — the routine editor's Files block lists them at once,
        and Run takes them."""
        main = main_module.MainWindow()
        main.show()
        APP.processEvents()
        try:
            browser = main.browser_window.widget()
            browser.set_folder(str(self.folder))
            for _ in range(20):
                APP.processEvents()
            browser.select_paths(self.paths[1:3])
            APP.processEvents()
            editor = main.routine_editor(example="Find a line in the headers")
            files = next(n for n in editor.routine.nodes.values() if n.block == "files")
            editor.params.show_node(files)
            preview = editor.params._preview
            self.assertEqual([preview.item(k).text() for k in range(preview.count())], [p.name for p in self.paths[1:3]])
            browser.select_paths(self.paths[:1])                                       # selected again: shown at once
            APP.processEvents()
            self.assertEqual([preview.item(k).text() for k in range(preview.count())], [self.paths[0].name])
            self.assertEqual(files_of(editor.routine, editor.selected), [self.paths[0]])  # (and Run takes them)
        finally:
            if main._routine_editor is not None:
                main._routine_editor.modified = False
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


class MenuTests(unittest.TestCase):
    def test_programming_menu(self):
        main = main_module.MainWindow()
        main.show()
        APP.processEvents()
        try:
            titles = [a.text().replace("&", "") for a in main.menuBar().actions()]
            self.assertEqual(titles[titles.index("Advanced process") + 1], "Programming interface")
            self.assertEqual(titles[titles.index("Programming interface") + 1], "Window")
            editor = main.routine_editor()
            self.assertIs(main.routine_editor(), editor)
            main.routine_editor(example="Save only the flat images (If)")
            self.assertEqual(len(editor.routine.nodes), 11)
            folder = Path(tempfile.mkdtemp())
            paths = write_images(folder, 2)
            routine = EXAMPLES["Roughness table of every image"]()
            routine.sources()[0].params.update({"source": "list", "files": [str(p) for p in paths]})
            next(n for n in routine.nodes.values() if n.block == "table").params["path"] = str(folder / "t.csv")
            routine.save(folder / "r.yiroutine")
            with mock.patch.object(QtWidgets.QMessageBox, "information") as told:
                report = main.run_routine_dialog(folder / "r.yiroutine")
            self.assertEqual(report.done, 2)
            told.assert_called_once()
            editor.modified = True
            with mock.patch.object(editor, "ask_to_save", return_value=False) as asked:
                main.close()
            asked.assert_called_once()
            self.assertTrue(main.isVisible())
        finally:
            if main._routine_editor is not None:
                main._routine_editor.modified = False
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
