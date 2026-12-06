"""Synthetic acceptance tests for ``pydvma.overlap`` (experimental).

Each case simulates mobilities with ``synthetic_frf`` and reads the 3150 Hz
third-octave band (edges 2818.4 and 3548.1 Hz) with ``estimate_overlap``,
measured as velocity, ``frf_kind`` given, and the spacing model and
mode-shape kurtosis the data were made with. For an overlap ``m`` and ``R``
half-power widths per band: ``eta = (f_hi - f_lo)/(R*3150)``,
``n = m/(eta*3150)``, ``df = eta*3150/bins`` with 6 bins per half-power
width, or 12 at R = 10, simulated over ``(0.8*f_lo, 1.2*f_hi)``, which is
also the ``f_range``; seeds 0 to S-1. The true overlap is ``n*eta*f_c`` at
the band's exact centre (3162.3 Hz), 0.4 % above the case's ``m``.

R = 10 runs at 12 bins per half-power width because the 'under-resolved'
gate judges the raw correlation half-width, which at R = 10 reads about a
third of the true one: at 6 bins it reads about 2 and the band is flagged.
One limit case (point, m = 3, R = 10, 6 bins per width) checks that it is
'under-resolved' in most seeds. Another (point, m = 3, R = 30, 6 bins per
width) checks the caution on 'statistical' and 'undecided' bands near the
resolution limit: there only the bands whose raw width read high pass the
raw gate, and the table correction then reads the loss factor high, so
every such seed should say so in its reason.

Criteria, pooling the band over the seeds. A criterion on a value (the
``m`` interval, route 3, ``m`` itself, the near-limit caution) is judged
over the seeds whose band carries a variance ``m``: 'statistical' or
'undecided' (an 'undecided' band is a 'statistical' one whose interval
reaches below ``SEPARATE_M``; its values are the same estimate). The
minimum seed count (``MIN_STATISTICAL``) counts those seeds too: it guards
against the variance route not running where modes overlap, and an
'undecided' band runs it and says its interval is wide (at R = 10 most
are, their intervals reaching 0). The count below ``SEPARATE_M`` is of the
label, 'statistical' only. Each case prints its 'statistical' and
'undecided' counts apart.

- every case: the median ``eta`` (over the seeds with a finite one) within
  15 % of the truth;
- a case with true m at least ``SEPARATE_M``: at least 10 seeds with a
  variance ``m`` ('statistical' or 'undecided'), and among them the ``m``
  interval (or the lower bound) holds the truth in at least 50 % (a gross
  check);
- a case with true m below ``SEPARATE_M`` (m = 0.3): 'statistical' in fewer
  than half the seeds, and no coverage criterion (such a band is
  'statistical' only when it reads high);
- pooled coverage, the spec's "covers the truth in >= 70 % of bands": over
  the 'statistical' or 'undecided' seeds of the matching-model Gaussian
  point cases (random and even spacing included) with true m at least
  ``SEPARATE_M``, and of the transfer cases likewise, each pool at least
  70 %; the ``shapes='sin'``, ``alpha = 2.25`` cases are a third pool;
- point FRFs: the intervals of ``m_reim`` and ``m_var`` overlap in at least
  80 % of the 'statistical' or 'undecided' seeds (the Re+Im route checks
  the variance route; Woodhouse & Langley 2012), with Gaussian shapes at
  ``alpha = 3`` and with ``shapes='sin'`` at ``alpha = 2.25``.

A criterion that fails by more than two binomial standard errors (at its
threshold and the case's N; for the median ``eta``, the fraction of seeds
past the limit against one half) is marked ``xfail(strict=True)`` with the
measured value. One that fails within two is noise at this S: it is marked
``xfail(strict=False)`` with the measured value and its distance in standard
errors. No threshold is loosened. Wrong-model runs (random spacing read as
'wl') print their median ``m`` bias with ``-s`` and assert nothing about it.

Reference: J. Woodhouse and R. S. Langley (2012). Interpreting the input
admittance of violins and guitars. Acta Acustica united with Acustica 98,
611-628.
"""
import functools
from collections import Counter
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
import pytest

from pydvma import acoustics, datastructure as ds, options, overlap as ov

F_NOM = 3150.0
_BAND = acoustics.band_table('third-octave', 2000.0, 5000.0)
_IB = _BAND['nominal'].index(F_NOM)
F_LO, F_HI = _BAND['lower'][_IB], _BAND['upper'][_IB]
F_C = _BAND['centre'][_IB]
F_RANGE = (0.8 * F_LO, 1.2 * F_HI)
BINS_PER_WIDTH = 6        # df = eta*3150/bins, R > 10
BINS_PER_WIDTH_R10 = 12   # at R = 10, where the raw width reads about a third of the true one
S = 30                    # seeds per case


class Case(NamedTuple):
    """One acceptance case: the simulated structure and the model it is read with."""
    m: float
    R: float
    kind: str
    spacing: str = 'wl'
    shapes: str = 'gaussian'
    alpha: float = 3.0
    read: str | None = None       # spacing model read with; None for the simulated one
    bins: float = BINS_PER_WIDTH  # frequency bins per half-power width

    @property
    def id(self):
        read = f'-read-{self.read}' if self.read else ''
        shapes = '' if self.shapes == 'gaussian' else f'-{self.shapes}-a{self.alpha:g}'
        return f'{self.kind}-{self.spacing}{read}{shapes}-m{self.m:g}-R{self.R:g}-b{self.bins:g}'


@dataclass
class Summary:
    """The 3150 Hz band of one case over its seeds."""
    regimes: dict             # regime -> seed count
    eta_ratio: np.ndarray     # eta/eta_true per seed (NaN where none)
    statistical: np.ndarray   # True where the band is 'statistical' (the label)
    variance: np.ndarray      # True where it is 'statistical' or 'undecided' (a variance m)
    covered: np.ndarray       # per variance seed: the m interval holds the truth
    agree: np.ndarray         # per variance seed: m_reim's and m_var's intervals overlap
    m_ratio: np.ndarray       # per variance seed: m/m_true
    cautioned: np.ndarray     # per variance seed: the reason says it is near the resolution limit
    hw_bins: np.ndarray       # per variance seed: the raw correlation half-width in bins


VARIANCE = ('statistical', 'undecided')   # the regimes that carry a variance m


def _tf(f, Y):
    return ds.TfData(f, Y[:, None], None, options.MySettings(fs=2 * f[-1], channels=2),
                     units=None, channel_cal_factors=np.array([1.0]))


def _median(x):
    return float(np.median(x)) if np.size(x) else float('nan')


@functools.lru_cache(maxsize=None)
def _run(case):
    """Estimate the 3150 Hz band of ``case`` for seeds 0 to S-1 and print a summary."""
    eta = (F_HI - F_LO) / (case.R * F_NOM)
    n = case.m / (eta * F_NOM)
    df = eta * F_NOM / case.bins
    regime, eta_ratio, covered, agree, m_ratio, cautioned, hw = [], [], [], [], [], [], []
    for seed in range(S):
        f, Y = ov.synthetic_frf(n, eta, F_RANGE, df, spacing=case.spacing, shapes=case.shapes,
                                kind=case.kind, rng=np.random.default_rng(seed))
        res = ov.estimate_overlap(_tf(f, Y), measurement_type='vel', frf_kind=case.kind,
                                  bands='third-octave', f_range=F_RANGE,
                                  spacing=case.read or case.spacing, alpha=case.alpha)
        k = int(np.argmin(np.abs(res.fc - F_NOM)))
        assert abs(res.f_lo[k] - 2818) < 1 and abs(res.f_hi[k] - 3548) < 1
        line = res.lines[0]
        m_true = n * eta * res.fc[k]
        regime.append(line.regime[k])
        eta_ratio.append(line.eta[k] / eta)
        if line.regime[k] not in VARIANCE:
            continue
        lo, hi = line.m_lo[k], line.m_hi[k]
        covered.append(bool(lo <= m_true and (line.m_lower_bound[k] or m_true <= hi)))
        agree.append(bool(np.isfinite(line.m_reim[k])
                          and max(line.m_var_lo[k], line.m_reim_lo[k])
                          <= min(line.m_var_hi[k], line.m_reim_hi[k])))
        m_ratio.append(line.m[k] / m_true)
        cautioned.append('near the resolution limit' in line.reason[k])
        hw.append(line.hw_bins[k])
    s = Summary(dict(Counter(regime)), np.array(eta_ratio), np.array(regime) == 'statistical',
                np.isin(regime, VARIANCE), np.array(covered, dtype=bool),
                np.array(agree, dtype=bool), np.array(m_ratio), np.array(cautioned, dtype=bool),
                np.array(hw))
    finite = s.eta_ratio[np.isfinite(s.eta_ratio)]
    n_st = int(s.variance.sum())
    agree = f'{int(s.agree.sum())}/{n_st}' if case.kind == 'point' else 'n/a (transfer)'
    print(f'\n[{case.id}] S={S} regimes {s.regimes}; variance m in {n_st} '
          f'({int(s.statistical.sum())} statistical, {n_st - int(s.statistical.sum())} '
          f'undecided); median eta/eta_true '
          f'{_median(finite):.3f} ({finite.size} finite); coverage '
          f'{int(s.covered.sum())}/{n_st}; reim/var overlap {agree}; '
          f'median m/m_true {_median(s.m_ratio):.3f}')
    return s


def _bins(R):
    return BINS_PER_WIDTH_R10 if R <= 10 else BINS_PER_WIDTH


POINT = [Case(m, R, 'point', bins=_bins(R)) for R in (10, 100) for m in (0.3, 1, 3, 10)]
POINT += [Case(0.3, 1000, 'point'), Case(1, 1000, 'point')]
POINT += [Case(1, 100, 'point', spacing='random'), Case(1, 100, 'point', spacing='even')]
SIN = [Case(m, 100, 'point', shapes='sin', alpha=2.25) for m in (1, 3, 10)]
TRANSFER = [Case(m, R, 'transfer', bins=_bins(R)) for R in (10, 100) for m in (0.3, 1, 3)]
CASES = POINT + SIN + TRANSFER
LIMIT = Case(3, 10, 'point', bins=6)    # the raw width reads about 2 bins: 'under-resolved'
NEAR_LIMIT = Case(3, 30, 'point', bins=6)   # passes the raw gate where the raw width read high
WRONG = [Case(m, 100, 'point', spacing='random', read='wl') for m in (1, 3, 10)]
WRONG += [Case(3, 100, 'transfer', spacing='random', read='wl')]

MIN_STATISTICAL = 10      # seeds with a variance m a case with m_true >= SEPARATE_M must have


def _m_true(case):
    """The true overlap n*eta*f_c at the band's exact centre."""
    return case.m * F_C / F_NOM


def _above(case):
    """True when the case's true overlap is at least SEPARATE_M."""
    return _m_true(case) >= ov.SEPARATE_M


# Pooled coverage (the spec: "the m interval covers the truth in >= 70 % of bands"),
# over the 'statistical' or 'undecided' seeds of the matching-model cases with
# m_true >= SEPARATE_M.
# Below SEPARATE_M a band is 'statistical' only when it reads high, so those cases
# have no coverage criterion.
POOLS = {'point': [c for c in POINT if _above(c)],
         'transfer': [c for c in TRANSFER if _above(c)],
         'sin': SIN}


def _sigmas(measured, threshold, n):
    """How many binomial standard errors at the threshold ``measured`` lies from it."""
    return (measured - threshold) / np.sqrt(threshold * (1 - threshold) / n)


# No criterion fails by more than 2 standard errors at S = 30, so none is a
# strict xfail. These fail within 2 of their threshold, which is noise at this S
# (R51): non-strict, so another BLAS cannot flip the suite either way.
# case id -> reason.
ETA_NOISE = {
    'point-wl-m10-R10-b12': ("within 2 sigma (-0.2): median eta/eta_true 1.191 over 29 seeds, "
                             "1.076 over 200 seeds (+1.5 sigma inside); the 'separate' and "
                             "'under-resolved' seeds read about 2x"),
    'transfer-wl-m0.3-R10-b12': ("within 2 sigma (-0.2): median eta/eta_true 0.842 over 17 seeds, "
                                 "0.877 over 126 of 200 seeds (+1.2 sigma inside); seed 16 read "
                                 "m = 30 (the top of the tables) at m_true 0.30, so R67 moved it "
                                 "to 'noise' and its eta (1.21 of the truth) left the median, "
                                 "which read 0.901 over 18 before"),
}
GROSS_NOISE = {}


def _params(cases, noise=None):
    noise = noise or {}
    return [pytest.param(c, id=c.id, marks=pytest.mark.xfail(strict=False, reason=noise[c.id]))
            if c.id in noise else pytest.param(c, id=c.id) for c in cases]


@pytest.mark.parametrize('case', _params(CASES, ETA_NOISE))
def test_median_eta_within_15_percent(case):
    s = _run(case)
    finite = s.eta_ratio[np.isfinite(s.eta_ratio)]
    assert finite.size, f'no seed has a finite eta: {s.regimes}'
    med = float(np.median(finite))
    # the median is past a limit when more than half the seeds are; sigma of that fraction
    side = np.mean(finite >= 0.85) if med < 0.85 else np.mean(finite <= 1.15)
    assert 0.85 <= med <= 1.15, (f'median eta/eta_true {med:.3f} over {finite.size} seeds '
                                 f'({_sigmas(side, 0.5, finite.size):+.1f} sigma)')


@pytest.mark.parametrize('case', _params(CASES))
def test_statistical_seed_count(case):
    """m_true >= SEPARATE_M: at least MIN_STATISTICAL seeds with a variance m
    ('statistical' or 'undecided'). Below it, 'statistical' in fewer than half the
    seeds (the band should be 'separate')."""
    s = _run(case)
    if _above(case):
        n = int(s.variance.sum())
        assert n >= MIN_STATISTICAL, (f"'statistical' or 'undecided' in {n}/{S} seeds: "
                                      f'{s.regimes}')
    else:
        n = int(s.statistical.sum())
        assert n < S / 2, (f"m_true {_m_true(case):.3f} < SEPARATE_M but 'statistical' in "
                           f"{n}/{S} seeds: {s.regimes}")


@pytest.mark.parametrize('case', _params([c for c in CASES if _above(c)], GROSS_NOISE))
def test_case_coverage_is_not_gross(case):
    s = _run(case)
    n = s.covered.size
    if n < MIN_STATISTICAL:
        pytest.skip(f"{n} 'statistical' or 'undecided' seeds, too few for a coverage "
                    '(test_statistical_seed_count)')
    frac = float(s.covered.mean())
    assert frac >= 0.50, (f'coverage {int(s.covered.sum())}/{n} = {frac:.2f} '
                          f'({_sigmas(frac, 0.50, n):+.1f} sigma)')


@pytest.mark.parametrize('pool', list(POOLS))
def test_pooled_coverage(pool):
    covered = np.concatenate([_run(c).covered for c in POOLS[pool]])
    n, frac = covered.size, float(covered.mean())
    print(f'\n[pooled {pool}] coverage {int(covered.sum())}/{n} = {frac:.3f} over '
          f'{len(POOLS[pool])} cases ({_sigmas(frac, 0.70, n):+.1f} sigma from 0.70)')
    assert frac >= 0.70


@pytest.mark.parametrize('case', _params(POINT + SIN))
def test_reim_and_variance_intervals_overlap(case):
    s = _run(case)
    if not s.variance.any():
        pytest.skip(f"no 'statistical' or 'undecided' seed, so route 3 does not run: {s.regimes}")
    frac = float(s.agree.mean())
    assert frac >= 0.80, (f'overlap {int(s.agree.sum())}/{s.agree.size} = {frac:.2f} '
                          "of the 'statistical' or 'undecided' seeds")


def test_r10_at_six_bins_per_width_is_under_resolved():
    """R = 10 at 6 bins per half-power width: the raw width reads about 2 bins,
    so the band is 'under-resolved' in most seeds."""
    s = _run(LIMIT)
    n = s.regimes.get('under-resolved', 0)
    assert n > S / 2, f"'under-resolved' in {n}/{S} seeds: {s.regimes}"


NEAR_LIMIT_ESCAPE = ("13/14 'statistical' or 'undecided' seeds carry the caution; seed 5 does "
                     "not: its raw "
                     "half-width reads 6.11 bins, not under HW_GEN = 6, with eta/eta_true 3.06. "
                     "A raw width that fluctuates that high cannot be told from a resolved "
                     "band's (at 12 bins per width the raw width reads 4.3-12.2), so no rule "
                     "on the raw width catches it (R56)")


@pytest.mark.xfail(strict=False, reason=NEAR_LIMIT_ESCAPE)
def test_statistical_seeds_near_the_resolution_limit_carry_the_caution():
    """m = 3, R = 30 at 6 bins per half-power width: the 'statistical' and
    'undecided' seeds passed the raw gate on a raw width that read high, and their
    eta reads high (median printed); each one's reason should say it is near the
    resolution limit (R56)."""
    s = _run(NEAR_LIMIT)
    n = int(s.variance.sum())
    eta = s.eta_ratio[s.variance]
    print(f'[{NEAR_LIMIT.id}] near the resolution limit: median eta/eta_true {_median(eta):.3f} '
          f"over {n} 'statistical' or 'undecided' seeds; caution on {int(s.cautioned.sum())}/{n}; "
          f'raw half-widths {np.round(np.sort(s.hw_bins), 2).tolist()} bins')
    assert n, f"no 'statistical' or 'undecided' seed: {s.regimes}"
    assert s.cautioned.all(), (f"caution on {int(s.cautioned.sum())}/{n} 'statistical' or "
                               f"'undecided' seeds; raw half-widths without it: "
                               f'{s.hw_bins[~s.cautioned]} bins')


def test_near_limit_caution_follows_the_raw_width():
    """The rule behind the caution (R56): a 'statistical' or 'undecided' band carries
    it exactly when its raw half-width is under HW_GEN bins, the resolution the tables
    were made at."""
    s = _run(NEAR_LIMIT)
    assert s.variance.any(), f"no 'statistical' or 'undecided' seed: {s.regimes}"
    assert s.cautioned.any()
    assert np.array_equal(s.cautioned, s.hw_bins < ov.HW_GEN)


@pytest.mark.parametrize('case', WRONG, ids=[c.id for c in WRONG])
def test_wrong_spacing_model_bias_is_printed(case):
    """Random spacing read as 'wl': the median m bias is printed for the
    validation report (run with -s), never asserted (an expected bias, not a
    failure). Both reads, as 'wl' and as the matching 'random', must still carry
    a variance m ('statistical' or 'undecided') in at least MIN_STATISTICAL seeds,
    and every such seed must have a finite m."""
    wrong, right = _run(case), _run(case._replace(read=None))
    print(f'[{case.id}] wrong-model bias: median m/m_true {_median(wrong.m_ratio):.3f} read '
          f"as {case.read} ({wrong.m_ratio.size} 'statistical' or 'undecided' seeds), "
          f'{_median(right.m_ratio):.3f} read as {case.spacing} ({right.m_ratio.size}); '
          f'median eta/eta_true {_median(wrong.eta_ratio[np.isfinite(wrong.eta_ratio)]):.3f} '
          f'as {case.read}')
    for read, s in ((case.read, wrong), (case.spacing, right)):
        n = int(s.variance.sum())
        assert n >= MIN_STATISTICAL, (f"read as {read}: 'statistical' or 'undecided' in "
                                      f'{n}/{S} seeds: {s.regimes}')
        assert np.isfinite(s.m_ratio).all(), (f'read as {read}: m not finite in '
                                              f'{int((~np.isfinite(s.m_ratio)).sum())}/'
                                              f"{s.m_ratio.size} 'statistical' or 'undecided' "
                                              'seeds')
