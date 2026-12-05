// Shared by the server, the surfaces and the god-mode panel. Keys match the TouchDesigner
// parameter names (and its OSC addresses), so presets carry over between the two versions.
export const PARAMS = [
  { key: 'Feed', label: 'Nutrients', min: 0.01, max: 0.1, def: 0.0545, group: 'god' },
  { key: 'Kill', label: 'Decay', min: 0.045, max: 0.07, def: 0.062, group: 'god' },
  { key: 'Mutation', label: 'Mutation', min: 0, max: 1, def: 0.4, group: 'god' },
  { key: 'Viscosity', label: 'Viscosity', min: 0, max: 1, def: 0.2, group: 'god' },
  { key: 'Gravity', label: 'Gravity (pools to wall)', min: 0, max: 1, def: 0.5, group: 'god' },
  { key: 'Swirl', label: 'Swirl', min: 0, max: 1, def: 0.5, group: 'god' },
  { key: 'Bridge', label: 'Bridge (pool 1 to pool 2)', min: 0, max: 1, def: 0, group: 'god' },
  { key: 'Speed', label: 'Speed', min: 0, max: 1, def: 1, group: 'god' },
  { key: 'Look', label: 'Look', min: 0, max: 3, def: 0, choices: ['Deep sea', 'Petri dish', 'Risograph', 'Oil slick'], group: 'god' },
  { key: 'Hue', label: 'Hue shift', min: 0, max: 1, def: 0, group: 'god' },
  { key: 'Pause', label: 'Pause', toggle: true, def: 0, group: 'god' },
  { key: 'Audiogain', label: 'Audio gain', min: 0, max: 40, def: 8, group: 'inputs' },
  { key: 'Audioseed', label: 'Audio to nutrients', min: 0, max: 1, def: 0.6, group: 'inputs' },
  { key: 'Camseed', label: 'Camera to new growth', toggle: true, def: 1, group: 'inputs' },
  { key: 'Camthresh', label: 'Camera threshold', min: 0, max: 1, def: 0.6, group: 'inputs' },
  { key: 'Showinputs', label: 'Show input square', toggle: true, def: 0, group: 'inputs' },
  { key: 'Autofeed', label: 'Feed pools when no input', toggle: true, def: 1, group: 'inputs' },
  { key: 'Mirror', label: 'Mirror cameras', toggle: true, def: 1, group: 'inputs' },
  { key: 'Volume', label: 'Drone volume', min: 0, max: 1, def: 0.3, group: 'inputs' },
];

const BY_KEY = Object.fromEntries(PARAMS.map((p) => [p.key, p]));

export function defaults() {
  return Object.fromEntries(PARAMS.map((p) => [p.key, p.def]));
}

// Returns the clamped value, or undefined for unknown keys / non-numbers.
export function clampParam(key, value) {
  const p = BY_KEY[key];
  const v = Number(value);
  if (!p || !Number.isFinite(v)) return undefined;
  if (p.toggle) return v > 0.5 ? 1 : 0;
  if (p.choices) return Math.min(p.max, Math.max(p.min, Math.round(v)));
  return Math.min(p.max, Math.max(p.min, v));
}
