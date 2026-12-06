/**
 * Result types of the overlap tool and the decoders for what the engine ops
 * `calc_overlap` and `calc_overlap_evidence` return (`pydvma/engine.py`).
 *
 * A worker return value is a plain object or a `Map` (pyodide `toJs`) at every
 * nesting level, and a marshalled array's `data` is a `Float64Array` or a number
 * array. Scalars go through `scalar`: the engine sends NaN as null and ±inf as
 * 'inf' / '-inf', and the native host also turns a non-finite scalar into null
 * on the wire (so a scalar infinity can arrive as NaN; array values are raw
 * IEEE-754 and keep Infinity). Nothing here reads null as 0.
 */

export type Regime = 'statistical' | 'undecided' | 'separate' | 'under-resolved' | 'empty' | 'noise';

export interface OverlapLine {
  label: string; kind: 'point' | 'transfer'; kindFraction: number; kindUndecided: boolean;
  polarityFlipped: boolean; measurementType: string; suggestedType: string | null;
  regime: Regime[]; reason: string[]; mRoute: string[]; nRoute: string[];
  mLowerBound: boolean[]; etaDecayTrusted: boolean[];
  /** One value per band, NaN where unset; `mHi` and `nHi` may hold Infinity. */
  nBins: Float64Array; hwBins: Float64Array; eta: Float64Array; etaLo: Float64Array;
  etaHi: Float64Array; etaDecay: Float64Array; m: Float64Array; mLo: Float64Array;
  mHi: Float64Array; mVar: Float64Array; mVarLo: Float64Array; mVarHi: Float64Array;
  mReim: Float64Array; mReimLo: Float64Array; mReimHi: Float64Array; n: Float64Array;
  nLo: Float64Array; nHi: Float64Array; nVar: Float64Array; nReim: Float64Array;
  nPeaks: Float64Array; peakCount: Float64Array; nFit: Float64Array; etaFit: Float64Array;
  fitCount: Float64Array; M: Float64Array; MLo: Float64Array; MHi: Float64Array;
  snrDb: Float64Array; yDirDb: Float64Array;
  massReason: string; alphaFit: number; alphaFitLo: number; alphaFitHi: number;
  alphaFitModes: number;
  /** The line's mobility curve in dB; empty for the pooled line. */
  curveF: Float64Array; curveDb: Float64Array;
}

export interface OverlapResult {
  fc: Float64Array; fLo: Float64Array; fHi: Float64Array;
  bands: 'octave' | 'third-octave'; settings: Record<string, unknown>;
  lines: OverlapLine[]; pooled: OverlapLine | null; pooledRefused: string;
  timeRecord: boolean[];
}

export interface OverlapEvidence {
  lagsHz: Float64Array; rho: Float64Array; rhoFit: Float64Array; wHz: number; hwBins: number;
  curve: {
    mGrid: Float64Array; med: Float64Array; lo: Float64Array; hi: Float64Array;
    others: Record<string, Float64Array>;
  };
  stat: number; m: number; mLo: number; mHi: number; lowerBound: boolean;
  f: Float64Array; magDb: Float64Array; peaks: number[]; fitFn: Float64Array;
  regime: Regime; reason: string;
}

/** A value by key from a plain object or a `Map`. */
function mval(v: unknown, k: string): unknown {
  if (v == null) return undefined;
  return v instanceof Map ? v.get(k) : (v as Record<string, unknown>)[k];
}

/** A scalar: null/undefined → NaN, 'inf' → Infinity, '-inf' → -Infinity, a number as is. */
export function scalar(v: unknown): number {
  if (v == null) return NaN;
  if (v === 'inf') return Infinity;
  if (v === '-inf') return -Infinity;
  return Number(v);
}

const str = (v: unknown): string => (v == null ? '' : String(v));

/** A marshalled array (or a plain number array) as a fresh Float64Array; missing → empty. */
function f64(v: unknown): Float64Array {
  if (v == null) return new Float64Array(0);
  const d = Array.isArray(v) || ArrayBuffer.isView(v) ? v : mval(v, 'data');
  if (d == null) return new Float64Array(0);
  return Float64Array.from(d as ArrayLike<number>, (x) => scalar(x));
}

/** A marshalled bool array (float64 0/1) or a plain bool list as boolean[]. */
function bools(v: unknown): boolean[] {
  if (v == null) return [];
  const d = Array.isArray(v) || ArrayBuffer.isView(v) ? v : mval(v, 'data');
  return Array.from((d ?? []) as ArrayLike<unknown>, (x) => !!Number(x));
}

function strs(v: unknown): string[] {
  return v == null ? [] : Array.from(v as ArrayLike<unknown>, str);
}

/** A plain object or Map as a plain record (shallow, values left as they are). */
function record(v: unknown): Record<string, unknown> {
  if (v == null) return {};
  if (v instanceof Map) return Object.fromEntries(v.entries()) as Record<string, unknown>;
  return { ...(v as Record<string, unknown>) };
}

/** Decode one line dict (a real line, or the pooled one without a curve). */
function decodeLine(raw: unknown): OverlapLine {
  const a = (k: string) => f64(mval(raw, k));
  const sug = mval(raw, 'suggested_type');
  return {
    label: str(mval(raw, 'label')),
    kind: (mval(raw, 'kind') === 'point' ? 'point' : 'transfer'),
    kindFraction: scalar(mval(raw, 'kind_fraction')),
    kindUndecided: !!mval(raw, 'kind_undecided'),
    polarityFlipped: !!mval(raw, 'polarity_flipped'),
    measurementType: str(mval(raw, 'measurement_type')),
    suggestedType: sug == null ? null : String(sug),
    regime: strs(mval(raw, 'regime')) as Regime[],
    reason: strs(mval(raw, 'reason')),
    mRoute: strs(mval(raw, 'm_route')), nRoute: strs(mval(raw, 'n_route')),
    mLowerBound: bools(mval(raw, 'm_lower_bound')),
    etaDecayTrusted: bools(mval(raw, 'eta_decay_trusted')),
    nBins: a('n_bins'), hwBins: a('hw_bins'), eta: a('eta'), etaLo: a('eta_lo'),
    etaHi: a('eta_hi'), etaDecay: a('eta_decay'), m: a('m'), mLo: a('m_lo'), mHi: a('m_hi'),
    mVar: a('m_var'), mVarLo: a('m_var_lo'), mVarHi: a('m_var_hi'), mReim: a('m_reim'),
    mReimLo: a('m_reim_lo'), mReimHi: a('m_reim_hi'), n: a('n'), nLo: a('n_lo'), nHi: a('n_hi'),
    nVar: a('n_var'), nReim: a('n_reim'), nPeaks: a('n_peaks'), peakCount: a('peak_count'),
    nFit: a('n_fit'), etaFit: a('eta_fit'), fitCount: a('fit_count'), M: a('M'), MLo: a('M_lo'),
    MHi: a('M_hi'), snrDb: a('snr_db'), yDirDb: a('y_dir_db'),
    massReason: str(mval(raw, 'mass_reason')),
    alphaFit: scalar(mval(raw, 'alpha_fit')), alphaFitLo: scalar(mval(raw, 'alpha_fit_lo')),
    alphaFitHi: scalar(mval(raw, 'alpha_fit_hi')),
    alphaFitModes: scalar(mval(raw, 'alpha_fit_modes')),
    curveF: a('curve_f'), curveDb: a('curve_db'),
  };
}

/** Decode the return value of the `calc_overlap` engine op. */
export function decodeOverlapResult(raw: unknown): OverlapResult {
  const lines = mval(raw, 'lines');
  const pooled = mval(raw, 'pooled');
  return {
    fc: f64(mval(raw, 'fc')), fLo: f64(mval(raw, 'f_lo')), fHi: f64(mval(raw, 'f_hi')),
    bands: mval(raw, 'bands') === 'octave' ? 'octave' : 'third-octave',
    settings: record(mval(raw, 'settings')),
    lines: lines == null ? [] : Array.from(lines as ArrayLike<unknown>, decodeLine),
    pooled: pooled == null ? null : decodeLine(pooled),
    pooledRefused: str(mval(raw, 'pooled_refused')),
    timeRecord: bools(mval(raw, 'time_record')),
  };
}

/** Decode the return value of the `calc_overlap_evidence` engine op. */
export function decodeEvidence(raw: unknown): OverlapEvidence {
  const c = mval(raw, 'curve');
  const others: Record<string, Float64Array> = {};
  for (const [k, v] of Object.entries(record(mval(c, 'others')))) others[k] = f64(v);
  return {
    lagsHz: f64(mval(raw, 'lags_hz')), rho: f64(mval(raw, 'rho')),
    rhoFit: f64(mval(raw, 'rho_fit')), wHz: scalar(mval(raw, 'w_hz')),
    hwBins: scalar(mval(raw, 'hw_bins')),
    curve: {
      mGrid: f64(mval(c, 'm_grid')), med: f64(mval(c, 'med')), lo: f64(mval(c, 'lo')),
      hi: f64(mval(c, 'hi')), others,
    },
    stat: scalar(mval(raw, 'stat')), m: scalar(mval(raw, 'm')), mLo: scalar(mval(raw, 'm_lo')),
    mHi: scalar(mval(raw, 'm_hi')), lowerBound: !!mval(raw, 'lower_bound'),
    f: f64(mval(raw, 'f')), magDb: f64(mval(raw, 'mag_db')),
    peaks: Array.from(f64(mval(raw, 'peaks'))), fitFn: f64(mval(raw, 'fit_fn')),
    regime: str(mval(raw, 'regime')) as Regime, reason: str(mval(raw, 'reason')),
  };
}
