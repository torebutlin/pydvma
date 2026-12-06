/**
 * The overlap tool's session state (`?overlap=1`): its settings, the latest
 * result with the inputs and settings it was computed from, the selected
 * band cell, the evidence behind it, and the card's view choices. Session
 * only — nothing here is persisted or enters the undo history. The logic
 * that runs calcs lives in `lib/overlap/controller.ts`.
 */
import { get, writable } from 'svelte/store';
import {
  DEFAULT_OVERLAP_SETTINGS, type OverlapInputs, type OverlapSettings,
} from '../overlap/payload';
import type { OverlapEvidence, OverlapResult } from '../overlap/types';

/** One band of one line (or of the pooled estimate). */
export interface OverlapSelection { band: number; line: number | 'pooled' }

export interface OverlapState {
  settings: OverlapSettings;
  result: OverlapResult | null;
  /** The inputs `result` was computed from. */
  inputs: OverlapInputs | null;
  /** The settings `result` was computed from. */
  resultSettings: OverlapSettings | null;
  busy: boolean;
  error: string;
  info: string;
  /** The line whose regimes shade the bands. */
  focus: number | 'pooled';
  selected: OverlapSelection | null;
  /** The frequency window of the plot, or null for the whole band range. */
  zoom: [number, number] | null;
  etaMode: 'eta' | 'Q' | 'T60';
  evidenceOpen: boolean;
  evidence: OverlapEvidence | null;
  evidenceBusy: boolean;
  evidenceError: string;
}

function initial(): OverlapState {
  return {
    settings: { ...DEFAULT_OVERLAP_SETTINGS }, result: null, inputs: null, resultSettings: null,
    busy: false, error: '', info: '', focus: 0, selected: null, zoom: null, etaMode: 'eta',
    evidenceOpen: false, evidence: null, evidenceBusy: false, evidenceError: '',
  };
}

/** Whether `line` exists in `r` (a pooled line only when the result has one). */
function lineExists(r: OverlapResult, line: number | 'pooled'): boolean {
  return line === 'pooled' ? r.pooled !== null : Number.isInteger(line) && line >= 0 && line < r.lines.length;
}

/** Whether `b` has the same bands as `a`: the same count and centre frequencies. */
function sameBands(a: OverlapResult | null, b: OverlapResult): boolean {
  if (a === null || a.fc.length !== b.fc.length) return false;
  for (let k = 0; k < a.fc.length; k++) if (!Object.is(a.fc[k], b.fc[k])) return false;
  return true;
}

export function createOverlapStore() {
  const { subscribe, update } = writable<OverlapState>(initial());
  const set = (patch: Partial<OverlapState>) => update((s) => ({ ...s, ...patch }));
  return {
    subscribe,
    get: () => get({ subscribe }),
    setSettings: (partial: Partial<OverlapSettings>) =>
      update((s) => ({ ...s, settings: { ...s.settings, ...partial } })),
    /**
     * Land a result with the inputs and settings it came from. Clears the
     * error.
     *
     * A selection stays only while the bands are the same as the last
     * result's (the same count and centre frequencies: an index into octave
     * bands means another frequency in third octaves) and its line still
     * exists. The focus stays while its line exists, else falls back to line
     * 0 ('pooled' is kept only while the result has a pooled estimate).
     *
     * The shading follows the pooled estimate when there is one: a result
     * that brings a pooled line where the last result had none moves the
     * focus to it, and a kept selection's line with it, so the readout and
     * the evidence match the shading. Later results keep the focus the user
     * chose (a click, or ‹ ›). The rule lives here, not in the view, so a
     * result that lands while the stage is closed follows it too.
     */
    setResult(result: OverlapResult, inputs: OverlapInputs, settings: OverlapSettings) {
      update((s) => {
        const sel = s.selected;
        const keep = sel !== null && sameBands(s.result, result) && lineExists(result, sel.line);
        const toPooled = result.pooled !== null && (s.result === null || s.result.pooled === null);
        let selected = keep ? sel : null;
        if (selected !== null && toPooled) selected = { band: selected.band, line: 'pooled' };
        const focus = toPooled ? 'pooled' : lineExists(result, s.focus) ? s.focus : 0;
        // Evidence is kept only while its view is open (the controller reloads it then)
        // and the selection is unchanged; a closed view must not come back showing an
        // older result's band.
        const sameCell = keep && selected !== null && selected.line === sel!.line;
        return {
          ...s, result, inputs, resultSettings: { ...settings }, error: '', info: '',
          selected, focus,
          evidence: sameCell && s.evidenceOpen ? s.evidence : null,
          evidenceError: sameCell ? s.evidenceError : '',
        };
      });
    },
    setBusy: (busy: boolean) => set({ busy }),
    setError: (error: string) => set({ error, info: '' }),
    setInfo: (info: string) => set({ info, error: '' }),
    setFocus: (focus: number | 'pooled') => set({ focus }),
    /** Select a band cell; the evidence and its error go when the band or line changes. */
    select: (selected: OverlapSelection | null) => update((s) => {
      const same = selected !== null && s.selected !== null
        && selected.band === s.selected.band && selected.line === s.selected.line;
      return same ? { ...s, selected }
        : { ...s, selected, evidence: null, evidenceError: '' };
    }),
    setZoom: (zoom: [number, number] | null) => set({ zoom }),
    setEtaMode: (etaMode: 'eta' | 'Q' | 'T60') => set({ etaMode }),
    openEvidence: (evidenceOpen: boolean) => set({ evidenceOpen }),
    setEvidence: (evidence: OverlapEvidence | null) => set({ evidence }),
    setEvidenceBusy: (evidenceBusy: boolean) => set({ evidenceBusy }),
    setEvidenceError: (evidenceError: string) => set({ evidenceError }),
  };
}

export type OverlapStore = ReturnType<typeof createOverlapStore>;
