// NODE kiosk relay. The visitor page calls vstate/vset/vreset; the laptop TD rig polls a=poll,
// applies changes through its kiosk mapping, and reports the camera palette and mic level back.
// State is kept in memory on one warm function instance (TD polls several times a second).
const DEF = { Energy: 0.6, Bloom: 0.5, Frost: 0.7, Voice: 0.5 };
const MENU = ['1 Ink', '2 Section', '3 Fluoro', '4 Pebble', '5 Watercolor'];
const S = (globalThis.NODE_KIOSK ||= { Model: 0, ...DEF, seq: 0, fseq: {}, last: 0, idle: true, palette: null, level: 0, seen: 0 });

// one reset per idle period, timed from the last touch on any screen (laptop polls keep it running with no tab open)
function idleReset(now) {
  if (S.idle || now - S.last < 60000) return;
  S.idle = true;
  const moved = Object.keys(DEF).filter(n => S[n] !== DEF[n]);
  if (!moved.length) return;
  S.seq++;
  for (const n of moved) { S[n] = DEF[n]; S.fseq[n] = S.seq; }
}

module.exports = (req, res) => {
  const q = new URL(req.url, 'http://x').searchParams;
  const a = q.get('a');
  const now = Date.now();
  res.setHeader('Cache-Control', 'no-store');
  if (a === 'vset') {
    const n = q.get('name'), v = parseFloat(q.get('value'));
    if (!Number.isFinite(v)) return res.status(400).json({ error: 'bad value' });
    if (n === 'Model') S.Model = Math.min(MENU.length - 1, Math.max(0, Math.round(v)));
    else if (n in DEF) S[n] = Math.min(1, Math.max(0, v));
    else return res.status(400).json({ error: 'bad name' });
    S.seq++; S.fseq[n] = S.seq; S.last = now; S.idle = false;
  } else if (a === 'vreset') {
    idleReset(now);
  } else if (a === 'poll') {
    idleReset(now);
    const p = q.get('pal'), l = parseFloat(q.get('lvl'));
    if (p) S.palette = p.split(',').slice(0, 5).map(Number);
    if (Number.isFinite(l)) S.level = l;
    S.seen = now;
    const { seq, fseq, Model, Energy, Bloom, Frost, Voice } = S;
    return res.json({ seq, fseq, Model, Energy, Bloom, Frost, Voice });
  }
  const { Energy, Bloom, Frost, Voice, palette, level } = S;
  res.json({ Model: { v: S.Model, menu: MENU }, Energy, Bloom, Frost, Voice, palette, level, linked: now - S.seen < 5000 });
};
