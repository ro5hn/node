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
    else if (m.type === 'spec') {
      if (S.avatars.has(m.id)) S.avatars.get(m.id).spec = m.spec;
    } else if (m.type === 'add') S.avatars.set(m.id, { ...(S.avatars.get(m.id) || {}), spec: m.spec, ghost: m.ghost });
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
    } else if (m.type === 'loop') {
      S.fx.push({ kind: 'loop', x: m.x, y: m.y, t0: performance.now() });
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

  const STYLES = ['characters', 'graph', 'stick', 'cutout', 'trails', 'haring'];
  const forced = new URLSearchParams(location.search).get('style');
  let trail = null;
  const last = new Map();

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
    const style = STYLES.includes(forced) ? forced : STYLES[P.Style] || 'haring';
    const r = BODY * u;
    const rect = (k) => {
      const [a, b, c, d] = VIEWS[k];
      return [X(a), Y(d), (c - a) * sx, (d - b) * sy];
    };

    ctx.save();
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, W, H);
    background(ctx, style, rect, X, Y, u, sx);
    if (view === 'atlas') {
      ctx.strokeStyle = style === 'cutout' || style === 'haring' ? 'rgba(0,0,0,.25)' : 'rgba(255,255,255,.12)';
      ctx.lineWidth = 1;
      for (const k of ['wall', 'pool1', 'pool2']) {
        const [a, b, w, h] = rect(k);
        ctx.strokeRect(a + 0.5, b + 0.5, w - 1, h - 1);
      }
    }
    if (!S.cur) {
      ctx.restore();
      return;
    }

    // where everyone is, and who they hold hands with
    const pos = new Map();
    for (const id of S.cur.ag.keys()) pos.set(id, S.pos(id));
    const ring = new Map();
    for (const c of S.cur.circles) {
      const n = c.length - 3;
      const open = c[2] < 0;
      for (let i = 0; i < n; i++) {
        const left = i > 0 || !open ? c[3 + ((i - 1 + n) % n)] : 0;
        const right = i < n - 1 || !open ? c[3 + ((i + 1) % n)] : 0;
        ring.set(c[3 + i], { cx: c[0], cy: c[1], left: left !== c[3 + i] ? left : 0, right: right !== c[3 + i] ? right : 0, open });
      }
    }

    // light trails live on their own canvas that slowly fades
    if (style === 'trails') {
      if (!trail || trail.width !== W || trail.height !== H || trail.view !== view) {
        trail = Object.assign(document.createElement('canvas'), { width: W, height: H });
        trail.view = view;
        trail.n = 0;
        last.clear();
      }
      const tc = trail.getContext('2d');
      // fade in bigger, rarer steps: tiny alpha steps never reach zero in 8-bit and leave grey ghosts
      if (++trail.n % 4 === 0) {
        tc.globalCompositeOperation = 'destination-out';
        tc.fillStyle = `rgba(0,0,0,${night ? 0.14 : 0.07})`;
        tc.fillRect(0, 0, W, H);
      }
      tc.globalCompositeOperation = 'lighter';
      tc.lineCap = 'round';
      tc.lineWidth = Math.max(1, r * 0.14);
      for (const [id, p] of pos) {
        const a = S.avatars.get(id);
        const q = last.get(id);
        if (a && q && Math.hypot(q[0] - p[0], q[1] - p[1]) < 0.1) {
          tc.strokeStyle = COLORS[a.spec.color];
          tc.globalAlpha = a.ghost ? 0.35 : 0.8;
          tc.beginPath();
          tc.moveTo(X(q[0]), Y(q[1]));
          tc.lineTo(X(p[0]), Y(p[1]));
          tc.stroke();
        }
        last.set(id, p);
      }
      tc.globalAlpha = 1;
      ctx.drawImage(trail, 0, 0);
    } else if (trail) (trail = null), last.clear();

    // threads: everyone who has ever met
    if (P.Threads > 0.5) {
      ctx.globalCompositeOperation = style === 'cutout' || style === 'haring' ? 'source-over' : 'lighter';
      ctx.lineWidth = Math.max(1, u * (style === 'graph' ? 0.0018 : 0.0025));
      if (style === 'stick') ctx.setLineDash([u * 0.006, u * 0.008]);
      for (const [a, b] of S.threads) {
        const p = pos.get(a) || S.pos(a);
        const q = pos.get(b) || S.pos(b);
        if (!p || !q) continue;
        const sa = S.avatars.get(a)?.spec;
        ctx.strokeStyle = style === 'cutout' ? '#fff' : style === 'haring' ? '#111' : sa ? COLORS[sa.color] : '#888';
        ctx.globalAlpha = (night ? 0.5 : 1) * (style === 'graph' ? 0.2 : style === 'haring' ? 0.1 : style === 'cutout' ? 0.22 : style === 'trails' ? 0.06 : 0.14);
        ctx.beginPath();
        ctx.moveTo(X(p[0]), Y(p[1]));
        if (style === 'graph') ctx.lineTo(X(q[0]), Y(q[1]));
        else {
          const mx = (p[0] + q[0]) / 2;
          const my = (p[1] + q[1]) / 2 + Math.hypot(p[0] - q[0], p[1] - q[1]) * 0.15;
          ctx.quadraticCurveTo(X(mx), Y(my), X(q[0]), Y(q[1]));
        }
        ctx.stroke();
      }
      ctx.setLineDash([]);
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = 1;
    }

    // circles
    for (const c of S.cur.circles) {
      const [cx, cy] = c;
      const R = Math.abs(c[2]);
      const open = c[2] < 0;
      const ids = c.slice(3);
      const pts = ids.map((id) => pos.get(id)).filter((p) => p && p[2] & 1);
      if (style === 'characters' || style === 'cutout') {
        const g = ctx.createRadialGradient(X(cx), Y(cy), 0, X(cx), Y(cy), (R + 0.08) * u);
        const col = style === 'cutout' ? '255,250,230' : '255,220,170';
        g.addColorStop(0, `rgba(${col},${open ? 0.02 : 0.05 + 0.015 * ids.length})`);
        g.addColorStop(1, `rgba(${col},0)`);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(X(cx), Y(cy), (R + 0.08) * u, 0, Math.PI * 2);
        ctx.fill();
      }
      if (style === 'graph') {
        // a closed loop is a complete graph: everyone in it is connected to everyone
        ctx.globalCompositeOperation = 'lighter';
        if (!open) {
          ctx.strokeStyle = 'rgba(160,220,255,.16)';
          ctx.lineWidth = Math.max(1, u * 0.0015);
          ctx.beginPath();
          for (let i = 0; i < pts.length; i++) for (let j = i + 2; j < pts.length; j++) {
            if (i === 0 && j === pts.length - 1) continue;
            ctx.moveTo(X(pts[i][0]), Y(pts[i][1]));
            ctx.lineTo(X(pts[j][0]), Y(pts[j][1]));
          }
          ctx.stroke();
        }
        ctx.strokeStyle = open ? 'rgba(200,230,255,.45)' : 'rgba(210,240,255,.9)';
        ctx.lineWidth = Math.max(1.5, u * 0.0035);
        if (open) ctx.setLineDash([u * 0.01, u * 0.008]);
        ctx.beginPath();
        pts.forEach((p, i) => (i ? ctx.lineTo(X(p[0]), Y(p[1])) : ctx.moveTo(X(p[0]), Y(p[1]))));
        if (!open && pts.length > 2) ctx.closePath();
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.globalCompositeOperation = 'source-over';
      } else if (style === 'characters') {
        ctx.strokeStyle = 'rgba(255,240,220,.45)';
        ctx.lineWidth = Math.max(1.5, u * 0.004);
        ctx.beginPath();
        pts.forEach((p, i) => (i ? ctx.lineTo(X(p[0]), Y(p[1])) : ctx.moveTo(X(p[0]), Y(p[1]))));
        if (!open && pts.length > 2) ctx.closePath();
        ctx.stroke();
      } else if (style === 'trails' && !open) {
        ctx.strokeStyle = 'rgba(255,255,255,.08)';
        ctx.lineWidth = Math.max(1, u * 0.002);
        ctx.beginPath();
        ctx.arc(X(cx), Y(cy), R * u, 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    if (style === 'haring') haringScene(ctx, S, pos, ring, X, Y, r, t, tempo, night);

    // people
    const fontPx = Math.max(10, r * (style === 'graph' ? 0.6 : 0.75));
    for (const [id, p] of pos) {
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
      const color = COLORS[a.spec.color];
      const tt = t + id * 0.37;
      const beat = flags & 1 ? tempo : tempo * 0.6;
      ctx.save();
      ctx.globalAlpha = alpha;
      if (style === 'characters') drawAvatar(ctx, a.spec, px, py, r, { t: tt, beat, alpha, wave: leaving ? 1 : 0 });
      else if (style === 'graph') {
        const pulse = 1 + 0.12 * Math.sin(tt * Math.PI * 2 * beat);
        ctx.globalCompositeOperation = 'lighter';
        const g = ctx.createRadialGradient(px, py, 0, px, py, r * 1.6 * pulse);
        g.addColorStop(0, color);
        g.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = g;
        ctx.globalAlpha = alpha * 0.45;
        ctx.beginPath();
        ctx.arc(px, py, r * 1.6 * pulse, 0, Math.PI * 2);
        ctx.fill();
        ctx.globalAlpha = alpha;
        ctx.globalCompositeOperation = 'source-over';
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(px, py, r * 0.42, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = color;
        ctx.lineWidth = Math.max(1, r * 0.08);
        ctx.beginPath();
        ctx.arc(px, py, r * 0.75 * pulse, 0, Math.PI * 2);
        ctx.stroke();
      } else if (style === 'trails') {
        ctx.globalCompositeOperation = 'lighter';
        const g = ctx.createRadialGradient(px, py, 0, px, py, r * 0.9);
        g.addColorStop(0, '#fff');
        g.addColorStop(0.25, color);
        g.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(px, py, r * 0.9, 0, Math.PI * 2);
        ctx.fill();
      } else if (style !== 'haring') {
        const rg = ring.get(id);
        const hands = rg ? [rg.left, rg.right].map((n) => n && pos.get(n)).map((q) => q && [X(q[0]), Y(q[1])]) : [null, null];
        const up = rg ? Math.atan2(p[1] - rg.cy, p[0] - rg.cx) : Math.PI / 2;
        figure(ctx, style, px, py, r, up, hands, color, tt, beat, leaving);
      }
      ctx.restore();
      if (labels && P.Names > 0.5 && !a.ghost && !a.hidden && !(flags & 8) && a.spec.name) {
        ctx.font = style === 'graph' ? `${fontPx}px ui-monospace, Menlo, monospace` : `600 ${fontPx}px -apple-system, Helvetica, Arial, sans-serif`;
        ctx.textAlign = style === 'graph' ? 'left' : 'center';
        ctx.fillStyle = style === 'cutout' || style === 'haring' ? `rgba(20,20,30,${0.85 * alpha})` : `rgba(255,255,255,${0.85 * alpha})`;
        if (style === 'graph') ctx.fillText(a.spec.name, px + r * 1.0, py - r * 0.6);
        else ctx.fillText(a.spec.name, px, py + r * 2.3);
      }
    }

    // effects: sparks when two people meet, a ring when a loop closes, hearts when someone waves
    S.fx = S.fx.filter((f) => now - f.t0 < 2200);
    for (const f of S.fx) {
      const k = (now - f.t0) / 2200;
      if (f.kind === 'spark' || f.kind === 'loop') {
        ctx.strokeStyle = `${style === 'haring' ? 'rgba(20,20,20,' : 'rgba(255,240,200,'}${(1 - k) * (f.kind === 'loop' ? 1 : 0.7)})`;
        ctx.lineWidth = Math.max(1, u * (f.kind === 'loop' ? 0.006 : 0.003));
        ctx.beginPath();
        ctx.arc(X(f.x), Y(f.y), k * u * (f.kind === 'loop' ? 0.35 : 0.12), 0, Math.PI * 2);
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
      ctx.fillStyle = style === 'haring' ? 'rgba(20,20,30,.85)' : 'rgba(255,255,255,.85)';
      ctx.fillText('Scan to join the loop', qx - s * 0.12, qy + s * 0.55);
    }
    if (night) {
      ctx.fillStyle = 'rgba(0,0,20,.35)';
      ctx.fillRect(0, 0, W, H);
    }
    ctx.restore();
  };

  return S;
}

function background(ctx, style, rect, X, Y, u, sx) {
  const [wx, wy, ww, wh] = rect('wall');
  if (style === 'cutout') {
    // La Danse: blue sky wall, green ground pools
    ctx.fillStyle = '#2346a8';
    ctx.fillRect(wx, wy, ww, wh);
    for (const k of ['pool1', 'pool2']) {
      ctx.fillStyle = '#2e8b57';
      ctx.fillRect(...rect(k));
    }
    return;
  }
  if (style === 'trails') return;
  if (style === 'haring') {
    ctx.fillStyle = '#f3ead7';
    ctx.fillRect(wx, wy, ww, wh);
    ctx.fillStyle = '#f6dccf';
    ctx.fillRect(...rect('pool1'));
    ctx.fillStyle = '#d9ece4';
    ctx.fillRect(...rect('pool2'));
    return;
  }
  const top = { characters: '#04050d', graph: '#03040a', stick: '#0d0b09' }[style];
  const bot = { characters: '#0b0d1f', graph: '#070a14', stick: '#16120e' }[style];
  const wg = ctx.createLinearGradient(0, wy, 0, wy + wh);
  wg.addColorStop(0, top);
  wg.addColorStop(1, bot);
  ctx.fillStyle = wg;
  ctx.fillRect(wx, wy, ww, wh);
  for (const [k, inner, outer] of style === 'characters'
    ? [['pool1', '#22140f', '#07050a'], ['pool2', '#0f1a22', '#05070a']]
    : style === 'graph' ? [['pool1', '#0a1020', '#04060c'], ['pool2', '#0a1020', '#04060c']] : [['pool1', '#1d1712', '#0d0b09'], ['pool2', '#1d1712', '#0d0b09']]) {
    const [a, b, w, h] = rect(k);
    const g = ctx.createRadialGradient(a + w / 2, b + h / 2, 0, a + w / 2, b + h / 2, w * 0.75);
    g.addColorStop(0, inner);
    g.addColorStop(1, outer);
    ctx.fillStyle = g;
    ctx.fillRect(a, b, w, h);
  }
  if (style === 'graph') {
    ctx.fillStyle = 'rgba(140,180,255,.12)';
    const step = u * 0.05;
    const dot = Math.max(1, u * 0.002);
    for (const k of ['wall', 'pool1', 'pool2']) {
      const [a, b, w, h] = rect(k);
      for (let x = a + step / 2; x < a + w; x += step) for (let y = b + step / 2; y < b + h; y += step) ctx.fillRect(x, y, dot, dot);
    }
  }
}

// A person made of joints and limbs. `up` points away from the circle's centre, hands reach toward neighbours.
function joints(x, y, r, up, hands, t, beat, leaving, look = {}) {
  const ux = Math.cos(up);
  const uy = -Math.sin(up);
  const swing = Math.sin(t * Math.PI * 2 * beat);
  const [sa, ss] = [[1.15, 0.85], [0.88, 1.18], [1, 1]][look.build ?? 2] || [1, 1];
  const bob = look.move === 2 ? Math.abs(swing) * 0.22 : 0;
  const P = (along, side) => [x + ux * (along * sa + bob) * r - uy * side * ss * r, y + uy * (along * sa + bob) * r + ux * side * ss * r];
  const head = P(1.15, 0);
  const neck = P(0.7, 0);
  const hip = P(-0.15, 0);
  const shoulders = [P(0.6, -0.32), P(0.6, 0.32)];
  const feet = [P(-1.05, -0.45 - swing * 0.2), P(-1.05, 0.45 - swing * 0.2)];
  const knees = [P(-0.6, -0.3), P(-0.6, 0.3)];
  const handPts = shoulders.map((s, i) => {
    const target = hands[i];
    if (target) {
      // meet the neighbour halfway; arms stretch a little but not forever
      const mx = (target[0] + s[0]) / 2;
      const my = (target[1] + s[1]) / 2;
      const d = Math.hypot(mx - s[0], my - s[1]);
      const k = Math.min(1, (r * 2.4) / (d || 1));
      return [s[0] + (mx - s[0]) * k, s[1] + (my - s[1]) * k];
    }
    const side = i ? 1 : -1;
    if (leaving && i) return P(1.5 + 0.2 * Math.sin(t * 12), 0.6);
    if (look.move === 0) return P(1.5 + swing * side * 0.15, side * 0.75);
    if (look.move === 2) return P(0.35 - Math.abs(swing) * 0.3, side * 0.95);
    return P(0.1 + swing * side * 0.25, side * 0.85);
  });
  const limbs = [[neck, hip], [shoulders[0], shoulders[1]], [shoulders[0], handPts[0]], [shoulders[1], handPts[1]], [hip, knees[0]], [knees[0], feet[0]], [hip, knees[1]], [knees[1], feet[1]]];
  return { P, head, neck, hip, shoulders, handPts, knees, feet, limbs };
}

function figure(ctx, style, x, y, r, up, hands, color, t, beat, leaving) {
  const { P, head, neck, hip, shoulders, handPts, knees, feet, limbs } = joints(x, y, r, up, hands, t, beat, leaving);
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  if (style === 'cutout') {
    ctx.lineWidth = r * 0.42;
    ctx.beginPath();
    for (const [a, b] of limbs) ctx.moveTo(...a), ctx.lineTo(...b);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(...shoulders[0]);
    ctx.lineTo(...shoulders[1]);
    ctx.lineTo(...P(-0.2, 0.22));
    ctx.lineTo(...P(-0.2, -0.22));
    ctx.closePath();
    ctx.fill();
    ctx.beginPath();
    ctx.ellipse(head[0], head[1], r * 0.34, r * 0.4, -up + Math.PI / 2, 0, Math.PI * 2);
    ctx.fill();
    return;
  }
  ctx.lineWidth = Math.max(1, r * 0.11);
  ctx.beginPath();
  for (const [a, b] of limbs) ctx.moveTo(...a), ctx.lineTo(...b);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(head[0], head[1], r * 0.3, 0, Math.PI * 2);
  ctx.stroke();
  ctx.fillStyle = '#fff';
  for (const j of [neck, hip, ...shoulders, ...handPts, ...knees, ...feet]) {
    ctx.beginPath();
    ctx.arc(j[0], j[1], Math.max(1, r * 0.09), 0, Math.PI * 2);
    ctx.fill();
  }
}

// Haring / Dubuffet: chunky outlined people. A closed loop fuses into one outlined body with
// striped cells inside, eyes scattered over it, and motion marks around it.
function haringScene(ctx, S, pos, ring, X, Y, r, t, tempo, night) {
  for (const [k, L] of LIFE) if (t - L.seen > 5) LIFE.delete(k);
  const groups = [];
  const inRing = new Set();
  for (const c of S.cur.circles) {
    const ids = c.slice(3).filter((id) => pos.has(id) && S.avatars.has(id));
    ids.forEach((id) => inRing.add(id));
    if (ids.length) groups.push({ ids, c, open: c[2] < 0, key: [...c.slice(3)].sort((a, b) => a - b).reduce((a, b) => (a * 31 + b) % 1e9, 7) });
  }
  for (const id of pos.keys()) if (!inRing.has(id) && S.avatars.has(id)) groups.push({ ids: [id], solo: true, key: id });
  const lw = r * 0.46;
  const o = Math.max(2, r * 0.2);
  const beat = (t * tempo * 2) % 1;
  for (const g of groups) {
    const men = g.ids.map((id) => {
      const p = pos.get(id);
      const a = S.avatars.get(id);
      const rg = ring.get(id);
      const px = X(p[0]);
      const py = Y(p[1]);
      const hands = rg ? [rg.left, rg.right].map((n) => n && pos.get(n)).map((q) => q && [X(q[0]), Y(q[1])]) : [null, null];
      const up = rg ? Math.atan2(p[1] - rg.cy, p[0] - rg.cx) : Math.PI / 2;
      return { id, px, py, color: COLORS[a.spec.color], leaving: p[2] & 2, spec: a.spec, J: joints(px, py, r, up, hands, t + id * 0.37, p[2] & 1 ? tempo : tempo * 0.6, p[2] & 2, a.spec) };
    });
    const closed = !g.solo && !g.open && men.length > 2;
    const cx = closed ? X(g.c[0]) : 0;
    const cy = closed ? Y(g.c[1]) : 0;
    const hips = men.map((m) => m.J.neck);
    const body = (extra, colorOf, poly = true) => {
      if (closed && poly) {
        ctx.fillStyle = colorOf(null);
        ctx.strokeStyle = colorOf(null);
        ctx.lineWidth = extra * 2 + lw;
        ctx.lineJoin = 'round';
        ctx.beginPath();
        hips.forEach((h, i) => (i ? ctx.lineTo(...h) : ctx.moveTo(...h)));
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      }
      ctx.lineCap = 'round';
      for (const m of men) {
        ctx.strokeStyle = colorOf(m);
        ctx.fillStyle = colorOf(m);
        ctx.lineWidth = lw + extra * 2;
        ctx.beginPath();
        for (const [a, b] of m.J.limbs) ctx.moveTo(...a), ctx.lineTo(...b);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(m.J.head[0], m.J.head[1], r * 0.4 * (m.spec.head || 1) + extra, 0, Math.PI * 2);
        // the head carries a patch of colour picked up from someone in a loop
        if (!extra && m.spec.patch != null) ctx.fillStyle = COLORS[m.spec.patch];
        ctx.fill();
      }
    };
    // motion marks
    ctx.strokeStyle = '#111';
    ctx.lineCap = 'round';
    ctx.lineWidth = Math.max(1.5, r * 0.09);
    ctx.beginPath();
    if (closed) {
      const R = Math.max(...hips.map((h) => Math.hypot(h[0] - cx, h[1] - cy))) + r * 2.2;
      const n = 10 + men.length * 2;
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2 + (g.key % 7);
        const l = r * (0.5 + 0.35 * Math.sin(beat * Math.PI * 2 + i));
        ctx.moveTo(cx + Math.cos(a) * R, cy + Math.sin(a) * R);
        ctx.lineTo(cx + Math.cos(a) * (R + l), cy + Math.sin(a) * (R + l));
      }
    } else {
      for (const m of men) {
        const [hx, hy] = m.J.head;
        for (let i = -1; i <= 1; i++) for (const s of [-1, 1]) {
          const a = -Math.PI / 2 + s * (0.9 + i * 0.35);
          const R = r * (0.85 + 0.15 * Math.sin(beat * Math.PI * 2));
          ctx.moveTo(hx + Math.cos(a) * R, hy + Math.sin(a) * R);
          ctx.lineTo(hx + Math.cos(a) * (R + r * 0.4), hy + Math.sin(a) * (R + r * 0.4));
        }
      }
    }
    ctx.stroke();
    body(o, () => '#111');
    body(0, (m) => (m ? m.color : '#fff'));
    limbMarks(ctx, men, r);
    if (closed) {
      // Dubuffet cells: each person owns a wedge of the shared body
      for (let i = 0; i < men.length; i++) {
        const h = hips[i];
        const hp = hips[(i - 1 + men.length) % men.length];
        const hn = hips[(i + 1) % men.length];
        const cell = [[cx, cy], [(hp[0] + h[0]) / 2, (hp[1] + h[1]) / 2], h, [(hn[0] + h[0]) / 2, (hn[1] + h[1]) / 2]];
        ctx.save();
        ctx.beginPath();
        cell.forEach((p, k) => (k ? ctx.lineTo(...p) : ctx.moveTo(...p)));
        ctx.closePath();
        ctx.fillStyle = men[i].color;
        ctx.fill();
        ctx.clip();
        // a maze-growing Life grid runs inside the loop; each person's fill decides how their cell shows it
        const f = men[i].spec.fill ?? 0;
        if (f) {
          const G = lifeGrid(g.key, t);
          const R0 = Math.max(...hips.map((h) => Math.hypot(h[0] - cx, h[1] - cy))) + lw;
          const cs = (2 * R0) / LN;
          ctx.fillStyle = '#111';
          ctx.beginPath();
          for (let y = 0; y < LN; y++) for (let x = 0; x < LN; x++) {
            if (!G[y * LN + x]) continue;
            const px = cx - R0 + x * cs;
            const py = cy - R0 + y * cs;
            if (f === 1) ctx.rect(px, py + cs * 0.3, cs, cs * 0.4);
            else ctx.moveTo(px + cs * 0.8, py + cs / 2), ctx.arc(px + cs / 2, py + cs / 2, cs * 0.3, 0, Math.PI * 2);
          }
          ctx.fill();
        }
        ctx.restore();
      }
      ctx.strokeStyle = '#111';
      ctx.lineWidth = Math.max(1.5, r * 0.12);
      ctx.beginPath();
      for (let i = 0; i < men.length; i++) {
        const h = hips[i];
        const hn = hips[(i + 1) % men.length];
        ctx.moveTo(cx, cy);
        ctx.lineTo((hn[0] + h[0]) / 2, (hn[1] + h[1]) / 2);
      }
      ctx.stroke();
      // the shared limbs and heads sit on top, so the people still read as people
      body(0, (m) => (m ? m.color : '#fff'), false);
      limbMarks(ctx, men, r);
      // eyes end up wherever the merged body puts them
      for (let i = 0; i < men.length; i++) {
        const h = hips[i];
        const k = 0.35 + (((g.key * (i + 3)) % 40) / 100);
        eye(ctx, cx + (h[0] - cx) * k, cy + (h[1] - cy) * k, r * 0.32, t + i);
      }
    } else {
      // Haring figures are faceless; open chains get a single shared eye where hands meet
      if (men.length === 2) {
        const [a, b] = men.map((m) => m.J.neck);
        eye(ctx, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, r * 0.3, t);
      }
    }
  }
}

// Mazectric (B3/S1234) on a small torus, seeded from the loop's members, with a little noise so it never freezes
const LN = 14;
const LIFE = new Map();
function lifeGrid(key, t) {
  const gen = Math.floor(t * 5);
  let L = LIFE.get(key);
  if (!L) {
    let s = key >>> 0 || 1;
    const rnd = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
    const g = new Uint8Array(LN * LN);
    for (let i = 0; i < g.length; i++) g[i] = rnd() < 0.3 ? 1 : 0;
    L = { g, gen, rnd };
    LIFE.set(key, L);
  }
  L.seen = t;
  for (let k = Math.min(5, gen - L.gen); k > 0; k--) L.g = lifeStep(L.g, L.rnd);
  L.gen = gen;
  return L.g;
}
function lifeStep(g, rnd) {
  const n = new Uint8Array(g.length);
  for (let y = 0; y < LN; y++) for (let x = 0; x < LN; x++) {
    let k = 0;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) if (dx || dy) k += g[((y + dy + LN) % LN) * LN + ((x + dx + LN) % LN)];
    const i = y * LN + x;
    n[i] = g[i] ? (k >= 1 && k <= 4 ? 1 : 0) : k === 3 ? 1 : 0;
    if (rnd() < 0.003) n[i] ^= 1;
  }
  return n;
}

// stripes or dots along the limbs, from each figure's body fill
function limbMarks(ctx, men, r) {
  ctx.strokeStyle = '#111';
  ctx.fillStyle = '#111';
  ctx.lineWidth = Math.max(1, r * 0.08);
  for (const m of men) {
    const f = m.spec.fill;
    if (!f) continue;
    ctx.beginPath();
    for (const [a, b] of m.J.limbs) {
      const dx = b[0] - a[0];
      const dy = b[1] - a[1];
      const len = Math.hypot(dx, dy);
      if (len < r * 0.3) continue;
      const nx = (-dy / len) * r * 0.2;
      const ny = (dx / len) * r * 0.2;
      for (let k = r * 0.25; k < len - r * 0.1; k += r * 0.32) {
        const x = a[0] + (dx / len) * k;
        const y = a[1] + (dy / len) * k;
        if (f === 1) ctx.moveTo(x - nx, y - ny), ctx.lineTo(x + nx, y + ny);
        else ctx.moveTo(x + r * 0.06, y), ctx.arc(x, y, r * 0.06, 0, Math.PI * 2);
      }
    }
    if (f === 1) ctx.stroke();
    else ctx.fill();
  }
}

// one figure on its own, for the phone
export function drawFigure(ctx, spec, x, y, r, t) {
  const S = { cur: { circles: [] }, avatars: new Map([[1, { spec }]]) };
  haringScene(ctx, S, new Map([[1, [0, 0, 1]]]), new Map(), () => x, () => y, r, t, 1, false);
}

function eye(ctx, x, y, s, t) {
  const blink = Math.sin(t * 0.9) > 0.97 ? 0.15 : 1;
  ctx.fillStyle = '#fff';
  ctx.strokeStyle = '#111';
  ctx.lineWidth = Math.max(1, s * 0.25);
  ctx.beginPath();
  ctx.ellipse(x, y, s * 1.3, s * blink, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = '#111';
  ctx.beginPath();
  ctx.arc(x + Math.sin(t * 0.7) * s * 0.4, y, s * 0.5 * blink, 0, Math.PI * 2);
  ctx.fill();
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
