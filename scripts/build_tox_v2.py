# NODE hackathon - .tox v2: video is never stretched or cropped (contain-fit, or
# native pixels), leftover space gets a simple animated fill, logging to NODE's
# app log, unique NDI name, then exports the .tox.
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_tox_v2.py').read())
import td, socket

WARN = []
TOX_PATH = '/Users/roshannadhani/Downloads/node_ca_v2.tox'
NDI_NAME = 'RO5H_CA_CAM'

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

CAMMAP = r'''
// Where the camera sits on this surface. Never stretched or cropped:
// fit 0 = contain (as large as fits), fit 1 = native pixels (1 video px = 1 surface px).
// Returns (camera u, camera v, inside-video flag).
vec3 camMap(vec2 uv){
    vec2 camRes = uTD2DInfos[1].res.zw * vec2(uCamRect.y, 1.0);
    float s = (uCamRect.w > 0.5) ? 1.0 : min(uOutRes.x / camRes.x, uOutRes.y / camRes.y);
    vec2 size = camRes * s / uOutRes;
    vec2 c = (uv - 0.5) / size + 0.5;
    float inside = step(0.0, c.x) * step(c.x, 1.0) * step(0.0, c.y) * step(c.y, 1.0);
    if (uCamRect.z > 0.5) c.x = 1.0 - c.x;
    return vec3(uCamRect.x + c.x * uCamRect.y, c.y, inside);
}
'''

LIFE = r'''// Game of Life placeholder CA. in0 = previous state (feedback), in1 = camera
uniform float uAudio;      // audio level (after gain)
uniform float uAudioSeed;  // how strongly audio spawns cells
uniform float uCamSeed;    // 1 = camera brightness spawns cells
uniform float uCamThresh;  // brightness threshold
uniform float uStep;       // frames per generation
uniform float uFrame;
uniform float uPause;
uniform vec4 uCamRect;     // x0, width, mirror, fit
uniform vec2 uOutRes;      // surface resolution (px)
out vec4 fragColor;
ivec2 SZ;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float cell(ivec2 p){ p = (p + SZ) % SZ; return step(0.5, texelFetch(sTD2DInputs[0], p, 0).r); }
''' + CAMMAP + r'''
void main(){
    SZ = ivec2(uTD2DInfos[0].res.zw);
    ivec2 p = ivec2(gl_FragCoord.xy);
    float c = cell(p);
    float next = c;
    bool stepNow = (uPause < 0.5) && (mod(uFrame, max(uStep, 1.0)) < 0.5);
    if (stepNow) {
        float n = 0.0;
        for (int i = -1; i <= 1; i++)
            for (int j = -1; j <= 1; j++)
                if (i != 0 || j != 0) n += cell(p + ivec2(i, j));
        next = (c > 0.5) ? ((n > 1.5 && n < 3.5) ? 1.0 : 0.0) : ((n > 2.5 && n < 3.5) ? 1.0 : 0.0);
        vec2 uv = vUV.st;
        float t = fract(uFrame * 0.6180339);
        if (uCamSeed > 0.5) {
            vec3 cm = camMap(uv);
            if (cm.z > 0.5) {
                float lum = dot(texture(sTD2DInputs[1], cm.xy).rgb, vec3(0.299, 0.587, 0.114));
                if (lum > uCamThresh && hash(uv * 537.0 + t * 91.0) < 0.08) next = 1.0;
            }
        }
        if (hash(uv * 311.0 + t * 47.0 + 3.1) < clamp(uAudio, 0.0, 1.0) * uAudioSeed * 0.03) next = 1.0;
    }
    fragColor = TDOutputSwizzle(vec4(vec3(next), 1.0));
}
'''

DISPLAY = r'''// Final surface image. in0 = life state, in1 = camera
uniform float uHue;
uniform float uCamOp;
uniform float uLevel;
uniform float uTime;
uniform vec4 uCamRect;     // x0, width, mirror, fit
uniform vec2 uOutRes;      // surface resolution (px)
out vec4 fragColor;
vec3 hsv2rgb(vec3 c){
    vec3 p = abs(fract(c.xxx + vec3(0.0, 2.0/3.0, 1.0/3.0)) * 6.0 - 3.0);
    return c.z * mix(vec3(1.0), clamp(p - 1.0, 0.0, 1.0), c.y);
}
''' + CAMMAP + r'''
// Simple fill for the space the video doesn't cover: slow flowing bands that
// brighten with the audio level.
vec3 fillGfx(vec2 uv, float lv){
    vec2 p = uv * uOutRes / uOutRes.y;
    float w = sin(p.x * 10.0 - uTime * 0.5 + sin(p.y * 4.0 + uTime * 0.35) * 1.2);
    float bands = smoothstep(0.55, 1.0, w);
    vec3 col = hsv2rgb(vec3(fract(uHue + 0.5 + p.y * 0.05), 0.55, 1.0));
    return col * (0.04 + 0.12 * bands) * (1.0 + 2.0 * lv);
}
void main(){
    vec2 uv = vUV.st;
    ivec2 gp = ivec2(uv * uTD2DInfos[0].res.zw);
    float alive = texelFetch(sTD2DInputs[0], gp, 0).r;
    float lv = clamp(uLevel, 0.0, 1.0);
    vec3 cm = camMap(uv);
    vec3 base = (cm.z > 0.5) ? texture(sTD2DInputs[1], cm.xy).rgb * uCamOp : fillGfx(uv, lv);
    vec3 col = hsv2rgb(vec3(fract(uHue + uv.x * 0.15 + lv * 0.3), 0.75, 0.6 + 0.4 * lv));
    fragColor = TDOutputSwizzle(vec4(mix(base, col, alive), 1.0));
}
'''

SURFACE = r'''# Which NODE surface this .tox is rendering.
# Surface par: auto (by aspect: wide = wall, square = pool 1), wall, pool1, pool2
def name():
    s = parent().par.Surface.eval()
    if s != 'auto':
        return s
    r = op('../resolution')
    w, h = r[0].eval(), r[1].eval()
    return 'wall' if w / max(h, 1) > 1.5 else 'pool1'

def rect():
    """(left, width, mirror, fit) for the camera. Full frame, never cropped."""
    mir = 1.0 if parent().par.Mirror.eval() else 0.0
    fit = 1.0 if parent().par.Videofit.eval() == 'native' else 0.0
    return (0.0, 1.0, mir, fit)

def hueoffset():
    return {'wall': 0.0, 'pool1': 0.12, 'pool2': -0.12}[name()]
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
    _log('[ca] started')
    return

def onFrameStart(frame):
    if frame % 60:
        return
    try:
        r = op('../resolution')
        n = op('ndi_in')
        state = {
            'resolution': '%dx%d' % (r[0].eval(), r[1].eval()),
            'surface': op('surface').module.name(),
            'ndi_sources': ', '.join(n.par.name.menuNames) or 'none found',
            'ndi_in': '%s %dx%d' % (n.par.name.eval() or '-', n.width, n.height),
            'osc': 'port %d, %d channels' % (int(parent().par.Oscport.eval()), op('osc_in').numChans),
        }
        for k, v in state.items():
            if _last.get(k) != v:
                _last[k] = v
                _log('[ca] %s: %s' % (k, v))
    except Exception as e:
        _log('[ca] logger error: %s' % e)
    return
'''

ca = op('/template/custom_content/ca')
m = op('/node_mvp')

# --- params
ip = [pg for pg in ca.customPages if pg.name == 'Input'][0]
if not hasattr(ca.par, 'Videofit'):
    p = ip.appendMenu('Videofit', label='Video fit')[0]
    p.menuNames = ['contain', 'native']
    p.menuLabels = ['Fit (no crop, no stretch)', 'Native pixels (1:1)']
    p.default = p.val = 'contain'

# --- shaders + uniforms
ca.op('life_frag').text = LIFE
ca.op('display_frag').text = DISPLAY
ca.op('surface').text = SURFACE
C = 'parent().par.'
LVL = "(op('audio_level')[0].eval() if op('audio_level').numChans else 0)"
RECT = ["op('surface').module.rect()[%d]" % i for i in range(4)]
RES = ["op('../resolution')[0]", "op('../resolution')[1]"]
uniforms(ca.op('life'), [
    ('uAudio', [LVL]),
    ('uAudioSeed', [C + 'Audioseed.eval()']),
    ('uCamSeed', ['float(' + C + 'Camseed.eval())']),
    ('uCamThresh', [C + 'Camthresh.eval()']),
    ('uStep', [C + 'Speed.eval()']),
    ('uFrame', ['absTime.frame']),
    ('uPause', ['float(' + C + 'Pause.eval())']),
    ('uCamRect', RECT),
    ('uOutRes', RES),
])
uniforms(ca.op('sim_display'), [
    ('uHue', ["(%sHue.eval() + op('surface').module.hueoffset()) %% 1.0" % C]),
    ('uCamOp', [C + 'Camopacity.eval()']),
    ('uLevel', [LVL]),
    ('uTime', ['absTime.seconds']),
    ('uCamRect', RECT),
    ('uOutRes', RES),
])
# camera is sampled smoothly; cells are read with texelFetch so they stay crisp
for p in ('inputfiltertype',):
    try:
        ca.op('sim_display').par.inputfiltertype = 'linear'
    except Exception as e:
        WARN.append('filter: %s' % e)

# show more of the video by default
ca.par.Camopacity = 0.6
m.op('controls').par.Camopacity = 0.6

# --- logger
lg = ca.op('logger') or ca.create(td.executeDAT, 'logger')
lg.nodeX, lg.nodeY = 0, 320
lg.text = LOGGER
P(lg, 'start', True)
P(lg, 'framestart', True)
P(lg, 'active', True)

# --- unique NDI name + this laptop's IP as an explicit NDI address
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(('8.8.8.8', 80))
    laptop_ip = s.getsockname()[0]
finally:
    s.close()
m.par.Ndiname = NDI_NAME
ca.par.Ndisource = NDI_NAME
ca.par.Ndiextraips = laptop_ip

ca.op('life_fb').par.resetpulse.pulse()

# --- export
errs = [(o.path, o.errors()) for o in op('/template').findChildren() if o.errors()]
op('/template').save(TOX_PATH)
print('[v2] laptop IP %s, NDI name %s' % (laptop_ip, NDI_NAME))
print('[v2] exported', TOX_PATH)
print('[v2] template errors:', errs)
print('[v2] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
