// A display surface: projector wall, LED pool 1/2, or the whole world (atlas).
import { runWorld, fitCanvas } from './world.js';
import { createDrone } from './drone.js';

const q = new URLSearchParams(location.search);
const requested = q.get('surface') || 'auto';
const canvas = document.createElement('canvas');
canvas.className = 'full';
document.body.appendChild(canvas);
fitCanvas(canvas);

let assigned = 'pool1';
const surface = () => {
  if (requested !== 'auto') return requested;
  return canvas.width / canvas.height > 1.5 ? 'wall' : assigned;
};

const hello = () => ({ role: 'surface', surface: surface() === 'wall' || requested !== 'auto' ? surface() : 'auto-square' });
let announced = null;
const world = runWorld(canvas, {
  role: 'surface',
  simW: Number(q.get('simw')) || 1280,
  hello: () => { announced = hello().surface; return hello(); },
  onMessage: (m) => { if (m.type === 'assign') assigned = m.surface; },
});

const audioOn = q.has('audio') ? q.get('audio') !== '0' : surface() === 'wall' || surface() === 'atlas';
const drone = audioOn ? createDrone() : null;

const debug = document.createElement('div');
debug.id = 'debug';
debug.style.display = q.get('debug') === '1' ? 'block' : 'none';
document.body.appendChild(debug);
window.addEventListener('keydown', (e) => {
  if (e.key === 'd') debug.style.display = debug.style.display === 'none' ? 'block' : 'none';
});

let tick = 0;
world.onFrame = () => {
  fitCanvas(canvas);
  if (requested === 'auto' && world.link.online && announced !== hello().surface) {
    announced = hello().surface;
    world.link.send({ type: 'hello', ...hello() });
  }
  const s = surface();
  world.sim.render(s, world.P, world.P.Showinputs > 0.5 && (s === 'wall' || s === 'atlas'), q.has('look') ? Number(q.get('look')) : undefined);
  if (drone) drone.update(world.sim.density, world.P.Volume);
  if (debug.style.display !== 'none' && ++tick % 15 === 0) {
    const now = performance.now();
    debug.textContent = [
      `surface ${s}  ${canvas.width}x${canvas.height}  ${world.fps.toFixed(0)} fps`,
      `server ${world.link.online ? 'connected' : 'offline (standalone)'}`,
      `input 1 ${now - world.lastInput[0] < 3000 ? 'live' : 'none'}  input 2 ${now - world.lastInput[1] < 3000 ? 'live' : 'none'}`,
      `density ${world.sim.density.map((d) => d.toFixed(3)).join(' ')}`,
    ].join('\n');
  }
};
window.addEventListener('dblclick', () => document.documentElement.requestFullscreen?.());
