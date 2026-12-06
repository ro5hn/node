# NODE hackathon v5 - "Bio game of NODE", one .tox per surface.
#   Role pool1 / pool2 : 1600x1600, iPhone NDI (video + audio) -> organism, publishes NDI NODE_POOL1/2
#   Role wall          : 8640x2160, NDI from both pools grows up from the bottom edge and swirls
# Transformation engine:
#   camera -> hue histogram (36 bins, weighted by saturation * value) -> top-3 hues = organism palette
#   volume -> rate and size of new colonies; bright camera pixels seed colonies in their own palette colour
#   look   -> bump-lit Gray-Scott tubes, rim light, energy glow, bloom
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_v5.py').read())
import td
from td import *

WARN = []
STEPS = 8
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

INIT = r'''// Empty world (U = 1, V = 0) with a few seed colonies. B = palette position, A = energy
out vec4 fragColor;
''' + HELPERS + r'''
void main(){
    vec2 uv = vUV.st;
    float v = 0.0, b = 0.0;
    for (int i = 0; i < 10; i++) {
        vec2 c = 0.1 + 0.8 * hash22(vec2(float(i) * 7.1, 3.3));
        if (distance(uv * vec2(uTDOutputInfo.res.z / uTDOutputInfo.res.w, 1.0), c * vec2(uTDOutputInfo.res.z / uTDOutputInfo.res.w, 1.0)) < 0.025) { v = 0.5; b = float(i % 3) * 0.5; }
    }
    fragColor = TDOutputSwizzle(vec4(1.0 - v, v, b, 0.0));
}
'''

INJECT = r'''// Inputs -> world, once per frame. in0 = world, in1 = camera / pool 1 stream, in2 = pool 2 stream
uniform vec2 uLevel;    // audio level (after gain)
uniform vec4 uSeed;     // audio -> colonies, camera on, camera threshold, frame
uniform vec4 uRole;     // role (0 pool, 1 wall), mirror, has cam1, has cam2
uniform vec3 uHues;     // palette
out vec4 fragColor;
''' + HELPERS + PAL_GLSL + r'''
vec4 seed(vec4 s, float b, float e){ s.g = max(s.g, 0.5); s.r = min(s.r, 0.5); s.b = b; s.a = max(s.a, e); return s; }
float nearestPal(float h){
    float d0 = hueDist(h, uHues.x), d1 = hueDist(h, uHues.y), d2 = hueDist(h, uHues.z);
    return d0 < d1 ? (d0 < d2 ? 0.0 : 1.0) : (d1 < d2 ? 0.5 : 1.0);
}
void main(){
    vec2 uv = vUV.st;
    vec4 s = texture(sTD2DInputs[0], uv);
    float fr = uSeed.w;
    vec2 res = uTD2DInfos[0].res.zw;
    float asp = res.x / res.y;
    if (uRole.x < 0.5) {
        // voice / sound: louder = more and bigger colonies
        float l = clamp(uLevel.x, 0.0, 1.0);
        for (int k = 0; k < 3; k++) {
            vec2 r = hash22(vec2(fr * 1.37 + float(k) * 17.0, 1.0));
            if (l > 0.03 && hash12(vec2(fr, float(k) * 13.0 + 0.5)) < uSeed.x * (0.1 + 1.5 * l)) {
                vec2 c = 0.05 + 0.9 * r;
                if (distance(uv, c) < 0.008 + 0.06 * l && hash12(uv * 811.0 + fr) < 0.12) s = seed(s, float(k) * 0.5, 0.6);
            }
        }
        // camera: bright, colourful pixels seed colonies in their own palette colour
        if (uSeed.y > 0.5 && uRole.z > 0.5) {
            vec3 cm = fitCam(uv, vec2(1.0), uTD2DInfos[1].res.zw, uRole.y);
            if (cm.z > 0.5) {
                vec3 rgb = texture(sTD2DInputs[1], cm.xy).rgb;
                vec3 hsv = rgb2hsv2(rgb);
                if (hsv.z > uSeed.z && hash12(uv * 1931.0 + fr * 0.37) < 0.004)
                    s = seed(s, hsv.y > 0.2 ? nearestPal(hsv.x) : floor(hash12(uv + fr) * 3.0) * 0.5, 0.5);
            }
        }
        // keep the dish alive
        if (hash12(uv * 977.0 + fr * 0.11) < 0.000004) s = seed(s, floor(hash12(uv * 3.1 + fr) * 3.0) * 0.5, 0.3);
    } else {
        // wall: each pool's live stream enters along its half of the bottom edge
        if (uv.y < 0.08) {
            int k = uv.x < 0.5 ? 0 : 1;
            float has = k == 0 ? uRole.z : uRole.w;
            vec2 q = vec2(fract(uv.x * 2.0), uv.y / 0.08);
            vec3 rgb = k == 0 ? texture(sTD2DInputs[1], q).rgb : texture(sTD2DInputs[2], q).rgb;
            float lum = dot(rgb, vec3(0.299, 0.587, 0.114));
            if (has > 0.5 && lum > 0.25 && hash12(uv * 1931.0 + fr * 0.37) < 0.03) s = seed(s, float(k), 0.8);
            if (has < 0.5 && hash12(uv * 977.0 + fr * 0.11) < 0.0005) s = seed(s, float(k), 0.3);
        }
        if (hash12(uv * 977.0 + fr * 0.13) < 0.000002) s = seed(s, step(0.5, uv.x), 0.3);
    }
    fragColor = TDOutputSwizzle(s);
}
'''

STEP = r'''// One step: advection (swirl / upward current) + Gray-Scott reaction-diffusion
uniform vec4 uRD;       // feed, kill, dt, mutation
uniform vec4 uFlow;     // gravity, swirl, viscosity, time
uniform float uRole;
out vec4 fragColor;
''' + HELPERS + r'''
ivec2 SZ;
vec4 S(ivec2 p){ return texelFetch(sTD2DInputs[0], clamp(p, ivec2(0), SZ - 1), 0); }
vec2 velocity(vec2 w, vec2 uv){
    vec2 v = vec2(0.0);
    if (uRole > 0.5) v.y = uFlow.x * 0.6 * clamp(1.2 - uv.y, 0.0, 1.0);    // pools -> up the wall
    else v += (vec2(0.5) - uv).yx * vec2(-1.0, 1.0) * 0.15 * uFlow.y;       // slow dish rotation
    float e = 0.05;
    vec2 np = w * (uRole > 0.5 ? 0.7 : 1.3) + vec2(0.0, uFlow.w * 0.05);
    float n0 = vnoise(np);
    vec2 curl = vec2(vnoise(np + vec2(0.0, e)) - n0, -(vnoise(np + vec2(e, 0.0)) - n0)) / e;
    v += curl * uFlow.y * (uRole > 0.5 ? 0.9 : 0.25);
    return v * (1.0 - 0.85 * uFlow.z);
}
void main(){
    SZ = ivec2(uTD2DInfos[0].res.zw);
    ivec2 p = ivec2(gl_FragCoord.xy);
    vec2 uv = vUV.st;
    vec2 w = uv * vec2(float(SZ.x) / float(SZ.y), 1.0) * 2.0;
    vec4 c = S(p);
    vec4 lap = -c
        + 0.2  * (S(p + ivec2(1, 0)) + S(p - ivec2(1, 0)) + S(p + ivec2(0, 1)) + S(p - ivec2(0, 1)))
        + 0.05 * (S(p + ivec2(1, 1)) + S(p + ivec2(-1, 1)) + S(p + ivec2(1, -1)) + S(p + ivec2(-1, -1)));
    vec4 s = texture(sTD2DInputs[0], uv - velocity(w, uv) * 0.3 * uTD2DInfos[0].res.xy);
    float m = (vnoise(w * 1.7 + vec2(uFlow.w * 0.03, 0.0)) - 0.5) * uRD.w;
    float F = uRD.x + m * 0.012;
    float K = uRD.y + m * 0.004;
    float dt = uRD.z;
    float visc = 1.0 - 0.3 * uFlow.z;
    float uvv = s.r * s.g * s.g;
    float U = s.r + dt * (1.0 * visc * lap.r - uvv + F * (1.0 - s.r));
    float V = s.g + dt * (0.5 * visc * lap.g + uvv - (F + K) * s.g);
    float B = s.b + 0.06 * lap.b;
    float A = s.a * 0.985 + 0.2 * lap.a;
    fragColor = TDOutputSwizzle(clamp(vec4(U, V, B, A), 0.0, 1.0));
}
'''

DISPLAY = r'''// Look: bump-lit tubes coloured by the camera palette, rim light, energy glow
uniform vec4 uLook;     // hue shift, time, show inputs, role
uniform vec3 uHues;
uniform vec2 uLevel;
uniform float uMirror;
out vec4 fragColor;
''' + HELPERS + PAL_GLSL + r'''
float V(vec2 uv){ return texture(sTD2DInputs[0], uv).g; }
void main(){
    vec2 uv = vUV.st;
    vec4 s = texture(sTD2DInputs[0], uv);
    vec2 px = uTD2DInfos[0].res.xy * 1.2;
    float gx = V(uv + vec2(px.x, 0.0)) - V(uv - vec2(px.x, 0.0));
    float gy = V(uv + vec2(0.0, px.y)) - V(uv - vec2(0.0, px.y));
    vec3 n = normalize(vec3(-gx * 6.0, -gy * 6.0, 1.0));
    vec3 L = normalize(vec3(-0.45, 0.55, 0.7));
    float diff = max(dot(n, L), 0.0);
    float spec = pow(max(dot(reflect(-L, n), vec3(0.0, 0.0, 1.0)), 0.0), 28.0);
    float body = smoothstep(0.1, 0.32, s.g);
    float rim = smoothstep(0.035, 0.0, abs(s.g - 0.16));
    float hue = fract(palHue(clamp(s.b, 0.0, 1.0), uHues) + uLook.x + 0.05 * (vnoise(uv * 3.0 + uLook.y * 0.02) - 0.5));
    vec3 col = hsv2rgb(vec3(hue, 0.85, 1.0));
    vec3 core = mix(col, vec3(1.0), 0.25 * smoothstep(0.3, 0.45, s.g));
    vec3 bg = hsv2rgb(vec3(fract(hue + 0.06), 0.7, 0.12 + 0.04 * sin(uLook.y * 0.3 + uv.x * 3.0)));
    vec3 c = mix(bg, core * (0.35 + 0.85 * diff), body) + spec * 0.55 * body + col * rim * 0.45 + col * s.a * 0.25 * body;
    vec2 d = uv - 0.5;
    c *= 1.0 - 0.35 * dot(d, d);

    // proof-of-input square: left = input 1, right = input 2 (and level bar)
    if (uLook.z > 0.5) {
        vec2 res = uTDOutputInfo.res.zw;
        float Q = res.y * 0.3;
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
                float hb = floor((h.x - 0.06) / 0.88 * 3.0);
                box = hsv2rgb(vec3(hb < 1.0 ? uHues.x : (hb < 2.0 ? uHues.y : uHues.z), 0.85, 1.0));
            }
            float bw = 3.0 / Q;
            if (q.x < bw || q.y < bw || q.x > 1.0 - bw || q.y > 1.0 - bw || abs(q.x - 0.5) < bw * 0.5) box = vec3(0.85);
            c = box;
        }
    }
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

BLOOM = r'''// in0 = display, in1 = blurred bright copy
uniform float uGlow;
out vec4 fragColor;
void main(){
    vec3 a = texture(sTD2DInputs[0], vUV.st).rgb;
    vec3 b = texture(sTD2DInputs[1], vUV.st).rgb;
    fragColor = TDOutputSwizzle(vec4(a + b * uGlow, 1.0));
}
'''

DENSITY = r'''// Average living matter (V): left half -> r, right half -> g
out vec4 fragColor;
float avgV(vec4 rect){
    float acc = 0.0;
    for (int i = 0; i < 24; i++)
        for (int j = 0; j < 24; j++)
            acc += texture(sTD2DInputs[0], rect.xy + (vec2(i, j) + 0.5) / 24.0 * rect.zw).g;
    return acc / 576.0;
}
void main(){ fragColor = vec4(avgV(vec4(0.0, 0.0, 0.5, 1.0)), avgV(vec4(0.5, 0.0, 0.5, 1.0)), 0.0, 1.0); }
'''

# ---------------------------------------------------------------- python DATs
PALETTE = r'''# Top-3 hues of the camera (pool) or of each pool stream (wall) -> palette CHOP, smoothed
DEFAULT = (0.60, 0.80, 0.07)
def role():
    return parent().par.Role.eval()

def peaks(top, k=3, sep=4):
    try:
        a = [float(v) for v in top.numpyArray()[0, :, 0]]
    except Exception:
        return []
    n = len(a)
    if n == 0 or max(a) < 0.002:
        return []
    sm = [0.25 * a[(i - 1) % n] + 0.5 * a[i] + 0.25 * a[(i + 1) % n] for i in range(n)]
    out = []
    for _ in range(k):
        i = max(range(n), key=lambda j: sm[j])
        if sm[i] <= 0.15 * max(a):
            break
        out.append((i + 0.5) / n)
        for d in range(-sep, sep + 1):
            sm[(i + d) % n] = -1.0
    return out

def hmix(a, b, t):
    d = (b - a + 0.5) % 1.0 - 0.5
    return (a + d * t) % 1.0

def onFrameStart(frame):
    if frame % 6:
        return
    has1 = op('cam1').par.index.eval() == 1
    has2 = op('cam2').par.index.eval() == 1
    if role() == 'wall':
        p1 = peaks(op('hist1')) if has1 else []
        p2 = peaks(op('hist2')) if has2 else []
        a = p1[0] if p1 else DEFAULT[2]
        c = p2[0] if p2 else DEFAULT[0]
        if abs((c - a + 0.5) % 1.0 - 0.5) < 0.12:   # same colour in both pools -> complementary
            c = (a + 0.45) % 1.0
        tgt = (a, hmix(a, c, 0.5), c)
    else:
        p = peaks(op('hist1')) if has1 else []
        tgt = list(p) + [None] * (3 - len(p))
        base = tgt[0] if tgt[0] is not None else DEFAULT[0]
        fill = [base, (base + 0.2) % 1.0, (base - 0.47) % 1.0]
        tgt = [t if t is not None else (DEFAULT[i] if not p else fill[i]) for i, t in enumerate(tgt)]
    pal = op('palette')
    for i, t in enumerate(tgt):
        p = getattr(pal.par, 'const%dvalue' % i)
        p.val = hmix(p.eval(), t, 0.15)
    return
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
    if par.name in ('Role', 'Simw'):
        op('world_fb').par.resetpulse.pulse()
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
            'resolution': '%dx%d' % (r[0].eval(), r[1].eval()),
            'ndi_sources': ', '.join(n1.par.name.menuNames) or 'none found',
            'ndi_in1': '%s %dx%d' % (n1.par.name.eval() or '-', n1.width, n1.height),
            'ndi_in2': '%s %dx%d' % (n2.par.name.eval() or '-', n2.width, n2.height),
            'ndi_out': op('ndi_out').par.name.eval() if op('ndi_out').par.active.eval() else 'off',
            'osc': 'port %d, %d channels' % (int(parent().par.Oscport.eval()), op('osc_in').numChans),
            'palette': ' '.join('%.2f' % pal[i].eval() for i in range(3)),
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
    for n in ('Ndiextraips', 'Oscport', 'Ndisource1', 'Ndisource2', 'Role'):
        if hasattr(old.par, n):
            keep[n] = getattr(old.par, n).eval()
    old.destroy()

ca = place(cc.create(td.baseCOMP, 'ca'), 0, 2)
ca.color = (0.15, 0.45, 0.35)
ip = ca.appendCustomPage('Setup')
addmenu(ip, 'Role', 'Role', ['pool1', 'pool2', 'wall'], ['LED pool 1', 'LED pool 2', 'Projector wall'],
        keep.get('Role') if keep.get('Role') in ('pool1', 'pool2', 'wall') else 'pool1')
addstr(ip, 'Ndisource1', 'NDI source 1 contains (pool: camera, wall: pool 1)', keep.get('Ndisource1', 'iPhone'))
addstr(ip, 'Ndisource2', 'NDI source 2 contains (wall: pool 2)', keep.get('Ndisource2', 'NODE_POOL2'))
addstr(ip, 'Ndiextraips', 'NDI extra IPs (sender IPs)', keep.get('Ndiextraips', ''))
addnum(ip, 'int', 'Oscport', 'OSC in port', int(keep.get('Oscport', 7001)), 1024, 65535)
addtog(ip, 'Mirror', 'Mirror camera', True)
addnum(ip, 'int', 'Simw', 'Sim resolution (pool side)', 640, 128, 2048)
addnum(ip, 'float', 'Glow', 'Glow', 0.6, 0, 2)
add_controls(ca)
ca.par.Gravity.default = ca.par.Gravity.val = 0.35
ca.par.Showinputs.default = ca.par.Showinputs.val = False

C = 'parent().par.'
ROLE = "(1 if %sRole.eval() == 'wall' else 0)" % C

def cdat(name, text, x, y, optype=td.textDAT):
    d = place(ca.create(optype, name), x, y)
    d.text = text
    return d

frags = {k: cdat(k + '_frag', v, i, -1) for i, (k, v) in enumerate(
    (('hist', HIST), ('init', INIT), ('inject', INJECT), ('step', STEP), ('display', DISPLAY), ('bloom', BLOOM), ('density', DENSITY)))}
pick = cdat('ndi_pick', NDI_PICK, 0, -2, td.executeDAT); P(pick, 'framestart', True)
palx = cdat('palette_exec', PALETTE, 1, -2, td.executeDAT); P(palx, 'framestart', True)
lg = cdat('logger', LOGGER, 2, -2, td.executeDAT); P(lg, 'start', True); P(lg, 'framestart', True)

pal = place(ca.create(td.constantCHOP, 'palette'), 3, -2)
for i, (nm, v) in enumerate((('h1', 0.60), ('h2', 0.80), ('h3', 0.07))):
    P(pal, 'const%dname' % i, nm); P(pal, 'const%dvalue' % i, v)
HUES = ["op('palette')[%d].eval()" % i for i in range(3)]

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
    P(hist, 'pixeldat', frags['hist'].path); res(hist, 36, 1); M(hist, 'format', ['rgba32float'])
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

# ---- world simulation (pool: Simw x Simw, wall: 3*Simw x 3*Simw/4)
SIMW = "(%sSimw.eval() * 3 if %s else %sSimw.eval())" % (C, ROLE, C)
SIMH = "(int(%sSimw.eval() * 3 / 4) if %s else %sSimw.eval())" % (C, ROLE, C)
init = place(ca.create(td.glslTOP, 'init'), 5, 0)
P(init, 'pixeldat', frags['init'].path); res(init, SIMW, SIMH); M(init, 'format', ['rgba32float'])
fb = place(ca.create(td.feedbackTOP, 'world_fb'), 6, 0); wire(fb, init)
inj = place(ca.create(td.glslTOP, 'inject'), 7, 0); wire(inj, fb, cams[0], cams[1])
P(inj, 'pixeldat', frags['inject'].path); M(inj, 'format', ['rgba32float'])
uniforms(inj, [
    ('uLevel', [levels[0], levels[1]]),
    ('uSeed', [C + 'Audioseed.eval()', 'float(%sCamseed.eval())' % C, C + 'Camthresh.eval()', 'absTime.frame']),
    ('uRole', [ROLE, 'float(%sMirror.eval())' % C, "op('cam1').par.index.eval()", "op('cam2').par.index.eval()"]),
    ('uHues', HUES),
])
prev = inj
for i in range(STEPS):
    st = place(ca.create(td.glslTOP, 'step%d' % (i + 1)), 8 + i // 2, i % 2)
    wire(st, prev)
    P(st, 'pixeldat', frags['step'].path); M(st, 'format', ['rgba32float']); M(st, 'inputfiltertype', ['linear'])
    uniforms(st, [
        ('uRD', [C + 'Feed.eval()', C + 'Kill.eval()', '0 if %sPause.eval() else %sSpeed.eval()' % (C, C), C + 'Mutation.eval()']),
        ('uFlow', ['0 if %sPause.eval() else %sGravity.eval()' % (C, C), C + 'Swirl.eval()', C + 'Viscosity.eval()', 'absTime.seconds']),
        ('uRole', [ROLE]),
    ])
    prev = st
P(fb, 'top', prev.path)
world = place(ca.create(td.nullTOP, 'world'), 9 + STEPS // 2, 0); wire(world, prev)

disp = place(ca.create(td.glslTOP, 'display'), 10 + STEPS // 2, 0); wire(disp, world, cams[0], cams[1])
P(disp, 'pixeldat', frags['display'].path)
res(disp, "op('../resolution')[0]", "op('../resolution')[1]")
M(disp, 'format', ['rgba8fixed']); M(disp, 'inputfiltertype', ['linear'])
uniforms(disp, [
    ('uLook', [C + 'Hue.eval()', 'absTime.seconds', 'float(%sShowinputs.eval())' % C, ROLE]),
    ('uHues', HUES),
    ('uLevel', [levels[0], levels[1]]),
    ('uMirror', ['float(%sMirror.eval())' % C]),
])
lo = place(ca.create(td.resolutionTOP, 'glow_small'), 10 + STEPS // 2, 1); wire(lo, disp)
res(lo, "max(1, int(op('display').width / 6))", "max(1, int(op('display').height / 6))")
bl = place(ca.create(td.blurTOP, 'glow_blur'), 11 + STEPS // 2, 1); wire(bl, lo); P(bl, 'size', 10)
bloom = place(ca.create(td.glslTOP, 'bloom'), 11 + STEPS // 2, 0); wire(bloom, disp, bl)
P(bloom, 'pixeldat', frags['bloom'].path); M(bloom, 'format', ['rgba8fixed'])
uniforms(bloom, [('uGlow', [C + 'Glow.eval()'])])
out_top = place(ca.create(td.outTOP, 'out1'), 12 + STEPS // 2, 0); wire(out_top, bloom)

# ---- pools publish their look over NDI for the wall
nsm = place(ca.create(td.resolutionTOP, 'ndi_small'), 12 + STEPS // 2, 1); wire(nsm, bloom); res(nsm, 800, 800)
no = place(ca.create(td.ndioutTOP, 'ndi_out'), 13 + STEPS // 2, 1); wire(no, nsm)
P(no, 'name', expr="'NODE_POOL1' if %sRole.eval() == 'pool1' else 'NODE_POOL2'" % C)
P(no, 'active', expr=ROLE + ' == 0')

# ---- generative drone
dens = place(ca.create(td.glslTOP, 'density'), 10 + STEPS // 2, 4); wire(dens, world)
P(dens, 'pixeldat', frags['density'].path); res(dens, 1, 1); M(dens, 'format', ['rgba32float'])
dchop = place(ca.create(td.toptoCHOP, 'dens'), 11 + STEPS // 2, 4); P(dchop, 'top', dens.path)
drones = []
for side, freq, chan, col in (('l', 110.0, 'r', 0), ('r', 82.41, 'g', 1)):
    o = place(ca.create(td.audiooscillatorCHOP, 'drone_' + side), 12 + STEPS // 2, 4 + col)
    M(o, 'wavetype', ['sin'])
    P(o, 'frequency', freq)
    P(o, 'amp', expr="min(1.0, op('dens')['%s'].eval() * 4.0) * %sVolume.eval() * 0.3" % (chan, C))
    drones.append(o)
ren_l = place(ca.create(td.renameCHOP, 'drone_l_ch'), 13 + STEPS // 2, 4); wire(ren_l, drones[0])
P(ren_l, 'renamefrom', '*'); P(ren_l, 'renameto', 'chan1')
ren = place(ca.create(td.renameCHOP, 'drone_r_ch'), 13 + STEPS // 2, 5); wire(ren, drones[1])
P(ren, 'renamefrom', '*'); P(ren, 'renameto', 'chan2')
mrg = place(ca.create(td.mergeCHOP, 'drone'), 14 + STEPS // 2, 4); wire(mrg, ren_l, ren)
out_chop = place(ca.create(td.outCHOP, 'out2'), 15 + STEPS // 2, 4); wire(out_chop, mrg)

# ---- OSC in + reset
osc_in = place(ca.create(td.oscinCHOP, 'osc_in'), 0, 7)
P(osc_in, 'port', expr=C + 'Oscport')
oe = cdat('osc_exec', OSC_RAW, 1, 7, td.chopexecuteDAT)
P(oe, 'chop', osc_in.path)
for t in ('offtoon', 'whileon', 'ontooff', 'whileoff'):
    P(oe, t, False)
P(oe, 'valuechange', True)
pe = cdat('reset_exec', RESET, 2, 7, td.parameterexecuteDAT)
P(pe, 'op', ca.path); P(pe, 'pars', 'Reset Role Simw'); P(pe, 'onpulse', True); P(pe, 'valuechange', True); P(pe, 'custom', True)

for c in ca.outputConnectors:
    try:
        tgt = cc.op('out1') if c.outOP.isTOP else cc.op('out2')
        c.connect(tgt.inputConnectors[0])
    except Exception as e:
        WARN.append('connect %s: %s' % (c, e))

print('[v5] built', ca.path, 'role', ca.par.Role.eval())
print('[v5] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
