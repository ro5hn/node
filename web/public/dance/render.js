// Draws the idea 2 world from server snapshots. Used by the wall, pools, atlas and the console.
import { COLORS, drawAvatar } from './avatar.js';
import { defaults } from './params.js';

export const VIEWS = {
  wall: [0, 1, 4, 2],
  pool1: [0.5, 0, 1.5, 1],
  pool2: [2.5, 0, 3.5, 1],
  atlas: [0, 0, 4, 2],
};
const BODY = 0.038;      // avatar radius in world units

export function createScene() {
  const S = {
    P: defaults(),
    avatars: new Map(),   // id -> { spec, ghost, hidden }
    threads: [],
    anchors: new Map(),
    prev: null,
    cur: null,
    curAt: 0,
    fx: [],               // { kind, x, y, t0, color }
    qr: null,
  };
  const qr = new Image();
  qr.onload = () => (S.qr = qr);
  qr.src = '/qr.svg';

  S.handle = (m) => {
    if (m.type === 'init') {
      Object.assign(S.P, m.params);
      S.avatars.clear();
      for (const [id, a] of Object.entries(m.avatars)) S.avatars.set(+id, { spec: a.spec, ghost: a.ghost });
      S.threads = m.threads.slice();
      S.anchors = new Map(Object.entries(m.anchors).map(([k, v]) => [+k, v]));
    } else if (m.type === 'params') Object.assign(S.P, m.params);
    else if (m.type === 'add') S.avatars.set(m.id, { ...(S.avatars.get(m.id) || {}), spec: m.spec, ghost: m.ghost });
    else if (m.type === 'del') {
      S.avatars.delete(m.id);
      S.anchors.set(m.id, [m.x, m.y]);
    } else if (m.type === 'hideName') {
      const a = S.avatars.get(m.id);
      if (a) a.hidden = true;
    } else if (m.type === 'thread') {
      S.threads.push([m.a, m.b]);
      if (S.threads.length > 800) S.threads.shift();
      const p = S.pos(m.a);
      const q = S.pos(m.b);
      if (p && q) S.fx.push({ kind: 'spark', x: (p[0] + q[0]) / 2, y: (p[1] + q[1]) / 2, t0: performance.now() });
    } else if (m.type === 'clear') {
      S.threads = [];
      S.anchors.clear();
    } else if (m.type === 'wave') {
      const p = S.pos(m.id);
      const a = S.avatars.get(m.id);
      if (p) S.fx.push({ kind: 'heart', id: m.id, x: p[0], y: p[1], t0: performance.now(), color: COLORS[a?.spec.color ?? 0] });
    } else if (m.type === 'f') {
      S.prev = S.cur;
      S.cur = parse(m);
      S.curAt = performance.now();
    }
  };

  function parse(m) {
    const ag = new Map();
    for (let i = 0; i < m.a.length; i += 4) ag.set(m.a[i], [m.a[i + 1], m.a[i + 2], m.a[i + 3]]);
    return { t: m.t, ag, circles: m.c };
  }

  // Interpolated position (snapshots arrive at 20 Hz; we draw one behind for smoothness).
  S.pos = (id) => {
    if (!S.cur) return null;
    const c = S.cur.ag.get(id);
    if (!c) return S.anchors.get(id) || null;
    const p = S.prev && S.prev.ag.get(id);
    if (!p) return c;
    const k = Math.min(1, (performance.now() - S.curAt) / 50);
    return [p[0] + (c[0] - p[0]) * k, p[1] + (c[1] - p[1]) * k, c[2]];
  };

  // Returns the id of the avatar under world point (x, y), or 0.
  S.pick = (x, y) => {
    if (!S.cur) return 0;
    let best = 0;
    let bd = (BODY * 2) ** 2;
    for (const id of S.cur.ag.keys()) {
      const p = S.pos(id);
      const d = (p[0] - x) ** 2 + (p[1] - y) ** 2;
      if (d < bd) (bd = d), (best = id);
    }
    return best;
  };

  S.draw = (ctx, view, W, H, { selected = 0, labels = true } = {}) => {
    const [x0, y0, x1, y1] = VIEWS[view];
    const sx = W / (x1 - x0);
    const sy = H / (y1 - y0);
    const X = (x) => (x - x0) * sx;
    const Y = (y) => (y1 - y) * sy;
    const u = Math.min(sx, sy);
    const now = performance.now();
    const t = now / 1000;
    const P = S.P;
    const night = P.Night > 0.5;
    const tempo = P.Tempo * (night ? 0.4 : 1);

    ctx.save();
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, W, H);
    // floors: the wall is the open space between people, pools are warm gathering places
    const floor = (r, inner, outer) => {
      const [a, b, c, d] = r;
      const g = ctx.createRadialGradient(X((a + c) / 2), Y((b + d) / 2), 0, X((a + c) / 2), Y((b + d) / 2), (c - a) * u * 0.75);
      g.addColorStop(0, inner);
      g.addColorStop(1, outer);
      ctx.fillStyle = g;
      ctx.fillRect(X(a), Y(d), (c - a) * sx, (d - b) * sy);
    };
    const wg = ctx.createLinearGradient(0, Y(2), 0, Y(1));
    wg.addColorStop(0, '#04050d');
    wg.addColorStop(1, '#0b0d1f');
    ctx.fillStyle = wg;
    ctx.fillRect(X(0), Y(2), 4 * sx, sy);
    floor(VIEWS.pool1, '#22140f', '#07050a');
    floor(VIEWS.pool2, '#0f1a22', '#05070a');
    if (view === 'atlas') {
      ctx.strokeStyle = 'rgba(255,255,255,.12)';
      ctx.lineWidth = 1;
      for (const k of ['wall', 'pool1', 'pool2']) {
        const [a, b, c, d] = VIEWS[k];
        ctx.strokeRect(X(a) + 0.5, Y(d) + 0.5, (c - a) * sx - 1, (d - b) * sy - 1);
      }
    }
    if (!S.cur) {
      ctx.restore();
      return;
    }

    // threads: everyone who has ever met
    if (P.Threads > 0.5) {
      ctx.globalCompositeOperation = 'lighter';
      ctx.lineWidth = Math.max(1, u * 0.0025);
      for (const [a, b] of S.threads) {
        const p = S.pos(a);
        const q = S.pos(b);
        if (!p || !q) continue;
        const sa = S.avatars.get(a)?.spec;
        ctx.strokeStyle = sa ? COLORS[sa.color] : '#888';
        ctx.globalAlpha = night ? 0.08 : 0.14;
        const mx = (p[0] + q[0]) / 2;
        const my = (p[1] + q[1]) / 2 + Math.hypot(p[0] - q[0], p[1] - q[1]) * 0.15;
        ctx.beginPath();
        ctx.moveTo(X(p[0]), Y(p[1]));
        ctx.quadraticCurveTo(X(mx), Y(my), X(q[0]), Y(q[1]));
        ctx.stroke();
      }
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 1;
    }

    // circles: glow on the floor and joined hands
    for (const c of S.cur.circles) {
      const [cx, cy, R] = c;
      const g = ctx.createRadialGradient(X(cx), Y(cy), 0, X(cx), Y(cy), (R + 0.08) * u);
      const n = c.length - 3;
      g.addColorStop(0, `rgba(255,220,170,${0.05 + 0.015 * n})`);
      g.addColorStop(1, 'rgba(255,220,170,0)');
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(X(cx), Y(cy), (R + 0.08) * u, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = 'rgba(255,240,220,.45)';
      ctx.lineWidth = Math.max(1.5, u * 0.004);
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const p = S.pos(c[3 + i]);
        const q = S.pos(c[3 + ((i + 1) % n)]);
        if (!p || !q || !(p[2] & 1) || !(q[2] & 1)) continue;
        if (Math.hypot(p[0] - q[0], p[1] - q[1]) > 0.25) continue;
        ctx.moveTo(X(p[0]), Y(p[1]));
        ctx.lineTo(X(q[0]), Y(q[1]));
      }
      ctx.stroke();
    }

    // people
    const r = BODY * u;
    const fontPx = Math.max(10, r * 0.75);
    for (const id of S.cur.ag.keys()) {
      const p = S.pos(id);
      const a = S.avatars.get(id);
      if (!a) continue;
      const flags = p[2];
      const px = X(p[0]);
      const py = Y(p[1]);
      if (px < -r * 3 || px > W + r * 3 || py < -r * 3 || py > H + r * 3) continue;
      if (flags & 4 || id === selected) {
        const g = ctx.createRadialGradient(px, py, 0, px, py, r * 4);
        g.addColorStop(0, id === selected ? 'rgba(120,200,255,.55)' : 'rgba(255,255,200,.6)');
        g.addColorStop(1, 'rgba(255,255,200,0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(px, py, r * 4, 0, Math.PI * 2);
        ctx.fill();
      }
      const leaving = flags & 2;
      const alpha = (a.ghost ? 0.55 : 1) * (night ? 0.6 : 1) * (leaving ? 0.6 + 0.4 * Math.sin(t * 3) : 1);
      drawAvatar(ctx, a.spec, px, py, r, { t: t + id * 0.37, beat: flags & 1 ? tempo : tempo * 0.6, alpha, wave: leaving ? 1 : 0 });
      if (labels && P.Names > 0.5 && !a.ghost && !a.hidden && !(flags & 8) && a.spec.name) {
        ctx.font = `600 ${fontPx}px -apple-system, Helvetica, Arial, sans-serif`;
        ctx.textAlign = 'center';
        ctx.fillStyle = `rgba(255,255,255,${0.85 * alpha})`;
        ctx.fillText(a.spec.name, px, py + r * 2.1);
      }
    }

    // effects: sparks when two people meet, hearts when someone waves
    S.fx = S.fx.filter((f) => now - f.t0 < 2200);
    for (const f of S.fx) {
      const k = (now - f.t0) / 2200;
      if (f.kind === 'spark') {
        ctx.strokeStyle = `rgba(255,240,200,${1 - k})`;
        ctx.lineWidth = Math.max(1, u * 0.003);
        ctx.beginPath();
        ctx.arc(X(f.x), Y(f.y), k * u * 0.12, 0, Math.PI * 2);
        ctx.stroke();
      } else {
        const p = S.pos(f.id) || [f.x, f.y];
        for (let i = 0; i < 3; i++) {
          const kk = Math.max(0, k - i * 0.12);
          heart(ctx, X(p[0]) + Math.sin(kk * 9 + i) * r, Y(p[1]) - r * 1.5 - kk * u * 0.25, r * 0.55, f.color, 1 - kk);
        }
      }
    }

    // QR to join, bottom right of the wall
    if (P.Showqr > 0.5 && S.qr && (view === 'wall' || view === 'atlas')) {
      const s = 0.3 * sy;
      const qx = X(3.94) - s;
      const qy = Y(1.06) - s;
      ctx.fillStyle = '#fff';
      ctx.fillRect(qx - s * 0.06, qy - s * 0.06, s * 1.12, s * 1.12);
      ctx.drawImage(S.qr, qx, qy, s, s);
      ctx.font = `600 ${s * 0.11}px -apple-system, Helvetica, Arial, sans-serif`;
      ctx.textAlign = 'right';
      ctx.fillStyle = 'rgba(255,255,255,.85)';
      ctx.fillText('Scan to join the dance', qx - s * 0.12, qy + s * 0.55);
    }
    if (night) {
      ctx.fillStyle = 'rgba(0,0,20,.35)';
      ctx.fillRect(0, 0, W, H);
    }
    ctx.restore();
  };

  return S;
}

function heart(ctx, x, y, s, color, alpha) {
  ctx.save();
  ctx.globalAlpha = Math.max(0, alpha);
  ctx.fillStyle = color || '#ff4fa3';
  ctx.translate(x, y);
  ctx.beginPath();
  ctx.moveTo(0, s * 0.35);
  ctx.bezierCurveTo(-s, -s * 0.3, -s * 0.4, -s, 0, -s * 0.45);
  ctx.bezierCurveTo(s * 0.4, -s, s, -s * 0.3, 0, s * 0.35);
  ctx.fill();
  ctx.restore();
}

export function fit(canvas, maxDpr = 2) {
  const dpr = Math.min(window.devicePixelRatio || 1, maxDpr);
  const w = Math.round(canvas.clientWidth * dpr);
  const h = Math.round(canvas.clientHeight * dpr);
  if (canvas.width !== w || canvas.height !== h) (canvas.width = w), (canvas.height = h);
  return [w, h];
}
