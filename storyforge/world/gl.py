"""The 3D renderer: OpenGL 3.3 through moderngl, without a screen (EGL).

Why moderngl (benchmarked Nov 2026, see README "Why this renderer"):
* Without a GPU (the normal case) Mesa's llvmpipe renders on the CPU (about 7 fps at 1080x1920 on 4 cores);
  shots render in parallel processes, one per core. A GPU is used when there is one.
* Frames come straight back as numpy arrays and go into FFmpeg (no browser, no screenshots).
  Three.js in headless Chrome did ~2 fps here (frame capture alone took ~0.5 s); Blender would need a
  ~350 MB download and its Python module is tied to one Python version.

Look: flat-shaded low poly, sun + sky light, soft shadows (shadow map + PCF), fog into a dark teal
background, a glowing grid floor, bloom on glowing parts, cutaway (clip plane with a darker inside),
x-ray (see-through shells with bright edges), particles and floating labels drawn on top.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# ---------------------------------------------------------------------------
# Math helpers (row-major numpy; transposed when sent to OpenGL)
# ---------------------------------------------------------------------------


def perspective(fov_y: float, aspect: float, near: float, far: float) -> np.ndarray:
    t = 1 / math.tan(math.radians(fov_y) / 2)
    return np.array(
        [
            [t / aspect, 0, 0, 0],
            [0, t, 0, 0],
            [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
            [0, 0, -1, 0],
        ],
        np.float32,
    )


def ortho_box(left: float, right: float, bottom: float, top: float, near: float, far: float) -> np.ndarray:
    m = np.eye(4, dtype=np.float64)
    m[0, 0], m[1, 1], m[2, 2] = 2 / (right - left), 2 / (top - bottom), -2 / (far - near)
    m[0, 3], m[1, 3], m[2, 3] = (
        -(right + left) / (right - left),
        -(top + bottom) / (top - bottom),
        -(far + near) / (far - near),
    )
    return m


def quantize_radius(r: float) -> float:
    """Shadow map sizes come in fixed steps (2^(1/8) apart): while the subject changes slowly the map keeps its size,
    so its texels don't swim over the surfaces."""
    r = max(0.05, float(r))
    return float(2.0 ** (math.ceil(math.log2(r) * 8.0) / 8.0))


def shadow_box(sun, center, radius: float, size: int) -> tuple[np.ndarray, float, float]:
    """The light's view-projection for a shadow map of `size` texels covering a square of half size `radius` around
    `center`, seen from the sun. The square is snapped to whole texels in light space (texel snapping), so the
    same world point always lands on the same texel: no shimmer or crawling stair steps while the camera moves.
    Returns (matrix, texel size in m, depth range in m)."""
    sun = np.asarray(sun, np.float64)
    sun = sun / max(np.linalg.norm(sun), 1e-9)
    up = (0.0, 1.0, 0.0) if abs(sun[1]) < 0.995 else (0.0, 0.0, -1.0)
    view = look_at((0.0, 0.0, 0.0), -sun, up).astype(np.float64)  # rotation only: fixed for a fixed sun
    r = quantize_radius(radius)
    texel = 2.0 * r / size
    c = view @ np.append(np.asarray(center, np.float64), 1.0)
    cx, cy = math.floor(c[0] / texel) * texel, math.floor(c[1] / texel) * texel
    toward_sun = max(60.0, r * 6.0)  # tall things between the sun and the subject still cast
    behind = max(20.0, r * 4.0)
    near, far = -c[2] - toward_sun, -c[2] + behind
    m = ortho_box(cx - r, cx + r, cy - r, cy + r, near, far) @ view
    return m.astype(np.float32), texel, far - near


def look_at(eye, target, up=(0, 1, 0)) -> np.ndarray:
    e, c, u = (np.asarray(x, np.float64) for x in (eye, target, up))
    f = c - e
    f /= max(np.linalg.norm(f), 1e-9)
    if abs(np.dot(f, u)) > 0.999:  # looking straight down: pick another up
        u = np.array([0.0, 0.0, -1.0])
    s = np.cross(f, u)
    s /= max(np.linalg.norm(s), 1e-9)
    uu = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, uu, -f
    m[:3, 3] = -m[:3, :3] @ e
    return m.astype(np.float32)


def hex_rgb(c) -> tuple[float, float, float]:
    if isinstance(c, (list, tuple)):
        return tuple(float(x) for x in c[:3])
    c = str(c).lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return tuple(int(c[i : i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return (0.8, 0.8, 0.8)


# ---------------------------------------------------------------------------
# What to draw in one frame
# ---------------------------------------------------------------------------


@dataclass
class Draw:
    key: str  # mesh key (uploaded once)
    model: np.ndarray  # 4x4
    color: tuple
    emissive: float = 0.0
    opacity: float = 1.0
    clip: tuple | None = None  # plane (nx, ny, nz, d): keep where dot(n, p) <= d
    inner: tuple = (0.12, 0.1, 0.1)  # colour of the inside when cut open
    xray: float = 0.0  # 0..1: how far the shell has turned into a see-through ghost (fades in, never pops)
    shadow: bool = True
    shine: float = 0.0  # 0 = matte, 1 = shiny metal / glass (specular highlight + sky reflection)
    additive: bool = False  # light beams (headlamps, light shafts): added on top, no depth write
    cap: int = 0  # cut open: 1 = a solid → a flat cut face in the inner colour; 2 = an open surface → a rim at the cut
    visible: bool = True  # False = only casts its shadow (just outside the picture: its shadow still falls in it)
    instances: str = ""  # key of an instance buffer (Renderer.upload_instances): one mesh drawn many times (a city)
    windows: tuple | None = None  # building windows: (spacing x/z m, floor height m, lit share 0-1, window colour seed)
    wave: tuple | None = None  # a sloshing liquid: (slope x, slope z, bottom y, 1/height, centre x, centre z)
    soft: bool = False  # smoke, steam, haze: see-through at its edges (a soft cloud, not a faceted ball)


@dataclass
class Label:
    texture_key: str
    image: object  # RGBA numpy (H, W, 4) uint8, only needed the first time
    x: float  # pixels, where the pointer touches (from left)
    y: float  # pixels (from top)
    scale: float = 1.0
    alpha: float = 1.0
    anchor: str = "bottom"  # bottom = the picture sits above (x, y); center


@dataclass
class Frame:
    eye: tuple
    target: tuple
    fov: float = 40.0
    draws: list = field(default_factory=list)
    particles: np.ndarray | None = None  # (N, 8): x y z size r g b emissive
    labels: list = field(default_factory=list)
    focus: tuple = (0.0, 0.0, 0.0)  # centre of the sharp (near) shadow map: the shot's subject, fixed for the shot
    focus_radius: float = 20.0  # half size of the near shadow map (m): fitted to the subject, NOT to the camera
    far_radius: float = 0.0  # half size of the wide shadow map (0 = 4x focus_radius): floors and props further away
    grid_center: tuple = (0.0, 0.0)
    bloom: float = 0.6
    fade: float = 0.0  # 0..1 fade to the background colour (transitions)
    sun: tuple | None = None  # direction TO the sun (default: from the upper left)
    card: object = None  # optional full-frame RGBA overlay (end card)
    lights: list = field(default_factory=list)  # warm point lights [(pos, rgb, radius)], max 4
    style: dict | None = None  # this shot's look (colours, sky, grade): overrides the renderer's style
    dof: float = 0.0  # depth of field (0 = sharp everywhere, 1 = close-up/macro blur outside the subject)
    focus_dist: float = 0.0  # metres from the eye to what is sharp (0 = the target)
    time: float = 0.0  # seconds (film grain, drifting clouds)
    dyn: list = field(
        default_factory=list
    )  # [(world triangles (K*3, 3), rgb, emissive[, shine, normals, layer])]: made
    # this frame (hero cuts: the cut body and its cut face)
    far_center: tuple | None = None  # centre of the wide shadow map: what the shot's camera sees (None = focus)
    cross: tuple | None = None  # (other Frame, weight 0-1): a short crossfade from the other picture (no flash)
    fade_col: tuple | None = None  # colour of `fade` (default: the background; the end card darkens instead)
    night: float = 0.0  # 0 = day, 1 = night: lit windows glow
    inst: dict = field(default_factory=dict)  # instance data made THIS frame {key: (mats (N,4,4), colours (N,3))}
    inst_static: dict = field(default_factory=dict)  # instance data that never changes (sent once per key)


STYLE = {
    "background": "#cfd9e1",
    "horizon": "#f3f6f8",
    "floor": "#e4e9ed",
    "grid": "#000000",
    "sky": "#ffffff",
    "ground_light": "#b9c4cc",
    "sun": "#fff6ea",
    "sky_mode": 0,
    "grade": "bright",
}
# Colour grading per look (Part 6): exposure, saturation, contrast, lift (shadows tint), gain (highlights tint),
# vignette, film grain, SSAO strength, height fog
GRADES = {
    "bright": dict(  # light looks: less exposure and more contrast than before, so whites don't wash into haze
        exposure=1.0,
        sat=1.14,
        contrast=1.16,
        lift=(0.0, 0.0, 0.004),
        gain=(1.0, 0.995, 0.985),
        vignette=0.16,
        grain=0.0,
        ao=0.55,
        hfog=0.0,
        falloff=0.32,
    ),
    "dark": dict(
        exposure=1.08,
        sat=1.05,
        contrast=1.1,
        lift=(0.0, 0.004, 0.008),
        gain=(1.03, 1.0, 0.96),
        vignette=0.45,
        grain=0.0,
        ao=0.6,
        hfog=0.0,
        falloff=0.0,
    ),
    "documentary": dict(
        exposure=1.0,
        sat=0.86,
        contrast=1.14,
        lift=(0.006, 0.012, 0.022),
        gain=(1.06, 1.0, 0.9),
        vignette=0.55,
        grain=0.0,
        ao=0.7,
        hfog=0.35,
        falloff=0.15,
    ),
    "archive": dict(  # the past: faded colour, warm highlights, a soft vignette
        exposure=1.0,
        sat=0.5,
        contrast=1.08,
        lift=(0.03, 0.022, 0.008),
        gain=(1.08, 1.0, 0.84),
        vignette=0.5,
        grain=0.0,
        ao=0.6,
        hfog=0.0,
        falloff=0.15,
    ),
    "underwater": dict(
        exposure=1.05,
        sat=1.0,
        contrast=1.05,
        lift=(0.0, 0.01, 0.02),
        gain=(0.86, 1.0, 1.06),
        vignette=0.35,
        grain=0.0,
        ao=0.5,
        hfog=0.2,
        falloff=0.12,
    ),
    "space": dict(
        exposure=1.05,
        sat=1.05,
        contrast=1.1,
        lift=(0.0, 0.0, 0.01),
        gain=(1.0, 1.0, 1.02),
        vignette=0.4,
        grain=0.0,
        ao=0.5,
        hfog=0.0,
        falloff=0.0,
    ),
    "sunset": dict(
        exposure=1.08,
        sat=1.12,
        contrast=1.06,
        lift=(0.008, 0.004, 0.012),
        gain=(1.06, 0.99, 0.92),
        vignette=0.3,
        grain=0.0,
        ao=0.55,
        hfog=0.12,
        falloff=0.18,
    ),
    "night": dict(
        exposure=1.25,
        sat=1.08,
        contrast=1.08,
        lift=(0.0, 0.006, 0.016),
        gain=(1.0, 0.99, 1.04),
        vignette=0.35,
        grain=0.0,
        ao=0.5,
        hfog=0.1,
        falloff=0.0,
    ),
}

VERT = """#version 330
uniform mat4 u_model; uniform mat4 u_vp;
uniform vec4 u_wave; uniform vec2 u_wave_c;  // a sloshing liquid: (slope x, slope z, bottom y, 1/height), centre x, z
in vec3 in_pos; in vec3 in_nrm;
#ifdef INST
in vec4 i_m0; in vec4 i_m1; in vec4 i_m2; in vec4 i_m3; in vec3 i_col;
flat out vec3 v_icol;
#endif
out vec3 v_world; out vec3 v_n;
void main(){
#ifdef INST
  mat4 M = u_model * mat4(i_m0, i_m1, i_m2, i_m3);  // one mesh, many copies (a city): each copy its own place
  v_icol = i_col;
  v_n = transpose(inverse(mat3(M))) * in_nrm;  // stretched boxes keep true normals
#else
  mat4 M = u_model;
  v_n = mat3(M) * in_nrm;
#endif
  vec3 p = in_pos;
  if (u_wave.w > 0.0) {  // the bottom stays, the surface tilts (the walls only slide up and down: never through)
    float k = clamp((p.y - u_wave.z) * u_wave.w, 0.0, 1.0);
    p.y += (u_wave.x * (p.x - u_wave_c.x) + u_wave.y * (p.z - u_wave_c.y)) * k;
    if (in_nrm.y > 0.5) v_n = mat3(M) * normalize(in_nrm + vec3(-u_wave.x, 0.0, -u_wave.y));
  }
  vec4 w = M * vec4(p, 1.0);
  v_world = w.xyz;
  gl_Position = u_vp * w;
}"""
VERT_INST = VERT.replace("#version 330\n", "#version 330\n#define INST 1\n", 1)

LIT = """
uniform vec3 u_sun_dir; uniform vec3 u_sun_col; uniform vec3 u_sky; uniform vec3 u_ground;
uniform vec3 u_fog; uniform float u_fog_near; uniform float u_fog_far; uniform vec3 u_eye;
uniform vec3 u_bg_top; uniform vec3 u_bg_bottom; uniform vec2 u_res;
uniform int u_nl; uniform vec3 u_lpos[4]; uniform vec3 u_lcol[4]; uniform float u_lrad[4];
uniform sampler2DShadow u_shadow; uniform sampler2DShadow u_shadow_far; uniform mat4 u_light; uniform mat4 u_light_far;
uniform vec4 u_sh_near; uniform vec4 u_sh_far;  // (texel size in m, depth bias in depth units, 1/size, kernel spacing)
uniform int u_taps;
uniform int u_sky_mode; uniform vec3 u_cam_r; uniform vec3 u_cam_u; uniform vec3 u_cam_f; uniform vec2 u_tan;
uniform float u_hfog;
// Stable soft shadows (no noise): a FIXED grid of hardware-filtered (bilinear) taps, no random rotation, so a pixel
// gives the same answer every frame. The receiver is pushed out along its normal by about one kernel width
// (normal offset) and the casters were drawn with a slope-scaled polygon offset: no acne on flat or angled faces.
float pcf(sampler2DShadow tex, vec3 p, vec4 k){
  int n = clamp(u_taps, 2, 4);
  float s = 0.0;
  float h = 0.5 * float(n - 1);
  for (int y = 0; y < 4; y++) {
    if (y >= n) break;
    for (int x = 0; x < 4; x++) {
      if (x >= n) break;
      vec2 o = (vec2(float(x), float(y)) - h) * k.w * k.z;
      s += texture(tex, vec3(p.xy + o, p.z - k.y));
    }
  }
  return s / float(n * n);
}
vec3 light_uv(mat4 m, vec3 wp){ vec4 l = m * vec4(wp, 1.0); return l.xyz / l.w * 0.5 + 0.5; }
float shadow_at(vec3 world, vec3 n){
  float ndl = dot(n, u_sun_dir);
  float facing = smoothstep(-0.22, 0.12, ndl);  // turned away from the sun = in its own shadow: no test (no acne)
  if (facing <= 0.0) return 0.0;
  float slope = 1.0 - clamp(ndl, 0.0, 1.0);
  float kw = float(clamp(u_taps, 2, 4)) * 0.5 + 0.75;  // kernel half width in texels
  vec3 p0 = light_uv(u_light, world + n * u_sh_near.x * kw * (0.6 + 1.4 * slope) + u_sun_dir * u_sh_near.x * 0.5);
  vec2 e0 = abs(p0.xy - 0.5) * 2.0;
  float m0 = max(e0.x, e0.y);
  float near_s = 1.0;
  if (m0 < 1.0 && p0.z < 1.0) near_s = pcf(u_shadow, p0, u_sh_near);
  float s = near_s;
  if (m0 > 0.86) {  // outside the sharp map (or near its border): the wide map
    vec3 p1 = light_uv(u_light_far, world + n * u_sh_far.x * kw * (0.6 + 1.4 * slope) + u_sun_dir * u_sh_far.x * 0.5);
    vec2 e1 = abs(p1.xy - 0.5) * 2.0;
    float m1 = max(e1.x, e1.y);
    float far_s = 1.0;
    if (m1 < 1.0 && p1.z < 1.0) far_s = mix(pcf(u_shadow_far, p1, u_sh_far), 1.0, smoothstep(0.88, 1.0, m1));
    s = mix(near_s, far_s, smoothstep(0.86, 0.97, m0));
  }
  return s * facing;
}
vec3 light(vec3 base, vec3 n, vec3 world, float sh){
  float hemi = 0.5 + 0.5 * n.y;
  vec3 bounce = u_ground * (0.55 + 0.45 * base);  // light bounced off the floor tints the undersides
  vec3 amb = mix(bounce, u_sky, hemi) * 0.5;
  float d = max(dot(n, u_sun_dir), 0.0);
  float wrap = max(dot(n, u_sun_dir) * 0.8 + 0.2, 0.0);  // soft terminator (less harsh than Lambert)
  float ao = mix(0.62, 1.0, smoothstep(0.0, 0.7, world.y));  // contact shadow: bases sit ON the floor
  vec3 col = base * (amb * ao + u_sun_col * mix(d, wrap, 0.35) * (0.15 + 0.85 * sh) * 1.05);
  for (int k = 0; k < 4; k++) {  // warm lamps and lit windows
    if (k >= u_nl) break;
    vec3 L = u_lpos[k] - world; float dl = length(L);
    float att = clamp(1.0 - dl / u_lrad[k], 0.0, 1.0);
    col += base * u_lcol[k] * att * att * (0.35 + 0.65 * max(dot(n, L / max(dl, 1e-3)), 0.0)) * 1.2;
  }
  return col;
}
vec3 view_dir(){  // the direction this pixel looks in (for the sky)
  vec2 uv = gl_FragCoord.xy / u_res * 2.0 - 1.0;
  return normalize(u_cam_f + uv.x * u_tan.x * u_cam_r + uv.y * u_tan.y * u_cam_u);
}
vec3 sky_at(vec3 d){  // a real sky: deep blue up high, pale at the horizon, a warm glow around the sun
  float h = clamp(d.y, -0.2, 1.0);
  vec3 c = mix(u_bg_bottom, u_bg_top, pow(smoothstep(-0.05, 0.75, h), 0.8));
  float sg = max(dot(d, u_sun_dir), 0.0);
  return c + u_sun_col * (pow(sg, 24.0) * 0.35 + pow(sg, 4.0) * 0.06);
}
vec3 bg_at(){  // the background colour behind this pixel (same formula as the background pass, no clouds)
  if (u_sky_mode == 1) return sky_at(view_dir());
  vec2 uv = gl_FragCoord.xy / u_res; vec2 c = uv - 0.5;
  return mix(u_bg_bottom, u_bg_top, smoothstep(0.0, 1.0, uv.y)) * (1.0 - 0.35 * dot(c, c));
}
vec3 fogged(vec3 col, vec3 world){  // far things melt into the background: no hard horizon line
  float dist = length(u_eye - world);
  float t = smoothstep(u_fog_near, u_fog_far, dist);
  float hf = u_hfog * exp(-max(world.y, 0.0) * 0.45) * (1.0 - exp(-dist * 0.035));  // low mist, thicker far away
  return mix(col, bg_at(), clamp(max(t, hf), 0.0, 1.0));
}
"""

FRAG = (
    """#version 330
uniform vec3 u_color; uniform float u_emissive; uniform float u_opacity; uniform vec4 u_clip; uniform int u_clip_on;
uniform vec3 u_inner; uniform float u_xray; uniform float u_shine; uniform int u_additive; uniform int u_soft;
uniform int u_cap; uniform float u_rim; uniform mat4 u_vp;
uniform vec4 u_win; uniform float u_night;
in vec3 v_world; in vec3 v_n; out vec4 f_color;
#ifdef INST
flat in vec3 v_icol;
#endif
"""
    + LIT
    + """
float whash(vec3 p){ return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
// Windows on a building wall, drawn by the shader (no extra triangles): a grid of glass panes in world space, so
// they never swim. Far away (a pane smaller than a few pixels) the grid melts into its average colour: no shimmer.
// At night some panes are lit (warm), chosen per pane by a fixed hash: the same panes are lit in every frame.
vec4 windows(vec3 pw, vec3 n){
  vec3 an = abs(n);
  if (u_win.w <= 0.0 || an.y > 0.5) return vec4(0.0);
  float along = an.x > an.z ? pw.z : pw.x;
  float across = an.x > an.z ? pw.x : pw.z;
  vec2 q = vec2(along / u_win.x, pw.y / u_win.y);
  vec2 cell = floor(q); vec2 f = fract(q);
  vec2 fw = max(fwidth(q), vec2(1e-4));
  float far = smoothstep(0.18, 0.4, max(fw.x, fw.y));
  float shop = 1.0 - step(1.0, q.y);  // ground floor: tall shop windows
  float y0 = mix(0.32, 0.12, shop), y1 = mix(0.86, 0.82, shop);
  float wx = smoothstep(0.2 - fw.x, 0.2 + fw.x, f.x) * (1.0 - smoothstep(0.8 - fw.x, 0.8 + fw.x, f.x));
  float wy = smoothstep(y0 - fw.y, y0 + fw.y, f.y) * (1.0 - smoothstep(y1 - fw.y, y1 + fw.y, f.y));
  float pane = mix(wx * wy, 0.36, far);
  float lit = step(whash(vec3(cell, floor(across * 0.37) + u_win.z * 7.0)), u_win.z);
  lit = mix(lit, u_win.z, far);
  return vec4(pane, lit, far, 1.0);
}
void main(){
  if (u_clip_on == 1 && dot(v_world, u_clip.xyz) > u_clip.w) discard;
  vec3 n = normalize(v_n);
#ifdef INST
  vec3 base = v_icol;
#else
  vec3 base = u_color;
#endif
  vec3 pw = v_world;
  vec4 win = windows(pw, n);
  vec3 glass = mix(vec3(0.17, 0.22, 0.28), vec3(0.05, 0.06, 0.09), u_night);
  base = mix(base, glass, win.x * 0.92);
#ifdef CAP
  gl_FragDepth = gl_FragCoord.z;
  if (!gl_FrontFacing && u_clip_on == 1 && u_cap == 1) {  // a solid seen through the cut: its flat cut face
    vec3 rd = v_world - u_eye;
    float t = (u_clip.w - dot(u_clip.xyz, u_eye)) / dot(u_clip.xyz, rd);
    pw = u_eye + rd * clamp(t, 0.0, 1.0);
    vec4 cp = u_vp * vec4(pw, 1.0);
    gl_FragDepth = cp.z / cp.w * 0.5 + 0.5;
    n = normalize(u_clip.xyz); base = u_inner;
  } else if (!gl_FrontFacing && u_clip_on == 1 && u_cap == 2) {  // an open wall: its inside, a rim at the cut
    n = -n;
    base = (u_clip.w - dot(v_world, u_clip.xyz)) < u_rim ? u_inner : u_color * 0.62;
  } else
#endif
  if (!gl_FrontFacing) { n = -n; if (u_clip_on == 1) base = u_inner; }
  vec3 V = normalize(u_eye - pw);
  float rim = pow(1.0 - max(dot(n, V), 0.0), 3.0);
  float sh = shadow_at(pw, n);
  // on a dark backdrop (macro, space, night) a brighter edge light: a black tyre keeps its outline
  float dark_bg = 1.0 - smoothstep(0.04, 0.3, dot(u_bg_top, vec3(0.3, 0.59, 0.11)));
  vec3 col = light(base * (1.0 - 0.25 * u_shine), n, pw, sh) + rim * (0.2 + 0.55 * dark_bg) * max(u_sky, vec3(0.45 * dark_bg))
             + base * u_emissive * 1.6;
  if (win.w > 0.0) {  // glass catches a little sky by day; lit rooms glow warm at night
    col += win.x * (1.0 - u_night) * u_sky * 0.08 * (0.5 + rim);
    col += win.x * win.y * u_night * vec3(1.0, 0.72, 0.38) * 1.25 * smoothstep(3.0, 9.0, length(u_eye - pw));  // no giant lit pane by the lens
  }
#ifdef CAP
  if (!gl_FrontFacing && u_clip_on == 1 && base == u_inner) col += u_inner * 0.28;  // cut faces read bright
#endif
  if (u_shine > 0.0) {  // metal, paint and glass: a sun highlight on each facet + the sky reflected in it
    vec3 H = normalize(u_sun_dir + V);
    float spec = pow(max(dot(n, H), 0.0), mix(10.0, 60.0, u_shine)) * (0.25 + 0.75 * sh);
    vec3 R = reflect(-V, n);
    col += u_sun_col * spec * u_shine * 0.9 + mix(u_ground, u_sky, 0.5 + 0.5 * R.y) * u_shine * 0.22 * (0.4 + 0.6 * rim);
  }
  float a = u_opacity;
  if (u_opacity < 0.6 && u_shine > 0.5) a = min(1.0, u_opacity + 0.45 * rim);  // glass: clearer face-on, bright edges
  if (u_xray > 0.0) {  // a faint ghost (faded in)
    a = mix(a, 0.06 + 0.22 * rim, u_xray); col = mix(col, mix(col, u_color * 1.2 + 0.1, 0.4), u_xray); }
  if (u_soft == 1) a *= pow(max(dot(n, V), 0.0), 1.6);  // smoke, steam, haze: a soft edge, no hard outline
  if (u_additive == 1) {
    float glow = u_soft == 1 ? pow(max(dot(n, V), 0.0), 1.6) : 0.25 + 0.75 * (1.0 - rim);
    f_color = vec4(u_color * u_emissive * glow * u_opacity, 1.0); return; }
  f_color = vec4(fogged(col, pw), a);
}"""
)
FRAG_CAP = FRAG.replace("#version 330\n", "#version 330\n#define CAP 1\n", 1)
FRAG_INST = FRAG.replace("#version 330\n", "#version 330\n#define INST 1\n", 1)

GRID_FRAG = (
    """#version 330
uniform vec3 u_floor; uniform vec3 u_grid; uniform vec2 u_center; uniform float u_radius;
in vec3 v_world; in vec3 v_n; out vec4 f_color;
"""
    + LIT
    + """
float line(float c, float w){ float d = abs(fract(c - 0.5) - 0.5) / fwidth(c); return 1.0 - min(d / w, 1.0); }
float ghash(vec2 q){ return fract(sin(dot(q, vec2(127.1, 311.7))) * 43758.5453); }
float gnoise(vec2 q){ vec2 i = floor(q), f = fract(q); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(ghash(i), ghash(i + vec2(1, 0)), f.x), mix(ghash(i + vec2(0, 1)), ghash(i + vec2(1, 1)), f.x), f.y); }
void main(){
  vec2 p = v_world.xz;
  float minor = max(line(p.x, 0.9), line(p.y, 0.9));
  float major = max(line(p.x / 5.0, 1.3), line(p.y / 5.0, 1.3));
  float fade = 1.0 - smoothstep(u_radius * 0.35, u_radius, length(p - u_center));
  float sh = shadow_at(v_world, vec3(0.0, 1.0, 0.0));
  float nz = fract(sin(dot(floor(p * 1.7), vec2(127.1, 311.7))) * 43758.5453);
  float nz2 = fract(sin(dot(floor(p * 0.35), vec2(269.5, 183.3))) * 43758.5453);
  vec3 col = u_floor * (0.97 + 0.03 * nz + 0.04 * nz2 - 0.02) * (0.58 + 0.42 * sh);
  // grass, sand or soil is never one flat colour: soft lighter and darker patches (a grey studio floor stays plain)
  float sat = max(max(u_floor.r, u_floor.g), u_floor.b) - min(min(u_floor.r, u_floor.g), u_floor.b);
  float pv = 0.6 * gnoise(p * 0.11) + 0.4 * gnoise(p * 0.47 + 17.0) - 0.5;
  col *= 1.0 + 0.22 * smoothstep(0.08, 0.25, sat) * pv * vec3(1.0, 1.0, 0.8);
  col += u_grid * (minor * 0.06 + major * 0.24) * fade;  // faint: the places are the stars
  // seen at a grazing angle the floor melts into the backdrop: a lens a few cm up (a real-size eye) sees its
  // horizon a few metres away, long before the fog, and it was a hard line across the picture
  float graze = 1.0 - smoothstep(0.0, 0.12, abs(normalize(u_eye - v_world).y));
  f_color = vec4(mix(fogged(col, v_world), bg_at(), graze), 1.0);
}"""
)

SHADOW_VERT = """#version 330
uniform mat4 u_model; uniform mat4 u_light; in vec3 in_pos; out vec3 v_world;
#ifdef INST
in vec4 i_m0; in vec4 i_m1; in vec4 i_m2; in vec4 i_m3;
#endif
void main(){
#ifdef INST
  vec4 w = u_model * mat4(i_m0, i_m1, i_m2, i_m3) * vec4(in_pos, 1.0);
#else
  vec4 w = u_model * vec4(in_pos, 1.0);
#endif
  v_world = w.xyz; gl_Position = u_light * w; }"""
SHADOW_VERT_INST = SHADOW_VERT.replace("#version 330\n", "#version 330\n#define INST 1\n", 1)
SHADOW_FRAG = """#version 330
uniform vec4 u_clip; uniform int u_clip_on; in vec3 v_world;
void main(){ if (u_clip_on == 1 && dot(v_world, u_clip.xyz) > u_clip.w) discard; }"""  # a cut-open part casts the shadow of what is left

PART_VERT = """#version 330
uniform mat4 u_vp;
in vec3 in_pos; in vec3 in_nrm; in vec3 in_col; in float in_emi;
out vec3 v_world; out vec3 v_n; out vec3 v_col; out float v_emi;
void main(){ v_world = in_pos; v_n = in_nrm; v_col = in_col; v_emi = in_emi;
  gl_Position = u_vp * vec4(in_pos, 1.0); }"""
PART_FRAG = (
    """#version 330
in vec3 v_world; in vec3 v_n; in vec3 v_col; in float v_emi; out vec4 f_color;
"""
    + LIT
    + """
void main(){ vec3 n = normalize(v_n); if (!gl_FrontFacing) n = -n;
  vec3 col = light(v_col, n, v_world, shadow_at(v_world, n)) + v_col * v_emi * 1.8;
  f_color = vec4(fogged(col, v_world), 1.0); }"""
)

QUAD_VERT = """#version 330
in vec2 in_pos; out vec2 v_uv;
void main(){ v_uv = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }"""
BG_FRAG = """#version 330
uniform vec3 u_top; uniform vec3 u_bottom; uniform float u_time; in vec2 v_uv; out vec4 f_color;
uniform vec3 u_bg_top; uniform vec3 u_bg_bottom; uniform vec2 u_res; uniform int u_sky_mode;
uniform vec3 u_cam_r; uniform vec3 u_cam_u; uniform vec3 u_cam_f; uniform vec2 u_tan; uniform vec3 u_sun_dir;
uniform vec3 u_sun_col;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
float fbm(vec2 p){ float v = 0.0, a = 0.5; for (int k = 0; k < 4; k++) { v += a * noise(p); p *= 2.03; a *= 0.5; }
  return v; }
void main(){
  if (u_sky_mode == 1) {
    vec2 uv = v_uv * 2.0 - 1.0;
    vec3 d = normalize(u_cam_f + uv.x * u_tan.x * u_cam_r + uv.y * u_tan.y * u_cam_u);
    float h = clamp(d.y, -0.2, 1.0);
    vec3 col = mix(u_bg_bottom, u_bg_top, pow(smoothstep(-0.05, 0.75, h), 0.8));
    float sg = max(dot(d, u_sun_dir), 0.0);
    col += u_sun_col * (pow(sg, 24.0) * 0.35 + pow(sg, 4.0) * 0.06);
    if (d.y > 0.01) {  // soft white clouds on a high plane, drifting slowly
      vec2 q = d.xz / (d.y + 0.08) * 0.9 + vec2(u_time * 0.012, u_time * 0.004);
      float c = smoothstep(0.52, 0.8, fbm(q * 1.3)) * smoothstep(0.01, 0.12, d.y);
      vec3 cloud = mix(vec3(0.82, 0.86, 0.92), vec3(1.0, 0.99, 0.97), smoothstep(0.5, 0.9, fbm(q * 1.3 + 0.3)));
      cloud *= mix(0.5, 1.0, smoothstep(0.15, 0.45, dot(u_bg_top, vec3(0.3, 0.59, 0.11))));  // storm clouds are grey
      col = mix(col, cloud * 1.08, c * 0.9);
    }
    f_color = vec4(col, 1.0); return;
  }
  float t = smoothstep(0.0, 1.0, v_uv.y); vec2 c = v_uv - 0.5;
  vec3 col = mix(u_bottom, u_top, t) * (1.0 - 0.35 * dot(c, c)); f_color = vec4(col, 1.0); }"""
BRIGHT_FRAG = """#version 330
uniform sampler2D u_tex; in vec2 v_uv; out vec4 f_color;
void main(){ vec3 c = texture(u_tex, v_uv).rgb; float l = max(max(c.r, c.g), c.b);
  f_color = vec4(c * smoothstep(0.75, 1.4, l), 1.0); }"""
BLUR_FRAG = """#version 330
uniform sampler2D u_tex; uniform vec2 u_dir; in vec2 v_uv; out vec4 f_color;
void main(){ vec3 s = texture(u_tex, v_uv).rgb * 0.227;
  s += (texture(u_tex, v_uv + u_dir * 1.38).rgb + texture(u_tex, v_uv - u_dir * 1.38).rgb) * 0.316;
  s += (texture(u_tex, v_uv + u_dir * 3.23).rgb + texture(u_tex, v_uv - u_dir * 3.23).rgb) * 0.070;
  f_color = vec4(s, 1.0); }"""
SSAO_FRAG = """#version 330
uniform sampler2D u_depth; uniform vec2 u_px; uniform float u_near; uniform float u_far; uniform float u_proj;
uniform float u_radius; in vec2 v_uv; out vec4 f_color;
float lin(float d){ float z = d * 2.0 - 1.0; return 2.0 * u_near * u_far / (u_far + u_near - z * (u_far - u_near)); }
void main(){  // depth-only ambient occlusion: creases and contact shadows (works on low poly flat faces)
  float d = texture(u_depth, v_uv).r;
  if (d >= 0.99999) { f_color = vec4(1.0); return; }
  float z0 = lin(d); float w0 = 1.0 / z0;
  float wx1 = 1.0 / lin(texture(u_depth, v_uv + vec2(u_px.x, 0.0)).r) - w0;
  float wx2 = w0 - 1.0 / lin(texture(u_depth, v_uv - vec2(u_px.x, 0.0)).r);
  float wy1 = 1.0 / lin(texture(u_depth, v_uv + vec2(0.0, u_px.y)).r) - w0;
  float wy2 = w0 - 1.0 / lin(texture(u_depth, v_uv - vec2(0.0, u_px.y)).r);
  float gx = abs(wx1) < abs(wx2) ? wx1 : wx2; float gy = abs(wy1) < abs(wy2) ? wy1 : wy2;
  float rpx = clamp(u_radius * u_proj / z0, 3.0, 48.0);
  // a FIXED 4x4 pattern of start angles (not random, not changing per frame): the 4x4 blur after this pass
  // averages exactly one copy of the pattern, so no grain is left and nothing crawls when the camera moves
  ivec2 q = ivec2(mod(gl_FragCoord.xy, 4.0));
  int b = (q.x & 1) * 8 + (q.y & 1) * 4 + ((q.x >> 1) & 1) * 2 + ((q.y >> 1) & 1);
  b = b ^ ((q.y & 1) * 12);
  float a0 = (float(b) + 0.5) / 16.0 * 6.2831;
  float j = fract(float(b) * 0.618034);
  float occ = 0.0;
  for (int k = 0; k < 10; k++) {
    float r = rpx * (float(k) + 0.25 + 0.5 * j) / 10.0; float a = a0 + float(k) * 2.39996;
    vec2 o = vec2(cos(a), sin(a)) * r;
    float ws = 1.0 / lin(texture(u_depth, v_uv + o * u_px).r);
    float we = w0 + gx * o.x + gy * o.y;  // where the surface would be if it were flat here
    float closer = (ws - we) / max(we, 1e-6);
    float dz = 1.0 / we - 1.0 / ws;  // metres in front of the expected surface
    occ += smoothstep(0.015, 0.06, closer) * (1.0 - smoothstep(u_radius * 0.6, u_radius * 1.6, dz));
  }
  f_color = vec4(vec3(1.0 - occ / 10.0), 1.0); }"""
AO_BLUR_FRAG = """#version 330
uniform sampler2D u_tex; uniform sampler2D u_depth; uniform vec2 u_px; uniform float u_near; uniform float u_far;
in vec2 v_uv; out vec4 f_color;
float lin(float d){ float z = d * 2.0 - 1.0; return 2.0 * u_near * u_far / (u_far + u_near - z * (u_far - u_near)); }
void main(){  // 4x4 average (one whole copy of the SSAO pattern), but only over the same surface (depth aware)
  float z0 = lin(texture(u_depth, v_uv).r);
  float s = 0.0, w = 0.0;
  for (int y = -2; y < 2; y++) {
    for (int x = -2; x < 2; x++) {
      vec2 uv = v_uv + vec2(float(x), float(y)) * u_px;  // texel centres: exactly 4x4 AO pixels
      float z = lin(texture(u_depth, uv).r);
      float k = 1.0 / (1.0 + abs(z - z0) / max(z0 * 0.03, 1e-4));
      s += texture(u_tex, uv).r * k; w += k;
    }
  }
  f_color = vec4(vec3(s / max(w, 1e-4)), 1.0); }"""
FINAL_FRAG = """#version 330
uniform sampler2D u_scene; uniform sampler2D u_bloom; uniform sampler2D u_ao; uniform sampler2D u_blur;
uniform sampler2D u_depth; uniform float u_bloom_k; uniform vec3 u_fade_col;
uniform float u_fade; uniform float u_exposure; uniform float u_sat; uniform float u_contrast;
uniform vec3 u_lift; uniform vec3 u_gain; uniform float u_vignette; uniform float u_grain; uniform float u_time;
uniform float u_ao_k; uniform float u_dof; uniform float u_focus; uniform float u_near; uniform float u_far;
uniform float u_falloff;
in vec2 v_uv; out vec4 f_color;
float lin(float d){ float z = d * 2.0 - 1.0; return 2.0 * u_near * u_far / (u_far + u_near - z * (u_far - u_near)); }
vec3 aces(vec3 x){ return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
void main(){
  vec3 c = texture(u_scene, v_uv).rgb;
  if (u_dof > 0.0) {  // depth of field: sharp at the subject, soft before and behind it
    float z = lin(texture(u_depth, v_uv).r);
    float coc = clamp(abs(z - u_focus) / max(u_focus * 1.1, 0.05), 0.0, 1.0) * u_dof;
    c = mix(c, texture(u_blur, v_uv).rgb, smoothstep(0.08, 0.9, coc));
  }
  float ao = texture(u_ao, v_uv).r;
  c *= mix(1.0, ao, u_ao_k);
  if (u_falloff > 0.0) {  // the subject is lit, the room behind it falls off: it stands out (sky: half as much)
    float dz = texture(u_depth, v_uv).r;
    float k = dz > 0.99999 ? 0.5 : smoothstep(u_focus * 1.3, u_focus * 3.2, lin(dz));
    c *= 1.0 - u_falloff * k;
  }
  c += texture(u_bloom, v_uv).rgb * u_bloom_k;
  c *= u_exposure;  // filmic: highlights roll off, never blown out; very bright colours keep their hue (lava
  float mx = max(max(c.r, c.g), c.b);  // stays orange, a heating wire red: the curve per channel washed them white)
  c = mix(aces(c), c * (aces(vec3(mx)).r / max(mx, 1e-4)), 0.6 * smoothstep(0.6, 1.6, mx));
  float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
  c = mix(vec3(l), c, u_sat);
  c = clamp((c - 0.5) * u_contrast + 0.5, 0.0, 1.0);
  c = c * u_gain + u_lift * (1.0 - c);                        // warm highlights, cool shadows (per look)
  vec2 d = v_uv - 0.5; c *= 1.0 - u_vignette * dot(d, d) * 1.6;
  float g = fract(sin(dot(v_uv * 1000.0 + u_time * 37.0, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
  c += g * u_grain;
  c = mix(c, u_fade_col, u_fade);
  f_color = vec4(clamp(c, 0.0, 1.0), 1.0); }"""
LABEL_VERT = """#version 330
uniform vec4 u_rect; in vec2 in_pos; out vec2 v_uv;
void main(){ v_uv = vec2(in_pos.x * 0.5 + 0.5, 0.5 - in_pos.y * 0.5);
  vec2 p = u_rect.xy + (in_pos * 0.5 + 0.5) * u_rect.zw; gl_Position = vec4(p, 0.0, 1.0); }"""
LABEL_FRAG = """#version 330
uniform sampler2D u_tex; uniform float u_alpha; in vec2 v_uv; out vec4 f_color;
void main(){ vec4 c = texture(u_tex, v_uv); f_color = vec4(c.rgb, c.a * u_alpha); }"""


class RendererError(RuntimeError):
    pass


PAD = {"1f": "1x4", "2f": "2x4", "3f": "3x4", "4f": "4x4"}


def attrs_of(prog, layout: list[tuple[str, str]]) -> tuple[str, list[str]]:
    """The vertex format for a program, keeping ONLY the attributes it really has.

    GPU drivers (NVIDIA) remove inputs a shader never uses, e.g. the grid floor never reads the normal,
    so asking for "in_nrm" raised KeyError on a T4. Missing attributes become padding bytes in the same buffer."""
    fmt, names = [], []
    for f, name in layout:
        if name in prog:
            fmt.append(f)
            names.append(name)
        else:
            fmt.append(PAD[f])
    return " ".join(fmt), names


def set_uniform(prog, name: str, value) -> None:
    """Set a uniform if the driver kept it (unused uniforms are removed too)."""
    if name in prog:
        prog[name].value = value


def write_uniform(prog, name: str, data: bytes) -> None:
    if name in prog:
        prog[name].write(data)


def create_context():
    """A headless OpenGL context: the NVIDIA GPU if there is one, else Mesa (CPU)."""
    import moderngl  # noqa: PLC0415

    errors = []
    for kw in ({"backend": "egl"}, {}):
        try:
            return moderngl.create_standalone_context(require=330, **kw)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{kw or 'default'}: {exc}")
    raise RendererError("OpenGL is not available (" + "; ".join(errors)[:300] + ")")


class Renderer:
    def __init__(
        self,
        size: tuple[int, int],
        msaa: int = 4,
        shadow_size: int = 2048,
        ctx=None,
        style: dict | None = None,
        effects: bool = True,
        shadow_taps: int = 4,
    ):
        import moderngl  # noqa: PLC0415

        self.mgl = moderngl
        self.W, self.H = size
        self.ctx = ctx or create_context()
        self.info = self.ctx.info.get("GL_RENDERER", "?")
        self.style = {**STYLE, **(style or {})}
        ctx = self.ctx
        self.prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
        self.cap_prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG_CAP)  # cut faces (writes depth)
        self.grid_prog = ctx.program(vertex_shader=VERT, fragment_shader=GRID_FRAG)
        self.shadow_prog = ctx.program(vertex_shader=SHADOW_VERT, fragment_shader=SHADOW_FRAG)
        self.prog_i = ctx.program(vertex_shader=VERT_INST, fragment_shader=FRAG_INST)  # instanced (city, props)
        self.shadow_prog_i = ctx.program(vertex_shader=SHADOW_VERT_INST, fragment_shader=SHADOW_FRAG)
        self.instances: dict = {}  # key -> (buffer, count)
        self._inst_vaos: dict = {}
        self.part_prog = ctx.program(vertex_shader=PART_VERT, fragment_shader=PART_FRAG)
        self.bg_prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=BG_FRAG)
        self.bright_prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=BRIGHT_FRAG)
        self.blur_prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=BLUR_FRAG)
        self.final_prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=FINAL_FRAG)
        self.ssao_prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=SSAO_FRAG)
        self.effects = effects  # SSAO + depth of field (off = the fastest look, e.g. tiny test frames)
        self.shadow_taps = int(shadow_taps)  # soft shadows: an N x N grid of filtered taps (4 on a GPU, 3 on the CPU)
        self.label_prog = ctx.program(vertex_shader=LABEL_VERT, fragment_shader=LABEL_FRAG)
        quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1], np.float32).tobytes())
        self.ao_blur_prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=AO_BLUR_FRAG)
        self.quads = {
            name: self.vertex_array(p, quad, [("2f", "in_pos")])
            for name, p in (
                ("bg", self.bg_prog),
                ("bright", self.bright_prog),
                ("blur", self.blur_prog),
                ("final", self.final_prog),
                ("label", self.label_prog),
                ("ssao", self.ssao_prog),
                ("ao_blur", self.ao_blur_prog),
            )
        }
        self.meshes: dict = {}
        self.textures: dict = {}
        self.shadow_size = shadow_size  # the sharp map around the subject; the wide map is half that size
        self.far_size = max(512, shadow_size // 2)
        self.shadow_tex, self.shadow_fbo = self._shadow_map(shadow_size)
        self.shadow_far_tex, self.shadow_far_fbo = self._shadow_map(self.far_size)
        samples = msaa if msaa and msaa > 1 else 0
        self.ms_fbo = ctx.framebuffer(
            color_attachments=[ctx.renderbuffer((self.W, self.H), 4, samples=samples, dtype="f2")],
            depth_attachment=ctx.depth_renderbuffer((self.W, self.H), samples=samples),
        )
        self.scene_tex = ctx.texture((self.W, self.H), 4, dtype="f2")
        self.scene_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.depth_tex = ctx.depth_texture((self.W, self.H))  # resolved depth: SSAO + depth of field
        self.depth_tex.repeat_x = self.depth_tex.repeat_y = False
        self.scene_fbo = ctx.framebuffer(color_attachments=[self.scene_tex], depth_attachment=self.depth_tex)
        hw, hh = max(8, self.W // 2), max(8, self.H // 2)
        self.ao_a = ctx.texture((hw, hh), 4, dtype="f1")
        self.ao_b = ctx.texture((hw, hh), 4, dtype="f1")
        self.dof_a = ctx.texture((hw, hh), 4, dtype="f2")
        self.dof_b = ctx.texture((hw, hh), 4, dtype="f2")
        for t in (self.ao_a, self.ao_b, self.dof_a, self.dof_b):
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
        self.ao_fa, self.ao_fb = ctx.framebuffer([self.ao_a]), ctx.framebuffer([self.ao_b])
        self.dof_fa, self.dof_fb = ctx.framebuffer([self.dof_a]), ctx.framebuffer([self.dof_b])
        self.ao_fa.clear(1, 1, 1, 1)
        bw, bh = max(8, self.W // 4), max(8, self.H // 4)
        self.bloom_a = ctx.texture((bw, bh), 4, dtype="f2")
        self.bloom_b = ctx.texture((bw, bh), 4, dtype="f2")
        for t in (self.bloom_a, self.bloom_b):
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
        self.bloom_fa = ctx.framebuffer(color_attachments=[self.bloom_a])
        self.bloom_fb = ctx.framebuffer(color_attachments=[self.bloom_b])
        self.out_fbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((self.W, self.H), 3)])
        from .mesh import sphere  # noqa: PLC0415

        self.upload("__puff", sphere(1.0, 2), smooth=True)  # smoke and steam puffs, heat haze
        self.upload("__bubble", sphere(1.0, 2), smooth=True)  # bubbles: see-through, shiny
        from .mesh import lathe  # noqa: PLC0415

        comet = [(0.0, 0.0), (0.12, 0.05), (0.4, 0.45), (0.82, 0.82), (1.0, 0.93), (0.72, 1.0), (0.0, 1.04)]
        self.upload("__streak", lathe(comet, 8))  # air, water, sparks: a comet from its thin tail (y 0) to its head
        from .mesh import arrow2d, xf  # noqa: PLC0415

        self.upload("__arrow", xf(arrow2d(1.0, 0.32, 0.42, 0.12), (0, -0.06, 0), (90, 0, 0)))  # flow arrows (+x)
        floor = np.array([[-1, 0, -1], [1, 0, 1], [1, 0, -1], [-1, 0, -1], [-1, 0, 1], [1, 0, 1]], np.float32) * 400
        fn = np.tile([0, 1, 0], (6, 1)).astype(np.float32)
        self._floor = self._vao(self.grid_prog, floor, fn)
        self._part_vbo = None

    def _shadow_map(self, size: int):
        tex = self.ctx.depth_texture((size, size))
        tex.compare_func = "<="
        tex.filter = (self.mgl.LINEAR, self.mgl.LINEAR)  # hardware 2x2 filtering of the depth test: smooth edges
        tex.repeat_x = tex.repeat_y = False
        return tex, self.ctx.framebuffer(depth_attachment=tex)

    def _shadow_pass(self, fbo, size: int, light_vp, draws) -> None:
        ctx, mgl = self.ctx, self.mgl
        fbo.use()
        ctx.viewport = (0, 0, size, size)
        fbo.clear(depth=1.0)
        ctx.enable(mgl.DEPTH_TEST)
        ctx.disable(mgl.CULL_FACE)
        ctx.polygon_offset = (2.0, 4.0)  # slope-scaled depth bias on the casters (steep faces get more)
        for sp in (self.shadow_prog, self.shadow_prog_i):
            write_uniform(sp, "u_light", light_vp.T.tobytes())
        for d in draws:
            sp = self.shadow_prog_i if d.instances else self.shadow_prog
            write_uniform(sp, "u_model", d.model.T.tobytes())
            set_uniform(sp, "u_clip_on", 1 if d.clip is not None else 0)
            if d.clip is not None:
                set_uniform(sp, "u_clip", tuple(float(x) for x in d.clip))
            if d.instances:
                vao, n = self._inst_vao(sp, d.key, d.instances, False)
                if vao is not None and n:
                    vao.render(instances=n)
            else:
                self.meshes[d.key][1].render()
        ctx.polygon_offset = (0.0, 0.0)

    def shadow_setup(self, fr: Frame) -> dict:
        """Both shadow maps for a frame: (matrix, texel size, depth range) each, fitted around the shot's subject."""
        sun = self._sun(fr)
        r0 = max(0.08, float(fr.focus_radius))
        r1 = max(r0 * 4.0, float(fr.far_radius or 0.0))
        near = shadow_box(sun, fr.focus, r0, self.shadow_size)
        # the wide map covers what the shot's camera sees (fixed per shot, so it never swims), not only the subject
        far = shadow_box(sun, fr.far_center if fr.far_center is not None else fr.focus, r1, self.far_size)
        return {"near": near, "far": far}

    # ------------------------------------------------------------------ geometry
    def vertex_array(self, prog, vbo, layout: list[tuple[str, str]]):
        """A vertex array that binds only the attributes `prog` has (see attrs_of)."""
        fmt, names = attrs_of(prog, layout)
        if not names:
            raise RendererError("a shader has none of its inputs (" + ", ".join(n for _, n in layout) + ")")
        return self.ctx.vertex_array(prog, [(vbo, fmt, *names)])

    def _vao(self, prog, pos, nrm):
        data = np.hstack([pos, nrm]).astype(np.float32)
        vbo = self.ctx.buffer(data.tobytes())
        return self.vertex_array(prog, vbo, [("3f", "in_pos"), ("3f", "in_nrm")]), vbo

    def upload(self, key: str, geo, smooth: bool = False) -> None:
        """Send a mesh to the GPU once (smooth: a round blob's normals point out from its centre, no facets)."""
        if key in self.meshes or geo.tris == 0:
            return
        pos = geo.pos.astype(np.float32)
        nrm = pos / np.maximum(np.linalg.norm(pos, axis=1, keepdims=True), 1e-6) if smooth else geo.normals()
        vao, vbo = self._vao(self.prog, pos, nrm)
        cvao = self.vertex_array(self.cap_prog, vbo, [("3f", "in_pos"), ("3f", "in_nrm")])
        svbo = self.ctx.buffer(pos.tobytes())
        svao = self.vertex_array(self.shadow_prog, svbo, [("3f", "in_pos")])
        self.meshes[key] = (vao, svao, (vbo, svbo), cvao)

    def upload_instances(self, key: str, mats, colors) -> None:
        """Many copies of one mesh: (N, 4, 4) world matrices + (N, 3) colours, sent once (a city's buildings)."""
        if key in self.instances:
            return
        mats = np.asarray(mats, np.float32).reshape(-1, 4, 4)
        cols = np.asarray(colors, np.float32).reshape(-1, 3)
        if not len(mats):
            return
        data = np.hstack([mats.transpose(0, 2, 1).reshape(-1, 16), cols]).astype(np.float32)  # columns, then colour
        self.instances[key] = (self.ctx.buffer(data.tobytes()), len(mats))

    def drop_instances(self, prefix: str) -> None:
        """Forget every instance buffer whose key starts with prefix (a new world with its own city)."""
        for key in [k for k in self.instances if k.startswith(prefix)]:
            for k in [k for k in self._inst_vaos if k[2] == key]:
                self._inst_vaos.pop(k)[0].release()
            self.instances.pop(key)[0].release()
            getattr(self, "_inst_cap", {}).pop(key, None)

    def set_instances(self, key: str, mats, colors) -> None:
        """Instance data that changes every frame (moving cars, people, buildings sinking out of the way): written
        into the same buffer (grown when needed), so the vertex arrays stay valid."""
        mats = np.asarray(mats, np.float32).reshape(-1, 4, 4)
        cols = np.asarray(colors, np.float32).reshape(-1, 3)
        data = (
            np.hstack([mats.transpose(0, 2, 1).reshape(-1, 16), cols]).astype(np.float32)
            if len(mats)
            else np.zeros((0, 19), np.float32)
        )
        old = self.instances.get(key)
        cap = getattr(self, "_inst_cap", {})
        self._inst_cap = cap
        if old is not None and cap.get(key, 0) >= len(data) and len(data):
            old[0].write(data.tobytes())
            self.instances[key] = (old[0], len(data))
            return
        if old is not None:
            for k in [k for k in self._inst_vaos if k[2] == key]:
                self._inst_vaos.pop(k)[0].release()
            old[0].release()
        n_cap = max(16, int(len(data) * 1.5))
        buf = self.ctx.buffer(reserve=n_cap * 19 * 4)
        if len(data):
            buf.write(data.tobytes())
        self.instances[key] = (buf, len(data))
        cap[key] = n_cap

    def _inst_vao(self, prog, mesh_key: str, inst_key: str, normals: bool = True):
        """A vertex array that reads the mesh per vertex and the matrix + colour per copy."""
        k = (id(prog), mesh_key, inst_key)
        if mesh_key not in self.meshes or inst_key not in self.instances:
            return None, 0
        n_now = self.instances[inst_key][1]
        if k in self._inst_vaos:
            return self._inst_vaos[k][0], n_now
        vbo, svbo = self.meshes[mesh_key][2]
        ibuf, n = self.instances[inst_key]
        layout = [("3f", "in_pos"), ("3f", "in_nrm")] if normals else [("3f", "in_pos")]
        fmt, names = attrs_of(prog, layout)
        ifmt, inames = attrs_of(prog, [("4f", "i_m0"), ("4f", "i_m1"), ("4f", "i_m2"), ("4f", "i_m3"), ("3f", "i_col")])
        vao = self.ctx.vertex_array(prog, [(vbo if normals else svbo, fmt, *names), (ibuf, ifmt + "/i", *inames)])
        self._inst_vaos[k] = (vao, n)
        return vao, n

    def texture(self, key: str, rgba: np.ndarray):
        if key not in self.textures:
            if len(self.textures) > 400:  # keep memory small (count-up numbers make many)
                for k in list(self.textures)[:200]:
                    self.textures.pop(k).release()
            img = np.ascontiguousarray(rgba)
            t = self.ctx.texture((img.shape[1], img.shape[0]), 4, img.tobytes())
            t.filter = (self.mgl.LINEAR, self.mgl.LINEAR)
            self.textures[key] = t
        return self.textures[key]

    # ------------------------------------------------------------------ one frame
    @staticmethod
    def _sun(fr: Frame) -> np.ndarray:
        sun = np.array(fr.sun if fr.sun is not None else (-0.45, 0.8, 0.4), np.float64)
        return sun / np.linalg.norm(sun)

    def _common(self, prog, fr: Frame, vp, sh: dict):
        st = getattr(self, "_st", None) or self.style
        sun = self._sun(fr)
        for name, val in (
            ("u_vp", vp.T.tobytes()),
            ("u_light", sh["near"][0].T.tobytes()),
            ("u_light_far", sh["far"][0].T.tobytes()),
        ):
            if name in prog:
                prog[name].write(val)
        spacing = 1.0 if self.shadow_taps >= 4 else 1.25  # texels between taps (bilinear taps: no gaps)
        for name, (_m, texel, depth), size in (
            ("u_sh_near", sh["near"], self.shadow_size),
            ("u_sh_far", sh["far"], self.far_size),
        ):
            # (texel in m, depth bias in depth units = 0.35 texel, 1/size, tap spacing)
            set_uniform(prog, name, (float(texel), float(texel * 0.35 / depth), 1.0 / size, spacing))
        vals = {
            "u_sun_dir": tuple(sun),
            "u_sun_col": hex_rgb(st["sun"]),
            "u_sky": hex_rgb(st["sky"]),
            "u_ground": hex_rgb(st["ground_light"]),
            "u_fog": hex_rgb(st["horizon"]),
            "u_eye": tuple(fr.eye),
            "u_bg_top": hex_rgb(st["background"]),
            "u_bg_bottom": hex_rgb(st["horizon"]),
            "u_res": (float(self.W), float(self.H)),
            "u_nl": len(fr.lights[:4]),
            "u_sky_mode": int(st.get("sky_mode", 0) or 0),
            "u_taps": self.shadow_taps,
            "u_hfog": float(GRADES.get(st.get("grade"), GRADES["bright"])["hfog"] * st.get("hfog_k", 1.0)),
        }
        vals.update(self._basis(fr))
        dist = float(np.linalg.norm(np.asarray(fr.eye) - np.asarray(fr.target)))
        fog = float(st.get("fog", 1.0))  # < 1 = thicker air (under water, inside the body)
        vals["u_fog_near"] = max(20.0, dist * 1.6) * fog
        vals["u_fog_far"] = max(60.0, dist * 4.5) * fog
        for k, v in vals.items():
            if k in prog:
                prog[k].value = v
        lights = list(fr.lights[:4]) + [((0.0, -99.0, 0.0), (0.0, 0.0, 0.0), 1.0)] * (4 - len(fr.lights[:4]))
        for name, idx in (("u_lpos", 0), ("u_lcol", 1)):
            if name in prog:
                prog[name].value = [tuple(float(x) for x in li[idx]) for li in lights]
        if "u_lrad" in prog:
            prog["u_lrad"].value = [float(li[2]) for li in lights]
        set_uniform(prog, "u_shadow", 0)
        set_uniform(prog, "u_shadow_far", 5)

    def _basis(self, fr: Frame) -> dict:
        """Camera right/up/forward + tan(fov/2): the sky shader turns pixels into view directions."""
        f = np.asarray(fr.target, np.float64) - np.asarray(fr.eye, np.float64)
        f /= max(np.linalg.norm(f), 1e-9)
        up = np.array([0.0, 1.0, 0.0]) if abs(f[1]) < 0.999 else np.array([0.0, 0.0, -1.0])
        r = np.cross(f, up)
        r /= max(np.linalg.norm(r), 1e-9)
        u = np.cross(r, f)
        ty = math.tan(math.radians(fr.fov) / 2)
        return {"u_cam_r": tuple(r), "u_cam_u": tuple(u), "u_cam_f": tuple(f), "u_tan": (ty * self.W / self.H, ty)}

    def render(self, fr: Frame) -> np.ndarray:
        """One picture. A frame with `cross` = (other frame, w) is a short crossfade: both pictures are drawn and
        mixed (transitions never dip to a colour, so there is no white or dark flash between shots)."""
        if fr.cross is not None:
            other, w = fr.cross
            a = self._render(fr)
            w = float(min(1.0, max(0.0, w)))
            if w <= 0.001:
                return a
            b = self._render(other)
            return (a.astype(np.float32) * (1.0 - w) + b.astype(np.float32) * w + 0.5).astype(np.uint8)
        return self._render(fr)

    def _render(self, fr: Frame) -> np.ndarray:
        ctx, mgl = self.ctx, self.mgl
        for key, (mats, cols) in fr.inst_static.items():
            self.upload_instances(key, mats, cols)
        for key, (mats, cols) in fr.inst.items():
            self.set_instances(key, mats, cols)
        st = {**self.style, **(fr.style or {})}
        self._st = st
        aspect = self.W / self.H
        dist = float(np.linalg.norm(np.asarray(fr.eye) - np.asarray(fr.target)))
        near = max(0.02, dist * 0.02)
        far = max(300.0, dist * 30)
        vp = perspective(fr.fov, aspect, near, far) @ look_at(fr.eye, fr.target)
        sun = self._sun(fr)
        sh = self.shadow_setup(fr)

        # 1) shadows: a sharp map around the subject + a wide map for the rest (both fixed for the shot)
        casters = [d for d in fr.draws if d.shadow and d.key in self.meshes and not d.additive]
        self._shadow_pass(self.shadow_fbo, self.shadow_size, sh["near"][0], casters)
        self._shadow_pass(self.shadow_far_fbo, self.far_size, sh["far"][0], casters)

        # 2) the scene (HDR, multisampled)
        self.ms_fbo.use()
        ctx.viewport = (0, 0, self.W, self.H)
        self.ms_fbo.clear(0, 0, 0, 1, depth=1.0)
        ctx.disable(mgl.DEPTH_TEST)
        set_uniform(self.bg_prog, "u_top", hex_rgb(st["background"]))
        set_uniform(self.bg_prog, "u_bottom", hex_rgb(st["horizon"]))
        bp = self.bg_prog
        for k, v in {
            **self._basis(fr),
            "u_bg_top": hex_rgb(st["background"]),
            "u_bg_bottom": hex_rgb(st["horizon"]),
            "u_res": (float(self.W), float(self.H)),
            "u_sky_mode": int(st.get("sky_mode", 0) or 0),
            "u_sun_dir": tuple(sun),
            "u_sun_col": hex_rgb(st["sun"]),
            "u_time": float(fr.time),
        }.items():
            set_uniform(bp, k, v)
        self.quads["bg"].render()
        ctx.enable(mgl.DEPTH_TEST)
        self.shadow_tex.use(0)
        self.shadow_far_tex.use(5)
        gp = self.grid_prog
        self._common(gp, fr, vp, sh)
        write_uniform(gp, "u_model", np.eye(4, dtype=np.float32).tobytes())
        set_uniform(gp, "u_floor", hex_rgb(st["floor"]))
        set_uniform(gp, "u_grid", hex_rgb(st["grid"]))
        set_uniform(gp, "u_center", tuple(float(x) for x in fr.grid_center))
        set_uniform(gp, "u_radius", max(25.0, dist * 3.0))
        self._floor[0].render()
        self._common(self.prog, fr, vp, sh)
        if any(d.instances for d in fr.draws):
            self._common(self.prog_i, fr, vp, sh)
        for p_ in (self.prog, self.prog_i, self.cap_prog):
            set_uniform(p_, "u_night", float(fr.night))
            set_uniform(p_, "u_win", (1.0, 1.0, 0.0, 0.0))
        if any(d.cap for d in fr.draws):
            self._common(self.cap_prog, fr, vp, sh)
        beams = [d for d in fr.draws if d.additive and d.visible]  # headlamp beams, light shafts: added on top
        draws = [d for d in fr.draws if not d.additive and d.visible]
        solid = [d for d in draws if d.opacity >= 0.99 and not d.xray]
        thick = [d for d in draws if 0.6 <= d.opacity < 0.99 and not d.xray]  # liquids, water: blended, but solid
        glass = [d for d in draws if d.opacity < 0.6 or d.xray]  # glass, gas, x-ray shells (also fading in)
        eye = np.asarray(fr.eye)
        far_first = lambda d: -float(np.linalg.norm(d.model[:3, 3] - eye))  # noqa: E731
        thick.sort(key=far_first)
        glass.sort(key=far_first)
        for group, blend, write in (
            (solid, False, True),
            (thick, True, True),
            (glass, True, False),
            (beams, "add", False),
        ):
            if blend:
                ctx.enable(mgl.BLEND)
                ctx.blend_func = (mgl.ONE, mgl.ONE) if blend == "add" else (mgl.SRC_ALPHA, mgl.ONE_MINUS_SRC_ALPHA)
                self.ms_fbo.depth_mask = write  # thin see-through parts don't hide what's behind or inside them
            for d in group:
                if d.key not in self.meshes:
                    continue
                p = self.prog_i if d.instances else (self.cap_prog if d.cap else self.prog)
                write_uniform(p, "u_model", d.model.T.tobytes())
                set_uniform(p, "u_win", (*d.windows[:3], 1.0) if d.windows else (1.0, 1.0, 0.0, 0.0))
                set_uniform(p, "u_color", tuple(d.color))
                set_uniform(p, "u_emissive", float(d.emissive))
                set_uniform(p, "u_opacity", float(d.opacity))
                set_uniform(p, "u_xray", float(d.xray))
                set_uniform(p, "u_shine", float(d.shine))
                set_uniform(p, "u_additive", 1 if d.additive else 0)
                set_uniform(p, "u_soft", 1 if d.soft else 0)
                set_uniform(p, "u_wave", tuple(float(x) for x in d.wave[:4]) if d.wave else (0.0, 0.0, 0.0, 0.0))
                if d.wave:
                    set_uniform(p, "u_wave_c", (float(d.wave[4]), float(d.wave[5])))
                set_uniform(p, "u_clip_on", 1 if d.clip is not None else 0)
                if d.clip is not None:
                    set_uniform(p, "u_clip", tuple(float(x) for x in d.clip))
                    set_uniform(p, "u_inner", tuple(d.inner))
                if d.cap:
                    set_uniform(p, "u_cap", int(d.cap))
                    set_uniform(p, "u_rim", float(max(0.002, dist * 0.004)))  # a thin rim, not a pink inside
                cull = d.xray > 0 and d.clip is None  # a ghost: only its near faces (4 layers made a mush)
                if cull:
                    ctx.enable(mgl.CULL_FACE)
                if d.instances:
                    vao, n = self._inst_vao(p, d.key, d.instances)
                    if vao is not None and n:
                        vao.render(instances=n)
                else:
                    self.meshes[d.key][3 if d.cap else 0].render()
                if cull:
                    ctx.disable(mgl.CULL_FACE)
            if blend:
                ctx.disable(mgl.BLEND)
                self.ms_fbo.depth_mask = True
        if fr.dyn:
            self._dynamic(fr)
        if fr.particles is not None and len(fr.particles):
            self._particles(fr, vp, sh)

        # 3) bloom + final colour
        ctx.disable(mgl.DEPTH_TEST)
        ctx.copy_framebuffer(self.scene_fbo, self.ms_fbo)
        bw, bh = self.bloom_a.size
        if fr.bloom > 0:
            self.bloom_fa.use()
            ctx.viewport = (0, 0, bw, bh)
            self.scene_tex.use(0)
            set_uniform(self.bright_prog, "u_tex", 0)
            self.quads["bright"].render()
            for _ in range(2):
                for src, dst, direction in (
                    (self.bloom_a, self.bloom_fb, (1 / bw, 0)),
                    (self.bloom_b, self.bloom_fa, (0, 1 / bh)),
                ):
                    dst.use()
                    src.use(0)
                    set_uniform(self.blur_prog, "u_tex", 0)
                    set_uniform(self.blur_prog, "u_dir", direction)
                    self.quads["blur"].render()
        else:
            self.bloom_fa.clear(0, 0, 0, 1)
        grade = {**GRADES.get(st.get("grade"), GRADES["bright"]), **(st.get("grade_k") or {})}
        hw, hh = self.ao_a.size
        if self.effects and grade["ao"] > 0:  # ambient occlusion at half size, blurred once
            self.ao_fa.use()
            ctx.viewport = (0, 0, hw, hh)
            self.depth_tex.use(0)
            sp = self.ssao_prog
            set_uniform(sp, "u_depth", 0)
            set_uniform(sp, "u_px", (1.0 / self.W, 1.0 / self.H))
            set_uniform(sp, "u_near", float(near))
            set_uniform(sp, "u_far", float(far))
            set_uniform(sp, "u_proj", float(self.H / 2 / math.tan(math.radians(fr.fov) / 2)))
            set_uniform(sp, "u_radius", float(min(1.2, max(0.06, dist * 0.06))))
            self.quads["ssao"].render()
            self.ao_fb.use()  # 4x4 depth-aware average: removes the fixed SSAO pattern completely
            self.ao_a.use(0)
            self.depth_tex.use(1)
            bp2 = self.ao_blur_prog
            for k, v in (
                ("u_tex", 0),
                ("u_depth", 1),
                ("u_px", (1.0 / hw, 1.0 / hh)),
                ("u_near", float(near)),
                ("u_far", float(far)),
            ):
                set_uniform(bp2, k, v)
            self.quads["ao_blur"].render()
            self.ao_fa.use()  # + a soft gaussian so the half-size AO has no steps when it is scaled up
            for src, dst, direction in ((self.ao_b, self.ao_fa, (1 / hw, 0)), (self.ao_a, self.ao_fb, (0, 1 / hh))):
                dst.use()
                src.use(0)
                set_uniform(self.blur_prog, "u_tex", 0)
                set_uniform(self.blur_prog, "u_dir", direction)
                self.quads["blur"].render()
            self.ao_a, self.ao_b = self.ao_b, self.ao_a  # the result is in ao_b: swap so ao_a holds it
            self.ao_fa, self.ao_fb = self.ao_fb, self.ao_fa
        dof = float(fr.dof) if self.effects else 0.0
        if dof > 0:  # a soft copy of the picture for what is out of focus
            self.dof_fa.use()
            ctx.viewport = (0, 0, hw, hh)
            self.scene_tex.use(0)
            set_uniform(self.blur_prog, "u_tex", 0)
            set_uniform(self.blur_prog, "u_dir", (0.0, 0.0))
            self.quads["blur"].render()
            for _ in range(2):
                for src, dst, direction in (
                    (self.dof_a, self.dof_fb, (2.2 / hw, 0)),
                    (self.dof_b, self.dof_fa, (0, 2.2 / hh)),
                ):
                    dst.use()
                    src.use(0)
                    set_uniform(self.blur_prog, "u_tex", 0)
                    set_uniform(self.blur_prog, "u_dir", direction)
                    self.quads["blur"].render()
        self.out_fbo.use()
        ctx.viewport = (0, 0, self.W, self.H)
        self.scene_tex.use(0)
        self.bloom_a.use(1)
        self.ao_a.use(2)
        self.dof_a.use(3)
        self.depth_tex.use(4)
        fp = self.final_prog
        for k, v in {
            "u_scene": 0,
            "u_bloom": 1,
            "u_ao": 2,
            "u_blur": 3,
            "u_depth": 4,
            "u_bloom_k": float(fr.bloom),
            "u_fade_col": tuple(fr.fade_col) if fr.fade_col is not None else hex_rgb(st["background"]),
            "u_fade": float(min(1.0, max(0.0, fr.fade))),
            "u_exposure": float(grade["exposure"]),
            "u_sat": float(grade["sat"]),
            "u_contrast": float(grade["contrast"]),
            "u_lift": tuple(grade["lift"]),
            "u_gain": tuple(grade["gain"]),
            "u_vignette": float(grade["vignette"]),
            "u_grain": float(grade["grain"]),
            "u_time": float(fr.time % 1000.0),
            "u_ao_k": float(grade["ao"]) if self.effects else 0.0,
            "u_dof": dof,
            "u_focus": float(fr.focus_dist or dist),
            "u_falloff": float(grade.get("falloff", 0.0)),
            "u_near": float(near),
            "u_far": float(far),
        }.items():
            set_uniform(fp, k, v)
        self.quads["final"].render()

        # 4) labels on top
        if fr.labels:
            ctx.enable(mgl.BLEND)
            ctx.blend_func = mgl.SRC_ALPHA, mgl.ONE_MINUS_SRC_ALPHA
            for lb in fr.labels:
                tex = self.texture(lb.texture_key, lb.image)
                w, h = tex.size[0] * lb.scale, tex.size[1] * lb.scale
                x0 = lb.x - w / 2
                y0 = lb.y - (h if lb.anchor == "bottom" else h / 2)
                rect = (x0 / self.W * 2 - 1, 1 - (y0 + h) / self.H * 2, w / self.W * 2, h / self.H * 2)
                tex.use(0)
                set_uniform(self.label_prog, "u_tex", 0)
                set_uniform(self.label_prog, "u_rect", rect)
                set_uniform(self.label_prog, "u_alpha", float(lb.alpha))
                self.quads["label"].render()
            ctx.disable(mgl.BLEND)
        data = self.out_fbo.read(components=3)
        img = np.frombuffer(data, np.uint8).reshape(self.H, self.W, 3)
        return img[::-1]

    def _dynamic(self, fr: Frame):
        """Meshes made for this frame only (the flat cut faces of a hero part)."""
        p = self.prog
        write_uniform(p, "u_model", np.eye(4, dtype=np.float32).tobytes())
        for k, v in (("u_opacity", 1.0), ("u_xray", 0.0), ("u_shine", 0.0), ("u_additive", 0), ("u_soft", 0),
                     ("u_clip_on", 0)):  # fmt: skip
            set_uniform(p, k, v)
        for item in fr.dyn:
            tris, rgb, emi = item[:3]
            shine = float(item[3]) if len(item) > 3 else 0.0
            pos = np.asarray(tris, np.float32).reshape(-1, 3)
            if len(pos) < 3:
                continue
            from .mesh import Geo  # noqa: PLC0415

            given = item[4] if len(item) > 4 else None
            nrm = np.asarray(given, np.float32) if given is not None and len(given) == len(pos) else Geo(pos).normals()
            set_uniform(p, "u_shine", shine)
            data = np.hstack([pos, nrm]).astype(np.float32).tobytes()
            vbo = self.ctx.buffer(data)
            vao = self.vertex_array(p, vbo, [("3f", "in_pos"), ("3f", "in_nrm")])
            set_uniform(p, "u_color", tuple(rgb))
            set_uniform(p, "u_emissive", float(emi))
            layer = int(item[5]) if len(item) > 5 else 0
            self.ctx.polygon_offset = (0.0, -2.0 * layer)  # overlapping cut faces: the smaller piece's wins (no moiré)
            vao.render()
            self.ctx.polygon_offset = (0.0, 0.0)
            vao.release()
            vbo.release()

    def _particles(self, fr: Frame, vp, sh):
        """Small glowing octahedra (gas, bubbles, sparks, electrons, flow dots)."""
        P = np.asarray(fr.particles, np.float32)
        oct_v = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], np.float32)
        faces = np.array([[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]])
        tri = oct_v[faces.ravel()]  # (24, 3)
        n = np.cross(tri[1::3] - tri[0::3], tri[2::3] - tri[0::3])
        n = np.repeat(n / np.linalg.norm(n, axis=1, keepdims=True), 3, 0)
        k = len(P)
        pos = (tri[None] * P[:, 3:4, None] + P[:, None, :3]).reshape(-1, 3)
        nrm = np.tile(n, (k, 1))
        col = np.repeat(P[:, 4:7], 24, 0)
        emi = np.repeat(P[:, 7:8], 24, 0)
        data = np.hstack([pos, nrm, col, emi]).astype(np.float32).tobytes()
        if self._part_vbo is None or self._part_vbo.size < len(data):
            if self._part_vbo is not None:
                self._part_vbo.release()
            self._part_vbo = self.ctx.buffer(reserve=max(len(data), 1 << 20), dynamic=True)
        self._part_vbo.write(data)
        vao = self.vertex_array(
            self.part_prog, self._part_vbo, [("3f", "in_pos"), ("3f", "in_nrm"), ("3f", "in_col"), ("1f", "in_emi")]
        )
        self.shadow_tex.use(0)
        self.shadow_far_tex.use(5)
        self._common(self.part_prog, fr, vp, sh)
        vao.render(vertices=k * 24)
        vao.release()

    def project(self, fr: Frame, pts) -> np.ndarray:
        """World points → pixel coordinates (x from left, y from top, depth). Behind the camera: depth < 0."""
        aspect = self.W / self.H
        dist = float(np.linalg.norm(np.asarray(fr.eye) - np.asarray(fr.target)))
        vp = perspective(fr.fov, aspect, max(0.02, dist * 0.02), max(300.0, dist * 30)) @ look_at(fr.eye, fr.target)
        P = np.hstack([np.asarray(pts, np.float64).reshape(-1, 3), np.ones((len(np.asarray(pts).reshape(-1, 3)), 1))])
        c = P @ vp.T
        w = c[:, 3:4]
        ndc = c[:, :3] / np.where(np.abs(w) < 1e-9, 1e-9, w)
        x = (ndc[:, 0] * 0.5 + 0.5) * self.W
        y = (0.5 - ndc[:, 1] * 0.5) * self.H
        return np.stack([x, y, w[:, 0]], 1)

    def release(self) -> None:
        try:
            self.ctx.release()
        except Exception:  # noqa: BLE001
            pass


def project_points(eye, target, fov, size, pts) -> np.ndarray:
    """Same as Renderer.project, without a GL context (used for checks and labels)."""
    W, H = size
    dist = float(np.linalg.norm(np.asarray(eye) - np.asarray(target)))
    vp = perspective(fov, W / H, max(0.02, dist * 0.02), max(300.0, dist * 30)) @ look_at(eye, target)
    pts = np.asarray(pts, np.float64).reshape(-1, 3)
    c = np.hstack([pts, np.ones((len(pts), 1))]) @ vp.T
    w = c[:, 3:4]
    ndc = c[:, :3] / np.where(np.abs(w) < 1e-9, 1e-9, w)
    return np.stack([(ndc[:, 0] * 0.5 + 0.5) * W, (0.5 - ndc[:, 1] * 0.5) * H, w[:, 0]], 1)
