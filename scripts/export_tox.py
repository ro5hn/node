# Export the three NODE .tox files from the live /template (build with build_v5.py first).
# Run inside TD (Textport) or through the tdmcp bridge:
#   EXPORT = {'out_dir': '~/Downloads', 'camera': 'iPad'}   # optional
#   exec(open('/path/to/export_tox.py').read())
import td, os
from td import *

E = dict(globals().get('EXPORT') or {})
OUT_DIR = os.path.expanduser(E.get('out_dir', '~/Downloads'))
CAM = E.get('camera', 'iPad')
VIDEO = E.get('video', '')
#        role     OSC   width height  NDI source 1   NDI source 2
ROLES = [('pool1', 7001, 1600, 1600, CAM,          ''),
         ('pool2', 7002, 1600, 1600, CAM,          ''),
         ('wall',  7003, 8640, 2160, 'NODE_POOL1', 'NODE_POOL2')]

T = op('/template')
CA = op('/template/custom_content/ca')
DEF = op('/template/default_resolution')
OSC = CA.op('osc_in')
NAMES = ('Role', 'Oscport', 'Ndisource1', 'Ndisource2', 'Showinputs', 'Videofile')

NAMES = tuple(n for n in NAMES if hasattr(CA.par, n))
keep = ([getattr(CA.par, n).eval() for n in NAMES], OSC.par.active.eval(),
        DEF.par.const0value.eval(), DEF.par.const1value.eval())
try:
    OSC.par.active = True
    CA.par.Showinputs = False
    if 'Videofile' in NAMES:
        CA.par.Videofile = VIDEO
    for role, port, w, h, s1, s2 in ROLES:
        CA.par.Role, CA.par.Oscport, CA.par.Ndisource1, CA.par.Ndisource2 = role, port, s1, s2
        DEF.par.const0value, DEF.par.const1value = w, h
        path = os.path.join(OUT_DIR, 'node_bio_%s.tox' % role)
        T.save(path)
        print('[export] %s  %dx%d  osc %d  ndi in %r %r' % (path, w, h, port, s1, s2))
finally:
    for n, v in zip(NAMES, keep[0]):
        setattr(CA.par, n, v)
    OSC.par.active, DEF.par.const0value, DEF.par.const1value = keep[1:]
