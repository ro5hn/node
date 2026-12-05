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
<link rel="preconnect" href="https://fonts.gstatic.com"><link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,500;1,300&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent}
:root{--serif:"Cormorant Garamond","Cormorant","Didot","Bodoni 72","Baskerville","Iowan Old Style",Georgia,serif;
 --glass:rgba(255,255,255,.10);--edge:rgba(255,255,255,.28);--hi:rgba(255,255,255,.55)}
html,body{margin:0;height:100%;background:#120f14;color:#f6f3ef;font:300 18px var(--serif);touch-action:none;overflow:hidden}
#bg{position:fixed;inset:-15%;filter:blur(90px) saturate(1.15);opacity:.85;transition:background 2.5s;
 background:radial-gradient(circle at 30% 40%,#c8693a 0,transparent 50%),radial-gradient(circle at 75% 60%,#5a6fb0 0,transparent 50%)}
#grain{position:fixed;inset:0;opacity:.16;mix-blend-mode:overlay;pointer-events:none;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='180' height='180' filter='url(%23n)'/%3E%3C/svg%3E")}
.wrap{position:relative;display:grid;grid-template-columns:minmax(260px,30%) 1fr minmax(240px,27%);grid-template-rows:auto 1fr auto;
 grid-template-areas:'hd hd hd' 'dial fad prev' 'ft ft ft';gap:24px;height:100%;padding:28px 34px}
.dialbox{grid-area:dial}.faders{grid-area:fad}.prevbox{grid-area:prev}
.card{position:relative;background:linear-gradient(160deg,rgba(255,255,255,.16),rgba(255,255,255,.05) 60%,rgba(255,255,255,.09));
 border:1px solid var(--edge);border-radius:34px;backdrop-filter:blur(28px) saturate(1.3);-webkit-backdrop-filter:blur(28px) saturate(1.3);
 box-shadow:inset 0 1px 0 var(--hi),inset 0 -1px 0 rgba(0,0,0,.18),inset 0 0 40px rgba(255,255,255,.05),0 24px 60px rgba(0,0,0,.28)}
header{grid-area:hd;display:flex;align-items:center;justify-content:space-between;gap:20px}
h1{margin:0;font-size:52px;font-weight:300;letter-spacing:.005em;line-height:1}
h1 small{display:block;font-size:14px;color:rgba(255,255,255,.7);font-weight:400;letter-spacing:.32em;text-transform:uppercase;margin-bottom:10px}
.live{display:flex;align-items:center;gap:18px;padding:14px 22px;border-radius:40px}
.chips{display:flex;gap:10px}.chip{width:30px;height:30px;border-radius:50%;border:1px solid rgba(255,255,255,.5);
 box-shadow:inset 0 2px 4px rgba(255,255,255,.6),inset 0 -3px 6px rgba(0,0,0,.25),0 0 18px currentColor;transition:background 1s,color 1s}
.meter{width:120px;height:12px;border-radius:6px;background:rgba(255,255,255,.12);box-shadow:inset 0 1px 3px rgba(0,0,0,.3);overflow:hidden}
.meter i{display:block;height:100%;width:0;border-radius:6px;background:linear-gradient(90deg,rgba(255,255,255,.5),#fff);transition:width .15s}
.live span{font-size:14px;color:rgba(255,255,255,.75);letter-spacing:.24em;text-transform:uppercase}
.dialbox{display:flex;flex-direction:column;align-items:center;justify-content:center;padding:20px;min-height:0}
.prevbox{display:flex;flex-direction:column;align-items:center;padding:20px;min-height:0}
#cell{flex:1;width:100%;min-height:0;transition:filter .3s}
.pcap{font-size:17px;font-style:italic;color:rgba(255,255,255,.75)}
.dialbox h2,.faders h2,.prevbox h2{margin:0 0 8px;font-size:14px;letter-spacing:.32em;text-transform:uppercase;color:rgba(255,255,255,.72);font-weight:400}
svg#dial{width:100%;max-width:420px;flex:1;min-height:0;overflow:visible}
.seg{cursor:pointer}.seg path{fill:rgba(255,255,255,.07);stroke:rgba(255,255,255,.32);stroke-width:1;transition:fill .4s}
.seg.on path{fill:rgba(255,255,255,.62);stroke:rgba(255,255,255,.9);filter:url(#soft)}
.seg text{fill:#f6f3ef;font:italic 300 19px var(--serif);text-anchor:middle;dominant-baseline:middle;pointer-events:none}
.seg.on text{fill:#1a1418;font-style:normal;font-weight:500}
#name{font-size:46px;font-weight:300;font-style:italic;margin-top:6px}
.faders{display:flex;flex-direction:column;padding:20px 24px;min-height:0}
.row{flex:1;display:flex;gap:14px;min-height:0}
.fader{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;gap:12px}
.fader b{font-size:26px;font-weight:300}.fader em{font-size:14px;color:rgba(255,255,255,.72);text-align:center;min-height:36px}
.track{position:relative;flex:1;width:min(84px,100%);border-radius:48px;background:rgba(255,255,255,.07);overflow:hidden;
 border:1px solid rgba(255,255,255,.3);box-shadow:inset 0 2px 10px rgba(0,0,0,.25),inset 0 -1px 0 rgba(255,255,255,.25)}
.fill{position:absolute;left:5px;right:5px;bottom:5px;border-radius:44px;background:linear-gradient(0deg,var(--a),var(--b));opacity:.75;
 box-shadow:inset 0 2px 0 rgba(255,255,255,.55),inset 0 0 18px rgba(255,255,255,.25)}
.knob{position:absolute;left:12px;right:12px;height:18px;border-radius:9px;background:linear-gradient(180deg,#fff,rgba(255,255,255,.75));
 box-shadow:0 2px 10px rgba(0,0,0,.25),0 0 22px rgba(255,255,255,.6)}
footer{grid-area:ft;text-align:center;font-size:21px;color:rgba(255,255,255,.82);font-style:italic}
footer b{color:#fff;font-weight:500;font-style:normal}
@media (orientation:portrait){.wrap{grid-template-columns:1fr 1fr;grid-template-rows:auto 34% 1fr auto;grid-template-areas:'hd hd' 'dial prev' 'fad fad' 'ft ft'}h1{font-size:38px}.live{gap:10px;padding:12px 16px}}
</style></head><body>
<div id="bg"></div><div id="grain"></div>
<div class="wrap">
 <header><h1><small>Bio game of NODE</small>Shape the colony</h1>
  <div class="live card"><span>Camera colours</span><div class="chips" id="chips"></div><span>Voice</span><div class="meter"><i id="lv"></i></div></div></header>
 <div class="dialbox card"><h2>Species</h2><svg id="dial" viewBox="-160 -160 320 320"></svg><div id="name"></div></div>
 <div class="faders card"><h2>Environment</h2><div class="row" id="faders"></div></div>
 <div class="prevbox card"><h2>Your cell</h2><canvas id="cell"></canvas><div class="pcap">live preview</div></div>
 <footer><b>Talk, sing or clap</b> near the camera to grow new cells. Their colours come from what it sees.</footer>
</div>
<script>
const F=[['Energy','How fast they drift','#7d9bff','#a9f0e0'],['Bloom','How big they grow','#ff9a6b','#ffe3a6'],
 ['Frost','How thick the glass is','#b9c4ff','#ffffff'],['Voice','How much your voice spawns','#ff8fae','#ffd0a6']];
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
 const d=$('#dial');d.innerHTML='<defs><linearGradient id="gon" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3be0c0"/><stop offset="1" stop-color="#4b7bff"/></linearGradient><radialGradient id="core" cx=".35" cy=".3"><stop offset="0" stop-color="rgba(255,255,255,.45)"/><stop offset="1" stop-color="rgba(255,255,255,.06)"/></radialGradient></defs><filter id="soft"><feGaussianBlur stdDeviation=".6"/></filter><circle r="70" fill="url(#core)" stroke="rgba(255,255,255,.35)"/><circle id="dot" r="11" fill="#fff" style="filter:drop-shadow(0 0 8px #fff)"/>';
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
 if(P.length)$('#bg').style.background=P.map((h,i)=>'radial-gradient(circle at '+[25,75,50,12,88][i]+'% '+[35,40,85,80,78][i]+'%, '+hsl(h,65,52)+' 0, transparent 52%)').join(',')+',#1a1418';
 $('#lv').style.width=Math.min(100,(S.level||0)*120)+'%'}
async function poll(){try{const j=await (await fetch('/vstate')).json();const first=!S;
  if(S){for(const k in j)if(pend[k]===undefined&&drag!==k&&!(k=='Model'&&Date.now()-last<1500))S[k]=j[k]}else S=j;
  if(first)build();draw()}catch(e){}}

// live preview cell: palette colours, sliders drive swirl (Energy), size (Bloom), blur (Frost), pulse (Voice)
const cv=$('#cell'),g2=cv.getContext('2d');let ph=0,lt=performance.now(),pulse=0;
function fit(){const r=devicePixelRatio||1;cv.width=cv.clientWidth*r;cv.height=cv.clientHeight*r}addEventListener('resize',fit);fit();
function hu(i){const P=S&&S.palette&&S.palette.length?S.palette:[.07,.6,.9,.15,.5];return P[i%P.length]}
function blob(x,y,r,c,a){const g=g2.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,c);g.addColorStop(1,'rgba(0,0,0,0)');g2.globalAlpha=a;g2.fillStyle=g;g2.fillRect(x-r,y-r,2*r,2*r);g2.globalAlpha=1}
function frame(t){const dt=Math.min(.1,(t-lt)/1000);lt=t;requestAnimationFrame(frame);if(!S||!cv.width)return;
 const W=cv.width,H=cv.height,x0=W/2,y0=H/2,e=S.Energy,b=S.Bloom,f=S.Frost,v=S.Voice,m=S.Model.v;
 pulse+=((S.level||0)*v*2.5-pulse)*Math.min(1,dt*6);ph+=dt*(.1+1.4*e);
 const R=Math.min(W,H)*(.27+.15*b)*(1+.12*Math.min(1,pulse));
 g2.setTransform(1,0,0,1,0,0);g2.clearRect(0,0,W,H);g2.globalCompositeOperation='source-over';
 // chromatic halo
 g2.lineWidth=R*.1;for(const [k,i] of [[-1,2],[1,4],[0,1]]){g2.strokeStyle=hsl(hu(i),95,70);g2.globalAlpha=.45;g2.beginPath();
  g2.arc(x0+k*R*.05,y0-k*R*.03,R*1.03,0,7);g2.stroke()}g2.globalAlpha=1;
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
 // glossy highlight
 blob(-R*.35,-R*.4,R*.55,'rgba(255,255,255,.55)',.6);g2.restore();
 cv.style.filter='blur('+(.5+f*6).toFixed(1)+'px) saturate(1.2)'}
requestAnimationFrame(frame);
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
