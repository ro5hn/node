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

CLOUD_URL = 'https://node-kiosk.vercel.app'

# ---- v6 look controls on the laptop panel (same names as on ca = OSC addresses)
MODELS = ['ink', 'section', 'fluoro', 'pebble', 'watercolor', 'ferro']
for pg in list(ctrl.customPages):
    if pg.name == 'Look':
        pg.destroy()
lk = ctrl.appendCustomPage('Look')
mp = lk.appendMenu('Model', label='Model')[0]
mp.menuNames = MODELS
mp.menuLabels = ['1 Ink', '2 Section', '3 Fluoro', '4 Pebble', '5 Watercolor', '6 Ferro']
mp.default = mp.val = 'ink'
addnum(lk, 'float', 'Glass', 'Frosted glass', 0.55, 0, 1)
addnum(lk, 'float', 'Grain', 'Grain', 0.5, 0, 1)
addnum(lk, 'int', 'Cellcount', 'Max cells', 40, 1, 96)
addnum(lk, 'float', 'Cellsize', 'Cell size', 0.11, 0.02, 0.3)

# ---- third sender for the wall
if not hasattr(m.par, 'Engineport3'):
    addnum(setup, 'int', 'Engineport3', 'Engine OSC port (wall)', 7003, 1024, 65535)
if not hasattr(m.par, 'Kioskport'):
    addnum(setup, 'int', 'Kioskport', 'Kiosk web page port', 9090, 1024, 65535)
if not hasattr(m.par, 'Cloudurl'):
    cu = setup.appendStr('Cloudurl', label='Cloud kiosk URL (Vercel)')[0]
    cu.default = cu.val = CLOUD_URL
for n in ('osc_out3', 'kiosk_web', 'kiosk_cb', 'kiosk_html', 'kiosk_op_html', 'cloud_web', 'cloud_cb', 'cloud_exec'):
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
<link rel="preconnect" href="https://fonts.gstatic.com"><link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,500;1,300&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent}
:root{--serif:"Cormorant Garamond","Didot","Bodoni 72","Baskerville",Georgia,serif;--sans:-apple-system,"Helvetica Neue",Inter,Arial,sans-serif;
 --ink:#1d1d1f;--mute:#8a8a8e;--line:rgba(0,0,0,.08);--lime:#d4ef3a}
html,body{margin:0;height:100%;color:var(--ink);font:400 16px var(--sans);touch-action:none;overflow:hidden;
 background:#f5f4f2 radial-gradient(rgba(0,0,0,.07) 1px,transparent 1.2px) 0 0/22px 22px}
.wrap{display:grid;grid-template-columns:minmax(250px,24%) 1fr minmax(300px,30%);grid-template-rows:1fr auto;
 grid-template-areas:'side prev sl' 'ft ft ft';gap:22px;height:100%;padding:30px 34px}
.side{grid-area:side;display:flex;flex-direction:column;min-height:0}
.brand{display:flex;align-items:center;gap:12px;font-size:15px;font-weight:500}
.brand i{width:38px;height:38px;border-radius:10px;background:#fff;border:1px solid var(--line);display:grid;place-items:center;font-style:normal;font-size:18px}
h1{font:300 54px/1 var(--serif);margin:34px 0 8px;letter-spacing:-.01em}
.sub{color:var(--mute);font-size:14px;margin-bottom:26px}
.modes{display:flex;flex-direction:column;gap:10px;flex:1;min-height:0}
.modes button{flex:1;max-height:76px;display:flex;align-items:center;gap:14px;padding:0 18px;border-radius:16px;border:1px solid var(--line);
 background:rgba(255,255,255,.85);font:500 17px var(--sans);color:var(--ink);text-align:left;box-shadow:0 1px 2px rgba(0,0,0,.03);transition:background .3s}
.modes button span{display:block;font-size:12px;font-weight:400;color:var(--mute);margin-top:3px}
.modes button i{width:12px;height:12px;border-radius:50%;border:1.5px solid #c9c9cc;flex:none}
.modes button.on{background:linear-gradient(120deg,#e9f5c9,#cfe6b8 60%,#bcd9c4);border-color:transparent}
.modes button.on i{background:var(--lime);border-color:var(--lime);box-shadow:0 0 0 5px rgba(212,239,58,.3)}
.prev{grid-area:prev;position:relative;border-radius:22px;overflow:hidden;min-height:0;transition:background 2s;
 background:linear-gradient(160deg,#fbfbfa,#eceae6)}
.prev .lab{position:absolute;left:24px;top:20px;font-size:13px;color:rgba(0,0,0,.55)}
.prev .big{position:absolute;left:24px;top:42px;font:300 46px var(--serif)}
.prev .cap{position:absolute;left:24px;bottom:20px;font-size:13px;color:rgba(0,0,0,.5)}
#cell{position:absolute;inset:0;width:100%;height:100%;transition:filter .3s}
.sl{grid-area:sl;display:flex;flex-direction:column;gap:12px;min-height:0}
.s{flex:1;max-height:150px;background:rgba(255,255,255,.85);border:1px solid var(--line);border-radius:18px;padding:18px 22px;
 display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 1px 2px rgba(0,0,0,.03)}
.s .top{display:flex;justify-content:space-between;align-items:baseline}
.s b{font-weight:500;font-size:17px}.s .v{font:300 30px var(--sans);letter-spacing:-.02em}
.s em{font-style:normal;font-size:12px;color:var(--mute)}
.tr{position:relative;height:44px;cursor:pointer}
.tr:before{content:"";position:absolute;left:0;right:0;top:21px;height:2px;background:#e3e2df;border-radius:1px}
.tr .f{position:absolute;left:0;top:21px;height:2px;background:var(--ink);border-radius:1px}
.tr .k{position:absolute;top:12px;width:20px;height:20px;margin-left:-10px;border-radius:50%;background:var(--lime);box-shadow:0 0 0 6px rgba(212,239,58,.28)}
footer{grid-area:ft;background:rgba(255,255,255,.85);border:1px solid var(--line);border-radius:16px;padding:14px 20px;font-size:14px;color:var(--mute)}
footer b{color:var(--ink);font-weight:500}
@media (orientation:portrait){.wrap{grid-template-columns:1fr 1.2fr;grid-template-rows:minmax(0,40%) minmax(0,1fr) auto;grid-template-areas:'side prev' 'sl sl' 'ft ft'}
 h1{font-size:36px;margin:14px 0 4px}.sub{margin-bottom:12px}.modes{gap:8px}.modes button{min-height:0;padding:0 14px}
 .s{max-height:none;min-height:0;padding:8px 20px;justify-content:center;gap:2px}.s em{display:none}.s .v{font-size:24px}}
</style></head><body>
<div class="wrap">
 <div class="side"><div class="brand"><i>&#10035;</i>NODE</div><h1>Shape the colony</h1><div class="sub">Choose a species, then tune its world.</div>
  <div class="modes" id="modes"></div></div>
 <div class="prev" id="prev"><canvas id="cell"></canvas><div class="lab">Your cell</div><div class="big" id="name"></div><div class="cap">Live preview</div></div>
 <div class="sl" id="sl"></div>
 <footer><b>Talk, sing or clap</b> near the camera to grow new cells. Their colours come from what it sees.</footer>
</div>
<script>
const F=[['Energy','How fast they drift'],['Bloom','How big they grow'],['Frost','How thick the glass is'],['Voice','How much your voice spawns']];
const SUB=['Drawn ink, ringed eyes','Microscope cross-section','Fluorescent glow','Smooth pebbles','Soft watercolour blooms','Black magnetic liquid'];
let S=null,pend={},tm=null,last=Date.now(),drag=null;
const $=s=>document.querySelector(s);
function send(n,v){last=Date.now();pend[n]=v;if(!tm)tm=setTimeout(()=>{tm=null;const q=pend;pend={};for(const k in q)fetch('/vset?name='+k+'&value='+q[k]).catch(()=>{})},60)}
function hsl(h,s,l,a){return 'hsla('+Math.round(h*360)+','+s+'%,'+l+'%,'+(a==null?1:a)+')'}
function nm(i){return S.Model.menu[i].replace(/^\d+\s*/,'')}
function build(){
 const md=$('#modes');S.Model.menu.forEach((l,i)=>{const b=document.createElement('button');b.innerHTML='<i></i><div>'+nm(i)+'<span>'+(SUB[i]||'')+'</span></div>';
  b.onpointerdown=()=>{S.Model.v=i;send('Model',i);draw()};md.appendChild(b)});
 const sl=$('#sl');for(const [n,h] of F){const e=document.createElement('div');e.className='s';e.id='s_'+n;
  e.innerHTML='<div class="top"><b>'+n+'</b><span class="v"></span></div><div class="tr"><div class="f"></div><div class="k"></div></div><em>'+h+'</em>';sl.appendChild(e);
  const tr=e.querySelector('.tr'),mv=ev=>{const r=tr.getBoundingClientRect();S[n]=Math.min(1,Math.max(0,(ev.clientX-r.left)/r.width));send(n,S[n].toFixed(3));draw()};
  tr.onpointerdown=ev=>{tr.setPointerCapture(ev.pointerId);drag=n;mv(ev)};tr.onpointermove=ev=>{if(drag==n)mv(ev)};tr.onpointerup=tr.onpointercancel=()=>drag=null}}
function draw(){
 document.querySelectorAll('.modes button').forEach((b,i)=>b.classList.toggle('on',S.Model.v==i));$('#name').textContent=nm(S.Model.v);
 for(const [k] of F){const e=$('#s_'+k);const t=S[k];e.querySelector('.f').style.width=(t*100)+'%';e.querySelector('.k').style.left=(t*100)+'%';e.querySelector('.v').textContent=Math.round(t*100)}
 const P=S.palette||[];if(P.length>1)$('#prev').style.background='linear-gradient(160deg,'+hsl(P[0],45,93)+','+hsl(P[1],35,86)+')'}
async function poll(){try{const j=await (await fetch('/vstate')).json();if(!j.Model)return;const first=!S;
  if(S){for(const k in j)if(pend[k]===undefined&&drag!==k&&!(k=='Model'&&Date.now()-last<1500))S[k]=j[k]}else S=j;
  if(first)build();draw()}catch(e){}}
// live preview cell: palette colours, sliders drive swirl (Energy), size (Bloom), blur (Frost), pulse (Voice)
const cv=$('#cell'),g2=cv.getContext('2d');let ph=0,lt=performance.now(),pulse=0;
function fit(){const r=devicePixelRatio||1;cv.width=cv.clientWidth*r;cv.height=cv.clientHeight*r}addEventListener('resize',fit);fit();
function hu(i){const P=S&&S.palette&&S.palette.length?S.palette:[.07,.6,.9,.15,.5];return P[i%P.length]}
function blob(x,y,r,c,a){const g=g2.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,c);g.addColorStop(1,'rgba(0,0,0,0)');g2.globalAlpha=a;g2.fillStyle=g;g2.fillRect(x-r,y-r,2*r,2*r);g2.globalAlpha=1}
function frame(t){const dt=Math.min(.1,(t-lt)/1000);lt=t;requestAnimationFrame(frame);if(!S||!cv.width)return;
 const W=cv.width,H=cv.height,x0=W/2,y0=H*.54,e=S.Energy,b=S.Bloom,f=S.Frost,v=S.Voice,m=S.Model.v;
 pulse+=((S.level||0)*v*2.5-pulse)*Math.min(1,dt*6);ph+=dt*(.1+1.4*e);
 const R=Math.min(W,H)*(.2+.13*b)*(1+.12*Math.min(1,pulse));
 g2.setTransform(1,0,0,1,0,0);g2.clearRect(0,0,W,H);
 blob(x0,y0,R*1.55,hsl(hu(2),90,75,.55),1);
 g2.lineWidth=R*.08;for(const [k,i] of [[-1,2],[1,4],[0,1]]){g2.strokeStyle=hsl(hu(i),95,68);g2.globalAlpha=.4;g2.beginPath();
  g2.arc(x0+k*R*.05,y0-k*R*.03,R*1.02,0,7);g2.stroke()}g2.globalAlpha=1;
 g2.save();g2.translate(x0,y0);if(m==3)g2.scale(1.25,.88);g2.beginPath();g2.arc(0,0,R,0,7);g2.clip();
 g2.fillStyle=m==2?'#07060a':hsl(hu(0),70,m==1?45:62);g2.fillRect(-R*1.3,-R,R*2.6,R*2);
 for(let i=1;i<5;i++){const a=ph*(i%2?1:-.7)+i*1.7,d=R*(.35+.15*Math.sin(ph*.6+i));
  blob(Math.cos(a)*d,Math.sin(a)*d,R*(.75+.1*i),hsl(hu(i),85,m==2?62:58),m==2?.75:.85)}
 if(m==0){g2.strokeStyle='rgba(20,14,10,.75)';g2.lineWidth=R*.05;g2.beginPath();g2.arc(R*.2*Math.cos(ph),-R*.15,R*.28,0,7);g2.stroke();
  g2.fillStyle='rgba(20,14,10,.6)';for(let i=0;i<14;i++){const a=i*2.4+ph*.3,d=R*(.3+.5*((i*.37)%1));g2.beginPath();g2.arc(Math.cos(a)*d,Math.sin(a)*d,R*.03,0,7);g2.fill()}}
 if(m==1){g2.strokeStyle='rgba(255,255,255,.28)';g2.lineWidth=R*.025;for(let k=1;k<6;k++){g2.beginPath();g2.arc(0,0,R*k/5.5,0,7);g2.stroke()}blob(0,0,R*.4,'rgba(20,10,30,.9)',.8)}
 if(m==2){g2.strokeStyle=hsl(hu(1),100,80);g2.lineWidth=R*.07;g2.shadowColor=g2.strokeStyle;g2.shadowBlur=R*.3;g2.beginPath();g2.arc(0,0,R*.96,0,7);g2.stroke();g2.shadowBlur=0}
 if(m==3)blob(-R*.25,R*.2,R*.45,'rgba(25,15,20,.85)',.7);
 if(m==4){const g=g2.createRadialGradient(0,0,R*.55,0,0,R);g.addColorStop(0,'rgba(0,0,0,0)');g.addColorStop(1,hsl(hu(0),70,22));g2.fillStyle=g;g2.fillRect(-R,-R,2*R,2*R);
  g2.fillStyle=hsl(hu(3),70,25);g2.beginPath();g2.arc(R*.05,-R*.05,R*.07,0,7);g2.fill()}
 blob(-R*.35,-R*.4,R*.55,'rgba(255,255,255,.55)',.6);g2.restore();
 cv.style.filter='blur('+(.5+f*6).toFixed(1)+'px) saturate(1.1)'}
requestAnimationFrame(frame);
poll();setInterval(poll,1000);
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
       'Frost': [('Glass', 0.15, 0.75), ('Grain', 0.3, 0.7)],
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

# ---- cloud kiosk: the Vercel-hosted page stores visitor changes; poll them and apply through kiosk_cb
CLOUD_EXEC = r'''import time
def onFrameStart(frame):
    m = parent()
    url = m.par.Cloudurl.eval().strip().rstrip('/')
    wait = 5 if m.fetch('cloud_busy', False) else 1.0
    if not url or time.time() - m.fetch('cloud_sent', 0) < wait:
        return
    q = ''
    ca = op('/template/custom_content/ca')
    try:
        q += '&pal=' + ','.join('%.3f' % c.eval() for c in ca.op('palette').chans())
    except Exception:
        pass
    try:
        q += '&lvl=%.3f' % ca.op('level1')[0].eval()
    except Exception:
        pass
    m.store('cloud_busy', True)
    m.store('cloud_sent', time.time())
    op('cloud_web').request(url + '/api/k?a=poll' + q, 'GET')
    return
'''
CLOUD_CB = r'''import json
def onResponse(webClientDAT, statusCode, headerDict, data, id):
    m = parent()
    m.store('cloud_busy', False)
    try:
        j = json.loads(data.decode() if isinstance(data, (bytes, bytearray)) else data)
        seq = int(j['seq'])
    except Exception:
        return
    prev = m.fetch('cloud_seq', 0) or 0
    if seq < prev:
        prev = 0  # relay restarted
    m.store('cloud_seq', seq)
    if seq == prev:
        return
    # apply only fields a visitor (or the idle reset) wrote since the last poll
    k = op('kiosk_cb').module
    for n, s in (j.get('fseq') or {}).items():
        if s > prev and n in j:
            k._vset(n, j[n])
    return
def onConnect(webClientDAT, id):
    return
def onDisconnect(webClientDAT, id):
    return
'''
ccb = place(m.create(td.textDAT, 'cloud_cb'), 6, -2); ccb.text = CLOUD_CB
wc = place(m.create(td.webclientDAT, 'cloud_web'), 6, -1)
P(wc, 'callbacks', ccb.path)
cex = place(m.create(td.executeDAT, 'cloud_exec'), 6, -3); cex.text = CLOUD_EXEC
P(cex, 'framestart', True)
print('[kiosk] cloud page %s (polled by cloud_exec)' % (m.par.Cloudurl.eval() or 'off'))

