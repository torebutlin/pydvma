// stores/stages.ts
import { derived, writable } from 'svelte/store';
import type { ViewId } from './viewstate';

/**
 * One workflow stage in the bench ribbon (design spec §2). Stages are
 * UNNUMBERED — there are deliberately no digit-key shortcuts, so typing
 * a digit never switches views. `view` is the plot view a stage
 * activates (or `null` for stages like Export that keep the current
 * view), and `needs` is the capability gate that decides whether the
 * stage is enabled.
 */
export interface StageDef {
  id: 'setup' | 'acquire' | 'live' | 'time' | 'frequency' | 'tf' | 'bla' | 'sono' | 'fit' | 'overlap' | 'export';
  label: string;
  view: ViewId | null;               // null = keeps current view (export) or own render (live, overlap)
  needs: 'none' | 'liveSource' | 'fitEngine';
  /**
   * How finished the stage is. Absent: finished. `'beta'`: listed for
   * everyone with a "beta" mark, because it works but is not yet fully
   * tested. `'hidden'`: not ready for general use, so listed only when the
   * page was opened with `?beta=1` (`pydvma-serve --beta`,
   * `dvma.launch(beta=True)`), and then marked beta too.
   */
  status?: 'beta' | 'hidden';
  /**
   * A stage with a flag is listed only when the page's URL has `<flag>=1`
   * (see `stageFlags`); without it the app is exactly as before.
   */
  flag?: 'overlap';
}
// The ribbon's order is the order of a measurement (Tore, 2026-11-09):
// configure, watch the signal, record, then the analysis views in the
// order they build on each other (Fit needs a TF), the specialist stages,
// and Export last.
export const STAGES: StageDef[] = [
  { id: 'setup', label: 'Setup', view: null, needs: 'liveSource' },
  { id: 'live', label: 'Live', view: null, needs: 'liveSource' },
  { id: 'acquire', label: 'Acquire', view: 'time', needs: 'liveSource' },
  { id: 'time', label: 'Time', view: 'time', needs: 'none' },
  { id: 'frequency', label: 'Frequency', view: 'frequency', needs: 'none' },
  { id: 'tf', label: 'TF', view: 'tf', needs: 'none' },
  { id: 'fit', label: 'Fit', view: 'tf', needs: 'fitEngine' },
  // The experimental modal-overlap tool, listed only with `?overlap=1`. It is
  // none of the plot views (view null): App shows its own region for it, the
  // overlap charts (`components/overlap/OverlapView.svelte`).
  { id: 'overlap', label: 'Overlap', view: null, needs: 'fitEngine', flag: 'overlap' },
  { id: 'sono', label: 'Sonogram', view: 'sono', needs: 'none' },
  // Schoukens BLA ("Nonlin"): a measurement stage — it DRIVES the output and
  // captures, so it gates on a live source exactly like Acquire, and it lands
  // TF sets, so its view is 'tf'.
  { id: 'bla', label: 'Nonlin', view: 'tf', needs: 'liveSource', status: 'beta' },
  { id: 'export', label: 'Export', view: null, needs: 'none' },
];

/**
 * True when a page's query string asks for hidden stages: `?beta=1`.
 * The same switch serves the Pages app and the installed one, whose
 * launchers add it with `--beta` / `beta=True`.
 */
export function betaRequested(search: string): boolean {
  return new URLSearchParams(search).get('beta') === '1';
}

/** The flags of `STAGES` a page's query string switches on (`?overlap=1`). */
export function stageFlags(search: string): Set<string> {
  const q = new URLSearchParams(search);
  const on = new Set<string>();
  for (const s of STAGES) if (s.flag && q.get(s.flag) === '1') on.add(s.flag);
  return on;
}

/**
 * The stages the ribbon lists: `'hidden'` ones only when `showHidden`, and
 * a flagged one only when its flag is in `flags`.
 */
export function visibleStages(
  stages: StageDef[], showHidden: boolean, flags: ReadonlySet<string> = new Set(),
): StageDef[] {
  return stages.filter(s => (s.status !== 'hidden' || showHidden) && (!s.flag || flags.has(s.flag)));
}

/** The flags this page was opened with, read once from its URL. */
export const pageFlags: ReadonlySet<string> =
  typeof window !== 'undefined' ? stageFlags(window.location.search) : new Set();

/** Whether this page shows hidden stages, read once from its URL. */
export const showHiddenStages =
  typeof window !== 'undefined' && betaRequested(window.location.search);

/**
 * Capability gates for the stage ribbon. In Plan 1 both are OFF: there
 * is no live data source (acquisition arrives in Plan 2) and no mode-
 * fitting engine, so Setup/Acquire (liveSource) and Fit (fitEngine)
 * render greyed and non-clickable.
 */
export const capabilities = writable({ liveSource: false, fitEngine: false }); // Plan 1: both off
/**
 * The ribbon's selected stage. The app OPENS on Setup, the first stage of
 * the measurement workflow (Setup → Live → Acquire → … → Export), so a new user
 * starts where a measurement starts. Two things move it off Setup without a
 * click: App falls back to Time once boot finds no live source (Setup would
 * stay gated), and loading a file from Setup or Live jumps to its data.
 */
export const activeStage = writable<StageDef['id']>('setup');
/**
 * The listed stages (see `visibleStages`) annotated with their current
 * `enabled` flag: `none`-gated stages are always enabled; the rest follow
 * their capability gate.
 */
export const enabledStages = derived(capabilities, $c =>
  visibleStages(STAGES, showHiddenStages, pageFlags).map(s => ({ ...s, enabled: s.needs === 'none'
    || (s.needs === 'liveSource' && $c.liveSource)
    || (s.needs === 'fitEngine' && $c.fitEngine) })));

/** Hover text of a gated, disabled stage tab: what it is waiting for. */
export function disabledStageTitle(s: Pick<StageDef, 'id' | 'label' | 'needs'>): string {
  return s.needs === 'liveSource'
    ? 'Recording from a live input arrives in a future update'
    : `${s.label} needs a computed transfer function — run Calc TF first`;
}
