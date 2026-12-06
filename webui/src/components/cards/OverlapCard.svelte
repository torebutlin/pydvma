<script lang="ts">
  /**
   * Overlap-stage context card (`?overlap=1`): the controls of the modal
   * overlap tool. It estimates the modal overlap m, loss factor η, modal
   * density n and mass M, band by band, from the TF lines the TF view shows.
   *
   * One wrapping row: how many lines it will use, each | pooled, the FRF kind,
   * what the TF measures, the band width, the mode-spacing statistics, α and
   * a ⋯ more section (frequency range, band decay), then Calc. Every change
   * is written to the overlap store and schedules a recompute once a first
   * result exists (the controller's live calc); the first calc is the button.
   * "Measured as" belongs to this tool only: it never changes the Fit card's
   * measurement type.
   */
  import type { Actions } from '../../lib/analysis/actions';
  import type { Selection } from '../../lib/stores/selection';
  import type { OverlapStore } from '../../lib/stores/overlap';
  import type { createOverlapController } from '../../lib/overlap/controller';
  import { alphaFor, alphaMin as alphaMinFor, type OverlapSettings } from '../../lib/overlap/payload';
  import { kindNote, pooledRefusal, fmtNum } from '../../lib/overlap/format';
  import { stopEngine } from '../../lib/stores/engine';
  import { NO_LINES_MESSAGE } from '../../lib/overlap/controller';

  let {
    overlap,
    controller,
    actions,
    selection,
  }: {
    overlap: OverlapStore;
    controller: ReturnType<typeof createOverlapController>;
    actions: Actions;
    selection: Selection;
  } = $props();

  const ovState = $derived(overlap);
  const legendEntriesStore = $derived(selection.legendEntries);
  const derivedMap = $derived(actions.derived);

  // How many lines a Calc would use RIGHT NOW, and those left out: re-read
  // whenever the legend or the derived TF results change. A count, not the
  // inputs (`overlapLineSummary` copies no array); no engine call.
  const lineSummary = $derived.by(() => {
    void $legendEntriesStore;
    void $derivedMap;
    return actions.overlapLineSummary();
  });
  const nLines = $derived(lineSummary.count);

  const s = $derived($ovState.settings);
  const result = $derived($ovState.result);
  const resultLines = $derived(result?.lines ?? []);

  /** Write a change and schedule the live recompute. */
  function change(partial: Partial<OverlapSettings>): void {
    overlap.setSettings(partial);
    controller.schedule();
  }

  const pooledWhy = $derived(
    result !== null ? pooledRefusal(resultLines, result.pooledRefused)
      : nLines < 2 ? 'pooled needs two or more lines' : '');
  const kindWarn = $derived(kindNote(resultLines));

  const kindTitle = $derived(
    resultLines.length === 0
      ? 'The FRF kind: driving point or transfer. auto reads it from the data on Calc.'
      : resultLines.map((l) => `${l.label}: ${l.kind === 'point'
          ? 'looks like a point FRF' : 'looks like a transfer FRF'} (Re Y > 0 on ${l.kindFraction.toFixed(2)} of bins)`).join('\n'));
  const typeTitle = $derived(
    resultLines.length === 0
      ? 'What the TF measures. auto takes the type a point FRF’s data suggest, else the Fit card’s measurement type (acc unless changed there).'
      : resultLines.map((l) => `${l.label}: ${l.measurementType || 'auto'} in use`
          + (l.suggestedType ? `, the data suggest ${l.suggestedType}` : '')).join('\n'));

  // The α the fitted modes suggest, from the first line with enough modes.
  const alphaHint = $derived.by(() => {
    const l = resultLines.find((x) => x.alphaFitModes >= 4);
    if (!l) return '';
    const base = `fitted modes suggest ${fmtNum(l.alphaFit)} (${fmtNum(l.alphaFitLo)}–${fmtNum(l.alphaFitHi)}, ${l.alphaFitModes} modes)`;
    return resultLines.length > 1 ? `${base} (${l.label})` : base;
  });
  const alphaMin = $derived(alphaMinFor(s.spacing));

  let moreOpen = $state(false);
  const oneEnd = $derived((s.fMin === null) !== (s.fMax === null));

  function numOrNull(v: string): number | null {
    if (v.trim() === '') return null;
    const x = Number(v);
    return Number.isFinite(x) ? x : null;
  }
</script>

<section class="ctx-card card-controls" aria-label="Overlap stage controls">
  <div class="ctx-name"><span class="cn-t">Overlap</span><span class="cn-s">modal</span></div>
  <div class="ctx-body">
    <div class="ctx-row">
      <div class="grp">
        <span class="grp-lab">lines</span>
        <div class="grp-ctl">
          <span class="note" data-testid="overlap-lines">{nLines} line{nLines === 1 ? '' : 's'}</span>
          {#if nLines === 0}
            <span class="note" data-testid="overlap-nolines">{NO_LINES_MESSAGE}</span>
          {/if}
          {#if lineSummary.leftOut.length > 0}
            <span class="note" data-testid="overlap-leftout"
              title="TF lines shown that the tool cannot take">left out: {lineSummary.leftOut.join('; ')}</span>
          {/if}
        </div>
      </div>
      <div class="grp">
        <span class="grp-lab">estimate</span>
        <div class="grp-ctl">
          <label class="rd"><input type="radio" name="overlap-mode" data-testid="overlap-mode-each"
            checked={s.mode === 'each'} onchange={() => change({ mode: 'each' })} />each</label>
          <label class="rd" title={pooledWhy}><input type="radio" name="overlap-mode"
            data-testid="overlap-mode-pooled" disabled={pooledWhy !== ''}
            checked={s.mode === 'pooled'} onchange={() => change({ mode: 'pooled' })} />pooled</label>
        </div>
      </div>
      <div class="grp">
        <span class="grp-lab">kind</span>
        <div class="grp-ctl">
          <select data-testid="overlap-kind" aria-label="FRF kind" title={kindTitle} value={s.kind}
            onchange={(e) => change({ kind: e.currentTarget.value as OverlapSettings['kind'] })}>
            <option value="auto">auto</option>
            <option value="point">point</option>
            <option value="transfer">transfer</option>
          </select>
          {#if kindWarn !== ''}
            <span class="warn" data-testid="overlap-kind-warn" title={kindWarn}>⚠</span>
          {/if}
        </div>
      </div>
      <div class="grp">
        <span class="grp-lab">measured as</span>
        <div class="grp-ctl">
          <select data-testid="overlap-type" aria-label="Measured as" title={typeTitle} value={s.measuredAs}
            onchange={(e) => change({ measuredAs: e.currentTarget.value as OverlapSettings['measuredAs'] })}>
            <option value="auto">auto</option>
            <option value="acc">acc</option>
            <option value="vel">vel</option>
            <option value="dsp">dsp</option>
          </select>
        </div>
      </div>
      <div class="grp">
        <span class="grp-lab">bands</span>
        <div class="grp-ctl">
          <select data-testid="overlap-bands" aria-label="Bands" value={s.bands}
            onchange={(e) => change({ bands: e.currentTarget.value as OverlapSettings['bands'] })}>
            <option value="octave">octave</option>
            <option value="third-octave">1/3 octave</option>
          </select>
        </div>
      </div>
      <div class="grp">
        <span class="grp-lab">spacing</span>
        <div class="grp-ctl">
          <select data-testid="overlap-spacing" aria-label="Mode spacing" value={s.spacing}
            onchange={(e) => {
              const spacing = e.currentTarget.value as OverlapSettings['spacing'];
              change({ spacing, alpha: alphaFor(spacing, s.alpha) });
            }}>
            <option value="wl">irregular (W&amp;L)</option>
            <option value="random">random</option>
            <option value="even">even</option>
          </select>
        </div>
      </div>
      <div class="grp">
        <span class="grp-lab alpha">α</span>
        <div class="grp-ctl">
          <input type="number" class="num" data-testid="overlap-alpha" aria-label="Mode-shape kurtosis α"
            min={alphaMin} step="0.1" value={s.alpha}
            onchange={(e) => {
              const v = Number(e.currentTarget.value);
              if (Number.isFinite(v) && v >= alphaMin) change({ alpha: v });
              else e.currentTarget.value = String(s.alpha);
            }} />
          {#if alphaHint !== ''}<span class="note" data-testid="overlap-alpha-hint">{alphaHint}</span>{/if}
        </div>
      </div>
      <div class="grp">
        <span class="grp-lab">more</span>
        <div class="grp-ctl">
          <button class="btn" data-testid="overlap-more" aria-expanded={moreOpen}
            onclick={() => (moreOpen = !moreOpen)} title="Frequency range and band decay">⋯ more</button>
        </div>
      </div>
    </div>
    {#if moreOpen}
      <div class="ctx-row">
        <div class="grp">
          <span class="grp-lab">f range (Hz)</span>
          <div class="grp-ctl">
            <input type="number" class="num" data-testid="overlap-fmin" aria-label="Lowest frequency (Hz)"
              min="0" step="any" value={s.fMin ?? ''}
              onchange={(e) => change({ fMin: numOrNull(e.currentTarget.value) })} />
            <span class="note">to</span>
            <input type="number" class="num" data-testid="overlap-fmax" aria-label="Highest frequency (Hz)"
              min="0" step="any" value={s.fMax ?? ''}
              onchange={(e) => change({ fMax: numOrNull(e.currentTarget.value) })} />
            {#if oneEnd}<span class="note">set both ends, or neither</span>{/if}
          </div>
        </div>
        <div class="grp">
          <span class="grp-lab">band decay</span>
          <div class="grp-ctl">
            <label class="rd" title="Also estimate the loss factor from each band’s decay"><input type="checkbox"
              data-testid="overlap-decay" checked={s.bandDecay}
              onchange={(e) => change({ bandDecay: e.currentTarget.checked })} />from decay</label>
          </div>
        </div>
      </div>
    {/if}
    {#if $ovState.error}
      <div class="ctx-err" role="alert" data-testid="overlap-error">{$ovState.error}</div>
    {:else if $ovState.info}
      <div class="ctx-note" role="note" data-testid="overlap-info">{$ovState.info}</div>
    {/if}
  </div>
  <div class="ctx-primary">
    {#if $ovState.busy}
      <span class="note">computing…</span>
      <button class="btn" data-testid="overlap-stop" onclick={() => { void stopEngine(); }}
        title="Terminate the calculation and restart the analysis engine (a few seconds)">Stop</button>
    {:else}
      <button class="btn indigo" data-testid="overlap-calc" disabled={nLines === 0}
        title={nLines === 0 ? NO_LINES_MESSAGE : 'Estimate the visible TF lines'}
        onclick={() => { void controller.calc(); }}>Calc</button>
    {/if}
  </div>
</section>

<style>
  /* The Greek letter must not be upper-cased to a capital Alpha. */
  :global(.ctx-card .grp-lab.alpha) { text-transform: none; }
  .rd { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; white-space: nowrap; }
  .num { width: 70px; }
  .warn { color: var(--warn, #b45309); cursor: help; }
  /* Mirrors ContextCard's .ctx-note (Svelte styles are component-scoped). */
  .ctx-note {
    font-size: 12px;
    color: var(--muted);
    font-style: italic;
  }
</style>
