// Idea 2 screens: /dance?view=wall | pool1 | pool2 | atlas | auto
import { connect } from '../net.js';
import { createScene, fit } from './render.js';
import { createChord } from './sound.js';

const q = new URLSearchParams(location.search);
const requested = q.get('view') || 'auto';
let assigned = 'pool1';

document.title = 'Human beings';
document.body.innerHTML = '<canvas class="full" id="c"></canvas>' + (q.has('debug') ? '<div id="debug"></div>' : '');
const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');
const scene = createScene();
const chord = createChord();

function view() {
  if (requested !== 'auto') return requested;
  const ar = innerWidth / innerHeight;
  return ar > 2.5 ? 'wall' : ar < 1.4 ? assigned : 'atlas';
}
const hello = () => {
  const v = view();
  return { role: 'surface', surface: requested === 'auto' && (v === 'pool1' || v === 'pool2') ? 'auto-square' : v };
};
let announced = null;
const link = connect(() => ((announced = hello().surface), hello()), (m) => {
  if (m.type === 'assign') assigned = m.surface;
  scene.handle(m);
}, '/dance');

let frames = 0;
let fpsAt = performance.now();
let fps = 0;
function loop() {
  const [w, h] = fit(canvas, 1);
  const v = view();
  scene.draw(ctx, v, w, h);
  chord.update(scene, v);
  if (link.online && announced !== hello().surface) {
    announced = hello().surface;
    link.send({ type: 'hello', ...hello() });
  }
  frames++;
  const now = performance.now();
  if (now - fpsAt > 1000) (fps = frames), (frames = 0), (fpsAt = now);
  const dbg = document.getElementById('debug');
  if (dbg) dbg.textContent = `${v}  ${w}x${h}  ${fps} fps  ${link.online ? 'online' : 'offline'}  people ${scene.cur?.ag.size ?? 0}`;
  requestAnimationFrame(loop);
}
loop();
