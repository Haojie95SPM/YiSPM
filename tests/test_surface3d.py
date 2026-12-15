# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the 3D view of images: settings, looks, camera, renderer (software; the graphics card's when it can draw:
run with QT_QPA_PLATFORM=windows), annotations, STL, 3D view, settings window, image and main windows."""

from __future__ import annotations

import os
import struct
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

APP =QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import clipboard, export, gl_surface, surface3d  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.surface3d import (Surface3DDialog, Surface3DSettings, Surface3DView,  # noqa: E402
                                       render_surface, write_stl)

BLACK = (0, 0, 0)
PLAIN = dict(background_mode="solid", background=BLACK)  # (a black background: what is drawn stands out)


def tearDownModule():
    # As the program does when it quits (Edit ▸ Copy of the 3D view is tested here): no on-demand
    # (Python) clipboard content may be left for Qt while the interpreter shuts down.
    clipboard.release_clipboard()


def bump(rows: int = 60, cols: int = 60, height: float = 1e-10) -> np.ndarray:
    """A Gaussian hill in the middle of a flat image (row 0 at the top)."""
    r, c = np.indices((rows, cols), dtype=float)
    return height * np.exp(-((r - rows / 2) ** 2 + (c - cols / 2) ** 2) / (2 * (rows / 8) ** 2))


def colours_of(z: np.ndarray) -> np.ndarray:
    """A simple texture: red rises with the height."""
    s = (z - z.min()) / (np.ptp(z) or 1.0)
    return np.stack([0.2 + 0.8 * s, 0.3 * np.ones_like(s), 0.8 - 0.6 * s], axis=-1)


def image(z: np.ndarray, name: str = "hill") -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * 1e-10,
                     y_size=rows * 1e-10, channels=[Channel(name="Z", unit="m", data=z)])


def drawn(pixels: np.ndarray, background=BLACK) -> np.ndarray:
    return np.any(pixels != np.array(background, dtype=np.uint8), axis=-1)


def rgb(image: QtGui.QImage) -> np.ndarray:
    """A picture's pixels as an array (rows × columns × 3), copied (the converted picture is kept while read)."""
    converted = image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
    width, height, line = converted.width(), converted.height(), converted.bytesPerLine()
    data = np.frombuffer(converted.constBits(), np.uint8, count=line * height).reshape(height, line)
    return data[:, :3 * width].reshape(height, width, 3).copy()


class SettingsTests(unittest.TestCase):
    def test_round_trip_and_defaults(self):
        settings = Surface3DSettings(display="plain_shaded", projection="perspective", rotation=12.5, tilt=70,
                                     draw_axes=True, background=(10, 20, 30), quality=3)
        self.assertEqual(Surface3DSettings.from_dict(settings.to_dict()), settings)
        broken = Surface3DSettings.from_dict({"display": "hologram", "tilt": "steep", "base": [1, 2, 3, 4]})
        self.assertEqual((broken.display, broken.tilt, broken.base), ("textured_shaded", 50.0, (1, 2, 3)))
        store = QtCore.QSettings(str(Path(SETTINGS_DIR) / "s3d.ini"), QtCore.QSettings.Format.IniFormat)
        self.assertEqual(Surface3DSettings.load(store), Surface3DSettings())     # nothing saved: the program's
        settings.save(store)
        self.assertEqual(Surface3DSettings.load(store), settings)
        odd = Surface3DSettings.from_dict({"antialiasing": 3, "background_mode": "stripes", "height_range": "x",
                                           "light_colour": [1, 2], "fov": "nan"})
        self.assertEqual((odd.antialiasing, odd.background_mode, odd.height_range, odd.light_colour, odd.fov),
                         (4, "gradient", "full", (255, 255, 255), 25.0))          # not understood: the program's

    def test_looks(self):
        mine = Surface3DSettings(rotation=12, tilt=33, z_scale=2.5, contours=7, draw_axes=True, ambient=1.5)
        classic = surface3d.apply_look(mine, "Classic (no shadows)")
        self.assertEqual((classic.rotation, classic.tilt, classic.z_scale, classic.contours, classic.draw_axes),
                         (12, 33, 2.5, 7, True))                                 # the camera and the rest kept
        self.assertEqual((classic.shadows, classic.occlusion, classic.ambient, classic.background_mode),
                         (False, False, 0.6, "solid"))
        white = surface3d.apply_look(mine, "Publication (white)")
        self.assertEqual((white.background, white.axes, white.shadows), ((255, 255, 255), (0, 0, 0), True))
        self.assertEqual(surface3d.apply_look(mine, "Default").ambient, Surface3DSettings().ambient)


class CameraTests(unittest.TestCase):
    def test_the_graphics_card_matrix_gives_the_same_pixels(self):
        rng = np.random.default_rng(0)
        for projection in ("orthogonal", "perspective"):
            with self.subTest(projection=projection):
                s = Surface3DSettings(projection=projection, fov=40, rotation=37, tilt=62, offset_x=10, offset_y=-5,
                                      z_scale=1.7, xy_scale=0.8, offset_z=8)
                scene = surface3d._scene((40, 60), 6e-9, 4e-9, s)
                camera = surface3d.Camera(scene, s, 300, 200)
                x = rng.uniform(-scene.width / 2, scene.width / 2, 200)
                y = rng.uniform(-scene.length / 2, scene.length / 2, 200)
                z = rng.uniform(scene.base, scene.top, 200)
                px, py, depth = camera.to_pixels(x, y, z)
                clip = camera.matrix() @ np.stack([x, y, z, np.ones_like(x)])
                ndc = clip[:3] / clip[3]
                np.testing.assert_allclose((ndc[0] + 1) / 2 * 300, px, atol=1e-6)
                np.testing.assert_allclose((1 - ndc[1]) / 2 * 200, py, atol=1e-6)
                self.assertTrue(np.all(np.abs(ndc[2]) <= 0.98 + 1e-9))          # inside the depth range
                nearer = np.argsort(-depth)
                self.assertTrue(np.all(np.diff(ndc[2][nearer]) >= -1e-12))       # nearer: smaller depth values

    def test_field_of_view(self):
        self.assertIsNone(surface3d.camera_distance(Surface3DSettings()))
        near = surface3d.camera_distance(Surface3DSettings(projection="perspective", fov=60))
        far = surface3d.camera_distance(Surface3DSettings(projection="perspective", fov=10))
        self.assertLess(near, far)


class RenderTests(unittest.TestCase):
    def render(self, z=None, **settings):
        z = bump() if z is None else z
        options = {"draw_base": False, **PLAIN, **settings}
        return render_surface(z, z.shape[1] * 1e-10, z.shape[0] * 1e-10, colours_of(z),
                              Surface3DSettings(**options), 200, 160)

    def test_top_view_shows_the_texture(self):
        z = np.zeros((40, 40))
        texture = np.broadcast_to(np.array([0.2, 0.6, 0.4]), (40, 40, 3))
        pixels = render_surface(z, 4e-9, 4e-9, texture, Surface3DSettings(rotation=0, tilt=0, display="textured",
                                                                          draw_base=False, **PLAIN), 200, 160)
        covered = drawn(pixels)
        self.assertGreater(covered.mean(), 0.5)                              # the image fills the picture
        np.testing.assert_array_equal(np.unique(pixels[covered], axis=0), [[51, 153, 102]])  # its colour, unlit
        self.assertTrue((pixels[0, 0] == 0).all())                           # background around it

    def test_a_tilted_hill_lit_from_one_side(self):
        flat = self.render(z=np.zeros((60, 60)), rotation=0, tilt=60)
        hill = self.render(rotation=0, tilt=60, z_scale=2.0)
        self.assertGreater(drawn(hill).sum(), drawn(flat).sum() + 300)       # the hill rises above the plane
        taller = self.render(rotation=0, tilt=60, z_scale=4.0)
        self.assertGreater(drawn(taller).sum(), drawn(hill).sum() + 300)
        lit = self.render(rotation=0, tilt=0, display="plain_shaded", light_rotation=180, light_tilt=60)
        middle = lit[80]                                                     # a row across the hill
        columns = np.nonzero(drawn(lit)[80])[0]
        left, right = middle[columns[0] + 45], middle[columns[-1] - 45]
        self.assertGreater(int(left.sum()), int(right.sum()))                # the side facing the light (left)

    def test_display_types_projection_base_and_missing_data(self):
        shaded = self.render()
        plain = self.render(display="plain_shaded")
        self.assertTrue(np.all(plain[drawn(plain)][:, 0] == plain[drawn(plain)][:, 2]))  # grey
        self.assertFalse(np.array_equal(shaded, self.render(projection="perspective")))
        with_base = self.render(draw_base=True, base=(0, 255, 0))
        greens = (with_base[..., 1] > 150) & (with_base[..., 0] < 60)
        self.assertGreater(greens.sum(), 100)                                # the walls, in the base colour
        holes = bump()
        holes[:, :20] = np.nan                                               # an interrupted image
        missing = self.render(z=holes, rotation=0, tilt=0)
        full = self.render(rotation=0, tilt=0)
        self.assertLess(drawn(missing).sum(), drawn(full).sum() * 0.75)

    def test_no_holes_on_steep_slopes(self):
        z = np.zeros((40, 40))
        z[15:25, 15:25] = 1e-9                                               # a tall block: vertical walls
        pixels = self.render(z=z, rotation=30, tilt=75, z_scale=3.0, display="plain_shaded")
        covered = drawn(pixels)
        rows, cols = np.nonzero(covered)
        box = covered[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
        inner = box[1:-1, 1:-1] & ~box[1:-1, 1:-1]
        self.assertEqual(inner.sum(), 0)
        isolated = ~box[1:-1, 1:-1] & box[:-2, 1:-1] & box[2:, 1:-1] & box[1:-1, :-2] & box[1:-1, 2:]
        self.assertEqual(int(isolated.sum()), 0)                              # no pinholes

    def test_shadows_occlusion_and_fill_light(self):
        z = np.zeros((80, 80))
        z[30:50, 50:56] = 1e-9                                                # a wall, lit from the right
        seen = dict(rotation=0, tilt=0, display="plain_shaded", light_rotation=0, light_tilt=60, specular_on=False,
                    occlusion=False, fill=0.0, ambient=0.3)
        lit = self.render(z=z, shadows=False, **seen)
        shaded = self.render(z=z, shadows=True, **seen)
        left = (slice(70, 90), slice(70, 95))                                 # the floor left of the wall
        self.assertLess(float(shaded[left].mean()), 0.8 * float(lit[left].mean()))
        right = (slice(70, 90), slice(140, 160))
        self.assertAlmostEqual(float(shaded[right].mean()), float(lit[right].mean()), delta=2)
        pit = np.zeros((80, 80))
        pit[35:45, 35:45] = -1e-9
        open_sky = self.render(z=pit, **{**seen, "light_tilt": 0})
        hidden = self.render(z=pit, **{**seen, "light_tilt": 0, "occlusion": True, "occlusion_strength": 1.0})
        middle = (slice(76, 84), slice(96, 104))
        self.assertLess(float(hidden[middle].mean()), float(open_sky[middle].mean()))  # the pit's floor darker
        away = self.render(rotation=0, tilt=0, display="plain_shaded", light_rotation=0, light_tilt=70, shadows=False,
                           occlusion=False, fill=0.0, ambient=0.1, specular_on=False)
        filled = self.render(rotation=0, tilt=0, display="plain_shaded", light_rotation=0, light_tilt=70,
                             shadows=False, occlusion=False, fill=0.8, ambient=0.1, specular_on=False)
        columns = np.nonzero(drawn(away)[80])[0]
        slope = (80, columns[0] + 40)                                         # the hill's slope away from the light
        self.assertGreater(int(filled[slope].sum()), int(away[slope].sum()))

    def test_lines_background_and_transparency(self):
        z = np.tile(np.linspace(0, 1e-9, 60), (60, 1))                        # a ramp along X
        flat = dict(rotation=0, tilt=0, display="textured")
        red = self.render(z=z, contours=4, contour_colour=(255, 0, 0), **flat)
        reds = (red[..., 0] == 255) & (red[..., 1] == 0)
        columns = np.unique(np.nonzero(reds)[1])
        self.assertEqual(len(np.split(columns, np.nonzero(np.diff(columns) > 2)[0] + 1)), 4)  # 4 contour lines
        grid = self.render(z=z, grid_lines=5, grid_colour=(0, 255, 0), **flat)
        self.assertGreater(int(((grid[..., 1] == 255) & (grid[..., 0] == 0)).sum()), 300)
        gradient = render_surface(z, 6e-9, 6e-9, None, Surface3DSettings(background_mode="gradient",
                                                                         background=(200, 0, 0),
                                                                         background2=(0, 0, 200)), 100, 80)
        self.assertEqual(tuple(gradient[0, 0]), (200, 0, 0))                 # top colour at the top
        self.assertEqual(tuple(gradient[-1, 0]), (0, 0, 200))                 # bottom colour at the bottom
        clear = render_surface(z, 6e-9, 6e-9, None, Surface3DSettings(), 100, 80, alpha=True)
        self.assertEqual(clear.shape, (80, 100, 4))
        self.assertEqual(int(clear[0, 0, 3]), 0)                              # transparent around the surface
        self.assertEqual(int(clear[40, 50, 3]), 255)

    def test_height_range_without_outliers(self):
        z = bump()
        z[5, 5] = 50e-10                                                      # a spike 50 × the hill
        full = surface3d.surface_model(z, 6e-9, 6e-9, None, Surface3DSettings())
        robust = surface3d.surface_model(z, 6e-9, 6e-9, None, Surface3DSettings(height_range="robust"))
        self.assertLess(float(full.heights.values[30, 30]), 0.05)              # flattened by the spike
        self.assertGreater(float(robust.heights.values[30, 30]), 0.9)          # the hill fills the range
        again = surface3d.surface_model(z.copy(), 6e-9, 6e-9, None, Surface3DSettings(height_range="robust",
                                                                                      rotation=90))
        self.assertIs(again.heights, robust.heights)                           # the same data: worked out once
        self.assertIs(again.occlusion, robust.occlusion)

    def test_annotations(self):
        z = bump()
        settings = Surface3DSettings(draw_axes=True, axes=(0, 255, 0), draw_colour_bar=True, **PLAIN)
        model = surface3d.surface_model(z, 6e-9, 6e-9, colours_of(z), settings)
        table = np.zeros((256, 3), dtype=np.uint8)
        table[:, 0] = 255                                                     # an all-red palette
        image = surface3d.render_picture(None, 0, 0, None, settings, 400, 300, ("m", "m"),
                                         colour_bar=(table, 0.0, 1e-10, "m"), model=model)
        pixels = rgb(image)
        greens = (pixels[..., 1] > 200) & (pixels[..., 0] < 80) & (pixels[..., 2] < 80)
        self.assertGreater(int(greens.sum()), 300)                            # axes, ticks and their values
        right = pixels[100:200, 330:400]
        self.assertGreater(int(((right[..., 0] > 240) & (right[..., 1] < 20)).sum()), 100)  # the colour bar
        plain = surface3d.render_picture(None, 0, 0, None, Surface3DSettings(**PLAIN), 400, 300, ("m", "m"),
                                         model=model)
        self.assertNotEqual(plain, image)

    def test_write_stl(self):
        z = bump(20, 30)
        path = Path(tempfile.mkdtemp()) / "hill.stl"
        count = write_stl(path, z, 3e-9, 2e-9, Surface3DSettings())
        rows, cols = z.shape
        # top and bottom: 2 triangles per cell each; 4 walls: 2 triangles per edge segment
        self.assertEqual(count, 4 * (rows - 1) * (cols - 1) + 4 * (cols - 1) + 4 * (rows - 1))
        data = path.read_bytes()
        self.assertEqual(len(data), 84 + 50 * count)
        self.assertEqual(struct.unpack("<I", data[80:84])[0], count)
        vertices = np.frombuffer(data[84:], dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])["v"]
        self.assertAlmostEqual(float(vertices[..., 0].max()), 100.0, places=3)  # the largest side: 100 mm
        self.assertAlmostEqual(float(vertices[..., 2].min()), 0.0)            # standing on its bottom
        edges = {}
        for triangle in vertices.reshape(-1, 3, 3).round(4):                   # closed: each edge twice
            for a, b in ((0, 1), (1, 2), (2, 0)):
                key = tuple(sorted((tuple(triangle[a]), tuple(triangle[b]))))
                edges[key] = edges.get(key, 0) + 1
        self.assertTrue(all(n == 2 for n in edges.values()))


class ViewAndDialogTests(unittest.TestCase):
    def setUp(self):
        self.z = bump()
        self.source = lambda: (self.z, 6e-9, 6e-9, colours_of(self.z), ("m", "m"))

    def test_view_mouse(self):
        settings = Surface3DSettings()
        view = Surface3DView(self.source, settings)
        view.resize(300, 240)
        view.show()
        APP.processEvents()
        self.assertEqual(view.picture().size(), QtCore.QSize(300, 240))
        changes = []
        view.settings_changed.connect(lambda: changes.append(True))

        def mouse(kind, x, y, button=QtCore.Qt.MouseButton.LeftButton):
            point = QtCore.QPointF(x, y)
            QtWidgets.QApplication.sendEvent(view, QtGui.QMouseEvent(kind, point, view.mapToGlobal(point.toPoint()).toPointF(),
                                                                     button, button, QtCore.Qt.KeyboardModifier.NoModifier))
        mouse(QtCore.QEvent.Type.MouseButtonPress, 150, 120)
        mouse(QtCore.QEvent.Type.MouseMove, 110, 95)                        # left drag: rotate and tilt
        mouse(QtCore.QEvent.Type.MouseButtonRelease, 110, 95)
        self.assertAlmostEqual(settings.rotation, 50.0)
        self.assertAlmostEqual(settings.tilt, 60.0)
        mouse(QtCore.QEvent.Type.MouseButtonPress, 150, 120, QtCore.Qt.MouseButton.RightButton)
        mouse(QtCore.QEvent.Type.MouseMove, 180, 120, QtCore.Qt.MouseButton.RightButton)   # right drag: move
        self.assertAlmostEqual(settings.offset_x, 10.0)
        wheel = QtGui.QWheelEvent(QtCore.QPointF(150, 120), view.mapToGlobal(QtCore.QPoint(150, 120)).toPointF(),
                                  QtCore.QPoint(0, 0), QtCore.QPoint(0, 120), QtCore.Qt.MouseButton.NoButton,
                                  QtCore.Qt.KeyboardModifier.NoModifier, QtCore.Qt.ScrollPhase.NoScrollPhase, False)
        QtWidgets.QApplication.sendEvent(view, wheel)                        # wheel: zoom (both scales)
        self.assertAlmostEqual(settings.xy_scale, 1.1)
        self.assertAlmostEqual(settings.z_scale, 1.1)
        self.assertTrue(changes)
        self.assertEqual(view.picture_at(600, 480).size(), QtCore.QSize(600, 480))
        clear = view.picture_at(300, 200, transparent=True)                   # Save As ▸ PNG, transparent
        self.assertTrue(clear.hasAlphaChannel())
        self.assertEqual(clear.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(view.backend(), "gpu" if gl_surface.available() else "cpu")
        view.close()

    def test_dialog(self):
        settings = Surface3DSettings(rotation=20, tilt=40, z_scale=2.0, draw_axes=True, contours=5, fill=0.35,
                                     shadows=False, background_mode="solid", antialiasing=8, text_size=150)
        dialog = Surface3DDialog(self.source, settings, images=[("other", colours_of(self.z)[::-1])])
        self.assertEqual(dialog.settings(), settings)                        # the widgets show the settings
        self.assertEqual([dialog.combo_display.itemText(k) for k in range(3)],
                         ["Colours only (no lighting)", "Lighting only (grey surface)", "Colours and lighting"])
        self.assertEqual([dialog.combo_projection.itemText(k) for k in range(2)], ["Orthogonal", "Perspective"])
        self.assertEqual([dialog.tabs.tabText(k) for k in range(dialog.tabs.count())],
                         ["Camera", "Surface", "Lighting", "Scene", "Output"])
        dialog.slider_rotation.setValue(90)                                  # sliders and boxes follow each other
        self.assertEqual(dialog.spin_rotation.value(), 90.0)
        dialog.chk_keep.setChecked(True)                                     # keep proportions: both scales
        dialog.spin_xy_scale.setValue(2.0)
        self.assertAlmostEqual(dialog.spin_z_scale.value(), 4.0)
        dialog.light._move(QtCore.QPointF(dialog.light.width() / 2 - 100, dialog.light.height() / 2 + 6))
        self.assertAlmostEqual(dialog.spin_light_rotation.value(), 180.0)    # light from the left, grazing
        self.assertAlmostEqual(dialog.spin_light_tilt.value(), 90.0)
        self.assertFalse(dialog.btn_base.isEnabled() is not dialog.chk_base.isChecked())
        self.assertFalse(dialog.spin_fov.isEnabled())                         # orthogonal: no field of view
        dialog.update_preview()
        self.assertFalse(dialog.preview.picture().isNull())
        self.assertEqual(dialog.preview.settings, dialog.settings())          # the preview shows the settings
        self.assertTrue(dialog.chk_texture_default.isChecked())
        dialog.set_texture(dialog.images[0][1], "other")                     # Texture ▸ Image...
        self.assertFalse(dialog.chk_texture_default.isChecked())
        self.assertEqual(dialog.texture.shape, self.z.shape + (3,))
        dialog.chk_texture_default.setChecked(True)                          # back to the image's own colours
        self.assertIsNone(dialog.texture)
        dialog.btn_restore.click()
        self.assertEqual(dialog.settings(), Surface3DSettings())
        store = QtCore.QSettings(str(Path(SETTINGS_DIR) / "dialog.ini"), QtCore.QSettings.Format.IniFormat)
        dialog.store = store
        dialog.spin_tilt.setValue(77)
        dialog.btn_set_default.click()                                       # for the images opened from now on
        self.assertEqual(surface3d.default_settings().tilt, 77.0)
        self.assertEqual(Surface3DSettings.load(store).tilt, 77.0)
        surface3d.set_default_settings(Surface3DSettings())
        dialog.done(0)
        dialog.deleteLater()

    def test_dialog_views_looks_and_outputs(self):
        applied = []
        dialog = Surface3DDialog(self.source, Surface3DSettings(), colour_scale=lambda: (
            np.zeros((256, 3), np.uint8), 0.0, 1e-10, "m"))
        dialog.applied.connect(lambda: applied.append(dialog.settings()))
        dialog.view_buttons["Side"].click()                                   # rotation 90°, tilt 70°
        self.assertEqual((dialog.spin_rotation.value(), dialog.spin_tilt.value()), (90.0, 70.0))
        dialog.combo_look.setCurrentIndex(dialog.combo_look.findData("Grazing light (fine detail)"))
        dialog.combo_look.activated.emit(dialog.combo_look.currentIndex())
        self.assertEqual((dialog.spin_light_tilt.value(), dialog.combo_background.currentData()), (72.0, "solid"))
        self.assertEqual(dialog.spin_rotation.value(), 90.0)                  # the camera kept
        dialog.spin_xy_scale.setValue(2.0)
        dialog.spin_offset_x.setValue(30)
        dialog.btn_centre.click()                                             # centre and fit, proportions kept
        self.assertEqual((dialog.spin_offset_x.value(), dialog.spin_xy_scale.value()), (0.0, 1.0))
        self.assertAlmostEqual(dialog.spin_z_scale.value(), 0.5)
        # 6 nm wide, 0.1 nm high: drawn 30 % of the width high at Z scale 0.5 → 0.15 / (0.1 / 6) = 9 ×
        self.assertAlmostEqual(dialog.exaggeration(), 9.0, places=3)
        self.assertIn("× 9", dialog.lbl_exaggeration.text())
        dialog.btn_apply.click()                                              # Apply: the window, now
        self.assertEqual(len(applied), 1)
        folder = Path(tempfile.mkdtemp())
        dialog.spin_picture_width.setValue(320)
        dialog.spin_picture_height.setValue(240)
        dialog.chk_transparent.setChecked(True)
        saved = dialog.save_picture(folder / "view.png")
        picture = QtGui.QImage(str(saved))
        self.assertEqual((picture.width(), picture.height(), picture.hasAlphaChannel()), (320, 240, True))
        dialog.spin_frames.setValue(4)
        dialog.spin_animation_width.setValue(96)
        dialog.combo_video.setCurrentIndex(dialog.combo_video.findData("gif"))
        movie = dialog.save_turntable(folder / "turn.gif")
        self.assertEqual(movie.read_bytes()[:6], b"GIF89a")
        frames = dialog.turntable_frames(3, 64, 48)                           # a whole turn in 3 pictures
        self.assertEqual(len(frames), 3)
        self.assertNotEqual(frames[0], frames[1])
        stl = dialog.save_stl(folder / "solid.stl")
        self.assertGreater(stl.stat().st_size, 84)
        self.assertIn("solid.stl", dialog.lbl_output.text())
        dialog.done(0)
        dialog.deleteLater()


@unittest.skipUnless(gl_surface.available(), "no OpenGL 3.3 here (run with QT_QPA_PLATFORM=windows)")
class GraphicsCardTests(unittest.TestCase):
    def test_the_graphics_card_draws_as_the_software_renderer(self):
        z = bump(80, 80, 3e-10)
        for display in ("textured_shaded", "plain_shaded", "textured"):
            with self.subTest(display=display):
                settings = Surface3DSettings(display=display, **PLAIN, antialiasing=4)
                model = surface3d.surface_model(z, 8e-9, 8e-9, colours_of(z), settings)
                gpu = gl_surface.render_image(model, settings, 320, 240)
                self.assertEqual((gpu.width(), gpu.height()), (320, 240))
                cpu = surface3d.to_qimage(surface3d.render_model(model, settings, 320, 240))
                a, b = rgb(gpu).astype(float), rgb(cpu).astype(float)
                both = drawn(a.astype(np.uint8)) & drawn(b.astype(np.uint8))
                self.assertGreater(both.sum(), 0.9 * drawn(b.astype(np.uint8)).sum())  # the same place
                self.assertLess(float(np.abs(a - b)[both].mean()), 12.0)             # nearly the same colours
        clear = gl_surface.render_image(model, settings, 120, 90, transparent=True)
        self.assertEqual(clear.pixelColor(0, 0).alpha(), 0)

    def test_the_view_on_the_graphics_card(self):
        z = bump()
        view = Surface3DView(lambda: (z, 6e-9, 6e-9, colours_of(z), ("m", "m")), Surface3DSettings(**PLAIN))
        view.resize(300, 240)
        view.show()
        QtTest.QTest.qWait(300)                                               # (the picture drawn after 40 ms)
        self.assertEqual(view.backend(), "gpu")
        self.assertIsNotNone(view.model)
        self.assertGreater(int(drawn(rgb(view._canvas.grabFramebuffer())).sum()), 1000)
        self.assertEqual(view.picture().size(), QtCore.QSize(300, 240))
        view.close()

    def test_windows_composed_with_opengl_from_the_start(self):
        # The first 3D view shown in a window already on the screen made Qt switch the window to OpenGL composition:
        # the whole program white for half a second (user's report).  Both windows are ready before they are shown.
        from PySide6.QtOpenGLWidgets import QOpenGLWidget

        main = main_module.MainWindow(open_browser=False)
        self.assertIsNotNone(main.findChild(QOpenGLWidget, "glComposition"))   # (made before the window is shown)
        main._quitting = True
        main.deleteLater()
        z = bump()
        dialog = Surface3DDialog(lambda: (z, 6e-9, 6e-9, colours_of(z), ("m", "m")), Surface3DSettings())
        self.assertFalse(dialog.isVisible())
        self.assertEqual(dialog.preview.backend(), "gpu")                       # its canvas before it is shown
        dialog.deleteLater()

    def test_the_preview_is_on_the_screen(self):
        # What the screen shows, not the canvas's framebuffer: one canvas only (a second one, made while Qt created
        # the window's native window again, lay empty over the picture), and nothing over it.
        z = bump()
        dialog = Surface3DDialog(lambda: (z, 6e-9, 6e-9, colours_of(z), ("m", "m")), Surface3DSettings(**PLAIN))
        dialog.setWindowFlag(QtCore.Qt.WindowType.WindowStaysOnTopHint)
        dialog.show()
        dialog.raise_()
        QtTest.QTest.qWait(800)
        view = dialog.preview
        self.assertEqual(len(view.findChildren(gl_surface.GLCanvas)), 1)
        self.assertEqual([child for child in view.findChildren(QtWidgets.QWidget, options=QtCore.Qt.FindChildOption
                                                                .FindDirectChildrenOnly)], [view._canvas])
        corner = view.mapToGlobal(QtCore.QPoint(0, 0))
        shown = view.screen().grabWindow(0, corner.x(), corner.y(), view.width(), view.height()).toImage()
        self.assertGreater(int(drawn(rgb(shown)).sum()), 1000)
        dialog.done(0)
        dialog.deleteLater()

    def test_opengl_objects_freed_with_their_context(self):
        # The settings window opened and closed while an image's 3D view is shown, Python's garbage collector run
        # afterwards with that view's context current: nothing of the closed window left for it (it would free
        # textures in the wrong context — "Texture has not been destroyed" —, or crash), and both still draw.
        import gc

        messages = []
        previous = QtCore.qInstallMessageHandler(lambda _kind, _context, text: messages.append(text))
        try:
            z = bump()
            source = lambda: (z, 6e-9, 6e-9, colours_of(z), ("m", "m"))  # noqa: E731
            window_view = Surface3DView(source, Surface3DSettings(**PLAIN))
            window_view.resize(300, 240)
            window_view.show()
            QtTest.QTest.qWait(300)
            for _ in range(2):
                dialog = Surface3DDialog(source, Surface3DSettings(**PLAIN))
                dialog.show()
                QtTest.QTest.qWait(400)
                self.assertGreater(int(drawn(rgb(dialog.preview._canvas.grabFramebuffer())).sum()), 1000)
                dialog.done(0)
                dialog.deleteLater()
                QtTest.QTest.qWait(200)
            window_view._canvas.makeCurrent()
            gc.collect()
            window_view._canvas.doneCurrent()
            window_view.hide()                                                # hidden: its objects freed...
            self.assertIsNone(window_view._canvas.renderer)
            window_view.show()                                                # ...and made again when shown
            QtTest.QTest.qWait(300)
            self.assertGreater(int(drawn(rgb(window_view._canvas.grabFramebuffer())).sum()), 1000)
            window_view.close()
            window_view.deleteLater()
            QtTest.QTest.qWait(200)
            gc.collect()
        finally:
            QtCore.qInstallMessageHandler(previous)
        self.assertEqual([m for m in messages if "OpenGL" in m or "Texture" in m or "context" in m], [])


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    def test_top_view_and_3d_view(self):
        main = self.main
        source = main.add_data_window(image(bump()))
        widget = source.widget()
        APP.processEvents()
        self.assertEqual(widget.view_mode, "2d")                             # 2D at first
        self.assertTrue(main.act_view_2d.isChecked() and main.view_button.isEnabled())
        main.view_button.click()                                             # the button: the other view
        APP.processEvents()
        self.assertEqual(widget.view_mode, "3d")
        self.assertIs(widget.view_stack.currentWidget(), widget.surface_view)
        self.assertTrue(main.act_view_3d.isChecked())
        self.assertIn("3D view", widget.processing_label.text())
        self.assertTrue(main.image_toolbar.isVisible())                      # still the image tools
        main.copy_active("map")                                              # Edit ▸ Copy: the 3D picture
        copied = QtGui.QGuiApplication.clipboard().image()
        self.assertEqual(copied.size(), widget.surface_view.size())
        path = Path(tempfile.mkdtemp()) / "view.png"
        message = export.save(path, export.formats_for(True)[0], widget, widget.plot, dpi=96)
        self.assertIn("3D view", message)                                    # File ▸ Save As: the 3D picture
        self.assertEqual(QtGui.QImage(str(path)).size(), widget.surface_view.size())
        clear = export.save(path, export.formats_for(True)[0], widget, widget.plot, dpi=96, transparent=True)
        self.assertIn("transparent background", clear)                       # Save As ▸ Transparent background
        self.assertEqual(QtGui.QImage(str(path)).pixelColor(0, 0).alpha(), 0)
        state = widget.view_state()                                          # copied / saved with the window
        self.assertEqual(state["view_mode"], "3d")
        pasted = main.open_window_with_state(widget.dataset, state)
        self.assertEqual(pasted.widget().view_mode, "3d")
        self.assertEqual(pasted.widget().surface_settings, widget.surface_settings)
        main.act_view_2d.trigger()                                            # back to the top view
        self.assertEqual(pasted.widget().view_mode, "2d")

    def test_settings_window_and_local_plane(self):
        main = self.main
        source = main.add_data_window(image(bump()))
        widget = source.widget()
        original = main_module.surface3d.Surface3DDialog.exec
        main_module.surface3d.Surface3DDialog.exec = lambda d: (d.spin_tilt.setValue(80),
                                                                d.combo_projection.setCurrentIndex(1),
                                                                QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.act_3d_settings.trigger()                                   # OK: shown in 3D with them
        finally:
            main_module.surface3d.Surface3DDialog.exec = original
        self.assertEqual(widget.view_mode, "3d")
        self.assertEqual((widget.surface_settings.tilt, widget.surface_settings.projection), (80.0, "perspective"))
        main.process_actions["local_plane"].trigger()                        # areas are drawn on the top view
        self.assertEqual(widget.view_mode, "2d")
        self.assertIsNotNone(main._local_plane)
        main._stop_local_plane()


if __name__ == "__main__":
    unittest.main()
