// Idea 2 relay on /dance: the server owns the world, screens get 20 snapshots a second,
// phones build an avatar and send actions, the console (keyed) changes settings and fires events.
import QRCode from 'qrcode';
import { World } from './world.js';
import { cleanAvatar } from '../public/dance/avatar.js';
import { defaults, clampParam } from '../public/dance/params.js';

const TICK = 1 / 20;
const GRACE_MS = 3 * 60 * 1000;   // an avatar stays this long after its phone disconnects
const MAX_HUMANS = 150;
const MAX_BUFFERED = 1 << 20;

export function createDanceHub({ wss, keyOk }) {
  const params = defaults();
  const world = new World(params);
  const tokens = new Map();       // phone token -> { id, ws, goneAt }

  const send = (ws, msg) => ws.readyState === 1 && ws.send(typeof msg === 'string' ? msg : JSON.stringify(msg));
  const broadcast = (msg, filter = () => true) => {
    const data = JSON.stringify(msg);
    for (const ws of wss.clients) if (filter(ws)) send(ws, data);
  };
  const isScreen = (ws) => ws.role === 'surface' || ws.role === 'control';

  function init() {
    const avatars = {};
    for (const a of world.agents.values()) avatars[a.id] = { spec: a.spec, ghost: a.ghost };
    return { type: 'init', params, avatars, threads: world.threads, anchors: Object.fromEntries(world.anchors) };
  }

  function status() {
    const count = { phones: 0 };
    for (const ws of wss.clients) {
      if (ws.role === 'phone') count.phones++;
      else if (ws.surface || ws.role) count[ws.surface || ws.role] = (count[ws.surface || ws.role] || 0) + 1;
    }
    let ghosts = 0;
    for (const a of world.agents.values()) if (a.ghost) ghosts++;
    return { type: 'status', clients: count, humans: world.humans(), ghosts, circles: world.circles.size, threads: world.threads.length };
  }

  function assignPool(ws) {
    const taken = new Set([...wss.clients].filter((c) => c !== ws).map((c) => c.surface));
    ws.surface = taken.has('pool1') && !taken.has('pool2') ? 'pool2' : 'pool1';
    send(ws, { type: 'assign', surface: ws.surface });
  }

  function me(entry) {
    const a = world.agents.get(entry.id);
    if (!a) return { type: 'me', id: entry.id, state: 'gone' };
    const c = a.circle && world.circles.get(a.circle);
    const mates = c ? c.members.filter((id) => id !== a.id).map((id) => world.agents.get(id)) : [];
    return {
      type: 'me', id: a.id, state: a.leaving ? 'leaving' : c ? 'circle' : a.partner ? 'spotlight' : 'drifting',
      met: a.met, holding: world.t < a.holdUntil,
      mates: mates.filter(Boolean).map((m) => (m.ghost || m.hiddenName || !m.spec.name ? '' : m.spec.name)),
      match: partnerInfo(a),
    };
  }

  // Spotlight pairs: both phones see who they were matched with, so the two people can meet in the room too.
  function partnerInfo(a) {
    const p = a.partner && world.agents.get(a.partner);
    if (p) return { found: false, ghost: p.ghost, spec: { ...p.spec, name: p.hiddenName || p.ghost ? '' : p.spec.name } };
    if (a.matchedWith && world.t - a.matchedAt < 20) {
      const q = world.agents.get(a.matchedWith);
      if (q) return { found: true, ghost: q.ghost, spec: { ...q.spec, name: q.hiddenName || q.ghost ? '' : q.spec.name } };
    }
    return null;
  }

  wss.on('connection', (ws) => {
    ws.role = 'unknown';
    ws.lastAct = 0;
    ws.on('message', (raw) => {
      try {
        handle(ws, JSON.parse(raw));
      } catch (e) {
        console.warn('dance: bad message', e.message);
      }
    });
    ws.on('error', () => ws.terminate());
    ws.on('close', () => {
      if (ws.token && tokens.get(ws.token)?.ws === ws) tokens.get(ws.token).goneAt = Date.now();
    });
  });

  function handle(ws, m) {
      if (!m || typeof m !== 'object') return;
      if (m.type === 'hello') {
        ws.role = ['surface', 'control', 'phone'].includes(m.role) ? m.role : 'surface';
        ws.surface = typeof m.surface === 'string' ? m.surface : undefined;
        ws.authed = keyOk(m.key);
        if (ws.surface === 'auto-square') assignPool(ws);
        if (ws.bufferedAmount < MAX_BUFFERED) send(ws, init());
        if (ws.role === 'control') send(ws, ws.authed ? status() : { type: 'denied' });
        return;
      }
      if (ws.role === 'phone') return phone(ws, m);
      if (ws.role !== 'control' || !ws.authed) return;
      if (m.type === 'set') {
        const changed = {};
        const ps = m.params && typeof m.params === 'object' ? m.params : {};
        for (const [k, v] of Object.entries(ps)) {
          const c = clampParam(k, v);
          if (c !== undefined) changed[k] = params[k] = c;
        }
        if (Object.keys(changed).length) broadcast({ type: 'params', params: changed }, (c) => c !== ws);
      } else if (m.type === 'event' && ['gather', 'scatter', 'spotlight', 'clearThreads'].includes(m.name)) {
        world[m.name]();
      } else if (m.type === 'mod' && Number.isInteger(m.id) && ['remove', 'hideName'].includes(m.action)) {
        world.moderate(m.id, m.action);
        if (m.action === 'hideName') broadcast({ type: 'hideName', id: m.id }, isScreen);
      }
  }

  function phone(ws, m) {
    const now = Date.now();
    if (now - ws.lastAct < 400) return;
    ws.lastAct = now;
    if (m.type === 'join') {
      const token = typeof m.token === 'string' && /^[\w-]{8,64}$/.test(m.token) ? m.token : null;
      if (!token) return;
      if (ws.token && ws.token !== token) {
        const prev = tokens.get(ws.token);
        if (prev?.ws === ws) {
          world.leave(prev.id);
          tokens.delete(ws.token);
        }
      }
      const old = tokens.get(token);
      if (old && world.agents.has(old.id) && !world.agents.get(old.id).leaving) {
        Object.assign(old, { ws, goneAt: 0 });
        ws.token = token;
        if (m.avatar) {
          const a = world.agents.get(old.id);
          a.spec = cleanAvatar(m.avatar);
          if (a.hiddenName) a.spec.name = '';
          broadcast({ type: 'add', id: a.id, spec: a.spec, ghost: false }, isScreen);
        }
        send(ws, me(old));
        return;
      }
      if (!m.avatar) return send(ws, { type: 'me', state: 'gone' });
      if (world.humans() >= MAX_HUMANS) return send(ws, { type: 'full' });
      const a = world.add(cleanAvatar(m.avatar));
      tokens.set(token, { id: a.id, ws, goneAt: 0 });
      ws.token = token;
      send(ws, me(tokens.get(token)));
      return;
    }
    const entry = ws.token && tokens.get(ws.token);
    if (!entry || entry.ws !== ws) return;
    if (m.type === 'act' && m.what === 'reach') world.reach(entry.id);
    else if (m.type === 'act' && m.what === 'hold') world.hold(entry.id);
    else if (m.type === 'act' && m.what === 'wave') world.wave(entry.id);
    else if (m.type === 'act' && m.what === 'leave') world.leave(entry.id);
    send(ws, me(entry));
  }

  let last = performance.now();
  let tick = 0;
  setInterval(() => {
    const now = performance.now();
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    world.step(dt);
    for (const e of world.events.splice(0)) broadcast(e, isScreen);
    const f = JSON.stringify(world.frame());
    for (const ws of wss.clients) if (isScreen(ws) && ws.bufferedAmount < MAX_BUFFERED) send(ws, f);
    if (++tick % 10 === 0) {
      const wall = Date.now();
      for (const [token, e] of tokens) {
        if (e.goneAt && wall - e.goneAt > GRACE_MS) {
          world.leave(e.id);
          tokens.delete(token);
        } else if (!world.agents.has(e.id)) {
          if (!e.goneAt) send(e.ws, { type: 'me', id: e.id, state: 'gone' });
          tokens.delete(token);
        }
        else if (!e.goneAt) send(e.ws, me(e));
      }
    }
    if (tick % 40 === 0) broadcast(status(), (c) => c.role === 'control' && c.authed);
  }, TICK * 1000);

  return {
    async qr(req, res) {
      const proto = req.headers['x-forwarded-proto'] === 'https' ? 'https' : 'http';
      const url = process.env.PUBLIC_URL ? `${process.env.PUBLIC_URL.replace(/\/$/, '')}/join` : `${proto}://${req.headers.host}/join`;
      const svg = await QRCode.toString(url, { type: 'svg', margin: 1, color: { dark: '#000000', light: '#ffffff' } });
      res.writeHead(200, { 'Content-Type': 'image/svg+xml', 'Cache-Control': 'no-cache' }).end(svg);
    },
  };
}
