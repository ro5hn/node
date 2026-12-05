// Avatar options and drawing. Imported by the server (options only) and every page that draws people.
export const SHAPES = ['circle', 'triangle', 'square', 'star', 'blob'];
export const COLORS = ['#ff5a5f', '#ff9f1c', '#ffd23f', '#7bd389', '#2ec4b6', '#3a86ff', '#8338ec', '#ff4fa3', '#f4f1de', '#9ef01a'];
export const FACES = ['happy', 'sleepy', 'surprised', 'cool'];
export const ACCS = ['none', 'hat', 'halo', 'antennae', 'bow'];
export const NAME_MAX = 10;

export function cleanName(s) {
  if (typeof s !== 'string') return '';
  return s.normalize('NFKC').replace(/[^\p{L}\p{N} .'-]/gu, '').replace(/\s+/g, ' ').trim().slice(0, NAME_MAX);
}

// Returns a valid avatar spec from untrusted input (missing or bad fields get defaults).
export function cleanAvatar(a) {
  a = a && typeof a === 'object' ? a : {};
  const pick = (list, v) => (list.includes(v) ? v : list[0]);
  const ci = Number.isInteger(a.color) && a.color >= 0 && a.color < COLORS.length ? a.color : 0;
  const pers = typeof a.personality === 'number' ? a.personality : NaN;
  return {
    shape: pick(SHAPES, a.shape),
    color: ci,
    face: pick(FACES, a.face),
    acc: pick(ACCS, a.acc),
    name: cleanName(a.name),
    personality: Number.isFinite(pers) ? Math.min(1, Math.max(0, pers)) : 0.5,
  };
}

// the variety we hand out: flat Haring colours, three builds, three dance moves, three body fills
export const HARING = [0, 2, 5, 3, 7, 1];
export const BUILDS = ['tall', 'stocky', 'average'];
export const MOVES = ['arms up', 'side-step', 'bounce'];
export const FILLS = ['plain', 'stripes', 'dots'];

export function randomAvatar(rand = Math.random) {
  const r = (list) => list[Math.floor(rand() * list.length)];
  const i = (n) => Math.floor(rand() * n);
  return {
    shape: r(SHAPES), color: r(HARING), face: r(FACES), acc: rand() < 0.5 ? 'none' : r(ACCS), name: '', personality: rand(),
    build: i(BUILDS.length), move: i(MOVES.length), fill: i(FILLS.length), head: Math.round((0.85 + rand() * 0.3) * 100) / 100,
  };
}

function shapePath(ctx, shape, r) {
  ctx.beginPath();
  if (shape === 'circle') ctx.arc(0, 0, r, 0, Math.PI * 2);
  else if (shape === 'square') ctx.roundRect(-r * 0.9, -r * 0.9, r * 1.8, r * 1.8, r * 0.35);
  else if (shape === 'triangle') {
    ctx.moveTo(0, -r * 1.1);
    ctx.lineTo(r * 1.05, r * 0.8);
    ctx.lineTo(-r * 1.05, r * 0.8);
    ctx.closePath();
  } else if (shape === 'star') {
    for (let i = 0; i < 10; i++) {
      const a = -Math.PI / 2 + (i * Math.PI) / 5;
      const rr = i % 2 ? r * 0.55 : r * 1.12;
      ctx.lineTo(Math.cos(a) * rr, Math.sin(a) * rr);
    }
    ctx.closePath();
  } else {
    for (let i = 0; i <= 24; i++) {
      const a = (i / 24) * Math.PI * 2;
      const rr = r * (1 + 0.12 * Math.sin(a * 3) + 0.06 * Math.cos(a * 5));
      ctx.lineTo(Math.cos(a) * rr, Math.sin(a) * rr);
    }
    ctx.closePath();
  }
}

function face(ctx, kind, r) {
  ctx.fillStyle = '#111';
  ctx.strokeStyle = '#111';
  ctx.lineWidth = r * 0.09;
  ctx.lineCap = 'round';
  const ey = -r * 0.12;
  const ex = r * 0.32;
  if (kind === 'cool') {
    ctx.beginPath();
    ctx.roundRect(-r * 0.62, ey - r * 0.16, r * 1.24, r * 0.3, r * 0.12);
    ctx.fill();
  } else if (kind === 'sleepy') {
    for (const s of [-1, 1]) {
      ctx.beginPath();
      ctx.arc(s * ex, ey - r * 0.04, r * 0.12, 0.15 * Math.PI, 0.85 * Math.PI);
      ctx.stroke();
    }
  } else {
    const er = kind === 'surprised' ? r * 0.15 : r * 0.1;
    for (const s of [-1, 1]) {
      ctx.beginPath();
      ctx.arc(s * ex, ey, er, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.beginPath();
  if (kind === 'surprised') ctx.arc(0, r * 0.32, r * 0.13, 0, Math.PI * 2), ctx.stroke();
  else if (kind === 'sleepy') ctx.moveTo(-r * 0.12, r * 0.32), ctx.lineTo(r * 0.12, r * 0.32), ctx.stroke();
  else if (kind === 'cool') ctx.moveTo(-r * 0.25, r * 0.3), ctx.quadraticCurveTo(r * 0.05, r * 0.42, r * 0.3, r * 0.22), ctx.stroke();
  else ctx.arc(0, r * 0.12, r * 0.3, 0.2 * Math.PI, 0.8 * Math.PI), ctx.stroke();
}

function accessory(ctx, kind, r, color) {
  ctx.lineCap = 'round';
  if (kind === 'hat') {
    ctx.fillStyle = '#16161d';
    ctx.fillRect(-r * 0.75, -r * 1.02, r * 1.5, r * 0.16);
    ctx.fillRect(-r * 0.45, -r * 1.55, r * 0.9, r * 0.6);
    ctx.fillStyle = color;
    ctx.fillRect(-r * 0.45, -r * 1.12, r * 0.9, r * 0.1);
  } else if (kind === 'halo') {
    ctx.strokeStyle = '#ffe680';
    ctx.lineWidth = r * 0.12;
    ctx.beginPath();
    ctx.ellipse(0, -r * 1.4, r * 0.55, r * 0.16, 0, 0, Math.PI * 2);
    ctx.stroke();
  } else if (kind === 'antennae') {
    ctx.strokeStyle = '#ddd';
    ctx.fillStyle = color;
    ctx.lineWidth = r * 0.08;
    for (const s of [-1, 1]) {
      ctx.beginPath();
      ctx.moveTo(s * r * 0.3, -r * 0.8);
      ctx.lineTo(s * r * 0.55, -r * 1.5);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(s * r * 0.55, -r * 1.5, r * 0.14, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (kind === 'bow') {
    ctx.fillStyle = '#ff4fa3';
    ctx.beginPath();
    ctx.moveTo(r * 0.35, -r * 0.95);
    ctx.lineTo(r * 0.0, -r * 1.25);
    ctx.lineTo(r * 0.05, -r * 0.7);
    ctx.closePath();
    ctx.moveTo(r * 0.35, -r * 0.95);
    ctx.lineTo(r * 0.75, -r * 1.25);
    ctx.lineTo(r * 0.7, -r * 0.7);
    ctx.closePath();
    ctx.fill();
  }
}

// Draws one person centred at (x, y) with body radius r (px). t = seconds, for the bounce.
export function drawAvatar(ctx, spec, x, y, r, { t = 0, alpha = 1, beat = 1, wave = 0 } = {}) {
  const color = COLORS[spec.color] || COLORS[0];
  const bounce = Math.sin(t * Math.PI * 2 * beat);
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.translate(x, y - Math.abs(bounce) * r * 0.25);
  ctx.rotate(bounce * 0.12 + wave * Math.sin(t * 14) * 0.3);
  ctx.scale(1 + bounce * bounce * 0.05, 1 - bounce * bounce * 0.05);
  shapePath(ctx, spec.shape, r);
  ctx.fillStyle = color;
  ctx.fill();
  ctx.lineWidth = r * 0.08;
  ctx.strokeStyle = 'rgba(255,255,255,.55)';
  ctx.stroke();
  face(ctx, spec.face, r);
  accessory(ctx, spec.acc, r, color);
  ctx.restore();
}
