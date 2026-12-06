"""Tests for the engine's overlap ops (``calc_overlap``, ``calc_overlap_evidence``).

The app calls these through the packed-call path with interleaved float64
arrays; the tests build the same payload and check that the op returns what
``overlap.estimate_overlap`` returns on the same data, that the result is
JSON-clean, that the pooled retry, the time-record rule, the per-line fit
columns and the one-slot cache behave.
"""

import dataclasses
import json

import numpy as np
import pytest

from pydvma import datastructure, engine as glue, overlap
from pydvma.overlap import synthetic_frf

DF = 0.5
F_RANGE = (200.0, 2000.0)
SKIP = ('r', 's', 'Y_dir')


def _inter(z):
    z = np.asarray(z, dtype=complex).ravel()
    out = np.empty(2 * z.size)
    out[0::2], out[1::2] = z.real, z.imag
    return out


def _frf(seed, kind='point', n=0.2, eta=0.05):
    return synthetic_frf(n, eta, F_RANGE, DF, kind=kind, rng=np.random.default_rng(seed))


def _line(label, f, Y, **extra):
    d = {'label': label, 'freq_axis': np.asarray(f, dtype=np.float64),
         'tf': _inter(Y), 'unit': '(m/s)/N'}
    d.update(extra)
    return d


def _two_lines():
    f0, Y0 = _frf(1)
    f1, Y1 = _frf(2)
    return [_line('a', f0, Y0), _line('b', f1, Y1)], [(f0, Y0), (f1, Y1)]


def _tfs(pairs, labels=('a', 'b')):
    out = []
    for (f, Y), lab in zip(pairs, labels):
        st = glue._settings(2 * f[-1], 2)
        st.ch_in, st.ch_out_set = 0, [1]
        out.append(datastructure.TfData(f, Y.reshape(-1, 1), None, st,
                                        units=['(m/s)/N'], test_name=lab))
    return out


@pytest.fixture(autouse=True)
def _fresh_cache():
    glue._OVERLAP_CACHE.clear()
    yield
    glue._OVERLAP_CACHE.clear()


def _clean(x):
    """Arrays (and ``_arr`` dicts) to lists with NaN as None, for json.dumps."""
    def default(a):
        return overlap._json(np.asarray(a))
    return json.dumps(x, allow_nan=False, default=default)


class TestCalcOverlap:
    def test_calc_overlap_matches_a_direct_estimate(self):
        lines, pairs = _two_lines()
        out = glue.calc_overlap(lines=lines, fallback_type='vel')
        direct = overlap.estimate_overlap(_tfs(pairs), measurement_type='auto',
                                          fallback_type='vel')
        np.testing.assert_array_equal(out['fc']['data'], direct.fc)
        assert len(out['lines']) == 2
        for got, want in zip(out['lines'], direct.lines):
            for fld in dataclasses.fields(want):
                if fld.name in SKIP:
                    assert fld.name not in got
                    continue
                v = getattr(want, fld.name)
                if isinstance(v, np.ndarray):
                    np.testing.assert_array_equal(got[fld.name]['data'],
                                                  np.asarray(v, dtype=float).ravel())
            assert got['regime'] == want.regime
            assert got['reason'] == want.reason
            assert 'y_dir_db' in got and 'curve_f' in got and 'curve_db' in got
        assert out['time_record'] == [False, False]
        assert out['pooled'] is None and out['pooled_refused'] == ''

    def test_the_result_is_json_clean(self):
        lines, _ = _two_lines()
        out = glue.calc_overlap(lines=lines, fallback_type='vel')
        _clean(out)
        ln = out['lines'][0]
        for key in ('kind_fraction', 'alpha_fit', 'alpha_fit_lo', 'alpha_fit_hi'):
            assert ln[key] is None or isinstance(ln[key], float)
        assert any(v is None for v in (ln['alpha_fit'], ln['alpha_fit_lo']))

    def test_pooled_refusal_comes_back_as_text(self):
        f0, Y0 = _frf(1)
        f1, Y1 = _frf(3, kind='transfer')
        lines = [_line('p', f0, Y0), _line('t', f1, Y1)]
        out = glue.calc_overlap(lines=lines, pooled=True, fallback_type='vel',
                                frf_kind='auto')
        assert out['pooled'] is None
        assert out['pooled_refused'].startswith('pooled needs lines of one kind')
        assert len(out['lines']) == 2

    def test_a_noise_excited_record_is_not_used(self):
        fs, N = 2000.0, 8192
        rng = np.random.default_rng(5)
        force = rng.standard_normal(N)
        t = np.arange(400) / fs
        h = np.exp(-60 * t) * np.sin(2 * np.pi * 300 * t)
        resp = np.convolve(force, h)[:N] + 1e-6 * rng.standard_normal(N)
        f = np.fft.rfftfreq(N, 1 / fs)
        Y = np.fft.rfft(resp) / np.fft.rfft(force)
        base = _line('n', f[1:], Y[1:], unit='(m/s)/N')
        noise = glue.calc_overlap(lines=[dict(base, time={'fs': fs, 'force': force,
                                                          'response': resp})],
                                  fallback_type='vel')
        assert noise['time_record'] == [False]

        pulse = np.zeros(N)
        pulse[:20] = np.sin(np.pi * np.arange(20) / 20)
        resp2 = np.convolve(pulse, h)[:N] + 1e-6 * rng.standard_normal(N)
        Y2 = np.fft.rfft(resp2) / np.fft.rfft(pulse)
        line2 = _line('i', f[1:], Y2[1:], unit='(m/s)/N',
                      time={'fs': fs, 'force': pulse, 'response': resp2})
        hit = glue.calc_overlap(lines=[line2], fallback_type='vel')
        assert hit['time_record'] == [True]
        snr = hit['lines'][0]['snr_db']['data']
        assert np.isfinite(snr).any()

    def test_fit_columns_reach_each_line(self):
        lines, _ = _two_lines()
        fn = np.arange(500.0, 1000.0, 10.0)
        k = fn.size
        rows = np.column_stack([fn, np.full(k, 0.025), np.zeros(k), np.ones(k),
                                np.zeros(k), np.zeros(k), np.zeros(k), np.zeros(k),
                                np.zeros(k), np.zeros(k)])
        fit = {'M': {'shape': [k, 10], 'data': rows.ravel(), 'complex': False}}
        lines[1]['fit_column'] = 1
        out = glue.calc_overlap(lines=lines, fallback_type='vel', fit=fit)
        assert np.all(np.isnan(out['lines'][0]['fit_count']['data']))
        assert np.nansum(out['lines'][1]['fit_count']['data']) > 0

    def test_lone_f_bound_is_ignored(self):
        lines, _ = _two_lines()
        plain = glue.calc_overlap(lines=lines, fallback_type='vel')
        glue._OVERLAP_CACHE.clear()
        lone = glue.calc_overlap(lines=lines, fallback_type='vel', f_min=1000.0)
        np.testing.assert_array_equal(plain['fc']['data'], lone['fc']['data'])

    def test_a_stale_wheel_is_named(self, monkeypatch):
        monkeypatch.delattr(overlap, 'looks_like_impulse')
        lines, _ = _two_lines()
        with pytest.raises(ValueError, match='needs a newer engine'):
            glue.calc_overlap(lines=lines)


class TestEvidence:
    def test_evidence_uses_the_cache_and_survives_a_miss(self, monkeypatch):
        calls = []
        real = overlap.estimate_overlap

        def counting(*a, **k):
            calls.append(1)
            return real(*a, **k)

        monkeypatch.setattr(overlap, 'estimate_overlap', counting)
        lines, _ = _two_lines()
        out = glue.calc_overlap(lines=lines, fallback_type='vel')
        regimes = out['lines'][0]['regime']
        band = next(i for i, r in enumerate(regimes) if r not in ('empty', 'noise'))
        first = glue.calc_overlap_evidence(lines=lines, band=band, line=0,
                                           fallback_type='vel')
        assert len(calls) == 1
        glue._OVERLAP_CACHE.clear()
        second = glue.calc_overlap_evidence(lines=lines, band=band, line=0,
                                            fallback_type='vel')
        assert len(calls) == 2
        assert _clean(first) == _clean(second)

    def test_evidence_of_an_empty_band_serialises(self):
        lines, _ = _two_lines()
        out = glue.calc_overlap(lines=lines, fallback_type='vel', f_min=100.0, f_max=2000.0)
        regimes = out['lines'][0]['regime']
        band = regimes.index('empty')
        ev = glue.calc_overlap_evidence(lines=lines, band=band, line=0,
                                        fallback_type='vel', f_min=100.0, f_max=2000.0)
        assert ev['rho']['data'].size == 0
        assert np.all(np.isnan(ev['curve']['med']['data']))
        _clean(ev)


class TestPeakCurve:
    def test_peak_curve_keeps_the_peaks(self):
        n = 100_000
        f = np.arange(n, dtype=float)
        y = np.zeros(n)
        y[54_321] = 9.0
        y[12_345] = -7.0
        cf, cy = glue._peak_curve(f, y, glue.CURVE_MAX_POINTS)
        assert cy.size <= glue.CURVE_MAX_POINTS
        assert 9.0 in cy and -7.0 in cy
        assert np.all(np.diff(cf) >= 0)

    def test_small_curve_is_unchanged(self):
        f = np.arange(10.0)
        cf, cy = glue._peak_curve(f, f * 2, 4096)
        np.testing.assert_array_equal(cf, f)
        np.testing.assert_array_equal(cy, f * 2)
