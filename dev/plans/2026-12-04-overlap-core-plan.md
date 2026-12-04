# Overlap tool — core and validation (plan 1 of 2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Python core that estimates loss factor, modal overlap,
mode spacing and mass, band by band, from a measured FRF. Check it on
synthetic data and on Tore's lab data, and stop for his review.

**Architecture:**
- Five private modules sit behind one public module, `pydvma/overlap.py`:
  - a simulator;
  - the shared per-band statistics;
  - calibration-table lookup and generation;
  - the generated tables;
  - the public API.
- The estimator and the table generator call the SAME statistics function,
  so a table always describes the estimator that reads it.
- A dev script turns the lab data into a validation report.

**Tech Stack:** Python 3, numpy, scipy (no new dependencies), pytest.

**Spec:** `dev/plans/2026-12-04-overlap-tool-design.md` (approved
2026-12-04). Read it first. This plan covers its milestones 1 and 2.

**Scope:**
- This plan ends at milestone 2's gate. **After Task 12, STOP and hand the
  validation report to Tore.** Do not start any web-app work.
- Plan 2 (engine op, stage, charts, evidence view, saves, docs, unhide) is
  written after his review, so it can use what the validation shows.

## Decisions this plan makes beyond the spec

- The core is five modules, not two, so each has one job and its own
  tests. `scripts/verify_release.py` globs `pydvma/*.py`, so it needs no
  change.
- `synthetic_frf` takes `shapes='gaussian'|'sin'` (α = 3 or 9/4), not an
  arbitrary α: those are the two shape statistics the spec names.
- Table generation lives in `pydvma/_overlap_calib.generate_tables`, where
  tests can reach it. `dev/overlap/make_tables.py` is a thin CLI around it.
- Cells with m·R > `N_MAX_MODES = 3000` are not simulated (too slow). They
  copy the largest simulated R for the same m and are listed in
  `tables['filled']` (Task 4).
- There is no `with_evidence` flag. `evidence(result, band_index)` is the
  one path to the evidence data.
- `measurement_type='auto'` exists in the Python API. The app's card will
  show the suggestion instead (plan 2).

## Global Constraints

- **No student or project name anywhere**: code, docstrings, tests,
  dev scripts, the report, commit messages. Cite the literature in the spec's
  References.
- numpy and scipy only. matplotlib is allowed in `dev/overlap/validate.py`
  alone (pydvma already depends on it).
- `pydvma.overlap` is **experimental**:
  - Its module docstring says "Experimental: under validation; the API may
    change."
  - It is NOT added to `pydvma/__init__.py`'s exported names.
  - No mkdocs page and no CHANGELOG entry in this plan.
- Docstrings on every public name, griffe-strict: one parameter per `Args:`
  line, and the return described in prose ("Returns …").
- Commit small, to master. Never push (Tore pushes). Never `git stash` or
  `git reset`.
- Every commit message ends with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Never commit anything under `data/` (`data/lab data/` and
  `data/4c6_examples_problems/` are untracked on purpose).
- Run tests with `python -m pytest` from the repo root. The suite must stay
  green: `python -m pytest -q -m "not hardware"`.
- Units: f in Hz, ω = 2πf, η = 2ζ. n is modes per Hz. m = n·η·f.
- Mobility conversion:
  - Y = H/(iω) for 'acc';
  - Y = H for 'vel';
  - Y = iωH for 'dsp';
  - the 0 Hz bin becomes NaN for 'acc' and is excluded everywhere.
- Shipped module constants (in `pydvma/overlap.py`, quoted by the report):

  ```
  MIN_BAND_BINS = 32
  UNDER_RESOLVED_BINS = 3.0
  NOISE_MARGIN_DB = 10.0
  COHERENCE_MIN = 0.8
  POINT_FRACTION = 0.9
  SEPARATE_M = 0.5
  MIN_EXPECTED_MODES = 5
  MIN_PEAKS = 2
  MAX_ITER = 5
  BOOTSTRAP_DRAWS = 500
  T60_ETA = 3*ln(10)/π   (η = T60_ETA / (f·T60))
  ```

## Review Focus

These are the five inputs most likely to bite a user that no route test
covers. Each has a test in the task that owns the code.

1. **A non-uniform or partly invalid frequency axis.** Examples: a BLA
   TfData (excited bins only), or NaN/zero bins in a `.mat` file. Expected:
   NaN/inf bins are dropped from every statistic, and a non-uniform axis is
   refused with "needs a uniform frequency axis". (Task 6)
2. **A short or coarse FRF where every band is empty or under-resolved**,
   e.g. the 3C6 2 s noise TF (0.5 Hz bins). Expected: a result whose every
   band carries a regime and a reason, and no exception. (Task 6)
3. **Pooled lines with different frequency axes** (two files, different Δf).
   Expected: `ValueError` naming the lines. "each" still works. (Task 9)
4. **Unit strings written by pydvma and the app.** These are recognised for
   mass: `m/s/N`, `(m/s)/N`, `(m/s²)/N`, `(m/s2)/N`, `(m/s^2)/N`, `m/N`,
   `(g)/N`, `g/N` (g → ×9.80665).
   - `V/V`, `None` and `(m/s²)/V` give no mass, with a reason.
   - A unit whose motion contradicts the measured-as type gives no mass,
     with a reason that names both. (Task 7)
5. **A point FRF read with the wrong measured-as type**, e.g. velocity data
   read as 'acc'. Expected: the line is not classed as point under the
   wrong type, and `suggested_type` names the right one. With
   `measurement_type='auto'` the right one is used. (Task 2 and Task 6)

## File structure

| File | Responsibility |
|---|---|
| `pydvma/_overlap_sim.py` | Natural frequencies (3 spacing models), modal constants (2 shape models), `synthetic_frf` |
| `pydvma/_overlap_stats.py` | `ESTIMATOR_VERSION`; mobility conversion; sliding Hann direct field; kind detection; per-band statistics (r, s, correlation width, peaks) |
| `pydvma/_overlap_calib.py` | Table generation (`generate_tables`), lookup, α rescaling, inversion of m and the η bias |
| `pydvma/_overlap_tables.py` | GENERATED data module (never hand-edited) |
| `pydvma/overlap.py` | Public API: constants, `LineResult`, `OverlapResult`, `estimate_overlap`, `evidence`, re-exported `synthetic_frf` |
| `dev/overlap/make_tables.py` | Thin CLI around `generate_tables` that writes `_overlap_tables.py` |
| `dev/overlap/validate.py` | Lab-data validation report and figures |
| `tests/test_overlap_sim.py`, `test_overlap_stats.py`, `test_overlap_calib.py`, `test_overlap.py`, `test_overlap_acceptance.py` | Tests |

---

### Task 1: Synthetic FRF generator

**Files:**
- Create: `pydvma/_overlap_sim.py`
- Test: `tests/test_overlap_sim.py`

**Interfaces:**
- Produces:
  - `SPACINGS = ('wl', 'random', 'even')`;
  - `SHAPES = ('gaussian', 'sin')`;
  - `EVEN_JITTER = 0.1`;
  - `natural_frequencies(n: float, f_lo: float, f_hi: float, spacing: str, rng: np.random.Generator) -> np.ndarray`
    returns sorted Hz with mean density n per Hz;
  - `modal_constants(count: int, kind: str, shapes: str, rng) -> np.ndarray`
    returns real constants. Point: u², with mean 1 in expectation.
    Transfer: u·v, with u and v independent;
  - `synthetic_frf(n: float, eta: float, f_range: tuple[float, float], df: float, *, spacing='wl', shapes='gaussian', kind='point', mass=1.0, margin=0.25, rng=None) -> tuple[np.ndarray, np.ndarray]`
    returns `(f, Y)`, the mobility in (m/s)/N on
    `f = arange(f_lo, f_hi, df)`.

- [ ] **Step 1: Write the failing tests**

```python
import numpy as np, pytest
from pydvma import _overlap_sim as sim

@pytest.mark.parametrize('spacing', sim.SPACINGS)
def test_mean_density(spacing):
    fn = sim.natural_frequencies(0.5, 1000.0, 9000.0, spacing, np.random.default_rng(1))
    assert len(fn) == pytest.approx(0.5 * 8000, rel=0.03)
    assert np.all(np.diff(fn) >= 0) and fn.min() >= 1000 and fn.max() <= 9000

def test_wl_spacing_repels_random_does_not():
    rng = np.random.default_rng(2)
    s_wl = np.diff(sim.natural_frequencies(1.0, 0, 4000, 'wl', rng))
    s_rd = np.diff(sim.natural_frequencies(1.0, 0, 4000, 'random', rng))
    assert np.mean(s_wl < 0.1) < 0.01      # GOE: P(s<0.1) ~ 0.4 %
    assert np.mean(s_rd < 0.1) > 0.07      # Poisson: ~9.5 %

@pytest.mark.parametrize('shapes,alpha', [('gaussian', 3.0), ('sin', 2.25)])
def test_point_constants_kurtosis(shapes, alpha):
    A = sim.modal_constants(200_000, 'point', shapes, np.random.default_rng(3))
    assert np.all(A >= 0)
    assert np.mean(A) == pytest.approx(1.0, rel=0.02)
    assert np.mean(A**2) / np.mean(A)**2 == pytest.approx(alpha, rel=0.03)

def test_point_frf_conductance_matches_wl_eq10():
    # W&L Eq 10 in Hz: Re<Y> = n / (4 M)
    f, Y = sim.synthetic_frf(0.2, 0.02, (2000, 6000), 0.5, mass=2.0,
                             rng=np.random.default_rng(4))
    assert np.all(Y.real > 0)
    assert np.mean(Y.real) == pytest.approx(0.2 / (4 * 2.0), rel=0.08)

def test_transfer_frf_has_both_signs_and_is_reproducible():
    a = sim.synthetic_frf(0.2, 0.02, (2000, 3000), 0.5, kind='transfer',
                          rng=np.random.default_rng(5))[1]
    b = sim.synthetic_frf(0.2, 0.02, (2000, 3000), 0.5, kind='transfer',
                          rng=np.random.default_rng(5))[1]
    assert np.array_equal(a, b)
    assert 0.2 < np.mean(a.real > 0) < 0.8
```

- [ ] **Step 2: Run `python -m pytest tests/test_overlap_sim.py -q`.** Expected: FAIL, ModuleNotFoundError.

- [ ] **Step 3: Implement `pydvma/_overlap_sim.py`.**
  - **'wl' spacing (GOE):** eigenvalues of the Dumitriu–Edelman β = 1
    tridiagonal model, via `scipy.linalg.eigvalsh_tridiagonal`:
    - diagonal N(0, 2);
    - off-diagonal χ with β·(N−k) degrees of freedom;
    - scale by 1/√2.
  - Keep the central 50 % of the spectrum, and unfold with the semicircle
    CDF (radius √(2N)) to unit mean spacing. Stitch independent blocks
    until the range is covered, so the cost stays O(N) per block.
  - **'random'**: uniform order statistics.
  - **'even'**: a picket fence with ±`EVEN_JITTER` uniform jitter.
  - Scale every sequence to density n.
  - **Shapes:** 'gaussian' u ~ N(0, 1); 'sin' u = 2·sin θ·sin ψ with θ, ψ
    uniform, so E u² = 1 and E u⁴ = 9/4.
  - **FRF:** generate modes over `[f_lo·(1−margin), f_hi·(1+margin)]` and
    evaluate Y(ω) = Σ (A_n/mass)·iω/(ω_n² − ω² + i·η·ω_n·ω), in chunks of
    modes to bound memory.
  - The module docstring cites Woodhouse & Langley (2012) for Eq 10 and
    says the GOE model is the "irregular structure" spacing.

- [ ] **Step 4: Run `python -m pytest tests/test_overlap_sim.py -q`.** Expected: 8 passed.

- [ ] **Step 5: Commit** `feat(overlap): synthetic FRFs with GOE, Poisson and even spacing`.

---

### Task 2: Mobility, direct field, kind detection

**Files:**
- Create: `pydvma/_overlap_stats.py`
- Test: `tests/test_overlap_stats.py`

**Interfaces:**
- Produces:
  - `ESTIMATOR_VERSION = '1'`;
  - `to_mobility(f: np.ndarray, H: np.ndarray, measurement_type: str) -> np.ndarray`;
  - `sliding_hann_mean(f: np.ndarray, y: np.ndarray, ratio: float, i0: int, i1: int) -> np.ndarray`
    gives the Hann-weighted mean of `y` over `[f/√ratio, f·√ratio]` for
    rows `i0:i1`. It may use rows outside `i0:i1` and truncates at the
    data ends. `y` is real or complex;
  - `detect_kind(Y: np.ndarray) -> tuple[str, float]` returns
    `('point' | 'point-reversed' | 'transfer', fraction of Re Y > 0)` over
    the finite bins given;
  - `suggest_measurement_type(H: np.ndarray) -> str | None` returns
    'vel' / 'acc' / 'dsp' when Re H, Im H > 0 or Im H < 0 respectively
    holds on ≥ 0.9 of the finite bins, else None.

- [ ] **Step 1: Write the failing tests**

```python
import numpy as np, pytest, time
from pydvma import _overlap_stats as st
from pydvma._overlap_sim import synthetic_frf

def test_to_mobility_each_type():
    f = np.array([0.0, 10.0, 20.0]); w = 2*np.pi*f
    Y = np.array([np.nan, 1+2j, 3-1j])
    assert np.allclose(st.to_mobility(f, Y, 'vel')[1:], Y[1:])
    assert np.allclose(st.to_mobility(f, 1j*w*Y, 'acc')[1:], Y[1:])
    assert np.allclose(st.to_mobility(f, Y/(1j*w), 'dsp')[1:], Y[1:])
    assert np.isnan(st.to_mobility(f, Y, 'acc')[0])

def test_sliding_mean_of_constant_and_power_law():
    f = np.arange(1, 20001, 0.5)
    assert np.allclose(st.sliding_hann_mean(f, np.full(f.size, 3+1j), 2**(1/3), 0, f.size), 3+1j)
    y = f**-1.0
    m = st.sliding_hann_mean(f, y, 2**(1/3), 1000, 30000)
    assert np.allclose(m, y[1000:30000], rtol=0.02)   # smooth trend preserved

def test_sliding_mean_is_linear_time():
    f = np.arange(262_144) * 0.19 + 0.19
    y = np.random.default_rng(0).standard_normal(f.size) + 1.0
    t = time.perf_counter(); st.sliding_hann_mean(f, y, 2**(1/3), 0, f.size)
    assert time.perf_counter() - t < 0.5

def test_detect_kind():
    f, Y = synthetic_frf(0.2, 0.02, (2000, 4000), 0.5, rng=np.random.default_rng(1))
    assert st.detect_kind(Y) == ('point', pytest.approx(1.0))
    assert st.detect_kind(-Y)[0] == 'point-reversed'
    f, Yt = synthetic_frf(0.2, 0.02, (2000, 4000), 0.5, kind='transfer',
                          rng=np.random.default_rng(1))
    assert st.detect_kind(Yt)[0] == 'transfer'

def test_suggest_measurement_type_from_point_frf():   # Review Focus 5
    f, Y = synthetic_frf(0.2, 0.02, (2000, 4000), 0.5, rng=np.random.default_rng(1))
    w = 2*np.pi*f
    assert st.suggest_measurement_type(Y) == 'vel'
    assert st.suggest_measurement_type(1j*w*Y) == 'acc'
    assert st.suggest_measurement_type(Y/(1j*w)) == 'dsp'
    assert st.detect_kind(st.to_mobility(f, Y, 'acc'))[0] == 'transfer'
```

- [ ] **Step 2: Run `python -m pytest tests/test_overlap_stats.py -q`.** Expected: FAIL, ModuleNotFoundError.

- [ ] **Step 3: Implement.**

`sliding_hann_mean` must be O(N), using local cumulative sums. Work out the
input span the rows need, `[f[i0]/√ratio, f[i1−1]·√ratio]`. Within it, with
u = ln f and W = ln ratio, the Hann weight
w = ½ + ½cos(2π(u_k − u)/W) on |u_k − u| < W/2. Then:

```
num(u) = ½ Σ y_k + ½ Re[e^{-i2πu/W} Σ y_k e^{i2πu_k/W}]      (complex y: apply to y, not Re)
den(u) = ½ Σ 1   + ½ Re[e^{-i2πu/W} Σ e^{i2πu_k/W}]
```

- Each Σ runs over the window, using `searchsorted` edges and differences
  of cumulative sums.
- Keep the cumulative sums local to that span, never global. A global
  cumsum loses the small values at low f to cancellation.
- For complex y, split it as `num_re + 1j·num_im`, computing the real and
  imaginary parts separately with the formula above.

`detect_kind` thresholds:
- fraction ≥ `0.9` → 'point';
- fraction ≤ `0.1` → 'point-reversed';
- otherwise 'transfer'.

Write them as `_POINT_FRACTION = 0.9`. `overlap.POINT_FRACTION` re-exports
it.

- [ ] **Step 4: Run `python -m pytest tests/test_overlap_stats.py -q`.** Expected: 5 passed.

- [ ] **Step 5: Commit** `feat(overlap): mobility, sliding direct field, point-FRF detection`.

---

### Task 3: Per-band statistics

**Files:**
- Modify: `pydvma/_overlap_stats.py`
- Test: `tests/test_overlap_stats.py`

**Interfaces:**
- Consumes: Task 2.
- Produces:
  - `@dataclass BandStats` with fields:
    - `n_bins: int`;
    - `r: float`: point Var(Re Y)/⟨Re Y⟩², transfer Var|Y|²/⟨|Y|²⟩²;
    - `s: float`: point ⟨|Y_rev|²⟩/(Re⟨Y⟩)², NaN for transfer;
    - `w_hz: float`, `hw_bins: float`;
    - `lags_hz: np.ndarray`, `rho: np.ndarray`, `rho_fit: np.ndarray`;
    - `Y_dir: complex`: the band mean of the sliding direct field;
    - `y2_mean: float`;
    - `peaks: np.ndarray`: indices into the band rows.
  - `band_statistics(f: np.ndarray, Y: np.ndarray, i0: int, i1: int, ratio: float, kind: str) -> BandStats`.

  Exact definitions, with D = sliding complex mean of Y and P = sliding
  mean of |Y|², both from `sliding_hann_mean` with the band's `ratio`:
  - point: `r = mean((Re Y − Re D)²) / mean(Re D)²` and
    `s = mean(|Y − D|²) / mean(Re D)²`;
  - transfer: `r = mean((|Y|² − P)²) / mean(P)²`;
  - correlation: x = |Y|²/P − 1, and `w_hz` from the fit below.

- [ ] **Step 1: Write the failing tests**

```python
from pydvma._overlap_stats import band_statistics

def _rows(f, lo, hi):
    return int(np.searchsorted(f, lo)), int(np.searchsorted(f, hi))

def test_correlation_width_isolated_and_overlapping():
    for n, eta in [(0.02, 0.004), (0.25, 0.02)]:     # m = n·η·f ≈ 0.24 and 15 at 3 kHz
        f, Y = synthetic_frf(n, eta, (2000, 4500), 0.5, rng=np.random.default_rng(7))
        i0, i1 = _rows(f, 2673, 3367)                 # third octave at 3 kHz
        b = band_statistics(f, Y, i0, i1, 2**(1/3), 'point')
        assert b.w_hz == pytest.approx(eta * 3000, rel=0.25)
        assert b.hw_bins == pytest.approx(b.w_hz / 0.5)

def test_point_variance_follows_wl_at_moderate_overlap():
    rs = []
    for seed in range(20):
        f, Y = synthetic_frf(0.1, 0.01, (2000, 4500), 1.0, rng=np.random.default_rng(seed))
        i0, i1 = _rows(f, 2673, 3367)
        rs.append(band_statistics(f, Y, i0, i1, 2**(1/3), 'point').r)
    m = 0.1 * 0.01 * 3000                             # 3.0
    assert np.median(rs) * np.pi * m == pytest.approx(1.8, rel=0.3)   # spike: C ≈ 1.8 (GOE, Gaussian)

def test_transfer_variance_tends_to_one():
    f, Y = synthetic_frf(1.0, 0.005, (2000, 4500), 0.5, kind='transfer',
                         rng=np.random.default_rng(8))   # m = 15, R ≈ 46
    i0, i1 = _rows(f, 2673, 3367)
    b = band_statistics(f, Y, i0, i1, 2**(1/3), 'transfer')
    assert b.r == pytest.approx(1.0, abs=0.3) and np.isnan(b.s)

def test_peaks_counted_at_low_overlap():
    f, Y = synthetic_frf(0.02, 0.002, (2000, 4500), 0.25, spacing='even',
                         rng=np.random.default_rng(9))
    i0, i1 = _rows(f, 2673, 3367)
    b = band_statistics(f, Y, i0, i1, 2**(1/3), 'point')
    assert len(b.peaks) == pytest.approx(0.02 * 694, abs=2)
```

- [ ] **Step 2: Run `python -m pytest tests/test_overlap_stats.py -q`.** Expected: the 4 new tests FAIL (ImportError).

- [ ] **Step 3: Implement `band_statistics`.**
  - Drop non-finite bins first.
  - **Autocorrelation:** biased, by FFT, over lags 1…L, with
    L = min(n_bins // 4, max(10, 10·w₀/Δf)). w₀ is the first lag where
    ρ < 0.5.
  - **Lorentzian fit:** fit a·/(1 + (Δf/w)²) with a free amplitude by
    `scipy.optimize.least_squares`, starting at w₀. Lag 0 is never used.
  - **Peaks:** `scipy.signal.find_peaks` on |Y|, with the prominence
    threshold relative to √P. The builder picks it, and the report states
    it.

- [ ] **Step 4: Run `python -m pytest tests/test_overlap_stats.py -q`.** Expected: 9 passed.

- [ ] **Step 5: Commit** `feat(overlap): per-band statistics — variance, correlation width, peaks`.

---

### Task 4: Calibration lookup and table generation

**Files:**
- Create: `pydvma/_overlap_calib.py`, `dev/overlap/make_tables.py`
- Test: `tests/test_overlap_calib.py`

**Interfaces:**
- Consumes: `synthetic_frf` (Task 1); `band_statistics`, `ESTIMATOR_VERSION` (Tasks 2–3).
- Produces:
  - `BAND_RATIOS = {'octave': 2.0, 'third-octave': 2**(1/3)}`;
  - `HW_GEN = 6.0`: bins per half-power width in generation;
  - `generate_tables(m_grid, R_grid, *, kinds=('point','transfer'), spacings=SPACINGS, bands=('octave','third-octave'), trials: int, seed: int, workers: int = 1) -> dict`.
    The dict holds keys `'version'`, `'m_grid'`, `'R_grid'`, `'trials'`,
    `'seed'`, and `'tables'`. `'tables'` maps
    `'<kind>|<spacing>|<bands>'` to a dict with `'r'`, `'s'` and `'w'`.
    Each is a list of three m×R nested lists, for the quantiles 16, 50
    and 84. 'w' holds w_est/w_true. `'s'` is all-NaN for transfer.
  - `write_module(tables: dict, path: str) -> None` writes
    `_overlap_tables.py` as plain literals.
  - `load_tables(tables: dict | None = None) -> dict`. None loads
    `pydvma._overlap_tables`. It raises `RuntimeError` naming both
    versions when `tables['version'] != ESTIMATOR_VERSION`.
  - `alpha_scale(alpha: float, spacing: str) -> float` = g(α)/g(3), with
    g(α) = α − 1 for 'wl' and 'even' and α for 'random'.
  - `@dataclass MInversion(m: float, lo: float, hi: float, lower_bound: bool, in_domain: bool)`.
  - `invert_m(stat: float, R: float, *, which: str, kind: str, spacing: str, bands: str, alpha: float = 3.0, tables: dict | None = None) -> MInversion`.
    `which` is 'r' or 's'.
  - `eta_bias(m: float, R: float, *, kind: str, spacing: str, bands: str, tables: dict | None = None) -> tuple[float, float, float]`
    returns the (16, 50, 84) percentiles of w_est/w_true.

Generation, per cell (kind, spacing, bands, m, R):
- f_c = 1000. The band edges are f_c·ratio^∓½.
- η = (f_hi − f_lo)/(R·f_c). n = m/(η·f_c). Δf = η·f_c/HW_GEN.
- Simulate with `synthetic_frf(n, η, (f_lo·0.7, f_hi·1.3), Δf, spacing, 'gaussian', kind)`.
- Take `band_statistics` on the band rows, `trials` times.
- Store the quantiles of r, s and w_hz/(η·f_c).
- Seeds: `seed + hash of the cell` via `np.random.SeedSequence`, so the
  result is identical for any `workers`.
- Cells with m·R > `N_MAX_MODES = 3000` (a module constant) are not
  simulated. They copy the largest simulated R for the same m, and
  `[m_index, R_index]` is appended to `tables['filled']`. `load_tables`
  treats a missing `'filled'` as empty.

Inversion:
1. Interpolate each quantile curve in log R at the band's R, after the α
   rescale. Below, r_∞ is the curve's value at the largest m.
2. Rescale each tabulated value: r_α = r_∞ + (r_tab − r_∞)·alpha_scale(α).
3. Solve median(m) = stat by monotone interpolation in log m. The lo/hi
   values come from the 84/16 curves: a larger stat means a smaller m.
4. `lower_bound`: stat lies inside the 16–84 range of the largest-m
   cell, i.e. on the flat part. Then m = lo = the smallest m whose 84-%
   curve contains stat, and hi = inf.
5. `in_domain` is False when R lies outside R_grid. Clamp to the edge
   and report it.

- [ ] **Step 1: Write the failing tests**

```python
import math, numpy as np, pytest
from pydvma import _overlap_calib as cal
from pydvma._overlap_stats import ESTIMATOR_VERSION

def _fake(r_of_m):   # analytic table: r = r_of_m(m), spread ±10 %, independent of R
    mg = list(np.geomspace(0.1, 30, 13)); Rg = [5.0, 50.0, 500.0]
    row = lambda q: [[r_of_m(m) * q] * len(Rg) for m in mg]
    tab = {'r': [row(0.9), row(1.0), row(1.1)], 's': [row(0.9), row(1.0), row(1.1)],
           'w': [row(0.95), row(1.0), row(1.05)]}
    return {'version': ESTIMATOR_VERSION, 'm_grid': mg, 'R_grid': Rg, 'trials': 1, 'seed': 0,
            'tables': {f'{k}|{s}|{b}': tab for k in ('point', 'transfer')
                       for s in ('wl', 'random', 'even') for b in ('octave', 'third-octave')}}

def test_invert_recovers_m_on_analytic_curve():
    t = _fake(lambda m: 2.0 / (math.pi * m) + 0.01)
    inv = cal.invert_m(2.0 / (math.pi * 1.5) + 0.01, 50.0, which='r', kind='point',
                       spacing='wl', bands='third-octave', tables=t)
    assert inv.m == pytest.approx(1.5, rel=0.02) and inv.lo < 1.5 < inv.hi
    assert not inv.lower_bound and inv.in_domain

def test_flat_part_is_a_lower_bound():
    t = _fake(lambda m: 1.0 + 0.5 / m)
    inv = cal.invert_m(1.0 + 0.5 / 30, 50.0, which='r', kind='transfer', spacing='wl',
                       bands='octave', tables=t)
    assert inv.lower_bound and math.isinf(inv.hi)

def test_alpha_scale():
    assert cal.alpha_scale(3.0, 'wl') == 1.0
    assert cal.alpha_scale(2.25, 'wl') == pytest.approx(1.25 / 2)
    assert cal.alpha_scale(2.25, 'random') == pytest.approx(0.75)

def test_version_mismatch_raises():
    t = _fake(lambda m: 1 / m); t['version'] = 'old'
    with pytest.raises(RuntimeError, match='old'):
        cal.load_tables(t)

def test_generate_smoke_grid_is_deterministic_and_worker_independent():
    kw = dict(kinds=('point',), spacings=('wl',), bands=('third-octave',), trials=4, seed=11)
    a = cal.generate_tables([0.5, 2.0], [10.0, 40.0], workers=1, **kw)
    b = cal.generate_tables([0.5, 2.0], [10.0, 40.0], workers=2, **kw)
    assert a['tables'] == b['tables']
    med = np.array(a['tables']['point|wl|third-octave']['r'][1])
    assert med[0, 0] > med[1, 0]                      # r falls as m rises
```

- [ ] **Step 2: Run `python -m pytest tests/test_overlap_calib.py -q`.** Expected: FAIL, ModuleNotFoundError.

- [ ] **Step 3: Implement `_overlap_calib.py`.** Then write `dev/overlap/make_tables.py`:
  - flags `--smoke` (the grid above), `--full`, `--workers N` (default
    `os.cpu_count()`), `--out` (default `pydvma/_overlap_tables.py`);
  - it prints the elapsed time and the trial count;
  - use multiprocessing with a `__main__` guard (macOS spawn re-imports
    the script).

- [ ] **Step 4: Run `python -m pytest tests/test_overlap_calib.py -q`.** Expected: 5 passed.

- [ ] **Step 5: Commit** `feat(overlap): calibration-table generation and m inversion`.

---

### Task 5: Generate and ship the calibration tables

**Files:**
- Create: `pydvma/_overlap_tables.py` (generated)
- Modify: `tests/test_overlap_calib.py`

**Interfaces:**
- Consumes: Task 4.
- Produces: the shipped module, loaded by `load_tables()`. Its grids are
  `M_GRID`, the m values (13–17 log-spaced from 0.1 to 30), and
  `R_GRID`, the R values (8–10 log-spaced from 5 to 1000).

- [ ] **Step 1: Write the failing tests**

```python
def test_shipped_tables_load_and_match_estimator():
    t = cal.load_tables()
    assert t['version'] == ESTIMATOR_VERSION
    assert t['m_grid'][0] <= 0.1 and t['m_grid'][-1] >= 30
    assert t['R_grid'][0] <= 5 and t['R_grid'][-1] >= 1000
    assert len(t['tables']) == 12

def test_shipped_median_r_is_monotone_in_m():
    t = cal.load_tables()
    for key, tab in t['tables'].items():
        med = np.array(tab['r'][1])
        assert np.all(np.diff(med, axis=0) <= 0.05 * med[:-1]), key
```

- [ ] **Step 2: Run them.** Expected: FAIL, no module `pydvma._overlap_tables`.

- [ ] **Step 3: Run the full generation in the background.**

```bash
python dev/overlap/make_tables.py --full --workers 8
```

- **Budget:** under 2 hours on the Mac. Cells with m·R > 4000 modes may cap
  the trials (record how many). Choose the trial count so that two
  independent half-runs (`--seed 1` and `--seed 2`, compared in a scratch
  script, not committed) agree to within 5 % on the median r in every cell
  with m ≤ 10.
- Record the trial count, the elapsed time and the half-run agreement in
  the module docstring.
- If the agreement fails, raise the trials and rerun.

- [ ] **Step 4: Run `python -m pytest tests/test_overlap_calib.py -q`.** Expected: 7 passed.

- [ ] **Step 5: Commit** `feat(overlap): shipped calibration tables (estimator v1)`, with the
  generated module.

---

### Task 6: `estimate_overlap` for one line — routes 1, 2 and 4, regimes, headline values

**Files:**
- Create: `pydvma/overlap.py`
- Test: `tests/test_overlap.py`

**Interfaces:**
- Consumes: Tasks 1–5.
- Produces:
  - The Global Constraints constants. `REGIMES = ('statistical', 'separate', 'under-resolved', 'empty', 'noise')`.
  - `@dataclass LineResult`. Every per-band field is an array of length
    `n_bands`:
    - identity and type: `label: str`, `kind: str`, `kind_fraction: float`,
      `polarity_flipped: bool`, `measurement_type: str`,
      `suggested_type: str | None`;
    - per band: `regime: list[str]`, `reason: list[str]`, `n_bins`,
      `hw_bins`;
    - η: `eta`, `eta_lo`, `eta_hi`;
    - band decay: `eta_decay`, `eta_decay_trusted`;
    - m: `m`, `m_lo`, `m_hi`, `m_lower_bound`, `m_route: list[str]`;
    - m by route: `m_var`, `m_var_lo`, `m_var_hi`, `m_reim`, `m_reim_lo`,
      `m_reim_hi`;
    - n: `n`, `n_lo`, `n_hi`, `n_route: list[str]`, `n_var`, `n_reim`,
      `n_peaks`, `peak_count`;
    - fitted modes: `n_fit`, `eta_fit`, `fit_count`;
    - mass: `M`, `M_lo`, `M_hi`, `mass_reason: str`;
    - band statistics: `Y_dir`, `r`, `s`, `snr_db`;
    - α diagnostic (scalars): `alpha_fit`, `alpha_fit_lo`, `alpha_fit_hi`,
      `alpha_fit_modes`.

    Fields not computed yet stay NaN (or '' / False); later tasks fill
    them.
  - `@dataclass OverlapResult(fc, f_lo, f_hi, bands: str, settings: dict, lines: list[LineResult], pooled: LineResult | None)`
    with `to_dict() -> dict`. NaN → None, inf → 'inf', complex →
    `[re, im]`, so the result is JSON-clean for the engine. It also keeps a
    private `_inputs` for `evidence`.
  - `estimate_overlap(tf_data, channel=0, *, measurement_type='acc', frf_kind='auto', bands='third-octave', f_range=None, spacing='wl', alpha=3.0, band_decay=False, pooled=False, modal_data=None, modal_channel=None, time_data=None) -> OverlapResult`.
    - `tf_data`: a TfData, or a list of `(TfData, channel)`.
    - `measurement_type`: 'acc' | 'vel' | 'dsp' | 'auto'. 'auto' uses
      `suggested_type` when the line looks like a point FRF, else 'acc'.
    - The TF is multiplied by `channel_cal_factors[channel]`, as
      displayed.
  - `synthetic_frf` re-exported from `_overlap_sim`.

Per band:
- Bands come from `acoustics.band_table(bands, f_lo, f_hi)`.
- The default `f_range` is [first bin ≥ 3·Δf/η₀ with η₀ = 0.001, 0.45·fs].
  fs is `2·f[-1]`.
- 'point-reversed' negates Y and sets `polarity_flipped`.
- The regime is decided in this order, first match wins:
  1. fewer than `MIN_BAND_BINS` finite bins → 'empty', "too few bins";
  2. (noise gates: Task 7);
  3. `hw_bins < UNDER_RESOLVED_BINS` → 'under-resolved', reason "near the
     resolution limit" (Task 7 extends this text);
  4. fewer than `MIN_PEAKS` peaks and no fitted modes → 'empty', "fewer
     than 2 peaks";
  5. m_peaks = n_peaks·η·f_c < `SEPARATE_M` → 'separate', "peaks are
     separate";
  6. otherwise invert, iterating at most `MAX_ITER` times:
     η → R = n_bins/hw_bins → m (`invert_m`, which='r') → η = w/(f_c·bias₅₀).
     - If it doesn't converge to 1 %, the reason gets "did not settle".
     - If N = m·R < `MIN_EXPECTED_MODES` or R is out of the domain, the
       band becomes 'separate' (peaks ≥ 2) or 'empty'.
     - Otherwise 'statistical'.
- Headline values:
  - 'statistical': m from 'variance' (`m_var`) and n = m/(η·f_c);
  - 'separate' and 'under-resolved': n from 'peaks'
    (n_peaks = count/(f_hi − f_lo), interval count ± √count) and
    m = n·η·f_c;
  - η: table-corrected except when 'under-resolved', where it is the raw
    w/f_c with lo = hi = NaN;
  - 'empty' and 'noise': all headline values NaN.
- Interval rules:
  - n: lo = m_lo/(η_hi·f), hi = m_hi/(η_lo·f);
  - a lower-bound m sets `m_lower_bound` and gives n a lower bound only.

- [ ] **Step 1: Write the failing tests**

```python
import numpy as np, pytest
from pydvma import datastructure as ds, options, overlap as ov

def _tf(f, H, units=None, cal=1.0):
    return ds.TfData(f, H[:, None], None, options.MySettings(fs=2*f[-1], channels=2),
                     units=units, channel_cal_factors=np.array([cal]))

def test_statistical_band_recovers_eta_and_m():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(1))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel')
    k = int(np.argmin(np.abs(res.fc - 3150)))
    line, m_true = res.lines[0], 0.1 * 0.01 * res.fc[k]
    assert line.regime[k] == 'statistical'
    assert line.eta[k] == pytest.approx(0.01, rel=0.25)
    assert line.m_lo[k] <= 1.3 * m_true and line.m_hi[k] >= 0.7 * m_true

def test_low_overlap_band_uses_peaks():
    f, Y = ov.synthetic_frf(0.01, 0.002, (500, 8000), 0.2, spacing='even',
                            rng=np.random.default_rng(2))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel')
    k = int(np.argmin(np.abs(res.fc - 2500)))
    line = res.lines[0]
    assert line.regime[k] == 'separate' and line.n_route[k] == 'peaks'
    assert line.n[k] == pytest.approx(0.01, rel=0.35)

def test_every_band_has_regime_and_reason_on_a_coarse_frf():          # Review Focus 2
    f, Y = ov.synthetic_frf(0.05, 0.002, (1, 1500), 0.5, rng=np.random.default_rng(3))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    assert all(g in ov.REGIMES for g in line.regime)
    assert all(line.reason[i] for i, g in enumerate(line.regime) if g != 'statistical')

def test_nonfinite_bins_dropped_and_nonuniform_axis_refused():        # Review Focus 1
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(4))
    Y[100:110] = np.nan; Y[0] = 0
    assert ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    with pytest.raises(ValueError, match='uniform frequency axis'):
        ov.estimate_overlap(_tf(f[::3] ** 1.01, Y[::3]), measurement_type='vel')

def test_auto_measurement_type_reads_velocity_data():                 # Review Focus 5
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(5))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='auto').lines[0]
    assert line.measurement_type == 'vel' and line.kind == 'point'
    wrong = ov.estimate_overlap(_tf(f, Y), measurement_type='acc').lines[0]
    assert wrong.kind == 'transfer' and wrong.suggested_type == 'vel'

def test_reversed_point_frf_is_flipped_and_json_clean():
    import json
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(6))
    res = ov.estimate_overlap(_tf(f, -Y), measurement_type='vel')
    assert res.lines[0].polarity_flipped and res.lines[0].kind == 'point'
    json.dumps(res.to_dict())
```

- [ ] **Step 2: Run `python -m pytest tests/test_overlap.py -q`.** Expected: FAIL, ModuleNotFoundError.

- [ ] **Step 3: Implement `pydvma/overlap.py`.**
  - The module docstring:
    - the experimental note;
    - the five routes, one line each;
    - the regime list;
    - the references (Woodhouse & Langley 2012; Schroeder 1962;
      Schroeder & Kuttruff 1962; Lyon 1969; Langley & Brown 2004).
  - Check the citation details against the PDF in
    `data/lab data/Jim Woodhouse/Admittance_Langley.pdf` before writing
    them.
  - A non-uniform axis is one where `np.ptp(np.diff(f)) > 1e-6·Δf`.

- [ ] **Step 4: Run `python -m pytest tests/test_overlap.py -q`.** Expected: 6 passed.

- [ ] **Step 5: Commit** `feat(overlap): estimate_overlap — correlation, variance and peak routes with regimes`.

---

### Task 7: Route 3, mass, and the noise gates

**Files:**
- Modify: `pydvma/overlap.py`
- Test: `tests/test_overlap.py`

**Interfaces:**
- Consumes: Task 6.
- Produces:
  - `m_reim`, `n_reim` (point lines in 'statistical' bands: `invert_m(s, R, which='s', …)`);
  - `M`, `M_lo`, `M_hi`, `mass_reason`;
  - `snr_db`, and the 'noise' regime;
  - `motion_per_newton(unit: str | None) -> tuple[str | None, float]`
    (public) returns ('dsp' | 'vel' | 'acc', SI scale), or (None, nan).

Mass:
- M = n/(4·Re⟨Y⟩), on the SI mobility (cal factor × unit scale). Bands
  with no n get NaN. The interval comes from n's.
- It is computed only when all of these hold:
  - the line is a point FRF;
  - the unit parses;
  - the parsed motion equals the measured-as type in use.
- Otherwise `mass_reason`:
  - "not a point FRF";
  - "set the TF unit in Calibrate to get a mass" (unit None or
    unparseable);
  - "unit says acceleration but measured as vel" (with the actual names).

Noise gates, which run before 'under-resolved':
- **Time data:** `time_data` is a TimeData, or a list aligned with the
  lines.
  - The response column is `tf_data.settings.ch_out_set[channel]` when
    present, else `channel + 1`. The input is `settings.ch_in` (default 0).
  - The noise power spectrum comes from the response's last
    `analysis.DECAY_TAIL_FRACTION` of the record, scaled to the
    full-record DFT (× N_total/N_tail).
  - noise_Y2 = noise power/|F|². Convert it to mobility exactly like Y.
  - `snr_db` = 10·log10(⟨|Y|²⟩/mean noise_Y2) per band. When
    `snr_db < NOISE_MARGIN_DB`, the band is 'noise': "within 10 dB of the
    record's noise floor".
- **Coherence:** use the line's `tf_coherence` column when it is present
  and not ≥ 0.999 everywhere. When the band median is below
  `COHERENCE_MIN`, the band is 'noise': "coherence below 0.8".
- **Under-resolved without either:** when neither gate could run, the
  'under-resolved' reason becomes "under-resolved, or noise (no time
  record or coherence to tell)".

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize('unit,expect', [
    ('m/s/N', ('vel', 1.0)), ('(m/s)/N', ('vel', 1.0)), ('(m/s²)/N', ('acc', 1.0)),
    ('(m/s2)/N', ('acc', 1.0)), ('(m/s^2)/N', ('acc', 1.0)), ('m/N', ('dsp', 1.0)),
    ('(g)/N', ('acc', 9.80665)), ('g/N', ('acc', 9.80665)),
    ('V/V', (None, None)), (None, (None, None)), ('(m/s²)/V', (None, None))])
def test_motion_per_newton(unit, expect):                              # Review Focus 4
    kind, scale = ov.motion_per_newton(unit)
    assert kind == expect[0]
    assert (np.isnan(scale) if expect[1] is None else scale == pytest.approx(expect[1]))

def test_mass_from_calibrated_point_frf():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, mass=3.0, rng=np.random.default_rng(7))
    line = ov.estimate_overlap(_tf(f, Y, units=['(m/s)/N']), measurement_type='vel').lines[0]
    ok = [i for i, g in enumerate(line.regime) if g == 'statistical']
    assert ok and np.nanmedian(line.M[ok]) == pytest.approx(3.0, rel=0.3)

def test_mass_refused_with_reasons():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(8))
    assert 'Calibrate' in ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0].mass_reason
    clash = ov.estimate_overlap(_tf(f, Y, units=['(m/s²)/N']), measurement_type='vel').lines[0]
    assert 'acceleration' in clash.mass_reason and 'vel' in clash.mass_reason

def test_reim_route_agrees_with_variance_route():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(9))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    ok = [i for i, g in enumerate(line.regime) if g == 'statistical']
    assert all(line.m_reim_lo[i] <= line.m_var_hi[i] and line.m_var_lo[i] <= line.m_reim_hi[i] for i in ok)

def test_noise_gate_from_time_record():
    from pydvma import analysis
    fs, T = 20000.0, 2.0
    N = int(fs * T); df = 1 / T
    f, Y = ov.synthetic_frf(0.05, 0.01, (df, fs / 2 + df / 2), df, rng=np.random.default_rng(14))
    h = np.fft.irfft(np.concatenate([[0], Y]), n=N) * fs       # velocity impulse response
    t = np.arange(N) / fs; w = 1e-3                             # 1 ms raised-cosine hammer pulse
    force = np.where(t < w, 0.5 * (1 - np.cos(2 * np.pi * t / w)), 0.0)
    resp = np.convolve(force, h)[:N] / fs
    resp += 1e-3 * np.abs(resp).max() * np.random.default_rng(15).standard_normal(N)
    td = ds.TimeData(t, np.column_stack([force, resp]), options.MySettings(fs=fs, channels=2))
    tf = analysis.calculate_tf(td, ch_in=0, window=None)
    res = ov.estimate_overlap(tf, measurement_type='vel', time_data=td)
    line = res.lines[0]
    k500 = int(np.argmin(np.abs(res.fc - 500)))
    assert line.regime[k500] != 'noise' and np.isfinite(line.snr_db[k500])
    assert any(g == 'noise' for g, fc in zip(line.regime, res.fc) if fc > 3000)

def test_coherence_gate_and_single_frame_coherence_ignored():
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 12000), 0.5, rng=np.random.default_rng(10))
    tf = _tf(f, Y); tf.tf_coherence = np.where(f[:, None] > 6000, 0.3, 0.99)
    res = ov.estimate_overlap(tf, measurement_type='vel')
    high = [g for g, lo in zip(res.lines[0].regime, res.f_lo) if lo > 6000]
    assert high and all(g == 'noise' for g in high)
    tf.tf_coherence = np.ones_like(tf.tf_coherence)
    assert 'noise' not in ov.estimate_overlap(tf, measurement_type='vel').lines[0].regime
```

The 1 ms pulse's spectrum has its first zero at 2 kHz, so above about
3 kHz the response is under the added noise. If the irfft scaling makes the
test's levels differ from that expectation, fix the scaling in the test.
Do not loosen the assertion.

- [ ] **Step 2: Run `python -m pytest tests/test_overlap.py -q`.** Expected: the new tests FAIL.

- [ ] **Step 3: Implement** route 3, mass, `motion_per_newton` and the two gates.

- [ ] **Step 4: Run `python -m pytest tests/test_overlap.py -q`.** Expected: all passed.

- [ ] **Step 5: Commit** `feat(overlap): Re+Im route, mass, noise gates`.

---

### Task 8: Fitted-mode reference and the α diagnostic

**Files:**
- Modify: `pydvma/overlap.py`
- Test: `tests/test_overlap.py`

**Interfaces:**
- Consumes: Task 6; `ModalData` (`M` rows `[fn, zn, an_c…, pn_c…, rk_c…, rm_c…]`,
  where `.fn`, `.zn`, `.an`, `.pn` are the summaries).
- Produces:
  - `n_fit`, `eta_fit`, `fit_count` per band;
  - `alpha_fit`, `alpha_fit_lo`, `alpha_fit_hi`, `alpha_fit_modes`.

Rules:
- `modal_channel` defaults to `channel`.
- A band counts fitted modes only when the fit spans it: f_lo ≥ min(fn)
  and f_hi ≤ max(fn). Otherwise `n_fit` is NaN.
  - n_fit = count/(f_hi − f_lo);
  - eta_fit = mean(2·zn) over the band's modes.
- Fitted modes in a band also block the 'empty' regime, per Task 6 rule 4.
- α diagnostic, over all fitted modes, with signed real constants
  c = an·cos(pn):
  - point: mean(c²)/mean(c)²;
  - transfer: √(mean(c⁴)/mean(c²)²).
  - The interval is the 16/84 percentiles of a bootstrap over modes
    (`BOOTSTRAP_DRAWS`, seeded with 0).
  - Fewer than 4 modes gives NaN.
- **Never applied**: `alpha` stays the caller's value.

- [ ] **Step 1: Write the failing tests**

```python
from pydvma import datastructure as ds

def _modal(fn, zn, an):
    md = ds.ModalData()
    for f_, z_, a_ in zip(fn, zn, an):
        md.add_mode(np.array([f_, z_, a_, 0.0, 0.0, 0.0]))
    return md

def test_fitted_reference_counts_and_damping():
    f, Y = ov.synthetic_frf(0.01, 0.002, (500, 8000), 0.2, spacing='even',
                            rng=np.random.default_rng(11))
    fn = np.arange(600, 7900, 100.0)                        # 0.01 /Hz
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel',
                              modal_data=_modal(fn, np.full(fn.size, 0.001), np.ones(fn.size)))
    line = res.lines[0]; k = int(np.argmin(np.abs(res.fc - 2500)))
    assert line.n_fit[k] == pytest.approx(0.01, rel=0.3)
    assert line.eta_fit[k] == pytest.approx(0.002)

def test_alpha_diagnostic_is_reported_not_applied():
    rng = np.random.default_rng(12); u = rng.standard_normal(400)
    md = _modal(np.linspace(600, 7900, 400), np.full(400, 0.001), u**2)
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, rng=np.random.default_rng(13))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', alpha=3.0, modal_data=md)
    line = res.lines[0]
    assert line.alpha_fit == pytest.approx(3.0, rel=0.35) and line.alpha_fit_modes == 400
    assert line.alpha_fit_lo < line.alpha_fit < line.alpha_fit_hi
    assert res.settings['alpha'] == 3.0
```

- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `python -m pytest tests/test_overlap.py -q`.** Expected: all passed.
- [ ] **Step 5: Commit** `feat(overlap): fitted-mode reference and alpha diagnostic`.

---

### Task 9: Several lines — each, pooled, and `evidence`

**Files:**
- Modify: `pydvma/overlap.py`
- Test: `tests/test_overlap.py`

**Interfaces:**
- Consumes: Tasks 6–8.
- Produces:
  - `OverlapResult.pooled`;
  - `evidence(result: OverlapResult, band_index: int, line: int | str = 0) -> dict`.
    `line='pooled'` selects the pooled result. The keys are:
    - `lags_hz`, `rho`, `rho_fit`, `w_hz`, `hw_bins`;
    - `curve`: a dict with `m_grid`, plus `med`, `lo` and `hi` for the
      chosen spacing, and `others: {spacing: med}` for the other two;
    - `stat`, `m`, `m_lo`, `m_hi`, `lower_bound`;
    - `f`, `mag_db`, `peaks` (indices into `f`), `fit_fn` (fitted fn in
      band);
    - `regime`, `reason`.

Pooled:
- Only for lines of one kind on identical frequency axes
  (`np.array_equal`).
- Otherwise `ValueError`. A mix of kinds gives "pooled needs lines of one
  kind: <labels> are point, <labels> are transfer". Different axes give
  "pooled needs one frequency axis: <label> differs".
- The statistics per band are the mean r, mean s and mean ρ curve over
  the lines. The pooled ρ is refitted for w.
- Invert as for one line with R from the pooled w.
- The interval is the 16/84 percentiles of the inverted m over a
  bootstrap of lines (`BOOTSTRAP_DRAWS`, seed 0). With fewer than 3 lines,
  use the table interval.
- The regime is the most common line regime, except that 'statistical' is
  required for a pooled m.

Labels: `test_name` or `"line <i>"`, with ` ch<k>` added for a multi-column
TfData.

- [ ] **Step 1: Write the failing tests**

```python
def _lines(n_lines, kind='transfer', seed=20):
    out = []
    for i in range(n_lines):
        f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.5, kind=kind,
                                rng=np.random.default_rng(seed + i))
        out.append((_tf(f, Y), 0))
    return out

def test_pooled_interval_narrower_than_one_line():
    res = ov.estimate_overlap(_lines(8), measurement_type='vel', pooled=True)
    k = int(np.argmin(np.abs(res.fc - 2000)))
    one = res.lines[0]; pool = res.pooled
    assert pool.regime[k] == 'statistical'
    assert (pool.m_hi[k] - pool.m_lo[k]) < (one.m_hi[k] - one.m_lo[k])

def test_pooled_refuses_mixed_kinds_and_axes():                         # Review Focus 3
    mixed = _lines(2) + _lines(1, kind='point', seed=40)
    with pytest.raises(ValueError, match='one kind'):
        ov.estimate_overlap(mixed, measurement_type='vel', pooled=True)
    f, Y = ov.synthetic_frf(0.1, 0.01, (500, 8000), 0.25, kind='transfer',
                            rng=np.random.default_rng(50))
    with pytest.raises(ValueError, match='one frequency axis'):
        ov.estimate_overlap(_lines(2) + [(_tf(f, Y), 0)], measurement_type='vel', pooled=True)
    assert len(ov.estimate_overlap(_lines(2) + [(_tf(f, Y), 0)],
                                   measurement_type='vel').lines) == 3

def test_evidence_payload():
    res = ov.estimate_overlap(_lines(1, kind='point'), measurement_type='vel')
    k = res.lines[0].regime.index('statistical')
    ev = ov.evidence(res, k)
    assert ev['rho'].shape == ev['lags_hz'].shape == ev['rho_fit'].shape
    assert set(ev['curve']['others']) == {'random', 'even'}
    assert ev['m_lo'] <= ev['m'] <= ev['m_hi'] and ev['regime'] == 'statistical'
```

- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `python -m pytest tests/test_overlap.py -q`.** Expected: all passed.
- [ ] **Step 5: Commit** `feat(overlap): several lines — each, pooled with bootstrap, evidence`.

---

### Task 10: Route 5 — damping from the band decay

**Files:**
- Modify: `pydvma/overlap.py`
- Test: `tests/test_overlap.py`

**Interfaces:**
- Consumes: `analysis.calculate_damping_by_band(time_data, n_chan, bands, start_time, f_range)`,
  which returns `fc` on ITS OWN base-2 ladder, `T60`, and `T20_flag`/`T30_flag`
  lists ('' = trusted).
- Produces: `eta_decay`, `eta_decay_trusted`, filled only when
  `band_decay=True`. Otherwise all NaN/False.

Rules:
- The impulse response is `np.fft.irfft` of the line's mobility Y placed
  on the full one-sided grid 0…f[-1] at the line's Δf. The 0 Hz bin and
  any bins below f[0] are zero-filled.
- Wrap it in a one-channel `TimeData` with
  `options.MySettings(fs=2·f[-1], channels=1)`, and call with `bands`
  equal to the overlap's band type and `f_range` = (first band f_lo, last
  band f_hi).
- Match each overlap band to the decay band whose fc is nearest in log
  frequency, within a sixth of an octave. Unmatched bands stay NaN.
- η_decay = `T60_ETA`/(f_c·T60).
- Trusted when the decay band's T20 flag or T30 flag is empty.

- [ ] **Step 1: Write the failing tests**

```python
def test_band_decay_matches_known_damping():
    f, Y = ov.synthetic_frf(0.1, 0.01, (200, 8000), 0.5, rng=np.random.default_rng(30))
    res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', band_decay=True)
    line = res.lines[0]
    ok = [i for i in range(len(res.fc)) if line.eta_decay_trusted[i] and 1000 < res.fc[i] < 6000]
    assert ok and np.median(line.eta_decay[ok]) == pytest.approx(0.01, rel=0.25)

def test_band_decay_off_by_default():
    f, Y = ov.synthetic_frf(0.1, 0.01, (200, 8000), 0.5, rng=np.random.default_rng(31))
    line = ov.estimate_overlap(_tf(f, Y), measurement_type='vel').lines[0]
    assert np.all(np.isnan(line.eta_decay)) and not np.any(line.eta_decay_trusted)
```

- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run `python -m pytest tests/test_overlap.py -q`.** Expected: all passed.
- [ ] **Step 5: Commit** `feat(overlap): band-decay damping cross-check (on request)`.

---

### Task 11: Synthetic acceptance suite

**Files:**
- Create: `tests/test_overlap_acceptance.py`

**Interfaces:**
- Consumes: `estimate_overlap`, `synthetic_frf`.

These are the spec's synthetic acceptance criteria. Each case uses the
matching spacing model, third-octave bands, and a single line with `kind`
and `measurement_type='vel'`. Draw seeds 0…S−1, choosing S so the whole
file runs in under 90 s.

Cases, all set at the 3150 Hz third-octave band (f_lo 2818, f_hi 3548 Hz).
R = (f_hi − f_lo)/(η·3150) is fixed by η, so η follows from R:
- (m, R) ∈ {0.3, 1, 3, 10} × {10, 100} for point;
- (m, R) ∈ {0.3, 1, 3} × {10, 100} for transfer;
- plus (0.3, 1000) and (1, 1000) for point;
- η = (f_hi − f_lo)/(R·3150), n = m/(η·3150), Δf = η·3150/6;
- simulate over (0.8·f_lo, 1.2·f_hi) and pass
  `f_range=(0.8·f_lo, 1.2·f_hi)`.

Assert, pooling the 3150 Hz band over seeds:
- median `eta` within ±15 % of the case's η;
- among the 'statistical' bands, the m interval (or the lower bound) covers
  the truth in ≥ 70 %;
- point: `m_reim` and `m_var` intervals overlap in ≥ 80 % of statistical
  bands, at α = 3 with Gaussian shapes, and at `alpha=2.25` with
  `shapes='sin'`.

The last case tests the α rescaling. If it fails, follow the spec: add a
shapes axis to the tables, bump `ESTIMATOR_VERSION`, regenerate (Task 5),
and report it.

Wrong-model runs (random spacing read as 'wl') are NOT asserted. Compute
the median m bias and print it with `-s`, for the validation report.

- [ ] **Step 1: Write the tests** as `@pytest.mark.parametrize`d cases, with
  the assertions above.
- [ ] **Step 2: Run `python -m pytest tests/test_overlap_acceptance.py -q`.** Expected: PASS. If a case fails, it is a finding: fix the estimator, or record why the criterion cannot hold. Do not loosen a threshold silently.
- [ ] **Step 3: Run the whole suite**, `python -m pytest -q -m "not hardware"`. Expected: green.
- [ ] **Step 4: Commit** `test(overlap): synthetic acceptance across overlap, resolution and spacing`.

---

### Task 12: Lab-data validation report — then STOP for Tore's review

**Files:**
- Create: `dev/overlap/validate.py`, `dev/2026-12-XX-overlap-validation.md` (the date of the run),
  `dev/overlap/figures/*.png` (≤ 150 dpi, at most ~150 KB each)

**Interfaces:**
- Consumes: `estimate_overlap`, `evidence`, `modal.modal_fit_single_channel(tf_data, freq_range, channel, measurement_type)`
  (prints; wrap it in `contextlib.redirect_stdout`). Its `result.x` is
  `[fn, zn, an, pn, rk, rm]`.

`validate.py` covers every file under `data/lab data/`, plus the two files
in `data/4c6_examples_problems/` (which carry ModalData). Loading is
`pydvma.load_data`. For each line:

1. Run `estimate_overlap` with `measurement_type='auto'`, `frf_kind='auto'`,
   third-octave bands, `band_decay=True`, and the linked TimeData where the
   file has one. Pass `modal_data` when the file carries ModalData.
2. **Reference A where no fit exists:** fit every counted peak in the
   'separate' and 'under-resolved' bands with `modal_fit_single_channel`
   over fp ± 5·w. Keep fits with |phase| < 30°. Build a ModalData, and run
   again with it.
3. Write a five-panel figure per file, sharing a log-f axis: |Y| dB with
   regime shading; η (●/○/×); m; 1/n; M. These are the app's charts in
   matplotlib, the reference picture for plan 2.

The report must contain:
- **Datasets:** a table with file, lines, kind (fraction), suggested type,
  Δf, and bands by regime.
- **Reference A:** correlation η against fitted 2ζ, per band. List
  separately:
  - statistical/separate bands, where the criterion is within a factor of
    1.5;
  - 'under-resolved' bands, which show whether `UNDER_RESOLVED_BINS = 3`
    is in the right place.
- **Reference B:** 4C6 (12 lines) and the brake `*_variation` sets, each
  against pooled. Add the ensemble check: the across-line relvar at fixed
  f, band-averaged, against the along-frequency r, per band.
- **Beam:** mostly 'separate'; the peak count against the fitted spacing.
- **Brake:** disc low overlap. Pin bands above about 2 kHz should come out
  'noise' or 'under-resolved' (state which and why).
- **Instrument admittances and the ruler (column 9 point):**
  - m(f), spacing and mass against Woodhouse & Langley (2012);
  - values read by hand from the paper's figures, with figure numbers
    cited;
  - criterion: within a factor of 2.
- **Threshold tuning:** the point-fraction distribution over all lines,
  and whether 0.9 separates them. The peak-prominence value chosen.
- **α diagnostics** from the fits, against the default 3.
- **Wrong-model bias** from Task 11.
- **Timings:** native `estimate_overlap` on the beam set (3 lines) and on
  one 4C6 line, against the spec's budgets (1 s; pyodide is measured in
  plan 2).
- **Findings and proposals:** anything that missed a criterion, the likely
  cause, and the proposed change. Name nobody.

Steps:
- [ ] **Step 1: Write `validate.py`** (`if __name__ == '__main__':` guard;
  `--out` path; figures to `dev/overlap/figures/`).
- [ ] **Step 2: Run `python dev/overlap/validate.py --out dev/2026-12-XX-overlap-validation.md`.** Expected: it completes, and writes the report and one figure per file.
- [ ] **Step 3: Read the report and the figures yourself.** Check every
  criterion and fill in "Findings and proposals". Grep the report and the
  script for any personal name other than the cited authors and the data
  folder's name.
- [ ] **Step 4: Commit** `docs(overlap): validation of the core on lab data`, with the script, the report and the figures (never `data/`).
- [ ] **Step 5: STOP.** Hand the report to Tore. Plan 2 (the app) is
  written only after his review.
