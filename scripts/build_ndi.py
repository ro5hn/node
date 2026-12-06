# NODE hackathon - NDI + OSC link between the laptop rig (/node_mvp) and the
# submission template (/template/custom_content/ca).
#   laptop:  camera + mic  -> NDI Out "NODE_CAM" (video + embedded audio)
#            controls COMP -> OSC Out to <Engine IP>:7001
#   .tox:    NDI In (+ Audio NDI) + OSC In :7001 -> Game of Life CA -> out1
# Run inside TD after build_node_mvp.py:
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_ndi.py').read())
import td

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
            p.val = val
    except Exception as e:
        WARN.append('%s.%s: %s' % (o.path, name, e))
    return p

def M(o, name, keys):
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

def res(o, w, h):
    M(o, 'outputresolution', ['custom'])
    for name, v in (('resolutionw', w), ('resolutionh', h)):
        if isinstance(v, str):
            P(o, name, expr=v)
        else:
            P(o, name, v)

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

def place(o, x, y):
    o.nodeX, o.nodeY = x * 200, -y * 160
    return o

# ============================================================ laptop side
m = op('/node_mvp')
setup = [pg for pg in m.customPages if pg.name == 'Setup'][0]
if not hasattr(m.par, 'Ndiname'):
    addstr(setup, 'Ndiname', 'NDI stream name', 'NODE_CAM')
if not hasattr(m.par, 'Enginehost'):
    addstr(setup, 'Enginehost', 'Engine IP (OSC out)', '127.0.0.1')
if not hasattr(m.par, 'Engineport'):
    addnum(setup, 'int', 'Engineport', 'Engine OSC port', 7001, 1024, 65535)
if not hasattr(m.par, 'Engineport2'):
    addnum(setup, 'int', 'Engineport2', 'Engine OSC port (pool 2)', 7002, 1024, 65535)

for n in ('ndi_test', 'ndi_in_test', 'andi_test', 'engine_test',
          'cam_ndi', 'ndi_out', 'ctrl_params', 'osc_out', 'osc_out2'):
    if m.op(n) is not None:
        m.op(n).destroy()

cam_ndi = place(m.create(td.resolutionTOP, 'cam_ndi'), 1, 3)
wire(cam_ndi, m.op('cam'))
res(cam_ndi, 1280, 720)
ndi_out = place(m.create(td.ndioutTOP, 'ndi_out'), 2, 3)
wire(ndi_out, cam_ndi)
P(ndi_out, 'name', expr='parent().par.Ndiname')
P(ndi_out, 'fps', 30)
P(ndi_out, 'audiochop', m.op('audio_in').path)

ctrl_params = place(m.create(td.parameterCHOP, 'ctrl_params'), 1, -1)
P(ctrl_params, 'ops', m.op('controls').path)
P(ctrl_params, 'parameters', '^Showid *')   # everything except Showid
P(ctrl_params, 'custom', True)
P(ctrl_params, 'builtin', False)
osc_out = place(m.create(td.oscoutCHOP, 'osc_out'), 2, -1)
wire(osc_out, ctrl_params)
P(osc_out, 'netaddress', expr='parent().par.Enginehost')
P(osc_out, 'port', expr='parent().par.Engineport')
osc_out2 = place(m.create(td.oscoutCHOP, 'osc_out2'), 2, -2)   # pool 2 .tox listens on its own port
wire(osc_out2, ctrl_params)
P(osc_out2, 'netaddress', expr='parent().par.Enginehost')
P(osc_out2, 'port', expr='parent().par.Engineport2')

# ============================================================ engine (.tox) side
T = op('/template')
cc = T.op('custom_content')
for n in ('ca', 'transform1', 'moviefilein1', 'audiofilein1'):
    if cc.op(n) is not None:
        cc.op(n).destroy()

ca = place(cc.create(td.baseCOMP, 'ca'), 0, 2)
ca.color = (0.15, 0.45, 0.35)
ip = ca.appendCustomPage('Input')
addstr(ip, 'Ndisource', 'NDI source contains', 'NODE_CAM')
addstr(ip, 'Ndiextraips', 'NDI extra IPs (laptop IP)', '')
addnum(ip, 'int', 'Oscport', 'OSC in port', 7001, 1024, 65535)
addnum(ip, 'int', 'Simw', 'Sim grid width', 480, 16, 3840)
addnum(ip, 'int', 'Simh', 'Sim grid height', 270, 16, 2160)
cp = ca.appendCustomPage('Controls')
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

C = 'parent().par.'
W = "op('../resolution')[0]"
H = "op('../resolution')[1]"

def cdat(name, text, x, y, optype=td.textDAT):
    d = place(ca.create(optype, name), x, y)
    d.text = text
    return d

life_frag = cdat('life_frag', m.op('life_frag').text, 6, 0)
disp_frag = cdat('display_frag', m.op('display_frag').text, 7, 0)

NDI_PICK = r'''# Keeps ndi_in pointed at the source whose name contains parent().par.Ndisource
def onFrameStart(frame):
    if frame % 30:
        return
    n = op('ndi_in')
    want = parent().par.Ndisource.eval().lower()
    if not want:
        return
    cur = str(n.par.name.eval())
    if want in cur.lower() and n.width > 32:
        return
    for mn in n.par.name.menuNames:
        if want in mn.lower():
            if cur != mn:
                n.par.name = mn
            return
    return
'''
pick = cdat('ndi_pick', NDI_PICK, 0, -1, td.executeDAT)
P(pick, 'framestart', True)
P(pick, 'active', True)

OSC_RAW = r'''# OSC from the laptop rig: address = control name, value = real value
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
        op('life_fb').par.resetpulse.pulse()
    return

def onValueChange(par, prev):
    return
'''

ndi_in = place(ca.create(td.ndiinTOP, 'ndi_in'), 0, 1)
P(ndi_in, 'extraips', expr=C + 'Ndiextraips')
black = place(ca.create(td.constantTOP, 'no_signal'), 0, 2)
res(black, 1280, 720)
for ch in ('colorr', 'colorg', 'colorb'):
    P(black, ch, 0.0)
cam = place(ca.create(td.switchTOP, 'cam'), 1, 1)
wire(cam, black, ndi_in)
P(cam, 'index', expr="1 if (op('ndi_in').width > 160 and not op('ndi_in').errors()) else 0")

ndi_audio = place(ca.create(td.audiondiCHOP, 'ndi_audio'), 0, 4)
P(ndi_audio, 'ndiintop', ndi_in.path)
a_rms = place(ca.create(td.analyzeCHOP, 'audio_rms'), 1, 4); wire(a_rms, ndi_audio)
M(a_rms, 'function', ['rmspower', 'rms'])
a_lag = place(ca.create(td.lagCHOP, 'audio_lag'), 2, 4); wire(a_lag, a_rms)
P(a_lag, 'lag1', 0.0); P(a_lag, 'lag2', 0.25)
a_lvl = place(ca.create(td.mathCHOP, 'audio_level'), 3, 4); wire(a_lvl, a_lag)
P(a_lvl, 'gain', expr=C + 'Audiogain')
LVL = "(op('audio_level')[0].eval() if op('audio_level').numChans else 0)"

seed = place(ca.create(td.noiseTOP, 'seed'), 2, 0)
res(seed, C + 'Simw', C + 'Simh')
P(seed, 'period', 0.05)
fb = place(ca.create(td.feedbackTOP, 'life_fb'), 3, 0); wire(fb, seed)
life = place(ca.create(td.glslTOP, 'life'), 4, 0); wire(life, fb, cam)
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
disp = place(ca.create(td.glslTOP, 'sim_display'), 5, 1); wire(disp, life, cam)
P(disp, 'pixeldat', disp_frag.path)
res(disp, W, H)
M(disp, 'inputfiltertype', ['nearest'])
M(disp, 'format', ['rgba8fixed'])
uniforms(disp, [('uHue', [C + 'Hue.eval()']), ('uCamOp', [C + 'Camopacity.eval()']), ('uLevel', [LVL])])
out = place(ca.create(td.outTOP, 'out1'), 6, 1); wire(out, disp)

osc_in = place(ca.create(td.oscinCHOP, 'osc_in'), 0, 6)
P(osc_in, 'port', expr=C + 'Oscport')
oe = cdat('osc_exec', OSC_RAW, 1, 6, td.chopexecuteDAT)
P(oe, 'chop', osc_in.path)
for t in ('offtoon', 'whileon', 'ontooff', 'whileoff'):
    P(oe, t, False)
P(oe, 'valuechange', True)
pe = cdat('reset_exec', RESET, 2, 6, td.parameterexecuteDAT)
P(pe, 'op', ca.path); P(pe, 'pars', 'Reset'); P(pe, 'onpulse', True); P(pe, 'custom', True)

# send the CA into the template's video output (audio out2 left unconnected = silent)
try:
    ca.outputConnectors[0].connect(cc.op('out1').inputConnectors[0])
except Exception as e:
    WARN.append('connect ca -> custom_content/out1: %s' % e)

print('[ndi] laptop: ndi_out "%s" + osc_out -> %s:%d, %d' % (m.par.Ndiname.eval(), m.par.Enginehost.eval(), m.par.Engineport.eval(), m.par.Engineport2.eval()))
print('[ndi] engine side built at', ca.path)
print('[ndi] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
