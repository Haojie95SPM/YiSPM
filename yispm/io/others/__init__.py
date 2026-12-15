# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Readers of less common SPM formats (user's wish), YiSPM's own implementations written from the layouts of the
formats (field order, byte positions, magic strings, scale factors) — each module describes the layouts it reads.

No example files were available: the readers are marked *experimental* (``FileReader.experimental``) until
checked on real files.  They are not lines of the table of Help ▸ Supported File Formats (``listed`` False): their
extensions are listed under it — but for the Park Systems force curve maps (``.ps-ppt``) and the Nanosurf text images
(``.plt``), lines of their vendor's row (user's wish).
"""

from . import (burleigh_femto_hitachi, gwy_native, header_images, lf_maps, movies_maps_packed,  # noqa: F401
               simple_images, uds_files, xml_zip_netcdf)
