/**
 * The overlap tool's five charts as data: what each one draws (points with
 * their intervals, the mobility curves, the direct-field band segments and
 * reference lines), the regime spans that shade the bands, and the scales.
 * Pure: the screen (`components/overlap/OverlapChart.svelte`) and the print
 * figures draw the same series.
 *
 * Every chart has a log frequency axis over the result's band range (or the
 * zoom); the y axis is log for η, m, the spacing and the mass, and linear dB
 * for the mobility. Points sit at each band's centre frequency.
 *
 * A marker means one thing in every chart: ● the headline estimate (with its
 * 16–84 % interval as a whisker), ○ the band decay (η) or the Re+Im statistic
 * (m, 1/n), × the peak count, + the fitted modes. A faded marker is a route
 * the band's regime does not use. In each mode a line has its tray colour; in
 * pooled mode (whenever the result has a pooled line: a refused pooling
 * leaves it null) the pooled line is drawn in ink with every marker, and each
 * line's own headline values sit faded behind it.
 */
import { massReasonText } from './format';
import type { OverlapInputs } from './payload';
import type { OverlapLine, OverlapResult, Regime } from './types';

export type ChartId = 'mobility' | 'eta' | 'm' | 'spacing' | 'mass';

/** The five charts, top to bottom. */
export const CHART_IDS: readonly ChartId[] = ['mobility', 'eta', 'm', 'spacing', 'mass'];

/** How the loss-factor chart reads: η, Q = 1/η, or T60 = 2.2/(f·η) s. */
export type EtaMode = 'eta' | 'Q' | 'T60';

/** The pooled line's colour (the print figure's ink). */
export const POOLED_INK = '#1d2027';

/** A line's mobility curve opacity in each mode. */
export const CURVE_OPACITY = 0.7;
/** A line's curve and points in pooled mode, behind the pooled line. */
export const BEHIND_OPACITY = 0.25;
/** A marker of a route the band's regime does not use. */
export const FADED_OPACITY = 0.3;

/**
 * One marker. `lo`/`hi` are the interval's ends (NaN: no whisker that way);
 * `openUp`/`openDown` mark an end that runs off the axis (a lower bound, an
 * infinite end, or an end at or below 0 on a log axis), drawn as a caret.
 */
export interface ChartPoint { x: number; y: number; lo: number; hi: number;
  marker: 'dot' | 'o' | 'x' | '+'; color: string; faded: boolean;
  openUp: boolean; openDown: boolean; band: number; line: number | 'pooled' }

/** What one chart draws; `note` is shown instead of axes when there is nothing to draw. */
export interface ChartSeries { points: ChartPoint[]; curves: { x: Float64Array; y: Float64Array; color: string; opacity: number }[];
  segments: { x0: number; x1: number; y: number; color: string }[]; refLines: number[];
  yLabel: string; note: string }

/** One marker of one line in one band, before its colour and line are known. */
interface Mark { y: number; lo: number; hi: number; marker: ChartPoint['marker']; faded: boolean; up: boolean }

const mark = (y: number, marker: ChartPoint['marker'], faded = false): Mark =>
  ({ y, lo: NaN, hi: NaN, marker, faded, up: false });

/**
 * The markers of `line` in band `k` for chart `id`, the headline last (drawn
 * on top). The mobility chart has none.
 */
function marks(id: ChartId, line: OverlapLine, k: number, fc: number, etaMode: EtaMode): Mark[] {
  const L = line;
  if (id === 'eta') {
    const tr = (v: number) => (etaMode === 'eta' ? v : etaMode === 'Q' ? 1 / v : 2.2 / (fc * v));
    // 1/η and 2.2/(fc·η) fall as η rises: the interval's ends swap.
    const [lo, hi] = etaMode === 'eta' ? [L.etaLo[k], L.etaHi[k]] : [tr(L.etaHi[k]), tr(L.etaLo[k])];
    return [
      mark(tr(L.etaDecay[k]), 'o', !L.etaDecayTrusted[k]),
      mark(tr(L.etaFit[k]), '+'),
      { y: tr(L.eta[k]), lo, hi, marker: 'dot', faded: false, up: false },
    ];
  }
  if (id === 'm') {
    const eta = L.eta[k];
    return [
      ...(L.mRoute[k] !== 'variance' ? [mark(L.mVar[k], 'dot', true)] : []),
      mark(L.mReim[k], 'o'),
      mark(L.nPeaks[k] * eta * fc, 'x', L.mRoute[k] !== 'peaks'),
      mark(L.nFit[k] * eta * fc, '+'),
      { y: L.m[k], lo: L.mLo[k], hi: L.mHi[k], marker: 'dot', faded: false, up: !!L.mLowerBound[k] },
    ];
  }
  if (id === 'spacing') {
    return [
      ...(L.nRoute[k] !== 'variance' ? [mark(1 / L.nVar[k], 'dot', true)] : []),
      mark(1 / L.nReim[k], 'o'),
      mark(1 / L.nPeaks[k], 'x', L.nRoute[k] !== 'peaks'),
      mark(1 / L.nFit[k], '+'),
      // 1/n falls as n rises: the interval's ends swap.
      { y: 1 / L.n[k], lo: 1 / L.nHi[k], hi: 1 / L.nLo[k], marker: 'dot', faded: false, up: false },
    ];
  }
  if (id === 'mass') {
    return [{ y: L.M[k], lo: L.MLo[k], hi: L.MHi[k], marker: 'dot', faded: false, up: false }];
  }
  return [];
}

/** A drawable point from a mark (null when y has no place on a log axis). */
function toPoint(m: Mark, x: number, color: string, band: number, line: number | 'pooled',
  behind: boolean): ChartPoint | null {
  if (!Number.isFinite(m.y) || !(m.y > 0) || !Number.isFinite(x)) return null;
  if (behind) {
    return { x, y: m.y, lo: NaN, hi: NaN, marker: m.marker, color, faded: true,
      openUp: false, openDown: false, band, line };
  }
  return {
    x, y: m.y, lo: m.lo, hi: m.hi, marker: m.marker, color, faded: m.faded,
    openUp: m.up || m.hi === Infinity,
    openDown: m.lo <= 0 || m.lo === -Infinity,
    band, line,
  };
}

const Y_LABELS: Record<Exclude<ChartId, 'eta'>, string> = {
  mobility: '|Y| (dB)', m: 'm', spacing: 'spacing 1/n (Hz)', mass: 'M (kg)',
};
const ETA_LABELS: Record<EtaMode, string> = { eta: 'η', Q: 'Q', T60: 'T60 (s)' };

/** Line `i`'s tray colour (a muted grey if the inputs do not have it). */
const lineColor = (inputs: OverlapInputs, i: number): string => inputs.lines[i]?.color ?? '#66708a';

/**
 * What chart `id` draws for result `r`, computed from `inputs` (the line
 * colours) with the loss-factor chart read as `etaMode`.
 *
 * - `mobility`: each line's curve (`curveF`/`curveDb`, opacity 0.7) and its
 *   direct field `yDirDb` as a segment across each band; pooled: the curves
 *   at 0.25 and only the pooled line's segments, in ink.
 * - `eta`: ● η (interval `etaLo`–`etaHi`), ○ the band decay (faded when not
 *   trusted), + the fitted modes' mean η. 'Q' plots 1/η and 'T60' 2.2/(fc·η)
 *   s, the interval ends swapped.
 * - `m`: ● m (open at the top for a lower bound or an infinite `mHi`), ○ the
 *   Re+Im m, × the peak count's m (`nPeaks·η·fc`, faded unless the route is
 *   'peaks'), + the fitted modes' m (`nFit·η·fc`), and `mVar` as a faded ●
 *   where the route is not 'variance' (a 'noise' band with values kept
 *   included). A dashed line marks m = 1.
 * - `spacing`: the same markers as m for 1/n, the interval `1/nHi`–`1/nLo`
 *   (open at the bottom when `nHi` is infinite).
 * - `mass`: ● M (`MLo`–`MHi`) where finite; when no line has one, `note`
 *   gives one line per line, `<label>: <reason>`.
 *
 * Returns the series; values with no place on a log axis (NaN, ≤ 0) are
 * left out.
 */
export function chartSeries(id: ChartId, r: OverlapResult, inputs: OverlapInputs,
  etaMode: EtaMode): ChartSeries {
  const pooled = r.pooled;
  const series: ChartSeries = {
    points: [], curves: [], segments: [], refLines: id === 'm' ? [1] : [],
    yLabel: id === 'eta' ? ETA_LABELS[etaMode] : Y_LABELS[id], note: '',
  };
  const nBands = r.fc.length;

  if (id === 'mobility') {
    r.lines.forEach((L, i) => {
      if (L.curveF.length > 0) {
        series.curves.push({ x: L.curveF, y: L.curveDb, color: lineColor(inputs, i),
          opacity: pooled ? BEHIND_OPACITY : CURVE_OPACITY });
      }
    });
    const segs = (L: OverlapLine, color: string) => {
      for (let k = 0; k < nBands; k++) {
        const y = L.yDirDb[k];
        if (Number.isFinite(y)) series.segments.push({ x0: r.fLo[k], x1: r.fHi[k], y, color });
      }
    };
    if (pooled) segs(pooled, POOLED_INK);
    else r.lines.forEach((L, i) => segs(L, lineColor(inputs, i)));
    return series;
  }

  const add = (L: OverlapLine, color: string, line: number | 'pooled', behind: boolean) => {
    for (let k = 0; k < nBands; k++) {
      const ms = marks(id, L, k, r.fc[k], etaMode);
      for (const m of behind ? ms.filter((q) => q.marker === 'dot' && !q.faded) : ms) {
        const p = toPoint(m, r.fc[k], color, k, line, behind);
        if (p) series.points.push(p);
      }
    }
  };
  r.lines.forEach((L, i) => add(L, lineColor(inputs, i), i, pooled !== null));
  if (pooled) add(pooled, POOLED_INK, 'pooled', false);

  if (id === 'mass' && series.points.length === 0) {
    const all = pooled ? [...r.lines, pooled] : r.lines;
    series.note = all.map((L) => `${L.label}: ${massReasonText(L, r.lines) || 'no mass in any band'}`).join('\n');
  }
  return series;
}

/**
 * The opacity point `p` of result `r` is drawn at: 1, `FADED_OPACITY` for a
 * route the regime does not use, or `BEHIND_OPACITY` for a line's own point
 * behind the pooled line (pooled mode).
 */
export function pointOpacity(p: ChartPoint, r: OverlapResult): number {
  if (!p.faded) return 1;
  return r.pooled !== null && p.line !== 'pooled' ? BEHIND_OPACITY : FADED_OPACITY;
}

/**
 * The line whose regimes shade the bands: the pooled line for 'pooled' (when
 * the result has one), else line `focus`, falling back to line 0. Returns
 * null for a result without lines.
 */
export function focusLine(r: OverlapResult, focus: number | 'pooled'): OverlapLine | null {
  if (focus === 'pooled' && r.pooled) return r.pooled;
  if (typeof focus === 'number' && r.lines[focus]) return r.lines[focus];
  return r.lines[0] ?? r.pooled ?? null;
}

/**
 * One span per band, `fLo`–`fHi`, with the regime of the focus line
 * (`focusLine`). Every band is returned, 'statistical' ones included (they
 * draw no fill but still take clicks and the selection outline).
 */
export function bandSpans(r: OverlapResult, focus: number | 'pooled'):
  { x0: number; x1: number; regime: Regime; band: number }[] {
  const line = focusLine(r, focus);
  if (!line) return [];
  return Array.from(r.fc, (_, k) => ({ x0: r.fLo[k], x1: r.fHi[k], regime: line.regime[k], band: k }));
}

/** The band holding frequency `f` (`fLo ≤ f < fHi`), or null. */
export function bandAt(r: OverlapResult, f: number): number | null {
  for (let k = 0; k < r.fc.length; k++) if (r.fLo[k] <= f && f < r.fHi[k]) return k;
  return null;
}

/** A log10 mapping of `domain` (both ends > 0) onto `0`–`length`. */
export function logScale(domain: [number, number], length: number): (v: number) => number {
  const l0 = Math.log10(domain[0]), l1 = Math.log10(domain[1]);
  return (v) => ((Math.log10(v) - l0) / (l1 - l0)) * length;
}

/** Whether chart `id` has a log y axis (all but the mobility, which is in dB). */
export function chartLogY(id: ChartId): boolean {
  return id !== 'mobility';
}

/**
 * The charts' shared frequency window: `zoom` when it is a valid positive
 * range, else the result's band range (the lowest `fLo` to the highest
 * `fHi`), or [1, 10] for a result without bands.
 */
export function chartXDomain(r: OverlapResult, zoom: [number, number] | null): [number, number] {
  if (zoom && zoom[0] > 0 && zoom[1] > zoom[0] && Number.isFinite(zoom[1])) return [zoom[0], zoom[1]];
  let lo = Infinity, hi = -Infinity;
  for (let k = 0; k < r.fc.length; k++) {
    if (r.fLo[k] > 0 && r.fLo[k] < lo) lo = r.fLo[k];
    if (Number.isFinite(r.fHi[k]) && r.fHi[k] > hi) hi = r.fHi[k];
  }
  return hi > lo ? [lo, hi] : [1, 10];
}

/** First index with `x[i] >= v` (x ascending). */
function lowerBound(x: Float64Array, v: number): number {
  let a = 0, b = x.length;
  while (a < b) { const m = (a + b) >> 1; if (x[m] < v) a = m + 1; else b = m; }
  return a;
}

/**
 * The y range a chart shows over the x window `xw`: every point at a
 * frequency inside it (all the points when none is) with its finite interval
 * ends, the curves' samples and the segments inside it, and the reference
 * lines, padded a little (8 % of the span each side, in decades on a log
 * axis). Open (infinite) ends do not count, nor values ≤ 0 on a log axis.
 * Returns [0.1, 10] (log) or [-1, 1] when there is nothing to fit.
 */
export function chartYDomain(s: ChartSeries, log: boolean, xw: [number, number]): [number, number] {
  let lo = Infinity, hi = -Infinity;
  const take = (v: number) => {
    if (!Number.isFinite(v) || (log && !(v > 0))) return;
    if (v < lo) lo = v;
    if (v > hi) hi = v;
  };
  const inside = s.points.filter((p) => p.x >= xw[0] && p.x <= xw[1]);
  for (const p of inside.length > 0 ? inside : s.points) { take(p.y); take(p.lo); take(p.hi); }
  for (const c of s.curves) {
    const n = Math.min(c.x.length, c.y.length);
    for (let i = lowerBound(c.x, xw[0]); i < n && c.x[i] <= xw[1]; i++) take(c.y[i]);
  }
  for (const g of s.segments) if (g.x0 < xw[1] && g.x1 > xw[0]) take(g.y);
  if (lo === Infinity) return log ? [0.1, 10] : [-1, 1];
  for (const v of s.refLines) take(v);
  if (log) {
    const l0 = Math.log10(lo), l1 = Math.log10(hi);
    const pad = l1 > l0 ? Math.max(0.05, 0.08 * (l1 - l0)) : 0.5;
    return [10 ** (l0 - pad), 10 ** (l1 + pad)];
  }
  if (hi === lo) return [lo - 1, hi + 1];
  const pad = 0.08 * (hi - lo);
  return [lo - pad, hi + pad];
}
