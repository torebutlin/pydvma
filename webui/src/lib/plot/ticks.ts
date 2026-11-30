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
 * Linear axes use 1-2-5 steps (see `chooseLinear`). Log axes spanning at least
 * one decade label decades first, then add 5, 2, 3, 4, 6, 7, 8, 9 x 10^n
 * greedily where they fit, and grid every 2-9 x 10^n; a log window under one
 * decade uses the linear rule with positions measured on the log scale.
 * The printed unit is decided from the domain alone, before any ticks:
 * frequency in kHz once the top reaches 10 000 Hz, time in ms when the whole
 * window lies within 0.1 s of zero (`MS_BELOW_S`), so every size and grid
 * level of the same window (screen or saved figure) prints the same unit.
 * Unit-tested in `tests/plot/ticks.test.ts`.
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
  /**
   * Major step to use instead of choosing one, in data units (Hz, s; never
   * kHz or ms). Only the linear rule reads it (a linear axis, or a log window
   * under one decade); a log axis of a decade or more ignores it. Every
   * multiple of it is a grid line: labels that would collide are thinned and
   * the thinned-away ticks stay as minor lines; levels 1 and 2 subdivide it as
   * usual. `buildPlot` uses it to give both axes of a square (Nyquist) plot
   * one grid step.
   */
  step?: number;
}

/** The engine's answer for one axis. */
export interface AxisTicks {
  /** Labelled ticks, ascending, in data units. */
  major: Array<{ v: number; text: string }>;
  /** Unlabelled grid lines, ascending, in data units, never a major's v. */
  minor: number[];
  /** Unit the major labels are printed in, when prefixed. */
  unit?: TickUnit;
  /**
   * Major step the linear rule chose (or was given), in data units; absent
   * for a log axis of a decade or more and for a bare or degenerate axis.
   */
  step?: number;
}

/** Em-based spacing constants: target label pitch, collision gap, minor floor. */
export const TICK_EM = { targetX: 6, targetY: 3, gapX: 1, gapY: 0.5, minorMin: 0.4 } as const;

/**
 * A time axis whose whole window lies within this many seconds of zero
 * (max(|lo|, |hi|) under it) prints in ms. Decided from the window, not the
 * ticks, so the screen and a saved figure of the same window agree whatever
 * their size or grid level; a short window far from zero (25 to 25.08 s)
 * stays in s rather than reading 25000 ms.
 */
export const MS_BELOW_S = 0.1;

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

/**
 * Multiples of `step` in [lo, hi]. Returns none when the count would be absurd
 * (over 10 000) or `step` is too small for the doubles at `lo`/`hi` to
 * advance by it (k++ would stall), so a degenerate window can never spin.
 */
function tickValues(lo: number, hi: number, step: number): number[] {
  if (!((hi - lo) / step <= 1e4) || Math.max(Math.abs(lo), Math.abs(hi)) / step >= 2 ** 52) return [];
  const k0 = Math.ceil(lo / step - 1e-9), k1 = Math.floor(hi / step + 1e-9);
  const out: number[] = [];
  for (let k = k0; k <= k1; k++) out.push(Math.abs(k * step) < step * 1e-9 ? 0 : +(k * step).toPrecision(12));
  return out;
}

/**
 * `v` printed with `decimals` places, trailing zeros stripped. `toFixed`
 * accepts at most 100 places (it throws past that), so the count is clamped
 * there; a value that would need more is far below 1e-6 and prints in the
 * exponent form `String` gives it (`2e-101`), to the 12 significant figures
 * `tickValues` keeps.
 */
function fixedText(v: number, decimals: number): string {
  if (decimals > 100) return String(+v.toPrecision(12));
  return String(+v.toFixed(Math.min(100, Math.max(0, decimals))));
}

function tickText(v: number, step: number, plainExp: boolean): string {
  if (plainExp) return v === 0 ? '0' : v.toExponential(1);
  if (v === 0) return '0';
  return fixedText(v, -Math.floor(Math.log10(step) + 1e-9));
}

/**
 * Linear tick choice entirely in display units (no unit logic). `forced`, in
 * those display units, replaces the step ladder with that one step, and every
 * multiple of it stays a grid line: labels that collide are thinned, the
 * thinned-away ticks become minor lines, and levels 1 and 2 still subdivide.
 */
function chooseLinear(spec: AxisSpec, lo: number, hi: number, allowUnit: boolean, forced?: number) {
  const { length, orient, fontSize, measure, level } = spec;
  const em = fontSize;
  const span = hi - lo;
  const phase = spec.quantity === 'phase';
  const plainExp = !allowUnit && span < 1e-6;
  const target = (orient === 'x' ? TICK_EM.targetX : TICK_EM.targetY) * em * LEVEL_SPACING[level];
  const fitDist = (a: string, b: string) =>
    orient === 'x' ? (measure(a) + measure(b)) / 2 + TICK_EM.gapX * em : em + TICK_EM.gapY * em;
  const isForced = forced !== undefined && forced > 0 && Number.isFinite(forced);
  const steps = isForced ? [forced] : ladder(span, phase);
  const label = (vals: number[], step: number) => vals.map((v) => ({ v, text: tickText(v, step, plainExp) }));
  const px = (step: number) => (step / span) * length;
  // On a log axis the window is under one decade (see axisTicks): equal steps
  // in value are uneven on the page, so gaps are measured between positions.
  const llo = spec.log ? Math.log10(lo) : 0, lspan = spec.log ? Math.log10(hi) - llo : 1;
  const pos = (v: number) => (spec.log ? ((Math.log10(v) - llo) / lspan) * length : ((v - lo) / span) * length);
  const gapsOf = (vals: number[], step: number) =>
    spec.log ? vals.slice(1).map((v, j) => pos(v) - pos(vals[j])) : vals.slice(1).map(() => px(step));

  let chosen = -1;
  let major: Array<{ v: number; text: string }> = [];
  for (let i = 0; i < steps.length; i++) {
    const step = steps[i];
    if (!spec.log && px(step) < target) continue;
    // The log gap of a fixed step is widest at the bottom: a cheap upper bound.
    if (spec.log && pos(lo + step) - pos(lo) < target) continue;
    const vals = tickValues(lo, hi, step);
    if (vals.length < 2) continue;
    const gaps = gapsOf(vals, step);
    if (gaps.some((g) => g < target)) continue;
    const m = label(vals, step);
    let ok = true;
    for (let j = 1; j < m.length && ok; j++) ok = gaps[j - 1] >= fitDist(m[j - 1].text, m[j].text);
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
        if (!last || (spec.log ? pos(t.v) - pos(last.v) : (t.v - last.v) / span * length) >= fitDist(last.text, t.text)) kept.push(t);
        else thinned = true;
      }
      major = kept.length ? kept : m.length ? m.slice(0, 1) : [{ v: lo, text: tickText(lo, steps[i], plainExp) }];
      break;
    }
  }
  const step = steps[chosen];
  let minor: number[] = [];
  if (step !== undefined) {
    const minorFits = (div: number) => {
      const ms = step / div;
      const all = tickValues(lo, hi, ms);
      return { ms, all, ok: (spec.log ? Math.min(...gapsOf(all, ms)) : px(ms)) >= TICK_EM.minorMin * em };
    };
    // A given step is the grid's step whatever the labels do: it subdivides
    // even when labels were thinned, and a thinned-away tick keeps its line.
    let tryDiv = (level === 1 || level === 2) && (!thinned || isForced) ? minorFits(divisorFor(step, phase)) : null;
    if (tryDiv && !tryDiv.ok) tryDiv = minorFits(2);
    if ((!tryDiv || !tryDiv.ok) && isForced && thinned) tryDiv = minorFits(1);
    if (tryDiv?.ok) {
      const majors = new Set(major.map((m) => m.v));
      minor = tryDiv.all.filter((v) => !majors.has(v));
    }
  }
  return { major, minor, step };
}

const clean = (x: number) => +x.toPrecision(12);

/** Mantissa order in which the finer levels try to add labels. */
const LOG_LABEL_MANTISSAS: Record<GridLevel, number[]> = { [-1]: [], 0: [5, 2], 1: [5, 2, 3, 4, 6, 7, 8, 9], 2: [5, 2, 3, 4, 6, 7, 8, 9] };

/** Exact m x 10^e (the literal parses to the nearest double, unlike m * 10 ** e). */
const mant = (m: number, e: number) => Number(`${m}e${e}`);

/**
 * Ticks for a log axis spanning at least one decade (top / bottom >= 10).
 * Decades are labelled first, thinned to every k-th for the smallest k that
 * fits; a decade left unlabelled by that thinning keeps a minor line at every
 * level (unless decades are closer than the minor floor). Level -1 stops
 * there. Levels 0 and up then add 5 and 2 (and at 1 and 2 also 3, 4, 6, 7, 8,
 * 9) times 10^n greedily, each only if it fits every label already kept.
 * Their minor lines are 2-9 x 10^n (2 and 5 when those are too close, none
 * when 2 and 5 are), plus 1.5-4.5 x 10^n at level 2.
 */
function chooseLog(spec: AxisSpec) {
  const [lo, hi] = spec.domain;
  const { length, orient, fontSize: em, measure, level } = spec;
  const kHz = spec.quantity === 'freq' && hi >= 10000;
  const unit = kHz ? 1000 : 1;
  const text = (v: number) => {
    const d = v / unit;
    return fixedText(d, -Math.floor(Math.log10(d) + 1e-9));
  };
  const inside = (v: number) => v >= lo * (1 - 1e-9) && v <= hi * (1 + 1e-9);
  const llo = Math.log10(lo), decades = Math.log10(hi) - llo;
  const pos = (v: number) => ((Math.log10(v) - llo) / decades) * length;
  const decadeLen = length / decades;
  const fits = (a: { v: number; text: string }, b: { v: number; text: string }) =>
    Math.abs(pos(a.v) - pos(b.v)) >=
    (orient === 'x' ? (measure(a.text) + measure(b.text)) / 2 + TICK_EM.gapX * em : em + TICK_EM.gapY * em);

  const eMin = Math.floor(llo) - 1, eMax = Math.ceil(Math.log10(hi)) + 1;
  const decs: Array<{ v: number; text: string; e: number }> = [];
  for (let e = eMin; e <= eMax; e++) if (inside(mant(1, e))) decs.push({ v: mant(1, e), text: text(mant(1, e)), e });
  let kept: Array<{ v: number; text: string }> = decs;
  for (let k = 1; k <= decs.length + 1; k++) {
    const sel = decs.filter((d) => (((d.e % k) + k) % k) === 0);
    if (sel.length && sel.every((d, j) => j === 0 || fits(sel[j - 1], d))) { kept = sel; break; }
    if (k === decs.length + 1) kept = decs.slice(0, 1);
  }
  kept = kept.map(({ v, text: t }) => ({ v, text: t }));
  const floor = TICK_EM.minorMin * em;
  // A decade whose label was thinned away keeps its grid line, at every level,
  // when decades are not closer than the minor floor.
  const decadeLines = decadeLen >= floor ? decs.filter((d) => !kept.some((k) => k.v === d.v)).map((d) => d.v) : [];
  if (level === -1) return { major: kept, minor: decadeLines, unit: kHz };

  for (const m of LOG_LABEL_MANTISSAS[level]) {
    for (let e = Math.floor(llo); e <= Math.floor(Math.log10(hi)); e++) {
      const v = mant(m, e);
      if (!inside(v)) continue;
      const cand = { v, text: text(v) };
      if (kept.every((k) => fits(k, cand))) kept.push(cand);
    }
  }
  kept.sort((a, b) => a.v - b.v);

  const mantissas = 0.0458 * decadeLen >= floor ? [2, 3, 4, 5, 6, 7, 8, 9]
    : 0.301 * decadeLen >= floor ? [2, 5] : [];
  const extras = level === 2 && 0.0458 * decadeLen >= floor ? [1.5, 2.5, 3.5, 4.5] : [];
  const labelled = (v: number) => kept.some((k) => Math.abs(k.v - v) <= k.v * 1e-9);
  const minor: number[] = decadeLines.filter((v) => !labelled(v));
  for (let e = Math.floor(llo); e <= Math.floor(Math.log10(hi)); e++) {
    for (const m of [...mantissas, ...extras]) {
      const v = mant(m, e);
      if (inside(v) && !labelled(v)) minor.push(v);
    }
  }
  minor.sort((a, b) => a - b);
  return { major: kept, minor, unit: kHz };
}

/**
 * Choose the ticks for one axis: major labelled ticks (1-2-5 steps, or the
 * degree ladder for phase), unlabelled minor lines and the printed unit.
 * Linear axes have minor lines at levels 1 and 2; log axes of a decade or
 * more have them from level 0 (2-9 x 10^n) and keep a line at every decade
 * whose label was thinned away, at every level. A non-finite domain (or a
 * span that overflows) gives a bare axis, `{ major: [], minor: [] }`. Labels
 * never overlap; at least one always survives. Spacing follows
 * `LEVEL_SPACING` and `TICK_EM` in em of `spec.fontSize`. A log axis spanning
 * at least one decade labels decades, 1-2-5 and, at finer levels, 1-9 times
 * 10^n (see `chooseLog`); a log window under one decade uses the linear rule
 * on log positions. A log spec with a non-positive bottom is treated as
 * linear. Units are decided from the domain before the ticks: frequency axes
 * whose top reaches 10000 print in kHz (log axes too), and time axes whose
 * whole window lies within `MS_BELOW_S` (0.1 s) of zero print in ms.
 * `spec.step` (data units) replaces the linear rule's choice of step; the
 * step used is returned.
 */
export function axisTicks(input: AxisSpec): AxisTicks {
  const [lo, hi] = input.domain;
  if (!(Number.isFinite(lo) && Number.isFinite(hi) && Number.isFinite(hi - lo))) return { major: [], minor: [] };
  if (!(hi > lo)) return { major: [{ v: lo, text: tickText(lo, 1, false) }], minor: [] };
  const spec = input.log && !(lo > 0) ? { ...input, log: false } : input;
  if (spec.log && hi / lo >= 10) {
    const r = chooseLog(spec);
    return { major: r.major, minor: r.minor, ...(r.unit ? { unit: 'kHz' as const } : {}) };
  }

  // Tick in the printed unit: kHz divides by 1000, ms multiplies by 1000.
  const inUnit = (unit?: TickUnit): AxisTicks => {
    const fwd = (v: number) => (unit === 'kHz' ? v / 1000 : unit === 'ms' ? v * 1000 : v);
    const back = (v: number) => (unit === 'kHz' ? clean(v * 1000) : unit === 'ms' ? clean(v / 1000) : v);
    const r = chooseLinear(spec, fwd(lo), fwd(hi), unit !== undefined || spec.quantity === 'time',
      spec.step === undefined ? undefined : fwd(spec.step));
    return {
      major: r.major.map((m) => ({ v: back(m.v), text: m.text })),
      minor: r.minor.map(back),
      ...(unit ? { unit } : {}),
      ...(r.step !== undefined ? { step: back(r.step) } : {}),
    };
  };
  if (spec.quantity === 'freq' && hi >= 10000) return inUnit('kHz');
  const nearZero = Math.max(Math.abs(lo), Math.abs(hi)) < MS_BELOW_S * (1 - 1e-9);
  if (spec.quantity === 'time' && nearZero) return inUnit('ms');
  return inUnit();
}
