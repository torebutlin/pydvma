# Modal overlap, damping and density from a measured FRF — design

2026-12-04. Tore's ask: a tool that estimates **modal overlap, damping, and,
where the data allow, modal density and mass** from a measured frequency
response, band by band. It should be built with careful UX design and
careful algorithms. Tore chose a **stage of its own** in the web app (option A
below), with the Python core built and checked on real data before any UI is
built on it.

The method is the band-averaged statistical reading of an FRF used in
statistical energy analysis and room acoustics. The repo cites only the
published literature (references at the end). It names no person or
project as the source of the idea.

## Why

Two uses, in this order:

1. **Checking the estimators on measured FRFs.** Each estimate comes from a
   different statistic of the same FRF. On real data they can disagree, and
   the disagreement is information. So the tool must show each route's
   estimate *and the evidence behind it*, not one blended number.
2. **A general feature-extraction tool.** Anyone with an FRF gets:
   - the loss factor η(f);
   - the overlap m(f);
   - the mean mode spacing 1/n(f);
   - the effective mass M(f), when the FRF is a calibrated point
     measurement;
   - an honest label on every band saying whether the statistics mean
     anything there.

## Goals

- Per-band estimates of η, m, n (and so the spacing 1/n), and M, each with a
  confidence interval and a named route:
  - η from the correlation width;
  - m from the fluctuation variance;
  - m from the variance of Re Y and Im Y together, as a consistency check
    on the first route (it is not an independent estimate; see Route 3);
  - n from a peak count;
  - M from Re⟨Y⟩.
- A **regime label per band** ("statistical", "separate peaks", "empty",
  "noise") that decides which routes are reported and which are greyed, with
  the reason in words.
- Two validation references, both chosen by Tore:
  - **A. Fitted modes.** Where the Fit stage has fitted modes, their count
    and 2ζ are plotted as a reference. Their modal constants *suggest* the
    shape constant α, as a diagnostic that is never applied.
  - **B. Several FRFs of one structure.** For example, the 12 hammer FRFs
    of the 4C6 plate. The tool runs on each FRF and on all of them pooled.
    The spread across FRFs is shown, and in Python the across-FRF
    (ensemble) statistic is compared with the along-frequency one.
- One Python core (`pydvma/overlap.py`), shared by notebooks, the native
  engine and the browser engine.
- Works on every FRF pydvma loads today: `.dvma`, legacy `.npy`, and the
  `.mat` admittances, including files with no time record and no coherence.

## Non-goals (this round)

- **Room-acoustics extras.** The volume check n = 4πVf²/c³ and a dedicated
  T60 workflow are out of scope. But nothing may assume a structure. A
  room's FRF is a transfer FRF, and the correlation and transfer-variance
  routes must work on it. The η chart offers a T60 reading (below) because
  it costs almost nothing.
- **Saving overlap results** into `.dvma`. Results recompute from the FRF.
  Settings last for the session only.
- An ensemble-vs-frequency comparison **in the app**. It lives in the Python
  validation report this round.
- A sliding-band (continuous) estimator, MIMO, editing bands by dragging,
  and choosing which bands to compute by hand.

## Anti-goals (it fails if it does these, even if it "works")

- **A confident number where the data can't support one.** The 4C6 spike
  gave m = 14 in a 40 Hz band with no mode in it. Every value must carry its
  regime and its interval, and a greyed value must say why.
- **Silently applying constants fitted from a handful of modes.** Six to
  twenty modes cannot pin down a fourth moment.
- **Naming a student or project anywhere in the repo**: code, docstrings,
  docs, plans, commit messages, CHANGELOG, TODO.md.
- New dependencies. numpy and scipy only.
- A slow UI. A typical FRF must compute in under 1 s natively and in a few
  seconds in pyodide (budgets below).

## Approaches considered

- **A. A stage of its own, after Fit (chosen by Tore).** The stage shows
  stacked charts sharing one frequency axis, with an evidence view per band.
  - It has room for every output.
  - It can show several FRFs side by side, and the evidence a validation
    needs.
  - Room acoustics can be added later.
  - Cost: one more tab, and the most new UI.
- **B. A docked panel in the Fit stage**, like the damping panel in
  Sonogram.
  - It reuses a proven pattern and puts the results beside the fitted
    modes.
  - Rejected: the column is about 190 px wide, and the evidence view, the
    point of the first use, has nowhere to go except over the main plot.
- **C. Python only this round.** This survives as milestone 1 of A: the
  core plus a validation report on Tore's lab data, reviewed before any UI
  is built.
- Also dropped: extending the TF card (already crowded), and placing the
  tool under Sonogram (no FRF shown there).

## Definitions and conventions

- f in Hz throughout. ω = 2πf.
- **Modal density** n: modes per Hz. **Mean spacing** = 1/n, in Hz.
- **Loss factor** η = 2ζ. The half-power bandwidth of a mode is ηf.
- **Overlap** m = n·η·f: the number of modes within one half-power
  bandwidth.
- **Mobility** Y. Every FRF is converted to mobility before any statistic:
  - Y = H/(iω) for 'acc';
  - Y = H for 'vel';
  - Y = iωH for 'dsp'.

  The conversion is skipped (and noted) in the 0 Hz bin.
- **Point FRF**: drive and response at the same point and in the same
  direction. Then every modal constant is positive and Re Y > 0 at every
  frequency. **Transfer FRF**: anything else. Room FRFs are transfer FRFs.
- **Bands**: the IEC ladders from `pydvma.acoustics.band_table`: octave,
  or third-octave as the default. They span `f_range`, which
  defaults to [the first bin with ≥ 3 half-power widths of resolution,
  0.45·fs].

## The core: `pydvma/overlap.py`

### Public API (my call on names; the builder may refine them)

```python
result = dvma.overlap.estimate_overlap(
    tf_data,                  # TfData, or a list of (TfData, channel) lines
    channel=0,
    measurement_type='acc',   # 'acc' | 'vel' | 'dsp'
    frf_kind='auto',          # 'auto' | 'point' | 'transfer'
    bands='third-octave',
    f_range=None,
    spacing='wl',             # 'wl' (irregular, GOE; default) | 'random' (Poisson) | 'even'
    alpha=3.0,                # mode-shape kurtosis; 3 = Gaussian shapes
    band_decay=False,         # route 5 (cross-check); off by default for cost
    pooled=False,             # several lines: per-line results, plus pooled when True
    modal_data=None,          # optional ModalData: fitted-mode reference (route A)
    with_evidence=False,      # per-band evidence arrays (the app asks per band)
)
```

- It returns an `OverlapResult`: a plain-data object of per-band arrays,
  JSON-friendly through `engine._arr`. Contents:
  - per band: `fc`, `f_lo`, `f_hi`, `n_bins`, `regime` (str), `reason`
    (str);
  - each estimate with lo/hi: `eta_corr`, `eta_decay`, `m_var`,
    `m_reim`, `n_var`, `n_peaks`, `n_reim`, `M`;
  - per band: `Y_dir` (the complex band mean), `hw_bins`, `relvar`,
    `snr_db`;
  - per line: the detected kind and its evidence (fraction of Re Y > 0);
  - when `modal_data` is given: `n_fit`, `eta_fit` and the α diagnostic
    (`alpha_fit`, with a bootstrap interval and the mode count);
  - pooled arrays when `pooled`.
- `evidence(result, band_index)`, or `with_evidence=True`, returns the
  arrays the app's evidence view draws:
  - the autocorrelation lags, values and fitted curve;
  - the calibration curve with the band's reading;
  - the band's |Y| with its peak indices;
  - the fitted modes in the band.
- `synthetic_frf(n, eta, f_range, df, spacing, alpha, kind, rng)` is public.
  It is the generator the calibration tables, the tests and the docs
  examples all use. It must be one function, so the tables and the
  estimator can never drift apart.

### Shared preprocessing, identical in the estimator and in the table generator

1. **Convert to mobility.** Use `calibration` factors as displayed, so the
   mass is in real units. Every other route is scale-free.
2. **Direct field.** Y_dir(f) is a *sliding Hann-weighted average* of
   complex Y over a constant-percentage window as wide as the band
   (Woodhouse & Langley 2012, Eq 7). The reverberant part is
   Y_rev = Y − Y_dir. For |Y|², use the same sliding average ⟨|Y|²⟩(f).
   - Implement it in O(N), for example by resampling onto a log-f grid and
     convolving there, or by cumulative sums of Hann-weighted terms.
   - A 262 144-bin FRF (the beam set) must stay inside the budget.
3. **Band rows**: the bins inside [f_lo, f_hi). Any band under 32 bins is
   'empty' with reason "too few bins".

### Route 1: damping from the correlation width (any FRF, no calibration)

- x = |Y|²/⟨|Y|²⟩ − 1 over the band.
- The normalised autocorrelation of x over lags of 1…L bins. Lag 0 is
  excluded, because noise piles up there.
- Fit ρ(Δf) = 1/(1 + (Δf/w)²).
- For both isolated and overlapping modes, w ≈ ηf:
  - For an isolated mode, |Y|² is a Lorentzian of half-width ηf/2, and its
    autocorrelation is a Lorentzian of twice that.
  - At high overlap, |ρ_Y|² has the same form.
- η_corr = w / f_c, corrected for finite-band and detrending bias with the
  calibration table (below).
- Also report the half-width in bins, `hw_bins` = w/Δf. It is the
  resolution guard.
- **Under 3 bins** (`hw_bins` < 3) the band is 'under-resolved' (regime
  gate below). η_corr is still shown, hollow, with no table correction,
  because the tables only cover resolved widths. It is labelled "near the
  resolution limit". The 4C6 low modes sit here: a ~0.5 Hz half-power
  width on 0.33 Hz bins.
- References: Schroeder (1962) for rooms. Spike result: the 247 Hz 4C6 mode
  gave η ≈ 0.002, matching its fitted 2ζ, at 2–3 bins.

### Route 2: overlap from the fluctuation size (no calibration, no modal constants)

- **Point FRF**: r = Var(Re Y)/⟨Re Y⟩² over the band (W&L Eqs 17–19).
- **Transfer FRF**: r = Var(|Y|²)/⟨|Y|²⟩².
- Closed forms exist, but they are wrong at finite band width. Measured
  in the spike, for a point FRF with Gaussian shapes, C = r·πm was:

  | Spacing model | C, measured | Theory |
  |---|---|---|
  | Irregular (GOE) | about 1.8 | α − 1 = 2 |
  | Random (Poisson) | about 2.7 | α = 3 |
  | Even | about 1.7 | |

  For a transfer FRF the measured (r − 1)·πm was about 3, against a
  theory of 9, and it loses sensitivity by m ≈ 3.
- So **m is read off a simulated calibration curve, not a formula** (next
  section).
- **The default spacing model is W&L's irregular (GOE) spacing** (Tore's
  decision), with "random" and "even" as per-structure overrides.
- α defaults to 3 (Gaussian shapes) and can be typed in. Tore decided that
  the α suggested by the fitted modes is shown beside the field and never
  applied.

### The calibration tables (shipped, never computed at run time)

- Dimensionless parameters: m, and R = band width / (ηf), the band's
  half-power widths per band (R = n_bins/hw_bins).
- The expected mode count in a band is N = m·R. Together m and R fix both
  the number of independent samples and the number of modes.
- For each FRF kind (point or transfer) and each spacing model, the tables
  hold:
  - median, 16th and 84th percentiles of r;
  - median, 16th and 84th percentiles of w_est/w_true;
  - for point FRFs, the same three percentiles of the Re+Im statistic
    (Route 3);
  - on a grid of m (about 0.1–30, log) × R (about 5–2000, log).
- No resolution axis (my call). The tables are generated at a comfortable
  resolution (≥ 4 bins per half-power width). A test checks that the
  readings do not change materially from 3 bins upward. Below 3 bins the
  band is 'under-resolved' and the tables are not used.
- Generation:
  - Monte Carlo through `synthetic_frf` + the *same* preprocessing and
    statistics code.
  - GOE spacing: eigenvalues of GOE matrices, unfolded to uniform density.
  - Even spacing: a jittered picket fence. Random spacing: Poisson.
- α enters by **analytic rescaling** around the Gaussian table: the leading
  term of r − (its m→∞ limit) scales with α − 1 (GOE) or α (Poisson).
  - The table carries the finite-band bias. α carries the shape
    statistics.
  - Tests must check that the rescaling holds for sin·sin shapes (point
    α = 9/4) to within the table's own spread. If it does not, add a shapes
    axis instead (the builder's call, reported).
- Inversion:
  - Interpolate the median curve at the band's R. Solve r_median(m) = r for
    m. The 16/84 curves give the interval.
  - η and m are coupled through R, so iterate: η → R → m → η correction.
    Two or three passes are expected. Stop at 5 and flag.
- When r falls in the flat part of the curve, the band reports "m ≥ m_lim",
  a lower bound, instead of a value. The flat part is where the interval
  reaches the m → ∞ asymptote. This is the usual case for a transfer FRF
  above m ≈ 3.
- Storage: a generated Python module `pydvma/_overlap_tables.py`, holding
  plain lists. It is pure Python, so the browser engine wheel carries it
  with no package-data work.
  - The generator is `dev/overlap/make_tables.py`: seeded, deterministic,
    with a CLI that rebuilds the module.
  - The module records `ESTIMATOR_VERSION`. `overlap.py` asserts it matches
    its own, and a test pins that.
  - Any change to preprocessing or statistics bumps the version and
    regenerates the tables.

### Route 3: overlap from Re Y and Im Y together (point FRF only, a consistency check)

- W&L Eqs 10 and 16 combine (n in modes per Hz) to

  m = 2K·(Re⟨Y⟩)² / (π·⟨|Y_rev|²⟩),

  in which η cancels.
- The builder check worked this through against the paper. When Re and
  Im of Y_rev have equal variance, ⟨|Y_rev|²⟩ = 2·Var(Re Y), and this is
  Route 2 with K standing in for the variance constant. It is consistent
  when K = α − 1 for irregular spacing and K = α for random spacing (W&L:
  K runs from 3 at low overlap to 2 at high).
- So it is **not an independent route, and K is not a user setting** (my
  call):
  - K follows the spacing model and α.
  - The statistic s = ⟨|Y_rev|²⟩/(Re⟨Y⟩)² is calibrated through the same
    tables as Route 2, using its own percentile columns.
  - m_reim and n_reim = m_reim/(η_corr·f) are drawn as ○ "Re+Im variance".
- What it checks: that Im Y fluctuates as much as Re Y. That holds only
  when the direct field is well estimated and the FRF is clean. A gap
  between ● and ○ therefore points at the data or the direct-field
  window, not at the model.
- A fixed K = 2 would make the two routes disagree by up to 1.5× whenever
  random spacing or α ≠ 3 is chosen. That gap would be manufactured, and
  readers would take it for real evidence.

### Route 4: peak count (low overlap, any FRF)

- Count prominent maxima of |Y| in the band, with a prominence relative to
  the local ⟨|Y|²⟩. n_peaks = count/band width.
- It is valid where peaks are separate (m ≲ 0.5).
- Above that, maxima merge and it is a lower bound. Schroeder & Kuttruff
  (1962) give the spacing of maxima at high overlap. It is shown as a
  dashed "≥" there.

### Route 5: damping from the band decay (any FRF, on request)

- **Off by default** (my call). It costs about 6 ms per band per line for
  the filters alone: around 0.5 s on the beam set before any decay fits.
  The stage card's ⋯ section has a "band decay" tick. The validation
  report always runs it.

- The impulse response is the inverse real FFT of H. The FRFs pydvma loads
  are one-sided from 0 to fs/2.
- Run the existing `analysis.calculate_damping_by_band` on it, with its
  noise-floor cut and trust flags, so this needs no new decay code. Then
  η_decay = 2.2/(f·T60).
- This is close to W&L's own damping method: short-time spectra of the
  impulse response. Untrusted values (flags) are shown hollow and greyed.

### Mass (calibrated point FRF only)

- M = n/(4·Re⟨Y⟩) (W&L Eq 10 in Hz). n comes from the route the regime
  selects.
- It is reported only when two things hold:
  - the line is a point FRF;
  - its displayed TF unit is a motion quantity per newton: (m/s)/N,
    (m/s²)/N or m/N.
- Otherwise the M chart says why it is empty, for example "set the TF unit
  in Calibrate to get a mass".

### Point or transfer, and the measured-as type

- On the band range, the fraction of bins with Re Y > 0 decides the kind:
  - fraction ≥ 0.9 → point;
  - fraction ≤ 0.1 → point with reversed polarity: warn and negate;
  - otherwise → transfer.

  The 0.9 threshold is provisional, to be tuned in the validation report.
  On the lab data every calibrated admittance is at 1.00; the 4C6 lines
  that look like point FRFs sit at 0.84–0.96.
- It is a hint, not proof, because H12 between close points can pass. The
  UI says "looks like a point FRF".
- A point FRF also reveals how it was measured:
  - Re H one-signed → 'vel';
  - Im H > 0 → 'acc';
  - Im H < 0 → 'dsp'.

  The tool *suggests* this. It applies it only when the type control is on
  "auto" (below).

### The regime gate, per band (in this order)

1. **noise**, amber, with no estimates. Either of these makes a band noise:
   - When the FRF's set has linked time data from an impulse capture: the
     response noise floor, measured from the record's tail with the
     existing decay-floor code and divided by the force spectrum, lies
     within 10 dB of the band's ⟨|Y|²⟩.
   - When the FRF has averaged coherence: the band median is below 0.8.
     A single-frame coherence of exactly 1 is ignored.
2. **under-resolved**, hatched: `hw_bins` < 3.
   - η_corr is shown hollow and uncorrected, and n comes from the peak
     count, as for separate peaks.
   - The variance routes are not used.
   - Some FRFs have no time record and no averaged coherence, like the
     `.mat` admittances. There, a high band of noise also has a 1–2 bin
     correlation width, so the reason reads "under-resolved, or noise (no
     time record or coherence to tell)".
3. **empty**, grey: fewer than 2 counted peaks and no fitted modes in the
   band, or too few bins.
4. **separate peaks**: m_peaks = n_peaks·η_corr·f < 0.5. n comes from the
   peak count (and the fit, if present). The variance route is shown faded,
   with "not used: peaks are separate".
5. **statistical**: otherwise. n comes from the variance route. Also
   require:
   - N = m·R ≥ 5 expected modes;
   - R inside the table's domain.

   Failing either makes the band 'separate peaks' or 'empty', with the
   reason.

All thresholds are module constants, so the docs and the validation report
can quote them.

### Several FRFs (reference B)

- **each**: every line gives its own band results. The app plots them in
  the line's tray colour.
- **pooled** (lines of one kind only; refuse a point/transfer mix by name):
  per-band statistics are computed per line and combined:
  - r and ρ: means weighted by bin count;
  - the interval: a bootstrap over lines, which is itself the ensemble
    evidence.
- Python validation only: the across-line variance at fixed frequency,
  band-averaged and compared with the along-frequency variance. This tests
  the ergodicity assumption the whole method rests on.

## The app: an "Overlap" stage

### Placement and gating

- `stages.ts`: `{ id: 'overlap', label: 'Overlap', view: null, needs:
  'fitEngine' }`, inserted after Fit.
  - The label "Overlap" is my call. Tore floated "TF tools".
  - It computes in the analysis engine, so it gates like Fit.
  - `view: null` because it renders its own plot region, as Live does.
- The ribbon order becomes … TF, Fit, Overlap, Sonogram, Nonlin, Export.

### Stage card (`OverlapCard.svelte`), one row, wrapping on narrow screens

- **FRFs**: follows the visible TF lines, exactly as Fit does. The legend
  and tray tri-state choose the lines.
  - It shows "N lines" and offers **each | pooled**, with pooled disabled,
    giving the reason, when the kinds mix.
- **Kind**: auto | point | transfer. Auto shows the detected kind per line
  in a hover note.
- **Measured as**: auto | acc | vel | dsp.
  - Auto = the detected type for point FRFs, otherwise the Fit card's
    setting.
  - Picking a type here does not change the Fit card. That is my call:
    the Fit card's setting belongs to the fit.
- **Bands**: octave | 1/3 octave.
- **Spacing**: irregular (W&L) | random | even.
- **α**: a number field, default 3. When there's a fit, a hint reads
  "fitted modes suggest 2.4 (1.6–4.1, 9 modes)", with no apply button.
- Under a ⋯ "more" disclosure: `f_range`, and the **band decay** tick
  (Route 5, off).
- **Calc**, then live recompute on any change, through `createLiveCalc`.
  This is the TF card's pattern, debounced.

### Plot region (`OverlapView.svelte`)

Five charts stacked with one shared log-frequency x axis. They use the
damping panel's chart kit: `miniplot`, `axisTicks`, `CHROME`.

```
┌ |Y| dB (mobility) · ⟨Y⟩ direct field · bands shaded by regime ──┐
├ η     ● correlation   ○ band decay   × fitted modes  [η|Q|T60] ─┤
├ m     ● variance   ○ Re+Im variance   × peaks/fit   ─ m = 1     ┤
├ 1/n (Hz)  same markers                                          ┤
└ M (kg)  calibrated point FRF only, else a one-line reason       ┘
 readout: 1 kHz band · 891–1122 Hz · statistical · η 0.0098
          · m 0.90 (0.6–1.4) · spacing 11 Hz · 14 peaks / 21 expected
          · [show evidence]
```

- Band shading spans all five charts:
  - statistical: none;
  - separate peaks: faint;
  - under-resolved: hatched;
  - empty: grey;
  - noise: amber.

  Clicking any band selects it in every chart (outline) and fills the
  readout.
- Interval whiskers come from the table's 16–84 % range.
  - A lower bound draws as an upward caret.
  - Faded markers are routes the regime does not use.
- **Each** mode: one colour per line, from the tray. **Pooled**: ink
  colour, with the per-line points faint behind.
- **Zoom**: drag across any chart to zoom all five; double-click resets.
  The zoom stays out of the undo history (my call, like the axis-ticks
  grid level).
- The η chart toggles between η, Q (= 1/η) and T60 (= 2.2/(fη)). The T60
  reading is for rooms.

### Band evidence (opens below the charts; prev/next band; close)

Three panels for the selected band and line:

1. **Correlation**: ρ(Δf) points, the fitted curve, and the half-width
   marked, e.g. "half-width 9.8 Hz = 26 bins → η 0.0098 (table-corrected)".
2. **Calibration curve** (my change from the mockup's histogram):
   - r against m for the chosen spacing model: the median and the 16–84 %
     band, with the other two models faint;
   - the band's r as a horizontal line, with the m read-off and its
     interval;
   - a "lower bound" note when r sits on the flat part.

   This shows the inversion itself, which is what checking the estimator
   needs. A histogram would need model distributions shipped in the
   tables.
3. **Peaks**: the band's |Y| with counted maxima ticked and fitted modes
   marked ×, e.g. "14 peaks counted, 21 expected at this m".

A noise or empty band's evidence says why instead of drawing panels.

### Saves

- Every chart and evidence panel saves as its own print figure. They use
  the damping panel's path: a `dampingFigure.ts`-style renderer, Export
  stage options, and `onsavefile`.
- The band table saves as CSV, one row per band per line. It carries every
  estimate, its interval, the regime and the reason.
- The header's **Save Figure** on this stage saves the visible chart stack
  as one figure (my call: it is the figure people will publish).

### Engine op

- `engine.calc_overlap(...)` wraps `overlap.estimate_overlap`.
- The payload is **packed** (JSON + raw bytes, `_call_packed`). Bulk JS
  numbers must never cross into pyodide one by one (the Safari 27.2 JIT
  rule).
- It has a stale-wheel guard like `calc_damping_bands`.
- Evidence comes back per band on request (`calc_overlap_evidence`), so the
  main result stays small.
- Store: `lib/stores/overlap.ts`, fed by decoded results through the
  actions layer. Same pattern as `damping.ts`. The actions must call
  `engine.boot()` first.

## Performance budgets

- Native: under 1 s for the beam set (262 144 bins × 3 lines, third
  octaves to 20 kHz).
- pyodide: under 5 s for the same set, and under 1 s for a 4C6 line
  (4501 bins).
- Evidence for one band: under 200 ms native.

The validation report records the measured times.

## Milestones

1. **Core + tables + tests**, in Python only:
   - `overlap.py`, `_overlap_tables.py` and `dev/overlap/make_tables.py`;
   - pytest on synthetic FRFs.
2. **Validation report on Tore's lab data.**
   - `dev/overlap/validate.py` writes
     `dev/2026-12-xx-overlap-validation.md` plus figures.
   - **Tore reviews it before any UI work starts.** This is the gate he
     asked for.
3. **Engine op, store, stage card, charts**, with vitest and an `@engine`
   Playwright spec.
4. **Evidence view, saves, docs.** Docs are
   `docs/web-logger/overlap.md` (nav after Modal Fitting, added at unhide)
   and `docs/api/overlap.md`.
5. **Unhide**, on Tore's yes (see below).

## Where the work lands (Tore's decision)

**On master, hidden until Tore approves the validation.** Master is cut
into lab releases often, and every push redeploys Pages, so:

- Commits land on master in small pieces, as usual. Push only when Tore
  asks.
- The Overlap stage appears in the ribbon only with the URL flag
  `?overlap=1`, read at boot. The `@engine` Playwright spec opens the app
  with that flag. Without it the app is unchanged.
- `pydvma.overlap` is importable but marked **experimental** in its module
  docstring ("under validation; the API may change"). It is not added to
  `pydvma/__init__`'s exported names.
- The docs pages and the CHANGELOG entry wait for the unhide step. Pages
  written early stay out of the mkdocs nav, and `mkdocs build --strict`
  must still pass.
- A lab release cut in the meantime ships the hidden code unannounced.
  That is accepted.
- **Milestone 5, unhide** (on Tore's yes, after milestone 4):
  - remove the flag;
  - add the nav entries and the CHANGELOG `## Unreleased` entry;
  - drop "experimental" if he agrees.

## Tests and acceptance

**Synthetic, in pytest:**

- Across m = 0.3–10 (point) and 0.3–3 (transfer), R = 10–1000, with the
  matching spacing model selected:
  - median η_corr within ±15 % of the truth;
  - the m interval covers the truth in ≥ 70 % of bands;
  - m_reim agrees with m_var within their intervals (the consistency
    Route 3 exists to check), in the matching model and at α = 9/4.
- Wrong-model runs (e.g. data with random spacing read as W&L) are reported
  as an expected bias. They are not failures.
- Separate tests cover:
  - mobility conversion for each type;
  - point and transfer detection;
  - polarity flip;
  - the regime gate per branch;
  - the mass on a calibrated synthetic point FRF of known M;
  - the pooled bootstrap;
  - `ESTIMATOR_VERSION` against the tables;
  - table regeneration reproducing the shipped module within tolerance (a
    small-grid smoke test, not the full run).

**Lab data**, in the validation report, untracked under `data/` (never
committed):

- **3C6** (few modes) and **4C6** (12 hammer FRFs, mixed):
  - correlation η against fitted 2ζ within a factor of 1.5, in bands
    holding fitted modes. Under-resolved bands are reported in a separate
    column: that shows whether the 3-bin threshold sits in the right
    place. The fits come from `data/4c6_examples_problems/`
    (ModalData present), or from fitting the clear low peaks in the script;
  - each vs pooled;
  - the ensemble-vs-frequency check.
- **Beam** (many modes, low overlap, three columns, column 2 a point
  FRF): mostly 'separate peaks'. The peak count should track the
  spacing.
- **Brake**:
  - disc: low overlap;
  - pin: mixed. The `*_variation` sets are a real perturbed ensemble, and
    H22 is a point mobility.
  - Bands above about 2 kHz should come out as noise.
- **Instrument admittances and the ruler** in the instrument-admittance
  folder under the untracked `data/lab data/`:
  - calibrated point admittances (velocity, Re > 0 at 1.00); the ruler's
    column 9 is a point FRF;
  - m(f), spacing and mass should land within a factor of 2 of the trends
    in Woodhouse & Langley (2012), from a local copy of the paper. Factor
    2 is the paper's own stated agreement.
- Every noise band in these files is flagged, not reported.

**App:**

- vitest:
  - store decoding;
  - regime colours and greying text;
  - readout formatting;
  - CSV columns;
  - the pooled-mix refusal message.
- Playwright `@engine`:
  - load a TF fixture, open Overlap, Calc;
  - five charts present, bands shaded;
  - click a band: the readout fills;
  - open the evidence: three panels;
  - save CSV.
  - Specs run from `webui/` only.

## Constraints the builder must respect

- **No student or project name anywhere.** Cite the literature below.
- numpy/scipy only.
- Docstrings on every public name, griffe-strict (one parameter per Args
  line, returns in prose). Hardware-free, so everything runs on the Mac.
- Rebuild the engine wheel (`npm run vendor:wheels`) after any change to
  `overlap.py`, `_overlap_tables.py` or `engine.py`. The browser never sees
  Python changes until then.
  - NB this checkout's `webui/public/pypi` is stale today. The dev app
    fails to boot its engine with "BadZipFile", so run `vendor:wheels`
    before any engine work here.
- The two new `pydvma/*.py` files change the count the release notes quote
  (27 → 29). `scripts/verify_release.py` already globs, so it needs no
  change.
- Gate on `npm run check` (the app tsconfig), vitest, pytest, and
  `mkdocs build --strict`.

## Left to the builder

- the detrend implementation (within the O(N) rule);
- the lag range L;
- peak prominence;
- table grid densities and Monte Carlo trial counts (enough for stable 16/84
  curves; report the spread);
- chart heights and colours within `CHROME`/palette;
- the exact `OverlapResult` field names.

Each of these is reported in the round doc.

## References

- J. Woodhouse and R. S. Langley (2012). Interpreting the input admittance
  of violins and guitars. *Acta Acustica united with Acustica* 98, 611–628.
  Eqs 7, 10, 16–20. The direct field, the conductance and the Re/Im
  variance relation, and the GOE variance (α − 1)/(πm).
- M. R. Schroeder (1962). Frequency-correlation functions of frequency
  responses in rooms. *J. Acoust. Soc. Am.* 34, 1819–1823.
- M. R. Schroeder and K. H. Kuttruff (1962). On frequency response curves in
  rooms. *J. Acoust. Soc. Am.* 34, 76–80. The spacing of maxima.
- R. H. Lyon (1969). Statistical analysis of power injection and response in
  structures and rooms. *J. Acoust. Soc. Am.* 45, 545–565.
- R. S. Langley and A. W. M. Brown (2004). The ensemble statistics of the
  energy of a random system subjected to harmonic excitation. *J. Sound
  Vib.* 275, 823–846.

The builder checks each citation's details against the source before it goes
into a docstring.
