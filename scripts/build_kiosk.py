# NODE kiosk: visitor god-mode page (/) and full operator page (/operator), served by the laptop rig.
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
addnum(lk, 'float', 'Glass', 'Frosted glass', 0.8, 0, 1)
addnum(lk, 'float', 'Grain', 'Grain', 0.5, 0, 1)
addnum(lk, 'int', 'Cellcount', 'Max cells', 40, 1, 96)
addnum(lk, 'float', 'Cellsize', 'Cell size', 0.11, 0.02, 0.3)

# ---- third sender for the wall
if not hasattr(m.par, 'Engineport3'):
    addnum(setup, 'int', 'Engineport3', 'Engine OSC port (wall)', 7003, 1024, 65535)
if not hasattr(m.par, 'Kioskport'):
    addnum(setup, 'int', 'Kioskport', 'Kiosk web page port', 9090, 1024, 65535)
for n in ('osc_out3', 'kiosk_web', 'kiosk_cb', 'kiosk_html', 'kiosk_op_html'):
    if m.op(n) is not None:
        m.op(n).destroy()
o3 = place(m.create(td.oscoutCHOP, 'osc_out3'), 2, -3)
o3.inputConnectors[0].connect(m.op('ctrl_params'))
P(o3, 'netaddress', expr='parent().par.Enginehost')
P(o3, 'port', expr='parent().par.Engineport3')

# ---- kiosk web page
OPHTML = r'''<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<title>NODE operator</title>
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


# ---- visitor page: species dial + 4 big faders, each mapped to safe ranges in kiosk_cb
HTML = r'''<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<title>NODE god mode</title>
<style>
*{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%;background:#07090d;color:#eef2f8;font:16px -apple-system,Helvetica,Arial,sans-serif;touch-action:none;overflow:hidden}
#bg{position:fixed;inset:-10%;filter:blur(70px) saturate(1.2);opacity:.55;transition:background 2s}
#grain{position:fixed;inset:0;opacity:.07;pointer-events:none;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)'/%3E%3C/svg%3E")}
.wrap{position:relative;display:grid;grid-template-columns:minmax(300px,40%) 1fr;grid-template-rows:auto 1fr auto;gap:22px;height:100%;padding:26px 32px}
.card{background:rgba(18,22,30,.55);border:1px solid rgba(255,255,255,.08);border-radius:26px;backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px)}
header{grid-column:1/3;display:flex;align-items:center;justify-content:space-between;gap:20px}
h1{margin:0;font-size:34px;font-weight:650;letter-spacing:.01em}
h1 small{display:block;font-size:12px;color:#8c97aa;font-weight:500;letter-spacing:.22em;text-transform:uppercase;margin-bottom:6px}
.live{display:flex;align-items:center;gap:18px;padding:12px 18px}
.chips{display:flex;gap:8px}.chip{width:30px;height:30px;border-radius:50%;box-shadow:0 0 16px currentColor;transition:background 1s,color 1s}
.meter{width:120px;height:10px;border-radius:5px;background:rgba(255,255,255,.08);overflow:hidden}
.meter i{display:block;height:100%;width:0;background:linear-gradient(90deg,#3be0c0,#ffd36b,#ff6b8b);transition:width .15s}
.live span{font-size:12px;color:#8c97aa;letter-spacing:.14em;text-transform:uppercase}
.dialbox{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:18px;min-height:0}
.dialbox h2,.faders h2{margin:0 0 6px;font-size:13px;letter-spacing:.2em;text-transform:uppercase;color:#8c97aa;font-weight:600}
svg#dial{width:100%;max-width:420px;flex:1;min-height:0}
.seg{cursor:pointer}.seg path{fill:rgba(255,255,255,.05);stroke:rgba(255,255,255,.12);stroke-width:1.5;transition:fill .3s}
.seg.on path{fill:url(#gon);stroke:transparent}.seg text{fill:#cdd5e2;font-size:15px;font-weight:600;text-anchor:middle;dominant-baseline:middle;pointer-events:none}
.seg.on text{fill:#05070b}
#name{font-size:30px;font-weight:650;margin-top:4px}
.faders{display:flex;flex-direction:column;padding:18px 22px;min-height:0}
.row{flex:1;display:flex;gap:18px;min-height:0}
.fader{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;gap:10px}
.fader b{font-size:20px;font-weight:650}.fader em{font-style:normal;font-size:12px;color:#8c97aa;text-align:center;min-height:30px}
.track{position:relative;flex:1;width:min(92px,100%);border-radius:46px;background:rgba(255,255,255,.06);overflow:hidden;border:1px solid rgba(255,255,255,.08)}
.fill{position:absolute;left:0;right:0;bottom:0;border-radius:46px;background:linear-gradient(0deg,var(--a),var(--b));opacity:.9}
.knob{position:absolute;left:10px;right:10px;height:14px;border-radius:7px;background:#fff;box-shadow:0 0 18px var(--b)}
footer{grid-column:1/3;text-align:center;font-size:15px;color:#aab4c4;letter-spacing:.04em}
footer b{color:#fff}
@media (orientation:portrait){.wrap{grid-template-columns:1fr;grid-template-rows:auto 38% 1fr auto}header,footer{grid-column:1}h1{font-size:26px}}
</style></head><body>
<div id="bg"></div><div id="grain"></div>
<div class="wrap">
 <header><h1><small>Bio game of NODE</small>Shape the colony</h1>
  <div class="live card"><span>Camera colours</span><div class="chips" id="chips"></div><span>Voice</span><div class="meter"><i id="lv"></i></div></div></header>
 <div class="dialbox card"><h2>Species</h2><svg id="dial" viewBox="-160 -160 320 320"></svg><div id="name"></div></div>
 <div class="faders card"><h2>Environment</h2><div class="row" id="faders"></div></div>
 <footer><b>Talk, sing or clap</b> near the camera to grow new cells. Their colours come from what it sees.</footer>
</div>
<script>
const F=[['Energy','How fast they drift','#4b7bff','#3be0c0'],['Bloom','How big they grow','#ff8f6b','#ffd36b'],
 ['Frost','How thick the glass is','#8fa3ff','#e7ecff'],['Voice','How much your voice spawns','#ff6b8b','#ffb36b']];
let S=null,pend={},tm=null,last=Date.now(),drag=null;
const $=s=>document.querySelector(s),NS='http://www.w3.org/2000/svg';
function send(n,v){last=Date.now();pend[n]=v;if(!tm)tm=setTimeout(()=>{tm=null;const q=pend;pend={};for(const k in q)fetch('/vset?name='+k+'&value='+q[k]).catch(()=>{})},60)}
function hsl(h,s,l){return 'hsl('+Math.round(h*360)+','+s+'%,'+l+'%)'}
function seg(i,n,lab){const a0=(i/n-.25)*2*Math.PI+.04,a1=((i+1)/n-.25)*2*Math.PI-.04,R=150,r=78,p=(a,rr)=>[rr*Math.cos(a),rr*Math.sin(a)];
 const [x0,y0]=p(a0,R),[x1,y1]=p(a1,R),[x2,y2]=p(a1,r),[x3,y3]=p(a0,r),g=document.createElementNS(NS,'g');g.setAttribute('class','seg');
 g.innerHTML='<path d="M'+x0+' '+y0+'A'+R+' '+R+' 0 0 1 '+x1+' '+y1+'L'+x2+' '+y2+'A'+r+' '+r+' 0 0 0 '+x3+' '+y3+'Z"/>';
 const am=(a0+a1)/2,t=document.createElementNS(NS,'text');t.setAttribute('x',114*Math.cos(am));t.setAttribute('y',114*Math.sin(am));t.textContent=lab;g.appendChild(t);
 g.onpointerdown=()=>{S.Model.v=i;send('Model',i);draw()};return g}
function build(){
 const d=$('#dial');d.innerHTML='<defs><linearGradient id="gon" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3be0c0"/><stop offset="1" stop-color="#4b7bff"/></linearGradient><radialGradient id="core"><stop offset="0" stop-color="rgba(255,255,255,.18)"/><stop offset="1" stop-color="rgba(255,255,255,0)"/></radialGradient></defs><circle r="70" fill="url(#core)"/><circle id="dot" r="12" fill="#fff"/>';
 S.Model.menu.forEach((l,i)=>d.appendChild(seg(i,S.Model.menu.length,l.replace(/^\d+\s*/,''))));
 const ff=$('#faders');for(const [n,h,a,b] of F){const e=document.createElement('div');e.className='fader';e.id='f_'+n;e.style.setProperty('--a',a);e.style.setProperty('--b',b);
  e.innerHTML='<b>'+n+'</b><div class="track"><div class="fill"></div><div class="knob"></div></div><em>'+h+'</em>';ff.appendChild(e);
  const tr=e.querySelector('.track'),mv=ev=>{const r=tr.getBoundingClientRect();S[n]=Math.min(1,Math.max(0,1-(ev.clientY-r.top)/r.height));send(n,S[n].toFixed(3));draw()};
  tr.onpointerdown=ev=>{tr.setPointerCapture(ev.pointerId);drag=n;mv(ev)};tr.onpointermove=ev=>{if(drag==n)mv(ev)};tr.onpointerup=tr.onpointercancel=()=>drag=null}
 const c=$('#chips');for(let i=0;i<5;i++){const e=document.createElement('div');e.className='chip';c.appendChild(e)}}
function draw(){
 document.querySelectorAll('.seg').forEach((g,i)=>g.classList.toggle('on',S.Model.v==i));
 const n=S.Model.menu.length,a=((S.Model.v+.5)/n-.25)*2*Math.PI;$('#dot').setAttribute('cx',52*Math.cos(a));$('#dot').setAttribute('cy',52*Math.sin(a));
 $('#name').textContent=S.Model.menu[S.Model.v].replace(/^\d+\s*/,'');
 for(const [k] of F){const e=$('#f_'+k);if(!e)continue;const t=S[k];e.querySelector('.fill').style.height=(t*100)+'%';e.querySelector('.knob').style.bottom='calc('+(t*100)+'% - 7px)'}
 const P=S.palette||[];document.querySelectorAll('.chip').forEach((e,i)=>{const h=P[i];e.style.display=h==null?'none':'';if(h!=null){e.style.background=hsl(h,80,60);e.style.color=hsl(h,80,60)}});
 if(P.length)$('#bg').style.background=P.map((h,i)=>'radial-gradient(circle at '+[20,80,50,15,85][i]+'% '+[25,30,80,85,75][i]+'%, '+hsl(h,75,50)+' 0, transparent 45%)').join(',');
 $('#lv').style.width=Math.min(100,(S.level||0)*120)+'%'}
async function poll(){try{const j=await (await fetch('/vstate')).json();const first=!S;
  if(S){for(const k in j)if(pend[k]===undefined&&drag!==k&&!(k=='Model'&&Date.now()-last<1500))S[k]=j[k]}else S=j;
  if(first)build();draw()}catch(e){}}
poll();setInterval(poll,700);
setInterval(()=>{if(Date.now()-last>60000){last=Date.now();fetch('/vreset').catch(()=>{})}},5000);
</script></body></html>
'''

CB = r'''# Kiosk web server: GET / page, GET /state JSON, GET /set?name=&value= sets a laptop control
import json
import time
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

# Visitor faders: 0..1 mapped onto safe ranges of several controls
VIS = {'Energy': [('Speed', 0.3, 1.0), ('Swirl', 0.2, 0.8), ('Gravity', 0.3, 0.8)],
       'Bloom': [('Cellsize', 0.07, 0.16), ('Cellcount', 24, 56)],
       'Frost': [('Glass', 0.45, 0.95), ('Grain', 0.3, 0.7)],
       'Voice': [('Audioseed', 0.3, 1.0), ('Audiogain', 4.0, 16.0)]}
VDEF = {'Energy': 0.6, 'Bloom': 0.5, 'Frost': 0.7, 'Voice': 0.5}

def _vt():
    return parent().fetch('kiosk_visitor', dict(VDEF), storeDefault=True)

def _vset(name, value):
    c = _ctrl()
    if name == 'Model':
        p = c.par.Model
        p.menuIndex = min(max(int(float(value)), 0), len(p.menuNames) - 1)
        return True
    if name not in VIS:
        return False
    t = min(max(float(value), 0.0), 1.0)
    vt = _vt(); vt[name] = t; parent().store('kiosk_visitor', vt)
    for par, lo, hi in VIS[name]:
        p = getattr(c.par, par, None)
        if p is not None:
            v = lo + (hi - lo) * t
            p.val = int(round(v)) if p.style == 'Int' else v
    return True

def _vreset():
    # One reset per idle period, timed from the last visitor touch on any screen
    if parent().fetch('kiosk_idle_done', False) or time.time() - parent().fetch('kiosk_last', 0) < 60:
        return
    for k, v in VDEF.items():
        _vset(k, v)
    parent().store('kiosk_idle_done', True)

def _vstate():
    p = _ctrl().par.Model
    out = {'Model': {'v': p.menuIndex, 'menu': list(p.menuLabels)}}
    out.update(_vt())
    ca = op('/template/custom_content/ca')
    try:
        out['palette'] = [round(ch.eval(), 3) for ch in ca.op('palette').chans()]
        out['level'] = round(float(ca.op('level1')[0].eval()), 3)
    except Exception:
        pass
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
    elif uri == '/operator':
        response['content-type'] = 'text/html; charset=utf-8'
        response['data'] = op('kiosk_op_html').text
    elif uri in ('/vstate', '/vset', '/vreset'):
        try:
            if uri == '/vset':
                _vset(pars.get('name', ''), pars.get('value', '0'))
                parent().store('kiosk_last', time.time())
                parent().store('kiosk_idle_done', False)
            elif uri == '/vreset':
                _vreset()
            data = _vstate()
        except Exception as e:
            data = {'error': str(e)}
        response['content-type'] = 'application/json'
        response['data'] = json.dumps(data)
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
ho = place(m.create(td.textDAT, 'kiosk_op_html'), 4, -3); ho.text = OPHTML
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
print('[kiosk] open http://%s:%d/ on the kiosk (operator: /operator); wall OSC -> %s:%d' % (lip, int(m.par.Kioskport.eval()),
      m.par.Enginehost.eval(), int(m.par.Engineport3.eval())))
