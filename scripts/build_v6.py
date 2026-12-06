# NODE hackathon v6 - single cells behind frosted glass, one .tox per surface.
#   Role pool1 / pool2 : 1600x1600, iPad NDI (video + audio), publishes NDI NODE_POOL1/2
#   Role wall          : 8640x2160, cells rise from the bottom in each pool stream's colours
# Engine: camera -> 36-bin hue histogram (sat * value weighted) -> top-5 hues (palette CHOP)
#         each cell gets 3 palette hues; volume -> spawn rate and cell size
# Models (Look > Model): ink, section, fluoro, pebble, watercolor, ferro. Then a frosted-glass pass
#   (micro-normal refraction, blur, milky haze, grain) puts the cells "behind" glass.
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_v6.py').read())
import td
from td import *

WARN = []
def P(o, name, val=None, expr=None):
    p = getattr(o.par, name, None)
    if p is None:
        WARN.append('%s: no par "%s"' % (o.path, name))
        return None
    try:
        if expr is not None:
            p.expr = expr
            p.mode = type(p.mode).EXPRESSION
        else:
            p.mode = type(p.mode).CONSTANT
            p.val = val
    except Exception as e:
        WARN.append('%s.%s: %s' % (o.path, name, e))
    return p

def M(o, name, keys):
    p = getattr(o.par, name, None)
    if p is None:
        WARN.append('%s: no menu par "%s"' % (o.path, name))
        return
    for k in keys:
        for mn in p.menuNames:
            if k == mn or k in mn.lower():
                p.val = mn
                return
    WARN.append('%s.%s: none of %s in %s' % (o.path, name, keys, list(p.menuNames)))

def wire(dst, *srcs):
    for i, s in enumerate(srcs):
        try:
            dst.inputConnectors[i].connect(s)
        except Exception as e:
            WARN.append('wire %s -> %s[%d]: %s' % (s.path, dst.path, i, e))

def uniforms(g, specs):
    g.seq.vec.numBlocks = len(specs)
    for i, (uname, vals) in enumerate(specs):
        P(g, 'vec%dname' % i, uname)
        for comp in 'xyzw':
            P(g, 'vec%dvalue%s' % (i, comp), 0.0)
        for comp, v in zip('xyzw', vals):
            if isinstance(v, str):
                P(g, 'vec%dvalue%s' % (i, comp), expr=v)
            else:
                P(g, 'vec%dvalue%s' % (i, comp), v)

def res(o, w, h):
    M(o, 'outputresolution', ['custom'])
    for name, v in (('resolutionw', w), ('resolutionh', h)):
        if isinstance(v, str):
            P(o, name, expr=v)
        else:
            P(o, name, v)

def place(o, x, y):
    o.nodeX, o.nodeY = x * 200, -y * 160
    return o

def addnum(page, kind, name, label, val, lo, hi):
    p = (page.appendInt if kind == 'int' else page.appendFloat)(name, label=label)[0]
    p.normMin, p.normMax, p.default, p.val = lo, hi, val, val
    return p

def addtog(page, name, label, val):
    p = page.appendToggle(name, label=label)[0]
    p.default, p.val = val, val
    return p

def addstr(page, name, label, val):
    p = page.appendStr(name, label=label)[0]
    p.default, p.val = val, val
    return p

def addmenu(page, name, label, names, labels, val):
    p = page.appendMenu(name, label=label)[0]
    p.menuNames, p.menuLabels = names, labels
    p.default, p.val = val, val
    return p

# God-mode + input controls, shared by the laptop panel and the .tox (same names = OSC addresses)
def add_controls(comp):
    g = comp.appendCustomPage('God mode')
    addnum(g, 'float', 'Feed', 'Nutrients (feed)', 0.0545, 0.01, 0.1)
    addnum(g, 'float', 'Kill', 'Decay (kill)', 0.062, 0.045, 0.07)
    addnum(g, 'float', 'Mutation', 'Mutation', 0.4, 0, 1)
    addnum(g, 'float', 'Viscosity', 'Viscosity', 0.2, 0, 1)
    addnum(g, 'float', 'Gravity', 'Gravity (pools -> wall)', 0.5, 0, 1)
    addnum(g, 'float', 'Swirl', 'Swirl', 0.5, 0, 1)
    addnum(g, 'float', 'Bridge', 'Bridge pool 1 -> pool 2', 0.0, 0, 1)
    addnum(g, 'float', 'Speed', 'Speed', 1.0, 0, 1)
    addnum(g, 'float', 'Hue', 'Hue shift', 0.0, 0, 1)
    addtog(g, 'Pause', 'Pause', False)
    g.appendPulse('Reset', label='Reset world')
    i = comp.appendCustomPage('Inputs')
    addnum(i, 'float', 'Audiogain', 'Audio gain', 8.0, 0, 40)
    addnum(i, 'float', 'Audioseed', 'Audio -> nutrients', 0.6, 0, 1)
    addtog(i, 'Camseed', 'Camera -> new growth', True)
    addnum(i, 'float', 'Camthresh', 'Camera threshold', 0.6, 0, 1)
    addtog(i, 'Showinputs', 'Show input square', True)
    addnum(i, 'float', 'Volume', 'Drone volume', 0.3, 0, 1)


HELPERS = r'''
float hash12(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
vec2 hash22(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973)); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.xx + p3.yz) * p3.zy); }
float vnoise(vec2 p){
    vec2 i = floor(p), f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
               mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x), u.y);
}
// Contain-fit the camera into an area (never stretched or cropped).
// q = 0..1 position in the area. Returns (camera u, camera v, inside flag).
vec3 fitCam(vec2 q, vec2 areaRes, vec2 camRes, float mirror){
    float s = min(areaRes.x / camRes.x, areaRes.y / camRes.y);
    vec2 size = camRes * s / areaRes;
    vec2 c = (q - 0.5) / size + 0.5;
    float inside = step(0.0, c.x) * step(c.x, 1.0) * step(0.0, c.y) * step(c.y, 1.0);
    if (mirror > 0.5) c.x = 1.0 - c.x;
    return vec3(c, inside);
}
'''
# ---------------------------------------------------------------- GLSL
HIST = r'''// 36-bin hue histogram of the (small) camera image, weighted by saturation * value
out vec4 fragColor;
vec3 rgb2hsv(vec3 c){
    vec4 K = vec4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0);
    vec4 p = mix(vec4(c.bg, K.wz), vec4(c.gb, K.xy), step(c.b, c.g));
    vec4 q = mix(vec4(p.xyw, c.r), vec4(c.r, p.yzx), step(p.x, c.r));
    float d = q.x - min(q.w, q.y);
    return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + 1e-10)), d / (q.x + 1e-10), q.x);
}
void main(){
    float bin = floor(gl_FragCoord.x);
    ivec2 sz = textureSize(sTD2DInputs[0], 0);
    float acc = 0.0;
    for (int y = 0; y < sz.y; y++)
        for (int x = 0; x < sz.x; x++) {
            vec3 hsv = rgb2hsv(texelFetch(sTD2DInputs[0], ivec2(x, y), 0).rgb);
            float w = hsv.y * hsv.z * step(0.2, hsv.y) * step(0.12, hsv.z);
            float d = abs(fract(hsv.x - (bin + 0.5) / 36.0 + 0.5) - 0.5) * 36.0;
            acc += w * max(0.0, 1.0 - d / 1.5);
        }
    fragColor = vec4(acc / float(sz.x * sz.y), 0.0, 0.0, 1.0);
}
'''

PAL_GLSL = r'''
float hmix(float a, float b, float t){ float d = fract(b - a + 0.5) - 0.5; return fract(a + d * t); }
float palHue(float B, vec3 H){ return B < 0.5 ? hmix(H.x, H.y, B * 2.0) : hmix(H.y, H.z, B * 2.0 - 1.0); }
float hueDist(float a, float b){ return abs(fract(a - b + 0.5) - 0.5); }
vec3 hsv2rgb(vec3 c){ vec3 p = abs(fract(c.xxx + vec3(1.0, 2.0 / 3.0, 1.0 / 3.0)) * 6.0 - 3.0); return c.z * mix(vec3(1.0), clamp(p - 1.0, 0.0, 1.0), c.y); }
vec3 rgb2hsv2(vec3 c){
    vec4 K = vec4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0);
    vec4 p = mix(vec4(c.bg, K.wz), vec4(c.gb, K.xy), step(c.b, c.g));
    vec4 q = mix(vec4(p.xyw, c.r), vec4(c.r, p.yzx), step(p.x, c.r));
    float d = q.x - min(q.w, q.y);
    return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + 1e-10)), d / (q.x + 1e-10), q.x);
}
'''


NDI_PICK = r'''# Keeps ndi_in1 / ndi_in2 on the sources named in Ndisource1 / Ndisource2
def _pick(n, want):
    want = want.lower()
    if not want:
        return
    cur = str(n.par.name.eval())
    if want in cur.lower() and n.width > 160:
        return
    for mn in n.par.name.menuNames:
        if want in mn.lower():
            if cur != mn:
                n.par.name = mn
            return

def onFrameStart(frame):
    if frame % 30:
        return
    _pick(op('ndi_in1'), parent().par.Ndisource1.eval())
    _pick(op('ndi_in2'), parent().par.Ndisource2.eval())
    return
'''

OSC_RAW = r'''# OSC from the laptop / control panel: address = control name, value = real value
def onValueChange(channel, sampleIndex, val, prev):
    name = channel.name.split('/')[-1]
    if not name:
        return
    key = name[:1].upper() + name[1:].lower()
    p = getattr(parent().par, key, None)
    if p is None or key in ('Role', 'Ndisource1', 'Ndisource2', 'Oscport'):
        return
    if p.isPulse:
        if val > 0.5:
            p.pulse()
    elif p.isMenu:
        p.menuIndex = int(val)
    elif p.isToggle:
        p.val = val > 0.5
    else:
        p.val = val
    return
'''

# ---------------------------------------------------------------- CONFIG: every look/motion tunable lives here
# (values marked "Tune page" are also live parameters on each .tox)
CONFIG = {
    # background base colour per style mode (dark agar by default, watercolor keeps warm paper)
    'bg': {'ink': (0.030, 0.040, 0.070), 'section': (0.055, 0.030, 0.060), 'fluoro': (0.006, 0.008, 0.018),
           'pebble': (0.085, 0.095, 0.110), 'watercolor': (0.950, 0.920, 0.850),
           'ferro': (0.020, 0.018, 0.022)},
    'bg_grain': 0.6,      # Tune page: fine grain in the empty space
    'bg_texture': 0.7,    # Tune page: agar mottling / veins / paper fibres
    # placement and size
    'slots': 160,         # hard limit on cells per surface (shader loop length)
    'density': 2.2,       # Tune page: multiplies the panel's Max cells (24-56 -> 53-123) and shrinks cells to fit
    'size_var': 0.5,      # Tune page: spread of cell sizes (0 = all equal, 1 = a few giants among many small)
    'size_min': 0.35, 'size_max': 2.4,   # clamp on the random size factor
    'grow_rate': 0.004,   # share of the remaining growth per frame (smaller = slower growth)
    'place_tries': 30,    # best-candidate (Poisson-disc style) samples per new cell
    'repel_range': 1.45,  # soft repulsion reaches this many contact distances
    'repel_force': 0.00002,
    # life
    'breathe': 0.5,       # Tune page: size/opacity pulse, each cell on its own 4-8 s period
    'breathe_period': (4.0, 8.0),
    'wobble': 0.6,        # Tune page: amoeba edge movement
    'wobble_speed': 0.22,
    'drift': 0.5,         # Tune page: slow current that carries the whole colony
    'drift_scale': 2.2, 'drift_speed': 0.02,
    # fluid dye layer under the cells (GPU advection); strength per style mode, 0 = off
    'dye': {'ink': 0.0, 'section': 0.0, 'fluoro': 0.0, 'pebble': 0.0, 'watercolor': 0.55, 'ferro': 1.0},
    'dye_amount': 1.0,    # Tune page: master dye strength
    'dye_emit': 0.05,     # how fast a cell stains the fluid under it
    'dye_decay': 0.006,   # share of the dye lost per frame
    'dye_flow': 1.0,      # Tune page: how fast the dye swirls
    'dye_res': 384,       # sim height in pixels
    # magnet: one invisible attractor that wanders, and snaps to a newborn cell for a few seconds
    'magnet': {'ink': 0.0, 'section': 0.0, 'fluoro': 0.0, 'pebble': 0.0, 'watercolor': 0.0, 'ferro': 1.0},   # strength per mode
    'magnet_amount': 1.0,     # Tune page: master strength
    'magnet_radius': 0.32,    # Tune page: reach, in screen heights
    'magnet_pull': 0.00005,   # acceleration toward the magnet at full strength
    'magnet_stretch': 0.45,   # how far a cell elongates toward the magnet (share of its radius)
    'magnet_wander': 0.05,    # wander speed
    'magnet_snap_secs': 4.0,  # how long it sits on a newborn cell
    # ferro spikes: grow on cells the magnet holds, ease back when it leaves
    'spike_count': 14, 'spike_len': 0.55, 'spike_sharp': 5.0,
    'spikes': 1.0,            # Tune page: spike length multiplier
}
MODES = tuple(CONFIG['bg'])
NM = len(MODES)
def _farr(name, vals):
    return 'const float %s[%d] = float[%d](%s);\n' % (name, len(vals), len(vals), ', '.join('%.4f' % v for v in vals))
BG_GLSL = ('const float MAGSTRETCH = %.3f;\nconst vec3 SPIKE = vec3(%.1f, %.3f, %.2f);\n' % (CONFIG['magnet_stretch'], CONFIG['spike_count'], CONFIG['spike_len'], CONFIG['spike_sharp'])) + ('const vec2 BREATHE = vec2(%.2f, %.2f);\nconst float WOBSPEED = %.3f;\n' % (CONFIG['breathe_period'] + (CONFIG['wobble_speed'],))) + 'const vec3 BG[%d] = vec3[%d](' % (NM, NM) + ', '.join('vec3(%.3f, %.3f, %.3f)' % CONFIG['bg'][m] for m in MODES) + ');\n' + _farr('DYE', [CONFIG['dye'][m] for m in MODES])

DYE_GLSL = r'''// Fluid dye: in0 = last frame's dye (feedback), in1 = cell data. Curl-noise flow advects the dye,
// cells swirl it and stain it with their colour. rgb = premultiplied colour, a = density.
uniform vec4 uD;   // aspect, time, emit, flow
uniform vec4 uE;   // decay, cell slots, speed, on
out vec4 fragColor;
''' + HELPERS + PAL_GLSL + r'''
float psi(vec2 q){ return vnoise(q * 3.0 + uD.y * 0.05) + 0.5 * vnoise(q * 7.0 - uD.y * 0.08); }
void main(){
    if (uE.w < 0.5) { fragColor = vec4(0.0); return; }
    vec2 uv = vUV.st;
    float asp = uD.x;
    vec2 q = vec2(uv.x * asp, uv.y);
    float e = 0.01;
    vec2 v = vec2(psi(q + vec2(0.0, e)) - psi(q - vec2(0.0, e)), psi(q - vec2(e, 0.0)) - psi(q + vec2(e, 0.0))) / (2.0 * e) * 0.0012 * uD.w;
    vec4 acc = vec4(0.0);
    int n = int(uE.y);
    for (int i = 0; i < n; i++) {
        vec4 a = texelFetch(sTD2DInputs[1], ivec2(4 * i, 0), 0);
        if (a.w <= 0.001 || a.z <= 0.0) continue;
        vec2 dv = q - a.xy;
        float d = length(dv) / a.z;
        if (d > 2.6) continue;
        vec4 h = texelFetch(sTD2DInputs[1], ivec2(4 * i + 1, 0), 0);
        v += vec2(-dv.y, dv.x) / a.z * 0.0005 * uD.w * exp(-d * d) * (h.w > 0.5 ? 1.0 : -1.0);
        float w = (1.0 - smoothstep(0.45, 1.05, d)) * min(a.w, 1.0);
        acc += vec4(hsv2rgb(vec3(d < 0.5 ? h.y : h.x, 0.8, 1.0)) * w, w);
    }
    vec2 st = uv - v * vec2(1.0 / asp, 1.0) * uE.z;
    vec2 px = 1.0 / uTD2DInfos[0].res.zw;
    vec4 c = texture(sTD2DInputs[0], st);
    vec4 nb = 0.25 * (texture(sTD2DInputs[0], st + vec2(px.x, 0.0)) + texture(sTD2DInputs[0], st - vec2(px.x, 0.0))
                    + texture(sTD2DInputs[0], st + vec2(0.0, px.y)) + texture(sTD2DInputs[0], st - vec2(0.0, px.y)));
    c = mix(c, nb, 0.12 * min(uE.z, 1.0)) * (1.0 - uE.x * uE.z);   // frozen while paused
    if (acc.a > 0.0) c = mix(c, vec4(acc.rgb / acc.a, 1.0), clamp(acc.a, 0.0, 1.0) * uD.z * uE.z);
    fragColor = max(c, 0.0);
}
'''

CELLS_GLSL = r'''// Cells. in0 = data texture, row 0, 4 texels per cell: (x, y, radius, alpha) (hue1, hue2, hue3, seed)
// (magnet dir x, y, magnet hold, -) (reserved); row 1 = globals: texel 0 = magnet (x, y, strength). in1 = fluid dye.
uniform vec4 uC;   // dye amount, spike length
uniform vec4 uA;   // model (0-4), aspect, time, cell slots
uniform vec4 uB;   // background grain, background texture, breathe, wobble
out vec4 fragColor;
''' + HELPERS + PAL_GLSL + BG_GLSL + r'''
vec2 vor(vec2 p){
    vec2 i = floor(p), f = fract(p);
    float f1 = 8.0, f2 = 8.0;
    for (int y = -1; y <= 1; y++)
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(x, y);
            float d = length(g + hash22(i + g) - f);
            if (d < f1) { f2 = f1; f1 = d; } else if (d < f2) f2 = d;
        }
    return vec2(f1, f2);
}
vec3 hc(float h, float s, float v){ return hsv2rgb(vec3(fract(h), s, v)); }

vec3 background(int m, vec2 q){
    // dark agar by default (watercolor: warm paper); base colours come from CONFIG['bg']
    vec3 base = BG[m];
    bool paper = dot(base, vec3(0.333)) > 0.5;
    float tex = uB.y;
    float mot = 0.6 * vnoise(q * 2.3 + float(m) * 7.0) + 0.3 * vnoise(q * 6.1 + 3.0) + 0.1 * vnoise(q * 17.0);
    vec3 c = base * (1.0 + (paper ? 0.08 : 0.9) * tex * (mot - 0.5));
    c += (paper ? -0.05 : 0.035) * tex * smoothstep(0.80, 1.0, vnoise(q * 70.0));          // specks / colonies of dust
    if (m == 0) {          // ink: faint pale contour lines
        float f = vnoise(q * 3.0) + 0.5 * vnoise(q * 7.0);
        c = mix(c, vec3(0.55, 0.62, 0.75), 0.16 * tex * smoothstep(0.09, 0.03, abs(fract(f * 22.0) - 0.5)));
    } else if (m == 1) {   // section: tissue vein network
        vec2 v = vor(q * 4.0);
        c = mix(c, base * 2.6 + 0.03, tex * 0.8 * smoothstep(0.06, 0.0, v.y - v.x));
    } else if (m == 4) {   // watercolor: paper fibres
        c -= 0.035 * tex * vnoise(vec2(q.x * 220.0, q.y * 30.0)) + 0.02 * tex * vnoise(q * 60.0);
    }
    if (uA.y < 1.5) c *= 1.0 - (paper ? 0.10 : 0.45) * smoothstep(0.34, 0.74, length(vUV.st - 0.5));   // dish falloff (pools)
    return c + (hash12(gl_FragCoord.xy) - 0.5) * uB.x * (paper ? 0.05 : 0.035);
}

// p = local position / radius, d = wobbled distance (1 = membrane), aa = antialias width
vec4 cell(int m, vec2 p, float d, float ang, vec3 H, float sd, float aa){
    vec3 ink = m == 0 ? vec3(0.90, 0.88, 0.80) : vec3(0.08, 0.07, 0.07);   // ink mode draws pale lines on dark
    float inside = 1.0 - smoothstep(1.0 - aa, 1.0 + aa, d);
    if (m == 0) {   // ink: dotted body, hatched ring, dark speckled core, ink outlines
        vec2 vp = vor(p * 9.0 + sd * 10.0);
        float dots = smoothstep(0.34, 0.26, vp.x);
        vec3 body = hc(H.x, 0.75, 0.92);
        vec3 c = mix(body * 0.7, mix(body, vec3(1.0), 0.4), dots);
        if (d < 0.55) c = hc(H.y, 0.8, 0.8) * (0.8 + 0.2 * sin(ang * 90.0));
        if (d < 0.36) c = mix(hc(H.z, 0.6, 0.22), hc(H.y, 0.7, 0.7), dots * 0.6);
        float ol = max(smoothstep(2.0 * aa, 0.0, abs(d - 1.0)),
                   max(smoothstep(1.5 * aa, 0.0, abs(d - 0.55)), smoothstep(3.0 * aa, 0.0, abs(d - 0.36))));
        return vec4(mix(c, ink, ol), max(inside, smoothstep(2.0 * aa, 0.0, abs(d - 1.0))));
    }
    if (m == 1) {   // section: honeycomb, thick banded border, dense core
        vec2 vp = vor(p * (6.0 + 6.0 * (1.0 - d)) + sd * 7.0);
        float wall = smoothstep(0.09, 0.03, vp.y - vp.x);
        vec3 c = mix(mix(vec3(0.97), hc(H.x, 0.25, 1.0), 0.5), hc(H.x, 0.8, 0.7), wall);
        if (d > 0.84) c = hc(H.y, 0.85, 0.85) * (0.85 + 0.15 * sin(ang * 140.0));
        if (d < 0.38) c = mix(hc(H.z, 0.5, 0.95), hc(H.z, 0.85, 0.45), wall);
        return vec4(mix(c, ink, smoothstep(1.5 * aa, 0.0, abs(d - 1.0)) * 0.8), inside);
    }
    if (m == 2) {   // fluoro: glowing honeycomb, hot rim, dark core, halo
        vec2 vp = vor(p * 8.0 + sd * 5.0);
        float wall = smoothstep(0.1, 0.02, vp.y - vp.x);
        vec3 c = mix(hc(H.x, 0.8, 0.12), hc(H.x, 0.75, 1.0), wall);
        float rim = smoothstep(0.78, 0.9, d);
        c = mix(c, hc(H.y, 0.9, 1.0) * (0.7 + 0.5 * vnoise(p * 30.0)), rim);
        if (d < 0.45) c = mix(hc(H.y, 0.7, 0.15), hc(H.y, 0.85, 0.9), step(0.8, hash12(floor(p * 40.0))) * 0.8);
        float halo = d > 1.0 ? exp(-(d - 1.0) * 10.0) * 0.6 : 0.0;
        return vec4(d > 1.0 ? hc(H.y, 0.9, 1.0) : c, max(inside, halo));
    }
    if (m == 3) {   // pebble: soft gradient, inner colour blob, dark smudge, thin outline
        vec2 o = (hash22(vec2(sd * 91.0, 3.0)) - 0.5) * 0.7;
        float blob = smoothstep(0.75, 0.0, length(p - o));
        vec3 c = mix(hc(H.x, 0.75, 0.95), hc(H.y, 0.8, 0.85), blob);
        vec2 dir = normalize(hash22(vec2(sd * 13.0, 9.0)) - 0.5);
        float sm = smoothstep(0.1, 1.0, dot(normalize(p + 1e-4), dir)) * smoothstep(0.2, 1.0, d);
        c = mix(c, vec3(0.06), sm * 0.85);
        float ol = smoothstep(1.5 * aa, 0.0, abs(d - 1.0));
        float haloS = d > 1.0 ? sm * exp(-(d - 1.0) * 6.0) * 0.6 : 0.0;
        return vec4(d > 1.0 ? vec3(0.06) : mix(c, ink, ol), max(max(inside, ol), haloS));
    }
    if (m == 5) {   // ferro: glossy black liquid, coloured meniscus, wet highlights
        float rim = smoothstep(0.5, 1.0, d);
        vec3 c = mix(vec3(0.012, 0.012, 0.018), hc(H.x, 0.9, 0.95), pow(rim, 3.0) * 0.9);
        c += hc(H.y, 0.85, 1.0) * 0.22 * smoothstep(0.6, 0.0, length(p - vec2(0.18, -0.22)));
        float spec = smoothstep(0.24, 0.0, length((p - vec2(-0.30, 0.36)) * vec2(1.0, 1.7)));
        c += vec3(1.0) * spec * spec * 0.95 + vec3(1.0) * 0.5 * smoothstep(0.06, 0.0, length(p - vec2(-0.05, 0.5)));
        c += vec3(0.55, 0.7, 1.0) * 0.3 * smoothstep(0.1, 0.0, abs(d - 0.8)) * smoothstep(-0.1, 0.7, -p.y);
        return vec4(c, inside);
    }
    // watercolor: feathered bloom, darker edge, soft centre, small dark dot
    float dd = d + 0.14 * (vnoise(p * 6.0 + sd * 20.0) - 0.5);
    vec3 c = mix(hc(H.y, 0.6, 1.0), hc(H.x, 0.75, 0.95), smoothstep(0.15, 0.7, dd));
    c = mix(c, hc(H.z, 0.9, 0.45), smoothstep(0.14, 0.06, dd));
    c *= 1.0 - 0.3 * smoothstep(0.75, 1.0, dd);
    float a = (1.0 - smoothstep(0.88, 1.0, dd)) * (0.7 + 0.3 * vnoise(p * 14.0 + sd));
    return vec4(c, a);
}

void main(){
    int m = int(uA.x + 0.5);
    float asp = uA.y;
    vec2 q = vec2(vUV.s * asp, vUV.t);
    vec3 col = background(m, q);
    float dyeK = DYE[m] * uC.x;
    if (dyeK > 0.0) {
        vec4 dy = texture(sTD2DInputs[1], vUV.st);
        vec3 dc = dy.rgb / max(dy.a, 1e-3);
        float da = clamp(dy.a, 0.0, 1.0) * dyeK;
        if (dot(BG[m], vec3(0.333)) > 0.5) col *= mix(vec3(1.0), mix(dc, vec3(1.0), 0.25), da);   // paper: pigment stains
        else col = mix(col, dc * 0.55, da * 0.8) + dc * da * 0.12;                                 // dark: ink in liquid
    }
    float px = 1.0 / uTDOutputInfo.res.w;
    int n = int(uA.w);
    for (int i = 0; i < n; i++) {
        vec4 a = texelFetch(sTD2DInputs[0], ivec2(4 * i, 0), 0);
        if (a.w <= 0.001 || a.z <= 0.0) continue;
        float aw = min(a.w, 1.0), gw = max(a.w - 1.0, 0.0);   // alpha above 1 = burst glow
        vec2 dv = q - a.xy;
        if (dot(dv, dv) > a.z * a.z * 5.0) continue;
        vec4 h = texelFetch(sTD2DInputs[0], ivec2(4 * i + 1, 0), 0);
        float br = sin(uA.z * 6.2832 / mix(BREATHE.x, BREATHE.y, fract(h.w * 37.7)) + h.w * 91.0);   // own period and phase
        aw *= 1.0 - 0.10 * uB.z * (0.5 - 0.5 * br);
        vec2 p = dv / (a.z * (1.0 + 0.07 * uB.z * br));
        vec4 g = texelFetch(sTD2DInputs[0], ivec2(4 * i + 2, 0), 0);
        if (g.z > 0.002) {   // stretch toward the magnet: teardrop, longer on the near side
            float al2 = dot(p, g.xy);
            p -= g.xy * al2 * (1.0 - 1.0 / (1.0 + MAGSTRETCH * g.z * (al2 > 0.0 ? 1.6 : 0.5)));
        }
        if (m == 3) p = vec2(p.x * 0.65, p.y * 1.1);
        float ang = atan(p.y, p.x);
        vec2 cd = vec2(cos(ang), sin(ang));
        float tw = uA.z * WOBSPEED;
        float nz = vnoise(cd * 1.3 + h.w * 40.0 + vec2(tw, -tw * 0.7)) + 0.5 * vnoise(cd * 2.9 + h.w * 71.0 - vec2(tw * 1.6, tw)) - 0.75;
        float wob = 1.0 + (m == 3 ? 0.05 : 0.09) * sin(3.0 * ang + h.w * 6.28) * (1.0 - 0.5 * uB.w) + (m == 3 ? 0.14 : 0.24) * uB.w * nz;
        if (m == 5) wob += SPIKE.y * uC.y * g.z * pow(0.5 + 0.5 * cos(SPIKE.x * ang + h.w * 6.28), SPIKE.z);
        float d = length(p) / wob;
        vec4 c = cell(m, p, d, ang, h.xyz, h.w, 1.5 * px / a.z);
        if (gw > 0.0) {
            vec3 hc = hsv2rgb(vec3(h.x, 0.75, 1.0));
            c.rgb = m == 4 ? mix(c.rgb, c.rgb * hc, gw * 0.6) : mix(c.rgb, c.rgb * 0.5 + hc * 0.7, gw * 0.6);
            float halo = gw * 0.5 * (1.0 - smoothstep(0.6, 1.4, length(p)));
            col = m == 4 ? mix(col, col * hc, halo) : (m == 2 ? col + hc * halo * 0.6 : mix(col, hc, halo * 0.6));
        }
        float al = c.a * aw;
        if (m == 4) col = mix(col, col * c.rgb, al);
        else if (m == 2) col = col * (1.0 - al * 0.5) + c.rgb * al;
        else col = mix(col, c.rgb, al);
    }
    fragColor = TDOutputSwizzle(vec4(col, 1.0));
}
'''

GLASS = r'''// Frosted glass in front of the cells: in0 = cells, in1 = soft blur, in2 = wide blur (1/8 res)
// Rough glass scatters each ray in a random direction: wide Gaussian diffusion, a per-pixel jittered
// golden-angle tap pattern (etched grain), slight RGB dispersion, a milky veil and fine film grain.
uniform vec4 uG;   // glass, grain, time, model
uniform vec4 uS;   // aspect, show inputs, mirror
out vec4 fragColor;
''' + HELPERS + r'''
void main(){
    vec2 uv = vUV.st;
    float asp = uS.x;
    vec2 q = vec2(uv.x * asp, uv.y);
    float g = uG.x;
    bool dark = abs(uG.w - 4.0) > 0.5;   // every mode except watercolor sits on a dark base
    vec2 px = 1.0 / uTD2DInfos[1].res.zw;
    vec2 n = vec2(vnoise(q * 2.5 + 3.1), vnoise(q * 2.5 + 7.7)) - 0.5;
    n += 0.35 * (vec2(vnoise(q * 11.0), vnoise(q * 11.0 + 5.0)) - 0.5);
    vec2 off = n * 0.035 * g * vec2(1.0 / asp, 1.0);
    float rot = hash12(gl_FragCoord.xy) * 6.2832;
    float rp = 1.5 + 18.0 * g;
    vec3 soft = vec3(0.0);
    for (int i = 0; i < 8; i++) {
        float a = float(i) * 2.39996 + rot;
        vec2 o = vec2(cos(a), sin(a)) * sqrt((float(i) + 0.5) / 8.0) * rp * px;
        soft.r += texture(sTD2DInputs[1], uv + off * 1.04 + o).r;
        soft.g += texture(sTD2DInputs[1], uv + off + o).g;
        soft.b += texture(sTD2DInputs[1], uv + off * 0.96 + o).b;
    }
    soft /= 8.0;
    vec3 wide = texture(sTD2DInputs[2], uv + off * 1.6).rgb;
    vec3 sharp = texture(sTD2DInputs[0], uv + off * 0.3).rgb;
    vec3 c = mix(sharp, soft, smoothstep(0.0, 0.45, g));
    c = mix(c, wide, 0.85 * smoothstep(0.15, 0.9, g));
    float lum = dot(c, vec3(0.299, 0.587, 0.114));
    c = max(mix(vec3(lum), c, 1.0 + 0.55 * g), 0.0);
    vec2 e = (uv - 0.5) * vec2(1.0, 1.0);
    float edge = smoothstep(0.3, 0.75, length(e));
    vec3 milk = dark ? vec3(0.06, 0.07, 0.10) : vec3(0.96, 0.97, 1.0);
    c = mix(c, milk, g * (0.10 + 0.35 * edge));
    c += (dark ? 0.03 : 0.025) * g * smoothstep(0.2, 1.0, 1.0 - uv.y + 0.3 * uv.x);
    float film = hash12(gl_FragCoord.xy + fract(uG.z * 7.0) * 1000.0) + hash12(gl_FragCoord.xy * 1.37 + fract(uG.z * 3.0) * 500.0) - 1.0;
    float etch = hash12(floor(gl_FragCoord.xy * 0.75)) - 0.5;
    c += (0.65 * film + 0.35 * etch) * uG.y * 0.14 * mix(0.6, 1.0, lum);
    fragColor = TDOutputSwizzle(vec4(clamp(c, 0.0, 1.0), 1.0));
}
'''

PROOF = r'''// Camera proof thumbnail over the glass (Show inputs): in0 = glass, in1 = input 1
uniform vec4 uS;   // aspect, show inputs, mirror
out vec4 fragColor;
''' + HELPERS + r'''
void main(){
    vec3 c = texture(sTD2DInputs[0], vUV.st).rgb;
    if (uS.y > 0.5) {
        vec2 res = uTDOutputInfo.res.zw;
        float Q = res.y * 0.18;
        vec2 t = (gl_FragCoord.xy - vec2(20.0, res.y - Q - 20.0)) / vec2(Q * 1.8, Q);
        if (t.x >= 0.0 && t.y >= 0.0 && t.x <= 1.0 && t.y <= 1.0) {
            vec3 cm = fitCam(t, vec2(Q * 1.8, Q), uTD2DInfos[1].res.zw, uS.z);
            c = cm.z > 0.5 ? texture(sTD2DInputs[1], cm.xy).rgb : vec3(0.05);
        }
    }
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

# ---------------------------------------------------------------- python DATs
PALETTE = r'''# Top-5 hues of the camera (pool) or 2 + 2 from each pool stream (wall) -> palette CHOP, smoothed.
# Pools also fire a colour burst when a new strong hue appears in the camera, at its spot in the frame.
import numpy as np
DEFAULT = (0.58, 0.02, 0.12, 0.80, 0.45)
NEAR, FORGET, HOLD, COOLDOWN = 0.07, 20.0, 3, 5.0
KNOWN = []                        # [hue, last seen] of every hue seen in the last FORGET s
ST = {'armed': False, 'cand': None, 'n': 0, 'last': -1e9}

def hdist(a, b):
    return abs((a - b + 0.5) % 1.0 - 0.5)

def detect(pk, now):
    # a top-3 hue unlike anything seen recently, held for HOLD checks, at most once per COOLDOWN
    new = next((h for h in pk[:3] if all(hdist(h, k[0]) > NEAR for k in KNOWN)), None)
    for h in pk:
        k = next((k for k in KNOWN if hdist(h, k[0]) <= NEAR), None)
        if k is None:
            if ST['armed']:
                continue          # not "known" until it fires (or the first look)
            KNOWN.append([h, now])
        else:
            k[1] = now
    KNOWN[:] = [k for k in KNOWN if now - k[1] < FORGET]
    if not ST['armed']:
        ST['armed'] = bool(pk)
        return None
    if new is None:
        ST['cand'], ST['n'] = None, 0
        return None
    ST['n'] = ST['n'] + 1 if ST['cand'] is not None and hdist(new, ST['cand']) < NEAR else 1
    ST['cand'] = new
    if ST['n'] < HOLD or now - ST['last'] < COOLDOWN:
        return None               # still settling, or wait out the cooldown while it stays new
    KNOWN.append([new, now])
    ST['cand'], ST['n'], ST['last'] = None, 0, now
    return new

def locate(h):
    # centroid of camera pixels with that hue -> pool uv (camera is fitted into the square, mirrored like the proof)
    try:
        a = op('small1').numpyArray()[..., :3]
    except Exception:
        return 0.5, 0.5
    mx = a.max(2); d = mx - a.min(2) + 1e-6
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hh = np.where(mx == r, ((g - b) / d) % 6.0, np.where(mx == g, (b - r) / d + 2.0, (r - g) / d + 4.0)) / 6.0
    m = (np.abs((hh - h + 0.5) % 1.0 - 0.5) < 0.05) & (d > 0.02)
    if m.sum() < 3:
        return 0.5, 0.5
    ys, xs = np.nonzero(m)
    w = d[ys, xs]                 # chroma-weighted, like the histogram, so dim colours still count
    u = ((xs + 0.5) * w).sum() / w.sum() / a.shape[1]; v = ((ys + 0.5) * w).sum() / w.sum() / a.shape[0]
    cam = op('ndi_in1')
    ar = cam.height / max(1, cam.width)
    if ar <= 1.0:
        v = 0.5 + (v - 0.5) * ar
    else:
        u = 0.5 + (u - 0.5) / ar
    if parent().par.Mirror.eval():
        u = 1.0 - u
    return u, v

def peaks(top, k=5, sep=3):
    try:
        a = [float(v) for v in top.numpyArray()[0, :, 0]]
    except Exception:
        return []
    n = len(a)
    if n == 0 or max(a) < 0.002:
        return []
    sm = [0.25 * a[(i - 1) % n] + 0.5 * a[i] + 0.25 * a[(i + 1) % n] for i in range(n)]
    top_v = max(a)
    out = []
    for _ in range(k):
        i = max(range(n), key=lambda j: sm[j])
        if sm[i] <= 0.08 * top_v:
            break
        out.append((i + 0.5) / n)
        for d in range(-sep, sep + 1):
            sm[(i + d) % n] = -1.0
    return out

def hmix(a, b, t):
    d = (b - a + 0.5) % 1.0 - 0.5
    return (a + d * t) % 1.0

def fill(p, k, default):
    if not p:
        return list(default[:k])
    base = p[0]
    extra = [(base + 0.08) % 1.0, (base - 0.08) % 1.0, (base + 0.5) % 1.0, (base + 0.42) % 1.0]
    return (list(p) + extra)[:k]

def onFrameStart(frame):
    if frame % 6:
        return
    has1 = op('cam1').par.index.eval() == 1
    has2 = op('cam2').par.index.eval() == 1
    if parent().par.Role.eval() == 'wall':
        p1 = fill(peaks(op('hist1'), 2) if has1 else [], 2, (DEFAULT[1], DEFAULT[2]))
        p2 = fill(peaks(op('hist2'), 2) if has2 else [], 2, (DEFAULT[0], DEFAULT[3]))
        if abs((p2[0] - p1[0] + 0.5) % 1.0 - 0.5) < 0.12:   # same colour in both pools -> complementary
            p2 = [(h + 0.45) % 1.0 for h in p2]
        tgt = [p1[0], p1[1], p2[0], p2[1], hmix(p1[0], p2[0], 0.5)]
    else:
        pk = peaks(op('hist1')) if has1 else []
        tgt = fill(pk, 5, DEFAULT)
        cp = parent().par
        live = has1 and cp.Burst.eval() > 0 and not cp.Pause.eval() and cp.Speed.eval() > 0
        h = detect(pk, absTime.seconds) if live else None
        if h is not None:
            op('cells_exec').module.burst(h, *locate(h))
    pal = op('palette')
    for i, t in enumerate(tgt):
        p = getattr(pal.par, 'const%dvalue' % i)
        p.val = hmix(p.eval(), t, 0.15)
    return
'''

CELLS_PY = 'CFG = %r\n' % CONFIG + r'''# Cell life: volume -> spawn rate and size; cells grow, drift, pack, fade. TEX feeds the cells Script TOP.
import numpy as np
N = int(CFG['slots'])
rng = np.random.default_rng()
pos = np.zeros((N, 2), 'f4'); vel = np.zeros((N, 2), 'f4')
rad = np.zeros(N, 'f4'); tgt = np.zeros(N, 'f4'); alpha = np.zeros(N, 'f4')
hue = np.zeros((N, 3), 'f4'); seed = np.zeros(N, 'f4'); age = np.zeros(N, 'f4'); glow = np.zeros(N, 'f4')
alive = np.zeros(N, bool); dying = np.zeros(N, bool)
TEX = np.zeros((2, 4 * N, 4), 'f4')   # row 0: 4 texels per cell; row 1: globals (attractor, bubbles)
STAT = {'count': 0, 'cover': 0.0}
mag = np.zeros(N, 'f4')                 # how strongly the magnet holds each cell (0-1, eased)
mdir = np.zeros((N, 2), 'f4')           # unit vector from the cell toward the magnet
MAG = {'pos': np.array([0.5, 0.5], 'f4'), 'snap': -1, 'until': -1e9, 'k': 0.0}
W_POOL = np.array([0.34, 0.24, 0.18, 0.13, 0.11])

def _p(n):
    return getattr(parent().par, n).eval()

def _size():
    # log-normal size factor: many small cells, a few large; scaled down as the colony gets denser
    f = float(np.clip(np.exp(rng.normal(0.0, 0.9 * _p('Sizevar'))), CFG['size_min'], CFG['size_max']))
    return f

def reset():
    alive[:] = False; dying[:] = False; alpha[:] = 0

GAP = 1.18      # collision radius vs drawn radius (covers the wobbly membrane)
BOUNCE = 0.85

def _spawn(wall, asp, side, pal, level):
    free = np.where(~alive)[0]
    if len(free) == 0:
        return
    i = free[0]
    if wall:
        p = np.array([(side * 0.5 + 0.05 + rng.random() * 0.4) * asp, -0.1], 'f4')
    else:
        c = (rng.random((int(CFG['place_tries']), 2)) * 0.9 + 0.05).astype('f4')
        if alive.any():
            gap = np.min(np.linalg.norm(c[:, None, :] - pos[alive][None], axis=2) - rad[alive][None], axis=1)
            p = c[int(np.argmax(gap))]
        else:
            p = c[0]
    pos[i] = p; vel[i] = 0
    tgt[i] = _p('Cellsize') * _size() * (0.75 + 0.9 * level) * (1.6 if wall else 1.0) / np.sqrt(max(0.3, _p('Density')))
    rad[i] = tgt[i] * 0.04
    if wall:
        k = rng.permutation([0, 1, 4] if side == 0 else [2, 3, 4])
    else:
        k = rng.choice(5, 3, replace=False, p=W_POOL)
    hue[i] = [pal[k[0]], pal[k[1]], pal[k[2]]]
    seed[i] = rng.random(); age[i] = 0; alpha[i] = 0; glow[i] = 0; mag[i] = 0
    alive[i] = True; dying[i] = False
    MAG['snap'] = int(i); MAG['until'] = absTime.seconds + CFG['magnet_snap_secs']

def burst(h, x, y):
    # a cluster of new cells in the camera's new colour, blooming outward from (x, y)
    k = int(_p('Burst'))
    if _p('Role') == 'wall' or k <= 0 or _p('Pause') or _p('Speed') <= 0:
        return
    for i in np.where(~alive)[0][:k]:
        a = rng.random() * 6.2832; r = 0.03 + 0.12 * np.sqrt(rng.random())
        pos[i] = [min(0.95, max(0.05, x + r * np.cos(a))), min(0.95, max(0.05, y + r * np.sin(a)))]
        vel[i] = [0.0007 * np.cos(a), 0.0007 * np.sin(a)]
        tgt[i] = _p('Cellsize') * max(1.0, _size()) / np.sqrt(max(0.3, _p('Density'))) * 1.3
        rad[i] = tgt[i] * 0.5
        hue[i] = (h + rng.normal(0.0, 0.02, 3)) % 1.0
        seed[i] = rng.random(); age[i] = 0; alpha[i] = 0.3; glow[i] = 1.0
        alive[i] = True; dying[i] = False

def onFrameStart(frame):
    wall = _p('Role') == 'wall'
    asp = 4.0 if wall else 1.0
    speed = 0.0 if _p('Pause') else _p('Speed')
    l = op('level1')
    level = 0.0 if wall or not l.numChans else float(min(1.0, max(0.0, l[0].eval())))
    pal = [op('palette')[i].eval() for i in range(5)]
    maxn = int(min(N, max(1, _p('Cellcount') * _p('Density'))))
    n = int(alive.sum())
    if wall:
        for side, cam in ((0, 'cam1'), (1, 'cam2')):
            rate = _p('Audioseed') * (0.06 if op(cam).par.index.eval() == 1 else 0.01)
            if n < maxn and rng.random() < rate * speed:
                _spawn(True, asp, side, pal, 0.3)
                n += 1
    else:
        live = np.where(alive & ~dying)[0]
        rate = _p('Audioseed') * (0.008 + 0.35 * level) if n >= 6 else 0.2
        if rng.random() < rate * speed:
            if len(live) >= maxn:
                if len(live):
                    dying[live[np.argmax(age[live])]] = True
            else:
                _spawn(False, asp, 0, pal, level)
    live = np.where(alive & ~dying)[0]
    if len(live) > maxn:
        dying[live[np.argsort(-age[live])[:len(live) - maxn]]] = True
    idx = np.where(alive)[0]
    if len(idx):
        P = pos[idx].copy(); R = rad[idx].copy(); V = vel[idx].copy()
        t = absTime.seconds
        flow = np.stack([np.sin(seed[idx] * 12.9 + t * 0.03 + P[:, 1] * 2.0),
                         np.cos(seed[idx] * 7.3 + t * 0.025 + P[:, 0] * 2.0)], 1)
        V = V * (1.0 - 0.015 * speed) + flow * 0.000006 * (0.3 + _p('Swirl')) * speed
        ds, dt = CFG['drift_scale'], t * CFG['drift_speed']     # one shared current: neighbours move together
        cur = np.stack([np.sin(P[:, 1] * ds + dt) + 0.6 * np.sin(P[:, 0] * ds * 0.7 - dt * 1.3 + 1.7),
                        np.cos(P[:, 0] * ds - dt * 0.8) + 0.6 * np.cos(P[:, 1] * ds * 0.6 + dt * 1.1 + 4.2)], 1)
        V += cur * 0.000008 * _p('Drift') * speed
        if speed > 0 and len(idx) > 1:                          # soft repulsion before contact
            d = P[:, None, :] - P[None, :, :]
            dist = np.linalg.norm(d, axis=2) + 1e-6
            reach = (R[:, None] + R[None, :]) * GAP * CFG['repel_range']
            push = np.clip(1.0 - dist / reach, 0, None)
            np.fill_diagonal(push, 0)
            V += (d / dist[..., None] * push[..., None]).sum(1) * CFG['repel_force'] * speed
        if wall:
            V[:, 1] += 0.000004 * (0.2 + _p('Gravity')) * speed
        mk = CFG['magnet'].get(parent().par.Model.eval(), 0.0) * _p('Magnet')
        MAG['k'] = mk
        if mk > 0:
            if t < MAG['until'] and alive[MAG['snap']]:
                goal = pos[MAG['snap']]
            else:
                w = t * CFG['magnet_wander']
                goal = np.array([asp * (0.5 + 0.36 * np.sin(w * 1.0 + 1.3) + 0.08 * np.sin(w * 3.1)),
                                 0.5 + 0.36 * np.sin(w * 1.37) + 0.08 * np.cos(w * 2.3)], 'f4')
            MAG['pos'] += (goal - MAG['pos']) * min(1.0, 0.03 * max(speed, 0.2))
            dm = MAG['pos'][None, :] - P
            dl = np.linalg.norm(dm, axis=1) + 1e-6
            near = np.clip(1.0 - dl / max(0.02, _p('Magnetradius')), 0, 1) ** 1.5 * min(1.0, mk)
            V += dm / dl[:, None] * (near * np.minimum(1.0, dl / (R + 1e-6)))[:, None] * CFG['magnet_pull'] * mk * speed
            mag[idx] += (near - mag[idx]) * 0.05
            mdir[idx] = dm / dl[:, None]
        else:
            mag[idx] *= 0.95
        sp = np.linalg.norm(V, axis=1, keepdims=True) + 1e-9
        V *= np.minimum(1.0, 0.001 / sp)
        P += V * speed
        gap = GAP / 0.65 if parent().par.Model.eval() == 'pebble' else GAP   # pebble is drawn 1/0.65 wider
        touch = np.zeros(len(idx), bool)
        for _ in range(4 if speed > 0 else 0):
            d = P[:, None, :] - P[None, :, :]
            dist = np.linalg.norm(d, axis=2) + 1e-6
            nrm = d / dist[..., None]
            ov = np.clip((R[:, None] + R[None, :]) * gap - dist, 0, None)
            np.fill_diagonal(ov, 0)
            hit = ov > 0
            if not hit.any():
                break
            touch |= hit.any(1)
            P += (nrm * ov[..., None]).sum(1) * 0.5
            rv = ((V[:, None, :] - V[None, :, :]) * nrm).sum(2)
            imp = np.where(hit & (rv < 0), -rv * (1.0 + BOUNCE) * 0.5, 0.0)
            V += (nrm * imp[..., None]).sum(1)
        lo = R * gap; hi = asp - R * gap
        V[:, 0] = np.where(P[:, 0] < lo, np.abs(V[:, 0]) * BOUNCE, np.where(P[:, 0] > hi, -np.abs(V[:, 0]) * BOUNCE, V[:, 0]))
        P[:, 0] = np.clip(P[:, 0], lo, np.maximum(lo, hi))
        if wall:
            dying[idx[P[:, 1] - R > 1.0]] = True
        else:
            hi = 1.0 - R * gap
            V[:, 1] = np.where(P[:, 1] < lo, np.abs(V[:, 1]) * BOUNCE, np.where(P[:, 1] > hi, -np.abs(V[:, 1]) * BOUNCE, V[:, 1]))
            P[:, 1] = np.clip(P[:, 1], lo, np.maximum(lo, hi))
        R = np.where(touch, R * (1.0 - 0.002 * speed), R + (tgt[idx] - R) * CFG['grow_rate'] * speed)
        pos[idx] = P; vel[idx] = V; rad[idx] = R
        old = idx[age[idx] > 6.0]            # colour tide: settled cells drift to the nearest current camera hue
        if len(old) and speed > 0:
            d = (np.array(pal, 'f4')[None, None, :] - hue[old][:, :, None] + 0.5) % 1.0 - 0.5
            near = np.take_along_axis(d, np.abs(d).argmin(2)[..., None], 2)[..., 0]
            hue[old] = (hue[old] + near * 0.004 * speed) % 1.0
        glow[idx] = np.maximum(0.0, glow[idx] - 0.006 * speed)
        age[idx] += speed / 60.0
        alpha[idx] = np.where(dying[idx], alpha[idx] - 0.01 * speed, np.minimum(1.0, alpha[idx] + 0.02 * speed))
        gone = idx[dying[idx] & (alpha[idx] <= 0)]
        alive[gone] = False; dying[gone] = False
    a = np.where(alive, np.clip(alpha, 0, 1), 0)
    TEX[0, 0::4, 0] = pos[:, 0]; TEX[0, 0::4, 1] = pos[:, 1]; TEX[0, 0::4, 2] = rad; TEX[0, 0::4, 3] = a + np.where(a > 0, glow, 0)
    TEX[0, 1::4, 0:3] = hue; TEX[0, 1::4, 3] = seed
    TEX[0, 2::4, 0:2] = mdir; TEX[0, 2::4, 2] = mag
    TEX[1, 0, 0:2] = MAG['pos']; TEX[1, 0, 2] = MAG['k']
    STAT['count'] = int(alive.sum())
    STAT['cover'] = float((np.pi * rad ** 2 * a).sum() / asp)
    op('cells').cook(force=True)
    return
'''

CELLS_TOP = r'''def onSetupParameters(scriptOp):
    return

def onCook(scriptOp):
    scriptOp.copyNumpyArray(op('cells_exec').module.TEX)
    return
'''

RESET = r'''def _reset():
    op('cells_exec').module.reset()
    op('dye_fb').par.resetpulse.pulse()   # clear the fluid dye too

def onPulse(par):
    if par.name == 'Reset':
        _reset()
    return

def onValueChange(par, prev):
    if par.name == 'Role':
        _reset()
    return
'''

LOGGER = r'''# Writes what the engine sees into NODE's app log (via the template's Log()).
_last = {}

def _log(msg):
    o = parent()
    while o is not None:
        f = getattr(o, 'Log', None)
        if callable(f):
            try:
                f(msg)
            except Exception:
                pass
            return
        o = o.parent()
    print(msg)

def onStart():
    _log('[bio] started')
    return

def onFrameStart(frame):
    if frame % 60:
        return
    try:
        r = op('../resolution')
        n1, n2 = op('ndi_in1'), op('ndi_in2')
        pal = op('palette')
        state = {
            'role': parent().par.Role.eval(),
            'model': parent().par.Model.eval(),
            'resolution': '%dx%d' % (r[0].eval(), r[1].eval()),
            'ndi_sources': ', '.join(n1.par.name.menuNames) or 'none found',
            'ndi_in1': '%s %dx%d' % (n1.par.name.eval() or '-', n1.width, n1.height),
            'ndi_in2': '%s %dx%d' % (n2.par.name.eval() or '-', n2.width, n2.height),
            'ndi_out': op('ndi_out').par.name.eval() if op('ndi_out').par.active.eval() else 'off',
            'osc': 'port %d, %d channels' % (int(parent().par.Oscport.eval()), op('osc_in').numChans),
            'palette': ' '.join('%.2f' % pal[i].eval() for i in range(5)),
        }
        for k, v in state.items():
            if k == 'palette' and frame % 600:
                continue
            if _last.get(k) != v:
                _last[k] = v
                _log('[bio] %s: %s' % (k, v))
    except Exception as e:
        _log('[bio] logger error: %s' % e)
    return
'''

# ================================================================ build ca
cc = op('/template/custom_content')
old = cc.op('ca')
keep = {}
if old is not None:
    for n in ('Ndiextraips', 'Oscport', 'Ndisource1', 'Ndisource2', 'Role', 'Model', 'Cloudurl'):
        if hasattr(old.par, n):
            keep[n] = getattr(old.par, n).eval()
    old.destroy()

# Vercel kiosk: every pool/wall polls the hosted panel itself and maps the visitor faders onto safe ranges
CLOUD_URL = 'https://node-kiosk.vercel.app'
CLOUD_EXEC = r'''import time
def onFrameStart(frame):
    m = parent()
    url = m.par.Cloudurl.eval().strip().rstrip('/')
    wait = 5 if m.fetch('cloud_busy', False) else 2.0
    if not url or time.time() - m.fetch('cloud_sent', 0) < wait:
        return
    if url != m.fetch('cloud_url', None):  # new panel: take its whole state on first contact
        m.store('cloud_url', url)
        m.unstore('cloud_init')
    q = ''
    if m.par.Role.eval() == 'pool1':  # one pool reports colours + mic level for the panel preview
        try:
            q = '&pal=' + ','.join('%.3f' % c.eval() for c in op('palette').chans())
            q += '&lvl=%.3f' % op('level1')[0].eval()
        except Exception:
            pass
    m.store('cloud_busy', True)
    m.store('cloud_sent', time.time())
    op('cloud_web').request(url + '/api/k?a=poll' + q, 'GET')
    return
'''
CLOUD_CB = r'''import json
VIS = {'Energy': [('Speed', 0.3, 1.0), ('Swirl', 0.2, 0.8), ('Gravity', 0.3, 0.8)],
       'Bloom': [('Cellsize', 0.07, 0.16), ('Cellcount', 24, 56)],
       'Frost': [('Glass', 0.15, 0.75), ('Grain', 0.3, 0.7)],
       'Voice': [('Audioseed', 0.3, 1.0), ('Audiogain', 4.0, 16.0)]}

def apply(name, value):
    c = parent()
    if name == 'Model':
        p = c.par.Model
        p.menuIndex = min(max(int(float(value)), 0), len(p.menuNames) - 1)
        return
    t = min(max(float(value), 0.0), 1.0)
    for par, lo, hi in VIS.get(name, ()):
        p = getattr(c.par, par)
        v = lo + (hi - lo) * t
        p.val = int(round(v)) if p.style == 'Int' else v

def onResponse(webClientDAT, statusCode, headerDict, data, id):
    m = parent()
    m.store('cloud_busy', False)
    try:
        j = json.loads(data.decode() if isinstance(data, (bytes, bytearray)) else data)
        seq = int(j['seq'])
    except Exception:
        return
    prev = m.fetch('cloud_seq', 0) or 0
    first = not m.fetch('cloud_init', False) or seq < prev  # seq going back = relay restarted
    m.store('cloud_seq', seq)
    m.store('cloud_init', True)
    # first contact: take the whole panel state; afterwards only fields written since the last poll
    fseq = j.get('fseq') or {}
    for n in ['Model'] + list(VIS):
        if n in j and (first or fseq.get(n, 0) > prev):
            apply(n, j[n])
    return
def onConnect(webClientDAT, id):
    return
def onDisconnect(webClientDAT, id):
    return
'''

MODELS = list(MODES)
ca = place(cc.create(td.baseCOMP, 'ca'), 0, 2)
ca.color = (0.15, 0.45, 0.35)
ip = ca.appendCustomPage('Setup')
addmenu(ip, 'Role', 'Role', ['pool1', 'pool2', 'wall'], ['LED pool 1', 'LED pool 2', 'Projector wall'],
        keep.get('Role') if keep.get('Role') in ('pool1', 'pool2', 'wall') else 'pool1')
addstr(ip, 'Ndisource1', 'NDI source 1 contains (pool: camera, wall: pool 1)', keep.get('Ndisource1', 'iPad'))
addstr(ip, 'Ndisource2', 'NDI source 2 contains (wall: pool 2)', keep.get('Ndisource2', 'NODE_POOL2'))
addstr(ip, 'Ndiextraips', 'NDI extra IPs (sender IPs)', keep.get('Ndiextraips', ''))
addnum(ip, 'int', 'Oscport', 'OSC in port', int(keep.get('Oscport', 7001)), 1024, 65535)
addtog(ip, 'Mirror', 'Mirror camera', True)
addstr(ip, 'Cloudurl', 'Kiosk panel URL (empty = off)', keep.get('Cloudurl', CLOUD_URL))
lk = ca.appendCustomPage('Look')
addmenu(lk, 'Model', 'Model', MODELS, ['%d %s' % (i + 1, m.capitalize()) for i, m in enumerate(MODES)],
        keep.get('Model') if keep.get('Model') in MODELS else 'ink')
addnum(lk, 'float', 'Glass', 'Frosted glass', 0.55, 0, 1)
addnum(lk, 'float', 'Wallglass', 'Wall: share of the frost', 0.3, 0, 1)
tn = ca.appendCustomPage('Tune')
addnum(tn, 'float', 'Bggrain', 'Background grain', CONFIG['bg_grain'], 0, 1)
addnum(tn, 'float', 'Bgtexture', 'Background texture', CONFIG['bg_texture'], 0, 1)
addnum(tn, 'float', 'Density', 'Colony density (x Max cells)', CONFIG['density'], 0.5, 4)
addnum(tn, 'float', 'Sizevar', 'Size variation', CONFIG['size_var'], 0, 1)
addnum(tn, 'float', 'Breathe', 'Breathing', CONFIG['breathe'], 0, 1)
addnum(tn, 'float', 'Wobble', 'Edge wobble', CONFIG['wobble'], 0, 1)
addnum(tn, 'float', 'Drift', 'Colony drift', CONFIG['drift'], 0, 1)
addnum(tn, 'float', 'Dye', 'Fluid dye amount', CONFIG['dye_amount'], 0, 1)
addnum(tn, 'float', 'Dyeflow', 'Fluid dye flow', CONFIG['dye_flow'], 0, 3)
addnum(tn, 'float', 'Magnet', 'Magnet strength', CONFIG['magnet_amount'], 0, 2)
addnum(tn, 'float', 'Magnetradius', 'Magnet radius', CONFIG['magnet_radius'], 0.05, 1)
addnum(tn, 'float', 'Spikes', 'Ferro spike length', CONFIG['spikes'], 0, 2)
addnum(lk, 'float', 'Grain', 'Grain', 0.5, 0, 1)
addnum(lk, 'int', 'Cellcount', 'Max cells', 40, 1, 96)
addnum(lk, 'float', 'Cellsize', 'Cell size', 0.11, 0.02, 0.3)
addnum(lk, 'int', 'Burst', 'Colour burst cells (0 = off)', 16, 0, 24)
add_controls(ca)
ca.par.Showinputs.default = ca.par.Showinputs.val = False

C = 'parent().par.'
ROLE = "(1 if %sRole.eval() == 'wall' else 0)" % C
ASP = "(4.0 if %sRole.eval() == 'wall' else 1.0)" % C
GLASSV = "(%sGlass * (%sWallglass if %sRole.eval() == 'wall' else 1.0))" % (C, C, C)   # the wall keeps cells crisp

def cdat(name, text, x, y, optype=td.textDAT):
    d = place(ca.create(optype, name), x, y)
    d.text = text
    return d

hist_frag = cdat('hist_frag', HIST, 0, -1)
cells_frag = cdat('cells_frag', CELLS_GLSL, 1, -1)
dye_frag = cdat('dye_frag', DYE_GLSL, 1, -3)
glass_frag = cdat('glass_frag', GLASS, 2, -1)
proof_frag = cdat('proof_frag', PROOF, 3, -1)
cells_cb = cdat('cells_script', CELLS_TOP, 3, -1)
pick = cdat('ndi_pick', NDI_PICK, 0, -2, td.executeDAT); P(pick, 'framestart', True)
palx = cdat('palette_exec', PALETTE, 1, -2, td.executeDAT); P(palx, 'framestart', True)
cx = cdat('cells_exec', CELLS_PY, 2, -2, td.executeDAT); P(cx, 'framestart', True)
lg = cdat('logger', LOGGER, 3, -2, td.executeDAT); P(lg, 'start', True); P(lg, 'framestart', True)

pal = place(ca.create(td.constantCHOP, 'palette'), 4, -2)
for i, v in enumerate((0.58, 0.02, 0.12, 0.80, 0.45)):
    P(pal, 'const%dname' % i, 'h%d' % (i + 1)); P(pal, 'const%dvalue' % i, v)

# ---- inputs
cams, levels = [], []
for k in (1, 2):
    row = 0 if k == 1 else 3
    n = place(ca.create(td.ndiinTOP, 'ndi_in%d' % k), 0, row)
    P(n, 'extraips', expr=C + 'Ndiextraips')
    if k == 2:
        P(n, 'active', expr=ROLE + ' == 1')
    blk = place(ca.create(td.constantTOP, 'no_signal%d' % k), 0, row + 1)
    res(blk, 1280, 720)
    for ch in ('colorr', 'colorg', 'colorb'):
        P(blk, ch, 0.0)
    cam = place(ca.create(td.switchTOP, 'cam%d' % k), 1, row)
    wire(cam, blk, n)
    P(cam, 'index', expr="1 if (op('ndi_in%d').width > 160 and not op('ndi_in%d').errors()) else 0" % (k, k))
    small = place(ca.create(td.resolutionTOP, 'small%d' % k), 2, row); wire(small, cam); res(small, 64, 36)
    hist = place(ca.create(td.glslTOP, 'hist%d' % k), 3, row); wire(hist, small)
    P(hist, 'pixeldat', hist_frag.name); res(hist, 36, 1); M(hist, 'format', ['rgba32float'])
    au = place(ca.create(td.audiondiCHOP, 'ndi_audio%d' % k), 0, row + 2)
    P(au, 'ndiintop', n.name)
    rms = place(ca.create(td.analyzeCHOP, 'rms%d' % k), 1, row + 2); wire(rms, au)
    M(rms, 'function', ['rmspower', 'rms'])
    lag = place(ca.create(td.lagCHOP, 'lag%d' % k), 2, row + 2); wire(lag, rms)
    P(lag, 'lag1', 0.0); P(lag, 'lag2', 0.25)
    lvl = place(ca.create(td.mathCHOP, 'level%d' % k), 3, row + 2); wire(lvl, lag)
    P(lvl, 'gain', expr=C + 'Audiogain')
    cams.append(cam)

# ---- cells -> frosted glass
data = place(ca.create(td.scriptTOP, 'cells'), 5, 0)
P(data, 'callbacks', cells_cb.name); M(data, 'format', ['rgba32float'])
DYEON = "(1 if %sDye > 0 and %r[%sModel.menuIndex] > 0 else 0)" % (C, [CONFIG['dye'][m] for m in MODES], C)
dz = place(ca.create(td.constantTOP, 'dye_zero'), 5, 2); res(dz, 8, 8); M(dz, 'format', ['rgba16float'])
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
    P(dz, ch, 0)
dfb = place(ca.create(td.feedbackTOP, 'dye_fb'), 5, 3); wire(dfb, dz)
dy = place(ca.create(td.glslTOP, 'dye'), 6, 3); wire(dy, dfb, data)
P(dy, 'pixeldat', dye_frag.name); M(dy, 'format', ['rgba16float']); M(dy, 'inputfiltertype', ['linear']); M(dy, 'inputextenduv', ['hold'])
res(dy, "int(%d * %s) if %s else 8" % (CONFIG['dye_res'], ASP, DYEON), "%d if %s else 8" % (CONFIG['dye_res'], DYEON))
uniforms(dy, [('uD', [ASP, 'absTime.seconds', CONFIG['dye_emit'], C + 'Dyeflow']),
              ('uE', [CONFIG['dye_decay'], CONFIG['slots'], '0.0 if %sPause else float(%sSpeed)' % (C, C), DYEON])])
P(dfb, 'top', dy.name)
cg = place(ca.create(td.glslTOP, 'cells_render'), 6, 0); wire(cg, data, dy)
P(cg, 'pixeldat', cells_frag.name); M(cg, 'format', ['rgba8fixed'])
res(cg, "max(1, int(op('../resolution')[0] / 2))", "max(1, int(op('../resolution')[1] / 2))")
uniforms(cg, [('uA', [C + 'Model.menuIndex', ASP, 'absTime.seconds', CONFIG['slots']]),
              ('uB', [C + 'Bggrain', C + 'Bgtexture', C + 'Breathe', C + 'Wobble']),
              ('uC', [C + 'Dye', C + 'Spikes', 0, 0])])
bl = place(ca.create(td.blurTOP, 'glass_blur'), 7, 1); wire(bl, cg); P(bl, 'size', expr='2 + 18 * ' + GLASSV)
ds = place(ca.create(td.resolutionTOP, 'glass_small'), 7, 2); wire(ds, cg)
res(ds, "max(1, int(op('../resolution')[0] / 8))", "max(1, int(op('../resolution')[1] / 8))")
bw = place(ca.create(td.blurTOP, 'glass_wide'), 7, 3); wire(bw, ds); P(bw, 'size', expr='3 + 40 * ' + GLASSV)
for b in (bl, bw):
    M(b, 'extend', ['mirror'])
gl = place(ca.create(td.glslTOP, 'glass'), 8, 0); wire(gl, cg, bl, bw)
P(gl, 'pixeldat', glass_frag.name); M(gl, 'format', ['rgba8fixed']); M(gl, 'inputfiltertype', ['linear']); M(gl, 'inputextenduv', ['mirror'])
res(gl, "op('../resolution')[0]", "op('../resolution')[1]")
uniforms(gl, [('uG', [GLASSV, C + 'Grain', 'absTime.seconds', C + 'Model.menuIndex']),
              ('uS', [ASP, 'float(%sShowinputs.eval())' % C, 'float(%sMirror.eval())' % C])])
pr = place(ca.create(td.glslTOP, 'proof'), 8, -1); wire(pr, gl, cams[0])
P(pr, 'pixeldat', proof_frag.name); M(pr, 'format', ['rgba8fixed'])
res(pr, "op('../resolution')[0]", "op('../resolution')[1]")
uniforms(pr, [('uS', [ASP, 'float(%sShowinputs.eval())' % C, 'float(%sMirror.eval())' % C])])
out_top = place(ca.create(td.outTOP, 'out1'), 9, 0); wire(out_top, pr)

nsm = place(ca.create(td.resolutionTOP, 'ndi_small'), 9, 1); wire(nsm, pr); res(nsm, 800, 800)
no = place(ca.create(td.ndioutTOP, 'ndi_out'), 10, 1); wire(no, nsm)
P(no, 'name', expr="'NODE_POOL1' if %sRole.eval() == 'pool1' else 'NODE_POOL2'" % C)
P(no, 'active', expr=ROLE + ' == 0')

# ---- generative drone (cell coverage -> loudness)
drones = []
for side, freq, col in (('l', 110.0, 0), ('r', 82.41, 1)):
    o = place(ca.create(td.audiooscillatorCHOP, 'drone_' + side), 5, 4 + col)
    M(o, 'wavetype', ['sin'])
    P(o, 'frequency', freq)
    P(o, 'amp', expr="min(1.0, op('cells_exec').module.STAT['cover'] * 2.0) * %sVolume.eval() * 0.3" % C)
    drones.append(o)
ren_l = place(ca.create(td.renameCHOP, 'drone_l_ch'), 6, 4); wire(ren_l, drones[0])
P(ren_l, 'renamefrom', '*'); P(ren_l, 'renameto', 'chan1')
ren = place(ca.create(td.renameCHOP, 'drone_r_ch'), 6, 5); wire(ren, drones[1])
P(ren, 'renamefrom', '*'); P(ren, 'renameto', 'chan2')
mrg = place(ca.create(td.mergeCHOP, 'drone'), 7, 4); wire(mrg, ren_l, ren)
out_chop = place(ca.create(td.outCHOP, 'out2'), 8, 4); wire(out_chop, mrg)

# ---- OSC in + reset
osc_in = place(ca.create(td.oscinCHOP, 'osc_in'), 0, 7)
P(osc_in, 'port', expr=C + 'Oscport')
oe = cdat('osc_exec', OSC_RAW, 1, 7, td.chopexecuteDAT)
P(oe, 'chop', osc_in.name)
for t in ('offtoon', 'whileon', 'ontooff', 'whileoff'):
    P(oe, t, False)
P(oe, 'valuechange', True)
pe = cdat('reset_exec', RESET, 2, 7, td.parameterexecuteDAT)
P(pe, 'op', '..'); P(pe, 'pars', 'Reset Role'); P(pe, 'onpulse', True); P(pe, 'valuechange', True); P(pe, 'custom', True)

ccb = cdat('cloud_cb', CLOUD_CB, 3, 7)
wc = place(ca.create(td.webclientDAT, 'cloud_web'), 4, 7); P(wc, 'callbacks', ccb.name)
cex = cdat('cloud_exec', CLOUD_EXEC, 5, 7, td.executeDAT); P(cex, 'framestart', True)
for k in ('cloud_busy', 'cloud_sent', 'cloud_seq', 'cloud_init', 'cloud_url'):
    ca.unstore(k)

for c in ca.outputConnectors:
    try:
        tgt = cc.op('out1') if c.outOP.isTOP else cc.op('out2')
        c.connect(tgt.inputConnectors[0])
    except Exception as e:
        WARN.append('connect %s: %s' % (c, e))

print('[v6] built', ca.path, 'role', ca.par.Role.eval(), 'model', ca.par.Model.eval())
print('[v6] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
