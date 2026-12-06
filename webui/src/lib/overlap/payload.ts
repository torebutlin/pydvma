/**
 * The overlap tool's inputs and the payload the engine ops `calc_overlap` and
 * `calc_overlap_evidence` take (`pydvma/engine.py`).
 *
 * The lines are the TF lines the TF view shows (`actions.overlapInputs`
 * gathers them), each with its calibration applied, so the band results and
 * the mass come out in the units on screen. Bulk numbers cross as
 * `Float64Array`s only, and an unset optional key is left out of the payload
 * (never sent as null), as every engine payload in the app.
 */
import type { MarshalledArray } from '../plot/model';
import type { FitTarget } from '../stores/modal';

/** What the overlap card asks for. */
export interface OverlapSettings {
  /** 'each': one estimate per line; 'pooled': also one over every line. */
  mode: 'each' | 'pooled';
  /** The FRF kind: driving point, transfer, or read from the data. */
  kind: 'auto' | 'point' | 'transfer';
  /** What the TF measures (acceleration, velocity, displacement), or read from the data. */
  measuredAs: 'auto' | 'acc' | 'vel' | 'dsp';
  bands: 'octave' | 'third-octave';
  /** The mode-spacing statistics: Wigner–Dyson (`'wl'`), Poisson (`'random'`) or even. */
  spacing: 'wl' | 'random' | 'even';
  /** Mode-shape kurtosis. */
  alpha: number;
  /** The band range in Hz; sent only when both ends are set. */
  fMin: number | null;
  fMax: number | null;
  /** Also estimate the loss factor from each band's decay. */
  bandDecay: boolean;
}

export const DEFAULT_OVERLAP_SETTINGS: OverlapSettings = {
  mode: 'each', kind: 'auto', measuredAs: 'auto', bands: 'third-octave', spacing: 'wl',
  alpha: 3, fMin: null, fMax: null, bandDecay: false,
};

/** The smallest kurtosis α the core accepts for a mode-spacing statistic. */
export function alphaMin(spacing: OverlapSettings['spacing']): number {
  return spacing === 'random' ? 0.01 : 1.01;
}

/** `alpha` if valid for `spacing`, else the default (3). */
export function alphaFor(spacing: OverlapSettings['spacing'], alpha: number): number {
  return Number.isFinite(alpha) && alpha >= alphaMin(spacing) ? alpha : DEFAULT_OVERLAP_SETTINGS.alpha;
}

/** One TF line as the TF view shows it. */
export interface OverlapLineInput {
  setId: number;
  /** The line's output (source) channel. */
  ch: number;
  /** The line's legend label and colour. */
  label: string;
  color: string;
  freq: Float64Array;
  /**
   * The complex TF, interleaved re/im, calibrated as displayed; the x(iω)
   * display power is not applied (as for the modal fit).
   */
  tf: Float64Array;
  coherence: Float64Array | null;
  /** The displayed unit, e.g. `(m/s²)/N`, or null when the line has none. */
  unit: string | null;
  /**
   * The record the TF came from (one-frame TFs only): the force channel and
   * the response channel, the response scaled by the line's display factor
   * so that response over force is in the TF's units.
   */
  time: { fs: number; force: Float64Array; response: Float64Array } | null;
  /** The line's column of the modal fit, or null when the fit does not cover it. */
  fitColumn: number | null;
}

export interface OverlapInputs {
  lines: OverlapLineInput[];
  /** Visible lines the tool cannot take, each `<label> (<reason>)`. */
  leftOut: string[];
  /** The measurement type 'auto' falls back to: the modal fit's. */
  fallbackType: 'acc' | 'vel' | 'dsp';
  /**
   * The modal model's matrix when `fitColumn`s were taken from it, else
   * null: snapshotted with the lines, so a result and its evidence are
   * computed against the same model.
   */
  fitMatrix: MarshalledArray | null;
}

/**
 * Whether a frequency axis is uniform, the test the overlap core applies: at
 * least two bins, a positive step `(f[n-1] - f[0]) / (n - 1)`, and the bin
 * spacings differing by at most `1e-6` of it. A non-finite bin fails. A BLA
 * estimate, which keeps only its excited bins, usually fails.
 */
export function isUniformAxis(f: ArrayLike<number>): boolean {
  const n = f.length;
  if (n < 2) return false;
  const step = (f[n - 1] - f[0]) / (n - 1);
  if (!(step > 0) || !Number.isFinite(step)) return false;
  let lo = Infinity;
  let hi = -Infinity;
  for (let i = 1; i < n; i++) {
    const d = f[i] - f[i - 1];
    if (!Number.isFinite(d)) return false;
    if (d < lo) lo = d;
    if (d > hi) hi = d;
  }
  return hi - lo <= 1e-6 * step;
}

/**
 * Whether a TF's settings give one frame over the whole record: averaging
 * 'none', or 'within' with one frame. Only then is the time record the TF's
 * own, which the noise gate needs (an 'across' TF averages other sets).
 */
export function oneFrameTf(s: { averaging: string; nFrames: number }): boolean {
  return s.averaging === 'none' || (s.averaging === 'within' && s.nFrames === 1);
}

/**
 * The column of the modal model that fits line (`setId`, `ch`), or null when
 * the model does not cover it. Columns run target by target, each target's
 * fitted channels in order — the order of `fitColumnLabels`
 * (`lib/stores/modal.ts`).
 */
export function fitColumnFor(
  targets: Pick<FitTarget, 'setId' | 'chIn' | 'nCols' | 'chans'>[],
  setId: number, ch: number,
): number | null {
  let col = 0;
  for (const t of targets) {
    const chans = t.chans ?? Array.from({ length: t.nCols },
      (_, k) => (t.chIn === null || k < t.chIn ? k : k + 1));
    for (const c of chans) {
      if (t.setId === setId && c === ch) return col;
      col += 1;
    }
  }
  return null;
}

/**
 * The payload of `calc_overlap` (`calc_overlap_evidence` adds `band` and
 * `line`). Settings map to the engine's argument names; a line's
 * `coherence`, `unit`, `time` and `fit_column` are left out when unset;
 * `f_min`/`f_max` go only when both ends are finite; `fit` goes only when
 * `fitMatrix` is given and some line has a column of it, its data as a
 * `Float64Array`.
 */
export function overlapPayload(
  lines: OverlapLineInput[], s: OverlapSettings, fallbackType: string,
  fitMatrix: MarshalledArray | null,
): Record<string, unknown> {
  const out: Record<string, unknown> = {
    lines: lines.map((l) => {
      const ln: Record<string, unknown> = { label: l.label, freq_axis: l.freq, tf: l.tf };
      if (l.coherence) ln.coherence = l.coherence;
      if (l.unit !== null) ln.unit = l.unit;
      if (l.time) ln.time = { fs: l.time.fs, force: l.time.force, response: l.time.response };
      if (l.fitColumn !== null) ln.fit_column = l.fitColumn;
      return ln;
    }),
    measurement_type: s.measuredAs,
    fallback_type: fallbackType,
    frf_kind: s.kind,
    bands: s.bands,
    spacing: s.spacing,
    alpha: s.alpha,
    band_decay: s.bandDecay,
    pooled: s.mode === 'pooled',
  };
  const finite = (v: number | null): v is number => v !== null && Number.isFinite(v);
  if (finite(s.fMin) && finite(s.fMax)) {
    out.f_min = s.fMin;
    out.f_max = s.fMax;
  }
  if (fitMatrix && lines.some((l) => l.fitColumn !== null)) {
    const data = fitMatrix.data instanceof Float64Array ? fitMatrix.data : Float64Array.from(fitMatrix.data);
    out.fit = { M: { shape: fitMatrix.shape.slice(), data, complex: fitMatrix.complex } };
  }
  return out;
}
