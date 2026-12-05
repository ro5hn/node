# NODE kiosk: god-mode web page served by the laptop rig, for any touchscreen / iPad browser.
#   Page -> /node_mvp/controls parameters -> ctrl_params -> OSC to pool 1 (7001), pool 2 (7002), wall (7003)
#   Open http://<laptop IP>:<Kioskport>/ on the kiosk. Same LAN, no auth (like OSC).
#   exec(open('/Users/roshannadhani/tdmcp-bridge/build_kiosk.py').read())
import td
from td import *
import socket

m = op('/node_mvp')
ctrl = m.op('controls')
setup = m.customPages[0]

def P(o, name, val=None, expr=None):
    p = getattr(o.par, name)
    if expr is not None:
        p.expr = expr
    else:
        p.val = val

def place(o, x, y):
    o.nodeX, o.nodeY = x * 200, y * 160
    return o

def addnum(page, kind, name, label, default, lo, hi):
    p = (page.appendInt if kind == 'int' else page.appendFloat)(name, label=label)[0]
    p.default = p.val = default
    p.normMin = p.min = lo
    p.normMax = p.max = hi
    p.clampMin = p.clampMax = True
    return p

# ---- v6 look controls on the laptop panel (same names as on ca = OSC addresses)
MODELS = ['ink', 'section', 'fluoro', 'pebble', 'watercolor']
for pg in list(ctrl.customPages):
    if pg.name == 'Look':
        pg.destroy()
lk = ctrl.appendCustomPage('Look')
mp = lk.appendMenu('Model', label='Model')[0]
mp.menuNames = MODELS
mp.menuLabels = ['1 Ink', '2 Section', '3 Fluoro', '4 Pebble', '5 Watercolor']
mp.default = mp.val = 'ink'
addnum(lk, 'float', 'Glass', 'Frosted glass', 0.6, 0, 1)
addnum(lk, 'float', 'Grain', 'Grain', 0.5, 0, 1)
addnum(lk, 'int', 'Cellcount', 'Max cells', 40, 1, 96)
addnum(lk, 'float', 'Cellsize', 'Cell size', 0.11, 0.02, 0.3)

# ---- third sender for the wall
if not hasattr(m.par, 'Engineport3'):
    addnum(setup, 'int', 'Engineport3', 'Engine OSC port (wall)', 7003, 1024, 65535)
if not hasattr(m.par, 'Kioskport'):
    addnum(setup, 'int', 'Kioskport', 'Kiosk web page port', 9090, 1024, 65535)
for n in ('osc_out3', 'kiosk_web', 'kiosk_cb', 'kiosk_html'):
    if m.op(n) is not None:
        m.op(n).destroy()
o3 = place(m.create(td.oscoutCHOP, 'osc_out3'), 2, -3)
o3.inputConnectors[0].connect(m.op('ctrl_params'))
P(o3, 'netaddress', expr='parent().par.Enginehost')
P(o3, 'port', expr='parent().par.Engineport3')

# ---- kiosk web page
HTML = r'''<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<title>NODE god mode</title>
<style>
*{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%;background:#0b0d12;color:#e8ecf3;font:15px -apple-system,Helvetica,Arial,sans-serif;touch-action:none;overflow:hidden}
.wrap{display:flex;flex-direction:column;height:100%;padding:22px 28px;gap:18px}
header{display:flex;align-items:center;justify-content:space-between}
h1{margin:0;font-size:26px;font-weight:600;letter-spacing:.04em}
h1 small{display:block;font-size:12px;color:#7d8799;font-weight:400;letter-spacing:.12em;text-transform:uppercase;margin-top:4px}
.status{font-size:12px;color:#7d8799}.status b{color:#46d39a}.status.off b{color:#ff6b6b}
.models{display:flex;gap:10px}
.models button,.btn{flex:1;padding:16px 8px;border-radius:14px;border:1px solid #2a3140;background:#151a23;color:#cdd5e2;font-size:16px;font-weight:600}
.models button.on{background:linear-gradient(135deg,#3be0c0,#4b7bff);color:#05070b;border-color:transparent}
.main{flex:1;display:flex;gap:14px;min-height:0}
.fader{flex:1;min-width:0;overflow:hidden;display:flex;flex-direction:column;align-items:center;gap:10px;background:#11151d;border:1px solid #1f2532;border-radius:18px;padding:14px 6px}
.fader .val{font-size:13px;color:#9fb0c8;font-variant-numeric:tabular-nums}
.fader .lab{font-size:12px;text-align:center;color:#cdd5e2;text-transform:uppercase;letter-spacing:.08em;min-height:30px}
.track{position:relative;flex:1;width:min(56px,80%);border-radius:28px;background:#1b212c;overflow:hidden}
.fill{position:absolute;left:0;right:0;bottom:0;background:linear-gradient(0deg,#4b7bff,#3be0c0);border-radius:28px}
.knob{position:absolute;left:4px;right:4px;height:10px;border-radius:5px;background:#fff;box-shadow:0 0 12px #3be0c0}
.side{width:200px;display:flex;flex-direction:column;gap:12px}
.btn.on{background:#3be0c0;color:#05070b;border-color:transparent}
.btn.reset{background:#2a1418;border-color:#5a2730;color:#ff8f8f}
@media (max-width:900px){.wrap{padding:16px;gap:12px}#faders{gap:8px!important}.side{width:120px}.fader{padding:10px 2px}.track{width:min(38px,80%)}.models{gap:6px}.models button{font-size:13px;padding:12px 2px}}
@media (orientation:portrait){.main{flex-direction:column}.side{width:auto;flex-direction:row;height:84px}}
</style></head><body>
<div class="wrap">
 <header><h1>God mode<small>Bio game of NODE</small></h1><div id="st" class="status">link <b>&#9679;</b></div></header>
 <div class="models" id="models"></div>
 <div class="main"><div style="flex:1;min-width:0;display:flex;gap:14px" id="faders"></div>
  <div class="side">
   <button class="btn" data-tog="Pause">Pause</button>
   <button class="btn" data-tog="Showinputs">Show camera</button>
   <button class="btn reset" id="reset">Reset</button>
  </div></div>
</div>
<script>
const FADERS=[['Speed','Speed'],['Swirl','Swirl'],['Gravity','Rise (wall)'],['Audioseed','Voice → cells'],['Audiogain','Mic gain'],
 ['Cellsize','Cell size'],['Cellcount','Max cells'],['Glass','Frost'],['Grain','Grain'],['Volume','Drone']];
let S={},pend={},tm=null;
const $=s=>document.querySelector(s);
function send(name,v){pend[name]=v;if(!tm)tm=setTimeout(flush,50)}
function flush(){tm=null;const q=pend;pend={};for(const k in q)fetch('/set?name='+k+'&value='+q[k]).catch(()=>{})}
function fmt(c){return c.int?Math.round(c.v):(+c.v).toFixed(c.max>2?1:2)}
function draw(){
 for(const [n] of FADERS){const c=S[n];if(!c)continue;const t=(c.v-c.min)/(c.max-c.min),e=document.getElementById('f_'+n);
  e.querySelector('.fill').style.height=(t*100)+'%';e.querySelector('.knob').style.bottom='calc('+(t*100)+'% - 5px)';e.querySelector('.val').textContent=fmt(c)}
 document.querySelectorAll('#models button').forEach((b,i)=>b.classList.toggle('on',S.Model&&S.Model.v==i));
 document.querySelectorAll('[data-tog]').forEach(b=>b.classList.toggle('on',S[b.dataset.tog]&&S[b.dataset.tog].v>0.5));
}
function build(){
 const mm=$('#models');S.Model.menu.forEach((l,i)=>{const b=document.createElement('button');b.textContent=l;b.onclick=()=>{S.Model.v=i;send('Model',i);draw()};mm.appendChild(b)});
 const ff=$('#faders');
 for(const [n,l] of FADERS){if(!S[n])continue;const d=document.createElement('div');d.className='fader';d.id='f_'+n;
  d.innerHTML='<div class="val"></div><div class="track"><div class="fill"></div><div class="knob"></div></div><div class="lab">'+l+'</div>';ff.appendChild(d);
  const tr=d.querySelector('.track');const mv=ev=>{const r=tr.getBoundingClientRect();let t=1-(ev.clientY-r.top)/r.height;t=Math.min(1,Math.max(0,t));
   const c=S[n];c.v=c.min+t*(c.max-c.min);if(c.int)c.v=Math.round(c.v);send(n,c.v);draw()};
  tr.addEventListener('pointerdown',ev=>{tr.setPointerCapture(ev.pointerId);d.drag=1;mv(ev)});
  tr.addEventListener('pointermove',ev=>{if(d.drag)mv(ev)});tr.addEventListener('pointerup',()=>d.drag=0);tr.addEventListener('pointercancel',()=>d.drag=0)}
 document.querySelectorAll('[data-tog]').forEach(b=>b.onclick=()=>{const c=S[b.dataset.tog];c.v=c.v>0.5?0:1;send(b.dataset.tog,c.v);draw()});
 $('#reset').onclick=()=>send('Reset',1);
}
async function poll(first){
 try{const r=await fetch('/state');const j=await r.json();
  for(const k in j){if(S[k]&&(pend[k]!==undefined||document.querySelector('#f_'+k+'.fader')?.drag))continue;S[k]=j[k]}
  if(first)build();draw();$('#st').className='status'}catch(e){$('#st').className='status off'}
}
poll(true);setInterval(poll,1500);
</script></body></html>
'''

CB = r'''# Kiosk web server: GET / page, GET /state JSON, GET /set?name=&value= sets a laptop control
import json
SHOW = ['Model', 'Speed', 'Swirl', 'Gravity', 'Audioseed', 'Audiogain', 'Cellsize', 'Cellcount',
        'Glass', 'Grain', 'Volume', 'Pause', 'Showinputs']

def _ctrl():
    return op('controls')

def _state():
    c, out = _ctrl(), {}
    for n in SHOW:
        p = getattr(c.par, n, None)
        if p is None:
            continue
        if p.isMenu:
            out[n] = {'v': p.menuIndex, 'menu': list(p.menuLabels)}
        elif p.isToggle:
            out[n] = {'v': 1 if p.eval() else 0}
        else:
            out[n] = {'v': float(p.eval()), 'min': p.normMin, 'max': p.normMax, 'int': p.style == 'Int'}
    return out

def _set(name, value):
    p = getattr(_ctrl().par, name, None)
    if p is None or (name not in SHOW and name != 'Reset'):
        return False
    v = float(value)
    if p.isPulse:
        p.pulse()
    elif p.isMenu:
        p.menuIndex = int(v)
    elif p.isToggle:
        p.val = v > 0.5
    else:
        p.val = min(max(v, p.normMin), p.normMax)
    return True

def onHTTPRequest(webServerDAT, request, response):
    uri = request.get('uri', '/').split('?')[0]
    pars = request.get('pars', {}) or {}
    response['statusCode'] = 200
    response['statusReason'] = 'OK'
    if uri in ('/', '/index.html'):
        response['content-type'] = 'text/html; charset=utf-8'
        response['data'] = op('kiosk_html').text
    elif uri == '/state':
        response['content-type'] = 'application/json'
        response['data'] = json.dumps(_state())
    elif uri == '/set':
        try:
            ok = _set(pars.get('name', ''), pars.get('value', '0'))
        except Exception:
            ok = False
        response['content-type'] = 'application/json'
        response['data'] = json.dumps({'ok': ok})
    else:
        response['statusCode'] = 404
        response['statusReason'] = 'Not Found'
        response['data'] = 'not found'
    return response

def onWebSocketOpen(webServerDAT, client, uri):
    return
def onWebSocketClose(webServerDAT, client):
    return
def onWebSocketReceiveText(webServerDAT, client, data):
    return
def onWebSocketReceiveBinary(webServerDAT, client, data):
    return
def onServerStart(webServerDAT):
    return
def onServerStop(webServerDAT):
    return
'''

h = place(m.create(td.textDAT, 'kiosk_html'), 4, -1); h.text = HTML
cb = place(m.create(td.textDAT, 'kiosk_cb'), 4, -2); cb.text = CB
ws = place(m.create(td.webserverDAT, 'kiosk_web'), 5, -1)
P(ws, 'callbacks', cb.path)
P(ws, 'port', expr='parent().par.Kioskport')
P(ws, 'active', True)

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(('8.8.8.8', 80)); lip = s.getsockname()[0]
except Exception:
    lip = '<laptop IP>'
finally:
    s.close()
print('[kiosk] open http://%s:%d/ on the kiosk; wall OSC -> %s:%d' % (lip, int(m.par.Kioskport.eval()),
      m.par.Enginehost.eval(), int(m.par.Engineport3.eval())))
