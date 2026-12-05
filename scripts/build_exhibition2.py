# NODE hackathon - retarget to Exhibition 2 (Track 3 Interactive):
#   projector wall 8640x2160 (4:1) + LED pool 1 & 2 at 1600x1600 (1:1)
# Run after build_node_mvp.py and build_ndi.py:
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_exhibition2.py').read())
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
            p.mode = type(p.mode).CONSTANT
            p.val = val
    except Exception as e:
        WARN.append('%s.%s: %s' % (o.path, name, e))
    return p

def set_uniform(g, uname, vals):
    """Set uniform uname (adding a vec block if needed)."""
    idx = None
    for i in range(16):
        p = getattr(g.par, 'vec%dname' % i, None)
        if p is None:
            break
        if p.eval() == uname or p.eval() == '':
            idx = i
            break
    if idx is None:
        try:
            g.seq.vec.numBlocks += 1
            idx = g.seq.vec.numBlocks - 1
        except Exception as e:
            WARN.append('%s: cannot add uniform %s: %s' % (g.path, uname, e))
            return
    P(g, 'vec%dname' % idx, uname)
    for comp, v in zip('xyzw', vals):
        if isinstance(v, str):
            P(g, 'vec%dvalue%s' % (idx, comp), expr=v)
        else:
            P(g, 'vec%dvalue%s' % (idx, comp), v)

CAMUV = r'''
// Camera mapping: crop a region of the camera (uCamRect.x = left edge, .y = width,
// .z = mirror) and cover-fit it to the output aspect (no stretching).
vec2 camUV(vec2 uv, vec2 outRes){
    vec2 camRes = uTD2DInfos[1].res.zw;
    float regionAspect = (camRes.x * uCamRect.y) / camRes.y;
    float outAspect = outRes.x / outRes.y;
    vec2 c = uv - 0.5;
    if (outAspect > regionAspect) c.y *= regionAspect / outAspect;
    else c.x *= outAspect / regionAspect;
    c += 0.5;
    if (uCamRect.z > 0.5) c.x = 1.0 - c.x;
    return vec2(uCamRect.x + c.x * uCamRect.y, c.y);
}
'''

def patch_shader(dat, out_res_expr):
    t = dat.text
    if 'uCamRect' not in t:
        t = t.replace('out vec4 fragColor;', 'uniform vec4 uCamRect;\nout vec4 fragColor;' + CAMUV, 1)
    t = t.replace('texture(sTD2DInputs[1], uv)', 'texture(sTD2DInputs[1], camUV(uv, %s))' % out_res_expr)
    dat.text = t

SURFACE = r'''# Which NODE surface this .tox is rendering, and which part of the camera it uses.
# Surface par: auto (by aspect: wide = wall, square = pool 1), wall, pool1, pool2
def name():
    s = parent().par.Surface.eval()
    if s != 'auto':
        return s
    r = op('../resolution')
    w, h = r[0].eval(), r[1].eval()
    return 'wall' if w / max(h, 1) > 1.5 else 'pool1'

def rect():
    """(left, width, mirror) of the camera region to use."""
    mir = 1.0 if parent().par.Mirror.eval() else 0.0
    return {'wall': (0.0, 1.0, mir), 'pool1': (0.0, 0.5, mir), 'pool2': (0.5, 0.5, mir)}[name()]

def hueoffset():
    return {'wall': 0.0, 'pool1': 0.12, 'pool2': -0.12}[name()]
'''

# ============================================================ template / .tox side
T = op('/template')
dr = T.op('default_resolution')
P(dr, 'const0value', 8640)
P(dr, 'const1value', 2160)

ca = op('/template/custom_content/ca')
ip = [pg for pg in ca.customPages if pg.name == 'Input'][0]
if not hasattr(ca.par, 'Surface'):
    p = ip.appendMenu('Surface', label='Surface')[0]
    p.menuNames = ['auto', 'wall', 'pool1', 'pool2']
    p.menuLabels = ['Auto (by aspect)', 'Projector wall 8640x2160', 'LED pool 1 1600x1600', 'LED pool 2 1600x1600']
    p.default = p.val = 'auto'
if not hasattr(ca.par, 'Cellsize'):
    p = ip.appendInt('Cellsize', label='Cell size (px)')[0]
    p.normMin, p.normMax, p.default, p.val = 2, 40, 10, 10
if not hasattr(ca.par, 'Mirror'):
    p = ip.appendToggle('Mirror', label='Mirror camera')[0]
    p.default = p.val = True
# sim grid follows output resolution / cell size (wall 864x216, pool 160x160 at 10 px)
P(ca, 'Simw', expr="int(me.parent().op('resolution')[0] / me.par.Cellsize)")
P(ca, 'Simh', expr="int(me.parent().op('resolution')[1] / me.par.Cellsize)")

sd = ca.op('surface') or ca.create(td.textDAT, 'surface')
sd.nodeX, sd.nodeY = 1200, 320
sd.text = SURFACE

patch_shader(ca.op('life_frag'), 'vec2(SZ)')
patch_shader(ca.op('display_frag'), 'uTDOutputInfo.res.zw')
RECT = ["op('surface').module.rect()[%d]" % i for i in range(3)] + [0.0]
set_uniform(ca.op('life'), 'uCamRect', RECT)
set_uniform(ca.op('sim_display'), 'uCamRect', RECT)
# per-surface hue shift so the pools read as related but distinct
hue = ca.op('sim_display')
for i in range(8):
    pn = getattr(hue.par, 'vec%dname' % i, None)
    if pn is not None and pn.eval() == 'uHue':
        P(hue, 'vec%dvaluex' % i, expr="(parent().par.Hue.eval() + op('surface').module.hueoffset()) % 1.0")

# ============================================================ laptop side (monitors)
m = op('/node_mvp')
P(m, 'Bigw', 2160); P(m, 'Bigh', 540)          # wall preview at 1/4 res (4:1)
sel = m.op('tox_preview') or m.create(td.selectTOP, 'tox_preview')
sel.nodeX, sel.nodeY = 1400, -160
P(sel, 'top', '/template/out_1')
ob = m.op('out_big')
ob.inputConnectors[0].connect(sel)
labels = {
    'label_big':    "'PROJECTOR WALL  .tox preview  %d x %d  ' % (parent().par.Bigw.eval(), parent().par.Bigh.eval())",
    'label_small1': "'CAMERA CHECK  monitor %d' % parent().par.Small1mon.eval()",
    'label_small2': "'AUDIO CHECK  monitor %d' % parent().par.Small2mon.eval()",
}
for n, e in labels.items():
    P(m.op(n), 'text', expr=e)
P(m.op('label_big'), 'fontsizex', expr='parent().par.Bigh.eval() * 0.08')
P(m.op('label_big'), 'aligny', 'top')

# pixel-map grid (32 x 8, like nodefoundation.com/space/pixelmap/8640x2160) on the wall preview
of = m.op('out_frag')
if 'uGrid' not in of.text:
    t = of.text.replace('uniform float uShowId;', 'uniform float uShowId;\nuniform vec2 uGrid;   // columns, rows (0 = no grid)')
    t = t.replace('        vec4 t = texture(sTD2DInputs[1], uv);',
                  '        if (uGrid.x > 0.5) {\n'
                  '            vec2 g = fract(uv * uGrid);\n'
                  '            vec2 w = uGrid / r * 1.5;\n'
                  '            if (g.x < w.x || g.y < w.y) c = mix(c, vec3(1.0), 0.35);\n'
                  '        }\n'
                  '        vec4 t = texture(sTD2DInputs[1], uv);')
    of.text = t
set_uniform(m.op('out_big'), 'uGrid', [32.0, 8.0])
set_uniform(m.op('out_small1'), 'uGrid', [0.0, 0.0])
set_uniform(m.op('out_small2'), 'uGrid', [0.0, 0.0])

wc = m.op('win_ctrl')
wc.text = wc.text.replace("('win_big',    'Bigmon',    'out_big',    0.2)", "('win_big',    'Bigmon',    'out_big',    0.5)")

print('[exh2] template resolution', T.op('out_1').width, 'x', T.op('out_1').height,
      '| surface', ca.op('surface').module.name(), '| sim', ca.op('life').width, 'x', ca.op('life').height)
print('[exh2] %d warnings' % len(WARN))
for w in WARN:
    print('   WARN', w)
