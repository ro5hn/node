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

# Controls shared by OSC clients and the .tox (same names = OSC addresses)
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


# Kiosk god-mode fields: name -> (minimum, maximum, file default, kind).
GOD = {
    'Speed': (0, 1, 1.0, 'f'),
    'Swirl': (0, 1, 0.5, 'f'),
    'Gravity': (0, 1, 0.5, 'f'),
    'Audiogain': (0, 40, 8.0, 'f'),
    'Audioseed': (0, 1, 0.6, 'f'),
    'Volume': (0, 1, 0.3, 'f'),
    'Pause': (0, 1, 0, 't'),
    'Showinputs': (0, 1, 0, 't'),
    'Cellsize': (0.02, 0.3, 0.11, 'f'),
    'Cellcount': (1, 96, 40, 'i'),
    'Burst': (0, 24, 16, 'i'),
    'Glass': (0, 1, 0.55, 'f'),
    'Wallglass': (0, 1, 0.3, 'f'),
    'Grain': (0, 1, 0.5, 'f'),
    'Frostscale': (0, 1, 0.35, 'f'),
    'Vorticity': (0, 1, 0.18, 'f'),
    'Ambient': (0, 2, 0.5, 'f'),
    'Dyefade': (0, 0.01, 0.0025, 'f'),
    'Maxdensity': (0.2, 2, 1.0, 'f'),
    'Gloss': (0, 1, 0.7, 'f'),
    'Detail': (0, 1, 0.6, 'f'),
    'Palsnap': (0, 1, 1, 't'),
    'Magnetforce': (0, 10, 1.2, 'f'),
    'Magnetradius': (0.03, 1, 0.22, 'f'),
    'Bggrain': (0, 1, 0.6, 'f'),
    'Bgtexture': (0, 1, 0.7, 'f'),
}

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


NDI_PICK = r'''# Keeps ndi_in1 / ndi_in2 on the sources named in Ndisource1 / Ndisource2,
# and reconnects when a stream drops or freezes (iPad locked, Wi-Fi blip, sender renamed)
LAST, RETRY = {}, {}

def _frozen(k, n):
    s = op('small%d' % k)
    if s is None or not n.par.active.eval() or not n.par.name.eval():
        LAST.pop(k, None)
        return False
    try:
        h = hash(s.numpyArray().tobytes())
    except Exception:
        return False
    prev, cnt = LAST.get(k, (None, 0))
    cnt = cnt + 1 if h == prev else 0
    LAST[k] = (h, cnt)
    if cnt >= 10 and absTime.seconds - RETRY.get(k, -1e9) > 60:   # identical image for 5 s; retry at most once a minute
        RETRY[k] = absTime.seconds
        return True
    return False

def _pick(k, n, want):
    want = want.lower()
    if not want:
        return
    cur = str(n.par.name.eval())
    names = n.par.name.menuNames
    if _frozen(k, n):
        n.par.name = ''                       # drop it; the next check picks it up again
        return
    if want in cur.lower() and n.width > 160 and cur in names:
        return
    for mn in names:
        if want in mn.lower():
            if cur != mn:
                n.par.name = mn
            return
    if cur and want not in cur.lower():
        n.par.name = ''                       # never show some other sender's camera

def onFrameStart(frame):
    if frame % 30:
        return
    _pick(1, op('ndi_in1'), parent().par.Ndisource1.eval())
    _pick(2, op('ndi_in2'), parent().par.Ndisource2.eval())
    return
'''

OSC_RAW = r'''# Generic OSC parameter control: address = control name, value = real value
def onValueChange(channel, sampleIndex, val, prev):
    name = channel.name.split('/')[-1]
    if not name:
        return
    key = name[:1].upper() + name[1:].lower()
    p = getattr(parent().par, key, None)
    if p is None or key in ('Role', 'Ndisource1', 'Ndisource2', 'Oscport', 'Audiohost', 'Audioport'):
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
# Values marked "Tune" are also live parameters on the Tune page of each .tox (the value here is the default).
CONFIG = {
    # background base colour per style mode (dark by default, watercolor keeps warm paper)
    'bg': {'ink': (0.030, 0.040, 0.070), 'section': (0.055, 0.030, 0.060), 'fluoro': (0.006, 0.008, 0.018),
           'pebble': (0.085, 0.095, 0.110), 'watercolor': (0.950, 0.920, 0.850), 'ferro': (0.022, 0.028, 0.045)},
    'bg_grain': 0.6,          # Tune: fine grain in the empty space
    'bg_texture': 0.7,        # Tune: mottling / veins / paper fibres
    # fluid simulation (stable fluids: advection, pressure solve, vorticity confinement)
    'sim_res': 512,           # Tune: simulation height in pixels (width follows the aspect)
    'pressure_iters': 16,     # Jacobi iterations per frame
    'vorticity': 0.18,        # Tune: swirl kept alive by vorticity confinement (x the panel's Swirl)
    'vel_fade': 0.006,        # share of the velocity lost per frame
    'ambient': 0.5,           # Tune: gentle currents so the fluid never stops
    'dye_fade': 0.0025,       # Tune: share of the dye lost per frame (very slow)
    'max_density': 1.0,       # Tune: cap on dye density
    'gloss': 0.7,             # Tune: wet specular highlights
    'detail': 0.6,            # Tune: fine detail added on top of the simulation
    'frost_scale': 0.35,      # Tune: how much of the panel's Frost reaches the glass pass (the liquid stays sharp)
    # ink drops
    'drop_size': 0.085,       # radius of a drop in screen heights (x the panel's Cell size / 0.11)
    'drop_frames': 55,        # how long a drop keeps injecting ink
    'drop_force': 2.2,        # splash impulse
    'drop_rate': 0.0025,      # ambient drops per frame at silence (x Audioseed, x Max cells / 40)
    'drop_rate_audio': 0.10,  # extra drops per frame at full volume
    'max_drops': 6,           # drops injecting at once
    # Audio: subtract the room floor, map spectrum to tone, and detect transients
    'audio': {
        'room_secs': 25.0, 'room_reject': 1.0,
        'tone_lo': 0.03, 'tone_hi': 0.35, 'tone_smooth': 0.5,
        'hit_ratio': 1.8, 'hit_min': 0.08, 'hit_cooldown': 0.25,
        'hit_env_secs': 0.3,
        'hit_drops': 3, 'hit_pulse': 0.18, 'hit_decay': 0.35,
        'tone_size': 0.5, 'tone_lobes': 4.0, 'tone_wobble': 1.0,
        'audio_send_hz': 30,
    },
    # autonomous attractor: wanders through the field and pauses on newborn cells
    'magnet': {'ink': 0.0, 'section': 0.0, 'fluoro': 0.0, 'pebble': 0.0, 'watercolor': 0.0, 'ferro': 1.0},  # strength by style
    'magnet_wander': 0.05,    # wander speed
    'magnet_snap_secs': 4.0,  # seconds spent on a newborn cell
    'magnet_force': 1.2,      # Tune: pull of the attractor on the fluid
    'magnet_radius': 0.22,    # Tune: reach of the attractor in screen heights
    # wall never empty: seeded on startup, then always some ink flowing in
    'wall_seed_drops': 36,    # drops poured in quickly when the wall starts or resets
    'wall_seed_size': 1.8,    # size of those seed drops (x a normal drop)
    'wall_min_drops': 4,      # drops always injecting on the wall, even in silence with no cameras
    'wall_dye_fade': 0.35,    # the wall's dye fades this much slower than Dyefade (it is 4x larger)
    # palette snapping: ink colours snap to the nearest colour of the mode's curated palette
    'pal_snap': 1,            # Tune: 0 = raw camera colours everywhere
    'palettes': {'ferro': [(1.00, 0.33, 0.04), (0.04, 0.18, 0.85), (1.00, 0.74, 0.18)]},   # deep orange, cobalt, gold
    'pal_black': {'ferro': 0.3},   # share of rim blobs that are black ink in that mode
    # cells living in the fluid: born with each ink drop, they bleed their colour into the ink
    'cell_slots': 48,         # hard limit on cells per surface (shader loop length)
    'cell_max_pool': 34, 'cell_max_wall': 48,   # Tune: cells alive at once
    'cell_size': 0.05,        # Tune: typical radius in screen heights
    'wall_cell_scale': 2.0,   # wall cells are this much bigger
    'size_var': 0.5, 'size_min': 0.45, 'size_max': 2.2,   # spread of cell sizes
    'grow_rate': 0.006,       # share of the remaining growth per frame
    'repel_range': 1.45, 'repel_force': 0.00002,
    'cell_life': 75.0,        # Tune: seconds before a cell fades out (+-30% per cell)
    'cell_spawn': 0.006,      # ambient births per frame while the colony is sparse
    'wall_cell_chance': 0.12, # share of wall ink drops that also bring a cell
    'cell_emit': 0.05,        # Tune: how fast cells stain the fluid with their colour
    'cell_alpha': 0.94,       # cell opacity over the ink
    'breathe': 0.5, 'breathe_period': (4.0, 8.0),   # size/opacity pulse, own 4-8 s period per cell
    'wobble': 0.6, 'wobble_speed': 0.22,            # amoeba edge movement
    'drift': 0.5, 'drift_scale': 2.2, 'drift_speed': 0.02,
    'magnet_pull': 0.00008, 'magnet_stretch': 0.45,  # attractor pull and cell stretch
    'spike_count': 14, 'spike_len': 0.55, 'spike_sharp': 5.0,   # Ferro cells grow spikes toward the magnet
    # wall
    'ring_width': 0.004,      # pool microscope view-window outline
    'wall_sim_scale': 1.5,    # wall fluid resolution vs Simres (sharper ink on the big screen)
    'scope_ease': 4.0,        # Tune: response rate for kiosk microscope controls
}
MODES = tuple(CONFIG['bg'])
NM = len(MODES)
BG_GLSL = 'const vec3 BG[%d] = vec3[%d](' % (NM, NM) + ', '.join('vec3(%.3f, %.3f, %.3f)' % CONFIG['bg'][m] for m in MODES) + ');\n'
BG_GLSL += 'const float RING_WIDTH = %.4f;\n' % CONFIG['ring_width']
BG_GLSL += 'const float CALPHA = %.3f;\nconst float MAGSTRETCH = %.3f;\nconst vec3 SPIKE = vec3(%.1f, %.3f, %.2f);\nconst vec2 BREATHE = vec2(%.2f, %.2f);\nconst float WOBSPEED = %.3f;\n' % (
    CONFIG['cell_alpha'], CONFIG['magnet_stretch'], CONFIG['spike_count'], CONFIG['spike_len'], CONFIG['spike_sharp'],
    CONFIG['breathe_period'][0], CONFIG['breathe_period'][1], CONFIG['wobble_speed'])
BG_GLSL += 'const float TONE_LOBES = %.1f;\nconst float TONE_WOBBLE = %.1f;\n' % (
    CONFIG['audio']['tone_lobes'], CONFIG['audio']['tone_wobble'])
NC = CONFIG['cell_slots']
NS = 3 * CONFIG['max_drops']      # splats in the data texture (core + 2 rims per drop)

BGFN = r'''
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

'''

# Data texture (64 x 1): texel 0 = magnet (x, y, strength, radius), texel 1 is unused,
# texels 8 + 2k, 9 + 2k = splat k: (x, y, radius, strength) (r, g, b, impulse)
SPLATS = r"""
#define NS %d
#define NC %d
vec4 S0(int k){ return texelFetch(sTD2DInputs[DATA], ivec2(8 + 2 * k, 0), 0); }
vec4 S1(int k){ return texelFetch(sTD2DInputs[DATA], ivec2(9 + 2 * k, 0), 0); }
""" % (NS, NC)

VEL_GLSL = r"""// Fluid velocity (texels / frame): in0 = last frame's velocity, in1 = data, in2 = last frame's dye. Advect, fade, vorticity
// confinement, ambient currents, drop splashes, magnet.
#define DATA 1
uniform vec4 uF;   // aspect, time, speed, ambient
uniform vec4 uV;   // vorticity, velocity fade, splash force, rise (wall)
out vec4 fragColor;
""" + HELPERS + SPLATS + r"""
float psi(vec2 q){ return vnoise(q * 2.2 + uF.y * 0.03) + 0.5 * vnoise(q * 5.0 - uF.y * 0.05); }
vec2 px;
float curlAt(vec2 uv){
    return 0.5 * ((texture(sTD2DInputs[0], uv + vec2(px.x, 0.0)).y - texture(sTD2DInputs[0], uv - vec2(px.x, 0.0)).y)
                - (texture(sTD2DInputs[0], uv + vec2(0.0, px.y)).x - texture(sTD2DInputs[0], uv - vec2(0.0, px.y)).x));
}
void main(){
    vec2 uv = vUV.st;
    px = 1.0 / uTD2DInfos[0].res.zw;
    float asp = uF.x, dt = uF.z, S = uTD2DInfos[0].res.w / 512.0;
    vec2 q = vec2(uv.x * asp, uv.y);
    vec2 v = texture(sTD2DInputs[0], uv - texture(sTD2DInputs[0], uv).xy * px * dt).xy * (1.0 - uV.y * dt);
    float c = curlAt(uv);
    vec2 g = 0.5 * vec2(abs(curlAt(uv + vec2(px.x, 0.0))) - abs(curlAt(uv - vec2(px.x, 0.0))),
                        abs(curlAt(uv + vec2(0.0, px.y))) - abs(curlAt(uv - vec2(0.0, px.y))));
    v += uV.x * dt * c * vec2(g.y, -g.x) / (length(g) + 1e-5);
    float e = 0.02;
    v += vec2(psi(q + vec2(0.0, e)) - psi(q - vec2(0.0, e)), psi(q - vec2(e, 0.0)) - psi(q + vec2(e, 0.0))) / (2.0 * e) * uF.w * dt * 0.012 * S;
    for (int k = 0; k < NS; k++) {
        vec4 s0 = S0(k);
        if (s0.w <= 0.0) continue;
        vec4 s1 = S1(k);
        vec2 dv = q - s0.xy;
        float d = length(dv) / s0.z;
        float w = exp(-d * d) * s0.w;
        v += dv / (length(dv) + 1e-5) * w * smoothstep(0.0, 0.5, d) * s1.w * uV.z * S * dt;
        v += vec2(-dv.y, dv.x) / s0.z * w * 0.25 * S * dt * ((k & 1) == 0 ? 1.0 : -1.0);
    }
    vec4 m = texelFetch(sTD2DInputs[1], ivec2(0, 0), 0);
    if (m.z > 0.0) {   // magnet: pulls the fluid in and stirs it
        vec2 dv = m.xy - q;
        float d = length(dv) + 1e-5;
        float w = exp(-d * d / (m.w * m.w)) * m.z * smoothstep(0.0, 0.04, d);
        v += (dv / d * 0.5 + vec2(-dv.y, dv.x) / d * 0.6) * w * S * dt;
    }
    v.y += uV.w * min(texture(sTD2DInputs[2], uv).a, 1.0) * 0.02 * S * dt;   // wall: ink rises (Gravity)
    if (uv.x < 1.5 * px.x || uv.x > 1.0 - 1.5 * px.x) v.x = 0.0;
    if (uv.y < 1.5 * px.y || uv.y > 1.0 - 1.5 * px.y) v.y = 0.0;
    fragColor = vec4(clamp(v, -12.0 * S, 12.0 * S), 0.0, 1.0);
}
"""

DIV_GLSL = r"""// Divergence of the velocity
out vec4 fragColor;
void main(){
    vec2 uv = vUV.st, px = 1.0 / uTD2DInfos[0].res.zw;
    float d = 0.5 * (texture(sTD2DInputs[0], uv + vec2(px.x, 0.0)).x - texture(sTD2DInputs[0], uv - vec2(px.x, 0.0)).x
                   + texture(sTD2DInputs[0], uv + vec2(0.0, px.y)).y - texture(sTD2DInputs[0], uv - vec2(0.0, px.y)).y);
    fragColor = vec4(d, 0.0, 0.0, 1.0);
}
"""

PRES_GLSL = r"""// Pressure: Jacobi iterations (one per pass). in0 = pressure so far, in1 = divergence
out vec4 fragColor;
void main(){
    vec2 uv = vUV.st, px = 1.0 / uTD2DInfos[0].res.zw;
    float p = texture(sTD2DInputs[0], uv + vec2(px.x, 0.0)).x + texture(sTD2DInputs[0], uv - vec2(px.x, 0.0)).x
            + texture(sTD2DInputs[0], uv + vec2(0.0, px.y)).x + texture(sTD2DInputs[0], uv - vec2(0.0, px.y)).x;
    fragColor = vec4((p - texture(sTD2DInputs[1], uv).x) * 0.25, 0.0, 0.0, 1.0);
}
"""

PROJ_GLSL = r"""// Projection: subtract the pressure gradient so the flow is incompressible. in0 = velocity, in1 = pressure
out vec4 fragColor;
void main(){
    vec2 uv = vUV.st, px = 1.0 / uTD2DInfos[0].res.zw;
    vec2 v = texture(sTD2DInputs[0], uv).xy;
    v -= 0.5 * vec2(texture(sTD2DInputs[1], uv + vec2(px.x, 0.0)).x - texture(sTD2DInputs[1], uv - vec2(px.x, 0.0)).x,
                    texture(sTD2DInputs[1], uv + vec2(0.0, px.y)).x - texture(sTD2DInputs[1], uv - vec2(0.0, px.y)).x);
    fragColor = vec4(v, 0.0, 1.0);
}
"""

DYE_GLSL = r"""// Dye: in0 = last frame's dye, in1 = velocity, in2 = data. rgb = colour x density, a = density.
// Black ink is rgb 0 with density, so it covers what is under it.
#define DATA 2
uniform vec4 uD;   // aspect, speed, fade, max density
out vec4 fragColor;
""" + HELPERS + SPLATS + r"""
void main(){
    vec2 uv = vUV.st, px = 1.0 / uTD2DInfos[0].res.zw;
    float dt = uD.y;
    vec2 q = vec2(uv.x * uD.x, uv.y);
    vec4 c = texture(sTD2DInputs[0], uv - texture(sTD2DInputs[1], uv).xy * px * dt) * (1.0 - uD.z * dt);
    for (int k = 0; k < NS; k++) {
        vec4 s0 = S0(k);
        if (s0.w <= 0.0) continue;
        vec2 dv = q - s0.xy;
        float d = length(dv) / s0.z;
        d += 0.25 * (vnoise(q * 40.0 + float(k) * 9.0) - 0.5);          // ragged edge
        c = mix(c, vec4(S1(k).rgb, 1.0) * uD.w, clamp(exp(-d * d * 1.6) * s0.w * dt * 0.22, 0.0, 1.0));
    }
    for (int i = 0; i < NC; i++) {   // cells bleed their colour into the ink
        vec4 a = texelFetch(sTD2DInputs[DATA], ivec2(4 * i, 1), 0);
        if (a.w <= 0.01) continue;
        vec2 dv = q - a.xy;
        float d2 = dot(dv, dv) / (a.z * a.z);
        if (d2 > 4.0) continue;
        vec4 e = texelFetch(sTD2DInputs[DATA], ivec2(4 * i + 3, 1), 0);
        c = mix(c, vec4(e.rgb, 1.0) * uD.w, clamp(exp(-d2 * 1.2) * e.w * dt, 0.0, 1.0));
    }
    if (c.a > uD.w) c *= uD.w / c.a;
    fragColor = max(c, 0.0);
}
"""

SPEC_GLSL = r"""// The specimen: in0 = dye, in1 = data. Liquid shading: dye density is a height field, so its slope gives
// wet highlights and a darker meniscus; thin ink is translucent.
uniform vec4 uA;   // model, aspect, time
uniform vec4 uB;   // background grain, background texture, gloss, detail
uniform vec4 uW;   // zoom, view x, view y, wall
uniform vec4 uC;   // breathe, wobble, spikes, cell slots
out vec4 fragColor;
""" + HELPERS + PAL_GLSL + BG_GLSL + BGFN + r"""
// p = local position / radius, d = wobbled distance (1 = membrane), aa = antialias width
vec4 cell(int m, vec2 p, float d, float ang, vec3 H, float sd, float aa){
    vec3 ink = m == 0 ? vec3(0.90, 0.88, 0.80) : vec3(0.08, 0.07, 0.07);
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
    vec2 scr = vUV.st;
    float zoom = clamp(uW.x, 1.0, 8.0);
    vec2 vc = clamp(uW.yz, vec2(0.5 / zoom), vec2(1.0 - 0.5 / zoom));   // view window stays on the slide
    vec2 uv = uW.w > 0.5 ? vc + (scr - 0.5) / zoom : scr;
    vec2 q = vec2(uv.x * uA.y, uv.y);
    vec2 px = 1.0 / uTD2DInfos[0].res.zw;
    float nf = uW.w > 0.5 ? zoom : 1.0;      // detail noise stays fine on screen when zoomed in
    vec2 wuv = uv + (vec2(vnoise(q * 110.0 * nf + uA.z * 0.05), vnoise(q * 110.0 * nf + 31.0 - uA.z * 0.04)) - 0.5) * px * 1.2 * uB.w;
    vec4 d = texture(sTD2DInputs[0], wuv);
    float a = clamp(d.a, 0.0, 1.0);
    vec3 ink = d.rgb / max(d.a, 1e-3);
    float hx = texture(sTD2DInputs[0], wuv + vec2(px.x, 0.0)).a - texture(sTD2DInputs[0], wuv - vec2(px.x, 0.0)).a;
    float hy = texture(sTD2DInputs[0], wuv + vec2(0.0, px.y)).a - texture(sTD2DInputs[0], wuv - vec2(0.0, px.y)).a;
    float fine = (vnoise(q * 260.0 * nf) - 0.5) * 0.02 * uB.w * a;
    vec3 n = normalize(vec3(-(hx + fine) * 5.0, -(hy - fine) * 5.0, 1.0));
    vec3 H = normalize(normalize(vec3(-0.45, 0.55, 0.7)) + vec3(0.0, 0.0, 1.0));
    float cov = smoothstep(0.06, 0.55, a);
    float spec = pow(max(dot(n, H), 0.0), 70.0) * smoothstep(0.05, 0.35, a);
    float slope = 1.0 - n.z;
    vec3 col = background(m, q);
    if (dot(BG[m], vec3(0.333)) > 0.5) {             // paper: pigment stains, pools darker where it piles up
        col *= mix(vec3(1.0), mix(ink, vec3(1.0), 0.12), cov);
        col *= 1.0 - 0.45 * min(1.0, slope * 6.0) * cov;
    } else {
        col = mix(col, ink * (0.30 + 0.80 * a), cov);
        col += ink * 0.35 * min(1.0, slope * 5.0) * cov;                       // bright meniscus
        if (m == 2) col += ink * a * 0.5;                                       // fluoro glows
        col += vec3(1.0) * spec * uB.z + vec3(0.6, 0.75, 1.0) * 0.06 * uB.z * cov * smoothstep(0.2, 0.9, 1.0 - uv.y + 0.4 * uv.x);
    }
    // living cells in the fluid, drawn in slide coordinates so they stay crisp when the wall zooms in
    float spx = 1.0 / (uTDOutputInfo.res.w * nf);
    int ncell = int(uC.w);
    for (int i = 0; i < ncell; i++) {
        vec4 a = texelFetch(sTD2DInputs[1], ivec2(4 * i, 1), 0);
        if (a.w <= 0.001 || a.z <= 0.0) continue;
        float aw = min(a.w, 1.0), gw = max(a.w - 1.0, 0.0);   // alpha above 1 = birth glow
        vec2 dv = q - a.xy;
        if (dot(dv, dv) > a.z * a.z * 5.0) continue;
        vec4 h = texelFetch(sTD2DInputs[1], ivec2(4 * i + 1, 1), 0);
        float br = sin(uA.z * 6.2832 / mix(BREATHE.x, BREATHE.y, fract(h.w * 37.7)) + h.w * 91.0);   // own period and phase
        aw *= 1.0 - 0.10 * uC.x * (0.5 - 0.5 * br);
        vec2 p = dv / (a.z * (1.0 + 0.07 * uC.x * br));
        vec4 g = texelFetch(sTD2DInputs[1], ivec2(4 * i + 2, 1), 0);
        float t = clamp(g.w, 0.0, 1.0) - 0.5;
        if (g.z > 0.002) {   // stretch toward the magnet: teardrop, longer on the near side
            float al2 = dot(p, g.xy);
            p -= g.xy * al2 * (1.0 - 1.0 / (1.0 + MAGSTRETCH * g.z * (al2 > 0.0 ? 1.6 : 0.5)));
        }
        if (m == 3) p = vec2(p.x * 0.65, p.y * 1.1);
        float ang = atan(p.y, p.x);
        vec2 cd = vec2(cos(ang), sin(ang));
        float tw = uA.z * WOBSPEED;
        float nz = vnoise(cd * 1.3 + h.w * 40.0 + vec2(tw, -tw * 0.7)) + 0.5 * vnoise(cd * 2.9 + h.w * 71.0 - vec2(tw * 1.6, tw)) - 0.75;
        float amp = 1.0 + TONE_WOBBLE * t;
        float wob = 1.0 + (m == 3 ? 0.05 : 0.09) * sin(3.0 * ang + h.w * 6.28) * (1.0 - 0.5 * uC.y) * amp + (m == 3 ? 0.14 : 0.24) * uC.y * nz * amp;
        wob += 0.06 * TONE_WOBBLE * t * sin((3.0 + TONE_LOBES * t) * ang + h.w * 6.28);
        if (m == 5) {
            float spikes = max(1.0, SPIKE.x + round(t * 6.0));
            wob += SPIKE.y * uC.z * g.z * pow(0.5 + 0.5 * cos(spikes * ang + h.w * 6.28), SPIKE.z);
        }
        float dd = length(p) / wob;
        vec4 c = cell(m, p, dd, ang, h.xyz, h.w, 1.5 * spx / a.z);
        if (gw > 0.0) {
            vec3 hcol = hsv2rgb(vec3(h.x, 0.75, 1.0));
            c.rgb = m == 4 ? mix(c.rgb, c.rgb * hcol, gw * 0.6) : mix(c.rgb, c.rgb * 0.5 + hcol * 0.7, gw * 0.6);
            float halo = gw * 0.5 * (1.0 - smoothstep(0.6, 1.4, length(p)));
            col = m == 4 ? mix(col, col * hcol, halo) : (m == 2 ? col + hcol * halo * 0.6 : mix(col, hcol, halo * 0.6));
        }
        float al = c.a * aw * CALPHA;
        if (m == 4) col = mix(col, col * c.rgb, al);
        else if (m == 2) col = col * (1.0 - al * 0.5) + c.rgb * al;
        else col = mix(col, c.rgb, al);
    }
    if (uW.w < 0.5 && zoom > 1.05) {
        vec2 dd = abs(scr - vc) - vec2(0.5 / zoom);
        float sd = length(max(dd, 0.0)) + min(max(dd.x, dd.y), 0.0);
        float ring = smoothstep(RING_WIDTH, RING_WIDTH * 0.3, abs(sd)) + 0.35 * exp(-abs(sd) * 70.0);
        col += vec3(0.75, 0.95, 1.0) * ring * smoothstep(1.05, 1.3, zoom) * (0.85 + 0.15 * sin(uA.z * 2.0));
    }
    fragColor = TDOutputSwizzle(vec4(clamp(col, 0.0, 1.0), 1.0));
}
"""

GLASS = r'''// Frosted glass in front of the cells: in0 = cells, in1 = soft blur, in2 = wide blur (1/8 res)
// Rough glass scatters each ray in a random direction: wide Gaussian diffusion, a per-pixel jittered
// golden-angle tap pattern (etched grain), slight RGB dispersion, a milky veil and fine film grain.
uniform vec4 uG;   // glass, grain, time, model
uniform vec4 uS;   // aspect, show inputs, mirror
out vec4 fragColor;
''' + HELPERS + BG_GLSL + r'''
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

PROOF = r'''// Final pass: camera proof thumbnail (Show inputs).
// in0 = glass, in1 = input 1
uniform vec4 uS;   // aspect, show inputs, mirror
out vec4 fragColor;
''' + HELPERS + r'''
void main(){
    vec3 c = texture(sTD2DInputs[0], vUV.st).rgb;
    vec2 res = uTDOutputInfo.res.zw;
    if (uS.y > 0.5) {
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

CELLS_PY = 'CFG = %r\n' % CONFIG + r"""# The slide: ink drops fall into the fluid. A drop = a core splat plus two rim splats that orbit it,
# written into TEX for the fluid shaders. Drops come from new camera colours (burst) and from sound.
import numpy as np, colorsys
NSLOT = int(CFG['max_drops'])
SEED = {'left': int(CFG['wall_seed_drops'])}
TEX = np.zeros((2, max(64, 4 * int(CFG['cell_slots'])), 4), 'f4')
STAT = {'count': 0, 'cover': 0.0}
CLK = [0.0]   # show clock: stops on Pause, follows Speed
DROPS = []                                   # active drops, oldest first
RECENT = []                                  # last landing spots, so drops spread out
MAG = {'x': 0.5, 'y': 0.5, 'k': 0.0, 'r': 0.3, 'snap': -1, 'until': -1e9}
rng = np.random.default_rng()
W_POOL = np.array([0.34, 0.24, 0.18, 0.13, 0.11])
AUD = {'base': 0.0, 'tone': 0.5, 'pulse': 0.0, 'cooldown': 0.0,
       'hits': 0, 'sent': -1e9, 'pool_hits': (0, 0), 'enabled': True,
       'clean_input': False, 'external_hit': False}

def audio_step(state, level, fast, lo, hi, dt, cfg):
    out = dict(state)
    dt = max(0.0, float(dt))
    level = min(1.0, max(0.0, float(level)))
    fast = min(1.0, max(0.0, float(fast)))
    base = float(out.get('base', 0.0))
    base += (level - base) * (1.0 - np.exp(-dt / max(1e-6, cfg['room_secs'])))
    env = float(out.get('env', 0.0))
    env += (fast - env) * (1.0 - np.exp(-dt / max(1e-6, cfg['hit_env_secs'])))
    voice = level if out.get('clean_input', False) else min(1.0, max(0.0, level - cfg['room_reject'] * base))
    tone = float(out.get('tone', 0.5))
    if voice > 0.02:
        raw = float(hi) / (float(lo) + float(hi) + 1e-6)
        target = min(1.0, max(0.0, (raw - cfg['tone_lo']) / max(1e-6, cfg['tone_hi'] - cfg['tone_lo'])))
        tone += (target - tone) * (1.0 - np.exp(-dt / max(1e-6, cfg['tone_smooth'])))
    cooldown = max(0.0, float(out.get('cooldown', 0.0)) - dt)
    hit = bool(out.get('enabled', True) and cooldown <= 0.0 and (
        out.get('external_hit', False) or
        (not out.get('clean_input', False) and fast > env * cfg['hit_ratio'] and fast - env > cfg['hit_min'])))
    pulse = float(out.get('pulse', 0.0)) * np.exp(-dt / max(1e-6, cfg['hit_decay']))
    if hit:
        cooldown = float(cfg['hit_cooldown'])
        pulse = 1.0
    out.update(base=float(base), env=float(env), voice=float(voice), tone=float(tone),
               cooldown=float(cooldown), pulse=float(pulse), hit=hit,
               hits=int(out.get('hits', 0)) + int(hit), external_hit=False)
    return out

def _p(n):
    return getattr(parent().par, n).eval()

def reset():
    DROPS.clear(); RECENT.clear()
    calive[:] = False; cdying[:] = False; calpha[:] = 0; ctone[:] = 0.5
    SEED['left'] = int(CFG['wall_seed_drops'])
    pool_hits = tuple(int(_p('Pool%dhits' % i)) for i in (1, 2)) if _p('Role') == 'wall' else (0, 0)
    AUD.update(base=0.0, tone=0.5, pulse=0.0, cooldown=0.0, hits=0,
               env=0.0, sent=-1e9, pool_hits=pool_hits, external_hit=False)

def _rgb(h, rim=False):
    # camera hue -> ink colour, snapped to the mode's curated palette when Palsnap is on
    c = colorsys.hsv_to_rgb(float(h) % 1.0, 0.9, 1.0)
    mode = parent().par.Model.eval()
    pal = CFG['palettes'].get(mode) if _p('Palsnap') else None
    if pal:
        if rim and rng.random() < CFG['pal_black'].get(mode, 0.0):
            return (0.0, 0.0, 0.0)
        hs = [colorsys.rgb_to_hsv(*k)[0] for k in pal]
        c = pal[int(np.argmin([abs((float(h) - x + 0.5) % 1.0 - 0.5) for x in hs]))]
    return c

def _spot(asp):
    c = rng.random((12, 2)) * [0.8 * asp, 0.8] + [0.1 * asp, 0.1]
    if not RECENT:
        return c[0]
    r = np.array(RECENT)
    return c[int(np.argmax(np.min(np.linalg.norm(c[:, None, :] - r[None], axis=2), axis=1)))]

def _tone_hues(pal, tone, indices, candidates):
    lum = []
    for h in pal:
        r, g, b = colorsys.hsv_to_rgb(float(h) % 1.0, 0.9, 1.0)
        lum.append(0.2126 * r + 0.7152 * g + 0.0722 * b)
    candidates = list(dict.fromkeys(int(i) for i in candidates))
    order = sorted(candidates, key=lambda i: lum[i])
    shift = (1 if rng.random() < 0.5 else -1) * int(rng.random() < 0.5)
    center = int(round(min(1.0, max(0.0, float(tone))) * (len(order) - 1)))
    primary = order[min(len(order) - 1, max(0, center + shift))]
    rest = []
    for idx in list(indices)[1:] + list(indices):
        idx = int(idx)
        if idx in candidates and idx != primary and idx not in rest:
            rest.append(idx)
        if len(rest) == 2:
            break
    for idx in candidates:
        if idx != primary and idx not in rest:
            rest.append(idx)
        if len(rest) == 2:
            break
    return [pal[primary], pal[rest[0]], pal[rest[1]]]

def _new_hues(pal, tone, wall, asp, x):
    if wall:
        candidates = [0, 1, 4] if x < asp * 0.5 else [2, 3, 4]
        indices = rng.permutation(candidates)
    else:
        candidates = list(range(5))
        indices = rng.choice(5, 3, replace=False, p=W_POOL)
    return _tone_hues(pal, tone, indices, candidates)

def drop(x, y, hues, size=1.0, force=1.0):
    if len(DROPS) >= NSLOT:
        DROPS.pop(0)
    DROPS.append({'x': float(x), 'y': float(y), 'r': CFG['drop_size'] * _p('Cellsize') / 0.11 * size,
                  'col': [_rgb(hues[0]), _rgb(hues[1], True), _rgb(hues[2], True)],
                  'age': 0.0, 'ang': rng.random() * 6.2832, 'force': CFG['drop_force'] * force})
    RECENT.append([x, y]); del RECENT[:-6]
    if _p('Role') != 'wall' or rng.random() < CFG['wall_cell_chance']:
        cell(x, y, hues, 0.7 + 0.3 * size, 0.6)

def burst(h, x, y):
    # a new colour in the camera: a big drop of that colour lands at the matching spot on the slide
    k = _p('Burst')
    if _p('Role') == 'wall' or k <= 0 or _p('Pause') or _p('Speed') <= 0:
        return
    pal = [op('palette')[i].eval() for i in range(5)]
    far = sorted(pal, key=lambda v: -abs((v - h + 0.5) % 1.0 - 0.5))
    x, y = min(0.92, max(0.08, x)), min(0.92, max(0.08, y))
    drop(x, y, [h, far[0], (h + 0.04) % 1.0], 0.8 + k / 16.0 * 0.6, 1.6)
    for _ in range(3):                       # a few smaller cells bloom outward around it
        a = rng.random() * 6.2832
        cell(x + 0.06 * np.cos(a), y + 0.06 * np.sin(a), [(h + rng.normal(0.0, 0.02)) % 1.0, far[0], h], 0.7, 1.0,
             (0.0007 * np.cos(a), 0.0007 * np.sin(a)))

# ---- cells: living cells float in the fluid and bleed their colour into the ink. TEX row 1, 4 texels per cell:
# (x, y, radius, alpha [>1 = birth glow]) (hue1, hue2, hue3, seed) (magnet dir x, y, hold, tone) (emit r, g, b, strength)
NC = int(CFG['cell_slots'])
cpos = np.zeros((NC, 2), 'f4'); cvel = np.zeros((NC, 2), 'f4')
crad = np.zeros(NC, 'f4'); ctgt = np.zeros(NC, 'f4'); calpha = np.zeros(NC, 'f4')
ctone = np.full(NC, 0.5, 'f4')
chue = np.zeros((NC, 3), 'f4'); cseed = np.zeros(NC, 'f4'); cage = np.zeros(NC, 'f4'); cglow = np.zeros(NC, 'f4')
cemit = np.zeros((NC, 3), 'f4'); cmag = np.zeros(NC, 'f4'); cmdir = np.zeros((NC, 2), 'f4')
calive = np.zeros(NC, bool); cdying = np.zeros(NC, bool)
GAP, BOUNCE = 1.18, 0.85

def _hsnap(h):
    mode = parent().par.Model.eval()
    pal = CFG['palettes'].get(mode) if _p('Palsnap') else None
    if not pal:
        return float(h) % 1.0
    hs = [colorsys.rgb_to_hsv(*k)[0] for k in pal]
    return hs[int(np.argmin([abs((float(h) - x + 0.5) % 1.0 - 0.5) for x in hs]))]

def cell(x, y, hues, size=1.0, glow=0.0, v=(0.0, 0.0)):
    free = np.where(~calive)[0]
    if len(free) == 0:                       # full: the oldest cell starts to fade to make room
        live = np.where(calive & ~cdying)[0]
        if len(live):
            cdying[live[np.argmax(cage[live])]] = True
        return
    i = free[0]
    f = float(np.clip(np.exp(rng.normal(0.0, 0.9 * CFG['size_var'])), CFG['size_min'], CFG['size_max']))
    tone = float(AUD['tone'])
    ctgt[i] = CFG['cell_size'] * _p('Cellsize') / 0.11 * f * size * (1.0 + CFG['audio']['tone_size'] * (0.5 - tone)) * (CFG['wall_cell_scale'] if _p('Role') == 'wall' else 1.0)
    crad[i] = ctgt[i] * 0.05
    ctone[i] = tone
    cpos[i] = (x, y); cvel[i] = v
    chue[i] = [_hsnap(h) for h in hues]
    cemit[i] = _rgb(hues[0])
    cseed[i] = rng.random(); cage[i] = 0; calpha[i] = 0; cglow[i] = glow; cmag[i] = 0
    calive[i] = True; cdying[i] = False
    MAG['snap'] = int(i); MAG['until'] = absTime.seconds + CFG['magnet_snap_secs']

def _cells(wall, asp, speed, pal):
    maxn = int(CFG['cell_max_wall'] if wall else CFG['cell_max_pool'])
    live = np.where(calive & ~cdying)[0]
    if speed > 0 and len(live) < maxn * 0.6 and rng.random() < CFG['cell_spawn'] * speed * (6 if len(live) < 5 else 1) * (4 if wall else 1):
        x, y = _spot(asp)
        cell(x, y, _new_hues(pal, AUD['tone'], wall, asp, x))
        live = np.where(calive & ~cdying)[0]
    if len(live) > maxn:
        cdying[live[np.argsort(-cage[live])[:len(live) - maxn]]] = True
    cdying[live[cage[live] > CFG['cell_life'] * (0.7 + 0.6 * cseed[live])]] = True
    idx = np.where(calive)[0]
    if len(idx):
        P = cpos[idx].copy(); R = crad[idx].copy(); V = cvel[idx].copy()
        t = absTime.seconds
        flow = np.stack([np.sin(cseed[idx] * 12.9 + t * 0.03 + P[:, 1] * 2.0),
                         np.cos(cseed[idx] * 7.3 + t * 0.025 + P[:, 0] * 2.0)], 1)
        V = V * (1.0 - 0.015 * speed) + flow * 0.000006 * (0.3 + _p('Swirl')) * speed
        ds, dt = CFG['drift_scale'], t * CFG['drift_speed']       # one shared current: neighbours move together
        cur = np.stack([np.sin(P[:, 1] * ds + dt) + 0.6 * np.sin(P[:, 0] * ds * 0.7 - dt * 1.3 + 1.7),
                        np.cos(P[:, 0] * ds - dt * 0.8) + 0.6 * np.cos(P[:, 1] * ds * 0.6 + dt * 1.1 + 4.2)], 1)
        V += cur * 0.000008 * CFG['drift'] * speed
        if speed > 0 and len(idx) > 1:                            # soft repulsion before contact
            d = P[:, None, :] - P[None, :, :]
            dist = np.linalg.norm(d, axis=2) + 1e-6
            push = np.clip(1.0 - dist / ((R[:, None] + R[None, :]) * GAP * CFG['repel_range']), 0, None)
            np.fill_diagonal(push, 0)
            V += (d / dist[..., None] * push[..., None]).sum(1) * CFG['repel_force'] * speed
        if wall:
            V[:, 1] += 0.000003 * (0.2 + _p('Gravity')) * speed
        if MAG['k'] > 0:                                          # attractor: pull, stretch, spikes (Ferro)
            dm = np.array([MAG['x'], MAG['y']], 'f4')[None, :] - P
            dl = np.linalg.norm(dm, axis=1) + 1e-6
            near = np.clip(1.0 - dl / max(0.03, MAG['r'] * 1.6), 0, 1) ** 1.5
            V += dm / dl[:, None] * (near * np.minimum(1.0, dl / (R + 1e-6)))[:, None] * CFG['magnet_pull'] * min(2.0, MAG['k']) * speed
            cmag[idx] += (near - cmag[idx]) * 0.08
            cmdir[idx] = dm / dl[:, None]
        else:
            cmag[idx] *= 0.95
        sp = np.linalg.norm(V, axis=1, keepdims=True) + 1e-9
        V *= np.minimum(1.0, 0.0012 / sp)
        P += V * speed
        gap = GAP / 0.65 if parent().par.Model.eval() == 'pebble' else GAP
        touch = np.zeros(len(idx), bool)
        for _ in range(3 if speed > 0 else 0):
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
            V += (nrm * np.where(hit & (rv < 0), -rv * (1.0 + BOUNCE) * 0.5, 0.0)[..., None]).sum(1)
        lo = R * gap; hi = asp - R * gap
        V[:, 0] = np.where(P[:, 0] < lo, np.abs(V[:, 0]) * BOUNCE, np.where(P[:, 0] > hi, -np.abs(V[:, 0]) * BOUNCE, V[:, 0]))
        P[:, 0] = np.clip(P[:, 0], lo, np.maximum(lo, hi))
        if wall:
            cdying[idx[P[:, 1] - R > 1.0]] = True
            P[:, 1] = np.maximum(P[:, 1], R * gap)
        else:
            hi = 1.0 - R * gap
            V[:, 1] = np.where(P[:, 1] < lo, np.abs(V[:, 1]) * BOUNCE, np.where(P[:, 1] > hi, -np.abs(V[:, 1]) * BOUNCE, V[:, 1]))
            P[:, 1] = np.clip(P[:, 1], lo, np.maximum(lo, hi))
        R = np.where(touch, R * (1.0 - 0.002 * speed), R + (ctgt[idx] - R) * CFG['grow_rate'] * speed)
        cpos[idx] = P; cvel[idx] = V; crad[idx] = R
        cglow[idx] = np.maximum(0.0, cglow[idx] - 0.008 * speed)
        cage[idx] += speed / 60.0
        calpha[idx] = np.where(cdying[idx], calpha[idx] - 0.008 * speed, np.minimum(1.0, calpha[idx] + 0.02 * speed))
        gone = idx[cdying[idx] & (calpha[idx] <= 0)]
        calive[gone] = False; cdying[gone] = False
    a = np.where(calive, np.clip(calpha, 0, 1), 0)
    W = 4 * NC
    TEX[1, 0:W:4, 0:2] = cpos; TEX[1, 0:W:4, 2] = crad * (1.0 + CFG['audio']['hit_pulse'] * AUD['pulse']); TEX[1, 0:W:4, 3] = a + np.where(a > 0, cglow, 0)
    TEX[1, 1:W:4, 0:3] = chue; TEX[1, 1:W:4, 3] = cseed
    TEX[1, 2:W:4, 0:2] = cmdir; TEX[1, 2:W:4, 2] = cmag; TEX[1, 2:W:4, 3] = ctone
    TEX[1, 3:W:4, 0:3] = cemit; TEX[1, 3:W:4, 3] = CFG['cell_emit'] * a

def onFrameStart(frame):
    wall = _p('Role') == 'wall'
    asp = 4.0 if wall else 1.0
    speed = 0.0 if _p('Pause') else _p('Speed')
    CLK[0] += speed * absTime.stepSeconds
    dt = absTime.stepSeconds
    now = absTime.seconds
    pal = [op('palette')[i].eval() for i in range(5)]
    if wall:
        voices = [min(1.0, max(0.0, float(_p('Pool%dvoice' % i)))) for i in (1, 2)]
        tones = [min(1.0, max(0.0, float(_p('Pool%dtone' % i)))) for i in (1, 2)]
        total_voice = sum(voices)
        voice = max(voices)
        tone = (voices[0] * tones[0] + voices[1] * tones[1]) / total_voice if total_voice > 1e-6 else 0.5
        pool_hits = tuple(int(_p('Pool%dhits' % i)) for i in (1, 2))
        external_hit = any(cur > prev for cur, prev in zip(pool_hits, AUD['pool_hits']))
        AUD.update(pool_hits=pool_hits, external_hit=external_hit, enabled=speed > 0, clean_input=True)
        ratio = CFG['audio']['tone_lo'] + tone * (CFG['audio']['tone_hi'] - CFG['audio']['tone_lo'])
        AUD.update(audio_step(AUD, voice, voice, 1.0 - ratio, ratio, dt, CFG['audio']))
        AUD['tone'] = tone
    else:
        l = op('level1')
        level = 0.0 if not l.numChans else float(min(1.0, max(0.0, l[0].eval())))
        fast = float(op('levelfast1')[0].eval()) if op('levelfast1').numChans else 0.0
        lo = float(op('lolvl1')[0].eval()) if op('lolvl1').numChans else 0.0
        hi = float(op('hilvl1')[0].eval()) if op('hilvl1').numChans else 0.0
        AUD.update(enabled=speed > 0, clean_input=False, external_hit=False)
        AUD.update(audio_step(AUD, level, fast, lo, hi, dt, CFG['audio']))
    voice, tone = float(AUD['voice']), float(AUD['tone'])
    if not wall and now - AUD['sent'] >= 1.0 / CFG['audio']['audio_send_hz']:
        pool = 1 if _p('Role') == 'pool1' else 2
        out = op('audio_out')
        out.sendOSC('/Pool%dvoice' % pool, [voice])
        out.sendOSC('/Pool%dtone' % pool, [tone])
        out.sendOSC('/Pool%dhits' % pool, [AUD['hits']])
        AUD['sent'] = now
    audio_seed = _p('Audioseed')
    if AUD['hit'] and speed > 0 and audio_seed > 0.01:
        hit_drops = max(1, int(round(CFG['audio']['hit_drops'] * audio_seed / 0.6)))
        for _ in range(hit_drops):
            x, y = _spot(asp)
            drop(x, y, _new_hues(pal, tone, wall, asp, x), 1.2, 1.2)
    rate = _p('Audioseed') * (CFG['drop_rate'] + CFG['drop_rate_audio'] * voice) * _p('Cellcount') / 40.0
    seeding = False
    if wall and speed > 0 and SEED['left'] > 0 and len(DROPS) < NSLOT:   # startup: pour in a quick spread of drops
        SEED['left'] -= 1
        seeding = True
        for d in DROPS:
            d['age'] = max(d['age'], CFG['drop_frames'] * 0.6)
        rate = 1e9
    elif wall and len(DROPS) < CFG['wall_min_drops']:                   # never let the wall run dry
        rate = 1e9
    if speed > 0 and len(DROPS) < NSLOT and rng.random() < rate * speed * (asp * 2.5 if wall else 1.0):
        x, y = _spot(asp)
        drop(x, y, _new_hues(pal, tone, wall, asp, x), CFG['wall_seed_size'] if seeding else 0.6 + 0.9 * voice + 0.3 * rng.random(), 0.7 + voice)
    TEX[0, 8:, :] = 0
    ttl = float(CFG['drop_frames'])
    for d in list(DROPS):
        d['age'] += speed
        if d['age'] >= ttl:
            DROPS.remove(d)
    for j, d in enumerate(DROPS):
        f = d['age'] / ttl
        st = (1.0 - f) ** 0.7
        b = 8 + 6 * j
        TEX[0, b] = (d['x'], d['y'], d['r'] * (0.45 + 0.75 * f), st)
        TEX[0, b + 1] = (*d['col'][0], d['force'] * (1.0 - f) ** 2)
        for i in (1, 2):
            a = d['ang'] + f * 2.6 + 3.1416 * i
            rr = d['r'] * (0.35 + 0.8 * f)
            TEX[0, b + 2 * i] = (d['x'] + np.cos(a) * rr, d['y'] + np.sin(a) * rr, d['r'] * 0.5, st * 0.85)
            TEX[0, b + 2 * i + 1] = (*d['col'][i], 0.0)
    on = float(_p('Magneton'))
    MAG['r'] = float(_p('Magnetradius'))
    if on > 0.05:
        MAG['x'] = float(_p('Magnetx')) * asp
        MAG['y'] = float(_p('Magnety'))
        MAG['k'] = on * float(_p('Magnetforce')) if speed > 0 else 0.0
    else:
        strength = CFG['magnet'].get(_p('Model'), 0.0)
        MAG['k'] = strength * float(_p('Magnetforce')) if speed > 0 else 0.0
    TEX[0, 1] = 0
    if on <= 0.05 and MAG['k'] > 0:
        if now < MAG['until'] and 0 <= MAG['snap'] < NC and calive[MAG['snap']]:
            goal = cpos[MAG['snap']]
        else:
            w = now * CFG['magnet_wander']
            goal = np.array([asp * (0.5 + 0.36 * np.sin(w + 1.3) + 0.08 * np.sin(w * 3.1)),
                             0.5 + 0.36 * np.sin(w * 1.37) + 0.08 * np.cos(w * 2.3)], 'f4')
        ease = min(1.0, 0.03 * max(speed, 0.2))
        MAG['x'] += (float(goal[0]) - MAG['x']) * ease
        MAG['y'] += (float(goal[1]) - MAG['y']) * ease
    TEX[0, 0] = (MAG['x'], MAG['y'], MAG['k'], MAG['r'])
    _cells(wall, asp, speed, pal)
    STAT['count'] = len(DROPS)
    STAT['cover'] = min(1.0, 0.15 + 0.2 * len(DROPS))
    op('cells').cook(force=True)
    return
"""

CELLS_TOP = r'''def onSetupParameters(scriptOp):
    return

def onCook(scriptOp):
    scriptOp.copyNumpyArray(op('cells_exec').module.TEX)
    return
'''

RESET = r'''def _reset():
    op('cells_exec').module.reset()
    for n in ('vel_fb', 'pres_fb', 'dye_fb'):   # clear the fluid too
        op(n).par.resetpulse.pulse()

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
    for n in ('Ndiextraips', 'Oscport', 'Ndisource1', 'Ndisource2', 'Role', 'Model', 'Cloudurl', 'Audiohost', 'Audioport'):
        if hasattr(old.par, n):
            keep[n] = getattr(old.par, n).eval()
    old.destroy()

# Vercel kiosk: each .tox polls the visitor panel and applies visitor and god-mode state
CLOUD_URL = 'https://node-kiosk.vercel.app'
CLOUD_EXEC = 'SCOPE_EASE = %.3f\n' % CONFIG['scope_ease'] + r'''import time
def onFrameStart(frame):
    m = parent()
    targets = m.fetch('scope_t', {}) or {}
    alpha = min(1.0, absTime.stepSeconds * SCOPE_EASE)
    for name, target in targets.items():
        p = getattr(m.par, name, None)
        if p is None:
            continue
        value = float(p.eval())
        delta = float(target) - value
        p.val = float(target) if abs(delta) < 1e-4 else value + delta * alpha
    url = m.par.Cloudurl.eval().strip().rstrip('/')
    wait = 5 if m.fetch('cloud_busy', False) else 0.5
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
CLOUD_CB = 'GOD = %r\n' % GOD + r'''import json
VIS = {'Energy': [('Speed', 0.3, 1.0), ('Swirl', 0.2, 0.8), ('Gravity', 0.3, 0.8)],
       'Bloom': [('Cellsize', 0.07, 0.16), ('Cellcount', 24, 56)],
       'Frost': [('Glass', 0.15, 0.75), ('Grain', 0.3, 0.7)],
       'Voice': [('Audioseed', 0.3, 1.0), ('Audiogain', 4.0, 16.0)]}
SCOPE = ('Zoom', 'Viewx', 'Viewy', 'Magnetx', 'Magnety', 'Magneton')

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
    if name in SCOPE:
        targets = c.fetch('scope_t', {}) or {}
        targets[name] = min(max(float(value), 1.0), 8.0) if name == 'Zoom' else min(max(float(value), 0.0), 1.0)
        c.store('scope_t', targets)
    if name in GOD:
        lo, hi, default, kind = GOD[name]
        v = min(max(float(value), lo), hi)
        p = getattr(c.par, name)
        p.val = int(v > 0.5) if kind == 't' else int(round(v)) if kind == 'i' else v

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
    for n in ['Model'] + list(VIS) + list(SCOPE):
        if n in j and (first or fseq.get(n, 0) > prev):
            apply(n, j[n])
    for n in GOD:
        if n in j and fseq.get(n, 0) and (first or fseq.get(n, 0) > prev):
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
addstr(ip, 'Audiohost', 'Pool audio OSC host', keep.get('Audiohost', '127.0.0.1'))
addnum(ip, 'int', 'Audioport', 'Pool audio OSC port', int(keep.get('Audioport', 7003)), 1024, 65535)
for pool in (1, 2):
    addnum(ip, 'float', 'Pool%dvoice' % pool, 'Pool %d voice' % pool, 0.0, 0, 1)
    addnum(ip, 'float', 'Pool%dtone' % pool, 'Pool %d tone' % pool, 0.5, 0, 1)
    addnum(ip, 'int', 'Pool%dhits' % pool, 'Pool %d hits' % pool, 0, 0, 2147483647)
lk = ca.appendCustomPage('Look')
addmenu(lk, 'Model', 'Model', MODELS, ['%d %s' % (i + 1, m.capitalize()) for i, m in enumerate(MODES)],
        keep.get('Model') if keep.get('Model') in MODELS else 'ink')
addnum(lk, 'float', 'Glass', 'Frosted glass', 0.55, 0, 1)
addnum(lk, 'float', 'Wallglass', 'Wall: share of the frost', 0.3, 0, 1)
tn = ca.appendCustomPage('Tune')
addnum(tn, 'float', 'Bggrain', 'Background grain', CONFIG['bg_grain'], 0, 1)
addnum(tn, 'float', 'Bgtexture', 'Background texture', CONFIG['bg_texture'], 0, 1)
addnum(tn, 'int', 'Simres', 'Fluid resolution', CONFIG['sim_res'], 128, 1024)
addnum(tn, 'float', 'Vorticity', 'Swirl strength', CONFIG['vorticity'], 0, 1)
addnum(tn, 'float', 'Ambient', 'Ambient currents', CONFIG['ambient'], 0, 2)
addnum(tn, 'float', 'Dyefade', 'Dye fade per frame', CONFIG['dye_fade'], 0, 0.01)
addnum(tn, 'float', 'Maxdensity', 'Max dye density', CONFIG['max_density'], 0.2, 2)
addnum(tn, 'float', 'Gloss', 'Wet gloss', CONFIG['gloss'], 0, 1)
addnum(tn, 'float', 'Detail', 'Fine detail', CONFIG['detail'], 0, 1)
addnum(tn, 'int', 'Palsnap', 'Snap ink to curated palette (0/1)', CONFIG['pal_snap'], 0, 1)
addnum(tn, 'float', 'Frostscale', 'Frost scale', CONFIG['frost_scale'], 0, 1)
addnum(tn, 'float', 'Magnetforce', 'Magnet force', CONFIG['magnet_force'], 0, 10)
addnum(tn, 'float', 'Magnetradius', 'Magnet radius', CONFIG['magnet_radius'], 0.03, 1)
sc = ca.appendCustomPage('Scope')
addnum(sc, 'float', 'Zoom', 'Zoom', 1.0, 1, 8)
addnum(sc, 'float', 'Viewx', 'View X', 0.5, 0, 1)
addnum(sc, 'float', 'Viewy', 'View Y', 0.5, 0, 1)
addnum(sc, 'float', 'Magnetx', 'Magnet X', 0.5, 0, 1)
addnum(sc, 'float', 'Magnety', 'Magnet Y', 0.5, 0, 1)
addnum(sc, 'float', 'Magneton', 'Magnet on', 0.0, 0, 1)
addnum(lk, 'float', 'Grain', 'Grain', 0.5, 0, 1)
addnum(lk, 'int', 'Cellcount', 'Ink drop rate (40 = normal)', 40, 1, 96)
addnum(lk, 'float', 'Cellsize', 'Ink drop size', 0.11, 0.02, 0.3)
addnum(lk, 'int', 'Burst', 'New-colour drop size (0 = off)', 16, 0, 24)
add_controls(ca)
ca.par.Showinputs.default = ca.par.Showinputs.val = False

C = 'parent().par.'
ROLE = "(1 if %sRole.eval() == 'wall' else 0)" % C
ASP = "(4.0 if %sRole.eval() == 'wall' else 1.0)" % C
GLASSV = "(%sGlass * %sFrostscale * (%sWallglass if %sRole.eval() == 'wall' else 1.0))" % (C, C, C, C)   # the wall keeps cells crisp

def cdat(name, text, x, y, optype=td.textDAT):
    d = place(ca.create(optype, name), x, y)
    d.text = text
    return d

hist_frag = cdat('hist_frag', HIST, 0, -1)
cells_frag = cdat('cells_frag', SPEC_GLSL, 1, -1)
dye_frag = cdat('dye_frag', DYE_GLSL, 1, -3)
vel_frag = cdat('vel_frag', VEL_GLSL, 2, -3); div_frag = cdat('div_frag', DIV_GLSL, 3, -3)
pres_frag = cdat('pres_frag', PRES_GLSL, 4, -3); proj_frag = cdat('proj_frag', PROJ_GLSL, 5, -3)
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
    fast_rms = place(ca.create(td.analyzeCHOP, 'fast_rms%d' % k), 1, row + 3); wire(fast_rms, au)
    M(fast_rms, 'function', ['rmspower', 'rms'])
    fast_lag = place(ca.create(td.lagCHOP, 'fast_lag%d' % k), 2, row + 3); wire(fast_lag, fast_rms)
    P(fast_lag, 'lag1', 0.0); P(fast_lag, 'lag2', 0.05)
    fast = place(ca.create(td.mathCHOP, 'levelfast%d' % k), 3, row + 3); wire(fast, fast_lag)
    P(fast, 'gain', expr=C + 'Audiogain')
    lo = place(ca.create(td.audiofilterCHOP, 'lo%d' % k), 0, row + 4); wire(lo, au)
    M(lo, 'filter', ['lowpass']); M(lo, 'units', ['frequency']); P(lo, 'cutofffrequency', 300)
    lo_rms = place(ca.create(td.analyzeCHOP, 'lo_rms%d' % k), 1, row + 4); wire(lo_rms, lo)
    M(lo_rms, 'function', ['rmspower', 'rms'])
    lolvl = place(ca.create(td.lagCHOP, 'lolvl%d' % k), 2, row + 4); wire(lolvl, lo_rms)
    P(lolvl, 'lag1', 0.0); P(lolvl, 'lag2', 0.25)
    hi = place(ca.create(td.audiofilterCHOP, 'hi%d' % k), 0, row + 5); wire(hi, au)
    M(hi, 'filter', ['highpass']); M(hi, 'units', ['frequency']); P(hi, 'cutofffrequency', 2500)
    hi_rms = place(ca.create(td.analyzeCHOP, 'hi_rms%d' % k), 1, row + 5); wire(hi_rms, hi)
    M(hi_rms, 'function', ['rmspower', 'rms'])
    hilvl = place(ca.create(td.lagCHOP, 'hilvl%d' % k), 2, row + 5); wire(hilvl, hi_rms)
    P(hilvl, 'lag1', 0.0); P(hilvl, 'lag2', 0.25)
    levels.append((lvl, fast, lolvl, hilvl))
    cams.append(cam)

# ---- cells -> frosted glass
audio_out = place(ca.create(td.oscoutDAT, 'audio_out'), 4, 2)
P(audio_out, 'address', expr=C + 'Audiohost'); P(audio_out, 'port', expr=C + 'Audioport')
data = place(ca.create(td.scriptTOP, 'cells'), 5, 0)
P(data, 'callbacks', cells_cb.name); M(data, 'format', ['rgba32float'])
SPD = '(0.0 if %sPause else float(%sSpeed))' % (C, C)
SH = 'int(%sSimres * (%s if %s else 1.0))' % (C, CONFIG['wall_sim_scale'], ROLE)
SW = 'int(%s * %s)' % (SH, ASP)
zero = place(ca.create(td.constantTOP, 'fluid_zero'), 5, 2); res(zero, 8, 8); M(zero, 'format', ['rgba16float'])
for ch in ('colorr', 'colorg', 'colorb', 'alpha'):
    P(zero, ch, 0)

def fluid(name, frag, x, y, *ins):
    g = place(ca.create(td.glslTOP, name), x, y); wire(g, *ins)
    P(g, 'pixeldat', frag.name); M(g, 'format', ['rgba16float']); M(g, 'inputfiltertype', ['linear']); M(g, 'inputextenduv', ['hold'])
    res(g, SW, SH)
    return g

def fback(name, x, y):
    f = place(ca.create(td.feedbackTOP, name), x, y); wire(f, zero)
    return f

vfb = fback('vel_fb', 5, 3)
dfb = fback('dye_fb', 5, 5)
vel = fluid('vel', vel_frag, 6, 3, vfb, data, dfb)
uniforms(vel, [('uF', [ASP, 'absTime.seconds', SPD, C + 'Ambient']),
               ('uV', ['%sVorticity * (0.4 + 1.2 * %sSwirl)' % (C, C), CONFIG['vel_fade'], 1.0, '%sGravity * %s' % (C, ROLE)])])
div = fluid('div', div_frag, 7, 3, vel)
pfb = fback('pres_fb', 6, 4)
pres = fluid('pres', pres_frag, 7, 4, pfb, div); P(pres, 'npasses', CONFIG['pressure_iters'])
proj = fluid('proj', proj_frag, 8, 3, vel, pres)
P(vfb, 'top', proj.name); P(pfb, 'top', pres.name)
dy = fluid('dye', dye_frag, 6, 5, dfb, proj, data)
uniforms(dy, [('uD', [ASP, SPD, '%sDyefade * (%s if %s else 1.0)' % (C, CONFIG['wall_dye_fade'], ROLE), C + 'Maxdensity'])])
P(dfb, 'top', dy.name)
cg = place(ca.create(td.glslTOP, 'cells_render'), 6, 0); wire(cg, dy, data)
P(cg, 'pixeldat', cells_frag.name); M(cg, 'format', ['rgba8fixed']); M(cg, 'inputfiltertype', ['linear']); M(cg, 'inputextenduv', ['hold'])
res(cg, "op('../resolution')[0]", "op('../resolution')[1]")   # full resolution: crisp on the big screen
uniforms(cg, [('uA', [C + 'Model.menuIndex', ASP, "op('cells_exec').module.CLK[0] + 0 * absTime.frame", 0]),
              ('uB', [C + 'Bggrain', C + 'Bgtexture', C + 'Gloss', C + 'Detail']),
              ('uW', [C + 'Zoom', C + 'Viewx', C + 'Viewy', ROLE]),
              ('uC', [CONFIG['breathe'], CONFIG['wobble'], 1.0, NC])])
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
    o = place(ca.create(td.audiooscillatorCHOP, 'drone_' + side), 9, 4 + col)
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
for k in ('cloud_busy', 'cloud_sent', 'cloud_seq', 'cloud_init', 'cloud_url', 'scope_t'):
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
