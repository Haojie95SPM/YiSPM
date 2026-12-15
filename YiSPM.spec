# -*- mode: python ; coding: utf-8 -*-
# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""PyInstaller's recipe of the program, for the system it is built on (PyInstaller builds for its own system only):

* **Windows**: a single file, YiSPM.exe (in the project folder), with its icon and its properties (Properties ▸
  Details: version, copyright).
* **macOS**: the application YiSPM.app (in ``dist/``: next to the project's files a folder "YiSPM" — PyInstaller's —
  would be the folder "yispm" on the Mac's file system, which does not tell capitals apart), with its icon
  (packaging/macos/YiSPM.icns) and its Info.plist (name, version, copyright, the Retina screens, the files it opens:
  *Open With ▸ YiSPM* in the Finder).  Signed with the identity of ``YISPM_CODESIGN_IDENTITY`` when it is set (a
  Developer ID: the hardened runtime and the entitlements of packaging/macos/entitlements.plist, ready to be
  notarized), else with an ad-hoc signature (Apple silicon runs only signed code).

Built by ``python build_exe.py`` (the work files in the temporary folder).  Packed: the ``yispm`` package (every
module), its logo, the colour maps of ``palettes``, the LICENSE, CITATION.cff, the third-party notices and licences
(Help ▸ License and Third-Party Notices).  Left out (a smaller program, a quicker start): libraries installed on the
computer that the program does not use and, on Windows, Qt files it never loads — the software OpenGL renderer (the 3D
view is drawn with the graphics card's OpenGL, else by the program's own renderer: gl_surface, surface3d), the on-screen
touch keyboard with the Qt Quick / QML libraries it needs, the PDF picture reader with Qt PDF (PDFs are written, never
read: QPdfWriter is part of Qt GUI) —, Pillow's AVIF codec (Pillow goes on without it).  On macOS Qt's frameworks are
kept whole (a framework left out could keep the application from starting)."""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
sys.path.insert(0, str(ROOT))
from yispm import APP_NAME, AUTHOR, COPYRIGHT, VERSION  # noqa: E402

MAC = sys.platform == "darwin"
BUNDLE_ID = "io.github.haojie95spm.yispm"  # (macOS: the application's identifier, never to change once published)
PACKAGING = ROOT / "packaging" / "macos"
# The icon: Windows' .ico (up to 256 px); the Mac's .icns (up to 1024 px, for the Retina screens: the logo's SVG drawn
# at 1024 px, saved as an .icns with Pillow).
ICON = PACKAGING / "YiSPM.icns" if MAC else ROOT / "yispm" / "gui" / "resources" / "YiSPM-Logo.ico"
ENTITLEMENTS = PACKAGING / "entitlements.plist"
DATA = [(ROOT / "yispm" / "gui" / "resources", "yispm/gui/resources"),
        (ROOT / "palettes", "palettes"),
        (ROOT / "LICENSE", "."),
        (ROOT / "CITATION.cff", "."),
        (ROOT / "docs" / "THIRD_PARTY_NOTICES.md", "docs"),
        (ROOT / "docs" / "licenses", "docs/licenses")]
EXCLUDES = ["tkinter", "_tkinter", "pandas", "pymeasure", "pyvisa", "pint", "mcculw", "serial", "qtpy", "PyQt5",
            "PyQt6", "IPython", "pytest", "PIL._avif"]
LEFT_OUT = {"opengl32sw.dll", "qtvirtualkeyboardplugin.dll", "qt6virtualkeyboard.dll", "qt6quick.dll", "qt6qml.dll",
            "qt6qmlmodels.dll", "qt6qmlmeta.dll", "qt6qmlworkerscript.dll", "qpdf.dll", "qt6pdf.dll"}


def kept(entries):
    return [entry for entry in entries if Path(entry[0]).name.lower() not in LEFT_OUT]


def version_info():
    """Properties ▸ Details of YiSPM.exe in Windows."""
    from PyInstaller.utils.win32 import versioninfo as vi

    numbers = tuple(int(n) for n in VERSION.split("."))
    numbers += (0,) * (4 - len(numbers))
    strings = {"CompanyName": AUTHOR, "FileDescription": f"{APP_NAME} — SPM data analysis and processing",
               "FileVersion": VERSION, "InternalName": APP_NAME, "LegalCopyright": COPYRIGHT,
               "OriginalFilename": f"{APP_NAME}.exe", "ProductName": APP_NAME, "ProductVersion": VERSION}
    return vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers, mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1,
                             subtype=0x0, date=(0, 0)),
        kids=[vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in strings.items()])]),
              vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])])])


INFO_PLIST = {  # (macOS)
    "CFBundleName": APP_NAME,
    "CFBundleDisplayName": APP_NAME,
    "CFBundleShortVersionString": VERSION,
    "CFBundleVersion": VERSION,
    "NSHumanReadableCopyright": COPYRIGHT,
    "NSHighResolutionCapable": True,
    "NSRequiresAquaSystemAppearance": False,  # (the system's dark appearance too)
    "LSApplicationCategoryType": "public.app-category.education",
    "CFBundleDocumentTypes": [{  # (every file and folder: Open With ▸ YiSPM; the program tells what it reads)
        "CFBundleTypeName": "SPM data",
        "CFBundleTypeRole": "Viewer",
        "LSHandlerRank": "Alternate",
        "LSItemContentTypes": ["public.data", "public.folder"],
    }],
}

a = Analysis([str(ROOT / "main.py")],
             pathex=[str(ROOT)],
             datas=[(str(source), target) for source, target in DATA],
             hiddenimports=collect_submodules("yispm"),
             excludes=EXCLUDES,
             noarchive=False)
if not MAC:
    a.binaries = kept(a.binaries)
    a.datas = kept(a.datas)
pyz = PYZ(a.pure)

if MAC:
    identity = os.environ.get("YISPM_CODESIGN_IDENTITY") or None
    exe = EXE(pyz, a.scripts, [],
              exclude_binaries=True,
              name=APP_NAME,
              console=False,
              upx=False,
              argv_emulation=False,  # (the files given by the Finder reach the program as Qt's file-open events)
              codesign_identity=identity,
              entitlements_file=str(ENTITLEMENTS) if identity else None)
    coll = COLLECT(exe, a.binaries, a.datas,
                   name=APP_NAME,
                   upx=False)
    app = BUNDLE(coll,
                 name=f"{APP_NAME}.app",
                 icon=str(ICON),
                 bundle_identifier=BUNDLE_ID,
                 version=VERSION,
                 info_plist=INFO_PLIST)
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
              name=APP_NAME,
              icon=str(ICON),
              version=version_info(),
              console=False,
              upx=False,
              runtime_tmpdir=None)
