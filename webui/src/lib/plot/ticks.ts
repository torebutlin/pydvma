/**
 * Size-aware tick engine for the plot layer.
 *
 * An axis is described by its domain, length, tick font size and a label
 * measurer; the engine returns labelled major ticks, unlabelled minor lines
 * and the unit the numbers are printed in. All spacing is expressed in em of
 * the tick font (not pixels or points), so the on-screen plot (about 11.5 px)
 * and the print renderer (9 pt) make the same decisions, each at its own size
 * and with its own measurer. Pure functions: no DOM, no Svelte.
 *
 * This module implements linear axes (a log spec currently falls through to
 * the linear rule). Unit-tested in `tests/plot/ticks.test.ts`.
 */

/** Grid level: -1 coarser, 0 auto, 1 finer (adds minor lines), 2 finest. */
export type GridLevel = -1 | 0 | 1 | 2;

/** Every grid level, coarse to fine. */
export const GRID_LEVELS: readonly GridLevel[] = [-1, 0, 1, 2];

/** What an axis holds; selects unit prefixes and the phase step ladder. */
export type AxisQuantity = 'freq' | 'time' | 'phase';

/** Unit the tick numbers are printed in, when not the plain SI one. */
export type TickUnit = 'kHz' | 'ms';

/** Everything the engine needs to know about one axis. */
export interface AxisSpec {
  /** Data range, lo < hi (log axes need lo > 0). */
  domain: readonly [number, number];
  /** True for a log10 axis. */
  log: boolean;
  /** Axis length in drawing units. */
  length: number;
  /** Which way the axis runs (x labels compare widths, y labels heights). */
  orient: 'x' | 'y';
  /** Tick font size (1 em) in drawing units. */
  fontSize: number;
  /** Label width in drawing units. */
  measure: (text: string) => number;
  /** Grid level. */
  level: GridLevel;
  /** What the axis holds, if it matters. */
  quantity?: AxisQuantity;
}

/** The engine's answer for one axis. */
export interface AxisTicks {
  /** Labelled ticks, ascending, in data units. */
  major: Array<{ v: number; text: string }>;
  /** Unlabelled grid lines, ascending, in data units, never a major's v. */
  minor: number[];
  /** Unit the major labels are printed in, when prefixed. */
  unit?: TickUnit;
}

/** Em-based spacing constants: target label pitch, collision gap, minor floor. */
export const TICK_EM = { targetX: 6, targetY: 3, gapX: 1, gapY: 0.5, minorMin: 0.4 } as const;

/** Multiplier on the target pitch for each grid level. */
export const LEVEL_SPACING: Record<GridLevel, number> = { [-1]: 2, 0: 1, 1: 1, 2: 0.5 };

/** Label measurer for a monospace-like font: 0.6 em per character. */
export function monoMeasure(fontSize: number): (text: string) => number {
  return (text) => text.length * 0.6 * fontSize;
}

/**
 * Replace the unit in an axis label to match the printed tick unit:
 * `(Hz)` becomes `(kHz)` for 'kHz', `(s)` becomes `(ms)` for 'ms'.
 * An undefined unit, or a label without the matching unit, is returned as is.
 */
export function axisLabel(label: string, unit: TickUnit | undefined): string {
  if (unit === 'kHz') return label.replace('(Hz)', '(kHz)');
  if (unit === 'ms') return label.replace('(s)', '(ms)');
  return label;
}

const PHASE_LADDER = [1, 2, 5, 10, 15, 30, 45, 90, 180, 360, 720, 1800, 3600];
const PHASE_DIVISOR: Record<number, number> = {
  15: 3, 30: 3, 45: 3, 90: 2, 180: 2, 360: 4, 720: 4, 1800: 5, 3600: 5,
};

/** Candidate steps, ascending, for a span. */
function ladder(span: number, phase: boolean): number[] {
  const out: number[] = [];
  const top = span * 10;
  const e0 = Math.floor(Math.log10(span)) - 3;
  if (phase && span >= 10) {
    out.push(...PHASE_LADDER);
    for (let e = 3; ; e++) {
      for (const m of [1, 2, 5]) {
        const s = m * 10 ** e;
        if (s > 3600) out.push(s);
      }
      if (10 ** e > top) break;
    }
    return out;
  }
  for (let e = e0; e <= e0 + 6; e++) for (const m of [1, 2, 5]) out.push(+(m * 10 ** e).toPrecision(12));
  return out.filter((s) => s <= top);
}

/** Divisor giving the minor step for a chosen major step. */
function divisorFor(step: number, phase: boolean): number {
  if (phase && PHASE_DIVISOR[step]) return PHASE_DIVISOR[step];
  const m = Math.round(step / 10 ** Math.floor(Math.log10(step) + 1e-9));
  return m === 2 ? 4 : 5;
}

function tickValues(lo: number, hi: number, step: number): number[] {
  const k0 = Math.ceil(lo / step - 1e-9), k1 = Math.floor(hi / step + 1e-9);
  const out: number[] = [];
  for (let k = k0; k <= k1; k++) out.push(Math.abs(k * step) < step * 1e-9 ? 0 : +(k * step).toPrecision(12));
  return out;
}

function tickText(v: number, step: number, plainExp: boolean): string {
  if (plainExp) return v === 0 ? '0' : v.toExponential(1);
  if (v === 0) return '0';
  const d = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
  return String(+v.toFixed(d));
}

/** Linear tick choice entirely in display units (no unit logic). */
function chooseLinear(spec: AxisSpec, lo: number, hi: number, allowUnit: boolean) {
  const { length, orient, fontSize, measure, level } = spec;
  const em = fontSize;
  const span = hi - lo;
  const phase = spec.quantity === 'phase';
  const plainExp = !allowUnit && span < 1e-6;
  const target = (orient === 'x' ? TICK_EM.targetX : TICK_EM.targetY) * em * LEVEL_SPACING[level];
  const fitDist = (a: string, b: string) =>
    orient === 'x' ? (measure(a) + measure(b)) / 2 + TICK_EM.gapX * em : em + TICK_EM.gapY * em;
  const steps = ladder(span, phase);
  const label = (vals: number[], step: number) => vals.map((v) => ({ v, text: tickText(v, step, plainExp) }));
  const px = (step: number) => (step / span) * length;

  let chosen = -1;
  let major: Array<{ v: number; text: string }> = [];
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    const d = px(step);
    if (d < target) continue;
    const vals = tickValues(lo, hi, step);
    if (vals.length < 2) continue;
    const m = label(vals, step);
    let ok = true;
    for (let j = 1; j < m.length && ok; j++) ok = d >= fitDist(m[j - 1].text, m[j].text);
    if (ok) { chosen = i; major = m; break; }
  }
  let thinned = false;
  if (chosen < 0) {
    for (let i = steps.length - 1; i >= 0; i--) {
      const vals = tickValues(lo, hi, steps[i]);
      if (vals.length < 2 && i > 0) continue;
      chosen = i;
      const m = label(vals, steps[i]);
      const kept: typeof m = [];
      for (const t of m) {
        const last = kept[kept.length - 1];
        if (!last || (t.v - last.v) / span * length >= fitDist(last.text, t.text)) kept.push(t);
        else thinned = true;
      }
      major = kept.length ? kept : m.slice(0, 1);
      break;
    }
  }
  const step = steps[chosen];
  let minor: number[] = [];
  if ((level === 1 || level === 2) && !thinned && step !== undefined) {
    let div = divisorFor(step, phase);
    if (px(step / div) < TICK_EM.minorMin * em) div = 2;
    if (px(step / div) >= TICK_EM.minorMin * em) {
      const ms = step / div;
      const majors = new Set(major.map((m) => m.v));
      minor = tickValues(lo, hi, ms).filter((v) => !majors.has(v));
    }
  }
  return { major, minor, step };
}

const clean = (x: number) => +x.toPrecision(12);

/**
 * Choose the ticks for one axis: major labelled ticks (1-2-5 steps, or the
 * degree ladder for phase), unlabelled minor lines at levels 1 and 2, and the
 * printed unit. A non-finite domain (or a span that overflows) gives a bare
 * axis, `{ major: [], minor: [] }`. Labels never overlap; at least one always survives. Spacing
 * follows `LEVEL_SPACING` and `TICK_EM` in em of `spec.fontSize`. Log axes
 * are not yet handled specially and use the linear rule.
 */
export function axisTicks(spec: AxisSpec): AxisTicks {
  const [lo, hi] = spec.domain;
  if (!(Number.isFinite(lo) && Number.isFinite(hi) && Number.isFinite(hi - lo))) return { major: [], minor: [] };
  if (!(hi > lo)) return { major: [{ v: lo, text: tickText(lo, 1, false) }], minor: [] };

  if (spec.quantity === 'freq' && hi >= 10000) {
    const r = chooseLinear(spec, lo / 1000, hi / 1000, true);
    return {
      major: r.major.map((m) => ({ v: clean(m.v * 1000), text: m.text })),
      minor: r.minor.map((v) => clean(v * 1000)),
      unit: 'kHz',
    };
  }
  if (spec.quantity === 'time') {
    const r = chooseLinear(spec, lo, hi, true);
    if (r.step < 0.01) {
      const q = chooseLinear(spec, lo * 1000, hi * 1000, true);
      return {
        major: q.major.map((m) => ({ v: clean(m.v / 1000), text: m.text })),
        minor: q.minor.map((v) => clean(v / 1000)),
        unit: 'ms',
      };
    }
    return { major: r.major, minor: r.minor };
  }
  const r = chooseLinear(spec, lo, hi, false);
  return { major: r.major, minor: r.minor };
}
