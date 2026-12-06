#!/usr/bin/env python3
"""Microscope hand control: laptop webcam -> MediaPipe hand tracking -> OSC to the NODE .tox files.

Runs on the laptop (not inside TouchDesigner). The .tox files already turn any OSC address into the
`ca` parameter with the same name (osc_exec: "/zoom" -> par.Zoom), so the only TD-side work is adding
the parameters below and using them in the shaders. See HAND_CONTROL.md.

Gestures (one hand):
  OPEN PALM  -> drag the slide (pan the microscope view)
  CLOSER     -> move the hand towards the camera to zoom in, away to zoom out (--zoommode depth, default)
  PINCH      -> with --zoommode pinch: hold the pinch and move the hand up/down to zoom in/out
  FIST       -> magnet: the ferrofluid / cells are pulled toward your fist
  no hand    -> after --idle seconds, autopilot slowly drifts and zooms by itself

OSC sent every frame to each port in --ports (address = parameter name, real values):
  /zoom      1 .. --maxzoom     microscope magnification (1 = whole surface)
  /viewx     0 .. 1             centre of the view, in the surface's unzoomed frame (0 = left)
  /viewy     0 .. 1             (0 = bottom, TouchDesigner convention)
  /magnetx   0 .. 1             magnet position in the same unzoomed frame
  /magnety   0 .. 1
  /magneton  0 / 1              1 while a fist is held
  /handon    0 / 1              1 while a hand is tracked (autopilot runs when 0)
  /gesture   0 none, 1 palm, 2 pinch, 3 fist

Install once (Python 3.9-3.12):
  pip3 install mediapipe opencv-python python-osc
Run:
  python3 scripts/hand_osc.py --host <NODE engine IP>            # sends to 7001, 7002, 7003
  python3 scripts/hand_osc.py --host 127.0.0.1 --ports 7001      # local test against node_mvp.toe
Keys in the preview window: q = quit, r = reset view, m = toggle mirror.
"""
import argparse
import atexit
import math
import os
import sys
import threading
import time
import urllib.request

MODEL_URL = ('https://storage.googleapis.com/mediapipe-models/hand_landmarker/'
             'hand_landmarker/float16/latest/hand_landmarker.task')

WRIST, THUMB_TIP, INDEX_MCP, INDEX_PIP, INDEX_TIP = 0, 4, 5, 6, 8
FINGERS = ((8, 6), (12, 10), (16, 14), (20, 18))   # (tip, pip) for index, middle, ring, pinky
PALM = (0, 5, 9, 13, 17)
NONE, PALM_G, PINCH, FIST = 0, 1, 2, 3
NAMES = {NONE: 'none', PALM_G: 'palm (pan)', PINCH: 'pinch (zoom)', FIST: 'fist (magnet)'}


# ---------------------------------------------------------------- smoothing
class OneEuro:
    """One Euro filter (Casiez et al.): smooth when still, responsive when moving."""

    def __init__(self, mincutoff=1.0, beta=0.02, dcutoff=1.0):
        self.mincutoff, self.beta, self.dcutoff = mincutoff, beta, dcutoff
        self.x = self.dx = self.t = None

    @staticmethod
    def _alpha(cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x, t):
        if self.t is None:
            self.x, self.dx, self.t = x, 0.0, t
            return x
        dt = max(1e-3, t - self.t)
        self.t = t
        dx = (x - self.x) / dt
        a_d = self._alpha(self.dcutoff, dt)
        self.dx = a_d * dx + (1 - a_d) * self.dx
        a = self._alpha(self.mincutoff + self.beta * abs(self.dx), dt)
        self.x = a * x + (1 - a) * self.x
        return self.x

    def reset(self):
        self.x = self.dx = self.t = None


# ---------------------------------------------------------------- gesture classification
def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def classify(pts, pinch_thresh=0.33):
    """pts: 21 (x, y) landmarks in image coords. Returns (gesture, palm centre (x, y), pinch ratio)."""
    palm = _d(pts[WRIST], pts[9]) + 1e-6
    centre = (sum(pts[i][0] for i in PALM) / 5.0, sum(pts[i][1] for i in PALM) / 5.0)
    extended = [_d(pts[tip], pts[WRIST]) > _d(pts[pip], pts[WRIST]) * 1.12 for tip, pip in FINGERS]
    pinch = _d(pts[THUMB_TIP], pts[INDEX_TIP]) / palm
    others = sum(extended[1:])                       # middle, ring, pinky
    index_curled = _d(pts[INDEX_TIP], pts[WRIST]) < _d(pts[INDEX_PIP], pts[WRIST]) * 1.02
    if sum(extended) == 0 and index_curled:
        g = FIST
    elif pinch < pinch_thresh and not index_curled:
        g = PINCH
    elif sum(extended) >= 3 and others >= 2:
        g = PALM_G
    else:
        g = NONE
    return g, centre, pinch


class Debounce:
    """A gesture must be seen for `frames` frames in a row before it takes over."""

    def __init__(self, frames=4):
        self.frames, self.cur, self.cand, self.n = frames, NONE, NONE, 0

    def __call__(self, g):
        if g == self.cur:
            self.cand, self.n = g, 0
        elif g == self.cand:
            self.n += 1
            if self.n >= self.frames:
                self.cur, self.n = g, 0
        else:
            self.cand, self.n = g, 1
        return self.cur


# ---------------------------------------------------------------- microscope state
class Scope:
    def __init__(self, a):
        self.a = a
        self.zoom, self.vx, self.vy = 1.0, 0.5, 0.5          # targets
        self.oz, self.ox, self.oy = 1.0, 0.5, 0.5            # eased outputs
        self.mx, self.my, self.mag = 0.5, 0.5, 0.0
        self.prev = None
        self.prev_g = NONE
        self.last_hand = 0.0

    def view_zoom(self, z):
        """Magnification the .tox files actually show for /zoom z (build_v6 CONFIG zoom_gain)."""
        return min(8.0, 1.0 + (z - 1.0) * self.a.viewgain)

    def clamp(self):
        self.zoom = min(self.a.maxzoom, max(1.0, self.zoom))
        half = 0.5 / self.view_zoom(self.zoom)               # keep the view inside the surface
        self.vx = min(1 - half, max(half, self.vx))
        self.vy = min(1 - half, max(half, self.vy))

    def depth_zoom(self, size):
        """size: palm length (wrist to middle knuckle) / frame height. Far = zoom 1, near = max zoom."""
        a = self.a
        k = min(1.0, max(0.0, (size - a.far) / max(1e-3, a.near - a.far)))
        return math.exp(k * math.log(a.maxzoom))

    def update(self, gesture, hand, t, dt, size=None):
        """hand: smoothed palm centre in 0..1 screen coords with y up, or None. size: smoothed palm size."""
        a = self.a
        if gesture != self.prev_g:                                   # no jump when switching gesture
            self.prev, self.prev_g = None, gesture
        if hand is not None:
            self.last_hand = t
            if self.prev is not None and gesture == PALM_G:           # drag the slide
                self.vx -= (hand[0] - self.prev[0]) * a.pangain / self.view_zoom(self.zoom)
                self.vy -= (hand[1] - self.prev[1]) * a.pangain / self.view_zoom(self.zoom)
            if a.zoommode == 'depth':
                if size is not None and gesture != FIST:              # closer = zoom in (held while magnet is on)
                    self.zoom = self.depth_zoom(size)
            elif self.prev is not None and gesture == PINCH:          # up = zoom in
                self.zoom *= math.exp((hand[1] - self.prev[1]) * a.zoomgain)
            if gesture == FIST:
                self.mx = self.ox + (hand[0] - 0.5) / self.view_zoom(self.oz)
                self.my = self.oy + (hand[1] - 0.5) / self.view_zoom(self.oz)
            self.prev = hand
        else:
            self.prev = None
            if t - self.last_hand > a.idle:                          # autopilot
                s = (t - self.last_hand - a.idle) * 0.05
                self.zoom = 1.0 + 0.4 * (0.5 + 0.5 * math.sin(s * 0.7))     # stays mostly zoomed out
                self.vx = 0.5 + 0.3 * math.sin(s * 0.53)
                self.vy = 0.5 + 0.3 * math.sin(s * 0.37 + 1.0)
        self.mag += ((1.0 if gesture == FIST and hand is not None else 0.0) - self.mag) * min(1.0, dt * 8)
        self.clamp()
        k = min(1.0, dt * a.ease)                                     # weighty easing
        self.oz += (self.zoom - self.oz) * k
        self.ox += (self.vx - self.ox) * k
        self.oy += (self.vy - self.oy) * k

    def reset(self):
        self.zoom, self.vx, self.vy = 1.0, 0.5, 0.5


# ---------------------------------------------------------------- main
def ensure_model(path):
    if not os.path.exists(path):
        print('[hand] downloading hand model ->', path)
        urllib.request.urlretrieve(MODEL_URL, path)
    return path


PAGE = b"""<html><head><title>hand control</title><style>
body{margin:0;background:#111;color:#eee;font:16px -apple-system,Helvetica,sans-serif}
img{width:100%;display:block}#v{position:fixed;left:12px;bottom:12px;background:#000a;padding:10px 14px;border-radius:8px;font-size:22px}
</style></head><body><img id="i"><div id="v">connecting...</div><script>
const i=document.getElementById('i'),v=document.getElementById('v');
function next(){const n=new Image();n.onload=()=>{i.src=n.src;setTimeout(next,60)};n.onerror=()=>setTimeout(next,500);n.src='/frame.jpg?'+Date.now()}
next();
setInterval(()=>fetch('/state').then(r=>r.json()).then(s=>{v.textContent=s.text}).catch(()=>{v.textContent='hand script not running'}),200);
</script></body></html>"""


def serve_preview(port, latest):
    """Debug view in a browser: the annotated camera frame plus the values being sent (polled, so it never stalls)."""
    import json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, ctype, body):
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                if self.path.startswith('/frame.jpg'):
                    self._send('image/jpeg', latest.get('jpg', b''))
                elif self.path.startswith('/state'):
                    self._send('application/json', json.dumps({'text': latest.get('text', '')}).encode())
                else:
                    self._send('text/html', PAGE)
            except (BrokenPipeError, ConnectionResetError):
                pass

    srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print('[hand] debug view at http://localhost:%d' % port, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', default='127.0.0.1', help='NODE engine IP (or 127.0.0.1 for local tests)')
    ap.add_argument('--ports', default='7001,7002,7003', help='comma-separated OSC ports (pool1, pool2, wall)')
    ap.add_argument('--camera', type=int, default=0, help='webcam index')
    ap.add_argument('--maxzoom', type=float, default=6.0)
    ap.add_argument('--pangain', type=float, default=1.6, help='how far the slide moves per hand movement')
    ap.add_argument('--zoomgain', type=float, default=3.0, help='zoom speed while pinching')
    ap.add_argument('--viewgain', type=float, default=2.5,
                    help='must match zoom_gain in build_v6.py CONFIG (the .tox files amplify /zoom by this)')
    ap.add_argument('--ease', type=float, default=4.0, help='output easing (higher = snappier)')
    ap.add_argument('--idle', type=float, default=10.0, help='seconds without a hand before autopilot')
    ap.add_argument('--zoommode', choices=('depth', 'pinch'), default='depth', help='depth: hand closer = zoom in; pinch: pinch + up/down')
    ap.add_argument('--far', type=float, default=0.18, help='palm size (share of frame height) for zoom 1')
    ap.add_argument('--near', type=float, default=0.42, help='palm size for max zoom')
    ap.add_argument('--pinch', type=float, default=0.33, help='pinch threshold (thumb-index / palm size)')
    ap.add_argument('--no-mirror', action='store_true', help="don't mirror the camera")
    ap.add_argument('--no-preview', action='store_true', help='no debug window')
    ap.add_argument('--web', type=int, default=0, help='also stream the debug view to http://localhost:PORT (open it in a browser)')
    ap.add_argument('--print', action='store_true', help='print the values being sent')
    a = ap.parse_args()

    try:
        import cv2
        import mediapipe as mp
        from mediapipe.tasks import python as mpt
        from mediapipe.tasks.python import vision
        from pythonosc.udp_client import SimpleUDPClient
    except ImportError as e:
        sys.exit('[hand] missing package (%s). Run: pip3 install mediapipe opencv-python python-osc' % e)

    model = ensure_model(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hand_landmarker.task'))
    landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=mpt.BaseOptions(model_asset_path=model),
        running_mode=vision.RunningMode.VIDEO, num_hands=1,
        min_hand_detection_confidence=0.5, min_hand_presence_confidence=0.5, min_tracking_confidence=0.5))
    clients = [SimpleUDPClient(a.host, int(p)) for p in a.ports.split(',') if p.strip()]

    def release():      # on quit (q or Ctrl-C): no hand, no magnet, so the hint fades and the fluid lets go
        for c in clients:
            for name in ('magneton', 'handon', 'gesture'):
                c.send_message('/' + name, 0.0)
    atexit.register(release)
    latest = {}
    if a.web:
        serve_preview(a.web, latest)
    cap = cv2.VideoCapture(a.camera)
    if not cap.isOpened():
        sys.exit('[hand] cannot open camera %d (macOS: allow Camera access for your terminal app)' % a.camera)
    print('[hand] sending to %s ports %s. q = quit, r = reset, m = mirror' % (a.host, a.ports))

    fx, fy, fs = OneEuro(), OneEuro(), OneEuro(mincutoff=0.6, beta=0.5)
    deb = Debounce()
    scope = Scope(a)
    mirror = not a.no_mirror
    t0 = time.monotonic()
    last = t0
    while True:
        ok, frame = cap.read()
        if not ok:
            time.sleep(0.01)
            continue
        now = time.monotonic()
        t, dt = now - t0, now - last
        last = now
        if mirror:
            frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(t * 1000))

        hand, gesture, raw, ratio, pts, size = None, NONE, NONE, 0.0, None, None
        if res.hand_landmarks:
            pts = [(p.x, p.y) for p in res.hand_landmarks[0]]
            raw, centre, ratio = classify(pts, a.pinch)
            gesture = deb(raw)
            hand = (fx(centre[0], t), 1.0 - fy(centre[1], t))           # y up, like TouchDesigner
            fh, fw = frame.shape[:2]
            size = fs(math.hypot((pts[0][0] - pts[9][0]) * fw, (pts[0][1] - pts[9][1]) * fh) / fh, t)
        else:
            deb(NONE)
            fx.reset(); fy.reset(); fs.reset()
        scope.update(gesture, hand, t, dt, size)

        vals = (('zoom', scope.oz), ('viewx', scope.ox), ('viewy', scope.oy),
                ('magnetx', min(1.0, max(0.0, scope.mx))), ('magnety', min(1.0, max(0.0, scope.my))),
                ('magneton', round(scope.mag, 3)), ('handon', 1.0 if hand else 0.0), ('gesture', float(gesture)))
        for c in clients:
            for name, v in vals:
                c.send_message('/' + name, float(v))
        if a.print:
            print(' '.join('%s=%.3f' % nv for nv in vals))

        if not a.no_preview or a.web:
            h, w = frame.shape[:2]
            if pts:
                for x, y in pts:
                    cv2.circle(frame, (int(x * w), int(y * h)), 4, (0, 255, 200), -1)
            lines = ['gesture: %s (raw %s)' % (NAMES[gesture], NAMES[raw]),
                     ('hand size %.2f (far %.2f .. near %.2f)' % (size, a.far, a.near) if a.zoommode == 'depth' and size is not None
                      else 'pinch ratio %.2f (< %.2f = pinch)' % (ratio, a.pinch)),
                     'zoom %.2f  view %.2f, %.2f' % (scope.oz, scope.ox, scope.oy),
                     'magnet %.2f at %.2f, %.2f' % (scope.mag, scope.mx, scope.my),
                     'autopilot' if not hand and t - scope.last_hand > a.idle else '']
            for i, s in enumerate(lines):
                cv2.putText(frame, s, (12, 28 + 26 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            if a.web:
                latest['jpg'] = cv2.imencode('.jpg', cv2.resize(frame, (960, int(960 * h / w))), [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
                latest['text'] = 'sending %s | %s | zoom %.2f%s | view %.2f, %.2f | magnet %.2f' % (
                    'HAND' if hand else 'no hand', NAMES[gesture], scope.oz,
                    ' (hand size %.2f)' % size if size is not None else '', scope.ox, scope.oy, scope.mag)
            if a.no_preview:
                continue
            cv2.imshow('hand -> OSC', frame)
            k = cv2.waitKey(1) & 0xFF
            if k == ord('q'):
                break
            if k == ord('r'):
                scope.reset()
                scope.last_hand = t          # also restarts the idle timer, so autopilot doesn't undo it
            if k == ord('m'):
                mirror = not mirror
    cap.release()
    if not a.no_preview:
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
