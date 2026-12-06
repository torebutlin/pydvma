/** Display wording for the overlap tool: regime names and fills, number formats, readouts and notes. */
import type { OverlapLine, OverlapResult, Regime } from './types';

export const REGIME_NAMES: Record<Regime, string> = {
  statistical: 'statistical', undecided: 'undecided', separate: 'separate peaks',
  'under-resolved': 'under-resolved', empty: 'empty', noise: 'noise',
};

/** Band shading per regime; null draws nothing. */
export const REGIME_FILL: Record<Regime, { color: string; opacity: number; hatch: boolean } | null> = {
  statistical: null,
  undecided: { color: '#8a94a6', opacity: 0.06, hatch: false },
  separate: { color: '#8a94a6', opacity: 0.12, hatch: false },
  'under-resolved': { color: '#8a94a6', opacity: 0.25, hatch: true },
  empty: { color: '#8a94a6', opacity: 0.22, hatch: false },
  noise: { color: '#e0a030', opacity: 0.22, hatch: false },
};

/** `v` to `digits` significant figures, in plain (non-exponent) notation where it is one. */
function sig(v: number, digits: number): string {
  const s = v.toPrecision(digits);
  return s.includes('e') ? String(Number(s)) : s;
}

/** Two significant figures; '' for NaN, '∞' / '-∞' for infinities, '0' for an exact zero. */
export function fmtNum(v: number): string {
  if (Number.isNaN(v)) return '';
  if (v === Infinity) return '∞';
  if (v === -Infinity) return '-∞';
  if (v === 0) return '0';  // toPrecision gives '0.0', which claims a precision zero has not
  return sig(v, 2);  // 1234 reads 1200, not 1.2e+3
}

/** `count` and `noun`, plural except for exactly one ('1 peak', '3 peaks', '0 peaks'). */
export function countOf(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? '' : 's'}`;
}

const trim3 = (v: number): string => String(Number(v.toPrecision(3)));

/** Three significant figures, in kHz from 1000 Hz up ('1 kHz', '1.26 kHz', '501 Hz'). */
export function fmtHz(v: number): string {
  if (Number.isNaN(v)) return '';
  return v >= 1000 ? `${trim3(v / 1000)} kHz` : `${trim3(v)} Hz`;
}

/** A band edge in Hz without the unit: whole hertz from 100 Hz, else 3 significant figures. */
function edgeHz(v: number): string {
  return v >= 100 ? String(Math.round(v)) : trim3(v);
}

/** The readout line of band `k` of `line`: the headline numbers joined by ' · '. */
export function readoutLine(line: OverlapLine, r: OverlapResult, k: number): string {
  const parts: string[] = [];
  const fc = r.fc[k], lo = r.fLo[k], hi = r.fHi[k];
  if (!Number.isNaN(fc)) parts.push(`${fmtHz(fc)} band`);
  if (!Number.isNaN(lo) && !Number.isNaN(hi)) parts.push(`${edgeHz(lo)}–${edgeHz(hi)} Hz`);
  const regime = line.regime[k];
  if (regime) parts.push(REGIME_NAMES[regime] ?? String(regime));
  const interval = (a: number, b: number) =>
    Number.isNaN(a) || Number.isNaN(b) ? '' : ` (${fmtNum(a)}–${fmtNum(b)})`;
  const eta = line.eta[k];
  if (!Number.isNaN(eta)) parts.push(`η ${fmtNum(eta)}${interval(line.etaLo[k], line.etaHi[k])}`);
  const m = line.m[k];
  if (!Number.isNaN(m)) {
    parts.push(line.mLowerBound[k] ? `m ≥ ${fmtNum(m)}`
      : `m ${fmtNum(m)}${interval(line.mLo[k], line.mHi[k])}`);
  }
  const n = line.n[k];
  if (!Number.isNaN(n) && n > 0) parts.push(`spacing ${fmtNum(1 / n)} Hz`);
  const pc = line.peakCount[k];
  if (!Number.isNaN(pc)) {
    const route = line.nRoute[k];
    const expected = !Number.isNaN(n) && route !== 'peaks' && route !== 'fit' && !Number.isNaN(lo + hi)
      ? ` / ${Math.round(n * (hi - lo))} expected` : '';
    parts.push(`${countOf(Math.round(pc), 'peak')}${expected}`);
  }
  const M = line.M[k];
  if (!Number.isNaN(M)) parts.push(`M ${fmtNum(M)} kg${interval(line.MLo[k], line.MHi[k])}`);
  return parts.join(' · ');
}

/** Why `line` has no mass, in words (the engine's reason, or the kind-undecided wording). */
export function massReasonText(line: OverlapLine, lines: OverlapLine[]): string {
  if (line.label === 'pooled') {
    const flagged = lines.filter((l) => l.kindUndecided).length;
    if (flagged > 0) {
      return `kind undecided in ${flagged} of ${lines.length} lines: read as transfer.`
        + ' Choose Kind: point if they are drive-point FRFs';
    }
    return line.massReason;
  }
  if (line.kindUndecided) {
    return `kind undecided (Re Y > 0 on ${line.kindFraction.toFixed(2)} of bins; a point FRF needs 0.9):`
      + ' read as transfer. Choose Kind: point if it is a drive-point FRF';
  }
  return line.massReason;
}

/** One sentence per line whose kind is undecided, joined by a space; '' when none is. */
export function kindNote(lines: OverlapLine[]): string {
  return lines.filter((l) => l.kindUndecided).map((l) =>
    `${l.label}: Re Y > 0 on ${l.kindFraction.toFixed(2)} of bins, between transfer and point`
    + ' (point needs 0.9). Read as transfer; choose point if it is a drive-point FRF.').join(' ');
}

/** Why the lines cannot be pooled; '' when they can. */
export function pooledRefusal(lines: OverlapLine[], refused: string): string {
  if (lines.length < 2) return 'pooled needs two or more lines';
  if (refused) return refused;
  if (new Set(lines.map((l) => l.kind)).size > 1) {
    const q = (kind: string) => lines.filter((l) => l.kind === kind).map((l) => `'${l.label}'`).join(', ');
    return `pooled needs lines of one kind: ${q('point')} are point, ${q('transfer')} are transfer`;
  }
  return '';
}
