/**
 * The overlap tool's actions: which TF lines it gathers (the visible ones,
 * as the TF view shows them), what it leaves out, and how it calls the
 * engine. The engine is a fake; the payload it records is what Python gets.
 */
import { get, writable } from 'svelte/store';
import { expect, test, vi } from 'vitest';
import { createActions } from '../../src/lib/analysis/actions';
import { createSelection } from '../../src/lib/stores/selection';
import { createAnalysisSettings } from '../../src/lib/stores/analysisSettings';
import { createModalStore } from '../../src/lib/stores/modal';
import type { EngineStore } from '../../src/lib/stores/engine';
import type { DvmaDataset, DvmaItem } from '../../src/lib/model/dataset';
import { DEFAULT_OVERLAP_SETTINGS } from '../../src/lib/overlap/payload';

const f64 = (a: number[]) => Float64Array.from(a);
const real = (shape: number[], data: number[]) => ({ shape, data: f64(data), complex: false });
const cplx = (shape: number[], interleaved: number[]) => ({ shape, data: f64(interleaved), complex: true });

/** Set A: 3 channels (rows [1,2,3],[4,5,6],[7,8,9]); set B: 2 channels. */
function dataset(): DvmaDataset {
  const item = (name: string, nCh: number): DvmaItem => ({
    kind: 'TimeData',
    arrays: {
      time_axis: { shape: [3], isComplex: false, data: f64([0, 0.5, 1]) },
      time_data: {
        shape: [3, nCh], isComplex: false,
        data: Float64Array.from({ length: 3 * nCh }, (_, i) => i + 1),
      },
    },
    meta: { test_name: name, timestring: name },
    settings: { fs: 2 },
  });
  return { formatVersion: 1, pydvmaVersion: '2.10.0', items: [item('set_0', 3), item('set_1', 2)] };
}

/** calc_tf: one column per output channel, column k = (k + 1 + row) + 0.5(k + 1)i. */
function tfResult(nCh: number) {
  const nOut = nCh - 1;
  const tf: number[] = [];
  const coh: number[] = [];
  for (let r = 0; r < 3; r++) {
    for (let k = 0; k < nOut; k++) { tf.push(k + 1 + r, 0.5 * (k + 1)); coh.push(0.9); }
  }
  return { freq_axis: real([3], [0, 1, 2]), tf_data: cplx([3, nOut], tf), coherence: real([3, nOut], coh) };
}

/** One BLA excitation over three excited bins that are NOT evenly spaced. */
function blaResult() {
  return {
    freq_axis: real([3], [100, 110, 130]),
    tf_data: cplx([3, 1], [1, 0, 2, 0, 3, 0]),
    coherence: null,
    bla_sigma_nl: real([3, 1], [0.1, 0.2, 0.3]),
    bla_sigma_n: real([3, 1], [0.01, 0.02, 0.03]),
    bla: {
      multisine: { n_samples: 480, k1: 10, k2: 13, p_periods: 2, t_periods: 1, seed: 7, amp_rms: 0.05, n_exc: 1, M: 2 },
      x_mode: 'measured', x_channels: [0], resp_channels: [2], fs: 48000,
      excited_bins: [10, 11, 13], q: 0,
    },
  };
}

interface Recorded { op: string; payload: Record<string, unknown> }

function harness() {
  const calls: Recorded[] = [];
  const log: string[] = [];
  const engine = {
    status: writable('ready'),
    // A boot that settles a tick later, so an action that forgot to await it
    // would enqueue first.
    boot: () => new Promise<void>((res) => setTimeout(() => { log.push('boot'); res(); }, 0)),
    whenReady: async () => {},
    enqueue: (op: string, payload: Record<string, unknown> = {}) => {
      calls.push({ op, payload });
      log.push(op);
      if (op === 'calc_tf') return Promise.resolve(tfResult(payload.n_channels as number));
      if (op === 'calc_overlap') {
        return Promise.resolve({
          fc: real([1], [1000]), f_lo: real([1], [891]), f_hi: real([1], [1122]),
          bands: 'third-octave', settings: { alpha: 3 },
          lines: [{ label: 'x', kind: 'point', eta: real([1], [0.02]) }],
          pooled: null, pooled_refused: '', time_record: [true],
        });
      }
      if (op === 'calc_overlap_evidence') {
        return Promise.resolve({ m: 1.5, lower_bound: true, regime: 'statistical', rho: real([2], [1, 0.5]) });
      }
      return Promise.resolve({});
    },
    client: {} as unknown,
  } as unknown as EngineStore;
  const sel = createSelection();
  const settings = createAnalysisSettings(sel);
  const modal = createModalStore();
  const actions = createActions(engine, sel, settings, modal);
  return { actions, sel, settings, modal, calls, log };
}

async function loaded() {
  const h = harness();
  h.actions.loadDataset(dataset());
  await h.actions.calcTf('all');
  // calcTf's own (unawaited) boot settles a tick later: let it, so it does
  // not land in a test's log.
  await new Promise((res) => setTimeout(res, 0));
  const [A, B] = h.actions.workingSets().map((w) => w.setId);
  return { ...h, A, B };
}

const pairs = (lines: { setId: number; ch: number }[]) => lines.map((l) => [l.setId, l.ch]);

test('overlapInputs gathers the visible TF lines in tray order, labelled as the TF view labels them', async () => {
  const { actions, sel, A, B } = await loaded();
  const inputs = actions.overlapInputs();
  expect(pairs(inputs.lines)).toEqual([[A, 1], [A, 2], [B, 1]]);
  expect(inputs.lines.map((l) => l.label)).toEqual(['set_0 · ch_1/ch_0', 'set_0 · ch_2/ch_0', 'set_1 · ch_1/ch_0']);
  const colorOf = (id: number, ch: number) =>
    get(sel.legendEntries).find((e) => e.setId === id && e.ch === ch)!.color;
  expect(inputs.lines.map((l) => l.color)).toEqual([colorOf(A, 1), colorOf(A, 2), colorOf(B, 1)]);
  expect(inputs.leftOut).toEqual([]);
  expect(inputs.fallbackType).toBe('acc');
  expect(inputs.fitMatrix).toBeNull();
  expect(inputs.lines[0].freq).toEqual(f64([0, 1, 2]));
  expect(inputs.lines[0].coherence).toEqual(f64([0.9, 0.9, 0.9]));
  expect(inputs.lines.every((l) => l.unit === null && l.fitColumn === null)).toBe(true);
});

test('a hidden line is not sent; a faded one is', async () => {
  const { actions, sel, A, B } = await loaded();
  sel.cycleLine(A, 2);                 // on → fade
  sel.cycleLine(A, 2);                 // fade → off
  sel.cycleLine(B, 1);                 // on → fade
  expect(pairs(actions.overlapInputs().lines)).toEqual([[A, 1], [B, 1]]);
});

test('a visible BLA set lands in leftOut, named as its legend line', async () => {
  const { actions, A, B } = await loaded();
  actions.addBlaSets([blaResult()], { names: ['BLA q1'], channelLabels: ['ch_2'], timestring: 't' });
  const inputs = actions.overlapInputs();
  expect(pairs(inputs.lines)).toEqual([[A, 1], [A, 2], [B, 1]]);
  expect(inputs.leftOut).toEqual(['BLA q1 · ch_2 (needs a uniform frequency axis)']);
});

test('overlapLineSummary counts what overlapInputs would send, and copies no array', async () => {
  const { actions, sel, A, B } = await loaded();
  const agree = () => {
    const inputs = actions.overlapInputs();
    expect(actions.overlapLineSummary()).toEqual({ count: inputs.lines.length, leftOut: inputs.leftOut });
  };
  agree();
  expect(actions.overlapLineSummary().count).toBe(3);
  sel.cycleLine(A, 2); sel.cycleLine(A, 2);          // A ch 2: on → fade → off
  agree();
  actions.addBlaSets([blaResult()], { names: ['BLA q1'], channelLabels: ['ch_2'], timestring: 't' });
  agree();
  expect(actions.overlapLineSummary()).toEqual({ count: 2, leftOut: ['BLA q1 · ch_2 (needs a uniform frequency axis)'] });
  sel.cycleLine(B, 1); sel.cycleLine(B, 1);
  agree();

  const from = vi.spyOn(Float64Array, 'from');
  try {
    actions.overlapLineSummary();
    expect(from).not.toHaveBeenCalled();
    actions.overlapInputs();
    expect(from).toHaveBeenCalled();                  // the spy sees the copies overlapInputs makes
  } finally {
    from.mockRestore();
  }
});

test("a calibrated line's tf is the raw column times its TF factor, with its unit", async () => {
  const { actions, A } = await loaded();
  actions.setCalFactors(A, [4, 10, 1], ['N', 'm/s²', 'V']);
  let [a1, a2] = actions.overlapInputs().lines;
  // ch 1: (1 + r) + 0.5i, factor 10 / 4.
  expect(a1.tf).toEqual(f64([2.5, 1.25, 5, 1.25, 7.5, 1.25]));
  expect(a1.unit).toBe('(m/s²)/N');
  // ch 2: (2 + r) + 1i, factor 1 / 4; its 'V' is the uncalibrated placeholder.
  expect(a2.tf).toEqual(f64([0.5, 0.25, 0.75, 0.25, 1, 0.25]));
  expect(a2.unit).toBeNull();

  // A TF calibration replaces the channel ratio, factor and unit alike.
  actions.setTfCalibration(A, [null, { factor: 7, num: 'm/s', den: 'N' }, null]);
  [a1] = actions.overlapInputs().lines;
  expect(a1.tf).toEqual(f64([7, 3.5, 14, 3.5, 21, 3.5]));
  expect(a1.unit).toBe('(m/s)/N');
});

test("the time record goes with a one-frame TF only, the response in the TF's units", async () => {
  const { actions, settings, A, B } = await loaded();
  actions.setCalFactors(A, [4, 10, 1], ['N', 'm/s²', 'V']);
  settings.patch(A, 'tf', { averaging: 'none' });          // B keeps 'within' 10 frames
  const [a1, a2, b1] = actions.overlapInputs().lines;
  expect(a1.time).toEqual({ fs: 2, force: f64([1, 4, 7]), response: f64([5, 12.5, 20]) });
  expect(a2.time).toEqual({ fs: 2, force: f64([1, 4, 7]), response: f64([0.75, 1.5, 2.25]) });
  expect(b1.time).toBeNull();

  settings.patch(B, 'tf', { averaging: 'within', nFrames: 1 });
  expect(actions.overlapInputs().lines[2].time).toEqual({ fs: 2, force: f64([1, 3, 5]), response: f64([2, 4, 6]) });
});

test('a fitted line carries its column of the model, and the fit goes with it', async () => {
  const { actions, modal, calls, B } = await loaded();
  const M = real([1, 6], [80, 0.02, 1, 0, 0, 0]);
  modal.seedFromMatrix(M, [{ setId: B, chIn: 0, nChannels: 2, nCols: 1, chans: null }], 'vel');
  const inputs = actions.overlapInputs();
  expect(inputs.lines.map((l) => l.fitColumn)).toEqual([null, null, 0]);
  expect(inputs.fallbackType).toBe('vel');
  expect(inputs.fitMatrix).toEqual(M);

  await actions.calcOverlap(DEFAULT_OVERLAP_SETTINGS, inputs);
  const p = calls.find((c) => c.op === 'calc_overlap')!.payload;
  expect(p.fallback_type).toBe('vel');
  expect((p.fit as { M: { shape: number[]; data: unknown } }).M.shape).toEqual([1, 6]);
  expect((p.fit as { M: { data: unknown } }).M.data).toBeInstanceOf(Float64Array);
  const lines = p.lines as Record<string, unknown>[];
  expect(lines.map((l) => l.fit_column)).toEqual([undefined, undefined, 0]);
});

test('calcOverlap boots the engine before it enqueues calc_overlap, and decodes the result', async () => {
  const { actions, calls, log } = await loaded();
  const inputs = actions.overlapInputs();
  log.length = 0;
  const res = await actions.calcOverlap({ ...DEFAULT_OVERLAP_SETTINGS, mode: 'pooled' }, inputs);
  expect(log).toEqual(['boot', 'calc_overlap']);
  const p = calls.at(-1)!.payload;
  expect(p.pooled).toBe(true);
  expect((p.lines as unknown[]).length).toBe(3);
  expect(Array.from(res.fc)).toEqual([1000]);
  expect(res.lines[0].kind).toBe('point');
  expect(res.timeRecord).toEqual([true]);
});

test('overlapEvidence sends the same payload plus the band and line', async () => {
  const { actions, calls, log } = await loaded();
  const inputs = actions.overlapInputs();
  await actions.calcOverlap(DEFAULT_OVERLAP_SETTINGS, inputs);
  const first = calls.at(-1)!.payload;
  log.length = 0;
  const ev = await actions.overlapEvidence(DEFAULT_OVERLAP_SETTINGS, inputs, 4, 'pooled');
  expect(log).toEqual(['boot', 'calc_overlap_evidence']);
  const p = calls.at(-1)!.payload;
  expect(p.band).toBe(4);
  expect(p.line).toBe('pooled');
  const { band: _b, line: _l, ...rest } = p;
  expect(rest).toEqual(first);
  expect(ev.m).toBe(1.5);
  expect(ev.lowerBound).toBe(true);
  expect(Array.from(ev.rho)).toEqual([1, 0.5]);
});

test('overlapEvidence sends the matrix snapshotted with the inputs, not the store\'s current one', async () => {
  const { actions, modal, calls, B } = await loaded();
  const M = real([1, 6], [80, 0.02, 1, 0, 0, 0]);
  modal.seedFromMatrix(M, [{ setId: B, chIn: 0, nChannels: 2, nCols: 1, chans: null }], 'vel');
  const inputs = actions.overlapInputs();
  modal.seedFromMatrix(real([1, 6], [99, 0.5, 1, 0, 0, 0]), [{ setId: B, chIn: 0, nChannels: 2, nCols: 1, chans: null }], 'vel');
  await actions.overlapEvidence(DEFAULT_OVERLAP_SETTINGS, inputs, 0, 0);
  const p = calls.at(-1)!.payload;
  expect(Array.from((p.fit as { M: { data: Float64Array } }).M.data)).toEqual([80, 0.02, 1, 0, 0, 0]);
});

test('engine errors propagate to the caller', async () => {
  const { actions } = await loaded();
  const inputs = actions.overlapInputs();
  // The same inputs handed to actions whose engine call rejects.
  const engine = {
    status: writable('ready'), boot: async () => {}, whenReady: async () => {},
    enqueue: () => Promise.reject(new Error('estimate_overlap needs a uniform frequency axis')),
    client: {} as unknown,
  } as unknown as EngineStore;
  const sel = createSelection();
  const failing = createActions(engine, sel, createAnalysisSettings(sel), createModalStore());
  await expect(failing.calcOverlap(DEFAULT_OVERLAP_SETTINGS, inputs))
    .rejects.toThrow('estimate_overlap needs a uniform frequency axis');
  await expect(failing.overlapEvidence(DEFAULT_OVERLAP_SETTINGS, inputs, 0, 0))
    .rejects.toThrow('estimate_overlap needs a uniform frequency axis');
});
