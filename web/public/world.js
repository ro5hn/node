// Runs one copy of the world: params + inputs + touches from the server, autofeed when idle.
import { defaults } from './params.js';
import { Sim } from './sim.js';
import { connect, decodeThumb } from './net.js';

const INPUT_TIMEOUT = 3000;   // camera counts as live this long after the last frame
const AUTOFEED_AFTER = 8000;  // fake audio bursts after this long without input

function hash(n) {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

export function runWorld(canvas, { role, hello, onMessage = () => {}, simW }) {
  const P = defaults();
  const sim = new Sim(canvas, { simW });
  const lastInput = [0, 0];
  const rawLevel = [0, 0];

  const link = connect(hello, (m) => {
    if (m.type === 'params') Object.assign(P, m.params);
    else if (m.type === 'reset') sim.reset();
    else if (m.type === 'touch') sim.touch(m.x, m.y, m.s);
    else if (m.type === 'input') {
      const k = m.pool === 2 ? 1 : 0;
      lastInput[k] = performance.now();
      rawLevel[k] = m.level;
      if (m.thumb) sim.setCamera(k, m.w, m.h, decodeThumb(m.thumb));
    }
    onMessage(m);
  });

  const world = { P, sim, link, role, lastInput, fps: 0, onFrame: () => {} };
  let last = performance.now();
  const loop = (now) => {
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    world.fps = world.fps * 0.95 + (dt > 0 ? 1 / dt : 0) * 0.05;
    for (let k = 0; k < 2; k++) {
      const idle = now - lastInput[k];
      sim.setCameraOn(k, idle < INPUT_TIMEOUT);
      let level = idle < INPUT_TIMEOUT ? rawLevel[k] : 0;
      if (P.Autofeed > 0.5 && idle > AUTOFEED_AFTER) {
        level = hash(Math.floor(sim.time * 1.5) * 2 + k) > 0.55 ? 0.6 / Math.max(P.Audiogain, 0.01) : 0;
      }
      sim.setLevel(k, level);
    }
    sim.update(dt, P);
    world.onFrame(dt);
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
  return world;
}

export function fitCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const r = canvas.getBoundingClientRect();
  const w = Math.max(1, Math.round(r.width * dpr));
  const h = Math.max(1, Math.round(r.height * dpr));
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
}
