// Idea 2 console for the central touchscreen: live view, settings, events, moderation.
import { connect } from '../net.js';
import { PARAMS, defaults } from './params.js';
import { createScene, fit, VIEWS } from './render.js';

const key = new URLSearchParams(location.search).get('key');
const keyQ = key ? `&key=${encodeURIComponent(key)}` : '';
document.title = 'Human beings · Console';
document.body.innerHTML = `
<div class="control dance-console">
  <header><h1>Human beings &middot; Console</h1><div class="status" id="status">connecting&hellip;</div>
    <a class="switch" href="/?surface=control${keyQ}">Switch to idea 1 (Bio)</a></header>
  <div class="stage"><canvas id="view"></canvas><div class="hint">Tap a person to moderate</div></div>
  <div class="events">
    <button data-ev="spotlight" class="big">Spotlight<small>pull two strangers together</small></button>
    <button data-ev="gather" class="big">Gather<small>everyone in one circle</small></button>
    <button data-ev="scatter" class="big">Scatter<small>everyone drifts apart</small></button>
    <button data-ev="clearThreads" class="big">Clear threads<small>forget who met</small></button>
  </div>
  <div class="mod" id="mod" hidden><span id="modName"></span>
    <button id="hide">Hide name</button><button id="remove">Remove</button><button id="unsel">Close</button></div>
  <div class="sliders" id="sliders"><h2>Settings</h2></div>
  <div class="buttons"><button id="defaults">Default settings</button><span class="join">Phones join at <b id="joinUrl"></b></span></div>
</div>`;
document.getElementById('joinUrl').textContent = `${location.host}/join`;

const canvas = document.getElementById('view');
const ctx = canvas.getContext('2d');
const scene = createScene();
const P = scene.P;
const inputs = {};
let pending = {};
let selected = 0;

const link = connect(() => ({ role: 'control' }), (m) => {
  scene.handle(m);
  if (m.type === 'init' || m.type === 'params') for (const k of Object.keys(P)) show(k);
  if (m.type === 'status') renderStatus(m);
}, '/dance');

function fmt(p, v) {
  return p.toggle ? (v > 0.5 ? 'on' : 'off') : p.int ? String(v) : v.toFixed(2);
}
function show(k) {
  const el = inputs[k];
  if (!el) return;
  const p = PARAMS.find((x) => x.key === k);
  if (p.choices) {
    [...el.seg.children].forEach((b, i) => b.classList.toggle('on', i === P[k]));
    el.out.textContent = p.choices[P[k]];
    return;
  }
  if (p.toggle) el.input.checked = P[k] > 0.5;
  else el.input.value = P[k];
  el.out.textContent = fmt(p, P[k]);
}
function set(k, v) {
  P[k] = v;
  pending[k] = v;
  show(k);
}

const box = document.getElementById('sliders');
for (const p of PARAMS) {
  const row = document.createElement('div');
  row.className = 'row';
  const id = `p_${p.key}`;
  row.innerHTML = `<label for="${id}">${p.label}</label><output></output>`;
  if (p.choices) {
    row.className = 'row choices';
    const seg = document.createElement('div');
    seg.className = 'seg';
    p.choices.forEach((name, i) => {
      const b = document.createElement('button');
      b.textContent = name;
      b.onclick = () => set(p.key, i);
      seg.appendChild(b);
    });
    row.appendChild(seg);
    box.appendChild(row);
    inputs[p.key] = { seg, out: row.querySelector('output') };
    show(p.key);
    continue;
  }
  const input = document.createElement('input');
  input.id = id;
  if (p.toggle) {
    input.type = 'checkbox';
    input.addEventListener('change', () => set(p.key, input.checked ? 1 : 0));
    row.insertBefore(input, row.querySelector('output'));
  } else {
    Object.assign(input, { type: 'range', min: p.min, max: p.max, step: p.int ? 1 : (p.max - p.min) / 200 });
    input.addEventListener('input', () => set(p.key, Number(input.value)));
    row.appendChild(input);
  }
  box.appendChild(row);
  inputs[p.key] = { input, out: row.querySelector('output') };
  show(p.key);
}
document.getElementById('defaults').onclick = () => {
  for (const [k, v] of Object.entries(defaults())) set(k, v);
};
for (const b of document.querySelectorAll('[data-ev]')) b.onclick = () => link.send({ type: 'event', name: b.dataset.ev });

const mod = document.getElementById('mod');
function select(id) {
  selected = id;
  const a = scene.avatars.get(id);
  mod.hidden = !a;
  if (!a) return;
  document.getElementById('modName').textContent = a.ghost ? 'Ghost dancer' : a.spec.name ? `"${a.spec.name}"` : 'Visitor (no name)';
}
document.getElementById('hide').onclick = () => link.send({ type: 'mod', id: selected, action: 'hideName' });
document.getElementById('remove').onclick = () => {
  link.send({ type: 'mod', id: selected, action: 'remove' });
  select(0);
};
document.getElementById('unsel').onclick = () => select(0);
canvas.addEventListener('pointerdown', (e) => {
  const r = canvas.getBoundingClientRect();
  const [x0, y0, x1, y1] = VIEWS.atlas;
  const x = x0 + ((e.clientX - r.left) / r.width) * (x1 - x0);
  const y = y1 - ((e.clientY - r.top) / r.height) * (y1 - y0);
  select(scene.pick(x, y));
});

function renderStatus(m) {
  const c = m.clients || {};
  const dot = (on) => `<b class="${on ? 'on' : 'off'}">&#9679;</b>`;
  document.getElementById('status').innerHTML = [
    `${dot(c.wall)} wall`, `${dot(c.pool1)} pool 1`, `${dot(c.pool2)} pool 2`,
    `${m.humans} visitors`, `${m.ghosts} ghosts`, `${m.circles} circles`, `${m.threads} threads`,
  ].join(' &nbsp; ');
}

function loop() {
  const [w, h] = fit(canvas);
  scene.draw(ctx, 'atlas', w, h, { selected });
  if (selected && !scene.avatars.has(selected)) select(0);
  if (Object.keys(pending).length) {
    link.send({ type: 'set', params: pending });
    pending = {};
  }
  if (!link.online) document.getElementById('status').textContent = 'server offline';
  else if (link.denied) document.getElementById('status').textContent = 'wrong or missing ?key= : console is view only';
  requestAnimationFrame(loop);
}
loop();
