// Serves the pages and relays state between them over one WebSocket (/ws):
//   control panel -> params / reset / touches -> every surface
//   iPad inputs   -> audio level + camera thumbnail -> every surface
// Each surface runs its own copy of the world on its GPU; only inputs and params travel.
import http from 'node:http';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { WebSocketServer } from 'ws';
import { defaults, clampParam } from './public/params.js';
import { createDanceHub } from './dance/hub.js';

const PORT = Number(process.env.PORT) || 8080;
const KEY = process.env.NODE_KEY || '';   // if set, only pages opened with ?key=<KEY> can change the world
const PUBLIC = path.join(path.dirname(fileURLToPath(import.meta.url)), 'public');
const TYPES = {
  '.svg': 'image/svg+xml',
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json',
};

const server = http.createServer((req, res) => {
  let p;
  try {
    p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  } catch {
    res.writeHead(400).end('bad request');
    return;
  }
  if (p === '/qr.svg') {
    dance.qr(req, res).catch(() => res.writeHead(500).end());
    return;
  }
  if (p === '/' || !path.extname(p)) p = '/index.html';
  const file = path.normalize(path.join(PUBLIC, p));
  if (!file.startsWith(PUBLIC + path.sep)) {
    res.writeHead(404).end('not found');
    return;
  }
  fs.readFile(file, (err, data) => {
    if (err) {
      res.writeHead(404).end('not found');
      return;
    }
    res.writeHead(200, {
      'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream',
      'Cache-Control': 'no-cache',
    });
    res.end(data);
  });
});

const params = defaults();
const lastInput = { 1: 0, 2: 0 };
const MAX_BUFFERED = 1 << 20;   // skip camera frames for clients that stop reading
const wss = new WebSocketServer({ noServer: true, maxPayload: 256 * 1024 });
const danceWss = new WebSocketServer({ noServer: true, maxPayload: 16 * 1024 });
server.on('upgrade', (req, socket, head) => {
  let p = '';
  try {
    p = new URL(req.url, 'http://x').pathname;
  } catch {}
  const target = p === '/ws' ? wss : p === '/dance' ? danceWss : null;
  if (!target) return socket.destroy();
  target.handleUpgrade(req, socket, head, (ws) => target.emit('connection', ws, req));
});

function send(ws, msg) {
  if (ws.readyState === 1) ws.send(typeof msg === 'string' ? msg : JSON.stringify(msg));
}

function broadcast(msg, filter = () => true) {
  const data = JSON.stringify(msg);
  for (const ws of wss.clients) if (filter(ws)) send(ws, data);
}

// Square screens that asked for "auto" get pool1, then pool2.
function assignPool(ws) {
  const taken = new Set([...wss.clients].filter((c) => c !== ws).map((c) => c.surface));
  ws.surface = taken.has('pool1') && !taken.has('pool2') ? 'pool2' : 'pool1';
  send(ws, { type: 'assign', surface: ws.surface });
}

function keyOk(k) {
  if (!KEY) return true;
  const a = Buffer.from(typeof k === 'string' ? k : '');
  const b = Buffer.from(KEY);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function status() {
  const count = {};
  for (const ws of wss.clients) {
    const k = ws.role === 'input' ? `input${ws.pool}` : ws.surface || ws.role || 'unknown';
    count[k] = (count[k] || 0) + 1;
  }
  const now = Date.now();
  return { type: 'status', clients: count, inputLive: { 1: now - lastInput[1] < 3000, 2: now - lastInput[2] < 3000 } };
}

wss.on('connection', (ws) => {
  ws.on('error', () => ws.terminate());
  ws.role = 'unknown';
  send(ws, { type: 'params', params });
  ws.on('message', (raw) => {
    let m;
    try {
      m = JSON.parse(raw);
    } catch {
      return;
    }
    if (!m || typeof m !== 'object') return;
    if (m.type !== 'hello' && !ws.authed) return;
    switch (m.type) {
      case 'hello':
        ws.role = typeof m.role === 'string' ? m.role : 'surface';
        ws.surface = typeof m.surface === 'string' ? m.surface : undefined;
        ws.pool = m.pool === 2 ? 2 : 1;
        ws.authed = keyOk(m.key);
        if (ws.surface === 'auto-square') assignPool(ws);
        if ((ws.role === 'control' || ws.role === 'input') && !ws.authed) send(ws, { type: 'denied' });
        else if (ws.role === 'control') send(ws, status());
        break;
      case 'set': {
        const changed = {};
        const ps = m.params && typeof m.params === 'object' ? m.params : {};
        for (const [k, v] of Object.entries(ps)) {
          const c = clampParam(k, v);
          if (c !== undefined) changed[k] = params[k] = c;
        }
        if (Object.keys(changed).length) broadcast({ type: 'params', params: changed }, (c) => c !== ws);
        break;
      }
      case 'reset':
        broadcast({ type: 'reset' });
        break;
      case 'touch':
        broadcast({ type: 'touch', x: +m.x || 0, y: +m.y || 0, s: m.s ? 1 : 0 }, (c) => c !== ws && c.role !== 'input');
        break;
      case 'input': {
        const pool = m.pool === 2 ? 2 : 1;
        lastInput[pool] = Date.now();
        broadcast(
          { type: 'input', pool, level: +m.level || 0, w: m.w | 0, h: m.h | 0, thumb: typeof m.thumb === 'string' ? m.thumb : '' },
          (c) => (c.role === 'surface' || c.role === 'control') && c.bufferedAmount < MAX_BUFFERED,
        );
        break;
      }
    }
  });
});

setInterval(() => broadcast(status(), (c) => c.role === 'control' && c.authed), 2000);

const dance = createDanceHub({ wss: danceWss, keyOk });

server.listen(PORT, () => {
  console.log(`Bio game of NODE on http://localhost:${PORT}`);
  if (!KEY) console.log('  NODE_KEY not set: anyone who can open the pages can change the world');
  console.log('  Idea 1 (Bio):    /?surface=wall | pool1 | pool2 | auto | atlas   /?surface=control   /?surface=input&pool=1|2');
  console.log('  Idea 2 (Dance):  /dance?view=wall | pool1 | pool2 | auto | atlas   /dance?view=control   /join (phones)');
});
