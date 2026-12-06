<script lang="ts">
  /**
   * The overlap stage's plot region (`?overlap=1`): five charts stacked on
   * one shared log frequency axis — mobility, loss factor η, modal overlap m,
   * mode spacing 1/n and mass — then the readout of the selected band.
   *
   * Each chart has a header (its title and marker key; the η chart's carries
   * the η | Q | T60 toggle), and a regime key (the six regimes with their
   * shading) sits under the mobility chart. The bands are shaded by the focus
   * line's regimes (`bandSpans`). A click in any chart selects that band in
   * all five and makes the nearest marker's line the focus; a drag across x
   * zooms all five; a double-click resets the zoom. Selection, focus, zoom and
   * the η mode live in the overlap store and stay out of the undo history.
   *
   * The readout (`overlap-readout`): the selected band's numbers
   * (`readoutLine`), its reason, the line it reads with ‹ › to step through
   * the lines (and 'pooled' when the result has a pooled line), and the
   * `overlap-show-evidence` button. The evidence view (`OverlapEvidence`)
   * opens between the charts and the readout, so the readout stays in sight
   * while the charts shrink and scroll. Before any result the region says what
   * Calc does. The charts fill the region's width and share its height,
   * scrolling when it is short.
   */
  import type { OverlapStore } from '../../lib/stores/overlap';
  import type { createOverlapController } from '../../lib/overlap/controller';
  import {
    bandSpans, chartSeries, chartXDomain, CHART_IDS, type ChartId, type EtaMode,
  } from '../../lib/overlap/charts';
  import { fmtHz, REGIME_FILL, REGIME_NAMES, readoutLine } from '../../lib/overlap/format';
  import { stepBand } from '../../lib/overlap/evidence';
  import type { OverlapResult, Regime } from '../../lib/overlap/types';
  import OverlapChart from './OverlapChart.svelte';
  import OverlapEvidence from './OverlapEvidence.svelte';
  import Segmented from '../Segmented.svelte';
  import { untrack } from 'svelte';

  let {
    overlap,
    controller,
    onsavefile = undefined,
    notify = undefined,
  }: {
    overlap: OverlapStore;
    controller: ReturnType<typeof createOverlapController>;
    /** Deliver a saved file (the damping panel's path); used by the chart saves. */
    onsavefile?: (name: string, bytes: Uint8Array) => Promise<string | null | void>;
    /** Toast feedback for saves. */
    notify?: (message: string, level: 'success' | 'error' | 'info') => void;
  } = $props();

  // NB not named `state` (a local `state` shadows the rune for svelte-check).
  const ov = $derived($overlap);
  const result = $derived(ov.result);
  const inputs = $derived(ov.inputs);

  const TITLES: Record<ChartId, string> = {
    mobility: 'Mobility', eta: 'Loss factor', m: 'Modal overlap', spacing: 'Mode spacing', mass: 'Mass',
  };
  const KEYS: Record<ChartId, string> = {
    mobility: '— |Y|   ▬ direct field ⟨Y⟩ per band',
    eta: '● correlation   ○ band decay   + fitted modes',
    m: '● estimate   ○ Re+Im   × peak count   + fitted modes   ┄ m = 1',
    spacing: '● estimate   ○ Re+Im   × peak count   + fitted modes',
    mass: '● M from a calibrated point FRF',
  };
  const ETA_OPTIONS: { value: EtaMode; label: string; title: string; testid: string }[] = [
    { value: 'eta', label: 'η', title: 'Loss factor η', testid: 'overlap-eta-mode-eta' },
    { value: 'Q', label: 'Q', title: 'Q = 1/η', testid: 'overlap-eta-mode-Q' },
    { value: 'T60', label: 'T60', title: 'T60 = 2.2/(f·η) s, the reading for rooms', testid: 'overlap-eta-mode-T60' },
  ];
  const REGIMES = Object.keys(REGIME_NAMES) as Regime[];

  const xDomain = $derived(result ? chartXDomain(result, ov.zoom) : ([1, 10] as [number, number]));
  const spans = $derived(result ? bandSpans(result, ov.focus) : []);
  const series = $derived(result && inputs
    ? CHART_IDS.map((id) => ({ id, s: chartSeries(id, result, inputs, ov.etaMode) }))
    : []);
  /** The bottom chart that draws axes carries the x label. */
  const lastAxes = $derived([...series].reverse().find((c) => !c.s.note)?.id ?? null);

  /** The lines the readout steps through: each line, then 'pooled' when there is one. */
  function lineOrder(r: OverlapResult): (number | 'pooled')[] {
    const order: (number | 'pooled')[] = r.lines.map((_, i) => i);
    if (r.pooled !== null) order.push('pooled');
    return order;
  }
  /** `line` if it exists in `r`, else line 0. */
  function validLine(r: OverlapResult, line: number | 'pooled'): number | 'pooled' {
    return lineOrder(r).includes(line) ? line : 0;
  }

  const readLine = $derived(result ? validLine(result, ov.selected?.line ?? ov.focus) : 0);
  const readLineData = $derived(result
    ? (readLine === 'pooled' ? result.pooled : result.lines[readLine as number]) ?? null : null);
  const selBand = $derived(result && ov.selected !== null && ov.selected.band < result.fc.length
    ? ov.selected.band : null);

  // The shading follows the pooled estimate when there is one: a result that
  // brings a pooled line where the last one had none moves the focus to it.
  // Later results (and a return to the stage) keep the focus the user chose
  // (a click, or ‹ ›).
  let hadPooled = untrack(() => overlap.get().result?.pooled != null);
  $effect(() => {
    if (!result) return;
    const has = result.pooled !== null;
    if (has && !hadPooled) {
      overlap.setFocus('pooled');
      // A kept selection follows the shading, so the readout and the evidence do too.
      const sel = overlap.get().selected;
      if (sel) overlap.select({ band: sel.band, line: 'pooled' });
    }
    hadPooled = has;
  });

  function onSelect(band: number, line: number | 'pooled' | null): void {
    if (!result) return;
    const l = line ?? validLine(result, ov.focus);
    overlap.setFocus(l);
    overlap.select({ band, line: l });
  }

  function stepLine(dir: -1 | 1): void {
    if (!result) return;
    const order = lineOrder(result);
    const next = order[(order.indexOf(readLine) + dir + order.length) % order.length];
    overlap.setFocus(next);
    if (ov.selected) overlap.select({ band: ov.selected.band, line: next });
  }

  function showEvidence(): void {
    overlap.openEvidence(true);
  }

  // While the evidence view is open, the selected band's evidence is loaded
  // whenever the band or line changes (the store clears it then) and on opening.
  // (`evidenceKey` is a string, so the effect reruns only when it really changes,
  // not on every store update.)
  const evidenceKey = $derived(ov.evidenceOpen && ov.selected ? `${ov.selected.band}:${ov.selected.line}` : '');
  $effect(() => {
    if (evidenceKey === '') return;
    untrack(() => { if (overlap.get().evidence === null) void controller.loadEvidence(); });
  });

  /** The evidence view's ‹ ›: the neighbouring band, same line, evidence reloaded. */
  function stepEvidence(dir: -1 | 1): void {
    if (!result || !ov.selected) return;
    const band = stepBand(result, ov.selected.band, dir);
    if (band === ov.selected.band) return;
    overlap.select({ band, line: ov.selected.line });
  }

  const evExpected = $derived(selBand !== null && result && readLineData
    ? readLineData.n[selBand] * (result.fHi[selBand] - result.fLo[selBand]) : NaN);
</script>

<div class="ov-view" data-testid="overlap-view">
  {#if !result || !inputs}
    <div class="ov-empty">
      <p class="es-title">Overlap</p>
      <p class="es-sub" data-testid="overlap-empty">Calc to estimate η, m and the mode spacing band by band</p>
    </div>
  {:else}
    <div class="ov-charts">
      {#each series as c (c.id)}
        <section class="ov-card" class:noted={!!c.s.note} aria-label={TITLES[c.id]}>
          <header class="ov-head">
            <span class="ov-title">{TITLES[c.id]}</span>
            <span class="ov-key">{KEYS[c.id]}</span>
            {#if c.id === 'eta'}
              <Segmented options={ETA_OPTIONS} value={ov.etaMode} ariaLabel="Loss factor reading"
                testid="overlap-eta-mode" onchange={(v) => overlap.setEtaMode(v)} />
            {/if}
          </header>
          <div class="ov-plot">
            <OverlapChart id={c.id} series={c.s} {result} {spans} {xDomain} selectedBand={selBand}
              showXLabel={c.id === lastAxes} onselect={onSelect} onzoom={(z) => overlap.setZoom(z)} />
          </div>
        </section>
        {#if c.id === 'mobility'}
          <div class="ov-regimes" data-testid="overlap-regime-key">
            {#each REGIMES as regime (regime)}
              {@const f = REGIME_FILL[regime]}
              <span class="ov-reg">
                <i class="sw" class:hatch={!!f?.hatch} style:--sw-color={f?.color ?? 'transparent'}
                  style:--sw-opacity={f ? (f.hatch ? Math.min(1, f.opacity * 2) : f.opacity) : 0}></i>
                {REGIME_NAMES[regime]}
              </span>
            {/each}
            <span class="ov-reg faded-note">faded marker: a route the band's regime does not use</span>
          </div>
        {/if}
      {/each}
    </div>

    {#if ov.evidenceOpen && selBand !== null}
      <OverlapEvidence evidence={ov.evidence} busy={ov.evidenceBusy} error={ov.evidenceError}
        title="{fmtHz(result.fc[selBand])} · line: {readLineData?.label ?? ''}"
        eta={readLineData ? readLineData.eta[selBand] : NaN} expected={evExpected}
        pooled={readLine === 'pooled'} atFirst={selBand === 0} atLast={selBand === result.fc.length - 1}
        onprev={() => stepEvidence(-1)} onnext={() => stepEvidence(1)}
        onclose={() => overlap.openEvidence(false)} />
    {/if}

    <div class="ov-readout" data-testid="overlap-readout">
      <div class="ro-main">
        {#if selBand !== null && readLineData}
          <p class="ro-line" data-testid="overlap-readout-line">{readoutLine(readLineData, result, selBand)}</p>
          {#if readLineData.reason[selBand]}
            <p class="ro-reason" data-testid="overlap-readout-reason">{readLineData.reason[selBand]}</p>
          {/if}
        {:else}
          <p class="ro-hint">Click a band in any chart to read its estimates; drag across to zoom, double-click to reset.</p>
        {/if}
      </div>
      <div class="ro-side">
        <span class="ro-which">
          {#if lineOrder(result).length > 1}
            <button class="ro-btn" data-testid="overlap-line-prev" title="Previous line" aria-label="Previous line"
              onclick={() => stepLine(-1)}>‹</button>
          {/if}
          <span data-testid="overlap-readout-label">line: {readLineData?.label ?? ''}</span>
          {#if lineOrder(result).length > 1}
            <button class="ro-btn" data-testid="overlap-line-next" title="Next line" aria-label="Next line"
              onclick={() => stepLine(1)}>›</button>
          {/if}
        </span>
        <button class="ro-ev" data-testid="overlap-show-evidence" disabled={selBand === null}
          title={selBand === null ? 'Select a band first' : 'Show the evidence behind this band'}
          onclick={showEvidence}>show evidence</button>
      </div>
    </div>
  {/if}
</div>

<style>
  .ov-view {
    display: flex;
    flex-direction: column;
    height: 100%;
    min-height: 0;
  }
  .ov-empty {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    color: var(--muted);
  }
  .es-title { margin: 0; font-weight: 600; color: var(--text); }
  .es-sub { margin: 0; font-size: 13px; }
  .ov-charts {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    padding: 4px 6px 2px;
  }
  .ov-card {
    flex: 1 0 130px;
    min-height: 130px;
    display: flex;
    flex-direction: column;
  }
  .ov-card.noted { flex: none; min-height: 0; }
  .ov-head {
    flex: none;
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 22px;
    padding: 0 4px 0 12px;
    flex-wrap: wrap;
  }
  .ov-title {
    font: 600 11.5px var(--font-body, system-ui, sans-serif);
    color: var(--text);
  }
  .ov-key {
    font: 10.5px var(--font-body, system-ui, sans-serif);
    color: var(--muted);
    white-space: pre;
    margin-right: auto;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .ov-plot {
    flex: 1;
    min-height: 0;
    position: relative;
  }
  .ov-card.noted .ov-plot { flex: none; }
  .ov-regimes {
    flex: none;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 14px;
    padding: 2px 12px 6px 58px;
    font: 10.5px var(--font-body, system-ui, sans-serif);
    color: var(--muted);
  }
  .ov-reg { display: inline-flex; align-items: center; gap: 5px; }
  .faded-note { font-style: italic; }
  .sw {
    display: inline-block;
    width: 14px;
    height: 10px;
    border: 1px solid var(--border-strong);
    border-radius: 2px;
    position: relative;
    overflow: hidden;
  }
  .sw::before {
    content: '';
    position: absolute;
    inset: 0;
    background: var(--sw-color);
    opacity: var(--sw-opacity);
  }
  .sw.hatch::before {
    background: repeating-linear-gradient(45deg, var(--sw-color) 0 2px, transparent 2px 4px);
  }
  .ov-readout {
    flex: none;
    display: flex;
    align-items: flex-start;
    gap: 12px;
    border-top: 1px solid var(--border);
    padding: 6px 10px;
    font: 12px var(--font-body, system-ui, sans-serif);
    color: var(--text);
  }
  .ro-main { flex: 1; min-width: 0; }
  .ro-main p { margin: 0; }
  .ro-line { font-family: var(--font-mono, ui-monospace, monospace); font-size: 11.5px; }
  .ro-reason, .ro-hint { color: var(--muted); margin-top: 2px !important; }
  .ro-side { flex: none; display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end; }
  .ro-which { display: inline-flex; align-items: center; gap: 4px; color: var(--muted); white-space: nowrap; }
  .ro-btn {
    border: 1px solid var(--border);
    background: var(--control-bg);
    color: var(--text);
    border-radius: 4px;
    width: 20px;
    height: 20px;
    line-height: 1;
    cursor: pointer;
    padding: 0;
  }
  .ro-btn:hover { background: var(--hover-bg); }
  .ro-ev {
    height: 24px;
    padding: 0 9px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--control-bg);
    color: var(--text);
    font: 500 11.5px var(--font-body, system-ui, sans-serif);
    cursor: pointer;
    white-space: nowrap;
  }
  .ro-ev:hover:not(:disabled) { border-color: var(--border-strong); background: var(--hover-bg); }
  .ro-ev:disabled { opacity: 0.5; cursor: default; }
</style>
