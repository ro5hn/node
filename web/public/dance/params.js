// Idea 2 ("Human beings"): settings shared by the server, the screens and the console.
export const PARAMS = [
  { key: 'Tempo', label: 'Tempo', min: 0, max: 2, def: 1 },
  { key: 'Stickiness', label: 'Stickiness (how long people stay)', min: 0, max: 1, def: 0.5 },
  { key: 'Minloop', label: 'People needed to close a loop', min: 2, max: 5, def: 3, int: true },
  { key: 'Maxcircle', label: 'Max circle size', min: 2, max: 12, def: 6, int: true },
  { key: 'Ghosts', label: 'Ghost dancers when the room is empty', min: 0, max: 60, def: 24, int: true },
  { key: 'Style', label: 'Look', min: 0, max: 5, def: 5, int: true, choices: ['Characters', 'Constellation', 'Node people', 'Cut-outs', 'Light trails', 'Haring merge'] },
  { key: 'Threads', label: 'Show threads', toggle: true, def: 1 },
  { key: 'Names', label: 'Show names', toggle: true, def: 1 },
  { key: 'Showqr', label: 'Show QR code on the wall', toggle: true, def: 1 },
  { key: 'Night', label: 'Night (dim and slow)', toggle: true, def: 0 },
  { key: 'Pause', label: 'Pause', toggle: true, def: 0 },
  { key: 'Volume', label: 'Sound volume', min: 0, max: 1, def: 0.4 },
];

const BY_KEY = Object.fromEntries(PARAMS.map((p) => [p.key, p]));

export function defaults() {
  return Object.fromEntries(PARAMS.map((p) => [p.key, p.def]));
}

export function clampParam(key, value) {
  const p = BY_KEY[key];
  const v = typeof value === 'number' ? value : typeof value === 'string' ? Number(value) : NaN;
  if (!p || !Number.isFinite(v)) return undefined;
  if (p.toggle) return v > 0.5 ? 1 : 0;
  const c = Math.min(p.max, Math.max(p.min, v));
  return p.int ? Math.round(c) : c;
}
