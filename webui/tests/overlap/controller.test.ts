import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';
import { createOverlapStore } from '../../src/lib/stores/overlap';
import { writable, type Writable } from 'svelte/store';
import { connectOverlapController, createOverlapController } from '../../src/lib/overlap/controller';
import { type OverlapInputs, type OverlapLineInput, type OverlapSettings } from '../../src/lib/overlap/payload';
import type { OverlapEvidence, OverlapResult } from '../../src/lib/overlap/types';
import { EngineStoppedError, ENGINE_STOPPED_MESSAGE } from '../../src/lib/stores/engine';

const line = (label: string): OverlapLineInput => ({
  setId: 1, ch: 1, label, color: '#000', freq: new Float64Array(3), tf: new Float64Array(6),
  coherence: null, unit: null, time: null, fitColumn: null,
});
const inputsOf = (n: number): OverlapInputs => ({
  lines: Array.from({ length: n }, (_, i) => line(`l${i}`)), leftOut: [], fallbackType: 'acc', fitMatrix: null,
});
function result(nBands = 4, nLines = 1, pooled = false): OverlapResult {
  const l = { label: 'x' } as never;
  return {
    fc: new Float64Array(nBands), fLo: new Float64Array(nBands), fHi: new Float64Array(nBands),
    bands: 'third-octave', settings: {}, lines: Array.from({ length: nLines }, () => l),
    pooled: pooled ? l : null, pooledRefused: '', timeRecord: [],
  };
}
const evidence = (m: number) => ({ m }) as unknown as OverlapEvidence;

interface Deferred<T> { promise: Promise<T>; resolve: (v: T) => void; reject: (e: unknown) => void }
function deferred<T>(): Deferred<T> {
  let resolve!: (v: T) => void; let reject!: (e: unknown) => void;
  const promise = new Promise<T>((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}

function setup(nLines = 1) {
  const store = createOverlapStore();
  const order: string[] = [];
  const state = { inputs: inputsOf(nLines) };
  const calcs: { s: OverlapSettings; inputs: OverlapInputs; d: Deferred<OverlapResult> }[] = [];
  const evs: { s: OverlapSettings; inputs: OverlapInputs; band: number; line: number | 'pooled'; d: Deferred<OverlapEvidence> }[] = [];
  const actions = {
    overlapInputs: () => { order.push('inputs'); return state.inputs; },
    calcOverlap: (s: OverlapSettings, inputs: OverlapInputs) => {
      order.push('calc');
      const d = deferred<OverlapResult>(); calcs.push({ s, inputs, d }); return d.promise;
    },
    overlapEvidence: (s: OverlapSettings, inputs: OverlapInputs, band: number, line: number | 'pooled') => {
      const d = deferred<OverlapEvidence>(); evs.push({ s, inputs, band, line, d }); return d.promise;
    },
  };
  const ctl = createOverlapController({ store, actions });
  return { store, ctl, state, calcs, evs, order };
}
const tick = () => Promise.resolve().then(() => Promise.resolve());

beforeEach(() => { vi.useRealTimers(); });
afterEach(() => { vi.useRealTimers(); });

test('no lines: the exact error and no engine call', async () => {
  const { store, ctl, calcs } = setup(0);
  await ctl.calc();
  expect(store.get().error).toBe('show a TF line in the legend or tray');
  expect(calcs.length).toBe(0);
  expect(store.get().busy).toBe(false);
});

test('inputs are read and the call made back to back', async () => {
  const { ctl, calcs, order } = setup(1);
  const p = ctl.calc();
  expect(order).toEqual(['inputs', 'calc']);       // synchronously, no await between
  calcs[0].d.resolve(result());
  await p;
});

test('a result lands with its inputs and the settings it was computed from; busy brackets it', async () => {
  const { store, ctl, calcs } = setup(1);
  store.setSettings({ alpha: 5 });
  const p = ctl.calc();
  expect(store.get().busy).toBe(true);
  calcs[0].d.resolve(result(4));
  await p;
  const s = store.get();
  expect(s.busy).toBe(false);
  expect(s.result!.fc.length).toBe(4);
  expect(s.inputs).toBe(calcs[0].inputs);
  expect(s.resultSettings!.alpha).toBe(5);
});

test('two overlapping calcs resolving out of order: the second wins', async () => {
  const { store, ctl, calcs } = setup(1);
  const p1 = ctl.calc();
  const p2 = ctl.calc();
  calcs[1].d.resolve(result(7));
  await p2;
  expect(store.get().busy).toBe(false);
  calcs[0].d.resolve(result(3));
  await p1;
  expect(store.get().result!.fc.length).toBe(7);
});

test('an older calc still running keeps busy on until the latest lands', async () => {
  const { store, ctl, calcs } = setup(1);
  const p1 = ctl.calc();
  const p2 = ctl.calc();
  calcs[0].d.resolve(result(3));
  await p1;
  expect(store.get().busy).toBe(true);
  expect(store.get().result).toBeNull();
  calcs[1].d.resolve(result(5));
  await p2;
  expect(store.get().busy).toBe(false);
});

test('a rejected calc leaves the earlier result and sets error', async () => {
  const { store, ctl, calcs } = setup(1);
  const p1 = ctl.calc(); calcs[0].d.resolve(result(4)); await p1;
  const p2 = ctl.calc(); calcs[1].d.reject(new Error('needs a uniform frequency axis')); await p2;
  expect(store.get().result!.fc.length).toBe(4);
  expect(store.get().error).toBe('needs a uniform frequency axis');
  expect(store.get().busy).toBe(false);
});

test('a stop sets info, not error', async () => {
  const { store, ctl, calcs } = setup(1);
  const p = ctl.calc();
  calcs[0].d.reject(new EngineStoppedError());
  await p;
  expect(store.get().info).toBe(ENGINE_STOPPED_MESSAGE);
  expect(store.get().error).toBe('');
  expect(store.get().busy).toBe(false);
});

test('pooled is sent only for pooled mode with two or more lines', async () => {
  const one = setup(1);
  one.store.setSettings({ mode: 'pooled' });
  const p1 = one.ctl.calc();
  expect(one.calcs[0].s.mode).toBe('each');
  one.calcs[0].d.resolve(result()); await p1;
  expect(one.store.get().resultSettings!.mode).toBe('pooled');   // what the user asked for

  const two = setup(2);
  two.store.setSettings({ mode: 'pooled' });
  const p2 = two.ctl.calc();
  expect(two.calcs[0].s.mode).toBe('pooled');
  two.calcs[0].d.resolve(result()); await p2;

  const each = setup(2);
  const p3 = each.ctl.calc();
  expect(each.calcs[0].s.mode).toBe('each');
  each.calcs[0].d.resolve(result()); await p3;
});

test('a selection that still exists survives a new result; one that does not is cleared', async () => {
  const { store, ctl, calcs } = setup(1);
  const p1 = ctl.calc(); calcs[0].d.resolve(result(5)); await p1;
  store.select({ band: 3, line: 0 });
  const p2 = ctl.calc(); calcs[1].d.resolve(result(5)); await p2;
  expect(store.get().selected).toEqual({ band: 3, line: 0 });
  const p3 = ctl.calc(); calcs[2].d.resolve(result(3)); await p3;
  expect(store.get().selected).toBeNull();
});

test('success reloads the evidence when it is open and a band is selected', async () => {
  const { store, ctl, calcs, evs } = setup(1);
  const p1 = ctl.calc(); calcs[0].d.resolve(result(5)); await p1;
  store.select({ band: 2, line: 0 });
  store.openEvidence(true);
  const p2 = ctl.calc(); calcs[1].d.resolve(result(5)); await p2;
  expect(evs.length).toBe(1);
  expect(evs[0].band).toBe(2);
});

test('schedule does nothing before the first result, then recomputes after 300 ms', async () => {
  vi.useFakeTimers();
  const { ctl, calcs, store } = setup(1);
  ctl.schedule();
  vi.advanceTimersByTime(1000);
  expect(calcs.length).toBe(0);
  const p = ctl.calc(); calcs[0].d.resolve(result()); await p;
  ctl.schedule(); ctl.schedule();
  vi.advanceTimersByTime(299);
  expect(calcs.length).toBe(1);
  vi.advanceTimersByTime(2);
  expect(calcs.length).toBe(2);
  expect(store.get().busy).toBe(true);
});

test('inputsChanged while inactive, then setActive(true): one calc', async () => {
  vi.useFakeTimers();
  const { ctl, calcs } = setup(1);
  ctl.setActive(true);
  const p = ctl.calc(); calcs[0].d.resolve(result()); await p;
  ctl.setActive(false);
  ctl.inputsChanged(); ctl.inputsChanged();
  vi.advanceTimersByTime(1000);
  expect(calcs.length).toBe(1);
  ctl.setActive(true);
  expect(calcs.length).toBe(2);
  calcs[1].d.resolve(result());
  await tick();
  ctl.setActive(false); ctl.setActive(true);
  expect(calcs.length).toBe(2);                    // no longer stale
});

test('setActive(true) with no result does not calc; inputsChanged while active schedules', async () => {
  vi.useFakeTimers();
  const { ctl, calcs } = setup(1);
  ctl.inputsChanged();
  ctl.setActive(true);
  expect(calcs.length).toBe(0);
  const p = ctl.calc(); calcs[0].d.resolve(result()); await p;
  ctl.inputsChanged();
  vi.advanceTimersByTime(301);
  expect(calcs.length).toBe(2);
});

test('loadEvidence uses the stored inputs and result settings, and only the latest lands', async () => {
  const { store, ctl, calcs, evs, state } = setup(2);
  store.setSettings({ mode: 'pooled', alpha: 4 });
  const p = ctl.calc(); calcs[0].d.resolve(result(5, 2, true)); await p;
  store.setSettings({ alpha: 8 });                 // changed after the result
  state.inputs = inputsOf(1);                      // and the live inputs moved on
  store.select({ band: 1, line: 'pooled' });
  const e1 = ctl.loadEvidence();
  store.select({ band: 2, line: 0 });
  const e2 = ctl.loadEvidence();
  expect(evs[0].inputs).toBe(calcs[0].inputs);
  expect(evs[0].s.alpha).toBe(4);
  expect(evs[0].s.mode).toBe('pooled');
  expect(store.get().evidenceBusy).toBe(true);
  evs[1].d.resolve(evidence(2)); await e2;
  evs[0].d.resolve(evidence(1)); await e1;
  expect(store.get().evidence!.m).toBe(2);
  expect(store.get().evidenceBusy).toBe(false);
});

test('an evidence load that lands after the selection moved on is dropped, and busy clears', async () => {
  // Show band 1, close the view before it lands, click band 3: band 1's load
  // must not land under band 3 (the view would open it with no reload).
  const { store, ctl, calcs, evs } = setup(1);
  const p = ctl.calc(); calcs[0].d.resolve(result(5)); await p;
  store.select({ band: 1, line: 0 });
  store.openEvidence(true);
  const e1 = ctl.loadEvidence();
  store.openEvidence(false);
  store.select({ band: 3, line: 0 });
  evs[0].d.resolve(evidence(1)); await e1;
  expect(store.get().evidence).toBeNull();
  expect(store.get().evidenceBusy).toBe(false);

  // A failure of a load that no longer matches is dropped too: no error under band 3.
  const e2 = ctl.loadEvidence();
  store.select({ band: 2, line: 0 });
  evs[1].d.reject(new Error('band 3 failed')); await e2;
  expect(store.get().evidenceError).toBe('');
  expect(store.get().evidenceBusy).toBe(false);
});

test('an evidence load that lands after a new result is dropped, though the selection stayed', async () => {
  // The view is closed and an older load is in flight when a recompute lands
  // (same inputs object, changed settings): that load is the old result's.
  const { store, ctl, calcs, evs } = setup(1);
  const p1 = ctl.calc(); calcs[0].d.resolve(result(5)); await p1;
  store.select({ band: 1, line: 0 });
  const e1 = ctl.loadEvidence();
  store.setSettings({ alpha: 5 });
  const p2 = ctl.calc(); calcs[1].d.resolve(result(5)); await p2;
  expect(store.get().selected).toEqual({ band: 1, line: 0 });
  evs[0].d.resolve(evidence(1)); await e1;
  expect(store.get().evidence).toBeNull();
  expect(store.get().evidenceBusy).toBe(false);
});

test('loadEvidence failure sets evidenceError; no selection clears the evidence', async () => {
  const { store, ctl, calcs, evs } = setup(1);
  const p = ctl.calc(); calcs[0].d.resolve(result(5)); await p;
  store.select({ band: 1, line: 0 });
  const e = ctl.loadEvidence();
  evs[0].d.reject(new Error('no evidence'));
  await e;
  expect(store.get().evidenceError).toBe('no evidence');
  store.select(null);
  await ctl.loadEvidence();
  expect(store.get().evidence).toBeNull();
  expect(evs.length).toBe(1);
});

test('dispose drops a pending recompute and ignores a late result', async () => {
  vi.useFakeTimers();
  const { store, ctl, calcs } = setup(1);
  const p1 = ctl.calc(); calcs[0].d.resolve(result()); await p1;
  ctl.schedule();
  ctl.dispose();
  vi.advanceTimersByTime(1000);
  expect(calcs.length).toBe(1);
  const p2 = ctl.calc();
  ctl.dispose();
  calcs[1].d.resolve(result(9));
  await p2;
  expect(store.get().result!.fc.length).toBe(4);
});

test('no lines after a calc started: the older in-flight result cannot land and busy clears', async () => {
  const { store, ctl, state, calcs } = setup(1);
  const p1 = ctl.calc();
  expect(store.get().busy).toBe(true);
  state.inputs = inputsOf(0);
  await ctl.calc();
  expect(store.get().busy).toBe(false);
  calcs[0].d.resolve(result(4));
  await p1;
  expect(store.get().result).toBeNull();
});

test('a calc start clears the error and the info', async () => {
  const { store, ctl, calcs } = setup(1);
  store.setError('old');
  const p = ctl.calc();
  expect(store.get().error).toBe('');
  calcs[0].d.reject(new EngineStoppedError()); await p;
  expect(store.get().info).toBe(ENGINE_STOPPED_MESSAGE);
  const p2 = ctl.calc();
  expect(store.get().info).toBe('');
  calcs[1].d.resolve(result()); await p2;
});

describe('connectOverlapController', () => {
  function wired() {
    const h = setup(1);
    const src = {
      legendEntries: writable<unknown>([]), derived: writable<unknown>({}),
      modal: writable<unknown>({ modes: [] }), activeStage: writable('tf'),
    };
    const off = connectOverlapController(h.ctl, src);
    return { ...h, src, off };
  }
  async function firstResult(h: ReturnType<typeof wired>) {
    h.src.activeStage.set('overlap');
    const p = h.ctl.calc(); h.calcs[0].d.resolve(result()); await p;
    h.src.activeStage.set('tf');
  }

  test('subscribing is not a change: opening the stage after a result does not recompute', async () => {
    const h = wired();
    await firstResult(h);
    h.src.activeStage.set('overlap');
    expect(h.calcs.length).toBe(1);
  });

  for (const key of ['legendEntries', 'derived', 'modal'] as const) {
    test(`a ${key} change while the stage is closed recomputes once on opening`, async () => {
      const h = wired();
      await firstResult(h);
      (h.src[key] as Writable<unknown>).set({ changed: key });
      expect(h.calcs.length).toBe(1);
      h.src.activeStage.set('overlap');
      expect(h.calcs.length).toBe(2);
    });
  }

  test('the returned function unsubscribes', async () => {
    const h = wired();
    await firstResult(h);
    h.off();
    h.src.modal.set({ modes: [1] });
    h.src.activeStage.set('overlap');
    expect(h.calcs.length).toBe(1);
  });
});
