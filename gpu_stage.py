"""Real 3D stage rendering on the GPU (OpenGL 3.3 core through moderngl).

Solid, lit geometry (floor, riser, back wall with an LED screen, truss),
fixture heads that turn with pan and tilt, additive volumetric beams and
per-pixel spotlights that throw real pools onto the floor, riser and walls.

The camera is the same pinhole camera as ``stage3d.Camera`` (same eye,
orientation, focal length and principal point), so markers, labels and
clicks computed by the vector code line up with the rendered image.

Rendering is off-screen and the result is returned as a PPM image for a
Tk PhotoImage. If moderngl, numpy or a usable OpenGL driver is missing,
``available()`` is False and callers keep the vector renderer.
"""
import importlib.util

# Optional and imported lazily: on systems that end up using the vector renderer the
# console never loads numpy or moderngl (about 13 MB), see ``_load``.
moderngl = np = None


def _load():
    global moderngl, np
    if np is None:
        import moderngl as _moderngl
        import numpy as _numpy
        moderngl, np = _moderngl, _numpy

MAX_LIGHTS = 64
SAMPLES = 4

SOLID_VS = """
#version 330
uniform mat4 view_proj;
in vec3 in_pos; in vec3 in_normal; in vec3 in_color; in float in_emit;
out vec3 v_world; out vec3 v_normal; out vec3 v_color; out float v_emit;
void main() {
    v_world = in_pos; v_normal = in_normal; v_color = in_color; v_emit = in_emit;
    gl_Position = view_proj * vec4(in_pos, 1.0);
}
"""

SOLID_FS = """
#version 330
#define MAX_LIGHTS %d
uniform int n_lights;
uniform vec3 l_pos[MAX_LIGHTS];
uniform vec3 l_dir[MAX_LIGHTS];
uniform vec3 l_col[MAX_LIGHTS];
uniform vec2 l_cone[MAX_LIGHTS];
uniform vec3 eye;
uniform vec3 ambient;
uniform float fill;
uniform vec4 screen_rect;      // x0, z0, x1, z1 of the LED screen on the back wall
uniform sampler2D screen_image;
uniform bool has_image;
uniform vec3 haze_color;
uniform float haze_density;
in vec3 v_world; in vec3 v_normal; in vec3 v_color; in float v_emit;
out vec4 frag;

vec3 screen_content(vec2 uv) {
    if (has_image) return texture(screen_image, vec2(uv.x, 1.0 - uv.y)).rgb;
    // Default worship-wall look: deep blue glow, faint stars and a soft cross.
    vec3 c = mix(vec3(0.02, 0.07, 0.22), vec3(0.06, 0.16, 0.45), 1.0 - abs(uv.x - 0.5) * 1.4);
    float star = step(0.996, fract(sin(dot(floor(uv * vec2(160.0, 90.0)), vec2(12.9898, 78.233))) * 43758.5453));
    c += star * 0.35;
    float bar_v = smoothstep(0.035, 0.02, abs(uv.x - 0.5)) * step(0.18, uv.y) * step(uv.y, 0.86);
    float bar_h = smoothstep(0.035, 0.02, abs(uv.y - 0.62) * 0.56) * step(0.38, uv.x) * step(uv.x, 0.62);
    float cross_mask = max(bar_v, bar_h);
    float glow = exp(-abs(uv.x - 0.5) * 9.0) * exp(-abs(uv.y - 0.55) * 4.0) * 0.35;
    return c + cross_mask * vec3(0.85, 0.92, 1.0) + glow * vec3(0.3, 0.5, 1.0);
}

void main() {
    vec3 n = normalize(v_normal);
    vec3 view = normalize(eye - v_world);
    vec3 c = v_color * ambient + v_color * v_emit;
    if (v_emit > 1.5) {
        vec2 uv = vec2((v_world.x - screen_rect.x) / (screen_rect.z - screen_rect.x),
                       (v_world.z - screen_rect.y) / (screen_rect.w - screen_rect.y));
        c = screen_content(clamp(uv, 0.0, 1.0)) * 0.9;
    }
    bool floor_surface = n.z > 0.99 && v_world.z < 0.02;
    float shine = floor_surface ? 0.9 : 0.25;
    float power = floor_surface ? 60.0 : 24.0;
    for (int i = 0; i < n_lights; ++i) {
        vec3 L = l_pos[i] - v_world;
        float d = length(L);
        L /= d;
        float spot = smoothstep(l_cone[i].x, l_cone[i].y, dot(-L, l_dir[i]));
        if (spot <= 0.0) continue;
        float diffuse = max(dot(n, L), 0.0);
        float gloss = pow(max(dot(n, normalize(L + view)), 0.0), power) * shine;
        c += (v_color * diffuse + gloss) * l_col[i] * spot * (9.0 / (1.0 + 0.06 * d * d));
    }
    // Soft house light from above the audience so the room reads without any fixture on.
    c += v_color * fill * (0.35 + 0.65 * max(dot(n, normalize(vec3(0.0, -0.6, 0.8))), 0.0));
    float rim = pow(1.0 - max(dot(n, view), 0.0), 3.0) * 0.05;
    c += rim * vec3(0.4, 0.6, 0.8);
    // Atmospheric haze: distant surfaces sink into a deep blue, as in the Figma stage.
    float haze_amount = 1.0 - exp(-haze_density * length(eye - v_world));
    c = mix(c, haze_color, haze_amount);
    c = c / (1.0 + 0.35 * c);             // gentle tone map keeps bright pools from clipping
    frag = vec4(pow(c, vec3(1.0 / 2.2)), 1.0);
}
""" % MAX_LIGHTS

BEAM_VS = """
#version 330
uniform mat4 view_proj;
in vec3 in_pos; in vec3 in_normal; in vec3 in_color; in float in_t;
out vec3 v_world; out vec3 v_normal; out vec3 v_color; out float v_t;
void main() {
    v_world = in_pos; v_normal = in_normal; v_color = in_color; v_t = in_t;
    gl_Position = view_proj * vec4(in_pos, 1.0);
}
"""

BEAM_FS = """
#version 330
uniform vec3 eye;
uniform float haze;
in vec3 v_world; in vec3 v_normal; in vec3 v_color; in float v_t;
out vec4 frag;
void main() {
    vec3 view = normalize(eye - v_world);
    float facing = abs(dot(normalize(v_normal), view));
    float core = pow(facing, 3.0);
    float fall = exp(-2.2 * v_t) * (1.0 - 0.6 * smoothstep(0.85, 1.0, v_t));
    vec3 c = v_color * core * fall * haze;
    frag = vec4(pow(c / (1.0 + 0.35 * c), vec3(1.0 / 2.2)), 1.0);
}
"""

FLOOR = (0.22, 0.23, 0.26)
RISER = (0.30, 0.31, 0.34)
WALL = (0.10, 0.12, 0.15)
TRUSS = (0.55, 0.57, 0.60)
BODY = (0.10, 0.11, 0.12)
SCREEN = (0.05, 0.12, 0.26)
SPEAKER = (0.07, 0.075, 0.08)


def screen_rect(dims):
    """LED screen on the back wall: x0, z0, x1, z1 in metres."""
    W, _, H = dims
    return W * .3, H * .3, W * .7, H * .85


def available():
    return all(importlib.util.find_spec(name) is not None for name in ("moderngl", "numpy"))


def look_at(camera):
    """View matrix (column-major for OpenGL) from a stage3d.Camera."""
    _load()
    r, u, f, e = camera.right, camera.up, camera.forward, camera.eye
    rows = (r, u, tuple(-c for c in f))
    view = np.identity(4, dtype="f4")
    for i, row in enumerate(rows):
        view[i, :3] = row
        view[i, 3] = -sum(a * b for a, b in zip(row, e))
    return view


def projection(camera, width, height, near=0.1, far=200.0):
    """Pinhole projection reproducing stage3d.Camera.project exactly (pixel focal and centre)."""
    _load()
    proj = np.zeros((4, 4), dtype="f4")
    proj[0, 0] = 2 * camera.focal / width
    proj[0, 2] = 1 - 2 * camera.cx / width
    proj[1, 1] = 2 * camera.focal / height
    proj[1, 2] = 2 * camera.cy / height - 1
    proj[2, 2] = -(far + near) / (far - near)
    proj[2, 3] = -2 * far * near / (far - near)
    proj[3, 2] = -1
    return proj


class Mesh:
    """Interleaved triangles: position, normal, colour, extra (emit or beam t)."""

    def __init__(self):
        self.data = []

    def tri(self, a, b, c, normal, color, extra=0.0):
        for p in (a, b, c):
            self.data.extend((*p, *normal, *color, extra))

    def quad(self, a, b, c, d, normal, color, extra=0.0):
        """Quad a-b-c-d; winding is fixed so the front face points along ``normal``."""
        ab = tuple(y - x for x, y in zip(a, b))
        ac = tuple(y - x for x, y in zip(a, c))
        cross = (ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0])
        if sum(x * y for x, y in zip(cross, normal)) < 0:
            a, b, c, d = a, d, c, b
        self.tri(a, b, c, normal, color, extra)
        self.tri(a, c, d, normal, color, extra)

    def box(self, x0, y0, z0, x1, y1, z1, color, extra=0.0):
        p = lambda x, y, z: (x, y, z)  # noqa: E731
        self.quad(p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1), (0, 0, 1), color, extra)
        self.quad(p(x0, y0, z0), p(x1, y0, z0), p(x1, y1, z0), p(x0, y1, z0), (0, 0, -1), color, extra)
        self.quad(p(x0, y0, z0), p(x1, y0, z0), p(x1, y0, z1), p(x0, y0, z1), (0, -1, 0), color, extra)
        self.quad(p(x0, y1, z0), p(x1, y1, z0), p(x1, y1, z1), p(x0, y1, z1), (0, 1, 0), color, extra)
        self.quad(p(x0, y0, z0), p(x0, y1, z0), p(x0, y1, z1), p(x0, y0, z1), (-1, 0, 0), color, extra)
        self.quad(p(x1, y0, z0), p(x1, y1, z0), p(x1, y1, z1), p(x1, y0, z1), (1, 0, 0), color, extra)

    def array(self):
        _load()
        return np.array(self.data, dtype="f4")


def _bases(directions):
    """Two unit vectors perpendicular to each direction (N x 3 arrays)."""
    _load()
    d = directions
    helper = np.where(np.abs(d[:, 2:3]) < .9, [[0.0, 0.0, 1.0]], [[1.0, 0.0, 0.0]])
    s = np.cross(d, helper)
    s /= np.linalg.norm(s, axis=1, keepdims=True)
    return s, np.cross(d, s)


def static_scene(dims, fixtures, room=True):
    """Floor, riser, back wall, LED screen and truss for the fixtures' rigging positions.

    ``fixtures`` is a list of (x, y, z) world positions, used only to place truss bars.
    """
    _load()
    W, D, H = dims
    mesh = Mesh()
    mesh.quad((-W, -D, 0), (2 * W, -D, 0), (2 * W, D, 0), (-W, D, 0), (0, 0, 1), FLOOR)
    if room:
        rise = .3
        mesh.box(W * .19, D * .26, 0, W * .81, D * .74, rise, RISER)
        mesh.quad((0, D, 0), (W, D, 0), (W, D, H), (0, D, H), (0, -1, 0), WALL)
        mesh.quad((0, 0, 0), (0, D, 0), (0, D, H), (0, 0, H), (1, 0, 0), WALL)
        mesh.quad((W, 0, 0), (W, D, 0), (W, D, H), (W, 0, H), (-1, 0, 0), WALL)
        x0, z0, x1, z1 = screen_rect(dims)
        mesh.quad((x0, D - .02, z0), (x1, D - .02, z0), (x1, D - .02, z1), (x0, D - .02, z1), (0, -1, 0), SCREEN, 2.0)
        # Stage set from the Figma worship stage: front step, drum riser and speaker stacks,
        # lit only by the real fixtures.
        mesh.box(W * .3, D * .22, 0, W * .7, D * .26, rise * .5, RISER)
        mesh.box(W * .43, D * .6, rise, W * .57, D * .72, rise + .3, RISER)
        for x in (.13, .87):
            mesh.box(W * x - .35, D * .28, 0, W * x + .35, D * .28 + .6, 1.7, SPEAKER)
    rows = {}
    for x, y, z in fixtures:
        if z > 1.2:
            rows.setdefault((round(y, 1), round(z, 1)), []).append(x)
    for (y, z), xs in rows.items():
        top = z + .32
        mesh.box(min(xs) - .5, y - .15, top - .15, max(xs) + .5, y + .15, top + .15, TRUSS)
    return mesh.array()


def beam_geometry(beams, segments=20):
    """Cone side triangles for every beam, in world space, built with numpy for one draw call.

    Each beam: origin, direction (unit), length, radius at the end, colour (linear RGB 0-1 x intensity).
    Vertex layout: position, normal, colour, t (0 at the lens, 1 at the far end).
    """
    _load()
    if not beams:
        return None
    origin = np.array([b[0] for b in beams], "f4")
    direction = np.array([b[1] for b in beams], "f4")
    length = np.array([b[2] for b in beams], "f4")[:, None]
    radius = np.array([b[3] for b in beams], "f4")[:, None]
    color = np.array([b[4] for b in beams], "f4")
    s, t = _bases(direction)
    angles = np.linspace(0, 2 * np.pi, segments + 1, dtype="f4")
    ca, sa = np.cos(angles)[None, :, None], np.sin(angles)[None, :, None]
    radial = ca * s[:, None, :] + sa * t[:, None, :]                       # B, S+1, 3
    end = origin + direction * length
    ring = end[:, None, :] + radius[:, None, :] * radial
    slope = (radius / np.maximum(length, 1e-3))[:, None, :]
    normal = radial - slope * direction[:, None, :]
    n = len(beams)
    verts = np.empty((n, segments, 3, 10), "f4")
    verts[:, :, 0, 0:3] = origin[:, None, :]
    verts[:, :, 0, 3:6] = (normal[:, :-1] + normal[:, 1:]) / 2
    verts[:, :, 0, 9] = 0.0
    verts[:, :, 1, 0:3] = ring[:, :-1]
    verts[:, :, 1, 3:6] = normal[:, :-1]
    verts[:, :, 2, 0:3] = ring[:, 1:]
    verts[:, :, 2, 3:6] = normal[:, 1:]
    verts[:, :, 1:, 9] = 1.0
    verts[:, :, :, 6:9] = color[:, None, None, :]
    return verts.reshape(-1)


def head_geometry(heads, segments=10):
    """Fixture heads: a short dark cylinder aimed along the beam, with a glowing lens. Built with numpy."""
    _load()
    if not heads:
        return None
    front = np.array([h[0] for h in heads], "f4")
    direction = np.array([h[1] for h in heads], "f4")
    lens = np.array([h[2] for h in heads], "f4")
    s, t = _bases(direction)
    r = .13
    angles = np.linspace(0, 2 * np.pi, segments + 1, dtype="f4")
    radial = np.cos(angles)[None, :, None] * s[:, None, :] + np.sin(angles)[None, :, None] * t[:, None, :]
    back = front - direction * .34
    f_ring = front[:, None, :] + r * radial
    b_ring = back[:, None, :] + r * radial
    n = len(heads)
    body = np.array(BODY, "f4")
    side = np.empty((n, segments, 6, 10), "f4")
    corners = (b_ring[:, :-1], b_ring[:, 1:], f_ring[:, 1:], b_ring[:, :-1], f_ring[:, 1:], f_ring[:, :-1])
    normals = (radial[:, :-1], radial[:, 1:], radial[:, 1:], radial[:, :-1], radial[:, 1:], radial[:, :-1])
    for k, (corner, normal) in enumerate(zip(corners, normals)):
        side[:, :, k, 0:3] = corner
        side[:, :, k, 3:6] = normal
    side[:, :, :, 6:9] = body
    side[:, :, :, 9] = 0.0
    cap = np.empty((n, segments, 3, 10), "f4")
    cap[:, :, 0, 0:3] = front[:, None, :]
    cap[:, :, 1, 0:3] = f_ring[:, :-1]
    cap[:, :, 2, 0:3] = f_ring[:, 1:]
    cap[:, :, :, 3:6] = direction[:, None, None, :]
    cap[:, :, :, 6:9] = lens[:, None, None, :]
    cap[:, :, :, 9] = 1.0
    back_cap = np.empty((n, segments, 3, 10), "f4")
    back_cap[:, :, 0, 0:3] = back[:, None, :]
    back_cap[:, :, 1, 0:3] = b_ring[:, 1:]
    back_cap[:, :, 2, 0:3] = b_ring[:, :-1]
    back_cap[:, :, :, 3:6] = -direction[:, None, None, :]
    back_cap[:, :, :, 6:9] = body
    back_cap[:, :, :, 9] = 0.0
    return np.concatenate([side.reshape(-1), cap.reshape(-1), back_cap.reshape(-1)])


def create_context(in_console=True):
    """Off-screen OpenGL 3.3 context.

    On Linux the console only uses EGL, which needs no X window: an X11 context in
    the same process as Tk faults with BadWindow when either side walks or destroys
    windows. The probe process may fall back to X11 because it has no Tk.
    Other platforms use the native default (WGL, CGL).
    """
    _load()
    import sys
    if sys.platform.startswith("linux"):
        try:
            return moderngl.create_standalone_context(require=330, backend="egl")
        except Exception:
            if in_console:
                raise
    return moderngl.create_standalone_context(require=330)


def _finish():
    """The driver's glFinish, called so that Python's lock is free meanwhile (ctypes gives it away, moderngl does not)."""
    import ctypes
    import ctypes.util
    import sys
    try:
        if sys.platform == "win32":
            found = ctypes.WinDLL("opengl32").glFinish
        elif sys.platform == "darwin":
            found = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL").glFinish
        else:
            found = ctypes.CDLL(ctypes.util.find_library("OpenGL") or ctypes.util.find_library("GL") or "libGL.so.1").glFinish
        found.argtypes, found.restype = (), None
        return found
    except (OSError, AttributeError):
        return lambda: None


_wait = None


def wait_for_card():
    """Until the picture is drawn. Reading it back would wait as well, but with the lock that the DMX output needs for every frame."""
    global _wait
    if _wait is None:
        _wait = _finish()
    _wait()


class GpuStage:
    """One OpenGL context, reused for every stage canvas."""

    def __init__(self):
        self.ctx = create_context()
        self.solid = self.ctx.program(vertex_shader=SOLID_VS, fragment_shader=SOLID_FS)
        self.beam = self.ctx.program(vertex_shader=BEAM_VS, fragment_shader=BEAM_FS)
        self.targets = {}
        self.static = {}
        self.screen_texture = None
        self.screen_source = None
        self.crowd = None
        self.renderer = self.ctx.info.get("GL_RENDERER", "OpenGL")
        self.software = is_software(self.renderer)

    def release(self):
        self.ctx.release()

    def set_screen_image(self, rgb_bytes, size, source):
        """Show an RGB image (top row first) on the LED screen; ``None`` restores the default."""
        if source == self.screen_source:
            return
        if self.screen_texture is not None:
            self.screen_texture.release()
            self.screen_texture = None
        self.screen_source = source
        if rgb_bytes is not None:
            texture = self.ctx.texture(size, 3, rgb_bytes, alignment=1)
            texture.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            texture.build_mipmaps()
            self.screen_texture = texture

    def _target(self, width, height):
        key = (width, height)
        if key not in self.targets:
            if len(self.targets) > 6:  # thumbnails and resizes: keep memory bounded
                for target in self.targets.values():
                    for item in target:
                        item.release()
                self.targets.clear()
            samples = min(SAMPLES, self.ctx.max_samples)
            color = self.ctx.renderbuffer((width, height), 3, samples=samples)
            depth = self.ctx.depth_renderbuffer((width, height), samples=samples)
            msaa = self.ctx.framebuffer(color_attachments=[color], depth_attachment=depth)
            resolved_color = self.ctx.renderbuffer((width, height), 3)
            resolved = self.ctx.framebuffer(color_attachments=[resolved_color])
            self.targets[key] = (color, depth, msaa, resolved_color, resolved)
        return self.targets[key]

    def _static_vao(self, key, builder):
        if key not in self.static:
            if len(self.static) > 8:
                for vbo, vao, _ in self.static.values():
                    vao.release()
                    vbo.release()
                self.static.clear()
            data = builder()
            vbo = self.ctx.buffer(data.tobytes())
            vao = self.ctx.vertex_array(self.solid, [(vbo, "3f 3f 3f 1f", "in_pos", "in_normal", "in_color", "in_emit")])
            self.static[key] = (vbo, vao, len(data) // 10)
        return self.static[key][1]

    def render(self, camera, width, height, dims, rig, lights, beams, heads, room=True, haze=.35, static_key=None,
               fill=.022, haze_density=.03, crowd=None):
        """Render one frame; returns binary PPM bytes (top row first).

        rig: fixture world positions for truss placement.
        crowd: rows for thousands of lights (large_stage.Picture), drawn by gpu_crowd.
        lights: (position, direction, colour*intensity, cos_outer, cos_inner) for the spotlight pass.
        beams: see beam_geometry. heads: see head_geometry.
        """
        ctx = self.ctx
        width, height = max(16, int(width)), max(16, int(height))
        *_, msaa, _, resolved = self._target(width, height)
        view_proj = (projection(camera, width, height) @ look_at(camera)).T.astype("f4").tobytes()
        msaa.use()
        ctx.viewport = (0, 0, width, height)
        ctx.clear(0.015, 0.025, 0.04, 1.0, depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        ctx.disable(moderngl.BLEND)

        lights = sorted(lights, key=lambda light: -sum(light[2]))[:MAX_LIGHTS]
        self.solid["view_proj"].write(view_proj)
        self.solid["eye"].value = tuple(camera.eye)
        self.solid["ambient"].value = (0.006, 0.007, 0.01)
        self.solid["fill"].value = fill
        self.solid["screen_rect"].value = screen_rect(dims)
        self.solid["haze_color"].value = (0.0015, 0.004, 0.014)
        self.solid["haze_density"].value = haze_density
        self.solid["has_image"].value = self.screen_texture is not None
        if self.screen_texture is not None:
            self.screen_texture.use(0)
            self.solid["screen_image"].value = 0
        self.solid["n_lights"].value = len(lights)
        if lights:
            pad = MAX_LIGHTS - len(lights)
            self.solid["l_pos"].write(np.array([l[0] for l in lights] + [(0, 0, 0)] * pad, "f4").tobytes())
            self.solid["l_dir"].write(np.array([l[1] for l in lights] + [(0, 0, -1)] * pad, "f4").tobytes())
            self.solid["l_col"].write(np.array([l[2] for l in lights] + [(0, 0, 0)] * pad, "f4").tobytes())
            self.solid["l_cone"].write(np.array([(l[3], l[4]) for l in lights] + [(1, 1)] * pad, "f4").tobytes())
        key = static_key if static_key is not None else (dims, tuple(rig), room)
        self._static_vao(key, lambda: static_scene(dims, rig, room)).render()

        if crowd is not None:
            many = self.crowd
            if many is None:
                from gpu_crowd import Crowd
                many = self.crowd = Crowd(self)
            many.draw_heads(view_proj, camera, crowd.heads, crowd.dots, camera.focal, crowd.least)
            many.draw_light(view_proj, camera, crowd.pools, crowd.beams, haze * crowd.haze)
            many.draw_rings(view_proj, crowd.rings, camera.focal, crowd.least + 8)
        heads_data = head_geometry(heads)
        if heads_data is not None:
            vbo = ctx.buffer(heads_data.tobytes())
            vao = ctx.vertex_array(self.solid, [(vbo, "3f 3f 3f 1f", "in_pos", "in_normal", "in_color", "in_emit")])
            vao.render()
            vao.release()
            vbo.release()

        beam_data = beam_geometry(beams)
        if beam_data is not None:
            ctx.disable(moderngl.CULL_FACE)
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.ONE, moderngl.ONE
            ctx.depth_mask = False
            self.beam["view_proj"].write(view_proj)
            self.beam["eye"].value = tuple(camera.eye)
            self.beam["haze"].value = haze
            vbo = ctx.buffer(beam_data.tobytes())
            vao = ctx.vertex_array(self.beam, [(vbo, "3f 3f 3f 1f", "in_pos", "in_normal", "in_color", "in_t")])
            vao.render()
            vao.release()
            vbo.release()
            ctx.depth_mask = True
            ctx.disable(moderngl.BLEND)

        ctx.copy_framebuffer(resolved, msaa)
        wait_for_card()
        pixels = np.frombuffer(resolved.read(components=3, alignment=1), dtype=np.uint8)
        pixels = pixels.reshape(height, width, 3)[::-1]
        return b"P6 %d %d 255\n" % (width, height) + pixels.tobytes()


SOFTWARE_WORDS = ("llvmpipe", "softpipe", "swiftshader", "software", "basic render", "gdi generic")

_shared = None
_failed = None
_probe = None
_asking = None                  # the thread that finds out, one at a time


def is_software(renderer):
    name = (renderer or "").lower()
    return any(word in name for word in SOFTWARE_WORDS)


def describe_context():
    """Renderer facts for the probe process: create a context, report, release."""
    ctx = create_context(in_console=False)
    try:
        renderer = ctx.info.get("GL_RENDERER", "OpenGL")
        return {"renderer": renderer, "software": is_software(renderer)}
    finally:
        ctx.release()


def run_probe(path):
    """Entry point for the probe process: write the renderer facts as JSON to ``path``.

    A file, not stdout, because windowed builds on Windows have no usable stdout.
    """
    import json
    try:
        facts = describe_context()
    except Exception as exc:
        facts = {"error": str(exc)[:200]}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(facts, handle)


def probe(timeout=8):
    """Find out which OpenGL renderer exists without loading it into this process.

    Opening a context loads the driver (about 90 MB for software OpenGL). Auto mode
    only wants the GPU on real graphics hardware, so the check runs in a short-lived
    child process: on software-only systems the console never pays that memory.
    """
    global _probe
    if _probe is not None:
        return _probe
    if not available():
        _probe = {"error": "moderngl and numpy are not installed"}
        return _probe
    import json
    import os
    import subprocess
    import sys
    import tempfile
    handle, path = tempfile.mkstemp(prefix="pulse-gpu-", suffix=".json")
    os.close(handle)
    if getattr(sys, "frozen", False):
        command = [sys.executable, "--gpu-probe", path]
    else:
        command = [sys.executable, "-c", "import sys, gpu_stage; gpu_stage.run_probe(sys.argv[1])", path]
    try:
        subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=timeout, cwd=os.path.dirname(os.path.abspath(__file__)),
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with open(path, encoding="utf-8") as result:
            text = result.read()
        _probe = json.loads(text) if text.strip() else {"error": "the OpenGL check did not report"}
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        _probe = {"error": str(exc)[:200]}
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    return _probe


def probe_async():
    """Start ``probe`` on a background thread so the console never waits for it."""
    import threading
    global _asking
    if _probe is None and available() and not (_asking and _asking.is_alive()):
        _asking = threading.Thread(target=probe, name="gpu-probe", daemon=True)
        _asking.start()


def probe_ready():
    return _probe is not None or not available()


def wait_for_probe(seconds):
    """True when the check of the card is done, after waiting for it no longer than ``seconds``."""
    probe_async()
    if not probe_ready() and _asking is not None:
        _asking.join(seconds)
    return probe_ready()


def shared(require_hardware=False):
    """The process-wide renderer, or None if the GPU path is unavailable (reason in ``failure()``).

    With ``require_hardware`` the context is only created after ``probe`` reports a
    hardware renderer, so software-only systems keep their memory.
    """
    global _shared, _failed
    if _shared is None and _failed is None:
        if not available():
            _failed = "moderngl and numpy are not installed"
            return None
        if require_hardware:
            facts = probe()
            if "error" in facts:
                _failed = f"OpenGL unavailable: {facts['error']}"
                return None
            if facts.get("software"):
                return None
        try:
            _shared = GpuStage()
        except Exception as exc:  # driver, context or shader failure: keep the vector renderer
            _failed = f"OpenGL unavailable: {exc}"
    return _shared


def opened():
    """The renderer exists already, or was tried and failed: asking for it costs nothing."""
    return _shared is not None or _failed is not None


def failure():
    return _failed


def disable(reason):
    """Stop using the GPU after a runtime failure."""
    global _shared, _failed
    # The context is dropped without a native release: after a driver failure the
    # release itself can fault, and the few megabytes are not worth that risk.
    _shared, _failed = None, reason
