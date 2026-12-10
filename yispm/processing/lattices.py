# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Surface lattices: the kinds of 2D lattices (Process ▸ Lattice, Synthetic image) and materials — a lattice and the
sites of its cell, each with a weight (how bright it shows in an image) —, the program's own and the user's
(Synthetic image ▸ Moiré lattice ▸ Materials).  No GUI code.

* :data:`KINDS`, :data:`FIXED_ANGLE`, :data:`EQUAL_SIDES`, :data:`BASES`: the kinds, the angle from a₁ to a₂ of each,
  those with |a₂| = |a₁| and the sites of their cells (fractions of a₁ and a₂).
* :class:`Material`: |a₁| (along X), |a₂|, the angle γ from a₁ to a₂ and the sites (u, v, weight); a material of a kind
  (:func:`material_of_kind`) or of one's own geometry (any vectors, any sites), saved as a dict (JSON).
* :data:`PRESETS`: 2D crystals and surfaces met in moiré systems — graphene, h-BN (B and N of different weights),
  transition metal dichalcogenides (their top chalcogen layer, or chalcogen and metal), the (111) surfaces of metals
  carrying graphene or h-BN, topological insulators, square lattices.  Surface lattice constants at room temperature.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

# The kinds of lattice: key -> name in the list
KINDS = {"hexagonal": "Hexagonal (triangular)", "square": "Square", "rectangular": "Rectangular",
         "centred_rectangular": "Centred rectangular", "oblique": "Oblique (two vectors)",
         "honeycomb": "Honeycomb (graphene)", "kagome": "Kagome"}
# The angle from V1 to V2 of each kind (degrees); oblique: one's own
FIXED_ANGLE = {"hexagonal": 60.0, "square": 90.0, "rectangular": 90.0, "centred_rectangular": 90.0,
               "honeycomb": 60.0, "kagome": 60.0}
EQUAL_SIDES = frozenset({"hexagonal", "square", "honeycomb", "kagome"})  # |V2| = |V1|
# The sites of a cell, as fractions of V1 and V2 (one site at the corner: the Bravais lattices)
BASES = {"centred_rectangular": ((0.0, 0.0), (0.5, 0.5)),
         "honeycomb": ((0.0, 0.0), (1 / 3, 1 / 3)),
         "kagome": ((0.0, 0.0), (0.5, 0.0), (0.0, 0.5))}
ANGSTROM = 1e-10
MAX_SITES = 64  # sites of a cell at most


@dataclasses.dataclass
class Material:
    """A surface lattice: |a₁| along X, |a₂| at the angle γ from it (counter-clockwise), the sites of the cell
    (fractions u of a₁, v of a₂) with their weights; ``kind``: the kind it was made as ("oblique": one's own)."""

    name: str
    a: float                                    # |a₁| (m)
    b: float                                    # |a₂| (m)
    gamma: float = 60.0                         # degrees
    basis: tuple[tuple[float, float, float], ...] = ((0.0, 0.0, 1.0),)
    kind: str = "hexagonal"
    note: str = ""                              # where it comes from, what the sites are

    def vectors(self) -> np.ndarray:
        """a₁ and a₂ as the columns of a 2 × 2 matrix (m)."""
        turn = math.radians(self.gamma)
        second = np.array([math.cos(turn), math.sin(turn)])
        second[np.abs(second) < 1e-15] = 0.0
        return np.array([[self.a, self.b * second[0]], [0.0, self.b * second[1]]])

    def cell_area(self) -> float:
        return abs(float(np.linalg.det(self.vectors())))

    def fractions(self) -> np.ndarray:
        """The sites of the cell: (u, v) rows."""
        return np.array([(u, v) for u, v, _w in self.basis], dtype=float).reshape(-1, 2)

    def weights(self) -> np.ndarray:
        return np.array([w for _u, _v, w in self.basis], dtype=float)

    def nearest(self) -> float:
        """The distance between nearest sites (m)."""
        matrix, fractions = self.vectors(), self.fractions()
        best = math.inf
        for f in fractions:
            for g in fractions:
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        d = float(np.hypot(*(matrix @ (g - f + np.array([di, dj])))))
                        if d > 1e-9 * self.a:
                            best = min(best, d)
        return best

    def checked(self) -> "Material":
        """The material if it makes a lattice (ValueError: why not); its sites' fractions brought into [0, 1)."""
        if not self.name.strip():
            raise ValueError("A material needs a name")
        for value, what in ((self.a, "|a₁|"), (self.b, "|a₂|")):
            if not (math.isfinite(value) and value > 0):
                raise ValueError(f"{what} must be above 0")
        if not math.isfinite(self.gamma) or abs(math.sin(math.radians(self.gamma))) < 0.02:
            raise ValueError("a₁ and a₂ must not lie along one line (γ far from 0° and 180°)")
        if not self.basis:
            raise ValueError("A material needs at least one site in its cell")
        if len(self.basis) > MAX_SITES:
            raise ValueError(f"At most {MAX_SITES} sites in a cell")
        sites = []
        for site in self.basis:
            if len(site) != 3 or not all(math.isfinite(float(x)) for x in site):
                raise ValueError("Each site needs u, v and a weight")
            u, v, w = (float(x) for x in site)
            sites.append((u % 1.0, v % 1.0, w))
        if not any(w for _u, _v, w in sites):
            raise ValueError("At least one site needs a weight other than 0")
        self.basis = tuple(sites)
        self.kind = self.kind if self.kind in KINDS else "oblique"
        return self

    def to_dict(self) -> dict:
        return {"name": self.name, "a": self.a, "b": self.b, "gamma": self.gamma,
                "basis": [list(site) for site in self.basis], "kind": self.kind, "note": self.note}

    @classmethod
    def from_dict(cls, data: dict) -> "Material":
        """A material as saved (ValueError if it is not one)."""
        try:
            return cls(name=str(data["name"]), a=float(data["a"]), b=float(data["b"]),
                       gamma=float(data.get("gamma", 60.0)),
                       basis=tuple(tuple(float(x) for x in site) for site in data.get("basis", [(0, 0, 1)])),
                       kind=str(data.get("kind", "oblique")), note=str(data.get("note", ""))).checked()
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Not a material: {exc}") from None


def material_of_kind(name: str, kind: str, a: float, b: float | None = None, gamma: float | None = None,
                     weights: tuple[float, ...] | None = None, note: str = "") -> Material:
    """A material of a kind of :data:`KINDS` (its angle, its sites), the sites weighted by ``weights`` (else 1)."""
    fractions = BASES.get(kind, ((0.0, 0.0),))
    weights = weights or (1.0,) * len(fractions)
    angle = FIXED_ANGLE.get(kind, gamma if gamma is not None else 75.0)
    second = a if kind in EQUAL_SIDES else (b if b is not None else a)
    return Material(name, a, second, angle, tuple((u, v, w) for (u, v), w in zip(fractions, weights)), kind,
                    note).checked()


def _preset(name: str, kind: str, a: float, b: float | None = None, weights=None, note: str = "") -> Material:
    return material_of_kind(name, kind, a * ANGSTROM, None if b is None else b * ANGSTROM, weights=weights, note=note)


PRESETS: tuple[Material, ...] = (
    _preset("Graphene", "honeycomb", 2.461, note="both carbon sublattices"),
    _preset("h-BN", "honeycomb", 2.504, weights=(0.6, 1.0), note="B (weight 0.6) and N (1)"),
    _preset("Graphite (HOPG), β sites", "hexagonal", 2.461, note="the carbon atoms seen by STM on graphite"),
    _preset("MoS₂ (S top layer)", "hexagonal", 3.160),
    _preset("MoS₂ (S and Mo)", "honeycomb", 3.160, weights=(1.0, 0.4), note="S (1) and Mo (0.4)"),
    _preset("MoSe₂ (Se top layer)", "hexagonal", 3.288),
    _preset("WS₂ (S top layer)", "hexagonal", 3.153),
    _preset("WSe₂ (Se top layer)", "hexagonal", 3.282),
    _preset("WSe₂ (Se and W)", "honeycomb", 3.282, weights=(1.0, 0.4), note="Se (1) and W (0.4)"),
    _preset("NbSe₂ (Se top layer)", "hexagonal", 3.445),
    _preset("CrI₃ (Cr honeycomb)", "honeycomb", 6.867),
    _preset("Bi₂Se₃(111)", "hexagonal", 4.143),
    _preset("Bi₂Te₃(111)", "hexagonal", 4.386),
    _preset("Au(111)", "hexagonal", 2.884),
    _preset("Ag(111)", "hexagonal", 2.889),
    _preset("Cu(111)", "hexagonal", 2.556),
    _preset("Pt(111)", "hexagonal", 2.775),
    _preset("Ir(111)", "hexagonal", 2.715),
    _preset("Ni(111)", "hexagonal", 2.492),
    _preset("Rh(111)", "hexagonal", 2.689),
    _preset("Ru(0001)", "hexagonal", 2.706),
    _preset("Cu(100)", "square", 2.556),
    _preset("FeSe (Se top layer)", "square", 3.765),
    _preset("NaCl(100), one kind of ion", "square", 3.988),
    _preset("Si(111)-(1×1)", "hexagonal", 3.840),
)


def preset(name: str) -> Material | None:
    return next((m for m in PRESETS if m.name == name), None)
