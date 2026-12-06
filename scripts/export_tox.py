# Export the three NODE .tox files from the live /template (build with build_v5.py first).
# Run inside TD (Textport) or through the tdmcp bridge:
#   EXPORT = {'out_dir': '~/Downloads', 'cam1': 'iPad 1', 'cam2': 'iPad 2'}   # optional
#   exec(open('/path/to/export_tox.py').read())
import td, os
from td import *

E = dict(globals().get('EXPORT') or {})
OUT_DIR = os.path.expanduser(E.get('out_dir', '~/Downloads'))
CAM1 = E.get('cam1', 'iPad 1')
CAM2 = E.get('cam2', 'iPad 2')
#        role     OSC   width height  NDI source 1   NDI source 2
ROLES = [('pool1', 7001, 1600, 1600, CAM1,         ''),
         ('pool2', 7002, 1600, 1600, CAM2,         ''),
         ('wall',  7003, 8640, 2160, 'NODE_POOL1', 'NODE_POOL2')]

T = op('/template')
CA = op('/template/custom_content/ca')
DEF = op('/template/default_resolution')
OSC = CA.op('osc_in')
NAMES = ('Role', 'Oscport', 'Ndisource1', 'Ndisource2', 'Showinputs')

CLOUD_KEYS = ('cloud_busy', 'cloud_sent', 'cloud_seq', 'cloud_init', 'cloud_url')
stored = {k: CA.fetch(k) for k in CLOUD_KEYS if CA.fetch(k, None) is not None}
defaults = [getattr(CA.par, n).default for n in NAMES[:4]]
keep = ([getattr(CA.par, n).eval() for n in NAMES], OSC.par.active.eval(),
        DEF.par.const0value.eval(), DEF.par.const1value.eval())
try:
    OSC.par.active = True
    CA.par.Showinputs = False
    for role, port, w, h, s1, s2 in ROLES:
        CA.par.Role, CA.par.Oscport, CA.par.Ndisource1, CA.par.Ndisource2 = role, port, s1, s2
        # defaults too, so a host that resets parameters keeps each file's role and port
        for nm in NAMES[:4]:
            getattr(CA.par, nm).default = getattr(CA.par, nm).eval()
        DEF.par.const0value, DEF.par.const1value = w, h
        path = os.path.join(OUT_DIR, 'node_bio_%s.tox' % role)
        for k in CLOUD_KEYS:
            CA.unstore(k)
        T.save(path)
        print('[export] %s  %dx%d  osc %d  ndi in %r %r' % (path, w, h, port, s1, s2))
finally:
    for n, v in zip(NAMES, keep[0]):
        setattr(CA.par, n, v)
    for n, d in zip(NAMES[:4], defaults):
        getattr(CA.par, n).default = d
    for k, v in stored.items():
        CA.store(k, v)
    OSC.par.active, DEF.par.const0value, DEF.par.const1value = keep[1:]
