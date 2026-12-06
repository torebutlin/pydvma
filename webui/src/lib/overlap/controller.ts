/**
 * The overlap tool's controller: runs the estimate, keeps it fresh while the
 * Overlap stage is open, and loads the evidence behind a selected band. It
 * owns no state of its own beyond sequence numbers and a stale flag; what the
 * card shows lives in the overlap store (`lib/stores/overlap.ts`).
 *
 * Calcs are sequence-guarded: only the latest request lands, so a slow older
 * one finishing late can never overwrite a newer result. A failure keeps the
 * previous result on screen; a Stop (a rejected promise) is reported as
 * information, not as an error.
 */
import type { Readable } from 'svelte/store';
import type { Actions } from '../analysis/actions';
import { createLiveCalc } from '../analysis/liveCalc';
import { ENGINE_STOPPED_MESSAGE, isEngineStopped } from '../stores/engine';
import type { OverlapStore } from '../stores/overlap';
import type { OverlapInputs, OverlapSettings } from './payload';

/** Shown when the legend and tray hold no TF line to estimate. */
export const NO_LINES_MESSAGE = 'show a TF line in the legend or tray';

/** The quiet window before a live recompute, in milliseconds. */
const LIVE_MS = 300;

/**
 * The settings the engine is sent for `inputs`: pooled only when the user
 * asked for it and there are two or more lines. The kind and axis refusals
 * are the engine's to make (it retries unpooled and says why), so they are
 * not pre-judged here.
 */
function sendSettings(s: OverlapSettings, inputs: OverlapInputs): OverlapSettings {
  return { ...s, mode: s.mode === 'pooled' && inputs.lines.length >= 2 ? 'pooled' : 'each' };
}

export function createOverlapController(deps: {
  store: OverlapStore;
  actions: Pick<Actions, 'overlapInputs' | 'calcOverlap' | 'overlapEvidence'>;
}) {
  const { store, actions } = deps;
  let calcSeq = 0;
  let evidenceSeq = 0;
  let active = false;
  let stale = false;

  /** Estimate the visible TF lines with the current settings. */
  async function calc(): Promise<void> {
    stale = false;
    // Inputs and the call back to back: nothing may change the lines between.
    const inputs = actions.overlapInputs();
    if (inputs.lines.length === 0) {
      calcSeq += 1;                  // an older in-flight result must not land now
      store.setBusy(false);
      store.setError(NO_LINES_MESSAGE);
      return;
    }
    const settings = { ...store.get().settings };
    const seq = ++calcSeq;
    store.setError('');
    store.setInfo('');
    store.setBusy(true);
    let pending;
    try {
      pending = actions.calcOverlap(sendSettings(settings, inputs), inputs);
    } catch (e) {
      pending = Promise.reject(e);
    }
    try {
      const result = await pending;
      if (seq !== calcSeq) return;
      store.setResult(result, inputs, settings);
      store.setBusy(false);
      if (store.get().evidenceOpen) void loadEvidence();
    } catch (e) {
      if (seq !== calcSeq) return;
      store.setBusy(false);
      if (isEngineStopped(e)) store.setInfo(ENGINE_STOPPED_MESSAGE);
      else store.setError(e instanceof Error ? e.message : String(e));
    }
  }

  const live = createLiveCalc(() => store.get().result !== null, () => { void calc(); }, LIVE_MS);

  /** Recompute soon (debounced), once a first result exists. */
  function schedule(): void {
    live.schedule();
  }

  /** The stage is open (true) or closed; opening refreshes a stale result once. */
  function setActive(next: boolean): void {
    active = next;
    if (!next) {
      live.cancel();
      return;
    }
    if (stale && store.get().result !== null) void calc();
  }

  /** The lines or their data changed: recompute now if open, else on opening. */
  function inputsChanged(): void {
    if (active) schedule();
    else stale = true;
  }

  /**
   * Load the evidence of the selected band, from the inputs and settings the
   * result on screen was computed from (never the current settings), so the
   * payload matches the result and the engine's cache. An empty or noise
   * band still asks: the evidence carries the reason.
   *
   * Only the latest load lands, and only while it still matches what is on
   * screen: a load whose band or line is no longer the selected one, or whose
   * result has been replaced by a recompute, is dropped (with its error) and
   * just clears the busy flag. The selection and the result change in the
   * store without telling the controller (a click, a recompute with the view
   * closed), so the sequence number alone cannot catch those.
   */
  async function loadEvidence(): Promise<void> {
    const { selected, inputs, resultSettings, result } = store.get();
    const seq = ++evidenceSeq;
    if (selected === null || inputs === null || resultSettings === null) {
      store.setEvidence(null);
      store.setEvidenceBusy(false);
      return;
    }
    const { band, line } = selected;
    /** Whether the store still shows what this load was asked for. */
    const current = (): boolean => {
      const now = store.get();
      return now.result === result && now.inputs === inputs
        && now.selected !== null && now.selected.band === band && now.selected.line === line;
    };
    store.setEvidenceBusy(true);
    store.setEvidenceError('');
    let pending;
    try {
      pending = actions.overlapEvidence(sendSettings(resultSettings, inputs), inputs, band, line);
    } catch (e) {
      pending = Promise.reject(e);
    }
    try {
      const ev = await pending;
      if (seq !== evidenceSeq) return;
      store.setEvidenceBusy(false);
      if (current()) store.setEvidence(ev);
    } catch (e) {
      if (seq !== evidenceSeq) return;
      store.setEvidenceBusy(false);
      if (!current()) return;
      store.setEvidence(null);
      if (!isEngineStopped(e)) store.setEvidenceError(e instanceof Error ? e.message : String(e));
    }
  }

  /** Drop the pending recompute and ignore anything still in flight. */
  function dispose(): void {
    live.cancel();
    calcSeq += 1;
    evidenceSeq += 1;
    active = false;
  }

  return { calc, schedule, setActive, inputsChanged, loadEvidence, dispose };
}

export type OverlapController = ReturnType<typeof createOverlapController>;

/**
 * Wire `ctl` to the app's stores (App calls this only with `?overlap=1`).
 * A change of anything the lines are built from marks the result stale, or
 * schedules a recompute while the stage is open (`inputsChanged`): the
 * legend (which lines are visible), the derived TF results (their data) and
 * the modal fit (each line's fit column, the fit matrix behind the + markers
 * and the α hint, and the Fit card's type that 'auto' falls back to).
 * `activeStage` opens and closes the stage. A store calls its subscriber
 * once on subscribe; that first call is not a change and is skipped.
 * Returns a function that unsubscribes them all.
 */
export function connectOverlapController(ctl: OverlapController, sources: {
  legendEntries: Readable<unknown>;
  derived: Readable<unknown>;
  modal: Readable<unknown>;
  activeStage: Readable<string>;
}): () => void {
  const quiet = (fn: () => void) => { let first = true; return () => { if (first) first = false; else fn(); }; };
  const unsubs = [
    sources.legendEntries.subscribe(quiet(() => ctl.inputsChanged())),
    sources.derived.subscribe(quiet(() => ctl.inputsChanged())),
    sources.modal.subscribe(quiet(() => ctl.inputsChanged())),
    sources.activeStage.subscribe((id) => ctl.setActive(id === 'overlap')),
  ];
  return () => { for (const u of unsubs) u(); };
}
