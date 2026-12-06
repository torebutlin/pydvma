/**
 * Plot builder: turns a `PlotModel` (lines + axis config) into a
 * `BuiltPlot` (SVG path strings + tick positions) for a given pixel
 * box. All geometry lives here so `PlotSurface.svelte` stays a dumb
 * renderer; unit-tested in `tests/plot/build.test.ts` and budgeted by
 * `tests/plot/perf.test.ts`.
 */
import { scaleLinear, scaleLog, logDomain } from './scales';
import { axisTicks, axisLabel, monoMeasure, type AxisQuantity, type AxisSpec, type GridLevel } from './ticks';
import { logFreqFloor, minPositiveX } from './logFloor';
import { minMaxDecimate } from './decimate';

/**
 * One renderable line. Colour/opacity arrive pre-resolved from the
 * selection store (tri-state fade → opacity mapping happens in the
 * model assembly, not here). `yAxis: 'right'` scales against
 * `PlotModel.y2Range` (coherence overlay).
 */
/**
 * The finite stand-in a dB transform uses for `log10(0)` (see `magDb` /
 * `powDb` in model.ts). Kept FINITE so a zero bin still draws as a
 * point rather than tearing a gap in the line, but excluded from
 * autoscale by `dataExtent` on lines flagged `dbY` — an x(iω)^p display
 * power collapses the DC bin to exactly 0, and letting that one point
 * pull the y axis down to −300 dB flattened every TF it touched (round
 * 15, 2026-09-10).
 */
export const DB_FLOOR = -300;

export interface PlotLine {
  x: ArrayLike<number>; y: ArrayLike<number>;
  color: string; opacity: number; width: number; dashed: boolean;
  yAxis: 'left' | 'right';                        // right = coherence
  /**
   * `y` is a dB transform: values at `DB_FLOOR` are a floored `log10(0)`,
   * not data, and are ignored when autoscaling (see `DB_FLOOR`).
   */
  dbY?: boolean;
  /**
   * Whether `x` is known to be sorted non-decreasing. Set `true` for
   * time/frequency axes (model assembly knows this a priori) to skip
   * the O(n) per-build monotonicity scan; set `false` to force the
   * parametric fallback without scanning. Absent → scan as before.
   * Only consulted when a zoom window (`xRange`) is active.
   */
  xMonotonic?: boolean;
  /** `'bands'`: a derived octave-band step overlay, not measured data. */
  role?: 'bands';
  /**
   * Draw a marker at every point, in the line's colour: `'x'` a cross, `'o'`
   * an open circle, `'dot'` a filled circle, `'+'` a plus. Only the print
   * renderer (`lib/export/printFigure.ts`) reads it; `buildPlot` and the
   * on-screen plot ignore it.
   */
  marker?: 'x' | 'o' | 'dot' | '+';
  /**
   * Draw only the markers, no line. Only the print renderer reads it;
   * `buildPlot` and the on-screen plot ignore it.
   */
  markerOnly?: boolean;
  /**
   * The dash pattern of a `dashed` line in on-screen px (`'6 3'`), for a
   * line that must be told apart from other dashed lines; absent, the
   * default `4 3`. Only the print renderer reads it (scaled to pt as the
   * default is); `buildPlot` and the on-screen plot ignore it.
   */
  dash?: string;
}

/**
 * Declarative description of everything on the plot. `xRange` /
 * `yRange` of `null` mean autoscale to the data extent;
 * `squareAspect` marks Nyquist-style parametric views (equalised
 * domains, no window-slicing, no decimation below 8k points).
 */
export interface PlotModel {
  lines: PlotLine[];
  xLabel: string; yLabel: string; y2Label?: string;
  squareAspect?: boolean;                          // Nyquist
  /**
   * X-axis mapping (R3 frequency lin↔log toggle). `'log'` maps the x
   * domain through log10 (ticks from `axisTicks` in `lib/plot/ticks.ts`, at
   * the model's `grid` level: 1-2-5 labels by default), clamping a
   * non-positive lower bound (e.g. a DC f=0 bin) to the first positive x datum and
   * dropping any x ≤ 0 sample. Absent/`'lin'` → the linear path, byte
   * for byte as before. Ignored on `squareAspect` (Nyquist) models,
   * whose axes are Real/Imag, not frequency.
   */
  xScale?: 'lin' | 'log';
  /**
   * Y-axis mapping. `true` maps the y domain through log10 (ticks from
   * `axisTicks` in `lib/plot/ticks.ts`, at the model's `grid` level),
   * clamping a non-positive lower bound to the first positive datum (or the
   * caller-supplied positive `yRange[0]`) — the mirror of `xScale: 'log'` for
   * the y axis. Used ONLY by the sonogram's log-frequency axis; the magnitude
   * views leave it unset (their `yScale: 'log'` is a dB DATA transform on a
   * LINEAR axis, a different thing entirely). Ignored on `squareAspect`
   * (Nyquist) models. Absent/`false` → the linear y path, byte for byte as
   * before.
   */
  yLogAxis?: boolean;
  xRange: [number, number] | null; yRange: [number, number] | null;
  y2Range?: [number, number];
  /** What the x axis holds (selects kHz/ms tick units); absent = plain numbers. */
  xQuantity?: AxisQuantity;
  /** What the y axis holds ('phase' selects the degree step ladder). */
  yQuantity?: AxisQuantity;
  /** Grid level (-1 coarser .. 2 finest); absent = 0 (auto). */
  grid?: GridLevel;
}

/** One labelled tick: data value, pixel position along its axis, and the label text. */
export interface BuiltTick { v: number; px: number; text: string }

/** Font size (px) of the on-screen tick labels (PlotSurface's `.tick`, mono). */
export const SCREEN_TICK_FONT_PX = 10.5;

/**
 * Tick-layout inputs: label font size and width measurer, in the same
 * units as the width/height given to `buildPlot`. Defaults to the
 * on-screen mono tick font.
 */
export interface BuildOptions { fontSize?: number; measure?: (text: string) => number }

/**
 * Render-ready output: labelled ticks and unlabelled grid-line positions in
 * px (from `axisTicks`), resolved axis labels, one SVG path descriptor per
 * line, and the resolved domains (for zoom/pan bookkeeping).
 */
export interface BuiltPlot {
  /** Labelled ticks, laid out for the plot's size (see `axisTicks`). */
  xTicks: BuiltTick[];
  yTicks: BuiltTick[];
  y2Ticks: BuiltTick[];
  /** Unlabelled grid lines, px along the axis, strictly inside the plot. */
  xMinor: number[]; yMinor: number[];
  /** Axis labels with the unit matching the printed ticks (e.g. kHz). */
  xLabel: string; yLabel: string;
  paths: Array<{ d: string; color: string; opacity: number; width: number; dashed: boolean }>;
  xDomain: [number, number]; yDomain: [number, number];
}

/** Nyquist lines shorter than this render every point, undecimated. */
const NYQUIST_DECIMATE_THRESHOLD = 8000;

/**
 * Finite-value extent of `lines` on one axis, filtered by y-axis side
 * (`which: 'any'` keeps every line). Falls back to `[0, 1]` with no
 * finite data and pads degenerate (constant) extents by ±1. Exported
 * for the interaction layer: the zoom guardrail (`clampToData`) and
 * the toolbar's Auto X / Auto Y need the extent of the lines
 * currently in the model.
 *
 * `xWindow` (round-11 P5) restricts the scan to the samples whose **x** falls
 * inside `[lo, hi]` — what a y auto-fit must measure once an x window is
 * committed, so zooming into a quiet stretch of a decaying record fills the
 * plot with that stretch instead of leaving it a flat line squashed against a
 * global peak 200 samples off-screen. Monotonic lines (`xMonotonic`, or a scan
 * when the flag is absent) binary-search their slice; a non-monotonic line
 * (parametric x) is scanned per sample against the window, never sliced. A
 * window containing NO finite sample of any line falls back to the FULL
 * extent — an empty y domain would otherwise collapse the axis. Pass it only
 * for the y axis of a monotonic-x view; the caller (`buildPlot`) skips it on
 * `squareAspect` (Nyquist), whose x is Real(H), not an ordering.
 */
export function dataExtent(
  lines: PlotLine[], axis: 'x' | 'y', which: 'left' | 'right' | 'any',
  xWindow?: [number, number] | null,
): [number, number] {
  const w = xWindow && Number.isFinite(xWindow[0]) && Number.isFinite(xWindow[1])
    && xWindow[1] >= xWindow[0] ? xWindow : null;
  let lo = Infinity, hi = -Infinity;
  let floorSkip = false;
  const take = (v: number) => {
    if (!Number.isFinite(v)) return;
    if (floorSkip && v <= DB_FLOOR) return;      // a floored log10(0), not data
    if (v < lo) lo = v; if (v > hi) hi = v;
  };
  for (const l of lines) {
    if (which !== 'any' && l.yAxis !== which) continue;
    floorSkip = axis === 'y' && !!l.dbY;
    const arr = axis === 'x' ? l.x : l.y;
    if (!w) {
      for (let i = 0; i < arr.length; i++) take(arr[i]);
    } else if (l.xMonotonic ?? isMonotonicNonDecreasing(l.x)) {
      const i1 = Math.min(upperBound(l.x, w[1]), arr.length - 1);
      for (let i = lowerBound(l.x, w[0]); i <= i1; i++) take(arr[i]);
    } else {
      const n = Math.min(l.x.length, arr.length);
      for (let i = 0; i < n; i++) if (l.x[i] >= w[0] && l.x[i] <= w[1]) take(arr[i]);
    }
  }
  // Nothing finite inside the window (a gap, or a window between two samples):
  // fall back to the whole line rather than hand back an empty domain.
  if (lo === Infinity) return w ? dataExtent(lines, axis, which) : [0, 1];
  if (lo === hi) return [lo - 1, hi + 1];
  return [lo, hi];
}

/**
 * Smallest finite POSITIVE y value across `lines`, or `undefined` when none
 * exists (e.g. the sonogram's empty-lines axis model — the caller then supplies
 * an already-positive `yRange[0]`). The y-axis analogue of `minPositiveX`, used
 * to clamp a log-y domain's lower bound off a DC (f=0) sample.
 */
function minPositiveY(lines: PlotLine[]): number | undefined {
  let lo = Infinity;
  for (const l of lines) {
    for (let i = 0; i < l.y.length; i++) {
      const v = l.y[i];
      if (Number.isFinite(v) && v > 0 && v < lo) lo = v;
    }
  }
  return lo === Infinity ? undefined : lo;
}

/** True if `x` never decreases (time/frequency axes always qualify). */
function isMonotonicNonDecreasing(x: ArrayLike<number>): boolean {
  for (let i = 1; i < x.length; i++) if (x[i] < x[i - 1]) return false;
  return true;
}

/** First index with `x[i] >= v` (x must be sorted non-decreasing). */
function lowerBound(x: ArrayLike<number>, v: number): number {
  let lo = 0, hi = x.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (x[mid] < v) lo = mid + 1; else hi = mid; }
  return lo;
}

/** Last index with `x[i] <= v` (x must be sorted non-decreasing). */
function upperBound(x: ArrayLike<number>, v: number): number {
  let lo = 0, hi = x.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (x[mid] <= v) lo = mid + 1; else hi = mid; }
  return lo - 1;
}

/**
 * Build the renderable plot for a `width` x `height` px drawing area.
 *
 * Domains: explicit ranges win; otherwise autoscale to finite data
 * (left-axis lines only for y). An auto y with an EXPLICIT x window fits only
 * the samples inside that window (round-11 P5; `dataExtent`'s `xWindow`), so
 * a zoomed-in stretch fills the plot instead of being flattened by an
 * off-screen global peak. `squareAspect` then equalises both domain spans
 * around their centres (spec §5: Nyquist square).
 *
 * Ticks: each axis is laid out by `axisTicks` for its length in the SAME
 * units as `width`/`height` (labels, text, minor grid lines and the
 * kHz/ms-resolved axis labels), so a wider plot gets more labels. `opts`
 * gives the tick font size and width measurer in those units (default: the
 * on-screen mono tick font). Domains are computed as they always were. On a
 * `squareAspect` model both axes share one grid step (`AxisSpec.step`), so the
 * grid cells are square: the coarser of the two axes' own picks when it
 * leaves both axes at least two numbers, else the finer one.
 *
 * Decimation strategy per line:
 * - Nyquist (`squareAspect`): x is parametric, so min-max decimation
 *   by index is only safe as a last resort — lines under 8k points
 *   render every sample; longer ones decimate over the full range.
 * - Zoomed (`xRange` set) monotonic lines (`xMonotonic`, or a scan
 *   when the flag is absent): binary-search the visible index window
 *   (one sample of margin each side) and decimate only that, so
 *   off-screen samples cost nothing and never render. A window that
 *   falls entirely outside the data produces an EMPTY path; a window
 *   between two adjacent samples keeps the bridging segment via the
 *   ±1-sample margins.
 * - Everything else: min-max decimate the full range at ~1 column
 *   per px (floor 64).
 *
 * Non-finite samples (NaN gaps) are skipped, splitting nothing:
 * decimation seeds each pixel column's min/max from the column's
 * first FINITE sample (all-NaN columns emit no points), and the path
 * builder bridges across any non-finite point that remains.
 */
export function buildPlot(
  model: PlotModel, width: number, height: number, opts: BuildOptions = {},
): BuiltPlot {
  const fontSize = opts.fontSize ?? SCREEN_TICK_FONT_PX;
  const measure = opts.measure ?? monoMeasure(fontSize);
  const level: GridLevel = model.grid ?? 0;
  let xDomain = model.xRange ?? dataExtent(model.lines, 'x', 'any');
  // Auto-fit y to what is ACTUALLY VISIBLE: with an x window committed, only
  // the samples inside it (round-11 P5). Nyquist is excluded — its x is
  // Real(H), so an "x window" there windows nothing meaningful.
  let yDomain = model.yRange
    ?? dataExtent(model.lines, 'y', 'left', model.squareAspect ? null : model.xRange);

  if (model.squareAspect) {                        // spec §5: Nyquist square, fit data
    const xs = xDomain[1] - xDomain[0], ys = yDomain[1] - yDomain[0];
    const span = Math.max(xs, ys);
    const xc = (xDomain[0] + xDomain[1]) / 2, yc = (yDomain[0] + yDomain[1]) / 2;
    xDomain = [xc - span / 2, xc + span / 2];
    yDomain = [yc - span / 2, yc + span / 2];
  }

  // Log-x (R3): an AUTOMATIC x range, or a committed one whose lower bound
  // is not positive (the DC bin, an over-panned range), opens three decades
  // below its top (`logFreqFloor`), never below the first positive frequency;
  // a committed positive lower bound stands. Then map through log10. Never
  // applies to Nyquist (its x is Real(H), not frequency).
  const logX = model.xScale === 'log' && !model.squareAspect;
  if (logX) {
    const floor = logFreqFloor(xDomain[1], minPositiveX(model.lines));
    xDomain = model.xRange ? logDomain(xDomain, floor) : [Math.max(xDomain[0], floor), xDomain[1]];
    if (!(xDomain[1] > xDomain[0])) xDomain = [floor, Math.max(xDomain[1], floor * 10)];
  }

  // Log-y (sonogram frequency axis): mirror the log-x path on the y axis —
  // clamp a non-positive lower bound (DC bin) to the first positive datum, map
  // through log10; ticks come from `axisTicks` at the model's grid level.
  // Never applies to Nyquist. The dB
  // magnitude views leave `yLogAxis` unset, so their y stays linear here.
  const logY = model.yLogAxis === true && !model.squareAspect;
  if (logY) yDomain = logDomain(yDomain, minPositiveY(model.lines));

  const sx = logX
    ? scaleLog(xDomain[0], xDomain[1], 0, width)
    : scaleLinear(xDomain[0], xDomain[1], 0, width);
  const sy = logY
    ? scaleLog(yDomain[0], yDomain[1], height, 0)
    : scaleLinear(yDomain[0], yDomain[1], height, 0);
  const sy2 = scaleLinear(model.y2Range?.[0] ?? 0, model.y2Range?.[1] ?? 1, height, 0);
  const columns = Math.max(64, Math.floor(width));

  const paths = model.lines.map(line => {
    const scaleY = line.yAxis === 'right' ? sy2 : sy;
    const len = line.x.length;
    let pts: Array<[number, number]>;
    if (model.squareAspect && len < NYQUIST_DECIMATE_THRESHOLD) {
      // Parametric curve, small enough: render every point verbatim.
      pts = Array.from({ length: len }, (_, k) => [k, line.y[k]] as [number, number]);
    } else {
      let i0 = 0, i1 = len - 1;
      if (!model.squareAspect && model.xRange
        && (line.xMonotonic ?? isMonotonicNonDecreasing(line.x))) {
        const lb = lowerBound(line.x, xDomain[0]);
        const ub = upperBound(line.x, xDomain[1]);
        if (lb >= len || ub < 0) {
          i0 = 0; i1 = -1;                          // window entirely outside the data → empty path
        } else {
          // Zoom window: decimate only the visible slice (+1 sample
          // margin each side). NOTE: a window BETWEEN two adjacent
          // samples has ub === lb - 1 — that is NOT empty; the margins
          // keep the bridging segment across the window alive.
          i0 = Math.max(0, lb - 1);
          i1 = Math.min(len - 1, ub + 1);
        }
      }
      pts = minMaxDecimate(line.y, i0, i1, columns);
    }
    let d = '';
    for (const [i, v] of pts) {
      const X = sx(line.x[i]), Y = scaleY(v);
      if (!Number.isFinite(X) || !Number.isFinite(Y)) continue;
      d += (d ? 'L' : 'M') + X.toFixed(1) + ',' + Y.toFixed(1);
    }
    return { d, color: line.color, opacity: line.opacity, width: line.width, dashed: line.dashed };
  });

  const xSpec: AxisSpec = { domain: xDomain, log: logX, length: width, orient: 'x', fontSize, measure,
    level, quantity: model.xQuantity };
  const ySpec: AxisSpec = { domain: yDomain, log: logY, length: height, orient: 'y', fontSize, measure,
    level, quantity: model.yQuantity };
  let xt = axisTicks(xSpec);
  let yt = axisTicks(ySpec);
  // A square (Nyquist) plot draws square grid cells: both axes are ticked
  // again at ONE step (x aims at wider label gaps than y, so their own picks
  // differ). The coarser pick, when it leaves both axes at least two numbers;
  // the spans are equal but the offsets are not, so a coarse step can fit
  // only one multiple in the other window. Otherwise the finer pick, at which
  // the wider-pitched axis thins its labels and keeps the dropped ticks as
  // grid lines (`AxisSpec.step`).
  if (model.squareAspect && xt.step !== undefined && yt.step !== undefined) {
    const at = (step: number) => [axisTicks({ ...xSpec, step }), axisTicks({ ...ySpec, step })];
    const coarse = Math.max(xt.step, yt.step), fine = Math.min(xt.step, yt.step);
    let [xs, ys] = at(coarse);
    if ((xs.major.length < 2 || ys.major.length < 2) && fine < coarse) [xs, ys] = at(fine);
    xt = xs; yt = ys;
  }
  const y2t = model.y2Range
    ? axisTicks({ domain: model.y2Range, log: false, length: height, orient: 'y', fontSize, measure, level })
    : null;
  const inside = (px: number, len: number) => px > 0 && px < len;

  return {
    paths, xDomain, yDomain,
    xTicks: xt.major.map(t => ({ v: t.v, px: sx(t.v), text: t.text })),
    yTicks: yt.major.map(t => ({ v: t.v, px: sy(t.v), text: t.text })),
    y2Ticks: y2t ? y2t.major.map(t => ({ v: t.v, px: sy2(t.v), text: t.text })) : [],
    xMinor: xt.minor.map(v => sx(v)).filter(px => inside(px, width)),
    yMinor: yt.minor.map(v => sy(v)).filter(px => inside(px, height)),
    xLabel: axisLabel(model.xLabel, xt.unit),
    yLabel: axisLabel(model.yLabel, yt.unit),
  };
}
