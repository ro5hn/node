// Idea 2 world, simulated once on the server so every screen shows the same people.
// World is 4 x 2 units (y up): wall y 1..2, pool 1 x .5..1.5 / y 0..1, pool 2 x 2.5..3.5 / y 0..1.
import { randomAvatar } from '../public/dance/avatar.js';

const M = 0.06;                  // keep bodies this far from the edges
const SPACING = 0.2;             // arc length per person in a circle
const MEET = 0.13;               // how close two people must be to connect
const MAX_THREADS = 800;
// gathering spots in the pools; circles that form on the wall walk down to a free one
const SLOTS = [1, 3].flatMap((cx) => [[cx - 0.22, 0.72], [cx + 0.22, 0.72], [cx - 0.22, 0.28], [cx + 0.22, 0.28]]);
const RECTS = [[0, 1, 4, 2], [0.5, 0, 1.5, 1], [2.5, 0, 3.5, 1]];   // x0, y0, x1, y1

export function confine(x, y, m = M) {
  let best = null;
  let bd = Infinity;
  RECTS.forEach(([x0, y0, x1, y1], i) => {
    // rects share the y = 1 edge, so only shrink the outer edges
    const lo = i === 0 ? y0 : y0 + m;
    const hi = i === 0 ? y1 - m : y1;
    const cx = Math.min(x1 - m, Math.max(x0 + m, x));
    const cy = Math.min(hi, Math.max(lo, y));
    const d = (cx - x) ** 2 + (cy - y) ** 2;
    if (d < bd) (bd = d), (best = [cx, cy]);
  });
  return best;
}

function randomSpot(rand) {
  for (;;) {
    const x = rand() * 4;
    const y = rand() * 2;
    const [cx, cy] = confine(x, y);
    if (cx === x && cy === y) return [x, y];
  }
}

export class World {
  constructor(params, rand = Math.random) {
    this.P = params;
    this.rand = rand;
    this.t = 0;
    this.nextId = 1;
    this.agents = new Map();
    this.circles = new Map();
    this.threads = [];           // [a, b]
    this.pairs = new Set();
    this.anchors = new Map();    // id -> [x, y] of people who left (their threads stay)
    this.events = [];            // drained by the hub: add, del, thread, wave, clear
    this.ghostTimer = 0;
  }

  humans() {
    let n = 0;
    for (const a of this.agents.values()) if (!a.ghost && !a.leaving) n++;
    return n;
  }

  add(spec, { ghost = false } = {}) {
    const id = this.nextId++;
    const x = M + this.rand() * (4 - 2 * M);
    const a = {
      id, spec, ghost, x, y: 2 - M, vx: 0, vy: -0.5, heading: -Math.PI / 2 + (this.rand() - 0.5),
      circle: null, restless: this.rand() * 0.5, cooldown: 1.5, lastCircle: null, lastLeft: -99,
      holdUntil: 0, leaving: 0, partner: null, highlight: 0, hiddenName: false, met: 0,
    };
    this.agents.set(id, a);
    this.events.push({ type: 'add', id, spec, ghost });
    return a;
  }

  // Starts the goodbye; the person is removed a few seconds later.
  leave(id) {
    const a = this.agents.get(id);
    if (!a || a.leaving) return;
    this._leaveCircle(a, 0);
    a.leaving = 3;
  }

  _remove(a) {
    this._leaveCircle(a, 0);
    this.agents.delete(a.id);
    this.anchors.set(a.id, [a.x, a.y]);
    this.events.push({ type: 'del', id: a.id, x: a.x, y: a.y });
  }

  // ---- phone actions ----
  reach(id) {
    const a = this.agents.get(id);
    if (!a || a.leaving) return;
    if (a.circle) this._leaveCircle(a, 2);
    else a.cooldown = 0;
    a.holdUntil = 0;
  }
  hold(id) {
    const a = this.agents.get(id);
    if (a) (a.holdUntil = this.t + 60), (a.restless = 0);
  }
  wave(id) {
    if (this.agents.has(id)) this.events.push({ type: 'wave', id });
  }

  // ---- console events ----
  scatter() {
    for (const a of this.agents.values()) this._leaveCircle(a, 4);
  }
  gather() {
    for (const a of this.agents.values()) this._leaveCircle(a, 0);
    const list = [...this.agents.values()].filter((a) => !a.leaving);
    if (list.length < 2) return;
    const c = this._newCircle(2, 1.5);
    c.big = true;
    list.sort((p, q) => Math.atan2(p.y - 1.5, p.x - 2) - Math.atan2(q.y - 1.5, q.x - 2));
    for (const a of list) this._join(a, c, false);
    for (const a of list) (a.holdUntil = this.t + 15), (a.restless = 0);
  }
  spotlight() {
    const list = [...this.agents.values()].filter((a) => !a.leaving && !a.partner);
    const humans = list.filter((a) => !a.ghost);
    const pool = humans.length >= 2 ? humans : list;
    if (pool.length < 2) return;
    const a = pool[Math.floor(this.rand() * pool.length)];
    const others = pool.filter((b) => b !== a && (!a.circle || b.circle !== a.circle));
    if (!others.length) return;
    const b = others[Math.floor(this.rand() * others.length)];
    for (const [p, q] of [[a, b], [b, a]]) {
      this._leaveCircle(p, 0);
      p.partner = q.id;
      p.highlight = 25;
      p.cooldown = 0;
    }
  }
  clearThreads() {
    this.threads = [];
    this.pairs.clear();
    this.anchors.clear();
    this.events.push({ type: 'clear' });
  }
  moderate(id, action) {
    const a = this.agents.get(id);
    if (!a) return;
    if (action === 'remove') this.leave(id);
    else if (action === 'hideName') a.hiddenName = true;
  }

  // ---- circles ----
  _newCircle(x, y) {
    const id = this.nextId++;
    const c = { id, x, y, members: [], born: this.t, wh: this.rand() * Math.PI * 2, phase: this.rand() * Math.PI * 2, dir: this.rand() < 0.5 ? -1 : 1, vx: 0, vy: 0, big: false };
    this.circles.set(id, c);
    return c;
  }

  isOpen(c) {
    return !c.big && c.members.length < Math.min(this.P.Minloop, this.P.Maxcircle);
  }

  radius(c) {
    return Math.min(0.42, Math.max(0.09, (c.members.length * SPACING) / (Math.PI * 2)));
  }

  _join(a, c, connect = true) {
    // insert where the person already is around the ring, so nobody crosses through the middle
    const ang = Math.atan2(a.y - c.y, a.x - c.x) - c.phase;
    const n = c.members.length;
    let at = n;
    if (n >= 2) {
      const slot = ((((ang / (Math.PI * 2)) % 1) + 1) % 1) * n;
      at = Math.ceil(slot) % (n + 1);
    }
    c.members.splice(at, 0, a.id);
    if (connect && c.members.length === Math.min(this.P.Minloop, this.P.Maxcircle) && !c.big) this.events.push({ type: 'loop', x: c.x, y: c.y, n: c.members.length });
    a.circle = c.id;
    a.restless = 0;
    a.partner = null;
    if (!connect) return;
    for (const id of c.members) if (id !== a.id) this._connect(a.id, id);
  }

  _connect(p, q) {
    const key = p < q ? `${p}-${q}` : `${q}-${p}`;
    if (this.pairs.has(key)) return;
    this.pairs.add(key);
    this.threads.push([p, q]);
    if (this.threads.length > MAX_THREADS) {
      const [a, b] = this.threads.shift();
      this.pairs.delete(a < b ? `${a}-${b}` : `${b}-${a}`);
    }
    for (const id of [p, q]) {
      const ag = this.agents.get(id);
      if (ag) ag.met++;
    }
    this.events.push({ type: 'thread', a: p, b: q });
  }

  _leaveCircle(a, cooldown) {
    if (!a.circle) return;
    const c = this.circles.get(a.circle);
    a.circle = null;
    a.cooldown = cooldown;
    a.lastLeft = this.t;
    if (!c) return;
    a.lastCircle = c.id;
    c.members = c.members.filter((id) => id !== a.id);
    const out = Math.atan2(a.y - c.y, a.x - c.x);
    a.heading = out;
    a.vx += Math.cos(out) * 0.35;
    a.vy += Math.sin(out) * 0.35;
    if (c.members.length < 2) {
      this.circles.delete(c.id);
      for (const id of c.members) {
        const b = this.agents.get(id);
        if (b) (b.circle = null), (b.cooldown = 1), (b.lastCircle = c.id), (b.lastLeft = this.t);
      }
    }
  }

  _ghosts(dt) {
    this.ghostTimer -= dt;
    if (this.ghostTimer > 0) return;
    this.ghostTimer = 0.8;
    const ghosts = [...this.agents.values()].filter((a) => a.ghost && !a.leaving);
    const want = Math.max(0, Math.round(this.P.Ghosts - this.humans()));
    if (ghosts.length < want) this.add(randomAvatar(this.rand), { ghost: true });
    else if (ghosts.length > want) {
      const g = ghosts.find((a) => !a.circle) || ghosts[0];
      this.leave(g.id);
    }
  }

  step(dt) {
    const P = this.P;
    if (P.Pause > 0.5) return;
    this.t += dt;
    this._ghosts(dt);
    const tempo = P.Tempo * (P.Night > 0.5 ? 0.4 : 1);
    const agents = [...this.agents.values()];

    // circles: spin, drift, keep apart, stay inside the space
    const circles = [...this.circles.values()];
    for (const c of circles) {
      const open = this.isOpen(c);
      if (open) {
        c.slot = undefined;
        if (!c.openSince) c.openSince = this.t;
        if (this.t - c.openSince > 30 && !c.members.some((id) => this.agents.get(id)?.holdUntil > this.t)) {
          for (const id of [...c.members]) { const g = this.agents.get(id); if (g) this._leaveCircle(g, 3); }
          continue;
        }
        c.wh += (this.rand() - 0.5) * 2 * dt;
        c.x += Math.cos(c.wh) * 0.05 * tempo * dt;
        c.y += Math.sin(c.wh) * 0.05 * tempo * dt;
      } else c.openSince = 0;
      if (!open && (c.slot === undefined || (c.slot < 0 && Math.floor(this.t) !== Math.floor(this.t - dt))) && !c.big) {
        const taken = new Set(circles.filter((o) => o !== c).map((o) => o.slot));
        let bd = Infinity;
        c.slot = -1;
        SLOTS.forEach(([sx, sy], i) => {
          const d = (sx - c.x) ** 2 + (sy - c.y) ** 2;
          if (!taken.has(i) && d < bd) (bd = d), (c.slot = i);
        });
      }
      if (c.slot >= 0) {
        const [sx, sy] = SLOTS[c.slot];
        const dx = sx - c.x;
        const dy = sy - c.y;
        const d = Math.hypot(dx, dy);
        if (d > 0.01) {
          const sp = Math.min(d, 0.12 * tempo * dt);
          c.x += (dx / d) * sp;
          c.y += (dy / d) * sp;
        }
      }
      const n = c.members.length;
      if (n > 2 && Math.floor(this.t) !== Math.floor(this.t - dt)) {
        // keep hands in ring order (no lines across the middle)
        const ang = (id) => {
          const g = this.agents.get(id);
          return g ? (((Math.atan2(g.y - c.y, g.x - c.x) - c.phase) % (Math.PI * 2)) + Math.PI * 2) % (Math.PI * 2) : 0;
        };
        c.members.sort((p, q) => ang(p) - ang(q));
      }
      c.phase += dt * c.dir * tempo * 0.7 / (1 + 0.08 * n);
      const R = this.radius(c);
      c.vx += (this.rand() - 0.5) * 0.04 * dt * 10 - c.vx * dt;
      c.vy += (this.rand() - 0.5) * 0.04 * dt * 10 - c.vy * dt;
      for (const o of circles) {
        if (o === c) continue;
        const dx = c.x - o.x;
        const dy = c.y - o.y;
        const d = Math.hypot(dx, dy) || 1e-3;
        const min = R + this.radius(o) + 0.12;
        if (d < min) (c.vx += (dx / d) * (min - d) * dt * 4), (c.vy += (dy / d) * (min - d) * dt * 4);
      }
      c.x += c.vx * dt * 0.3;
      c.y += c.vy * dt * 0.3;
      [c.x, c.y] = confine(c.x, c.y, M + Math.min(R, 0.42));
      if (c.big && this.t > 0 && c.members.length < 2) this.circles.delete(c.id);
    }

    // graph cellular automaton: people are cells, loop-mates are neighbours. Cyclic rule
    // (plain -> stripes -> dots -> plain): a neighbour one step ahead passes on its fill and a patch of its colour.
    if (Math.floor(this.t / 3) !== Math.floor((this.t - dt) / 3)) {
      const next = [];
      for (const c of this.circles.values()) {
        if (c.big || this.isOpen(c)) continue;
        const n = c.members.length;
        c.members.forEach((id, i) => {
          const a = this.agents.get(id);
          if (!a) return;
          const f = a.spec.fill ?? 0;
          for (const j of [i - 1 + n, i + 1]) {
            const b = this.agents.get(c.members[j % n]);
            if (b && b !== a && (b.spec.fill ?? 0) === (f + 1) % 3) {
              next.push([a, b.spec.fill, b.spec.color]);
              break;
            }
          }
        });
      }
      // time alone on the wall changes people too, so the room never settles on one pattern
      for (const a of this.agents.values()) if (!a.circle && !a.leaving && this.rand() < 0.08) next.push([a, ((a.spec.fill ?? 0) + 1) % 3, a.spec.patch]);
      for (const [a, fill, patch] of next) {
        a.spec = { ...a.spec, fill, patch };
        this.events.push({ type: 'spec', id: a.id, spec: a.spec });
      }
    }

    for (const a of agents) {
      if (a.leaving) {
        a.leaving -= dt;
        a.vx *= 0.9;
        a.vy *= 0.9;
        if (a.leaving <= 0) this._remove(a);
        continue;
      }
      a.cooldown = Math.max(0, a.cooldown - dt);
      a.highlight = Math.max(0, a.highlight - dt);
      if (!a.highlight && a.partner) a.partner = null;
      let tx;
      let ty;
      const c = a.circle && this.circles.get(a.circle);
      if (c) {
        const i = c.members.indexOf(a.id);
        const n = c.members.length;
        const R = this.radius(c);
        const ang = c.phase + (i / n) * Math.PI * 2;
        tx = c.x + Math.cos(ang) * R;
        ty = c.y + Math.sin(ang) * R;
        const k = 10;
        a.vx += ((tx - a.x) * k - a.vx * 2 * Math.sqrt(k)) * dt;
        a.vy += ((ty - a.y) * k - a.vy * 2 * Math.sqrt(k)) * dt;
        if (this.isOpen(c)) {
          // waiting for more people to close the loop
        } else if (this.t >= a.holdUntil && !c.big) {
          const rate = (0.015 + 0.06 * (1 - P.Stickiness)) * (0.4 + 1.2 * a.spec.personality);
          a.restless += dt * rate * (0.5 + this.rand());
          if (a.restless > 1) this._leaveCircle(a, 6 + this.rand() * 6);
        } else if (c.big && this.t >= a.holdUntil) {
          a.restless += dt * 0.08 * (0.5 + this.rand());
          if (a.restless > 1) this._leaveCircle(a, 6 + this.rand() * 6);
        }
      } else {
        // wander, drifting toward the nearest person or circle that would have them
        let seek = null;
        let sd = 1.2;
        const partner = a.partner && this.agents.get(a.partner);
        if (partner) seek = partner;
        else if (a.cooldown <= 0) {
          for (const b of agents) {
            if (b === a || b.leaving || b.partner) continue;
            if (b.circle) {
              const bc = this.circles.get(b.circle);
              if (!bc || bc.members.length >= P.Maxcircle || bc.big) continue;
              if (bc.id === a.lastCircle && this.t - a.lastLeft < 15) continue;
            } else if (b.cooldown > 0) continue;
            let d = Math.hypot(b.x - a.x, b.y - a.y);
            if (b.circle && this.isOpen(this.circles.get(b.circle))) d *= 0.5;
            if (d < sd) (sd = d), (seek = b);
          }
        }
        if (seek) {
          // pools only connect through the wall: head up first when the other person is in the other pool
          const crossing = a.y < 1 && seek.y < 1 && Math.abs(seek.x - a.x) > 1;
          const want = crossing ? Math.atan2(1.25 - a.y, 0) : Math.atan2(seek.y - a.y, seek.x - a.x);
          let diff = want - a.heading;
          diff = Math.atan2(Math.sin(diff), Math.cos(diff));
          a.heading += diff * Math.min(1, dt * (partner ? 4 : 1.2));
          const d = Math.hypot(seek.x - a.x, seek.y - a.y);
          if (d < MEET) {
            const sc = seek.circle && this.circles.get(seek.circle);
            if (sc) {
              this._join(a, sc);
              if (partner) (a.matchedWith = seek.id), (seek.matchedWith = a.id), (a.matchedAt = seek.matchedAt = this.t);
            }
            else {
              const nc = this._newCircle((a.x + seek.x) / 2, (a.y + seek.y) / 2);
              this._join(seek, nc);
              this._join(a, nc);
              if (partner) {
                a.highlight = seek.highlight = 4;
                a.matchedWith = seek.id;
                seek.matchedWith = a.id;
                a.matchedAt = seek.matchedAt = this.t;
              }
            }
            continue;
          }
        }
        if (!seek && a.y < 1) {
          // drift back out into the open space between gatherings
          let diff = Math.PI / 2 - a.heading;
          diff = Math.atan2(Math.sin(diff), Math.cos(diff));
          a.heading += diff * dt * 0.8;
        }
        a.heading += (this.rand() - 0.5) * 3 * dt;
        const sp = (partner ? 0.45 : 0.22) * (0.5 + 0.5 * Math.min(tempo, 1.5));
        a.vx += (Math.cos(a.heading) * sp - a.vx) * dt * 2;
        a.vy += (Math.sin(a.heading) * sp - a.vy) * dt * 2;
      }
    }

    // personal space
    for (let i = 0; i < agents.length; i++) {
      for (let j = i + 1; j < agents.length; j++) {
        const p = agents[i];
        const q = agents[j];
        const dx = p.x - q.x;
        const dy = p.y - q.y;
        const d2 = dx * dx + dy * dy;
        if (d2 > 0.0049 || d2 === 0) continue;
        const d = Math.sqrt(d2);
        const f = ((0.07 - d) / d) * dt * 6;
        p.vx += dx * f;
        p.vy += dy * f;
        q.vx -= dx * f;
        q.vy -= dy * f;
      }
    }

    for (const a of agents) {
      if (!this.agents.has(a.id)) continue;
      a.x += a.vx * dt;
      a.y += a.vy * dt;
      const [cx, cy] = confine(a.x, a.y);
      if (cx !== a.x || cy !== a.y) {
        if (!a.circle) a.heading = Math.atan2(cy - a.y, cx - a.x) + (this.rand() - 0.5);
        if (cx !== a.x) a.vx *= -0.3;
        if (cy !== a.y) a.vy *= -0.3;
        a.x = cx;
        a.y = cy;
      }
    }
  }

  // Compact snapshot for the screens: a = [id, x, y, flags]..., c = [[x, y, R, ...memberIds]...]
  frame() {
    const a = [];
    for (const g of this.agents.values()) {
      const flags = (g.circle ? 1 : 0) | (g.leaving ? 2 : 0) | (g.highlight > 0 ? 4 : 0) | (g.hiddenName ? 8 : 0) | (g.ghost ? 16 : 0);
      a.push(g.id, +g.x.toFixed(4), +g.y.toFixed(4), flags);
    }
    const c = [];
    // R < 0 marks an open chain still waiting to close its loop
    for (const k of this.circles.values()) c.push([+k.x.toFixed(4), +k.y.toFixed(4), +(this.radius(k) * (this.isOpen(k) ? -1 : 1)).toFixed(4), ...k.members]);
    return { type: 'f', t: +this.t.toFixed(2), a, c };
  }
}
