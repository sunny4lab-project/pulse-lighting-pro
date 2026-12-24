"""stage_render.render on the graphics chip (Phase 6): the same sums, one small program run for every pixel.

Runs only in the studio's own process, off screen, through OpenGL 3.3, which Apple Silicon and the graphics built into Intel
and AMD processors have. The picture process tries it once; when there is no driver, or it fails, it goes on with the
processor. The surfaces each pixel looks at come from stage_render.View, so both ways see the same stage.
"""
import math

import stage_render

BATCH = 24                                               # lights per pass: well inside what the smallest drivers allow

VERTEX = "#version 330\nin vec2 at; void main() { gl_Position = vec4(at, 0.0, 1.0); }"
LIGHT = """#version 330
#define N %d
uniform sampler2D points; uniform sampler2D normals; uniform sampler2D rays;
uniform int count, air; uniform float haze, clock, start; uniform bool cover;
uniform vec4 origin[N], direction[N], light[N], lens[N], near_eye[N];
layout(location = 0) out vec4 landed; layout(location = 1) out vec4 glowing;
float thickness(vec3 p) {
    if (air == 2) return 0.25 + 2.6 * exp(-max(p.z, 0.0) / 0.6);
    if (air == 1) return 1.0 + 0.55 * sin(1.3 * p.x + 0.31 * clock) * sin(1.1 * p.y - 0.23 * clock + 1.7 * p.z);
    return 1.0;
}
void main() {
    ivec2 at = ivec2(gl_FragCoord.xy);
    vec4 place = texelFetch(points, at, 0); vec3 normal = texelFetch(normals, at, 0).xyz; vec4 ray = texelFetch(rays, at, 0);
    bool surface = place.w > 0.5;
    vec3 total = vec3(0.0), shine = vec3(0.0);
    for (int i = 0; i < count; ++i) {
        float spread = lens[i].x, gain = lens[i].y, reach = lens[i].z;
        vec3 way = direction[i].xyz;
        if (surface) {
            vec3 d = place.xyz - origin[i].xyz;
            float d2 = max(dot(d, d), 0.04), along = dot(d, way);
            float ratio = sqrt(max(d2 - along * along, 0.0)) / (max(along, 1e-3) * spread);
            if (along > 0.0 && ratio < 2.0) {
                float facing = max(-dot(d, normal) / sqrt(d2), 0.0);
                total += min(exp(-2.0 * ratio * ratio) * facing * 25.0 / d2 * gain * 1.6, 8.0) * light[i].rgb;
            }
        }
        if (haze > 0.0 && !cover) {
            vec3 w0 = near_eye[i].xyz;                              // the eye seen from the lamp
            float rd = dot(ray.xyz, way), de = dot(w0, way) + start * rd, re = dot(ray.xyz, w0) + start;
            float below = max(1.0 - rd * rd, 1e-3);
            float t = max((rd * de - re) / below, -start);
            float s = clamp(de + t * rd, 0.0, reach);
            t = clamp(s * rd - re, -start, (surface ? ray.w : 1e9) - start);
            vec3 gap = w0 + ray.xyz * (start + t) - way * s;
            float radius = 0.06 + s * spread;
            float glow = exp(-2.0 * dot(gap, gap) / (radius * radius)) / (radius * sqrt(below));
            glow *= 0.11 * haze * gain * (1.0 - 0.55 * s / reach) * thickness(origin[i].xyz + way * s);
            shine += min(glow, 2.5) * light[i].rgb;
        }
    }
    landed = vec4(total, 1.0); glowing = vec4(shine, 1.0);
}""" % BATCH
FINISH = """#version 330
uniform sampler2D landed; uniform sampler2D glowing; uniform sampler2D albedo; uniform float room; uniform float exposure;
out vec4 seen;
void main() {
    ivec2 at = ivec2(gl_FragCoord.xy);
    vec3 c = (texelFetch(albedo, at, 0).rgb * (texelFetch(landed, at, 0).rgb + room) + texelFetch(glowing, at, 0).rgb) * exposure;
    c = mix(c, 0.8 + 0.2 * (1.0 - exp(-(c - 0.8) / 0.2)), greaterThan(c, vec3(0.8)));
    seen = vec4(pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
}"""


class Renderer:
    """One off-screen context. Every failure is an exception; the caller then uses the processor."""

    def __init__(self):
        import moderngl
        import numpy
        self.np = numpy
        self.gl = moderngl.create_standalone_context(require=330)
        self.name = self.gl.info["GL_RENDERER"]
        if any(word in self.name.lower() for word in ("llvmpipe", "software", "gdi generic", "basic render", "swiftshader")):
            self.gl.release()
            raise RuntimeError("only a software driver")        # the plain way is faster than a pretended graphics chip
        self.one, self.add = moderngl.BLEND, (moderngl.ONE, moderngl.ONE)
        corners = self.gl.buffer(numpy.array([-1, -1, 3, -1, -1, 3], "f4").tobytes())
        self.light = self.gl.program(vertex_shader=VERTEX, fragment_shader=LIGHT)
        self.finish = self.gl.program(vertex_shader=VERTEX, fragment_shader=FINISH)
        self.pass_light = self.gl.vertex_array(self.light, [(corners, "2f", "at")])
        self.pass_finish = self.gl.vertex_array(self.finish, [(corners, "2f", "at")])
        for index, name in enumerate(("points", "normals", "rays")):
            self.light[name] = index
        for index, name in enumerate(("landed", "glowing", "albedo")):
            self.finish[name] = index
        self.stages = {}                                       # id(view) -> its pictures on the chip

    def _stage(self, view, albedo):
        held = self.stages.get(id(view))
        if held and held["view"] is view and held["albedo_of"] is albedo:
            return held
        self.forget(view)
        while len(self.stages) >= 4:
            self.forget(next(iter(self.stages.values()))["view"])
        np, size = self.np, (view.w, view.h)
        stack = lambda three, one: np.dstack([three, one]).astype("f4").tobytes()
        texture = lambda data: self.gl.texture(size, 4, data, dtype="f4")
        held = {"view": view, "albedo_of": albedo,
                "in": [texture(stack(view.points, view.kind > 0)), texture(stack(view.normal, view.kind > 0)),
                       texture(stack(view.rays, view.far))], "albedo": texture(stack(albedo, view.kind > 0)),
                "sums": [self.gl.texture(size, 4, dtype="f2"), self.gl.texture(size, 4, dtype="f2")],
                "seen": self.gl.texture(size, 4)}
        held["sum"] = self.gl.framebuffer(held["sums"])
        held["out"] = self.gl.framebuffer([held["seen"]])
        self.stages[id(view)] = held
        return held

    def forget(self, view):
        held = self.stages.pop(id(view), None)
        if held:
            for item in (held["sum"], held["out"], held["albedo"], held["seen"], *held["in"], *held["sums"]):
                item.release()

    def render(self, view, albedo, beams, *, haze=.35, room=.10, exposure=1.0, air=stage_render.AIRS[0], clock=0.0, cover=False):
        np = self.np
        held = self._stage(view, albedo)
        beams = [b for b in beams if b["light"].max() > .0005]
        self.light["haze"], self.light["clock"], self.light["cover"] = float(haze), float(clock), bool(cover)
        self.light["air"], self.light["start"] = stage_render.AIRS.index(air), float(view.start)
        held["sum"].use()
        held["sum"].clear()
        for index, texture in enumerate(held["in"]):
            texture.use(index)
        self.gl.enable(self.one)
        self.gl.blend_func = self.add
        eye = view.eye.astype("f8")
        for first in range(0, len(beams), BATCH):
            part = beams[first:first + BATCH]
            rows = {name: np.zeros((BATCH, 4), "f4") for name in ("origin", "direction", "light", "lens", "near_eye")}
            for i, b in enumerate(part):
                rows["origin"][i, :3], rows["direction"][i, :3], rows["light"][i, :3] = b["origin"], b["direction"], b["light"]
                rows["lens"][i, :3] = math.tan(math.radians(b["angle"] / 2)), stage_render.gain_of(b["angle"]), b["length"]
                rows["near_eye"][i, :3] = eye - b["origin"]
            self.light["count"] = len(part)
            for name, data in rows.items():
                self.light[name].write(data.tobytes())
            self.pass_light.render()
        self.gl.disable(self.one)
        if cover:
            total = np.frombuffer(held["sums"][0].read(), "f2").reshape(view.h, view.w, 4)[..., :3].astype("f4")
            picture = stage_render.coverage(total @ np.array([.2126, .7152, .0722], "f4"))
            picture[view.kind == 0] = 0
            return picture
        held["out"].use()
        for index, texture in enumerate((*held["sums"], held["albedo"])):
            texture.use(index)
        self.finish["room"], self.finish["exposure"] = float(room), float(exposure)
        self.pass_finish.render()
        return np.frombuffer(held["out"].read(components=3, alignment=1), "u1").reshape(view.h, view.w, 3)
