import time

import numpy as np
import pytest

from pydvma import _overlap_stats as st
from pydvma._overlap_sim import synthetic_frf
from pydvma._overlap_stats import band_statistics


def test_to_mobility_each_type():
    f = np.array([0.0, 10.0, 20.0]); w = 2*np.pi*f
    Y = np.array([np.nan, 1+2j, 3-1j])
    assert np.allclose(st.to_mobility(f, Y, 'vel')[1:], Y[1:])
    assert np.allclose(st.to_mobility(f, 1j*w*Y, 'acc')[1:], Y[1:])
    with np.errstate(divide='ignore', invalid='ignore'):
        Yd = Y/(1j*w)
    assert np.allclose(st.to_mobility(f, Yd, 'dsp')[1:], Y[1:])
    assert np.isnan(st.to_mobility(f, Y, 'acc')[0])


def test_to_mobility_rejects_unknown_type():
    with pytest.raises(ValueError):
        st.to_mobility(np.array([1.0]), np.array([1.0 + 0j]), 'jerk')


def test_sliding_mean_of_constant_and_power_law():
    f = np.arange(1, 20001, 0.5)
    assert np.allclose(st.sliding_hann_mean(f, np.full(f.size, 3+1j), 2**(1/3), 0, f.size), 3+1j)
    y = f**-1.0
    m = st.sliding_hann_mean(f, y, 2**(1/3), 1000, 30000)
    assert np.allclose(m, y[1000:30000], rtol=0.02)   # smooth trend preserved


def test_sliding_mean_matches_direct_sum():
    rng = np.random.default_rng(3)
    f = np.arange(1, 801, 0.5)
    y = rng.standard_normal(f.size) + 1j*rng.standard_normal(f.size)
    ratio = 2**(1/3)
    m = st.sliding_hann_mean(f, y, ratio, 100, 700)
    W = np.log(ratio)
    for j in (0, 250, 599):
        i = 100 + j
        d = np.log(f) - np.log(f[i])
        sel = np.abs(d) < W/2
        w = 0.5 + 0.5*np.cos(2*np.pi*d[sel]/W)
        assert np.allclose(m[j], np.sum(w*y[sel])/np.sum(w))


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
    assert st.suggest_measurement_type(-Y) == 'vel'
    assert st.suggest_measurement_type(1j*w*Y) == 'acc'
    assert st.suggest_measurement_type(Y/(1j*w)) == 'dsp'
    assert st.detect_kind(st.to_mobility(f, Y, 'acc'))[0] == 'transfer'


def _rows(f, lo, hi):
    return int(np.searchsorted(f, lo)), int(np.searchsorted(f, hi))


def test_fit_width_recovers_analytic_lorentzian():
    w, df, n_bins = 12.0, 0.5, 1388                   # a third octave at 3 kHz
    rho_all = 1.0 / (1.0 + (np.arange(n_bins) * df / w) ** 2)
    k0 = int(np.flatnonzero(rho_all[1:] < 0.5)[0]) + 1
    L = min(n_bins // 4, max(10, 10 * k0))            # as band_statistics chooses
    lags = np.arange(1, L + 1) * df
    w_fit, a_fit = st._fit_width(lags, rho_all[1:L + 1], k0 * df)
    assert w_fit == pytest.approx(w, rel=0.02)
    assert a_fit == pytest.approx(1.0, rel=0.02)


# The raw correlation width is biased low when a band holds few correlation
# widths (the sliding <|Y|^2> detrends it, and a dominant peak can be cut by
# a band edge). The calibration table's eta-bias correction (Tasks 4-5)
# removes this bias; the corrected eta is tested in the estimator's tests.
def test_correlation_width_is_biased_low_but_bounded():
    for n, eta in [(0.02, 0.004), (0.25, 0.02)]:     # m = n·η·f ≈ 0.24 and 15 at 3 kHz
        f, Y = synthetic_frf(n, eta, (2000, 4500), 0.5, rng=np.random.default_rng(7))
        i0, i1 = _rows(f, 2673, 3367)                 # third octave at 3 kHz
        b = band_statistics(f, Y, i0, i1, 2**(1/3), 'point')
        assert b.hw_bins == pytest.approx(b.w_hz / 0.5)
        assert 0.2 < b.w_hz / (eta * 3000) < 1.15


def test_correlation_width_bias_shrinks_with_band_resolution():
    med = []
    for n, eta in [(2.5, 0.002), (0.25, 0.02)]:      # m ≈ 15; R = 694/(η·3000) ≈ 116 and 12
        ratios = []
        for seed in range(6):
            f, Y = synthetic_frf(n, eta, (2350, 3800), 0.5, rng=np.random.default_rng(seed))
            i0, i1 = _rows(f, 2673, 3367)
            b = band_statistics(f, Y, i0, i1, 2**(1/3), 'point')
            ratios.append(b.w_hz / (eta * 3000))
        med.append(np.median(ratios))
    assert med[0] >= med[1] + 0.2                     # measured 0.70 against 0.39


def test_point_variance_follows_wl_at_moderate_overlap():
    rs = []
    for seed in range(20):
        f, Y = synthetic_frf(0.1, 0.01, (2000, 4500), 1.0, rng=np.random.default_rng(seed))
        i0, i1 = _rows(f, 2673, 3367)
        rs.append(band_statistics(f, Y, i0, i1, 2**(1/3), 'point').r)
    m = 0.1 * 0.01 * 3000                             # 3.0
    assert np.median(rs) * np.pi * m == pytest.approx(1.8, rel=0.3)   # spike: C ≈ 1.8 (GOE, Gaussian)


def test_transfer_variance_tends_to_one():
    rs = []
    for seed in range(12):                            # m = 15, R ≈ 46
        f, Y = synthetic_frf(1.0, 0.005, (2000, 4500), 2.0, kind='transfer',
                             rng=np.random.default_rng(seed))   # 7.5 bins per half-width
        i0, i1 = _rows(f, 2673, 3367)
        b = band_statistics(f, Y, i0, i1, 2**(1/3), 'transfer')
        assert np.isnan(b.s)
        rs.append(b.r)
    assert 0.7 <= np.median(rs) <= 1.3                # measured 0.855


def test_peaks_counted_at_low_overlap():
    # m = 0.12: weak modes (small Gaussian modal constants) sit below the
    # prominence threshold or make no maximum, so the count runs low.
    counts = []
    for seed in range(10):
        f, Y = synthetic_frf(0.02, 0.002, (2000, 4500), 0.25, spacing='even',
                             rng=np.random.default_rng(seed))
        i0, i1 = _rows(f, 2673, 3367)
        counts.append(len(band_statistics(f, Y, i0, i1, 2**(1/3), 'point').peaks))
    expected = 0.02 * 694
    assert 0.7 * expected <= np.median(counts) <= 1.1 * expected   # measured 11 of 13.9


def test_peaks_counted_at_low_overlap_with_a_noise_floor():
    # A noise floor must not inflate the count; a weak mode near the noise
    # level may be lost.
    f, Y = synthetic_frf(0.02, 0.002, (2000, 4500), 0.25, spacing='even',
                         rng=np.random.default_rng(9))
    i0, i1 = _rows(f, 2673, 3367)
    clean = len(band_statistics(f, Y, i0, i1, 2**(1/3), 'point').peaks)
    noise_power = np.mean(np.abs(Y[i0:i1]) ** 2) * 10 ** (-40 / 10)   # 40 dB down
    for seed in range(5):
        rng = np.random.default_rng(seed)
        Yn = Y.copy()
        Yn[i0:i1] += np.sqrt(noise_power / 2) * (rng.standard_normal(i1 - i0)
                                                 + 1j * rng.standard_normal(i1 - i0))
        noisy = len(band_statistics(f, Yn, i0, i1, 2**(1/3), 'point').peaks)
        assert clean - 2 <= noisy <= clean + 1


def test_correlation_width_rejected_without_correlation():
    lags = np.arange(1, 11) * 0.5
    for value in (0.9, -0.1, 0.0):                    # no decay, anti-, no correlation
        assert np.isnan(st._fit_width(lags, np.full(10, value), 0.5)).all()
    f = np.arange(2000, 4500, 0.5)
    i0, i1 = _rows(f, 2673, 3367)
    for seed in range(6):                             # complex white noise, no modes
        rng = np.random.default_rng(seed)
        Y = rng.standard_normal(f.size) + 1j * rng.standard_normal(f.size)
        for kind in ('point', 'transfer'):
            b = band_statistics(f, Y, i0, i1, 2**(1/3), kind)
            assert np.isnan(b.w_hz) and np.isnan(b.hw_bins) and np.isnan(b.rho_amp)
            assert np.isnan(b.rho_fit).all()


def test_known_noise_floor_raises_the_peak_prominence():
    from scipy.signal import peak_prominences
    f, Y = synthetic_frf(0.02, 0.002, (2000, 4500), 0.25, spacing='even',
                         rng=np.random.default_rng(9))
    i0, i1 = _rows(f, 2673, 3367)
    base = band_statistics(f, Y, i0, i1, 2**(1/3), 'point')
    zero = band_statistics(f, Y, i0, i1, 2**(1/3), 'point', noise_Y2=np.zeros(f.size))
    assert np.array_equal(zero.peaks, base.peaks)
    absY = np.abs(Y[i0:i1])
    level = np.median(peak_prominences(absY, base.peaks)[0]) / 3      # 3*sqrt(noise) = median
    floor = band_statistics(f, Y, i0, i1, 2**(1/3), 'point', noise_Y2=np.full(f.size, level**2))
    assert 0 < len(floor.peaks) < len(base.peaks) and set(floor.peaks) <= set(base.peaks)
    assert np.all(peak_prominences(absY, floor.peaks)[0] > 3 * level)


def test_band_snr_on_the_kept_rows_through_the_same_window():
    f, Y = synthetic_frf(0.1, 0.01, (2000, 4500), 0.5, rng=np.random.default_rng(4))
    i0, i1 = _rows(f, 2673, 3367)
    n, snr = st.band_snr(f, Y, np.abs(Y) ** 2 / 100, i0, i1, 2**(1/3))
    assert n == band_statistics(f, Y, i0, i1, 2**(1/3), 'point').n_bins
    assert snr == pytest.approx(20.0, abs=1e-9)
    assert np.isnan(st.band_snr(f, Y, None, i0, i1, 2**(1/3))[1])
