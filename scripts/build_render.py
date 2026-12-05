# NODE hackathon - offline renders of the Bio game for the upload form.
# Builds /render (outside /template, so it never ends up in the .tox): three views of the
# same world (projector wall 8640x2160, LED pool 1 and pool 2 at 1600x1600), saved as JPEG
# frames while TouchDesigner runs non-realtime, so no frames drop even when the laptop is slow.
# Run after build_bio.py:
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_render.py').read())
# Then on /render press "Start render", wait for "[render] done", and encode the frames
# with scripts/encode_renders.sh.
import td, os

WARN = []
CA = '/template/custom_content/ca'
SURFACES = (
    ('wall',  8640, 2160, (0.0,   0.5, 1.0,  0.5)),
    ('pool1', 1600, 1600, (0.125, 0.0, 0.25, 0.5)),
    ('pool2', 1600, 1600, (0.625, 0.0, 0.25, 0.5)),
)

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
    P(o, 'resolutionw', w)
    P(o, 'resolutionh', h)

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

RECORDER = r'''# Offline render state machine. start() -> warmup frames -> saves frames -> stop().
import os

SURFACES = ('wall', 'pool1', 'pool2')
LEVEL_PARS = ('vec0valuex', 'vec0valuey')    # inject's uLevel (audio level per pool)

def _ca():
    return op(parent().par.Ca.eval())

def _state():
    return parent().fetch('render_state', None, search=False)

def _set_state(s):
    if s is None:
        parent().unstore('render_state')
    else:
        parent().store('render_state', s)

def _autofeed(on, s):
    # Fake audio bursts so the pools keep getting nutrients while no one is at the iPads.
    inj = _ca().op('inject')
    for i, name in enumerate(LEVEL_PARS):
        p = getattr(inj.par, name)
        if on:
            s['level_expr'][name] = p.expr
            p.expr = "0.6 if tdu.rand(int(absTime.frame / 20) * 2 + %d + 0.5) > 0.55 else 0.0" % i
        elif name in s['level_expr']:
            p.expr = s['level_expr'][name]

def start():
    if _state() is not None:
        print('[render] already running, press Stop first')
        return
    rp = parent().par
    fps = int(rp.Fps.eval())
    folder = os.path.expanduser(rp.Folder.eval())
    for name in SURFACES:
        d = os.path.join(folder, name)
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):
            if f.startswith(name + '_') and f.endswith('.jpg'):
                os.remove(os.path.join(d, f))
    s = {
        'folder': folder, 'fps': fps,
        'warmup': int(rp.Warmup.eval() * fps), 'frames': int(rp.Duration.eval() * fps),
        'frame': 0, 'realtime': project.realTime, 'cookrate': project.cookRate,
        'quality': rp.Quality.eval(), 'level_expr': {}, 'checked': False,
    }
    if rp.Autofeed.eval():
        _autofeed(True, s)
    if rp.Resetworld.eval():
        _ca().par.Reset.pulse()
    project.cookRate = fps
    project.realTime = False
    _set_state(s)
    print('[render] warming up %d frames, then saving %d frames per surface to %s' % (s['warmup'], s['frames'], folder))

def stop(reason='stopped'):
    s = _state()
    if s is None:
        return
    _autofeed(False, s)
    project.realTime = s['realtime']
    project.cookRate = s['cookrate']
    _set_state(None)
    print('[render] %s after %d saved frames per surface in %s' % (reason, max(0, s['frame'] - s['warmup']), s['folder']))

def _save(top, path, quality):
    top.cook(force=True)
    try:
        top.save(path, quality=quality)
    except TypeError:
        top.save(path)

def onFrameEnd(frame):
    s = _state()
    if s is None:
        return
    i = s['frame'] - s['warmup']
    s['frame'] += 1
    _set_state(s)
    if i < 0:
        op('world').cook(force=True)   # keep the sim stepping even if nothing else pulls it
        return
    if i >= s['frames']:
        stop('done')
        return
    for name in SURFACES:
        top = op(name)
        if not s['checked']:
            want = (int(top.par.resolutionw.eval()), int(top.par.resolutionh.eval()))
            if (top.width, top.height) != want:
                print('[render] WARNING %s renders at %dx%d, not %dx%d (license limit?)' % (name, top.width, top.height, want[0], want[1]))
        path = os.path.join(s['folder'], name, '%s_%05d.jpg' % (name, i))
        try:
            _save(top, path, s['quality'])
        except Exception as e:
            s['frame'] -= 1
            stop('FAILED writing %s (%s)' % (path, e))
            return
    s['checked'] = True
    _set_state(s)
    if i % 100 == 0:
        print('[render] frame %d / %d' % (i, s['frames']))
    return
'''

BUTTONS = r'''def onPulse(par):
    rec = op('recorder').module
    if par.name == 'Start':
        rec.start()
    elif par.name == 'Stop':
        rec.stop()
    return

def onValueChange(par, prev):
    return
'''

ca = op(CA)
if ca is None or ca.op('world') is None:
    raise Exception('[render] %s/world not found: run build_bio.py first' % CA)

old = op('/render')
if old is not None:
    try:
        old.op('recorder').module.stop()
    except Exception:
        pass
    old.destroy()

r = op('/').create(td.baseCOMP, 'render')
r.nodeX, r.nodeY = 0, -800
r.color = (0.55, 0.3, 0.15)
pg = r.appendCustomPage('Render')
pg.appendStr('Ca', label='Bio COMP')[0].val = CA
pg.appendStr('Folder', label='Output folder')[0].val = '~/Downloads/node_renders'
addnum(pg, 'float', 'Duration', 'Duration (seconds)', 60, 5, 300)
addnum(pg, 'int', 'Fps', 'Frames per second', 30, 24, 60)
addnum(pg, 'float', 'Warmup', 'Warm-up before recording (seconds)', 20, 0, 120)
addnum(pg, 'float', 'Quality', 'JPEG quality', 0.95, 0.5, 1.0)
addtog(pg, 'Resetworld', 'Reset world before warm-up', True)
addtog(pg, 'Autofeed', 'Fake audio bursts (no iPads needed)', True)
pg.appendPulse('Start', label='Start render')
pg.appendPulse('Stop', label='Stop render')

def sel(name, path, x, y):
    s = place(r.create(td.selectTOP, name), x, y)
    P(s, 'top', path)
    return s

world = sel('world', ca.op('world').path, 0, 0)
cam1 = sel('cam1', ca.op('cam1').path, 0, 1)
cam2 = sel('cam2', ca.op('cam2').path, 0, 2)
C = "op('%s').par." % CA
for row, (name, w, h, rect) in enumerate(SURFACES):
    g = place(r.create(td.glslTOP, name), 2, row)
    wire(g, world, cam1, cam2)
    P(g, 'pixeldat', ca.op('display_frag').path)
    res(g, w, h)
    M(g, 'format', ['rgba8fixed']); M(g, 'inputfiltertype', ['linear'])
    uniforms(g, [
        ('uRect', list(rect)),
        ('uLook', [C + 'Hue.eval()', 'absTime.seconds', 0.0]),
        ('uLevel', [0.0, 0.0]),
        ('uMirror', [1.0]),
    ])

rec = place(r.create(td.executeDAT, 'recorder'), 0, 4)
rec.text = RECORDER
P(rec, 'frameend', True)
btn = place(r.create(td.parameterexecuteDAT, 'buttons'), 1, 4)
btn.text = BUTTONS
P(btn, 'op', r.path); P(btn, 'pars', 'Start Stop'); P(btn, 'onpulse', True); P(btn, 'custom', True)

print('[render] built', r.path, '- press Start render on its Render page')
print('[render] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
