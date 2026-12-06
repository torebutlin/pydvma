import type { OverlapLine, OverlapResult } from '../../src/lib/overlap/types';
import type { OverlapInputs, OverlapLineInput } from '../../src/lib/overlap/payload';

const nan = (n: number) => new Float64Array(n).fill(NaN);

/** A hand-built line over `n` bands, every array NaN unless overridden. */
export function makeLine(n: number, over: Partial<OverlapLine> = {}): OverlapLine {
  const a = () => nan(n);
  return {
    label: 'line 0', kind: 'transfer', kindFraction: 0.4, kindUndecided: false,
    polarityFlipped: false, measurementType: 'acc', suggestedType: null,
    regime: Array(n).fill('statistical'), reason: Array(n).fill(''),
    mRoute: Array(n).fill('variance'), nRoute: Array(n).fill('variance'),
    mLowerBound: Array(n).fill(false), etaDecayTrusted: Array(n).fill(false),
    nBins: a(), hwBins: a(), eta: a(), etaLo: a(), etaHi: a(), etaDecay: a(),
    m: a(), mLo: a(), mHi: a(), mVar: a(), mVarLo: a(), mVarHi: a(),
    mReim: a(), mReimLo: a(), mReimHi: a(), n: a(), nLo: a(), nHi: a(), nVar: a(),
    nReim: a(), nPeaks: a(), peakCount: a(), nFit: a(), etaFit: a(), fitCount: a(),
    M: a(), MLo: a(), MHi: a(), snrDb: a(), yDirDb: a(),
    massReason: '', alphaFit: NaN, alphaFitLo: NaN, alphaFitHi: NaN, alphaFitModes: 0,
    curveF: new Float64Array(0), curveDb: new Float64Array(0),
    ...over,
  };
}

export function makeResult(lines: OverlapLine[], pooled: OverlapLine | null = null): OverlapResult {
  const n = lines[0]?.eta.length ?? 1;
  return {
    fc: Float64Array.from({ length: n }, (_, i) => 1000 * (i + 1)),
    fLo: Float64Array.from({ length: n }, (_, i) => 890.9 * (i + 1)),
    fHi: Float64Array.from({ length: n }, (_, i) => 1122.46 * (i + 1)),
    bands: 'third-octave',
    settings: { spacing: 'wl', alpha: 3, estimator_version: 4 },
    lines, pooled, pooledRefused: '', timeRecord: lines.map(() => false),
  };
}

/** Inputs for `lines`, one colour each (`colors[i]`, else a fixed hex). */
export function makeInputs(lines: OverlapLine[], colors: string[] = []): OverlapInputs {
  return {
    lines: lines.map((l, i): OverlapLineInput => ({
      setId: 1, ch: i + 1, label: l.label, color: colors[i] ?? '#2563eb',
      freq: new Float64Array(3), tf: new Float64Array(6),
      coherence: null, unit: null, time: null, fitColumn: null,
    })),
    leftOut: [], fallbackType: 'acc', fitMatrix: null,
  };
}
