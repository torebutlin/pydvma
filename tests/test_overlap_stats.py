import time

import numpy as np
import pytest

from pydvma import _overlap_stats as st
from pydvma._overlap_sim import synthetic_frf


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
