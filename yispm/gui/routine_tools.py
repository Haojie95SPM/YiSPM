# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""More of the program's tools as blocks of the Programming interface (user's wish): the Process and Advanced process
menus' tools that need no clicking on the data — local fits on an area, Unrotate, line drift, Lawler–Fujita (its
Bragg peaks found by itself), recalibration, masks, correlations, step heights, curvature, profiles, radial averages,
curve recalibration, subtraction, alignment, peaks, fits and baselines, gap and Kondo estimates, KPFM, force
deconvolution, spectra and feature maps of grids, ratio maps, GPA, MFM — and pictures in 3D, 3D models (STL),
animated GIFs and movies.  Each one calls the program's own function, as the menu does.

An area or a point of an image is given in % of its width and height (left, top...): the same part of every image
of a run, whatever its pixels.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from ..core.data import Axis, Channel, GridData, ImageData, MovieData, SpectrumData
from ..core.units import format_quantity, parse_quantity
from ..processing import geometry
from ..processing import image as ip
from .routine_blocks import (CURVES, GRID, IMAGE, LIST, NAMES_IN, NUMBER, VALUES, Block, Param, Port, _curves_xy,
                             _grid_image, _range, _values, channel_of, output_path, picture, pixel_size, wired_names,
                             with_values)

IMAGE_IN, IMAGE_OUT = (Port("Image", (IMAGE,)),), (Port("Image", IMAGE),)
CURVES_IN, CURVES_OUT = (Port("Curves", (CURVES,)),), (Port("Curves", CURVES),)
VALUES_OUT = (Port("Values", VALUES),)


def _area_params(left=25.0, top=25.0, width=50.0, height=50.0) -> tuple[Param, ...]:
    return (Param("left", "Left", "float", left, minimum=0, maximum=99, suffix=" %"),
            Param("top", "Top", "float", top, minimum=0, maximum=99, suffix=" %"),
            Param("width", "Width", "float", width, minimum=1, maximum=100, suffix=" %"),
            Param("height", "Height", "float", height, minimum=1, maximum=100, suffix=" %"))


def _point_params(x=50.0, y=50.0, prefix="", label="") -> tuple[Param, ...]:
    return (Param(f"{prefix}x", f"{label}X", "float", x, minimum=0, maximum=100, suffix=" % of the width"),
            Param(f"{prefix}y", f"{label}Y", "float", y, minimum=0, maximum=100, suffix=" % from the top"))


def area_of(shape: tuple[int, int], p: dict) -> tuple[int, int, int, int]:
    """(row0, row1, col0, col1) of the area given in % (left, top, width, height) of an image of ``shape``."""
    ny, nx = shape[:2]
    c0, r0 = int(round(nx * float(p["left"]) / 100)), int(round(ny * float(p["top"]) / 100))
    c1 = min(nx, c0 + max(1, int(round(nx * float(p["width"]) / 100))))
    r1 = min(ny, r0 + max(1, int(round(ny * float(p["height"]) / 100))))
    if c1 - c0 < 2 or r1 - r0 < 2:
        raise ValueError("The area must be at least 2 × 2 pixels")
    return r0, r1, c0, c1


def point_of(shape: tuple[int, int], p: dict, prefix: str = "") -> tuple[float, float]:
    """(row, column) — fractional pixels from the top left — of the point given in % of the image."""
    ny, nx = shape[:2]
    return (float(p[f"{prefix}y"]) / 100 * (ny - 1), float(p[f"{prefix}x"]) / 100 * (nx - 1))


def _get(result, name: str):
    """A result's ``name``: its value, whether a property or a method."""
    value = getattr(result, name)
    return value() if callable(value) else value


def _xy_unit(image: ImageData) -> str:
    return image.axes[0].unit if image.axes else image.xy_unit


def _quantity(text: str, name: str) -> float | None:
    """A value typed with its unit (None: empty)."""
    if not str(text).strip():
        return None
    value, _unit = parse_quantity(str(text))
    if not math.isfinite(value):
        raise ValueError(f"{name}: “{text}” is not a value (e.g. 10 nm, 0.1)")
    return value


def _new_curves(source, x: np.ndarray, channels: list[Channel], x_name: str, x_unit: str, name: str) -> SpectrumData:
    return SpectrumData(name=name, source_path=source.source_path, source_format=source.source_format,
                        x=Axis(name=x_name, unit=x_unit, values=np.asarray(x, dtype=float)), channels=channels,
                        metadata=getattr(source, "metadata", {}), info=dict(getattr(source, "info", {})))


# ---------------------------------------------------------------- image processing
def _local_fit(inputs, p, state):
    image = inputs["Image"]
    z = channel_of(image).data
    region = list(area_of(z.shape, p))
    if p["kind"] == "plane":
        step = {"step": ip.LOCAL_PLANE, "regions": [region]}
    elif p["kind"] == "fit2":
        step = {"step": ip.LOCAL_FIT2, "regions": [region]}
    else:
        step = {"step": ip.LOCAL_POLY_FIT, "order": int(p["order"]), "regions": [region]}
    return {"Image": with_values(image, ip.apply_history(z, [step]), ip.image_step_text(step), step=step)}


# ---------------------------------------------------------------- corrections
def _unrotate(inputs, p, state):
    from ..processing.distortion import SYMMETRIES, rotation_corrections

    image = inputs["Image"]
    pixel = pixel_size(image)
    results, best = rotation_corrections(channel_of(image).data, pixel)
    order = best if p["symmetry"] == "auto" else int(p["symmetry"])
    if order not in results:
        raise ValueError(f"No {p['symmetry']}-fold direction found")
    angle = results[order].angle
    z = geometry.rotate(channel_of(image).data, angle, pixel, bool(p["expand"]))
    ny, nx = z.shape
    frame = {} if image.axes else {"x_size": nx * pixel[1], "y_size": ny * pixel[0], "angle": image.angle + angle}
    return {"Image": with_values(image, z, f"unrotated ({SYMMETRIES.get(order, order)}: {angle:+.2f}°)", **frame),
            "Angle": float(angle)}


def _line_drift(inputs, p, state):
    from ..processing.distortion import scan_drift, shift_rows

    image = inputs["Image"]
    z = channel_of(image).data
    drift = scan_drift(z, int(p["search"]))
    return {"Image": with_values(image, shift_rows(z, drift.smoothed), "line drift corrected")}


def _lawler_fujita(inputs, p, state):
    from ..processing.drift import lattice_peaks
    from ..processing.lawler_fujita import LFSettings, lawler_fujita

    image = inputs["Image"]
    z = channel_of(image).data
    pixel = pixel_size(image)
    peaks = lattice_peaks(z, pixel)
    if len(peaks) < 2:
        raise ValueError("No lattice found (fewer than two Bragg peaks)")
    result = lawler_fujita(z, LFSettings(peaks=peaks, sigma=float(p["sigma"]), lattice=p["lattice"]), pixel)
    if p["output"] == "corrected":
        return {"Image": with_values(image, result.corrected, f"Lawler–Fujita corrected ({p['lattice']} lattice)")}
    ux, uy = result.displacement() if callable(getattr(result, "displacement", None)) else (result.ux, result.uy)
    field = {"ux": ux, "uy": uy, "u": np.hypot(ux, uy)}[p["output"]]
    return {"Image": with_values(image, field, f"Lawler–Fujita displacement {p['output']}", unit=_xy_unit(image),
                                 name=f"Displacement {p['output']}")}


def _recalibrate(inputs, p, state):
    image = inputs["Image"]
    z = channel_of(image).data * float(p["z_factor"]) + float(p["z_offset"])
    frame = {}
    width, height = _quantity(p["width"], "Width"), _quantity(p["height"], "Height")
    if not image.axes:
        if width is not None:
            frame["x_size"] = width
        if height is not None:
            frame["y_size"] = height
    unit = p["unit"].strip() or None
    return {"Image": with_values(image, z, "recalibrated", unit=unit, **frame)}


# ---------------------------------------------------------------- masks (an image of 0 and 1)
def _mask_image(image: ImageData, mask: np.ndarray, text: str) -> ImageData:
    return with_values(image, np.asarray(mask, dtype=float), text, unit="", name="Mask")


def _as_mask(image: ImageData, shape: tuple[int, int]) -> np.ndarray:
    mask = np.asarray(channel_of(image).data, dtype=float)
    if mask.shape != shape:
        raise ValueError(f"The mask has {mask.shape[1]} × {mask.shape[0]} pixels, the image {shape[1]} × {shape[0]}")
    return np.nan_to_num(mask) > 0.5


def _levels(z: np.ndarray, p: dict) -> tuple[float, float]:
    finite = z[np.isfinite(z)]
    if not finite.size:
        raise ValueError("No value in the image")
    low, high = float(finite.min()), float(finite.max())
    one = _quantity(p["value1"], "Level") if p["value1"].strip() else low + (high - low) * float(p["level1"]) / 100
    two = _quantity(p["value2"], "Level 2") if p["value2"].strip() else low + (high - low) * float(p["level2"]) / 100
    return one, two


def _mask_threshold(inputs, p, state):
    image = inputs["Image"]
    z = np.asarray(channel_of(image).data, dtype=float)
    one, two = _levels(z, p)
    low, high = sorted((one, two))
    with np.errstate(invalid="ignore"):
        mask = {"above": z > one, "below": z < one, "between": (z >= low) & (z <= high),
                "outside": (z < low) | (z > high)}[p["mode"]]
    return {"Mask": _mask_image(image, mask & np.isfinite(z), f"mask: values {p['mode']}")}


def _mask_scars(inputs, p, state):
    from ..processing.defects import mark_scars

    image = inputs["Image"]
    mask = mark_scars(channel_of(image).data, float(p["threshold"]), int(p["min_length"]), int(p["max_width"]),
                      p["kind"])
    return {"Mask": _mask_image(image, mask, "mask: scars")}


def _mask_combine(inputs, p, state):
    a = inputs["A"]
    ma = _as_mask(a, channel_of(a).data.shape)
    if p["op"] == "not":
        mask = ~ma
    else:
        mb = _as_mask(inputs["B"], ma.shape)
        mask = {"and": ma & mb, "or": ma | mb, "xor": ma ^ mb, "minus": ma & ~mb}[p["op"]]
    return {"Mask": _mask_image(a, mask, f"mask {p['op']}")}


def _fill_mask(inputs, p, state):
    from ..processing.defects import fill_laplace

    image = inputs["Image"]
    z = channel_of(image).data
    return {"Image": with_values(image, fill_laplace(z, _as_mask(inputs["Mask"], z.shape)), "masked data interpolated")}


def _level_outside(inputs, p, state):
    image = inputs["Image"]
    z = channel_of(image).data
    mask = _as_mask(inputs["Mask"], z.shape)
    fitted = ~mask if p["where"] == "outside" else mask
    return {"Image": with_values(image, ip.subtract_surface(z, fitted, int(p["order"])),
                                 f"{'plane' if int(p['order']) == 1 else '2nd-order fit'} {p['where']} the mask")}


def _apply_mask(inputs, p, state):
    image = inputs["Image"]
    z = np.array(channel_of(image).data, dtype=float)
    mask = _as_mask(inputs["Mask"], z.shape)
    keep = mask if p["keep"] == "inside" else ~mask
    z[~keep] = np.nan if p["fill"] == "nodata" else float(p["value"])
    return {"Image": with_values(image, z, f"kept {p['keep']} the mask")}


def _mask_coverage(inputs, p, state):
    mask = np.nan_to_num(np.asarray(channel_of(inputs["Mask"]).data, dtype=float)) > 0.5
    return {"Values": _values(("Coverage", float(mask.mean()) if mask.size else math.nan, ""),
                              ("Pixels", float(mask.sum()), ""))}


# ---------------------------------------------------------------- analysis
def _shift_axes(image: ImageData, shape: tuple[int, int]) -> list[Axis]:
    dy, dx = pixel_size(image)
    unit = _xy_unit(image)
    ny, nx = shape
    return [Axis(name="Δx", unit=unit, values=(np.arange(nx) - nx // 2) * dx),
            Axis(name="Δy", unit=unit, values=(np.arange(ny) - ny // 2) * dy)]


def _correlation(inputs, p, state):
    from ..processing.analysis import correlation

    a = inputs["A"]
    b = inputs.get("B")
    za = channel_of(a).data
    zb = channel_of(b).data if isinstance(b, ImageData) else None
    if zb is not None and zb.shape != za.shape:
        raise ValueError("The two images must have the same pixels")
    values = correlation(za, zb, periodic=bool(p["periodic"]))
    if p["normalise"]:
        centre = values[values.shape[0] // 2, values.shape[1] // 2]
        values = values / centre if centre else values
    what = "autocorrelation" if zb is None else "cross-correlation"
    unit = "" if p["normalise"] else (f"{channel_of(a).unit}²" if zb is None else
                                      f"{channel_of(a).unit}·{channel_of(b).unit}")
    out = with_values(a, values[::-1] if False else values, what, unit=unit, name=what.capitalize())
    return {"Image": dataclasses.replace(out, axes=_shift_axes(a, values.shape), x_size=0.0, y_size=0.0)}


def _intensity_histogram(inputs, p, state):
    from ..processing.analysis import intensity_histogram

    a, b = inputs["A"], inputs["B"]
    sigma = float(p["sigma"]) if float(p["sigma"]) > 0 else None
    found = intensity_histogram(channel_of(a).data, channel_of(b).data, int(p["bins"]), sigma)
    counts = np.asarray(found.counts, dtype=float)
    axes = [Axis(name=channel_of(a).name, unit=channel_of(a).unit, values=np.asarray(found.a_centres)),
            Axis(name=channel_of(b).name, unit=channel_of(b).unit, values=np.asarray(found.b_centres))]
    if counts.shape != (len(found.b_centres), len(found.a_centres)):
        counts = counts.T
    image = ImageData(name=f"{a.name} vs {b.name}", source_path=a.source_path, source_format="Intensity histogram",
                      channels=[Channel(name="Count", unit="", data=counts[::-1])], x_size=0.0, y_size=0.0, axes=axes)
    return {"Image": image, "Values": _values(("Correlation r", found.r, ""), ("Slope", found.slope, ""),
                                              ("Intercept", found.intercept, channel_of(b).unit),
                                              ("Pixels used", found.used, ""))}


def _step_height(inputs, p, state):
    from ..processing.terraces import fit_terraces, segment_terraces

    image = inputs["Image"]
    z = channel_of(image).data
    labels = segment_terraces(z, float(p["threshold"]), int(p["min_area"]), int(p["grow"]))
    fit = fit_terraces(z, labels, int(p["degree"]), p["mode"])
    unit = channel_of(image).unit
    count = _get(fit, "count")
    return {"Values": _values(("Step height", fit.step, unit), ("Step height error", fit.step_error, unit),
                              ("Terraces", float(count), ""), ("Residual RMS", fit.residual_rms, unit)),
            "Image": with_values(image, fit.levelled(z), "terraces levelled")}


def _curvature(inputs, p, state):
    from ..processing.curvature import fit_curvature

    image = inputs["Image"]
    z = channel_of(image).data
    dy, dx = pixel_size(image)
    fit = fit_curvature(z, (0.0, 0.0, z.shape[1] * dx, z.shape[0] * dy))
    radii = list(_get(fit, "radii"))
    unit = _xy_unit(image)
    c1, c2 = (float(c) for c in list(fit.curvatures)[:2])
    a1 = float(list(fit.angles)[0]) if len(fit.angles) else math.nan
    return {"Values": _values(("Curvature 1", c1, f"1/{unit}" if unit else ""), ("Curvature 2", c2,
                                                                                 f"1/{unit}" if unit else ""),
                              ("Radius 1", float(radii[0]), unit), ("Radius 2", float(radii[1]), unit),
                              ("Angle 1", a1, "°"), ("Residual RMS", fit.residual_rms, channel_of(image).unit))}


def _profile(inputs, p, state):
    image = inputs["Image"]
    z = np.asarray(channel_of(image).data, dtype=float)
    r0, c0 = point_of(z.shape, p, "start_")
    r1, c1 = point_of(z.shape, p, "end_")
    dy, dx = pixel_size(image)
    length_px = math.hypot(r1 - r0, c1 - c0)
    count = int(p["points"]) or max(2, int(round(length_px)) + 1)
    t = np.linspace(0.0, 1.0, count)
    rows, cols = r0 + (r1 - r0) * t, c0 + (c1 - c0) * t
    values = geometry.bilinear(z, rows, cols)
    distance = t * math.hypot((r1 - r0) * dy, (c1 - c0) * dx)
    channel = Channel(name=channel_of(image).name, unit=channel_of(image).unit, data=np.asarray(values, dtype=float),
                      meta={"Processing": ["profile"]})
    return {"Curves": _new_curves(image, distance, [channel], "Distance", _xy_unit(image), f"{image.name} (profile)")}


def _average_profile(inputs, p, state):
    image = inputs["Image"]
    z = np.asarray(channel_of(image).data, dtype=float)
    dy, dx = pixel_size(image)
    if p["along"] == "x":
        values, x = np.nanmean(z, axis=0), (np.arange(z.shape[1]) + 0.5) * dx
    else:
        values, x = np.nanmean(z, axis=1)[::-1], (np.arange(z.shape[0]) + 0.5) * dy
    channel = Channel(name=channel_of(image).name, unit=channel_of(image).unit, data=values,
                      meta={"Processing": [f"average profile along {p['along']}"]})
    return {"Curves": _new_curves(image, x, [channel], p["along"].upper(), _xy_unit(image),
                                  f"{image.name} (average profile)")}


def _value_at(inputs, p, state):
    image = inputs["Image"]
    z = np.asarray(channel_of(image).data, dtype=float)
    row, col = point_of(z.shape, p)
    return {"Number": float(geometry.bilinear(z, np.array([row]), np.array([col]))[0])}


def _radial_average(inputs, p, state):
    from ..processing.spectral_maps import radial_profile

    image = inputs["Image"]
    z = np.asarray(channel_of(image).data, dtype=float)
    dy, dx = pixel_size(image)
    centre = point_of(z.shape, p)
    r_max = float(p["radius"]) / 100 * z.shape[1] * dx
    r, mean, std, _count = radial_profile(z, [centre], (dy, dx), r_max, float(p["ring"]) * max(dx, dy))
    unit = channel_of(image).unit
    channels = [Channel(name=f"{channel_of(image).name} (radial mean)", unit=unit, data=np.asarray(mean, float)),
                Channel(name="Standard deviation", unit=unit, data=np.asarray(std, float))]
    return {"Curves": _new_curves(image, r, channels, "Radius", _xy_unit(image), f"{image.name} (radial average)")}


# ---------------------------------------------------------------- curves
def _curve_recalibrate(inputs, p, state):
    curves = inputs["Curves"]
    channels = []
    for channel, x, y in _curves_xy(curves):
        channels.append(dataclasses.replace(channel, data=y * float(p["y_factor"]) + float(p["y_offset"]),
                                            unit=p["y_unit"].strip() or channel.unit,
                                            x=None if channel.x is None else x * float(p["x_factor"]) +
                                            float(p["x_offset"])))
    axis = Axis(name=p["x_name"].strip() or curves.x.name, unit=p["x_unit"].strip() or curves.x.unit,
                values=np.asarray(curves.x.values, float) * float(p["x_factor"]) + float(p["x_offset"]))
    return {"Curves": dataclasses.replace(curves, x=axis, channels=channels)}


def _curve_subtract(inputs, p, state):
    a, b = inputs["A"], inputs["B"]
    others = _curves_xy(b)
    if not others:
        raise ValueError("B has no curve")
    _c, xb, yb = others[0]
    order = np.argsort(xb)
    channels = []
    for channel, x, y in _curves_xy(a):
        reference = np.interp(x, xb[order], yb[order], left=np.nan, right=np.nan)
        channels.append(dataclasses.replace(channel, data=y - float(p["factor"]) * reference,
                                            meta={**channel.meta, "Processing": [*channel.meta.get("Processing", []),
                                                                                 f"− {float(p['factor']):g} × B"]}))
    return {"Curves": dataclasses.replace(a, channels=channels)}


def _curve_merge(inputs, p, state):
    a, b = inputs["A"], inputs["B"]
    extra = [dataclasses.replace(c, x=x) for c, x, _y in _curves_xy(b)]
    own = [dataclasses.replace(c, x=x) if len(x) != len(a.x.values) else c for c, x, _y in _curves_xy(a)]
    return {"Curves": dataclasses.replace(a, channels=own + extra, name=f"{a.name} + {b.name}")}


def _curve_pick(inputs, p, state):
    curves = inputs["Curves"]
    index = int(p["index"])
    if not -len(curves.channels) <= index < len(curves.channels):
        raise ValueError(f"No curve {index} of {len(curves.channels)} (0: the first, −1: the last)")
    return {"Curves": dataclasses.replace(curves, channels=[curves.channels[index]])}


def _curve_align(inputs, p, state):
    from ..processing.graphs import align_curves

    curves = inputs["Curves"]
    found = _curves_xy(curves)
    alignment = align_curves([(x, y) for _c, x, y in found], int(p["reference"]) if p["reference"] >= 0 else None)
    channels = [dataclasses.replace(c, x=x + s.shift) for (c, x, _y), s in zip(found, alignment.shifts)]
    return {"Curves": dataclasses.replace(curves, channels=channels)}


def _curves_to_image(inputs, p, state):
    curves = inputs["Curves"]
    found = _curves_xy(curves)
    if not found:
        raise ValueError("No curve")
    x = found[0][1]
    rows = [np.interp(x, np.sort(cx), cy[np.argsort(cx)]) for _c, cx, cy in found]
    z = np.array(rows[::-1], dtype=float)  # (the first curve at the bottom)
    axes = [Axis(name=curves.x.name, unit=curves.x.unit, values=np.asarray(x, float)),
            Axis(name="Curve", unit="", values=np.arange(1, len(rows) + 1, dtype=float))]
    return {"Image": ImageData(name=f"{curves.name} (image)", source_path=curves.source_path,
                               source_format=curves.source_format,
                               channels=[Channel(name=found[0][0].name, unit=found[0][0].unit, data=z)],
                               x_size=0.0, y_size=0.0, axes=axes, info=dict(curves.info))}


def _curve_statistics(inputs, p, state):
    from ..processing.graphs import curve_statistics

    curves = inputs["Curves"]
    found = []
    for channel, x, y in _curves_xy(curves):
        tag = f"{channel.label}: " if len(curves.channels) > 1 else ""
        for name, value in curve_statistics(x, y).items():
            if isinstance(value, (int, float, np.floating)):
                found.append((f"{tag}{name}", float(value), ""))
    return {"Values": _values(*found)}


# ---------------------------------------------------------------- fitting & peaks
def _first_curve(curves: SpectrumData):
    found = _curves_xy(curves)
    if not found:
        raise ValueError("No curve")
    channel, x, y = found[0]
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3:
        raise ValueError("Fewer than 3 points in the curve")
    return channel, x[ok], y[ok]


def _find_peaks(inputs, p, state):
    from ..processing.graphs import graph_peaks

    curves = inputs["Curves"]
    channel, x, y = _first_curve(curves)
    peaks = graph_peaks(x, y, int(p["count"]), p["order"], p["background"], bool(p["dips"]))
    xu, yu = curves.x.unit, channel.unit
    found = [("Count", float(len(peaks)), "")]
    for k, peak in enumerate(peaks, 1):
        found += [(f"Peak {k} position", peak.position, xu), (f"Peak {k} value", peak.value, yu),
                  (f"Peak {k} height", peak.height, yu), (f"Peak {k} width", peak.width, xu),
                  (f"Peak {k} prominence", peak.prominence, yu)]
    return {"Values": _values(*found)}


def _polyfit(order_of):
    def run(inputs, p, state):
        from ..processing.fitting import linear_fit, polynomial_fit

        curves = inputs["Curves"]
        channel, x, y = _first_curve(curves)
        order = order_of(p)
        fit = linear_fit(x, y) if order == 1 else polynomial_fit(x, y, order)
        coefficients, errors = list(_get(fit, "coefficients")), list(_get(fit, "errors"))
        names = ["Intercept", "Slope"] if order == 1 else [f"c{k}" for k in range(len(coefficients))]
        found = []
        for k, (name, value, error) in enumerate(zip(names, coefficients, errors)):
            unit = channel.unit if k == 0 else (f"{channel.unit}/{curves.x.unit}" + (f"^{k}" if k > 1 else ""))
            found += [(name, value, unit), (f"{name} error", error, unit)]
        found.append(("R²", float(_get(fit, "r2")), ""))
        fitted = Channel(name=f"{channel.name} (fit)", unit=channel.unit, data=np.asarray(fit.evaluate(x), float))
        return {"Values": _values(*found),
                "Curves": _new_curves(curves, x, [fitted], curves.x.name, curves.x.unit, f"{curves.name} (fit)")}
    return run


BASELINES = {"polynomial": "Polynomial", "ends": "Through the ends", "als": "Asymmetric least squares",
             "shirley": "Shirley", "minimum": "Constant (the minimum)"}


def _baseline(inputs, p, state):
    from ..processing import peaks

    curves = inputs["Curves"]
    channels = []
    for channel, x, y in _curves_xy(curves):
        order = np.argsort(x)
        xs, ys = x[order], y[order]
        if p["method"] == "polynomial":
            line = peaks.polynomial_baseline(xs, ys, int(p["order"]))
        elif p["method"] == "ends":
            line = peaks.end_points_baseline(xs, ys, float(p["percent"]), int(p["order"]))
        elif p["method"] == "als":
            line = peaks.als_baseline(ys, float(p["smoothness"]), float(p["asymmetry"]))
        elif p["method"] == "shirley":
            line = peaks.shirley_baseline(xs, ys)
        else:
            line = np.full_like(ys, np.nanmin(ys))
        treated = np.empty_like(y)
        treated[order] = peaks.treat(ys, np.asarray(line, float), p["treatment"])
        channels.append(dataclasses.replace(channel, data=treated, meta={
            **channel.meta, "Processing": [*channel.meta.get("Processing", []),
                                           f"baseline {BASELINES[p['method']].lower()} ({p['treatment']})"]}))
    return {"Curves": dataclasses.replace(curves, channels=channels)}


def _estimate(function_name: str):
    def run(inputs, p, state):
        from ..processing import gap, kondo

        curves = inputs["Curves"]
        channel, x, y = _first_curve(curves)
        estimate = getattr(gap if function_name == "estimate_gap" else kondo, function_name)(x, y)
        found = []
        for name, value in estimate.items():
            if isinstance(value, (int, float, np.floating)) and not isinstance(value, bool):
                energy = any(word in name.lower() for word in ("delta", "centre", "center", "gamma", "width", "hwhm",
                                                               "fwhm", "position", "energy"))
                found.append((name, float(value), curves.x.unit if energy else ""))
        if not found:
            raise ValueError("Nothing could be estimated")
        return {"Values": _values(*found)}
    return run


def _kpfm(inputs, p, state):
    from ..processing.kpfm import fit_curves

    curves = inputs["Curves"]
    found = _curves_xy(curves)
    low, high = _quantity(p["low"], "From"), _quantity(p["high"], "To")
    fits = fit_curves([(x, y) for _c, x, y in found], low, high)
    vcpd = np.atleast_1d(np.asarray(fits.vcpd() if callable(getattr(fits, "vcpd", None)) else fits.vertex, float))
    values = [("V_CPD", float(np.nanmean(vcpd)), curves.x.unit)]
    if len(vcpd) > 1:
        values.append(("V_CPD spread", float(np.nanstd(vcpd)), curves.x.unit))
    values.append(("R²", float(np.nanmean(np.atleast_1d(np.asarray(fits.r2, float)))), ""))
    return {"Values": _values(*values)}


def _force_deconvolution(inputs, p, state):
    from ..processing.force_deconvolution import DeconvolutionSettings, deconvolve

    curves = inputs["Curves"]
    channel, z, df = _first_curve(curves)
    settings = DeconvolutionSettings(method=p["method"], f0=float(p["f0"]), k=float(p["k"]),
                                     amplitude=float(p["amplitude"]))
    result = deconvolve(z, df, settings)
    channels = [Channel(name="Force", unit="N", data=np.asarray(result.force, float)),
                Channel(name="Energy", unit="J", data=np.asarray(result.energy, float))]
    return {"Curves": _new_curves(curves, result.z, channels, curves.x.name, curves.x.unit, f"{curves.name} (force)")}


# ---------------------------------------------------------------- grids
def _sorted_cube(grid: GridData) -> tuple[np.ndarray, np.ndarray]:
    energies = np.asarray(grid.sweep.values, dtype=float)
    order = np.argsort(energies)
    return np.asarray(channel_of(grid).data, dtype=float)[:, :, order], energies[order]


def _grid_spectrum(inputs, p, state):
    grid = inputs["Grid"]
    data = np.asarray(channel_of(grid).data, dtype=float)
    row, col = (int(round(v)) for v in point_of(data.shape, p))
    channel = Channel(name=channel_of(grid).name, unit=channel_of(grid).unit, data=data[row, col, :].copy(),
                      meta={"Processing": [f"spectrum at ({col + 1}, {row + 1})"]})
    return {"Curves": _new_curves(grid, grid.sweep.values, [channel], grid.sweep.name, grid.sweep.unit,
                                  f"{grid.name} (point)")}


def _grid_area(inputs, p, state):
    from ..processing.spectra import nanmean

    grid = inputs["Grid"]
    data = np.asarray(channel_of(grid).data, dtype=float)
    r0, r1, c0, c1 = area_of(data.shape, p)
    part = data[r0:r1, c0:c1, :].reshape(-1, data.shape[2])
    channel = Channel(name=f"{channel_of(grid).name} (area average)", unit=channel_of(grid).unit,
                      data=nanmean(part, axis=0), meta={"Processing": [f"average of {len(part)} spectra"]})
    return {"Curves": _new_curves(grid, grid.sweep.values, [channel], grid.sweep.name, grid.sweep.unit,
                                  f"{grid.name} (area)")}


def _feature_map(inputs, p, state):
    from ..processing.spectral_maps import MEASURE_QUANTITIES, Measure, feature_maps

    grid = inputs["Grid"]
    cube, energies = _sorted_cube(grid)
    low = _quantity(p["low"], "From")
    high = _quantity(p["high"], "To")
    low = 0.0 if low is None else low
    high = low if high is None else high
    kind = p["measure"]
    quantity = p["quantity"] if p["quantity"] in MEASURE_QUANTITIES[kind] else MEASURE_QUANTITIES[kind][0]
    maps = feature_maps(cube, energies, [Measure(kind, low, high)], float(p["smooth"]))
    unit = {"energy": grid.sweep.unit, "fwhm": grid.sweep.unit, "integral": f"{channel_of(grid).unit}·"
            f"{grid.sweep.unit}", "area": f"{channel_of(grid).unit}·{grid.sweep.unit}"}.get(quantity,
                                                                                            channel_of(grid).unit)
    return {"Image": _grid_image(grid, maps[0][quantity], f"{kind} {quantity}", unit,
                                 f"feature map: {kind} {quantity}")}


def _ratio_maps(inputs, p, state):
    from ..processing.spectral_maps import ratio_stack

    grid = inputs["Grid"]
    cube, energies = _sorted_cube(grid)
    low = _quantity(p["low"], "From") or 0.0
    high = _quantity(p["high"], "To")
    high = float(np.nanmax(energies)) if high is None else high
    e, stack, _gap = ratio_stack(cube, energies, low, high, bool(p["absolute"]))
    stack = np.asarray(stack, dtype=float)
    name = "R" if p["absolute"] else "Z"
    return {"Grid": dataclasses.replace(grid, sweep=Axis(name=grid.sweep.name, unit=grid.sweep.unit,
                                                         values=np.asarray(e, float)),
                                        channels=[Channel(name=f"{name} ratio of {channel_of(grid).name}", unit="",
                                                          data=stack)])}


GRID_STEPS = {"plane": "Plane", "fit2": "2nd-order fit", "flatten": "Flatten", "smooth": "Smooth 3 × 3",
              "gaussian": "Gaussian smooth (1.5 px)", "median": "Median 3 × 3"}


def _grid_process(inputs, p, state):
    grid = inputs["Grid"]
    step = {"gaussian": {"step": ip.GAUSSIAN_SMOOTH, "x": 1.5, "y": 1.5},
            "median": {"step": "rank_filter", "filter": "median", "size": 3}}.get(p["step"], p["step"])
    data = np.asarray(channel_of(grid).data, dtype=float)
    out = np.stack([ip.apply_history(data[:, :, k], [step]) for k in range(data.shape[2])], axis=2)
    channel = channel_of(grid)
    meta = {**channel.meta, "Processing": [*channel.meta.get("Processing", []), f"{GRID_STEPS[p['step']]} on every "
                                                                                 "map"]}
    return {"Grid": dataclasses.replace(grid, channels=[dataclasses.replace(channel, data=out, meta=meta)])}


# ---------------------------------------------------------------- advanced
GPA_OUTPUTS = {"phase1": "Phase of peak 1", "phase2": "Phase of peak 2", "amplitude1": "Amplitude of peak 1",
               "amplitude2": "Amplitude of peak 2", "exx": "Strain εxx", "eyy": "Strain εyy", "exy": "Strain εxy",
               "dilatation": "Dilatation", "rotation": "Rotation"}


def _gpa(inputs, p, state):
    from ..processing import gpa
    from ..processing.drift import bragg_peaks, lattice_period

    image = inputs["Image"]
    z = np.asarray(channel_of(image).data, dtype=float)
    pixel = pixel_size(image)
    found = bragg_peaks(z, 2)
    if len(found) < 2:
        raise ValueError("No lattice found (fewer than two Bragg peaks)")
    sigma = float(p["sigma"]) or max(2.0, lattice_period(found, z.shape))
    peaks = [gpa.Peak(name=f"G{k + 1}", kx=float(kx), ky=float(ky), kind="lattice") for k, (kx, ky) in
             enumerate(found[:2])]
    result = gpa.analyse(z, gpa.GPASettings(peaks=peaks, sigma=sigma), pixel)
    key = p["output"]
    if key.startswith(("phase", "amplitude")):
        index = int(key[-1]) - 1
        values = gpa.wave_quantity(result, index, "phase" if key.startswith("phase") else "amplitude")
        unit = "rad" if key.startswith("phase") else channel_of(image).unit
    else:
        if result.lattice is None:
            raise ValueError("No lattice for the strain (two Bragg peaks of different directions needed)")
        values = gpa.strain_fields(result.lattice, pixel)[key]
        unit = "rad" if key == "rotation" else ""
    return {"Image": with_values(image, values, f"GPA: {GPA_OUTPUTS[key].lower()}", unit=unit,
                                 name=GPA_OUTPUTS[key])}


def _mfm_gradient(inputs, p, state):
    from ..processing.mfm import force_gradient, signal_kind

    image = inputs["Image"]
    channel = channel_of(image)
    values = force_gradient(channel.data, signal_kind(channel.unit), float(p["spring"]), float(p["quality"]),
                            float(p["frequency"]), float(p["amplitude"]))
    return {"Image": with_values(image, values, "MFM force gradient", unit="N/m", name="Force gradient")}


def _mfm_shift(inputs, p, state):
    from ..processing.mfm import shift_height

    image = inputs["Image"]
    dz = _quantity(p["dz"], "Height change")
    if dz is None:
        raise ValueError("Type the height change (e.g. 10 nm, or -5 nm)")
    return {"Image": with_values(image, shift_height(channel_of(image).data, pixel_size(image), dz),
                                 f"lift height shifted by {format_quantity(dz, 'm')}")}


def _mfm_tilt(inputs, p, state):
    from ..processing.mfm import tilt_correction

    image = inputs["Image"]
    return {"Image": with_values(image, tilt_correction(channel_of(image).data, pixel_size(image), float(p["angle"]),
                                                        p["along"]),
                                 f"cantilever tilt ({float(p['angle']):g}°) corrected")}


def _mfm_separate(inputs, p, state):
    from ..processing.mfm import separate_signals

    a, b = inputs["A"], inputs["B"]
    found = separate_signals(channel_of(a).data, channel_of(b).data, bool(p["align"]))
    return {"Magnetic": with_values(a, found.magnetic, "magnetic signal (A − B)/2", name="Magnetic"),
            "Other": with_values(a, found.other, "non-magnetic signal (A + B)/2", name="Non-magnetic")}


# ---------------------------------------------------------------- outputs
def _texture(z: np.ndarray, colormap: str) -> np.ndarray:
    from .colormaps import lookup_table

    lo, hi = ip.robust_levels(z)
    with np.errstate(invalid="ignore"):
        index = np.clip((np.nan_to_num(z, nan=lo) - lo) / ((hi - lo) or 1.0) * 255, 0, 255).astype(np.uint8)
    return lookup_table(colormap or "Default", 256)[index].astype(float) / 255.0


def _surface_settings(p: dict):
    from .surface3d import Surface3DSettings

    return Surface3DSettings(display=p.get("display", "textured_shaded"), rotation=float(p.get("rotation", 30.0)),
                             tilt=float(p.get("tilt", 50.0)), z_scale=float(p.get("z_scale", 1.0)),
                             background_mode="solid",
                             background=(255, 255, 255) if p.get("background") == "white" else (0, 0, 0))


def _save_3d(inputs, p, state):
    from .surface3d import render_picture

    image = inputs["Image"]
    p = wired_names(inputs, p)
    z = np.asarray(channel_of(image).data, dtype=float)
    dy, dx = pixel_size(image)
    picture = render_picture(z, z.shape[1] * dx, z.shape[0] * dy, _texture(z, p["colormap"]), _surface_settings(p),
                             int(p["width_px"]), int(p["height_px"]))  # (on the graphics card when it can)
    path = output_path(p, state, image, ".png")
    if not picture.save(str(path), "PNG"):
        raise ValueError(f"{path}: the picture could not be written")
    state.written.append(path)
    return {}


def _save_stl(inputs, p, state):
    from .surface3d import write_stl

    image = inputs["Image"]
    p = wired_names(inputs, p)
    z = np.asarray(channel_of(image).data, dtype=float)
    dy, dx = pixel_size(image)
    path = output_path(p, state, image, ".stl")
    write_stl(path, z, z.shape[1] * dx, z.shape[0] * dy, _surface_settings(p), float(p["width_mm"]),
              int(p["points"]))
    state.written.append(path)
    return {}


def _frames(items) -> list[ImageData]:
    frames = [v for v in items if isinstance(v, ImageData)]
    if not frames:
        raise ValueError("No image in the list")
    return frames


def _save_gif(inputs, p, state):
    from .video import write_gif

    frames = _frames(inputs["List"])
    p = wired_names(inputs, p)
    pictures = [picture(channel_of(f).data, p["colormap"], p["levels"], int(p["scale"])) for f in frames]
    size = pictures[0].size()
    pictures = [img if img.size() == size else img.scaled(size) for img in pictures]
    path = output_path(p, state, frames[0], ".gif")
    write_gif(path, pictures, float(p["fps"]), bool(p["loop"]))
    state.written.append(path)
    return {}


def _save_movie(inputs, p, state):
    from ..core.session import MOVIE_EXTENSION, write_data_file

    frames = _frames(inputs["List"])
    p = wired_names(inputs, p)
    shape = channel_of(frames[0]).data.shape
    channels = []
    for k, frame in enumerate(frames):
        z = channel_of(frame).data
        if z.shape != shape:
            z = geometry.redimension(z, shape[0], shape[1])
        channels.append(Channel(name=f"Frame {k + 1}", unit=channel_of(frame).unit, data=np.asarray(z, float),
                                meta={"Frame": frame.name}))
    first = frames[0]
    movie = MovieData(name=first.name, source_path=first.source_path, source_format="Movie", channels=channels,
                      x_size=first.x_size, y_size=first.y_size, x_offset=first.x_offset, y_offset=first.y_offset,
                      angle=first.angle, xy_unit=first.xy_unit, axes=first.axes, frame_delay=1.0 / float(p["fps"]))
    path = output_path(p, state, first, MOVIE_EXTENSION)
    write_data_file(path, movie, {})
    state.written.append(path)
    return {}


def _folder() -> tuple[Param, ...]:
    from .routine_blocks import _folder_params

    return _folder_params()


# ---------------------------------------------------------------- the catalogue
def catalogue() -> list[Block]:
    from ..processing.analysis import FLOOD_MODES  # noqa: F401 (imported: the module loads)
    from ..processing.defects import SCAR_KINDS
    from ..processing.force_deconvolution import DeconvolutionSettings
    from ..processing.lawler_fujita import LATTICES
    from ..processing.spectra import FFT_WINDOWS  # noqa: F401
    from ..processing.spectral_maps import MEASURES
    from ..processing.terraces import TERRACE_MODES
    from .routine_blocks import image_step_block

    default = DeconvolutionSettings()
    mask_in = Port("Mask", (IMAGE,))
    return [
        # ------------------------------------------------------------ image processing
        image_step_block("derivative_x", "Derivative (simple)", "The derivative along X of the neighbouring pixels "
                                                                "(Process ▸ Derivative).", lambda p: "derivative"),
        Block("local_fit", "Local plane / fit", "Image processing",
              "The plane (2nd-order or polynomial surface) fitted to an area — in % of the image — subtracted from the "
              "whole image (Process ▸ Plane ▸ Local plane…).",
              IMAGE_IN, IMAGE_OUT,
              (Param("kind", "Fitted", "choice", "plane", {"plane": "Plane", "fit2": "2nd-order surface",
                                                          "poly": "Polynomial surface"}),
               Param("order", "Order (polynomial)", "int", 3, minimum=1, maximum=ip.POLY_FIT_MAX_ORDER),
               *_area_params(0.0, 0.0, 30.0, 30.0)),
              _local_fit, summary=lambda p: f"{p.get('kind')} on {float(p.get('width', 0)):g} × "
                                            f"{float(p.get('height', 0)):g} %"),
        # ------------------------------------------------------------ corrections
        Block("unrotate", "Unrotate", "Corrections",
              "The image turned so that its main directions (step edges, rows, lattice) lie along the axes — found by "
              "itself (Process ▸ Distortion ▸ Unrotate); Angle: the turn.",
              IMAGE_IN, (Port("Image", IMAGE), Port("Angle", NUMBER)),
              (Param("symmetry", "Symmetry", "choice", "auto", {"auto": "Automatic", "2": "2-fold", "3": "3-fold",
                                                                "4": "4-fold", "6": "6-fold"}),
               Param("expand", "Keep the whole image (larger frame)", "bool", False)), _unrotate),
        Block("line_drift", "Line drift correction", "Corrections",
              "The drift along the scan lines, found from line to line, taken off (each line moved back).",
              IMAGE_IN, IMAGE_OUT, (Param("search", "Search", "int", 12, minimum=1, maximum=500, suffix=" px"),),
              _line_drift),
        Block("lawler_fujita", "Lawler–Fujita correction", "Corrections",
              "The slow distortions of an atomic lattice taken off (Advanced process ▸ Lawler–Fujita correction), its "
              "Bragg peaks found by itself; or the displacement field.",
              IMAGE_IN, IMAGE_OUT,
              (Param("lattice", "Lattice after", "choice", "measured", dict(LATTICES)),
               Param("sigma", "Smoothing σ (px)", "float", 0.0, minimum=0, maximum=1000,
                     tip="The width of the averaging (0: from the lattice period)"),
               Param("output", "Gives", "choice", "corrected", {"corrected": "The corrected image",
                                                                "ux": "Displacement uₓ", "uy": "Displacement u_y",
                                                                "u": "Displacement |u|"})),
              _lawler_fujita, summary=lambda p: f"{p.get('lattice')}, {p.get('output')}"),
        Block("recalibrate", "Recalibrate image", "Corrections",
              "The image's size and values recalibrated: width, height (typed with their unit; empty: kept), values × "
              "factor + offset, their unit.",
              IMAGE_IN, IMAGE_OUT,
              (Param("width", "Width", "quantity", "", tip="e.g. 50 nm; empty: kept"),
               Param("height", "Height", "quantity", "", tip="e.g. 50 nm; empty: kept"),
               Param("z_factor", "Values × ", "float", 1.0, decimals=9, minimum=-1e300, maximum=1e300),
               Param("z_offset", "Values + ", "float", 0.0, decimals=12, minimum=-1e300, maximum=1e300),
               Param("unit", "Unit", "text", "", tip="Empty: kept")), _recalibrate),
        # ------------------------------------------------------------ masks
        Block("mask_threshold", "Mask by level", "Masks",
              "A mask (an image of 1 and 0) of the pixels above, below, between or outside levels — in % of the "
              "image's range, or typed with their unit.",
              IMAGE_IN, (Port("Mask", IMAGE),),
              (Param("mode", "Pixels", "choice", "above", {"above": "Above the level", "below": "Below the level",
                                                           "between": "Between the levels",
                                                           "outside": "Outside the levels"}),
               Param("level1", "Level", "float", 50.0, minimum=0, maximum=100, suffix=" %"),
               Param("level2", "Level 2", "float", 75.0, minimum=0, maximum=100, suffix=" %"),
               Param("value1", "Level (typed)", "quantity", "", tip="e.g. 2 nm: in place of the %"),
               Param("value2", "Level 2 (typed)", "quantity", "", tip="e.g. 3 nm: in place of the %")),
              _mask_threshold, summary=lambda p: f"{p.get('mode')} {float(p.get('level1', 0)):g} %"),
        Block("mask_scars", "Mask of scars", "Masks", "A mask of the scars of the scan lines (as Remove Scars finds "
                                                      "them).",
              IMAGE_IN, (Port("Mask", IMAGE),),
              (Param("threshold", "Threshold", "float", 3.0, minimum=0.1, maximum=50, suffix=" σ"),
               Param("min_length", "Minimum length", "int", 16, minimum=1, maximum=100000, suffix=" px"),
               Param("max_width", "Maximum width", "int", 4, minimum=1, maximum=1000, suffix=" lines"),
               Param("kind", "Scars", "choice", "both", {k: v.capitalize() for k, v in SCAR_KINDS.items()})),
              _mask_scars),
        Block("mask_combine", "Combine masks", "Masks", "A and B, A or B, A not B, one only, not A.",
              (Port("A", (IMAGE,)), Port("B", (IMAGE,), optional=True)), (Port("Mask", IMAGE),),
              (Param("op", "Mask", "choice", "and", {"and": "A and B", "or": "A or B", "minus": "A not B",
                                                     "xor": "One only", "not": "Not A"}),), _mask_combine),
        Block("fill_mask", "Interpolate masked data", "Masks", "The masked pixels replaced by values interpolated from "
                                                               "around them (Process ▸ Mask ▸ Interpolate).",
              (*IMAGE_IN, mask_in), IMAGE_OUT, (), _fill_mask),
        Block("level_outside_mask", "Plane outside the mask", "Masks",
              "The plane (or 2nd-order surface) fitted outside (or inside) the mask subtracted from the whole image.",
              (*IMAGE_IN, mask_in), IMAGE_OUT,
              (Param("order", "Surface", "choice", "1", {"1": "Plane", "2": "2nd-order"}),
               Param("where", "Fitted", "choice", "outside", {"outside": "Outside the mask",
                                                              "inside": "Inside the mask"})), _level_outside),
        Block("apply_mask", "Keep the masked part", "Masks", "The pixels inside (or outside) the mask kept, the others "
                                                             "without data (or a value).",
              (*IMAGE_IN, mask_in), IMAGE_OUT,
              (Param("keep", "Keep", "choice", "inside", {"inside": "Inside the mask", "outside": "Outside the mask"}),
               Param("fill", "The others", "choice", "nodata", {"nodata": "No data", "value": "A value"}),
               Param("value", "Value", "float", 0.0, decimals=12, minimum=-1e300, maximum=1e300)), _apply_mask),
        Block("mask_coverage", "Mask coverage", "Masks", "The share of the image a mask covers, and its pixels.",
              (mask_in,), VALUES_OUT, (), _mask_coverage),
        # ------------------------------------------------------------ analysis
        Block("autocorrelation", "Autocorrelation", "Analysis", "The autocorrelation of the image (against the shift "
                                                                "Δx, Δy).",
              (Port("A", (IMAGE,)),), IMAGE_OUT,
              (Param("normalise", "Normalised (1 at no shift)", "bool", True), Param("periodic", "Periodic", "bool",
                                                                                     False)), _correlation),
        Block("cross_correlation", "Cross-correlation", "Analysis", "The cross-correlation of two images of the same "
                                                                    "pixels.",
              (Port("A", (IMAGE,)), Port("B", (IMAGE,))), IMAGE_OUT,
              (Param("normalise", "Normalised (by its centre)", "bool", False),
               Param("periodic", "Periodic", "bool", False)), _correlation),
        Block("intensity_histogram", "Intensity histogram", "Analysis",
              "The 2D histogram of the values of two images pixel by pixel, with their correlation r and the line "
              "fitted.",
              (Port("A", (IMAGE,)), Port("B", (IMAGE,))), (Port("Image", IMAGE), Port("Values", VALUES)),
              (Param("bins", "Bins", "int", 100, minimum=4, maximum=2000),
               Param("sigma", "Within ± σ of the means", "float", 3.0, minimum=0, maximum=100,
                     tip="0: every value")), _intensity_histogram),
        Block("step_height", "Terraces & step height", "Analysis",
              "The terraces found between the step edges: the step height (and its error), their count, the image "
              "levelled.",
              IMAGE_IN, (Port("Values", VALUES), Port("Image", IMAGE)),
              (Param("degree", "Background degree", "int", 1, minimum=0, maximum=3),
               Param("threshold", "Edge threshold", "float", 5.0, minimum=0.1, maximum=1000),
               Param("min_area", "Smallest terrace", "int", 50, minimum=1, maximum=10_000_000, suffix=" px"),
               Param("grow", "Edges widened by", "int", 1, minimum=0, maximum=50, suffix=" px"),
               Param("mode", "Heights", "choice", "step", dict(TERRACE_MODES))), _step_height),
        Block("curvature", "Curvature", "Analysis", "The principal curvatures and radii of the image's surface (a "
                                                    "quadric fitted).", IMAGE_IN, VALUES_OUT, (), _curvature),
        Block("profile", "Profile", "Analysis", "The values along a line from a start to an end point (in % of the "
                                                "image).",
              IMAGE_IN, CURVES_OUT,
              (*_point_params(10.0, 50.0, "start_", "Start "), *_point_params(90.0, 50.0, "end_", "End "),
               Param("points", "Points", "int", 0, minimum=0, maximum=100000, tip="0: one per pixel")), _profile),
        Block("average_profile", "Average profile", "Analysis", "The mean of the image's columns along X (or of its "
                                                                "rows along Y), as a curve (Process ▸ Image to Curve).",
              IMAGE_IN, CURVES_OUT, (Param("along", "Along", "choice", "x", {"x": "X", "y": "Y"}),),
              _average_profile),
        Block("value_at", "Value at a point", "Analysis", "The image's value at a point (in % of the image).",
              IMAGE_IN, (Port("Number", NUMBER),), _point_params(), _value_at,
              summary=lambda p: f"({float(p.get('x', 0)):g} %, {float(p.get('y', 0)):g} %)"),
        Block("radial_average", "Radial average", "Analysis",
              "The mean (and spread) of the image in rings about a centre (in % of the image), against the radius.",
              IMAGE_IN, CURVES_OUT,
              (*_point_params(), Param("radius", "Out to", "float", 40.0, minimum=1, maximum=150,
                                       suffix=" % of the width"),
               Param("ring", "Ring width", "float", 1.0, minimum=0.2, maximum=100, suffix=" px")), _radial_average),
        # ------------------------------------------------------------ curves
        Block("curve_recalibrate", "Recalibrate curves", "Curves", "X and Y × factor + offset, their names and units.",
              CURVES_IN, CURVES_OUT,
              (Param("x_factor", "X × ", "float", 1.0, decimals=9, minimum=-1e300, maximum=1e300),
               Param("x_offset", "X + ", "float", 0.0, decimals=12, minimum=-1e300, maximum=1e300),
               Param("y_factor", "Y × ", "float", 1.0, decimals=9, minimum=-1e300, maximum=1e300),
               Param("y_offset", "Y + ", "float", 0.0, decimals=12, minimum=-1e300, maximum=1e300),
               Param("x_name", "X name", "text", ""), Param("x_unit", "X unit", "text", ""),
               Param("y_unit", "Y unit", "text", "")), _curve_recalibrate),
        Block("curve_subtract", "Subtract a curve", "Curves", "From every curve of A, B's first curve (× a factor) "
                                                              "taken off at the same X (Process ▸ Curves ▸ Subtract).",
              (Port("A", (CURVES,)), Port("B", (CURVES,))), CURVES_OUT,
              (Param("factor", "B × ", "float", 1.0, decimals=6),), _curve_subtract),
        Block("curve_merge", "Merge curves", "Curves", "The curves of A and of B together.",
              (Port("A", (CURVES,)), Port("B", (CURVES,))), CURVES_OUT, (), _curve_merge),
        Block("curve_pick", "Pick a curve", "Curves", "One curve of several (0 the first, −1 the last).",
              CURVES_IN, CURVES_OUT, (Param("index", "Curve", "int", 0, minimum=-100000, maximum=100000),),
              _curve_pick, summary=lambda p: f"#{p.get('index')}"),
        Block("curve_align", "Align curves", "Curves", "Every curve moved along X onto a reference one (Process ▸ "
                                                       "Curves ▸ Graph align).",
              CURVES_IN, CURVES_OUT, (Param("reference", "Reference", "int", -1, minimum=-1, maximum=100000,
                                            tip="-1: the widest"),), _curve_align),
        Block("curves_to_image", "Curves to image", "Curves", "The curves one above the other as an image (Process ▸ "
                                                              "Curves ▸ Curve to image).",
              CURVES_IN, IMAGE_OUT, (), _curves_to_image),
        Block("curve_statistics", "Statistical quantities", "Curves", "Every statistical quantity of the curves (as "
                                                                      "Process ▸ Curves ▸ Statistics).",
              CURVES_IN, VALUES_OUT, (), _curve_statistics),
        # ------------------------------------------------------------ fitting & peaks
        Block("find_peaks", "Find peaks", "Fitting & peaks", "The most prominent peaks (or dips) of the first curve: "
                                                             "their position, value, height, width, prominence.",
              CURVES_IN, VALUES_OUT,
              (Param("count", "Peaks", "int", 3, minimum=1, maximum=100),
               Param("order", "Order", "choice", "prominence", {"prominence": "Most prominent first",
                                                                "position": "Along X"}),
               Param("background", "Background", "choice", "zero", {"zero": "Zero", "line": "Line through the feet"}),
               Param("dips", "Dips (not peaks)", "bool", False)), _find_peaks),
        Block("linear_fit", "Linear fit", "Fitting & peaks", "The straight line fitted to the first curve: intercept, "
                                                             "slope, their errors, R²; and the line.",
              CURVES_IN, (Port("Values", VALUES), Port("Curves", CURVES)), (), _polyfit(lambda p: 1)),
        Block("polynomial_fit", "Polynomial fit", "Fitting & peaks", "The polynomial fitted to the first curve: its "
                                                                     "coefficients, their errors, R²; and the curve.",
              CURVES_IN, (Port("Values", VALUES), Port("Curves", CURVES)),
              (Param("order", "Order", "int", 2, minimum=1, maximum=12),), _polyfit(lambda p: int(p["order"]))),
        Block("baseline", "Baseline", "Fitting & peaks", "A baseline of every curve subtracted (or divided): "
                                                         "polynomial, through the ends, asymmetric least squares, "
                                                         "Shirley, the minimum.",
              CURVES_IN, CURVES_OUT,
              (Param("method", "Baseline", "choice", "polynomial", BASELINES),
               Param("order", "Order", "int", 3, minimum=0, maximum=10),
               Param("percent", "Ends used", "float", 10.0, minimum=1, maximum=50, suffix=" %"),
               Param("smoothness", "Smoothness (ALS)", "float", 5.0, minimum=0, maximum=12),
               Param("asymmetry", "Asymmetry (ALS)", "float", 0.01, decimals=4, minimum=0.0001, maximum=0.5),
               Param("treatment", "Then", "choice", "subtract", {"subtract": "Subtracted", "divide": "Divided by it"})),
              _baseline, summary=lambda p: f"{p.get('method')}, {p.get('treatment')}"),
        Block("gap_estimate", "Gap estimate", "Fitting & peaks", "The superconducting gap estimated from the shape of "
                                                                 "the first curve: Δ, its centre, Γ…",
              CURVES_IN, VALUES_OUT, (), _estimate("estimate_gap")),
        Block("kondo_estimate", "Resonance estimate", "Fitting & peaks", "A resonance (Kondo, Fano) estimated from the "
                                                                         "first curve: its centre, height, half "
                                                                         "width.",
              CURVES_IN, VALUES_OUT, (), _estimate("estimate_resonance")),
        Block("kpfm", "KPFM parabola", "Fitting & peaks", "The parabolas fitted to Δf(V) curves: the contact potential "
                                                          "difference V_CPD (their vertex).",
              CURVES_IN, VALUES_OUT,
              (Param("low", "From", "quantity", "", tip="Empty: the first point"),
               Param("high", "To", "quantity", "", tip="Empty: the last point")), _kpfm),
        Block("force_deconvolution", "Force deconvolution", "Fitting & peaks",
              "The tip–sample force (and energy) of a Δf(z) curve, by Sader–Jarvis or the other methods.",
              CURVES_IN, CURVES_OUT,
              (Param("method", "Method", "choice", default.method,
                     {"sader_jarvis": "Sader–Jarvis", "matrix": "Matrix", "small": "Small amplitude",
                      "large": "Large amplitude"}),
               Param("f0", "Resonance f₀", "float", default.f0, decimals=1, minimum=1, maximum=1e9, suffix=" Hz"),
               Param("k", "Spring constant k", "float", default.k, decimals=4, minimum=1e-6, maximum=1e9,
                     suffix=" N/m"),
               Param("amplitude", "Amplitude", "float", default.amplitude, decimals=14, minimum=1e-14, maximum=1e-3,
                     suffix=" m")), _force_deconvolution),
        # ------------------------------------------------------------ grids
        Block("grid_spectrum", "Spectrum at a point", "Grids", "The spectrum of the grid at a point (in % of its "
                                                               "frame).",
              (Port("Grid", (GRID,)),), CURVES_OUT, _point_params(), _grid_spectrum),
        Block("grid_area", "Average spectrum of an area", "Grids", "The mean of the spectra of an area (in % of the "
                                                                   "frame).",
              (Port("Grid", (GRID,)),), CURVES_OUT, _area_params(), _grid_area),
        Block("feature_map", "Feature map", "Grids",
              "A map of what is measured on every spectrum (Spectroscopic maps ▸ Feature and integral maps): the value "
              "at an energy, the mean or integral over a range, a peak or dip's energy, height, prominence, FWHM…",
              (Port("Grid", (GRID,)),), IMAGE_OUT,
              (Param("measure", "Measure", "choice", "value", dict(MEASURES)),
               Param("low", "Energy (or from)", "quantity", "0 V"), Param("high", "To", "quantity", ""),
               Param("quantity", "Map of", "choice", "value",
                     {"value": "Value", "mean": "Mean", "integral": "Integral", "energy": "Energy",
                      "height": "Height", "prominence": "Prominence", "fwhm": "FWHM", "area": "Area"}),
               Param("smooth", "Smoothing", "float", 0.0, minimum=0, maximum=100, suffix=" points")),
              _feature_map, summary=lambda p: f"{p.get('measure')}: {p.get('quantity')}"),
        Block("ratio_maps", "Ratio maps (Z, R)", "Grids", "Setpoint-free ratio maps: Z(E) = g(+E)/g(−E), or R = "
                                                          "I(+E)/|I(−E)| (E from From to To).",
              (Port("Grid", (GRID,)),), (Port("Grid", GRID),),
              (Param("low", "From", "quantity", "0 V"), Param("high", "To", "quantity", "", tip="Empty: the largest"),
               Param("absolute", "R (÷ |the map at −E|)", "bool", False)), _ratio_maps),
        Block("grid_process", "Process every map", "Grids", "A processing step applied to every map of the grid "
                                                            "(plane, flatten, smooth…).",
              (Port("Grid", (GRID,)),), (Port("Grid", GRID),), (Param("step", "Step", "choice", "plane", GRID_STEPS),),
              _grid_process, summary=lambda p: GRID_STEPS.get(p.get("step"), "")),
        # ------------------------------------------------------------ advanced
        Block("gpa", "Geometric phase analysis", "Advanced",
              "The geometric phase analysis of a lattice image (its two Bragg peaks found by itself): a peak's phase or "
              "amplitude, or a strain map.",
              IMAGE_IN, IMAGE_OUT,
              (Param("output", "Map of", "choice", "exx", GPA_OUTPUTS),
               Param("sigma", "Lock-in σ (px)", "float", 0.0, minimum=0, maximum=1000, tip="0: the lattice period")),
              _gpa, summary=lambda p: GPA_OUTPUTS.get(p.get("output"), "")),
        Block("mfm_gradient", "MFM force gradient", "Advanced", "An MFM phase, frequency shift or amplitude image as the "
                                                                "force gradient on the tip.",
              IMAGE_IN, IMAGE_OUT,
              (Param("spring", "Spring constant", "float", 2.8, decimals=4, minimum=1e-6, maximum=1e6, suffix=" N/m"),
               Param("quality", "Quality factor", "float", 200.0, decimals=1, minimum=1, maximum=1e7),
               Param("frequency", "Resonance", "float", 75000.0, decimals=1, minimum=1, maximum=1e9, suffix=" Hz"),
               Param("amplitude", "Amplitude", "float", 1.0, decimals=12, minimum=1e-15, maximum=1e3)),
              _mfm_gradient),
        Block("mfm_shift", "Lift height shift", "Advanced", "The image as it would be measured higher (> 0) or lower "
                                                            "(< 0).",
              IMAGE_IN, IMAGE_OUT, (Param("dz", "Height change", "quantity", "10 nm"),), _mfm_shift,
              summary=lambda p: p.get("dz", "")),
        Block("mfm_tilt", "Cantilever tilt correction", "Advanced", "The asymmetry of a tip tilted from the normal "
                                                                    "taken off.",
              IMAGE_IN, IMAGE_OUT,
              (Param("angle", "Tilt", "float", 12.0, minimum=-89, maximum=89, suffix=" °"),
               Param("along", "Along", "choice", "x", {"x": "X", "y": "Y"})), _mfm_tilt),
        Block("mfm_separate", "Magnetic and non-magnetic signals", "Advanced",
              "Two images of opposite magnetisation: the magnetic part (A − B)/2 and the rest (A + B)/2.",
              (Port("A", (IMAGE,)), Port("B", (IMAGE,))), (Port("Magnetic", IMAGE), Port("Other", IMAGE)),
              (Param("align", "Align B onto A first", "bool", True),), _mfm_separate),
        # ------------------------------------------------------------ outputs
        Block("save_3d", "Save 3D picture", "Outputs", "The image drawn in 3D (Process ▸ 3D view) in a palette, saved "
                                                       "as a PNG picture.",
              (*IMAGE_IN, *NAMES_IN), (),
              (*_folder(), Param("colormap", "Palette", "colormap", "Default"),
               Param("display", "Surface", "choice", "textured_shaded",
                     {"textured_shaded": "Palette, shaded", "textured": "Palette", "shaded": "Grey, shaded"}),
               Param("rotation", "Rotation", "float", 30.0, minimum=-360, maximum=360, suffix=" °"),
               Param("tilt", "Tilt", "float", 50.0, minimum=0, maximum=90, suffix=" °"),
               Param("z_scale", "Height scale", "float", 1.0, decimals=2, minimum=0.01, maximum=100),
               Param("background", "Background", "choice", "black", {"black": "Black", "white": "White"}),
               Param("width_px", "Width", "int", 1200, minimum=100, maximum=8000, suffix=" px"),
               Param("height_px", "Height", "int", 900, minimum=100, maximum=8000, suffix=" px")), _save_3d),
        Block("save_stl", "Save 3D model (STL)", "Outputs", "The image as a solid for 3D printing (binary STL).",
              (*IMAGE_IN, *NAMES_IN), (),
              (*_folder(), Param("width_mm", "Largest side", "float", 100.0, minimum=1, maximum=10000, suffix=" mm"),
               Param("z_scale", "Height scale", "float", 1.0, decimals=2, minimum=0.01, maximum=100),
               Param("points", "Points along a side", "int", 300, minimum=10, maximum=2000)), _save_stl),
        Block("save_gif", "Save animated GIF", "Outputs", "A list of images (e.g. the maps of a grid, one image of "
                                                          "every file) as an animated GIF.",
              (Port("List", (LIST,)), *NAMES_IN), (),
              (*_folder(), Param("colormap", "Palette", "colormap", "Default"),
               Param("levels", "Colour range", "choice", "robust", {"robust": "Robust (each frame)",
                                                                    "full": "Full (each frame)"}),
               Param("scale", "Pixels per point", "int", 1, minimum=1, maximum=16),
               Param("fps", "Frames per second", "float", 5.0, minimum=0.1, maximum=50),
               Param("loop", "Loop forever", "bool", True)), _save_gif),
        Block("save_movie", "Save movie", "Outputs", "A list of images as a movie of the program (.mpp: opens as a "
                                                     "movie window).",
              (Port("List", (LIST,)), *NAMES_IN), (),
              (*_folder(), Param("fps", "Frames per second", "float", 2.0, minimum=0.1, maximum=50)), _save_movie),
    ]
