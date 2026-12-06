/** The overlap result as a band-table CSV (RFC 4180 quoting, one row per band per line). */
import type { OverlapLine, OverlapResult } from './types';

export const OVERLAP_CSV_COLUMNS: readonly string[] = [
  'line', 'kind', 'measured_as', 'kind_undecided', 'band_fc_hz', 'f_lo_hz', 'f_hi_hz', 'regime',
  'eta', 'eta_lo', 'eta_hi', 'm', 'm_lo', 'm_hi', 'm_lower_bound', 'm_route', 'n_per_hz', 'n_lo',
  'n_hi', 'n_route', 'spacing_hz', 'm_var', 'm_var_lo', 'm_var_hi', 'm_reim', 'm_reim_lo',
  'm_reim_hi', 'n_peaks_per_hz', 'peak_count', 'n_fit_per_hz', 'eta_fit', 'fit_count', 'eta_decay',
  'eta_decay_trusted', 'M_kg', 'M_lo_kg', 'M_hi_kg', 'snr_db', 'reason',
];

/** A number cell: NaN empty, infinities 'inf' / '-inf', else the shortest round-trip text. */
function numCell(v: number | undefined): string {
  if (v === undefined || Number.isNaN(v)) return '';
  if (v === Infinity) return 'inf';
  if (v === -Infinity) return '-inf';
  return String(v);
}

/** A text cell, quoted when it holds a comma, quote or newline. */
function textCell(s: string): string {
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function row(r: OverlapResult, l: OverlapLine, k: number): string {
  const n = l.n[k];
  const cells: string[] = [
    textCell(l.label), l.kind, l.measurementType, String(l.kindUndecided),
    numCell(r.fc[k]), numCell(r.fLo[k]), numCell(r.fHi[k]), l.regime[k] ?? '',
    numCell(l.eta[k]), numCell(l.etaLo[k]), numCell(l.etaHi[k]),
    numCell(l.m[k]), numCell(l.mLo[k]), numCell(l.mHi[k]), String(!!l.mLowerBound[k]),
    l.mRoute[k] ?? '', numCell(n), numCell(l.nLo[k]), numCell(l.nHi[k]), l.nRoute[k] ?? '',
    numCell(n > 0 ? 1 / n : NaN),
    numCell(l.mVar[k]), numCell(l.mVarLo[k]), numCell(l.mVarHi[k]),
    numCell(l.mReim[k]), numCell(l.mReimLo[k]), numCell(l.mReimHi[k]),
    numCell(l.nPeaks[k]), numCell(l.peakCount[k]), numCell(l.nFit[k]), numCell(l.etaFit[k]),
    numCell(l.fitCount[k]), numCell(l.etaDecay[k]), String(!!l.etaDecayTrusted[k]),
    numCell(l.M[k]), numCell(l.MLo[k]), numCell(l.MHi[k]), numCell(l.snrDb[k]),
    textCell(l.reason[k] ?? ''),
  ];
  return cells.join(',');
}

/** The band table: a comment line with the settings, the header, then every line's bands and the pooled rows. */
export function overlapCsv(r: OverlapResult): string {
  const s = r.settings;
  const out = [
    `# pydvma overlap; bands ${r.bands}; spacing ${String(s.spacing ?? '')}; alpha ${String(s.alpha ?? '')};`
    + ` estimator ${String(s.estimator_version ?? '')}`,
    OVERLAP_CSV_COLUMNS.join(','),
  ];
  const all = r.pooled ? [...r.lines, r.pooled] : r.lines;
  for (const l of all) for (let k = 0; k < r.fc.length; k++) out.push(row(r, l, k));
  return out.join('\n') + '\n';
}
