/**
 * Pure plot-model assembly (Task 12). Turns the working dataset + the
 * selection's tri-state/colour state + the active view into a
 * `PlotModel` for `buildPlot`. This is the ONE place display transforms
 * (dB magnitude, phase, real/imag, Nyquist re/im) are applied — the
 * maths (FFT/PSD/TF/sono) always runs in the pyodide worker and crosses
 * as complex arrays; here we only reshape and re-express them for a
 * pane. Kept free of Svelte and worker imports so it is node-testable
 * (`tests/plot/model.test.ts`) — the heart of the integration, verified
 * fast, away from the slow @engine e2e.
 *
 * Marshalling convention (worker A8): every array arrives as
 * `{ shape, data (flat Float64Array, row-major), complex }`; complex is
 * INTERLEAVED `[re, im, re, im, …]`. `decodeArray` is the single decoder.
 */
import { dataExtent, DB_FLOOR, type PlotLine, type PlotModel } from './build';
import type { TfPlotType } from '../stores/viewstate';
import { bandLevels, P_REF, weightingDb, type BandKind, type Weighting } from '../analysis/acoustics';
import { tfColumn } from './tfChannels';
import { composeTfUnit, splitTfUnit, tfCalLine, wrapUnit, type TfCal } from '../model/calibration';

/** The flat `{shape, data, complex}` dict every worker array crosses as. */
export interface MarshalledArray {
  shape: number[];
  data: Float64Array | number[];
  complex: boolean;
}

/** Decoded array: real part always present; imag present only for complex. */
export interface DecodedArray {
  shape: number[];
  re: Float64Array;
  im?: Float64Array;
}

/**
 * Decode a marshalled worker array into real (and, for complex, imag)
 * parts. Real arrays pass `data` straight through as `re`; complex
 * arrays de-interleave `[re, im, …]` into two half-length buffers. The
 * declared `shape` is row-major (`.ravel(order='C')`) regardless of the
 * source array's memory order, so it is carried through untouched.
 */
export function decodeArray(a: MarshalledArray): DecodedArray {
  const data = a.data instanceof Float64Array ? a.data : Float64Array.from(a.data);
  if (!a.complex) return { shape: a.shape, re: data };
  const n = data.length >> 1;
  const re = new Float64Array(n);
  const im = new Float64Array(n);
  for (let i = 0; i < n; i++) { re[i] = data[2 * i]; im[i] = data[2 * i + 1]; }
  return { shape: a.shape, re, im };
}

/** Tri-state → line opacity (off excluded upstream, never emitted). */
export type LineState = 'on' | 'fade';
const OPACITY: Record<LineState, number> = { on: 1.0, fade: 0.35 };

/**
 * Which spectral quantity a frequency-view line represents.
 *
 * `'power'` and `'density'` are the SAME computed data (`SetArrays.psd`, one
 * `calc_psd` per set) shown as two different quantities:
 *   - `'power'` — the power SPECTRUM, mean-square amplitude per bin, `unit²`.
 *     Its level scales with the resolution: halve Δf and a broadband floor
 *     drops 3 dB, because each bin now collects half the band.
 *   - `'density'` — the power spectral DENSITY, `unit²/Hz`, obtained by
 *     dividing by the window's effective noise bandwidth (`psd.enbw`). Its
 *     level does NOT move with the resolution, which is the whole point of a
 *     density and the reason a noise floor is quoted this way.
 * A discrete peak reads correctly on `'power'` (a sine gives A²/2); broadband
 * noise reads correctly on `'density'`.
 *
 * LEGACY `'psd'`: saved view state written before the split used `'psd'` for
 * what is now `'power'` (it was mislabelled `unit²/Hz` on the axis). It
 * migrates to `'power'` on load (`migrateFreqMode`) — deliberately NOT reused
 * for the density, which would silently change what a saved file means.
 */
export type FreqMode = 'fft' | 'power' | 'density' | 'csd';

/**
 * Normalise a persisted / external frequency mode onto the current set.
 *
 * The one place the legacy `'psd'` spelling is understood, so a file saved
 * before the power/density split reopens showing the quantity it showed then.
 * Anything unrecognised falls back to `'fft'`.
 */
export function migrateFreqMode(mode: string | undefined | null): FreqMode {
  if (mode === 'psd') return 'power';
  return mode === 'fft' || mode === 'power' || mode === 'density' || mode === 'csd'
    ? mode
    : 'fft';
}

/** Whether `mode` draws the auto-power slice (either of its two quantities). */
export function isAutoPowerMode(mode: FreqMode): boolean {
  return mode === 'power' || mode === 'density';
}

/**
 * One channel of one set, tagged with the render state the selection
 * store resolved for it. `state === 'off'` lines are dropped BEFORE
 * this list reaches `buildPlotModel`, so only `'on'`/`'fade'` appear.
 */
export interface VisibleLine {
  setId: number; ch: number; state: LineState; color: string;
  /**
   * Draw this line DASHED (round-5 item 13). Set for the modal-fit pseudo-set's
   * reconstruction lines so a recon reads as a fit of the measured line it
   * mirrors (same colour, dashed) even though it flows through the normal
   * visible-line pipeline. Absent/false ⇒ solid (every measured line).
   */
  dashed?: boolean;
  /**
   * Stroke width in px — the line's weight from the tray card's ⋯ pop-up
   * (`LINE_WEIGHT_PX`). Absent ⇒ `DEFAULT_LINE_WIDTH`. Applies to the
   * measured lines of every view; the overlays drawn for a line (coherence,
   * σ, octave bands) keep their own widths.
   */
  width?: number;
}

/** The measured lines' long-standing stroke width, px. */
export const DEFAULT_LINE_WIDTH = 1.5;

/**
 * A set's derived arrays, already decoded from the worker marshalling.
 * Only the arrays relevant to the active view need be present; a set
 * with no array for the active view contributes no lines (empty pane,
 * no throw). The `tf` slice's `data` is `(Nf, Nout)` where `Nout =
 * nChannels − 1` (the input channel is dropped) — see its field doc.
 */
export interface SetArrays {
  setId: number;
  time?: { axis: Float64Array; data: DecodedArray };          // TimeData: data (Ns, Nc)
  freq?: { axis: Float64Array; data: DecodedArray };          // FFT: freq_data (Nf, Nc) complex
  /**
   * Auto-power slice: `data` is `psd (Nc, Nf)` real — a power SPECTRUM in
   * `unit²` (scipy `scaling='spectrum'`), NOT a density.
   *
   * `enbw` is the analysis window's effective noise bandwidth in Hz
   * (`fs·Σw²/(Σw)²`, computed by `analysis.calculate_cross_spectrum_matrix`
   * and returned by `engine.calc_psd`). It is the ONE number that converts
   * the spectrum into a spectral density — `density = data / enbw` — so the
   * `'power'` and `'density'` modes render from this same slice with no
   * second compute. Absent (or 0) on a slice produced before it was
   * recorded: the density mode then has nothing honest to draw and skips
   * the line rather than plotting a spectrum under a `unit²/Hz` label.
   */
  psd?: { axis: Float64Array; data: DecodedArray; enbw?: number };
  /**
   * CSD slice (round-5 item 7). `data` is the COHERENCE matrix `Cxy (Nc, Nc,
   * Nf)` real; combined with the auto-power (`psd`) it reconstructs the
   * cross-spectrum MAGNITUDE for the selected pair `(i, j)` — the convention
   * is `S_xy = Pxy[i,j] = E[X_i* · X_j]` (pydvma's
   * `calculate_cross_spectrum_matrix`, `scipy.signal.csd(x_i, y_j)`), and
   * `|Pxy[i,j]|² = Cxy[i,j] · Pxx[i] · Pxx[j]`. `i`/`j` are the user-chosen
   * pair (defaults 0/1); the model draws ONE line per set — the pair line,
   * carried on the Y channel `j`. Absent `i`/`j` fall back to 0/1.
   */
  csd?: { axis: Float64Array; data: DecodedArray; i?: number; j?: number };
  /**
   * TF slice. `data` is `tf_data (Nf, Nout)`. `chIn` selects the geometry:
   *   - a NUMBER: `calculate_tf` DROPPED that input channel, so `Nout =
   *     nChannels − 1` OUTPUT columns in ascending order; the model remaps
   *     each visible source channel to its output column and skips the input
   *     line (Task R4). `nChannels` falls back to `Nout + 1` when absent.
   *   - `null`: an ORPHAN TF (a loaded TF-only file with no measured input,
   *     round-5 item 3) — nothing was dropped, so `Nout = nChannels` and each
   *     source channel maps to its OWN column (identity, via `tfColumn`).
   * `nChannels` is the source channel count either way.
   */
  tf?: {
    axis: Float64Array; data: DecodedArray; coherence?: DecodedArray;
    chIn?: number | null; nChannels?: number;
    /**
     * Schoukens BLA uncertainty pair (`calculate_bla`), present only on BLA
     * sets: `sigmaNl` is the per-realisation NONLINEAR-DISTORTION standard
     * deviation and `sigmaN` the per-realisation MEASUREMENT-NOISE one, both
     * REAL arrays of the same `(Nf, Nout)` shape as `data` and both in LINEAR
     * FRF units (the units of `abs(tf_data)`) — so they map onto the dB axis
     * as `20*log10(σ)` with NO further square root, EXCEPT at a bin the
     * engine floored to exactly 0 (`calc_bla` floors σ²_NL at 0 by
     * construction), where `buildPlotModel`'s σ block maps the bin to NaN
     * (a gap) rather than plotting `log10(0)`'s arbitrary dB floor — see
     * that block's own comment. They are the level of distortion/noise in
     * ONE realisation, not the error bar on the plotted BLA, which is
     * `sqrt(M)` smaller. Stored here (rather than beside the TF slice) so
     * the σ overlay reads them through the same per-set lookup as the curve
     * they annotate.
     */
    sigmaNl?: DecodedArray; sigmaN?: DecodedArray;
  };
  /** Sonogram magnitude image (Nf, Nt) plus its two axes (canvas heat layer). */
  sono?: { timeAxis: Float64Array; freqAxis: Float64Array; data: DecodedArray };
  /**
   * CALIBRATION SEAM (Wave-A; a calibration agent wires the UI/persistence).
   * Per-SOURCE-CHANNEL multiplier applied at DISPLAY time, mirroring Qt
   * (`plotting.py:267/271/299`): `value × calFactors[ch]`. Absent / `undefined`
   * ⇒ ALL-ONES ⇒ identity, so today's behaviour is unchanged. Semantics per
   * branch (see `calOf` / `calRatio`):
   *   - time / FFT: the signal / complex spectrum is scaled by `cal[ch]`
   *     (an AMPLITUDE factor) before the dB/linear/phase transform;
   *   - PSD: power, so the amplitude factor enters SQUARED — `× cal[ch]²`;
   *   - CSD: the plotted quantity is the cross-spectrum MAGNITUDE
   *     `|S_xy| = sqrt(Cxy · Pxx_i · Pxx_j)`, which carries `unit_i · unit_j`
   *     — the dimensionless coherence contributes nothing and the two
   *     auto-powers bring one `cal²` each, so the display factor is
   *     `cal[i] · cal[j]` (see `calPair`). COHERENCE ITSELF is a normalised
   *     ratio and is cal-INVARIANT by construction: the fallback branch (no
   *     sibling `psd` slice, so `sqrt(Cxy)` is all there is) and the TF
   *     view's coherence overlay both take NO cal factor;
   *   - TF: each output column is scaled by the RATIO `cal[out]/cal[in]`
   *     (Qt stores this ratio on the TfData; the webui derives it from the
   *     source cal factors), applied to BOTH the measured line and its modal
   *     reconstruction overlay so they stay in engineering-unit lock-step.
   * Indexed by SOURCE channel (0..nChannels−1), same index space as `visible`.
   */
  calFactors?: number[];
  /**
   * TRANSFER-FUNCTION CALIBRATION: a factor on the RATIO itself, for when a
   * TF can be calibrated (a free mass, `|a/F| = 1/m`) but neither transducer
   * can. Where a line is set (and was set against this TF's input channel —
   * `tfCalLine`), its `factor` REPLACES `cal[out]/cal[in]` for that TF line
   * and its `num`/`den` replace the channel units in the axis label. Every
   * other view (time, FFT, PSD, CSD) keeps `calFactors`: this calibrates the
   * ratio, not either sensor. Absent ⇒ the channel ratio, unchanged. See
   * `lib/model/calibration.ts` `TfCal`.
   */
  tfCal?: TfCal;
  /**
   * Per-SOURCE-CHANNEL engineering unit string (round-4 item 6), used ONLY to
   * annotate plot axis labels — never to transform data. Indexed by source
   * channel like `calFactors`. Sourced from the `.dvma`/`.npy` `units` meta
   * (the same field the Calibrate dialog persists). Absent, empty, or the
   * uncalibrated default (`'V'`, see `DEFAULT_UNIT`) are treated as "no
   * meaningful unit" so the label keeps its plain fallback ('Amplitude',
   * 'Magnitude', '|H|'); a shared non-default unit across all VISIBLE channels
   * is surfaced in the axis label. See `commonUnit` / `tfRatioUnit`.
   */
  units?: string[];
  /**
   * Whether this set's samples are known to be true VOLTS
   * (`calibration.capturedInVolts`, judged from the capture settings: an NI AI
   * task, or a soundcard whose `VmaxSC` has been characterised).
   *
   * It exists because `'V'` is doing two jobs. As the uncalibrated default it
   * means "no unit stated" — a Web Audio capture wears it over normalised
   * 0–1 samples — and the axis rightly stays a plain 'Amplitude'. But a
   * capture from a card that really delivers volts wears the SAME string over
   * numbers that genuinely are volts, and there the axis should say `(V)`.
   * This flag is the only thing that tells the two apart, so it lets `'V'`
   * count as a meaningful unit for THIS set alone. Absent / false keeps the
   * old behaviour exactly.
   */
  unitsAreVolts?: boolean;
  /**
   * x(iω) DISPLAY POWER (Qt's Scaling tool `multiply_by_power_of_iw`, but
   * NON-DESTRUCTIVE — a per-set display multiplier, never a mutation of the
   * stored arrays). An integer `p` in `[-2, +2]`; the complex FFT / TF value is
   * multiplied by `(iω)^p` (ω = 2πf) at DISPLAY time BEFORE the plot-type
   * transform, so `+1` differentiates (displacement→velocity→acceleration) and
   * `-1` integrates. Absent / `0` ⇒ identity (today's behaviour). Applied to
   * the FFT sub-mode of the frequency view and to every TF plot type (mag /
   * phase / real / imag / Nyquist) — NOT to the power spectrum or CSD.
   * The DC bin (f = 0) maps to 0 for any `p ≠ 0` (Qt sets `iw[0]=inf`). The
   * axis unit label follows the derivative order (`m` → `m/s` → `m/s²`). This
   * display power does NOT feed the modal fit — the fit always reads the RAW TF
   * with its own `measurement_type` (see `calc_fit` / FitCard docs). Indexed
   * per SET (all channels of a set share one power).
   */
  iwPower?: number;
}

/**
 * Units that carry NO engineering meaning for labelling: absent/empty, or the
 * uncalibrated default `'V'` (round-4 decision — "keep 'Amplitude' when units
 * are absent/all default"). Compared case-insensitively after trimming.
 */
const DEFAULT_UNITS = new Set(['', 'v']);

/**
 * A channel's unit if it is meaningful (non-default), else `null`.
 *
 * `voltsAreReal` lifts `'V'` out of the default set for a set whose samples
 * are known to be volts (`SetArrays.unitsAreVolts`) — the one case where the
 * placeholder string and a genuine engineering unit coincide. Everything else
 * is unchanged: an empty unit is never meaningful, and a set that has not said
 * its samples are volts keeps the plain 'Amplitude' fallback.
 */
function meaningfulUnit(u: string | undefined, voltsAreReal = false): string | null {
  if (typeof u !== 'string') return null;
  const t = u.trim();
  if (voltsAreReal && t.toLowerCase() === 'v') return t;
  return DEFAULT_UNITS.has(t.toLowerCase()) ? null : t;
}

/** Superscript glyphs for a signed integer exponent (matches the 'm/s²' style). */
const SUPERSCRIPT: Record<string, string> = {
  '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴',
  '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹', '-': '⁻',
};
/** Render `n` as a unit-exponent superscript (`2` → `²`, `-1` → `⁻¹`). */
function superscript(n: number): string {
  return String(n).split('').map((c) => SUPERSCRIPT[c] ?? c).join('');
}

/**
 * Apply `p` differentiations (×(iω)^p) to an engineering unit's TIME dimension:
 * each `+1` divides by seconds (d/dt), each `−1` multiplies by seconds (∫dt).
 * The unit is modelled as `base / s^k`; `p` shifts `k` by `p` and the result is
 * re-rendered in the stored superscript style — so the axis label follows the
 * derivative ladder as the x(iω) power changes:
 *
 *   'm'    (+1 → 'm/s',  +2 → 'm/s²')      integrating 'm/s²' (−1 → 'm/s', −2 → 'm')
 *   'N'    (+1 → 'N/s')                     'Pa' (−1 → 'Pa·s')
 *
 * `p === 0` returns the unit unchanged. The recognised suffixes are `/s`,
 * `/sⁿ` (ASCII `/s2` or superscript), and `·s`, `·sⁿ`; anything else is treated
 * as `k = 0` (a bare base). A resulting `k === 0` drops the suffix.
 */
export function differentiateUnit(unit: string, p: number): string {
  if (!p) return unit;
  // Parse a trailing seconds factor into (base, k) where the unit is base/s^k.
  let base = unit;
  let k = 0;
  // Normalise superscript digits back to ASCII for parsing.
  const deSup = (s: string) =>
    s.replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹]/g, (c) => String('⁰¹²³⁴⁵⁶⁷⁸⁹'.indexOf(c)));
  const m = unit.match(/^(.*?)([/·])s((?:[⁰¹²³⁴⁵⁶⁷⁸⁹]+)|\d+)?$/u);
  if (m) {
    base = m[1];
    const order = m[3] ? parseInt(deSup(m[3]), 10) : 1;
    k = m[2] === '/' ? order : -order;
  }
  const nk = k + p;
  if (nk === 0) return base;
  if (nk > 0) return `${base}/s${nk === 1 ? '' : superscript(nk)}`;
  const a = -nk;
  return `${base}·s${a === 1 ? '' : superscript(a)}`;
}

/**
 * Complex multiplier `(iω)^p` (ω = 2πf) for the x(iω) display transform
 * (round-6 Qt-parity Scaling tool). `i^p` is an exact 90° rotation for integer
 * `p`; `ω^p` scales the magnitude. The DC bin (f = 0) collapses to 0 for any
 * `p ≠ 0` — mirroring Qt's `iw[0]=inf` (∫) / `ω=0` (d/dt) so a divide-by-zero
 * never leaks. `p === 0` is identity. Returns `[re, im]` of the multiplier.
 */
export function iwFactor(f: number, p: number): [number, number] {
  if (!p) return [1, 0];
  const w = 2 * Math.PI * f;
  if (w === 0) return [0, 0];             // DC: 0 for differentiate AND integrate
  const mag = Math.pow(w, p);
  // i^p for integer p: 0→(1,0) 1→(0,1) 2→(-1,0) 3→(0,-1), period 4.
  const r = ((p % 4) + 4) % 4;
  const rot: [number, number] = r === 0 ? [1, 0] : r === 1 ? [0, 1] : r === 2 ? [-1, 0] : [0, -1];
  return [mag * rot[0], mag * rot[1]];
}

/**
 * The single engineering unit shared by ALL visible channels, or `null` when
 * the sets disagree or any visible channel has no meaningful unit. Drives the
 * time/frequency amplitude labels: `null` → the plain fallback (matching the
 * pre-item-6 behaviour), a value → e.g. `Amplitude (m/s²)`.
 */
function commonUnit(byId: Map<number, SetArrays>, visible: VisibleLine[], applyIw = false): string | null {
  let unit: string | null = null;
  for (const v of visible) {
    const set = byId.get(v.setId);
    let u = meaningfulUnit(set?.units?.[v.ch], set?.unitsAreVolts);
    if (!u) return null;                 // absent/default on any line → no label unit
    // x(iω) power shifts the unit along the derivative ladder (fft only).
    if (applyIw && set?.iwPower) u = differentiateUnit(u, set.iwPower);
    if (unit === null) unit = u;
    else if (unit !== u) return null;    // mixed real units → plain fallback
  }
  return unit;
}

/**
 * One TF line's unit as numerator over denominator, each `null` when it says
 * nothing (absent, or the uncalibrated placeholder — `meaningfulUnit`).
 *
 * Resolution order:
 *   1. the set's TF calibration line, when one applies (`tfCalLine`) — the
 *      user stated what the calibrated ratio is, and the channel units
 *      describe numbers this line no longer shows;
 *   2. an ORPHAN TF (`chIn === null`, a TF-only file) has no input channel to
 *      build a ratio from, but its stored unit IS the ratio (python's
 *      `"(m/s²)/N"`), so it is split back (`splitTfUnit`);
 *   3. otherwise the output and input channels' own units.
 */
function tfLineUnits(
  set: SetArrays | undefined, ch: number, chIn: number | null,
): { num: string | null; den: string | null } {
  const volts = set?.unitsAreVolts;
  const line = tfCalLine(set?.tfCal, ch, chIn);
  if (line) return { num: meaningfulUnit(line.num, volts), den: meaningfulUnit(line.den, volts) };
  if (chIn === null) {
    const r = splitTfUnit(set?.units?.[ch]);
    return r
      ? { num: meaningfulUnit(r.num, volts), den: meaningfulUnit(r.den, volts) }
      : { num: null, den: null };
  }
  return { num: meaningfulUnit(set?.units?.[ch], volts), den: meaningfulUnit(set?.units?.[chIn], volts) };
}

/**
 * One TF line's displayed unit as one string, e.g. `(m/s²)/N`
 * (`composeTfUnit`), resolved as `tfLineUnits` resolves it: the TF
 * calibration line's numerator and denominator when one applies, else the
 * output and input channels' units (an orphan TF's own stored ratio). `null`
 * unless both halves are meaningful, as the TF axis keeps its plain `|H|`
 * then. Without the x(iω) display power, like the modal fit.
 */
export function tfLineUnit(set: SetArrays | undefined, ch: number, chIn: number | null): string | null {
  const { num, den } = tfLineUnits(set, ch, chIn);
  return num && den ? composeTfUnit(num, den) : null;
}

/**
 * The TF ratio unit `out/in` when determinable: every visible line has a
 * meaningful numerator and denominator (`tfLineUnits`), and they all agree.
 * Otherwise `null` (label keeps `|H|`). e.g. an accel-over-force TF →
 * `(m/s²)/N`.
 */
function tfRatioUnit(byId: Map<number, SetArrays>, visible: VisibleLine[]): string | null {
  let outU: string | null = null, inU: string | null = null;
  for (const v of visible) {
    const set = byId.get(v.setId);
    const t = set?.tf;
    if (!t) continue;                    // no TF for this line → contributes nothing
    const lu = tfLineUnits(set, v.ch, t.chIn === undefined ? 0 : t.chIn);
    let o = lu.num;
    const i = lu.den;
    if (!o || !i) return null;
    // x(iω) power multiplies the whole TF (a ratio), shifting the NUMERATOR's
    // derivative order — (m/s²)/N integrated once reads (m/s)/N.
    if (set?.iwPower) o = differentiateUnit(o, set.iwPower);
    if (outU === null) outU = o; else if (outU !== o) return null;
    if (inU === null) inU = i; else if (inU !== i) return null;
  }
  return outU && inU ? `${wrapUnit(outU)}/${wrapUnit(inU)}` : null;
}

/** Per-source-channel display cal factor for a set (default 1 = identity). */
function calOf(set: SetArrays | undefined, ch: number): number {
  const c = set?.calFactors?.[ch];
  return typeof c === 'number' && Number.isFinite(c) ? c : 1;
}

/**
 * TF display cal RATIO for output channel `out` against input `chIn`: the
 * set's TF calibration for that line when one applies (`SetArrays.tfCal`),
 * else `cal[out]/cal[in]` (Qt's `TfData.channel_cal_factors` semantics).
 * Default 1 when either factor is absent. An ORPHAN TF (`chIn === null`) has
 * no input channel to normalise against, so the ratio is just `cal[out]`
 * (divisor 1) — which for a TF-only file IS its stored TF factor.
 * Applied to the complex TF column before the plot-type transform.
 */
function calRatio(set: SetArrays | undefined, out: number, chIn: number | null): number {
  const line = tfCalLine(set?.tfCal, out, chIn);
  if (line) return line.factor;
  return calOf(set, out) / (chIn === null ? 1 : calOf(set, chIn));
}

/**
 * CSD display cal for the cross-spectrum magnitude of the pair `(i, j)`:
 * `cal[i] · cal[j]`. `|S_xy|` has units `unit_i · unit_j`, and since
 * `|S_xy| = sqrt(Cxy · Pxx_i · Pxx_j)` with a dimensionless `Cxy`, each
 * auto-power contributes one `cal²` under the root — one `cal` each out of it.
 * NOT applied to bare coherence, which is cal-invariant.
 */
function calPair(set: SetArrays | undefined, i: number, j: number): number {
  return calOf(set, i) * calOf(set, j);
}

/**
 * The CSD magnitude unit `unit_i·unit_j` for the visible pair lines, or `null`
 * when a set's two channels do not both carry a meaningful unit, or when
 * visible sets disagree. `unit_i === unit_j` collapses to a square (`Pa²`)
 * rather than repeating the unit.
 */
function csdPairUnit(byId: Map<number, SetArrays>, visible: VisibleLine[]): string | null {
  let out: string | null = null;
  for (const v of visible) {
    const set = byId.get(v.setId);
    const c = set?.csd;
    if (!c) continue;                    // no CSD for this line → contributes nothing
    const ui = meaningfulUnit(set?.units?.[c.i ?? 0], set?.unitsAreVolts);
    const uj = meaningfulUnit(set?.units?.[c.j ?? 1], set?.unitsAreVolts);
    if (!ui || !uj) return null;
    const u = ui === uj ? `${wrapUnit(ui)}²` : `${wrapUnit(ui)}·${wrapUnit(uj)}`;
    if (out === null) out = u;
    else if (out !== u) return null;     // mixed pairs → plain fallback
  }
  return out;
}

/** Everything `buildPlotModel` needs, kept plain for node testing. */
export interface PlotModelArgs {
  view: 'time' | 'frequency' | 'tf' | 'sono';
  /** Per-set decoded arrays for the active view (keyed by setId in `visible`). */
  sets: SetArrays[];
  /** Ordered visible (set,ch) lines with resolved state + colour. */
  visible: VisibleLine[];
  /** Frequency-view sub-mode (ignored outside `frequency`). */
  freqMode?: FreqMode;
  /** TF-view plot family (ignored outside `tf`). Bode is composed by the card. */
  tfPlotType?: TfPlotType;
  /** Coherence overlay flag (tf, mag/phase only). */
  coherence?: boolean;
  /**
   * Coherence right-axis mode (round-5 item 6). `false`/absent ⇒ the fixed
   * `[0,1]` axis; `true` ⇒ auto-fit the visible coherence data (padded). Only
   * consulted when the coherence overlay is shown (tf mag/phase).
   */
  coherenceAuto?: boolean;
  /**
   * σ_NL/σ_n overlay flag (Task 9, Schoukens BLA). `true` ⇒ for sets whose
   * `tf` slice carries `sigmaNl`/`sigmaN`, draw two extra dashed LEFT-axis
   * lines per visible channel — mag-only (bode's magnitude pane included,
   * since it already computes as `type==='mag'`; phase/real/imag/nyquist
   * never show them). See `SetArrays.tf.sigmaNl`/`sigmaN` for units.
   */
  blaSigma?: boolean;
  /** Shared frequency x-range for Nyquist windowing (`null` = full extent). */
  freqRange?: [number, number] | null;
  /**
   * Nyquist Real/Imag display window (round-5 item 4), the axes the toolbar's
   * x/y controls act on when plotType is `'nyquist'` — kept SEPARATE from the
   * frequency window (`range.x`). A null axis ⇒ auto-fit the windowed locus
   * (padded ~5%). `squareAspect` then equalises the two spans for a true 1:1
   * aspect, so an explicit box gets centred in a square (equal scale per unit).
   * Ignored outside the Nyquist projection.
   */
  nyquistRange?: { x: [number, number] | null; y: [number, number] | null } | null;
  /** Committed axis range for the active view (`null` axis = auto-fit). */
  range?: { x: [number, number] | null; y: [number, number] | null };
  /**
   * Per-view frequency x-axis scale (R3). `'log'` → the model carries
   * `xScale:'log'` so `buildPlot` maps the frequency axis through log10
   * with decade ticks. Applies to frequency/tf x-axes (which are
   * frequency); the TIME view's x is time and is always linear (log time
   * is nonsensical), so this is ignored there. Ignored on Nyquist (its x
   * is Real(H)). Default `'lin'`.
   */
  xScale?: 'lin' | 'log';
  /**
   * Per-view magnitude representation (R3), a MODEL change, not just an
   * axis scale. `'log'` (default) → dB: `20·log10|H|` (FFT/TF mag),
   * `10·log10` (PSD). `'lin'` → linear magnitude: `|H|` (FFT/TF), raw
   * PSD, with the y-label dropping "(dB)". Applies to MAGNITUDE views
   * only (FFT mag / TF mag / Bode-mag / PSD); ignored for TF
   * phase/real/imag/Nyquist and the time view.
   */
  yScale?: 'lin' | 'log';
  /**
   * Frequency-view acoustic weighting (display only; fft, power and density
   * modes). Default `'Z'` (none). Never touches stored data or calculations.
   */
  weighting?: Weighting;
  /**
   * Frequency-view octave-band overlay (power and density modes): `'off'`
   * (default), `'octave'` or `'third-octave'`. Display only.
   */
  bands?: 'off' | BandKind;
  /**
   * Whether derived overlays (the band steps) are drawn. Default `true`; the
   * frequency navigator passes `false` so its peak detection sees only data.
   */
  overlays?: boolean;
}

const EMPTY: PlotModel = {
  lines: [], xLabel: '', yLabel: '', xRange: null, yRange: null,
};

/** nth column of a row-major (rows, cols) buffer as a fresh Float64Array. */
function column(buf: Float64Array, rows: number, cols: number, c: number): Float64Array {
  const out = new Float64Array(rows);
  for (let r = 0; r < rows; r++) out[r] = buf[r * cols + c];
  return out;
}

/** Pad a `[lo, hi]` extent outward by `frac` (default 5%); degenerate → ±1. */
function padExtent([lo, hi]: [number, number], frac = 0.05): [number, number] {
  const p = (hi - lo) * frac || 1;
  return [lo - p, hi + p];
}

/** 20·log10|z|, guarding log10(0) → the finite `DB_FLOOR` (−300 dB),
 *  which `dataExtent` ignores on `dbY` lines. */
function magDb(re: number, im: number): number {
  const m = Math.hypot(re, im);
  return m > 0 ? 20 * Math.log10(m) : DB_FLOOR;
}

/** 10·log10(x) for real power spectra, floored like `magDb`. */
function powDb(x: number): number {
  return x > 0 ? 10 * Math.log10(x) : DB_FLOOR;
}

/** Base PlotLine fields common to every left-axis, x-monotonic line. */
function baseLine(x: Float64Array, y: Float64Array, v: VisibleLine): PlotLine {
  return {
    x, y, color: v.color, opacity: OPACITY[v.state],
    width: v.width ?? DEFAULT_LINE_WIDTH, dashed: false, yAxis: 'left', xMonotonic: true,
  };
}

/** TF plot family excluding Bode (which degrades to 'mag'). */
type TfLineType = 'mag' | 'phase' | 'real' | 'imag' | 'nyquist';

/**
 * Transform one complex TF column into plotted `(x, y)` for a TF `type`,
 * shared by the measured lines AND the modal-reconstruction overlay so the
 * two are drawn identically. `reCol`/`imCol` are the column's real/imag
 * parts (already cal-scaled by the caller); `axis` its frequency axis.
 * Nyquist parametrises `x=Re, y=Im` and windows to `window` (the shared freq
 * band), returning `xMonotonic:false`; all other types map `x=axis` with the
 * per-type y (mag dB or linear, phase deg, real, imag) and `xMonotonic:true`.
 */
function tfXY(
  axis: Float64Array, reCol: Float64Array, imCol: Float64Array,
  type: TfLineType, linMag: boolean, window: [number, number] | null,
): { x: Float64Array; y: Float64Array; xMonotonic: boolean } {
  const nf = axis.length;
  if (type === 'nyquist') {
    if (window) {
      const [lo, hi] = window;
      const xs: number[] = [], ys: number[] = [];
      for (let i = 0; i < nf; i++) {
        if (axis[i] >= lo && axis[i] <= hi) { xs.push(reCol[i]); ys.push(imCol[i]); }
      }
      return { x: Float64Array.from(xs), y: Float64Array.from(ys), xMonotonic: false };
    }
    return { x: reCol, y: imCol, xMonotonic: false };
  }
  const y = new Float64Array(nf);
  for (let i = 0; i < nf; i++) {
    const re = reCol[i], im = imCol[i];
    if (type === 'mag') y[i] = linMag ? Math.hypot(re, im) : magDb(re, im);
    else if (type === 'phase') y[i] = (Math.atan2(im, re) * 180) / Math.PI;
    else if (type === 'real') y[i] = re;
    else y[i] = im;                                        // 'imag'
  }
  return { x: axis, y, xMonotonic: true };
}

/** A cal-scaled real/imag column pair of a complex `(Nf, nCols)` buffer. */
function calScaledColumn(data: DecodedArray, nf: number, cols: number, col: number, cal: number): { re: Float64Array; im: Float64Array } {
  const re = new Float64Array(nf), im = new Float64Array(nf);
  const hasIm = !!data.im;
  for (let i = 0; i < nf; i++) {
    const idx = i * cols + col;
    re[i] = data.re[idx] * cal;
    im[i] = hasIm ? data.im![idx] * cal : 0;
  }
  return { re, im };
}

/**
 * Multiply a complex `(re, im)` column by `(iω)^p` IN PLACE (the x(iω) display
 * transform, round-6). `p === 0` is a no-op. Shared by the measured TF lines
 * and their modal-reconstruction overlay so both move together under the tool.
 */
function applyIwColumn(axis: Float64Array, re: Float64Array, im: Float64Array, p: number): void {
  if (!p) return;
  for (let i = 0; i < re.length; i++) {
    const [fr, fi] = iwFactor(axis[i], p);
    const r = re[i], m = im[i];
    re[i] = r * fr - m * fi;
    im[i] = r * fi + m * fr;
  }
}

/**
 * Assemble the `PlotModel` for the active view from decoded set arrays
 * and the visible-line list.
 *
 * - time: one line per visible (set,ch) from TimeData (x=time_axis,
 *   y=channel column), monotonic x.
 * - frequency: FFT → 20·log10|freq_data col ch| (dB); PSD → 10·log10(psd
 *   row ch); CSD → the cross-spectrum magnitude |S_xy| for the user-chosen
 *   pair (i, j), ONE line per set carried on the Y channel j (round-5 item 7:
 *   `|Pxy[i,j]|² = Cxy[i,j]·Pxx[i]·Pxx[j]`, convention `S_xy = E[X_i* X_j]`).
 *   Sub-mode via `freqMode`.
 * - tf: apply `tfPlotType` to complex tf_data columns — mag (dB), phase
 *   (degrees, atan2), real, imag; nyquist parametrises x=re/y=im with
 *   `squareAspect`, windows the locus to `freqRange` (the shared freq band),
 *   and takes its Real/Imag display window from `nyquistRange` (round-5 item
 *   4; null axis ⇒ auto-fit the windowed locus, padded ~5%). Each visible
 *   source channel is remapped to its OUTPUT column (tf_data drops the input
 *   channel, R4); the input channel draws no line. `bode` is NOT a single
 *   pane: the card builds a 'mag' model and a 'phase' model and stacks
 *   them, so `bode` here degrades to the 'mag' pane.
 * - coherence overlay: for tf mag/phase (never nyquist/real/imag), a
 *   dashed right-axis line per visible line from `coherence`, same
 *   colour, with a γ² label; the right axis is the fixed `[0,1]` by default
 *   or auto-fit to the visible coherence when `coherenceAuto` (round-5 item 6).
 *   Also requires at least one VISIBLE set to actually carry coherence
 *   samples (review fix) — a BLA set never does (its tf.coherence is always
 *   absent by design), so an all-BLA plot no longer draws an empty γ² axis;
 *   a no-op for ordinary TFs, which always carry coherence.
 * - σ_NL/σ_n overlay (Task 9, Schoukens BLA): for tf mag ONLY (bode's
 *   magnitude pane included — it already computes as `type==='mag'`; never
 *   phase/real/imag/nyquist), two extra dashed LEFT-axis lines per visible
 *   channel from `sigmaNl`/`sigmaN` when `blaSigma` is on — the SAME
 *   cal-ratio/x(iω)-power pipeline as the measured line (`calScaledColumn`/
 *   `applyIwColumn`, reused verbatim on σ treated as a degenerate im=0
 *   column). σ_NL draws in the channel's own colour (dimmer) × the tri-state
 *   fade, σ_n in neutral grey likewise; both PREPENDED to `lines` so the real
 *   data paints over the annotation. Legend-suppressed, like coherence.
 *   ZERO-FLOOR HONESTY (review fix): `calc_bla` floors σ²_NL at 0 by
 *   construction, so near-linear data yields EXACT-ZERO bins; in dB mode a
 *   non-positive/non-finite magnitude maps to NaN (a gap, not `magDb`'s
 *   arbitrary −300 dB floor — see the block's own comment for why), and a σ
 *   array with no finite-positive sample anywhere draws no line at all.
 * - sono: no lines (the heat layer is a canvas); returns axis labels
 *   and the committed range so PlotSurface draws empty axes beneath it.
 *
 * Calibration seam (Wave-A): each set may carry `calFactors` (per source
 * channel); the display value is scaled by it — amplitude for time/FFT, its
 * square for PSD (power), the `cal[out]/cal[in]` ratio for TF. Absent ⇒
 * all-ones ⇒ identity (today's behaviour). See `SetArrays.calFactors`.
 *
 * Modal reconstruction (Task A1): `args.recon` overlays the fitted model on
 * the TF pane — pink solid (local, just-fitted modes) and grey dashed
 * (global, when its toggle is on), one overlay per visible measured line of
 * the fit's target set, honouring the same out/in remap so plot and legend
 * agree. Non-TF views ignore it.
 *
 * Axis toggles (R3, per-view): `args.xScale='log'` threads onto the
 * frequency/tf models as `xScale:'log'` (decade log-x in `buildPlot`);
 * time/sono/Nyquist stay linear-x. `args.yScale='lin'` switches the
 * MAGNITUDE views (FFT mag / PSD / TF mag / Bode-mag) from dB to linear
 * `|H|`/raw-PSD and drops "(dB)" from the y-label; phase/real/imag/csd
 * and non-magnitude views ignore it.
 *
 * An empty/absent-array view yields an empty model — never throws.
 */
export function buildPlotModel(args: PlotModelArgs): PlotModel {
  const byId = new Map(args.sets.map(s => [s.setId, s]));
  const xr = args.range?.x ?? null;
  const yr = args.range?.y ?? null;

  if (args.view === 'time') {
    const lines: PlotLine[] = [];
    for (const v of args.visible) {
      const set = byId.get(v.setId);
      const s = set?.time;
      if (!s) continue;
      const cols = s.data.shape[1] ?? 1;
      if (v.ch >= cols) continue;
      const y = column(s.data.re, s.axis.length, cols, v.ch);
      const cal = calOf(set, v.ch);                        // display cal (default 1)
      if (cal !== 1) for (let i = 0; i < y.length; i++) y[i] *= cal;
      lines.push(baseLine(s.axis, y, v));
    }
    const unit = commonUnit(byId, args.visible);
    const yLabel = unit ? `Amplitude (${unit})` : 'Amplitude';
    return { ...EMPTY, lines, xLabel: 'Time (s)', yLabel, xQuantity: 'time', xRange: xr, yRange: yr };
  }

  if (args.view === 'frequency') {
    const mode = args.freqMode ?? 'fft';
    // yScale='lin' emits LINEAR magnitude (|H|, raw psd); 'log' (default)
    // emits dB. csd already plots linear |Cxy| and is unaffected.
    const linMag = args.yScale === 'lin';
    const lines: PlotLine[] = [];
    // Unit annotation (item 6): the shared engineering unit across visible
    // channels, if any. FFT amplitude carries the channel unit; the power
    // spectrum is power → unit²; CSD carries the PAIR unit `unit_i·unit_j`.
    // FFT honours the x(iω) display power (round-6 Qt-parity); the power
    // spectrum and CSD do not, so their unit labels ignore it too.
    const unit = mode === 'csd' ? null : commonUnit(byId, args.visible, mode === 'fft');
    // UNITS HONESTY. The computed auto-power is scipy's `scaling='spectrum'` —
    // the mean-square amplitude in each bin (`Pxy *= 1/(Σw)²` in
    // `analysis.calculate_cross_spectrum_matrix`), so it is a power SPECTRUM in
    // `unit²` whose level scales with Δf. Labelling THAT `unit²/Hz` (as this
    // did before the power/density split) overstated a noise floor by the
    // window's noise-equivalent bandwidth and moved the number whenever the
    // resolution changed. The two modes now say what they are: `'power'` keeps
    // `unit²`, and `'density'` divides by the window ENBW to give a genuine
    // `unit²/Hz` whose level is resolution-invariant. (The Live scope's PSD is
    // a third, separate density in `lib/audio/fft.ts`.) Parenthesise a compound
    // unit so the square is unambiguous ('m/s²' → '(m/s²)²', but 'Pa' → 'Pa²').
    const powUnit = unit ? `${wrapUnit(unit)}²` : '';
    const csdUnit = mode === 'csd' ? csdPairUnit(byId, args.visible) : null;
    const wt: Weighting = mode === 'csd' ? 'Z' : (args.weighting ?? 'Z');
    const wTxt = wt === 'Z' ? '' : `${wt}-weighted`;
    // dB SPL only when EVERY visible line is truly in pascals and the y scale
    // is dB; anything else (volts, mixed units, FS) keeps plain dB.
    const spl = !linMag && unit === 'Pa' && mode !== 'csd';
    const wPar = wt === 'Z' ? '' : `(${wt})`;
    // Insert the weighting note before the closing parenthesis of a label.
    const wLabel = (base: string, inner: string): string =>
      `${base} (${inner}${wTxt ? (inner ? ', ' : '') + wTxt : ''})`;
    const yLabel = mode === 'power'
      ? (spl
        ? `Power spectrum (dB${wPar} re 20 µPa)`
        : unit
        ? (linMag ? wLabel('Power spectrum', powUnit) : wLabel('Power spectrum', `${powUnit}, dB`))
        : (linMag ? (wTxt ? wLabel('Power spectrum', '') : 'Power spectrum') : wLabel('Power spectrum', 'dB')))
      : mode === 'density'
      ? (spl
        ? `PSD (dB${wPar} re (20 µPa)²/Hz)`
        : unit
        ? (linMag ? wLabel('PSD', `${powUnit}/Hz`) : wLabel('PSD', `${powUnit}/Hz, dB`))
        : (linMag ? wLabel('PSD', 'per Hz') : wLabel('PSD', 'per Hz, dB')))
      : mode === 'csd'
        // Cross-spectrum magnitude for the chosen pair (round-5 item 7). dB by
        // default (cross-spectra span orders of magnitude); linear honours the
        // frequency view's dB↔lin toggle if it is set.
        ? (csdUnit
          ? (linMag ? `CSD |S_xy| (${csdUnit})` : `CSD |S_xy| (${csdUnit}, dB)`)
          : (linMag ? 'CSD |S_xy|' : 'CSD |S_xy| (dB)'))
        : (spl
          ? `Magnitude (dB${wPar} re 20 µPa)`
          : unit ? (linMag ? wLabel('Magnitude', unit) : wLabel('Magnitude', `${unit}, dB`))
          : (linMag ? (wTxt ? wLabel('Magnitude', '') : 'Magnitude') : wLabel('Magnitude', 'dB')));
    const bandKind = args.bands && args.bands !== 'off' ? args.bands : null;
    const bandLines: PlotLine[] = [];
    for (const v of args.visible) {
      const s = byId.get(v.setId);
      if (mode === 'fft') {
        const f = s?.freq; if (!f) continue;
        const cols = f.data.shape[1] ?? 1;
        if (v.ch >= cols) continue;
        const nf = f.axis.length;
        const cal = calOf(s, v.ch);                        // amplitude cal (default 1)
        const p = s?.iwPower ?? 0;                          // x(iω) display power
        const y = new Float64Array(nf);
        for (let i = 0; i < nf; i++) {
          const idx = i * cols + v.ch;
          let re = f.data.re[idx] * cal, im = (f.data.im ? f.data.im[idx] : 0) * cal;
          if (p) {                                          // ×(iω)^p before the magnitude
            const [fr, fi] = iwFactor(f.axis[i], p);
            [re, im] = [re * fr - im * fi, re * fi + im * fr];
          }
          const g = wt === 'Z' ? 1 : 10 ** (weightingDb(f.axis[i], wt) / 20);
          const m = Math.hypot(re, im) * g;
          y[i] = linMag ? m : (m > 0 ? 20 * Math.log10(spl ? m / P_REF : m) : DB_FLOOR);
        }
        lines.push({ ...baseLine(f.axis, y, v), dbY: !linMag });
      } else if (isAutoPowerMode(mode)) {
        const p = s?.psd; if (!p) continue;                  // psd shape (Nc, Nf)
        const nc = p.data.shape[0] ?? 1;
        if (v.ch >= nc) continue;
        const nf = p.axis.length;
        // Auto-power is POWER, so the amplitude cal enters squared (× cal²).
        const cal2 = calOf(s, v.ch) ** 2;
        // `'density'` is the SAME data per Hz — divide by the window's
        // effective noise bandwidth. Without a recorded ENBW there is no
        // honest density to draw, so skip the line rather than relabel a
        // spectrum (`FrequencyCard` tells the user to recompute).
        let scale = cal2;
        if (mode === 'density') {
          const enbw = p.enbw;
          if (!enbw || !Number.isFinite(enbw) || enbw <= 0) continue;
          scale = cal2 / enbw;
        }
        const y = new Float64Array(nf);
        for (let i = 0; i < nf; i++) {
          const g = wt === 'Z' ? 1 : 10 ** (weightingDb(p.axis[i], wt) / 10);
          const x = p.data.re[v.ch * nf + i] * scale * g;
          y[i] = linMag ? x : (x > 0 ? 10 * Math.log10(spl ? x / (P_REF * P_REF) : x) : DB_FLOOR);
        }
        lines.push({ ...baseLine(p.axis, y, v), dbY: !linMag });
        // Octave-band overlay: band powers from the DENSITY, weighted inside.
        const enbwB = p.enbw;
        if (bandKind && args.overlays !== false && enbwB && Number.isFinite(enbwB) && enbwB > 0) {
          const dens = new Float64Array(nf);
          for (let i = 0; i < nf; i++) dens[i] = p.data.re[v.ch * nf + i] * cal2 / enbwB;
          const rows = bandLevels(p.axis, dens, bandKind, wt);
          const bx = new Float64Array(2 * rows.length);
          const by = new Float64Array(2 * rows.length);
          rows.forEach((r, k) => {
            const val = mode === 'density' ? r.power / (r.upper - r.lower) : r.power;
            const yv = linMag ? val : (val > 0 ? 10 * Math.log10(spl ? val / (P_REF * P_REF) : val) : DB_FLOOR);
            bx[2 * k] = r.lower; bx[2 * k + 1] = r.upper;
            by[2 * k] = yv; by[2 * k + 1] = yv;
          });
          bandLines.push({ ...baseLine(bx, by, v), width: 2.5, dbY: !linMag, role: 'bands' });
        }
      } else {                                               // csd: cross-spectrum |S_xy| for the pair (i, j)
        const c = s?.csd; if (!c) continue;                  // Cxy (coherence) shape (Nc, Nc, Nf)
        const nc = c.data.shape[0] ?? 1;
        const nf = c.axis.length;
        // ONE line per set — the pair line, carried on the Y channel `j`
        // (round-5 item 7). App filters the legend to this same channel, so
        // plot + legend agree; the model still self-selects here so a direct
        // caller (or an unfiltered visible list) draws only the pair.
        const iCh = c.i ?? 0;
        const jCh = c.j ?? 1;
        if (v.ch !== jCh || iCh >= nc || jCh >= nc) continue;
        // |Pxy[i,j]|² = Cxy[i,j] · Pxx[i] · Pxx[j]. Cxy is the magnitude-squared
        // coherence; the auto-powers Pxx come from the sibling `psd` slice
        // (both are produced by the same calc_psd call). Without `psd` (e.g. a
        // bare loaded coherence matrix) fall back to the raw coherence.
        const pxx = s?.psd;
        // Display cal for the MAGNITUDE branch only: |S_xy| carries
        // unit_i·unit_j, so it scales by cal[i]·cal[j] (see `calPair`). The
        // fallback branch below has no auto-powers and plots bare coherence,
        // which is a normalised ratio — cal-INVARIANT, so it takes no factor.
        const calIJ = calPair(s, iCh, jCh);
        const y = new Float64Array(nf);
        const baseIJ = (iCh * nc + jCh) * nf;                // Cxy[i, j, :]
        for (let f = 0; f < nf; f++) {
          const coh = Math.max(0, c.data.re[baseIJ + f]);    // magnitude-squared coherence ≥ 0
          let mag: number;
          if (pxx) {
            const pi = Math.abs(pxx.data.re[iCh * nf + f]);
            const pj = Math.abs(pxx.data.re[jCh * nf + f]);
            mag = Math.sqrt(coh * pi * pj) * calIJ;          // |Pxy[i,j]| in engineering units
          } else {
            mag = Math.sqrt(coh);                            // no auto-power → |coherence| (no cal)
          }
          y[f] = linMag ? mag : (mag > 0 ? 20 * Math.log10(mag) : -300);
        }
        lines.push(baseLine(c.axis, y, v));
      }
    }
    lines.push(...bandLines);
    return { ...EMPTY, lines, xLabel: 'Frequency (Hz)', yLabel, xQuantity: 'freq', xScale: args.xScale, xRange: xr, yRange: yr };
  }

  if (args.view === 'tf') {
    const plotType = args.tfPlotType ?? 'mag';
    // Bode is composed by the card as two stacked single-pane models;
    // requesting it here yields the magnitude pane.
    const type = plotType === 'bode' ? 'mag' : plotType;
    const nyquist = type === 'nyquist';
    const window = nyquist ? (args.freqRange ?? null) : null;

    // Magnitude honours the y-toggle: 'lin' → |H| (linear), 'log' (default)
    // → dB. Phase/real/imag/nyquist ignore it.
    const linMag = args.yScale === 'lin';
    const lines: PlotLine[] = [];
    for (const v of args.visible) {
      const set = byId.get(v.setId);
      const t = set?.tf;
      if (!t) continue;
      const nout = t.data.shape[1] ?? 1;                     // tf_data (Nf, Nout)
      // R4: a MEASURED TF drops the INPUT channel, so a visible source
      // channel maps to its OUTPUT column (position within channels ∖ {chIn})
      // and the input channel has no column (skip — no line). An ORPHAN TF
      // (chIn === null, round-5 item 3) dropped nothing, so tfColumn maps each
      // channel to its own column (identity). `chIn ?? 0` would collapse the
      // orphan null to 0 and wrongly drop a line — preserve null explicitly.
      const chIn = t.chIn === undefined ? 0 : t.chIn;
      const nChannels = t.nChannels ?? nout + 1;
      const col = tfColumn(v.ch, chIn, nChannels);
      if (col === null || col >= nout) continue;             // input channel or out of range
      const nf = t.axis.length;
      // Apply the display cal RATIO cal[out]/cal[in] (default 1) before the
      // plot-type transform, matching Qt's per-output-column TF cal.
      const ratio = calRatio(set, v.ch, chIn);
      const { re, im } = calScaledColumn(t.data, nf, nout, col, ratio);
      applyIwColumn(t.axis, re, im, set?.iwPower ?? 0);     // x(iω) display power
      const { x, y, xMonotonic } = tfXY(t.axis, re, im, type, linMag, window);
      lines.push({
        // A modal-fit pseudo-set line (round-5 item 13) is dashed so it reads
        // as a reconstruction even though it draws through the measured-line
        // path; every real measured line is solid. Both the local and global
        // reconstructions arrive this way (round-7 item 6) — the old dedicated
        // `recon` overlay option (primary-set-only pink local) is gone.
        x, y, color: v.color, opacity: OPACITY[v.state],
        width: v.width ?? DEFAULT_LINE_WIDTH, dashed: !!v.dashed, yAxis: 'left', xMonotonic,
        // Magnitude in dB floors log10(0) at DB_FLOOR; flag it so a DC bin
        // zeroed by an x(iω) power cannot drag the autoscale to −300 dB.
        dbY: type === 'mag' && !linMag,
      });
    }

    if (nyquist) {
      // Nyquist axes are Real(H)/Imag(H). The FREQUENCY window (fmin/fmax, the
      // brush, Calc/Fit) lives on `range.x` and was applied above to WINDOW the
      // locus; it must NOT reach the Real/Imag axes (a frequency interval on
      // Real/Imag would collapse the plot under squareAspect). Instead the
      // toolbar's x/y controls drive `args.nyquistRange` (round-5 item 4): a
      // null axis auto-fits the windowed locus (padded ~5%), an explicit axis
      // pins it; squareAspect then equalises the spans for a true 1:1 aspect.
      const nx = args.nyquistRange?.x ?? padExtent(dataExtent(lines, 'x', 'any'));
      const ny = args.nyquistRange?.y ?? padExtent(dataExtent(lines, 'y', 'left'));
      return {
        ...EMPTY, lines, squareAspect: true,
        xLabel: 'Real', yLabel: 'Imag', xRange: nx, yRange: ny,
      };
    }

    // Unit annotation (item 6): a TF is a RATIO, so its unit is out/in when
    // both are determinable (e.g. (m/s²)/N). Phase is degrees regardless.
    const ratioUnit = tfRatioUnit(byId, args.visible);
    const yLabel = type === 'mag'
        ? (linMag ? (ratioUnit ? `|H| (${ratioUnit})` : '|H|')
                  : (ratioUnit ? `|H| (${ratioUnit}, dB)` : '|H| (dB)'))
      : type === 'phase' ? 'Phase (deg)'
      : type === 'real' ? (ratioUnit ? `Re(H) (${ratioUnit})` : 'Re(H)')
      : (ratioUnit ? `Im(H) (${ratioUnit})` : 'Im(H)');

    // Coherence overlay: mag/phase only (bode → mag), right axis, dashed.
    // Gated ALSO on at least one visible set actually carrying coherence
    // samples (review fix): a BLA set's tf.coherence is always absent by
    // design (the σ pair rides instead — see `SetArrays.tf` docs), so
    // without this an all-BLA plot drew an empty "coherence γ²" right axis
    // for no data every time. A no-op for ordinary TFs, which always carry
    // coherence (`calculate_tf` populates it unconditionally).
    const hasCoherenceData = args.visible.some((v) => !!byId.get(v.setId)?.tf?.coherence);
    const cohShown = !!args.coherence && hasCoherenceData && (type === 'mag' || type === 'phase');
    let cohLo = Infinity, cohHi = -Infinity;                 // for the auto right axis
    if (cohShown) {
      for (const v of args.visible) {
        const t = byId.get(v.setId)?.tf;
        if (!t?.coherence) continue;
        const nout = t.coherence.shape[1] ?? 1;              // coherence is (Nf, N_out) too
        // Same remap as the TF lines above (R4 measured / orphan identity).
        const chIn = t.chIn === undefined ? 0 : t.chIn;
        const nChannels = t.nChannels ?? nout + 1;
        const col = tfColumn(v.ch, chIn, nChannels);
        if (col === null || col >= nout) continue;
        const nf = t.axis.length;
        const y = column(t.coherence.re, nf, nout, col);
        for (let i = 0; i < y.length; i++) {
          const c = y[i];
          if (Number.isFinite(c)) { if (c < cohLo) cohLo = c; if (c > cohHi) cohHi = c; }
        }
        lines.push({
          x: t.axis, y, color: v.color, opacity: 0.7,
          width: 1, dashed: true, yAxis: 'right', xMonotonic: true,
        });
      }
    }

    // Right-axis range (round-5 item 6): fixed [0,1] by default; auto-fit the
    // visible coherence data (padded, clamped into [0,1]) when `coherenceAuto`.
    let y2Range: [number, number] | undefined;
    if (cohShown) {
      if (args.coherenceAuto && cohHi >= cohLo) {
        const pad = (cohHi - cohLo) * 0.05 || 0.02;
        y2Range = [Math.max(0, cohLo - pad), Math.min(1, cohHi + pad)];
      } else {
        y2Range = [0, 1];
      }
    }

    // σ_NL/σ_n overlay (Task 9, Schoukens BLA): two extra LEFT-axis dashed
    // lines per visible channel — mag ONLY (bode's magnitude pane already IS
    // `type==='mag'` after the bode→mag degradation above, so it gets the
    // overlay for free; phase/real/imag/nyquist never reach here). σ is a
    // REAL per-realisation standard deviation in the SAME linear units as
    // |tf_data|, so it is run through the EXACT same cal-ratio + x(iω)-power
    // pipeline as the measured line above (`calScaledColumn`/`applyIwColumn`,
    // reused verbatim — no separate maths to keep in sync, and no extra √ or
    // squaring — the design's linear-unit convention holds all the way
    // through). σ_NL draws in the line's own colour (dimmer); σ_n draws in a
    // neutral grey — both dashed, thin, so they read as annotation, not data.
    // Legend-suppressed like coherence: the legend is built from
    // `visible`/`viewEntries`, not from `PlotModel.lines`, so these extra
    // lines never grow legend rows.
    //
    // Zero-floor honesty (review fix): `calc_bla` floors σ²_NL at 0 by
    // construction (`max(var_tot − var_n, 0)`), so near-linear data yields
    // EXACT-ZERO bins — not near-zero, exactly zero. `magDb`'s shared −300 dB
    // floor for non-positive magnitudes would (a) corrupt the left-axis
    // autofit — `dataExtent` would pull the whole FRF pane's range down
    // toward −300, and (b) misrepresent a gap as a data point: "no
    // distortion resolvable here" is a GAP, not a plotted value. So this
    // block does NOT reuse `tfXY`/`magDb` — it maps a non-positive/non-finite
    // magnitude to NaN in dB mode only (linear mode plots 0 as the legitimate
    // value it is; there is no log-of-zero artifact to guard against), which
    // the existing gap machinery already treats as absent (`dataExtent`'s
    // `Number.isFinite` filter, and `buildPlot`'s decimation/path skip — see
    // `build.ts`). An array with no finite-positive magnitude ANYWHERE (all
    // exactly 0, or all non-finite) draws NOTHING resolvable either way, so
    // the line is skipped entirely rather than pushed as an all-gap path.
    if (!!args.blaSigma && type === 'mag') {
      const sigmaLines: PlotLine[] = [];
      for (const v of args.visible) {
        const set = byId.get(v.setId);
        const t = set?.tf;
        if (!t) continue;
        const nout = t.data.shape[1] ?? 1;              // SAME convention as the measured line (item 9)
        const chIn = t.chIn === undefined ? 0 : t.chIn;
        const nChannels = t.nChannels ?? nout + 1;       // fallback from tf_data, NOT the σ array
        const col = tfColumn(v.ch, chIn, nChannels);
        if (col === null || col >= nout) continue;        // input channel or out of range
        const nf = t.axis.length;
        const ratio = calRatio(set, v.ch, chIn);
        // Base opacity × the tri-state fade (coherence shares this gap —
        // its right-axis lines are pinned at 0.7 regardless of v.state —
        // left as-is here, out of this fix's scope).
        const specs: [DecodedArray | undefined, string, number][] = [
          [t.sigmaNl, v.color, 0.7 * OPACITY[v.state]],   // σ_NL: the channel's own colour, dimmer
          [t.sigmaN, '#6b7280', 0.55 * OPACITY[v.state]], // σ_n: neutral grey
        ];
        for (const [sigma, color, opacity] of specs) {
          if (!sigma) continue;
          const sigNout = sigma.shape[1] ?? 1;          // defensive: bounds-check THIS array
          if (col >= sigNout) continue;
          const { re, im } = calScaledColumn(sigma, nf, sigNout, col, ratio);
          applyIwColumn(t.axis, re, im, set?.iwPower ?? 0);
          const y = new Float64Array(nf);
          let anyPositive = false;
          for (let i = 0; i < nf; i++) {
            const mag = Math.hypot(re[i], im[i]);
            const finitePositive = Number.isFinite(mag) && mag > 0;
            if (finitePositive) anyPositive = true;
            if (linMag) y[i] = Number.isFinite(mag) ? mag : NaN;
            else y[i] = finitePositive ? 20 * Math.log10(mag) : NaN;
          }
          if (!anyPositive) continue;   // all-floored/all-zero — nothing resolvable, draw nothing
          sigmaLines.push({ x: t.axis, y, color, opacity, width: 1, dashed: true, yAxis: 'left', xMonotonic: true });
        }
      }
      // Prepended (not appended): σ is annotation UNDER the measured/coherence
      // data, so the real data paints over it rather than the reverse.
      lines.unshift(...sigmaLines);
    }

    return {
      ...EMPTY, lines, xLabel: 'Frequency (Hz)', yLabel, xQuantity: 'freq', xScale: args.xScale, xRange: xr, yRange: yr,
      ...(type === 'phase' ? { yQuantity: 'phase' as const } : {}),
      ...(cohShown ? { y2Range, y2Label: 'coherence γ²' } : {}),
    };
  }

  // sono: heat layer is a separate canvas; PlotSurface renders empty axes.
  return { ...EMPTY, xLabel: 'Time (s)', yLabel: 'Frequency (Hz)', xQuantity: 'time', yQuantity: 'freq', xRange: xr, yRange: yr };
}
