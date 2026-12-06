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
   *
   * Saves (with `onsavefile`): each chart that draws axes has a save button
   * in its header (`overlap-save-<chartId>`) and each evidence panel one
   * (`overlap-save-evidence-<panel>`); they write print figures
   * (`lib/export/overlapFigure.ts`) as the damping panel's charts do, one file
   * per format ticked in the Export stage (`figureOptions`), named
   * `overlap-<chartId>_<stamp>` and `overlap-evidence-<panel>-band<k>_<stamp>`.
   * The view's header holds `overlap-save-csv`, the band table
   * (`overlapCsv`) as `overlap-bands_<stamp>.csv`. The header's Save Figure
   * saves the stacked charts (App's `saveFigure`).
   */
  import type { OverlapStore } from '../../lib/stores/overlap';
  import type { createOverlapController } from '../../lib/overlap/controller';
  import {
    bandSpans, chartSeries, chartXDomain, CHART_IDS, type ChartId, type EtaMode,
  } from '../../lib/overlap/charts';
  import { fmtHz, REGIME_FILL, REGIME_NAMES, readoutLine } from '../../lib/overlap/format';
  import { stepBand, type EvidencePanel } from '../../lib/overlap/evidence';
  import { overlapCsv } from '../../lib/overlap/csv';
  import { figureBytes } from '../../lib/export/figure';
  import {
    figureFormats, figureNotes, figureOptions, figureSaveError, type FigureFormat,
  } from '../../lib/export/figureSave';
  import { printFigureSvg, type PrintFigureInput } from '../../lib/export/printFigure';
  import { figureStamp, overlapChartFigure, overlapEvidenceFigure } from '../../lib/export/overlapFigure';
  import { get } from 'svelte/store';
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

  // ---- saves: the damping panel's flow (DampingPanel.saveChart) ----
  let saving = $state(false);

  /**
   * Lay out `build(widthMm)` with the Export stage's choices and deliver one
   * file per ticked format as `<stem>_<stamp>.<format>`; `what` names the save
   * in an error. The figure is built before the first await, so a change on
   * screen while a file is written cannot change it.
   */
  async function saveFigureFiles(stem: string, what: string,
    build: (widthMm: number) => PrintFigureInput | null): Promise<void> {
    if (saving || !onsavefile) return;
    const opts = get(figureOptions);
    const formats = figureFormats(opts);
    if (formats.length === 0) {
      notify?.('Pick at least one figure format (PNG or PDF) in the Export stage.', 'info');
      return;
    }
    saving = true;
    const saved: string[] = [];
    const written: FigureFormat[] = [];
    let failing: FigureFormat | null = null;
    try {
      const input = build(opts.widthMm);
      if (!input) { notify?.('Nothing to save in this chart yet.', 'info'); return; }
      const fig = printFigureSvg(input);
      const stampNow = figureStamp(new Date());
      for (const format of formats) {
        failing = format;
        const name = `${stem}_${stampNow}.${format}`;
        const where = await onsavefile(name, await figureBytes(fig, format, opts.bg));
        if (where === null) break;   // the user cancelled the save: skip the rest
        saved.push(where ?? name);
        written.push(format);
      }
      if (saved.length) {
        const notes = figureNotes(fig, written);
        notify?.(`Saved ${saved.join(' and ')}${notes.grown ? `, ${notes.grown}` : ''}`, 'success');
        if (notes.glyphs) notify?.(notes.glyphs, 'info');
      }
    } catch (e) {
      // A PDF failing after its PNG was written still says the PNG was saved.
      notify?.(figureSaveError(what, saved, failing, e), 'error');
    } finally {
      saving = false;
    }
  }

  function saveChart(id: ChartId): void {
    const r = result, inp = inputs, mode = ov.etaMode, focus = ov.focus;
    if (!r || !inp) return;
    void saveFigureFiles(`overlap-${id}`, 'Chart save', (w) => overlapChartFigure(id, r, inp, mode, focus, w));
  }

  function saveEvidence(panel: EvidencePanel): void {
    const e = ov.evidence, k = selBand;
    if (!e || k === null || !readLineData) return;
    const eta = readLineData.eta[k], expected = evExpected, pooled = readLine === 'pooled';
    void saveFigureFiles(`overlap-evidence-${panel}-band${k}`, 'Evidence save',
      (w) => overlapEvidenceFigure(panel, e, eta, expected, w, pooled));
  }

  async function saveCsv(): Promise<void> {
    if (!result || saving || !onsavefile) return;
    saving = true;
    try {
      const name = `overlap-bands_${figureStamp(new Date())}.csv`;
      const where = await onsavefile(name, new TextEncoder().encode(overlapCsv(result)));
      if (where !== null) notify?.(`Saved ${where ?? name}`, 'success');
    } catch (e) {
      notify?.(`CSV save failed: ${e instanceof Error ? e.message : e}`, 'error');
    } finally {
      saving = false;
    }
  }
</script>

{#snippet saveIcon()}
  <svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor"
    stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M8 2v8M4.8 7l3.2 3.2L11.2 7M2.8 13h10.4" />
  </svg>
{/snippet}

<div class="ov-view" data-testid="overlap-view">
  {#if !result || !inputs}
    <div class="ov-empty">
      <p class="es-title">Overlap</p>
      <p class="es-sub" data-testid="overlap-empty">Calc to estimate η, m and the mode spacing band by band</p>
    </div>
  {:else}
    {#if onsavefile}
      <div class="ov-bar">
        <button class="ov-csv" data-testid="overlap-save-csv" title="Save the band table as CSV"
          disabled={saving} onclick={saveCsv}>{@render saveIcon()} band table CSV</button>
      </div>
    {/if}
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
            {#if onsavefile && !c.s.note}
              <button class="ov-save" data-testid="overlap-save-{c.id}" title="Save this chart as a figure"
                aria-label="Save the {TITLES[c.id]} chart as a figure" disabled={saving}
                onclick={() => saveChart(c.id)}>{@render saveIcon()}</button>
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
        onclose={() => overlap.openEvidence(false)}
        onsave={onsavefile ? saveEvidence : undefined} {saving} />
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
  .ov-bar {
    flex: none;
    display: flex;
    justify-content: flex-end;
    padding: 4px 10px 0;
  }
  .ov-csv {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    height: 22px;
    padding: 0 8px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--control-bg);
    color: var(--text);
    font: 500 11px var(--font-body, system-ui, sans-serif);
    cursor: pointer;
    white-space: nowrap;
  }
  .ov-csv:hover:not(:disabled) { border-color: var(--border-strong); background: var(--hover-bg); }
  .ov-csv:disabled { opacity: 0.5; cursor: default; }
  .ov-save {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 20px;
    height: 20px;
    padding: 0;
    border: 1px solid transparent;
    border-radius: 4px;
    background: none;
    color: var(--muted);
    cursor: pointer;
  }
  .ov-save:hover:not(:disabled) { border-color: var(--border); background: var(--hover-bg); color: var(--text); }
  .ov-save:disabled { opacity: 0.4; cursor: default; }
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
