# Export one .tox per LED pool (1600x1600) from the live /template.
# Run inside TD (Textport) or through the tdmcp bridge:
#   EXPORT = {'out_dir': '~/Downloads'}   # optional
#   exec(open('/path/to/export_pools.py').read())
# Each pool gets its own OSC port so both can run on one machine.
import td, os
from td import *  # bare names when exec'd outside the Textport

E = dict(globals().get('EXPORT') or {})
OUT_DIR = os.path.expanduser(E.get('out_dir', '~/Downloads'))
POOLS = {'pool1': 7001, 'pool2': 7002}
SIZE = (1600, 1600)

T = op('/template')
CA = op('/template/custom_content/ca')
DEF = op('/template/default_resolution')
OSC = CA.op('osc_in')

keep = (CA.par.Surface.eval(), CA.par.Oscport.eval(), OSC.par.active.eval(),
        DEF.par.const0value.eval(), DEF.par.const1value.eval())
saved = []
try:
    OSC.par.active = True
    DEF.par.const0value, DEF.par.const1value = SIZE
    for surface, port in POOLS.items():
        CA.par.Surface = surface
        CA.par.Oscport = port
        path = os.path.join(OUT_DIR, 'node_bio_%s.tox' % surface)
        T.save(path)
        saved.append(path)
        print('[export] %s  %dx%d  osc %d  ndi %r' % (path, SIZE[0], SIZE[1], port,
              CA.par.Ndisource1.eval() if surface == 'pool1' else CA.par.Ndisource2.eval()))
finally:
    (CA.par.Surface, CA.par.Oscport, OSC.par.active,
     DEF.par.const0value, DEF.par.const1value) = keep
