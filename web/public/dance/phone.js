// Idea 2 phone page (/join): tap to join, the server hands out a figure, then the phone is a remote.
import { connect } from '../net.js';
import { drawFigure } from './render.js';

document.title = 'Join the loop';
const store = {
  get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
let token = store.get('dance.token');
if (!token) {
  token = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now()).replace(/[^\w-]/g, '');
  store.set('dance.token', token);
}
let joined = !!store.get('dance.joined');
let me = null;
const WAITING = { color: 8, build: 2, move: 0, fill: 0, head: 1 };

document.body.innerHTML = `
<div class="phone">
  <canvas id="preview"></canvas>
  <div id="start">
    <h1>Human in the loop</h1>
    <p class="lede">Tap to drop a dancer onto the wall. It will drift, find others and close loops of 3 or 4.</p>
    <button id="go" class="primary">Join the loop</button>
  </div>
  <div id="remote" hidden>
    <p class="lede">This is you. Find yourself on the wall.</p>
    <h1 id="state">&nbsp;</h1>
    <p id="sub">&nbsp;</p>
    <div id="match" hidden><canvas id="matchPic"></canvas><p id="matchText"></p></div>
    <div class="acts">
      <button data-act="reach" class="primary">Reach out<small>leave and find someone new</small></button>
      <button data-act="hold">Hold on<small>stay in this loop</small></button>
      <button data-act="wave">Wave<small>send a heart</small></button>
    </div>
    <p id="met"></p>
    <div class="small"><button id="leave">Say goodbye</button></div>
  </div>
  <p id="net" class="net"></p>
</div>`;

const $ = (id) => document.getElementById(id);
const preview = $('preview');
const pctx = preview.getContext('2d');

function show(on) {
  $('start').hidden = on;
  $('remote').hidden = !on;
}
show(joined);

const link = connect(() => ({ role: 'phone' }), (m) => {
  if (m.type === 'init') {
    if (joined) send(false);
  } else if (m.type === 'me') {
    if (m.state === 'gone') {
      joined = false;
      store.set('dance.joined', false);
      me = null;
      show(false);
      return;
    }
    me = m;
    renderMe();
  } else if (m.type === 'full') {
    joined = false;
    store.set('dance.joined', false);
    show(false);
    $('net').textContent = 'The dance floor is full right now. Try again in a minute.';
  }
}, '/dance');

function send(fresh) {
  setTimeout(() => link.send({ type: 'join', token, fresh }), 50);
}

$('go').onclick = () => {
  joined = true;
  store.set('dance.joined', true);
  send(true);
  show(true);
  $('state').textContent = 'Falling in…';
};
for (const b of document.querySelectorAll('[data-act]')) {
  b.onclick = () => {
    link.send({ type: 'act', what: b.dataset.act });
    if (navigator.vibrate) navigator.vibrate(30);
  };
}
$('leave').onclick = () => {
  link.send({ type: 'act', what: 'leave' });
  joined = false;
  store.set('dance.joined', false);
  me = null;
  show(false);
};

function renderMe() {
  if (!me) return;
  const n = me.mates.length;
  const S = {
    circle: n >= 2 ? ['In a loop', `with ${n} others`] : ['Holding hands', 'waiting for one more to close the loop'],
    drifting: ['Drifting', 'looking for people to loop with'],
    spotlight: ['Someone is looking for you', 'you have been pulled toward a stranger'],
    leaving: ['Saying goodbye', 'your threads stay on the wall'],
  }[me.state] || ['', ''];
  if (me.holding && me.state === 'circle') S[1] += ' · holding on';
  $('state').textContent = S[0];
  $('sub').textContent = S[1];
  $('met').textContent = me.met ? `You've met ${me.met} ${me.met === 1 ? 'person' : 'people'} tonight` : '';
  const m = me.match;
  $('match').hidden = !m;
  if (m) {
    const c = $('matchPic');
    c.width = c.height = 120;
    const x = c.getContext('2d');
    x.fillStyle = '#f3ead7';
    x.fillRect(0, 0, 120, 120);
    drawFigure(x, m.spec, 60, 62, 24, performance.now() / 1000);
    $('matchText').textContent = m.found
      ? `You found them!${m.ghost ? '' : ' Say hi in real life.'}`
      : m.ghost ? "You're being pulled toward a ghost dancer." : "You've been matched with this person. Find them in the room.";
  }
}

function loop(t) {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  const w = preview.clientWidth * dpr;
  const h = preview.clientHeight * dpr;
  if (preview.width !== w || preview.height !== h) (preview.width = w), (preview.height = h);
  pctx.fillStyle = '#f3ead7';
  pctx.fillRect(0, 0, w, h);
  drawFigure(pctx, me?.spec || WAITING, w / 2, h * 0.55, Math.min(w, h) * 0.16, t / 1000);
  $('net').textContent = link.online ? ($('net').textContent.includes('full') ? $('net').textContent : '') : 'Reconnecting…';
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
