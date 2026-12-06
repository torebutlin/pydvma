<script lang="ts">
  /**
   * Fixed-height context-card frame (design spec §3; visuals ported
   * from dev/mockups/round2-bench.html `.ctx-zone`).
   *
   * In WIDE mode the zone is a fixed 118px tall so the frame never
   * jumps as stages switch. The four analysis stages (time / frequency
   * / tf / sono) render their real card here, wired to the shared
   * stores + analysis actions; stages without a Task-12 card (setup /
   * acquire / fit / export) fall back to a muted placeholder that holds
   * the same frame. In NARROW mode the height relaxes to a min-height
   * and the card body may scroll (`.ctx-body` overflow) if its controls
   * exceed the frame.
   */
  import { activeStage, STAGES } from '../lib/stores/stages';
  import type { ViewState } from '../lib/stores/viewstate';
  import type { Selection } from '../lib/stores/selection';
  import type { Actions } from '../lib/analysis/actions';
  import type { Exporter } from '../lib/export/data';
  import type { AnalysisSettings } from '../lib/stores/analysisSettings';
  import type { AcquireStore } from '../lib/stores/acquire';
  import type { MonitorStore } from '../lib/stores/monitor';
  import type { ModalStore } from '../lib/stores/modal';
  import type { DampingStore } from '../lib/stores/damping';
  import type { BlaStore } from '../lib/stores/bla';
  import type { OverlapStore } from '../lib/stores/overlap';
  import type { createOverlapController } from '../lib/overlap/controller';
  import type { WorkDir } from '../lib/files/workdir';
  import type { Toasts } from '../lib/stores/toast';
  import TimeCard from './cards/TimeCard.svelte';
  import FrequencyCard from './cards/FrequencyCard.svelte';
  import TFCard from './cards/TFCard.svelte';
  import SonoCard from './cards/SonoCard.svelte';
  import FitCard from './cards/FitCard.svelte';
  import ExportCard from './cards/ExportCard.svelte';
  import SetupCard from './cards/SetupCard.svelte';
  import AcquireCard from './cards/AcquireCard.svelte';
  import LiveCard from './cards/LiveCard.svelte';
  import BlaCard from './cards/BlaCard.svelte';
  import OverlapCard from './cards/OverlapCard.svelte';

  let {
    narrow = false,
    viewState,
    selection,
    actions,
    exporter = undefined,
    analysisSettings,
    acquire,
    monitor,
    modal,
    damping,
    bla,
    overlap = undefined,
    overlapController = undefined,
    onFitDamping,
    onsavefigure,
    workdir,
    onsave,
    toasts,
    hasData = false,
    autosaveEnabled = $bindable(true),
  }: {
    narrow?: boolean;
    viewState: ViewState;
    selection: Selection;
    actions: Actions;
    /** Export CSV / Export Matlab accessor (built in App from Save's document). */
    exporter?: Exporter;
    /** Per-set analysis settings + shared target (Task R1). */
    analysisSettings: AnalysisSettings;
    /** Acquisition store (Plan 2 Web Audio). */
    acquire: AcquireStore;
    /** Monitor store (Plan 2 Live oscilloscope). */
    monitor: MonitorStore;
    /** Modal-fit store (Task A1) — drives the Fit card. */
    modal: ModalStore;
    /** Interactive damping store (round-7) — the Sono card opens its panel. */
    damping: DampingStore;
    /** Schoukens BLA run store — drives the Nonlin stage's card. */
    bla: BlaStore;
    /** Overlap tool store and controller; present only with `?overlap=1`. */
    overlap?: OverlapStore;
    overlapController?: ReturnType<typeof createOverlapController>;
    /** Run/refresh the damping fit with the damping store's current knobs. */
    onFitDamping: () => void;
    /** App's Save Figure, handed the Export card's filename (the figure source and dialogs live in App). */
    onsavefigure: (base: string) => Promise<void>;
    /** Working directory for the Export card's data exports. */
    workdir: WorkDir | null;
    /** Header's Save Dataset handler (reused by the Export card, which can
     *  hand it a "Choose sets…" subset pick; absent ⇒ the whole document). */
    onsave: (setIds?: readonly number[]) => void;
    /** Shared toast store. */
    toasts: Toasts;
    /** Whether any dataset is loaded (gates figure export). */
    hasData?: boolean;
    autosaveEnabled?: boolean;
  } = $props();

  const labelOf = (id: string): string => STAGES.find((s) => s.id === id)?.label ?? '';

  /** Why a not-yet-built stage is empty — shown in its placeholder card. */
  const noteFor = (_id: string): string => 'Controls arrive in a later plan.';
</script>

<div class="ctx-zone" class:narrow>
  {#if $activeStage === 'setup'}
    <SetupCard {acquire} {monitor} />
  {:else if $activeStage === 'acquire'}
    <AcquireCard {acquire} {actions} {toasts} />
  {:else if $activeStage === 'live'}
    <LiveCard {monitor} />
  {:else if $activeStage === 'time'}
    <TimeCard {viewState} {selection} {actions} {analysisSettings} />
  {:else if $activeStage === 'frequency'}
    <FrequencyCard {actions} {selection} {analysisSettings} />
  {:else if $activeStage === 'tf'}
    <TFCard {viewState} {selection} {actions} {analysisSettings} />
  {:else if $activeStage === 'bla'}
    <BlaCard {bla} {acquire} {actions} {selection} {viewState} {toasts} />
  {:else if $activeStage === 'sono'}
    <SonoCard {viewState} {actions} {selection} {analysisSettings} {damping} {onFitDamping} />
  {:else if $activeStage === 'fit'}
    <FitCard {actions} {analysisSettings} {selection} {viewState} {modal} />
  {:else if $activeStage === 'overlap' && overlap && overlapController}
    <OverlapCard {overlap} controller={overlapController} {actions} {selection} />
  {:else if $activeStage === 'export'}
    <ExportCard {onsavefigure} {workdir} {onsave} {toasts} {hasData} {exporter} bind:autosaveEnabled />
  {:else}
    <section class="ctx-card card-controls" aria-label="stage controls">
      <div class="ctx-name">
        <span class="cn-t">{labelOf($activeStage)}</span>
        <span class="cn-s">stage</span>
      </div>
      <div class="ctx-body">
        <span class="ctx-note">{noteFor($activeStage)}</span>
      </div>
    </section>
  {/if}
</div>

<style>
  .ctx-zone {
    flex: 0 0 auto;
    /* Grows to fit the tallest card (e.g. PSD's resolution row) rather than
       clipping/scrolling — 118px is the floor, not a fixed ceiling. */
    min-height: 118px;
    padding: 9px 16px;
    background: var(--bg);
  }
  .ctx-note {
    font-size: 12px;
    color: var(--muted);
    font-style: italic;
  }
</style>
