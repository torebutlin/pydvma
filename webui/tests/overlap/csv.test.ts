import { describe, it, expect } from 'vitest';
import { OVERLAP_CSV_COLUMNS, overlapCsv } from '../../src/lib/overlap/csv';
import { makeLine, makeResult } from './helpers';

describe('overlapCsv', () => {
  it('lists the columns', () => {
    expect(OVERLAP_CSV_COLUMNS.join(',')).toBe(
      'line,kind,measured_as,kind_undecided,band_fc_hz,f_lo_hz,f_hi_hz,regime,eta,eta_lo,eta_hi,'
      + 'm,m_lo,m_hi,m_lower_bound,m_route,n_per_hz,n_lo,n_hi,n_route,spacing_hz,m_var,m_var_lo,'
      + 'm_var_hi,m_reim,m_reim_lo,m_reim_hi,n_peaks_per_hz,peak_count,n_fit_per_hz,eta_fit,'
      + 'fit_count,eta_decay,eta_decay_trusted,M_kg,M_lo_kg,M_hi_kg,snr_db,reason');
  });

  const build = () => {
    const a = makeLine(2, {
      m: Float64Array.of(1, 30), mHi: Float64Array.of(2, Infinity),
      mLowerBound: [false, true], reason: ['a, "b"', 'plain'],
      n: Float64Array.of(0.25, NaN),
    });
    const p = makeLine(2, { label: 'pooled' });
    return overlapCsv(makeResult([a, makeLine(2, { label: 'b' })], p));
  };

  it('writes preamble, header and one row per band per line plus pooled', () => {
    const rows = build().split('\n');
    expect(rows[0]).toBe('# pydvma overlap; bands third-octave; spacing wl; alpha 3; estimator 4');
    expect(rows[1]).toBe(OVERLAP_CSV_COLUMNS.join(','));
    expect(rows.at(-1)).toBe('');
    expect(rows.length - 3).toBe(2 * 3);
    expect(rows[6].startsWith('pooled,')).toBe(true);
  });

  it('quotes, blanks NaN and writes inf', () => {
    const rows = build().split('\n');
    expect(rows[2]).toContain('"a, ""b"""');
    const cols = OVERLAP_CSV_COLUMNS;
    const r1 = rows[3].split(',');
    expect(r1[cols.indexOf('m_hi')]).toBe('inf');
    expect(r1[cols.indexOf('m_lower_bound')]).toBe('true');
    expect(r1[cols.indexOf('n_per_hz')]).toBe('');
    expect(rows[2].split(',')[cols.indexOf('spacing_hz')]).toBe('4');
  });
});
