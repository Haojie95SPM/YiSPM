# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Data processing (no GUI code): plane/line levelling, filters, sweeps, profiles, ...

The 2D Fourier transform (2D FFT filter window) is in the submodule :mod:`.fourier2d`; redimension, mirror,
rotation and merge of images in :mod:`.geometry`; correlation, roughness, flooding and extremes in
:mod:`.analysis`; linear / polynomial fits of curves in :mod:`.fitting`; baselines, peaks and dips of curves in
:mod:`.peaks`; gate dependent STS maps (spectra against bias and gate voltage) in :mod:`.gate`, stacks of images against
the gate voltage (and the directions of their lattice) in :mod:`.gate_imaging`; QPI stacks (dI/dV maps
against the energy, their Fourier transform, line cuts) in :mod:`.qpi`, their drift correction (alignment,
Lawler–Fujita) in :mod:`.drift`; the Lawler–Fujita correction of an image (ideal lattices, displacement field, strain)
in :mod:`.lawler_fujita`; the geometric phase analysis of modulations (lattice, CDW, PDW, moiré; against the energy;
gap maps) in :mod:`.gpa`; maps made of the spectra of a grid (fit maps, feature and integral maps, setpoint-free
ratio maps) and radial averages in :mod:`.spectral_maps`; scars, spots and filling in areas in :mod:`.defects`;
nonlinear (median...) filters in :mod:`.filters`; masks in :mod:`.masks`; terraces and step heights in
:mod:`.terraces`; grain analysis in :mod:`.grains`; the curvature of an image in :mod:`.curvature`; graph level,
graph align and find peaks of the curves of a graph in :mod:`.graphs`.
"""

from .image import (BROWSER_FLATTEN, CONVOLUTION, CONVOLUTION_MATRICES, CONVOLUTION_SIZE, DEFAULT_CONVOLUTION,
                    DEFAULT_EQUALIZE, DEFAULT_EQUALIZE_SIGMA, DERIVATIVE_ADVANCED,
                    DERIVATIVE_DIRECTIONS, DERIVATIVE_MODELS, EQUALIZE_RANGE, FLATTEN_DIRECTIONS,
                    FLATTEN_PLUS, FLATTEN_SIMPLE, FLATTEN_SUBTRACT, GAUSSIAN_SMOOTH, IMAGE_STEPS, LOCAL_FIT2,
                    FLATTEN_ROBUST, FLATTEN_TRIM, robust_line_offsets,
                    LOCAL_FIT_ORDER, LOCAL_PLANE, LOCAL_POLY_FIT, POLY_FIT, POLY_FIT_MAX_ORDER, POLY_FIT_ORDER,
                    fit_surface, ordinal, poly_fit_order, poly_fit_text, surface_terms,
                    OPTION_STEPS, apply_history, apply_steps, convolution_matrix,
                    convolve_matrix, cubic_upsample, data_levels, default_equalize, default_equalize_range,
                    derivative_advanced, gaussian_smooth,
                    derivative_advanced_text, derivative_x, downsample, equalize, equalize_range, flatten_lines,
                    flatten_plus,
                    flatten_plus_substrate, flatten_simple, flatten_step_text, history_key,
                    image_step_name, image_step_text, is_image_step, local_fit, local_plane, regions_mask,
                    REMOVE_LINES, REMOVE_STYLES, remove_lines,
                    robust_levels, smooth_3x3, steps_from_options, subtract_fit2, subtract_plane, subtract_surface)
from .profile import LOOK_FOR, ProfileOptions, influence_profile, line_profile, polyline_profile, profile_points
from .spectra import (DERIVATIVE_INTERVALS, MAX_POINTS, NEEDS_CURRENT, NEEDS_POINT, NORMALISATION_KEYS,
                      NORMALISATIONS, SMOOTH_POINTS, X_STEPS, apply_curve_steps, average_curves, bias_offset, spread, stacked_curves,
                      FFT_COMPONENTS, FFT_DETRENDS, FFT_WINDOWS, FourierTransform, component_unit, fourier_transform,
                      window_function,
                      CONDUCTANCE_QUANTUM, choose_current_offset, current_channel_name, current_zero,
                      median_spectrum, median_zero, symmetry_centre, tunnelling_resistance,
                      curve_step_text, curve_steps_name, curve_steps_x, derivative, derivative_unit, didv_channel_names,
                      distances_along,
                      forward_backward, fourier_amplitude, fourier_peak, integral_between, interval_derivative,
                      interval_points,
                      is_monotonic, nanmean, normalise, normalised_name, process_curves, profile_info, redimension,
                      redimension_x, reference_x, resample, smooth_average, smooth_gaussian, split_sweep_directions,
                      stack_curves,
                      sweep_ramps)

__all__ = ["DERIVATIVE_ADVANCED", "DERIVATIVE_DIRECTIONS", "DERIVATIVE_MODELS", "derivative_advanced",
           "derivative_advanced_text", "history_key", "image_step_name", "image_step_text", "is_image_step",
           "LOCAL_PLANE", "local_plane", "LOCAL_FIT2", "LOCAL_FIT_ORDER", "local_fit", "subtract_surface",
           "POLY_FIT", "LOCAL_POLY_FIT", "POLY_FIT_ORDER", "POLY_FIT_MAX_ORDER", "fit_surface", "ordinal",
           "poly_fit_order", "poly_fit_text", "surface_terms",
           "subtract_fit2", "regions_mask", "FLATTEN_DIRECTIONS", "FLATTEN_PLUS", "FLATTEN_SIMPLE",
           "FLATTEN_SUBTRACT", "flatten_plus", "flatten_plus_substrate", "flatten_simple", "flatten_step_text",
           "EQUALIZE_RANGE", "equalize_range", "DEFAULT_EQUALIZE", "DEFAULT_EQUALIZE_SIGMA", "default_equalize",
           "default_equalize_range", "BROWSER_FLATTEN", "OPTION_STEPS", "smooth_3x3", "GAUSSIAN_SMOOTH", "gaussian_smooth", "CONVOLUTION",
           "CONVOLUTION_MATRICES", "CONVOLUTION_SIZE", "DEFAULT_CONVOLUTION", "convolution_matrix", "convolve_matrix",
           "DERIVATIVE_INTERVALS", "IMAGE_STEPS", "MAX_POINTS", "NEEDS_CURRENT", "NEEDS_POINT", "NORMALISATIONS",
           "NORMALISATION_KEYS", "SMOOTH_POINTS", "X_STEPS", "fourier_amplitude", "fourier_peak", "integral_between",
           "process_curves", "curve_steps_x", "redimension", "redimension_x", "stack_curves",
           "profile_info", "smooth_average", "smooth_gaussian", "apply_curve_steps", "apply_history", "apply_steps", "average_curves", "stacked_curves", "spread", "FFT_WINDOWS", "FFT_DETRENDS", "FFT_COMPONENTS", "FourierTransform", "fourier_transform", "window_function", "component_unit",
           "cubic_upsample", "bias_offset", "choose_current_offset", "current_channel_name", "current_zero",
           "median_spectrum", "median_zero", "symmetry_centre", "CONDUCTANCE_QUANTUM", "tunnelling_resistance", "didv_channel_names", "curve_step_text", "curve_steps_name",
           "data_levels",
           "derivative", "derivative_unit", "derivative_x", "distances_along", "downsample", "interval_derivative",
           "interval_points",
           "equalize", "flatten_lines", "forward_backward", "is_monotonic", "nanmean", "normalise",
           "normalised_name", "reference_x", "resample", "robust_levels", "split_sweep_directions",
           "steps_from_options", "subtract_plane", "sweep_ramps", "line_profile", "profile_points", "influence_profile", "polyline_profile", "ProfileOptions", "LOOK_FOR",
           "REMOVE_LINES", "REMOVE_STYLES", "remove_lines", "FLATTEN_ROBUST", "FLATTEN_TRIM", "robust_line_offsets"]
