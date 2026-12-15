# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Miscellaneous ▸ Synthetic image ▸ Moiré lattice (user's wish): materials (the program's,
one's own, as files), layers (twist, strains, shift), Bragg vectors with the cell's structure factor, the moiré lattice
and its period against the analytic formulas, the stacking (AA, AB), images of the three contrasts, the commensurate
twists of twisted bilayer graphene, of square lattices and of mismatched lattices; the panel (layers, materials, Find,
Apply, Snap, the twist line), the colour view, the channels, the movie and the settings kept."""

from __future__ import annotations

import dataclasses
import json
import math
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

from yispm.core.data import MovieData  # noqa: E402
from yispm.gui.moire_tools import (MATERIALS_KEY, MaterialLibrary, MaterialsDialog, MoirePanel,  # noqa: E402
                                   layer_colours, materials_text, read_materials)
from yispm.gui.synthesis_dialog import SyntheticImageDialog  # noqa: E402
from yispm.processing import moire as mo  # noqa: E402
from yispm.processing import synthesis as syn  # noqa: E402
from yispm.processing.lattices import PRESETS, Material, material_of_kind, preset  # noqa: E402

NM, PM = 1e-9, 1e-12
GRAPHENE, HBN = preset("Graphene"), preset("h-BN")


def store(name: str) -> QtCore.QSettings:
    return QtCore.QSettings(os.path.join(SETTINGS_DIR, f"{name}.ini"), QtCore.QSettings.Format.IniFormat)


class MaterialTests(unittest.TestCase):
    def test_presets_and_kinds(self):
        self.assertGreaterEqual(len(PRESETS), 20)
        self.assertEqual(len({m.name for m in PRESETS}), len(PRESETS))
        for material in PRESETS:
            with self.subTest(material=material.name):
                self.assertIs(material.checked(), material)
        self.assertAlmostEqual(GRAPHENE.nearest(), GRAPHENE.a / math.sqrt(3), delta=1e-15)  # (C–C: a/√3)
        self.assertEqual([w for _u, _v, w in HBN.basis], [0.6, 1.0])                    # (B and N)
        kagome = material_of_kind("K", "kagome", NM)
        self.assertEqual(len(kagome.basis), 3)
        self.assertAlmostEqual(kagome.nearest(), 0.5 * NM, delta=1e-15)
        rectangle = material_of_kind("R", "rectangular", NM, 2 * NM)
        np.testing.assert_allclose(rectangle.vectors(), [[NM, 0], [0, 2 * NM]], atol=1e-24)

    def test_own_materials_saved_and_checked(self):
        own = Material("Own", 0.3 * NM, 0.5 * NM, 70.0, ((0.0, 0.0, 1.0), (1.25, -0.5, 0.3)), "oblique", "two atoms")
        back = Material.from_dict(json.loads(json.dumps(own.to_dict())))
        self.assertEqual(back.basis, ((0.0, 0.0, 1.0), (0.25, 0.5, 0.3)))                 # (fractions into [0, 1))
        self.assertEqual((back.a, back.b, back.gamma, back.kind, back.note), (own.a, own.b, 70.0, "oblique", "two atoms"))
        for bad in ({"name": "x", "a": -1, "b": 1}, {"name": "x", "a": 1, "b": 1, "gamma": 0.5},
                    {"name": "x", "a": 1, "b": 1, "basis": []}, {"name": "", "a": 1, "b": 1},
                    {"name": "x", "a": 1, "b": 1, "basis": [[0, 0, 0]]}, {"a": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Material.from_dict(bad)


class LayerTests(unittest.TestCase):
    def test_twist_and_strains(self):
        a = GRAPHENE.a
        np.testing.assert_allclose(mo.Layer(GRAPHENE, twist=90.0).matrix()[:, 0], [0.0, a], atol=1e-24)
        np.testing.assert_allclose(mo.Layer(GRAPHENE, strain=0.01).matrix(), 1.01 * GRAPHENE.vectors(), rtol=1e-12)
        square = material_of_kind("S", "square", NM)
        layer = mo.Layer(square, uniaxial=0.02, direction=0.0, poisson=0.25)
        np.testing.assert_allclose(layer.matrix(), [[1.02 * NM, 0.0], [0.0, 0.995 * NM]], rtol=1e-12, atol=1e-24)
        turned = mo.Layer(square, uniaxial=0.02, direction=90.0, poisson=0.25)
        np.testing.assert_allclose(np.diag(turned.matrix()), [0.995 * NM, 1.02 * NM], rtol=1e-12)
        with self.assertRaises(ValueError):
            mo.checked_layers([mo.Layer(GRAPHENE, strain=-0.9)])
        with self.assertRaises(ValueError):
            mo.checked_layers([])

    def test_bragg_shells_and_structure_factors(self):
        g, f = mo.bragg_shell(mo.Layer(GRAPHENE))
        self.assertEqual(len(g), 6)
        np.testing.assert_allclose(np.hypot(*g.T), 2 / (math.sqrt(3) * GRAPHENE.a), rtol=1e-12)
        np.testing.assert_allclose(np.abs(f), 0.5, atol=1e-12)                               # (two C sites)
        g, _f = mo.bragg_shell(mo.Layer(material_of_kind("S", "square", NM)))
        self.assertEqual(len(g), 4)
        g, _f = mo.bragg_shell(mo.Layer(material_of_kind("R", "rectangular", NM, 2 * NM)))
        self.assertEqual(sorted(np.round(np.hypot(*g.T) * NM, 6)), [0.5, 0.5, 1.0, 1.0])     # (±b₂, ±b₁)
        centred = material_of_kind("C", "centred_rectangular", NM, 2 * NM)                   # (h + k odd: cancelled)
        g, f = mo.bragg_shell(mo.Layer(centred))
        self.assertTrue(np.all(np.abs(f) > 0.99))
        self.assertTrue(all(abs(round(h) + round(k)) % 2 == 0 for h, k in g @ centred.vectors()))


class MoireLatticeTests(unittest.TestCase):
    def test_periods_against_the_formulas(self):
        a = GRAPHENE.a
        for theta in (0.5, 1.05, 3.0, 10.0):
            with self.subTest(theta=theta):
                lattice = mo.moire_lattice(mo.Layer(GRAPHENE), mo.Layer(GRAPHENE, twist=theta))
                self.assertAlmostEqual(lattice.period / (a / (2 * math.sin(math.radians(theta / 2)))), 1, places=9)
                self.assertAlmostEqual(lattice.period2, lattice.period, delta=1e-9 * lattice.period)
        delta = HBN.a / a - 1
        for theta in (0.0, 1.0, 2.0):
            with self.subTest(hbn=theta):
                lattice = mo.moire_lattice(mo.Layer(GRAPHENE), mo.Layer(HBN, twist=theta))
                c = 1 - math.cos(math.radians(theta))
                self.assertAlmostEqual(lattice.period / ((1 + delta) * a / math.sqrt(2 * (1 + delta) * c + delta ** 2)),
                                       1, places=9)
        self.assertTrue(math.isnan(mo.moire_lattice(mo.Layer(GRAPHENE), mo.Layer(GRAPHENE, twist=30.0)).period))
        self.assertTrue(math.isinf(mo.moire_lattice(mo.Layer(GRAPHENE), mo.Layer(GRAPHENE)).period))
        stripes = mo.moire_lattice(mo.Layer(material_of_kind("R", "rectangular", NM, 2 * NM)),
                                   mo.Layer(material_of_kind("R", "rectangular", 1.05 * NM, 2 * NM)))
        self.assertIsNone(stripes.vectors)                                                   # (along X only)
        self.assertAlmostEqual(stripes.period, 21 * NM, delta=1e-6 * NM)                     # (1/(1/a − 1/1.05a))

    def test_period_curve(self):
        angles = np.array([0.0, 1.0, 2.0, 4.0, 30.0])
        periods = mo.period_curve(mo.Layer(GRAPHENE), mo.Layer(GRAPHENE), angles)
        self.assertTrue(math.isinf(periods[0]) and math.isnan(periods[-1]))
        self.assertTrue(np.all(np.diff(periods[1:4]) < 0))
        self.assertEqual(mo.rotation_order(GRAPHENE.vectors()), 6)
        self.assertEqual(mo.rotation_order(material_of_kind("S", "square", NM).vectors()), 4)
        self.assertEqual(mo.rotation_order(material_of_kind("R", "rectangular", NM, 2 * NM).vectors()), 2)
        self.assertEqual(mo.symmetry_period(GRAPHENE.vectors(), material_of_kind("S", "square", NM).vectors()), 30.0)

    def test_stacking(self):
        frame = syn.Frame(10 * NM, 10 * NM, 201, 201)  # (odd: the centre on a pixel)
        top, bottom = mo.Layer(GRAPHENE, height=1.0), mo.Layer(GRAPHENE, twist=3.0, height=1.0)
        registry = mo.stacking(frame, [top, bottom])
        self.assertAlmostEqual(float(registry[100, 100]), 1.0, places=6)                      # (AA at the centre)
        self.assertAlmostEqual(float(registry.min()), -0.5, delta=0.01)
        a1, a2 = bottom.matrix().T  # (the bottom layer's own vectors: twisted)
        moved = mo.stacking(frame, [top, dataclasses.replace(bottom, shift=tuple(a1))])
        self.assertAlmostEqual(float(moved[100, 100]), 1.0, places=6)                         # (a lattice vector)
        ab = mo.stacking(frame, [top, dataclasses.replace(bottom, shift=tuple((a1 + a2) / 3))])
        self.assertLess(float(ab[100, 100]), 0.0)                                             # (AB at the centre)
        np.testing.assert_allclose(mo.stacking(frame, [top]), 0.0)
        np.testing.assert_allclose(mo.stacking(frame, [top, dataclasses.replace(bottom, twist=30.0)]), 0.0)
        np.testing.assert_allclose(mo.stacking(frame, [top, dataclasses.replace(bottom, twist=0.0)]), 1.0)


class RenderTests(unittest.TestCase):
    def test_contrasts(self):
        frame = syn.Frame(8 * NM, 8 * NM, 160, 160)
        layers = [mo.Layer(GRAPHENE, height=50 * PM), mo.Layer(GRAPHENE, twist=4.0, height=20 * PM)]
        stm = mo.render(frame, layers, "stm", 30 * PM, 0.1 * NM)
        atoms = mo.render(frame, layers, "atoms", 30 * PM, 0.1 * NM)
        only = mo.render(frame, layers, "moire", 30 * PM, 0.1 * NM)
        np.testing.assert_allclose(stm.image, stm.layers[0] + 30 * PM * stm.stacking)
        np.testing.assert_allclose(atoms.image, atoms.layers[0] + atoms.layers[1])
        np.testing.assert_allclose(only.image, 30 * PM * only.stacking)
        self.assertEqual(len(stm.layers), 2)
        self.assertTrue(all(count > 1000 for count in stm.atoms))
        single = mo.render(frame, layers[:1], "moire", 30 * PM)
        self.assertIsNone(single.stacking)
        np.testing.assert_allclose(single.image, 0.0)
        with self.assertRaises(ValueError):
            mo.render(frame, layers, "photo")

    def test_site_weights_and_shift(self):
        frame = syn.Frame(3 * NM, 3 * NM, 64, 64)
        places, heights = syn.lattice_sites(mo.Layer(HBN, height=1.0).model(0.05 * NM), frame)
        self.assertEqual(sorted(set(np.round(heights, 9))), [0.6, 1.0])                       # (B and N)
        shifted, _h = syn.lattice_sites(mo.Layer(GRAPHENE, shift=(0.1 * NM, 0.0)).model(0.05 * NM), frame)
        plain, _h = syn.lattice_sites(mo.Layer(GRAPHENE).model(0.05 * NM), frame)
        self.assertTrue(np.any(np.all(np.isclose(shifted, [1.6 * NM, 1.5 * NM], atol=1e-15), axis=1)))
        self.assertTrue(np.any(np.all(np.isclose(plain, [1.5 * NM, 1.5 * NM], atol=1e-15), axis=1)))
        with self.assertRaises(ValueError):
            syn.lattice_sites(syn.LatticeModel((NM, 0), (0, NM), weights=(1.0, 2.0)), frame)


class CommensurateTests(unittest.TestCase):
    def check_cell(self, layer_a, layer_b, cell):
        a, b = layer_a.matrix(), layer_b.matrix()
        for k in range(2):
            np.testing.assert_allclose(a @ cell.index_a[k], cell.vectors[:, k], atol=1e-18)
            np.testing.assert_allclose(mo.rotation(cell.angle) @ b @ cell.index_b[k], cell.vectors[:, k],
                                       atol=max(1e-18, 2 * cell.strain * float(np.hypot(*cell.vectors[:, k]))))

    def test_twisted_bilayer_graphene(self):
        layer = mo.Layer(GRAPHENE)
        cells = mo.commensurate(layer, layer, 3 * NM, 1e-6)
        found = {round(cell.angle, 4): cell for cell in cells}
        for m in (1, 2, 3):  # cos θ = (3m² + 3m + 1/2)/(3m² + 3m + 1), the cell √(3m² + 3m + 1)·a
            n = 3 * m * m + 3 * m + 1
            theta = round(math.degrees(math.acos((n - 0.5) / n)), 4)
            with self.subTest(m=m):
                self.assertIn(theta, found)
                self.assertIn(round(60 - theta, 4), found)                                   # (its mirror twin)
                cell = found[theta]
                self.assertAlmostEqual(cell.lengths[0] / GRAPHENE.a, math.sqrt(n), places=6)
                self.assertEqual(cell.atoms, (2 * n, 2 * n))
                self.assertLess(cell.strain, 1e-9)
                self.check_cell(layer, layer, cell)
        self.assertEqual(cells[0].angle, 0.0)                                                # (aligned: one cell)
        self.assertEqual(cells[0].atoms, (2, 2))
        self.assertTrue(all(0.0 <= cell.angle < 60.0 for cell in cells))

    def test_square_lattices(self):
        square = mo.Layer(material_of_kind("S", "square", NM))
        cells = mo.commensurate(square, square, 3.7 * NM, 1e-6)
        found = {round(cell.angle, 2): round(cell.lengths[0] / NM, 4) for cell in cells}
        self.assertEqual(found.get(36.87), round(math.sqrt(5), 4))                           # (3, 4, 5)
        self.assertEqual(found.get(22.62), round(math.sqrt(13), 4))                          # (5, 12, 13)
        self.assertTrue(all(0.0 <= angle < 90.0 for angle in found))

    def test_mismatched_lattices_need_a_tolerance(self):
        graphene, hbn = mo.Layer(GRAPHENE), mo.Layer(HBN)
        self.assertEqual(mo.commensurate(graphene, hbn, 3 * NM, 1e-6), [])
        cells = mo.commensurate(graphene, hbn, 15 * NM, 2e-3)
        self.assertGreater(len(cells), 10)
        self.assertTrue(all(cell.strain <= 1.5 * 2e-3 + 1e-12 for cell in cells))
        areas = [cell.area for cell in cells]
        self.assertTrue(all(later >= earlier * (1 - 1e-9) for earlier, later in zip(areas, areas[1:])))
        self.check_cell(graphene, hbn, cells[0])
        with self.assertRaises(ValueError):
            mo.commensurate(graphene, hbn, 1e-5, 1e-3)                                       # (far too many)


class LibraryTests(unittest.TestCase):
    def test_own_materials_kept_and_shared(self):
        settings = store("library")
        settings.remove(MATERIALS_KEY)
        library = MaterialLibrary(settings)
        changes = []
        library.changed.connect(lambda: changes.append(1))
        own = library.save(material_of_kind("Moiré test", "square", 0.4 * NM))
        self.assertTrue(library.is_custom("Moiré test"))
        self.assertEqual(MaterialLibrary(settings).get("Moiré test").a, own.a)              # (kept)
        with self.assertRaises(ValueError):
            library.save(material_of_kind("Graphene", "square", 0.4 * NM))                  # (the program's name)
        renamed = library.save(dataclasses.replace(own, name="Renamed"), replacing="Moiré test")
        self.assertEqual([m.name for m in library.custom], ["Renamed"])
        self.assertEqual(library.free_name("Renamed"), "Renamed (2)")
        text = materials_text(library.custom)
        self.assertEqual([m.name for m in read_materials(text)], ["Renamed"])
        added = library.import_text(text)
        self.assertEqual(added[0].name, "Renamed (2)")
        library.delete("Renamed")
        self.assertEqual([m.name for m in library.custom], ["Renamed (2)"])
        self.assertGreater(len(changes), 3)
        with self.assertRaises(ValueError):
            read_materials("not json")
        self.assertEqual(renamed.name, "Renamed")

    def test_materials_window(self):
        settings = store("materials_window")
        settings.remove(MATERIALS_KEY)
        library = MaterialLibrary(settings)
        dialog = MaterialsDialog(library, "h-BN")
        try:
            self.assertEqual(dialog.current_name(), "h-BN")
            self.assertFalse(dialog.btn_save.isEnabled())                                    # (the program's)
            self.assertFalse(dialog.edit_name.isEnabled())
            copy = dialog.copy_material()
            self.assertEqual(copy.name, "h-BN (copy)")
            self.assertTrue(dialog.btn_save.isEnabled())
            dialog.edit_name.setText("Strained BN")
            dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("oblique"))         # (one site: the kind's)
            self.assertEqual(dialog.sites.rowCount(), 1)
            dialog.spin_b.setValue(0.3)
            dialog.spin_gamma.setValue(75.0)
            dialog._add_site((0.5, 0.25, 0.4))
            saved = dialog.save_material()
            self.assertEqual(saved.name, "Strained BN")
            self.assertEqual((saved.kind, round(saved.gamma, 3), len(saved.basis)), ("oblique", 75.0, 2))
            self.assertNotIn("h-BN (copy)", library.names())
            path = Path(tempfile.mkdtemp()) / "mine.json"
            self.assertTrue(dialog.export_file(str(path)))
            dialog.delete_material()
            self.assertFalse(library.is_custom("Strained BN"))
            self.assertEqual([m.name for m in dialog.import_file(str(path))], ["Strained BN"])
            fresh = dialog.new_material()
            self.assertTrue(library.is_custom(fresh.name))
            dialog.spin_a.setValue(0.0011)
            dialog.edit_name.setText("")
            self.assertIsNone(dialog.save_material())                                        # (no name: said)
            self.assertIn("name", dialog.label_status.text())
        finally:
            dialog.deleteLater()
            APP.processEvents()


class PanelTests(unittest.TestCase):
    def setUp(self):
        settings = store(self.id())
        settings.remove(MATERIALS_KEY)
        self.panel = MoirePanel(settings)
        self.changes = []
        self.panel.changed.connect(lambda: self.changes.append(1))

    def tearDown(self):
        self.panel.deleteLater()
        APP.processEvents()

    def test_layers(self):
        p = self.panel
        self.assertEqual([e["material"] for e in p.entries], ["Graphene", "Graphene"])
        p.add_layer()
        self.assertEqual(p.table.rowCount(), 3)
        self.assertEqual(p.entries[2]["twist"], 6.0)
        self.assertEqual(p.spin_b.maximum(), 3)
        p.table.selectRow(1)
        p.combo_material.setCurrentIndex(p.combo_material.findData("h-BN"))
        p.spin_twist.setValue(2.5)
        p.spin_uniaxial.setValue(0.3)
        self.assertEqual((p.entries[1]["material"], p.entries[1]["twist"], p.entries[1]["uniaxial"]),
                         ("h-BN", 2.5, 0.3))
        self.assertEqual(p.table.item(1, 1).text(), "h-BN")
        layers = p.layers(PM)
        self.assertAlmostEqual(layers[1].uniaxial, 0.003)
        self.assertAlmostEqual(layers[0].height, 50 * PM)
        self.assertTrue(any("Layers 1–2 (Graphene / h-BN, twist 2.500°): moiré period" in line
                            for line in p.description()))
        p.remove_layer()
        self.assertEqual(len(p.entries), 2)
        self.assertTrue(self.changes)

    def test_find_apply_snap_and_line(self):
        p = self.panel
        frames = []
        p.frame_requested.connect(frames.append)
        p.spin_largest.setValue(3.0)
        p.spin_tolerance.setValue(0.0001)
        cells = p.find_commensurate()
        self.assertEqual(p.results_table.rowCount(), len(cells))
        self.assertEqual(p.results_table.item(1, 0).text(), "21.7868")
        p.update_curve()
        self.assertGreater(len(p.curve.getData()[0]), 100)
        p.results_table.cellDoubleClicked.emit(1, 0)
        self.assertAlmostEqual(p.entries[1]["twist"], 21.7868, places=3)
        self.assertAlmostEqual(frames[-1], 3 * math.sqrt(7) * GRAPHENE.a, delta=1e-15)
        self.assertTrue(any("14 + 14 atoms" in line for line in p.description()))
        outline = p.outline(syn.Frame(5 * NM, 5 * NM, 100, 100))
        self.assertEqual(outline.shape, (4, 2))
        np.testing.assert_allclose(outline[0], [49.5, 49.5])                                 # (from the centre)
        p.check_snap.setChecked(True)
        p.table.selectRow(1)
        p.spin_twist.setValue(13.0)
        self.assertAlmostEqual(p.entries[1]["twist"], 13.1736, places=3)                      # (the nearest found)
        p.twist_line.setValue(27.5)
        p._line_moved()
        self.assertAlmostEqual(p.entries[1]["twist"], 27.7958, places=3)
        self.assertIsNone(p.outline(syn.Frame(5 * NM, 5 * NM, 100, 100)))                     # (no longer its twist)
        p.spin_b.setValue(1)
        self.assertEqual(p.find_commensurate(), [])
        self.assertIn("two different layers", p.label_found.text())

    def test_state_kept(self):
        p = self.panel
        p.add_layer()
        p.combo_contrast.setCurrentIndex(p.combo_contrast.findData("moire"))
        p.spin_corrugation.setValue(12.0)
        state = json.loads(json.dumps(p.state()))
        other = MoirePanel(store(self.id() + "b"))
        try:
            other.set_state(state)
            self.assertEqual(len(other.entries), 3)
            self.assertEqual(other.contrast(), "moire")
            self.assertEqual(other.corrugation(), 12.0)
            other.set_state({"layers": [{"material": "Gone", "twist": "x"}]})
            self.assertEqual(other.entries[0]["material"], "Graphene")                       # (unknown: graphene)
        finally:
            other.deleteLater()


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.settings = store(self.id())
        self.settings.remove(MATERIALS_KEY)
        self.dialog = SyntheticImageDialog(store=self.settings)
        self.opened = []
        self.dialog.open_dataset.connect(lambda ds, state: self.opened.append(ds))
        self.dialog.combo_model.setCurrentIndex(self.dialog.combo_model.findData("moire"))
        self.dialog.update_result()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        APP.processEvents()

    def test_channels_colours_and_note(self):
        d = self.dialog
        self.assertTrue(d.combo_show.isEnabled())
        dataset = d.dataset()
        self.assertEqual(dataset.name, "Synthetic moiré (Graphene, 5.00°)")
        self.assertEqual([c.name for c in dataset.channels],
                         ["Topography", "Layer 1: Graphene", "Layer 2: Graphene", "Stacking (moiré)"])
        self.assertEqual(dataset.channels[3].unit, "a.u.")
        self.assertIn("moiré period 2.821 nm", d.label_note.text())
        self.assertIn("Layers (top first)", dataset.metadata["Synthetic image"])
        d.combo_show.setCurrentIndex(d.combo_show.findData("colours"))
        d.update_result()
        self.assertFalse(d.picture._image.isNull())
        rgb = layer_colours(d._rendered.layers)
        self.assertEqual(rgb.shape, (256, 256, 3))
        d.spin_cols.setValue(64)
        d.spin_rows.setValue(64)
        d.update_result()
        self.assertIn("aliases", d.label_note.text())
        d.combo_model.setCurrentIndex(d.combo_model.findData("steps"))
        self.assertFalse(d.combo_show.isEnabled())
        self.assertEqual(len(d.dataset().channels), 1)

    def test_movie_frame_and_settings_kept(self):
        d = self.dialog
        movie = d.create_movie(1, 0.0, 6.0, 4, 0.2)
        self.assertIsInstance(movie, MovieData)
        self.assertEqual(len(movie.channels), 4)
        self.assertEqual(movie.frame_name(3), "layer 2 twist 6°")
        self.assertEqual(movie.frame_delay, 0.2)
        self.assertIs(self.opened[-1], movie)
        self.assertIsNone(d.create_movie(5, 0.0, 6.0, 4, 0.2))
        d.moire.frame_requested.emit(7.5 * NM)
        self.assertEqual((d.spin_width.value(), d.spin_height.value()), (7.5, 7.5))
        d.moire.add_layer()
        d.update_result()
        again = SyntheticImageDialog(store=self.settings)
        try:
            self.assertEqual(again.combo_model.currentData(), "moire")
            self.assertEqual(len(again.moire.entries), 3)
            self.assertEqual(again.dataset().name, "Synthetic moiré (3 layers: Graphene)")
        finally:
            again.deleteLater()


if __name__ == "__main__":
    unittest.main()
