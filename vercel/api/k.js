// NODE kiosk relay. The visitor page calls vstate/vset/vreset; each pool/wall .tox polls a=poll,
// applies changes through its own safe mapping, and pool 1 reports the camera palette and mic level back.
// State lives in Upstash Redis (Vercel "node-db"), so every function instance sees the same values:
//   hash "k": Model/Energy/Bloom/Frost/Voice, seq, f_<field> (seq of its last write), last, idle
//   key "tele": {palette, level, seen}
const DEF = { Energy: 0.6, Bloom: 0.5, Frost: 0.7, Voice: 0.5 };
const MENU = ['1 Ink', '2 Section', '3 Fluoro', '4 Pebble', '5 Watercolor', '6 Ferro'];
const FIELDS = ['Model', ...Object.keys(DEF)];

const VSET = `local s = redis.call('HINCRBY', KEYS[1], 'seq', 1)
redis.call('HSET', KEYS[1], ARGV[1], ARGV[2], 'f_' .. ARGV[1], s, 'last', ARGV[3], 'idle', 0)
return s`;
// one reset per idle period, timed from the last touch on any screen; marks every field it moves back
const IDLE = `local h = redis.call('HMGET', KEYS[1], 'idle', 'last')
if h[1] == '1' or not h[2] or tonumber(ARGV[1]) - tonumber(h[2]) < 60000 then return 0 end
redis.call('HSET', KEYS[1], 'idle', 1)
local s = nil
for i = 2, #ARGV, 2 do
  local cur = redis.call('HGET', KEYS[1], ARGV[i])
  if cur and tonumber(cur) ~= tonumber(ARGV[i + 1]) then
    if not s then s = redis.call('HINCRBY', KEYS[1], 'seq', 1) end
    redis.call('HSET', KEYS[1], ARGV[i], ARGV[i + 1], 'f_' .. ARGV[i], s)
  end
end
return 1`;
const IDLE_ARGS = Object.entries(DEF).flat().map(String);

async function redis(cmds) {
  const r = await fetch(process.env.KV_REST_API_URL + '/pipeline', {
    method: 'POST', headers: { Authorization: 'Bearer ' + process.env.KV_REST_API_TOKEN }, body: JSON.stringify(cmds) });
  if (!r.ok) throw new Error('redis ' + r.status);
  return (await r.json()).map(x => { if (x.error) throw new Error(x.error); return x.result; });
}

function state(flat) {
  const h = {};
  for (let i = 0; flat && i < flat.length; i += 2) h[flat[i]] = flat[i + 1];
  const S = { seq: +(h.seq || 0), fseq: {}, Model: +(h.Model || 0) };
  for (const n of Object.keys(DEF)) S[n] = n in h ? +h[n] : DEF[n];
  for (const n of FIELDS) if (h['f_' + n]) S.fseq[n] = +h['f_' + n];
  return S;
}

// per-instance throttles keep Redis commands to about one per poll
let lastIdle = 0, lastTele = 0;

module.exports = async (req, res) => {
  const q = new URL(req.url, 'http://x').searchParams;
  const a = q.get('a');
  const now = Date.now();
  res.setHeader('Cache-Control', 'no-store');
  try {
    if (a === 'vset') {
      const n = q.get('name'), v = parseFloat(q.get('value'));
      if (!Number.isFinite(v)) return res.status(400).json({ error: 'bad value' });
      let val;
      if (n === 'Model') val = Math.min(MENU.length - 1, Math.max(0, Math.round(v)));
      else if (n in DEF) val = Math.min(1, Math.max(0, v));
      else return res.status(400).json({ error: 'bad name' });
      await redis([['EVAL', VSET, '1', 'k', n, String(val), String(now)]]);
    } else if (a === 'vreset') {
      await redis([['EVAL', IDLE, '1', 'k', String(now), ...IDLE_ARGS]]);
    } else if (a === 'poll') {
      const cmds = [];
      if (now - lastIdle > 5000) { lastIdle = now; cmds.push(['EVAL', IDLE, '1', 'k', String(now), ...IDLE_ARGS]); }
      const p = q.get('pal'), l = parseFloat(q.get('lvl'));
      if (p && now - lastTele > 1500) {
        lastTele = now;
        cmds.push(['SET', 'tele', JSON.stringify({ palette: p.split(',').slice(0, 5).map(Number), level: Number.isFinite(l) ? l : 0, seen: now })]);
      }
      cmds.push(['HGETALL', 'k']);
      const out = await redis(cmds);
      const { seq, fseq, Model, Energy, Bloom, Frost, Voice } = state(out[out.length - 1]);
      return res.json({ seq, fseq, Model, Energy, Bloom, Frost, Voice });
    }
    const [flat, tele] = await redis([['HGETALL', 'k'], ['GET', 'tele']]);
    const S = state(flat), T = tele ? JSON.parse(tele) : { palette: null, level: 0, seen: 0 };
    const { Energy, Bloom, Frost, Voice } = S;
    res.json({ Model: { v: S.Model, menu: MENU }, Energy, Bloom, Frost, Voice, palette: T.palette, level: T.level, linked: now - T.seen < 5000 });
  } catch (e) {
    res.status(502).json({ error: String(e.message || e) });
  }
};
