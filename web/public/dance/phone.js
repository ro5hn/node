// Idea 2 phone page (/join): build an avatar, drop it in, then use the phone as a remote.
import { connect } from '../net.js';
import { SHAPES, COLORS, FACES, ACCS, NAME_MAX, cleanAvatar, randomAvatar, drawAvatar } from './avatar.js';

document.title = 'Join the dance';
const store = {
  get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
let token = store.get('dance.token');
if (!token) {
  token = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now()).replace(/[^\w-]/g, '');
  store.set('dance.token', token);
}
let spec = cleanAvatar(store.get('dance.avatar') || randomAvatar());
let joined = !!store.get('dance.joined');
let me = null;
let editing = false;

document.body.innerHTML = `
<div class="phone">
  <canvas id="preview"></canvas>
  <div id="build">
    <h1>Make yourself</h1>
    <div class="opts" id="shape"></div>
    <div class="opts colors" id="color"></div>
    <div class="opts" id="face"></div>
    <div class="opts" id="acc"></div>
    <input id="name" maxlength="${NAME_MAX}" placeholder="Name (optional)" autocomplete="off">
    <label class="pers">How do you move through people?
      <input id="pers" type="range" min="0" max="1" step="0.01">
      <span><i>Loyal</i><i>Social butterfly</i></span></label>
    <button id="go" class="primary">Drop me in</button>
  </div>
  <div id="remote" hidden>
    <h1 id="state">&nbsp;</h1>
    <p id="sub">&nbsp;</p>
    <div id="match" hidden><canvas id="matchPic"></canvas><p id="matchText"></p></div>
    <div class="acts">
      <button data-act="reach" class="primary">Reach out<small>leave and find someone new</small></button>
      <button data-act="hold">Hold on<small>stay in this circle</small></button>
      <button data-act="wave">Wave<small>send a heart</small></button>
    </div>
    <p id="met"></p>
    <div class="small"><button id="edit">Change my look</button><button id="leave">Say goodbye</button></div>
  </div>
  <p id="net" class="net"></p>
</div>`;

const $ = (id) => document.getElementById(id);
const preview = $('preview');
const pctx = preview.getContext('2d');

function icon(draw) {
  const c = document.createElement('canvas');
  c.width = c.height = 96;
  draw(c.getContext('2d'));
  return c;
}
function chips(box, values, field, iconFor) {
  for (const v of values) {
    const b = document.createElement('button');
    b.className = 'chip';
    b.dataset.v = v;
    b.setAttribute('aria-label', String(v));
    b.appendChild(iconFor(v));
    b.onclick = () => {
      spec[field] = v;
      refresh();
    };
    box.appendChild(b);
  }
}
const base = () => ({ ...spec });
chips($('shape'), SHAPES, 'shape', (v) => icon((c) => drawAvatar(c, { ...base(), shape: v, acc: 'none' }, 48, 52, 26)));
chips($('color'), COLORS.map((_, i) => i), 'color', (i) => icon((c) => {
  c.fillStyle = COLORS[i];
  c.beginPath();
  c.arc(48, 48, 34, 0, Math.PI * 2);
  c.fill();
}));
chips($('face'), FACES, 'face', (v) => icon((c) => drawAvatar(c, { ...base(), shape: 'circle', face: v, acc: 'none' }, 48, 50, 30)));
chips($('acc'), ACCS, 'acc', (v) => icon((c) => {
  if (v === 'none') {
    c.strokeStyle = '#888';
    c.lineWidth = 5;
    c.beginPath();
    c.arc(48, 48, 26, 0, Math.PI * 2);
    c.moveTo(30, 66);
    c.lineTo(66, 30);
    c.stroke();
  } else drawAvatar(c, { ...base(), shape: 'circle', acc: v, face: 'happy' }, 48, 64, 20);
}));
$('name').value = spec.name;
$('name').oninput = () => (spec.name = $('name').value.slice(0, NAME_MAX));
$('pers').value = spec.personality;
$('pers').oninput = () => (spec.personality = Number($('pers').value));

function refresh() {
  for (const [field, box] of [['shape', 'shape'], ['color', 'color'], ['face', 'face'], ['acc', 'acc']]) {
    for (const b of $(box).children) b.classList.toggle('on', String(spec[field]) === b.dataset.v);
  }
  // redraw shape and face icons in the chosen colour
  const redraw = (box, fn) => [...$(box).children].forEach((b) => {
    const c = b.firstChild.getContext('2d');
    c.clearRect(0, 0, 96, 96);
    fn(c, b.dataset.v);
  });
  redraw('shape', (c, v) => drawAvatar(c, { ...spec, shape: v, acc: 'none', face: 'happy' }, 48, 52, 26));
  redraw('face', (c, v) => drawAvatar(c, { ...spec, shape: 'circle', face: v, acc: 'none' }, 48, 50, 30));
}
refresh();

function showBuild(on) {
  $('build').hidden = !on;
  $('remote').hidden = on;
  $('go').textContent = joined ? 'Save' : 'Drop me in';
}
showBuild(!joined);

const link = connect(() => ({ role: 'phone' }), (m) => {
  if (m.type === 'init') joinNow(false);
  else if (m.type === 'me') {
    if (m.state === 'gone') {
      joined = false;
      store.set('dance.joined', false);
      me = null;
      showBuild(true);
      return;
    }
    me = m;
    renderMe();
  } else if (m.type === 'full') $('net').textContent = 'The dance floor is full right now. Try again in a minute.';
}, '/dance');

// on every (re)connect: resume our avatar if we had one
function joinNow(withAvatar) {
  if (!joined && !withAvatar) return;
  setTimeout(() => link.send({ type: 'join', token, avatar: withAvatar ? cleanAvatar(spec) : undefined }), 50);
}

$('go').onclick = () => {
  spec = cleanAvatar(spec);
  store.set('dance.avatar', spec);
  joined = true;
  store.set('dance.joined', true);
  editing = false;
  joinNow(true);
  showBuild(false);
  $('state').textContent = 'Falling in…';
};
for (const b of document.querySelectorAll('[data-act]')) {
  b.onclick = () => {
    link.send({ type: 'act', what: b.dataset.act });
    if (navigator.vibrate) navigator.vibrate(30);
  };
}
$('edit').onclick = () => {
  editing = true;
  showBuild(true);
};
$('leave').onclick = () => {
  link.send({ type: 'act', what: 'leave' });
  joined = false;
  store.set('dance.joined', false);
  me = null;
  showBuild(true);
};

function list(names) {
  const named = names.filter(Boolean);
  const others = names.length - named.length;
  const parts = named.slice(0, 3);
  const rest = others + Math.max(0, named.length - 3);
  if (rest) parts.push(`${rest} other${rest > 1 ? 's' : ''}`);
  return parts.length > 1 ? `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}` : parts[0];
}

function renderMe() {
  if (!me || editing) return;
  const S = {
    circle: ['Dancing', `with ${list(me.mates)}`],
    drifting: ['Drifting', 'looking for someone to connect with'],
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
    x.clearRect(0, 0, 120, 120);
    drawAvatar(x, m.spec, 60, 66, 32);
    const who = m.ghost ? 'a ghost dancer' : m.spec.name || 'this person';
    $('matchText').textContent = m.found
      ? `You found ${who}!${m.ghost ? '' : ' Say hi in real life.'}`
      : m.ghost ? `You're being pulled toward ${who}.` : `You've been matched with ${who}. Find them in the room.`;
  }
}

function loop(t) {
  const dpr = Math.min(devicePixelRatio || 1, 2);
  const w = preview.clientWidth * dpr;
  const h = preview.clientHeight * dpr;
  if (preview.width !== w || preview.height !== h) (preview.width = w), (preview.height = h);
  pctx.clearRect(0, 0, w, h);
  drawAvatar(pctx, spec, w / 2, h * 0.58, Math.min(w, h) * 0.24, { t: t / 1000, beat: 0.8 });
  $('net').textContent = link.online ? ($('net').textContent.includes('full') ? $('net').textContent : '') : 'Reconnecting…';
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
