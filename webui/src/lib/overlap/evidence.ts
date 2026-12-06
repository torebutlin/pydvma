/**
 * Pure helpers of the band evidence view (`?overlap=1`): when it has panels,
 * the captions that say what each panel shows, the plot extents, and
 * stepping from band to band. The view is `components/overlap/OverlapEvidence.svelte`.
 */
import { fmtNum } from './format';
import type { OverlapEvidence, OverlapResult } from './types';

export type EvidencePanel = 'correlation' | 'curve' | 'peaks';

/** Whether the band has panels: 'empty' and 'noise' bands only have a reason to show. */
export function evidenceShown(e: OverlapEvidence): boolean {
  return e.regime !== 'empty' && e.regime !== 'noise';
}

/** What the correlation panel says: the half-width in Hz and bins, and the η it gives. */
export function correlationCaption(e: OverlapEvidence, eta: number): string {
  const how = e.regime === 'under-resolved' ? 'raw' : 'table-corrected';
  return `half-width ${fmtNum(e.wHz)} Hz = ${Math.round(e.hwBins)} bins → η ${fmtNum(eta)} (${how})`;
}

/** What the calibration-curve panel says: r, and the m (or lower bound on m) it maps to. */
export function curveCaption(e: OverlapEvidence): string {
  const head = `r ${fmtNum(e.stat)} → m`;
  if (e.lowerBound) return `${head} ≥ ${fmtNum(e.m)} (lower bound: r is on the flat part)`;
  return `${head} ${fmtNum(e.m)} (${fmtNum(e.mLo)}–${fmtNum(e.mHi)})`;
}

/**
 * What the peaks panel says: the peaks counted against the number expected
 * from the estimate (`expected` = n·B; NaN leaves it out). For the pooled
 * line no peaks are counted on the pooled |Y|, so the caption says so.
 */
export function peaksCaption(e: OverlapEvidence, expected: number, pooled = false): string {
  if (pooled) return 'peaks are counted per line, not on the pooled |Y|; + marks the first line’s fitted modes';
  const head = `${e.peaks.length} peaks counted`;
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
