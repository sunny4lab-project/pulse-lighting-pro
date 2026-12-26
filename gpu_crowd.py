"""Thousands of lights in the 3D stage: the graphics card repeats one shape for every light.

gpu_stage builds the triangles of every beam and head in Python, which is right for the few dozen lights of a church and too slow for
thousands. Here only one row of figures per light goes to the card: where it is, where it points, its colour. Same room, same camera."""
import gpu_stage

SIDES = 16                                  # of a cone and of a head

COMMON = """
#version 330
uniform mat4 view_proj;
void axes(vec3 d, out vec3 s, out vec3 t) {
    vec3 helper = abs(d.z) < .9 ? vec3(0., 0., 1.) : vec3(1., 0., 0.);
    s = normalize(cross(d, helper)); t = cross(d, s);
}
"""
BEAM_VS = COMMON + """
in vec3 in_ring;                            // cos, sin, 0 at the lens / 1 at the far end
in vec3 i_from; in vec3 i_dir; in vec2 i_size; in vec3 i_color;
out vec3 v_world; out vec3 v_normal; out vec3 v_color; out float v_t;
void main() {
    vec3 s, t; axes(i_dir, s, t);
    vec3 radial = in_ring.x * s + in_ring.y * t;
    v_t = in_ring.z; v_color = i_color;
    v_normal = radial - i_size.y / max(i_size.x, .001) * i_dir;
    v_world = i_from + in_ring.z * (i_dir * i_size.x + radial * i_size.y);
    gl_Position = view_proj * vec4(v_world, 1.);
}
"""
HEAD_VS = COMMON + """
in vec4 in_part;                            // cos, sin, 0 back / 1 front, 1 for the lens
in vec3 i_from; in vec3 i_dir; in vec3 i_color;
out vec3 v_world; out vec3 v_normal; out vec3 v_color; out float v_emit;
void main() {
    vec3 s, t; axes(i_dir, s, t);
    vec3 radial = in_part.x * s + in_part.y * t;
    v_world = i_from - i_dir * .34 * (1. - in_part.z) + radial * .13;
    v_normal = in_part.w > .5 ? i_dir : normalize(radial + i_dir * .001);
    v_color = in_part.w > .5 ? i_color : vec3(%f, %f, %f);
    v_emit = in_part.w;
    gl_Position = view_proj * vec4(v_world, 1.);
}
""" % gpu_stage.BODY
POOL_VS = COMMON + """
in vec2 in_corner;
in vec3 i_at; in vec3 i_long; in vec3 i_wide; in vec3 i_color;
out vec2 v_at; out vec3 v_color;
void main() {
    v_at = in_corner; v_color = i_color;
    gl_Position = view_proj * vec4(i_at + in_corner.x * i_long + in_corner.y * i_wide, 1.);
}
"""
POOL_FS = """
#version 330
in vec2 v_at; in vec3 v_color; out vec4 frag;
void main() {
    float d = dot(v_at, v_at);
    if (d >= 1.) discard;
    vec3 c = v_color * .5 * pow(1. - d, 1.5);
    frag = vec4(pow(c / (1. + .35 * c), vec3(1. / 2.2)), 1.);
}
"""
DOT_VS = COMMON + """
uniform float focal;                        // pixels for one metre at one metre
uniform float least;
in vec3 i_from; in vec3 i_color; in float i_size;
out vec3 v_color;
void main() {
    gl_Position = view_proj * vec4(i_from, 1.);
    gl_PointSize = clamp(focal * i_size / max(gl_Position.w, .1), least, 64.);
    v_color = i_color;
}
"""
DOT_FS = """
#version 330
uniform bool ring;
in vec3 v_color; out vec4 frag;
void main() {
    float d = length(gl_PointCoord * 2. - 1.);
    if (d > 1. || ring && d < .72) discard;
    frag = vec4(ring ? v_color : pow(v_color / (1. + .35 * v_color), vec3(1. / 2.2)), 1.);
}
"""


class Crowd:
    """The programs and the one shape of each kind, on the renderer's own context."""

    def __init__(self, gpu):
        gpu_stage._load()
        np, ctx = gpu_stage.np, gpu.ctx
        self.gpu, self.buffers = gpu, {}
        turn = np.linspace(0, 2 * np.pi, SIDES + 1)
        ring = np.stack([np.cos(turn), np.sin(turn)], 1)
        middle = (turn[:-1] + turn[1:]) / 2
        cone = np.empty((SIDES, 3, 3), "f4")
        cone[:, 0] = np.stack([np.cos(middle), np.sin(middle), np.zeros(SIDES)], 1)
        cone[:, 1, :2], cone[:, 2, :2], cone[:, 1:, 2] = ring[:-1], ring[1:], 1
        head = np.zeros((SIDES, 9, 4), "f4")
        for k, (side, front) in enumerate(((0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1))):
            head[:, k, :2], head[:, k, 2] = ring[side:side + SIDES], front
        head[:, 6, :], head[:, 7, :2], head[:, 8, :2], head[:, 6:, 2:] = 0, ring[:-1], ring[1:], 1
        self.shapes = {"beam": (ctx.buffer(cone.tobytes()), "3f", ("in_ring",), SIDES * 3), "head": (ctx.buffer(head.tobytes()), "4f", ("in_part",), SIDES * 9),
                       "pool": (ctx.buffer(np.array([(-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)], "f4").tobytes()), "2f", ("in_corner",), 6)}
        self.programs = {"beam": ctx.program(vertex_shader=BEAM_VS, fragment_shader=gpu_stage.BEAM_FS), "head": ctx.program(vertex_shader=HEAD_VS, fragment_shader=gpu_stage.SOLID_FS),
                         "pool": ctx.program(vertex_shader=POOL_VS, fragment_shader=POOL_FS), "dot": ctx.program(vertex_shader=DOT_VS, fragment_shader=DOT_FS)}
        self.rows = {"beam": ("3f 3f 2f 3f/i", ("i_from", "i_dir", "i_size", "i_color")), "head": ("3f 3f 3f/i", ("i_from", "i_dir", "i_color")),
                     "pool": ("3f 3f 3f 3f/i", ("i_at", "i_long", "i_wide", "i_color")), "dot": ("3f 3f 1f", ("i_from", "i_color", "i_size"))}

    def _draw(self, what, table):
        """One row of ``table`` (floats) for each repeat. The buffer is kept and only grows."""
        ctx, moderngl = self.gpu.ctx, gpu_stage.moderngl
        data = table.astype("f4", copy=False).tobytes()
        held = self.buffers.get(what)
        if held is None or held[0].size < len(data):
            if held is not None:
                held[1].release()
                held[0].release()
            buffer = ctx.buffer(reserve=max(4096, len(data) * 3 // 2), dynamic=True)
            layout, names = self.rows[what]
            content = [(buffer, layout, *names)]
            if what in self.shapes:
                shape = self.shapes[what]
                content.insert(0, (shape[0], shape[1], *shape[2]))
            held = self.buffers[what] = buffer, ctx.vertex_array(self.programs[what], content)
        held[0].orphan()
        held[0].write(data)
        if what in self.shapes:
            held[1].render(moderngl.TRIANGLES, vertices=self.shapes[what][3], instances=len(table))
        else:
            held[1].render(moderngl.POINTS, vertices=len(table))

    def draw_heads(self, view_proj, camera, heads, dots, focal, least):
        ctx, moderngl = self.gpu.ctx, gpu_stage.moderngl
        if len(heads):
            program, solid = self.programs["head"], self.gpu.solid
            for name in ("eye", "ambient", "fill", "screen_rect", "haze_color", "haze_density", "has_image", "n_lights"):
                program[name].value = solid[name].value
            for name in ("l_pos", "l_dir", "l_col", "l_cone"):
                program[name].write(solid[name].read())
            program["view_proj"].write(view_proj)
            self._draw("head", heads)
        if len(dots):
            self._dots(view_proj, dots, focal, least, False)

    def _dots(self, view_proj, dots, focal, least, ring):
        ctx, moderngl = self.gpu.ctx, gpu_stage.moderngl
        ctx.enable(moderngl.PROGRAM_POINT_SIZE)
        program = self.programs["dot"]
        program["view_proj"].write(view_proj)
        program["focal"].value, program["least"].value, program["ring"].value = float(focal), float(least), ring
        self._draw("dot", dots)

    def draw_light(self, view_proj, camera, pools, beams, haze):
        """Added on top of the picture, so the order does not matter."""
        ctx, moderngl = self.gpu.ctx, gpu_stage.moderngl
        ctx.disable(moderngl.CULL_FACE)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE
        ctx.depth_mask = False
        try:
            if len(pools):
                self.programs["pool"]["view_proj"].write(view_proj)
                self._draw("pool", pools)
            if len(beams):
                program = self.programs["beam"]
                program["view_proj"].write(view_proj)
                program["eye"].value, program["haze"].value = tuple(camera.eye), haze
                self._draw("beam", beams)
        finally:
            ctx.depth_mask = True
            ctx.disable(moderngl.BLEND)

    def draw_rings(self, view_proj, rings, focal, least):
        ctx, moderngl = self.gpu.ctx, gpu_stage.moderngl
        if len(rings):
            ctx.disable(moderngl.DEPTH_TEST)
            self._dots(view_proj, rings, focal, least, True)
            ctx.enable(moderngl.DEPTH_TEST)
