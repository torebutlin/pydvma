<script lang="ts">
  /**
   * The band evidence view of the overlap stage (`?overlap=1`), below the
   * charts: three small plots of what lies behind one band's estimate, for
   * the line the readout reads.
   *
   * 1. Correlation (`overlap-evidence-correlation`): the measured
   *    autocorrelation of |Y| against frequency lag (points), the fitted
   *    Lorentzian (line) and the half-width (dashed vertical line).
   * 2. Calibration curve (`overlap-evidence-curve`): the statistic r against
   *    the modal overlap m (log), the 16–84 % band and median of the used
   *    spacing, the other two spacings faint and labelled, r as a horizontal
   *    line and the reading m (with its interval shaded) as a vertical one.
   * 3. Peaks (`overlap-evidence-peaks`): |Y| in dB over the band, the counted
   *    peaks ticked and the fitted modes marked +.
   *
   * A band that is 'empty' or 'noise' has no panels: its reason is shown
   * instead (`overlap-evidence-reason`). ‹ › move to the neighbouring band
   * and × closes the view; all three are always there.
   */
  import EvidencePlot from './EvidencePlot.svelte';
  import type { OverlapEvidence } from '../../lib/overlap/types';
  import {
    correlationCaption, curveCaption, curveKey, evidenceShown, finiteExtent, padExtent, peaksCaption,
  } from '../../lib/overlap/evidence';

  let {
    evidence, busy, error, title, eta, expected, pooled = false, atFirst = false, atLast = false,
    onprev, onnext, onclose,
  }: {
    evidence: OverlapEvidence | null;
    busy: boolean;
    error: string;
    /** The band and line being shown, e.g. '1.0 kHz · line 0'. */
    title: string;
    /** The read line's η for the band. */
    eta: number;
    /** n·B for the band on the read line. */
    expected: number;
    /** The read line is the pooled estimate. */
    pooled?: boolean;
    atFirst?: boolean;
    atLast?: boolean;
    onprev: () => void;
    onnext: () => void;
    onclose: () => void;
  } = $props();

  const INK = 'var(--indigo, #4f46e5)';

  /** A polyline path through the finite points of (x, y), broken at gaps. */
  function pathOf(x: ArrayLike<number>, y: ArrayLike<number>, sx: (v: number) => number,
    sy: (v: number) => number): string {
    let d = '', pen = false;
    const n = Math.min(x.length, y.length);
    for (let i = 0; i < n; i++) {
      const px = sx(x[i]), py = sy(y[i]);
      if (Number.isFinite(px) && Number.isFinite(py)) { d += `${pen ? 'L' : 'M'}${px},${py}`; pen = true; } else pen = false;
    }
    return d;
  }
  /** The closed outline between curves `lo` and `hi` over `x`. */
  function bandOf(x: ArrayLike<number>, lo: ArrayLike<number>, hi: ArrayLike<number>, sx: (v: number) => number,
    sy: (v: number) => number): string {
    const top: string[] = [], bottom: string[] = [];
    const n = Math.min(x.length, lo.length, hi.length);
    for (let i = 0; i < n; i++) {
      if (!(Number.isFinite(lo[i]) && Number.isFinite(hi[i]) && x[i] > 0)) continue;
      top.push(`${sx(x[i])},${sy(hi[i])}`);
      bottom.push(`${sx(x[i])},${sy(lo[i])}`);
    }
    return top.length < 2 ? '' : `M${top.join('L')}L${bottom.reverse().join('L')}Z`;
  }
  /** `y` at the sample of `x` nearest `v`. */
  function nearestY(x: ArrayLike<number>, y: ArrayLike<number>, v: number): number {
    let best = NaN, bd = Infinity;
    for (let i = 0; i < x.length; i++) {
      const d = Math.abs(x[i] - v);
      if (d < bd) { bd = d; best = y[i]; }
    }
    return best;
  }

  const ev = $derived(evidence);
  const shown = $derived(ev !== null && evidenceShown(ev));

  const corrX = $derived.by((): [number, number] => {
    const e = ev ? finiteExtent(ev.lagsHz) : null;
    return e ? padExtent(e, 0.03) : [0, 1];
  });
  const corrY = $derived.by((): [number, number] => {
    const e = ev ? finiteExtent(ev.rho, ev.rhoFit, [0, 1]) : null;
    return e ? padExtent(e) : [-0.1, 1.1];
  });
  const mDom = $derived.by((): [number, number] => {
    const g = ev ? ev.curve.mGrid : new Float64Array(0);
    const pos = Array.from(g).filter((v) => v > 0 && Number.isFinite(v));
    return pos.length >= 2 ? [Math.min(...pos), Math.max(...pos)] : [0.1, 10];
  });
  const rDom = $derived.by((): [number, number] => {
    if (!ev) return [0, 1];
    const e = finiteExtent(ev.curve.med, ev.curve.lo, ev.curve.hi, [ev.stat]);
    return e ? padExtent(e) : [0, 1];
  });
  const fDom = $derived.by((): [number, number] => {
    const e = ev ? finiteExtent(ev.f) : null;
    return e && e[1] > e[0] ? e : [0, 1];
  });
  const dbDom = $derived.by((): [number, number] => {
    const e = ev ? finiteExtent(ev.magDb) : null;
    return e ? padExtent(e, 0.1) : [-1, 1];
  });
</script>

<div class="ev" data-testid="overlap-evidence">
  <header class="ev-head">
    <button class="ev-btn" data-testid="overlap-evidence-prev" aria-label="Previous band" title="Previous band"
      disabled={atFirst} onclick={onprev}>‹</button>
    <span class="ev-title" data-testid="overlap-evidence-title">Evidence: {title}</span>
    <button class="ev-btn" data-testid="overlap-evidence-next" aria-label="Next band" title="Next band"
      disabled={atLast} onclick={onnext}>›</button>
    <span class="ev-state">
      {#if busy}<span data-testid="overlap-evidence-busy">loading…</span>{/if}
    </span>
    <button class="ev-btn" data-testid="overlap-evidence-close" aria-label="Close evidence" title="Close"
      onclick={onclose}>×</button>
  </header>

  {#if error}
    <p class="ev-msg err" data-testid="overlap-evidence-error">{error}</p>
  {:else if !ev}
    <p class="ev-msg">{busy ? 'loading…' : ''}</p>
  {:else if !shown}
    <p class="ev-msg" data-testid="overlap-evidence-reason">{ev.reason || 'nothing to show for this band'}</p>
  {:else}
    <div class="ev-panels">
      <section class="ev-panel" data-testid="overlap-evidence-correlation" aria-label="Correlation">
        <div class="ev-plotbox">
          <EvidencePlot xDomain={corrX} yDomain={corrY} xLabel="lag (Hz)" yLabel="correlation"
            label="Correlation of |Y| against lag">
            {#snippet children({ sx, sy, ph })}
              <path d={pathOf(ev.lagsHz, ev.rhoFit, sx, sy)} fill="none" stroke={INK} stroke-width="1.5" />
              {#each Array.from(ev.lagsHz) as lag, i (i)}
                {#if Number.isFinite(sx(lag)) && Number.isFinite(sy(ev.rho[i]))}
                  <circle cx={sx(lag)} cy={sy(ev.rho[i])} r="2.2" fill="var(--text, #1d2027)" />
                {/if}
              {/each}
              {#if Number.isFinite(ev.wHz)}
                <line x1={sx(ev.wHz)} x2={sx(ev.wHz)} y1="0" y2={ph} stroke="var(--muted, #66708a)"
                  stroke-width="1" stroke-dasharray="4 3" />
              {/if}
            {/snippet}
          </EvidencePlot>
        </div>
        <p class="ev-cap">{correlationCaption(ev, eta)}</p>
      </section>

      <section class="ev-panel" data-testid="overlap-evidence-curve" aria-label="Calibration curve">
        <div class="ev-plotbox">
          <EvidencePlot xDomain={mDom} yDomain={rDom} xLog xLabel="modal overlap m" yLabel="statistic r"
            label="Calibration curve of r against m">
            {#snippet children({ sx, sy, pw, ph })}
              {@const key = curveKey(Object.keys(ev.curve.others))}
              {#each key.filter((k) => !k.used) as k (k.name)}
                <path d={pathOf(ev.curve.mGrid, ev.curve.others[k.name], sx, sy)} fill="none"
                  stroke="var(--muted, #66708a)" stroke-width="1.2" stroke-dasharray={k.dash} opacity="0.3" />
              {/each}
              <!-- The key: one row per spacing, stacked top right; the first is the median's. -->
              {#each key as k, i (k.name)}
                <line x1={pw - 92} x2={pw - 76} y1={9 + 11 * i} y2={9 + 11 * i} stroke={k.used ? INK : 'var(--muted, #66708a)'}
                  stroke-width="1.5" stroke-dasharray={k.dash} opacity={k.used ? 1 : 0.6} />
                <text class="olab" x={pw - 72} y={12 + 11 * i}>{k.name}{k.used ? ' (used)' : ''}</text>
              {/each}
              {#if Number.isFinite(ev.m) && Number.isFinite(ev.mLo)}
                {@const x0 = ev.mLo > 0 ? sx(ev.mLo) : 0}
                {@const x1 = Number.isFinite(ev.mHi) ? sx(ev.mHi) : pw}
                <rect x={Math.min(x0, x1)} y="0" width={Math.abs(x1 - x0)} height={ph} fill={INK} opacity="0.1" />
              {/if}
              <path d={bandOf(ev.curve.mGrid, ev.curve.lo, ev.curve.hi, sx, sy)} fill={INK} opacity="0.18"
                stroke="none" />
              <path d={pathOf(ev.curve.mGrid, ev.curve.med, sx, sy)} fill="none" stroke={INK} stroke-width="1.5" />
              {#if Number.isFinite(sy(ev.stat))}
                <line x1="0" x2={pw} y1={sy(ev.stat)} y2={sy(ev.stat)} stroke="var(--muted, #66708a)"
                  stroke-width="1" stroke-dasharray="4 3" />
              {/if}
              {#if Number.isFinite(ev.m) && ev.m > 0}
                <line x1={sx(ev.m)} x2={sx(ev.m)} y1="0" y2={ph} stroke="var(--text, #1d2027)" stroke-width="1.2" />
              {/if}
            {/snippet}
          </EvidencePlot>
        </div>
        <p class="ev-cap">{curveCaption(ev)}</p>
      </section>

      <section class="ev-panel" data-testid="overlap-evidence-peaks" aria-label="Peaks">
        <div class="ev-plotbox">
          <EvidencePlot xDomain={fDom} yDomain={dbDom} xLabel="frequency (Hz)" yLabel="|Y| (dB)"
            label="Mobility magnitude with its counted peaks">
            {#snippet children({ sx, sy })}
              <path d={pathOf(ev.f, ev.magDb, sx, sy)} fill="none" stroke={INK} stroke-width="1.2" />
              {#each ev.peaks as idx (idx)}
                {#if Number.isFinite(sx(ev.f[idx])) && Number.isFinite(sy(ev.magDb[idx]))}
                  <path d="M{sx(ev.f[idx])},{sy(ev.magDb[idx]) - 3}v-7" stroke="var(--text, #1d2027)"
                    stroke-width="1.3" fill="none" />
                {/if}
              {/each}
              {#each Array.from(ev.fitFn) as fn, i (i)}
                {@const y = sy(nearestY(ev.f, ev.magDb, fn))}
                {#if Number.isFinite(sx(fn)) && Number.isFinite(y)}
                  <path d="M{-3.5},0H3.5M0,{-3.5}V3.5" transform="translate({sx(fn)} {y})" fill="none"
                    stroke="var(--text, #1d2027)" stroke-width="1.3" />
                {/if}
              {/each}
            {/snippet}
          </EvidencePlot>
        </div>
        <p class="ev-cap">{peaksCaption(ev, expected, pooled)}</p>
      </section>
    </div>
  {/if}
</div>

<style>
  .ev {
    flex: none;
    max-height: 46%;
    overflow-y: auto;
    border-top: 1px solid var(--border);
    padding: 4px 8px 6px;
    font: 12px var(--font-body, system-ui, sans-serif);
    color: var(--text);
  }
  .ev-head { display: flex; align-items: center; gap: 8px; min-height: 24px; }
  .ev-title { font-weight: 600; font-size: 11.5px; }
  .ev-state { flex: 1; color: var(--muted); font-size: 11px; }
  .ev-btn {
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
  .ev-btn:hover:not(:disabled) { background: var(--hover-bg); }
  .ev-btn:disabled { opacity: 0.4; cursor: default; }
  .ev-msg { margin: 6px 4px; color: var(--muted); }
  .ev-msg.err { color: var(--danger, #b3261e); }
  .ev-panels { display: flex; flex-wrap: wrap; gap: 8px; }
  .ev-panel { flex: 1 1 200px; min-width: 200px; display: flex; flex-direction: column; }
  .ev-plotbox { height: 150px; }
  .ev-cap { margin: 2px 4px 0; font-size: 11px; color: var(--muted); }
  .olab { font: 10px var(--font-body, system-ui, sans-serif); fill: var(--muted, #66708a); }
</style>
