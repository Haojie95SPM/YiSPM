# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The 3D view of images on the graphics card (user's wish: a faster and better 3D picture).

OpenGL 3.3 (core profile) through Qt's own bindings — no other package.  The surface is a mesh of triangles made by
the vertex shader from the vertex's number alone (no vertex buffer: the mesh's fineness is a number), its heights read
from a texture; the fragment shader lights every pixel from the heights' own slopes (full resolution, whatever the
mesh), with the colours, ambient occlusion and shadows of the :class:`~.surface3d.SurfaceModel` as textures, the
contour and grid lines drawn anti-aliased.  The scene is drawn into a multisample framebuffer (Anti-aliasing: smooth
edges) and resolved into the window — or read back as a picture (Copy, Save As, Save picture, the turntable, the
routines' Save 3D picture), from an off-screen context of its own.

Lighting, camera and annotations are those of :mod:`.surface3d` (the software renderer draws the same picture when
there is no OpenGL 3.3: :func:`available`).  ``YISPM_SOFTWARE_3D=1`` in the environment keeps the software renderer.

* :func:`use_core_profile_by_default` - macOS: the core profile for every context (set before the application)
* :func:`available`     - whether the graphics card can draw (an off-screen context made once and its shaders built)
* :class:`GLRenderer`   - the scene drawn in the current OpenGL context
* :class:`GLCanvas`     - the canvas of a :class:`~.surface3d.Surface3DView` on the graphics card
* :func:`render_image`  - a picture drawn off-screen (None if the graphics card cannot)
"""

from __future__ import annotations

import os
import sys
import traceback

import numpy as np
from PySide6 import QtCore, QtGui
from PySide6.QtOpenGL import (QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLShader,
                              QOpenGLShaderProgram, QOpenGLTexture, QOpenGLVertexArrayObject)
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from . import surface3d as s3

GL_TRIANGLES = 0x0004
GL_DEPTH_TEST, GL_LESS = 0x0B71, 0x0201
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_UNPACK_ALIGNMENT = 0x0CF5
GL_TEXTURE0 = 0x84C0
GL_FRAMEBUFFER, GL_READ_FRAMEBUFFER, GL_DRAW_FRAMEBUFFER = 0x8D40, 0x8CA8, 0x8CA9
GL_NEAREST = 0x2600
GL_MAX_SAMPLES, GL_MAX_RENDERBUFFER_SIZE, GL_MAX_TEXTURE_SIZE = 0x8D57, 0x84E8, 0x0D33
GL_RENDERER = 0x1F01
MESH_SIDE = 1536            # at most this many quads along a side of the mesh (the light uses every point anyway)
LARGEST_SAMPLES = 80_000_000  # pixels × samples of a multisample framebuffer at most (memory)

_TEXEL = """
vec2 texel(sampler2D map, vec2 at) {  // 0 … 1 over the image -> the centres of its first and last texels
    vec2 size = vec2(textureSize(map, 0));
    return (at * (size - 1.0) + 0.5) / size;
}
"""

_LIGHTING = """
uniform vec3 light_dir;
uniform vec3 fill_dir;
uniform vec3 eye_dir;
uniform vec3 eye_pos;
uniform int perspective;
uniform float ambient;
uniform float diffuse;
uniform float fill;
uniform float total;
uniform float specular;
uniform float shininess;
uniform vec3 light_colour;
const float GAMMA = 2.2;
vec3 to_linear(vec3 c) { return pow(clamp(c, 0.0, 1.0), vec3(GAMMA)); }
vec3 to_srgb(vec3 c) { return pow(clamp(c, 0.0, 1.0), vec3(1.0 / GAMMA)); }
// as surface3d._shade: ambient × sky seen + light × n·l × light reaching + fill × n·f × sky seen, + highlight
vec3 shade(vec3 base, vec3 n, vec3 p, float sky, float sun) {
    float lambert = max(dot(n, light_dir), 0.0);
    float soft = max(dot(n, fill_dir), 0.0);
    float amount = (ambient * sky + diffuse * lambert * sun + fill * soft * sky) / total;
    vec3 c = base * light_colour * amount;
    if (specular > 0.0 && lambert > 0.0) {
        vec3 v = perspective == 1 ? normalize(eye_pos - p) : eye_dir;
        vec3 h = normalize(light_dir + v);
        c += light_colour * (specular * pow(max(dot(n, h), 0.0), shininess) * sun);
    }
    return c;
}
"""

SURFACE_VERTEX = """#version 330 core
uniform mat4 clip;
uniform vec2 extent;
uniform float floor_z;
uniform float full;
uniform float lift;
uniform int quads_x;
uniform int quads_y;
uniform sampler2D heights;
out vec2 uv;
out vec3 world;
""" + _TEXEL + """
void main() {
    int quad = gl_VertexID / 6;
    int corner = gl_VertexID - quad * 6;
    int qx = quad % quads_x;
    int qy = quad / quads_x;
    // two triangles per quad: (0,0) (0,1) (1,0) | (1,0) (0,1) (1,1)
    int cx = (corner == 2 || corner == 3 || corner == 5) ? 1 : 0;
    int cy = (corner == 1 || corner == 4 || corner == 5) ? 1 : 0;
    uv = vec2(float(qx + cx) / float(quads_x), float(qy + cy) / float(quads_y));
    float h = textureLod(heights, texel(heights, uv), 0.0).r;
    world = vec3((uv.x - 0.5) * extent.x, (0.5 - uv.y) * extent.y, floor_z + lift + h * full);
    gl_Position = clip * vec4(world, 1.0);
}
"""

SURFACE_FRAGMENT = """#version 330 core
in vec2 uv;
in vec3 world;
uniform sampler2D heights;
uniform sampler2D mask;
uniform sampler2D colours;
uniform sampler2D occlusion;
uniform sampler2D shadow;
uniform vec2 extent;
uniform float full;
uniform int display;        // 0: colours only, 1: lighting only (grey), 2: both
uniform vec3 plain;
uniform float sky_strength;
uniform int contours;       // contour lines (0: none)
uniform vec3 contour_colour;
uniform vec2 grid;          // grid cells along x and y (0: none)
uniform vec3 grid_colour;
uniform float line_width;   // pixels
out vec4 colour;
""" + _TEXEL + _LIGHTING + """
// anti-aliased line where f crosses a whole number 1 … ceil(count) − 1 (width: pixels per unit of f)
float line(float f, float count, float width) {
    float k = floor(f + 0.5);
    float d = abs(f - k) / max(width, 1e-6);
    float cover = 1.0 - smoothstep(line_width * 0.5 - 0.5, line_width * 0.5 + 0.5, d);
    return (k >= 1.0 && k <= ceil(count) - 1.0) ? cover : 0.0;
}
void main() {
    vec2 t = texel(heights, uv);
    float h = texture(heights, t).r;
    float levels = float(contours + 1);
    float fc = h * levels;
    float wc = fwidth(fc);
    vec2 fg = uv * grid;
    vec2 wg = fwidth(fg);
    if (texture(mask, texel(mask, uv)).r < 0.5) discard;
    vec2 size = vec2(textureSize(heights, 0));
    vec2 step = 1.0 / size;
    vec2 spacing = extent / max(size - 1.0, vec2(1.0));
    float hl = texture(heights, t - vec2(step.x, 0.0)).r;
    float hr = texture(heights, t + vec2(step.x, 0.0)).r;
    float hu = texture(heights, t - vec2(0.0, step.y)).r;   // row above: +y
    float hd = texture(heights, t + vec2(0.0, step.y)).r;
    float sx = (hr - hl) * full / (2.0 * spacing.x);
    float sy = (hu - hd) * full / (2.0 * spacing.y);
    vec3 n = normalize(vec3(-sx, -sy, 1.0));
    vec3 base = display == 1 ? plain : texture(colours, texel(colours, uv)).rgb;
    if (contours > 0) base = mix(base, contour_colour, line(fc, levels, wc));
    if (grid.x > 0.0) base = mix(base, grid_colour, max(line(fg.x, grid.x, wg.x), line(fg.y, grid.y, wg.y)));
    vec3 lit;
    if (display == 0) {
        lit = to_linear(base);
    } else {
        float sky = 1.0 - sky_strength * texture(occlusion, texel(occlusion, uv)).r;
        float sun = texture(shadow, texel(shadow, uv)).r;
        lit = shade(to_linear(base), n, world, sky, sun);
    }
    colour = vec4(to_srgb(lit), 1.0);
}
"""

WALL_VERTEX = """#version 330 core
uniform mat4 clip;
uniform vec2 extent;
uniform float floor_z;
uniform float full;
uniform float lift;
uniform float base_z;
uniform int side;           // 0: top edge (row 0, +y), 1: bottom edge, 2: left (−x), 3: right
uniform int segments;
uniform sampler2D heights;
out vec2 uv;
out vec3 world;
""" + _TEXEL + """
void main() {
    int quad = gl_VertexID / 6;
    int corner = gl_VertexID - quad * 6;
    int ca = (corner == 2 || corner == 3 || corner == 5) ? 1 : 0;
    int cb = (corner == 1 || corner == 4 || corner == 5) ? 1 : 0;   // 1: the top of the wall
    float a = float(quad + ca) / float(segments);
    if (side == 0) uv = vec2(a, 0.0);
    else if (side == 1) uv = vec2(a, 1.0);
    else if (side == 2) uv = vec2(0.0, a);
    else uv = vec2(1.0, a);
    float h = textureLod(heights, texel(heights, uv), 0.0).r;
    float z = cb == 1 ? floor_z + lift + h * full : base_z;
    world = vec3((uv.x - 0.5) * extent.x, (0.5 - uv.y) * extent.y, z);
    gl_Position = clip * vec4(world, 1.0);
}
"""

WALL_FRAGMENT = """#version 330 core
in vec2 uv;
in vec3 world;
uniform sampler2D mask;
uniform vec3 base_colour;
uniform vec3 normal;
out vec4 colour;
""" + _TEXEL + _LIGHTING + """
void main() {
    if (texture(mask, texel(mask, uv)).r < 0.5) discard;
    colour = vec4(to_srgb(shade(to_linear(base_colour), normal, world, 1.0, 1.0)), 1.0);
}
"""

BACKGROUND_VERTEX = """#version 330 core
out float y;
void main() {
    vec2 corners[6] = vec2[](vec2(-1.0, -1.0), vec2(1.0, -1.0), vec2(-1.0, 1.0),
                             vec2(-1.0, 1.0), vec2(1.0, -1.0), vec2(1.0, 1.0));
    vec2 p = corners[gl_VertexID];
    y = p.y * 0.5 + 0.5;
    gl_Position = vec4(p, 0.0, 1.0);
}
"""

BACKGROUND_FRAGMENT = """#version 330 core
in float y;
uniform vec3 top;
uniform vec3 bottom;
out vec4 colour;
void main() { colour = vec4(mix(bottom, top, y), 1.0); }
"""

_WHITE = np.ones((1, 1), dtype=np.float32)     # no shadows: all the light reaches
_BLACK = np.zeros((1, 1), dtype=np.float32)    # no ambient occlusion: the whole sky seen
_GREY = np.full((1, 1, 3), 205, dtype=np.uint8)  # no colours (the grey display)


def surface_format() -> QtGui.QSurfaceFormat:
    form = QtGui.QSurfaceFormat()
    form.setVersion(3, 3)
    form.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    form.setRenderableType(QtGui.QSurfaceFormat.RenderableType.OpenGL)
    return form


def use_core_profile_by_default(platform: str | None = None) -> bool:
    """macOS: :func:`surface_format` made the default format of every OpenGL context, before the application is made
    (:func:`.app.run`); True if so.  macOS gives the legacy OpenGL 2.1 to a context that does not ask for the core
    profile, so the canvas of the 3D view (Qt's default format, :class:`GLCanvas`) never had OpenGL 3.3 there and was
    always drawn by the processor; and the window's own context, which composes the canvas on the screen, must be of
    the same profile to share its textures — hence the default, set before Qt makes any context (Qt's documentation
    of ``QOpenGLWidget``).  Elsewhere Qt's default format is kept (Windows: a core-profile canvas does not share with
    the window's context on its drivers — nothing shown).  ``platform``: ``sys.platform``."""
    if (sys.platform if platform is None else platform) != "darwin":
        return False
    QtGui.QSurfaceFormat.setDefaultFormat(surface_format())
    return True


def _program(vertex: str, fragment: str) -> QOpenGLShaderProgram:
    program = QOpenGLShaderProgram()
    if not (program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, vertex)
            and program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, fragment)
            and program.link()):
        raise RuntimeError(f"OpenGL shaders could not be built: {program.log()}")
    return program


def _vector(values) -> QtGui.QVector3D:
    x, y, z = (float(v) for v in values)
    return QtGui.QVector3D(x, y, z)


def _rgb(colour) -> QtGui.QVector3D:
    return _vector(np.asarray(colour, dtype=float) / 255.0)


class _Resources:
    """The renderer of one OpenGL context, freed with that context current: by the view when it is hidden
    (:meth:`GLCanvas.release`), when the program quits (the off-screen context), at the latest when Qt is about to
    destroy the context — then kept rather than freed if the context cannot be made current any more.  Never left to
    Python's garbage collector: it runs at any time with another context current (or none), and Qt then refuses to
    free textures ("Texture has not been destroyed"), or switches to the dead context of a vertex array to free it (a
    crash) or away from the context of a view being drawn (an empty picture)."""

    def __init__(self, context: QtGui.QOpenGLContext):
        self.context = context
        self.surface = QtGui.QOffscreenSurface()  # (to make the context current without its widget)
        self.surface.setFormat(context.format())
        self.surface.create()
        self.renderer: GLRenderer | None = None
        context.aboutToBeDestroyed.connect(self.free, QtCore.Qt.ConnectionType.DirectConnection)

    def free(self) -> None:
        renderer, self.renderer = self.renderer, None
        if renderer is None:
            return
        current = QtGui.QOpenGLContext.currentContext()
        previous_surface = current.surface() if current is not None else None
        try:
            made = current is self.context or self.context.makeCurrent(self.surface)
        except RuntimeError:  # (the context's Python object already deleted: its native context going)
            made = False
        if not made:  # (keep the objects rather than have them freed later in another context)
            _ABANDONED.append(renderer)
            return
        renderer.destroy()
        if current is not None and current is not self.context and previous_surface is not None:
            current.makeCurrent(previous_surface)
        elif current is None:
            self.context.doneCurrent()


_ABANDONED: list = []  # renderers whose context could not be made current to free them (kept, never collected)


class GLRenderer:
    """The 3D scene drawn with OpenGL in the current context (each context has its own: textures and programs are not
    shared; :class:`_Resources` frees them)."""

    def __init__(self):
        self.surface = _program(SURFACE_VERTEX, SURFACE_FRAGMENT)
        self.walls = _program(WALL_VERTEX, WALL_FRAGMENT)
        self.background = _program(BACKGROUND_VERTEX, BACKGROUND_FRAGMENT)
        self.vao = QOpenGLVertexArrayObject()
        if not self.vao.create():
            raise RuntimeError("OpenGL vertex arrays are not available")
        self.max_samples = int(self.f.glGetIntegerv(GL_MAX_SAMPLES))
        self.max_size = int(self.f.glGetIntegerv(GL_MAX_RENDERBUFFER_SIZE))
        self.max_texture = int(self.f.glGetIntegerv(GL_MAX_TEXTURE_SIZE))
        self.textures: dict[str, tuple[object, QOpenGLTexture]] = {}
        self._targets: dict[tuple, QOpenGLFramebufferObject] = {}
        self._mask: tuple | None = None

    @property
    def f(self) -> QtGui.QOpenGLExtraFunctions:
        """The OpenGL functions of the current context (not kept: a wrapper of the context's own object)."""
        return QtGui.QOpenGLContext.currentContext().extraFunctions()

    # -- textures ------------------------------------------------------------------
    def _texture(self, name: str, source: np.ndarray, kind: str) -> QOpenGLTexture:
        """The texture of ``source`` (uploaded again only when it is another array): "float" (one value, 32-bit),
        "half" (one value 0 … 1, 16-bit) or "rgb" (colours, uint8)."""
        held = self.textures.get(name)
        if held is not None and held[0] is source:
            return held[1]
        if held is not None:
            held[1].destroy()
        texture = QOpenGLTexture(QOpenGLTexture.Target.Target2D)
        if kind == "rgb":
            rgba = np.empty(source.shape[:2] + (4,), dtype=np.uint8)
            rgba[..., :3] = source[..., :3]
            rgba[..., 3] = 255
            texture.setFormat(QOpenGLTexture.TextureFormat.RGBA8_UNorm)
            pixel_format, pixel_type, data = QOpenGLTexture.PixelFormat.RGBA, QOpenGLTexture.PixelType.UInt8, rgba
        else:
            texture.setFormat(QOpenGLTexture.TextureFormat.R32F if kind == "float"
                              else QOpenGLTexture.TextureFormat.R16F)
            pixel_format, pixel_type = QOpenGLTexture.PixelFormat.Red, QOpenGLTexture.PixelType.Float32
            data = np.ascontiguousarray(source, dtype=np.float32)
        rows, cols = data.shape[:2]
        if self.max_texture > 0 and max(rows, cols) > self.max_texture:
            # (larger than the graphics card's textures: every step-th point, a little coarser — the shaders read the
            # texture's own size)
            step = -(-max(rows, cols) // self.max_texture)
            data = data[::step, ::step]
            rows, cols = data.shape[:2]
        texture.setSize(cols, rows)
        texture.setMinMagFilters(QOpenGLTexture.Filter.Linear, QOpenGLTexture.Filter.Linear)
        texture.setWrapMode(QOpenGLTexture.WrapMode.ClampToEdge)
        texture.allocateStorage()
        self.f.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        texture.setData(pixel_format, pixel_type, np.ascontiguousarray(data).tobytes())
        self.textures[name] = (source, texture)
        return texture

    def _textures(self, model: s3.SurfaceModel) -> list[QOpenGLTexture]:
        """The model's textures, in the order of their units (heights, mask, colours, occlusion, shadow)."""
        heights = model.heights
        mask = self._mask_source(heights.mask)
        return [self._texture("heights", heights.values, "float"),
                self._texture("mask", mask, "half"),
                self._texture("colours", model.colours if model.colours is not None else _GREY, "rgb"),
                self._texture("occlusion", model.occlusion if model.occlusion is not None else _BLACK, "half"),
                self._texture("shadow", model.shadow if model.shadow is not None else _WHITE, "half")]

    def _mask_source(self, mask: np.ndarray) -> np.ndarray:
        """The mask as numbers (made again only for another mask)."""
        if self._mask is None or self._mask[0] is not mask:
            self._mask = (mask, mask.astype(np.float32))
        return self._mask[1]

    # -- framebuffers --------------------------------------------------------------
    def target(self, width: int, height: int, samples: int) -> QOpenGLFramebufferObject:
        """A framebuffer of ``width`` × ``height`` pixels with a depth buffer and ``samples`` samples per pixel (fewer
        for very large pictures; kept for the next picture of that size)."""
        samples = min(int(samples), self.max_samples) if samples and samples > 0 else 0
        while samples > 1 and width * height * samples > LARGEST_SAMPLES:
            samples //= 2
        key = ("draw", width, height, samples)
        fbo = self._targets.get(key)
        if fbo is None:
            form = QOpenGLFramebufferObjectFormat()
            form.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
            form.setSamples(samples)
            fbo = QOpenGLFramebufferObject(width, height, form)
            if not fbo.isValid():
                raise RuntimeError(f"No OpenGL framebuffer of {width} × {height} pixels")
            self._keep(key, fbo)
        return fbo

    def _resolved(self, width: int, height: int) -> QOpenGLFramebufferObject:
        key = ("resolve", width, height)
        fbo = self._targets.get(key)
        if fbo is None:
            fbo = QOpenGLFramebufferObject(width, height)
            if not fbo.isValid():
                raise RuntimeError(f"No OpenGL framebuffer of {width} × {height} pixels")
            self._keep(key, fbo)
        return fbo

    def _keep(self, key: tuple, fbo: QOpenGLFramebufferObject) -> None:
        """Keep the framebuffer (and the last three others: the view's, a picture's), freed here with the context
        current."""
        self._targets[key] = fbo
        while len(self._targets) > 4:
            self._targets.pop(next(iter(self._targets)))

    # -- drawing --------------------------------------------------------------------
    def draw(self, model: s3.SurfaceModel, settings: s3.Surface3DSettings, width: int, height: int,
             transparent: bool = False) -> None:
        """The scene into the framebuffer bound now (``width`` × ``height`` pixels): the background (none when
        ``transparent``), the surface and its walls."""
        f = self.f
        scene = s3.model_scene(model, settings)
        camera = s3.Camera(scene, settings, width, height)
        f.glViewport(0, 0, width, height)
        gradient = settings.background_mode == "gradient" and not transparent
        top = np.asarray(settings.background, dtype=float) / 255.0
        if transparent:
            f.glClearColor(0.0, 0.0, 0.0, 0.0)
        else:
            f.glClearColor(float(top[0]), float(top[1]), float(top[2]), 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        self.vao.bind()
        if gradient:
            f.glDisable(GL_DEPTH_TEST)
            self.background.bind()
            self.background.setUniformValue("top", _rgb(settings.background))
            self.background.setUniformValue("bottom", _rgb(settings.background2))
            f.glDrawArrays(GL_TRIANGLES, 0, 6)
            self.background.release()
        f.glEnable(GL_DEPTH_TEST)
        f.glDepthFunc(GL_LESS)
        for unit, texture in enumerate(self._textures(model)):
            texture.bind(unit)
        rows, cols = model.heights.values.shape
        quads_x, quads_y = cols - 1, rows - 1
        if max(quads_x, quads_y) > MESH_SIDE:
            factor = MESH_SIDE / max(quads_x, quads_y)
            quads_x, quads_y = max(1, round(quads_x * factor)), max(1, round(quads_y * factor))
        clip = QtGui.QMatrix4x4(*(float(v) for v in camera.matrix().ravel()))
        terms = s3.light_terms(settings)

        def common(program: QOpenGLShaderProgram) -> None:
            program.setUniformValue("clip", clip)
            program.setUniformValue("extent", QtGui.QVector2D(float(scene.width), float(scene.length)))
            program.setUniformValue1f("floor_z", float(scene.floor))
            program.setUniformValue1f("full", float(scene.full))
            program.setUniformValue1f("lift", float(scene.lift))
            program.setUniformValue1i("heights", 0)
            program.setUniformValue1i("mask", 1)
            program.setUniformValue("light_dir", _vector(terms["light"]))
            program.setUniformValue("fill_dir", _vector(terms["fill_dir"]))
            program.setUniformValue("eye_dir", _vector(camera.eye))
            program.setUniformValue("eye_pos", _vector(camera.eye_position()))
            program.setUniformValue1i("perspective", 1 if camera.distance is not None else 0)
            program.setUniformValue1f("ambient", float(terms["ambient"]))
            program.setUniformValue1f("diffuse", float(terms["diffuse"]))
            program.setUniformValue1f("fill", float(terms["fill"]))
            program.setUniformValue1f("total", float(terms["total"]))
            program.setUniformValue1f("specular", float(terms["specular"]))
            program.setUniformValue1f("shininess", float(terms["shininess"]))
            program.setUniformValue("light_colour", _vector(terms["colour"]))

        program = self.surface
        program.bind()
        common(program)
        program.setUniformValue1i("quads_x", quads_x)
        program.setUniformValue1i("quads_y", quads_y)
        program.setUniformValue1i("colours", 2)
        program.setUniformValue1i("occlusion", 3)
        program.setUniformValue1i("shadow", 4)
        plain = settings.display == "plain_shaded" or model.colours is None
        program.setUniformValue1i("display", 1 if plain else 0 if settings.display == "textured" else 2)
        program.setUniformValue("plain", _rgb(s3.PLAIN_COLOUR))
        program.setUniformValue1f("sky_strength", float(terms["sky"]))
        program.setUniformValue1i("contours", max(int(settings.contours), 0))
        program.setUniformValue("contour_colour", _rgb(settings.contour_colour))
        cells = s3.grid_cells(settings, scene) if settings.grid_lines > 0 else (0.0, 0.0)
        program.setUniformValue("grid", QtGui.QVector2D(float(cells[0]), float(cells[1])))
        program.setUniformValue("grid_colour", _rgb(settings.grid_colour))
        program.setUniformValue1f("line_width", max(0.75, float(settings.line_width) * height / 600.0))
        f.glDrawArrays(GL_TRIANGLES, 0, 6 * quads_x * quads_y)
        program.release()

        if settings.draw_base:
            program = self.walls
            program.bind()
            common(program)
            program.setUniformValue1f("base_z", float(scene.base))
            program.setUniformValue("base_colour", _rgb(settings.base))
            for side, segments, normal in ((0, quads_x, (0.0, 1.0, 0.0)), (1, quads_x, (0.0, -1.0, 0.0)),
                                           (2, quads_y, (-1.0, 0.0, 0.0)), (3, quads_y, (1.0, 0.0, 0.0))):
                program.setUniformValue1i("side", side)
                program.setUniformValue1i("segments", segments)
                program.setUniformValue("normal", _vector(normal))
                f.glDrawArrays(GL_TRIANGLES, 0, 6 * segments)
            program.release()
        self.vao.release()
        f.glDisable(GL_DEPTH_TEST)

    def picture(self, model: s3.SurfaceModel, settings: s3.Surface3DSettings, width: int, height: int,
                transparent: bool = False) -> QtGui.QImage:
        """The scene as a picture (drawn in a multisample framebuffer, resolved, read back)."""
        target = self.target(width, height, settings.antialiasing)
        target.bind()
        self.draw(model, settings, width, height, transparent)
        target.release()
        if target.format().samples() > 0:
            resolved = self._resolved(width, height)
            QOpenGLFramebufferObject.blitFramebuffer(resolved, target)
            return resolved.toImage()
        return target.toImage()

    def destroy(self) -> None:
        """Free the textures, framebuffers, vertex array and programs now (with the context current): the Python objects
        left behind hold nothing of OpenGL any more."""
        for _source, texture in self.textures.values():
            texture.destroy()
        self.textures.clear()
        self._targets.clear()  # (the framebuffers deleted here, their last references gone)
        self.vao.destroy()
        self.surface = self.walls = self.background = None  # (the programs likewise)
        self._mask = None


# ------------------------------------------------------------------- off-screen pictures
class _Offscreen:
    """An OpenGL context of its own on an off-screen surface, for pictures (Copy, Save As, the turntable...)."""

    def __init__(self):
        self.context = QtGui.QOpenGLContext()
        self.context.setFormat(surface_format())
        if not self.context.create() or self.context.format().version() < (3, 3):
            raise RuntimeError("No OpenGL 3.3 context")
        self.resources = _Resources(self.context)
        self.surface = self.resources.surface
        if not self.surface.isValid() or not self.context.makeCurrent(self.surface):
            raise RuntimeError("The OpenGL context cannot draw off-screen")
        try:
            self.resources.renderer = GLRenderer()
            self.name = str(self.context.functions().glGetString(GL_RENDERER) or "OpenGL")
        finally:
            self.context.doneCurrent()
        app = QtCore.QCoreApplication.instance()
        if app is not None:  # (freed while the program can still make the context current)
            app.aboutToQuit.connect(self.resources.free)

    @property
    def renderer(self) -> GLRenderer | None:
        return self.resources.renderer


_OFFSCREEN: _Offscreen | None = None
_FAILED = False
_AVAILABLE: bool | None = None


def _offscreen() -> _Offscreen | None:
    global _OFFSCREEN, _FAILED
    if _OFFSCREEN is None and not _FAILED:
        try:
            _OFFSCREEN = _Offscreen()
        except (RuntimeError, ValueError):
            _FAILED = True
    return _OFFSCREEN


def available() -> bool:
    """Whether the 3D view can be drawn on the graphics card: an OpenGL 3.3 context made off-screen and the shaders
    built (once); never on the off-screen and minimal platforms (tests) or with ``YISPM_SOFTWARE_3D`` set."""
    global _AVAILABLE
    if _AVAILABLE is None:
        app = QtGui.QGuiApplication.instance()
        if os.environ.get("YISPM_SOFTWARE_3D") or app is None \
                or QtGui.QGuiApplication.platformName() in ("offscreen", "minimal", "vnc"):
            _AVAILABLE = False
        else:
            _AVAILABLE = _offscreen() is not None
    return _AVAILABLE


def renderer_name() -> str:
    """The graphics card's name as OpenGL gives it."""
    state = _offscreen()
    return state.name.replace("(TM)", "").replace("(R)", "").strip() if state is not None else ""


def render_image(model: s3.SurfaceModel, settings: s3.Surface3DSettings, width: int, height: int,
                 transparent: bool = False) -> QtGui.QImage | None:
    """The scene as a ``width`` × ``height`` picture drawn off-screen on the graphics card; None if it cannot (no
    OpenGL 3.3, a picture larger than its framebuffers)."""
    state = _offscreen()
    if state is None or state.renderer is None or max(width, height) > state.renderer.max_size \
            or min(width, height) < 1:
        return None
    current = QtGui.QOpenGLContext.currentContext()
    surface = current.surface() if current is not None else None
    if not state.context.makeCurrent(state.surface):
        return None
    try:
        return state.renderer.picture(model, settings, width, height, transparent)
    except RuntimeError:
        return None
    finally:
        state.context.doneCurrent()
        if current is not None and surface is not None:
            current.makeCurrent(surface)


def prepare_window(window) -> None:
    """Before ``window`` (a top-level window) is first shown: a hidden OpenGL widget in it, so that Qt composes it with
    OpenGL from the start (when the graphics card can draw the 3D view).  The 3D views opened in it later then do not
    make Qt switch the window to OpenGL composition — which creates its native window again: the whole window white
    for a moment (user's report: the program flashing when 3D settings ▸ OK showed the first 3D view)."""
    if window.isVisible() or window.findChild(QOpenGLWidget, "glComposition") is not None or not available():
        return
    holder = QOpenGLWidget(window)
    holder.setObjectName("glComposition")
    holder.setGeometry(0, 0, 1, 1)
    holder.hide()  # (never drawn: made before the window is shown, it is enough that Qt knows of it — measured)


# ------------------------------------------------------------------- the canvas of the view
class GLCanvas(QOpenGLWidget):
    """The picture of a :class:`~.surface3d.Surface3DView` drawn on the graphics card: the scene in a multisample
    framebuffer resolved into the widget, at every repaint (turning and zooming at the screen's pace).  Its OpenGL
    objects are freed with its context (:class:`_Resources`).  If its shaders cannot be built or a picture cannot be
    drawn, the view goes back to the software renderer (the reason written in the terminal)."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.resources: _Resources | None = None
        # (Qt's default format, not surface_format(): the window composes the canvas on the screen with a context of
        # that format, which must share the canvas's textures — a core-profile canvas does not share with it on
        # Windows drivers, and the screen shows nothing.  On macOS the default format is surface_format() itself:
        # use_core_profile_by_default.  Its version is checked in initializeGL.)

    @property
    def renderer(self) -> GLRenderer | None:
        return self.resources.renderer if self.resources is not None else None

    def initializeGL(self) -> None:  # noqa: N802 (Qt name; again for a new context: the widget moved elsewhere)
        self.resources = _Resources(self.context())
        self._failed = False
        self._renderer()

    def _renderer(self) -> GLRenderer | None:
        """The renderer of the context (current here), made if it is not there (first drawing, shown again)."""
        if self.resources is not None and self.resources.renderer is None and not getattr(self, "_failed", False):
            try:
                if self.context().format().version() < (3, 3):
                    raise RuntimeError(f"OpenGL {self.context().format().version()} (3.3 needed)")
                self.resources.renderer = GLRenderer()
            except RuntimeError as error:
                self._failed = True
                self._give_up(error)
        return self.renderer

    def release(self) -> None:
        """Free the OpenGL objects now, with the context current (made again when the view is drawn next)."""
        if self.renderer is not None and self.isValid():
            self.makeCurrent()
            try:
                self.resources.renderer.destroy()
            finally:
                self.resources.renderer = None
                self.doneCurrent()

    def hideEvent(self, event) -> None:  # noqa: N802 (closed, or the top view shown: the window still alive)
        self.release()
        super().hideEvent(event)

    def _give_up(self, error: BaseException) -> None:
        print(f"YiSPM 3D view: drawn by the processor from now on — the graphics card could not draw ({error})",
              file=sys.stderr)
        QtCore.QTimer.singleShot(0, self.view.use_software)

    def redraw(self, quick: bool = False) -> None:
        self.update()

    def paintGL(self) -> None:  # noqa: N802
        functions = self.context().extraFunctions()
        view, settings = self.view, self.view.settings
        ratio = self.devicePixelRatioF()
        width, height = max(1, round(self.width() * ratio)), max(1, round(self.height() * ratio))
        if self._renderer() is None or view.model is None:
            r, g, b = (v / 255.0 for v in settings.background)
            functions.glClearColor(r, g, b, 1.0)
            functions.glClear(GL_COLOR_BUFFER_BIT)
            return
        try:
            target = self.renderer.target(width, height, settings.antialiasing)
            target.bind()
            self.renderer.draw(view.model, settings, width, height)
        except Exception as error:  # noqa: BLE001 (never an empty view: the software renderer instead)
            traceback.print_exc()
            self._give_up(error)
            return
        widget = self.defaultFramebufferObject()
        functions.glBindFramebuffer(GL_READ_FRAMEBUFFER, target.handle())
        functions.glBindFramebuffer(GL_DRAW_FRAMEBUFFER, widget)
        functions.glBlitFramebuffer(0, 0, width, height, 0, 0, width, height, GL_COLOR_BUFFER_BIT, GL_NEAREST)
        functions.glBindFramebuffer(GL_FRAMEBUFFER, widget)
        self._annotate(width, height, ratio)

    def _annotate(self, width: int, height: int, ratio: float) -> None:
        """The view's annotations over the picture, in the canvas itself (a widget over it would hide the picture on
        the screen): drawn on a transparent picture by Qt's own painter (as in saved pictures), laid on the canvas."""
        overlay = QtGui.QImage(width, height, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        overlay.setDevicePixelRatio(ratio)
        overlay.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(overlay)
        self.view.annotate(painter, self.width(), self.height())
        painter.end()
        functions = self.context().extraFunctions()
        functions.glActiveTexture(GL_TEXTURE0)  # (the state Qt's painter expects: its own textures on unit 0)
        functions.glPixelStorei(GL_UNPACK_ALIGNMENT, 4)
        painter = QtGui.QPainter(self)
        painter.drawImage(QtCore.QPointF(0.0, 0.0), overlay)
        painter.end()
