// God-mode panel for the central touchscreen: live view of the whole world (drag to seed life)
// plus sliders for every parameter. Everything is sent to all surfaces through the server.
import { PARAMS } from './params.js';
import { runWorld, fitCanvas } from './world.js';

document.body.innerHTML = `
<div class="control">
  <header><h1>Bio game of NODE &middot; God mode</h1><div class="status" id="status">connecting&hellip;</div></header>
  <div class="stage"><canvas id="view"></canvas><div class="hint">Drag to seed life &middot; left half orange, right half blue</div></div>
  <div class="buttons"><button id="reset">Reset world</button><button id="defaults">Default settings</button></div>
  <div class="sliders" id="sliders"></div>
</div>`;

const canvas = document.getElementById('view');
fitCanvas(canvas);
const inputs = {};
let pending = {};

const world = runWorld(canvas, {
  role: 'control',
  simW: 1024,
  hello: () => ({ role: 'control' }),
  onMessage: (m) => {
    if (m.type === 'params') for (const k of Object.keys(m.params)) show(k);
    if (m.type === 'status') renderStatus(m);
  },
});
const P = world.P;

function fmt(p, v) {
  if (p.choices) return p.choices[Math.round(v)] || '';
  return p.toggle ? (v > 0.5 ? 'on' : 'off') : p.max <= 0.1 ? v.toFixed(4) : v.toFixed(2);
}

function show(key) {
  const el = inputs[key];
  if (!el) return;
  const p = PARAMS.find((x) => x.key === key);
  if (p.toggle) el.input.checked = P[key] > 0.5;
  else el.input.value = P[key];
  el.out.textContent = fmt(p, P[key]);
}

function set(key, v) {
  P[key] = v;
  pending[key] = v;
  show(key);
}

const box = document.getElementById('sliders');
for (const group of ['god', 'inputs']) {
  const h = document.createElement('h2');
  h.textContent = group === 'god' ? 'Climate' : 'Inputs and sound';
  box.appendChild(h);
  for (const p of PARAMS.filter((x) => x.group === group)) {
    const row = document.createElement('div');
    row.className = 'row';
    const id = `p_${p.key}`;
    row.innerHTML = `<label for="${id}">${p.label}</label><output></output>`;
    const input = document.createElement('input');
    input.id = id;
    if (p.toggle) {
      input.type = 'checkbox';
      input.addEventListener('change', () => set(p.key, input.checked ? 1 : 0));
      row.insertBefore(input, row.querySelector('output'));
    } else {
      Object.assign(input, { type: 'range', min: p.min, max: p.max, step: p.choices ? 1 : (p.max - p.min) / 500 });
      input.addEventListener('input', () => set(p.key, Number(input.value)));
      row.appendChild(input);
    }
    box.appendChild(row);
    inputs[p.key] = { input, out: row.querySelector('output') };
    show(p.key);
  }
}

document.getElementById('reset').onclick = () => {
  world.sim.reset();
  world.link.send({ type: 'reset' });
};
document.getElementById('defaults').onclick = () => {
  for (const p of PARAMS) set(p.key, p.def);
};

function renderStatus(m) {
  const c = m.clients || {};
  const dot = (on) => `<b class="${on ? 'on' : 'off'}">&#9679;</b>`;
  document.getElementById('status').innerHTML = [
    `${dot(c.wall)} wall`, `${dot(c.pool1)} pool 1`, `${dot(c.pool2)} pool 2`,
    `${dot(m.inputLive?.[1])} iPad 1`, `${dot(m.inputLive?.[2])} iPad 2`,
  ].join(' &nbsp; ');
}

// drag on the world view = touch the petri dishes
let lastTouch = 0;
function touch(e) {
  const now = performance.now();
  if (now - lastTouch < 40) return;
  lastTouch = now;
  const r = canvas.getBoundingClientRect();
  const x = (e.clientX - r.left) / r.width;
  const y = 1 - (e.clientY - r.top) / r.height;
  if (x < 0 || x > 1 || y < 0 || y > 1) return;
  const s = x < 0.5 ? 0 : 1;
  world.sim.touch(x, y, s);
  world.link.send({ type: 'touch', x, y, s });
}
canvas.addEventListener('pointerdown', (e) => { canvas.setPointerCapture(e.pointerId); lastTouch = 0; touch(e); });
canvas.addEventListener('pointermove', (e) => { if (e.buttons) touch(e); });

world.onFrame = () => {
  fitCanvas(canvas);
  world.sim.render('atlas', P, false);
  if (Object.keys(pending).length) {
    world.link.send({ type: 'set', params: pending });
    pending = {};
  }
  if (!world.link.online) document.getElementById('status').textContent = 'server offline: changes stay on this screen';
  else if (world.link.denied) document.getElementById('status').textContent = 'wrong or missing ?key= : changes stay on this screen';
};
