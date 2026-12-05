# NODE hackathon v3 - "Bio game of NODE"
# One unified simulation domain (world units 4 x 2):
#     y 1..2  : projector wall (8640x2160)          <- shared macro-atmosphere
#     y 0..1  : pool 1 at x 0.5..1.5, pool 2 at x 2.5..3.5 (1600x1600 each)
#               plus a "bridge" corridor between the pools (closed by default)
# Gray-Scott reaction-diffusion + advection: an upward current carries growth
# from the pools onto the wall where the two species (orange / blue) collide.
# Each surface renders its own window of the domain (Surface = auto/wall/pool1/pool2/atlas).
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_bio.py').read())
import td, socket

WARN = []
TOX_PATH = '/Users/roshannadhani/Downloads/node_bio_v3.tox'
NDI_NAME = 'RO5H_CA_CAM'
STEPS = 8   # simulation steps per frame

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

# ---------------------------------------------------------------- GLSL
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

INIT = r'''// Initial world: empty (U = 1, V = 0) with a few seed colonies in each pool.
// B = species dye (0 = pool 1 / orange, 1 = pool 2 / blue), A = energy glow
out vec4 fragColor;
''' + HELPERS + r'''
void main(){
    vec2 w = vUV.st * vec2(4.0, 2.0);
    float v = 0.0;
    for (int k = 0; k < 2; k++) {
        vec2 c0 = vec2(1.0 + 2.0 * float(k), 0.5);
        for (int i = 0; i < 6; i++) {
            vec2 c = c0 + (hash22(vec2(float(i) * 7.1, float(k) * 3.3 + 1.0)) - 0.5) * 0.7;
            if (distance(w, c) < 0.04) v = 0.5;
        }
    }
    fragColor = TDOutputSwizzle(vec4(1.0 - v, v, w.x < 2.0 ? 0.0 : 1.0, 0.0));
}
'''

INJECT = r'''// Inputs -> world, once per frame. in0 = world, in1 = camera 1, in2 = camera 2
uniform vec2 uLevel;    // audio level pool 1, pool 2 (after gain)
uniform vec4 uSeed;     // audio->nutrients, camera on, camera threshold, frame
uniform float uMirror;
out vec4 fragColor;
''' + HELPERS + r'''
vec4 injectPool(vec4 s, vec2 uv, vec4 rect, float lvl, int k){
    vec2 q = (uv - rect.xy) / rect.zw;
    if (q.x < 0.0 || q.y < 0.0 || q.x > 1.0 || q.y > 1.0) return s;
    float fr = uSeed.w;
    // voice / sound: a nutrient burst at a random spot, bigger when louder
    float l = clamp(lvl, 0.0, 1.0);
    if (l > 0.03 && hash12(vec2(fr, float(k) * 13.0 + 0.5)) < uSeed.x * (0.3 + l)) {
        vec2 c = 0.1 + 0.8 * hash22(vec2(fr * 1.37, float(k) * 7.0 + 1.0));
        if (distance(q, c) < 0.02 + 0.08 * l) { s.g = max(s.g, 0.5); s.r = min(s.r, 0.5); s.a = 1.0; }
    }
    // camera: bright pixels / silhouettes seed new growth
    if (uSeed.y > 0.5) {
        vec2 camRes = (k == 0) ? uTD2DInfos[1].res.zw : uTD2DInfos[2].res.zw;
        vec3 cm = fitCam(q, vec2(1.0), camRes, uMirror);
        if (cm.z > 0.5) {
            vec3 rgb = (k == 0) ? texture(sTD2DInputs[1], cm.xy).rgb : texture(sTD2DInputs[2], cm.xy).rgb;
            float lum = dot(rgb, vec3(0.299, 0.587, 0.114));
            if (lum > uSeed.z && hash12(uv * 1931.0 + fr * 0.37) < 0.01) {
                s.g = max(s.g, 0.45); s.r = min(s.r, 0.55); s.a = max(s.a, 0.4);
            }
        }
    }
    return s;
}
void main(){
    vec2 uv = vUV.st;
    vec4 s = texture(sTD2DInputs[0], uv);
    s = injectPool(s, uv, vec4(0.125, 0.0, 0.25, 0.5), uLevel.x, 0);
    s = injectPool(s, uv, vec4(0.625, 0.0, 0.25, 0.5), uLevel.y, 1);
    fragColor = TDOutputSwizzle(s);
}
'''

STEP = r'''// One simulation step: advection (gravity + swirl) + Gray-Scott reaction-diffusion.
uniform vec4 uRD;       // feed, kill, speed (dt), mutation
uniform vec4 uFlow;     // gravity, swirl, viscosity, time
uniform float uBridge;  // 0 = pools isolated, 1 = corridor open with a current 1 -> 2
out vec4 fragColor;
''' + HELPERS + r'''
ivec2 SZ;
vec4 S(ivec2 p){ return texelFetch(sTD2DInputs[0], clamp(p, ivec2(0), SZ - 1), 0); }
float habitat(vec2 w){
    if (w.y >= 1.0) return 1.0;                                            // wall
    if (abs(w.x - 1.0) <= 0.5 || abs(w.x - 3.0) <= 0.5) return 1.0;        // pools
    if (w.x > 1.5 && w.x < 2.5 && abs(w.y - 0.5) < 0.12) return uBridge;   // bridge
    return 0.0;
}
vec2 velocity(vec2 w){
    vec2 v = vec2(0.0, uFlow.x);                                           // pools -> wall
    if (w.y > 1.0) v.y *= clamp(1.2 - (w.y - 1.0), 0.0, 1.0);             // fades up the wall
    if (w.y < 1.0 && w.x > 1.5 && w.x < 2.5) v = vec2(uBridge * 0.8, 0.0); // bridge current
    float e = 0.05;
    vec2 np = w * 1.3 + vec2(0.0, uFlow.w * 0.05);
    float n0 = vnoise(np);
    vec2 curl = vec2(vnoise(np + vec2(0.0, e)) - n0, -(vnoise(np + vec2(e, 0.0)) - n0)) / e;
    v += curl * uFlow.y * 0.25;
    return v * (1.0 - 0.85 * uFlow.z);
}
void main(){
    SZ = ivec2(uTD2DInfos[0].res.zw);
    ivec2 p = ivec2(gl_FragCoord.xy);
    vec2 uv = vUV.st;
    vec2 w = uv * vec2(4.0, 2.0);
    vec4 c = S(p);
    vec4 lap = -c
        + 0.2  * (S(p + ivec2(1, 0)) + S(p - ivec2(1, 0)) + S(p + ivec2(0, 1)) + S(p - ivec2(0, 1)))
        + 0.05 * (S(p + ivec2(1, 1)) + S(p + ivec2(-1, 1)) + S(p + ivec2(1, -1)) + S(p + ivec2(-1, -1)));
    vec4 s = texture(sTD2DInputs[0], uv - velocity(w) * 0.3 * uTD2DInfos[0].res.xy);   // advected
    float m = (vnoise(w * 1.7 + vec2(uFlow.w * 0.03, 0.0)) - 0.5) * uRD.w;             // mutation
    float F = uRD.x + m * 0.012;
    float K = uRD.y + m * 0.004;
    float dt = uRD.z;
    float visc = 1.0 - 0.3 * uFlow.z;
    float uvv = s.r * s.g * s.g;
    float U = s.r + dt * (1.0 * visc * lap.r - uvv + F * (1.0 - s.r));
    float V = s.g + dt * (0.5 * visc * lap.g + uvv - (F + K) * s.g);
    float B = s.b + 0.2 * lap.b;
    float A = s.a * 0.99 + 0.2 * lap.a;
    if (w.y < 1.0 && abs(w.x - 1.0) <= 0.5) B = mix(B, 0.0, 0.02 * step(0.1, V));   // pool 1 species
    if (w.y < 1.0 && abs(w.x - 3.0) <= 0.5) B = mix(B, 1.0, 0.02 * step(0.1, V));   // pool 2 species
    float h = habitat(w);
    U = mix(1.0, U, h); V *= h; A *= h;
    fragColor = TDOutputSwizzle(clamp(vec4(U, V, B, A), 0.0, 1.0));
}
'''

DISPLAY = r'''// Render this surface's window of the world. in0 = world, in1 = camera 1, in2 = camera 2
uniform vec4 uRect;     // world rect for this surface (uv)
uniform vec4 uLook;     // hue shift, time, show input square, 0
uniform vec2 uLevel;    // audio levels pool 1, pool 2
uniform float uMirror;
out vec4 fragColor;
''' + HELPERS + r'''
vec3 hueRotate(vec3 c, float a){
    const vec3 k = vec3(0.57735);
    float ca = cos(a);
    return c * ca + cross(k, c) * sin(a) + k * dot(k, c) * (1.0 - ca);
}
vec3 species(float d){
    vec3 a = vec3(1.0, 0.42, 0.12), m = vec3(0.7, 0.25, 1.0), b = vec3(0.1, 0.6, 1.0);
    return d < 0.5 ? mix(a, m, d * 2.0) : mix(m, b, d * 2.0 - 1.0);
}
void main(){
    vec2 uv = vUV.st;
    vec2 duv = uRect.xy + uv * uRect.zw;
    vec4 s = texture(sTD2DInputs[0], duv);
    vec2 px = uTD2DInfos[0].res.xy;
    float gx = texture(sTD2DInputs[0], duv + vec2(px.x, 0.0)).g - texture(sTD2DInputs[0], duv - vec2(px.x, 0.0)).g;
    float gy = texture(sTD2DInputs[0], duv + vec2(0.0, px.y)).g - texture(sTD2DInputs[0], duv - vec2(0.0, px.y)).g;
    float shade = clamp(0.55 + (gx - gy) * 3.0, 0.0, 1.0);
    float body = smoothstep(0.08, 0.3, s.g);
    vec3 col = hueRotate(species(s.b), uLook.x * 6.2831853);
    vec3 c = mix(vec3(0.01, 0.012, 0.03), col * (0.5 + 0.8 * shade), body) + col * s.a * 0.6;

    // proof-of-input square: left = pool 1 input, right = pool 2 input
    if (uLook.z > 0.5) {
        vec2 res = uTDOutputInfo.res.zw;
        float Q = res.y * 0.4;
        vec2 q = (gl_FragCoord.xy - (res * 0.5 - Q * 0.5)) / Q;
        if (q.x >= 0.0 && q.y >= 0.0 && q.x <= 1.0 && q.y <= 1.0) {
            int k = q.x < 0.5 ? 0 : 1;
            vec2 h = vec2(fract(q.x * 2.0), q.y);
            vec3 box = vec3(0.04);
            if (h.y > 0.2) {
                vec2 camRes = (k == 0) ? uTD2DInfos[1].res.zw : uTD2DInfos[2].res.zw;
                vec3 cm = fitCam(vec2(h.x, (h.y - 0.2) / 0.8), vec2(0.5 * Q, 0.8 * Q), camRes, uMirror);
                if (cm.z > 0.5) box = (k == 0) ? texture(sTD2DInputs[1], cm.xy).rgb : texture(sTD2DInputs[2], cm.xy).rgb;
            } else if (h.y > 0.06 && h.y < 0.14 && h.x > 0.06 && h.x < 0.94) {
                float l = clamp(k == 0 ? uLevel.x : uLevel.y, 0.0, 1.0);
                box = ((h.x - 0.06) / 0.88 < l) ? species(float(k)) : vec3(0.15);
            }
            float bw = 3.0 / Q;
            if (q.x < bw || q.y < bw || q.x > 1.0 - bw || q.y > 1.0 - bw || abs(q.x - 0.5) < bw * 0.5) box = vec3(0.85);
            c = box;
        }
    }
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

DENSITY = r'''// Average living matter (V) in pool 1, pool 2 and the wall -> r, g, b
out vec4 fragColor;
float avgV(vec4 rect){
    float acc = 0.0;
    for (int i = 0; i < 24; i++)
        for (int j = 0; j < 24; j++)
            acc += texture(sTD2DInputs[0], rect.xy + (vec2(i, j) + 0.5) / 24.0 * rect.zw).g;
    return acc / 576.0;
}
void main(){
    fragColor = vec4(avgV(vec4(0.125, 0.0, 0.25, 0.5)), avgV(vec4(0.625, 0.0, 0.25, 0.5)),
                     avgV(vec4(0.0, 0.5, 1.0, 0.5)), 1.0);
}
'''

# ---------------------------------------------------------------- python DATs
SURFACE = r'''# Which window of the world this .tox renders.
RECTS = {
    'wall':  (0.0,   0.5, 1.0,  0.5),
    'pool1': (0.125, 0.0, 0.25, 0.5),
    'pool2': (0.625, 0.0, 0.25, 0.5),
    'atlas': (0.0,   0.0, 1.0,  1.0),
}
def name():
    s = parent().par.Surface.eval()
    if s != 'auto':
        return s
    r = op('../resolution')
    w, h = r[0].eval(), r[1].eval()
    return 'wall' if w / max(h, 1) > 1.5 else 'pool1'

def rect():
    return RECTS[name()]

def showinputs():
    return 1.0 if (parent().par.Showinputs.eval() and name() in ('wall', 'atlas')) else 0.0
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
    if p is None:
        return
    if p.isPulse:
        if val > 0.5:
            p.pulse()
    elif p.isToggle:
        p.val = val > 0.5
    else:
        p.val = val
    return
'''

RESET = r'''def onPulse(par):
    if par.name == 'Reset':
        op('world_fb').par.resetpulse.pulse()
    return

def onValueChange(par, prev):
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
        state = {
            'resolution': '%dx%d' % (r[0].eval(), r[1].eval()),
            'surface': op('surface').module.name(),
            'ndi_sources': ', '.join(n1.par.name.menuNames) or 'none found',
            'ndi_in1': '%s %dx%d' % (n1.par.name.eval() or '-', n1.width, n1.height),
            'ndi_in2': '%s %dx%d' % (n2.par.name.eval() or '-', n2.width, n2.height),
            'osc': 'port %d, %d channels' % (int(parent().par.Oscport.eval()), op('osc_in').numChans),
        }
        for k, v in state.items():
            if _last.get(k) != v:
                _last[k] = v
                _log('[bio] %s: %s' % (k, v))
    except Exception as e:
        _log('[bio] logger error: %s' % e)
    return
'''

# ================================================================ .tox side
cc = op('/template/custom_content')
old = cc.op('ca')
keep = {}
if old is not None:
    for n in ('Ndiextraips', 'Oscport'):
        if hasattr(old.par, n):
            keep[n] = getattr(old.par, n).eval()
    old.destroy()

ca = place(cc.create(td.baseCOMP, 'ca'), 0, 2)
ca.color = (0.15, 0.45, 0.35)
ip = ca.appendCustomPage('Setup')
addmenu(ip, 'Surface', 'Surface', ['auto', 'wall', 'pool1', 'pool2', 'atlas'],
        ['Auto (wide = wall, square = pool 1)', 'Projector wall', 'LED pool 1', 'LED pool 2', 'Whole world (debug)'], 'auto')
addstr(ip, 'Ndisource1', 'Pool 1 NDI source contains', NDI_NAME)
addstr(ip, 'Ndisource2', 'Pool 2 NDI source contains', NDI_NAME)
addstr(ip, 'Ndiextraips', 'NDI extra IPs (sender IPs)', keep.get('Ndiextraips', ''))
addnum(ip, 'int', 'Oscport', 'OSC in port', int(keep.get('Oscport', 7001)), 1024, 65535)
addtog(ip, 'Mirror', 'Mirror cameras', True)
addnum(ip, 'int', 'Simw', 'World resolution (width)', 1280, 256, 4096)
add_controls(ca)

C = 'parent().par.'

def cdat(name, text, x, y, optype=td.textDAT):
    d = place(ca.create(optype, name), x, y)
    d.text = text
    return d

init_frag = cdat('init_frag', INIT, 2, -1)
inject_frag = cdat('inject_frag', INJECT, 3, -1)
step_frag = cdat('step_frag', STEP, 4, -1)
display_frag = cdat('display_frag', DISPLAY, 6 + STEPS // 2, -1)
density_frag = cdat('density_frag', DENSITY, 6 + STEPS // 2, 5)
cdat('surface', SURFACE, 0, -2)
pick = cdat('ndi_pick', NDI_PICK, 1, -2, td.executeDAT)
P(pick, 'framestart', True)
lg = cdat('logger', LOGGER, 2, -2, td.executeDAT)
P(lg, 'start', True); P(lg, 'framestart', True)

# ---- inputs (one NDI stream per pool: video + audio)
cams, levels = [], []
for k in (1, 2):
    row = 0 if k == 1 else 3
    n = place(ca.create(td.ndiinTOP, 'ndi_in%d' % k), 0, row)
    P(n, 'extraips', expr=C + 'Ndiextraips')
    blk = place(ca.create(td.constantTOP, 'no_signal%d' % k), 0, row + 1)
    res(blk, 1280, 720)
    for ch in ('colorr', 'colorg', 'colorb'):
        P(blk, ch, 0.0)
    cam = place(ca.create(td.switchTOP, 'cam%d' % k), 1, row)
    wire(cam, blk, n)
    P(cam, 'index', expr="1 if (op('ndi_in%d').width > 160 and not op('ndi_in%d').errors()) else 0" % (k, k))
    au = place(ca.create(td.audiondiCHOP, 'ndi_audio%d' % k), 0, row + 2)
    P(au, 'ndiintop', n.path)
    rms = place(ca.create(td.analyzeCHOP, 'rms%d' % k), 1, row + 2); wire(rms, au)
    M(rms, 'function', ['rmspower', 'rms'])
    lag = place(ca.create(td.lagCHOP, 'lag%d' % k), 2, row + 2); wire(lag, rms)
    P(lag, 'lag1', 0.0); P(lag, 'lag2', 0.25)
    lvl = place(ca.create(td.mathCHOP, 'level%d' % k), 3, row + 2); wire(lvl, lag)
    P(lvl, 'gain', expr=C + 'Audiogain')
    cams.append(cam)
    levels.append("(op('level%d')[0].eval() if op('level%d').numChans else 0)" % (k, k))

# ---- world simulation
SIMW = C + 'Simw'
SIMH = 'int(%s / 2)' % SIMW
init = place(ca.create(td.glslTOP, 'init'), 2, 0)
P(init, 'pixeldat', init_frag.path); res(init, SIMW, SIMH); M(init, 'format', ['rgba32float'])
fb = place(ca.create(td.feedbackTOP, 'world_fb'), 3, 0); wire(fb, init)
inj = place(ca.create(td.glslTOP, 'inject'), 4, 0); wire(inj, fb, cams[0], cams[1])
P(inj, 'pixeldat', inject_frag.path); M(inj, 'format', ['rgba32float'])
uniforms(inj, [
    ('uLevel', levels),
    ('uSeed', [C + 'Audioseed.eval()', 'float(%sCamseed.eval())' % C, C + 'Camthresh.eval()', 'absTime.frame']),
    ('uMirror', ['float(%sMirror.eval())' % C]),
])
prev = inj
for i in range(STEPS):
    st = place(ca.create(td.glslTOP, 'step%d' % (i + 1)), 5 + i // 2, i % 2)
    wire(st, prev)
    P(st, 'pixeldat', step_frag.path); M(st, 'format', ['rgba32float']); M(st, 'inputfiltertype', ['linear'])
    uniforms(st, [
        ('uRD', [C + 'Feed.eval()', C + 'Kill.eval()', '0 if %sPause.eval() else %sSpeed.eval()' % (C, C), C + 'Mutation.eval()']),
        ('uFlow', ['0 if %sPause.eval() else %sGravity.eval()' % (C, C), C + 'Swirl.eval()', C + 'Viscosity.eval()', 'absTime.seconds']),
        ('uBridge', [C + 'Bridge.eval()']),
    ])
    prev = st
P(fb, 'top', prev.path)
world = place(ca.create(td.nullTOP, 'world'), 6 + STEPS // 2, 0); wire(world, prev)

disp = place(ca.create(td.glslTOP, 'display'), 7 + STEPS // 2, 0); wire(disp, world, cams[0], cams[1])
P(disp, 'pixeldat', display_frag.path)
res(disp, "op('../resolution')[0]", "op('../resolution')[1]")
M(disp, 'format', ['rgba8fixed']); M(disp, 'inputfiltertype', ['linear'])
uniforms(disp, [
    ('uRect', ["op('surface').module.rect()[%d]" % i for i in range(4)]),
    ('uLook', [C + 'Hue.eval()', 'absTime.seconds', "op('surface').module.showinputs()"]),
    ('uLevel', levels),
    ('uMirror', ['float(%sMirror.eval())' % C]),
])
out_top = place(ca.create(td.outTOP, 'out1'), 8 + STEPS // 2, 0); wire(out_top, disp)

# ---- generative drone: pool 1 density -> left, pool 2 density -> right
dens = place(ca.create(td.glslTOP, 'density'), 7 + STEPS // 2, 4); wire(dens, world)
P(dens, 'pixeldat', density_frag.path); res(dens, 1, 1); M(dens, 'format', ['rgba32float'])
dchop = place(ca.create(td.toptoCHOP, 'dens'), 8 + STEPS // 2, 4); P(dchop, 'top', dens.path)
drones = []
for side, freq, chan, col in (('l', 110.0, 'r', 0), ('r', 82.41, 'g', 1)):
    o = place(ca.create(td.audiooscillatorCHOP, 'drone_' + side), 9 + STEPS // 2, 4 + col)
    M(o, 'wavetype', ['sin'])
    P(o, 'frequency', freq)
    P(o, 'amp', expr="min(1.0, op('dens')['%s'].eval() * 4.0) * %sVolume.eval() * 0.3" % (chan, C))
    drones.append(o)
ren = place(ca.create(td.renameCHOP, 'drone_r_ch'), 10 + STEPS // 2, 5); wire(ren, drones[1])
P(ren, 'renamefrom', '*'); P(ren, 'renameto', 'chan2')
ren_l = place(ca.create(td.renameCHOP, 'drone_l_ch'), 10 + STEPS // 2, 4); wire(ren_l, drones[0])
P(ren_l, 'renamefrom', '*'); P(ren_l, 'renameto', 'chan1')
mrg = place(ca.create(td.mergeCHOP, 'drone'), 11 + STEPS // 2, 4); wire(mrg, ren_l, ren)
out_chop = place(ca.create(td.outCHOP, 'out2'), 12 + STEPS // 2, 4); wire(out_chop, mrg)

# ---- OSC in + reset
osc_in = place(ca.create(td.oscinCHOP, 'osc_in'), 0, 7)
P(osc_in, 'port', expr=C + 'Oscport')
oe = cdat('osc_exec', OSC_RAW, 1, 7, td.chopexecuteDAT)
P(oe, 'chop', osc_in.path)
for t in ('offtoon', 'whileon', 'ontooff', 'whileoff'):
    P(oe, t, False)
P(oe, 'valuechange', True)
pe = cdat('reset_exec', RESET, 2, 7, td.parameterexecuteDAT)
P(pe, 'op', ca.path); P(pe, 'pars', 'Reset'); P(pe, 'onpulse', True); P(pe, 'custom', True)

# ---- connect to the template outputs (video -> out1, audio -> out2)
for c in ca.outputConnectors:
    try:
        tgt = cc.op('out1') if c.outOP.isTOP else cc.op('out2')
        c.connect(tgt.inputConnectors[0])
    except Exception as e:
        WARN.append('connect %s: %s' % (c, e))

# ---- laptop IP as explicit NDI address
if not ca.par.Ndiextraips.eval():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        ca.par.Ndiextraips = s.getsockname()[0]
    finally:
        s.close()

# ================================================================ laptop side
m = op('/node_mvp')
for n in ('seed', 'life_fb', 'life', 'sim_display', 'life_frag', 'display_frag'):
    if m.op(n) is not None:
        m.op(n).destroy()
ctrl = m.op('controls')
keep_spec = ctrl.par.Spectrumgain.eval() if hasattr(ctrl.par, 'Spectrumgain') else 20.0
keep_showid = ctrl.par.Showid.eval() if hasattr(ctrl.par, 'Showid') else True
for pg in list(ctrl.customPages):
    pg.destroy()
add_controls(ctrl)
lap = ctrl.appendCustomPage('Laptop')
addnum(lap, 'float', 'Spectrumgain', 'Spectrum gain (laptop view)', keep_spec, 0, 200)
addtog(lap, 'Showid', 'Show screen ID (laptop)', keep_showid)
P(m.op('ctrl_params'), 'parameters', '* ^Showid ^Spectrumgain')

print('[bio] built', ca.path)
print('[bio] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
