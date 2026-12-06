// NODE kiosk relay. Visitors and the three .tox instances share state through Upstash Redis.
// Hash "k": seq, f_<field>, last, idle, and all visitor/god-mode values; key "tele" is pool 1 telemetry.
const MENU = ['1 Ink', '2 Section', '3 Fluoro', '4 Pebble', '5 Watercolor', '6 Ferro'];
const VISITOR = {
  Energy: [0, 1, 0.6, 'f'],
  Bloom: [0, 1, 0.5, 'f'],
  Frost: [0, 1, 0.7, 'f'],
  Voice: [0, 1, 0.5, 'f'],
  Zoom: [1, 8, 1, 'f'],
  Viewx: [0, 1, 0.5, 'f'],
  Viewy: [0, 1, 0.5, 'f'],
  Magnetx: [0, 1, 0.5, 'f'],
  Magnety: [0, 1, 0.5, 'f'],
  Magneton: [0, 1, 0, 't']
};
const GOD = {
  Speed: [0, 1, 1, 'f'],
  Swirl: [0, 1, 0.5, 'f'],
  Gravity: [0, 1, 0.5, 'f'],
  Audiogain: [0, 40, 8, 'f'],
  Audioseed: [0, 1, 0.6, 'f'],
  Volume: [0, 1, 0.3, 'f'],
  Pause: [0, 1, 0, 't'],
  Showinputs: [0, 1, 0, 't'],
  Cellsize: [0.02, 0.3, 0.11, 'f'],
  Cellcount: [1, 96, 40, 'i'],
  Burst: [0, 24, 16, 'i'],
  Glass: [0, 1, 0.55, 'f'],
  Wallglass: [0, 1, 0.3, 'f'],
  Grain: [0, 1, 0.5, 'f'],
  Frostscale: [0, 1, 0.35, 'f'],
  Vorticity: [0, 1, 0.18, 'f'],
  Ambient: [0, 2, 0.5, 'f'],
  Dyefade: [0, 0.01, 0.0025, 'f'],
  Maxdensity: [0.2, 2, 1, 'f'],
  Gloss: [0, 1, 0.7, 'f'],
  Detail: [0, 1, 0.6, 'f'],
  Palsnap: [0, 1, 1, 't'],
  Magnetforce: [0, 10, 1.2, 'f'],
  Magnetradius: [0.03, 1, 0.22, 'f'],
  Bggrain: [0, 1, 0.6, 'f'],
  Bgtexture: [0, 1, 0.7, 'f']
};
const FIELDS = ['Model', ...Object.keys(VISITOR), ...Object.keys(GOD)];
const IDLE_FIELDS = Object.entries(VISITOR).filter(([n]) => n !== 'Model');

const VSET = `local s = redis.call('HINCRBY', KEYS[1], 'seq', 1)
for i = 1, #ARGV - 1, 2 do
  redis.call('HSET', KEYS[1], ARGV[i], ARGV[i + 1], 'f_' .. ARGV[i], s)
end
redis.call('HSET', KEYS[1], 'last', ARGV[#ARGV], 'idle', 0)
return s`;
const GRESET = `local s = redis.call('HINCRBY', KEYS[1], 'seq', 1)
for i = 1, #ARGV - 1, 2 do
  redis.call('HSET', KEYS[1], ARGV[i], ARGV[i + 1], 'f_' .. ARGV[i], s)
end
redis.call('HSET', KEYS[1], 'last', ARGV[#ARGV], 'idle', 0)
return s`;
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
const IDLE_ARGS = IDLE_FIELDS.flatMap(([name, [, , value]]) => [name, String(value)]);

async function redis(cmds) {
  const r = await fetch(process.env.KV_REST_API_URL + '/pipeline', {
    method: 'POST', headers: { Authorization: 'Bearer ' + process.env.KV_REST_API_TOKEN }, body: JSON.stringify(cmds) });
  if (!r.ok) throw new Error('redis ' + r.status);
  return (await r.json()).map(x => { if (x.error) throw new Error(x.error); return x.result; });
}

function clamp(name, value) {
  const range = name === 'Model' ? [0, MENU.length - 1, 0, 'i'] : VISITOR[name] || GOD[name];
  if (!range) throw new Error('bad name');
  const [lo, hi, , kind] = range;
  const v = Math.min(hi, Math.max(lo, value));
  return String(kind === 't' ? (v > 0.5 ? 1 : 0) : kind === 'i' ? Math.round(v) : v);
}

function state(flat) {
  const h = {};
  for (let i = 0; flat && i < flat.length; i += 2) h[flat[i]] = flat[i + 1];
  const S = { seq: +(h.seq || 0), fseq: {} };
  S.Model = +(h.Model || 0);
  for (const table of [VISITOR, GOD]) {
    for (const [name, [, , value]] of Object.entries(table)) S[name] = name in h ? +h[name] : value;
  }
  for (const n of FIELDS) if (h['f_' + n]) S.fseq[n] = +h['f_' + n];
  return S;
}

function createHandler(redisFn = redis) {
  // Per-instance throttles keep poll to one Upstash pipeline request.
  let lastIdle = 0, lastTele = 0;
  return async (req, res) => {
  const q = new URL(req.url, 'http://x').searchParams;
  const a = q.get('a');
  const now = Date.now();
  res.setHeader('Cache-Control', 'no-store');
  try {
    if (a === 'vset') {
      const changes = [];
      if (q.has('set')) {
        const pairs = q.get('set').split(',');
        if (!pairs.length || pairs.length > 8) return res.status(400).json({ error: 'bad batch' });
        for (const pair of pairs) {
          const i = pair.indexOf(':');
          if (i < 1) return res.status(400).json({ error: 'bad pair' });
          const name = pair.slice(0, i), value = parseFloat(pair.slice(i + 1));
          if (!Number.isFinite(value)) return res.status(400).json({ error: 'bad value' });
          try { changes.push([name, clamp(name, value)]); }
          catch (_) { return res.status(400).json({ error: 'bad name' }); }
        }
      } else {
        const name = q.get('name'), value = parseFloat(q.get('value'));
        if (!Number.isFinite(value)) return res.status(400).json({ error: 'bad value' });
        try { changes.push([name, clamp(name, value)]); }
        catch (_) { return res.status(400).json({ error: 'bad name' }); }
      }
      await redisFn([['EVAL', VSET, '1', 'k', ...changes.flat(), String(now)]]);
    } else if (a === 'greset') {
      const args = Object.entries(GOD).flatMap(([name, [, , value]]) => [name, String(value)]);
      await redisFn([['EVAL', GRESET, '1', 'k', ...args, String(now)]]);
    } else if (a === 'vreset') {
      await redisFn([['EVAL', IDLE, '1', 'k', String(now), ...IDLE_ARGS]]);
    } else if (a === 'poll') {
      const cmds = [];
      if (now - lastIdle > 5000) {
        lastIdle = now;
        cmds.push(['EVAL', IDLE, '1', 'k', String(now), ...IDLE_ARGS]);
      }
      const p = q.get('pal'), l = parseFloat(q.get('lvl'));
      if (p && now - lastTele > 1500) {
        lastTele = now;
        cmds.push(['SET', 'tele', JSON.stringify({ palette: p.split(',').slice(0, 5).map(Number), level: Number.isFinite(l) ? l : 0, seen: now })]);
      }
      cmds.push(['HGETALL', 'k']);
      const out = await redisFn(cmds);
      const S = state(out[out.length - 1]);
      return res.json(S);
    }
    const [flat, tele] = await redisFn([['HGETALL', 'k'], ['GET', 'tele']]);
    const S = state(flat), T = tele ? JSON.parse(tele) : { palette: null, level: 0, seen: 0 };
    const { seq, fseq, Model, ...values } = S;
    res.json({ seq, fseq, Model: { v: Model, menu: MENU }, ...values, palette: T.palette, level: T.level, linked: now - T.seen < 5000 });
  } catch (e) {
    res.status(502).json({ error: String(e.message || e) });
  }
  };
}

module.exports = createHandler();
module.exports.createHandler = createHandler;
