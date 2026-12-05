// Each circle in view hums a chord; more people in it = more notes. Starts on first tap (autoplay rules).
const SCALE = [0, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24, 26];
const VOICES = 12;

export function createChord() {
  let ac = null;
  let master = null;
  const voices = [];
  const start = () => {
    if (ac) return ac.resume();
    ac = new (window.AudioContext || window.webkitAudioContext)();
    master = ac.createGain();
    master.gain.value = 0;
    const lp = ac.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 1800;
    master.connect(lp).connect(ac.destination);
    for (let i = 0; i < VOICES; i++) {
      const o = ac.createOscillator();
      o.type = i % 2 ? 'triangle' : 'sine';
      o.frequency.value = 110 * 2 ** (SCALE[i] / 12);
      const g = ac.createGain();
      g.gain.value = 0;
      o.connect(g).connect(master);
      o.start();
      voices.push(g);
    }
  };
  for (const ev of ['pointerdown', 'keydown', 'touchstart']) addEventListener(ev, start, { passive: true });

  return {
    update(scene, view) {
      if (!ac || !scene.cur) return;
      const [x0, y0, x1, y1] = { wall: [0, 1, 4, 2], pool1: [0.5, 0, 1.5, 1], pool2: [2.5, 0, 3.5, 1], atlas: [0, 0, 4, 2] }[view];
      let biggest = 0;
      let circles = 0;
      for (const c of scene.cur.circles) {
        if (c[0] < x0 || c[0] > x1 || c[1] < y0 || c[1] > y1) continue;
        circles++;
        if (c[2] > 0) biggest = Math.max(biggest, c.length - 3);
      }
      const now = ac.currentTime;
      const night = scene.P.Night > 0.5;
      master.gain.setTargetAtTime(scene.P.Volume * (night ? 0.5 : 1) * (circles ? 0.25 : 0.08), now, 0.5);
      const notes = Math.min(VOICES, Math.max(1, biggest + circles - 1));
      voices.forEach((g, i) => g.gain.setTargetAtTime(i < notes ? 0.6 / Math.sqrt(notes) : 0, now, 1.2));
    },
  };
}
