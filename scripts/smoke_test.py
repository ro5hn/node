# NODE hackathon - smoke test of the chain:
#   iPhone NDI (video + audio) -> /template/custom_content/ca (TouchDesigner) -> pool1 / pool2 / wall
# Run in the TouchDesigner Textport (with node_mvp.toe open):
#   SMOKE = {'source': 'iPhone', 'sender_ip': '10.50.0.42'}   # optional, see below
#   exec(open('/Users/roshannadhani/tdmcp-bridge/smoke_test.py').read())
# SMOKE keys (all optional):
#   source     substring of the iPhone's NDI source name; sets Ndisource1 AND Ndisource2 (one phone feeds both pools)
#   sender_ip  iPhone IP; appended to Ndiextraips (fallback when venue Wi-Fi blocks mDNS discovery)
#   engine_ip  NODE playback machine IP; a test OSC packet is also sent there (check the [bio] osc line in NODE's log)
#   out_dir    where frames + report are saved (default ~/node_smoke)
# Talk / clap into the iPhone while it runs (about 6 s) so the audio check sees a level.
import td, os, socket, struct, time
from td import *  # bare names (op, run, absTime...) when exec'd outside the Textport

S = dict(globals().get('SMOKE') or {})
CA = op('/template/custom_content/ca')
OUT = op('/template/out_1')
OUT_DIR = os.path.expanduser(S.get('out_dir', '~/node_smoke'))
os.makedirs(OUT_DIR, exist_ok=True)
R = []          # (status, check, detail)
ST = {'audio': [0.0, 0.0], 't0': time.time(), 'f0': absTime.frame}


def rec(ok, check, detail=''):
    status = {True: 'PASS', False: 'FAIL', None: 'WARN'}[ok]
    R.append((status, check, detail))
    print('[smoke] %-4s %-28s %s' % (status, check, detail))


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        return s.getsockname()[0]
    except Exception:
        return '?'
    finally:
        s.close()


def osc_packet(addr, val):
    pad = lambda b: b + b'\0' * (4 - len(b) % 4)
    return pad(addr.encode()) + pad(b',f') + struct.pack('>f', float(val))


def send_osc(host, port, addr, val):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(osc_packet(addr, val), (host, int(port)))
        return True
    except Exception as e:
        return str(e)
    finally:
        s.close()


def save(top, name):
    path = os.path.join(OUT_DIR, name)
    try:
        top.save(path)
        return path
    except Exception as e:
        return 'save failed: %s' % e


# ---------------------------------------------------------------- stage 0: setup
def stage0():
    print('\n[smoke] ===== NODE chain smoke test =====')
    rec(True, 'touchdesigner', 'build %s, laptop IP %s' % (app.build, local_ip()))
    if CA is None or OUT is None:
        rec(False, 'network present', 'missing /template/custom_content/ca or /template/out_1 - run build_bio.py first')
        return report()
    rec(True, 'network present', CA.path)

    if S.get('source'):
        CA.par.Ndisource1 = S['source']
        CA.par.Ndisource2 = S['source']
    if S.get('sender_ip'):
        ips = CA.par.Ndiextraips.eval().replace(',', ' ').replace(';', ' ').split()
        if S['sender_ip'] not in ips:
            ips.append(S['sender_ip'])
        CA.par.Ndiextraips = ' '.join(ips)  # NDI In expects a space-separated list
    rec(None if 'RO5H_CA_CAM' in CA.par.Ndisource1.eval() else True, 'ndi source filter',
        'pool1="%s" pool2="%s" extraips="%s"%s' % (
            CA.par.Ndisource1.eval(), CA.par.Ndisource2.eval(), CA.par.Ndiextraips.eval(),
            '  (still the laptop stream name; pass SMOKE source=<iPhone name>)' if 'RO5H_CA_CAM' in CA.par.Ndisource1.eval() else ''))

    eng = op('/engine_test')
    if eng is not None and eng.allowCooking and CA.op('osc_in').par.active.eval():
        rec(None, 'osc port clash', '/engine_test is cooking and also binds %d' % CA.par.Oscport.eval())

    r = send_osc('127.0.0.1', CA.par.Oscport.eval(), '/Smoketest', 1.0)
    if r is not True:
        rec(False, 'osc loopback send', r)
    if S.get('engine_ip'):
        r = send_osc(S['engine_ip'], CA.par.Oscport.eval(), '/Smoketest', 1.0)
        rec(None if r is True else False, 'osc -> engine send',
            ('sent to %s:%d; confirm "[bio] osc ... channels" > 0 in NODE log' % (S['engine_ip'], CA.par.Oscport.eval())) if r is True else r)

    print('[smoke] waiting ~6 s for NDI discovery - talk/clap into the iPhone now...')
    for k in range(36):
        run(sample_audio, delayFrames=10 * k)
    run(stage1, delayFrames=360)


def sample_audio():
    for k in (1, 2):
        l = CA.op('level%d' % k)
        if l is not None and l.numChans:
            ST['audio'][k - 1] = max(ST['audio'][k - 1], abs(l[0].eval()))


# ---------------------------------------------------------------- stage 1: checks
def stage1():
    dt = time.time() - ST['t0']
    fps = (absTime.frame - ST['f0']) / dt if dt > 0 else 0
    rec(fps >= 20 or None, 'frame rate', '%.1f fps (project %d)' % (fps, project.cookRate))

    n1 = CA.op('ndi_in1')
    srcs = list(dict.fromkeys(n1.par.name.menuNames))
    scan = op('/node_mvp/ndi_scan')
    if scan is not None and scan.numRows > 1:
        srcs += [str(scan[i, 0]) for i in range(1, scan.numRows) if str(scan[i, 0]) not in srcs]
    rec(bool(srcs), 'ndi discovery', ', '.join(srcs) if srcs else
        'no NDI sources visible: same Wi-Fi? client isolation? TD Local Network permission? try SMOKE sender_ip')

    v5_pool = hasattr(CA.par, 'Role') and CA.par.Role.eval() != 'wall'   # v5 pools only use input 1
    for k in ((1,) if v5_pool else (1, 2)):
        n = CA.op('ndi_in%d' % k)
        want = getattr(CA.par, 'Ndisource%d' % k).eval().lower()
        cur = str(n.par.name.eval())
        matched = bool(want) and want in cur.lower()
        rec(matched, 'pool%d source match' % k, '"%s" (want contains "%s")' % (cur or '-', want))
        live = n.width > 160 and not n.errors()
        rec(live, 'pool%d video' % k, '%dx%d %s' % (n.width, n.height, n.errors() or ''))
        rec(CA.op('cam%d' % k).par.index.eval() == 1, 'pool%d cam switch' % k, 'live feed' if live else 'showing no_signal')
        a = CA.op('ndi_audio%d' % k)
        rec(a.numChans > 0 and a.numSamples > 0, 'pool%d audio stream' % k,
            '%d ch @ %d Hz %s' % (a.numChans, a.rate, a.errors() or ''))
        rec(ST['audio'][k - 1] > 0.01 or None, 'pool%d audio level' % k,
            'peak %.3f (gain %.1f)%s' % (ST['audio'][k - 1], CA.par.Audiogain.eval(),
                                         '' if ST['audio'][k - 1] > 0.01 else ' - silent: mic muted in app or no audio in stream?'))

    osc = CA.op('osc_in')
    rec(osc.numChans > 0, 'osc loopback receive', '%d channels on port %d' % (osc.numChans, CA.par.Oscport.eval()))

    bad = [c for c in CA.findChildren() if c.errors()]
    rec(not bad, 'cook errors', '; '.join('%s: %s' % (c.name, c.errors()) for c in bad[:5]) or 'none')
    SURF = 'Surface' if hasattr(CA.par, 'Surface') else 'Role'   # v4 shared world vs v5 one .tox per surface
    ST['surf_par'] = SURF
    rec(OUT.width > 0, 'template out_1', '%dx%d, %s=%s' % (OUT.width, OUT.height, SURF.lower(), getattr(CA.par, SURF).eval()))
    d = CA.op('density')
    if d is not None:
        px = tuple(d.sample(x=0, y=0))
        rec(max(px[:3]) > 0.001 or None, 'life in world', 'avg V pool1 %.3f pool2 %.3f wall %.3f' % px[:3])

    for k in (1, 2):
        rec(True, 'saved cam%d' % k, save(CA.op('cam%d' % k), 'cam%d.png' % k))
    ST['surface0'] = getattr(CA.par, SURF).eval()
    ST['queue'] = ['pool1', 'pool2', 'wall', 'atlas'] if SURF == 'Surface' else [ST['surface0']]
    next_surface()


# ---------------------------------------------------------------- stage 2: one frame per surface
def next_surface():
    if not ST['queue']:
        setattr(CA.par, ST['surf_par'], ST['surface0'])
        return report()
    s = ST['queue'].pop(0)
    setattr(CA.par, ST['surf_par'], s)
    run(lambda: (rec(True, 'saved surface %s' % s, save(OUT, 'out_%s.png' % s)), next_surface()), delayFrames=5)


def report():
    fails = [r for r in R if r[0] == 'FAIL']
    warns = [r for r in R if r[0] == 'WARN']
    lines = ['%-4s  %-28s %s' % r for r in R]
    lines.append('')
    lines.append('RESULT: %s (%d fail, %d warn)' % ('FAIL' if fails else 'PASS', len(fails), len(warns)))
    lines.append('Note: pool PNGs are rendered at the template resolution, so they look stretched on the laptop.')
    path = os.path.join(OUT_DIR, 'smoke_report.txt')
    with open(path, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n[smoke] ' + lines[-2])
    print('[smoke] report + frames in', OUT_DIR)


stage0()
