// Generative drone: pool 1 density -> left, pool 2 density -> right (plus a fifth above, low-passed).
export function createDrone() {
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return null;
  const ctx = new AC();
  const out = ctx.createGain();
  out.gain.value = 0;
  out.connect(ctx.destination);
  const sides = [[110, -1], [82.41, 1]].map(([freq, pan]) => {
    const g = ctx.createGain();
    g.gain.value = 0;
    const lp = ctx.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 900;
    const p = ctx.createStereoPanner();
    p.pan.value = pan;
    for (const [mult, amp] of [[1, 1], [1.5, 0.35], [2, 0.2]]) {
      const o = ctx.createOscillator();
      o.frequency.value = freq * mult;
      const a = ctx.createGain();
      a.gain.value = amp;
      o.connect(a).connect(g);
      o.start();
    }
    g.connect(lp).connect(p).connect(out);
    return { g, lp };
  });
  const resume = () => ctx.state !== 'running' && ctx.resume();
  for (const ev of ['pointerdown', 'keydown', 'touchstart']) window.addEventListener(ev, resume);
  resume();
  return {
    update(density, volume) {
      const t = ctx.currentTime;
      out.gain.setTargetAtTime(volume * 0.3, t, 0.2);
      sides.forEach((s, i) => {
        const d = Math.min(1, density[i] * 4);
        s.g.gain.setTargetAtTime(d * 0.5, t, 0.5);
        s.lp.frequency.setTargetAtTime(300 + 1500 * d, t, 0.5);
      });
    },
  };
}
