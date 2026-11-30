import { derived, writable, get } from 'svelte/store';
import { GRID_LEVELS, type GridLevel } from '../plot/ticks';

/** The four plot views the GUI can display. */
export type ViewId = 'time' | 'frequency' | 'tf' | 'sono';
/** TF-view plot family (magnitude, phase, bode, real, imag, Nyquist). */
export type TfPlotType = 'mag' | 'phase' | 'bode' | 'real' | 'imag' | 'nyquist';
/** Axis ranges; `null` means "auto-fit to data" on that axis. */
export interface Range { x: [number, number] | null; y: [number, number] | null; }

/** Axis scale: linear or log10. See `ViewSlice.xScale`/`yScale`. */
export type AxisScale = 'lin' | 'log';

/** Sonogram heat colour mapping: dB (log magnitude) or linear magnitude. */
export type SonoColour = 'db' | 'lin';

/** The two sonogram transforms (mirrors the Sono card's method toggle). */
export type SonoMethod = 'stft' | 'cwt';

/**
 * One sonogram method's remembered FREQUENCY axis: its y window (`null` =
 * auto) and its lin/log scale. See `ViewSlice.sonoMethodAxes`.
 */
export interface SonoAxisMemo { y: [number, number] | null; scale: AxisScale; }

/**
 * A navigable-state snapshot pushed onto the undo/redo stacks. The tf view
 * is special: its Nyquist projection (Real/Imag axes) and its Bode phase
 * pane each carry their OWN range, distinct from the primary `range` (which
 * on the tf view is the frequency window + the magnitude y). Capturing all
 * three in one snapshot means a single undo step reverses whatever the user
 * last did — a brush drag of the freq window, a Nyquist real/imag zoom, or a
 * Bode-phase-pane box-zoom (which moves shared x AND phase y at once) — with
 * exactly one history entry. On every other view `nyquistRange`/`phaseRange`
 * stay at their `{x:null,y:null}` defaults, so this is inert there.
 */
export interface RangeSnapshot { range: Range; nyquistRange: Range; phaseRange: Range; }

/**
 * Per-view UI state slice: current axis range, zoom history (undo /
 * redo stacks), TF plot type (used by the tf view only; ignored
 * elsewhere), coherence overlay flag, legend placement, and the axis
 * scale toggles (R3).
 *
 * `xScale` = the FREQUENCY x-axis: `'log'` renders decade log10 on the
 * frequency/tf views (the time view's x is time and stays linear
 * regardless). `yScale` = the MAGNITUDE representation, a model change
 * not just an axis scale: `'log'` (default) → dB (`20·log10|H|`,
 * `10·log10` PSD); `'lin'` → linear `|H|` / raw PSD. Applies to the
 * magnitude views (FFT mag / TF mag / PSD); ignored on
 * phase/real/imag/Nyquist and the time view.
 *
 * The tf view carries two AUXILIARY ranges (round-5 axis-nav pass):
 * - `nyquistRange` — the Real/Imag display window of the Nyquist locus.
 *   On Nyquist the toolbar's x/y controls mean REAL/IMAG and act on THIS,
 *   NOT on `range` (whose `.x` remains the FREQUENCY window that the freq
 *   brush, Calc, Fit and the windowed locus all share). Null axis ⇒
 *   auto-fit the windowed locus.
 * - `phaseRange` — the Bode phase pane's own y-axis (x is shared with the
 *   magnitude pane via `range.x`, so only `.y` is meaningful). Default
 *   `[-180,180]` (the ±180° lock); null ⇒ auto-fit the phase data.
 * `coherenceAuto` toggles the coherence overlay's right axis between the
 * fixed `[0,1]` (default, `false`) and auto-fit (`true`).
 *
 * The sono view carries two DEDICATED display scales (kept apart from
 * `xScale`/`yScale` on purpose):
 * - `sonoFreqScale` — the FREQUENCY y-axis mapping: `'lin'` (default) draws a
 *   linear frequency axis; `'log'` draws decade log10. This is an AXIS scale
 *   (like `xScale` is for the frequency x), NOT the dB data transform `yScale`
 *   encodes. It is a SEPARATE field because sono's default must be linear,
 *   whereas `yScale` defaults to `'log'` (dB) for the magnitude views — reusing
 *   `yScale` would both flip existing saved sessions to log-y AND overload one
 *   field with two opposite meanings.
 * - `sonoColour` — the heat COLOUR mapping: `'db'` (default) colours by
 *   magnitude in dB over the Sono card's dynamic-range span; `'lin'` colours by
 *   linear magnitude 0→peak. The dB-ness here is the COLOUR, not the y-axis.
 * - `sonoMethodAxes` — the frequency axis each sonogram METHOD last had (its
 *   y window and lin/log scale), so toggling STFT ↔ CWT hands each method back
 *   the axis the user set up for it (lab feedback, 2026-10). `null` for a
 *   method not yet left, which then opens on its own default (see
 *   `switchSonoMethod`). The time axis is NOT per method: both transforms
 *   share it, so a time window set on one is kept when comparing with the
 *   other.
 *
 * `navigator` is the frequency-navigator visibility OVERRIDE for this view:
 * `null` (default) = auto — App resolves auto to open in the Fit stage and on
 * the tf Nyquist plotType (where the strip is the primary frequency control),
 * closed otherwise; an explicit boolean (set by the toolbar toggle) wins. A
 * display mode like `legend` — serialized, never in undo history.
 */
export interface ViewSlice {
  range: Range;
  history: RangeSnapshot[]; future: RangeSnapshot[];
  plotType: TfPlotType;              // used by tf only; ignored elsewhere
  coherence: boolean;
  /**
   * σ_NL/σ_n overlay flag (Task 9, Schoukens BLA) — used by the tf view
   * only, mag-only (bode's mag pane included); ignored elsewhere, mirroring
   * `coherence`'s pattern exactly (declaration, default, plain field — no
   * dedicated undo/serialisation entry, same as `coherence`).
   */
  blaSigma: boolean;
  // `compact` toggles the legend's dot-grid mode (one dot per line,
  // set-rows × channel-columns) instead of the full labelled rows.
  legend: { visible: boolean; x: number; y: number; preset: string | null; compact: boolean };
  xScale: AxisScale;                 // frequency axis lin↔log10 (freq/tf only)
  yScale: AxisScale;                 // magnitude dB (log, default) ↔ linear
  nyquistRange: Range;               // tf/Nyquist: Real/Imag display window
  phaseRange: Range;                 // tf/Bode: phase pane y-axis (default ±180)
  coherenceAuto: boolean;            // tf: coherence right axis auto ↔ fixed [0,1]
  // ── sono-only display scales (own defaults, distinct from xScale/yScale) ──
  sonoFreqScale: AxisScale;          // sono: FREQUENCY y-axis lin (default) ↔ log10
  sonoColour: SonoColour;            // sono: heat COLOUR dB (default) ↔ linear magnitude
  sonoMethodAxes: Record<SonoMethod, SonoAxisMemo | null>;   // sono: each method's last freq axis
  // ── frequency navigator (2026-07-11 design) ──
  navigator: boolean | null;         // freq-navigator visibility override; null = auto
  /**
   * Grid density for this view: −1 coarse, 0 auto (default), 1 fine, 2 finest.
   * Passed to the plot builder as `PlotModel.grid` (tick engine) and printed
   * by Save Figure. A display mode like `legend`: serialized, never in undo
   * history, kept by zooms and auto-fits.
   */
  grid: GridLevel;
}

const fresh = (): ViewSlice => ({
  grid: 0,
  range: { x: null, y: null }, history: [], future: [],
  plotType: 'mag', coherence: true, blaSigma: true,
  // Default to the BOTTOM-RIGHT (se) — Tore's round-7b call. (History: the
  // old 'nw' default dodged the zoom toolbar, which floated over the
  // top-right data area until round 7 docked it in the strip above the plot.)
  legend: { visible: true, x: 0.98, y: 0.98, preset: 'se', compact: false },
  // x linear; y log so magnitude renders in dB by default (unchanged
  // from the pre-R3 behaviour).
  xScale: 'lin', yScale: 'log',
  // Nyquist real/imag auto-fit; Bode phase locked to ±180°; coherence
  // right axis fixed to [0,1] — all the round-5 defaults.
  nyquistRange: { x: null, y: null },
  phaseRange: { x: null, y: [-180, 180] },
  coherenceAuto: false,
  // Sono defaults reproduce today's behaviour: linear frequency y-axis, dB
  // heat colour. Independent of yScale's 'log' (dB) magnitude default above.
  // 'lin' is the STFT's axis, which is the default sonogram method; SonoCard's
  // method toggle moves this to 'log' for the CWT's native log-frequency
  // ladder (see `sonoFreqScaleFor`), and a manual toolbar choice then stands
  // until the next toggle.
  sonoFreqScale: 'lin', sonoColour: 'db',
  sonoMethodAxes: { stft: null, cwt: null },
  navigator: null,
});

/** A stored `SonoAxisMemo`, or null when the value is missing or malformed. */
function toSonoAxisMemo(e: unknown): SonoAxisMemo | null {
  if (!e || typeof e !== 'object') return null;
  const o = e as Record<string, unknown>;
  if (o.scale !== 'lin' && o.scale !== 'log') return null;
  const y = o.y;
  const yOk = Array.isArray(y) && y.length === 2
    && Number.isFinite(y[0]) && Number.isFinite(y[1]) && (y[1] as number) > (y[0] as number);
  return { y: yOk ? [y[0] as number, y[1] as number] : null, scale: o.scale };
}

/** Pull the three navigable ranges of a slice into a history snapshot. */
const snapOf = (v: ViewSlice): RangeSnapshot =>
  ({ range: v.range, nyquistRange: v.nyquistRange, phaseRange: v.phaseRange });

/**
 * Coerce a serialized history/future entry to a `RangeSnapshot`. Accepts both
 * the current shape (`{range, nyquistRange, phaseRange}`) and the pre-round-5
 * shape (a bare `Range` `{x, y}`), wrapping the latter so an autosaved session
 * from before this change keeps a working undo stack. Anything else → `null`
 * (dropped).
 */
function toSnapshot(e: unknown): RangeSnapshot | null {
  if (!e || typeof e !== 'object') return null;
  const o = e as Record<string, unknown>;
  const none: Range = { x: null, y: null };
  if (o.range && typeof o.range === 'object') {
    return {
      range: o.range as Range,
      nyquistRange: (o.nyquistRange as Range) ?? none,
      phaseRange: (o.phaseRange as Range) ?? none,
    };
  }
  if ('x' in o && 'y' in o) return { range: o as unknown as Range, nyquistRange: none, phaseRange: none };
  return null;
}

/** The store object `createViewState()` returns (for component props). */
export type ViewState = ReturnType<typeof createViewState>;

const VIEW_IDS = ['time', 'frequency', 'tf', 'sono'] as const;
/** Max zoom-history entries kept per view; oldest are dropped. */
const HISTORY_CAP = 50;

/**
 * Serialisable view-state store (design spec §11): one `ViewSlice` per
 * view, an active-view pointer, per-view zoom history, and a shared
 * frequency x-range derived for the Nyquist fmin/fmax controls.
 *
 * Every method is a plain closure over the internal stores (no `this`),
 * so the returned object is safe to destructure. `current` is a derived
 * slice of whichever view is active (default `'time'`); `serialize()` /
 * `restore()` round-trip the whole state through plain JSON.
 */
export function createViewState() {
  const views = writable<Record<ViewId, ViewSlice>>({
    time: fresh(), frequency: fresh(), tf: fresh(), sono: fresh(),
  });
  const active = writable<ViewId>('time');

  /**
   * The shared frequency SCOPE — the navigator's bandwidth-of-interest
   * (dev/plans/2026-07-11-freq-navigator-design.md). One value across the
   * frequency-x views (a property of the measurement, like `sharedFreqRange`),
   * `null` = unscoped (the strip spans the full data extent). Purely
   * navigational: never moves the committed window or the plot, so scope
   * changes are NOT recorded in undo history — but the value IS serialized.
   */
  const freqScope = writable<[number, number] | null>(null);

  const patch = (id: ViewId, fn: (v: ViewSlice) => ViewSlice) =>
    views.update(all => ({ ...all, [id]: fn(all[id]) }));

  /** Switch the active view; `current` follows it. */
  function activate(id: ViewId) { active.set(id); }

  /**
   * Commit a navigable-state change to view `id`: apply `changes` (a partial
   * of the three ranges, computed from the pre-state slice) and push a
   * snapshot of the PREVIOUS state onto the history stack (capped at 50
   * entries; oldest dropped), clearing the redo (`future`) stack. This is the
   * single write path for every range mutation — primary `range`, Nyquist
   * `nyquistRange`, Bode `phaseRange`, or a combined Bode gesture — so each
   * user action lands as exactly ONE undo step. Continuous gestures (drag-pan,
   * wheel zoom, brush drag) coalesce into one commit per gesture upstream (the
   * plot interaction layer's job), not here.
   */
  function commit(id: ViewId, changes: (v: ViewSlice) => Partial<RangeSnapshot>) {
    patch(id, v => ({
      ...v, history: [...v.history, snapOf(v)].slice(-HISTORY_CAP), future: [], ...changes(v),
    }));
  }

  /** Set view `id`'s primary axis range (frequency window + magnitude y). */
  function setRange(id: ViewId, range: Range) { commit(id, () => ({ range })); }

  // ── Transient (live-drag) commits (round-6 item 6) ─────────────────────────
  // A continuous gesture — the Nyquist frequency brush — wants the plot to
  // re-window on EVERY animation frame while the pointer moves, yet record just
  // ONE undo step for the whole gesture. Without a transient path, routing each
  // live frame through `setRange` would fill the round-5 snapshot history with
  // ~60 entries per drag. The protocol per gesture is:
  //   beginTransient(id)          → snapshot the pre-drag navigable state
  //   setRangeLive(id, range)×N   → update the range with NO history push
  //   commitTransient(id, range)  → close, pushing exactly the ONE pre-drag
  //                                 snapshot (so undo returns to before the drag)
  //   cancelTransient(id)         → abort, reverting the live preview, no history
  // A commit/cancel with no open gesture is a normal one-shot (numeric-box edits
  // reuse `commitTransient`, which then just delegates to `setRange`).
  const transientSnap: Partial<Record<ViewId, RangeSnapshot>> = {};

  /** Open a transient gesture on view `id`: snapshot the current navigable state. */
  function beginTransient(id: ViewId) {
    if (transientSnap[id]) return;                    // already open — ignore re-entry
    transientSnap[id] = snapOf(get(views)[id]);
  }

  /** Live preview frame: set the primary range with NO history/future change. */
  function setRangeLive(id: ViewId, range: Range) {
    patch(id, v => ({ ...v, range }));
  }

  /**
   * Close a transient gesture (or, with no open gesture, act as a plain
   * `setRange`): push EXACTLY the one pre-drag snapshot onto history, clear the
   * redo stack, and apply the final `range`. One drag ⇒ one undo step.
   */
  function commitTransient(id: ViewId, range: Range) {
    const snap = transientSnap[id];
    delete transientSnap[id];
    if (snap === undefined) { setRange(id, range); return; }
    patch(id, v => ({
      ...v, history: [...v.history, snap].slice(-HISTORY_CAP), future: [], range,
    }));
  }

  /** Abort a transient gesture: revert the live preview to the pre-drag state. */
  function cancelTransient(id: ViewId) {
    const snap = transientSnap[id];
    delete transientSnap[id];
    if (snap !== undefined) patch(id, v => ({ ...v, ...snap }));
  }

  /**
   * Set the tf view's Nyquist Real/Imag display window (round-5 item 4). Only
   * meaningful when the tf plotType is `'nyquist'`; recorded in history so the
   * toolbar's undo/redo covers real/imag zooms. Null axis ⇒ auto-fit the
   * windowed locus.
   */
  function setNyquistRange(range: Range) { commit('tf', () => ({ nyquistRange: range })); }

  /**
   * Set the tf view's Bode phase-pane y-axis (round-5 item 5). `x` is ignored
   * (the phase pane shares the magnitude pane's frequency x via `range.x`);
   * only `.y` matters — `[-180,180]` locks, `null` auto-fits. Recorded in
   * history.
   */
  function setPhaseRange(range: Range) { commit('tf', () => ({ phaseRange: range })); }

  /**
   * Commit a Bode PHASE-PANE gesture (box-zoom / pan) as ONE undo step: the
   * shared frequency x moves BOTH panes (written to `range.x`, magnitude y
   * preserved) while `y` targets only the phase pane (`phaseRange.y`). Routed
   * here from the phase pane's `PlotSurface` so a phase-pane drag never
   * clobbers the magnitude pane's y (round-5 item 5 gesture-routing fix).
   */
  function setBodePhaseRange(x: Range['x'], y: Range['y']) {
    commit('tf', v => ({ range: { x, y: v.range.y }, phaseRange: { x: null, y } }));
  }

  /**
   * Step back through view `id`'s zoom history (no-op when empty). Restores the
   * WHOLE snapshot (primary + Nyquist + phase ranges), so undo reverses
   * whatever the last committed change touched. The initial all-null snapshot
   * is a valid history entry — the guard is on `undefined` (empty stack), not
   * on null axis ranges.
   */
  function back(id: ViewId) {
    patch(id, v => {
      const prev = v.history.at(-1); if (prev === undefined) return v;
      return { ...v, history: v.history.slice(0, -1), future: [snapOf(v), ...v.future], ...prev };
    });
  }

  /** Redo one change undone by `back` (no-op when the future stack is empty). */
  function forward(id: ViewId) {
    patch(id, v => {
      const next = v.future[0]; if (next === undefined) return v;
      return { ...v, future: v.future.slice(1), history: [...v.history, snapOf(v)], ...next };
    });
  }

  /** Reset view `id`'s primary range to auto-fit (`null` = fit data); recorded in history. */
  function autoFit(id: ViewId) { setRange(id, { x: null, y: null }); }

  /**
   * Return view `id`'s y axis (and, with `opts.x`, its x axis) to AUTO —
   * `null`, the state the builder re-fits on every rebuild — WITHOUT recording
   * a history entry (round-11 P5).
   *
   * This is the "the plot's meaning just changed under the user" path, not a
   * user gesture: new lines landing in a view, a calibration rescale, a
   * quantity switch. A stale EXPLICIT range is what makes those cases render
   * off-screen or flat, so the axis is relaxed back to auto; a range the user
   * has NOT pinned is already null and this is then a no-op (it does not even
   * emit). Deliberately history-FREE: nothing the user did is being undone, so
   * an undo entry here would only make `↶` step through invisible states.
   *
   * `opts.x` is for the "view was EMPTY before" case (a first capture, a load
   * into a blank view): with no lines there, an explicit x can only be a
   * leftover from data that has since gone, so both axes relax. When the view
   * already held lines the x window is the user's navigation state and is
   * preserved — only y re-fits, which is the general principle behind P5.
   */
  function relaxToAuto(id: ViewId, opts: { x?: boolean } = {}) {
    const cur = get(views)[id].range;
    const x = opts.x ? null : cur.x;
    if (cur.y === null && x === cur.x) return;      // already auto — no write, no emit
    patch(id, v => ({ ...v, range: { x, y: null } }));
  }

  /**
   * Set the ACTIVE view's TF plot type — and relax its y axis to auto.
   *
   * mag / phase / real / imag SHARE one `range.y` (only Bode's phase pane has
   * its own `phaseRange`), so a y window pinned in dB is meaningless in
   * degrees and would render the new quantity off-screen. Switching the
   * quantity therefore drops the stale y, exactly as `relaxToAuto` does for a
   * calibration change — and like it, records NO history entry (the plot-type
   * change itself is not a navigable state).
   */
  function setPlotType(t: TfPlotType) {
    patch(get(active), v => ({ ...v, plotType: t, range: { x: v.range.x, y: null } }));
  }

  /**
   * Set (not toggle) the ACTIVE view's coherence overlay flag. Scoping
   * to the active view is safe because this is only ever called from
   * the active view's context card.
   */
  function setCoherence(on: boolean) { patch(get(active), v => ({ ...v, coherence: on })); }

  /**
   * Set (not toggle) the ACTIVE view's σ_NL/σ_n overlay flag (Task 9,
   * Schoukens BLA). Mirrors `setCoherence` exactly.
   */
  function setBlaSigma(on: boolean) { patch(get(active), v => ({ ...v, blaSigma: on })); }

  /**
   * Set the ACTIVE view's grid density (−1 coarse … 2 finest; out-of-range
   * values clamp, non-numbers fall back to auto). A display mode: no history
   * entry, and zooms/auto-fits leave it alone.
   */
  function setGrid(level: GridLevel) {
    const n = Number(level);
    const g = (Number.isFinite(n) ? Math.max(GRID_LEVELS[0], Math.min(GRID_LEVELS[GRID_LEVELS.length - 1], Math.round(n))) : 0) as GridLevel;
    patch(get(active), v => ({ ...v, grid: g }));
  }

  /**
   * Set the ACTIVE view's frequency x-axis scale (`'lin'`/`'log'`).
   * Scoped to the active view (like `setPlotType`) because it is only
   * ever driven from the active view's toolbar/card.
   */
  function setXScale(s: AxisScale) { patch(get(active), v => ({ ...v, xScale: s })); }

  /**
   * Set the ACTIVE view's magnitude scale (`'log'` = dB, `'lin'` = |H|) — and
   * relax its y axis to auto. dB↔linear is a UNIT change on the y data (a
   * `[-60, 0]` dB window is nonsense on a linear |H| axis and vice versa), so
   * a pinned y is dropped. No history entry (see `relaxToAuto`).
   */
  function setYScale(s: AxisScale) {
    patch(get(active), v => ({ ...v, yScale: s, range: { x: v.range.x, y: null } }));
  }

  /**
   * Set the sono view's FREQUENCY y-axis scale (`'lin'`/`'log'`). Scoped to the
   * 'sono' slice (the only view that reads it; its toolbar is the only caller).
   * A display mode — like `xScale`/`yScale`, NOT recorded in history. Distinct
   * from `yScale`: this is the frequency AXIS mapping, not the dB data
   * transform (see the `ViewSlice` docstring for why it is its own field).
   *
   * Also relaxes the sono view's y (the FREQUENCY axis) back to auto: a window
   * pinned on a linear frequency axis maps badly onto a decade log axis (a
   * `[0, …]` lower bound has no log at all), so the stale range is dropped.
   * No history entry (see `relaxToAuto`).
   */
  function setSonoFreqScale(s: AxisScale) {
    patch('sono', v => ({ ...v, sonoFreqScale: s, range: { x: v.range.x, y: null } }));
  }

  /**
   * Switch the sono view's frequency axis from method `from` to method `to`
   * (the Sono card's STFT ↔ CWT toggle). The axis `from` has now — its y
   * window and lin/log scale, whether the user set them or not — is stored
   * as that method's memo, and `to` gets its own memo back. A method with no
   * memo yet (never left) opens with an auto y window and `defaultScale`,
   * the scale its transform wants (`sonoFreqScaleFor` in the card: CWT log,
   * STFT lin). The time window (`range.x`) is shared and left alone.
   *
   * A mode switch, not a zoom, so it records NO history entry (as
   * `setSonoFreqScale`). Switching to the same method is a no-op.
   */
  function switchSonoMethod(from: SonoMethod, to: SonoMethod, defaultScale: AxisScale) {
    if (from === to) return;
    patch('sono', v => {
      const memos = { ...v.sonoMethodAxes, [from]: { y: v.range.y, scale: v.sonoFreqScale } };
      const back = memos[to];
      return {
        ...v,
        sonoMethodAxes: memos,
        sonoFreqScale: back?.scale ?? defaultScale,
        range: { x: v.range.x, y: back?.y ?? null },
      };
    });
  }

  /**
   * Set the sono view's heat COLOUR mapping (`'db'` = magnitude in dB over the
   * card's dynamic-range span; `'lin'` = linear magnitude 0→peak). Scoped to
   * the 'sono' slice. A display mode, NOT recorded in history. The dB-ness here
   * is the COLOUR, not the y-axis (which is frequency) — kept apart from
   * `yScale` so the two never get confused.
   */
  function setSonoColour(c: SonoColour) { patch('sono', v => ({ ...v, sonoColour: c })); }

  /**
   * Set (not toggle) the tf view's coherence right-axis mode (round-5 item 6):
   * `false` ⇒ the fixed `[0,1]` axis (default), `true` ⇒ auto-fit the coherence
   * data. A display mode like `xScale`/`yScale`, so NOT recorded in history.
   */
  function setCoherenceAuto(on: boolean) { patch('tf', v => ({ ...v, coherenceAuto: on })); }

  /** Set view `id`'s legend placement/visibility/compact-mode. */
  function setLegend(id: ViewId, legend: ViewSlice['legend']) { patch(id, v => ({ ...v, legend })); }

  /** Set or clear (null) the shared frequency scope. No history entry. */
  function setFreqScope(s: [number, number] | null) { freqScope.set(s); }

  /**
   * Set view `id`'s navigator visibility override (`true`/`false`), or `null`
   * to return it to auto. A display mode — not recorded in history.
   */
  function setNavigator(id: ViewId, open: boolean | null) {
    patch(id, v => ({ ...v, navigator: open }));
  }

  /** Snapshot the whole state as plain JSON-safe data (spec §11). */
  function serialize() { return { views: get(views), active: get(active), freqScope: get(freqScope) }; }

  /**
   * Restore a snapshot produced by `serialize` (accepts JSON
   * round-trips). Invalid snapshots — anything without all four view
   * slices present as objects — are IGNORED entirely; state is never
   * partially applied. Each slice is merged over `fresh()` defaults so
   * stale-schema snapshots missing newer fields get those defaults; an
   * unrecognised `active` view is coerced to 'time'. `freqScope` restores to
   * `null` unless the snapshot carries a valid `[lo, hi]` pair.
   */
  function restore(snap: unknown) {
    const s = snap as { views?: Record<string, unknown>; active?: unknown; freqScope?: unknown } | null;
    const raw = s?.views;
    if (typeof raw !== 'object' || raw === null) return;
    if (!VIEW_IDS.every(id => typeof raw[id] === 'object' && raw[id] !== null)) return;
    const merged = {} as Record<ViewId, ViewSlice>;
    for (const id of VIEW_IDS) {
      const slice = { ...fresh(), ...(raw[id] as Partial<ViewSlice>) };
      // History/future may arrive in the pre-round-5 `Range[]` shape (or with
      // malformed entries); coerce each to a valid RangeSnapshot and drop the
      // rest so back()/forward() never restore an undefined range.
      slice.history = (Array.isArray(slice.history) ? slice.history : [])
        .map(toSnapshot).filter((s): s is RangeSnapshot => s !== null);
      slice.future = (Array.isArray(slice.future) ? slice.future : [])
        .map(toSnapshot).filter((s): s is RangeSnapshot => s !== null);
      // `legend` is a NESTED object that gained `compact` (the dot-grid
      // legend mode) after snapshots were in the wild; the top-level merge
      // above only defaults a MISSING legend, so merge the nested object
      // over the fresh legend defaults too — an older legend keeps its
      // saved placement but restores `compact: false` (never undefined).
      slice.legend = { ...fresh().legend,
        ...(slice.legend && typeof slice.legend === 'object' ? slice.legend : {}) };
      // A missing or invalid grid level (pre-grid snapshots) restores as auto.
      if (!(GRID_LEVELS as readonly unknown[]).includes(slice.grid)) slice.grid = 0;
      // Same for the per-method sono axis memos: keep the valid ones only.
      const memos = (slice.sonoMethodAxes && typeof slice.sonoMethodAxes === 'object'
        ? slice.sonoMethodAxes : {}) as Partial<Record<SonoMethod, unknown>>;
      slice.sonoMethodAxes = { stft: toSonoAxisMemo(memos.stft), cwt: toSonoAxisMemo(memos.cwt) };
      merged[id] = slice;
    }
    views.set(merged);
    active.set((VIEW_IDS as readonly string[]).includes(s!.active as string)
      ? (s!.active as ViewId) : 'time');
    const fsRaw = s!.freqScope;
    const fsOk = Array.isArray(fsRaw) && fsRaw.length === 2
      && typeof fsRaw[0] === 'number' && typeof fsRaw[1] === 'number'
      && Number.isFinite(fsRaw[0]) && Number.isFinite(fsRaw[1]) && fsRaw[1] > fsRaw[0];
    freqScope.set(fsOk ? [fsRaw[0] as number, fsRaw[1] as number] : null);
  }

  return {
    active,
    /** Slice of the currently active view. */
    current: derived([views, active], ([$v, $a]) => $v[$a]),
    /** Frequency x-range shared across the TF family (tf wins over frequency). */
    sharedFreqRange: derived(views, $v => $v.tf.range.x ?? $v.frequency.range.x),
    freqScope,

    activate, setRange, back, forward, autoFit, relaxToAuto,
    beginTransient, setRangeLive, commitTransient, cancelTransient,
    setNyquistRange, setPhaseRange, setBodePhaseRange, setCoherenceAuto,
    setPlotType, setCoherence, setBlaSigma, setGrid, setXScale, setYScale,
    setSonoFreqScale, switchSonoMethod, setSonoColour, setLegend, setFreqScope, setNavigator,
    serialize, restore,
  };
}
