# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Datasets -> bytes -> datasets (used to copy/paste windows between program instances)."""

from __future__ import annotations

import dataclasses
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yispm.core import serialize
from yispm.core.data import SPMData
from yispm.io import load_file
from yispm.io.createc import read_vert_line

from . import synthetic_files as sf

REAL = Path(__file__).resolve().parents[1] / "Real file examples"


def assert_same(test: unittest.TestCase, a, b, where: str = "") -> None:
    """Deep comparison of dataclasses, arrays (NaN = NaN), dicts, lists and values."""
    test.assertIs(type(a), type(b), where)
    if dataclasses.is_dataclass(a):
        for f in dataclasses.fields(a):
            assert_same(test, getattr(a, f.name), getattr(b, f.name), f"{where}.{f.name}")
    elif isinstance(a, np.ndarray):
        np.testing.assert_array_equal(a, b, err_msg=where)
        test.assertEqual(a.dtype, b.dtype, where)
    elif isinstance(a, dict):
        test.assertEqual(list(a), list(b), where)
        for key in a:
            assert_same(test, a[key], b[key], f"{where}[{key!r}]")
    elif isinstance(a, (list, tuple)):
        test.assertEqual(len(a), len(b), where)
        for k, (x, y) in enumerate(zip(a, b)):
            assert_same(test, x, y, f"{where}[{k}]")
    elif isinstance(a, float) and np.isnan(a):
        test.assertTrue(np.isnan(b), where)
    else:
        test.assertEqual(a, b, where)


class SerializeTests(unittest.TestCase):
    def round_trip(self, dataset: SPMData, extra=None):
        copy, extra_back = serialize.from_bytes(serialize.to_bytes(dataset, extra))
        assert_same(self, dataset, copy, dataset.name)
        return copy, extra_back

    def test_synthetic_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            grid_path, _ = sf.write_nanonis_3ds(folder / "grid.3ds")
            for path in (sf.write_nanonis_sxm(folder / "scan.sxm"), sf.write_nanonis_dat(folder / "spec.dat"),
                         grid_path, sf.write_wsxm_curve(folder / "iv.cur")):
                for dataset in load_file(path):
                    self.round_trip(dataset)
            self.round_trip(read_vert_line(sf.write_createc_line(folder, n=3)))

    def test_extra_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            dataset = load_file(sf.write_nanonis_sxm(Path(tmp) / "scan.sxm"))[0]
        state = {"channel": 2, "levels": [0.5, 1.5], "colormap": "viridis", "range": [[0, 1], [0, 2]]}
        _, extra = self.round_trip(dataset, {"state": state})
        self.assertEqual(extra["state"], state)

    @unittest.skipUnless(REAL.exists(), "real files not available")
    def test_real_files_of_every_kind(self):
        for relative in ("WSxM data format/cits/SI1CIT01.CIT",              # grid + topography
                         "Nanonis/GS_TaSSe_240206_340mK_001.3ds",          # grid, positions, parameters
                         "Bruker AFM data/Graphene_Flake_d_00000.0_00001.spm",
                         "Park Systems AFM Data/Gr-hBN_S4_Z Height_Forward_001.tiff",
                         "Nanosurf AFM data/spectroscopy.nid",             # force map + incomplete image
                         "Nanosurf AFM data/thermal.nid"):                 # curves with their own x
            with self.subTest(file=relative):
                for dataset in load_file(REAL / relative):
                    self.round_trip(dataset)

    def test_refuses_foreign_data(self):
        with self.assertRaises(Exception):
            serialize.from_bytes(b"not a copied dataset")


if __name__ == "__main__":
    unittest.main()
