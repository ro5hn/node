# NODE hackathon MVP — build script for TouchDesigner (2023+/2025 builds)
# Builds /node_mvp (or /project1/node_mvp): audio + camera input checks, a GPU
# Game-of-Life placeholder, 3 display outputs + a touch control panel, OSC in.
# Run inside TD:  exec(open('/path/to/build_node_mvp.py').read())
# Re-running is safe: it deletes and rebuilds node_mvp.

WARN = []

def P(o, name, val=None, expr=None):
    p = getattr(o.par, name, None)
    if p is None:
        WARN.append('%s: no par "%s"' % (o.path, name))
        return None
    try:
        if expr is not None:
            p.expr = expr
            p.mode = ParMode.EXPRESSION
        else:
            p.val = val
    except Exception as e:
        WARN.append('%s.%s: %s' % (o.path, name, e))
    return p

def M(o, name, keys):
    """Set a menu par to the first menu entry matching one of keys (exact or substring)."""
    p = getattr(o.par, name, None)
    if p is None:
        WARN.append('%s: no menu par "%s"' % (o.path, name))
        return
    names = list(p.menuNames)
    for k in keys:
        for mn in names:
            if k == mn or k in mn.lower():
                p.val = mn
                return
    WARN.append('%s.%s: none of %s in %s' % (o.path, name, keys, names))

def wire(dst, *srcs):
    for i, s in enumerate(srcs):
        try:
            dst.inputConnectors[i].connect(s)
        except Exception as e:
            WARN.append('wire %s -> %s[%d]: %s' % (s.path, dst.path, i, e))

def uniforms(g, specs):
    try:
        g.seq.vec.numBlocks = max(len(specs), 1)
    except Exception:
        pass
    for i, (uname, vals) in enumerate(specs):
        P(g, 'vec%dname' % i, uname)
        for comp, v in zip('xyzw', vals):
            if isinstance(v, str):
                P(g, 'vec%dvalue%s' % (i, comp), expr=v)
            else:
                P(g, 'vec%dvalue%s' % (i, comp), v)

def res(o, w_expr, h_expr):
    M(o, 'outputresolution', ['custom'])
    P(o, 'resolutionw', expr=w_expr)
    P(o, 'resolutionh', expr=h_expr)

# ---------------------------------------------------------------- GLSL sources
LIFE = r'''// Game of Life placeholder CA. in0 = previous state (feedback), in1 = camera
uniform float uAudio;      // audio level (after gain)
uniform float uAudioSeed;  // how strongly audio spawns cells
uniform float uCamSeed;    // 1 = camera brightness spawns cells
uniform float uCamThresh;  // brightness threshold
uniform float uStep;       // frames per generation
uniform float uFrame;
uniform float uPause;
out vec4 fragColor;
ivec2 SZ;
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float cell(ivec2 p){ p = (p + SZ) % SZ; return step(0.5, texelFetch(sTD2DInputs[0], p, 0).r); }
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
            float lum = dot(texture(sTD2DInputs[1], uv).rgb, vec3(0.299, 0.587, 0.114));
            if (lum > uCamThresh && hash(uv * 537.0 + t * 91.0) < 0.08) next = 1.0;
        }
        if (hash(uv * 311.0 + t * 47.0 + 3.1) < clamp(uAudio, 0.0, 1.0) * uAudioSeed * 0.03) next = 1.0;
    }
    fragColor = TDOutputSwizzle(vec4(vec3(next), 1.0));
}
'''

DISPLAY = r'''// Colourise the CA for the big display. in0 = life state, in1 = camera
uniform float uHue;
uniform float uCamOp;
uniform float uLevel;
out vec4 fragColor;
vec3 hsv2rgb(vec3 c){
    vec3 p = abs(fract(c.xxx + vec3(0.0, 2.0/3.0, 1.0/3.0)) * 6.0 - 3.0);
    return c.z * mix(vec3(1.0), clamp(p - 1.0, 0.0, 1.0), c.y);
}
void main(){
    vec2 uv = vUV.st;
    float alive = texture(sTD2DInputs[0], uv).r;
    vec3 cam = texture(sTD2DInputs[1], uv).rgb;
    float lv = clamp(uLevel, 0.0, 1.0);
    vec3 col = hsv2rgb(vec3(fract(uHue + uv.x * 0.15 + lv * 0.3), 0.75, 0.6 + 0.4 * lv));
    fragColor = TDOutputSwizzle(vec4(mix(cam * uCamOp, col, alive), 1.0));
}
'''

CAMVIEW = r'''// Camera check: pixels above the seed threshold are tinted green. in0 = camera
uniform float uThresh;
out vec4 fragColor;
void main(){
    vec2 uv = vUV.st;
    vec3 cam = texture(sTD2DInputs[0], uv).rgb;
    float lum = dot(cam, vec3(0.299, 0.587, 0.114));
    vec3 c = (lum > uThresh) ? mix(cam, vec3(0.2, 1.0, 0.6), 0.45) : cam;
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

AUDIOVIEW = r'''// Audio check: spectrum bars (bottom) + RMS level bar (top). in0 = spectrum CHOP as texture
uniform float uLevel;
out vec4 fragColor;
void main(){
    vec2 uv = vUV.st;
    ivec2 sz = ivec2(uTD2DInfos[0].res.zw);
    int x = int(clamp(uv.x, 0.0, 0.999) * float(sz.x));  // spectrum is already log-spaced
    float s = clamp(texelFetch(sTD2DInputs[0], ivec2(x, 0), 0).r, 0.0, 1.0);
    vec3 c = vec3(0.03);
    float split = 0.85;
    if (uv.y < split) {
        if (uv.y / split < s) c = mix(vec3(0.1, 0.5, 1.0), vec3(1.0, 0.3, 0.6), uv.x);
    } else {
        c = (uv.x < clamp(uLevel, 0.0, 1.0)) ? vec3(0.2, 1.0, 0.4) : vec3(0.12);
    }
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

OUTSTAGE = r'''// Output stage: optional ID border + label. in0 = content, in1 = label text
uniform vec3 uBorder;
uniform float uShowId;
out vec4 fragColor;
void main(){
    vec2 uv = vUV.st;
    vec3 c = texture(sTD2DInputs[0], uv).rgb;
    if (uShowId > 0.5) {
        vec2 r = uTDOutputInfo.res.zw;
        vec2 f = gl_FragCoord.xy;
        float b = max(6.0, r.y * 0.012);
        if (f.x < b || f.y < b || f.x > r.x - b || f.y > r.y - b) c = uBorder;
        vec4 t = texture(sTD2DInputs[1], uv);
        c = c * (1.0 - t.a) + t.rgb;
    }
    fragColor = TDOutputSwizzle(vec4(c, 1.0));
}
'''

STATUS_FN = r'''# Builds the status line shown on the control panel
def status():
    parts = []
    try:
        raw = op('audio_raw')
        lv = raw[0].eval() if raw.numChans else 0.0
        parts.append('AUDIO %s  rms %.4f' % ('OK' if lv > 0.0005 else 'SILENT?', lv))
    except Exception:
        parts.append('AUDIO ERR')
    try:
        cam = op('cam')
        avg = op('cam_avg')
        vals = []
        for ch in avg.chans():
            vals.extend(ch.vals)
        b = sum(vals) / max(1, len(vals))
        parts.append('CAM %dx%d  bright %.2f' % (cam.width, cam.height, b))
    except Exception:
        parts.append('CAM ERR')
    try:
        fps = op('perform')['fps']
        parts.append('FPS %d' % int(fps.eval()) if fps is not None else 'FPS ?')
    except Exception:
        parts.append('FPS ?')
    try:
        parts.append('OSC :%d' % int(op('osc_in').par.port.eval()))
    except Exception:
        pass
    return '     '.join(parts)
'''

WIN_CTRL = r'''# Opens / closes the output windows. Called from setup_exec pulses.
WINS = [  # window COMP, monitor par on node_mvp, source op, test-mode scale
    ('win_big',    'Bigmon',    'out_big',    0.2),
    ('win_small1', 'Small1mon', 'out_small1', 0.2),
    ('win_small2', 'Small2mon', 'out_small2', 0.2),
    ('win_panel',  'Panelmon',  'panel',      1.0),
]

def _set(o, names, val):
    for n in names:
        p = getattr(o.par, n, None)
        if p is not None:
            try:
                p.val = val
                return True
            except Exception:
                pass
    return False

def _menu(o, names, keys):
    for n in names:
        p = getattr(o.par, n, None)
        if p is None or not p.isMenu:
            continue
        for k in keys:
            for mn in p.menuNames:
                if k == mn or k in mn.lower():
                    p.val = mn
                    return True
    return False

def list_monitors():
    for i, m in enumerate(monitors):
        print('[node_mvp] monitor %d: %sx%s %s' % (i, getattr(m, 'width', '?'), getattr(m, 'height', '?'),
              'PRIMARY' if getattr(m, 'isPrimary', False) else ''))

def open_all():
    m = me.parent()
    test = bool(m.par.Testmode.eval())
    n = len(monitors)
    x = 40
    for wn, monpar, srcname, scale in WINS:
        w = m.op(wn)
        src = m.op(srcname)
        if w is None or src is None:
            continue
        if test:
            ww, hh = int(src.width * scale), int(src.height * scale)
            _set(w, ['display', 'monitor'], 0)
            _set(w, ['borders'], True)
            _menu(w, ['size'], ['custom'])
            _set(w, ['winw'], ww)
            _set(w, ['winh'], hh)
            _set(w, ['winoffsetx'], x)
            _set(w, ['winoffsety'], 60 if srcname != 'panel' else 320)
            if srcname != 'panel':
                x += ww + 20
        else:
            mon = int(getattr(m.par, monpar).eval())
            if mon >= n or mon < 0:
                print('[node_mvp] %s: monitor %d not connected (%d monitors) - skipped' % (wn, mon, n))
                continue
            _set(w, ['display', 'monitor'], mon)
            _set(w, ['borders'], False)
            _menu(w, ['size'], ['fill'])
            _set(w, ['winoffsetx'], 0)
            _set(w, ['winoffsety'], 0)
        _menu(w, ['justifyoffsetto'], ['specifydisplay', 'monitor'])
        w.par.winopen.pulse()
    print('[node_mvp] outputs opened (%s)' % ('test mode, windowed' if test else 'fullscreen'))

def close_all():
    m = me.parent()
    for wn, _, _, _ in WINS:
        w = m.op(wn)
        if w is not None:
            w.par.winclose.pulse()
'''

PEXEC = r'''# Pulse handlers for node_mvp setup + controls
def onPulse(par):
    n = par.name
    if n == 'Openoutputs':
        op('win_ctrl').module.open_all()
    elif n == 'Closeoutputs':
        op('win_ctrl').module.close_all()
    elif n == 'Listmonitors':
        op('win_ctrl').module.list_monitors()
    elif n == 'Reset':
        op('life_fb').par.resetpulse.pulse()
    return

def onValueChange(par, prev):
    return
'''

OSC_EXEC = r'''# Maps incoming OSC (port 7000) onto the controls COMP.
# Address = parameter name, value 0..1. e.g. /hue 0.3, /pause 1, /reset 1, /audiogain 0.5
def onValueChange(channel, sampleIndex, val, prev):
    name = channel.name.split('/')[-1]
    if not name:
        return
    key = name[:1].upper() + name[1:].lower()
    p = getattr(op('controls').par, key, None)
    if p is None:
        return
    if p.isPulse:
        if val > 0.5:
            p.pulse()
    elif p.isToggle:
        p.val = val > 0.5
    else:
        p.val = p.normMin + float(val) * (p.normMax - p.normMin)
    return
'''

README = '''NODE MVP - quick test rig
=========================
1. Select node_mvp -> Setup page. Leave "Test mode" ON at home: outputs open as small
   windows on your laptop. Pulse "Open outputs". Pulse "Close outputs" to close.
2. At the venue: pulse "List monitors" (prints indices in the Textport), set the
   Big / Small 1 / Small 2 / Panel monitor indices, turn Test mode OFF, Open outputs.
3. Each output shows a coloured border + its name/resolution (toggle "Show screen ID").
   red = BIG, green = SMALL 1 (camera check), blue = SMALL 2 (audio check).
4. Control panel: status line (audio rms, camera res/brightness, fps), thumbnails,
   and the controls COMP's parameters as touch sliders.
5. iPad via TouchOSC: send to <laptop IP>:7000, address = control name, value 0..1
   (/audiogain /spectrumgain /audioseed /camseed /camthresh /camopacity /hue /speed
   /pause /reset /showid).
6. The CA is a placeholder (Game of Life in GLSL TOP "life"): loud audio and bright
   camera pixels spawn cells. Replace life_frag with your own rule.
macOS: allow TouchDesigner Camera + Microphone access in System Settings > Privacy.
'''

# ---------------------------------------------------------------- build
ROOT = op('/project1') or op('/')
old = ROOT.op('node_mvp')
if old is not None:
    try:
        op(old.path + '/win_ctrl').module.close_all()
    except Exception:
        pass
    old.destroy()

m = ROOT.create(baseCOMP, 'node_mvp')
m.nodeX, m.nodeY = 0, -600
m.color = (0.15, 0.45, 0.35)

def mk(optype, name, x, y, parent=None):
    o = (parent or m).create(optype, name)
    o.nodeX, o.nodeY = x * 200, -y * 160
    return o

# custom pars: Setup (on node_mvp)
pg = m.appendCustomPage('Setup')
def addnum(page, kind, name, label, val, lo, hi):
    p = (page.appendInt if kind == 'int' else page.appendFloat)(name, label=label)[0]
    p.normMin, p.normMax, p.default, p.val = lo, hi, val, val
    return p
def addtog(page, name, label, val):
    p = page.appendToggle(name, label=label)[0]
    p.default, p.val = val, val
    return p
addtog(pg, 'Testmode', 'Test mode (windowed)', True)
pg.appendPulse('Openoutputs', label='Open outputs')
pg.appendPulse('Closeoutputs', label='Close outputs')
pg.appendPulse('Listmonitors', label='List monitors')
addnum(pg, 'int', 'Bigmon', 'Big monitor #', 1, 0, 8)
addnum(pg, 'int', 'Small1mon', 'Small 1 monitor #', 2, 0, 8)
addnum(pg, 'int', 'Small2mon', 'Small 2 monitor #', 3, 0, 8)
addnum(pg, 'int', 'Panelmon', 'Panel monitor #', 4, 0, 8)
addnum(pg, 'int', 'Bigw', 'Big width', 1920, 64, 8640)
addnum(pg, 'int', 'Bigh', 'Big height', 1080, 64, 4320)
addnum(pg, 'int', 'Smallw', 'Small width', 1280, 64, 3840)
addnum(pg, 'int', 'Smallh', 'Small height', 720, 64, 2160)
addnum(pg, 'int', 'Panelw', 'Panel width', 1920, 320, 3840)
addnum(pg, 'int', 'Panelh', 'Panel height', 1080, 240, 2160)
addnum(pg, 'int', 'Simw', 'Sim grid width', 480, 16, 3840)
addnum(pg, 'int', 'Simh', 'Sim grid height', 270, 16, 2160)

# controls COMP (shown on the panel)
ctrl = mk(baseCOMP, 'controls', 0, 0)
ctrl.color = (0.6, 0.45, 0.1)
cp = ctrl.appendCustomPage('Controls')
addnum(cp, 'float', 'Audiogain', 'Audio gain', 8.0, 0, 40)
addnum(cp, 'float', 'Spectrumgain', 'Spectrum gain', 20.0, 0, 200)
addnum(cp, 'float', 'Audioseed', 'Audio -> cells', 0.5, 0, 1)
addtog(cp, 'Camseed', 'Camera -> cells', True)
addnum(cp, 'float', 'Camthresh', 'Camera threshold', 0.6, 0, 1)
addnum(cp, 'float', 'Camopacity', 'Camera under cells', 0.35, 0, 1)
addnum(cp, 'float', 'Hue', 'Hue', 0.55, 0, 1)
addnum(cp, 'int', 'Speed', 'Frames / generation', 2, 1, 10)
addtog(cp, 'Pause', 'Pause', False)
cp.appendPulse('Reset', label='Reset sim')
addtog(cp, 'Showid', 'Show screen ID', True)

C = "op('controls').par."

# DATs
def dat(name, text, x, y, optype=textDAT):
    d = mk(optype, name, x, y)
    d.text = text
    return d
dat('README', README, 0, -2)
life_frag = dat('life_frag', LIFE, 6, 3)
disp_frag = dat('display_frag', DISPLAY, 7, 3)
cam_frag = dat('camview_frag', CAMVIEW, 7, 5)
aud_frag = dat('audioview_frag', AUDIOVIEW, 7, 7)
out_frag = dat('out_frag', OUTSTAGE, 9, 3)
dat('status_fn', STATUS_FN, 9, 9)
dat('win_ctrl', WIN_CTRL, 1, -2)

for nm, target in (('setup_exec', m), ('ctrl_exec', ctrl)):
    d = mk(parameterexecuteDAT, nm, 2 if nm == 'setup_exec' else 3, -2)
    d.text = PEXEC
    P(d, 'op', target.path)
    P(d, 'pars', '*')
    P(d, 'onpulse', True)
    P(d, 'valuechange', False)
    P(d, 'custom', True)
    P(d, 'builtin', False)
    P(d, 'active', True)

# ---- audio
a_in = mk(audiodeviceinCHOP, 'audio_in', 0, 7); M(a_in, 'ratemode', ['automatic'])
a_rms = mk(analyzeCHOP, 'audio_rms', 1, 7); wire(a_rms, a_in); M(a_rms, 'function', ['rmspower', 'rms'])
a_lag = mk(lagCHOP, 'audio_lag', 2, 7); wire(a_lag, a_rms); P(a_lag, 'lag1', 0.0); P(a_lag, 'lag2', 0.25)
a_raw = mk(nullCHOP, 'audio_raw', 3, 7); wire(a_raw, a_lag)
a_lvl = mk(mathCHOP, 'audio_level', 4, 7); wire(a_lvl, a_raw); P(a_lvl, 'gain', expr=C + 'Audiogain')
spec = mk(audiospectrumCHOP, 'audio_spec', 1, 8); wire(spec, a_in)
spec_g = mk(mathCHOP, 'spec_gain', 2, 8); wire(spec_g, spec); P(spec_g, 'gain', expr=C + 'Spectrumgain')
spec_t = mk(choptoTOP, 'spec_tex', 3, 8); P(spec_t, 'chop', spec_g.path)
perf = mk(performCHOP, 'perform', 0, 10)

LVL = "(op('audio_level')[0].eval() if op('audio_level').numChans else 0)"

# ---- video
cam = mk(videodeviceinTOP, 'cam', 0, 4)
cam_s = mk(resolutionTOP, 'cam_small', 1, 5); wire(cam_s, cam); res(cam_s, '16', '9')
cam_avg = mk(toptoCHOP, 'cam_avg', 2, 5); P(cam_avg, 'top', cam_s.path)

# ---- CA sim
seed = mk(noiseTOP, 'seed', 2, 2); res(seed, 'parent().par.Simw', 'parent().par.Simh')
P(seed, 'period', 0.05)
fb = mk(feedbackTOP, 'life_fb', 3, 2); wire(fb, seed)
life = mk(glslTOP, 'life', 4, 2); wire(life, fb, cam)
P(life, 'pixeldat', life_frag.path)
M(life, 'inputfiltertype', ['nearest'])
P(fb, 'top', life.path)
uniforms(life, [
    ('uAudio', [LVL]),
    ('uAudioSeed', [C + 'Audioseed.eval()']),
    ('uCamSeed', ['float(' + C + 'Camseed.eval())']),
    ('uCamThresh', [C + 'Camthresh.eval()']),
    ('uStep', [C + 'Speed.eval()']),
    ('uFrame', ['absTime.frame']),
    ('uPause', ['float(' + C + 'Pause.eval())']),
])

disp = mk(glslTOP, 'sim_display', 5, 2); wire(disp, life, cam)
P(disp, 'pixeldat', disp_frag.path); res(disp, 'parent().par.Bigw', 'parent().par.Bigh')
M(disp, 'inputfiltertype', ['nearest'])
uniforms(disp, [('uHue', [C + 'Hue.eval()']), ('uCamOp', [C + 'Camopacity.eval()']), ('uLevel', [LVL])])

camv = mk(glslTOP, 'cam_view', 5, 4); wire(camv, cam)
P(camv, 'pixeldat', cam_frag.path); res(camv, 'parent().par.Smallw', 'parent().par.Smallh')
uniforms(camv, [('uThresh', [C + 'Camthresh.eval()'])])

audv = mk(glslTOP, 'audio_view', 5, 8); wire(audv, spec_t)
P(audv, 'pixeldat', aud_frag.path); res(audv, 'parent().par.Smallw', 'parent().par.Smallh')
M(audv, 'inputfiltertype', ['nearest'])
uniforms(audv, [('uLevel', [LVL])])

# ---- output stages
OUTS = [  # name, content, w par, h par, mon par, label, border rgb, row
    ('big', disp, 'Bigw', 'Bigh', 'Bigmon', 'BIG DISPLAY', (1.0, 0.25, 0.25), 2),
    ('small1', camv, 'Smallw', 'Smallh', 'Small1mon', 'SMALL 1 - CAMERA', (0.25, 1.0, 0.4), 4),
    ('small2', audv, 'Smallw', 'Smallh', 'Small2mon', 'SMALL 2 - AUDIO', (0.3, 0.5, 1.0), 8),
]
for key, content, wp, hp, mp, label, rgb, row in OUTS:
    W, H = 'parent().par.%s' % wp, 'parent().par.%s' % hp
    lab = mk(textTOP, 'label_' + key, 6, row + 1)
    res(lab, W, H)
    P(lab, 'text', expr="'%s   %%d x %%d   monitor %%d' %% (%s.eval(), %s.eval(), parent().par.%s.eval())" % (label, W, H, mp))
    P(lab, 'fontsizex', expr='%s.eval() * 0.06' % H)
    M(lab, 'alignx', ['center']); M(lab, 'aligny', ['center'])
    P(lab, 'bgalpha', 0.0)
    out = mk(glslTOP, 'out_' + key, 8, row); wire(out, content, lab)
    P(out, 'pixeldat', out_frag.path); res(out, W, H)
    uniforms(out, [('uBorder', list(rgb)), ('uShowId', ['float(' + C + 'Showid.eval())'])])
    win = mk(windowCOMP, 'win_' + key, 10, row)
    P(win, 'winop', out.path)
    P(win, 'title', 'node_mvp ' + key)

for _n in ('audio_view', 'cam_view', 'sim_display', 'out_big', 'out_small1', 'out_small2'):
    M(m.op(_n), 'format', ['rgba8fixed'])  # spectrum texture is mono; force RGBA

# ---- control panel
status = mk(textTOP, 'status_txt', 10, 9)
M(status, 'outputresolution', ['custom']); P(status, 'resolutionw', 1920); P(status, 'resolutionh', 100)
P(status, 'text', expr="op('status_fn').module.status() + ('' if absTime.frame < 0 else '')")
P(status, 'fontsizex', 30); M(status, 'alignx', ['left']); M(status, 'aligny', ['center'])
P(status, 'positionx', 20)
P(status, 'bgcolorr', 0.1); P(status, 'bgcolorg', 0.1); P(status, 'bgcolorb', 0.12); P(status, 'bgalpha', 1.0)

panel = mk(containerCOMP, 'panel', 11, 6)
P(panel, 'w', expr='int(parent().par.Panelw * (0.5 if parent().par.Testmode else 1))')
P(panel, 'h', expr='int(parent().par.Panelh * (0.5 if parent().par.Testmode else 1))')
P(panel, 'bgcolorr', 0.05); P(panel, 'bgcolorg', 0.05); P(panel, 'bgcolorb', 0.06); P(panel, 'bgalpha', 1.0)

def sub(optype, name, x, y, w, h, top=None, i=0):
    c = panel.create(optype, name)
    c.nodeX, c.nodeY = 0, -i * 160
    P(c, 'x', expr='int(parent().width * %s)' % x)
    P(c, 'y', expr='int(parent().height * %s)' % y)
    P(c, 'w', expr='int(parent().width * %s)' % w)
    P(c, 'h', expr='int(parent().height * %s)' % h)
    if top is not None:
        P(c, 'top', top.path)
    return c
sub(containerCOMP, 'header', 0.0, 0.9, 1.0, 0.1, status, 0)
sub(containerCOMP, 'thumb_cam', 0.02, 0.5, 0.3, 0.38, m.op('out_small1'), 1)
sub(containerCOMP, 'thumb_audio', 0.34, 0.5, 0.3, 0.38, m.op('out_small2'), 2)
sub(containerCOMP, 'thumb_sim', 0.66, 0.5, 0.32, 0.38, m.op('out_big'), 3)
pc = sub(parameterCOMP, 'controls_ui', 0.02, 0.02, 0.96, 0.46, None, 4)
P(pc, 'op', ctrl.path)

wp = mk(windowCOMP, 'win_panel', 12, 6)
P(wp, 'winop', panel.path)
P(wp, 'title', 'node_mvp panel')

# ---- OSC in (iPad / TouchOSC)
osc = mk(oscinCHOP, 'osc_in', 0, 12); P(osc, 'port', 7000)
oe = mk(chopexecuteDAT, 'osc_exec', 1, 12); oe.text = OSC_EXEC
P(oe, 'chop', osc.path)
for t in ('offtoon', 'whileon', 'ontooff', 'whileoff'):
    P(oe, t, False)
P(oe, 'valuechange', True)

# ---- report
print('[node_mvp] built at', m.path)
win_pars = [p.name for p in m.op('win_big').pars() if p.page is not None and p.page.name.lower() == 'window']
print('[node_mvp] window pars:', win_pars)
try:
    print('[node_mvp] monitors:', [(mo.width, mo.height) for mo in monitors])
except Exception as e:
    print('[node_mvp] monitors: ?', e)
print('[node_mvp] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
