# Overlap tool — the app (plan 2 of 2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put the overlap core in front of users: an Overlap stage in the
web app, hidden behind `?overlap=1`, that shows η, m, the mode spacing 1/n
and the mass band by band for the visible TF lines, with the evidence
behind each band, figure and CSV saves, and the docs pages ready for the
unhide.

**Architecture:**
- Two engine ops wrap `pydvma.overlap`: `calc_overlap` (the whole result)
  and `calc_overlap_evidence` (one band's arrays). Both take the same
  packed payload, built in TypeScript from the visible TF lines as
  displayed.
- A store (`lib/stores/overlap.ts`) holds the decoded result. Pure
  TypeScript modules turn it into chart data, readout text and CSV, so the
  Svelte components only draw.
- The stage card, the five-chart view and the evidence view are new
  components. They reuse the damping panel's chart kit and print-figure
  path.

**Tech Stack:** Python 3 (numpy, scipy), Svelte 5 + TypeScript, vitest,
Playwright, mkdocs.

**Spec:** `dev/plans/2026-12-04-overlap-tool-design.md` (approved
2026-12-04). Read its "The app" section, its milestones 3 to 5 and its
"Tests and acceptance". The core it builds on is `pydvma/overlap.py` as it
stands after round 2 (2026-12-06); its module docstring and the
`estimate_overlap` docstring are the reference for every field. Plan 1 is
`dev/plans/2026-12-04-overlap-core-plan.md`; the validation report is
`dev/2026-12-05-overlap-validation.md`.

**Scope:** milestones 3 and 4, then a stop. **After Task 11, STOP and hand
the app to Tore.** Task 12 (unhide) runs only on his yes.

## Changes since the spec was written

Round 2 of the core changed what the app must draw. These are binding:

- A sixth regime, `'undecided'`: a band with the 'statistical' values
  whose overlap interval reaches below `SEPARATE_M` (0.5). `REGIMES =
  ('statistical', 'undecided', 'separate', 'under-resolved', 'empty',
  'noise')`.
- A 'noise' band may also come from rule 6 (no noise reference, m at the
  top of the tables). It keeps `m_var`, `m_var_lo`, `m_var_hi` and `n_var`;
  its headline values are NaN.
- A mass whose interval is wider than ×4 (`MASS_MAX_SPREAD`) is hidden: M
  is NaN and the band's reason says why.
- `LineResult.kind_undecided`: a line read as transfer whose Re Y signs
  lean towards a point FRF. The app shows it at the Kind control (Task 6).
  This is the design's "let the user state the kind": the Kind control
  already offers point | transfer.

## Decisions this plan makes beyond the spec

- **Evidence through a one-entry cache, not engine state.** The engine is
  stateless by design (`pydvma/engine.py` module docstring), and
  `overlap.evidence` needs the result's private inputs, which do not
  serialise. `calc_overlap_evidence` therefore takes the same payload as
  `calc_overlap` plus `band` and `line`. The engine keeps the last
  `(key, OverlapResult)` pair, the key a digest of the payload. A hit
  answers in about 1 ms; a miss (a restarted worker, another tab)
  recomputes, so the answer never depends on the cache. Recomputing every
  time would cost 0.45 s on the beam set natively, against a 200 ms
  budget.
- **Per-line fits.** The app's modal model has one column per fitted
  line, and the visible lines may come from several sets.
  `estimate_overlap`'s `modal_channel` gains a list form, aligned with the
  lines, `None` for a line the fit does not cover (Task 1).
- **The impulse test moves into the core.** The noise gate takes a time
  record only for an impulse test (the `time_data` docstring). The rule
  the validation script used ("half the force's energy in its loudest 1 %
  of samples") becomes `overlap.looks_like_impulse`, which the engine op
  and `dev/overlap/validate.py` both call (Task 1).
- **The app sends the TF as displayed.** Each line's column is sent with
  its TF calibration applied and its displayed unit string; the engine
  builds a one-column `TfData` with calibration factor 1. The mass then
  matches what the TF view shows.
- **Pooled refusals come back as text.** When pooling is asked for and the
  core refuses it (lines of two kinds, or two frequency axes), the engine
  recomputes without pooling and returns the core's message in
  `pooled_refused`. The card then disables "pooled" with that message.
- **'undecided' shading:** the 'separate' band tint at half its opacity.
  The display names are fixed in Task 3.
- **Markers:** ● headline, ○ band decay (η) or Re+Im (m, 1/n), × peak
  count, + fitted modes, in every chart. The spec's η chart used × for
  fitted modes; one meaning per symbol across the five charts reads
  better.
- **Charts are built on `buildPlot`** (`lib/plot/build.ts`) for ticks and
  domains, not on `miniplot`, which maps linearly only; every overlap
  chart has a log frequency axis. `CHROME` and `axisTicks` come with it.
- **Band shading follows one line**, the focused line (the pooled result
  when there is one; else the line last clicked, line 0 at first): in
  "each" mode the lines' regimes differ band by band, and one shading per
  band is what the spec draws.
- **Live recompute runs only while the stage is open.** Changes made
  elsewhere mark the result stale, and opening the stage recomputes once.
  The debounce is 300 ms (the TF card's 150 ms suits a cheaper calc).
- **f range takes both ends or neither.** A lone bound is not sent, and
  the card says so; the core's default range is private.
- **Print figures carry the regime shading** (`PrintPane.spans`, Task
  10): a published η or m without its regime would be the "confident
  number" the spec's anti-goals forbid.
- **The kind flag's wording in the app.** The core's `mass_reason` for a
  `kind_undecided` line names a Python argument (`frf_kind='point'`). The
  app shows its own text instead (Task 3, `massReasonText`).
- **No split of `pydvma/overlap.py` this round** (a TODO item). Plan 2 adds
  one helper and one argument form to it; a split would make the diff
  harder to review.
- **pyodide timings** are measured in Task 8 and written to a round doc,
  `dev/2026-12-xx-overlap-app-round.md` (dated the day it is written). The
  validation report's sections are generated, so a hand edit there would
  be lost.

## Global Constraints

- **No student or project name anywhere**: code, docstrings, tests,
  fixtures, docs, plans, commit messages, CHANGELOG, TODO. Cite only the
  literature in the spec's References. Never write a data file's path or
  stem into a tracked file. Never commit anything under `data/` or
  `dev/local/`.
- **Hidden:** without `?overlap=1` in the URL the app is unchanged: no
  Overlap tab, no new network request, no new store activity.
- `pydvma.overlap` stays experimental (its module docstring says so) and
  is NOT added to `pydvma/__init__.py`'s exported names.
- No mkdocs nav entry and no CHANGELOG entry before Task 12.
  `python -m mkdocs build --strict` must pass with the new pages out of
  the nav.
- numpy and scipy only in Python; no new npm dependency.
- Docstrings on every public Python name, griffe-strict: one parameter per
  `Args:` line, the return in prose ("Returns …").
- Bulk numbers cross into pyodide only as typed arrays in a packed payload
  (`lib/worker/pack.ts`), never as JS number arrays one by one (the Safari
  27.2 JIT rule).
- Every action that calls the engine calls `engine.boot()` first.
- Rebuild the engine wheel after any change to `pydvma/overlap.py`, a
  `pydvma/_overlap*.py` file or `pydvma/engine.py`, before any `@engine`
  spec: `(cd webui && npm run vendor:wheels)`. The browser never sees a
  Python change until then.
- Commit small, to master, by explicit path (the tree is shared). Never
  push. Never `git stash`, `git reset`, rebase or rewrite history. Every
  commit message ends with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Gates, all green before a task is done: `python -m pytest -q -m "not
  hardware"` (the overlap acceptance file adds about 65 s), `(cd webui &&
  npm run check)` with 0 errors and 0 warnings, `(cd webui && npx vitest
  run)`, and the task's Playwright spec run **from `webui/` only**.
  Playwright reuses any server already on port 4173, so check
  `lsof -iTCP:4173` first.
- Budgets (spec): native under 1 s for the beam-sized set (262 144 bins ×
  3 lines, third octaves); pyodide under 5 s for it and under 1 s for one
  4501-bin line; evidence for one band under 200 ms native.
- Units and symbols as the spec's Definitions: f in Hz, η = 2ζ, n in modes
  per Hz, spacing 1/n in Hz, m = n·η·f, M in kg, T60 = 2.2/(f·η) s,
  Q = 1/η.

## Review Focus

The five inputs most likely to bite a user that no route test covers.
Each has a test in the task that owns the code.

1. **A visible TF line the core cannot take**: a BLA set (excited bins
   only, a non-uniform axis) among ordinary lines. Expected: that line is
   left out, the card says "left out: <label> (needs a uniform frequency
   axis)", and the rest compute. (Task 4)
2. **No visible TF line** (all hidden in the legend, or only time data
   loaded). Expected: Calc is disabled with "show a TF line in the legend
   or tray", and no engine call is made. (Task 5)
3. **Controls changed while a calc is in flight.** Expected: only the
   latest calc's result lands; a failed calc keeps the previous result on
   screen and shows the error in the card; Stop shows the engine's stopped
   message as information, not as an error. (Task 5)
4. **A point FRF with no usable TF unit** (none, or `V/V`). Expected: the
   M chart shows "set the TF unit in Calibrate to get a mass" instead of
   empty axes. A `kind_undecided` line shows the app's wording, not
   `frf_kind='point'`. (Tasks 3 and 7)
5. **The evidence view after the engine restarted** (Stop, or the worker
   rebooted). Expected: the evidence call misses the cache, recomputes,
   and the view fills; an 'empty' or 'noise' band shows its reason instead
   of panels and prev/next still move. (Tasks 2 and 9)

## File structure

Python:
- `pydvma/overlap.py` (modify): `modal_channel` list form,
  `looks_like_impulse`, `line_mobility` (Task 1).
- `dev/overlap/validate.py` (modify): its impulse test calls
  `looks_like_impulse` (Task 1).
- `pydvma/engine.py` (modify): `calc_overlap`, `calc_overlap_evidence` and
  private helpers (Task 2).
- `tests/test_overlap.py` (modify), `tests/test_webui_glue_overlap.py`
  (create).
- `dev/overlap/make_app_fixtures.py` (create): writes the committed
  fixture and, on request, the timing set (Task 8).

TypeScript, all paths under `webui/src/` (tests under `webui/tests/`):
- `lib/overlap/types.ts`: result and evidence types, decoders (Task 3).
- `lib/overlap/format.ts`: display names, regime fills, readout text,
  mass and kind wording, pooled refusal text (Task 3).
- `lib/overlap/csv.ts`: the band table CSV (Task 3).
- `lib/overlap/payload.ts`: settings, line inputs, the engine payload,
  `isUniformAxis`, `fitColumnFor`, `oneFrameTf` (Task 4).
- `lib/analysis/actions.ts` (modify): `overlapInputs`, `calcOverlap`,
  `overlapEvidence` inside `createActions` (Task 4).
- `lib/stores/overlap.ts`: session state (Task 5).
- `lib/overlap/controller.ts`: calc, live recompute, evidence loading
  (Task 5).
- `lib/stores/stages.ts` (modify), `components/ContextCard.svelte`
  (modify), `components/cards/OverlapCard.svelte` (create) (Task 6).
- `lib/overlap/charts.ts`, `components/overlap/OverlapChart.svelte`,
  `components/overlap/OverlapView.svelte`, `App.svelte` (modify) (Task 7).
- `lib/overlap/evidence.ts`, `components/overlap/OverlapEvidence.svelte`
  (Task 9).
- `lib/export/printFigure.ts` (modify: 'stack' kind, spans, two markers),
  `lib/plot/build.ts` (modify: the `marker` union),
  `lib/export/overlapFigure.ts` (create) (Task 10).
- `webui/e2e/overlap.spec.ts` (create),
  `webui/tests/fixtures/overlap_point.dvma` (generated, committed) (Task 8).

Docs: `docs/web-logger/overlap.md`, `docs/api/overlap.md` (Task 11).

---

### Task 1: Core additions for the app

**Files:**
- Modify: `pydvma/overlap.py` (`estimate_overlap` signature and the
  per-line loop near `fit = _fit_modes(...)`; new functions after
  `motion_per_newton`; the module docstring's last paragraph on
  `evidence`)
- Modify: `dev/overlap/validate.py:220-231` (`impulse_record`)
- Test: `tests/test_overlap.py`

**Interfaces:**
- Produces:
  - `IMPULSE_TOP_FRACTION = 0.01`, `IMPULSE_ENERGY_SHARE = 0.5` (module
    constants, each with a one-line comment as the others have).
  - `looks_like_impulse(force) -> bool`: True when the loudest
    `IMPULSE_TOP_FRACTION` of the finite samples (at least one sample)
    hold at least `IMPULSE_ENERGY_SHARE` of their energy; False for an
    empty, all-zero or all-non-finite record.
  - `line_mobility(result: OverlapResult, line: int) -> tuple[np.ndarray, np.ndarray]`:
    the frequency axis in Hz and the complex mobility `Y` the estimate of
    line `line` used (calibrated, negated when `polarity_flipped`, NaN
    where bins were dropped), from `result._inputs['lines'][line]`.
    Raises `ValueError` for a line that is not an index of
    `result.lines` (including `'pooled'`), or a result with no inputs.
  - `estimate_overlap(..., modal_channel=...)`: `modal_channel` may also
    be a list or tuple aligned with the lines, each entry an int (the
    fit's column for that line) or None (the fit does not cover that
    line: no fitted modes for it).

- [ ] **Step 1: Write the failing tests** in `tests/test_overlap.py`:

```python
def test_looks_like_impulse():
    t = np.arange(20000) / 10000.0
    pulse = np.where(t < 0.002, np.sin(np.pi * t / 0.002), 0.0)
    assert ov.looks_like_impulse(pulse)
    assert not ov.looks_like_impulse(np.random.default_rng(0).standard_normal(20000))
    assert not ov.looks_like_impulse(np.zeros(100))
    assert not ov.looks_like_impulse(np.array([]))
    assert ov.looks_like_impulse(np.r_[pulse, np.nan])     # non-finite samples ignored

def _two_line_fit():
    f, Y = ov.synthetic_frf(0.02, 0.02, (200, 4000), 1.0, rng=np.random.default_rng(5))
    tf2 = ds.TfData(f, np.c_[Y, Y], None, options.MySettings(fs=2 * f[-1], channels=3),
                    units=['(m/s)/N'] * 2, channel_cal_factors=np.ones(2))
    md = ds.ModalData(settings=options.MySettings(fs=2 * f[-1], channels=3))
    for fn in np.linspace(300.0, 3800.0, 25):     # rows: fn, zn, an x2, pn x2, rk x2, rm x2
        md.add_mode([fn, 0.01, 1.0, 2.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    return tf2, md

def test_modal_channel_list_reads_each_lines_own_column():
    tf2, md = _two_line_fit()
    r = ov.estimate_overlap([(tf2, 0), (tf2, 1)], modal_data=md, modal_channel=[None, 1])
    assert np.all(np.isnan(r.lines[0].fit_count))           # None: no fit for line 0
    assert np.any(np.isfinite(r.lines[1].fit_count))
    one = ov.estimate_overlap([(tf2, 0), (tf2, 1)], modal_data=md, modal_channel=1)
    np.testing.assert_array_equal(r.lines[1].fit_count, one.lines[1].fit_count)

def test_modal_channel_list_of_the_wrong_length_is_refused():
    tf2, md = _two_line_fit()
    with pytest.raises(ValueError, match='modal_channel has 1 entries for 2 lines'):
        ov.estimate_overlap([(tf2, 0), (tf2, 1)], modal_data=md, modal_channel=[0])

def test_line_mobility_returns_the_estimates_own_mobility():
    f, Y = ov.synthetic_frf(0.05, 0.02, (200, 4000), 1.0, rng=np.random.default_rng(3))
    r = ov.estimate_overlap(_tf(f, -Y), measurement_type='vel')   # reversed point FRF
    f2, Y2 = ov.line_mobility(r, 0)
    assert r.lines[0].polarity_flipped
    np.testing.assert_allclose(f2, f)
    np.testing.assert_allclose(Y2[np.isfinite(Y2)], Y[np.isfinite(Y2)])
    with pytest.raises(ValueError):
        ov.line_mobility(r, 'pooled')
```

`ds` and `options` are the module's existing imports for `_tf`; if
`ModalData`'s constructor or `add_mode`'s row layout differs from the
`[fn, zn, an*N, pn*N, rk*N, rm*N]` that `engine._rebuild_modal`
documents, follow the code and keep the assertions.

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest tests/test_overlap.py -q -k "impulse or modal_channel_list or line_mobility"`
Expected: FAIL (`AttributeError` for the new names; the list is refused
as an int).

- [ ] **Step 3: Implement** the three additions. In the per-line loop,
  read `modal_channel[i]` when it is a list or tuple (skip the fit for
  None); check its length before the loop. Update the `modal_channel`
  Args line, the module docstring (one sentence each for
  `looks_like_impulse` and `line_mobility`), and `estimate_overlap`'s
  `time_data` Args line to point at `looks_like_impulse`. In
  `dev/overlap/validate.py`, `impulse_record` keeps its signature and
  returns `ov.looks_like_impulse(x[:, ch])` (import the module as the
  script already does).

- [ ] **Step 4: Run the tests and the whole overlap suite**

Run: `python -m pytest tests/test_overlap.py -q`
Expected: PASS, no other test changed.

- [ ] **Step 5: Commit**

```bash
git add pydvma/overlap.py dev/overlap/validate.py tests/test_overlap.py
git commit -m "feat(overlap): per-line fit columns, looks_like_impulse, line_mobility"
```

### Task 2: Engine ops `calc_overlap` and `calc_overlap_evidence`

**Files:**
- Modify: `pydvma/engine.py` (new section after `calc_damping_bands`)
- Test: `tests/test_webui_glue_overlap.py` (create; same style as
  `tests/test_webui_glue_damping.py`)

**Interfaces:**
- Consumes: Task 1's `looks_like_impulse`, `line_mobility`, list-form
  `modal_channel`; `overlap.estimate_overlap`, `overlap.evidence`;
  engine helpers `_arr`, `_rebuild_modal`, `_settings`, `_complex_grid`.
- Produces (both ops take keyword arguments only, as `_call_packed`
  calls them):

```python
def calc_overlap(lines, measurement_type='auto', fallback_type='acc', frf_kind='auto',
                 bands='third-octave', spacing='wl', alpha=3.0, band_decay=False,
                 pooled=False, f_min=None, f_max=None, fit=None) -> dict
def calc_overlap_evidence(lines, band, line, measurement_type='auto', fallback_type='acc',
                          frf_kind='auto', bands='third-octave', spacing='wl', alpha=3.0,
                          band_decay=False, pooled=False, f_min=None, f_max=None,
                          fit=None) -> dict
```

  - `lines`: a list of dicts, one per line: `label` (str), `freq_axis`
    (float64), `tf` (float64, interleaved re/im, calibrated as
    displayed), and optionally `coherence` (float64, same length as
    `freq_axis`), `unit` (str), `time` (`{'fs': float, 'force': float64,
    'response': float64}`), `fit_column` (int). An absent key means none.
  - `fit`: absent, or `{'M': <the modal store's marshalled matrix>}`.
  - `f_min`, `f_max`: `f_range` is passed only when both are finite.
  - `line` (evidence): an int, or `'pooled'`.
  - Each line becomes a one-column `TfData` (calibration factor 1, units
    `[unit]`, `test_name` the label, coherence `(N, 1)` or None, settings
    with `ch_in = 0`, `ch_out_set = [1]`). A `time` record becomes a
    two-column `TimeData` `[force, response]` only when
    `overlap.looks_like_impulse(force)`; otherwise that line has none.
  - `calc_overlap` returns:
    - `fc`, `f_lo`, `f_hi`: `_arr`;
    - `bands` (str); `settings` (the result's settings, JSON-clean);
    - `lines`: one dict per line (below); `pooled`: one such dict, or
      None;
    - `pooled_refused`: '' or the core's message when pooling was asked
      for and refused ("pooled needs lines of one kind: …" or "pooled
      needs one frequency axis: …"); the result is then the unpooled one;
    - `time_record`: one bool per line, True when its record was used.
  - A line dict holds every public `LineResult` field under its Python
    name: numeric and bool arrays as `_arr` (bools as 0/1), lists of str
    as lists, scalars through `_scalar` (NaN → None, ±inf → 'inf' /
    '-inf'), plus:
    - `y_dir_db`: `_arr` of `20·log10|Y_dir|` per band (and no `Y_dir`,
      `r` or `s` fields);
    - `curve_f`, `curve_db`: the line's `20·log10|Y|` from
      `line_mobility`, inside the result's `f_range`, decimated by
      `_peak_curve` to at most `CURVE_MAX_POINTS = 4096` points. The
      pooled dict has none.
  - `calc_overlap_evidence` returns `overlap.evidence(result, band, line)`
    with arrays through `_arr`, `curve` and `curve['others']` as dicts of
    `_arr`, scalars through `_scalar`.
  - `_peak_curve(f, y, max_points)`: unchanged when `y.size <=
    max_points`; otherwise `max_points // 2` buckets of consecutive bins,
    keeping each bucket's minimum and maximum in index order (peaks
    survive decimation).
  - `_overlap_key(lines, settings, fit) -> str`: a `hashlib.blake2b` hex
    digest over the settings as `json.dumps(..., sort_keys=True)`, each
    line's label, unit, fit column and the bytes of every array, and the
    fit matrix's bytes.
  - `_OVERLAP_CACHE`: a module dict holding the last key and its
    `(OverlapResult, time_record, pooled_refused)`. Both ops fill it and
    read it. The module docstring gains one paragraph: this cache is the
    one piece of state, it only saves time, and a miss recomputes.
  - Stale-wheel guard: `from pydvma import overlap` inside the ops; when
    the import fails or `overlap` has no `looks_like_impulse`, raise
    `ValueError('Overlap needs a newer engine: the loaded pydvma wheel has
    no overlap tool. Reload once builds settle.')`.

- [ ] **Step 1: Write the failing tests** (`tests/test_webui_glue_overlap.py`):
  - `test_calc_overlap_matches_a_direct_estimate`: two synthetic point
    lines (`synthetic_frf`, fixed seeds, `units '(m/s)/N'`), payload built
    as the JS side does (interleaved float64), `fallback_type='vel'`;
    every array field of each line equals `estimate_overlap` on the same
    `TfData`s with `measurement_type='auto', fallback_type='vel'`
    (`np.testing.assert_array_equal`, NaN-aware); regimes and reasons
    equal.
  - `test_the_result_is_json_clean`: `json.dumps(out, allow_nan=False,
    default=lambda a: a.tolist())` succeeds on the return (arrays
    converted), and scalar NaN fields are None.
  - `test_pooled_refusal_comes_back_as_text`: one point and one transfer
    line, `pooled=True`: `out['pooled'] is None`,
    `out['pooled_refused'].startswith('pooled needs lines of one kind')`,
    and `out['lines']` has both lines.
  - `test_a_noise_excited_record_is_not_used`: the same line with a white
    noise force → `time_record == [False]`; with a half-sine pulse force
    and the response its convolution → `[True]` and the line's `snr_db`
    finite where the band has rows.
  - `test_fit_columns_reach_each_line`: a modal matrix whose column 1
    holds the modes; `fit_column` 1 on the second line only → the first
    line's `fit_count` all NaN, the second's sum positive.
  - `test_evidence_uses_the_cache_and_survives_a_miss`: monkeypatch
    `overlap.estimate_overlap` with a counting wrapper; `calc_overlap`
    then `calc_overlap_evidence` on the same payload → one call; clear
    `_OVERLAP_CACHE` and ask again → two calls, and the two evidence
    dicts are equal.
  - `test_evidence_of_an_empty_band_serialises`: pick a band whose regime
    is 'empty'; the evidence has `rho` of length 0, `curve['med']` all
    NaN, and `json.dumps(..., allow_nan=False)` succeeds after converting
    arrays.
  - `test_peak_curve_keeps_the_peaks`: 100 000 points with one spike →
    at most 4096 points, the spike's value present, x non-decreasing.
  - `test_lone_f_bound_is_ignored`: `f_min=1000` alone gives the same
    `fc` as neither.

- [ ] **Step 2: Run them to see them fail**

Run: `python -m pytest tests/test_webui_glue_overlap.py -q`
Expected: FAIL (`AttributeError: module 'pydvma.engine' has no attribute
'calc_overlap'`).

- [ ] **Step 3: Implement** the ops and helpers in `pydvma/engine.py`
  with docstrings (griffe-strict). Catch only a `ValueError` whose message
  starts with "pooled needs" for the pooled retry; every other error
  propagates.

- [ ] **Step 4: Run the tests, the packed-call test file and the
  timing check**

Run: `python -m pytest tests/test_webui_glue_overlap.py tests/test_engine_packed.py -q`
Expected: PASS. Then time, natively, `calc_overlap` on three
262 144-bin synthetic lines and one `calc_overlap_evidence` hit; print
both. Expected: under 1 s and under 0.2 s.

- [ ] **Step 5: Rebuild the engine wheel** (the vendored wheel in this
  checkout is stale: `webui/public/pypi` holds 2.9.1 while
  `ENGINE_WHEELS` names 2.10.0)

Run: `(cd webui && npm run vendor:wheels) && ls webui/public/pypi`
Expected: `pydvma-2.10.0-py3-none-any.whl` present.

- [ ] **Step 6: Commit**

```bash
git add pydvma/engine.py tests/test_webui_glue_overlap.py
git commit -m "feat(engine): calc_overlap and calc_overlap_evidence ops"
```

### Task 3: Result types, display wording and the CSV

**Files:**
- Create: `webui/src/lib/overlap/types.ts`, `webui/src/lib/overlap/format.ts`,
  `webui/src/lib/overlap/csv.ts`
- Test: `webui/tests/overlap/types.test.ts`, `webui/tests/overlap/format.test.ts`,
  `webui/tests/overlap/csv.test.ts`

**Interfaces:**
- Consumes: Task 2's return shapes; `mval`, `num`, `axisData`-style
  decoding (copy the small decoding helpers' approach from
  `lib/analysis/actions.ts`, or import them if exported).
- Produces:

```ts
export type Regime = 'statistical' | 'undecided' | 'separate' | 'under-resolved' | 'empty' | 'noise';
export interface OverlapLine {
  label: string; kind: 'point' | 'transfer'; kindFraction: number; kindUndecided: boolean;
  polarityFlipped: boolean; measurementType: string; suggestedType: string | null;
  regime: Regime[]; reason: string[]; mRoute: string[]; nRoute: string[];
  mLowerBound: boolean[]; etaDecayTrusted: boolean[];
  // Float64Array per band, NaN where unset; mHi and nHi may hold Infinity:
  nBins, hwBins, eta, etaLo, etaHi, etaDecay, m, mLo, mHi, mVar, mVarLo, mVarHi,
  mReim, mReimLo, mReimHi, n, nLo, nHi, nVar, nReim, nPeaks, peakCount, nFit,
  etaFit, fitCount, M, MLo, MHi, snrDb, yDirDb: Float64Array;
  massReason: string; alphaFit: number; alphaFitLo: number; alphaFitHi: number;
  alphaFitModes: number;
  curveF: Float64Array; curveDb: Float64Array;           // empty for the pooled line
}
export interface OverlapResult {
  fc: Float64Array; fLo: Float64Array; fHi: Float64Array;
  bands: 'octave' | 'third-octave'; settings: Record<string, unknown>;
  lines: OverlapLine[]; pooled: OverlapLine | null; pooledRefused: string;
  timeRecord: boolean[];
}
export interface OverlapEvidence {
  lagsHz: Float64Array; rho: Float64Array; rhoFit: Float64Array; wHz: number; hwBins: number;
  curve: { mGrid: Float64Array; med: Float64Array; lo: Float64Array; hi: Float64Array;
           others: Record<string, Float64Array> };
  stat: number; m: number; mLo: number; mHi: number; lowerBound: boolean;
  f: Float64Array; magDb: Float64Array; peaks: number[]; fitFn: Float64Array;
  regime: Regime; reason: string;
}
export function decodeOverlapResult(raw: unknown): OverlapResult;
export function decodeEvidence(raw: unknown): OverlapEvidence;
export function scalar(v: unknown): number;   // null → NaN, 'inf' → Infinity, '-inf' → -Infinity
```

  `format.ts`:

```ts
export const REGIME_NAMES: Record<Regime, string>;
  // statistical: 'statistical', undecided: 'undecided', separate: 'separate peaks',
  // 'under-resolved': 'under-resolved', empty: 'empty', noise: 'noise'
export const REGIME_FILL: Record<Regime, { color: string; opacity: number; hatch: boolean } | null>;
  // statistical: null; undecided: {'#8a94a6', 0.06, false}; separate: {'#8a94a6', 0.12, false};
  // under-resolved: {'#8a94a6', 0.25, true}; empty: {'#8a94a6', 0.22, false};
  // noise: {'#e0a030', 0.22, false}
export function fmtNum(v: number): string;        // 2 significant figures, '' for NaN, '∞' for Infinity
export function fmtHz(v: number): string;         // 3 s.f., kHz at ≥ 1000 ('1 kHz', '1.26 kHz', '501 Hz')
export function readoutLine(line: OverlapLine, r: OverlapResult, k: number): string;
export function massReasonText(line: OverlapLine, lines: OverlapLine[]): string;
export function kindNote(lines: OverlapLine[]): string;      // '' when no line is kindUndecided
export function pooledRefusal(lines: OverlapLine[], refused: string): string;  // '' when pooling is possible
```

  - `readoutLine` exact form, parts joined by `' · '`, a part left out
    when its value is NaN: `<fmtHz(fc)> band`, `<fmtHz(fLo)>–<fmtHz(fHi)>`
    with one unit at the end (`891–1122 Hz`), the regime name,
    `η <eta> (<etaLo>–<etaHi>)`, `m <m> (<mLo>–<mHi>)` (or `m ≥ <m>` when
    `mLowerBound`), `spacing <fmtNum(1/n)> Hz`,
    `<peakCount> peaks / <round(n·(fHi−fLo))> expected` (only the first
    half when the n route is 'peaks' or 'fit'), `M <M> kg
    (<MLo>–<MHi>)`. Example: `1 kHz band · 891–1122 Hz · statistical ·
    η 0.0098 (0.0081–0.012) · m 0.90 (0.60–1.4) · spacing 11 Hz ·
    14 peaks / 21 expected`.
  - `massReasonText`: for a `kindUndecided` line, `kind undecided (Re Y >
    0 on <kindFraction:.2f> of bins; a point FRF needs 0.9): read as
    transfer. Choose Kind: point if it is a drive-point FRF`; for the
    pooled line (label 'pooled') with flagged lines, `kind undecided in
    <k> of <N> lines: read as transfer. Choose Kind: point if they are
    drive-point FRFs`; otherwise `line.massReason` verbatim.
  - `kindNote`: one sentence per flagged line, `<label>: Re Y > 0 on
    <fraction:.2f> of bins, between transfer and point (point needs 0.9).
    Read as transfer; choose point if it is a drive-point FRF.`
  - `pooledRefusal`: `pooled needs two or more lines` with fewer than 2
    lines; `refused` when non-empty; `pooled needs lines of one kind:
    <labels> are point, <labels> are transfer` when the lines' kinds
    differ (labels quoted with '…', as the core does); else ''.

  `csv.ts`:

```ts
export const OVERLAP_CSV_COLUMNS: readonly string[];
  // line, kind, measured_as, kind_undecided, band_fc_hz, f_lo_hz, f_hi_hz, regime,
  // eta, eta_lo, eta_hi, m, m_lo, m_hi, m_lower_bound, m_route, n_per_hz, n_lo, n_hi,
  // n_route, spacing_hz, m_var, m_var_lo, m_var_hi, m_reim, m_reim_lo, m_reim_hi,
  // n_peaks_per_hz, peak_count, n_fit_per_hz, eta_fit, fit_count, eta_decay,
  // eta_decay_trusted, M_kg, M_lo_kg, M_hi_kg, snr_db, reason
export function overlapCsv(r: OverlapResult): string;
```

  First line `# pydvma overlap; bands <bands>; spacing <spacing>; alpha
  <alpha>; estimator <estimator_version>`, then the header row, then one
  row per band per line, then the pooled rows (line `pooled`). NaN is an
  empty cell, Infinity is `inf`, booleans `true`/`false`, a field with a
  comma, quote or newline is quoted with doubled quotes (RFC 4180).
  Rows end `\n`.

- [ ] **Step 1: Write the failing tests.** `types.test.ts`: decode a
  hand-built raw result (two bands, one line, an `m_hi` of 'inf', a None
  scalar, bool arrays as 0/1) and check every field's type and the inf
  and NaN; decode an evidence dict. `format.test.ts`: `REGIME_NAMES`
  for all six regimes; the readout example above from a hand-built line;
  `m ≥ 30` for a lower bound; a part dropped when NaN; `massReasonText`
  for a kind-undecided line, the pooled form, and the verbatim
  pass-through of `set the TF unit in Calibrate to get a mass`;
  `kindNote` empty and one-line cases; `pooledRefusal` for one line, for
  mixed kinds (exact string), and for a non-empty `refused`.
  `csv.test.ts`: the column list; a reason with a comma comes back
  quoted; NaN → empty; inf → `inf`; row count = bands × (lines + pooled).

- [ ] **Step 2: Run them to see them fail**

Run: `(cd webui && npx vitest run tests/overlap)`
Expected: FAIL (modules not found).

- [ ] **Step 3: Implement** the three modules (pure, no Svelte, no store).

- [ ] **Step 4: Run the tests and the type check**

Run: `(cd webui && npx vitest run tests/overlap && npm run check)`
Expected: PASS; check 0 errors, 0 warnings.

- [ ] **Step 5: Commit**

```bash
git add webui/src/lib/overlap webui/tests/overlap
git commit -m "feat(webui): overlap result decoding, wording and CSV"
```

### Task 4: Line inputs, the payload and the engine actions

**Files:**
- Create: `webui/src/lib/overlap/payload.ts`
- Modify: `webui/src/lib/analysis/actions.ts` (inside `createActions`,
  next to the fit helpers near `tfSpecOf`; add the three methods to the
  returned object)
- Test: `webui/tests/overlap/payload.test.ts`,
  `webui/tests/analysis/overlapActions.test.ts`

**Interfaces:**
- Consumes: Task 2's op names and payload; Task 3's decoders;
  `tfSpecOf(ws, true)` (visible columns), the TF display factor the fit
  uses (`tfLineFactor` / `fitCalRatios`), `get(selection.legendEntries)`
  (label and colour), the TF settings (`tfSettings(setId)`: `averaging`,
  `nFrames`), the working set's time data, `modal.get()` (`mt`,
  `targets`, `matrix`).
- Produces (`payload.ts`):

```ts
export interface OverlapSettings {
  mode: 'each' | 'pooled'; kind: 'auto' | 'point' | 'transfer';
  measuredAs: 'auto' | 'acc' | 'vel' | 'dsp'; bands: 'octave' | 'third-octave';
  spacing: 'wl' | 'random' | 'even'; alpha: number;
  fMin: number | null; fMax: number | null; bandDecay: boolean;
}
export const DEFAULT_OVERLAP_SETTINGS: OverlapSettings;
  // each, auto, auto, third-octave, wl, 3, null, null, false
export interface OverlapLineInput {
  setId: number; ch: number; label: string; color: string;
  freq: Float64Array; tf: Float64Array;          // interleaved re/im, as displayed
  coherence: Float64Array | null; unit: string | null;
  time: { fs: number; force: Float64Array; response: Float64Array } | null;
  fitColumn: number | null;
}
export interface OverlapInputs { lines: OverlapLineInput[]; leftOut: string[]; fallbackType: 'acc' | 'vel' | 'dsp' }
export function isUniformAxis(f: ArrayLike<number>): boolean;   // ≥ 2 bins, step > 0, spread ≤ 1e-6·step
export function oneFrameTf(s: { averaging: string; nFrames: number }): boolean;
  // averaging 'none', or 'within' with nFrames 1
export function fitColumnFor(targets: Pick<FitTarget, 'setId' | 'chIn' | 'nCols' | 'chans'>[],
                             setId: number, ch: number): number | null;
  // the column order of fitColumnLabels in lib/stores/modal.ts
export function overlapPayload(lines: OverlapLineInput[], s: OverlapSettings,
                               fallbackType: string, fitMatrix: unknown | null): Record<string, unknown>;
  // keys as Task 2; an unset optional key is OMITTED, never null; f_min/f_max only when both set
```

  Actions (methods of the object `createActions` returns):

```ts
overlapInputs(): OverlapInputs;
calcOverlap(s: OverlapSettings, inputs: OverlapInputs): Promise<OverlapResult>;
overlapEvidence(s: OverlapSettings, inputs: OverlapInputs, band: number,
                line: number | 'pooled'): Promise<OverlapEvidence>;
```

  - `overlapInputs` walks the working sets with a TF in tray order and
    their visible columns (legend state 'on' or 'fade'), as the fit does.
    A line whose axis is not uniform goes to `leftOut` as `<label> (needs
    a uniform frequency axis)`. `unit` is the line's displayed unit
    (`composeTfUnit` of the TF calibration line's num/den when one
    applies, else of the output and input channels' units; null when
    neither is meaningful), the same resolution `tfLineUnits` in
    `lib/plot/model.ts` uses: export that function from model.ts as
    `tfLineUnit(set, ch, chIn): string | null` rather than copying it.
    `time` only when the set has time data, `chIn` is a number and
    `oneFrameTf(tfSettings(setId))`. `fallbackType` is `modal.get().mt`.
  - Both calls `await engine.boot()` first, then
    `engine.enqueue('calc_overlap' | 'calc_overlap_evidence', payload)`,
    and decode. Errors propagate (the controller handles them).

- [ ] **Step 1: Write the failing tests.** `payload.test.ts`:
  `isUniformAxis` (uniform, BLA-like gaps, one bin); `oneFrameTf` (none,
  within 1, within 10, across 1); `fitColumnFor` on two targets (one with
  `chans [2]`, one with `chans null`, `chIn 0`, `nCols 2`): set A ch 2 →
  0, set B ch 1 → 1, ch 2 → 2, set A ch 1 → null; `overlapPayload` omits
  `coherence`, `unit`, `time`, `fit_column`, `fit`, `f_min`, `f_max` when
  unset and keeps typed arrays as `Float64Array` (not number arrays).
  `overlapActions.test.ts`, with a fake engine and two working sets (the
  test helpers `actions.test.ts` already uses for fits): a visible BLA set
  lands in `leftOut` with the exact text; a hidden line is not sent; a
  calibrated line's `tf` is the raw column times its TF factor; `time` is
  sent for a 'none'-averaged set and not for a 10-frame one;
  `calcOverlap` calls `engine.boot` before `enqueue('calc_overlap', …)`.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd webui && npx vitest run tests/overlap/payload.test.ts tests/analysis/overlapActions.test.ts)`
Expected: FAIL.

- [ ] **Step 3: Implement** `payload.ts`, the `tfLineUnit` export and the
  three actions.

- [ ] **Step 4: Run the tests, the existing actions tests and the check**

Run: `(cd webui && npx vitest run tests/overlap tests/analysis && npm run check)`
Expected: PASS; check 0/0.

- [ ] **Step 5: Commit**

```bash
git add webui/src/lib/overlap/payload.ts webui/src/lib/analysis/actions.ts webui/src/lib/plot/model.ts webui/tests/overlap/payload.test.ts webui/tests/analysis/overlapActions.test.ts
git commit -m "feat(webui): overlap line inputs and engine actions"
```

### Task 5: Store and controller

**Files:**
- Create: `webui/src/lib/stores/overlap.ts`, `webui/src/lib/overlap/controller.ts`
- Test: `webui/tests/stores/overlap.test.ts`, `webui/tests/overlap/controller.test.ts`

**Interfaces:**
- Consumes: Task 4's actions and settings; `createLiveCalc`
  (`lib/analysis/liveCalc.ts`); `ENGINE_STOPPED_MESSAGE` /
  `isEngineStopped` (as `guarded` and `refitDamping` use them).
- Produces:

```ts
export interface OverlapSelection { band: number; line: number | 'pooled' }
export interface OverlapState {
  settings: OverlapSettings; result: OverlapResult | null;
  inputs: OverlapInputs | null; resultSettings: OverlapSettings | null;  // what `result` was computed from
  busy: boolean; error: string; info: string;
  focus: number | 'pooled';               // the line whose regimes shade the bands
  selected: OverlapSelection | null; zoom: [number, number] | null;
  etaMode: 'eta' | 'Q' | 'T60';
  evidenceOpen: boolean; evidence: OverlapEvidence | null; evidenceBusy: boolean; evidenceError: string;
}
export function createOverlapStore();
  // writable-backed; setSettings(partial), setResult(r, inputs, settings), setBusy, setError,
  // setInfo, setFocus, select(sel | null), setZoom(z | null), setEtaMode, openEvidence(bool),
  // setEvidence(e | null), setEvidenceBusy, setEvidenceError, get()
export type OverlapStore = ReturnType<typeof createOverlapStore>;
export function createOverlapController(deps: {
  store: OverlapStore;
  actions: Pick<Actions, 'overlapInputs' | 'calcOverlap' | 'overlapEvidence'>;  // Actions from lib/analysis/actions.ts
}): {
  calc(): Promise<void>; schedule(): void; setActive(active: boolean): void;
  inputsChanged(): void; loadEvidence(): Promise<void>; dispose(): void;
};
```

  - `calc`: reads `overlapInputs()`. With no lines it sets `error` to
    `show a TF line in the legend or tray` and makes no engine call.
    Otherwise it takes a sequence number, sets `busy`, awaits
    `calcOverlap`, and lands the result only if its number is still the
    latest. On success: clears `error`; keeps `selected` when its band and
    line still exist, else clears it; reloads the evidence when it is
    open. On failure: the previous result stays; a stop sets `info` to the
    stopped message, anything else sets `error` to the message.
    `pooled` mode with a non-empty `pooledRefusal` sends `pooled: false`.
  - `schedule`: `createLiveCalc(() => store.get().result !== null, calc,
    300)`.
  - `inputsChanged`: `schedule()` when active; marks the result stale
    when not. `setActive(true)` with a stale result runs `calc()` once.
    App calls `inputsChanged` on every change of `selection.legendEntries`
    and `actions.derived`, and `setActive` from `activeStage`.
  - `loadEvidence`: for `selected`, sequence-guarded like `calc`, with
    the stored `inputs` and `resultSettings` (never the current
    settings), so the payload matches the result and the engine's cache;
    an 'empty' or 'noise' band still calls the engine (the evidence
    carries the reason).

- [ ] **Step 1: Write the failing tests** (fake actions with deferred
  promises): two overlapping `calc()`s resolve out of order → the
  second's result is in the store; a rejected calc leaves the earlier
  result and sets `error`; a stop rejection sets `info`, not `error`; no
  lines → the exact error text and zero `calcOverlap` calls; `schedule`
  does nothing before the first result; `inputsChanged` while inactive
  then `setActive(true)` → one calc; a selection on a band that no
  longer exists is cleared; `loadEvidence` lands only the latest.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd webui && npx vitest run tests/stores/overlap.test.ts tests/overlap/controller.test.ts)`
Expected: FAIL.

- [ ] **Step 3: Implement** both modules.

- [ ] **Step 4: Run the tests and the check**

Run: `(cd webui && npx vitest run tests/stores/overlap.test.ts tests/overlap && npm run check)`
Expected: PASS; 0/0.

- [ ] **Step 5: Commit**

```bash
git add webui/src/lib/stores/overlap.ts webui/src/lib/overlap/controller.ts webui/tests/stores/overlap.test.ts webui/tests/overlap/controller.test.ts
git commit -m "feat(webui): overlap store and controller"
```

### Task 6: The hidden stage and its card

**Files:**
- Modify: `webui/src/lib/stores/stages.ts`
- Modify: `webui/src/components/ContextCard.svelte` (the `$activeStage`
  chain, l.100-127)
- Modify: `webui/src/App.svelte` (create the store and controller **only
  when the page's flags include 'overlap'**, so the app without the flag
  does nothing new; wire `inputsChanged` and `setActive`; pass them down)
- Create: `webui/src/components/cards/OverlapCard.svelte`
- Test: `webui/tests/stores/stages.test.ts`

**Interfaces:**
- Consumes: Tasks 3-5.
- Produces:
  - `StageDef.id` gains `'overlap'`; `StageDef.flag?: 'overlap'`: a
    stage with a flag is listed only when the page's URL has `<flag>=1`.
  - `STAGES` gains, right after Fit: `{ id: 'overlap', label: 'Overlap',
    view: null, needs: 'fitEngine', flag: 'overlap' }`.
  - `export function stageFlags(search: string): Set<string>` (the flags
    of `STAGES` whose query value is '1').
  - `visibleStages(stages, showHidden, flags: ReadonlySet<string> = new
    Set())` drops a flagged stage whose flag is not in `flags`.
    `enabledStages` passes `stageFlags(window.location.search)`, read once
    at module load like `showHiddenStages`.
  - `OverlapCard.svelte` props `{ overlap: OverlapStore; controller;
    }`. One row, wrapping when narrow, controls in this order, each with
    its test id:
    - `overlap-lines`: "N lines", with `leftOut` notes after it
      (`overlap-leftout`);
    - each | pooled (`overlap-mode-each`, `overlap-mode-pooled`; pooled
      disabled with `pooledRefusal(...)` as its title when that is not
      '');
    - Kind (`overlap-kind`: auto | point | transfer), with a ⚠
      (`overlap-kind-warn`) whose title is `kindNote(lines)` when that is
      not ''. The select's title lists each line's detected kind and
      fraction ("looks like a point FRF" for point);
    - Measured as (`overlap-type`: auto | acc | vel | dsp); its title
      gives each line's type in use and its suggestion;
    - Bands (`overlap-bands`: octave | 1/3 octave);
    - Spacing (`overlap-spacing`: irregular (W&L) | random | even);
    - α (`overlap-alpha`, number, default 3, min 1.01 for irregular and
      even, 0.01 for random), with the hint `overlap-alpha-hint`:
      `fitted modes suggest <alphaFit> (<lo>–<hi>, <n> modes)` from the
      first line with `alphaFitModes ≥ 4`, followed by ` (<label>)` when
      there are several lines; no apply button;
    - ⋯ more (`overlap-more`): f range min/max (`overlap-fmin`,
      `overlap-fmax`; "set both ends, or neither" when only one is set)
      and Band decay (`overlap-decay`);
    - Calc (`overlap-calc`), disabled with the no-lines text when
      `overlapInputs()` has no lines; while busy, "computing…" and a Stop
      button (`overlap-stop`, `stopEngine()`);
    - `error` (`overlap-error`) and `info` (`overlap-info`) under the row.
  - Every control change calls `overlap.setSettings(...)` then
    `controller.schedule()`. Measured as never changes the Fit card's
    setting (the spec's call: that setting belongs to the fit).

- [ ] **Step 1: Write the failing tests** in `tests/stores/stages.test.ts`:
  `stageFlags('?overlap=1')` has 'overlap', `stageFlags('?overlap=0')`
  and `stageFlags('')` do not; `visibleStages(STAGES, false)` has no
  'overlap'; with `new Set(['overlap'])` it has it, right after 'fit'.
  Update the existing "no stage is hidden" test only if it now fails
  because of the flag, and say why in the commit.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd webui && npx vitest run tests/stores/stages.test.ts)`
Expected: FAIL.

- [ ] **Step 3: Implement** the stage flag, the card and the wiring.

- [ ] **Step 4: Run the tests and the check, then look at it**

Run: `(cd webui && npx vitest run && npm run check)`
Expected: PASS; 0/0. Controller check, in the Browser pane on the
`webui-dev` launch entry (port 5174): `/?fixture=3ch&overlap=1`, calc the
TF, open Overlap, check the card renders and wraps at a narrow width;
`/?fixture=3ch` has no Overlap tab.

- [ ] **Step 5: Commit**

```bash
git add webui/src/lib/stores/stages.ts webui/src/components/ContextCard.svelte webui/src/App.svelte webui/src/components/cards/OverlapCard.svelte webui/tests/stores/stages.test.ts
git commit -m "feat(webui): hidden Overlap stage and its card (?overlap=1)"
```

### Task 7: The five charts and the readout

**Files:**
- Create: `webui/src/lib/overlap/charts.ts`,
  `webui/src/components/overlap/OverlapChart.svelte`,
  `webui/src/components/overlap/OverlapView.svelte`
- Modify: `webui/src/App.svelte` (the plot-region chain near l.1830: an
  `{:else if $activeStage === 'overlap'}` branch right after `'live'`)
- Test: `webui/tests/overlap/charts.test.ts`

**Interfaces:**
- Consumes: Tasks 3 and 5; `buildPlot` (`lib/plot/build.ts`, for ticks
  and domains, `xScale: 'log'`, `yLogAxis: true`), `CHROME`, the tray
  colours on `OverlapLineInput.color`.
- Produces (`charts.ts`, pure):

```ts
export type ChartId = 'mobility' | 'eta' | 'm' | 'spacing' | 'mass';
export interface ChartPoint { x: number; y: number; lo: number; hi: number;
  marker: 'dot' | 'o' | 'x' | '+'; color: string; faded: boolean;
  openUp: boolean; openDown: boolean; band: number; line: number | 'pooled' }
export interface ChartSeries { points: ChartPoint[]; curves: { x: Float64Array; y: Float64Array; color: string; opacity: number }[];
  segments: { x0: number; x1: number; y: number; color: string }[]; refLines: number[];
  yLabel: string; note: string }   // note: shown instead of axes when there is nothing to draw
export function chartSeries(id: ChartId, r: OverlapResult, inputs: OverlapInputs,
                            etaMode: 'eta' | 'Q' | 'T60'): ChartSeries;
  // pooled rendering whenever r.pooled is not null (a refused pooling leaves it null)
export function bandSpans(r: OverlapResult, focus: number | 'pooled'):
  { x0: number; x1: number; regime: Regime; band: number }[];
export function bandAt(r: OverlapResult, f: number): number | null;   // fLo ≤ f < fHi
export function logScale(domain: [number, number], length: number): (v: number) => number;
```

  What each chart draws (the spec's "Plot region", with round 2):
  - `mobility`: each line's `curveF`/`curveDb` (its colour, opacity 0.7)
    and its `yDirDb` as a segment across each band (2 px); yLabel
    `|Y| (dB)`. Pooled mode: line curves at opacity 0.25 and the pooled
    `yDirDb` segments in ink (`#1d2027`).
  - `eta`: dot = `eta` with `etaLo`–`etaHi`; o = `etaDecay` (faded when
    not trusted); + = `etaFit`. `etaMode` 'Q' plots `1/η` (interval ends
    swap), 'T60' plots `2.2/(fc·η)` s (ends swap). yLabel `η`, `Q` or
    `T60 (s)`.
  - `m`: dot = `m` (`mLo`–`mHi`; `openUp` when `mLowerBound` or `mHi`
    is Infinity); o = `mReim`; × = `nPeaks·eta·fc`; + = `nFit·eta·fc`; a
    faded dot = `mVar` in a band whose `mRoute` is not 'variance' (the
    'noise' bands of rule 6 included); a faded × where `mRoute` is not
    'peaks'. `refLines: [1]`. yLabel `m`.
  - `spacing`: the same markers as `m` for `1/n`, `1/nReim`, `1/nPeaks`,
    `1/nFit`, `1/nVar`, with interval `1/nHi`–`1/nLo` (`openDown` when
    `nHi` is Infinity). yLabel `spacing 1/n (Hz)`.
  - `mass`: dot = `M` (`MLo`–`MHi`) for each line with a finite M. When
    no line has one, `note` is one line per line, `<label>:
    <massReasonText(...)>`. yLabel `M (kg)`.
  - Every chart: log x over the result's band range (or `zoom`), log y
    for `eta`, `m`, `spacing`, `mass`, linear dB for `mobility`. Each
    mode: one colour per line (`inputs.lines[i].color`); pooled: the
    pooled line in ink, per-line points at opacity 0.25 behind.
  - Points sit at each band's `fc`.

  `OverlapChart.svelte` draws one `ChartSeries` in an SVG: frame and ticks
  from `buildPlot` (an empty-lines `PlotModel` with the domain set), band
  spans filled by `REGIME_FILL` (hatched with an SVG pattern), the
  selected band outlined (1.5 px, `CHROME.axis`), whiskers 1 px, carets
  for open ends, markers 3.5 px half-size, faded at opacity 0.3. Test ids:
  `overlap-chart-<id>`; each span `overlap-band` with `data-band`,
  `data-regime`. Pointer: click selects the band at the pointer (and the
  line of the nearest marker, which becomes `focus`); drag across x sets
  `zoom` for all charts; double-click clears `zoom`. Not in undo history.

  `OverlapView.svelte` props `{ overlap; controller; onsavefile; notify }`:
  the five charts stacked, sharing x, each with a header (title, save
  button added in Task 10); the η header has the η | Q | T60 toggle
  (`overlap-eta-mode-<eta|Q|T60>`); a regime key (the six names with
  their fills) under the mobility chart; the readout (`overlap-readout`):
  line 1 `readoutLine(...)` for `selected`, line 2 that band's reason,
  then "line: <label>" with ‹ › to move between lines (and 'pooled'),
  and the `overlap-show-evidence` button (wired in Task 9). Before any
  result: "Calc to estimate η, m and the mode spacing band by band".

- [ ] **Step 1: Write the failing tests** (`charts.test.ts`, hand-built
  results): `bandAt` at an edge (fLo in, fHi out); `bandSpans` takes the
  focus line's regimes, and the pooled line's for 'pooled'; `m` series:
  a lower-bound band gives `openUp` true; a 'noise' band from rule 6 with
  a finite `mVar` gives one faded dot and no headline dot; a 'separate'
  band gives a solid ×; `spacing` swaps the interval ends; `eta` in 'Q'
  mode gives `1/η` with swapped ends, in 'T60' `2.2/(fc·η)`; `mass`
  with no finite M gives the `note` with `massReasonText` for each line;
  `logScale` maps the domain ends to 0 and `length`.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd webui && npx vitest run tests/overlap/charts.test.ts)`
Expected: FAIL.

- [ ] **Step 3: Implement** `charts.ts`, the two components and the App
  branch.

- [ ] **Step 4: Run the tests and the check, then look at it**

Run: `(cd webui && npx vitest run && npm run check)`
Expected: PASS; 0/0. Controller check in the Browser pane (`webui-dev`,
5174), `/?fixture=3ch&overlap=1`: Calc, the five charts, the band
shading, click a band and read the readout, drag-zoom and double-click
reset, the η | Q | T60 toggle, light and dark theme, with a screenshot
of the visible charts (layered SVG claims are checked on screenshots in
this repo).

- [ ] **Step 5: Commit**

```bash
git add webui/src/lib/overlap/charts.ts webui/src/components/overlap webui/src/App.svelte webui/tests/overlap/charts.test.ts
git commit -m "feat(webui): overlap charts, band shading and readout"
```

### Task 8: The `@engine` spec, a fixture and the pyodide timings

**Files:**
- Create: `dev/overlap/make_app_fixtures.py`,
  `webui/tests/fixtures/overlap_point.dvma` (its output, committed),
  `webui/e2e/overlap.spec.ts`,
  `dev/2026-12-xx-overlap-app-round.md` (dated the day it is written)

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `make_app_fixtures.py`: writes `webui/tests/fixtures/overlap_point.dvma`,
    one TF-only set named `synthetic point`, from
    `synthetic_frf(0.02, 0.02, (0, 4500), 1.0, mass=2.0,
    rng=np.random.default_rng(7))`, units `['(m/s)/N']`, no time data.
    With `--big DIR` it also writes `DIR/overlap_big.dvma`: three point
    lines on one 262 144-bin axis (`df` 0.2 Hz, seeds 1-3, same n and η).
    `DIR` must be outside the repo (the script refuses a path inside it).
  - `overlap.spec.ts`:
    - a plain describe (no engine): `/` has no Overlap stage button;
      `/?overlap=1` has one, after Fit.
    - `test.describe('@engine', …)` with `test.setTimeout(240_000)`: open
      `/?overlap=1`, load `overlap_point.dvma` the way
      `e2e/analysis.spec.ts` loads a fixture, click the Overlap stage,
      click `overlap-calc`; expect the five `overlap-chart-*` (timeout
      200 000 ms for the first engine boot); at least one `overlap-band`
      with `data-regime` 'statistical' or 'undecided' and one 'separate';
      click a band that is neither 'empty' nor 'noise': `overlap-readout`
      contains `Hz` and a regime name; switch Kind to transfer and wait
      for the live recompute: the mass chart shows `not a point FRF`.
    - a timing test, skipped unless `OVERLAP_TIMING_FIXTURE` is set: load
      that file, Calc, and log the wall time from click to charts, and of
      one evidence open (after Task 9; skip that part until then).

- [ ] **Step 1: Generate the fixture**

Run: `python dev/overlap/make_app_fixtures.py && ls -la webui/tests/fixtures/overlap_point.dvma`
Expected: one file, under 200 KB.

- [ ] **Step 2: Write the spec and run it against a fresh build**

Run: `lsof -iTCP:4173; (cd webui && npx playwright test e2e/overlap.spec.ts)`
Expected: nothing on 4173 before the run; PASS (the timing test skipped).

- [ ] **Step 3: Measure the pyodide budgets**

Run: `python dev/overlap/make_app_fixtures.py --big "$TMPDIR/overlap-timing" && (cd webui && OVERLAP_TIMING_FIXTURE="$TMPDIR/overlap-timing/overlap_big.dvma" npx playwright test e2e/overlap.spec.ts -g timing)`
Expected: the logged times. Also time one 4501-bin line (the committed
fixture). Write both, with the budgets (5 s and 1 s), into the round
doc's Timings section. A miss is reported, not hidden; do not change a
budget.

- [ ] **Step 4: Commit**

```bash
git add dev/overlap/make_app_fixtures.py webui/tests/fixtures/overlap_point.dvma webui/e2e/overlap.spec.ts dev/2026-12-*-overlap-app-round.md
git commit -m "test(webui): overlap @engine spec, synthetic fixture, pyodide timings"
```

### Task 9: The band evidence view

**Files:**
- Create: `webui/src/lib/overlap/evidence.ts`,
  `webui/src/components/overlap/OverlapEvidence.svelte`
- Modify: `webui/src/components/overlap/OverlapView.svelte` (the button,
  the view below the charts), `webui/e2e/overlap.spec.ts`
- Test: `webui/tests/overlap/evidence.test.ts`

**Interfaces:**
- Consumes: Task 3's `OverlapEvidence`, Task 5's `loadEvidence`.
- Produces (`evidence.ts`, pure):

```ts
export type EvidencePanel = 'correlation' | 'curve' | 'peaks';
export function evidenceShown(e: OverlapEvidence): boolean;    // false for 'empty' and 'noise'
export function correlationCaption(e: OverlapEvidence, eta: number): string;
  // 'half-width <fmtNum(wHz)> Hz = <round(hwBins)> bins → η <fmtNum(eta)> (table-corrected)'
  // ('(raw)' instead of '(table-corrected)' for an 'under-resolved' band)
export function curveCaption(e: OverlapEvidence): string;
  // 'r <fmtNum(stat)> → m <fmtNum(m)> (<mLo>–<mHi>)', or '… → m ≥ <m> (lower bound: r is on the flat part)'
export function peaksCaption(e: OverlapEvidence, expected: number): string;
  // '<peaks.length> peaks counted, <round(expected)> expected at this m' (expected = n·B, NaN → first part only)
export function stepBand(r: OverlapResult, k: number, dir: -1 | 1): number;  // clamps at the ends
```

  - The view (`overlap-evidence`) opens below the charts for `selected`,
    with ‹ › (`overlap-evidence-prev`, `-next`) moving the band (and
    loading its evidence) and × (`overlap-evidence-close`).
  - Panels (`overlap-evidence-correlation`, `-curve`, `-peaks`), each a
    small chart with `buildPlot` ticks:
    1. correlation: `rho` points against `lagsHz`, `rhoFit` as a line,
       the half-width marked by a vertical dashed line at `wHz`; the
       caption.
    2. calibration curve: x log `mGrid`, y `r`; the 16–84 % band between
       `lo` and `hi` filled, `med` solid, `others` faint (opacity 0.3,
       labelled by spacing); a horizontal line at `stat`; a vertical line
       at `m` with its interval shaded; the caption.
    3. peaks: `magDb` against `f`, counted peaks ticked, `fitFn` marked
       +; the caption.
  - When `evidenceShown` is false, the view shows the band's reason in
    place of the panels; prev/next still work. `evidenceBusy` shows
    "loading…"; `evidenceError` shows the message.

- [ ] **Step 1: Write the failing tests** (`evidence.test.ts`): each
  caption's exact text for a normal band, an under-resolved band, a
  lower-bound band and NaN expected; `evidenceShown` for all six regimes;
  `stepBand` clamps at both ends.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd webui && npx vitest run tests/overlap/evidence.test.ts)`
Expected: FAIL.

- [ ] **Step 3: Implement** the module, the component and the wiring.
  Extend the `@engine` test: after clicking a non-empty band, click
  `overlap-show-evidence` and expect the three panels; click
  `overlap-evidence-next` until a band's regime is 'empty' or 'noise'
  (if the fixture has one) and expect the reason text in place of the
  panels. Fill in the timing test's evidence part and record it in the
  round doc.

- [ ] **Step 4: Run the tests, the check and the spec**

Run: `(cd webui && npx vitest run && npm run check && npx playwright test e2e/overlap.spec.ts)`
Expected: PASS; 0/0.

- [ ] **Step 5: Commit**

```bash
git add webui/src/lib/overlap/evidence.ts webui/src/components/overlap webui/tests/overlap/evidence.test.ts webui/e2e/overlap.spec.ts dev/2026-12-*-overlap-app-round.md
git commit -m "feat(webui): overlap band evidence view"
```

### Task 10: Saves — figures, evidence figures, CSV, Save Figure

**Files:**
- Modify: `webui/src/lib/export/printFigure.ts` (`FigureKind`,
  `FIGURE_ASPECTS`, `PrintPane`, `printFigureSvg`'s pane count and
  shares, `layoutPane` for spans and the new markers)
- Modify: `webui/src/lib/plot/build.ts` (`PlotLine.marker` union)
- Create: `webui/src/lib/export/overlapFigure.ts`
- Modify: `webui/src/components/overlap/OverlapView.svelte`,
  `webui/src/components/overlap/OverlapEvidence.svelte` (save buttons),
  `webui/src/App.svelte` (`saveFigure`'s stage branch; pass the
  damping panel's `onsavefile` to the view)
- Test: `webui/tests/export/printFigure.test.ts` (extend; create if
  absent), `webui/tests/export/overlapFigure.test.ts`,
  `webui/e2e/overlap.spec.ts`

**Interfaces:**
- Consumes: Task 7's `chartSeries` and `bandSpans` (screen and print
  draw the same series), Task 9's `evidence.ts`, `figureOptions`,
  `figureBytes`, `figureNotes`, `figureSaveError`, `figureTargets`.
- Produces:
  - `FigureKind` gains `'stack'`; `FIGURE_ASPECTS.stack = 4 / 5`.
    `printFigureSvg` takes 2 to 6 panes for 'stack', equal shares, and
    throws `printFigureSvg: kind 'stack' takes 2 to 6 panes, got <n>`
    otherwise. As for Bode, the panes share margins and only the last
    prints x numbers and the x label.
  - `PrintPane.spans?: { x0: number; x1: number; color: string; opacity:
    number; hatch: boolean }[]`: filled rects over the frame's full
    height, in x data units through the pane's x mapping (log aware),
    clipped to the frame, drawn before the gridlines, each with
    `data-role="span"`.
  - `PlotLine.marker` becomes `'x' | 'o' | 'dot' | '+'`: 'dot' a filled
    circle of radius 2.2 pt, '+' two 0.7 pt strokes of half-size 2.2 pt.
    The screen still ignores `marker`.
  - `overlapFigure.ts`:

```ts
export function overlapChartFigure(id: ChartId, r: OverlapResult, inputs: OverlapInputs,
  etaMode: 'eta' | 'Q' | 'T60', focus: number | 'pooled',
  widthMm: number): PrintFigureInput | null;     // one 'default' pane; null when the chart has only a note
export function overlapStackFigure(...same but no id...): PrintFigureInput;
  // 'stack': mobility, eta, m, spacing, and mass when any line has a mass
export function overlapEvidenceFigure(panel: EvidencePanel, e: OverlapEvidence,
  eta: number, expected: number, widthMm: number): PrintFigureInput | null;
```

    Whiskers are two-point `PlotLine`s (width 0.75); an open end runs to
    the pane's y range edge; spans from `bandSpans` with `REGIME_FILL`;
    a legend with the line labels (`'best'`), and in pooled mode the
    pooled line first.
  - Save buttons: `overlap-save-<chartId>` in each chart header,
    `overlap-save-evidence-<panel>` in each panel, `overlap-save-csv` in
    the view's header. File names `overlap-<chartId>_<stamp>.<fmt>`,
    `overlap-evidence-<panel>-band<k>_<stamp>.<fmt>`,
    `overlap-bands_<stamp>.csv`, with the stamp the damping panel uses;
    the same `onsavefile`, `figureNotes`/`notify` and `figureSaveError`
    flow as `DampingPanel.saveChart`.
  - `App.saveFigure`: when `$activeStage === 'overlap'` and a result
    exists, it saves `overlapStackFigure(...)` through its usual name
    prompt and `figureTargets` loop; with no result it says "Calc the
    overlap first".

- [ ] **Step 1: Write the failing tests.** `printFigure.test.ts`: a
  five-pane 'stack' gives five frames with equal heights and the same
  left and right edges, x numbers only on the last; one pane with 'stack'
  throws the exact message; a pane with two spans on a log x axis gives
  two `data-role="span"` rects inside its frame at the right x; 'dot' and
  '+' markers appear in the SVG. `overlapFigure.test.ts`: the stack has 4
  panes when no line has a mass and 5 when one has; a chart whose series
  has only a `note` gives null; the m chart's open end reaches the pane's
  y range top; the evidence curve figure has the 16–84 % band as a line
  pair and the read-off lines.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd webui && npx vitest run tests/export)`
Expected: FAIL for the new tests, the existing export tests still PASS.

- [ ] **Step 3: Implement** the renderer changes, `overlapFigure.ts`, the
  buttons and the App branch. Extend the `@engine` test: `overlap-save-csv`
  produces a download (`page.waitForEvent('download')`) whose first line
  starts `# pydvma overlap` and whose second is the column header.

- [ ] **Step 4: Run everything, then look at a saved figure**

Run: `(cd webui && npx vitest run && npm run check && npx playwright test e2e/overlap.spec.ts e2e/export.spec.ts)`
Expected: PASS; 0/0; the existing figure specs unchanged. Controller
check: save the stack as PNG and PDF from the dev server and open both.

- [ ] **Step 5: Commit**

```bash
git add webui/src/lib/export webui/src/lib/plot/build.ts webui/src/components/overlap webui/src/App.svelte webui/tests/export webui/e2e/overlap.spec.ts
git commit -m "feat(webui): overlap figures, evidence figures, band CSV and Save Figure"
```

### Task 11: Docs, TODO and the stop

**Files:**
- Create: `docs/web-logger/overlap.md`, `docs/api/overlap.md`
- Modify: `TODO.md` ("Overlap core follow-ups": the app items),
  `dev/2026-12-xx-overlap-app-round.md`

**Interfaces:**
- Produces:
  - `docs/web-logger/overlap.md`: what the stage is for; how to open it
    (`?overlap=1` until unhidden); the card's controls; the five charts
    and their markers (● headline, ○ band decay / Re+Im, × peak count,
    + fitted modes, faded = a route the band's regime does not use,
    caret = an open interval); the six regimes with their display names,
    fills and what each means (from the `pydvma.overlap` module
    docstring); the readout; the evidence view; saves; the limits found
    in validation, stated plainly (noise without a time record or
    coherence, the beam-type miss of finding 1(b), 'undecided' at small
    R, masses hidden beyond ×4 and the low masses of 'separate' bands
    near m ≈ 1, the kind flag); the literature (the spec's References).
    No data file names; examples use the synthetic fixture.
  - `docs/api/overlap.md`: a short intro (experimental) and
    `::: pydvma.overlap` with `options: members:` listing
    `estimate_overlap`, `evidence`, `line_mobility`, `looks_like_impulse`,
    `motion_per_newton`, `synthetic_frf`, `OverlapResult`, `LineResult`.
  - Neither page in `mkdocs.yml`'s nav.
  - The round doc: what landed per task, the timings, every decision
    taken during the round, and what was checked by eye.

- [ ] **Step 1: Write the pages and build the docs**

Run: `python -m mkdocs build --strict`
Expected: success (an INFO line about pages not in the nav is fine; no
WARNING).

- [ ] **Step 2: Full gate**

Run: `python -m pytest -q -m "not hardware" && (cd webui && npm run check && npx vitest run && npx playwright test)`
Expected: all PASS; record the counts in the round doc.

- [ ] **Step 3: Commit**

```bash
git add docs/web-logger/overlap.md docs/api/overlap.md TODO.md dev/2026-12-*-overlap-app-round.md
git commit -m "docs(overlap): web logger and API pages (out of the nav until unhide)"
```

- [ ] **Step 4: STOP.** Hand the app to Tore with the round doc. Do not
  start Task 12.

### Task 12: Unhide (only on Tore's yes)

**Files:**
- Modify: `webui/src/lib/stores/stages.ts` (drop `flag` from the Overlap
  entry; keep the mechanism), `mkdocs.yml` (Web Logger: `- Overlap &
  Damping: web-logger/overlap.md` after Modal Fitting; API: `- Modal
  Overlap: api/overlap.md` after Modal Analysis), `CHANGELOG.md`
  (`## Unreleased` entry), `webui/e2e/overlap.spec.ts` (the no-flag test
  now expects the tab), `docs/web-logger/overlap.md` (drop the
  `?overlap=1` paragraph)
- Only if Tore agrees: `pydvma/overlap.py` drops "Experimental" and
  `pydvma/__init__.py` exports it.

- [ ] **Step 1:** make the changes; run the full gate as Task 11 Step 2
  and `python -m mkdocs build --strict`.
- [ ] **Step 2:** commit (`feat(webui): unhide the Overlap stage`).
