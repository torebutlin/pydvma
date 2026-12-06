/**
 * Pure helpers of the band evidence view (`?overlap=1`): when it has panels,
 * the captions that say what each panel shows, the plot extents, and
 * stepping from band to band. The view is `components/overlap/OverlapEvidence.svelte`.
 */
import { countOf, fmtNum } from './format';
import type { OverlapEvidence, OverlapResult } from './types';

export type EvidencePanel = 'correlation' | 'curve' | 'peaks';

/** Whether the band has panels: 'empty' and 'noise' bands only have a reason to show. */
export function evidenceShown(e: OverlapEvidence): boolean {
  return e.regime !== 'empty' && e.regime !== 'noise';
}

/**
 * What the correlation panel says: the half-width in Hz and bins, and the η it
 * gives ('half-width 3.1 Hz = 12 bins, so η 0.0098 (table-corrected)'). A part
 * the core could not give (NaN) is left out, never printed as NaN.
 *
 * The captions are worded in characters the figure font has (no →, ≥, ∞), as
 * the evidence figures print them (`lib/export/overlapFigure.ts`); the screen
 * shows the same words.
 */
export function correlationCaption(e: OverlapEvidence, eta: number): string {
  const how = e.regime === 'under-resolved' ? 'raw' : 'table-corrected';
  if (!Number.isFinite(e.wHz)) return 'no half-width found for this band';
  const bins = Number.isFinite(e.hwBins) ? ` = ${Math.round(e.hwBins)} bins` : '';
  const tail = Number.isFinite(eta) ? `, so η ${fmtNum(eta)} (${how})` : '';
  return `half-width ${fmtNum(e.wHz)} Hz${bins}${tail}`;
}

/**
 * What the calibration-curve panel says: r, and the m (or lower bound on m)
 * it maps to: 'r 0.82, so m 0.90 (0.60–1.4)', 'r 0.82, so m at least 2.5
 * (lower bound: …)', and '(0.60 or more)' for an interval with no upper end.
 * An interval without a finite lower end is left out. The core leaves m NaN
 * for an under-resolved band and for a fit that says nothing; that case gets
 * its own text. Worded, like `correlationCaption`, in characters the figure
 * font has.
 */
export function curveCaption(e: OverlapEvidence): string {
  if (!Number.isFinite(e.m)) {
    const why = e.regime === 'under-resolved' ? ' (under-resolved)' : '';
    return `r ${fmtNum(e.stat)}: the variance gives no m${why}`;
  }
  const head = `r ${fmtNum(e.stat)}, so m`;
  if (e.lowerBound) return `${head} at least ${fmtNum(e.m)} (lower bound: r is on the flat part)`;
  const span = !Number.isFinite(e.mLo) ? ''
    : e.mHi === Infinity ? ` (${fmtNum(e.mLo)} or more)`
    : Number.isFinite(e.mHi) ? ` (${fmtNum(e.mLo)}–${fmtNum(e.mHi)})` : '';
  return `${head} ${fmtNum(e.m)}${span}`;
}

/** The spacings the calibration curves are drawn for, in the core's order (`_overlap_sim.SPACINGS`). */
const SPACING_ORDER = ['wl', 'random', 'even'];
const OTHER_DASH = ['6 3', '2 3'];

/** One row of the curve panel's key. */
export interface CurveKeyRow { name: string; used: boolean; dash: string }

/**
 * The key of the calibration-curve panel: all three spacings, the one the
 * estimate used (the median's, solid) and the other two each with its own dash,
 * in the same order as the faint curves (`others` keys, any order) so a row
 * and its curve match. One row per spacing, so labels never overlap.
 */
export function curveKey(others: string[]): CurveKeyRow[] {
  const usedName = SPACING_ORDER.find((n) => !others.includes(n)) ?? 'used';
  const rows: CurveKeyRow[] = [{ name: usedName, used: true, dash: '' }];
  others.forEach((n, i) => rows.push({ name: n, used: false, dash: OTHER_DASH[i % OTHER_DASH.length] }));
  return rows;
}

/**
 * What the peaks panel says: the peaks counted against the number expected
 * from the estimate (`expected` = n·B; NaN leaves it out). For the pooled
 * line no peaks are counted on the pooled |Y|, so the caption says so, and
 * says what the + marks are when the first line has fitted modes in the
 * band (none are drawn otherwise).
 */
export function peaksCaption(e: OverlapEvidence, expected: number, pooled = false): string {
  if (pooled) {
    const head = 'peaks are counted per line, not on the pooled |Y|';
    return Array.from(e.fitFn).some(Number.isFinite) ? `${head}; + marks the first line’s fitted modes` : head;
  }
  const head = `${countOf(e.peaks.length, 'peak')} counted`;
  return Number.isFinite(expected) ? `${head}, ${Math.round(expected)} expected at this m` : head;
}

/** Band `k` moved by `dir`, clamped to the result's bands. */
export function stepBand(r: OverlapResult, k: number, dir: -1 | 1): number {
  return Math.min(r.fc.length - 1, Math.max(0, k + dir));
}

/** The finite [min, max] over `arrays`, or null when there is none. */
export function finiteExtent(...arrays: ArrayLike<number>[]): [number, number] | null {
  let lo = Infinity, hi = -Infinity;
  for (const a of arrays) {
    for (let i = 0; i < a.length; i++) {
      const v = a[i];
      if (Number.isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; }
    }
  }
  return lo <= hi ? [lo, hi] : null;
}

/** `[lo, hi]` widened by `frac` of its span each side (a flat span gets ±1). */
export function padExtent(r: [number, number], frac = 0.06): [number, number] {
  const span = r[1] - r[0];
  const p = span > 0 ? span * frac : 1;
  return [r[0] - p, r[1] + p];
}

/** The axes of the three evidence panels: x and y of each. */
export interface EvidenceDomains {
  corrX: [number, number]; corrY: [number, number];
  mDom: [number, number]; rDom: [number, number];
  fDom: [number, number]; dbDom: [number, number];
}

/**
 * The axes the evidence panels draw on, on screen and in print. Correlation:
 * the lags padded 3 % (else 0–1) by ρ and its fit with 0 and 1, padded 6 %
 * (else −0.1–1.1). Calibration curve: the positive m grid's extent (log axis;
 * else 0.1–10) by the curves and r, padded 6 % (else 0–1). Peaks: the band's
 * frequencies (else 0–1) by |Y| in dB padded 10 % (else −1–1).
 */
export function evidenceDomains(e: OverlapEvidence): EvidenceDomains {
  const lag = finiteExtent(e.lagsHz);
  const rho = finiteExtent(e.rho, e.rhoFit, [0, 1]);
  let mLo = Infinity, mHi = -Infinity, nPos = 0;
  for (const v of e.curve.mGrid) {
    if (v > 0 && Number.isFinite(v)) { nPos++; if (v < mLo) mLo = v; if (v > mHi) mHi = v; }
  }
  const r = finiteExtent(e.curve.med, e.curve.lo, e.curve.hi, [e.stat]);
  const f = finiteExtent(e.f);
  const db = finiteExtent(e.magDb);
  return {
    corrX: lag ? padExtent(lag, 0.03) : [0, 1],
    corrY: rho ? padExtent(rho) : [-0.1, 1.1],
    mDom: nPos >= 2 ? [mLo, mHi] : [0.1, 10],
    rDom: r ? padExtent(r) : [0, 1],
    fDom: f && f[1] > f[0] ? f : [0, 1],
    dbDom: db ? padExtent(db, 0.1) : [-1, 1],
  };
}

/** `y` at the sample of `x` nearest `v` (NaN for an empty `x`). */
export function nearestY(x: ArrayLike<number>, y: ArrayLike<number>, v: number): number {
  let best = NaN, bd = Infinity;
  for (let i = 0; i < x.length; i++) {
    const d = Math.abs(x[i] - v);
    if (d < bd) { bd = d; best = y[i]; }
  }
  return best;
}
